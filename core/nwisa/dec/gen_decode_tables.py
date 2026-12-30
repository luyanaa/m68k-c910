#!/usr/bin/env python3
"""Golden decode table generator (T8 deliverable).

Emits machine-readable decoder tables derived from the frozen
``catalog_draft.py`` for RTL decoder design consumption:

  * input:  core/nwisa/analysis/catalog_draft.py (read-only single source)
  * output: core/nwisa/dec/golden_decode_tables.json
            core/nwisa/dec/golden_decode_tables.py

Contents: header/O/D bit layouts, 16-format layout table, full 256-entry
opcode table (mnemonic, aux demand/fields, operand schema, sentinel/free
ranges), D-half opcode table, Scheme A6 256-byte category decode lookup,
capacity contract, sentinel definitions and DLC-01..23 rule registry.

Usage:
    python3 core/nwisa/dec/gen_decode_tables.py            # write files
    python3 core/nwisa/dec/gen_decode_tables.py --check    # verify on disk
"""

from __future__ import annotations

import argparse
import json
import os
import pprint
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))          # .../core
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.spec import nwisa_spec as SPEC                      # noqa: E402
from nwisa.enc import opmodel as OM                            # noqa: E402
from nwisa.enc.opmodel import CAT                              # noqa: E402

SCHEMA_VERSION = "nwisa-v1.0-golden-decode-tables-1"
JSON_PATH = os.path.join(_HERE, "golden_decode_tables.json")
PY_PATH = os.path.join(_HERE, "golden_decode_tables.py")


def build_tables():
    a6 = []
    for byte in range(256):
        dec = OM.a6_decode_byte(byte)
        rec = {"byte": byte, "category": dec["category"]}
        for k in ("index", "width", "value", "raw"):
            if k in dec:
                rec[k] = dec[k]
        a6.append(rec)

    formats = []
    for f in OM.FORMATS:
        formats.append({
            "fmt": f["fmt"],
            "name": f["name"],
            "nO": f["nO"],
            "nD": f["nD"],
            "nX": f["nX"],
            "nL": f["nL"],
            "payload_slots": f["payload_slots"],
            "bundle_bits": f["bundle_bits"],
            "max_ops": f["max_ops"],
            "aux_bits_capacity": f["aux_bits_capacity"],
            "aux_bytes_capacity": f["aux_bytes_capacity"],
            "literal_words_capacity": f["literal_words_capacity"],
            "slots": list(f["slots"]),
            "slot_bit_offsets": list(f["slot_bit_offsets"]),
        })

    opcodes = []
    for e in OM.OPCODE_TABLE:
        opcodes.append({
            "opcode": e["opcode"],
            "opcode_hex": "0x%02X" % e["opcode"],
            "range": e["range"],
            "mnemonic": e["mnemonic"],
            "size": e["size"],
            "cond": e["cond"],
            "family": e["family"],
            "sentinel": e["sentinel"],
            "aux_bytes": e["aux_bytes"],
            "aux_bits_bytealigned": e["aux_bits_bytealigned"],
            "aux_fields": [
                {"order": f["order"], "name": f["name"], "bits": f["bits"],
                 "byte_width": f["byte_width"],
                 "byte_layout": f["byte_layout"], "domain": f["domain"]}
                for f in e["aux_fields"]],
            "o_operand_bytes": e["o_operand_bytes"],
            "o_operand_schema": [
                (None if p is None else {
                    "role": p["role"],
                    "allowed_categories": list(p["allowed_categories"])})
                for p in e["o_operand_schema"]],
        })

    d_opcodes = []
    for code in range(16):
        if code in OM.D_FUNC_NAME_BY_CODE:
            d_opcodes.append({"opcode": code, "kind": "function",
                              "mnemonic": OM.D_FUNC_NAME_BY_CODE[code]})
        elif code == OM.D_SENTINEL:
            d_opcodes.append({"opcode": code, "kind": "sentinel",
                              "mnemonic": "EMPTY"})
        else:
            d_opcodes.append({"opcode": code, "kind": "reserved",
                              "mnemonic": None})

    dlc = [{"id": r["id"], "class": r["class"], "rule": r["rule"]}
           for r in CAT.DECODER_LEGALITY_RULES]

    return {
        "schema_version": SCHEMA_VERSION,
        "spec_version": SPEC.SPEC_VERSION,
        "source_catalog": "core/nwisa/analysis/catalog_draft.py",
        "encoding_freeze_commit": "2eb3de6",
        "header_layout": {k: {"lo": v["lo"], "hi": v["hi"],
                              "width": v["width"]}
                          for k, v in OM.HEADER_FIELDS.items()},
        "o_word_layout": {k: {"lo": v["lo"], "hi": v["hi"],
                              "width": v["width"]}
                          for k, v in OM.O_WORD_FIELDS.items()},
        "d_half_layout": {k: {"lo": v["lo"], "hi": v["hi"],
                              "width": v["width"]}
                          for k, v in OM.D_HALF_FIELDS.items()},
        "d_syllable_layout": {
            "H0": "bits[31:16] program-order first/low",
            "H1": "bits[15:0] program-order second/high",
        },
        "scheme_a6_byte_decode": a6,
        "formats": formats,
        "opcode_table_256": opcodes,
        "d_opcode_table": d_opcodes,
        "d_imm_domain": [OM.D_IMM_MIN, OM.D_IMM_MAX],
        "aux_field_bits": {k: {"bits": v["bits"],
                               "byte_width": v["byte_width"],
                               "byte_layout": v["byte_layout"],
                               "domain": v["domain"]}
                           for k, v in CAT.AUX_FIELD_BITS.items()},
        "capacity": dict(CAT.CAPACITY),
        "sentinels": {
            "o_slot": {"opcode": OM.O_SENTINEL, "mnemonic": "EMPTY"},
            "d_half": {"opcode": OM.D_SENTINEL, "mnemonic": "EMPTY"},
        },
        "decoder_legality_rules": dlc,
        "dlc_ids": [r["id"] for r in dlc],
    }


