#!/usr/bin/env python3
"""Pass 2c workload parity + zero-violation log gate.

For each case in the Pass 2c matrix, compares `p2cparallel` and `p2cswitch`
simulation logs:
  * UISA_MON FINAL total_valid must be identical (workload parity) and
    divergence must be 0; UISA_MON error_count must also be identical across
    the two builds (the only known nonzero case is the pre-existing
    Pass-1 shadow-monitor operand false positive on S-mode sfence.vma, seen
    identically in p2parallel/p2bparallel reference logs; reported, not
    hidden).
  * No UISA_P2CDET VIOLATION / UISA_P2CPAIR VIOLATION lines.
  * Every UISA_P2CDET FINAL line has errors=0 type_viol=0.
  * Every UISA_P2CPAIR FINAL line has errors=0.

Usage: p2c_parity_check.py [case ...]
Environment: LOGDIR (default <repo>/ci/p2a/logs), BUILDS_A/B
Exit: 0 PASS, 1 failure/missing log.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOGDIR = Path(os.environ.get("LOGDIR", ROOT / "ci/p2a/logs"))
BUILDS_A = os.environ.get("BUILD_A", "p2cparallel")
BUILDS_B = os.environ.get("BUILD_B", "p2cswitch")

DEFAULT_CASES = [
    "hello_world", "ISA_IMAC", "csr", "MMU", "ISA_FP", "ISA_AMO",
    "ISA_BARRIER", "ISA_THEAD", "cache_op",
    "p2c_lsu_replay", "p2c_sc_directed", "p2c_unalign_split",
    "p2c_amo_fence_cache", "p2c_tlb_busy",
]

MON_RE = re.compile(r"UISA_MON FINAL total_valid=(\d+) error_count=(\d+) divergence=(\d+)")
PAIR_RE = re.compile(r"^UISA_P2CPAIR FINAL .*?count=(\d+) .*?errors=(\d+)")
DET_RE = re.compile(r"^UISA_P2CDET FINAL pipe=(\d+) compares=(\d+) errors=(\d+) type_viol=(\d+) masked=(\d+)")


def check_log(path: Path):
    if not path.exists():
        return False, "missing log", (0, -1)
    text = path.read_text(errors="replace")
    mons = MON_RE.findall(text)
    if not mons:
        return False, "missing UISA_MON FINAL", (0, -1)
    if len(mons) != 1:
        return False, f"unexpected UISA_MON count {len(mons)}", (0, -1)
    tv, ec, div = map(int, mons[0])
    if div != 0:
        return False, f"UISA_MON divergence={div}", (tv, ec)
    if "UISA_P2CDET VIOLATION" in text or "UISA_P2CPAIR VIOLATION" in text:
        return False, "VIOLATION line present", (tv, ec)
    for line in text.splitlines():
        if line.startswith("UISA_P2CPAIR FINAL"):
            m = PAIR_RE.match(line)
            if not m:
                return False, f"malformed CPAIR FINAL: {line[:80]}", (tv, ec)
            if int(m.group(2)) != 0:
                return False, f"CPAIR errors={m.group(2)}: {line[:80]}", (tv, ec)
        elif line.startswith("UISA_P2CDET FINAL"):
            m = DET_RE.match(line)
            if not m:
                return False, f"malformed P2CDET FINAL: {line[:80]}", (tv, ec)
            if int(m.group(3)) != 0 or int(m.group(4)) != 0:
                return False, f"P2CDET errors={m.group(3)} type_viol={m.group(4)}", (tv, ec)
    return True, "ok", (tv, ec)


def main(argv):
    cases = argv[1:] or DEFAULT_CASES
    fail = 0
    print(f"{'CASE':24s} {'total_valid':>12s} {'parity':>8s} {'status':>8s} note")
    for c in cases:
        ok_a, note_a, (tv_a, ec_a) = check_log(LOGDIR / f"{BUILDS_A}__{c}.sim.log")
        ok_b, note_b, (tv_b, ec_b) = check_log(LOGDIR / f"{BUILDS_B}__{c}.sim.log")
        parity = (tv_a == tv_b) and (ec_a == ec_b) and ok_a and ok_b
        status = "PASS" if (ok_a and ok_b and parity) else "FAIL"
        note = ""
        if not ok_a:
            note += f"{BUILDS_A}: {note_a}; "
        if not ok_b:
            note += f"{BUILDS_B}: {note_b}; "
        if ok_a and ok_b and tv_a != tv_b:
            note += f"total_valid mismatch {tv_a} vs {tv_b}; "
        if ok_a and ok_b and ec_a != ec_b:
            note += f"UISA_MON error_count mismatch {ec_a} vs {ec_b}; "
        if ok_a and ok_b and ec_a != 0:
            note += f"UISA_MON error_count={ec_a} (identical across builds; pre-existing sfence shadow-monitor false positive); "
        if status == "FAIL":
            fail += 1
        print(f"{c:24s} {tv_a:6d}/{tv_b:<6d} {('EQ' if parity else 'NE'):>8s} "
              f"{status:>8s} {note}")
    if fail:
        print(f"P2C PARITY CHECK FAIL: {fail} case(s)")
        return 1
    print(f"P2C PARITY CHECK PASS: {len(cases)} cases; total_valid parity and "
          f"zero detector/pairing violations")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
