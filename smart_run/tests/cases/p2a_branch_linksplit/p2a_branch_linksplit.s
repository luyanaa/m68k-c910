# Auto-generated Pass 2a branch stress test (pure RV64, default-build PASS).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  csrr x29, mscratch
  addi x29, x29, 1
  csrw mscratch, x29
  li x30, 1
  beq x29, x30, pass_first
  li x30, 2
  beq x29, x30, pass_restart_x5
  li x30, 3
  beq x29, x30, pass_restart_x1
  # pass 4: rs1=x0 with nonzero imm -> crt0 __exit (PASS path)
  jalr x1, 0x110(x0)
  j TEST_FAIL
pass_restart_x5:
  jalr x5, 0(x0)   # rs1=x0, rd=x5, imm=0 (link-piece split) -> restart
  j TEST_FAIL
pass_restart_x1:
  jalr x1, 0(x0)   # rs1=x0, rd=x1, imm=0 (link-piece split) -> restart
  j TEST_FAIL
pass_first:
  la x28, result_buf
  li x1, 0x123
  jal x0, jal_tgt_0
jal_ret_0:
  addi x7, x0, 1
  j jal_join_0
jal_tgt_0:
  addi x7, x0, 2
  li x9, 0x123
  xor x8, x1, x9
  sltiu x8, x8, 1
  sw x8, 4(x28)
jal_join_0:
  sw x7, 0(x28)
  jal x1, jal_tgt_1
jal_ret_1:
  addi x7, x0, 1
  j jal_join_1
jal_tgt_1:
  addi x7, x0, 2
  la x6, jal_ret_1
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 12(x28)
jal_join_1:
  sw x7, 8(x28)
  jal x5, jal_tgt_2
jal_ret_2:
  addi x7, x0, 1
  j jal_join_2
jal_tgt_2:
  addi x7, x0, 2
  la x6, jal_ret_2
  xor x8, x5, x6
  sltiu x8, x8, 1
  sw x8, 20(x28)
jal_join_2:
  sw x7, 16(x28)
  j jal_b_start_3
jal_tgt_3:
  addi x7, x0, 2
  la x6, jal_ret_3
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 28(x28)
  j jal_join_3
jal_b_start_3:
  jal x1, jal_tgt_3
jal_ret_3:
  addi x7, x0, 1
jal_join_3:
  sw x7, 24(x28)
  j jal_b_start_4
jal_tgt_4:
  addi x7, x0, 2
  la x6, jal_ret_4
  xor x8, x5, x6
  sltiu x8, x8, 1
  sw x8, 36(x28)
  j jal_join_4
jal_b_start_4:
  jal x5, jal_tgt_4
jal_ret_4:
  addi x7, x0, 1
jal_join_4:
  sw x7, 32(x28)
  jal x1, jal_tgt_5
jal_ret_5:
  addi x7, x0, 1
  j jal_join_5
  .rept 509
  nop
  .endr
jal_tgt_5:
  addi x7, x0, 2
  la x6, jal_ret_5
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 44(x28)
jal_join_5:
  sw x7, 40(x28)
  j jal_b_start_6
jal_tgt_6:
  addi x7, x0, 2
  la x6, jal_ret_6
  xor x8, x5, x6
  sltiu x8, x8, 1
  sw x8, 52(x28)
  j jal_join_6
jal_b_start_6:
  .rept 509
  nop
  .endr
  jal x5, jal_tgt_6
jal_ret_6:
  addi x7, x0, 1
jal_join_6:
  sw x7, 48(x28)
  jal x1, jal_tgt_7
jal_ret_7:
  addi x7, x0, 1
  j jal_join_7
  .rept 1021
  nop
  .endr
jal_tgt_7:
  addi x7, x0, 2
  la x6, jal_ret_7
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 60(x28)
jal_join_7:
  sw x7, 56(x28)
  j jal_b_start_8
jal_tgt_8:
  addi x7, x0, 2
  la x6, jal_ret_8
  xor x8, x5, x6
  sltiu x8, x8, 1
  sw x8, 68(x28)
  j jal_join_8
jal_b_start_8:
  .rept 1021
  nop
  .endr
  jal x5, jal_tgt_8
jal_ret_8:
  addi x7, x0, 1
jal_join_8:
  sw x7, 64(x28)
  la x1, jalr_tgt_9
  li x6, -1
  add x1, x1, x6
  jalr x0, 1(x1)
