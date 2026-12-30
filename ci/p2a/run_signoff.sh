#!/bin/bash
# Pass 2 full signoff driver (Pass 2a + Pass 2b).
# THE entry point for pass-2 signoff:
#   1. matrix:   all builds x all cases via run_p2a.sh
#   2. trace:    legacy-vs-switch retire-stream comparison via run_trace_cmp.sh
#   3. one verdict table + final verdict line (exit 0 only if every row PASS).
#
# Environment overrides (for incremental bring-up / smoke):
#   SIGNOFF_BUILDS="default p2parallel ..."      restrict matrix builds
#   SIGNOFF_CASES="..."                          restrict matrix cases
#   SIGNOFF_TRACE_CASES="..."                    restrict trace cases
#   SIGNOFF_SKIP_MATRIX=1 / SIGNOFF_SKIP_TRACE=1 skip a phase (verdict = FAIL
#                                                   unless rows pre-exist PASS)
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOGDIR="$ROOT/ci/p2a/logs"
mkdir -p "$LOGDIR"

DEFAULT_BUILDS=(default p2parallel p2switch p2bparallel p2bswitch p2cparallel p2cswitch p2dparallel p2dswitch)
DEFAULT_CASES=(hello_world ISA_IMAC csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op \
               p2a_branch_matrix p2a_branch_compress p2a_branch_linksplit p2a_biq_fill \
               p2b_alu_matrix p2b_muldiv_storm p2b_aiq_fill p2b_cmp_forms p2b_dlb_pressure \
               p2b_expt_matrix)
DEFAULT_TRACE_CASES=(hello_world ISA_IMAC \
                     p2a_branch_matrix p2a_branch_compress p2a_branch_linksplit p2a_biq_fill \
                     p2b_alu_matrix p2b_muldiv_storm p2b_aiq_fill p2b_cmp_forms p2b_dlb_pressure \
                     p2b_expt_matrix)

if [ -n "${SIGNOFF_BUILDS:-}" ]; then read -r -a matrix_builds <<< "$SIGNOFF_BUILDS"; else matrix_builds=("${DEFAULT_BUILDS[@]}"); fi
if [ -n "${SIGNOFF_CASES:-}" ]; then read -r -a matrix_cases <<< "$SIGNOFF_CASES"; else matrix_cases=("${DEFAULT_CASES[@]}"); fi
if [ -n "${SIGNOFF_TRACE_CASES:-}" ]; then read -r -a trace_cases <<< "$SIGNOFF_TRACE_CASES"; else trace_cases=("${DEFAULT_TRACE_CASES[@]}"); fi

echo "=== Pass 2 full signoff ==="
echo "matrix builds: ${matrix_builds[*]}"
echo "matrix cases : ${matrix_cases[*]}"
echo "trace cases  : ${trace_cases[*]}"

matrix_rc=0
if [ "${SIGNOFF_SKIP_MATRIX:-0}" != 1 ]; then
  echo "[signoff] running matrix (log: $LOGDIR/signoff_matrix.log)"
  BUILDS="${matrix_builds[*]}" "$ROOT/ci/p2a/run_p2a.sh" "${matrix_cases[@]}" \
    > "$LOGDIR/signoff_matrix.log" 2>&1
  matrix_rc=$?
fi

trace_rc=0
if [ "${SIGNOFF_SKIP_TRACE:-0}" != 1 ]; then
  echo "[signoff] running trace comparison (log: $LOGDIR/signoff_trace.log)"
  "$ROOT/ci/p2a/run_trace_cmp.sh" "${trace_cases[@]}" \
    > "$LOGDIR/signoff_trace.log" 2>&1
  trace_rc=$?
fi

echo
echo "=== PASS 2 FULL SIGNOFF VERDICT ==="
printf '%-8s %-14s %-24s %-20s %s\n' PHASE BUILD CASE RESULT NOTE
printf '%-8s %-14s %-24s %-20s %s\n' ----- ----- ---- ------ ----
overall=$(( matrix_rc | trace_rc ))
n_pass=0; n_fail=0; n_skip=0

for b in "${matrix_builds[@]}"; do
  for c in "${matrix_cases[@]}"; do
    rf="$LOGDIR/result_${b}__${c}"
    if [ -f "$rf" ]; then
      row="$(cat "$rf")"
    else
      row="$b|$c|FAIL|no result file (run skipped/failed)"
    fi
    IFS='|' read -r rb rc st note <<< "$row"
    if [ "$st" = PASS ]; then n_pass=$(( n_pass + 1 ));
    elif [ "$st" = SKIP-NOT-IMPLEMENTED ]; then n_skip=$(( n_skip + 1 )); overall=1;
    else n_fail=$(( n_fail + 1 )); overall=1; fi
    printf '%-8s %-14s %-24s %-20s %s\n' matrix "$rb" "$rc" "$st" "$note"
  done
done

for c in "${trace_cases[@]}"; do
  trf="$LOGDIR/tracecmp_result_${c}"
  if [ -f "$trf" ]; then
    row="$(cat "$trf")"
  else
    row="$c|FAIL|no trace result file"
  fi
  IFS='|' read -r rc st note <<< "$row"
  if [ "$st" = PASS ]; then n_pass=$(( n_pass + 1 ));
  else n_fail=$(( n_fail + 1 )); overall=1; fi
  printf '%-8s %-14s %-24s %-20s %s\n' trace "-" "$rc" "$st" "$note"
done

echo
echo "[signoff] rows: PASS=$n_pass FAIL=$n_fail SKIP=$n_skip matrix_rc=$matrix_rc trace_rc=$trace_rc"
if [ "$overall" -eq 0 ]; then
  echo "SIGNOFF: PASS"
else
  echo "SIGNOFF: FAIL"
fi
exit "$overall"
