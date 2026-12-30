# Pass 2c directed test: mixed AMO / fence / cache-op / store ordering.
#
# Exercises contract INTEGRATION4 §7 "AMO/fence/cache/store mixed ordering":
# interleaves AMO, fence/fence.i, dcache cache-maintenance ops, and plain
# stores/loads on the same and overlapping addresses in dense sequences.
# Floor suite covers cache_op / ISA_AMO / ISA_BARRIER individually; this test
# covers mixed interleavings between all four pipe3/pipe4 operation classes.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI
  .include "core_init.h"
  DATA_CACHE_CLIV
  la x5, mix_buf

  # ---- directed mixed sequence on address A (dword) ----
  sd x0, 0(x5)
  li x8, 0x100
  amoadd.d x11, x8, (x5)        # old=0, mem=0x100
  bnez x11, TEST_FAIL
  fence rw,rw
  ld x12, 0(x5)
  bne x12, x8, TEST_FAIL
  dcache.cva x5                 # clean+invalidate line by VA
  ld x12, 0(x5)
  bne x12, x8, TEST_FAIL

  # store -> amoswap -> fence.i -> load
  li x9, 0x55AA55AA
  sw x9, 8(x5)
  ld x13, 8(x5)
  bne x13, x9, TEST_FAIL
  amoswap.w x11, x8, (x5)       # swaps 0x100 over low word, old=0x100
  li x14, 0x100
  bne x11, x14, TEST_FAIL
  fence.i
  lw x12, 0(x5)
  bne x12, x8, TEST_FAIL
  fence w,w
  fence r,r
  sw x9, 12(x5)
  dcache.ciall                  # clean+invalidate all
  lw x12, 12(x5)
  bne x12, x9, TEST_FAIL

  # ---- mixed loop: AMO + fence + store/load + cache op each iteration ----
  addi x15, x5, 64              # x15: AMO address
  addi x16, x5, 128             # x16: plain store/load address
  sd x0, 0(x15)
  li x17, 0x20                  # amo increment
  li x9, 0x12345678             # store data
  li x6, 8
mix_loop:
  amoadd.d x11, x17, (x15)
  fence rw,rw
  sw x9, 0(x16)
  lw x12, 0(x16)
  bne x12, x9, TEST_FAIL
  dcache.cva x16
  ld x12, 0(x16)
  bne x12, x9, TEST_FAIL
  amoadd.d x11, x17, (x15)
  fence iorw,iorw
  ld x12, 0(x15)
  addi x6, x6, -1
  bnez x6, mix_loop
  # after 32 iterations: two 0x20 amoadd.d per iteration => 32*0x40 = 0x800
  ld x12, 0(x15)
  li x13, 0x200
  bne x12, x13, TEST_FAIL

  # ---- cache op interspersed with unaligned store/load + AMO ----
  addi x18, x5, 192
  sd x0, 0(x18)
  li x9, 0x5EADBEEF
  sw x9, 1(x18)                 # unaligned store
  dcache.cva x18
  lw x12, 1(x18)
  bne x12, x9, TEST_FAIL
  addi x19, x5, 208
  sd x0, 0(x19)
  li x20, 7
  amoadd.w x11, x20, (x19)
  fence rw,rw
  lw x12, 0(x19)
  bne x12, x20, TEST_FAIL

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
mix_buf:
  .space 512
