#!/usr/bin/env python3
"""Golden NWISA -> micro-ISA logical-uop mapping model (D1 deliverable).

Implements the frozen mapping specification of NWISA-DECODER-CONTRACT §7 with
the NWISA v0.3 profile constants of §6 (attributes[15:0], fault_slot[3:0],
IMM_W=64, RESULT_MODE.MERGE64=8 / MERGE_W32=9, REG_CLASS.SCRATCH_INT=9,
new FN values, COND 6..9), including the round-2 adjudications:

  * SCRATCH_INT materialization for double immediate sources (§7.1.2)
  * AMO fixed 4-piece expansion load-old -> ALU-new -> store-new -> MOV rd
    (§7.7), COPY LAST, alias/rd=r0 safe
  * MERGE_W32/MERGE64 predicated ALU result modes (§6.5/§7.13)
  * nop / illegal placeholder defaults per OQ-12 (§4.5/§7.11)

Input is the decoder.py BundleIR (program-order ops with canonical mnemonic,
guard, suffixes, operands) plus bundle metadata (pc/len/fmt).  The model is
deterministic and pure Python stdlib.  It emits:

  * per-bundle macro_t (49-bit fields, §6.3)
  * per-bundle flattened logical uop list (202-bit fields, §6.4) in fixed
    piece order with dense group_seq/first/last, inherited fault_slot
  * bit-packers pack_luop()/pack_macro() and a §6 layout self-check

It is the golden D4 diffs against.  U0 lane's post-v0.3 uisa_defs values are
identical by contract; selfcheck() documents/asserts the §6 offsets.

Usage (CLI self-check / optional bundle dump):
    python3 core/tb/nwisa_uop_map_golden.py --selfcheck
"""

from __future__ import annotations

import json
import sys

# ---------------------------------------------------------------------------
# Frozen NWISA v0.3 profile constants (§6 values)
# ---------------------------------------------------------------------------
REG_CLASS = {
    "INT": 0, "FP": 1, "VEC": 2, "TEMP_INT": 3, "TEMP_FP": 4,
    "TEMP_VEC": 5, "FLAGS": 6, "PRED": 7, "EREG": 8,
    "SCRATCH_INT": 9,
}
OP_CLASS = {
    "INT_ALU": 0, "INT_SHIFT": 1, "INT_MUL": 2, "INT_DIV": 3,
    "BITFIELD": 4, "CMP_TEST": 5, "SEL_CMOV": 6, "LEA_AGU": 7,
    "LOAD": 8, "STORE_ADDR": 9, "STORE_DATA": 10, "ATOMIC": 11,
    "BRANCH": 12, "BARRIER": 13, "SYSTEM": 14, "FP": 15, "VECTOR": 16,
    "PRED_OP": 17, "ILLEGAL": 31,
}
FN = {
    # INT_ALU
    "ADD": 0x00, "SUB": 0x01, "SLT": 0x02, "SLTU": 0x03,
    "AND": 0x04, "OR": 0x05, "XOR": 0x06, "MOV": 0x07,
    "LUI": 0x08, "MAX": 0x09, "MAXU": 0x0A, "MIN": 0x0B, "MINU": 0x0C,
    "SWAP": 0x14, "NOP": 0x17, "NOT": 0x18,
    "ADD_C": 0x19, "ADC": 0x1A, "SUB_C": 0x1B, "SBC": 0x1C,
    # INT_SHIFT
    "LSL": 0x20, "LSR": 0x21, "ASR": 0x22,
    # INT_MUL
    "MUL": 0x40, "MULH": 0x41, "MULHU": 0x42, "MULHSU": 0x43,
    # INT_DIV
    "DIV": 0x50, "DIVU": 0x51, "REM": 0x52, "REMU": 0x53,
    # CMP_TEST / SEL_CMOV
    "CMP": 0x60, "CSEL": 0x70,
    # PRED_OP
    "PAND": 0xF0, "POR": 0xF1, "PXOR": 0xF2, "PNOT": 0xF3, "PMOV": 0xF4,
    # LOAD / STORE_ADDR
    "LD": 0x90, "LD_EXCL": 0x91, "LD_AMO": 0x93,
    "ST": 0xA0, "ST_EXCL": 0xA1, "ST_AMO": 0xA3,
    # BRANCH
    "JMP": 0xB1, "CALL": 0xB2, "RET": 0xB3, "JMPR": 0xB4,
    # BARRIER / SYSTEM
    "FENCE": 0xC0, "FENCE_I": 0xC1,
    "ECALL": 0xD0, "EBREAK": 0xD1,
    "ILLEGAL_OP": 0xFF,
}
OPERAND_SIZE = {"B8": 0, "B16": 1, "B32": 2, "B64": 3}
RESULT_MODE = {
    "NONE": 0, "SEXT": 1, "ZEXT": 2, "W32": 3,
    "MERGE8": 4, "MERGE16": 5, "MERGE32": 6, "SAT": 7,
    "MERGE64": 8, "MERGE_W32": 9,
}
IMM_KIND = {"NONE": 0, "INLINE": 1, "POOL": 2}
CF_KIND = {
    "SEQ": 0, "COND_BR": 1, "JMP": 2, "CALL": 3, "RET": 4,
    "LOOP": 5, "DELAY_SLOT": 6, "ERET": 7, "TRAP": 8,
    "INDIRECT_BR": 9, "INDIRECT_CALL": 10,
}
COMMIT_KIND = {
    "NORMAL": 0, "GROUP": 1, "PROGRESS": 2, "SERIAL": 3,
    "ATOMIC": 4, "ASSIST": 5, "DELAYED_CF": 6,
}
EXC_CLASS = {
    "NONE": 0, "FETCH_ACCESS": 1, "FETCH_PAGE": 2, "FETCH_MISALIGNED": 3,
    "ILLEGAL": 4, "PRIVILEGE": 5, "ECALL": 6, "EBREAK": 7,
}
# Contract §6.8 condition encoding.
COND = {
    "EQ": 0, "NE": 1, "LT": 2, "GE": 3, "LTU": 4, "GEU": 5,
    "LE": 6, "GT": 7, "LEU": 8, "GTU": 9, "AL": 14, "NV": 15,
}
COND_BY_LOWER = {k.lower(): v for k, v in COND.items()}
ATTR_BITS = {
    "COND_LSB": 0, "AQ": 4, "RL": 5, "OFF_ZEXT": 6, "UNSUPPORTED": 7,
    "CACHE_MMU": 8, "CSR_IMM": 9, "INDEXED": 10, "COMP_SP": 11,
    "PREDICATED": 12, "BE": 13, "SO": 14, "RFU": 15,
}
MASK64 = (1 << 64) - 1

