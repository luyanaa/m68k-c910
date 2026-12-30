#!/usr/bin/env bash
# run_p2d_exhaustive.sh -- Pass 2d factorized exhaustive equivalence proof.
# Chain: canonical P2DX payload (golden adapter model uisa_fp_adapter.py) ->
# p6map/p7map vs actual legacy ct_idu_rf_pipe6_decd / pipe7_decd; p6det/p7det
# exercised on all live rows; plus shared-table invariance and mapper-universe
# fuzz. Domains frozen in INTEGRATION5-CONTRACT.md §6.1:
#   mandatory 868,352 vectors x 2 pipes = 1,736,704 pipe-row comparisons
#   (+ directed / accepted-divergence representative domains).
# Also emits the enumerated accepted-divergence row table (P2DDIV).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="${P2D_TMP:-/tmp/opencode/p2d}"
mkdir -p "$TMP"
VEC="$TMP/vectors.hex"
INV="$TMP/inv.hex"
SHARDS="${P2D_SHARDS:-32}"
N=878140
NINV=5670

echo "== generate factorized + invariance vectors =="
python3 "$ROOT/core/tb/run_p2d_gen.py" "$VEC" > "$TMP/gen.log"
grep -q "P2D_GEN TOTAL mandatory count=868352 expected=868352 OK" "$TMP/gen.log"
python3 "$ROOT/core/tb/run_p2d_invariance_gen.py" "$INV" > "$TMP/invgen.log"
cat "$TMP/invgen.log"
grep -q "P2D_INV_GEN rows=90 lines=5670 nonread_bits=58" "$TMP/invgen.log"

echo "== compile testbenches =="
COMMON_SRC="$ROOT/core/rtl/ct_idu_uop_p6map.v $ROOT/core/rtl/ct_idu_uop_p7map.v \
$ROOT/core/rtl/ct_idu_uop_p6det.v $ROOT/core/rtl/ct_idu_uop_p7det.v \
$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe6_decd.v \
$ROOT/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe7_decd.v"
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -DVEC_N="$N" -DVEC_FILE="\"$VEC\"" \
  -o "$TMP/tb_p2d_exhaustive.vvp" \
  "$ROOT/core/tb/tb_p2d_exhaustive.v" $COMMON_SRC &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -DINV_N="$NINV" -DINV_FILE="\"$INV\"" \
  -o "$TMP/tb_p2d_invariance.vvp" \
  "$ROOT/core/tb/tb_p2d_invariance.v" \
  "$ROOT/core/rtl/ct_idu_uop_p6map.v" "$ROOT/core/rtl/ct_idu_uop_p7map.v" &
iverilog -g2012 -I "$ROOT/core/generated" -I "$ROOT/core/tb" \
  -o "$TMP/tb_p2d_fuzz.vvp" \
  "$ROOT/core/tb/tb_p2d_fuzz.v" \
  "$ROOT/core/rtl/ct_idu_uop_p6map.v" "$ROOT/core/rtl/ct_idu_uop_p7map.v" &
wait
echo "compile complete"

rm -f "$TMP"/log_main_*.log "$TMP"/log_invariance.log "$TMP"/log_fuzz.log
PIDS=()
CHUNK=$(( (N + SHARDS - 1) / SHARDS ))
for k in $(seq 0 $((SHARDS - 1))); do
  START=$(( k * CHUNK ))
  if [ "$START" -ge "$N" ]; then continue; fi
  vvp "$TMP/tb_p2d_exhaustive.vvp" +START="$START" +COUNT="$CHUNK" \
    > "$TMP/log_main_${k}.log" 2>&1 &
  PIDS+=("$!")
done
vvp "$TMP/tb_p2d_invariance.vvp" > "$TMP/log_invariance.log" 2>&1 &
PIDS+=("$!")
vvp "$TMP/tb_p2d_fuzz.vvp" > "$TMP/log_fuzz.log" 2>&1 &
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
sys.path.insert(0, os.path.join(root, "core", "generator"))
sys.path.insert(0, os.path.join(root, "core", "tb"))
import uisa_fp_adapter as A
import run_p2d_gen as G

