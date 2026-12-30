#!/usr/bin/env python3
"""Pass 2d continuous-assign driver audit (INTEGRATION5 §3.2 hard gate).

Audits the 8 vendor files touched by Pass 2d VIQ transport under:
  baseline     : (no defines)
  shadow       : UISA_SHADOW
  p2dparallel  : UISA_SHADOW UISA_P2 UISA_P2B UISA_P2C UISA_P2D
  p2dswitch    : above + P2_SWITCH UISA_P2B_SWITCH UISA_P2C_SWITCH
                 UISA_P2D_SWITCH

Every continuous-assignment LHS driven in the baseline must remain driven in
every defined configuration (no dropped driver behind an ifdef/else wrap).
Reuses the Pass 2b driver_audit preprocessing/parsing helpers.
Exit: 0 pass, 1 missing driver, 2 tool/preprocess error.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "core" / "generator"))

import driver_audit as da  # noqa: E402

AUDIT_FILES = [
    "ct_idu_is_dp.v",
    "ct_idu_is_pipe_entry.v",
    "ct_idu_is_viq0.v",
    "ct_idu_is_viq0_entry.v",
    "ct_idu_is_viq1.v",
    "ct_idu_is_viq1_entry.v",
    "ct_idu_rf_dp.v",
    "ct_idu_top.v",
]
CONFIGS = [
    ("baseline", []),
    ("shadow", ["UISA_SHADOW"]),
    ("p2dparallel", ["UISA_SHADOW", "UISA_P2", "UISA_P2B", "UISA_P2C",
                     "UISA_P2D"]),
    ("p2dswitch", ["UISA_SHADOW", "UISA_P2", "UISA_P2_SWITCH",
                   "UISA_P2B", "UISA_P2B_SWITCH",
                   "UISA_P2C", "UISA_P2C_SWITCH",
                   "UISA_P2D", "UISA_P2D_SWITCH"]),
]
da.CONFIGS = CONFIGS


def main() -> int:
    vendor_dir = REPO_ROOT / da.VENDOR_REL_DIR
    incdir = REPO_ROOT / "core" / "generated"
    any_fail = False
    try:
        for fname in AUDIT_FILES:
            ok, name, findings = da.audit_file(fname, vendor_dir, incdir)
            if ok:
                print(f"OK   {name}: baseline continuous-assign LHS preserved "
                      f"in all {len(CONFIGS) - 1} defined configs")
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
    print(f"AUDIT PASS: no baseline continuous-assign drivers lost in "
          f"{len(CONFIGS) - 1} P2D configs (p2dparallel/p2dswitch)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
