#!/usr/bin/env python3
# uISA field/enumeration table — single source of truth.
# Generates: Verilog-2001 bitfield macro include, Verilator SV view (later),
# Python golden-model offsets. See doc/arch/uop-spec.md v0.2 for rationale.
#
# Pass 1 scope: scalar RV64IMAC + T-Head custom + compressed + legacy
# pseudo-opcodes. FP/vector execution functions are UNSUPPORTED in Pass 1
# (ext_func reserved, must carry zero).
#
# Pass 2b canonical-extension lane (2026-12-29): canonical encodings must keep
# semantically distinct single-uop forms distinguishable from 32-bit ISA
# equivalents. Allocations documented here:
#   * INT_ALU/MOV   : c.mv register move (distinct from ADD x0+rs2)
#   * INT_ALU/LI    : c.li immediate materialization (distinct from ADDI x0+imm)
#   * FP operand_size: fmv.h.x/fmv.w.x/fmv.d.x carry B16/B32/B64 respectively
#     (distinct FP widths; other FP/VECTOR stub forms keep the B8 zero default)
#   * VECTOR/VSETVLI, VSETIVLI, VSETVL, VMV_V_X, VMV_S_X: distinct vector-config
#     and vector-move operations (previously collapsed to VECTOR fn=0)
# Existing canonical distinctions verified in this lane:
#   * AUIPC vs pseudo-AUIPC: ADD + pc_src=1; AUIPC always has imm[11:0]==0
#     (U-type already shifted), pseudo-AUIPC has imm=2 or 4.
#   * c.ebreak vs c.add: SYSTEM/EBREAK vs INT_ALU/ADD.
#
# Pass 2c canonical-extension lane 2c-A (2026-12-30): P2CX is an ENCODING RULES
# layer over the existing 84-bit P2BX field layout (no new width). Allocations
# documented in core/rtl/P2CX-ENCODING.md; single source facts live here:
#   * LOAD fn 0x92 LD_FP  : scalar FP load forms (flh/flw/fld, c.fld/c.fldsp,
#     flrw/flrd/flurw/flurd); inst_fls=1; operand_size carries width;
#     result_mode=SEXT encodes the flrw/flurw sign_extend=1 quirk.
#   * LOAD fn 0x93 LD_AMO : AMO load-half split piece (pipe3 atomic=1 type=00);
#     distinct from ordinary LD even when aq=rl=0.
#   * STORE_ADDR fn 0xA2 ST_FP : scalar FP store forms (fsh/fsw/fsd,
#     c.fsd/c.fsdsp, fsrw/fsrd/fsurw/fsurd); inst_fls=1.
#   * STORE_ADDR fn 0xA3 ST_AMO: AMO store-half split piece (pipe4 atomic=1
#     type=00, mmu_req=0).
#   * attributes[10] INDEXED : indexed custom-0 load/store marker
#     (inst_ldr / inst_str); attributes[11] COMP_SP : compressed stack-pointer
#     marker (lsfifo=0); attributes[6] OFF_ZEXT retains indexed ur marker.
#   * ext_func[1:0] = shift exponent for LOAD/STORE_ADDR (legacy one-hot shift
#     = 4'b0001 << ext_func[1:0]); indexed forms use opcode[26:25], all other
#     memory forms use 0. imm[11:0] is always the final decoder offset (0 for
#     indexed/atomic forms) - no offset-domain overloading.
#   * ext_func[1:0] = SFENCE.VMA inst_mode (from rs1/rs2 zero-ness) for
#     BARRIER/SFENCE; cache/sync BARRIER ext_func[10:0] = opcode[25:15] stays
#     unchanged (pipe4 inst_size/inst_mode derived from that table, NOT
#     operand_size).
#
# Pass 2d canonical-extension lane 2d-A (2026-12-30): P2DX is an ENCODING
# RULES layer over the frozen 84-bit P2BX field layout (no new width, no new
# PIPE2D_* layout macro, no logical_uop/ext_func widening). Live scalar-FP
# only (vector decode is hard-tied off in this RTL; dead vector space is
# registered via type_viol + safe-zero policy in INTEGRATION5-CONTRACT.md):
#   * FP function_id sub-namespace (op_class=FP): 34 semantic ops in
#     FN 0x58..0x6F + 0x71..0x7A (collision-free with all other FN values;
#     assignment is ISA-semantic, NOT T-Head func/eu_sel constants). Adding
#     entries changes uisa_defs.v UISA_FN_* macros only.
#   * operand_size: FP format, H=B16 / S=B32 / D=B64 derived from
#     opcode[26:25] (10->B16, 00->B32, 01->B64); result_mode=NONE everywhere.
#   * ext_func raw sideband domain (FP): [2:0]=imm0 (raw opcode[14:12]),
#     [7:3]=vimm (raw opcode[19:15]), [8]=vm_bit (raw opcode[25]),
#     [15:9]=0 reserved.
#   * attributes: all zero on live FP rows (UNSUPPORTED bit cleared).
#   * imm/imm_kind/pc_src are 0/NONE/0 on all FP rows.
# See core/rtl/INTEGRATION5-CONTRACT.md §2 and core/generator/uisa_fp_adapter.py.
#
# U0 lane (uISA v0.3, NWISA-DECODER-CONTRACT §6, 2026-12-31): additive diff
# over the v0.2 table.  All increments are additive/append-only for existing
# field offsets; the frozen P2X (57-bit) / P2BX (84-bit) views are explicit
# field tables and are NOT touched:
#   * attributes 12 -> 16 bit ([12] PREDICATED, [13] BE, [14] SO, [15] RFU=0)
#   * fault_slot[3:0] appended to logical_uop_t (RV64 invariant 0)
#   * imm width is profile-parameterized: IMM_W=32 (RV64 default, width 170)
#     vs IMM_W=64 (NWISA profile, width 202); see luop_fields()/LUOP_*_NWISA
#   * REG_CLASS += SCRATCH_INT = 9 (NWISA microarch-only scratch class)
#   * RESULT_MODE += MERGE64 = 8, MERGE_W32 = 9 (predicated ALU merge modes)
#   * FN += INT_ALU NOP/NOT/ADD_C/ADC/SUB_C/SBC=0x17..0x1C, CMP_TEST CMP=0x60,
#     PRED_OP PAND/POR/PXOR/PNOT/PMOV=0xF0..0xF4; STORE_DATA stays reserved
#     with NO function_id (round-2 R2-S4)
#   * COND += LE=6, GT=7, LEU=8, GTU=9
#   * macro_t.inst_len 5 -> 7 bit (in-place resize; trailing fields shift +2;
#     MACRO_WIDTH 47 -> 49).  This is a resize, not an append: all fields
#     after inst_len move by +2; frozen P2X/P2BX views do not contain macro_t.
#   * isa_meta_ref[7:0]: ref=0 invalid, valid 1..255; side-table core record
#     and 512-bit raw byte sidecar record-format constants defined below.
#   * commit_kind GROUP=1 semantic refinement is documentation only (NWISA);
#     existing RV64 commit_kind values/uses are unchanged.
# NOTE on FN value reuse: CMP_TEST/CMP=0x60 shares the 8-bit value with FP
# FMIN=0x60.  The contract (§6.7) scopes the CMP uniqueness assertion to its
# op_class; op_class is the namespace discriminator in logical_uop_t.  Existing
# FP entries are not changed; see P2D-UISA030-REPORT.md discrepancy register.

