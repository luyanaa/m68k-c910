#!/usr/bin/env python3
"""Generate the DLC-01..23 negative test matrix (§9.3) for the NWISA decoder.

Builds targeted bundle mutations for every DLC rule and its required
subconditions, positive control vectors (legal bundles), DLC-05 mandatory
accept vectors (class C) and multi-violation priority vectors.  Every row's
expected_rule_id / accept result is computed by actually running the immutable
core/nwisa/dec/decoder.py on the exact bundle bytes (cross-checked against the
declared target; no hand-written expected constants).

Output: core/tb/nwisa_dlc_matrix.jsonl, sorted by case_id, deterministic
(no time/random/absolute paths, LF).  --check verifies byte-identical
regeneration.

Usage:
    python3 core/tb/nwisa_gen_dlc_matrix.py
    python3 core/tb/nwisa_gen_dlc_matrix.py --check
    python3 core/tb/nwisa_gen_dlc_matrix.py --stdout
"""

from __future__ import annotations

import argparse
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(_HERE)
for _p in (_CORE, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nwisa.spec import nwisa_spec as SPEC                       # noqa: E402
from nwisa.enc import opmodel as OM                            # noqa: E402
import catalog_draft as CAT                                    # noqa: E402
from nwisa.dec import decoder as DEC                           # noqa: E402
from nwisa.asm.assembler import assemble_text                   # noqa: E402
from nwisa.enc.program import encode_program                    # noqa: E402
import nwisa_golden_decode as GD                                # noqa: E402
import nwisa_dlc_spec as SPEC_MAT                               # noqa: E402

OUT_PATH = os.path.join(_HERE, "nwisa_dlc_matrix.jsonl")
DEFAULT_PC = "0x80000000"

R_BASE = OM.RANGE_BASE
R_GUARD = OM.RANGE_GUARD
R_MOD = OM.RANGE_MODIFIER


# ---------------------------------------------------------------------------
# Raw bundle helpers
# ---------------------------------------------------------------------------
def _header(fmt, grp_mask=0, reserved=0):
    return OM.pack_bits(OM.HEADER_FIELDS, {
        "fmt": fmt, "grp_mask": grp_mask, "reserved": reserved})


def _raw_header(fmt, grp_mask=0, reserved=0):
    return _header(fmt, grp_mask, reserved).to_bytes(4, "little")


def _bundle(fmt, words, grp_mask=0, reserved=0):
    fmt_obj = OM.FORMAT_BY_ID.get(fmt)
    if fmt_obj is None:
        raise AssertionError("bad fmt %r" % fmt)
    if len(words) != fmt_obj["payload_slots"]:
        raise AssertionError("fmt%d expects %d slots, got %d"
                             % (fmt, fmt_obj["payload_slots"], len(words)))
    out = bytearray(_raw_header(fmt, grp_mask, reserved))
    for w in words:
        out.extend(int(w & 0xFFFFFFFF).to_bytes(4, "little"))
    return bytes(out)


def _oword(opcode, pos0=0, pos1=0, pos2=0):
    # pos0 -> opA (bits23:16), pos1 -> opB, pos2 -> opC (matches schema order)
    return OM.pack_bits(OM.O_WORD_FIELDS, {
        "opcode": opcode, "opA": pos0, "opB": pos1, "opC": pos2})


def _osent():
    return _oword(OM.O_SENTINEL)


def _dhalf(opcode, A=0, B=0, C=0, flags=0):
    return OM.pack_bits(OM.D_HALF_FIELDS, {
        "opcode": opcode, "A": A, "B": B, "C": C, "flags": flags})


def _dword(h0, h1):
    return ((h0 & 0xFFFF) << 16) | (h1 & 0xFFFF)


def _dsent():
    return OM.encode_d_sentinel_half()


def _xword(b0=0, b1=0, b2=0, b3=0):
    return (b0 & 0xFF) | ((b1 & 0xFF) << 8) | ((b2 & 0xFF) << 16) | \
        ((b3 & 0xFF) << 24)


def _opc(range_name, mnem, size=None, cond=None):
    e = OM.find_opcode(range_name, mnem, size, cond)
    if e is None:
        raise AssertionError("no opcode %r %r %r %r"
                             % (range_name, mnem, size, cond))
    return e["opcode"]


def _gpr(n):
    return OM.a6_enc_gpr(n)


def _temp(n):
    return OM.a6_enc_temp(n)


def _pred(n):
    return OM.a6_enc_pred(n)


def _lit(width, idx):
    return OM.a6_enc_litref(width, idx)


def _simm(v):
    return OM.a6_enc_simm_raw(v & 0x3F)


def _fpr(n):
    return 0x40 | (n & 0x3F)


def _fmt_of(data):
    h = int.from_bytes(data[:4], "little")
    return OM.get_bits(OM.HEADER_FIELDS, "fmt", h)


def _first_blob(src):
    res = assemble_text(src)
    if not res["ok"]:
        raise AssertionError("assembly failed: %s"
                             % [str(e) for e in res["errors"]])
    prog = json.loads(res["ir_json"])
    lay = encode_program(prog)
    if len(lay["bundles"]) != 1:
        raise AssertionError("expected single bundle")
    return lay["bundles"][0]


# ---------------------------------------------------------------------------
# Matrix builder
# ---------------------------------------------------------------------------
class MatrixBuilder(object):
    def __init__(self):
        self.records = []

    def _base_record(self, case_id, rule_id, cls, expect, data, tags,
                     subcondition, accept_check=None, fmt_override=None,
                     len_override=None, pc=DEFAULT_PC, golden_note=None):
        data = bytes(data)
        pc_i = int(pc, 0) if isinstance(pc, str) else int(pc)
        gd = GD.golden_decode(data, pc=pc_i, len_bytes=len_override)
        if expect == "reject":
            if gd["accept"]:
                raise AssertionError("%s: expected reject %s, decoder accepted"
                                     % (case_id, rule_id))
            if gd["rule_id"] != rule_id:
                raise AssertionError("%s: expected %s, decoder raised %s"
                                     % (case_id, rule_id, gd["rule_id"]))
            expected_rule_id = gd["rule_id"]
            expected_exception_class = "ILLEGAL"
            note = golden_note or (
                "decoder.py decode_bundle raises %s" % gd["rule_id"])
        elif expect == "accept":
            if not gd["accept"]:
                raise AssertionError("%s: expected accept, decoder rejected %s"
                                     % (case_id, gd["rule_id"]))
            expected_rule_id = None
            expected_exception_class = "NONE"
            note = golden_note or (
                "decoder.py decode_bundle accepts; real_op_count=%d"
                % gd["decode"]["real_op_count"])
            if accept_check is not None:
                cor = gd["decode"]["cor"]
                op = cor[accept_check["op_index"]]
                opnd = op["opnd"][accept_check["opnd_index"]]
                for key in ("cat", "imm_w", "imm"):
                    if key in accept_check and opnd[key] != accept_check[key]:
                        raise AssertionError(
                            "%s: accept check %s got %r want %r"
                            % (case_id, key, opnd[key], accept_check[key]))
                note += " (accept_check ok: imm=%d imm_w=%d)" % (
                    opnd["imm"], opnd["imm_w"])
        else:
            raise AssertionError("bad expect %r" % expect)
        fmt = fmt_override if fmt_override is not None else _fmt_of(data)
        len_bytes = len_override if len_override is not None else len(data)
        rec = {
            "case_id": case_id,
            "rule_id": rule_id,
            "class": cls,
            "expect": expect,
            "expected_rule_id": expected_rule_id,
            "expected_exception_class": expected_exception_class,
            "bundle_hex": data.hex(),
            "pc": pc,
            "len_bytes": len_bytes,
            "fmt": fmt,
            "tags": sorted(set(tags)),
            "golden_note": note,
            "source": "core/tb/nwisa_gen_dlc_matrix.py",
            "subcondition": subcondition,
            "rtl_gate": True,
        }
        if accept_check is not None:
            rec["accept_check"] = accept_check
        return rec

    def reject(self, case_id, rule_id, data, tags, subcondition,
               fmt_override=None, len_override=None, pc=DEFAULT_PC,
               cls=None, golden_note=None):
        cls = cls or ("C" if rule_id == "DLC-05" else "F")
        rec = self._base_record(
            case_id, rule_id, cls, "reject", data, tags, subcondition,
            fmt_override=fmt_override, len_override=len_override, pc=pc,
            golden_note=golden_note)
        self.records.append(rec)
        return rec

    def accept(self, case_id, rule_id, data, tags, subcondition,
               accept_check=None, cls=None, fmt_override=None,
               len_override=None, pc=DEFAULT_PC, golden_note=None):
        cls = cls or ("C" if rule_id == "DLC-05" else "P")
        rec = self._base_record(
            case_id, rule_id, cls, "accept", data, tags, subcondition,
            accept_check=accept_check, fmt_override=fmt_override,
            len_override=len_override, pc=pc, golden_note=golden_note)
        rec["class"] = cls
        self.records.append(rec)
        return rec

    def priority(self, winner, loser, data, tags, fmt_override=None,
                 len_override=None):
        sub = SPEC_MAT.priority_subcondition(winner, loser)
        case_id = "%s.priority_over_%s.01" % (
            winner.replace("DLC-", "DLC-"), loser.replace("DLC-", ""))
        rec = self._base_record(
            case_id, winner, "F", "reject", data,
            tags + ["priority", "over:" + loser], sub,
            fmt_override=fmt_override, len_override=len_override,
            golden_note=("multi-violation priority vector: %s wins over %s "
                         "(decoder.py first raise)" % (winner, loser)))
        self.records.append(rec)
        return rec


def build_matrix():
    mb = MatrixBuilder()
    osent = _osent()
    dsent = _dsent()

    # Common opcodes
    OPD_ADD_D = _opc(R_BASE, "add", "d")
    OPD_ADD_W = _opc(R_BASE, "add", "w")
    OPD_NOT_D = _opc(R_BASE, "not", "d")
    OPD_NOP = _opc(R_BASE, "nop")
    OPD_CMP_D = _opc(R_BASE, "cmp", "d", "eq")
    OPD_PAND = _opc(R_BASE, "pand")
    OPD_POR = _opc(R_BASE, "por")
    OPD_PXOR = _opc(R_BASE, "pxor")
    OPD_PNOT = _opc(R_BASE, "pnot")
    OPD_PMOV = _opc(R_BASE, "pmov")
    OPD_SEL_D = _opc(R_BASE, "sel", "d")
    OPD_ADC = _opc(R_BASE, "adc")
    OPD_ADD_C = _opc(R_BASE, "add.c")
    OPD_SUB_C = _opc(R_BASE, "sub.c")
    OPD_SBC = _opc(R_BASE, "sbc")
    OPD_LD_W = _opc(R_BASE, "ld", "w")
    OPD_ST_W = _opc(R_BASE, "st", "w")
    OPD_LDX_W = _opc(R_BASE, "ldx", "w")
    OPD_LR_W = _opc(R_BASE, "lr", "w")
    OPD_SC_W = _opc(R_BASE, "sc", "w")
    OPD_AMOAND_W = _opc(R_BASE, "amoand", "w")
    OPD_JMP = _opc(R_BASE, "jmp")
    OPD_CALL = _opc(R_BASE, "call")
    OPD_SYSCALL = _opc(R_BASE, "syscall")
    OPD_EBREAK = _opc(R_BASE, "ebreak")
    OPD_JMPR = _opc(R_BASE, "jmp")
    GD_ADD_D = _opc(R_GUARD, "add", "d")
    GD_NOT = _opc(R_GUARD, "not", "w")
    MD_LD_W = _opc(R_MOD, "ld", "w")
    MD_ST_W = _opc(R_MOD, "st", "w")
    MD_LDX_W = _opc(R_MOD, "ldx", "w")
    MD_STX_W = _opc(R_MOD, "stx", "w")
    MD_LR_W = _opc(R_MOD, "lr", "w")
    MD_SC_W = _opc(R_MOD, "sc", "w")
    MD_AMOAND_W = _opc(R_MOD, "amoand", "w")

    # --- DLC-01: fmt >= 16 unallocated (4-byte header-only special frame) ---
    for fmt in (16, 63):
        data = _raw_header(fmt)
        mb.reject("DLC-01.fmt%d.01" % fmt, "DLC-01", data,
                  ["header", "fmt", "fmt%d" % fmt, "boundary"],
                  "fmt%d" % fmt, fmt_override=fmt, len_override=0)

    # --- DLC-02: header reserved bits nonzero ---
    data = _bundle(0, [_oword(OPD_NOP)], reserved=1)
    mb.reject("DLC-02.reserved_nonzero.01", "DLC-02", data,
              ["header", "reserved", "fmt0"], "reserved_nonzero")
    data = _bundle(0, [_oword(OPD_NOP)], reserved=(1 << 10))
    mb.reject("DLC-02.reserved_nonzero.02", "DLC-02", data,
              ["header", "reserved", "fmt0", "boundary"], "reserved_nonzero")

    # --- DLC-03: LITREF width=0 index >= nL ---
    data = _bundle(1, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(0, 1)), 0])
    mb.reject("DLC-03.width0_idx_eq_nL.01", "DLC-03", data,
              ["litref", "width0", "fmt1", "boundary"], "width0_idx_eq_nL")
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(0, 2)),
                       0, 0])
    mb.reject("DLC-03.width0_idx_gt_nL.01", "DLC-03", data,
              ["litref", "width0", "fmt4"], "width0_idx_gt_nL")

    # --- DLC-04: LITREF width=1 odd index / pair overlap nL ---
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(1, 1)),
                       0, 0])
    mb.reject("DLC-04.width1_odd_index.01", "DLC-04", data,
              ["litref", "width1", "fmt4", "odd"], "width1_odd_index")
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(1, 2)),
                       0, 0])
    mb.reject("DLC-04.width1_pair_overflow.01", "DLC-04", data,
              ["litref", "width1", "fmt4", "boundary"], "width1_pair_overflow")
    data = _bundle(1, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(1, 0)), 0])
    mb.reject("DLC-04.width1_pair_overflow.02", "DLC-04", data,
              ["litref", "width1", "fmt1", "nL1"], "width1_pair_overflow")

    # --- DLC-05: class C mandatory accept (full 64-bit pair) ---
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(1, 0)),
                       5, 0])
    mb.accept("DLC-05.accept_signed32_fit.01", "DLC-05", data,
              ["litref", "width1", "fmt4", "noncanonical", "accept"],
              "accept_signed32_fit",
              accept_check={"op_index": 0, "opnd_index": 2, "cat": 4,
                            "imm": 5, "imm_w": 2},
              golden_note="decoder.py accepts non-canonical 64-bit pair "
                          "(lo=5,hi=0) and yields full 64-bit imm=5")
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(1, 0)),
                       2, 1])
    mb.accept("DLC-05.accept_full64_true.01", "DLC-05", data,
              ["litref", "width1", "fmt4", "accept"],
              "accept_full64_true",
              accept_check={"op_index": 0, "opnd_index": 2, "cat": 4,
                            "imm": 0x0000000100000002, "imm_w": 2},
              golden_note="decoder.py accepts full 64-bit pair "
                          "lo=2,hi=1 -> imm=0x100000002")
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _lit(1, 0)),
                       0xFFFFFFFF, 0xFFFFFFFF])
    mb.accept("DLC-05.accept_full64_true.02", "DLC-05", data,
              ["litref", "width1", "fmt4", "accept"],
              "accept_full64_true",
              accept_check={"op_index": 0, "opnd_index": 2, "cat": 4,
                            "imm": 0xFFFFFFFFFFFFFFFF, "imm_w": 2})

    # --- DLC-06: unused O operand byte nonzero ---
    data = _bundle(0, [_oword(OPD_NOP, pos0=0xFF)])
    mb.reject("DLC-06.unused_pos0_nonzero.01", "DLC-06", data,
              ["opcode", "schema", "unused_byte", "fmt0"],
              "unused_pos0_nonzero")
    data = _bundle(0, [_oword(OPD_NOT_D, _gpr(1), _gpr(2), 0x01)])
    mb.reject("DLC-06.unused_pos2_nonzero.01", "DLC-06", data,
              ["opcode", "schema", "unused_byte", "not"], "unused_pos2_nonzero")

    # --- DLC-07: cmp pair destination pd ---
    data = _bundle(0, [_oword(OPD_CMP_D, _pred(0), _gpr(1), _gpr(2))])
    mb.reject("DLC-07.cmp_p0.01", "DLC-07", data,
              ["pred", "cmp", "pd", "p0"], "cmp_p0")
    data = _bundle(0, [_oword(OPD_CMP_D, _pred(3), _gpr(1), _gpr(2))])
    mb.reject("DLC-07.cmp_odd.01", "DLC-07", data,
              ["pred", "cmp", "pd", "odd"], "cmp_odd")
    data = _bundle(0, [_oword(OPD_CMP_D, _pred(1), _gpr(1), _gpr(2))])
    mb.reject("DLC-07.cmp_p1.01", "DLC-07", data,
              ["pred", "cmp", "pd", "p1"], "cmp_p1")
    # legal boundary controls p2/p30
    for p, cid in ((2, "p2"), (30, "p30")):
        data = _bundle(0, [_oword(OPD_CMP_D, _pred(p), _gpr(1), _gpr(2))])
        mb.accept("CTRL.cmp_pd_%s.01" % cid, None, data,
                  ["pred", "cmp", "pd", "legal"], "legal_cmp_pd")

    # --- DLC-08: predicate logic destination p0 ---
    for opc, mn in ((OPD_PAND, "pand"), (OPD_POR, "por"),
                    (OPD_PXOR, "pxor"), (OPD_PNOT, "pnot"),
                    (OPD_PMOV, "pmov")):
        if mn in ("pnot", "pmov"):
            w = _oword(opc, _pred(0), _pred(2))
        else:
            w = _oword(opc, _pred(0), _pred(2), _pred(3))
        data = _bundle(0, [w])
        mb.reject("DLC-08.pred_logic_p0_dest.%s" % mn, "DLC-08", data,
                  ["pred", "pred_logic", "pd", "p0", mn],
                  "pred_logic_p0_dest")
    # legal p1 / p31 controls
    data = _bundle(0, [_oword(OPD_PAND, _pred(1), _pred(2), _pred(3))])
    mb.accept("CTRL.pred_logic_p1.01", None, data,
              ["pred", "pred_logic", "legal"], "legal_pred_dest")
    data = _bundle(0, [_oword(OPD_PAND, _pred(31), _pred(2), _pred(3))])
    mb.accept("CTRL.pred_logic_p31.01", None, data,
              ["pred", "pred_logic", "legal", "boundary"], "legal_pred_dest")

    # --- DLC-09: carry_cout p0 ---
    for opc, mn in ((OPD_ADD_C, "add.c"), (OPD_SUB_C, "sub.c")):
        data = _bundle(2, [_oword(opc, _gpr(1), _gpr(2), _gpr(3)),
                           _xword(0)])   # cout p0
        mb.reject("DLC-09.carry_cout_p0.%s" % mn.replace(".", "_"),
                  "DLC-09", data, ["aux", "carry_cout", "p0", "fmt2", mn],
                  "carry_cout_p0")
    data = _bundle(2, [_oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0, _pred(2))])  # cout p0, cin p2
    mb.reject("DLC-09.carry_cout_p0.adc.01", "DLC-09", data,
              ["aux", "carry_cout", "p0", "fmt2", "adc"], "carry_cout_p0")
    data = _bundle(2, [_oword(OPD_SBC, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0, _pred(2))])
    mb.reject("DLC-09.carry_cout_p0.sbc.01", "DLC-09", data,
              ["aux", "carry_cout", "p0", "fmt2", "sbc"], "carry_cout_p0")
    # legal controls: cin=p0, guard=p0, sel pq=p0
    data = _bundle(2, [_oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(2, 0)])
    mb.accept("CTRL.carry_cin_p0.01", None, data,
              ["aux", "carry_cin", "p0", "legal"], "legal_carry_cin_p0")
    data = _bundle(2, [_oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0)])
    mb.accept("CTRL.guard_p0.01", None, data,
              ["aux", "guard", "p0", "legal"], "legal_guard_p0")
    data = _bundle(2, [_oword(OPD_SEL_D, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0)])
    mb.accept("CTRL.sel_pq_p0.01", None, data,
              ["aux", "sel_pq", "p0", "legal"], "legal_sel_pq_p0")

    # --- DLC-10: illegal modifier (atomic .be; .so is DLC-16) ---
    data = _bundle(2, [_oword(MD_AMOAND_W, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0x05)])  # be=1, ord=aq(1)
    mb.reject("DLC-10.atomic_be_ord.01", "DLC-10", data,
              ["aux", "modifier", "be", "atomic", "fmt2"], "atomic_be_ord")
    data = _bundle(2, [_oword(MD_AMOAND_W, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0x04)])  # be=1, ord=none
    mb.reject("DLC-10.atomic_be_none.01", "DLC-10", data,
              ["aux", "modifier", "be", "atomic", "fmt2"], "atomic_be_none")
    # legal all 8 modifier combos on ld/st/ldx/stx
    for tag, opc, kind in (("ld", MD_LD_W, "ld"), ("st", MD_ST_W, "st"),
                           ("ldx", MD_LDX_W, "ldx"),
                           ("stx", MD_STX_W, "stx")):
        for modval in range(8):
            if kind == "st":
                w = _oword(opc, _gpr(1), _gpr(2), _simm(0))
            else:
                w = _oword(opc, _gpr(1), _gpr(2), _gpr(3))
                if kind in ("ld",):
                    w = _oword(opc, _gpr(1), _gpr(2), _simm(0))
            data = _bundle(2, [w, _xword(modval)])
            mb.accept("CTRL.modifier.%s.%d.01" % (tag, modval), None, data,
                      ["aux", "modifier", "legal", "all8", tag],
                      "legal_modifier_all8")
    # legal atomic aq/rl/none
    for modval, tag in ((0, "none"), (1, "aq"), (2, "rl")):
        data = _bundle(2, [_oword(MD_AMOAND_W, _gpr(1), _gpr(2), _gpr(3)),
                           _xword(modval)])
        mb.accept("CTRL.atomic_modifier.%s.01" % tag, None, data,
                  ["aux", "modifier", "atomic", "legal"], "legal_atomic_mod")

    # --- DLC-11: aux demand overflow vs 4*nX boundary ---
    words = [_oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(3)) for _ in range(5)]
    words += [_dword(dsent, dsent), _xword(0)]
    mb.reject("DLC-11.overflow_one_over.01", "DLC-11",
              _bundle(7, words), ["aux", "x_syllable", "fmt7", "boundary"],
              "overflow_one_over")
    # x2 capacity 8 bytes; 9 guarded O ops -> overflow
    words = [_oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(3)) for _ in range(9)]
    words += [_osent() for _ in range(4)] + [_xword(0), _xword(0)]
    mb.reject("DLC-11.overflow_x2.01", "DLC-11",
              _bundle(12, words), ["aux", "x_syllable", "fmt12", "x2"],
              "overflow_x2")
    # nX = 0 format: any aux demand overflows
    data = _bundle(3, [_oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
                       osent, osent])
    mb.reject("DLC-11.overflow_zero_x.01", "DLC-11", data,
              ["aux", "x_syllable", "fmt3", "x0"], "overflow_zero_x")
    # boundary legal: exactly 4 aux bytes on fmt7 (4 guarded + 1 sentinel)
    words = [_oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(i + 3))
             for i in range(4)]
    words += [osent, _dword(dsent, dsent), _xword(0)]
    mb.accept("CTRL.aux_boundary_eq.01", None, _bundle(7, words),
              ["aux", "x_syllable", "fmt7", "boundary", "legal"],
              "legal_aux_boundary")

    # --- DLC-12: grp_mask validation ---
    # last_op_slot (fmt3 slots 0,1 real; bit1 set)
    words = [_oword(OPD_NOP), _oword(OPD_NOP), osent]
    mb.reject("DLC-12.grp_on_last_op.01", "DLC-12",
              _bundle(3, words, grp_mask=(1 << 1)),
              ["grp", "slot", "fmt3", "last_op_slot"], "grp_on_last_op")
    # X slot (fmt2 slot0 real, slot1 X)
    words = [_oword(OPD_NOP), 0]
    mb.reject("DLC-12.grp_on_x.01", "DLC-12",
              _bundle(2, words, grp_mask=(1 << 1)),
              ["grp", "slot", "fmt2", "x_slot"], "grp_on_x")
    # L slot (fmt1 slot0 real, slot1 L)
    words = [_oword(OPD_NOP), 0]
    mb.reject("DLC-12.grp_on_l.01", "DLC-12",
              _bundle(1, words, grp_mask=(1 << 1)),
              ["grp", "slot", "fmt1", "l_slot"], "grp_on_l")
    # zero-op sentinel slot (fmt3 slot0 real, slot1 sentinel, slot2 real)
    words = [_oword(OPD_NOP), osent, _oword(OPD_NOP)]
    mb.reject("DLC-12.grp_on_zero_op.01", "DLC-12",
              _bundle(3, words, grp_mask=(1 << 1)),
              ["grp", "slot", "fmt3", "zero_op"], "grp_on_zero_op")
    # bit >= payload_slots (fmt0 payload 1, bit1 and bit14)
    words = [_oword(OPD_NOP)]
    mb.reject("DLC-12.grp_ge_payload.01", "DLC-12",
              _bundle(0, words, grp_mask=(1 << 1)),
              ["grp", "slot", "fmt0", "boundary"], "grp_ge_payload")
    mb.reject("DLC-12.grp_ge_payload.02", "DLC-12",
              _bundle(0, words, grp_mask=(1 << 14)),
              ["grp", "slot", "fmt0", "boundary"], "grp_ge_payload")
    # legal multi-group control: bit0 valid (j<last=2)
    words = [_oword(OPD_NOP), _oword(OPD_NOP), _oword(OPD_NOP)]
    mb.accept("CTRL.grp_multi_group.01", None,
              _bundle(3, words, grp_mask=(1 << 0) | (1 << 1)),
              ["grp", "slot", "fmt3", "legal"], "legal_grp_mask")

    # --- DLC-13: reserved bits / unused / L roles ---
    # aux high bits guard
    data = _bundle(2, [_oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0x21)])
    mb.reject("DLC-13.aux_high_bits_guard.01", "DLC-13", data,
              ["aux", "guard", "reserved_bits", "fmt2"],
              "aux_high_bits_guard")
    # aux high bits modifier
    data = _bundle(2, [_oword(MD_LD_W, _gpr(1), _gpr(2), _simm(0)),
                       _xword(0x08)])
    mb.reject("DLC-13.aux_high_bits_modifier.01", "DLC-13", data,
              ["aux", "modifier", "reserved_bits", "fmt2"],
              "aux_high_bits_modifier")
    # aux high bits carry_cout
    data = _bundle(2, [_oword(OPD_ADD_C, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0x20)])
    mb.reject("DLC-13.aux_high_bits_carry.01", "DLC-13", data,
              ["aux", "carry_cout", "reserved_bits", "fmt2"],
              "aux_high_bits_carry")
    # unused X byte nonzero (guard valid consumes byte0; byte1 nonzero)
    data = _bundle(2, [_oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(1, 0x01)])
    mb.reject("DLC-13.unused_x_nonzero.01", "DLC-13", data,
              ["x_syllable", "unused_byte", "fmt2"], "unused_x_nonzero")
    # unreferenced L nonzero
    data = _bundle(1, [_oword(OPD_ADD_D, _gpr(1), _gpr(0), _simm(5)), 1])
    mb.reject("DLC-13.unreferenced_l_nonzero.01", "DLC-13", data,
              ["litref", "unreferenced_l", "fmt1"], "unreferenced_l_nonzero")
    # L pair-half role conflict: 32-bit slot0 then 64-bit pair slot0/1
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _lit(0, 0), _lit(1, 0)),
                       0, 0])
    mb.reject("DLC-13.litref_role_conflict_32_vs_64.01", "DLC-13", data,
              ["litref", "role_conflict", "fmt4"],
              "litref_role_conflict_32_vs_64")
    # reverse order conflict
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _lit(1, 0), _lit(0, 0)),
                       0, 0])
    mb.reject("DLC-13.litref_role_conflict_32_vs_64.02", "DLC-13", data,
              ["litref", "role_conflict", "fmt4"],
              "litref_role_conflict_32_vs_64")
    # legal duplicate same-role refs
    data = _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _lit(0, 0), _lit(0, 0)),
                       7, 0])
    mb.accept("CTRL.litref_duplicate_same_role.01", None, data,
              ["litref", "role_dup", "fmt4", "legal"],
              "legal_litref_duplicate")

    # --- DLC-14: D opcode reserved / not constraints ---
    def _fmt7_d(h0, h1):
        return _bundle(7, [osent, osent, osent, osent, osent,
                           _dword(h0, h1), 0])
    mb.reject("DLC-14.d_reserved_10.01", "DLC-14",
              _fmt7_d(_dhalf(10, 0, 0, 0, 0), dsent),
              ["d_syllable", "opcode", "reserved", "fmt7"], "d_reserved_10")
    mb.reject("DLC-14.d_reserved_15.01", "DLC-14",
              _fmt7_d(_dhalf(15, 0, 0, 0, 0), dsent),
              ["d_syllable", "opcode", "reserved", "fmt7", "boundary"],
              "d_reserved_15")
    mb.reject("DLC-14.d_not_c_nonzero.01", "DLC-14",
              _fmt7_d(_dhalf(5, 1, 2, 3, 0), dsent),
              ["d_syllable", "not", "C", "fmt7"], "d_not_c_nonzero")
    mb.reject("DLC-14.d_not_c_imm_set.01", "DLC-14",
              _fmt7_d(_dhalf(5, 1, 2, 0, 0x1), dsent),
              ["d_syllable", "not", "C_imm", "fmt7"], "d_not_c_imm_set")
    # legal D-half control
    mb.accept("CTRL.d_half_funcs.01", None,
              _fmt7_d(_dhalf(0, 1, 2, 3, 0x6), _dhalf(5, 4, 5, 0, 0x4)),
              ["d_syllable", "legal", "fmt7"], "legal_d_half")

    # --- DLC-15: compile-time catalog validation invariant ---
    base_errs = CAT.validate_catalog()
    bad_specs = list(CAT.FORMAT_SPECS) + [
        (16, 1, 0, 3, 0, "bad nX3 > max_x_syllables 2")]
    mut_errs = CAT.validate_catalog(specs=bad_specs)
    if base_errs or not mut_errs:
        raise AssertionError("DLC-15 compile probe failed base=%r mut=%r"
                             % (base_errs, mut_errs))
    mb.records.append({
        "case_id": "DLC-15.compile_catalog_invariant.01",
        "rule_id": "DLC-15",
        "class": "F",
        "expect": "compile",
        "expected_rule_id": "DLC-15",
        "expected_exception_class": "COMPILE",
        "bundle_hex": None,
        "pc": None,
        "len_bytes": None,
        "fmt": None,
        "tags": ["compile_only", "catalog_validation", "capacity"],
        "golden_note": ("catalog_draft.validate_catalog()==[] baseline; "
                        "mutated FORMAT_SPECS nX=3 yields nonempty errors "
                        "(not a runtime RTL DLC gate)"),
        "source": "core/tb/nwisa_gen_dlc_matrix.py",
        "subcondition": "compile_catalog_invariant",
        "rtl_gate": False,
        "compile_probe": {
            "call": "catalog_draft.validate_catalog",
            "mutation": "append format with nX=3 > max_x_syllables=2",
            "baseline_error_count": len(base_errs),
            "mutated_error_count": len(mut_errs),
        },
    })

    # --- DLC-16: atomic .so ---
    data = _bundle(2, [_oword(MD_AMOAND_W, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0x03)])
    mb.reject("DLC-16.atomic_so_amo.01", "DLC-16", data,
              ["aux", "modifier", "so", "atomic", "fmt2"], "atomic_so_amo")
    data = _bundle(2, [_oword(MD_LR_W, _gpr(1), _gpr(2), 0),
                       _xword(0x03)])
    mb.reject("DLC-16.atomic_so_lr_sc.01", "DLC-16", data,
              ["aux", "modifier", "so", "atomic", "lr", "fmt2"],
              "atomic_so_lr_sc")
    data = _bundle(2, [_oword(MD_SC_W, _gpr(1), _gpr(2), _gpr(3)),
                       _xword(0x03)])
    mb.reject("DLC-16.atomic_so_lr_sc.02", "DLC-16", data,
              ["aux", "modifier", "so", "atomic", "sc", "fmt2"],
              "atomic_so_lr_sc")

    # --- DLC-17: sentinel fields must be zero ---
    for field, kw in (("opa", {"pos0": 1}), ("opb", {"pos1": 1}),
                      ("opc", {"pos2": 1})):
        data = _bundle(0, [_oword(OM.O_SENTINEL, **kw)])
        mb.reject("DLC-17.o_sentinel_%s_nonzero.01" % field, "DLC-17", data,
                  ["sentinel", "o_slot", field, "fmt0"],
                  "o_sentinel_%s_nonzero" % field)
    for field, hkw in (("A", {"A": 1}), ("flags", {"flags": 1}),
                       ("B", {"B": 1}), ("C", {"C": 1})):
        data = _fmt7_d(_dhalf(9, **hkw), dsent)
        mb.reject("DLC-17.d_sentinel_field_nonzero.%s.01" % field,
                  "DLC-17", data,
                  ["sentinel", "d_slot", "field_" + field, "fmt7"],
                  "d_sentinel_field_nonzero")

    # --- DLC-18: free reserved O opcode 0xB2..0xFF ---
    for opcode in (0xB2, 0xFF):
        data = _bundle(0, [_oword(opcode)])
        mb.reject("DLC-18.free_0x%02X.01" % opcode, "DLC-18", data,
                  ["opcode", "free_reserved", "fmt0", "boundary"],
                  "free_0x%02X" % opcode)
    # legal real opcode control
    mb.accept("CTRL.add_opcode.01", None,
              _bundle(0, [_oword(OPD_ADD_D, _gpr(1), _gpr(2), _gpr(3))]),
              ["opcode", "legal", "fmt0"], "legal_opcode")

    # --- DLC-19: operand category mismatch ---
    data = _bundle(0, [_oword(OPD_LDX_W, _gpr(1), _temp(0), _gpr(3))])
    mb.reject("DLC-19.base_non_gpr.01", "DLC-19", data,
              ["operand", "category", "base", "temp", "fmt0"], "base_non_gpr")
    data = _bundle(0, [_oword(OPD_LDX_W, _gpr(1), _gpr(2), _temp(0))])
    mb.reject("DLC-19.index_non_gpr.01", "DLC-19", data,
              ["operand", "category", "index", "temp", "fmt0"],
              "index_non_gpr")
    data = _bundle(0, [_oword(OPD_LD_W, _gpr(1), _gpr(2), _gpr(3))])
    mb.reject("DLC-19.offset_bad_category.01", "DLC-19", data,
              ["operand", "category", "offset", "gpr", "fmt0"],
              "offset_bad_category")
    data = _bundle(0, [_oword(OPD_ADD_D, _fpr(1), _gpr(2), _gpr(3))])
    mb.reject("DLC-19.dst_fpr.01", "DLC-19", data,
              ["operand", "category", "fpr", "dst", "fmt0"], "dst_fpr")
    data = _bundle(0, [_oword(OPD_ADD_D, _gpr(1), _fpr(2), _gpr(3))])
    mb.reject("DLC-19.src_fpr.01", "DLC-19", data,
              ["operand", "category", "fpr", "src", "fmt0"], "src_fpr")
    data = _bundle(0, [_oword(OPD_AMOAND_W, _gpr(1), _simm(2), _gpr(3))])
    mb.reject("DLC-19.data_rt_non_reg.01", "DLC-19", data,
              ["operand", "category", "rt", "simm", "amo", "fmt0"],
              "data_rt_non_reg")
    data = _bundle(1, [_oword(OPD_SC_W, _gpr(1), _lit(0, 0), _gpr(3)), 0])
    mb.reject("DLC-19.data_rt_non_reg.02", "DLC-19", data,
              ["operand", "category", "rt", "litref", "sc", "fmt1"],
              "data_rt_non_reg")
    data = _bundle(0, [_oword(OPD_PAND, _pred(5), _gpr(2), _pred(3))])
    mb.reject("DLC-19.pred_role_bad.01", "DLC-19", data,
              ["operand", "category", "pred_role", "gpr", "fmt0"],
              "pred_role_bad")
    # legal FPR-free controls incl. st imm data
    data = _bundle(0, [_oword(OPD_ST_W, _simm(5), _gpr(2), _simm(0))])
    mb.accept("CTRL.st_rt_simm.01", None, data,
              ["operand", "category", "st", "simm", "legal", "fmt0"],
              "legal_st_rt_simm")
    data = _bundle(0, [_oword(OPD_LDX_W, _gpr(1), _gpr(2), _gpr(3))])
    mb.accept("CTRL.ldx_gprs.01", None, data,
              ["operand", "category", "ldx", "legal", "fmt0"],
              "legal_ldx_gprs")

    # --- DLC-20: memory offset literal width/range ---
    data = _bundle(4, [_oword(OPD_LD_W, _gpr(1), _gpr(2), _lit(1, 0)), 0, 0])
    mb.reject("DLC-20.offset_litref_width1.01", "DLC-20", data,
              ["operand", "offset", "litref", "width1", "fmt4"],
              "offset_litref_width1")
    data = _bundle(1, [_oword(OPD_LD_W, _gpr(1), _gpr(2), _lit(0, 0)), 2048])
    mb.reject("DLC-20.offset_literal_hi_2048.01", "DLC-20", data,
              ["operand", "offset", "litref", "range", "boundary", "fmt1"],
              "offset_literal_hi_2048")
    data = _bundle(1, [_oword(OPD_LD_W, _gpr(1), _gpr(2), _lit(0, 0)),
                       (-2049) & 0xFFFFFFFF])
    mb.reject("DLC-20.offset_literal_lo_minus2049.01", "DLC-20", data,
              ["operand", "offset", "litref", "range", "boundary", "fmt1"],
              "offset_literal_lo_minus2049")
    for val, tag in ((2047, "hi_2047"), (-2048, "lo_minus2048")):
        data = _bundle(1, [_oword(OPD_LD_W, _gpr(1), _gpr(2), _lit(0, 0)),
                           val & 0xFFFFFFFF])
        mb.accept("CTRL.offset_%s.01" % tag, None, data,
                  ["operand", "offset", "litref", "boundary", "legal"],
                  "legal_offset_boundary")

    # --- DLC-21: CF/trap placement ---
    words = [_oword(OPD_JMP, _simm(0)), _oword(OPD_CALL, _simm(0)), osent]
    mb.reject("DLC-21.cf_multiple.01", "DLC-21",
              _bundle(3, words, grp_mask=0),
              ["cf", "count", "fmt3", "opcode"], "cf_multiple")
    words = [_oword(OPD_JMP, _simm(0)), _oword(OPD_NOP), osent]
    mb.reject("DLC-21.cf_not_last_group.01", "DLC-21",
              _bundle(3, words, grp_mask=(1 << 0)),
              ["cf", "group", "fmt3", "grp"], "cf_not_last_group")
    words = [_oword(OPD_SYSCALL), _oword(OPD_EBREAK), osent]
    mb.reject("DLC-21.trap_multiple.01", "DLC-21",
              _bundle(3, words, grp_mask=0),
              ["trap", "count", "fmt3"], "trap_multiple")
    # legal controls: CF+trap coexist; single CF last; single trap
    words = [_oword(OPD_SYSCALL), _oword(OPD_JMP, _simm(0)), osent]
    mb.accept("CTRL.trap_and_cf_legal.01", None,
              _bundle(3, words, grp_mask=0),
              ["cf", "trap", "legal", "fmt3"], "legal_trap_and_cf")
    words = [_oword(OPD_NOP), _oword(OPD_JMP, _simm(0)), osent]
    mb.accept("CTRL.cf_single_last_legal.01", None,
              _bundle(3, words, grp_mask=(1 << 0)),
              ["cf", "group", "legal", "fmt3"], "legal_cf_last")
    mb.accept("CTRL.trap_single_legal.01", None,
              _bundle(0, [_oword(OPD_SYSCALL)]),
              ["trap", "legal", "fmt0"], "legal_trap_single")

    # --- DLC-22: all-sentinel empty bundle ---
    mb.reject("DLC-22.all_o_sentinel.01", "DLC-22",
              _bundle(0, [osent]), ["sentinel", "empty", "fmt0"],
              "all_o_sentinel")
    mb.reject("DLC-22.all_d_sentinel.01", "DLC-22",
              _bundle(7, [osent, osent, osent, osent, osent,
                          _dword(dsent, dsent), 0]),
              ["sentinel", "empty", "fmt7", "d_slot"], "all_d_sentinel")

    # --- DLC-23: direct branch target width ---
    data = _bundle(4, [_oword(OPD_JMP, _lit(1, 0)), 0, 0])
    mb.reject("DLC-23.jmp_target_width1.01", "DLC-23", data,
              ["cf", "jmp", "target", "litref", "width1", "fmt4"],
              "jmp_target_width1")
    data = _bundle(4, [_oword(OPD_CALL, _lit(1, 0)), 0, 0])
    mb.reject("DLC-23.call_target_width1.01", "DLC-23", data,
              ["cf", "call", "target", "litref", "width1", "fmt4"],
              "call_target_width1")
    # legal controls: width0 targets and indirect jmp
    data = _bundle(1, [_oword(OPD_JMP, _lit(0, 0)), 16])
    mb.accept("CTRL.jmp_width0_legal.01", None, data,
              ["cf", "jmp", "target", "litref", "width0", "legal"],
              "legal_jmp_width0")
    data = _bundle(1, [_oword(OPD_CALL, _lit(0, 0)), 16])
    mb.accept("CTRL.call_width0_legal.01", None, data,
              ["cf", "call", "target", "litref", "width0", "legal"],
              "legal_call_width0")
    data = _bundle(0, [_oword(OPD_JMP, _gpr(1))])
    mb.accept("CTRL.jmp_reg_legal.01", None, data,
              ["cf", "jmp", "indirect", "reg", "legal"], "legal_jmp_reg")
    data = _bundle(0, [_oword(OPD_JMP, _temp(0))])
    mb.accept("CTRL.jmp_temp_legal.01", None, data,
              ["cf", "jmp", "indirect", "temp", "legal"], "legal_jmp_temp")

    # --- positive controls baseline ---
    mb.accept("CTRL.legal_nop.01", None, _bundle(0, [_oword(OPD_NOP)]),
              ["legal", "nop", "fmt0"], "legal_basic")
    mb.accept("CTRL.legal_add.01", None,
              _bundle(0, [_oword(OPD_ADD_D, _gpr(1), _gpr(2), _gpr(3))]),
              ["legal", "alu", "fmt0"], "legal_basic")
    mb.accept("CTRL.legal_sel.01", None,
              _bundle(2, [_oword(OPD_SEL_D, _gpr(1), _gpr(2), _gpr(3)),
                          _xword(1)]),
              ["legal", "sel", "fmt2"], "legal_basic")

    # ------------------------------------------------------------------
    # Multi-violation priority vectors (§4.7)
    # ------------------------------------------------------------------
    # 1 (01 over 02)
    mb.priority("DLC-01", "DLC-02", _raw_header(16, reserved=1),
                ["header", "fmt16", "reserved"], fmt_override=16,
                len_override=0)
    # 2 (02 over 18)
    mb.priority("DLC-02", "DLC-18",
                _bundle(0, [_oword(0xB2)], reserved=1),
                ["header", "reserved", "opcode", "fmt0"])
    # 3 (02 over 06)
    mb.priority("DLC-02", "DLC-06",
                _bundle(0, [_oword(OPD_NOP, pos0=1)], reserved=1),
                ["header", "reserved", "schema", "fmt0"])
    # 4 (17 over 18): slot0 sentinel nonzero, slot1 free
    mb.priority("DLC-17", "DLC-18",
                _bundle(3, [_oword(OM.O_SENTINEL, pos0=1), _oword(0xB2),
                            osent]),
                ["sentinel", "opcode", "fmt3"])
    # 5 (18 over 06): slot0 free, slot1 nop unused byte
    mb.priority("DLC-18", "DLC-06",
                _bundle(3, [_oword(0xB2), _oword(OPD_NOP, pos0=1), osent]),
                ["opcode", "schema", "fmt3"])
    # 6 (17 over 06): slot0 sentinel nonzero, slot1 nop unused byte
    mb.priority("DLC-17", "DLC-06",
                _bundle(3, [_oword(OM.O_SENTINEL, pos0=1),
                            _oword(OPD_NOP, pos0=1), osent]),
                ["sentinel", "schema", "fmt3"])
    # 7 (06 over 11): lr modifier variant with unused pos2 + no X capacity
    mb.priority("DLC-06", "DLC-11",
                _bundle(3, [_oword(MD_LR_W, _gpr(1), _gpr(2), 1),
                            osent, osent]),
                ["schema", "aux", "fmt3"])
    # 8 (11 over 13): fmt7; slot0 adc(2), slot1 guard(1), slot2 adc
    # demand 2 at cursor3 > 4; X byte3 = 0xFF (would be aux high bits DLC13)
    words = [
        _oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
        _oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(3)),
        _oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
        osent, osent, _dword(dsent, dsent),
        _xword(2, 2, 1, 0xFF),
    ]
    mb.priority("DLC-11", "DLC-13", _bundle(7, words),
                ["aux", "x_syllable", "reserved_bits", "fmt7"])
    # 9 (13 over 09): add.c X byte high bits + low val p0
    mb.priority("DLC-13", "DLC-09",
                _bundle(2, [_oword(OPD_ADD_C, _gpr(1), _gpr(2), _gpr(3)),
                            _xword(0x20)]),
                ["aux", "reserved_bits", "carry_cout", "fmt2"])
    # 10 (13 over 16): atomic modifier byte high bits + .so
    mb.priority("DLC-13", "DLC-16",
                _bundle(2, [_oword(MD_AMOAND_W, _gpr(1), _gpr(2), _gpr(3)),
                            _xword(0x0B)]),
                ["aux", "reserved_bits", "modifier", "so", "fmt2"])
    # 11 (13 over 10): atomic modifier byte high bits + .be
    mb.priority("DLC-13", "DLC-10",
                _bundle(2, [_oword(MD_AMOAND_W, _gpr(1), _gpr(2), _gpr(3)),
                            _xword(0x0C)]),
                ["aux", "reserved_bits", "modifier", "be", "fmt2"])
    # 12 (13 over 22): all sentinel + unused X nonzero
    mb.priority("DLC-13", "DLC-22",
                _bundle(7, [osent, osent, osent, osent, osent,
                            _dword(dsent, dsent), _xword(0x01)]),
                ["sentinel", "x_syllable", "fmt7"])
    # 13 (19 over 03): base role LITREF width0 bad idx -> 19 before resolve
    mb.priority("DLC-19", "DLC-03",
                _bundle(1, [_oword(OPD_LD_W, _gpr(1), _lit(0, 1), _simm(0)),
                            0]),
                ["operand", "category", "litref", "fmt1"])
    # 14 (19 over 04): base role LITREF width1 odd idx
    mb.priority("DLC-19", "DLC-04",
                _bundle(1, [_oword(OPD_LD_W, _gpr(1), _lit(1, 1), _simm(0)),
                            0]),
                ["operand", "category", "litref", "fmt1"])
    # 15 (19 over 07): cmp pd GPR (category checked before pd rule)
    mb.priority("DLC-19", "DLC-07",
                _bundle(0, [_oword(OPD_CMP_D, _gpr(1), _gpr(1), _gpr(2))]),
                ["operand", "category", "cmp", "pd", "fmt0"])
    # 16 (19 over 08): pand pd GPR
    mb.priority("DLC-19", "DLC-08",
                _bundle(0, [_oword(OPD_PAND, _gpr(1), _pred(2), _pred(3))]),
                ["operand", "category", "pred_logic", "fmt0"])
    # 17 (03 over 13): ra LITREF width0 idx3>=nL2, rb would conflict
    mb.priority("DLC-03", "DLC-13",
                _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _lit(0, 3), _lit(1, 0)),
                            0, 0]),
                ["litref", "role_conflict", "fmt4"])
    # 18 (04 over 13): ra LITREF width1 odd, rb would conflict
    mb.priority("DLC-04", "DLC-13",
                _bundle(4, [_oword(OPD_ADD_D, _gpr(1), _lit(1, 1), _lit(1, 0)),
                            0, 0]),
                ["litref", "role_conflict", "fmt4"])
    # 19 (03 over 20): offset LITREF width0 bad idx + out-of-range L value
    mb.priority("DLC-03", "DLC-20",
                _bundle(1, [_oword(OPD_LD_W, _gpr(1), _gpr(2), _lit(0, 1)),
                            9999]),
                ["litref", "offset", "fmt1"])
    # 20 (04 over 20): offset LITREF width1 odd -> 04 before width check
    mb.priority("DLC-04", "DLC-20",
                _bundle(4, [_oword(OPD_LD_W, _gpr(1), _gpr(2), _lit(1, 1)),
                            0, 0]),
                ["litref", "offset", "fmt4"])
    # 21 (04 over 23): jmp target LITREF width1 odd
    mb.priority("DLC-04", "DLC-23",
                _bundle(4, [_oword(OPD_JMP, _lit(1, 1)), 0, 0]),
                ["litref", "cf", "target", "fmt4"])
    # 22 (03 over 23): jmp target LITREF width0 bad idx
    mb.priority("DLC-03", "DLC-23",
                _bundle(1, [_oword(OPD_JMP, _lit(0, 1)), 0]),
                ["litref", "cf", "target", "fmt1"])
    # 23 (22 over 12): all sentinel + grp_mask bit
    mb.priority("DLC-22", "DLC-12",
                _bundle(0, [osent], grp_mask=(1 << 0)),
                ["sentinel", "grp", "fmt0"])
    # 24 (12 over 21): two CF ops + bad grp_mask trailing hole
    words = [_oword(OPD_JMP, _simm(0)), _oword(OPD_CALL, _simm(0)), osent]
    mb.priority("DLC-12", "DLC-21",
                _bundle(3, words, grp_mask=(1 << 1)),
                ["grp", "cf", "fmt3"])
    # 25 (17 over 12): sentinel nonzero + grp_mask bit
    mb.priority("DLC-17", "DLC-12",
                _bundle(0, [_oword(OM.O_SENTINEL, pos0=1)], grp_mask=(1 << 0)),
                ["sentinel", "grp", "fmt0"])
    # 26 (14 over 17): D H0 reserved, H1 sentinel nonzero
    mb.priority("DLC-14", "DLC-17",
                _fmt7_d(_dhalf(10, 0, 0, 0, 0), _dhalf(9, 1, 0, 0, 0)),
                ["d_syllable", "sentinel", "reserved", "fmt7"])
    # 27 (17 over 14): D H0 sentinel nonzero, H1 reserved
    mb.priority("DLC-17", "DLC-14",
                _fmt7_d(_dhalf(9, 1, 0, 0, 0), _dhalf(10, 0, 0, 0, 0)),
                ["d_syllable", "sentinel", "reserved", "fmt7"])
    # 28 (18 over 14): O slot0 free, D H0 reserved
    mb.priority("DLC-18", "DLC-14",
                _bundle(7, [_oword(0xB2), osent, osent, osent, osent,
                            _dword(_dhalf(10, 0, 0, 0, 0), dsent), 0]),
                ["opcode", "d_syllable", "fmt7"])
    # 29 (06 over 16): lr modifier variant unused pos2 + X .so
    mb.priority("DLC-06", "DLC-16",
                _bundle(2, [_oword(MD_LR_W, _gpr(1), _gpr(2), 1),
                            _xword(0x03)]),
                ["schema", "modifier", "so", "fmt2"])
    # 30 (11 over 06): adc overflow on fmt3, slot1 nop unused byte
    mb.priority("DLC-11", "DLC-06",
                _bundle(3, [_oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
                            _oword(OPD_NOP, pos0=1), osent]),
                ["aux", "schema", "fmt3"])
    # 31 (11 over 19): adc overflow + bad operand category on same slot
    mb.priority("DLC-11", "DLC-19",
                _bundle(3, [_oword(OPD_ADC, _fpr(1), _gpr(2), _gpr(3)),
                            osent, osent]),
                ["aux", "operand", "fmt3"])
    # 32 (11 over 09): fmt7 adc overflow at slot2, byte3=0 (cout p0)
    words = [
        _oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
        _oword(GD_ADD_D, _gpr(1), _gpr(2), _gpr(3)),
        _oword(OPD_ADC, _gpr(1), _gpr(2), _gpr(3)),
        osent, osent, _dword(dsent, dsent),
        _xword(2, 2, 1, 0),
    ]
    mb.priority("DLC-11", "DLC-09", _bundle(7, words),
                ["aux", "carry_cout", "fmt7"])
    # 33 (16 over 10): atomic .be.so (ord=3 checked first)
    mb.priority("DLC-16", "DLC-10",
                _bundle(2, [_oword(MD_AMOAND_W, _gpr(1), _gpr(2), _gpr(3)),
                            _xword(0x07)]),
                ["aux", "modifier", "so", "be", "fmt2"])
    # 34 (06 over 13): not guard variant unused pos2 + guard high bits
    mb.priority("DLC-06", "DLC-13",
                _bundle(2, [_oword(GD_NOT, _gpr(1), _gpr(2), 1),
                            _xword(0x20)]),
                ["schema", "aux", "reserved_bits", "fmt2"])

    # sort and validate unique case_id
    seen = set()
    for r in mb.records:
        cid = r["case_id"]
        if cid in seen:
            raise AssertionError("duplicate case_id %s" % cid)
        seen.add(cid)
    mb.records.sort(key=lambda r: r["case_id"])
    return mb.records


def check_coverage(records):
    present = set()
    for r in records:
        if r.get("subcondition"):
            present.add((r.get("rule_id"), r.get("subcondition")))
    missing = [p for p in SPEC_MAT.all_required() if p not in present]
    return missing


def render_jsonl(records):
    lines = [json.dumps(r, sort_keys=True, separators=(",", ":"))
             for r in records]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stdout", action="store_true")
    args = ap.parse_args(argv)
    records = build_matrix()
    missing = check_coverage(records)
    if missing:
        sys.stderr.write("DLC matrix coverage missing: %r\n" % (missing,))
        return 1
    text = render_jsonl(records)
    if args.stdout:
        sys.stdout.write(text)
        return 0
    if args.check:
        if not os.path.exists(OUT_PATH):
            sys.stderr.write("missing %s\n" % OUT_PATH)
            return 1
        with open(OUT_PATH, "r") as f:
            got = f.read()
        if got != text:
            sys.stderr.write("DLC matrix drift: %s\n" % OUT_PATH)
            return 1
        print("nwisa_dlc_matrix OK cases=%d" % len(records))
        return 0
    with open(OUT_PATH, "w") as f:
        f.write(text)
    print("wrote %s cases=%d" % (OUT_PATH, len(records)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
