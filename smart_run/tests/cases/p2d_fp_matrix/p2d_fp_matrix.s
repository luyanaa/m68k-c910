# Pass 2d directed test: scalar FP matrix (H/S/D x OP-FP/FMA x rm/fmt).
#
# Exercises contract INTEGRATION5 §7.2 p2d_fp_matrix: all live scalar FP
# decode rows across half/single/double formats, OP-FP arithmetic/sign/
# min-max/compare/classify rows and the four FMA opcodes, plus static and
# dynamic rounding-mode variants and format boundary cases (subnormal, inf,
# zero, negative).  All results are checked against exact architectural
# values (bit-exact for exact operations) via format-appropriate FMV moves.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

# ---------------- half precision (B16) ----------------
  li x5, 0x3c00              # 1.0h
  li x6, 0x4000              # 2.0h
  li x7, 0x4200              # 3.0h
  li x8, 0x4400              # 4.0h
  li x9, 0x4600              # 6.0h
  fmv.h.x f1, x5
  fmv.h.x f2, x6
  fmv.h.x f3, x7
  fmv.h.x f4, x8
  fmv.h.x f5, x9

  fadd.h f6, f1, f2          # 3.0
  fmv.x.h x11, f6
  li x12, 0x4200
  bne x11, x12, TEST_FAIL
  fsub.h f6, f3, f1          # 2.0
  fmv.x.h x11, f6
  li x12, 0x4000
  bne x11, x12, TEST_FAIL
  fmul.h f6, f2, f3          # 6.0
  fmv.x.h x11, f6
  li x12, 0x4600
  bne x11, x12, TEST_FAIL
  fdiv.h f6, f5, f2          # 3.0
  fmv.x.h x11, f6
  li x12, 0x4200
  bne x11, x12, TEST_FAIL
  fsqrt.h f6, f4             # 2.0
  fmv.x.h x11, f6
  li x12, 0x4000
  bne x11, x12, TEST_FAIL

  fsgnj.h f7, f1, f2         # |1| -> 1.0
  fmv.x.h x11, f7
  li x12, 0x3c00
  bne x11, x12, TEST_FAIL
  fsgnjn.h f7, f1, f2        # -|1| -> -1.0
  fmv.x.h x11, f7
  li x12, 0xffffffffffffbc00
  bne x11, x12, TEST_FAIL
  fsgnjx.h f7, f1, f7        # sign xor: -1 -> +1.0? f7=-1 sign xor 1.0 -> -1
  # recompute explicit: fsgnjx(1.0, -1.0) = -(1.0)
  fmv.h.x f8, x5             # f8 = 1.0
  li x12, 0xbc00
  fmv.h.x f9, x12            # f9 = -1.0
  fsgnjx.h f7, f8, f9        # -1.0
  fmv.x.h x11, f7
  li x12, 0xffffffffffffbc00
  bne x11, x12, TEST_FAIL

  fmin.h f7, f1, f2          # 1.0
  fmv.x.h x11, f7
  li x12, 0x3c00
  bne x11, x12, TEST_FAIL
  fmax.h f7, f1, f2          # 2.0
  fmv.x.h x11, f7
  li x12, 0x4000
  bne x11, x12, TEST_FAIL
  feq.h x13, f1, f1
  li x12, 1
  bne x13, x12, TEST_FAIL
  flt.h x13, f1, f2
  bne x13, x12, TEST_FAIL
  fle.h x13, f2, f1
  li x12, 0
  bne x13, x12, TEST_FAIL
  fle.h x13, f1, f2
  li x12, 1
  bne x13, x12, TEST_FAIL
  fclass.h x13, f1
  li x12, 0x40               # +normal
  bne x13, x12, TEST_FAIL
  # boundary: +0, +inf, qNaN classification
  li x12, 0x0000
  fmv.h.x f10, x12
  fclass.h x13, f10
  li x12, 0x10               # +zero
  bne x13, x12, TEST_FAIL
  li x12, 0x7c00
  fmv.h.x f10, x12
  fclass.h x13, f10
  li x12, 0x80               # +inf
  bne x13, x12, TEST_FAIL
  li x12, 0x7e00
  fmv.h.x f10, x12
  fclass.h x13, f10
  li x12, 0x200              # qNaN
  bne x13, x12, TEST_FAIL
  # subnormal boundary
  li x12, 0x0001
  fmv.h.x f10, x12
  fclass.h x13, f10
  li x12, 0x20               # +subnormal
  bne x13, x12, TEST_FAIL

  # FMA 4 variants: a=2*3=6, c=1 -> 7, 5, -5, -7
  fmadd.h f11, f2, f3, f1
  fmv.x.h x11, f11
  li x12, 0x4700
  bne x11, x12, TEST_FAIL
  fmsub.h f11, f2, f3, f1
  fmv.x.h x11, f11
  li x12, 0x4500
  bne x11, x12, TEST_FAIL
  fnmsub.h f11, f2, f3, f1
  fmv.x.h x11, f11
  li x12, 0xffffffffffffc500
  bne x11, x12, TEST_FAIL
  fnmadd.h f11, f2, f3, f1
  fmv.x.h x11, f11
  li x12, 0xffffffffffffc700
  bne x11, x12, TEST_FAIL

  # half static rounding-mode rows (exact value: all rm produce 3.0)
  fadd.h f6, f1, f2, rne
  fmv.x.h x11, f6
  li x12, 0x4200
  bne x11, x12, TEST_FAIL
  fadd.h f6, f1, f2, rtz
  fmv.x.h x11, f6
  bne x11, x12, TEST_FAIL
  fadd.h f6, f1, f2, rdn
  fmv.x.h x11, f6
  bne x11, x12, TEST_FAIL
  fadd.h f6, f1, f2, rup
  fmv.x.h x11, f6
  bne x11, x12, TEST_FAIL
  fadd.h f6, f1, f2, rmm
  fmv.x.h x11, f6
  bne x11, x12, TEST_FAIL

