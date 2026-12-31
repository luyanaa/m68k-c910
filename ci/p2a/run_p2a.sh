#!/bin/bash
# Pass 2 / 2b verification matrix driver (S2 detector evidence / S4 stress / S6 matrix).
# Builds the Pass 2 matrix as separate Verilator obj_dirs:
#   default      : smart_run/work/obj_dir (reused baseline reference build)
#   p2parallel   : obj_dir_p2parallel  (+define+UISA_SHADOW +define+UISA_P2)
#   p2switch     : obj_dir_p2switch    (+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2_SWITCH)
#   p2bparallel  : obj_dir_p2bparallel (+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2B)
#   p2bswitch    : obj_dir_p2bswitch   (+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2_SWITCH
#                                       +define+UISA_P2B +define+UISA_P2B_SWITCH)
# Pass 2c (LSIQ pipe3/pipe4) builds on top of the 2b matrix:
#   p2cparallel  : obj_dir_p2cparallel (+define+UISA_SHADOW +define+UISA_P2
#                                       +define+UISA_P2B +define+UISA_P2C)
#   p2cswitch    : obj_dir_p2cswitch   (+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2_SWITCH
#                                       +define+UISA_P2B +define+UISA_P2B_SWITCH
#                                       +define+UISA_P2C +define+UISA_P2C_SWITCH)
# Pass 2d (VIQ0/VIQ1 pipe6/pipe7) builds on top of the 2c matrix (contract
# INTEGRATION5 §7.1; P2D reuses the frozen P2BX 84-bit layout/sibling):
#   p2dparallel  : obj_dir_p2dparallel (+define+UISA_SHADOW +define+UISA_P2
#                                       +define+UISA_P2B +define+UISA_P2C +define+UISA_P2D)
#   p2dswitch    : obj_dir_p2dswitch   (+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2_SWITCH
#                                       +define+UISA_P2B +define+UISA_P2B_SWITCH
#                                       +define+UISA_P2C +define+UISA_P2C_SWITCH
#                                       +define+UISA_P2D +define+UISA_P2D_SWITCH)
# Orthogonal pure-2b compile capability (P2B without P2), available via BUILDS:
#   p2bonlyparallel : UISA_SHADOW + UISA_P2B
#   p2bonlyswitch   : UISA_SHADOW + UISA_P2B + UISA_P2B_SWITCH
# Matrix default is the combined p2b builds on top of the 2a defines (pipe2
# cutover stays active).  SKIP-NOT-IMPLEMENTED applies when the required mapper
# anchor file(s) are absent and the Verilator build fails; if anchors exist and
# the build fails it is a hard FAIL.
#
# Usage: ci/p2a/run_p2a.sh [case ...]
# Environment:
#   BUILDS="default p2parallel p2switch p2bparallel p2bswitch"  restrict builds
#   REBUILD_SIM=1                         force Verilator rebuild
#   THREADS=<n>, SIM_TIMEOUT=<s>

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SMART="$ROOT/smart_run"
WORK="$SMART/work"
RUNROOT="$WORK/p2a_runs"
LOGDIR="$ROOT/ci/p2a/logs"
TOOL_EXTENSION="$ROOT/ci/toolchain"
CODE_BASE_PATH="$ROOT/C910_RTL_FACTORY"
THREADS="${THREADS:-$(nproc)}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
REBUILD_SIM="${REBUILD_SIM:-0}"

# Source-state stamp: regenerated vendor surgery or mapper edits must
# invalidate cached simulators, otherwise stale pre-repair binaries are
# silently reused (lesson: 2026-12-30 eu_sel wiring-gap bug).
sim_src_stamp() {
  { cat "$ROOT"/C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_*.v         "$ROOT"/core/rtl/ct_idu_uop_*.v "$ROOT"/core/generated/uisa_defs.v 2>/dev/null;     echo "$*"; } | sha256sum | cut -d' ' -f1
}
P2_MAPPER_FILE="$ROOT/core/rtl/ct_idu_uop_p2map.v"
P2B_P0MAP_FILE="$ROOT/core/rtl/ct_idu_uop_p0map.v"
P2B_P1MAP_FILE="$ROOT/core/rtl/ct_idu_uop_p1map.v"
P2B_P0DET_FILE="$ROOT/core/rtl/ct_idu_uop_p0det.v"
P2B_P1DET_FILE="$ROOT/core/rtl/ct_idu_uop_p1det.v"
P2C_P3MAP_FILE="$ROOT/core/rtl/ct_idu_uop_p3map.v"
P2C_P4MAP_FILE="$ROOT/core/rtl/ct_idu_uop_p4map.v"
P2C_P3DET_FILE="$ROOT/core/rtl/ct_idu_uop_p3det.v"
P2C_P4DET_FILE="$ROOT/core/rtl/ct_idu_uop_p4det.v"
P2D_P6MAP_FILE="$ROOT/core/rtl/ct_idu_uop_p6map.v"
P2D_P7MAP_FILE="$ROOT/core/rtl/ct_idu_uop_p7map.v"
P2D_P6DET_FILE="$ROOT/core/rtl/ct_idu_uop_p6det.v"
P2D_P7DET_FILE="$ROOT/core/rtl/ct_idu_uop_p7det.v"
export TOOL_EXTENSION CODE_BASE_PATH

# ---------------------------------------------------------------------------
# Detector contract §5 coverage masks (assumed bit order = §5 enumeration;
# contract lists forms in this order but does not freeze numeric bit positions
# -- B2 detector must align to this map or this harness map must be adjusted):
#   form_cov bits:
#     bit0  beq        bit1  bne        bit2  blt        bit3  bge
#     bit4  bltu       bit5  bgeu       bit6  jal        bit7  jalr
#     bit8  c.j        bit9  c.beqz     bit10 c.bnez     bit11 c.jr
#     bit12 c.jalr     bit13 link-piece
#   path_cov bits:
#     bit0  bypass     bit1  queue-entry  bit2  replay
# Initial S4 required masks: all 14 forms are guaranteed across the four S4
# cases. Path requirement (contract §5 amendment, B2-NOTES §5): p2det cannot
# observe bypass/entry/replay so its path_cov may be 0; the driver accepts
# nonzero p2det path_cov bits OR B1 pairing evidence (bypass/entry/issue/freeze
# lines errors=0 + positive replay count).
# ---------------------------------------------------------------------------
REQ_FORM_MASK_ENV="${REQ_FORM_MASK:-}"
REQ_PATH_MASK_ENV="${REQ_PATH_MASK:-}"
REQ_FORM_MASK="${REQ_FORM_MASK:-0x3fff}"
REQ_PATH_MASK="${REQ_PATH_MASK:-0x6}"

case_req_form_mask() {
  case "$1" in
    p2a_branch_matrix)   echo 0x3f     ;; # beq,bne,blt,bge,bltu,bgeu
    p2a_branch_compress) echo 0x1f00   ;; # c.j,c.beqz,c.bnez,c.jr,c.jalr
    p2a_branch_linksplit) echo 0x20c0  ;; # jal,jalr,link-piece
    p2a_biq_fill)        echo 0x73f    ;; # 6 conds + c.j/c.beqz/c.bnez
    # Pass 2b ALU-pipe stress cases: form coverage masks are 0x0 placeholders
    # (frozen later).
    p2b_alu_matrix|p2b_muldiv_storm|p2b_aiq_fill|p2b_cmp_forms|p2b_dlb_pressure|p2b_expt_matrix)
                         echo 0x0 ;;
    # Non-stress cases: no per-case form requirement. Coverage completeness is
    # a MATRIX property enforced by the aggregate gate (REQ_FORM_MASK across
    # all cases); individual non-branch cases cannot exercise all 14 forms.
    # Hard gates (errors=0, type_viol=0, compares>0) still apply per case.
    *)                   echo 0x0 ;;
  esac
}

case_req_path_mask() {
  case "$1" in
    p2a_biq_fill)        echo 0x6 ;; # queue-entry + replay (BIQ fill + storm)
    # Pass 2b ALU-pipe stress cases: coverage masks are 0x0 placeholders
    # (form/path masks are frozen later).
    p2b_alu_matrix|p2b_muldiv_storm|p2b_aiq_fill|p2b_cmp_forms|p2b_dlb_pressure|p2b_expt_matrix)
                         echo 0x0 ;;
    *)            echo 0x0 ;;
  esac
}

# ===========================================================================
# PASS 2B DETECTOR COVERAGE / PAIRING MASK BLOCK — SINGLE POINT OF EDIT
# ---------------------------------------------------------------------------
# B2 is still designing the per-form coverage bitmap for pipe0/pipe1; bit
# allocation is NOT frozen yet.  Everything below is intentionally placeholder
# 0x0 and this block is the ONLY place to edit at freeze-in:
#   - parser accepts optional `form_cov=<hex>` (plus `p0_form_cov=`/`p1_form_cov=`)
#     tokens on `UISA_P2BDET FINAL pipe=<0|1> ...` lines and ORs them per pipe.
#   - when present, the per-case masks and matrix masks below are enforced:
#     per-case check AND aggregate OR-across-cases check (per pipe).
#   - current 0x0 placeholders make the form gates inert until filled; hard
#     gates (errors==0, type_viol==0, compares>0, both pipes report, masked
#     present) are always active.
# Pairing evidence for p2b cases: lines carry `queue=<biq|aiq0|aiq1>` (legacy
# biq lines have no queue= field => treated as queue=biq).  p2b_* cases require
# both AIQ queues to report FINAL pairing evidence with errors=0 and a positive
# count; site-name requirements remain placeholder-empty until B1 freezes them.
# ===========================================================================
P2B_FORM_COV_TOKEN="${P2B_FORM_COV_TOKEN:-form_cov}"
REQ_P2B_PIPE0_FORM_MASK="${REQ_P2B_PIPE0_FORM_MASK:-0x0}"
REQ_P2B_PIPE1_FORM_MASK="${REQ_P2B_PIPE1_FORM_MASK:-0x0}"

