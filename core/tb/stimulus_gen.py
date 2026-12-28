#!/usr/bin/env python3
"""Lane A differential verification stimulus generator (Pass 1).

Writes vectors.hex consumed by tb_lanea.v and golden_run.py.
NEVER reimplements decode semantics: this file only builds stimulus words
and assigns natural slot_inst_type classes for the non-AMO/non-pseudo vectors
(the adapter currently ignores slot_inst_type; documented for Lane B).

Usage:
  python3 stimulus_gen.py [--full] [--out PATH] [--seed N]
Quick (default): L1 directed + L2 bit-scramble + 20k constrained random.
Full (--full)  : L1 + L2 + 100k rnd32 + 50k rnd16 + 10k AMO + 20k cskyee=0.
"""

import argparse
import random
import sys

# ---------------------------------------------------------------------------
# inst_type one-hot mapping (ADAPTER-PORTS.md section 2, TYPE_WIDTH=10)
# ---------------------------------------------------------------------------
INST_TYPE = {
    "ALU":     0x001,
    "BJU":     0x002,
    "MULT":    0x004,
    "DIV":     0x008,
    "LSU":     0x010,
    "LSU_P5":  0x030,
    "PIPE67":  0x040,
    "PIPE6":   0x080,
    "PIPE7":   0x100,
    "SPECIAL": 0x200,
}

# Stimulus default context ("max coverage legality"):
DEF_FS = 3
DEF_FRM = 0
DEF_VILL = False
DEF_CSKYEE = True

DEFAULT_SEED = 0x5A17C910


def classify_inst_type(op, length4, role, ctx=None):
    """Natural legacy IR_INST_TYPE for a vector (documented in vectors header)."""
    if role == 6:
        return INST_TYPE["ALU"]       # AMO_ALU synthetic ALU piece
    if role == 1:
        return INST_TYPE["SPECIAL"]   # pseudo-AUIPC piece
    if role == 2:
        return INST_TYPE["BJU"]       # LINK_JMP piece
    if role in (3, 5):
        return INST_TYPE["LSU"]       # LR / AMO load piece
    if role in (4, 7):
        return INST_TYPE["LSU_P5"]    # SC / AMO store piece
    if role == 8:
        return INST_TYPE["LSU"]       # fence-expansion piece

    if not length4:
        q = op & 3
        f3 = (op >> 13) & 7
        if q == 0:
            if f3 == 0:
                return INST_TYPE["ALU"]
            if f3 in (1, 5):
                return INST_TYPE["PIPE67"]   # c.fld/c.fsd
            if f3 in (2, 3, 6, 7):
                return INST_TYPE["LSU"]      # c.lw/ld/sw/sd
            return INST_TYPE["SPECIAL"]      # q0 f3=4 reserved
        if q == 1:
            if f3 in (5, 6, 7):
                return INST_TYPE["BJU"]
            return INST_TYPE["ALU"]
        if q == 2:
            if f3 in (1, 5):
                return INST_TYPE["PIPE67"]
            if f3 in (2, 3, 6, 7):
                return INST_TYPE["LSU"]
            if f3 == 4:
                rs2 = (op >> 2) & 0x1f
                b12 = (op >> 12) & 1
                rd = (op >> 7) & 0x1f
                if rs2 == 0:
                    if b12 and rd == 0:
                        return INST_TYPE["SPECIAL"]  # c.ebreak
                    return INST_TYPE["BJU"]           # c.jr/c.jalr
                return INST_TYPE["ALU"]               # c.mv/c.add
            if f3 == 0:
                return INST_TYPE["ALU"]
            return INST_TYPE["SPECIAL"]
        return INST_TYPE["SPECIAL"]

    opc = op & 0x7f
    f3 = (op >> 12) & 7
    f7 = (op >> 25) & 0x7f
    if opc in (0x33, 0x3B):
        if f7 == 1:
            if opc == 0x33 and f3 >= 4:
                return INST_TYPE["DIV"]
            if opc == 0x3B and f3 >= 4:
                return INST_TYPE["DIV"]
            return INST_TYPE["MULT"]
        return INST_TYPE["ALU"]
    if opc in (0x13, 0x1B, 0x37, 0x17):
        return INST_TYPE["ALU"]
    if opc in (0x63, 0x6F, 0x67):
        return INST_TYPE["BJU"]
    if opc in (0x03, 0x23, 0x2F):
        return INST_TYPE["LSU"]
    if opc == 0x0F:
        return INST_TYPE["SPECIAL"]
    if opc == 0x73:
        return INST_TYPE["SPECIAL"]
    if opc in (0x53, 0x43, 0x47, 0x4B, 0x4F):
        return INST_TYPE["PIPE67"]
    if opc in (0x07, 0x27):
        return INST_TYPE["PIPE67"] if f3 in (1, 2, 3) else INST_TYPE["PIPE6"]
    if opc == 0x57:
        return INST_TYPE["PIPE6"]
    if opc == 0x0B:
        if f3 in (4, 5):
            return INST_TYPE["LSU"]
        if f3 in (6, 7):
            return INST_TYPE["PIPE67"]
        if f3 == 0:
            return INST_TYPE["SPECIAL"]
        return INST_TYPE["ALU"]
    return INST_TYPE["SPECIAL"]


# ---------------------------------------------------------------------------
# 32-bit instruction encoders
# ---------------------------------------------------------------------------
def enc_r(f7, rs2, rs1, f3, rd, opc=0x33):
    return (((f7 & 0x7f) << 25) | ((rs2 & 0x1f) << 20) |
            ((rs1 & 0x1f) << 15) | ((f3 & 7) << 12) |
            ((rd & 0x1f) << 7) | (opc & 0x7f))


def enc_i(imm, rs1, f3, rd, opc):
    return (((imm & 0xfff) << 20) | ((rs1 & 0x1f) << 15) |
            ((f3 & 7) << 12) | ((rd & 0x1f) << 7) | (opc & 0x7f))


def enc_s(imm, rs2, rs1, f3, opc=0x23):
    imm &= 0xfff
    return (((imm >> 5) & 0x7f) << 25) | ((rs2 & 0x1f) << 20) | \
           ((rs1 & 0x1f) << 15) | ((f3 & 7) << 12) | \
           ((imm & 0x1f) << 7) | (opc & 0x7f)


def enc_b(imm, rs2, rs1, f3, opc=0x63):
    imm &= 0x1fff
    return (((imm >> 12) & 1) << 31) | (((imm >> 5) & 0x3f) << 25) | \
           ((rs2 & 0x1f) << 20) | ((rs1 & 0x1f) << 15) | \
           ((f3 & 7) << 12) | (((imm >> 1) & 0xf) << 8) | \
           (((imm >> 11) & 1) << 7) | (opc & 0x7f)


def enc_u(imm20, rd, opc):
    return ((imm20 & 0xfffff) << 12) | ((rd & 0x1f) << 7) | (opc & 0x7f)


