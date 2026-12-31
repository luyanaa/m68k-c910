# Pass 2d directed test: VIQ0/VIQ1 fill, freeze/replay, dual-create, bypass.
#
# Exercises contract INTEGRATION5 §7.2 p2d_viq_fill and §3.3/§4 transport
# pairing obligations:
#   - >8 deep dependent same-queue FP chains (VIQ0 arithmetic chain, VIQ1
#     cross-format convert chain) that exceed the 8-entry queue, forcing
#     freeze/stable/replay and issue-vs-create backlog;
#   - dense independent FP bursts maximizing dual-create same-cycle and
#     issue/bypass interleaving (bypass path when queue is empty, entry path
#     when queue is populated);
#   - long-latency fdiv/fsqrt sources feeding dependent consumers (launch-fail
#     replay / source-ready hold).
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

# ---------------- dense independent FP burst (dual create + entry path) ----
  li x5, 0x3f800000          # 1.0f
  li x6, 0x40000000          # 2.0f
  fmv.w.x f1, x5
  fmv.w.x f2, x6
  li x7, 8
indep_loop:
  fadd.s f3, f1, f2          # 3.0
  fadd.s f4, f2, f1          # 3.0
  fmul.s f5, f1, f2          # 2.0
  fsub.s f6, f3, f1          # 2.0
  fadd.s f7, f4, f5          # 5.0
  fadd.s f8, f3, f4          # 6.0
  fmul.s f9, f5, f5          # 4.0
  fadd.s f10, f6, f7         # 7.0
  fadd.s f11, f8, f9         # 10.0
  fadd.s f12, f10, f11       # 17.0
  addi x7, x7, -1
  bnez x7, indep_loop
  fmv.x.w x11, f12
  li x12, 0x41880000         # 17.0f
  bne x11, x12, TEST_FAIL

# ---------------- 14-deep dependent VIQ0 chain (freeze/replay) ------------
  li x5, 0x3f800000          # 1.0f
  fmv.w.x f1, x5
  fmv.w.x f2, x5             # 1.0f
  fadd.s f2, f2, f1          # 2.0
  fadd.s f2, f2, f1          # 3.0
  fadd.s f2, f2, f1          # 4.0
  fadd.s f2, f2, f1          # 5.0
  fadd.s f2, f2, f1          # 6.0
  fadd.s f2, f2, f1          # 7.0
  fadd.s f2, f2, f1          # 8.0
  fadd.s f2, f2, f1          # 9.0
  fadd.s f2, f2, f1          # 10.0
  fadd.s f2, f2, f1          # 11.0
  fadd.s f2, f2, f1          # 12.0
  fadd.s f2, f2, f1          # 13.0
  fadd.s f2, f2, f1          # 14.0
  fmv.x.w x11, f2
  li x12, 0x41600000         # 14.0f
  bne x11, x12, TEST_FAIL

# ---------------- 12-deep dependent VIQ1 chain (pipe7-only converts) ------
  li x5, 0x3ff0000000000000  # 1.0d
  fmv.d.x f3, x5
  fcvt.s.d f4, f3            # 1.0f (pipe7-only row)
  fcvt.d.s f4, f4            # 1.0d
  fcvt.s.d f4, f4
  fcvt.d.s f4, f4
  fcvt.s.d f4, f4
  fcvt.d.s f4, f4
  fcvt.s.d f4, f4
  fcvt.d.s f4, f4
  fcvt.s.d f4, f4
  fcvt.d.s f4, f4
  fcvt.s.d f4, f4
  fcvt.d.s f4, f4
  fmv.x.d x11, f4
  li x12, 0x3ff0000000000000
  bne x11, x12, TEST_FAIL

# ---------------- fdiv/fsqrt long-latency source -> dependent consumers ---
  li x5, 0x40800000          # 4.0f
  li x6, 0x40000000          # 2.0f
  fmv.w.x f5, x5
  fmv.w.x f6, x6
  fdiv.s f7, f5, f6          # 2.0
  fadd.s f8, f7, f6          # 4.0 (depends on fdiv)
  fadd.s f9, f8, f6          # 6.0
  fadd.s f10, f9, f6         # 8.0
  fadd.s f11, f10, f6        # 10.0
  fadd.s f12, f11, f6        # 12.0
  fadd.s f13, f12, f6        # 14.0
  fadd.s f14, f13, f6        # 16.0
  fadd.s f15, f14, f6        # 18.0
  fadd.s f16, f15, f6        # 20.0
  fadd.s f17, f16, f6        # 22.0
  fadd.s f18, f17, f6        # 24.0
  fsqrt.s f19, f5            # 2.0
  fadd.s f20, f19, f6        # 4.0
  fadd.s f21, f20, f6        # 6.0
  fadd.s f22, f21, f6        # 8.0
  fadd.s f23, f22, f6        # 10.0
  fmv.x.w x11, f18
  li x12, 0x41c00000         # 24.0f
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f23
  li x12, 0x41200000         # 10.0f
  bne x11, x12, TEST_FAIL

# ---------------- bypass path: drain then immediate single FP ------------
  fence
  fmv.w.x f24, x5
  fadd.s f25, f24, f6        # 6.0 (empty-queue bypass candidate)
  fmv.x.w x11, f25
  li x12, 0x40c00000         # 6.0f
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
