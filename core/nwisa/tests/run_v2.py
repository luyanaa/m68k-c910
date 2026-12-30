#!/usr/bin/env python3
"""NWISA T6+T7 test runner (feature corpus + generated V2 corpora).

Runs:
  * directed feature suite (feature/cases/*): assemble -> IR JSON -> simulate
    twice (determinism) -> frozen expected.jsonl byte equality + compare_trace
  * feature negative corpus (feature/negative/*): exact checker error codes
  * feature coverage matrix recomputed against nwisa_spec (zero gaps)
  * generated legal corpus (v2corpus/legal/*): meta check -> assemble must
    pass -> simulate -> frozen expected.jsonl byte equality + compare_trace
  * generated negative corpus (v2corpus/negative/*): exact asserted checker
    error codes (including provider override where declared)
  * optional --regen-check: fresh generator run in temp dir compared to the
    committed corpus byte-for-byte (driver.verify_corpus)

Exit code 0 only when every check passes.
"""

from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.spec import nwisa_spec as SPEC                       # noqa: E402
from nwisa.spec.formats.logical import LogicalProvider         # noqa: E402
from nwisa.asm.assembler import assemble_file, assemble_text   # noqa: E402
from nwisa.sim.simulator import Simulator                       # noqa: E402
from nwisa.sim.trace import trace_to_jsonl                      # noqa: E402
from nwisa.tb import compare_trace                              # noqa: E402
from nwisa.gen.coverage import compute_coverage, scan_operations  # noqa: E402
from nwisa.gen.spec_util import spec_meta                       # noqa: E402

FEATURE_DIR = os.path.join(_HERE, "feature")
V2_DIR = os.path.join(_HERE, "v2corpus")


def _case_dirs(base):
    if not os.path.isdir(base):
        return []
    return sorted(d for d in os.listdir(base)
                  if os.path.isdir(os.path.join(base, d)))


def _load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def _load_init(path):
    if os.path.exists(path):
        return _load_json(path)
    return None


