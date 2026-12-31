# Pass 2d directed test: FP convert / move / classify / compare rows.
#
# Exercises contract INTEGRATION5 §7.2 p2d_fp_convert: all live scalar FCVT
# directions (fcvt.{w,wu,l,lu}.{h,s,d}, fcvt.{h,s,d}.{w,wu,l,lu}),
# cross-format fcvt (s.d/d.s/s.h/h.s/d.h/h.d), FMV moves (fmv.{h,w,d}.x /
# fmv.x.{h,w,d}), FCLASS and FEQ/FLT/FLE across H/S/D, plus static rounding
# mode variants and illegal-instruction trap boundary.
#
# Dead-fcvt divergence note (contract §2.5/P2DDIV): the pipe6 decoder has its
# FCVT rows commented out (pipe6-only dead scalar rows); ID routes fcvt rows
# to PIPE7.  Those pipe6 dead rows (and the pipe7-only live rows) are
# registered line-by-line in the P2DDIV accepted-divergence table (cls 1/2,
# B2 report §3.3); this test exercises the live pipe7 convert paths and does
# not claim the dead pipe6 decoder rows are reachable.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
.macro INSTALL_TRAP CAUSE
  la x5, vector_table
  la x6, trap_handler
  addi x6, x6, 4
  li x7, \CAUSE
  slli x7, x7, 3
  add x5, x5, x7
  sd x6, 0(x5)
.endm
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI
  INSTALL_TRAP 2
  # OPTIONAL_WRITE_BELOW

# ---------------- half convert (B16) ----------------
  li x5, 0x4100              # 2.5h
  fmv.h.x f1, x5
  fcvt.w.h x11, f1           # default rne -> 2
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.w.h x11, f1, rne
  bne x11, x12, TEST_FAIL
  fcvt.w.h x11, f1, rtz
  bne x11, x12, TEST_FAIL
  fcvt.w.h x11, f1, rdn
  bne x11, x12, TEST_FAIL
  fcvt.w.h x11, f1, rup      # 2.5 -> 3
  li x12, 3
  bne x11, x12, TEST_FAIL
  fcvt.w.h x11, f1, rmm      # ties away from zero -> 3
  li x12, 3
  bne x11, x12, TEST_FAIL
  fcvt.wu.h x11, f1
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.l.h x11, f1
  bne x11, x12, TEST_FAIL
  fcvt.lu.h x11, f1
  bne x11, x12, TEST_FAIL
  # negative rounding boundary -2.5h = 0xc100
  li x5, 0xc100
  fmv.h.x f1, x5
  fcvt.w.h x11, f1, rdn      # -3
  li x12, -3
  bne x11, x12, TEST_FAIL
  fcvt.w.h x11, f1, rup      # -2
  li x12, -2
  bne x11, x12, TEST_FAIL
  fcvt.w.h x11, f1, rtz      # -2
  bne x11, x12, TEST_FAIL

  li x5, 3
  fcvt.h.w f2, x5            # 3.0h
  fmv.x.h x11, f2
  li x12, 0x4200
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.h.wu f2, x5
  fmv.x.h x11, f2
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.h.l f2, x5
  fmv.x.h x11, f2
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.h.lu f2, x5
  fmv.x.h x11, f2
  bne x11, x12, TEST_FAIL

  # fmv move roundtrip (half)
  li x5, 0x3800              # 0.5h
  fmv.h.x f3, x5
  fmv.x.h x11, f3
  li x12, 0x3800
  bne x11, x12, TEST_FAIL

# ---------------- single convert (B32) ----------------
  li x5, 0x40200000          # 2.5f
  fmv.w.x f1, x5
  fcvt.w.s x11, f1
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.w.s x11, f1, rup
  li x12, 3
  bne x11, x12, TEST_FAIL
  fcvt.w.s x11, f1, rdn
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.w.s x11, f1, rtz
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.w.s x11, f1, rmm      # ties away from zero -> 3
  li x12, 3
  bne x11, x12, TEST_FAIL
  fcvt.wu.s x11, f1
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.l.s x11, f1
  bne x11, x12, TEST_FAIL
  fcvt.lu.s x11, f1
  bne x11, x12, TEST_FAIL

  li x5, 3
  fcvt.s.w f2, x5            # 3.0f
  fmv.x.w x11, f2
  li x12, 0x40400000
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.s.wu f2, x5
  fmv.x.w x11, f2
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.s.l f2, x5
  fmv.x.w x11, f2
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.s.lu f2, x5
  fmv.x.w x11, f2
  bne x11, x12, TEST_FAIL

  li x5, 0x3f800000          # 1.0f
  fmv.w.x f3, x5
  fmv.x.w x11, f3
  li x12, 0x3f800000
  bne x11, x12, TEST_FAIL

# ---------------- double convert (B64) ----------------
  li x5, 0x4004000000000000  # 2.5d
  fmv.d.x f1, x5
  fcvt.w.d x11, f1
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.w.d x11, f1, rup
  li x12, 3
  bne x11, x12, TEST_FAIL
  fcvt.wu.d x11, f1
  li x12, 2
  bne x11, x12, TEST_FAIL
  fcvt.l.d x11, f1
  bne x11, x12, TEST_FAIL
  fcvt.lu.d x11, f1
  bne x11, x12, TEST_FAIL
  li x5, 0x4008000000000000  # 3.0d
  fmv.d.x f1, x5
  fcvt.l.d x11, f1
  li x12, 3
  bne x11, x12, TEST_FAIL
  fcvt.lu.d x11, f1
  bne x11, x12, TEST_FAIL

  li x5, 3
  fcvt.d.w f2, x5            # 3.0d
  fmv.x.d x11, f2
  li x12, 0x4008000000000000
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.d.wu f2, x5
  fmv.x.d x11, f2
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.d.l f2, x5
  fmv.x.d x11, f2
  bne x11, x12, TEST_FAIL
  li x5, 3
  fcvt.d.lu f2, x5
  fmv.x.d x11, f2
  bne x11, x12, TEST_FAIL

  li x5, 0x3ff0000000000000  # 1.0d
  fmv.d.x f3, x5
  fmv.x.d x11, f3
  li x12, 0x3ff0000000000000
  bne x11, x12, TEST_FAIL