def enc_j(imm, rd, opc=0x6f):
    imm &= 0x1fffff
    return (((imm >> 20) & 1) << 31) | (((imm >> 1) & 0x3ff) << 21) | \
           (((imm >> 11) & 1) << 20) | (((imm >> 12) & 0xff) << 12) | \
           ((rd & 0x1f) << 7) | (opc & 0x7f)


# ---------------------------------------------------------------------------
# Compressed (RVC) encoders -- low 16 bits only
# ---------------------------------------------------------------------------
def c_addi4spn(imm10, rdp):
    return (0 << 13) | (((imm10 >> 6) & 0xf) << 7) | \
           (((imm10 >> 4) & 3) << 11) | (((imm10 >> 3) & 1) << 5) | \
           (((imm10 >> 2) & 1) << 6) | ((rdp & 7) << 2) | 0


def c_ldstyle(f3, imm, rdp, rs1p):
    # f3 1=fld,3=ld,5=fsd,7=sd: imm = op[6:5]<<6 | op[12:10]<<3
    return (f3 << 13) | (((imm >> 3) & 7) << 10) | \
           (((imm >> 6) & 3) << 5) | ((rs1p & 7) << 7) | \
           ((rdp & 7) << 2) | 0


def c_lwstyle(f3, imm, rdp, rs1p):
    # f3 2=lw,6=sw: imm = op[5]<<6 | op[12:10]<<3 | op[6]<<2
    return (f3 << 13) | (((imm >> 3) & 7) << 10) | \
           (((imm >> 6) & 1) << 5) | ((rs1p & 7) << 7) | \
           ((rdp & 7) << 2) | (((imm >> 2) & 1) << 6) | 0


def c_ci(f3, imm6, rd):
    return 1 | (f3 << 13) | (((imm6 >> 5) & 1) << 12) | \
           ((imm6 & 0x1f) << 2) | ((rd & 0x1f) << 7)


def c_addi16sp(imm10):
    return 1 | (3 << 13) | (2 << 7) | (((imm10 >> 9) & 1) << 12) | \
           (((imm10 >> 7) & 3) << 3) | (((imm10 >> 6) & 1) << 5) | \
           (((imm10 >> 5) & 1) << 2) | (((imm10 >> 4) & 1) << 6)


def c_shift_andi(op2, bit12, rdp, lo5):
    return 1 | (4 << 13) | ((bit12 & 1) << 12) | ((op2 & 3) << 10) | \
           ((rdp & 7) << 7) | ((lo5 & 0x1f) << 2)


def c_reg_group(b12, sub, rdp, rs2p):
    return 1 | (4 << 13) | ((b12 & 1) << 12) | (3 << 10) | \
           ((rdp & 7) << 7) | ((sub & 3) << 5) | ((rs2p & 7) << 2)


def c_cj(imm12):
    imm12 &= 0xfff
    return (1 | (5 << 13) | (((imm12 >> 11) & 1) << 12) |
            (((imm12 >> 4) & 1) << 11) | (((imm12 >> 9) & 1) << 10) |
            (((imm12 >> 8) & 1) << 9) | (((imm12 >> 10) & 1) << 8) |
            (((imm12 >> 6) & 1) << 7) | (((imm12 >> 7) & 1) << 6) |
            (((imm12 >> 3) & 1) << 5) | (((imm12 >> 2) & 1) << 4) |
            (((imm12 >> 1) & 1) << 3) | (((imm12 >> 5) & 1) << 2))


def c_cb(f3, imm9, rs1p):
    imm9 &= 0x1ff
    return (1 | (f3 << 13) | (((imm9 >> 8) & 1) << 12) |
            (((imm9 >> 4) & 1) << 11) | (((imm9 >> 3) & 1) << 10) |
            ((rs1p & 7) << 7) | (((imm9 >> 7) & 1) << 6) |
            (((imm9 >> 6) & 1) << 5) | (((imm9 >> 2) & 1) << 4) |
            (((imm9 >> 1) & 1) << 3) | (((imm9 >> 5) & 1) << 2))


def c_slli(rd, shamt6):
    return 2 | (((shamt6 >> 5) & 1) << 12) | \
           ((shamt6 & 0x1f) << 2) | ((rd & 0x1f) << 7)


def c_lwsp(rd, imm):
    return (2 | (2 << 13) | (((imm >> 6) & 3) << 2) |
            (((imm >> 5) & 1) << 12) | (((imm >> 2) & 7) << 4) |
            ((rd & 0x1f) << 7))


def c_ldsp(f3, rd, imm):
    return (2 | (f3 << 13) | (((imm >> 6) & 7) << 2) |
            (((imm >> 5) & 1) << 12) | (((imm >> 3) & 3) << 5) |
            ((rd & 0x1f) << 7))


def c_swsp(rs2, imm):
    return (2 | (6 << 13) | (((imm >> 2) & 0xf) << 9) |
            (((imm >> 6) & 3) << 7) | ((rs2 & 0x1f) << 2))


def c_sdsp(f3, rs2, imm):
    return (2 | (f3 << 13) | (((imm >> 3) & 7) << 10) |
            (((imm >> 6) & 7) << 7) | ((rs2 & 0x1f) << 2))


def c_q2_f3_4(rd, rs2, b12):
    return 2 | (4 << 13) | ((b12 & 1) << 12) | ((rd & 0x1f) << 7) | \
           ((rs2 & 0x1f) << 2)


class Stim:
    def __init__(self):
        self.rows = []

    def add(self, op, length4, role=0, tag="", layer=1, split=0,
            fs=DEF_FS, frm=DEF_FRM, vill=DEF_VILL, cskyee=DEF_CSKYEE):
        op &= 0xFFFFFFFF
        self.rows.append({
            "op": op, "length4": 1 if length4 else 0, "role": role & 0xf,
            "split": split & 1, "fs": fs & 3, "frm": frm & 7,
            "vill": 1 if vill else 0, "cskyee": 1 if cskyee else 0,
            "layer": layer, "tag": tag,
        })


