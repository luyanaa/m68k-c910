#!/usr/bin/env python3
"""T6 directed feature-vector builder (V1 matrix).

Declarative source of the directed feature corpus under
`core/nwisa/tests/feature/`.  Running this builder rewrites the case
directories and freezes expected.jsonl from the SRM simulator.  The cases
themselves are directed templates (not random); expected results always come
from the simulator, never from hand-computed values.

Usage:
  python3 core/nwisa/gen/feature_builder.py
  python3 core/nwisa/gen/feature_builder.py --write-dir DIR
"""

from __future__ import annotations

import json
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.spec import nwisa_spec as SPEC                    # noqa: E402
from nwisa.spec.formats.logical import LogicalProvider      # noqa: E402
from nwisa.asm.assembler import assemble_text               # noqa: E402
from nwisa.sim.simulator import Simulator                   # noqa: E402
from nwisa.sim.trace import trace_to_jsonl                  # noqa: E402
from nwisa.gen.coverage import compute_coverage             # noqa: E402
from nwisa.gen.spec_util import spec_meta                   # noqa: E402

MASK64 = (1 << 64) - 1


def _hx(v):
    return "0x%x" % (int(v) & MASK64)


def make_program(group_groups, max_bundle_ops=13):
    """Emit .bundle blocks from explicit groups of op-line strings.

    Groups are kept as group boundaries; a group longer than 13 ops is
    chunked, and bundles are split whenever the total op count would exceed
    max_bundle_ops (LogicalProvider cap).
    """
    bundles = []
    cur_groups = []
    cur_count = 0
    for g in group_groups:
        for i in range(0, len(g), max_bundle_ops):
            chunk = list(g[i:i + max_bundle_ops])
            if cur_count + len(chunk) > max_bundle_ops and cur_groups:
                bundles.append(cur_groups)
                cur_groups = []
                cur_count = 0
            cur_groups.append(chunk)
            cur_count += len(chunk)
    if cur_groups:
        bundles.append(cur_groups)
    out = []
    for groups in bundles:
        out.append(".bundle")
        for gi, g in enumerate(groups):
            if gi > 0:
                out.append(";;")
            for op in g:
                out.append("    " + op)
        out.append(".end")
    return "\n".join(out) + "\n"


def _dest_regs(start=10, count=13):
    regs = []
    r = start
    while len(regs) < count:
        if r not in (0, 31):
            regs.append("r%d" % r)
        r += 1
    return regs


