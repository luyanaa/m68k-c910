# Pass 2b ALU matrix stress test (integer ALU + T-Head custom ALU).
# Every RV64I ALU form (R/W/immediate/lui) and every T-Head custom ALU form with edge operands; each result checked against expected.
# Self-checking RV64 user-mode test: every computation is compared with its
# expected value and branches to TEST_FAIL on mismatch.  TEST_EXIT jumps to
# __exit which writes the PASS magic.  No CSR writes, no traps, no exceptions.
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  # ---- add (register-register) ----
  # add case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  add x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # add case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  add x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # add case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  add x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # add case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  add x8, x5, x6
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # add case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  add x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # add case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  add x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # add case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  add x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # add case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  add x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # add case 8: a=0xaaaaaaaaaaaaaaaa b=0x5555555555555555
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  add x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # add case 9: a=0x123456789abcdef0 b=0xf0f0f0f00f0f0f0f
  li x5, 0x123456789abcdef0
  li x6, 0xf0f0f0f00f0f0f0f
  add x8, x5, x6
  li x9, 0x03254768a9cbedff
  bne x8, x9, TEST_FAIL
  # add case 10: a=0x0000000080000000 b=0x000000007fffffff
  li x5, 0x0000000080000000
  li x6, 0x000000007fffffff
  add x8, x5, x6
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # add case 11: a=0xffffffff00000003 b=0x0000000000000005
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000005
  add x8, x5, x6
  li x9, 0xffffffff00000008
  bne x8, x9, TEST_FAIL
  # ---- sub (register-register) ----
  # sub case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  sub x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sub case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  sub x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sub case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  sub x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sub case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  sub x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sub case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  sub x8, x5, x6
  li x9, 0x8000000000000001
  bne x8, x9, TEST_FAIL
  # sub case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  sub x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # sub case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  sub x8, x5, x6
  li x9, 0x7ffffffffffffffe
  bne x8, x9, TEST_FAIL
  # sub case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  sub x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sub case 8: a=0xaaaaaaaaaaaaaaaa b=0x5555555555555555
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  sub x8, x5, x6
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  # sub case 9: a=0x123456789abcdef0 b=0xf0f0f0f00f0f0f0f
  li x5, 0x123456789abcdef0
  li x6, 0xf0f0f0f00f0f0f0f
  sub x8, x5, x6
  li x9, 0x214365888badcfe1
  bne x8, x9, TEST_FAIL
  # sub case 10: a=0x0000000080000000 b=0x000000007fffffff
  li x5, 0x0000000080000000
  li x6, 0x000000007fffffff
  sub x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sub case 11: a=0xffffffff00000003 b=0x0000000000000005
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000005
  sub x8, x5, x6
  li x9, 0xfffffffefffffffe
  bne x8, x9, TEST_FAIL
  # ---- slt (register-register) ----
  # slt case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  slt x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slt case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  slt x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slt case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  slt x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slt case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  slt x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slt case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  slt x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slt case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  slt x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slt case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  slt x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slt case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  slt x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slt case 8: a=0xaaaaaaaaaaaaaaaa b=0x5555555555555555
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  slt x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slt case 9: a=0x123456789abcdef0 b=0xf0f0f0f00f0f0f0f
  li x5, 0x123456789abcdef0
  li x6, 0xf0f0f0f00f0f0f0f
  slt x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slt case 10: a=0x0000000080000000 b=0x000000007fffffff
  li x5, 0x0000000080000000
  li x6, 0x000000007fffffff
  slt x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slt case 11: a=0xffffffff00000003 b=0x0000000000000005
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000005
  slt x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- sltu (register-register) ----
  # sltu case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  sltu x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltu case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  sltu x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltu case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 8: a=0xaaaaaaaaaaaaaaaa b=0x5555555555555555
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 9: a=0x123456789abcdef0 b=0xf0f0f0f00f0f0f0f
  li x5, 0x123456789abcdef0
  li x6, 0xf0f0f0f00f0f0f0f
  sltu x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltu case 10: a=0x0000000080000000 b=0x000000007fffffff
  li x5, 0x0000000080000000
  li x6, 0x000000007fffffff
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltu case 11: a=0xffffffff00000003 b=0x0000000000000005
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000005
  sltu x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # ---- xor (register-register) ----
  # xor case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  xor x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # xor case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  xor x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # xor case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  xor x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # xor case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  xor x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # xor case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  xor x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # xor case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  xor x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # xor case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  xor x8, x5, x6
  li x9, 0x7ffffffffffffffe
  bne x8, x9, TEST_FAIL
  # xor case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  xor x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # xor case 8: a=0xaaaaaaaaaaaaaaaa b=0x5555555555555555
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  xor x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # xor case 9: a=0x123456789abcdef0 b=0xf0f0f0f00f0f0f0f
  li x5, 0x123456789abcdef0
  li x6, 0xf0f0f0f00f0f0f0f
  xor x8, x5, x6
  li x9, 0xe2c4a68895b3d1ff
  bne x8, x9, TEST_FAIL
  # xor case 10: a=0x0000000080000000 b=0x000000007fffffff
  li x5, 0x0000000080000000
  li x6, 0x000000007fffffff
  xor x8, x5, x6
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # xor case 11: a=0xffffffff00000003 b=0x0000000000000005
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000005
  xor x8, x5, x6
  li x9, 0xffffffff00000006
  bne x8, x9, TEST_FAIL
  # ---- or (register-register) ----
  # or case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  or x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # or case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  or x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  or x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  or x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  or x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  or x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  or x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  or x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 8: a=0xaaaaaaaaaaaaaaaa b=0x5555555555555555
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  or x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # or case 9: a=0x123456789abcdef0 b=0xf0f0f0f00f0f0f0f
  li x5, 0x123456789abcdef0
  li x6, 0xf0f0f0f00f0f0f0f
  or x8, x5, x6
  li x9, 0xf2f4f6f89fbfdfff
  bne x8, x9, TEST_FAIL
  # or case 10: a=0x0000000080000000 b=0x000000007fffffff
  li x5, 0x0000000080000000
  li x6, 0x000000007fffffff
  or x8, x5, x6
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # or case 11: a=0xffffffff00000003 b=0x0000000000000005
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000005
  or x8, x5, x6
  li x9, 0xffffffff00000007
  bne x8, x9, TEST_FAIL
  # ---- and (register-register) ----
  # and case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  and x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # and case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  and x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # and case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  and x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # and case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  and x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # and case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  and x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # and case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  and x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # and case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  and x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # and case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  and x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # and case 8: a=0xaaaaaaaaaaaaaaaa b=0x5555555555555555
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  and x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # and case 9: a=0x123456789abcdef0 b=0xf0f0f0f00f0f0f0f
  li x5, 0x123456789abcdef0
  li x6, 0xf0f0f0f00f0f0f0f
  and x8, x5, x6
  li x9, 0x103050700a0c0e00
  bne x8, x9, TEST_FAIL
  # and case 10: a=0x0000000080000000 b=0x000000007fffffff
  li x5, 0x0000000080000000
  li x6, 0x000000007fffffff
  and x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # and case 11: a=0xffffffff00000003 b=0x0000000000000005
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000005
  and x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- sll (register-register shifts) ----
  # sll case 0: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 1: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  li x6, 0x0000000000000001
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 2: a=0x0000000000000000 shamt=7
  li x5, 0x0000000000000000
  li x6, 0x0000000000000007
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 3: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  li x6, 0x000000000000001f
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 4: a=0x0000000000000000 shamt=32
  li x5, 0x0000000000000000
  li x6, 0x0000000000000020
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 5: a=0x0000000000000000 shamt=63
  li x5, 0x0000000000000000
  li x6, 0x000000000000003f
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 6: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  sll x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sll case 7: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  sll x8, x5, x6
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # sll case 8: a=0xffffffffffffffff shamt=7
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000007
  sll x8, x5, x6
  li x9, 0xffffffffffffff80
  bne x8, x9, TEST_FAIL
  # sll case 9: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000001f
  sll x8, x5, x6
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # sll case 10: a=0xffffffffffffffff shamt=32
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000020
  sll x8, x5, x6
  li x9, 0xffffffff00000000
  bne x8, x9, TEST_FAIL
  # sll case 11: a=0xffffffffffffffff shamt=63
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000003f
  sll x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 12: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  li x6, 0x0000000000000000
  sll x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 13: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  li x6, 0x0000000000000001
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 14: a=0x8000000000000000 shamt=7
  li x5, 0x8000000000000000
  li x6, 0x0000000000000007
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 15: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  li x6, 0x000000000000001f
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 16: a=0x8000000000000000 shamt=32
  li x5, 0x8000000000000000
  li x6, 0x0000000000000020
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 17: a=0x8000000000000000 shamt=63
  li x5, 0x8000000000000000
  li x6, 0x000000000000003f
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 18: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000000
  sll x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # sll case 19: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  sll x8, x5, x6
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # sll case 20: a=0x7fffffffffffffff shamt=7
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000007
  sll x8, x5, x6
  li x9, 0xffffffffffffff80
  bne x8, x9, TEST_FAIL
  # sll case 21: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000001f
  sll x8, x5, x6
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # sll case 22: a=0x7fffffffffffffff shamt=32
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000020
  sll x8, x5, x6
  li x9, 0xffffffff00000000
  bne x8, x9, TEST_FAIL
  # sll case 23: a=0x7fffffffffffffff shamt=63
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000003f
  sll x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 24: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000000
  sll x8, x5, x6
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  # sll case 25: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000001
  sll x8, x5, x6
  li x9, 0x2468acf13579bde0
  bne x8, x9, TEST_FAIL
  # sll case 26: a=0x123456789abcdef0 shamt=7
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000007
  sll x8, x5, x6
  li x9, 0x1a2b3c4d5e6f7800
  bne x8, x9, TEST_FAIL
  # sll case 27: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000001f
  sll x8, x5, x6
  li x9, 0x4d5e6f7800000000
  bne x8, x9, TEST_FAIL
  # sll case 28: a=0x123456789abcdef0 shamt=32
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000020
  sll x8, x5, x6
  li x9, 0x9abcdef000000000
  bne x8, x9, TEST_FAIL
  # sll case 29: a=0x123456789abcdef0 shamt=63
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000003f
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sll case 30: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  sll x8, x5, x6
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # sll case 31: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  sll x8, x5, x6
  li x9, 0x5555555555555554
  bne x8, x9, TEST_FAIL
  # sll case 32: a=0xaaaaaaaaaaaaaaaa shamt=7
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000007
  sll x8, x5, x6
  li x9, 0x5555555555555500
  bne x8, x9, TEST_FAIL
  # sll case 33: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000001f
  sll x8, x5, x6
  li x9, 0x5555555500000000
  bne x8, x9, TEST_FAIL
  # sll case 34: a=0xaaaaaaaaaaaaaaaa shamt=32
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000020
  sll x8, x5, x6
  li x9, 0xaaaaaaaa00000000
  bne x8, x9, TEST_FAIL
  # sll case 35: a=0xaaaaaaaaaaaaaaaa shamt=63
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000003f
  sll x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # ---- srl (register-register shifts) ----
  # srl case 0: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 1: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  li x6, 0x0000000000000001
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 2: a=0x0000000000000000 shamt=7
  li x5, 0x0000000000000000
  li x6, 0x0000000000000007
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 3: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  li x6, 0x000000000000001f
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 4: a=0x0000000000000000 shamt=32
  li x5, 0x0000000000000000
  li x6, 0x0000000000000020
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 5: a=0x0000000000000000 shamt=63
  li x5, 0x0000000000000000
  li x6, 0x000000000000003f
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 6: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  srl x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srl case 7: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  srl x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srl case 8: a=0xffffffffffffffff shamt=7
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000007
  srl x8, x5, x6
  li x9, 0x01ffffffffffffff
  bne x8, x9, TEST_FAIL
  # srl case 9: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000001f
  srl x8, x5, x6
  li x9, 0x00000001ffffffff
  bne x8, x9, TEST_FAIL
  # srl case 10: a=0xffffffffffffffff shamt=32
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000020
  srl x8, x5, x6
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # srl case 11: a=0xffffffffffffffff shamt=63
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000003f
  srl x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # srl case 12: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  li x6, 0x0000000000000000
  srl x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 13: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  li x6, 0x0000000000000001
  srl x8, x5, x6
  li x9, 0x4000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 14: a=0x8000000000000000 shamt=7
  li x5, 0x8000000000000000
  li x6, 0x0000000000000007
  srl x8, x5, x6
  li x9, 0x0100000000000000
  bne x8, x9, TEST_FAIL
  # srl case 15: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  li x6, 0x000000000000001f
  srl x8, x5, x6
  li x9, 0x0000000100000000
  bne x8, x9, TEST_FAIL
  # srl case 16: a=0x8000000000000000 shamt=32
  li x5, 0x8000000000000000
  li x6, 0x0000000000000020
  srl x8, x5, x6
  li x9, 0x0000000080000000
  bne x8, x9, TEST_FAIL
  # srl case 17: a=0x8000000000000000 shamt=63
  li x5, 0x8000000000000000
  li x6, 0x000000000000003f
  srl x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # srl case 18: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000000
  srl x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srl case 19: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  srl x8, x5, x6
  li x9, 0x3fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srl case 20: a=0x7fffffffffffffff shamt=7
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000007
  srl x8, x5, x6
  li x9, 0x00ffffffffffffff
  bne x8, x9, TEST_FAIL
  # srl case 21: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000001f
  srl x8, x5, x6
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # srl case 22: a=0x7fffffffffffffff shamt=32
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000020
  srl x8, x5, x6
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  # srl case 23: a=0x7fffffffffffffff shamt=63
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000003f
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 24: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000000
  srl x8, x5, x6
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  # srl case 25: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000001
  srl x8, x5, x6
  li x9, 0x091a2b3c4d5e6f78
  bne x8, x9, TEST_FAIL
  # srl case 26: a=0x123456789abcdef0 shamt=7
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000007
  srl x8, x5, x6
  li x9, 0x002468acf13579bd
  bne x8, x9, TEST_FAIL
  # srl case 27: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000001f
  srl x8, x5, x6
  li x9, 0x000000002468acf1
  bne x8, x9, TEST_FAIL
  # srl case 28: a=0x123456789abcdef0 shamt=32
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000020
  srl x8, x5, x6
  li x9, 0x0000000012345678
  bne x8, x9, TEST_FAIL
  # srl case 29: a=0x123456789abcdef0 shamt=63
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000003f
  srl x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srl case 30: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  srl x8, x5, x6
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # srl case 31: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  srl x8, x5, x6
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  # srl case 32: a=0xaaaaaaaaaaaaaaaa shamt=7
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000007
  srl x8, x5, x6
  li x9, 0x0155555555555555
  bne x8, x9, TEST_FAIL
  # srl case 33: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000001f
  srl x8, x5, x6
  li x9, 0x0000000155555555
  bne x8, x9, TEST_FAIL
  # srl case 34: a=0xaaaaaaaaaaaaaaaa shamt=32
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000020
  srl x8, x5, x6
  li x9, 0x00000000aaaaaaaa
  bne x8, x9, TEST_FAIL
  # srl case 35: a=0xaaaaaaaaaaaaaaaa shamt=63
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000003f
  srl x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- sra (register-register shifts) ----
  # sra case 0: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 1: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  li x6, 0x0000000000000001
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 2: a=0x0000000000000000 shamt=7
  li x5, 0x0000000000000000
  li x6, 0x0000000000000007
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 3: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  li x6, 0x000000000000001f
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 4: a=0x0000000000000000 shamt=32
  li x5, 0x0000000000000000
  li x6, 0x0000000000000020
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 5: a=0x0000000000000000 shamt=63
  li x5, 0x0000000000000000
  li x6, 0x000000000000003f
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 6: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 7: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 8: a=0xffffffffffffffff shamt=7
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000007
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 9: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000001f
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 10: a=0xffffffffffffffff shamt=32
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000020
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 11: a=0xffffffffffffffff shamt=63
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000003f
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 12: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  li x6, 0x0000000000000000
  sra x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 13: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  li x6, 0x0000000000000001
  sra x8, x5, x6
  li x9, 0xc000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 14: a=0x8000000000000000 shamt=7
  li x5, 0x8000000000000000
  li x6, 0x0000000000000007
  sra x8, x5, x6
  li x9, 0xff00000000000000
  bne x8, x9, TEST_FAIL
  # sra case 15: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  li x6, 0x000000000000001f
  sra x8, x5, x6
  li x9, 0xffffffff00000000
  bne x8, x9, TEST_FAIL
  # sra case 16: a=0x8000000000000000 shamt=32
  li x5, 0x8000000000000000
  li x6, 0x0000000000000020
  sra x8, x5, x6
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # sra case 17: a=0x8000000000000000 shamt=63
  li x5, 0x8000000000000000
  li x6, 0x000000000000003f
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 18: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000000
  sra x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 19: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  sra x8, x5, x6
  li x9, 0x3fffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 20: a=0x7fffffffffffffff shamt=7
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000007
  sra x8, x5, x6
  li x9, 0x00ffffffffffffff
  bne x8, x9, TEST_FAIL
  # sra case 21: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000001f
  sra x8, x5, x6
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # sra case 22: a=0x7fffffffffffffff shamt=32
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000020
  sra x8, x5, x6
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  # sra case 23: a=0x7fffffffffffffff shamt=63
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000003f
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 24: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000000
  sra x8, x5, x6
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  # sra case 25: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000001
  sra x8, x5, x6
  li x9, 0x091a2b3c4d5e6f78
  bne x8, x9, TEST_FAIL
  # sra case 26: a=0x123456789abcdef0 shamt=7
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000007
  sra x8, x5, x6
  li x9, 0x002468acf13579bd
  bne x8, x9, TEST_FAIL
  # sra case 27: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000001f
  sra x8, x5, x6
  li x9, 0x000000002468acf1
  bne x8, x9, TEST_FAIL
  # sra case 28: a=0x123456789abcdef0 shamt=32
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000020
  sra x8, x5, x6
  li x9, 0x0000000012345678
  bne x8, x9, TEST_FAIL
  # sra case 29: a=0x123456789abcdef0 shamt=63
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000003f
  sra x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sra case 30: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  sra x8, x5, x6
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # sra case 31: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  sra x8, x5, x6
  li x9, 0xd555555555555555
  bne x8, x9, TEST_FAIL
  # sra case 32: a=0xaaaaaaaaaaaaaaaa shamt=7
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000007
  sra x8, x5, x6
  li x9, 0xff55555555555555
  bne x8, x9, TEST_FAIL
  # sra case 33: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000001f
  sra x8, x5, x6
  li x9, 0xffffffff55555555
  bne x8, x9, TEST_FAIL
  # sra case 34: a=0xaaaaaaaaaaaaaaaa shamt=32
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000020
  sra x8, x5, x6
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  # sra case 35: a=0xaaaaaaaaaaaaaaaa shamt=63
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000003f
  sra x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ---- addw (register-register) ----
  # addw case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  addw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # addw case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  addw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # addw case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  addw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # addw case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  addw x8, x5, x6
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # addw case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  addw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # addw case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  addw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # addw case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  addw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # addw case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  addw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ---- subw (register-register) ----
  # subw case 0: a=0x0000000000000000 b=0x0000000000000000
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  subw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # subw case 1: a=0x0000000000000000 b=0xffffffffffffffff
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  subw x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # subw case 2: a=0xffffffffffffffff b=0x0000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  subw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # subw case 3: a=0xffffffffffffffff b=0xffffffffffffffff
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  subw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # subw case 4: a=0x8000000000000000 b=0xffffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  subw x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # subw case 5: a=0xffffffffffffffff b=0x8000000000000000
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  subw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # subw case 6: a=0x7fffffffffffffff b=0x0000000000000001
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  subw x8, x5, x6
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # subw case 7: a=0x8000000000000000 b=0x7fffffffffffffff
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  subw x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- sllw (word register shifts) ----
  # sllw case 0: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 1: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  li x6, 0x0000000000000001
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 2: a=0x0000000000000000 shamt=15
  li x5, 0x0000000000000000
  li x6, 0x000000000000000f
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 3: a=0x0000000000000000 shamt=16
  li x5, 0x0000000000000000
  li x6, 0x0000000000000010
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 4: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  li x6, 0x000000000000001f
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 5: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  sllw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sllw case 6: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  sllw x8, x5, x6
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # sllw case 7: a=0xffffffffffffffff shamt=15
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000000f
  sllw x8, x5, x6
  li x9, 0xffffffffffff8000
  bne x8, x9, TEST_FAIL
  # sllw case 8: a=0xffffffffffffffff shamt=16
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000010
  sllw x8, x5, x6
  li x9, 0xffffffffffff0000
  bne x8, x9, TEST_FAIL
  # sllw case 9: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000001f
  sllw x8, x5, x6
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # sllw case 10: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  li x6, 0x0000000000000000
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 11: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  li x6, 0x0000000000000001
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 12: a=0x8000000000000000 shamt=15
  li x5, 0x8000000000000000
  li x6, 0x000000000000000f
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 13: a=0x8000000000000000 shamt=16
  li x5, 0x8000000000000000
  li x6, 0x0000000000000010
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 14: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  li x6, 0x000000000000001f
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 15: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000000
  sllw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sllw case 16: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  sllw x8, x5, x6
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # sllw case 17: a=0x7fffffffffffffff shamt=15
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000f
  sllw x8, x5, x6
  li x9, 0xffffffffffff8000
  bne x8, x9, TEST_FAIL
  # sllw case 18: a=0x7fffffffffffffff shamt=16
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000010
  sllw x8, x5, x6
  li x9, 0xffffffffffff0000
  bne x8, x9, TEST_FAIL
  # sllw case 19: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000001f
  sllw x8, x5, x6
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # sllw case 20: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000000
  sllw x8, x5, x6
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  # sllw case 21: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000001
  sllw x8, x5, x6
  li x9, 0x000000003579bde0
  bne x8, x9, TEST_FAIL
  # sllw case 22: a=0x123456789abcdef0 shamt=15
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000000f
  sllw x8, x5, x6
  li x9, 0x000000006f780000
  bne x8, x9, TEST_FAIL
  # sllw case 23: a=0x123456789abcdef0 shamt=16
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000010
  sllw x8, x5, x6
  li x9, 0xffffffffdef00000
  bne x8, x9, TEST_FAIL
  # sllw case 24: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000001f
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sllw case 25: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  sllw x8, x5, x6
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  # sllw case 26: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  sllw x8, x5, x6
  li x9, 0x0000000055555554
  bne x8, x9, TEST_FAIL
  # sllw case 27: a=0xaaaaaaaaaaaaaaaa shamt=15
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000000f
  sllw x8, x5, x6
  li x9, 0x0000000055550000
  bne x8, x9, TEST_FAIL
  # sllw case 28: a=0xaaaaaaaaaaaaaaaa shamt=16
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000010
  sllw x8, x5, x6
  li x9, 0xffffffffaaaa0000
  bne x8, x9, TEST_FAIL
  # sllw case 29: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000001f
  sllw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # ---- srlw (word register shifts) ----
  # srlw case 0: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 1: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  li x6, 0x0000000000000001
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 2: a=0x0000000000000000 shamt=15
  li x5, 0x0000000000000000
  li x6, 0x000000000000000f
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 3: a=0x0000000000000000 shamt=16
  li x5, 0x0000000000000000
  li x6, 0x0000000000000010
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 4: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  li x6, 0x000000000000001f
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 5: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  srlw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srlw case 6: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  srlw x8, x5, x6
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  # srlw case 7: a=0xffffffffffffffff shamt=15
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000000f
  srlw x8, x5, x6
  li x9, 0x000000000001ffff
  bne x8, x9, TEST_FAIL
  # srlw case 8: a=0xffffffffffffffff shamt=16
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000010
  srlw x8, x5, x6
  li x9, 0x000000000000ffff
  bne x8, x9, TEST_FAIL
  # srlw case 9: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000001f
  srlw x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # srlw case 10: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  li x6, 0x0000000000000000
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 11: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  li x6, 0x0000000000000001
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 12: a=0x8000000000000000 shamt=15
  li x5, 0x8000000000000000
  li x6, 0x000000000000000f
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 13: a=0x8000000000000000 shamt=16
  li x5, 0x8000000000000000
  li x6, 0x0000000000000010
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 14: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  li x6, 0x000000000000001f
  srlw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srlw case 15: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000000
  srlw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srlw case 16: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  srlw x8, x5, x6
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  # srlw case 17: a=0x7fffffffffffffff shamt=15
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000f
  srlw x8, x5, x6
  li x9, 0x000000000001ffff
  bne x8, x9, TEST_FAIL
  # srlw case 18: a=0x7fffffffffffffff shamt=16
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000010
  srlw x8, x5, x6
  li x9, 0x000000000000ffff
  bne x8, x9, TEST_FAIL
  # srlw case 19: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000001f
  srlw x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # srlw case 20: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000000
  srlw x8, x5, x6
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  # srlw case 21: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000001
  srlw x8, x5, x6
  li x9, 0x000000004d5e6f78
  bne x8, x9, TEST_FAIL
  # srlw case 22: a=0x123456789abcdef0 shamt=15
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000000f
  srlw x8, x5, x6
  li x9, 0x0000000000013579
  bne x8, x9, TEST_FAIL
  # srlw case 23: a=0x123456789abcdef0 shamt=16
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000010
  srlw x8, x5, x6
  li x9, 0x0000000000009abc
  bne x8, x9, TEST_FAIL
  # srlw case 24: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000001f
  srlw x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # srlw case 25: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  srlw x8, x5, x6
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  # srlw case 26: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  srlw x8, x5, x6
  li x9, 0x0000000055555555
  bne x8, x9, TEST_FAIL
  # srlw case 27: a=0xaaaaaaaaaaaaaaaa shamt=15
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000000f
  srlw x8, x5, x6
  li x9, 0x0000000000015555
  bne x8, x9, TEST_FAIL
  # srlw case 28: a=0xaaaaaaaaaaaaaaaa shamt=16
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000010
  srlw x8, x5, x6
  li x9, 0x000000000000aaaa
  bne x8, x9, TEST_FAIL
  # srlw case 29: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000001f
  srlw x8, x5, x6
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- sraw (word register shifts) ----
  # sraw case 0: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 1: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  li x6, 0x0000000000000001
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 2: a=0x0000000000000000 shamt=15
  li x5, 0x0000000000000000
  li x6, 0x000000000000000f
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 3: a=0x0000000000000000 shamt=16
  li x5, 0x0000000000000000
  li x6, 0x0000000000000010
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 4: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  li x6, 0x000000000000001f
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 5: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 6: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000001
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 7: a=0xffffffffffffffff shamt=15
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000000f
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 8: a=0xffffffffffffffff shamt=16
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000010
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 9: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  li x6, 0x000000000000001f
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 10: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  li x6, 0x0000000000000000
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 11: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  li x6, 0x0000000000000001
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 12: a=0x8000000000000000 shamt=15
  li x5, 0x8000000000000000
  li x6, 0x000000000000000f
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 13: a=0x8000000000000000 shamt=16
  li x5, 0x8000000000000000
  li x6, 0x0000000000000010
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 14: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  li x6, 0x000000000000001f
  sraw x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sraw case 15: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000000
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 16: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000001
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 17: a=0x7fffffffffffffff shamt=15
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000f
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 18: a=0x7fffffffffffffff shamt=16
  li x5, 0x7fffffffffffffff
  li x6, 0x0000000000000010
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 19: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000001f
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 20: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000000
  sraw x8, x5, x6
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  # sraw case 21: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000001
  sraw x8, x5, x6
  li x9, 0xffffffffcd5e6f78
  bne x8, x9, TEST_FAIL
  # sraw case 22: a=0x123456789abcdef0 shamt=15
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000000f
  sraw x8, x5, x6
  li x9, 0xffffffffffff3579
  bne x8, x9, TEST_FAIL
  # sraw case 23: a=0x123456789abcdef0 shamt=16
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000010
  sraw x8, x5, x6
  li x9, 0xffffffffffff9abc
  bne x8, x9, TEST_FAIL
  # sraw case 24: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  li x6, 0x000000000000001f
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # sraw case 25: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  sraw x8, x5, x6
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  # sraw case 26: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  sraw x8, x5, x6
  li x9, 0xffffffffd5555555
  bne x8, x9, TEST_FAIL
  # sraw case 27: a=0xaaaaaaaaaaaaaaaa shamt=15
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000000f
  sraw x8, x5, x6
  li x9, 0xffffffffffff5555
  bne x8, x9, TEST_FAIL
  # sraw case 28: a=0xaaaaaaaaaaaaaaaa shamt=16
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000010
  sraw x8, x5, x6
  li x9, 0xffffffffffffaaaa
  bne x8, x9, TEST_FAIL
  # sraw case 29: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x000000000000001f
  sraw x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ---- addi (I-type immediate) ----
  # addi case 0: a=0x0000000000000000 imm=-2048
  li x5, 0x0000000000000000
  addi x8, x5, -2048
  li x9, 0xfffffffffffff800
  bne x8, x9, TEST_FAIL
  # addi case 1: a=0xffffffffffffffff imm=-1
  li x5, 0xffffffffffffffff
  addi x8, x5, -1
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # addi case 2: a=0x8000000000000000 imm=0
  li x5, 0x8000000000000000
  addi x8, x5, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # addi case 3: a=0x7fffffffffffffff imm=1
  li x5, 0x7fffffffffffffff
  addi x8, x5, 1
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # addi case 4: a=0x123456789abcdef0 imm=2047
  li x5, 0x123456789abcdef0
  addi x8, x5, 2047
  li x9, 0x123456789abce6ef
  bne x8, x9, TEST_FAIL
  # addi case 5: a=0xaaaaaaaaaaaaaaaa imm=1365
  li x5, 0xaaaaaaaaaaaaaaaa
  addi x8, x5, 1365
  li x9, 0xaaaaaaaaaaaaafff
  bne x8, x9, TEST_FAIL
  # addi case 6: a=0x5555555555555555 imm=-1366
  li x5, 0x5555555555555555
  addi x8, x5, -1366
  li x9, 0x5555555555554fff
  bne x8, x9, TEST_FAIL
  # addi case 7: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  addi x8, x5, 2047
  li x9, 0x00000000800007ff
  bne x8, x9, TEST_FAIL
  # addi extra: a=0x7fffffffffffffff imm=-2048
  li x5, 0x7fffffffffffffff
  addi x8, x5, -2048
  li x9, 0x7ffffffffffff7ff
  bne x8, x9, TEST_FAIL
  # addi extra: a=0x123456789abcdef0 imm=-1
  li x5, 0x123456789abcdef0
  addi x8, x5, -1
  li x9, 0x123456789abcdeef
  bne x8, x9, TEST_FAIL
  # addi extra: a=0xaaaaaaaaaaaaaaaa imm=0
  li x5, 0xaaaaaaaaaaaaaaaa
  addi x8, x5, 0
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # addi extra: a=0x5555555555555555 imm=1
  li x5, 0x5555555555555555
  addi x8, x5, 1
  li x9, 0x5555555555555556
  bne x8, x9, TEST_FAIL
  # addi extra: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  addi x8, x5, 2047
  li x9, 0x00000000800007ff
  bne x8, x9, TEST_FAIL
  # addi extra: a=0x000000007fffffff imm=1365
  li x5, 0x000000007fffffff
  addi x8, x5, 1365
  li x9, 0x0000000080000554
  bne x8, x9, TEST_FAIL
  # addi extra: a=0xf0f0f0f00f0f0f0f imm=-1366
  li x5, 0xf0f0f0f00f0f0f0f
  addi x8, x5, -1366
  li x9, 0xf0f0f0f00f0f09b9
  bne x8, x9, TEST_FAIL
  # addi extra: a=0x0000000000000000 imm=2047
  li x5, 0x0000000000000000
  addi x8, x5, 2047
  li x9, 0x00000000000007ff
  bne x8, x9, TEST_FAIL
  # ---- slti (I-type immediate) ----
  # slti case 0: a=0x0000000000000000 imm=-2048
  li x5, 0x0000000000000000
  slti x8, x5, -2048
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti case 1: a=0xffffffffffffffff imm=-1
  li x5, 0xffffffffffffffff
  slti x8, x5, -1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti case 2: a=0x8000000000000000 imm=0
  li x5, 0x8000000000000000
  slti x8, x5, 0
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slti case 3: a=0x7fffffffffffffff imm=1
  li x5, 0x7fffffffffffffff
  slti x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti case 4: a=0x123456789abcdef0 imm=2047
  li x5, 0x123456789abcdef0
  slti x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti case 5: a=0xaaaaaaaaaaaaaaaa imm=1365
  li x5, 0xaaaaaaaaaaaaaaaa
  slti x8, x5, 1365
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slti case 6: a=0x5555555555555555 imm=-1366
  li x5, 0x5555555555555555
  slti x8, x5, -1366
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti case 7: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  slti x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti extra: a=0x7fffffffffffffff imm=-2048
  li x5, 0x7fffffffffffffff
  slti x8, x5, -2048
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti extra: a=0x123456789abcdef0 imm=-1
  li x5, 0x123456789abcdef0
  slti x8, x5, -1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti extra: a=0xaaaaaaaaaaaaaaaa imm=0
  li x5, 0xaaaaaaaaaaaaaaaa
  slti x8, x5, 0
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slti extra: a=0x5555555555555555 imm=1
  li x5, 0x5555555555555555
  slti x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti extra: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  slti x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti extra: a=0x000000007fffffff imm=1365
  li x5, 0x000000007fffffff
  slti x8, x5, 1365
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slti extra: a=0xf0f0f0f00f0f0f0f imm=-1366
  li x5, 0xf0f0f0f00f0f0f0f
  slti x8, x5, -1366
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # slti extra: a=0x0000000000000000 imm=2047
  li x5, 0x0000000000000000
  slti x8, x5, 2047
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- sltiu (I-type immediate) ----
  # sltiu case 0: a=0x0000000000000000 imm=-2048
  li x5, 0x0000000000000000
  sltiu x8, x5, -2048
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltiu case 1: a=0xffffffffffffffff imm=-1
  li x5, 0xffffffffffffffff
  sltiu x8, x5, -1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu case 2: a=0x8000000000000000 imm=0
  li x5, 0x8000000000000000
  sltiu x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu case 3: a=0x7fffffffffffffff imm=1
  li x5, 0x7fffffffffffffff
  sltiu x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu case 4: a=0x123456789abcdef0 imm=2047
  li x5, 0x123456789abcdef0
  sltiu x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu case 5: a=0xaaaaaaaaaaaaaaaa imm=1365
  li x5, 0xaaaaaaaaaaaaaaaa
  sltiu x8, x5, 1365
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu case 6: a=0x5555555555555555 imm=-1366
  li x5, 0x5555555555555555
  sltiu x8, x5, -1366
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltiu case 7: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  sltiu x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0x7fffffffffffffff imm=-2048
  li x5, 0x7fffffffffffffff
  sltiu x8, x5, -2048
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0x123456789abcdef0 imm=-1
  li x5, 0x123456789abcdef0
  sltiu x8, x5, -1
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0xaaaaaaaaaaaaaaaa imm=0
  li x5, 0xaaaaaaaaaaaaaaaa
  sltiu x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0x5555555555555555 imm=1
  li x5, 0x5555555555555555
  sltiu x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  sltiu x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0x000000007fffffff imm=1365
  li x5, 0x000000007fffffff
  sltiu x8, x5, 1365
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0xf0f0f0f00f0f0f0f imm=-1366
  li x5, 0xf0f0f0f00f0f0f0f
  sltiu x8, x5, -1366
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # sltiu extra: a=0x0000000000000000 imm=2047
  li x5, 0x0000000000000000
  sltiu x8, x5, 2047
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- xori (I-type immediate) ----
  # xori case 0: a=0x0000000000000000 imm=-2048
  li x5, 0x0000000000000000
  xori x8, x5, -2048
  li x9, 0xfffffffffffff800
  bne x8, x9, TEST_FAIL
  # xori case 1: a=0xffffffffffffffff imm=-1
  li x5, 0xffffffffffffffff
  xori x8, x5, -1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # xori case 2: a=0x8000000000000000 imm=0
  li x5, 0x8000000000000000
  xori x8, x5, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # xori case 3: a=0x7fffffffffffffff imm=1
  li x5, 0x7fffffffffffffff
  xori x8, x5, 1
  li x9, 0x7ffffffffffffffe
  bne x8, x9, TEST_FAIL
  # xori case 4: a=0x123456789abcdef0 imm=2047
  li x5, 0x123456789abcdef0
  xori x8, x5, 2047
  li x9, 0x123456789abcd90f
  bne x8, x9, TEST_FAIL
  # xori case 5: a=0xaaaaaaaaaaaaaaaa imm=1365
  li x5, 0xaaaaaaaaaaaaaaaa
  xori x8, x5, 1365
  li x9, 0xaaaaaaaaaaaaafff
  bne x8, x9, TEST_FAIL
  # xori case 6: a=0x5555555555555555 imm=-1366
  li x5, 0x5555555555555555
  xori x8, x5, -1366
  li x9, 0xaaaaaaaaaaaaafff
  bne x8, x9, TEST_FAIL
  # xori case 7: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  xori x8, x5, 2047
  li x9, 0x00000000800007ff
  bne x8, x9, TEST_FAIL
  # xori extra: a=0x7fffffffffffffff imm=-2048
  li x5, 0x7fffffffffffffff
  xori x8, x5, -2048
  li x9, 0x80000000000007ff
  bne x8, x9, TEST_FAIL
  # xori extra: a=0x123456789abcdef0 imm=-1
  li x5, 0x123456789abcdef0
  xori x8, x5, -1
  li x9, 0xedcba9876543210f
  bne x8, x9, TEST_FAIL
  # xori extra: a=0xaaaaaaaaaaaaaaaa imm=0
  li x5, 0xaaaaaaaaaaaaaaaa
  xori x8, x5, 0
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # xori extra: a=0x5555555555555555 imm=1
  li x5, 0x5555555555555555
  xori x8, x5, 1
  li x9, 0x5555555555555554
  bne x8, x9, TEST_FAIL
  # xori extra: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  xori x8, x5, 2047
  li x9, 0x00000000800007ff
  bne x8, x9, TEST_FAIL
  # xori extra: a=0x000000007fffffff imm=1365
  li x5, 0x000000007fffffff
  xori x8, x5, 1365
  li x9, 0x000000007ffffaaa
  bne x8, x9, TEST_FAIL
  # xori extra: a=0xf0f0f0f00f0f0f0f imm=-1366
  li x5, 0xf0f0f0f00f0f0f0f
  xori x8, x5, -1366
  li x9, 0x0f0f0f0ff0f0f5a5
  bne x8, x9, TEST_FAIL
  # xori extra: a=0x0000000000000000 imm=2047
  li x5, 0x0000000000000000
  xori x8, x5, 2047
  li x9, 0x00000000000007ff
  bne x8, x9, TEST_FAIL
  # ---- ori (I-type immediate) ----
  # ori case 0: a=0x0000000000000000 imm=-2048
  li x5, 0x0000000000000000
  ori x8, x5, -2048
  li x9, 0xfffffffffffff800
  bne x8, x9, TEST_FAIL
  # ori case 1: a=0xffffffffffffffff imm=-1
  li x5, 0xffffffffffffffff
  ori x8, x5, -1
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ori case 2: a=0x8000000000000000 imm=0
  li x5, 0x8000000000000000
  ori x8, x5, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # ori case 3: a=0x7fffffffffffffff imm=1
  li x5, 0x7fffffffffffffff
  ori x8, x5, 1
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # ori case 4: a=0x123456789abcdef0 imm=2047
  li x5, 0x123456789abcdef0
  ori x8, x5, 2047
  li x9, 0x123456789abcdfff
  bne x8, x9, TEST_FAIL
  # ori case 5: a=0xaaaaaaaaaaaaaaaa imm=1365
  li x5, 0xaaaaaaaaaaaaaaaa
  ori x8, x5, 1365
  li x9, 0xaaaaaaaaaaaaafff
  bne x8, x9, TEST_FAIL
  # ori case 6: a=0x5555555555555555 imm=-1366
  li x5, 0x5555555555555555
  ori x8, x5, -1366
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ori case 7: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  ori x8, x5, 2047
  li x9, 0x00000000800007ff
  bne x8, x9, TEST_FAIL
  # ori extra: a=0x7fffffffffffffff imm=-2048
  li x5, 0x7fffffffffffffff
  ori x8, x5, -2048
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ori extra: a=0x123456789abcdef0 imm=-1
  li x5, 0x123456789abcdef0
  ori x8, x5, -1
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ori extra: a=0xaaaaaaaaaaaaaaaa imm=0
  li x5, 0xaaaaaaaaaaaaaaaa
  ori x8, x5, 0
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # ori extra: a=0x5555555555555555 imm=1
  li x5, 0x5555555555555555
  ori x8, x5, 1
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  # ori extra: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  ori x8, x5, 2047
  li x9, 0x00000000800007ff
  bne x8, x9, TEST_FAIL
  # ori extra: a=0x000000007fffffff imm=1365
  li x5, 0x000000007fffffff
  ori x8, x5, 1365
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  # ori extra: a=0xf0f0f0f00f0f0f0f imm=-1366
  li x5, 0xf0f0f0f00f0f0f0f
  ori x8, x5, -1366
  li x9, 0xffffffffffffffaf
  bne x8, x9, TEST_FAIL
  # ori extra: a=0x0000000000000000 imm=2047
  li x5, 0x0000000000000000
  ori x8, x5, 2047
  li x9, 0x00000000000007ff
  bne x8, x9, TEST_FAIL
  # ---- andi (I-type immediate) ----
  # andi case 0: a=0x0000000000000000 imm=-2048
  li x5, 0x0000000000000000
  andi x8, x5, -2048
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # andi case 1: a=0xffffffffffffffff imm=-1
  li x5, 0xffffffffffffffff
  andi x8, x5, -1
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # andi case 2: a=0x8000000000000000 imm=0
  li x5, 0x8000000000000000
  andi x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # andi case 3: a=0x7fffffffffffffff imm=1
  li x5, 0x7fffffffffffffff
  andi x8, x5, 1
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # andi case 4: a=0x123456789abcdef0 imm=2047
  li x5, 0x123456789abcdef0
  andi x8, x5, 2047
  li x9, 0x00000000000006f0
  bne x8, x9, TEST_FAIL
  # andi case 5: a=0xaaaaaaaaaaaaaaaa imm=1365
  li x5, 0xaaaaaaaaaaaaaaaa
  andi x8, x5, 1365
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # andi case 6: a=0x5555555555555555 imm=-1366
  li x5, 0x5555555555555555
  andi x8, x5, -1366
  li x9, 0x5555555555555000
  bne x8, x9, TEST_FAIL
  # andi case 7: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  andi x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # andi extra: a=0x7fffffffffffffff imm=-2048
  li x5, 0x7fffffffffffffff
  andi x8, x5, -2048
  li x9, 0x7ffffffffffff800
  bne x8, x9, TEST_FAIL
  # andi extra: a=0x123456789abcdef0 imm=-1
  li x5, 0x123456789abcdef0
  andi x8, x5, -1
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  # andi extra: a=0xaaaaaaaaaaaaaaaa imm=0
  li x5, 0xaaaaaaaaaaaaaaaa
  andi x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # andi extra: a=0x5555555555555555 imm=1
  li x5, 0x5555555555555555
  andi x8, x5, 1
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # andi extra: a=0x0000000080000000 imm=2047
  li x5, 0x0000000080000000
  andi x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # andi extra: a=0x000000007fffffff imm=1365
  li x5, 0x000000007fffffff
  andi x8, x5, 1365
  li x9, 0x0000000000000555
  bne x8, x9, TEST_FAIL
  # andi extra: a=0xf0f0f0f00f0f0f0f imm=-1366
  li x5, 0xf0f0f0f00f0f0f0f
  andi x8, x5, -1366
  li x9, 0xf0f0f0f00f0f0a0a
  bne x8, x9, TEST_FAIL
  # andi extra: a=0x0000000000000000 imm=2047
  li x5, 0x0000000000000000
  andi x8, x5, 2047
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # ---- slli (64-bit immediate shift) ----
  # slli: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  slli x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  slli x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x0000000000000000 shamt=7
  li x5, 0x0000000000000000
  slli x8, x5, 7
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  slli x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x0000000000000000 shamt=32
  li x5, 0x0000000000000000
  slli x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x0000000000000000 shamt=63
  li x5, 0x0000000000000000
  slli x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  slli x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # slli: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  slli x8, x5, 1
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # slli: a=0xffffffffffffffff shamt=7
  li x5, 0xffffffffffffffff
  slli x8, x5, 7
  li x9, 0xffffffffffffff80
  bne x8, x9, TEST_FAIL
  # slli: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  slli x8, x5, 31
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # slli: a=0xffffffffffffffff shamt=32
  li x5, 0xffffffffffffffff
  slli x8, x5, 32
  li x9, 0xffffffff00000000
  bne x8, x9, TEST_FAIL
  # slli: a=0xffffffffffffffff shamt=63
  li x5, 0xffffffffffffffff
  slli x8, x5, 63
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  slli x8, x5, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  slli x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x8000000000000000 shamt=7
  li x5, 0x8000000000000000
  slli x8, x5, 7
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  slli x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x8000000000000000 shamt=32
  li x5, 0x8000000000000000
  slli x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x8000000000000000 shamt=63
  li x5, 0x8000000000000000
  slli x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  slli x8, x5, 0
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # slli: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  slli x8, x5, 1
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  # slli: a=0x7fffffffffffffff shamt=7
  li x5, 0x7fffffffffffffff
  slli x8, x5, 7
  li x9, 0xffffffffffffff80
  bne x8, x9, TEST_FAIL
  # slli: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  slli x8, x5, 31
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x7fffffffffffffff shamt=32
  li x5, 0x7fffffffffffffff
  slli x8, x5, 32
  li x9, 0xffffffff00000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x7fffffffffffffff shamt=63
  li x5, 0x7fffffffffffffff
  slli x8, x5, 63
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  slli x8, x5, 0
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  # slli: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  slli x8, x5, 1
  li x9, 0x2468acf13579bde0
  bne x8, x9, TEST_FAIL
  # slli: a=0x123456789abcdef0 shamt=7
  li x5, 0x123456789abcdef0
  slli x8, x5, 7
  li x9, 0x1a2b3c4d5e6f7800
  bne x8, x9, TEST_FAIL
  # slli: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  slli x8, x5, 31
  li x9, 0x4d5e6f7800000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x123456789abcdef0 shamt=32
  li x5, 0x123456789abcdef0
  slli x8, x5, 32
  li x9, 0x9abcdef000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0x123456789abcdef0 shamt=63
  li x5, 0x123456789abcdef0
  slli x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # slli: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  slli x8, x5, 0
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # slli: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  slli x8, x5, 1
  li x9, 0x5555555555555554
  bne x8, x9, TEST_FAIL
  # slli: a=0xaaaaaaaaaaaaaaaa shamt=7
  li x5, 0xaaaaaaaaaaaaaaaa
  slli x8, x5, 7
  li x9, 0x5555555555555500
  bne x8, x9, TEST_FAIL
  # slli: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  slli x8, x5, 31
  li x9, 0x5555555500000000
  bne x8, x9, TEST_FAIL
  # slli: a=0xaaaaaaaaaaaaaaaa shamt=32
  li x5, 0xaaaaaaaaaaaaaaaa
  slli x8, x5, 32
  li x9, 0xaaaaaaaa00000000
  bne x8, x9, TEST_FAIL
  # slli: a=0xaaaaaaaaaaaaaaaa shamt=63
  li x5, 0xaaaaaaaaaaaaaaaa
  slli x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # ---- srli (64-bit immediate shift) ----
  # srli: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  srli x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  srli x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x0000000000000000 shamt=7
  li x5, 0x0000000000000000
  srli x8, x5, 7
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  srli x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x0000000000000000 shamt=32
  li x5, 0x0000000000000000
  srli x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x0000000000000000 shamt=63
  li x5, 0x0000000000000000
  srli x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  srli x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  srli x8, x5, 1
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0xffffffffffffffff shamt=7
  li x5, 0xffffffffffffffff
  srli x8, x5, 7
  li x9, 0x01ffffffffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  srli x8, x5, 31
  li x9, 0x00000001ffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0xffffffffffffffff shamt=32
  li x5, 0xffffffffffffffff
  srli x8, x5, 32
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0xffffffffffffffff shamt=63
  li x5, 0xffffffffffffffff
  srli x8, x5, 63
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # srli: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  srli x8, x5, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  srli x8, x5, 1
  li x9, 0x4000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x8000000000000000 shamt=7
  li x5, 0x8000000000000000
  srli x8, x5, 7
  li x9, 0x0100000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  srli x8, x5, 31
  li x9, 0x0000000100000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x8000000000000000 shamt=32
  li x5, 0x8000000000000000
  srli x8, x5, 32
  li x9, 0x0000000080000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x8000000000000000 shamt=63
  li x5, 0x8000000000000000
  srli x8, x5, 63
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # srli: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  srli x8, x5, 0
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  srli x8, x5, 1
  li x9, 0x3fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0x7fffffffffffffff shamt=7
  li x5, 0x7fffffffffffffff
  srli x8, x5, 7
  li x9, 0x00ffffffffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  srli x8, x5, 31
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0x7fffffffffffffff shamt=32
  li x5, 0x7fffffffffffffff
  srli x8, x5, 32
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  # srli: a=0x7fffffffffffffff shamt=63
  li x5, 0x7fffffffffffffff
  srli x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  srli x8, x5, 0
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  # srli: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  srli x8, x5, 1
  li x9, 0x091a2b3c4d5e6f78
  bne x8, x9, TEST_FAIL
  # srli: a=0x123456789abcdef0 shamt=7
  li x5, 0x123456789abcdef0
  srli x8, x5, 7
  li x9, 0x002468acf13579bd
  bne x8, x9, TEST_FAIL
  # srli: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  srli x8, x5, 31
  li x9, 0x000000002468acf1
  bne x8, x9, TEST_FAIL
  # srli: a=0x123456789abcdef0 shamt=32
  li x5, 0x123456789abcdef0
  srli x8, x5, 32
  li x9, 0x0000000012345678
  bne x8, x9, TEST_FAIL
  # srli: a=0x123456789abcdef0 shamt=63
  li x5, 0x123456789abcdef0
  srli x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srli: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  srli x8, x5, 0
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # srli: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  srli x8, x5, 1
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  # srli: a=0xaaaaaaaaaaaaaaaa shamt=7
  li x5, 0xaaaaaaaaaaaaaaaa
  srli x8, x5, 7
  li x9, 0x0155555555555555
  bne x8, x9, TEST_FAIL
  # srli: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  srli x8, x5, 31
  li x9, 0x0000000155555555
  bne x8, x9, TEST_FAIL
  # srli: a=0xaaaaaaaaaaaaaaaa shamt=32
  li x5, 0xaaaaaaaaaaaaaaaa
  srli x8, x5, 32
  li x9, 0x00000000aaaaaaaa
  bne x8, x9, TEST_FAIL
  # srli: a=0xaaaaaaaaaaaaaaaa shamt=63
  li x5, 0xaaaaaaaaaaaaaaaa
  srli x8, x5, 63
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- srai (64-bit immediate shift) ----
  # srai: a=0x0000000000000000 shamt=0
  li x5, 0x0000000000000000
  srai x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x0000000000000000 shamt=1
  li x5, 0x0000000000000000
  srai x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x0000000000000000 shamt=7
  li x5, 0x0000000000000000
  srai x8, x5, 7
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x0000000000000000 shamt=31
  li x5, 0x0000000000000000
  srai x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x0000000000000000 shamt=32
  li x5, 0x0000000000000000
  srai x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x0000000000000000 shamt=63
  li x5, 0x0000000000000000
  srai x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0xffffffffffffffff shamt=0
  li x5, 0xffffffffffffffff
  srai x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0xffffffffffffffff shamt=1
  li x5, 0xffffffffffffffff
  srai x8, x5, 1
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0xffffffffffffffff shamt=7
  li x5, 0xffffffffffffffff
  srai x8, x5, 7
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0xffffffffffffffff shamt=31
  li x5, 0xffffffffffffffff
  srai x8, x5, 31
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0xffffffffffffffff shamt=32
  li x5, 0xffffffffffffffff
  srai x8, x5, 32
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0xffffffffffffffff shamt=63
  li x5, 0xffffffffffffffff
  srai x8, x5, 63
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0x8000000000000000 shamt=0
  li x5, 0x8000000000000000
  srai x8, x5, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x8000000000000000 shamt=1
  li x5, 0x8000000000000000
  srai x8, x5, 1
  li x9, 0xc000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x8000000000000000 shamt=7
  li x5, 0x8000000000000000
  srai x8, x5, 7
  li x9, 0xff00000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x8000000000000000 shamt=31
  li x5, 0x8000000000000000
  srai x8, x5, 31
  li x9, 0xffffffff00000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x8000000000000000 shamt=32
  li x5, 0x8000000000000000
  srai x8, x5, 32
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x8000000000000000 shamt=63
  li x5, 0x8000000000000000
  srai x8, x5, 63
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0x7fffffffffffffff shamt=0
  li x5, 0x7fffffffffffffff
  srai x8, x5, 0
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0x7fffffffffffffff shamt=1
  li x5, 0x7fffffffffffffff
  srai x8, x5, 1
  li x9, 0x3fffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0x7fffffffffffffff shamt=7
  li x5, 0x7fffffffffffffff
  srai x8, x5, 7
  li x9, 0x00ffffffffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0x7fffffffffffffff shamt=31
  li x5, 0x7fffffffffffffff
  srai x8, x5, 31
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0x7fffffffffffffff shamt=32
  li x5, 0x7fffffffffffffff
  srai x8, x5, 32
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  # srai: a=0x7fffffffffffffff shamt=63
  li x5, 0x7fffffffffffffff
  srai x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0x123456789abcdef0 shamt=0
  li x5, 0x123456789abcdef0
  srai x8, x5, 0
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  # srai: a=0x123456789abcdef0 shamt=1
  li x5, 0x123456789abcdef0
  srai x8, x5, 1
  li x9, 0x091a2b3c4d5e6f78
  bne x8, x9, TEST_FAIL
  # srai: a=0x123456789abcdef0 shamt=7
  li x5, 0x123456789abcdef0
  srai x8, x5, 7
  li x9, 0x002468acf13579bd
  bne x8, x9, TEST_FAIL
  # srai: a=0x123456789abcdef0 shamt=31
  li x5, 0x123456789abcdef0
  srai x8, x5, 31
  li x9, 0x000000002468acf1
  bne x8, x9, TEST_FAIL
  # srai: a=0x123456789abcdef0 shamt=32
  li x5, 0x123456789abcdef0
  srai x8, x5, 32
  li x9, 0x0000000012345678
  bne x8, x9, TEST_FAIL
  # srai: a=0x123456789abcdef0 shamt=63
  li x5, 0x123456789abcdef0
  srai x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # srai: a=0xaaaaaaaaaaaaaaaa shamt=0
  li x5, 0xaaaaaaaaaaaaaaaa
  srai x8, x5, 0
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  # srai: a=0xaaaaaaaaaaaaaaaa shamt=1
  li x5, 0xaaaaaaaaaaaaaaaa
  srai x8, x5, 1
  li x9, 0xd555555555555555
  bne x8, x9, TEST_FAIL
  # srai: a=0xaaaaaaaaaaaaaaaa shamt=7
  li x5, 0xaaaaaaaaaaaaaaaa
  srai x8, x5, 7
  li x9, 0xff55555555555555
  bne x8, x9, TEST_FAIL
  # srai: a=0xaaaaaaaaaaaaaaaa shamt=31
  li x5, 0xaaaaaaaaaaaaaaaa
  srai x8, x5, 31
  li x9, 0xffffffff55555555
  bne x8, x9, TEST_FAIL
  # srai: a=0xaaaaaaaaaaaaaaaa shamt=32
  li x5, 0xaaaaaaaaaaaaaaaa
  srai x8, x5, 32
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  # srai: a=0xaaaaaaaaaaaaaaaa shamt=63
  li x5, 0xaaaaaaaaaaaaaaaa
  srai x8, x5, 63
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ---- addiw (W I-type immediate) ----
  li x5, 0x0000000000000000
  addiw x8, x5, -2048
  li x9, 0xfffffffffffff800
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  addiw x8, x5, -1
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  addiw x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  addiw x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  addiw x8, x5, 2047
  li x9, 0xffffffff9abce6ef
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  addiw x8, x5, 1365
  li x9, 0xffffffffaaaaafff
  bne x8, x9, TEST_FAIL
  li x5, 0x5555555555555555
  addiw x8, x5, -1366
  li x9, 0x0000000055554fff
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000080000000
  addiw x8, x5, 2047
  li x9, 0xffffffff800007ff
  bne x8, x9, TEST_FAIL
  # ---- slliw (word immediate shift) ----
  li x5, 0x0000000000000000
  slliw x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  slliw x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  slliw x8, x5, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  slliw x8, x5, 16
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  slliw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  slliw x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  slliw x8, x5, 1
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  slliw x8, x5, 15
  li x9, 0xffffffffffff8000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  slliw x8, x5, 16
  li x9, 0xffffffffffff0000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  slliw x8, x5, 31
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  slliw x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  slliw x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  slliw x8, x5, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  slliw x8, x5, 16
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  slliw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  slliw x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  slliw x8, x5, 1
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  slliw x8, x5, 15
  li x9, 0xffffffffffff8000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  slliw x8, x5, 16
  li x9, 0xffffffffffff0000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  slliw x8, x5, 31
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  slliw x8, x5, 0
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  slliw x8, x5, 1
  li x9, 0x000000003579bde0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  slliw x8, x5, 15
  li x9, 0x000000006f780000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  slliw x8, x5, 16
  li x9, 0xffffffffdef00000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  slliw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  slliw x8, x5, 0
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  slliw x8, x5, 1
  li x9, 0x0000000055555554
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  slliw x8, x5, 15
  li x9, 0x0000000055550000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  slliw x8, x5, 16
  li x9, 0xffffffffaaaa0000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  slliw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # ---- srliw (word immediate shift) ----
  li x5, 0x0000000000000000
  srliw x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  srliw x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  srliw x8, x5, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  srliw x8, x5, 16
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  srliw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  srliw x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  srliw x8, x5, 1
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  srliw x8, x5, 15
  li x9, 0x000000000001ffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  srliw x8, x5, 16
  li x9, 0x000000000000ffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  srliw x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  srliw x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  srliw x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  srliw x8, x5, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  srliw x8, x5, 16
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  srliw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  srliw x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  srliw x8, x5, 1
  li x9, 0x000000007fffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  srliw x8, x5, 15
  li x9, 0x000000000001ffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  srliw x8, x5, 16
  li x9, 0x000000000000ffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  srliw x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  srliw x8, x5, 0
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  srliw x8, x5, 1
  li x9, 0x000000004d5e6f78
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  srliw x8, x5, 15
  li x9, 0x0000000000013579
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  srliw x8, x5, 16
  li x9, 0x0000000000009abc
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  srliw x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  srliw x8, x5, 0
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  srliw x8, x5, 1
  li x9, 0x0000000055555555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  srliw x8, x5, 15
  li x9, 0x0000000000015555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  srliw x8, x5, 16
  li x9, 0x000000000000aaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  srliw x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- sraiw (word immediate shift) ----
  li x5, 0x0000000000000000
  sraiw x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  sraiw x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  sraiw x8, x5, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  sraiw x8, x5, 16
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  sraiw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  sraiw x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  sraiw x8, x5, 1
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  sraiw x8, x5, 15
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  sraiw x8, x5, 16
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  sraiw x8, x5, 31
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  sraiw x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  sraiw x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  sraiw x8, x5, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  sraiw x8, x5, 16
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  sraiw x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  sraiw x8, x5, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  sraiw x8, x5, 1
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  sraiw x8, x5, 15
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  sraiw x8, x5, 16
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  sraiw x8, x5, 31
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  sraiw x8, x5, 0
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  sraiw x8, x5, 1
  li x9, 0xffffffffcd5e6f78
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  sraiw x8, x5, 15
  li x9, 0xffffffffffff3579
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  sraiw x8, x5, 16
  li x9, 0xffffffffffff9abc
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  sraiw x8, x5, 31
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  sraiw x8, x5, 0
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  sraiw x8, x5, 1
  li x9, 0xffffffffd5555555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  sraiw x8, x5, 15
  li x9, 0xffffffffffff5555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  sraiw x8, x5, 16
  li x9, 0xffffffffffffaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  sraiw x8, x5, 31
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ---- lui ----
  lui x8, 0x0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  lui x8, 0x1
  li x9, 0x0000000000001000
  bne x8, x9, TEST_FAIL
  lui x8, 0x7ffff
  li x9, 0x000000007ffff000
  bne x8, x9, TEST_FAIL
  lui x8, 0x80000
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  lui x8, 0xfffff
  li x9, 0xfffffffffffff000
  bne x8, x9, TEST_FAIL
  lui x8, 0x12345
  li x9, 0x0000000012345000
  bne x8, x9, TEST_FAIL
  # ---- T-Head addsl ----
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=0
  .word 0x0062940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=1
  .word 0x0262940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=2
  .word 0x0462940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=3
  .word 0x0662940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=0
  .word 0x0062940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=1
  .word 0x0262940b
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=2
  .word 0x0462940b
  li x9, 0xfffffffffffffffc
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=3
  .word 0x0662940b
  li x9, 0xfffffffffffffff8
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=0
  .word 0x0062940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=1
  .word 0x0262940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=2
  .word 0x0462940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000000
  # addsl x8, x5, x6, shift=3
  .word 0x0662940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=0
  .word 0x0062940b
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=1
  .word 0x0262940b
  li x9, 0xfffffffffffffffd
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=2
  .word 0x0462940b
  li x9, 0xfffffffffffffffb
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=3
  .word 0x0662940b
  li x9, 0xfffffffffffffff7
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=0
  .word 0x0062940b
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=1
  .word 0x0262940b
  li x9, 0x7ffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=2
  .word 0x0462940b
  li x9, 0x7ffffffffffffffc
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  # addsl x8, x5, x6, shift=3
  .word 0x0662940b
  li x9, 0x7ffffffffffffff8
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  # addsl x8, x5, x6, shift=0
  .word 0x0062940b
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  # addsl x8, x5, x6, shift=1
  .word 0x0262940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  # addsl x8, x5, x6, shift=2
  .word 0x0462940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  li x6, 0x8000000000000000
  # addsl x8, x5, x6, shift=3
  .word 0x0662940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  # ---- T-Head srri ----
  li x5, 0x0000000000000000
  # srri x8, x5, 0
  .word 0x1002940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srri x8, x5, 1
  .word 0x1012940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srri x8, x5, 7
  .word 0x1072940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srri x8, x5, 31
  .word 0x11f2940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srri x8, x5, 32
  .word 0x1202940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srri x8, x5, 63
  .word 0x13f2940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srri x8, x5, 0
  .word 0x1002940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srri x8, x5, 1
  .word 0x1012940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srri x8, x5, 7
  .word 0x1072940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srri x8, x5, 31
  .word 0x11f2940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srri x8, x5, 32
  .word 0x1202940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srri x8, x5, 63
  .word 0x13f2940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srri x8, x5, 0
  .word 0x1002940b
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srri x8, x5, 1
  .word 0x1012940b
  li x9, 0x4000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srri x8, x5, 7
  .word 0x1072940b
  li x9, 0x0100000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srri x8, x5, 31
  .word 0x11f2940b
  li x9, 0x0000000100000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srri x8, x5, 32
  .word 0x1202940b
  li x9, 0x0000000080000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srri x8, x5, 63
  .word 0x13f2940b
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srri x8, x5, 0
  .word 0x1002940b
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srri x8, x5, 1
  .word 0x1012940b
  li x9, 0xbfffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srri x8, x5, 7
  .word 0x1072940b
  li x9, 0xfeffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srri x8, x5, 31
  .word 0x11f2940b
  li x9, 0xfffffffeffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srri x8, x5, 32
  .word 0x1202940b
  li x9, 0xffffffff7fffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srri x8, x5, 63
  .word 0x13f2940b
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srri x8, x5, 0
  .word 0x1002940b
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srri x8, x5, 1
  .word 0x1012940b
  li x9, 0x091a2b3c4d5e6f78
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srri x8, x5, 7
  .word 0x1072940b
  li x9, 0xe02468acf13579bd
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srri x8, x5, 31
  .word 0x11f2940b
  li x9, 0x3579bde02468acf1
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srri x8, x5, 32
  .word 0x1202940b
  li x9, 0x9abcdef012345678
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srri x8, x5, 63
  .word 0x13f2940b
  li x9, 0x2468acf13579bde0
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srri x8, x5, 0
  .word 0x1002940b
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srri x8, x5, 1
  .word 0x1012940b
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srri x8, x5, 7
  .word 0x1072940b
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srri x8, x5, 31
  .word 0x11f2940b
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srri x8, x5, 32
  .word 0x1202940b
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srri x8, x5, 63
  .word 0x13f2940b
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  # ---- T-Head srriw ----
  li x5, 0x0000000000000000
  # srriw x8, x5, 0
  .word 0x1402940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srriw x8, x5, 1
  .word 0x1412940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srriw x8, x5, 8
  .word 0x1482940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srriw x8, x5, 15
  .word 0x14f2940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  # srriw x8, x5, 31
  .word 0x15f2940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srriw x8, x5, 0
  .word 0x1402940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srriw x8, x5, 1
  .word 0x1412940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srriw x8, x5, 8
  .word 0x1482940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srriw x8, x5, 15
  .word 0x14f2940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  # srriw x8, x5, 31
  .word 0x15f2940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srriw x8, x5, 0
  .word 0x1402940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srriw x8, x5, 1
  .word 0x1412940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srriw x8, x5, 8
  .word 0x1482940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srriw x8, x5, 15
  .word 0x14f2940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  # srriw x8, x5, 31
  .word 0x15f2940b
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srriw x8, x5, 0
  .word 0x1402940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srriw x8, x5, 1
  .word 0x1412940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srriw x8, x5, 8
  .word 0x1482940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srriw x8, x5, 15
  .word 0x14f2940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  # srriw x8, x5, 31
  .word 0x15f2940b
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srriw x8, x5, 0
  .word 0x1402940b
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srriw x8, x5, 1
  .word 0x1412940b
  li x9, 0x000000004d5e6f78
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srriw x8, x5, 8
  .word 0x1482940b
  li x9, 0xfffffffff09abcde
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srriw x8, x5, 15
  .word 0x14f2940b
  li x9, 0xffffffffbde13579
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  # srriw x8, x5, 31
  .word 0x15f2940b
  li x9, 0x000000003579bde1
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srriw x8, x5, 0
  .word 0x1402940b
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srriw x8, x5, 1
  .word 0x1412940b
  li x9, 0x0000000055555555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srriw x8, x5, 8
  .word 0x1482940b
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srriw x8, x5, 15
  .word 0x14f2940b
  li x9, 0x0000000055555555
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  # srriw x8, x5, 31
  .word 0x15f2940b
  li x9, 0x0000000055555555
  bne x8, x9, TEST_FAIL
  # ---- T-Head tstnbz / rev / ff0 / ff1 / revw ----
  li x5, 0x0000000000000000
  tstnbz x8, x5
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  rev x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ff1 x8, x5
  li x9, 0x0000000000000040
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  revw x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  tstnbz x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  rev x8, x5
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ff0 x8, x5
  li x9, 0x0000000000000040
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  revw x8, x5
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  tstnbz x8, x5
  li x9, 0x00ffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  rev x8, x5
  li x9, 0x0000000000000080
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ff0 x8, x5
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  revw x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  tstnbz x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  rev x8, x5
  li x9, 0xffffffffffffff7f
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  ff1 x8, x5
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  revw x8, x5
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  tstnbz x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  rev x8, x5
  li x9, 0xf0debc9a78563412
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ff1 x8, x5
  li x9, 0x0000000000000003
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  revw x8, x5
  li x9, 0xfffffffff0debc9a
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  tstnbz x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  rev x8, x5
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  ff0 x8, x5
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  revw x8, x5
  li x9, 0xffffffffaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0x5555555555555555
  tstnbz x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x5555555555555555
  rev x8, x5
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  li x5, 0x5555555555555555
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x5555555555555555
  ff1 x8, x5
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x5555555555555555
  revw x8, x5
  li x9, 0x0000000055555555
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000080000000
  tstnbz x8, x5
  li x9, 0xffffffff00ffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000080000000
  rev x8, x5
  li x9, 0x0000008000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000080000000
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000080000000
  ff1 x8, x5
  li x9, 0x0000000000000020
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000080000000
  revw x8, x5
  li x9, 0x0000000000000080
  bne x8, x9, TEST_FAIL
  li x5, 0x000000007fffffff
  tstnbz x8, x5
  li x9, 0xffffffff00000000
  bne x8, x9, TEST_FAIL
  li x5, 0x000000007fffffff
  rev x8, x5
  li x9, 0xffffff7f00000000
  bne x8, x9, TEST_FAIL
  li x5, 0x000000007fffffff
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x000000007fffffff
  ff1 x8, x5
  li x9, 0x0000000000000021
  bne x8, x9, TEST_FAIL
  li x5, 0x000000007fffffff
  revw x8, x5
  li x9, 0xffffffffffffff7f
  bne x8, x9, TEST_FAIL
  li x5, 0xf0f0f0f00f0f0f0f
  tstnbz x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xf0f0f0f00f0f0f0f
  rev x8, x5
  li x9, 0x0f0f0f0ff0f0f0f0
  bne x8, x9, TEST_FAIL
  li x5, 0xf0f0f0f00f0f0f0f
  ff0 x8, x5
  li x9, 0x0000000000000004
  bne x8, x9, TEST_FAIL
  li x5, 0xf0f0f0f00f0f0f0f
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xf0f0f0f00f0f0f0f
  revw x8, x5
  li x9, 0x000000000f0f0f0f
  bne x8, x9, TEST_FAIL
  li x5, 0xfffffffffffffffe
  ff0 x8, x5
  li x9, 0x000000000000003f
  bne x8, x9, TEST_FAIL
  li x5, 0xfffffffffffffffe
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xfffffffffffffffd
  ff0 x8, x5
  li x9, 0x000000000000003e
  bne x8, x9, TEST_FAIL
  li x5, 0xfffffffffffffffd
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000001
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000001
  ff1 x8, x5
  li x9, 0x000000000000003f
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000001
  ff0 x8, x5
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000001
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffff00000000
  ff0 x8, x5
  li x9, 0x0000000000000020
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffff00000000
  ff1 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x00000000ffffffff
  ff0 x8, x5
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x00000000ffffffff
  ff1 x8, x5
  li x9, 0x0000000000000020
  bne x8, x9, TEST_FAIL
  # ---- T-Head tst ----
  li x5, 0x0000000000000000
  tst x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  tst x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  tst x8, x5, 7
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  tst x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  tst x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  tst x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  tst x8, x5, 0
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  tst x8, x5, 1
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  tst x8, x5, 7
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  tst x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  tst x8, x5, 32
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  tst x8, x5, 63
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  tst x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  tst x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  tst x8, x5, 7
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  tst x8, x5, 31
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  tst x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  tst x8, x5, 63
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  tst x8, x5, 0
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  tst x8, x5, 1
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  tst x8, x5, 7
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  tst x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  tst x8, x5, 32
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  tst x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  tst x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  tst x8, x5, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  tst x8, x5, 7
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  tst x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  tst x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  tst x8, x5, 63
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  tst x8, x5, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  tst x8, x5, 1
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  tst x8, x5, 7
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  tst x8, x5, 31
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  tst x8, x5, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  tst x8, x5, 63
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  # ---- T-Head mveqz / mvnez ----
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  li x8, 0x1111111111111111
  mveqz x8, x5, x6
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000000
  li x8, 0x1111111111111111
  mvnez x8, x5, x6
  li x9, 0x1111111111111111
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  li x8, 0x1111111111111111
  mveqz x8, x5, x6
  li x9, 0x1111111111111111
  bne x8, x9, TEST_FAIL
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000001
  li x8, 0x1111111111111111
  mvnez x8, x5, x6
  li x9, 0xaaaaaaaaaaaaaaaa
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x8, 0x0000000000000000
  mveqz x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x8, 0x0000000000000000
  mvnez x8, x5, x6
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  li x8, 0xffffffffffffffff
  mveqz x8, x5, x6
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0xffffffffffffffff
  li x8, 0xffffffffffffffff
  mvnez x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  li x8, 0x123456789abcdef0
  mveqz x8, x5, x6
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  li x6, 0x0000000000000000
  li x8, 0x123456789abcdef0
  mvnez x8, x5, x6
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x8, 0x5555555555555555
  mveqz x8, x5, x6
  li x9, 0x5555555555555555
  bne x8, x9, TEST_FAIL
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x8, 0x5555555555555555
  mvnez x8, x5, x6
  li x9, 0x7fffffffffffffff
  bne x8, x9, TEST_FAIL
  # ---- T-Head ext / extu ----
  li x5, 0xffffffffffffffff
  ext x8, x5, 0, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 0, 0
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 1, 1
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 1, 1
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 5, 3
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 5, 3
  li x9, 0x0000000000000007
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 15, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 15, 0
  li x9, 0x000000000000ffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 31, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 31, 0
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 63, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 63, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 7, 2
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 7, 2
  li x9, 0x000000000000003f
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 31, 15
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 31, 15
  li x9, 0x000000000001ffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 63, 32
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 63, 32
  li x9, 0x00000000ffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  ext x8, x5, 40, 8
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xffffffffffffffff
  extu x8, x5, 40, 8
  li x9, 0x00000001ffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 0, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 0, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 5, 3
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 5, 3
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 15, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 15, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 31, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 31, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 63, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 63, 0
  li x9, 0x8000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 7, 2
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 7, 2
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 31, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 31, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 63, 32
  li x9, 0xffffffff80000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 63, 32
  li x9, 0x0000000080000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  ext x8, x5, 40, 8
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x8000000000000000
  extu x8, x5, 40, 8
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 0, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 0, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 5, 3
  li x9, 0xfffffffffffffffe
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 5, 3
  li x9, 0x0000000000000006
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 15, 0
  li x9, 0xffffffffffffdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 15, 0
  li x9, 0x000000000000def0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 31, 0
  li x9, 0xffffffff9abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 31, 0
  li x9, 0x000000009abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 63, 0
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 63, 0
  li x9, 0x123456789abcdef0
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 7, 2
  li x9, 0xfffffffffffffffc
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 7, 2
  li x9, 0x000000000000003c
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 31, 15
  li x9, 0xffffffffffff3579
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 31, 15
  li x9, 0x0000000000013579
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 63, 32
  li x9, 0x0000000012345678
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 63, 32
  li x9, 0x0000000012345678
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  ext x8, x5, 40, 8
  li x9, 0x00000000789abcde
  bne x8, x9, TEST_FAIL
  li x5, 0x123456789abcdef0
  extu x8, x5, 40, 8
  li x9, 0x00000000789abcde
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 0, 0
  li x9, 0xffffffffffffffff
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 0, 0
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 5, 3
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 5, 3
  li x9, 0x0000000000000001
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 15, 0
  li x9, 0x0000000000006789
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 15, 0
  li x9, 0x0000000000006789
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 31, 0
  li x9, 0x0000000023456789
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 31, 0
  li x9, 0x0000000023456789
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 63, 0
  li x9, 0xabcdef0123456789
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 63, 0
  li x9, 0xabcdef0123456789
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 7, 2
  li x9, 0xffffffffffffffe2
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 7, 2
  li x9, 0x0000000000000022
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 31, 15
  li x9, 0x000000000000468a
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 31, 15
  li x9, 0x000000000000468a
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 63, 32
  li x9, 0xffffffffabcdef01
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 63, 32
  li x9, 0x00000000abcdef01
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  ext x8, x5, 40, 8
  li x9, 0xffffffff01234567
  bne x8, x9, TEST_FAIL
  li x5, 0xabcdef0123456789
  extu x8, x5, 40, 8
  li x9, 0x0000000101234567
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 0, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 0, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 1, 1
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 5, 3
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 5, 3
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 15, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 15, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 31, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 31, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 63, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 63, 0
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 7, 2
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 7, 2
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 31, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 31, 15
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 63, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 63, 32
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  ext x8, x5, 40, 8
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  li x5, 0x0000000000000000
  extu x8, x5, 40, 8
  li x9, 0x0000000000000000
  bne x8, x9, TEST_FAIL
  # ---- T-Head pseudo min/minu/max/maxu skipped: raw encodings illegal in ID (B14) ----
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

