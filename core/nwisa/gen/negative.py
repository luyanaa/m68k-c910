"""Mutation-mode negative corpus generator for the NWISA checker.

Each mutation template starts from a legal skeleton and applies one
controlled violation; the expected checker error code is declared by the
template (not frozen from the checker output), and the driver asserts the
checker returns exactly that code list.  Templates randomize register
numbers / immediates / guards from the explicit case seed.
"""

from __future__ import annotations

import random

from nwisa.spec import nwisa_spec as SPEC


def _distinct_regs(rng, count, lo=1, hi=29):
    pool = [i for i in range(lo, hi + 1) if i != 31]
    return rng.sample(pool, count)


def _pair_base(rng):
    return rng.choice(list(range(SPEC.CMP_PAIR_DST_EVEN_MIN,
                              SPEC.CMP_PAIR_DST_EVEN_MAX + 1, 2)))


def _guard_pred(rng):
    if rng.random() < 0.15:
        return "p0"
    return "p%d" % rng.randint(1, SPEC.PRED_COUNT - 1)


def _other_pred(rng, exclude):
    pool = [p for p in range(0, SPEC.PRED_COUNT) if p != exclude]
    return "p%d" % rng.choice(pool)


def _imm(rng):
    return rng.randint(-(1 << 63), (1 << 64) - 1)


def _mk_bundle(body):
    return ".bundle\n" + body + "\n.end\n"


# ---------------------------------------------------------------------------
# Dependency-level mutations (R6 strict same-group legality)
# ---------------------------------------------------------------------------
def m_dep_raw_same_group(rng):
    rp, rsa, rra, rrb, rrc = _distinct_regs(rng, 5)
    body = ("    add.d r%d, r%d, r%d\n"
            "    add.d r%d, r%d, r%d"
            % (rp, rra, rrb, rsa, rp, rrc))
    return _mk_bundle(body), ["E_DEP_RAW_SAME_GROUP"], None


def m_dep_waw_same_group(rng):
    rp, ra, rb, rc, rd = _distinct_regs(rng, 5)
    body = ("    add.d r%d, r%d, r%d\n"
            "    sub.d r%d, r%d, r%d"
            % (rp, ra, rb, rp, rc, rd))
    return _mk_bundle(body), ["E_DEP_WAW_SAME_GROUP"], None


def m_dep_pred_raw_guard(rng):
    pe = _pair_base(rng)
    ra, rb, rc, rd = _distinct_regs(rng, 4)
    body = ("    cmp.eq.d p%d, r%d, r%d\n"
            "    (p%d) add.d r%d, r%d, r%d"
            % (pe, ra, rb, pe, rd, rc, ra))
    return _mk_bundle(body), ["E_DEP_RAW_SAME_GROUP"], None


def m_dep_pred_waw_cmp_pair(rng):
    pe = _pair_base(rng)
    ra, rb, rc, rd = _distinct_regs(rng, 4)
    body = ("    cmp.eq.d p%d, r%d, r%d\n"
            "    cmp.ne.d p%d, r%d, r%d"
            % (pe, ra, rb, pe, rc, rd))
    return _mk_bundle(body), ["E_DEP_WAW_SAME_GROUP"], None


def m_dep_pred_waw_logic(rng):
    pe = _pair_base(rng)
    ra, rb = _distinct_regs(rng, 2)
    body = ("    cmp.eq.d p%d, r%d, r%d\n"
            "    pmov p%d, p0"
            % (pe, ra, rb, pe))
    return _mk_bundle(body), ["E_DEP_WAW_SAME_GROUP"], None


# ---------------------------------------------------------------------------
# Temp window mutations
# ---------------------------------------------------------------------------
def m_temp_undefined_before_def(rng):
    n = rng.randint(0, SPEC.TEMP_WINDOW - 1)
    rd, ra, rb, rc = _distinct_regs(rng, 4)
    body = ("    add.d r%d, @%d, r%d\n"
            "    add.d @%d, r%d, r%d"
            % (rd, n, ra, n, rb, rc))
    return _mk_bundle(body), ["E_TEMP_UNDEFINED"], None