LUOP_FIELDS_NWISA = (
    [("op_class", 5),
     ("function_id", 8),
     ("ext_func", 16)]
    + [("src0_class", 4), ("src0_idx", 6), ("src0_vld", 1),
       ("src1_class", 4), ("src1_idx", 6), ("src1_vld", 1),
       ("src2_class", 4), ("src2_idx", 6), ("src2_vld", 1),
       ("dst_class", 4), ("dst_idx", 6), ("dst_vld", 1),
       ("pred_src_class", 4), ("pred_src_idx", 6), ("pred_src_vld", 1),
       ("pred_dst_class", 4), ("pred_dst_idx", 6), ("pred_dst_vld", 1)]
    + [("operand_size", 4),
       ("result_mode", 4),
       ("imm", 64),
       ("imm_kind", 2),
       ("pc_src", 1),
       ("macro_ref", 4),
       ("group_seq", 6),
       ("first", 1),
       ("last", 1),
       ("attributes", 16),
       ("fault_slot", 4)]
)
MACRO_FIELDS_NWISA = [
    ("pc_off", 15),
    ("inst_len", 7),
    ("exception_class", 6),
    ("exception_valid", 1),
    ("serial_before", 1),
    ("serial_after", 1),
    ("privileged", 1),
    ("assist", 1),
    ("restartable", 1),
    ("commit_kind", 3),
    ("control_flow_kind", 4),
    ("isa_meta_ref", 8),
]


def _layout(fields):
    off, out = 0, {}
    for name, w in fields:
        out[name] = (off, w)
        off += w
    return out, off


LUOP_LAYOUT_NWISA, LUOP_WIDTH_NWISA = _layout(LUOP_FIELDS_NWISA)
MACRO_LAYOUT_NWISA, MACRO_WIDTH_NWISA = _layout(MACRO_FIELDS_NWISA)

# Contract-anchored offsets (§6.4 / §6.3), asserted by selfcheck().
_LUOP_ANCHORS = {
    "op_class": (0, 5), "function_id": (5, 8), "ext_func": (13, 16),
    "src0_class": (29, 4), "src0_idx": (33, 6), "src0_vld": (39, 1),
    "src1_class": (40, 4), "src1_idx": (44, 6), "src1_vld": (50, 1),
    "src2_class": (51, 4), "src2_idx": (55, 6), "src2_vld": (61, 1),
    "dst_class": (62, 4), "dst_idx": (66, 6), "dst_vld": (72, 1),
    "pred_src_class": (73, 4), "pred_src_idx": (77, 6),
    "pred_src_vld": (83, 1),
    "pred_dst_class": (84, 4), "pred_dst_idx": (88, 6),
    "pred_dst_vld": (94, 1),
    "operand_size": (95, 4), "result_mode": (99, 4),
    "imm": (103, 64), "imm_kind": (167, 2), "pc_src": (169, 1),
    "macro_ref": (170, 4), "group_seq": (174, 6), "first": (180, 1),
    "last": (181, 1), "attributes": (182, 16), "fault_slot": (198, 4),
}
_MACRO_ANCHORS = {
    "pc_off": (0, 15), "inst_len": (15, 7), "exception_class": (22, 6),
    "exception_valid": (28, 1), "serial_before": (29, 1),
    "serial_after": (30, 1), "privileged": (31, 1), "assist": (32, 1),
    "restartable": (33, 1), "commit_kind": (34, 3),
    "control_flow_kind": (37, 4), "isa_meta_ref": (41, 8),
}


