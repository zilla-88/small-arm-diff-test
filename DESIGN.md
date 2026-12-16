# Small Arm differential testing

## Scope and evidence

Run the same A64 instruction words on a local little-endian AArch64 Linux CPU
and the Rocq model generated from this checkout. Use one thread. Include
single instructions, bounded forward programs, flags, branches, memory,
barriers, exclusive accesses and fault probes. Cover the user-executable
subset of the Sail decoder. Report coverage by constructor and mnemonic,
including exclusions and cases still untested. Instruction coverage does
not imply coverage of all encodings or architectural conformance.

Python owns generation, assembly, isolation, diagnostics and reporting.
Rocq decides whether a recorded result belongs to the set of modeled
outcomes. Selected regression theorems attest to that same predicate for
specific observations. They assume the recorded inputs and outputs are
faithful. Nothing here proves the hardware or the model correct.

## Case contract

A case identifies its source, seed or enumeration index, assembly, exact
words, initial X0 through X30, SP, four NZCV bits and a bounded data window.
Use common addresses for instructions and data. Reserve a data register
for addressing only in templates that need it. Supply a controlled stack
pointer. Compare every register, SP, flags, PC, every byte in the window
and the termination class, even when only one register should change.
Capture raw Linux fault metadata separately. The generated code and initial
state must be sufficient for replay without regenerating a random stream.

Use handwritten witnesses, systematic variations of operand widths,
values, shifts, addressing modes and condition codes, and deterministic
random sequences. Keep branch targets forward and bounded. Do not generate
arbitrary system calls, privileged operations, unbounded waits, unconstrained
memory references or arbitrary binary fuzz inputs. Only run trusted cases.
A subprocess protects the runner from ordinary test faults, not malicious code.

## Hardware

Assemble once with GNU binutils. A C worker forks a fresh child for each
observation. The child maps private data and code without replacing existing
mappings. Transition code from writable to executable. An assembly entry
sequence restores all inputs and falls directly into the program. A terminal
breakpoint saves state through a Linux signal context on an alternate stack.
Distinguish that sentinel by its address from an intentional breakpoint.
Bound execution time and treat harness failures as infrastructure errors.
Preserve exactly the same code addresses across native and model execution.

## Rocq

Build the Sail sources with Dune. Step the generated decoder and executor
from AArch64 EL0, using the current PC for PC-relative instructions and
falling through by four bytes unless the model writes PC. Supply the
external memory interface in little-endian byte order. Restrict accesses
to the test window and read-only instruction region. The harness supplies
a bounded memory environment, not an MMU. Keep model exits, unsupported
effects and fuel exhaustion distinct from architectural faults.
A missing exception implementation must never count as a matching fault.

Branch on the model's exclusive success prompt. Repeat native exclusive
tests, group identical observations, and check every distinct outcome for
membership. Report frequencies without requiring all possible outcomes to
occur. This does not test concurrent ordering or establish monitor fidelity.

## Diagnosis and reproducibility

Compare final states first. On divergence, replay increasing prefixes from
the same initial state. Stop at the first differing executed instruction,
including a wrong next PC. Preserve the original program, observations,
candidate states, difference by field and minimized witness. Reduce
instructions and initial values only when a new hardware and model run
preserves the discrepancy. Keep constrained addresses valid. A replay of
a nondeterministic outcome can fail to reproduce it, which must be visible.

Keep Sail unchanged in the baseline. Give known issues stable IDs,
explanations, reproducers and proposed patch paths where available.
Recognize only documented results, flag changed outcomes and unexpected
passes, and offer strict mode that fails on every discrepancy. Validate
patches separately against the same observations. Never accept new
mismatches merely because a related mnemonic has an open issue.

## Operating profiles

Provide quick smoke and proof checks, a routine systematic run, and
configurable seeded fuzzing. Bound batch size so memory use stays independent
of the requested fuzz count apart from reporting. Preserve replay and
coverage artifacts in the checkout. Report failure clearly on a missing
tool, invalid observation, unsuccessful build or incomplete comparison.