def m_temp_rewrite(rng):
    n = rng.randint(0, SPEC.TEMP_WINDOW - 1)
    ra, rb, rc, rd = _distinct_regs(rng, 4)
    if rng.random() < 0.5:
        body = ("    li @%d, %d\n"
                "    add.d @%d, r%d, r%d"
                % (n, rng.randint(-32, 31), n, ra, rb))
    else:
        body = ("    add.d @%d, r%d, r%d\n"
                "    sub.d @%d, r%d, r%d"
                % (n, ra, rb, n, rc, rd))
    return _mk_bundle(body), ["E_TEMP_REWRITE"], None


def m_temp_out_of_scope(rng):
    n = rng.randint(0, SPEC.TEMP_WINDOW - 1)
    rd = _distinct_regs(rng, 1)[0]
    src = (".bundle\n    li @%d, %d\n.end\n"
           ".bundle\n    add.d r%d, @%d, r0\n.end\n"
           % (n, rng.randint(-32, 31), rd, n))
    return src, ["E_TEMP_OUT_OF_SCOPE"], None


def m_temp_index_invalid(rng):
    n = rng.randint(SPEC.TEMP_WINDOW, SPEC.TEMP_WINDOW + 16)
    src = _mk_bundle("    li @%d, %d" % (n, rng.randint(-32, 31)))
    return src, ["E_TEMP_INDEX"], None


def m_temp_in_pred_guard(rng):
    n = rng.randint(0, SPEC.TEMP_WINDOW - 1)
    rd, ra, rb = _distinct_regs(rng, 3)
    src = _mk_bundle("    (@%d) add.d r%d, r%d, r%d" % (n, rd, ra, rb))
    return src, ["E_TEMP_IN_PRED"], None


def m_temp_in_pred_cmp(rng):
    n = rng.randint(0, SPEC.TEMP_WINDOW - 1)
    ra, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    cmp.eq.d @%d, r%d, r%d" % (n, ra, rb))
    return src, ["E_TEMP_IN_PRED"], None


def m_temp_in_pred_logic(rng):
    n = rng.randint(0, SPEC.TEMP_WINDOW - 1)
    src = _mk_bundle("    pnot @%d, p1" % n)
    return src, ["E_TEMP_IN_PRED"], None


# ---------------------------------------------------------------------------
# Predicate destination / guard mutations
# ---------------------------------------------------------------------------
def m_pred_illegal_cmp_odd(rng):
    odd = rng.choice(list(range(3, SPEC.PRED_COUNT, 2)))
    ra, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    cmp.eq.d p%d, r%d, r%d" % (odd, ra, rb))
    return src, ["E_PRED_ILLEGAL_DEST"], None


def m_pred_illegal_cmp_p0(rng):
    ra, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    cmp.lt.w p0, r%d, r%d" % (ra, rb))
    return src, ["E_PRED_ILLEGAL_DEST"], None


def m_pred_illegal_logic_p0(rng):
    op = rng.choice(["pmov", "pnot"])
    if op == "pnot":
        src = _mk_bundle("    pnot p0, p1")
    else:
        src = _mk_bundle("    pmov p0, p1")
    return src, ["E_PRED_ILLEGAL_DEST"], None


def m_pred_illegal_logic_ternary_p0(rng):
    op = rng.choice(["pand", "por", "pxor"])
    src = _mk_bundle("    %s p0, p1, p2" % op)
    return src, ["E_PRED_ILLEGAL_DEST"], None


def m_pred_illegal_carry_p0(rng):
    op = rng.choice(["add.c", "sub.c", "adc", "sbc"])
    rd, ra, rb = _distinct_regs(rng, 3)
    if op in ("adc", "sbc"):
        pc = _other_pred(rng, 0)
        src = _mk_bundle("    %s r%d, p0, r%d, r%d, %s"
                         % (op, rd, ra, rb, pc))
    else:
        src = _mk_bundle("    %s r%d, p0, r%d, r%d" % (op, rd, ra, rb))
    return src, ["E_PRED_ILLEGAL_DEST"], None


def m_guard_not_allowed_ld(rng):
    g = _guard_pred(rng)
    rd, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    (%s) ld.w r%d, [r%d+0]" % (g, rd, rb))
    return src, ["E_GUARD_NOT_ALLOWED"], None


def m_guard_not_allowed_st(rng):
    g = _guard_pred(rng)
    rt, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    (%s) st.d r%d, [r%d+0]" % (g, rt, rb))
    return src, ["E_GUARD_NOT_ALLOWED"], None