def selfcheck():
    errs = []
    if LUOP_WIDTH_NWISA != 202:
        errs.append("LUOP width %d != 202" % LUOP_WIDTH_NWISA)
    if MACRO_WIDTH_NWISA != 49:
        errs.append("MACRO width %d != 49" % MACRO_WIDTH_NWISA)
    for name, (lo, w) in LUOP_LAYOUT_NWISA.items():
        want = _LUOP_ANCHORS[name]
        if (lo, w) != want:
            errs.append("luop.%s offset/want %r got %r"
                        % (name, want, (lo, w)))
    for name, (lo, w) in MACRO_LAYOUT_NWISA.items():
        want = _MACRO_ANCHORS[name]
        if (lo, w) != want:
            errs.append("macro.%s offset/want %r got %r"
                        % (name, want, (lo, w)))
    # Contract §6.5 invalid result_mode/size combinations.
    valid = {(RESULT_MODE["MERGE64"], OPERAND_SIZE["B64"]),
             (RESULT_MODE["MERGE_W32"], OPERAND_SIZE["B32"])}
    illegal = [(RESULT_MODE["MERGE64"], OPERAND_SIZE["B32"]),
               (RESULT_MODE["MERGE_W32"], OPERAND_SIZE["B64"])]
    for pair in illegal:
        if pair in valid:
            errs.append("merge pair %r must be illegal" % (pair,))

    def _op(mnem, operands, guard=None, suffixes=None):
        return {"mnemonic": mnem, "ext": "base", "guard": guard,
                "suffixes": suffixes or {}, "operands": operands,
                "hints": {}, "decisions": {}}

    def _reg(v):
        return {"kind": "ARCH_REG", "value": v, "width": 64}

    def _imm(v, w=32):
        return {"kind": "IMM", "value": v, "width": w}

    def _mem(mode, base, index=None, disp=0, width=64):
        return {"kind": "MEM", "value": {"mode": mode, "base": base,
                                         "index": index, "disp": disp},
                "width": width}

    def _bundle(ops):
        return {"groups": [{"ops": ops}]}

    # 1) nop default + macro_t assembly (OQ-12)
    m = map_bundle(_bundle([_op("nop", [])]), 8, bundle_pc=0, fmt=0)
    u = m["uops"][0]
    if (u["op_class"], u["function_id"], u["operand_size"],
            u["result_mode"], u["attributes"], u["fault_slot"],
            u["first"], u["last"], u["group_seq"]) != (0, 0x17, 0, 0, 0, 0, 1,
                                                       1, 0):
        errs.append("nop default mapping mismatch")
    if m["macro_t"]["commit_kind"] != 1 or \
            m["macro_t"]["control_flow_kind"] != 0:
        errs.append("nop macro_t defaults mismatch")

    # 2) double immediate -> materialization piece + consumer
    m = map_bundle(_bundle([_op("add.d", [_reg("r1"), _imm(1000),
                                             _imm(2000)])]), 16,
                   bundle_pc=0, fmt=4)
    if m["n_pieces"] != 2 or m["n_scratch"] != 1:
        errs.append("double-immediate expansion count mismatch")
    mat, con = m["uops"][0], m["uops"][1]
    if (mat["function_id"], mat["dst_class"], mat["dst_idx"],
            mat["dst_vld"], mat["src0_class"], mat["src0_idx"],
            mat["src0_vld"], mat["imm"]) != (0x00, 9, 0, 1, 0, 0, 1, 2000):
        errs.append("materialization piece fields mismatch")
    if (con["src0_vld"], con["src1_class"], con["src1_idx"],
            con["src1_vld"], con["imm"]) != (0, 9, 0, 1, 1000):
        errs.append("consumer double-immediate fields mismatch")

    # 3) AMO 4-piece order / SCRATCH / functions (§7.7)
    amo_ops = [_reg("r1"), _reg("r2"), _mem("base_only", "r3", width=32)]
    m = map_bundle(_bundle([_op("amoand.w", amo_ops,
                                 suffixes={"aq": True})]), 12,
                   bundle_pc=0, fmt=2)
    if m["n_pieces"] != 4 or m["n_scratch"] != 2:
        errs.append("AMO expansion count mismatch")
    u = m["uops"]
    if [(x["op_class"], x["function_id"]) for x in u] != [
            (OP_CLASS["LOAD"], FN["LD_AMO"]),
            (OP_CLASS["INT_ALU"], FN["AND"]),
            (OP_CLASS["STORE_ADDR"], FN["ST_AMO"]),
            (OP_CLASS["INT_ALU"], FN["MOV"])]:
        errs.append("AMO 4-piece class/FN order mismatch")
    if not (u[0]["dst_class"] == 9 and u[1]["src0_class"] == 9 and
            u[1]["dst_idx"] == 1 and u[2]["src2_class"] == 9 and
            u[3]["src0_idx"] == 0):
        errs.append("AMO scratch wiring mismatch")
    if not all((x["attributes"] & (1 << ATTR_BITS["AQ"])) for x in u):
        errs.append("AMO aq attribute not copied to all 4 pieces")
    if not (u[3]["operand_size"] == OPERAND_SIZE["B64"] and
            u[0]["result_mode"] == RESULT_MODE["W32"]):
        errs.append("AMO width/result-mode mismatch")

    # 4) predicated ALU .w -> MERGE_W32, .d -> MERGE64 (§6.5/§7.13)
    m = map_bundle(_bundle([_op("add.w", [_reg("r1"), _reg("r2"),
                                           _reg("r3")], guard="p1")]),
                   12, bundle_pc=0, fmt=2)
    u = m["uops"][0]
    if (u["operand_size"], u["result_mode"]) != (
            OPERAND_SIZE["B32"], RESULT_MODE["MERGE_W32"]):
        errs.append(".w guarded merge mode mismatch")
    if not (u["attributes"] & (1 << ATTR_BITS["PREDICATED"])):
        errs.append(".w guarded PREDICATED bit missing")
    m = map_bundle(_bundle([_op("add.d", [_reg("r1"), _reg("r2"),
                                           _reg("r3")], guard="p2")]),
                   12, bundle_pc=0, fmt=2)
    u = m["uops"][0]
    if (u["operand_size"], u["result_mode"]) != (
            OPERAND_SIZE["B64"], RESULT_MODE["MERGE64"]):
        errs.append(".d guarded merge mode mismatch")
    # guard p0 normalizes to no guard
    m = map_bundle(_bundle([_op("add.w", [_reg("r1"), _reg("r2"),
                                           _reg("r3")], guard="p0")]),
                   12, bundle_pc=0, fmt=2)
    u = m["uops"][0]
    if u["attributes"] != 0 or u["pred_src_vld"] != 0 or \
            u["result_mode"] != RESULT_MODE["W32"]:
        errs.append("guard p0 normalization mismatch")

    # 5) illegal placeholder defaults (§4.5 / OQ-12)
    p = map_illegal_bundle(0, 16, 1, bundle_pc=0)
    u = p["uops"][0]
    if (u["op_class"], u["function_id"], u["operand_size"],
            u["result_mode"], u["attributes"], u["fault_slot"],
            u["first"], u["last"], u["group_seq"], u["macro_ref"]) != (
                31, 0xFF, 0, 0, 0, 0, 1, 1, 0, 0):
        errs.append("illegal placeholder uop defaults mismatch")
    if (p["macro_t"]["exception_class"], p["macro_t"]["exception_valid"],
            p["macro_t"]["inst_len"], p["len_bytes"]) != (4, 1, 0, 0):
        errs.append("DLC-01 placeholder macro_t defaults mismatch")

    # 6) multi-op bundle fault_slot inheritance across all piece shapes
    # (contract §6.10): nop (0), double-imm add.d (mat+consumer = 1,1),
    # sel.d (2), direct jmp (3).  Single-op selfcheck cases cannot catch a
    # mapper that leaves fault_slot at its default 0 for non-zero slots.
    m = map_bundle(_bundle([
        _op("nop", []),
        _op("add.d", [_reg("r1"), _imm(1000), _imm(2000)]),
        _op("sel.d", [_reg("r4"),
                      {"kind": "PRED", "value": "p1", "width": 1},
                      _reg("r2"), _reg("r3")]),
        _op("jmp", [_imm(16, 32)]),
    ]), 32, bundle_pc=0, fmt=7)
    if [u["fault_slot"] for u in m["uops"]] != [0, 1, 1, 2, 3]:
        errs.append("multi-op fault_slot inheritance mismatch: %r"
                    % ([u["fault_slot"] for u in m["uops"]],))
    if m["n_pieces"] != 5:
        errs.append("multi-op piece count mismatch")

    if errs:
        raise AssertionError("; ".join(errs))
    return True


