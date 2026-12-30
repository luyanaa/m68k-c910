#!/usr/bin/env python3
"""Emit golden decode + map JSONL for the NWISA comparison harness (§9.1).

Input JSONL rows need at least:
  {"case_id": "...", "bundle_hex": "<hex>", "pc": "0x80000000"?, "len_bytes": int?}
Matrix rows (nwisa_dlc_matrix.jsonl) and corpus manifest rows (bundle_hex)
work directly.  If an input row declares expected_rule_id/expect, the emitter
cross-checks it against the immutable decoder.py result and fails on drift.

Output JSONL row schema (core/tb/nwisa_compare_schema.json):
  case_id, pc, bundle_hex, len_bytes, fmt, expect, expected_rule_id,
  expected_exception_class, decode (DBR+COR or null), map (macro_t+uops or null)

Deterministic: sorted by case_id, LF, no timestamps/paths in content.

Usage:
  python3 core/tb/nwisa_golden_emit.py --input X.jsonl --output gold.jsonl
  python3 core/tb/nwisa_golden_emit.py --input X.jsonl --output - [--stage decode|map|all]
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

import nwisa_golden_decode as GD                                # noqa: E402
import nwisa_uop_map_golden as MG                               # noqa: E402

DEFAULT_PC = "0x80000000"


def _pc_int(v):
    if v is None:
        return int(DEFAULT_PC, 0)
    if isinstance(v, str):
        return int(v, 0)
    return int(v)


def _load_rows(path):
    rows = []
    with open(path, "r") as f:
        for ln, line in enumerate(f, 1):
            s = line.strip()
            if not s:
                continue
            try:
                rows.append(json.loads(s))
            except ValueError as e:
                raise AssertionError("line %d invalid JSON: %s" % (ln, e))
    return rows


def emit_row(row, stage="all"):
    cid = row["case_id"]
    if row.get("bundle_hex") is None or row.get("expect") == "compile":
        if row.get("expect") not in (None, "compile"):
            raise AssertionError("%s: null bundle_hex with expect=%r"
                                 % (cid, row.get("expect")))
        return {
            "case_id": cid,
            "pc": None,
            "bundle_hex": None,
            "len_bytes": None,
            "fmt": None,
            "expect": "compile",
            "expected_rule_id": "DLC-15",
            "expected_exception_class": "COMPILE",
            "decode": None,
            "map": None,
        }
    data = bytes.fromhex(row["bundle_hex"]) if isinstance(
        row["bundle_hex"], str) else bytes(row["bundle_hex"])
    pc = _pc_int(row.get("pc", DEFAULT_PC))
    len_in = row.get("len_bytes")
    gd = GD.golden_decode(data, pc=pc, len_bytes=len_in)
    accept = gd["accept"]
    rule_id = gd["rule_id"]

    # Independent cross-check against any declared vector expectation.
    declared_expect = row.get("expect")
    if declared_expect in ("reject", "accept"):
        if (declared_expect == "accept") != accept:
            raise AssertionError("%s: declared expect=%s but decoder %s"
                                 % (cid, declared_expect,
                                    "accepted" if accept else
                                    "rejected " + str(rule_id)))
    declared_rule = row.get("expected_rule_id")
    if accept:
        if declared_rule is not None:
            raise AssertionError("%s: declared expected_rule_id=%r but "
                                 "decoder accepted" % (cid, declared_rule))
    else:
        if declared_rule is not None and declared_rule != rule_id:
            raise AssertionError("%s: declared expected_rule_id=%r but "
                                 "decoder raised %s"
                                 % (cid, declared_rule, rule_id))

    decode = gd["decode"]
    if accept:
        expected_exception_class = "NONE"
        expected_rule_id = None
        mapping = MG.map_bundle(
            gd["bundle_ir"], bundle_len=decode["len_bytes"],
            bundle_pc=pc, fmt=decode["fmt"], isa_meta_ref=1)
        map_obj = {"macro_t": mapping["macro_t"], "uops": mapping["uops"]}
    else:
        expected_exception_class = "ILLEGAL"
        expected_rule_id = rule_id
        mapping = MG.map_illegal_bundle(
            bundle_len=decode["len_bytes"], fmt=decode["fmt"],
            dlc_rule=decode["dlc_rule"], bundle_pc=pc,
            isa_meta_ref=1)
        map_obj = {"macro_t": mapping["macro_t"], "uops": mapping["uops"]}
    out = {
        "case_id": cid,
        "pc": row.get("pc", DEFAULT_PC),
        "bundle_hex": data.hex(),
        "len_bytes": decode["len_bytes"],
        "fmt": decode["fmt"],
        "expect": "accept" if accept else "reject",
        "expected_rule_id": expected_rule_id,
        "expected_exception_class": expected_exception_class,
        "decode": decode if stage in ("all", "decode") else None,
        "map": map_obj if stage in ("all", "map") else None,
    }
    return out


def emit(rows, stage="all"):
    seen = set()
    out = []
    for r in rows:
        cid = r.get("case_id")
        if not isinstance(cid, str) or not cid:
            raise AssertionError("input row missing case_id")
        if cid in seen:
            raise AssertionError("duplicate case_id %s" % cid)
        seen.add(cid)
        out.append(emit_row(r, stage=stage))
    out.sort(key=lambda r: r["case_id"])
    return out


def render_jsonl(rows):
    return "\n".join(json.dumps(r, sort_keys=True, separators=(",", ":"))
                     for r in rows) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True,
                    help="output JSONL path or '-' for stdout")
    ap.add_argument("--stage", choices=("all", "decode", "map"),
                    default="all")
    ap.add_argument("--check", action="store_true",
                    help="compare rendered output to existing --output file")
    args = ap.parse_args(argv)
    rows = emit(_load_rows(args.input), stage=args.stage)
    text = render_jsonl(rows)
    if args.output == "-":
        sys.stdout.write(text)
        return 0
    if args.check:
        if not os.path.exists(args.output):
            sys.stderr.write("missing %s\n" % args.output)
            return 1
        with open(args.output, "r") as f:
            got = f.read()
        if got != text:
            sys.stderr.write("golden emit drift: %s\n" % args.output)
            return 1
        print("nwisa_golden_emit OK cases=%d" % len(rows))
        return 0
    with open(args.output, "w") as f:
        f.write(text)
    print("wrote %s cases=%d" % (args.output, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