# ---------------------------------------------------------------------------
# reg_class[3:0]
# ---------------------------------------------------------------------------
REG_CLASS = {
    "INT":      0,   # integer architectural registers
    "FP":       1,   # floating-point architectural registers
    "VEC":      2,   # vector architectural registers (also RVV v0 mask via pred operands)
    "TEMP_INT": 3,   # per-macro temporary window, integer
    "TEMP_FP":  4,
    "TEMP_VEC": 5,
    "FLAGS":    6,   # condition-code group (m68k CCR / x86 RFLAGS); RV64: unused
    "PRED":     7,   # NWISA predicate registers
    "EREG":     8,   # C910 ereg legacy class (move/merge elimination bookkeeping)
    "SCRATCH_INT": 9,  # NWISA microarch-only scratch: no architectural index,
                       # write-once, bundle-local 0..N-1, src/dst only (never
                       # pred_*); uses existing 4-bit class field, RV64 unused
    # 10..15 reserved
}
REG_CLASS_W = 4
REG_INDEX_W = 6

# ---------------------------------------------------------------------------
# op_class[4:0]  (uop-spec §2, oracle-revised)
# ---------------------------------------------------------------------------
OP_CLASS = {
    "INT_ALU":    0,
    "INT_SHIFT":  1,
    "INT_MUL":    2,
    "INT_DIV":    3,
    "BITFIELD":   4,
    "CMP_TEST":   5,   # flag/predicate-only compare-test; writes no GPR
    "SEL_CMOV":   6,
    "LEA_AGU":    7,
    "LOAD":       8,
    "STORE_ADDR": 9,
    "STORE_DATA": 10,  # NWISA v1: reserved-NO-FN (R2-S4); double-immediate
                       # store uses materialization + STORE_ADDR/ST; no FN
                       # allocated here by contract (future allocation needs
                       # version bump + oracle)
    "ATOMIC":     11,  # reserved: future single-uop LSU atomic; RV64 uses expansion;
                       # NWISA v1 does not use this op_class
    "BRANCH":     12,
    "BARRIER":    13,
    "SYSTEM":     14,
    "FP":         15,
    "VECTOR":     16,
    "PRED_OP":    17,  # reserved for NWISA predicate-logic ops
    # 18..30 reserved
    "ILLEGAL":    31,
}
OP_CLASS_W = 5

