#!/usr/bin/env bash
# run_p2c_mutation.sh -- Pass 2c mutation matrix (INTEGRATION4 §4-3).
# Runs the direct detector-bus mutation testbench and the coupled
# adapter->mapper->legacy->detector payload/cp0 mutation testbench.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="${P2C_TMP:-/tmp/opencode/p2c}"
mkdir -p "$TMP"

echo "== compile detector mutation testbench =="
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2c_det_mutation.vvp" \
  "$ROOT/core/tb/tb_p2c_det_mutation.v" \
  "$ROOT/core/rtl/ct_idu_uop_p3det.v" \
  "$ROOT/core/rtl/ct_idu_uop_p4det.v"

echo "== compile payload/cp0 mutation testbench =="
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2c_payload_mutation.vvp" \
  "$ROOT/core/tb/tb_p2c_payload_mutation.v" \
  "$ROOT/core/rtl/ct_idu_uop_rv64.v" \
  "$ROOT/core/rtl/ct_idu_uop_p3map.v" \
  "$ROOT/core/rtl/ct_idu_uop_p4map.v" \
  "$ROOT/core/rtl/ct_idu_uop_p3det.v" \
  "$ROOT/core/rtl/ct_idu_uop_p4det.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe3_decd.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe4_decd.v"

echo "== simulate detector mutation =="
vvp "$TMP/tb_p2c_det_mutation.vvp" > "$TMP/mutation_det.log" 2>&1
grep -E "MUTATION SUMMARY|MUTATION RESULT" "$TMP/mutation_det.log"
grep -q "MUTATION RESULT PASS" "$TMP/mutation_det.log"

echo "== simulate payload/cp0 mutation =="
vvp "$TMP/tb_p2c_payload_mutation.vvp" > "$TMP/mutation_payload.log" 2>&1
grep -E "MUTATION SUMMARY|MUTATION RESULT" "$TMP/mutation_payload.log"
grep -q "MUTATION RESULT PASS" "$TMP/mutation_payload.log"

echo "== PASS: Pass 2c mutation matrix green =="
