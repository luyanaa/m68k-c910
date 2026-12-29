#!/usr/bin/env python3
"""Generate the Pass 2a branch stress test cases (pure RV64 self-checking asm).

Outputs (under smart_run/tests/cases/p2a_*):
  p2a_branch_matrix/p2a_branch_matrix.s
  p2a_branch_compress/p2a_branch_compress.s
  p2a_branch_linksplit/p2a_branch_linksplit.s
  p2a_biq_fill/p2a_biq_fill.s

Each test writes per-test result words to `result_buf` in .data, then compares
them against the embedded `expected_buf` table and branches to TEST_FAIL on any
mismatch, TEST_EXIT on success (the established pass/fail mechanism).
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CASES = os.path.join(ROOT, "smart_run", "tests", "cases")

MASK64 = (1 << 64) - 1


def s64(x):
    x &= MASK64
    return x - (1 << 64) if (x & (1 << 63)) else x


def u64(x):
    return x & MASK64


COMMON_HEAD = """\
# Auto-generated Pass 2a branch stress test (pure RV64, default-build PASS).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI
"""

COMMON_TAIL = """\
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
"""


def expected_table_block(expected):
    lines = []
    lines.append(".data")
    lines.append(".align 3")
    lines.append("result_buf:")
    lines.append("  .fill %d, 4, 0" % len(expected))
    lines.append("expected_buf:")
    for i in range(0, len(expected), 8):
        chunk = expected[i:i + 8]
        lines.append("  .word " + ", ".join("0x%08x" % (v & 0xffffffff) for v in chunk))
    return lines


def emit_compare(lines, n, fail_label="TEST_FAIL", loop_label="cmp_loop"):
    lines += [
        "  # ---- compare result_buf vs embedded expected_buf ----",
        "  la x28, result_buf",
        "  la x29, expected_buf",
        "  li x30, %d" % n,
        loop_label + ":",
        "  lw x5, 0(x28)",
        "  lw x6, 0(x29)",
        "  bne x5, x6, " + fail_label,
        "  addi x28, x28, 4",
        "  addi x29, x29, 4",
        "  addi x30, x30, -1",
        "  bne x30, x0, " + loop_label,
    ]


def c_cb(f3, imm9, rs1p):
    """Encode RVC CB-format (c.beqz/c.bnez) word (matches golden decoder)."""
    imm9 &= 0x1ff
    return (1 | (f3 << 13) | (((imm9 >> 8) & 1) << 12) |
            (((imm9 >> 4) & 1) << 11) | (((imm9 >> 3) & 1) << 10) |
            ((rs1p & 7) << 7) | (((imm9 >> 7) & 1) << 6) |
            (((imm9 >> 6) & 1) << 5) | (((imm9 >> 2) & 1) << 4) |
            (((imm9 >> 1) & 1) << 3) | (((imm9 >> 5) & 1) << 2))


def store_slot(lines, reg, slot):
    lines.append("  sw %s, %d(x28)" % (reg, slot * 4))


# ---------------------------------------------------------------------------
# 1. p2a_branch_matrix
# ---------------------------------------------------------------------------
def gen_branch_matrix():
    pairs = [
        (0, 0), (0, 1), (1, 0), (-1, 0), (0, -1), (1, -1), (-1, 1),
        (0x7fffffffffffffff, 0),
        (0x8000000000000000, 0),
        (0x7fffffffffffffff, -1),
        (0x8000000000000000, 0x7fffffffffffffff),
        (0x8000000000000000, -1),
        (0x7fffffffffffffff, 0x8000000000000000),
        (0xffffffffffffffff, 0xffffffffffffffff),
        (0x7ffffffffffffffe, 0x7fffffffffffffff),
        (0x8000000000000001, 0x8000000000000000),
    ]
    conds = [
        ("beq", lambda a, b: u64(a) == u64(b)),
        ("bne", lambda a, b: u64(a) != u64(b)),
        ("blt", lambda a, b: s64(a) < s64(b)),
        ("bge", lambda a, b: s64(a) >= s64(b)),
        ("bltu", lambda a, b: u64(a) < u64(b)),
        ("bgeu", lambda a, b: u64(a) >= u64(b)),
    ]
    lines = [COMMON_HEAD]
    lines += ["  la x28, result_buf"]
    expected = []
    idx = 0
    for mnem, fn in conds:
        for a, b in pairs:
            taken = fn(a, b)
            exp = 2 if taken else 1
            slot = len(expected)
            expected.append(exp)
            lt = "bm_taken_%d" % idx
            lj = "bm_join_%d" % idx
            lines += [
                "  li x5, 0x%x" % u64(a),
                "  li x6, 0x%x" % u64(b),
                "  li x7, 0",
                "  %s x5, x6, %s" % (mnem, lt),
                "  addi x7, x0, 1",
                "  j %s" % lj,
                lt + ":",
                "  addi x7, x0, 2",
                lj + ":",
                "  sw x7, %d(x28)" % (slot * 4),
            ]
            idx += 1
    emit_compare(lines, len(expected))
    lines += ["  j TEST_EXIT", COMMON_TAIL]
    lines += expected_table_block(expected)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 2. p2a_branch_compress
# ---------------------------------------------------------------------------
def gen_branch_compress():
    lines = [COMMON_HEAD]
    lines += ["  la x28, result_buf"]
    expected = []

    def alloc(v):
        expected.append(v & 0xffffffff)
        return len(expected) - 1

    def emit_cbranch_val(name, cond, val, taken, idx):
        slot = alloc(2 if taken else 1)
        lt = "%s_taken_%d" % (name, idx)
        lj = "%s_join_%d" % (name, idx)
        lines.extend([
            "  li x8, 0x%x" % u64(val),
            "  c.%s x8, %s" % (cond, lt),
            "  addi x7, x0, 1",
            "  j %s" % lj,
            lt + ":",
            "  addi x7, x0, 2",
            lj + ":",
            "  sw x7, %d(x28)" % (slot * 4),
        ])

    idx = 0
    for val in [0, 1, -1, 0x7fffffff, 0x80000000]:
        emit_cbranch_val("cbz", "beqz", val, val == 0, idx); idx += 1
        emit_cbranch_val("cbn", "bnez", val, val != 0, idx); idx += 1

    # ---- max positive/negative c.beqz / c.bnez offsets (explicit .half) ----
    # Forward +254: branch(2) + addi(4) + jal(4) + 61*nop(244) = target at +254
    for cond, val in [("beqz", 0), ("bnez", 1)]:
        slot = alloc(2)
        lt = "cb_max_f_%s" % cond
        lj = "cb_max_f_join_%s" % cond
        f3 = 6 if cond == "beqz" else 7
        lines += [
            "  li x8, %d" % val,
            "  .half 0x%04x   # c.%s x8, +254" % (c_cb(f3, 254, 0), cond),
            "  addi x7, x0, 1",
            "  j %s" % lj,
            "  .rept 61",
            "  nop",
            "  .endr",
            lt + ":",
            "  addi x7, x0, 2",
            lj + ":",
            "  sw x7, %d(x28)" % (slot * 4),
        ]
    # Backward -256: target(0) + addi(4) + jal(4) + 61*nop(244) + li(4)
    # = branch at +256
    for cond, val in [("beqz", 0), ("bnez", 1)]:
        slot = alloc(2)
        lt = "cb_max_b_%s" % cond
        lj = "cb_max_b_join_%s" % cond
        f3 = 6 if cond == "beqz" else 7
        lines += [
            lt + ":",
            "  addi x7, x0, 2",
            "  j %s" % lj,
            "  .rept 61",
            "  nop",
            "  .endr",
            "  li x8, %d" % val,
            "  .half 0x%04x   # c.%s x8, -256" % (c_cb(f3, 0x100, 0), cond),
            "  addi x7, x0, 1",
            lj + ":",
            "  sw x7, %d(x28)" % (slot * 4),
        ]

    # ---- c.j small forward/backward ----
    slot = alloc(2)
    lines += [
        "  c.j cj_fwd_small",
        "  addi x7, x0, 1",
        "  j cj_fwd_small_join",
        "cj_fwd_small:",
        "  addi x7, x0, 2",
        "cj_fwd_small_join:",
        "  sw x7, %d(x28)" % (slot * 4),
    ]
    slot = alloc(2)
    lines += [
        "  j cj_bwd_small_start",
        "cj_bwd_small:",
        "  addi x7, x0, 2",
        "  j cj_bwd_small_join",
        "cj_bwd_small_start:",
        "  c.j cj_bwd_small",
        "  addi x7, x0, 1",
        "cj_bwd_small_join:",
        "  sw x7, %d(x28)" % (slot * 4),
    ]

    # ---- c.j max positive +2046 / max negative -2048 ----
    # +2046: branch(2)+addi(4)+jal(4)+509*nop(2036) => target offset 2046
    slot = alloc(2)
    lines += [
        "  c.j cj_max_fwd",
        "  addi x7, x0, 1",
        "  j cj_max_fwd_join",
        "  .rept 509",
        "  nop",
        "  .endr",
        "cj_max_fwd:",
        "  addi x7, x0, 2",
        "cj_max_fwd_join:",
        "  sw x7, %d(x28)" % (slot * 4),
    ]
    # -2048: target(0)+addi(4)+jal(4)+510*nop(2040) => branch at +2048
    slot = alloc(2)
    lines += [
        "cj_max_bwd:",
        "  addi x7, x0, 2",
        "  j cj_max_bwd_join",
        "  .rept 510",
        "  nop",
        "  .endr",
        "  c.j cj_max_bwd",
        "  addi x7, x0, 1",
        "cj_max_bwd_join:",
        "  sw x7, %d(x28)" % (slot * 4),
    ]

    # ---- c.jr rs1 = x1, x2, x5 ----
    for k, rs in enumerate(["x1", "x2", "x5"]):
        slot = alloc(2)
        lines += [
            "  la %s, cjr_tgt_%d" % (rs, k),
            "  c.jr %s" % rs,
            "  addi x7, x0, 1",
            "  j cjr_join_%d" % k,
            "cjr_tgt_%d:" % k,
            "  addi x7, x0, 2",
            "cjr_join_%d:" % k,
            "  sw x7, %d(x28)" % (slot * 4),
        ]

    # ---- c.jalr: marker + link check (x1 == return address) ----
    for k, rs in enumerate(["x1", "x2", "x5"]):
        mslot = alloc(2)
        lslot = alloc(1)
        lines += [
            "  la %s, cjalr_tgt_%d" % (rs, k),
            "  c.jalr %s" % rs,
            "cjalr_ret_%d:" % k,
            "  addi x7, x0, 1",
            "  j cjalr_join_%d" % k,
            "cjalr_tgt_%d:" % k,
            "  addi x7, x0, 2",
            "  la x6, cjalr_ret_%d" % k,
            "  xor x8, x1, x6",
            "  sltiu x8, x8, 1",
            "  sw x8, %d(x28)" % (lslot * 4),
            "cjalr_join_%d:" % k,
            "  sw x7, %d(x28)" % (mslot * 4),
        ]

    # ---- interspersed 16/32-bit mix ----
    slot = alloc(7)
    lines += [
        "  li x5, 0",
        "  c.addi x5, 1",
        "  nop",
        "  c.addi x5, 2",
        "  addi x5, x5, 4",
        "  sw x5, %d(x28)" % (slot * 4),
    ]

    emit_compare(lines, len(expected))
    lines += ["  j TEST_EXIT", COMMON_TAIL]
    lines += expected_table_block(expected)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 3. p2a_branch_linksplit
# ---------------------------------------------------------------------------
def gen_branch_linksplit():
    lines = [COMMON_HEAD]
    # mscratch is not touched by crt0, so the pass counter persists across the
    # __start restarts used to exercise rs1=x0 combinations without modifying
    # the fixed linker script / crt0 (data RAM writes could be dropped by the
    # crt0 mcor cache-invalidate on re-entry).
    lines += [
        "  csrr x29, mscratch",
        "  addi x29, x29, 1",
        "  csrw mscratch, x29",
        "  li x30, 1",
        "  beq x29, x30, pass_first",
        "  li x30, 2",
        "  beq x29, x30, pass_restart_x5",
        "  li x30, 3",
        "  beq x29, x30, pass_restart_x1",
        "  # pass 4: rs1=x0 with nonzero imm -> crt0 __exit (PASS path)",
        "  jalr x1, 0x110(x0)",
        "  j TEST_FAIL",
        "pass_restart_x5:",
        "  jalr x5, 0(x0)   # rs1=x0, rd=x5, imm=0 (link-piece split) -> restart",
        "  j TEST_FAIL",
        "pass_restart_x1:",
        "  jalr x1, 0(x0)   # rs1=x0, rd=x1, imm=0 (link-piece split) -> restart",
        "  j TEST_FAIL",
        "pass_first:",
        "  la x28, result_buf",
    ]
    expected = []

    def alloc(v):
        expected.append(v & 0xffffffff)
        return len(expected) - 1

    idx = 0

    def emit_jal(rd, backward=False, large=0, check_sentinel=False):
        nonlocal idx, lines
        mslot = alloc(2)
        lslot = alloc(1)
        k = idx; idx += 1
        rd_s = "x%d" % rd
        tgt = "jal_tgt_%d" % k
        ret = "jal_ret_%d" % k
        join = "jal_join_%d" % k
        check = []
        if rd == 0:
            check = [
                "  li x9, 0x123",
                "  xor x8, x1, x9",
                "  sltiu x8, x8, 1",
                "  sw x8, %d(x28)" % (lslot * 4),
            ]
        else:
            check = [
                "  la x6, %s" % ret,
                "  xor x8, %s, x6" % rd_s,
                "  sltiu x8, x8, 1",
                "  sw x8, %d(x28)" % (lslot * 4),
            ]
        if not backward:
            if check_sentinel:
                lines.append("  li x1, 0x123")
            lines += [
                "  jal %s, %s" % (rd_s, tgt),
                ret + ":",
                "  addi x7, x0, 1",
                "  j %s" % join,
            ]
            if large:
                lines += ["  .rept %d" % large, "  nop", "  .endr"]
            lines += [tgt + ":", "  addi x7, x0, 2"] + check + [join + ":"]
        else:
            lines += [
                "  j jal_b_start_%d" % k,
                tgt + ":",
                "  addi x7, x0, 2",
            ] + check + [
                "  j %s" % join,
                "jal_b_start_%d:" % k,
            ]
            if large:
                lines += ["  .rept %d" % large, "  nop", "  .endr"]
            if check_sentinel:
                lines.append("  li x1, 0x123")
            lines += [
                "  jal %s, %s" % (rd_s, tgt),
                ret + ":",
                "  addi x7, x0, 1",
                join + ":",
            ]
        lines.append("  sw x7, %d(x28)" % (mslot * 4))

    # JAL rd in {x0,x1,x5}, forward/backward, small + large offsets
    emit_jal(0, backward=False, check_sentinel=True)
    emit_jal(1, backward=False)
    emit_jal(5, backward=False)
    emit_jal(1, backward=True)
    emit_jal(5, backward=True)
    emit_jal(1, backward=False, large=509)   # ~ +2 KiB
    emit_jal(5, backward=True, large=509)    # ~ -2 KiB
    emit_jal(1, backward=False, large=1021)  # ~ +4 KiB
    emit_jal(5, backward=True, large=1021)   # ~ -4 KiB

    def emit_jalr(rd, rs1, imm, odd=False):
        nonlocal idx, lines
        mslot = alloc(2)
        lslot = alloc(1)
        k = idx; idx += 1
        rd_s = "x%d" % rd
        rs_s = "x%d" % rs1
        tgt = "jalr_tgt_%d" % k
        ret = "jalr_ret_%d" % k
        join = "jalr_join_%d" % k
        lines.extend([
            "  la %s, %s" % (rs_s, tgt),
            "  li x6, %d" % (-imm),
            "  add %s, %s, x6" % (rs_s, rs_s),
        ])
        if rd == 0:
            # verify x1 untouched only when rs1 != x1
            if rs1 != 1:
                lines += ["  li x1, 0x123"]
        lines += [
            "  jalr %s, %d(%s)" % (rd_s, imm, rs_s),
            ret + ":",
            "  addi x7, x0, 1",
            "  j %s" % join,
            tgt + ":",
            "  addi x7, x0, 2",
        ]
        if rd == 0:
            if rs1 != 1:
                lines += [
                    "  li x9, 0x123",
                    "  xor x8, x1, x9",
                    "  sltiu x8, x8, 1",
                    "  sw x8, %d(x28)" % (lslot * 4),
                ]
            else:
                lines.append("  addi x8, x0, 1")
                lines.append("  sw x8, %d(x28)" % (lslot * 4))
        else:
            lines += [
                "  la x6, %s" % ret,
                "  xor x8, %s, x6" % rd_s,
                "  sltiu x8, x8, 1",
                "  sw x8, %d(x28)" % (lslot * 4),
            ]
        lines += [join + ":", "  sw x7, %d(x28)" % (mslot * 4)]

    # all rd {x0,x1,x5} x rs1 {x1,x2,x5}; odd immediates included
    emit_jalr(0, 1, 1, odd=True)
    emit_jalr(0, 2, 0x7ff)
    emit_jalr(0, 5, -1)
    emit_jalr(1, 1, 3, odd=True)
    emit_jalr(1, 2, -2048)
    emit_jalr(1, 5, 0x7ff)
    emit_jalr(5, 1, -2047)
    emit_jalr(5, 2, 1, odd=True)
    emit_jalr(5, 5, -1)

    emit_compare(lines, len(expected))
    lines += [
        "  # pass 1 done: rs1=x0, rd=x0, imm=0 -> restart __start for pass 2",
        "  jalr x0, 0(x0)",
        "  j TEST_FAIL",
        COMMON_TAIL,
    ]
    lines += expected_table_block(expected)
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 4. p2a_biq_fill
# ---------------------------------------------------------------------------
def gen_biq_fill():
    lines = [COMMON_HEAD]
    lines += ["  la x28, result_buf"]
    expected = []

    # ---- Section 1: 16 load-dependent branches unrolled, 8 outer passes ----
    vals = [1, 0, 2, 0, 3, 4, 5, 0, 6, 0, 7, 8, 9, 0, 10, 0]
    zeros = sum(1 for x in vals if x == 0)
    outer = 8
    lines += [
        "  la x10, vals_table",
        "  li x11, %d" % outer,
        "  li x12, 0",
        "biq_ld_outer:",
    ]
    # Load-dependency registers must not clobber x3.. (x10=pointer, x11=outer,
    # x12=count) or x28 result pointer. 16 regs: x5..x9, x13..x23.
    ld_regs = [5, 6, 7, 8, 9, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23]
    for i, reg in enumerate(ld_regs):
        lbl = "biq_ld_skip_%d" % i
        lines += [
            "  lw x%d, %d(x10)" % (reg, i * 4),
            "  bnez x%d, %s" % (reg, lbl),
            "  addi x12, x12, 1",
            lbl + ":",
        ]
    lines += [
        "  addi x11, x11, -1",
        "  bnez x11, biq_ld_outer",
        "  sw x12, 0(x28)",  # expected zeros*outer = 48
    ]
    expected.append(zeros * outer)

    # ---- Section 2: mixed branch types in adjacent fetch groups ----
    slot2 = len(expected)
    expected.append(0x2a)
    lines += [
        "  li x8, 0",
        "  li x9, 1",
        "  li x5, 1",
        "  li x6, 2",
        "  li x7, 0",
        "  c.beqz x8, biq_mix_a",
        "  j biq_mix_fail",
        "biq_mix_a:",
        "  c.bnez x9, biq_mix_b",
        "  j biq_mix_fail",
        "biq_mix_b:",
        "  beq x5, x0, biq_mix_fail",      # untaken
        "  bne x5, x6, biq_mix_c",         # taken
        "  j biq_mix_fail",
        "biq_mix_c:",
        "  blt x5, x6, biq_mix_d",
        "  j biq_mix_fail",
        "biq_mix_d:",
        "  bltu x5, x6, biq_mix_e",
        "  j biq_mix_fail",
        "biq_mix_e:",
        "  bge x6, x5, biq_mix_f",
        "  j biq_mix_fail",
        "biq_mix_f:",
        "  bgeu x6, x5, biq_mix_g",
        "  j biq_mix_fail",
        "biq_mix_g:",
        "  c.j biq_mix_h",
        "  j biq_mix_fail",
        "biq_mix_h:",
        "  c.beqz x9, biq_mix_fail",       # untaken (x9 != 0)
        "  c.bnez x8, biq_mix_fail",       # untaken (x8 == 0)
        "  addi x7, x0, 0x2a",
        "  sw x7, %d(x28)" % (slot2 * 4),
        "  j biq_mix_done",
        "biq_mix_fail:",
        "  addi x7, x0, 0x55",
        "  sw x7, %d(x28)" % (slot2 * 4),
        "biq_mix_done:",
    ]

    # ---- Section 3: mispredict storm, alternating taken/untaken; target is a branch ----
    slot3 = len(expected)
    expected.append(48)
    lines += [
        "  li x5, 32",
        "  li x7, 0",
        "biq_storm_loop:",
        "  andi x6, x5, 1",
        "  beqz x6, biq_storm_tgt_branch",
        "  addi x7, x7, 1",
        "  j biq_storm_join",
        "biq_storm_tgt_branch:",
        "  bne x0, x0, biq_storm_dead",    # branch right after target/flush
        "  addi x7, x7, 2",
        "biq_storm_join:",
        "  addi x5, x5, -1",
        "  bnez x5, biq_storm_loop",
        "  j biq_storm_done",
        "biq_storm_dead:",
        "  addi x7, x0, 0x66",
        "biq_storm_done:",
        "  sw x7, %d(x28)" % (slot3 * 4),
    ]

    # ---- Section 4: long backward loop with small body ----
    slot4 = len(expected)
    expected.append(112)
    lines += [
        "  li x5, 64",
        "  li x7, 0",
        "biq_long_loop:",
        "  addi x7, x7, 1",
        "  andi x6, x5, 3",
        "  beqz x6, biq_long_skip",
        "  addi x7, x7, 1",
        "biq_long_skip:",
        "  addi x5, x5, -1",
        "  bnez x5, biq_long_loop",
        "  sw x7, %d(x28)" % (slot4 * 4),
    ]

    emit_compare(lines, len(expected))
    lines += ["  j TEST_EXIT", COMMON_TAIL]
    lines += expected_table_block(expected)
    lines += [
        ".align 3",
        "vals_table:",
        "  .word " + ", ".join(str(x) for x in vals),
    ]
    return "\n".join(lines) + "\n"


def main():
    cases = {
        "p2a_branch_matrix": gen_branch_matrix,
        "p2a_branch_compress": gen_branch_compress,
        "p2a_branch_linksplit": gen_branch_linksplit,
        "p2a_biq_fill": gen_biq_fill,
    }
    for name, fn in cases.items():
        d = os.path.join(CASES, name)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, name + ".s")
        with open(p, "w") as f:
            f.write(fn())
        print("wrote", p)


if __name__ == "__main__":
    main()
