#!/bin/bash
# Reproducible baseline driver for the unmodified openC910 RTL.
#
#   ci/baseline/run_baseline.sh [case ...]
#
# Default cases: hello_world ISA_IMAC
# Environment:
#   SIM=verilator|iverilog   (default verilator)
#   THREADS=<n>              (default: nproc, used for Verilator/ccache make)
#   SIM_TIMEOUT=<seconds>    (default 1800)
#   REBUILD_SIM=1            force simulator rebuild
#   REBUILD_CASE=1           force testcase rebuild
#
# Exit status 0 iff every requested case built and run_case.report == TEST PASS.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SMART="$ROOT/smart_run"
WORK="$SMART/work"
LOGDIR="$ROOT/ci/baseline/logs"
TOOL_EXTENSION="$ROOT/ci/toolchain"
CODE_BASE_PATH="$ROOT/C910_RTL_FACTORY"
SIM="${SIM:-verilator}"
THREADS="${THREADS:-$(nproc)}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
REBUILD_SIM="${REBUILD_SIM:-0}"
REBUILD_CASE="${REBUILD_CASE:-0}"
export TOOL_EXTENSION CODE_BASE_PATH

mkdir -p "$WORK" "$LOGDIR"

info() { echo "[baseline] $*"; }

# ---------------------------------------------------------------------------
# 1. Simulator build (kept in work/, independent of the testcase)
# ---------------------------------------------------------------------------
build_sim() {
  local simlog="$LOGDIR/sim_build_${SIM}.log"
  info "building simulator ($SIM), log: $simlog"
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
  if [ -x "$marker" ] && [ "$REBUILD_SIM" != 1 ]; then
    info "simulator already built: $marker (set REBUILD_SIM=1 to rebuild)"
    return 0
  fi

  if [ "$SIM" = verilator ]; then
    rm -rf obj_dir
    # Adapted from smart_run/Makefile SIM=verilator:
    #  -Os is invalid on Verilator 5.032; -O0 used for elaboration
    #  (O3 elaboration on this design exceeded 8 min without finishing)
    #  -x-assign is accepted as --x-assign
    #  --no-timing required because the vendored SoC wrapper uses #0.1/#1
    #  transport delays in assign statements.
    verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal \
      --no-timing +define+NO_DUMP \
      -f ../logical/filelists/sim_verilator.fl > "$simlog" 2>&1
    cp ../logical/tb/Makefile_obj ./Makefile_obj
    make -j"$THREADS" -C obj_dir -f ../Makefile_obj >> "$simlog" 2>&1
    test -x obj_dir/Vtop
  else
    # Adapted from smart_run/Makefile SIM=iverilog
    rm -f xuantie_core.vvp
    iverilog -o xuantie_core.vvp -Diverilog=1 -g2012 -DIVERILOG_SIM -DNO_DUMP \
      -f "${CODE_BASE_PATH}/gen_rtl/filelists/C910_asic_rtl.fl" \
      -c ../logical/filelists/smart.fl \
      -c ../logical/filelists/tb.fl > "$simlog" 2>&1
    test -f xuantie_core.vvp
  fi
}

