#!/usr/bin/env python3
"""Catalog-size study: R4 16-format draft vs 33-format expanded option.

The primary draft in catalog_draft.py stays inside the R4 12-16 layout band.
This script quantifies the density recovered by an illustrative expanded
catalog (33 entries, still inside the 6-bit/64-code format field) so the
format-count decision is explicit and reproducible.

Usage:
    python3 core/nwisa/analysis/catalog_study.py [--n 4000] [--seed 1234]

Deterministic; stdlib only; reads prototype/catalog/density modules.
"""

from __future__ import annotations

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
_SPEC_DIR = os.path.join(_CORE, "nwisa", "spec")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
if _SPEC_DIR not in sys.path:
    sys.path.insert(0, _SPEC_DIR)

import catalog_draft as CAT          # noqa: E402
import density_v1 as DV             # noqa: E402

# 33-format expansion selected by usage pressure over the V0-E2 mixes from
# the candidate pool of T4-derived layouts + auxiliary X variants.
EXPANDED_TUPLES = [
    # primary amended 16
    (1, 0, 0, 0), (1, 0, 0, 1), (1, 0, 1, 0), (3, 0, 0, 0),
    (1, 0, 0, 2), (2, 0, 1, 0), (1, 0, 1, 1), (5, 1, 1, 0),
    (4, 0, 1, 2), (8, 2, 1, 0), (6, 2, 1, 2), (10, 0, 1, 3),
    (13, 0, 2, 0), (10, 0, 1, 4), (11, 0, 2, 2), (12, 0, 1, 2),
    # extra illustrative layouts (all <=13 ops, <=2 X, <=15 slots)
    (0, 1, 0, 0), (0, 3, 0, 0), (1, 1, 0, 1), (4, 0, 0, 3),
    (7, 3, 0, 2), (7, 3, 1, 1), (6, 3, 1, 2), (10, 0, 0, 3),
    (13, 0, 0, 0), (10, 0, 1, 2), (11, 1, 1, 0), (13, 0, 0, 1),
    (9, 2, 1, 2), (7, 3, 1, 4), (10, 1, 1, 3), (11, 0, 1, 3),
    (9, 2, 0, 0),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=1234)
    args = ap.parse_args()

    primary_specs = CAT.FORMAT_SPECS
    expanded_specs = [(i, a, b, c, d, "expanded")
                      for i, (a, b, c, d) in enumerate(EXPANDED_TUPLES)]
    for label, specs in (("primary16", primary_specs),
                         ("expanded33", expanded_specs)):
        errs = [e for e in CAT.validate_catalog(specs)
                if not (e.startswith("coverage:") or
                        e.startswith("cliff invariant broken:"))]
        if errs:
            sys.stderr.write("%s invalid: %s\n" % (label, errs))
            return 2
    prim = CAT.make_formats(primary_specs)
    exp = CAT.make_formats(expanded_specs)
    t4 = DV.PROTO.make_freeze_catalog()

    print("Catalog size study (n=%d, seed=%d, aux rates=%s)"
          % (args.n, args.seed, DV.MIX_RATES))
    print("mix        p    T4_bpo  16fmt_bpo  33fmt_bpo  "
          "16-T4    33-T4")
    for mix in DV.PROTO.MIXES:
        rates = DV.MIX_RATES[mix]
        for p in (0.0, 0.5, 1.0):
            po = DV.PROTO.gen_ops(mix, args.n, args.seed, p,
                                  DV.PROTO.TEMP_ARCH_CAP)
            r4 = DV.PROTO.fast_pack("T4", t4, po, mix, p,
                                    DV.PROTO.TEMP_ARCH_CAP)
            aug = DV.augment_ops(po, mix, args.seed, rates)
            rp = DV.pack_v1(prim, aug, DV.PROTO.TEMP_ARCH_CAP)
            re = DV.pack_v1(exp, aug, DV.PROTO.TEMP_ARCH_CAP)
            print("%-10s %4.2f  %6.2f  %9.2f  %9.2f  %+6.2f  %+6.2f"
                  % (mix, p, r4.bpo, rp.bpo, re.bpo,
                     rp.bpo - r4.bpo, re.bpo - r4.bpo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
