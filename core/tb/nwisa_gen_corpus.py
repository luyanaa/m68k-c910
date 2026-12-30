#!/usr/bin/env python3
"""Adapt existing NWISA corpora for D3/D4 RTL consumption (§9.4).

Generates deterministic binary + expected-decode pairs under
core/tb/nwisa_corpus/ plus machine-readable index files:

  core/tb/nwisa_corpus/cases/<case_id>.bin          raw bundle bytes
  core/tb/nwisa_corpus/cases/<case_id>.expect.json  golden DBR/COR pair
  core/tb/nwisa_corpus/manifest.json                summary + source records
  core/tb/nwisa_corpus.jsonl                        JSONL index / emit input

Sources adapted:
  * core/nwisa/tests/smoke/*        (13 programs; unencodable ones recorded)
  * core/nwisa/tests/feature/cases/*(45 positive programs; unencodable recorded)
  * core/nwisa/tests/feature/negative/* (6 parser negatives; metadata only)
  * core/nwisa/tests/v2corpus/legal first 8 programs (sample; individually
    encodable non-label bundles as binary pairs, rest recorded)
  * core/nwisa/tests/v2corpus/negative/* (9 checker-layer negatives metadata)
  * core/nwisa/tests/negative/*      (45 checker-layer negatives metadata)
  * core/nwisa/tests/encode_negative/* (9 encoder capacity rejects metadata)

--check regenerates in memory and verifies every file byte-identically (and
that no stale generated file exists).  No timestamp/random/absolute-path
content.  Python 3 stdlib only.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(_HERE)
_TESTS = os.path.join(_CORE, "nwisa", "tests")
for _p in (_CORE, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nwisa.spec import nwisa_spec as SPEC                       # noqa: E402
from nwisa.asm.assembler import assemble_file, assemble_text   # noqa: E402
from nwisa.asm.parser import Parser                             # noqa: E402
from nwisa.enc import encoder as ENC                            # noqa: E402
from nwisa.enc.program import encode_program                    # noqa: E402
import nwisa_golden_decode as GD                                # noqa: E402

CORPUS_DIR = os.path.join(_HERE, "nwisa_corpus")
CASES_DIR = os.path.join(CORPUS_DIR, "cases")
MANIFEST_PATH = os.path.join(CORPUS_DIR, "manifest.json")
JSONL_PATH = os.path.join(_HERE, "nwisa_corpus.jsonl")
SCHEMA_VERSION = "nwisa-corpus-1"
PC_BASE = 0x80000000
V2_SAMPLE_PROGRAMS = 8

SMOKE_EXPECTED_REJECT = {
    "s03_mul_div": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_literal_slots_effective_v1"]},
    "s04_carry_chain": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_aux_bytes_per_bundle",
                       "CAPACITY:max_x_syllables"]},
    "s05_pred_cmp_sel": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:payload_slot_budget"]},
}
FEATURE_EXPECTED_REJECT = {
    "alu_immediates_small_literal": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_literal_slots_effective_v1",
                       "CAPACITY:payload_slot_budget"]},
    "alu_wd_boundaries": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_literal_slots_effective_v1",
                       "CAPACITY:payload_slot_budget"]},
    "atomics_modifiers_aq_rl_all_ops": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_aux_bytes_per_bundle",
                       "CAPACITY:max_x_syllables",
                       "CAPACITY:payload_slot_budget"]},
    "carry_cin_edges": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_aux_bytes_per_bundle",
                       "CAPACITY:max_x_syllables"]},
    "guard_semantics_whitelist": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_aux_bytes_per_bundle",
                       "CAPACITY:max_x_syllables"]},
    "li_literal_boundaries": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_literal_slots_effective_v1",
                       "CAPACITY:payload_slot_budget"]},
    "memory_modifiers_all_mnemonics": {
        "reason": "CAPACITY",
        "violations": ["CAPACITY:max_aux_bytes_per_bundle",
                       "CAPACITY:max_x_syllables",
                       "CAPACITY:payload_slot_budget"]},
}


def _rel(path):
    return os.path.relpath(path, os.path.dirname(_CORE))


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def _read_text(path):
    with open(path, "r") as f:
        return f.read()


def _bundle_cases_from_program(prog, lay, case_prefix, category, source,
                               out_cases, pc_base=PC_BASE):
    off = pc_base
    for bi, blob in enumerate(lay["bundles"]):
        cid = "%s__b%03d" % (case_prefix, bi)
        pc = 0x80000000 + (off - pc_base)
        gd = GD.golden_decode(blob, pc=pc, len_bytes=len(blob))
        if not gd["accept"]:
            raise AssertionError("encodable %s bundle%03d rejected %s"
                                 % (source, bi, gd["rule_id"]))
        dbr = gd["decode"]
        out_cases.append({
            "case_id": cid,
            "category": category,
            "source": source,
            "bundle_index": bi,
            "bundle_hex": blob.hex(),
            "pc": "0x%08x" % pc,
            "pc_int": pc,
            "len_bytes": len(blob),
            "fmt": dbr["fmt"],
            "expect": "accept",
            "expected_rule_id": None,
            "expected_exception_class": "NONE",
            "decode": dbr,
        })
        off += len(blob)
    return off - pc_base


def _adapt_positive_programs(base_glob, category, expected_reject, prefix,
                             out_cases, out_records):
    for path in sorted(glob.glob(base_glob)):
        name = os.path.basename(os.path.dirname(path))
        src = _rel(path)
        res = assemble_file(path)
        if not res["ok"]:
            raise AssertionError("assembly failed %s: %s"
                                 % (src, [str(e) for e in res["errors"]]))
        prog = json.loads(res["ir_json"])
        try:
            lay = encode_program(prog)
        except ENC.EncodeError as e:
            exp = expected_reject.get(name)
            if exp is None:
                raise AssertionError("unexpected encode reject %s: %s"
                                     % (src, e))
            if e.reason != exp["reason"] or \
                    sorted(e.violations) != sorted(exp["violations"]):
                raise AssertionError("diagnostic mismatch %s: %s %r"
                                     % (src, e.reason, e.violations))
            out_records.append({
                "case_id": "%s__%s__unencodable" % (category, name),
                "kind": "unencodable_program",
                "category": category,
                "source": src,
                "rtl_gate": False,
                "reason": e.reason,
                "violations": sorted(e.violations),
                "note": "logical corpus case exceeds v1 format capacity; "
                        "recorded per §9.4 as encoder/capacity reject, "
                        "not a decoder RTL vector",
            })
            continue
        if name in expected_reject:
            raise AssertionError("expected reject but encoded %s" % src)
        key = "%s__%s" % (prefix, name)
        _bundle_cases_from_program(prog, lay, key, category, src, out_cases)


def _adapt_feature_negative(out_records):
    base = os.path.join(_TESTS, "feature", "negative")
    for path in sorted(glob.glob(os.path.join(base, "*", "case.nwisa"))):
        name = os.path.basename(os.path.dirname(path))
        src = _rel(path)
        exp = _load_json(os.path.join(os.path.dirname(path), "expect.json"))
        res = assemble_file(path)
        if res["ok"]:
            raise AssertionError("feature negative assembled OK: %s" % src)
        codes = sorted(e.code for e in res["errors"])
        want = sorted(exp.get("error_codes", []))
        if codes != want:
            raise AssertionError("feature negative codes %s != %s (%s)"
                                 % (codes, want, src))
        out_records.append({
            "case_id": "feature_negative__%s" % name,
            "kind": "parser_negative",
            "category": "feature_negative",
            "source": src,
            "rtl_gate": False,
            "expected_error_codes": want,
            "note": "parser/syntax negative (no binary bundle); not a "
                    "decoder RTL DLC vector",
        })


def _adapt_v2_legal_sample(out_cases, out_records):
    base = os.path.join(_TESTS, "v2corpus", "legal")
    paths = sorted(glob.glob(os.path.join(base, "*", "case.nwisa")))
    paths = paths[:V2_SAMPLE_PROGRAMS]
    provider = ENC.BinaryFormatProvider()
    for path in paths:
        name = os.path.basename(os.path.dirname(path))
        src = _rel(path)
        res = assemble_file(path)
        if not res["ok"]:
            raise AssertionError("v2 legal assembly failed %s: %s"
                                 % (src, [str(e) for e in res["errors"]]))
        prog = json.loads(res["ir_json"])
        kept = 0
        skipped = 0
        off = 0
        for bi, b in enumerate(prog["bundles"]):
            has_label = False
            for g in b.get("groups", []):
                for op in g.get("ops", []):
                    for opnd in op.get("operands", []):
                        if opnd.get("kind") == SPEC.KIND_LABEL:
                            has_label = True
            if has_label:
                skipped += 1
                continue
            try:
                blob = provider.encode(b, None)
            except ENC.EncodeError:
                skipped += 1
                continue
            cid = "v2legal__%s__b%03d" % (name, bi)
            pc = PC_BASE + off
            gd = GD.golden_decode(blob, pc=pc, len_bytes=len(blob))
            if not gd["accept"]:
                raise AssertionError("v2 legal encoded bundle rejected %s %s"
                                     % (cid, gd["rule_id"]))
            dbr = gd["decode"]
            out_cases.append({
                "case_id": cid,
                "category": "v2corpus_legal_sample",
                "source": src,
                "bundle_index": bi,
                "bundle_hex": blob.hex(),
                "pc": "0x%08x" % pc,
                "pc_int": pc,
                "len_bytes": len(blob),
                "fmt": dbr["fmt"],
                "expect": "accept",
                "expected_rule_id": None,
                "expected_exception_class": "NONE",
                "decode": dbr,
            })
            kept += 1
            off += len(blob)
        out_records.append({
            "case_id": "v2legal__%s__sample_summary" % name,
            "kind": "v2_sample_summary",
            "category": "v2corpus_legal_sample",
            "source": src,
            "rtl_gate": False,
            "bundles_encoded": kept,
            "bundles_skipped_label_or_unencodable": skipped,
            "note": "v2 legal corpus sample (first %d programs); only "
                    "individually encodable non-label bundles adapted; "
                    "programs are not wholly encodable without split"
                    % V2_SAMPLE_PROGRAMS,
        })


def _adapt_v2_negative(out_records):
    base = os.path.join(_TESTS, "v2corpus", "negative")
    for path in sorted(glob.glob(os.path.join(base, "*", "expect.json"))):
        cdir = os.path.dirname(path)
        name = os.path.basename(cdir)
        exp = _load_json(path)
        meta_path = os.path.join(cdir, "meta.json")
        meta = _load_json(meta_path) if os.path.exists(meta_path) else {}
        out_records.append({
            "case_id": "v2negative__%s" % name,
            "kind": "checker_negative",
            "category": "v2corpus_negative",
            "source": _rel(os.path.join(cdir, "case.nwisa")),
            "rtl_gate": False,
            "expected_error_codes": sorted(exp.get("error_codes", [])),
            "mutation": meta.get("mutation"),
            "note": "checker/software-layer negative (dependency/scope/"
                    "guard etc); NOT a decoder architecture DLC vector; "
                    "must not be reported as architecturally ILLEGAL (§4.4)",
        })


def _adapt_negative_corpus(out_records):
    base = os.path.join(_TESTS, "negative")
    for path in sorted(glob.glob(os.path.join(base, "*", "expect.json"))):
        cdir = os.path.dirname(path)
        name = os.path.basename(cdir)
        exp = _load_json(path)
        out_records.append({
            "case_id": "checker_negative__%s" % name,
            "kind": "checker_negative",
            "category": "negative",
            "source": _rel(os.path.join(cdir, "case.nwisa")),
            "rtl_gate": False,
            "expected_error_codes": sorted(exp.get("error_codes", [])),
            "provider": exp.get("provider"),
            "note": "checker/software-layer negative (dependency/scope/"
                    "guard etc); NOT a decoder architecture DLC vector; "
                    "documentation contrast only (§9.4)",
        })


def _adapt_encode_negative(out_records):
    base = os.path.join(_TESTS, "encode_negative")
    for cdir in sorted(glob.glob(os.path.join(base, "*"))):
        if not os.path.isdir(cdir):
            continue
        name = os.path.basename(cdir)
        src = _rel(os.path.join(cdir, "case.nwisa"))
        exp = _load_json(os.path.join(cdir, "expect.json"))
        text = _read_text(os.path.join(cdir, "case.nwisa"))
        prog = Parser(text, os.path.join(cdir, "case.nwisa")).parse()
        try:
            encode_program(prog)
        except ENC.EncodeError as e:
            if e.code != exp.get("expected_code", "E_FORMAT_NO_FIT"):
                raise AssertionError("encode_negative code mismatch %s" % name)
            if e.reason != exp["reason"]:
                raise AssertionError("encode_negative reason mismatch %s"
                                     % name)
            if sorted(e.violations) != sorted(exp["violations"]):
                raise AssertionError("encode_negative violations mismatch %s"
                                     % name)
            out_records.append({
                "case_id": "encode_negative__%s" % name,
                "kind": "encode_negative",
                "category": "encode_negative",
                "source": src,
                "rtl_gate": False,
                "expected_code": e.code,
                "reason": e.reason,
                "violations": sorted(e.violations),
                "cliffs": sorted(e.cliffs or []),
                "note": "encoder/capacity LLD reject (§9.4); not a decoder "
                        "RTL DLC vector; validates CAPACITY contract and "
                        "no-opaque-split prohibition only",
            })
        else:
            raise AssertionError("encode_negative encoded OK: %s" % name)


def build():
    out_cases = []
    out_records = []
    _adapt_positive_programs(
        os.path.join(_TESTS, "smoke", "*", "case.nwisa"), "smoke",
        SMOKE_EXPECTED_REJECT, "smoke", out_cases, out_records)
    _adapt_positive_programs(
        os.path.join(_TESTS, "feature", "cases", "*", "case.nwisa"),
        "feature", FEATURE_EXPECTED_REJECT, "feature", out_cases,
        out_records)
    _adapt_feature_negative(out_records)
    _adapt_v2_legal_sample(out_cases, out_records)
    _adapt_v2_negative(out_records)
    _adapt_negative_corpus(out_records)
    _adapt_encode_negative(out_records)

    out_cases.sort(key=lambda c: c["case_id"])
    out_records.sort(key=lambda c: c["case_id"])

    files = {}
    manifest_cases = []
    jsonl_rows = []
    total_bytes = 0
    by_cat = {}
    for c in out_cases:
        blob = bytes.fromhex(c["bundle_hex"])
        total_bytes += len(blob)
        by_cat[c["category"]] = by_cat.get(c["category"], 0) + 1
        bfile = "cases/%s.bin" % c["case_id"]
        efile = "cases/%s.expect.json" % c["case_id"]
        files[bfile] = blob
        expect_obj = {
            "case_id": c["case_id"],
            "category": c["category"],
            "source": c["source"],
            "bundle_index": c["bundle_index"],
            "pc": c["pc"],
            "len_bytes": c["len_bytes"],
            "fmt": c["fmt"],
            "expect": "accept",
            "expected_rule_id": None,
            "expected_exception_class": "NONE",
            "decode": c["decode"],
        }
        files[efile] = (json.dumps(expect_obj, indent=2, sort_keys=True) +
                        "\n").encode("utf-8")
        manifest_cases.append({
            "case_id": c["case_id"],
            "category": c["category"],
            "source": c["source"],
            "bundle_index": c["bundle_index"],
            "bundle_file": bfile,
            "expect_file": efile,
            "bytes": len(blob),
            "sha256": _sha256(blob),
            "pc": c["pc"],
            "len_bytes": c["len_bytes"],
            "fmt": c["fmt"],
            "expect": "accept",
            "expected_rule_id": None,
        })
        jsonl_rows.append({
            "case_id": c["case_id"],
            "bundle_hex": c["bundle_hex"],
            "pc": c["pc"],
            "len_bytes": c["len_bytes"],
            "fmt": c["fmt"],
            "expect": "accept",
            "expected_rule_id": None,
            "expected_exception_class": "NONE",
            "category": c["category"],
            "source": c["source"],
        })

    by_kind = {}
    for r in out_records:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
    manifest = {
        "schema": SCHEMA_VERSION,
        "description": "D1 adapted corpus binary+expected-decode pairs and "
                       "classification metadata (§9.4)",
        "stats": {
            "bundle_cases": len(out_cases),
            "bundle_bytes": total_bytes,
            "by_category": dict(sorted(by_cat.items())),
            "metadata_records": len(out_records),
            "metadata_by_kind": dict(sorted(by_kind.items())),
        },
        "cases": manifest_cases,
        "records": out_records,
    }
    files["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True)
                              + "\n").encode("utf-8")
    jsonl_text = "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n"
        for r in jsonl_rows)
    return files, jsonl_text, manifest


def _write(files, jsonl_text):
    os.makedirs(CASES_DIR, exist_ok=True)
    for rel, data in sorted(files.items()):
        path = os.path.join(CORPUS_DIR, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    # remove stale files under cases/ not in expected set
    expected_case_files = set(
        os.path.basename(k) for k in files if k.startswith("cases/"))
    for name in sorted(os.listdir(CASES_DIR)):
        path = os.path.join(CASES_DIR, name)
        if os.path.isfile(path) and name not in expected_case_files:
            os.remove(path)
    with open(JSONL_PATH, "w") as f:
        f.write(jsonl_text)


def _check(files, jsonl_text):
    errs = []
    expected_rel = set(files.keys())
    actual_rel = set()
    if os.path.isdir(CORPUS_DIR):
        for root, _dirs, names in os.walk(CORPUS_DIR):
            for n in names:
                path = os.path.join(root, n)
                rel = os.path.relpath(path, CORPUS_DIR).replace(os.sep, "/")
                actual_rel.add(rel)
    for rel in sorted(expected_rel - actual_rel):
        errs.append("missing %s" % rel)
    for rel in sorted(actual_rel - expected_rel):
        errs.append("stale %s" % rel)
    for rel in sorted(expected_rel & actual_rel):
        path = os.path.join(CORPUS_DIR, rel)
        with open(path, "rb") as f:
            got = f.read()
        if got != files[rel]:
            errs.append("mismatch %s" % rel)
    if not os.path.exists(JSONL_PATH):
        errs.append("missing nwisa_corpus.jsonl")
    else:
        with open(JSONL_PATH, "r") as f:
            got = f.read()
        if got != jsonl_text:
            errs.append("mismatch nwisa_corpus.jsonl")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    files, jsonl_text, manifest = build()
    st = manifest["stats"]
    print("corpus cases=%d bytes=%d categories=%s records=%d kinds=%s"
          % (st["bundle_cases"], st["bundle_bytes"],
             ",".join("%s:%d" % kv for kv in st["by_category"].items()),
             st["metadata_records"],
             ",".join("%s:%d" % kv for kv in st["metadata_by_kind"].items())))
    if args.check:
        errs = _check(files, jsonl_text)
        if errs:
            for e in errs[:30]:
                sys.stderr.write("CORPUS DRIFT: %s\n" % e)
            sys.stderr.write("corpus drift errors=%d\n" % len(errs))
            return 1
        print("nwisa_corpus OK files=%d cases=%d"
              % (len(files) + 1, st["bundle_cases"]))
        return 0
    _write(files, jsonl_text)
    print("wrote %s (%d files) and %s"
          % (CORPUS_DIR, len(files), JSONL_PATH))
    return 0


if __name__ == "__main__":
    sys.exit(main())
