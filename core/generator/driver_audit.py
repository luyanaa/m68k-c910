#!/usr/bin/env python3
"""Systematic continuous-assign driver audit for vendor surgery.

For every vendor file touched by the Pass 2b generator, preprocess the file
with Verilator under four define configurations and extract the set of
continuous-assignment LHS expressions.  Every net/expression driven by a
continuous assignment in the baseline (no-define) configuration must also be
driven in every defined configuration; a missing driver means an ifdef/else
wrap accidentally dropped or mis-placed a driver (the pipe0/pipe1 eu_sel
class of bug).

Configurations (contract INTEGRATION3 §7):
  1. baseline     : (no defines)
  2. shadow       : UISA_SHADOW
  3. p2bparallel  : UISA_SHADOW UISA_P2 UISA_P2B
  4. p2bswitch    : UISA_SHADOW UISA_P2 UISA_P2B UISA_P2_SWITCH UISA_P2B_SWITCH

Exit code: 0 if every baseline continuous-assign LHS is driven in every
configuration for every audited file; 1 otherwise; 2 on tool/parse/preprocess
failure.  Standard library only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR_REL_DIR = Path("C910_RTL_FACTORY/gen_rtl/idu/rtl")

AUDIT_FILES = [
    "ct_idu_is_dp.v",
    "ct_idu_is_pipe_entry.v",
    "ct_idu_is_aiq0.v",
    "ct_idu_is_aiq0_entry.v",
    "ct_idu_is_aiq1.v",
    "ct_idu_is_aiq1_entry.v",
    "ct_idu_rf_dp.v",
    "ct_idu_top.v",
]

CONFIGS: list[tuple[str, list[str]]] = [
    ("baseline", []),
    ("shadow", ["UISA_SHADOW"]),
    ("p2bparallel", ["UISA_SHADOW", "UISA_P2", "UISA_P2B"]),
    ("p2bswitch", ["UISA_SHADOW", "UISA_P2", "UISA_P2B",
                   "UISA_P2_SWITCH", "UISA_P2B_SWITCH"]),
]


def preprocess(path: Path, defines: list[str], incdir: Path) -> str:
    cmd = ["verilator", "-E"]
    for d in defines:
        cmd.append(f"+define+{d}")
    cmd += [f"+incdir+{incdir}", str(path)]
    res = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"verilator -E failed for {path} with defines {defines}: "
            f"exit {res.returncode}: {res.stderr.strip()[:500]}"
        )
    return res.stdout


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def continuous_assign_lhs(text: str) -> set[str]:
    """Return normalized continuous-assignment LHS expressions."""
    text = strip_comments(text)
    out: set[str] = set()
    # Verilator -E keeps `line directives; ignore them via comment strip? no,
    # directive lines contain no `assign` normally, but remove to be safe.
    text = re.sub(r"(?m)^\s*`line\b[^\n]*$", "", text)
    for m in re.finditer(r"\bassign\b\s+(.*?)\s*=\s*.*?;", text, flags=re.S):
        lhs = m.group(1)
        # Normalize whitespace inside the LHS expression (bit selects,
        # concatenations, names); preserve the complete driven expression.
        lhs = re.sub(r"\s+", "", lhs)
        out.add(lhs)
    return out


def audit_file(filename: str, vendor_dir: Path, incdir: Path) -> tuple[bool, str, list[tuple[str, list[str]]]]:
    path = vendor_dir / filename
    if not path.exists():
        raise RuntimeError(f"missing vendor file {path}")
    lhs_by_cfg: dict[str, set[str]] = {}
    for cfg_name, defines in CONFIGS:
        pre = preprocess(path, defines, incdir)
        lhs_by_cfg[cfg_name] = continuous_assign_lhs(pre)
    base = lhs_by_cfg["baseline"]
    findings: list[tuple[str, list[str]]] = []
    for cfg_name, _defines in CONFIGS[1:]:
        missing = sorted(base - lhs_by_cfg[cfg_name])
        if missing:
            findings.append((cfg_name, missing))
    return (not findings), filename, findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vendor-dir", type=Path,
                    default=REPO_ROOT / VENDOR_REL_DIR,
                    help="directory containing the vendor .v files")
    ap.add_argument("--incdir", type=Path,
                    default=REPO_ROOT / "core/generated",
                    help="include directory for uisa_defs.v")
    ap.add_argument("--files", nargs="*", default=AUDIT_FILES,
                    help="vendor files to audit")
    ap.add_argument("--quiet", action="store_true",
                    help="print only failures/summary")
    args = ap.parse_args(argv)

    any_fail = False
    try:
        for fname in args.files:
            ok, name, findings = audit_file(fname, args.vendor_dir, args.incdir)
            if ok:
                print(f"OK   {name}: baseline continuous-assign LHS preserved "
                      f"in all 3 defined configs")
            else:
                any_fail = True
                for cfg_name, missing in findings:
                    print(f"FAIL {name}: {len(missing)} baseline continuous-assign "
                          f"LHS net(s) undriven in config {cfg_name}:")
                    for lhs in missing:
                        print(f"       - {lhs}")
    except (RuntimeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if any_fail:
        return 1
    print("AUDIT PASS: no baseline continuous-assign drivers lost in any config")
    return 0


if __name__ == "__main__":
    sys.exit(main())
