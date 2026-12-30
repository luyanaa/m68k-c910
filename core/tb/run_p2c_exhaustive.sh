#!/usr/bin/env bash
# run_p2c_exhaustive.sh -- Pass 2c factorized exhaustive equivalence proof.
# Chain: opcode/context -> canonical adapter RTL (ct_idu_uop_rv64) -> P2CX ->
# p3map/p4map, compared against legacy ct_idu_rf_pipe3_decd / pipe4_decd using
# the shared checker table (core/tb/p2c_checks.vh); p3det/p4det exercised on
# reachable rows. Domains/counts frozen in INTEGRATION4-CONTRACT.md §6:
# pipe3 200,320 + pipe4 289,848 = 490,168 comparisons.
# Also emits the enumerated accepted-divergence row table.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="${P2C_TMP:-/tmp/opencode/p2c}"
mkdir -p "$TMP"
VEC="$TMP/vectors.hex"
VECX="$TMP/extra_div_vectors.hex"
N=490168
NX=16384
SHARDS="${P2C_SHARDS:-32}"
XSHARDS="${P2C_XSHARDS:-4}"

echo "== generate factorized vectors =="
python3 "$ROOT/core/tb/run_p2c_gen.py" "$VEC" "$VECX" | tee "$TMP/gen.log"
grep -q "P2C_GEN TOTAL count=490168 expected=490168 OK" "$TMP/gen.log"
grep -q "P2C_GEN EXTRA name=cskyee0_cache count=16384 expected=16384 OK" "$TMP/gen.log"

echo "== compile testbenches =="
COMMON_SRC="$ROOT/core/rtl/ct_idu_uop_rv64.v \
$ROOT/core/rtl/ct_idu_uop_p3map.v $ROOT/core/rtl/ct_idu_uop_p4map.v \
$ROOT/core/rtl/ct_idu_uop_p3det.v $ROOT/core/rtl/ct_idu_uop_p4det.v \
$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe3_decd.v \
$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe4_decd.v"
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -DVEC_N="$N" -DVEC_FILE="\"$VEC\"" \
  -o "$TMP/tb_p2c_exhaustive.vvp" \
  "$ROOT/core/tb/tb_p2c_exhaustive.v" $COMMON_SRC &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -DVEC_N="$NX" -DVEC_FILE="\"$VECX\"" \
  -o "$TMP/tb_p2c_extra.vvp" \
  "$ROOT/core/tb/tb_p2c_exhaustive.v" $COMMON_SRC &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2c_invariance.vvp" \
  "$ROOT/core/tb/tb_p2c_invariance.v" \
  "$ROOT/core/rtl/ct_idu_uop_rv64.v" \
  "$ROOT/core/rtl/ct_idu_uop_p3map.v" "$ROOT/core/rtl/ct_idu_uop_p4map.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe3_decd.v" \
  "$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe4_decd.v" &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2c_fuzz.vvp" \
  "$ROOT/core/tb/tb_p2c_fuzz.v" \
  "$ROOT/core/rtl/ct_idu_uop_p3map.v" "$ROOT/core/rtl/ct_idu_uop_p4map.v" &
wait
echo "compile complete"

rm -f "$TMP"/log_main_*.log "$TMP"/log_extra_*.log
rm -f "$TMP"/log_invariance.log "$TMP"/log_fuzz.log
PIDS=()
CHUNK=$(( (N + SHARDS - 1) / SHARDS ))
for k in $(seq 0 $((SHARDS - 1))); do
  START=$(( k * CHUNK ))
  if [ "$START" -ge "$N" ]; then continue; fi
  vvp "$TMP/tb_p2c_exhaustive.vvp" +START="$START" +COUNT="$CHUNK" \
    > "$TMP/log_main_${k}.log" 2>&1 &
  PIDS+=("$!")
done
XCHUNK=$(( (NX + XSHARDS - 1) / XSHARDS ))
for k in $(seq 0 $((XSHARDS - 1))); do
  XSTART=$(( k * XCHUNK ))
  if [ "$XSTART" -ge "$NX" ]; then continue; fi
  vvp "$TMP/tb_p2c_extra.vvp" +START="$XSTART" +COUNT="$XCHUNK" \
    > "$TMP/log_extra_${k}.log" 2>&1 &
  PIDS+=("$!")
