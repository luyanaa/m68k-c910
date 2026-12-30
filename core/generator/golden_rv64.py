#!/usr/bin/env python3
"""Python golden decode model for the RV64 post-split uop adapter (Pass 1, lane A2).

This model is an independent, specification-derived decoder.  It is NOT a
Python translation of the legacy C910 RF/ID RTL.  The legacy RTL and recon
notes (doc/arch/recon/rf-pipe-decoder-semantics.md) are used only as the
instruction-coverage checklist and for the T-Head custom instruction encodings.

Public API:
    decode(opcode32, length4, ctx) -> dict
        keys are exactly uisa_spec.LUOP_LAYOUT field names plus macro
        sidebands {cf_kind, exc_class, exc_vld, privileged, serial_before,
        serial_after, inst_len}.

CLI:
    python3 golden_rv64.py [--selftest] [--fs N] [--frm N] [--vill] [--cskyee]
                           [FILE]
    Each input line: [c_]<hex> [key=value ...]
    Input is stdin when FILE is omitted.  One JSON object is written per input
    line.  Structural fields group_seq/macro_ref/first/last are neutral
    (0/0/1/1).

Pure stdlib Python 3.  Do not edit uisa_spec.py: enum values are always read
from uisa_spec.
"""

import argparse
import json
import sys

try:
    from uisa_spec import (
        REG_CLASS, OP_CLASS, FN, COND, CF_KIND, EXC_CLASS,
        OPERAND_SIZE, RESULT_MODE, IMM_KIND, LUOP_LAYOUT, ATTR_BITS,
    )
except ImportError:  # allow running from another cwd
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from uisa_spec import (
        REG_CLASS, OP_CLASS, FN, COND, CF_KIND, EXC_CLASS,
        OPERAND_SIZE, RESULT_MODE, IMM_KIND, LUOP_LAYOUT, ATTR_BITS,
    )

# Pass 2d (lane 2d-A) canonical scalar-FP table, additive groundwork:
# row encoder lives in uisa_fp_adapter.py (single source for adapter/golden).
# The Pass-1 _make_fp stub is intentionally left behavior-identical here; the
# post-freeze 2d golden switchover consumes fp_golden_canonical_row().
try:
    from uisa_fp_adapter import fp_golden_canonical as fp_golden_canonical_row
except ImportError:  # allow running from another cwd
    import os as _os
    sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    from uisa_fp_adapter import fp_golden_canonical as fp_golden_canonical_row

# ---------------------------------------------------------------------------
# Local named constants (adjudicated in doc/arch/pass1-adjudication.md)
# ---------------------------------------------------------------------------
# attributes[11:0] (bit positions from uisa_spec.ATTR_BITS, single source):
#   [3:0] BRCC/SEL cond code
#   [4]   AQ (AMO/LR/SC) or CACHE_SHARE (BARRIER)
#   [5]   RL (AMO/LR/SC) or CACHE_FLUSH (BARRIER)
#   [6]   indexed-load/store "ur" low-32 index zero-extend (OFF_ZEXT)
#   [7]   UNSUPPORTED semantic flag (scalar FP/VECTOR execution in Pass 1)
#   [8]   CACHE_MMU_REQ (BARRIER/CACHEOP)
#   [9]   CSR_IMM (CSR immediate form; zimm in imm[16:12])
#   [10]  INDEXED (P2CX custom-0 indexed load/store marker; inst_ldr/str)
#   [11]  COMP_SP (P2CX compressed stack-pointer lsfifo=0 marker)
ATTR_UNSUPPORTED = 1 << ATTR_BITS["UNSUPPORTED"]
ATTR_AQ = 1 << ATTR_BITS["AQ"]
ATTR_RL = 1 << ATTR_BITS["RL"]
ATTR_OFF_ZEXT = 1 << ATTR_BITS["OFF_ZEXT"]
ATTR_CACHE_SHARE = 1 << ATTR_BITS["CACHE_SHARE"]
ATTR_CACHE_FLUSH = 1 << ATTR_BITS["CACHE_FLUSH"]
ATTR_CACHE_MMU = 1 << ATTR_BITS["CACHE_MMU"]
ATTR_CSR_IMM = 1 << ATTR_BITS["CSR_IMM"]
ATTR_INDEXED = 1 << ATTR_BITS["INDEXED"]
ATTR_COMP_SP = 1 << ATTR_BITS["COMP_SP"]

# slot_role encoding (ADAPTER-PORTS.md §3.2, adjudication §C)
ROLE_NORMAL = 0
ROLE_PSEUDO_AUIPC = 1
ROLE_LINK_JMP = 2
ROLE_AMO_LR = 3
ROLE_AMO_SC = 4
ROLE_AMO_LOAD = 5
ROLE_AMO_ALU = 6
ROLE_AMO_STORE = 7
ROLE_FENCE_PIECE = 8

# T-Head mul-acc ext_func[3:0] variant selectors (adjudication B7)
EXTF_TH_MULA = 1
EXTF_TH_MULS = 2
EXTF_TH_MULAW = 3
EXTF_TH_MULSW = 4
EXTF_TH_MULAH = 5
EXTF_TH_MULSH = 6

# cache/sync sub-op table -------------------------------------------------
# key = instruction bits [25:20]
# value = (family, op_index, mode, has_rs1, share, flush, mmu, name)
# family: 0=dcache, 1=icache, 2=l2cache, 3=sync
CACHE_TABLE = {
    0x02: (0, 0, 0, False, 0, 0, 0, "dcache.iall"),
    0x01: (0, 1, 0, False, 0, 0, 0, "dcache.call"),
    0x03: (0, 2, 0, False, 0, 0, 0, "dcache.ciall"),
    0x22: (0, 3, 2, True, 0, 0, 0, "dcache.isw"),
    0x21: (0, 4, 2, True, 0, 0, 0, "dcache.csw"),
    0x23: (0, 5, 2, True, 0, 0, 0, "dcache.cisw"),
    0x26: (0, 6, 1, True, 0, 0, 1, "dcache.iva"),
    0x25: (0, 7, 1, True, 0, 0, 1, "dcache.cva"),
    0x27: (0, 8, 1, True, 0, 0, 1, "dcache.civa"),
    0x24: (0, 9, 1, True, 0, 0, 1, "dcache.cval1"),
    0x2A: (0, 10, 3, True, 1, 0, 0, "dcache.ipa"),
    0x29: (0, 11, 3, True, 1, 0, 0, "dcache.cpa"),
    0x28: (0, 12, 3, True, 0, 0, 0, "dcache.cpal1"),
    0x2B: (0, 13, 3, True, 1, 0, 0, "dcache.cipa"),
    0x10: (1, 0, 0, False, 0, 0, 0, "icache.iall"),
    0x11: (1, 1, 0, False, 1, 0, 0, "icache.ialls"),
    0x30: (1, 2, 1, True, 0, 0, 1, "icache.iva"),
    0x38: (1, 3, 3, True, 1, 0, 0, "icache.ipa"),
    0x16: (2, 0, 0, False, 0, 0, 0, "l2cache.iall"),
    0x15: (2, 1, 0, False, 0, 0, 0, "l2cache.call"),
    0x17: (2, 2, 0, False, 0, 0, 0, "l2cache.ciall"),
    0x18: (3, 0, 0, False, 0, 0, 0, "sync"),
    0x19: (3, 1, 0, False, 1, 0, 0, "sync.s"),
    0x1A: (3, 2, 0, False, 0, 1, 0, "sync.i"),
    0x1B: (3, 3, 0, False, 1, 1, 0, "sync.is"),
}

# Extended (A extension) AMO funct5 -> canonical function name (adjudication B9).
AMO_FUNCS = {
    0b00000: "ADD",
    0b00001: "SWAP",
    0b00100: "XOR",
    0b01000: "OR",
    0b01100: "AND",
    0b10000: "MIN",
    0b10100: "MAX",
    0b11000: "MINU",
    0b11100: "MAXU",
}

# compressed-load accessible registers (x8..x15)
def _creg(v):
    return 8 + (v & 7)


# ---------------------------------------------------------------------------
# Bit / field helpers
# ---------------------------------------------------------------------------
def _sext(value, bits):
    sign = 1 << (bits - 1)
    mask = (1 << bits) - 1
    v = value & mask
    return (v ^ sign) - sign


def _u32(v):
    return v & 0xFFFFFFFF


CLASS_FIELDS = (
    "src0_class", "src1_class", "src2_class", "dst_class",
    "pred_src_class", "pred_dst_class",
)


def _blank(inst_len, legal=False):
    d = {k: 0 for k in LUOP_LAYOUT}
    for cf in CLASS_FIELDS:
        d[cf] = REG_CLASS["INT"]
    d["op_class"] = OP_CLASS["ILLEGAL"]
    d["function_id"] = FN["ILLEGAL_OP"]
    d["imm_kind"] = IMM_KIND["NONE"]
    d["cf_kind"] = CF_KIND["SEQ"]
    d["exc_class"] = EXC_CLASS["NONE"] if legal else EXC_CLASS["ILLEGAL"]
    d["exc_vld"] = 0 if legal else 1
    d["first"] = 1
    d["last"] = 1
    d["group_seq"] = 0
    d["macro_ref"] = 0
    d["serial_before"] = 0
    d["serial_after"] = 0
    d["privileged"] = 0
    d["inst_len"] = inst_len
    d["operand_size"] = OPERAND_SIZE["B8"]
    d["result_mode"] = RESULT_MODE["NONE"]
    return d


def _illegal(inst_len):
    return _blank(inst_len, legal=False)


def _set(d, cls, fn):
    d["op_class"] = OP_CLASS[cls]
    d["function_id"] = FN[fn]


def _norm_reg(idx):
    """Map a 6-bit register field to canonical (reg_class, idx).

    Adjudication G.2: idx==32 (RV has no x32) is the Pass 1 TEMP_INT window
    (size 1) -> (REG_CLASS.TEMP_INT, 0).  idx 0..31 stay INT/idx; idx 33..63
    are reserved and preserved as INT/idx."""
    raw = int(idx) & 0x3F
    if raw == 32:
        return REG_CLASS["TEMP_INT"], 0
    return REG_CLASS["INT"], raw


def _src(d, n, idx, vld=True):
    cls, stored = _norm_reg(idx)
    d["src%d_class" % n] = cls
    d["src%d_idx" % n] = stored
    d["src%d_vld" % n] = 1 if vld else 0


def _dst(d, idx, intent=True):
    if not intent:
        d["dst_class"] = REG_CLASS["INT"]
        d["dst_idx"] = 0
        d["dst_vld"] = 0
        return
    raw = int(idx) & 0x3F
    cls, stored = _norm_reg(raw)
    d["dst_class"] = cls
    d["dst_idx"] = stored
    # Raw TEMP_INT idx=32 is a real temp register (not x0), so it keeps
    # write-intent validity even though canonical stored idx becomes 0.
    d["dst_vld"] = 1 if raw != 0 else 0


def normalize_operand_fields(d):
    """Apply G.2 TEMP_INT normalization uniformly across all operand fields.

    Public helper for callers that overlay legacy 6-bit IR register fields
    (e.g. packer overlay, or golden selftest overlay vectors).  Any operand
    (src0/1/2, dst, pred_src, pred_dst) carrying idx==32 becomes
    reg_class=TEMP_INT, idx=0; validity bits are preserved.
    """
    for pref in ("src0", "src1", "src2", "dst", "pred_src", "pred_dst"):
        if d.get(pref + "_idx", 0) == 32:
            d[pref + "_class"] = REG_CLASS["TEMP_INT"]
            d[pref + "_idx"] = 0
    return d


def _apply_operand_overlay(d, overlay):
    """Optional Pass 1 legacy-IR operand overlay (selftest/packer simulation).

    `overlay` is a dict of operand field names (src0_idx, dst_vld, ...) whose
    raw 6-bit register indices are normalized by G.2 after overlay.
    """
    if not overlay:
        return d
    idx_keys = {"src0_idx", "src1_idx", "src2_idx", "dst_idx",
                "pred_src_idx", "pred_dst_idx"}
    vld_keys = {"src0_vld", "src1_vld", "src2_vld", "dst_vld",
                "pred_src_vld", "pred_dst_vld"}
    for k, v in overlay.items():
        if k in idx_keys:
            raw = int(v) & 0x3F
            pref = k[:-4]
            cls, stored = _norm_reg(raw)
            d[pref + "_class"] = cls
            d[pref + "_idx"] = stored
            # Raw TEMP_INT (idx=32) is a real temp, not x0: a dst overlay
            # implies write-intent validity unless vld is overlaid explicitly.
            if pref == "dst" and raw == 32 and "dst_vld" not in overlay:
                d["dst_vld"] = 1
        elif k in vld_keys:
            d[k] = 1 if v else 0
        else:
            raise ValueError("unsupported overlay field: %r" % (k,))
    return normalize_operand_fields(d)


def _imm(d, value, kind="INLINE"):
    d["imm"] = _u32(value)
    d["imm_kind"] = IMM_KIND[kind]


# ---------------------------------------------------------------------------
# Immediate field decoding
# ---------------------------------------------------------------------------
def _imm_i(op):
    return _sext(op >> 20, 12)


def _imm_s(op):
    v = (((op >> 25) & 0x7F) << 5) | ((op >> 7) & 0x1F)
    return _sext(v, 12)


def _imm_b(op):
    v = (((op >> 31) & 1) << 12) | (((op >> 7) & 1) << 11) | \
        (((op >> 25) & 0x3F) << 5) | (((op >> 8) & 0xF) << 1)
    return _sext(v, 13)


def _imm_u20(op):
    return op >> 12  # raw 20-bit upper immediate


def _imm_j(op):
    v = (((op >> 31) & 1) << 20) | (((op >> 21) & 0x3FF) << 1) | \
        (((op >> 20) & 1) << 11) | (((op >> 12) & 0xFF) << 12)
    return _sext(v, 21)


# ---------------------------------------------------------------------------
# FP / vector legality and classification
# ---------------------------------------------------------------------------
def _fp_encoding_info(op):
    """Return (valid_encoding, uses_rm) for an OP-FP/FMA opcode word."""
    opc = op & 0x7F
    funct3 = (op >> 12) & 7
    if opc in (0x43, 0x47, 0x4B, 0x4F):  # FMA R4 format
        fmt = (op >> 25) & 0x3
        return (fmt in (0, 1, 2), True)
    if opc != 0x53:  # OP-FP
        return (False, False)
    funct5 = (op >> 27) & 0x1F
    fmt = (op >> 25) & 0x3
    rs2 = (op >> 20) & 0x1F
    if fmt not in (0, 1, 2):  # 11 = Q, not implemented
        return (False, False)
    if funct5 in (0b00000, 0b00001, 0b00010, 0b00011):
        return (True, True)  # fadd / fsub / fmul / fdiv
    if funct5 == 0b01011:  # fsqrt
        return (rs2 == 0, True)
    if funct5 == 0b00100:  # fsgnj / fsgnjn / fsgnjx
        return (funct3 <= 2, False)
    if funct5 == 0b00101:  # fmin / fmax
        return (funct3 <= 1, False)
    if funct5 == 0b10100:  # feq / flt / fle
        return (funct3 <= 2, False)
    if funct5 == 0b11100:  # fmv.x.f (funct3=0) / fclass (funct3=1)
        return (funct3 in (0, 1) and rs2 == 0, False)
    if funct5 == 0b11110:  # fmv.f.x
        return (funct3 == 0 and rs2 == 0, False)
    if funct5 == 0b11000:  # fcvt.int.f : .w/.wu/.l/.lu <- S/D/H
        return (rs2 <= 3, True)
    if funct5 == 0b11010:  # fcvt.f.int : S/D/H <- .w/.wu/.l/.lu
        return (rs2 <= 3, True)
    if funct5 == 0b01000:  # fcvt between FP formats
        return (rs2 <= 2 and rs2 != fmt, True)
    return (False, False)


