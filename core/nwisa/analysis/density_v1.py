#!/usr/bin/env python3
"""Density validation of the v1.0 encoding redesign vs the T4 baseline.

Amendment round:
  * B-1: X auxiliary fields modeled in three variants and compared honestly:
      - "bitpacked"  : original global bit-packed sequential stream (10-12 mux);
      - "byte_aligned": PRIMARY - one 8-bit lane per predicate/modifier field
                        (adc/sbc = 2 lanes); contiguous across X syllables;
      - "lane_split" : HYBRID - fixed byte lanes: bits[4:0]=5-bit predicate
                       subfield, bits[7:5]=3-bit modifier subfield; independent
                       ordinal streams co-located in a lane (bounded byte mux);
      - "word_local" : alternative bit-packed-within-32-bit-word (reported for
                       comparison; serial packing state, not preferred).
  * M-1/R-2: D duplex capture modeled optimistically and constrained
    (adjacent stream ops + R6 same-group RAW/WAW + canonical low/high order);
    constrained is labeled as an UPPER BOUND because suffix/group constraints
    beyond the modeled subset are not represented.  R-1 sentinels are counted
    explicitly (unused O/D slots filled with EMPTY; padding bits unchanged).
  * B-2: density tables are re-run with the amended short-X catalog in
    catalog_draft.py; tail workloads are measured by tail_density.py.
  * R-12: li is an assembler pseudo only (never encoded); this density model
    never counted a distinct li opcode (proto mixes use MOV/OTHER/ALU ops),
    so removing li from the opcode allocation does NOT change density.
  * M-2: no arbitrary catalog-vs-aux decomposition; total cost vs the
    under-modeled T4 baseline is stated explicitly.

Every number is deterministic from n/seed and the V0-E2 synthetic mixes.

Usage:
    python3 core/nwisa/analysis/density_v1.py [--n 4000] [--seed 1234]
        [--guard-sweep 0.05,0.10,0.15]

Reads nwisa_enc_proto.py + catalog_draft.py + nwisa_spec.py read-only.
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
_SPEC_DIR = os.path.join(_CORE, "nwisa", "spec")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
if _SPEC_DIR not in sys.path:
    sys.path.insert(0, _SPEC_DIR)

import catalog_draft as CAT  # noqa: E402


def _load_proto():
    path = os.path.join(_CORE, "generator", "nwisa_enc_proto.py")
    spec = importlib.util.spec_from_file_location("nwisa_enc_proto", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PROTO = _load_proto()

# Measured corpus guard/modifier/carry frequencies for the representative
# SYNTHETIC programs (see measure_corpus.py per-source output).  These are not
# real NWISA compiler/DBT measurements; guard sensitivity is shown below.
MIX_RATES = {
    "ALU-heavy": {"guard": 0.144, "modifier": 0.044, "carry": 0.025},
    "m68k-like": {"guard": 0.104, "modifier": 0.071, "carry": 0.025},
}

D_ELIGIBLE_KINDS = {"ALU", "SHIFT", "MOV"}
GUARDABLE_KINDS = {"ALU", "SHIFT", "MOV", "BRANCH"}
MEM_KINDS = {"LOAD", "STORE"}
X_MODES = ("bitpacked", "word_local", "lane_split", "byte_aligned")
PRIMARY_X_MODE = "byte_aligned"

# Auxiliary record width table (bits inside a lane / packed bits)
FIELD_BITS = {
    "guard_predicate": 5,
    "sel_pq": 5,
    "carry_cout": 5,
    "carry_cin": 5,
    "modifier": 3,
}
# Byte-aligned primary: each predicate/guard field = 1 byte; adc/sbc = two
# separate byte fields (cout, cin); modifier = 1 byte.  One field per byte.
FIELD_BYTES = {
    "guard_predicate": 1,
    "sel_pq": 1,
    "carry_cout": 1,
    "carry_cin": 1,
    "modifier": 1,
}


@dataclass
class AOp:
    kind: str
    operands: list
    lit_bits: int = 0
    lit_value: object = None
    dup_ok: bool = True
    aux_fields: list = field(default_factory=list)  # [(field_name, bits)]
    extra_gpr_operands: int = 0

    def temps(self):
        return sum(1 for o in self.operands if o.cls == "TEMP")

    @property
    def has_aux(self):
        return bool(self.aux_fields)

    @property
    def aux_bits_packed(self):
        return sum(w for _n, w in self.aux_fields)

    @property
    def aux_bytes(self):
        # byte-aligned: one byte lane per field (adc/sbc have 2 fields)
        return sum(FIELD_BYTES[_n] for _n, _w in self.aux_fields)


def augment_ops(proto_ops, mix, seed, rates):
    """Attach guard/modifier/carry auxiliary field records to proto ops."""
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
        fields = []
        extra_gpr = 0
        if op.kind in GUARDABLE_KINDS:
            if PROTO._unit_hash(i, seed, salt=11) < g_adj:
                fields.append(("guard_predicate", 5))
        if op.kind in MEM_KINDS:
            if PROTO._unit_hash(i, seed, salt=23) < m_adj:
                fields.append(("modifier", 3))
        if op.kind == "SEL":
            fields.append(("sel_pq", 5))
        if op.kind == "OTHER":
            if PROTO._unit_hash(i, seed, salt=37) < c_adj:
                extra_gpr = 1
                h2 = PROTO._unit_hash(i, seed, salt=41)
                if h2 < 0.65:
                    fields.append(("carry_cout", 5))
                else:
                    fields.append(("carry_cout", 5))
                    fields.append(("carry_cin", 5))
        out.append(AOp(op.kind, op.operands, op.lit_bits, op.lit_value,
                       op.dup_ok, fields, extra_gpr))
    return out


def _D_eligible(op):
    if op.kind not in D_ELIGIBLE_KINDS:
        return False
    if not op.dup_ok:
        return False
    if op.aux_fields:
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


def _gpr_dest(op):
    if op.kind not in D_ELIGIBLE_KINDS or not op.operands:
        return None
    o = op.operands[0]
    if o.cls == "GPR" and o.idx != 0:      # r0 write is architecturally ignored
        return ("GPR", o.idx)
    return None


def _gpr_reads(op):
    reads = set()
    if op.kind not in D_ELIGIBLE_KINDS:
        return reads
    for o in op.operands[1:]:
        if o.cls == "GPR":
            reads.add(("GPR", o.idx))
    return reads


def _gpr_writes(op):
    d = _gpr_dest(op)
    return {d} if d is not None else set()


def _pair_legal(first, second):
    """R6 same-group legality for a D pair in canonical low->high order.

    Same-group RAW (first writes -> second reads) and WAW (both write same
    reg) are illegal.  WAR (first reads -> second writes) is legal; r0 writes
    are not architectural writes; self read/write legal.
    """
    w1 = _gpr_writes(first)
    if not w1:
        return True
    r2 = _gpr_reads(second)
    w2 = _gpr_writes(second)
    if w1 & (r2 | w2):
        return False
    return True


def _canonical_lit_width(value):
    if -(1 << 31) <= value <= (1 << 31) - 1:
        return 32
    return 64


def _lit_words(lit_dict):
    words = 0
    for val, _bits in lit_dict.items():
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
    p64 = sum(1 for v in lit_dict if v is not None and
              _canonical_lit_width(v) == 64)
    n32 = sum(1 for v in lit_dict if v is not None and
              _canonical_lit_width(v) == 32)
    max_idx = max(2 * p64 - 2 if p64 else 0, 2 * p64 + n32 - 1 if n32 else 0)
    return max_idx <= 7


def _x_words_for_prefix(ops, lim, mode):
    """Return list x_words[m] = X syllables needed for prefix of length m."""
    out = [0] * (lim + 1)
    if mode == "bitpacked":
        bits = 0
        for i in range(1, lim + 1):
            bits += ops[i - 1].aux_bits_packed
            out[i] = 0 if bits == 0 else math.ceil(bits / 32)
        return out
    if mode == "byte_aligned":
        nbytes = 0
        for i in range(1, lim + 1):
            nbytes += ops[i - 1].aux_bytes
            out[i] = 0 if nbytes == 0 else math.ceil(nbytes / 4)
        return out
    if mode == "lane_split":
        # HYBRID: each byte lane has a fixed 5-bit predicate subfield
        # (bits[4:0]) and a fixed 3-bit modifier subfield (bits[7:5]).
        # Predicate fields and modifier fields form two independent ordinal
        # streams; lane index = ordinal // 4.  Bounded offset decode: byte
        # lane mux + fixed bits, no variable bit shift.
        npred = 0
        nmod = 0
        for i in range(1, lim + 1):
            for name, _w in ops[i - 1].aux_fields:
                if name == "modifier":
                    nmod += 1
                else:
                    npred += 1
            out[i] = 0 if max(npred, nmod) == 0 \
                else math.ceil(max(npred, nmod) / 4)
        return out
    if mode == "word_local":
        # bit-pack sequentially, but never let a field cross a 32-bit word
        word = 0
        pos = 0
        for i in range(1, lim + 1):
            for _name, w in ops[i - 1].aux_fields:
                if pos + w > 32:
                    word += 1
                    pos = 0
                pos += w
                if pos == 32:
                    word += 1
                    pos = 0
            out[i] = word + (1 if pos > 0 else 0)
        return out
    raise ValueError(mode)


@dataclass
class PackResult:
    total_bits: int = 0
    bundles: int = 0
    ops: int = 0
    padding_bits: int = 0
    d_ops: int = 0
    lit_words: int = 0
    aux_ops: int = 0
    aux_bits_packed: int = 0
    aux_bytes: int = 0
    x_slots_used: int = 0
    sentinel_o: int = 0
    sentinel_d_halves: int = 0
    bundle_requirements: list = field(default_factory=list)
    fmt_hist: Counter = field(default_factory=Counter)

    @property
    def bpo(self):
        return self.total_bits / self.ops

    @property
    def pad_frac(self):
        return self.padding_bits / self.total_bits if self.total_bits else 0.0


def pack_v1(formats, ops, temp_limit=16, d_mode="optimistic",
            x_mode=PRIMARY_X_MODE):
    """Greedy prefix packer for O/D/X/L formats.

    d_mode: 'optimistic' (any 2 eligible ops can pair) or 'constrained'
            (adjacent stream pair + R6 same-group legal + canonical order).
    x_mode: 'bitpacked' | 'word_local' | 'byte_aligned'.
    """
    n_ops = len(ops)
    fdata = []
    for f in formats:
        fdata.append((f, f["nO"], f["nD"], f["nX"], f["nL"],
                      f["bundle_bits"], f["payload_slots"]))
    max_prefix = max(f["max_ops"] for f in formats)
    start = 0
    res = PackResult()
    while start < n_ops:
        lim = min(max_prefix, n_ops - start)
        canD = [0] * (lim + 1)
        temps = [0] * (lim + 1)
        litdict = [{} for _ in range(lim + 1)]
        cur_lit = {}
        # constrained matching DP over adjacency edges in the prefix
        d_ok = [_D_eligible(ops[start + i]) for i in range(lim)]
        edge = [d_ok[i] and d_ok[i + 1] and
                _pair_legal(ops[start + i], ops[start + i + 1])
                for i in range(lim - 1)]
        dp = [0] * (lim + 1)
        for i in range(1, lim + 1):
            op = ops[start + i - 1]
            temps[i] = temps[i - 1] + op.temps()
            canD[i] = canD[i - 1] + (1 if d_ok[i - 1] else 0)
            if op.lit_bits:
                cur_lit = dict(cur_lit)
                cur_lit[op.lit_value] = max(cur_lit.get(op.lit_value, 0),
                                            op.lit_bits)
            litdict[i] = cur_lit
            if i >= 2 and edge[i - 2]:
                dp[i] = max(dp[i - 1], dp[i - 2] + 1)
            else:
                dp[i] = dp[i - 1]
        x_words = _x_words_for_prefix([ops[start + i] for i in range(lim)],
                                      lim, x_mode)
        best = None
        for f, nO, nD, nX, nL, bits, payload in fdata:
            max_m = min(nO + 2 * nD, lim)
            for m in range(max_m, 0, -1):
                if temps[m] > temp_limit:
                    continue
                if x_words[m] > nX:
                    continue
                if not _lit_fits_index(litdict[m], nL):
                    continue
                pairs_avail = dp[m] if d_mode == "constrained" \
                    else canD[m] // 2
                d_used = min(nD, pairs_avail)
                o_used = m - 2 * d_used
                if o_used > nO:
                    continue
                key = (round(bits / m, 6), -m, bits)
                if best is None or key < best[0]:
                    best = (key, f, m, d_used, o_used, litdict[m],
                            x_words[m])
                break
        if best is None:
            raise RuntimeError("catalog cannot encode op %d (kind=%s fields=%s "
                               "lit=%s temps=%d mode=%s/%s)"
                               % (start, ops[start].kind,
                                  ops[start].aux_fields,
                                  ops[start].lit_value, ops[start].temps(),
                                  d_mode, x_mode))
        _, f, m, d_used, o_used, ldict, xw = best
        lit_w = _lit_words(ldict)
        prefix = ops[start:start + m]
        used_slots = o_used + d_used + xw + lit_w
        res.bundle_requirements.append(
            (m, sum(op.aux_bytes for op in prefix), lit_w))
        res.total_bits += f["bundle_bits"]
        res.bundles += 1
        res.ops += m
        res.padding_bits += (f["payload_slots"] - used_slots) * 32
        res.d_ops += 2 * d_used
        res.lit_words += lit_w
        res.aux_ops += sum(1 for op in prefix if op.aux_fields)
        res.aux_bits_packed += sum(op.aux_bits_packed for op in prefix)
        res.aux_bytes += sum(op.aux_bytes for op in prefix)
        res.x_slots_used += xw
        # R-1 sentinel accounting: unused O slots and unused D halves are
        # filled with EMPTY sentinels; they occupy the same padding slots so
        # bit totals/density are unchanged.
        res.sentinel_o += (f["nO"] - o_used)
        res.sentinel_d_halves += 2 * (f["nD"] - d_used)
        assert (f["nO"] - o_used) + (f["nD"] - d_used) <= (
            f["payload_slots"] - used_slots), "sentinel slots exceed padding"
        res.fmt_hist[f["fmt"]] += 1
        start += m
    assert res.ops == n_ops
    return res


def _result_dict(r, label=""):
    return {
        "tag": label,
        "bpo": r.bpo,
        "pad": 100.0 * r.pad_frac,
        "dpx": 100.0 * r.d_ops / r.ops,
        "lit_words": r.lit_words,
        "aux_ops_frac": r.aux_ops / r.ops,
        "aux_bits_packed_per_op": r.aux_bits_packed / r.ops,
        "aux_bytes_per_op": r.aux_bytes / r.ops,
        "x_slots_used": r.x_slots_used,
        "x_slots_per_op": r.x_slots_used / r.ops,
        "fmt_hist": r.fmt_hist,
        "bundles": r.bundles,
        "sentinel_o": r.sentinel_o,
        "sentinel_d_halves": r.sentinel_d_halves,
    }


def _prep_stream(mix, p, n, seed, rates):
    proto_ops = PROTO.gen_ops(mix, n, seed, p, PROTO.TEMP_ARCH_CAP)
    aug = augment_ops(proto_ops, mix, seed, rates)
    return proto_ops, aug


def _pack_stream(proto_ops, aug, forms, mix, p, x_mode, d_mode):
    r_t4 = PROTO.fast_pack("T4", PROTO.make_freeze_catalog(), proto_ops, mix,
                           p, PROTO.TEMP_ARCH_CAP)
    r_fin = pack_v1(forms, aug, PROTO.TEMP_ARCH_CAP,
                    d_mode=d_mode, x_mode=x_mode)
    out = _result_dict(r_fin)
    out.update({
        "t4_bpo": r_t4.bpo,
        "t4_pad": 100.0 * r_t4.padding_bits / r_t4.total_bits,
        "t4_dpx": 100.0 * r_t4.duplex_fraction,
        "t4_litw": r_t4.literal_words,
        "t4_bundles": r_t4.bundles,
    })
    out.update({
        "fin_bpo": r_fin.bpo, "fin_pad": out["pad"],
        "fin_dpx": out["dpx"], "fin_litw": r_fin.lit_words,
        "fin_fmt_hist": r_fin.fmt_hist,
    })
    return out


def run_one(mix, p, n, seed, rates, x_mode=PRIMARY_X_MODE,
            d_mode="optimistic"):
    proto_ops, aug = _prep_stream(mix, p, n, seed, rates)
    return _pack_stream(proto_ops, aug, CAT.make_formats(), mix, p,
                        x_mode, d_mode)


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
    forms = CAT.make_formats()
    print("v1.0 encoding redesign density validation (n=%d, seed=%d)"
          % (args.n, args.seed))
    print("T4 baseline = V0-E2 freeze-candidate catalog (UNSAFE / under-modeled:"
          " no guard/mod/wide carrier)")
    print("redesign = catalog_draft.py %d formats O/D/X/L; aux rates = synthetic"
          " corpus proxies: %s" % (len(forms), MIX_RATES))
    print("X modes: bp=bitpacked global; hyb=lane_split fixed byte lanes "
          "(5b pred + 3b mod subfields); ba=PRIMARY byte_aligned (1B/field;"
          " adc/sbc=2B).")
    for mix in PROTO.MIXES:
        rates = MIX_RATES[mix]
        print("\n--- mix: %s ---" % mix)
        print(" p    T4_bpo  bp_bpo  hyb_bpo ba_bpo  ba-bp | ba_pad% "
              "ba_dpx%opt ba_dpx%con | ba_bpo_con | auxB/op xsl/op")
        for p in p_values:
            proto_ops, aug = _prep_stream(mix, p, args.n, args.seed, rates)
            rbp = _pack_stream(proto_ops, aug, forms, mix, p,
                               "bitpacked", "optimistic")
            rhyb = _pack_stream(proto_ops, aug, forms, mix, p,
                                "lane_split", "optimistic")
            rba = _pack_stream(proto_ops, aug, forms, mix, p,
                               "byte_aligned", "optimistic")
            rcon = _pack_stream(proto_ops, aug, forms, mix, p,
                                "byte_aligned", "constrained")
            print("%4.2f  %6.2f %6.2f  %6.2f  %6.2f  %+6.2f | %6.2f  %8.1f "
                  "%9.1f | %10.2f | %7.2f %6.2f"
                  % (p, rbp["t4_bpo"], rbp["bpo"], rhyb["bpo"], rba["bpo"],
                     rba["bpo"] - rbp["bpo"], rba["pad"], rba["dpx"],
                     rcon["dpx"], rcon["bpo"],
                     rba["aux_bytes_per_op"], rba["x_slots_per_op"]))

    print("\nX-field mode comparison at p_dup=0.5 "
          "(byte_aligned - bitpacked; hybrid lane_split - bitpacked):")
    print("mix        T4_bpo  bp_bpo  hyb_bpo ba_bpo  ba-bp  hyb-bp")
    for mix in PROTO.MIXES:
        proto_ops, aug = _prep_stream(mix, 0.5, args.n, args.seed,
                                      MIX_RATES[mix])
        rbp = _pack_stream(proto_ops, aug, forms, mix, 0.5,
                           "bitpacked", "optimistic")
        rhyb = _pack_stream(proto_ops, aug, forms, mix, 0.5,
                            "lane_split", "optimistic")
        rba = _pack_stream(proto_ops, aug, forms, mix, 0.5,
                           "byte_aligned", "optimistic")
        print("%-10s %6.2f  %6.2f  %6.2f  %6.2f  %+6.2f %+6.2f"
              % (mix, rbp["t4_bpo"], rbp["bpo"], rhyb["bpo"], rba["bpo"],
                 rba["bpo"] - rbp["bpo"], rhyb["bpo"] - rbp["bpo"]))

    print("\nD-pair capture at p_dup=0.5 (byte_aligned primary; constrained "
          "is an UPPER BOUND: adjacency+R6 only, suffix/group constraints not "
          "modeled):")
    print("mix        optimistic_dpx% constrained_dpx%(UB)  opt_bpo  con_bpo  "
          "delta_bpo")
    for mix in PROTO.MIXES:
        proto_ops, aug = _prep_stream(mix, 0.5, args.n, args.seed,
                                      MIX_RATES[mix])
        ro = _pack_stream(proto_ops, aug, forms, mix, 0.5,
                          "byte_aligned", "optimistic")
        rc = _pack_stream(proto_ops, aug, forms, mix, 0.5,
                          "byte_aligned", "constrained")
        print("%-10s %14.1f %18.1f  %7.2f  %7.2f  %+8.2f  "
              "sentinel_O=%d sentinel_Dhalf=%d"
              % (mix, ro["dpx"], rc["dpx"], ro["bpo"], rc["bpo"],
                 rc["bpo"] - ro["bpo"], ro["sentinel_o"],
                 ro["sentinel_d_halves"]))

    print("\nGuard-frequency sensitivity at p_dup=0.5 (byte_aligned, "
          "optimistic D; modifier/carry at measured synthetic rates):")
    print("mix        guard%   bpo    pad%  auxB/op  W_alt_lb_delta(b/op)")
    sweep = [float(x) for x in args.guard_sweep.split(",") if x.strip()]
    for mix in PROTO.MIXES:
        base_rates = dict(MIX_RATES[mix])
        for gv in sweep:
            rr = dict(base_rates)
            rr["guard"] = gv
            proto_ops, aug = _prep_stream(mix, 0.5, args.n, args.seed, rr)
            r = _pack_stream(proto_ops, aug, forms, mix, 0.5,
                             "byte_aligned", "optimistic")
            w_delta = (32.0 * r["aux_ops_frac"] * args.n
                       - 32.0 * r["x_slots_used"]) / args.n
            print("%-10s %5.1f%%  %6.2f %5.1f %8.2f  %+8.2f"
                  % (mix, 100.0 * gv, r["bpo"], r["pad"],
                     r["aux_bytes_per_op"], w_delta))
        proto_ops, aug = _prep_stream(mix, 0.5, args.n, args.seed, base_rates)
        r = _pack_stream(proto_ops, aug, forms, mix, 0.5,
                         "byte_aligned", "optimistic")
        w_delta = (32.0 * r["aux_ops_frac"] * args.n
                   - 32.0 * r["x_slots_used"]) / args.n
        print("%-10s %5.1f%%  %6.2f %5.1f %8.2f  %+8.2f  <- measured synthetic"
              % (mix, 100.0 * base_rates["guard"], r["bpo"], r["pad"],
                 r["aux_bytes_per_op"], w_delta))

    print("\nTotal cost vs under-modeled T4 baseline (p_dup=0.5, byte_aligned;"
          " T4 cannot represent guard/mod/wide semantics):")
    for mix in PROTO.MIXES:
        r = run_one(mix, 0.5, args.n, args.seed, MIX_RATES[mix],
                    "byte_aligned", "optimistic")
        print("  %-10s T4=%.2f redesign=%.2f total=%+.2f b/op"
              % (mix, r["t4_bpo"], r["bpo"], r["bpo"] - r["t4_bpo"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
