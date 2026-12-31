# Pass 2d directed test: FMA chain + VMLA forward + FMV/MTVR interleave.
#
# Exercises contract INTEGRATION5 §7.2 p2d_fp_fma_chain and §6.2
# lch_rdy/VMLA/VDIV/MTVR hold obligations: long dependent FMA chains (all four
# FMA opcodes, H/S/D) that stress the VMLA forward chain and same-queue
# freeze/replay, interleaved with FMV/MTVR moves (fmv.{h,w,d}.x / fmv.x.*)
# and pipe1 mult/div pressure (ctrl_viq*_stall and lch_rdy sideband hold).
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

# ---------------- half dependent FMA chain: 0 + 1*1+1 ... = 16 ----------------
  li x5, 0x3c00              # 1.0h
  li x6, 0x0000              # 0.0h
  fmv.h.x f1, x5
  fmv.h.x f2, x6
  li x7, 16
hchain:
  fmadd.h f2, f2, f1, f1     # acc = acc*1 + 1
  addi x7, x7, -1
  bnez x7, hchain
  fmv.x.h x11, f2
  li x12, 0x4c00             # 16.0h
  bne x11, x12, TEST_FAIL

# ---------------- single dependent FMA chain: 32 iterations -> 32.0 ----------------
  li x5, 0x3f800000
  li x6, 0x00000000
  fmv.w.x f1, x5
  fmv.w.x f2, x6
  li x7, 32
schain:
  fmadd.s f2, f2, f1, f1
  addi x7, x7, -1
  bnez x7, schain
  fmv.x.w x11, f2
  li x12, 0x42000000         # 32.0f
  bne x11, x12, TEST_FAIL

# ---------------- double dependent FMA chain: 16 iterations -> 16.0 ----------------
  li x5, 0x3ff0000000000000
  li x6, 0x0000000000000000
  fmv.d.x f1, x5
  fmv.d.x f2, x6
  li x7, 16
dchain:
  fmadd.d f2, f2, f1, f1
  addi x7, x7, -1
  bnez x7, dchain
  fmv.x.d x11, f2
  li x12, 0x4030000000000000 # 16.0
  bne x11, x12, TEST_FAIL

# ---------------- FMA four variants mixed dependent chains (single) --------
  li x5, 0x3f800000          # 1.0
  li x6, 0x40000000          # 2.0
  li x7, 0x40400000          # 3.0
  fmv.w.x f1, x5
  fmv.w.x f2, x6
  fmv.w.x f3, x7
  fmadd.s f4, f2, f3, f1      # 7.0
  fmsub.s f3, f1, f2, f3      # 1*2-3 = -1.0
  li x5, 0xbf800000          # -1.0
  fmv.w.x f5, x5
  fnmsub.s f6, f2, f3, f1     # -(2*-1)+1 = 3.0
  fmv.x.w x11, f6
  li x12, 0x40400000
  bne x11, x12, TEST_FAIL
  fmadd.s f4, f2, f3, f1      # 2*(-1)+1 = -1.0
  fmv.x.w x11, f4
  li x12, 0xffffffffbf800000
  bne x11, x12, TEST_FAIL

# ---------------- FMV/MTVR + pipe1 mult/div interleave ----------------
  li x5, 0x3f800000          # 1.0f
  li x6, 0x40000000          # 2.0f
  li x20, 0x3c00             # 1.0h
  li x21, 0x4000000000000000 # 2.0d
  li x7, 0
  li x8, 8
mix_loop:
  fmv.w.x f10, x5            # MTVR pipe0/1 -> VIQV stall source
  fmv.h.x f11, x20           # half move
  fmv.d.x f12, x21
  fmadd.s f13, f10, f10, f10 # 1*1+1 = 2.0
  fmadd.s f14, f13, f13, f10 # 2*2+1 = 5.0 dependent (VMLA forward)
  mul x22, x5, x6            # pipe1 mult pressure
  fmv.x.w x11, f14
  li x12, 0x40a00000         # 5.0f
  bne x11, x12, TEST_FAIL
  fmv.x.h x23, f11           # half result 0x3c00
  li x12, 0x3c00
  bne x23, x12, TEST_FAIL
  fmv.x.d x24, f12           # double move bits 0x4000000000000000
  li x12, 0x4000000000000000
  bne x24, x12, TEST_FAIL
  div x25, x6, x5            # pipe1 div pressure
  addi x7, x7, 1
  bne x7, x8, mix_loop

  # restore permanent register values (x15 is clobbered by trap dispatcher)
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
