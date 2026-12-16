"""Trusted A64 templates. Each assembly line emits exactly one word."""
from dataclasses import dataclass, replace
import random
import re
from pathlib import Path

CODE, DATA = 0x40000100, 0x50000000
DEFAULT = (*range(20), DATA, *range(21, 31), DATA + 16, 11, *range(32))
MASK = (1 << 64) - 1


@dataclass(frozen=True)
class Case:
    name: str
    asm: tuple[str, ...]
    families: tuple[str, ...]
    initial: tuple[int, ...] = DEFAULT
    repeat: bool = False
    words: tuple[int, ...] = ()

    def with_inputs(self, changes):
        xs = list(self.initial)
        for i, value in changes.items():
            xs[i] = value & MASK
        return replace(self, initial=tuple(xs))


def case(name, instructions, **kwargs):
    families, asm = zip(*instructions)
    return Case(name, asm, families, **kwargs)


def handwritten():
    yield case("add", [("AddSubShiftedRegister", "add x0,x1,x2")])
    yield case("carry", [("AddSubImmediate", "adds x0,x1,#1")]).with_inputs({1: MASK})
    yield case("flags-chain", [
        ("AddSubImmediate", "add x4,x1,#1"),
        ("AddSubImmediate", "subs x5,x4,#2"),
        ("AddSubCarry", "adc x6,x1,x2"),
        ("Hint", "nop")])
    yield case("stack", [("AddSubImmediate", "sub sp,sp,#16"),
                         ("LoadStorePair", "stp x29,x30,[sp]"),
                         ("LoadStorePair", "ldp x7,x8,[sp],#16")])
    yield case("load", [("LoadImmediate", "ldr x30,[x20,#8]")])
    yield case("store", [("LoadImmediate", "str w3,[x20,#12]")]).with_inputs({3: 0xdeadbeef})
    yield case("branch", [("CompareAndBranch", "cbnz x1,.+8"),
                          ("AddSubImmediate", "add x2,x2,#1"),
                          ("LogicalShiftedRegister", "eor x0,x1,x2")])
    yield case("exclusive", [("LoadStoreAcqExc", "ldaxr x4,[x20]"),
                             ("LoadStoreAcqExc", "stlxr w5,x2,[x20]")], repeat=True)
    yield case("undefined", [("Unallocated", "udf #0")])
    yield case("data-abort", [("LoadImmediate", "ldr x0,[x1]")]).with_inputs({1: 0})
    yield case("breakpoint", [("DebugBreakpoint", "brk #7")])
    yield case("wide", [("MoveWide", "movz x0,#1,lsl #48")])
    yield case("extend", [("AddSubExtendRegister", "add x0,x1,x2,uxtx #1")])
    yield case("nzcv-readback", [("MoveSystemRegister", "msr nzcv,x1"),
                                  ("MoveSystemRegister", "mrs x0,nzcv")])
    yield case("link-target", [("BranchRegister", "blr x30"),
                               ("AddSubImmediate", "add x0,x0,#1")]).with_inputs({30: CODE + 8})


def integer_templates():
    for p, bits in (("w", 32), ("x", 64)):
        args = f"{p}0,{p}1,{p}2"
        for op in ("add", "sub", "adds", "subs"):
            for imm in ("#0", "#4095", "#1,lsl #12"):
                yield "AddSubImmediate", f"{op} {p}0,{p}1,{imm}"
            for shift in ("lsl #0", f"lsr #{bits-1}", "asr #1"):
                yield "AddSubShiftedRegister", f"{op} {args},{shift}"
            for ext in ("uxtb", "uxth", "sxtb", "sxth", "uxtw", "sxtw", "uxtx", "sxtx"):
                src = "x" if bits == 64 and ext.endswith("x") else "w"
                yield "AddSubExtendRegister", f"{op} {p}0,{p}1,{src}2,{ext} #2"
        for op in ("adc", "sbc", "adcs", "sbcs"):
            yield "AddSubCarry", f"{op} {args}"
        for op in ("and", "ands", "orr", "eor", "bic", "bics", "orn", "eon"):
            yield "LogicalShiftedRegister", f"{op} {args},ror #7"
            if op in ("and", "ands", "orr", "eor"):
                for imm in ("#1", "#0xff00", "#0x55555555"):
                    yield "LogicalImmediate", f"{op} {p}0,{p}1,{imm if bits == 32 or imm != '#0x55555555' else '#0x5555555555555555'}"
        for op in ("movz", "movn", "movk"):
            for shift in range(0, bits, 16):
                yield "MoveWide", f"{op} {p}0,#0xbeef,lsl #{shift}"
        for op in ("ubfm", "sbfm", "bfm"):
            for r, s in ((0, 7), (bits-1, 3), (1, bits-1)):
                yield "BitfieldMove", f"{op} {p}0,{p}1,#{r},#{s}"
        for shift in (0, 1, bits-1):
            yield "ExtractRegister", f"extr {args},#{shift}"
        for op in ("ccmp", "ccmn"):
            yield "ConditionalCompareRegister", f"{op} {p}1,{p}2,#7,ne"
            yield "ConditionalCompareImmediate", f"{op} {p}1,#31,#3,eq"
        for op in ("csel", "csinc", "csinv", "csneg"):
            yield "ConditionalSelect", f"{op} {args},lt"
        for op in ("rev", "rev16", "rbit", "clz", "cls"):
            yield ("CountLeading" if op.startswith("c") else "Reverse"), f"{op} {p}0,{p}1"
        for op in ("udiv", "sdiv", "lslv", "lsrv", "asrv", "rorv"):
            yield ("Division" if op.endswith("div") else "Shift"), f"{op} {args}"
        for op in ("madd", "msub"):
            yield "MultiplyAddSub", f"{op} {args},{p}3"
    yield "Reverse", "rev32 x0,x1"
    for sign in "us":
        yield "MultiplyHigh", f"{sign}mulh x0,x1,x2"
        for op in ("maddl", "msubl"):
            yield "MultiplyAddSubLong", f"{sign}{op} x0,w1,w2,x3"
    for variant in ("", "c"):
        for size in "bhwx":
            yield "CRC", f"crc32{variant}{size} w0,w1,{'x' if size == 'x' else 'w'}2"


