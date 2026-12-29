#!/usr/bin/env bash
# run_p2b_exhaustive.sh -- Pass 2b factorized exhaustive equivalence proof.
# Chain under test: opcode -> canonical adapter RTL (ct_idu_uop_rv64) ->
# P2BX payload -> generated mapper RTL (p0map/p1map), compared against the
# actual legacy ct_idu_rf_pipe0_decd / pipe1_decd RTL with consumer-live mask.
# Domains are sharded across parallel vvp processes (many cores) and logs are
# aggregated deterministically.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="${P2B_TMP:-/tmp/opencode/p2b}"
mkdir -p "$TMP"

echo "== static audit (layout / generated sources / legacy casez read-set) =="
python3 "$ROOT/core/generator/p2bmap_audit.py" | tee "$TMP/audit.log"
grep -q "P2B_AUDIT RESULT PASS" "$TMP/audit.log"

echo "== compile testbenches =="
COMMON_SRC="$ROOT/core/rtl/ct_idu_uop_rv64.v $ROOT/core/rtl/ct_idu_uop_p0map.v $ROOT/core/rtl/ct_idu_uop_p1map.v $ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe0_decd.v $ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe1_decd.v"
for tb in tb_p2b_compressed tb_p2b_control32 tb_p2b_imm32 tb_p2b_src1_sel0 tb_p2b_src1_sel1 tb_p2b_synth; do
  iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
    -o "$TMP/$tb.vvp" "$ROOT/core/tb/$tb.v" $COMMON_SRC &
done
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2b_invariance.vvp" "$ROOT/core/tb/tb_p2b_invariance.v" $COMMON_SRC &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2b_fuzz.vvp" "$ROOT/core/tb/tb_p2b_fuzz.v" \
  "$ROOT/core/rtl/ct_idu_uop_p0map.v" "$ROOT/core/rtl/ct_idu_uop_p1map.v" &
wait
echo "compile complete"

rm -f "$TMP"/log_*.log
PIDS=()
launch() { # name vvp args...
  local name="$1"; shift
  local vvp="$1"; shift
  vvp "$vvp" "$@" > "$TMP/log_${name}.log" 2>&1 &
  PIDS+=("$!")
}

# 1) all 2^16 compressed words (+q==3 zero-extended short-32) x expt0/1 p0,
#    x expt0 p1
launch compressed "$TMP/tb_p2b_compressed.vvp"
# 2) control32: W=2^16 (V 2^15 + op20) x p0 expt, p1 superset; 8 shards
for k in $(seq 0 7); do
  launch "control32_$k" "$TMP/tb_p2b_control32.vvp" +START=$((k*8192)) +COUNT=8192
done
# 3) imm32: V x op[24:20] = 2^20; 32 shards of 32768
for k in $(seq 0 31); do
  launch "imm32_$k" "$TMP/tb_p2b_imm32.vvp" +START=$((k*32768)) +COUNT=32768
done
# 4a) sel0: 2 opcodes x 2^20; 64 shards of 32768
for k in $(seq 0 63); do
  launch "sel0_$k" "$TMP/tb_p2b_src1_sel0.vvp" +START=$((k*32768)) +COUNT=32768
done
# 4b) sel1: 21 forms x 2^12 = 86016; 4 shards of 21504
for k in $(seq 0 3); do
  launch "sel1_$k" "$TMP/tb_p2b_src1_sel1.vvp" +START=$((k*21504)) +COUNT=21504
done
# 5/6) synthetic corpus, invariance fuzz, mapper universe fuzz
launch synth "$TMP/tb_p2b_synth.vvp"
launch invariance "$TMP/tb_p2b_invariance.vvp"
launch fuzz "$TMP/tb_p2b_fuzz.vvp"

FAIL=0
for p in "${PIDS[@]}"; do
  if ! wait "$p"; then FAIL=1; fi
done
if [ "$FAIL" != 0 ]; then
  echo "ERROR: at least one simulation exited non-zero"
  exit 1
fi

echo "== aggregate verification =="
python3 - "$TMP" <<'PY'
import glob, os, re, sys
tmp = sys.argv[1]
def logs(prefix):
    return sorted(glob.glob(os.path.join(tmp, "log_%s*.log" % prefix)))
