#!/usr/bin/env python3
"""P3-D pcfifo TB golden generator + comparison (core/tb/tb_p3d_pcfifo.v).

Generates directed + seeded random event schedules, runs the Verilog TB via
vvp, and compares every observed output field against the Python golden
model in nwisa_p3d_golden.PcfifoGolden (§6 frozen layouts/semantics).

Prints:
  NWDEC_P3_PCFIFO FINAL depth=32 creates=.. pops=.. reads=.. max_occ=..
                         full_bp=.. flush_clears=.. create_gated=.. errors=..
"""
from __future__ import annotations

import argparse
import os
import random
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import nwisa_p3d_golden as G  # noqa: E402

PC_W = G.PC_W
IDW = G.PCF_ID_W
STATIC_W = G.STATIC_W
POP_W = G.POP_W


def make_input(flush=0, create_vld=0, create_data=(0, 0), bju_rd_en=0,
               bju_rd_idx=0, special_rd_en=0, special_rd_idx=0,
               cmplt_vld=0, cmplt_idx=0, cmplt_next_pc=0, cmplt_taken=0,
               pop_vld=0, pop_idx=(0, 0, 0)):
    return {
        "flush": flush, "create_vld": create_vld,
        "create_data": list(create_data),
        "bju_rd_en": bju_rd_en, "bju_rd_idx": bju_rd_idx,
        "special_rd_en": special_rd_en, "special_rd_idx": special_rd_idx,
        "cmplt_vld": cmplt_vld, "cmplt_idx": cmplt_idx,
        "cmplt_next_pc": cmplt_next_pc, "cmplt_taken": cmplt_taken,
        "pop_vld": pop_vld, "pop_idx": list(pop_idx),
    }


