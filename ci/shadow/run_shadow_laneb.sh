#!/bin/bash
# Shadow (UISA_SHADOW) simulation driver for Pass 1 Lane B.
# Builds a separate Verilator model (obj_dir_shadow_laneb) using the unchanged
# vendored filelist plus +define+UISA_SHADOW and the core/rtl shadow files.
# Usage: ci/shadow/run_shadow.sh [hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER ...]
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SMART="$ROOT/smart_run"
WORK="$SMART/work"
RUNROOT="$WORK/shadow_runs_laneb"
LOGDIR="$ROOT/ci/shadow/logs_laneb"
TOOL_EXTENSION="$ROOT/ci/toolchain"
CODE_BASE_PATH="$ROOT/C910_RTL_FACTORY"
THREADS="${THREADS:-$(nproc)}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
REBUILD_SIM="${REBUILD_SIM:-0}"
export TOOL_EXTENSION CODE_BASE_PATH

mkdir -p "$WORK" "$RUNROOT" "$LOGDIR"

case_info() {
  case "$1" in
    hello_world) echo "$SMART/tests/cases/hello_world|hello_world|hw" ;;
    ISA_IMAC)    echo "$SMART/tests/cases/ISA/ISA_IMAC|ct_imac_smoke|plain" ;;
    csr)         echo "$SMART/tests/cases/csr|ct_csr_operate|plain" ;;
    ISA_AMO)     echo "$SMART/tests/cases/ISA/ISA_AMO|ct_lsu_amo_basic_smart|plain" ;;
    ISA_BARRIER) echo "$SMART/tests/cases/ISA/ISA_BARRIER|ct_lsu_barrier_smart|plain" ;;
    *) return 1 ;;
  esac
}

build_sim() {
  local simlog="$LOGDIR/sim_build_shadow.log"
  echo "[shadow] building simulator, log: $simlog"
  cd "$WORK"
  if [ -x "$WORK/obj_dir_shadow_laneb/Vtop" ] && [ "$REBUILD_SIM" != 1 ]; then
    echo "[shadow] reusing $WORK/obj_dir_shadow_laneb/Vtop"
    return 0
  fi
  rm -rf obj_dir_shadow_laneb
  verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal \
    --no-timing --output-split 10000 +define+NO_DUMP +define+UISA_SHADOW \
    +incdir+"$ROOT/core/generated" \
    -f ../logical/filelists/sim_verilator.fl \
    "$ROOT/core/rtl/ct_idu_uop_rv64.v" \
    "$ROOT/core/rtl/ct_idu_uop_pack.v" \
    "$ROOT/core/rtl/ct_idu_uop_mon.v" \
    --Mdir obj_dir_shadow_laneb > "$simlog" 2>&1 || { echo "[shadow] verilator failed, see $simlog" >&2; return 1; }
  cp ../logical/tb/Makefile_obj ./Makefile_obj
  make -j"$THREADS" -C obj_dir_shadow_laneb -f ../Makefile_obj >> "$simlog" 2>&1 || { echo "[shadow] make failed, see $simlog" >&2; return 1; }
  test -x obj_dir_shadow_laneb/Vtop
}

run_case() {
  local case="$1"
  local info casedir file kind dir buildlog simlog resultf rc report
  info="$(case_info "$case")" || { echo "Unsupported case $case" >&2; return 2; }
  casedir="${info%%|*}"; local rest="${info#*|}"; file="${rest%%|*}"; kind="${rest##*|}"
  dir="$RUNROOT/$case"
  buildlog="$LOGDIR/case_build_${case}.log"
  simlog="$LOGDIR/${case}.sim.log"
  resultf="$LOGDIR/${case}.result"
  rm -rf "$dir"; mkdir -p "$dir"
  cp "$casedir"/* "$dir"/
  cp "$SMART/tests/lib/Makefile" "$SMART/tests/lib/crt0.s" \
     "$SMART/tests/lib/core_init.h" "$SMART/tests/lib/core_lsu.s" \
     "$SMART/tests/lib/linker.lcf" "$dir"/
  if [ "$kind" = hw ]; then
    cp "$SMART/tests/lib/clib/fputc.c" "$SMART/tests/lib/newlib_wrap/printf.c" "$dir"/
  fi
  local files=()
  shopt -s nullglob
  files=("$dir"/*.s "$dir"/*.S)
  shopt -u nullglob
  if [ "${#files[@]}" -gt 0 ]; then
    python3 "$ROOT/ci/floor/preprocess_asm.py" "${files[@]}" > "$buildlog" 2>&1
  fi
  if ! ( cd "$dir" && make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian \
            CASENAME="$case" FILE="$file" ) >> "$buildlog" 2>&1 \
     || [ ! -f "$dir/${file}.elf" ] || [ ! -f "$dir/inst.pat" ] || [ ! -f "$dir/data.pat" ]; then
    printf '%s FAIL build (see %s)\n' "$case" "$buildlog" > "$resultf"
    return 1
  fi
  ( cd "$dir" && timeout "$SIM_TIMEOUT" "$WORK/obj_dir_shadow_laneb/Vtop" "${UISA_SIM_ARGS:-+verilator+seed+12345}" ) > "$simlog" 2>&1 || rc=$?
  rc=${rc:-0}
  report="$(cat "$dir/run_case.report" 2>/dev/null || echo MISSING)"
  local monerr montot
  montot="$(grep -m1 'UISA_MON FINAL total_valid=' "$simlog" | sed -n 's/.*total_valid=\([0-9]*\).*/\1/p')"
  monerr="$(grep -m1 'UISA_MON FINAL total_valid=' "$simlog" | sed -n 's/.*error_count=\([0-9]*\).*/\1/p')"
  local viol
  viol="$(grep -c 'UISA_MON VIOLATION' "$simlog" || true)"
  if [ "$rc" -eq 0 ] && [ "$report" = "TEST PASS" ] && grep -q "simulation finished successfully" "$simlog" \
     && [ -n "$montot" ] && [ "$montot" -gt 0 ] && [ "$monerr" = "0" ] && [ "$viol" -eq 0 ]; then
    printf '%s PASS total_valid=%s error_count=%s violations=%s (%s)\n' "$case" "$montot" "$monerr" "$viol" "$simlog" > "$resultf"
    return 0
  else
    printf '%s FAIL rc=%s report=%s total_valid=%s error_count=%s violations=%s (build=%s sim=%s)\n' \
      "$case" "${rc:-0}" "$report" "${montot:-?}" "${monerr:-?}" "$viol" "$buildlog" "$simlog" > "$resultf"
    return 1
  fi
}

if [ "$#" -eq 0 ]; then cases=(hello_world ISA_IMAC); else cases=("$@"); fi
ln -sfn "$SMART/tests" "$RUNROOT/tests"
build_sim || exit 2
rc=0
pids=()
for c in "${cases[@]}"; do
  run_case "$c" &
  pids+=("$!")
done
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for c in "${cases[@]}"; do cat "$LOGDIR/${c}.result" 2>/dev/null || echo "$c FAIL no result"; done
exit $rc