# ---------------------------------------------------------------------------
# function_id[7:0] — canonical ISA-neutral scalar namespace.
# Sub-namespaced per op_class: high 3 bits mirror op_class group loosely but
# the table below is the single authority. Never copy T-Head pipe-local
# func/eu_sel values here.
# ---------------------------------------------------------------------------
FN = {
    # INT_ALU (0x00-0x1F)
    "ADD":      0x00, "SUB": 0x01, "SLT": 0x02, "SLTU": 0x03,
    "AND":      0x04, "OR":  0x05, "XOR":  0x06, "MOV":  0x07,  # MOV: c.mv register move
    "LUI":      0x08,  # immediate materialization (imm already shifted)
    "MAX":      0x09, "MAXU": 0x0A, "MIN": 0x0B, "MINU": 0x0C,
    "ADDSL":    0x0D,  # T-Head: rd = rs1 + (rs2 << imm2)
    "TST":      0x0E,  # T-Head: bit test of rs1 by rs2 -> 0/1
    "TSTNBZ":   0x0F,  # T-Head: test not-zero byte
    "FF1":      0x10,  # T-Head: find first one
    "REV":      0x11,  # T-Head: byte reverse
    "MVNEZ":    0x12, "MVEQZ": 0x13,  # T-Head conditional moves (2-src+predicate-free form)
    "SWAP":     0x14,  # exchange (atomic swap ALU semantics; x86 xchg/m68k exg family)
    "FF0":      0x15,  # find first zero
    "LI":       0x16,  # compressed c.li immediate materialization (distinct from ADDI x0+imm)
    "NOP":      0x17,  # NWISA v0.3: no-side-effect uop (src/dst invalid)
    "NOT":      0x18,  # NWISA v0.3: bitwise NOT as distinct FN
    "ADD_C":    0x19,  # NWISA v0.3: add with carry-out predicate
    "ADC":      0x1A,  # NWISA v0.3: add with carry-in/carry-out
    "SUB_C":    0x1B,  # NWISA v0.3: subtract with carry-out predicate
    "SBC":      0x1C,  # NWISA v0.3: subtract with carry-in/carry-out
    # INT_SHIFT (0x20-0x2F)
    "LSL": 0x20, "LSR": 0x21, "ASR": 0x22, "ROTR": 0x23,
    # BITFIELD (0x30-0x3F)
    "EXT":  0x30,  # T-Head: extract bitfield, width in imm (ext_offset semantics)
    "EXTU": 0x31,  # zero-extending extract
    # INT_MUL (0x40-0x4F) — mult_func consolidated
    "MUL":    0x40, "MULH":   0x41, "MULHU": 0x42, "MULHSU": 0x43,
    "MULW":   0x44, "MULHW":  0x45, "MULHWU": 0x46,   # T-Head word forms
    # INT_DIV (0x50-0x5F)
    "DIV":  0x50, "DIVU": 0x51, "REM": 0x52, "REMU": 0x53,
    "DIVW": 0x54, "DIVUW": 0x55, "REMW": 0x56, "REMUW": 0x57,
    # CMP_TEST (0x60-0x6F) — flag/predicate-only; unused in RV64 scalar.
    # NWISA v0.3: CMP=0x60, cond in attributes[3:0] (COND 0..9/14/15);
    # pred_dst = even predicate-pair base.  Uniqueness is op_class-scoped:
    # 0x60 is also FP FMIN (op_class=FP) — see header note / report.
    "CMP":  0x60,
    # SEL_CMOV (0x70-0x7F) — generic conditional select; cond in attributes/imm
    "CSEL": 0x70,
    # PRED_OP (0xF0-0xF4) — NWISA v0.3 predicate logic (free values, avoids
    # 0xFF ILLEGAL_OP); sources use src0/src1 class=PRED, dst pred_dst.
    "PAND": 0xF0, "POR": 0xF1, "PXOR": 0xF2, "PNOT": 0xF3, "PMOV": 0xF4,
    # LEA_AGU (0x80-0x8F)
    "LEA":  0x80,  # base + scaled index + disp (scaling in imm)
    # LOAD (0x90-0x9F) — size in operand_size, sign in result_mode
    "LD":       0x90,
    "LD_EXCL":  0x91,  # load-exclusive / LR piece
    "LD_FP":    0x92,  # scalar FP load forms (inst_fls=1, P2CX)
    "LD_AMO":   0x93,  # AMO load-half split piece (pipe3 atomic-half marker)
    # STORE_ADDR/STORE_DATA (0xA0-0xAF)
    "ST":       0xA0,
    "ST_EXCL":  0xA1,  # store-exclusive / SC piece (writes success flag/dst)
    "ST_FP":    0xA2,  # scalar FP store forms (inst_fls=1, P2CX)
    "ST_AMO":   0xA3,  # AMO store-half split piece (pipe4 atomic-half marker)
    # BRANCH (0xB0-0xBF) — condition in low function bits
    "BRCC":  0xB0,   # cond code in attributes[3:0] (see COND_*)
    "JMP":   0xB1, "CALL": 0xB2, "RET": 0xB3, "JMPR": 0xB4, "CALLR": 0xB5,
    # BARRIER (0xC0-0xCF)
    "FENCE":     0xC0,   # ordering attributes in imm/attributes
    "FENCE_I":   0xC1,
    "SFENCE":    0xC2,
    "DRAIN":     0xC3,   # csky sync family
    "CACHEOP":   0xC4,   # csky dcache/icache/l2cache ops; detail in ext_func
    # SYSTEM (0xD0-0xDF)
    "ECALL":  0xD0, "EBREAK": 0xD1, "MRET": 0xD2, "SRET": 0xD3,
    "WFI":    0xD4,
    "CSR_RW": 0xD5, "CSR_RS": 0xD6, "CSR_RC": 0xD7,  # csr addr in imm[11:0]
    # VECTOR (0xE0-0xEF) — canonical sub-operations within the VECTOR class.
    # Generic vector opcodes (not listed) keep function_id=0 (UNSUPPORTED stub).
    "VSETVLI":  0xE0,  # vsetvli  (OP-V funct3=111, op[31]=0)
    "VSETIVLI": 0xE1,  # vsetivli (OP-V funct3=111, op[31:30]=11)
    "VSETVL":   0xE2,  # vsetvl   (OP-V funct3=111, op[31:25]=1000000)
    "VMV_V_X":  0xE3,  # vmv.v.x  (OP-V funct3=100, op[31:25]=0101111)
    "VMV_S_X":  0xE4,  # vmv.s.x  (OP-V funct3=110, op[31:25]=0011011)
    # FP (0x58-0x6F, 0x71-0x7A) — Pass 2d ISA-neutral scalar-FP sub-namespace.
    # Values are collision-free with all other FN entries and are semantic
    # identities, NOT T-Head decoder func/eu_sel constants (per INTEGRATION5
    # §2/Q3). Format lives in operand_size (B16/B32/B64); raw imm0/vimm/vm
    # live in ext_func[8:0]. fcvt variants are distinct semantic identities.
    "FADD":      0x58, "FSUB":      0x59, "FMUL":  0x5A, "FDIV":  0x5B,
    "FSQRT":     0x5C, "FSGNJ":     0x5D, "FSGNJN": 0x5E, "FSGNJX": 0x5F,
    "FMIN":      0x60, "FMAX":      0x61,
    "FEQ":       0x62, "FLT":       0x63, "FLE":    0x64,
    "FMV_X_F":   0x65,  # fmv.x.h/w/d (FP -> int; legacy mfvr sideband)
    "FMV_F_X":   0x66,  # fmv.h/w/d.x (int -> FP)
    "FCLASS":    0x67,
    "FMADD":     0x68, "FMSUB":     0x69, "FNMSUB": 0x6A, "FNMADD": 0x6B,
    "FCVT_W":    0x6C,  # fcvt.w.{h,s,d}   FP -> signed 32
    "FCVT_WU":   0x6D,  # fcvt.wu.{h,s,d}  FP -> unsigned 32
    "FCVT_L":    0x6E,  # fcvt.l.{h,s,d}   FP -> signed 64
    "FCVT_LU":   0x6F,  # fcvt.lu.{h,s,d}  FP -> unsigned 64
    "FCVT_F_W":  0x71,  # fcvt.{h,s,d}.w   signed 32 -> FP
    "FCVT_F_WU": 0x72,  # fcvt.{h,s,d}.wu  unsigned 32 -> FP
    "FCVT_F_L":  0x73,  # fcvt.{h,s,d}.l   signed 64 -> FP
    "FCVT_F_LU": 0x74,  # fcvt.{h,s,d}.lu  unsigned 64 -> FP
    "FCVT_S_D":  0x75,  # fcvt.s.d (single <- double)
    "FCVT_D_S":  0x76,  # fcvt.d.s (double <- single)
    "FCVT_S_H":  0x77,  # fcvt.s.h (single <- half)
    "FCVT_H_S":  0x78,  # fcvt.h.s (half <- single)
    "FCVT_D_H":  0x79,  # fcvt.d.h (double <- half)
    "FCVT_H_D":  0x7A,  # fcvt.h.d (half <- double)
    # ILLEGAL
    "ILLEGAL_OP": 0xFF,
}
FUNCTION_ID_W = 8

