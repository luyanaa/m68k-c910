#!/usr/bin/env python3
"""Generate directed mutation cases for tb_p2mutation.v.

Uses golden_rv64 (canonical payload source) and the legacy encoder helpers to
build matching baseline vectors, then injects single faults into the 57-bit
P2X payload entering ct_idu_uop_p2map.  Each fault must be detected by
ct_idu_uop_p2det (error_count / type_violation_count delta > 0).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "generator"))
import golden_rv64 as g  # noqa: E402
import uisa_spec as spec  # noqa: E402

OC_BRANCH = spec.OP_CLASS["BRANCH"]
OC_INT_ALU = spec.OP_CLASS["INT_ALU"]
OC_LOAD = spec.OP_CLASS["LOAD"]
OC_BARRIER = spec.OP_CLASS["BARRIER"]
OC_ILLEGAL = spec.OP_CLASS["ILLEGAL"]
FN_BRCC = spec.FN["BRCC"]
FN_JMP = spec.FN["JMP"]
FN_CALL = spec.FN["CALL"]
FN_RET = spec.FN["RET"]
FN_JMPR = spec.FN["JMPR"]
FN_CALLR = spec.FN["CALLR"]

P2X_FN_MASK = 0xFF << 5
P2X_OC_MASK = 0x1F
P2X_COND_MASK = 0xF << 13
P2X_LINK_MASK = 0xFFFFFFFF << 25


def p2x_of(opcode, length4, role=0):
    d = g.decode(opcode, length4, {}, role)
    oc = int(d["op_class"]) & 0x1F
    fn = int(d["function_id"]) & 0xFF
    at = int(d["attributes"]) & 0xFFF
    im = int(d["imm"]) & 0xFFFFFFFF
    return oc | (fn << 5) | (at << 13) | (im << 25)


def set_cond(p, c):
    return (p & ~P2X_COND_MASK) | ((c & 0xF) << 13)


def set_fn(p, fn):
    return (p & ~P2X_FN_MASK) | ((fn & 0xFF) << 5)


def set_oc(p, oc):
    return (p & ~P2X_OC_MASK) | (oc & 0x1F)


def set_imm(p, imm):
    return (p & ~P2X_LINK_MASK) | ((imm & 0xFFFFFFFF) << 25)


def flip_imm(p, bit):
    return p ^ (1 << (25 + bit))


def imm_of(p):
    return (p >> 25) & 0xFFFFFFFF


def main(outpath):
    cases = []  # (label, opcode, p2x, exp_err, exp_type)

    def base(name, opcode, length4=True, role=0):
        p = p2x_of(opcode, length4, role)
        cases.append((name, opcode, p, 0, 0))
        return p

    def fault(name, opcode, p, exp_type=0):
        cases.append((name, opcode, p, 1, exp_type))

    # --- baselines: one per form, all must compare clean ----------------
    b_imm_iv = 0x2A5  # 12-bit B variable imm
    b_ops = {}
    for mn, f3 in [("beq", 0), ("bne", 1), ("blt", 4), ("bge", 5),
                   ("bltu", 6), ("bgeu", 7)]:
        op = g._enc_b(b_imm_iv << 1, 2, 3, f3)
        b_ops[mn] = (op, base("baseline_" + mn, op))

    jal_op = g._enc_j((0x0ABCD << 1), 0)
    jal_p = base("baseline_jal_jmp", jal_op)
    jal_call_op = g._enc_j((0x0ABCD << 1), 1)
    jal_call_p = base("baseline_jal_call", jal_call_op)

    jalr_op = g._enc_i(0x123, 2, 0, 0, 0x67)
    jalr_p = base("baseline_jalr_jmpr", jalr_op)
    jalr_ret_op = g._enc_i(0x125, 1, 0, 0, 0x67)
    jalr_ret_p = base("baseline_jalr_ret_imm1", jalr_ret_op)
    jalr_callr_op = g._enc_i(0x120, 1, 0, 1, 0x67)
    jalr_callr_p = base("baseline_jalr_callr_link", jalr_callr_op)
    jalr_neg_op = g._enc_i(0x800, 2, 0, 0, 0x67)
    jalr_neg_p = base("baseline_jalr_neg", jalr_neg_op)

    cj_op = 0xA001
    cj_p = base("baseline_c_j", cj_op, length4=False)
    cbeqz_op = 0xC001
    cbeqz_p = base("baseline_c_beqz", cbeqz_op, length4=False)
    cbnez_op = 0xE001
    cbnez_p = base("baseline_c_bnez", cbnez_op, length4=False)
    cjr_op = 0x8082
    cjr_p = base("baseline_c_jr", cjr_op, length4=False)
    cjalr_op = 0x9082
    cjalr_p = base("baseline_c_jalr", cjalr_op, length4=False)

    # --- 1. cond bit flips on every branch base -------------------------
    for mn in ["beq", "bne", "blt", "bge", "bltu", "bgeu"]:
        op, p = b_ops[mn]
        cond = (p >> 13) & 0xF
        for bit in range(4):
            fp = set_cond(p, cond ^ (1 << bit))
            fault("cond_flip_%s_bit%d" % (mn, bit), op, fp)

    # condition cross-confusion (e.g. beq payload -> bne/lt/ge/ltu/geu)
    op, p = b_ops["beq"]
    for c in [1, 2, 3, 4, 5, 6, 7, 15]:
        fault("cond_confuse_beq_to_%d" % c, op, set_cond(p, c))

    # --- 2. direct/indirect confusion -----------------------------------
    fault("dir2ind_jal_jmp_to_ret", jal_op, set_fn(jal_p, FN_RET))
    fault("dir2ind_jal_jmp_to_jmpr", jal_op, set_fn(jal_p, FN_JMPR))
    fault("dir2ind_jal_jmp_to_callr", jal_op, set_fn(jal_p, FN_CALLR))
    fault("dir2ind_jal_call_to_ret", jal_call_op, set_fn(jal_call_p, FN_RET))
    fault("dir2ind_jal_call_to_callr", jal_call_op, set_fn(jal_call_p, FN_CALLR))
    fault("ind2dir_jalr_jmpr_to_jmp", jalr_op, set_fn(jalr_p, FN_JMP))
    fault("ind2dir_jalr_jmpr_to_call", jalr_op, set_fn(jalr_p, FN_CALL))
    fault("ind2dir_jalr_callr_to_call", jalr_callr_op,
          set_fn(jalr_callr_p, FN_CALL))
    fault("ind2dir_jalr_callr_to_jmp", jalr_callr_op,
          set_fn(jalr_callr_p, FN_JMP))
    fault("dir2ind_cj_to_ret", cj_op, set_fn(cj_p, FN_RET), )
    fault("ind2dir_cjr_to_jmp", cjr_op, set_fn(cjr_p, FN_JMP))

    # --- 3. offset high bits / sign / low bits --------------------------
    op, p = b_ops["beq"]
    for bit in [0, 1, 12, 19, 20]:
        fault("offset_b_bit%d" % bit, op, flip_imm(p, bit))
    for bit in [0, 1, 11, 12, 19, 20]:
        fault("offset_jal_bit%d" % bit, jal_op, flip_imm(jal_p, bit))
    for bit in [0, 1, 11, 12, 20]:
        fault("offset_jalr_bit%d" % bit, jalr_op, flip_imm(jalr_p, bit))
    # negative JALR sign bit (imm[11]) flip
    fault("offset_jalr_neg_bit11", jalr_neg_op, flip_imm(jalr_neg_p, 11))
    fault("offset_jalr_neg_bit20", jalr_neg_op, flip_imm(jalr_neg_p, 20))
    for bit in [1, 11, 20]:
        fault("offset_cj_bit%d" % bit, cj_op, flip_imm(cj_p, bit))
        fault("offset_cbeqz_bit%d" % bit, cbeqz_op, flip_imm(cbeqz_p, bit))
        fault("offset_cbnez_bit%d" % bit, cbnez_op, flip_imm(cbnez_p, bit))

    # --- 4. JALR imm[0] (bit0) explicit mutation ------------------------
    # baseline imm=0x125 has bit0=1 (clean above). Flip bit0 both ways.
    fault("jalr_bit0_1_to_0", jalr_ret_op, flip_imm(jalr_ret_p, 0))
    fault("jalr_bit0_0_to_1", jalr_op, flip_imm(jalr_p, 0))
    fault("jalr_bit0_callr_flip", jalr_callr_op, flip_imm(jalr_callr_p, 0))
    fault("cjalr_offset_bit0", cjalr_op, flip_imm(cjalr_p, 0))

    # --- 5. corrupt op_class (type_viol must rise) ---------------------
    for oc_name, oc in [("int_alu", OC_INT_ALU), ("load", OC_LOAD),
                        ("illegal", OC_ILLEGAL), ("barrier", OC_BARRIER)]:
        fault("op_class_beq_to_%s" % oc_name, op, set_oc(b_ops["beq"][1], oc),
              exp_type=1)
    fault("op_class_jal_to_int_alu", jal_op, set_oc(jal_p, OC_INT_ALU),
          exp_type=1)
    fault("op_class_jalr_to_barrier", jalr_op, set_oc(jalr_p, OC_BARRIER),
          exp_type=1)
    fault("op_class_cj_to_illegal", cj_op, set_oc(cj_p, OC_ILLEGAL),
          exp_type=1)
    fault("op_class_cbeqz_to_load", cbeqz_op, set_oc(cbeqz_p, OC_LOAD),
          exp_type=1)

    # --- 6. function_id corruption --------------------------------------
    fault("fn_beq_to_add", b_ops["beq"][0], set_fn(b_ops["beq"][1], 0x00))
    fault("fn_beq_to_illegal", b_ops["beq"][0],
          set_fn(b_ops["beq"][1], 0xFF))
    fault("fn_beq_to_jmp", b_ops["beq"][0],
          set_fn(b_ops["beq"][1], FN_JMP))
    fault("fn_jal_to_brcc", jal_op, set_fn(jal_p, FN_BRCC))

    # --- 7. offset field full corruption ---------------------------------
    op_b = b_ops["beq"][0]
    fault("imm_all_ones_on_beq", op_b, set_imm(b_ops["beq"][1], 0xFFFFFFFF))
    fault("imm_zero_on_beq", op_b, set_imm(b_ops["beq"][1], 0x00000000))
    fault("imm_all_ones_on_jalr", jalr_op, set_imm(jalr_p, 0xFFFFFFFF))

    with open(outpath, "w") as f:
        for (label, opcode, p, exp_err, exp_type) in cases:
            f.write('    run_case(32\'h%08x, 57\'h%015x, 1\'b%d, 1\'b%d, "%s");\n'
                    % (opcode & 0xFFFFFFFF, p & ((1 << 57) - 1),
                       exp_err, exp_type, label))
    print("generated %d mutation cases to %s" % (len(cases), outpath))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else \
        "/tmp/opencode/tb_p2mutation_cases.vh"
    main(out)
