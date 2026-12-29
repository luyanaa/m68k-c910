# Pass 2b exception-path matrix: expt_vld=1 flow through AIQ0 with varied ALU pressure.
# Self-checking RV64 program: repeated illegal/ebreak/ecall/misaligned traps inside a
# real mtvec/vector_table handler-returning flow (mepc+4 fixup), interleaved with dense
# integer/mul ALU pressure; final register values and trap count checked post-trap.
# Accumulators avoid x13/x14/x15 (clobbered/sign-extended by crt0 trap dispatcher).
.text
.align 6
.global main
.macro INSTALL_TRAP CAUSE
  la x5, vector_table
  la x6, trap_handler
  addi x6, x6, 4          # crt0 __synchronous_exception subtracts 4
  li x7, \CAUSE
  slli x7, x7, 3
  add x5, x5, x7
  sd x6, 0(x5)
.endm
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI
  # mtvec configured by crt0 to __trap_handler; install dispatch entries like
  # existing `exception` case: illegal=2, ebreak=3, misalign-load=4,
  # misalign-store=6, M-ecall=11 -> shared returning handler.
  INSTALL_TRAP 2
  INSTALL_TRAP 3
  INSTALL_TRAP 4
  INSTALL_TRAP 6
  INSTALL_TRAP 11
  li x31, 0                 # trap counter (handler increments; main never writes)
  li x7, 0x123456789abcdef
  li x8, 0xfedcba9876543210
  li x9, 0xf0f0f0f0f0f0f0f
  li x10, 0xff00ff00ff00ff
  li x11, 0x1111111111111111
  li x12, 0x2222222222222222
  li x16, 0x3333333333333333
  li x17, 0x4444444444444444
  li x18, 0x5555555555555555
  li x19, 0x6666666666666666
  li x20, 0x7777777777777777
  li x21, 0x8888888888888888
  li x22, 0x9999999999999999
  li x23, 0xaaaaaaaaaaaaaaaa
  li x24, 0xbbbbbbbbbbbbbbbb
  li x25, 0xcccccccccccccccc
  li x26, 0xdddddddddddddddd
  li x27, 0xeeeeeeeeeeeeeeee
  li x28, 0x1234567890abcdef
  li x29, 0xfedcba987654321
  li x5, 8
expt_undef_loop:
  add x7, x7, x8
  sub x9, x9, x10
  xor x11, x11, x12
  or x16, x16, x17
  and x18, x18, x19
  slli x20, x20, 1
  srli x21, x21, 1
  srai x22, x22, 1
  slt x23, x7, x8
  sltu x24, x9, x10
  mul x25, x25, x7
  mulh x26, x26, x8
  add x27, x27, x28
  sub x28, x28, x29
  xor x29, x29, x7
  addi x7, x7, 1
  addiw x8, x8, 1
  slli x9, x9, 1
  srli x10, x10, 1
  or x11, x11, x27
  .word 0xffffffff   # canonical undefined 32-bit illegal
  and x12, x12, x28
  add x16, x16, x29
  sub x17, x17, x7
  xor x18, x18, x8
  add x19, x19, x9
  addi x5, x5, -1
  bnez x5, expt_undef_loop
  li x5, 8
expt_minraw_loop:
  add x7, x7, x8
  sub x9, x9, x10
  xor x11, x11, x12
  or x16, x16, x17
  and x18, x18, x19
  slli x20, x20, 1
  srli x21, x21, 1
  srai x22, x22, 1
  slt x23, x7, x8
  sltu x24, x9, x10
  mul x25, x25, x7
  mulh x26, x26, x8
  add x27, x27, x28
  sub x28, x28, x29
  xor x29, x29, x7
  addi x7, x7, 1
  addiw x8, x8, 1
  slli x9, x9, 1
  srli x10, x10, 1
  or x11, x11, x27
  .word 0x403120b3   # T-Head pseudo min raw (illegal raw, role!=AMO_ALU)
  and x12, x12, x28
  add x16, x16, x29
  sub x17, x17, x7
  xor x18, x18, x8
  add x19, x19, x9
  addi x5, x5, -1
  bnez x5, expt_minraw_loop
  li x5, 8
expt_srriw_loop:
  add x7, x7, x8
  sub x9, x9, x10
  xor x11, x11, x12
  or x16, x16, x17
  and x18, x18, x19
  slli x20, x20, 1
  srli x21, x21, 1
  srai x22, x22, 1
  slt x23, x7, x8
  sltu x24, x9, x10
  mul x25, x25, x7
  mulh x26, x26, x8
  add x27, x27, x28
  sub x28, x28, x29
  xor x29, x29, x7
  addi x7, x7, 1
  addiw x8, x8, 1
  slli x9, x9, 1
  srli x10, x10, 1
  or x11, x11, x27
  .word 0x1601108b   # T-Head srriw bit25=1 illegal
  and x12, x12, x28
  add x16, x16, x29
  sub x17, x17, x7
  xor x18, x18, x8
  add x19, x19, x9
  addi x5, x5, -1
  bnez x5, expt_srriw_loop
  li x5, 8
expt_ebreak_loop:
  add x7, x7, x8
  sub x9, x9, x10
  xor x11, x11, x12
  or x16, x16, x17
  and x18, x18, x19
  slli x20, x20, 1
  srli x21, x21, 1
  srai x22, x22, 1
  slt x23, x7, x8
  sltu x24, x9, x10
  mul x25, x25, x7
  mulh x26, x26, x8
  add x27, x27, x28
  sub x28, x28, x29
  xor x29, x29, x7
  addi x7, x7, 1
  addiw x8, x8, 1
  slli x9, x9, 1
  srli x10, x10, 1
  or x11, x11, x27
  ebreak
  and x12, x12, x28
  add x16, x16, x29
  sub x17, x17, x7
  xor x18, x18, x8
  add x19, x19, x9
  addi x5, x5, -1
  bnez x5, expt_ebreak_loop
  li x5, 8
