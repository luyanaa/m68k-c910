#!/usr/bin/env python3
"""P3-B lane: compare tb_p3b_splice observed BFI frames with golden."""
import argparse
import json
import re
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--expected", required=True)
    ap.add_argument("--observed", required=True)
    ap.add_argument("--sim-log", default=None)
    args = ap.parse_args()

    with open(args.expected, "r", encoding="utf-8") as f:
        exp = json.load(f)
    exp_frames = exp["frames"]

    obs = []
    seen_end = False
    with open(args.observed, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line == "END":
                seen_end = True
                continue
            if not line:
                continue
            parts = line.split()
            if parts[0] != "FRAME" or len(parts) != 6:
                print("bad observed line: %r" % line)
                return 2
            pc = int(parts[1], 16)
            ln = int(parts[2])
            evld = int(parts[3])
            evec = int(parts[4])
            data = int(parts[5], 16)
            obs.append({"pc": pc, "len": ln, "evld": evld,
                        "evec": evec, "data": data})

    errors = 0
    if not seen_end:
        print("P3B_SPLICE_CHECK error missing END")
        errors += 1
    if len(obs) != len(exp_frames):
        print("P3B_SPLICE_CHECK frame count mismatch obs=%d exp=%d" %
              (len(obs), len(exp_frames)))
        errors += 1
    for i, (o, e) in enumerate(zip(obs, exp_frames)):
        mismatch = []
        if o["pc"] != e["pc"]:
            mismatch.append("pc obs=%x exp=%x" % (o["pc"], e["pc"]))
        if o["len"] != e["len"]:
            mismatch.append("len obs=%d exp=%d" % (o["len"], e["len"]))
        if o["evld"] != e["evld"]:
            mismatch.append("evld obs=%d exp=%d" % (o["evld"], e["evld"]))
        if o["evec"] != e["evec"]:
            mismatch.append("evec obs=%d exp=%d" % (o["evec"], e["evec"]))
        if e["kind"] == "normal":
            if e["data"] is None or o["data"] != int(e["data"], 16):
                mismatch.append("data")
        elif e["kind"] == "dlc01":
            if (o["data"] & 0xFFFFFFFF) != int(e["data"], 16):
                mismatch.append("dlc01_data")
        # fetch-exc / misalign frame data is don't-care
        if mismatch:
            errors += 1
            print("P3B_SPLICE_CHECK frame %d kind=%s: %s" %
                  (i, e["kind"], ", ".join(mismatch)))

    meta = exp.get("stats", {})
    if args.sim_log:
        log = open(args.sim_log, "r", encoding="utf-8", errors="replace").read()
        m = re.search(r"P3B_SPLICE TB_SUMMARY frames=(\d+) beats=(\d+) "
                      r"fetch_stall=(\d+) bfi_stall=(\d+) exc=(\d+) "
                      r"dlc01=(\d+) misalign=(\d+) checks=(\d+) "
                      r"violations=(\d+)", log)
        if not m:
            print("P3B_SPLICE_CHECK error TB_SUMMARY not found")
            errors += 1
        else:
            got = {
                "frames": int(m.group(1)), "beats": int(m.group(2)),
                "fetch_stall": int(m.group(3)), "bfi_stall": int(m.group(4)),
                "exc": int(m.group(5)), "dlc01": int(m.group(6)),
                "misalign": int(m.group(7)), "checks": int(m.group(8)),
                "violations": int(m.group(9)),
            }
            if got["violations"] != 0:
                print("P3B_SPLICE_CHECK error violations=%d" %
                      got["violations"])
                errors += 1
            if got["frames"] != len(exp_frames):
                print("P3B_SPLICE_CHECK error TB frames=%d exp=%d" %
                      (got["frames"], len(exp_frames)))
                errors += 1
            if got["beats"] != meta.get("beats"):
                print("P3B_SPLICE_CHECK error TB beats=%d exp=%d" %
                      (got["beats"], meta.get("beats")))
                errors += 1
            if got["fetch_stall"] < meta.get("min_fetch_stall", 0):
                print("P3B_SPLICE_CHECK error fetch_stall=%d < min=%d" %
                      (got["fetch_stall"], meta.get("min_fetch_stall", 0)))
                errors += 1
            exp_exc_total = meta.get("exc_frames", 0) + meta.get("misalign_frames", 0)
            if got["exc"] != exp_exc_total:
                print("P3B_SPLICE_CHECK error exc=%d exp=%d" %
                      (got["exc"], exp_exc_total))
                errors += 1
            if got["dlc01"] != meta.get("dlc01_frames"):
                print("P3B_SPLICE_CHECK error dlc01=%d exp=%d" %
                      (got["dlc01"], meta.get("dlc01_frames")))
                errors += 1
            if got["misalign"] != meta.get("misalign_frames"):
                print("P3B_SPLICE_CHECK error misalign=%d exp=%d" %
                      (got["misalign"], meta.get("misalign_frames")))
                errors += 1
        if "TB_P3B_SPLICE PASS" not in log:
            print("P3B_SPLICE_CHECK error TB did not PASS")
            errors += 1
        mp = re.search(r"P3B_PRED FINAL checks=(\d+) errors=(\d+)", log)
        if not mp or int(mp.group(2)) != 0:
            print("P3B_SPLICE_CHECK error pred checks failed")
            errors += 1

    print("P3B_SPLICE_CHECK frames=%d errors=%d" %
          (len(obs), errors))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