def build_events(seed=0x5A17D3):
    rng = random.Random(seed)
    model = G.PcfifoGolden()
    events = []
    expected = []

    def add(inp):
        events.append(inp)
        expected.append(model.step(inp))

    def stat(pc, cf=G.CF_JMP, ref=1, gvld=1, gpred=5, bht=0, blen=16):
        return G.pack_static(pc, blen, cf, gvld, gpred, bht,
                             rng.getrandbits(25), ref)

    # ---------------- directed ----------------
    # fill 32 entries: 16 cycles x 2 creates
    for i in range(16):
        cd0 = stat(0x80000000 + (2 * i) * 4, ref=1 + 2 * i)
        cd1 = stat(0x80000000 + (2 * i + 1) * 4, ref=2 + 2 * i)
        add(make_input(create_vld=3, create_data=(cd0, cd1)))
    # full backpressure: held create C,D (16 cycles later idx 0..31 valid)
    c_hold = stat(0x90000000, ref=0xA1)
    d_hold = stat(0x90000004, ref=0xA2)
    add(make_input(create_vld=3, create_data=(c_hold, d_hold)))
    # pop idx0 + create: capacity released, port0 accepted idx0, port1 waits
    add(make_input(create_vld=3, create_data=(c_hold, d_hold),
                   pop_vld=1, pop_idx=(0, 0, 0)))
    # port1 alone + pop idx1
    add(make_input(create_vld=2, create_data=(0, d_hold),
                   pop_vld=2, pop_idx=(0, 1, 0)))
    # pop 3 slots + create 2 same cycle (idx0/1/2 popped; old records returned)
    e_new = stat(0x90000008, ref=0xA3)
    f_new = stat(0x9000000C, ref=0xA4)
    add(make_input(create_vld=3, create_data=(e_new, f_new),
                   pop_vld=7, pop_idx=(0, 1, 2)))
    # invalid pop idx2, valid bju read idx0, invalid special read idx2
    add(make_input(bju_rd_en=1, bju_rd_idx=0, special_rd_en=1,
                   special_rd_idx=2, pop_vld=1, pop_idx=(2, 0, 0)))
    # duplicate pop same idx in slots 0/1, valid bju + special read idx0
    add(make_input(bju_rd_en=1, bju_rd_idx=0, special_rd_en=1,
                   special_rd_idx=0, pop_vld=3, pop_idx=(0, 0, 3)))
    # read + pop same idx (idx0) same cycle
    add(make_input(bju_rd_en=1, bju_rd_idx=0, special_rd_en=1,
                   special_rd_idx=0, pop_vld=1, pop_idx=(0, 0, 0)))
    # read idx1 then complete it then read+pop completed record
    add(make_input(bju_rd_en=1, bju_rd_idx=1))
    add(make_input(cmplt_vld=1, cmplt_idx=1,
                   cmplt_next_pc=0x12345004, cmplt_taken=1))
    add(make_input(bju_rd_en=1, bju_rd_idx=1, pop_vld=1, pop_idx=(1, 0, 0),
                   cmplt_vld=1, cmplt_idx=2, cmplt_next_pc=0x55555554,
                   cmplt_taken=0))  # invalid idx2 cmplt ignored
    # flush with create + pop same cycle (pop_data shows rec_flush=1, no accept)
    g_new = stat(0x91000000, ref=0xB1)
    add(make_input(flush=1, create_vld=3, create_data=(g_new, g_new),
                   pop_vld=1, pop_idx=(0, 0, 0)))
    # first cycle after flush: all free, create accepted low idx
    add(make_input(create_vld=1, create_data=(g_new, 0), bju_rd_en=1,
                   bju_rd_idx=0))
    # second flush (empty / with stale create)
    add(make_input(flush=1, create_vld=3, create_data=(g_new, g_new)))
    add(make_input(flush=1))
    # create 2 immediately after flush
    h1 = stat(0x92000000, ref=0xC1)
    h2 = stat(0x92000004, ref=0xC2)
    add(make_input(create_vld=3, create_data=(h1, h2),
                   bju_rd_en=1, bju_rd_idx=1, special_rd_en=1,
                   special_rd_idx=0))
    # fill remaining entries and test backpressure sequences with port1 only
    for i in range(15):
        a = stat(0x80000000 + (i * 2 + 2) * 4, ref=0x20 + i)
        b = stat(0x80000000 + (i * 2 + 3) * 4, ref=0x40 + i)
        add(make_input(create_vld=3, create_data=(a, b)))
    # now full again; port1-only held, pop idx5 -> port1 idx5
    k1 = stat(0x93000000, ref=0xD1)
    add(make_input(create_vld=2, create_data=(0, k1)))
    add(make_input(create_vld=2, create_data=(0, k1),
                   pop_vld=1, pop_idx=(5, 0, 0)))
    # read/writeback on idx6 with guard_vld=0 entry
    add(make_input(cmplt_vld=1, cmplt_idx=6, cmplt_next_pc=0x0,
                   cmplt_taken=0, bju_rd_en=1, bju_rd_idx=6))

    # ---------------- seeded random ----------------
    pending = [None, None]
    n_rand = 3000
    for _ in range(n_rand):
        flush = 1 if rng.random() < 0.008 else 0
        # maybe enqueue new create requests if no pending held
        for p in range(2):
            if pending[p] is None and rng.random() < 0.45:
                pending[p] = G.make_random_static(rng)
        cv = 0
        cd = [0, 0]
        for p in range(2):
            if pending[p] is not None:
                cv |= (1 << p)
                cd[p] = pending[p]

        # pop selection
        valid_idx = [i for i in range(G.PCF_DEPTH) if model.valid[i]]
        pop_vld = 0
        pidx = [0, 0, 0]
        nslots = rng.choices([0, 1, 2, 3], weights=[55, 25, 12, 8])[0]
        used = set()
        for s in range(nslots):
            pop_vld |= (1 << s)
            r = rng.random()
            if valid_idx and r < 0.80:
                choice = rng.choice(valid_idx)
            elif valid_idx and r < 0.90 and used:
                choice = rng.choice(list(used))  # duplicate slot idx
            else:
                choice = rng.randrange(G.PCF_DEPTH)  # possibly invalid
            pidx[s] = choice
            used.add(choice)

        bju_en = 1 if rng.random() < 0.45 else 0
        bjudx = rng.choice(valid_idx) if (bju_en and valid_idx and
                                          rng.random() < 0.85) \
            else rng.randrange(G.PCF_DEPTH)
        sp_en = 1 if rng.random() < 0.15 else 0
        spdx = rng.choice(valid_idx) if (sp_en and valid_idx and
                                         rng.random() < 0.80) \
            else rng.randrange(G.PCF_DEPTH)
        cm_v = 1 if rng.random() < 0.12 else 0
        cm_i = rng.choice(valid_idx) if (valid_idx and rng.random() < 0.90) \
            else rng.randrange(G.PCF_DEPTH)
        cm_npc = (rng.getrandbits(PC_W) & ~0x3) & G.MASK_PC
        cm_t = rng.randint(0, 1)

        inp = make_input(flush=flush, create_vld=cv, create_data=(cd[0], cd[1]),
                         bju_rd_en=bju_en, bju_rd_idx=bjudx,
                         special_rd_en=sp_en, special_rd_idx=spdx,
                         cmplt_vld=cm_v, cmplt_idx=cm_i,
                         cmplt_next_pc=cm_npc, cmplt_taken=cm_t,
                         pop_vld=pop_vld, pop_idx=pidx)
        add(inp)
        # producer pending update: accepted -> drop; flush -> upstream clear
        for p in range(2):
            if (cv >> p) & 1:
                if (expected[-1]["create_ready"] >> p) & 1:
                    pending[p] = None
                elif flush:
                    pending[p] = None
    return events, expected, model


