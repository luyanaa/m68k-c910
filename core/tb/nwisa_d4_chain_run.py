#!/usr/bin/env python3
"""Run D4 end-to-end chain smoke (D2 framer + D3 decode + D4 emit) and
compare emitted packet stream against golden map for all directed vectors.

Generates 16-byte fetch beats for concatenated canonical bundles (sequential
memory from BOOT_PC), invokes tb_nwisa_chain_smoke (D2 ct_nwisa_bfi_wrap ->
D3 ct_nwisa_decode_core -> D4 ct_nwisa_uop_emit), parses the packet log,
reconstructs per-bundle uop/macro records and checks them bit-exactly against
golden nwisa_golden_emit --stage map expectations (macro_ref normalized to
packet scope).  Also checks packet scope, slot prefix, stall stability, and
prints NWDEC_D4_CHAIN FINAL.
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
_CORE = os.path.dirname(_HERE)
for _p in (_CORE, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import nwisa_d4_emit_run as ER                # noqa: E402

BOOT_PC = 0x80000000


def _load_rows(path):
    return ER._load_rows(path)


def build_beats(rows):
    mem = bytearray()
    for r in rows:
        mem.extend(bytes.fromhex(r["bundle_hex"]))
    lines = []
    for k in range(0, len(mem), 16):
        chunk = mem[k:k + 16]
        addr = BOOT_PC + k
        data = 0
        wmask = 0
        for w in range(4):
            wb = chunk[w * 4:(w + 1) * 4]
            if len(wb) == 0:
                continue
            wmask |= 1 << w
            word = int.from_bytes(wb + b"\x00" * (4 - len(wb)), "little")
            data |= word << (32 * w)
        # unused bytes beyond total length are zero by construction
        lines.append("%010x %032x %x 0 0\n" % (addr, data, wmask))
    return lines, len(mem)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vvp", required=True)
    ap.add_argument("--input", default=os.path.join(_HERE,
                                                    "nwisa_d4_directed.jsonl"))
    ap.add_argument("--tmp-dir", default=None)
    args = ap.parse_args(argv)
    tmp_base = args.tmp_dir or os.environ.get("TMPDIR") or "/tmp/opencode"
    os.makedirs(tmp_base, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="nwd4c_", dir=tmp_base)
    rows = _load_rows(args.input)
    beats, total_bytes = build_beats(rows)
    beat_path = os.path.join(tmp_dir, "beats.txt")
    log_path = os.path.join(tmp_dir, "chain_log.txt")
    with open(beat_path, "w") as f:
        f.writelines(beats)
    p = subprocess.run(["vvp", args.vvp, "+BEATS=" + beat_path,
                        "+OUT=" + log_path, "+EXP=%d" % len(rows)],
                       capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stdout)
        sys.stderr.write(p.stderr)
        raise AssertionError("chain vvp rc=%d" % p.returncode)
    m = None
    for line in p.stdout.splitlines():
        mm = re.match(
            r"NWDEC_D4_CHAIN FINAL bundles=(\d+) packets=(\d+) uops=(\d+) "
            r"cycles=(\d+) straddles=(\d+) violations=(\d+) n_gt64=(\d+) "
            r"tb_viol=(\d+) inv_checks=(\d+)", line.strip())
        if mm:
            m = mm
    if m is None:
        sys.stderr.write(p.stdout)
        raise AssertionError("chain TB FINAL line missing")
    info = {"bundles": int(m.group(1)), "packets": int(m.group(2)),
            "uops": int(m.group(3)), "cycles": int(m.group(4)),
            "straddles": int(m.group(5)), "violations": int(m.group(6)),
            "n_gt64": int(m.group(7)), "tb_viol": int(m.group(8)),
            "inv_checks": int(m.group(9))}
    cycles = {}
    packets = []
    for line in open(log_path, "r"):
        toks = line.split()
        if not toks:
            continue
        if toks[0] == "C":
            cycles[int(toks[1])] = {
                "flush": int(toks[2]), "ready": int(toks[3]),
                "valid": int(toks[4]), "vld": int(toks[5], 16)}
        elif toks[0] == "P":
            packets.append({
                "cycle": int(toks[1]), "ready": int(toks[2]),
                "slot_vld": int(toks[3], 16),
                "mrefs": int(toks[4], 16),
                "luops": int(toks[5], 16),
                "macros": int(toks[6], 16)})
    errors = 0
    for pkt in packets:
        ER._check_packet_scope(pkt, errors)
    by_cycle = {pkt["cycle"]: pkt for pkt in packets}
    for pkt in packets:
        if pkt["ready"] == 0:
            nxt = by_cycle.get(pkt["cycle"] + 1)
            if nxt is None:
                errors += 1
            elif (nxt["slot_vld"] != pkt["slot_vld"] or
                  nxt["luops"] != pkt["luops"] or
                  nxt["macros"] != pkt["macros"] or
                  nxt["mrefs"] != pkt["mrefs"]):
                errors += 1
    emitted = []
    for pkt in packets:
        if pkt["ready"] == 1:
            for luop, macro, mref in ER._packet_slots(pkt):
                emitted.append((luop, macro, mref))
    gold = [ER._golden_map_for_row(r) for r in rows]
    e2, nb, leftover = ER._check_maps(rows, gold, emitted)
    errors += e2
    if leftover is not None:
        errors += 1
    if nb != len(rows):
        errors += 1
    if info["bundles"] != len(rows):
        errors += 1
    if info["uops"] != len(emitted):
        errors += 1
    if info["violations"] != 0 or info["n_gt64"] != 0 or \
            info["tb_viol"] != 0:
        errors += 1
    total_viol = info["violations"] + info["tb_viol"] + errors
    print("chain: rows=%d bytes=%d beats=%d bundles=%d/%d uops=%d "
          "packets=%d straddles=%d errors=%d"
          % (len(rows), total_bytes, len(beats), nb, len(rows),
             len(emitted), info["packets"], info["straddles"], errors))
    print("NWDEC_D4_CHAIN_FINAL bundles=%d packets=%d uops=%d straddles=%d "
          "errors=%d"
          % (nb, info["packets"], len(emitted), info["straddles"],
             total_viol))
    print("NWDEC_D4_CHAIN_INV checks=%d violations=%d"
          % (info["inv_checks"], total_viol))
    return 0 if total_viol == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
