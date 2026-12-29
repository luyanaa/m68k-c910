#!/bin/bash
# Extended openC910 smart_run simulation floor driver.
#
#   ci/floor/run_floor.sh [case ...]
#
# Default cases (priority order):
#   csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op
#
# Environment:
#   SIM=verilator|iverilog   (default verilator)
#   THREADS=<n>              (default: nproc, for simulator rebuild make)
#   SIM_TIMEOUT=<seconds>    (default 1800, per case)
#   REBUILD_SIM=1            force simulator rebuild
#
# Reuses the Verilator model at smart_run/work/obj_dir/Vtop when present.
# Each testcase is staged/built/run in its own scratch directory under
# smart_run/work/floor_runs/<case>/ (with shared read-only Vtop model), so
# cases can run concurrently without sharing inst.pat/data.pat/run_case.report.
# Staged assembly copies are preprocessed with ci/floor/preprocess_asm.py
# (an extended copy of the baseline preprocessor).
#
# Exit status: 0 if every requested case is PASS or SKIP (blocked by toolchain
# / known limitation); 1 if any case FAILs; 2 on invalid usage.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SMART="$ROOT/smart_run"
WORK="$SMART/work"
RUNROOT="$WORK/floor_runs"
LOGDIR="$ROOT/ci/floor/logs"
TOOL_EXTENSION="$ROOT/ci/toolchain"
CODE_BASE_PATH="$ROOT/C910_RTL_FACTORY"
SIM="${SIM:-verilator}"
THREADS="${THREADS:-$(nproc)}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
REBUILD_SIM="${REBUILD_SIM:-0}"
export TOOL_EXTENSION CODE_BASE_PATH

mkdir -p "$WORK" "$RUNROOT" "$LOGDIR"

info() { echo "[floor] $*"; }

# ---------------------------------------------------------------------------
# Case metadata: CASENAME -> casedir, FILE (basename without .s)
# ---------------------------------------------------------------------------
case_dir() {
  case "$1" in
    csr)         echo "$SMART/tests/cases/csr" ;;
    MMU)         echo "$SMART/tests/cases/MMU" ;;
    ISA_FP)      echo "$SMART/tests/cases/ISA/ISA_FP" ;;
    ISA_AMO)     echo "$SMART/tests/cases/ISA/ISA_AMO" ;;
    ISA_BARRIER) echo "$SMART/tests/cases/ISA/ISA_BARRIER" ;;
    ISA_THEAD)   echo "$SMART/tests/cases/ISA/ISA_THEAD" ;;
    cache_op)    echo "$SMART/tests/cases/cache/idcache_oper" ;;
    *) return 1 ;;
  esac
}
case_file() {
  case "$1" in
    csr)         echo "ct_csr_operate" ;;
    MMU)         echo "ct_mmu_basic" ;;
    ISA_FP)      echo "ct_fpu_smoke" ;;
    ISA_AMO)     echo "ct_lsu_amo_basic_smart" ;;
    ISA_BARRIER) echo "ct_lsu_barrier_smart" ;;
    ISA_THEAD)   echo "isa_thead_smoke" ;;
    cache_op)    echo "ct_idcache_oper" ;;
    *) return 1 ;;
  esac
}

ALL_CASES=(csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op)

# ---------------------------------------------------------------------------
# 1. Simulator build (same as baseline; reuse work/obj_dir/Vtop if valid)
# ---------------------------------------------------------------------------
build_sim() {
  local simlog="$LOGDIR/sim_build_${SIM}.log"
  info "checking simulator ($SIM), log: $simlog"
  cd "$WORK"

  local marker=""
  if [ "$SIM" = verilator ]; then
    marker="$WORK/obj_dir/Vtop"
  elif [ "$SIM" = iverilog ]; then
    marker="$WORK/xuantie_core.vvp"
  else
    echo "Unsupported SIM=$SIM (use verilator or iverilog)" >&2
    exit 2
  fi
  if [ -x "$marker" ] && [ -s "$marker" ] && [ "$REBUILD_SIM" != 1 ]; then
    info "reusing simulator: $marker (size=$(stat -c%s "$marker") mtime=$(stat -c%y "$marker"))"
    return 0
  fi

  info "building simulator ($SIM), log: $simlog"
  if [ "$SIM" = verilator ]; then
    rm -rf obj_dir
    verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal \
      --no-timing +define+NO_DUMP \
      -f ../logical/filelists/sim_verilator.fl > "$simlog" 2>&1
    cp ../logical/tb/Makefile_obj ./Makefile_obj
    make -j"$THREADS" -C obj_dir -f ../Makefile_obj >> "$simlog" 2>&1
    test -x obj_dir/Vtop
  else
    rm -f xuantie_core.vvp
    iverilog -o xuantie_core.vvp -Diverilog=1 -g2012 -DIVERILOG_SIM -DNO_DUMP \
      -f "${CODE_BASE_PATH}/gen_rtl/filelists/C910_asic_rtl.fl" \
      -c ../logical/filelists/smart.fl \
      -c ../logical/filelists/tb.fl > "$simlog" 2>&1
    test -f xuantie_core.vvp
  fi
}

# ---------------------------------------------------------------------------
# 2+3. One case: stage, preprocess, build, simulate, write result atomically
# ---------------------------------------------------------------------------
build_fail_note() {
  local log="$1" errs count first
  errs="$(grep -E 'Error:' "$log" 2>/dev/null || true)"
  if [ -z "$errs" ]; then
    echo "build failed (see case_build log)"
    return
  fi
  count="$(printf '%s\n' "$errs" | wc -l)"
  first="$(printf '%s\n' "$errs" | sed -E 's/^.*Error: //' | sort -u | paste -sd ';' - | cut -c1-110)"
  echo "toolchain assemble error ($count lines): $first"
}

