#!/bin/bash
# Pass 3 P3-E: formalized vendor token identity harness.
# Runs ci/nwisa/token_identity.py over every vendor file touched by Pass 3
# across the required legacy configurations and emits the frozen
# NWDEC_P3_TOKEN_IDENTITY lines.
#
# Usage: ci/nwisa/token_identity_nwisa.sh [logfile]
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
TMPDIR="${TMPDIR:-/home/yanlu/gentmp/tmp}"
mkdir -p "$TMPDIR"
LOG="${1:-}"
if [ -n "$LOG" ]; then
  python3 ci/nwisa/token_identity.py 2>&1 | tee "$LOG"
  rc=${PIPESTATUS[0]}
else
  python3 ci/nwisa/token_identity.py
  rc=$?
fi
echo "[p3e] token_identity_nwisa exit=$rc"
exit $rc
