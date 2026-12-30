#!/usr/bin/env python3
"""Generate the Pass 2b pipe0/pipe1 canonical->legacy mappers.

Single source shared with the proof harness:
  * field offsets/enums/constants come from uisa_spec.py (same source as
    core/generated/uisa_defs.v, per INTEGRATION3-CONTRACT.md §2/§3);
  * control/sel/func/imm/src1_imm reconstruction tables live here and are
    emitted as Verilog-2001 combinational modules:
        core/rtl/ct_idu_uop_p0map.v
        core/rtl/ct_idu_uop_p1map.v
  * the Python constants exported from this file are also consumed by
    core/tb/*_gen.py and core/generator/p2bmap_audit.py.

Run:  python3 core/generator/p2bmap_gen.py [--check]
--check regenerates to memory and diffs against the checked-in RTL (exit 1
on drift).
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import uisa_spec as S  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
P0MAP = os.path.join(ROOT, "core", "rtl", "ct_idu_uop_p0map.v")
P1MAP = os.path.join(ROOT, "core", "rtl", "ct_idu_uop_p1map.v")

# ---------------------------------------------------------------------------
# Frozen legacy decoder constants (ct_idu_rf_pipe0_decd.v:134-179,
# ct_idu_rf_pipe1_decd.v:163-198)
# ---------------------------------------------------------------------------
EU_ALU_P0 = 0b0001
EU_DIV_P0 = 0b0010
EU_SPECIAL_P0 = 0b0100
EU_CP0_P0 = 0b1000
EU_ALU_P1 = 0b01
EU_MULT_P1 = 0b10

SEL_ADD = 0x000001
SEL_ADDW = 0x000002
SEL_SUB = 0x000004
SEL_SUBW = 0x000008
SEL_SLT = 0x000010
SEL_SL = 0x000020
SEL_SR = 0x000040
SEL_SLW = 0x000080
SEL_SRW = 0x000100
SEL_EXT = 0x000200
SEL_AND = 0x000400
SEL_OR = 0x000800
SEL_XOR = 0x001000
SEL_LUI = 0x002000
SEL_CLI = 0x004000
SEL_MV = 0x008000
SEL_TSTNBZ = 0x010000
SEL_TST = 0x020000
SEL_FF1 = 0x040000
SEL_REV = 0x080000
SEL_REVW = 0x100000
SEL_MAX = 0x000001  # long-ALU alias of ADD
SEL_MAXW = 0x000002  # long-ALU alias of ADDW
SEL_MIN = 0x000004  # long-ALU alias of SUB
SEL_MINW = 0x000008  # long-ALU alias of SUBW
SEL_ADDSL = 0x000020  # long-ALU alias of SL

FUNC_SPECIAL_NOP = 0b00000
FUNC_SPECIAL_ECALL = 0b00010
FUNC_SPECIAL_EBREAK = 0b00011
FUNC_SPECIAL_AUIPC = 0b00100
FUNC_SPECIAL_PSEUDO_AUIPC = 0b00101
FUNC_SPECIAL_VSETVLI = 0b00110
FUNC_SPECIAL_VSETVL = 0b00111

# mult_func constants per canonical multiply form (derived from
# ct_idu_rf_pipe1_decd.v:139-155; see INTEGRATION3-B2-NOTES.md table).
MULT_FUNC = {
    "mul":    0x00,
    "mulh":   0x01,
    "mulhsu": 0x09,
    "mulhu":  0x0D,
    "mulw":   0x0E,
    "mula":   0x60,
    "muls":   0xE0,
    "mulaw":  0x2E,
    "mulsw":  0xAE,
    "mulah":  0x3E,
    "mulsh":  0xBE,
}

# Extended T-Head mul variant selector (golden_rv64.py:76-82)
EXTF_TH_MULA = 1
EXTF_TH_MULS = 2
EXTF_TH_MULAW = 3
EXTF_TH_MULSW = 4
EXTF_TH_MULAH = 5
EXTF_TH_MULSH = 6


def sel_row_comment(extra):
    return extra


class Rule:
    def __init__(self, cond, eu, func, sel, src1, imm="6'd0", tviol="1'b0",
                 comment=""):
        self.cond = cond
        self.eu = eu
        self.func = func
        self.sel = sel
        self.src1 = src1
        self.imm = imm
        self.tviol = tviol
        self.comment = comment


# ---------------------------------------------------------------------------
# Shared ALU / SHIFT / BITFIELD / FP-fmv / VMV rules (pipe0 and pipe1 tables
# are identical for these rows: pipe0_decd.v:222-315/331-725 vs
# pipe1_decd.v:222-315/330-666).
# ---------------------------------------------------------------------------
def shared_rules(pipe):
    R = []
    oc_alu = "`UISA_OC_INT_ALU"
    oc_shift = "`UISA_OC_INT_SHIFT"
    oc_bit = "`UISA_OC_BITFIELD"
    fn = lambda name: "`UISA_FN_" + name
    word = "(rmode == `UISA_RM_W32)"
    sext12 = "{{52{immf[11]}}, immf[11:0]}"
    sel0 = "{44'b0, immf[31:12]}"
    addsl_imm = "{4'b0, immf[1:0]}"
    ext_imm = "immf[11:6]"
    ext_src1 = "ext_src1"

    # ---- INT_ALU ----
    R.append(Rule("oc == %s && fn == %s && pcsrc == 1'b0" % (oc_alu, fn("ADD")),
                  "EU_ALU", "word ? 5'b00001 : 5'b00000",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_ADDW, SEL_ADD),
                  sext12, comment="addi/add/addw/addiw/c.addi/c.addiw/c.addi4spn/c.addi16sp; pipe0_decd.v:227-236,347-351,392-396,401-405,412-416"))
    # AUIPC vs pseudo-AUIPC discriminator (contract §2) — pipe0 only
    if pipe == 0:
        R.append(Rule("oc == %s && fn == %s && pcsrc == 1'b1 && immf[11:0] == 12'h000" % (oc_alu, fn("ADD")),
                      "EU_SPECIAL",
                      "5'b{:05b}".format(FUNC_SPECIAL_AUIPC),
                      "21'h0",
                      sel0, tviol="1'b0",
                      comment="AUIPC (sel0 {44'b0,op[31:12]}); pipe0_decd.v:337-340,108"))
        R.append(Rule("oc == %s && fn == %s && pcsrc == 1'b1 && (immf[11:0] == 12'h002 || immf[11:0] == 12'h004)" % (oc_alu, fn("ADD")),
                      "EU_SPECIAL",
                      "5'b{:05b}".format(FUNC_SPECIAL_PSEUDO_AUIPC),
                      "21'h0",
                      sext12, tviol="1'b0",
                      comment="pseudo-AUIPC opcode 7'b0011111, sel1 sign-extend op[31:20]=4/2; pipe0_decd.v:342-345,109"))
        R.append(Rule("oc == %s && fn == %s && pcsrc == 1'b1" % (oc_alu, fn("ADD")),
                      "EU_ZERO_SAFE", "5'b0", "21'h0", "64'b0",
                      tviol="1'b1", comment="non-discriminator pc_src ADD: unreachable -> type_viol"))
    else:
        # pipe1 has no AUIPC/pseudo-AUIPC rows: all pc_src=1 ADD payloads
        # fall through to default type_viol + safe zeros.
        R.append(Rule("oc == %s && fn == %s && pcsrc == 1'b1" % (oc_alu, fn("ADD")),
                      "EU_ZERO_SAFE", "5'b0", "21'h0", "64'b0",
                      tviol="1'b1", comment="pc_src ADD unreachable on pipe1 -> type_viol safe zero"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("SUB")),
                  "EU_ALU", "word ? 5'b00011 : 5'b00010",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_SUBW, SEL_SUB),
                  sext12, comment="sub/subw/c.sub/c.subw; pipe0_decd.v:264-268,284-288,442-446,417-421"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("SLT")),
                  "EU_ALU", "5'b00110", "21'h%06x" % SEL_SLT,
                  sext12, comment="slti/slt; pipe0_decd.v:352-356,452-456"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("SLTU")),
                  "EU_ALU", "5'b01110", "21'h%06x" % SEL_SLT,
                  sext12, comment="sltiu/sltu; pipe0_decd.v:357-361,477-481"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("AND")),
                  "EU_ALU", "5'b00001", "21'h%06x" % SEL_AND,
                  sext12, comment="andi/and/c.andi/c.and; pipe0_decd.v:259-263,279-283,372-376,522-526"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("OR")),
                  "EU_ALU", "5'b00010", "21'h%06x" % SEL_OR,
                  sext12, comment="ori/or/c.or; pipe0_decd.v:274-278,367-371,517-521"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("XOR")),
                  "EU_ALU", "5'b00100", "21'h%06x" % SEL_XOR,
                  sext12, comment="xori/xor/c.xor; pipe0_decd.v:269-273,362-366,502-506"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("MOV")),
                  "EU_ALU", "5'b00000", "21'h%06x" % SEL_MV, "64'b0",
                  comment="c.mv canonical MOV -> legacy MISC_MV func 00000; pipe0_decd.v:299-303"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("LUI")),
                  "EU_ALU", "5'b01000", "21'h%06x" % SEL_LUI, sel0,
                  comment="lui/c.lui; sel0 {44'b0,imm[31:12]}, live [19:0]; pipe0_decd.v:242-248,332-336,108"))
    # pseudo min/max (AMO-split synthetic ALU ops; legacy long-ALU exact sel aliases)
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("MAX")),
                  "EU_ALU", "{1'b1,1'b0,1'b0,1'b0,word}",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_MAXW, SEL_MAX), "64'b0",
                  comment="pseudo_max/maxw; pipe0_decd.v:462-476"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("MAXU")),
                  "EU_ALU", "{1'b1,1'b1,1'b0,1'b0,word}",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_MAXW, SEL_MAX), "64'b0",
                  comment="pseudo_maxu/maxuw; pipe0_decd.v:487-501"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("MIN")),
                  "EU_ALU", "{1'b1,1'b0,1'b1,1'b0,word}",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_MINW, SEL_MIN), "64'b0",
                  comment="pseudo_min/minw; pipe0_decd.v:457-471"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("MINU")),
                  "EU_ALU", "{1'b1,1'b1,1'b1,1'b0,word}",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_MINW, SEL_MIN), "64'b0",
                  comment="pseudo_minu/minuw; pipe0_decd.v:482-496"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("ADDSL")),
                  "EU_ALU", "5'b00111", "21'h%06x" % SEL_ADDSL, "64'b0",
                  imm=addsl_imm,
                  comment="addsl: imm[1:0]=op[26:25]=canonical imm[1:0]; pipe0_decd.v:125-126,637-641"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("TST")),
                  "EU_ALU", "5'b00101", "21'h%06x" % SEL_TST,
                  sext12, comment="tst: live src1_imm [5:0]=bitidx; pipe0_decd.v:672-676"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("TSTNBZ")),
                  "EU_ALU", "5'b00100", "21'h%06x" % SEL_TSTNBZ, "64'b0",
                  comment="tstnbz; pipe0_decd.v:652-656"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("FF1")),
                  "EU_ALU", "5'b00110", "21'h%06x" % SEL_FF1, "64'b0",
                  comment="ff1; pipe0_decd.v:667-671"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("FF0")),
                  "EU_ALU", "5'b00111", "21'h%06x" % SEL_FF1, "64'b0",
                  comment="ff0; pipe0_decd.v:662-666"))
    R.append(Rule("oc == %s && fn == %s && %s" % (oc_alu, fn("REV"), word),
                  "EU_ALU", "5'b01001", "21'h%06x" % SEL_REVW, "64'b0",
                  comment="revw (B32/W32); pipe0_decd.v:677-681"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("REV")),
                  "EU_ALU", "5'b01000", "21'h%06x" % SEL_REV, "64'b0",
                  comment="rev; pipe0_decd.v:657-661"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("MVEQZ")),
                  "EU_ALU", "5'b00010", "21'h%06x" % SEL_MV, "64'b0",
                  comment="mveqz; pipe0_decd.v:682-686"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("MVNEZ")),
                  "EU_ALU", "5'b00011", "21'h%06x" % SEL_MV, "64'b0",
                  comment="mvnez; pipe0_decd.v:687-691"))
    R.append(Rule("oc == %s && fn == %s" % (oc_alu, fn("LI")),
                  "EU_ALU", "5'b10000", "21'h%06x" % SEL_CLI,
                  sext12, comment="c.li canonical LI -> LOGIC_CLI, live [5:0]; pipe0_decd.v:237-241,703-705"))

    # ---- INT_SHIFT ----
    R.append(Rule("oc == %s && fn == %s" % (oc_shift, fn("LSL")),
                  "EU_ALU", "word ? 5'b00100 : 5'b00000",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_SLW, SEL_SL),
                  sext12, comment="sll/slli/sllw/slliw/c.slli; pipe0_decd.v:294-298,377-381,397-401,422-426,447-451"))
    R.append(Rule("oc == %s && fn == %s" % (oc_shift, fn("LSR")),
                  "EU_ALU", "word ? 5'b00101 : 5'b00001",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_SRW, SEL_SR),
                  sext12, comment="srl/srli/srlw/srliw/c.srli; pipe0_decd.v:249-253,382-386,402-406,427-431,507-511"))
    R.append(Rule("oc == %s && fn == %s" % (oc_shift, fn("ASR")),
                  "EU_ALU", "word ? 5'b00111 : 5'b00011",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_SRW, SEL_SR),
                  sext12, comment="sra/srai/sraw/sraiw/c.srai; pipe0_decd.v:254-258,387-391,407-411,432-436,512-516"))
    R.append(Rule("oc == %s && fn == %s" % (oc_shift, fn("ROTR")),
                  "EU_ALU", "word ? 5'b10101 : 5'b10001",
                  "word ? 21'h%06x : 21'h%06x" % (SEL_SRW, SEL_SR),
                  sext12, comment="srri/srriw rotate-right-imm; pipe0_decd.v:642-651"))

    # ---- BITFIELD ----
    R.append(Rule("oc == %s && fn == %s" % (oc_bit, fn("EXT")),
                  "EU_ALU", "5'b01110", "21'h%06x" % SEL_EXT, ext_src1,
                  imm=ext_imm,
                  comment="ext: imm[5:0]=imm[11:6](width-1), src1_imm[11:0]={m,l}, m=(width-1+l)&0x3f; pipe0_decd.v:123-126,692-696,109"))
    R.append(Rule("oc == %s && fn == %s" % (oc_bit, fn("EXTU")),
                  "EU_ALU", "5'b01010", "21'h%06x" % SEL_EXT, ext_src1,
                  imm=ext_imm,
                  comment="extu; pipe0_decd.v:697-701"))

    # ---- FP: only width-distinct fmv.h/w/d.x are pipe0/1 reachable ----
    # Pass 2d consumer coordination (INTEGRATION5 §2.6): operand_size now
    # carries the format for ALL live FP rows, so the fmv branch must be
    # gated on fn==FMV_F_X to avoid misclassifying non-fmv FP rows.
    oc_fp = "`UISA_OC_FP"
    R.append(Rule("oc == %s && fn == %s && opsz == `UISA_OS_B16" % (oc_fp, fn("FMV_F_X")),
                  "EU_ALU", "5'b10000", "21'h0", "64'b0",
                  comment="fmv.h.x; pipe0_decd.v:622-626"))
    R.append(Rule("oc == %s && fn == %s && opsz == `UISA_OS_B32" % (oc_fp, fn("FMV_F_X")),
                  "EU_ALU", "5'b00001", "21'h0", "64'b0",
                  comment="fmv.w.x; pipe0_decd.v:627-631"))
    R.append(Rule("oc == %s && fn == %s && opsz == `UISA_OS_B64" % (oc_fp, fn("FMV_F_X")),
                  "EU_ALU", "5'b00010", "21'h0", "64'b0",
                  comment="fmv.d.x; pipe0_decd.v:632-636"))

    # ---- VECTOR: only VMV_V_X / VMV_S_X reach both pipes ----
    oc_vec = "`UISA_OC_VECTOR"
    R.append(Rule("oc == %s && fn == %s" % (oc_vec, fn("VMV_V_X")),
                  "EU_ALU", "5'b01000", "21'h%06x" % SEL_MV, "64'b0",
                  comment="vmv.vx; pipe0_decd.v:702-706"))
    R.append(Rule("oc == %s && fn == %s" % (oc_vec, fn("VMV_S_X")),
                  "EU_ALU", "5'b00100", "21'h%06x" % SEL_MV, "64'b0",
                  comment="vmv.s.x; pipe0_decd.v:707-711"))
    return R


def p0_rules():
    R = shared_rules(0)
    oc = lambda o: "`UISA_OC_" + o
    fn = lambda n: "`UISA_FN_" + n
    word = "(rmode == `UISA_RM_W32)"
    sext12 = "{{52{immf[11]}}, immf[11:0]}"
    # INT_MUL is pipe1-only -> falls through to default type_viol/zeros
    # INT_DIV (pipe0_decd.v:527-565)
    for name, func_expr in [
        ("DIV", "{1'b0,1'b0,1'b1,word,1'b1}"),
        ("DIVU", "{1'b0,1'b0,1'b1,word,1'b0}"),
        ("REM", "{1'b0,1'b1,1'b0,word,1'b1}"),
        ("REMU", "{1'b0,1'b1,1'b0,word,1'b0}"),
    ]:
        R.append(Rule("oc == %s && fn == %s" % (oc("INT_DIV"), fn(name)),
                      "EU_DIV", func_expr, "21'h0", "64'b0",
                      comment="%s; pipe0_decd.v:527-565" % name.lower()))
    # SYSTEM / CP0 / SPECIAL rows (pipe0 only)
    R.append(Rule("oc == %s && fn == %s" % (oc("SYSTEM"), fn("ECALL")),
                  "EU_SPECIAL", "5'b{:05b}".format(FUNC_SPECIAL_ECALL), "21'h0", "64'b0",
                  comment="ecall; pipe0_decd.v:567-571 (op[20]=0)"))
    R.append(Rule("oc == %s && fn == %s" % (oc("SYSTEM"), fn("EBREAK")),
                  "EU_SPECIAL", "5'b{:05b}".format(FUNC_SPECIAL_EBREAK), "21'h0", "64'd1",
                  comment="ebreak; pipe0_decd.v:567-571 (op[20]=1), src1_imm sign-ext op[31:20]=1"))
    R.append(Rule("oc == %s && fn == %s" % (oc("SYSTEM"), fn("SRET")),
                  "EU_CP0", "5'b01000", "21'h0", "64'h102",
                  comment="sret; pipe0_decd.v:573-579 (op[20]=0)"))
    R.append(Rule("oc == %s && fn == %s" % (oc("SYSTEM"), fn("WFI")),
                  "EU_CP0", "5'b01001", "21'h0", "64'h105",
                  comment="wfi; pipe0_decd.v:573-579 (op[20]=1)"))
    R.append(Rule("oc == %s && fn == %s" % (oc("SYSTEM"), fn("MRET")),
                  "EU_CP0", "5'b01010", "21'h0", "64'h302",
                  comment="mret; pipe0_decd.v:580-585"))
    # CSR: attributes[9] selects immediate variants (golden ATTR_CSR_IMM)
    csr_map = [("CSR_RW", "5'b10000", "5'b10011"),
               ("CSR_RS", "5'b10001", "5'b10100"),
               ("CSR_RC", "5'b10010", "5'b10101")]
    for name, freg, fimm in csr_map:
        R.append(Rule("oc == %s && fn == %s && attrs[9] == 1'b0" % (oc("SYSTEM"), fn(name)),
                      "EU_CP0", freg, "21'h0", sext12,
                      comment="%s reg form; pipe0_decd.v:586-603" % name))
        R.append(Rule("oc == %s && fn == %s && attrs[9] == 1'b1" % (oc("SYSTEM"), fn(name)),
                      "EU_CP0", fimm, "21'h0", sext12,
                      comment="%s imm form; pipe0_decd.v:604-621" % name))
    # Vector config special rows (pipe0 only; legacy pipe0_decd.v:712-721)
    R.append(Rule("oc == %s && fn == %s" % (oc("VECTOR"), fn("VSETVLI")),
                  "EU_SPECIAL", "5'b{:05b}".format(FUNC_SPECIAL_VSETVLI), "21'h0", "64'b0",
                  comment="vsetvli; pipe0_decd.v:712-716"))
    R.append(Rule("oc == %s && fn == %s" % (oc("VECTOR"), fn("VSETVL")),
                  "EU_SPECIAL", "5'b{:05b}".format(FUNC_SPECIAL_VSETVL), "21'h0", "64'b0",
                  comment="vsetvl; pipe0_decd.v:717-721"))
    R.append(Rule("oc == %s && fn == %s" % (oc("VECTOR"), fn("VSETIVLI")),
                  "EU_SPECIAL", "5'b00000", "21'h0", "64'b0",
                  comment="vsetivli: legacy pipe0 has no row -> default SPECIAL/NOP; pipe0_decd.v:722-726"))
    # ILLEGAL payload: pipe0 exception class (expt_vld override normally forces
    # SPECIAL/NOP). Base mapping matches legacy 32-bit default; compressed
    # illegal divergence is accepted (expt_vld=1 in real dispatch).
    R.append(Rule("oc == %s" % (oc("ILLEGAL")),
                  "EU_SPECIAL", "5'b00000", "21'h0", "64'b0",
                  comment="canonical ILLEGAL -> legacy 32-bit default SPECIAL/NOP; pipe0_decd.v:722-726"))
    return R


def p1_rules():
    R = shared_rules(1)
    oc = lambda o: "`UISA_OC_" + o
    fn = lambda n: "`UISA_FN_" + n
    word = "(rmode == `UISA_RM_W32)"
    # INT_MUL -> pipe1 MULT; mult_func reconstructed from canonical form.
    R.append(Rule("oc == %s && fn == %s && extf == 16'd0 && %s == 1'b0" % (oc("INT_MUL"), fn("MUL"), word),
                  "EU_MULT", "5'b00000", "21'h0", "64'b0",
                  comment="mul; mult_func 0x00; pipe1_decd.v:516-520,144-155"))
    R.append(Rule("oc == %s && fn == %s && extf == 16'd0 && %s == 1'b1" % (oc("INT_MUL"), fn("MUL"), word),
                  "EU_MULT", "5'b00000", "21'h0", "64'b0",
                  comment="mulw; mult_func 0x0E; pipe1_decd.v:536-540"))
    R.append(Rule("oc == %s && fn == %s && extf == 16'd0" % (oc("INT_MUL"), fn("MULH")),
                  "EU_MULT", "5'b00000", "21'h0", "64'b0",
                  comment="mulh; mult_func 0x01; pipe1_decd.v:521-525"))
    R.append(Rule("oc == %s && fn == %s" % (oc("INT_MUL"), fn("MULHSU")),
                  "EU_MULT", "5'b00000", "21'h0", "64'b0",
                  comment="mulhsu; mult_func 0x09; pipe1_decd.v:526-530"))
    R.append(Rule("oc == %s && fn == %s" % (oc("INT_MUL"), fn("MULHU")),
                  "EU_MULT", "5'b00000", "21'h0", "64'b0",
                  comment="mulhu; mult_func 0x0D; pipe1_decd.v:531-535"))
    for extv, const, comm in [
        (EXTF_TH_MULA, MULT_FUNC["mula"], "mula"),
        (EXTF_TH_MULS, MULT_FUNC["muls"], "muls"),
    ]:
        R.append(Rule("oc == %s && fn == %s && extf == 16'd%d" % (oc("INT_MUL"), fn("MUL"), extv),
                      "EU_MULT", "5'b00000", "21'h0", "64'b0",
                      comment="%s; mult_func 0x%02X; pipe1_decd.v:611-620" % (comm, const)))
    for extv, const, comm, func_expr in [
        (EXTF_TH_MULAW, MULT_FUNC["mulaw"], "mulaw", None),
        (EXTF_TH_MULSW, MULT_FUNC["mulsw"], "mulsw", None),
        (EXTF_TH_MULAH, MULT_FUNC["mulah"], "mulah", None),
        (EXTF_TH_MULSH, MULT_FUNC["mulsh"], "mulsh", None),
    ]:
        R.append(Rule("oc == %s && fn == %s && extf == 16'd%d" % (oc("INT_MUL"), fn("MULW"), extv),
                      "EU_MULT", "5'b00000", "21'h0", "64'b0",
                      comment="%s; mult_func 0x%02X; pipe1_decd.v:621-640" % (comm, const)))
    return R


# Map special EU token to actual expressions per pipe
def emit_mapper(which):
    pipe = 0 if which == 0 else 1
    rules = p0_rules() if pipe == 0 else p1_rules()
    eu_map = {
        "EU_ZERO_SAFE": "4'b0000" if pipe == 0 else "2'b00",
        "EU_ALU": "4'b0001" if pipe == 0 else "2'b01",
        "EU_DIV": "4'b0010" if pipe == 0 else "2'b00",
        "EU_SPECIAL": "4'b0100" if pipe == 0 else "2'b00",
        "EU_CP0": "4'b1000" if pipe == 0 else "2'b00",
        "EU_MULT": "4'b0000" if pipe == 0 else "2'b10",
    }
    modname = "ct_idu_uop_p0map" if pipe == 0 else "ct_idu_uop_p1map"
    L = []
    L.append("// GENERATED FILE - do not edit.")
    L.append("// Source: core/generator/p2bmap_gen.py (tables shared with proof harness).")
    L.append("// Pass 2b pipe%d canonical payload P2BX -> legacy decoder view." % pipe)
    L.append("// Ports frozen in core/rtl/INTEGRATION3-CONTRACT.md §11.")
    L.append("// Pure combinational Verilog-2001, all defaults known 0/1, no x-assignments.")
    L.append("// Legacy line citations: C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe%d_decd.v" % pipe)
    L.append("`include \"uisa_defs.v\"")
    L.append("")
    if pipe == 0:
        L += ["module ct_idu_uop_p0map(", "  p2bx,", "  expt_vld,", "  eu_sel,",
              "  func,", "  imm,", "  sel,", "  src1_imm,", "  type_viol", ");", "",
              "input  [83:0] p2bx;", "input         expt_vld;",
              "output [3:0]  eu_sel;", "output [4:0]  func;",
              "output [5:0]  imm;", "output [20:0] sel;",
              "output [63:0] src1_imm;", "output        type_viol;", ""]
        L += ["reg    [3:0]  eu_sel_r;", "reg    [4:0]  func_r;",
              "reg    [5:0]  imm_r;", "reg    [20:0] sel_r;",
              "reg    [63:0] src1_r;", "reg           tviol_r;", ""]
    else:
        L += ["module ct_idu_uop_p1map(", "  p2bx,", "  eu_sel,", "  func,", "  imm,",
              "  mult_func,", "  sel,", "  src1_imm,", "  type_viol", ");", "",
              "input  [83:0] p2bx;",
              "output [1:0]  eu_sel;", "output [4:0]  func;",
              "output [5:0]  imm;", "output [7:0]  mult_func;",
              "output [20:0] sel;", "output [63:0] src1_imm;", "output        type_viol;", ""]
        L += ["reg    [1:0]  eu_sel_r;", "reg    [4:0]  func_r;",
              "reg    [5:0]  imm_r;", "reg    [7:0]  mult_r;",
              "reg    [20:0] sel_r;", "reg    [63:0] src1_r;", "reg           tviol_r;", ""]
    L += [
        "wire [4:0]  oc     = p2bx[`UISA_P2B_OP_CLASS];",
        "wire [7:0]  fn     = p2bx[`UISA_P2B_FUNCTION_ID];",
        "wire [15:0] extf   = p2bx[`UISA_P2B_EXT_FUNC];",
        "wire [3:0]  opsz   = p2bx[`UISA_P2B_OPERAND_SIZE];",
        "wire [3:0]  rmode  = p2bx[`UISA_P2B_RESULT_MODE];",
        "wire [31:0] immf   = p2bx[`UISA_P2B_IMM];",
        "wire [1:0]  immk   = p2bx[`UISA_P2B_IMM_KIND];",
        "wire        pcsrc  = p2bx[`UISA_P2B_PC_SRC];",
        "wire [11:0] attrs  = p2bx[`UISA_P2B_ATTRIBUTES];",
        "wire        word   = (rmode == `UISA_RM_W32);",
        "wire [5:0]  ext_l  = immf[5:0];",
        "wire [5:0]  ext_wm1= immf[11:6];",
        "wire [5:0]  ext_m  = ext_wm1 + ext_l;",
        "wire [11:0] ext_ml = {ext_m, ext_l};",
        "wire [63:0] ext_src1 = {{52{ext_ml[11]}}, ext_ml};",
        "",
        "always @* begin",
        "  eu_sel_r = 0;",
        "  func_r   = 5'b0;",
        "  imm_r    = 6'b0;",
        "  sel_r    = 21'b0;",
        "  src1_r   = 64'b0;",
        "  tviol_r  = 1'b1;",
    ]
    if pipe == 1:
        L.append("  mult_r   = 8'b0;")
    L.append("")
    for i, r in enumerate(rules):
        eu = eu_map[r.eu]
        if pipe == 0 and r.eu == "EU_MULT":
            continue
        L.append("  %s (%s) begin" % ("if" if i == 0 else "else if", r.cond))
        if r.comment:
            L.append("    // %s" % r.comment)
        L.append("    eu_sel_r = %s;" % eu)
        L.append("    func_r   = %s;" % r.func)
        L.append("    sel_r    = %s;" % r.sel)
        L.append("    src1_r   = %s;" % r.src1)
        L.append("    imm_r    = %s;" % r.imm)
        L.append("    tviol_r  = %s;" % r.tviol)
        if pipe == 1 and r.eu == "EU_MULT":
            # attach exact mult_func constant from canonical form key
            import re as _re
            mn = _re.search(r"fn == `UISA_FN_(\w+)", r.cond).group(1)
            em = _re.search(r"extf == 16'd(\d+)", r.cond)
            extv = int(em.group(1)) if em else 0
            wordbit = ("rmode == `UISA_RM_W32) == 1'b1" in r.cond)
            if mn == "MUL":
                mf = MULT_FUNC["mulw"] if wordbit else MULT_FUNC["mul"]
                if extv == 1: mf = MULT_FUNC["mula"]
                if extv == 2: mf = MULT_FUNC["muls"]
            elif mn == "MULH": mf = MULT_FUNC["mulh"]
            elif mn == "MULHSU": mf = MULT_FUNC["mulhsu"]
            elif mn == "MULHU": mf = MULT_FUNC["mulhu"]
            elif mn == "MULW":
                mf = {3: MULT_FUNC["mulaw"], 4: MULT_FUNC["mulsw"],
                      5: MULT_FUNC["mulah"], 6: MULT_FUNC["mulsh"]}[extv]
            else:
                raise AssertionError("unmapped mult rule: %s" % r.cond)
            L.append("    mult_r   = 8'h%02X;" % mf)
        L.append("  end")
    L.append("end")
    L.append("")
    if pipe == 0:
        L += [
            "// expt_vld override mirrors legacy pipe0_decd.v:194-198 exactly:",
            "// eu_sel=SPECIAL, func=SPECIAL_NOP, sel=NON_ALU; imm/src1_imm unchanged.",
            "assign eu_sel    = expt_vld ? 4'b0100 : eu_sel_r;",
            "assign func      = expt_vld ? 5'b00000 : func_r;",
            "assign sel       = expt_vld ? 21'h0 : sel_r;",
            "assign imm       = imm_r;",
            "assign src1_imm  = src1_r;",
            "assign type_viol = tviol_r;",
        ]
    else:
        L += [
            "assign eu_sel    = eu_sel_r;",
            "assign func      = func_r;",
            "assign imm       = imm_r;",
            "assign mult_func = mult_r;",
            "assign sel       = sel_r;",
            "assign src1_imm  = src1_r;",
            "assign type_viol = tviol_r;",
        ]
    L.append("")
    L.append("wire _unused_ok = &{1'b0, immk, attrs, extf};")
    L.append("endmodule")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    outs = [(P0MAP, emit_mapper(0)), (P1MAP, emit_mapper(1))]
    rc = 0
    for path, txt in outs:
        if args.check:
            try:
                cur = open(path).read()
            except OSError:
                cur = ""
            if cur != txt:
                sys.stderr.write("DRIFT: %s\n" % path)
                rc = 1
            else:
                print("match: %s" % path)
        else:
            with open(path, "w") as f:
                f.write(txt)
            print("wrote %s (%d lines)" % (path, txt.count("\n")))
    sys.exit(rc)


if __name__ == "__main__":
    main()
