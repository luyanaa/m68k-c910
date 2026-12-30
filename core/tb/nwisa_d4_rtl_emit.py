#!/usr/bin/env python3
"""Drive the D4 mapper testbench (D3 decode -> ct_nwisa_uop_map) and emit map
JSONL in the D1 harness schema (core/tb/nwisa_harness_README.md section 3.3).

Independently additive D4 harness; does not modify D1/D2/D3 files.  Input is a
D1 vector JSONL (nwisa_corpus.jsonl / nwisa_dlc_matrix.jsonl / D4 directed
vectors).  Output rows:
  {"case_id": ..., "map": {"macro_t": {...}, "uops": [...]}}
or map:null for compile/null-bundle rows (schema alignment with
nwisa_golden_emit.py).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import nwisa_uop_map_golden as MG  # noqa: E402


def _load_rows(path):
    rows = []
    with open(path, "r") as f:
        for ln, line in enumerate(f, 1):
            s = line.strip()
            if not s:
                continue
            try:
                rows.append(json.loads(s))
            except ValueError as e:
                raise AssertionError("%s:%d invalid JSON: %s" % (path, ln, e))
    return rows


def _pc_hex(v):
    if v is None:
        v = "0x80000000"
    if isinstance(v, str):
        return format(int(v, 0), "x")
    return format(int(v), "x")


def _le_hex(bundle_hex):
    if len(bundle_hex) % 2 != 0:
        raise AssertionError("odd-length bundle_hex")
    pairs = [bundle_hex[i:i + 2] for i in range(0, len(bundle_hex), 2)]
    return "".join(reversed(pairs))


def unpack_fields(fields, layout, value):
    out = {}
    for name, width in fields:
        off, _ = layout[name]
        out[name] = (value >> off) & ((1 << width) - 1)
    return out


def run_tb(rows, vvp_path, tmp_dir):
    stim_path = os.path.join(tmp_dir, "d4_map_stim.txt")
    out_path = os.path.join(tmp_dir, "d4_map_tb_out.txt")
    need = []
    with open(stim_path, "w") as f:
        for idx, row in enumerate(rows):
            cid = row.get("case_id")
            bh = row.get("bundle_hex")
            if bh is None or row.get("expect") == "compile":
                continue
            data = bytes.fromhex(bh) if isinstance(bh, str) else bytes(bh)
            len_b = row.get("len_bytes")
            if len_b is None:
                len_b = len(data)
            f.write("%d %s %d %s\n" % (idx, _pc_hex(row.get("pc")),
                                       int(len_b), _le_hex(data.hex())))
            need.append((idx, cid))
    p = subprocess.run(["vvp", vvp_path,
                        "+IN=" + stim_path, "+OUT=" + out_path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stdout)
        sys.stderr.write(p.stderr)
        raise AssertionError("vvp exited rc=%d" % p.returncode)
    m = None
    for line in p.stdout.splitlines():
        mm = re.match(r"NWDEC_D4_MAPTB FINAL cases=(\d+) invariant_errors=(\d+)"
                      r"(?: invariant_checks=(\d+))?", line.strip())
        if mm:
            m = mm
    if m is None:
        sys.stderr.write(p.stdout)
        raise AssertionError("testbench FINAL line missing")
    tb_cases = int(m.group(1))
    inv_errors = int(m.group(2))
    inv_checks = int(m.group(3)) if m.group(3) is not None else 0
    if tb_cases != len(need):
        raise AssertionError("testbench cases=%d expected=%d"
                             % (tb_cases, len(need)))
    if inv_errors != 0:
        raise AssertionError("mapper invariant assertions failed: errors=%d"
                             % inv_errors)

    results = {}
    with open(out_path, "r") as f:
        for line in f:
            toks = line.split()
            if not toks or toks[0] != "R":
                continue
            idx = int(toks[1])
            if len(toks) < 5:
                raise AssertionError("short TB output line: %r" % line)
            macro_t = unpack_fields(MG.MACRO_FIELDS_NWISA,
                                    MG.MACRO_LAYOUT_NWISA,
                                    int(toks[2], 16))
            n_pieces = int(toks[3])
            n_scratch = int(toks[4])
            uop_toks = toks[5:]
            if len(uop_toks) != n_pieces:
                raise AssertionError("idx %d uop count %d != n_pieces %d"
                                     % (idx, len(uop_toks), n_pieces))
            uops = []
            for t in uop_toks:
                uops.append(unpack_fields(MG.LUOP_FIELDS_NWISA,
                                          MG.LUOP_LAYOUT_NWISA,
                                          int(t, 16)))
            results[idx] = {
                "macro_t": macro_t,
                "uops": uops,
                "_n_scratch": n_scratch,
            }
    missing = [i for i, _ in need if i not in results]
    if missing:
        raise AssertionError("missing TB results for idx=%r" % missing[:5])
    return results, inv_errors, inv_checks


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--vvp", required=True,
                    help="precompiled testbench vvp (iverilog -g2001)")
    ap.add_argument("--tmp-dir", default=None)
    args = ap.parse_args(argv)

    rows = _load_rows(args.input)
    tmp_base = (args.tmp_dir or os.environ.get("TMPDIR") or "/tmp/opencode")
    os.makedirs(tmp_base, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="nwd4m_", dir=tmp_base)
    results, inv_errors, inv_checks = run_tb(rows, args.vvp, tmp_dir)

    out_rows = []
    for idx, row in enumerate(rows):
        cid = row.get("case_id")
        if not isinstance(cid, str) or not cid:
            raise AssertionError("input row missing case_id")
        if idx in results:
            r = results[idx]
            m = {"macro_t": r["macro_t"], "uops": r["uops"]}
        else:
            m = None
        out_rows.append({"case_id": cid, "map": m})
    out_rows.sort(key=lambda r: r["case_id"])
    with open(args.output, "w") as f:
        for r in out_rows:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")
    print("nwisa_d4_map_rtl_emit OK cases=%d rtl_cases=%d invariant_errors=%d "
          "invariant_checks=%d"
          % (len(out_rows), len(results), inv_errors, inv_checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
