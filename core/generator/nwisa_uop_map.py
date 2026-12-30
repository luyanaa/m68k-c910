#!/usr/bin/env python3
"""D4 mapping descriptor generator for ct_nwisa_uop_map.v.

The mapper RTL is hand-written (algorithmic operand/materialization logic is
not a flat lookup); the per-opcode canonical-mnemonic -> internal operation
kind / size / cond / guardable descriptor block inside
core/rtl/ct_nwisa_uop_map.v is generated from the frozen D1 machine source
core/nwisa/dec/golden_decode_tables.json (same source as
core/generated/nwisa_dec_tables.vh), between the @@BEGIN_GEN_DESC@@ /
@@END_GEN_DESC@@ markers.  This mirrors the p2bmap_gen generated-block
precedent and keeps opcode classification single-sourced.

Run:
  python3 core/generator/nwisa_uop_map.py [--check]

--check regenerates in memory and compares byte-identically against the
checked-in RTL (exit 0 identical, 1 drift/missing).  No timestamps, fixed
sorting, LF only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
JSON_PATH = os.path.join(ROOT, "core", "nwisa", "dec",
                         "golden_decode_tables.json")
RTL_PATH = os.path.join(ROOT, "core", "rtl", "ct_nwisa_uop_map.v")
BEGIN = "// @@BEGIN_GEN_DESC@@"
END = "// @@END_GEN_DESC@@"

# Internal kind enum (must match the K_* localparams in ct_nwisa_uop_map.v).
KIND = {
    "add": 0, "sub": 1, "and": 2, "or": 3, "xor": 4, "not": 5,
    "sll": 6, "srl": 7, "sra": 8,
    "mul": 9, "mulh": 10, "mulhu": 11, "mulhsu": 12,
    "div": 13, "divu": 14, "rem": 15, "remu": 16,
    "add.c": 17, "adc": 18, "sub.c": 19, "sbc": 20,
    "pand": 21, "por": 22, "pxor": 23, "pnot": 24, "pmov": 25,
    "cmp": 26, "sel": 27,
    "ld": 28, "ldx": 29, "st": 30, "stx": 31, "lr": 32, "sc": 33,
    "amoswap": 34, "amoadd": 35, "amoand": 36, "amoor": 37,
    "amoxor": 38, "amomin": 39, "amomax": 40, "amominu": 41,
    "amomaxu": 42,
    "jmp": 43, "call": 44, "ret": 45,
    "syscall": 46, "ebreak": 47, "fence": 48, "ifence": 49, "nop": 50,
}
SIZE = {None: 0, "b": 1, "bu": 2, "h": 3, "hu": 4,
        "w": 5, "wu": 6, "d": 7}
COND = {"eq": 0, "ne": 1, "lt": 2, "ge": 3, "ltu": 4, "geu": 5,
        "le": 6, "gt": 7, "leu": 8, "gtu": 9}
ALLOC_RANGES = ("base", "guard_variant", "modifier_variant")


def gen_desc_text():
    with open(JSON_PATH, "rb") as f:
        raw = f.read()
    tables = json.loads(raw.decode("utf-8"))
    ot = tables["opcode_table_256"]
    if len(ot) != 256:
        raise AssertionError("opcode_table_256 length %d != 256" % len(ot))
    lines = [
        "function [13:0] map_desc;",
        "  input [7:0] opcode;",
        "  begin",
        "    case (opcode)",
    ]
    for entry in sorted(ot, key=lambda e: e["opcode"]):
        if entry.get("sentinel") or entry["range"] not in ALLOC_RANGES:
            continue
        mn = entry["mnemonic"]
        if mn not in KIND:
            raise AssertionError("unmapped mnemonic %r opcode 0x%02x"
                                 % (mn, entry["opcode"]))
        kind = KIND[mn]
        sz = SIZE[entry["size"]]
        cond = 0 if entry["cond"] is None else COND[entry["cond"]]
        gable = 1 if entry["range"] == "guard_variant" else 0
        desc = ((gable & 1) << 13) | ((cond & 0xF) << 9) | \
               ((sz & 0x7) << 6) | (kind & 0x3F)
        lines.append("      8'h%02X: map_desc = 14'h%04X; // %s"
                     % (entry["opcode"], desc,
                        "/".join(x for x in (mn, entry["size"],
                                             entry["cond"]) if x)))
    lines += [
        "      default: map_desc = 14'h0000;",
        "    endcase",
        "  end",
        "endfunction",
    ]
    return "\n".join(lines), hashlib.sha256(raw).hexdigest()


def render():
    with open(RTL_PATH, "r") as f:
        text = f.read()
    b = text.find(BEGIN)
    e = text.find(END)
    if b < 0 or e < 0 or e < b:
        raise AssertionError("markers missing/out of order in %s" % RTL_PATH)
    desc, sha = gen_desc_text()
    new_text = (text[:b + len(BEGIN)] + "\n" + desc + "\n" + text[e:])
    return new_text, sha


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    text, sha = render()
    if args.check:
        if not os.path.exists(RTL_PATH):
            sys.stderr.write("missing %s\n" % RTL_PATH)
            return 1
        with open(RTL_PATH, "r") as f:
            got = f.read()
        if got != text:
            sys.stderr.write("nwisa_uop_map descriptor drift: %s\n" % RTL_PATH)
            return 1
        print("nwisa_uop_map OK --check=1 json_sha256=%s" % sha)
        return 0
    with open(RTL_PATH, "w") as f:
        f.write(text)
    print("wrote %s json_sha256=%s" % (RTL_PATH, sha))
    return 0


if __name__ == "__main__":
    sys.exit(main())