DOMS = {0: ("FP-ROW", 524288), 1: ("FP-RS2H", 65536),
        2: ("FP-CTX", 262144), 3: ("FMA-ROW", 16384)}
EXTRA_EXP = {4: 240, 5: 722, 6: 114, 7: 266, 8: 8192, 9: 254}
CLS_TEXT = {
    1: "dead_scalar_pipe6_dead",
    2: "dead_scalar_pipe7_dead",
    3: "illegal_ctx_fs0",
    4: "illegal_rm_funct3",
    5: "illegal_rs2_high",
    6: "illegal_fmt11",
    7: "illegal_pattern_unmatched",
    8: "illegal_other_class",
    9: "vector_dead_domain_vill0",
    10: "vector_dead_illegal_vill1",
    11: "illegal_frm_reserved",
    13: "dead_vector_table_row",
}
fail = 0
def need(cond, msg):
    global fail
    print(("AGG OK   " if cond else "AGG FAIL ") + msg)
    if not cond:
        fail += 1

def parse_kv(line):
    return dict((k, int(v)) for k, v in re.findall(r"(\w+)=(-?\d+)", line))

# generator checks
gen = open(os.path.join(tmp, "gen.log")).read()
need("P2D_GEN TOTAL mandatory count=868352 expected=868352 OK" in gen,
     "generator mandatory total count 868352")
for dom, (name, exp) in sorted(DOMS.items()):
    ok = re.search(r"P2D_GEN domain=%d name=%s count=%d expected=%d OK" %
                   (dom, name, exp, exp), gen) is not None
    need(ok, "generator domain=%d %s count=%d" % (dom, name, exp))
for dom, exp in sorted(EXTRA_EXP.items()):
    need(("P2D_GEN EXTRA domain=%d count=%d expected=%d OK" % (dom, exp, exp)) in gen,
         "generator extra domain=%d count=%d" % (dom, exp))
stream = {}
for line in gen.splitlines():
    if line.startswith("P2D_GEN STREAM"):
        kv = parse_kv(line)
        stream[(kv["pipe"], kv["dom"])] = kv

# gather main logs
summ = {6: {}, 7: {}}
doms = dict(((p, d), {"vec":0,"valid":0,"tv":0,"err":0,"tvmis":0,"safe":0})
            for p in (6, 7) for d in range(16))
rowhits = {6: {}, 7: {}}
det = {6: {}, 7: {}}
div_lines = []
main_logs = sorted(glob.glob(os.path.join(tmp, "log_main_*.log")))
need(len(main_logs) > 0, "main shard logs present")
for f in main_logs:
    txt = open(f).read()
    for line in txt.splitlines():
        if line.startswith("P2D_EXH SUMMARY"):
            kv = parse_kv(line)
            p = kv["pipe"]
            for k, v in kv.items():
                if k == "pipe":
                    continue
                summ[p][k] = summ[p].get(k, 0) + v
        elif line.startswith("P2D_EXH DOM"):
            kv = parse_kv(line)
            p = kv["pipe"]
            d = kv["dom"]
            for k in ("vec", "valid", "tv", "err", "tvmis", "safe"):
                doms[(p, d)][k] += kv[k]
        elif line.startswith("P2D_EXH ROWHIT"):
            m = re.search(r"pipe=(\d+) key=([0-9a-fA-F]+) hits=(\d+)", line)
            p = int(m.group(1)); key = int(m.group(2), 16); hits = int(m.group(3))
            rowhits[p][key] = rowhits[p].get(key, 0) + hits
        elif line.startswith("UISA_P2DDET FINAL"):
            kv = parse_kv(line)
            p = kv["pipe"]
            for k, v in kv.items():
                if k == "pipe":
                    continue
                det[p][k] = det[p].get(k, 0) + v
        elif line.startswith("P2DDIV "):
            div_lines.append(line)