# ---------------- single precision (B32) ----------------
  li x5, 0x3f800000          # 1.0f
  li x6, 0x40000000          # 2.0f
  li x7, 0x40400000          # 3.0f
  li x8, 0x40800000          # 4.0f
  li x9, 0x40c00000          # 6.0f
  fmv.w.x f1, x5
  fmv.w.x f2, x6
  fmv.w.x f3, x7
  fmv.w.x f4, x8
  fmv.w.x f5, x9

  fadd.s f6, f1, f2
  fmv.x.w x11, f6
  li x12, 0x40400000
  bne x11, x12, TEST_FAIL
  fsub.s f6, f3, f1
  fmv.x.w x11, f6
  li x12, 0x40000000
  bne x11, x12, TEST_FAIL
  fmul.s f6, f2, f3
  fmv.x.w x11, f6
  li x12, 0x40c00000
  bne x11, x12, TEST_FAIL
  fdiv.s f6, f5, f2          # 3.0
  fmv.x.w x11, f6
  li x12, 0x40400000
  bne x11, x12, TEST_FAIL
  fsqrt.s f6, f4             # 2.0
  fmv.x.w x11, f6
  li x12, 0x40000000
  bne x11, x12, TEST_FAIL

  fsgnjn.s f7, f1, f2        # -1.0
  fmv.x.w x11, f7
  li x12, 0xffffffffbf800000
  bne x11, x12, TEST_FAIL
  li x12, 0xbf800000
  fmv.w.x f9, x12            # -1.0f
  fsgnjx.s f7, f1, f9        # -1.0
  fmv.x.w x11, f7
  li x12, 0xffffffffbf800000
  bne x11, x12, TEST_FAIL

  fmin.s f7, f1, f2
  fmv.x.w x11, f7
  li x12, 0x3f800000
  bne x11, x12, TEST_FAIL
  fmax.s f7, f1, f2
  fmv.x.w x11, f7
  li x12, 0x40000000
  bne x11, x12, TEST_FAIL
  feq.s x13, f1, f1
  li x12, 1
  bne x13, x12, TEST_FAIL
  flt.s x13, f1, f2
  bne x13, x12, TEST_FAIL
  fle.s x13, f2, f1
  li x12, 0
  bne x13, x12, TEST_FAIL
  fclass.s x13, f1
  li x12, 0x40
  bne x13, x12, TEST_FAIL
  li x12, 0x7f800000
  fmv.w.x f10, x12
  fclass.s x13, f10
  li x12, 0x80               # +inf
  bne x13, x12, TEST_FAIL
  li x12, 0x00000001
  fmv.w.x f10, x12
  fclass.s x13, f10
  li x12, 0x20               # +subnormal
  bne x13, x12, TEST_FAIL

  fmadd.s f11, f2, f3, f1    # 7.0
  fmv.x.w x11, f11
  li x12, 0x40e00000
  bne x11, x12, TEST_FAIL
  fmsub.s f11, f2, f3, f1    # 5.0
  fmv.x.w x11, f11
  li x12, 0x40a00000
  bne x11, x12, TEST_FAIL
  fnmsub.s f11, f2, f3, f1   # -5.0
  fmv.x.w x11, f11
  li x12, 0xffffffffc0a00000
  bne x11, x12, TEST_FAIL
  fnmadd.s f11, f2, f3, f1   # -7.0
  fmv.x.w x11, f11
  li x12, 0xffffffffc0e00000
  bne x11, x12, TEST_FAIL

  fadd.s f6, f1, f2, rne
  fmv.x.w x11, f6
  li x12, 0x40400000
  bne x11, x12, TEST_FAIL
  fadd.s f6, f1, f2, rtz
  fmv.x.w x11, f6
  bne x11, x12, TEST_FAIL
  fadd.s f6, f1, f2, rdn
  fmv.x.w x11, f6
  bne x11, x12, TEST_FAIL
  fadd.s f6, f1, f2, rup
  fmv.x.w x11, f6
  bne x11, x12, TEST_FAIL
  fadd.s f6, f1, f2, rmm
  fmv.x.w x11, f6
  bne x11, x12, TEST_FAIL

