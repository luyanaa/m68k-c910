#!/usr/bin/env python3
"""P3-D fault token TB golden generator + comparison.

Exercises token classification for both bare (mmu_en=0) and MMU-on
(mmu_en=1), misalign low2=0..3, direct overflow/underflow boundaries, indirect
high-bit range/canonical patterns, token priority, and the replaceable
canonical predicate parameter (mode 0 provisional vs mode 1 strict-sign).
Also structurally confirms the arm exports no CSR/mtval write ports (Pass 3
does not write CSR).

Prints:
  NWDEC_P3_FAULT FINAL cases=.. misalign=.. range=.. canon=.. bare_rc=..
                         mmu_rc=.. modes=2 csr_writes=0 errors=..
"""
from __future__ import annotations

import argparse
import os
import random
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import nwisa_p3d_golden as G  # noqa: E402
import nwisa_p3d_bju_check as BJ  # noqa: E402

MODE_KEYS = ["tgt_raw", "tgt_impl_width", "tgt_hi", "tgt_ok",
             "tgt_misaligned", "tgt_range_viol", "tgt_canon_viol", "mmu_en",
             "exc_class_fetch", "next_bundle_pc", "taken"]


def build_vectors(seed=0xFA0170):
    rng = random.Random(seed)
    vecs = []

    def add(cf, pc, blen, imm=0, src0=0, mmu=0, **kw):
        vecs.append(BJ.make_vec(rng, cf, pc, blen, imm, src0, mmu,
                                guard=1, trap=0, valid=1, pid=rng.getrandbits(5),
                                **kw))

    # Direct targets: all aliasing/overflow/misalign corners x bare/MMU.
    pcs = [0x00000000, 0x00000004, 0x80000000, 0x7FFFFFFC,
           0xFFFFFFF0, 0xFFFFFFFC, G.MASK_PC]
    imms = [0, 1, 2, 3, 4, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF,
            0x80000004, 0x7FFFFFFC, 0x40000000, 0xC0000000]
    for cf in (G.CF_JMP, G.CF_CALL):
        for pc in pcs:
            for imm in imms:
                for mmu in (0, 1):
                    add(cf, pc, 16, imm=imm, mmu=mmu,
                        dst_vld=1 if cf == G.CF_CALL else 0)

    # Indirect/ret: high-bit range/canon patterns x target low2 x bare/MMU.
    low_vals = [0x0000000000, 0x0000000001, 0x0000000002,
                0x0000000003, 0x0000000004, 0x000000_80000000]
    hi_patterns = [0, 0x1, 0x800000, 0xFFFFFF,
                   0x1000000, 0x500000, 0x900000]
    for cf in (G.CF_INDIRECT_BR, G.CF_RET):
        for low in low_vals:
            for hi in hi_patterns:
                src0 = ((hi & 0xFFFFFF) << 40) | (low & G.MASK_PC)
                for mmu in (0, 1):
                    add(cf, 0x80000000, 16, src0=src0, mmu=mmu)
    # Exact top-bit=1 hi=0 (mode0 legal / mode1 canonical illegal) corner.
    for low2 in range(4):
        src0 = (0x80000000 | low2)
        add(G.CF_RET, 0x80000000, 16, src0=src0, mmu=0)
        add(G.CF_INDIRECT_BR, 0x80000000, 16, src0=src0, mmu=1)
    # Non-CF tokens always clear.
    for cf in (G.CF_SEQ, G.CF_TRAP):
        for blen in (8, 16, 32, 64):
            for mmu in (0, 1):
                add(cf, 0x80000000, blen, mmu=mmu)
    # Seeded random token vectors.
    for _ in range(1500):
        cf = rng.choice([G.CF_JMP, G.CF_CALL, G.CF_RET, G.CF_INDIRECT_BR,
                         G.CF_SEQ, G.CF_TRAP])
        pc = (rng.getrandbits(40) & ~0x3) & G.MASK_PC
        imm = rng.choice([rng.getrandbits(32), 1, 2, 3, 0x7FFFFFFF,
                          0x80000000, 0xFFFFFFFF])
        src0 = rng.getrandbits(64)
        if rng.random() < 0.5:
            src0 &= ((1 << 40) - 1)
            if rng.random() < 0.5:
                src0 |= rng.choice([0, 0xFFFFFF]) << 40
        add(cf, pc, rng.choice([8, 12, 16, 32, 64]), imm=imm, src0=src0,
            mmu=rng.randint(0, 1))
    return vecs