def run_feature(freeze=False, verbose=True):
    passed = 0
    failures = []
    cases_dir = os.path.join(FEATURE_DIR, "cases")
    sources = []
    for name in _case_dirs(cases_dir):
        cdir = os.path.join(FEATURE_DIR, "cases", name)
        src_path = os.path.join(cdir, "case.nwisa")
        try:
            with open(src_path, "r") as f:
                text = f.read()
            sources.append((name, text))
            res = assemble_file(src_path)
            if not res["ok"]:
                raise AssertionError("assembly failed: %s"
                                     % [str(e) for e in res["errors"]])
            ir = json.loads(res["ir_json"])
            init = _load_init(os.path.join(cdir, "init.json"))
            recs1 = Simulator(ir, init=init, tag=name).run()
            line1 = trace_to_jsonl(recs1)
            recs2 = Simulator(json.loads(res["ir_json"]), init=init,
                              tag=name).run()
            line2 = trace_to_jsonl(recs2)
            if line1 != line2:
                raise AssertionError("non-deterministic re-run")
            exp_path = os.path.join(cdir, "expected.jsonl")
            if freeze:
                with open(exp_path, "w") as f:
                    f.write(line1)
            else:
                if not os.path.exists(exp_path):
                    raise AssertionError("expected.jsonl missing")
                with open(exp_path, "r") as f:
                    exp_text = f.read()
                if exp_text != line1:
                    raise AssertionError("trace differs from expected.jsonl")
                exp_rev = [json.loads(x) for x in exp_text.splitlines()
                           if x.strip()]
                summary, _g, _wl, _pr = compare_trace.compare(exp_rev, recs1)
                if summary["mismatch_records"] != 0:
                    raise AssertionError("compare_trace mismatches=%d"
                                         % summary["mismatch_records"])
            passed += 1
            if verbose:
                print("  FEATURE PASS %-42s records=%d" % (name, len(recs1)))
        except Exception as e:
            failures.append((name, str(e)))
            print("  FEATURE FAIL %-42s %s" % (name, e))

    neg_passed = 0
    neg_dir = os.path.join(FEATURE_DIR, "negative")
    for name in _case_dirs(neg_dir):
        cdir = os.path.join(neg_dir, name)
        try:
            exp = _load_json(os.path.join(cdir, "expect.json"))
            prov_cfg = exp.get("provider")
            prov = LogicalProvider(**prov_cfg) if prov_cfg else None
            res = assemble_file(os.path.join(cdir, "case.nwisa"),
                                catalog=prov)
            if res["ok"]:
                raise AssertionError("expected rejection, assembled OK")
            codes = sorted(e.code for e in res["errors"])
            want = sorted(exp["error_codes"])
            if codes != want:
                raise AssertionError("codes %s != expected %s"
                                     % (codes, want))
            neg_passed += 1
            if verbose:
                print("  FEATURE NEG PASS %-38s %s"
                      % (name, ",".join(codes)))
        except Exception as e:
            failures.append(("neg:" + name, str(e)))
            print("  FEATURE NEG FAIL %-38s %s" % (name, e))

    cov_ok = True
    try:
        cov = compute_coverage(sources)
        if cov["gaps"]:
            cov_ok = False
            raise AssertionError("coverage gaps: %s" % cov["gaps"])
        # verify committed matrix matches the recomputed matrix essentials
        matrix_path = os.path.join(FEATURE_DIR, "coverage_matrix.json")
        if not os.path.exists(matrix_path):
            raise AssertionError("coverage_matrix.json missing")
        committed = _load_json(matrix_path)
        for key in ("required_count", "covered_count", "gaps"):
            if committed.get(key) != cov.get(key):
                raise AssertionError("coverage_matrix.json stale on %s" % key)
        if verbose:
            print("  COVERAGE PASS op_size=%d/%d cmp=%d/%d mods=%d/%d "
                  "guards=%d/%d gaps=0"
                  % (cov["covered_count"]["op_size"],
                     cov["required_count"]["op_size"],
                     cov["covered_count"]["cmp_cond_size"],
                     cov["required_count"]["cmp_cond_size"],
                     cov["covered_count"]["modifiers"],
                     cov["required_count"]["modifiers"],
                     cov["covered_count"]["guardable"],
                     cov["required_count"]["guardable"]))
    except Exception as e:
        cov_ok = False
        failures.append(("coverage", str(e)))
        print("  COVERAGE FAIL %s" % e)

    return passed + neg_passed, failures, cov_ok


def run_v2_legal(verbose=True):
    passed = 0
    failures = []
    legal_dir = os.path.join(V2_DIR, "legal")
    sm = spec_meta()
    dirs = _case_dirs(legal_dir)
    for name in dirs:
        cdir = os.path.join(legal_dir, name)
        try:
            meta = _load_json(os.path.join(cdir, "meta.json"))
            for key in ("spec_version", "spec_hash", "generator_version",
                        "catalog_id"):
                if meta.get(key) != sm[key]:
                    raise AssertionError("meta %s mismatch: %r != %r"
                                         % (key, meta.get(key), sm[key]))
            res = assemble_file(os.path.join(cdir, "case.nwisa"))
            if not res["ok"]:
                raise AssertionError("assembly failed: %s"
                                     % [str(e) for e in res["errors"]])
            ir = json.loads(res["ir_json"])
            init = _load_init(os.path.join(cdir, "init.json"))
            tag = "legal_" + name
            recs = Simulator(ir, init=init, tag=tag).run(max_steps=100000)
            for rec in recs:
                if rec.get("kind") == "exception" and \
                        rec.get("exc_class") == "ILLEGAL":
                    raise AssertionError("runtime ILLEGAL exception")
            line = trace_to_jsonl(recs)
            exp_path = os.path.join(cdir, "expected.jsonl")
            with open(exp_path, "r") as f:
                exp_text = f.read()
            if exp_text != line:
                raise AssertionError("trace differs from expected.jsonl")
            exp_rev = [json.loads(x) for x in exp_text.splitlines()
                       if x.strip()]
            summary, _g, _wl, _pr = compare_trace.compare(exp_rev, recs)
            if summary["mismatch_records"] != 0:
                raise AssertionError("compare_trace mismatches=%d"
                                     % summary["mismatch_records"])
            passed += 1
            if verbose and (passed == 1 or passed == len(dirs) or
                            passed % 25 == 0):
                print("  V2 LEGAL PASS %s ... (%d/%d)"
                      % (name, passed, len(dirs)))
        except Exception as e:
            failures.append((name, str(e)))
            print("  V2 LEGAL FAIL %-12s %s" % (name, e))
    return passed, failures