done
vvp "$TMP/tb_p2c_invariance.vvp" > "$TMP/log_invariance.log" 2>&1 &
PIDS+=("$!")
vvp "$TMP/tb_p2c_fuzz.vvp" > "$TMP/log_fuzz.log" 2>&1 &
PIDS+=("$!")

FAIL=0
for p in "${PIDS[@]}"; do
  if ! wait "$p"; then FAIL=1; fi
done
if [ "$FAIL" != 0 ]; then
  echo "ERROR: at least one simulation exited non-zero"
  tail -20 "$TMP"/log_main_*.log 2>/dev/null || true
  exit 1
fi

echo "== aggregate verification =="
python3 - "$TMP" "$ROOT" <<'PY'
import glob, os, re, sys
tmp = sys.argv[1]
root = sys.argv[2]
EXPECT = {0: ("P3-C", 98304), 1: ("P3-L", 32768), 2: ("P3-FP", 65536),
          3: ("P3-IDX", 1024), 4: ("P3-AMO", 2560), 5: ("P3-OTHER", 128),
          6: ("P4-C", 98304), 7: ("P4-ST", 32768), 8: ("P4-FPST", 65536),
          9: ("P4-IDX", 1024), 10: ("P4-AMO", 1280), 11: ("P4-FENCE", 65648),
          12: ("P4-CACHE", 16448), 13: ("P4-SFENCE", 8200),
          14: ("P4-OTHER", 128), 15: ("P4-SC", 512)}
fail = 0
def need(cond, msg):
    global fail
    print(("AGG OK   " if cond else "AGG FAIL ") + msg)
    if not cond:
        fail += 1

def parse_kv(line):
    return dict((k, int(v)) for k, v in re.findall(r"(\w+)=(-?\d+)", line))

main_logs = sorted(glob.glob(os.path.join(tmp, "log_main_*.log")))
extra_logs = sorted(glob.glob(os.path.join(tmp, "log_extra_*.log")))
need(len(main_logs) > 0, "main logs present")
need(len(extra_logs) > 0, "extra logs present")

# generator checks
gen = open(os.path.join(tmp, "gen.log")).read()
need("P2C_GEN TOTAL count=490168 expected=490168 OK" in gen, "generator total count 490168")
for dom, (name, exp) in sorted(EXPECT.items()):
    ok = re.search(r"P2C_GEN domain=%d name=%s count=%d expected=%d OK" %
                   (dom, name, exp, exp), gen) is not None
    need(ok, "generator domain=%d %s count=%d" % (dom, name, exp))

def collect(logs, tag):
    agg = {}
    doms = dict((d, {"vec":0,"valid":0,"tv":0,"err":0}) for d in range(16))
    det = {3: {"compares":0,"errors":0,"type_viol":0,"masked":0},
           4: {"compares":0,"errors":0,"type_viol":0,"masked":0}}
    div_lines = []
    for f in logs:
        txt = open(f).read()
        for line in txt.splitlines():
            if line.startswith("P2C_EXH SUMMARY"):
                kv = parse_kv(line)
                pipe = str(kv["pipe"])
                for k, v in kv.items():
                    if k == "pipe":
                        continue
                    key = (pipe, k)
                    agg[key] = agg.get(key, 0) + v
            elif line.startswith("P2C_EXH DOM"):
                kv = parse_kv(line)
                d = kv["dom"]
                for k in ("vec", "valid", "tv", "err"):
                    doms[d][k] += kv[k]
            elif line.startswith("UISA_P2CDET FINAL"):
                kv = parse_kv(line)
                pipe = kv["pipe"]
                for k, v in kv.items():
                    if k == "pipe":
                        continue
                    det[pipe][k] += v
            elif line.startswith("P2CDIV "):
                div_lines.append(line)
    return agg, doms, det, div_lines

