#!/usr/bin/env bash
# P3-B lane: real-splice directed TB + lint + staging spec check
set -u
OUT=${1:-/tmp/opencode/p3b}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
mkdir -p "$OUT"
export TMPDIR=/home/yanlu/gentmp/tmp
rc_all=0

run() {
  local name=$1; shift
  echo "[P3B] $name: $*"
  "$@" > "$OUT/$name.log" 2>&1
  local rc=$?
  echo "[P3B] $name exit=$rc"
  if [ $rc -ne 0 ]; then rc_all=1; fi
  return $rc
}

run gen python3 core/tb/p3b_splice_gen.py --outdir "$OUT"
run lint_tap verilator --lint-only -Wall --top-module ct_nwisa_ifu_tap core/rtl/ct_nwisa_ifu_tap.v
run lint_redirect verilator --lint-only -Wall --top-module ct_nwisa_redirect_adapter core/rtl/ct_nwisa_redirect_adapter.v
run lint_pred verilator --lint-only -Wall --top-module ct_nwisa_pred_adapter core/rtl/ct_nwisa_pred_adapter.v
run lint_wrap verilator --lint-only -Wall --top-module ct_nwisa_bfi_wrap \
  core/rtl/ct_nwisa_fmt_lut.v core/rtl/ct_nwisa_fab.v \
  core/rtl/ct_nwisa_bundle_framer.v core/rtl/ct_nwisa_bfi_wrap.v
run surgery_check python3 core/tb/p3b_ifu_surgery.py --check
run iverilog iverilog -g2001 -I"$OUT" -Icore/tb -o "$OUT/tb_p3b_splice.vvp" \
  core/rtl/ct_nwisa_ifu_tap.v core/rtl/ct_nwisa_fmt_lut.v \
  core/rtl/ct_nwisa_fab.v core/rtl/ct_nwisa_bundle_framer.v \
  core/rtl/ct_nwisa_bfi_wrap.v core/rtl/ct_nwisa_redirect_adapter.v \
  core/rtl/ct_nwisa_pred_adapter.v core/tb/tb_p3b_splice.v
run sim vvp "$OUT/tb_p3b_splice.vvp" +OBS="$OUT/obs.log" +MEM="$OUT/p3b_splice_mem.hex"
run check python3 core/tb/p3b_splice_check.py --expected "$OUT/p3b_splice_expected.json" \
  --observed "$OUT/obs.log" --sim-log "$OUT/sim.log"

echo "[P3B] overall exit=$rc_all"
exit $rc_all
