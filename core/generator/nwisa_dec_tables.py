#!/usr/bin/env python3
"""RTL decode-table generator for the frozen NWISA decoder contract.

Consumes the immutable software golden table snapshot
``core/nwisa/dec/golden_decode_tables.json`` (read-only) and emits one
Verilog-2001 include fragment with deterministic pure lookup functions and
constants for the D3 decoder RTL:

    core/generated/nwisa_dec_tables.vh

The generated file is byte-deterministic: no timestamps, no absolute paths,
fixed ordering (table row order / sorted symbolic ids), LF line endings.
``--check`` regenerates in memory and compares against the committed file
byte-for-byte (exit 0 match, exit 1 mismatch/missing).

Table organization (all lookup functions are Verilog-2001 functions intended
to be `include`d once inside the D3 decode module):

  Section 0  schema/spec identity + layout macros (header/O-word/D-half)
  Section 1  symbolic ids: operand categories, schema roles, families,
             opcode mnemonics, D-function names, aux-field names, ranges
  Section 2  format layout tables (fmt 0..15):
             nwisa_fmt_valid / payload_slots / nO / nD / nX / nL /
             len_bytes / bundle_bits / max_ops / aux_bytes_capacity /
             literal_words_capacity / slot_code(fmt,slot) /
             slot_bit_lo(slot)
  Section 3  opcode table (opcode 0..255):
             nwisa_op_range / is_alloc / mnemonic_id / family_id /
             size_id / cond_id / aux_bytes / operand_bytes /
             aux_count / aux_field_id(op,idx) /
             schema_role(op,pos) / schema_allowed(op,pos) /
             is_sentinel / is_free
  Section 4  Scheme-A6 operand byte decode (byte 0..255):
             nwisa_a6_cat / a6_index / a6_lit_width / a6_simm_raw /
             a6_simm_value (signed 6-bit)
  Section 5  D-half opcode table (code 0..15):
             nwisa_d_kind / nwisa_d_func_valid / nwisa_d_mnemonic_id
  Section 6  aux-field metadata (by aux field id) + DLC constants:
             dlc ids/classes, capacity limits, sentinels, D imm domain,
             imm12 / signed32 domain, temp window.

Usage:
    python3 core/generator/nwisa_dec_tables.py
    python3 core/generator/nwisa_dec_tables.py --check
    python3 core/generator/nwisa_dec_tables.py --stdout
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(_HERE)                       # .../core
_ROOT = os.path.dirname(_CORE)
JSON_PATH = os.path.join(_CORE, "nwisa", "dec", "golden_decode_tables.json")
OUT_PATH = os.path.join(_CORE, "generated", "nwisa_dec_tables.vh")

SCHEMA_VERSION = "nwisa-rtl-dec-tables-1"

# Fixed symbolic id maps (documented; referenced by generated `define macros).
CAT_IDS = {
    "GPR": 0,        # matches COR operand cat encoding
    "TEMP": 1,
    "PRED": 2,
    "SIMM": 3,
    "LITREF": 4,
    "FPR": 5,        # v1 illegal in all roles
}
ROLE_IDS = {
    "rd": 1, "ra": 2, "rb": 3, "rt": 4, "base": 5, "index": 6,
    "offset": 7, "target": 8, "pd": 9, "pa": 10, "pb": 11,
}
SIZE_IDS = {
    None: 0, "b": 1, "bu": 2, "h": 3, "hu": 4, "w": 5, "wu": 6, "d": 7,
}
# Contract §6.8 condition encoding (attributes[3:0]); none = 15.
COND_IDS = {
    None: 15, "eq": 0, "ne": 1, "lt": 2, "ge": 3, "ltu": 4, "geu": 5,
    "le": 6, "gt": 7, "leu": 8, "gtu": 9,
}
RANGE_IDS = {
    "base": 0, "guard_variant": 1, "modifier_variant": 2,
    "sentinel_o": 3, "free_reserved": 4,
}
# 0=invalid, 1=O, 2=D, 3=X, 4=L (2-bit kind + valid encoded in 3 bits).
SLOT_CODE = {"O": 1, "D": 2, "X": 3, "L": 4}
D_KIND_IDS = {"function": 0, "sentinel": 1, "reserved": 2}


def load_tables():
    with open(JSON_PATH, "r") as f:
        raw = f.read()
    return json.loads(raw), hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _hex(width, value):
    return "%d'h%x" % (width, value & ((1 << width) - 1))


def _emit_case_func(lines, ret_width, name, arg_decls, cases, default=0):
    """Emit a Verilog-2001 combinational lookup function."""
    lines.append("function [%d:0] %s;" % (ret_width - 1, name))
    for decl in arg_decls:
        lines.append("  input %s;" % decl)
    lines.append("  begin")
    case_expr = arg_decls[-1].split()[-1]
    lines.append("    case (%s)" % case_expr)
    for label, val in cases:
        lines.append("      %s: %s = %s;" % (label, name, _hex(ret_width, val)))
    lines.append("      default: %s = %s;" % (name, _hex(ret_width, default)))
    lines.append("    endcase")
    lines.append("  end")
    lines.append("endfunction")
    lines.append("")


def _fmt_label(fmt):
    return "4'h%x" % fmt


def _byte_label(byte):
    return "8'h%02x" % byte


def render(tables, json_sha):
    lines = []
    add = lines.append

    add("// GENERATED FILE - do not edit.")
    add("// Generator: core/generator/nwisa_dec_tables.py")
    add("// Source:    core/nwisa/dec/golden_decode_tables.json")
    add("// Source SHA-256: %s" % json_sha)
    add("// Schema: %s" % SCHEMA_VERSION)
    add("// Golden schema: %s" % tables["schema_version"])
    add("// Spec version:  %s" % tables["spec_version"])
    add("//")
    add("// Verilog-2001 include fragment: `include this file once inside the D3")
    add("// decode module.  All tables are pure combinational case functions plus")
    add("// `define constants; no SystemVerilog constructs, no arrays, no memories.")
    add("// No timestamp/path/random content: byte-identical on regeneration.")
    add("`ifndef NWISA_DEC_TABLES_VH")
    add("`define NWISA_DEC_TABLES_VH")
    add("")

    # ------------------------------------------------------------------
    # Section 0: layouts
    # ------------------------------------------------------------------
    add("// ---- Section 0: layouts (bit positions, LSB-first) ----")
    for layout_name, jkey, hdr in (
            ("HDR", "header_layout", "header"),
            ("OWORD", "o_word_layout", "O syllable word"),
            ("DHALF", "d_half_layout", "D half word")):
        add("// %s" % hdr)
        for fname, desc in tables[jkey].items():
            up = fname.upper()
            add("`define NWISA_%s_%s_LO %d" % (layout_name, up, desc["lo"]))
            add("`define NWISA_%s_%s_HI %d" % (layout_name, up, desc["hi"]))
            add("`define NWISA_%s_%s_W %d" % (layout_name, up, desc["width"]))
        add("")
    add("`define NWISA_HEADER_W 32")
    add("`define NWISA_D_SYLLABLE_W 32")
    add("`define NWISA_D_H0_SEL 1  // H0 = bits[31:16] program-order first/low")
    add("`define NWISA_D_H1_SEL 0  // H1 = bits[15:0] program-order second/high")
    add("`define NWISA_SLOT_W 32")
    add("")

    # Section 1: symbolic ids
    add("// ---- Section 1: symbolic ids ----")
    add("// Operand category / COR cat encoding (also A6 category code):")
    for name in sorted(CAT_IDS, key=lambda n: CAT_IDS[n]):
        add("`define NWISA_CAT_%-8s %d" % (name, CAT_IDS[name]))
    add("`define NWISA_CAT_ALLOWED_W 6")
    add("// Schema role ids (0 = unused/absent byte position):")
    add("`define NWISA_ROLE_NONE 0")
    for name in sorted(ROLE_IDS, key=lambda n: ROLE_IDS[n]):
        add("`define NWISA_ROLE_%-8s %d" % (name, ROLE_IDS[name]))
    add("// Opcode size ids:")
    for name in sorted(SIZE_IDS, key=lambda n: SIZE_IDS[n]):
        nm = "NONE" if name is None else name.upper()
        add("`define NWISA_SIZE_%-4s %d" % (nm, SIZE_IDS[name]))
    add("// Opcode condition ids (contract §6.8; NONE=15):")
    for name in sorted(COND_IDS, key=lambda n: COND_IDS[n]):
        nm = "NONE" if name is None else name.upper()
        add("`define NWISA_COND_%-4s %d" % (nm, COND_IDS[name]))
    add("// Opcode range ids:")
    for name in sorted(RANGE_IDS, key=lambda n: RANGE_IDS[n]):
        add("`define NWISA_RANGE_%-16s %d" % (name.upper(), RANGE_IDS[name]))
    add("// Format slot codes (3-bit {valid,kind}):")
    add("`define NWISA_SLOT_INVALID 0")
    for name in ("O", "D", "X", "L"):
        add("`define NWISA_SLOT_%s %d" % (name, SLOT_CODE[name]))
    add("")

    # mnemonics
    mnemonics = sorted(set(e["mnemonic"] for e in tables["opcode_table_256"]
                           if e["mnemonic"] is not None))
    mnemonic_ids = {m: i + 1 for i, m in enumerate(mnemonics)}
    add("// Opcode mnemonic ids (0 = unallocated/none):")
    for m in mnemonics:
        macro = m.upper().replace(".", "_")
        add("`define NWISA_MN_%-12s %d" % (macro, mnemonic_ids[m]))
    add("`define NWISA_MN_NONE 0")
    add("")
    families = sorted(set(e["family"] for e in tables["opcode_table_256"]
                          if e["family"] is not None))
    family_ids = {f: i + 1 for i, f in enumerate(families)}
    add("// Opcode family ids (0 = none):")
    for f in families:
        add("`define NWISA_FAM_%-12s %d" % (f, family_ids[f]))
    add("`define NWISA_FAM_NONE 0")
    add("")
    # D function mnemonics (codes 0..8)
    add("// D-half function codes (D opcode field value):")
    for rec in tables["d_opcode_table"]:
        if rec["kind"] == "function":
            add("`define NWISA_DFUNC_%-6s %d" % (rec["mnemonic"].upper(),
                                                rec["opcode"]))
    add("`define NWISA_DSENTINEL_CODE %d"
        % tables["sentinels"]["d_half"]["opcode"])
    add("`define NWISA_OSENTINEL_CODE 8'h%02x"
        % tables["sentinels"]["o_slot"]["opcode"])
    add("")
    add("// D-half opcode kinds:")
    for name in sorted(D_KIND_IDS, key=lambda n: D_KIND_IDS[n]):
        add("`define NWISA_DKIND_%-8s %d" % (name.upper(), D_KIND_IDS[name]))
    add("")

    # aux field ids
    aux_names = sorted(tables["aux_field_bits"].keys())
    aux_ids = {n: i + 1 for i, n in enumerate(aux_names)}
    add("// Aux field ids (0 = none):")
    for n in aux_names:
        add("`define NWISA_AUX_%-14s %d" % (n.upper(), aux_ids[n]))
    add("`define NWISA_AUX_NONE 0")
    add("// Aux field bit widths / max count:")
    for n in aux_names:
        info = tables["aux_field_bits"][n]
        add("`define NWISA_AUX_%s_W %d" % (n.upper(), info["bits"]))
        add("`define NWISA_AUX_%s_BYTES %d" % (n.upper(), info["byte_width"]))
    add("`define NWISA_AUX_FIELD_COUNT %d" % len(aux_names))
    add("`define NWISA_AUX_MAX_BYTES_PER_OP 2")
    add("")

    # ------------------------------------------------------------------
    # Section 2: formats
    # ------------------------------------------------------------------
    add("// ---- Section 2: format layout tables (fmt 0..15) ----")
    formats = {f["fmt"]: f for f in tables["formats"]}
    fmt_cases = {}
    field_map = [
        # (func name, width, extraction)
        ("nwisa_fmt_valid", 1, lambda f: 1),
        ("nwisa_fmt_payload_slots", 4, lambda f: f["payload_slots"]),
        ("nwisa_fmt_nO", 4, lambda f: f["nO"]),
        ("nwisa_fmt_nD", 4, lambda f: f["nD"]),
        ("nwisa_fmt_nX", 4, lambda f: f["nX"]),
        ("nwisa_fmt_nL", 4, lambda f: f["nL"]),
        ("nwisa_fmt_len_bytes", 7, lambda f: 4 + 4 * f["payload_slots"]),
        ("nwisa_fmt_bundle_bits", 10, lambda f: f["bundle_bits"]),
        ("nwisa_fmt_max_ops", 4, lambda f: f["max_ops"]),
        ("nwisa_fmt_aux_bytes_capacity", 4,
         lambda f: f["aux_bytes_capacity"]),
        ("nwisa_fmt_literal_words_capacity", 3,
         lambda f: f["literal_words_capacity"]),
    ]
    for name, width, fn in field_map:
        cases = [(_fmt_label(fmt), fn(formats[fmt]))
                 for fmt in sorted(formats)]
        _emit_case_func(lines, width, name, ["[3:0] fmt"], cases, default=0)
    # slot_code(fmt, slot)
    slot_cases = []
    for fmt in sorted(formats):
        slots = formats[fmt]["slots"]
        for idx, kind in enumerate(slots):
            slot_cases.append(("8'h%02x" % ((fmt << 4) | idx),
                               SLOT_CODE[kind]))
    lines.append("function [2:0] nwisa_fmt_slot_code;")
    lines.append("  input [3:0] fmt;")
    lines.append("  input [3:0] slot;")
    lines.append("  begin")
    lines.append("    case ({fmt, slot})")
    for label, val in slot_cases:
        lines.append("      %s: nwisa_fmt_slot_code = %s;"
                     % (label, _hex(3, val)))
    lines.append("      default: nwisa_fmt_slot_code = %s;"
                 % _hex(3, 0))
    lines.append("    endcase")
    lines.append("  end")
    lines.append("endfunction")
    lines.append("")
    lines.append("// Slot bit offset = header(32) + 32*slot (slot 0..14).")
    lines.append("function [9:0] nwisa_slot_bit_lo;")
    lines.append("  input [3:0] slot;")
    lines.append("  begin")
    lines.append("    nwisa_slot_bit_lo = 10'd32 + ({6'd0, slot} << 5);")
    lines.append("  end")
    lines.append("endfunction")
    lines.append("")

    # ------------------------------------------------------------------
    # Section 3: opcode table 256
    # ------------------------------------------------------------------
    add("// ---- Section 3: opcode table (opcode 0..255) ----")
    ops = {e["opcode"]: e for e in tables["opcode_table_256"]}
    if len(ops) != 256:
        raise AssertionError("opcode_table_256 must cover 0..255")

    def emit_op_func(name, width, extractor, default=0):
        cases = [(_byte_label(op), extractor(ops[op]))
                 for op in sorted(ops)]
        _emit_case_func(lines, width, name, ["[7:0] opcode"], cases,
                        default=default)

    emit_op_func("nwisa_op_range", 3,
                 lambda e: RANGE_IDS[e["range"]], default=5)
    emit_op_func("nwisa_op_is_alloc", 1,
                 lambda e: 0 if e["range"] == "free_reserved" else 1)
    emit_op_func("nwisa_op_is_real", 1,
                 lambda e: 1 if e["range"] in
                 ("base", "guard_variant", "modifier_variant") else 0)
    emit_op_func("nwisa_op_is_sentinel", 1,
                 lambda e: 1 if e["sentinel"] else 0)
    emit_op_func("nwisa_op_is_free", 1,
                 lambda e: 1 if e["range"] == "free_reserved" else 0)
    emit_op_func("nwisa_op_mnemonic_id", 7,
                 lambda e: (mnemonic_ids[e["mnemonic"]]
                            if e["mnemonic"] is not None else 0))
    emit_op_func("nwisa_op_family_id", 5,
                 lambda e: (family_ids[e["family"]]
                            if e["family"] is not None else 0))
    emit_op_func("nwisa_op_size_id", 3,
                 lambda e: SIZE_IDS[e["size"]])
    emit_op_func("nwisa_op_cond_id", 4,
                 lambda e: COND_IDS[e["cond"]], default=15)
    emit_op_func("nwisa_op_aux_bytes", 4, lambda e: e["aux_bytes"])
    emit_op_func("nwisa_op_operand_bytes", 2,
                 lambda e: e["o_operand_bytes"])
    emit_op_func("nwisa_op_aux_count", 2,
                 lambda e: len(e["aux_fields"]))

    # aux_field_id(opcode, aux_index)
    af_cases = []
    for op in sorted(ops):
        for idx, fld in enumerate(ops[op]["aux_fields"]):
            af_cases.append(("10'h%03x" % ((op << 2) | idx),
                             aux_ids[fld["name"]]))
    lines.append("function [2:0] nwisa_op_aux_field_id;")
    lines.append("  input [7:0] opcode;")
    lines.append("  input [1:0] aux_index;")
    lines.append("  begin")
    lines.append("    case ({opcode, aux_index})")
    for label, val in af_cases:
        lines.append("      %s: nwisa_op_aux_field_id = %s;"
                     % (label, _hex(3, val)))
    lines.append("      default: nwisa_op_aux_field_id = %s;"
                 % _hex(3, 0))
    lines.append("    endcase")
    lines.append("  end")
    lines.append("endfunction")
    lines.append("")

    # schema_role(opcode, pos 0..2) / schema_allowed mask
    role_cases = []
    allowed_cases = []
    for op in sorted(ops):
        schema = ops[op]["o_operand_schema"]
        for pos in range(3):
            rec = schema[pos] if pos < len(schema) else None
            if rec is None:
                role = 0
                mask = 0
            else:
                role = ROLE_IDS[rec["role"]]
                mask = 0
                for cat in rec["allowed_categories"]:
                    mask |= (1 << CAT_IDS[cat])
            key = "10'h%03x" % ((op << 2) | pos)
            role_cases.append((key, role))
            allowed_cases.append((key, mask))
    for name, width, pairs in (
            ("nwisa_op_schema_role", 4, role_cases),
            ("nwisa_op_schema_allowed", 6, allowed_cases)):
        lines.append("function [%d:0] %s;" % (width - 1, name))
        lines.append("  input [7:0] opcode;")
        lines.append("  input [1:0] pos;")
        lines.append("  begin")
        lines.append("    case ({opcode, pos})")
        for label, val in pairs:
            lines.append("      %s: %s = %s;" % (label, name, _hex(width, val)))
        lines.append("      default: %s = %s;" % (name, _hex(width, 0)))
        lines.append("    endcase")
        lines.append("  end")
        lines.append("endfunction")
        lines.append("")

    # ------------------------------------------------------------------
    # Section 4: Scheme A6 byte decode
    # ------------------------------------------------------------------
    add("// ---- Section 4: Scheme A6 operand byte decode (byte 0..255) ----")
    a6 = {r["byte"]: r for r in tables["scheme_a6_byte_decode"]}
    if len(a6) != 256:
        raise AssertionError("scheme_a6_byte_decode must cover 0..255")

    def emit_a6_func(name, width, extractor, default=0):
        cases = [(_byte_label(b), extractor(a6[b])) for b in sorted(a6)]
        _emit_case_func(lines, width, name, ["[7:0] byte_in"], cases,
                        default=default)

    emit_a6_func("nwisa_a6_cat", 3,
                 lambda r: CAT_IDS[r["category"]])
    emit_a6_func("nwisa_a6_index", 6,
                 lambda r: r.get("index", 0))
    emit_a6_func("nwisa_a6_lit_width", 1,
                 lambda r: r.get("width", 0))
    emit_a6_func("nwisa_a6_simm_raw", 6,
                 lambda r: r.get("raw", 0))
    # signed 6-bit value as two's complement 6-bit field (RTL sign-extends)
    emit_a6_func("nwisa_a6_simm_value", 6,
                 lambda r: (r.get("value", 0) & 0x3F)
                 if r["category"] == "SIMM" else 0)
    add("// Category codes: 0=GPR 1=TEMP 2=PRED 3=SIMM 4=LITREF 5=FPR(v1 ill)")
    add("// For LITREF: index=low 3 bits, lit_width=width bit (0=32b,1=64b).")
    add("// For SIMM: simm_raw/value are 6-bit two's complement (-32..31).")
    add("")

    # ------------------------------------------------------------------
    # Section 5: D opcode table
    # ------------------------------------------------------------------
    add("// ---- Section 5: D-half opcode table (code 0..15) ----")
    dop = {r["opcode"]: r for r in tables["d_opcode_table"]}
    if len(dop) != 16:
        raise AssertionError("d_opcode_table must cover 0..15")
    d_func_ids = {rec["mnemonic"]: rec["opcode"]
                  for rec in tables["d_opcode_table"]
                  if rec["kind"] == "function"}
    d_cases_kind = [("4'h%x" % c, D_KIND_IDS[dop[c]["kind"]])
                    for c in sorted(dop)]
    _emit_case_func(lines, 2, "nwisa_d_kind", ["[3:0] d_opcode"],
                    d_cases_kind, default=2)
    d_cases_valid = [("4'h%x" % c, 1 if dop[c]["kind"] == "function" else 0)
                     for c in sorted(dop)]
    _emit_case_func(lines, 1, "nwisa_d_func_valid", ["[3:0] d_opcode"],
                    d_cases_valid, default=0)
    d_cases_mn = [("4'h%x" % c,
                   (d_func_ids[dop[c]["mnemonic"]]
                    if dop[c]["kind"] == "function" else 0))
                  for c in sorted(dop)]
    _emit_case_func(lines, 4, "nwisa_d_mnemonic_id", ["[3:0] d_opcode"],
                    d_cases_mn, default=0)
    add("")

    # ------------------------------------------------------------------
    # Section 6: aux metadata + DLC constants
    # ------------------------------------------------------------------
    add("// ---- Section 6: aux metadata and DLC-relevant constants ----")
    aux_cases_bits = [("3'h%x" % aux_ids[n],
                       tables["aux_field_bits"][n]["bits"])
                      for n in aux_names]
    _emit_case_func(lines, 4, "nwisa_aux_bits", ["[2:0] aux_id"],
                    aux_cases_bits, default=0)
    aux_cases_bytes = [("3'h%x" % aux_ids[n],
                        tables["aux_field_bits"][n]["byte_width"])
                       for n in aux_names]
    _emit_case_func(lines, 3, "nwisa_aux_byte_width", ["[2:0] aux_id"],
                    aux_cases_bytes, default=1)

    cap = tables["capacity"]
    add("// Capacity constants:")
    add("`define NWISA_MAX_PAYLOAD_SLOTS %d" % cap["max_payload_slots"])
    add("`define NWISA_MAX_OPS_PER_BUNDLE %d" % cap["max_ops_per_bundle"])
    add("`define NWISA_MAX_GROUPS_PER_BUNDLE %d"
        % cap["max_groups_per_bundle"])
    add("`define NWISA_MAX_OPS_PER_GROUP %d" % cap["max_ops_per_group"])
    add("`define NWISA_MAX_LITERAL_SLOTS %d" % cap["max_literal_slots"])
    add("`define NWISA_MAX_LITERAL_SLOTS_V1 %d"
        % cap["max_literal_slots_effective_v1"])
    add("`define NWISA_MAX_X_SYLLABLES %d" % cap["max_x_syllables"])
    add("`define NWISA_MAX_AUX_BITS_PER_BUNDLE %d"
        % cap["max_aux_bits_per_bundle"])
    add("`define NWISA_MAX_AUX_BYTES_PER_BUNDLE %d"
        % cap["max_aux_bytes_per_bundle"])
    add("`define NWISA_AUX_X_SYLLABLE_BITS %d" % cap["aux_x_syllable_bits"])
    add("`define NWISA_AUX_X_SYLLABLE_BYTES %d" % cap["aux_x_syllable_bytes"])
    add("`define NWISA_TEMP_WINDOW %d" % cap["temp_window"])
    add("")
    add("// Sentinel / operand-domain constants (from golden JSON):")
    o_sent = tables["sentinels"]["o_slot"]["opcode"]
    d_sent = tables["sentinels"]["d_half"]["opcode"]
    add("`define NWISA_O_SENTINEL_OPCODE 8'h%02X" % o_sent)
    add("`define NWISA_D_SENTINEL_OPCODE 4'h%X" % d_sent)
    add("`define NWISA_D_IMM_MIN %d" % tables["d_imm_domain"][0])
    add("`define NWISA_D_IMM_MAX %d" % tables["d_imm_domain"][1])
    add("")
    add("// DLC rule ids (DLC-01..23 => numeric 1..23; 0 = none):")
    add("`define NWISA_DLC_COUNT %d" % len(tables["dlc_ids"]))
    for rec in tables["decoder_legality_rules"]:
        rid = rec["id"]                       # e.g. "DLC-07"
        num = int(rid.split("-")[1])
        cls = 1 if rec["class"] == "C" else 0   # 0=F, 1=C
        add("`define NWISA_DLC_%02d %d" % (num, num))
        add("`define NWISA_DLC_%02d_CLASS %d  // %s" % (num, cls, rec["class"]))
    add("")
    add("// DLC-05 is the only class-C rule: decoder MUST accept aligned")
    add("// width=1 literal pairs and resolve the full 64-bit value.")
    add("")

    add("`endif // NWISA_DEC_TABLES_VH")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="verify committed include matches fresh generation")
    ap.add_argument("--stdout", action="store_true",
                    help="print generated include to stdout")
    args = ap.parse_args(argv)
    tables, json_sha = load_tables()
    text = render(tables, json_sha)
    if args.stdout:
        sys.stdout.write(text)
        return 0
    if args.check:
        ok = True
        if not os.path.exists(OUT_PATH):
            sys.stderr.write("missing %s\n" % OUT_PATH)
            ok = False
        else:
            with open(OUT_PATH, "r") as f:
                got = f.read()
            if got != text:
                sys.stderr.write("RTL table mismatch: %s\n" % OUT_PATH)
                ok = False
        if ok:
            sys.stdout.write(
                "nwisa_dec_tables OK (%s) json_sha256=%s file_sha256=%s\n"
                % (SCHEMA_VERSION, json_sha,
                   hashlib.sha256(text.encode("utf-8")).hexdigest()))
        return 0 if ok else 1
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w") as f:
        f.write(text)
    sys.stdout.write(
        "wrote %s (%d bytes, %d lines) json_sha256=%s file_sha256=%s\n"
        % (OUT_PATH, len(text.encode("utf-8")), text.count("\n"),
           json_sha,
           hashlib.sha256(text.encode("utf-8")).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
