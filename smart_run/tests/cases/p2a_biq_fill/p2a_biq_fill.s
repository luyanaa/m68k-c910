# Auto-generated Pass 2a branch stress test (pure RV64, default-build PASS).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  la x28, result_buf
  la x10, vals_table
  li x11, 8
  li x12, 0
biq_ld_outer:
  lw x5, 0(x10)
  bnez x5, biq_ld_skip_0
  addi x12, x12, 1
biq_ld_skip_0:
  lw x6, 4(x10)
  bnez x6, biq_ld_skip_1
  addi x12, x12, 1
biq_ld_skip_1:
  lw x7, 8(x10)
  bnez x7, biq_ld_skip_2
  addi x12, x12, 1
biq_ld_skip_2:
  lw x8, 12(x10)
  bnez x8, biq_ld_skip_3
  addi x12, x12, 1
biq_ld_skip_3:
  lw x9, 16(x10)
  bnez x9, biq_ld_skip_4
  addi x12, x12, 1
biq_ld_skip_4:
  lw x13, 20(x10)
  bnez x13, biq_ld_skip_5
  addi x12, x12, 1
biq_ld_skip_5:
  lw x14, 24(x10)
  bnez x14, biq_ld_skip_6
  addi x12, x12, 1
biq_ld_skip_6:
  lw x15, 28(x10)
  bnez x15, biq_ld_skip_7
  addi x12, x12, 1
biq_ld_skip_7:
  lw x16, 32(x10)
  bnez x16, biq_ld_skip_8
  addi x12, x12, 1
biq_ld_skip_8:
  lw x17, 36(x10)
  bnez x17, biq_ld_skip_9
  addi x12, x12, 1
biq_ld_skip_9:
  lw x18, 40(x10)
  bnez x18, biq_ld_skip_10
  addi x12, x12, 1
biq_ld_skip_10:
  lw x19, 44(x10)
  bnez x19, biq_ld_skip_11
  addi x12, x12, 1
biq_ld_skip_11:
  lw x20, 48(x10)
  bnez x20, biq_ld_skip_12
  addi x12, x12, 1
biq_ld_skip_12:
  lw x21, 52(x10)
  bnez x21, biq_ld_skip_13
  addi x12, x12, 1
biq_ld_skip_13:
  lw x22, 56(x10)
  bnez x22, biq_ld_skip_14
  addi x12, x12, 1
biq_ld_skip_14:
  lw x23, 60(x10)
  bnez x23, biq_ld_skip_15
  addi x12, x12, 1
biq_ld_skip_15:
  addi x11, x11, -1
  bnez x11, biq_ld_outer
  sw x12, 0(x28)
  li x8, 0
  li x9, 1
  li x5, 1
  li x6, 2
  li x7, 0
  c.beqz x8, biq_mix_a
  j biq_mix_fail
biq_mix_a:
  c.bnez x9, biq_mix_b
  j biq_mix_fail
biq_mix_b:
  beq x5, x0, biq_mix_fail
  bne x5, x6, biq_mix_c
  j biq_mix_fail
biq_mix_c:
  blt x5, x6, biq_mix_d
  j biq_mix_fail
biq_mix_d:
  bltu x5, x6, biq_mix_e
  j biq_mix_fail
biq_mix_e:
  bge x6, x5, biq_mix_f
  j biq_mix_fail
biq_mix_f:
  bgeu x6, x5, biq_mix_g
  j biq_mix_fail
biq_mix_g:
  c.j biq_mix_h
  j biq_mix_fail
biq_mix_h:
  c.beqz x9, biq_mix_fail
  c.bnez x8, biq_mix_fail
  addi x7, x0, 0x2a
  sw x7, 4(x28)
  j biq_mix_done
biq_mix_fail:
  addi x7, x0, 0x55
  sw x7, 4(x28)
biq_mix_done:
  li x5, 32
  li x7, 0
biq_storm_loop:
  andi x6, x5, 1
  beqz x6, biq_storm_tgt_branch
  addi x7, x7, 1
  j biq_storm_join
biq_storm_tgt_branch:
  bne x0, x0, biq_storm_dead
  addi x7, x7, 2
biq_storm_join:
  addi x5, x5, -1
  bnez x5, biq_storm_loop
  j biq_storm_done
biq_storm_dead:
  addi x7, x0, 0x66
biq_storm_done:
  sw x7, 8(x28)
  li x5, 64
  li x7, 0
biq_long_loop:
  addi x7, x7, 1
  andi x6, x5, 3
  beqz x6, biq_long_skip
  addi x7, x7, 1
biq_long_skip:
  addi x5, x5, -1
  bnez x5, biq_long_loop
  sw x7, 12(x28)
  # ---- compare result_buf vs embedded expected_buf ----
  la x28, result_buf
  la x29, expected_buf
  li x30, 4
cmp_loop:
  lw x5, 0(x28)
  lw x6, 0(x29)
  bne x5, x6, TEST_FAIL
  addi x28, x28, 4
  addi x29, x29, 4
  addi x30, x30, -1
  bne x30, x0, cmp_loop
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
.align 3
result_buf:
  .fill 4, 4, 0
expected_buf:
  .word 0x00000030, 0x0000002a, 0x00000030, 0x00000070
.align 3
vals_table:
  .word 1, 0, 2, 0, 3, 4, 5, 0, 6, 0, 7, 8, 9, 0, 10, 0