def _fp_legal(op, ctx):
    valid, uses_rm = _fp_encoding_info(op)
    if not valid:
        return False
    if int(ctx.get("fs", 0)) == 0:
        return False
    if uses_rm:
        rm = (op >> 12) & 7
        if rm in (5, 6):
            return False
        if rm == 7 and int(ctx.get("frm", 0)) in (5, 6, 7):
            return False
    return True


def _fp_fmv_operand_size(op):
    """Canonical fp width for fmv.h.x / fmv.w.x / fmv.d.x (OP-FP fmv.f.x).

    Returns the OPERAND_SIZE value B16/B32/B64 for the three width-distinct
    move-to-FP forms; returns None for every other FP encoding.  Pass 1
    otherwise leaves FP operand_size at the B8 zero default (adjudication E.4);
    these three forms are semantically width-distinct (collision class 3), so
    operand_size carries the FP format width.
    """
    if (op & 0x7F) != 0x53:          # OP-FP
        return None
    if ((op >> 27) & 0x1F) != 0b11110:   # funct5 = fmv.f.x
        return None
    if ((op >> 12) & 7) != 0 or ((op >> 20) & 0x1F) != 0:
        return None                   # funct3=0, rs2=0
    fmt = (op >> 25) & 3
    return {
        2: OPERAND_SIZE["B16"],       # H / half
        0: OPERAND_SIZE["B32"],       # W / single
        1: OPERAND_SIZE["B64"],       # D / double
    }.get(fmt)


def _make_fp(inst_len, op=None):
    d = _blank(inst_len, legal=True)
    d["op_class"] = OP_CLASS["FP"]
    d["function_id"] = 0
    d["ext_func"] = 0
    d["attributes"] = ATTR_UNSUPPORTED
    if op is not None:
        fmv_opsz = _fp_fmv_operand_size(op)
        if fmv_opsz is not None:
            d["operand_size"] = fmv_opsz
    return d


def _make_fp_mem(inst_len, op, is_store):
    """Canonical scalar FP load/store form (P2CX, opcode 0x07/0x27 f3=1..3).

    op_class=LOAD/STORE_ADDR with LD_FP/ST_FP function_id, width in
    operand_size (B16/B32/B64), decoder offset in imm[11:0], base rs1 in
    src0 (legacy IR_SRC0_VLD=1), no dst (legacy IR_DST_VLD=0 for FP dest).
    """
    d = _blank(inst_len, legal=True)
    _set(d, "STORE_ADDR" if is_store else "LOAD",
         "ST_FP" if is_store else "LD_FP")
    funct3 = (op >> 12) & 7
    _src(d, 0, (op >> 15) & 0x1F, True)
    d["operand_size"] = {
        1: OPERAND_SIZE["B16"], 2: OPERAND_SIZE["B32"],
        3: OPERAND_SIZE["B64"],
    }[funct3]
    d["result_mode"] = RESULT_MODE["NONE"]
    _imm(d, _imm_s(op) if is_store else _imm_i(op))
    return d


def _make_fp_idx_mem(inst_len, op, is_store):
    """Canonical custom-0 indexed FP load/store (fl/fr*/ur* forms, f3=6/7).

    shift exponent -> ext_func[1:0]; decoder offset is 0 in imm[11:0];
    attrs[10]=INDEXED, attrs[6]=OFF_ZEXT for ur; width B32/B64 from op[29];
    flrw/flurw carry the legacy sign_extend=1 quirk as result_mode=SEXT.
    """
    d = _blank(inst_len, legal=True)
    _set(d, "STORE_ADDR" if is_store else "LOAD",
         "ST_FP" if is_store else "LD_FP")
    rs1 = (op >> 15) & 0x1F
    rs2 = (op >> 20) & 0x1F
    _src(d, 0, rs1, True)
    _src(d, 1, rs2, True)
    is_d = (op >> 29) & 1
    ur = (op >> 28) & 1
    d["operand_size"] = OPERAND_SIZE["B64" if is_d else "B32"]
    if is_store or is_d:
        d["result_mode"] = RESULT_MODE["NONE"]
    else:
        d["result_mode"] = RESULT_MODE["SEXT"]  # flrw/flurw quirk
    d["ext_func"] = (op >> 25) & 0x3
    _imm(d, 0)
    d["attributes"] = ATTR_INDEXED | (ATTR_OFF_ZEXT if ur else 0)
    return d


def _make_vec(inst_len, fn=None):
    d = _blank(inst_len, legal=True)
    d["op_class"] = OP_CLASS["VECTOR"]
    d["function_id"] = FN[fn] if fn else 0
    d["ext_func"] = 0
    d["attributes"] = ATTR_UNSUPPORTED
    return d


def _vec_cfg_fn(op):
    """Return canonical FN name if OP-V word is a vset* config instruction."""
    funct3 = (op >> 12) & 7
    if funct3 != 7:
        return None
    if (op >> 31) & 1 == 0:                      # vsetvli (bit31=0)
        return "VSETVLI"
    if ((op >> 30) & 3) == 3:                    # vsetivli
        return "VSETIVLI"
    if ((op >> 25) & 0x7F) == 0b1000000:         # vsetvl
        return "VSETVL"
    return None


def _vec_cfg(op):
    """True if OP-V word is a vset* configuration instruction."""
    return _vec_cfg_fn(op) is not None


def _vec_move_fn(op):
    """Return canonical FN name for vmv.v.x / vmv.s.x, else None."""
    funct3 = (op >> 12) & 7
    if funct3 == 0b100 and ((op >> 25) & 0x7F) == 0b0101111:
        return "VMV_V_X"
    if funct3 == 0b110 and ((op >> 25) & 0x7F) == 0b0011011:
        return "VMV_S_X"
    return None


