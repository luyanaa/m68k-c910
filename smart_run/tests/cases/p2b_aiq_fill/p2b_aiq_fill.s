# Pass 2b AIQ fill/drain pressure test.
# Dependency-free ALU chains (dual-create fill) alternating with serial dependency chains and branch-flushed ALU blocks.
# Self-checking RV64 user-mode test: every computation is compared with its
# expected value and branches to TEST_FAIL on mismatch.  TEST_EXIT jumps to
# __exit which writes the PASS magic.  No CSR writes, no traps, no exceptions.
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  # ---- independent ALU chains: maximize dual-create occupancy ----
  li x8, 0x0000000000000000
  li x9, 0x0000000000000000
  li x10, 0x0000000000000000
  li x11, 0x0000000000000000
  li x12, 0x0000000000000000
  li x13, 0x0000000000000000
  li x14, 0x0000000000000000
  li x15, 0x0000000000000000
  li x16, 0x0000000000000000
  li x17, 0x0000000000000000
  li x18, 0x0000000000000000
  li x19, 0x0000000000000000
  li x20, 0x0000000000000000
  li x21, 0x0000000000000000
  li x22, 0x0000000000000000
  li x23, 0x0000000000000000
  li x5, 0x0000000000000020
aiq_ind_loop:
  addi x8, x8, 1
  addi x9, x9, 1
  addi x10, x10, 1
  addi x11, x11, 1
  addi x12, x12, 1
  addi x13, x13, 1
  addi x14, x14, 1
  addi x15, x15, 1
  addi x16, x16, 1
  addi x17, x17, 1
  addi x18, x18, 1
  addi x19, x19, 1
  addi x20, x20, 1
  addi x21, x21, 1
  addi x22, x22, 1
  addi x23, x23, 1
  addi x5, x5, -1
  bnez x5, aiq_ind_loop
  li x3, 0x0000000000000020
  bne x8, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x9, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x10, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x11, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x12, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x13, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x14, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x15, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x16, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x17, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x18, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x19, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x20, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x21, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x22, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x23, x3, TEST_FAIL
  # ---- dependency chain: forces serialization ----
  li x8, 0x0000000000000001
  li x9, 0x0000000000000001
  li x5, 0x0000000000000040
aiq_dep_loop:
  add x8, x8, x9
  add x8, x8, x9
  add x8, x8, x9
  add x8, x8, x9
  add x8, x8, x9
  add x8, x8, x9
  add x8, x8, x9
  add x8, x8, x9
  addi x5, x5, -1
  bnez x5, aiq_dep_loop
  li x3, 0x0000000000000201
  bne x8, x3, TEST_FAIL
  # ---- mixed independent burst + serial dependency ----
  li x8, 0x0000000000000000
  li x9, 0x0000000000000000
  li x10, 0x0000000000000000
  li x11, 0x0000000000000000
  li x12, 0x0000000000000000
  li x13, 0x0000000000000000
  li x14, 0x0000000000000000
  li x15, 0x0000000000000000
  li x16, 0x0000000000000000
  li x17, 0x0000000000000001
  li x5, 0x0000000000000010
