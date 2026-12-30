#!/usr/bin/env python3
"""Pass 2d (lane 2d-A) canonical scalar-FP encoding layer & draft adapter/mapper.

Scope (see core/rtl/INTEGRATION5-CONTRACT.md):
  * P2DX = encoding rules over the frozen 84-bit P2BX layout (NO new width).
  * ISA-neutral op_class=FP + function_id + operand_size(format) + raw
    imm0/vimm/vm_bit sideband in ext_func[8:0].
  * Draft Python model of the FP adapter branch (replacing the Pass 1
    UNSUPPORTED stub in ct_idu_uop_rv64.v) and the per-pipe mapper
    translation tables canonical -> legacy pipe6/pipe7 decoder outputs.

Everything here is additive groundwork; the generator/RTL switchover and the
golden _make_fp switchover happen in post-freeze lanes.  The legacy tables are
derived from the live scalar casez rows of:
  C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe6_decd.v
  C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe7_decd.v
and are cross-checked exhaustively by ``--selfcheck`` (parses both decoder RTLs
and the adapter legality tables; not sampling).

Run:
  python3 core/generator/uisa_fp_adapter.py --selfcheck
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from uisa_spec import (
    FN, OP_CLASS, OPERAND_SIZE, RESULT_MODE, IMM_KIND,
    PIPE2B_EXEC_LAYOUT, PIPE2B_EXEC_WIDTH, LUOP_WIDTH,
    FP_EXT_FUNC_BITS, FP_FMT_TO_OPERAND_SIZE,
    FP_OPERAND_SIZE_TO_SCALAR_SIZE,
)

# ---------------------------------------------------------------------------
# Canonical FP namespace (single source: uisa_spec.FN)
# ---------------------------------------------------------------------------
FP_FN_NAMES = (
    "FADD", "FSUB", "FMUL", "FDIV", "FSQRT",
    "FSGNJ", "FSGNJN", "FSGNJX", "FMIN", "FMAX",
    "FEQ", "FLT", "FLE", "FMV_X_F", "FMV_F_X", "FCLASS",
    "FMADD", "FMSUB", "FNMSUB", "FNMADD",
    "FCVT_W", "FCVT_WU", "FCVT_L", "FCVT_LU",
    "FCVT_F_W", "FCVT_F_WU", "FCVT_F_L", "FCVT_F_LU",
    "FCVT_S_D", "FCVT_D_S", "FCVT_S_H", "FCVT_H_S", "FCVT_D_H", "FCVT_H_D",
)
FP_FN_VALUE = {n: FN[n] for n in FP_FN_NAMES}
FP_FN_BY_VALUE = {v: k for k, v in FP_FN_VALUE.items()}
FP_OPERAND_SIZES = ("B16", "B32", "B64")
FP_OS_VALUE = {n: OPERAND_SIZE[n] for n in FP_OPERAND_SIZES}
FP_OS_BY_VALUE = {v: k for k, v in FP_OS_VALUE.items()}

# opcode[26:25] -> operand_size name / reverse scalar_size derivation
_FMT_BITS_TO_OS = {0b10: "B16", 0b00: "B32", 0b01: "B64"}
_OS_TO_FMT_BITS = {"B16": 0b10, "B32": 0b00, "B64": 0b01}

# ---------------------------------------------------------------------------
# Per-pipe mapper translation tables: (function_id name, operand_size name)
#   -> (legacy eu_sel[4:0] one-hot, legacy func[19:0], legacy ready_stage[2:0])
# eu_sel[11:5] is always 0 for live scalar FP; inst_type/oper_size are derived
# from operand_size; imm0/vimm/vm_bit are raw ext_func passthrough.
# Rows absent from a pipe's table are dead on that decoder -> type_viol+zero.
# ---------------------------------------------------------------------------
P6_LEGACY_TABLE = {
    ("FADD", "B16"): (0x02, 0x21000, 0b001),  # fadd.h L760
    ("FADD", "B32"): (0x02, 0x29000, 0b001),  # fadd.s L510
    ("FADD", "B64"): (0x02, 0x31000, 0b001),  # fadd.d L630
    ("FSUB", "B16"): (0x02, 0x20800, 0b001),  # fsub.h L765
    ("FSUB", "B32"): (0x02, 0x28800, 0b001),  # fsub.s L515
    ("FSUB", "B64"): (0x02, 0x30800, 0b001),  # fsub.d L635
    ("FMUL", "B16"): (0x10, 0x40000, 0b001),  # fmul.h L505
    ("FMUL", "B32"): (0x10, 0x20000, 0b010),  # fmul.s L520
    ("FMUL", "B64"): (0x10, 0x10000, 0b010),  # fmul.d L640
    ("FDIV", "B16"): (0x08, 0x20001, 0b000),  # fdiv.h L810
    ("FDIV", "B32"): (0x08, 0x28001, 0b000),  # fdiv.s L525
    ("FDIV", "B64"): (0x08, 0x30001, 0b000),  # fdiv.d L645
    ("FSQRT", "B16"): (0x08, 0x20002, 0b000),  # fsqrt.h L815
    ("FSQRT", "B32"): (0x08, 0x28002, 0b000),  # fsqrt.s L530
    ("FSQRT", "B64"): (0x08, 0x30002, 0b000),  # fsqrt.d L650
    ("FSGNJ", "B16"): (0x01, 0x20041, 0b001),  # fsgnj.h L770
    ("FSGNJ", "B32"): (0x01, 0x28041, 0b001),  # fsgnj.s L535
    ("FSGNJ", "B64"): (0x01, 0x30041, 0b001),  # fsgnj.d L655
    ("FSGNJN", "B16"): (0x01, 0x20042, 0b001),  # fsgnjn.h L775
    ("FSGNJN", "B32"): (0x01, 0x28042, 0b001),  # fsgnjn.s L540
    ("FSGNJN", "B64"): (0x01, 0x30042, 0b001),  # fsgnjn.d L660
    ("FSGNJX", "B16"): (0x01, 0x20044, 0b001),  # fsgnjx.h L780
    ("FSGNJX", "B32"): (0x01, 0x28044, 0b001),  # fsgnjx.s L545
    ("FSGNJX", "B64"): (0x01, 0x30044, 0b001),  # fsgnjx.d L665
    ("FMIN", "B16"): (0x02, 0x20100, 0b001),  # fmin.h L785
    ("FMIN", "B32"): (0x02, 0x28100, 0b001),  # fmin.s L550
    ("FMIN", "B64"): (0x02, 0x30100, 0b001),  # fmin.d L670
    ("FMAX", "B16"): (0x02, 0x20200, 0b001),  # fmax.h L790
    ("FMAX", "B32"): (0x02, 0x28200, 0b001),  # fmax.s L555
    ("FMAX", "B64"): (0x02, 0x30200, 0b001),  # fmax.d L675
    ("FEQ", "B16"): (0x02, 0x20401, 0b001),  # feq.h L795
    ("FEQ", "B32"): (0x02, 0x28401, 0b001),  # feq.s L575
    ("FEQ", "B64"): (0x02, 0x30401, 0b001),  # pseudo feq.d L690
    ("FLT", "B16"): (0x02, 0x20402, 0b001),  # flt.h L800
    ("FLT", "B32"): (0x02, 0x28402, 0b001),  # flt.s L580
    ("FLT", "B64"): (0x02, 0x30402, 0b001),  # pseudo flt.d L695
    ("FLE", "B16"): (0x02, 0x20404, 0b001),  # fle.h L805
    ("FLE", "B32"): (0x02, 0x28404, 0b001),  # fle.s L585
    ("FLE", "B64"): (0x02, 0x30404, 0b001),  # pseudo fle.d L700
    ("FMV_X_F", "B16"): (0x01, 0x20024, 0b001),  # pseudo fmv.x.h L825
    ("FMV_X_F", "B32"): (0x01, 0x28024, 0b000),  # fmv.x.w L570
    ("FMV_X_F", "B64"): (0x01, 0x30024, 0b000),  # fmv.x.d L740
    ("FMV_F_X", "B16"): (0x01, 0x20021, 0b001),  # pseudo fmv.h.x L820
    ("FCLASS", "B16"): (0x01, 0x60000, 0b000),  # fclass.h L830
    ("FCLASS", "B32"): (0x01, 0x68000, 0b000),  # fclass.s L590
    ("FCLASS", "B64"): (0x01, 0x70000, 0b000),  # fclass.d L705
    ("FMADD", "B16"): (0x10, 0x40001, 0b010),  # fmadd.h L854
    ("FMADD", "B32"): (0x10, 0x20001, 0b100),  # fmadd.s L874
    ("FMADD", "B64"): (0x10, 0x10001, 0b100),  # fmadd.d L894
    ("FMSUB", "B16"): (0x10, 0x40003, 0b010),  # fmsub.h L859
    ("FMSUB", "B32"): (0x10, 0x20003, 0b100),  # fmsub.s L879
    ("FMSUB", "B64"): (0x10, 0x10003, 0b100),  # fmsub.d L899
    ("FNMSUB", "B16"): (0x10, 0x40007, 0b010),  # fnmsub.h L864
    ("FNMSUB", "B32"): (0x10, 0x20007, 0b100),  # fnmsub.s L884
    ("FNMSUB", "B64"): (0x10, 0x10007, 0b100),  # fnmsub.sd L904
    ("FNMADD", "B16"): (0x10, 0x40005, 0b010),  # fnmadd.h L869
    ("FNMADD", "B32"): (0x10, 0x20005, 0b100),  # fnmadd.s L889
    ("FNMADD", "B64"): (0x10, 0x10005, 0b100),  # fnmadd.d L909
}

P7_LEGACY_TABLE = {
    ("FADD", "B16"): (0x02, 0x21000, 0b001),  # fadd.h L838
    ("FADD", "B32"): (0x02, 0x29000, 0b001),  # fadd.s L518
    ("FADD", "B64"): (0x02, 0x31000, 0b001),  # fadd.d L638
    ("FSUB", "B16"): (0x02, 0x20800, 0b001),  # fsub.h L843
    ("FSUB", "B32"): (0x02, 0x28800, 0b001),  # fsub.s L523
    ("FSUB", "B64"): (0x02, 0x30800, 0b001),  # fsub.d L643
    ("FMUL", "B16"): (0x10, 0x40000, 0b001),  # fmul.h L513
    ("FMUL", "B32"): (0x10, 0x20000, 0b010),  # fmul.s L528
    ("FMUL", "B64"): (0x10, 0x10000, 0b010),  # fmul.d L648
    ("FSGNJ", "B16"): (0x01, 0x20041, 0b001),  # fsgnj.h L848
    ("FSGNJ", "B32"): (0x01, 0x28041, 0b001),  # fsgnj.s L543
    ("FSGNJ", "B64"): (0x01, 0x30041, 0b001),  # fsgnj.d L663
    ("FSGNJN", "B16"): (0x01, 0x20042, 0b001),  # fsgnjn.h L853
    ("FSGNJN", "B32"): (0x01, 0x28042, 0b001),  # fsgnjn.s L548
    ("FSGNJN", "B64"): (0x01, 0x30042, 0b001),  # fsgnjn.d L668
    ("FSGNJX", "B16"): (0x01, 0x20044, 0b001),  # fsgnjx.h L858
    ("FSGNJX", "B32"): (0x01, 0x28044, 0b001),  # fsgnjx.s L553
    ("FSGNJX", "B64"): (0x01, 0x30044, 0b001),  # fsgnjx.d L673
    ("FMIN", "B16"): (0x02, 0x20100, 0b001),  # fmin.h L863
    ("FMIN", "B32"): (0x02, 0x28100, 0b001),  # fmin.s L558
    ("FMIN", "B64"): (0x02, 0x30100, 0b001),  # fmin.d L678
    ("FMAX", "B16"): (0x02, 0x20200, 0b001),  # fmax.h L868
    ("FMAX", "B32"): (0x02, 0x28200, 0b001),  # fmax.s L563
    ("FMAX", "B64"): (0x02, 0x30200, 0b001),  # fmax.d L683
    ("FEQ", "B16"): (0x02, 0x20401, 0b001),  # feq.h L873
    ("FEQ", "B32"): (0x02, 0x28401, 0b001),  # feq.s L583
    ("FEQ", "B64"): (0x02, 0x30401, 0b001),  # pseudo feq.d L698
    ("FLT", "B16"): (0x02, 0x20402, 0b001),  # flt.h L878
    ("FLT", "B32"): (0x02, 0x28402, 0b001),  # flt.s L588
    ("FLT", "B64"): (0x02, 0x30402, 0b001),  # pseudo flt.d L703
    ("FLE", "B16"): (0x02, 0x20404, 0b001),  # fle.h L883
    ("FLE", "B32"): (0x02, 0x28404, 0b001),  # fle.s L593
    ("FLE", "B64"): (0x02, 0x30404, 0b001),  # pseudo fle.d L708
    ("FMV_X_F", "B16"): (0x01, 0x20024, 0b001),  # pseudo fmv.x.h L778
    ("FMV_X_F", "B32"): (0x01, 0x28024, 0b000),  # fmv.x.w L578
    ("FMV_X_F", "B64"): (0x01, 0x30024, 0b000),  # fmv.x.d L748
    ("FMV_F_X", "B16"): (0x01, 0x20021, 0b001),  # pseudo fmv.h.x L793
    ("FMV_F_X", "B32"): (0x01, 0x28021, 0b000),  # fmv.w.x L613
    ("FMV_F_X", "B64"): (0x01, 0x30021, 0b001),  # fmv.d.x L763
    ("FCLASS", "B16"): (0x01, 0x60000, 0b000),  # fclass.h L888
    ("FCLASS", "B32"): (0x01, 0x68000, 0b000),  # fclass.s L598
    ("FCLASS", "B64"): (0x01, 0x70000, 0b000),  # fclass.d L713
    ("FMADD", "B16"): (0x10, 0x40001, 0b010),  # fmadd.h L913
    ("FMADD", "B32"): (0x10, 0x20001, 0b100),  # fmadd.s L933
    ("FMADD", "B64"): (0x10, 0x10001, 0b100),  # fmadd.d L953
    ("FMSUB", "B16"): (0x10, 0x40003, 0b010),  # fmsub.h L918
    ("FMSUB", "B32"): (0x10, 0x20003, 0b100),  # fmsub.s L938
    ("FMSUB", "B64"): (0x10, 0x10003, 0b100),  # fmsub.d L958
    ("FNMSUB", "B16"): (0x10, 0x40007, 0b010),  # fnmsub.h L923
    ("FNMSUB", "B32"): (0x10, 0x20007, 0b100),  # fnmsub.s L943
    ("FNMSUB", "B64"): (0x10, 0x10007, 0b100),  # fnmsub.sd L963
    ("FNMADD", "B16"): (0x10, 0x40005, 0b010),  # fnmadd.h L928
    ("FNMADD", "B32"): (0x10, 0x20005, 0b100),  # fnmadd.s L948
    ("FNMADD", "B64"): (0x10, 0x10005, 0b100),  # fnmadd.d L968
    ("FCVT_W", "B16"): (0x04, 0x2408A, 0b001),  # pseudo fcvt.w.h L768
    ("FCVT_W", "B32"): (0x04, 0x2808A, 0b001),  # pseudo_fcvt.w.s L568
    ("FCVT_W", "B64"): (0x04, 0x2A08A, 0b001),  # pseudo fcvt.w.d L718
    ("FCVT_WU", "B16"): (0x04, 0x24082, 0b001),  # pseudo fcvt.wu.h L773
    ("FCVT_WU", "B32"): (0x04, 0x28082, 0b001),  # pseudo_fcvt.wu.s L573
    ("FCVT_WU", "B64"): (0x04, 0x2A082, 0b001),  # pseudo fcvt.wu.d L723
    ("FCVT_L", "B16"): (0x04, 0x2608A, 0b001),  # pseudo fcvt.l.h L818
    ("FCVT_L", "B32"): (0x04, 0x2C08A, 0b001),  # pseudo fcvt.l.s L618
    ("FCVT_L", "B64"): (0x04, 0x3008A, 0b001),  # pseudo fcvt.l.d L738
    ("FCVT_LU", "B16"): (0x04, 0x26082, 0b001),  # pseudo fcvt.lu.h L823
    ("FCVT_LU", "B32"): (0x04, 0x2C082, 0b001),  # pseudo fcvt.lu.s L623
    ("FCVT_LU", "B64"): (0x04, 0x30082, 0b001),  # pseudo fcvt.lu.d L743
    ("FCVT_F_W", "B16"): (0x04, 0x22285, 0b001),  # pseudo fcvt.h.w L783
    ("FCVT_F_W", "B32"): (0x04, 0x28285, 0b001),  # pseudo_fcvt.s.w L603
    ("FCVT_F_W", "B64"): (0x04, 0x2C285, 0b001),  # pseudo fcvt.d.w L728
    ("FCVT_F_WU", "B16"): (0x04, 0x22284, 0b001),  # pseudo fcvt.h.wu L788
    ("FCVT_F_WU", "B32"): (0x04, 0x28284, 0b001),  # pseudo_fcvt.s.wu L608
    ("FCVT_F_WU", "B64"): (0x04, 0x2C284, 0b001),  # pseudo fcvt.d.wu L733
    ("FCVT_F_L", "B16"): (0x04, 0x36085, 0b001),  # pseudo fcvt.h.l L808
    ("FCVT_F_L", "B32"): (0x04, 0x2A285, 0b001),  # pseudo fcvt.s.l L628
    ("FCVT_F_L", "B64"): (0x04, 0x30285, 0b001),  # pseudo fcvt.d.l L753
    ("FCVT_F_LU", "B16"): (0x04, 0x36084, 0b001),  # pseudo fcvt.h.lu L813
    ("FCVT_F_LU", "B32"): (0x04, 0x2A284, 0b001),  # pseudo fcvt.s.lu L633
    ("FCVT_F_LU", "B64"): (0x04, 0x30284, 0b001),  # pseudo fcvt.d.lu L758
    ("FCVT_S_D", "B32"): (0x04, 0x2A086, 0b001),  # fcvt.s.d L688
    ("FCVT_D_S", "B64"): (0x04, 0x2C086, 0b001),  # fcvt.d.s L693
    ("FCVT_S_H", "B32"): (0x04, 0x24086, 0b001),  # pseudo fcvt.s.h L798
    ("FCVT_H_S", "B16"): (0x04, 0x22086, 0b001),  # pseudo fcvt.h.s L803
    ("FCVT_D_H", "B64"): (0x04, 0x26086, 0b001),  # pseudo fcvt.d.h L828
    ("FCVT_H_D", "B16"): (0x04, 0x36086, 0b001),  # pseudo fcvt.h.d L833
}

P6_LIVE_KEYS = frozenset(P6_LEGACY_TABLE)
P7_LIVE_KEYS = frozenset(P7_LEGACY_TABLE)
FP_LIVE_KEYS = P6_LIVE_KEYS | P7_LIVE_KEYS  # 90 distinct decoder rows

# ---------------------------------------------------------------------------
# Canonical FP sideband helpers / adapter-side decode
# ---------------------------------------------------------------------------
def fp_pack_ext_func(imm0, vimm, vm_bit):
    """Pack FP raw sideband into ext_func[15:0] (bits [8:0], [15:9]=0)."""
    return (((imm0 & 0x7) << FP_EXT_FUNC_BITS["IMM0_LSB"]) |
            ((vimm & 0x1F) << FP_EXT_FUNC_BITS["VIMM_LSB"]) |
            ((vm_bit & 0x1) << FP_EXT_FUNC_BITS["VM_BIT"]))


def fp_unpack_ext_func(ext_func):
    """Extract (imm0, vimm, vm_bit) from FP ext_func[15:0]."""
    return (
        (ext_func >> FP_EXT_FUNC_BITS["IMM0_LSB"]) & 0x7,
        (ext_func >> FP_EXT_FUNC_BITS["VIMM_LSB"]) & 0x1F,
        (ext_func >> FP_EXT_FUNC_BITS["VM_BIT"]) & 0x1,
    )


def fp_ext_func_reserved(ext_func):
    return (ext_func >> FP_EXT_FUNC_BITS["RESERVED_LSB"]) & 0x7F


def _fp_op_semantic(op):
    """Classify a legal (adapter-gated) OP-FP/FMA opcode to (fn name, os name).

    Uses the exact decoder row-selection fields (no T-Head microcode): for
    OP-FP {op[31:25], op[21:20], op[13:12]}; for FMA {op[26:25], op[3:2]}.
    Returns (None, None) if the opcode is not a live scalar row.
    """
    low7 = op & 0x7F
    fmt = (op >> 25) & 0x3
    os_name = _FMT_BITS_TO_OS.get(fmt)
    if os_name is None:
        return None, None
    if low7 == 0x53:
        f5 = (op >> 27) & 0x1F
        b = (op >> 20) & 0x3      # op[21:20]
        c = (op >> 12) & 0x3      # op[13:12]
        if f5 == 0b00000: fn = "FADD"
        elif f5 == 0b00001: fn = "FSUB"
        elif f5 == 0b00010: fn = "FMUL"
        elif f5 == 0b00011: fn = "FDIV"
        elif f5 == 0b01011:
            fn = "FSQRT" if b == 0 else None
        elif f5 == 0b00100:
            fn = {0: "FSGNJ", 1: "FSGNJN", 2: "FSGNJX"}.get(c)
        elif f5 == 0b00101:
            fn = {0: "FMIN", 1: "FMAX"}.get(c)
        elif f5 == 0b10100:
            fn = {2: "FEQ", 1: "FLT", 0: "FLE"}.get(c)
        elif f5 == 0b11100:
            fn = {0: "FMV_X_F", 1: "FCLASS"}.get(c) if b == 0 else None
        elif f5 == 0b11110:
            fn = "FMV_F_X" if (b == 0 and c == 0) else None
        elif f5 == 0b11000:
            fn = {0: "FCVT_W", 1: "FCVT_WU", 2: "FCVT_L", 3: "FCVT_LU"}.get(b)
        elif f5 == 0b11010:
            fn = {0: "FCVT_F_W", 1: "FCVT_F_WU", 2: "FCVT_F_L", 3: "FCVT_F_LU"}.get(b)
        elif f5 == 0b01000:
            fn = {
                (0b00, 0b01): "FCVT_S_D", (0b01, 0b00): "FCVT_D_S",
                (0b00, 0b10): "FCVT_S_H", (0b10, 0b00): "FCVT_H_S",
                (0b01, 0b10): "FCVT_D_H", (0b10, 0b01): "FCVT_H_D",
            }.get((fmt, b))
        else:
            fn = None
        return fn, os_name
    # FMA R4 opcodes: 0x43/0x47/0x4B/0x4F
    if low7 in (0x43, 0x47, 0x4B, 0x4F):
        variant = (op >> 2) & 0x3
        fn = {0: "FMADD", 1: "FMSUB", 2: "FNMSUB", 3: "FNMADD"}[variant]
        return fn, os_name
    return None, None


def fp_canonical_payload_fields(op):
    """Adapter-side canonical fields (P2DX) for a legal scalar-FP opcode.

    Returns None if the opcode is not a live scalar FP row. Legality gating
    (fs/frm/encoding validity) stays in the adapter, exactly as today.
    """
    fn, os_name = _fp_op_semantic(op)
    if fn is None or os_name is None:
        return None
    ext = fp_pack_ext_func(
        imm0=(op >> 12) & 0x7,       # raw opcode[14:12]
        vimm=(op >> 15) & 0x1F,      # raw opcode[19:15]
        vm_bit=(op >> 25) & 0x1,     # raw opcode[25]
    )
    return {
        "op_class": OP_CLASS["FP"],
        "function_id": FP_FN_VALUE[fn],
        "ext_func": ext,
        "operand_size": FP_OS_VALUE[os_name],
        "result_mode": RESULT_MODE["NONE"],
        "imm": 0,
        "imm_kind": IMM_KIND["NONE"],
        "pc_src": 0,
        "attributes": 0,
    }


def fp_golden_canonical(op):
    """Golden-facing view of the same row table (names + raw values)."""
    fn, os_name = _fp_op_semantic(op)
    if fn is None or os_name is None:
        return None
    return {
        "op_class": "FP", "op_class_value": OP_CLASS["FP"],
        "function_id": fn, "function_id_value": FP_FN_VALUE[fn],
        "operand_size": os_name, "operand_size_value": FP_OS_VALUE[os_name],
        "imm0": (op >> 12) & 0x7, "vimm": (op >> 15) & 0x1F,
        "vm_bit": (op >> 25) & 0x1,
    }


def pack_p2d(fields):
    """Pack field dict into the frozen 84-bit P2BX/P2DX bit vector."""
    assert PIPE2B_EXEC_WIDTH == 84, "P2BX layout width changed"
    word = 0
    for name, (off, w) in PIPE2B_EXEC_LAYOUT.items():
        val = int(fields.get(name, 0))
        assert 0 <= val < (1 << w), (name, val)
        word |= val << off
    assert word < (1 << PIPE2B_EXEC_WIDTH)
    return word


def unpack_p2d(word):
    return {name: (word >> off) & ((1 << w) - 1)
            for name, (off, w) in PIPE2B_EXEC_LAYOUT.items()}


# ---------------------------------------------------------------------------
# Mapper-side translation: P2DX payload + vsew[1:0] -> legacy 8-way outputs
# ---------------------------------------------------------------------------
def _safe_zero_outputs():
    return {"eu_sel": 0, "func": 0, "imm0": 0, "inst_type": 0,
            "oper_size": 0, "ready_stage": 0, "vimm": 0, "vm_bit": 0,
            "type_viol": 1}


def _map_payload(fields, table, vsew=0):
    """Per-pipe mapper model. vsew[1:0] is a frozen live port but is not read
    by the live scalar-FP rows (outputs are vsew-invariant); it is accepted so
    the port behaviour matches the frozen p6map/p7map interface."""
    del vsew
    # explicit legal-class predicate (op_class=FP + (fn,operand_size) live row)
    if int(fields.get("op_class", 0)) != OP_CLASS["FP"]:
        return _safe_zero_outputs()
    fn_name = FP_FN_BY_VALUE.get(int(fields.get("function_id", 0)))
    os_name = FP_OS_BY_VALUE.get(int(fields.get("operand_size", 0)))
    if fn_name is None or os_name is None:
        return _safe_zero_outputs()
    row = table.get((fn_name, os_name))
    if row is None:
        return _safe_zero_outputs()
    eu5, func, rs = row
    ext = int(fields.get("ext_func", 0)) & 0xFFFF
    imm0 = (ext >> FP_EXT_FUNC_BITS["IMM0_LSB"]) & 0x7
    vimm = (ext >> FP_EXT_FUNC_BITS["VIMM_LSB"]) & 0x1F
    vm_bit = (ext >> FP_EXT_FUNC_BITS["VM_BIT"]) & 0x1
    scalar_size = FP_OPERAND_SIZE_TO_SCALAR_SIZE[os_name]
    inst_type = scalar_size  # {3'b0, scalar_size}
    return {
        "eu_sel": eu5,              # [11:5] hard 0 for live scalar FP
        "func": func,
        "imm0": imm0,
        "inst_type": inst_type,
        "oper_size": scalar_size,
        "ready_stage": rs,
        "vimm": vimm,
        "vm_bit": vm_bit,
        "type_viol": 0,
    }


def p6map(p2dx_word, vsew=0):
    return _map_payload(unpack_p2d(p2dx_word), P6_LEGACY_TABLE, vsew)


def p7map(p2dx_word, vsew=0):
    return _map_payload(unpack_p2d(p2dx_word), P7_LEGACY_TABLE, vsew)


# ---------------------------------------------------------------------------
# Exhaustive self-check against decoder RTL (not sampling)
# ---------------------------------------------------------------------------
def _parse_consts(txt):
    consts = {}
    for m in re.finditer(r"^\s*parameter\s+(\w+)\s*=\s*20'b([01_]+)\s*;", txt, re.M):
        consts[m.group(1)] = int(m.group(2).replace("_", ""), 2)
    return consts


def _parse_casez(txt, key, patlen):
    idx = txt.find("casez({" + key)
    start = txt.rfind("always", 0, idx)
    end = txt.find("endcase", idx)
    block = txt[start:end]
    base_line = txt[:start].count("\n") + 1
    clauses, cur = [], None
    for i, raw in enumerate(block.splitlines()):
        s = raw.strip()
        if not s or s.startswith("//"):
            continue
        m = re.match(r"(\d+)'b([01?]+)\s*:\s*begin\s*//\s*(.*)", s)
        if m:
            width, pat, comment = m.groups()
            if int(width) != patlen or len(pat) != patlen:
                cur = None
                continue
            cur = {"pat": pat, "comment": comment.strip(),
                   "line": base_line + i, "eu": None, "func": None, "rs": None}
            clauses.append(cur)
            continue
        if cur is None:
            continue
        if s.startswith("end"):
            cur = None
            continue
        me = re.search(r"eu_sel\[EU_WIDTH-1:0\]\s*=\s*(?:(\{[^}]*\})|(\w+))", s)
        if me:
            cur["eu"] = me.group(2) or "FSPU"
        mf = re.search(r"func\[FUNC_WIDTH-1:0\]\s*=\s*(.*?);", s)
        if mf:
            ids = re.findall(r"\b[A-Z][A-Z0-9_]*\b", mf.group(1))
            cur["func"] = ids[-1] if ids else mf.group(1)
        mr = re.search(r"ready_stage\[READY_WIDTH-1:0\]\s*=\s*(.*?);", s)
        if mr:
            m3 = re.search(r"3'b([01]+)", mr.group(1))
            cur["rs"] = int(m3.group(1), 2) if m3 else mr.group(1)
    return clauses


def _pat_to_key_nonfma(pat):
    """Map decoder 11-bit row pattern to (fn, os) independent of RTL consts."""
    f5, fmt, b, c = pat[0:5], pat[5:7], pat[7:9], pat[9:11]
    os_name = FP_FMT_TO_OPERAND_SIZE.get(fmt)
    if f5 == "00000": fn = "FADD"
    elif f5 == "00001": fn = "FSUB"
    elif f5 == "00010": fn = "FMUL"
    elif f5 == "00011": fn = "FDIV"
    elif f5 == "01011": fn = "FSQRT" if b == "00" else None
    elif f5 == "00100": fn = {"00": "FSGNJ", "01": "FSGNJN", "10": "FSGNJX"}.get(c)
    elif f5 == "00101": fn = {"00": "FMIN", "01": "FMAX"}.get(c)
    elif f5 == "10100": fn = {"10": "FEQ", "01": "FLT", "00": "FLE"}.get(c)
    elif f5 == "11100":
        fn = {"00": "FMV_X_F", "01": "FCLASS"}.get(c) if b == "00" else None
    elif f5 == "11110": fn = "FMV_F_X" if (b == "00" and c == "00") else None
    elif f5 == "11000":
        fn = {"00": "FCVT_W", "01": "FCVT_WU", "10": "FCVT_L", "11": "FCVT_LU"}.get(b)
    elif f5 == "11010":
        fn = {"00": "FCVT_F_W", "01": "FCVT_F_WU",
              "10": "FCVT_F_L", "11": "FCVT_F_LU"}.get(b)
    elif f5 == "01000":
        fn = {("00", "01"): "FCVT_S_D", ("01", "00"): "FCVT_D_S",
              ("00", "10"): "FCVT_S_H", ("10", "00"): "FCVT_H_S",
              ("01", "10"): "FCVT_D_H", ("10", "01"): "FCVT_H_D"}.get((fmt, b))
    else:
        fn = None
    return fn, os_name


def _pat_to_key_fma(pat):
    fmt, var = pat[0:2], pat[2:4]
    os_name = FP_FMT_TO_OPERAND_SIZE.get(fmt)
    fn = {"00": "FMADD", "01": "FMSUB", "10": "FNMSUB", "11": "FNMADD"}[var]
    return fn, os_name


def _parse_decoder_rows(path):
    txt = open(path).read()
    consts = _parse_consts(txt)
    eu_map = {"FSPU": 0x01, "FADD": 0x02, "FCNVT": 0x04,
              "FDSU": 0x08, "FMAU": 0x10}
    rows = []
    for kind, key, plen in (
            ("nonfma", "decd_op[31:25],decd_op[21:20],decd_op[13:12]", 11),
            ("fma", "decd_op[26:25],decd_op[3:2]", 4)):
        for r in _parse_casez(txt, key, plen):
            if kind == "nonfma":
                fn, os_name = _pat_to_key_nonfma(r["pat"])
            else:
                fn, os_name = _pat_to_key_fma(r["pat"])
            rows.append({
                "kind": kind, "pat": r["pat"], "line": r["line"],
                "comment": r["comment"], "fn": fn, "os": os_name,
                "eu": eu_map[r["eu"]], "func": consts[r["func"]],
                "rs": r["rs"],
            })
    return rows


def _parse_adapter_patterns(root):
    txt = open(os.path.join(
        root, "core/rtl/ct_idu_uop_rv64.v")).read()
    m0 = re.search(r"function fp0_legal.*?endfunction", txt, re.S).group(0)
    p0 = [m.group(1) for m in re.finditer(
        r"15'b([01?]+)\s*:\s*fp0_legal\s*=\s*1'b1", m0)]
    m1 = re.search(r"function fp1_legal.*?endfunction", txt, re.S).group(0)
    p1 = [m.group(1) for m in re.finditer(
        r"5'b([01?]+)\s*:\s*fp1_legal\s*=\s*1'b1", m1)]
    return p0, p1


def _build_op_from_fp0(pat):
    op = 0
    op |= int(pat[0:7].replace("?", "0"), 2) << 25
    op |= int(pat[7:12].replace("?", "0"), 2) << 20
    op |= int(pat[12:15].replace("?", "0"), 2) << 12
    op |= 0x53
    return op


def _build_op_from_fp1(pat):
    fmt = int(pat[0:2].replace("?", "0"), 2)
    rest = pat[2:5].replace("?", "0")
    assert rest[0] == "0"  # op[4] = 0 for FMA R4
    variant = ((int(rest[1]) << 1) | int(rest[2])) & 0x3
    op = (fmt << 25) | ((0x43 | (variant << 2)))
    return op


def selfcheck(root=None):
    if root is None:
        root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
    dec6 = os.path.join(root, "C910_RTL_FACTORY/gen_rtl/idu/rtl/"
                              "ct_idu_rf_pipe6_decd.v")
    dec7 = os.path.join(root, "C910_RTL_FACTORY/gen_rtl/idu/rtl/"
                              "ct_idu_rf_pipe7_decd.v")
    errors = []

    # 1. RTL live rows <-> per-pipe tables (exhaustive parse, not sampling)
    stats = {}
    for pipe, path, table in ((6, dec6, P6_LEGACY_TABLE),
                              (7, dec7, P7_LEGACY_TABLE)):
        rows = _parse_decoder_rows(path)
        stats[pipe] = len(rows)
        seen = {}
        for r in rows:
            if r["fn"] is None or r["os"] is None:
                errors.append(f"pipe{pipe} L{r['line']} unmapped pattern "
                              f"{r['pat']} ({r['comment']})")
                continue
            key = (r["fn"], r["os"])
            if key in seen and seen[key] != (r["eu"], r["func"], r["rs"]):
                errors.append(f"pipe{pipe} inconsistent duplicate {key}")
            seen[key] = (r["eu"], r["func"], r["rs"])
        if set(seen) != set(table):
            errors.append(f"pipe{pipe} table mismatch: rtl-only="
                          f"{sorted(set(seen) - set(table))}, "
                          f"table-only={sorted(set(table) - set(seen))}")
        for k, v in seen.items():
            if table.get(k) != v:
                errors.append(f"pipe{pipe} {k}: rtl={v} table={table.get(k)}")

    # 2. Adapter legality patterns <-> union live keys (classification check)
    p0, p1 = _parse_adapter_patterns(root)
    classified = set()
    for pat in p0:
        op = _build_op_from_fp0(pat)
        f = fp_canonical_payload_fields(op)
        if f is None:
            errors.append(f"fp0 legal pattern {pat} not classified")
            continue
        fn = FP_FN_BY_VALUE[f["function_id"]]
        os_name = FP_OS_BY_VALUE[f["operand_size"]]
        classified.add((fn, os_name))
    for pat in p1:
        op = _build_op_from_fp1(pat)
        f = fp_canonical_payload_fields(op)
        if f is None:
            errors.append(f"fp1 legal pattern {pat} not classified")
            continue
        fn = FP_FN_BY_VALUE[f["function_id"]]
        os_name = FP_OS_BY_VALUE[f["operand_size"]]
        classified.add((fn, os_name))
    if (len(p0) + len(p1)) != len(FP_LIVE_KEYS):
        errors.append(f"adapter patterns {len(p0)}+{len(p1)} != live keys "
                      f"{len(FP_LIVE_KEYS)}")
    if classified != set(FP_LIVE_KEYS):
        errors.append(f"adapter classification mismatch: "
                      f"extra={sorted(classified - FP_LIVE_KEYS)}, "
                      f"missing={sorted(FP_LIVE_KEYS - classified)}")

    # 3. function_id collision-free within FP and vs other same-namespace FN
    #    entries.  CMP_TEST/CMP=0x60 (contract §6.7/§6.13) intentionally reuses
    #    the 8-bit value of FP FMIN=0x60 under a different op_class; op_class
    #    is the discriminator, so CMP is excluded from this FP-vs-other check.
    fp_vals = list(FP_FN_VALUE.values())
    if len(set(fp_vals)) != len(fp_vals):
        errors.append("FP function_id values not unique")
    other_vals = {v: k for k, v in FN.items()
                  if k not in FP_FN_NAMES and k != "CMP"}
    for n, v in FP_FN_VALUE.items():
        if v in other_vals:
            errors.append(f"FP fn {n} value 0x{v:02X} collides with "
                          f"{other_vals[v]}")

    # 4. Width guard: every live row packs inside frozen 84-bit P2DX layout.
    #    uISA v0.3 (§6.4) RV64 default logical_uop_t width is 170 bit
    #    (attributes 12->16 + fault_slot appended); P2BX stays 84 bit.
    max_bitlen = 0
    fixed_width = PIPE2B_EXEC_WIDTH
    if fixed_width != 84:
        errors.append(f"PIPE2B_EXEC_WIDTH={fixed_width} != 84")
    if LUOP_WIDTH != 170:
        errors.append(f"LUOP_WIDTH={LUOP_WIDTH} != 170")
    for fn, os_name in sorted(FP_LIVE_KEYS):
        fields = fp_canonical_payload_fields(
            fp_representative_opcode(fn, os_name))
        if fields is None:
            errors.append(f"representative opcode failed for {(fn, os_name)}")
            continue
        word = pack_p2d(fields)
        if word >= (1 << 84):
            errors.append(f"84-bit overflow for {(fn, os_name)}")
        max_bitlen = max(max_bitlen, word.bit_length())

    # 5. Mapper round-trip on representatives for both pipes
    for fn, os_name in sorted(FP_LIVE_KEYS):
        op = fp_representative_opcode(fn, os_name)
        fields = fp_canonical_payload_fields(op)
        word = pack_p2d(fields)
        for pipe, table in ((6, P6_LEGACY_TABLE), (7, P7_LEGACY_TABLE)):
            out = (p6map if pipe == 6 else p7map)(word, vsew=0)
            if (fn, os_name) in table:
                eu, func, rs = table[(fn, os_name)]
                exp = {
                    "eu_sel": eu, "func": func,
                    "imm0": (op >> 12) & 7,
                    "inst_type": FP_OPERAND_SIZE_TO_SCALAR_SIZE[os_name],
                    "oper_size": FP_OPERAND_SIZE_TO_SCALAR_SIZE[os_name],
                    "ready_stage": rs,
                    "vimm": (op >> 15) & 0x1F,
                    "vm_bit": (op >> 25) & 1, "type_viol": 0,
                }
            else:
                exp = _safe_zero_outputs()
            if out != exp:
                errors.append(f"map pipe{pipe} {(fn, os_name)} got={out} "
                              f"exp={exp}")

    if errors:
        print("UISA_P2D_SELFCHECK FAIL")
        for e in errors:
            print("  ERROR:", e)
        return 1
    print("UISA_P2D_SELFCHECK PASS "
          f"pipe6_rows={stats[6]} pipe7_rows={stats[7]} "
          f"pipe_row_instances={stats[6] + stats[7]} "
          f"union_rows={len(FP_LIVE_KEYS)} ops={len(FP_FN_VALUE)} "
          f"adapter_patterns={len(p0) + len(p1)} "
          f"fn_collisions=0 payload_width={fixed_width} "
          f"max_used_bitlen={max_bitlen} luop_width={LUOP_WIDTH}")
    return 0


def fp_representative_opcode(fn, os_name):
    """Construct a legal (adapter-gated) representative opcode for a live row."""
    fmt = _OS_TO_FMT_BITS[os_name]
    if fn in ("FMADD", "FMSUB", "FNMSUB", "FNMADD"):
        variant = {"FMADD": 0, "FMSUB": 1, "FNMSUB": 2, "FNMADD": 3}[fn]
        return (fmt << 25) | (0x43 | (variant << 2))
    # OP-FP rows: build from fn + fmt + required b/c selector.
    op = (fmt << 25) | 0x53
    # default legal-ish raw fields (rm=0, vimm/rs1=5, vm_bit from fmt)
    op |= (5 << 15)
    if fn == "FADD": f5, b, c = 0b00000, 0, 0
    elif fn == "FSUB": f5, b, c = 0b00001, 0, 0
    elif fn == "FMUL": f5, b, c = 0b00010, 0, 0
    elif fn == "FDIV": f5, b, c = 0b00011, 0, 0
    elif fn == "FSQRT": f5, b, c = 0b01011, 0, 0
    elif fn == "FSGNJ": f5, b, c = 0b00100, 0, 0
    elif fn == "FSGNJN": f5, b, c = 0b00100, 0, 1
    elif fn == "FSGNJX": f5, b, c = 0b00100, 0, 2
    elif fn == "FMIN": f5, b, c = 0b00101, 0, 0
    elif fn == "FMAX": f5, b, c = 0b00101, 0, 1
    elif fn == "FEQ": f5, b, c = 0b10100, 0, 2
    elif fn == "FLT": f5, b, c = 0b10100, 0, 1
    elif fn == "FLE": f5, b, c = 0b10100, 0, 0
    elif fn == "FMV_X_F": f5, b, c = 0b11100, 0, 0
    elif fn == "FCLASS": f5, b, c = 0b11100, 0, 1
    elif fn == "FMV_F_X": f5, b, c = 0b11110, 0, 0
    elif fn in ("FCVT_W", "FCVT_WU", "FCVT_L", "FCVT_LU"):
        f5 = 0b11000
        b = {"FCVT_W": 0, "FCVT_WU": 1, "FCVT_L": 2, "FCVT_LU": 3}[fn]
        c = 0
    elif fn in ("FCVT_F_W", "FCVT_F_WU", "FCVT_F_L", "FCVT_F_LU"):
        f5 = 0b11010
        b = {"FCVT_F_W": 0, "FCVT_F_WU": 1,
             "FCVT_F_L": 2, "FCVT_F_LU": 3}[fn]
        c = 0
    elif fn in ("FCVT_S_D", "FCVT_D_S", "FCVT_S_H", "FCVT_H_S",
                "FCVT_D_H", "FCVT_H_D"):
        f5 = 0b01000
        # (fmt for this fn, b selector)
        fbm = {
            "FCVT_S_D": (0b00, 0b01), "FCVT_D_S": (0b01, 0b00),
            "FCVT_S_H": (0b00, 0b10), "FCVT_H_S": (0b10, 0b00),
            "FCVT_D_H": (0b01, 0b10), "FCVT_H_D": (0b10, 0b01),
        }[fn]
        assert fmt == fbm[0]
        b, c = fbm[1], 0
    else:
        raise ValueError(fn)
    op |= (f5 << 27) | (b << 20) | (c << 12)
    return op


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        sys.exit(selfcheck())
    print("usage: uisa_fp_adapter.py --selfcheck")