def m_guard_not_allowed_sel(rng):
    g = _guard_pred(rng)
    py = _other_pred(rng, int(g[1:]) if g != "p0" else 0)
    rd, ra, rb = _distinct_regs(rng, 3)
    src = _mk_bundle("    (%s) sel.d r%d, %s, r%d, r%d"
                     % (g, rd, py, ra, rb))
    return src, ["E_GUARD_NOT_ALLOWED"], None


def m_guard_not_allowed_cmp(rng):
    g = _guard_pred(rng)
    pe = _pair_base(rng)
    ra, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    (%s) cmp.eq.d p%d, r%d, r%d"
                     % (g, pe, ra, rb))
    return src, ["E_GUARD_NOT_ALLOWED"], None


def m_guard_not_allowed_carry(rng):
    op = rng.choice(["add.c", "sub.c", "adc", "sbc"])
    g = _guard_pred(rng)
    rd, ra, rb = _distinct_regs(rng, 3)
    pcout = rng.randint(1, 31)
    if pcout == int(g[1:]):
        pcout = (pcout % 31) + 1
    if op in ("adc", "sbc"):
        pc = _other_pred(rng, pcout)
        src = _mk_bundle("    (%s) %s r%d, p%d, r%d, r%d, %s"
                         % (g, op, rd, pcout, ra, rb, pc))
    else:
        src = _mk_bundle("    (%s) %s r%d, p%d, r%d, r%d"
                         % (g, op, rd, pcout, ra, rb))
    return src, ["E_GUARD_NOT_ALLOWED"], None


def m_guard_not_allowed_system(rng):
    g = _guard_pred(rng)
    op = rng.choice(["fence", "ifence", "nop"])
    src = _mk_bundle("    (%s) %s" % (g, op))
    return src, ["E_GUARD_NOT_ALLOWED"], None


def m_guard_not_allowed_atomic(rng):
    g = _guard_pred(rng)
    rd, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    (%s) lr.d r%d, [r%d]" % (g, rd, rb))
    return src, ["E_GUARD_NOT_ALLOWED"], None


# ---------------------------------------------------------------------------
# Immediate / operand range / signature / extension / suffix mutations
# ---------------------------------------------------------------------------
def m_imm_range_mem(rng):
    rd, rb = _distinct_regs(rng, 2)
    if rng.random() < 0.5:
        disp = rng.randint(2048, 4096)
    else:
        disp = -rng.randint(2049, 4096)
    if disp > 0:
        addr = "r%d+%d" % (rb, disp)
    else:
        addr = "r%d-%d" % (rb, -disp)
    src = _mk_bundle("    ld.d r%d, [%s]" % (rd, addr))
    return src, ["E_IMM_RANGE"], None


def m_imm_range_general(rng):
    rd = _distinct_regs(rng, 1)[0]
    if rng.random() < 0.5:
        val = (1 << 64) + rng.randint(0, 10000)
    else:
        val = -(1 << 63) - rng.randint(1, 10000)
    src = _mk_bundle("    li r%d, %d" % (rd, val))
    return src, ["E_IMM_RANGE"], None


def m_operand_range_gpr(rng):
    bad = rng.randint(64, 127)
    ra, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    add.d r%d, r%d, r%d" % (bad, ra, rb))
    return src, ["E_OPERAND_RANGE"], None


def m_operand_range_pred(rng):
    bad = rng.randint(32, 63)
    src = _mk_bundle("    pmov p%d, p1" % bad)
    return src, ["E_OPERAND_RANGE"], None


def m_operand_range_guard(rng):
    bad = rng.randint(32, 63)
    rd, ra, rb = _distinct_regs(rng, 3)
    src = _mk_bundle("    (p%d) add.d r%d, r%d, r%d"
                     % (bad, rd, ra, rb))
    return src, ["E_OPERAND_RANGE"], None


def m_operand_signature_count(rng):
    rd, ra = _distinct_regs(rng, 2)
    src = _mk_bundle("    add.d r%d, r%d" % (rd, ra))
    return src, ["E_OPERAND_SIGNATURE"], None


def m_operand_signature_dst_imm(rng):
    ra, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    add.d %d, r%d, r%d"
                     % (rng.randint(-32, 31), ra, rb))
    return src, ["E_OPERAND_SIGNATURE"], None