# ---------------------------------------------------------------------------
# Pass 2d P2DX FP encoding rules (machine-readable; layout unchanged P2BX 84)
# ---------------------------------------------------------------------------
# FP ext_func[15:0] raw sideband domain (INTEGRATION5 §2/Q3/Q7):
#   [2:0]  imm0   raw opcode[14:12] (funct3/rm / fcvt rs2 low bits alias)
#   [7:3]  vimm   raw opcode[19:15] (rs1 field; split-rewritten vimm included)
#   [8]    vm_bit raw opcode[25]    (legacy RF vm_bit sideband)
#   [15:9] 0 reserved
FP_EXT_FUNC_BITS = {
    "IMM0_LSB":   0,
    "IMM0_WIDTH": 3,
    "VIMM_LSB":   3,
    "VIMM_WIDTH": 5,
    "VM_BIT":     8,
    "RESERVED_LSB": 9,
    "RESERVED_WIDTH": 7,
}
FP_EXT_FUNC_RAW_WIDTH = 9

# opcode[26:25] (fmt) -> operand_size name. 11 (Q) is not live/rejected.
FP_FMT_TO_OPERAND_SIZE = {"10": "B16", "00": "B32", "01": "B64"}
# operand_size name -> legacy decoder scalar_size[2:0] one-hot [half, single, double]
FP_OPERAND_SIZE_TO_SCALAR_SIZE = {"B16": 0b100, "B32": 0b010, "B64": 0b001}

# condition codes for BRCC (attributes[3:0]); also usable by SEL_CMOV later
# NWISA v0.3 (§6.8): 0..5 existing, LE=6/GT=7/LEU=8/GTU=9 added (contract
# [D0-FREE] order); 10..13 remain reserved; AL/NV=14/15 existing RV64 only.
COND = {
    "EQ": 0, "NE": 1, "LT": 2, "GE": 3, "LTU": 4, "GEU": 5,
    "LE": 6, "GT": 7, "LEU": 8, "GTU": 9,
    # 10..13 reserved for m68k/x86 condition spaces
    "AL": 14, "NV": 15,
}

# attributes[15:0] bit position assignment (single source for adapter/golden;
# originally adjudicated 2026-12-29, P2CX extension 2026-12-30, NWISA v0.3
# extension 2026-12-31; low 12 bits unchanged):
#   [3:0]  COND (BRCC/SEL/CMP cond code)
#   [4]    AQ (AMO/LR/SC) or CACHE_SHARE (BARRIER)
#   [5]    RL (AMO/LR/SC) or CACHE_FLUSH (BARRIER)
#   [6]    indexed-load ur low-32 zero-extend (OFF_ZEXT)
#   [7]    UNSUPPORTED semantic flag (scalar FP/VECTOR execution in pass 1)
#   [8]    CACHE_MMU (BARRIER/CACHEOP)
#   [9]    CSR_IMM (csr immediate form: zimm in imm[16:12], src0 field ignored)
#   [10]   INDEXED (P2CX: custom-0 indexed load/store marker; inst_ldr/inst_str;
#          NWISA ldx/stx unscaled reuse)
#   [11]   COMP_SP (P2CX: compressed stack-pointer lsfifo=0 marker)
#   [12]   PREDICATED (NWISA: guard in pred_src; whitelist only)
#   [13]   BE (NWISA: memory data big-endian; ldx/stx allowed, atomic forbidden)
#   [14]   SO (NWISA: strongly-ordered memory attribute; no decoder fence piece)
#   [15]   RFU (NWISA v1 must be 0; bundle atomicity is commit_kind=GROUP)
ATTR_BITS = {
    "COND_LSB":    0,
    "CACHE_SHARE": 4,
    "AQ":          4,
    "CACHE_FLUSH": 5,
    "RL":          5,
    "OFF_ZEXT":    6,
    "UNSUPPORTED": 7,
    "CACHE_MMU":   8,
    "CSR_IMM":     9,
    "INDEXED":     10,
    "COMP_SP":     11,
    "PREDICATED":  12,
    "BE":          13,
    "SO":          14,
    "RFU":         15,
}

