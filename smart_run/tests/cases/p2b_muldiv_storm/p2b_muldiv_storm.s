# Pass 2b multiply/divide storm test.
# RV64M MUL/DIV/REM (+W) densely interleaved with T-Head mula/muls/mulaw/mulsw/mulah/mulsh, including div-by-zero and signed-overflow edge cases with expected-value checks.
# Self-checking RV64 user-mode test: every computation is compared with its
# expected value and branches to TEST_FAIL on mismatch.  TEST_EXIT jumps to
# __exit which writes the PASS magic.  No CSR writes, no traps, no exceptions.
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  # ---- dense interleaved mul/mul-acc/div/rem waves ----
  # wave 0: mul, mulh, mulhsu, mulhu, mulw, mula, muls, mulaw
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  li x7, 0x0000000000000000
  li x8, 0x0000000000000000
  li x9, 0x0000000000000000
  li x10, 0x0000000000000000
  li x11, 0x0000000000000000
  li x12, 0x0000000000000000
  li x13, 0x0000000000000000
  li x14, 0x0000000000000000
  li x15, 0x0000000000000000
  li x16, 0x0000000000000000
  li x26, 0x0000000000000000
  li x17, 0x0000000000000000
  li x18, 0x0000000000000000
  li x27, 0x0000000000000000
  li x19, 0x0000000000000000
  li x20, 0x0000000000000000
  li x28, 0x0000000000000000
  mul x21, x5, x6
  mulh x22, x7, x8
  mulhsu x23, x9, x10
  mulhu x24, x11, x12
  mulw x25, x13, x14
  # mula x26, x15, x16
  .word 0x21079d0b
  # muls x27, x17, x18
  .word 0x23289d8b
  # mulaw x28, x19, x20
  .word 0x25499e0b
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 1: mulsw, mulah, mulsh, div, divu, rem, remu, divw
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  li x21, 0x0000000000000000
  li x7, 0x0000000000008000
  li x8, 0x0000000000008000
  li x22, 0x0000000000000000
  li x9, 0x0000000000008000
  li x10, 0x0000000000008000
  li x23, 0x0000000000000000
  li x11, 0x0000000000000000
  li x12, 0x0000000000000000
  li x13, 0x0000000000000000
  li x14, 0x0000000000000000
  li x15, 0x0000000000000000
  li x16, 0x0000000000000000
  li x17, 0x0000000000000000
  li x18, 0x0000000000000000
  li x19, 0x0000000000000000
  li x20, 0x0000000000000000
  # mulsw x21, x5, x6
  .word 0x26629a8b
  # mulah x22, x7, x8
  .word 0x28839b0b
  # mulsh x23, x9, x10
  .word 0x2aa49b8b
  div x24, x11, x12
  divu x25, x13, x14
  rem x26, x15, x16
  remu x27, x17, x18
  divw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000040000000
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffc0000000
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x28, x9, TEST_FAIL
  # wave 2: divuw, remw, remuw, mul, mulh, mulhsu, mulhu, mulw
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  li x7, 0x0000000000000000
  li x8, 0x0000000000000000
  li x9, 0x0000000000000000
  li x10, 0x0000000000000000
  li x11, 0x0000000000000000
  li x12, 0xffffffffffffffff
  li x13, 0x0000000000000000
  li x14, 0xffffffffffffffff
  li x15, 0x0000000000000000
  li x16, 0xffffffffffffffff
  li x17, 0x0000000000000000
  li x18, 0xffffffffffffffff
  li x19, 0x0000000000000000
  li x20, 0x00000000ffffffff
  divuw x21, x5, x6
  remw x22, x7, x8
  remuw x23, x9, x10
  mul x24, x11, x12
  mulh x25, x13, x14
  mulhsu x26, x15, x16
  mulhu x27, x17, x18
  mulw x28, x19, x20
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 3: mula, muls, mulaw, mulsw, mulah, mulsh, div, divu
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  li x21, 0x0000000000000001
  li x7, 0x0000000000000000
  li x8, 0xffffffffffffffff
  li x22, 0x0000000000000001
  li x9, 0x0000000000000000
  li x10, 0x00000000ffffffff
  li x23, 0x0000000000000001
  li x11, 0x0000000000000000
  li x12, 0x00000000ffffffff
  li x24, 0x0000000000000001
  li x13, 0x123456789abc7fff
  li x14, 0xfedcba9876548000
  li x25, 0x0000000000000001
  li x15, 0x123456789abc7fff
  li x16, 0xfedcba9876548000
  li x26, 0x0000000000000001
  li x17, 0x0000000000000001
  li x18, 0x0000000000000000
  li x19, 0x0000000000000001
  li x20, 0x0000000000000000
  # mula x21, x5, x6
  .word 0x20629a8b
  # muls x22, x7, x8
  .word 0x22839b0b
  # mulaw x23, x9, x10
  .word 0x24a49b8b
  # mulsw x24, x11, x12
  .word 0x26c59c0b
  # mulah x25, x13, x14
  .word 0x28e69c8b
  # mulsh x26, x15, x16
  .word 0x2b079d0b
  div x27, x17, x18
  divu x28, x19, x20
  li x9, 0x0000000000000001
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffc0008001
  bne x25, x9, TEST_FAIL
  li x9, 0x000000003fff8001
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x28, x9, TEST_FAIL
  # wave 4: rem, remu, divw, divuw, remw, remuw, mul, mulh
  li x5, 0x0000000000000001
  li x6, 0x0000000000000000
  li x7, 0x0000000000000001
  li x8, 0x0000000000000000
  li x9, 0x0000000000000001
  li x10, 0x0000000000000000
  li x11, 0x0000000000000001
  li x12, 0x0000000000000000
  li x13, 0x0000000000000001
  li x14, 0x0000000000000000
  li x15, 0x0000000000000001
  li x16, 0x0000000000000000
  li x17, 0xffffffffffffffff
  li x18, 0xffffffffffffffff
  li x19, 0xffffffffffffffff
  li x20, 0xffffffffffffffff
  rem x21, x5, x6
  remu x22, x7, x8
  divw x23, x9, x10
  divuw x24, x11, x12
  remw x25, x13, x14
  remuw x26, x15, x16
  mul x27, x17, x18
  mulh x28, x19, x20
  li x9, 0x0000000000000001
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 5: mulhsu, mulhu, mulw, mula, muls, mulaw, mulsw, mulah
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0xffffffffffffffff
  li x8, 0xffffffffffffffff
  li x9, 0x00000000ffffffff
  li x10, 0x00000000ffffffff
  li x11, 0xffffffffffffffff
  li x12, 0xffffffffffffffff
  li x24, 0xffffffffffffffff
  li x13, 0xffffffffffffffff
  li x14, 0xffffffffffffffff
  li x25, 0xffffffffffffffff
  li x15, 0x00000000ffffffff
  li x16, 0x00000000ffffffff
  li x26, 0x00000000ffffffff
  li x17, 0x00000000ffffffff
  li x18, 0x00000000ffffffff
  li x27, 0x00000000ffffffff
  li x19, 0xffffffffffffffff
  li x20, 0x0000000000000001
  li x28, 0x00000000ffffffff
  mulhsu x21, x5, x6
  mulhu x22, x7, x8
  mulw x23, x9, x10
  # mula x24, x11, x12
  .word 0x20c59c0b
  # muls x25, x13, x14
  .word 0x22e69c8b
  # mulaw x26, x15, x16
  .word 0x25079d0b
  # mulsw x27, x17, x18
  .word 0x27289d8b
  # mulah x28, x19, x20
  .word 0x29499e0b
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x27, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x28, x9, TEST_FAIL
  # wave 6: mulsh, div, divu, rem, remu, divw, divuw, remw
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  li x21, 0x00000000ffffffff
  li x7, 0xffffffffffffffff
  li x8, 0x0000000000000000
  li x9, 0xffffffffffffffff
  li x10, 0x0000000000000000
  li x11, 0xffffffffffffffff
  li x12, 0x0000000000000000
  li x13, 0xffffffffffffffff
  li x14, 0x0000000000000000
  li x15, 0xffffffffffffffff
  li x16, 0x0000000000000000
  li x17, 0xffffffffffffffff
  li x18, 0x0000000000000000
  li x19, 0xffffffffffffffff
  li x20, 0x0000000000000000
  # mulsh x21, x5, x6
  .word 0x2a629a8b
  div x22, x7, x8
  divu x23, x9, x10
  rem x24, x11, x12
  remu x25, x13, x14
  divw x26, x15, x16
  divuw x27, x17, x18
  remw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x25, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x28, x9, TEST_FAIL
  # wave 7: remuw, mul, mulh, mulhsu, mulhu, mulw, mula, muls
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  li x7, 0x0000000000000001
  li x8, 0xffffffffffffffff
  li x9, 0x0000000000000001
  li x10, 0xffffffffffffffff
  li x11, 0x0000000000000001
  li x12, 0xffffffffffffffff
  li x13, 0x0000000000000001
  li x14, 0xffffffffffffffff
  li x15, 0x0000000000000001
  li x16, 0x00000000ffffffff
  li x17, 0x0000000000000001
  li x18, 0xffffffffffffffff
  li x27, 0x8000000000000000
  li x19, 0x0000000000000001
  li x20, 0xffffffffffffffff
  li x28, 0x8000000000000000
  remuw x21, x5, x6
  mul x22, x7, x8
  mulh x23, x9, x10
  mulhsu x24, x11, x12
  mulhu x25, x13, x14
  mulw x26, x15, x16
  # mula x27, x17, x18
  .word 0x21289d8b
  # muls x28, x19, x20
  .word 0x23499e0b
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x26, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0x8000000000000001
  bne x28, x9, TEST_FAIL
  # wave 8: mulaw, mulsw, mulah, mulsh, div, divu, rem, remu
  li x5, 0x0000000000000001
  li x6, 0x00000000ffffffff
  li x21, 0x0000000000000000
  li x7, 0x0000000000000001
  li x8, 0x00000000ffffffff
  li x22, 0x0000000000000000
  li x9, 0xaaaaaaaaaaaa8001
  li x10, 0x5555555555557fff
  li x23, 0x0000000000000000
  li x11, 0xaaaaaaaaaaaa8001
  li x12, 0x5555555555557fff
  li x24, 0x0000000000000000
  li x13, 0x8000000000000000
  li x14, 0x0000000000000000
  li x15, 0x8000000000000000
  li x16, 0x0000000000000000
  li x17, 0x8000000000000000
  li x18, 0x0000000000000000
  li x19, 0x8000000000000000
  li x20, 0x0000000000000000
  # mulaw x21, x5, x6
  .word 0x24629a8b
  # mulsw x22, x7, x8
  .word 0x26839b0b
  # mulah x23, x9, x10
  .word 0x28a49b8b
  # mulsh x24, x11, x12
  .word 0x2ac59c0b
  div x25, x13, x14
  divu x26, x15, x16
  rem x27, x17, x18
  remu x28, x19, x20
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffc000ffff
  bne x23, x9, TEST_FAIL
  li x9, 0x000000003fff0001
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x25, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x26, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x28, x9, TEST_FAIL
  # wave 9: divw, divuw, remw, remuw, mul, mulh, mulhsu, mulhu
  li x5, 0xffffffff80000000
  li x6, 0x0000000000000000
  li x7, 0xffffffff80000000
  li x8, 0x0000000000000000
  li x9, 0xffffffff80000000
  li x10, 0x0000000000000000
  li x11, 0xffffffff80000000
  li x12, 0x0000000000000000
  li x13, 0xffffffffffffffff
  li x14, 0x0000000000000001
  li x15, 0xffffffffffffffff
  li x16, 0x0000000000000001
  li x17, 0xffffffffffffffff
  li x18, 0x0000000000000001
  li x19, 0xffffffffffffffff
  li x20, 0x0000000000000001
  divw x21, x5, x6
  divuw x22, x7, x8
  remw x23, x9, x10
  remuw x24, x11, x12
  mul x25, x13, x14
  mulh x26, x15, x16
  mulhsu x27, x17, x18
  mulhu x28, x19, x20
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x25, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 10: mulw, mula, muls, mulaw, mulsw, mulah, mulsh, div
  li x5, 0x0000000080000000
  li x6, 0x00000000ffffffff
  li x7, 0xffffffffffffffff
  li x8, 0x0000000000000001
  li x22, 0x7fffffffffffffff
  li x9, 0xffffffffffffffff
  li x10, 0x0000000000000001
  li x23, 0x7fffffffffffffff
  li x11, 0x0000000080000000
  li x12, 0x00000000ffffffff
  li x24, 0x00000000ffffffff
  li x13, 0x0000000080000000
  li x14, 0x00000000ffffffff
  li x25, 0x00000000ffffffff
  li x15, 0x1111111111110000
  li x16, 0x2222222222220000
  li x26, 0x00000000ffffffff
  li x17, 0x1111111111110000
  li x18, 0x2222222222220000
  li x27, 0x00000000ffffffff
  li x19, 0x7fffffffffffffff
  li x20, 0x0000000000000000
  mulw x21, x5, x6
  # mula x22, x7, x8
  .word 0x20839b0b
  # muls x23, x9, x10
  .word 0x22a49b8b
  # mulaw x24, x11, x12
  .word 0x24c59c0b
  # mulsw x25, x13, x14
  .word 0x26e69c8b
  # mulah x26, x15, x16
  .word 0x29079d0b
  # mulsh x27, x17, x18
  .word 0x2b289d8b
  div x28, x19, x20
  li x9, 0xffffffff80000000
  bne x21, x9, TEST_FAIL
  li x9, 0x7ffffffffffffffe
  bne x22, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x24, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x25, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x28, x9, TEST_FAIL
  # wave 11: divu, rem, remu, divw, divuw, remw, remuw, mul
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000000
  li x7, 0x7fffffffffffffff
  li x8, 0x0000000000000000
  li x9, 0x7fffffffffffffff
  li x10, 0x0000000000000000
  li x11, 0x000000007fffffff
  li x12, 0x0000000000000000
  li x13, 0x000000007fffffff
  li x14, 0x0000000000000000
  li x15, 0x000000007fffffff
  li x16, 0x0000000000000000
  li x17, 0x000000007fffffff
  li x18, 0x0000000000000000
  li x19, 0x8000000000000000
  li x20, 0xffffffffffffffff
  divu x21, x5, x6
  rem x22, x7, x8
  remu x23, x9, x10
  divw x24, x11, x12
  divuw x25, x13, x14
  remw x26, x15, x16
  remuw x27, x17, x18
  mul x28, x19, x20
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x22, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x25, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x26, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x27, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x28, x9, TEST_FAIL
  # wave 12: mulh, mulhsu, mulhu, mulw, mula, muls, mulaw, mulsw
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0x8000000000000000
  li x8, 0xffffffffffffffff
  li x9, 0x8000000000000000
  li x10, 0xffffffffffffffff
  li x11, 0x0000000080000000
  li x12, 0x0000000080000000
  li x13, 0x8000000000000000
  li x14, 0xffffffffffffffff
  li x25, 0x123456789abcdef0
  li x15, 0x8000000000000000
  li x16, 0xffffffffffffffff
  li x26, 0x123456789abcdef0
  li x17, 0x0000000080000000
  li x18, 0x0000000080000000
  li x27, 0x000000009abcdef0
  li x19, 0x0000000080000000
  li x20, 0x0000000080000000
  li x28, 0x000000009abcdef0
  mulh x21, x5, x6
  mulhsu x22, x7, x8
  mulhu x23, x9, x10
  mulw x24, x11, x12
  # mula x25, x13, x14
  .word 0x20e69c8b
  # muls x26, x15, x16
  .word 0x23079d0b
  # mulaw x27, x17, x18
  .word 0x25289d8b
  # mulsw x28, x19, x20
  .word 0x27499e0b
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x923456789abcdef0
  bne x25, x9, TEST_FAIL
  li x9, 0x923456789abcdef0
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffff9abcdef0
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffff9abcdef0
  bne x28, x9, TEST_FAIL
  # wave 13: mulah, mulsh, div, divu, rem, remu, divw, divuw
  li x5, 0x0000000000008000
  li x6, 0x0000000000008000
  li x21, 0x000000009abcdef0
  li x7, 0x0000000000008000
  li x8, 0x0000000000008000
  li x22, 0x000000009abcdef0
  li x9, 0x123456789abcdef0
  li x10, 0x0000000000000000
  li x11, 0x123456789abcdef0
  li x12, 0x0000000000000000
  li x13, 0x123456789abcdef0
  li x14, 0x0000000000000000
  li x15, 0x123456789abcdef0
  li x16, 0x0000000000000000
  li x17, 0x0000000012345678
  li x18, 0x0000000000000000
  li x19, 0x0000000012345678
  li x20, 0x0000000000000000
  # mulah x21, x5, x6
  .word 0x28629a8b
  # mulsh x22, x7, x8
  .word 0x2a839b0b
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0xffffffffdabcdef0
  bne x21, x9, TEST_FAIL
  li x9, 0x000000005abcdef0
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0x123456789abcdef0
  bne x25, x9, TEST_FAIL
  li x9, 0x123456789abcdef0
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x28, x9, TEST_FAIL
  # wave 14: remw, remuw, mul, mulh, mulhsu, mulhu, mulw, mula
  li x5, 0x0000000012345678
  li x6, 0x0000000000000000
  li x7, 0x0000000012345678
  li x8, 0x0000000000000000
  li x9, 0x8000000000000000
  li x10, 0x8000000000000000
  li x11, 0x8000000000000000
  li x12, 0x8000000000000000
  li x13, 0x8000000000000000
  li x14, 0x8000000000000000
  li x15, 0x8000000000000000
  li x16, 0x8000000000000000
  li x17, 0x000000007fffffff
  li x18, 0x000000007fffffff
  li x19, 0x8000000000000000
  li x20, 0x8000000000000000
  li x28, 0x0000000000000000
  remw x21, x5, x6
  remuw x22, x7, x8
  mul x23, x9, x10
  mulh x24, x11, x12
  mulhsu x25, x13, x14
  mulhu x26, x15, x16
  mulw x27, x17, x18
  # mula x28, x19, x20
  .word 0x21499e0b
  li x9, 0x0000000012345678
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000012345678
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x4000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0xc000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x4000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 15: muls, mulaw, mulsw, mulah, mulsh, div, divu, rem
  li x5, 0x8000000000000000
  li x6, 0x8000000000000000
  li x21, 0x0000000000000000
  li x7, 0x000000007fffffff
  li x8, 0x000000007fffffff
  li x22, 0x0000000000000000
  li x9, 0x000000007fffffff
  li x10, 0x000000007fffffff
  li x23, 0x0000000000000000
  li x11, 0x123456789abc7fff
  li x12, 0xfedcba9876548000
  li x24, 0x0000000000000000
  li x13, 0x123456789abc7fff
  li x14, 0xfedcba9876548000
  li x25, 0x0000000000000000
  li x15, 0x8000000000000000
  li x16, 0xffffffffffffffff
  li x17, 0x8000000000000000
  li x18, 0xffffffffffffffff
  li x19, 0x8000000000000000
  li x20, 0xffffffffffffffff
  # muls x21, x5, x6
  .word 0x22629a8b
  # mulaw x22, x7, x8
  .word 0x24839b0b
  # mulsw x23, x9, x10
  .word 0x26a49b8b
  # mulah x24, x11, x12
  .word 0x28c59c0b
  # mulsh x25, x13, x14
  .word 0x2ae69c8b
  div x26, x15, x16
  divu x27, x17, x18
  rem x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffc0008000
  bne x24, x9, TEST_FAIL
  li x9, 0x000000003fff8000
  bne x25, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 16: remu, divw, divuw, remw, remuw, mul, mulh, mulhsu
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0xffffffff80000000
  li x8, 0xffffffffffffffff
  li x9, 0xffffffff80000000
  li x10, 0xffffffffffffffff
  li x11, 0xffffffff80000000
  li x12, 0xffffffffffffffff
  li x13, 0xffffffff80000000
  li x14, 0xffffffffffffffff
  li x15, 0x7fffffffffffffff
  li x16, 0x7fffffffffffffff
  li x17, 0x7fffffffffffffff
  li x18, 0x7fffffffffffffff
  li x19, 0x7fffffffffffffff
  li x20, 0x7fffffffffffffff
  remu x21, x5, x6
  divw x22, x7, x8
  divuw x23, x9, x10
  remw x24, x11, x12
  remuw x25, x13, x14
  mul x26, x15, x16
  mulh x27, x17, x18
  mulhsu x28, x19, x20
  li x9, 0x8000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x26, x9, TEST_FAIL
  li x9, 0x3fffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0x3fffffffffffffff
  bne x28, x9, TEST_FAIL
  # wave 17: mulhu, mulw, mula, muls, mulaw, mulsw, mulah, mulsh
  li x5, 0x7fffffffffffffff
  li x6, 0x7fffffffffffffff
  li x7, 0x00000000deadbeef
  li x8, 0x0000000012345678
  li x9, 0x7fffffffffffffff
  li x10, 0x7fffffffffffffff
  li x23, 0x0000000000000001
  li x11, 0x7fffffffffffffff
  li x12, 0x7fffffffffffffff
  li x24, 0x0000000000000001
  li x13, 0x00000000deadbeef
  li x14, 0x0000000012345678
  li x25, 0x0000000000000001
  li x15, 0x00000000deadbeef
  li x16, 0x0000000012345678
  li x26, 0x0000000000000001
  li x17, 0xffffffffffffffff
  li x18, 0x0000000000000001
  li x27, 0x0000000000000001
  li x19, 0xffffffffffffffff
  li x20, 0x0000000000000001
  li x28, 0x0000000000000001
  mulhu x21, x5, x6
  mulw x22, x7, x8
  # mula x23, x9, x10
  .word 0x20a49b8b
  # muls x24, x11, x12
  .word 0x22c59c0b
  # mulaw x25, x13, x14
  .word 0x24e69c8b
  # mulsw x26, x15, x16
  .word 0x27079d0b
  # mulah x27, x17, x18
  .word 0x29289d8b
  # mulsh x28, x19, x20
  .word 0x2b499e0b
  li x9, 0x3fffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0x000000005621ca08
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x000000005621ca09
  bne x25, x9, TEST_FAIL
  li x9, 0xffffffffa9de35f9
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x28, x9, TEST_FAIL
  # wave 18: div, divu, rem, remu, divw, divuw, remw, remuw
  li x5, 0x0000000000000064
  li x6, 0x0000000000000007
  li x7, 0x0000000000000064
  li x8, 0x0000000000000007
  li x9, 0x0000000000000064
  li x10, 0x0000000000000007
  li x11, 0x0000000000000064
  li x12, 0x0000000000000007
  li x13, 0x0000000000000064
  li x14, 0x0000000000000007
  li x15, 0x0000000000000064
  li x16, 0x0000000000000007
  li x17, 0x0000000000000064
  li x18, 0x0000000000000007
  li x19, 0x0000000000000064
  li x20, 0x0000000000000007
  div x21, x5, x6
  divu x22, x7, x8
  rem x23, x9, x10
  remu x24, x11, x12
  divw x25, x13, x14
  divuw x26, x15, x16
  remw x27, x17, x18
  remuw x28, x19, x20
  li x9, 0x000000000000000e
  bne x21, x9, TEST_FAIL
  li x9, 0x000000000000000e
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x24, x9, TEST_FAIL
  li x9, 0x000000000000000e
  bne x25, x9, TEST_FAIL
  li x9, 0x000000000000000e
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x28, x9, TEST_FAIL
  # wave 19: mul, mulh, mulhsu, mulhu, mulw, mula, muls, mulaw
  li x5, 0x123456789abcdef0
  li x6, 0xfedcba9876543210
  li x7, 0x123456789abcdef0
  li x8, 0xfedcba9876543210
  li x9, 0x123456789abcdef0
  li x10, 0xfedcba9876543210
  li x11, 0x123456789abcdef0
  li x12, 0xfedcba9876543210
  li x13, 0xa5a5a5a5a5a5a5a5
  li x14, 0x5a5a5a5a5a5a5a5a
  li x15, 0x123456789abcdef0
  li x16, 0xfedcba9876543210
  li x26, 0xffffffffffffffff
  li x17, 0x123456789abcdef0
  li x18, 0xfedcba9876543210
  li x27, 0xffffffffffffffff
  li x19, 0xa5a5a5a5a5a5a5a5
  li x20, 0x5a5a5a5a5a5a5a5a
  li x28, 0x00000000ffffffff
  mul x21, x5, x6
  mulh x22, x7, x8
  mulhsu x23, x9, x10
  mulhu x24, x11, x12
  mulw x25, x13, x14
  # mula x26, x15, x16
  .word 0x21079d0b
  # muls x27, x17, x18
  .word 0x23289d8b
  # mulaw x28, x19, x20
  .word 0x25499e0b
  li x9, 0x236d88fe5618cf00
  bne x21, x9, TEST_FAIL
  li x9, 0xffeb49923cc09532
  bne x22, x9, TEST_FAIL
  li x9, 0x121fa00ad77d7422
  bne x23, x9, TEST_FAIL
  li x9, 0x121fa00ad77d7422
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffb67a3e02
  bne x25, x9, TEST_FAIL
  li x9, 0x236d88fe5618ceff
  bne x26, x9, TEST_FAIL
  li x9, 0xdc927701a9e730ff
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffb67a3e01
  bne x28, x9, TEST_FAIL
  # wave 20: mulsw, mulah, mulsh, div, divu, rem, remu, divw
  li x5, 0xa5a5a5a5a5a5a5a5
  li x6, 0x5a5a5a5a5a5a5a5a
  li x21, 0x00000000ffffffff
  li x7, 0xaaaaaaaaaaaa8001
  li x8, 0x5555555555557fff
  li x22, 0x00000000ffffffff
  li x9, 0xaaaaaaaaaaaa8001
  li x10, 0x5555555555557fff
  li x23, 0x00000000ffffffff
  li x11, 0xffffffffffffff9c
  li x12, 0x0000000000000007
  li x13, 0xffffffffffffff9c
  li x14, 0x0000000000000007
  li x15, 0xffffffffffffff9c
  li x16, 0x0000000000000007
  li x17, 0xffffffffffffff9c
  li x18, 0x0000000000000007
  li x19, 0xffffffffffffff9c
  li x20, 0x0000000000000007
  # mulsw x21, x5, x6
  .word 0x26629a8b
  # mulah x22, x7, x8
  .word 0x28839b0b
  # mulsh x23, x9, x10
  .word 0x2aa49b8b
  div x24, x11, x12
  divu x25, x13, x14
  rem x26, x15, x16
  remu x27, x17, x18
  divw x28, x19, x20
  li x9, 0x000000004985c1fd
  bne x21, x9, TEST_FAIL
  li x9, 0xffffffffc000fffe
  bne x22, x9, TEST_FAIL
  li x9, 0x000000003fff0000
  bne x23, x9, TEST_FAIL
  li x9, 0xfffffffffffffff2
  bne x24, x9, TEST_FAIL
  li x9, 0x2492492492492484
  bne x25, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0xfffffffffffffff2
  bne x28, x9, TEST_FAIL
  # wave 21: divuw, remw, remuw, mul, mulh, mulhsu, mulhu, mulw
  li x5, 0xffffffffffffff9c
  li x6, 0x0000000000000007
  li x7, 0xffffffffffffff9c
  li x8, 0x0000000000000007
  li x9, 0xffffffffffffff9c
  li x10, 0x0000000000000007
  li x11, 0xaaaaaaaaaaaaaaaa
  li x12, 0x5555555555555555
  li x13, 0xaaaaaaaaaaaaaaaa
  li x14, 0x5555555555555555
  li x15, 0xaaaaaaaaaaaaaaaa
  li x16, 0x5555555555555555
  li x17, 0xaaaaaaaaaaaaaaaa
  li x18, 0x5555555555555555
  li x19, 0xffffffff80000000
  li x20, 0xffffffffffffffff
  divuw x21, x5, x6
  remw x22, x7, x8
  remuw x23, x9, x10
  mul x24, x11, x12
  mulh x25, x13, x14
  mulhsu x26, x15, x16
  mulhu x27, x17, x18
  mulw x28, x19, x20
  li x9, 0x0000000024924916
  bne x21, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x23, x9, TEST_FAIL
  li x9, 0x1c71c71c71c71c72
  bne x24, x9, TEST_FAIL
  li x9, 0xe38e38e38e38e38e
  bne x25, x9, TEST_FAIL
  li x9, 0xe38e38e38e38e38e
  bne x26, x9, TEST_FAIL
  li x9, 0x38e38e38e38e38e3
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x28, x9, TEST_FAIL
  # wave 22: mula, muls, mulaw, mulsw, mulah, mulsh, div, divu
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  li x21, 0x8000000000000000
  li x7, 0xaaaaaaaaaaaaaaaa
  li x8, 0x5555555555555555
  li x22, 0x8000000000000000
  li x9, 0xffffffff80000000
  li x10, 0xffffffffffffffff
  li x23, 0x0000000000000000
  li x11, 0xffffffff80000000
  li x12, 0xffffffffffffffff
  li x24, 0x0000000000000000
  li x13, 0x1111111111110000
  li x14, 0x2222222222220000
  li x25, 0x0000000000000000
  li x15, 0x1111111111110000
  li x16, 0x2222222222220000
  li x26, 0x0000000000000000
  li x17, 0x0000000000000064
  li x18, 0xfffffffffffffff9
  li x19, 0x0000000000000064
  li x20, 0xfffffffffffffff9
  # mula x21, x5, x6
  .word 0x20629a8b
  # muls x22, x7, x8
  .word 0x22839b0b
  # mulaw x23, x9, x10
  .word 0x24a49b8b
  # mulsw x24, x11, x12
  .word 0x26c59c0b
  # mulah x25, x13, x14
  .word 0x28e69c8b
  # mulsh x26, x15, x16
  .word 0x2b079d0b
  div x27, x17, x18
  divu x28, x19, x20
  li x9, 0x9c71c71c71c71c72
  bne x21, x9, TEST_FAIL
  li x9, 0x638e38e38e38e38e
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0xfffffffffffffff2
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 23: rem, remu, divw, divuw, remw, remuw, mul, mulh
  li x5, 0x0000000000000064
  li x6, 0xfffffffffffffff9
  li x7, 0x0000000000000064
  li x8, 0xfffffffffffffff9
  li x9, 0x0000000000000064
  li x10, 0xfffffffffffffff9
  li x11, 0x0000000000000064
  li x12, 0xfffffffffffffff9
  li x13, 0x0000000000000064
  li x14, 0xfffffffffffffff9
  li x15, 0x0000000000000064
  li x16, 0xfffffffffffffff9
  li x17, 0x0000000080000000
  li x18, 0x0000000000000002
  li x19, 0x0000000080000000
  li x20, 0x0000000000000002
  rem x21, x5, x6
  remu x22, x7, x8
  divw x23, x9, x10
  divuw x24, x11, x12
  remw x25, x13, x14
  remuw x26, x15, x16
  mul x27, x17, x18
  mulh x28, x19, x20
  li x9, 0x0000000000000002
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000064
  bne x22, x9, TEST_FAIL
  li x9, 0xfffffffffffffff2
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000002
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000064
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000100000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 24: mulhsu, mulhu, mula, muls, div, divu, rem, remu
  li x5, 0x0000000080000000
  li x6, 0x0000000000000002
  li x7, 0x0000000080000000
  li x8, 0x0000000000000002
  li x9, 0x0000000080000000
  li x10, 0x0000000000000002
  li x23, 0x7fffffffffffffff
  li x11, 0x0000000080000000
  li x12, 0x0000000000000002
  li x24, 0x7fffffffffffffff
  li x13, 0xffffffffffffff9c
  li x14, 0xfffffffffffffff9
  li x15, 0xffffffffffffff9c
  li x16, 0xfffffffffffffff9
  li x17, 0xffffffffffffff9c
  li x18, 0xfffffffffffffff9
  li x19, 0xffffffffffffff9c
  li x20, 0xfffffffffffffff9
  mulhsu x21, x5, x6
  mulhu x22, x7, x8
  # mula x23, x9, x10
  .word 0x20a49b8b
  # muls x24, x11, x12
  .word 0x22c59c0b
  div x25, x13, x14
  divu x26, x15, x16
  rem x27, x17, x18
  remu x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x80000000ffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0x7ffffffeffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0x000000000000000e
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffffffff9c
  bne x28, x9, TEST_FAIL
  # wave 25: divw, divuw, remw, remuw, mul, mulh, mulhsu, mulhu
  li x5, 0xffffffffffffff9c
  li x6, 0xfffffffffffffff9
  li x7, 0xffffffffffffff9c
  li x8, 0xfffffffffffffff9
  li x9, 0xffffffffffffff9c
  li x10, 0xfffffffffffffff9
  li x11, 0xffffffffffffff9c
  li x12, 0xfffffffffffffff9
  li x13, 0xffffffff80000000
  li x14, 0xffffffffffffffff
  li x15, 0xffffffff80000000
  li x16, 0xffffffffffffffff
  li x17, 0xffffffff80000000
  li x18, 0xffffffffffffffff
  li x19, 0xffffffff80000000
  li x20, 0xffffffffffffffff
  divw x21, x5, x6
  divuw x22, x7, x8
  remw x23, x9, x10
  remuw x24, x11, x12
  mul x25, x13, x14
  mulh x26, x15, x16
  mulhsu x27, x17, x18
  mulhu x28, x19, x20
  li x9, 0x000000000000000e
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0xfffffffffffffffe
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffffffff9c
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000080000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffff7fffffff
  bne x28, x9, TEST_FAIL
  # wave 26: mula, muls, div, divu, rem, remu, divw, divuw
  li x5, 0xffffffff80000000
  li x6, 0xffffffffffffffff
  li x21, 0x123456789abcdef0
  li x7, 0xffffffff80000000
  li x8, 0xffffffffffffffff
  li x22, 0x123456789abcdef0
  li x9, 0x8000000000000000
  li x10, 0x0000000000000001
  li x11, 0x8000000000000000
  li x12, 0x0000000000000001
  li x13, 0x8000000000000000
  li x14, 0x0000000000000001
  li x15, 0x8000000000000000
  li x16, 0x0000000000000001
  li x17, 0xffffffff80000000
  li x18, 0x0000000000000001
  li x19, 0xffffffff80000000
  li x20, 0x0000000000000001
  # mula x21, x5, x6
  .word 0x20629a8b
  # muls x22, x7, x8
  .word 0x22839b0b
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x123456791abcdef0
  bne x21, x9, TEST_FAIL
  li x9, 0x123456781abcdef0
  bne x22, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x8000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffff80000000
  bne x28, x9, TEST_FAIL
  # wave 27: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0xffffffff80000000
  li x6, 0x0000000000000001
  li x7, 0xffffffff80000000
  li x8, 0x0000000000000001
  li x9, 0x8000000000000000
  li x10, 0x0000000000000002
  li x11, 0x8000000000000000
  li x12, 0x0000000000000002
  li x13, 0x8000000000000000
  li x14, 0x0000000000000002
  li x15, 0x8000000000000000
  li x16, 0x0000000000000002
  li x17, 0xffffffff80000000
  li x18, 0x0000000000000002
  li x19, 0xffffffff80000000
  li x20, 0x0000000000000002
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0xc000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x4000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffc0000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000040000000
  bne x28, x9, TEST_FAIL
  # wave 28: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0xffffffff80000000
  li x6, 0x0000000000000002
  li x7, 0xffffffff80000000
  li x8, 0x0000000000000002
  li x9, 0x7fffffffffffffff
  li x10, 0x0000000000000001
  li x11, 0x7fffffffffffffff
  li x12, 0x0000000000000001
  li x13, 0x7fffffffffffffff
  li x14, 0x0000000000000001
  li x15, 0x7fffffffffffffff
  li x16, 0x0000000000000001
  li x17, 0x000000007fffffff
  li x18, 0x0000000000000001
  li x19, 0x000000007fffffff
  li x20, 0x0000000000000001
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x27, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x28, x9, TEST_FAIL
  # wave 29: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0x000000007fffffff
  li x6, 0x0000000000000001
  li x7, 0x000000007fffffff
  li x8, 0x0000000000000001
  li x9, 0x7fffffffffffffff
  li x10, 0xffffffffffffffff
  li x11, 0x7fffffffffffffff
  li x12, 0xffffffffffffffff
  li x13, 0x7fffffffffffffff
  li x14, 0xffffffffffffffff
  li x15, 0x7fffffffffffffff
  li x16, 0xffffffffffffffff
  li x17, 0x000000007fffffff
  li x18, 0xffffffffffffffff
  li x19, 0x000000007fffffff
  li x20, 0xffffffffffffffff
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x8000000000000001
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffff80000001
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 30: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0x000000007fffffff
  li x6, 0xffffffffffffffff
  li x7, 0x000000007fffffff
  li x8, 0xffffffffffffffff
  li x9, 0x7fffffffffffffff
  li x10, 0xfffffffffffffffe
  li x11, 0x7fffffffffffffff
  li x12, 0xfffffffffffffffe
  li x13, 0x7fffffffffffffff
  li x14, 0xfffffffffffffffe
  li x15, 0x7fffffffffffffff
  li x16, 0xfffffffffffffffe
  li x17, 0xffffffffffffffff
  li x18, 0x0000000000000001
  li x19, 0xffffffffffffffff
  li x20, 0x0000000000000001
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x22, x9, TEST_FAIL
  li x9, 0xc000000000000001
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x25, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x28, x9, TEST_FAIL
  # wave 31: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  li x7, 0xffffffffffffffff
  li x8, 0x0000000000000001
  li x9, 0xffffffffffffffff
  li x10, 0x0000000000000001
  li x11, 0xffffffffffffffff
  li x12, 0x0000000000000001
  li x13, 0xffffffffffffffff
  li x14, 0x0000000000000001
  li x15, 0xffffffffffffffff
  li x16, 0x0000000000000001
  li x17, 0xffffffffffffffff
  li x18, 0x0000000000000002
  li x19, 0xffffffffffffffff
  li x20, 0x0000000000000002
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x000000007fffffff
  bne x28, x9, TEST_FAIL
  # wave 32: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000002
  li x7, 0xffffffffffffffff
  li x8, 0x0000000000000002
  li x9, 0xffffffffffffffff
  li x10, 0x0000000000000002
  li x11, 0xffffffffffffffff
  li x12, 0x0000000000000002
  li x13, 0xffffffffffffffff
  li x14, 0x0000000000000002
  li x15, 0xffffffffffffffff
  li x16, 0x0000000000000002
  li x17, 0xffffffffffffffff
  li x18, 0xffffffffffffffff
  li x19, 0xffffffffffffffff
  li x20, 0xffffffffffffffff
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x7fffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x28, x9, TEST_FAIL
  # wave 33: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0xffffffffffffffff
  li x8, 0xffffffffffffffff
  li x9, 0xffffffffffffffff
  li x10, 0xffffffffffffffff
  li x11, 0xffffffffffffffff
  li x12, 0xffffffffffffffff
  li x13, 0xffffffffffffffff
  li x14, 0xffffffffffffffff
  li x15, 0xffffffffffffffff
  li x16, 0xffffffffffffffff
  li x17, 0x0000000012345678
  li x18, 0x0000000000000011
  li x19, 0x0000000012345678
  li x20, 0x0000000000000011
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000001122334
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000001122334
  bne x28, x9, TEST_FAIL
  # wave 34: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0x0000000012345678
  li x6, 0x0000000000000011
  li x7, 0x0000000012345678
  li x8, 0x0000000000000011
  li x9, 0x123456789abcdef0
  li x10, 0x0000000000000011
  li x11, 0x123456789abcdef0
  li x12, 0x0000000000000011
  li x13, 0x123456789abcdef0
  li x14, 0x0000000000000011
  li x15, 0x123456789abcdef0
  li x16, 0x0000000000000011
  li x17, 0x000000007fffffff
  li x18, 0x000000007fffffff
  li x19, 0x000000007fffffff
  li x20, 0x000000007fffffff
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000004
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000004
  bne x22, x9, TEST_FAIL
  li x9, 0x0112233445566777
  bne x23, x9, TEST_FAIL
  li x9, 0x0112233445566777
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000009
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000009
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x28, x9, TEST_FAIL
  # wave 35: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0x000000007fffffff
  li x6, 0x000000007fffffff
  li x7, 0x000000007fffffff
  li x8, 0x000000007fffffff
  li x9, 0x123456789abcdef0
  li x10, 0x1111111111111111
  li x11, 0x123456789abcdef0
  li x12, 0x1111111111111111
  li x13, 0x123456789abcdef0
  li x14, 0x1111111111111111
  li x15, 0x123456789abcdef0
  li x16, 0x1111111111111111
  li x17, 0x0000000000000005
  li x18, 0x0000000000000100
  li x19, 0x0000000000000005
  li x20, 0x0000000000000100
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000000
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x24, x9, TEST_FAIL
  li x9, 0x0123456789abcddf
  bne x25, x9, TEST_FAIL
  li x9, 0x0123456789abcddf
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 36: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0x0000000000000005
  li x6, 0x0000000000000100
  li x7, 0x0000000000000005
  li x8, 0x0000000000000100
  li x9, 0xffffffff00000003
  li x10, 0x0000000000000005
  li x11, 0xffffffff00000003
  li x12, 0x0000000000000005
  li x13, 0xffffffff00000003
  li x14, 0x0000000000000005
  li x15, 0xffffffff00000003
  li x16, 0x0000000000000005
  li x17, 0xfffffffffffffffb
  li x18, 0x0000000000000100
  li x19, 0xfffffffffffffffb
  li x20, 0x0000000000000100
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000005
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000005
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffccccccce
  bne x23, x9, TEST_FAIL
  li x9, 0x3333333300000000
  bne x24, x9, TEST_FAIL
  li x9, 0xfffffffffffffffd
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000003
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000ffffff
  bne x28, x9, TEST_FAIL
  # wave 37: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0xfffffffffffffffb
  li x6, 0x0000000000000100
  li x7, 0xfffffffffffffffb
  li x8, 0x0000000000000100
  li x9, 0x0000000000000005
  li x10, 0x0000000000000100
  li x11, 0x0000000000000005
  li x12, 0x0000000000000100
  li x13, 0x0000000000000005
  li x14, 0x0000000000000100
  li x15, 0x0000000000000005
  li x16, 0x0000000000000100
  li x17, 0x0000000000000001
  li x18, 0x000000007fffffff
  li x19, 0x0000000000000001
  li x20, 0x000000007fffffff
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0xfffffffffffffffb
  bne x21, x9, TEST_FAIL
  li x9, 0x00000000000000fb
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000005
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000005
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 38: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0x0000000000000001
  li x6, 0x000000007fffffff
  li x7, 0x0000000000000001
  li x8, 0x000000007fffffff
  li x9, 0xfffffffffffffffb
  li x10, 0x0000000000000100
  li x11, 0xfffffffffffffffb
  li x12, 0x0000000000000100
  li x13, 0xfffffffffffffffb
  li x14, 0x0000000000000100
  li x15, 0xfffffffffffffffb
  li x16, 0x0000000000000100
  li x17, 0xffffffff80000000
  li x18, 0x000000007fffffff
  li x19, 0xffffffff80000000
  li x20, 0x000000007fffffff
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0x0000000000000001
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x00ffffffffffffff
  bne x24, x9, TEST_FAIL
  li x9, 0xfffffffffffffffb
  bne x25, x9, TEST_FAIL
  li x9, 0x00000000000000fb
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x28, x9, TEST_FAIL
  # wave 39: remw, remuw, div, divu, rem, remu, divw, divuw
  li x5, 0xffffffff80000000
  li x6, 0x000000007fffffff
  li x7, 0xffffffff80000000
  li x8, 0x000000007fffffff
  li x9, 0x0000000000000001
  li x10, 0x8000000000000000
  li x11, 0x0000000000000001
  li x12, 0x8000000000000000
  li x13, 0x0000000000000001
  li x14, 0x8000000000000000
  li x15, 0x0000000000000001
  li x16, 0x8000000000000000
  li x17, 0x0000000012345678
  li x18, 0x000000007fffffff
  li x19, 0x0000000012345678
  li x20, 0x000000007fffffff
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  divw x27, x17, x18
  divuw x28, x19, x20
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x22, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x24, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x26, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x27, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x28, x9, TEST_FAIL
  # wave 40: remw, remuw, div, divu, rem, remu, div, divu
  li x5, 0x0000000012345678
  li x6, 0x000000007fffffff
  li x7, 0x0000000012345678
  li x8, 0x000000007fffffff
  li x9, 0x8000000000000000
  li x10, 0x7fffffffffffffff
  li x11, 0x8000000000000000
  li x12, 0x7fffffffffffffff
  li x13, 0x8000000000000000
  li x14, 0x7fffffffffffffff
  li x15, 0x8000000000000000
  li x16, 0x7fffffffffffffff
  li x17, 0xffffffff00000000
  li x18, 0x0000000000000003
  li x19, 0xffffffff00000000
  li x20, 0x0000000000000003
  remw x21, x5, x6
  remuw x22, x7, x8
  div x23, x9, x10
  divu x24, x11, x12
  rem x25, x13, x14
  remu x26, x15, x16
  div x27, x17, x18
  divu x28, x19, x20
  li x9, 0x0000000012345678
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000012345678
  bne x22, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x23, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x24, x9, TEST_FAIL
  li x9, 0xffffffffffffffff
  bne x25, x9, TEST_FAIL
  li x9, 0x0000000000000001
  bne x26, x9, TEST_FAIL
  li x9, 0xffffffffaaaaaaab
  bne x27, x9, TEST_FAIL
  li x9, 0x5555555500000000
  bne x28, x9, TEST_FAIL
  # wave 41: rem, remu
  li x5, 0xffffffff00000000
  li x6, 0x0000000000000003
  li x7, 0xffffffff00000000
  li x8, 0x0000000000000003
  rem x21, x5, x6
  remu x22, x7, x8
  li x9, 0xffffffffffffffff
  bne x21, x9, TEST_FAIL
  li x9, 0x0000000000000000
  bne x22, x9, TEST_FAIL
  j TEST_EXIT
.global TEST_EXIT
TEST_EXIT:
  la x1, __exit
  jr x1
.global TEST_FAIL
TEST_FAIL:
  la x1, __fail
  jr x1
.global TEST_WFI
TEST_WFI:
  wfi

