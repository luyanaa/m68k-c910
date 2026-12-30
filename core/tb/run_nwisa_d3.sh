#!/usr/bin/env bash
# run_nwisa_d3.sh -- D3 decode-core RTL gate runner (additive, no D1 edits).
#
# Compiles core/rtl/ct_nwisa_decode_core.v with core/tb/tb_nwisa_decode_core.v
# (iverilog -g2001), emits RTL JSONL for the frozen DLC-01..23 matrix and the
# 368-case corpus, emits the matching golden JSONL with nwisa_golden_emit.py,
# and compares with nwisa_compare.py --stage decode (zero mismatch gate).
#
# Usage: TMPDIR=/home/yanlu/gentmp/tmp core/tb/run_nwisa_d3.sh
set -u

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
WORK="${TMPDIR:-/tmp/opencode}/nwisa_d3"
mkdir -p "$WORK"

echo "[d3] workdir: $WORK"
iverilog -g2001 -Icore/generated -o "$WORK/nwd3_tb.vvp" \
  core/rtl/ct_nwisa_decode_core.v core/tb/tb_nwisa_decode_core.v
rc_build=$?
echo "[d3] iverilog build rc=$rc_build"
if [ "$rc_build" -ne 0 ]; then
  echo "NWDEC_D3_RUNNER FINAL build_rc=$rc_build FAIL"
  exit 1
fi

rc_gold_m=0; rc_rtl_m=0; rc_cmp_m=0
rc_gold_c=0; rc_rtl_c=0; rc_cmp_c=0

python3 core/tb/nwisa_golden_emit.py \
  --input core/tb/nwisa_dlc_matrix.jsonl \
  --output "$WORK/dlc_matrix_golden.jsonl" --stage decode
rc_gold_m=$?
echo "[d3] golden_emit matrix rc=$rc_gold_m"

python3 core/tb/nwisa_d3_rtl_emit.py \
  --input core/tb/nwisa_dlc_matrix.jsonl \
  --output "$WORK/dlc_matrix_rtl.jsonl" --vvp "$WORK/nwd3_tb.vvp"
rc_rtl_m=$?
echo "[d3] rtl_emit matrix rc=$rc_rtl_m"

python3 core/tb/nwisa_compare.py \
  --golden "$WORK/dlc_matrix_golden.jsonl" \
  --rtl "$WORK/dlc_matrix_rtl.jsonl" --stage decode \
  --mismatch-out "$WORK/dlc_matrix_mismatch.jsonl" \
  --report "$WORK/dlc_matrix_report.md" | tee "$WORK/dlc_matrix_compare.log"
rc_cmp_m=${PIPESTATUS[0]}
echo "[d3] compare matrix rc=$rc_cmp_m"

python3 core/tb/nwisa_golden_emit.py \
  --input core/tb/nwisa_corpus.jsonl \
  --output "$WORK/corpus_golden.jsonl" --stage decode
rc_gold_c=$?
echo "[d3] golden_emit corpus rc=$rc_gold_c"

python3 core/tb/nwisa_d3_rtl_emit.py \
  --input core/tb/nwisa_corpus.jsonl \
  --output "$WORK/corpus_rtl.jsonl" --vvp "$WORK/nwd3_tb.vvp"
rc_rtl_c=$?
echo "[d3] rtl_emit corpus rc=$rc_rtl_c"

python3 core/tb/nwisa_compare.py \
  --golden "$WORK/corpus_golden.jsonl" \
  --rtl "$WORK/corpus_rtl.jsonl" --stage decode \
  --mismatch-out "$WORK/corpus_mismatch.jsonl" \
  --report "$WORK/corpus_report.md" | tee "$WORK/corpus_compare.log"
rc_cmp_c=${PIPESTATUS[0]}
echo "[d3] compare corpus rc=$rc_cmp_c"

if [ "$rc_gold_m" -ne 0 ] || [ "$rc_rtl_m" -ne 0 ] || [ "$rc_cmp_m" -ne 0 ] || \
   [ "$rc_gold_c" -ne 0 ] || [ "$rc_rtl_c" -ne 0 ] || [ "$rc_cmp_c" -ne 0 ]; then
  echo "NWDEC_D3_RUNNER FINAL matrix_rc=$rc_cmp_m corpus_rc=$rc_cmp_c FAIL"
  exit 1
fi
echo "NWDEC_D3_RUNNER FINAL matrix_rc=$rc_cmp_m corpus_rc=$rc_cmp_c PASS"
exit 0
