#!/usr/bin/env bash
# P3-D lane validation driver: Verilator lint (zero-warning, PC_W=40 and 64),
# iverilog compile + simulation of pcfifo / BJU arm / fault-token /
# BIQ-view-consumption TBs, golden comparison, and IU anchor/spec check.
# Usage: core/tb/run_nwisa_p3d.sh [workdir]
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="${1:-/tmp/opencode/p3d}"
TMPDIR="${TMPDIR:-/home/yanlu/gentmp/tmp}"
mkdir -p "$WORK" "$TMPDIR"
cd "$ROOT"

rc_total=0
echo "[P3D] workdir=$WORK"

echo "[P3D] 1) Verilator lint -Wall (new RTL modules; PC_W=40 and 64)"
verilator --lint-only -Wall --top-module ct_nwisa_bju_pcfifo \
  core/rtl/ct_nwisa_bju_pcfifo.v > "$WORK/lint_pcfifo_40.log" 2>&1
rc_l1=$?
verilator --lint-only -Wall -GPC_W=64 --top-module ct_nwisa_bju_pcfifo \
  core/rtl/ct_nwisa_bju_pcfifo.v > "$WORK/lint_pcfifo_64.log" 2>&1
rc_l2=$?
verilator --lint-only -Wall --top-module ct_nwisa_bju_arm \
  core/rtl/ct_nwisa_bju_tgt_pred.v core/rtl/ct_nwisa_bju_arm.v \
  > "$WORK/lint_arm_40.log" 2>&1
rc_l3=$?
verilator --lint-only -Wall -GPC_W=64 --top-module ct_nwisa_bju_arm \
  core/rtl/ct_nwisa_bju_tgt_pred.v core/rtl/ct_nwisa_bju_arm.v \
  > "$WORK/lint_arm_64.log" 2>&1
rc_l4=$?
echo "[P3D] lint pcfifo40=$rc_l1 pcfifo64=$rc_l2 arm40=$rc_l3 arm64=$rc_l4"
for f in lint_pcfifo_40 lint_pcfifo_64 lint_arm_40 lint_arm_64; do
  if [ -s "$WORK/$f.log" ]; then cat "$WORK/$f.log"; fi
done
if [ $rc_l1 -ne 0 ] || [ $rc_l2 -ne 0 ] || [ $rc_l3 -ne 0 ] || [ $rc_l4 -ne 0 ]; then
  rc_total=1
fi

echo "[P3D] 2) iverilog compile TBs"
iverilog -g2001 -o "$WORK/tb_p3d_pcfifo.vvp" \
  core/rtl/ct_nwisa_bju_pcfifo.v core/tb/tb_p3d_pcfifo.v \
  > "$WORK/iverilog_pcfifo.log" 2>&1
rc_c1=$?
iverilog -g2001 -o "$WORK/tb_p3d_bju_arm.vvp" \
  core/rtl/ct_nwisa_bju_tgt_pred.v core/rtl/ct_nwisa_bju_arm.v \
  core/tb/tb_p3d_bju_arm.v > "$WORK/iverilog_bju.log" 2>&1
rc_c2=$?
iverilog -g2001 -o "$WORK/tb_p3d_fault_token.vvp" \
  core/rtl/ct_nwisa_bju_tgt_pred.v core/rtl/ct_nwisa_bju_arm.v \
  core/tb/tb_p3d_fault_token.v > "$WORK/iverilog_fault.log" 2>&1
rc_c3=$?
iverilog -g2001 -o "$WORK/tb_p3d_biq_consume.vvp" \
  core/rtl/ct_nwisa_bju_pcfifo.v core/rtl/ct_nwisa_bju_tgt_pred.v \
  core/rtl/ct_nwisa_bju_arm.v core/tb/tb_p3d_biq_consume.v \
  > "$WORK/iverilog_biq.log" 2>&1
rc_c4=$?
echo "[P3D] compile pcfifo=$rc_c1 bju=$rc_c2 fault=$rc_c3 biq=$rc_c4"
for f in iverilog_pcfifo iverilog_bju iverilog_fault iverilog_biq; do
  if [ -s "$WORK/$f.log" ]; then cat "$WORK/$f.log"; fi
done
if [ $rc_c1 -ne 0 ] || [ $rc_c2 -ne 0 ] || [ $rc_c3 -ne 0 ] || [ $rc_c4 -ne 0 ]; then
  rc_total=1
fi

if [ $rc_c1 -eq 0 ]; then
  echo "[P3D] 3) pcfifo TB + golden compare"
  python3 core/tb/nwisa_p3d_pcfifo_check.py \
    --vvp "$WORK/tb_p3d_pcfifo.vvp" --workdir "$WORK" \
    | tee "$WORK/pcfifo_check.log"
  rc=${PIPESTATUS[0]}
  echo "[P3D] pcfifo check exit=$rc"
  [ $rc -ne 0 ] && rc_total=1
else
  echo "[P3D] pcfifo check skipped (compile failed)"
  rc_total=1
fi

if [ $rc_c2 -eq 0 ]; then
  echo "[P3D] 4) BJU arm target math TB + golden compare"
  python3 core/tb/nwisa_p3d_bju_check.py \
    --vvp "$WORK/tb_p3d_bju_arm.vvp" --workdir "$WORK" \
    | tee "$WORK/bju_check.log"
  rc=${PIPESTATUS[0]}
  echo "[P3D] bju check exit=$rc"
  [ $rc -ne 0 ] && rc_total=1
else
  echo "[P3D] bju check skipped (compile failed)"
  rc_total=1
fi

if [ $rc_c3 -eq 0 ]; then
  echo "[P3D] 5) fault token TB + golden compare"
  python3 core/tb/nwisa_p3d_fault_check.py \
    --vvp "$WORK/tb_p3d_fault_token.vvp" --workdir "$WORK" \
    | tee "$WORK/fault_check.log"
  rc=${PIPESTATUS[0]}
  echo "[P3D] fault check exit=$rc"
  [ $rc -ne 0 ] && rc_total=1
else
  echo "[P3D] fault check skipped (compile failed)"
  rc_total=1
fi

if [ $rc_c4 -eq 0 ]; then
  echo "[P3D] 6) BIQ-view consumption integration TB"
  vvp "$WORK/tb_p3d_biq_consume.vvp" > "$WORK/biq_consume.log" 2>&1
  rc_b=$?
  cat "$WORK/biq_consume.log"
  echo "[P3D] biq consume sim exit=$rc_b"
  if [ $rc_b -ne 0 ] || ! grep -q "NWDEC_P3D_BIQCONSUME FINAL .*errors=0" "$WORK/biq_consume.log"; then
    rc_total=1
  fi
else
  echo "[P3D] biq consume skipped (compile failed)"
  rc_total=1
fi

echo "[P3D] 7) IU anchor/spec + default-neutrality staging check"
python3 core/tb/nwisa_p3d_anchor_check.py | tee "$WORK/anchor_check.log"
rc=${PIPESTATUS[0]}
echo "[P3D] anchor check exit=$rc"
[ $rc -ne 0 ] && rc_total=1

echo "[P3D] run_nwisa_p3d overall exit=$rc_total"
exit $rc_total
