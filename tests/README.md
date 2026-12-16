# Running the differential suite

Follow the [setup instructions](../README.md) first. Run the commands below in the model checkout. Native tests need a little-endian AArch64 Linux
host, Python 3.12 or later, GCC and GNU binutils. The model build needs
the Sail and Rocq dependencies in the project's opam package. The tested
environment uses Sail 0.20.2, Rocq 9.1.1 and Dune 3.23.1. Make uses the
active environment if it finds `rocq`. Otherwise it runs the tools with
`opam exec --switch=sail-small-arm`. Set `DIFF_SWITCH` to choose another
installed switch. Patch experiments also need GNU patch.

| Command | What it checks |
|---|---|
| `make test-unit` | Python inventory, generation, diagnostic and registry checks |
| `make test-proof` | Recorded Rocq examples and negative checks without a native run |
| `make test-quick` | Handwritten witnesses, including faults and an exclusive pair |
| `make test` | Handwritten cases plus systematic operand and instruction variants |
| `make test DIFF_FLAGS=--strict` | Fail on every mismatch, including known ones |
| `make test-patches` | Compare the same native observations against both builds |
| `make fuzz SEED=42 COUNT=64 DIFF_FLAGS=--patches` | Random integer programs with a second model comparison |
| `make test DIFF_FLAGS='--case flags-chain'` | One named case |
| `make test DIFF_FLAGS='--case exclusive --repeat 100'` | Repeat the native exclusive operation 100 times |

The default fuzz count is 1,000. Larger counts such as `COUNT=100000` stream
through the same bounded batches. Use `DIFF_FLAGS='--batch 64'` to lower
the default batch size of 128. The cost of replay and reduction increases
with the number and length of failing programs. Start small on a model with
known failures. Allow only one suite invocation in the checkout at a time
because the worker and generated Rocq modules share build paths.

## Reading the evidence

Each invocation prints its report directory under `.diff/`. Keep those files private. Logs may contain local paths and summaries include kernel details. The work files in the top level of `.diff/`
are temporary. An unsuccessful comparison still produces reports. A missing
summary means the run did not finish.

* `summary.json` gives the baseline verdicts, environment, elapsed time and
  patch results. A case may produce several distinct observations. Execution
  counts include repetitions and exclude diagnostic reruns.
* `observations.jsonl` records assembly, exact words, initial state, native
  result, Linux signal number, signal code and address, frequency and verdict.
  `models` contains candidate states on mismatches. An empty list means
  Rocq accepted the observation.
* `coverage.json` counts submitted mnemonic occurrences and actual decoder
  tags for the submitted words. Branches can skip a submitted instruction.
  A decoder assertion counts as undecoded. Counts do not establish that
  every path through the executor ran.
* Each mismatch has a JSON file with the original observation, first
  divergent prefix, reduced witness and per-field pairs in hardware then
  model order. The instruction index is zero-based.
* `Observed.v` contains fresh example proofs when all selected cases ran.
  The tracked [Regression.v](rocq/Regression.v) preserves a fixed set of
  observations independently of the current native run.
* `patches.jsonl` lists changes and outstanding differences during patch runs.
  The scratch build in `.diff/experiment/` receives all five patches together.

Replay a saved file by substituting the printed report path for RUN.

```sh
make test-quick DIFF_FLAGS='--replay .diff/RUN/flags-chain.json'
make test-quick DIFF_FLAGS='--replay .diff/RUN/flags-chain.json --reduced'
```

Only replay trusted suite artifacts. The runner reassembles and verifies
the saved words, then executes them as native code. Forking and an alarm
isolate ordinary faults and hangs. They do not isolate malicious code.
The reduced case has different inputs or words and can trigger a changed
verdict against the registry entry for the original case.

The input vector is X0 through X30, SP, NZCV as a nibble, then 32 bytes at
increasing addresses from 0x50000000. Outputs prepend termination and PC.
The names of termination codes are in [engine.py](engine.py). Normal
termination uses a sentinel BRK at the end of code starting at 0x40000100.
An intentional BRK within the program remains a breakpoint. The signal
handler runs on a separate stack. The assembly stub restores the worker's
thread pointer before C handles a signal.

## What the runner checks

[Harness.v](rocq/Harness.v) steps the generated decoder and executor.
Its prompt handler provides zero-initialized EL0 system state, little-endian
memory, the finite code image and two possible exclusive-store outcomes.
The unused undefined Boolean in translation fault metadata is fixed to
false. The suite does not model an MMU, cache visibility, interrupt delivery,
concurrency or the physical exclusive monitors. The null access exercises
the environment's unmapped-memory policy. The UDF test maps the decoder's
Unallocated result to an undefined instruction. Unimplemented model exits
remain discrepancies even when Linux also signals.

The native worker repeats exclusive tests eight times by default. Rocq
checks each distinct observation, including failure status and unchanged
memory. Frequencies are evidence from this host. A model that allows extra
outcomes could still pass. Linux delivery of alignment faults, CRC support
and access to cache maintenance instructions can differ across hosts.

[Cases](cases.py) cover handwritten fragments, systematically varied A64
encodings and seeded integer programs of one to eight instructions. The
generator bounds memory operands and forward branches. The suite exercises
WFE after SEVL and avoids unbounded WFI, privileged operations, system
calls, simulator controls and unimplemented generic system instructions.
The constructor exclusions are listed in `EXCLUDED`. SIMD decoder stubs
have no implemented AST instruction. A family hit does not exhaust its
operand combinations or aliases.

Replay installs breakpoints at successively later instruction boundaries.
It can observe wrong branch targets even when both executions ultimately
reach the end. The reducer tries deleting individual instructions and
zeroing input groups. It checks the termination classes, differing fields,
flag delta and failing word for model errors after each candidate. It keeps
branch, addressing, wait and exclusive dependencies intact. Reduction is
heuristic and does not guarantee a globally minimal witness.

## Reviewing discrepancies

[issues.json](issues.json) documents the reproducer name and corresponding
patch or open gap. [known.tsv](known.tsv) stores case name, issue ID and a
SHA-256 digest of instruction words, initial values, observed output and
candidate model states. A new case, changed mismatch or unexpected pass
fails the baseline check. In strict mode every discrepancy fails. A patch
run additionally fails if a proposed fix leaves a targeted discrepancy
or introduces a regression. The baseline verdict still applies. Fuzz cases
are unregistered even when their cause is familiar.

Inspect a new counterexample before assigning an issue. Add a small
handwritten reproducer and a separately reviewable patch where appropriate.
Use `registry.fingerprint` on the reviewed sample and model results to
record an exact known observation. Test commands never update the registry.
A passing proof certifies the computed comparison with a recorded result.
It assumes correct observation, case encoding and environment semantics.