# ---------------- double precision (B64) ----------------
  li x5, 0x3ff0000000000000
  li x6, 0x4000000000000000
  li x7, 0x4008000000000000
  li x8, 0x4010000000000000
  li x9, 0x4018000000000000
  fmv.d.x f1, x5
  fmv.d.x f2, x6
  fmv.d.x f3, x7
  fmv.d.x f4, x8
  fmv.d.x f5, x9

  fadd.d f6, f1, f2
  fmv.x.d x11, f6
  li x12, 0x4008000000000000
  bne x11, x12, TEST_FAIL
  fsub.d f6, f3, f1
  fmv.x.d x11, f6
  li x12, 0x4000000000000000
  bne x11, x12, TEST_FAIL
  fmul.d f6, f2, f3
  fmv.x.d x11, f6
  li x12, 0x4018000000000000
  bne x11, x12, TEST_FAIL
  fdiv.d f6, f5, f2          # 3.0
  fmv.x.d x11, f6
  li x12, 0x4008000000000000
  bne x11, x12, TEST_FAIL
  fsqrt.d f6, f4             # 2.0
  fmv.x.d x11, f6
  li x12, 0x4000000000000000
  bne x11, x12, TEST_FAIL

  fsgnjn.d f7, f1, f2        # -1.0
  fmv.x.d x11, f7
  li x12, 0xbff0000000000000
  bne x11, x12, TEST_FAIL
  li x12, 0xbff0000000000000
  fmv.d.x f9, x12
  fsgnjx.d f7, f1, f9        # -1.0
  fmv.x.d x11, f7
  li x12, 0xbff0000000000000
  bne x11, x12, TEST_FAIL

  fmin.d f7, f1, f2
  fmv.x.d x11, f7
  li x12, 0x3ff0000000000000
  bne x11, x12, TEST_FAIL
  fmax.d f7, f1, f2
  fmv.x.d x11, f7
  li x12, 0x4000000000000000
  bne x11, x12, TEST_FAIL
  feq.d x13, f1, f1
  li x12, 1
  bne x13, x12, TEST_FAIL
  flt.d x13, f1, f2
  bne x13, x12, TEST_FAIL
  fle.d x13, f2, f1
  li x12, 0
  bne x13, x12, TEST_FAIL
  fclass.d x13, f1
  li x12, 0x40
  bne x13, x12, TEST_FAIL

  fmadd.d f11, f2, f3, f1    # 7.0
  fmv.x.d x11, f11
  li x12, 0x401c000000000000
  bne x11, x12, TEST_FAIL
  fmsub.d f11, f2, f3, f1    # 5.0
  fmv.x.d x11, f11
  li x12, 0x4014000000000000
  bne x11, x12, TEST_FAIL
  fnmsub.d f11, f2, f3, f1   # -5.0
  fmv.x.d x11, f11
  li x12, 0xc014000000000000
  bne x11, x12, TEST_FAIL
  fnmadd.d f11, f2, f3, f1   # -7.0
  fmv.x.d x11, f11
  li x12, 0xc01c000000000000
  bne x11, x12, TEST_FAIL

  fadd.d f6, f1, f2, rne
  fmv.x.d x11, f6
  li x12, 0x4008000000000000
  bne x11, x12, TEST_FAIL
  fadd.d f6, f1, f2, rtz
  fmv.x.d x11, f6
  bne x11, x12, TEST_FAIL
  fadd.d f6, f1, f2, rdn
  fmv.x.d x11, f6
  bne x11, x12, TEST_FAIL
  fadd.d f6, f1, f2, rup
  fmv.x.d x11, f6
  bne x11, x12, TEST_FAIL
  fadd.d f6, f1, f2, rmm
  fmv.x.d x11, f6
  bne x11, x12, TEST_FAIL

