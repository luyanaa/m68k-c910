#!/usr/bin/env python3
"""NWISA architectural trace comparator (T5, toolchain-design §2.3).

Reuses the Lane A differential-harness philosophy (core/tb/compare_lanea.py):
independent golden, JSONL, whitelist starts empty, illegal paths compared
exactly, >20% systematic mismatch budget stop, grouped Markdown report.

Compared record kinds (architectural layer):
  commit / exception / trap / final
Detail records are non-architectural (mapping/debug only) and are not part of
the architectural gate.  Exit codes: 0 PASS, 1 mismatch, 2 HARNESS ERROR.
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

ARCH_FIELDS = {
    "commit": ["pc", "bundle", "arch_writes", "mem_writes", "exception"],
    "exception": ["pc", "bundle", "bundle_pc", "slot", "exc_class",
                  "arch_writes", "mem_writes", "exception"],
    "trap": ["pc", "bundle", "bundle_pc", "slot", "trap_kind", "return_pc",
             "arch_writes", "mem_writes", "exception"],
    "final": ["pc", "gpr", "pr", "mem_hash"],
    "detail": [],
}

# Adjudicated whitelist: EMPTY by design (any difference is reported).
WHITELIST = []
# PROPOSED representation differences (orchestrator adjudicates).
PROPOSED = []


class Group(object):
    def __init__(self):
        self.count = 0
        self.examples = []

    def add(self, rec, idx, av, gv):
        self.count += 1
        if len(self.examples) < 5:
            self.examples.append({
                "idx": idx,
                "kind": rec.get("kind"),
                "tag": rec.get("tag", ""),
                "bundle": rec.get("bundle"),
                "av": fmt_val(av),
                "gv": fmt_val(gv),
            })


def fmt_val(v):
    if isinstance(v, (dict, list)):
        s = json.dumps(v, separators=(",", ":"), sort_keys=True)
        return s if len(s) <= 80 else s[:77] + "..."
    return repr(v)


def load_jsonl(path):
    rows = []
    with open(path, "r") as f:
        for line in f:
            s = line.strip()
            if s:
                rows.append(json.loads(s))
    return rows


def pattern_of(rec):
    kind = rec.get("kind", "?")
    if kind == "final":
        return "final"
    return "%s:b%d" % (kind, rec.get("bundle", -1))


def _eq(av, gv):
    if isinstance(av, bool) or isinstance(gv, bool):
        return type(av) is type(gv) and av == gv
    if isinstance(av, (dict, list)) or isinstance(gv, (dict, list)):
        return json.dumps(av, sort_keys=True, separators=(",", ":")) == \
            json.dumps(gv, sort_keys=True, separators=(",", ":"))
    return av == gv


def compare(gold_rows, act_rows):
    """Return (summary dict, groups dict).  Raises ValueError on harness error."""
    if len(gold_rows) != len(act_rows):
        raise ValueError("HARNESS ERROR: golden/actual record count mismatch "
                         "%d/%d" % (len(gold_rows), len(act_rows)))
    for i in range(len(gold_rows)):
        if gold_rows[i].get("idx") != i or act_rows[i].get("idx") != i:
            raise ValueError("HARNESS ERROR: idx mismatch at line %d" % i)

    groups = defaultdict(Group)
    field_counts = defaultdict(int)
    cluster_counts = defaultdict(int)
    kind_counts = defaultdict(int)
    mismatch_records = 0
    illegal_mismatch_records = 0
    whitelist_counts = defaultdict(int)
    proposal_counts = defaultdict(int)
    detail_skipped = 0
    arch_records = 0

    for i, (g, a) in enumerate(zip(gold_rows, act_rows)):
        gkind = g.get("kind")
        akind = a.get("kind")
        if gkind == "detail" and akind == "detail":
            detail_skipped += 1
            continue
        arch_records += 1
        kind_counts[gkind] += 1
        bad_fields = []
        if gkind != akind:
            field_counts["kind"] += 1
            bad_fields.append("kind")
            groups[("kind", str(g.get("tag", "")), pattern_of(g))].add(
                g, i, akind, gkind)
        fields = ARCH_FIELDS.get(gkind, [])
        if gkind != akind:
            pass
        else:
            rec_bad = False
            for fld in fields:
                av = a.get(fld, "<MISSING>")
                gv = g.get(fld, "<MISSING>")
                if _eq(av, gv):
                    continue
                hit = None
                for wl in WHITELIST:
                    if wl["match"](fld, g, av, gv):
                        hit = wl["name"]
                        break
                if hit:
                    whitelist_counts[hit] += 1
                    continue
                for pr in PROPOSED:
                    if pr["match"](fld, g, av, gv):
                        proposal_counts[pr["name"]] += 1
                        break
                field_counts[fld] += 1
                if fld not in bad_fields:
                    bad_fields.append(fld)
                groups[(fld, str(g.get("tag", "")), pattern_of(g))].add(
                    g, i, av, gv)
                if gkind in ("exception", "trap") and fld in (
                        "exc_class", "bundle_pc", "slot", "trap_kind",
                        "return_pc"):
                    rec_bad = True
            if bad_fields:
                mismatch_records += 1
                if gkind in ("exception", "trap"):
                    illegal_mismatch_records += 1
                cluster_counts[(tuple(sorted(set(bad_fields))), gkind)] += 1
        if gkind != akind:
            mismatch_records += 1
            if gkind in ("exception", "trap") or akind in ("exception", "trap"):
                illegal_mismatch_records += 1
            cluster_counts[(tuple(["kind"]), gkind)] += 1

    summary = {
        "gold_records": len(gold_rows),
        "actual_records": len(act_rows),
        "arch_records": arch_records,
        "detail_skipped": detail_skipped,
        "mismatch_records": mismatch_records,
        "illegal_mismatch_records": illegal_mismatch_records,
        "kind_counts": dict(kind_counts),
        "field_counts": dict(field_counts),
        "cluster_counts": dict(cluster_counts),
    }
    return summary, groups, dict(whitelist_counts), dict(proposal_counts)


def render_report(summary, groups, whitelist_counts, proposal_counts):
    total = summary["arch_records"]
    rate = (float(summary["mismatch_records"]) / total) if total else 0.0
    lines = []
    lines.append("# NWISA Architectural Trace Comparison Report")
    lines.append("")
    lines.append("Generated by `core/nwisa/tb/compare_trace.py`.")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("- Golden records: **%d**" % summary["gold_records"])
    lines.append("- Actual records: **%d**" % summary["actual_records"])
    lines.append("- Architectural records compared: **%d** "
                 "(detail skipped: %d)" % (total, summary["detail_skipped"]))
    lines.append("- Mismatch records: **%d** (%.2f%%)" %
                 (summary["mismatch_records"], 100.0 * rate))
    lines.append("- Illegal-path (exception/trap) mismatch records: **%d**" %
                 summary["illegal_mismatch_records"])
    lines.append("- Whitelist entries (adjudicated): **%d** (starts empty)" %
                 len(WHITELIST))
    lines.append("")
    if summary["kind_counts"]:
        lines.append("| record kind | count |")
        lines.append("|---|---:|")
        for k in sorted(summary["kind_counts"]):
            lines.append("| %s | %d |" % (k, summary["kind_counts"][k]))
        lines.append("")
    if summary["field_counts"]:
        lines.append("## Per-field mismatch counts")
        lines.append("")
        lines.append("| field | mismatch count |")
        lines.append("|---|---:|")
        for fld, cnt in sorted(summary["field_counts"].items(),
                               key=lambda x: (-x[1], x[0])):
            lines.append("| %s | %d |" % (fld, cnt))
        lines.append("")
    if summary["cluster_counts"]:
        lines.append("## Root-cause clusters")
        lines.append("")
        lines.append("| mismatching fields | kind | records |")
        lines.append("|---|---|---:|")
        for (fset, kind), cnt in sorted(
                summary["cluster_counts"].items(),
                key=lambda kv: (-kv[1], kv[0][1], kv[0][0])):
            lines.append("| %s | %s | %d |" %
                         (", ".join(fset), kind, cnt))
        lines.append("")

    sorted_groups = sorted(
        groups.items(), key=lambda kv: (-kv[1].count, kv[0][0], kv[0][1],
                                       kv[0][2]))
    if rate > 0.20 and sorted_groups:
        lines.append("## BUDGET STOP: >20% systematic mismatch")
        lines.append("")
        lines.append("Mismatch rate %.2f%% exceeds 20%%; reporting top-3 "
                     "systematic groups instead of full dump." % (100.0 * rate))
        lines.append("")
        shown = sorted_groups[:3]
    else:
        shown = sorted_groups
    for (fld, tag, pat), grp in shown:
        lines.append("### `%s` / `%s` / `%s` — count %d" %
                     (fld, tag, pat, grp.count))
        lines.append("")
        lines.append("- classification: needs adjudication (PROPOSED/whitelist "
                     "empty)")
        for ex in grp.examples:
            lines.append("  - idx=%d kind=%s bundle=%s tag=%s golden=%s "
                         "actual=%s" %
                         (ex["idx"], ex["kind"], ex["bundle"], ex["tag"],
                          ex["gv"], ex["av"]))
        lines.append("")
    if rate > 0.20 and len(sorted_groups) > 3:
        lines.append("_(%d other groups suppressed by budget.)_" %
                     (len(sorted_groups) - 3))
        lines.append("")

    lines.append("## Whitelist and PROPOSED Entries")
    lines.append("")
    lines.append("Adjudicated whitelist entries (currently **empty**):")
    if WHITELIST:
        for w in WHITELIST:
            lines.append("- `%s` — hits=%d — %s" %
                         (w["name"], whitelist_counts.get(w["name"], 0),
                          w["justification"]))
    else:
        lines.append("- _(none)_")
    lines.append("")
    lines.append("PROPOSED representation differences (orchestrator adjudicates; "
                 "not applied to pass/fail):")
    if PROPOSED:
        for pr in PROPOSED:
            lines.append("- **PROPOSED** `%s` — would cover %d mismatches — %s"
                         % (pr["name"], proposal_counts.get(pr["name"], 0),
                            pr["justification"]))
    else:
        lines.append("- _(none proposed)_")
    lines.append("")
    lines.append("## Verdict")
    lines.append("")
    if summary["mismatch_records"] == 0:
        lines.append("**VERDICT: PASS — zero architectural trace mismatches**")
    else:
        lines.append("**VERDICT: FAIL — %d mismatch records across %d groups**"
                     % (summary["mismatch_records"], len(groups)))
        if rate > 0.20:
            lines.append("")
            lines.append("**BUDGET STOP — mismatch rate %.2f%% > 20%%**" %
                         (100.0 * rate))
    lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    gold_path = argv[0] if len(argv) > 0 else "golden.jsonl"
    act_path = argv[1] if len(argv) > 1 else "actual.jsonl"
    rep_path = argv[2] if len(argv) > 2 else "NWISA-TRACE-REPORT.md"

    gold_rows = load_jsonl(gold_path)
    act_rows = load_jsonl(act_path)
    try:
        summary, groups, wl_counts, pr_counts = compare(gold_rows, act_rows)
    except ValueError as e:
        sys.stderr.write("%s\n" % e)
        return 2
    report = render_report(summary, groups, wl_counts, pr_counts)
    with open(rep_path, "w") as f:
        f.write(report)
    print("compare_trace: gold=%d actual=%d arch=%d mismatches=%d "
          "illegal_mismatches=%d groups=%d" %
          (summary["gold_records"], summary["actual_records"],
           summary["arch_records"], summary["mismatch_records"],
           summary["illegal_mismatch_records"], len(groups)))
    print("report -> %s" % rep_path)
    return 0 if summary["mismatch_records"] == 0 else 1


if __name__ == "__main__":
    if __package__ in (None, ""):
        _core = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        if _core not in sys.path:
            sys.path.insert(0, _core)
    sys.exit(main())