# ---------------- cross-format convert ----------------
  li x5, 0x4004000000000000  # 2.5d
  fmv.d.x f1, x5
  fcvt.s.d f2, f1            # 2.5f
  fmv.x.w x11, f2
  li x12, 0x40200000
  bne x11, x12, TEST_FAIL
  fcvt.h.d f2, f1            # 2.5h
  fmv.x.h x11, f2
  li x12, 0x4100
  bne x11, x12, TEST_FAIL

  li x5, 0x40200000          # 2.5f
  fmv.w.x f1, x5
  fcvt.d.s f2, f1            # 2.5d
  fmv.x.d x11, f2
  li x12, 0x4004000000000000
  bne x11, x12, TEST_FAIL
  fcvt.h.s f2, f1            # 2.5h
  fmv.x.h x11, f2
  li x12, 0x4100
  bne x11, x12, TEST_FAIL

  li x5, 0x4100              # 2.5h
  fmv.h.x f1, x5
  fcvt.s.h f2, f1            # 2.5f
  fmv.x.w x11, f2
  li x12, 0x40200000
  bne x11, x12, TEST_FAIL
  fcvt.d.h f2, f1            # 2.5d
  fmv.x.d x11, f2
  li x12, 0x4004000000000000
  bne x11, x12, TEST_FAIL

# ---------------- fclass all classes (single + representative h/d) --------
  li x5, 0xff800000          # -inf
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x1
  bne x11, x12, TEST_FAIL
  li x5, 0xbf800000          # -normal
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x2
  bne x11, x12, TEST_FAIL
  li x5, 0x80000001          # -subnormal
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x4
  bne x11, x12, TEST_FAIL
  li x5, 0x80000000          # -zero
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x8
  bne x11, x12, TEST_FAIL
  li x5, 0x00000000
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x10
  bne x11, x12, TEST_FAIL
  li x5, 0x00000001          # +subnormal
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x20
  bne x11, x12, TEST_FAIL
  li x5, 0x3f800000
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x40
  bne x11, x12, TEST_FAIL
  li x5, 0x7f800000
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x80
  bne x11, x12, TEST_FAIL
  li x5, 0x7f800001          # sNaN
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x100
  bne x11, x12, TEST_FAIL
  li x5, 0x7fc00000          # qNaN
  fmv.w.x f1, x5
  fclass.s x11, f1
  li x12, 0x200
  bne x11, x12, TEST_FAIL

  # half & double fclass representatives
  li x5, 0x7c00
  fmv.h.x f1, x5
  fclass.h x11, f1
  li x12, 0x80
  bne x11, x12, TEST_FAIL
  li x5, 0xfff0000000000000
  fmv.d.x f1, x5
  fclass.d x11, f1
  li x12, 0x1
  bne x11, x12, TEST_FAIL

# ---------------- compare rows across formats, incl NaN unordered -------
  li x5, 0x3f800000
  li x6, 0x40000000
  fmv.w.x f1, x5
  fmv.w.x f2, x6
  feq.s x11, f1, f1
  li x12, 1
  bne x11, x12, TEST_FAIL
  flt.s x11, f1, f2
  bne x11, x12, TEST_FAIL
  fle.s x11, f2, f1
  li x12, 0
  bne x11, x12, TEST_FAIL
  li x5, 0x7fc00000
  fmv.w.x f3, x5
  feq.s x11, f3, f3
  li x12, 0
  bne x11, x12, TEST_FAIL
  flt.s x11, f3, f2
  bne x11, x12, TEST_FAIL
  fle.s x11, f3, f2
  bne x11, x12, TEST_FAIL

  li x5, 0x3c00
  li x6, 0x4000
  fmv.h.x f1, x5
  fmv.h.x f2, x6
  feq.h x11, f1, f1
  li x12, 1
  bne x11, x12, TEST_FAIL
  flt.h x11, f1, f2
  bne x11, x12, TEST_FAIL
  fle.h x11, f1, f2
  bne x11, x12, TEST_FAIL

  li x5, 0x3ff0000000000000
  li x6, 0x4000000000000000
  fmv.d.x f1, x5
  fmv.d.x f2, x6
  feq.d x11, f1, f1
  li x12, 1
  bne x11, x12, TEST_FAIL
  flt.d x11, f1, f2
  bne x11, x12, TEST_FAIL
  fle.d x11, f1, f2
  bne x11, x12, TEST_FAIL
  # NaN unordered for double
  li x5, 0x7ff8000000000000
  fmv.d.x f3, x5
  feq.d x11, f3, f3
  li x12, 0
  bne x11, x12, TEST_FAIL
  flt.d x11, f3, f2
  bne x11, x12, TEST_FAIL
  fle.d x11, f3, f2
  bne x11, x12, TEST_FAIL

# ---------------- illegal FP boundary (trap count) ----------------
  li x31, 0
  .word 0x0020d1d3           # fadd.s with illegal rm=101 (funct3=5)
  .word 0xffffffff           # canonical illegal
  li x12, 2
  bne x31, x12, TEST_FAIL

  j TEST_EXIT

.align 2
trap_handler:
  addi x31, x31, 1
  csrr x30, mepc
  addi x30, x30, 4
  csrw mepc, x30
  mret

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
