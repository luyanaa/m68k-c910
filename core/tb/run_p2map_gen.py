#!/usr/bin/env python3
"""Generator for tb_p2map_exhaustive: canonical payloads via golden_rv64.

Enumerates the legal pipe2 branch/jump encoding space at the legacy decoder
input, translates each encoding through the golden model (canonical payload),
and writes one packed vector per line for the Verilog testbench:

    word[31:0]   = legacy opcode
    word[88:32]  = canonical 57-bit UISA_P2X payload
(24 hex digits, read with $readmemh)

No canonical translation logic is reimplemented here: branch classification,
function_id, condition attributes and the sign-extended 32-bit imm all come
from golden_rv64.decode().
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEN_DIR = os.path.join(HERE, "..", "generator")
sys.path.insert(0, GEN_DIR)

import golden_rv64 as g  # noqa: E402
import uisa_spec as spec  # noqa: E402

OC_BRANCH = spec.OP_CLASS["BRANCH"]
FN_JMP = spec.FN["JMP"]


def make_p2x(d):
    """Pack golden decode fields into the frozen 57-bit P2X layout."""
    oc = int(d["op_class"]) & 0x1F
    fn = int(d["function_id"]) & 0xFF
    at = int(d["attributes"]) & 0xFFF
    im = int(d["imm"]) & 0xFFFFFFFF
    p2x = oc | (fn << 5) | (at << 13) | (im << 25)
    return p2x


def p2x_of(opcode, length4, role=0):
    d = g.decode(opcode, length4, {}, role)
    return d, make_p2x(d)


class Emitter(object):
    def __init__(self, path):
        self.f = open(path, "w")
        self.n = 0
        self.cats = {}

    def add(self, cat, opcode, p2x):
        word = (opcode & 0xFFFFFFFF) | ((p2x & ((1 << 57) - 1)) << 32)
        self.f.write("%024x\n" % word)
        self.n += 1
        self.cats[cat] = self.cats.get(cat, 0) + 1

    def add_op(self, cat, opcode, length4, role=0):
        d, p2x = p2x_of(opcode, length4, role)
        self.add(cat, opcode, p2x)
        return d, p2x

    def close(self):
        self.f.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="/tmp/opencode/p2map_vectors.hex")
    args = ap.parse_args()

    em = Emitter(args.out)

    legal_b_funct3 = [0, 1, 4, 5, 6, 7]

    # ------------------------------------------------------------------
    # 1. B-format: full 12-bit variable immediate space (imm[12:1], bit0=0)
    #    x all six legal funct3.
    # ------------------------------------------------------------------
    for f3 in legal_b_funct3:
        for iv in range(1 << 12):
            op = g._enc_b(iv << 1, 0, 0, f3)
            em.add_op("B_full_imm", op, True)

    # ------------------------------------------------------------------
    # 2. B-format garbage in non-encoded rs1/rs2 fields (10 bits) across
    #    the full immediate space and all funct3.
    # ------------------------------------------------------------------
    garbage_rs = [0x000, 0x155, 0x2AA, 0x3FF, 0x0FF, 0x300, 0x1A5, 0x25A]
    for f3 in legal_b_funct3:
        for iv in range(1 << 12):
            for gv in garbage_rs:
                rs1 = gv & 0x1F
                rs2 = (gv >> 5) & 0x1F
                op = g._enc_b(iv << 1, rs2, rs1, f3)
                em.add_op("B_garbage_rs", op, True)

    # ------------------------------------------------------------------
    # 3. JAL: full 20-bit immediate space (imm[20:1], bit0=0), rd=0 (JMP).
    # ------------------------------------------------------------------
    for iv in range(1 << 20):
        op = g._enc_j(iv << 1, 0)
        em.add_op("JAL_full_imm_rd0", op, True)

    # ------------------------------------------------------------------
    # 4. JAL rd variance (JMP vs CALL) across boundary + dense-strided imm,
    #    plus LINK_JMP role.
    # ------------------------------------------------------------------
    def imm20_samples():
        s = []
        seen = set()
        # boundaries / sign / alternating patterns
        for v in [0, 1, 2, 3, 0x7FFFF, 0x80000, 0x80001, 0xFFFFF,
                  0xFFFFE, 0xAAAAA, 0x55555, 0x40000, 0x40001, 0x7FFFE,
                  0xFFFF0, 0x000F0]:
            if v not in seen:
                s.append(v)
                seen.add(v)
        for v in range(0, 1 << 20, 256):
            if v not in seen:
                s.append(v)
                seen.add(v)
        return s

    jal_imms = imm20_samples()
    for iv in jal_imms:
        for rd in range(32):
            op = g._enc_j(iv << 1, rd)
            em.add_op("JAL_rd_variance", op, True)

    # link-piece (ROLE_LINK_JMP=2): same p2x as normal CALL but dst_vld=0;
    # assert the 57-bit payload itself is invariant under role.
    link_diff = 0
    for iv in jal_imms:
        op = g._enc_j(iv << 1, 1)
        d0, p0 = p2x_of(op, True, 0)
        d2, p2 = p2x_of(op, True, 2)
        if p0 != p2:
            link_diff += 1
        em.add("JAL_LINK_JMP", op, p2)
    if link_diff:
        raise AssertionError("LINK_JMP role changed P2X payload for %d JAL vectors" % link_diff)

    # ------------------------------------------------------------------
    # 5. JALR: full 12-bit imm12 space (all 4096 values, INCLUDING imm[0]=1)
    #    x representative (rd, rs1) classes covering RET/JMPR/CALLR.
    # ------------------------------------------------------------------
    jalr_classes = [
        (0, 0), (0, 1), (0, 5), (0, 2), (0, 31),
        (1, 0), (1, 1), (1, 5), (5, 0), (31, 0), (31, 31), (7, 3),
    ]
    for (rd, rs1) in jalr_classes:
        for imm in range(1 << 12):
            op = g._enc_i(imm, rs1, 0, rd, 0x67)
            em.add_op("JALR_full_imm", op, True)

    # JALR LINK_JMP (CALLR keeps p2x invariant; verify under role=2)
    for (rd, rs1) in [(1, 0), (5, 1), (31, 31)]:
        for imm in range(1 << 12):
            op = g._enc_i(imm, rs1, 0, rd, 0x67)
            d0, p0 = p2x_of(op, True, 0)
            d2, p2 = p2x_of(op, True, 2)
            if p0 != p2:
                link_diff += 1
            em.add("JALR_LINK_JMP", op, p2)
    if link_diff:
        raise AssertionError("LINK_JMP role changed P2X payload for %d JALR vectors" % link_diff)

    # ------------------------------------------------------------------
    # 6. Full legal 16-bit encoding space (all words with op[1:0] != 11;
    #    op[1:0]==11 selects the 32-bit table in the legacy decoder, so
    #    those 16384 words are emitted as zero-extended 32-bit SHORT_32
    #    vectors below).  Covers full c.j/c.beqz/c.bnez/c.jr/c.jalr field
    #    enumeration and every reserved/illegal compressed encoding.
    # ------------------------------------------------------------------
    for w in range(1 << 16):
        if (w & 3) != 3:
            em.add_op("COMPRESSED_ALL16", w, False)
    for w in range(1 << 16):
        if (w & 3) == 3:
            em.add_op("SHORT_32", w, True)

    # LINK_JMP on compressed c.jalr (31 legal rd values)
    for rd in range(1, 32):
        # c.jalr = 1001 rd(5) 00000 10
        w = 0x9002 | (rd << 7)
        em.add_op("CJALR_LINK_JMP", w, False, role=2)

    # ------------------------------------------------------------------
    # 7. 32-bit non-branch / illegal coverage.
    # ------------------------------------------------------------------
    # All 32 base opcodes (low 2 bits = 11) x all funct3 x 16 field patterns.
    for k in range(32):
        op_base = (k << 2) | 3
        for f3 in range(8):
            for p in range(16):
                rs1 = (p * 5 + f3) & 0x1F
                rs2 = (p * 9 + k) & 0x1F
                rd = (p * 3 + 7) & 0x1F
                imm12 = (p * 0x111 + 0x100) & 0xFFF
                op = g._enc_i(imm12, rs1, f3, rd, op_base)
                if p & 8:
                    # replace low 7 bits with the whole R-type style opcode
                    op = (op & ~0x7F) | (op_base & 0x7F)
                    # spread field bits into funct7 domain
                    op ^= ((p * 0x13579) & 0xFE000000)
                em.add_op("NONBRANCH_32", op, True)

    # Illegal B-format funct3=2,3 over full immediate space.
    for f3 in (2, 3):
        for iv in range(1 << 12):
            op = g._enc_b(iv << 1, 0, 0, f3)
            em.add_op("ILLEGAL_B_F3", op, True)

    # Illegal JALR funct3=1..7 over full imm12.
    for f3 in range(1, 8):
        for imm in range(1 << 12):
            op = g._enc_i(imm, 0, f3, 1, 0x67)
            em.add_op("ILLEGAL_JALR_F3", op, True)

    # Deterministic pseudo-random 32-bit and 16-bit words (mixes
    # legal/non-branch/illegal).  32-bit words force op[1:0]=11; 16-bit words
    # force op[1:0]!=11 so the length flag always matches the opcode encoding.
    x = 0x12345678
    for _ in range(4096):
        x = (1103515245 * x + 12345) & 0xFFFFFFFF
        em.add_op("RANDOM_32", (x & ~3) | 3, True)
    for _ in range(4096):
        x = (1103515245 * x + 12345) & 0xFFFFFFFF
        q = x & 3
        if q == 3:
            q = 0
        em.add_op("RANDOM_16", (x & ~3) | q, False)

    em.close()
    for cat in sorted(em.cats):
        print("%-22s %d" % (cat, em.cats[cat]))
    print("TOTAL %d" % em.n)


if __name__ == "__main__":
    main()