def m_operand_signature_amo_rt_imm(rng):
    aop = rng.choice(SPEC.AMO_OPS)
    rd, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    amo%s.d r%d, %d, [r%d]"
                     % (aop, rd, rng.randint(-32, 31), rb))
    return src, ["E_OPERAND_SIGNATURE"], None


def m_operand_signature_mem_mode(rng):
    rd, rb, ri = _distinct_regs(rng, 3)
    src = _mk_bundle("    ld.d r%d, [r%d+r%d]" % (rd, rb, ri))
    return src, ["E_OPERAND_SIGNATURE"], None


def m_operand_signature_atomic_disp(rng):
    rd, rb = _distinct_regs(rng, 2)
    src = _mk_bundle("    lr.d r%d, [r%d+0]" % (rd, rb))
    return src, ["E_OPERAND_SIGNATURE"], None


def m_ext_not_enabled_p(rng):
    pe = _pair_base(rng)
    ra, rb = _distinct_regs(rng, 2)
    src = (".isa base,d\n"
           ".bundle\n"
           "    cmp.eq.d p%d, r%d, r%d\n"
           ".end\n" % (pe, ra, rb))
    return src, ["E_EXT_NOT_ENABLED"], None


def m_ext_not_enabled_d(rng):
    n = rng.randint(0, SPEC.TEMP_WINDOW - 1)
    src = (".isa base,p\n"
           ".bundle\n"
           "    li @%d, %d\n"
           ".end\n" % (n, rng.randint(-32, 31)))
    return src, ["E_EXT_NOT_ENABLED"], None


def m_ext_unsupported(rng):
    ext = rng.choice(["f", "v", "m", "s", "a", "h"])
    src = (".isa base,%s\n"
           ".bundle\n"
           "    nop\n"
           ".end\n" % ext)
    return src, ["E_EXT_NOT_ENABLED"], None


def m_isa_invalid(rng):
    bad = rng.choice(["frob", "q", "zzz", "base_"])
    src = (".isa %s\n"
           ".bundle\n"
           "    nop\n"
           ".end\n" % bad)
    return src, ["E_ISA_INVALID"], None


def m_suffix_be_atomic(rng):
    op = rng.choice(["lr", "sc", "amoand", "amoswap"])
    rd, rb = _distinct_regs(rng, 2)
    sz = rng.choice(["w", "d"])
    if op == "lr":
        line = "    lr.%s.be r%d, [r%d]" % (sz, rd, rb)
    elif op == "sc":
        line = "    sc.%s.be r%d, r%d, [r%d]" % (sz, rd, rt_or(rng), rb)
    else:
        line = "    %s.%s.be r%d, r%d, [r%d]" % (
            op, sz, rd, rt_or(rng), rb)
    return _mk_bundle(line), ["E_SUFFIX_INVALID"], None


def rt_or(rng):
    return _distinct_regs(rng, 1)[0]


def m_suffix_missing_size(rng):
    op = rng.choice(["ld", "st", "lr", "sc"])
    rd, ra = _distinct_regs(rng, 2)
    if op == "ld":
        line = "    ld r%d, [r%d+0]" % (rd, ra)
    elif op == "st":
        line = "    st r%d, [r%d+0]" % (rd, ra)
    elif op == "lr":
        line = "    lr r%d, [r%d]" % (rd, ra)
    else:
        line = "    sc r%d, r%d, [r%d]" % (rd, rt_or(rng), ra)
    return _mk_bundle(line), ["E_SUFFIX_INVALID"], None


def m_suffix_unknown(rng):
    rd, ra, rb = _distinct_regs(rng, 3)
    bad = rng.choice(["q", "x", "zz", "h"])
    line = "    add.d.%s r%d, r%d, r%d" % (bad, rd, ra, rb)
    return _mk_bundle(line), ["E_SUFFIX_INVALID"], None


# ---------------------------------------------------------------------------
# Structure / control flow / format / hint / label / mnemonic / syntax
# ---------------------------------------------------------------------------
def m_structure_empty_group(rng):
    src = ".bundle\n;;\n    nop\n.end\n"
    return src, ["E_STRUCTURE"], None


def m_structure_empty_bundle(rng):
    src = ".bundle\n.end\n"
    return src, ["E_STRUCTURE"], None


