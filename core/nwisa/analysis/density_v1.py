#!/usr/bin/env python3
"""Density validation of the v1.0 encoding redesign vs the T4 baseline.

Reproduces the V0-E2 benchmark mixes with the exact T4 prototype
(core/generator/nwisa_enc_proto.py imported read-only) and packs the same
synthetic operation stream through the redesigned catalog
(catalog_draft.py: O/D/X/L slots, auxiliary X pool, revised coverage).

Reports per (mix, p_dup):
  * T4 baseline bpo (V0-E2 numbers: ALU-heavy 41.79..38.11,
    m68k-like 47.00..44.87),
  * redesign on unaugmented ops (isolates catalog coverage changes),
  * redesign final with measured realistic guard/modifier/carry aux demand
    (corpus rates from measure_corpus.py output; parameters documented),
  * aux demand fraction and W-syllable alternative lower-bound penalty,
  * pad%, dpx%, literal words, aux bits/op,
  * a guard-frequency sensitivity table at p_dup=0.5.

Usage:
    python3 core/nwisa/analysis/density_v1.py [--n 4000] [--seed 1234]
        [--guard-sweep 0.05,0.10,0.15]

Deterministic; Python stdlib only.  Reads nwisa_enc_proto.py +
catalog_draft.py + nwisa_spec.py read-only.
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import os
import sys
from collections import Counter
from dataclasses import dataclass, field

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))          # .../core
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import catalog_draft as CAT  # noqa: E402


def _load_proto():
    path = os.path.join(_CORE, "generator", "nwisa_enc_proto.py")
    spec = importlib.util.spec_from_file_location("nwisa_enc_proto", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PROTO = _load_proto()

# Measured corpus guard/modifier/carry frequencies for the representative
# mixes (see measure_corpus.py per-source output, programs/*.nwisa):
#   alu_heavy.nwisa : guards 14.4%, modifier ops 4.4%, carry 8/319=2.5%
#   m68k_like.nwisa : guards 10.4%, modifier ops 7.1%, carry 8/326=2.5%
# Carries are rare overall; model conversion of OTHER ops at the measured
# overall rate.  These are explicit assumptions (no NWISA compiler exists
# yet); the guard sensitivity sweep shows the dependence.
MIX_RATES = {
    "ALU-heavy": {"guard": 0.144, "modifier": 0.044, "carry": 0.025},
    "m68k-like": {"guard": 0.104, "modifier": 0.071, "carry": 0.025},
}

D_ELIGIBLE_KINDS = {"ALU", "SHIFT", "MOV"}
GUARDABLE_KINDS = {"ALU", "SHIFT", "MOV", "BRANCH"}
MEM_KINDS = {"LOAD", "STORE"}


@dataclass
class AOp:
    kind: str
    operands: list
    lit_bits: int = 0
    lit_value: object = None
    dup_ok: bool = True
    guard: bool = False
    modifier: bool = False
    aux_bits: int = 0
    extra_gpr_operands: int = 0

    def temps(self):
        return sum(1 for o in self.operands if o.cls == "TEMP")

    def n_operand_bytes(self):
        return len(self.operands) + self.extra_gpr_operands


def augment_ops(proto_ops, mix, seed, rates):
    """Attach guard/modifier/carry auxiliary demands to proto ops.

    Uses the prototype's deterministic hash so assignments do not consume the
    operation-generation RNG (and are reproducible).
    """
    n = len(proto_ops)
    g = rates.get("guard", 0.0)
    m = rates.get("modifier", 0.0)
    c = rates.get("carry", 0.0)
    n_guard_elig = sum(1 for op in proto_ops if op.kind in GUARDABLE_KINDS)
    n_mem_elig = sum(1 for op in proto_ops if op.kind in MEM_KINDS)
    n_other = sum(1 for op in proto_ops if op.kind == "OTHER")
    g_adj = (g * n / n_guard_elig) if n_guard_elig else 0.0
    m_adj = (m * n / n_mem_elig) if n_mem_elig else 0.0
    c_adj = (c * n / n_other) if n_other else 0.0

    out = []
    for i, op in enumerate(proto_ops):
        aux = 0
        guard = False
        mod = False
        extra_gpr = 0
        if op.kind in GUARDABLE_KINDS:
            h = PROTO._unit_hash(i, seed, salt=11)
            if h < g_adj:
                guard = True
                aux += 5
        if op.kind in MEM_KINDS:
            h = PROTO._unit_hash(i, seed, salt=23)
            if h < m_adj:
                mod = True
                aux += 3
        if op.kind == "SEL":
            aux += 5                       # pq in auxiliary pool
        if op.kind == "OTHER":
            h = PROTO._unit_hash(i, seed, salt=37)
            if h < c_adj:
                extra_gpr = 1              # payload rd,ra,rb (proto has 2 regs)
                h2 = PROTO._unit_hash(i, seed, salt=41)
                aux += 5 if h2 < 0.65 else 10  # add.c/sub.c vs adc/sbc
        out.append(AOp(op.kind, op.operands, op.lit_bits, op.lit_value,
                       op.dup_ok, guard, mod, aux, extra_gpr))
    return out


def _D_eligible(op):
    if op.kind not in D_ELIGIBLE_KINDS:
        return False
    if not op.dup_ok:
        return False
    if op.aux_bits:
        return False
    if op.lit_bits:
        return False
    if len(op.operands) > 3:
        return False
    for o in op.operands:
        if o.cls == "GPR" and o.idx < 8:
            continue
        if o.cls == "SIMM" and o.idx < 8:
            continue
        return False
    return True


def _canonical_lit_width(value):
    if -(1 << 31) <= value <= (1 << 31) - 1:
        return 32
    return 64


def _lit_words(lit_dict):
    """lit_dict: value -> proto lit_bits (max seen). Canonical counts."""
    words = 0
    for val, bits in lit_dict.items():
        if val is None:
            continue
        w = _canonical_lit_width(val)
        words += 2 if w == 64 else 1
    return words


def _lit_fits_index(lit_dict, nL):
    if nL > CAT.CAPACITY["max_literal_slots"]:
        return False
    words = _lit_words(lit_dict)
    if words > nL:
        return False
    # canonical layout: 64-bit pairs at even indices 0,2,... then 32-bit.
    # max base index must be <= 7 (3-bit LIT-ref index).
    p64 = sum(1 for v in lit_dict if v is not None and
              _canonical_lit_width(v) == 64)
    n32 = sum(1 for v in lit_dict if v is not None and
              _canonical_lit_width(v) == 32)
    max_idx = max(2 * p64 - 2 if p64 else 0, 2 * p64 + n32 - 1 if n32 else 0)
    return max_idx <= 7


@dataclass
class PackResult:
    total_bits: int = 0
    bundles: int = 0
    ops: int = 0
    padding_bits: int = 0
    d_ops: int = 0
    lit_words: int = 0
    aux_ops: int = 0
    aux_bits: int = 0
    x_slots_used: int = 0
    fmt_hist: Counter = field(default_factory=Counter)

    @property
    def bpo(self):
        return self.total_bits / self.ops

    @property
    def pad_frac(self):
        return self.padding_bits / self.total_bits if self.total_bits else 0.0


def pack_v1(formats, ops, temp_limit=16, dup_window=8):
    """Greedy prefix packer for O/D/X/L formats."""
    n_ops = len(ops)
    # per-format precomputed slot counts
    fdata = []
    for f in formats:
        fdata.append((f, f["nO"], f["nD"], f["nX"], f["nL"],
                      f["bundle_bits"], f["payload_slots"]))
    max_prefix = max(f["max_ops"] for f in formats)
    start = 0
    res = PackResult()
    while start < n_ops:
        lim = min(max_prefix, n_ops - start)
        mustO = [0] * (lim + 1)
        canD = [0] * (lim + 1)
        temps = [0] * (lim + 1)
        auxsum = [0] * (lim + 1)
        ausops = [0] * (lim + 1)
        litdict = [{} for _ in range(lim + 1)]
        cur_lit = {}
        for i in range(1, lim + 1):
            op = ops[start + i - 1]
            mustO[i] = mustO[i - 1]
            canD[i] = canD[i - 1]
            temps[i] = temps[i - 1] + op.temps()
            auxsum[i] = auxsum[i - 1] + op.aux_bits
            ausops[i] = ausops[i - 1] + (1 if op.aux_bits else 0)
            if op.lit_bits:
                cur_lit = dict(cur_lit)
                cur_lit[op.lit_value] = max(cur_lit.get(op.lit_value, 0),
                                            op.lit_bits)
            litdict[i] = cur_lit
            if _D_eligible(op):
                canD[i] += 1
            else:
                mustO[i] += 1
        best = None
        for f, nO, nD, nX, nL, bits, payload in fdata:
            max_m = min(nO + 2 * nD, lim)
            for m in range(max_m, 0, -1):
                if temps[m] > temp_limit:
                    continue
                if auxsum[m] > 32 * nX:
                    continue
                if not _lit_fits_index(litdict[m], nL):
                    continue
                d_used = min(nD, canD[m] // 2)
                leftover = canD[m] - 2 * d_used
                o_used = mustO[m] + leftover
                if o_used > nO:
                    continue
                key = (round(bits / m, 6), -m, bits)
                if best is None or key < best[0]:
                    best = (key, f, m, d_used, o_used, litdict[m])
                break
        if best is None:
            raise RuntimeError("redesign catalog cannot encode op %d (kind=%s "
                               "aux=%d lit=%s temps=%d)"
                               % (start, ops[start].kind,
                                  ops[start].aux_bits, ops[start].lit_value,
                                  ops[start].temps()))
        _, f, m, d_used, o_used, ldict = best
        lit_w = _lit_words(ldict)
        prefix = ops[start:start + m]
        aux_bits = sum(op.aux_bits for op in prefix)
        x_used = 0 if aux_bits == 0 else math.ceil(aux_bits / 32)
        used_slots = o_used + d_used + x_used + lit_w
        res.total_bits += f["bundle_bits"]
        res.bundles += 1
        res.ops += m
        res.padding_bits += (f["payload_slots"] - used_slots) * 32
        res.d_ops += 2 * d_used
        res.lit_words += lit_w
        res.aux_ops += sum(1 for op in prefix if op.aux_bits)
        res.aux_bits += aux_bits
        res.x_slots_used += x_used
        res.fmt_hist[f["fmt"]] += 1
        start += m
    assert res.ops == n_ops
    return res


def run_one(mix, p, n, seed, rates):
    proto_ops = PROTO.gen_ops(mix, n, seed, p, PROTO.TEMP_ARCH_CAP)
    freeze = PROTO.make_freeze_catalog()
    r_t4 = PROTO.fast_pack("T4", freeze, proto_ops, mix, p,
                           PROTO.TEMP_ARCH_CAP)
    # unaugmented redesign (catalog coverage delta only)
    unaug = [AOp(op.kind, op.operands, op.lit_bits, op.lit_value, op.dup_ok)
             for op in proto_ops]
    redes_fmts = CAT.make_formats()
    r_cat = pack_v1(redes_fmts, unaug, PROTO.TEMP_ARCH_CAP)
    aug = augment_ops(proto_ops, mix, seed, rates)
    r_fin = pack_v1(redes_fmts, aug, PROTO.TEMP_ARCH_CAP)
    return {
        "t4_bpo": r_t4.bpo, "t4_pad": 100.0 * r_t4.padding_bits / r_t4.total_bits,
        "t4_dpx": 100.0 * r_t4.duplex_fraction,
        "t4_ops": r_t4.bundle_sizes, "t4_litw": r_t4.literal_words,
        "cat_bpo": r_cat.bpo, "cat_pad": 100.0 * r_cat.pad_frac,
        "cat_dpx": 100.0 * r_cat.d_ops / r_cat.ops,
        "cat_litw": r_cat.lit_words,
        "fin_bpo": r_fin.bpo, "fin_pad": 100.0 * r_fin.pad_frac,
        "fin_dpx": 100.0 * r_fin.d_ops / r_fin.ops,
        "fin_litw": r_fin.lit_words,
        "aux_ops_frac": r_fin.aux_ops / r_fin.ops,
        "aux_bits_per_op": r_fin.aux_bits / r_fin.ops,
        "x_slots_used": r_fin.x_slots_used,
        "x_slots_per_op": r_fin.x_slots_used / r_fin.ops,
        "fin_fmt_hist": r_fin.fmt_hist,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--guard-sweep", default="0.05,0.10,0.15")
    args = ap.parse_args()
    errs = CAT.validate_catalog()
    if errs:
        sys.stderr.write("catalog draft invalid: %s\n" % errs)
        return 2
    p_values = [0.0, 0.25, 0.5, 0.75, 1.0]
    print("v1.0 encoding redesign density validation (n=%d, seed=%d)"
          % (args.n, args.seed))
    print("T4 baseline = V0-E2 freeze-candidate catalog (unsafe: no guard/mod/"
          "wide carrier)")
    print("redesign = catalog_draft.py 16 formats O/D/X/L; aux demand rates ="
          " measured corpus: %s" % MIX_RATES)
    for mix in PROTO.MIXES:
        rates = MIX_RATES[mix]
        print("\n--- mix: %s ---" % mix)
        print(" p    T4_bpo  T4_pad% T4_dpx% | cat_bpo  fin_bpo  fin_pad% "
              "fin_dpx% | aux_ops% aux_b/op x_slots/op | d_bpo(cat-T4)")
        for p in p_values:
            r = run_one(mix, p, args.n, args.seed, rates)
            print("%4.2f  %6.2f  %6.2f  %5.1f | %7.2f  %7.2f  %7.2f  %6.1f | "
                  "%7.1f %8.2f %9.2f | %+7.2f / %+7.2f"
                  % (p, r["t4_bpo"], r["t4_pad"], r["t4_dpx"],
                     r["cat_bpo"], r["fin_bpo"], r["fin_pad"], r["fin_dpx"],
                     100.0 * r["aux_ops_frac"], r["aux_bits_per_op"],
                     r["x_slots_per_op"],
                     r["cat_bpo"] - r["t4_bpo"],
                     r["fin_bpo"] - r["t4_bpo"]))
    print("\nGuard-frequency sensitivity at p_dup=0.5 "
          "(modifier/carry rates held at measured values):")
    print("mix        guard%   bpo    pad%   aux_b/op  W_alt_lb_delta(b/op)")
    sweep = [float(x) for x in args.guard_sweep.split(",") if x.strip()]
    for mix in PROTO.MIXES:
        base_rates = dict(MIX_RATES[mix])
        for gv in sweep:
            rr = dict(base_rates)
            rr["guard"] = gv
            r = run_one(mix, 0.5, args.n, args.seed, rr)
            # W alternative lower bound: each aux-bearing op would need a
            # 64-bit wide syllable (2 payload slots) instead of sharing X.
            # Extra vs redesign X: 32*aux_ops - 32*x_slots_used, per op.
            w_delta = (32.0 * r["aux_ops_frac"] * r_ops_count(args, mix)
                       - 32.0 * r["x_slots_used"]) / r_ops_count(args, mix)
            print("%-10s %5.1f%%  %6.2f %5.1f %9.2f  %+8.2f"
                  % (mix, 100.0 * gv, r["fin_bpo"], r["fin_pad"],
                     r["aux_bits_per_op"], w_delta))
        # measured corpus rate row for this mix
        r = run_one(mix, 0.5, args.n, args.seed, base_rates)
        w_delta = (32.0 * r["aux_ops_frac"] * r_ops_count(args, mix)
                   - 32.0 * r["x_slots_used"]) / r_ops_count(args, mix)
        print("%-10s %5.1f%%  %6.2f %5.1f %9.2f  %+8.2f  <- measured"
              % (mix, 100.0 * base_rates["guard"], r["fin_bpo"],
                 r["fin_pad"], r["aux_bits_per_op"], w_delta))
    print("\nMechanism delta decomposition (p_dup=0.5):")
    for mix in PROTO.MIXES:
        r = run_one(mix, 0.5, args.n, args.seed, MIX_RATES[mix])
        print("  %-10s catalog-fix delta=%+6.2f b/op; aux/guard/mod delta="
              "%+6.2f b/op; T4->redesign total=%+6.2f b/op"
              % (mix, r["cat_bpo"] - r["t4_bpo"],
                 r["fin_bpo"] - r["cat_bpo"],
                 r["fin_bpo"] - r["t4_bpo"]))
    return 0


def r_ops_count(args, mix):
    # n ops encoded = n (prefix packer never drops ops)
    return args.n


if __name__ == "__main__":
    sys.exit(main())
