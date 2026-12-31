#!/bin/bash
# Pass 2d three-way retire trace comparison.
#
# Builds three trace-enabled simulators that differ only in the Pass 2d
# control-plane configuration:
#   ref : UISA_SHADOW + UISA_TRACE                                  (legacy)
#   par : UISA_SHADOW + UISA_TRACE + P2 + P2B + P2C + P2D          (parallel)
#   sw  : UISA_SHADOW + UISA_TRACE + P2 + P2_SWITCH + P2B + P2B_SWITCH
#         + P2C + P2C_SWITCH + P2D + P2D_SWITCH                    (switch)
# For each case, compares the retire stream (trace_diff.py) ref==sw and
# ref==par (hard gate: exact RET stream equality).  Workload parity is also
# covered by p2d_parity_check.py across the full p2d matrix.
#
# Usage: ci/p2a/run_p2d_trace_cmp.sh [case ...]
#   REBUILD_TRACE=1 force rebuild; THREADS/SIM_TIMEOUT/SIM_JOBS overrides.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SMART="$ROOT/smart_run"
WORK="$SMART/work"
RUNROOT="$WORK/p2d_tracecmp_runs"
LOGDIR="$ROOT/ci/p2a/logs"
THREADS="${THREADS:-16}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
REBUILD_TRACE="${REBUILD_TRACE:-0}"
export TOOL_EXTENSION="$ROOT/ci/toolchain"
export CODE_BASE_PATH="$ROOT/C910_RTL_FACTORY"

mkdir -p "$WORK" "$RUNROOT" "$LOGDIR"
ln -sfn "$SMART/tests" "$RUNROOT/tests"

if [ "$#" -eq 0 ]; then
  cases=(hello_world ISA_IMAC ISA_FP \
         p2d_fp_matrix p2d_fp_convert p2d_fp_fma_chain \
         p2d_viq_fill p2d_viq_dlb p2d_vdiv_busy p2d_q9_corner \
         p2d_viq_fp_stress)
else
  cases=("$@")
fi

case_info() {
  case "$1" in
    hello_world)          echo "$SMART/tests/cases/hello_world|hello_world|hw" ;;
    ISA_IMAC)             echo "$SMART/tests/cases/ISA/ISA_IMAC|ct_imac_smoke|plain" ;;
    csr)                  echo "$SMART/tests/cases/csr|ct_csr_operate|plain" ;;
    MMU)                  echo "$SMART/tests/cases/MMU|ct_mmu_basic|plain" ;;
    ISA_FP)               echo "$SMART/tests/cases/ISA/ISA_FP|ct_fpu_smoke|plain" ;;
    ISA_AMO)              echo "$SMART/tests/cases/ISA/ISA_AMO|ct_lsu_amo_basic_smart|plain" ;;
    ISA_BARRIER)          echo "$SMART/tests/cases/ISA/ISA_BARRIER|ct_lsu_barrier_smart|plain" ;;
    ISA_THEAD)            echo "$SMART/tests/cases/ISA/ISA_THEAD|isa_thead_smoke|plain" ;;
    cache_op)             echo "$SMART/tests/cases/cache/idcache_oper|ct_idcache_oper|plain" ;;
    p2c_lsu_replay)       echo "$SMART/tests/cases/p2c_lsu_replay|p2c_lsu_replay|plain" ;;
    p2c_sc_directed)      echo "$SMART/tests/cases/p2c_sc_directed|p2c_sc_directed|plain" ;;
    p2c_unalign_split)    echo "$SMART/tests/cases/p2c_unalign_split|p2c_unalign_split|plain" ;;
    p2c_amo_fence_cache)  echo "$SMART/tests/cases/p2c_amo_fence_cache|p2c_amo_fence_cache|plain" ;;
    p2c_tlb_busy)         echo "$SMART/tests/cases/p2c_tlb_busy|p2c_tlb_busy|plain" ;;
    p2d_fp_matrix)        echo "$SMART/tests/cases/p2d_fp_matrix|p2d_fp_matrix|plain" ;;
    p2d_fp_convert)       echo "$SMART/tests/cases/p2d_fp_convert|p2d_fp_convert|plain" ;;
    p2d_fp_fma_chain)     echo "$SMART/tests/cases/p2d_fp_fma_chain|p2d_fp_fma_chain|plain" ;;
    p2d_viq_fill)         echo "$SMART/tests/cases/p2d_viq_fill|p2d_viq_fill|plain" ;;
    p2d_viq_dlb)          echo "$SMART/tests/cases/p2d_viq_dlb|p2d_viq_dlb|plain" ;;
    p2d_vdiv_busy)        echo "$SMART/tests/cases/p2d_vdiv_busy|p2d_vdiv_busy|plain" ;;
    p2d_q9_corner)        echo "$SMART/tests/cases/p2d_q9_corner|p2d_q9_corner|plain" ;;
    p2d_viq_fp_stress)    echo "$SMART/tests/cases/p2d_viq_fp_stress|p2d_viq_fp_stress|plain" ;;
    *) return 1 ;;
  esac
}

