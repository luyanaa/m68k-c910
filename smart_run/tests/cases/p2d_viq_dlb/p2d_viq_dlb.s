# Pass 2d directed test: VIQ0/VIQ1 mixed routing + DLB double-queue balance.
#
# Exercises contract INTEGRATION5 §7.2 p2d_viq_dlb and §3.2 Q9 obligation:
# mixes PIPE6-only (fdiv/fsqrt), PIPE7-only (fcvt) and flexible PIPE67
# (fadd/fmul/fma) scalar FP instructions in dense 4-slot packets so the
# legacy DLB reassignment (ctrl_viq_dlb_en / viq0_c0>viq1_c0>viq0_c1>viq1_c1
# priority and cross-queue create-entry broadcast) is exercised under load.
# Dependent chains keep both queues populated while flexible ops are
# rebalanced between VIQ0 and VIQ1.  Results are checked architecture-level
# (routing must be transparent).
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  li x5, 0x3f800000          # 1.0f
  li x6, 0x40000000          # 2.0f
  fmv.w.x f1, x5
  fmv.w.x f2, x6
  li x5, 0x4000000000000000  # 2.0d
  fmv.d.x f9, x5
  li x7, 8
mix_loop:
  # flexible PIPE67 chain (4 slots)
  fadd.s f3, f1, f2          # 3.0
  fadd.s f4, f3, f1          # 4.0
  fadd.s f5, f4, f1          # 5.0
  fadd.s f6, f5, f1          # 6.0
  # pipe6-only (VDIV) and flexible mul/fma
  fmul.s f7, f6, f1          # 6.0
  fmadd.s f8, f7, f2, f1     # 13.0
  fdiv.s f10, f2, f1         # 2.0
  # pipe7-only cross-format convert chain
  fcvt.s.d f11, f9           # 2.0f
  fcvt.d.s f9, f11           # 2.0d
  fmv.w.x f12, x5            # MTVR sideband hold
  fmv.x.w x11, f8
  li x12, 0x41500000         # 13.0f
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f10
  li x12, 0x40000000         # 2.0f
  bne x11, x12, TEST_FAIL
  addi x7, x7, -1
  bnez x7, mix_loop
  fmv.x.d x11, f9
  li x12, 0x4000000000000000
  bne x11, x12, TEST_FAIL

# ---------------- flexible burst to push DLB imbalance -----------------
  li x7, 4
dlb_burst:
  fadd.s f13, f1, f2
  fadd.s f14, f13, f1
  fadd.s f15, f14, f1
  fadd.s f16, f15, f1
  fmul.s f17, f16, f1
  fmul.s f18, f17, f1
  fmadd.s f19, f18, f1, f1
  fmadd.s f20, f19, f1, f1
  fadd.s f21, f20, f1
  fadd.s f22, f21, f1
  fadd.s f23, f22, f1
  fadd.s f24, f23, f1
  addi x7, x7, -1
  bnez x7, dlb_burst
  fmv.x.w x11, f24
  # f24 = 12.0f (f16=6, +2 fmadd, +4 fadd)
  li x12, 0x41400000
  bne x11, x12, TEST_FAIL

# ---------------- pipe6 + pipe7 mixed back-to-back ---------------------
  li x7, 6
pq_loop:
  fdiv.s f25, f2, f1         # pipe6
  fcvt.s.d f26, f9           # pipe7
  fsqrt.s f27, f2            # pipe6 (sqrt(2) not exact; not result-checked)
  fcvt.d.s f9, f26           # pipe7
  fadd.s f28, f27, f1        # flexible consumer
  addi x7, x7, -1
  bnez x7, pq_loop
  fmv.x.d x11, f9
  li x12, 0x4000000000000000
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
