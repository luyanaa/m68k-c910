#!/usr/bin/env python3
"""Run the independent Python golden model over vectors.hex -> golden_out.jsonl.

Imports core/generator/golden_rv64.py via sys.path; never reimplements decode.
Input line format: see vectors.hex header.
Output: one JSON object per vector: {"idx":..,"layer":..,"tag":.., <golden fields>}
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
GEN = os.path.join(ROOT, "core", "generator")
if GEN not in sys.path:
    sys.path.insert(0, GEN)

import golden_rv64  # noqa: E402


def parse_vectors(path):
    rows = []
    with open(path, "r") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            toks = s.split()
            if len(toks) < 11:
                raise ValueError("bad vector line: %r" % line)
            rows.append({
                "op": int(toks[0], 16),
                "length4": int(toks[1]),
                "role": int(toks[2]),
                "inst_type": int(toks[3], 16),
                "split": int(toks[4]),
                "fs": int(toks[5]),
                "frm": int(toks[6]),
                "vill": int(toks[7]),
                "cskyee": int(toks[8]),
                "layer": int(toks[9]),
                "tag": toks[10],
            })
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    inp = argv[0] if len(argv) > 0 else "vectors.hex"
    outp = argv[1] if len(argv) > 1 else "golden_out.jsonl"
    rows = parse_vectors(inp)
    with open(outp, "w") as fo:
        for idx, v in enumerate(rows):
            ctx = {
                "fs": v["fs"],
                "frm": v["frm"],
                "vill": bool(v["vill"]),
                "cskyee": bool(v["cskyee"]),
            }
            res = golden_rv64.decode(v["op"], bool(v["length4"]), ctx, v["role"])
            out = {"idx": idx, "layer": v["layer"], "tag": v["tag"]}
            out.update(res)
            fo.write(json.dumps(out, separators=(",", ":")) + "\n")
    print("golden decoded %d vectors -> %s" % (len(rows), outp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