build_one() {
  local name="$1"; shift
  local objdir="obj_dir_p2dtrace_${name}"
  local simlog="$LOGDIR/p2dtracecmp_build_${name}.log"
  cd "$WORK"
  local srchash want_stamp stamp
  srchash=$( { cat "$ROOT"/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_*.v \
                     "$ROOT"/core/rtl/ct_idu_uop_*.v \
                     "$ROOT"/core/generated/uisa_defs.v 2>/dev/null; \
               echo "$*"; } | sha256sum | cut -d' ' -f1 )
  want_stamp="$srchash"
  stamp="$WORK/$objdir/.p2d_trace_stamp"
  if [ -x "$WORK/$objdir/Vtop" ] && [ "$REBUILD_TRACE" != 1 ] \
     && [ -f "$stamp" ] && [ "$(cat "$stamp" 2>/dev/null)" = "$want_stamp" ]; then
    echo "[p2dtrace] reusing $objdir/Vtop"; return 0
  fi
  echo "[p2dtrace] building $objdir ($*)"
  rm -rf "$objdir"
  local need_p2b=0 need_p2c=0 need_p2d=0 d
  for d in "$@"; do
    case "$d" in UISA_P2B*) need_p2b=1 ;; esac
    case "$d" in UISA_P2C*) need_p2c=1 ;; esac
    case "$d" in UISA_P2D*) need_p2d=1 ;; esac
  done
  local -a cmd=(verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal
                --no-timing +define+NO_DUMP +define+UISA_SHADOW +define+UISA_TRACE)
  for d in "$@"; do cmd+=("+define+$d"); done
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
  if [ "$need_p2c" = 1 ]; then
    cmd+=("$ROOT/core/rtl/ct_idu_uop_p3map.v"
          "$ROOT/core/rtl/ct_idu_uop_p4map.v"
          "$ROOT/core/rtl/ct_idu_uop_p3det.v"
          "$ROOT/core/rtl/ct_idu_uop_p4det.v")
  fi
  if [ "$need_p2d" = 1 ]; then
    cmd+=("$ROOT/core/rtl/ct_idu_uop_p6map.v"
          "$ROOT/core/rtl/ct_idu_uop_p7map.v"
          "$ROOT/core/rtl/ct_idu_uop_p6det.v"
          "$ROOT/core/rtl/ct_idu_uop_p7det.v")
  fi
  cmd+=(--Mdir "$objdir")
  if ! "${cmd[@]}" > "$simlog" 2>&1 \
     || ! cp ../logical/tb/Makefile_obj "./Makefile_obj_p2dtrace_${name}" \
     || ! make -j"$THREADS" -C "$objdir" -f "../Makefile_obj_p2dtrace_${name}" >> "$simlog" 2>&1 \
     || [ ! -x "$WORK/$objdir/Vtop" ]; then
    echo "[p2dtrace] BUILD FAILED $objdir (see $simlog)" >&2
    return 1
  fi
  printf '%s' "$want_stamp" > "$stamp"
}

pids=()
build_one ref & pids+=("$!")
build_one par UISA_P2 UISA_P2B UISA_P2C UISA_P2D & pids+=("$!")
build_one sw  UISA_P2 UISA_P2_SWITCH UISA_P2B UISA_P2B_SWITCH \
              UISA_P2C UISA_P2C_SWITCH UISA_P2D UISA_P2D_SWITCH & pids+=("$!")
build_fail=0
for p in "${pids[@]}"; do wait "$p" || build_fail=1; done
[ "$build_fail" = 0 ] || exit 1

