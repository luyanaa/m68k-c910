#!/usr/bin/env bash
# run_p2map_exhaustive.sh -- U1 exhaustive mapper<->legacy decoder equivalence.
# Generates canonical payloads with the golden model (run_p2map_gen.py) and
# runs tb_p2map_exhaustive.v.  Self-contained; vectors go to /tmp/opencode.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VEC="${P2MAP_VEC:-/tmp/opencode/p2map_vectors.hex}"
VVP="${P2MAP_VVP:-/tmp/opencode/tb_p2map_exhaustive.vvp}"
LOG="${P2MAP_LOG:-/tmp/opencode/tb_p2map_exhaustive.log}"

mkdir -p "$(dirname "$VEC")"

echo "== generating vectors (golden_rv64) =="
python3 "$ROOT/core/tb/run_p2map_gen.py" "$VEC"
N=$(wc -l < "$VEC")
echo "vector lines: $N"

echo "== compiling iverilog =="
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/rtl" \
  -DVEC_N="$N" -DVEC_FILE="\"$VEC\"" \
  -o "$VVP" \
  "$ROOT/core/tb/tb_p2map_exhaustive.v" \
  "$ROOT/core/rtl/ct_idu_uop_p2map.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe2_decd.v"

echo "== simulating =="
vvp "$VVP" | tee "$LOG"

grep -q "P2MAP_EXHAUSTIVE RESULT PASS" "$LOG"
echo "== PASS: U1 exhaustive equivalence green =="
