/* Disposable bare-metal fixture: no Linux boot or module entry execution. */
.section .text.start,"ax"
.global _start
_start:
    msr daifset, #15
    ldr x0, =fixture_vectors
    msr vbar_el1, x0
    isb
    ldr x0, =0x40800000
    mov sp, x0
    /* Identity map QEMU RAM as normal memory (unaligned ELF accesses),
     * UART/low peripherals as Device. No MC7510 page tables or kernel boot. */
    ldr x0, =fixture_l1
    msr ttbr0_el1, x0
    mov x0, #0xff
    msr mair_el1, x0
    ldr x0, =0x803519
    msr tcr_el1, x0
    dsb sy
    isb
    mrs x0, sctlr_el1
    bic x0, x0, #2
    orr x0, x0, #1
    msr sctlr_el1, x0
    isb
    bl fixture_main
1:  wfe
    b 1b

.section .data,"aw"
.balign 4096
fixture_l1:
    .quad 0x405
    .quad 0x40000701
    .zero 4080

.section .text.vectors,"ax"
.balign 2048
fixture_vectors:
.rept 16
    b fixture_exception_entry
    .space 124
.endr
fixture_exception_entry:
    mrs x0, esr_el1
    mrs x1, elr_el1
    mrs x2, far_el1
    b fixture_exception
