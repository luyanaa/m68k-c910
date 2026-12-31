#!/usr/bin/env bash
# run_p3c.sh -- P3-C unit verification runner (MMT / ROB PC / BIQ / sideband /
# D4 meta tap + deterministic generator checks + D3/D4 frozen regression rerun).
#
# Usage: TMPDIR=/home/yanlu/gentmp/tmp core/tb/run_p3c.sh
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
export TMPDIR="${TMPDIR:-/home/yanlu/gentmp/tmp}"
mkdir -p "$TMPDIR"

rc_all=0
run() {
  echo "[p3c] $*"
  "$@"
  rc=$?
  echo "[p3c] rc=$rc"
  if [ "$rc" -ne 0 ]; then rc_all=1; fi
}

# deterministic generators (byte-identical regeneration)
run python3 core/generator/vendor_surgery.py --check --queue all
run python3 core/generator/nwisa_surgery.py --check
run python3 core/generator/nwisa_uop_map.py --check
run python3 core/tb/nwisa_uop_map_golden.py --selfcheck

# verilator zero-warning lint on new P3-C modules
for m in ct_nwisa_mmt ct_nwisa_biq_view ct_nwisa_rob_meta ct_nwisa_rob_pc; do
  f="core/rtl/${m}.v"
  echo "[p3c] lint $m"
  verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP \
    -Icore/generated --top-module "$m" "$f"
  rc=$?
  echo "[p3c] lint rc=$rc"
  if [ "$rc" -ne 0 ]; then rc_all=1; fi
done
echo "[p3c] lint ct_nwisa_sb_assemble"
verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP \
  -Icore/generated --top-module ct_nwisa_sb_assemble \
  core/rtl/ct_nwisa_sideband.v
rc=$?
echo "[p3c] lint rc=$rc"
if [ "$rc" -ne 0 ]; then rc_all=1; fi
echo "[p3c] lint ct_nwisa_pcf_create_adapter"
verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP \
  -Icore/generated --top-module ct_nwisa_pcf_create_adapter \
  core/rtl/ct_nwisa_pcf_create_adapter.v
rc=$?
echo "[p3c] lint rc=$rc"
if [ "$rc" -ne 0 ]; then rc_all=1; fi

# unit / golden tests
run python3 core/tb/p3c_mmt_test.py
run python3 core/tb/p3c_robpc_test.py
run python3 core/tb/p3c_biq_sb_test.py
run python3 core/tb/p3c_d4_meta_test.py
run python3 core/tb/p3c_pcf_adapter_test.py

# frozen D3/D4 regression rerun (additive D4 tap only)
run bash core/tb/run_nwisa_d3.sh
run bash core/tb/run_nwisa_d4.sh

echo "[p3c] ALL rc=$rc_all"
exit "$rc_all"
