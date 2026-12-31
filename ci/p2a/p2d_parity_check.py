#!/usr/bin/env python3
"""Pass 2d workload parity + zero-violation log gate.

For each case in the Pass 2d matrix, compares `p2dparallel` and `p2dswitch`
simulation logs:
  * UISA_MON FINAL total_valid must be identical (workload parity) and
    divergence must be 0; UISA_MON error_count must also be identical across
    the two builds (pre-existing shadow-monitor false positives such as
    S-mode sfence.vma are reported, not hidden).
  * No UISA_P2DDET VIOLATION / UISA_P2DPAIR VIOLATION lines.
  * Every UISA_P2DDET FINAL line has errors=0 type_viol=0, and the aggregate
    compares/errors/type_viol per pipe are identical across the two builds.
  * Every UISA_P2DPAIR FINAL line has errors=0, and the per queue/site
    aggregate count/error sums are identical across the two builds.
  * UISA_P2D_Q9 observation counters (trig/conflict/cnt9 per queue/pipe) are
    identical across the two builds (legacy-vs-switch Q8 corner observation
    parity, contract §3.4).

Usage: p2d_parity_check.py [case ...]
Environment: LOGDIR (default <repo>/ci/p2a/logs), BUILD_A/B
Exit: 0 PASS, 1 failure/missing log.
"""
from __future__ import annotations

import os
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOGDIR = Path(os.environ.get("LOGDIR", ROOT / "ci/p2a/logs"))
BUILDS_A = os.environ.get("BUILD_A", "p2dparallel")
BUILDS_B = os.environ.get("BUILD_B", "p2dswitch")

DEFAULT_CASES = [
    "hello_world", "ISA_IMAC", "csr", "MMU", "ISA_FP", "ISA_AMO",
    "ISA_BARRIER", "ISA_THEAD", "cache_op",
    "p2c_lsu_replay", "p2c_sc_directed", "p2c_unalign_split",
    "p2c_amo_fence_cache", "p2c_tlb_busy",
    "p2d_fp_matrix", "p2d_fp_convert", "p2d_fp_fma_chain",
    "p2d_viq_fill", "p2d_viq_dlb", "p2d_vdiv_busy", "p2d_q9_corner",
    "p2d_viq_fp_stress",
]

MON_RE = re.compile(r"UISA_MON FINAL total_valid=(\d+) error_count=(\d+) divergence=(\d+)")
DET_RE = re.compile(
    r"^UISA_P2DDET FINAL pipe=(\d+) compares=(\d+) errors=(\d+) type_viol=(\d+)")
PAIR_RE = re.compile(
    r"^UISA_P2DPAIR FINAL queue=(\w+) pipe=(\d+) site=(\S+) count=(\d+) errors=(\d+)")
Q9_RE = re.compile(
    r"^UISA_P2D_Q9 queue=(\w+) pipe=(\d+) trig=(\d+) conflict=(\d+) cnt9=(\d+)")