def m_structure_missing_end(rng):
    src = ".bundle\n    nop\n"
    return src, ["E_STRUCTURE"], None


def m_structure_label_inside(rng):
    name = "L%d" % rng.randint(0, 99)
    src = ".bundle\n%s:\n    nop\n.end\n" % name
    return src, ["E_STRUCTURE"], None


def m_structure_nested_bundle(rng):
    src = ".bundle\n    .bundle\n    nop\n.end\n"
    return src, ["E_STRUCTURE"], None


def m_structure_group_outside(rng):
    src = ";;\n.bundle\n    nop\n.end\n"
    return src, ["E_STRUCTURE"], None


def m_cf_multiple(rng):
    src = _mk_bundle("    jmp lbl_a\n    call lbl_b")
    return src, ["E_CF_PLACEMENT"], None


def m_cf_not_last_group(rng):
    src = ".bundle\n    jmp lbl_a\n;;\n    nop\n.end\n"
    return src, ["E_CF_PLACEMENT"], None


def m_cf_two_traps(rng):
    # Randomize order of syscall/ebreak
    ops = ["syscall", "ebreak"]
    rng.shuffle(ops)
    src = _mk_bundle("    " + "\n    ".join(ops))
    return src, ["E_CF_PLACEMENT"], None


def m_cf_ret_guard_not_allowed(rng):
    src = _mk_bundle("    (p1) ret")
    return src, ["E_GUARD_NOT_ALLOWED"], None


def m_format_no_fit(rng):
    nops = "\n".join("    nop" for _ in range(2 + rng.randint(0, 2)))
    src = ".bundle\n" + nops + "\n.end\n"
    return src, ["E_FORMAT_NO_FIT"], {"max_ops_per_group": 1}


def m_hint_invalid(rng):
    rd, ra, rb = _distinct_regs(rng, 3)
    if rng.random() < 0.5:
        hint = "{rc=-%d}" % rng.randint(1, 9)
    else:
        hint = "{bad=%d}" % rng.randint(0, 9)
    line = "    add.d r%d, r%d, r%d %s" % (rd, ra, rb, hint)
    return _mk_bundle(line), ["E_HINT_INVALID"], None


def m_label_duplicate(rng):
    name = "dup%d" % rng.randint(0, 99)
    src = ("%s:\n.bundle\n    nop\n.end\n"
           "%s:\n.bundle\n    nop\n.end\n" % (name, name))
    return src, ["E_LABEL_DUPLICATE"], None


def m_mnemonic_unknown(rng):
    bad = rng.choice(["frobnicate", "blorp", "addx", "movq"])
    rd, ra, rb = _distinct_regs(rng, 3)
    line = "    %s r%d, r%d, r%d" % (bad, rd, ra, rb)
    return _mk_bundle(line), ["E_MNEMONIC"], None


def m_syntax_malformed_guard(rng):
    rd, ra, rb = _distinct_regs(rng, 3)
    line = "    (q%d) add.d r%d, r%d, r%d" % (rng.randint(0, 9), rd, ra, rb)
    return _mk_bundle(line), ["E_SYNTAX"], None


def m_syntax_inline_group(rng):
    src = _mk_bundle("    nop ;; nop")
    return src, ["E_SYNTAX"], None


def m_syntax_unbalanced_bracket(rng):
    rd, rb = _distinct_regs(rng, 2)
    line = "    ld.d r%d, [r%d+0" % (rd, rb)
    return _mk_bundle(line), ["E_SYNTAX"], None


def m_syntax_unknown_directive(rng):
    d = rng.choice([".bogus", ".foo", ".nwisa", ".word"])
    src = "%s 1\n.bundle\n    nop\n.end\n" % d
    return src, ["E_SYNTAX"], None


def m_syntax_empty_operand(rng):
    rd, ra = _distinct_regs(rng, 2)
    line = "    add.d r%d, , r%d" % (rd, ra)
    return _mk_bundle(line), ["E_SYNTAX"], None


def m_syntax_label_colon_inline(rng):
    name = "L%d" % rng.randint(0, 99)
    src = "%s: nop\n" % name
    return src, ["E_SYNTAX"], None


