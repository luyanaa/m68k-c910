#!/usr/bin/env python3
"""Pass 3 (P3-E) FINAL evidence-line adapters.

The unit TBs in lanes P3-C/P3-D already print most contract section 11.3
frozen FINAL lines directly.  P3-B's splice TB prints lane-local P3B_* lines
and the D2 TB prints NWDEC_D2_* lines; this adapter derives the missing frozen
`NWDEC_P3_TAP`, `NWDEC_P3_BFI` and `NWDEC_P3_PRED` lines from those observed
logs (no counters are invented: every field maps to an observed counter, with
the mapping documented below), and forwards the P3-E smoke FINAL line.

Mappings:
  TAP  : P3B_SPLICE TB_SUMMARY checks=<n> beats=<n> violations=<n> tap_err=<n>
         -> checks=<n>, beats=<n>, errors=violations+tap_err
  BFI  : NWDEC_D2_BFI FINAL frames=<n> dlc01_halt=<n> fetch_exc=<n>
         protocol_viol=<n> errors=<n>
         -> frames=<n>, exc=fetch_exc, halt=dlc01_halt,
            errors=errors+protocol_viol
  PRED : P3B_PRED FINAL checks=<n> errors=<n> pred_en=<0|1> (verbatim)

Usage:
  python3 ci/nwisa/p3_final_adapters.py --evidence-dir DIR \
      --p3b-dir DIR --smoke-dir DIR
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

FROZEN_RE = re.compile(
    r"^(NWDEC_P3_(?:MMT|PCFIFO|BJU|BIQ|ROBPC|SIDEBAND|TAP|BFI|SPLICE|PRED) "
    r"FINAL .+|NWDEC_P3_D4_META FINAL .+|NWDEC_P3_PCF_ADAPTER FINAL .+|"
    r"NWDEC_P3_FAULT FINAL .+|NWDEC_P3D_BIQCONSUME FINAL .+)$")


def read(path: Path) -> str:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def derive_all(evidence_dir: Path, p3b_dir: Path, smoke_dir: Path):
    """Return (lines, files_seen, missing) where lines is list of FINAL
    lines in deterministic order (frozen contract formats first)."""
    ev = Path(evidence_dir)
    p3c = read(ev / "p3c.log") + "\n" + read(ev / "p3c.stdout.log")
    p3d = read(ev / "p3d.log") + "\n" + read(ev / "p3d.stdout.log")
    d2 = read(ev / "d2_fab.log")
    p3b_sim = read(Path(p3b_dir) / "sim.log")
    smoke_check = read(Path(smoke_dir) / "check.log") + "\n" + \
        read(ev / "smoke_run.log")

    lines: list[str] = []
    missing: list[str] = []
    seen = {"p3c": bool(p3c.strip()), "p3d": bool(p3d.strip()),
            "d2": bool(d2.strip()), "p3b": bool(p3b_sim.strip()),
            "smoke": bool(smoke_check.strip())}

    def add(tag, text):
        m = FROZEN_RE.search(text)
        if m:
            lines.append(m.group(0))
        else:
            missing.append(tag)

    # ---- p3c direct FINAL lines ----
    for tag, pat in (
        ("MMT", r"^NWDEC_P3_MMT FINAL .+$"),
        ("ROBPC", r"^NWDEC_P3_ROBPC FINAL .+$"),
        ("BIQ", r"^NWDEC_P3_BIQ FINAL .+$"),
        ("SIDEBAND", r"^NWDEC_P3_SIDEBAND FINAL .+$"),
        ("D4_META", r"^NWDEC_P3_D4_META FINAL .+$"),
        ("PCF_ADAPTER", r"^NWDEC_P3_PCF_ADAPTER FINAL .+$"),
    ):
        m = re.search(pat, p3c, re.M)
        if m:
            lines.append(m.group(0))
        else:
            missing.append(tag)

    # ---- p3d direct FINAL lines ----
    for tag, pat in (
        ("PCFIFO", r"^NWDEC_P3_PCFIFO FINAL .+$"),
        ("BJU", r"^NWDEC_P3_BJU FINAL .+$"),
        ("FAULT", r"^NWDEC_P3_FAULT FINAL .+$"),
        ("BIQCONSUME", r"^NWDEC_P3D_BIQCONSUME FINAL .+$"),
    ):
        m = re.search(pat, p3d, re.M)
        if m:
            lines.append(m.group(0))
        else:
            missing.append(tag)

    # ---- TAP from P3B splice TB summary ----
    m = re.search(
        r"P3B_SPLICE TB_SUMMARY frames=\d+ beats=(\d+) fetch_stall=\d+ "
        r"bfi_stall=\d+ exc=\d+ dlc01=\d+ misalign=\d+ checks=(\d+) "
        r"violations=(\d+) tap_err=(\d+)", p3b_sim)
    if m:
        beats, checks, viol, taperr = map(int, m.groups())
        lines.append("NWDEC_P3_TAP FINAL checks=%d beats=%d errors=%d"
                     % (checks, beats, viol + taperr))
    else:
        missing.append("TAP")

    # ---- BFI from D2 BFI line ----
    m = re.search(
        r"^NWDEC_D2_BFI FINAL frames=(\d+) dlc01_halt=(\d+) "
        r"fetch_exc=(\d+) protocol_viol=(\d+) errors=(\d+)$", d2, re.M)
    if m:
        frames, dlc_halt, exc, pviol, errors = map(int, m.groups())
        lines.append("NWDEC_P3_BFI FINAL frames=%d exc=%d halt=%d errors=%d"
                     % (frames, exc, dlc_halt, errors + pviol))
    else:
        missing.append("BFI")

    # ---- PRED from P3B pred line ----
    m = re.search(r"^P3B_PRED FINAL checks=(\d+) errors=(\d+) pred_en=(\d+)$",
                  p3b_sim, re.M)
    if m:
        lines.append("NWDEC_P3_PRED FINAL checks=%s errors=%s pred_en=%s"
                     % m.groups())
    else:
        missing.append("PRED")

    # ---- SPLICE from P3-E smoke check ----
    m = re.search(
        r"^NWDEC_P3_SPLICE FINAL frames=\d+ bundles=\d+ uops=\d+ "
        r"meta_matched=\d+ errors=\d+$", smoke_check, re.M)
    if m:
        lines.append(m.group(0))
    else:
        missing.append("SPLICE")

    return lines, seen, missing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--evidence-dir", required=True)
    ap.add_argument("--p3b-dir", required=True)
    ap.add_argument("--smoke-dir", required=True)
    args = ap.parse_args(argv)
    lines, seen, missing = derive_all(Path(args.evidence_dir),
                                      Path(args.p3b_dir),
                                      Path(args.smoke_dir))
    for line in lines:
        print(line)
    for m in missing:
        print("NWDEC_P3_ADAPTER_MISSING " + m)
    for k, v in sorted(seen.items()):
        print("NWDEC_P3_ADAPTER_SOURCE %s present=%d" % (k, 1 if v else 0))
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