# ---------------------------------------------------------------------------
# Positive directed cases
# ---------------------------------------------------------------------------
def build_positive_cases():
    cases = []

    def add(name, src, init=None):
        cases.append((name, src, init))

    # -- ALU / pseudo / immediate operands --------------------------------
    add("alu_wd_boundaries", """
.bundle
    li r1, 0x7fffffff
    li r2, 0x80000000
    li r3, 0xffffffffffffffff
    li r4, 0x8000000000000000
    li r5, 0x0000000100000000
;;
    add.w r6, r1, r2
    sub.w r7, r2, r1
    and.w r8, r1, r3
    or.w r9, r2, r5
    xor.w r10, r1, r3
    not.w r11, r2
.end
.bundle
    add.d r12, r3, r1
    sub.d r13, r4, r1
    and.d r14, r3, r5
    or.d r15, r4, r5
    xor.d r16, r3, r4
    not.d r17, r5
;;
    neg.w r18, r2
    mov.w r19, r4
    neg.d r20, r4
    mov.d r21, r3
.end
""")

    add("alu_immediates_small_literal", """
.bundle
    li r1, -32
    li r2, 31
    li r3, 0x7fffffff
    li r4, 0x80000000
    li r5, -2147483649
    li r6, 0x7fffffffffffffff
;;
    add.w r10, r1, -32
    sub.w r11, r2, 31
    and.d r12, r6, 0x00000000ffffffff
    or.d r13, r1, 0x000000000000000f
    xor.w r14, r3, 0xffffffff
    add.d r15, r6, 1
    sub.d r16, r4, 0x8000000000000000
.end
.bundle
    neg.d r17, r1
    mov.w r18, r3
    mov.d r19, 0x0123456789abcdef
.end
""")

    add("li_literal_boundaries", """
.bundle
    li r1, -32
    li r2, -1
    li r3, 0
    li r4, 1
    li r5, 31
    li r6, 32
    li r7, 0x7fffffff
    li r8, 0x80000000
    li r9, -2147483648
    li r10, -2147483649
    li r11, 0x7fffffffffffffff
    li r12, 0x8000000000000000
.end
.bundle
    li r13, -9223372036854775808
    li r14, 0x0123456789abcdef
    li r15, 0xffffffffffffffff
    li r16, 0x0000000100000000
    li r17, 0xffffffff00000000
    li r18, 0xfedcba9876543210
.end
""")

    # -- Shift amount masking edges ---------------------------------------
    def shift_cases():
        regs = _dest_regs(20, 12)
        amounts = [0, 1, 31, 32, 33, 63, 64, 65, 127, -1]
        groups = []
        idx = 0
        for mnem in ("sll", "srl", "sra"):
            for size in ("d", "w"):
                ops = []
                for amt in amounts:
                    d = regs[idx % len(regs)]
                    idx += 1
                    ops.append("%s.%s %s, r1, %d" % (mnem, size, d, amt))
                # split into groups <= 5 so the amount sweep is visible
                for i in range(0, len(ops), 5):
                    groups.append(ops[i:i + 5])
        # register shift amounts with boundary values
        init_regs = {
            "r1": _hx(0x8000000000000001),
            "r2": _hx(0),
            "r3": _hx(1),
            "r4": _hx(31),
            "r5": _hx(32),
            "r6": _hx(63),
            "r7": _hx(64),
            "r8": _hx(65),
            "r9": _hx(127),
            "r11": _hx(MASK64),
        }
        for mnem in ("sll", "srl", "sra"):
            for size in ("d", "w"):
                for amt_reg in ("r2", "r3", "r4", "r5", "r6", "r7", "r8",
                                "r9", "r11"):
                    d = regs[idx % len(regs)]
                    idx += 1
                    groups.append(
                        ["%s.%s %s, r1, %s" % (mnem, size, d, amt_reg)])
        return make_program(groups), {"gpr": init_regs}
    s_src, s_init = shift_cases()
    add("shift_amounts_boundaries", s_src, s_init)

    # -- Multiply / divide corners ----------------------------------------
    def mul_corners():
        vals = [
            0, 1, -1, (1 << 63), (1 << 63) - 1, 2, -2,
            (1 << 31), 0xffffffff, 0x7fffffff, 0x123456789,
        ]
        init = {"gpr": {("r%d" % (i + 1)): _hx(v)
                        for i, v in enumerate(vals)}}
        combos = [
            ("mul.w", "r1", "r2"), ("mul.w", "r3", "r4"),
            ("mul.w", "r8", "r9"), ("mul.w", "r8", "r3"),
            ("mul.d", "r4", "r4"), ("mul.d", "r3", "r3"),
            ("mul.d", "r5", "r5"), ("mul.d", "r10", "r11"),
            ("mulh.d", "r4", "r4"), ("mulh.d", "r3", "r5"),
            ("mulh.d", "r11", "r11"),
            ("mulhu.d", "r3", "r3"), ("mulhu.d", "r4", "r5"),
            ("mulhu.d", "r11", "r11"),
            ("mulhsu.d", "r4", "r3"), ("mulhsu.d", "r3", "r4"),
            ("mulhsu.d", "r5", "r11"),
        ]
        regs = _dest_regs(20, 13)
        groups = []
        for i in range(0, len(combos), 6):
            ops = []
            for j, (mn, a, b) in enumerate(combos[i:i + 6]):
                ops.append("%s %s, %s, %s" % (mn, regs[j], a, b))
            groups.append(ops)
        return make_program(groups), init
    m_src, m_init = mul_corners()
    add("mul_corners_boundaries", m_src, m_init)

    def div_corners():
        vals = [
            0, 1, -1, 2, -2, (1 << 63), (1 << 63) - 1,
            (1 << 31), (1 << 31) - 1, 0xffffffff, 42, -7,
        ]
        init = {"gpr": {("r%d" % (i + 1)): _hx(v)
                        for i, v in enumerate(vals)}}
        pairs = [
            ("r1", "r1"),   # 0 / 0
            ("r2", "r1"),   # x / 0
            ("r5", "r1"),   # INT_MIN / 0
            ("r6", "r3"),   # INT_MIN / -1
            ("r8", "r3"),   # INT_MIN32 / -1 (.w)
            ("r4", "r3"),   # 2 / -1
            ("r12", "r4"),  # -7 / 2
            ("r11", "r5"),  # 42 / -2
            ("r10", "r9"),  # all-ones / INT_MAX32
            ("r5", "r2"),   # INT_MIN / 1
            ("r9", "r4"),   # INT_MAX32 / 2
            ("r12", "r11"), # -7 / 42
        ]
        regs = _dest_regs(20, 13)
        groups = []
        idx = 0
        for sz in ("d", "w"):
            for mnem in ("div", "divu", "rem", "remu"):
                for (a, b) in pairs[:8] if sz == "w" else pairs:
                    d = regs[idx % len(regs)]
                    idx += 1
                    groups.append(["%s.%s %s, %s, %s"
                                   % (mnem, sz, d, a, b)])
        return make_program(groups), init
    d_src, d_init = div_corners()
    add("div_rem_corners_boundaries", d_src, d_init)

    # -- Memory alignment edges -------------------------------------------
    def mem_align_ld():
        sizes = ["b", "bu", "h", "hu", "w", "wu", "d"]
        nbytes = {"b": 1, "bu": 1, "h": 2, "hu": 2,
                  "w": 4, "wu": 4, "d": 8}
        regs = _dest_regs(10, 22)
        ops = []
        idx = 0
        for sz in sizes:
            for off in range(nbytes[sz]):
                ops.append("ld.%s %s, [r1+%d]"
                           % (sz, regs[idx % len(regs)], off))
                idx += 1
        src = make_program([ops[:13], ops[13:]])
        init = {
            "gpr": {"r1": _hx(0x5000)},
            "mem": [{"addr": _hx(0x5000),
                     "bytes": "".join("%02x" % ((i * 7 + 0x11) & 0xff)
                                      for i in range(64))}],
        }
        return src, init
    ml_src, ml_init = mem_align_ld()
    add("memory_alignment_loads_all_sizes", ml_src, ml_init)

    def mem_align_st():
        sizes = ["b", "h", "w", "d"]
        nbytes = {"b": 1, "h": 2, "w": 4, "d": 8}
        ops = []
        for sz in sizes:
            for off in range(nbytes[sz]):
                ops.append("st.%s r2, [r1+%d]" % (sz, off))
        src = make_program([ops[:13], ops[13:]])
        src += """
.bundle
    ld.d r10, [r1+0]
    ld.d r11, [r1+8]
    ld.h r12, [r1+1]
    ld.wu r13, [r1+3]
.end
"""
        init = {
            "gpr": {"r1": _hx(0x6000), "r2": _hx(0x1122334455667788)},
            "mem": [{"addr": _hx(0x6000),
                     "bytes": "00" * 32}],
        }
        return src, init
    ms_src, ms_init = mem_align_st()
    add("memory_alignment_stores_all_sizes", ms_src, ms_init)

    def mem_indexed():
        regs = _dest_regs(10, 10)
        ops = []
        idx = 0
        for sz in ("b", "bu", "h", "hu", "w", "wu", "d"):
            ops.append("ldx.%s %s, [r4+r5]"
                       % (sz, regs[idx % len(regs)]))
            idx += 1
        for sz in ("b", "h", "w", "d"):
            ops.append("stx.%s r2, [r4+r5]" % sz)
        for sz in ("w", "d"):
            ops.append("ldx.%s %s, [r4+r8]"
                       % (sz, regs[idx % len(regs)]))
            idx += 1
        for sz in ("h", "d"):
            ops.append("stx.%s r2, [r4+r8]" % sz)
        src = make_program([ops[:13], ops[13:]])
        src += """
.bundle
    ld.d r30, [r4+3]
    ld.d r32, [r4+0]
.end
"""
        init = {
            "gpr": {"r4": _hx(0x7000), "r5": _hx(3), "r8": _hx(0),
                    "r2": _hx(0xa1b2c3d4e5f60718)},
            "mem": [{"addr": _hx(0x7000),
                     "bytes": "".join("%02x" % ((i * 13 + 5) & 0xff)
                                      for i in range(64))}],
        }
        return src, init
    mi_src, mi_init = mem_indexed()
    add("memory_indexed_all_sizes_misaligned", mi_src, mi_init)

    add("memory_be_le_cross_checks", """
.bundle
    ld.b r10, [r1+0]
    ld.bu r11, [r1+0]
    ld.b.be r12, [r1+0]
    ld.bu.be r13, [r1+0]
    ld.h r14, [r1+0]
    ld.hu r15, [r1+0]
    ld.h.be r16, [r1+0]
    ld.hu.be r17, [r1+0]
    ld.w r18, [r1+0]
    ld.wu r19, [r1+0]
    ld.w.be r20, [r1+0]
    ld.wu.be r21, [r1+0]
.end
.bundle
    ld.d r22, [r1+0]
    ld.d.be r23, [r1+0]
;;
    st.d r2, [r4+0]
    st.d.be r3, [r4+8]
    st.w r2, [r4+16]
    st.w.be r3, [r4+20]
    st.h r2, [r4+24]
    st.h.be r3, [r4+26]
    st.b r2, [r4+28]
    st.b.be r3, [r4+29]
.end
.bundle
    ld.d r24, [r4+0]
    ld.d r25, [r4+8]
    ld.d.be r26, [r4+0]
    ld.d.be r27, [r4+8]
    ld.wu r28, [r4+16]
    ld.wu r29, [r4+20]
    ld.hu r30, [r4+24]
    ld.hu r32, [r4+26]
    ld.bu r33, [r4+28]
    ld.bu r34, [r4+29]
.end
""", {
        "gpr": {
            "r1": _hx(0x8000),
            "r4": _hx(0x8100),
            "r2": _hx(0x1122334455667788),
            "r3": _hx(0xa1b2c3d4e5f60718),
        },
        "mem": [{"addr": _hx(0x8000),
                 "bytes": "000102030405060708090a0b0c0d0e0f"}],
    })

    def mem_modifiers_all():
        ops = []
        dregs = _dest_regs(10, 16)
        idx = 0
        for mnem in ("ld", "ldx"):
            for mod in ("be", "aq", "rl", "so"):
                d = dregs[idx % len(dregs)]
                idx += 1
                if mnem == "ld":
                    ops.append("ld.d.%s %s, [r4+0]" % (mod, d))
                else:
                    ops.append("ldx.d.%s %s, [r4+r8]" % (mod, d))
        for mnem in ("st", "stx"):
            for mod in ("be", "aq", "rl", "so"):
                if mnem == "st":
                    ops.append("st.d.%s r2, [r4+0]" % mod)
                else:
                    ops.append("stx.d.%s r2, [r4+r8]" % mod)
        ops.append("ld.d.be.aq r40, [r4+0]")
        ops.append("st.w.be.rl r2, [r4+0]")
        src = make_program([ops[:13], ops[13:]])
        init = {
            "gpr": {"r4": _hx(0x8200), "r8": _hx(0),
                    "r2": _hx(0x0102030405060708)},
            "mem": [{"addr": _hx(0x8200),
                     "bytes": "ffeeddccbbaa99887766554433221100"}],
        }
        return src, init
    mm_src, mm_init = mem_modifiers_all()
    add("memory_modifiers_all_mnemonics", mm_src, mm_init)

    add("memory_same_bundle_forwarding", """
.bundle
    st.b r2, [r1+1]
    st.w r3, [r1+2]
;;
    ld.h r10, [r1+0]
    ld.d r11, [r1+0]
    st.d r2, [r1+0]
;;
    ld.d r12, [r1+0]
.end
.bundle
    st.b r2, [r1+4]
    st.b r3, [r1+4]
    st.w r2, [r1+16]
    ld.w r13, [r1+16]
;;
    ld.bu r14, [r1+4]
;;
    ld.wu r15, [r1+16]
.end
""", {
        "gpr": {
            "r1": _hx(0x9000),
            "r2": _hx(0x1122334455667788),
            "r3": _hx(0xaabbccddeeff0011),
        },
        "mem": [{"addr": _hx(0x9000), "bytes": "00" * 48}],
    })

    # -- Predicates / cmp / sel / guards -----------------------------------
    add("predicates_cmp_all_conditions", """
.bundle
    cmp.eq.d p2, r1, r2
    cmp.ne.d p4, r1, r2
    cmp.lt.d p6, r1, r2
    cmp.le.d p8, r1, r2
    cmp.gt.d p10, r1, r2
    cmp.ge.d p12, r1, r2
    cmp.ltu.d p14, r1, r2
    cmp.leu.d p16, r1, r2
    cmp.gtu.d p18, r1, r2
    cmp.geu.d p20, r1, r2
.end
.bundle
    cmp.eq.w p2, r3, r4
    cmp.ne.w p4, r3, r4
    cmp.lt.w p6, r3, r4
    cmp.le.w p8, r3, r4
    cmp.gt.w p10, r3, r4
    cmp.ge.w p12, r3, r4
    cmp.ltu.w p14, r3, r4
    cmp.leu.w p16, r3, r4
    cmp.gtu.w p18, r3, r4
    cmp.geu.w p20, r3, r4
.end
.bundle
    cmp.eq.w p22, r5, r6
    cmp.eq.d p24, r5, r6
    cmp.lt.w p26, r7, r8
    cmp.ltu.w p28, r7, r8
    cmp.lt.d p30, r1, r2
.end
""", {
        "gpr": {
            "r1": _hx(0x8000000000000000),  # INT64_MIN
            "r2": _hx(0x7fffffffffffffff),  # INT64_MAX
            "r3": _hx(0xffffffff80000000),  # low32 INT32_MIN
            "r4": _hx(0x000000007fffffff),  # low32 INT32_MAX
            "r5": _hx(0x1234567800000005),
            "r6": _hx(0x0000000000000005),  # .w equal, .d unequal
            "r7": _hx(0x0000000080000000),
            "r8": _hx(0x000000007fffffff),
        },
    })

    add("predicate_pair_atomicity", """
.bundle
    li r1, 5
    li r2, 5
;;
    cmp.eq.d p2, r1, r2
;;
    cmp.lt.d p4, r1, r2
.end
""")

    add("predicate_logic_identities", """
.bundle
    pand p10, p2, p3
    pand p11, p4, p5
    pand p12, p6, p7
    por p13, p2, p3
    por p14, p8, p9
    pxor p15, p2, p3
    pxor p16, p6, p7
    pnot p17, p2
    pnot p18, p6
    pmov p19, p3
    pmov p20, p8
    pnot p21, p0
    pmov p22, p0
.end
.bundle
    pand p24, p0, p3
    por p25, p0, p2
    pxor p26, p4, p4
    pmov p27, p17
    pnot p28, p17
    pand p29, p6, p7
    por p30, p8, p9
    pxor p31, p2, p3
.end
""", {
        "pr": {
            "p2": 0, "p3": 1,
            "p4": 1, "p5": 0,
            "p6": 1, "p7": 1,
            "p8": 0, "p9": 0,
        },
    })

    add("predicate_sel_both_arms", """
.bundle
    sel.d r3, p2, r1, r2
    sel.d r4, p3, r1, r2
    sel.d r5, p0, r1, r2
    sel.d r6, p2, 5, -3
    sel.d r7, p3, 5, -3
    sel.d r8, p2, r1, 0x8000000000000000
.end
.bundle
    cmp.lt.d p4, r1, r2
;;
    sel.d r9, p4, r1, r2
    sel.d r10, p5, r1, r2
.end
""", {
        "gpr": {"r1": _hx(0x0123456789abcdef),
                "r2": _hx(0xfedcba9876543210)},
        "pr": {"p2": 1, "p3": 0},
    })

    add("guard_semantics_whitelist", """
.bundle
    (p2) add.w r1, r10, r11
    (p3) sub.w r2, r10, r11
    (p2) and.d r3, r10, r11
    (p3) or.d r4, r10, r11
    (p2) xor.d r5, r10, r11
    (p3) not.d r6, r10
    (p2) sll.d r7, r10, r11
    (p3) srl.d r8, r10, r11
    (p2) sra.d r9, r10, r11
    (p3) neg.w r12, r10
    (p2) mov.d r13, r10
.end
.bundle
    (p0) add.d r20, r0, 5
    (!p2) add.d r21, r0, 6
    (!p3) add.d r22, r0, 7
.end
""", {
        "gpr": {"r10": _hx(0x8123456789abcdef),
                "r11": _hx(3)},
        "pr": {"p2": 0, "p3": 1},
    })

    # -- Group visibility / @n scoping ------------------------------------
    add("group_visibility_cross_group_raw_war_self_rmw", """
.bundle
    li r1, 10
    li r2, 20
    li r5, 10
;;
    add.d r3, r1, r2
    add.d r1, r1, 5
    li r5, 99
;;
    add.d r4, r3, r5
    add.d r6, r1, r2
.end
.bundle
    li r7, 1
;;
    li r7, 2
;;
    add.d r8, r7, r0
.end
""")

    add("temp_scope_cross_group_fanout", """
.bundle
    li @0, 11
    add.d @1, @0, @0
;;
    add.d @2, @1, @0
    add.d @3, @0, @1
;;
    add.d r1, @2, @3
    add.d r2, @2, @2
    add.d r3, @0, @3
.end
.bundle
    li @0, 22
;;
    add.d r4, @0, r0
;;
    add.d @7, r4, r0
;;
    add.d r5, @7, @0
.end
""")

    add("temp_window_high_indices", """
.bundle
    li @0, 1
    li @1, 2
    li @2, 3
    li @3, 4
    li @4, 5
    li @5, 6
    li @6, 7
    li @7, 8
    li @8, 9
    li @9, 10
    li @15, 16
;;
    add.d r1, @0, @15
    add.d r2, @9, @15
.end
.bundle
    li @14, 100
    li @15, 200
;;
    add.d r3, @14, @15
    add.d r4, @15, @15
.end
""")

    # -- Carry chains -----------------------------------------------------
    add("carry_128_192_multiprecision_add_sub", """
.bundle
    add.c r10, p2, r20, r30
;;
    adc r11, p3, r21, r31, p2
;;
    adc r12, p4, r22, r32, p3
.end
.bundle
    sub.c r13, p5, r20, r30
;;
    sbc r14, p6, r21, r32, p5
;;
    sbc r15, p7, r22, r31, p6
.end
.bundle
    sub.c r16, p8, r23, r26
;;
    sbc r17, p9, r24, r27, p8
;;
    sbc r18, p10, r25, r28, p9
.end
""", {
        "gpr": {
            "r20": _hx(0xffffffffffffffff),
            "r21": _hx(0xffffffffffffffff),
            "r22": _hx(1),
            "r30": _hx(1),
            "r31": _hx(0xffffffffffffffff),
            "r32": _hx(0xffffffffffffffff),
            "r23": _hx(0), "r24": _hx(0), "r25": _hx(0),
            "r26": _hx(1), "r27": _hx(0), "r28": _hx(0),
        },
    })

    add("carry_cin_edges", """
.bundle
    add.c r10, p2, r1, r2
;;
    adc r11, p3, r1, r2, p0
;;
    adc r12, p4, r1, r2, p10
;;
    adc r13, p5, r1, r2, p11
;;
    adc r14, p6, r4, r4, p4
;;
    sub.c r15, p7, r4, r5
;;
    sbc r16, p8, r4, r5, p0
;;
    sbc r17, p9, r4, r5, p10
;;
    sbc r18, p12, r4, r5, p11
.end
""", {
        "gpr": {
            "r1": _hx(MASK64), "r2": _hx(1), "r3": _hx(0),
            "r4": _hx(5), "r5": _hx(5),
        },
        "pr": {"p10": 1, "p11": 0},
    })

    # -- Atomics ----------------------------------------------------------
    add("atomics_lr_sc_success_sequences", """
.bundle
    lr.w r1, [r10]
;;
    sc.w r2, r11, [r10]
;;
    ld.w r3, [r10+0]
    ld.wu r4, [r10+0]
.end
.bundle
    lr.d r5, [r12]
;;
    sc.d r6, r13, [r12]
;;
    ld.d r7, [r12+0]
.end
.bundle
    lr.w.aq r8, [r20]
;;
    sc.w.rl r9, r14, [r20]
;;
    lr.d.rl r15, [r21]
;;
    sc.d.aq r16, r17, [r21]
.end
""", {
        "gpr": {
            "r10": _hx(0x3000), "r12": _hx(0x3008),
            "r20": _hx(0x3000), "r21": _hx(0x3008),
            "r11": _hx(0x0000000080000001),
            "r13": _hx(0x1122334455667788),
            "r14": _hx(0xdeadbeef),
            "r17": _hx(0x0123456789abcdef),
        },
        "mem": [{"addr": _hx(0x3000),
                 "bytes": "10000000000000002000000000000000"}],
    })

    add("atomics_lr_sc_fail_paths", """
.bundle
    sc.w r1, r11, [r10]
;;
    lr.w r2, [r10]
;;
    sc.w r3, r11, [r30]
;;
    sc.w r4, r11, [r10]
;;
    ld.w r5, [r10+0]
.end
""", {
        "gpr": {
            "r10": _hx(0x3000), "r30": _hx(0x3040),
            "r11": _hx(0x11223344),
        },
        "mem": [{"addr": _hx(0x3000),
                 "bytes": "0000000000000010"}],
    })

    add("atomics_sc_force_fail", """
.bundle
    lr.d r1, [r10]
;;
    sc.d r2, r11, [r10]
;;
    ld.d r3, [r10]
.end
""", {
        "gpr": {"r10": _hx(0x3000),
                "r11": _hx(0x1122334455667788)},
        "mem": [{"addr": _hx(0x3000),
                 "bytes": "0100000000000000"}],
        "sc_force_fail": True,
    })

    def amo_semantics():
        old_vals = [
            0xffffffffffffffff, 0x8000000000000000,
            0x7fffffffffffffff, 0x0000000000000000,
            0x0000000080000000, 0xffffffff80000000,
            0x1111222233334444, 0xaaaabbbbccccdddd,
            0x0000000000000001,
        ]
        data_vals = [
            0x0000000000000001, 0xffffffffffffffff,
            0x7fffffffffffffff, 0x8000000000000000,
            0x1111111111111111, 0x0000000080000001,
            0xdeadbeefcafebabe, 0x5555555555555555,
            0x00000000ffffffff,
        ]
        init_gpr = {}
        for i in range(9):
            init_gpr["r%d" % (20 + i)] = _hx(data_vals[i])
        for i in range(18):
            init_gpr["r%d" % (40 + i)] = _hx(0x4000 + i * 8)
        mem_bytes = []
        for i in range(18):
            v = old_vals[i % len(old_vals)]
            for k in range(8):
                mem_bytes.append("%02x" % ((v >> (8 * k)) & 0xff))
        ops = []
        dregs = _dest_regs(1, 18)
        for i, aop in enumerate(SPEC.AMO_OPS):
            for j, sz in enumerate(("d", "w")):
                idx = i * 2 + j
                mod = ""
                if idx == 2:
                    mod = ".aq"
                elif idx == 7:
                    mod = ".rl"
                elif idx == 11:
                    mod = ".aq"
                elif idx == 16:
                    mod = ".rl"
                ops.append("amo%s.%s%s %s, r%d, [r%d]"
                           % (aop, sz, mod, dregs[idx],
                              20 + (idx % len(data_vals)), 40 + idx))
        src = make_program([ops[:9], ops[9:]])
        return src, {
            "gpr": init_gpr,
            "mem": [{"addr": _hx(0x4000),
                     "bytes": "".join(mem_bytes)}],
        }
    amo_src, amo_init = amo_semantics()
    add("atomics_amo_all_ops_semantics", amo_src, amo_init)

    def amo_modifiers():
        ops = []
        dregs = _dest_regs(1, 18)
        init_gpr = {
            "r40": _hx(0x4000), "r41": _hx(0x4008),
            "r20": _hx(0x0102030405060708),
            "r21": _hx(0x1122334455667788),
        }
        idx = 0
        for aop in SPEC.AMO_OPS:
            ops.append("amo%s.w.aq %s, r20, [r40]"
                       % (aop, dregs[idx]))
            idx += 1
            ops.append("amo%s.d.rl %s, r21, [r41]"
                       % (aop, dregs[idx]))
            idx += 1
        src = make_program([ops[:13], ops[13:]])
        return src, {
            "gpr": init_gpr,
            "mem": [{"addr": _hx(0x4000), "bytes": "00" * 16}],
        }
    amod_src, amod_init = amo_modifiers()
    add("atomics_modifiers_aq_rl_all_ops", amod_src, amod_init)

    # -- Control flow -----------------------------------------------------
    add("branch_guard_taken_not_taken", """
main:
.bundle
    cmp.eq.d p2, r1, r2
.end
b1:
.bundle
    add.d r3, r0, 1
;;
    (p3) jmp bad
.end
b2:
.bundle
    add.d r4, r0, 2
;;
    (p2) jmp hit
.end
bad:
.bundle
    add.d r5, r0, 99
.end
hit:
.bundle
    add.d r6, r0, 3
;;
    (p0) jmp done
.end
skip_done:
.bundle
    add.d r7, r0, 99
.end
done:
.bundle
    nop
.end
""", {"gpr": {"r1": 5, "r2": 5}})

    add("control_flow_call_ret_nesting", """
main:
.bundle
    call outer
.end
after_outer:
.bundle
    add.d r1, r0, 1
;;
    ebreak
.end
outer:
.bundle
    mov.d r10, r31
;;
    call inner
.end
after_inner:
.bundle
    mov.d r31, r10
;;
    ret
.end
inner:
.bundle
    add.d r2, r0, 2
;;
    ret
.end
""")

    add("control_flow_guarded_call", """
.bundle
    (p3) call func
.end
after_false:
.bundle
    add.d r1, r0, 5
;;
    (p2) call func
.end
after_true:
.bundle
    add.d r2, r0, 7
;;
    ebreak
.end
func:
.bundle
    add.d r3, r3, 1
;;
    ret
.end
""", {"pr": {"p2": 1, "p3": 0}})

    add("control_flow_indirect_jmp_and_temp", """
main:
.bundle
    mov.d r10, target
;;
    jmp r10
.end
skip:
.bundle
    add.d r1, r0, 99
.end
target:
.bundle
    mov.d @0, target2
;;
    jmp @0
.end
skip2:
.bundle
    add.d r2, r0, 99
.end
target2:
.bundle
    jmp 32
.end
skip3:
.bundle
    add.d r3, r0, 99
.end
target3:
.bundle
    add.d r4, r0, 42
;;
    ebreak
.end
""")

    add("control_flow_call_immediate", """
.bundle
    call 32
.end
after_call:
.bundle
    add.d r1, r0, 1
;;
    ebreak
.end
func:
.bundle
    add.d r2, r0, 2
;;
    ret
.end
""")

    add("system_fence_ifence_nop", """
.bundle
    fence
    ifence
    nop
;;
    li r1, 0x2a
.end
.bundle
    nop
.end
""")

    # -- Exceptions / traps -----------------------------------------------
    add("exc_fault_slot0", """
.bundle
    ld.d r1, [r2+0]
    add.d r3, r0, 1
    st.d r5, [r2+8]
.end
""", {
        "gpr": {"r2": _hx(0x4000), "r5": _hx(0x55)},
        "mem": [{"addr": _hx(0x4008), "bytes": "1122334455667788"}],
        "fault_ranges": [[_hx(0x4000), _hx(0x4007)]],
    })

    add("exc_fault_slot_multi_group_rollback", """
.bundle
    add.d r5, r0, 1
    li r6, 7
;;
    cmp.eq.d p2, r5, r6
    st.d r5, [r2+0]
    st.d r6, [r2+8]
;;
    ld.d r7, [r2+0]
    nop
    ld.d r8, [r2+16]
.end
""", {
        "gpr": {"r2": _hx(0x4000), "r9": _hx(0x77)},
        "pr": {"p2": 1, "p3": 0},
        "mem": [{"addr": _hx(0x4000), "bytes": "aabbccddeeff0011"}],
        "fault_ranges": [[_hx(0x4010), _hx(0x4017)]],
    })

    add("exc_earliest_fault_store_before_load", """
.bundle
    add.d r1, r0, 3
    st.d r5, [r2+0]
    add.d r3, r0, 4
    ld.d r4, [r2+16]
.end
""", {
        "gpr": {"r2": _hx(0x4000)},
        "mem": [{"addr": _hx(0x4000), "bytes": "0102030405060708"}],
        "fault_ranges": [[_hx(0x4000), _hx(0x4007)],
                         [_hx(0x4010), _hx(0x4017)]],
    })

    add("exc_earliest_fault_load_before_store", """
.bundle
    ld.d r1, [r2+0]
    add.d r4, r0, 1
    st.d r5, [r3+0]
.end
""", {
        "gpr": {"r2": _hx(0x4000), "r3": _hx(0x4020)},
        "fault_ranges": [[_hx(0x4000), _hx(0x4007)],
                         [_hx(0x4020), _hx(0x4027)]],
    })

    add("exc_fault_wins_over_syscall_first", """
.bundle
    syscall
    ld.d r1, [r2+0]
.end
""", {
        "gpr": {"r2": _hx(0x4000)},
        "fault_ranges": [[_hx(0x4000), _hx(0x4007)]],
    })

    add("exc_fault_wins_over_syscall_later", """
.bundle
    ld.d r1, [r2+0]
    syscall
.end
""", {
        "gpr": {"r2": _hx(0x4000)},
        "fault_ranges": [[_hx(0x4000), _hx(0x4007)]],
    })

    add("exc_syscall_commits_and_trap_return", """
.bundle
    add.d r1, r0, 5
;;
    st.d r1, [r2+0]
    syscall
.end
next:
.bundle
    nop
.end
""", {
        "gpr": {"r2": _hx(0x4100)},
        "mem": [{"addr": _hx(0x4100), "bytes": "00" * 8}],
    })

    add("exc_ebreak_with_branch_trap_return", """
.bundle
    li r1, 3
;;
    syscall
;;
    (p2) jmp target
.end
skip:
.bundle
    add.d r9, r0, 99
.end
target:
.bundle
    add.d r2, r0, 7
.end
""", {"pr": {"p2": 1}})

    add("exc_ebreak_trap_commit", """
.bundle
    add.d r1, r0, 9
;;
    ebreak
.end
next:
.bundle
    add.d r2, r0, 1
.end
""")

    add("exc_misaligned_lr_fault", """
.bundle
    add.d r1, r0, 1
    lr.d r2, [r3]
.end
""", {"gpr": {"r3": _hx(0x4004)}})

    add("exc_misaligned_sc_and_amo_fault", """
.bundle
    sc.w r1, r2, [r3]
;;
    amoand.w r4, r2, [r3]
.end
""", {"gpr": {"r3": _hx(0x4002), "r2": 7}})

    add("exc_misaligned_amo_fault", """
.bundle
    add.d r1, r0, 1
;;
    amoand.w r2, r3, [r4]
.end
""", {"gpr": {"r4": _hx(0x4002), "r3": 7}})

    return cases


