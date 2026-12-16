# Small Arm differential tests

Compare AArch64 instructions on Linux with the Rocq model generated from
[Small Arm at `d6b7c9c`](https://github.com/rems-project/sail-small-arm/tree/d6b7c9cf86adaa479492b3881884b190a48f385b).
The suite checks X0 through X30, SP, NZCV, PC, 32 data bytes and the reason
execution stopped. The [five short examples](tests/EXAMPLES.md) show where
the baseline disagrees with the observed hardware results.

## Setup

Use a fresh checkout of this test suite. See the [suite guide](tests/README.md)
for the dependencies. The following commands create a separate, ignored
checkout for the model and attach the tests to it.

```sh
git clone https://github.com/rems-project/sail-small-arm.git .model
git -C .model checkout --detach d6b7c9cf86adaa479492b3881884b190a48f385b
git -C .model apply ../build.patch
ln -s ../tests .model/tests
cd .model
make test-quick
```

The build patch adds the test targets and declares Rocq dependencies.
The original Sail definitions remain intact. Run `make test-proof` to check
the recorded regressions without native AArch64 execution, `make test`
for the full systematic run or `make test-patches` to compare the baseline
with the proposed changes. Run all of these commands in `.model/`.

## Interpretation

The baseline contains known discrepancies. The ordinary run accepts
exact matches to the reviewed registry. Use `make test DIFF_FLAGS=--strict`
to fail on any difference. Only execute trusted cases. The worker runs
assembled instructions on the host.

* [Results and proposed fixes](tests/RESULTS.md)
* [Test design and limitations](DESIGN.md)
* [Running and diagnosing tests](tests/README.md)
* [Upstream source notice](UPSTREAM-NOTICE.txt)
