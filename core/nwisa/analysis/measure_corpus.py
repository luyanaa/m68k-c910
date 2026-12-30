#!/usr/bin/env python3
"""Measure NWISA corpus statistics with the REAL assembler toolchain.

Assembles:
  * the frozen smoke corpus core/nwisa/tests/smoke/*/case.nwisa,
  * the generated representative programs core/nwisa/analysis/programs/*.nwisa
    (see make_programs.py; ALU-heavy / m68k-like mixes),
into Bundle IR JSON via core/nwisa/asm/assembler.py and reports quantitative
evidence for the v1.0 encoding gate redesign:

  * operand-count distribution per operation family,
  * guard frequency (overall / per family / CF vs ALU),
  * suffix modifier frequency (.be/.aq/.rl/.so),
  * literal pressure (32/64-bit literal demand, dedup, small-immediate share),
  * D-syllable eligibility,
  * auxiliary-field demand (bits/op) and bundle totals (for the X syllable),
  * syllable operand-byte utilisation (max 3 per O slot),
  * bundle/group capacity utilisation.

Usage:
    python3 core/nwisa/analysis/measure_corpus.py [--json] [--only smoke|programs]

Deterministic; imports the assembler read-only.  Python stdlib only.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict, OrderedDict

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))          # .../core
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.spec import nwisa_spec as SPEC          # noqa: E402
from nwisa.asm.assembler import assemble_file      # noqa: E402

SMOKE_GLOB = os.path.join(_CORE, "nwisa", "tests", "smoke", "*", "case.nwisa")
PROGRAM_GLOB = os.path.join(_HERE, "programs", "*.nwisa")

GEN_MNEMONICS = {"add", "sub", "and", "or", "xor", "not",
                 "sll", "srl", "sra"}
CARRY_MNEMONICS = {"add.c", "adc", "sub.c", "sbc"}
ATOMIC_MNEMONICS = {"lr", "sc"}


def base_mnemonic(mnemonic):
    # canonical IR mnemonic is e.g. 'add.d', 'cmp.lt.d', 'ld.w'.
    # Carry ops 'add.c'/'sub.c' contain a dot inside their base mnemonic.
    if mnemonic in ("add.c", "sub.c"):
        return mnemonic
    return mnemonic.split(".")[0]


def family_of(entry, mnem):
    base = base_mnemonic(mnem)
    if base in CARRY_MNEMONICS:
        return "CARRY"
    if base in ATOMIC_MNEMONICS or base.startswith("amo"):
        return "ATOMIC"
    if base == "ld":
        return "LOAD"
    if base == "st":
        return "STORE"
    if base == "ldx":
        return "LDX"
    if base == "stx":
        return "STX"
    if base == "li":
        return "LI"
    if base == "nop":
        return "NOP"
    oc = entry["op_class"]
    return {
        "INT_ALU": "ALU",
        "INT_SHIFT": "SHIFT",
        "INT_MUL": "MUL",
        "INT_DIV": "DIV",
        "PRED_OP": "PRED_LOGIC",
        "CMP_TEST": "CMP",
        "SEL_CMOV": "SEL",
        "BRANCH": "BRANCH",
        "SYSTEM": "SYSTEM",
        "BARRIER": "BARRIER",
    }.get(oc, oc)


def parse_reg_idx(val):
    m = re.match(r"^r(\d+)$", str(val or ""))
    return int(m.group(1)) if m else None


def parse_pred_idx(val):
    m = re.match(r"^p(\d+)$", str(val or ""))
    return int(m.group(1)) if m else None


def operand_byte_demand(entry, op):
    """Number of 8-bit operand bytes an operation needs in an O syllable.

    Memory operands expand to base + offset/index bytes (base_only -> 1).
    Predicate-extra fields (sel pq, carry cout/cin) are NOT counted here:
    the redesign carries them in the X auxiliary pool.  Guard is also an aux
    field.  cmp/pred-logic predicate operands ARE ordinary operand bytes.
    """
    base = base_mnemonic(op["mnemonic"])
    aux_pred_positions = set()
    if base == "sel":
        # operands: rd, pq, ra, rb -> pq moves to auxiliary pool
        aux_pred_positions = {1}
    elif base in ("add.c", "sub.c"):
        # rd, cout, ra, rb -> cout moves to aux
        aux_pred_positions = {1}
    elif base in ("adc", "sbc"):
        # rd, cout, ra, rb, cin -> cout and cin move to aux
        aux_pred_positions = {1, 4}
    demand = 0
    for idx, opnd in enumerate(op["operands"]):
        if idx in aux_pred_positions:
            continue
        k = opnd["kind"]
        if k == SPEC.KIND_MEM:
            val = opnd["value"]
            mode = val.get("mode")
            demand += 1 if mode == "base_only" else 2
        else:
            demand += 1
    return demand


def aux_bits_demand(entry, op):
    """Redesign auxiliary-syllable demand in bit-packed bits (comparison)."""
    base = base_mnemonic(op["mnemonic"])
    bits = 0
    if op.get("guard") is not None:
        bits += 5                      # guard predicate index p0..p31
    if base == "sel":
        bits += 5                      # pq selector predicate
    if base in ("add.c", "sub.c"):
        bits += 5                      # cout predicate destination
    if base in ("adc", "sbc"):
        bits += 10                     # cout + cin predicates
    if op.get("suffixes"):
        bits += 3                      # be(1)+ord(2) modifier field
    return bits


def aux_bytes_demand(entry, op):
    """Byte-aligned primary X demand: 1 byte per predicate/mod field;
    adc/sbc = 2 bytes (cout, cin); overflow contract 4 bytes per X syllable."""
    base = base_mnemonic(op["mnemonic"])
    by = 0
    if op.get("guard") is not None:
        by += 1
    if base == "sel":
        by += 1
    if base in ("add.c", "sub.c"):
        by += 1
    if base in ("adc", "sbc"):
        by += 2
    if op.get("suffixes"):
        by += 1
    return by


def literal_demand(op):
    """Return (list_of_(width_bits,value), raw_literal_words).

    Encoding rules (gate c): immediate values in the R5' signed 6-bit domain
    [-32,31] are SIMM (free in operand byte).  Other 32-bit-range values use
    one 32-bit literal; 64-bit values use a pair of words.  Labels/relocation
    targets use a 32-bit literal (branch offset).
    """
    base = base_mnemonic(op["mnemonic"])
    lits = []
    words = 0
    for opnd in op["operands"]:
        k = opnd["kind"]
        if k == SPEC.KIND_IMM:
            v = opnd["value"]
            if -32 <= v <= 31:
                continue
            if base in ("sll", "srl", "sra") and 0 <= v <= 63:
                # R5' sign-extended 6-bit field: low 6 bits equal the field
                # bits, so shift amounts 0..63 are free SIMM.
                continue
            if -(1 << 31) <= v <= (1 << 31) - 1:
                lits.append((32, v))
                words += 1
            else:
                lits.append((64, v))
                words += 2
        elif k == SPEC.KIND_LABEL:
            lits.append((32, ("label", opnd["value"])))
            words += 1
        elif k == SPEC.KIND_MEM:
            val = opnd["value"]
            if val.get("mode") == "base_imm":
                disp = val.get("disp", 0)
                if not (-32 <= disp <= 31):
                    lits.append((32, disp))
                    words += 1
    return lits, words


def d_eligible(entry, op, require_window=True):
    """Is this operation eligible for a D8 half-syllable?

    require_window=True checks the frozen D8 register window r0-r7 / SIMM 0-7
    (real current operands).  require_window=False checks duplex capability
    ignoring GPR index (a compiler with D-window register allocation could
    place those GPRs in r0-r7; V0-E2 parameter p).
    """
    base = base_mnemonic(op["mnemonic"])
    if base not in GEN_MNEMONICS:
        return False
    if op.get("guard") is not None:
        return False
    if op.get("suffixes"):
        return False
    parts = op["mnemonic"].split(".")
    if len(parts) < 2 or parts[1] not in ("w", "d"):
        return False
    opnds = op["operands"]
    if len(opnds) > 3:
        return False
    lits, _ = literal_demand(op)
    if lits:
        return False
    for o in opnds:
        k = o["kind"]
        if k == SPEC.KIND_ARCH_REG:
            idx = parse_reg_idx(o["value"])
            if idx is None or idx > 63:
                return False
            if require_window and idx > 7:
                return False
        elif k == SPEC.KIND_IMM:
            v = o["value"]
            if not (0 <= v <= 7):      # D 3-bit SIMM domain 0..7 (draft)
                return False
        else:
            return False               # temp / pred / mem / fpr not in D
    return True


def is_small_imm(op):
    vals = []
    for o in op["operands"]:
        if o["kind"] == SPEC.KIND_IMM:
            vals.append(o["value"])
        elif o["kind"] == SPEC.KIND_MEM and o["value"].get("mode") == "base_imm":
            vals.append(o["value"].get("disp", 0))
    return vals


def analyze_program(ir, src_name):
    stats = {
        "source": src_name,
        "bundles": 0,
        "ops": 0,
        "groups": 0,
        "family_ops": Counter(),
        "family_operand_hist": defaultdict(Counter),
        "operand_hist_all": Counter(),
        "guards": 0,
        "guard_by_family": Counter(),
        "guard_alu": 0,
        "guard_cf": 0,
        "modifiers": Counter(),
        "modifier_ops": 0,
        "literal_ops": 0,
        "literal_words_raw": 0,
        "literal_words_dedup": 0,
        "literal64": 0,
        "literal32": 0,
        "literal_dedup_events": 0,
        "small_imm_values": Counter(),
        "imm_values": Counter(),
        "aux_bits_hist": Counter(),
        "aux_bits_by_family": Counter(),
        "aux_total_bits": 0,
        "aux_bytes_hist": Counter(),
        "aux_total_bytes": 0,
        "ops_with_aux": 0,
        "operand_byte_demand_hist": Counter(),
        "operand_bytes_total": 0,
        "max_operand_byte_demand": 0,
        "d_eligible_ops": 0,
        "d_capable_ops": 0,
        "ops_per_bundle": [],
        "groups_per_bundle": [],
        "ops_per_group": [],
        "max_ops_per_bundle": 0,
        "max_groups_per_bundle": 0,
        "max_ops_per_group": 0,
    }
    for bundle in ir.get("bundles", []):
        stats["bundles"] += 1
        groups = bundle.get("groups", [])
        stats["groups"] += len(groups)
        b_ops = 0
        b_lits_raw = 0
        lit_keys = OrderedDict()
        for group in groups:
            ops = group.get("ops", [])
            stats["ops_per_group"].append(len(ops))
            stats["max_ops_per_group"] = max(stats["max_ops_per_group"], len(ops))
            b_ops += len(ops)
            for op in ops:
                stats["ops"] += 1
                entry, cond, size = SPEC.resolve_mnemonic(op["mnemonic"])
                mnem = op["mnemonic"]
                fam = family_of(entry, mnem)
                stats["family_ops"][fam] += 1
                n_explicit = len(op["operands"])
                n_fields = n_explicit + (1 if op.get("guard") is not None else 0)
                stats["operand_hist_all"][n_explicit] += 1
                stats["family_operand_hist"][fam][n_fields] += 1

                if op.get("guard") is not None:
                    stats["guards"] += 1
                    stats["guard_by_family"][fam] += 1
                    if entry["is_cf"]:
                        stats["guard_cf"] += 1
                    else:
                        stats["guard_alu"] += 1
                for sfx in (op.get("suffixes") or {}):
                    if sfx in SPEC.SUFFIX_MODIFIERS:
                        stats["modifiers"][sfx] += 1
                if op.get("suffixes"):
                    stats["modifier_ops"] += 1

                lits, words = literal_demand(op)
                if lits:
                    stats["literal_ops"] += 1
                    stats["literal_words_raw"] += words
                    b_lits_raw += words
                    for width, val in lits:
                        if width == 64:
                            stats["literal64"] += 1
                        else:
                            stats["literal32"] += 1
                        key = (width, val)
                        lit_keys[key] = width
                for v in is_small_imm(op):
                    stats["imm_values"][v] += 1
                    if -32 <= v <= 31:
                        stats["small_imm_values"][v] += 1

                ab = aux_bits_demand(entry, op)
                aby = aux_bytes_demand(entry, op)
                stats["aux_bits_hist"][ab] += 1
                stats["aux_bytes_hist"][aby] += 1
                stats["aux_bits_by_family"][fam] += ab
                stats["aux_total_bits"] += ab
                stats["aux_total_bytes"] += aby
                if ab:
                    stats["ops_with_aux"] += 1

                demand = operand_byte_demand(entry, op)
                stats["operand_byte_demand_hist"][demand] += 1
                stats["operand_bytes_total"] += demand
                stats["max_operand_byte_demand"] = max(
                    stats["max_operand_byte_demand"], demand)

                if d_eligible(entry, op, require_window=True):
                    stats["d_eligible_ops"] += 1
                if d_eligible(entry, op, require_window=False):
                    stats["d_capable_ops"] += 1
        dedup_words = sum(2 if w == 64 else 1 for (w, _v) in lit_keys)
        stats["literal_words_dedup"] += dedup_words
        stats["literal_dedup_events"] += (b_lits_raw - dedup_words)
        stats["ops_per_bundle"].append(b_ops)
        stats["groups_per_bundle"].append(len(groups))
        stats["max_ops_per_bundle"] = max(stats["max_ops_per_bundle"], b_ops)
        stats["max_groups_per_bundle"] = max(
            stats["max_groups_per_bundle"], len(groups))
    return stats


def aggregate(stats_list, label):
    out = {
        "label": label,
        "sources": len(stats_list),
        "bundles": 0,
        "ops": 0,
        "groups": 0,
        "family_ops": Counter(),
        "family_operand_hist": defaultdict(Counter),
        "operand_hist_all": Counter(),
        "guards": 0,
        "guard_by_family": Counter(),
        "guard_alu": 0,
        "guard_cf": 0,
        "modifiers": Counter(),
        "modifier_ops": 0,
        "literal_ops": 0,
        "literal_words_raw": 0,
        "literal_words_dedup": 0,
        "literal64": 0,
        "literal32": 0,
        "literal_dedup_events": 0,
        "small_imm_values": Counter(),
        "imm_values": Counter(),
        "aux_bits_hist": Counter(),
        "aux_bits_by_family": Counter(),
        "aux_total_bits": 0,
        "aux_bytes_hist": Counter(),
        "aux_total_bytes": 0,
        "ops_with_aux": 0,
        "operand_byte_demand_hist": Counter(),
        "operand_bytes_total": 0,
        "max_operand_byte_demand": 0,
        "d_eligible_ops": 0,
        "d_capable_ops": 0,
        "ops_per_bundle": [],
        "groups_per_bundle": [],
        "ops_per_group": [],
        "max_ops_per_bundle": 0,
        "max_groups_per_bundle": 0,
        "max_ops_per_group": 0,
    }
    for s in stats_list:
        for k, v in s.items():
            if isinstance(v, Counter):
                out[k].update(v)
            elif isinstance(v, defaultdict):
                for kk, cc in v.items():
                    out[k][kk].update(cc)
            elif isinstance(v, list):
                out[k].extend(v)
            elif isinstance(v, int):
                if k in ("max_ops_per_bundle", "max_groups_per_bundle",
                         "max_ops_per_group", "max_operand_byte_demand"):
                    out[k] = max(out[k], v)
                else:
                    out[k] += v
    return out


def build_markdown_report(results):
    lines = []
    for key, agg in results.items():
        ops = agg["ops"] or 1
        lines.append("== %s ==" % agg["label"])
        lines.append("sources=%d bundles=%d groups=%d ops=%d ops/bundle=%.2f "
                     "groups/bundle=%.2f max_ops/bundle=%d max_ops/group=%d "
                     "max_groups/bundle=%d"
                     % (agg["sources"], agg["bundles"], agg["groups"],
                        agg["ops"], agg["ops"] / max(agg["bundles"], 1),
                        agg["groups"] / max(agg["bundles"], 1),
                        agg["max_ops_per_bundle"], agg["max_ops_per_group"],
                        agg["max_groups_per_bundle"]))
        lines.append("")
        lines.append("family distribution and operand-field count (explicit + guard):")
        lines.append("  family       ops   %ops   operand-field histogram")
        for fam in sorted(agg["family_ops"], key=lambda f: (-agg["family_ops"][f], f)):
            c = agg["family_ops"][fam]
            hist = ", ".join("%d:%d" % (n, cn)
                             for n, cn in sorted(agg["family_operand_hist"][fam].items()))
            lines.append("  %-12s %5d %5.1f%%  %s"
                         % (fam, c, 100.0 * c / ops, hist))
        lines.append("")
        g = agg["guards"]
        lines.append("guards: %d (%.2f%% of ops) [ALU/data=%d CF=%d]; "
                     "by family: %s"
                     % (g, 100.0 * g / ops, agg["guard_alu"], agg["guard_cf"],
                        ", ".join("%s=%d" % (k, v)
                                  for k, v in sorted(agg["guard_by_family"].items()))))
        mods = ", ".join("%s=%d" % (k, v)
                         for k, v in sorted(agg["modifiers"].items()))
        lines.append("modifiers: %d ops carry >=1 suffix (%.2f%%); %s"
                     % (agg["modifier_ops"], 100.0 * agg["modifier_ops"] / ops,
                        mods or "none"))
        lines.append("literals: %d/%d ops need literal (%.2f%%); raw words=%d, "
                     "dedup words=%d (dedup saved %d words); 32b=%d 64b=%d"
                     % (agg["literal_ops"], ops,
                        100.0 * agg["literal_ops"] / ops,
                        agg["literal_words_raw"], agg["literal_words_dedup"],
                        agg["literal_dedup_events"],
                        agg["literal32"], agg["literal64"]))
        imm_total = sum(agg["imm_values"].values()) or 1
        small = sum(v for v in agg["small_imm_values"].values()
                    if -32 <= v <= 31)
        mid = sum(v for v in agg["imm_values"].values() if 32 <= v <= 63)
        lines.append("immediates: total=%d in[-32,31]=%d (%.1f%%) "
                     "in[32,63]=%d (%.1f%%)"
                     % (imm_total, small, 100.0 * small / imm_total,
                        mid, 100.0 * mid / imm_total))
        aux_hist = ", ".join("%db:%d" % (b, c)
                             for b, c in sorted(agg["aux_bits_hist"].items()))
        bytes_hist = ", ".join("%dB:%d" % (b, c)
                              for b, c in sorted(agg["aux_bytes_hist"].items()))
        lines.append("aux demand (redesign): packed=%d bits (%.2f b/op); "
                     "byte-aligned primary=%d bytes (%.2f B/op); "
                     "ops_with_aux=%.1f%%; packed hist %s; byte hist %s"
                     % (agg["aux_total_bits"],
                        agg["aux_total_bits"] / ops,
                        agg["aux_total_bytes"],
                        agg["aux_total_bytes"] / ops,
                        100.0 * agg["ops_with_aux"] / ops, aux_hist,
                        bytes_hist))
        byfam = ", ".join("%s=%d" % (k, v)
                          for k, v in sorted(agg["aux_bits_by_family"].items())
                          if v)
        lines.append("  aux bits by family: %s" % byfam)
        obh = ", ".join("%db:%d" % (n, c)
                        for n, c in sorted(agg["operand_byte_demand_hist"].items()))
        lines.append("O operand-byte demand: max=%d, avg=%.2f bytes/op; hist %s"
                     % (agg["max_operand_byte_demand"],
                        agg["operand_bytes_total"] / ops, obh))
        lines.append("D8-eligible (in r0-r7/SIMM0-7 window): %d/%d ops (%.1f%%); "
                     "D-capable ignoring GPR window (UPPER BOUND; assumes all "
                     "64 GPRs allocatable to r0-r7): %d/%d (%.1f%%)"
                     % (agg["d_eligible_ops"], ops,
                        100.0 * agg["d_eligible_ops"] / ops,
                        agg["d_capable_ops"], ops,
                        100.0 * agg["d_capable_ops"] / ops))
        lines.append("")
        for src in agg.get("_sources", []):
            so = src["ops"] or 1
            lines.append("  source %-24s ops=%4d guards=%4.1f%% mod_ops=%4.1f%% "
                         "lit_ops=%4.1f%% aux_b/op=%.2f ops/b=%.2f max_ops/b=%d "
                         "max_ops/g=%d D-capable(UB)=%.1f%% auxB/op=%.2f"
                         % (src["source"], src["ops"],
                            100.0 * src["guards"] / so,
                            100.0 * src["modifier_ops"] / so,
                            100.0 * src["literal_ops"] / so,
                            src["aux_total_bits"] / so,
                            src["ops"] / max(src["bundles"], 1),
                            src["max_ops_per_bundle"],
                            src["max_ops_per_group"],
                            100.0 * src["d_capable_ops"] / so,
                            src["aux_total_bytes"] / so))
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only", choices=("smoke", "programs"), default=None)
    args = ap.parse_args()

    groups = []
    if args.only in (None, "smoke"):
        groups.append(("smoke", sorted(glob.glob(SMOKE_GLOB))))
    if args.only in (None, "programs"):
        groups.append(("programs", sorted(glob.glob(PROGRAM_GLOB))))

    results = OrderedDict()
    raw = OrderedDict()
    for label, paths in groups:
        per = []
        for path in paths:
            res = assemble_file(path)
            if not res["ok"]:
                sys.stderr.write("ASSEMBLE FAIL %s: %s\n"
                                 % (path, [str(e) for e in res["errors"]]))
                return 2
            ir = json.loads(res["ir_json"])
            src_name = os.path.basename(path)
            if src_name == "case.nwisa":
                src_name = os.path.basename(os.path.dirname(path)) + "/case.nwisa"
            per.append(analyze_program(ir, src_name))
        agg = aggregate(per, label)
        agg["_sources"] = per
        if label == "programs":
            agg["label"] = ("programs (SYNTHETIC representative proxies; "
                            "not real NWISA compiler/DBT)")
        results[label] = agg
        raw[label] = {"per_source": per, "aggregate": agg}

    if args.json:
        # Counter/OrderedDict serialisation helper
        def conv(o):
            if isinstance(o, (Counter, OrderedDict, dict)):
                return {str(k): conv(v) for k, v in o.items()}
            if isinstance(o, defaultdict):
                return {str(k): conv(v) for k, v in o.items()}
            if isinstance(o, list):
                return [conv(x) for x in o]
            return o
        sys.stdout.write(json.dumps(conv(raw), indent=2) + "\n")
    else:
        sys.stdout.write(build_markdown_report(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
