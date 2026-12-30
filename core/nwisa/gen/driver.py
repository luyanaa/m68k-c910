#!/usr/bin/env python3
"""NWISA T7 generator driver: generate / verify deterministic V2 corpora.

Subcommands:
  generate  Generate legal constrained-random programs + mutation negative
            corpus, assemble through the real checker, simulate with the SRM,
            and freeze expected.jsonl / expect.json / meta.json files.
  verify    Regenerate the full corpus into a fresh temporary directory and
            compare every produced file byte-for-byte with the committed
            directory (regen byte-determinism gate).

Example:
  python3 core/nwisa/gen/driver.py generate \
      --legal-dir core/nwisa/tests/v2corpus/legal \
      --neg-dir core/nwisa/tests/v2corpus/negative \
      --count 200 --neg-count 200 --seed 20261230
  python3 core/nwisa/gen/driver.py verify ... (same paths/count/seed)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.spec import nwisa_spec as SPEC                    # noqa: E402
from nwisa.spec.formats.logical import LogicalProvider      # noqa: E402
from nwisa.asm.assembler import assemble_text               # noqa: E402
from nwisa.sim.simulator import Simulator                   # noqa: E402
from nwisa.sim.trace import trace_to_jsonl                  # noqa: E402
from nwisa.gen.legal import merge_config, generate_program  # noqa: E402
from nwisa.gen.negative import generate_negative_case       # noqa: E402
from nwisa.gen.spec_util import spec_meta                   # noqa: E402


def _write_json(path, obj):
    with open(path, "w") as f:
        f.write(json.dumps(obj, indent=2, sort_keys=True,
                           ensure_ascii=True) + "\n")


def _derived_seed(base, idx):
    return (int(base) * 1000003 + idx * 7919) & 0x7fffffff


def generate_corpus(legal_dir, neg_dir, count, neg_count, seed, neg_seed,
                    config_overrides=None, verbose=True):
    cfg = merge_config(config_overrides)
    sm = spec_meta()
    catalog = LogicalProvider()

    for d in (legal_dir, neg_dir):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)

    legal_bundles = 0
    legal_ops = 0
    legal_kinds = {}
    for i in range(count):
        label = "p%04d" % i
        case_seed = _derived_seed(seed, i)
        src, init, stats = generate_program(case_seed, cfg)
        res = assemble_text(src, source_name=label + ".nwisa",
                            catalog=catalog)
        if not res["ok"]:
            raise AssertionError(
                "LEGAL GENERATION FAILED %s: %s\n--- source ---\n%s"
                % (label, [str(e) for e in res["errors"]], src))
        ir = json.loads(res["ir_json"])
        # refuse programs that accidentally trip runtime legality checks
        recs = Simulator(ir, init=init, tag="legal_" + label).run(
            max_steps=100000)
        for rec in recs:
            if rec.get("kind") == "exception" and \
                    rec.get("exc_class") == "ILLEGAL":
                raise AssertionError(
                    "LEGAL program %s produced runtime ILLEGAL: %r"
                    % (label, rec))
        line = trace_to_jsonl(recs)
        cdir = os.path.join(legal_dir, label)
        os.makedirs(cdir)
        with open(os.path.join(cdir, "case.nwisa"), "w") as f:
            f.write(src)
        _write_json(os.path.join(cdir, "init.json"), init)
        with open(os.path.join(cdir, "expected.jsonl"), "w") as f:
            f.write(line)
        meta = {
            "case": "legal/" + label,
            "label": label,
            "seed": case_seed,
            "kind": stats.get("kind"),
            "bundle_count": stats.get("bundle_count"),
            "op_count": stats.get("op_count"),
            "loop_iterations": stats.get("loop_iterations"),
            "call_count": stats.get("call_count"),
            "record_count": len(recs),
            "generator_config_profile": "constrained-random-v1",
        }
        meta.update(sm)
        _write_json(os.path.join(cdir, "meta.json"), meta)
        legal_bundles += int(stats.get("bundle_count", 0))
        legal_ops += int(stats.get("op_count", 0))
        legal_kinds[stats.get("kind")] = legal_kinds.get(
            stats.get("kind"), 0) + 1
        if verbose and (i < 3 or i % 50 == 49 or i == count - 1):
            print("  legal %s kind=%s bundles=%d ops=%d records=%d"
                  % (label, stats.get("kind"), stats.get("bundle_count"),
                     stats.get("op_count"), len(recs)))

    code_hist = {}
    kind_hist = {}
    for i in range(neg_count):
        label = "n%04d" % i
        case_seed = _derived_seed(neg_seed, i)
        mutation, src, expected_codes, provider = generate_negative_case(
            case_seed, i)
        prov = LogicalProvider(**provider) if provider else None
        res = assemble_text(src, source_name=label + ".nwisa",
                            catalog=prov)
        if res["ok"]:
            raise AssertionError(
                "NEGATIVE MUTATION ACCEPTED %s (%s)\n%s"
                % (label, mutation, src))
        actual = sorted(e.code for e in res["errors"])
        want = sorted(expected_codes)
        if actual != want:
            raise AssertionError(
                "NEGATIVE CODE MISMATCH %s (%s): actual=%s expected=%s\n%s"
                % (label, mutation, actual, want, src))
        cdir = os.path.join(neg_dir, label)
        os.makedirs(cdir)
        with open(os.path.join(cdir, "case.nwisa"), "w") as f:
            f.write(src)
        expect = {"error_codes": want}
        if provider is not None:
            expect["provider"] = provider
        _write_json(os.path.join(cdir, "expect.json"), expect)
        meta = {
            "case": "negative/" + label,
            "label": label,
            "seed": case_seed,
            "mutation": mutation,
            "expected_error_codes": want,
            "provider": provider,
        }
        meta.update(sm)
        _write_json(os.path.join(cdir, "meta.json"), meta)
        for c in want:
            code_hist[c] = code_hist.get(c, 0) + 1
        kind_hist[mutation] = kind_hist.get(mutation, 0) + 1
        if verbose and (i < 3 or i % 50 == 49 or i == neg_count - 1):
            print("  neg   %s mutation=%s codes=%s"
                  % (label, mutation, ",".join(want)))

    top_meta = {
        "corpus_kind": "nwisa-v2-constrained-random",
        "seed": int(seed),
        "neg_seed": int(neg_seed),
        "legal_count": int(count),
        "negative_count": int(neg_count),
        "legal_bundles_total": legal_bundles,
        "legal_bundles_avg": (float(legal_bundles) / count) if count else 0.0,
        "legal_ops_total": legal_ops,
        "legal_ops_avg": (float(legal_ops) / count) if count else 0.0,
        "legal_kind_histogram": dict(sorted(legal_kinds.items())),
        "negative_code_histogram": dict(sorted(code_hist.items())),
        "negative_mutation_histogram": dict(sorted(kind_hist.items())),
        "generator_config": cfg,
    }
    top_meta.update(sm)
    root = os.path.dirname(os.path.normpath(legal_dir))
    _write_json(os.path.join(root, "meta.json"), top_meta)
    return top_meta


# ---------------------------------------------------------------------------
# Byte-for-byte verification
# ---------------------------------------------------------------------------
def _collect_files(root):
    out = {}
    for dirpath, _dirs, files in os.walk(root):
        for fn in sorted(files):
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root)
            with open(full, "rb") as f:
                out[rel] = f.read()
    return out


def verify_corpus(legal_dir, neg_dir, count, neg_count, seed, neg_seed,
                  config_overrides=None, verbose=True):
    tmp_root = tempfile.mkdtemp(prefix="nwisa-v2-verify-")
    try:
        tmp_legal = os.path.join(tmp_root, "legal")
        tmp_neg = os.path.join(tmp_root, "negative")
        generate_corpus(tmp_legal, tmp_neg, count, neg_count, seed, neg_seed,
                        config_overrides=config_overrides, verbose=False)
        root = os.path.dirname(os.path.normpath(legal_dir))
        ref_files = _collect_files(root)
        new_files = _collect_files(tmp_root)
        diffs = []
        all_keys = sorted(set(ref_files) | set(new_files))
        for k in all_keys:
            if k not in ref_files:
                diffs.append(k + ": missing in committed corpus")
            elif k not in new_files:
                diffs.append(k + ": not produced by regen")
            elif ref_files[k] != new_files[k]:
                diffs.append(k + ": byte mismatch")
        if diffs:
            for d in diffs[:50]:
                print("  REGEN DIFF " + d)
            if len(diffs) > 50:
                print("  ... %d more diffs" % (len(diffs) - 50))
            raise AssertionError("regen byte determinism failed: %d diffs"
                                 % len(diffs))
        if verbose:
            print("regen byte-determinism PASS: %d files identical"
                  % len(ref_files))
        return len(ref_files)
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def _load_config_arg(path):
    if not path:
        return None
    with open(path, "r") as f:
        return json.load(f)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in ("generate", "verify"):
        sys.stderr.write(__doc__ + "\n")
        return 2
    cmd = argv[0]
    ap = argparse.ArgumentParser(prog="driver.py " + cmd)
    ap.add_argument("--legal-dir", required=True)
    ap.add_argument("--neg-dir", required=True)
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--neg-count", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261230)
    ap.add_argument("--neg-seed", type=int, default=20261231)
    ap.add_argument("--config", default=None,
                    help="optional JSON file overriding generator knobs")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv[1:])
    overrides = _load_config_arg(args.config)
    if cmd == "generate":
        meta = generate_corpus(args.legal_dir, args.neg_dir, args.count,
                               args.neg_count, args.seed, args.neg_seed,
                               config_overrides=overrides,
                               verbose=not args.quiet)
        print("generated legal=%d negative=%d bundles_avg=%.2f ops_avg=%.2f"
              % (meta["legal_count"], meta["negative_count"],
                 meta["legal_bundles_avg"], meta["legal_ops_avg"]))
        return 0
    nfiles = verify_corpus(args.legal_dir, args.neg_dir, args.count,
                           args.neg_count, args.seed, args.neg_seed,
                           config_overrides=overrides,
                           verbose=not args.quiet)
    return 0 if nfiles is not None else 1


if __name__ == "__main__":
    sys.exit(main())
