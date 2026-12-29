# Pass 2b dynamic-load-balance (DLB) pressure test.
# Bursts of independent aiq01-class ALU ops in varying lengths, skewed by pipe0-only DIV and pipe1-only MUL/MUL-ACC traffic.
# Self-checking RV64 user-mode test: every computation is compared with its
# expected value and branches to TEST_FAIL on mismatch.  TEST_EXIT jumps to
# __exit which writes the PASS magic.  No CSR writes, no traps, no exceptions.
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  # ---- initialize independent accumulator registers ----
  li x8, 0x133557799bbddff1
  li x9, 0x266aaef3377bbfe2
  li x10, 0x4bd25ae169f078c3
  li x11, 0x95a6b7c0d1e2f384
  li x12, 0x2640628caec8ea05
  li x13, 0x1432507e9cbad8f6
  li x14, 0x236fabf6327ebae7
  li x15, 0x40d951ea62fb73c8
  li x16, 0x98abbacddceffe89
  li x17, 0x294f6d83a1c7e50a
  li x18, 0x193f5d7391b7d5fb
  li x19, 0x2864a0fd3975b1ec
  li x20, 0x45dc54ef67fe76cd
  li x21, 0x9facbdcadbe8f98e
  li x22, 0x2c4a6886a4c2e00f
  li x23, 0x022446688aaccee0
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  # x5=0x123456789abcdef0 x6=0x0f0f0f0f0f0f0f0f used as burst operands
  # ---- independent ALU bursts of varying length ----
  # plain burst length 1
  addi x8, x8, 1
  li x3, 0x133557799bbddff2
  bne x8, x3, TEST_FAIL
  # plain burst length 2
  addi x8, x8, 1
  ori x9, x9, 687
  li x3, 0x133557799bbddff3
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  # plain burst length 3
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  li x3, 0x133557799bbddff4
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  li x3, 0x5e06b15a04ad57b3
  bne x10, x3, TEST_FAIL
  # plain burst length 4
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  li x3, 0x133557799bbddff5
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  li x3, 0x703b07d29f6a36a3
  bne x10, x3, TEST_FAIL
  li x3, 0x8792e1b84b5e2d74
  bne x11, x3, TEST_FAIL
  # plain burst length 5
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  li x3, 0x133557799bbddff6
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  li x3, 0x826f5e4b3a271593
  bne x10, x3, TEST_FAIL
  li x3, 0x95a6b7c0d1e2f384
  bne x11, x3, TEST_FAIL
  li x3, 0x2640628caec8ea22
  bne x12, x3, TEST_FAIL
  # plain burst length 6
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  ori x13, x13, 707
  li x3, 0x133557799bbddff7
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  li x3, 0x94a3b4c3d4e3f483
  bne x10, x3, TEST_FAIL
  li x3, 0x8792e1b84b5e2d74
  bne x11, x3, TEST_FAIL
  li x3, 0x2640628caec8ea3f
  bne x12, x3, TEST_FAIL
  li x3, 0x1432507e9cbadaf7
  bne x13, x3, TEST_FAIL
  # plain burst length 8
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  ori x13, x13, 707
  add x14, x14, x5
  xor x15, x15, x5
  li x3, 0x133557799bbddff8
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  li x3, 0xa6d80b3c6fa0d373
  bne x10, x3, TEST_FAIL
  li x3, 0x95a6b7c0d1e2f384
  bne x11, x3, TEST_FAIL
  li x3, 0x2640628caec8ea5c
  bne x12, x3, TEST_FAIL
  li x3, 0x1432507e9cbadaf7
  bne x13, x3, TEST_FAIL
  li x3, 0x35a4026ecd3b99d7
  bne x14, x3, TEST_FAIL
  li x3, 0x52ed0792f847ad38
  bne x15, x3, TEST_FAIL
  # plain burst length 12
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  ori x13, x13, 707
  add x14, x14, x5
  xor x15, x15, x5
  addi x16, x16, 57
  ori x17, x17, 727
  add x18, x18, x5
  xor x19, x19, x5
  li x3, 0x133557799bbddff9
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  li x3, 0xb90c61b50a5db263
  bne x10, x3, TEST_FAIL
  li x3, 0x8792e1b84b5e2d74
  bne x11, x3, TEST_FAIL
  li x3, 0x2640628caec8ea79
  bne x12, x3, TEST_FAIL
  li x3, 0x1432507e9cbadaf7
  bne x13, x3, TEST_FAIL
  li x3, 0x47d858e767f878c7
  bne x14, x3, TEST_FAIL
  li x3, 0x40d951ea62fb73c8
  bne x15, x3, TEST_FAIL
  li x3, 0x98abbacddceffec2
  bne x16, x3, TEST_FAIL
  li x3, 0x294f6d83a1c7e7df
  bne x17, x3, TEST_FAIL
  li x3, 0x2b73b3ec2c74b4eb
  bne x18, x3, TEST_FAIL
  li x3, 0x3a50f685a3c96f1c
  bne x19, x3, TEST_FAIL
  # plain burst length 16
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  ori x13, x13, 707
  add x14, x14, x5
  xor x15, x15, x5
  addi x16, x16, 57
  ori x17, x17, 727
  add x18, x18, x5
  xor x19, x19, x5
  addi x20, x20, 85
  ori x21, x21, 747
  add x22, x22, x5
  xor x23, x23, x5
  li x3, 0x133557799bbddffa
  bne x8, x3, TEST_FAIL
  li x3, 0x266aaef3377bbfef
  bne x9, x3, TEST_FAIL
  li x3, 0xcb40b82da51a9153
  bne x10, x3, TEST_FAIL
  li x3, 0x95a6b7c0d1e2f384
  bne x11, x3, TEST_FAIL
  li x3, 0x2640628caec8ea96
  bne x12, x3, TEST_FAIL
  li x3, 0x1432507e9cbadaf7
  bne x13, x3, TEST_FAIL
  li x3, 0x5a0caf6002b557b7
  bne x14, x3, TEST_FAIL
  li x3, 0x52ed0792f847ad38
  bne x15, x3, TEST_FAIL
  li x3, 0x98abbacddceffefb
  bne x16, x3, TEST_FAIL
  li x3, 0x294f6d83a1c7e7df
  bne x17, x3, TEST_FAIL
  li x3, 0x3da80a64c73193db
  bne x18, x3, TEST_FAIL
  li x3, 0x2864a0fd3975b1ec
  bne x19, x3, TEST_FAIL
  li x3, 0x45dc54ef67fe7722
  bne x20, x3, TEST_FAIL
  li x3, 0x9facbdcadbe8fbef
  bne x21, x3, TEST_FAIL
  li x3, 0x3e7ebeff3f7fbeff
  bne x22, x3, TEST_FAIL
  li x3, 0x1010101010101010
  bne x23, x3, TEST_FAIL
  # ---- pipe0-only DIV skew before ALU bursts ----
  # div skew k=1 followed by 16-wide ALU burst
  li x5, 0xfffffffffffffe0b
  li x6, 0x000000000000000b
  div x24, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  sub x8, x8, x6
  slli x9, x9, 2
  xori x10, x10, 347
  andi x11, x11, -2043
  sub x12, x12, x6
  slli x13, x13, 6
  xori x14, x14, 359
  andi x15, x15, -2015
  sub x16, x16, x6
  slli x17, x17, 10
  xori x18, x18, 371
  andi x19, x19, -1987
  sub x20, x20, x6
  slli x21, x21, 1
  xori x22, x22, 383
  andi x23, x23, -1959
  li x3, 0xffffffffffffffd3
  bne x24, x3, TEST_FAIL
  li x3, 0x0426486a8caed0eb
  bne x8, x3, TEST_FAIL
  li x3, 0x99aabbccddeeffbc
  bne x9, x3, TEST_FAIL
  li x3, 0xcb40b82da51a9008
  bne x10, x3, TEST_FAIL
  li x3, 0x95a6b7c0d1e2f004
  bne x11, x3, TEST_FAIL
  li x3, 0x1731537d9fb9db87
  bne x12, x3, TEST_FAIL
  li x3, 0x0c941fa72eb6bdc0
  bne x13, x3, TEST_FAIL
  li x3, 0x5a0caf6002b556d0
  bne x14, x3, TEST_FAIL
  li x3, 0x52ed0792f847a820
  bne x15, x3, TEST_FAIL
  li x3, 0x899cabbecde0efec
  bne x16, x3, TEST_FAIL
  li x3, 0x3db60e871f9f7c00
  bne x17, x3, TEST_FAIL
  li x3, 0x3da80a64c73192a8
  bne x18, x3, TEST_FAIL
  li x3, 0x2864a0fd3975b02c
  bne x19, x3, TEST_FAIL
  li x3, 0x36cd45e058ef6813
  bne x20, x3, TEST_FAIL
  li x3, 0x3f597b95b7d1f7de
  bne x21, x3, TEST_FAIL
  li x3, 0x3e7ebeff3f7fbf80
  bne x22, x3, TEST_FAIL
  li x3, 0x1010101010101010
  bne x23, x3, TEST_FAIL
  # div skew k=2 followed by 16-wide ALU burst
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000009
  div x24, x5, x6
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000015
  rem x25, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  xor x8, x8, x5
  addi x9, x9, 8
  ori x10, x10, 692
  add x11, x11, x5
  xor x12, x12, x5
  addi x13, x13, 36
  ori x14, x14, 712
  add x15, x15, x5
  xor x16, x16, x5
  addi x17, x17, 64
  ori x18, x18, 732
  add x19, x19, x5
  xor x20, x20, x5
  addi x21, x21, 92
  ori x22, x22, 752
  add x23, x23, x5
  li x3, 0xf684bda12f684bda
  bne x24, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x25, x3, TEST_FAIL
  li x3, 0x16121e1216120e1b
  bne x8, x3, TEST_FAIL
  li x3, 0x99aabbccddeeffc4
  bne x9, x3, TEST_FAIL
  li x3, 0xcb40b82da51a92bc
  bne x10, x3, TEST_FAIL
  li x3, 0xa7db0e396c9fcef4
  bne x11, x3, TEST_FAIL
  li x3, 0x0505050505050577
  bne x12, x3, TEST_FAIL
  li x3, 0x0c941fa72eb6bde4
  bne x13, x3, TEST_FAIL
  li x3, 0x5a0caf6002b556d8
  bne x14, x3, TEST_FAIL
  li x3, 0x65215e0b93048710
  bne x15, x3, TEST_FAIL
  li x3, 0x9ba8fdc6575c311c
  bne x16, x3, TEST_FAIL
  li x3, 0x3db60e871f9f7c40
  bne x17, x3, TEST_FAIL
  li x3, 0x3da80a64c73192fc
  bne x18, x3, TEST_FAIL
  li x3, 0x3a98f775d4328f1c
  bne x19, x3, TEST_FAIL
  li x3, 0x24f91398c253b6e3
  bne x20, x3, TEST_FAIL
  li x3, 0x3f597b95b7d1f83a
  bne x21, x3, TEST_FAIL
  li x3, 0x3e7ebeff3f7fbff0
  bne x22, x3, TEST_FAIL
  li x3, 0x22446688aaccef00
  bne x23, x3, TEST_FAIL
  # div skew k=3 followed by 16-wide ALU burst
  li x5, 0x8000000000000000
  li x6, 0x0000000000000003
  div x24, x5, x6
  li x5, 0x00000000000003e8
  li x6, 0x0000000000000007
  rem x25, x5, x6
  li x5, 0xfffffffffffffe0b
  li x6, 0x000000000000000b
  div x26, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  slli x8, x8, 1
  xori x9, x9, 344
  andi x10, x10, 2046
  sub x11, x11, x6
  slli x12, x12, 5
  xori x13, x13, 356
  andi x14, x14, -2022
  sub x15, x15, x6
  slli x16, x16, 9
  xori x17, x17, 368
  andi x18, x18, -1994
  sub x19, x19, x6
  slli x20, x20, 13
  xori x21, x21, 380
  andi x22, x22, -1966
  sub x23, x23, x6
  li x3, 0xd555555555555556
  bne x24, x3, TEST_FAIL
  li x3, 0x0000000000000006
  bne x25, x3, TEST_FAIL
  li x3, 0xffffffffffffffd3
  bne x26, x3, TEST_FAIL
  li x3, 0x2c243c242c241c36
  bne x8, x3, TEST_FAIL
  li x3, 0x99aabbccddeefe9c
  bne x9, x3, TEST_FAIL
  li x3, 0x00000000000002bc
  bne x10, x3, TEST_FAIL
  li x3, 0x98cbff2a5d90bfe5
  bne x11, x3, TEST_FAIL
  li x3, 0xa0a0a0a0a0a0aee0
  bne x12, x3, TEST_FAIL
  li x3, 0x0c941fa72eb6bc80
  bne x13, x3, TEST_FAIL
  li x3, 0x5a0caf6002b55018
  bne x14, x3, TEST_FAIL
  li x3, 0x56124efc83f57801
  bne x15, x3, TEST_FAIL
  li x3, 0x51fb8caeb8623800
  bne x16, x3, TEST_FAIL
  li x3, 0x3db60e871f9f7d30
  bne x17, x3, TEST_FAIL
  li x3, 0x3da80a64c7319034
  bne x18, x3, TEST_FAIL
  li x3, 0x2b89e866c523800d
  bne x19, x3, TEST_FAIL
  li x3, 0x2273184a76dc6000
  bne x20, x3, TEST_FAIL
  li x3, 0x3f597b95b7d1f946
  bne x21, x3, TEST_FAIL
  li x3, 0x3e7ebeff3f7fb850
  bne x22, x3, TEST_FAIL
  li x3, 0x133557799bbddff1
  bne x23, x3, TEST_FAIL
  # div skew k=4 followed by 16-wide ALU burst
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000d
  div x24, x5, x6
  li x5, 0x1111111111111111
  li x6, 0x0000000000000005
  rem x25, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000009
  div x26, x5, x6
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000015
  rem x27, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  ori x13, x13, 707
  add x14, x14, x5
  xor x15, x15, x5
  addi x16, x16, 57
  ori x17, x17, 727
  add x18, x18, x5
  xor x19, x19, x5
  addi x20, x20, 85
  ori x21, x21, 747
  add x22, x22, x5
  xor x23, x23, x5
  li x3, 0x09d89d89d89d89d8
  bne x24, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x25, x3, TEST_FAIL
  li x3, 0xf684bda12f684bda
  bne x26, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x27, x3, TEST_FAIL
  li x3, 0x2c243c242c241c37
  bne x8, x3, TEST_FAIL
  li x3, 0x99aabbccddeefebf
  bne x9, x3, TEST_FAIL
  li x3, 0x123456789abce1ac
  bne x10, x3, TEST_FAIL
  li x3, 0x8affa952c72c6115
  bne x11, x3, TEST_FAIL
  li x3, 0xa0a0a0a0a0a0aefd
  bne x12, x3, TEST_FAIL
  li x3, 0x0c941fa72eb6bec3
  bne x13, x3, TEST_FAIL
  li x3, 0x6c4105d89d722f08
  bne x14, x3, TEST_FAIL
  li x3, 0x442618841949a6f1
  bne x15, x3, TEST_FAIL
  li x3, 0x51fb8caeb8623839
  bne x16, x3, TEST_FAIL
  li x3, 0x3db60e871f9f7ff7
  bne x17, x3, TEST_FAIL
  li x3, 0x4fdc60dd61ee6f24
  bne x18, x3, TEST_FAIL
  li x3, 0x39bdbe1e5f9f5efd
  bne x19, x3, TEST_FAIL
  li x3, 0x2273184a76dc6055
  bne x20, x3, TEST_FAIL
  li x3, 0x3f597b95b7d1fbef
  bne x21, x3, TEST_FAIL
  li x3, 0x50b31577da3c9740
  bne x22, x3, TEST_FAIL
  li x3, 0x0101010101010101
  bne x23, x3, TEST_FAIL
  # div skew k=6 followed by 16-wide ALU burst
  li x5, 0x00000000000003e8
  li x6, 0x0000000000000007
  div x24, x5, x6
  li x5, 0xfffffffffffffe0b
  li x6, 0x000000000000000b
  rem x25, x5, x6
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000d
  div x26, x5, x6
  li x5, 0x1111111111111111
  li x6, 0x0000000000000005
  rem x27, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000009
  div x28, x5, x6
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000015
  rem x29, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  ori x8, x8, 682
  add x9, x9, x5
  xor x10, x10, x5
  addi x11, x11, 22
  ori x12, x12, 702
  add x13, x13, x5
  xor x14, x14, x5
  addi x15, x15, 50
  ori x16, x16, 722
  add x17, x17, x5
  xor x18, x18, x5
  addi x19, x19, 78
  ori x20, x20, 742
  add x21, x21, x5
  xor x22, x22, x5
  addi x23, x23, 106
  li x3, 0x000000000000008e
  bne x24, x3, TEST_FAIL
  li x3, 0xfffffffffffffffa
  bne x25, x3, TEST_FAIL
  li x3, 0x09d89d89d89d89d8
  bne x26, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x27, x3, TEST_FAIL
  li x3, 0xf684bda12f684bda
  bne x28, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x29, x3, TEST_FAIL
  li x3, 0x2c243c242c241ebf
  bne x8, x3, TEST_FAIL
  li x3, 0xabdf124578abddaf
  bne x9, x3, TEST_FAIL
  li x3, 0x0000000000003f5c
  bne x10, x3, TEST_FAIL
  li x3, 0x8affa952c72c612b
  bne x11, x3, TEST_FAIL
  li x3, 0xa0a0a0a0a0a0aeff
  bne x12, x3, TEST_FAIL
  li x3, 0x1ec8761fc9739db3
  bne x13, x3, TEST_FAIL
  li x3, 0x7e7553a007cef1f8
  bne x14, x3, TEST_FAIL
  li x3, 0x442618841949a723
  bne x15, x3, TEST_FAIL
  li x3, 0x51fb8caeb8623afb
  bne x16, x3, TEST_FAIL
  li x3, 0x4fea64ffba5c5ee7
  bne x17, x3, TEST_FAIL
  li x3, 0x5de836a5fb52b1d4
  bne x18, x3, TEST_FAIL
  li x3, 0x39bdbe1e5f9f5f4b
  bne x19, x3, TEST_FAIL
  li x3, 0x2273184a76dc62f7
  bne x20, x3, TEST_FAIL
  li x3, 0x518dd20e528edadf
  bne x21, x3, TEST_FAIL
  li x3, 0x4287430f408049b0
  bne x22, x3, TEST_FAIL
  li x3, 0x010101010101016b
  bne x23, x3, TEST_FAIL
  # div skew k=8 followed by 16-wide ALU burst
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000011
  div x24, x5, x6
  li x5, 0x8000000000000000
  li x6, 0x0000000000000003
  rem x25, x5, x6
  li x5, 0x00000000000003e8
  li x6, 0x0000000000000007
  div x26, x5, x6
  li x5, 0xfffffffffffffe0b
  li x6, 0x000000000000000b
  rem x27, x5, x6
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000d
  div x28, x5, x6
  li x5, 0x1111111111111111
  li x6, 0x0000000000000005
  rem x29, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000009
  div x30, x5, x6
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000015
  rem x31, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  add x8, x8, x5
  xor x9, x9, x5
  addi x10, x10, 15
  ori x11, x11, 697
  add x12, x12, x5
  xor x13, x13, x5
  addi x14, x14, 43
  ori x15, x15, 717
  add x16, x16, x5
  xor x17, x17, x5
  addi x18, x18, 71
  ori x19, x19, 737
  add x20, x20, x5
  xor x21, x21, x5
  addi x22, x22, 99
  ori x23, x23, 757
  li x3, 0x0112233445566777
  bne x24, x3, TEST_FAIL
  li x3, 0xfffffffffffffffe
  bne x25, x3, TEST_FAIL
  li x3, 0x000000000000008e
  bne x26, x3, TEST_FAIL
  li x3, 0xfffffffffffffffa
  bne x27, x3, TEST_FAIL
  li x3, 0x09d89d89d89d89d8
  bne x28, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x29, x3, TEST_FAIL
  li x3, 0xf684bda12f684bda
  bne x30, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x31, x3, TEST_FAIL
  li x3, 0x3e58929cc6e0fdaf
  bne x8, x3, TEST_FAIL
  li x3, 0xb9eb443de217035f
  bne x9, x3, TEST_FAIL
  li x3, 0x0000000000003f6b
  bne x10, x3, TEST_FAIL
  li x3, 0x8affa952c72c63bb
  bne x11, x3, TEST_FAIL
  li x3, 0xb2d4f7193b5d8def
  bne x12, x3, TEST_FAIL
  li x3, 0x0cfc206753cf4343
  bne x13, x3, TEST_FAIL
  li x3, 0x7e7553a007cef223
  bne x14, x3, TEST_FAIL
  li x3, 0x442618841949a7ef
  bne x15, x3, TEST_FAIL
  li x3, 0x642fe327531f19eb
  bne x16, x3, TEST_FAIL
  li x3, 0x5dde328720e08017
  bne x17, x3, TEST_FAIL
  li x3, 0x5de836a5fb52b21b
  bne x18, x3, TEST_FAIL
  li x3, 0x39bdbe1e5f9f5feb
  bne x19, x3, TEST_FAIL
  li x3, 0x34a76ec3119941e7
  bne x20, x3, TEST_FAIL
  li x3, 0x43b98476c832042f
  bne x21, x3, TEST_FAIL
  li x3, 0x4287430f40804a13
  bne x22, x3, TEST_FAIL
  li x3, 0x01010101010103ff
  bne x23, x3, TEST_FAIL
  # ---- pipe1-only MUL skew before ALU bursts ----
  # mul skew k=1 followed by 16-wide ALU burst
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000002
  mul x24, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  xori x8, x8, 341
  andi x9, x9, 2039
  sub x10, x10, x6
  slli x11, x11, 4
  xori x12, x12, 353
  andi x13, x13, -2029
  sub x14, x14, x6
  slli x15, x15, 8
  xori x16, x16, 365
  andi x17, x17, -2001
  sub x18, x18, x6
  slli x19, x19, 12
  xori x20, x20, 377
  andi x21, x21, -1973
  sub x22, x22, x6
  slli x23, x23, 3
  li x3, 0xfffffffffffffffe
  bne x24, x3, TEST_FAIL
  li x3, 0x3e58929cc6e0fcfa
  bne x8, x3, TEST_FAIL
  li x3, 0x0000000000000357
  bne x9, x3, TEST_FAIL
  li x3, 0xf0f0f0f0f0f1305c
  bne x10, x3, TEST_FAIL
  li x3, 0xaffa952c72c63bb0
  bne x11, x3, TEST_FAIL
  li x3, 0xb2d4f7193b5d8c8e
  bne x12, x3, TEST_FAIL
  li x3, 0x0cfc206753cf4003
  bne x13, x3, TEST_FAIL
  li x3, 0x6f664490f8bfe314
  bne x14, x3, TEST_FAIL
  li x3, 0x2618841949a7ef00
  bne x15, x3, TEST_FAIL
  li x3, 0x642fe327531f1886
  bne x16, x3, TEST_FAIL
  li x3, 0x5dde328720e08007
  bne x17, x3, TEST_FAIL
  li x3, 0x4ed92796ec43a30c
  bne x18, x3, TEST_FAIL
  li x3, 0xdbe1e5f9f5feb000
  bne x19, x3, TEST_FAIL
  li x3, 0x34a76ec31199409e
  bne x20, x3, TEST_FAIL
  li x3, 0x43b98476c832000b
  bne x21, x3, TEST_FAIL
  li x3, 0x3378340031713b04
  bne x22, x3, TEST_FAIL
  li x3, 0x0808080808081ff8
  bne x23, x3, TEST_FAIL
  # mul skew k=2 followed by 16-wide ALU burst
  li x5, 0x7fffffffffffffff
  li x6, 0x7fffffffffffffff
  mul x24, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  mulhsu x25, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  ori x8, x8, 682
  add x9, x9, x5
  xor x10, x10, x5
  addi x11, x11, 22
  ori x12, x12, 702
  add x13, x13, x5
  xor x14, x14, x5
  addi x15, x15, 50
  ori x16, x16, 722
  add x17, x17, x5
  xor x18, x18, x5
  addi x19, x19, 78
  ori x20, x20, 742
  add x21, x21, x5
  xor x22, x22, x5
  addi x23, x23, 106
  li x3, 0x0000000000000001
  bne x24, x3, TEST_FAIL
  li x3, 0xe38e38e38e38e38e
  bne x25, x3, TEST_FAIL
  li x3, 0x3e58929cc6e0fefa
  bne x8, x3, TEST_FAIL
  li x3, 0x123456789abce247
  bne x9, x3, TEST_FAIL
  li x3, 0xe2c4a6886a4deeac
  bne x10, x3, TEST_FAIL
  li x3, 0xaffa952c72c63bc6
  bne x11, x3, TEST_FAIL
  li x3, 0xb2d4f7193b5d8ebe
  bne x12, x3, TEST_FAIL
  li x3, 0x1f3076dfee8c1ef3
  bne x13, x3, TEST_FAIL
  li x3, 0x7d5212e862033de4
  bne x14, x3, TEST_FAIL
  li x3, 0x2618841949a7ef32
  bne x15, x3, TEST_FAIL
  li x3, 0x642fe327531f1ad6
  bne x16, x3, TEST_FAIL
  li x3, 0x701288ffbb9d5ef7
  bne x17, x3, TEST_FAIL
  li x3, 0x5ced71ee76ff7dfc
  bne x18, x3, TEST_FAIL
  li x3, 0xdbe1e5f9f5feb04e
  bne x19, x3, TEST_FAIL
  li x3, 0x34a76ec3119942fe
  bne x20, x3, TEST_FAIL
  li x3, 0x55eddaef62eedefb
  bne x21, x3, TEST_FAIL
  li x3, 0x214c6278abcde5f4
  bne x22, x3, TEST_FAIL
  li x3, 0x0808080808082062
  bne x23, x3, TEST_FAIL
  # mul skew k=3 followed by 16-wide ALU burst
  li x5, 0x0f0f0f0f0f0f0f0f
  li x6, 0x0000000000000005
  mul x24, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  mulhsu x25, x5, x6
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x26, 0x000000003a06d39d
  # mula x26, x5, x6 (pipe1-only)
  .word 0x20629d0b
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  andi x8, x8, 2032
  sub x9, x9, x6
  slli x10, x10, 3
  xori x11, x11, 350
  andi x12, x12, -2036
  sub x13, x13, x6
  slli x14, x14, 7
  xori x15, x15, 362
  andi x16, x16, -2008
  sub x17, x17, x6
  slli x18, x18, 11
  xori x19, x19, 374
  andi x20, x20, -1980
  sub x21, x21, x6
  slli x22, x22, 2
  xori x23, x23, 386
  li x3, 0x4b4b4b4b4b4b4b4b
  bne x24, x3, TEST_FAIL
  li x3, 0x0112233445566777
  bne x25, x3, TEST_FAIL
  li x3, 0x800000003a06d39d
  bne x26, x3, TEST_FAIL
  li x3, 0x00000000000006f0
  bne x8, x3, TEST_FAIL
  li x3, 0x032547698badd338
  bne x9, x3, TEST_FAIL
  li x3, 0x16253443526f7560
  bne x10, x3, TEST_FAIL
  li x3, 0xaffa952c72c63a98
  bne x11, x3, TEST_FAIL
  li x3, 0xb2d4f7193b5d880c
  bne x12, x3, TEST_FAIL
  li x3, 0x102167d0df7d0fe4
  bne x13, x3, TEST_FAIL
  li x3, 0xa9097431019ef200
  bne x14, x3, TEST_FAIL
  li x3, 0x2618841949a7ee58
  bne x15, x3, TEST_FAIL
  li x3, 0x642fe327531f1800
  bne x16, x3, TEST_FAIL
  li x3, 0x610379f0ac8e4fe8
  bne x17, x3, TEST_FAIL
  li x3, 0x6b8f73b7fbefe000
  bne x18, x3, TEST_FAIL
  li x3, 0xdbe1e5f9f5feb138
  bne x19, x3, TEST_FAIL
  li x3, 0x34a76ec311994044
  bne x20, x3, TEST_FAIL
  li x3, 0x46decbe053dfcfec
  bne x21, x3, TEST_FAIL
  li x3, 0x853189e2af3797d0
  bne x22, x3, TEST_FAIL
  li x3, 0x08080808080821e0
  bne x23, x3, TEST_FAIL
  # mul skew k=4 followed by 16-wide ALU burst
  li x5, 0x1111111111111111
  li x6, 0x0000000000000003
  mul x24, x5, x6
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000002
  mulhsu x25, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000003
  li x26, 0x000000003a06d39d
  # mula x26, x5, x6 (pipe1-only)
  .word 0x20629d0b
  li x5, 0x0f0f0f0f0f0f0f0f
  li x6, 0x0000000000000005
  mulhsu x27, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  add x8, x8, x5
  xor x9, x9, x5
  addi x10, x10, 15
  ori x11, x11, 697
  add x12, x12, x5
  xor x13, x13, x5
  addi x14, x14, 43
  ori x15, x15, 717
  add x16, x16, x5
  xor x17, x17, x5
  addi x18, x18, 71
  ori x19, x19, 737
  add x20, x20, x5
  xor x21, x21, x5
  addi x22, x22, 99
  ori x23, x23, 757
  li x3, 0x3333333333333333
  bne x24, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x25, x3, TEST_FAIL
  li x3, 0x369d036a0a3d706d
  bne x26, x3, TEST_FAIL
  li x3, 0x0000000000000000
  bne x27, x3, TEST_FAIL
  li x3, 0x123456789abce5e0
  bne x8, x3, TEST_FAIL
  li x3, 0x1111111111110dc8
  bne x9, x3, TEST_FAIL
  li x3, 0x16253443526f756f
  bne x10, x3, TEST_FAIL
  li x3, 0xaffa952c72c63ab9
  bne x11, x3, TEST_FAIL
  li x3, 0xc5094d91d61a66fc
  bne x12, x3, TEST_FAIL
  li x3, 0x021531a845c1d114
  bne x13, x3, TEST_FAIL
  li x3, 0xa9097431019ef22b
  bne x14, x3, TEST_FAIL
  li x3, 0x2618841949a7eedd
  bne x15, x3, TEST_FAIL
  li x3, 0x7664399feddbf6f0
  bne x16, x3, TEST_FAIL
  li x3, 0x73372f8836329118
  bne x17, x3, TEST_FAIL
  li x3, 0x6b8f73b7fbefe047
  bne x18, x3, TEST_FAIL
  li x3, 0xdbe1e5f9f5feb3f9
  bne x19, x3, TEST_FAIL
  li x3, 0x46dbc53bac561f34
  bne x20, x3, TEST_FAIL
  li x3, 0x54ea9d98c963111c
  bne x21, x3, TEST_FAIL
  li x3, 0x853189e2af379833
  bne x22, x3, TEST_FAIL
  li x3, 0x08080808080823f5
  bne x23, x3, TEST_FAIL
  # mul skew k=6 followed by 16-wide ALU burst
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000003
  mul x24, x5, x6
  li x5, 0x0f0f0f0f0f0f0f0f
  li x6, 0x0000000000000005
  mulhsu x25, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  li x26, 0x000000003a06d39d
  # mula x26, x5, x6 (pipe1-only)
  .word 0x20629d0b
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  mulhsu x27, x5, x6
  li x5, 0x7fffffffffffffff
  li x6, 0x7fffffffffffffff
  mul x28, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  li x29, 0x00000000740da73a
  # mula x29, x5, x6 (pipe1-only)
  .word 0x20629e8b
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  xor x8, x8, x5
  addi x9, x9, 8
  ori x10, x10, 692
  add x11, x11, x5
  xor x12, x12, x5
  addi x13, x13, 36
  ori x14, x14, 712
  add x15, x15, x5
  xor x16, x16, x5
  addi x17, x17, 64
  ori x18, x18, 732
  add x19, x19, x5
  xor x20, x20, x5
  addi x21, x21, 92
  ori x22, x22, 752
  add x23, x23, x5
  li x3, 0x369d0369d0369cd0
  bne x24, x3, TEST_FAIL
  li x3, 0x0000000000000000
  bne x25, x3, TEST_FAIL
  li x3, 0x867564537c37f3ad
  bne x26, x3, TEST_FAIL
  li x3, 0x8000000000000000
  bne x27, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x28, x3, TEST_FAIL
  li x3, 0x1c71c71ce5d4c3ac
  bne x29, x3, TEST_FAIL
  li x3, 0x0000000000003b10
  bne x8, x3, TEST_FAIL
  li x3, 0x1111111111110dd0
  bne x9, x3, TEST_FAIL
  li x3, 0x16253443526f77ff
  bne x10, x3, TEST_FAIL
  li x3, 0xc22eeba50d8319a9
  bne x11, x3, TEST_FAIL
  li x3, 0xd73d1be94ca6b80c
  bne x12, x3, TEST_FAIL
  li x3, 0x021531a845c1d138
  bne x13, x3, TEST_FAIL
  li x3, 0xa9097431019ef2eb
  bne x14, x3, TEST_FAIL
  li x3, 0x384cda91e464cdcd
  bne x15, x3, TEST_FAIL
  li x3, 0x64506fe777672800
  bne x16, x3, TEST_FAIL
  li x3, 0x73372f8836329158
  bne x17, x3, TEST_FAIL
  li x3, 0x6b8f73b7fbefe2df
  bne x18, x3, TEST_FAIL
  li x3, 0xee163c7290bb92e9
  bne x19, x3, TEST_FAIL
  li x3, 0x54ef934336eac1c4
  bne x20, x3, TEST_FAIL
  li x3, 0x54ea9d98c9631178
  bne x21, x3, TEST_FAIL
  li x3, 0x853189e2af379af3
  bne x22, x3, TEST_FAIL
  li x3, 0x1a3c5e80a2c502e5
  bne x23, x3, TEST_FAIL
  # mul skew k=8 followed by 16-wide ALU burst
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  mul x24, x5, x6
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  mulhsu x25, x5, x6
  li x5, 0x7fffffffffffffff
  li x6, 0x7fffffffffffffff
  li x26, 0x000000003a06d39d
  # mula x26, x5, x6 (pipe1-only)
  .word 0x20629d0b
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  mulhsu x27, x5, x6
  li x5, 0x1111111111111111
  li x6, 0x0000000000000003
  mul x28, x5, x6
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000002
  li x29, 0x00000000740da73a
  # mula x29, x5, x6 (pipe1-only)
  .word 0x20629e8b
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000003
  mul x30, x5, x6
  li x5, 0x0f0f0f0f0f0f0f0f
  li x6, 0x0000000000000005
  mulhsu x31, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  ori x13, x13, 707
  add x14, x14, x5
  xor x15, x15, x5
  addi x16, x16, 57
  ori x17, x17, 727
  add x18, x18, x5
  xor x19, x19, x5
  addi x20, x20, 85
  ori x21, x21, 747
  add x22, x22, x5
  xor x23, x23, x5
  li x3, 0x8675645342312010
  bne x24, x3, TEST_FAIL
  li x3, 0x8000000000000000
  bne x25, x3, TEST_FAIL
  li x3, 0x000000003a06d39e
  bne x26, x3, TEST_FAIL
  li x3, 0xe38e38e38e38e38e
  bne x27, x3, TEST_FAIL
  li x3, 0x3333333333333333
  bne x28, x3, TEST_FAIL
  li x3, 0x00000000740da738
  bne x29, x3, TEST_FAIL
  li x3, 0x369d0369d0369cd0
  bne x30, x3, TEST_FAIL
  li x3, 0x0000000000000000
  bne x31, x3, TEST_FAIL
  li x3, 0x0000000000003b11
  bne x8, x3, TEST_FAIL
  li x3, 0x1111111111110fff
  bne x9, x3, TEST_FAIL
  li x3, 0x28598abbed2c56ef
  bne x10, x3, TEST_FAIL
  li x3, 0xd01abddd973fc759
  bne x11, x3, TEST_FAIL
  li x3, 0xd73d1be94ca6b829
  bne x12, x3, TEST_FAIL
  li x3, 0x021531a845c1d3fb
  bne x13, x3, TEST_FAIL
  li x3, 0xbb3dcaa99c5bd1db
  bne x14, x3, TEST_FAIL
  li x3, 0x2a788ce97ed8133d
  bne x15, x3, TEST_FAIL
  li x3, 0x64506fe777672839
  bne x16, x3, TEST_FAIL
  li x3, 0x73372f88363293df
  bne x17, x3, TEST_FAIL
  li x3, 0x7dc3ca3096acc1cf
  bne x18, x3, TEST_FAIL
  li x3, 0xfc226a0a0a074c19
  bne x19, x3, TEST_FAIL
  li x3, 0x54ef934336eac219
  bne x20, x3, TEST_FAIL
  li x3, 0x54ea9d98c96313fb
  bne x21, x3, TEST_FAIL
  li x3, 0x9765e05b49f479e3
  bne x22, x3, TEST_FAIL
  li x3, 0x080808f83879dc15
  bne x23, x3, TEST_FAIL
  # ---- ALU burst then skew (append after burst) ----
  # 16-wide burst then div skew k=4
  addi x8, x8, 1
  ori x9, x9, 687
  add x10, x10, x5
  xor x11, x11, x5
  addi x12, x12, 29
  ori x13, x13, 707
  add x14, x14, x5
  xor x15, x15, x5
  addi x16, x16, 57
  ori x17, x17, 727
  add x18, x18, x5
  xor x19, x19, x5
  addi x20, x20, 85
  ori x21, x21, 747
  add x22, x22, x5
  xor x23, x23, x5
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000d
  div x24, x5, x6
  li x5, 0x1111111111111111
  li x6, 0x0000000000000005
  rem x25, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000009
  div x26, x5, x6
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000015
  rem x27, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  li x3, 0x0000000000003b12
  bne x8, x3, TEST_FAIL
  li x3, 0x1111111111110fff
  bne x9, x3, TEST_FAIL
  li x3, 0x3a8de13487e935df
  bne x10, x3, TEST_FAIL
  li x3, 0xc22eeba50d8319a9
  bne x11, x3, TEST_FAIL
  li x3, 0xd73d1be94ca6b846
  bne x12, x3, TEST_FAIL
  li x3, 0x021531a845c1d3fb
  bne x13, x3, TEST_FAIL
  li x3, 0xcd7221223718b0cb
  bne x14, x3, TEST_FAIL
  li x3, 0x384cda91e464cdcd
  bne x15, x3, TEST_FAIL
  li x3, 0x64506fe777672872
  bne x16, x3, TEST_FAIL
  li x3, 0x73372f88363293df
  bne x17, x3, TEST_FAIL
  li x3, 0x8ff820a93169a0bf
  bne x18, x3, TEST_FAIL
  li x3, 0xee163c7290bb92e9
  bne x19, x3, TEST_FAIL
  li x3, 0x54ef934336eac26e
  bne x20, x3, TEST_FAIL
  li x3, 0x54ea9d98c96313fb
  bne x21, x3, TEST_FAIL
  li x3, 0xa99a36d3e4b158d3
  bne x22, x3, TEST_FAIL
  li x3, 0x1a3c5e80a2c502e5
  bne x23, x3, TEST_FAIL
  li x3, 0x09d89d89d89d89d8
  bne x24, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x25, x3, TEST_FAIL
  li x3, 0xf684bda12f684bda
  bne x26, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x27, x3, TEST_FAIL
  # 16-wide burst then mul skew k=4
  ori x8, x8, 682
  add x9, x9, x5
  xor x10, x10, x5
  addi x11, x11, 22
  ori x12, x12, 702
  add x13, x13, x5
  xor x14, x14, x5
  addi x15, x15, 50
  ori x16, x16, 722
  add x17, x17, x5
  xor x18, x18, x5
  addi x19, x19, 78
  ori x20, x20, 742
  add x21, x21, x5
  xor x22, x22, x5
  addi x23, x23, 106
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  mul x24, x5, x6
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  mulhsu x25, x5, x6
  li x5, 0x7fffffffffffffff
  li x6, 0x7fffffffffffffff
  li x26, 0x000000003a06d39d
  # mula x26, x5, x6 (pipe1-only)
  .word 0x20629d0b
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  mulhsu x27, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  li x3, 0x0000000000003bba
  bne x8, x3, TEST_FAIL
  li x3, 0x23456789abcdeeef
  bne x9, x3, TEST_FAIL
  li x3, 0x28b9b74c1d55eb2f
  bne x10, x3, TEST_FAIL
  li x3, 0xc22eeba50d8319bf
  bne x11, x3, TEST_FAIL
  li x3, 0xd73d1be94ca6bafe
  bne x12, x3, TEST_FAIL
  li x3, 0x14498820e07eb2eb
  bne x13, x3, TEST_FAIL
  li x3, 0xdf46775aada46e3b
  bne x14, x3, TEST_FAIL
  li x3, 0x384cda91e464cdff
  bne x15, x3, TEST_FAIL
  li x3, 0x64506fe777672af2
  bne x16, x3, TEST_FAIL
  li x3, 0x856b8600d0ef72cf
  bne x17, x3, TEST_FAIL
  li x3, 0x9dcc76d1abd57e4f
  bne x18, x3, TEST_FAIL
  li x3, 0xee163c7290bb9337
  bne x19, x3, TEST_FAIL
  li x3, 0x54ef934336eac2ee
  bne x20, x3, TEST_FAIL
  li x3, 0x671ef411641ff2eb
  bne x21, x3, TEST_FAIL
  li x3, 0xbbae60ab7e0d8623
  bne x22, x3, TEST_FAIL
  li x3, 0x1a3c5e80a2c5034f
  bne x23, x3, TEST_FAIL
  li x3, 0x8675645342312010
  bne x24, x3, TEST_FAIL
  li x3, 0x8000000000000000
  bne x25, x3, TEST_FAIL
  li x3, 0x000000003a06d39e
  bne x26, x3, TEST_FAIL
  li x3, 0xe38e38e38e38e38e
  bne x27, x3, TEST_FAIL
  # 16-wide burst then div skew k=8
  add x8, x8, x5
  xor x9, x9, x5
  addi x10, x10, 15
  ori x11, x11, 697
  add x12, x12, x5
  xor x13, x13, x5
  addi x14, x14, 43
  ori x15, x15, 717
  add x16, x16, x5
  xor x17, x17, x5
  addi x18, x18, 71
  ori x19, x19, 737
  add x20, x20, x5
  xor x21, x21, x5
  addi x22, x22, 99
  ori x23, x23, 757
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000011
  div x24, x5, x6
  li x5, 0x8000000000000000
  li x6, 0x0000000000000003
  rem x25, x5, x6
  li x5, 0x00000000000003e8
  li x6, 0x0000000000000007
  div x26, x5, x6
  li x5, 0xfffffffffffffe0b
  li x6, 0x000000000000000b
  rem x27, x5, x6
  li x5, 0x7fffffffffffffff
  li x6, 0x000000000000000d
  div x28, x5, x6
  li x5, 0x1111111111111111
  li x6, 0x0000000000000005
  rem x29, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x0000000000000009
  div x30, x5, x6
  li x5, 0xffffffff00000003
  li x6, 0x0000000000000015
  rem x31, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  li x3, 0x123456789abd1aaa
  bne x8, x3, TEST_FAIL
  li x3, 0x317131f13171301f
  bne x9, x3, TEST_FAIL
  li x3, 0x28b9b74c1d55eb3e
  bne x10, x3, TEST_FAIL
  li x3, 0xc22eeba50d831bbf
  bne x11, x3, TEST_FAIL
  li x3, 0xe9717261e76399ee
  bne x12, x3, TEST_FAIL
  li x3, 0x067dde587ac26c1b
  bne x13, x3, TEST_FAIL
  li x3, 0xdf46775aada46e66
  bne x14, x3, TEST_FAIL
  li x3, 0x384cda91e464cfff
  bne x15, x3, TEST_FAIL
  li x3, 0x7684c660122409e2
  bne x16, x3, TEST_FAIL
  li x3, 0x975fd0784a53ac3f
  bne x17, x3, TEST_FAIL
  li x3, 0x9dcc76d1abd57e96
  bne x18, x3, TEST_FAIL
  li x3, 0xee163c7290bb93f7
  bne x19, x3, TEST_FAIL
  li x3, 0x6723e9bbd1a7a1de
  bne x20, x3, TEST_FAIL
  li x3, 0x752aa269fea32c1b
  bne x21, x3, TEST_FAIL
  li x3, 0xbbae60ab7e0d8686
  bne x22, x3, TEST_FAIL
  li x3, 0x1a3c5e80a2c503ff
  bne x23, x3, TEST_FAIL
  li x3, 0x0112233445566777
  bne x24, x3, TEST_FAIL
  li x3, 0xfffffffffffffffe
  bne x25, x3, TEST_FAIL
  li x3, 0x000000000000008e
  bne x26, x3, TEST_FAIL
  li x3, 0xfffffffffffffffa
  bne x27, x3, TEST_FAIL
  li x3, 0x09d89d89d89d89d8
  bne x28, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x29, x3, TEST_FAIL
  li x3, 0xf684bda12f684bda
  bne x30, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x31, x3, TEST_FAIL
  # 16-wide burst then mul skew k=8
  xor x8, x8, x5
  addi x9, x9, 8
  ori x10, x10, 692
  add x11, x11, x5
  xor x12, x12, x5
  addi x13, x13, 36
  ori x14, x14, 712
  add x15, x15, x5
  xor x16, x16, x5
  addi x17, x17, 64
  ori x18, x18, 732
  add x19, x19, x5
  xor x20, x20, x5
  addi x21, x21, 92
  ori x22, x22, 752
  add x23, x23, x5
  li x5, 0x1111111111111111
  li x6, 0x0000000000000003
  mul x24, x5, x6
  li x5, 0xffffffffffffffff
  li x6, 0x0000000000000002
  mulhsu x25, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0000000000000003
  li x26, 0x000000003a06d39d
  # mula x26, x5, x6 (pipe1-only)
  .word 0x20629d0b
  li x5, 0x0f0f0f0f0f0f0f0f
  li x6, 0x0000000000000005
  mulhsu x27, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  mul x28, x5, x6
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x29, 0x00000000740da73a
  # mula x29, x5, x6 (pipe1-only)
  .word 0x20629e8b
  li x5, 0x7fffffffffffffff
  li x6, 0x7fffffffffffffff
  mul x30, x5, x6
  li x5, 0xaaaaaaaaaaaaaaaa
  li x6, 0x5555555555555555
  mulhsu x31, x5, x6
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  li x3, 0x000000000001c45a
  bne x8, x3, TEST_FAIL
  li x3, 0x317131f131713027
  bne x9, x3, TEST_FAIL
  li x3, 0x28b9b74c1d55ebbe
  bne x10, x3, TEST_FAIL
  li x3, 0xd463421da83ffaaf
  bne x11, x3, TEST_FAIL
  li x3, 0xfb4524197ddf471e
  bne x12, x3, TEST_FAIL
  li x3, 0x067dde587ac26c3f
  bne x13, x3, TEST_FAIL
  li x3, 0xdf46775aada46eee
  bne x14, x3, TEST_FAIL
  li x3, 0x4a81310a7f21aeef
  bne x15, x3, TEST_FAIL
  li x3, 0x64b090188898d712
  bne x16, x3, TEST_FAIL
  li x3, 0x975fd0784a53ac7f
  bne x17, x3, TEST_FAIL
  li x3, 0x9dcc76d1abd57ede
  bne x18, x3, TEST_FAIL
  li x3, 0x004a92eb2b7872e7
  bne x19, x3, TEST_FAIL
  li x3, 0x7517bfc34b1b7f2e
  bne x20, x3, TEST_FAIL
  li x3, 0x752aa269fea32c77
  bne x21, x3, TEST_FAIL
  li x3, 0xbbae60ab7e0d86f6
  bne x22, x3, TEST_FAIL
  li x3, 0x2c70b4f93d81e2ef
  bne x23, x3, TEST_FAIL
  li x3, 0x3333333333333333
  bne x24, x3, TEST_FAIL
  li x3, 0xffffffffffffffff
  bne x25, x3, TEST_FAIL
  li x3, 0x369d036a0a3d706d
  bne x26, x3, TEST_FAIL
  li x3, 0x0000000000000000
  bne x27, x3, TEST_FAIL
  li x3, 0x8675645342312010
  bne x28, x3, TEST_FAIL
  li x3, 0x80000000740da73a
  bne x29, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x30, x3, TEST_FAIL
  li x3, 0xe38e38e38e38e38e
  bne x31, x3, TEST_FAIL
  # ---- looped mixed DLB pressure ----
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
  li x5, 0x123456789abcdef0
  li x6, 0x0f0f0f0f0f0f0f0f
  li x4, 0x0000000000000010
dlb_mix_loop:
  addi x8, x8, 1
  addi x9, x9, 2
  addi x10, x10, 3
  addi x11, x11, 4
  div x16, x5, x6
  addi x12, x12, 5
  addi x13, x13, 6
  mul x17, x5, x6
  addi x14, x14, 7
  addi x15, x15, 8
  addi x4, x4, -1
  bnez x4, dlb_mix_loop
  li x3, 0x0000000000000010
  bne x8, x3, TEST_FAIL
  li x3, 0x0000000000000020
  bne x9, x3, TEST_FAIL
  li x3, 0x0000000000000030
  bne x10, x3, TEST_FAIL
  li x3, 0x0000000000000040
  bne x11, x3, TEST_FAIL
  li x3, 0x0000000000000050
  bne x12, x3, TEST_FAIL
  li x3, 0x0000000000000060
  bne x13, x3, TEST_FAIL
  li x3, 0x0000000000000070
  bne x14, x3, TEST_FAIL
  li x3, 0x0000000000000080
  bne x15, x3, TEST_FAIL
  li x3, 0x0000000000000001
  bne x16, x3, TEST_FAIL
  li x3, 0x8675645342312010
  bne x17, x3, TEST_FAIL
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