def memory_templates():
    for op, types in (("ldr", "wx"), ("str", "wx"), ("ldrb", "w"), ("ldrh", "w"),
                      ("ldrsb", "wx"), ("ldrsh", "wx"), ("ldrsw", "x"),
                      ("strb", "w"), ("strh", "w")):
        for p in types:
            for addr in ("[x20,#8]", "[x20],#8", "[x20,#8]!", "[sp,#-8]"):
                yield "LoadImmediate", f"{op} {p}0,{addr}"
            for addr in ("[x20,x2]", "[x20,w2,uxtw]", "[x20,w2,sxtw]"):
                yield "LoadRegister", f"{op} {p}0,{addr}"
            for infix in ("ur", "tr"):
                yield "LoadImmediate", f"{op[:2]}{infix}{op[3:]} {p}0,[x20,#1]"
    for p in "wx":
        for op in ("ldp", "stp"):
            for addr in ("[x20]", "[sp,#-16]!", "[x20],#16"):
                yield "LoadStorePair", f"{op} {p}1,{p}2,{addr}"
            yield "LoadStorePairNonTemp", f"{op[:2]}np {p}1,{p}2,[x20]"
    yield "LoadStorePair", "ldpsw x1,x2,[x20]"
    for op in ("ldr w0", "ldrsw x0", "prfm pldl1keep"):
        yield "LoadLiteral", f"{op},."
    yield "LoadImmediate", "prfm pldl1keep,[x20]"
    yield "LoadImmediate", "prfum pldl1keep,[x20,#1]"
    yield "LoadRegister", "prfm pldl1keep,[x20,w2,uxtw]"
    for suffix, p in (("b", "w"), ("h", "w"), ("", "w"), ("", "x")):
        for op in ("ldar", "stlr"):
            yield "LoadStoreAcqExc", f"{op}{suffix} {p}0,[x20]"


