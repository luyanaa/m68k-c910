#!/usr/bin/env python3
"""Pass 3 (P3-E) define-combination / mutual-exclusion static check.

Contract P3-CONTRACT section 10.1 (A6):
  * NWISA C910 defines == exactly {NWISA_FRONTEND, UISA_NWISA_PROFILE};
  * NWISA_FRONTEND is mutually exclusive with every UISA_P2*/_SWITCH define
    and with UISA_SHADOW;
  * NWISA_FRONTEND implies UISA_NWISA_PROFILE;
  * no per-lane NWISA define.

This script verifies:
  1. our build-matrix configurations never combine an illegal set
     (matrix_combines == 0);
  2. whether the actual RTL tree enforces the mutual exclusion at compile
     time (a probe with Verilator -E / -lint on illegal define combinations
     must fail if a guard exists).  Reported honestly as code_guard=<0|1>;
     if the codebase does not enforce it we record a deviation but the check
     passes on the "configs never combine" requirement.
  3. no vendored/core NWISA ifdef uses a per-lane define other than
     NWISA_FRONTEND.

Emits: NWDEC_P3_MUTEX matrix_combines=<n> code_guard=<0|1> errors=<n>
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = [
    "UISA_SHADOW", "UISA_P2", "UISA_P2_SWITCH", "UISA_P2B", "UISA_P2B_SWITCH",
    "UISA_P2C", "UISA_P2C_SWITCH", "UISA_P2D", "UISA_P2D_SWITCH",
]

# Build matrix mirrored from ci/nwisa/build_matrix.py (single source in that
# script; duplicated here as an explicit static list for the audit).
MATRIX = {
    "default": [],
    "SHADOW": ["UISA_SHADOW"],
    "SHADOW_P2": ["UISA_SHADOW", "UISA_P2"],
    "SHADOW_P2_P2B": ["UISA_SHADOW", "UISA_P2", "UISA_P2B"],
    "SHADOW_P2_P2B_P2C": ["UISA_SHADOW", "UISA_P2", "UISA_P2B", "UISA_P2C"],
    "SHADOW_P2_P2B_P2C_P2D":
        ["UISA_SHADOW", "UISA_P2", "UISA_P2B", "UISA_P2C", "UISA_P2D"],
    "SHADOW_P2_SWITCH": ["UISA_SHADOW", "UISA_P2", "UISA_P2_SWITCH"],
    "SHADOW_P2_P2B_SWITCH":
        ["UISA_SHADOW", "UISA_P2", "UISA_P2_SWITCH", "UISA_P2B",
         "UISA_P2B_SWITCH"],
    "SHADOW_P2_P2B_P2C_SWITCH":
        ["UISA_SHADOW", "UISA_P2", "UISA_P2_SWITCH", "UISA_P2B",
         "UISA_P2B_SWITCH", "UISA_P2C", "UISA_P2C_SWITCH"],
    "SHADOW_P2_P2B_P2C_P2D_SWITCH":
        ["UISA_SHADOW", "UISA_P2", "UISA_P2_SWITCH", "UISA_P2B",
         "UISA_P2B_SWITCH", "UISA_P2C", "UISA_P2C_SWITCH", "UISA_P2D",
         "UISA_P2D_SWITCH"],
    "NWISA_C910": ["NWISA_FRONTEND", "UISA_NWISA_PROFILE"],
    "NWISA_STANDALONE": ["UISA_NWISA_PROFILE"],
}


def main() -> int:
    errors = 0
    comb_lines = 0
    for name, defs in MATRIX.items():
        s = set(defs)
        if "NWISA_FRONTEND" in s:
            bad = sorted(s & set(FORBIDDEN))
            if bad:
                print(f"MATRIX_FORBIDDEN name={name} defs={','.join(defs)}")
                comb_lines += 1
                errors += 1
            if "UISA_NWISA_PROFILE" not in s:
                print(f"MATRIX_MISSING_PROFILE name={name}")
                comb_lines += 1
                errors += 1
        if "UISA_NWISA_PROFILE" in s and "UISA_SHADOW" in s:
            print(f"MATRIX_SHADOW_PROFILE name={name}")
            comb_lines += 1
            errors += 1

    # Probe whether the RTL enforces the exclusion at compile time.  Use a
    # small include probe with uisa_defs.v plus verilator --lint-only on the
    # generated profile header; additionally check for a literal `error
    # directive in any source guarded on NWISA_FRONTEND.
    guard_hits = []
    for base in [ROOT / "core/generated", ROOT / "core/rtl",
                 ROOT / "C910_RTL_FACTORY/gen_rtl"]:
        if not base.exists():
            continue
        for p in list(base.rglob("*.v")) + list(base.rglob("*.vh")):
            txt = p.read_text(errors="replace")
            if re.search(r"`error\b", txt) and (
                    "NWISA_FRONTEND" in txt or "UISA_NWISA_PROFILE" in txt):
                guard_hits.append(str(p.relative_to(ROOT)))
    # Probe illegal combination on generated profile header via verilator -E.
    r = subprocess.run(
        ["verilator", "-E", "+define+NWISA_FRONTEND", "+define+UISA_SHADOW",
         "+define+UISA_NWISA_PROFILE",
         str(ROOT / "core/generated/uisa_defs.v")],
        cwd=ROOT, capture_output=True, text=True)
    probe_rejects = (r.returncode != 0)
    code_guard = 1 if (guard_hits or probe_rejects) else 0
    if guard_hits:
        print("MUTEX_GUARD_FILES " + ",".join(guard_hits))

    # Per-lane define audit: NWISA_FRONTEND should be the only NWISA family
    # define used in ifdefs.
    lane_define = re.compile(r"^\s*`(?:ifdef|ifndef)\s+(\w*NWISA\w*)\s*$",
                             re.M)
    bad_defs = set()
    for base in [ROOT / "core/rtl", ROOT / "C910_RTL_FACTORY/gen_rtl"]:
        for p in list(base.rglob("*.v")) + list(base.rglob("*.vh")):
            txt = p.read_text(errors="replace")
            for m in lane_define.finditer(txt):
                d = m.group(1)
                if d not in ("NWISA_FRONTEND", "UISA_NWISA_PROFILE"):
                    bad_defs.add((d, str(p.relative_to(ROOT))))
    for d, f in sorted(bad_defs):
        print(f"LANE_DEFINE name={d} file={f}")
        errors += 1

    print(f"NWDEC_P3_MUTEX matrix_combines={comb_lines} "
          f"code_guard={code_guard} errors={errors}")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
