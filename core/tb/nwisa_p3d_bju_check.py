#!/usr/bin/env python3
"""P3-D BJU arm target-math TB golden generator + comparison.

Generates directed + seeded-random vectors (BIQ 81-bit view + pcfifo static
record + full 64-bit src0), runs core/tb/tb_p3d_bju_arm.v via vvp, compares
all CF-result metadata / token / completion outputs against
nwisa_p3d_golden.bju_golden.

Prints:
  NWDEC_P3_BJU FINAL cases=.. direct=.. indirect=.. misalign=..
                        range_canon=.. link=.. cmplt=.. errors=..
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
MASK_PC = G.MASK_PC
OUT_KEYS = [
    "bundle_pc", "bundle_len", "next_bundle_pc", "taken", "cf_kind",
    "trap_present", "guard_vld", "guard_pred", "bht_pred", "chk_idx",
    "macro_ref", "isa_meta_ref", "biq_src0_desc", "mon_view_consistent",
    "link_vld", "link_dst", "link_value", "link_we", "tgt_raw",
    "tgt_impl_width", "tgt_hi", "tgt_ok", "tgt_misaligned",
    "tgt_range_viol", "tgt_canon_viol", "mmu_en", "exc_class_fetch",
    "cmplt_vld", "cmplt_idx", "cmplt_next_pc", "cmplt_taken",
]


def make_vec(rng, cf, pc, blen, imm, src0, mmu, guard, trap, valid, pid,
             src0_vld=None, dst_vld=None, dst_idx=31, dst_class=0,
             gvld=None, gpred=None, ref=None, force_mismatch=False):
    if src0_vld is None:
        src0_vld = 0 if cf in (G.CF_JMP, G.CF_CALL) else 1
    if dst_vld is None:
        dst_vld = 1 if cf == G.CF_CALL else rng.randint(0, 1)
    if gvld is None:
        gvld = rng.randint(0, 1)
    if gpred is None:
        gpred = rng.randint(1, 31) if gvld else 0
    if ref is None:
        ref = rng.randint(1, 255)
    bht = rng.randint(0, 1)
    phint = bht  # pred_hint[0] == bht_pred; [1]==0
    biq = G.pack_biq(ref=ref, cf=cf, imm=imm & G.MASK32, src0_vld=src0_vld,
                     src0_idx=rng.randint(0, 63),
                     src0_class=rng.choice([0, 3, 9]),
                     dst_vld=dst_vld, dst_idx=dst_idx, dst_class=dst_class,
                     gvld=gvld, gpred=gpred, pred_hint=phint,
                     blen=blen)
    chk = rng.getrandbits(25)
    pcf_len = blen
    pcf_cf = cf
    pcf_gvld = gvld
    pcf_gpred = gpred
    pcf_ref = ref
    if force_mismatch:
        # exercise environment mismatch monitor (biq_len/cf/gvld/pred_hint)
        if rng.randint(0, 1):
            pcf_len = (blen + 4) & 0x7F
        else:
            pcf_gpred = (gpred + 1) & 0x1F
            biq = G.pack_biq(ref=ref, cf=cf, imm=imm & G.MASK32,
                             src0_vld=src0_vld,
                             src0_idx=rng.randint(0, 63),
                             src0_class=rng.choice([0, 3, 9]),
                             dst_vld=dst_vld, dst_idx=dst_idx,
                             dst_class=dst_class, gvld=gvld, gpred=gpred,
                             pred_hint=2, blen=blen)
    pcf = G.pack_static(pc, pcf_len, pcf_cf, pcf_gvld, pcf_gpred, bht,
                        chk, pcf_ref)
    return {
        "biq": biq, "pcf": pcf, "src0": src0 & G.MASK64,
        "mmu": mmu, "guard": guard, "trap": trap, "valid": valid,
        "pid": pid & 0x1F,
    }


def build_vectors(seed=0x0B1A5EED):
    rng = random.Random(seed)
    vecs = []

    def add(cf, pc, blen, imm=0, src0=0, mmu=0, guard=1, trap=0,
            valid=1, pid=0, **kw):
        vecs.append(make_vec(rng, cf, pc, blen, imm, src0, mmu, guard,
                             trap, valid, pid, **kw))

    # ---- directed: direct JMP/CALL ±2GB boundaries, sext, full byte add ----
    for imm in (0, 1, 2, 3, 4, 8, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF,
                0xFFFFFFFE, 0xFFFFFFFD, 0x7FFFFFFC, 0x80000004,
                0x40000000, 0xC0000000):
        add(G.CF_JMP, 0x80000000, 16, imm=imm, mmu=0, guard=1)
        add(G.CF_CALL, 0x80000010, 12, imm=imm, mmu=1, guard=1, pid=5,
            dst_vld=1)
    # pc near top of PC_W: overflow / wrap / exact boundary
    for pc in (0x00000000, 0x00000004, MASK_PC - 3, 0xFFFFFFF0,
               0x7FFFFFFC, 0x80000000):
        for imm in (0x7FFFFFFF, 0x80000000, 1, 0xFFFFFFFF):
            add(G.CF_JMP, pc, 8, imm=imm, mmu=0, guard=1)
    # link_dst from BIQ dst / constant fallback
    add(G.CF_CALL, 0x80000000, 24, imm=0x10, dst_vld=1, dst_idx=31,
        dst_class=0, pid=7)
    add(G.CF_CALL, 0x80000000, 24, imm=0x10, dst_vld=0, pid=8)
    # guard stub override (taken 0/1) + link_we
    for g in (0, 1):
        add(G.CF_JMP, 0x80000000, 16, imm=0x20, guard=g, pid=9)
        add(G.CF_CALL, 0x80000000, 16, imm=0x20, guard=g, pid=10, dst_vld=1)
        add(G.CF_RET, 0x80000000, 16, src0=0x000000_80000100, guard=g, pid=11)
        add(G.CF_INDIRECT_BR, 0x80000000, 16, src0=0x0000_0000_80000100,
            guard=g, pid=12)

    # ---- directed: indirect/ret full 64-bit targets (no truncation) ----
    indirect_vals = [
        0x0000000000000000,
        0x0000000000FFFFFF,  # within 40 bits, misaligned low2=3
        0x0000000000000001,
        0x0000000000000002,
        0x0000000000000003,
        0x0000008000000000,  # top bit of 40 set, high zero (mode0 legal)
        0x0000007FFFFFFC,
        0xFFFFFF8000000000,  # canonical sign ext of 40-bit negative
        0xFFFFFFFFFFFFFFFF,
        0xFFFFFFFFFFFFFFFC,
        0x0000010000000000,  # > 40-bit range, high nonzero all zero mix
        0x0100000000000000,
        0xFFFFFFFF00000000,  # high ones top zero -> noncanonical
        0x123456789ABCDEF0,
        0x8000000000000000,
        0x00000000FFFFFFFC,
    ]
    for v in indirect_vals:
        add(G.CF_INDIRECT_BR, 0x80000000, 16, src0=v, mmu=0, guard=1, pid=13)
        add(G.CF_RET, 0x80000000, 16, src0=v, mmu=1, guard=1, pid=14)

    # ---- directed: SEQ / TRAP / fallthrough / wrap / trap_present ----
    for cf in (G.CF_SEQ, G.CF_TRAP):
        for blen in (8, 12, 16, 32, 64):
            add(cf, 0x80000000, blen, mmu=0, guard=1, trap=1 if cf == G.CF_TRAP else 0)
            add(cf, 0xFFFFFFF0, blen, mmu=1, guard=1, trap=1)
    # wrap fallthrough near 2^PC_W
    add(G.CF_SEQ, MASK_PC - 3, 8, mmu=0, guard=1)
    add(G.CF_JMP, MASK_PC - 3, 8, imm=8, mmu=0, guard=1)

    # ---- directed: token / mmu_en / misalign + range/canon combinations ----
    for mmu in (0, 1):
        # direct misalign only
        for imm in (1, 2, 3):
            add(G.CF_JMP, 0x80000000, 16, imm=imm, mmu=mmu, guard=1)
        # direct range only (aligned)
        add(G.CF_JMP, 0xFFFFFFF0, 16, imm=0x20, mmu=mmu, guard=1)
        # direct range + misalign (misalign priority -> 3)
        add(G.CF_JMP, 0xFFFFFFF0, 16, imm=0x21, mmu=mmu, guard=1)
        # indirect misalign only
        add(G.CF_INDIRECT_BR, 0x80000000, 16, src0=0x80000001, mmu=mmu,
            guard=1)
        # indirect range only (high bits nonzero, misaligned? choose aligned)
        add(G.CF_RET, 0x80000000, 16, src0=0x0000010000000000, mmu=mmu,
            guard=1)
        # indirect canon only (mixed high bits but aligned)
        add(G.CF_INDIRECT_BR, 0x80000000, 16, src0=0xFFFFFFFF00000000,
            mmu=mmu, guard=1)
        # indirect both range + canon + misalign -> 3
        add(G.CF_RET, 0x80000000, 16, src0=0x123456789ABCDEF1, mmu=mmu,
            guard=1)
        # trap_present + valid_i completion
        add(G.CF_CALL, 0x80000000, 16, imm=0x31, mmu=mmu, guard=1,
            trap=1, valid=1, pid=31)
        add(G.CF_JMP, 0x80000000, 16, imm=0x31, mmu=mmu, guard=0,
            trap=0, valid=0, pid=30)
    # environment mismatch monitor directed (few)
    add(G.CF_CALL, 0x80000000, 16, imm=0x31, force_mismatch=True, pid=3)
    add(G.CF_JMP, 0x80000000, 16, imm=0x31, force_mismatch=True, pid=4)

    # ---- seeded random ----
    for _ in range(5000):
        cf = rng.choice([G.CF_SEQ, G.CF_JMP, G.CF_CALL, G.CF_RET,
                         G.CF_TRAP, G.CF_INDIRECT_BR])
        pc = (rng.getrandbits(PC_W) & ~0x3) & MASK_PC
        if rng.random() < 0.1:
            pc = rng.choice([0, 4, MASK_PC - 3, 0xFFFFFFF0, 0x80000000])
        blen = rng.choice([8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52,
                           56, 60, 64])
        imm = rng.getrandbits(32)
        if rng.random() < 0.35:
            imm = rng.choice([0, 1, 2, 3, 0x7FFFFFFF, 0x80000000,
                              0xFFFFFFFF, 0x80000004])
        r = rng.random()
        if r < 0.4:
            src0 = (rng.getrandbits(PC_W) & ~0x3) & MASK_PC
        elif r < 0.6:
            src0 = rng.getrandbits(64)
        elif r < 0.75:
            low = rng.getrandbits(PC_W)
            hi_mode = rng.choice([0, 1, 2])
            if hi_mode == 0:
                src0 = low
            elif hi_mode == 1:
                src0 = ((1 << (64 - PC_W)) - 1) << PC_W | low
            else:
                src0 = (rng.getrandbits(64 - PC_W) << PC_W) | low
        else:
            src0 = rng.choice(indirect_vals)
        mmu = rng.randint(0, 1)
        guard = rng.randint(0, 1)
        trap = rng.randint(0, 1)
        valid = rng.randint(0, 1)
        pid = rng.getrandbits(5)
        vecs.append(make_vec(rng, cf, pc, blen, imm, src0, mmu, guard,
                             trap, valid, pid))
    return vecs


def write_events(path, vecs):
    with open(path, "w") as f:
        for cyc, v in enumerate(vecs):
            f.write("%d %x %x %x %d %d %d %d %d\n" % (
                cyc, v["biq"], v["pcf"], v["src0"], v["mmu"], v["guard"],
                v["trap"], v["valid"], v["pid"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vvp", required=True)
    ap.add_argument("--workdir", default="/tmp/opencode/p3d")
    ap.add_argument("--seed", type=lambda x: int(x, 0), default=0x0B1A5EED)
    ap.add_argument("--canon-mode", type=int, default=0)
    args = ap.parse_args()
    os.makedirs(args.workdir, exist_ok=True)
    ev_path = os.path.join(args.workdir, "bju_events.txt")
    obs_path = os.path.join(args.workdir, "bju_obs.txt")
    vecs = build_vectors(args.seed)
    write_events(ev_path, vecs)

    p = subprocess.run(["vvp", args.vvp, "+EV=" + ev_path, "+OBS=" + obs_path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stdout)
        print(p.stderr)
        return 2

    with open(obs_path) as f:
        lines = [ln.strip() for ln in f if ln.strip()]

    errors = 0
    mism = 0
    shown = 0
    counter = {"direct": 0, "indirect": 0, "misalign": 0,
               "range_canon": 0, "link": 0, "cmplt": 0}
    if len(lines) != len(vecs):
        print("ERROR: rows %d != vectors %d" % (len(lines), len(vecs)))
        errors += 1
    for i, ln in enumerate(lines):
        if i >= len(vecs):
            break
        toks = ln.split()
        if len(toks) != 1 + len(OUT_KEYS):
            print("ERROR bad token count %d at %d" % (len(toks), i))
            errors += 1
            break
        v = vecs[i]
        exp = G.bju_golden(v["biq"], v["pcf"], v["src0"], v["mmu"],
                           v["guard"], v["trap"], v["valid"], v["pid"],
                           canon_mode=args.canon_mode)
        got = {"cyc": int(toks[0], 10)}
        for j, k in enumerate(OUT_KEYS):
            got[k] = int(toks[j + 1], 16)
        if got["cyc"] != i:
            errors += 1
        for k in OUT_KEYS:
            if got[k] != exp[k]:
                errors += 1
                mism += 1
                if shown < 25:
                    shown += 1
                    print("MISMATCH cyc=%d field=%s got=%x exp=%x" %
                          (i, k, got[k], exp[k]))
        # category counters from golden expectation
        b = G.unpack_biq(v["biq"])
        jc = b["cf"] in (G.CF_JMP, G.CF_CALL)
        ret = b["cf"] in (G.CF_RET, G.CF_INDIRECT_BR)
        is_direct = jc and not b["src0_vld"]
        is_indirect = ret or (jc and bool(b["src0_vld"]))
        if is_direct:
            counter["direct"] += 1
        if is_indirect:
            counter["indirect"] += 1
        if exp["tgt_misaligned"]:
            counter["misalign"] += 1
        if exp["tgt_range_viol"] or exp["tgt_canon_viol"]:
            counter["range_canon"] += 1
        if exp["link_vld"]:
            counter["link"] += 1
        if exp["cmplt_vld"]:
            counter["cmplt"] += 1

    print("NWDEC_P3_BJU FINAL cases=%d direct=%d indirect=%d misalign=%d "
          "range_canon=%d link=%d cmplt=%d errors=%d" %
          (len(vecs), counter["direct"], counter["indirect"],
           counter["misalign"], counter["range_canon"], counter["link"],
           counter["cmplt"], errors))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