aiq_mix_loop:
  addi x8, x8, 1
  addi x9, x9, 1
  addi x10, x10, 1
  addi x11, x11, 1
  addi x12, x12, 1
  addi x13, x13, 1
  addi x14, x14, 1
  addi x15, x15, 1
  add x16, x16, x17
  add x16, x16, x17
  add x16, x16, x17
  add x16, x16, x17
  addi x5, x5, -1
  bnez x5, aiq_mix_loop
  li x3, 0x0000000000000010
  bne x8, x3, TEST_FAIL
  li x3, 0x0000000000000010
  bne x9, x3, TEST_FAIL
  li x3, 0x0000000000000010
  bne x10, x3, TEST_FAIL
  li x3, 0x0000000000000010
  bne x11, x3, TEST_FAIL
  li x3, 0x0000000000000010
  bne x12, x3, TEST_FAIL
  li x3, 0x0000000000000010
  bne x13, x3, TEST_FAIL
  li x3, 0x0000000000000010
  bne x14, x3, TEST_FAIL
  li x3, 0x0000000000000010
  bne x15, x3, TEST_FAIL
  li x3, 0x0000000000000040
  bne x16, x3, TEST_FAIL
  # ---- branch-flushed ALU blocks (taken branches) ----
  # flush region 0: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110000
  bne x5, x6, aiq_flush_taken_0
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_0:
  li x3, 0x0000000011110000
  bne x7, x3, TEST_FAIL
  # flush region 1: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110100
  bne x5, x6, aiq_flush_taken_1
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_1:
  li x3, 0x0000000011110100
  bne x7, x3, TEST_FAIL
  # flush region 2: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110200
  bne x5, x6, aiq_flush_taken_2
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_2:
  li x3, 0x0000000011110200
  bne x7, x3, TEST_FAIL
  # flush region 3: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110300
  bne x5, x6, aiq_flush_taken_3
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_3:
  li x3, 0x0000000011110300
  bne x7, x3, TEST_FAIL
  # flush region 4: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110400
  bne x5, x6, aiq_flush_taken_4
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_4:
  li x3, 0x0000000011110400
  bne x7, x3, TEST_FAIL
  # flush region 5: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110500
  bne x5, x6, aiq_flush_taken_5
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_5:
  li x3, 0x0000000011110500
  bne x7, x3, TEST_FAIL
  # flush region 6: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110600
  bne x5, x6, aiq_flush_taken_6
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_6:
  li x3, 0x0000000011110600
  bne x7, x3, TEST_FAIL
  # flush region 7: branch taken, skips 16 ALU ops
  li x5, 0x0000000000000001
  li x6, 0x0000000000000002
  li x7, 0x0000000011110700
  bne x5, x6, aiq_flush_taken_7
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  addi x12, x12, 5
  addi x13, x13, 6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x16, x16, 9
  addi x17, x17, 10
  addi x18, x18, 11
  addi x19, x19, 12
  addi x20, x20, 13
  addi x21, x21, 14
  addi x22, x22, 15
  addi x23, x23, 16
  addi x7, x7, 1
aiq_flush_taken_7:
  li x3, 0x0000000011110700
  bne x7, x3, TEST_FAIL
  # ---- branch-flushed ALU blocks (not-taken branches) ----
  # execute region 0: branch not taken, block executes
  li x5, 0x0000000000000003
  li x6, 0x0000000000000003
  li x7, 0x0000000000000000
  bne x5, x6, aiq_exec_skip_0
  addi x8, x8, 1
  addi x7, x7, 1
  addi x9, x9, 2
  addi x7, x7, 1
  addi x10, x10, 3
  addi x7, x7, 1
  addi x11, x11, 4
  addi x7, x7, 1
  addi x12, x12, 5
  addi x7, x7, 1
  addi x13, x13, 6
  addi x7, x7, 1
  addi x14, x14, 7
  addi x7, x7, 1
  addi x15, x15, 8
  addi x7, x7, 1
aiq_exec_skip_0:
  li x3, 0x0000000000000008
  bne x7, x3, TEST_FAIL
  # execute region 1: branch not taken, block executes
  li x5, 0x0000000000000003
  li x6, 0x0000000000000003
  li x7, 0x0000000000000000
  bne x5, x6, aiq_exec_skip_1
  addi x8, x8, 1
  addi x7, x7, 1
  addi x9, x9, 2
  addi x7, x7, 1
  addi x10, x10, 3
  addi x7, x7, 1
  addi x11, x11, 4
  addi x7, x7, 1
  addi x12, x12, 5
  addi x7, x7, 1
  addi x13, x13, 6
  addi x7, x7, 1
  addi x14, x14, 7
  addi x7, x7, 1
  addi x15, x15, 8
  addi x7, x7, 1
