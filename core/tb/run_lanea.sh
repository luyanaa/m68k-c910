#!/bin/bash
# One-command Lane A three-way differential harness driver.
# Usage: core/tb/run_lanea.sh [--full]
#   default (quick): L1 directed + L2 bit-scramble + 20k random
#   --full         : L1 + L2 + 100k rnd32 + 50k rnd16 + 10k AMO + 20k cskyee=0
# Idempotent; writes generated files under core/tb/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TB_DIR="$ROOT/core/tb"
FULL_ARG=""
if [ "${1:-}" = "--full" ]; then
  FULL_ARG="--full"
elif [ -n "${1:-}" ]; then
  echo "usage: $0 [--full]" >&2
  exit 2
fi

cd "$ROOT"

echo "[1/5] stimulus_gen ($([ -n "$FULL_ARG" ] && echo full || echo quick))"
python3 core/tb/stimulus_gen.py $FULL_ARG --out core/tb/vectors.hex

echo "[2/5] iverilog compile (adapter + legacy pipe0..4 + tb_lanea)"
iverilog -g2001 -I core/generated \
  -o core/tb/tb_lanea.vvp \
  core/tb/tb_lanea.v \
  core/rtl/ct_idu_uop_rv64.v \
  C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe0_decd.v \
  C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe1_decd.v \
  C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe2_decd.v \
  C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe3_decd.v \
  C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe4_decd.v

echo "[3/5] vvp simulation -> rtl_out.jsonl"
(cd "$TB_DIR" && vvp tb_lanea.vvp)

echo "[4/5] golden_run -> golden_out.jsonl"
python3 core/tb/golden_run.py core/tb/vectors.hex core/tb/golden_out.jsonl

echo "[5/5] compare -> LANEA-REPORT.md"
python3 core/tb/compare_lanea.py core/tb/vectors.hex core/tb/rtl_out.jsonl \
  core/tb/golden_out.jsonl core/tb/LANEA-REPORT.md

echo "run_lanea: done"
