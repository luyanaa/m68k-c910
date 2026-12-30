#!/usr/bin/env python3
"""NWISA TC3 encode/decode validation runner.

Covers:
  * smoke + feature corpus encode -> decode -> IR semantic round-trip
    (with documented expected E_FORMAT_NO_FIT capacity rejects)
  * encode-negative capacity/cliff corpus (core/nwisa/tests/encode_negative)
  * targeted DLC-01..23 mutation coverage (every rule triggered specifically)
  * golden decode table determinism (core/nwisa/dec/gen_decode_tables.py)
  * random legal corpus bundle fuzz round-trip + random bit-corruption fuzz
  * format-choice cross-checks against catalog_draft expectations
  * v2corpus (200 legal programs) encodability statistics (honest, no split)

Exit 0 only when all checks pass.  Python 3 stdlib only.
"""

from __future__ import annotations

import copy
import glob
import json
import os
import random
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.spec import nwisa_spec as SPEC                       # noqa: E402
from nwisa.asm.assembler import assemble_file, assemble_text   # noqa: E402
from nwisa.asm.parser import Parser                             # noqa: E402
from nwisa.enc import encoder as ENC                            # noqa: E402
from nwisa.enc import opmodel as OM                             # noqa: E402
from nwisa.enc.program import (encode_program,                  # noqa: E402
                               compare_ir_programs)
from nwisa.dec import decoder as DEC                            # noqa: E402
from nwisa.dec import gen_decode_tables as GDT                  # noqa: E402

SMOKE_DIR = os.path.join(_HERE, "smoke")
FEATURE_DIR = os.path.join(_HERE, "feature", "cases")
ENCODE_NEG_DIR = os.path.join(_HERE, "encode_negative")
V2_LEGAL_DIR = os.path.join(_HERE, "v2corpus", "legal")

# Known unencodable existing corpus cases: the logical corpus was built
# without format constraints.  Each maps to the exact encoder diagnostic.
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


def _load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def _read_text(path):
    with open(path, "r") as f:
        return f.read()


# ---------------------------------------------------------------------------
# Raw bundle helpers (for targeted DLC mutations)
# ---------------------------------------------------------------------------
def _raw_bundle(fmt, slot_words, grp_mask=0):
    header = OM.pack_bits(OM.HEADER_FIELDS, {
        "fmt": fmt, "grp_mask": grp_mask, "reserved": 0})
    out = bytearray(header.to_bytes(4, "little"))
    for w in slot_words:
        out.extend(int(w & 0xFFFFFFFF).to_bytes(4, "little"))
    return bytes(out)


def _oword(opcode, opA=0, opB=0, opC=0):
    return OM.pack_bits(OM.O_WORD_FIELDS, {
        "opcode": opcode, "opA": opA, "opB": opB, "opC": opC})


def _osent():
    return _oword(OM.O_SENTINEL)


def _dword(h0, h1):
    return ((h0 & 0xFFFF) << 16) | (h1 & 0xFFFF)


def _dsent():
    return OM.encode_d_sentinel_half()


def _opcode(range_name, mnemonic, size=None, cond=None):
    e = OM.find_opcode(range_name, mnemonic, size, cond)
    if e is None:
        raise AssertionError("no opcode %r %r %r %r"
                             % (range_name, mnemonic, size, cond))
    return e["opcode"]


def _header_fmt(blob):
    h = int.from_bytes(blob[:4], "little")
    return OM.get_bits(OM.HEADER_FIELDS, "fmt", h)


def _x_byte_offset(blob, byte_index=0):
    fmt = _header_fmt(blob)
    f = OM.FORMAT_BY_ID[fmt]
    slot_index = f["slots"].index("X")
    return 4 + 4 * slot_index + byte_index


def _first_blob(src):
    res = assemble_text(src)
    if not res["ok"]:
        raise AssertionError("assembly failed: %s"
                             % [str(e) for e in res["errors"]])
    prog = json.loads(res["ir_json"])
    lay = encode_program(prog)
    if len(lay["bundles"]) != 1:
        raise AssertionError("expected single bundle, got %d"
                             % len(lay["bundles"]))
    return lay["bundles"][0], prog, lay


def _expect_reject(blob, rule_id):
    try:
        DEC.decode_bundle(blob)
    except DEC.DecodeError as e:
        return ("rejected", e.rule_id)
    return ("accepted", None)


