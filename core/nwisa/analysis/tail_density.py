#!/usr/bin/env python3
"""Tail-heavy density measurement (amendment B-2).

Models small bundles of 1-3 operations as they occur at function entry/exit
and branch targets: the stream is deterministically partitioned into forced
segments of length 1/2/3 (40%/35%/25%); each segment is packed independently
(cannot merge across a label/branch-target boundary).

Compares:
  * T4 baseline (V0-E2 catalog, proto ops; under-modeled: no guard/mod/wide),
  * old 16-format draft (pre-amendment, no short X formats),
  * amended 16-format draft (catalog_draft.py: restored 96-OL + 96-OX,
    128-O2X, 128-OXL short formats).

Usage:
    python3 core/nwisa/analysis/tail_density.py [--n 2000] [--seed 1234]
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
_SPEC_DIR = os.path.join(_CORE, "nwisa", "spec")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
if _SPEC_DIR not in sys.path:
    sys.path.insert(0, _SPEC_DIR)

import catalog_draft as CAT      # noqa: E402
import density_v1 as DV         # noqa: E402

# Pre-amendment (T4-derived 16) catalog, kept for honest before/after table.
OLD_16_TUPLES = [
    (1, 0, 0, 0), (3, 0, 0, 0), (1, 0, 0, 2), (5, 1, 1, 0),
    (4, 0, 1, 2), (8, 2, 1, 0), (6, 2, 1, 2), (10, 0, 1, 3),
    (9, 2, 1, 2), (13, 0, 2, 0), (10, 0, 1, 4), (10, 1, 1, 3),
    (11, 0, 1, 3), (7, 3, 1, 4), (13, 0, 1, 1), (12, 0, 1, 2),
]


def segment_ops(ops, seed):
    """Deterministic forced segments of 1-3 ops (tail boundaries)."""
    out = []
    i = 0
    while i < len(ops):
        h = DV.PROTO._unit_hash(i, seed, salt=101)
        length = 1 if h < 0.40 else (2 if h < 0.75 else 3)
        length = min(length, len(ops) - i)
        out.append(ops[i:i + length])
        i += length
    return out


def _mk_formats(tuples):
    specs = [(i, a, b, c, d, "") for i, (a, b, c, d) in enumerate(tuples)]
    errs = [e for e in CAT.validate_catalog(specs)
            if not (e.startswith("coverage:") or
                    e.startswith("cliff invariant broken:"))]
    if errs:
        raise RuntimeError("invalid test catalog: %s" % errs)
    return CAT.make_formats(specs)


def pack_tail(formats, ops, seed, x_mode="byte_aligned", d_mode="optimistic"):
    total_bits = 0
    total_ops = 0
    bundles = 0
    fmt_hist = Counter()
    for seg in segment_ops(ops, seed):
        r = DV.pack_v1(formats, seg, temp_limit=16,
                       d_mode=d_mode, x_mode=x_mode)
        total_bits += r.total_bits
        total_ops += r.ops
        bundles += r.bundles
        fmt_hist.update(r.fmt_hist)
    return total_bits / total_ops, bundles, fmt_hist


def pack_t4_tail(proto_ops, mix, p, seed):
    total_bits = 0
    total_ops = 0
    bundles = 0
    freeze = DV.PROTO.make_freeze_catalog()
    for seg in segment_ops(proto_ops, seed):
        r = DV.PROTO.fast_pack("T4", freeze, seg, mix, p,
                               DV.PROTO.TEMP_ARCH_CAP)
        total_bits += r.total_bits
        total_ops += r.n_ops_out
        bundles += r.bundles
    return total_bits / total_ops, bundles


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1234)
    args = ap.parse_args()

    old_fm = _mk_formats(OLD_16_TUPLES)
    new_fm = CAT.make_formats()
    print("Tail-heavy density (SYNTHETIC forced-segment proxy model, not a "
          "measured binary layout; 1-3 op segments 40/35/25%%; n=%d, seed=%d; "
          "byte_aligned primary, optimistic D upper bound)" % (args.n, args.seed))
    print("mix        p    T4_tail_bpo  old16_tail_bpo  new16_tail_bpo  "
          "new-old   new-T4")
    for mix in DV.PROTO.MIXES:
        rates = DV.MIX_RATES[mix]
        for p in (0.0, 0.5, 1.0):
            proto_ops, aug = DV._prep_stream(mix, p, args.n, args.seed, rates)
            t4_bpo, _ = pack_t4_tail(proto_ops, mix, p, args.seed)
            old_bpo, _, _ = pack_tail(old_fm, aug, args.seed)
            new_bpo, new_bundles, new_hist = pack_tail(new_fm, aug, args.seed)
            print("%-10s %4.2f  %11.2f  %14.2f  %14.2f  %+8.2f %+8.2f"
                  % (mix, p, t4_bpo, old_bpo, new_bpo,
                     new_bpo - old_bpo, new_bpo - t4_bpo))
    # short format usage on tail p=0.5
    print("\nShort-format usage on tail workload (p=0.5, new16):")
    for mix in DV.PROTO.MIXES:
        proto_ops, aug = DV._prep_stream(mix, 0.5, args.n, args.seed,
                                         DV.MIX_RATES[mix])
        _, _, hist = pack_tail(new_fm, aug, args.seed)
        short = [(f["fmt"], f["name"], hist[f["fmt"]])
                 for f in new_fm if f["bundle_bits"] <= 128 and hist[f["fmt"]]]
        print("  %-10s %s" % (mix, short))
    return 0


if __name__ == "__main__":
    sys.exit(main())
