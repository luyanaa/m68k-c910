#!/bin/bash
# Task 3 validation helper: build default+UISA_TRACE Verilator model, run
# hello_world twice with trace enabled, and verify the retire stream is identical.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SMART="$ROOT/smart_run"
WORK="$SMART/work"
RUNROOT="$WORK/p2a_trace_runs"
LOGDIR="$ROOT/ci/p2a/logs"
TOOL_EXTENSION="$ROOT/ci/toolchain"
CODE_BASE_PATH="$ROOT/C910_RTL_FACTORY"
THREADS="${THREADS:-$(nproc)}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
REBUILD_TRACE="${REBUILD_TRACE:-0}"
export TOOL_EXTENSION CODE_BASE_PATH

mkdir -p "$WORK" "$RUNROOT" "$LOGDIR"

if [ "$REBUILD_TRACE" = 1 ] || [ ! -x "$WORK/obj_dir_trace/Vtop" ]; then
  echo "[trace] building obj_dir_trace (+define+UISA_TRACE)"
  cd "$WORK"
  rm -rf obj_dir_trace
  if ! verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal \
       --no-timing +define+NO_DUMP +define+UISA_TRACE \
       -f ../logical/filelists/sim_verilator.fl --Mdir obj_dir_trace \
       > "$LOGDIR/trace_build.log" 2>&1 \
     || ! cp ../logical/tb/Makefile_obj ./Makefile_obj_trace \
     || ! make -j"$THREADS" -C obj_dir_trace -f ../Makefile_obj_trace \
          >> "$LOGDIR/trace_build.log" 2>&1 \
     || [ ! -x "$WORK/obj_dir_trace/Vtop" ]; then
    echo "[trace] BUILD FAILED (see $LOGDIR/trace_build.log)" >&2
    exit 1
  fi
fi

case_dir="$SMART/tests/cases/hello_world"
case_file="hello_world"
dir="$RUNROOT/hello_world"
rm -rf "$dir"; mkdir -p "$dir"
ln -sfn "$SMART/tests" "$RUNROOT/tests"
cp "$case_dir"/* "$dir"/
cp "$SMART/tests/lib/Makefile" "$SMART/tests/lib/crt0.s" \
   "$SMART/tests/lib/core_init.h" "$SMART/tests/lib/core_lsu.s" \
   "$SMART/tests/lib/linker.lcf" "$dir"/
cp "$SMART/tests/lib/clib/fputc.c" "$SMART/tests/lib/newlib_wrap/printf.c" "$dir"/
python3 "$ROOT/ci/floor/preprocess_asm.py" "$dir"/*.s > "$LOGDIR/trace_case_build.log" 2>&1 || {
  echo "[trace] preprocess failed" >&2; exit 1; }
if ! ( cd "$dir" && make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian \
         CASENAME=hello_world FILE=hello_world ) >> "$LOGDIR/trace_case_build.log" 2>&1; then
  echo "[trace] hello_world build failed (see $LOGDIR/trace_case_build.log)" >&2
  exit 1
fi

rc_global=0
for tag in a b; do
  rm -f "$dir/run_case.report" "$dir/trace_${tag}.log"
  ( cd "$dir" && timeout "$SIM_TIMEOUT" "$WORK/obj_dir_trace/Vtop" \
      "+TRACE_FILE=trace_${tag}.log" ) > "$LOGDIR/trace_hello_${tag}.sim.log" 2>&1
  rc=$?
  rep="$(cat "$dir/run_case.report" 2>/dev/null || echo MISSING)"
  echo "[trace] run $tag rc=$rc report=$rep"
  if [ "$rc" -ne 0 ] || [ "$rep" != "TEST PASS" ]; then
    rc_global=1
  fi
done

echo "[trace] trace files:"
wc -l "$dir/trace_a.log" "$dir/trace_b.log" 2>/dev/null || true
python3 "$ROOT/ci/p2a/trace_diff.py" "$dir/trace_a.log" "$dir/trace_b.log"
drc=$?
if [ "$drc" -ne 0 ]; then rc_global=1; fi
echo "[trace] RET lines (head):"
grep '^RET ' "$dir/trace_a.log" | head -5 || true
echo "[trace] diff exit=$drc"
exit "$rc_global"