# ---------------------------------------------------------------------------
# DLC-01..23 targeted mutation coverage
# ---------------------------------------------------------------------------
def _dlc_tests():
    """Return list of (dlc_id, method, expected_kind, callable)."""
    tests = []

    def t_dlc01():
        blob, _p, _l = _first_blob(".bundle\n    nop\n.end\n")
        b = bytearray(blob)
        h = int.from_bytes(b[:4], "little")
        h = (h & ~0x3F) | 16
        b[:4] = h.to_bytes(4, "little")
        return _expect_reject(bytes(b), "DLC-01")
    tests.append(("DLC-01", "header fmt := 16 (unallocated)", "reject",
                  t_dlc01))

    def t_dlc02():
        blob, _p, _l = _first_blob(".bundle\n    nop\n.end\n")
        b = bytearray(blob)
        h = int.from_bytes(b[:4], "little")
        h |= (1 << 21)
        b[:4] = h.to_bytes(4, "little")
        return _expect_reject(bytes(b), "DLC-02")
    tests.append(("DLC-02", "header reserved bit21 := 1", "reject", t_dlc02))

    def t_dlc03():
        blob, _p, _l = _first_blob(
            ".bundle\n    add.d r1, r0, 1000\n.end\n")
        b = bytearray(blob)
        # fmt1 96-OL: O slot0 opC (rb) LITREF width0 index0 -> index1 >= nL1
        if _header_fmt(blob) != 1:
            raise AssertionError("unexpected fmt %d" % _header_fmt(blob))
        b[4] = 0x91
        return _expect_reject(bytes(b), "DLC-03")
    tests.append(("DLC-03", "LITREF width0 index := 1 (nL=1)", "reject",
                  t_dlc03))

    def t_dlc04():
        blob, _p, _l = _first_blob(
            ".bundle\n    add.d r1, r0, 0x123456789\n.end\n")
        b = bytearray(blob)
        # fmt4 128-OL2: width1 index0 (0x98) -> odd index1 (0x99)
        b[4] = 0x99
        return _expect_reject(bytes(b), "DLC-04")
    tests.append(("DLC-04", "LITREF width1 index := 1 (odd)", "reject",
                  t_dlc04))

    def t_dlc05():
        blob, _p, _l = _first_blob(
            ".bundle\n    add.d r1, r0, 0x123456789\n.end\n")
        b = bytearray(blob)
        # fmt4 128-OL2: L slots at offsets 8 and 12; replace with 5 (lo=5,hi=0)
        b[8:12] = (5).to_bytes(4, "little")
        b[12:16] = (0).to_bytes(4, "little")
        bundle = DEC.decode_bundle(bytes(b))
        op = bundle["groups"][0]["ops"][0]
        rb = op["operands"][2]
        ok = (rb["kind"] == SPEC.KIND_IMM and rb["value"] == 5
              and rb["width"] == 64)
        return ("accepted", "value=%r width=%r" % (rb["value"],
                                                   rb["width"])) if ok \
            else ("accepted_wrong", repr(rb))
    tests.append(("DLC-05", "non-canonical 64-bit pair value=5 accepted "
                  "(class C)", "accept", t_dlc05))

    def t_dlc06():
        blob, _p, _l = _first_blob(".bundle\n    nop\n.end\n")
        b = bytearray(blob)
        # O word bytes: byte1 is opB; nop has zero operand bytes.
        b[4 + 1] = 0xFF
        return _expect_reject(bytes(b), "DLC-06")
    tests.append(("DLC-06", "nop unused opB byte := 0xFF", "reject", t_dlc06))

    def t_dlc07():
        blob, _p, _l = _first_blob(
            ".bundle\n    cmp.eq.d p2, r1, r2\n.end\n")
        b = bytearray(blob)
        # opA (pd) is memory byte2 of O slot; p2=0xA2 -> p3=0xA3 (odd)
        b[4 + 2] = 0xA3
        return _expect_reject(bytes(b), "DLC-07")
    tests.append(("DLC-07", "cmp pair pd p2 -> p3 (odd)", "reject", t_dlc07))

    def t_dlc08():
        blob, _p, _l = _first_blob(
            ".bundle\n    pand p5, p2, p3\n.end\n")
        b = bytearray(blob)
        b[4 + 2] = 0xA0  # pd := p0
        return _expect_reject(bytes(b), "DLC-08")
    tests.append(("DLC-08", "pand destination p5 -> p0", "reject", t_dlc08))

    def t_dlc09():
        blob, _p, _l = _first_blob(
            ".bundle\n    add.c r1, p2, r2, r3\n.end\n")
        b = bytearray(blob)
        b[_x_byte_offset(blob, 0)] = 0x00  # carry_cout p2 -> p0
        return _expect_reject(bytes(b), "DLC-09")
    tests.append(("DLC-09", "carry_cout aux p2 -> p0", "reject", t_dlc09))

    def t_dlc10():
        blob, _p, _l = _first_blob(
            ".bundle\n    amoand.w.aq r1, r2, [r3]\n.end\n")
        b = bytearray(blob)
        # modifier byte: .aq = ord1; set be bit2 -> 5 (be=1, ord=aq)
        b[_x_byte_offset(blob, 0)] = 0x05
        return _expect_reject(bytes(b), "DLC-10")
    tests.append(("DLC-10", "atomic modifier .aq -> .be.aq", "reject",
                  t_dlc10))

    def t_dlc11():
        g = _opcode(OM.RANGE_GUARD, "add", "d", None)
        words = [_oword(g, 0, 0, 0) for _ in range(5)]
        words.append(_dword(_dsent(), _dsent()))
        words.append(0)  # X slot 4 bytes
        blob = _raw_bundle(7, words, grp_mask=0)
        return _expect_reject(blob, "DLC-11")
    tests.append(("DLC-11", "5 guarded O ops on fmt7 (nX=1, 4 aux bytes)",
                  "reject", t_dlc11))

    def t_dlc12():
        blob, _p, _l = _first_blob(
            ".bundle\n    nop\n    ;;\n    nop\n.end\n")
        b = bytearray(blob)
        h = int.from_bytes(b[:4], "little")
        h |= (1 << (6 + 1))  # grp_mask bit at last_op_slot (slot1)
        b[:4] = h.to_bytes(4, "little")
        return _expect_reject(bytes(b), "DLC-12")
    tests.append(("DLC-12", "grp_mask bit at last_op_slot := 1", "reject",
                  t_dlc12))

    def t_dlc13():
        blob, _p, _l = _first_blob(
            ".bundle\n    (p1) add.d r1, r2, r3\n.end\n")
        b = bytearray(blob)
        # 1 guard byte consumed in X; unused X byte1 set nonzero
        b[_x_byte_offset(blob, 1)] = 0x01
        return _expect_reject(bytes(b), "DLC-13")
    tests.append(("DLC-13", "unused X byte1 := 1 (fmt2 OX)", "reject",
                  t_dlc13))

    def t_dlc14():
        reserved = OM.D_RESERVED[0]
        sent = _dsent()
        h0 = _dword(reserved << 12, 0) >> 16  # unused; build half directly
        half_reserved = (reserved << 12)
        words = [_osent() for _ in range(5)]
        words.append(_dword(half_reserved, sent))
        words.append(0)
        blob = _raw_bundle(7, words, grp_mask=0)
        return _expect_reject(blob, "DLC-14")
    tests.append(("DLC-14", "D half opcode := 10 (reserved)", "reject",
                  t_dlc14))

    def t_dlc15():
        # DLC-15 is a catalog-validation invariant (not decoder-runtime).
        base = OM.CAT.validate_catalog()
        bad_specs = list(OM.CAT.FORMAT_SPECS) + [
            (16, 1, 0, 3, 0, "bad nX3 > max_x_syllables 2")]
        errs = OM.CAT.validate_catalog(specs=bad_specs)
        if base:
            return ("catalog_reject", "baseline invalid: %r" % base)
        if not errs:
            return ("catalog_accept", "mutated catalog accepted")
        return ("catalog_reject", "n_errors=%d" % len(errs))
    tests.append(("DLC-15", "catalog validation: mutate FORMAT_SPECS nX3>2",
                  "catalog_reject", t_dlc15))

    def t_dlc16():
        blob, _p, _l = _first_blob(
            ".bundle\n    amoand.w.aq r1, r2, [r3]\n.end\n")
        b = bytearray(blob)
        b[_x_byte_offset(blob, 0)] = 0x03  # ord .so on atomic
        return _expect_reject(bytes(b), "DLC-16")
    tests.append(("DLC-16", "atomic modifier .aq -> .so", "reject",
                  t_dlc16))

    def t_dlc17():
        blob, _p, _l = _first_blob(
            ".bundle\n    add.d r1, r2, r3\n    ;;\n"
            "    add.d r4, r5, r6\n.end\n")
        b = bytearray(blob)
        # fmt3 O3; slot2 is unused O sentinel; set its opA byte nonzero
        if _header_fmt(blob) != 3:
            raise AssertionError("unexpected fmt %d" % _header_fmt(blob))
        b[4 + 2 * 4 + 2] = 0x01
        return _expect_reject(bytes(b), "DLC-17")
    tests.append(("DLC-17", "O sentinel 0xB1 unused slot opA := 1",
                  "reject", t_dlc17))

    def t_dlc18():
        blob, _p, _l = _first_blob(".bundle\n    nop\n.end\n")
        b = bytearray(blob)
        b[4 + 3] = 0xB2  # O opcode byte (byte3) := first free reserved
        return _expect_reject(bytes(b), "DLC-18")
    tests.append(("DLC-18", "nop opcode := 0xB2 (reserved free)", "reject",
                  t_dlc18))

    def t_dlc19():
        blob, _p, _l = _first_blob(
            ".bundle\n    ldx.w r1, [r2+r3]\n.end\n")
        b = bytearray(blob)
        b[4 + 1] = 0x80  # opB base r2 -> TEMP @0 (base GPR-only)
        return _expect_reject(bytes(b), "DLC-19")
    tests.append(("DLC-19", "ldx base operand GPR r2 -> TEMP @0", "reject",
                  t_dlc19))

    def t_dlc20():
        blob, _p, _l = _first_blob(
            ".bundle\n    ld.w r1, [r2+1000]\n.end\n")
        b = bytearray(blob)
        # fmt1 96-OL: L slot0 at offset 8; value 1000 -> 3000 (>2047)
        if _header_fmt(blob) != 1:
            raise AssertionError("unexpected fmt %d" % _header_fmt(blob))
        b[8:12] = (3000).to_bytes(4, "little")
        return _expect_reject(bytes(b), "DLC-20")
    tests.append(("DLC-20", "memory offset literal 1000 -> 3000 (>imm12)",
                  "reject", t_dlc20))

    def t_dlc21():
        jmp = _opcode(OM.RANGE_BASE, "jmp")
        call = _opcode(OM.RANGE_BASE, "call")
        words = [_oword(jmp, 0xC0, 0, 0),
                 _oword(call, 0xC0, 0, 0),
                 _osent()]
        blob = _raw_bundle(3, words, grp_mask=(1 << 0))
        return _expect_reject(blob, "DLC-21")
    tests.append(("DLC-21", "two CF ops; jmp in non-last group", "reject",
                  t_dlc21))

    def t_dlc22():
        blob = _raw_bundle(0, [_osent()], grp_mask=0)
        return _expect_reject(blob, "DLC-22")
    tests.append(("DLC-22", "fmt0 bundle with single O sentinel only",
                  "reject", t_dlc22))

    def t_dlc23():
        call = _opcode(OM.RANGE_BASE, "call")
        # fmt4 128-OL2: call target operand opA = LITREF width1 index0 (0x98)
        words = [_oword(call, 0x98, 0, 0), 0, 0]
        blob = _raw_bundle(4, words, grp_mask=0)
        return _expect_reject(blob, "DLC-23")
    tests.append(("DLC-23", "branch target LITREF width=1", "reject",
                  t_dlc23))

    return tests


