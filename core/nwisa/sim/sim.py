#!/usr/bin/env python3
"""NWISA simulator CLI: Bundle IR JSON -> trace JSONL."""

from __future__ import annotations

import os
import sys

if __package__ in (None, ""):
    _core = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    if _core not in sys.path:
        sys.path.insert(0, _core)
    __package__ = "nwisa.sim"

from .trace import write_trace          # noqa: E402
from .simulator import Simulator        # noqa: E402


def main(argv=None):
    import argparse
    import json
    ap = argparse.ArgumentParser(description="NWISA sequential reference model")
    ap.add_argument("ir_json")
    ap.add_argument("-o", "--output", default=None)
    ap.add_argument("--init", default=None)
    ap.add_argument("--tag", default="")
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--max-steps", type=int, default=100000)
    args = ap.parse_args(argv)
    with open(args.ir_json, "r") as f:
        program = json.load(f)
    init = None
    if args.init:
        with open(args.init, "r") as f:
            init = json.load(f)
    sim = Simulator(program, init=init, tag=args.tag,
                    emit_detail=args.detail)
    records = sim.run(max_steps=args.max_steps)
    if args.output:
        write_trace(records, args.output)
    else:
        for r in records:
            from .trace import record_to_line
            sys.stdout.write(record_to_line(r) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
