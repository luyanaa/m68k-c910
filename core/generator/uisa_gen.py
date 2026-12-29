#!/usr/bin/env python3
"""Emit core/generated/uisa_defs.v from uisa_spec.py (single source of truth).

Verilog-2001 only: plain `define macros, no SV. Macros apply to simple
identifiers only (no part-select of parenthesized expressions).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uisa_spec as S

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "generated", "uisa_defs.v")

def emit_enum(lines, prefix, table):
    for name, val in sorted(table.items(), key=lambda kv: kv[1]):
        lines.append(f"`define {prefix}_{name:<20s} {val}")

def emit_layout(lines, tag, layout, total):
    lines.append(f"`define {tag}_WIDTH{'':14s} {total}")
    for name, (off, w) in layout.items():
        hi = off + w - 1
        mname = f"{tag}_{name.upper()}"
        lines.append(f"`define {mname:<28s} {hi}:{off}")
        lines.append(f"`define {mname}_HI{'':20s} {hi}")
        lines.append(f"`define {mname}_LO{'':20s} {off}")
        lines.append(f"`define {mname}_W{'':21s} {w}")

def main():
    lines = []
    lines.append("// GENERATED FILE - do not edit.")
    lines.append("// Source: core/generator/uisa_spec.py; regenerate with:")
    lines.append("//   python3 core/generator/uisa_gen.py")
    lines.append("`ifndef UISA_DEFS_V")
    lines.append("`define UISA_DEFS_V")
    lines.append("")
    lines.append("// ---- reg_class[3:0] ----")
    emit_enum(lines, "UISA_RC", S.REG_CLASS)
    lines.append("")
    lines.append("// ---- op_class[4:0] ----")
    emit_enum(lines, "UISA_OC", S.OP_CLASS)
    lines.append("")
    lines.append("// ---- function_id[7:0] canonical scalar namespace ----")
    emit_enum(lines, "UISA_FN", S.FN)
    lines.append("")
    lines.append("// ---- condition codes (attributes[3:0] for BRCC) ----")
    emit_enum(lines, "UISA_COND", S.COND)
    lines.append("")
    lines.append("// ---- control_flow_kind[3:0] ----")
    emit_enum(lines, "UISA_CF", S.CF_KIND)
    lines.append("")
    lines.append("// ---- commit_kind[2:0] ----")
    emit_enum(lines, "UISA_CK", S.COMMIT_KIND)
    lines.append("")
    lines.append("// ---- exception_class[5:0] ----")
    emit_enum(lines, "UISA_XC", S.EXC_CLASS)
    lines.append("")
    lines.append("// ---- operand_size[3:0] / result_mode[3:0] / imm_kind[1:0] ----")
    emit_enum(lines, "UISA_OS", S.OPERAND_SIZE)
    lines.append("")
    emit_enum(lines, "UISA_RM", S.RESULT_MODE)
    lines.append("")
    emit_enum(lines, "UISA_IK", S.IMM_KIND)
    lines.append("")
    lines.append("// ---- logical_uop_t layout (LSB-first packing order) ----")
    emit_layout(lines, "UISA_LUOP", S.LUOP_LAYOUT, S.LUOP_WIDTH)
    lines.append("")
    lines.append("// ---- pipe2/BJU exec payload view (Pass 2a) ----")
    emit_layout(lines, "UISA_P2X", S.PIPE2_EXEC_LAYOUT, S.PIPE2_EXEC_WIDTH)
    lines.append("")
    lines.append("// ---- pipe0/pipe1 canonical superset payload view P2BX (Pass 2b) ----")
    emit_layout(lines, "UISA_P2B", S.PIPE2B_EXEC_LAYOUT, S.PIPE2B_EXEC_WIDTH)
    lines.append("")
    lines.append("// ---- macro_t layout ----")
    emit_layout(lines, "UISA_MACRO", S.MACRO_LAYOUT, S.MACRO_WIDTH)
    lines.append("")
    lines.append("`endif // UISA_DEFS_V")
    out = "\n".join(lines) + "\n"
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write(out)
    print(f"wrote {OUT} ({len(lines)} lines)")

if __name__ == "__main__":
    main()