def run_dlc_mutations(verbose=True):
    passed = 0
    failures = []
    rows = []
    for dlc_id, method, expected_kind, fn in _dlc_tests():
        try:
            kind, detail = fn()
            want_kind = {"reject": "rejected",
                         "accept": "accepted"}.get(expected_kind,
                                                   expected_kind)
            ok = (kind == want_kind and
                  (expected_kind in ("accept", "catalog_reject")
                   or detail == dlc_id))
            if not ok:
                raise AssertionError("got (%s, %r), expected %s %s"
                                     % (kind, detail, expected_kind,
                                        dlc_id))
            passed += 1
            rows.append((dlc_id, method, "%s:%s" % (kind, detail)))
            if verbose:
                print("  DLC PASS %-7s %-45s %s:%s"
                      % (dlc_id, method, kind, detail))
        except Exception as e:
            failures.append((dlc_id, str(e)))
            rows.append((dlc_id, method, "FAIL:" + str(e)))
            print("  DLC FAIL %-7s %s: %s" % (dlc_id, method, e))
    return passed, failures, rows


# ---------------------------------------------------------------------------
# Corpus round-trip
# ---------------------------------------------------------------------------
def _expected_reject(case_name, mapping):
    return mapping.get(case_name)


def run_corpus(base_glob, expected_reject, label, verbose=True):
    passed = 0
    failures = []
    rejected = 0
    for path in sorted(glob.glob(base_glob)):
        name = os.path.basename(os.path.dirname(path))
        try:
            res = assemble_file(path)
            if not res["ok"]:
                raise AssertionError("assembly failed: %s"
                                     % [str(e) for e in res["errors"]])
            prog = json.loads(res["ir_json"])
            exp = _expected_reject(name, expected_reject)
            try:
                lay = encode_program(prog)
            except ENC.EncodeError as e:
                if exp is None:
                    raise AssertionError("unexpected encode reject: %s" % e)
                if e.code != "E_FORMAT_NO_FIT" or e.reason != exp["reason"]:
                    raise AssertionError(
                        "diagnostic mismatch: got %s/%s want E_FORMAT_NO_FIT/%s"
                        % (e.code, e.reason, exp["reason"]))
                if sorted(e.violations) != sorted(exp["violations"]):
                    raise AssertionError(
                        "violations %r != %r"
                        % (e.violations, exp["violations"]))
                rejected += 1
                passed += 1
                if verbose:
                    print("  %s REJECT %-38s %s %s"
                          % (label, name, e.reason,
                             ",".join(e.violations)))
                continue
            if exp is not None:
                raise AssertionError("expected reject (%s) but encoded"
                                     % exp["reason"])
            # byte determinism: encode twice
            lay2 = encode_program(json.loads(res["ir_json"]))
            if lay2["stream"] != lay["stream"]:
                raise AssertionError("non-deterministic encoding")
            decoded = DEC.decode_program(lay["stream"])
            mism = compare_ir_programs(prog, {"bundles": decoded}, lay)
            if mism:
                raise AssertionError("round-trip mismatch: %s"
                                     % "; ".join(mism[:4]))
            passed += 1
            if verbose:
                print("  %s PASS   %-38s bundles=%d bytes=%d"
                      % (label, name, len(lay["bundles"]),
                         len(lay["stream"])))
        except Exception as e:
            failures.append((name, str(e)))
            print("  %s FAIL   %-38s %s" % (label, name, e))
    return passed, failures, rejected