overall=0
case_dirs=()
case_files=()
ok_cases=()
for c in "${cases[@]}"; do
  trf="$LOGDIR/p2dtracecmp_result_${c}"
  rm -f "$trf"
  info="$(case_info "$c")" || { echo "$c: unknown case"; overall=1;
      printf '%s|UNKNOWN|\n' "$c" > "$trf"; continue; }
  casedir="${info%%|*}"; rest="${info#*|}"; casefile="${rest%%|*}"; kind="${rest##*|}"
  dir="$RUNROOT/$c"
  rm -rf "$dir"; mkdir -p "$dir"
  cp "$casedir"/* "$dir"/ 2>/dev/null
  cp "$SMART/tests/lib/Makefile" "$SMART/tests/lib/crt0.s" \
     "$SMART/tests/lib/core_init.h" "$SMART/tests/lib/core_lsu.s" \
     "$SMART/tests/lib/linker.lcf" "$dir"/
  if [ "$kind" = hw ]; then
    cp "$SMART/tests/lib/clib/fputc.c" \
       "$SMART/tests/lib/newlib_wrap/printf.c" "$dir"/
  fi
  blog="$LOGDIR/p2dtracecmp_${c}_build.log"
  python3 "$ROOT/ci/floor/preprocess_asm.py" "$dir"/*.s > "$blog" 2>&1
  if ! ( cd "$dir" && make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian \
           CASENAME="$c" FILE="$casefile" ) >> "$blog" 2>&1; then
    printf '%-24s %-8s %-10s %s\n' "$c" BUILDFAIL - "see $blog"; overall=1
    printf '%s|BUILDFAIL|see %s\n' "$c" "$blog" > "$trf"; continue
  fi
  for tag in ref sw par; do
    rdir="$dir/run_${tag}"
    rm -rf "$rdir"; mkdir -p "$rdir"
    cp "$dir/inst.pat" "$dir/data.pat" "$rdir"/
  done
  ok_cases+=("$c")
done

SIM_JOBS="${SIM_JOBS:-10}"
queue=()
for c in "${ok_cases[@]}"; do
  for tag in ref sw par; do queue+=("$c|$tag"); done
done
declare -A active=()
qi=0
while [ "$qi" -lt "${#queue[@]}" ] || [ "${#active[@]}" -gt 0 ]; do
  while [ "$qi" -lt "${#queue[@]}" ] && [ "${#active[@]}" -lt "$SIM_JOBS" ]; do
    IFS='|' read -r c tag <<< "${queue[$qi]}"; qi=$((qi+1))
    rdir="$RUNROOT/$c/run_${tag}"
    ( cd "$rdir" && timeout "$SIM_TIMEOUT" "$WORK/obj_dir_p2dtrace_${tag}/Vtop" \
        "+TRACE_FILE=trace_${tag}.log" "+verilator+seed+12345" ) \
        > "$LOGDIR/p2dtracecmp_${c}_${tag}.sim.log" 2>&1 &
    active[$!]="$c|$tag"
  done
  for pid in "${!active[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then
      wait "$pid" 2>/dev/null || true
      unset 'active[$pid]'
    fi
  done
  if [ "${#active[@]}" -gt 0 ]; then sleep 2; fi
done

printf '%-24s %-8s %-10s %s\n' CASE RESULT RETLINES NOTE
for c in "${ok_cases[@]}"; do
  trf="$LOGDIR/p2dtracecmp_result_${c}"
  dir="$RUNROOT/$c"
  simfail=0
  for tag in ref sw par; do
    report="$(cat "$dir/run_${tag}/run_case.report" 2>/dev/null || echo MISSING)"
    if [ "$report" != "TEST PASS" ]; then
      printf '%-24s %-8s %-10s %s\n' "$c" SIMFAIL - "${tag}: report=$report"
      overall=1; simfail=1
      printf '%s|SIMFAIL|%s report=%s\n' "$c" "$tag" "$report" > "$trf"
    fi
  done
  [ "$simfail" = 1 ] && continue
  dlog="$LOGDIR/p2dtracecmp_${c}_swdiff.log"
  pdlog="$LOGDIR/p2dtracecmp_${c}_pardiff.log"
  swok=0; parok=0
  python3 "$ROOT/ci/p2a/trace_diff.py" "$dir/run_ref/trace_ref.log" "$dir/run_sw/trace_sw.log" > "$dlog" 2>&1 && swok=1
  python3 "$ROOT/ci/p2a/trace_diff.py" "$dir/run_ref/trace_ref.log" "$dir/run_par/trace_par.log" > "$pdlog" 2>&1 && parok=1
  retlines="$(grep -c '^RET' "$dir/run_ref/trace_ref.log" || true)"
  if [ "$swok" = 1 ] && [ "$parok" = 1 ]; then
    printf '%-24s %-8s %-10s %s\n' "$c" PASS "$retlines" "ref==switch==parallel retire streams identical"
    printf '%s|PASS|%s\n' "$c" "$retlines" > "$trf"
  else
    note="switch-diff=$dlog"
    [ "$swok" = 1 ] || note="SWITCH-DIVERGE see $dlog"
    [ "$parok" = 1 ] || note="${note}; PARALLEL-DIVERGE see $pdlog"
    printf '%-24s %-8s %-10s %s\n' "$c" DIVERGE - "$note"
    overall=1
    printf '%s|DIVERGE|%s\n' "$c" "$note" > "$trf"
  fi
done

echo
if [ "$overall" -eq 0 ]; then
  echo "[p2dtrace] ALL CLEAN: three-way retire streams identical"
else
  echo "[p2dtrace] FAILURES present" >&2
fi
exit "$overall"
