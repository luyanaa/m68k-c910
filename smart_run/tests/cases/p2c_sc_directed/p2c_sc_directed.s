# Pass 2c directed test: SC/LR writeback success and failure paths.
#
# Exercises contract INTEGRATION4 §7 "SC success/failure writeback (incl.
# tag path)" and §8/§8b system-level SC coverage:
#   A. SC success path (lr.w/sc.w, lr.d/sc.d) with architectural result checks
#   B. SC failure via intervening store to the reserved address
#   C. SC failure via different address (reservation mismatch)
#   D. SC failure via intervening AMO store
#   E. high-volume success loop (sweeps rename physical preg tags on pipe4)
#   F. high-volume failure loop (sweeps failure writeback path / tags)
# Self-checking single-hart RV64 test (TEST_EXIT/TEST_FAIL markers).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI
  la x5, sc_buf

  # ---------------- A1: lr.w / sc.w success ----------------
  sd x0, 0(x5)
  lr.w x7, (x5)
  li x8, 0x000000002AAA5555
  sc.w x9, x8, (x5)
  bnez x9, TEST_FAIL          # success => rd == 0
  lw x10, 0(x5)
  bne x10, x8, TEST_FAIL

  # ---------------- A2: lr.d / sc.d success ----------------
  sd x0, 8(x5)
  lr.d x7, (x5)
  li x8, 0x123456789ABCDEF0
  sc.d x9, x8, (x5)
  bnez x9, TEST_FAIL
  ld x10, 0(x5)
  bne x10, x8, TEST_FAIL

  # ---------------- B: failure via reservation loss (second LR) ---------
  # A later LR replaces the reservation; SC to the old address must fail.
  la x21, sc_buf
  li x8, 0x0000000011112222
  sw x8, 0(x21)
  addi x23, x21, 8
  li x14, 0x0000000022223333
  sw x14, 0(x23)
  lr.w x7, (x21)
  lr.w x7, (x23)                # reservation replaced with B
  li x12, 0x0000000033334444
  sc.w x9, x12, (x21)           # SC to A -> fail
  beqz x9, TEST_FAIL
  lw x10, 0(x21)
  bne x10, x8, TEST_FAIL

  # ---------------- C: failure via mismatched address ----------------
  addi x22, x21, 64
  li x14, 0x0000000077778888
  sw x14, 0(x22)
  lr.w x7, (x21)
  li x12, 0x000000009999AAAA
  sc.w x9, x12, (x22)           # SC to different address -> fail
  beqz x9, TEST_FAIL
  lw x10, 0(x22)
  bne x10, x14, TEST_FAIL

  # ---------------- D: failure via intervening AMO store ----------------
  lr.w x7, (x21)
  li x15, 1
  amoadd.w x16, x15, (x21)      # intervening atomic store
  li x12, 0x00000000BBBBCCCC
  sc.w x9, x12, (x21)
  beqz x9, TEST_FAIL
  addi x17, x16, 1
  lw x10, 0(x21)
  bne x10, x17, TEST_FAIL       # amoadd wrote old+1; failed SC left it

  # ---------------- E: high-volume SC success loop (tag sweep) --------
  la x21, sc_buf
  sd x0, 0(x21)
  li x6, 32
  li x8, 0x000000004AFEBABE
  li x23, 0
sc_ok_loop:
  lr.w x9, (x21)
  sc.w x10, x8, (x21)
  add x23, x23, x10
  lr.w x11, (x21)
  sc.w x12, x8, (x21)
  add x23, x23, x12
  lr.w x13, (x21)
  sc.w x14, x8, (x21)
  add x23, x23, x14
  lr.w x15, (x21)
  sc.w x16, x8, (x21)
  add x23, x23, x16
  lr.w x17, (x21)
  sc.w x18, x8, (x21)
  add x23, x23, x18
  lr.w x19, (x21)
  sc.w x20, x8, (x21)
  add x23, x23, x20
  lr.w x9, (x21)
  sc.w x11, x8, (x21)
  add x23, x23, x11
  lr.w x10, (x21)
  sc.w x12, x8, (x21)
  add x23, x23, x12
  addi x6, x6, -1
  bnez x6, sc_ok_loop
  bnez x23, TEST_FAIL           # all SC must succeed
  lw x10, 0(x21)
  bne x10, x8, TEST_FAIL

  # ---------------- F: high-volume SC failure loop (tag sweep) --------
  # Intervening atomic store (amoadd 0) clears the local monitor -> fail.
  la x21, sc_buf
  li x12, 0x6C4B5A69
  sw x12, 0(x21)
  li x6, 32
  li x8, 0x4F1E2D3C
  li x15, 0
  li x23, 0
sc_fail_loop:
  lr.w x9, (x21)
  amoadd.w x11, x15, (x21)      # intervening atomic store every iteration
  sc.w x10, x8, (x21)
  beqz x10, TEST_FAIL           # must fail
  addi x23, x23, 1
  addi x6, x6, -1
  bnez x6, sc_fail_loop
  li x11, 32
  bne x23, x11, TEST_FAIL
  lw x10, 0(x21)
  bne x10, x12, TEST_FAIL       # memory keeps intervening store value

  # ---------------- G: SC with rd == x0 (no writeback target) --------
  la x21, sc_buf
  sd x0, 0(x21)
  lr.w x7, (x21)
  li x8, 0x0000000077771111
  sc.w x0, x8, (x21)
  lw x10, 0(x21)
  bne x10, x8, TEST_FAIL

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
sc_buf:
  .space 256
