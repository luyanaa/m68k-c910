#!/usr/bin/env python3
"""Shared metadata for the D1 DLC-01..23 negative test matrix (§9.3).

Keeps the machine-readable matrix schema field list, mandatory coverage
subconditions and priority-pair list in one stdlib-only module shared by the
matrix generator and the coverage checker.
"""

from __future__ import annotations

SCHEMA_VERSION = "nwisa-dlc-matrix-1"

# Required JSONL fields (§9.3).
REQUIRED_FIELDS = [
    "case_id", "rule_id", "class", "expect", "expected_rule_id",
    "expected_exception_class", "bundle_hex", "pc", "len_bytes", "fmt",
    "tags", "golden_note", "source",
]
# Extra D1 fields (documented; always present):
EXTRA_FIELDS = ["subcondition", "rtl_gate"]

# Contract §9.3 coverage closure: required subconditions per DLC rule.
REQUIRED_SUBCONDS = {
    "DLC-01": ["fmt16", "fmt63"],
    "DLC-02": ["reserved_nonzero"],
    "DLC-03": ["width0_idx_eq_nL", "width0_idx_gt_nL"],
    "DLC-04": ["width1_odd_index", "width1_pair_overflow"],
    "DLC-05": ["accept_signed32_fit", "accept_full64_true"],
    "DLC-06": ["unused_pos0_nonzero", "unused_pos2_nonzero"],
    "DLC-07": ["cmp_p0", "cmp_odd", "cmp_p1"],
    "DLC-08": ["pred_logic_p0_dest"],
    "DLC-09": ["carry_cout_p0"],
    "DLC-10": ["atomic_be_ord", "atomic_be_none"],
    "DLC-11": ["overflow_one_over", "overflow_x2", "overflow_zero_x"],
    "DLC-12": ["grp_on_x", "grp_on_l", "grp_on_zero_op",
               "grp_on_last_op", "grp_ge_payload"],
    "DLC-13": ["aux_high_bits_guard", "aux_high_bits_modifier",
               "aux_high_bits_carry", "unused_x_nonzero",
               "unreferenced_l_nonzero",
               "litref_role_conflict_32_vs_64"],
    "DLC-14": ["d_reserved_10", "d_reserved_15", "d_not_c_nonzero",
               "d_not_c_imm_set"],
    "DLC-15": ["compile_catalog_invariant"],
    "DLC-16": ["atomic_so_amo", "atomic_so_lr_sc"],
    "DLC-17": ["o_sentinel_opa_nonzero", "o_sentinel_opb_nonzero",
               "o_sentinel_opc_nonzero", "d_sentinel_field_nonzero"],
    "DLC-18": ["free_0xB2", "free_0xFF"],
    "DLC-19": ["base_non_gpr", "index_non_gpr", "offset_bad_category",
               "dst_fpr", "src_fpr", "data_rt_non_reg", "pred_role_bad"],
    "DLC-20": ["offset_litref_width1", "offset_literal_hi_2048",
               "offset_literal_lo_minus2049"],
    "DLC-21": ["cf_multiple", "cf_not_last_group", "trap_multiple"],
    "DLC-22": ["all_o_sentinel", "all_d_sentinel"],
    "DLC-23": ["jmp_target_width1", "call_target_width1"],
}

# Multi-violation priority vectors (§4.7 / §9.3): every pair is exercised by a
# vector where the winner's rule_id is the decoder.py first raise.  The key
# is the subcondition name assigned to the winning rule's row.
PRIORITY_PAIRS = [
    ("DLC-01", "DLC-02"), ("DLC-02", "DLC-18"), ("DLC-02", "DLC-06"),
    ("DLC-17", "DLC-18"), ("DLC-18", "DLC-06"), ("DLC-17", "DLC-06"),
    ("DLC-06", "DLC-11"), ("DLC-11", "DLC-13"), ("DLC-13", "DLC-09"),
    ("DLC-13", "DLC-16"), ("DLC-13", "DLC-10"), ("DLC-13", "DLC-22"),
    ("DLC-19", "DLC-03"), ("DLC-19", "DLC-04"), ("DLC-19", "DLC-07"),
    ("DLC-19", "DLC-08"), ("DLC-03", "DLC-13"), ("DLC-04", "DLC-13"),
    ("DLC-03", "DLC-20"), ("DLC-04", "DLC-20"), ("DLC-04", "DLC-23"),
    ("DLC-03", "DLC-23"), ("DLC-22", "DLC-12"), ("DLC-12", "DLC-21"),
    ("DLC-17", "DLC-12"), ("DLC-14", "DLC-17"), ("DLC-17", "DLC-14"),
    ("DLC-18", "DLC-14"), ("DLC-06", "DLC-16"), ("DLC-11", "DLC-06"),
    ("DLC-11", "DLC-19"), ("DLC-11", "DLC-09"), ("DLC-16", "DLC-10"),
    ("DLC-06", "DLC-13"),
]


def priority_subcondition(winner, loser):
    return "priority_%s_over_%s" % (
        winner.replace("DLC-", ""), loser.replace("DLC-", ""))


def all_required():
    """Return sorted list of (rule_id, subcondition) pairs."""
    out = []
    for rule in sorted(REQUIRED_SUBCONDS):
        for sc in REQUIRED_SUBCONDS[rule]:
            out.append((rule, sc))
    for w, l in PRIORITY_PAIRS:
        out.append((w, priority_subcondition(w, l)))
    return sorted(set(out))


ALL_RULES = ["DLC-%02d" % i for i in range(1, 24)]
