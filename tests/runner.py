"""Local hardware to Small Arm differential testing. Run through make."""
import argparse
from collections import Counter
from itertools import batched, chain
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from time import monotonic

from cases import Case, EXCLUDED, constructors, fuzz, handwritten, systematic
from diagnose import minimize, record, replay
from engine import (PROOF_NAMES, WORK, assemble, call, compare, compile_rocq, decode_tags, observe,
                    prepare, proofs)
import experiment
from registry import ISSUES, classify, load_registry


def write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def positive(n):
    v = int(n)
    if v < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return v


def options():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("profile", choices=("quick", "routine", "fuzz", "proofs"))
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--count", type=positive, default=1000)
    p.add_argument("--batch", type=positive, default=128)
    p.add_argument("--repeat", type=positive, default=8)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--patches", action="store_true", help="also check the proposed fixes")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--case", help="select a case name in the chosen profile")
    group.add_argument("--replay", type=Path, help="rerun a trusted saved case")
    p.add_argument("--reduced", action="store_true", help="replay the reduced witness")
    args = p.parse_args()
    if args.reduced and not args.replay:
        p.error("--reduced needs --replay")
    return args


def corpus(args):
    if args.replay:
        data = json.loads(args.replay.read_text())
        if args.reduced:
            data = data["minimal"]
        spec = data["case"]
        c = Case(spec["name"], tuple(spec["asm"]), tuple(spec["families"]),
                 tuple(spec["initial"]), spec["repeat"], tuple(spec["words"]))
        if assemble([c])[0].words != c.words:
            raise ValueError("Replay assembly does not match the saved words")
        yield c
        return
    if args.profile == "fuzz":
        cases = fuzz(args.seed, args.count)
    elif args.profile == "routine":
        cases = chain(handwritten(), systematic())
    else:
        cases = handwritten()
    for c in cases:
        if args.case is None or args.case == c.name:
            yield c


def failure_reports(failures, args, folder):
    traces = replay(failures, args.repeat, args.batch)
    reduced = minimize(failures, args.repeat, args.batch)
    for (s, m), trace, (small, models) in zip(failures, traces, reduced, strict=True):
        data = record(s, m)
        data.update(first_divergence=trace, minimal=record(small, models))
        name = Path(s.case.name).name
        path = folder / f"{name}.json"
        n = 1
        while path.exists():
            n += 1
            path = folder / f"{name}-{n}.json"
        write(path, data)


def check_patches(samples, baseline, known, totals, out):
    rows = compare(samples, experiment.EXPERIMENT / "_build/default", WORK / "fixed")
    for sample, before, after in zip(samples, baseline, rows, strict=True):
        issue = known.get(sample.case.name, (None,))[0]
        if not before and not after:
            totals["unchanged-pass"] += 1
            continue
        if before and not after:
            status = "resolved"
        elif issue and not ISSUES[issue]["patch"] and before == after:
            status = "open"
        else:
            status = "regression-or-unresolved"
        totals[status] += 1
        out.write(json.dumps({"name":sample.case.name, "result":status, "after":after})+"\n")


def check_regressions():
    for module in ("Regression", "Checks"):
        path = WORK / f"{module}.v"
        shutil.copyfile(Path("tests/rocq") / path.name, path)
        compile_rocq(path)


