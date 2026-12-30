"""Trace JSONL I/O for the NWISA SRM (toolchain-design §2.3)."""

from __future__ import annotations

import json


def record_to_line(rec):
    return json.dumps(rec, separators=(",", ":"), ensure_ascii=True)


def trace_to_jsonl(records):
    return "".join(record_to_line(r) + "\n" for r in records)


def write_trace(records, path):
    with open(path, "w") as f:
        f.write(trace_to_jsonl(records))


def load_trace(path):
    rows = []
    with open(path, "r") as f:
        for line in f:
            s = line.strip()
            if s:
                rows.append(json.loads(s))
    return rows


def run_to_jsonl(program, init=None, tag="", emit_detail=False, catalog=None,
                 max_steps=100000):
    from .simulator import Simulator
    sim = Simulator(program, init=init, tag=tag, emit_detail=emit_detail,
                    catalog=catalog)
    records = sim.run(max_steps=max_steps)
    return trace_to_jsonl(records), records
