#!/usr/bin/env python3
"""Pass 3 (P3-E) closure hard-gate parser/aggregator.

Collects all contract section 11.3 FINAL evidence lines from the observed
regression/TB logs in an evidence directory, checks every hard gate 1-5 from
P3-CONTRACT section 11.4, prints the normalized evidence lines and finally:

  NWDEC_P3_GATE FINAL errors=<n> failures=<none|token[,token...]>

Truthfulness: every counter is parsed from a log produced by a real execution;
missing evidence or a nonzero error counter becomes a named failure.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import p3_final_adapters as AD  # noqa: E402

REQUIRED_TOKEN_CFGS = [
    "none", "SHADOW", "SHADOW_P2", "SHADOW_P2_P2B",
    "SHADOW_P2_P2B_P2C", "SHADOW_P2_P2B_P2C_P2D",
]
REQUIRED_BUILD_CONFIGS = [
    "default", "SHADOW", "SHADOW_P2", "SHADOW_P2_P2B",
    "SHADOW_P2_P2B_P2C", "SHADOW_P2_P2B_P2C_P2D",
    "SHADOW_P2_P2B_P2C_P2D_SWITCH", "NWISA_C910",
]
REQUIRED_UNIT_BUILDS = [
    "unit_ct_nwisa_mmt", "unit_ct_nwisa_biq_view",
    "unit_ct_nwisa_rob_meta", "unit_ct_nwisa_rob_pc",
    "unit_ct_nwisa_sb_assemble", "unit_ct_nwisa_pcf_create_adapter",
    "unit_ct_nwisa_bfi_wrap", "unit_ct_nwisa_ifu_tap",
    "unit_ct_nwisa_redirect_adapter", "unit_ct_nwisa_pred_adapter",
    "unit_ct_nwisa_bju_pcfifo", "unit_ct_nwisa_bju_arm",
    "unit_ct_nwisa_decode_core", "unit_ct_nwisa_uop_emit",
]
REQUIRED_GEN_CHECKS = [
    "vendor_surgery", "nwisa_surgery", "uisa_gen", "nwisa_uop_map",
    "nwisa_uop_map_golden_selfcheck", "d2_gen_fmt_lut",
    "nwisa_gen_d4_directed", "nwisa_gen_dlc_matrix", "nwisa_gen_corpus",
    "nwisa_dec_tables", "p3b_ifu_surgery", "nwisa_p3d_anchor_check",
]
FROZEN_PATTERNS = {
    "MMT": r"^NWDEC_P3_MMT FINAL ops=\d+ alloc=\d+ rel=\d+ "
           r"max_occ=\d+ full_bp=\d+ flush_clears=\d+ live_after_flush=\d+ "
           r"errors=\d+$",
    "PCFIFO": r"^NWDEC_P3_PCFIFO FINAL depth=\d+ creates=\d+ pops=\d+ "
              r"reads=\d+ max_occ=\d+ full_bp=\d+ flush_clears=\d+ "
              r"create_gated=\d+ errors=\d+$",
    "BJU": r"^NWDEC_P3_BJU FINAL cases=\d+ direct=\d+ indirect=\d+ "
           r"misalign=\d+ range_canon=\d+ link=\d+ cmplt=\d+ errors=\d+$",
    "BIQ": r"^NWDEC_P3_BIQ FINAL vectors=\d+ fields=\d+ mismatches=\d+ "
           r"errors=\d+$",
    "ROBPC": r"^NWDEC_P3_ROBPC FINAL cases=\d+ macros=\d+ retires=\d+ "
             r"mismatches=\d+ errors=\d+$",
    "SIDEBAND": r"^NWDEC_P3_SIDEBAND FINAL uops=\d+ checks=\d+ "
                r"violations=\d+$",
    "TAP": r"^NWDEC_P3_TAP FINAL checks=\d+ beats=\d+ errors=\d+$",
    "BFI": r"^NWDEC_P3_BFI FINAL frames=\d+ exc=\d+ halt=\d+ errors=\d+$",
    "SPLICE": r"^NWDEC_P3_SPLICE FINAL frames=\d+ bundles=\d+ uops=\d+ "
              r"meta_matched=\d+ errors=\d+$",
    "PRED": r"^NWDEC_P3_PRED FINAL checks=\d+ errors=\d+ pred_en=[01]$",
}


def read(p: Path) -> str:
    try:
        return p.read_text(errors="replace")
    except OSError:
        return ""


def get_fields(line: str) -> dict[str, int]:
    out = {}
    for tok in line.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            try:
                out[k] = int(v)
            except ValueError:
                out[k] = v  # type: ignore
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--evidence-dir",
                    default=os.path.join(
                        os.environ.get("TMPDIR", "/home/yanlu/gentmp/tmp"),
                        "p3e/logs"))
    ap.add_argument("--p3b-dir", default="/tmp/opencode/p3e_p3b")
    ap.add_argument("--smoke-dir",
                    default=os.path.join(
                        os.environ.get("TMPDIR", "/home/yanlu/gentmp/tmp"),
                        "p3e/smoke_gen"))
    args = ap.parse_args(argv)
    ev = Path(args.evidence_dir)
    failures: list[str] = []
    notes: list[str] = []

    def fail(tag: str):
        if tag not in failures:
            failures.append(tag)

    # ---------- collect frozen lines from logs ----------
    adapter_lines, sources, missing = AD.derive_all(ev, Path(args.p3b_dir),
                                                    Path(args.smoke_dir))
    for m in missing:
        fail("gate2_missing_final_" + m)
    for k, v in sorted(sources.items()):
        if not v:
            fail("missing_log_" + k)

    # Print normalized evidence lines + gate check lines.
    for line in adapter_lines:
        print(line)

    # Also print the neutrality/surgery evidence lines collected in gate 1.
    tok_raw = read(ev / "token_identity.log")
    ba_raw = read(ev / "block_audit.log")
    for mm in re.finditer(r"^NWDEC_P3_TOKEN_IDENTITY .+$", tok_raw, re.M):
        print(mm.group(0))
    for mm in re.finditer(r"^NWDEC_P3_NWISA_SURGERY .+$", ba_raw, re.M):
        print(mm.group(0))

    # Parse into dict
    final = {}
    for line in adapter_lines:
        hdr = line.split()[0]
        tag = hdr.replace("NWDEC_P3_", "")
        final[tag] = line
    for tag, pat in FROZEN_PATTERNS.items():
        if tag in final and not re.match(pat, final[tag]):
            fail("gate2_bad_format_" + tag)

    # ---------- gate 2: standalone NWISA TBs + MMT report ----------
    for tag in ("MMT", "PCFIFO", "BJU", "BIQ", "ROBPC", "SIDEBAND",
                "TAP", "BFI", "PRED"):
        if tag not in final:
            fail("gate2_missing_" + tag)
            continue
        f = get_fields(final[tag])
        if tag == "SIDEBAND":
            if f.get("violations", 1) != 0:
                fail("gate2_violations_" + tag)
        else:
            if f.get("errors", 1) != 0:
                fail("gate2_errors_" + tag)
        if tag in ("BIQ", "ROBPC") and f.get("mismatches", 1) != 0:
            fail("gate2_mismatch_" + tag)
        if tag == "MMT" and f.get("live_after_flush", 1) != 0:
            fail("gate2_mmt_live_after_flush")
        if tag == "PCFIFO" and f.get("depth", 0) != 32:
            fail("gate2_pcfifo_depth")

    # extra lane TB evidence (not in the frozen §11.3 line list but required
    # by gate 2: D4 meta tap, pcf adapter, fault token, BIQ consumption)
    extra_checks = {
        "D4_META": r"^NWDEC_P3_D4_META FINAL cases=\d+ mismatches=\d+ errors=\d+$",
        "PCF_ADAPTER": r"^NWDEC_P3_PCF_ADAPTER FINAL checks=\d+ errors=\d+$",
        "FAULT": r"^NWDEC_P3_FAULT FINAL .*errors=\d+$",
        "BIQCONSUME": r"^NWDEC_P3D_BIQCONSUME FINAL vectors=\d+ fields=\d+ "
                      r"mismatches=\d+ errors=\d+$",
    }
    all_lines = read(ev / "p3c.log") + "\n" + read(ev / "p3d.log")
    for tag, pat in extra_checks.items():
        m = re.search(pat, all_lines, re.M)
        if not m:
            fail("gate2_missing_" + tag)
            continue
        f = get_fields(m.group(0))
        if f.get("errors", 1) != 0 or f.get("mismatches", 0) != 0:
            fail("gate2_errors_" + tag)

    p3c_report = read(ROOT / "core/rtl/P3-C-REPORT.md")
    if "MMT 实现选择" not in p3c_report or "时序/面积粗评" not in p3c_report:
        fail("gate2_mmt_report_missing")

    # ---------- gate 3: real-splice smoke + bridge-gap documentation -----
    if "SPLICE" not in final:
        fail("gate3_missing_splice")
    else:
        f = get_fields(final["SPLICE"])
        if f.get("errors", 1) != 0:
            fail("gate3_splice_errors")
        if f.get("uops", 0) <= 0 or f.get("bundles", 0) <= 0 or \
                f.get("frames", 0) <= 0:
            fail("gate3_splice_zero_counts")
        if f.get("meta_matched", -1) != f.get("uops", -2):
            fail("gate3_splice_meta_mismatch")
    e_report = read(ROOT / "core/rtl/P3-E-REPORT.md")
    if "bridge gap" not in e_report:
        fail("gate3_bridge_gap_not_documented")

    # ---------- gate 4: D2/D3/D4 regressions + no arch-exec claim ---------
    d2 = read(ev / "d2_fab.log")
    d3 = read(ev / "d3.log")
    d4 = read(ev / "d4.log")
    checks4 = [
        ("d2_fab", r"^NWDEC_D2_FAB FINAL .+errors=(\d+)$", d2),
        ("d2_bfi", r"^NWDEC_D2_BFI FINAL .+errors=(\d+)$", d2),
        ("d2_inv", r"^NWDEC_D2_INV FINAL checks=\d+ violations=(\d+)$", d2),
        ("d2_check", r"^D2_CHECK RESULT errors=(\d+) mismatches=(\d+)$", d2),
        ("d4_map", r"^NWDEC_D4_MAP FINAL .+mismatches=(\d+) errors=(\d+)$", d4),
        ("d4_emit", r"^NWDEC_D4_EMIT FINAL .+errors=(\d+) violations=(\d+)$", d4),
        ("d4_inv", r"^NWDEC_D4_INV FINAL checks=\d+ violations=(\d+)$", d4),
        ("d4_worst", r"^NWDEC_D4_WORST FINAL .+ceiling_ok=(\d+)$", d4),
        ("d4_gate", r"^NWDEC_D4_GATE FINAL errors=(\d+) failures=(\S+)$", d4),
    ]
    for tag, pat, text in checks4:
        m = re.search(pat, text, re.M)
        if not m:
            fail("gate4_missing_" + tag)
            continue
        vals = [int(x) for x in m.groups() if x.isdigit()]
        if tag == "d4_worst":
            if vals[0] != 1:
                fail("gate4_fail_" + tag)
        elif tag == "d4_gate":
            if vals[0] != 0 or m.group(2) != "none":
                fail("gate4_fail_" + tag)
        else:
            if any(v != 0 for v in vals):
                fail("gate4_fail_" + tag)

    m = re.search(r"^NWDEC_D3_RUNNER FINAL .*PASS$", d3, re.M)
    if not m:
        fail("gate4_missing_or_fail_d3")
    # D1 harness zero schema errors (174 + 368 corpus cases)
    d1_cases = {}
    for txt in (d3, d4):
        for mm in re.finditer(
                r"^NWDEC_D1_HARNESS FINAL cases=(\d+) schema_errors=(\d+)$",
                txt, re.M):
            d1_cases[int(mm.group(1))] = int(mm.group(2))
    for c in (174, 368):
        if d1_cases.get(c, 1) != 0:
            fail("gate4_d1_harness_%d" % c)
    if "不声称 NWISA 架构执行" not in e_report:
        fail("gate4_no_arch_exec_claim_missing")
    if "switch" not in e_report:
        fail("gate4_switch_nonclaim_missing")

    # ---------- gate 1: default neutrality + deterministic closure --------
    tok = tok_raw
    tok_cfg = {}
    for mm in re.finditer(r"^NWDEC_P3_TOKEN_IDENTITY cfg=(\S+) ok=([01])$",
                          tok, re.M):
        tok_cfg[mm.group(1)] = int(mm.group(2))
    for cfg in REQUIRED_TOKEN_CFGS:
        if tok_cfg.get(cfg, 0) != 1:
            fail("gate1_token_" + cfg)
    if not tok_cfg:
        fail("gate1_token_missing")

    ba = ba_raw
    mm = re.search(
        r"^NWDEC_P3_NWISA_SURGERY check=([01]) audit_errors=(\d+)$", ba, re.M)
    if not mm:
        fail("gate1_block_audit_missing")
    elif mm.group(1) != "1" or int(mm.group(2)) != 0:
        fail("gate1_block_audit_fail")

    gc = read(ev / "gen_checks.log")
    gen_rc = {}
    for mm in re.finditer(r"^NWDEC_P3_GENCHECK id=(\S+) rc=([01]) ", gc, re.M):
        gen_rc[mm.group(1)] = int(mm.group(2))
    for cid in REQUIRED_GEN_CHECKS:
        if gen_rc.get(cid, 1) != 0:
            fail("gate1_gen_" + cid)
    if not gen_rc:
        fail("gate1_genchecks_missing")

    for suite in ("baseline", "floor", "shadow"):
        rcf = ev / (suite + ".rc")
        rc = None
        try:
            rc = int(rcf.read_text().strip())
        except OSError:
            pass
        if rc != 0:
            fail("gate1_" + suite + "_rc")
        log = read(ev / (suite + ".stdout.log"))
        if suite == "baseline":
            for c in ("hello_world", "ISA_IMAC"):
                if ("PASS: " + c) not in log:
                    fail("gate1_baseline_" + c)
        elif suite == "floor":
            npass = log.count("PASS")
            if npass < 7 or "FAIL" in log:
                fail("gate1_floor_cases")
        elif suite == "shadow":
            npass = log.count(" PASS ")
            if npass < 5 or "FAIL" in log:
                fail("gate1_shadow_cases")

    mx = read(ev / "mutex.log")
    mm = re.search(
        r"^NWDEC_P3_MUTEX matrix_combines=(\d+) code_guard=([01]) "
        r"errors=(\d+)$", mx, re.M)
    if not mm:
        fail("gate1_mutex_missing")
    else:
        if int(mm.group(1)) != 0 or int(mm.group(3)) != 0:
            fail("gate1_mutex_fail")
        if mm.group(2) == "0":
            notes.append("mutex_compile_guard=0(config matrix never combines)")

    bm = read(ev / "build_matrix.log")
    build_rc = {}
    for mm in re.finditer(
            r"^NWDEC_P3_BUILD config=(\S+) kind=(?:chip|unit) rc=([01])$",
            bm, re.M):
        build_rc[mm.group(1)] = int(mm.group(2))
    for cfg in REQUIRED_BUILD_CONFIGS + REQUIRED_UNIT_BUILDS:
        if build_rc.get(cfg, 1) != 0:
            fail("gate1_build_" + cfg)
    if not build_rc:
        fail("gate1_build_matrix_missing")

    # ---------- gate 5: aggregate ----------
    for n in notes:
        print("NWDEC_P3_GATE_NOTE " + n)
    for f in failures:
        print("NWDEC_P3_GATE_FAIL " + f)
    errn = len(failures)
    fail_str = "none" if errn == 0 else ",".join(failures)
    print("NWDEC_P3_GATE FINAL errors=%d failures=%s" % (errn, fail_str))
    return 0 if errn == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