def render_json(tables):
    return json.dumps(tables, indent=2, ensure_ascii=True) + "\n"


def render_python(tables):
    header = (
        '"""MACHINE-GENERATED golden decode tables (T8).  Do not edit manually.\n'
        '\n'
        'Generated by core/nwisa/dec/gen_decode_tables.py from the frozen\n'
        'catalog_draft.py.  Regenerate with that script; --check verifies\n'
        'byte-for-byte determinism.\n'
        '"""\n\n'
        'SCHEMA_VERSION = %r\n\n'
        'TABLES = ' % tables["schema_version"]
    )
    body = pprint.pformat(tables, width=100, sort_dicts=True)
    return header + body + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="verify committed tables match fresh generation")
    ap.add_argument("--stdout", action="store_true",
                    help="print JSON to stdout instead of writing")
    args = ap.parse_args(argv)
    tables = build_tables()
    json_text = render_json(tables)
    py_text = render_python(tables)
    if args.stdout:
        sys.stdout.write(json_text)
        return 0
    if args.check:
        ok = True
        for path, want in ((JSON_PATH, json_text), (PY_PATH, py_text)):
            if not os.path.exists(path):
                sys.stderr.write("missing %s\n" % path)
                ok = False
                continue
            with open(path, "r") as f:
                got = f.read()
            if got != want:
                sys.stderr.write("golden table mismatch: %s\n" % path)
                ok = False
        if ok:
            sys.stdout.write("golden decode tables OK (%s)\n" % SCHEMA_VERSION)
        return 0 if ok else 1
    with open(JSON_PATH, "w") as f:
        f.write(json_text)
    with open(PY_PATH, "w") as f:
        f.write(py_text)
    sys.stdout.write("wrote %s\nwrote %s\n" % (JSON_PATH, PY_PATH))
    return 0


if __name__ == "__main__":
    sys.exit(main())