agg, doms, det, div_lines = collect(main_logs, "main")
for d, (name, exp) in sorted(EXPECT.items()):
    need(doms[d]["vec"] == exp, "domain %d %s vec=%d expected=%d" %
         (d, name, doms[d]["vec"], exp))
    need(doms[d]["valid"] + doms[d]["tv"] == doms[d]["vec"],
         "domain %d %s valid+tv==vec (%d+%d==%d)" %
         (d, name, doms[d]["valid"], doms[d]["tv"], doms[d]["vec"]))
    need(doms[d]["err"] == 0, "domain %d %s zero field mismatches (%d)" %
         (d, name, doms[d]["err"]))

tot3 = sum(agg.get(("3", k), 0) for k in ("vec",))
tot4 = sum(agg.get(("4", k), 0) for k in ("vec",))
need(tot3 == 200320, "pipe3 total vec=%d expected=200320" % tot3)
need(tot4 == 289848, "pipe4 total vec=%d expected=289848" % tot4)
need(tot3 + tot4 == 490168, "grand total vec=%d expected=490168" % (tot3 + tot4))

for pipe, keys in ((3, ("vec","valid","tv","tvmis","err","xmap","xleg","safe","div")),
                   (4, ("vec","valid","tv","tvmis","err","xmap","xleg","safe","div","sc_rows","sc_zero"))):
    for k in keys:
        v = agg.get((str(pipe), k), 0)
        if k in ("vec", "valid", "tv", "div", "sc_rows"):
            print("AGG INFO pipe=%d %s=%d" % (pipe, k, v))
        else:
            need(v == 0, "pipe%d %s==0 (got %d)" % (pipe, k, v))
    need(agg.get((str(pipe), "valid"), 0) + agg.get((str(pipe), "tv"), 0) ==
         agg.get((str(pipe), "vec"), 0),
         "pipe%d valid+tv==vec" % pipe)

# detector clean-run verification (reachable rows only)
need(det[3]["compares"] == agg.get(("3", "valid"), 0), "p3det compares=%d matches valid rows=%d" % (det[3]["compares"], agg.get(("3", "valid"), 0)))
need(det[3]["errors"] == 0, "p3det errors=%d" % det[3]["errors"])
need(det[3]["type_viol"] == 0, "p3det type_viol=%d (reachable rows only)" % det[3]["type_viol"])
need(det[3]["masked"] == 0, "p3det masked=%d" % det[3]["masked"])
need(det[4]["compares"] == agg.get(("4", "valid"), 0), "p4det compares=%d matches valid rows=%d" % (det[4]["compares"], agg.get(("4", "valid"), 0)))
need(det[4]["errors"] == 0, "p4det errors=%d" % det[4]["errors"])
need(det[4]["type_viol"] == 0, "p4det type_viol=%d (reachable rows only)" % det[4]["type_viol"])
need(det[4]["masked"] == 3 * agg.get(("4", "sc_rows"), 0),
     "p4det masked=%d == 3*sc_rows=%d" % (det[4]["masked"], 3 * agg.get(("4", "sc_rows"), 0)))
need(agg.get(("4", "sc_rows"), 0) == 528,
     "pipe4 SC rows=%d expected=528" % agg.get(("4", "sc_rows"), 0))
print("AGG INFO det3 " + " ".join("%s=%d" % (k, det[3][k]) for k in sorted(det[3])))
print("AGG INFO det4 " + " ".join("%s=%d" % (k, det[4][k]) for k in sorted(det[4])))

# extra divergence-only cskyee=0 cache/sync scan
xagg, xdoms, xdet, xdiv = collect(extra_logs, "extra")
need(xagg.get(("4", "vec"), 0) == 16384, "extra vec=%d expected=16384" % xagg.get(("4", "vec"), 0))
for k in ("tvmis", "err", "xmap", "xleg", "safe", "sc_zero"):
    need(xagg.get(("4", k), 0) == 0, "extra pipe4 %s==0 (got %d)" % (k, xagg.get(("4", k), 0)))
need(xdet[4]["errors"] == 0, "extra p4det errors=%d" % xdet[4]["errors"])
print("AGG INFO extra div_rows=%d valid=%d tv=%d" %
      (xagg.get(("4", "div"), 0), xagg.get(("4", "valid"), 0), xagg.get(("4", "tv"), 0)))