aiq_exec_skip_1:
  li x3, 0x0000000000000008
  bne x7, x3, TEST_FAIL
  # execute region 2: branch not taken, block executes
  li x5, 0x0000000000000003
  li x6, 0x0000000000000003
  li x7, 0x0000000000000000
  bne x5, x6, aiq_exec_skip_2
  addi x8, x8, 1
  addi x7, x7, 1
  addi x9, x9, 2
  addi x7, x7, 1
  addi x10, x10, 3
  addi x7, x7, 1
  addi x11, x11, 4
  addi x7, x7, 1
  addi x12, x12, 5
  addi x7, x7, 1
  addi x13, x13, 6
  addi x7, x7, 1
  addi x14, x14, 7
  addi x7, x7, 1
  addi x15, x15, 8
  addi x7, x7, 1
aiq_exec_skip_2:
  li x3, 0x0000000000000008
  bne x7, x3, TEST_FAIL
  # execute region 3: branch not taken, block executes
  li x5, 0x0000000000000003
  li x6, 0x0000000000000003
  li x7, 0x0000000000000000
  bne x5, x6, aiq_exec_skip_3
  addi x8, x8, 1
  addi x7, x7, 1
  addi x9, x9, 2
  addi x7, x7, 1
  addi x10, x10, 3
  addi x7, x7, 1
  addi x11, x11, 4
  addi x7, x7, 1
  addi x12, x12, 5
  addi x7, x7, 1
  addi x13, x13, 6
  addi x7, x7, 1
  addi x14, x14, 7
  addi x7, x7, 1
  addi x15, x15, 8
  addi x7, x7, 1
aiq_exec_skip_3:
  li x3, 0x0000000000000008
  bne x7, x3, TEST_FAIL
  # execute region 4: branch not taken, block executes
  li x5, 0x0000000000000003
  li x6, 0x0000000000000003
  li x7, 0x0000000000000000
  bne x5, x6, aiq_exec_skip_4
  addi x8, x8, 1
  addi x7, x7, 1
  addi x9, x9, 2
  addi x7, x7, 1
  addi x10, x10, 3
  addi x7, x7, 1
  addi x11, x11, 4
  addi x7, x7, 1
  addi x12, x12, 5
  addi x7, x7, 1
  addi x13, x13, 6
  addi x7, x7, 1
  addi x14, x14, 7
  addi x7, x7, 1
  addi x15, x15, 8
  addi x7, x7, 1
aiq_exec_skip_4:
  li x3, 0x0000000000000008
  bne x7, x3, TEST_FAIL
  # execute region 5: branch not taken, block executes
  li x5, 0x0000000000000003
  li x6, 0x0000000000000003
  li x7, 0x0000000000000000
  bne x5, x6, aiq_exec_skip_5
  addi x8, x8, 1
  addi x7, x7, 1
  addi x9, x9, 2
  addi x7, x7, 1
  addi x10, x10, 3
  addi x7, x7, 1
  addi x11, x11, 4
  addi x7, x7, 1
  addi x12, x12, 5
  addi x7, x7, 1
  addi x13, x13, 6
  addi x7, x7, 1
  addi x14, x14, 7
  addi x7, x7, 1
  addi x15, x15, 8
  addi x7, x7, 1
aiq_exec_skip_5:
  li x3, 0x0000000000000008
  bne x7, x3, TEST_FAIL
  # ---- looped alternating branch skip over ALU work ----
  li x5, 0x0000000000000040
  li x7, 0x0000000000000000
  li x8, 0x0000000000000000
aiq_alt_loop:
  andi x9, x8, 1
  bnez x9, aiq_alt_odd
  addi x10, x10, 1
  addi x11, x11, 1
  addi x12, x12, 1
  addi x13, x13, 1
  addi x14, x14, 1
  addi x15, x15, 1
  addi x16, x16, 1
  addi x17, x17, 1
  addi x7, x7, 1
  j aiq_alt_join
aiq_alt_odd:
  addi x7, x7, 2
aiq_alt_join:
  addi x8, x8, 1
  blt x8, x5, aiq_alt_loop
  li x3, 0x0000000000000060
  bne x7, x3, TEST_FAIL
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

