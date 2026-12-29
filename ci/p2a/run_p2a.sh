#!/bin/bash
# Pass 2a verification driver (S2 detector evidence / S4 branch stress / S6 matrix).
# Builds the Pass 2a matrix as separate Verilator obj_dirs:
#   default      : smart_run/work/obj_dir (reused baseline reference build)
#   p2parallel   : obj_dir_p2parallel  (+define+UISA_SHADOW +define+UISA_P2)
#   p2switch     : obj_dir_p2switch    (+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2_SWITCH)
# Until B1/B2 RTL exists, P2 builds fail on missing core/rtl/ct_idu_uop_p2map.v
# and are reported SKIP-NOT-IMPLEMENTED (not FAIL); if the mapper file exists
# and the build fails, it is a hard FAIL.
#
# Usage: ci/p2a/run_p2a.sh [case ...]
# Environment:
#   BUILDS="default p2parallel p2switch"  restrict builds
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
P2_MAPPER_FILE="$ROOT/core/rtl/ct_idu_uop_p2map.v"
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
    p2b_alu_matrix|p2b_muldiv_storm|p2b_aiq_fill|p2b_cmp_forms|p2b_dlb_pressure)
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
    p2b_alu_matrix|p2b_muldiv_storm|p2b_aiq_fill|p2b_cmp_forms|p2b_dlb_pressure)
                         echo 0x0 ;;
    *)            echo 0x0 ;;
  esac
}

mkdir -p "$WORK" "$RUNROOT" "$LOGDIR"
info() { echo "[p2a] $*"; }

to_int() {
  local v="$1"
  v="${v#0x}"; v="${v#0X}"
  [ -z "$v" ] && { echo 0; return; }
  printf '%d' "0x$v"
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
if [ -n "${BUILDS:-}" ]; then read -r -a builds <<< "$BUILDS"; else builds=(default p2parallel p2switch); fi

# ---------------------------------------------------------------------------
# Simulator builds
# ---------------------------------------------------------------------------
declare -A BSTATUS BNOTE

p2_extra_files() {
  local f
  local -A seen=()
  local out=()
  shopt -s nullglob
  for f in "$ROOT"/core/rtl/ct_idu_uop_p2*.v "$ROOT"/core/rtl/ct_idu_uop_*det*.v; do
    [ -f "$f" ] || continue
    [ -n "${seen[$f]:-}" ] && continue
    seen[$f]=1; out+=("$f")
  done
  shopt -u nullglob
  if [ ! -f "$P2_MAPPER_FILE" ]; then
    out+=("$P2_MAPPER_FILE")   # intentionally missing -> build fails -> SKIP
  fi
  printf '%s\n' "${out[@]}"
}

build_default() {
  local simlog="$LOGDIR/sim_build_default.log"
  cd "$WORK"
  if [ -x "$WORK/obj_dir/Vtop" ] && [ "$REBUILD_SIM" != 1 ]; then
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
    BSTATUS[default]=OK; BNOTE[default]="built obj_dir/Vtop"
  fi
}

build_p2() {
  local name="$1"; shift
  local defs="$*"
  local objdir="obj_dir_${name}"
  local simlog="$LOGDIR/sim_build_${name}.log"
  cd "$WORK"

  local map=()
  while IFS= read -r line; do [ -n "$line" ] && map+=("$line"); done < <(p2_extra_files)

  if [ -x "$WORK/$objdir/Vtop" ] && [ "$REBUILD_SIM" != 1 ] && [ -f "$P2_MAPPER_FILE" ]; then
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

  if ! "${cmd[@]}" > "$simlog" 2>&1; then
    if [ ! -f "$P2_MAPPER_FILE" ]; then
      BSTATUS[$name]=SKIP-NOT-IMPLEMENTED
      BNOTE[$name]="RTL not yet implemented: missing core/rtl/ct_idu_uop_p2map.v (verilator build failed; see $simlog)"
    else
      BSTATUS[$name]=FAIL
      BNOTE[$name]="verilator build failed with P2 mapper present (see $simlog)"
    fi
    return
  fi
  if [ ! -f "$P2_MAPPER_FILE" ]; then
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
  BSTATUS[$name]=OK
  BNOTE[$name]="built $objdir/Vtop"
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

  if [ "$build" != default ]; then
    local line compares errors typeviol formcov pathcov viol
    # Multi-instance aggregation: the tb instantiates duplicated core logic
    # (each monitor emits one FINAL line per instance; idle duplicates print
    # zeros). compares/errors/type_viol SUM across instances; coverages OR.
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
    icmp="$(to_int "$compares")"; ierr="$(to_int "$errors")"
    itv="$(to_int "$typeviol")"; ifc="$(to_int "$formcov")"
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
      # Contract §5 amendment (2026-12-29, see INTEGRATION2-CONTRACT §4.4 and
      # B2-NOTES §5): p2det cannot observe bypass/entry/replay, so path_cov may
      # be 0 by design. Fall back to B1 pairing evidence: all four pairing
      # sites (bypass|entry|issue|freeze) present with errors=0, plus a positive
      # replay coverage count line.
      local pline site err seen_bypass=0 seen_entry=0 seen_issue=0
      local seen_freeze=0 pair_err=0
      while IFS= read -r pline; do
        site="$(printf '%s\n' "$pline" | sed -n 's/.*site=\([^ ]*\).*/\1/p')"
        err="$(printf '%s\n' "$pline" | sed -n 's/.*errors=\([0-9]*\).*/\1/p')"
        case "$site" in
          bypass) seen_bypass=1 ;;
          entry) seen_entry=1 ;;
          issue) seen_issue=1 ;;
          freeze) seen_freeze=1 ;;
        esac
        [ -n "$err" ] && [ "$err" -ne 0 ] && pair_err=1
      done < <(grep 'UISA_P2PAIR FINAL' "$simlog" || true)
      local replay_ok=0
      if grep -Ei 'UISA_P2PAIR.*replay|replay.*(count|cov)=' "$simlog" \
         | grep -Eq '(count|cov)=((0x)?[1-9a-fA-F][0-9a-fA-F]*)' ; then
        replay_ok=1
      fi
      if [ "$pair_err" -ne 0 ] || [ "$seen_bypass" -eq 0 ] || \
         [ "$seen_entry" -eq 0 ] || [ "$seen_issue" -eq 0 ] || \
         [ "$seen_freeze" -eq 0 ] || [ "$replay_ok" -eq 0 ]; then
        ifail=1
        path_note="path_cov=$pathcov req=$(printf '0x%x' "$reqp") (B1 pairing/replay evidence missing: bypass=$seen_bypass entry=$seen_entry issue=$seen_issue freeze=$seen_freeze pair_err=$pair_err replay=$replay_ok)"
      else
        eff_pc=$(( ipc | reqp ))
        path_note="path_cov=$pathcov req=$(printf '0x%x' "$reqp") (satisfied via B1 pairing/replay evidence)"
      fi
    fi
    printf '%s 0x%x\n' "$formcov" "$eff_pc" > "$covf"
    if [ "$ifail" -ne 0 ]; then
      printf '%s|%s|FAIL|detector gate failed compares=%s errors=%s type_viol=%s form_cov=%s(req=%s) %s viol=%s (see %s)\n' \
        "$build" "$case" "$compares" "$errors" "$typeviol" "$formcov" "$(printf '0x%x' "$reqf")" \
        "$path_note" "$viol" "$simlog" > "$resultf"
      return
    fi
    printf '%s|%s|PASS|TEST PASS compares=%s errors=%s type_viol=%s form_cov=%s %s\n' \
      "$build" "$case" "$compares" "$errors" "$typeviol" "$formcov" "$path_note" > "$resultf"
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
    p2parallel) build_p2 p2parallel UISA_SHADOW UISA_P2 ;;
    p2switch) build_p2 p2switch UISA_SHADOW UISA_P2 UISA_P2_SWITCH ;;
    *) echo "Unknown build '$b'" >&2; exit 2 ;;
  esac
