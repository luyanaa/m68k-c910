#!/usr/bin/env python3
"""Lane-A-style JSONL field-level comparator for NWISA RTL vs golden (§9.1).

Compares D3 decode outputs (DBR/COR) and/or D4 mapping outputs (macro_t +
logical uops) against the golden JSONL produced by nwisa_golden_emit.py.
Tolerances are NONE: exact integer equality.  RTL 4-state unknown ('x'/'X')
is rejected on compared fields unless a machine-readable D_dc whitelist entry
explicitly covers it.  The whitelist ships empty (contract §9.1/§9.6).

Schema: core/tb/nwisa_compare_schema.json
Whitelist: core/tb/nwisa_whitelist.json

Usage:
  python3 core/tb/nwisa_compare.py --golden golden.jsonl --rtl rtl.jsonl \
      [--stage all|decode|map] [--whitelist W.json] \
      [--mismatch-out mism.jsonl] [--report report.md]

Exit 0 iff zero field mismatches and zero schema errors.
Prints the §9.6 FINAL line:
  NWDEC_D1_HARNESS FINAL cases=<n> schema_errors=<n>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(_HERE, "nwisa_compare_schema.json")
WHITELIST_PATH = os.path.join(_HERE, "nwisa_whitelist.json")


def _load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def _load_jsonl(path):
    rows = []
    with open(path, "r") as f:
        for ln, line in enumerate(f, 1):
            s = line.strip()
            if not s:
                continue
            try:
                rows.append(json.loads(s))
            except ValueError as e:
                raise AssertionError("%s:%d invalid JSON: %s"
                                     % (path, ln, e))
    return rows


def _is_x(v):
    if isinstance(v, str):
        s = v.strip().lower()
        return bool(s) and set(s) == {"x"}
    return False


def _parse_value(v):
    """Return (kind, value): kind in {'x','int','raw'}."""
    if _is_x(v):
        return ("x", None)
    if isinstance(v, bool):
        return ("int", int(v))
    if isinstance(v, int):
        return ("int", v)
    if isinstance(v, float) and v.is_integer():
        return ("int", int(v))
    if isinstance(v, str):
        s = v.strip()
        try:
            return ("int", int(s, 0))
        except ValueError:
            try:
                return ("int", int(s, 10))
            except ValueError:
                return ("raw", s)
    if v is None:
        return ("raw", None)
    return ("raw", str(v))


def _glob_match(pattern, text):
    """Simple '*' wildcard match; all other chars are literal."""
    rx = "^" + ".*".join(re.escape(p) for p in pattern.split("*")) + "$"
    return re.match(rx, text) is not None


class Comparator(object):
    def __init__(self, schema, whitelist, stage="all"):
        self.schema = schema
        self.stage = stage
        self.whitelist = list(whitelist.get("entries", []))
        self.mismatches = []
        self.schema_errors = []
        self.whitelist_hits = []
        self.dc_hits = []
        self.checked_fields = 0
        self.cases = 0

    # -- whitelist ----------------------------------------------------
    def _match_whitelist(self, stage, field_path, case_id, gv, av,
                         is_x=False):
        for idx, ent in enumerate(self.whitelist):
            if ent.get("stage") not in (stage, "*", None, "all"):
                continue
            cases = ent.get("cases", "*")
            if cases != "*":
                if isinstance(cases, str):
                    cases_list = [cases]
                else:
                    cases_list = list(cases)
                if not any(_glob_match(pat, case_id) for pat in cases_list):
                    continue
            pat = ent.get("field", "*")
            if not (_glob_match(pat, field_path) or
                    _glob_match(pat, re.sub(r"\[\d+\]", "[]", field_path))):
                continue
            cls = ent.get("class", "")
            if cls == "C_none":
                continue
            if cls == "D_dc":
                if not is_x:
                    continue
                return ent
            if "golden" in ent and ent["golden"] != gv:
                continue
            if "rtl" in ent and ent["rtl"] != av:
                continue
            return ent
        return None

    # -- schema helpers ----------------------------------------------
    def _schema_err(self, case_id, path, msg):
        self.schema_errors.append({
            "case_id": case_id, "path": path, "error": msg})

    def _check_keys(self, case_id, obj, allowed, path):
        if not isinstance(obj, dict):
            self._schema_err(case_id, path, "expected object, got %s"
                             % type(obj).__name__)
            return False
        for k in sorted(obj):
            if k in allowed:
                continue
            if k.startswith("_"):
                continue
            self._schema_err(case_id, path + "." + k, "unknown field")
        for k in sorted(set(allowed) - set(obj)):
            self._schema_err(case_id, path + "." + k, "missing field")
        return True

    def _cmp_field(self, case_id, stage, field_path, gv, av):
        self.checked_fields += 1
        gk, gvv = _parse_value(gv)
        ak, avv = _parse_value(av)
        if gk == "raw":
            self._schema_err(case_id, field_path,
                             "golden value not integer: %r" % (gv,))
            return
        if ak == "raw":
            self._schema_err(case_id, field_path,
                             "rtl value not integer/x: %r" % (av,))
            return
        if ak == "x":
            ent = self._match_whitelist(stage, field_path, case_id, gv, av,
                                        is_x=True)
            if ent is not None:
                self.dc_hits.append({
                    "case_id": case_id, "stage": stage,
                    "field": field_path, "class": ent.get("class"),
                    "note": ent.get("note", "")})
                return
            self.mismatches.append({
                "case_id": case_id, "stage": stage, "field": field_path,
                "golden": gvv, "rtl": "x",
                "reason": "unexpected X/unknown on compared RTL field"})
            return
        if gk == "x":
            # Golden should never emit x; treat as schema error.
            self._schema_err(case_id, field_path, "golden emitted X")
            return
        if gvv == avv:
            return
        ent = self._match_whitelist(stage, field_path, case_id, gvv, avv,
                                    is_x=False)
        if ent is not None:
            self.whitelist_hits.append({
                "case_id": case_id, "stage": stage, "field": field_path,
                "class": ent.get("class"), "note": ent.get("note", "")})
            return
        self.mismatches.append({
            "case_id": case_id, "stage": stage, "field": field_path,
            "golden": gvv, "rtl": avv, "reason": "value mismatch"})

    # -- decode stage -------------------------------------------------
    def compare_decode(self, case_id, gold, rtl):
        cfg = self.schema["decode"]
        if gold is None and rtl is None:
            return
        if gold is None:
            self.mismatches.append({
                "case_id": case_id, "stage": "decode", "field": "decode",
                "golden": None, "rtl": "<present>",
                "reason": "compile case must have decode=null"})
            return
        if rtl is None:
            self.mismatches.append({
                "case_id": case_id, "stage": "decode", "field": "decode",
                "golden": "<present>", "rtl": None,
                "reason": "rtl decode row missing"})
            return
        dbr_fields = cfg["dbr_fields"]
        cor_key = cfg["cor_list_key"]
        if not self._check_keys(case_id, rtl, dbr_fields + [cor_key],
                                "decode"):
            return
        self._check_keys(case_id, gold, dbr_fields + [cor_key],
                         "golden.decode")
        for f in dbr_fields:
            if f in gold and f in rtl:
                self._cmp_field(case_id, "decode", "decode." + f,
                                gold[f], rtl[f])
        gcor = gold.get(cor_key)
        rcor = rtl.get(cor_key)
        if not isinstance(gcor, list) or not isinstance(rcor, list):
            self._schema_err(case_id, "decode." + cor_key,
                             "cor must be a list")
            return
        if len(gcor) != len(rcor):
            self.mismatches.append({
                "case_id": case_id, "stage": "decode",
                "field": "decode.cor.length",
                "golden": len(gcor), "rtl": len(rcor),
                "reason": "COR op count mismatch"})
        cor_fields = cfg["cor_fields"]
        opnd_key = cfg["opnd_list_key"]
        opnd_fields = cfg["opnd_fields"]
        for i in range(min(len(gcor), len(rcor))):
            gi = gcor[i]
            ri = rcor[i]
            base = "decode.cor[%d]" % i
            if not self._check_keys(case_id, ri, cor_fields + [opnd_key],
                                    base):
                continue
            self._check_keys(case_id, gi, cor_fields + [opnd_key],
                             "golden." + base)
            for f in cor_fields:
                if f in gi and f in ri:
                    self._cmp_field(case_id, "decode", base + "." + f,
                                    gi[f], ri[f])
            gop = gi.get(opnd_key)
            rop = ri.get(opnd_key)
            if not isinstance(gop, list) or not isinstance(rop, list):
                self._schema_err(case_id, base + "." + opnd_key,
                                 "opnd must be a list")
                continue
            if len(rop) != cfg["opnd_count"]:
                self._schema_err(case_id, base + "." + opnd_key,
                                 "rtl opnd length %d != %d"
                                 % (len(rop), cfg["opnd_count"]))
            if len(gop) != cfg["opnd_count"]:
                self._schema_err(case_id, "golden." + base + "." + opnd_key,
                                 "golden opnd length %d != %d"
                                 % (len(gop), cfg["opnd_count"]))
            for j in range(min(len(gop), len(rop), cfg["opnd_count"])):
                goper = gop[j]
                roper = rop[j]
                opbase = base + ".opnd[%d]" % j
                if not self._check_keys(case_id, roper, opnd_fields, opbase):
                    continue
                self._check_keys(case_id, goper, opnd_fields,
                                 "golden." + opbase)
                for f in opnd_fields:
                    if f in goper and f in roper:
                        self._cmp_field(case_id, "decode", opbase + "." + f,
                                        goper[f], roper[f])

    # -- map stage ----------------------------------------------------
    def compare_map(self, case_id, gold, rtl):
        cfg = self.schema["map"]
        if gold is None and rtl is None:
            return
        if gold is None:
            self.mismatches.append({
                "case_id": case_id, "stage": "map", "field": "map",
                "golden": None, "rtl": "<present>",
                "reason": "compile case must have map=null"})
            return
        if rtl is None:
            self.mismatches.append({
                "case_id": case_id, "stage": "map", "field": "map",
                "golden": "<present>", "rtl": None,
                "reason": "rtl map row missing"})
            return
        if not self._check_keys(case_id, rtl, cfg["record_keys"], "map"):
            return
        self._check_keys(case_id, gold, cfg["record_keys"], "golden.map")
        gmacro = gold.get("macro_t")
        rmacro = rtl.get("macro_t")
        mf = cfg["macro_fields"]
        if not isinstance(gmacro, dict) or not isinstance(rmacro, dict):
            self._schema_err(case_id, "map.macro_t", "macro_t must be object")
        else:
            if self._check_keys(case_id, rmacro, mf, "map.macro_t"):
                self._check_keys(case_id, gmacro, mf, "golden.map.macro_t")
                for f in mf:
                    if f in gmacro and f in rmacro:
                        self._cmp_field(case_id, "map",
                                        "map.macro_t." + f,
                                        gmacro[f], rmacro[f])
        gu = gold.get("uops")
        ru = rtl.get("uops")
        if not isinstance(gu, list) or not isinstance(ru, list):
            self._schema_err(case_id, "map.uops", "uops must be a list")
            return
        if len(gu) != len(ru):
            self.mismatches.append({
                "case_id": case_id, "stage": "map",
                "field": "map.uops.length",
                "golden": len(gu), "rtl": len(ru),
                "reason": "logical uop piece count mismatch"})
        uf = cfg["uop_fields"]
        for i in range(min(len(gu), len(ru))):
            gi = gu[i]
            ri = ru[i]
            base = "map.uops[%d]" % i
            if not self._check_keys(case_id, ri, uf, base):
                continue
            self._check_keys(case_id, gi, uf, "golden." + base)
            for f in uf:
                if f in gi and f in ri:
                    self._cmp_field(case_id, "map", base + "." + f,
                                    gi[f], ri[f])


def _index_rows(rows, label, comp):
    out = {}
    for r in rows:
        cid = r.get("case_id")
        if not isinstance(cid, str) or not cid:
            comp.schema_errors.append({
                "case_id": None, "path": label,
                "error": "row missing case_id"})
            continue
        if cid in out:
            comp.schema_errors.append({
                "case_id": cid, "path": label,
                "error": "duplicate case_id"})
            continue
        out[cid] = r
    return out


def compare_files(golden_rows, rtl_rows, schema, whitelist, stage="all"):
    comp = Comparator(schema, whitelist, stage=stage)
    gmap = _index_rows(golden_rows, "golden", comp)
    rmap = _index_rows(rtl_rows, "rtl", comp)
    all_ids = sorted(set(gmap) | set(rmap))
    comp.cases = len(gmap)
    for cid in all_ids:
        g = gmap.get(cid)
        r = rmap.get(cid)
        if g is None:
            comp.schema_errors.append({
                "case_id": cid, "path": "rtl",
                "error": "extra rtl case_id not in golden"})
            continue
        if r is None:
            comp.schema_errors.append({
                "case_id": cid, "path": "golden",
                "error": "missing rtl row for golden case_id"})
            continue
        if stage in ("all", "decode"):
            comp.compare_decode(cid, g.get("decode"), r.get("decode"))
        if stage in ("all", "map"):
            comp.compare_map(cid, g.get("map"), r.get("map"))
    comp.mismatches.sort(key=lambda m: (m["case_id"], m["stage"],
                                        m["field"]))
    comp.schema_errors.sort(key=lambda m: (str(m.get("case_id")),
                                           m.get("path", ""),
                                           m.get("error", "")))
    return comp


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--golden", required=True)
    ap.add_argument("--rtl", required=True)
    ap.add_argument("--stage", choices=("all", "decode", "map"),
                    default="all")
    ap.add_argument("--schema", default=SCHEMA_PATH)
    ap.add_argument("--whitelist", default=WHITELIST_PATH)
    ap.add_argument("--mismatch-out", default=None)
    ap.add_argument("--report", default=None)
    args = ap.parse_args(argv)

    schema = _load_json(args.schema)
    whitelist = _load_json(args.whitelist)
    golden = _load_jsonl(args.golden)
    rtl = _load_jsonl(args.rtl)
    comp = compare_files(golden, rtl, schema, whitelist, stage=args.stage)

    if args.mismatch_out:
        with open(args.mismatch_out, "w") as f:
            for m in comp.mismatches:
                f.write(json.dumps(m, sort_keys=True,
                                   separators=(",", ":")) + "\n")
            for e in comp.schema_errors:
                f.write(json.dumps({"schema_error": e}, sort_keys=True,
                                   separators=(",", ":")) + "\n")

    ok = (len(comp.mismatches) == 0 and len(comp.schema_errors) == 0)
    lines = []
    lines.append("# NWISA D1 comparison harness report")
    lines.append("")
    lines.append("- Stage: `%s`" % args.stage)
    lines.append("- Cases compared: **%d**" % comp.cases)
    lines.append("- Compared fields: %d" % comp.checked_fields)
    lines.append("- Field mismatches: **%d**" % len(comp.mismatches))
    lines.append("- Schema errors: **%d**" % len(comp.schema_errors))
    lines.append("- Whitelist hits: %d" % len(comp.whitelist_hits))
    lines.append("- D_dc X/don't-care hits: %d" % len(comp.dc_hits))
    lines.append("- Whitelist entries loaded: %d (adjudicated only; ships empty)"
                 % len(comp.whitelist))
    lines.append("")
    if comp.mismatches:
        lines.append("## Mismatch groups")
        lines.append("")
        groups = {}
        for m in comp.mismatches:
            key = (m["stage"], re.sub(r"\[\d+\]", "[]", m["field"]),
                   m.get("reason", ""))
            groups[key] = groups.get(key, 0) + 1
        lines.append("| stage | field pattern | reason | count |")
        lines.append("|---|---|---|---:|")
        for (st, fld, rsn), cnt in sorted(groups.items()):
            lines.append("| %s | %s | %s | %d |" % (st, fld, rsn, cnt))
        lines.append("")
    if comp.schema_errors:
        lines.append("## Schema errors (first 20)")
        lines.append("")
        for e in comp.schema_errors[:20]:
            lines.append("- `%s` %s: %s"
                         % (e.get("case_id"), e.get("path"),
                            e.get("error")))
        lines.append("")
    lines.append("NWDEC_D1_HARNESS FINAL cases=%d schema_errors=%d"
                 % (comp.cases, len(comp.schema_errors)))
    report_text = "\n".join(lines) + "\n"
    if args.report:
        with open(args.report, "w") as f:
            f.write(report_text)

    print("compare stage=%s cases=%d fields=%d mismatches=%d "
          "schema_errors=%d whitelist_hits=%d dc_hits=%d"
          % (args.stage, comp.cases, comp.checked_fields,
             len(comp.mismatches), len(comp.schema_errors),
             len(comp.whitelist_hits), len(comp.dc_hits)))
    for m in comp.mismatches[:15]:
        print("  MISMATCH %s [%s] %s: golden=%r rtl=%r (%s)"
              % (m["case_id"], m["stage"], m["field"], m["golden"],
                 m["rtl"], m.get("reason", "")))
    for e in comp.schema_errors[:15]:
        print("  SCHEMA_ERROR %s %s: %s"
              % (e.get("case_id"), e.get("path"), e.get("error")))
    print("NWDEC_D1_HARNESS FINAL cases=%d schema_errors=%d"
          % (comp.cases, len(comp.schema_errors)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
