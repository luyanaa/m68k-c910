# Pass 2b compressed-form coverage test.
# RV64C canonical-collision forms (c.mv, c.li, c.add, c.addi, c.addiw, c.lui, c.addi16sp, c.addi4spn, shifts, logic, c.sub/c.addw) plus fmv.w.x/fmv.d.x, each checked against exact semantics.
# Self-checking RV64 user-mode test: every computation is compared with its
# expected value and branches to TEST_FAIL on mismatch.  TEST_EXIT jumps to
# __exit which writes the PASS magic.  No CSR writes, no traps, no exceptions.
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  # ---- c.mv ----
  li x9, 0x0000000000000000
  c.mv x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x9, 0x123456789abcdef0
  c.mv x8, x9
  li x7, 0x123456789abcdef0
  bne x8, x7, TEST_FAIL
  li x10, 0xffffffffffffffff
  c.mv x8, x10
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x15, 0x8000000000000000
  c.mv x8, x15
  li x7, 0x8000000000000000
  bne x8, x7, TEST_FAIL
  # ---- c.li ----
  c.li x8, -32
  li x7, 0xffffffffffffffe0
  bne x8, x7, TEST_FAIL
  c.li x8, -1
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  c.li x8, 0
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  c.li x8, 1
  li x7, 0x0000000000000001
  bne x8, x7, TEST_FAIL
  c.li x8, 31
  li x7, 0x000000000000001f
  bne x8, x7, TEST_FAIL
  c.li x8, 15
  li x7, 0x000000000000000f
  bne x8, x7, TEST_FAIL
  c.li x8, -16
  li x7, 0xfffffffffffffff0
  bne x8, x7, TEST_FAIL
  c.li x8, 7
  li x7, 0x0000000000000007
  bne x8, x7, TEST_FAIL
  # ---- c.add ----
  li x8, 0x0000000000000000
  li x9, 0x0000000000000000
  c.add x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000001
  li x9, 0xffffffffffffffff
  c.add x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  li x9, 0x0000000000000001
  c.add x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  li x9, 0xffffffffffffffff
  c.add x8, x9
  li x7, 0x7fffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0x123456789abcdef0
  li x9, 0x0f0f0f0f0f0f0f0f
  c.add x8, x9
  li x7, 0x21436587a9cbedff
  bne x8, x7, TEST_FAIL
  li x8, 0xaaaaaaaaaaaaaaaa
  li x9, 0x5555555555555555
  c.add x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  # ---- c.addi ----
  li x8, 0x0000000000000000
  c.addi x8, 1
  li x7, 0x0000000000000001
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000000
  c.addi x8, -32
  li x7, 0xffffffffffffffe0
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.addi x8, 1
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  c.addi x8, 31
  li x7, 0x800000000000001f
  bne x8, x7, TEST_FAIL
  li x8, 0x7fffffffffffffff
  c.addi x8, -1
  li x7, 0x7ffffffffffffffe
  bne x8, x7, TEST_FAIL
  li x8, 0x123456789abcdef0
  c.addi x8, 7
  li x7, 0x123456789abcdef7
  bne x8, x7, TEST_FAIL
  li x8, 0xaaaaaaaaaaaaaaaa
  c.addi x8, -16
  li x7, 0xaaaaaaaaaaaaaa9a
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000005
  c.addi x8, 0
  li x7, 0x0000000000000005
  bne x8, x7, TEST_FAIL
  # ---- c.addiw ----
  li x8, 0x0000000000000000
  c.addiw x8, 1
  li x7, 0x0000000000000001
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000000
  c.addiw x8, -32
  li x7, 0xffffffffffffffe0
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000000
  c.addiw x8, 31
  li x7, 0x000000000000001f
  bne x8, x7, TEST_FAIL
  li x8, 0x000000007fffffff
  c.addiw x8, 1
  li x7, 0xffffffff80000000
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffff80000000
  c.addiw x8, -1
  li x7, 0x000000007fffffff
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000012345678
  c.addiw x8, 21
  li x7, 0x000000001234568d
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.addiw x8, 1
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x123456789abcdef0
  c.addiw x8, 5
  li x7, 0xffffffff9abcdef5
  bne x8, x7, TEST_FAIL
  # ---- c.lui ----
  c.lui x8, 1
  li x7, 0x0000000000001000
  bne x8, x7, TEST_FAIL
  c.lui x8, 31
  li x7, 0x000000000001f000
  bne x8, x7, TEST_FAIL
  c.lui x8, 16
  li x7, 0x0000000000010000
  bne x8, x7, TEST_FAIL
  c.lui x9, 16
  li x7, 0x0000000000010000
  bne x9, x7, TEST_FAIL
  c.lui x5, 21
  li x7, 0x0000000000015000
  bne x5, x7, TEST_FAIL
  # c.lui x8, -1 (imm6=0x3f)
  .half 0x747d
  li x7, 0xfffffffffffff000
  bne x8, x7, TEST_FAIL
  # c.lui x8, -32 (imm6=0x20)
  .half 0x7401
  li x7, 0xfffffffffffe0000
  bne x8, x7, TEST_FAIL
  # c.lui x15, -16 (imm6=0x30)
  .half 0x77c1
  li x7, 0xffffffffffff0000
  bne x15, x7, TEST_FAIL
  # ---- c.addi16sp (save/restore sp) ----
  addi x28, x2, 0
  c.addi16sp x2, -512
  addi x29, x28, -512
  bne x2, x29, TEST_FAIL
  addi x2, x28, 0
  bne x2, x28, TEST_FAIL
  addi x28, x2, 0
  c.addi16sp x2, -32
  addi x29, x28, -32
  bne x2, x29, TEST_FAIL
  addi x2, x28, 0
  bne x2, x28, TEST_FAIL
  addi x28, x2, 0
  c.addi16sp x2, -16
  addi x29, x28, -16
  bne x2, x29, TEST_FAIL
  addi x2, x28, 0
  bne x2, x28, TEST_FAIL
  addi x28, x2, 0
  c.addi16sp x2, 16
  addi x29, x28, 16
  bne x2, x29, TEST_FAIL
  addi x2, x28, 0
  bne x2, x28, TEST_FAIL
  addi x28, x2, 0
  c.addi16sp x2, 32
  addi x29, x28, 32
  bne x2, x29, TEST_FAIL
  addi x2, x28, 0
  bne x2, x28, TEST_FAIL
  addi x28, x2, 0
  c.addi16sp x2, 256
  addi x29, x28, 256
  bne x2, x29, TEST_FAIL
  addi x2, x28, 0
  bne x2, x28, TEST_FAIL
  addi x28, x2, 0
  c.addi16sp x2, 496
  addi x29, x28, 496
  bne x2, x29, TEST_FAIL
  addi x2, x28, 0
  bne x2, x28, TEST_FAIL
  # ---- c.addi4spn (base sp) ----
  addi x28, x2, 0
  c.addi4spn x8, x2, 4
  addi x29, x28, 4
  bne x8, x29, TEST_FAIL
  addi x28, x2, 0
  c.addi4spn x8, x2, 16
  addi x29, x28, 16
  bne x8, x29, TEST_FAIL
  addi x28, x2, 0
  c.addi4spn x9, x2, 64
  addi x29, x28, 64
  bne x9, x29, TEST_FAIL
  addi x28, x2, 0
  c.addi4spn x10, x2, 256
  addi x29, x28, 256
  bne x10, x29, TEST_FAIL
  addi x28, x2, 0
  c.addi4spn x11, x2, 512
  addi x29, x28, 512
  bne x11, x29, TEST_FAIL
  addi x28, x2, 0
  c.addi4spn x12, x2, 1020
  addi x29, x28, 1020
  bne x12, x29, TEST_FAIL
  addi x28, x2, 0
  c.addi4spn x15, x2, 8
  addi x29, x28, 8
  bne x15, x29, TEST_FAIL
  addi x28, x2, 0
  c.addi4spn x8, x2, 672
  addi x29, x28, 672
  bne x8, x29, TEST_FAIL
  # ---- c.slli ----
  li x8, 0x123456789abcdef0
  c.slli x8, 1
  li x7, 0x2468acf13579bde0
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.slli x8, 1
  li x7, 0xfffffffffffffffe
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000001
  c.slli x8, 63
  li x7, 0x8000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  c.slli x8, 1
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xabcdef0123456789
  c.slli x8, 7
  li x7, 0xe6f78091a2b3c480
  bne x8, x7, TEST_FAIL
  li x8, 0x1111111111111111
  c.slli x8, 32
  li x7, 0x1111111100000000
  bne x8, x7, TEST_FAIL
  # ---- c.srli / c.srai ----
  li x8, 0x123456789abcdef0
  c.srli x8, 1
  li x7, 0x091a2b3c4d5e6f78
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.srli x8, 1
  li x7, 0x7fffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000001
  c.srli x8, 63
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  c.srli x8, 1
  li x7, 0x4000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xabcdef0123456789
  c.srli x8, 7
  li x7, 0x01579bde02468acf
  bne x8, x7, TEST_FAIL
  li x8, 0xf0f0f0f0f0f0f0f0
  c.srli x8, 32
  li x7, 0x00000000f0f0f0f0
  bne x8, x7, TEST_FAIL
  li x8, 0x123456789abcdef0
  c.srai x8, 1
  li x7, 0x091a2b3c4d5e6f78
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.srai x8, 1
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0x0000000000000001
  c.srai x8, 63
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  c.srai x8, 1
  li x7, 0xc000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xabcdef0123456789
  c.srai x8, 7
  li x7, 0xff579bde02468acf
  bne x8, x7, TEST_FAIL
  li x8, 0xf0f0f0f0f0f0f0f0
  c.srai x8, 32
  li x7, 0xfffffffff0f0f0f0
  bne x8, x7, TEST_FAIL
  # ---- c.andi ----
  li x8, 0xffffffffffffffff
  c.andi x8, -1
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.andi x8, 0
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.andi x8, 31
  li x7, 0x000000000000001f
  bne x8, x7, TEST_FAIL
  li x8, 0x123456789abcdef0
  c.andi x8, 7
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xabcdef0123456789
  c.andi x8, -32
  li x7, 0xabcdef0123456780
  bne x8, x7, TEST_FAIL
  li x8, 0xaaaaaaaaaaaaaaaa
  c.andi x8, 21
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  c.andi x8, -16
  li x7, 0xfffffffffffffff0
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  c.andi x8, 1
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  # ---- c.sub ----
  li x8, 0xffffffffffffffff
  li x9, 0x123456789abcdef0
  c.sub x8, x9
  li x7, 0xedcba9876543210f
  bne x8, x7, TEST_FAIL
  li x10, 0x7fffffffffffffff
  li x11, 0x5555555555555555
  c.sub x10, x11
  li x7, 0x2aaaaaaaaaaaaaaa
  bne x10, x7, TEST_FAIL
  li x12, 0xaaaaaaaaaaaaaaaa
  li x13, 0x000000007fffffff
  c.sub x12, x13
  li x7, 0xaaaaaaaa2aaaaaab
  bne x12, x7, TEST_FAIL
  li x14, 0x0000000080000000
  li x15, 0x0000000000000000
  c.sub x14, x15
  li x7, 0x0000000080000000
  bne x14, x7, TEST_FAIL
  li x8, 0x0000000000000000
  li x9, 0xffffffffffffffff
  c.sub x8, x9
  li x7, 0x0000000000000001
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  li x9, 0xffffffffffffffff
  c.sub x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  li x9, 0x0000000000000001
  c.sub x8, x9
  li x7, 0x7fffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0x7fffffffffffffff
  li x9, 0xffffffffffffffff
  c.sub x8, x9
  li x7, 0x8000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xaaaaaaaaaaaaaaaa
  li x9, 0x5555555555555555
  c.sub x8, x9
  li x7, 0x5555555555555555
  bne x8, x7, TEST_FAIL
  # ---- c.xor ----
  li x8, 0xffffffffffffffff
  li x9, 0x123456789abcdef0
  c.xor x8, x9
  li x7, 0xedcba9876543210f
  bne x8, x7, TEST_FAIL
  li x10, 0x7fffffffffffffff
  li x11, 0x5555555555555555
  c.xor x10, x11
  li x7, 0x2aaaaaaaaaaaaaaa
  bne x10, x7, TEST_FAIL
  li x12, 0xaaaaaaaaaaaaaaaa
  li x13, 0x000000007fffffff
  c.xor x12, x13
  li x7, 0xaaaaaaaad5555555
  bne x12, x7, TEST_FAIL
  li x14, 0x0000000080000000
  li x15, 0x0000000000000000
  c.xor x14, x15
  li x7, 0x0000000080000000
  bne x14, x7, TEST_FAIL
  li x8, 0x0000000000000000
  li x9, 0xffffffffffffffff
  c.xor x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  li x9, 0xffffffffffffffff
  c.xor x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  li x9, 0x0000000000000001
  c.xor x8, x9
  li x7, 0x8000000000000001
  bne x8, x7, TEST_FAIL
  li x8, 0x7fffffffffffffff
  li x9, 0xffffffffffffffff
  c.xor x8, x9
  li x7, 0x8000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xaaaaaaaaaaaaaaaa
  li x9, 0x5555555555555555
  c.xor x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  # ---- c.or ----
  li x8, 0xffffffffffffffff
  li x9, 0x123456789abcdef0
  c.or x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x10, 0x7fffffffffffffff
  li x11, 0x5555555555555555
  c.or x10, x11
  li x7, 0x7fffffffffffffff
  bne x10, x7, TEST_FAIL
  li x12, 0xaaaaaaaaaaaaaaaa
  li x13, 0x000000007fffffff
  c.or x12, x13
  li x7, 0xaaaaaaaaffffffff
  bne x12, x7, TEST_FAIL
  li x14, 0x0000000080000000
  li x15, 0x0000000000000000
  c.or x14, x15
  li x7, 0x0000000080000000
  bne x14, x7, TEST_FAIL
  li x8, 0x0000000000000000
  li x9, 0xffffffffffffffff
  c.or x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  li x9, 0xffffffffffffffff
  c.or x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  li x9, 0x0000000000000001
  c.or x8, x9
  li x7, 0x8000000000000001
  bne x8, x7, TEST_FAIL
  li x8, 0x7fffffffffffffff
  li x9, 0xffffffffffffffff
  c.or x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0xaaaaaaaaaaaaaaaa
  li x9, 0x5555555555555555
  c.or x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  # ---- c.and ----
  li x8, 0xffffffffffffffff
  li x9, 0x123456789abcdef0
  c.and x8, x9
  li x7, 0x123456789abcdef0
  bne x8, x7, TEST_FAIL
  li x10, 0x7fffffffffffffff
  li x11, 0x5555555555555555
  c.and x10, x11
  li x7, 0x5555555555555555
  bne x10, x7, TEST_FAIL
  li x12, 0xaaaaaaaaaaaaaaaa
  li x13, 0x000000007fffffff
  c.and x12, x13
  li x7, 0x000000002aaaaaaa
  bne x12, x7, TEST_FAIL
  li x14, 0x0000000080000000
  li x15, 0x0000000000000000
  c.and x14, x15
  li x7, 0x0000000000000000
  bne x14, x7, TEST_FAIL
  li x8, 0x0000000000000000
  li x9, 0xffffffffffffffff
  c.and x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0xffffffffffffffff
  li x9, 0xffffffffffffffff
  c.and x8, x9
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0x8000000000000000
  li x9, 0x0000000000000001
  c.and x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x8, 0x7fffffffffffffff
  li x9, 0xffffffffffffffff
  c.and x8, x9
  li x7, 0x7fffffffffffffff
  bne x8, x7, TEST_FAIL
  li x8, 0xaaaaaaaaaaaaaaaa
  li x9, 0x5555555555555555
  c.and x8, x9
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  # ---- c.subw ----
  li x8, 0x000000007fffffff
  li x9, 0x0000000000000001
  c.subw x8, x9
  li x7, 0x000000007ffffffe
  bne x8, x7, TEST_FAIL
  li x10, 0xffffffff80000000
  li x11, 0x0000000000000001
  c.subw x10, x11
  li x7, 0x000000007fffffff
  bne x10, x7, TEST_FAIL
  li x12, 0x0000000012345678
  li x13, 0xfffffffffedcba98
  c.subw x12, x13
  li x7, 0x0000000013579be0
  bne x12, x7, TEST_FAIL
  li x14, 0xffffffffffffffff
  li x15, 0xffffffffffffffff
  c.subw x14, x15
  li x7, 0x0000000000000000
  bne x14, x7, TEST_FAIL
  li x8, 0x123456789abcdef0
  li x9, 0x0f0f0f0f0f0f0f0f
  c.subw x8, x9
  li x7, 0xffffffff8badcfe1
  bne x8, x7, TEST_FAIL
  li x10, 0xffffffff80000000
  li x11, 0xffffffff80000000
  c.subw x10, x11
  li x7, 0x0000000000000000
  bne x10, x7, TEST_FAIL
  # ---- c.addw ----
  li x8, 0x000000007fffffff
  li x9, 0x0000000000000001
  c.addw x8, x9
  li x7, 0xffffffff80000000
  bne x8, x7, TEST_FAIL
  li x10, 0xffffffff80000000
  li x11, 0x0000000000000001
  c.addw x10, x11
  li x7, 0xffffffff80000001
  bne x10, x7, TEST_FAIL
  li x12, 0x0000000012345678
  li x13, 0xfffffffffedcba98
  c.addw x12, x13
  li x7, 0x0000000011111110
  bne x12, x7, TEST_FAIL
  li x14, 0xffffffffffffffff
  li x15, 0xffffffffffffffff
  c.addw x14, x15
  li x7, 0xfffffffffffffffe
  bne x14, x7, TEST_FAIL
  li x8, 0x123456789abcdef0
  li x9, 0x0f0f0f0f0f0f0f0f
  c.addw x8, x9
  li x7, 0xffffffffa9cbedff
  bne x8, x7, TEST_FAIL
  li x10, 0xffffffff80000000
  li x11, 0xffffffff80000000
  c.addw x10, x11
  li x7, 0x0000000000000000
  bne x10, x7, TEST_FAIL
  # ---- fmv.w.x / fmv.d.x round-trips ----
  li x5, 0x0000000000000000
  fmv.w.x f10, x5
  fmv.x.w x8, f10
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x5, 0x00000000ffffffff
  fmv.w.x f10, x5
  fmv.x.w x8, f10
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x5, 0x0000000080000000
  fmv.w.x f10, x5
  fmv.x.w x8, f10
  li x7, 0xffffffff80000000
  bne x8, x7, TEST_FAIL
  li x5, 0x000000007fffffff
  fmv.w.x f10, x5
  fmv.x.w x8, f10
  li x7, 0x000000007fffffff
  bne x8, x7, TEST_FAIL
  li x5, 0x0000000012345678
  fmv.w.x f10, x5
  fmv.x.w x8, f10
  li x7, 0x0000000012345678
  bne x8, x7, TEST_FAIL
  li x5, 0x00000000deadbeef
  fmv.w.x f10, x5
  fmv.x.w x8, f10
  li x7, 0xffffffffdeadbeef
  bne x8, x7, TEST_FAIL
  li x5, 0x0000000000000000
  fmv.d.x f10, x5
  fmv.x.d x8, f10
  li x7, 0x0000000000000000
  bne x8, x7, TEST_FAIL
  li x5, 0xffffffffffffffff
  fmv.d.x f10, x5
  fmv.x.d x8, f10
  li x7, 0xffffffffffffffff
  bne x8, x7, TEST_FAIL
  li x5, 0x8000000000000000
  fmv.d.x f10, x5
  fmv.x.d x8, f10
  li x7, 0x8000000000000000
  bne x8, x7, TEST_FAIL
  li x5, 0x123456789abcdef0
  fmv.d.x f10, x5
  fmv.x.d x8, f10
  li x7, 0x123456789abcdef0
  bne x8, x7, TEST_FAIL
  li x5, 0x0f0f0f0f0f0f0f0f
  fmv.d.x f10, x5
  fmv.x.d x8, f10
  li x7, 0x0f0f0f0f0f0f0f0f
  bne x8, x7, TEST_FAIL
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

