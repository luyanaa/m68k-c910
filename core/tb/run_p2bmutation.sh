#!/usr/bin/env bash
# run_p2bmutation.sh -- Pass 2b mutation suite: live-bit corruption violates,
# dead-bit corruption does not (INTEGRATION3-CONTRACT.md §4).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="${P2B_TMP:-/tmp/opencode/p2b}"
mkdir -p "$TMP"
VVP="$TMP/tb_p2bmutation.vvp"
LOG="$TMP/mutation.log"

echo "== compiling mutation testbench =="
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$VVP" \
  "$ROOT/core/tb/tb_p2bmutation.v" \
  "$ROOT/core/rtl/ct_idu_uop_rv64.v" \
  "$ROOT/core/rtl/ct_idu_uop_p0map.v" \
  "$ROOT/core/rtl/ct_idu_uop_p1map.v" \
  "$ROOT/core/rtl/ct_idu_uop_p0det.v" \
  "$ROOT/core/rtl/ct_idu_uop_p1det.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe0_decd.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe1_decd.v"

echo "== simulating =="
vvp "$VVP" | tee "$LOG"
grep -q "MUTATION RESULT PASS" "$LOG"
echo "== PASS: Pass 2b mutation suite green =="