case_req_p2b_form_mask_p0() {
  case "$1" in
    p2b_alu_matrix|p2b_muldiv_storm|p2b_aiq_fill|p2b_cmp_forms|p2b_dlb_pressure|p2b_expt_matrix)
      echo 0x0 ;;  # PLACEHOLDER (B2 bitmap freeze-in)
    *) echo 0x0 ;;
  esac
}

case_req_p2b_form_mask_p1() {
  case "$1" in
    p2b_alu_matrix|p2b_muldiv_storm|p2b_aiq_fill|p2b_cmp_forms|p2b_dlb_pressure|p2b_expt_matrix)
      echo 0x0 ;;  # PLACEHOLDER (B2 bitmap freeze-in)
    *) echo 0x0 ;;
  esac
}

P2B_REQ_PAIR_QUEUES="${P2B_REQ_PAIR_QUEUES:-aiq0 aiq1}"
P2B_REQ_PAIR_SITES="${P2B_REQ_PAIR_SITES:-}"   # placeholder; e.g. "issue entry"

case_req_p2b_queues() {
  case "$1" in
    p2b_alu_matrix|p2b_muldiv_storm|p2b_aiq_fill|p2b_cmp_forms|p2b_dlb_pressure|p2b_expt_matrix)
      echo "$P2B_REQ_PAIR_QUEUES" ;;
    *) echo "" ;;
  esac
}

build_need_p2() {
  case "$1" in
    p2parallel|p2switch|p2bparallel|p2bswitch|p2cparallel|p2cswitch|p2dparallel|p2dswitch) return 0 ;;
    *) return 1 ;;
  esac
}

build_need_p2b() {
  case "$1" in
    p2bparallel|p2bswitch|p2bonlyparallel|p2bonlyswitch|p2cparallel|p2cswitch|p2dparallel|p2dswitch) return 0 ;;
    *) return 1 ;;
  esac
}

build_need_p2c() {
  case "$1" in
    p2cparallel|p2cswitch|p2conlyparallel|p2conlyswitch|p2dparallel|p2dswitch) return 0 ;;
    *) return 1 ;;
  esac
}

build_need_p2d() {
  case "$1" in
    p2dparallel|p2dswitch) return 0 ;;
    *) return 1 ;;
  esac
}

# Pass 2c pairing/detector site requirements (single point of edit).
# Every LSIQ pairing FINAL site must be present with errors=0.  Positive
# count is required aggregated across the matrix for the sites in
# P2C_REQ_PAIR_POS_SITES; the replay sub-counters (lsu/bar/wakeup) are
# reported separately and are not gated here.
P2C_REQ_PAIR_SITES="${P2C_REQ_PAIR_SITES:-issue/pipe3 issue/pipe4 bypass/pipe3 bypass/pipe4 bypass_mutex create entry freeze stable replay/pipe3 replay/pipe4 is_mux bypass_src}"
P2C_REQ_PAIR_POS_SITES="${P2C_REQ_PAIR_POS_SITES:-issue/pipe3 issue/pipe4 bypass/pipe3 bypass/pipe4 bypass_mutex create entry freeze stable replay/pipe3 replay/pipe4 is_mux bypass_src}"

# Pass 2d pairing/detector site requirements (contract INTEGRATION5 §3.2/§4).
# Every VIQ pairing FINAL site must be present for both queues with errors=0.
# Positive count is required aggregated across the matrix for
# P2D_REQ_PAIR_POS_SITES (per queue); q9_corner_obs is observational (may be 0)
# and vdiv_gate exists on viq0/pipe6 only.  P2D detector compares/errors/
# type_viol are B2-owned for per-row proof, but system-level zero errors is
# part of the matrix gate (contract §7.2).
P2D_REQ_PAIR_SITES_BASE="${P2D_REQ_PAIR_SITES_BASE:-is_mux bypass_src create entry freeze stable issue bypass replay q9_corner_obs lch_rdy_hold dlb_cnt stall_hold flush_cnt}"
P2D_REQ_PAIR_SITES_VIQ0="${P2D_REQ_PAIR_SITES_VIQ0:-$P2D_REQ_PAIR_SITES_BASE vdiv_gate}"
P2D_REQ_PAIR_SITES_VIQ1="${P2D_REQ_PAIR_SITES_VIQ1:-$P2D_REQ_PAIR_SITES_BASE}"
P2D_REQ_PAIR_POS_SITES_BASE="${P2D_REQ_PAIR_POS_SITES_BASE:-is_mux bypass_src create entry freeze stable issue bypass replay lch_rdy_hold dlb_cnt stall_hold flush_cnt}"
P2D_REQ_PAIR_POS_SITES_VIQ0="${P2D_REQ_PAIR_POS_SITES_VIQ0:-$P2D_REQ_PAIR_POS_SITES_BASE vdiv_gate}"
P2D_REQ_PAIR_POS_SITES_VIQ1="${P2D_REQ_PAIR_POS_SITES_VIQ1:-$P2D_REQ_PAIR_POS_SITES_BASE}"

mkdir -p "$WORK" "$RUNROOT" "$LOGDIR"
info() { echo "[p2a] $*"; }

to_int() {   # hex (masks / coverage bitmaps; accepts optional 0x)
  local v="$1"
  v="${v#0x}"; v="${v#0X}"
  [ -z "$v" ] && { echo 0; return; }
  printf '%d' "0x$v"
}
to_dec() {   # decimal counters (compares/errors/type_viol/masked/count)
  local v="$1"
  [ -z "$v" ] && { echo 0; return; }
  printf '%d' "$((10#$v))"
}

case_info() {
  case "$1" in
    p2a_branch_matrix)   echo "$SMART/tests/cases/p2a_branch_matrix|p2a_branch_matrix|plain" ;;
    p2a_branch_compress) echo "$SMART/tests/cases/p2a_branch_compress|p2a_branch_compress|plain" ;;
    p2a_branch_linksplit) echo "$SMART/tests/cases/p2a_branch_linksplit|p2a_branch_linksplit|plain" ;;
    p2a_biq_fill)        echo "$SMART/tests/cases/p2a_biq_fill|p2a_biq_fill|plain" ;;
    p2b_alu_matrix)      echo "$SMART/tests/cases/p2b_alu_matrix|p2b_alu_matrix|plain" ;;
    p2b_muldiv_storm)    echo "$SMART/tests/cases/p2b_muldiv_storm|p2b_muldiv_storm|plain" ;;
    p2b_aiq_fill)        echo "$SMART/tests/cases/p2b_aiq_fill|p2b_aiq_fill|plain" ;;
    p2b_cmp_forms)       echo "$SMART/tests/cases/p2b_cmp_forms|p2b_cmp_forms|plain" ;;
    p2b_dlb_pressure)    echo "$SMART/tests/cases/p2b_dlb_pressure|p2b_dlb_pressure|plain" ;;
    p2b_expt_matrix)     echo "$SMART/tests/cases/p2b_expt_matrix|p2b_expt_matrix|plain" ;;
    # Pass 2c directed stress cases (contract INTEGRATION4 §7).
    p2c_lsu_replay)      echo "$SMART/tests/cases/p2c_lsu_replay|p2c_lsu_replay|plain" ;;
    p2c_sc_directed)     echo "$SMART/tests/cases/p2c_sc_directed|p2c_sc_directed|plain" ;;
    p2c_unalign_split)   echo "$SMART/tests/cases/p2c_unalign_split|p2c_unalign_split|plain" ;;
    p2c_amo_fence_cache) echo "$SMART/tests/cases/p2c_amo_fence_cache|p2c_amo_fence_cache|plain" ;;
    p2c_tlb_busy)        echo "$SMART/tests/cases/p2c_tlb_busy|p2c_tlb_busy|plain" ;;
    # Pass 2d directed VIQ FP transport stress case.
    p2d_viq_fp_stress)   echo "$SMART/tests/cases/p2d_viq_fp_stress|p2d_viq_fp_stress|plain" ;;
    p2d_fp_matrix)       echo "$SMART/tests/cases/p2d_fp_matrix|p2d_fp_matrix|plain" ;;
    p2d_fp_convert)      echo "$SMART/tests/cases/p2d_fp_convert|p2d_fp_convert|plain" ;;
    p2d_fp_fma_chain)    echo "$SMART/tests/cases/p2d_fp_fma_chain|p2d_fp_fma_chain|plain" ;;
    p2d_viq_fill)        echo "$SMART/tests/cases/p2d_viq_fill|p2d_viq_fill|plain" ;;
    p2d_viq_dlb)         echo "$SMART/tests/cases/p2d_viq_dlb|p2d_viq_dlb|plain" ;;
    p2d_vdiv_busy)       echo "$SMART/tests/cases/p2d_vdiv_busy|p2d_vdiv_busy|plain" ;;
    p2d_q9_corner)       echo "$SMART/tests/cases/p2d_q9_corner|p2d_q9_corner|plain" ;;
    hello_world)         echo "$SMART/tests/cases/hello_world|hello_world|hw" ;;
    ISA_IMAC)            echo "$SMART/tests/cases/ISA/ISA_IMAC|ct_imac_smoke|plain" ;;
    csr)                 echo "$SMART/tests/cases/csr|ct_csr_operate|plain" ;;
    MMU)                 echo "$SMART/tests/cases/MMU|ct_mmu_basic|plain" ;;
    ISA_FP)              echo "$SMART/tests/cases/ISA/ISA_FP|ct_fpu_smoke|plain" ;;
    ISA_AMO)             echo "$SMART/tests/cases/ISA/ISA_AMO|ct_lsu_amo_basic_smart|plain" ;;
    ISA_BARRIER)         echo "$SMART/tests/cases/ISA/ISA_BARRIER|ct_lsu_barrier_smart|plain" ;;
    ISA_THEAD)           echo "$SMART/tests/cases/ISA/ISA_THEAD|isa_thead_smoke|plain" ;;
    cache_op)            echo "$SMART/tests/cases/cache/idcache_oper|ct_idcache_oper|plain" ;;
    *) return 1 ;;
  esac
}