MUTATION_BUILDERS = [
    ("dep_raw_same_group", m_dep_raw_same_group),
    ("dep_waw_same_group", m_dep_waw_same_group),
    ("dep_pred_raw_guard", m_dep_pred_raw_guard),
    ("dep_pred_waw_cmp_pair", m_dep_pred_waw_cmp_pair),
    ("dep_pred_waw_logic", m_dep_pred_waw_logic),
    ("temp_undefined_before_def", m_temp_undefined_before_def),
    ("temp_rewrite", m_temp_rewrite),
    ("temp_out_of_scope", m_temp_out_of_scope),
    ("temp_index_invalid", m_temp_index_invalid),
    ("temp_in_pred_guard", m_temp_in_pred_guard),
    ("temp_in_pred_cmp", m_temp_in_pred_cmp),
    ("temp_in_pred_logic", m_temp_in_pred_logic),
    ("pred_illegal_cmp_odd", m_pred_illegal_cmp_odd),
    ("pred_illegal_cmp_p0", m_pred_illegal_cmp_p0),
    ("pred_illegal_logic_p0", m_pred_illegal_logic_p0),
    ("pred_illegal_logic_ternary_p0", m_pred_illegal_logic_ternary_p0),
    ("pred_illegal_carry_p0", m_pred_illegal_carry_p0),
    ("guard_not_allowed_ld", m_guard_not_allowed_ld),
    ("guard_not_allowed_st", m_guard_not_allowed_st),
    ("guard_not_allowed_sel", m_guard_not_allowed_sel),
    ("guard_not_allowed_cmp", m_guard_not_allowed_cmp),
    ("guard_not_allowed_carry", m_guard_not_allowed_carry),
    ("guard_not_allowed_system", m_guard_not_allowed_system),
    ("guard_not_allowed_atomic", m_guard_not_allowed_atomic),
    ("imm_range_mem", m_imm_range_mem),
    ("imm_range_general", m_imm_range_general),
    ("operand_range_gpr", m_operand_range_gpr),
    ("operand_range_pred", m_operand_range_pred),
    ("operand_range_guard", m_operand_range_guard),
    ("operand_signature_count", m_operand_signature_count),
    ("operand_signature_dst_imm", m_operand_signature_dst_imm),
    ("operand_signature_amo_rt_imm", m_operand_signature_amo_rt_imm),
    ("operand_signature_mem_mode", m_operand_signature_mem_mode),
    ("operand_signature_atomic_disp", m_operand_signature_atomic_disp),
    ("ext_not_enabled_p", m_ext_not_enabled_p),
    ("ext_not_enabled_d", m_ext_not_enabled_d),
    ("ext_unsupported", m_ext_unsupported),
    ("isa_invalid", m_isa_invalid),
    ("suffix_be_atomic", m_suffix_be_atomic),
    ("suffix_missing_size", m_suffix_missing_size),
    ("suffix_unknown", m_suffix_unknown),
    ("structure_empty_group", m_structure_empty_group),
    ("structure_empty_bundle", m_structure_empty_bundle),
    ("structure_missing_end", m_structure_missing_end),
    ("structure_label_inside", m_structure_label_inside),
    ("structure_nested_bundle", m_structure_nested_bundle),
    ("structure_group_outside", m_structure_group_outside),
    ("cf_multiple", m_cf_multiple),
    ("cf_not_last_group", m_cf_not_last_group),
    ("cf_two_traps", m_cf_two_traps),
    ("cf_ret_guard_not_allowed", m_cf_ret_guard_not_allowed),
    ("format_no_fit", m_format_no_fit),
    ("hint_invalid", m_hint_invalid),
    ("label_duplicate", m_label_duplicate),
    ("mnemonic_unknown", m_mnemonic_unknown),
    ("syntax_malformed_guard", m_syntax_malformed_guard),
    ("syntax_inline_group", m_syntax_inline_group),
    ("syntax_unbalanced_bracket", m_syntax_unbalanced_bracket),
    ("syntax_unknown_directive", m_syntax_unknown_directive),
    ("syntax_empty_operand", m_syntax_empty_operand),
    ("syntax_label_colon_inline", m_syntax_label_colon_inline),
]


def generate_negative_case(case_seed, mutation_index):
    """Return (mutation_name, src, expected_codes, provider)."""
    name, fn = MUTATION_BUILDERS[mutation_index % len(MUTATION_BUILDERS)]
    rng = random.Random(case_seed)
    src, codes, provider = fn(rng)
    return name, src, codes, provider