# ---------------------------------------------------------------------------
# uop / macro construction helpers
# ---------------------------------------------------------------------------
def _new_uop():
    u = {}
    for name, _w in LUOP_FIELDS_NWISA:
        u[name] = 0
    return u


def _invalid_ref():
    return {"class": 0, "idx": 0, "vld": 0}


def _set_ref(u, prefix, ref):
    u[prefix + "_class"] = ref["class"]
    u[prefix + "_idx"] = ref["idx"]
    u[prefix + "_vld"] = ref["vld"]


def _reg_ref_class(kind, class_val, number):
    return {"class": class_val, "idx": number, "vld": 1}


def _src_ref(kind, value, dst=False):
    """Map a decoder IR operand (ARCH_REG/LOCAL_TEMP) to a uop regref."""
    if kind == "ARCH_REG":
        n = int(value[1:])
        if dst and n == 0:
            return _invalid_ref()
        return {"class": REG_CLASS["INT"], "idx": n, "vld": 1}
    if kind == "LOCAL_TEMP":
        n = int(value[1:])
        return {"class": REG_CLASS["TEMP_INT"], "idx": n, "vld": 1}
    raise AssertionError("unexpected reg operand kind %r (%r)" % (kind, value))


def _pred_ref(value):
    return {"class": REG_CLASS["PRED"], "idx": int(value[1:]), "vld": 1}


def _scratch_ref(k):
    return {"class": REG_CLASS["SCRATCH_INT"], "idx": k, "vld": 1}


def _canon_imm(opnd):
    """Canonical 64-bit immediate value from a decoded IR IMM operand."""
    v = int(opnd["value"])
    return v & MASK64


def _is_imm(opnd):
    return opnd.get("kind") == "IMM"


def _size_of(mnemonic):
    if mnemonic in ("add.c", "adc", "sub.c", "sbc", "rem", "ret", "jmp",
                    "call"):
        return None
    parts = mnemonic.split(".")
    if len(parts) < 2:
        return None
    if parts[0] == "cmp":
        return parts[-1]
    return parts[-1]


def _base_of(mnemonic):
    if mnemonic in ("add.c", "sub.c"):
        return mnemonic
    parts = mnemonic.split(".")
    return parts[0]


def _cond_of(mnemonic):
    parts = mnemonic.split(".")
    if parts[0] == "cmp" and len(parts) >= 2:
        return parts[1]
    return None


def _mods_attrs(suffixes):
    attrs = 0
    if not suffixes:
        return attrs
    if suffixes.get("aq"):
        attrs |= 1 << ATTR_BITS["AQ"]
    if suffixes.get("rl"):
        attrs |= 1 << ATTR_BITS["RL"]
    if suffixes.get("be"):
        attrs |= 1 << ATTR_BITS["BE"]
    if suffixes.get("so"):
        attrs |= 1 << ATTR_BITS["SO"]
    return attrs


def _mem_of(opnd):
    if opnd.get("kind") != "MEM":
        raise AssertionError("expected MEM operand, got %r" % (opnd,))
    return opnd["value"]


def _base_reg_idx(mem):
    return int(mem["base"][1:])


def _index_reg_idx(mem):
    return int(mem["index"][1:])


def _gpr_src(idx):
    return {"class": REG_CLASS["INT"], "idx": idx, "vld": 1}


def _pred_dst_ref(value):
    return {"class": REG_CLASS["PRED"], "idx": int(value[1:]), "vld": 1}


class _ScratchAlloc(object):
    """Bundle-local SCRATCH_INT index allocator (dense 0..N_scratch-1)."""
    def __init__(self):
        self.next_idx = 0

    def alloc(self):
        k = self.next_idx
        self.next_idx += 1
        if k >= 64:
            raise AssertionError("SCRATCH_INT idx overflow")
        return k


def _mat_piece(scratch_k, imm_value, fault_slot):
    """INT_ALU/ADD materialization piece per §7.1.2 field table."""
    u = _new_uop()
    u["op_class"] = OP_CLASS["INT_ALU"]
    u["function_id"] = FN["ADD"]
    _set_ref(u, "dst", _scratch_ref(scratch_k))
    _set_ref(u, "src0", {"class": REG_CLASS["INT"], "idx": 0, "vld": 1})
    u["imm"] = imm_value & MASK64
    u["imm_kind"] = IMM_KIND["INLINE"]
    u["operand_size"] = OPERAND_SIZE["B64"]
    u["result_mode"] = RESULT_MODE["NONE"]
    u["fault_slot"] = fault_slot
    return u


def _apply_guard(u, op, allowed):
    guard = op.get("guard")
    if guard is None:
        return
    if not allowed:
        raise AssertionError("guard %r on non-guardable op %r"
                             % (guard, op.get("mnemonic")))
    p = int(guard[1:])
    if p == 0:
        # p0 = unconditional => canonical no-guard form (§7.1.5).
        return
    u["attributes"] |= (1 << ATTR_BITS["PREDICATED"])
    _set_ref(u, "pred_src", _pred_ref(guard))


def _alu_result(size, guarded):
    if size == "w":
        if guarded:
            return OPERAND_SIZE["B32"], RESULT_MODE["MERGE_W32"]
        return OPERAND_SIZE["B32"], RESULT_MODE["W32"]
    if size == "d":
        if guarded:
            return OPERAND_SIZE["B64"], RESULT_MODE["MERGE64"]
        return OPERAND_SIZE["B64"], RESULT_MODE["NONE"]
    raise AssertionError("bad ALU size %r" % (size,))


