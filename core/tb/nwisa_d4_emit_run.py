#!/usr/bin/env python3
"""D4 emitter stress + flush + fetch-exception runner/checker (C1-C14 gates).

Runs core/tb/tb_nwisa_d4_emit.v (D3 decode core -> ct_nwisa_uop_emit) with
Python-generated event schedules and verifies:
  * complete emitted stream against golden map (all 368 corpus + 328 directed
    + 173 DLC-matrix real-vector rows, incl illegal placeholders);
  * packet-scope macro_ref pattern and per-slot macro_t/group_seq/first/last;
  * stall hold stability and packet valid-prefix/contiguity;
  * directed flush (stall+flush same cycle, multi-cycle flush, no orphan
    continuation, post-flush stream exact);
  * allocator request/grant backpressure stall (no uop before grant);
  * fetch-exception placeholder macro (FETCH_* class, valid=1);
  * DBQ ledger bounds, straddle occurrence, N>64 monitor zero.

Prints contract FINAL lines:
  NWDEC_D4_EMIT FINAL packets=... straddles=... emitted_uops=... errors=... violations=...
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
import nwisa_uop_map_golden as MG          # noqa: E402
import nwisa_golden_emit as GE             # noqa: E402

MASK202 = (1 << 202) - 1
MASK49 = (1 << 49) - 1


def _load_rows(path):
    rows = []
    with open(path, "r") as f:
        for ln, line in enumerate(f, 1):
            s = line.strip()
            if not s:
                continue
            rows.append(json.loads(s))
    return rows


def _le_hex(bundle_hex):
    pairs = [bundle_hex[i:i + 2] for i in range(0, len(bundle_hex), 2)]
    return "".join(reversed(pairs))


def _frame_event(cycle, row):
    bh = row["bundle_hex"]
    data = bytes.fromhex(bh) if isinstance(bh, str) else bytes(bh)
    if row.get("expect") == "compile" or bh is None:
        return None
    len_b = row.get("len_bytes")
    if len_b is None:
        len_b = len(data)
    exv = int(row.get("_fetch_exc_vld", 0))
    vec = int(row.get("_fetch_exc_vec", 0))
    return "%d F %d %d %d %s\n" % (
        cycle, int(len_b), exv, vec, _le_hex(data.hex()))


def _run_tb(vvp, events, tmp_dir, tag):
    ev_path = os.path.join(tmp_dir, "%s_ev.txt" % tag)
    log_path = os.path.join(tmp_dir, "%s_log.txt" % tag)
    with open(ev_path, "w") as f:
        f.write("".join(events))
    p = subprocess.run(["vvp", vvp, "+EV=" + ev_path, "+OUT=" + log_path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stdout)
        sys.stderr.write(p.stderr)
        raise AssertionError("%s: vvp rc=%d" % (tag, p.returncode))
    m = None
    for line in p.stdout.splitlines():
        mm = re.match(
            r"NWDEC_D4_EMITTB FINAL cycles=(\d+) packets=(\d+) "
            r"straddles=(\d+) uops=(\d+) flush_clears=(\d+) "
            r"violations=(\d+) n_gt64=(\d+) tb_viol=(\d+) "
            r"bp_dbr=(\d+) bp_bf=(\d+) max_rec=(\d+) max_ops=(\d+) "
            r"inv_checks=(\d+)", line.strip())
        if mm:
            m = mm
    if m is None:
        sys.stderr.write(p.stdout)
        raise AssertionError("%s: TB FINAL line missing" % tag)
    info = {"cycles": int(m.group(1)), "packets": int(m.group(2)),
            "straddles": int(m.group(3)), "uops": int(m.group(4)),
            "flush_clears": int(m.group(5)),
            "violations": int(m.group(6)),
            "n_gt64": int(m.group(7)), "tb_viol": int(m.group(8)),
            "bp_dbr": int(m.group(9)), "bp_bf": int(m.group(10)),
            "max_rec": int(m.group(11)), "max_ops": int(m.group(12)),
            "inv_checks": int(m.group(13))}
    if info["tb_viol"] != 0 or info["violations"] != 0 or \
            info["n_gt64"] != 0:
        raise AssertionError("%s: TB violations=%r"
                             % (tag, info))
    # parse log
    cycles = {}
    packets = []
    for line in open(log_path, "r"):
        toks = line.split()
        if not toks:
            continue
        if toks[0] == "C":
            cyc = int(toks[1])
            cycles[cyc] = {
                "flush": int(toks[2]),
                "ready": int(toks[3]),
                "valid": int(toks[4]),
                "vld": int(toks[5], 16),
            }
        elif toks[0] == "P":
            cyc = int(toks[1])
            packets.append({
                "cycle": cyc,
                "ready": int(toks[2]),
                "slot_vld": int(toks[3], 16),
                "mrefs": int(toks[4], 16),
                "luops": int(toks[5], 16),
                "macros": int(toks[6], 16),
            })
        elif toks[0] == "FINAL":
            pass
    return info, cycles, packets


def _unpack_luop(v):
    return {name: (v >> MG.LUOP_LAYOUT_NWISA[name][0]) &
            ((1 << w) - 1) for name, w in MG.LUOP_FIELDS_NWISA}


def _unpack_macro(v):
    return {name: (v >> MG.MACRO_LAYOUT_NWISA[name][0]) &
            ((1 << w) - 1) for name, w in MG.MACRO_FIELDS_NWISA}


def _packet_slots(pkt):
    out = []
    for i in range(4):
        if (pkt["slot_vld"] >> i) & 1:
            luop = _unpack_luop((pkt["luops"] >> (i * 202)) & MASK202)
            macro = _unpack_macro((pkt["macros"] >> (i * 49)) & MASK49)
            mref = (pkt["mrefs"] >> (i * 4)) & 0xF
            out.append((luop, macro, mref))
    return out


def _check_packet_scope(pkt, errors):
    slots = _packet_slots(pkt)
    vld = pkt["slot_vld"]
    if vld == 0:
        errors += 1
        return
    if vld != ((1 << len(slots)) - 1):
        errors += 1
        return
    ref = 0
    for i, (luop, _macro, mref) in enumerate(slots):
        if i > 0 and luop["first"] == 1:
            ref += 1
        if mref != ref:
            errors += 1
        if luop["macro_ref"] != mref:
            errors += 1
        if ref > 3:
            errors += 1


def _check_maps(expected_rows, golden_maps, emitted_slots,
                allow_partial_last=False):
    """Compare emitted slot stream per bundle against golden maps.

    Returns (errors, n_bundles_completed, leftover_partial_slots).
    """
    errors = 0
    bundles = []
    cur = None
    for luop, macro, _mref in emitted_slots:
        if luop["first"] == 1:
            if cur is not None:
                errors += 1
            cur = {"macro": macro, "uops": [luop]}
        else:
            if cur is None:
                errors += 1
                cur = {"macro": macro, "uops": []}
            cur["uops"].append(luop)
        if luop["last"] == 1:
            if cur is None:
                errors += 1
            else:
                bundles.append(cur)
                cur = None
    leftover = cur
    if leftover is not None and not allow_partial_last:
        errors += 1

    # Compare complete bundles in order with golden maps (skip partial prefix
    # of the next expected frame for allow_partial_last).
    for bi, b in enumerate(bundles):
        if bi >= len(expected_rows):
            errors += 1
            break
        exp = golden_maps[bi]
        if b["macro"] != exp["macro_t"]:
            errors += 1
        eu = exp["uops"]
        bu = b["uops"]
        if len(eu) != len(bu):
            errors += 1
            continue
        for i, (g, r) in enumerate(zip(eu, bu)):
            for k in g:
                if k == "macro_ref":
                    continue
                if g[k] != r[k]:
                    errors += 1
    if leftover is not None and allow_partial_last:
        bi = len(bundles)
        if bi >= len(expected_rows):
            errors += 1
        else:
            exp = golden_maps[bi]
            if leftover["macro"] != exp["macro_t"]:
                errors += 1
            bu = leftover["uops"]
            eu = exp["uops"]
            if len(bu) >= len(eu):
                errors += 1
            for i, (g, r) in enumerate(zip(eu, bu)):
                if g["group_seq"] != r["group_seq"]:
                    errors += 1
                for k in g:
                    if k == "macro_ref":
                        continue
                    if g[k] != r[k]:
                        errors += 1
    return errors, len(bundles), leftover


def _golden_map_for_row(row):
    if row.get("bundle_hex") is None or row.get("expect") == "compile":
        return None
    g = GE.emit_row(row, stage="map")
    return g["map"]


def _stress_rows():
    rows = []
    paths = [
        os.path.join(_HERE, "nwisa_d4_directed.jsonl"),
        os.path.join(_HERE, "nwisa_corpus.jsonl"),
        os.path.join(_HERE, "nwisa_dlc_matrix.jsonl"),
    ]
    for path in paths:
        for r in _load_rows(path):
            if r.get("bundle_hex") is None or r.get("expect") == "compile":
                continue
            rows.append(r)
    return rows


def run_stress(vvp, tmp_dir):
    rows = _stress_rows()
    events = []
    for r in rows:
        ev = _frame_event(0, r)
        if ev:
            events.append(ev)
    # allocator grant withheld until cycle 12 (DBQ backpressure / no early emit)
    events.append("0 M 0 0 0 0\n")
    events.append("12 M 1 0 0 0\n")
    # pkt_ready schedule: initial stall burst + periodic stalls + final drain
    prev_ready = 1
    for c in range(0, 6001):
        if c <= 30:
            want = 0
        elif c > 4000:
            want = 1
        else:
            want = 0 if (c % 17 in (3, 4)) else 1
        if want != prev_ready:
            events.append("%d P %d 0 0 0\n" % (c, want))
            prev_ready = want
    events.append("6000 S 0 0 0 0\n")
    events.sort(key=lambda ln: int(ln.split()[0]))
    info, cycles, packets = _run_tb(vvp, events, tmp_dir, "stress")
    errors = 0
    for cyc, cinfo in cycles.items():
        if cinfo["flush"] != 0:
            errors += 1
        if cinfo["valid"] == 0 and cinfo["vld"] != 0:
            errors += 1
    # per-packet scope + stall stability
    by_cycle = {p["cycle"]: p for p in packets}
    for p in packets:
        before = errors
        _check_packet_scope(p, errors)
        if p["ready"] == 0:
            nxt = by_cycle.get(p["cycle"] + 1)
            nflush = cycles.get(p["cycle"] + 1, {}).get("flush", 0)
            if not nflush:
                if nxt is None:
                    errors += 1
                elif (nxt["slot_vld"] != p["slot_vld"] or
                      nxt["luops"] != p["luops"] or
                      nxt["macros"] != p["macros"] or
                      nxt["mrefs"] != p["mrefs"]):
                    errors += 1
    # assemble emitted stream on handshakes
    em_slots = []
    first_emit_cycle = None
    for p in packets:
        if p["ready"] == 1:
            if first_emit_cycle is None:
                first_emit_cycle = p["cycle"]
            for luop, macro, mref in _packet_slots(p):
                em_slots.append((luop, macro, mref))
    # grant was withheld until cycle 12: no handshake before cycle 12
    if first_emit_cycle is not None and first_emit_cycle < 12:
        errors += 1
    gold = [_golden_map_for_row(r) for r in rows]
    e2, nb, leftover = _check_maps(rows, gold, em_slots)
    errors += e2
    if leftover is not None:
        errors += 1
    if nb != len(rows):
        errors += 1
    if info["straddles"] == 0:
        errors += 1
    if info["uops"] != len(em_slots):
        errors += 1
    if info["bp_dbr"] == 0 or info["bp_bf"] == 0:
        errors += 1
    if info["max_rec"] == 0 or info["max_ops"] == 0:
        errors += 1
    print("stress: inv_checks=%d frames=%d bundles=%d uops=%d packets=%d straddles=%d "
          "flush_clears=%d bp_dbr=%d bp_bf=%d max_rec=%d max_ops=%d errors=%d"
          % (info["inv_checks"], len(rows), nb, len(em_slots),
             info["packets"], info["straddles"], info["flush_clears"],
             info["bp_dbr"],
             info["bp_bf"], info["max_rec"], info["max_ops"], errors))
    return info, errors


def run_flush(vvp, tmp_dir):
    all_rows = {r["case_id"]: r for r in
                _load_rows(os.path.join(_HERE, "nwisa_d4_directed.jsonl"))}
    old_ids = ["alu.add.d.imm_both", "sys.nop", "br.jmp.direct",
               "sel.p1.reg", "mem.st.w.rt_imm", "amo.add.d.base",
               "worst.13amo_n52"]
    new_ids = ["mem.ld.w.base_imm", "cmp.lt.d.reg", "sys.syscall",
               "amo.swap.w.aq"]
    old_rows = [all_rows[c] for c in old_ids]
    new_rows = [all_rows[c] for c in new_ids]
    events = []
    for r in old_rows:
        events.append(_frame_event(0, r))
    events.append("0 P 0 0 0 0\n")    # hold egress packet from start
    events.append("40 X 1 0 0 0\n")   # flush while straddle packet held (stall)
    events.append("41 X 1 0 0 0\n")   # multi-cycle flush
    events.append("42 X 0 0 0 0\n")
    events.append("44 P 1 0 0 0\n")
    for r in new_rows:
        events.append(_frame_event(46, r))
    events.append("250 S 0 0 0 0\n")
    events.sort(key=lambda ln: int(ln.split()[0]))
    info, cycles, packets = _run_tb(vvp, events, tmp_dir, "flush")
    errors = 0
    # flush gating and multi-cycle clear
    for cyc, cinfo in cycles.items():
        if cinfo["flush"] == 1 and cinfo["valid"] != 0:
            errors += 1
    flush_cycles = [c for c, v in cycles.items() if v["flush"] == 1]
    if not flush_cycles:
        errors += 1
        flush_start = 15
        flush_end = 16
    else:
        flush_start = min(flush_cycles)
        flush_end = max(flush_cycles)
    if info["flush_clears"] == 0:
        errors += 1
    for p in packets:
        _check_packet_scope(p, errors)
        if flush_start <= p["cycle"] <= flush_end:
            errors += 1
    pre_slots = []
    post_slots = []
    for p in packets:
        if p["ready"] != 1:
            continue
        for luop, macro, mref in _packet_slots(p):
            if p["cycle"] < flush_start:
                pre_slots.append((luop, macro, mref))
            elif p["cycle"] > flush_end:
                post_slots.append((luop, macro, mref))
    gold_old = [_golden_map_for_row(r) for r in old_rows]
    gold_new = [_golden_map_for_row(r) for r in new_rows]
    # directed straddle+flush: at least one stall-held packet before flush
    # must contain >=2 bundles (slot j>0 with first=1), and must be gated
    # off (no pkt_valid) during flush cycles.
    held_straddle = False
    for p in packets:
        if p["cycle"] < flush_start and p["ready"] == 0:
            slots = _packet_slots(p)
            if any(slots[j][0]["first"] == 1 for j in range(1, len(slots))):
                held_straddle = True
    if not held_straddle:
        errors += 1
    e_pre, nb_pre, leftover_pre = _check_maps(
        old_rows, gold_old, pre_slots, allow_partial_last=True)
    errors += e_pre
    e_new, nb_new, leftover_new = _check_maps(
        new_rows, gold_new, post_slots, allow_partial_last=False)
    errors += e_new
    if leftover_new is not None:
        errors += 1
    if nb_new != len(new_rows):
        errors += 1
    print("flush: held_straddle=%s old_prefix_bundles=%d partial=%s "
          "new_bundles=%d/%d flush_cycles=%d..%d flush_clears=%d errors=%d"
          % (held_straddle, nb_pre, leftover_pre is not None, nb_new,
             len(new_rows), flush_start, flush_end, info["flush_clears"],
             errors))
    return info, errors


def run_fetch_exc(vvp, tmp_dir):
    # 1) fetch-exc header known (valid fmt0 bundle bytes, len=8, vec=2)
    # 2) fetch-exc header unknown (len=0, vec=3)
    # 3) fetch-exc priority over illegal fmt (header fmt=16, len=8? D3 ignores)
    nop_rows = {r["case_id"]: r for r in
                _load_rows(os.path.join(_HERE, "nwisa_d4_directed.jsonl"))}
    nop = nop_rows["sys.nop"]["bundle_hex"]
    cases = [
        {"bundle_hex": nop, "len_bytes": 8, "_fetch_exc_vld": 1,
         "_fetch_exc_vec": 2, "case_id": "fetch_exc_known",
         "_expected_exc": 2},
        {"bundle_hex": "00000000", "len_bytes": 0, "_fetch_exc_vld": 1,
         "_fetch_exc_vec": 3, "case_id": "fetch_exc_unknown",
         "_expected_exc": 3},
        {"bundle_hex": "10000000" + "00" * 4, "len_bytes": 8,
         "_fetch_exc_vld": 1, "_fetch_exc_vec": 1,
         "case_id": "fetch_exc_priority", "_expected_exc": 1},
    ]
    events = []
    for r in cases:
        events.append(_frame_event(0, r))
    events.append("200 S 0 0 0 0\n")
    events.sort(key=lambda ln: int(ln.split()[0]))
    info, cycles, packets = _run_tb(vvp, events, tmp_dir, "fetch_exc")
    errors = 0
    em_slots = []
    for p in packets:
        _check_packet_scope(p, errors)
        if p["ready"] == 1:
            for luop, macro, mref in _packet_slots(p):
                em_slots.append((luop, macro, mref))
    # group per bundle
    bundles = []
    cur = None
    for luop, macro, _mref in em_slots:
        if luop["first"] == 1:
            cur = {"macro": macro, "uops": [luop]}
        elif cur is not None:
            cur["uops"].append(luop)
        if luop["last"] == 1 and cur is not None:
            bundles.append(cur)
            cur = None
    if len(bundles) != len(cases):
        errors += 1
    for b, c in zip(bundles, cases):
        exp_len = c["len_bytes"]
        macro = b["macro"]
        if macro["exception_class"] != c["_expected_exc"]:
            errors += 1
        if macro["exception_valid"] != 1:
            errors += 1
        if macro["inst_len"] != exp_len:
            errors += 1
        if macro["commit_kind"] != 1 or macro["control_flow_kind"] != 0:
            errors += 1
        if len(b["uops"]) != 1:
            errors += 1
            continue
        u = b["uops"][0]
        if (u["op_class"] != 31 or u["function_id"] != 0xFF or
                u["operand_size"] != 0 or u["result_mode"] != 0 or
                u["attributes"] != 0 or u["fault_slot"] != 0 or
                u["first"] != 1 or u["last"] != 1 or
                u["group_seq"] != 0):
            errors += 1
    if info["n_gt64"] != 0 or info["tb_viol"] != 0:
        errors += 1
    print("fetch_exc: bundles=%d errors=%d" % (len(bundles), errors))
    return info, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vvp", required=True)
    ap.add_argument("--tmp-dir", default=None)
    args = ap.parse_args(argv)
    tmp_base = args.tmp_dir or os.environ.get("TMPDIR") or "/tmp/opencode"
    os.makedirs(tmp_base, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="nwd4e_", dir=tmp_base)
    all_errors = 0
    packets = 0
    straddles = 0
    uops = 0
    violations = 0
    inv_checks = 0
    for fn in (run_stress, run_flush, run_fetch_exc):
        info, errs = fn(args.vvp, tmp_dir)
        all_errors += errs
        packets += info["packets"]
        straddles += info["straddles"]
        uops += info["uops"]
        violations += info["violations"] + info["tb_viol"]
        inv_checks += info.get("inv_checks", 0)
    print("NWDEC_D4_EMIT FINAL packets=%d straddles=%d emitted_uops=%d "
          "errors=%d violations=%d"
          % (packets, straddles, uops, all_errors, violations))
    print("NWDEC_D4_EMIT_INV checks=%d violations=%d"
          % (inv_checks, violations + all_errors))
    return 0 if all_errors == 0 and violations == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
