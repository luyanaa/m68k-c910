#!/bin/bash
# Pass 2a/2b signoff evidence: legacy-vs-switch retire/writeback trace comparison.
#
# Builds two trace-enabled simulators that differ ONLY in the BJU func/offset
# control-plane source:
#   obj_dir_trace_ref : +define+UISA_SHADOW +define+UISA_TRACE           (legacy decoder drives BJU)
#   obj_dir_trace_sw  : +define+UISA_SHADOW +define+UISA_TRACE
#                       +define+UISA_P2 +define+UISA_P2_SWITCH
#                       +define+UISA_P2B +define+UISA_P2B_SWITCH      (payload drives BJU + pipe0/pipe1)
# Both are otherwise identical (same passive shadow logic, same seed), so any
# retire-stream divergence is attributable to the cutover alone.
#
# For each case: run both sims with +TRACE_FILE, compare with trace_diff.py.
# Hard gate: RET stream must match exactly (--wb optional/informational).
#
# Usage: run_trace_cmp.sh [case ...]   (default: hello_world, ISA_IMAC, p2a 4 cases, p2b 5 cases = 11)
#   REBUILD_TRACE=1 force rebuild of both sims.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SMART="$ROOT/smart_run"
WORK="$SMART/work"
RUNROOT="$WORK/p2a_tracecmp_runs"
LOGDIR="$ROOT/ci/p2a/logs"
TOOL_EXTENSION="$ROOT/ci/toolchain"
CODE_BASE_PATH="$ROOT/C910_RTL_FACTORY"
THREADS="${THREADS:-16}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
REBUILD_TRACE="${REBUILD_TRACE:-0}"
export TOOL_EXTENSION CODE_BASE_PATH

mkdir -p "$WORK" "$RUNROOT" "$LOGDIR"
ln -sfn "$SMART/tests" "$RUNROOT/tests"

if [ "$#" -eq 0 ]; then
  cases=(hello_world ISA_IMAC p2a_branch_matrix p2a_branch_compress p2a_branch_linksplit p2a_biq_fill \
         p2b_alu_matrix p2b_muldiv_storm p2b_aiq_fill p2b_cmp_forms p2b_dlb_pressure \
         p2b_expt_matrix)
else
  cases=("$@")
fi

case_info() {
  case "$1" in
    p2a_branch_matrix)    echo "$SMART/tests/cases/p2a_branch_matrix|p2a_branch_matrix|plain" ;;
    p2a_branch_compress)  echo "$SMART/tests/cases/p2a_branch_compress|p2a_branch_compress|plain" ;;
    p2a_branch_linksplit) echo "$SMART/tests/cases/p2a_branch_linksplit|p2a_branch_linksplit|plain" ;;
    p2a_biq_fill)         echo "$SMART/tests/cases/p2a_biq_fill|p2a_biq_fill|plain" ;;
    p2b_alu_matrix)       echo "$SMART/tests/cases/p2b_alu_matrix|p2b_alu_matrix|plain" ;;
    p2b_muldiv_storm)     echo "$SMART/tests/cases/p2b_muldiv_storm|p2b_muldiv_storm|plain" ;;
    p2b_aiq_fill)         echo "$SMART/tests/cases/p2b_aiq_fill|p2b_aiq_fill|plain" ;;
    p2b_cmp_forms)        echo "$SMART/tests/cases/p2b_cmp_forms|p2b_cmp_forms|plain" ;;
    p2b_dlb_pressure)     echo "$SMART/tests/cases/p2b_dlb_pressure|p2b_dlb_pressure|plain" ;;
    p2b_expt_matrix)      echo "$SMART/tests/cases/p2b_expt_matrix|p2b_expt_matrix|plain" ;;
    hello_world)          echo "$SMART/tests/cases/hello_world|hello_world|hw" ;;
    ISA_IMAC)             echo "$SMART/tests/cases/ISA/ISA_IMAC|ct_imac_smoke|plain" ;;
    csr)                  echo "$SMART/tests/cases/csr|ct_csr_operate|plain" ;;
    ISA_AMO)              echo "$SMART/tests/cases/ISA/ISA_AMO|ct_lsu_amo_basic_smart|plain" ;;
    ISA_BARRIER)          echo "$SMART/tests/cases/ISA/ISA_BARRIER|ct_lsu_barrier_smart|plain" ;;
    *) return 1 ;;
  esac
}