# ---------------------------------------------------------------------------
# Encode-negative capacity/cliff dirs
# ---------------------------------------------------------------------------
def run_encode_negative(verbose=True):
    passed = 0
    failures = []
    if not os.path.isdir(ENCODE_NEG_DIR):
        return 0, [], 0
    for name in sorted(os.listdir(ENCODE_NEG_DIR)):
        cdir = os.path.join(ENCODE_NEG_DIR, name)
        if not os.path.isdir(cdir):
            continue
        try:
            exp = _load_json(os.path.join(cdir, "expect.json"))
            text = _read_text(os.path.join(cdir, "case.nwisa"))
            # Parser-only: capacity rejects include >13-op bundles that the
            # logical checker would reject earlier.
            prog = Parser(text, os.path.join(cdir, "case.nwisa")).parse()
            try:
                encode_program(prog)
            except ENC.EncodeError as e:
                if e.code != exp.get("expected_code", "E_FORMAT_NO_FIT"):
                    raise AssertionError("code %s != %s"
                                         % (e.code, exp.get("expected_code")))
                if e.reason != exp["reason"]:
                    raise AssertionError("reason %s != %s"
                                         % (e.reason, exp["reason"]))
                if sorted(e.violations) != sorted(exp["violations"]):
                    raise AssertionError("violations %r != %r"
                                         % (e.violations,
                                            exp["violations"]))
                if "cliffs" in exp and sorted(e.cliffs) != sorted(exp["cliffs"]):
                    raise AssertionError("cliffs %r != %r"
                                         % (e.cliffs, exp["cliffs"]))
                passed += 1
                if verbose:
                    print("  ENEG PASS %-38s %s %s cliffs=%s"
                          % (name, e.reason, ",".join(e.violations),
                             ",".join(e.cliffs)))
            else:
                raise AssertionError("expected reject but encoded")
        except Exception as e:
            failures.append((name, str(e)))
            print("  ENEG FAIL %-38s %s" % (name, e))
    return passed, failures, len(os.listdir(ENCODE_NEG_DIR))