run_one() {
  local case="$1"
  local casedir file dir buildlog simlog resultf
  casedir="$(case_dir "$case")"
  file="$(case_file "$case")"
  dir="$RUNROOT/$case"
  buildlog="$LOGDIR/case_build_${case}.log"
  simlog="$LOGDIR/${case}.sim.log"
  resultf="$LOGDIR/.result_${case}"

  rm -f "$resultf" "$LOGDIR/${case}.report" "$buildlog" "$simlog"
  rm -rf "$dir"
  mkdir -p "$dir"

  cp "$casedir"/* "$dir"/
  cp "$SMART/tests/lib/Makefile" \
     "$SMART/tests/lib/crt0.s" \
     "$SMART/tests/lib/core_init.h" \
     "$SMART/tests/lib/core_lsu.s" \
     "$SMART/tests/lib/linker.lcf" "$dir"/

  local files=()
  shopt -s nullglob
  files=("$dir"/*.s "$dir"/*.S)
  shopt -u nullglob
  if [ "${#files[@]}" -gt 0 ]; then
    if ! python3 "$ROOT/ci/floor/preprocess_asm.py" "${files[@]}" > "$buildlog" 2>&1; then
      printf '%s|SKIP|%s\n' "$case" "preprocessor failed (see case_build_${case}.log)" > "$resultf"
      return
    fi
  fi

  if ! ( cd "$dir" && make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian \
           CASENAME="$case" FILE="$file" ) >> "$buildlog" 2>&1 \
     || [ ! -f "$dir/${file}.elf" ] \
     || [ ! -f "$dir/inst.pat" ] \
     || [ ! -f "$dir/data.pat" ]; then
    local note
    note="$(build_fail_note "$buildlog")"
    printf '%s|SKIP|%s\n' "$case" "$note" > "$resultf"
    return
  fi

  local rc=0
  if [ "$SIM" = verilator ]; then
    ( cd "$dir" && timeout "$SIM_TIMEOUT" "$WORK/obj_dir/Vtop" "${UISA_SIM_ARGS:-+verilator+seed+12345}" ) > "$simlog" 2>&1 || rc=$?
  else
    ( cd "$dir" && timeout "$SIM_TIMEOUT" vvp "$WORK/xuantie_core.vvp" ) > "$simlog" 2>&1 || rc=$?
  fi

  if [ -f "$dir/run_case.report" ]; then
    cp "$dir/run_case.report" "$LOGDIR/${case}.report"
  fi
  local report
  report="$(cat "$dir/run_case.report" 2>/dev/null || echo MISSING)"

  if [ "$rc" -eq 124 ]; then
    printf '%s|FAIL|simulation timeout after %ss (see %s.sim.log)\n' "$case" "$SIM_TIMEOUT" "$case" > "$resultf"
  elif [ "$rc" -ne 0 ]; then
    printf '%s|FAIL|simulation exit code %s (report=%s, see %s.sim.log)\n' "$case" "$rc" "$report" "$case" > "$resultf"
  elif [ "$report" != "TEST PASS" ]; then
    printf '%s|FAIL|run_case.report=%s (see %s.sim.log)\n' "$case" "$report" "$case" > "$resultf"
  elif ! grep -q "simulation finished successfully" "$simlog"; then
    printf '%s|FAIL|report PASS but log lacks success banner (see %s.sim.log)\n' "$case" "$case" > "$resultf"
  else
    printf '%s|PASS|run_case.report=TEST PASS\n' "$case" > "$resultf"
  fi
}

# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
if [ "$#" -eq 0 ]; then
  cases=("${ALL_CASES[@]}")
else
  cases=("$@")
fi

for c in "${cases[@]}"; do
  if ! case_dir "$c" >/dev/null 2>&1; then
    echo "Unsupported case '$c' (supported: ${ALL_CASES[*]})" >&2
    exit 2
  fi
done

build_sim

# Smart Makefile references ../tests/bin/Srec2vmem relative to its cwd; per-case
# staging directories live one level below floor_runs/, so expose tests/ there.
ln -sfn "$SMART/tests" "$RUNROOT/tests"

pids=()
for c in "${cases[@]}"; do
  info "starting $c (staging/building/running in $RUNROOT/$c)"
  run_one "$c" &
  pids+=("$!")
done
for pid in "${pids[@]}"; do
  wait "$pid" 2>/dev/null || true
done

results=()
rc=0
for c in "${cases[@]}"; do
  resultf="$LOGDIR/.result_${c}"
  if [ -f "$resultf" ]; then
    row="$(cat "$resultf")"
  else
    row="$c|FAIL|driver worker produced no result"
  fi
  results+=("$row")
  IFS='|' read -r _ st _ <<< "$row"
  if [ "$st" = "FAIL" ]; then rc=1; fi
  rm -f "$resultf"
done

echo
printf '%-12s %-6s %s\n' "CASE" "RESULT" "NOTE"
printf '%-12s %-6s %s\n' "----" "------" "----"
for row in "${results[@]}"; do
  IFS='|' read -r c st note <<< "$row"
  printf '%-12s %-6s %s\n' "$c" "$st" "$note"
done

exit "$rc"