ALL_CASES=(p2a_branch_matrix p2a_branch_compress p2a_branch_linksplit p2a_biq_fill)
if [ "$#" -eq 0 ]; then cases=("${ALL_CASES[@]}"); else cases=("$@"); fi
for c in "${cases[@]}"; do
  if ! case_info "$c" >/dev/null 2>&1; then
    echo "Unsupported case '$c' (supported: ${ALL_CASES[*]} + suite cases)" >&2
    exit 2
  fi
done
if [ -n "${BUILDS:-}" ]; then read -r -a builds <<< "$BUILDS"; else builds=(default p2parallel p2switch p2bparallel p2bswitch p2cparallel p2cswitch p2dparallel p2dswitch); fi

# ---------------------------------------------------------------------------
# Simulator builds
# ---------------------------------------------------------------------------
declare -A BSTATUS BNOTE

p2_extra_files() {
  local need_p2="${1:-0}" need_p2b="${2:-0}" need_p2c="${3:-0}" need_p2d="${4:-0}"
  local f
  local -A seen=()
  local out=()
  shopt -s nullglob
  for f in "$ROOT"/core/rtl/ct_idu_uop_p2*.v \
           "$ROOT"/core/rtl/ct_idu_uop_p0*.v \
           "$ROOT"/core/rtl/ct_idu_uop_p1*.v \
           "$ROOT"/core/rtl/ct_idu_uop_*det*.v; do
    [ -f "$f" ] || continue
    [ -n "${seen[$f]:-}" ] && continue
    seen[$f]=1; out+=("$f")
  done
  shopt -u nullglob
  if [ "$need_p2" = 1 ] && [ ! -f "$P2_MAPPER_FILE" ]; then
    [ -n "${seen[$P2_MAPPER_FILE]:-}" ] || { seen[$P2_MAPPER_FILE]=1; out+=("$P2_MAPPER_FILE"); }
  fi
  # p2b builds require p0map/p1map + p0det/p1det; missing paths are passed
  # deliberately so Verilator fails and build detection reports
  # SKIP-NOT-IMPLEMENTED while the 2b RTL is absent.
  if [ "$need_p2b" = 1 ]; then
    for f in "$P2B_P0MAP_FILE" "$P2B_P1MAP_FILE" "$P2B_P0DET_FILE" "$P2B_P1DET_FILE"; do
      [ -n "${seen[$f]:-}" ] || { seen[$f]=1; out+=("$f"); }
    done
  fi
  # p2c builds require the B2 mapper/detector set p3map/p4map/p3det/p4det;
  # missing paths are passed deliberately so Verilator fails and build
  # detection reports SKIP-NOT-IMPLEMENTED while the B2 RTL is absent.
  if [ "$need_p2c" = 1 ]; then
    for f in "$P2C_P3MAP_FILE" "$P2C_P4MAP_FILE" "$P2C_P3DET_FILE" "$P2C_P4DET_FILE"; do
      [ -n "${seen[$f]:-}" ] || { seen[$f]=1; out+=("$f"); }
    done
  fi
  # p2d builds require the B2 VIQ mapper/detector set p6map/p7map/p6det/p7det;
  # missing paths are passed deliberately so Verilator fails and build
  # detection reports SKIP-NOT-IMPLEMENTED while the B2 RTL is absent.
  if [ "$need_p2d" = 1 ]; then
    for f in "$P2D_P6MAP_FILE" "$P2D_P7MAP_FILE" "$P2D_P6DET_FILE" "$P2D_P7DET_FILE"; do
      [ -n "${seen[$f]:-}" ] || { seen[$f]=1; out+=("$f"); }
    done
  fi
  printf '%s\n' "${out[@]}"
}

build_default() {
  local simlog="$LOGDIR/sim_build_default.log"
  cd "$WORK"
  local dstamp="$WORK/obj_dir/.uisa_src_stamp"
  if [ -x "$WORK/obj_dir/Vtop" ] && [ "$REBUILD_SIM" != 1 ] \
     && [ -f "$dstamp" ] && [ "$(cat "$dstamp" 2>/dev/null)" = "$(sim_src_stamp default)" ]; then
    BSTATUS[default]=OK; BNOTE[default]="reused baseline obj_dir/Vtop"; return
  fi
  info "building default reference simulator (log: $simlog)"
  rm -rf obj_dir
  if ! verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal \
       --no-timing +define+NO_DUMP \
       -f ../logical/filelists/sim_verilator.fl > "$simlog" 2>&1 \
     || ! cp ../logical/tb/Makefile_obj ./Makefile_obj >> "$simlog" 2>&1 \
     || ! make -j"$THREADS" -C obj_dir -f ../Makefile_obj >> "$simlog" 2>&1 \
     || [ ! -x obj_dir/Vtop ]; then
    BSTATUS[default]=FAIL; BNOTE[default]="default verilator build failed (see $simlog)"
  else
    sim_src_stamp default > "$dstamp"
    BSTATUS[default]=OK; BNOTE[default]="built obj_dir/Vtop"
  fi
}

build_p2() {
  local name="$1" need_p2="$2" need_p2b="$3" need_p2c="$4" need_p2d="$5"; shift 5
  local defs="$*"
  local objdir="obj_dir_${name}"
  local simlog="$LOGDIR/sim_build_${name}.log"
  cd "$WORK"

  local map=()
  while IFS= read -r line; do [ -n "$line" ] && map+=("$line"); done < <(p2_extra_files "$need_p2" "$need_p2b" "$need_p2c" "$need_p2d")

  if [ "$need_p2b" = 1 ] && { [ ! -f "$P2B_P0MAP_FILE" ] || [ ! -f "$P2B_P1MAP_FILE" ]; }; then
    BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
    BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p0map.v/p1map.v"
    return
  fi
  if [ "$need_p2c" = 1 ] && { [ ! -f "$P2C_P3MAP_FILE" ] || [ ! -f "$P2C_P4MAP_FILE" ] || [ ! -f "$P2C_P3DET_FILE" ] || [ ! -f "$P2C_P4DET_FILE" ]; }; then
    BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
    BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p3map.v/p4map.v/p3det.v/p4det.v"
    return
  fi
  if [ "$need_p2d" = 1 ] && { [ ! -f "$P2D_P6MAP_FILE" ] || [ ! -f "$P2D_P7MAP_FILE" ] || [ ! -f "$P2D_P6DET_FILE" ] || [ ! -f "$P2D_P7DET_FILE" ]; }; then
    BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
    BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p6map.v/p7map.v/p6det.v/p7det.v"
    return
  fi

  local req_ok=1
  if [ "$need_p2" = 1 ] && [ ! -f "$P2_MAPPER_FILE" ]; then req_ok=0; fi
  if [ "$need_p2b" = 1 ]; then
    for f in "$P2B_P0MAP_FILE" "$P2B_P1MAP_FILE" "$P2B_P0DET_FILE" "$P2B_P1DET_FILE"; do
      [ -f "$f" ] || req_ok=0
    done
  fi
  if [ "$need_p2c" = 1 ]; then
    for f in "$P2C_P3MAP_FILE" "$P2C_P4MAP_FILE" "$P2C_P3DET_FILE" "$P2C_P4DET_FILE"; do
      [ -f "$f" ] || req_ok=0
    done
  fi
  if [ "$need_p2d" = 1 ]; then
    for f in "$P2D_P6MAP_FILE" "$P2D_P7MAP_FILE" "$P2D_P6DET_FILE" "$P2D_P7DET_FILE"; do
      [ -f "$f" ] || req_ok=0
    done
  fi
  local pstamp="$WORK/$objdir/.uisa_src_stamp"
  if [ -x "$WORK/$objdir/Vtop" ] && [ "$REBUILD_SIM" != 1 ] && [ "$req_ok" = 1 ] \
     && [ -f "$pstamp" ] && [ "$(cat "$pstamp" 2>/dev/null)" = "$(sim_src_stamp "$name $defs")" ]; then
    BSTATUS[$name]=OK; BNOTE[$name]="reused $objdir/Vtop"; return
  fi

  info "building $name simulator (log: $simlog)"
  rm -rf "$objdir"
  local -a cmd=(verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal
                --no-timing +define+NO_DUMP)
  for d in $defs; do cmd+=("+define+$d"); done
  cmd+=(+incdir+"$ROOT/core/generated"
        -f ../logical/filelists/sim_verilator.fl
        "$ROOT/core/rtl/ct_idu_uop_rv64.v"
        "$ROOT/core/rtl/ct_idu_uop_pack.v"
        "$ROOT/core/rtl/ct_idu_uop_mon.v")
  if [ "${#map[@]}" -gt 0 ]; then cmd+=("${map[@]}"); fi
  cmd+=(--Mdir "$objdir")

  local p2b_missing=0
  if [ "$need_p2b" = 1 ] && { [ ! -f "$P2B_P0MAP_FILE" ] || [ ! -f "$P2B_P1MAP_FILE" ]; }; then
    p2b_missing=1
  fi
  local p2c_missing=0
  if [ "$need_p2c" = 1 ] && { [ ! -f "$P2C_P3MAP_FILE" ] || [ ! -f "$P2C_P4MAP_FILE" ] || [ ! -f "$P2C_P3DET_FILE" ] || [ ! -f "$P2C_P4DET_FILE" ]; }; then
    p2c_missing=1
  fi
  local p2d_missing=0
  if [ "$need_p2d" = 1 ] && { [ ! -f "$P2D_P6MAP_FILE" ] || [ ! -f "$P2D_P7MAP_FILE" ] || [ ! -f "$P2D_P6DET_FILE" ] || [ ! -f "$P2D_P7DET_FILE" ]; }; then
    p2d_missing=1
  fi

  if ! "${cmd[@]}" > "$simlog" 2>&1; then
    if [ "$p2d_missing" = 1 ]; then
      BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
      BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p6map.v/p7map.v/p6det.v/p7det.v (verilator build failed; see $simlog)"
    elif [ "$p2c_missing" = 1 ]; then
      BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
      BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p3map.v/p4map.v/p3det.v/p4det.v (verilator build failed; see $simlog)"
    elif [ "$p2b_missing" = 1 ]; then
      BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
      BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p0map.v/p1map.v (verilator build failed; see $simlog)"
    elif [ "$need_p2" = 1 ] && [ ! -f "$P2_MAPPER_FILE" ]; then
      BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
      BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p2map.v (verilator build failed; see $simlog)"
    else
      BSTATUS[$name]=FAIL
      BNOTE[$name]="verilator build failed with mapper anchor present (see $simlog)"
    fi
    return
  fi
  if [ "$p2d_missing" = 1 ]; then
    BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
    BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p6map.v/p7map.v/p6det.v/p7det.v"
    return
  fi
  if [ "$p2c_missing" = 1 ]; then
    BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
    BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p3map.v/p4map.v/p3det.v/p4det.v"
    return
  fi
  if [ "$p2b_missing" = 1 ]; then
    BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
    BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p0map.v/p1map.v"
    return
  fi
  if [ "$need_p2" = 1 ] && [ ! -f "$P2_MAPPER_FILE" ]; then
    BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
    BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p2map.v"
    return
  fi
  if ! cp ../logical/tb/Makefile_obj ./Makefile_obj >> "$simlog" 2>&1 \
     || ! make -j"$THREADS" -C "$objdir" -f ../Makefile_obj >> "$simlog" 2>&1 \
     || [ ! -x "$WORK/$objdir/Vtop" ]; then
    BSTATUS[$name]=FAIL
    BNOTE[$name]="make failed for $objdir (see $simlog)"
    return
  fi
  sim_src_stamp "$name $defs" > "$pstamp"
  BSTATUS[$name]=OK
  BNOTE[$name]="built $objdir/Vtop"
}