# ---------------------------------------------------------------------------
# FormatCatalog provider integration with the existing assembler checker
# ---------------------------------------------------------------------------
def run_provider_integration(verbose=True):
    provider = ENC.BinaryFormatProvider()
    failures = []
    checked = 0
    for base, expected in ((os.path.join(SMOKE_DIR, "*", "case.nwisa"),
                            SMOKE_EXPECTED_REJECT),
                           (os.path.join(FEATURE_DIR, "*", "case.nwisa"),
                            FEATURE_EXPECTED_REJECT)):
        for path in sorted(glob.glob(base)):
            name = os.path.basename(os.path.dirname(path))
            try:
                res = assemble_file(path, catalog=provider)
                if name in expected:
                    if res["ok"]:
                        raise AssertionError("provider accepted unencodable")
                    codes = [e.code for e in res["errors"]]
                    if any(c != "E_FORMAT_NO_FIT" for c in codes):
                        raise AssertionError("non E_FORMAT_NO_FIT: %r" % codes)
                else:
                    if not res["ok"]:
                        raise AssertionError("provider rejected encodable: %s"
                                             % [str(e) for e in res["errors"]])
                checked += 1
            except Exception as e:
                failures.append((name, str(e)))
                print("  PROV FAIL %-38s %s" % (name, e))
    if verbose and not failures:
        print("  PROV PASS %d smoke+feature cases via BinaryFormatProvider checker"
              % checked)
    return checked, failures


# ---------------------------------------------------------------------------
# Golden decode tables check
# ---------------------------------------------------------------------------
def run_golden_check(verbose=True):
    failures = []
    try:
        tables = GDT.build_tables()
        want_json = GDT.render_json(tables)
        want_py = GDT.render_python(tables)
        got_json = _read_text(GDT.JSON_PATH)
        got_py = _read_text(GDT.PY_PATH)
        if got_json != want_json:
            failures.append(("golden.json", "committed JSON differs"))
        if got_py != want_py:
            failures.append(("golden.py", "committed Python differs"))
        # determinism of generation
        if GDT.render_json(GDT.build_tables()) != want_json:
            failures.append(("golden.json", "non-deterministic generation"))
        j = json.loads(got_json)
        if len(j["formats"]) != 16:
            failures.append(("golden.json", "formats != 16"))
        if len(j["opcode_table_256"]) != 256:
            failures.append(("golden.json", "opcode table != 256"))
        if len(j["scheme_a6_byte_decode"]) != 256:
            failures.append(("golden.json", "A6 decode table != 256"))
        if j["dlc_ids"] != ["DLC-%02d" % i for i in range(1, 24)]:
            failures.append(("golden.json", "DLC ids not DLC-01..23"))
        if verbose:
            if failures:
                print("  GOLDEN FAIL %s" % failures)
            else:
                print("  GOLDEN PASS formats=%d opcodes=%d a6=%d dlc=%d"
                      % (len(j["formats"]), len(j["opcode_table_256"]),
                         len(j["scheme_a6_byte_decode"]), len(j["dlc_ids"])))
    except Exception as e:
        failures.append(("golden", str(e)))
        print("  GOLDEN FAIL %s" % e)
    return (0 if failures else 1), failures


# ---------------------------------------------------------------------------
# Format-choice cross-checks vs catalog_draft expectations
# ---------------------------------------------------------------------------
def _single_plan(src):
    res = assemble_text(src)
    if not res["ok"]:
        raise AssertionError("assembly failed: %s"
                             % [str(e) for e in res["errors"]])
    prog = json.loads(res["ir_json"])
    plan = ENC._plan(ENC.lower_bundle(prog["bundles"][0]), {})
    return plan["fmt"]["fmt"], plan


