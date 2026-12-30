"""Feature coverage matrix analyzer (spec-table derived).

Scans .nwisa sources for operation tokens (before pseudo expansion) and
reports coverage against the required matrix derived from SPEC.OPS:
  * every operation mnemonic;
  * every size variant of every operation;
  * every cmp condition x size;
  * every allowed modifier suffix on every operation that accepts it;
  * every guardable operation has at least one guarded instance.
"""

from __future__ import annotations

import re

from nwisa.spec import nwisa_spec as SPEC

_GUARD_RE = re.compile(r"^\(\s*!?\s*p\d+\s*\)\s*(.*)$")
_LABEL_DECL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\s*:\s*$")


def scan_operations(text):
    """Return list of dicts for operation lines found in a .nwisa source."""
    rows = []
    for raw in text.splitlines():
        line = raw
        # strip comments as the parser does
        cut = len(line)
        for marker in ("#", "//"):
            i = line.find(marker)
            if i >= 0:
                cut = min(cut, i)
        line = line[:cut].strip()
        if not line:
            continue
        if line == ";;":
            continue
        if line.startswith("."):
            continue
        if _LABEL_DECL_RE.match(line):
            continue
        guard = None
        m = _GUARD_RE.match(line)
        if m:
            guard = True
            line = m.group(1).strip()
        parts = line.split(None, 1)
        if not parts:
            continue
        token = parts[0]
        try:
            entry, cond, size, suffixes = SPEC.split_token(token)
        except SPEC.SpecError:
            continue
        rows.append({
            "mnemonic": entry["mnemonic"],
            "cond": cond,
            "size": size,
            "suffixes": tuple(suffixes),
            "guarded": guard,
        })
    return rows


def required_matrix():
    req_ops = []
    req_cmp = []
    req_mods = []
    req_guards = []
    for entry in SPEC.OPS:
        mn = entry["mnemonic"]
        if mn == "cmp":
            for cond in entry["conds"]:
                for sz in entry["sizes"]:
                    req_cmp.append("%s.%s.%s" % (mn, cond, sz))
        elif entry["sizes"]:
            for sz in entry["sizes"]:
                req_ops.append("%s.%s" % (mn, sz))
        else:
            req_ops.append(mn)
        for mod in entry["modifiers"]:
            req_mods.append("%s.%s" % (mn, mod))
        if entry["guard_allowed"]:
            req_guards.append(mn)
    return sorted(req_ops), sorted(req_cmp), sorted(req_mods), sorted(req_guards)


def compute_coverage(case_sources):
    """case_sources: list of (case_name, text).  Returns matrix dict."""
    req_ops, req_cmp, req_mods, req_guards = required_matrix()
    obs_ops = set()
    obs_cmp = set()
    obs_mods = set()
    obs_guards = set()
    case_by_item = {}
    for name, text in case_sources:
        for row in scan_operations(text):
            mn = row["mnemonic"]
            cond = row["cond"]
            sz = row["size"]
            if mn == "cmp":
                key = "%s.%s.%s" % (mn, cond, sz)
                obs_cmp.add(key)
                case_by_item.setdefault(key, name)
            elif sz is not None:
                key = "%s.%s" % (mn, sz)
                obs_ops.add(key)
                case_by_item.setdefault(key, name)
            else:
                obs_ops.add(mn)
                case_by_item.setdefault(mn, name)
            for mod in row["suffixes"]:
                mkey = "%s.%s" % (mn, mod)
                obs_mods.add(mkey)
                case_by_item.setdefault(mkey, name)
            if row["guarded"]:
                obs_guards.add(mn)
                case_by_item.setdefault("guard:" + mn, name)

    gaps = []
    for key in req_ops:
        if key not in obs_ops:
            gaps.append("op:" + key)
    for key in req_cmp:
        if key not in obs_cmp:
            gaps.append("cmp:" + key)
    for key in req_mods:
        if key not in obs_mods:
            gaps.append("mod:" + key)
    for key in req_guards:
        if key not in obs_guards:
            gaps.append("guard:" + key)

    return {
        "spec_version": SPEC.SPEC_VERSION,
        "feature_cases": sorted(name for name, _ in case_sources),
        "required_count": {
            "op_size": len(req_ops),
            "cmp_cond_size": len(req_cmp),
            "modifiers": len(req_mods),
            "guardable": len(req_guards),
        },
        "covered_count": {
            "op_size": len(obs_ops & set(req_ops)),
            "cmp_cond_size": len(obs_cmp & set(req_cmp)),
            "modifiers": len(obs_mods & set(req_mods)),
            "guardable": len(obs_guards & set(req_guards)),
        },
        "required": {
            "op_size": req_ops,
            "cmp_cond_size": req_cmp,
            "modifiers": req_mods,
            "guardable": req_guards,
        },
        "covered": {
            "op_size": sorted(obs_ops & set(req_ops)),
            "cmp_cond_size": sorted(obs_cmp & set(req_cmp)),
            "modifiers": sorted(obs_mods & set(req_mods)),
            "guardable": sorted(obs_guards & set(req_guards)),
        },
        "gaps": sorted(gaps),
        "item_case": {k: case_by_item[k] for k in sorted(case_by_item)},
    }