# ---------------------------------------------------------------------------
# Pass 2b detector / pairing evidence parsers
# ---------------------------------------------------------------------------
# Parses all UISA_P2BDET FINAL lines (contract INTEGRATION3 §11):
#   UISA_P2BDET FINAL pipe=<0|1> compares=<n> errors=<n> type_viol=<n> masked=<n>
# Optional future `form_cov=<hex>` (or p0_form_cov=/p1_form_cov=) tokens are ORed
# per pipe; all numeric counters are SUMmed across multi-instance lines per pipe.
# Output: bad h0 c0 e0 t0 m0 f0 h1 c1 e1 t1 m1 f1
parse_p2b_det() {
  local simlog="$1"
  local line tok pp pc pe pt pm pf lmask lfc t0fc t1fc
  local -a cmp=(0 0) err=(0 0) tv=(0 0) ms=(0 0) fc=(0 0) have=(0 0)
  local bad=0
  while IFS= read -r line; do
    pp=""; pc=""; pe=""; pt=""; pm=""; pf=""; lmask=0; lfc=0; t0fc=""; t1fc=""
    for tok in $line; do
      case "$tok" in
        pipe=*) pp="${tok#pipe=}" ;;
        compares=*) pc="${tok#compares=}" ;;
        errors=*) pe="${tok#errors=}" ;;
        type_viol=*) pt="${tok#type_viol=}" ;;
        masked=*) pm="${tok#masked=}"; lmask=1 ;;
        form_cov=*) pf="${tok#form_cov=}"; lfc=1 ;;
        p0_form_cov=*) t0fc="${tok#p0_form_cov=}" ;;
        p1_form_cov=*) t1fc="${tok#p1_form_cov=}" ;;
        *)
          if [ "${tok%%=*}" = "$P2B_FORM_COV_TOKEN" ]; then
            pf="${tok#*=}"; lfc=1
          fi
          ;;
      esac
    done
    if [ "$pp" != 0 ] && [ "$pp" != 1 ]; then bad=1; continue; fi
    if [ -z "$pc" ] || [ -z "$pe" ] || [ -z "$pt" ] || [ "$lmask" -ne 1 ]; then
      bad=1; continue
    fi
    have[$pp]=$(( have[$pp] + 1 ))
    cmp[$pp]=$(( cmp[$pp] + $(to_dec "$pc") ))
    err[$pp]=$(( err[$pp] + $(to_dec "$pe") ))
    tv[$pp]=$(( tv[$pp] + $(to_dec "$pt") ))
    ms[$pp]=$(( ms[$pp] + $(to_dec "$pm") ))
    if [ "$lfc" -eq 1 ]; then
      fc[$pp]=$(( fc[$pp] | $(to_int "$pf") ))
    fi
    if [ -n "$t0fc" ]; then fc[0]=$(( fc[0] | $(to_int "$t0fc") )); fi
    if [ -n "$t1fc" ]; then fc[1]=$(( fc[1] | $(to_int "$t1fc") )); fi
  done < <(grep 'UISA_P2BDET FINAL' "$simlog" || true)
  printf '%d %d %d %d %d %d %d %d %d %d %d %d %d\n' \
    "$bad" "${have[0]}" "${cmp[0]}" "${err[0]}" "${tv[0]}" "${ms[0]}" "${fc[0]}" \
    "${have[1]}" "${cmp[1]}" "${err[1]}" "${tv[1]}" "${ms[1]}" "${fc[1]}"
}

# Parses all Pass 2c UISA_P2CDET FINAL lines (contract INTEGRATION4 §5):
#   UISA_P2CDET FINAL pipe=<3|4> compares=<n> errors=<n> type_viol=<n> masked=<n>
# Counters are SUMmed across multi-instance lines per pipe.
# Output: bad h3 c3 e3 t3 m3 h4 c4 e4 t4 m4
parse_p2c_det() {
  local simlog="$1"
  local line tok pp pc pe pt pm lmask idx
  local -a cmp=(0 0) err=(0 0) tv=(0 0) ms=(0 0) have=(0 0)
  local bad=0
  while IFS= read -r line; do
    pp=""; pc=""; pe=""; pt=""; pm=""; lmask=0
    for tok in $line; do
      case "$tok" in
        pipe=*) pp="${tok#pipe=}" ;;
        compares=*) pc="${tok#compares=}" ;;
        errors=*) pe="${tok#errors=}" ;;
        type_viol=*) pt="${tok#type_viol=}" ;;
        masked=*) pm="${tok#masked=}"; lmask=1 ;;
      esac
    done
    case "$pp" in
      3) idx=0 ;;
      4) idx=1 ;;
      *) bad=1; continue ;;
    esac
    if [ -z "$pc" ] || [ -z "$pe" ] || [ -z "$pt" ] || [ "$lmask" -ne 1 ]; then
      bad=1; continue
    fi
    have[$idx]=$(( have[$idx] + 1 ))
    cmp[$idx]=$(( cmp[$idx] + $(to_dec "$pc") ))
    err[$idx]=$(( err[$idx] + $(to_dec "$pe") ))
    tv[$idx]=$(( tv[$idx] + $(to_dec "$pt") ))
    ms[$idx]=$(( ms[$idx] + $(to_dec "$pm") ))
  done < <(grep 'UISA_P2CDET FINAL' "$simlog" || true)
  printf '%d %d %d %d %d %d %d %d %d %d %d\n' \
    "$bad" "${have[0]}" "${cmp[0]}" "${err[0]}" "${tv[0]}" "${ms[0]}" \
    "${have[1]}" "${cmp[1]}" "${err[1]}" "${tv[1]}" "${ms[1]}"
}

# Pass 2c LSIQ pairing FINAL parser.
#   UISA_P2CPAIR FINAL [queue=lsiq] [pipe=pipe3|pipe4] site=<name>
#                      count=<n> errors=<n> [lsu=<n> bar=<n> wakeup=<n> ...]
# Key is "<site>" or "<site>/<pipe>".  Counts/errors are summed per key.
# Returns: have errs missing_keys pos_missing_keys
p2c_pair_check() {
  local simlog="$1" req_sites="$2" req_pos="$3"
  local line tok site q pipe cnt err key cv have=0 errs=0 missing="" posmiss=""
  local has_pipe_field
  local -A seen=() counts=()
  while IFS= read -r line; do
    site=""; q=""; pipe=""; cnt=""; err=""
    for tok in $line; do
      case "$tok" in
        queue=*) q="${tok#queue=}" ;;
        site=*) site="${tok#site=}" ;;
        pipe=*) pipe="${tok#pipe=}" ;;
        count=*) cnt="${tok#count=}" ;;
        errors=*) err="${tok#errors=}" ;;
      esac
    done
    [ -n "$site" ] || continue
    if [ -n "$q" ] && [ "$q" != lsiq ]; then continue; fi
    # LSIQ pairing FINAL lines use pipe=pipe3/pipe4 (detector lines use
    # pipe=3/4 but are a different line prefix and never reach this parser).
    has_pipe_field=0
    case "$pipe" in pipe3|pipe4) has_pipe_field=1 ;; esac
    key="$site"; [ "$has_pipe_field" = 1 ] && key="$site/$pipe"
    have=1
    seen[$key]=1
    cv="$(to_dec "${cnt:-0}")"
    counts[$key]=$(( ${counts[$key]:-0} + cv ))
    if [ -n "$err" ] && [ "$(to_dec "$err")" -ne 0 ]; then errs=1; fi
  done < <(grep 'UISA_P2CPAIR FINAL' "$simlog" || true)
  for s in $req_sites; do
    if [ -z "${seen[$s]:-}" ]; then missing="$missing $s"; fi
  done
  for s in $req_pos; do
    if [ -z "${seen[$s]:-}" ] || [ "${counts[$s]:-0}" -le 0 ]; then
      posmiss="$posmiss $s"
    fi
  done
  printf '%d %d %s %s\n' "$have" "$errs" "${missing:-ok}" "${posmiss:-ok}"
}