def run_cross_validation(verbose=True):
    checks = [
        ("nop -> fmt0 64-O",
         ".bundle\n    nop\n.end\n", 0),
        ("guarded ALU -> fmt2 96-OX",
         ".bundle\n    (p1) add.d r1, r2, r3\n.end\n", 2),
        ("1 op + 1 literal -> fmt1 96-OL",
         ".bundle\n    add.d r1, r0, 1000\n.end\n", 1),
        ("5 guarded ALU + 1 literal -> fmt14 512-O11X2L2 (R-4 fix)",
         ".bundle\n    (p1) add.d r1, r0, 1000\n"
         "    (p1) add.d r2, r0, 1\n    (p1) add.d r3, r0, 1\n"
         "    (p1) add.d r4, r0, 1\n    (p1) add.d r5, r0, 1\n.end\n", 14),
        ("6 D-eligible ALU -> fmt7 256-O5DX (duplex wins over 384)",
         ".bundle\n    add.d r1, r0, r0\n    add.d r2, r0, r0\n"
         "    add.d r3, r0, r0\n    add.d r4, r0, r0\n"
         "    add.d r5, r0, r0\n    add.d r6, r0, r0\n.end\n", 7),
        ("2 D-eligible ALU -> fmt3 128-O3 (smaller O-only format wins)",
         ".bundle\n    add.d r1, r0, r0\n    add.d r2, r0, r0\n.end\n", 3),
    ]
    failures = []
    for desc, src, want in checks:
        try:
            got, plan = _single_plan(src)
            if got != want:
                failures.append((desc, "fmt%d != fmt%d" % (got, want)))
            elif verbose:
                print("  XCHECK PASS %-55s fmt%d %s"
                      % (desc, got, OM.FORMAT_BY_ID[got]["name"]))
        except Exception as e:
            failures.append((desc, str(e)))
            print("  XCHECK FAIL %s: %s" % (desc, e))
    return (len(checks) - len(failures)), failures


# ---------------------------------------------------------------------------
# Directed D-syllable duplex coverage (pair, single+sentinel, mixed+group)
# ---------------------------------------------------------------------------
def run_directed_d(verbose=True):
    failures = []
    checks = 0

    def _program(src):
        res = assemble_text(src)
        if not res["ok"]:
            raise AssertionError("assembly failed: %s"
                                 % [str(e) for e in res["errors"]])
        return json.loads(res["ir_json"])

    # 1) 7 D-eligible ops: fmt7 O5 D1 X1; D slot holds two real halves
    #    (incl. D not with B_imm=1, D shift, D size=.w).
    src1 = """
.bundle
    not.d r1, 3
    add.d r2, r0, 3
    sub.w r3, r0, 2
    and.d r4, r0, r0
    or.d r5, r0, r0
    xor.d r6, r0, r0
    sra.d r7, r0, 3
.end
"""
    try:
        prog = _program(src1)
        lay = encode_program(prog)
        plan = lay["plans"][0]
        if plan["fmt"]["fmt"] != 7:
            raise AssertionError("expected fmt7, got fmt%d"
                                 % plan["fmt"]["fmt"])
        ds = plan["assignment"]["d_slots"]
        if len(ds) != 1 or ds[0][1] is None:
            raise AssertionError("expected one full 2-real D pair")
        dec = DEC.decode_program(lay["stream"])
        mism = compare_ir_programs(prog, {"bundles": dec}, lay)
        if mism:
            raise AssertionError("roundtrip mismatch: %s" % mism[:3])
        checks += 1
        if verbose:
            print("  DIRECT PASS D_pair_not_imm_shift fmt7 2 real halves")
    except Exception as e:
        failures.append(("D_pair_not_imm_shift", str(e)))
        print("  DIRECT FAIL D_pair_not_imm_shift: %s" % e)

    # 2) 6 D-eligible ops: fmt7 O5 D1; D slot = real H0 + sentinel H1
    src2 = """
.bundle
    add.d r1, r0, r0
    add.d r2, r0, r0
    add.d r3, r0, r0
    add.d r4, r0, r0
    add.d r5, r0, r0
    add.d r6, r0, r0
.end
"""
    try:
        prog = _program(src2)
        lay = encode_program(prog)
        plan = lay["plans"][0]
        ds = plan["assignment"]["d_slots"]
        if plan["fmt"]["fmt"] != 7 or len(ds) != 1 or ds[0][1] is not None:
            raise AssertionError("expected fmt7 single real+sentinel D half")
        # canonical placement: real H0 (bits[31:16]), sentinel H1 (bits[15:0])
        blob = lay["bundles"][0]
        f = OM.FORMAT_BY_ID[7]
        d_slot = f["slots"].index("D")
        word = int.from_bytes(blob[4 + 4 * d_slot:8 + 4 * d_slot], "little")
        h1 = word & 0xFFFF
        if h1 != (OM.D_SENTINEL << 12):
            raise AssertionError("D sentinel H1 wrong: 0x%04X" % h1)
        dec = DEC.decode_program(lay["stream"])
        mism = compare_ir_programs(prog, {"bundles": dec}, lay)
        if mism:
            raise AssertionError("roundtrip mismatch: %s" % mism[:3])
        checks += 1
        if verbose:
            print("  DIRECT PASS D_single_real_plus_sentinel fmt7 H0/H1")
    except Exception as e:
        failures.append(("D_single_real_plus_sentinel", str(e)))
        print("  DIRECT FAIL D_single_real_plus_sentinel: %s" % e)

    # 3) Forced fmt10 (O6 D2 X1 L2): groups 5/1/1/1 => suffix group2 (1 op)
    #    occupies mixed D slot0 with a group boundary bit; group3 D slot1.
    # Build groups 5/1/1/1 (8 ops) explicitly.
    src3_groups = ".bundle\n" + "".join(
        "    add.d r%d, r0, r0\n" % i for i in range(1, 6)) + ";;\n" + \
        "    add.d r6, r0, r0\n;;\n    add.d r7, r0, r0\n;;\n" + \
        "    add.d r0, r0, r0\n.end\n"
    try:
        prog = _program(src3_groups)
        b = prog["bundles"][0]
        provider = ENC.BinaryFormatProvider()
        blob = provider.encode(b, "fmt10")
        dec = DEC.decode_bundle(blob)
        if len(dec["groups"]) != 4:
            raise AssertionError("expected 4 groups, got %d"
                                 % len(dec["groups"]))
        mism = compare_ir_programs({"bundles": [b]}, {"bundles": [dec]}, None)
        if mism:
            raise AssertionError("roundtrip mismatch: %s" % mism[:3])
        checks += 1
        if verbose:
            print("  DIRECT PASS D_mixed_plus_group_boundary forced fmt10")
    except Exception as e:
        failures.append(("D_mixed_plus_group_boundary", str(e)))
        print("  DIRECT FAIL D_mixed_plus_group_boundary: %s" % e)

    return checks, failures