# ---------------------------------------------------------------------------
# control_flow_kind[3:0] / commit_kind[2:0] / exception_class[5:0]
# ---------------------------------------------------------------------------
CF_KIND = {
    "SEQ": 0, "COND_BR": 1, "JMP": 2, "CALL": 3, "RET": 4,
    "LOOP": 5, "DELAY_SLOT": 6, "ERET": 7, "TRAP": 8,
    "INDIRECT_BR": 9, "INDIRECT_CALL": 10,
}
# commit_kind[2:0] — NWISA v0.3 (§6.9): every NWISA macro (legal bundle,
# single-uop, cross-cycle continuation, illegal/fetch-exc placeholder) uses
# GROUP=1: all macro logical uops form ONE atomic architectural
# commit/trap/interrupt boundary (any fault -> no partial architectural
# effect; interrupt sampled only at macro boundary).  NORMAL/SERIAL are not
# used by NWISA; serialization intent is carried by macro_t
# serial_before/serial_after (OQ-7).  ATOMIC/ASSIST reserved; PROGRESS/
# DELAYED_CF unused.  RV64 semantics/values are unchanged.
COMMIT_KIND = {
    "NORMAL": 0, "GROUP": 1, "PROGRESS": 2, "SERIAL": 3,
    "ATOMIC": 4, "ASSIST": 5, "DELAYED_CF": 6,
}
EXC_CLASS = {
    "NONE": 0, "FETCH_ACCESS": 1, "FETCH_PAGE": 2, "FETCH_MISALIGNED": 3,
    "ILLEGAL": 4, "PRIVILEGE": 5, "ECALL": 6, "EBREAK": 7,
    "LOAD_ACCESS": 8, "LOAD_PAGE": 9, "LOAD_MISALIGN": 10,
    "STORE_ACCESS": 12, "STORE_PAGE": 13, "STORE_MISALIGN": 14,
    "ASYNC_BUS": 16, "INTERRUPT": 17, "DEBUG": 18, "ASSIST": 19,
}

# ---------------------------------------------------------------------------
# operand_size[3:0] / result_mode[3:0] / imm_kind[1:0]
# Canonical width distinction: fmv.h.x/fmv.w.x/fmv.d.x emit B16/B32/B64 as
# their operand_size; all other unsupported FP/VECTOR forms keep the B8
# zero-default (adjudication E.4).
# ---------------------------------------------------------------------------
OPERAND_SIZE = {
    "B8": 0, "B16": 1, "B32": 2, "B64": 3,
    "B128": 4, "B256": 5, "B512": 6, "B80": 7, "B96": 8,
}
RESULT_MODE = {
    "NONE":    0,  # natural width result
    "SEXT":    1,  # sign-extend to 64
    "ZEXT":    2,  # zero-extend to 64
    "W32":     3,  # RV-style word op: low 32 bits, sign-extended to 64
    "MERGE8":  4,  # partial-register merge byte (m68k future)
    "MERGE16": 5,
    "MERGE32": 6,
    "SAT":     7,  # saturating
    "MERGE64": 8,  # NWISA v0.3: predicated .d ALU merge-preserve old dst on
                   # false guard; true guard writes 64-bit result (legal only
                   # with operand_size=B64)
    "MERGE_W32": 9,  # NWISA v0.3 (R2-S3): predicated .w ALU merge-preserve old
                     # 64-bit dst on false guard; true guard writes low-32
                     # result sign-extended like W32 (legal only with B32)
    # 10..15 reserved
}
IMM_KIND = {"NONE": 0, "INLINE": 1, "POOL": 2}

# §6.5 MERGE64/MERGE_W32 illegal-combination assertions: only (MERGE64,B64)
# and (MERGE_W32,B32) are legal.  Callers (D1/D3/D4/U0) use this helper.
MERGE_LEGAL_OPERAND_SIZE = {
    RESULT_MODE["MERGE64"]: OPERAND_SIZE["B64"],
    RESULT_MODE["MERGE_W32"]: OPERAND_SIZE["B32"],
}
MERGE_RESULT_MODES = frozenset(MERGE_LEGAL_OPERAND_SIZE)

def assert_result_mode_operand_size(result_mode, operand_size):
    """Raise AssertionError on the illegal MERGE64/MERGE_W32 combinations."""
    if result_mode in MERGE_RESULT_MODES:
        want = MERGE_LEGAL_OPERAND_SIZE[result_mode]
        assert operand_size == want, (
            "illegal result_mode/operand_size combination: result_mode=%d "
            "operand_size=%d (must be %d)" % (result_mode, operand_size, want))
    return True