def run_v2_negative(verbose=True):
    passed = 0
    failures = []
    neg_dir = os.path.join(V2_DIR, "negative")
    dirs = _case_dirs(neg_dir)
    for name in dirs:
        cdir = os.path.join(neg_dir, name)
        try:
            exp = _load_json(os.path.join(cdir, "expect.json"))
            meta = _load_json(os.path.join(cdir, "meta.json"))
            prov_cfg = exp.get("provider")
            prov = LogicalProvider(**prov_cfg) if prov_cfg else None
            res = assemble_file(os.path.join(cdir, "case.nwisa"),
                                catalog=prov)
            if res["ok"]:
                raise AssertionError("expected rejection, assembled OK")
            codes = sorted(e.code for e in res["errors"])
            want = sorted(exp["error_codes"])
            if codes != want:
                raise AssertionError("codes %s != expected %s"
                                     % (codes, want))
            if sorted(meta.get("expected_error_codes", [])) != want:
                raise AssertionError("meta expected codes mismatch")
            passed += 1
            if verbose and (passed == 1 or passed == len(dirs) or
                            passed % 50 == 0):
                print("  V2 NEG PASS %s ... (%d/%d)"
                      % (name, passed, len(dirs)))
        except Exception as e:
            failures.append((name, str(e)))
            print("  V2 NEG FAIL %-12s %s" % (name, e))
    return passed, failures


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    quiet = "--quiet" in argv
    freeze = "--freeze-feature" in argv
    regen_check = "--regen-check" in argv

    print("== NWISA spec self-check ==")
    if SPEC._self_check() != 0:
        print("FAIL: spec self-check")
        return 1

    print("== T6 directed feature corpus ==")
    fp, ff, cov_ok = run_feature(freeze=freeze, verbose=not quiet)
    print("== T7 generated legal corpus ==")
    lp, lf = run_v2_legal(verbose=not quiet)
    print("== T7 generated negative mutation corpus ==")
    np, nf = run_v2_negative(verbose=not quiet)

    regen_ok = True
    if regen_check:
        print("== T7 regen byte-determinism check ==")
        try:
            from nwisa.gen.driver import verify_corpus
            top = _load_json(os.path.join(V2_DIR, "meta.json"))
            verify_corpus(os.path.join(V2_DIR, "legal"),
                          os.path.join(V2_DIR, "negative"),
                          top["legal_count"], top["negative_count"],
                          top["seed"], top["neg_seed"],
                          config_overrides=top.get("generator_config"),
                          verbose=not quiet)
        except Exception as e:
            regen_ok = False
            print("  REGEN FAIL %s" % e)

    print("\n== Summary ==")
    print("feature (positive+negative): %d passed, %d failed"
          % (fp, len(ff)))
    print("coverage matrix: %s" % ("PASS" if cov_ok else "FAIL"))
    print("v2 legal:   %d passed, %d failed" % (lp, len(lf)))
    print("v2 negative:%d passed, %d failed" % (np, len(nf)))
    if regen_check:
        print("regen byte-determinism: %s"
              % ("PASS" if regen_ok else "FAIL"))
    ok = (not ff and not lf and not nf and cov_ok and regen_ok)
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