jalr_ret_9:
  addi x7, x0, 1
  j jalr_join_9
jalr_tgt_9:
  addi x7, x0, 2
  addi x8, x0, 1
  sw x8, 76(x28)
jalr_join_9:
  sw x7, 72(x28)
  la x2, jalr_tgt_10
  li x6, -2047
  add x2, x2, x6
  li x1, 0x123
  jalr x0, 2047(x2)
jalr_ret_10:
  addi x7, x0, 1
  j jalr_join_10
jalr_tgt_10:
  addi x7, x0, 2
  li x9, 0x123
  xor x8, x1, x9
  sltiu x8, x8, 1
  sw x8, 84(x28)
jalr_join_10:
  sw x7, 80(x28)
  la x5, jalr_tgt_11
  li x6, 1
  add x5, x5, x6
  li x1, 0x123
  jalr x0, -1(x5)
jalr_ret_11:
  addi x7, x0, 1
  j jalr_join_11
jalr_tgt_11:
  addi x7, x0, 2
  li x9, 0x123
  xor x8, x1, x9
  sltiu x8, x8, 1
  sw x8, 92(x28)
jalr_join_11:
  sw x7, 88(x28)
  la x1, jalr_tgt_12
  li x6, -3
  add x1, x1, x6
  jalr x1, 3(x1)
jalr_ret_12:
  addi x7, x0, 1
  j jalr_join_12
jalr_tgt_12:
  addi x7, x0, 2
  la x6, jalr_ret_12
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 100(x28)
jalr_join_12:
  sw x7, 96(x28)
  la x2, jalr_tgt_13
  li x6, 2048
  add x2, x2, x6
  jalr x1, -2048(x2)
jalr_ret_13:
  addi x7, x0, 1
  j jalr_join_13
jalr_tgt_13:
  addi x7, x0, 2
  la x6, jalr_ret_13
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 108(x28)
jalr_join_13:
  sw x7, 104(x28)
  la x5, jalr_tgt_14
  li x6, -2047
  add x5, x5, x6
  jalr x1, 2047(x5)
jalr_ret_14:
  addi x7, x0, 1
  j jalr_join_14
jalr_tgt_14:
  addi x7, x0, 2
  la x6, jalr_ret_14
  xor x8, x1, x6
  sltiu x8, x8, 1
  sw x8, 116(x28)
jalr_join_14:
  sw x7, 112(x28)
  la x1, jalr_tgt_15
  li x6, 2047
  add x1, x1, x6
  jalr x5, -2047(x1)
jalr_ret_15:
  addi x7, x0, 1
  j jalr_join_15
jalr_tgt_15:
  addi x7, x0, 2
  la x6, jalr_ret_15
  xor x8, x5, x6
  sltiu x8, x8, 1
  sw x8, 124(x28)
jalr_join_15:
  sw x7, 120(x28)
  la x2, jalr_tgt_16
  li x6, -1
  add x2, x2, x6
  jalr x5, 1(x2)
jalr_ret_16:
  addi x7, x0, 1
  j jalr_join_16
jalr_tgt_16:
  addi x7, x0, 2
  la x6, jalr_ret_16
  xor x8, x5, x6
  sltiu x8, x8, 1
  sw x8, 132(x28)
jalr_join_16:
  sw x7, 128(x28)
  la x5, jalr_tgt_17
  li x6, 1
  add x5, x5, x6
  jalr x5, -1(x5)
jalr_ret_17:
  addi x7, x0, 1
  j jalr_join_17
jalr_tgt_17:
  addi x7, x0, 2
  la x6, jalr_ret_17
  xor x8, x5, x6
  sltiu x8, x8, 1
  sw x8, 140(x28)
jalr_join_17:
  sw x7, 136(x28)
  # ---- compare result_buf vs embedded expected_buf ----
  la x28, result_buf
  la x29, expected_buf
  li x30, 36
cmp_loop:
  lw x5, 0(x28)
  lw x6, 0(x29)
  bne x5, x6, TEST_FAIL
  addi x28, x28, 4
  addi x29, x29, 4
  addi x30, x30, -1
  bne x30, x0, cmp_loop
  # pass 1 done: rs1=x0, rd=x0, imm=0 -> restart __start for pass 2
  jalr x0, 0(x0)
  j TEST_FAIL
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
  .fill 36, 4, 0
expected_buf:
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000001
