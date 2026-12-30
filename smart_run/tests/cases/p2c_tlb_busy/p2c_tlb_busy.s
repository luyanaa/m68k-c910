# Pass 2c directed test: TLB busy replay substate via MMU UTLB misses.
#
# Exercises contract INTEGRATION4 §6 LSU substate "tlb_busy" freeze-then-issue:
# enables the MMU with a 1G identity mapping, switches to S mode, and loops
# sfence.vma (flushes UTLB) followed by load/store, forcing repeated UTLB miss
# -> walk -> wakeup cycles so entries freeze on tlb_busy and replay on wakeup.
# Also exercises the SFENCE (pipe4 BARRIER/SFENCE) entry path.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  # cskyisaee = 1 (mxstatus bit 22 cleared then re-enabled)
  li    x9, 0x400000
  csrc  mxstatus, x9
  csrr  x9, mxstatus
  li    x10, 1
  slli  x10, x10, 22
  or    x9, x9, x10
  csrw  mxstatus, x9

  # sfence.vma; satp MODE=8 (Sv48-like), PPN=0x40, ASID=1
  sfence.vma x0, x0
  csrr  x9, satp
  li    x10, 0xfffffffffffffff
  and   x9, x9, x10
  li    x10, 8
  slli  x10, x10, 60
  or    x9, x9, x10
  csrw  satp, x9
  csrr  x9, satp
  li    x10, 0xfffffffff0000000
  and   x9, x9, x10
  li    x10, 0x40
  or    x9, x9, x10
  csrw  satp, x9
  csrr  x9, satp
  li    x10, 0xf0000fffffffffff
  and   x9, x9, x10
  li    x10, 1
  slli  x10, x10, 44
  or    x9, x9, x10
  csrw  satp, x9

  # maee = 1 (mxstatus bit 21)
  li    x9, 0x200000
  csrc  mxstatus, x9
  csrr  x9, mxstatus
  li    x10, 1
  slli  x10, x10, 21
  or    x9, x9, x10
  csrw  mxstatus, x9

  # pmp allow all
  li    x1, 0x0f
  csrw  pmpcfg0, x1
  li    x1, 0xc0000000
  csrw  pmpaddr0, x1

  # 1G leaf PTE at page table base = satp.ppn << 12 = 0x40000:
  # VPN 0 -> PPN 0, flags V/R/W/X/A/D/G + THEADFLAG 0xf
  csrr  x9, satp
  li    x10, 0xfffffffffff
  and   x9, x9, x10
  slli  x9, x9, 12
  li    x11, 0x78000000000000cf
  sd    x11, 0(x9)
  fence rw, rw

  # switch to S mode
  li    x29, 2
  csrc  mstatus, x29
  li    x29, 8
  csrc  mstatus, x29
  la    x1, TEST1
  csrw  mepc, x1
  li    x1, 0x800
  csrrs x3, mstatus, x1
  li    x1, 0x1000
  csrrc x3, mstatus, x1
  mret

.global TEST1
TEST1:
  li x5, 0x30000
  li x8, 0x1234
  li x6, 4
tlb_loop:
  sfence.vma x0,x0           # invalidate UTLB -> next access misses
  sd x8, 0(x5)
  ld x9, 0(x5)
  bne x9, x8, TEST_FAIL
  addi x8, x8, 1
  addi x6, x6, -1
  bnez x6, tlb_loop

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
