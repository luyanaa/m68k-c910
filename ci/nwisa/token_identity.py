#!/usr/bin/env python3
"""Pass 3 (P3-E) vendor token-identity checker.

Compares the normalized `verilator -E` token stream of every vendored file
touched by Pass 3 between the pre-Pass-3 frozen tree (default ref:
`1c53293`, tag `pass3-contract-frozen`) and the working tree, under each
legacy (non-NWISA) build configuration from P3-CONTRACT section 10.2.

Methodology (same as Pass 2d precedent):
  * extract baseline text with `git show <ref>:<path>` into a temp dir;
  * preprocess both baseline and working file with `verilator -E` + defines;
  * strip block/line comments and `line directives, then compare the exact
    whitespace-delimited token list.

Emits one frozen evidence line per configuration:
  NWDEC_P3_TOKEN_IDENTITY cfg=<cfg> ok=<0|1>

NWISA configurations are intentionally NOT compared against the baseline (the
NWISA ifdef blocks are additive and expected to differ); NWISA build evidence
is the block audit plus the NWISA compile check.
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
BASE_REF_DEFAULT = "1c53293"  # pass3-contract-frozen (pre-NWISA vendor tree)
VENDOR_ROOT = "C910_RTL_FACTORY/gen_rtl"

# Required legacy configurations (P3-CONTRACT section 10.2 / 11.3).
CFGS = [
    ("none", []),
    ("SHADOW", ["UISA_SHADOW"]),
    ("SHADOW_P2", ["UISA_SHADOW", "UISA_P2"]),
    ("SHADOW_P2_P2B", ["UISA_SHADOW", "UISA_P2", "UISA_P2B"]),
    ("SHADOW_P2_P2B_P2C", ["UISA_SHADOW", "UISA_P2", "UISA_P2B", "UISA_P2C"]),
    # Added when P2D files are touched (P3-CONTRACT section 10.2).
    ("SHADOW_P2_P2B_P2C_P2D",
     ["UISA_SHADOW", "UISA_P2", "UISA_P2B", "UISA_P2C", "UISA_P2D"]),
]
REQUIRED_CFGS = {
    "none", "SHADOW", "SHADOW_P2", "SHADOW_P2_P2B", "SHADOW_P2_P2B_P2C"
}


def git_files(base_ref: str) -> list[str]:
    r = subprocess.run(
        ["git", "diff", "--name-only", base_ref, "--", VENDOR_ROOT],
        cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    files = [f.strip() for f in r.stdout.splitlines() if f.strip()]
    return [f for f in files if (ROOT / f).is_file()]


def norm_tokens(path: Path, defs: list[str]) -> list[str]:
    cmd = ["verilator", "-E"]
    for d in defs:
        cmd.append(f"+define+{d}")
    cmd += [f"+incdir+{ROOT / 'core/generated'}", str(path)]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"verilator -E {path} failed: {r.stderr[:400]}")
    t = r.stdout
    t = re.sub(r"/\*.*?\*/", " ", t, flags=re.S)
    t = re.sub(r"//[^\n]*", "", t)
    t = re.sub(r"^\s*`line[^\n]*$", "", t, flags=re.M)
    return t.split()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-ref", default=BASE_REF_DEFAULT)
    args = ap.parse_args(argv)
    base_ref = args.base_ref

    files = git_files(base_ref)
    if not files:
        print("ERROR: no modified vendor files found", file=sys.stderr)
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="p3e_tok_", dir="/tmp/opencode"))
    try:
        base_paths: dict[str, Path] = {}
        for rel in files:
            txt = subprocess.run(
                ["git", "show", f"{base_ref}:{rel}"],
                cwd=ROOT, capture_output=True, text=True, check=True
            ).stdout
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(txt)
            base_paths[rel] = dst

        all_ok = True
        for cfgn, defs in CFGS:
            ok = True
            for rel in files:
                a = norm_tokens(ROOT / rel, defs)
                b = norm_tokens(base_paths[rel], defs)
                if a != b:
                    ok = False
                    # locate first mismatch for honest diagnostics
                    n = min(len(a), len(b))
                    idx = next((i for i in range(n) if a[i] != b[i]), n)
                    tok_a = a[idx] if idx < len(a) else "<EOF>"
                    tok_b = b[idx] if idx < len(b) else "<EOF>"
                    print(f"TOKEN_DRIFT cfg={cfgn} file={rel} "
                          f"token={idx} base={tok_b!r} work={tok_a!r}")
            print(f"NWDEC_P3_TOKEN_IDENTITY cfg={cfgn} ok={1 if ok else 0}")
            if not ok:
                all_ok = False
        return 0 if all_ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
