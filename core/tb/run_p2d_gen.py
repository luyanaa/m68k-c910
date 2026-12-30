#!/usr/bin/env python3
"""Factorized exhaustive proof vector generator for Pass 2d (INTEGRATION5 §6).

Enumerates the frozen pipe6/pipe7 scalar-FP domains:
  dom 0 FP-ROW   : 2048 row-classes x op[14](2) x rs1(32)  x vsew(4) = 524,288
  dom 1 FP-RS2H  : 2048 row-classes x rs2_hi(8)           x vsew(4) =  65,536
  dom 2 FP-CTX   : 2048 row-classes x fs(4) x frm(8)      x vsew(4) = 262,144
  dom 3 FMA-ROW  : opcode(4) x fmt(4) x funct3(8) x rs1(2^5) x vsew(4)
                                                                   =  16,384
  mandatory total = 868,352 vectors; each is checked on BOTH pipes
  (1,736,704 pipe-row comparisons = contract §6.1 ~1.74M).

Additional directed / accepted-divergence representative domains:
  dom 4 FMA-SIDEBAND : representative rs2/rs3/rd perturbations
  dom 5 DIRECTED     : rm=7/frm-reserved, illegal rm, vill/cskyee invariance
  dom 6 DEAD-SCALAR  : one representative per dead scalar row instance
  dom 7 ILLEGAL-BND  : fs=0 / illegal rm / rs2-high / fmt=11 / unmatched reps
  dom 8 VECTOR-SCAN  : VECTOR-opcode row-class scan (vill=0/1, op[14]=0/1)
  dom 9 VEC-TABLE    : representative opcode per dead decd_vec_* casez clause

Each output line is a 160-bit packed vector (40 hex digits):
  [31:0]   opcode
  [33:32]  vsew
  [37:34]  dom id (0..15)
  [39:38]  cp0_idu_fs
  [42:40]  cp0_idu_frm
  [43]     cp0_idu_vill
  [44]     cp0_idu_cskyee
  [48:45]  div_class (P2DDIV class id; 0 = not emitted)
  [49]     emit_div flag
  [133:50] canonical P2DX payload (84 bits, golden adapter model)
  [149:134] aux16 (dom9: bit15=pipe7, bits10:0=decd line number)
  [159:150] zero

Canonical payload model mirrors core/generator/uisa_fp_adapter.py + the
frozen adapter legality rules (fp0_legal/fp1_legal parsed live from
core/rtl/ct_idu_uop_rv64.v; fp_round_ok/fp_ctx_ok; VECTOR/ILLEGAL branches).
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "generator"))
import uisa_spec as S  # noqa: E402
import uisa_fp_adapter as A  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
RV64 = os.path.join(ROOT, "core", "rtl", "ct_idu_uop_rv64.v")
DEC6 = os.path.join(ROOT, "C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe6_decd.v")
DEC7 = os.path.join(ROOT, "C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe7_decd.v")

DOMS = [
    (0, "FP-ROW",      524288),
    (1, "FP-RS2H",      65536),
    (2, "FP-CTX",      262144),
    (3, "FMA-ROW",      16384),
]

# Divergence class ids (documented in P2D-B2-REPORT / P2DDIV table header).
CLS_DEAD_P6 = 1      # canonical live on pipe7 only (pipe6 dead)
CLS_DEAD_P7 = 2      # canonical live on pipe6 only (pipe7 dead)
CLS_FS0 = 3          # illegal fs=0
CLS_RM = 4           # illegal funct3/rm (101/110/111)
CLS_RS2H = 5         # illegal rs2 high / fixed rs2 pattern mismatch
CLS_FMT11 = 6        # illegal fmt=11
CLS_PATTERN = 7      # unmatched OP-FP/FMA key / illegal pattern
CLS_OTHER = 8        # non-FP non-vector illegal
CLS_VEC_DOM = 9      # canonical VECTOR/UNSUPPORTED (vill=0)
CLS_VEC_ILL = 10     # canonical ILLEGAL (vector vill=1 non-cfg)
CLS_FRM_RES = 11     # funct3=111 + reserved frm (5/6/7)
CLS_VEC_TABLE = 13   # dead decd_vec_* casez table clause representative

# ---------------------------------------------------------------------------
# Adapter legality model (mirrors ct_idu_uop_rv64.v fp_sel/fp_legal + P2DX
# canonical FP branch as documented in INTEGRATION5 §2)
# ---------------------------------------------------------------------------
P0_PATS, P1_PATS = A._parse_adapter_patterns(ROOT)
F0_BITS = [31, 30, 29, 28, 27, 26, 25, 24, 23, 22, 21, 20, 14, 13, 12]
F1_BITS = [26, 25, 4, 3, 2]


def _match(op, pat, bits):
    for c, b in zip(pat, bits):
        if c != "?" and c != str((op >> b) & 1):
            return False
    return True


def fp0_legal(op):
    return any(_match(op, p, F0_BITS) for p in P0_PATS)


def fp1_legal(op):
    return any(_match(op, p, F1_BITS) for p in P1_PATS)


def fp_sel_kind(op):
    if (op & 0x7F) == 0x53:
        return 0
    if ((op >> 4) & 7) == 4 and (op & 3) == 3:
        return 1
    return -1


def fp_round_ok(op, frm):
    f3 = (op >> 12) & 7
    if f3 == 5 or f3 == 6:
        return False
    if f3 == 7 and frm in (5, 6, 7):
        return False
    return True


def fp_legal(op, fs, frm):
    kind = fp_sel_kind(op)
    if kind < 0 or fs == 0:
        return False
    if kind == 0:
        return fp0_legal(op) and fp_round_ok(op, frm)
    return fp1_legal(op) and fp_round_ok(op, frm)


def _is_vec_cfg(op):
    f3 = (op >> 12) & 7
    if f3 != 7:
        return False
    if ((op >> 31) & 1) == 0:
        return True  # vsetvli
    if ((op >> 30) & 3) == 3:
        return True  # vsetivli
    if ((op >> 25) & 0x7F) == 0x40:
        return True  # vsetvl
    return False


def _vec_fields(op, vill):
    """VECTOR canonical payload fields (mirrors adapter post-freeze branch)."""
    if not (vill == 0 or _is_vec_cfg(op)):
        return None
    f3 = (op >> 12) & 7
    if _is_vec_cfg(op):
        # same priority as ct_idu_uop_rv64.v: vsetvli, vsetivli, vsetvl
        if (((op >> 31) & 1) == 0):
            fn = S.FN["VSETVLI"]
        elif ((op >> 30) & 3) == 3:
            fn = S.FN["VSETIVLI"]
        elif ((op >> 25) & 0x7F) == 0x40:
            fn = S.FN["VSETVL"]
        else:
            fn = 0
    elif f3 == 4 and ((op >> 25) & 0x7F) == 0b0101111:
        fn = S.FN["VMV_V_X"]
    elif f3 == 6 and ((op >> 25) & 0x7F) == 0b0011011:
        fn = S.FN["VMV_S_X"]
    else:
        fn = 0
    return {
        "op_class": S.OP_CLASS["VECTOR"],
        "function_id": fn,
        "ext_func": 0,
        "operand_size": S.OPERAND_SIZE["B8"],
        "result_mode": S.RESULT_MODE["NONE"],
        "imm": 0,
        "imm_kind": S.IMM_KIND["NONE"],
        "pc_src": 0,
        "attributes": 0x080,  # UNSUPPORTED
    }


def _illegal_fields():
    return {
        "op_class": S.OP_CLASS["ILLEGAL"],
        "function_id": S.FN["ILLEGAL_OP"],
        "ext_func": 0,
        "operand_size": S.OPERAND_SIZE["B8"],
        "result_mode": S.RESULT_MODE["NONE"],
        "imm": 0,
        "imm_kind": S.IMM_KIND["NONE"],
        "pc_src": 0,
        "attributes": 0,
    }


def canonical_p2d(op, fs, frm, vill, cskyee=1):
    """Return 84-bit P2DX payload under the golden adapter model."""
    kind = fp_sel_kind(op)
    if kind >= 0:
        if fp_legal(op, fs, frm):
            f = A.fp_canonical_payload_fields(op)
            assert f is not None, "legal FP opcode not classified: %08x" % op
            return A.pack_p2d(f)
        return A.pack_p2d(_illegal_fields())
    if (op & 0x7F) == 0x57:
        f = _vec_fields(op, vill)
        if f is not None:
            return A.pack_p2d(f)
        return A.pack_p2d(_illegal_fields())
    return A.pack_p2d(_illegal_fields())


def pack_vec(op, vsew, dom, fs, frm, vill, cskyee, cls, emit_div, p2d, aux=0):
    v = op & 0xFFFFFFFF
    v |= (vsew & 3) << 32
    v |= (dom & 0xF) << 34
    v |= (fs & 3) << 38
    v |= (frm & 7) << 40
    v |= (vill & 1) << 43
    v |= (cskyee & 1) << 44
    v |= (cls & 0xF) << 45
    v |= (emit_div & 1) << 49
    v |= (p2d & ((1 << 84) - 1)) << 50
    v |= (aux & 0xFFFF) << 134
    return v


P6_VAL_KEYS = frozenset((A.FP_FN_VALUE[f], A.FP_OS_VALUE[o])
                        for f, o in A.P6_LEGACY_TABLE)
P7_VAL_KEYS = frozenset((A.FP_FN_VALUE[f], A.FP_OS_VALUE[o])
                        for f, o in A.P7_LEGACY_TABLE)


class Emitter(object):
    def __init__(self, path):
        self.fo = open(path, "w")
        self.counts = {}
        self.stream = {}   # dom -> [valid_p6, tv_p6, valid_p7, tv_p7]

    def emit(self, op, vsew, dom, p2d, fs=3, frm=0, vill=0, cskyee=1,
             cls=0, emit_div=0, aux=0):
        v = pack_vec(op, vsew, dom, fs, frm, vill, cskyee, cls, emit_div,
                     p2d, aux)
        self.fo.write("%040x\n" % v)
        self.counts[dom] = self.counts.get(dom, 0) + 1
        st = self.stream.setdefault(dom, [0, 0, 0, 0])
        oc = p2d & 0x1F
        fn = (p2d >> 5) & 0xFF
        osz = (p2d >> 29) & 0xF
        live6 = (oc == S.OP_CLASS["FP"] and (fn, osz) in P6_VAL_KEYS)
        live7 = (oc == S.OP_CLASS["FP"] and (fn, osz) in P7_VAL_KEYS)
        st[0 if live6 else 1] += 1
        st[2 if live7 else 3] += 1

    def emit_v4(self, op, dom, p2d, **kw):
        for vsew in range(4):
            self.emit(op, vsew, dom, p2d, **kw)

    def close(self):
        self.fo.close()


def _base_opfp(key11, op14, rs1, rs2hi=0):
    top7 = (key11 >> 4) & 0x7F
    b = (key11 >> 2) & 3       # op[21:20] (rs2 low 2)
    c = key11 & 3              # op[13:12] (funct3 low 2)
    return ((top7 << 25) | ((rs2hi & 7) << 22) | (b << 20) | (rs1 << 15) |
            (op14 << 14) | (c << 12) | 0x53)


def _build_fma_op(variant, fmt, funct3, rs1, rs2=0, rs3=0, rd=0):
    return (((rs3 & 0x1F) << 27) | ((fmt & 3) << 25) | ((rs2 & 0x1F) << 20) |
            ((rs1 & 0x1F) << 15) | ((funct3 & 7) << 12) | ((rd & 0x1F) << 7) |
            (0x43 | ((variant & 3) << 2)))


def _vec_table_ops(path, pipe7):
    """Parse all non-comment casez clauses of the dead decd_vec_* blocks.

    Returns list of dicts {op, line, comment, pat} with representative opcode
    (pattern '?' filled 0 into op[31:26], low7=0x57) for each clause.
    """
    lines = open(path).read().splitlines()
    blocks = []
    for i, l in enumerate(lines, 1):
        m = re.search(r"casez\s*\(\s*\{\s*decd_op\[31:26\]\s*\}\s*\)", l)
        if m:
            # only vector blocks (after FMA block; scalar blocks use other keys)
            blocks.append(i)
    out = []
    for b in blocks:
        end = None
        for i in range(b, len(lines)):
            if "&CombEnd" in lines[i]:
                end = i + 1
                break
        for i in range(b, end):
            m = re.match(r"\s*(\d+)'b([01?]+)\s*:\s*begin\s*(?://\s*(.*))?$",
                         lines[i])
            if not m:
                continue
            width = int(m.group(1))
            pat = m.group(2)
            if width != 6 or len(pat) != 6:
                continue
            top6 = 0
            for j, ch in enumerate(pat):
                if ch == "1":
                    top6 |= 1 << (5 - j)   # pat[0] = op[31]
            op = (top6 << 26) | 0x57
            out.append({"op": op, "line": i, "pat": pat,
                        "comment": (m.group(3) or "").strip()})
    return out


def gen_domains(em):
    # ---- dom 0 FP-ROW: 2048 row-classes x op14(2) x rs1(32) x vsew(4) ----
    for key11 in range(2048):
        for op14 in (0, 1):
            for rs1 in range(32):
                op = _base_opfp(key11, op14, rs1)
                p2 = canonical_p2d(op, 3, 0, 0)
                em.emit_v4(op, 0, p2)

    # ---- dom 1 FP-RS2H: 2048 row-classes x rs2_hi(8) x vsew(4) ----
    for key11 in range(2048):
        for rs2h in range(8):
            op = _base_opfp(key11, 0, 0, rs2hi=rs2h)
            p2 = canonical_p2d(op, 3, 0, 0)
            em.emit_v4(op, 1, p2)

    # ---- dom 2 FP-CTX: 2048 row-classes x fs(4) x frm(8) x vsew(4) ----
    for key11 in range(2048):
        op = _base_opfp(key11, 0, 0)
        for fs in range(4):
            for frm in range(8):
                p2 = canonical_p2d(op, fs, frm, 0)
                em.emit_v4(op, 2, p2, fs=fs, frm=frm)

    # ---- dom 3 FMA-ROW: 4 x 4 x 8 x 32 x vsew(4) ----
    for variant in range(4):
        for fmt in range(4):
            for funct3 in range(8):
                for rs1 in range(32):
                    op = _build_fma_op(variant, fmt, funct3, rs1)
                    p2 = canonical_p2d(op, 3, 0, 0)
                    em.emit_v4(op, 3, p2)

    # ---- dom 4 FMA-SIDEBAND: rs2/rs3/rd perturbations ----
    for variant in range(4):
        for fmt in range(3):  # live fmts only (fmt 11 covered in dom3)
            for rs2, rs3, rd in ((1, 0, 0), (0, 1, 0), (0, 0, 1),
                                 (0x1F, 0x1F, 0x1F), (0x15, 0x0A, 0x13)):
                op = _build_fma_op(variant, fmt, 0, 0, rs2, rs3, rd)
                p2 = canonical_p2d(op, 3, 0, 0)
                em.emit_v4(op, 4, p2)

    # ---- dom 5 DIRECTED: rm=7/frm reserved + illegal rm + vill/cskyee ----
    # 5a. every fp0 legal pattern whose funct3 field can be 111, all frm 0..7
    seen_pats = set()
    for pat in P0_PATS:
        if pat[12:] not in ("???", "??1", "?1?", "?11", "1??", "1?1", "11?", "111"):
            continue
        if not all(c in "?1" for c in pat[12:]):
            continue
        if pat in seen_pats:
            continue
        seen_pats.add(pat)
        op = 0
        for c, b in zip(pat, F0_BITS):
            if c == "1":
                op |= 1 << b
        # force funct3=111 (bits 14..12); keep top7/rs2 fixed bits from pattern
        op |= 7 << 12
        op = (op & ~0x7F) | 0x53
        for frm in range(8):
            p2 = canonical_p2d(op, 3, frm, 0)
            # only illegal reserved-frm combos enter P2DDIV; legal dynamic-rm
            # rows are emitted with cls 0 / emit 0 (still exercised).
            if frm in (5, 6, 7):
                cls, ed = CLS_FRM_RES, 1
            else:
                cls, ed = 0, 0
            em.emit(op, 0, 5, p2, frm=frm, fs=3, cls=cls, emit_div=ed)
    # 5b. illegal funct3 101/110 on fadd.s-like wildcard-funct3 pattern
    op_fadd_s = (0b0000000 << 25) | 0x53
    for f3 in (5, 6):
        op = (op_fadd_s & ~(7 << 12)) | (f3 << 12)
        p2 = canonical_p2d(op, 3, 0, 0)
        em.emit(op, 0, 5, p2, cls=CLS_RM, emit_div=1)
    # 5c. vill / cskyee invariance representatives (all union live keys)
    for fn_name, os_name in sorted(A.FP_LIVE_KEYS):
        op = A.fp_representative_opcode(fn_name, os_name)
        for vill in (0, 1):
            for cskyee in (0, 1):
                p2 = canonical_p2d(op, 3, 0, vill, cskyee)
                em.emit(op, 0, 5, p2, vill=vill, cskyee=cskyee, cls=0,
                        emit_div=0)

    # ---- dom 6 DEAD-SCALAR representatives ----
    for fn_name, os_name in sorted(A.P7_LEGACY_TABLE):
        if (fn_name, os_name) not in A.P6_LIVE_KEYS:
            op0 = A.fp_representative_opcode(fn_name, os_name)
            for rs1 in (0, 5, 31):
                op = (op0 & ~(0x1F << 15)) | (rs1 << 15)
                p2 = canonical_p2d(op, 3, 0, 0)
                em.emit(op, 0, 6, p2, cls=CLS_DEAD_P6, emit_div=1)
    for fn_name, os_name in sorted(A.P6_LEGACY_TABLE):
        if (fn_name, os_name) not in A.P7_LIVE_KEYS:
            op0 = A.fp_representative_opcode(fn_name, os_name)
            for rs1 in (0, 5, 31):
                op = (op0 & ~(0x1F << 15)) | (rs1 << 15)
                p2 = canonical_p2d(op, 3, 0, 0)
                em.emit(op, 0, 6, p2, cls=CLS_DEAD_P7, emit_div=1)

    # ---- dom 7 ILLEGAL-BOUNDARY representatives ----
    union_keys = sorted(A.FP_LIVE_KEYS)
    # 7a. fs=0 for every live key representative
    for fn_name, os_name in union_keys:
        op = A.fp_representative_opcode(fn_name, os_name)
        p2 = canonical_p2d(op, 0, 0, 0)
        em.emit(op, 0, 7, p2, fs=0, cls=CLS_FS0, emit_div=1)
    # 7b. rs2 high bits nonzero on every live key representative
    for fn_name, os_name in union_keys:
        op0 = A.fp_representative_opcode(fn_name, os_name)
        for bit in (22, 23, 24):
            op = op0 | (1 << bit)
            if not fp_legal(op, 3, 0):
                p2 = canonical_p2d(op, 3, 0, 0)
                em.emit(op, 0, 7, p2, cls=CLS_RS2H, emit_div=1)
    # 7c. fmt=11 (FMA 4 variants + OP-FP representative)
    for variant in range(4):
        op = _build_fma_op(variant, 3, 0, 0)
        p2 = canonical_p2d(op, 3, 0, 0)
        em.emit(op, 0, 7, p2, cls=CLS_FMT11, emit_div=1)
    op = _base_opfp((0b0000011 << 4) | 0, 0, 0)  # fadd top7 with fmt=11
    p2 = canonical_p2d(op, 3, 0, 0)
    em.emit(op, 0, 7, p2, cls=CLS_FMT11, emit_div=1)
    # 7d. illegal funct3/rm fixed-pattern perturbation (e.g. fsgnj funct3!=000)
    for fn_name, os_name in union_keys:
        op0 = A.fp_representative_opcode(fn_name, os_name)
        # flip funct3 MSB (op[14]) -> fixed-funct3 patterns reject; wildcard
        # patterns stay legal (not emitted).
        op = op0 ^ (1 << 14)
        if not fp_legal(op, 3, 0):
            p2 = canonical_p2d(op, 3, 0, 0)
            em.emit(op, 0, 7, p2, cls=CLS_RM, emit_div=1)
    # 7e. unmatched OP-FP patterns (rows with no legal fs/frm for rs2=0)
    added = 0
    for key11 in range(2048):
        op = _base_opfp(key11, 0, 0)
        if not fp_legal(op, 3, 0) and not fp0_legal(op):
            p2 = canonical_p2d(op, 3, 0, 0)
            em.emit(op, 0, 7, p2, cls=CLS_PATTERN, emit_div=1)
            added += 1
            if added >= 8:
                break
    # 7f. other-class / non-FP illegal opcodes (representatives)
    for op in (0x00000000, 0xFFFFFFFF, 0x00000073, 0x0000000F):
        p2 = canonical_p2d(op, 3, 0, 0)
        em.emit(op, 0, 7, p2, cls=CLS_OTHER, emit_div=1)

    # ---- dom 8 VECTOR-SCAN: 2048 row-classes x op14(2) x vill(2) ----
    for key11 in range(2048):
        for op14 in (0, 1):
            for vill in (0, 1):
                top7 = (key11 >> 4) & 0x7F
                b = (key11 >> 2) & 3
                c = key11 & 3
                op = ((top7 << 25) | (b << 20) | (op14 << 14) | (c << 12) |
                      0x57)
                p2 = canonical_p2d(op, 3, 0, vill)
                oc = p2 & 0x1F
                cls = CLS_VEC_DOM if oc == S.OP_CLASS["VECTOR"] else CLS_VEC_ILL
                em.emit(op, 0, 8, p2, vill=vill, cls=cls, emit_div=1)

    # ---- dom 9 VEC-TABLE: dead decd_vec_* casez clauses (both pipes) ----
    for path, pipe7 in ((DEC6, 0), (DEC7, 1)):
        rows = _vec_table_ops(path, pipe7)
        for r in rows:
            op = r["op"]
            p2 = canonical_p2d(op, 3, 0, 0)
            aux = (r["line"] & 0x7FF) | (pipe7 << 15)
            em.emit(op, 0, 9, p2, cls=CLS_VEC_TABLE, emit_div=1, aux=aux)


EXPECT_EXTRA = {4: None, 5: None, 6: None, 7: None, 8: None, 9: None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?",
                    default="/tmp/opencode/p2d/vectors.hex")
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    em = Emitter(out)
    gen_domains(em)
    em.close()

    ok = True
    total = 0
    for dom, name, expected in DOMS:
        got = em.counts.get(dom, 0)
        total += got
        good = (got == expected)
        ok = ok and good
        print("P2D_GEN domain=%d name=%s count=%d expected=%d %s" %
              (dom, name, got, expected, "OK" if good else "MISMATCH"))
    good = (total == 868352)
    ok = ok and good
    print("P2D_GEN TOTAL mandatory count=%d expected=868352 %s" %
          (total, "OK" if good else "MISMATCH"))
    for dom, name, expected in DOMS:
        print("P2D_GEN DOMNAMES dom=%d name=%s" % (dom, name))
    for dom in range(4, 10):
        got = em.counts.get(dom, 0)
        print("P2D_GEN EXTRA domain=%d count=%d" % (dom, got))
    exp_extra = {4: 240, 5: 722, 6: 114, 7: 266, 8: 8192, 9: 254}
    for dom, expected in sorted(exp_extra.items()):
        got = em.counts.get(dom, 0)
        good = (got == expected)
        ok = ok and good
        print("P2D_GEN EXTRA domain=%d count=%d expected=%d %s" %
              (dom, got, expected, "OK" if good else "MISMATCH"))
    for dom in range(10):
        st = em.stream.get(dom, [0, 0, 0, 0])
        for pi, table in ((6, "p6"), (7, "p7")):
            if pi == 6:
                val, tv = st[0], st[1]
            else:
                val, tv = st[2], st[3]
            print("P2D_GEN STREAM dom=%d pipe=%d vec=%d valid=%d tv=%d" %
                  (dom, pi, em.counts.get(dom, 0), val, tv))
    print("P2D_GEN ALLVEC total=%d" % sum(em.counts.values()))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
