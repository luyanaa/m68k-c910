#!/usr/bin/env bash
# Pass 3 P3-E full verification/CI closure runner.
# Collects all evidence into an output directory and invokes p3_gate.py.
#
# Usage:
#   TMPDIR=/home/yanlu/gentmp/tmp ci/nwisa/run_p3_closure.sh [outdir]
# Environment:
#   THREADS (default nproc)
#   REBUILD_SIM=1 force baseline/shadow Verilator simulator rebuilds
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
TMPDIR="${TMPDIR:-/home/yanlu/gentmp/tmp}"
export TMPDIR
OUT="${1:-$TMPDIR/p3e/closure}"
LOGS="$OUT/logs"
P3B="$OUT/p3b"
SMOKE="$OUT/smoke"
mkdir -p "$LOGS" "$P3B" "$SMOKE"
THREADS="${THREADS:-$(nproc)}"
REBUILD_SIM="${REBUILD_SIM:-0}"

run_logged() {
  local name=$1 rcfile=$2; shift 2
  echo "[closure] $name: $*"
  "$@" > "$LOGS/$name.log" 2>&1
  local rc=$?
  echo "$rc" > "$LOGS/$rcfile"
  echo "[closure] $name rc=$rc"
  return 0
}

# ---- gate 1: neutrality / determinism / build matrix ----
bash ci/nwisa/token_identity_nwisa.sh "$LOGS/token_identity.log"
echo "$?" > "$LOGS/token_identity.rc"
python3 ci/nwisa/p3_nwisa_block_audit.py > "$LOGS/block_audit.log" 2>&1
echo "$?" > "$LOGS/block_audit.rc"
python3 ci/nwisa/mutual_exclusion_check.py > "$LOGS/mutex.log" 2>&1
echo "$?" > "$LOGS/mutex.rc"
python3 ci/nwisa/gen_checks.py > "$LOGS/gen_checks.log" 2>&1
echo "$?" > "$LOGS/gen_checks.rc"
TMPDIR="$TMPDIR" bash ci/nwisa/build_matrix_nwisa.sh \
  "$LOGS/build_matrix.log" > /dev/null 2>&1
echo "$?" > "$LOGS/build_matrix.rc"

run_logged baseline_rebuild baseline.rc \
  env THREADS="$THREADS" REBUILD_SIM="$REBUILD_SIM" \
  bash ci/baseline/run_baseline.sh
mv "$LOGS/baseline_rebuild.log" "$LOGS/baseline.stdout.log" 2>/dev/null || true
run_logged floor floor.rc \
  env THREADS="$THREADS" REBUILD_SIM="$REBUILD_SIM" \
  bash ci/floor/run_floor.sh
mv "$LOGS/floor.log" "$LOGS/floor.stdout.log" 2>/dev/null || true
run_logged shadow shadow.rc \
  env THREADS="$THREADS" REBUILD_SIM="$REBUILD_SIM" \
  bash ci/shadow/run_shadow.sh hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER
mv "$LOGS/shadow.log" "$LOGS/shadow.stdout.log" 2>/dev/null || true

# ---- gate 2/4: D1-D4 + lane unit TB regressions ----
run_logged d2_fab d2_fab.rc bash core/tb/run_d2_fab.sh "$OUT/d2"
run_logged d3 d3.rc bash core/tb/run_nwisa_d3.sh
run_logged d4 d4.rc bash core/tb/run_nwisa_d4.sh
run_logged p3b_splice p3b_splice.rc bash core/tb/run_p3b_splice.sh "$P3B"
run_logged p3d p3d.rc bash core/tb/run_nwisa_p3d.sh "$OUT/p3d"
run_logged p3c p3c.rc bash core/tb/run_p3c.sh

# ---- gate 3: real-splice metadata smoke ----
run_logged smoke_run smoke_run.rc \
  bash core/tb/run_p3e_splice_smoke.sh "$SMOKE"

# ---- gate 5: aggregate ----
python3 ci/nwisa/p3_final_adapters.py \
  --evidence-dir "$LOGS" --p3b-dir "$P3B" --smoke-dir "$SMOKE" \
  > "$LOGS/final_adapters.log" 2>&1 || true
python3 ci/nwisa/p3_gate.py \
  --evidence-dir "$LOGS" --p3b-dir "$P3B" --smoke-dir "$SMOKE" \
  | tee "$LOGS/gate.log"
rc=${PIPESTATUS[0]}
echo "[closure] p3_gate exit=$rc"
exit "$rc"
