#!/usr/bin/env python3
"""P3-E real-splice metadata smoke checker.

Compares the observed integration TB event log against the independent Python
golden (p3e_splice_smoke_gen.py) and emits the frozen evidence line:

  NWDEC_P3_SPLICE FINAL frames=<n> bundles=<n> uops=<n> meta_matched=<n> errors=<n>

Truthful counters:
  frames       : observed BFI->D3 frame handshakes (STAT bfi_frames)
  bundles      : observed macro bundles in the D4 egress stream (first slots)
  uops         : observed valid logical-uop slots emitted by D4
  meta_matched : number of observed uops whose full metadata record (MMT entry,
                 sideband across ID/IR/IS/ROB, BIQ view, ROB PC/return points,
                 and pcfifo pop record where applicable) matched golden
  errors       : all mismatches + TB protocol/error counters
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PC_W = 40
PC_MASK = (1 << PC_W) - 1


def parse_obs(path: Path):
    ev = {k: [] for k in ("META", "PKT", "PCREATE", "TRANS", "BJU",
                          "RET", "STAT")}
    retp = []
    stats = {}
    last_ret = None
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line:
            continue
        t = line.split()
        tag = t[0]
        if tag == "META":
            ev["META"].append({
                "ref": int(t[1]), "pc": int(t[2], 16),
                "len": int(t[3]), "fmt": int(t[4]),
                "cf": int(t[5]), "trap": int(t[6])})
        elif tag == "PKT":
            ev["PKT"].append({
                "pkt": int(t[1]), "slot": int(t[2]),
                "luop": int(t[3], 16), "macro": int(t[4], 16),
                "sb": int(t[5], 16), "biq": int(t[6], 16)})
        elif tag == "PCREATE":
            ev["PCREATE"].append({
                "port": int(t[1]), "rec": int(t[2], 16),
                "idx": int(t[3])})
        elif tag == "TRANS":
            ev["TRANS"].append({
                "pkt": int(t[1]), "id": int(t[2], 16),
                "ir": int(t[3], 16), "is": int(t[4], 16)})
        elif tag == "BJU":
            ev["BJU"].append({
                "ref": int(t[1]), "pcf_id": int(t[2]),
                "biq": int(t[3], 16), "pcf_rec": int(t[4], 16),
                "src0": int(t[5], 16), "next_pc": int(t[6], 16),
                "taken": int(t[7], 16), "trap": int(t[8]),
                "link_vld": int(t[9]), "link_value": int(t[10], 16),
                "link_dst": int(t[11]), "link_we": int(t[12]),
                "view_consistent": int(t[13])})
        elif tag == "RET":
            rec = {
                "base": int(t[1]), "slot_vld": int(t[2], 16),
                "retire_sb": int(t[3], 16), "mmt": int(t[4], 16),
                "cur_pc": int(t[5], 16), "next_pc": int(t[6], 16),
                "fault_pc": int(t[7], 16), "trap_pc": int(t[8], 16),
                "seq_pc": int(t[9], 16), "cf": int(t[10], 16),
                "trap_present": int(t[11], 16),
                "next_vld": int(t[12], 16), "last": int(t[13], 16),
                "first": int(t[14], 16), "pcfifo_vld": int(t[15], 16),
                "pcfifo_id": int(t[16], 16),
                "isa_meta_ref": int(t[17], 16),
                "ref_invalid": int(t[18], 16),
                "pop_data": int(t[19], 16)}
            ev["RET"].append(rec)
            last_ret = rec
        elif tag == "RETP":
            base = int(t[1])
            if last_ret is not None and last_ret["base"] == base:
                last_ret["pop_pop_vld"] = int(t[2], 16)
                last_ret["pcf_cmplt"] = int(t[3], 16)
            retp.append({"base": base, "pop_pop_vld": int(t[2], 16),
                         "pcf_cmplt": int(t[3], 16)})
        elif tag == "STAT":
            for tok in t[1:]:
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    try:
                        stats[k] = int(v)
                    except ValueError:
                        stats[k] = v
    return ev, retp, stats


def bit(v, i):
    return (v >> i) & 1


def sl(v, lo, w):
    return (v >> lo) & ((1 << w) - 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--expected", required=True)
    ap.add_argument("--observed", required=True)
    ap.add_argument("--sim-log", default=None)
    args = ap.parse_args(argv)

    exp = json.loads(Path(args.expected).read_text())
    bundles = exp["bundles"]
    guops = exp["uops"]
    bundle_by_ref = {b["ref"]: b for b in bundles}
    ev, retp, stats = parse_obs(Path(args.observed))

    errors = 0
    notes = []

    def err(msg):
        nonlocal errors
        errors += 1
        notes.append(msg)

    # ---------------- STAT / TB counters ----------------
    if stats.get("tap_err", 1) != 0:
        err("tap_err=%s" % stats.get("tap_err"))
    if stats.get("d4_viol", 1) != 0:
        err("d4_viol=%s" % stats.get("d4_viol"))
    if stats.get("d4_ngt64", 1) != 0:
        err("d4_ngt64=%s" % stats.get("d4_ngt64"))
    if stats.get("mmt_err", 1) != 0:
        err("mmt_err=%s" % stats.get("mmt_err"))
    frames = stats.get("bfi_frames", 0)
    if frames != len(bundles):
        err("bfi_frames=%d expected=%d" % (frames, len(bundles)))
    if stats.get("dbr_frames", 0) != len(bundles):
        err("dbr_frames=%s expected=%d" % (stats.get("dbr_frames"),
                                           len(bundles)))
    if stats.get("meta_writes", 0) != len(bundles):
        err("meta_writes=%s expected=%d" % (stats.get("meta_writes"),
                                            len(bundles)))
    if stats.get("rob_total", 0) != len(guops):
        err("rob_total=%s expected=%d" % (stats.get("rob_total"), len(guops)))
    if stats.get("uops", 0) != len(guops):
        err("stat uops=%s expected=%d" % (stats.get("uops"), len(guops)))
    if stats.get("pcf_full", 0) != 0:
        err("pcf_full nonzero")
    if stats.get("mmt_live", 0) != len(bundles):
        err("mmt_live=%s expected=%d" % (stats.get("mmt_live"),
                                         len(bundles)))

    # ---------------- META (MMT write tap) ----------------
    meta_by_ref = {m["ref"]: m for m in ev["META"]}
    if len(ev["META"]) != len(bundles):
        err("META count=%d expected=%d" % (len(ev["META"]), len(bundles)))
    for b in bundles:
        m = meta_by_ref.get(b["ref"])
        if m is None:
            err("missing META ref=%d" % b["ref"])
            continue
        for k, expv in (("pc", b["pc"]), ("len", b["len_bytes"]),
                        ("fmt", b["fmt"]), ("cf", b["cf_kind"]),
                        ("trap", b["trap_present"])):
            if m[k] != expv:
                err("META ref=%d %s obs=%x exp=%x" %
                    (b["ref"], k, m[k], expv))
        if m["ref"] != b["ref"]:
            err("META ref mismatch row ref=%d exp=%d" % (m["ref"], b["ref"]))

    # ---------------- PCREATE (pcfifo create records) ----------------
    ncreates = exp["pcfifo_creates"]
    if len(ev["PCREATE"]) != ncreates:
        err("PCREATE count=%d expected=%d" % (len(ev["PCREATE"]), ncreates))
    seen_ids = []
    for i, c in enumerate(ev["PCREATE"]):
        seen_ids.append(c["idx"])
        rec = c["rec"]
        ref = sl(rec, 83, 8)
        b = bundle_by_ref.get(ref)
        if b is None or not b["pcfifo_vld"]:
            err("PCREATE unknown/non-CF ref=%d" % ref)
            continue
        if rec != b["pcf_rec"]:
            err("PCREATE ref=%d rec=%x expected=%x" %
                (ref, rec, b["pcf_rec"]))
        if c["idx"] != b["pcfifo_id"]:
            err("PCREATE ref=%d idx=%d expected=%d" %
                (ref, c["idx"], b["pcfifo_id"]))
    if sorted(seen_ids) != list(range(ncreates)):
        err("PCREATE idx allocation not low-idx sequence: %r" % seen_ids)

    # ---------------- PKT (D4 egress + ID boundary sideband/BIQ) ----------
    obs_uops = []
    # mapping (pkt,slot) -> observed uop index
    pkt_slot_to_uop = {}
    obs_bundles = 0
    for line in ev["PKT"]:
        if bit(line["sb"], 14):
            obs_bundles += 1
        pkt_slot_to_uop[(line["pkt"], line["slot"])] = len(obs_uops)
        obs_uops.append(line)
    if len(obs_uops) != len(guops):
        err("PKT uops=%d expected=%d" % (len(obs_uops), len(guops)))
    if obs_bundles != len(bundles):
        err("PKT bundles=%d expected=%d" % (obs_bundles, len(bundles)))
    uop_err = [0] * len(guops)
    for j in range(min(len(obs_uops), len(guops))):
        o = obs_uops[j]
        g = guops[j]
        b = bundles[g["bundle_index"]]
        e0 = errors
        if o["macro"] != b["macro_t_packed"]:
            err("PKT uop=%d macro_t obs=%013x exp=%013x" %
                (j, o["macro"], b["macro_t_packed"]))
        if o["sb"] != g["sideband"]:
            err("PKT uop=%d sideband obs=%07x exp=%07x" %
                (j, o["sb"], g["sideband"]))
        if o["biq"] != g["biq"]:
            err("PKT uop=%d biq obs=%021x exp=%021x" %
                (j, o["biq"], g["biq"]))
        # exception authority check (explicit for illegal / fetch-exc)
        if b["is_illegal"] or b["is_fetch_exc"]:
            exc_c = sl(o["macro"], 22, 6)
            exc_v = sl(o["macro"], 28, 1)
            if exc_c != b["exception_class"] or exc_v != b["exception_valid"]:
                err("PKT uop=%d exception authority obs c=%d v=%d exp c=%d v=%d"
                    % (j, exc_c, exc_v, b["exception_class"],
                       b["exception_valid"]))
            if b["trap_present"] != 0:
                err("PKT uop=%d illegal/fetch trap_present golden !=0" % j)
        uop_err[j] += errors - e0

    # ---------------- TRANS (ID -> IR -> IS -> ROB transport) -------------
    trans_by_pkt = {r["pkt"]: r for r in ev["TRANS"]}
    for (pkt, slot), j in pkt_slot_to_uop.items():
        tr = trans_by_pkt.get(pkt)
        if tr is None:
            err("missing TRANS pkt=%d" % pkt)
            continue
        g = guops[j]
        for name in ("id", "ir", "is"):
            got = sl(tr[name], slot * 26, 26)
            if got != g["sideband"]:
                err("TRANS pkt=%d slot=%d %s sb obs=%07x exp=%07x" %
                    (pkt, slot, name, got, g["sideband"]))

    # ---------------- BJU (CF target/return metadata) ---------------------
    bju_by_ref = {r["ref"]: r for r in ev["BJU"]}
    cf_bundles = [b for b in bundles if b["pcfifo_vld"]]
    if len(ev["BJU"]) != len(cf_bundles):
        err("BJU count=%d expected=%d" % (len(ev["BJU"]), len(cf_bundles)))
    for b in cf_bundles:
        r = bju_by_ref.get(b["ref"])
        if r is None:
            err("missing BJU ref=%d" % b["ref"])
            continue
        if r["pcf_id"] != b["pcfifo_id"]:
            err("BJU ref=%d pcf_id=%d exp=%d" %
                (b["ref"], r["pcf_id"], b["pcfifo_id"]))
        if r["biq"] != b["biq_first"]:
            err("BJU ref=%d biq mismatch" % b["ref"])
        if r["pcf_rec"] != b["pcf_rec"]:
            err("BJU ref=%d pcf_rec mismatch" % b["ref"])
        if r["src0"] != exp["src0_const"]:
            err("BJU ref=%d src0 mismatch" % b["ref"])
        if r["next_pc"] != b["next_bundle_pc"]:
            err("BJU ref=%d next_pc obs=%x exp=%x" %
                (b["ref"], r["next_pc"], b["next_bundle_pc"]))
        if r["taken"] != b["taken"]:
            err("BJU ref=%d taken obs=%d exp=%d" %
                (b["ref"], r["taken"], b["taken"]))
        if r["trap"] != b["trap_present"]:
            err("BJU ref=%d trap obs=%d exp=%d" %
                (b["ref"], r["trap"], b["trap_present"]))
        if r["link_vld"] != b["link_vld"]:
            err("BJU ref=%d link_vld obs=%d exp=%d" %
                (b["ref"], r["link_vld"], b["link_vld"]))
        if b["link_vld"] and r["link_value"] != b["link_value"]:
            err("BJU ref=%d link_value obs=%x exp=%x" %
                (b["ref"], r["link_value"], b["link_value"]))
        if not r["view_consistent"]:
            err("BJU ref=%d view_consistent=0" % b["ref"])

    # ---------------- RET (ROB readout + MMT + ROB PC + pcfifo pop) -------
    ret_slots = []
    for rec in ev["RET"]:
        for k in range(3):
            if bit(rec["slot_vld"], k):
                ret_slots.append((rec, k))
    if len(ret_slots) != len(guops):
        err("RET slots=%d expected=%d" % (len(ret_slots), len(guops)))
    meta_matched = 0
    for j, ((rec, k), g) in enumerate(zip(ret_slots, guops)):
        e0 = errors
        # sideband read from ROB array
        sb = sl(rec["retire_sb"], k * 26, 26)
        if sb != g["sideband"]:
            err("RET uop=%d rob sb obs=%07x exp=%07x" %
                (j, sb, g["sideband"]))
        # MMT entry read through read ports
        mmt = sl(rec["mmt"], k * 99, 99)
        if mmt != g["mmt_entry"]:
            err("RET uop=%d mmt obs=%025x exp=%025x" %
                (j, mmt, g["mmt_entry"]))
        # MMT exception/fault/privileged fields must stay zero (Pass 3)
        for name, lo, w in (("fault_slot", 77, 4),
                            ("exception_class", 81, 6),
                            ("exception_valid", 87, 1),
                            ("dlc_rule", 88, 5),
                            ("privileged", 98, 1)):
            if sl(mmt, lo, w) != 0:
                err("RET uop=%d MMT %s nonzero" % (j, name))
        # ROB PC recovery / return-point metadata
        chk = [
            ("cur_pc", rec["cur_pc"], k * 40, 40, g["cur_pc"]),
            ("next_bundle_pc", rec["next_pc"], k * 40, 40,
             g["next_bundle_pc"]),
            ("fault_pc", rec["fault_pc"], k * 40, 40, g["fault_pc"]),
            ("trap_pc", rec["trap_pc"], k * 40, 40, g["trap_pc"]),
            ("seq_pc", rec["seq_pc"], k * 40, 40, g["seq_pc"]),
            ("cf_kind", rec["cf"], k * 4, 4, g["cf_kind"]),
            ("trap_present", rec["trap_present"], k, 1, g["trap_present"]),
            ("next_vld", rec["next_vld"], k, 1, g["next_vld"]),
            ("last", rec["last"], k, 1, g["last"]),
            ("first", rec["first"], k, 1, g["first"]),
            ("pcfifo_vld", rec["pcfifo_vld"], k, 1, g["pcfifo_vld"]),
            ("pcfifo_id", rec["pcfifo_id"], k * 5, 5, g["pcfifo_id"]),
            ("isa_meta_ref", rec["isa_meta_ref"], k * 8, 8,
             g["isa_meta_ref"]),
            ("ref_invalid", rec["ref_invalid"], k, 1, g["ref_invalid"]),
        ]
        for name, field, lo, w, expv in chk:
            got = sl(field, lo, w)
            if got != expv:
                err("RET uop=%d %s obs=%x exp=%x" % (j, name, got, expv))
        # pcfifo pop record (only on last piece of a CF/pcfifo macro)
        ppv = bit(rec.get("pop_pop_vld", 0), k)
        if g["pop_active"]:
            if ppv != 1:
                err("RET uop=%d pop_pop_vld=0 expected 1" % j)
            pop = sl(rec["pop_data"], k * 135, 135)
            if pop != g["pop_rec"]:
                err("RET uop=%d pop rec obs=%034x exp=%034x" %
                    (j, pop, g["pop_rec"]))
            if bit(rec.get("pcf_cmplt", 0), k) != 1:
                err("RET uop=%d pcfifo_cmplt=0 expected 1" % j)
        else:
            if ppv != 0:
                err("RET uop=%d unexpected pop_pop_vld=1" % j)
        uop_err[j] += errors - e0
        if uop_err[j] == 0:
            meta_matched += 1

    for n in notes:
        print("NWDEC_P3_SPLICE_ERROR " + n)
    print("NWDEC_P3_SPLICE_DETAIL meta_events=%d bundles=%d uops=%d "
          "matched=%d frames=%d errors=%d" %
          (len(ev["META"]), obs_bundles, len(obs_uops), meta_matched,
           frames, errors))
    print("NWDEC_P3_SPLICE FINAL frames=%d bundles=%d uops=%d "
          "meta_matched=%d errors=%d" %
          (frames, obs_bundles, len(obs_uops), meta_matched, errors))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
