#!/usr/bin/env bash
# run_p2d_mutation.sh -- Pass 2d mutation matrix (INTEGRATION5 §6.2).
#   * tb_p2d_det_mutation.v      : direct detector bus bit/X/flush/tv matrix
#   * tb_p2d_payload_mutation.v  : payload -> mapper -> legacy -> detector matrix
#   * tb_p2d_table_mutation.v    : all mapper table entries (eu/func/rs) flipped
#                                   one at a time, must be caught by detector
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="${P2D_MUT_TMP:-/tmp/opencode/p2d/tmut}"
mkdir -p "$TMP"
PMUT="$TMP/pmut.hex"
NPMUT=792

echo "== generate mutation vectors/artifacts =="
python3 "$ROOT/core/tb/run_p2d_payload_mutation_gen.py" "$PMUT" | tee "$TMP/pmutgen.log"
grep -q "P2D_PMUT_GEN rows=9 cases=792 nonread_bits=58" "$TMP/pmutgen.log"
python3 "$ROOT/core/tb/run_p2d_table_mutation_gen.py" "$TMP" | tee "$TMP/tmutgen.log"
grep -q "P2D_TMUT_GEN pipe=6 rows=58 mutants=174 vec=58" "$TMP/tmutgen.log"
grep -q "P2D_TMUT_GEN pipe=7 rows=84 mutants=252 vec=84" "$TMP/tmutgen.log"

echo "== compile mutation testbenches =="
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2d_det_mutation.vvp" \
  "$ROOT/core/tb/tb_p2d_det_mutation.v" \
  "$ROOT/core/rtl/ct_idu_uop_p6det.v" "$ROOT/core/rtl/ct_idu_uop_p7det.v" &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -DPMUT_N="$NPMUT" -DPMUT_FILE="\"$PMUT\"" \
  -o "$TMP/tb_p2d_payload_mutation.vvp" \
  "$ROOT/core/tb/tb_p2d_payload_mutation.v" \
  "$ROOT/core/rtl/ct_idu_uop_p6map.v" "$ROOT/core/rtl/ct_idu_uop_p7map.v" \
  "$ROOT/core/rtl/ct_idu_uop_p6det.v" "$ROOT/core/rtl/ct_idu_uop_p7det.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe6_decd.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe7_decd.v" &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_table_mut_p6.vvp" \
  "$ROOT/core/tb/tb_p2d_table_mutation.v" \
  "$TMP/ct_idu_uop_p6map_tmut.v" "$ROOT/core/rtl/ct_idu_uop_p6det.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe6_decd.v" &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" -DTMUT_P7 \
  -o "$TMP/tb_table_mut_p7.vvp" \
  "$ROOT/core/tb/tb_p2d_table_mutation.v" \
  "$TMP/ct_idu_uop_p7map_tmut.v" "$ROOT/core/rtl/ct_idu_uop_p7det.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe7_decd.v" &
wait
echo "compile complete"

rm -f "$TMP"/log_*.log
PIDS=()
vvp "$TMP/tb_p2d_det_mutation.vvp" > "$TMP/log_det.log" 2>&1 &
PIDS+=("$!")
vvp "$TMP/tb_p2d_payload_mutation.vvp" > "$TMP/log_payload.log" 2>&1 &
PIDS+=("$!")
vvp "$TMP/tb_table_mut_p6.vvp" > "$TMP/log_table_p6.log" 2>&1 &
PIDS+=("$!")
vvp "$TMP/tb_table_mut_p7.vvp" > "$TMP/log_table_p7.log" 2>&1 &
PIDS+=("$!")
FAIL=0
for p in "${PIDS[@]}"; do
  if ! wait "$p"; then FAIL=1; fi
done
if [ "$FAIL" != 0 ]; then
  echo "ERROR: at least one simulation exited non-zero"
  exit 1
fi

echo "== aggregate mutation results =="
python3 - "$TMP" <<'PY'
import os, re, sys
tmp = sys.argv[1]
fail = 0
def need(cond, msg):
    global fail
    print(("MUT OK   " if cond else "MUT FAIL ") + msg)
    if not cond:
        fail += 1

def parse_kv(line):
    return dict((k, int(v)) for k, v in re.findall(r"(\w+)=(-?\d+)", line))

det = open(os.path.join(tmp, "log_det.log")).read()
need("MUTATION RESULT PASS" in det, "det mutation RESULT PASS")
need("P2D_DET_MUTATION SUMMARY total=442 pass=442 fail=0" in det,
     "det mutation 442/442 (both pipes, all 53 bits uop+final, X, tv, flush, idle, reset)")

pay = open(os.path.join(tmp, "log_payload.log")).read()
need("MUTATION RESULT PASS" in pay, "payload mutation RESULT PASS")
mkv = {}
for line in pay.splitlines():
    if line.startswith("P2D_PMUT SUMMARY"):
        mkv = parse_kv(line)
need(mkv.get("cases", 0) == 792 and mkv.get("checks", 0) == 1584,
     "payload mutation cases=792 checks=1584")
for k in ("x", "safe", "nochange", "nodetect", "derr", "dcomp", "dtv"):
    need(mkv.get(k, 1) == 0, "payload mutation %s==0 (got %d)" % (k, mkv.get(k, 1)))

for pipe in (6, 7):
    t = open(os.path.join(tmp, "log_table_p%d.log" % pipe)).read()
    need(("P2D_TMUT_RESULT pipe=%d PASS" % pipe) in t,
         "table mutation pipe=%d RESULT PASS" % pipe)
    rows = 58 if pipe == 6 else 84
    need(("P2D_TMUT SUMMARY pipe=%d rows=%d cases=%d baselines_ok=%d mutants=%d caught=%d fail=0" %
          (pipe, rows, 4 * rows, rows, 3 * rows, 3 * rows)) in t.replace("\n", " "),
         "table mutation pipe=%d all %d entries (x3 fields) caught" % (pipe, 3 * rows))

print("P2D_MUTATION_RESULT %s" % ("PASS" if fail == 0 else "FAIL"))
sys.exit(0 if fail == 0 else 1)
PY

echo "== PASS: Pass 2d mutation matrix green =="