build_one() {
  local name="$1"; shift
  local objdir="obj_dir_trace_${name}"
  local simlog="$LOGDIR/tracecmp_build_${name}.log"
  cd "$WORK"
  local stamp="$objdir/.uisa_defines_stamp"
  # Stamp must capture source state, not just defines: regenerated vendor
  # surgery or mapper edits must invalidate the cached binary, otherwise a
  # stale pre-repair Vtop is silently reused (lesson: 2026-12-30 eu_sel bug).
  local srchash
  srchash=$( { cat "$ROOT"/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_*.v                  "$ROOT"/core/rtl/ct_idu_uop_*.v "$ROOT"/core/generated/uisa_defs.v 2>/dev/null;                echo "$*"; } | sha256sum | cut -d' ' -f1 )
  local want_stamp="$srchash"
  if [ -x "$WORK/$objdir/Vtop" ] && [ "$REBUILD_TRACE" != 1 ] && \
     [ -f "$stamp" ] && [ "$(cat "$stamp" 2>/dev/null)" = "$want_stamp" ]; then
    echo "[tracecmp] reusing $objdir/Vtop"; return 0
  fi
  echo "[tracecmp] building $objdir ($*)"
  rm -rf "$objdir"
  local -a cmd=(verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal
                --no-timing +define+NO_DUMP +define+UISA_SHADOW +define+UISA_TRACE)
  for d in "$@"; do cmd+=("+define+$d"); done
  local need_p2b=0
  for d in "$@"; do case "$d" in UISA_P2B*) need_p2b=1 ;; esac; done
  cmd+=(+incdir+"$ROOT/core/generated"
        -f ../logical/filelists/sim_verilator.fl
        "$ROOT/core/rtl/ct_idu_uop_rv64.v"
        "$ROOT/core/rtl/ct_idu_uop_pack.v"
        "$ROOT/core/rtl/ct_idu_uop_mon.v"
        "$ROOT/core/rtl/ct_idu_uop_p2map.v"
        "$ROOT/core/rtl/ct_idu_uop_p2det.v")
  if [ "$need_p2b" = 1 ]; then
    cmd+=("$ROOT/core/rtl/ct_idu_uop_p0map.v"
          "$ROOT/core/rtl/ct_idu_uop_p1map.v"
          "$ROOT/core/rtl/ct_idu_uop_p0det.v"
          "$ROOT/core/rtl/ct_idu_uop_p1det.v")
  fi
  cmd+=(--Mdir "$objdir")
  if ! "${cmd[@]}" > "$simlog" 2>&1 \
     || ! cp ../logical/tb/Makefile_obj "./Makefile_obj_trace_${name}" \
     || ! make -j"$THREADS" -C "$objdir" -f "../Makefile_obj_trace_${name}" >> "$simlog" 2>&1 \
     || [ ! -x "$WORK/$objdir/Vtop" ]; then
    echo "[tracecmp] BUILD FAILED $objdir (see $simlog)" >&2
    return 1
  fi
  printf '%s' "$want_stamp" > "$stamp"
}

build_one ref                        || exit 1
build_one sw UISA_P2 UISA_P2_SWITCH UISA_P2B UISA_P2B_SWITCH || exit 1
# par = parallel-mode build (payload logic active but muxes select legacy).
# By construction its retire stream MUST be bit-identical to ref; any
# divergence exposes a wiring gap the RF-boundary detectors structurally
# cannot see (e.g. the 2026-12-30 undriven dp_ctrl_rf_pipeX_eu_sel bug).
build_one par UISA_P2 UISA_P2B || exit 1

