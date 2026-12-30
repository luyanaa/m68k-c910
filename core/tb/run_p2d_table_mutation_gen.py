#!/usr/bin/env python3
"""Generate mutation-test artifacts for Pass 2d mapper table entries.

Produces (under --out dir, default /tmp/opencode/p2d/tmut):
  * ct_idu_uop_p6map_tmut.v / ct_idu_uop_p7map_tmut.v : copies of the generated
    mappers with extra testbench-only inputs mut_idx[6:0]/mut_field[1:0] that
    flip one table entry field (eu_sel / func / ready_stage) at runtime;
  * tmut_p6.hex / tmut_p7.hex : vector per live row (opcode + canonical payload
    + row index) for driving the mapper/legacy/detector chain.

Every table entry field (58x3 pipe6 + 84x3 pipe7) is mutated and must be
caught by the detector as an error item relative to the legacy decoder.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "generator"))
import uisa_spec as S  # noqa: E402
import uisa_fp_adapter as A  # noqa: E402


def sorted_rows(table):
    return sorted(table, key=lambda k: (A.FP_FN_VALUE[k[0]], A.FP_OS_VALUE[k[1]]))


def _scalar_size(os_name):
    return S.FP_OPERAND_SIZE_TO_SCALAR_SIZE[os_name]


def emit_tmut_mapper(pipe, table):
    rows = sorted_rows(table)
    modname = "ct_idu_uop_p%dmap_tmut" % pipe
    L = []
    L.append("// GENERATED TESTBENCH-ONLY MUTANT COPY of ct_idu_uop_p%dmap." % pipe)
    L.append("// Extra inputs mut_idx/mut_field flip one table-entry field.")
    L.append("`include \"uisa_defs.v\"")
    L.append("")
    L.append("module %s(" % modname)
    L.append("  input  [83:0] p2bx,")
    L.append("  input  [1:0]  vsew,")
    L.append("  input  [6:0]  mut_idx,")
    L.append("  input  [1:0]  mut_field,")
    L.append("  output [11:0] eu_sel,")
    L.append("  output [19:0] func,")
    L.append("  output [2:0]  imm0,")
    L.append("  output [5:0]  inst_type,")
    L.append("  output [2:0]  oper_size,")
    L.append("  output [2:0]  ready_stage,")
    L.append("  output [4:0]  vimm,")
    L.append("  output        vm_bit,")
    L.append("  output        type_viol")
    L.append(");")
    L.append("wire [4:0]  oc    = p2bx[`UISA_P2B_OP_CLASS];")
    L.append("wire [7:0]  fn    = p2bx[`UISA_P2B_FUNCTION_ID];")
    L.append("wire [15:0] extf  = p2bx[`UISA_P2B_EXT_FUNC];")
    L.append("wire [3:0]  opsz  = p2bx[`UISA_P2B_OPERAND_SIZE];")
    L.append("reg [11:0] eu_sel_r;")
    L.append("reg [19:0] func_r;")
    L.append("reg [2:0]  imm0_r;")
    L.append("reg [5:0]  inst_type_r;")
    L.append("reg [2:0]  oper_size_r;")
    L.append("reg [2:0]  ready_stage_r;")
    L.append("reg [4:0]  vimm_r;")
    L.append("reg        vm_bit_r;")
    L.append("reg        tviol_r;")
    L.append("always @* begin")
    L.append("  eu_sel_r      = 12'b0;")
    L.append("  func_r        = 20'b0;")
    L.append("  imm0_r        = 3'b0;")
    L.append("  inst_type_r   = 6'b0;")
    L.append("  oper_size_r   = 3'b0;")
    L.append("  ready_stage_r = 3'b0;")
    L.append("  vimm_r        = 5'b0;")
    L.append("  vm_bit_r      = 1'b0;")
    L.append("  tviol_r       = 1'b1;")
    L.append("  if (oc == `UISA_OC_FP) begin")
    L.append("    case ({fn, opsz})")
    for key in rows:
        fn_name, os_name = key
        eu5, func, rs = table[key]
        keybits = (A.FP_FN_VALUE[fn_name] << 4) | A.FP_OS_VALUE[os_name]
        ss = _scalar_size(os_name)
        L.append("      12'h%03x: begin // %s %s" % (keybits, fn_name, os_name))
        L.append("        tviol_r       = 1'b0;")
        L.append("        eu_sel_r      = 12'h%03x;" % eu5)
        L.append("        func_r        = 20'h%05x;" % func)
        L.append("        ready_stage_r = 3'b%s;" % format(rs, "03b"))
        L.append("        imm0_r        = extf[2:0];")
        L.append("        vimm_r        = extf[7:3];")
        L.append("        vm_bit_r      = extf[8];")
        L.append("        inst_type_r   = 6'b000%s;" % format(ss, "03b"))
        L.append("        oper_size_r   = 3'b%s;" % format(ss, "03b"))
        L.append("      end")
    L.append("      default: ;")
    L.append("    endcase")
    L.append("  end")
    L.append("  // testbench-only table-entry mutation (mut_field: 0=eu,1=func,2=rs)")
    L.append("  case (mut_idx)")
    for idx, key in enumerate(rows):
        fn_name, os_name = key
        eu5, func, rs = table[key]
        alt_eu = 0x02 if eu5 == 0x01 else 0x01
        L.append("    7'd%d: begin" % idx)
        L.append("      if (mut_field == 2'd0) eu_sel_r = 12'h%03x;" % alt_eu)
        L.append("      else if (mut_field == 2'd1) func_r = 20'h%05x;" % (func ^ 1))
        L.append("      else if (mut_field == 2'd2) ready_stage_r = 3'b%s;" %
                 format(rs ^ 1, "03b"))
        L.append("    end")
    L.append("    default: ;")
    L.append("  endcase")
    L.append("end")
    L.append("assign eu_sel      = eu_sel_r;")
    L.append("assign func        = func_r;")
    L.append("assign imm0        = imm0_r;")
    L.append("assign inst_type   = inst_type_r;")
    L.append("assign oper_size   = oper_size_r;")
    L.append("assign ready_stage = ready_stage_r;")
    L.append("assign vimm        = vimm_r;")
    L.append("assign vm_bit      = vm_bit_r;")
    L.append("assign type_viol   = tviol_r;")
    L.append("wire _unused_ok = &{1'b0, vsew, mut_idx, mut_field, extf[15:9],")
    L.append("                    p2bx[`UISA_P2B_RESULT_MODE],")
    L.append("                    p2bx[`UISA_P2B_IMM],")
    L.append("                    p2bx[`UISA_P2B_IMM_KIND],")
    L.append("                    p2bx[`UISA_P2B_PC_SRC],")
    L.append("                    p2bx[`UISA_P2B_ATTRIBUTES]};")
    L.append("endmodule")
    return "\n".join(L) + "\n", rows


def emit_vectors(table, rows):
    out = []
    for idx, (fn_name, os_name) in enumerate(rows):
        op = A.fp_representative_opcode(fn_name, os_name)
        p2d = A.pack_p2d(A.fp_canonical_payload_fields(op))
        v = (op & 0xFFFFFFFF)
        v |= (idx & 0x7F) << 34
        v |= (p2d & ((1 << 84) - 1)) << 41
        out.append("%032x" % v)
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="/tmp/opencode/p2d/tmut")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    for pipe, table in ((6, A.P6_LEGACY_TABLE), (7, A.P7_LEGACY_TABLE)):
        txt, rows = emit_tmut_mapper(pipe, table)
        with open(os.path.join(args.out, "ct_idu_uop_p%dmap_tmut.v" % pipe), "w") as f:
            f.write(txt)
        with open(os.path.join(args.out, "tmut_p%d.hex" % pipe), "w") as f:
            f.write(emit_vectors(table, rows))
        print("P2D_TMUT_GEN pipe=%d rows=%d mutants=%d vec=%d" %
              (pipe, len(rows), len(rows) * 3, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
