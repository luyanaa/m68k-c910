# Pass 2c directed test: dense load/store replay / LSU substate pressure.
#
# Exercises contract INTEGRATION4 §6/§7:
#   - LSU substate freeze-then-issue replay paths (bar_check, no_spec_check,
#     lq_full, sq_full, rb_full, wait_old, wait_fence, tlb_busy where reachable)
#     via dense load/store bursts, store-to-load forwarding loops, fence
#     sequences (barrier entry), and speculative AMO/SC restart patterns.
#   - dual create / dual issue pressure on pipe3 (load) + pipe4 (store/bar):
#     independent load and store streams.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI
  la x5, buf

  # ---- init 32 dwords: 0x100000001 + i*0x01010101 ----
  mv x7, x5
  li x8, 0x100000001
  li x6, 32
init_loop:
  sd x8, 0(x7)
  addi x8, x8, 0x0101
  addi x7, x7, 8
  addi x6, x6, -1
  bnez x6, init_loop
  ld x11, 0(x5)
  li x12, 0x100000001
  bne x11, x12, TEST_FAIL
  ld x11, 248(x5)
  li x12, 0x100000001
  li x16, 31
  li x17, 0x0101
  li x18, 0
last_sum:
  add x12, x12, x17
  addi x16, x16, -1
  bnez x16, last_sum
  bne x11, x12, TEST_FAIL

  # ---- dense independent load burst (LQ / read-buffer pressure, dual issue) ----
  li x6, 16
load_burst:
  ld x11, 0(x5)
  ld x12, 8(x5)
  ld x13, 16(x5)
  ld x14, 24(x5)
  ld x15, 32(x5)
  ld x16, 40(x5)
  ld x17, 48(x5)
  ld x18, 56(x5)
  ld x19, 64(x5)
  ld x20, 72(x5)
  ld x21, 80(x5)
  ld x22, 88(x5)
  ld x23, 96(x5)
  ld x24, 104(x5)
  ld x25, 112(x5)
  ld x26, 120(x5)
  addi x6, x6, -1
  bnez x6, load_burst

  # ---- dense independent store burst (SQ pressure, dual issue with loads) ----
  li x8, 0x00000000A5A5A5A5
  li x6, 16
store_burst:
  sd x8, 128(x5)
  sd x8, 136(x5)
  sd x8, 144(x5)
  sd x8, 152(x5)
  sd x8, 160(x5)
  sd x8, 168(x5)
  sd x8, 176(x5)
  sd x8, 184(x5)
  sd x8, 192(x5)
  sd x8, 200(x5)
  sd x8, 208(x5)
  sd x8, 216(x5)
  sd x8, 224(x5)
  sd x8, 232(x5)
  sd x8, 240(x5)
  sd x8, 248(x5)
  addi x6, x6, -1
  bnez x6, store_burst
  ld x11, 248(x5)
  bne x11, x8, TEST_FAIL

  # ---- alternating independent load/store stream (dual create + dual issue) ----
  li x6, 16
dual_issue_loop:
  ld x11, 0(x5)
  sd x8, 384(x5)
  ld x12, 8(x5)
  sd x8, 392(x5)
  ld x13, 16(x5)
  sd x8, 400(x5)
  ld x14, 24(x5)
  sd x8, 408(x5)
  ld x15, 32(x5)
  sd x8, 416(x5)
  ld x16, 40(x5)
  sd x8, 424(x5)
  ld x17, 48(x5)
  sd x8, 432(x5)
  ld x18, 56(x5)
  sd x8, 440(x5)
  addi x6, x6, -1
  bnez x6, dual_issue_loop
  ld x11, 440(x5)
  bne x11, x8, TEST_FAIL

  # ---- store-to-load forwarding hammer (no_spec_check / wait_fence) ----
  li x6, 32
fwd_loop:
  sd x8, 0(x5)
  ld x11, 0(x5)
  bne x11, x8, TEST_FAIL
  addi x8, x8, 1
  addi x6, x6, -1
  bnez x6, fwd_loop

  # ---- fence / bar entry hammer (bar_check freeze then issue) ----
  li x8, 0x12345678
  fence.i
  li x6, 16
fence_loop:
  sw x8, 0(x5)
  sw x8, 64(x5)
  fence rw,rw
  lwu x11, 0(x5)
  bne x11, x8, TEST_FAIL
  fence iorw,iorw
  lwu x11, 64(x5)
  bne x11, x8, TEST_FAIL
  addi x6, x6, -1
  bnez x6, fence_loop

  # ---- AMO loop (wait_old / atomic restart pressure) ----
  la x13, buf
  addi x13, x13, 256
  sd x0, 0(x13)
  li x12, 1
  li x6, 32
  li x23, 0
amo_loop:
  amoadd.d x11, x12, (x13)
  add x23, x23, x11
  addi x6, x6, -1
  bnez x6, amo_loop
  li x14, 496
  bne x23, x14, TEST_FAIL
  ld x15, 0(x13)
  li x16, 32
  bne x15, x16, TEST_FAIL

  # ---- LR/SC loop (reservation / atomic restart) ----
  addi x13, x13, 8
  sd x0, 0(x13)
  li x8, 0x000000005A5A5A5A
  li x6, 32
  li x23, 0
lrsc_loop:
  lr.w x7, (x13)
  sc.w x9, x8, (x13)
  add x23, x23, x9
  addi x6, x6, -1
  bnez x6, lrsc_loop
  bnez x23, TEST_FAIL
  lw x15, 0(x13)
  bne x15, x8, TEST_FAIL

  # ---- alternating branch with AMO (speculative atomic restart) ----
  addi x13, x13, 8
  sd x0, 0(x13)
  li x12, 1
  li x6, 32
  li x7, 0
br_amo_loop:
  andi x8, x7, 1
  bnez x8, br_amo_alt
  addi x7, x7, 1
  amoadd.w x11, x12, (x13)
  j br_amo_join
br_amo_alt:
  addi x7, x7, 2
  amoadd.w x11, x12, (x13)
br_amo_join:
  addi x6, x6, -1
  bnez x6, br_amo_loop
  lw x15, 0(x13)
  li x16, 32
  bne x15, x16, TEST_FAIL

  # ---- small backward loop cold-start hammer ----
  la x13, buf
  li x8, 0x0000000033333333
  li x6, 16
cold_loop:
  sw x8, 0(x13)
  lw x11, 0(x13)
  bne x11, x8, TEST_FAIL
  amoadd.w x12, x6, (x13)
  addi x6, x6, -1
  bnez x6, cold_loop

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

.data
.align 6
buf:
  .space 512
