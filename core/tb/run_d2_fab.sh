#!/usr/bin/env bash
# D2 lane validation driver: table sync check + golden/stimulus generation +
# Verilator lint (zero-warning) + iverilog simulation + golden comparison.
# Usage: core/tb/run_d2_fab.sh [workdir]
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="${1:-/tmp/opencode/d2}"
TMPDIR="${TMPDIR:-/home/yanlu/gentmp/tmp}"
mkdir -p "$WORK" "$TMPDIR"
cd "$ROOT"

rc_total=0
echo "[D2] workdir=$WORK"

echo "[D2] 1) destination format LUT --check (golden JSON -> RTL)"
python3 core/tb/d2_gen_fmt_lut.py --check
rc=$?
echo "[D2] gen_fmt_lut_check exit=$rc"
[ $rc -ne 0 ] && rc_total=1

echo "[D2] 2) golden + stimulus generation"
python3 core/tb/d2_fab_gen.py --outdir "$WORK" | tee "$WORK/gen.log"
rc=${PIPESTATUS[0]}
echo "[D2] gen exit=$rc"
[ $rc -ne 0 ] && rc_total=1

echo "[D2] 3) verilator lint -Wall (RTL modules: zero warning)"
verilator --lint-only -Wall --top-module ct_nwisa_bfi_wrap \
  core/rtl/ct_nwisa_fmt_lut.v \
  core/rtl/ct_nwisa_fab.v \
  core/rtl/ct_nwisa_bundle_framer.v \
  core/rtl/ct_nwisa_bfi_wrap.v > "$WORK/lint_wrap.log" 2>&1
rc_wrap=$?
verilator --lint-only -Wall --top-module ct_nwisa_ifu_tap \
  core/rtl/ct_nwisa_ifu_tap.v > "$WORK/lint_tap.log" 2>&1
rc_tap=$?
echo "[D2] lint wrap exit=$rc_wrap tap exit=$rc_tap"
cat "$WORK/lint_wrap.log" "$WORK/lint_tap.log"
if [ $rc_wrap -ne 0 ] || [ $rc_tap -ne 0 ]; then rc_total=1; fi

echo "[D2] 4) iverilog compile + simulate"
iverilog -g2001 -I"$WORK" -Icore/tb -o "$WORK/tb_d2_fab.vvp" \
  core/rtl/ct_nwisa_fmt_lut.v \
  core/rtl/ct_nwisa_fab.v \
  core/rtl/ct_nwisa_bundle_framer.v \
  core/rtl/ct_nwisa_ifu_tap.v \
  core/rtl/ct_nwisa_bfi_wrap.v \
  core/tb/tb_d2_fab.v > "$WORK/iverilog.log" 2>&1
rc=$?
echo "[D2] iverilog compile exit=$rc"
cat "$WORK/iverilog.log"
if [ $rc -eq 0 ]; then
  vvp "$WORK/tb_d2_fab.vvp" +OBS="$WORK/obs.log" > "$WORK/sim.log" 2>&1
  rc=$?
  echo "[D2] vvp exit=$rc"
  cat "$WORK/sim.log"
  if [ $rc -ne 0 ]; then rc_total=1; fi
else
  rc_total=1
fi

echo "[D2] 5) golden comparison"
if [ $rc_total -eq 0 ]; then
  python3 core/tb/d2_fab_check.py \
    --expected "$WORK/d2_fab_expected.json" \
    --observed "$WORK/obs.log" \
    --tb-log "$WORK/sim.log" | tee "$WORK/check.log"
  rc=${PIPESTATUS[0]}
  echo "[D2] check exit=$rc"
  [ $rc -ne 0 ] && rc_total=1
else
  echo "[D2] check skipped (earlier stage failed)"
  rc_total=1
fi

echo "[D2] run_d2_fab overall exit=$rc_total"
exit $rc_total