# Parses all Pass 2d UISA_P2DDET FINAL lines (contract INTEGRATION5 §5.2):
#   UISA_P2DDET FINAL pipe=<6|7> compares=<n> errors=<n> type_viol=<n>
# Counters are SUMmed across multi-instance lines per pipe.
# Output: bad h6 c6 e6 t6 h7 c7 e7 t7
parse_p2d_det() {
  local simlog="$1"
  local line tok pp pc pe pt idx
  local -a cmp=(0 0) err=(0 0) tv=(0 0) have=(0 0)
  local bad=0
  while IFS= read -r line; do
    pp=""; pc=""; pe=""; pt=""
    for tok in $line; do
      case "$tok" in
        pipe=*) pp="${tok#pipe=}" ;;
        compares=*) pc="${tok#compares=}" ;;
        errors=*) pe="${tok#errors=}" ;;
        type_viol=*) pt="${tok#type_viol=}" ;;
      esac
    done
    case "$pp" in
      6) idx=0 ;;
      7) idx=1 ;;
      *) bad=1; continue ;;
    esac
    if [ -z "$pc" ] || [ -z "$pe" ] || [ -z "$pt" ]; then
      bad=1; continue
    fi
    have[$idx]=$(( have[$idx] + 1 ))
    cmp[$idx]=$(( cmp[$idx] + $(to_dec "$pc") ))
    err[$idx]=$(( err[$idx] + $(to_dec "$pe") ))
    tv[$idx]=$(( tv[$idx] + $(to_dec "$pt") ))
  done < <(grep 'UISA_P2DDET FINAL' "$simlog" || true)
  printf '%d %d %d %d %d %d %d %d %d\n' \
    "$bad" "${have[0]}" "${cmp[0]}" "${err[0]}" "${tv[0]}" \
    "${have[1]}" "${cmp[1]}" "${err[1]}" "${tv[1]}"
}

# Pass 2d VIQ pairing FINAL parser.
#   UISA_P2DPAIR FINAL queue=<viq0|viq1> pipe=<6|7> site=<name>
#                      count=<n> errors=<n> [...]
# Keys are "<queue>/<site>".  All required sites for both queues must be
# present with errors=0.  Returns: have errs missing
p2d_pair_check() {
  local simlog="$1"
  local line tok q site cnt err key cv
  local -A seen=() errsmap=()
  while IFS= read -r line; do
    q=""; site=""; cnt=""; err=""
    for tok in $line; do
      case "$tok" in
        queue=*) q="${tok#queue=}" ;;
        site=*) site="${tok#site=}" ;;
        count=*) cnt="${tok#count=}" ;;
        errors=*) err="${tok#errors=}" ;;
      esac
    done
    [ -n "$q" ] && [ -n "$site" ] || continue
    case "$q" in viq0|viq1) ;; *) continue ;; esac
    key="$q/$site"
    seen[$key]=1
    if [ -n "$err" ] && [ "$(to_dec "$err")" -ne 0 ]; then errsmap[$key]=1; fi
  done < <(grep 'UISA_P2DPAIR FINAL' "$simlog" || true)
  local errs=0 missing="" s qname req key
  for qname in viq0 viq1; do
    if [ "$qname" = viq0 ]; then req="$P2D_REQ_PAIR_SITES_VIQ0"; else req="$P2D_REQ_PAIR_SITES_VIQ1"; fi
    for s in $req; do
      key="$qname/$s"
      if [ -z "${seen[$key]:-}" ]; then missing="$missing $key"; fi
      if [ "${errsmap[$key]:-0}" = 1 ]; then errs=1; fi
    done
  done
  local have=0
  [ "${#seen[@]}" -gt 0 ] && have=1
  printf '%d %d %s\n' "$have" "$errs" "${missing:-ok}"
}

# Queue-aware UISA_P2PAIR FINAL parser.  New lines may carry
# `queue=<biq|aiq0|aiq1>`; legacy biq lines without queue= default to biq.
# Returns: have errs any_pos missing_sites
#   have=1 if at least one FINAL line for queue; errs=1 if any errors!=0;
#   any_pos=1 if any count>0 line for queue; missing_sites="ok" or list.
pair_check() {
  local simlog="$1" want="$2" req_sites="$3" need_replay="$4"
  local line tok q site cnt err have=0 errs=0 anypos=0 missing=""
  local -A seen=() counts=()
  while IFS= read -r line; do
    q="biq"; site=""; cnt=""; err=""
    for tok in $line; do
      case "$tok" in
        queue=*) q="${tok#queue=}" ;;
        site=*) site="${tok#site=}" ;;
        count=*) cnt="${tok#count=}" ;;
        errors=*) err="${tok#errors=}" ;;
      esac
    done
    [ "$q" = "$want" ] || continue
    have=1
    if [ -n "$err" ] && [ "$(to_dec "$err")" -ne 0 ]; then errs=1; fi
    if [ -n "$site" ]; then seen[$site]=1; fi
    if [ -n "$cnt" ] && [ -n "$site" ]; then
      local cval
      cval="$(to_dec "$cnt")"
      counts[$site]=$(( ${counts[$site]:-0} + cval ))
      [ "$cval" -gt 0 ] && anypos=1
    fi
  done < <(grep 'UISA_P2PAIR FINAL' "$simlog" || true)
  for s in $req_sites; do
    [ -n "${seen[$s]:-}" ] || missing="$missing $s"
  done
  if [ "$need_replay" = 1 ]; then
    if [ -z "${seen[replay]:-}" ] || [ "${counts[replay]:-0}" -le 0 ]; then
      missing="$missing replay>0"
    fi
  fi
  printf '%d %d %d %s\n' "$have" "$errs" "$anypos" "${missing:-ok}"
}