expt_ecall_loop:
  add x7, x7, x8
  sub x9, x9, x10
  xor x11, x11, x12
  or x16, x16, x17
  and x18, x18, x19
  slli x20, x20, 1
  srli x21, x21, 1
  srai x22, x22, 1
  slt x23, x7, x8
  sltu x24, x9, x10
  mul x25, x25, x7
  mulh x26, x26, x8
  add x27, x27, x28
  sub x28, x28, x29
  xor x29, x29, x7
  addi x7, x7, 1
  addiw x8, x8, 1
  slli x9, x9, 1
  srli x10, x10, 1
  or x11, x11, x27
  ecall
  and x12, x12, x28
  add x16, x16, x29
  sub x17, x17, x7
  xor x18, x18, x8
  add x19, x19, x9
  addi x5, x5, -1
  bnez x5, expt_ecall_loop
  li x5, 8
  li x6, 0x8000; csrc mxstatus, x6   # clear mm (unalign-permit) so misalign traps
  li x5, 8
  li x6, 0x6fff
expt_misld_loop:
  add x7, x7, x8
  sub x9, x9, x10
  xor x11, x11, x12
  or x16, x16, x17
  and x18, x18, x19
  slli x20, x20, 1
  srli x21, x21, 1
  srai x22, x22, 1
  slt x23, x7, x8
  sltu x24, x9, x10
  mul x25, x25, x7
  mulh x26, x26, x8
  add x27, x27, x28
  sub x28, x28, x29
  xor x29, x29, x7
  addi x7, x7, 1
  addiw x8, x8, 1
  slli x9, x9, 1
  srli x10, x10, 1
  or x11, x11, x27
  lw x6, 0(x6)       # misaligned load at 0x6fff (mm=0 => trap)
  and x12, x12, x28
  add x16, x16, x29
  sub x17, x17, x7
  xor x18, x18, x8
  add x19, x19, x9
  addi x5, x5, -1
  bnez x5, expt_misld_loop
  li x5, 8
  li x6, 0x8000; csrc mxstatus, x6   # clear mm (unalign-permit) so misalign traps
  li x5, 8
  li x6, 0x6fff
expt_misst_loop:
  add x7, x7, x8
  sub x9, x9, x10
  xor x11, x11, x12
  or x16, x16, x17
  and x18, x18, x19
  slli x20, x20, 1
  srli x21, x21, 1
  srai x22, x22, 1
  slt x23, x7, x8
  sltu x24, x9, x10
  mul x25, x25, x7
  mulh x26, x26, x8
  add x27, x27, x28
  sub x28, x28, x29
  xor x29, x29, x7
  addi x7, x7, 1
  addiw x8, x8, 1
  slli x9, x9, 1
  srli x10, x10, 1
  or x11, x11, x27
  sw x6, 0(x6)       # misaligned store at 0x6fff (mm=0 => trap)
  and x12, x12, x28
  add x16, x16, x29
  sub x17, x17, x7
  xor x18, x18, x8
  add x19, x19, x9
  addi x5, x5, -1
  bnez x5, expt_misst_loop
  li x6, 56
  bne x31, x6, TEST_FAIL
  li x6, 0x196c16c7ab
  bne x7, x6, TEST_FAIL
  li x6, 0x76543248
  bne x8, x6, TEST_FAIL
  li x6, 0xbbaa00aa00aa00aa
  bne x9, x6, TEST_FAIL
  li x6, 0x0
  bne x10, x6, TEST_FAIL
  li x6, 0xffffffffffffffff
  bne x11, x6, TEST_FAIL
  li x6, 0x0
  bne x12, x6, TEST_FAIL
  li x6, 0x4c8734276f80b6ac
  bne x16, x6, TEST_FAIL
  li x6, 0x4444417c71c6a3b4
  bne x17, x6, TEST_FAIL
  li x6, 0x3210324e
  bne x18, x6, TEST_FAIL
  li x6, 0xc3984d984d984d58
  bne x19, x6, TEST_FAIL
  li x6, 0x7700000000000000
  bne x20, x6, TEST_FAIL
  li x6, 0x88
  bne x21, x6, TEST_FAIL
  li x6, 0xffffffffffffff99
  bne x22, x6, TEST_FAIL
  li x6, 0x0
  bne x23, x6, TEST_FAIL
  li x6, 0x0
  bne x24, x6, TEST_FAIL
  li x6, 0x8000000000000000
  bne x25, x6, TEST_FAIL
  li x6, 0x0
  bne x26, x6, TEST_FAIL
  li x6, 0xe4b183d4f758e05a
  bne x27, x6, TEST_FAIL
  li x6, 0x6e5d4c7d21505ed5
  bne x28, x6, TEST_FAIL
  li x6, 0xf012344f8f82c6ad
  bne x29, x6, TEST_FAIL
  j TEST_PASS

.align 2
trap_handler:
  addi x31, x31, 1
  csrr x30, mepc
  addi x30, x30, 4
  csrw mepc, x30
  mret

.global TEST_PASS
TEST_PASS:
  la x1, __exit
  jr x1
.global TEST_FAIL
TEST_FAIL:
  la x1, __fail
  jr x1
.global TEST_WFI
TEST_WFI:
  wfi
