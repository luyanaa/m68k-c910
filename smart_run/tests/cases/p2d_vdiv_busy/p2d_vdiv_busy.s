# Pass 2d directed test: fdiv/fsqrt back-to-back + VDIV busy gate.
#
# Exercises contract INTEGRATION5 §7.2 p2d_vdiv_busy, §3.3 and §6.2:
# VDIV-marked scalar fdiv/fsqrt stream across H/S/D in VIQ0/pipe6.  All VDIV
# entries gate x_rdy and create0 bypass on !(VDIV && vfpu_idu_vdiv_busy), so
# back-to-back divide/sqrt instructions queue and stall until the VFPU
# divider is free.  Exact results are checked after the burst.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  # half constants: 4.0=0x4400, 2.0=0x4000, 9.0=0x4880, 3.0=0x4200
  li x5, 0x4400
  li x6, 0x4000
  li x7, 0x4880
  li x8, 0x4200
  fmv.h.x f1, x5             # 4.0h
  fmv.h.x f2, x6             # 2.0h
  fmv.h.x f3, x7             # 9.0h
  fmv.h.x f4, x8             # 3.0h

  # single constants: 4.0=0x40800000, 2.0=0x40000000, 9.0=0x41100000, 3.0=0x40400000
  li x5, 0x40800000
  li x6, 0x40000000
  li x7, 0x41100000
  li x8, 0x40400000
  fmv.w.x f10, x5
  fmv.w.x f11, x6
  fmv.w.x f12, x7
  fmv.w.x f13, x8

  # double constants: 4.0=0x4010000000000000, 2.0=0x4000000000000000,
  #                   9.0=0x4022000000000000, 3.0=0x4008000000000000
  li x5, 0x4010000000000000
  li x6, 0x4000000000000000
  li x7, 0x4022000000000000
  li x8, 0x4008000000000000
  fmv.d.x f20, x5
  fmv.d.x f21, x6
  fmv.d.x f22, x7
  fmv.d.x f23, x8

  li x9, 12
div_burst:
  fdiv.h f5, f1, f2          # 4/2 = 2.0h
  fsqrt.h f6, f1             # sqrt(4) = 2.0h
  fdiv.s f14, f10, f11       # 4/2 = 2.0f
  fsqrt.s f15, f10           # sqrt(4) = 2.0f
  fdiv.d f24, f20, f21       # 4/2 = 2.0d
  fsqrt.d f25, f20           # sqrt(4) = 2.0d
  fdiv.h f7, f3, f4          # 9/3 = 3.0h
  fsqrt.h f8, f3             # sqrt(9) = 3.0h
  fdiv.s f16, f12, f13       # 9/3 = 3.0f
  fsqrt.s f17, f12           # sqrt(9) = 3.0f
  fdiv.d f26, f22, f23       # 9/3 = 3.0d
  fsqrt.d f27, f22           # sqrt(9) = 3.0d
  addi x9, x9, -1
  bnez x9, div_burst

  fmv.x.h x11, f5
  li x12, 0x4000
  bne x11, x12, TEST_FAIL
  fmv.x.h x11, f6
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f14
  li x12, 0x40000000
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f15
  bne x11, x12, TEST_FAIL
  fmv.x.d x11, f24
  li x12, 0x4000000000000000
  bne x11, x12, TEST_FAIL
  fmv.x.d x11, f25
  bne x11, x12, TEST_FAIL
  fmv.x.h x11, f7
  li x12, 0x4200
  bne x11, x12, TEST_FAIL
  fmv.x.h x11, f8
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f16
  li x12, 0x40400000
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f17
  bne x11, x12, TEST_FAIL
  fmv.x.d x11, f26
  li x12, 0x4008000000000000
  bne x11, x12, TEST_FAIL
  fmv.x.d x11, f27
  bne x11, x12, TEST_FAIL

  # dependent chain consuming divide result (back-to-back with VMUL/fadd)
  fdiv.s f18, f10, f11       # 2.0
  fadd.s f19, f18, f11       # 4.0
  fdiv.s f18, f19, f11       # 2.0 (uses result of previous fadd)
  fadd.s f19, f18, f11       # 4.0
  fmv.x.w x11, f19
  li x12, 0x40800000
  bne x11, x12, TEST_FAIL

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