def write_events(path, events):
    with open(path, "w") as f:
        for cyc, inp in enumerate(events):
            cd = inp["create_data"]
            cd_int = (cd[0] & ((1 << STATIC_W) - 1)) | \
                     ((cd[1] & ((1 << STATIC_W) - 1)) << STATIC_W)
            pidx_int = (inp["pop_idx"][0] & 31) | \
                       ((inp["pop_idx"][1] & 31) << 5) | \
                       ((inp["pop_idx"][2] & 31) << 10)
            f.write("%d %x %x %x %x %x %x %x %x %x %x %x %x %x\n" % (
                cyc, inp["flush"], inp["create_vld"], cd_int,
                inp["bju_rd_en"], inp["bju_rd_idx"],
                inp["special_rd_en"], inp["special_rd_idx"],
                inp["cmplt_vld"], inp["cmplt_idx"], inp["cmplt_next_pc"],
                inp["cmplt_taken"], inp["pop_vld"], pidx_int))


def parse_obs(path):
    rows = []
    with open(path) as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            toks = s.split()
            if len(toks) != 15:
                raise RuntimeError("bad obs line: %r" % s)
            rows.append({
                "cyc": int(toks[0], 10),
                "create_ready": int(toks[1], 16),
                "create_idx": int(toks[2], 16),
                "create_idx_vld": int(toks[3], 16),
                "bju_rd_vld": int(toks[4], 16),
                "bju_rd_data": int(toks[5], 16),
                "bju_rd_cmplt": int(toks[6], 16),
                "special_rd_vld": int(toks[7], 16),
                "special_rd_data": int(toks[8], 16),
                "special_rd_cmplt": int(toks[9], 16),
                "pop_pop_vld": int(toks[10], 16),
                "pop_data0": int(toks[11], 16),
                "pop_data1": int(toks[12], 16),
                "pop_data2": int(toks[13], 16),
                "full": int(toks[14], 16),
                # remaining two fields appended on same line? check format
            })
            if len(toks) != 15:
                raise RuntimeError("bad obs line: %r" % s)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vvp", required=True)
    ap.add_argument("--workdir", default="/tmp/opencode/p3d")
    ap.add_argument("--seed", type=lambda x: int(x, 0), default=0x5A17D3)
    args = ap.parse_args()
    os.makedirs(args.workdir, exist_ok=True)
    ev_path = os.path.join(args.workdir, "pcfifo_events.txt")
    obs_path = os.path.join(args.workdir, "pcfifo_obs.txt")
    events, expected, model = build_events(args.seed)
    write_events(ev_path, events)

    p = subprocess.run(["vvp", args.vvp, "+EV=" + ev_path, "+OBS=" + obs_path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stdout)
        print(p.stderr)
        return 2

    # fix TB format: need 16 tokens? inspect file lines to adapt
    rows = []
    with open(obs_path) as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            toks = s.split()
            rows.append(toks)

    errors = 0
    mism = 0
    if len(rows) != len(expected):
        print("ERROR: obs rows %d != expected %d" % (len(rows), len(expected)))
        errors += 1

    def chk(field, cyc, got, exp):
        nonlocal errors, mism
        if got != exp:
            errors += 1
            mism += 1
            if mism <= 20:
                print("MISMATCH cyc=%d field=%s got=%x exp=%x" %
                      (cyc, field, got, exp))

    for i, toks in enumerate(rows):
        if i >= len(expected):
            break
        e = expected[i]
        cyc = int(toks[0], 10)
        if cyc != i:
            errors += 1
            if errors <= 20:
                print("MISMATCH cycle index got=%d exp=%d" % (cyc, i))
        # TB writes 17 fields: 1 cyc + 16 outputs? Actually it writes:
        # cyc create_ready create_idx create_idx_vld bju_rd_vld bju_rd_data
        # bju_rd_cmplt special_rd_vld special_rd_data special_rd_cmplt
        # pop_pop_vld pop_data full mon_bundle_pc mon_cmplt_guard_pred_vld
        # -> 15 tokens total.  pop_data is one concatenated field.
        if len(toks) != 15:
            print("bad token count %d at %d" % (len(toks), i))
            errors += 1
            continue
        chk("create_ready", i, int(toks[1], 16), e["create_ready"])
        chk("create_idx", i, int(toks[2], 16), e["create_idx"])
        chk("create_idx_vld", i, int(toks[3], 16), e["create_idx_vld"])
        chk("bju_rd_vld", i, int(toks[4], 16), e["bju_rd_vld"])
        chk("bju_rd_data", i, int(toks[5], 16), e["bju_rd_data"])
        chk("bju_rd_cmplt", i, int(toks[6], 16), e["bju_rd_cmplt"])
        chk("special_rd_vld", i, int(toks[7], 16), e["special_rd_vld"])
        chk("special_rd_data", i, int(toks[8], 16), e["special_rd_data"])
        chk("special_rd_cmplt", i, int(toks[9], 16), e["special_rd_cmplt"])
        chk("pop_pop_vld", i, int(toks[10], 16), e["pop_pop_vld"])
        pop_int = int(toks[11], 16)
        mask = (1 << POP_W) - 1
        for k in range(3):
            chk("pop_data%d" % k, i, (pop_int >> (k * POP_W)) & mask,
                e["pop_data"][k])
        chk("full", i, int(toks[12], 16), e["full"])
        chk("mon_bundle_pc", i, int(toks[13], 16), e["mon_bundle_pc"])
        chk("mon_cmplt_gvld", i, int(toks[14], 16),
            e["mon_cmplt_guard_pred_vld"])

    # protocol/accounting invariants on golden trace
    # 1) no-drop: accepted creates counted == model.creates (golden); check
    #    accepted events sum matches.
    acc_creates = sum(((inp["create_vld"] & 3) & expected[i]["create_ready"])
                      .bit_count() for i, inp in enumerate(events))
    if acc_creates != model.creates:
        print("ERROR: create accounting mismatch")
        errors += 1

    print("NWDEC_P3_PCFIFO FINAL depth=%d creates=%d pops=%d reads=%d "
          "max_occ=%d full_bp=%d flush_clears=%d create_gated=%d errors=%d"
          % (G.PCF_DEPTH, model.creates, model.pops, model.reads,
             model.max_occ, model.full_bp, model.flush_clears,
             model.create_gated, errors))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
