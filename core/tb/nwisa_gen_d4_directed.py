#!/usr/bin/env python3
"""Generate D4 directed mapping/expansion vectors (JSONL).

Covers every op-class and expansion shape of contract section 7:
  * ALU/shift/mul/div .w/.d with 0/1/2 immediate sources, guards p0/p1/p31;
  * carry add.c/adc/sub.c/sbc with cout/cin (incl p0 cin);
  * predicate logic pand/por/pxor/pnot/pmov;
  * cmp all 10 conds .w/.d incl dual-immediate materialization;
  * sel.d pred p0/p1 and dual immediates;
  * ld/ldx/st/stx all sizes/modifiers incl st rt immediate materialization;
  * lr/sc .w/.d aq/rl; AMO full 9-op family .w/.d aq/rl/alias/r0;
  * jmp direct/indirect/guarded, call guarded, ret;
  * syscall/ebreak/fence/ifence/nop (serial/CF/trap macro_t);
  * D-half operations (all 9 functions, .w/.d, GPR/SIMM/dual-SIMM);
  * 13-AMO worst-case expansion bundle (N=52).

Deterministic (fixed order, LF, no timestamps); --check verifies bytes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.dirname(HERE)
for _p in (CORE, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nwisa.enc import encoder as ENC          # noqa: E402
from nwisa.spec import nwisa_spec as SPEC     # noqa: E402
import nwisa_golden_decode as GD              # noqa: E402

OUT_PATH = os.path.join(HERE, "nwisa_d4_directed.jsonl")


def r(n):
    return {"kind": "ARCH_REG", "value": "r%d" % n, "width": 64}


def t(n):
    return {"kind": "LOCAL_TEMP", "value": "@%d" % n, "width": 64}


def p(n, dst=False):
    return {"kind": "PRED_DST" if dst else "PRED_REG",
            "value": "p%d" % n, "width": 1}


def imm(v, w=32):
    return {"kind": "IMM", "value": v, "width": w}


def mem(mode, base, index=None, disp=0):
    return {"kind": "MEM",
            "value": {"mode": mode, "base": "r%d" % base,
                      "index": None if index is None else "r%d" % index,
                      "disp": disp},
            "width": 64}


def op(mnem, operands=None, guard=None, suffixes=None):
    return {"mnemonic": mnem, "ext": "base", "guard": guard,
            "suffixes": dict(suffixes or {}), "operands": list(operands or []),
            "hints": {}, "decisions": {}}


def bundle(ops):
    return {"groups": [{"ops": list(ops)}]}


def build():
    prov = ENC.BinaryFormatProvider()
    rows = []

    def add(cid, ops_or_bundle, fmt=None):
        b = ops_or_bundle if isinstance(ops_or_bundle, dict) else bundle(ops_or_bundle)
        blob = prov.encode(b, fmt)
        blob = bytes(blob)
        gd = GD.golden_decode(blob, pc=0x80000000, len_bytes=len(blob))
        if not gd["accept"]:
            raise AssertionError("%s encoded but golden rejected %s"
                                 % (cid, gd["rule_id"]))
        rows.append({
            "case_id": cid,
            "bundle_hex": blob.hex(),
            "pc": "0x80000000",
            "len_bytes": len(blob),
            "fmt": gd["decode"]["fmt"],
            "expect": "accept",
            "expected_rule_id": None,
            "expected_exception_class": "NONE",
            "source": "core/tb/nwisa_gen_d4_directed.py",
        })
        return gd

    # ---- ALU / shift / mul / div ------------------------------------------
    for mn in ("add", "sub", "and", "or", "xor"):
        for sz in ("w", "d"):
            m = "%s.%s" % (mn, sz)
            add("alu.%s.reg" % m, [op(m, [r(1), r(2), r(3)])])
            add("alu.%s.imm_ra" % m, [op(m, [r(1), imm(-7), r(2)])])
            add("alu.%s.imm_rb" % m, [op(m, [r(1), r(2), imm(9)])])
            add("alu.%s.imm_both" % m, [op(m, [r(1), imm(10), imm(-20)])])
            add("alu.%s.guard_p1" % m,
                [op(m, [r(1), r(2), r(3)], guard="p1")])
            add("alu.%s.guard_p31_imm" % m,
                [op(m, [r(1), imm(5), r(2)], guard="p31")])
            add("alu.%s.guard_p0" % m,
                [op(m, [r(1), r(2), r(3)], guard="p0")])
            add("alu.%s.dst_r0" % m, [op(m, [r(0), r(2), r(3)])])
            add("alu.%s.src_temp" % m, [op(m, [r(1), t(2), r(3)])])

    for sz in ("w", "d"):
        m = "not.%s" % sz
        add("alu.%s.reg" % m, [op(m, [r(1), r(2)])])
        add("alu.%s.imm" % m, [op(m, [r(1), imm(17)])])
        add("alu.%s.guard_p1" % m, [op(m, [r(1), r(2)], guard="p1")])
        add("alu.%s.guard_p0" % m, [op(m, [r(1), imm(3)], guard="p0")])
        add("alu.%s.dst_r0" % m, [op(m, [r(0), r(2)])])

    for mn in ("sll", "srl", "sra"):
        for sz in ("w", "d"):
            m = "%s.%s" % (mn, sz)
            add("alu.%s.reg" % m, [op(m, [r(1), r(2), r(3)])])
            add("alu.%s.imm_ra" % m, [op(m, [r(1), imm(2), r(2)])])
            add("alu.%s.imm_rb" % m, [op(m, [r(1), r(2), imm(5)])])
            add("alu.%s.imm_both" % m, [op(m, [r(1), imm(1), imm(2)])])
            add("alu.%s.guard_p1" % m,
                [op(m, [r(1), r(2), r(3)], guard="p1")])

    for mn, s1, s2 in (("mul", "w", "d"),
                       ("mulh", None, "d"), ("mulhu", None, "d"),
                       ("mulhsu", None, "d")):
        for sz in (s1, s2):
            if sz is None:
                continue
            m = "%s.%s" % (mn, sz)
            add("alu.%s.reg" % m, [op(m, [r(1), r(2), r(3)])])
            add("alu.%s.imm_both" % m, [op(m, [r(1), imm(3), imm(4)])])
            add("alu.%s.imm_rb" % m, [op(m, [r(1), r(2), imm(7)])])

    for mn in ("div", "divu", "rem", "remu"):
        for sz in ("w", "d"):
            m = "%s.%s" % (mn, sz)
            add("alu.%s.reg" % m, [op(m, [r(1), r(2), r(3)])])
            add("alu.%s.imm_both" % m, [op(m, [r(1), imm(6), imm(2)])])
            add("alu.%s.imm_ra" % m, [op(m, [r(1), imm(8), r(2)])])

    # ---- carry -------------------------------------------------------------
    for mn in ("add.c", "sub.c"):
        add("carry.%s.reg" % mn,
            [op(mn, [r(1), p(1, dst=True), r(2), r(3)])])
        add("carry.%s.imm_both" % mn,
            [op(mn, [r(1), p(31, dst=True), imm(5), imm(-3)])])
        add("carry.%s.imm_ra" % mn,
            [op(mn, [r(1), p(2, dst=True), imm(5), r(2)])])
    add("carry.adc.reg.p0cin",
        [op("adc", [r(1), p(1, dst=True), r(2), r(3), p(0)])])
    add("carry.adc.imm_both",
        [op("adc", [r(1), p(31, dst=True), imm(5), imm(6), p(4)])])
    add("carry.adc.dst_r0",
        [op("adc", [r(0), p(2, dst=True), r(2), r(3), p(5)])])
    add("carry.sbc.reg.p0cin",
        [op("sbc", [r(1), p(8, dst=True), r(2), r(3), p(0)])])
    add("carry.sbc.imm_both",
        [op("sbc", [r(1), p(30, dst=True), imm(1), imm(2), p(7)])])

    # ---- predicate logic --------------------------------------------------
    add("pred.pand", [op("pand", [p(1, dst=True), p(0), p(31)])])
    add("pred.por", [op("por", [p(31, dst=True), p(3), p(4)])])
    add("pred.pxor", [op("pxor", [p(2, dst=True), p(5), p(6)])])
    add("pred.pnot", [op("pnot", [p(3, dst=True), p(0)])])
    add("pred.pmov", [op("pmov", [p(4, dst=True), p(31)])])

    # ---- cmp --------------------------------------------------------------
    for cond in ("eq", "ne", "lt", "ge", "ltu", "geu", "le", "gt", "leu", "gtu"):
        for sz in ("w", "d"):
            m = "cmp.%s.%s" % (cond, sz)
            add("cmp.%s.%s.reg" % (cond, sz),
                [op(m, [p(2, dst=True), r(1), r(2)])])
    add("cmp.lt.d.imm_ra",
        [op("cmp.lt.d", [p(2, dst=True), imm(-5), r(2)])])
    add("cmp.lt.w.imm_rb",
        [op("cmp.lt.w", [p(30, dst=True), r(1), imm(9)])])
    add("cmp.le.d.imm_both",
        [op("cmp.le.d", [p(16, dst=True), imm(100), imm(2000)])])

    # ---- sel --------------------------------------------------------------
    add("sel.p0.reg", [op("sel.d", [r(1), p(0), r(2), r(3)])])
    add("sel.p1.reg", [op("sel.d", [r(1), p(1), r(2), r(3)])])
    add("sel.p0.imm_ra", [op("sel.d", [r(1), p(0), imm(5), r(2)])])
    add("sel.p1.imm_rb", [op("sel.d", [r(1), p(1), r(2), imm(6)])])
    add("sel.p1.imm_both", [op("sel.d", [r(1), p(1), imm(7), imm(8)])])
    add("sel.dst_r0", [op("sel.d", [r(0), p(1), r(2), r(3)])])

    # ---- load/store -------------------------------------------------------
    for sz in ("b", "bu", "h", "hu", "w", "wu", "d"):
        add("mem.ld.%s.base_imm" % sz,
            [op("ld.%s" % sz, [r(1), mem("base_imm", 2, disp=-24)])])
        add("mem.ldx.%s.base_idx" % sz,
            [op("ldx.%s" % sz, [r(1), mem("base_idx", 2, 3)])])
    for mod in ({"aq": True}, {"rl": True}, {"be": True}, {"so": True},
                {"be": True, "aq": True}, {"be": True, "rl": True}):
        name = "".join(sorted(mod.keys()))
        add("mem.ld.mod_%s" % name,
            [op("ld.w", [r(4), mem("base_imm", 5, disp=100)], suffixes=mod)])
        add("mem.ldx.mod_%s" % name,
            [op("ldx.w", [r(4), mem("base_idx", 5, 6)], suffixes=mod)])
    add("mem.ld.dst_r0", [op("ld.w", [r(0), mem("base_imm", 2, disp=0)])])
    add("mem.ld.temp_dst", [op("ld.d", [t(3), mem("base_imm", 2, disp=8)])])

    for sz in ("b", "h", "w", "d"):
        add("mem.st.%s.base_imm_rt" % sz,
            [op("st.%s" % sz, [r(1), mem("base_imm", 2, disp=16)])])
        add("mem.stx.%s.base_idx_rt" % sz,
            [op("stx.%s" % sz, [r(1), mem("base_idx", 2, 3)])])
    add("mem.st.w.rt_imm",
        [op("st.w", [imm(9), mem("base_imm", 2, disp=-4)])])
    add("mem.st.d.rt_imm",
        [op("st.d", [imm(-9), mem("base_imm", 2, disp=120)])])
    add("mem.stx.w.rt_imm",
        [op("stx.w", [imm(9), mem("base_idx", 2, 3)])])
    add("mem.st.w.rt_temp",
        [op("st.w", [t(2), mem("base_imm", 2, disp=0)])])
    add("mem.stx.d.rt_temp",
        [op("stx.d", [t(2), mem("base_idx", 2, 3)])])
    for mod in ({"aq": True}, {"rl": True}, {"be": True}, {"so": True}):
        name = "".join(sorted(mod.keys()))
        add("mem.st.mod_%s" % name,
            [op("st.w", [r(4), mem("base_imm", 5, disp=100)], suffixes=mod)])
        add("mem.stx.mod_%s" % name,
            [op("stx.w", [r(4), mem("base_idx", 5, 6)], suffixes=mod)])

    for sz in ("w", "d"):
        for mod, name in (({"aq": True}, "aq"), ({"rl": True}, "rl"),
                          ({}, "none")):
            add("mem.lr.%s.%s" % (sz, name),
                [op("lr.%s" % sz, [r(1), mem("base_only", 2)], suffixes=mod)])
            add("mem.sc.%s.%s" % (sz, name),
                [op("sc.%s" % sz, [r(1), r(2), mem("base_only", 3)],
                    suffixes=mod)])

    # ---- AMO family -------------------------------------------------------
    amo_ops = ("swap", "add", "and", "or", "xor", "min", "max", "minu", "maxu")
    for a in amo_ops:
        for sz in ("w", "d"):
            add("amo.%s.%s.base" % (a, sz),
                [op("amo%s.%s" % (a, sz),
                    [r(1), r(2), mem("base_only", 3)])])
    add("amo.add.w.aq",
        [op("amoadd.w", [r(1), r(2), mem("base_only", 3)],
            suffixes={"aq": True})])
    add("amo.add.d.rl",
        [op("amoadd.d", [r(1), r(2), mem("base_only", 3)],
            suffixes={"rl": True})])
    add("amo.swap.w.aq",
        [op("amoswap.w", [r(1), r(2), mem("base_only", 3)],
            suffixes={"aq": True})])
    add("amo.swap.d.rl",
        [op("amoswap.d", [r(1), r(2), mem("base_only", 3)],
            suffixes={"rl": True})])
    add("amo.add.d.rd_r0",
        [op("amoadd.d", [r(0), r(2), mem("base_only", 3)])])
    add("amo.add.d.alias_rd_base",
        [op("amoadd.d", [r(3), r(2), mem("base_only", 3)])])
    add("amo.add.d.alias_rd_rt",
        [op("amoadd.d", [r(2), r(2), mem("base_only", 3)])])
    add("amo.add.d.temp_rt",
        [op("amoadd.d", [r(1), t(2), mem("base_only", 3)])])

    # ---- branches ---------------------------------------------------------
    add("br.jmp.direct", [op("jmp", [imm(16)])])
    add("br.jmp.direct.neg", [op("jmp", [imm(-8)])])
    add("br.jmp.guard_p1", [op("jmp", [imm(16)], guard="p1")])
    add("br.jmp.guard_p0", [op("jmp", [imm(16)], guard="p0")])
    add("br.jmp.guard_p31", [op("jmp", [imm(-4)], guard="p31")])
    add("br.jmp.indirect_r1", [op("jmp", [r(1)])])
    add("br.jmp.indirect_temp", [op("jmp", [t(0)])])
    add("br.jmp.indirect_guard", [op("jmp", [r(1)], guard="p1")])
    add("br.call.direct", [op("call", [imm(24)])])
    add("br.call.guard_p1", [op("call", [imm(-16)], guard="p1")])
    add("br.call.guard_p0", [op("call", [imm(8)], guard="p0")])
    add("br.call.guard_p31", [op("call", [imm(12)], guard="p31")])
    add("br.ret", [op("ret", [])])

    # ---- system / barrier / nop ------------------------------------------
    add("sys.syscall", [op("syscall", [])])
    add("sys.ebreak", [op("ebreak", [])])
    add("sys.fence", [op("fence", [])])
    add("sys.ifence", [op("ifence", [])])
    add("sys.nop", [op("nop", [])])
    add("sys.nop_fence", [op("nop", []), op("fence", [])])
    add("sys.nop_ifence", [op("ifence", []), op("nop", [])])
    add("sys.nop_syscall", [op("nop", []), op("syscall", [])])
    add("sys.nop_ebreak", [op("nop", []), op("ebreak", [])])

    # ---- D-half operations (forced fmt9 O8 D2 X, 12 ops) -----------------
    # First 8 ops occupy O slots; the trailing simple ALU/shift ops with
    # low GPR/SIMM operands land in D slots (form=1 COR records).
    filler = [
        op("add.d", [r(1), r(2), r(3)]),
        op("sub.d", [r(4), r(5), r(6)]),
        op("and.d", [r(7), r(1), r(2)]),
        op("or.d", [r(3), r(4), r(5)]),
        op("xor.d", [r(6), r(7), r(1)]),
        op("add.w", [r(2), r(3), r(4)]),
        op("sub.w", [r(5), r(6), r(7)]),
        op("and.d", [r(1), r(2), r(3)]),
    ]
    d_sets = [
        # (case_id, 4 trailing ops)
        ("dhalf.reg_set1", [
            op("xor.d", [r(3), r(4), r(5)]),
            op("not.w", [r(6), r(7)]),
            op("srl.w", [r(1), r(2), r(3)]),
            op("add.d", [r(4), r(5), r(6)]),
        ]),
        ("dhalf.reg_set2", [
            op("sub.w", [r(1), r(2), r(3)]),
            op("and.d", [r(4), r(5), r(6)]),
            op("or.w", [r(7), r(1), r(2)]),
            op("sll.d", [r(3), r(4), r(5)]),
        ]),
        ("dhalf.imm_set1", [
            op("add.w", [r(1), imm(2), imm(3)]),
            op("sub.d", [r(2), r(3), imm(4)]),
            op("and.w", [r(4), imm(5), r(6)]),
            op("sra.d", [r(5), r(6), imm(7)]),
        ]),
        ("dhalf.imm_set2", [
            op("not.d", [r(2), imm(1)]),
            op("not.w", [r(3), r(4)]),
            op("sll.w", [r(5), imm(6), r(7)]),
            op("sra.w", [r(1), r(2), imm(3)]),
        ]),
    ]
    for cid, tail in d_sets:
        gd = add(cid, filler + tail, fmt="fmt9")
        if not any(c["form"] == 1 for c in gd["decode"]["cor"]):
            raise AssertionError("%s produced no D-half op" % cid)

    # ---- worst-case expansion: 13 base AMOs -> N = 52 --------------------
    ops13 = [op("amoadd.d", [r(1 + (k % 30)), r(31 + (k % 30)),
                             mem("base_only", 60 - (k % 30))])
             for k in range(13)]
    gd = add("worst.13amo_n52", ops13)
    if gd["decode"]["real_op_count"] != 13:
        raise AssertionError("worst bundle real_op_count=%d != 13"
                             % gd["decode"]["real_op_count"])

    return rows


def render(rows):
    return "\n".join(json.dumps(r, sort_keys=True, separators=(",", ":"))
                     for r in rows) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    rows = build()
    text = render(rows)
    if args.check:
        if not os.path.exists(OUT_PATH):
            sys.stderr.write("missing %s\n" % OUT_PATH)
            return 1
        with open(OUT_PATH, "r") as f:
            if f.read() != text:
                sys.stderr.write("directed vectors drift: %s\n" % OUT_PATH)
                return 1
        print("nwisa_gen_d4_directed OK --check=1 cases=%d" % len(rows))
        return 0
    with open(OUT_PATH, "w") as f:
        f.write(text)
    print("wrote %s cases=%d" % (OUT_PATH, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
