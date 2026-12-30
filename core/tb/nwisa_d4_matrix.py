#!/usr/bin/env python3
"""D4 expansion-ceiling matrix + worst-case proof (contract section 7.15).

Classifies every allocated opcode mnemonic/size from the frozen decode tables
into its piece-expansion shape, proves p_max=4 / N_max=13*4=52 <= 64, and
cross-checks empirically against the frozen golden mapper over the directed,
corpus and DLC-matrix vector sets (observing max pieces/op and max bundle
pieces including the directed 13-AMO N=52 bundle).

Prints:
  NWDEC_D4_WORST FINAL max_pieces_per_op=4 max_bundle_pieces=52 ceiling_ok=1
"""
from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(_HERE)
for _p in (_CORE, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import nwisa_golden_emit as GE                 # noqa: E402
import nwisa_uop_map_golden as MG              # noqa: E402

TABLES = os.path.join(_CORE, "nwisa", "dec", "golden_decode_tables.json")
ALLOC_RANGES = ("base", "guard_variant", "modifier_variant")


def classify(mn):
    """Contract 7.15 max logical pieces per canonical op (worst operands)."""
    if mn.startswith("amo"):
        return 4, "AMO 4-piece load-old/ALU-new/store-new/MOV(COPY LAST)"
    if mn in ("st", "stx"):
        return 2, "rt immediate materialize + ST"
    if mn in ("add", "sub", "and", "or", "xor", "sll", "srl", "sra",
              "mul", "mulh", "mulhu", "mulhsu", "div", "divu", "rem", "remu",
              "add.c", "adc", "sub.c", "sbc", "cmp", "sel"):
        return 2, "double-immediate materialize + consumer"
    if mn in ("not", "pand", "por", "pxor", "pnot", "pmov", "ld", "ldx",
              "lr", "sc", "jmp", "call", "ret", "syscall", "ebreak",
              "fence", "ifence", "nop"):
        return 1, "single piece"
    raise AssertionError("unclassified mnemonic %r" % mn)


def build_inventory():
    tables = json.load(open(TABLES))
    ot = tables["opcode_table_256"]
    seen = set()
    inv = []
    for e in ot:
        if e["range"] not in ALLOC_RANGES:
            continue
        key = (e["mnemonic"], e["size"])
        if key in seen:
            continue
        seen.add(key)
        pieces, shape = classify(e["mnemonic"])
        inv.append((e["mnemonic"], e["size"], pieces, shape))
    inv.sort(key=lambda x: (x[0], "" if x[1] is None else x[1]))
    return tables, inv


def scan_vectors():
    files = [
        os.path.join(_HERE, "nwisa_d4_directed.jsonl"),
        os.path.join(_HERE, "nwisa_corpus.jsonl"),
        os.path.join(_HERE, "nwisa_dlc_matrix.jsonl"),
    ]
    max_op_pieces = 0
    max_bundle = 0
    max_group_seq = 0
    bundles = 0
    for path in files:
        for line in open(path):
            s = line.strip()
            if not s:
                continue
            row = json.loads(s)
            if row.get("bundle_hex") is None or \
                    row.get("expect") == "compile":
                continue
            g = GE.emit_row(row, stage="map")
            mp = g["map"]
            uops = mp["uops"]
            n = len(uops)
            bundles += 1
            if n > max_bundle:
                max_bundle = n
            per_slot = {}
            for u in uops:
                fs = u["fault_slot"]
                per_slot[fs] = per_slot.get(fs, 0) + 1
                if u["group_seq"] > max_group_seq:
                    max_group_seq = u["group_seq"]
            if per_slot:
                m = max(per_slot.values())
                if m > max_op_pieces:
                    max_op_pieces = m
    return max_op_pieces, max_bundle, max_group_seq, bundles


def main():
    tables, inv = build_inventory()
    max_ops_per_bundle = tables["capacity"]["max_ops_per_bundle"]
    p_max = max(x[2] for x in inv)
    n_max = p_max * int(max_ops_per_bundle)
    ceiling_ok = (p_max <= 4) and (n_max <= 64) and \
                 (max_ops_per_bundle == 13)
    print("op_inventory_entries=%d p_max=%d max_ops_per_bundle=%d "
          "N_max=%d group_seq_capacity=64"
          % (len(inv), p_max, max_ops_per_bundle, n_max))
    for mn, sz, pieces, shape in inv:
        print("  %-10s %-3s pieces=%d  %s"
              % (mn, sz if sz is not None else "-", pieces, shape))
    obs_p, obs_n, obs_gs, nbundles = scan_vectors()
    print("observed vectors=%d max_pieces_per_op=%d max_bundle_pieces=%d "
          "max_group_seq=%d" % (nbundles, obs_p, obs_n, obs_gs))
    if not ceiling_ok:
        print("NWDEC_D4_WORST FINAL max_pieces_per_op=%d "
              "max_bundle_pieces=%d ceiling_ok=0" % (p_max, n_max))
        return 1
    if obs_p > 4 or obs_n > n_max or obs_gs > 63:
        print("NWDEC_D4_WORST FINAL max_pieces_per_op=%d "
              "max_bundle_pieces=%d ceiling_ok=0" % (obs_p, obs_n))
        return 1
    print("NWDEC_D4_WORST FINAL max_pieces_per_op=%d "
          "max_bundle_pieces=%d ceiling_ok=1" % (p_max, n_max))
    return 0


if __name__ == "__main__":
    sys.exit(main())
