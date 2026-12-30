#!/usr/bin/env python3
"""Exact NWISA v1.0 opcode-point budget derived from nwisa_spec.py (read-only).

Gate (e) of doc/arch/nwisa.md v0.4.3 (R-12: li is an assembler pseudo-op
only, never encoded) requires the opcode budget to be recounted from the real
machine-readable operation table, not from the stale V0-E2 enumeration.  This script emits:

  * exact base opcode points per operation/family (size/cond-expanded),
  * pseudo operations that consume no opcode (neg/mov -> sub/or),
  * the immediate/register distinction cost (zero under Scheme A6 operand
    bytes, plus the counterfactual cost if it had to live in the opcode),
  * guard-presence and modifier-presence opcode-variant cost (redesign),
  * the counterfactual overflow when full modifier combinations are encoded
    as opcode variants,
  * the D-syllable 4-bit opcode/flags table size.

Usage:
    python3 core/nwisa/analysis/opcode_budget.py [--json]

Deterministic; imports nwisa_spec.py read-only.  Python stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, OrderedDict

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))          # .../core
_SPEC_DIR = os.path.join(_CORE, "nwisa", "spec")
for _p in (_CORE, _SPEC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nwisa_spec as SPEC  # noqa: E402


def is_pseudo(entry):
    """Assembler pseudo / no-opcode entries.

    R-12: `li` is an assembler pseudo-op ONLY (li = or.d rd, r0, lit) and
    never encoded (spec §16.4 has no li row by design).  nop stays a real
    allocated operation.  neg/mov already carry entry['pseudo'].
    """
    return bool(entry["pseudo"]) or entry["mnemonic"] == "li"


def opcode_points(entry):
    """Distinct 8-bit opcode values needed for one table entry.

    Size variants are encoded in the opcode (T4/V0-E2 convention; frozen
    direction).  cmp additionally expands over its 10 condition codes.
    Pseudo entries are assembler-lowered and consume zero opcode points.
    """
    if is_pseudo(entry):
        return 0
    n_size = len(entry["sizes"]) if entry["sizes"] else 1
    n_cond = len(entry["conds"]) if entry["conds"] else 1
    return n_size * n_cond


def modifier_combinations(entry):
    """Number of distinct legal modifier combinations for this op entry.

    split_token() allows: .be independent (if in modifiers), and at most one
    ordering modifier from {aq, rl, so} (if present in modifiers).
    """
    mods = set(entry["modifiers"])
    if not mods:
        return 1
    be_choices = 2 if SPEC.SUFFIX_BE in mods else 1
    ord_choices = 1 + len([m for m in SPEC.ORDERING_MODIFIERS if m in mods])
    return be_choices * ord_choices


def _points_for_entry(entry):
    """Yield (size, cond) for each opcode point of one entry."""
    if is_pseudo(entry):
        return
    sizes = list(entry["sizes"]) if entry["sizes"] else [None]
    conds = list(entry["conds"]) if entry["conds"] else [None]
    if entry["mnemonic"] == "cmp":
        for cond in conds:
            for size in sizes:
                yield size, cond
    else:
        for size in sizes:
            yield size, None


def allocate_opcodes():
    """Deterministic full 8-bit allocation: base, guard variants, mod variants."""
    entries = []
    code = 0
    for e in SPEC.OPS:
        for size, cond in _points_for_entry(e):
            entries.append({
                "opcode": code,
                "range": "base",
                "mnemonic": e["mnemonic"],
                "size": size, "cond": cond,
                "family": e["op_class"],
            })
            code += 1
    for e in SPEC.OPS:
        if not (e["guard_allowed"] and not is_pseudo(e)):
            continue
        for size, cond in _points_for_entry(e):
            entries.append({
                "opcode": code,
                "range": "guard_variant",
                "mnemonic": e["mnemonic"],
                "size": size, "cond": cond,
                "family": e["op_class"],
            })
            code += 1
    for e in SPEC.OPS:
        if not (e["modifiers"] and not is_pseudo(e)):
            continue
        for size, cond in _points_for_entry(e):
            entries.append({
                "opcode": code,
                "range": "modifier_variant",
                "mnemonic": e["mnemonic"],
                "size": size, "cond": cond,
                "family": e["op_class"],
            })
            code += 1
    # R-1/R-12: reserved O-slot EMPTY sentinel at first free code 0xB1
    # (semantic opcodes 177 after removing li; pre-freeze renumbering free).
    assert code == 0xB1, "expected sentinel at 0xB1, got 0x%02X" % code
    entries.append({
        "opcode": code,
        "range": "sentinel_o",
        "mnemonic": "EMPTY",
        "size": None, "cond": None, "family": None,
    })
    code += 1
    return entries, code


def compute():
    base_rows = []
    by_family = OrderedDict()
    pseudo_ops = []

    for e in SPEC.OPS:
        pts = opcode_points(e)
        mn = e["mnemonic"]
        if is_pseudo(e):
            lowers = "or" if mn == "li" else e["semantics"]
            pseudo_ops.append({"mnemonic": mn, "lowers_to": lowers,
                               "reason": e["pseudo"] or "spec_pseudo_only"})
        row = {
            "mnemonic": mn,
            "op_class": e["op_class"],
            "pseudo": bool(e["pseudo"]),
            "sizes": list(e["sizes"]),
            "conds": list(e["conds"]),
            "opcode_points": pts,
            "guard_allowed": bool(e["guard_allowed"]),
            "is_cf": bool(e["is_cf"]),
            "modifiers": list(e["modifiers"]),
            "modifier_combos": modifier_combinations(e),
        }
        base_rows.append(row)
        fam = e["op_class"]
        by_family.setdefault(fam, 0)
        by_family[fam] += pts

    base_total = sum(r["opcode_points"] for r in base_rows)

    # Immediate/register distinction: Scheme A6's operand byte self-describes
    # GPR/TEMP/SIMM/LIT-ref, so one opcode serves both reg and imm sources.
    # Counterfactual: any entry whose source operands accept IMM and are not
    # pseudo-only would need a second opcode per point if the distinction were
    # opcode-borne.  (li's IMM is its only source, not a reg/imm choice.)
    imm_dup_entries = []
    for e in SPEC.OPS:
        if is_pseudo(e):
            continue
        has_src_reg_and_imm = False
        for opnd in e["operands"]:
            kinds = set(opnd["kinds"])
            if (SPEC.KIND_IMM in kinds and
                    (SPEC.KIND_ARCH_REG in kinds or
                     SPEC.KIND_LOCAL_TEMP in kinds)):
                has_src_reg_and_imm = True
        if has_src_reg_and_imm:
            imm_dup_entries.append((e["mnemonic"], opcode_points(e)))
    imm_dup_points = sum(p for _, p in imm_dup_entries)

    # Guard-presence opcode variants (redesign): one extra opcode per guardable
    # base opcode point to signal that a guard predicate field is consumed from
    # the auxiliary syllable.  Pseudo entries inherit their expansion's guard.
    guard_variant_points = sum(opcode_points(e) for e in SPEC.OPS
                               if e["guard_allowed"] and not is_pseudo(e))
    guard_variant_detail = [
        {"mnemonic": e["mnemonic"], "points": opcode_points(e)}
        for e in SPEC.OPS if e["guard_allowed"] and not is_pseudo(e)
    ]

    # Modifier-presence opcode variants (redesign): one extra opcode per
    # base point for operations carrying modifiers, signalling one 3-bit
    # modifier field in the auxiliary syllable.
    mod_entries = [e for e in SPEC.OPS if e["modifiers"] and not is_pseudo(e)]
    mod_presence_points = sum(opcode_points(e) for e in mod_entries)
    mod_presence_detail = [
        {"mnemonic": e["mnemonic"], "sizes": list(e["sizes"]),
         "points": opcode_points(e),
         "modifier_combos": modifier_combinations(e)}
        for e in mod_entries
    ]

    # Counterfactual: every legal modifier combination as its own opcode.
    mod_full_points = sum(opcode_points(e) * modifier_combinations(e)
                          for e in mod_entries)
    mod_full_total = base_total - mod_presence_points + mod_full_points

    # D-syllable 4-bit opcode table: guardable non-pseudo ALU/shift functions.
    d_functions = []
    for e in SPEC.OPS:
        if is_pseudo(e):
            continue
        if e["guard_allowed"] and e["op_class"] in ("INT_ALU", "INT_SHIFT") \
                and not e["is_cf"]:
            d_functions.append({"mnemonic": e["mnemonic"],
                                "sizes": list(e["sizes"])})
    d_size_variants = sum(len(f["sizes"]) for f in d_functions)
    # flags[2] = size (0=.w,1=.d), flags[1] = B_is_imm, flags[0] = C_is_imm.
    # 8 functions use all 8 flag states (2 size x 2 B_imm x 2 C_imm = 8).
    # `not` has no C source: C_imm must be 0 (and C field 0), so only
    # 2 size x 2 B_imm = 4 valid flag states => 8*8 + 4 = 68 legal combos.
    flag_states = 8
    not_like = [f for f in d_functions if f["mnemonic"] == "not"]
    d_legal_combos = (len(d_functions) - len(not_like)) * flag_states \
        + len(not_like) * 4

    alloc_entries, alloc_used = allocate_opcodes()
    semantic_total = base_total + guard_variant_points + mod_presence_points
    assert semantic_total == 177
    assert alloc_used == semantic_total + 1   # + O sentinel 0xB1
    out = {
        "allocation_entries": alloc_entries,
        "allocation_used": alloc_used,
        "semantic_opcode_points": semantic_total,
        "sentinel_o_opcode": 0xB1,
        "sentinel_used": 1,
        "free_opcode_range": [alloc_used, 255] if alloc_used <= 255 else None,
        "free_opcode_count": (256 - alloc_used) if alloc_used <= 256 else 0,
        "spec_version": SPEC.SPEC_VERSION,
        "n_operations_in_table": len(SPEC.OPS),
        "base_opcode_points": base_total,
        "base_by_family": by_family,
        "base_rows": base_rows,
        "pseudo_ops_no_opcode": pseudo_ops,
        "immediate_register_distinction": {
            "scheme": "Scheme A6 operand byte self-describes category",
            "extra_opcodes_required": 0,
            "counterfactual_dup_points": imm_dup_points,
            "entries_affected": imm_dup_entries,
        },
        "guard_presence_variants": {
            "points": guard_variant_points,
            "detail": guard_variant_detail,
        },
        "modifier_presence_variants": {
            "points": mod_presence_points,
            "detail": mod_presence_detail,
        },
        "modifier_full_opcode_variants_counterfactual": {
            "points": mod_full_points,
            "total_with_base": mod_full_total,
            "overflow_over_256": mod_full_total - 256,
        },
        "redesign_total": semantic_total,
        "opcode_space": 256,
        "redesign_headroom": 256 - alloc_used,
        "d_table": {
            "opcode_bits": 4,
            "flag_bits": 3,
            "codes_total": 16 * 8,
            "functions": d_functions,
            "function_size_pairs": d_size_variants,
            "flag_states": 8,
            "not_valid_flag_states": 4,
            "legal_op_variant_combos": d_legal_combos,
            "sentinel_d_opcode": 9,
            "reserved_opcodes": 16 - len(d_functions) - 1,
        },
    }
    return out


def render_text(out):
    lines = []
    lines.append("NWISA v1.0 opcode-point budget (from %s)"
                 % out["spec_version"])
    lines.append("table operations: %d" % out["n_operations_in_table"])
    lines.append("")
    lines.append("Per-family base opcode points (size/cond expanded):")
    for fam, pts in out["base_by_family"].items():
        lines.append("  %-14s %4d" % (fam, pts))
    lines.append("  %-14s %4d" % ("TOTAL", out["base_opcode_points"]))
    lines.append("")
    lines.append("Per-mnemonic detail:")
    lines.append("  mnemonic     class          sizes/conds          points")
    for r in out["base_rows"]:
        sc = ",".join(r["sizes"]) if r["sizes"] else "-"
        if r["conds"]:
            sc = "%d conds x %s" % (len(r["conds"]), sc)
        if r["pseudo"]:
            sc = "pseudo -> no opcode"
        lines.append("  %-12s %-14s %-20s %4d"
                     % (r["mnemonic"], r["op_class"], sc,
                        r["opcode_points"]))
    lines.append("")
    lines.append("Pseudo ops consuming no opcode: %s"
                 % ", ".join("%s->%s" % (p["mnemonic"], p["lowers_to"])
                             for p in out["pseudo_ops_no_opcode"]))
    imm = out["immediate_register_distinction"]
    lines.append("Immediate/register distinction: extra opcodes=%d "
                 "(A6 operand byte); counterfactual if opcode-borne=+%d"
                 % (imm["extra_opcodes_required"],
                    imm["counterfactual_dup_points"]))
    lines.append("")
    lines.append("Redesign opcode variants:")
    lines.append("  base (no modifiers, no guard variants)      %4d"
                 % out["base_opcode_points"])
    lines.append("  + guard-presence variants                   %4d"
                 % out["guard_presence_variants"]["points"])
    lines.append("  + modifier-presence variants                %4d"
                 % out["modifier_presence_variants"]["points"])
    lines.append("  = redesign semantic total                   %4d / 256"
                 % out["redesign_total"])
    lines.append("  + O-slot EMPTY sentinel (0xB1, R-1/R-12)    %4d"
                 % out["sentinel_used"])
    lines.append("  = allocated incl. sentinel                  %4d / 256"
                 % out["allocation_used"])
    lines.append("  free reserved (0xB2..0xFF)                  %4d"
                 % out["free_opcode_count"])
    cf = out["modifier_full_opcode_variants_counterfactual"]
    lines.append("  counterfactual full modifier combos as opcodes:"
                 " total %d / 256 (overflow +%d)"
                 % (cf["total_with_base"], cf["overflow_over_256"]))
    for rng in ("base", "guard_variant", "modifier_variant", "sentinel_o"):
        es = [e for e in out["allocation_entries"] if e["range"] == rng]
        lines.append("  allocation %-16s codes 0x%02X..0x%02X (%d)"
                     % (rng, es[0]["opcode"], es[-1]["opcode"], len(es)))
    lines.append("  free opcode range: 0x%02X..0xFF (%d codes; reserved for "
                 "future V/M/A, 0xB2-0xFF ILLEGAL in v1.0)"
                 % (out["free_opcode_range"][0], out["free_opcode_count"]))
    d = out["d_table"]
    lines.append("")
    lines.append("D-syllable table: %d functions (opcodes 0..8); D sentinel "
                 "opcode 9; 8 state flags (not uses 4) ="
                 " %d / %d op/variant codes; %d function-size pairs; %d reserved"
                 " opcodes 10..15"
                 % (len(d["functions"]),
                    d["legal_op_variant_combos"], d["codes_total"],
                    d["function_size_pairs"], d["reserved_opcodes"]))
    lines.append("  D functions: %s"
                 % ", ".join(f["mnemonic"] for f in d["functions"]))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true",
                    help="emit machine-readable JSON instead of text")
    args = ap.parse_args()
    out = compute()
    if args.json:
        sys.stdout.write(json.dumps(out, indent=2, sort_keys=False) + "\n")
    else:
        sys.stdout.write(render_text(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