def systematic():
    operands = [(0, 0), (MASK, 1), (1 << 63, MASK), (0x7fffffff, 1),
                (0x80000000, 32), (0x123456789abcdef0, 63)]
    for i, entry in enumerate(integer_templates()):
        for j, (a, b) in enumerate(operands):
            yield case(f"integer-{i}-{j}", [entry]).with_inputs({1:a, 2:b, 32:j*3})
    for cond in "eq ne cs cc mi pl vs vc hi ls ge lt gt le al nv".split():
        for flags in range(16):
            yield case(f"cond-{cond}-{flags}", [
                ("ConditionalSelect", f"csel x0,x1,x2,{cond}")]).with_inputs({32: flags})
        for flags in (0, 15):
            yield case(f"branch-{cond}-{flags}", [
                ("BranchConditional", f"b.{cond} .+8"), ("Hint", "nop")]).with_inputs({32: flags})
    for i, entry in enumerate(memory_templates()):
        yield case(f"memory-{i}", [entry]).with_inputs({0: 0x9876543210abcdef})
    yield case("literal64", [("LoadLiteral", "ldr x0,."), ("Hint", "nop")])
    for j, (suffix, p) in enumerate((("b", "w"), ("h", "w"), ("", "w"), ("", "x"),
                                     ("p", "w"), ("p", "x"))):
        for order in (False, True):
            regs = f"{p}4,{p}5" if suffix == "p" else f"{p}4"
            src = f"{p}2,{p}3" if suffix == "p" else f"{p}2"
            rd = ("ldax" if order else "ldx") + ("p" if suffix == "p" else "r"+suffix)
            wr = ("stlx" if order else "stx") + ("p" if suffix == "p" else "r"+suffix)
            yield case(f"exclusive-{j}-{int(order)}", [
                ("LoadStoreAcqExc", f"{rd} {regs},[x20]"),
                ("LoadStoreAcqExc", f"{wr} w6,{src},[x20]")], repeat=True)
    yield case("clear-monitor", [("LoadStoreAcqExc", "ldxr x4,[x20]"),
                                 ("ClearExclusiveMonitor", "clrex"),
                                 ("LoadStoreAcqExc", "stxr w5,x1,[x20]")], repeat=True)
    yield case("event-wait", [("Hint", "sevl"), ("Hint", "wfe")])
    yield case("tls", [("MoveSystemRegister", "msr tpidr_el0,x2"),
                       ("MoveSystemRegister", "mrs x1,tpidr_el0")])
    yield case("alignment", [("LoadStoreAcqExc", "ldxr x0,[x20]")]).with_inputs({20: DATA+1})
    for group, ops in [
        ("Barrier", ["isb"] + [f"{b} {d}" for b in ("dmb", "dsb") for d in
            "sy ld st ish ishld ishst osh oshld oshst nsh nshld nshst".split()]),
        ("ClearExclusiveMonitor", ["clrex"]),
        ("Hint", ["nop", "yield", "sev", "sevl"]),
        ("MoveSystemRegister", ["mrs x0,nzcv", "msr nzcv,x1", "mrs x3,tpidr_el0"]),
        ("DataCache", ["dc cvau,x20"]), ("InstructionCache", ["ic ivau,x20"]),
        ("Address", ["adr x0,.+12", "adrp x0,."]),
        ("AddSubImmediate", ["add sp,sp,#16", "add x1,sp,#8", "subs xzr,x1,#1"])]:
        for i, op in enumerate(ops):
            yield case(f"{group}-{i}", [(group, op)])
    for group, ops in [
        ("CompareAndBranch", ["cbz x0,", "cbnz w0,"]),
        ("TestBitAndBranch", ["tbz x0,#63,", "tbnz w0,#0,"]),
        ("BranchImmediate", ["bl ", "b "]),
        ("BranchRegister", ["br x8", "blr x8", "ret x8"])]:
        for i, op in enumerate(ops):
            for x in (0, MASK):
                insn = op if group == "BranchRegister" else op+".+8"
                yield case(f"{group}-{i}-{int(bool(x))}", [
                    (group, insn), ("AddSubImmediate", "add x3,x3,#1")]).with_inputs({0:x, 8:CODE+8})


def fuzz(seed, count):
    rng = random.Random(seed)
    pool = list(integer_templates())
    for i in range(count):
        ops = []
        for _ in range(rng.randint(1, 8)):
            family, insn = rng.choice(pool)
            registers = rng.sample(range(12), 4)
            insn = re.sub(r"([wx])([0-3])\b",
                          lambda m: m[1]+str(registers[int(m[2])]), insn)
            ops.append((family, insn))
        xs = {r: rng.getrandbits(64) for r in range(12)}
        xs[32] = rng.randrange(16)
        yield case(f"fuzz-{seed}-{i}", ops).with_inputs(xs)


EXCLUDED = {
    **dict.fromkeys(["ImplementationDefinedTestBeginEnd", "ImplementationDefinedStopFetching",
                     "ImplementationDefinedThreadStart"], "simulator control"),
    **dict.fromkeys(["TMStart", "TMCommit", "TMAbort", "TMTest"], "dummy transactional extension"),
    "GenerateExceptionEL1": "SVC enters the Linux syscall interface",
    "GenerateExceptionEL2": "privileged HVC", "GenerateExceptionEL3": "privileged SMC",
    "ExternalDebugBreakpoint": "halting debug", "DebugSwitchToExceptionLevel": "debug state",
    "DebugRestorePState": "debug state", "ExceptionReturn": "privileged return",
    "MoveSystemImmediate": "privileged DAIF and SPSel",
    "System": "generic SYS and SYSL are model stubs",
}


def constructors():
    body = Path("armV8.sail").read_text().split("union ast =")[1].split("\n}")[0]
    return set(re.findall(r"^  (\w+)\s*:", body, flags=re.M))
