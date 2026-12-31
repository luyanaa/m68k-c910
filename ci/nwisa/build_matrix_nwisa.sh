#!/bin/bash
# Pass 3 P3-E: build-configuration matrix runner wrapper.
# Usage: TMPDIR=/home/yanlu/gentmp/tmp ci/nwisa/build_matrix_nwisa.sh [logfile]
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
TMPDIR="${TMPDIR:-/home/yanlu/gentmp/tmp}"
export TMPDIR
mkdir -p "$TMPDIR"
LOG="${1:-}"
if [ -n "$LOG" ]; then
  python3 ci/nwisa/build_matrix.py 2>&1 | tee "$LOG"
  rc=${PIPESTATUS[0]}
else
  python3 ci/nwisa/build_matrix.py
  rc=$?
fi
echo "[p3e] build_matrix_nwisa exit=$rc"
exit $rc
