# Pass 2d (lane 2d-B1) directed VIQ transport stress test.
#
# Exercises contract INTEGRATION5 §3.3/§4 transport pairing domain on live
# scalar FP traffic:
#   - dual VIQ create / entry capture / single 8:1 issue / bypass (dense
#     independent FP bursts + dependent FP chains)
#   - freeze / stable / replay proxy observation on issued + dependency ops
#   - fdiv/fsqrt back-to-back (VDIV busy create gate on viq0/pipe6)
#   - fmv.h/w/d.x + fmv.x/w + fclass interleaved with FP arithmetic
#     (MTVR/MFVR interleave + lch_rdy sideband hold)
#   - fcvt / FMA / compare rows (pipe7-only + shared decode rows)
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
  fmv.w.x f0, x0

  # ---- dense independent FP burst (VIQ fill + dual create + bypass) ----
  li x7, 16
stress_loop:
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
  # dependent chain (source-ready / freeze pressure)
  fadd.s f13, f12, f1        # 18.0
  fadd.s f14, f13, f1        # 19.0
  fadd.s f15, f14, f1        # 20.0
  # compare / sign / min / classify rows
  fsgnj.s f16, f5, f5
  fmin.s f17, f3, f7
  fmax.s f18, f3, f7
  feq.s x11, f3, f3
  li x12, 1
  bne x11, x12, TEST_FAIL
  flt.s x13, f3, f4
  bnez x13, TEST_FAIL
  fle.s x14, f3, f4
  beqz x14, TEST_FAIL
  fclass.s x15, f1
  beqz x15, TEST_FAIL
  # move-back + convert (pipe7-only rows)
  fmv.x.w x8, f3
  li x9, 0x40400000
  bne x8, x9, TEST_FAIL
  fcvt.w.s x8, f15
  li x9, 20
  bne x8, x9, TEST_FAIL
  fcvt.s.w f19, x9
  fadd.s f20, f19, f1        # 21.0
  fmv.x.w x8, f20
  li x9, 0x41a80000
  bne x8, x9, TEST_FAIL
  # FMA shared row
  fmadd.s f21, f1, f2, f1    # 1*2+1 = 3.0
  fmv.x.w x8, f21
  li x9, 0x40400000
  bne x8, x9, TEST_FAIL
  addi x7, x7, -1
  bnez x7, stress_loop

  # ---- fdiv / fsqrt back-to-back (VDIV busy create gate) ----
  li x7, 12
div_loop:
  fdiv.s f22, f2, f1         # 2.0
  fsqrt.s f23, f2            # sqrt(2) ~ 1.41421356
  fdiv.s f24, f1, f1         # 1.0
  fdiv.s f25, f2, f1         # 2.0
  fsqrt.s f26, f1            # 1.0
  fdiv.s f27, f2, f1         # 2.0
  fmv.x.w x8, f22
  li x9, 0x40000000
  bne x8, x9, TEST_FAIL
  addi x7, x7, -1
  bnez x7, div_loop

  # ---- dense straight-line PIPE6 stream (VIQ0 fill; Q8 cnt==7 attempt) ----
  li x7, 8
pipe6_fill_loop:
  fdiv.s f8, f2, f1
  fdiv.s f9, f2, f1
  fdiv.s f10, f2, f1
  fdiv.s f11, f2, f1
  fdiv.s f12, f2, f1
  fdiv.s f13, f2, f1
  fdiv.s f14, f2, f1
  fdiv.s f15, f2, f1
  fsqrt.s f16, f2
  fsqrt.s f17, f2
  fsqrt.s f18, f2
  fsqrt.s f19, f2
  fsqrt.s f20, f2
  fsqrt.s f21, f2
  fsqrt.s f22, f2
  fsqrt.s f23, f2
  fmv.x.w x8, f8
  li x9, 0x40000000
  bne x8, x9, TEST_FAIL
  addi x7, x7, -1
  bnez x7, pipe6_fill_loop

  # ---- MTVR/MFVR move interleave with FP arithmetic (stall_hold) ----
  li x7, 12
move_loop:
  fmv.w.x f28, x5
  fmv.h.x f29, x5
  fmv.d.x f30, x6
  fadd.s f31, f28, f1        # 2.0
  fmv.x.w x8, f31
  li x9, 0x40000000
  bne x8, x9, TEST_FAIL
  fmv.x.d x8, f30
  mul x11, x5, x6            # pipe1 mult pressure
  fmv.x.w x12, f31           # MFVR on VIQ1 + mult stall candidate
  addi x7, x7, -1
  bnez x7, move_loop

  # ---- FP dependency + branch mix (flush / replay observation) ----
  li x7, 8
dep_loop:
  fadd.s f3, f1, f2
  beq x7, x7, dep_taken
  j TEST_FAIL
dep_taken:
  fadd.s f4, f3, f3          # 6.0 (dependent on f3)
  fmul.s f5, f4, f2          # 12.0 (dependent)
  fmv.x.w x8, f5
  li x9, 0x41400000
  bne x8, x9, TEST_FAIL
  addi x7, x7, -1
  bnez x7, dep_loop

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
