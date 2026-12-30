#!/usr/bin/env python3
"""D4 full gate orchestrator: builds, lint, map diff, emitter, chain, worst
matrix, and prints the contract section 9.6 FINAL lines.

Exact commands are recorded in the per-step log files under
$TMPDIR/nwisa_d4_gate/ and echoed in brief.  Exit 0 iff every gate passes.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "..", ".."))
WORK_BASE = os.environ.get("TMPDIR") or "/tmp/opencode"
WORK = os.path.join(WORK_BASE, "nwisa_d4_gate")


def run(cmd, name):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    log_path = os.path.join(WORK, name + ".log")
    with open(log_path, "w") as f:
        f.write("$ " + " ".join(cmd) + "\n")
        f.write(p.stdout)
        if p.stderr:
            f.write("\n[stderr]\n" + p.stderr)
    return p.returncode, p.stdout, p.stderr, log_path


def main():
    os.makedirs(WORK, exist_ok=True)
    errors = 0
    failures = []
    logs = {}

    def check_step(cmd, name, ok_fn=None):
        nonlocal errors
        rc, out, err, log = run(cmd, name)
        logs[name] = (rc, out, err, log)
        ok = (rc == 0)
        if ok_fn is not None:
            ok = ok and ok_fn(out, err)
        print("[d4] %-22s rc=%d log=%s" % (name, rc, log))
        if not ok:
            errors += 1
            failures.append(name)
        return out, err

    # 1. generation / golden selfcheck / directed vectors determinism
    check_step(["python3", "core/generator/nwisa_uop_map.py", "--check"],
               "gen_map_desc")
    check_step(["python3", "core/tb/nwisa_uop_map_golden.py", "--selfcheck"],
               "golden_selfcheck")
    check_step(["python3", "core/tb/nwisa_gen_d4_directed.py", "--check"],
               "directed_check")

    # 2. Verilator lint zero warnings
    def clean_lint(out, err):
        txt = out + err
        return ("%Warning" not in txt) and ("%Error" not in txt)

    check_step(["verilator", "--lint-only", "-Wall", "-Wno-DECLFILENAME",
                "-Wno-MULTITOP", "-Icore/generated",
                "--top-module", "ct_nwisa_uop_map",
                "core/rtl/ct_nwisa_uop_map.v"], "lint_map", clean_lint)
    check_step(["verilator", "--lint-only", "-Wall", "-Wno-DECLFILENAME",
                "-Wno-MULTITOP", "-Icore/generated",
                "--top-module", "ct_nwisa_uop_emit",
                "core/rtl/ct_nwisa_uop_emit.v", "core/rtl/ct_nwisa_uop_map.v"],
               "lint_emit", clean_lint)

    # 3. iverilog -g2001 builds
    map_vvp = os.path.join(WORK, "map_tb.vvp")
    emit_vvp = os.path.join(WORK, "emit_tb.vvp")
    chain_vvp = os.path.join(WORK, "chain_tb.vvp")
    check_step(["iverilog", "-g2001", "-Icore/generated", "-o", map_vvp,
                "core/rtl/ct_nwisa_decode_core.v",
                "core/rtl/ct_nwisa_uop_map.v",
                "core/tb/tb_nwisa_uop_map.v"], "build_map")
    check_step(["iverilog", "-g2001", "-Icore/generated", "-o", emit_vvp,
                "core/rtl/ct_nwisa_decode_core.v",
                "core/rtl/ct_nwisa_uop_map.v",
                "core/rtl/ct_nwisa_uop_emit.v",
                "core/tb/tb_nwisa_d4_emit.v"], "build_emit")
    check_step(["iverilog", "-g2001", "-Icore/generated", "-o", chain_vvp,
                "core/rtl/ct_nwisa_fab.v",
                "core/rtl/ct_nwisa_fmt_lut.v",
                "core/rtl/ct_nwisa_bundle_framer.v",
                "core/rtl/ct_nwisa_bfi_wrap.v",
                "core/rtl/ct_nwisa_decode_core.v",
                "core/rtl/ct_nwisa_uop_map.v",
                "core/rtl/ct_nwisa_uop_emit.v",
                "core/tb/tb_nwisa_chain_smoke.v"], "build_chain")

    # 4. golden map differential (corpus + DLC matrix + directed)
    map_sets = [
        ("corpus", "core/tb/nwisa_corpus.jsonl"),
        ("matrix", "core/tb/nwisa_dlc_matrix.jsonl"),
        ("directed", "core/tb/nwisa_d4_directed.jsonl"),
    ]
    total_bundles = 0
    total_ops = 0
    total_pieces = 0
    total_mismatches = 0
    total_map_errors = 0
    map_checks = 0
    for tag, inp in map_sets:
        gold = os.path.join(WORK, "%s_golden.jsonl" % tag)
        rtl = os.path.join(WORK, "%s_rtl.jsonl" % tag)
        mism = os.path.join(WORK, "%s_mism.jsonl" % tag)
        rep = os.path.join(WORK, "%s_compare.md" % tag)
        check_step(["python3", "core/tb/nwisa_golden_emit.py",
                    "--input", inp, "--output", gold, "--stage", "map"],
                   "%s_golden" % tag)
        out_rtl, _ = check_step(
            ["python3", "core/tb/nwisa_d4_rtl_emit.py",
             "--input", inp, "--output", rtl, "--vvp", map_vvp,
             "--tmp-dir", WORK], "%s_rtl" % tag)
        out_cmp, _ = check_step(
            ["python3", "core/tb/nwisa_compare.py",
             "--golden", gold, "--rtl", rtl, "--stage", "map",
             "--mismatch-out", mism, "--report", rep], "%s_compare" % tag)
        # parse compare/rtl summaries
        cm = re.search(r"compare stage=map cases=(\d+) fields=(\d+) "
                       r"mismatches=(\d+) schema_errors=(\d+)", out_cmp)
        rm = re.search(r"nwisa_d4_map_rtl_emit OK cases=(\d+) "
                       r"rtl_cases=(\d+) invariant_errors=(\d+)"
                       r"(?: invariant_checks=(\d+))?", out_rtl)
        if not cm or not rm:
            errors += 1
            failures.append("%s_parse" % tag)
            continue
        mism_n = int(cm.group(3))
        schema_n = int(cm.group(4))
        inv_err = int(rm.group(3))
        inv_chk = int(rm.group(4)) if rm.group(4) else 0
        map_checks += inv_chk
        total_mismatches += mism_n
        total_map_errors += schema_n + inv_err
        # golden JSONL counts
        for line in open(gold):
            row = json.loads(line)
            mp = row.get("map")
            if mp is None:
                continue
            total_bundles += 1
            uops = mp["uops"]
            total_pieces += len(uops)
            if row.get("expect") == "accept":
                maxfs = max(u["fault_slot"] for u in uops)
                total_ops += maxfs + 1
            # expect reject -> placeholder: 0 canonical ops
        print("[d4] map %-8s cases=%s fields=%s mismatches=%d schema=%d "
              "inv_checks=%d" % (tag, cm.group(1), cm.group(2), mism_n,
                                 schema_n, inv_chk))

    # 5. emitter stress / flush / fetch-exc
    out_emit, _ = check_step(
        ["python3", "core/tb/nwisa_d4_emit_run.py", "--vvp", emit_vvp,
         "--tmp-dir", WORK], "emit_run")
    em = re.search(r"NWDEC_D4_EMIT FINAL packets=(\d+) straddles=(\d+) "
                   r"emitted_uops=(\d+) errors=(\d+) violations=(\d+)",
                   out_emit)
    emi = re.search(r"NWDEC_D4_EMIT_INV checks=(\d+) violations=(\d+)",
                    out_emit)
    if not em or not emi:
        errors += 1
        failures.append("emit_parse")
        em = None
        emi = None
    emit_checks = int(emi.group(1)) if emi else 0

    # 6. end-to-end chain smoke (D2 framer + D3 decode + D4 emit)
    out_chain, _ = check_step(
        ["python3", "core/tb/nwisa_d4_chain_run.py", "--vvp", chain_vvp,
         "--tmp-dir", WORK], "chain_run")
    ch = re.search(r"NWDEC_D4_CHAIN_FINAL bundles=(\d+) packets=(\d+) "
                   r"uops=(\d+) straddles=(\d+) errors=(\d+)", out_chain)
    chi = re.search(r"NWDEC_D4_CHAIN_INV checks=(\d+) violations=(\d+)",
                    out_chain)
    if not ch or not chi:
        errors += 1
        failures.append("chain_parse")
        ch = None
        chi = None
    chain_checks = int(chi.group(1)) if chi else 0

    # 7. worst-case expansion matrix
    out_mat, _ = check_step(["python3", "core/tb/nwisa_d4_matrix.py"],
                            "worst_matrix")
    wm = re.search(r"NWDEC_D4_WORST FINAL max_pieces_per_op=(\d+) "
                   r"max_bundle_pieces=(\d+) ceiling_ok=(\d+)", out_mat)
    if not wm or wm.group(3) != "1":
        errors += 1
        failures.append("worst_parse")
        wm = None

    # ---- aggregated FINAL lines (contract 9.6) ----
    print("NWDEC_D4_MAP FINAL bundles=%d ops=%d pieces=%d mismatches=%d "
          "errors=%d" % (total_bundles, total_ops, total_pieces,
                         total_mismatches, total_map_errors))
    if em:
        print("NWDEC_D4_EMIT FINAL packets=%s straddles=%s emitted_uops=%s "
              "errors=%s violations=%s"
              % (em.group(1), em.group(2), em.group(3), em.group(4),
                 em.group(5)))
    else:
        print("NWDEC_D4_EMIT FINAL packets=0 straddles=0 emitted_uops=0 "
              "errors=999 violations=999")
    inv_viol = total_map_errors
    if em:
        inv_viol += int(em.group(4)) + int(em.group(5))
    if ch:
        inv_viol += int(ch.group(5))
    print("NWDEC_D4_INV FINAL checks=%d violations=%d"
          % (map_checks + emit_checks + chain_checks, inv_viol))
    if wm:
        print("NWDEC_D4_WORST FINAL max_pieces_per_op=%s "
              "max_bundle_pieces=%s ceiling_ok=%s"
              % (wm.group(1), wm.group(2), wm.group(3)))
    else:
        print("NWDEC_D4_WORST FINAL max_pieces_per_op=0 "
              "max_bundle_pieces=0 ceiling_ok=0")
    print("NWDEC_D4_GATE FINAL errors=%d failures=%s"
          % (errors, ",".join(failures) if failures else "none"))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
