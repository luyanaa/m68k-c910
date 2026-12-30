#!/usr/bin/env python3
"""Generate the Pass 2d pipe6/pipe7 canonical->legacy mappers.

Single source shared with the golden adapter model and the proof harness:
  * canonical FP tables (per-pipe live rows) come from
    core/generator/uisa_fp_adapter.py (P6_LEGACY_TABLE / P7_LEGACY_TABLE);
  * enum/macro constants come from uisa_spec.py (same source as
    core/generated/uisa_defs.v, per INTEGRATION5-CONTRACT.md §2).
  * emits Verilog-2001 combinational modules:
        core/rtl/ct_idu_uop_p6map.v
        core/rtl/ct_idu_uop_p7map.v
  * also emits the shared proof checker key table core/tb/p2d_checks.vh
    (exp_tv_p6/exp_tv_p7), so the harness and mapper share one source.

Run:  python3 core/generator/p2dmap_gen.py [--check]
--check regenerates to memory and diffs against the checked-in files.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import uisa_spec as S  # noqa: E402
import uisa_fp_adapter as A  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
P6MAP = os.path.join(ROOT, "core", "rtl", "ct_idu_uop_p6map.v")
P7MAP = os.path.join(ROOT, "core", "rtl", "ct_idu_uop_p7map.v")
CHECKS = os.path.join(ROOT, "core", "tb", "p2d_checks.vh")


def _scalar_size(os_name):
    return S.FP_OPERAND_SIZE_TO_SCALAR_SIZE[os_name]


def emit_mapper(pipe, table):
    modname = "ct_idu_uop_p%dmap" % pipe
    L = []
    L.append("// GENERATED FILE - do not edit.")
    L.append("// Source: core/generator/p2dmap_gen.py (tables shared with")
    L.append("//         core/generator/uisa_fp_adapter.py and proof harness).")
    L.append("// Pass 2d pipe%d canonical P2DX payload -> legacy decoder view." % pipe)
    L.append("// Ports frozen in core/rtl/INTEGRATION5-CONTRACT.md §5.1.")
    L.append("// Pure combinational Verilog-2001, all defaults known 0/1, no X/latch.")
    L.append("// Read set: op_class[4:0], function_id[7:0], operand_size[3:0],")
    L.append("//           ext_func[8:0]. vsew[1:0] is a live input but scalar FP is")
    L.append("//           vsew-invariant. All other payload bits are non-read.")
    L.append("// Non-live / cross-pipe / malformed payloads -> type_viol=1 + safe zeros.")
    L.append("// Legacy line citations: C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe%d_decd.v" % pipe)
    L.append("`include \"uisa_defs.v\"")
    L.append("")
    L.append("module %s(" % modname)
    L.append("  input  [83:0] p2bx,")
    L.append("  input  [1:0]  vsew,")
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
    L.append("")
    L.append("wire [4:0]  oc    = p2bx[`UISA_P2B_OP_CLASS];")
    L.append("wire [7:0]  fn    = p2bx[`UISA_P2B_FUNCTION_ID];")
    L.append("wire [15:0] extf  = p2bx[`UISA_P2B_EXT_FUNC];")
    L.append("wire [3:0]  opsz  = p2bx[`UISA_P2B_OPERAND_SIZE];")
    L.append("")
    L.append("reg [11:0] eu_sel_r;")
    L.append("reg [19:0] func_r;")
    L.append("reg [2:0]  imm0_r;")
    L.append("reg [5:0]  inst_type_r;")
    L.append("reg [2:0]  oper_size_r;")
    L.append("reg [2:0]  ready_stage_r;")
    L.append("reg [4:0]  vimm_r;")
    L.append("reg        vm_bit_r;")
    L.append("reg        tviol_r;")
    L.append("")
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
    L.append("")
    L.append("  if (oc == `UISA_OC_FP) begin")
    L.append("    case ({fn, opsz})")
    for key in sorted(table, key=lambda k: (A.FP_FN_VALUE[k[0]], A.FP_OS_VALUE[k[1]])):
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
    L.append("end")
    L.append("")
    L.append("assign eu_sel      = eu_sel_r;")
    L.append("assign func        = func_r;")
    L.append("assign imm0        = imm0_r;")
    L.append("assign inst_type   = inst_type_r;")
    L.append("assign oper_size   = oper_size_r;")
    L.append("assign ready_stage = ready_stage_r;")
    L.append("assign vimm        = vimm_r;")
    L.append("assign vm_bit      = vm_bit_r;")
    L.append("assign type_viol   = tviol_r;")
    L.append("")
    L.append("wire _unused_ok = &{1'b0, vsew, extf[15:9],")
    L.append("                    p2bx[`UISA_P2B_RESULT_MODE],")
    L.append("                    p2bx[`UISA_P2B_IMM],")
    L.append("                    p2bx[`UISA_P2B_IMM_KIND],")
    L.append("                    p2bx[`UISA_P2B_PC_SRC],")
    L.append("                    p2bx[`UISA_P2B_ATTRIBUTES]};")
    L.append("")
    L.append("endmodule")
    return "\n".join(L) + "\n"


def emit_checks():
    """Shared proof/detector-lite classification table: live (fn,opsz) per pipe."""
    L = []
    L.append("// GENERATED FILE - do not edit.")
    L.append("// Source: core/generator/p2dmap_gen.py (tables shared with")
    L.append("//         core/generator/uisa_fp_adapter.py).")
    L.append("// Pass 2d proof checker live-row classification (same truth as p6map/p7map).")
    L.append("// Input: canonical P2DX 84-bit payload. Returns type_viol expectation.")
    L.append("")

    def emit_fn(name, table):
        out = []
        out.append("function %s;" % name)
        out.append("  input [83:0] p2;")
        out.append("  reg [4:0] oc;")
        out.append("  reg [7:0] fn;")
        out.append("  reg [3:0] osz;")
        out.append("  begin")
        out.append("    oc  = p2[`UISA_P2B_OP_CLASS];")
        out.append("    fn  = p2[`UISA_P2B_FUNCTION_ID];")
        out.append("    osz = p2[`UISA_P2B_OPERAND_SIZE];")
        out.append("    if (oc == `UISA_OC_FP) begin")
        out.append("      case ({fn, osz})")
        for key in sorted(table, key=lambda k: (A.FP_FN_VALUE[k[0]], A.FP_OS_VALUE[k[1]])):
            fn_name, os_name = key
            keybits = (A.FP_FN_VALUE[fn_name] << 4) | A.FP_OS_VALUE[os_name]
            out.append("        12'h%03x: %s = 1'b0; // %s %s" %
                       (keybits, name, fn_name, os_name))
        out.append("        default: %s = 1'b1;" % name)
        out.append("      endcase")
        out.append("    end")
        out.append("    else")
        out.append("      %s = 1'b1;" % name)
        out.append("  end")
        out.append("endfunction")
        return out

    L += emit_fn("exp_tv_p6", A.P6_LEGACY_TABLE)
    L.append("")
    L += emit_fn("exp_tv_p7", A.P7_LEGACY_TABLE)
    L.append("")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    outs = [
        (P6MAP, emit_mapper(6, A.P6_LEGACY_TABLE)),
        (P7MAP, emit_mapper(7, A.P7_LEGACY_TABLE)),
        (CHECKS, emit_checks()),
    ]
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
