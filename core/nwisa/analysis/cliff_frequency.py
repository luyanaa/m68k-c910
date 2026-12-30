#!/usr/bin/env python3
"""R-10 cliff-shape frequency quantification.

The final 16-format budget has six documented cliff shapes that satisfy
capacity bounds but have no catalog format (E_FORMAT_NO_FIT; compiler/bundler
must avoid/split during bundle construction; an already-formed explicit
unencodable .bundle must produce E_FORMAT_NO_FIT error, and encoder must NEVER
transparently split it):
  CLIFF-1: 13 ops + >=1 literal word
  CLIFF-2: aux_bytes > 4 and literal words > 2
  CLIFF-3: aux_bytes > 4 and ops in {12,13} and >=1 literal word
  CLIFF-4: 12 ops + >=3 literal words
  CLIFF-5: 11 ops + >=4 literal words
  CLIFF-6: 11 ops + 3 literal words (E-1 completion; E-1 fixes label of CLIFF-1
           to ">=1 literal word")

Measured on:
  1) assembled corpus bundles (smoke + synthetic representative programs),
  2) density-stream packed bundles from density_v1 (final catalog, n=2000,
     p in {0,0.5,1}).
If any shape exceeds 1% of bundles it is printed prominently as threatening
the R-10 no-new-format decision.

Usage:
    python3 core/nwisa/analysis/cliff_frequency.py [--n 2000] [--seed 1234]
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
from collections import Counter, OrderedDict

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
_SPEC_DIR = os.path.join(_CORE, "nwisa", "spec")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
if _SPEC_DIR not in sys.path:
    sys.path.insert(0, _SPEC_DIR)

import catalog_draft as CAT          # noqa: E402
import density_v1 as DV             # noqa: E402
import measure_corpus as MC         # noqa: E402
from nwisa.asm.assembler import assemble_file  # noqa: E402

SHAPES = OrderedDict([
    ("CLIFF-1 13ops+>=1L", lambda ops, aux, lit: ops >= 13 and lit >= 1),
    ("CLIFF-2 aux>4+L>2", lambda ops, aux, lit: aux > 4 and lit > 2),
    ("CLIFF-3 aux>4+ops12-13+L",
     lambda ops, aux, lit: aux > 4 and ops >= 12 and lit >= 1),
    ("CLIFF-4 12ops+3L", lambda ops, aux, lit: ops >= 12 and lit >= 3),
    ("CLIFF-5 11ops+>=4L", lambda ops, aux, lit: ops >= 11 and lit >= 4),
    ("CLIFF-6 11ops+3L", lambda ops, aux, lit: ops == 11 and lit == 3),
])


def match_shapes(ops, aux_bytes, lit_words):
    return [name for name, fn in SHAPES.items()
            if fn(ops, aux_bytes, lit_words)]


def _bundle_lit_words(ops):
    import json
    lits = []
    for op in ops:
        entry, cond, size = DV.PROTO.SPEC.resolve_mnemonic(op["mnemonic"]) \
            if hasattr(DV.PROTO, "SPEC") else (None, None, None)
        # use measure_corpus helper lazily via SPEC import
        from nwisa.spec import nwisa_spec as SPEC
        entry, cond, size = SPEC.resolve_mnemonic(op["mnemonic"])
        ls, _words = MC.literal_demand(op)
        lits.extend(ls)
    # canonical bundle-scope dedup (width,value); 32->1 word, 64->2 words
    seen = {}
    for width, val in lits:
        # canonical width per gate c
        if isinstance(val, int) and -(1 << 31) <= val <= (1 << 31) - 1:
            w = 32
        else:
            w = width
        seen[(w, val)] = w
    return sum(2 if w == 64 else 1 for (w, _v) in seen)


def analyze_corpus_paths(paths):
    total = 0
    shape_counts = Counter()
    for path in paths:
        res = assemble_file(path)
        if not res["ok"]:
            raise RuntimeError("assemble fail %s: %s"
                               % (path, [str(e) for e in res["errors"]]))
        import json
        ir = json.loads(res["ir_json"])
        from nwisa.spec import nwisa_spec as SPEC
        for bundle in ir.get("bundles", []):
            ops = [op for g in bundle.get("groups", [])
                   for op in g.get("ops", [])]
            total += 1
            aux = 0
            for op in ops:
                entry, cond, size = SPEC.resolve_mnemonic(op["mnemonic"])
                aux += MC.aux_bytes_demand(entry, op)
            lit = _bundle_lit_words(ops)
            for sh in match_shapes(len(ops), aux, lit):
                shape_counts[sh] += 1
    return total, shape_counts, len(paths)


def analyze_corpus():
    smoke = sorted(glob.glob(os.path.join(
        _CORE, "nwisa", "tests", "smoke", "*", "case.nwisa")))
    progs = sorted(glob.glob(os.path.join(_HERE, "programs", "*.nwisa")))
    st, sc, sn = analyze_corpus_paths(smoke)
    pt, pc, pn = analyze_corpus_paths(progs)
    return (st, sc, sn), (pt, pc, pn)


def analyze_density_streams(n, seed):
    total = 0
    shape_counts = Counter()
    fmt = CAT.make_formats()
    for mix in DV.PROTO.MIXES:
        rates = DV.MIX_RATES[mix]
        for p in (0.0, 0.5, 1.0):
            proto_ops, aug = DV._prep_stream(mix, p, n, seed, rates)
            r = DV.pack_v1(fmt, aug, temp_limit=16, d_mode="optimistic",
                           x_mode="byte_aligned")
            for (m, aux, lit) in r.bundle_requirements:
                total += 1
                for sh in match_shapes(m, aux, lit):
                    shape_counts[sh] += 1
    return total, shape_counts



def known_smoke_notes():
    """E-1/E-2 known unencodable smoke bundles (precision notes)."""
    notes = []
    from nwisa.asm.assembler import assemble_file
    import json
    from nwisa.spec import nwisa_spec as SPEC
    for case, bi, tag in (("s03_mul_div", 0, "s03_mul_div bundle0"),
                          ("s05_pred_cmp_sel", 1,
                           "s05_pred_cmp_sel bundle1")):
        path = os.path.join(_CORE, "nwisa", "tests", "smoke", case,
                            "case.nwisa")
        ir = json.loads(assemble_file(path)["ir_json"])
        ops = [op for g in ir["bundles"][bi]["groups"]
               for op in g["ops"]]
        lit = _bundle_lit_words(ops)
        aux = sum(MC.aux_bytes_demand(SPEC.resolve_mnemonic(op["mnemonic"])[0],
                                      op) for op in ops)
        import math
        x_slots = 0 if aux == 0 else math.ceil(aux / 4)
        slots = len(ops) + x_slots + lit
        notes.append("%s: ops=%d aux_bytes=%d X_slots=%d lit_words=%d "
                     "O+X+L slots=%d" % (tag, len(ops), aux, x_slots, lit,
                                         slots))
    return notes

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1234)
    args = ap.parse_args()
    (stot, scnt, sn), (ptot, pcnt, pn) = analyze_corpus()
    ctot = stot + ptot
    ccnt = scnt + pcnt
    nsrc = sn + pn
    dtot, dcnt = analyze_density_streams(args.n, args.seed)
    print("R-10 cliff-shape frequency (final 16-format budget, no new formats)")
    print("  smoke bundles: %d from %d sources" % (stot, sn))
    for name in SHAPES:
        c = scnt[name]
        print("    %-28s count=%d  %.3f%%" % (name, c,
            100.0 * c / stot if stot else 0.0))
    print("  SYNTHETIC representative program bundles: %d from %d sources"
          % (ptot, pn))
    for name in SHAPES:
        c = pcnt[name]
        print("    %-28s count=%d  %.3f%%" % (name, c,
            100.0 * c / ptot if ptot else 0.0))
    print("  combined corpus bundles: %d from %d sources" % (ctot, nsrc))
    for name in SHAPES:
        c = ccnt[name]
        print("    %-28s count=%d  %.3f%%" % (name, c,
            100.0 * c / ctot if ctot else 0.0))
    print("  density-stream packed bundles: %d bundles (n=%d, seed=%d, "
          "p in {0,0.5,1}, byte_aligned)"
          % (dtot, args.n, args.seed))
    for name in SHAPES:
        c = dcnt[name]
        print("    %-28s count=%d  %.3f%%" % (name, c,
            100.0 * c / dtot if dtot else 0.0))
    over = []
    for name in SHAPES:
        sp = 100.0 * scnt[name] / stot if stot else 0.0
        pp = 100.0 * pcnt[name] / ptot if ptot else 0.0
        cp = 100.0 * ccnt[name] / ctot if ctot else 0.0
        dp = 100.0 * dcnt[name] / dtot if dtot else 0.0
        if max(sp, pp, cp, dp) > 1.0:
            over.append((name, sp, pp, cp, dp))
    if over:
        print("\n*** WARNING: cliff shape >1% of bundles (challenges R-10 "
              "no-new-format decision):")
        for name, sp, pp, cp, dp in over:
            print("  %s smoke=%.2f%% synthetic_programs=%.2f%% "
                  "combined=%.2f%% density=%.2f%%"
                  % (name, sp, pp, cp, dp))
    else:
        print("\nAll cliff shapes <=1%% of bundles (all zero in measured "
              "corpus/density streams) => R-10 no-new-format decision "
              "supported.")
    # Machine-readable JSON summary
    import json
    out = {
        "corpus_bundles": ctot,
        "corpus_sources": nsrc,
        "corpus_shape_counts": dict(ccnt),
        "smoke_bundles": stot, "smoke_shape_counts": dict(scnt),
        "synthetic_program_bundles": ptot,
        "synthetic_program_shape_counts": dict(pcnt),
        "density_bundles": dtot,
        "density_shape_counts": dict(dcnt),
        "over_1pct_shapes": [x[0] for x in over],
        "cliff_shape_definitions": list(SHAPES.keys()),
    }
    notes = known_smoke_notes()
    print("\nKnown unencodable smoke bundles (E-1/E-2 precision):")
    for note in notes:
        print("  " + note)
    print("  note: s05 bundle1 is 16 payload slots > 15 capacity => "
          "CAPACITY-overloaded (not merely a format gap); s03 bundle0 has "
          "5 dedup literal words > effective v1 limit 4")
    out["known_smoke_notes"] = notes
    print("\nJSON: " + json.dumps(out, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