# ---------------------------------------------------------------------------
# Negative directed cases (error codes not yet covered by existing negative/)
# ---------------------------------------------------------------------------
def build_negative_cases():
    cases = []

    def add(name, src, codes, provider=None):
        exp = {"error_codes": sorted(codes)}
        if provider is not None:
            exp["provider"] = provider
        cases.append((name, src, exp))

    # Existing core/nwisa/tests/negative/ already covers 21/22 codes; E_SYNTAX
    # is the only uncovered code.  Add multiple syntax variants.
    add("syntax_unbalanced_bracket", """
.bundle
    ld.d r1, [r2+0
.end
""", ["E_SYNTAX"])

    add("syntax_inline_group_separator", """
.bundle
    add.d r1, r2, r3 ;; add.d r4, r5, r6
.end
""", ["E_SYNTAX"])

    add("syntax_unknown_directive", """
.frobnicate 1
.bundle
    nop
.end
""", ["E_SYNTAX"])

    add("syntax_malformed_guard", """
.bundle
    (q2) add.d r1, r2, r3
.end
""", ["E_SYNTAX"])

    add("syntax_label_colon_inline", """
main: add.d r1, r2, r3
""", ["E_SYNTAX"])

    add("syntax_empty_operand", """
.bundle
    add.d r1, , r2
.end
""", ["E_SYNTAX"])

    return cases


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def _write_json(path, obj):
    with open(path, "w") as f:
        f.write(json.dumps(obj, indent=2, sort_keys=True,
                           ensure_ascii=True) + "\n")