def parse_summary(path, tag):
    txt = open(path).read()
    for line in txt.splitlines():
        if line.startswith(tag + " SUMMARY"):
            return dict((k, int(v)) for k, v in re.findall(r"(\w+)=(-?\d+)", line)), txt
    return None, txt
fail = 0
def need(cond, msg):
    global fail
    print(("AGG OK   " if cond else "AGG FAIL ") + msg)
    if not cond: fail += 1

# compressed
p, txt = parse_summary(logs("compressed")[0], "P2B_COMPRESSED")
need("P2B_COMPRESSED RESULT PASS" in txt, "compressed RESULT PASS")
need(p["p0_chk"] == 131072 and p["p1_chk"] == 65536,
     "compressed checks p0=%d p1=%d (expected 131072/65536)" % (p["p0_chk"], p["p1_chk"]))
need(p["p0_err_any"] + p["p1_err_any"] + p["p0_tv_mis"] + p["p1_tv_mis"] == 0,
     "compressed zero errors/tviol")

def agg(prefix, tag, total, expect_p0_cmp=True):
    files = logs(prefix)
    need(len(files) > 0, "%s logs present" % tag)
    sums = {}
    for f in files:
        p, txt = parse_summary(f, tag)
        if p is None:
            need(False, "%s missing SUMMARY in %s" % (tag, os.path.basename(f)))
            continue
        if (tag + " RESULT PASS") not in txt:
            need(False, "%s RESULT FAIL in %s" % (tag, os.path.basename(f)))
        for k, v in p.items():
            sums[k] = sums.get(k, 0) + v
    need(sums.get("count") == total, "%s total count=%s expected=%d" % (tag, sums.get("count"), total))
    need(sums.get("p0_chk", 0) == (2*total if "CONTROL" in tag else total),
         "%s p0_chk=%s" % (tag, sums.get("p0_chk")))
    need(sums.get("p1_chk", 0) == total, "%s p1_chk=%s" % (tag, sums.get("p1_chk")))
    zero_keys = [k for k in sums if k.startswith("p0_err") or k.startswith("p1_err") or
                 k in ("p0_tv_mis", "p1_tv_mis", "p0_safe", "p1_safe",
                       "p0_x_map", "p1_x_map", "p0_x_leg", "p1_x_leg")]
    need(all(sums.get(k, 0) == 0 for k in zero_keys),
         "%s zero error/tviol/safe/x counters" % tag)
    if expect_p0_cmp:
        need(sums.get("p0_cmp", 0) > 0, "%s p0_cmp=%s >0" % (tag, sums.get("p0_cmp")))
    print("AGG INFO %s shards=%d %s" % (tag, len(files), " ".join(
        "%s=%d" % (k, sums[k]) for k in sorted(sums) if not k.startswith(("p0_err","p1_err")))))
    return sums

agg("control32_", "P2B_CONTROL32", 65536)
agg("imm32_", "P2B_IMM32", 1048576)
agg("sel0_", "P2B_SRC1_SEL0", 2097152)
agg("sel1_", "P2B_SRC1_SEL1", 86016)

p, txt = parse_summary(logs("synth")[0], "P2B_SYNTH")
need("P2B_SYNTH RESULT PASS" in txt and p["synth"] > 0 and p["p0_err_any"] == 0 and p["p1_err_any"] == 0,
     "synth RESULT PASS synth=%s p1_live_mult=%s" % (p["synth"], p["p1_live_mult"]))
p, txt = parse_summary(logs("invariance")[0], "P2B_INVARIANCE")
need("P2B_INVARIANCE RESULT PASS" in txt and p["checks"] > 0,
     "invariance RESULT PASS checks=%s" % p["checks"])
p, txt = parse_summary(logs("fuzz")[0], "P2B_FUZZ")
need("P2B_FUZZ RESULT PASS" in txt and p["vectors"] > 0,
     "mapper fuzz RESULT PASS vectors=%s" % p["vectors"])
print("P2B_EXHAUSTIVE_RESULT %s" % ("PASS" if fail == 0 else "FAIL"))
sys.exit(0 if fail == 0 else 1)
PY

echo "== PASS: Pass 2b factorized exhaustive proof green =="
