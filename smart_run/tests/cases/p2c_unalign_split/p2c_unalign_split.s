# Pass 2c directed test: misaligned load/store split halves through LSIQ.
#
# Exercises contract INTEGRATION4 §7 "misaligned split halves": dense
# misaligned load/store sequences crossing word (4B), dword (8B) and page
# (4KB) boundaries.  Both halves of each split access are transported through
# the LSIQ pipe3/pipe4 paths; pairing counters/assertions must stay 0 errors
# and architectural results must match.
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI
  la x5, ua_buf

  # ---- zero the 128-byte buffer ----
  li x6, 16
  mv x7, x5
zero_loop:
  sd x0, 0(x7)
  addi x7, x7, 8
  addi x6, x6, -1
  bnez x6, zero_loop

  # ---- misaligned sd/ld roundtrip at offsets 1..7 ----
  li x8, 0x1122334455667788
  li x9, 0x99AABBCCDDEEFF00
  sd x8, 1(x5)
  ld x11, 1(x5)
  bne x11, x8, TEST_FAIL
  sd x9, 2(x5)
  ld x11, 2(x5)
  bne x11, x9, TEST_FAIL
  sd x8, 3(x5)
  ld x11, 3(x5)
  bne x11, x8, TEST_FAIL
  sd x9, 4(x5)
  ld x11, 4(x5)
  bne x11, x9, TEST_FAIL
  sd x8, 5(x5)
  ld x11, 5(x5)
  bne x11, x8, TEST_FAIL
  sd x9, 6(x5)
  ld x11, 6(x5)
  bne x11, x9, TEST_FAIL
  sd x8, 7(x5)
  ld x11, 7(x5)
  bne x11, x8, TEST_FAIL

  # ---- misaligned sw/lw at offset 2 crossing word boundary ----
  li x8, 0x01020304
  sw x8, 0(x5)
  li x8, 0x11121314
  sw x8, 4(x5)
  li x8, 0x21222324
  sw x8, 8(x5)
  li x8, 0x31323334
  sw x8, 12(x5)
  li x9, 0x2ABBCCDD
  sw x9, 2(x5)                  # bytes 2..5, crosses word boundary
  lw x11, 2(x5)
  bne x11, x9, TEST_FAIL
  # aligned words after overwrite:
  lwu x11, 0(x5)
  li x12, 0xCCDD0304
  bne x11, x12, TEST_FAIL
  lwu x11, 4(x5)
  li x12, 0x11122ABB
  bne x11, x12, TEST_FAIL

  # ---- dense misaligned hammer loop (rotating offsets) ----
  la x5, ua_buf
  addi x5, x5, 64
  li x8, 0x0000000001010101
  li x6, 16
ua_loop:
  sw x8, 1(x5)
  lw x11, 1(x5)
  bne x11, x8, TEST_FAIL
  sw x8, 2(x5)
  lw x11, 2(x5)
  bne x11, x8, TEST_FAIL
  sw x8, 3(x5)
  lw x11, 3(x5)
  bne x11, x8, TEST_FAIL
  sd x8, 5(x5)
  ld x11, 5(x5)
  bne x11, x8, TEST_FAIL
  sd x8, 7(x5)
  ld x11, 7(x5)
  bne x11, x8, TEST_FAIL
  sd x8, 1(x5)
  ld x11, 2(x5)
  addi x6, x6, -1
  bnez x6, ua_loop

  # ---- page-crossing misaligned accesses ----
  la x5, pg_buf
  li x8, 0xDEADBEEFCAFEF00D
  sd x8, 0(x5)
  li x13, 4088
  add x14, x5, x13
  sd x8, 0(x14)
  ld x11, 0(x14)
  bne x11, x8, TEST_FAIL
  li x9, 0x0102030405060708
  li x13, 4095
  add x14, x5, x13
  sd x9, 0(x14)                 # 1 byte in page 0, 7 bytes in page 1
  ld x11, 0(x14)
  bne x11, x9, TEST_FAIL
  li x13, 4093
  add x14, x5, x13
  sw x9, 0(x14)                 # crosses page boundary
  lw x11, 0(x14)
  li x12, 0x05060708
  bne x11, x12, TEST_FAIL
  li x13, 4097
  add x14, x5, x13
  sw x9, 0(x14)                 # crosses page boundary
  lw x11, 0(x14)
  bne x11, x12, TEST_FAIL
  li x13, 4096
  add x14, x5, x13
  sd x9, 0(x14)
  ld x11, 0(x14)
  bne x11, x9, TEST_FAIL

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
ua_buf:
  .space 256
.align 12
pg_buf:
  .space 8192