# ---------------------------------------------------------------------------
# Fuzz: random legal bundle round-trip + random corruption
# ---------------------------------------------------------------------------
def _collect_fuzz_pool(limit_programs=200):
    pool = []
    for path in sorted(glob.glob(os.path.join(V2_LEGAL_DIR, "*",
                                              "case.nwisa")))[:limit_programs]:
        res = assemble_file(path)
        if not res["ok"]:
            continue
        prog = json.loads(res["ir_json"])
        for b in prog["bundles"]:
            has_label = False
            for g in b.get("groups", []):
                for op in g.get("ops", []):
                    for opnd in op.get("operands", []):
                        if opnd.get("kind") == SPEC.KIND_LABEL:
                            has_label = True
            if has_label:
                continue
            try:
                ENC._plan(ENC.lower_bundle(b), {})
            except ENC.EncodeError:
                continue
            pool.append(copy.deepcopy(b))
    return pool


def run_fuzz(verbose=True, n_roundtrip=200, n_corrupt=200):
    failures = []
    pool = _collect_fuzz_pool()
    rng = random.Random(20261230)
    rng.shuffle(pool)
    selected = pool[:n_roundtrip]
    if len(selected) < n_roundtrip:
        failures.append(("fuzz", "pool too small: %d" % len(selected)))
    provider = ENC.BinaryFormatProvider()
    encoded = []
    rt_ok = 0
    for b in selected:
        try:
            blob = provider.encode(b, None)
            if provider.encode(b, None) != blob:
                raise AssertionError("non-deterministic single bundle encode")
            dec = DEC.decode_bundle(blob)
            mism = compare_ir_programs({"bundles": [b]},
                                       {"bundles": [dec]}, None)
            if mism:
                raise AssertionError("mismatch: %s" % "; ".join(mism[:3]))
            encoded.append(blob)
            rt_ok += 1
        except Exception as e:
            failures.append(("fuzz-rt", str(e)))
            if len(failures) < 5:
                print("  FUZZ RT FAIL %s" % e)
    # random bit corruption: decoder must either decode or raise DecodeError
    rule_counts = {}
    accepted = 0
    for blob in encoded[:n_corrupt]:
        b = bytearray(blob)
        nflips = rng.randint(1, 3)
        for _ in range(nflips):
            bit = rng.randrange(len(b) * 8)
            b[bit // 8] ^= (1 << (bit % 8))
        try:
            DEC.decode_bundle(bytes(b))
            accepted += 1
        except DEC.DecodeError as e:
            rule_counts[e.rule_id] = rule_counts.get(e.rule_id, 0) + 1
        except Exception as e:
            failures.append(("fuzz-corrupt",
                             "unexpected %s: %s" % (type(e).__name__, e)))
            if len(failures) < 8:
                print("  FUZZ CORRUPT FAIL %s: %s" % (type(e).__name__, e))
    if verbose:
        print("  FUZZ round-trip %d/%d bundles; corruption trials=%d "
              "accepted=%d rejected=%d rules=%s"
              % (rt_ok, len(selected), len(encoded[:n_corrupt]), accepted,
                 sum(rule_counts.values()),
                 ",".join("%s:%d" % kv for kv in sorted(rule_counts.items()))))
    return rt_ok, len(selected), accepted, rule_counts, failures


# ---------------------------------------------------------------------------
# v2corpus 200 legal programs: encodability statistics (honest)
# ---------------------------------------------------------------------------
def run_v2_stats(verbose=True):
    prog_total = 0
    prog_encodable = 0
    prog_fail_reason = {}
    prog_fail_violation = {}
    bundle_total = 0
    bundle_encodable = 0
    bundle_fail_reason = {}
    bundle_fail_violation = {}
    roundtrip_ok = 0
    mismatches = []
    for path in sorted(glob.glob(os.path.join(V2_LEGAL_DIR, "*",
                                              "case.nwisa"))):
        prog_total += 1
        res = assemble_file(path)
        if not res["ok"]:
            mismatches.append((path, "assembly failed"))
            continue
        prog = json.loads(res["ir_json"])
        for b in prog["bundles"]:
            bundle_total += 1
            try:
                ENC._plan(ENC.lower_bundle(b), {},
                          unresolved_label_value=0, data_labels={})
                bundle_encodable += 1
            except ENC.EncodeError as e:
                bundle_fail_reason[e.reason] = \
                    bundle_fail_reason.get(e.reason, 0) + 1
                for v in e.violations:
                    bundle_fail_violation[v] = \
                        bundle_fail_violation.get(v, 0) + 1
        try:
            lay = encode_program(prog)
        except ENC.EncodeError as e:
            prog_fail_reason[e.reason] = \
                prog_fail_reason.get(e.reason, 0) + 1
            for v in e.violations:
                prog_fail_violation[v] = prog_fail_violation.get(v, 0) + 1
            continue
        prog_encodable += 1
        try:
            decoded = DEC.decode_program(lay["stream"])
            mm = compare_ir_programs(prog, {"bundles": decoded}, lay)
            if mm:
                mismatches.append((path, "; ".join(mm[:3])))
            else:
                roundtrip_ok += 1
        except Exception as e:
            mismatches.append((path, "%s: %s" % (type(e).__name__, e)))
    stats = {
        "programs_total": prog_total,
        "programs_encodable_without_split": prog_encodable,
        "programs_fail_reason": prog_fail_reason,
        "programs_fail_violation": prog_fail_violation,
        "bundles_total": bundle_total,
        "bundles_encodable_optimistic": bundle_encodable,
        "bundles_fail_reason": bundle_fail_reason,
        "bundles_fail_violation": bundle_fail_violation,
        "roundtrip_ok": roundtrip_ok,
        "mismatches": len(mismatches),
    }
    if verbose:
        print("  V2 programs: %d total, %d fully encodable without split "
              "(fail reasons=%s)"
              % (prog_total, prog_encodable, prog_fail_reason))
        print("  V2 programs first-fail violations: %s"
              % prog_fail_violation)
        print("  V2 bundles: %d total, %d encodable (optimistic label), "
              "%d fail (reasons=%s)"
              % (bundle_total, bundle_encodable,
                 bundle_total - bundle_encodable, bundle_fail_reason))
        print("  V2 bundle fail violations: %s" % bundle_fail_violation)
        print("  V2 encodable program roundtrips OK: %d/%d, mismatches=%d"
              % (roundtrip_ok, prog_encodable, len(mismatches)))
        for p, m in mismatches[:5]:
            print("  V2 MISMATCH %s: %s" % (p, m))
    return stats, mismatches


# ---------------------------------------------------------------------------
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    quiet = "--quiet" in argv

    print("== TC3 smoke corpus encode round-trip ==")
    sp, sf, srej = run_corpus(
        os.path.join(SMOKE_DIR, "*", "case.nwisa"),
        SMOKE_EXPECTED_REJECT, "SMOKE", verbose=not quiet)
    print("== TC3 feature corpus encode round-trip ==")
    fp, ff, frej = run_corpus(
        os.path.join(FEATURE_DIR, "*", "case.nwisa"),
        FEATURE_EXPECTED_REJECT, "FEATURE", verbose=not quiet)
    print("== TC3 encode-negative capacity/cliff dirs ==")
    np, nf, ncount = run_encode_negative(verbose=not quiet)
    print("== TC3 DLC-01..23 targeted mutation coverage ==")
    dp, df, drow = run_dlc_mutations(verbose=not quiet)
    print("== TC3 FormatCatalog provider <-> checker integration ==")
    pp, pf = run_provider_integration(verbose=not quiet)
    print("== TC3 golden decode tables ==")
    gp, gf = run_golden_check(verbose=not quiet)
    print("== TC3 format-choice cross-validation ==")
    xp, xf = run_cross_validation(verbose=not quiet)
    print("== TC3 directed D-syllable coverage ==")
    ddp, ddf = run_directed_d(verbose=not quiet)
    print("== TC3 random legal bundle fuzz ==")
    rt_ok, rt_n, corrupt_acc, corrupt_rules, fz_fail = run_fuzz(
        verbose=not quiet)
    print("== TC3 v2corpus encodability statistics ==")
    stats, v2_mismatches = run_v2_stats(verbose=not quiet)

    all_failures = (sf + ff + pf + nf + df + gf + xf + ddf +
                    [("fuzz", str(e)) for e in fz_fail] +
                    [("v2", m) for m in v2_mismatches])
    print("\n== Summary ==")
    print("smoke:      %d passed (%d expected capacity rejects), %d failed"
          % (sp, srej, len(sf)))
    print("feature:    %d passed (%d expected capacity rejects), %d failed"
          % (fp, frej, len(ff)))
    print("encode-neg: %d passed, %d failed" % (np, len(nf)))
    print("DLC 01..23: %d passed, %d failed" % (dp, len(df)))
    print("provider:   %d cases, %d failed" % (pp, len(pf)))
    print("golden:     %s" % ("PASS" if gp else "FAIL"))
    print("xcheck:     %d passed, %d failed" % (xp, len(xf)))
    print("D-directed: %d passed, %d failed" % (ddp, len(ddf)))
    print("fuzz:       %d/%d round-trip; corruption accepted=%d rejected=%d"
          % (rt_ok, rt_n, corrupt_acc, sum(corrupt_rules.values())))
    print("v2 stats:   programs %d/%d encodable; bundles %d/%d encodable"
          % (stats["programs_encodable_without_split"],
             stats["programs_total"],
             stats["bundles_encodable_optimistic"],
             stats["bundles_total"]))
    ok = not all_failures
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
