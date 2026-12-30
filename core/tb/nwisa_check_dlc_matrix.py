#!/usr/bin/env python3
"""Validate the D1 DLC-01..23 matrix (§9.3): schema, golden cross-check and
coverage closure.

For every RTL-gated row the validator re-runs the immutable decoder.py on the
exact bundle_hex and checks expected_rule_id/accept independently of the
generator.  It verifies all mandatory subconditions and priority pairs from
nwisa_dlc_spec, prints per-rule coverage, writes deterministic coverage JSON
(core/tb/nwisa_dlc_coverage.json) and prints the §9.6 FINAL line:

  NWDEC_D1_DLC_MATRIX FINAL rules=23 cases=<n> subcovered=<n> uncovered=<n> errors=<n>

Exit 0 only when errors==0 and uncovered==0.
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

import nwisa_dlc_spec as SPEC_MAT                               # noqa: E402
import nwisa_golden_decode as GD                                # noqa: E402
import catalog_draft as CAT                                    # noqa: E402

MATRIX_PATH = os.path.join(_HERE, "nwisa_dlc_matrix.jsonl")
COVERAGE_PATH = os.path.join(_HERE, "nwisa_dlc_coverage.json")


def load_jsonl(path):
    rows = []
    with open(path, "r") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as e:
                raise AssertionError("line %d invalid JSON: %s" % (ln, e))
    return rows


def validate_row(r, idx, seen_ids):
    errs = []
    cid = r.get("case_id")
    if not isinstance(cid, str) or not cid:
        errs.append("row %d missing case_id" % idx)
    elif cid in seen_ids:
        errs.append("duplicate case_id %s" % cid)
    else:
        seen_ids.add(cid)
    for fld in SPEC_MAT.REQUIRED_FIELDS + SPEC_MAT.EXTRA_FIELDS:
        if fld not in r:
            errs.append("%s missing field %s" % (cid, fld))
    if errs:
        return errs
    rid = r["rule_id"]
    if rid is not None and rid not in SPEC_MAT.ALL_RULES:
        errs.append("%s bad rule_id %r" % (cid, rid))
    expect = r["expect"]
    if expect not in ("reject", "accept", "compile"):
        errs.append("%s bad expect %r" % (cid, expect))
    if r["expected_exception_class"] not in ("ILLEGAL", "NONE", "COMPILE"):
        errs.append("%s bad expected_exception_class %r"
                    % (cid, r["expected_exception_class"]))
    if not isinstance(r["tags"], list):
        errs.append("%s tags not list" % cid)
    if not isinstance(r["rtl_gate"], bool):
        errs.append("%s rtl_gate not bool" % cid)

    if expect == "compile":
        if r["rtl_gate"]:
            errs.append("%s compile row must have rtl_gate=false" % cid)
        base = CAT.validate_catalog()
        bad = list(CAT.FORMAT_SPECS) + [
            (16, 1, 0, 3, 0, "bad nX3 > max_x_syllables 2")]
        mut = CAT.validate_catalog(specs=bad)
        if base or not mut:
            errs.append("%s compile probe failed base=%r mut=%r"
                        % (cid, base, mut))
        if r["expected_rule_id"] != "DLC-15":
            errs.append("%s compile expected_rule_id != DLC-15" % cid)
        return errs

    if not r["rtl_gate"]:
        errs.append("%s non-compile row must have rtl_gate=true" % cid)
    if not isinstance(r["bundle_hex"], str):
        errs.append("%s missing bundle_hex" % cid)
        return errs
    if not isinstance(r["len_bytes"], int):
        errs.append("%s len_bytes not int" % cid)
        return errs
    pc = r["pc"]
    pc_i = int(pc, 0) if isinstance(pc, str) else int(pc)
    try:
        gd = GD.golden_decode(r["bundle_hex"], pc=pc_i,
                              len_bytes=r["len_bytes"])
    except Exception as e:
        errs.append("%s golden decode exception %s" % (cid, e))
        return errs
    if expect == "reject":
        if gd["accept"]:
            errs.append("%s expected reject but decoder accepted" % cid)
        elif gd["rule_id"] != r["expected_rule_id"]:
            errs.append("%s expected_rule_id %s but decoder raised %s"
                        % (cid, r["expected_rule_id"], gd["rule_id"]))
        if r["expected_rule_id"] != rid:
            errs.append("%s expected_rule_id != rule_id %r"
                        % (cid, rid))
        if r["expected_exception_class"] != "ILLEGAL":
            errs.append("%s reject exception class must be ILLEGAL" % cid)
    elif expect == "accept":
        if not gd["accept"]:
            errs.append("%s expected accept but decoder raised %s"
                        % (cid, gd["rule_id"]))
        if r["expected_rule_id"] is not None:
            errs.append("%s accept expected_rule_id must be null" % cid)
        if r["expected_exception_class"] != "NONE":
            errs.append("%s accept exception class must be NONE" % cid)
        ac = r.get("accept_check")
        if ac is not None and gd["accept"]:
            try:
                opnd = gd["decode"]["cor"][ac["op_index"]]["opnd"][
                    ac["opnd_index"]]
                for k in ("cat", "imm", "imm_w"):
                    if k in ac and opnd[k] != ac[k]:
                        errs.append("%s accept_check %s got %r want %r"
                                    % (cid, k, opnd[k], ac[k]))
            except Exception as e:
                errs.append("%s accept_check malformed: %s" % (cid, e))
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--matrix", default=MATRIX_PATH)
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args(argv)
    try:
        rows = load_jsonl(args.matrix)
    except Exception as e:
        print("NWDEC_D1_DLC_MATRIX FINAL rules=23 cases=0 subcovered=0 "
              "uncovered=%d errors=1" % len(SPEC_MAT.all_required()))
        sys.stderr.write("matrix load failed: %s\n" % e)
        return 1

    errors = []
    seen = set()
    for i, r in enumerate(rows):
        errors.extend(validate_row(r, i, seen))

    # Coverage collection.
    sub_present = set()
    per_rule = {rid: {"accept": 0, "reject": 0, "compile": 0,
                      "subconditions": set(), "priority": 0}
                for rid in SPEC_MAT.ALL_RULES}
    for r in rows:
        rid = r.get("rule_id")
        if rid in per_rule:
            exp = r.get("expect")
            if exp in per_rule[rid]:
                per_rule[rid][exp] += 1
            sc = r.get("subcondition")
            if sc:
                per_rule[rid]["subconditions"].add(sc)
            if "priority" in (r.get("tags") or []):
                per_rule[rid]["priority"] += 1
        if r.get("subcondition"):
            sub_present.add((rid, r["subcondition"]))

    required = SPEC_MAT.all_required()
    missing = [p for p in required if p not in sub_present]
    subcovered = len(required) - len(missing)

    # Rule closure: reject for F (except compile-only DLC-15), accept for C
    # DLC-05, compile for DLC-15.
    for rid in SPEC_MAT.ALL_RULES:
        st = per_rule[rid]
        if rid == "DLC-05":
            if st["accept"] < 1:
                errors.append("DLC-05 missing accept vector")
        elif rid == "DLC-15":
            if st["compile"] < 1:
                errors.append("DLC-15 missing compile row")
        else:
            if st["reject"] < 1:
                errors.append("%s missing reject vector" % rid)

    print("rule    reject accept compile prio subconds")
    for rid in SPEC_MAT.ALL_RULES:
        st = per_rule[rid]
        print("  %-7s %5d %6d %7d %4d %d"
              % (rid, st["reject"], st["accept"], st["compile"],
                 st["priority"], len(st["subconditions"])))
    if missing:
        print("UNCOVERED: %s" % ", ".join("%s:%s" % p for p in missing))
    if errors:
        for e in errors:
            print("ERROR: %s" % e)

    coverage = {
        "schema": "nwisa-dlc-coverage-1",
        "rules": 23,
        "cases": len(rows),
        "required_subconditions": len(required),
        "subcovered": subcovered,
        "uncovered": len(missing),
        "errors": len(errors),
        "missing": [{"rule_id": a, "subcondition": b} for a, b in missing],
        "per_rule": {
            rid: {
                "reject": per_rule[rid]["reject"],
                "accept": per_rule[rid]["accept"],
                "compile": per_rule[rid]["compile"],
                "priority": per_rule[rid]["priority"],
                "subconditions": sorted(per_rule[rid]["subconditions"]),
            } for rid in sorted(per_rule)
        },
    }
    if not args.no_write:
        with open(COVERAGE_PATH, "w") as f:
            f.write(json.dumps(coverage, indent=2, sort_keys=True) + "\n")
    print("NWDEC_D1_DLC_MATRIX FINAL rules=23 cases=%d subcovered=%d "
          "uncovered=%d errors=%d"
          % (len(rows), subcovered, len(missing), len(errors)))
    return 0 if (not missing and not errors) else 1


if __name__ == "__main__":
    sys.exit(main())