def run(args):
    start = monotonic()
    WORK.mkdir(exist_ok=True)
    os.environ["TMPDIR"] = str(WORK.resolve())
    prepare()
    if args.profile in ("proofs", "quick", "routine"):
        check_regressions()
    if args.profile == "proofs":
        print("Recorded regression theorems and harness checks passed.")
        return 0
    if (platform.system(), platform.machine(), sys.byteorder) != ("Linux", "aarch64", "little"):
        raise RuntimeError("Native tests require little-endian AArch64 Linux")
    call("gcc", "-O2", "-Wall", "-Wextra", "-Werror", "tests/native/worker.c",
         "tests/native/entry.S", "-o", WORK/"worker")
    if args.patches:
        experiment.build()
        prepare(experiment.EXPERIMENT/"_build/default", WORK/"fixed")
    known = load_registry()
    folder = Path(tempfile.mkdtemp(prefix=f"{args.profile}-", dir=WORK)).relative_to(Path.cwd())
    print(f"Writing reports to {folder}", flush=True)
    names = constructors()
    totals, issue_counts, patched = Counter(), Counter(), Counter()
    mnemonic, families, decoded = Counter(), Counter(), Counter()
    failures, seen, observed = [], set(), []
    cases_run, observations = 0, 0
    with (folder/"observations.jsonl").open("w") as log, (folder/"patches.jsonl").open("w") as patch_log:
        for group in batched(corpus(args), args.batch):
            cases = assemble(group)
            cases_run += len(cases)
            samples = observe([(c, len(c.words)) for c in cases], args.repeat)
            if args.profile != "fuzz":
                observed.extend(s for s in samples if s.case.name in PROOF_NAMES)
                seen.update(c.name for c in cases)
            # Count the decoder's tags for the actual words submitted to both
            # runners, separately from mnemonic and template occurrence counts.
            tags = decode_tags(sorted({w for c in cases for w in c.words}), names)
            for c in cases:
                families.update(c.families)
                mnemonic.update(a.split()[0] for a in c.asm)
                decoded.update(tags[w] for w in c.words)
            rows = compare(samples)
            if args.patches:
                check_patches(samples, rows, known, patched, patch_log)
            for s, models in zip(samples, rows, strict=True):
                name = s.case.name
                status = classify(s, models, known)
                issue = known[name][0] if name in known else None
                if issue:
                    issue_counts[issue] += 1
                totals[status] += 1
                observations += s.frequency
                log.write(json.dumps(dict(record(s, models), status=status, issue=issue))+"\n")
                if models:
                    failures.append((s, models))
                if status in ("new", "changed", "unexpected-pass") and totals[status] <= 5:
                    print(f"{name} {status}  {s.case.asm}", flush=True)
            log.flush()
            if len(failures) >= args.batch:
                failure_reports(failures, args, folder)
                failures.clear()
            if cases_run % (args.batch*4) == 0:
                print(f"Compared {cases_run} cases  {dict(totals)}", flush=True)
    if not cases_run:
        raise ValueError("No matching cases")
    if failures:
        failure_reports(failures, args, folder)
    if args.profile == "routine" and not (args.case or args.replay) and known.keys()-seen:
        raise ValueError(f"Missing registered cases {known.keys()-seen}")
    if PROOF_NAMES <= seen:
        path = WORK/"Observed.v"
        path.write_text(proofs(observed))
        compile_rocq(path)
        shutil.copyfile(path, folder/path.name)
    coverage = {f:{"submitted":families[f], "decoded":decoded[f],
                   "excluded":EXCLUDED.get(f)} for f in sorted(names)}
    write(folder/"coverage.json", {"constructors":coverage, "mnemonics":mnemonic,
                                  "undecoded":decoded["undecoded"],
                                  "untested":sorted(names-EXCLUDED.keys()-decoded.keys())})
    issues = {i: dict(ISSUES[i], count=count) for i, count in issue_counts.items()}
    summary = dict(profile=args.profile, seed=args.seed, cases=cases_run,
                   executions=observations, results=totals, issues=issues,
                   patched=patched, seconds=round(monotonic()-start, 2),
                   revision=call("git", "rev-parse", "HEAD").decode().strip(),
                   host=platform.machine(), kernel=platform.release(),
                   rocq=call("rocq", "--version").decode().splitlines()[0],
                   sail=call("sail", "--version").decode().strip())
    write(folder/"summary.json", summary)
    print(f"{cases_run} cases, {observations} executions, {summary['seconds']}s")
    print("Baseline", dict(totals))
    if patched:
        print("Proposed patches", dict(patched))
    print(f"Decoded {len(names & decoded.keys())} of {len(names-EXCLUDED.keys())} in-scope constructors")
    print(f"Reports in {folder}")
    return int(bool(totals["new"] or totals["changed"] or totals["unexpected-pass"]
                    or (args.strict and totals["known"]) or patched["regression-or-unresolved"]))


if __name__ == "__main__":
    try:
        sys.exit(run(options()))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Incomplete differential run. {exc}", file=sys.stderr)
        sys.exit(2)