def _map_binary_srcs(u, op, out_pieces, fault_slot, alloc, ra, rb,
                     a_is_imm_ok=True, b_is_imm_ok=True):
    """Map two source operands with §7.1.2 single/double immediate rules."""
    ra_imm = _is_imm(ra)
    rb_imm = _is_imm(rb)
    if ra_imm and rb_imm:
        k = alloc.alloc()
        out_pieces.append(_mat_piece(k, _canon_imm(rb), fault_slot))
        _set_ref(u, "src0", _invalid_ref())
        _set_ref(u, "src1", _scratch_ref(k))
        u["imm"] = _canon_imm(ra)
        u["imm_kind"] = IMM_KIND["INLINE"]
    elif ra_imm:
        _set_ref(u, "src0", _invalid_ref())
        _set_ref(u, "src1", _src_ref(rb["kind"], rb["value"]))
        u["imm"] = _canon_imm(ra)
        u["imm_kind"] = IMM_KIND["INLINE"]
    elif rb_imm:
        _set_ref(u, "src0", _src_ref(ra["kind"], ra["value"]))
        _set_ref(u, "src1", _invalid_ref())
        u["imm"] = _canon_imm(rb)
        u["imm_kind"] = IMM_KIND["INLINE"]
    else:
        _set_ref(u, "src0", _src_ref(ra["kind"], ra["value"]))
        _set_ref(u, "src1", _src_ref(rb["kind"], rb["value"]))
        u["imm"] = 0
        u["imm_kind"] = IMM_KIND["NONE"]


def _map_unary_src(u, op, ra):
    """Map a one-source op (not) with single immediate rule."""
    if _is_imm(ra):
        _set_ref(u, "src0", _invalid_ref())
        u["imm"] = _canon_imm(ra)
        u["imm_kind"] = IMM_KIND["INLINE"]
    else:
        _set_ref(u, "src0", _src_ref(ra["kind"], ra["value"]))
        u["imm"] = 0
        u["imm_kind"] = IMM_KIND["NONE"]


def _mem_width(size):
    return {
        "b": OPERAND_SIZE["B8"], "bu": OPERAND_SIZE["B8"],
        "h": OPERAND_SIZE["B16"], "hu": OPERAND_SIZE["B16"],
        "w": OPERAND_SIZE["B32"], "wu": OPERAND_SIZE["B32"],
        "d": OPERAND_SIZE["B64"],
    }[size]


def _load_rmode(size):
    if size in ("bu", "hu", "wu"):
        return RESULT_MODE["ZEXT"]
    if size in ("b", "h", "w"):
        return RESULT_MODE["SEXT"]
    if size == "d":
        return RESULT_MODE["NONE"]
    raise AssertionError("bad load size %r" % (size,))


_AMO_ALU_FN = {
    "swap": "SWAP", "add": "ADD", "and": "AND", "or": "OR", "xor": "XOR",
    "min": "MIN", "max": "MAX", "minu": "MINU", "maxu": "MAXU",
}


