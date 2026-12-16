// Copied immediately before the test. No relocations or reserved registers.
.text
.balign 4
.global entry_start, entry_end
entry_start:
    clrex
    msr tpidr_el0, xzr
    ldr x1, [x0, #248]
    mov sp, x1
    ldr x1, [x0, #256]
    lsl x1, x1, #28
    msr nzcv, x1
    ldp x1, x2, [x0, #8]
    ldp x3, x4, [x0, #24]
    ldp x5, x6, [x0, #40]
    ldp x7, x8, [x0, #56]
    ldp x9, x10, [x0, #72]
    ldp x11, x12, [x0, #88]
    ldp x13, x14, [x0, #104]
    ldp x15, x16, [x0, #120]
    ldp x17, x18, [x0, #136]
    ldp x19, x20, [x0, #152]
    ldp x21, x22, [x0, #168]
    ldp x23, x24, [x0, #184]
    ldp x25, x26, [x0, #200]
    ldp x27, x28, [x0, #216]
    ldp x29, x30, [x0, #232]
    ldr x0, [x0]
entry_end:

// The kernel has already saved all tested registers in ucontext.
.global capture_signal
capture_signal:
    adrp x3, saved_tls
    ldr x3, [x3, :lo12:saved_tls]
    msr tpidr_el0, x3
    b capture
.section .note.GNU-stack,"",%progbits
