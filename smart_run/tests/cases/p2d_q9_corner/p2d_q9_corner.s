# Pass 2d directed test: Q8 (cnt==7 dual-create) corner attempt.
#
# Contract INTEGRATION5 §3.4 / §7.2 p2d_q9_corner.  Q8 is the structurally
# reachable C910 full-prediction defect: two creates for the same VIQ in one
# cycle when entry cnt==7 OR into the same remaining entry (cnt 7->9, full
# prediction lost).  This pass is observation-only (no RTL fix, no gating);
# this test attempts to maximize the corner by:
#   1. parking an odd number of VIQ0 entries via long-latency fdiv/fsqrt
#      dependencies (VDIV busy holds later VDIV entries not-ready, so pop is
#      suppressed while creates accumulate),
#   2. issuing long straight-line PIPE6-only packets (2 fixed-VIQ0 FP
#      instructions per 4-slot packet direction) that enable create0+create1.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
# Hitting the corner is verified from the B1 observation counters
# (UISA_P2D_Q9 queue=viq0 pipe=6 trig/conflict/cnt9) in the simulation log
# and from legacy-vs-switch observation parity; the architectural results
# below must remain correct either way.
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  li x5, 0x40800000          # 4.0f
  li x6, 0x40000000          # 2.0f
  fmv.w.x f1, x5
  fmv.w.x f2, x6

# ---- segment 1: park dependent entries, then dense PIPE6 stream ----
  fdiv.s f4, f1, f2          # 4/2 = 2.0 (long-latency divider)
  fadd.s f5, f4, f2          # depends on f4 (parked until fdiv completes)
  fadd.s f6, f5, f2
  fadd.s f7, f6, f2
  fadd.s f8, f7, f2
  fadd.s f9, f8, f2
  fadd.s f10, f9, f2
  fadd.s f11, f10, f2
  .rept 32
  fdiv.s f3, f1, f2          # dense PIPE6 (VIQ0) stream, VDIV busy hold
  fdiv.s f12, f1, f2
  .endr

# ---- segment 2: flexible PIPE67 prelude + dense PIPE6 stream ----
  fence
  fadd.s f13, f1, f2         # flexible PIPE67 prelude entries
  fmul.s f14, f1, f2
  fadd.s f15, f13, f2
  fmul.s f16, f15, f2
  .rept 24
  fsqrt.s f17, f1            # sqrt(4) = 2.0, PIPE6 dense
  fsqrt.s f18, f1
  .endr

# ---- segment 3: mixed single/dual create packets ----
  fence
  fdiv.s f19, f1, f2
  fadd.s f20, f1, f2
  fadd.s f21, f20, f2
  fadd.s f22, f21, f2
  .rept 16
  fdiv.s f23, f1, f2
  fadd.s f24, f1, f2
  fdiv.s f25, f1, f2
  fadd.s f26, f1, f2
  .endr

  # architectural result checks (all values unaffected by Q8 observation)
  fmv.x.w x11, f3
  li x12, 0x40000000         # 2.0f
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f18
  li x12, 0x40000000         # sqrt(4) = 2.0f
  bne x11, x12, TEST_FAIL
  fmv.x.w x11, f25
  li x12, 0x40000000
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