printf '%-24s %-8s %-10s %s\n' CASE RESULT RETLINES NOTE
overall=0
for c in "${cases[@]}"; do
  trf="$LOGDIR/tracecmp_result_${c}"
  rm -f "$trf"
  info="$(case_info "$c")" || { echo "$c: unknown case"; overall=1; printf '%s|UNKNOWN|\n' "$c" > "$trf"; continue; }
  casedir="${info%%|*}"; rest="${info#*|}"; casefile="${rest%%|*}"; kind="${rest##*|}"
  dir="$RUNROOT/$c"
  rm -rf "$dir"; mkdir -p "$dir"
  cp "$casedir"/* "$dir"/ 2>/dev/null
  cp "$SMART/tests/lib/Makefile" "$SMART/tests/lib/crt0.s" \
     "$SMART/tests/lib/core_init.h" "$SMART/tests/lib/core_lsu.s" \
     "$SMART/tests/lib/linker.lcf" "$dir"/
  if [ "$kind" = hw ]; then
    cp "$SMART/tests/lib/clib/fputc.c" "$SMART/tests/lib/newlib_wrap/printf.c" "$dir"/
  fi
  blog="$LOGDIR/tracecmp_${c}_build.log"
  python3 "$ROOT/ci/floor/preprocess_asm.py" "$dir"/*.s > "$blog" 2>&1
  if ! ( cd "$dir" && make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian \
           CASENAME="$c" FILE="$casefile" ) >> "$blog" 2>&1; then
    printf '%-24s %-8s %-10s %s\n' "$c" BUILDFAIL - "see $blog"; overall=1
    printf '%s|BUILDFAIL|see %s\n' "$c" "$blog" > "$trf"; continue
  fi

  declare -a oks=()
  for tag in ref sw par; do
    rm -f "$dir/run_case.report" "$dir/trace_${tag}.log"
    ( cd "$dir" && timeout "$SIM_TIMEOUT" "$WORK/obj_dir_trace_${tag}/Vtop" \
        "+TRACE_FILE=trace_${tag}.log" "+verilator+seed+12345" ) \
        > "$LOGDIR/tracecmp_${c}_${tag}.sim.log" 2>&1
    report="$(cat "$dir/run_case.report" 2>/dev/null || echo MISSING)"
    if [ "$report" != "TEST PASS" ]; then
      printf '%-24s %-8s %-10s %s\n' "$c" SIMFAIL - "${tag}: report=$report"
      overall=1
      printf '%s|SIMFAIL|%s report=%s\n' "$c" "$tag" "$report" > "$trf"
      continue 2
    fi
  done

  dlog="$LOGDIR/tracecmp_${c}_diff.log"
  pdlog="$LOGDIR/tracecmp_${c}_pardiff.log"
  swok=0; parok=0
  python3 "$ROOT/ci/p2a/trace_diff.py" "$dir/trace_ref.log" "$dir/trace_sw.log" > "$dlog" 2>&1 && swok=1
  python3 "$ROOT/ci/p2a/trace_diff.py" "$dir/trace_ref.log" "$dir/trace_par.log" > "$pdlog" 2>&1 && parok=1
  retlines="$(grep -c '^RET' "$dir/trace_ref.log" || true)"
  if [ "$swok" = 1 ] && [ "$parok" = 1 ]; then
    printf '%-24s %-8s %-10s %s\n' "$c" PASS "$retlines" "switch+parallel retire streams identical"
    printf '%s|PASS|%s\n' "$c" "$retlines" > "$trf"
  else
    note="switch-diff=$dlog"
    [ "$swok" = 1 ] || note="SWITCH-DIVERGE see $dlog"
    [ "$parok" = 1 ] || note="${note}; PARALLEL-DIVERGE (wiring-gap class!) see $pdlog"
    printf '%-24s %-8s %-10s %s\n' "$c" DIVERGE - "$note"
    overall=1
    printf '%s|DIVERGE|%s\n' "$c" "$note" > "$trf"
  fi
done

echo
if [ "$overall" -eq 0 ]; then
  echo "[tracecmp] ALL CLEAN: switch-mode retire streams identical to legacy reference"
else
  echo "[tracecmp] FAILURES present" >&2
fi
exit "$overall"