# ---------------------------------------------------------------------------
# One case per build: stage, preprocess, build, simulate, check report+detector
# ---------------------------------------------------------------------------
run_one() {
  local build="$1" case="$2"
  local casedir file kind dir buildlog simlog resultf
  local info_line; info_line="$(case_info "$case")" || return 2
  casedir="${info_line%%|*}"
  local rest="${info_line#*|}"
  file="${rest%%|*}"; kind="${rest##*|}"
  dir="$RUNROOT/${build}__${case}"
  buildlog="$LOGDIR/case_build_${build}__${case}.log"
  simlog="$LOGDIR/${build}__${case}.sim.log"
  resultf="$LOGDIR/result_${build}__${case}"
  local covf="$LOGDIR/cov_${build}__${case}"
  rm -rf "$dir"; rm -f "$resultf" "$covf" "$buildlog" "$simlog"
  mkdir -p "$dir"

  cp "$casedir"/* "$dir"/
  cp "$SMART/tests/lib/Makefile" \
     "$SMART/tests/lib/crt0.s" \
     "$SMART/tests/lib/core_init.h" \
     "$SMART/tests/lib/core_lsu.s" \
     "$SMART/tests/lib/linker.lcf" "$dir"/
  if [ "$kind" = hw ]; then
    cp "$SMART/tests/lib/clib/fputc.c" \
       "$SMART/tests/lib/newlib_wrap/printf.c" "$dir"/
  fi

  local files=()
  shopt -s nullglob
  files=("$dir"/*.s "$dir"/*.S)
  shopt -u nullglob
  if [ "${#files[@]}" -gt 0 ]; then
    if ! python3 "$ROOT/ci/floor/preprocess_asm.py" "${files[@]}" > "$buildlog" 2>&1; then
      printf '%s|%s|FAIL|preprocessor failed (see %s)\n' "$build" "$case" "$buildlog" > "$resultf"
      return
    fi
  fi

  if ! ( cd "$dir" && make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian \
           CASENAME="$case" FILE="$file" ) >> "$buildlog" 2>&1 \
     || [ ! -f "$dir/${file}.elf" ] || [ ! -f "$dir/inst.pat" ] || [ ! -f "$dir/data.pat" ]; then
    printf '%s|%s|FAIL|case build failed (see %s)\n' "$build" "$case" "$buildlog" > "$resultf"
    return
  fi

  local simbin
  case "$build" in
    default)   simbin="$WORK/obj_dir/Vtop" ;;
    p2parallel) simbin="$WORK/obj_dir_p2parallel/Vtop" ;;
    p2switch)  simbin="$WORK/obj_dir_p2switch/Vtop" ;;
    p2bparallel) simbin="$WORK/obj_dir_p2bparallel/Vtop" ;;
    p2bswitch)   simbin="$WORK/obj_dir_p2bswitch/Vtop" ;;
    p2bonlyparallel) simbin="$WORK/obj_dir_p2bonlyparallel/Vtop" ;;
    p2bonlyswitch)   simbin="$WORK/obj_dir_p2bonlyswitch/Vtop" ;;
    p2cparallel) simbin="$WORK/obj_dir_p2cparallel/Vtop" ;;
    p2cswitch)   simbin="$WORK/obj_dir_p2cswitch/Vtop" ;;
    p2conlyparallel) simbin="$WORK/obj_dir_p2conlyparallel/Vtop" ;;
    p2conlyswitch)   simbin="$WORK/obj_dir_p2conlyswitch/Vtop" ;;
    p2dparallel) simbin="$WORK/obj_dir_p2dparallel/Vtop" ;;
    p2dswitch)   simbin="$WORK/obj_dir_p2dswitch/Vtop" ;;
    *) printf '%s|%s|FAIL|unknown build %s\n' "$build" "$case" "$build" > "$resultf"; return ;;
  esac

  local rc=0
  ( cd "$dir" && timeout "$SIM_TIMEOUT" "$simbin" "${UISA_SIM_ARGS:-+verilator+seed+12345}" ) > "$simlog" 2>&1 || rc=$?
  local report
  report="$(cat "$dir/run_case.report" 2>/dev/null || echo MISSING)"

  if [ "$rc" -eq 124 ]; then
    printf '%s|%s|FAIL|simulation timeout after %ss (report=%s, see %s)\n' \
      "$build" "$case" "$SIM_TIMEOUT" "$report" "$simlog" > "$resultf"
    return
  elif [ "$rc" -ne 0 ]; then
    printf '%s|%s|FAIL|simulation rc=%s report=%s (see %s)\n' \
      "$build" "$case" "$rc" "$report" "$simlog" > "$resultf"
    return
  elif [ "$report" != "TEST PASS" ]; then
    printf '%s|%s|FAIL|run_case.report=%s (see %s)\n' \
      "$build" "$case" "$report" "$simlog" > "$resultf"
    return
  elif ! grep -q "simulation finished successfully" "$simlog"; then
    printf '%s|%s|FAIL|report PASS but log lacks success banner (see %s)\n' \
      "$build" "$case" "$simlog" > "$resultf"
    return
  fi

  local need_p2=0 need_p2b=0 need_p2c=0 need_p2d=0
  build_need_p2 "$build" && need_p2=1
  build_need_p2b "$build" && need_p2b=1
  build_need_p2c "$build" && need_p2c=1
  build_need_p2d "$build" && need_p2d=1
  if [ "$need_p2" = 1 ] || [ "$need_p2b" = 1 ] || [ "$need_p2c" = 1 ] || [ "$need_p2d" = 1 ]; then
    local combined_note=""

    # ---------------- Pass 2a BJU detector (UISA_P2DET) ----------------
    if [ "$need_p2" = 1 ]; then
      local line compares errors typeviol formcov pathcov viol
      # Multi-instance aggregation: tb instantiates duplicated core logic;
      # compares/errors/type_viol SUM across instances, coverages OR.
      line="$( {
        cmp=0; err=0; tv=0; fc=0; pc=0
        while IFS= read -r dl; do
          for tok in $dl; do
            case "$tok" in
              compares=*) cmp=$(( cmp + ${tok#compares=} )) ;;
              errors=*)   err=$(( err + ${tok#errors=} )) ;;
              type_viol=*) tv=$(( tv + ${tok#type_viol=} )) ;;
              form_cov=*) fc=$(( fc | 16#${tok#form_cov=} )) ;;
              path_cov=*) pc=$(( pc | 16#${tok#path_cov=} )) ;;
            esac
          done
        done < <(grep 'UISA_P2DET FINAL' "$simlog" || true)
        [ "$cmp$err$tv$fc$pc" != "00000" ] || true
        if grep -q 'UISA_P2DET FINAL' "$simlog"; then
          printf 'compares=%d errors=%d type_viol=%d form_cov=%08x path_cov=%08x' "$cmp" "$err" "$tv" "$fc" "$pc"
        fi
      } )"
      if [ -z "$line" ]; then
        printf '%s|%s|FAIL|report PASS but missing UISA_P2DET FINAL (see %s)\n' \
          "$build" "$case" "$simlog" > "$resultf"
        return
      fi
      getv() { printf '%s\n' "$line" | sed -n "s/.*$1=\([^ ]*\).*/\1/p"; }
      compares="$(getv compares)"; errors="$(getv errors)"
      typeviol="$(getv type_viol)"; formcov="$(getv form_cov)"
      pathcov="$(getv path_cov)"
      viol="$(grep -c 'UISA_P2DET VIOLATION' "$simlog" || true)"
      if [ -z "$compares" ] || [ -z "$errors" ] || [ -z "$typeviol" ] || \
         [ -z "$formcov" ] || [ -z "$pathcov" ]; then
        printf '%s|%s|FAIL|malformed UISA_P2DET FINAL line: %s (see %s)\n' \
          "$build" "$case" "$line" "$simlog" > "$resultf"
        return
      fi
      local icmp ierr itv ifc ipc acts reqf reqp ifail
      icmp="$(to_dec "$compares")"; ierr="$(to_dec "$errors")"
      itv="$(to_dec "$typeviol")"; ifc="$(to_int "$formcov")"
      ipc="$(to_int "$pathcov")"
      reqf="$(to_int "$(case_req_form_mask "$case")")"
      reqp="$(to_int "$(case_req_path_mask "$case")")"
      ifail=0
      [ "$ierr" -gt 0 ] && ifail=1
      [ "$itv" -gt 0 ] && ifail=1
      [ "$icmp" -le 0 ] && ifail=1
      [ "$viol" -gt 0 ] && ifail=1
      [ $(( ifc & reqf )) -ne "$reqf" ] && ifail=1
      local eff_pc="$ipc"
      local path_note="path_cov=$pathcov"
      if [ "$reqp" -ne 0 ] && [ $(( ipc & reqp )) -ne "$reqp" ]; then
        # p2det cannot observe bypass/entry/replay (path_cov may be 0 by
        # design); accept B1 biq pairing evidence: bypass/entry/issue/freeze
        # present errors=0 + replay count>0. biq lines lack queue= (default biq).
        local phave perrs ppos pmiss
        read -r phave perrs ppos pmiss < <(pair_check "$simlog" biq "bypass entry issue freeze" 1)
        if [ "$phave" -eq 0 ] || [ "$perrs" -ne 0 ] || [ "$pmiss" != ok ]; then
          ifail=1
          path_note="path_cov=$pathcov req=$(printf '0x%x' "$reqp") (B1 biq pairing/replay evidence missing: have=$phave errors=$perrs missing=$pmiss)"
        else
          eff_pc=$(( ipc | reqp ))
          path_note="path_cov=$pathcov req=$(printf '0x%x' "$reqp") (satisfied via B1 biq pairing/replay evidence)"
        fi
      fi
      printf '%s 0x%x\n' "$formcov" "$eff_pc" > "$covf"
      if [ "$ifail" -ne 0 ]; then
        printf '%s|%s|FAIL|p2det gate failed compares=%s errors=%s type_viol=%s form_cov=%s(req=%s) %s viol=%s (see %s)\n' \
          "$build" "$case" "$compares" "$errors" "$typeviol" "$formcov" "$(printf '0x%x' "$reqf")" \
          "$path_note" "$viol" "$simlog" > "$resultf"
        return
      fi
      combined_note="p2det compares=$compares errors=$errors type_viol=$typeviol form_cov=$formcov $path_note"
    fi

    # ---------------- Pass 2b pipe0/pipe1 detector (UISA_P2BDET) --------
    if [ "$need_p2b" = 1 ]; then
      local bad h0 c0 e0 t0 m0 f0 h1 c1 e1 t1 m1 f1
      read -r bad h0 c0 e0 t0 m0 f0 h1 c1 e1 t1 m1 f1 < <(parse_p2b_det "$simlog")
      local p2b_ifail=0 p2b_note=""
      local p2b_viol; p2b_viol="$(grep -c 'UISA_P2BDET VIOLATION' "$simlog" || true)"
      if [ "$bad" -ne 0 ] || [ "$h0" -eq 0 ] || [ "$h1" -eq 0 ]; then
        p2b_ifail=1
        p2b_note="missing/malformed UISA_P2BDET FINAL for both pipes (bad=$bad have_p0=$h0 have_p1=$h1)"
      elif [ "$c0" -le 0 ] || [ "$c1" -le 0 ]; then
        p2b_ifail=1
        p2b_note="UISA_P2BDET compares<=0 (p0=$c0 p1=$c1)"
      elif [ "$e0" -gt 0 ] || [ "$e1" -gt 0 ] || [ "$t0" -gt 0 ] || [ "$t1" -gt 0 ]; then
        p2b_ifail=1
        p2b_note="UISA_P2BDET errors/type_viol nonzero (p0 errors=$e0 tv=$t0; p1 errors=$e1 tv=$t1)"
      elif [ "$p2b_viol" -gt 0 ]; then
        p2b_ifail=1
        p2b_note="UISA_P2BDET VIOLATION lines present ($p2b_viol)"
      else
        local r0 r1
        r0="$(to_int "$(case_req_p2b_form_mask_p0 "$case")")"
        r1="$(to_int "$(case_req_p2b_form_mask_p1 "$case")")"
        if [ $(( f0 & r0 )) -ne "$r0" ] || [ $(( f1 & r1 )) -ne "$r1" ]; then
          p2b_ifail=1
          p2b_note="p2b form_cov misses required mask (p0=0x$(printf '%x' "$f0") req=0x$(printf '%x' "$r0"); p1=0x$(printf '%x' "$f1") req=0x$(printf '%x' "$r1"))"
        fi
      fi
      # AIQ pairing evidence for p2b stress cases (queue=aiq0/aiq1, errors=0,
      # positive count; legacy biq lines without queue= stay queue=biq).
      local qreq; qreq="$(case_req_p2b_queues "$case")"
      local qnote=""
      for q in $qreq; do
        local qh qe qp qm
        read -r qh qe qp qm < <(pair_check "$simlog" "$q" "$P2B_REQ_PAIR_SITES" 0)
        if [ "$qh" -eq 0 ] || [ "$qe" -ne 0 ] || [ "$qp" -eq 0 ] || [ "$qm" != ok ]; then
          p2b_ifail=1
          qnote="${qnote} ${q}:have=$qh,errors=$qe,pos=$qp,missing=$qm"
        else
          qnote="${qnote} ${q}:ok"
        fi
      done
      [ -n "$qnote" ] && p2b_note="${p2b_note}${p2b_note:+ ; }pairing${qnote}"
      printf '0x%x 0x%x %d %d\n' "$f0" "$f1" "$m0" "$m1" > "$LOGDIR/covb_${build}__${case}"
      if [ "$p2b_ifail" -ne 0 ]; then
        printf '%s|%s|FAIL|p2bdet gate failed p0[compares=%s errors=%s type_viol=%s masked=%s form_cov=0x%x] p1[compares=%s errors=%s type_viol=%s masked=%s form_cov=0x%x] %s (see %s)\n' \
          "$build" "$case" "$c0" "$e0" "$t0" "$m0" "$f0" "$c1" "$e1" "$t1" "$m1" "$f1" \
          "$p2b_note" "$simlog" > "$resultf"
        return
      fi
      local bnote="p2bdet p0[compares=$c0 errors=$e0 type_viol=$t0 masked=$m0 form_cov=0x$(printf '%x' "$f0")] p1[compares=$c1 errors=$e1 type_viol=$t1 masked=$m1 form_cov=0x$(printf '%x' "$f1")]"
      [ -n "$qnote" ] && bnote="${bnote} pairing${qnote}"
      combined_note="${combined_note}${combined_note:+ | }${bnote}"
    fi

    # ---------------- Pass 2c pipe3/pipe4 detector (UISA_P2CDET) -------
    if [ "$need_p2c" = 1 ]; then
      local bad h3 c3 e3 t3 m3 h4 c4 e4 t4 m4
      read -r bad h3 c3 e3 t3 m3 h4 c4 e4 t4 m4 < <(parse_p2c_det "$simlog")
      local p2c_ifail=0 p2c_note=""
      local p2c_viol; p2c_viol="$(grep -c 'UISA_P2CDET VIOLATION' "$simlog" || true)"
      if [ "$bad" -ne 0 ] || [ "$h3" -eq 0 ] || [ "$h4" -eq 0 ]; then
        p2c_ifail=1
        p2c_note="missing/malformed UISA_P2CDET FINAL for both pipes (bad=$bad have_p3=$h3 have_p4=$h4)"
      elif [ $(( c3 + c4 )) -le 0 ]; then
        p2c_ifail=1
        p2c_note="UISA_P2CDET compares==0 (p3=$c3 p4=$c4)"
      elif [ "$e3" -gt 0 ] || [ "$e4" -gt 0 ] || [ "$t3" -gt 0 ] || [ "$t4" -gt 0 ]; then
        p2c_ifail=1
        p2c_note="UISA_P2CDET errors/type_viol nonzero (p3 errors=$e3 tv=$t3; p4 errors=$e4 tv=$t4)"
      elif [ "$p2c_viol" -gt 0 ]; then
        p2c_ifail=1
        p2c_note="UISA_P2CDET VIOLATION lines present ($p2c_viol)"
      fi
      local ch ce cmissing cposmiss
      read -r ch ce cmissing cposmiss < <(p2c_pair_check "$simlog" "$P2C_REQ_PAIR_SITES" "")
      if [ "$ch" -eq 0 ] || [ "$ce" -ne 0 ] || [ "$cmissing" != ok ]; then
        p2c_ifail=1
        p2c_note="${p2c_note}${p2c_note:+ ; }lsiq pairing have=$ch errors=$ce missing=$cmissing"
      fi
      if [ "$p2c_ifail" -ne 0 ]; then
        printf '%s|%s|FAIL|p2cdet/pair gate failed p3[compares=%s errors=%s type_viol=%s masked=%s] p4[compares=%s errors=%s type_viol=%s masked=%s] %s (see %s)\n' \
          "$build" "$case" "$c3" "$e3" "$t3" "$m3" "$c4" "$e4" "$t4" "$m4" \
          "$p2c_note" "$simlog" > "$resultf"
        return
      fi
      local cnote="p2cdet p3[compares=$c3 errors=$e3 type_viol=$t3 masked=$m3] p4[compares=$c4 errors=$e4 type_viol=$t4 masked=$m4] lsiq_pair=ok"
      combined_note="${combined_note}${combined_note:+ | }${cnote}"
    fi

    # ---------------- Pass 2d VIQ pairing / detector (UISA_P2D) --------
    if [ "$need_p2d" = 1 ]; then
      local bad h6 c6 e6 t6 h7 c7 e7 t7
      read -r bad h6 c6 e6 t6 h7 c7 e7 t7 < <(parse_p2d_det "$simlog")
      local p2d_ifail=0 p2d_note=""
      local p2d_viol; p2d_viol="$(grep -c 'UISA_P2DDET VIOLATION' "$simlog" || true)"
      if [ "$bad" -ne 0 ] || [ "$h6" -eq 0 ] || [ "$h7" -eq 0 ]; then
        p2d_ifail=1
        p2d_note="missing/malformed UISA_P2DDET FINAL for both pipes (bad=$bad have_p6=$h6 have_p7=$h7)"
      elif [ "$e6" -gt 0 ] || [ "$e7" -gt 0 ] || [ "$t6" -gt 0 ] || [ "$t7" -gt 0 ]; then
        p2d_ifail=1
        p2d_note="UISA_P2DDET errors/type_viol nonzero (p6 errors=$e6 tv=$t6; p7 errors=$e7 tv=$t7)"
      elif [ "$p2d_viol" -gt 0 ]; then
        p2d_ifail=1
        p2d_note="UISA_P2DDET VIOLATION lines present ($p2d_viol)"
      fi
      local ph pe pmissing
      read -r ph pe pmissing < <(p2d_pair_check "$simlog")
      if [ "$ph" -eq 0 ] || [ "$pe" -ne 0 ] || [ "$pmissing" != ok ]; then
        p2d_ifail=1
        p2d_note="${p2d_note}${p2d_note:+ ; }viq pairing have=$ph errors=$pe missing=$pmissing"
      fi
      local p2d_pviol; p2d_pviol="$(grep -c 'UISA_P2DPAIR VIOLATION' "$simlog" || true)"
      if [ "$p2d_pviol" -gt 0 ]; then
        p2d_ifail=1
        p2d_note="${p2d_note}${p2d_note:+ ; }UISA_P2DPAIR VIOLATION lines present ($p2d_pviol)"
      fi
      if [ "$p2d_ifail" -ne 0 ]; then
        printf '%s|%s|FAIL|p2ddet/viq pair gate failed p6[compares=%s errors=%s type_viol=%s] p7[compares=%s errors=%s type_viol=%s] %s (see %s)\n' \
          "$build" "$case" "$c6" "$e6" "$t6" "$c7" "$e7" "$t7" \
          "$p2d_note" "$simlog" > "$resultf"
        return
      fi
      local dnote="p2ddet p6[compares=$c6 errors=$e6 type_viol=$t6] p7[compares=$c7 errors=$e7 type_viol=$t7] viq_pair=ok"
      combined_note="${combined_note}${combined_note:+ | }${dnote}"
    fi

    printf '%s|%s|PASS|TEST PASS %s\n' "$build" "$case" "$combined_note" > "$resultf"
    return
  fi

  printf '%s|%s|PASS|run_case.report=TEST PASS\n' "$build" "$case" > "$resultf"
}

