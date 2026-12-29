#!/usr/bin/env bash
# run_p2mutation.sh -- S3 unit-level fault injection detector evidence.
# Generates golden-derived baseline + corrupted-payload vectors, compiles
# mapper+detector+legacy decoder, and checks per-injection-point detection.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CASES="${P2MUT_CASES:-/tmp/opencode/tb_p2mutation_cases.vh}"
VVP="${P2MUT_VVP:-/tmp/opencode/tb_p2mutation.vvp}"
LOG="${P2MUT_LOG:-/tmp/opencode/tb_p2mutation.log}"

mkdir -p "$(dirname "$CASES")"

echo "== generating mutation cases (golden_rv64 baselines) =="
python3 "$ROOT/core/tb/run_p2mutation_gen.py" "$CASES"

echo "== compiling iverilog =="
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/rtl" \
  -I "$(dirname "$CASES")" \
  -o "$VVP" \
  "$ROOT/core/tb/tb_p2mutation.v" \
  "$ROOT/core/rtl/ct_idu_uop_p2map.v" \
  "$ROOT/core/rtl/ct_idu_uop_p2det.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe2_decd.v"

echo "== simulating =="
vvp "$VVP" | tee "$LOG"

grep -q "MUTATION RESULT PASS" "$LOG"
grep -q "MUTATION FORM_COV PASS" "$LOG"
echo "== PASS: S3 unit mutation suite green =="
