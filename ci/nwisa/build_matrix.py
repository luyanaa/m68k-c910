#!/usr/bin/env python3
"""Pass 3 (P3-E) build-configuration matrix.

Executes Verilator `--lint-only` elaboration of the full C910 top for:
  * default (no defines)
  * legacy RV64 stack: SHADOW, SHADOW_P2, SHADOW_P2_P2B,
    SHADOW_P2_P2B_P2C, SHADOW_P2_P2B_P2C_P2D and the *_SWITCH variant;
  * NWISA C910 integration: {NWISA_FRONTEND, UISA_NWISA_PROFILE};
plus NWISA standalone module elaboration (UISA_NWISA_PROFILE only) for every
new Pass 3 RTL module.  Defines exactly match P3-CONTRACT section 10.1 and the
existing ci/p2a build conventions (core/rtl overlay files).

Emits per-check lines:
  NWDEC_P3_BUILD config=<name> kind=<chip|unit> rc=<0|1>
and final:
  NWDEC_P3_BUILD_MATRIX FINAL checks=<n> passed=<n> failed=<n>
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "smart_run/work"
CORE_RTL = ROOT / "core/rtl"
GEN_INC = ROOT / "core/generated"

# chip configs: (name, defines, overlay_mode)
CHIP_CONFIGS = [
    ("default", []),
    ("SHADOW", ["UISA_SHADOW"]),
    ("SHADOW_P2", ["UISA_SHADOW", "UISA_P2"]),
    ("SHADOW_P2_P2B", ["UISA_SHADOW", "UISA_P2", "UISA_P2B"]),
    ("SHADOW_P2_P2B_P2C", ["UISA_SHADOW", "UISA_P2", "UISA_P2B", "UISA_P2C"]),
    ("SHADOW_P2_P2B_P2C_P2D",
     ["UISA_SHADOW", "UISA_P2", "UISA_P2B", "UISA_P2C", "UISA_P2D"]),
    ("SHADOW_P2_P2B_P2C_P2D_SWITCH",
     ["UISA_SHADOW", "UISA_P2", "UISA_P2_SWITCH", "UISA_P2B",
      "UISA_P2B_SWITCH", "UISA_P2C", "UISA_P2C_SWITCH", "UISA_P2D",
      "UISA_P2D_SWITCH"]),
    ("NWISA_C910", ["NWISA_FRONTEND", "UISA_NWISA_PROFILE"]),
]

UNIT_TOPS = [
    ("ct_nwisa_mmt", ["ct_nwisa_mmt.v"]),
    ("ct_nwisa_biq_view", ["ct_nwisa_biq_view.v"]),
    ("ct_nwisa_rob_meta", ["ct_nwisa_rob_meta.v"]),
    ("ct_nwisa_rob_pc", ["ct_nwisa_rob_pc.v"]),
    ("ct_nwisa_sb_assemble", ["ct_nwisa_sideband.v"]),
    ("ct_nwisa_pcf_create_adapter", ["ct_nwisa_pcf_create_adapter.v"]),
    ("ct_nwisa_bfi_wrap", ["ct_nwisa_fmt_lut.v", "ct_nwisa_fab.v",
                           "ct_nwisa_bundle_framer.v", "ct_nwisa_bfi_wrap.v"]),
    ("ct_nwisa_ifu_tap", ["ct_nwisa_ifu_tap.v"]),
    ("ct_nwisa_redirect_adapter", ["ct_nwisa_redirect_adapter.v"]),
    ("ct_nwisa_pred_adapter", ["ct_nwisa_pred_adapter.v"]),
    ("ct_nwisa_bju_pcfifo", ["ct_nwisa_bju_pcfifo.v"]),
    ("ct_nwisa_bju_arm", ["ct_nwisa_bju_tgt_pred.v",
                          "ct_nwisa_bju_arm.v"]),
    ("ct_nwisa_decode_core", ["ct_nwisa_decode_core.v"]),
    ("ct_nwisa_uop_emit", ["ct_nwisa_uop_map.v", "ct_nwisa_uop_emit.v"]),
]


def p2_overlay_files() -> list[str]:
    files = []
    for p in sorted(CORE_RTL.glob("ct_idu_uop_p[0-7]*.v")):
        files.append(str(p))
    for n in ["ct_idu_uop_rv64.v", "ct_idu_uop_pack.v",
              "ct_idu_uop_mon.v"]:
        files.append(str(CORE_RTL / n))
    return files


def sh_overlay_files() -> list[str]:
    return [str(CORE_RTL / n)
            for n in ["ct_idu_uop_rv64.v", "ct_idu_uop_pack.v",
                      "ct_idu_uop_mon.v"]]


def run_lint(name: str, kind: str, defs: list[str], files: list[str],
             incdirs: list[str], top: str) -> int:
    cmd = ["verilator", "--lint-only", "-Wno-fatal", "-Wno-NULLPORT",
           "--top-module", top]
    if kind == "chip":
        cmd.append("--no-timing")
    cmd += [f"+define+NO_DUMP"] + [f"+define+{d}" for d in defs]
    for inc in incdirs:
        cmd.append(f"+incdir+{inc}")
    if kind == "chip":
        cmd += ["-f", "../logical/filelists/sim_verilator.fl"]
    cmd += files
    env = dict(os.environ)
    env["CODE_BASE_PATH"] = str(ROOT / "C910_RTL_FACTORY")
    env["TMPDIR"] = os.environ.get("TMPDIR", "/home/yanlu/gentmp/tmp")
    r = subprocess.run(cmd, cwd=WORK, capture_output=True, text=True, env=env)
    logdir = Path(env["TMPDIR"]) / "p3e/logs"
    logdir.mkdir(parents=True, exist_ok=True)
    (logdir / f"build_{name}.log").write_text(r.stdout + r.stderr)
    print(f"NWDEC_P3_BUILD config={name} kind={kind} "
          f"rc={0 if r.returncode == 0 else 1}")
    if r.returncode != 0:
        errs = [l for l in (r.stdout + r.stderr).splitlines()
                if l.startswith("%Error")]
        print(f"[p3e] {name} lint errors={len(errs)} "
              f"(first: {errs[0][:160] if errs else 'see log'})")
    sys.stdout.flush()
    return r.returncode


def main(argv=None) -> int:
    checks = 0
    passed = 0
    failed = 0
    inc = [str(GEN_INC)]

    for name, defs in CHIP_CONFIGS:
        checks += 1
        if name == "default":
            files: list[str] = []
        elif name == "NWISA_C910":
            files = [str(p) for p in sorted(CORE_RTL.glob("ct_nwisa_*.v"))]
        elif name == "SHADOW":
            files = sh_overlay_files()
        else:
            files = p2_overlay_files()
        rc = run_lint(name, "chip", defs, files, inc, "top")
        if rc == 0:
            passed += 1
        else:
            failed += 1

    for top, rels in UNIT_TOPS:
        name = "unit_" + top
        checks += 1
        files = [str(CORE_RTL / r) for r in rels]
        rc = run_lint(name, "unit", ["UISA_NWISA_PROFILE"], files, inc, top)
        if rc == 0:
            passed += 1
        else:
            failed += 1

    print(f"NWDEC_P3_BUILD_MATRIX FINAL checks={checks} "
          f"passed={passed} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
