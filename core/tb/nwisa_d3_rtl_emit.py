#!/usr/bin/env python3
"""Drive the D3 NWISA decode core RTL testbench and emit D3 JSONL.

Additive D3 verification harness (does not modify D1 files).  Input is a D1
vector JSONL (nwisa_dlc_matrix.jsonl / nwisa_corpus.jsonl or any row list with
case_id + bundle_hex + pc + len_bytes).  Produces the D3 RTL JSONL schema
documented in core/tb/nwisa_harness_README.md section 3.2:

  {"case_id": ..., "decode": {DBR fields + "cor":[...]}}

Compile/row-less cases (bundle_hex null or expect=="compile") emit
"decode": null so the comparator schema aligns with nwisa_golden_emit.py.

The testbench (core/tb/tb_nwisa_decode_core.v) is compiled separately with
iverilog -g2001; this script writes a compact stimulus file, runs vvp, parses
the result lines, unpacks the 269-bit COR record layout, and writes JSONL.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

MASK64 = (1 << 64) - 1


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
    """Bundle byte string -> bf_data hex value (byte0 at bits[7:0])."""
    h = bundle_hex
    if len(h) % 2 != 0:
        raise AssertionError("odd-length bundle_hex")
    pairs = [h[i:i + 2] for i in range(0, len(h), 2)]
    return "".join(reversed(pairs))


def _hex_int(tok):
    if not re.fullmatch(r"[0-9a-fA-F]+", tok):
        return None
    return int(tok, 16)


def _opnd_from_rec(rec, base):
    cat = (rec >> base) & 0x7
    idx = (rec >> (base + 3)) & 0x3F
    imm_w = (rec >> (base + 9)) & 0x3
    imm = (rec >> (base + 11)) & MASK64
    return {"cat": cat, "idx": idx, "imm": imm, "imm_w": imm_w}


def unpack_cor(tok):
    rec = _hex_int(tok)
    if rec is None:
        raise AssertionError("non-hex COR token from RTL: %r" % tok)
    out = {
        "form": rec & 0x3,
        "opcode": (rec >> 2) & 0xFF,
        "d_func": (rec >> 10) & 0xF,
        "d_size": (rec >> 14) & 0x3,
        "fault_slot": (rec >> 16) & 0xF,
        "guard_vld": (rec >> 20) & 0x1,
        "guard_pred": (rec >> 21) & 0x1F,
        "be": (rec >> 26) & 0x1,
        "ord": (rec >> 27) & 0x3,
        "opnd": [_opnd_from_rec(rec, 29),
                 _opnd_from_rec(rec, 104),
                 _opnd_from_rec(rec, 179)],
        "aux_pq": (rec >> 254) & 0x1F,
        "aux_cout": (rec >> 259) & 0x1F,
        "aux_cin": (rec >> 264) & 0x1F,
    }
    return out


def run_tb(rows, vvp_path, tmp_dir):
    stim_path = os.path.join(tmp_dir, "d3_stim.txt")
    out_path = os.path.join(tmp_dir, "d3_tb_out.txt")
    need = []
    with open(stim_path, "w") as f:
        for idx, row in enumerate(rows):
            cid = row.get("case_id")
            bh = row.get("bundle_hex")
            if bh is None or row.get("expect") == "compile":
                continue
            data = bytes.fromhex(bh) if isinstance(bh, str) else bytes(bh)
            bh_hex = data.hex()
            len_b = row.get("len_bytes")
            if len_b is None:
                len_b = len(data)
            if int(len_b) == 0:
                # DLC-01 special frame: header bytes still carried in bf_data.
                pass
            f.write("%d %s %d %s\n" % (idx, _pc_hex(row.get("pc")),
                                       int(len_b), _le_hex(bh_hex)))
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
        mm = re.match(r"NWDEC_D3_TB FINAL cases=(\d+) invariant_errors=(\d+)",
                      line.strip())
        if mm:
            m = mm
    if m is None:
        sys.stderr.write(p.stdout)
        raise AssertionError("testbench FINAL line missing")
    tb_cases = int(m.group(1))
    inv_errors = int(m.group(2))
    if tb_cases != len(need):
        raise AssertionError("testbench cases=%d expected=%d"
                             % (tb_cases, len(need)))
    if inv_errors != 0:
        raise AssertionError("DBR invariant assertions failed: errors=%d"
                             % inv_errors)

    results = {}
    with open(out_path, "r") as f:
        for line in f:
            toks = line.split()
            if not toks or toks[0] != "R":
                continue
            idx = int(toks[1])
            if len(toks) < 10:
                raise AssertionError("short TB output line: %r" % line)
            dbr = {
                "bundle_pc": int(toks[2]),
                "len_bytes": int(toks[3]),
                "fmt": int(toks[4]),
                "illegal": int(toks[5]),
                "dlc_rule": int(toks[6]),
                "fetch_exc_vld": int(toks[7]),
                "fetch_exc_class": int(toks[8]),
                "real_op_count": int(toks[9]),
            }
            ncor = dbr["real_op_count"]
            cortoks = toks[10:]
            if len(cortoks) != ncor:
                raise AssertionError("idx %d cor token count %d != %d"
                                     % (idx, len(cortoks), ncor))
            dbr["cor"] = [unpack_cor(t) for t in cortoks]
            results[idx] = dbr
    missing = [i for i, _ in need if i not in results]
    if missing:
        raise AssertionError("missing TB results for idx=%r" % missing[:5])
    return results, inv_errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--vvp", required=True,
                    help="precompiled testbench vvp (iverilog -g2001)")
    ap.add_argument("--tmp-dir", default=None)
    args = ap.parse_args(argv)

    rows = _load_rows(args.input)
    tmp_base = args.tmp_dir or os.environ.get("TMPDIR") or "/tmp/opencode"
    os.makedirs(tmp_base, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="nwd3_", dir=tmp_base)
    results, inv_errors = run_tb(rows, args.vvp, tmp_dir)

    out_rows = []
    for idx, row in enumerate(rows):
        cid = row.get("case_id")
        if not isinstance(cid, str) or not cid:
            raise AssertionError("input row missing case_id")
        if idx in results:
            dec = results[idx]
        else:
            dec = None
        out_rows.append({"case_id": cid, "decode": dec})
    out_rows.sort(key=lambda r: r["case_id"])
    with open(args.output, "w") as f:
        for r in out_rows:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")
    print("nwisa_d3_rtl_emit OK cases=%d rtl_cases=%d invariant_errors=%d"
          % (len(out_rows), len(results), inv_errors))
    return 0


if __name__ == "__main__":
    sys.exit(main())