for p in (6, 7):
    for d in range(10):
        s = doms[(p, d)]
        st = stream[(p, d)]
        need(s["vec"] == st["vec"], "pipe%d dom%d vec=%d expected=%d" %
             (p, d, s["vec"], st["vec"]))
        need(s["valid"] == st["valid"], "pipe%d dom%d valid=%d expected=%d" %
             (p, d, s["valid"], st["valid"]))
        need(s["tv"] == st["tv"], "pipe%d dom%d tv=%d expected=%d" %
             (p, d, s["tv"], st["tv"]))
        need(s["err"] == 0, "pipe%d dom%d zero field mismatches (%d)" %
             (p, d, s["err"]))
        need(s["tvmis"] == 0, "pipe%d dom%d zero type_viol mismatches (%d)" %
             (p, d, s["tvmis"]))
        need(s["safe"] == 0, "pipe%d dom%d zero safe-zero violations (%d)" %
             (p, d, s["safe"]))
        need(s["valid"] + s["tv"] == s["vec"],
             "pipe%d dom%d valid+tv==vec" % (p, d))

mand_per_pipe = sum(doms[(p, d)]["vec"] for p in (6, 7) for d in (0, 1, 2, 3)) // 2
need(mand_per_pipe == 868352, "mandatory per-pipe comparisons=%d expected=868352" %
     mand_per_pipe)
need(2 * mand_per_pipe == 1736704,
     "mandatory two-pipe comparisons=%d expected=1,736,704" % (2 * mand_per_pipe))

for p in (6, 7):
    for k in ("vec", "valid", "tv", "tvmis", "err", "xmap", "xleg", "safe"):
        v = summ[p].get(k, 0)
        print("AGG INFO pipe=%d %s=%d" % (p, k, v))
    need(summ[p].get("vec", 0) == 878140, "pipe%d summary vec=878140" % p)
    need(summ[p].get("tvmis", 1) == 0, "pipe%d summary tvmis=0" % p)
    need(summ[p].get("err", 1) == 0, "pipe%d summary err=0" % p)
    need(summ[p].get("xmap", 1) == 0, "pipe%d summary xmap=0" % p)
    need(summ[p].get("xleg", 1) == 0, "pipe%d summary xleg=0" % p)
    need(summ[p].get("safe", 1) == 0, "pipe%d summary safe=0" % p)
    need(summ[p].get("valid", 0) == sum(doms[(p, d)]["valid"] for d in range(10)),
         "pipe%d summary valid=sum(dom valid)" % p)
    need(summ[p].get("tv", 0) == sum(doms[(p, d)]["tv"] for d in range(10)),
         "pipe%d summary tv=sum(dom tv)" % p)

# live-row coverage set equals adapter live table
for p, table in ((6, A.P6_LEGACY_TABLE), (7, A.P7_LEGACY_TABLE)):
    exp_keys = set((A.FP_FN_VALUE[f] << 4) | A.FP_OS_VALUE[o]
                   for f, o in table)
    got = set(k for k, h in rowhits[p].items() if h > 0)
    need(got == exp_keys, "pipe%d live row coverage keys=%d matches table=%d" %
         (p, len(got), len(exp_keys)))
    need(all(rowhits[p][k] > 0 for k in exp_keys),
         "pipe%d every live row hit >0" % p)
    print("AGG INFO rowcover pipe=%d distinct=%d hits_total=%d" %
          (p, len(got), sum(rowhits[p][k] for k in exp_keys)))

# detector clean-run checks
for p in (6, 7):
    vtot = sum(doms[(p, d)]["valid"] for d in range(10))
    need(det[p].get("compares", 0) == vtot,
         "p%d det compares=%d matches valid rows=%d (all domains)" %
         (p, det[p].get("compares", 0), vtot))
    need(det[p].get("errors", 1) == 0, "p%d det errors=0" % p)
    need(det[p].get("type_viol", 1) == 0, "p%d det type_viol=0 (live rows only)" % p)
    print("AGG INFO det pipe=%d compares=%d errors=%d type_viol=%d" %
          (p, det[p].get("compares", 0), det[p].get("errors", 0),
           det[p].get("type_viol", 0)))

