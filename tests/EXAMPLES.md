# Five Small Arm bugs in one or two instructions

**One instruction exposes four of the five bugs.** Only SA04 requires
writing NZCV and reading it back. Each example compares the
local AArch64 Linux host with the Rocq model generated from Small Arm
`d6b7c9c` and starts from an independent state.

## SA01 · Adding zero to zero sets carry and overflow

```asm
ADDS X0, XZR, XZR
```

| Hardware | Small Arm |
|---|---|
| `X0 = 0`, `NZCV = 0100` | `X0 = 0`, `NZCV = 0111` |

Both operands are zero. Only the zero flag should be set.
[AddWithCarry](https://github.com/rems-project/sail-small-arm/blob/d6b7c9cf86adaa479492b3881884b190a48f385b/armV8_common_lib.sail#L527-L535) also sets carry and
signed overflow because both checks are reversed.

## SA02 · A valid 16-bit shift is rejected

```asm
MOVZ W0, #1, LSL #16
```

| Hardware | Small Arm |
|---|---|
| `W0 = 0x00010000` | Decoder assertion fails |

The 16-bit value fits exactly in the upper half of the 32-bit register.
The [decoder](https://github.com/rems-project/sail-small-arm/blob/d6b7c9cf86adaa479492b3881884b190a48f385b/armV8.sail#L1853-L1857) requires the shift to be less than 16.

## SA03 · Adding a full-width operand triggers an assertion

Start with `X1 = 0` and `X2 = 1`.

```asm
ADD X0, X1, X2, UXTX
```

| Hardware | Small Arm |
|---|---|
| `X0 = 1` | Register extension assertion fails |

`UXTX` uses all 64 bits of X2. The value already fits, but
[ExtendReg](https://github.com/rems-project/sail-small-arm/blob/d6b7c9cf86adaa479492b3881884b190a48f385b/armV8_A64_lib.sail#L803-L807) requires the operand to be
strictly narrower than the destination.

## SA04 · A reserved bit survives an NZCV write

Start with `X1 = 1`. This sets only bit 0, outside the four flags in bits 31–28.

```asm
MSR NZCV, X1
MRS X0, NZCV
```

| Hardware | Small Arm |
|---|---|
| `X0 = 0` | `X0 = 1` |

Small Arm [stores all 32 low bits](https://github.com/rems-project/sail-small-arm/blob/d6b7c9cf86adaa479492b3881884b190a48f385b/armV8_A64_lib.sail#L748-L750) and
[reads them back](https://github.com/rems-project/sail-small-arm/blob/d6b7c9cf86adaa479492b3881884b190a48f385b/armV8_A64_lib.sail#L733-L735). The second instruction
makes the extra bit visible in X0.

## SA05 · BLR X30 overwrites its branch target

Start with `PC = 0x40000100` and `X30 = 0x40000108`. Check the PC
immediately after the call.

```asm
BLR X30
```

| Hardware | Small Arm |
|---|---|
| Next PC = `0x40000108` | Next PC = `0x40000104` |

Hardware reads the target from X30 before saving the return address
`0x40000104` in that same register. Small Arm saves the return address
first, then reads it as the target. The call skips the function.

The [source comment](https://github.com/rems-project/sail-small-arm/blob/d6b7c9cf86adaa479492b3881884b190a48f385b/armV8.sail#L684-L690) explains that the authors
deliberately reordered these operations for the `MP+dmb.sy+blr-addr`
concurrency test. When X30 holds both addresses, that ordering produces
the wrong next PC in sequential execution.
