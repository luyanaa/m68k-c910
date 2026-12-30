#!/usr/bin/env bash
# run_nwisa_d4.sh -- D4 full gate runner (additive, no frozen-source edits).
#
# Runs generation check, golden selfcheck, verilator zero-warning lint,
# iverilog -g2001 builds, golden map differential (corpus + DLC matrix +
# directed), emitter stress/flush/fetch-exc invariants, D2+D3+D4 chain smoke,
# and the expansion ceiling matrix.  Prints contract 9.6 FINAL lines.
#
# Usage: TMPDIR=/home/yanlu/gentmp/tmp core/tb/run_nwisa_d4.sh
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
export TMPDIR="${TMPDIR:-/tmp/opencode}"
python3 core/tb/nwisa_d4_gate.py
exit $?
