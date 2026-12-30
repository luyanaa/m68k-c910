#!/usr/bin/env python3
"""Factorized exhaustive proof vector generator for Pass 2c (INTEGRATION4 §6).

Enumerates the frozen pipe3/pipe4 domains (exact 490,168 adapter->mapper<->legacy
comparison vectors) plus a divergence-only cskyee=0 cache/sync scan used for the
accepted-divergence row table.

Each output line is one 64-bit packed vector:
  [31:0]  opcode
  [32]    slot_length (1 = 32-bit, 0 = compressed; derived from opcode low2
          except P3-C/P4-C where it is always 0)
  [36:33] slot_role
  [38:37] cp0_idu_fs
  [39]    cp0_idu_cskyee
  [40]    cp0_idu_vill
  [43:41] cp0 broadcast bits {tlb, fencei, fencerw}
  [50:44] pipe4 dst_preg (SC side-channel)
  [54:51] domain id (0..15)
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "generator"))
import uisa_spec as spec  # noqa: E402

# Domain ids and frozen expected counts from INTEGRATION4-CONTRACT.md §6.
DOMAINS = [
    (0,  "P3-C",     98304),
    (1,  "P3-L",     32768),
    (2,  "P3-FP",    65536),
    (3,  "P3-IDX",    1024),
    (4,  "P3-AMO",    2560),
    (5,  "P3-OTHER",   128),
    (6,  "P4-C",     98304),
    (7,  "P4-ST",    32768),
    (8,  "P4-FPST",  65536),
    (9,  "P4-IDX",    1024),
    (10, "P4-AMO",    1280),
    (11, "P4-FENCE", 65648),
    (12, "P4-CACHE", 16448),
    (13, "P4-SFENCE", 8200),
    (14, "P4-OTHER",   128),
    (15, "P4-SC",      512),
]
EXPECTED_TOTAL = 490168

OC_LOAD = spec.OP_CLASS["LOAD"]
OC_STORE_ADDR = spec.OP_CLASS["STORE_ADDR"]
OC_BARRIER = spec.OP_CLASS["BARRIER"]

ROLES_5 = (0, 3, 4, 5, 7)
ROLES_FENCE = (0, 8)   # NORMAL + FENCE_PIECE
ROLES_SC = (0, 4)      # NORMAL raw SC + AMO_SC piece


def enc_i(imm, rs1, f3, rd, op7):
    return (((imm & 0xFFF) << 20) | ((rs1 & 0x1F) << 15) |
            ((f3 & 7) << 12) | ((rd & 0x1F) << 7) | (op7 & 0x7F))


def enc_s(imm, rs2, rs1, f3, op7):
    return ((((imm >> 5) & 0x7F) << 25) | ((rs2 & 0x1F) << 20) |
            ((rs1 & 0x1F) << 15) | ((f3 & 7) << 12) |
            ((imm & 0x1F) << 7) | (op7 & 0x7F))


def pack(op, length, role, fs, cskyee, vill, cp0, dst, dom):
    v = (op & 0xFFFFFFFF)
    v |= (length & 1) << 32
    v |= (role & 0xF) << 33
    v |= (fs & 0x3) << 37
    v |= (cskyee & 1) << 39
    v |= (vill & 1) << 40
    v |= (cp0 & 0x7) << 41
    v |= (dst & 0x7F) << 44
    v |= (dom & 0xF) << 51
    return v


def ctx_defaults(**kw):
    c = dict(length=1, role=0, fs=3, cskyee=1, vill=0, cp0=0, dst=0)
    c.update(kw)
    return c


class Emitter(object):
    def __init__(self, path):
        self.fo = open(path, "w")
        self.counts = {}

    def emit(self, dom, op, **kw):
        c = ctx_defaults(**kw)
        v = pack(op, c["length"], c["role"], c["fs"], c["cskyee"],
                 c["vill"], c["cp0"], c["dst"], dom)
        self.fo.write("%016x\n" % v)
        self.counts[dom] = self.counts.get(dom, 0) + 1

    def close(self):
        self.fo.close()


def gen_domains(em):
    # ---- pipe3 (domains 0..5) ----
    # P3-C compressed: low16 all quadrants low2 != 3, fs 0/3.
    for w in range(1 << 16):
        if (w & 3) != 3:
            for fs in (0, 3):
                em.emit(0, w, length=0, fs=fs)

    # P3-L basic load (0000011): funct3 8 x imm12 4096.
    for f3 in range(8):
        for imm in range(1 << 12):
            em.emit(1, enc_i(imm, 0, f3, 0, 0x03))

    # P3-FP (0000111): funct3 8 x imm12 4096 x fs 2.
    for f3 in range(8):
        for imm in range(1 << 12):
            for fs in (0, 3):
                em.emit(2, enc_i(imm, 0, f3, 0, 0x07), fs=fs)

    # P3-IDX indexed loads (0001011 f3 {100,110}): top5 32 x shift 4
    #         x cskyee 2 x fs 2.
    for f3 in (4, 6):
        for top5 in range(32):
            for sh in range(4):
                for cskyee in (0, 1):
                    for fs in (0, 3):
                        op = ((top5 << 27) | (sh << 25) | (f3 << 12) | 0x0B)
                        em.emit(3, op, cskyee=cskyee, fs=fs)

    # P3-AMO (0101111): f3 2 x f5 32 x aq/rl 4 x rs2 zero/nonzero 2 x roles 5.
    for f3 in (2, 3):
        for f5 in range(32):
            for aqrl in range(4):
                for rs2nz in (0, 1):
                    rs2 = 1 if rs2nz else 0
                    for role in ROLES_5:
                        op = ((f5 << 27) | (aqrl << 25) | (rs2 << 20) |
                              (f3 << 12) | 0x2F)
                        em.emit(4, op, role=role)

    # P3-OTHER: low7 representative scan, slot_length from low2.
    for low7 in range(128):
        em.emit(5, low7, length=1 if (low7 & 3) == 3 else 0)

    # ---- pipe4 (domains 6..15) ----
    # P4-C compressed.
    for w in range(1 << 16):
        if (w & 3) != 3:
            for fs in (0, 3):
                em.emit(6, w, length=0, fs=fs)

    # P4-ST (0100011): funct3 8 x imm12 4096 (S-format).
    for f3 in range(8):
        for imm in range(1 << 12):
            em.emit(7, enc_s(imm, 0, 0, f3, 0x23))

    # P4-FPST (0100111): funct3 8 x imm12 4096 x fs 2.
    for f3 in range(8):
        for imm in range(1 << 12):
            for fs in (0, 3):
                em.emit(8, enc_s(imm, 0, 0, f3, 0x27), fs=fs)

    # P4-IDX indexed stores (f3 {101,111}): top5 32 x shift 4 x cskyee 2
    #         x fs 2.
    for f3 in (5, 7):
        for top5 in range(32):
            for sh in range(4):
                for cskyee in (0, 1):
                    for fs in (0, 3):
                        op = ((top5 << 27) | (sh << 25) | (f3 << 12) | 0x0B)
                        em.emit(9, op, cskyee=cskyee, fs=fs)

    # P4-AMO (0101111): f3 2 x f5 32 x aq/rl 4 x roles 5 (rs2 fixed 0).
    for f3 in (2, 3):
        for f5 in range(32):
            for aqrl in range(4):
                for role in ROLES_5:
                    op = ((f5 << 27) | (aqrl << 25) | (f3 << 12) | 0x2F)
                    em.emit(10, op, role=role)

    # P4-FENCE (0001111): fence imm12 x cp0 8 x roles 2 (65536)
    #             + fence.i cp0 8 x roles 2 (16)
    #             + illegal funct3 6 x cp0 8 x roles 2 (96) = 65648.
    for imm in range(1 << 12):
        op = (imm << 20) | 0x0F
        for cp0 in range(8):
            for role in ROLES_FENCE:
                em.emit(11, op, role=role, cp0=cp0)
    fence_i = (1 << 12) | 0x0F
    for cp0 in range(8):
        for role in ROLES_FENCE:
            em.emit(11, fence_i, role=role, cp0=cp0)
    for f3 in range(2, 8):
        op = (f3 << 12) | 0x0F
        for cp0 in range(8):
            for role in ROLES_FENCE:
                em.emit(11, op, role=role, cp0=cp0)

    # P4-CACHE/SYNC (0001011 f3=000): op[25:15] 2^11 x cp0 8 = 16384
    #             + top/rd illegal boundary representatives 8 x cp0 8 = 64.
    for ext11 in range(1 << 11):
        op = (ext11 << 15) | 0x0B
        for cp0 in range(8):
            em.emit(12, op, cp0=cp0)
    cache_base = 0x0020000B  # dcache.iall, rd=0, top6=0
    cache_bad = [
        cache_base | (1 << 26),
        cache_base | (1 << 27),
        cache_base | (1 << 28),
        cache_base | (1 << 29),
        cache_base | (1 << 30),
        cache_base | (1 << 31),
        cache_base | (1 << 7),             # rd != 0
        cache_base | (1 << 26) | (1 << 7), # top + rd both bad
    ]
    for op in cache_bad:
        for cp0 in range(8):
            em.emit(12, op, cp0=cp0)

    # P4-SFENCE.VMA: rs1/rs2 2^10 x cp0 8 = 8192 + rd/illegal reps 8.
    sf_base = (0b0001001 << 25) | 0x73
    for rs1 in range(32):
        for rs2 in range(32):
            op = sf_base | (rs2 << 20) | (rs1 << 15)
            for cp0 in range(8):
                em.emit(13, op, cp0=cp0)
    sf_bad = [
        sf_base | (1 << 7),
        sf_base | (31 << 7),
        (0b0001000 << 25) | 0x73,
        (0b0001010 << 25) | 0x73,
        sf_base | (4 << 12),          # funct3=100 reserved
        sf_base | (1 << 31),
        (0b0001001 << 25) | 0x0B,     # wrong low7 (custom-0)
        (0b0001001 << 25) | 0x7F,     # unknown low7
    ]
    for op in sf_bad:
        em.emit(13, op)

    # P4-OTHER: low7 representative scan.
    for low7 in range(128):
        em.emit(14, low7, length=1 if (low7 & 3) == 3 else 0)

    # P4-SC dst_preg: {sc.w,sc.d} 2 x 2^7 dst_preg x roles 2 = 512.
    for f3 in (2, 3):
        for dst in range(128):
            for role in ROLES_SC:
                op = (0b00011 << 27) | (f3 << 12) | 0x2F
                em.emit(15, op, dst=dst, role=role)


def gen_extra(outpath):
    """Divergence-only scan: cskyee=0 custom cache/sync rows (2^11 x cp0 8)."""
    em = Emitter(outpath)
    for ext11 in range(1 << 11):
        op = (ext11 << 15) | 0x0B
        for cp0 in range(8):
            em.emit(12, op, cskyee=0, cp0=cp0)
    em.close()
    return em.counts.get(12, 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="/tmp/opencode/p2c/vectors.hex")
    ap.add_argument("extra", nargs="?",
                    default="/tmp/opencode/p2c/extra_div_vectors.hex")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    em = Emitter(args.out)
    gen_domains(em)
    em.close()

    ok = True
    total = 0
    for dom, name, expected in DOMAINS:
        got = em.counts.get(dom, 0)
        total += got
        good = (got == expected)
        ok = ok and good
        print("P2C_GEN domain=%d name=%s count=%d expected=%d %s" %
              (dom, name, got, expected, "OK" if good else "MISMATCH"))
    good = (total == EXPECTED_TOTAL)
    ok = ok and good
    print("P2C_GEN TOTAL count=%d expected=%d %s" %
          (total, EXPECTED_TOTAL, "OK" if good else "MISMATCH"))

    nex = gen_extra(args.extra)
    print("P2C_GEN EXTRA name=cskyee0_cache count=%d expected=16384 %s" %
          (nex, "OK" if nex == 16384 else "MISMATCH"))
    ok = ok and (nex == 16384)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