def _map_one_op(op, fault_slot, alloc):
    """Map one canonical decoder-IR op to a list of logical uop dicts."""
    mnem = op["mnemonic"]
    operands = op.get("operands", [])
    suffixes = op.get("suffixes", {})
    base = _base_of(mnem)
    size = _size_of(mnem)
    pieces = []

    # ---- ALU / shift / mul / div -------------------------------------
    if base in ("add", "sub", "and", "or", "xor", "sll", "srl", "sra",
                "mul", "mulh", "mulhu", "mulhsu", "div", "divu", "rem",
                "remu"):
        u = _new_uop()
        oc = ("INT_ALU" if base in ("add", "sub", "and", "or", "xor")
              else "INT_SHIFT" if base in ("sll", "srl", "sra")
              else "INT_MUL" if base.startswith("mul")
              else "INT_DIV")
        u["op_class"] = OP_CLASS[oc]
        fn_key = {
            "add": "ADD", "sub": "SUB", "and": "AND", "or": "OR",
            "xor": "XOR", "sll": "LSL", "srl": "LSR", "sra": "ASR",
            "mul": "MUL", "mulh": "MULH", "mulhu": "MULHU",
            "mulhsu": "MULHSU", "div": "DIV", "divu": "DIVU",
            "rem": "REM", "remu": "REMU",
        }[base]
        u["function_id"] = FN[fn_key]
        rd, ra, rb = operands[0], operands[1], operands[2]
        _set_ref(u, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        guarded_allowed = base in ("add", "sub", "and", "or", "xor",
                                   "sll", "srl", "sra")
        _apply_guard(u, op, guarded_allowed)
        guarded = bool(u["attributes"] & (1 << ATTR_BITS["PREDICATED"]))
        if base.startswith("mulh"):
            u["operand_size"] = OPERAND_SIZE["B64"]
            u["result_mode"] = RESULT_MODE["NONE"]
        else:
            u["operand_size"], u["result_mode"] = _alu_result(size, guarded)
        _map_binary_srcs(u, op, pieces, fault_slot, alloc, ra, rb)
        pieces.append(u)
        return pieces

    if base == "not":
        u = _new_uop()
        u["op_class"] = OP_CLASS["INT_ALU"]
        u["function_id"] = FN["NOT"]
        rd, ra = operands[0], operands[1]
        _set_ref(u, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        _apply_guard(u, op, True)
        guarded = bool(u["attributes"] & (1 << ATTR_BITS["PREDICATED"]))
        u["operand_size"], u["result_mode"] = _alu_result(size, guarded)
        _map_unary_src(u, op, ra)
        pieces.append(u)
        return pieces

    # ---- carry: add.c / adc / sub.c / sbc ----------------------------
    if base in ("add.c", "adc", "sub.c", "sbc"):
        u = _new_uop()
        u["op_class"] = OP_CLASS["INT_ALU"]
        u["function_id"] = FN[{
            "add.c": "ADD_C", "adc": "ADC",
            "sub.c": "SUB_C", "sbc": "SBC"}[base]]
        # Decoder IR spec operands: [rd, cout, ra, rb] or + [cin]
        rd, cout, ra, rb = operands[0], operands[1], operands[2], operands[3]
        _set_ref(u, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        _set_ref(u, "pred_dst", _pred_dst_ref(cout["value"]))
        if base in ("adc", "sbc"):
            _set_ref(u, "pred_src", _pred_ref(operands[4]["value"]))
        u["operand_size"] = OPERAND_SIZE["B64"]
        u["result_mode"] = RESULT_MODE["NONE"]
        _map_binary_srcs(u, op, pieces, fault_slot, alloc, ra, rb)
        pieces.append(u)
        return pieces

    # ---- predicate logic --------------------------------------------
    if base in ("pand", "por", "pxor", "pnot", "pmov"):
        u = _new_uop()
        u["op_class"] = OP_CLASS["PRED_OP"]
        u["function_id"] = FN[base.upper()]
        pd = operands[0]
        pa = operands[1]
        _set_ref(u, "pred_dst", _pred_dst_ref(pd["value"]))
        _set_ref(u, "src0", _pred_ref(pa["value"]))
        if base in ("pand", "por", "pxor"):
            pb = operands[2]
            _set_ref(u, "src1", _pred_ref(pb["value"]))
        u["operand_size"] = OPERAND_SIZE["B8"]
        u["result_mode"] = RESULT_MODE["NONE"]
        pieces.append(u)
        return pieces

    # ---- cmp.<cond>.<size> -------------------------------------------
    if base == "cmp":
        u = _new_uop()
        u["op_class"] = OP_CLASS["CMP_TEST"]
        u["function_id"] = FN["CMP"]
        pd, ra, rb = operands[0], operands[1], operands[2]
        _set_ref(u, "pred_dst", _pred_dst_ref(pd["value"]))
        cond = _cond_of(mnem)
        u["attributes"] = COND_BY_LOWER[cond] & 0xF
        u["operand_size"] = (OPERAND_SIZE["B32"] if size == "w"
                             else OPERAND_SIZE["B64"])
        u["result_mode"] = RESULT_MODE["NONE"]
        _map_binary_srcs(u, op, pieces, fault_slot, alloc, ra, rb)
        pieces.append(u)
        return pieces

    # ---- sel.d --------------------------------------------------------
    if base == "sel":
        u = _new_uop()
        u["op_class"] = OP_CLASS["SEL_CMOV"]
        u["function_id"] = FN["CSEL"]
        rd, pq, ra, rb = operands[0], operands[1], operands[2], operands[3]
        _set_ref(u, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        _set_ref(u, "pred_src", _pred_ref(pq["value"]))
        u["operand_size"] = OPERAND_SIZE["B64"]
        u["result_mode"] = RESULT_MODE["NONE"]
        _map_binary_srcs(u, op, pieces, fault_slot, alloc, ra, rb)
        pieces.append(u)
        return pieces

    # ---- loads / stores ----------------------------------------------
    if base in ("ld", "ldx"):
        u = _new_uop()
        u["op_class"] = OP_CLASS["LOAD"]
        u["function_id"] = FN["LD"]
        rd, mem_opnd = operands[0], operands[1]
        mem = _mem_of(mem_opnd)
        _set_ref(u, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        _set_ref(u, "src0", _gpr_src(_base_reg_idx(mem)))
        u["operand_size"] = _mem_width(size)
        u["result_mode"] = _load_rmode(size)
        u["attributes"] = _mods_attrs(suffixes)
        if base == "ldx":
            _set_ref(u, "src1", _gpr_src(_index_reg_idx(mem)))
            u["attributes"] |= 1 << ATTR_BITS["INDEXED"]
            u["imm"] = 0
            u["imm_kind"] = IMM_KIND["NONE"]
        else:
            u["imm"] = int(mem["disp"]) & MASK64
            u["imm_kind"] = IMM_KIND["INLINE"]
        pieces.append(u)
        return pieces

    if base in ("st", "stx"):
        u = _new_uop()
        u["op_class"] = OP_CLASS["STORE_ADDR"]
        u["function_id"] = FN["ST"]
        rt, mem_opnd = operands[0], operands[1]
        mem = _mem_of(mem_opnd)
        _set_ref(u, "src0", _gpr_src(_base_reg_idx(mem)))
        u["operand_size"] = _mem_width(size)
        u["result_mode"] = RESULT_MODE["NONE"]
        u["attributes"] = _mods_attrs(suffixes)
        if base == "stx":
            _set_ref(u, "src1", _gpr_src(_index_reg_idx(mem)))
            u["attributes"] |= 1 << ATTR_BITS["INDEXED"]
            u["imm"] = 0
            u["imm_kind"] = IMM_KIND["NONE"]
        else:
            u["imm"] = int(mem["disp"]) & MASK64
            u["imm_kind"] = IMM_KIND["INLINE"]
        if _is_imm(rt):
            k = alloc.alloc()
            pieces.append(_mat_piece(k, _canon_imm(rt), fault_slot))
            _set_ref(u, "src2", _scratch_ref(k))
        else:
            _set_ref(u, "src2", _src_ref(rt["kind"], rt["value"]))
        pieces.append(u)
        return pieces

    if base == "lr":
        u = _new_uop()
        u["op_class"] = OP_CLASS["LOAD"]
        u["function_id"] = FN["LD_EXCL"]
        rd, mem_opnd = operands[0], operands[1]
        mem = _mem_of(mem_opnd)
        _set_ref(u, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        _set_ref(u, "src0", _gpr_src(_base_reg_idx(mem)))
        u["operand_size"] = _mem_width(size)
        u["result_mode"] = (RESULT_MODE["W32"] if size == "w"
                            else RESULT_MODE["NONE"])
        u["attributes"] = _mods_attrs(suffixes)
        u["imm_kind"] = IMM_KIND["NONE"]
        pieces.append(u)
        return pieces

    if base == "sc":
        u = _new_uop()
        u["op_class"] = OP_CLASS["STORE_ADDR"]
        u["function_id"] = FN["ST_EXCL"]
        rd, rt, mem_opnd = operands[0], operands[1], operands[2]
        mem = _mem_of(mem_opnd)
        _set_ref(u, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        _set_ref(u, "src0", _gpr_src(_base_reg_idx(mem)))
        _set_ref(u, "src2", _src_ref(rt["kind"], rt["value"]))
        u["operand_size"] = _mem_width(size)
        u["result_mode"] = RESULT_MODE["NONE"]
        u["attributes"] = _mods_attrs(suffixes)
        u["imm_kind"] = IMM_KIND["NONE"]
        pieces.append(u)
        return pieces

    if base.startswith("amo"):
        opname = base[3:]
        if opname not in _AMO_ALU_FN:
            raise AssertionError("unknown AMO %r" % base)
        rd, rt, mem_opnd = operands[0], operands[1], operands[2]
        mem = _mem_of(mem_opnd)
        base_idx = _base_reg_idx(mem)
        attrs = _mods_attrs(suffixes)
        sz = OPERAND_SIZE["B32"] if size == "w" else OPERAND_SIZE["B64"]
        rmode = RESULT_MODE["W32"] if size == "w" else RESULT_MODE["NONE"]
        k_old = alloc.alloc()
        k_new = alloc.alloc()
        # piece 1: load-old
        p1 = _new_uop()
        p1["op_class"] = OP_CLASS["LOAD"]
        p1["function_id"] = FN["LD_AMO"]
        _set_ref(p1, "dst", _scratch_ref(k_old))
        _set_ref(p1, "src0", _gpr_src(base_idx))
        p1["operand_size"] = sz
        p1["result_mode"] = rmode
        p1["attributes"] = attrs
        p1["fault_slot"] = fault_slot
        # piece 2: ALU-new
        p2 = _new_uop()
        p2["op_class"] = OP_CLASS["INT_ALU"]
        p2["function_id"] = FN[_AMO_ALU_FN[opname]]
        _set_ref(p2, "dst", _scratch_ref(k_new))
        _set_ref(p2, "src0", _scratch_ref(k_old))
        _set_ref(p2, "src1", _src_ref(rt["kind"], rt["value"]))
        p2["operand_size"] = sz
        p2["result_mode"] = rmode
        p2["attributes"] = attrs
        p2["fault_slot"] = fault_slot
        # piece 3: store-new
        p3 = _new_uop()
        p3["op_class"] = OP_CLASS["STORE_ADDR"]
        p3["function_id"] = FN["ST_AMO"]
        _set_ref(p3, "src0", _gpr_src(base_idx))
        _set_ref(p3, "src2", _scratch_ref(k_new))
        p3["operand_size"] = sz
        p3["result_mode"] = RESULT_MODE["NONE"]
        p3["attributes"] = attrs
        p3["fault_slot"] = fault_slot
        # piece 4: MOV rd = old (COPY LAST)
        p4 = _new_uop()
        p4["op_class"] = OP_CLASS["INT_ALU"]
        p4["function_id"] = FN["MOV"]
        _set_ref(p4, "dst", _src_ref(rd["kind"], rd["value"], dst=True))
        _set_ref(p4, "src0", _scratch_ref(k_old))
        p4["operand_size"] = OPERAND_SIZE["B64"]
        p4["result_mode"] = RESULT_MODE["NONE"]
        p4["attributes"] = attrs
        p4["fault_slot"] = fault_slot
        pieces.extend([p1, p2, p3, p4])
        return pieces

    # ---- branches -----------------------------------------------------
    if base == "jmp":
        u = _new_uop()
        u["op_class"] = OP_CLASS["BRANCH"]
        tgt = operands[0]
        u["pc_src"] = 1
        u["operand_size"] = OPERAND_SIZE["B8"]
        u["result_mode"] = RESULT_MODE["NONE"]
        if tgt["kind"] in ("ARCH_REG", "LOCAL_TEMP"):
            u["function_id"] = FN["JMPR"]
            _set_ref(u, "src0", _src_ref(tgt["kind"], tgt["value"]))
            u["imm"] = 0
            u["imm_kind"] = IMM_KIND["NONE"]
        else:
            u["function_id"] = FN["JMP"]
            u["imm"] = _canon_imm(tgt)
            u["imm_kind"] = IMM_KIND["INLINE"]
        _apply_guard(u, op, True)
        pieces.append(u)
        return pieces

    if base == "call":
        u = _new_uop()
        u["op_class"] = OP_CLASS["BRANCH"]
        u["function_id"] = FN["CALL"]
        tgt = operands[0]
        _set_ref(u, "dst", {"class": REG_CLASS["INT"], "idx": 31,
                            "vld": 1})
        u["imm"] = _canon_imm(tgt)
        u["imm_kind"] = IMM_KIND["INLINE"]
        u["pc_src"] = 1
        u["operand_size"] = OPERAND_SIZE["B8"]
        u["result_mode"] = RESULT_MODE["NONE"]
        _apply_guard(u, op, True)
        pieces.append(u)
        return pieces

    if base == "ret":
        u = _new_uop()
        u["op_class"] = OP_CLASS["BRANCH"]
        u["function_id"] = FN["RET"]
        _set_ref(u, "src0", {"class": REG_CLASS["INT"], "idx": 31,
                             "vld": 1})
        u["pc_src"] = 1
        u["operand_size"] = OPERAND_SIZE["B8"]
        u["result_mode"] = RESULT_MODE["NONE"]
        pieces.append(u)
        return pieces

    # ---- system / barrier / nop --------------------------------------
    if base in ("syscall", "ebreak"):
        u = _new_uop()
        u["op_class"] = OP_CLASS["SYSTEM"]
        u["function_id"] = FN["ECALL" if base == "syscall" else "EBREAK"]
        u["operand_size"] = OPERAND_SIZE["B8"]
        u["result_mode"] = RESULT_MODE["NONE"]
        pieces.append(u)
        return pieces

    if base in ("fence", "ifence"):
        u = _new_uop()
        u["op_class"] = OP_CLASS["BARRIER"]
        u["function_id"] = FN["FENCE" if base == "fence" else "FENCE_I"]
        u["operand_size"] = OPERAND_SIZE["B8"]
        u["result_mode"] = RESULT_MODE["NONE"]
        pieces.append(u)
        return pieces

    if base == "nop":
        u = _new_uop()
        u["op_class"] = OP_CLASS["INT_ALU"]
        u["function_id"] = FN["NOP"]
        u["operand_size"] = OPERAND_SIZE["B8"]
        u["result_mode"] = RESULT_MODE["NONE"]
        pieces.append(u)
        return pieces

    raise AssertionError("unmapped mnemonic %r" % mnem)


def _control_flow_kind(ops):
    cf = None
    trap = False
    for op in ops:
        base = _base_of(op["mnemonic"])
        if base in ("jmp", "call", "ret"):
            cf = base
        elif base in ("syscall", "ebreak"):
            trap = True
    if cf == "ret":
        return CF_KIND["RET"]
    if cf == "call":
        return CF_KIND["CALL"]
    if cf == "jmp":
        ops_list = None
        for op in ops:
            if _base_of(op["mnemonic"]) == "jmp":
                ops_list = op
                break
        tgt = ops_list["operands"][0]
        if tgt["kind"] in ("ARCH_REG", "LOCAL_TEMP"):
            return CF_KIND["INDIRECT_BR"]
        return CF_KIND["JMP"]
    if trap:
        return CF_KIND["TRAP"]
    return CF_KIND["SEQ"]


def _has_serial_op(ops):
    for op in ops:
        if _base_of(op["mnemonic"]) in ("fence", "ifence", "syscall",
                                        "ebreak"):
            return True
    return False


def build_macro_t(bundle_len, fmt, exception_class=0, exception_valid=0,
                  serial_before=0, serial_after=0, control_flow_kind=0,
                  isa_meta_ref=1):
    return {
        "pc_off": 0,
        "inst_len": int(bundle_len) & 0x7F,
        "exception_class": int(exception_class) & 0x3F,
        "exception_valid": int(exception_valid) & 1,
        "serial_before": int(serial_before) & 1,
        "serial_after": int(serial_after) & 1,
        "privileged": 0,
        "assist": 0,
        "restartable": 0,
        "commit_kind": COMMIT_KIND["GROUP"],
        "control_flow_kind": int(control_flow_kind) & 0xF,
        "isa_meta_ref": int(isa_meta_ref) & 0xFF,
    }


def map_bundle(bundle_ir, bundle_len, bundle_pc=0, fmt=0, isa_meta_ref=1,
               macro_ref=0):
    """Map a legal decoder.py BundleIR to macro_t + logical uops (§7)."""
    ops = []
    for g in bundle_ir.get("groups", []):
        ops.extend(g.get("ops", []))
    if not ops:
        raise AssertionError("legal bundle with zero real ops")
    alloc = _ScratchAlloc()
    all_pieces = []
    for fault_slot, op in enumerate(ops):
        pieces = _map_one_op(op, fault_slot, alloc)
        # Contract §6.10: every piece of a canonical op inherits its parent
        # fault_slot (covers all construction paths uniformly).
        for u in pieces:
            u["fault_slot"] = fault_slot
        all_pieces.extend(pieces)
    n = len(all_pieces)
    if n > 64:
        raise AssertionError("N=%d > 64 (mapping contract violation)" % n)
    for i, u in enumerate(all_pieces):
        u["macro_ref"] = macro_ref
        u["group_seq"] = i
        u["first"] = 1 if i == 0 else 0
        u["last"] = 1 if i == n - 1 else 0
    macro = build_macro_t(
        bundle_len=bundle_len, fmt=fmt,
        exception_class=EXC_CLASS["NONE"], exception_valid=0,
        serial_before=1 if _has_serial_op(ops) else 0,
        serial_after=1 if _has_serial_op(ops) else 0,
        control_flow_kind=_control_flow_kind(ops),
        isa_meta_ref=isa_meta_ref)
    return {
        "bundle_pc": int(bundle_pc),
        "len_bytes": int(bundle_len),
        "fmt": int(fmt),
        "illegal": 0,
        "dlc_rule": 0,
        "real_op_count": len(ops),
        "macro_t": macro,
        "uops": all_pieces,
        "n_pieces": n,
        "n_scratch": alloc.next_idx,
    }


def map_illegal_bundle(bundle_len, fmt, dlc_rule, bundle_pc=0,
                       isa_meta_ref=1, macro_ref=0, fetch_exc=False,
                       fetch_exc_class=0):
    """Illegal/fetch-exc single placeholder µop per §4.5 / OQ-12."""
    u = _new_uop()
    u["op_class"] = OP_CLASS["ILLEGAL"]
    u["function_id"] = FN["ILLEGAL_OP"]
    u["operand_size"] = OPERAND_SIZE["B8"]
    u["result_mode"] = RESULT_MODE["NONE"]
    u["imm"] = 0
    u["imm_kind"] = IMM_KIND["NONE"]
    u["pc_src"] = 0
    u["macro_ref"] = macro_ref
    u["group_seq"] = 0
    u["first"] = 1
    u["last"] = 1
    u["attributes"] = 0
    u["fault_slot"] = 0
    if fetch_exc:
        exc = int(fetch_exc_class) & 0x3F
        dlc = 0
    else:
        exc = EXC_CLASS["ILLEGAL"]
        dlc = int(dlc_rule)
    macro = build_macro_t(
        bundle_len=bundle_len, fmt=fmt, exception_class=exc,
        exception_valid=1, serial_before=0, serial_after=0,
        control_flow_kind=CF_KIND["SEQ"], isa_meta_ref=isa_meta_ref)
    return {
        "bundle_pc": int(bundle_pc),
        "len_bytes": int(bundle_len),
        "fmt": int(fmt),
        "illegal": 1,
        "dlc_rule": dlc,
        "fetch_exc_vld": 1 if fetch_exc else 0,
        "fetch_exc_class": exc if fetch_exc else 0,
        "real_op_count": 0,
        "macro_t": macro,
        "uops": [u],
        "n_pieces": 1,
        "n_scratch": 0,
    }


# ---------------------------------------------------------------------------
# Bit packers (NWISA profile)
# ---------------------------------------------------------------------------
def pack_fields(fields, layout, values):
    out = 0
    for name, width in fields:
        off, _ = layout[name]
        mask = (1 << width) - 1
        out |= (int(values[name]) & mask) << off
    return out


def pack_luop(u):
    return pack_fields(LUOP_FIELDS_NWISA, LUOP_LAYOUT_NWISA, u)


def pack_macro(m):
    return pack_fields(MACRO_FIELDS_NWISA, MACRO_LAYOUT_NWISA, m)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--selfcheck" in argv or not argv:
        selfcheck()
        print("nwisa_uop_map_golden OK LUOP_WIDTH=%d MACRO_WIDTH=%d"
              % (LUOP_WIDTH_NWISA, MACRO_WIDTH_NWISA))
        return 0
    sys.stderr.write("usage: nwisa_uop_map_golden.py [--selfcheck]\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