# ---------------------------------------------------------------------------
# logical_uop_t field layout (uop-spec §1.2 / NWISA contract §6.4).
# Order = packing order, LSB first. Generator computes offsets.
# New v0.3 fields are appended at the MSB end: attributes widened in place
# (low 12-bit offsets unchanged; 4 new bits appended at [165:162]/[197:194]),
# fault_slot appended at the end; imm width is IMM_W profile-parameterized.
# ---------------------------------------------------------------------------
IMM_W_RV64 = 32    # RV64 default profile
IMM_W_NWISA = 64   # NWISA profile (§6.6)
IMM_W = IMM_W_RV64  # module-level generator default (RV64 profile)

def _regref(prefix):
    return [(prefix + "_class", REG_CLASS_W),
            (prefix + "_idx",   REG_INDEX_W),
            (prefix + "_vld",   1)]

def luop_fields(imm_w=IMM_W_RV64):
    """Return the logical_uop_t field list for profile IMM_W (32 or 64)."""
    if imm_w not in (IMM_W_RV64, IMM_W_NWISA):
        raise ValueError("unsupported IMM_W profile: %r" % (imm_w,))
    return (
        [("op_class",      OP_CLASS_W),
         ("function_id",   FUNCTION_ID_W),
         ("ext_func",      16)]
        + _regref("src0") + _regref("src1") + _regref("src2") + _regref("dst")
        + _regref("pred_src") + _regref("pred_dst")
        + [("operand_size",  4),
           ("result_mode",   4),
           ("imm",           imm_w),
           ("imm_kind",      2),
           ("pc_src",        1),
           ("macro_ref",     4),
           ("group_seq",     6),
           ("first",         1),
           ("last",          1),
           ("attributes",    16),
           ("fault_slot",    4)]
    )

LUOP_FIELDS = luop_fields(IMM_W)
# NWISA profile layout (contract §6.4: 202 bit total, imm[63:0]).
LUOP_FIELDS_NWISA = luop_fields(IMM_W_NWISA)

# Frozen RV64 v0.2 logical_uop layout (162 bit) retained ONLY as a
# compatibility view for legacy shadow RTL / Pass-2 overlays, emitted behind
# the `UISA_SHADOW` preprocessor branch by uisa_gen (uISA v0.3 additions are
# zero and appended on RV64; low field offsets are unchanged).
LUOP_FIELDS_V02 = (
    [("op_class",      OP_CLASS_W),
     ("function_id",   FUNCTION_ID_W),
     ("ext_func",      16)]
    + _regref("src0") + _regref("src1") + _regref("src2") + _regref("dst")
    + _regref("pred_src") + _regref("pred_dst")
    + [("operand_size",  4),
       ("result_mode",   4),
       ("imm",           32),
       ("imm_kind",      2),
       ("pc_src",        1),
       ("macro_ref",     4),
       ("group_seq",     6),
       ("first",         1),
       ("last",          1),
       ("attributes",    12)]
)

# macro_t layout (uop-spec §1.1 / NWISA contract §6.3)
# inst_len widened in place 5 -> 7 bit (byte lengths 8..64; 0 = DLC-01/fetch
# header unknown); every field after inst_len shifts by +2; total 49 bit.
# This is a resize, not an append: documented in P2D-UISA030-REPORT.md.
MACRO_FIELDS = [
    ("pc_off",          15),
    ("inst_len",         7),
    ("exception_class",  6),
    ("exception_valid",  1),
    ("serial_before",    1),
    ("serial_after",     1),
    ("privileged",       1),
    ("assist",           1),
    ("restartable",      1),
    ("commit_kind",      3),
    ("control_flow_kind",4),
    ("isa_meta_ref",     8),
]

# Frozen RV64 v0.2 macro_t layout (47 bit) compatibility view for
# UISA_SHADOW only; see comment above.
MACRO_FIELDS_V02 = [
    ("pc_off",          15),
    ("inst_len",         5),
    ("exception_class",  6),
    ("exception_valid",  1),
    ("serial_before",    1),
    ("serial_after",     1),
    ("privileged",       1),
    ("assist",           1),
    ("restartable",      1),
    ("commit_kind",      3),
    ("control_flow_kind",4),
    ("isa_meta_ref",     8),
]

# ---------------------------------------------------------------------------
# Pass 2a: pipe2/BJU exec payload view (doc/arch/pass2-plan.md v1.0 §3).
# Per-consumer pruned projection of logical_uop_t — NOT the full 162-bit
# uop, and not a second encoding: every field is a copy of the same-named
# logical uop field, assembled by the packer at the ID->IR boundary.
# op_class is carried for defensive typing (non-BRANCH payload in BIQ =
# monitor violation). attributes carried in full so later consumers of the
# same layout do not force a BIQ relayout; imm full 32-bit for m68k far
# branches / native BJU. 57 bits total.
# ---------------------------------------------------------------------------
PIPE2_EXEC_FIELDS = [
    ("op_class",    OP_CLASS_W),
    ("function_id", FUNCTION_ID_W),
    ("attributes",  12),
    ("imm",         32),
]

# ---------------------------------------------------------------------------
# Pass 2b: pipe0/pipe1 (AIQ0/AIQ1) shared canonical superset payload view
# P2BX (core/rtl/INTEGRATION3-CONTRACT.md §2, frozen 2026-12-29).
# Per-consumer pruned superset projection of logical_uop_t — a field-name
# projection, not a second encoding. 84 bits total.
# Discriminators frozen in contract §2:
#   AUIPC        <=> pc_src=1 & fn=ADD & imm[11:0]==0
#   pseudo-AUIPC <=> pc_src=1 & fn=ADD & imm in {2,4}
#   c.mv=MOV vs add=ADD; c.li=LI vs add=ADD; fmv.* = FP + operand_size;
#   vset*/vmv = VECTOR fn 0xE0-0xE4.
# ---------------------------------------------------------------------------
PIPE2B_EXEC_FIELDS = [
    ("op_class",     OP_CLASS_W),
    ("function_id",  FUNCTION_ID_W),
    ("ext_func",     16),
    ("operand_size", 4),
    ("result_mode",  4),
    ("imm",          32),
    ("imm_kind",     2),
    ("pc_src",       1),
    ("attributes",   12),
]

