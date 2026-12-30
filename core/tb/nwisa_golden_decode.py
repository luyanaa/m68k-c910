#!/usr/bin/env python3
"""Golden DBR/COR generator for the frozen NWISA decoder contract §4.8.

Wraps the immutable authority core/nwisa/dec/decoder.py for legality (exact
rule_id) and reconstructs the DBR + per-real-op COR records from the same
accepted bundle bytes using the frozen opmodel tables (read-only).

This is used by the D1 golden emitter / corpus generator; D3 RTL is diffed
against its output field-by-field by core/tb/nwisa_compare.py.

COR operand assumptions explicitly documented in P2D-D1-REPORT gap register:
  * imm_w: 1 for SIMM / LITREF width=0, 2 for LITREF width=1, 0 non-imm
  * idx:   0 for SIMM/LITREF (register index only for GPR/TEMP/PRED)
  * D-half opnd order [dst, B, C] (not: [dst, B])
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(_HERE)
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.dec import decoder as DEC                          # noqa: E402
from nwisa.enc import opmodel as OM                            # noqa: E402
from nwisa.enc.opmodel import (HEADER_FIELDS, O_WORD_FIELDS,   # noqa: E402
                               D_HALF_FIELDS)

MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1

CAT_COR = {"GPR": 0, "TEMP": 1, "PRED": 2, "SIMM": 3, "LITREF": 4,
           "FPR": 5}


def _get_bits(fields, name, word):
    f = fields[name]
    mask = (1 << f["width"]) - 1
    return (word >> f["lo"]) & mask


def _zero_opnd():
    return {"cat": 0, "idx": 0, "imm": 0, "imm_w": 0}


def _pad_opnds(opnds):
    out = list(opnds)
    while len(out) < 3:
        out.append(_zero_opnd())
    if len(out) != 3:
        raise AssertionError("COR opnd count %d > 3" % len(out))
    return out


def _resolve_litref(l_words, byte):
    info = OM.a6_decode_byte(byte)
    width = info["width"]
    idx = info["index"]
    if width == 0:
        raw = l_words[idx] & MASK32
        val = raw - (1 << 32) if raw & 0x80000000 else raw
        return val & MASK64, 1
    raw64 = (l_words[idx] | (l_words[idx + 1] << 32)) & MASK64
    return raw64, 2


def _d_opnd_from_field(val, is_imm):
    if is_imm:
        return {"cat": CAT_COR["SIMM"], "idx": 0,
                "imm": int(val) & MASK64, "imm_w": 1}
    return {"cat": CAT_COR["GPR"], "idx": int(val), "imm": 0, "imm_w": 0}


def _build_cor(data):
    header = int.from_bytes(data[0:4], "little")
    fmt = _get_bits(HEADER_FIELDS, "fmt", header)
    fmt_obj = OM.FORMAT_BY_ID[fmt]
    payload_slots = fmt_obj["payload_slots"]
    slot_words = []
    off = 4
    for _i in range(payload_slots):
        slot_words.append(int.from_bytes(data[off:off + 4], "little"))
        off += 4
    kinds = fmt_obj["slots"]
    x_bytes = []
    l_words = []
    for kind, word in zip(kinds, slot_words):
        if kind == "X":
            x_bytes.extend(word.to_bytes(4, "little"))
        elif kind == "L":
            l_words.append(word)

    aux_cursor = 0
    cor = []
    for slot_index, (kind, word) in enumerate(zip(kinds, slot_words)):
        if kind == "O":
            opcode = _get_bits(O_WORD_FIELDS, "opcode", word)
            opA = _get_bits(O_WORD_FIELDS, "opA", word)
            opB = _get_bits(O_WORD_FIELDS, "opB", word)
            opC = _get_bits(O_WORD_FIELDS, "opC", word)
            if opcode == OM.O_SENTINEL:
                continue
            entry = OM.OPCODE_BY_CODE[opcode]
            model = OM.get_model(entry)
            bytes3 = [opA, opB, opC]
            aux_record = {}
            for fld in model.aux_fields:
                name = fld["name"]
                bits = fld["bits"]
                byte = x_bytes[aux_cursor]
                aux_cursor += 1
                aux_record[name] = byte & ((1 << bits) - 1)

            guard_vld = 0
            guard_pred = 0
            be = 0
            ordv = 0
            aux_pq = 0
            aux_cout = 0
            aux_cin = 0
            if model.range == OM.RANGE_GUARD:
                guard_vld = 1
                guard_pred = aux_record.get("guard_predicate", 0)
            if model.range == OM.RANGE_MODIFIER:
                modval = aux_record.get("modifier", 0)
                be = (modval >> 2) & 1
                ordv = modval & 0x3
            aux_pq = aux_record.get("sel_pq", 0)
            aux_cout = aux_record.get("carry_cout", 0)
            aux_cin = aux_record.get("carry_cin", 0)

            opnds = []
            for fdesc in model.fields:
                pos = fdesc["pos"]
                byte = bytes3[pos]
                dec = OM.a6_decode_byte(byte)
                cat = dec["category"]
                if cat == "LITREF":
                    imm, imm_w = _resolve_litref(l_words, byte)
                    opnds.append({"cat": CAT_COR["LITREF"], "idx": 0,
                                  "imm": imm, "imm_w": imm_w})
                elif cat == "SIMM":
                    opnds.append({"cat": CAT_COR["SIMM"], "idx": 0,
                                  "imm": int(dec["value"]) & MASK64,
                                  "imm_w": 1})
                elif cat in ("GPR", "TEMP", "PRED"):
                    opnds.append({"cat": CAT_COR[cat],
                                  "idx": dec["index"] & 0x3F,
                                  "imm": 0, "imm_w": 0})
                else:
                    # Accepted decode cannot carry FPR; defensive error.
                    raise AssertionError("unexpected accepted category %r"
                                         % (cat,))
            cor.append({
                "form": 0,
                "opcode": opcode,
                "d_func": 0,
                "d_size": 0,
                "fault_slot": len(cor),
                "guard_vld": guard_vld,
                "guard_pred": guard_pred,
                "be": be,
                "ord": ordv,
                "opnd": _pad_opnds(opnds),
                "aux_pq": aux_pq,
                "aux_cout": aux_cout,
                "aux_cin": aux_cin,
            })
        elif kind == "D":
            h0 = (word >> DEC.D_H0_SHIFT) & 0xFFFF
            h1 = (word >> DEC.D_H1_SHIFT) & 0xFFFF
            for half in (h0, h1):
                f = OM.decode_d_half(half)
                opcode = f["opcode"]
                if opcode == OM.D_SENTINEL:
                    continue
                if opcode in OM.D_RESERVED or \
                        opcode not in OM.D_FUNC_NAME_BY_CODE:
                    raise AssertionError("accepted reserved D opcode %d"
                                         % opcode)
                name = OM.D_FUNC_NAME_BY_CODE[opcode]
                flags = f["flags"]
                d_size = 1 if (flags & (1 << OM.D_FLAG_SIZE_BIT)) else 0
                b_imm = bool(flags & (1 << OM.D_FLAG_B_BIT))
                c_imm = bool(flags & (1 << OM.D_FLAG_C_BIT))
                A, B, C = f["A"], f["B"], f["C"]
                opnds = [{"cat": CAT_COR["GPR"], "idx": A,
                          "imm": 0, "imm_w": 0},
                         _d_opnd_from_field(B, b_imm)]
                if name != "not":
                    opnds.append(_d_opnd_from_field(C, c_imm))
                cor.append({
                    "form": 1,
                    "opcode": 0,
                    "d_func": opcode,
                    "d_size": d_size,
                    "fault_slot": len(cor),
                    "guard_vld": 0,
                    "guard_pred": 0,
                    "be": 0,
                    "ord": 0,
                    "opnd": _pad_opnds(opnds),
                    "aux_pq": 0,
                    "aux_cout": 0,
                    "aux_cin": 0,
                })
    return cor


def _dlc_num(rule_id):
    if rule_id and rule_id.startswith("DLC-"):
        try:
            return int(rule_id.split("-")[1])
        except ValueError:
            return 0
    return 0


def golden_decode(data, pc=0, len_bytes=None):
    """Run immutable decoder.py and return expected decode row.

    Returns dict:
      accept (bool), rule_id (str|null), expected_exception_class,
      decode: DBR dict with COR list (or placeholder fields for reject).
    """
    if isinstance(data, str):
        data = bytes.fromhex(data)
    data = bytes(data)
    header = int.from_bytes(data[:4], "little") if len(data) >= 4 else 0
    fmt = _get_bits(HEADER_FIELDS, "fmt", header) if len(data) >= 4 else 0
    try:
        bundle_ir = DEC.decode_bundle(data)
    except DEC.DecodeError as e:
        rule = e.rule_id
        if rule == "DLC-01":
            dbr_len = 0
        elif len_bytes is not None:
            dbr_len = int(len_bytes)
        else:
            dbr_len = len(data)
        dbr = {
            "bundle_pc": int(pc),
            "len_bytes": dbr_len,
            "fmt": fmt,
            "illegal": 1,
            "dlc_rule": _dlc_num(rule),
            "fetch_exc_vld": 0,
            "fetch_exc_class": 0,
            "real_op_count": 0,
            "cor": [],
        }
        return {
            "accept": False,
            "rule_id": rule,
            "expected_exception_class": "ILLEGAL",
            "decode": dbr,
        }
    cor = _build_cor(data)
    real_ops = sum(len(g.get("ops", [])) for g in bundle_ir["groups"])
    if len(cor) != real_ops:
        raise AssertionError("COR count %d != decoder IR real ops %d"
                             % (len(cor), real_ops))
    dbr = {
        "bundle_pc": int(pc),
        "len_bytes": int(len_bytes) if len_bytes is not None else len(data),
        "fmt": fmt,
        "illegal": 0,
        "dlc_rule": 0,
        "fetch_exc_vld": 0,
        "fetch_exc_class": 0,
        "real_op_count": real_ops,
        "cor": cor,
    }
    return {
        "accept": True,
        "rule_id": None,
        "expected_exception_class": "NONE",
        "decode": dbr,
        "bundle_ir": bundle_ir,
        "raw_len": len(data),
    }


def selfcheck():
    # fmt0 nop bundle: header fmt=0 -> 0x00, O word opcode=nop (find 0x0?).
    # Find nop opcode from opmodel table to avoid hard-coding.
    nop_entry = None
    for e in OM.OPCODE_TABLE:
        if e["range"] == "base" and e["mnemonic"] == "nop":
            nop_entry = e
            break
    if nop_entry is None:
        raise AssertionError("nop opcode missing")
    header = OM.pack_bits(OM.HEADER_FIELDS,
                          {"fmt": 0, "grp_mask": 0, "reserved": 0})
    w = OM.pack_bits(OM.O_WORD_FIELDS,
                     {"opcode": nop_entry["opcode"], "opA": 0, "opB": 0,
                      "opC": 0})
    blob = header.to_bytes(4, "little") + w.to_bytes(4, "little")
    r = golden_decode(blob, pc=0x80000000)
    if not r["accept"] or r["decode"]["real_op_count"] != 1:
        raise AssertionError("nop golden decode selfcheck failed")
    if r["decode"]["cor"][0]["opcode"] != nop_entry["opcode"]:
        raise AssertionError("nop COR opcode mismatch")
    print("nwisa_golden_decode OK nop_fmt0 fmt=%d len=%d"
          % (r["decode"]["fmt"], r["decode"]["len_bytes"]))
    return True


if __name__ == "__main__":
    if "--selfcheck" in sys.argv[1:] or len(sys.argv) == 1:
        selfcheck()
        sys.exit(0)
    sys.stderr.write("usage: nwisa_golden_decode.py [--selfcheck]\n")
    sys.exit(2)