# ---------------------------------------------------------------------------
# Build all requested variants
# ---------------------------------------------------------------------------
for b in "${builds[@]}"; do
  case "$b" in
    default) build_default ;;
    p2parallel) build_p2 p2parallel 1 0 0 0 UISA_SHADOW UISA_P2 ;;
    p2switch)   build_p2 p2switch   1 0 0 0 UISA_SHADOW UISA_P2 UISA_P2_SWITCH ;;
    p2bparallel) build_p2 p2bparallel 1 1 0 0 UISA_SHADOW UISA_P2 UISA_P2B ;;
    p2bswitch)   build_p2 p2bswitch   1 1 0 0 UISA_SHADOW UISA_P2 UISA_P2_SWITCH UISA_P2B UISA_P2B_SWITCH ;;
    p2cparallel) build_p2 p2cparallel 1 1 1 0 UISA_SHADOW UISA_P2 UISA_P2B UISA_P2C ;;
    p2cswitch)   build_p2 p2cswitch   1 1 1 0 UISA_SHADOW UISA_P2 UISA_P2_SWITCH UISA_P2B UISA_P2B_SWITCH UISA_P2C UISA_P2C_SWITCH ;;
    # orthogonal pure-2b capability (not in default signoff matrix; P2B without P2)
    p2bonlyparallel) build_p2 p2bonlyparallel 0 1 0 0 UISA_SHADOW UISA_P2B ;;
    p2bonlyswitch)   build_p2 p2bonlyswitch   0 1 0 0 UISA_SHADOW UISA_P2B UISA_P2B_SWITCH ;;
    # orthogonal pure-2c capability (not in default signoff matrix; P2C without P2/P2B)
    p2conlyparallel) build_p2 p2conlyparallel 0 0 1 0 UISA_SHADOW UISA_P2C ;;
    p2conlyswitch)   build_p2 p2conlyswitch   0 0 1 0 UISA_SHADOW UISA_P2C UISA_P2C_SWITCH ;;
    p2dparallel) build_p2 p2dparallel 1 1 1 1 UISA_SHADOW UISA_P2 UISA_P2B UISA_P2C UISA_P2D ;;
    p2dswitch)   build_p2 p2dswitch   1 1 1 1 UISA_SHADOW UISA_P2 UISA_P2_SWITCH UISA_P2B UISA_P2B_SWITCH UISA_P2C UISA_P2C_SWITCH UISA_P2D UISA_P2D_SWITCH ;;
    *) echo "Unknown build '$b'" >&2; exit 2 ;;
  esac
done

# Smart Makefile CONVERT=../tests/bin/Srec2vmem: staged case dirs are one level
# below RUNROOT, so expose tests/ there.
ln -sfn "$SMART/tests" "$RUNROOT/tests"

# ---------------------------------------------------------------------------
# Run matrix
# ---------------------------------------------------------------------------
# Verilator -O0 sims are memory-bandwidth/latency bound: unbounded forking
# of the build x case matrix (up to ~90 concurrent Vtop instances) heavily
# oversubscribes the memory system and multiplies wall-clock per sim, which
# previously caused spurious SIM-TIMEOUT failures.  SIM_JOBS caps concurrent
# simulations; default keeps total load well under memory-bandwidth saturation.
SIM_JOBS="${SIM_JOBS:-6}"
info "running matrix with at most $SIM_JOBS concurrent simulations"
run_queue=()
for b in "${builds[@]}"; do
  for c in "${cases[@]}"; do
    run_queue+=("$b|$c")
  done
