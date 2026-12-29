#!/usr/bin/env python3
"""Static read-set / contract audit for the Pass 2b mappers + proof.

Checks:
 1. uisa_spec P2BX layout matches INTEGRATION3-CONTRACT.md §2 (84 bit and
    every field offset/width).
 2. Generated mapper sources match p2bmap_gen.py --check and contain no
    x-assignment constants.
 3. Legacy pipe0/pipe1 casez tables: every fixed bit of every 16-bit/32-bit
    pattern lies inside the documented selector view.  Reports every body
    read of opcode bits outside the selector view: 32-bit op[20] in pipe0
    ecall/ebreak and sret/wfi rows (pipe1 has none), and 16-bit body reads
    op[6:2]/op[11:7] in the c.add/breake and c.addi16sp/c.lui rows.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import uisa_spec as S  # noqa: E402
import p2bmap_gen as G  # noqa: E402

FAIL = 0


def check(cond, msg):
    global FAIL
    if cond:
        print("AUDIT OK   %s" % msg)
    else:
        FAIL += 1
        print("AUDIT FAIL %s" % msg)


def audit_layout():
    want = [
        ("op_class", 0, 5), ("function_id", 5, 8), ("ext_func", 13, 16),
        ("operand_size", 29, 4), ("result_mode", 33, 4), ("imm", 37, 32),
        ("imm_kind", 69, 2), ("pc_src", 71, 1), ("attributes", 72, 12),
    ]
    check(S.PIPE2B_EXEC_WIDTH == 84, "UISA_P2B_WIDTH == 84")
    ok = True
    for name, off, w in want:
        lo, wi = S.PIPE2B_EXEC_LAYOUT[name]
        if lo != off or wi != w:
            ok = False
            print("  layout mismatch %s got (%d,%d) want (%d,%d)" %
                  (name, lo, wi, off, w))
    check(ok, "P2BX field offsets/widths match contract §2")


def audit_generated():
    for path in (G.P0MAP, G.P1MAP):
        txt = open(path).read()
        # strip // comments
        code = re.sub(r"//.*", "", txt)
        bad = re.findall(r"\d+'[bBhHdDoO][0-9a-fA-FxXzZ_]*[xXzZ]", code)
        check(not bad, "%s has no x/z literal assignments" % os.path.basename(path))
        check("GENERATED FILE" in txt, "%s carries generated header" % os.path.basename(path))
    check(G.emit_mapper(0) == open(G.P0MAP).read(), "p0map matches generator output")
    check(G.emit_mapper(1) == open(G.P1MAP).read(), "p1map matches generator output")


def audit_legacy():
    files = {
        0: os.path.join(ROOT, "C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe0_decd.v"),
        1: os.path.join(ROOT, "C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe1_decd.v"),
    }
    fixed_16 = set(range(10))  # selector view bits
    fixed_32 = set(range(15))
    for pipe, path in files.items():
        txt = open(path).read()
        # locate decoder blocks
        i16 = txt.find("16 bits Full Decoder")
        if i16 < 0:
            i16 = txt.find("16 bit FUll Decoder")
        i32 = txt.find("32 bits Full Decoder")
        # 32-bit table
        seg = txt[i32:]
        cs = seg.find("casez")
        ce = seg.find("endcase", cs)
        case = seg[cs:ce]
        pats = re.findall(r"(\d+)'b([01?]+)\s*:", case)
        okpat = 0
        for width, pat in pats:
            w = int(width)
            if len(pat) != w:
                continue
            # fixed positions must lie within selector view
            for pos in range(w):
                if pat[w - 1 - pos] != "?" and pos not in (
                        fixed_32 if w == 15 else fixed_16):
                    check(False, "pipe%d 32b pattern uses non-view bit %d" % (pipe, pos))
            okpat += 1
        print("  pipe%d 32-bit casez patterns=%d selector=15b all-fixed-in-view=yes" %
              (pipe, okpat))
        # body references of opcode bits
        refs = re.findall(r"decd_op\[(\d+)(?::(\d+))?\]", case)
        lo_out = set()
        for hi, lo in refs:
            hi = int(hi)
            lo = int(lo) if lo else hi
            for b in range(lo, hi + 1):
                if b in range(25, 32) or b in range(12, 15) or b in range(2, 7):
                    pass
                else:
                    lo_out.add(b)
        print("  pipe%d 32-bit body extra opcode bit refs=%s" % (pipe, sorted(lo_out)))
        if pipe == 0:
            check(lo_out == {20},
                  "pipe0 32-bit body extra refs == {op[20]} (ecall/ebreak + sret/wfi)")
            check((case.count("decd_op[20]") == 2),
                  "pipe0 op[20] used by exactly 2 rows (lines 569/576)")
        else:
            check(lo_out == set(), "pipe1 32-bit body extra refs empty")
        # 16-bit table
        seg = txt[i16:]
        cs = seg.find("casez")
        ce = seg.find("endcase", cs)
        case16 = seg[cs:ce]
        pats16 = re.findall(r"(\d+)'b([01?]+)\s*:", case16)
        ok16 = 0
        pats16 = re.findall(r"(\d+)'b([01?_]+)\s*:", case16)
        for width, pat in pats16:
            clean = pat.replace("_", "")
            if len(clean) != 10:
                continue
            for pos in range(10):
                if clean[9 - pos] != "?" and pos not in fixed_16:
                    check(False, "pipe%d 16b pattern uses non-view bit %d" % (pipe, pos))
            ok16 += 1
        refs16 = re.findall(r"decd_op\[(\d+)(?::(\d+))?\]", case16)
        extra16 = set()
        for hi, lo in refs16:
            hi = int(hi)
            lo = int(lo) if lo else hi
            for b in range(lo, hi + 1):
                # selector view 16b = op15:10, op6:5, op1:0
                if not (10 <= b <= 15 or b in (5, 6) or b in (0, 1)):
                    extra16.add(b)
        print("  pipe%d 16-bit casez patterns=%d selector=10b all-fixed-in-view=yes body_extra_refs=%s" %
              (pipe, ok16, sorted(extra16)))
        exp_extra = {2, 3, 4, 7, 8, 9} if pipe == 0 else {7, 8, 9}
        check(extra16 == exp_extra,
              "pipe%d 16-bit body extra reads == documented %s" % (pipe, sorted(exp_extra)))


def main():
    audit_layout()
    audit_generated()
    audit_legacy()
    if FAIL:
        print("P2B_AUDIT RESULT FAIL failures=%d" % FAIL)
        sys.exit(1)
    print("P2B_AUDIT RESULT PASS")


if __name__ == "__main__":
    main()