# invariance / read-set evidence
inv = open(os.path.join(tmp, "log_invariance.log")).read()
need("P2C_INVARIANCE RESULT PASS" in inv, "invariance RESULT PASS")
mkv = {}
for line in inv.splitlines():
    if line.startswith("P2C_INVARIANCE SUMMARY"):
        mkv = parse_kv(line)
need(mkv.get("leg_viol", 1) == 0 and mkv.get("map_viol", 1) == 0,
     "invariance leg_viol=%d map_viol=%d" % (mkv.get("leg_viol", 1), mkv.get("map_viol", 1)))
need(mkv.get("checks", 0) > 0, "invariance checks=%d > 0" % mkv.get("checks", 0))
print("AGG INFO invariance " + " ".join("%s=%d" % (k, mkv[k]) for k in sorted(mkv)))

fuz = open(os.path.join(tmp, "log_fuzz.log")).read()
need("P2C_FUZZ RESULT PASS" in fuz, "fuzz RESULT PASS")
fkv = {}
for line in fuz.splitlines():
    if line.startswith("P2C_FUZZ SUMMARY"):
        fkv = parse_kv(line)
need(fkv.get("checks", 0) >= 1000000 and fkv.get("checks", 0) <= 2000000,
     "fuzz checks=%d in 1..2M" % fkv.get("checks", 0))
for k in ("x", "safe", "tvmis", "silent", "sc_zero", "cp0_leak"):
    need(fkv.get(k, 1) == 0, "fuzz %s==0 (got %d)" % (k, fkv.get(k, 1)))
print("AGG INFO fuzz " + " ".join("%s=%d" % (k, fkv[k]) for k in sorted(fkv)))

# write enumerated accepted-divergence row table
div_path = os.path.join(tmp, "divergence_rows.txt")
with open(div_path, "w") as fo:
    fo.write("# P2C accepted-divergence row table (enumerated, INTEGRATION4 §4-5)\n")
    fo.write("# Generated by core/tb/run_p2c_exhaustive.sh from P2CDIV lines.\n")
    fo.write("# map fields are all-zero (type_viol + safe zero).\n")
    fo.write("# P3 packed bits: atomic[0] sign_extend[1] inst_type[3:2] inst_size[5:4] inst_fls[6] lsfifo[7] off_0_extend[8] inst_ldr[9] offset[21:10] offset_plus[34:22] shift[38:35]\n")
    fo.write("# P4 packed bits: atomic[0] st[1] inst_type[3:2] inst_size[5:4] fence_mode[9:6] icc[10] inst_flush[11] inst_mode[13:12] inst_share[14] mmu_req[15] inst_fls[16] inst_str[17] lsfifo[18] off_0_extend[19] offset[31:20] offset_plus[44:32] shift[48:45] sync_fence[49]\n")
    for line in div_lines + xdiv:
        fo.write(line + "\n")
need(len(div_lines) == agg.get(("3", "div"), 0) + agg.get(("4", "div"), 0),
     "main divergence rows=%d == p3+p4 div=%d" %
     (len(div_lines), agg.get(("3", "div"), 0) + agg.get(("4", "div"), 0)))
need(len(xdiv) == xagg.get(("4", "div"), 0),
     "extra divergence rows=%d == extra div=%d" % (len(xdiv), xagg.get(("4", "div"), 0)))

# per-family divergence summary (row-level table remains the attachment)
fam = {}
for line in div_lines + xdiv:
    kv = dict(re.findall(r"(\w+)=(\S+)", line))
    key = (kv.get("pipe"), kv.get("dom"), kv.get("oc"), kv.get("leg_def"))
    fam[key] = fam.get(key, 0) + 1
print("AGG INFO divergence rows total=%d" % (len(div_lines) + len(xdiv)))
for k in sorted(fam):
    print("AGG INFO divfam pipe=%s dom=%s oc=%s leg_def=%s rows=%d" %
          (k[0], k[1], k[2], k[3], fam[k]))
print("AGG INFO divergence table -> %s" % div_path)
print("P2C_EXHAUSTIVE_RESULT %s" % ("PASS" if fail == 0 else "FAIL"))
sys.exit(0 if fail == 0 else 1)
PY

echo "== PASS: Pass 2c factorized exhaustive proof green =="