# ---------------------------------------------------------------------------
# NWISA contract §6.11: isa_meta_ref[7:0] + side-table record format.
# ref=0 is reserved invalid (RV64 compatible: pass1 macros use isa_meta_ref=0);
# valid refs are 1..255.  Assigned at D4/macro formation before first uop
# emission, released only by Pass4 (commit/retire/flush); table-full backpressures.
# Core record field widths are frozen; bit packing order is [D0-FREE] and is
# defined here LSB-first via layout(): bundle_pc(64), bundle_len(7), fmt(6),
# fault_slot(4), exception_class(6), exception_valid(1), dlc_rule(5),
# cf_kind(4), trap_present(1), privileged(1) = 99 bit.
# Raw byte sidecar: raw_bytes[511:0] (<=64 B bundle, invalid bytes >=len 0),
# write-once at decode, cold read at commit/trap; same ref as core record.
# ---------------------------------------------------------------------------
ISA_META_REF_W = 8
ISA_META_REF_INVALID = 0
ISA_META_REF_MIN_VALID = 1
ISA_META_REF_MAX_VALID = 255
ISA_META_CORE_FIELDS = [
    ("bundle_pc",        64),
    ("bundle_len",        7),
    ("fmt",               6),
    ("fault_slot",        4),
    ("exception_class",   6),
    ("exception_valid",   1),
    ("dlc_rule",          5),
    ("cf_kind",           4),
    ("trap_present",      1),
    ("privileged",        1),
]
ISA_META_SIDECAR_BYTES = 64
ISA_META_SIDECAR_RAW_BITS = 512

def layout(fields):
    off, out = 0, {}
    for name, w in fields:
        out[name] = (off, w)
        off += w
    return out, off

LUOP_LAYOUT, LUOP_WIDTH = layout(LUOP_FIELDS)
LUOP_LAYOUT_NWISA, LUOP_WIDTH_NWISA = layout(LUOP_FIELDS_NWISA)
LUOP_LAYOUT_V02, LUOP_WIDTH_V02 = layout(LUOP_FIELDS_V02)
PIPE2_EXEC_LAYOUT, PIPE2_EXEC_WIDTH = layout(PIPE2_EXEC_FIELDS)
PIPE2B_EXEC_LAYOUT, PIPE2B_EXEC_WIDTH = layout(PIPE2B_EXEC_FIELDS)
MACRO_LAYOUT, MACRO_WIDTH = layout(MACRO_FIELDS)
MACRO_LAYOUT_V02, MACRO_WIDTH_V02 = layout(MACRO_FIELDS_V02)
ISA_META_CORE_LAYOUT, ISA_META_CORE_WIDTH = layout(ISA_META_CORE_FIELDS)


def _check_profile_layout(tag, lay, width, anchor, exp_width):
    assert width == exp_width, "%s width %d != %d" % (tag, width, exp_width)
    for name, (lo, w) in anchor.items():
        got = lay[name]
        assert got == (lo, w), "%s.%s=%r != contract %r" % (
            tag, name, got, (lo, w))
    assert set(lay) == set(anchor), "%s field set mismatch" % tag


