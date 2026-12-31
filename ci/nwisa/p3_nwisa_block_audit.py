#!/usr/bin/env python3
"""Pass 3 (P3-E) NWISA vendor block audit + deterministic surgery check.

Verifies, against the frozen vendor baseline (tag vendor-openc910-baseline):
  1. `vendor_surgery.py --check --queue all` rc=0 and regeneration into a temp
     tree is byte-identical to the working tree;
  2. `nwisa_surgery.py --check` rc=0 and regeneration into a temp tree is
     byte-identical to the working tree;
  3. grep-level audit of the vendored tree: every `NWISA_FRONTEND` token lives
     in a generator-managed file, every `` `ifdef NWISA_FRONTEND `` block is
     bracketed by DO-NOT-EDIT / END-DO-NOT-EDIT markers, and no unmarked
     NWISA ifdef exists anywhere in C910_RTL_FACTORY/gen_rtl.

Emits the frozen evidence line:
  NWDEC_P3_NWISA_SURGERY check=<0|1> audit_errors=<n>
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR_ROOT = ROOT / "C910_RTL_FACTORY/gen_rtl"
IDU_REL = VENDOR_ROOT / "idu/rtl"


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)


def managed_files(tmp_vs: Path, tmp_nw: Path, vs_rc: int, nw_rc: int) -> set[Path]:
    out: set[Path] = set()
    if vs_rc == 0:
        for p in tmp_vs.rglob("*"):
            if p.is_file():
                rel = p.relative_to(tmp_vs)
                # vendor_surgery emits basenames under out_dir
                out.add((IDU_REL / rel).resolve())
    if nw_rc == 0:
        for p in tmp_nw.rglob("*"):
            if p.is_file():
                rel = p.relative_to(tmp_nw)
                out.add((ROOT / rel).resolve())
    return out


def audit_grep(managed: set[Path], emit_diffs: list[str]) -> tuple[int, list[str]]:
    errors: list[str] = []
    for d in emit_diffs:
        errors.append(f"emit_diff:{d}")

    nwisa_tok = re.compile(r"NWISA_FRONTEND")
    ifdef_nw = re.compile(r"^\s*`ifdef\s+NWISA_FRONTEND\b")
    ifndef_nw = re.compile(r"^\s*`ifndef\s+NWISA_FRONTEND\b")
    any_cond = re.compile(r"^\s*`(ifdef|ifndef)\b")
    any_endif = re.compile(r"^\s*`endif\b")

    for p in sorted(VENDOR_ROOT.rglob("*.v")):
        text = p.read_text(errors="replace")
        if not nwisa_tok.search(text):
            continue
        rp = p.resolve()
        if rp not in managed:
            errors.append(f"unmanaged_nwisa_file:{p.relative_to(ROOT)}")
            continue
        lines = text.splitlines()
        stack: list[tuple[str, int]] = []
        for i, line in enumerate(lines):
            if ifdef_nw.match(line):
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                if "DO-NOT-EDIT" not in nxt:
                    errors.append(
                        f"unmarked_ifdef:{p.relative_to(ROOT)}:{i+1}")
                stack.append(("nwisa_ifdef", i))
            elif ifndef_nw.match(line):
                # The generated legacy-wrap `ifndef NWISA_FRONTEND is paired
                # with the generated site (byte-identical regeneration proves
                # it is generator output); still record it on the stack so
                # nesting balance is checked.
                stack.append(("nwisa_ifndef", i))
            elif any_cond.match(line):
                stack.append(("other", i))
            elif any_endif.match(line):
                if not stack:
                    errors.append(
                        f"unbalanced_endif:{p.relative_to(ROOT)}:{i+1}")
                else:
                    kind, start = stack.pop()
                    if kind == "nwisa_ifdef":
                        body = "\n".join(lines[start:i])
                        if "DO-NOT-EDIT" not in body or \
                                "END-DO-NOT-EDIT" not in body:
                            errors.append(
                                f"unmarked_endif:{p.relative_to(ROOT)}:{i+1} "
                                f"(ifdef line {start+1})")
        if stack:
            errors.append(
                f"unclosed_ifdef:{p.relative_to(ROOT)}:{stack[-1][0]}"
                f"@{stack[-1][1]+1}")
    return len(errors), errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    tmp = Path(tempfile.mkdtemp(prefix="p3e_audit_", dir="/tmp/opencode"))
    errors = 0
    try:
        vs_out = tmp / "vs"
        nw_out = tmp / "nw"
        vs_out.mkdir()
        nw_out.mkdir()

        r_chk_vs = run(["python3", "core/generator/vendor_surgery.py",
                        "--check", "--queue", "all"])
        r_chk_nw = run(["python3", "core/generator/nwisa_surgery.py",
                        "--check"])
        r_emit_vs = run(["python3", "core/generator/vendor_surgery.py",
                         "--emit", "--queue", "all", "--out", str(vs_out)])
        r_emit_nw = run(["python3", "core/generator/nwisa_surgery.py",
                         "--emit", "--out", str(nw_out)])

        if args.verbose:
            sys.stderr.write(r_chk_vs.stdout + r_chk_vs.stderr)
            sys.stderr.write(r_chk_nw.stdout + r_chk_nw.stderr)

        check_ok = (r_chk_vs.returncode == 0 and r_chk_nw.returncode == 0
                    and r_emit_vs.returncode == 0 and r_emit_nw.returncode == 0)

        emit_diffs: list[str] = []
        nwisa_gen_ok = (r_emit_vs.returncode == 0 and r_emit_nw.returncode == 0)
        if r_emit_vs.returncode == 0:
            for p in vs_out.rglob("*"):
                if not p.is_file():
                    continue
                rel = p.relative_to(vs_out)
                tree = IDU_REL / rel
                if not tree.is_file() or p.read_bytes() != tree.read_bytes():
                    emit_diffs.append(str(rel))
        if r_emit_nw.returncode == 0:
            for p in nw_out.rglob("*"):
                if not p.is_file():
                    continue
                rel = p.relative_to(nw_out)
                tree = ROOT / rel
                if not tree.is_file() or p.read_bytes() != tree.read_bytes():
                    emit_diffs.append(str(rel))

        managed = managed_files(vs_out, nw_out,
                                r_emit_vs.returncode, r_emit_nw.returncode)
        n_audit, audit_msgs = audit_grep(managed, emit_diffs)
        for m in audit_msgs:
            print(f"NOR_ISA_AUDIT_ERROR {m}")
        errors = n_audit
        check_val = 1 if (check_ok and not emit_diffs) else 0
        print(f"NWDEC_P3_NWISA_SURGERY check={check_val} audit_errors={errors}")
        return 0 if (check_val == 1 and errors == 0) else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