# ---------------------------------------------------------------------------
# L1 directed
# ---------------------------------------------------------------------------
def gen_l1(s):
    # ---- LUI / AUIPC ----
    for i, (rd, imm) in enumerate([(1, 0x00001), (5, 0x80000), (31, 0xabcde)]):
        s.add(enc_u(imm, rd, 0x37), True, tag="lui")
        s.add(enc_u(imm, rd, 0x17), True, tag="auipc")

    # ---- JAL / JALR ----
    for i, (rd, imm) in enumerate([(0, 0x100), (1, -0x1000), (5, 0x7fffe)]):
        s.add(enc_j(imm, rd), True, tag="jal")
    for i, (rd, rs1, imm) in enumerate([(0, 1, 0), (1, 2, 0x7ff), (0, 5, -4)]):
        s.add(enc_i(imm, rs1, 0, rd, 0x67), True, tag="jalr_ret" if (rd == 0 and rs1 in (1, 5)) else "jalr")

    # ---- conditional branches ----
    for f3 in (0, 1, 4, 5, 6, 7):
        for i, (rs1, rs2, imm) in enumerate([(1, 2, 0x100), (10, 11, -0x800), (31, 0, 0x7fe)]):
            s.add(enc_b(imm, rs2, rs1, f3), True, tag="br_f3%d" % f3)

    # ---- loads ----
    for f3 in range(7):
        for i, (rd, rs1, imm) in enumerate([(1, 2, 0x10), (5, 6, -0x800), (31, 2, 0x7ff)]):
            s.add(enc_i(imm, rs1, f3, rd, 0x03), True, tag="load_f3%d" % f3)

    # ---- stores ----
    for f3 in range(4):
        for i, (rs2, rs1, imm) in enumerate([(3, 4, 0x10), (5, 6, -0x800), (31, 2, 0x7ff)]):
            s.add(enc_s(imm, rs2, rs1, f3), True, tag="store_f3%d" % f3)

    # ---- OP-IMM ----
    for f3, name in [(0, "addi"), (2, "slti"), (3, "sltiu"),
                     (4, "xori"), (6, "ori"), (7, "andi")]:
        for i, (rd, rs1, imm) in enumerate([(1, 2, 0x123), (5, 6, -0x800), (31, 0, 0x7ff)]):
            s.add(enc_i(imm, rs1, f3, rd, 0x13), True, tag="i_" + name)
    for name, bit30 in [("slli", 0), ("srli", 0), ("srai", 0x20)]:
        f3 = 1 if name == "slli" else 5
        for i, (rd, rs1, sh) in enumerate([(1, 2, 0), (5, 6, 31), (31, 2, 63)]):
            s.add(enc_i(bit30 << 5 | sh, rs1, f3, rd, 0x13), True, tag="i_" + name)

    # ---- OP-IMM-32 ----
    for i, (rd, rs1, imm) in enumerate([(1, 2, 0x123), (5, 6, -1), (31, 0, 0x7ff)]):
        s.add(enc_i(imm, rs1, 0, rd, 0x1b), True, tag="i_addiw")
    for name, bit30 in [("slliw", 0), ("srliw", 0), ("sraiw", 0x20)]:
        f3 = 1 if "ll" in name else 5
        for i, (rd, rs1, sh) in enumerate([(1, 2, 0), (5, 6, 31), (31, 2, 15)]):
            s.add(enc_i((bit30 << 5) | sh, rs1, f3, rd, 0x1b), True, tag="i_" + name)

    # ---- OP (64-bit) ----
    for f3, name in [(0, "add"), (1, "sll"), (2, "slt"), (3, "sltu"),
                     (4, "xor"), (5, "srl"), (6, "or"), (7, "and")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            s.add(enc_r(0, rs2, rs1, f3, rd), True, tag="r_" + name)
    for f3, name in [(0, "sub"), (5, "sra")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            s.add(enc_r(0x20, rs2, rs1, f3, rd), True, tag="r_" + name)
    for f3, name in [(0, "mul"), (1, "mulh"), (2, "mulhsu"), (3, "mulhu"),
                     (4, "div"), (5, "divu"), (6, "rem"), (7, "remu")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            s.add(enc_r(1, rs2, rs1, f3, rd), True, tag="r_" + name)
    # raw T-Head pseudo min/max encodings are illegal outside AMO_ALU role
    for f7, f3, name in [(0x20, 2, "min_raw"), (0x20, 3, "minu_raw"),
                         (0x30, 2, "max_raw"), (0x30, 3, "maxu_raw")]:
        s.add(enc_r(f7, 3, 2, f3, 1), True, tag=name)

    # ---- OP-32 (word) ----
    for f3, name in [(0, "addw"), (1, "sllw"), (5, "srlw")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            s.add(enc_r(0, rs2, rs1, f3, rd, 0x3b), True, tag="r_" + name)
    for f3, name in [(0, "subw"), (5, "sraw")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            s.add(enc_r(0x20, rs2, rs1, f3, rd, 0x3b), True, tag="r_" + name)
    for f3, name in [(0, "mulw"), (4, "divw"), (5, "divuw"), (6, "remw"), (7, "remuw")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            s.add(enc_r(1, rs2, rs1, f3, rd, 0x3b), True, tag="r_" + name)
    for f7, f3, name in [(0x20, 2, "minw_raw"), (0x20, 3, "minuw_raw"),
                         (0x30, 2, "maxw_raw"), (0x30, 3, "maxuw_raw")]:
        s.add(enc_r(f7, 3, 2, f3, 1, 0x3b), True, tag=name)

    # ---- MISC-MEM: FENCE / FENCE.I ----
    for i, (fm, pred, succ) in enumerate([(0, 0xf, 0xf), (1, 0x3, 0x3), (0xf, 0, 0)]):
        s.add(enc_i((fm << 8) | (pred << 4) | succ, 0, 0, 0, 0x0f), True, tag="fence")
    for i, imm in enumerate([0, 0x123, 0x7ff]):
        s.add(enc_i(imm, 0, 1, 0, 0x0f), True, tag="fence_i")

    # ---- SYSTEM / CSR ----
    s.add(0x00000073, True, tag="sys_ecall")
    s.add(0x00100073, True, tag="sys_ebreak")
    s.add(0x10200073, True, tag="sys_sret")
    s.add(0x10500073, True, tag="sys_wfi")
    s.add(0x30200073, True, tag="sys_mret")
    for i, (rs1, rs2) in enumerate([(0, 0), (1, 0), (0, 2), (3, 4)]):
        s.add(enc_i(0x09 << 8, rs1, 0, 0, 0x73) | (rs2 << 20), True, tag="sys_sfence")
    for f3, name in [(1, "csrrw"), (2, "csrrs"), (3, "csrrc")]:
        for i, (rd, rs1, csr) in enumerate([(1, 2, 0x300), (5, 6, 0x100), (31, 0, 0xc00)]):
            s.add(enc_i(csr, rs1, f3, rd, 0x73), True, tag="csr_" + name)
    for f3, name in [(5, "csrrwi"), (6, "csrrsi"), (7, "csrrci")]:
        for i, (rd, zimm, csr) in enumerate([(1, 0, 0x300), (5, 31, 0x100), (31, 5, 0xc00)]):
            s.add(enc_i(csr, zimm, f3, rd, 0x73), True, tag="csr_" + name)
    # illegal system forms
    s.add(enc_i(0x09 << 8, 0, 0, 1, 0x73), True, tag="sys_sfence_rd_nonzero")
    s.add(enc_i(0x300, 0, 4, 1, 0x73), True, tag="sys_f3_4_illegal")

    # ---- AMO raw: all 9 funct5 x {.w,.d} plus LR/SC ----
    amo_f5 = [(0, "amoadd"), (1, "amoswap"), (4, "amoxor"), (8, "amoor"),
              (12, "amoand"), (16, "amomin"), (20, "amomax"),
              (24, "amominu"), (28, "amomaxu")]
    for f5, name in amo_f5:
        for f3, suf in [(2, "w"), (3, "d")]:
            for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
                op = enc_r(0, rs2, rs1, f3, rd, 0x2f) | (f5 << 27)
                s.add(op, True, tag="amo_%s_%s" % (name, suf))
    for f5, name in [(2, "lr"), (3, "sc")]:
        for f3, suf in [(2, "w"), (3, "d")]:
            for i, (rd, rs1) in enumerate([(1, 2), (5, 6), (31, 30)]):
                op = enc_r(0, 0, rs1, f3, rd, 0x2f) | (f5 << 27)
                s.add(op, True, tag="%s_%s" % (name, suf))
    # LR with rs2 != 0 (illegal) and aq/rl variants
    s.add(enc_r(0, 3, 2, 2, 1, 0x2f) | (2 << 27), True, tag="lr_w_rs2_nonzero")
    s.add((enc_r(0, 3, 2, 2, 1, 0x2f) | (0 << 27)) | (1 << 26) | (1 << 25),
          True, tag="amo_add_w_aqrl")
    # illegal AMO funct3=0/1
    s.add(enc_r(0, 3, 2, 0, 1, 0x2f), True, tag="amo_f3_illegal")

    # ---- legacy pseudo / split pieces ----
    # pseudo-auipc: roles 0 and 1, lengths 4 and 2
    for role in (0, 1):
        for length4 in (True, False):
            for i, rd in enumerate([1, 5, 7]):
                if length4:
                    op = enc_i(0, 0, 0, rd, 0x1f) | 0x1f
                else:
                    op = 0x101f0000 | c_ci(0, 0, rd) | (0x1f << 16)
                    # low 7 bits must be 7'b0011111: use low16 word ending x1f
                    op = 0x56780000 | (0x1f) | ((rd & 0x1f) << 7)
                s.add(op, length4, role=role, tag="pseudo_auipc_r%d" % role)

    # LINK_JMP role 2 pieces (JAL / JALR / C.JALR), plus role 0 controls
    for role in (0, 2):
        for i, (rd, imm) in enumerate([(1, 0x100), (5, -0x800), (7, 0x7fe)]):
            s.add(enc_j(imm, rd), True, role=role, tag="link_jmp_jal_r%d" % role)
            s.add(enc_i(imm & 0xfff, 2, 0, rd, 0x67), True, role=role,
                  tag="link_jmp_jalr_r%d" % role)
        for i, rd in enumerate([1, 5, 7]):
            s.add(c_q2_f3_4(rd, 0, 1), False, role=role, tag="link_jmp_cjalr_r%d" % role)

    # AMO roles 3-7 with .w/.d variants
    # role 3 AMO_LR
    for f3, suf in [(2, "w"), (3, "d")]:
        for i, (rd, rs1) in enumerate([(1, 2), (5, 6), (31, 30)]):
            s.add(enc_r(0, 0, rs1, f3, rd, 0x2f) | (2 << 27), True,
                  role=3, tag="role3_lr_%s" % suf)
    s.add(enc_r(0, 3, 2, 2, 1, 0x2f) | (2 << 27), True, role=3,
          tag="role3_lr_w_badrs2")
    # role 4 AMO_SC
    for f3, suf in [(2, "w"), (3, "d")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            s.add(enc_r(0, rs2, rs1, f3, rd, 0x2f) | (3 << 27), True,
                  role=4, tag="role4_sc_%s" % suf)
    # role 5 AMO_LOAD (all 9 AMO funct5 x w/d)
    for f5, name in amo_f5:
        for f3, suf in [(2, "w"), (3, "d")]:
            for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7)]):
                s.add(enc_r(0, rs2, rs1, f3, rd, 0x2f) | (f5 << 27), True,
                      role=5, tag="role5_%s_%s" % (name, suf))
    # role 6 AMO_ALU: synthetic ALU opcodes incl. pseudo min/max (legal only here)
    alu_synth = [
        ("addi", enc_i(0, 0, 0, 0, 0x13), True),
        ("add", enc_r(0, 0, 0, 0, 0, 0x33), True),
        ("sub", enc_r(0x20, 0, 0, 0, 0, 0x33), True),
        ("xor", enc_r(0, 0, 0, 4, 0, 0x33), True),
        ("and", enc_r(0, 0, 0, 7, 0, 0x33), True),
        ("or", enc_r(0, 0, 0, 6, 0, 0x33), True),
        ("addw", enc_r(0, 0, 0, 0, 0, 0x3b), True),
        ("min", enc_r(0x20, 3, 2, 2, 1), True),
        ("minu", enc_r(0x20, 3, 2, 3, 1), True),
        ("max", enc_r(0x30, 3, 2, 2, 1), True),
        ("maxu", enc_r(0x30, 3, 2, 3, 1), True),
        ("minw", enc_r(0x20, 3, 2, 2, 1, 0x3b), True),
        ("minuw", enc_r(0x20, 3, 2, 3, 1, 0x3b), True),
        ("maxw", enc_r(0x30, 3, 2, 2, 1, 0x3b), True),
        ("maxuw", enc_r(0x30, 3, 2, 3, 1, 0x3b), True),
    ]
    for name, op, l4 in alu_synth:
        s.add(op, l4, role=6, tag="role6_%s" % name)
        s.add(op, l4, role=0, tag="raw_%s_role0" % name)
    # role 7 AMO_STORE
    for f5, name in amo_f5:
        for f3, suf in [(2, "w"), (3, "d")]:
            for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7)]):
                s.add(enc_r(0, rs2, rs1, f3, rd, 0x2f) | (f5 << 27), True,
                      role=7, tag="role7_%s_%s" % (name, suf))

    # fence pieces role 8 (both pseudo opcodes) and role 0
    for role in (8, 0):
        for i, op in enumerate([0x0ff0000f, 0x01b0000b]):
            s.add(op, True, role=role, tag="fence_piece_%08x_r%d" % (op, role))
    # raw sync.is with cskyee on/off (exact opcode recognized unconditionally)
    s.add(0x01b0000b, True, role=0, cskyee=True, tag="sync_is_cs1")
    s.add(0x01b0000b, True, role=0, cskyee=False, tag="sync_is_cs0")

    # ---- T-Head custom opcode 0x0B: cskyee on/off x all forms ----
    def th_base(f3, rd, rs1, rs2=0):
        return ((rs2 & 0x1f) << 20) | ((rs1 & 0x1f) << 15) | \
               ((f3 & 7) << 12) | ((rd & 0x1f) << 7) | 0x0b

    # cache / sync subops (all CACHE_TABLE entries)
    cache_subops = [
        (0x02, 0), (0x01, 0), (0x03, 0), (0x22, 1), (0x21, 1), (0x23, 1),
        (0x26, 1), (0x25, 1), (0x27, 1), (0x24, 1), (0x2A, 1), (0x29, 1),
        (0x28, 1), (0x2B, 1), (0x10, 0), (0x11, 0), (0x30, 1), (0x38, 1),
        (0x16, 0), (0x15, 0), (0x17, 0), (0x18, 0), (0x19, 0), (0x1A, 0),
        (0x1B, 0),
    ]
    for sub, has_rs1 in cache_subops:
        for cs in (True, False):
            rs1 = 3 if has_rs1 else 0
            op = ((sub & 0x3f) << 20) | (rs1 << 15) | 0x0b
            s.add(op, True, cskyee=cs, tag="th_cache_%02x_cs%d_rs%0d" % (sub, int(cs), has_rs1))
    # has_rs1 variants with different rs1 / missing
    s.add((0x22 << 20) | (0 << 15) | 0x0b, True, cskyee=True, tag="th_cache_22_rs1_0")
    s.add((0x1B << 20) | (5 << 15) | 0x0b, True, cskyee=True, tag="th_cache_1b_rs1_nonzero_illegal")

    # custom ALU f3=1: all forms x cskyee on/off
    def add_th(op, tag):
        for cs in (True, False):
            s.add(op, True, cskyee=cs, tag=tag + "_cs%d" % int(cs))

    for shift in range(4):
        add_th((0 << 27) | (shift << 25) | (3 << 20) | (2 << 15) | (1 << 12) | (1 << 7) | 0x0b,
               "th_addsl_s%d" % shift)
    for i, imm6 in enumerate([0, 0x3f, 0x15]):
        add_th((0x04 << 26) | (imm6 << 20) | (2 << 15) | (1 << 12) | (1 << 7) | 0x0b,
               "th_srri_i%d" % i)
    for i, imm5 in enumerate([0, 0x1f, 0x0a]):
        add_th((0x0a << 25) | (imm5 << 20) | (2 << 15) | (1 << 12) | (1 << 7) | 0x0b,
               "th_srriw_i%d" % i)
    # srriw bit25=1 variant (illegal per B13)
    add_th((0x0b << 25) | (0 << 20) | (2 << 15) | (1 << 12) | (1 << 7) | 0x0b,
           "th_srriw_bit25_1_illegal")
    for f7, name in [(0x40, "tstnbz"), (0x41, "rev"), (0x42, "ff0"),
                     (0x43, "ff1"), (0x48, "revw")]:
        for i, (rd, rs1) in enumerate([(1, 2), (5, 6), (31, 30)]):
            add_th((f7 << 25) | (rs1 << 15) | (1 << 12) | (rd << 7) | 0x0b,
                   "th_%s_i%d" % (name, i))
    add_th((0x41 << 25) | (3 << 20) | (2 << 15) | (1 << 12) | (1 << 7) | 0x0b,
           "th_rev_rs2_nonzero_illegal")
    for i, imm6 in enumerate([0, 0x3f, 0x15]):
        add_th((0x22 << 26) | (imm6 << 20) | (2 << 15) | (1 << 12) | (1 << 7) | 0x0b,
               "th_tst_i%d" % i)
    for f7, name in [(0x20, "mveqz"), (0x21, "mvnez")]:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            add_th((f7 << 25) | (rs2 << 20) | (rs1 << 15) | (1 << 12) | (rd << 7) | 0x0b,
                   "th_%s_i%d" % (name, i))
    mul_ops = [(0x10, "mula"), (0x11, "muls"), (0x12, "mulaw"),
               (0x13, "mulsw"), (0x14, "mulah"), (0x15, "mulsh")]
    for f7, name in mul_ops:
        for i, (rd, rs1, rs2) in enumerate([(1, 2, 3), (5, 6, 7), (31, 30, 29)]):
            add_th((f7 << 25) | (rs2 << 20) | (rs1 << 15) | (1 << 12) | (rd << 7) | 0x0b,
                   "th_%s_i%d" % (name, i))

    # ext / extu f3=2/3
    for f3, name in [(2, "ext"), (3, "extu")]:
        for i, (m, l, rd, rs1) in enumerate([(10, 3, 1, 2), (3, 3, 5, 6), (63, 0, 31, 30), (7, 10, 4, 8)]):
            add_th((m << 26) | (l << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | 0x0b,
                   "th_%s_i%d" % (name, i))

    # indexed loads f3=4: all valid sel5 x shift x ur/size variants
    valid_ld_sel5 = [0x00, 0x04, 0x08, 0x0C, 0x10, 0x14, 0x18,
                     0x02, 0x06, 0x0A, 0x0E, 0x12, 0x16, 0x1A]
    for sel5 in valid_ld_sel5:
        for shift in (0, 2):
            for cs in (True, False):
                op = (sel5 << 27) | (shift << 25) | (3 << 20) | (2 << 15) | \
                     (4 << 12) | (1 << 7) | 0x0b
                s.add(op, True, cskyee=cs, tag="th_ldidx_%02x_sh%d_cs%d" % (sel5, shift, int(cs)))
    # indexed stores f3=5: all valid sel5
    valid_st_sel5 = [0x00, 0x02, 0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E]
    for sel5 in valid_st_sel5:
        for shift in (0, 1, 3):
            for cs in (True, False):
                op = (sel5 << 27) | (shift << 25) | (3 << 20) | (2 << 15) | \
                     (5 << 12) | (1 << 7) | 0x0b
                s.add(op, True, cskyee=cs, tag="th_stidx_%02x_sh%d_cs%d" % (sel5, shift, int(cs)))
    # indexed FP loads/stores f3=6/7 x fs matrix x cskyee on/off
    for f3, name in [(6, "fpidxld"), (7, "fpidxst")]:
        for sel5 in (0x08, 0x0C, 0x0A, 0x0E):
            for fs in (0, 1, 2, 3):
                for cs in (True, False):
                    op = (sel5 << 27) | (2 << 25) | (3 << 20) | (2 << 15) | \
                         (f3 << 12) | (1 << 7) | 0x0b
                    s.add(op, True, fs=fs, cskyee=cs,
                          tag="th_%s_%02x_fs%d_cs%d" % (name, sel5, fs, int(cs)))

    # ---- ALL compressed forms ----
    # each form: 3 base variants + 2 upper-16 garbage variants
    def add_c(cword, tag, fs=None, split=0):
        cword &= 0xffff
        s.add(cword, False, tag=tag, fs=DEF_FS if fs is None else fs, split=split)
        # upper-16 garbage variants (#2)
        s.add((0xABCD << 16) | cword, False, tag=tag + "_hg1",
              fs=DEF_FS if fs is None else fs, split=split)
        s.add((0xFFFF << 16) | cword, False, tag=tag + "_hg2",
              fs=DEF_FS if fs is None else fs, split=split)

    # q0
    for i, (rdp, rs1p, imm) in enumerate([(0, 1, 0x10), (3, 5, 0x3fc), (7, 7, 0x04)]):
        add_c(c_addi4spn(imm, rdp), "c_addi4spn_i%d" % i)
    c_add_c0 = [(0, 0x08), (3, 0x78), (7, 0xf8)]  # imm multiples of 8
    for f3, name in [(1, "c_fld"), (3, "c_ld"), (5, "c_fsd"), (7, "c_sd")]:
        for i, (rdp, rs1p, imm) in enumerate([(0, 1, 0x08), (3, 5, 0x78), (7, 7, 0xf8)]):
            add_c(c_ldstyle(f3, imm, rdp, rs1p), "%s_i%d" % (name, i))
    for f3, name in [(2, "c_lw"), (6, "c_sw")]:
        for i, (rdp, rs1p, imm) in enumerate([(0, 1, 0x04), (3, 5, 0x7c), (7, 7, 0x40)]):
            add_c(c_lwstyle(f3, imm, rdp, rs1p), "%s_i%d" % (name, i))
    add_c(4 << 13 | (1 << 7) | (2 << 2), "c_q0_f3_4_illegal")
    add_c(c_addi4spn(0, 1), "c_addi4spn_imm0_illegal")

    # q1 ci forms
    for i, (rd, imm6) in enumerate([(1, 0x1f), (5, -1), (31, -16)]):
        add_c(c_ci(0, imm6, rd), "c_addi_i%d" % i)
        add_c(c_ci(2, imm6, rd), "c_li_i%d" % i)
        if rd != 0:
            add_c(c_ci(1, imm6, rd), "c_addiw_i%d" % i)
    add_c(c_ci(0, 0, 0), "c_nop")
    add_c(c_ci(1, 1, 0), "c_addiw_rd0_illegal")
    # c.addi16sp / c.lui
    for i, imm10 in enumerate([0x10, 0x1f0, -0x10 & 0x3ff]):
        add_c(c_addi16sp(imm10), "c_addi16sp_i%d" % i)
    add_c(c_addi16sp(0), "c_addi16sp_imm0_illegal")
    for i, (rd, imm6) in enumerate([(1, 0x1f), (5, -1), (31, -32)]):
        add_c(c_ci(3, imm6, rd), "c_lui_i%d" % i)
    add_c(c_ci(3, 0, 5), "c_lui_imm0_illegal")
    # q1 f3=4 shifts/andi
    for op2, name in [(0, "c_srli"), (1, "c_srai"), (2, "c_andi")]:
        for i, (rdp, val) in enumerate([(0, 0x15), (3, -1 & 0x3f), (7, 0x20)]):
            lo5 = val & 0x1f
            b12 = (val >> 5) & 1
            add_c(c_shift_andi(op2, b12, rdp, lo5), "%s_i%d" % (name, i))
    # q1 reg group
    for b12, sub, name in [(0, 0, "c_sub"), (0, 1, "c_xor"), (0, 2, "c_or"),
                           (0, 3, "c_and"), (1, 0, "c_subw"), (1, 1, "c_addw")]:
        for i, (rdp, rs2p) in enumerate([(0, 1), (3, 5), (7, 7)]):
            add_c(c_reg_group(b12, sub, rdp, rs2p), "%s_i%d" % (name, i))
    add_c(c_reg_group(1, 2, 2, 3), "c_q1_reg_illegal_sub2")
    add_c(c_reg_group(1, 3, 2, 3), "c_q1_reg_illegal_sub3")
    # c.j / c.beqz / c.bnez
    for i, imm12 in enumerate([0x100, -0x800 & 0xfff, 0x7fe]):
        add_c(c_cj(imm12), "c_j_i%d" % i)
    for f3, name in [(6, "c_beqz"), (7, "c_bnez")]:
        for i, (rs1p, imm9) in enumerate([(0, 0x100), (3, -0x100 & 0x1ff), (7, 0xfe)]):
            add_c(c_cb(f3, imm9, rs1p), "%s_i%d" % (name, i))

    # q2
    for i, (rd, sh) in enumerate([(1, 0x15), (5, 31), (31, 0)]):
        add_c(c_slli(rd, sh), "c_slli_i%d" % i)
    for f3, name, immvals in [(1, "c_fldsp", [8, 0xf8, 0x40]),
                              (2, "c_lwsp", [4, 0x7c, 0x40]),
                              (3, "c_ldsp", [8, 0xf8, 0x40])]:
        for i, imm in enumerate(immvals):
            rd = [1, 5, 31][i]
            if f3 == 2:
                add_c(c_lwsp(rd, imm), "%s_i%d" % (name, i))
            else:
                add_c(c_ldsp(f3, rd, imm), "%s_i%d" % (name, i))
    add_c(c_lwsp(0, 4), "c_lwsp_rd0_illegal")
    add_c(c_ldsp(3, 0, 8), "c_ldsp_rd0_illegal")
    # q2 f3=4: c.jr/c.mv/c.jalr/c.add/c.ebreak
    for i, (rd, rs2, b12) in enumerate([(1, 0, 0), (5, 0, 0), (7, 0, 0)]):
        add_c(c_q2_f3_4(rd, rs2, 0), "c_jr_i%d" % i)
    for i, (rd, rs2) in enumerate([(1, 2), (5, 6), (31, 30)]):
        add_c(c_q2_f3_4(rd, rs2, 0), "c_mv_i%d" % i)
        add_c(c_q2_f3_4(rd, rs2, 1), "c_add_i%d" % i)
    for i, rd in enumerate([1, 5, 7]):
        add_c(c_q2_f3_4(rd, 0, 1), "c_jalr_i%d" % i)
    add_c(c_q2_f3_4(0, 0, 0), "c_jr_rd0_illegal")
    add_c(c_q2_f3_4(0, 0, 1), "c_ebreak")
    for f3, name, imms in [(5, "c_fsdsp", [8, 0xf8, 0x40]),
                           (6, "c_swsp", [4, 0x7c, 0x40]),
                           (7, "c_sdsp", [8, 0xf8, 0x40])]:
        for i, imm in enumerate(imms):
            rs2 = [1, 5, 31][i]
            if f3 == 6:
                add_c(c_swsp(rs2, imm), "%s_i%d" % (name, i))
            else:
                add_c(c_sdsp(f3, rs2, imm), "%s_i%d" % (name, i))

    # ---- decode_ctx matrix: FP / rounding / vector ----
    # OP-FP / FMA key encodings x fs 0..3
    fp_ops = [
        # f7 = (funct5 << 2) | fmt; SOP 0x53, FMA 0x43/0x47/0x4b/0x4f
        (enc_r((0 << 2) | 0, 2, 1, 0, 3, 0x53), "fp_fadd_s"),
        (enc_r((0 << 2) | 1, 2, 1, 7, 3, 0x53), "fp_fadd_d"),          # rm=7 dynamic
        (enc_r((11 << 2) | 0, 0, 1, 1, 3, 0x53), "fp_fsqrt_s"),        # rs2=0
        (enc_r((4 << 2) | 0, 1, 1, 0, 3, 0x53), "fp_fsgnj_s"),
        (enc_r((5 << 2) | 0, 1, 1, 0, 3, 0x53), "fp_fmin_s"),
        (enc_r((20 << 2) | 0, 1, 1, 2, 3, 0x53), "fp_feq_s"),
        (enc_r((28 << 2) | 0, 0, 1, 0, 3, 0x53), "fp_fmv_x_w"),
        (enc_r((28 << 2) | 0, 0, 1, 1, 3, 0x53), "fp_fclass_s"),
        (enc_r((24 << 2) | 0, 0, 1, 0, 3, 0x53), "fp_fcvt_w_s"),
        (enc_r((0 << 2) | 0, 2, 1, 0, 3, 0x43), "fp_fmadd_s"),
        (enc_r((0 << 2) | 1, 2, 1, 0, 3, 0x47), "fp_fmsub_d"),
    ]
    for op, tag in fp_ops:
        for fs in (0, 1, 2, 3):
            s.add(op, True, fs=fs, frm=0, tag="%s_fs%d" % (tag, fs))
    # rounding rm/frm combos (fadd.s with various rm/frm)
    for rm in range(8):
        for frm in (0, 4, 5, 7):
            op = enc_r(0, 2, 1, rm, 3, 0x53)
            s.add(op, True, fs=3, frm=frm, tag="fp_rm%d_frm%d" % (rm, frm))
    # FP loads/stores and compressed FP x fs
    for op, tag in [(enc_i(0x10, 2, 2, 1, 0x07), "fp_flw"),
                    (enc_i(0x10, 2, 3, 1, 0x07), "fp_fld"),
                    (enc_s(0x10, 3, 2, 2, 0x27), "fp_fsw"),
                    (enc_s(0x10, 3, 2, 3, 0x27), "fp_fsd")]:
        for fs in (0, 1, 2, 3):
            s.add(op, True, fs=fs, tag="%s_fs%d" % (tag, fs))
    # compressed FP forms already add_c with DEF_FS=3; add explicit fs=0 variants
    for cw, tag in [(c_ldstyle(1, 8, 0, 1), "c_fld_fs0"),
                    (c_ldstyle(5, 8, 0, 1), "c_fsd_fs0"),
                    (c_ldsp(1, 1, 8), "c_fldsp_fs0"),
                    (c_sdsp(5, 1, 8), "c_fsdsp_fs0")]:
        s.add(cw, False, fs=0, tag=tag)

    # vector OP-V / vector loads stores x vill on/off
    vec_ops = [
        (0x00000057, "vec_opv_nonc"),                  # funct3=0 non-config
        (enc_r(0, 2, 1, 7, 3, 0x57), "vec_vsetvli"),   # bit31=0 config
        (((0x3 << 30) | (4 << 20) | (2 << 15) | (7 << 12) | (1 << 7) | 0x57), "vec_vsetivli"),
        (((0x40 << 25) | (2 << 20) | (1 << 15) | (7 << 12) | (1 << 7) | 0x57), "vec_vsetvl"),
        (enc_i(0x10, 2, 0, 1, 0x07), "vec_vld"),
        (enc_i(0x10, 2, 5, 1, 0x07), "vec_vld_f3_5"),
        (enc_s(0x10, 3, 2, 0, 0x27), "vec_vst"),
        (enc_s(0x10, 3, 2, 7, 0x27), "vec_vst_f3_7"),
    ]
    for op, tag in vec_ops:
        for vill in (False, True):
            s.add(op, True, vill=vill, tag="%s_vill%d" % (tag, int(vill)))
    # compressed vector? none in RVC; OP-V only.
    # cskyee on/off already covered for every T-Head form above.

    # ---- explicit illegal/hint coverage ----
    s.add(enc_r(0x7f, 1, 2, 0, 3), True, tag="op_bad_f7")
    s.add(enc_r(1, 1, 2, 3, 3), True, tag="op_bad_f7_1_f3_3")
    s.add(enc_i(1, 2, 3, 1, 0x13), True, tag="opimm_f3_3_illegal")
    s.add(enc_i(0, 2, 1, 1, 0x13) | (1 << 26), True, tag="slli_bad_bits")
    s.add(enc_r(0, 2, 1, 0, 1, 0x3b) | (0x21 << 25), True, tag="op32_bad_f7")
    s.add(enc_s(0, 3, 2, 4, 0x23), True, tag="store_f3_4_illegal")
    s.add(enc_i(0, 2, 7, 1, 0x03), True, tag="load_f3_7_illegal")
    s.add(enc_b(0, 3, 2, 2), True, tag="br_f3_2_illegal")
    s.add(enc_b(0, 3, 2, 3), True, tag="br_f3_3_illegal")
    s.add(enc_i(0, 2, 3, 1, 0x67), True, tag="jalr_f3_nonzero_illegal")
    s.add(enc_i(0, 2, 2, 1, 0x0f), True, tag="misc_mem_f3_2_illegal")
    s.add(enc_r(0, 3, 2, 1, 1, 0x0b), True, cskyee=True, tag="th_bad_f7")


# ---------------------------------------------------------------------------
# L2 bit-scramble: immediate families
# ---------------------------------------------------------------------------
def gen_l2(s):
    # helper: produce boundary values for an n-bit immediate
    def vals(n, base):
        mx = (1 << n) - 1
        sign = 1 << (n - 1)
        cand = [base, 0, 1, mx, sign, sign | 1, mx ^ 1, 1 << (n - 2),
                base ^ sign, base ^ 1, base ^ (1 << (n - 2)),
                base ^ (1 << (n // 2)), (1 << (n // 2)) - 1]
        out = []
        seen = set()
        for v in cand:
            v &= mx
            if v not in seen:
                seen.add(v)
                out.append(v)
        return out

    # I-type 12-bit immediate families
    for name, builder in [
        ("i_addi", lambda imm: enc_i(imm, 6, 0, 5, 0x13)),
        ("i_lw", lambda imm: enc_i(imm, 6, 2, 5, 0x03)),
        ("i_jalr", lambda imm: enc_i(imm, 6, 0, 5, 0x67)),
        ("i_xori", lambda imm: enc_i(imm, 6, 4, 5, 0x13)),
    ]:
        for v in vals(12, 0x155):
            s.add(builder(v), True, layer=2, tag=name)

    # I-shift 6-bit (shamt)
    for name, f3, hi in [("i_slli", 1, 0), ("i_srli", 5, 0), ("i_srai", 5, 0x20)]:
        for v in vals(6, 0x15):
            s.add(enc_i((hi << 5) | v, 6, f3, 5, 0x13), True, layer=2, tag=name)

    # S-type 12-bit
    for v in vals(12, 0x155):
        s.add(enc_s(v, 6, 5, 2), True, layer=2, tag="s_sw")

    # B-type 13-bit (bit0 fixed 0)
    for v in vals(13, 0x2aa):
        s.add(enc_b(v & ~1, 6, 5, 0), True, layer=2, tag="b_beq")

    # U-type 20-bit (low 12 zero)
    for v in vals(20, 0x5555):
        s.add(enc_u(v, 5, 0x37), True, layer=2, tag="u_lui")
        s.add(enc_u(v, 5, 0x17), True, layer=2, tag="u_auipc")

    # J-type 21-bit (bit0 fixed 0)
    for v in vals(21, 0x2aaaa):
        s.add(enc_j(v & ~1, 5), True, layer=2, tag="j_jal")

    # Compressed families: flip encoding bits (sign + boundary)
    def scramble_c(name, base, bit_positions):
        seen = set()
        variants = [base] + [base ^ (1 << b) for b in bit_positions]
        for idx, v in enumerate(variants):
            v &= 0xffff
            if v in seen:
                continue
            seen.add(v)
            s.add(v, False, layer=2, tag=name)

    # c.addi4spn: imm bits at 12,11,10,9,8,7,6,5 (bit10 ~ imm sign-ish top)
    scramble_c("c_addi4spn", c_addi4spn(0x3f0, 3), [10, 9, 8, 7, 6, 5])
    # c.addi16sp: imm bits op12(op),op6,op5,op4,op3,op2
    scramble_c("c_addi16sp", c_addi16sp(0x1f0), [12, 6, 5, 4, 3, 2])
    # c.lui / c.addi / c.addiw / c.li / c.andi: imm6 bits op12,op6:2
    scramble_c("c_lui", c_ci(3, 0x1f, 5), [12, 6, 5, 4, 3, 2])
    scramble_c("c_addi", c_ci(0, 0x1f, 5), [12, 6, 2])
    scramble_c("c_li", c_ci(2, 0x1f, 5), [12, 6, 2])
    scramble_c("c_andi", c_shift_andi(2, 1, 3, 0x15), [12, 6, 2])
    scramble_c("c_srli", c_shift_andi(0, 1, 3, 0x15), [12, 6, 2])
    scramble_c("c_srai", c_shift_andi(1, 1, 3, 0x15), [12, 6, 2])
    scramble_c("c_slli", c_slli(5, 0x15), [12, 6, 2])
    # loads/stores compressed
    scramble_c("c_lw", c_lwstyle(2, 0x7c, 3, 5), [12, 11, 10, 6, 5])
    scramble_c("c_sw", c_lwstyle(6, 0x7c, 3, 5), [12, 11, 10, 6, 5])
    scramble_c("c_ld", c_ldstyle(3, 0xf8, 3, 5), [12, 11, 10, 6, 5])
    scramble_c("c_sd", c_ldstyle(7, 0xf8, 3, 5), [12, 11, 10, 6, 5])
    scramble_c("c_lwsp", c_lwsp(5, 0x7c), [12, 6, 5, 4, 3, 2])
    scramble_c("c_ldsp", c_ldsp(3, 5, 0xf8), [12, 6, 5, 4, 3, 2])
    scramble_c("c_swsp", c_swsp(5, 0x7c), [12, 11, 10, 9, 8, 7])
    scramble_c("c_sdsp", c_sdsp(7, 5, 0xf8), [12, 11, 10, 9, 8, 7])
    # c.j / branches
    scramble_c("c_j", c_cj(0x7fe), [12, 11, 10, 9, 8, 6, 5, 3, 2])
    scramble_c("c_beqz", c_cb(6, 0xfe, 3), [12, 11, 10, 6, 5, 4, 3, 2])
    scramble_c("c_bnez", c_cb(7, 0xfe, 3), [12, 11, 10, 6, 5, 4, 3, 2])


# ---------------------------------------------------------------------------
# L3 constrained random
# ---------------------------------------------------------------------------
def gen_l3(s, seed, full):
    rng = random.Random(seed)
    if full:
        n32, n16, namo, ncs0 = 100000, 50000, 10000, 20000
    else:
        n32, n16, namo, ncs0 = 10000, 7000, 2000, 1000

    for i in range(n32):
        s.add(rng.getrandbits(32), True, role=0, layer=3, tag="rnd32")
    for i in range(n16):
        # length=0: low 16 bits are the compressed word, upper 16 random garbage
        s.add(rng.getrandbits(32), False, role=0, layer=3, tag="rnd16")
    for i in range(namo):
        # AMO opcode space: low 7 bits = 0101111, remaining bits random
        op = (rng.getrandbits(25) << 7) | 0x2f
        role = rng.randrange(0, 9)
        s.add(op, True, role=role, layer=3, tag="rnd_amo")
    for i in range(ncs0):
        s.add(rng.getrandbits(32), True, role=0, layer=3, tag="rnd32_cs0",
              cskyee=False)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
HEADER = """\
# Lane A differential verification vectors -- generated by core/tb/stimulus_gen.py
# Format: one vector per line, whitespace-separated, 11 fields:
#   opcode length4 role inst_type split fs frm vill cskyee layer tag
#   opcode    : 8 hex digits (32-bit word; for compressed low16 is the RVC word,
#               upper16 may be random garbage and must be ignored)
#   length4   : 1 = 4-byte (32-bit) slot, 0 = 2-byte compressed slot
#   role      : slot_role 0=NORMAL,1=PSEUDO_AUIPC,2=LINK_JMP,3=AMO_LR,4=AMO_SC,
#               5=AMO_LOAD,6=AMO_ALU,7=AMO_STORE,8=FENCE_PIECE
#   inst_type : 3 hex digits (10-bit legacy IR_INST_TYPE one-hot, unused by adapter)
#   split     : slot_split 0/1
#   fs,frm    : 2-bit/3-bit cp0 fs/frm; vill,cskyee: 0/1
#   layer     : 1=L1 directed, 2=L2 bit-scramble, 3=L3 constrained random
#   tag       : opcode/form family tag for mismatch grouping
# inst_type mapping (non-AMO/non-pseudo; natural legacy one-hot class):
#   ALU ops/shift/bitfield -> ALU(0x001), branches/jumps -> BJU(0x002),
#   mult -> MULT(0x004), div -> DIV(0x008), loads/stores -> LSU(0x010),
#   compressed stores/AMO store/SC pieces -> LSU_P5(0x030),
#   fp / fp-indexed -> PIPE67(0x040), vector -> PIPE6(0x080),
#   system/csr/fence/illegal -> SPECIAL(0x200);
#   role overrides: role6->ALU, role1->SPECIAL, role2->BJU, role3/5->LSU,
#   role4/7->LSU_P5, role8->LSU.
# default decode ctx for directed+random: fs=3,frm=0,vill=false,cskyee=true;
#   explicit variants override per-vector (ctx matrices, cskyee on/off, etc).
"""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--out", default="vectors.hex")
    ap.add_argument("--seed", type=lambda x: int(x, 0), default=DEFAULT_SEED)
    args = ap.parse_args(argv)

    s = Stim()
    gen_l1(s)
    gen_l2(s)
    gen_l3(s, args.seed, args.full)

    with open(args.out, "w") as f:
        f.write(HEADER)
        for r in s.rows:
            it = classify_inst_type(r["op"], bool(r["length4"]), r["role"])
            f.write("%08x %d %d %03x %d %d %d %d %d %d %s\n" % (
                r["op"], r["length4"], r["role"], it, r["split"],
                r["fs"], r["frm"], r["vill"], r["cskyee"],
                r["layer"], r["tag"]))
    print("wrote %d vectors -> %s (%s)" % (
        len(s.rows), args.out, "full" if args.full else "quick"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