# ---------------------------------------------------------------------------
# Custom-0 (T-Head) decoder (opcode 0001011, requires ctx.cskyee)
# ---------------------------------------------------------------------------
def _decode_custom(op, ctx, inst_len):
    funct3 = (op >> 12) & 7
    rd = (op >> 7) & 0x1F
    rs1 = (op >> 15) & 0x1F
    rs2 = (op >> 20) & 0x1F

    # funct3 == 000: cache/sync family (bits31:26==0, rd==0, op6:0==0x0B)
    if funct3 == 0:
        if ((op >> 26) & 0x3F) != 0 or rd != 0:
            return _illegal(inst_len)
        subop = (op >> 20) & 0x3F
        if subop not in CACHE_TABLE:
            return _illegal(inst_len)
        family, op_idx, mode, has_rs1, share, flush, mmu, _name = CACHE_TABLE[subop]
        if not has_rs1 and rs1 != 0:
            return _illegal(inst_len)
        d = _blank(inst_len, legal=True)
        if family == 3:
            _set(d, "BARRIER", "DRAIN")
        else:
            _set(d, "BARRIER", "CACHEOP")
        # adjudication B8: ext_func[10:0] = opcode[25:15] raw
        d["ext_func"] = (op >> 15) & 0x7FF
        attrs = 0
        if share:
            attrs |= ATTR_CACHE_SHARE
        if flush:
            attrs |= ATTR_CACHE_FLUSH
        if mmu:
            attrs |= ATTR_CACHE_MMU
        d["attributes"] = attrs
        if has_rs1:
            _src(d, 0, rs1, True)
        d["serial_before"] = 1
        d["serial_after"] = 1
        return d

    # funct3 == 001: T-Head ALU / multiply custom ops
    if funct3 == 1:
        f7 = (op >> 25) & 0x7F

        # addsl: op[31:25] = 00000?? (shift in op[26:25])
        if ((op >> 27) & 0x1F) == 0:
            shift = (op >> 25) & 0x3
            d = _blank(inst_len, legal=True)
            _set(d, "INT_ALU", "ADDSL")
            _src(d, 0, rs1, True)
            _src(d, 1, rs2, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B64"]
            d["result_mode"] = RESULT_MODE["NONE"]
            _imm(d, shift)
            return d

        # srri: op[31:26] = 000100, imm6 = op[25:20]
        if ((op >> 26) & 0x3F) == 0b000100:
            shamt = (op >> 20) & 0x3F
            d = _blank(inst_len, legal=True)
            _set(d, "INT_SHIFT", "ROTR")
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B64"]
            d["result_mode"] = RESULT_MODE["NONE"]
            _imm(d, shamt)
            return d

        # srriw: op[31:25] = 0001010 (bit25 fixed 0 per ID table, B13),
        # imm5 = op[24:20]
        if f7 == 0b0001010:
            shamt = (op >> 20) & 0x1F
            d = _blank(inst_len, legal=True)
            _set(d, "INT_SHIFT", "ROTR")
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B32"]
            d["result_mode"] = RESULT_MODE["W32"]
            _imm(d, shamt)
            return d

        # unary byte/bit ops (rs2 field must be zero)
        unary = {
            0b1000000: ("tstnbz", "TSTNBZ"),
            0b1000001: ("rev", "REV"),
            0b1000010: ("ff0", "FF0"),
            0b1000011: ("ff1", "FF1"),
            0b1001000: ("revw", "REV"),
        }
        if f7 in unary:
            name, fn = unary[f7]
            if rs2 != 0:
                return _illegal(inst_len)
            d = _blank(inst_len, legal=True)
            _set(d, "INT_ALU", fn)
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            if name == "revw":
                d["operand_size"] = OPERAND_SIZE["B32"]
                d["result_mode"] = RESULT_MODE["W32"]
            else:
                d["operand_size"] = OPERAND_SIZE["B64"]
                d["result_mode"] = RESULT_MODE["NONE"]
            return d

        # tst: op[31:26] = 100010, imm6 = op[25:20]
        if ((op >> 26) & 0x3F) == 0b100010:
            bitidx = (op >> 20) & 0x3F
            d = _blank(inst_len, legal=True)
            _set(d, "INT_ALU", "TST")
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B64"]
            d["result_mode"] = RESULT_MODE["ZEXT"]
            _imm(d, bitidx)
            return d

        # conditional moves: rd <- rs1 if (rs2==0 / rs2!=0) else rd
        if f7 in (0b0100000, 0b0100001):
            fn = "MVEQZ" if f7 == 0b0100000 else "MVNEZ"
            d = _blank(inst_len, legal=True)
            _set(d, "INT_ALU", fn)
            _src(d, 0, rs1, True)
            _src(d, 1, rs2, True)
            _src(d, 2, rd, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B64"]
            d["result_mode"] = RESULT_MODE["NONE"]
            return d

        # T-Head multiply-accumulate family: rd <- rd +/- product
        # adjudication B7: MUL for 64-bit forms, MULW for word/half forms,
        # ext_func[3:0] = 1..6; word/half forms use B32/W32.
        mul_ops = {
            0b0010000: (EXTF_TH_MULA, "MUL", "B64", "NONE"),
            0b0010001: (EXTF_TH_MULS, "MUL", "B64", "NONE"),
            0b0010010: (EXTF_TH_MULAW, "MULW", "B32", "W32"),
            0b0010011: (EXTF_TH_MULSW, "MULW", "B32", "W32"),
            0b0010100: (EXTF_TH_MULAH, "MULW", "B32", "W32"),
            0b0010101: (EXTF_TH_MULSH, "MULW", "B32", "W32"),
        }
        if f7 in mul_ops:
            extf, fn, opsz, res = mul_ops[f7]
            d = _blank(inst_len, legal=True)
            _set(d, "INT_MUL", fn)
            d["ext_func"] = extf
            _src(d, 0, rs1, True)
            _src(d, 1, rs2, True)
            _src(d, 2, rd, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE[opsz]
            d["result_mode"] = RESULT_MODE[res]
            return d

        return _illegal(inst_len)

    # funct3 == 010 / 011: ext / extu
    if funct3 in (2, 3):
        m = (op >> 26) & 0x3F
        l = (op >> 20) & 0x3F
        # RTL 6-bit subtract: width-1.  Behaviour for m<l is architecturally
        # unpredictable; use the wrap-6 value for deterministic comparison.
        width_m1 = (m - l) & 0x3F
        d = _blank(inst_len, legal=True)
        _set(d, "BITFIELD", "EXT" if funct3 == 2 else "EXTU")
        _src(d, 0, rs1, True)
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = (RESULT_MODE["SEXT"] if funct3 == 2
                            else RESULT_MODE["ZEXT"])
        # adjudication B4: imm[5:0]=lsb(op[25:20]), imm[11:6]=width-1
        _imm(d, ((width_m1 & 0x3F) << 6) | (l & 0x3F))
        return d

    # funct3 == 100: indexed loads (integer)
    if funct3 == 4:
        sel5 = (op >> 27) & 0x1F
        shift = (op >> 25) & 0x3
        valid_ld = {0x00, 0x04, 0x08, 0x0C,
                    0x10, 0x14, 0x18,
                    0x02, 0x06, 0x0A, 0x0E,
                    0x12, 0x16, 0x1A}
        if sel5 not in valid_ld:
            return _illegal(inst_len)
        size_code = (sel5 >> 2) & 0x3
        unsigned = (sel5 >> 4) & 1
        ur = (sel5 >> 1) & 1
        sizes = ("B8", "B16", "B32", "B64")
        d = _blank(inst_len, legal=True)
        _set(d, "LOAD", "LD")
        _src(d, 0, rs1, True)
        _src(d, 1, rs2, True)
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE[sizes[size_code]]
        if size_code == 3:
            d["result_mode"] = RESULT_MODE["NONE"]
        elif unsigned:
            d["result_mode"] = RESULT_MODE["ZEXT"]
        else:
            d["result_mode"] = RESULT_MODE["SEXT"]
        d["ext_func"] = shift
        d["attributes"] = ATTR_INDEXED | (ATTR_OFF_ZEXT if ur else 0)
        _imm(d, 0)
        return d

    # funct3 == 101: indexed stores (integer)
    if funct3 == 5:
        sel5 = (op >> 27) & 0x1F
        shift = (op >> 25) & 0x3
        valid_st = {0x00, 0x02, 0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E}
        if sel5 not in valid_st:
            return _illegal(inst_len)
        size_code = (sel5 >> 2) & 0x3
        ur = (sel5 >> 1) & 1
        sizes = ("B8", "B16", "B32", "B64")
        d = _blank(inst_len, legal=True)
        _set(d, "STORE_ADDR", "ST")
        _src(d, 0, rs1, True)
        _src(d, 1, rs2, True)
        _src(d, 2, rd, True)   # store data register is in rd field for s* encodings
        d["operand_size"] = OPERAND_SIZE[sizes[size_code]]
        d["result_mode"] = RESULT_MODE["NONE"]
        d["ext_func"] = shift
        d["attributes"] = ATTR_INDEXED | (ATTR_OFF_ZEXT if ur else 0)
        _imm(d, 0)
        return d

    # funct3 == 110 / 111: indexed FP loads / stores
    if funct3 in (6, 7):
        sel5 = (op >> 27) & 0x1F
        if sel5 not in (0x08, 0x0C, 0x0A, 0x0E):
            return _illegal(inst_len)
        if int(ctx.get("fs", 0)) == 0:
            return _illegal(inst_len)
        return _make_fp_idx_mem(inst_len, op, is_store=(funct3 == 7))

    return _illegal(inst_len)


# ---------------------------------------------------------------------------
# 32-bit decoder
# ---------------------------------------------------------------------------
def _decode32(op, ctx, inst_len, role=ROLE_NORMAL):
    opc = op & 0x7F
    rd = (op >> 7) & 0x1F
    rs1 = (op >> 15) & 0x1F
    rs2 = (op >> 20) & 0x1F
    funct3 = (op >> 12) & 7

    # ---- LUI / AUIPC ----
    if opc == 0x37:
        d = _blank(inst_len, legal=True)
        _set(d, "INT_ALU", "LUI")
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        _imm(d, (op & 0xFFFFF000))
        return d

    if opc == 0x17:
        d = _blank(inst_len, legal=True)
        _set(d, "INT_ALU", "ADD")
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        d["pc_src"] = 1
        _imm(d, (op & 0xFFFFF000))
        return d

    # ---- pseudo-auipc legacy split opcode 7'b0011111 ----
    if opc == 0x1F:
        d = _blank(inst_len, legal=True)
        _set(d, "INT_ALU", "ADD")
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        d["pc_src"] = 1
        # adjudication B11: imm=4 (4-byte) or 2 (2-byte compressed piece)
        _imm(d, 4 if inst_len == 4 else 2)
        return d

    # ---- JAL ----
    if opc == 0x6F:
        d = _blank(inst_len, legal=True)
        if rd == 0:
            _set(d, "BRANCH", "JMP")
            d["cf_kind"] = CF_KIND["JMP"]
        else:
            _set(d, "BRANCH", "CALL")
            d["cf_kind"] = CF_KIND["CALL"]
        _dst(d, rd, True)
        if role == ROLE_LINK_JMP:
            d["dst_vld"] = 0
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        d["pc_src"] = 1
        _imm(d, _imm_j(op))
        return d

    # ---- JALR ----
    if opc == 0x67:
        if funct3 != 0:
            return _illegal(inst_len)
        d = _blank(inst_len, legal=True)
        if rd == 0:
            if rs1 in (1, 5):
                _set(d, "BRANCH", "RET")
                d["cf_kind"] = CF_KIND["RET"]
            else:
                _set(d, "BRANCH", "JMPR")
                d["cf_kind"] = CF_KIND["INDIRECT_BR"]
        else:
            _set(d, "BRANCH", "CALLR")
            d["cf_kind"] = CF_KIND["INDIRECT_CALL"]
        _src(d, 0, rs1, True)
        _dst(d, rd, True)
        if role == ROLE_LINK_JMP:
            d["dst_vld"] = 0
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        d["pc_src"] = 1
        _imm(d, _imm_i(op))
        return d

    # ---- conditional branches ----
    if opc == 0x63:
        cond_map = {
            0: "EQ", 1: "NE",
            4: "LT", 5: "GE", 6: "LTU", 7: "GEU",
        }
        if funct3 not in cond_map:
            return _illegal(inst_len)
        d = _blank(inst_len, legal=True)
        _set(d, "BRANCH", "BRCC")
        _src(d, 0, rs1, True)
        _src(d, 1, rs2, True)
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        d["attributes"] = COND[cond_map[funct3]]
        d["cf_kind"] = CF_KIND["COND_BR"]
        d["pc_src"] = 1
        _imm(d, _imm_b(op))
        return d

    # ---- loads ----
    if opc == 0x03:
        load_map = {
            0: ("B8", "SEXT"), 1: ("B16", "SEXT"), 2: ("B32", "SEXT"),
            3: ("B64", "NONE"),
            4: ("B8", "ZEXT"), 5: ("B16", "ZEXT"), 6: ("B32", "ZEXT"),
        }
        if funct3 not in load_map:
            return _illegal(inst_len)
        sz, res = load_map[funct3]
        d = _blank(inst_len, legal=True)
        _set(d, "LOAD", "LD")
        _src(d, 0, rs1, True)
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE[sz]
        d["result_mode"] = RESULT_MODE[res]
        _imm(d, _imm_i(op))
        return d

    # ---- stores ----
    if opc == 0x23:
        st_sizes = {0: "B8", 1: "B16", 2: "B32", 3: "B64"}
        if funct3 not in st_sizes:
            return _illegal(inst_len)
        d = _blank(inst_len, legal=True)
        _set(d, "STORE_ADDR", "ST")
        _src(d, 0, rs1, True)
        _src(d, 1, rs2, True)
        d["operand_size"] = OPERAND_SIZE[st_sizes[funct3]]
        d["result_mode"] = RESULT_MODE["NONE"]
        _imm(d, _imm_s(op))
        return d

    # ---- OP-IMM ----
    if opc == 0x13:
        d = _blank(inst_len, legal=True)
        if funct3 == 0:
            _set(d, "INT_ALU", "ADD")
        elif funct3 == 1:
            if ((op >> 26) & 0x3F) != 0:
                return _illegal(inst_len)
            _set(d, "INT_SHIFT", "LSL")
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B64"]
            d["result_mode"] = RESULT_MODE["NONE"]
            _imm(d, (op >> 20) & 0x3F)
            return d
        elif funct3 == 2:
            _set(d, "INT_ALU", "SLT")
        elif funct3 == 3:
            _set(d, "INT_ALU", "SLTU")
        elif funct3 == 4:
            _set(d, "INT_ALU", "XOR")
        elif funct3 == 5:
            f6 = (op >> 26) & 0x3F
            if f6 == 0:
                _set(d, "INT_SHIFT", "LSR")
            elif f6 == 0b010000:
                _set(d, "INT_SHIFT", "ASR")
            else:
                return _illegal(inst_len)
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B64"]
            d["result_mode"] = RESULT_MODE["NONE"]
            _imm(d, (op >> 20) & 0x3F)
            return d
        elif funct3 == 6:
            _set(d, "INT_ALU", "OR")
        else:
            _set(d, "INT_ALU", "AND")
        _src(d, 0, rs1, True)
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        _imm(d, _imm_i(op))
        return d

    # ---- OP-IMM-32 ----
    if opc == 0x1B:
        d = _blank(inst_len, legal=True)
        if funct3 == 0:
            _set(d, "INT_ALU", "ADD")
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B32"]
            d["result_mode"] = RESULT_MODE["W32"]
            _imm(d, _imm_i(op))
            return d
        if funct3 == 1:
            if ((op >> 25) & 0x7F) != 0:
                return _illegal(inst_len)
            _set(d, "INT_SHIFT", "LSL")
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B32"]
            d["result_mode"] = RESULT_MODE["W32"]
            _imm(d, (op >> 20) & 0x1F)
            return d
        if funct3 == 5:
            f7 = (op >> 25) & 0x7F
            if f7 == 0:
                _set(d, "INT_SHIFT", "LSR")
            elif f7 == 0b0100000:
                _set(d, "INT_SHIFT", "ASR")
            else:
                return _illegal(inst_len)
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = OPERAND_SIZE["B32"]
            d["result_mode"] = RESULT_MODE["W32"]
            _imm(d, (op >> 20) & 0x1F)
            return d
        return _illegal(inst_len)

    # ---- OP ----
    if opc == 0x33:
        f7 = (op >> 25) & 0x7F
        cls = None
        fn = None
        if f7 == 0:
            cls, fn = {
                0: ("INT_ALU", "ADD"), 1: ("INT_SHIFT", "LSL"),
                2: ("INT_ALU", "SLT"), 3: ("INT_ALU", "SLTU"),
                4: ("INT_ALU", "XOR"), 5: ("INT_SHIFT", "LSR"),
                6: ("INT_ALU", "OR"), 7: ("INT_ALU", "AND"),
            }.get(funct3, (None, None))
        elif f7 == 0b0100000:
            cls, fn = {
                0: ("INT_ALU", "SUB"), 5: ("INT_SHIFT", "ASR"),
            }.get(funct3, (None, None))
            if role == ROLE_AMO_ALU and cls is None:
                cls, fn = {
                    2: ("INT_ALU", "MIN"), 3: ("INT_ALU", "MINU"),
                }.get(funct3, (None, None))
        elif f7 == 0b0110000 and role == ROLE_AMO_ALU:
            # T-Head pseudo min/max encodings (adjudication B14): legal only
            # in AMO_ALU role; illegal in the raw stream.
            cls, fn = {
                2: ("INT_ALU", "MAX"), 3: ("INT_ALU", "MAXU"),
            }.get(funct3, (None, None))
        elif f7 == 1:
            cls, fn = {
                0: ("INT_MUL", "MUL"), 1: ("INT_MUL", "MULH"),
                2: ("INT_MUL", "MULHSU"), 3: ("INT_MUL", "MULHU"),
                4: ("INT_DIV", "DIV"), 5: ("INT_DIV", "DIVU"),
                6: ("INT_DIV", "REM"), 7: ("INT_DIV", "REMU"),
            }.get(funct3, (None, None))
        if cls is None or fn is None:
            return _illegal(inst_len)
        d = _blank(inst_len, legal=True)
        _set(d, cls, fn)
        _src(d, 0, rs1, True)
        _src(d, 1, rs2, True)
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE["B64"]
        d["result_mode"] = RESULT_MODE["NONE"]
        return d

    # ---- OP-32 ----
    if opc == 0x3B:
        f7 = (op >> 25) & 0x7F
        if f7 == 0:
            m = {0: ("INT_ALU", "ADD"), 1: ("INT_SHIFT", "LSL"),
                 5: ("INT_SHIFT", "LSR")}
        elif f7 == 0b0100000:
            m = {0: ("INT_ALU", "SUB"), 5: ("INT_SHIFT", "ASR")}
            if role == ROLE_AMO_ALU and funct3 in (2, 3):
                # T-Head pseudo min/minu word encodings (adjudication B14)
                m = {2: ("INT_ALU", "MIN"), 3: ("INT_ALU", "MINU")}
        elif f7 == 0b0110000 and role == ROLE_AMO_ALU:
            if funct3 in (2, 3):
                m = {2: ("INT_ALU", "MAX"), 3: ("INT_ALU", "MAXU")}
            else:
                m = {}
        elif f7 == 1:
            m = {0: ("INT_MUL", "MUL"), 4: ("INT_DIV", "DIV"),
                 5: ("INT_DIV", "DIVU"), 6: ("INT_DIV", "REM"),
                 7: ("INT_DIV", "REMU")}
        else:
            m = {}
        if funct3 not in m:
            return _illegal(inst_len)
        cls, fn = m[funct3]
        d = _blank(inst_len, legal=True)
        _set(d, cls, fn)
        _src(d, 0, rs1, True)
        _src(d, 1, rs2, True)
        _dst(d, rd, True)
        d["operand_size"] = OPERAND_SIZE["B32"]
        d["result_mode"] = RESULT_MODE["W32"]
        return d

    # ---- MISC-MEM: FENCE / FENCE.I ----
    if opc == 0x0F:
        if funct3 == 0:
            d = _blank(inst_len, legal=True)
            _set(d, "BARRIER", "FENCE")
            fm = (op >> 28) & 0xF
            pred = (op >> 24) & 0xF
            succ = (op >> 20) & 0xF
            _imm(d, (fm << 8) | (pred << 4) | succ)
            d["serial_before"] = 1
            d["serial_after"] = 1
            return d
        if funct3 == 1:
            d = _blank(inst_len, legal=True)
            _set(d, "BARRIER", "FENCE_I")
            d["serial_before"] = 1
            d["serial_after"] = 1
            return d
        return _illegal(inst_len)

    # ---- AMO / LR / SC ----
    if opc == 0x2F:
        if funct3 not in (2, 3):
            return _illegal(inst_len)
        word = (funct3 == 2)
        funct5 = (op >> 27) & 0x1F
        aq = (op >> 26) & 1
        rl = (op >> 25) & 1
        attrs = (ATTR_AQ if aq else 0) | (ATTR_RL if rl else 0)
        opsz = OPERAND_SIZE["B32"] if word else OPERAND_SIZE["B64"]
        rmode_ld = RESULT_MODE["SEXT"] if word else RESULT_MODE["NONE"]

        # Explicit split roles 3/4/5/7 are trusted (with consistency check);
        # role NORMAL decodes the raw architectural AMO-class instruction.
        if role in (ROLE_AMO_LR, ROLE_AMO_SC, ROLE_AMO_LOAD, ROLE_AMO_STORE):
            eff = role
        else:
            eff = ROLE_NORMAL

        if eff == ROLE_AMO_LR and funct5 != 0b00010:
            return _illegal(inst_len)
        if eff == ROLE_AMO_SC and funct5 != 0b00011:
            return _illegal(inst_len)
        if eff in (ROLE_AMO_LOAD, ROLE_AMO_STORE) and funct5 not in AMO_FUNCS:
            return _illegal(inst_len)

        # LR requires rs2 == 0 (architectural encoding rule).
        if funct5 == 0b00010 and rs2 != 0:
            return _illegal(inst_len)

        if eff == ROLE_AMO_LR or (eff == ROLE_NORMAL and funct5 == 0b00010):
            d = _blank(inst_len, legal=True)
            _set(d, "LOAD", "LD_EXCL")
            _src(d, 0, rs1, True)
            _dst(d, rd, True)
            d["operand_size"] = opsz
            d["result_mode"] = rmode_ld
            d["attributes"] = attrs
            return d

        if eff == ROLE_AMO_SC or (eff == ROLE_NORMAL and funct5 == 0b00011):
            d = _blank(inst_len, legal=True)
            _set(d, "STORE_ADDR", "ST_EXCL")
            _src(d, 0, rs1, True)
            # Adjudication B9 / §C: SC success flag writeback in dst (rd),
            # store data in src2 (rs2 field).
            _src(d, 2, rs2, True)
            _dst(d, rd, True)
            d["operand_size"] = opsz
            d["result_mode"] = RESULT_MODE["NONE"]
            d["attributes"] = attrs
            return d

        if eff == ROLE_AMO_LOAD:
            d = _blank(inst_len, legal=True)
            _set(d, "LOAD", "LD_AMO")
            _src(d, 0, rs1, True)
            _src(d, 1, rs2, True)
            _dst(d, rd, True)
            d["operand_size"] = opsz
            d["result_mode"] = rmode_ld
            d["attributes"] = attrs
            return d

        if eff == ROLE_AMO_STORE:
            d = _blank(inst_len, legal=True)
            _set(d, "STORE_ADDR", "ST_AMO")
            _src(d, 0, rs1, True)
            # Adjudication B9: store data goes to src2 (rs2 field).
            _src(d, 2, rs2, True)
            d["operand_size"] = opsz
            d["result_mode"] = RESULT_MODE["NONE"]
            d["attributes"] = attrs
            return d

        if eff == ROLE_NORMAL and funct5 in AMO_FUNCS:
            d = _blank(inst_len, legal=True)
            _set(d, "ATOMIC", AMO_FUNCS[funct5])
            _src(d, 0, rs1, True)
            _src(d, 1, rs2, True)
            _dst(d, rd, True)
            d["operand_size"] = opsz
            d["result_mode"] = rmode_ld
            d["attributes"] = attrs
            return d

        return _illegal(inst_len)

    # ---- SYSTEM / CSR ----
    if opc == 0x73:
        if funct3 == 0:
            imm12 = (op >> 20) & 0xFFF
            f7 = (op >> 25) & 0x7F
            if imm12 == 0x000 and rs1 == 0 and rd == 0:
                d = _blank(inst_len, legal=True)
                _set(d, "SYSTEM", "ECALL")
                d["exc_class"] = EXC_CLASS["ECALL"]
                d["exc_vld"] = 1
                d["cf_kind"] = CF_KIND["TRAP"]
                d["serial_before"] = 1
                d["serial_after"] = 1
                return d
            if imm12 == 0x001 and rs1 == 0 and rd == 0:
                d = _blank(inst_len, legal=True)
                _set(d, "SYSTEM", "EBREAK")
                d["exc_class"] = EXC_CLASS["EBREAK"]
                d["exc_vld"] = 1
                d["cf_kind"] = CF_KIND["TRAP"]
                d["serial_before"] = 1
                d["serial_after"] = 1
                return d
            if imm12 == 0x102 and rs1 == 0 and rd == 0:
                d = _blank(inst_len, legal=True)
                _set(d, "SYSTEM", "SRET")
                d["cf_kind"] = CF_KIND["ERET"]
                d["privileged"] = 1
                d["serial_before"] = 1
                d["serial_after"] = 1
                return d
            if imm12 == 0x105 and rs1 == 0 and rd == 0:
                d = _blank(inst_len, legal=True)
                _set(d, "SYSTEM", "WFI")
                d["privileged"] = 1
                d["serial_before"] = 1
                d["serial_after"] = 1
                return d
            if imm12 == 0x302 and rs1 == 0 and rd == 0:
                d = _blank(inst_len, legal=True)
                _set(d, "SYSTEM", "MRET")
                d["cf_kind"] = CF_KIND["ERET"]
                d["privileged"] = 1
                d["serial_before"] = 1
                d["serial_after"] = 1
                return d
            if f7 == 0b0001001 and rd == 0:  # sfence.vma
                d = _blank(inst_len, legal=True)
                _set(d, "BARRIER", "SFENCE")
                # adjudication B3: src0=rs1/src1=rs2 as-decoded.
                # P2CX: ext_func[1:0] = inst_mode from rs1/rs2 zero-ness
                # (00 both zero, 01 rs1 zero only, 10 rs2 zero only, 11 both).
                _src(d, 0, rs1, True)
                _src(d, 1, rs2, True)
                if rs1 == 0 and rs2 == 0:
                    inst_mode = 0
                elif rs1 == 0:
                    inst_mode = 1
                elif rs2 == 0:
                    inst_mode = 2
                else:
                    inst_mode = 3
                d["ext_func"] = inst_mode
                d["privileged"] = 1
                d["serial_before"] = 1
                d["serial_after"] = 1
                return d
            return _illegal(inst_len)

        if funct3 in (1, 2, 3, 5, 6, 7):
            d = _blank(inst_len, legal=True)
            fn = {1: "CSR_RW", 2: "CSR_RS", 3: "CSR_RC",
                  5: "CSR_RW", 6: "CSR_RS", 7: "CSR_RC"}[funct3]
            _set(d, "SYSTEM", fn)
            _dst(d, rd, True)
            csr = (op >> 20) & 0xFFF
            if funct3 in (1, 2, 3):
                _src(d, 0, rs1, True)
                _imm(d, csr)
                d["attributes"] = 0
            else:
                # adjudication B1: imm[11:0]=csr, imm[16:12]=zimm zero-ext;
                # adjudication G.1: rs1 field is zimm, not a register read ->
                # src0_vld=0 (idx is still emitted as the rs1 field value;
                # zimm remains in imm[16:12]); attributes[9]=CSR_IMM.
                zimm = (op >> 15) & 0x1F
                _src(d, 0, rs1, False)
                _imm(d, csr | (zimm << 12))
                d["attributes"] = ATTR_CSR_IMM
            d["operand_size"] = OPERAND_SIZE["B64"]
            d["result_mode"] = RESULT_MODE["NONE"]
            # adjudication F.1: all CSR forms uniformly serialized/privileged
            # (C910 serializes CSR machine-state updates; Pass 2+ may optimize
            # read-only csrrs/csrrc with rs1=x0).
            d["privileged"] = 1
            d["serial_before"] = 1
            d["serial_after"] = 1
            return d
        return _illegal(inst_len)

    # ---- OP-FP / FMA ----
    if opc == 0x53 or opc in (0x43, 0x47, 0x4B, 0x4F):
        if _fp_legal(op, ctx):
            return _make_fp(inst_len, op)
        return _illegal(inst_len)

    # ---- FP/vector load/store opcodes ----
    if opc in (0x07, 0x27):
        if funct3 in (1, 2, 3):
            # scalar FP load/store (flh/flw/fld/fsh/fsw/fsd)
            if int(ctx.get("fs", 0)) == 0:
                return _illegal(inst_len)
            return _make_fp_mem(inst_len, op, is_store=(opc == 0x27))
        if funct3 in (0, 5, 6, 7):
            # vector load/store
            if bool(ctx.get("vill", False)):
                return _illegal(inst_len)
            return _make_vec(inst_len)
        return _illegal(inst_len)

    # ---- OP-V ----
    if opc == 0x57:
        cfg_fn = _vec_cfg_fn(op)
        if bool(ctx.get("vill", False)) and cfg_fn is None:
            return _illegal(inst_len)
        fn = cfg_fn if cfg_fn is not None else _vec_move_fn(op)
        return _make_vec(inst_len, fn)

    # ---- custom-0 T-Head ----
    if opc == 0x0B:
        if not bool(ctx.get("cskyee", False)):
            return _illegal(inst_len)
        return _decode_custom(op, ctx, inst_len)

    return _illegal(inst_len)


# ---------------------------------------------------------------------------
# 32-bit equivalent encoders used by RVC normalization
# ---------------------------------------------------------------------------
def _enc_i(imm, rs1, funct3, rd, opcode):
    return (((imm & 0xFFF) << 20) | ((rs1 & 0x1F) << 15) |
            ((funct3 & 7) << 12) | ((rd & 0x1F) << 7) | (opcode & 0x7F))


def _enc_s(imm, rs2, rs1, funct3, opcode):
    imm &= 0xFFF
    hi = (imm >> 5) & 0x7F
    lo = imm & 0x1F
    return ((hi << 25) | ((rs2 & 0x1F) << 20) | ((rs1 & 0x1F) << 15) |
            ((funct3 & 7) << 12) | (lo << 7) | (opcode & 0x7F))


def _enc_r(funct7, rs2, rs1, funct3, rd, opcode):
    return (((funct7 & 0x7F) << 25) | ((rs2 & 0x1F) << 20) |
            ((rs1 & 0x1F) << 15) | ((funct3 & 7) << 12) |
            ((rd & 0x1F) << 7) | (opcode & 0x7F))


def _enc_b(imm, rs2, rs1, funct3):
    imm &= 0x1FFF
    b12 = (imm >> 12) & 1
    b11 = (imm >> 11) & 1
    b10_5 = (imm >> 5) & 0x3F
    b4_1 = (imm >> 1) & 0xF
    return ((b12 << 31) | (b10_5 << 25) | ((rs2 & 0x1F) << 20) |
            ((rs1 & 0x1F) << 15) | ((funct3 & 7) << 12) |
            (b4_1 << 8) | (b11 << 7) | 0x63)


def _enc_j(imm, rd):
    imm &= 0x1FFFFF
    b20 = (imm >> 20) & 1
    b10_1 = (imm >> 1) & 0x3FF
    b11 = (imm >> 11) & 1
    b19_12 = (imm >> 12) & 0xFF
    return ((b20 << 31) | (b10_1 << 21) | (b11 << 20) |
            (b19_12 << 12) | ((rd & 0x1F) << 7) | 0x6F)


# ---------------------------------------------------------------------------
# RVC decoder: normalize to 32-bit equivalents, inst_len = 2
# ---------------------------------------------------------------------------
def _decode16(op, ctx, role=ROLE_NORMAL):
    op &= 0xFFFF
    q = op & 3
    funct3 = (op >> 13) & 7

    def illegal():
        return _illegal(2)

    def dec32(word):
        return _decode32(word & 0xFFFFFFFF, ctx, 2, role)

    def dec32_csp(word):
        # Compressed stack-pointer memory form: canonical attrs[11] COMP_SP
        # marker (pipe3/4 lsfifo=0). Legal results only.
        d = dec32(word)
        if d.get("exc_vld", 1) == 0:
            d["attributes"] = d.get("attributes", 0) | ATTR_COMP_SP
        return d

    # ---------------- Quadrant 0 ----------------
    if q == 0:
        if funct3 == 0:  # c.addi4spn
            imm = (((op >> 7) & 0xF) << 6) | (((op >> 11) & 3) << 4) | \
                  (((op >> 5) & 1) << 3) | (((op >> 6) & 1) << 2)
            if imm == 0:
                return illegal()
            rd = _creg((op >> 2) & 7)
            return dec32(_enc_i(imm, 2, 0, rd, 0x13))
        if funct3 == 1:  # c.fld
            imm = (((op >> 5) & 3) << 6) | (((op >> 10) & 7) << 3)
            rd = _creg((op >> 2) & 7)
            rs1 = _creg((op >> 7) & 7)
            return dec32(_enc_i(imm, rs1, 0b011, rd, 0x07))
        if funct3 == 2:  # c.lw
            imm = (((op >> 5) & 1) << 6) | (((op >> 10) & 7) << 3) | \
                  (((op >> 6) & 1) << 2)
            rd = _creg((op >> 2) & 7)
            rs1 = _creg((op >> 7) & 7)
            return dec32(_enc_i(imm, rs1, 0b010, rd, 0x03))
        if funct3 == 3:  # c.ld
            imm = (((op >> 5) & 3) << 6) | (((op >> 10) & 7) << 3)
            rd = _creg((op >> 2) & 7)
            rs1 = _creg((op >> 7) & 7)
            return dec32(_enc_i(imm, rs1, 0b011, rd, 0x03))
        if funct3 == 4:
            return illegal()
        if funct3 == 5:  # c.fsd
            imm = (((op >> 5) & 3) << 6) | (((op >> 10) & 7) << 3)
            rs2 = _creg((op >> 2) & 7)
            rs1 = _creg((op >> 7) & 7)
            return dec32(_enc_s(imm, rs2, rs1, 0b011, 0x27))
        if funct3 == 6:  # c.sw
            imm = (((op >> 5) & 1) << 6) | (((op >> 10) & 7) << 3) | \
                  (((op >> 6) & 1) << 2)
            rs2 = _creg((op >> 2) & 7)
            rs1 = _creg((op >> 7) & 7)
            return dec32(_enc_s(imm, rs2, rs1, 0b010, 0x23))
        # funct3 == 7: c.sd
        imm = (((op >> 5) & 3) << 6) | (((op >> 10) & 7) << 3)
        rs2 = _creg((op >> 2) & 7)
        rs1 = _creg((op >> 7) & 7)
        return dec32(_enc_s(imm, rs2, rs1, 0b011, 0x23))

    # ---------------- Quadrant 1 ----------------
    if q == 1:
        rd = (op >> 7) & 0x1F
        if funct3 == 0:  # c.addi / c.nop (hints legal)
            imm = _sext((((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F), 6)
            return dec32(_enc_i(imm & 0xFFF, rd, 0, rd, 0x13))
        if funct3 == 1:  # c.addiw on RV64 (rd=0 reserved)
            if rd == 0:
                return illegal()
            imm = _sext((((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F), 6)
            return dec32(_enc_i(imm & 0xFFF, rd, 0, rd, 0x1B))
        if funct3 == 2:  # c.li (rd=0 hint)
            imm = _sext((((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F), 6)
            d = dec32(_enc_i(imm & 0xFFF, 0, 0, rd, 0x13))
            # c.li canonical LI (distinct from addi rd,x0,imm)
            d["function_id"] = FN["LI"]
            return d
        if funct3 == 3:  # c.addi16sp (rd=2) / c.lui
            if rd == 2:
                imm10 = (((op >> 12) & 1) << 9) | (((op >> 3) & 3) << 7) | \
                        (((op >> 5) & 1) << 6) | (((op >> 2) & 1) << 5) | \
                        (((op >> 6) & 1) << 4)
                imm = _sext(imm10, 10)
                if imm == 0:
                    return illegal()
                return dec32(_enc_i(imm & 0xFFF, 2, 0, 2, 0x13))
            imm6 = (((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F)
            if imm6 == 0:
                return illegal()
            imm20 = _sext(imm6, 6) & 0xFFFFF
            word = ((imm20 << 12) | (rd << 7) | 0x37) & 0xFFFFFFFF
            return dec32(word)
        if funct3 == 4:
            b12 = (op >> 12) & 1
            op2 = (op >> 10) & 3  # bits 11:10
            rdp = _creg((op >> 7) & 7)
            if op2 == 0:  # c.srli
                shamt = (((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F)
                return dec32(_enc_i(shamt, rdp, 0b101, rdp, 0x13))
            if op2 == 1:  # c.srai
                shamt = (((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F)
                return dec32(_enc_i(0x400 | shamt, rdp, 0b101, rdp, 0x13))
            if op2 == 2:  # c.andi
                imm = _sext((((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F), 6)
                return dec32(_enc_i(imm & 0xFFF, rdp, 0b111, rdp, 0x13))
            # op2 == 3: register-register group
            rs2p = _creg((op >> 2) & 7)
            sub = (op >> 5) & 3  # bits 6:5
            if b12 == 0:
                # 100011_0001/0101/1001/1101: c.sub/xor/or/and
                if sub == 0:  # c.sub
                    return dec32(_enc_r(0b0100000, rs2p, rdp, 0b000, rdp, 0x33))
                if sub == 1:  # c.xor
                    return dec32(_enc_r(0, rs2p, rdp, 0b100, rdp, 0x33))
                if sub == 2:  # c.or
                    return dec32(_enc_r(0, rs2p, rdp, 0b110, rdp, 0x33))
                return dec32(_enc_r(0, rs2p, rdp, 0b111, rdp, 0x33))  # c.and
            else:
                if sub == 0:  # c.subw
                    return dec32(_enc_r(0b0100000, rs2p, rdp, 0b000, rdp, 0x3B))
                if sub == 1:  # c.addw
                    return dec32(_enc_r(0, rs2p, rdp, 0b000, rdp, 0x3B))
                return illegal()
        if funct3 == 5:  # c.j
            imm = (((op >> 12) & 1) << 11) | (((op >> 8) & 1) << 10) | \
                  (((op >> 9) & 3) << 8) | (((op >> 6) & 1) << 7) | \
                  (((op >> 7) & 1) << 6) | (((op >> 2) & 1) << 5) | \
                  (((op >> 11) & 1) << 4) | (((op >> 3) & 7) << 1)
            imm = _sext(imm, 12)
            return dec32(_enc_j(imm, 0))
        if funct3 in (6, 7):  # c.beqz / c.bnez
            rsp = _creg((op >> 7) & 7)
            imm = (((op >> 12) & 1) << 8) | (((op >> 5) & 3) << 6) | \
                  (((op >> 2) & 1) << 5) | (((op >> 10) & 3) << 3) | \
                  (((op >> 3) & 3) << 1)
            imm = _sext(imm, 9)
            return dec32(_enc_b(imm, 0, rsp, 0 if funct3 == 6 else 1))
        return illegal()

    # ---------------- Quadrant 2 ----------------
    if q == 2:
        if funct3 == 0:  # c.slli (rd=x0 or shamt=0 are HINTs)
            rd = (op >> 7) & 0x1F
            shamt = (((op >> 12) & 1) << 5) | ((op >> 2) & 0x1F)
            return dec32(_enc_i(shamt, rd, 0b001, rd, 0x13))
        if funct3 == 1:  # c.fldsp
            rd = (op >> 7) & 0x1F
            imm = (((op >> 2) & 7) << 6) | (((op >> 12) & 1) << 5) | \
                  (((op >> 5) & 3) << 3)
            return dec32_csp(_enc_i(imm, 2, 0b011, rd, 0x07))
        if funct3 == 2:  # c.lwsp (rd=0 reserved)
            rd = (op >> 7) & 0x1F
            if rd == 0:
                return illegal()
            imm = (((op >> 2) & 3) << 6) | (((op >> 12) & 1) << 5) | \
                  (((op >> 4) & 7) << 2)
            return dec32_csp(_enc_i(imm, 2, 0b010, rd, 0x03))
        if funct3 == 3:  # c.ldsp (rd=0 reserved)
            rd = (op >> 7) & 0x1F
            if rd == 0:
                return illegal()
            imm = (((op >> 2) & 7) << 6) | (((op >> 12) & 1) << 5) | \
                  (((op >> 5) & 3) << 3)
            return dec32_csp(_enc_i(imm, 2, 0b011, rd, 0x03))
        if funct3 == 4:
            rd = (op >> 7) & 0x1F
            rs2c = (op >> 2) & 0x1F
            b12 = (op >> 12) & 1
            if b12 == 0:
                if rs2c == 0:
                    # c.jr
                    if rd == 0:
                        return illegal()
                    return dec32(_enc_i(0, rd, 0, 0, 0x67))  # jalr x0,0(rd)
                # c.mv rd, rs2 -> canonical MOV (operands still x0 + rs2)
                d = dec32(_enc_r(0, rs2c, 0, 0, rd, 0x33))
                d["function_id"] = FN["MOV"]
                return d
            else:
                if rs2c == 0:
                    if rd == 0:  # c.ebreak
                        return dec32(0x00100073)
                    # c.jalr rs1=rd -> jalr x1,0(rd)
                    return dec32(_enc_i(0, rd, 0, 1, 0x67))
                # c.add rd, rd, rs2
                return dec32(_enc_r(0, rs2c, rd, 0, rd, 0x33))
        if funct3 == 5:  # c.fsdsp
            rs2v = (op >> 2) & 0x1F
            imm = (((op >> 7) & 7) << 6) | (((op >> 10) & 7) << 3)
            return dec32_csp(_enc_s(imm, rs2v, 2, 0b011, 0x27))
        if funct3 == 6:  # c.swsp
            rs2v = (op >> 2) & 0x1F
            imm = (((op >> 7) & 3) << 6) | (((op >> 9) & 0xF) << 2)
            return dec32_csp(_enc_s(imm, rs2v, 2, 0b010, 0x23))
        # funct3 == 7: c.sdsp
        rs2v = (op >> 2) & 0x1F
        imm = (((op >> 7) & 7) << 6) | (((op >> 10) & 7) << 3)
        return dec32_csp(_enc_s(imm, rs2v, 2, 0b011, 0x23))

    return illegal()


# ---------------------------------------------------------------------------
# Public decode API
# ---------------------------------------------------------------------------
def _pseudo_auipc(op, inst_len):
    # split_short type0 piece-0 (opcode[6:0]==7'b0011111).
    # adjudication B11 / §C: INT_ALU/ADD, pc_src=1, imm=4 for 4-byte piece or
    # 2 for compressed C.JALR link piece; dst = opcode rd field.
    d = _blank(inst_len, legal=True)
    _set(d, "INT_ALU", "ADD")
    _dst(d, (op >> 7) & 0x1F, True)
    d["operand_size"] = OPERAND_SIZE["B64"]
    d["result_mode"] = RESULT_MODE["NONE"]
    d["pc_src"] = 1
    _imm(d, 4 if inst_len == 4 else 2)
    return d


def _sync_pseudo(op, inst_len):
    # Legacy fence-expander trailer 32'h01b0000b (sync.is): recognized by
    # opcode even when cskyee=0 / role=0 (ADAPTER-PORTS §3.1/§3.2,
    # adjudication §C).  Same canonical fields as the sync.is custom decode.
    d = _blank(inst_len, legal=True)
    _set(d, "BARRIER", "DRAIN")
    d["ext_func"] = (op >> 15) & 0x7FF
    d["attributes"] = ATTR_CACHE_SHARE | ATTR_CACHE_FLUSH
    d["serial_before"] = 1
    d["serial_after"] = 1
    return d


def decode(opcode32, length4, ctx=None, role=0, overlay=None):
    """Decode one post-split RV64 slot.

    opcode32: 32-bit opcode word (or 16-bit compressed value in low bits)
    length4 : True -> 4-byte (32-bit) instruction, False -> 2-byte compressed
    ctx     : dict with optional keys fs (0-3), frm (0-7), vill, cskyee
    role    : slot_role encoding (ADAPTER-PORTS.md §3.2 / adjudication §C):
              0=NORMAL, 1=PSEUDO_AUIPC, 2=LINK_JMP, 3=AMO_LR, 4=AMO_SC,
              5=AMO_LOAD, 6=AMO_ALU, 7=AMO_STORE, 8=FENCE_PIECE
    overlay : optional dict of legacy-IR operand overlay fields
              (e.g. {"src2_idx": 32, "src2_vld": 1}); raw 6-bit indices are
              normalized per adjudication G.2 (idx==32 -> TEMP_INT, idx=0).
    """
    ctx = ctx or {}
    c = {
        "fs": int(ctx.get("fs", 0)) & 3,
        "frm": int(ctx.get("frm", 0)) & 7,
        "vill": bool(ctx.get("vill", False)),
        "cskyee": bool(ctx.get("cskyee", False)),
    }
    try:
        role = int(role) & 0xF
    except (TypeError, ValueError):
        role = ROLE_NORMAL
    inst_len = 4 if length4 else 2
    op = int(opcode32) & 0xFFFFFFFF

    # Legacy pseudo opcodes are recognized by opcode regardless of role and
    # (for split compressed pieces) regardless of slot length.
    if (op & 0x7F) == 0x1F:  # 7'b0011111 pseudo-AUIPC
        d = _pseudo_auipc(op, inst_len)
    elif op == 0x01b0000b:   # synthetic sync.is fence-expander trailer
        d = _sync_pseudo(op, inst_len)
    elif not length4:
        d = _decode16(op & 0xFFFF, c, role)
    elif (op & 3) != 3:
        d = _illegal(4)
    else:
        d = _decode32(op, c, 4, role)
    d = normalize_operand_fields(d)
    if overlay:
        d = _apply_operand_overlay(d, overlay)
    return d


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_ctx_token(tok, ctx):
    if "=" in tok:
        k, v = tok.split("=", 1)
        k = k.strip().lower()
        v = v.strip().lower()
        if k in ("fs", "frm", "vill", "cskyee", "len", "length", "role"):
            if k in ("vill", "cskyee"):
                ctx[k] = v in ("1", "true", "yes", "y", "on")
            else:
                ctx[k] = int(v, 0)
            return True
    if tok.lower() in ("c", "compressed", "len2", "len=2"):
        ctx["_force_compressed"] = True
        return True
    if tok.lower() in ("len4",):
        ctx["_force_compressed"] = False
        return True
    return False


def _parse_line(line, defaults):
    s = line.strip()
    if not s or s.startswith("#") or s.startswith("//"):
        return None
    if "#" in s:
        s = s.split("#", 1)[0].strip()
    toks = [t for t in s.replace(",", " ").split() if t]
    if not toks:
        return None
    raw = toks[0]
    compressed = False
    if raw.lower().startswith("c_"):
        compressed = True
        raw = raw[2:]
    elif raw.lower().startswith("c:"):
        compressed = True
        raw = raw[2:]
    try:
        val = int(raw, 16)
    except ValueError:
        raise ValueError("bad opcode token: %r" % toks[0])
    ctx = dict(defaults)
    for t in toks[1:]:
        _parse_ctx_token(t, ctx)
    if ctx.pop("_force_compressed", None) is True:
        compressed = True
    if "len" in ctx:
        compressed = (ctx["len"] == 2)
        del ctx["len"]
    if "length" in ctx:
        compressed = (ctx["length"] == 2)
        del ctx["length"]
    role = int(ctx.pop("role", 0)) & 0xF
    return val, (not compressed), ctx, role


def main(argv=None):
    ap = argparse.ArgumentParser(description="RV64 golden decode model")
    ap.add_argument("file", nargs="?", help="input hex file (default: stdin)")
    ap.add_argument("--selftest", action="store_true", help="run embedded directed self-tests")
    ap.add_argument("--fs", type=int, default=0)
    ap.add_argument("--frm", type=int, default=0)
    ap.add_argument("--vill", action="store_true")
    ap.add_argument("--cskyee", action="store_true")
    ap.add_argument("--role", type=int, default=0,
                    help="slot_role: 0=NORMAL,1=PSEUDO_AUIPC,2=LINK_JMP,3=AMO_LR,"
                         "4=AMO_SC,5=AMO_LOAD,6=AMO_ALU,7=AMO_STORE,8=FENCE_PIECE")
    args = ap.parse_args(argv)

    if args.selftest:
        return _selftest()

    defaults = {
        "fs": args.fs,
        "frm": args.frm,
        "vill": args.vill,
        "cskyee": args.cskyee,
        "role": args.role,
    }
    stream = open(args.file, "r") if args.file else sys.stdin
    try:
        for lineno, line in enumerate(stream, 1):
            parsed = _parse_line(line, defaults)
            if parsed is None:
                continue
            val, length4, ctx, role = parsed
            try:
                res = decode(val, length4, ctx, role)
            except Exception as e:  # keep CLI line-oriented on malformed input
                sys.stderr.write("line %d: %s\n" % (lineno, e))
                raise
            sys.stdout.write(json.dumps(res, separators=(",", ":")) + "\n")
    finally:
        if args.file:
            stream.close()
    return 0


# ---------------------------------------------------------------------------
# Embedded self-test (~50+ directed cases)
# ---------------------------------------------------------------------------
def _selftest():
    cases = 0

    def expect(opcode, length4, ctx, role=0, overlay=None, **exp):
        nonlocal cases
        got = decode(opcode, length4, ctx, role, overlay)
        keys = set(exp.keys())
        bad = [k for k in keys if got.get(k) != exp[k]]
        if bad:
            raise AssertionError(
                "case %d op=%08x len=%s ctx=%r role=%d overlay=%r mismatch: %s\n  got=%r" % (
                    cases + 1, opcode, "4" if length4 else "2", ctx, role, overlay,
                    ", ".join("%s exp=%r got=%r" % (k, exp[k], got.get(k)) for k in bad),
                    {k: got[k] for k in sorted(exp.keys())}))
        cases += 1

    ok_ctx = {"fs": 1, "frm": 0, "vill": False, "cskyee": True}
    no_ctx = {"fs": 0, "frm": 0, "vill": False, "cskyee": False}
    th = {"fs": 1, "frm": 0, "vill": False, "cskyee": True}

    # ---- base integer ALU ----
    expect(0x00a585b3, True, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_idx=11, src0_vld=1, src1_idx=10, src1_vld=1, dst_idx=11, dst_vld=1,
           imm=0, imm_kind=IMM_KIND["NONE"], inst_len=4,
           exc_class=EXC_CLASS["NONE"], exc_vld=0)
    # add x0, x1, x2 : dst x0 -> dst_vld 0
    expect(0x00208033, True, ok_ctx,
           function_id=FN["ADD"], dst_idx=0, dst_vld=0, src0_idx=1, src0_vld=1)
    # add x1, x0, x2 : x0 as source stays valid with idx 0
    expect(0x002000b3, True, ok_ctx,
           function_id=FN["ADD"], src0_idx=0, src0_vld=1, src1_idx=2, src1_vld=1)
    # nop addi x0,x0,0
    expect(0x00000013, True, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           dst_idx=0, dst_vld=0, src0_idx=0, src0_vld=1,
           imm=0, imm_kind=IMM_KIND["INLINE"])
    # addi x1,x2,-1
    expect(0xfff10093, True, ok_ctx,
           function_id=FN["ADD"], imm=0xffffffff, imm_kind=IMM_KIND["INLINE"],
           src0_idx=2, dst_idx=1, dst_vld=1)
    # lui x5, 0x12345
    expect(0x123452b7, True, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["LUI"],
           dst_idx=5, dst_vld=1, imm=0x12345000, imm_kind=IMM_KIND["INLINE"],
           src0_vld=0, pc_src=0)
    # auipc x5, 1
    expect(0x00001297, True, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           dst_idx=5, dst_vld=1, imm=0x1000, pc_src=1)
    # slti / sltiu / xori / ori / andi
    expect(0x00712093, True, ok_ctx, function_id=FN["SLT"], imm=7, dst_idx=1)
    expect(0x00713093, True, ok_ctx, function_id=FN["SLTU"], imm=7)
    expect(0x00714093, True, ok_ctx, function_id=FN["XOR"], imm=7)
    expect(0x00716093, True, ok_ctx, function_id=FN["OR"], imm=7)
    expect(0x00717093, True, ok_ctx, function_id=FN["AND"], imm=7)
    # slli x1,x2,63 (RV64 6-bit shamt, zero-extended)
    expect(0x03f11093, True, ok_ctx,
           op_class=OP_CLASS["INT_SHIFT"], function_id=FN["LSL"],
           imm=63, imm_kind=IMM_KIND["INLINE"], src0_idx=2, dst_idx=1)
    # srli x1,x2,5
    expect(0x00515093, True, ok_ctx, function_id=FN["LSR"], imm=5)
    # srai x1,x2,5
    expect(0x40515093, True, ok_ctx, function_id=FN["ASR"], imm=5)
    # addiw x1,x2,-1 -> W32, B32
    expect(0xfff1009b, True, ok_ctx,
           function_id=FN["ADD"], operand_size=OPERAND_SIZE["B32"],
           result_mode=RESULT_MODE["W32"], imm=0xffffffff)
    # slliw with illegal bit25=1 should be illegal
    expect(0x0201109b, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_class=EXC_CLASS["ILLEGAL"],
           exc_vld=1)
    # slliw x1,x2,3
    expect(0x0031109b, True, ok_ctx, function_id=FN["LSL"],
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["W32"],
           imm=3)
    # addw
    expect(0x002080bb, True, ok_ctx, function_id=FN["ADD"],
           result_mode=RESULT_MODE["W32"], operand_size=OPERAND_SIZE["B32"])
    # mul
    expect(0x022080b3, True, ok_ctx, op_class=OP_CLASS["INT_MUL"],
           function_id=FN["MUL"])
    # div/rem
    expect(0x0220c0b3, True, ok_ctx, op_class=OP_CLASS["INT_DIV"],
           function_id=FN["DIV"])
    expect(0x023160bb, True, ok_ctx, op_class=OP_CLASS["INT_DIV"],
           function_id=FN["REM"], result_mode=RESULT_MODE["W32"])

    # ---- jumps / branches ----
    # jal x1, +8
    expect(0x008000ef, True, ok_ctx,
           op_class=OP_CLASS["BRANCH"], function_id=FN["CALL"],
           cf_kind=CF_KIND["CALL"], dst_idx=1, dst_vld=1,
           imm=8, pc_src=1)
    # jal x0, +8
    expect(0x0080006f, True, ok_ctx,
           function_id=FN["JMP"], cf_kind=CF_KIND["JMP"],
           dst_vld=0, imm=8)
    # jalr x0,0(ra) = ret
    expect(0x00008067, True, ok_ctx,
           function_id=FN["RET"], cf_kind=CF_KIND["RET"],
           src0_idx=1, src0_vld=1, dst_vld=0, pc_src=1, imm=0)
    # jalr x0,0(t1) indirect jmp (rs1 not x1/x5)
    expect(0x00030067, True, ok_ctx,
           function_id=FN["JMPR"], cf_kind=CF_KIND["INDIRECT_BR"],
           src0_idx=6, pc_src=1)
    # jalr x1, 4(ra) callr
    expect(0x004080e7, True, ok_ctx,
           function_id=FN["CALLR"], cf_kind=CF_KIND["INDIRECT_CALL"],
           dst_idx=1, dst_vld=1, src0_idx=1, imm=4, pc_src=1)
    # beq x1,x2,-4
    expect(0xfe208ee3, True, ok_ctx,
           op_class=OP_CLASS["BRANCH"], function_id=FN["BRCC"],
           attributes=COND["EQ"], cf_kind=CF_KIND["COND_BR"],
           src0_idx=1, src1_idx=2, imm=0xfffffffc, pc_src=1)
    # bne x1,x2,0
    expect(0x00209063, True, ok_ctx, attributes=COND["NE"], imm=0)
    # blt / bge / bltu / bgeu
    expect(0x0020c063, True, ok_ctx, attributes=COND["LT"])
    expect(0x0020d063, True, ok_ctx, attributes=COND["GE"])
    expect(0x0020e063, True, ok_ctx, attributes=COND["LTU"])
    expect(0x0020f063, True, ok_ctx, attributes=COND["GEU"])
    # branch funct3=2 illegal
    expect(0x0020a063, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)

    # ---- loads / stores ----
    expect(0x00812083, True, ok_ctx,
           op_class=OP_CLASS["LOAD"], function_id=FN["LD"],
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["SEXT"],
           src0_idx=2, dst_idx=1, dst_vld=1,
           imm=8, imm_kind=IMM_KIND["INLINE"])
    expect(0x00814083, True, ok_ctx,
           operand_size=OPERAND_SIZE["B8"], result_mode=RESULT_MODE["ZEXT"],
           imm=8)
    expect(0x00813083, True, ok_ctx,
           operand_size=OPERAND_SIZE["B64"], result_mode=RESULT_MODE["NONE"])
    expect(0x00812423, True, ok_ctx,
           op_class=OP_CLASS["STORE_ADDR"], function_id=FN["ST"],
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["NONE"],
           src0_idx=2, src1_idx=8, src1_vld=1, dst_vld=0, imm=8)
    # lw x0, ... dst_vld=0
    expect(0x00012003, True, ok_ctx, dst_idx=0, dst_vld=0, function_id=FN["LD"])

    # ---- FENCE / SYSTEM / CSR ----
    expect(0x0ff0000f, True, ok_ctx,
           op_class=OP_CLASS["BARRIER"], function_id=FN["FENCE"],
           imm=0xff, imm_kind=IMM_KIND["INLINE"],
           serial_before=1, serial_after=1)
    expect(0x0000100f, True, ok_ctx,
           function_id=FN["FENCE_I"], imm=0, imm_kind=IMM_KIND["NONE"])
    expect(0x12000073, True, ok_ctx,
           function_id=FN["SFENCE"], src0_idx=0, src0_vld=1,
           src1_idx=0, src1_vld=1, ext_func=0, privileged=1)
    expect(0x12208073, True, ok_ctx,
           function_id=FN["SFENCE"], src0_idx=1, src0_vld=1,
           src1_idx=2, src1_vld=1, ext_func=3, privileged=1)
    expect(0x00000073, True, ok_ctx,
           op_class=OP_CLASS["SYSTEM"], function_id=FN["ECALL"],
           exc_class=EXC_CLASS["ECALL"], exc_vld=1,
           cf_kind=CF_KIND["TRAP"], privileged=0,
           serial_before=1, serial_after=1)
    expect(0x00100073, True, ok_ctx,
           function_id=FN["EBREAK"], exc_class=EXC_CLASS["EBREAK"], exc_vld=1,
           privileged=0, serial_before=1, serial_after=1)
    expect(0x30200073, True, ok_ctx,
           function_id=FN["MRET"], cf_kind=CF_KIND["ERET"], privileged=1,
           serial_before=1, serial_after=1)
    expect(0x10200073, True, ok_ctx,
           function_id=FN["SRET"], cf_kind=CF_KIND["ERET"], privileged=1,
           serial_before=1, serial_after=1)
    expect(0x10500073, True, ok_ctx,
           function_id=FN["WFI"], privileged=1,
           serial_before=1, serial_after=1)
    # csrrw x1, 0x300, x2
    expect(0x300110f3, True, ok_ctx,
           function_id=FN["CSR_RW"], src0_idx=2, src0_vld=1,
           dst_idx=1, dst_vld=1, imm=0x300, imm_kind=IMM_KIND["INLINE"],
           attributes=0)
    # csrsi x1, 0x300, 5 (immediate form; G.1: src0_vld=0, field idx kept)
    expect(0x3002e0f3, True, ok_ctx,
           function_id=FN["CSR_RS"], src0_idx=5, src0_vld=0, dst_idx=1,
           imm=(0x300 | (5 << 12)), attributes=ATTR_CSR_IMM)
    # csrrwi x1, 0x300, 5 (G.1: src0_vld=0, field idx kept)
    expect(0x3002d0f3, True, ok_ctx,
           function_id=FN["CSR_RW"], src0_idx=5, src0_vld=0, dst_idx=1,
           imm=0x300 | (5 << 12), attributes=ATTR_CSR_IMM)
    # csr funct3=100 illegal
    expect(0x30004073, True, ok_ctx, op_class=OP_CLASS["ILLEGAL"])
    # adjudication F.1: all six CSR forms uniformly privileged + serialized
    for w_csr, w_fn, w_attr in (
            (0x300110f3, FN["CSR_RW"], 0),
            (0x300120f3, FN["CSR_RS"], 0),
            (0x300130f3, FN["CSR_RC"], 0),
            (0x3002d0f3, FN["CSR_RW"], ATTR_CSR_IMM),
            (0x3002e0f3, FN["CSR_RS"], ATTR_CSR_IMM),
            (0x3002f0f3, FN["CSR_RC"], ATTR_CSR_IMM)):
        expect(w_csr, True, ok_ctx,
               op_class=OP_CLASS["SYSTEM"], function_id=w_fn,
               attributes=w_attr, privileged=1,
               serial_before=1, serial_after=1)

    # ---- A extension ----
    # lr.w x1, (x2), aq
    expect(0x140120af, True, ok_ctx,
           op_class=OP_CLASS["LOAD"], function_id=FN["LD_EXCL"],
           src0_idx=2, dst_idx=1, dst_vld=1,
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["SEXT"],
           attributes=ATTR_AQ, imm=0, imm_kind=IMM_KIND["NONE"])
    # lr.w with rs2!=0 illegal
    expect(0x141120af, True, ok_ctx, op_class=OP_CLASS["ILLEGAL"])
    # sc.d x1, x3, (x2), rl
    expect(0x1a3130af, True, ok_ctx,
           op_class=OP_CLASS["STORE_ADDR"], function_id=FN["ST_EXCL"],
           src0_idx=2, src2_idx=3, src2_vld=1, src1_vld=0,
           dst_idx=1, dst_vld=1,
           operand_size=OPERAND_SIZE["B64"], result_mode=RESULT_MODE["NONE"],
           attributes=ATTR_RL)
    # amoadd.w x1, x3, (x2), aq+rl
    expect(0x063120af, True, ok_ctx,
           op_class=OP_CLASS["ATOMIC"], function_id=FN["ADD"],
           src0_idx=2, src1_idx=3, dst_idx=1, dst_vld=1,
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["SEXT"],
           attributes=ATTR_AQ | ATTR_RL)
    # amoswap.d x1,x3,(x2) no aq/rl
    expect(0x083130af, True, ok_ctx,
           op_class=OP_CLASS["ATOMIC"], function_id=FN["SWAP"],
           attributes=0, operand_size=OPERAND_SIZE["B64"],
           result_mode=RESULT_MODE["NONE"])

    # ---- compressed RV64C ----
    # c.addi x1, 1 = 0x0085
    expect(0x0085, False, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_idx=1, src0_vld=1, dst_idx=1, dst_vld=1,
           imm=1, imm_kind=IMM_KIND["INLINE"], inst_len=2,
           exc_class=EXC_CLASS["NONE"], exc_vld=0)
    # c.nop 0x0001, high16 garbage must be ignored
    expect(0xdead0001, False, ok_ctx,
           function_id=FN["ADD"], dst_idx=0, dst_vld=0,
           src0_idx=0, src0_vld=1, imm=0, inst_len=2, exc_vld=0)
    # c.addiw x1,-1
    expect(0x30fd, False, ok_ctx,
           function_id=FN["ADD"], dst_idx=1, dst_vld=1,
           imm=0xffffffff, result_mode=RESULT_MODE["W32"],
           operand_size=OPERAND_SIZE["B32"], inst_len=2)
    # c.addiw x0,1 illegal (RV64 c.jal slot reserved via addiw rd=0)
    expect(0x2005, False, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_class=EXC_CLASS["ILLEGAL"],
           exc_vld=1, inst_len=2)
    # c.li x5,-1 -> canonical LI (distinct from addi x5,x0,-1)
    expect(0x52fd, False, ok_ctx,
           function_id=FN["LI"], src0_idx=0, src0_vld=1,
           dst_idx=5, dst_vld=1, imm=0xffffffff, inst_len=2)
    # addi x5,x0,-1 stays ADD
    expect(0xfff00293, True, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_idx=0, src0_vld=1, dst_idx=5, dst_vld=1, imm=0xffffffff)
    # c.mv x1,x2 -> canonical MOV (operands x0/rs2 preserved)
    expect(0x808a, False, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["MOV"],
           src0_idx=0, src0_vld=1, src1_idx=2, src1_vld=1,
           dst_idx=1, dst_vld=1, inst_len=2)
    # add x1,x0,x2 stays ADD
    expect(0x002000b3, True, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_idx=0, src0_vld=1, src1_idx=2, src1_vld=1,
           dst_idx=1, dst_vld=1)
    # c.lui x5, 1
    expect(0x6285, False, ok_ctx,
           function_id=FN["LUI"], imm=0x1000, dst_idx=5, dst_vld=1)
    # c.lui x0,1 is legal HINT
    expect(0x6005, False, ok_ctx,
           function_id=FN["LUI"], dst_idx=0, dst_vld=0, exc_vld=0)
    # c.addi16sp x2,-16
    expect(0x717d, False, ok_ctx,
           function_id=FN["ADD"], src0_idx=2, dst_idx=2, dst_vld=1,
           imm=0xfffffff0, inst_len=2)
    # c.addi4spn x8,x2,16
    expect(0x0800, False, ok_ctx,
           function_id=FN["ADD"], src0_idx=2, dst_idx=8, dst_vld=1,
           imm=16, inst_len=2)
    # c.addi4spn imm=0 illegal (0x0000)
    expect(0x0000, False, ok_ctx, op_class=OP_CLASS["ILLEGAL"], inst_len=2)
    # c.slli x1,63
    expect(0x10fe, False, ok_ctx,
           function_id=FN["LSL"], imm=63, dst_idx=1, dst_vld=1)
    # c.srli x8, 0 (HINT)
    expect(0x8001, False, ok_ctx,
           function_id=FN["LSR"], imm=0, dst_idx=8, dst_vld=1, exc_vld=0)
    # c.sub x8,x9
    expect(0x8c05, False, ok_ctx,
           function_id=FN["SUB"], src0_idx=8, src1_idx=9, dst_idx=8, dst_vld=1)
    # c.addw x8,x9
    expect(0x9c25, False, ok_ctx,
           function_id=FN["ADD"], src0_idx=8, src1_idx=9, dst_idx=8,
           result_mode=RESULT_MODE["W32"])
    # c.j +2
    expect(0xa009, False, ok_ctx,
           function_id=FN["JMP"], cf_kind=CF_KIND["JMP"], imm=2, pc_src=1)
    # c.beqz x8, +2 -> beq x8, x0, +2
    expect(0xc009, False, ok_ctx,
           function_id=FN["BRCC"], attributes=COND["EQ"],
           src0_idx=8, src0_vld=1, src1_idx=0, src1_vld=1, imm=2)
    # c.jr x1 -> ret
    expect(0x8082, False, ok_ctx,
           function_id=FN["RET"], cf_kind=CF_KIND["RET"],
           src0_idx=1, dst_vld=0, imm=0, pc_src=1, inst_len=2)
    # c.jalr x5 -> jalr x1, 0(x5)
    expect(0x9282, False, ok_ctx,
           function_id=FN["CALLR"], cf_kind=CF_KIND["INDIRECT_CALL"],
           src0_idx=5, dst_idx=1, dst_vld=1, pc_src=1, inst_len=2)
    # c.ebreak
    expect(0x9002, False, ok_ctx,
           op_class=OP_CLASS["SYSTEM"], function_id=FN["EBREAK"],
           exc_class=EXC_CLASS["EBREAK"], exc_vld=1)
    # c.add x1,x2 (distinct from c.ebreak)
    expect(0x908a, False, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_idx=1, src0_vld=1, src1_idx=2, src1_vld=1,
           dst_idx=1, dst_vld=1, inst_len=2)
    # c.jr x0 illegal
    expect(0x8002, False, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1, inst_len=2)
    # c.lwsp x1, 4(sp) = 0x4094? offset bits 3:2=1, bit12=0, bits6:4=0 -> imm4
    expect(0x4092, False, ok_ctx,
           op_class=OP_CLASS["LOAD"], function_id=FN["LD"],
           src0_idx=2, dst_idx=1, dst_vld=1, imm=4, inst_len=2)
    # c.ldsp x0 reserved
    expect(0x6002, False, ok_ctx, op_class=OP_CLASS["ILLEGAL"], inst_len=2)
    # c.swsp x1, 4(sp)
    # funct3=110 q=2, bits12:9 imm[5:2]>>2=1 -> bit9=1; bits8:7=0; bits6:2 rs2=1
    expect(0xc206, False, ok_ctx,
           op_class=OP_CLASS["STORE_ADDR"], function_id=FN["ST"],
           src0_idx=2, src1_idx=1, src1_vld=1, dst_vld=0, imm=4, inst_len=2)
    # c.fld with fs=0 illegal; with fs=1 FP
    # c.fld x8, 8(x9): funct3=001 q=0, rs1'=1 (bits9:7=1), rd'=0 (bits4:2=0),
    # imm=8 -> inst[6:5]=0? imm bits 6:5=00, bits12:10=001 (imm[5:3]=1) -> 0x2000|(1<<7)|(1<<13)
    c_fld = (0b001 << 13) | (1 << 10) | ((1) << 7) | (0b00 << 5) | (0 << 2) | 0
    expect(c_fld, False, {"fs": 0, "frm": 0, "vill": False, "cskyee": True},
           op_class=OP_CLASS["ILLEGAL"], exc_class=EXC_CLASS["ILLEGAL"], exc_vld=1)
    expect(c_fld, False, ok_ctx,
           op_class=OP_CLASS["LOAD"], function_id=FN["LD_FP"],
           ext_func=0, attributes=0, operand_size=OPERAND_SIZE["B64"],
           result_mode=RESULT_MODE["NONE"], imm=8, imm_kind=IMM_KIND["INLINE"],
           src0_idx=9, src0_vld=1, dst_vld=0, inst_len=2)

    # ---- T-Head custom integer/memidx ----
    # addsl x1, x2, x3, imm2=2: funct3=001, op31:25=00000 10 => bits26:25=10
    w_addsl = (0b0000010 << 25) | (0b001 << 12) | (3 << 20) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_addsl, True, no_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_addsl, True, th,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADDSL"],
           src0_idx=2, src1_idx=3, dst_idx=1, dst_vld=1,
           imm=2, imm_kind=IMM_KIND["INLINE"])
    # ext x1, x2, m=5, l=3 -> width-1=2; imm=(2<<6)|3=131
    w_ext = ((5 << 26) | (3 << 20) | (0b010 << 12) | (2 << 15) | (1 << 7) | 0x0B)
    expect(w_ext, True, th,
           op_class=OP_CLASS["BITFIELD"], function_id=FN["EXT"],
           src0_idx=2, dst_idx=1, imm=(2 << 6) | 3,
           imm_kind=IMM_KIND["INLINE"],
           result_mode=RESULT_MODE["SEXT"], operand_size=OPERAND_SIZE["B64"])
    w_extu = (w_ext & ~(0b111 << 12)) | (0b011 << 12)
    expect(w_extu, True, th,
           op_class=OP_CLASS["BITFIELD"], function_id=FN["EXTU"],
           imm=(2 << 6) | 3, result_mode=RESULT_MODE["ZEXT"])
    # ext with m=12, l=5 -> width-1=7; imm=(7<<6)|5=453
    w_ext2 = ((12 << 26) | (5 << 20) | (0b010 << 12) | (2 << 15) | (1 << 7) | 0x0B)
    expect(w_ext2, True, th, function_id=FN["EXT"], imm=(7 << 6) | 5)
    # tstnbz (rs2 must be 0)
    w_tstnbz = (0b1000000 << 25) | (0b001 << 12) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_tstnbz, True, th,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["TSTNBZ"],
           src0_idx=2, dst_idx=1)
    w_tstnbz_bad = w_tstnbz | (1 << 20)
    expect(w_tstnbz_bad, True, th, op_class=OP_CLASS["ILLEGAL"])
    # tst x1, x2, bit5 -> imm6 = 5 in bits25:20
    w_tst = (0b100010 << 26) | (5 << 20) | (0b001 << 12) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_tst, True, th,
           function_id=FN["TST"], imm=5, imm_kind=IMM_KIND["INLINE"],
           result_mode=RESULT_MODE["ZEXT"])
    # ff0 / ff1
    w_ff0 = (0b1000010 << 25) | (0b001 << 12) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_ff0, True, th, function_id=FN["FF0"], ext_func=0)
    w_ff1 = (0b1000011 << 25) | (0b001 << 12) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_ff1, True, th, function_id=FN["FF1"], ext_func=0)
    # revw
    w_revw = (0b1001000 << 25) | (0b001 << 12) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_revw, True, th, function_id=FN["REV"],
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["W32"])
    # mula: src0=rs1, src1=rs2, src2=rd, dst=rd
    w_mula = (0b0010000 << 25) | (0b001 << 12) | (3 << 20) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_mula, True, th,
           op_class=OP_CLASS["INT_MUL"], function_id=FN["MUL"],
           ext_func=EXTF_TH_MULA,
           src0_idx=2, src1_idx=3, src2_idx=1, src2_vld=1,
           dst_idx=1, dst_vld=1)
    # mulaw
    w_mulaw = (0b0010010 << 25) | (0b001 << 12) | (3 << 20) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_mulaw, True, th, ext_func=EXTF_TH_MULAW,
           function_id=FN["MULW"],
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["W32"])
    # mulah uses MULW / B32 / W32 per adjudication B7 + ADAPTER-PORTS §4
    w_mulah = (0b0010100 << 25) | (0b001 << 12) | (3 << 20) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_mulah, True, th, function_id=FN["MULW"], ext_func=EXTF_TH_MULAH,
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["W32"])
    # mveqz: src2=rd
    w_mveqz = (0b0100000 << 25) | (0b001 << 12) | (3 << 20) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_mveqz, True, th,
           function_id=FN["MVEQZ"], src0_idx=2, src1_idx=3,
           src2_idx=1, dst_idx=1)
    # srri imm6=10 (rs1=2, rd=1)
    w_srri = ((0b000100 << 26) | (10 << 20) | (0b001 << 12) | (2 << 15) | (1 << 7) | 0x0B)
    expect(w_srri, True, th,
           op_class=OP_CLASS["INT_SHIFT"], function_id=FN["ROTR"],
           ext_func=0, imm=10, operand_size=OPERAND_SIZE["B64"])
    # srriw imm5=10 (bit25 must be 0)
    w_srriw = (0b0001010 << 25) | (10 << 20) | (0b001 << 12) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_srriw, True, th,
           function_id=FN["ROTR"], ext_func=0, imm=10,
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["W32"])
    # srriw bit25=1 -> illegal (B13, ID-table legality)
    w_srriw_b25 = w_srriw | (1 << 25)
    expect(w_srriw_b25, True, th,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    # srri bit25 is part of imm6 (allowed); imm becomes 10+32=42
    w_srri_b25 = w_srri | (1 << 25)
    expect(w_srri_b25, True, th, function_id=FN["ROTR"], imm=42)
    # lrb x1, (x2), x3, shift=2: selector 00000, funct3=100
    w_lrb = (0b00000 << 27) | (2 << 25) | (3 << 20) | (2 << 15) | (0b100 << 12) | (1 << 7) | 0x0B
    expect(w_lrb, True, th,
           op_class=OP_CLASS["LOAD"], function_id=FN["LD"],
           src0_idx=2, src1_idx=3, dst_idx=1, dst_vld=1,
           operand_size=OPERAND_SIZE["B8"], result_mode=RESULT_MODE["SEXT"],
           imm=0, imm_kind=IMM_KIND["INLINE"], ext_func=2,
           attributes=ATTR_INDEXED)
    # lurbu selector 10010 => unsigned byte + ur
    w_lurbu = (0b10010 << 27) | (0 << 25) | (3 << 20) | (2 << 15) | (0b100 << 12) | (1 << 7) | 0x0B
    expect(w_lurbu, True, th,
           function_id=FN["LD"], operand_size=OPERAND_SIZE["B8"],
           result_mode=RESULT_MODE["ZEXT"], imm=0, ext_func=0,
           attributes=ATTR_OFF_ZEXT | ATTR_INDEXED)
    # srb data register in bits11:7 -> src2
    w_srb = (0b00000 << 27) | (1 << 25) | (3 << 20) | (2 << 15) | (0b101 << 12) | (4 << 7) | 0x0B
    expect(w_srb, True, th,
           op_class=OP_CLASS["STORE_ADDR"], function_id=FN["ST"],
           src0_idx=2, src1_idx=3, src2_idx=4, src2_vld=1,
           dst_vld=0, operand_size=OPERAND_SIZE["B8"], imm=0, ext_func=1,
           attributes=ATTR_INDEXED)

    # ---- csky cache / sync ----
    # dcache.iall = 0x0020000b
    expect(0x0020000b, True, no_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    w_dc_iall = 0x0020000b
    expect(w_dc_iall, True, th,
           op_class=OP_CLASS["BARRIER"], function_id=FN["CACHEOP"],
           ext_func=(w_dc_iall >> 15) & 0x7FF, src0_vld=0)
    # dcache.isw x1 = 0x0220000b? bits25:20=0x22, rs1=1
    w_dc_isw = (0x22 << 20) | (1 << 15) | 0x0B
    expect(w_dc_isw, True, th,
           function_id=FN["CACHEOP"], ext_func=(w_dc_isw >> 15) & 0x7FF,
           src0_idx=1, src0_vld=1)
    # sync.is 0x01b0000b (also recognized as pseudo sync with cskyee=0)
    expect(0x01b0000b, True, th,
           op_class=OP_CLASS["BARRIER"], function_id=FN["DRAIN"],
           ext_func=(0x01b0000b >> 15) & 0x7FF,
           attributes=ATTR_CACHE_SHARE | ATTR_CACHE_FLUSH,
           serial_before=1, serial_after=1)
    expect(0x01b0000b, True, no_ctx,
           op_class=OP_CLASS["BARRIER"], function_id=FN["DRAIN"],
           ext_func=(0x01b0000b >> 15) & 0x7FF,
           attributes=ATTR_CACHE_SHARE | ATTR_CACHE_FLUSH,
           serial_before=1, serial_after=1)
    expect(0x01b0000b, True, no_ctx, role=ROLE_FENCE_PIECE,
           function_id=FN["DRAIN"])
    # unmatched cache subop illegal
    expect((0x3F << 20) | 0x0B, True, th,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)

    # ---- FP / vector gating ----
    # fadd.s x1,x2,x3 rm=0 (0x002100f3? funct7=0, funct3=0, rd=1,rs1=2,rs2=3,opc=53)
    fadd_s = (0 << 25) | (3 << 20) | (2 << 15) | (0 << 12) | (1 << 7) | 0x53
    expect(fadd_s, True, {"fs": 0, "frm": 0, "vill": False, "cskyee": True},
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(fadd_s, True, ok_ctx,
           op_class=OP_CLASS["FP"], function_id=0, ext_func=0,
           attributes=ATTR_UNSUPPORTED, exc_vld=0, exc_class=EXC_CLASS["NONE"])
    # fadd.s rm=5 illegal
    fadd_s_rm5 = (fadd_s & ~(7 << 12)) | (5 << 12)
    expect(fadd_s_rm5, True, ok_ctx, op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    # fadd.s rm=7 with reserved frm=5 illegal; frm=0 legal
    fadd_s_dyn = (fadd_s & ~(7 << 12)) | (7 << 12)
    expect(fadd_s_dyn, True, {"fs": 1, "frm": 5, "vill": False, "cskyee": True},
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(fadd_s_dyn, True, {"fs": 1, "frm": 0, "vill": False, "cskyee": True},
           op_class=OP_CLASS["FP"])
    # invalid OP-FP encoding (funct5=11111) illegal even with fs=1
    bad_fp = (0b11111 << 27) | 0x53
    expect(bad_fp, True, ok_ctx, op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    # FP load fld with fs=0 illegal, fs=1 canonical LD_FP
    fld = (8 << 20) | (2 << 15) | (0b011 << 12) | (1 << 7) | 0x07
    expect(fld, True, {"fs": 0, "frm": 0, "vill": False, "cskyee": True},
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(fld, True, ok_ctx, op_class=OP_CLASS["LOAD"],
           function_id=FN["LD_FP"], attributes=0,
           operand_size=OPERAND_SIZE["B64"], result_mode=RESULT_MODE["NONE"],
           imm=8, imm_kind=IMM_KIND["INLINE"], ext_func=0,
           src0_idx=2, src0_vld=1, dst_vld=0)
    # vector vadd.vv opcode 0x57 with vill=0 -> VECTOR; vill=1 -> illegal
    vadd = (0b000000 << 25) | (3 << 20) | (2 << 15) | (0 << 12) | (1 << 7) | 0x57
    expect(vadd, True, {"fs": 0, "frm": 0, "vill": False, "cskyee": False},
           op_class=OP_CLASS["VECTOR"], function_id=0, ext_func=0,
           attributes=ATTR_UNSUPPORTED, exc_vld=0)
    expect(vadd, True, {"fs": 0, "frm": 0, "vill": True, "cskyee": False},
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    # vsetvli is legal even when vill=1; canonical VECTOR fn=VSETVLI
    vsetvli = (1 << 20) | (0b111 << 12) | (1 << 7) | 0x57  # bit31=0, funct3=111
    expect(vsetvli, True, {"fs": 0, "frm": 0, "vill": True, "cskyee": False},
           op_class=OP_CLASS["VECTOR"], function_id=FN["VSETVLI"],
           attributes=ATTR_UNSUPPORTED, exc_vld=0)
    # vsetivli / vsetvl distinct VECTOR function_ids (legal under vill=1)
    vsetivli = 0xc0007057
    expect(vsetivli, True, {"fs": 0, "frm": 0, "vill": True, "cskyee": False},
           op_class=OP_CLASS["VECTOR"], function_id=FN["VSETIVLI"],
           attributes=ATTR_UNSUPPORTED, exc_vld=0)
    vsetvl = 0x80007057
    expect(vsetvl, True, {"fs": 0, "frm": 0, "vill": True, "cskyee": False},
           op_class=OP_CLASS["VECTOR"], function_id=FN["VSETVL"],
           attributes=ATTR_UNSUPPORTED, exc_vld=0)
    # vmv.v.x vs vmv.s.x distinct VECTOR moves (legal with vill=0)
    vmv_vx = (0b0101111 << 25) | (1 << 15) | (0b100 << 12) | (1 << 7) | 0x57
    expect(vmv_vx, True, {"fs": 0, "frm": 0, "vill": False, "cskyee": False},
           op_class=OP_CLASS["VECTOR"], function_id=FN["VMV_V_X"],
           attributes=ATTR_UNSUPPORTED, exc_vld=0)
    vmv_sx = (0b0011011 << 25) | (2 << 20) | (0b110 << 12) | (1 << 7) | 0x57
    expect(vmv_sx, True, {"fs": 0, "frm": 0, "vill": False, "cskyee": False},
           op_class=OP_CLASS["VECTOR"], function_id=FN["VMV_S_X"],
           attributes=ATTR_UNSUPPORTED, exc_vld=0)
    # fmv.h.x / fmv.w.x / fmv.d.x carry distinct FP widths in operand_size
    fmv_h = (0b1111010 << 25) | (2 << 15) | (0 << 12) | (5 << 7) | 0x53
    fmv_w = (0b1111000 << 25) | (2 << 15) | (0 << 12) | (5 << 7) | 0x53
    fmv_d = (0b1111001 << 25) | (2 << 15) | (0 << 12) | (5 << 7) | 0x53
    expect(fmv_h, True, ok_ctx,
           op_class=OP_CLASS["FP"], function_id=0, ext_func=0,
           attributes=ATTR_UNSUPPORTED, exc_vld=0,
           operand_size=OPERAND_SIZE["B16"])
    expect(fmv_w, True, ok_ctx,
           op_class=OP_CLASS["FP"], function_id=0, ext_func=0,
           attributes=ATTR_UNSUPPORTED, exc_vld=0,
           operand_size=OPERAND_SIZE["B32"])
    expect(fmv_d, True, ok_ctx,
           op_class=OP_CLASS["FP"], function_id=0, ext_func=0,
           attributes=ATTR_UNSUPPORTED, exc_vld=0,
           operand_size=OPERAND_SIZE["B64"])
    # vector load (opcode 0x07 funct3=000) vill gating
    vld = (1 << 7) | 0x07
    expect(vld, True, {"fs": 0, "frm": 0, "vill": False, "cskyee": False},
           op_class=OP_CLASS["VECTOR"], attributes=ATTR_UNSUPPORTED)
    expect(vld, True, {"fs": 0, "frm": 0, "vill": True, "cskyee": False},
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)

    # ---- pseudo-auipc & misc illegal ----
    # pseudo-auipc opcode 7'b0011111: imm=4 regardless of imm bits (B11)
    expect((1 << 7) | 0x1F, True, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           pc_src=1, dst_idx=1, dst_vld=1, imm=4,
           imm_kind=IMM_KIND["INLINE"], inst_len=4)
    expect(0xffc0009f, True, ok_ctx,
           function_id=FN["ADD"], pc_src=1, imm=4, dst_idx=1)
    expect(0xffc0009f, True, ok_ctx, role=ROLE_PSEUDO_AUIPC,
           function_id=FN["ADD"], pc_src=1, imm=4, dst_idx=1)
    # compressed C.JALR link piece: slot_length=0, opcode low7=0x1F, imm=2
    expect(0x0000009f, False, ok_ctx,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           pc_src=1, dst_idx=1, dst_vld=1, imm=2,
           imm_kind=IMM_KIND["INLINE"], inst_len=2)
    expect(0xdead009f, False, ok_ctx,
           function_id=FN["ADD"], pc_src=1, imm=2, dst_idx=1, inst_len=2)
    # 0x00000000 illegal
    expect(0x00000000, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_class=EXC_CLASS["ILLEGAL"],
           exc_vld=1, inst_len=4)
    # compressed with low2=11 under length=2 -> illegal
    expect(0x0003, False, ok_ctx, op_class=OP_CLASS["ILLEGAL"], inst_len=2)
    # 32-bit with low2!=3 under length=4 -> illegal
    expect(0x0001, True, ok_ctx, op_class=OP_CLASS["ILLEGAL"], inst_len=4)
    # hfence.vvma (not in coverage/ctx) -> illegal
    expect(0x22000073, True, ok_ctx, op_class=OP_CLASS["ILLEGAL"])

    # ---- adjudication repair coverage ----
    # FENCE imm packing: fm=8,pred=1,succ=2 -> imm=(8<<8)|(1<<4)|2
    w_fence = (8 << 28) | (1 << 24) | (2 << 20) | 0x0F
    expect(w_fence, True, ok_ctx,
           op_class=OP_CLASS["BARRIER"], function_id=FN["FENCE"],
           imm=(8 << 8) | (1 << 4) | 2, imm_kind=IMM_KIND["INLINE"],
           ext_func=0, serial_before=1, serial_after=1)
    expect(0x0ff0000f, True, ok_ctx, role=ROLE_FENCE_PIECE,
           op_class=OP_CLASS["BARRIER"], function_id=FN["FENCE"], imm=0xff)

    # LINK_JMP role suppresses dst_vld but decodes jump normally
    expect(0x008000ef, True, ok_ctx, role=ROLE_LINK_JMP,
           op_class=OP_CLASS["BRANCH"], function_id=FN["CALL"],
           cf_kind=CF_KIND["CALL"], dst_idx=1, dst_vld=0,
           imm=8, pc_src=1)
    expect(0x004080e7, True, ok_ctx, role=ROLE_LINK_JMP,
           function_id=FN["CALLR"], cf_kind=CF_KIND["INDIRECT_CALL"],
           src0_idx=1, dst_idx=1, dst_vld=0, imm=4, pc_src=1)
    expect(0x9282, False, ok_ctx, role=ROLE_LINK_JMP,
           function_id=FN["CALLR"], cf_kind=CF_KIND["INDIRECT_CALL"],
           src0_idx=5, dst_idx=1, dst_vld=0, pc_src=1, inst_len=2)

    # role-specific AMO pieces (§C / B9)
    expect(0x140120af, True, ok_ctx, role=ROLE_AMO_LR,
           op_class=OP_CLASS["LOAD"], function_id=FN["LD_EXCL"],
           src0_idx=2, dst_idx=1, dst_vld=1,
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["SEXT"],
           attributes=ATTR_AQ)
    expect(0x063120af, True, ok_ctx, role=ROLE_AMO_LR,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(0x1a3130af, True, ok_ctx, role=ROLE_AMO_SC,
           op_class=OP_CLASS["STORE_ADDR"], function_id=FN["ST_EXCL"],
           src0_idx=2, src2_idx=3, src2_vld=1, src1_vld=0,
           dst_idx=1, dst_vld=1, result_mode=RESULT_MODE["NONE"],
           operand_size=OPERAND_SIZE["B64"], attributes=ATTR_RL)
    expect(0x063120af, True, ok_ctx, role=ROLE_AMO_SC,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(0x063120af, True, ok_ctx, role=ROLE_AMO_LOAD,
           op_class=OP_CLASS["LOAD"], function_id=FN["LD_AMO"],
           src0_idx=2, src1_idx=3, src1_vld=1, dst_idx=1, dst_vld=1,
           result_mode=RESULT_MODE["SEXT"], operand_size=OPERAND_SIZE["B32"],
           attributes=ATTR_AQ | ATTR_RL)
    expect(0x140120af, True, ok_ctx, role=ROLE_AMO_LOAD,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(0x1a3130af, True, ok_ctx, role=ROLE_AMO_LOAD,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(0x063120af, True, ok_ctx, role=ROLE_AMO_STORE,
           op_class=OP_CLASS["STORE_ADDR"], function_id=FN["ST_AMO"],
           src0_idx=2, src2_idx=3, src2_vld=1, src1_vld=0,
           dst_vld=0, result_mode=RESULT_MODE["NONE"],
           operand_size=OPERAND_SIZE["B32"], attributes=ATTR_AQ | ATTR_RL)
    expect(0x1a3130af, True, ok_ctx, role=ROLE_AMO_STORE,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    # AMO_ALU decodes synthetic ALU opcode as-is (e.g. amo_swap -> addi x0,x0,0)
    expect(0x00000013, True, ok_ctx, role=ROLE_AMO_ALU,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_idx=0, src0_vld=1, dst_idx=0, dst_vld=0,
           imm=0, imm_kind=IMM_KIND["INLINE"])

    # T-Head pseudo min/max family (adjudication B14): raw illegal, only
    # AMO_ALU role legal.
    def _minmax_word(f7, funct3):
        return ((f7 << 25) | (3 << 20) | (2 << 15) |
                (funct3 << 12) | (1 << 7) | 0x33)
    w_min = _minmax_word(0b0100000, 2)
    w_minu = _minmax_word(0b0100000, 3)
    w_max = _minmax_word(0b0110000, 2)
    w_maxu = _minmax_word(0b0110000, 3)
    expect(w_min, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_minu, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_max, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_maxu, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_min, True, ok_ctx, role=ROLE_PSEUDO_AUIPC,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_min, True, ok_ctx, role=ROLE_AMO_ALU,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["MIN"],
           src0_idx=2, src1_idx=3, dst_idx=1, dst_vld=1,
           operand_size=OPERAND_SIZE["B64"], result_mode=RESULT_MODE["NONE"])
    expect(w_minu, True, ok_ctx, role=ROLE_AMO_ALU,
           function_id=FN["MINU"])
    expect(w_max, True, ok_ctx, role=ROLE_AMO_ALU,
           function_id=FN["MAX"])
    expect(w_maxu, True, ok_ctx, role=ROLE_AMO_ALU,
           function_id=FN["MAXU"])
    # word forms (OP-32)
    w_minw = (w_min & ~0x7F) | 0x3B
    w_maxw = (w_max & ~0x7F) | 0x3B
    expect(w_minw, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_maxw, True, ok_ctx,
           op_class=OP_CLASS["ILLEGAL"], exc_vld=1)
    expect(w_minw, True, ok_ctx, role=ROLE_AMO_ALU,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["MIN"],
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["W32"])
    expect(w_maxw, True, ok_ctx, role=ROLE_AMO_ALU,
           op_class=OP_CLASS["INT_ALU"], function_id=FN["MAX"],
           operand_size=OPERAND_SIZE["B32"], result_mode=RESULT_MODE["W32"])

    # MVNEZ operand order (adjudication B5 confirmed)
    w_mvnez = (0b0100001 << 25) | (0b001 << 12) | (3 << 20) | (2 << 15) | (1 << 7) | 0x0B
    expect(w_mvnez, True, th,
           function_id=FN["MVNEZ"], src0_idx=2, src1_idx=3,
           src2_idx=1, src2_vld=1, dst_idx=1, dst_vld=1)

    # Adjudicated attribute bit positions (sanity explicit values)
    expect(fadd_s, True, ok_ctx, attributes=(1 << 7))
    expect(w_dc_isw, True, th, attributes=0)
    # cache_mmu moved to attributes[8] (adjudication A/B8)
    w_dc_iva = (0x26 << 20) | (1 << 15) | 0x0B
    expect(w_dc_iva, True, th,
           op_class=OP_CLASS["BARRIER"], function_id=FN["CACHEOP"],
           src0_idx=1, src0_vld=1, attributes=(1 << 8),
           ext_func=(w_dc_iva >> 15) & 0x7FF)

    # ---- G.1: CSR immediate forms src0_vld=0, reg forms unchanged ----
    # all three immediate CSR ops (src0_vld=0; rs1 field idx still emitted)
    for w_csr, w_fn in (
            (0x3002d0f3, FN["CSR_RW"]),   # csrrwi zimm=5
            (0x3002e0f3, FN["CSR_RS"]),   # csrrsi zimm=5
            (0x3002f0f3, FN["CSR_RC"])):  # csrrci zimm=5
        expect(w_csr, True, ok_ctx,
               op_class=OP_CLASS["SYSTEM"], function_id=w_fn,
               src0_vld=0, src0_idx=5, dst_idx=1, dst_vld=1,
               imm=(0x300 | (5 << 12)), attributes=ATTR_CSR_IMM,
               privileged=1, serial_before=1, serial_after=1)
    # register CSR form unchanged: src0_vld=1, idx=rs1
    expect(0x300110f3, True, ok_ctx,
           function_id=FN["CSR_RW"], src0_idx=2, src0_vld=1,
           dst_idx=1, dst_vld=1, imm=0x300, attributes=0,
           privileged=1, serial_before=1, serial_after=1)

    # ---- G.2: TEMP_INT normalization (idx==32 -> TEMP_INT, idx=0) ----
    # AMO_STORE piece (role 7): legacy split store data sits in temp32 and is
    # overlaid onto src2 (G.3); raw idx=32 must normalize to TEMP_INT/idx=0.
    expect(0x063120af, True, ok_ctx, role=ROLE_AMO_STORE,
           overlay={"src2_idx": 32},
           op_class=OP_CLASS["STORE_ADDR"], function_id=FN["ST_AMO"],
           src0_idx=2, src0_vld=1,
           src2_class=REG_CLASS["TEMP_INT"], src2_idx=0, src2_vld=1,
           src1_vld=0, dst_vld=0, operand_size=OPERAND_SIZE["B32"])
    # AMO_ALU synthetic opcode (role 6, addi x0,x0,0) with zeroed register
    # fields overlaid to temp32 for src0/dst -> TEMP_INT/idx=0, vld preserved
    expect(0x00000013, True, ok_ctx, role=ROLE_AMO_ALU,
           overlay={"src0_idx": 32, "src0_vld": 1, "dst_idx": 32, "dst_vld": 1},
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_class=REG_CLASS["TEMP_INT"], src0_idx=0, src0_vld=1,
           dst_class=REG_CLASS["TEMP_INT"], dst_idx=0, dst_vld=1,
           imm=0, imm_kind=IMM_KIND["INLINE"])
    # Synthetic split addi (split_short type2/3 rewritten index-update piece):
    # addi x10,x10,16 with legacy temp32 operands overlaid on src0/dst.
    w_split_addi = _enc_i(16, 10, 0, 10, 0x13)
    expect(w_split_addi, True, ok_ctx,
           overlay={"src0_idx": 32, "dst_idx": 32},
           op_class=OP_CLASS["INT_ALU"], function_id=FN["ADD"],
           src0_class=REG_CLASS["TEMP_INT"], src0_idx=0, src0_vld=1,
           dst_class=REG_CLASS["TEMP_INT"], dst_idx=0, dst_vld=1,
           imm=16, imm_kind=IMM_KIND["INLINE"])
    # idx 33..63 remain reserved (not remapped to TEMP_INT)
    expect(w_split_addi, True, ok_ctx, overlay={"src0_idx": 33},
           src0_class=REG_CLASS["INT"], src0_idx=33, src0_vld=1)
    # pred operands follow the same uniform G.2 rule (helper check)
    d_pred = decode(w_split_addi, True, ok_ctx)
    d_pred["pred_src_class"] = REG_CLASS["INT"]
    d_pred["pred_src_idx"] = 32
    d_pred["pred_dst_class"] = REG_CLASS["INT"]
    d_pred["pred_dst_idx"] = 32
    normalize_operand_fields(d_pred)
    if not (d_pred["pred_src_class"] == REG_CLASS["TEMP_INT"] and
            d_pred["pred_src_idx"] == 0 and
            d_pred["pred_dst_class"] == REG_CLASS["TEMP_INT"] and
            d_pred["pred_dst_idx"] == 0):
        raise AssertionError("pred TEMP_INT normalization failed: %r" % d_pred)
    cases += 1

    # ---- Pass 2b canonical-extension distinctness evidence ----
    d_cmv = decode(0x808a, False, ok_ctx)
    d_add = decode(0x002000b3, True, ok_ctx)
    d_cli = decode(0x52fd, False, ok_ctx)
    d_addi = decode(0xfff00293, True, ok_ctx)
    d_fmv_h = decode(fmv_h, True, ok_ctx)
    d_fmv_w = decode(fmv_w, True, ok_ctx)
    d_fmv_d = decode(fmv_d, True, ok_ctx)
    d_vsetvli = decode(vsetvli, True, ok_ctx)
    d_vsetivli = decode(vsetivli, True, ok_ctx)
    d_vsetvl = decode(vsetvl, True, ok_ctx)
    d_vmv_vx = decode(vmv_vx, True, {"vill": False})
    d_vmv_sx = decode(vmv_sx, True, {"vill": False})
    d_cebreak = decode(0x9002, False, ok_ctx)
    d_cadd = decode(0x908a, False, ok_ctx)
    d_auipc = decode(0x00001297, True, ok_ctx)
    d_pseudoa = decode(0xffc0009f, True, ok_ctx)
    distinct_pairs = (
        ("c.mv vs add", d_cmv, d_add, "function_id"),
        ("c.li vs addi", d_cli, d_addi, "function_id"),
        ("fmv.h.x vs fmv.w.x", d_fmv_h, d_fmv_w, "operand_size"),
        ("fmv.w.x vs fmv.d.x", d_fmv_w, d_fmv_d, "operand_size"),
        ("fmv.h.x vs fmv.d.x", d_fmv_h, d_fmv_d, "operand_size"),
        ("vsetvli vs vsetivli", d_vsetvli, d_vsetivli, "function_id"),
        ("vsetvli vs vsetvl", d_vsetvli, d_vsetvl, "function_id"),
        ("vsetivli vs vsetvl", d_vsetivli, d_vsetvl, "function_id"),
        ("vmv.v.x vs vmv.s.x", d_vmv_vx, d_vmv_sx, "function_id"),
        ("vsetvli vs vmv.v.x", d_vsetvli, d_vmv_vx, "function_id"),
        ("c.ebreak vs c.add", d_cebreak, d_cadd, "op_class"),
        ("auipc vs pseudo-auipc", d_auipc, d_pseudoa, "imm"),
    )
    for label, da, db, field in distinct_pairs:
        if da[field] == db[field]:
            raise AssertionError(
                "canonical distinction failed for %s on field %s: %r == %r" %
                (label, field, da[field], db[field]))
        cases += 1
    # AUIPC vs pseudo-AUIPC derivability: AUIPC imm[11:0]==0, pseudo imm=2/4
    if (d_auipc["imm"] & 0xFFF) != 0 or d_pseudoa["imm"] not in (2, 4):
        raise AssertionError("AUIPC/pseudo-AUIPC imm derivation broken")
    cases += 1
    if d_cmv["src0_idx"] != 0 or d_cmv["src1_idx"] != 2:
        raise AssertionError("c.mv operand normalization changed")
    cases += 1

    print("golden_rv64 selftest: %d cases PASS" % cases)
    return 0


if __name__ == "__main__":
    sys.exit(main())
