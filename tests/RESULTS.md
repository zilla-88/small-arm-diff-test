# Local AArch64 comparison

See [one- and two-instruction examples](EXAMPLES.md) for a short explanation
of the five bugs (SA01–SA05), including the `BLR X30` branch target error.

The baseline was generated from Small Arm `d6b7c9c` with Sail 0.20.2 and
Rocq 9.1.1. The reference was the local AArch64 Linux host. The same
recorded observations were evaluated against a second build with the
five proposed patches applied together.

| Run | Cases | Baseline matches | Baseline differences | Differences after patches |
|---|---:|---:|---:|---:|
| Handwritten and systematic | 2,080 | 1,548 | 532 | 2 |
| Random, seed 42 | 64 | 19 | 45 | 0 |

The routine run included 2,178 primary native observations. Each of the
14 repeated cases produced one distinct result in eight attempts.

The routine corpus submitted 538 distinct words covering 155 assembly
mnemonics. The generated decoder returned at least one instance of all 40
in-scope constructors. Sixteen other constructors were excluded. Ten
distinct wide-move words across 55 cases failed during decode. These are
selected tests and do not estimate an error rate for arbitrary programs.

## Registered observations

Use `make test DIFF_FLAGS='--case NAME'` with the witness name below.

| ID | Witness | Cases | Observation | Proposed change |
|---|---|---:|---|---|
| SA01 | `carry` | 315 | ADD of one to the maximum 64-bit value gives NZCV 6 on hardware and 5 in Small Arm | [Correct C and V](patches/flags.patch) |
| SA02 | `wide` | 55 | The decoder rejects valid high shifts on MOVZ, MOVN and MOVK | [Check the 16-bit field fits](patches/wide.patch) |
| SA03 | `extend` | 158 | Full-width extended operands trigger assertions in arithmetic and register-indexed addressing | [Handle equal widths](patches/extend.patch) |
| SA04 | `nzcv-readback` | 1 | Writing 1 to NZCV and reading it back gives 0 on hardware and 1 in the model | [Mask reserved bits](patches/nzcv.patch) |
| SA05 | `link-target` | 1 | BLR X30 branches to the newly written link in the model | [Read the target first](patches/link.patch) |
| SA06 | `breakpoint` | 1 | Linux delivered SIGTRAP and the model exited through its missing breakpoint implementation | Open |
| SA07 | `alignment` | 1 | The host completed an unaligned LDXR while the model reached its unimplemented abort path | Open and host dependent |

The five changes resolved 530 discrepancies without losing any of the
1,548 previous matches. The BLR change reverses an intentional reordering
for a concurrency test. Its validation here is limited to sequential
execution. The two open items require more exception or platform modeling.

The four instructions in `flags-chain` demonstrate propagation. SUBS first
diverged on NZCV. The following ADC put 4 in X6 on hardware and 3 in the
model. The reducer kept just those two instructions. In `link-target` the
first divergent PC was 0x40000108 on hardware and 0x40000104 in the model.

Strict quick testing returned failure for all seven registered differences
in the 15 handwritten cases. The ordinary quick profile accepted the exact
known results. The fuzz command returned failure because the 45 randomized
mismatches were unregistered. Those are observations, not 45 independent
bugs. The five proposed patches eliminated all 45 in the second build.
