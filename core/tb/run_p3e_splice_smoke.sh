#!/usr/bin/env bash
# P3-E real-splice metadata smoke driver.
# Usage: core/tb/run_p3e_splice_smoke.sh [workdir]
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
WORK="${1:-/tmp/opencode/p3e_smoke}"
TMPDIR="${TMPDIR:-/home/yanlu/gentmp/tmp}"
export TMPDIR
mkdir -p "$WORK" "$TMPDIR"
V="C910_RTL_FACTORY/gen_rtl"
rc_total=0
echo "[p3e-smoke] workdir=$WORK"

echo "[p3e-smoke] 1) generate program + golden"
python3 core/tb/p3e_splice_smoke_gen.py --outdir "$WORK" || exit 1

echo "[p3e-smoke] 2) compile integration TB (iverilog, NWISA defines)"
iverilog -g2001 -DNWISA_FRONTEND -DUISA_NWISA_PROFILE \
  -Icore/generated -Icore/tb -I"$WORK" -o "$WORK/tb_p3e_splice_smoke.vvp" \
  core/rtl/ct_nwisa_ifu_tap.v core/rtl/ct_nwisa_fmt_lut.v \
  core/rtl/ct_nwisa_fab.v core/rtl/ct_nwisa_bundle_framer.v \
  core/rtl/ct_nwisa_bfi_wrap.v core/rtl/ct_nwisa_redirect_adapter.v \
  core/rtl/ct_nwisa_decode_core.v core/rtl/ct_nwisa_uop_map.v \
  core/rtl/ct_nwisa_uop_emit.v core/rtl/ct_nwisa_mmt.v \
  core/rtl/ct_nwisa_pcf_create_adapter.v core/rtl/ct_nwisa_biq_view.v \
  core/rtl/ct_nwisa_sideband.v core/rtl/ct_nwisa_rob_meta.v \
  core/rtl/ct_nwisa_rob_pc.v core/rtl/ct_nwisa_bju_pcfifo.v \
  core/rtl/ct_nwisa_bju_arm.v core/rtl/ct_nwisa_bju_tgt_pred.v \
  "$V/idu/rtl/ct_idu_id_dp.v" "$V/idu/rtl/ct_idu_id_decd.v" \
  "$V/idu/rtl/ct_idu_id_decd_special.v" \
  "$V/idu/rtl/ct_idu_id_split_long.v" "$V/idu/rtl/ct_idu_id_split_short.v" \
  "$V/idu/rtl/ct_idu_ir_dp.v" "$V/idu/rtl/ct_idu_ir_decd.v" \
  "$V/idu/rtl/ct_idu_is_pipe_entry.v" \
  "$V/idu/rtl/ct_idu_dep_reg_entry.v" \
  "$V/idu/rtl/ct_idu_dep_reg_src2_entry.v" \
  "$V/idu/rtl/ct_idu_dep_vreg_entry.v" \
  "$V/idu/rtl/ct_idu_dep_vreg_srcv2_entry.v" \
  "$V/clk/rtl/gated_clk_cell.v" \
  core/tb/tb_p3e_splice_smoke.v > "$WORK/compile.log" 2>&1
rc=$?
echo "[p3e-smoke] compile exit=$rc"
[ $rc -ne 0 ] && { cat "$WORK/compile.log"; exit 1; }

echo "[p3e-smoke] 3) simulate"
timeout 120 vvp "$WORK/tb_p3e_splice_smoke.vvp" \
  +OBS="$WORK/obs.log" > "$WORK/sim.log" 2>&1
rc=$?
echo "[p3e-smoke] sim exit=$rc"
cat "$WORK/sim.log"
[ $rc -ne 0 ] && exit 1

echo "[p3e-smoke] 4) golden check"
python3 core/tb/p3e_splice_smoke_check.py \
  --expected "$WORK/p3e_smoke_expected.json" \
  --observed "$WORK/obs.log" --sim-log "$WORK/sim.log" \
  | tee "$WORK/check.log"
rc=${PIPESTATUS[0]}
echo "[p3e-smoke] check exit=$rc"
[ $rc -ne 0 ] && rc_total=1
echo "[p3e-smoke] overall exit=$rc_total"
exit $rc_total
