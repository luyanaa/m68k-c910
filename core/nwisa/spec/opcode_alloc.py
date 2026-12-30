#!/usr/bin/env python3
"""Canonical NWISA v1.0 opcode allocation — FROZEN fact source.

Extracted from analysis/opcode_budget.py into the spec layer (2026-12-30):
the allocation is part of the v1.0 encoding freeze, so its logic belongs in
spec/ beside catalog_draft.py, not in analysis/.  The analysis script
re-exports these functions and adds counting/report rendering on top.

Deterministic; imports nwisa_spec.py read-only.  Python stdlib only.
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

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