# ---- invariance evidence ----
inv = open(os.path.join(tmp, "log_invariance.log")).read()
need("P2D_INVARIANCE RESULT PASS" in inv, "invariance RESULT PASS")
mkv = {}
for line in inv.splitlines():
    if line.startswith("P2D_INV SUMMARY"):
        mkv = parse_kv(line)
need(mkv.get("lines", 0) == 5670, "invariance lines=%d expected=5670" % mkv.get("lines", 0))
need(mkv.get("checks", 0) == 11340, "invariance checks=%d expected=11340" % mkv.get("checks", 0))
for k in ("viol6", "viol7", "x6", "x7", "tvmis6", "tvmis7"):
    need(mkv.get(k, 1) == 0, "invariance %s==0 (got %d)" % (k, mkv.get(k, 1)))
print("AGG INFO invariance " + " ".join("%s=%d" % (k, mkv[k]) for k in sorted(mkv)))

# ---- fuzz evidence ----
fuz = open(os.path.join(tmp, "log_fuzz.log")).read()
need("P2D_FUZZ RESULT PASS" in fuz, "fuzz RESULT PASS")
fkv = {}
frh = {6: 0, 7: 0}
fkeys = {6: set(), 7: set()}
for line in fuz.splitlines():
    if line.startswith("P2D_FUZZ SUMMARY"):
        fkv = parse_kv(line)
    elif line.startswith("P2D_FUZZ ROWHIT"):
        m = re.search(r"pipe=(\d+) key=([0-9a-fA-F]+) hits=(\d+)", line)
        p = int(m.group(1)); key = int(m.group(2), 16); hits = int(m.group(3))
        if hits > 0:
            frh[p] += 1
            fkeys[p].add(key)
need(fkv.get("payloads", 0) == 163840, "fuzz payloads=163840 (got %d)" % fkv.get("payloads", 0))
need(fkv.get("checks", 0) == 1310720, "fuzz checks=1310720 (got %d)" % fkv.get("checks", 0))
for k in ("x", "tvmis", "safe", "silent", "vsew_mis"):
    need(fkv.get(k, 1) == 0, "fuzz %s==0 (got %d)" % (k, fkv.get(k, 1)))
for p, table in ((6, A.P6_LEGACY_TABLE), (7, A.P7_LEGACY_TABLE)):
    exp_keys = set((A.FP_FN_VALUE[f] << 4) | A.FP_OS_VALUE[o]
                   for f, o in table)
    need(fkeys[p] == exp_keys, "fuzz pipe%d live key coverage distinct=%d matches table=%d" %
         (p, len(fkeys[p]), len(exp_keys)))
print("AGG INFO fuzz " + " ".join("%s=%d" % (k, fkv[k]) for k in sorted(fkv)))

# ---- P2DDIV accepted-divergence row table ----
vecmeta = {}
for path, p7 in ((G.DEC6, 0), (G.DEC7, 1)):
    for r in G._vec_table_ops(path, p7):
        vecmeta[(p7, r["line"])] = r