# ---------------- dynamic rounding mode (fcsr.frm) ----------------
  li x6, 0xffffff1f          # clear frm bits [7:5]
  li x8, 0
dt_loop:
  csrr x5, fcsr
  and x5, x5, x6
  slli x9, x8, 5
  or x5, x5, x9
  csrw fcsr, x5
  li x5, 0x3c00
  li x7, 0x4000
  fmv.h.x f1, x5
  fmv.h.x f2, x7
  fadd.h f6, f1, f2, rne      # explicit rm independent of frm
  fmv.x.h x11, f6
  li x12, 0x4200
  bne x11, x12, TEST_FAIL
  fadd.h f6, f1, f2           # dynamic rm = frm
  fmv.x.h x11, f6
  bne x11, x12, TEST_FAIL
  li x5, 0x3f800000
  li x7, 0x40000000
  fmv.w.x f1, x5
  fmv.w.x f2, x7
  fadd.s f6, f1, f2           # dynamic rm = frm
  fmv.x.w x11, f6
  li x12, 0x40400000
  bne x11, x12, TEST_FAIL
  li x5, 0x3ff0000000000000
  li x7, 0x4000000000000000
  fmv.d.x f1, x5
  fmv.d.x f2, x7
  fadd.d f6, f1, f2           # dynamic rm = frm
  fmv.x.d x11, f6
  li x12, 0x4008000000000000
  bne x11, x12, TEST_FAIL
  addi x8, x8, 1
  li x9, 5
  bne x8, x9, dt_loop

  # restore round-to-nearest-even
  csrr x5, fcsr
  and x5, x5, x6
  csrw fcsr, x5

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