def _validate():
    """Contract §6.4/§6.3/§6.13 import-time consistency assertions."""
    # ---- common logical_uop anchor offsets (both profiles) ----
    _COMMON = {
        "op_class": (0, 5), "function_id": (5, 8), "ext_func": (13, 16),
        "src0_class": (29, 4), "src0_idx": (33, 6), "src0_vld": (39, 1),
        "src1_class": (40, 4), "src1_idx": (44, 6), "src1_vld": (50, 1),
        "src2_class": (51, 4), "src2_idx": (55, 6), "src2_vld": (61, 1),
        "dst_class": (62, 4), "dst_idx": (66, 6), "dst_vld": (72, 1),
        "pred_src_class": (73, 4), "pred_src_idx": (77, 6),
        "pred_src_vld": (83, 1), "pred_dst_class": (84, 4),
        "pred_dst_idx": (88, 6), "pred_dst_vld": (94, 1),
        "operand_size": (95, 4), "result_mode": (99, 4),
    }
    rv64_anchor = dict(_COMMON, **{
        "imm": (103, 32), "imm_kind": (135, 2), "pc_src": (137, 1),
        "macro_ref": (138, 4), "group_seq": (142, 6), "first": (148, 1),
        "last": (149, 1), "attributes": (150, 16), "fault_slot": (166, 4),
    })
    nwisa_anchor = dict(_COMMON, **{
        "imm": (103, 64), "imm_kind": (167, 2), "pc_src": (169, 1),
        "macro_ref": (170, 4), "group_seq": (174, 6), "first": (180, 1),
        "last": (181, 1), "attributes": (182, 16), "fault_slot": (198, 4),
    })
    _check_profile_layout("luop_rv64", LUOP_LAYOUT, LUOP_WIDTH,
                          rv64_anchor, 170)
    _check_profile_layout("luop_nwisa", LUOP_LAYOUT_NWISA,
                          LUOP_WIDTH_NWISA, nwisa_anchor, 202)
    # ---- macro_t new layout (§6.3) ----
    macro_anchor = {
        "pc_off": (0, 15), "inst_len": (15, 7),
        "exception_class": (22, 6), "exception_valid": (28, 1),
        "serial_before": (29, 1), "serial_after": (30, 1),
        "privileged": (31, 1), "assist": (32, 1), "restartable": (33, 1),
        "commit_kind": (34, 3), "control_flow_kind": (37, 4),
        "isa_meta_ref": (41, 8),
    }
    _check_profile_layout("macro", MACRO_LAYOUT, MACRO_WIDTH,
                          macro_anchor, 49)
    # ---- frozen v0.2 compatibility views unchanged ----
    assert LUOP_WIDTH_V02 == 162 and MACRO_WIDTH_V02 == 47
    # ---- frozen P2X/P2BX views unchanged (imm32/attrs12) ----
    assert PIPE2_EXEC_WIDTH == 57 and PIPE2B_EXEC_WIDTH == 84
    assert PIPE2_EXEC_LAYOUT["imm"] == (25, 32)
    assert PIPE2_EXEC_LAYOUT["attributes"] == (13, 12)
    assert PIPE2B_EXEC_LAYOUT["attributes"] == (72, 12)
    assert PIPE2B_EXEC_LAYOUT["imm"] == (37, 32)
    # ---- §6.4 width invariants (no new field widths for enums) ----
    assert REG_CLASS["SCRATCH_INT"] == 9 and REG_CLASS_W == 4
    assert RESULT_MODE["MERGE64"] == 8 and RESULT_MODE["MERGE_W32"] == 9
    assert max(REG_CLASS.values()) <= 15
    assert max(RESULT_MODE.values()) <= 15
    # ---- §6.7 FN exact assignments + collision checks ----
    fn_expected = {
        "NOP": 0x17, "NOT": 0x18, "ADD_C": 0x19, "ADC": 0x1A,
        "SUB_C": 0x1B, "SBC": 0x1C, "CMP": 0x60, "PAND": 0xF0,
        "POR": 0xF1, "PXOR": 0xF2, "PNOT": 0xF3, "PMOV": 0xF4,
    }
    for k, v in fn_expected.items():
        assert FN[k] == v, "FN.%s=%#x != %#x" % (k, FN[k], v)
    # INT_ALU/NOP..SBC range was free except LI=0x16; assert no old INT_ALU
    # collision in 0x17..0x1C (LI is 0x16).
    for name in ("NOP", "NOT", "ADD_C", "ADC", "SUB_C", "SBC"):
        assert list(FN.values()).count(FN[name]) == 1, (
            "%s value collides" % name)
    # PRED_OP 0xF0..0xF4 free and avoids 0xFF ILLEGAL_OP
    for name in ("PAND", "POR", "PXOR", "PNOT", "PMOV"):
        assert list(FN.values()).count(FN[name]) == 1, (
            "%s value collides" % name)
    assert 0xFF not in [FN[k] for k in ("PAND", "POR", "PXOR", "PNOT", "PMOV")]
    # CMP_TEST/CMP=0x60 is op_class-scoped (contract §6.7); the only other
    # 0x60 owner is FP FMIN (op_class=FP), which is allowed by op_class
    # discrimination and reported as a contract discrepancy.
    cmp60_owners = sorted(k for k, v in FN.items() if v == 0x60)
    assert cmp60_owners == ["CMP", "FMIN"], cmp60_owners
    # ---- §6.8 COND exact assignments ----
    assert (COND["LE"], COND["GT"], COND["LEU"], COND["GTU"]) == (6, 7, 8, 9)
    # ---- §6.5 MERGE64/MERGE_W32 legal pair assertions ----
    assert_result_mode_operand_size(RESULT_MODE["MERGE64"],
                                    OPERAND_SIZE["B64"])
    assert_result_mode_operand_size(RESULT_MODE["MERGE_W32"],
                                    OPERAND_SIZE["B32"])
    for rm, os_ in ((RESULT_MODE["MERGE64"], OPERAND_SIZE["B32"]),
                    (RESULT_MODE["MERGE_W32"], OPERAND_SIZE["B64"])):
        try:
            assert_result_mode_operand_size(rm, os_)
        except AssertionError:
            pass
        else:
            raise AssertionError("illegal MERGE combination accepted: %r"
                                 % ((rm, os_),))
    # ---- §6.11 isa_meta_ref domain and core record width ----
    assert ISA_META_REF_INVALID == 0
    assert ISA_META_REF_MIN_VALID == 1
    assert ISA_META_REF_MAX_VALID == (1 << ISA_META_REF_W) - 1
    assert ISA_META_CORE_WIDTH == 99
    assert ISA_META_SIDECAR_BYTES * 8 == ISA_META_SIDECAR_RAW_BITS


_validate()

if __name__ == "__main__":
    print(f"LUOP_WIDTH  = {LUOP_WIDTH} (RV64 profile IMM_W={IMM_W_RV64})")
    print(f"LUOP_WIDTH_NWISA = {LUOP_WIDTH_NWISA} (NWISA profile "
          f"IMM_W={IMM_W_NWISA})")
    print(f"MACRO_WIDTH = {MACRO_WIDTH}")
    print(f"PIPE2_EXEC_WIDTH = {PIPE2_EXEC_WIDTH} "
          f"PIPE2B_EXEC_WIDTH = {PIPE2B_EXEC_WIDTH}")
    for n, (o, w) in LUOP_LAYOUT.items():
        print(f"  luop.rv64.{n:16s} [{o+w-1}:{o}] ({w})")
    for n, (o, w) in LUOP_LAYOUT_NWISA.items():
        print(f"  luop.nwisa.{n:15s} [{o+w-1}:{o}] ({w})")
