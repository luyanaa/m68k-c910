#!/usr/bin/env python3
"""Pass 3 (P3-E) generator/determinism check collector.

Runs the deterministic generator --check commands required by P3-CONTRACT
section 10.2/11.4 (dual surgery, uisa_gen, D1-D4 generators, P3-B surgery)
and emits one machine-readable line per check:
  NWDEC_P3_GENCHECK id=<id> rc=<0|1> cmd="<cmd>"
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKS = [
    ("vendor_surgery", ["python3", "core/generator/vendor_surgery.py",
                        "--check", "--queue", "all"]),
    ("nwisa_surgery", ["python3", "core/generator/nwisa_surgery.py",
                       "--check"]),
    ("uisa_gen", ["python3", "core/generator/uisa_gen.py", "--check"]),
    ("nwisa_uop_map", ["python3", "core/generator/nwisa_uop_map.py",
                       "--check"]),
    ("nwisa_uop_map_golden_selfcheck",
     ["python3", "core/tb/nwisa_uop_map_golden.py", "--selfcheck"]),
    ("d2_gen_fmt_lut", ["python3", "core/tb/d2_gen_fmt_lut.py", "--check"]),
    ("nwisa_gen_d4_directed",
     ["python3", "core/tb/nwisa_gen_d4_directed.py", "--check"]),
    ("nwisa_gen_dlc_matrix",
     ["python3", "core/tb/nwisa_gen_dlc_matrix.py", "--check"]),
    ("nwisa_gen_corpus",
     ["python3", "core/tb/nwisa_gen_corpus.py", "--check"]),
    ("nwisa_dec_tables",
     ["python3", "core/generator/nwisa_dec_tables.py", "--check"]),
    ("p3b_ifu_surgery",
     ["python3", "core/tb/p3b_ifu_surgery.py", "--check"]),
    ("nwisa_p3d_anchor_check",
     ["python3", "core/tb/nwisa_p3d_anchor_check.py"]),
]


def main() -> int:
    rc_all = 0
    for cid, cmd in CHECKS:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        ok = 1 if r.returncode == 0 else 0
        print(f'NWDEC_P3_GENCHECK id={cid} rc={0 if ok else 1} '
              f'cmd="{" ".join(cmd)}"')
        if r.returncode != 0:
            print(r.stdout[-1000:])
            print(r.stderr[-1000:])
            rc_all = 1
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