def check_no_csr_ports():
    path = os.path.join(os.path.dirname(_HERE), "rtl", "ct_nwisa_bju_arm.v")
    if not os.path.exists(path):
        path = os.path.join(_HERE, "..", "rtl", "ct_nwisa_bju_arm.v")
    txt = open(path).read()
    # strip comments
    txt = re.sub(r"//.*", "", txt)
    txt = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
    forbidden = re.compile(r"\b(?:csr\w*|mtval\w*|mepc\w*|sepc\w*|epc\w*|"
                           r"cause\w*)\b", re.I)
    outs = re.findall(r"\boutput\b[^;]*;", txt)
    bad = [o for o in outs if forbidden.search(o)]
    return len(bad)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vvp", required=True)
    ap.add_argument("--workdir", default="/tmp/opencode/p3d")
    ap.add_argument("--seed", type=lambda x: int(x, 0), default=0xFA0170)
    args = ap.parse_args()
    os.makedirs(args.workdir, exist_ok=True)
    ev_path = os.path.join(args.workdir, "fault_events.txt")
    obs_path = os.path.join(args.workdir, "fault_obs.txt")
    vecs = build_vectors(args.seed)
    BJ.write_events(ev_path, vecs)

    p = subprocess.run(["vvp", args.vvp, "+EV=" + ev_path, "+OBS=" + obs_path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stdout)
        print(p.stderr)
        return 2

    with open(obs_path) as f:
        lines = [ln.strip() for ln in f if ln.strip()]

    errors = 0
    shown = 0
    c = {"misalign": 0, "range": 0, "canon": 0, "bare_rc": 0, "mmu_rc": 0}
    if len(lines) != len(vecs):
        print("ERROR: rows %d != vectors %d" % (len(lines), len(vecs)))
        errors += 1
    for i, ln in enumerate(lines):
        if i >= len(vecs):
            break
        toks = ln.split()
        if len(toks) != 1 + 2 * len(MODE_KEYS):
            print("ERROR bad token count %d at %d" % (len(toks), i))
            errors += 1
            break
        v = vecs[i]
        g0 = G.bju_golden(v["biq"], v["pcf"], v["src0"], v["mmu"],
                          v["guard"], v["trap"], v["valid"], v["pid"],
                          canon_mode=0)
        g1 = G.bju_golden(v["biq"], v["pcf"], v["src0"], v["mmu"],
                          v["guard"], v["trap"], v["valid"], v["pid"],
                          canon_mode=1)
        for mode, g in ((0, g0), (1, g1)):
            base = 1 + mode * len(MODE_KEYS)
            for j, k in enumerate(MODE_KEYS):
                got = int(toks[base + j], 16)
                if got != g[k]:
                    errors += 1
                    if shown < 25:
                        shown += 1
                        print("MISMATCH cyc=%d mode=%d field=%s got=%x exp=%x"
                              % (i, mode, k, got, g[k]))
        if g0["tgt_misaligned"]:
            c["misalign"] += 1
        if g0["tgt_range_viol"]:
            c["range"] += 1
        if g0["tgt_canon_viol"]:
            c["canon"] += 1
        if g0["exc_class_fetch"] in (1, 2):
            if g0["mmu_en"]:
                c["mmu_rc"] += 1
            else:
                c["bare_rc"] += 1
    csr_writes = check_no_csr_ports()
    if csr_writes:
        errors += 1
    print("NWDEC_P3_FAULT FINAL cases=%d misalign=%d range=%d canon=%d "
          "bare_rc=%d mmu_rc=%d modes=2 csr_writes=%d errors=%d"
          % (len(vecs), c["misalign"], c["range"], c["canon"],
             c["bare_rc"], c["mmu_rc"], csr_writes, errors))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