# ---------------------------------------------------------------------------
# 2. Testcase staging + toolchain compatibility preprocessing
# ---------------------------------------------------------------------------
# Compatibility measures applied ONLY to copies in smart_run/work:
#  * T-HEAD CSR names -> architectural/numeric CSR addresses:
#      mxstatus=0x7c0 mhcr=0x7c1 mcor=0x7c2 mccr2=0x7c3 mcer2=0x7c4
#      mhint=0x7c5 mhint2=0x7cc mhint3=0x7cd mhint4=0x7ce msmpr=0x7f3
#  * T-HEAD `sync` instruction (crt0 exit barrier) -> standard `fence`
#  * XTheadMemIdx mnemonics srb/srh/srw/srd/surb/surh/surw/surd are prefixed
#    with `th.` so clang can assemble them (RTL ISA_IMAC case text uses bare
#    mnemonics from the T-HEAD toolchain).
preprocess_asm() {
  local files=()
  shopt -s nullglob
  files=("$WORK"/*.s "$WORK"/*.S)
  shopt -u nullglob
  if [ "${#files[@]}" -gt 0 ]; then
    python3 "$ROOT/ci/baseline/preprocess_asm.py" "${files[@]}"
  fi
}

stage_case() {
  local case="$1"
  local casedir="" file="" extra=()

  case "$case" in
    hello_world)
      casedir="$SMART/tests/cases/hello_world"
      file="hello_world"
      extra=("$SMART/tests/lib/clib/fputc.c" "$SMART/tests/lib/newlib_wrap/printf.c")
      ;;
    ISA_IMAC)
      casedir="$SMART/tests/cases/ISA/ISA_IMAC"
      file="ct_imac_smoke"
      ;;
    *)
      echo "Unsupported case '$case' in baseline driver (supported: hello_world ISA_IMAC)" >&2
      exit 2
      ;;
  esac

  info "staging case $case (FILE=$file)"
  # Remove previous testcase artifacts without touching obj_dir / Makefile_obj / vvp
  rm -f "$WORK"/*.s "$WORK"/*.S "$WORK"/*.c "$WORK"/*.o "$WORK"/*.h \
        "$WORK"/*.pat "$WORK"/*.lcf "$WORK"/*.hex "$WORK"/*.obj "$WORK"/*.elf \
        "$WORK"/*.report "$WORK"/run_case.report "$WORK"/*.case.log \
        "$WORK"/*.hex "$WORK"/inst.pat "$WORK"/data.pat "$WORK"/case.pat

  cp "$casedir"/* "$WORK"/
  cp "$SMART/tests/lib/Makefile" \
     "$SMART/tests/lib/crt0.s" \
     "$SMART/tests/lib/core_init.h" \
     "$SMART/tests/lib/core_lsu.s" \
     "$SMART/tests/lib/linker.lcf" "$WORK"/
  if [ "${#extra[@]}" -gt 0 ]; then
    cp "${extra[@]}" "$WORK"/
  fi

  preprocess_asm
}

build_case() {
  local case="$1"
  stage_case "$case"
  local file line log="$LOGDIR/case_build_${case}.log"
  case "$case" in
    hello_world) file="hello_world" ;;
    ISA_IMAC)    file="ct_imac_smoke" ;;
  esac
  info "building ELF/pat for $case (log: $log)"
  ( cd "$WORK" && rm -f ./*.o ./*.pat ./*.elf ./*.obj ./*.hex && \
    make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian \
      CASENAME="$case" FILE="$file" ) > "$log" 2>&1
  test -f "$WORK/${file}.elf"
  test -f "$WORK/inst.pat"
  test -f "$WORK/data.pat"
}

# ---------------------------------------------------------------------------
# 3. Run simulation and check testbench PASS mechanism
# ---------------------------------------------------------------------------
# The testbench (logical/tb/tb.v and tb_verilator.v) writes
#   TEST PASS  to smart_run/work/run_case.report
# when the CPU executes crt0's __exit sequence (x3 = 0x444333222; value in
# retirement writeback matches), and TEST FAIL on __fail/exception/timeout.
run_case() {
  local case="$1" file=""
  case "$case" in
    hello_world) file="hello_world" ;;
    ISA_IMAC)    file="ct_imac_smoke" ;;
  esac
  local simlog="$LOGDIR/${case}.sim.log"
  info "running $case (log: $simlog)"
  rm -f "$WORK/run_case.report"
  ( cd "$WORK" && \
    if [ "$SIM" = verilator ]; then
      timeout "$SIM_TIMEOUT" ./obj_dir/Vtop "${UISA_SIM_ARGS:-+verilator+seed+12345}"
    else
      timeout "$SIM_TIMEOUT" vvp xuantie_core.vvp
    fi ) > "$simlog" 2>&1 || {
      local rc=$?
      echo "[baseline] SIMULATION EXIT CODE $rc for $case (timeout=$SIM_TIMEOUT)" >&2
      tail -30 "$simlog" >&2 || true
      return 1
    }
  cp "$WORK/run_case.report" "$LOGDIR/${case}.report"
  local report
  report="$(cat "$WORK/run_case.report" 2>/dev/null || echo MISSING)"
  if [ "$report" != "TEST PASS" ]; then
    echo "[baseline] FAIL: $case run_case.report='$report'" >&2
    grep -n "simulation finished\|\*.*FAIL\|Error:" "$simlog" | tail -20 >&2 || true
    return 1
  fi
  grep -q "simulation finished successfully" "$simlog" || {
    echo "[baseline] FAIL: $case report PASS but log lacks success banner" >&2
    return 1
  }
  echo "[baseline] PASS: $case (report=$report, log=$simlog)"
}

# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
case_args=("$@")
if [ "${#case_args[@]}" -eq 0 ]; then
  case_args=(hello_world ISA_IMAC)
fi

build_sim
rc=0
for c in "${case_args[@]}"; do
  build_case "$c"
  if ! run_case "$c"; then
    rc=1
  fi
done
exit "$rc"
