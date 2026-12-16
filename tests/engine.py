"""Assemble once, run isolated native observations and compare inside Rocq."""
from collections import Counter
from dataclasses import dataclass, replace
import shutil
import json
import os
from pathlib import Path
import signal
import struct
import subprocess

from cases import CODE, DEFAULT, Case

PROOF_NAMES = {"add", "stack", "store", "load", "branch", "undefined", "exclusive"}

WORK = Path(".diff")
REQUEST = struct.Struct("<33Q32B34I")
RESULT = struct.Struct("<33Q32B4Q")
FIELDS = ["termination", "PC", *[f"X{i}" for i in range(31)], "SP", "NZCV",
          *[f"memory[{i}]" for i in range(32)]]
REASONS = ["normal", "undefined", "data fault", "breakpoint", "alignment fault",
           "instruction fault", "model exit", "model assertion or decode error",
           "unsupported effect", "step limit", "floating point fault"]
HEADER = """From Diff Require Import Harness.
Import ListNotations.
Open Scope Z_scope.
Set Printing Width 1000000.
Set Printing Depth 1000000.
"""


def call(*args, data=None, cwd=None):
    env = dict(os.environ, TMPDIR=str(WORK.resolve()))
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, check=True,
                          cwd=cwd, env=env).stdout


def assemble(cases):
    src = WORK / "programs.s"
    src.write_text("\n".join(a for c in cases for a in c.asm) + "\n")
    obj, elf, raw = (src.with_suffix(s) for s in (".o", ".elf", ".bin"))
    call("as", "-march=armv8-a+crc", "-o", obj, src)
    call("ld", "-Ttext", hex(CODE), "-e", hex(CODE), "-o", elf, obj)
    call("objcopy", "-O", "binary", "-j", ".text", elf, raw)
    data = raw.read_bytes()
    if len(data) != 4 * sum(len(c.asm) for c in cases):
        raise ValueError("Expected one instruction word per line")
    i, result = 0, []
    for c in cases:
        n = len(c.asm)
        if not 1 <= n <= 32:
            raise ValueError("Program must have 1 to 32 words")
        result.append(replace(c, words=struct.unpack_from(f"<{n}I", data, i)))
        i += 4*n
    return result


@dataclass(frozen=True)
class Sample:
    case: Case
    stop: int
    state: tuple[int, ...]
    signal: tuple[int, int, int]
    frequency: int


def observe(jobs, repeats):
    data = bytearray()
    for c, stop in jobs:
        n = len(c.words)
        packet = REQUEST.pack(*c.initial, n, stop, *c.words, *([0]*(32-n)))
        data.extend(packet * (repeats if c.repeat else 1))
    raw = call(WORK / "worker", data=data)
    if len(raw) * REQUEST.size != len(data) * RESULT.size:
        raise RuntimeError("Incomplete native run")
    results = RESULT.iter_unpack(raw)
    samples = []
    for c, stop in jobs:
        counts = Counter(next(results) for _ in range(repeats if c.repeat else 1))
        for row, freq in counts.items():
            pc, sig, reason, addr = row[-4:]
            if sig == signal.SIGTRAP:
                status = 0 if CODE + 4*stop <= pc <= CODE + 4*len(c.words) else 3
            else:
                status = {signal.SIGILL: 1, signal.SIGSEGV: 2,
                          signal.SIGBUS: 4, signal.SIGFPE: 10}[sig]
            if not CODE <= pc <= CODE+4*len(c.words):
                raise RuntimeError(f"{c.name} left the test region at {pc:#x}")
            state = (status, pc, *row[:-4])
            samples.append(Sample(c, stop, state, (sig, reason, addr), freq))
    return samples


def vector(values):
    return "[" + ";".join(map(str, values)) + "]"


def changes(before, after):
    return "[" + ";".join(f"({i}%nat,{y})" for i, (x, y) in
                          enumerate(zip(before, after, strict=True)) if x != y) + "]"


def expression(s, fn):
    inputs = changes(DEFAULT, s.case.initial)
    base = "base"
    if s.case.initial.count(0) > 32:
        base = "(List.repeat 0 65)"
        inputs = changes([0]*65, s.case.initial)
    output = changes(s.case.initial, s.state[2:])
    return (f"let xs := amend {base} {inputs} in "
            f"{fn} {vector(s.case.words)} xs {s.stop}%nat "
            f"({s.state[0]}::{s.state[1]}::amend xs {output})")


def compile_rocq(path, model=Path("_build/default"), work=WORK):
    return call("rocq", "compile", "-q", "-Q", model, "SailSmallArm",
                "-Q", work, "Diff", path).decode()


def compare(samples, model=Path("_build/default"), work=WORK):
    if not samples:
        return []
    source = work / "Batch.v"
    body = ";\n".join(expression(s, "compare_case") for s in samples)
    source.write_text(HEADER + f"Definition base := {vector(DEFAULT)}.\n"
                      + "Eval vm_compute in [\n" + body + "].\n")
    result = compile_rocq(source, model, work)
    payload, sep, _ = result.partition(": list")
    if not sep or not payload.strip().startswith("="):
        raise RuntimeError(f"Bad Rocq response {result[:200]}")
    rows = json.loads(payload.split("=", 1)[1].replace(";", ","))
    if len(rows) != len(samples) or any(len(r) != len(FIELDS) for row in rows for r in row):
        raise RuntimeError("Incomplete model run")
    return rows


def differences(s, models):
    def display(i, value):
        return REASONS[value] if i == 0 else hex(value)
    return [{field: [display(i, x), display(i, y)]
             for i, (field, x, y) in enumerate(zip(FIELDS, s.state, row, strict=True)) if x != y}
            for row in models]


def prepare(model=Path("_build/default"), work=WORK):
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile("tests/rocq/Harness.v", work / "Harness.v")
    compile_rocq(work / "Harness.v", model, work)


def proofs(samples):
    lines = [HEADER, "(* Recorded native observations. Check membership, including every byte. *)",
             f"Definition base := {vector(DEFAULT)}."]
    for i, s in enumerate(samples):
        if s.case.name in PROOF_NAMES:
            lines.extend(["", f"Example observed_{s.case.name}_{i} :",
                          f"  ({expression(s, 'agrees')}) = true.",
                          "Proof. vm_compute. reflexivity. Qed."])
    if not PROOF_NAMES.issubset({s.case.name for s in samples}):
        raise ValueError("Incomplete proof corpus")
    return "\n".join(lines)+"\n"


def decode_tags(words, constructors):
    # Check the decoder independently of template labels. Decoder failures
    # (for example the high MoveWide positions) have tag zero.
    names = ["undecoded", *sorted(constructors)]
    tags = "\n".join(f"| armV8_types.{name} _ => {i}" for i, name in enumerate(names) if i)
    src = WORK / "Coverage.v"
    src.write_text(HEADER + "From SailSmallArm Require Import armV8_types armV8.\n"
                   "Definition tag (i : ast) : Z := match i with\n" + tags +
                   "\nend.\nDefinition decode_tag (w : Z) :=\n"
                   "match decode (to_bits 32 w) with\n"
                   "| Done (Some i) => tag i | _ => 0 end.\n"
                   f"Eval vm_compute in map decode_tag {vector(words)}.\n")
    output = compile_rocq(src)
    ids = json.loads(output.split("=", 1)[1].split(": list", 1)[0].replace(";", ","))
    return dict(zip(words, (names[i] for i in ids), strict=True))
