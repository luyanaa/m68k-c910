# Auto-generated Pass 2a branch stress test (pure RV64, default-build PASS).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  la x28, result_buf
  li x8, 0x0
  c.beqz x8, cbz_taken_0
  addi x7, x0, 1
  j cbz_join_0
cbz_taken_0:
  addi x7, x0, 2
cbz_join_0:
  sw x7, 0(x28)
  li x8, 0x0
  c.bnez x8, cbn_taken_1
  addi x7, x0, 1
  j cbn_join_1
cbn_taken_1:
  addi x7, x0, 2
cbn_join_1:
  sw x7, 4(x28)
  li x8, 0x1
  c.beqz x8, cbz_taken_2
  addi x7, x0, 1
  j cbz_join_2
cbz_taken_2:
  addi x7, x0, 2
cbz_join_2:
  sw x7, 8(x28)
  li x8, 0x1
  c.bnez x8, cbn_taken_3
  addi x7, x0, 1
  j cbn_join_3
cbn_taken_3:
  addi x7, x0, 2
cbn_join_3:
  sw x7, 12(x28)
  li x8, 0xffffffffffffffff
  c.beqz x8, cbz_taken_4
  addi x7, x0, 1
  j cbz_join_4
cbz_taken_4:
  addi x7, x0, 2
cbz_join_4:
  sw x7, 16(x28)
  li x8, 0xffffffffffffffff
  c.bnez x8, cbn_taken_5
  addi x7, x0, 1
  j cbn_join_5
cbn_taken_5:
  addi x7, x0, 2
cbn_join_5:
  sw x7, 20(x28)
  li x8, 0x7fffffff
  c.beqz x8, cbz_taken_6
  addi x7, x0, 1
  j cbz_join_6
cbz_taken_6:
  addi x7, x0, 2
cbz_join_6:
  sw x7, 24(x28)
  li x8, 0x7fffffff
  c.bnez x8, cbn_taken_7
  addi x7, x0, 1
  j cbn_join_7
cbn_taken_7:
  addi x7, x0, 2
cbn_join_7:
  sw x7, 28(x28)
  li x8, 0x80000000
  c.beqz x8, cbz_taken_8
  addi x7, x0, 1
  j cbz_join_8
cbz_taken_8:
  addi x7, x0, 2
cbz_join_8:
  sw x7, 32(x28)
  li x8, 0x80000000
  c.bnez x8, cbn_taken_9
  addi x7, x0, 1
  j cbn_join_9
cbn_taken_9:
  addi x7, x0, 2
cbn_join_9:
  sw x7, 36(x28)
  li x8, 0
  .half 0xcc7d   # c.beqz x8, +254
  addi x7, x0, 1
  j cb_max_f_join_beqz
  .rept 61
  nop
  .endr
cb_max_f_beqz:
  addi x7, x0, 2
cb_max_f_join_beqz:
  sw x7, 40(x28)
  li x8, 1
  .half 0xec7d   # c.bnez x8, +254
  addi x7, x0, 1
  j cb_max_f_join_bnez
  .rept 61
  nop
  .endr
cb_max_f_bnez:
  addi x7, x0, 2
cb_max_f_join_bnez:
  sw x7, 44(x28)
cb_max_b_beqz:
  addi x7, x0, 2
  j cb_max_b_join_beqz
  .rept 61
  nop
  .endr
  li x8, 0
  .half 0xd001   # c.beqz x8, -256
  addi x7, x0, 1
cb_max_b_join_beqz:
  sw x7, 48(x28)
cb_max_b_bnez:
  addi x7, x0, 2
  j cb_max_b_join_bnez
  .rept 61
  nop
  .endr
  li x8, 1
  .half 0xf001   # c.bnez x8, -256
  addi x7, x0, 1
cb_max_b_join_bnez:
  sw x7, 52(x28)
  c.j cj_fwd_small
  addi x7, x0, 1
  j cj_fwd_small_join
cj_fwd_small:
  addi x7, x0, 2
cj_fwd_small_join:
  sw x7, 56(x28)
  j cj_bwd_small_start
cj_bwd_small:
  addi x7, x0, 2
  j cj_bwd_small_join
cj_bwd_small_start:
  c.j cj_bwd_small
  addi x7, x0, 1
cj_bwd_small_join:
  sw x7, 60(x28)
  c.j cj_max_fwd
  addi x7, x0, 1
  j cj_max_fwd_join
  .rept 509
  nop
  .endr
cj_max_fwd:
  addi x7, x0, 2
cj_max_fwd_join:
  sw x7, 64(x28)
cj_max_bwd:
  addi x7, x0, 2
  j cj_max_bwd_join
  .rept 510
  nop
  .endr
  c.j cj_max_bwd
  addi x7, x0, 1
cj_max_bwd_join:
  sw x7, 68(x28)
  la x1, cjr_tgt_0
  c.jr x1
  addi x7, x0, 1
  j cjr_join_0
cjr_tgt_0:
  addi x7, x0, 2
cjr_join_0:
  sw x7, 72(x28)
  la x2, cjr_tgt_1
  c.jr x2
  addi x7, x0, 1
  j cjr_join_1
cjr_tgt_1:
  addi x7, x0, 2
cjr_join_1:
  sw x7, 76(x28)
  la x5, cjr_tgt_2
  c.jr x5
  addi x7, x0, 1
  j cjr_join_2
cjr_tgt_2:
  addi x7, x0, 2
cjr_join_2:
  sw x7, 80(x28)
  la x1, cjalr_tgt_0
  c.jalr x1
cjalr_ret_0:
  addi x7, x0, 1
  j cjalr_join_0
cjalr_tgt_0:
  addi x7, x0, 2
  la x6, cjalr_ret_0
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 88(x28)
cjalr_join_0:
  sw x7, 84(x28)
  la x2, cjalr_tgt_1
  c.jalr x2
cjalr_ret_1:
  addi x7, x0, 1
  j cjalr_join_1
cjalr_tgt_1:
  addi x7, x0, 2
  la x6, cjalr_ret_1
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 96(x28)
cjalr_join_1:
  sw x7, 92(x28)
  la x5, cjalr_tgt_2
  c.jalr x5
cjalr_ret_2:
  addi x7, x0, 1
  j cjalr_join_2
cjalr_tgt_2:
  addi x7, x0, 2
  la x6, cjalr_ret_2
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 104(x28)
cjalr_join_2:
  sw x7, 100(x28)
  li x5, 0
  c.addi x5, 1
  nop
  c.addi x5, 2
  addi x5, x5, 4
  sw x5, 108(x28)
  # ---- compare result_buf vs embedded expected_buf ----
  la x28, result_buf
  la x29, expected_buf
  li x30, 28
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
  .fill 28, 4, 0
expected_buf:
  .word 0x00000002, 0x00000001, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002
  .word 0x00000001, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002
  .word 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000001, 0x00000002
  .word 0x00000001, 0x00000002, 0x00000001, 0x00000007