done
qi=0
declare -A active=()
while [ "$qi" -lt "${#run_queue[@]}" ] || [ "${#active[@]}" -gt 0 ]; do
  # Launch while slots are free.
  while [ "$qi" -lt "${#run_queue[@]}" ] && [ "${#active[@]}" -lt "$SIM_JOBS" ]; do
    IFS='|' read -r b c <<< "${run_queue[$qi]}"
    qi=$((qi+1))
    resultf="$LOGDIR/result_${b}__${c}"
    rm -f "$resultf" "$LOGDIR/cov_${b}__${c}" "$LOGDIR/covb_${b}__${c}"
    if [ "${BSTATUS[$b]}" != OK ]; then
      printf '%s|%s|%s|%s\n' "$b" "$c" "${BSTATUS[$b]}" "${BNOTE[$b]}" > "$resultf"
    else
      run_one "$b" "$c" &
      active[$!]=1
    fi
  done
  # Reap finished children.
  for pid in "${!active[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then
      wait "$pid" 2>/dev/null || true
      unset 'active[$pid]'
    fi
  done
  # If nothing could launch and nothing finished, block briefly.
  if { [ "$qi" -ge "${#run_queue[@]}" ] || [ "${#active[@]}" -ge "$SIM_JOBS" ]; } && [ "${#active[@]}" -gt 0 ]; then
    sleep 2
  fi
done

# ---------------------------------------------------------------------------
# Matrix-level detector coverage aggregate check (per OK P2 build)
# ---------------------------------------------------------------------------
rc=0
agg_note=""
for b in "${builds[@]}"; do
  [ "${BSTATUS[$b]}" = OK ] || continue
  if build_need_p2 "$b"; then
    agg_f=0; agg_p=0; any_cov=0
    reqf=0; reqp=0
    [ -n "$REQ_FORM_MASK_ENV" ] && reqf="$(to_int "$REQ_FORM_MASK_ENV")"
    [ -n "$REQ_PATH_MASK_ENV" ] && reqp="$(to_int "$REQ_PATH_MASK_ENV")"
    for c in "${cases[@]}"; do
      reqf=$(( reqf | $(to_int "$(case_req_form_mask "$c")") ))
      reqp=$(( reqp | $(to_int "$(case_req_path_mask "$c")") ))
      covf="$LOGDIR/cov_${b}__${c}"
      [ -f "$covf" ] || continue
      read -r fc pc < "$covf"
      agg_f=$(( agg_f | $(to_int "$fc") ))
      agg_p=$(( agg_p | $(to_int "$pc") ))
      any_cov=1
    done
    if [ "$any_cov" -eq 0 ] || [ $(( agg_f & reqf )) -ne "$reqf" ] || \
       [ $(( agg_p & reqp )) -ne "$reqp" ]; then
      rc=1
      agg_note="${agg_note}${b}: aggregate form_cov=$(printf '0x%x' "$agg_f") req=$(printf '0x%x' "$reqf") path_cov=$(printf '0x%x' "$agg_p") req=$(printf '0x%x' "$reqp"); "
    fi
  fi
  if build_need_p2b "$b"; then
    agg_f0=0; agg_f1=0; any_covb=0
    req0="$(to_int "$REQ_P2B_PIPE0_FORM_MASK")"
    req1="$(to_int "$REQ_P2B_PIPE1_FORM_MASK")"
    for c in "${cases[@]}"; do
      req0=$(( req0 | $(to_int "$(case_req_p2b_form_mask_p0 "$c")") ))
      req1=$(( req1 | $(to_int "$(case_req_p2b_form_mask_p1 "$c")") ))
      covbf="$LOGDIR/covb_${b}__${c}"
      [ -f "$covbf" ] || continue
      read -r cf0 cf1 cm0 cm1 < "$covbf"
      agg_f0=$(( agg_f0 | $(to_int "$cf0") ))
      agg_f1=$(( agg_f1 | $(to_int "$cf1") ))
      any_covb=1
    done
    if [ "$any_covb" -eq 0 ] || [ $(( agg_f0 & req0 )) -ne "$req0" ] || \
       [ $(( agg_f1 & req1 )) -ne "$req1" ]; then
      rc=1
      agg_note="${agg_note}${b}: aggregate p2b form_cov p0=$(printf '0x%x' "$agg_f0") req=$(printf '0x%x' "$req0") p1=$(printf '0x%x' "$agg_f1") req=$(printf '0x%x' "$req1"); "
    fi
  fi
  if build_need_p2c "$b"; then
    declare -A P2CCNT=()
    any_c2=0
    agg_c3=0; agg_c4=0
    for c in "${cases[@]}"; do
      simlog="$LOGDIR/${b}__${c}.sim.log"
      [ -f "$simlog" ] || continue
      any_c2=1
      while IFS= read -r line; do
        p2csite=""; p2cpipe=""; p2ccnt=""
        for tok in $line; do
          case "$tok" in
            site=*) p2csite="${tok#site=}" ;;
            pipe=*) p2cpipe="${tok#pipe=}" ;;
            count=*) p2ccnt="${tok#count=}" ;;
          esac
        done
        [ -n "$p2csite" ] || continue
        p2ckey="$p2csite"
        case "$p2cpipe" in pipe3|pipe4) p2ckey="$p2csite/$p2cpipe" ;; esac
        P2CCNT[$p2ckey]=$(( ${P2CCNT[$p2ckey]:-0} + $(to_dec "${p2ccnt:-0}") ))
      done < <(grep 'UISA_P2CPAIR FINAL' "$simlog" || true)
      while IFS= read -r line; do
        p2cpipe=""; p2ccnt=""
        for tok in $line; do
          case "$tok" in
            pipe=*) p2cpipe="${tok#pipe=}" ;;
            compares=*) p2ccnt="${tok#compares=}" ;;
          esac
        done
        case "$p2cpipe" in
          3) agg_c3=$(( agg_c3 + $(to_dec "${p2ccnt:-0}") )) ;;
          4) agg_c4=$(( agg_c4 + $(to_dec "${p2ccnt:-0}") )) ;;
        esac
      done < <(grep 'UISA_P2CDET FINAL' "$simlog" || true)
    done
    p2cpmiss=""
    for s in $P2C_REQ_PAIR_POS_SITES; do
      if [ "${P2CCNT[$s]:-0}" -le 0 ]; then p2cpmiss="$p2cpmiss $s"; fi
    done
    if [ "$any_c2" -eq 0 ] || [ -n "$p2cpmiss" ] || [ "$agg_c3" -le 0 ] || [ "$agg_c4" -le 0 ]; then
      rc=1
      agg_note="${agg_note}${b}: aggregate lsiq pair zero-count sites:${p2cpmiss:- none}; p2cdet compares p3=$agg_c3 p4=$agg_c4; "
    fi
  fi
  if build_need_p2d "$b"; then
    declare -A P2DCNT=()
    any_c2d=0
    agg_c6=0; agg_c7=0
    for c in "${cases[@]}"; do
      simlog="$LOGDIR/${b}__${c}.sim.log"
      [ -f "$simlog" ] || continue
      any_c2d=1
      while IFS= read -r line; do
        p2dq=""; p2dsite=""; p2dcnt=""
        for tok in $line; do
          case "$tok" in
            queue=*) p2dq="${tok#queue=}" ;;
            site=*) p2dsite="${tok#site=}" ;;
            count=*) p2dcnt="${tok#count=}" ;;
          esac
        done
        [ -n "$p2dq" ] && [ -n "$p2dsite" ] || continue
        p2dkey="$p2dq/$p2dsite"
        P2DCNT[$p2dkey]=$(( ${P2DCNT[$p2dkey]:-0} + $(to_dec "${p2dcnt:-0}") ))
      done < <(grep 'UISA_P2DPAIR FINAL' "$simlog" || true)
      while IFS= read -r line; do
        p2dpipe=""; p2dcnt=""
        for tok in $line; do
          case "$tok" in
            pipe=*) p2dpipe="${tok#pipe=}" ;;
            compares=*) p2dcnt="${tok#compares=}" ;;
          esac
        done
        case "$p2dpipe" in
          6) agg_c6=$(( agg_c6 + $(to_dec "${p2dcnt:-0}") )) ;;
          7) agg_c7=$(( agg_c7 + $(to_dec "${p2dcnt:-0}") )) ;;
        esac
      done < <(grep 'UISA_P2DDET FINAL' "$simlog" || true)
    done
    p2dpmiss=""
    for s in $P2D_REQ_PAIR_POS_SITES_VIQ0; do
      if [ "${P2DCNT[viq0/$s]:-0}" -le 0 ]; then p2dpmiss="$p2dpmiss viq0/$s"; fi
    done
    for s in $P2D_REQ_PAIR_POS_SITES_VIQ1; do
      if [ "${P2DCNT[viq1/$s]:-0}" -le 0 ]; then p2dpmiss="$p2dpmiss viq1/$s"; fi
    done
    if [ "$any_c2d" -eq 0 ] || [ -n "$p2dpmiss" ] || [ "$agg_c6" -le 0 ] || [ "$agg_c7" -le 0 ]; then
      rc=1
      agg_note="${agg_note}${b}: aggregate viq pair zero-count sites:${p2dpmiss:- none}; p2ddet compares p6=$agg_c6 p7=$agg_c7; "
    fi
  fi
done

# ---------------------------------------------------------------------------
# Summary table: builds x cases
# ---------------------------------------------------------------------------
echo
printf '%-12s %-24s %-20s %s\n' "BUILD" "CASE" "RESULT" "NOTE"
printf '%-12s %-24s %-20s %s\n' "-----" "----" "------" "----"
for b in "${builds[@]}"; do
  for c in "${cases[@]}"; do
    resultf="$LOGDIR/result_${b}__${c}"
    if [ -f "$resultf" ]; then
      row="$(cat "$resultf")"
    else
      row="$b|$c|FAIL|driver worker produced no result"
    fi
    IFS='|' read -r rb rcase st note <<< "$row"
    if [ "$st" = FAIL ]; then rc=1; fi
    printf '%-12s %-24s %-20s %s\n' "$rb" "$rcase" "$st" "$note"
  done
done
if [ -n "$agg_note" ]; then
  echo
  echo "MATRIX DETECTOR COVERAGE FAIL: $agg_note"
fi
exit "$rc"