def build(out_dir, verbose=True):
    cases_dir = os.path.join(out_dir, "cases")
    neg_dir = os.path.join(out_dir, "negative")
    for d in (cases_dir, neg_dir):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)

    positives = build_positive_cases()
    case_sources = []
    for name, src, init in positives:
        res = assemble_text(src, source_name=name + ".nwisa")
        if not res["ok"]:
            raise AssertionError("feature case %s assembly failed: %s"
                                 % (name, [str(e) for e in res["errors"]]))
        ir = json.loads(res["ir_json"])
        recs1 = Simulator(ir, init=init, tag=name).run()
        recs2 = Simulator(json.loads(res["ir_json"]), init=init,
                          tag=name).run()
        line1 = trace_to_jsonl(recs1)
        line2 = trace_to_jsonl(recs2)
        if line1 != line2:
            raise AssertionError("feature case %s non-deterministic" % name)
        cdir = os.path.join(cases_dir, name)
        os.makedirs(cdir)
        with open(os.path.join(cdir, "case.nwisa"), "w") as f:
            f.write(src)
        if init is not None:
            _write_json(os.path.join(cdir, "init.json"), init)
        with open(os.path.join(cdir, "expected.jsonl"), "w") as f:
            f.write(line1)
        case_sources.append((name, src))
        if verbose:
            print("  FEATURE FREEZE %-42s records=%d" % (name, len(recs1)))

    negatives = build_negative_cases()
    for name, src, exp in negatives:
        prov_cfg = exp.get("provider")
        prov = LogicalProvider(**prov_cfg) if prov_cfg else None
        res = assemble_text(src, source_name=name + ".nwisa", catalog=prov)
        if res["ok"]:
            raise AssertionError("negative feature case %s assembled OK"
                                 % name)
        codes = sorted(e.code for e in res["errors"])
        want = sorted(exp["error_codes"])
        if codes != want:
            raise AssertionError("negative feature case %s codes %s != %s"
                                 % (name, codes, want))
        cdir = os.path.join(neg_dir, name)
        os.makedirs(cdir)
        with open(os.path.join(cdir, "case.nwisa"), "w") as f:
            f.write(src)
        _write_json(os.path.join(cdir, "expect.json"), exp)
        if verbose:
            print("  FEATURE NEG    %-42s %s" % (name, ",".join(codes)))

    cov = compute_coverage(case_sources)
    cov["spec"] = spec_meta()
    _write_json(os.path.join(out_dir, "coverage_matrix.json"), cov)
    if cov["gaps"]:
        raise AssertionError("feature coverage gaps: %s" % cov["gaps"])
    if verbose:
        print("coverage: op_size=%d/%d cmp=%d/%d mods=%d/%d guards=%d/%d"
              % (cov["covered_count"]["op_size"],
                 cov["required_count"]["op_size"],
                 cov["covered_count"]["cmp_cond_size"],
                 cov["required_count"]["cmp_cond_size"],
                 cov["covered_count"]["modifiers"],
                 cov["required_count"]["modifiers"],
                 cov["covered_count"]["guardable"],
                 cov["required_count"]["guardable"]))
    return cov


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out_dir = os.path.join(_CORE, "nwisa", "tests", "feature")
    if "--write-dir" in argv:
        i = argv.index("--write-dir")
        out_dir = argv[i + 1]
    build(out_dir)
    print("feature corpus written to %s" % out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