div_path = os.path.join(tmp, "divergence_rows.txt")
cls_counts = {}
dom_counts = {}
bad_rows = 0
with open(div_path, "w") as fo:
    fo.write("# P2D accepted-divergence row table (enumerated, INTEGRATION5 §2.5)\n")
    fo.write("# Generated by core/tb/run_p2d_exhaustive.sh from P2DDIV lines.\n")
    fo.write("# Columns: class | opcode/context | legacy_pipe6 | legacy_pipe7 | canonical(adapter) | mapper_p6 | mapper_p7 | divergence_kind | aux\n")
    fo.write("# canonical = oc/fn/osz from P2DX payload (full payload p2dx); legacy/mapper = 53-bit packed 8-field bus\n")
    fo.write("# (LSB first: eu_sel[11:0] func[19:0] imm0[2:0] inst_type[5:0] oper_size[2:0] ready_stage[2:0] vimm[4:0] vm_bit[0])\n")
    fo.write("# class ids: " + ", ".join("%d=%s" % (k, CLS_TEXT[k]) for k in sorted(CLS_TEXT)) + "\n")
    fo.write("# map rows: cls 1 -> pipe6 type_viol+safe-zero, pipe7 live; cls 2 -> pipe7 type_viol+safe-zero, pipe6 live;\n")
    fo.write("#           other cls -> both pipes type_viol+safe-zero (non-live canonical FP / illegal / VECTOR / dead vec row).\n")
    for line in div_lines:
        kv = dict(re.findall(r"(\w+)=(\S+)", line))
        dom = int(kv["dom"]); cls = int(kv["cls"])
        cls_counts[cls] = cls_counts.get(cls, 0) + 1
        dom_counts[dom] = dom_counts.get(dom, 0) + 1
        map6 = int(kv["map6"], 16); map7 = int(kv["map7"], 16)
        leg6 = int(kv["leg6"], 16); leg7 = int(kv["leg7"], 16)
        tv6 = int(kv["tv6"]); tv7 = int(kv["tv7"])
        aux = int(kv["aux"], 16)
        if cls == 1:
            ok = (tv6 == 1 and map6 == 0 and tv7 == 0 and map7 == leg7)
        elif cls == 2:
            ok = (tv7 == 1 and map7 == 0 and tv6 == 0 and map6 == leg6)
        else:
            ok = (tv6 == 1 and map6 == 0 and tv7 == 1 and map7 == 0)
        if not ok:
            bad_rows += 1
        auxinfo = ""
        if dom == 9:
            p7 = (aux >> 15) & 1
            ln = aux & 0x7FF
            r = vecmeta.get((p7, ln))
            if r is not None:
                auxinfo = "pipe%d:L%d:pat=%s:comment=%s" % (
                    7 if p7 else 6, ln, r["pat"], r["comment"].replace(" ", "_"))
        canon = "oc=%s fn=%s osz=%s p2dx=%s" % (kv["oc"], kv["fn"], kv["osz"], kv["p2dx"])
        ctx = "fs=%s frm=%s vill=%s cskyee=%s vsew=%s" % (
            kv["fs"], kv["frm"], kv["vill"], kv["cskyee"], kv["vsew"])
        opctx = "op=%s %s" % (kv["op"], ctx)
        kind = CLS_TEXT.get(cls, "unknown_%d" % cls)
        fo.write("%s | %s | %s | %s | %s | %s | %s | %s | %s\n" %
                 (kind, opctx, kv["leg6"], kv["leg7"], canon,
                  kv["map6"], kv["map7"], kind, auxinfo))
        # keep raw P2DDIV-like evidence in an extra trailer? no; all fields above
need(bad_rows == 0, "P2DDIV row disposition check failures=%d" % bad_rows)
need(dom_counts.get(6, 0) == 114, "P2DDIV dead-scalar rows=%d expected=114" % dom_counts.get(6, 0))
need(dom_counts.get(7, 0) == 266, "P2DDIV illegal-boundary rows=%d expected=266" % dom_counts.get(7, 0))
need(dom_counts.get(8, 0) == 8192, "P2DDIV vector-scan rows=%d expected=8192" % dom_counts.get(8, 0))
need(dom_counts.get(9, 0) == 254, "P2DDIV dead-vector-table rows=%d expected=254" % dom_counts.get(9, 0))
need(dom_counts.get(5, 0) > 0, "P2DDIV directed divergence rows=%d >0" % dom_counts.get(5, 0))
for cls in sorted(cls_counts):
    print("AGG INFO divcls class=%d name=%s rows=%d" %
          (cls, CLS_TEXT.get(cls, "?"), cls_counts[cls]))
print("AGG INFO divdom " + " ".join("dom%d=%d" % (d, dom_counts.get(d, 0))
                                   for d in sorted(dom_counts)))
print("AGG INFO divergence table -> %s rows=%d" % (div_path, len(div_lines)))

print("P2D_EXHAUSTIVE_RESULT %s" % ("PASS" if fail == 0 else "FAIL"))
sys.exit(0 if fail == 0 else 1)
PY

echo "== PASS: Pass 2d factorized exhaustive proof green =="