def parse_log(path: Path):
    res = {
        "mon": None, "det": defaultdict(lambda: [0, 0, 0]),
        "pair": defaultdict(lambda: [0, 0]), "q9": {},
        "errors": [],
    }
    if not path.exists():
        res["errors"].append("missing log")
        return res
    text = path.read_text(errors="replace")
    mons = MON_RE.findall(text)
    if not mons:
        res["errors"].append("missing UISA_MON FINAL")
    elif len(mons) != 1:
        res["errors"].append(f"unexpected UISA_MON count {len(mons)}")
    else:
        res["mon"] = tuple(map(int, mons[0]))
        if res["mon"][2] != 0:
            res["errors"].append(f"UISA_MON divergence={res['mon'][2]}")
    if "UISA_P2DDET VIOLATION" in text or "UISA_P2DPAIR VIOLATION" in text:
        res["errors"].append("VIOLATION line present")
    det_seen = {6: 0, 7: 0}
    for line in text.splitlines():
        if line.startswith("UISA_P2DDET FINAL"):
            m = DET_RE.match(line)
            if not m:
                res["errors"].append(f"malformed P2DDET FINAL: {line[:80]}")
                continue
            p, c, e, t = map(int, m.groups())
            if p not in (6, 7):
                res["errors"].append(f"bad P2DDET pipe={p}")
                continue
            det_seen[p] += 1
            res["det"][p][0] += c
            res["det"][p][1] += e
            res["det"][p][2] += t
            if e != 0 or t != 0:
                res["errors"].append(f"P2DDET errors={e} type_viol={t}: {line[:80]}")
        elif line.startswith("UISA_P2DPAIR FINAL"):
            m = PAIR_RE.match(line)
            if not m:
                res["errors"].append(f"malformed P2DPAIR FINAL: {line[:80]}")
                continue
            q, p, site, cnt, err = m.groups()
            key = f"{q}/{site}"
            res["pair"][key][0] += int(cnt)
            res["pair"][key][1] += int(err)
            if int(err) != 0:
                res["errors"].append(f"P2DPAIR errors={err}: {line[:80]}")
        elif line.startswith("UISA_P2D_Q9"):
            m = Q9_RE.match(line)
            if not m:
                res["errors"].append(f"malformed P2D_Q9: {line[:80]}")
                continue
            q, p, trig, conf, c9 = m.groups()
            res["q9"][f"{q}/{p}"] = (int(trig), int(conf), int(c9))
    for p in (6, 7):
        if det_seen[p] == 0:
            res["errors"].append(f"missing UISA_P2DDET FINAL pipe={p}")
    return res


def main(argv):
    cases = argv[1:] or DEFAULT_CASES
    fail = 0
    print(f"{'CASE':24s} {'total_valid':>12s} {'parity':>8s} {'status':>8s} note")
    for c in cases:
        a = parse_log(LOGDIR / f"{BUILDS_A}__{c}.sim.log")
        b = parse_log(LOGDIR / f"{BUILDS_B}__{c}.sim.log")
        notes = []
        if a["errors"]:
            notes.append(f"{BUILDS_A}: " + "; ".join(a["errors"]))
        if b["errors"]:
            notes.append(f"{BUILDS_B}: " + "; ".join(b["errors"]))
        tv_a = a["mon"][0] if a["mon"] else 0
        tv_b = b["mon"][0] if b["mon"] else 0
        parity = (not a["errors"]) and (not b["errors"]) and a["mon"] == b["mon"] \
            and dict(a["det"]) == dict(b["det"]) and dict(a["pair"]) == dict(b["pair"]) \
            and a["q9"] == b["q9"]
        if a["mon"] and b["mon"] and tv_a != tv_b:
            notes.append(f"total_valid mismatch {tv_a} vs {tv_b}")
        if a["mon"] and b["mon"] and a["mon"][1] != b["mon"][1]:
            notes.append(f"UISA_MON error_count mismatch {a['mon'][1]} vs {b['mon'][1]}")
        if a["mon"] and b["mon"] and a["mon"][1] != 0 and a["mon"] == b["mon"]:
            notes.append(
                f"UISA_MON error_count={a['mon'][1]} (identical across builds; "
                f"pre-existing shadow-monitor false positive)")
        if dict(a["det"]) != dict(b["det"]):
            notes.append("P2DDET counters differ across builds")
        if dict(a["pair"]) != dict(b["pair"]):
            notes.append("P2DPAIR counters differ across builds")
        if a["q9"] != b["q9"]:
            notes.append("P2D_Q9 counters differ across builds")
        status = "PASS" if parity else "FAIL"
        if status == "FAIL":
            fail += 1
        print(f"{c:24s} {tv_a:6d}/{tv_b:<6d} {('EQ' if parity else 'NE'):>8s} "
              f"{status:>8s} {'; '.join(notes)}")
    if fail:
        print(f"P2D PARITY CHECK FAIL: {fail} case(s)")
        return 1
    print(f"P2D PARITY CHECK PASS: {len(cases)} cases; total_valid parity, "
          f"counters parity and zero detector/pairing violations")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