done

# Smart Makefile CONVERT=../tests/bin/Srec2vmem: staged case dirs are one level
# below RUNROOT, so expose tests/ there.
ln -sfn "$SMART/tests" "$RUNROOT/tests"

# ---------------------------------------------------------------------------
# Run matrix
# ---------------------------------------------------------------------------
pids=()
for b in "${builds[@]}"; do
  for c in "${cases[@]}"; do
    resultf="$LOGDIR/result_${b}__${c}"
    rm -f "$resultf" "$LOGDIR/cov_${b}__${c}"
    if [ "${BSTATUS[$b]}" != OK ]; then
      printf '%s|%s|%s|%s\n' "$b" "$c" "${BSTATUS[$b]}" "${BNOTE[$b]}" > "$resultf"
    else
      run_one "$b" "$c" &
      pids+=("$!")
    fi
  done
done
for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done

# ---------------------------------------------------------------------------
# Matrix-level detector coverage aggregate check (per OK P2 build)
# ---------------------------------------------------------------------------
rc=0
agg_note=""
for b in "${builds[@]}"; do
  [ "${BSTATUS[$b]}" = OK ] || continue
  case "$b" in default) continue ;; esac
  agg_f=0; agg_p=0; any_cov=0
  for c in "${cases[@]}"; do
    covf="$LOGDIR/cov_${b}__${c}"
    [ -f "$covf" ] || continue
    read -r fc pc < "$covf"
    agg_f=$(( agg_f | $(to_int "$fc") ))
    agg_p=$(( agg_p | $(to_int "$pc") ))
    any_cov=1
  done
  reqf="$(to_int "$REQ_FORM_MASK")"; reqp="$(to_int "$REQ_PATH_MASK")"
  if [ "$any_cov" -eq 0 ] || [ $(( agg_f & reqf )) -ne "$reqf" ] || \
     [ $(( agg_p & reqp )) -ne "$reqp" ]; then
    rc=1
    agg_note="${agg_note}${b}: aggregate form_cov=$(printf '0x%x' "$agg_f") req=$(printf '0x%x' "$reqf") path_cov=$(printf '0x%x' "$agg_p") req=$(printf '0x%x' "$reqp"); "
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
