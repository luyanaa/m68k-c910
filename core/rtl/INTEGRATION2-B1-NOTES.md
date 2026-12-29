# Pass 2a Lane B1 — BIQ pipe2 exec payload transport notes

Date: 2026-12-29
Scope: transport the 57-bit `UISA_P2X` pipe2 execute payload from the Pass-1
shadow chain through IR→IS→BIQ→RF pipe2 register, bit-exact aligned to the
legacy opcode lifecycle.  Every vendor edit is additive and gated by
`` `ifdef UISA_P2 `` (nested `` `ifdef UISA_P2_SWITCH `` only for the RF output
mux).  Default-build vendor token stream is unchanged (see validation §E).

## 1. Vendor files modified

| File | +/- | Hunk purposes |
|---|---:|---|
| `ct_idu_top.v` | +77/-0 (plus integration-lane hunks) | `uisa_defs.v` include under `UISA_P2`; 8 sibling wire declarations; ifdef port connections to `is_dp` (4 IR payload slots + 3 BIQ create/bypass payloads), `is_biq` (3 create/bypass inputs + issue read output), `rf_dp` (issue read payload + `ctrl_rf_pipe2_inst_vld`); 4-slot P2X projection slice of Pass-1 `uisa_shadow_luop0..3`. |
| `ct_idu_is_dp.v` | +184/-0 | Sibling input/output ports; internal p2x regs/wires; 4 IR→IS shift muxes (`ctrl_xx_is_inst0_sel` / `ctrl_xx_is_inst_sel`, identical to legacy `is_instN_create_data`); sibling payload ports on the 4 `ct_idu_is_pipe_entry` instances; 4→2 BIQ create0/create1 selection muxes (`ctrl_dp_is_dis_biq_create0/1_sel`); gateclk-qualified `dp_biq_create0/1_p2x` and `dp_biq_bypass_p2x`; inline `site=is_mux` pairing assertion. |
| `ct_idu_is_pipe_entry.v` | +28/-0 | Sibling `x_create_p2x`/`x_read_p2x` ports; `entry_p2x` register clocked by existing `create_clk` with identical `x_create_dp_en` qualification and reset/hold shape as `entry_opcode`; sibling read output. |
| `ct_idu_is_biq.v` | +423/-0 | Sibling input/output ports; internal create_p2x regs, entry read_p2x wires, issue/bypass assertion state; 12 per-entry create payload selectors using the same `biq_entry_create_sel[N]` condition as legacy `biq_entryN_create_data`; 57-bit create/bypass ports on all 12 `ct_idu_is_biq_entry` instances; 12:1 issue read payload mux using `biq_entry_issue_en` + bypass select using `biq_create_bypass_empty`; inline `site=issue`, `site=bypass`, and `site=replay` pairing assertions/counts. |
| `ct_idu_is_biq_entry.v` | +96/-0 | Sibling `x_create_p2x`/`x_read_p2x` ports; `p2x` register on existing `create_clk` with identical `x_create_dp_en` qualification as `opcode` (flush clears valid only, data persists); sibling read assign; inline `site=entry` and `site=freeze` pairing assertions. |
| `ct_idu_rf_dp.v` | +84/-0 | Sibling ports `biq_dp_issue_read_p2x`, `ctrl_rf_pipe2_inst_vld`; sibling `rf_pipe2_p2x` register on existing `rf_pipe2_clk` with identical `biq_xx_issue_en` qualification/reset shape as `rf_pipe2_data`; ifdef block instantiating `ct_idu_uop_p2map` (`x_ct_idu_uop_p2map`) and `ct_idu_uop_p2det` (`x_ct_idu_uop_p2det`); `UISA_P2_SWITCH ? uop : legacy` final mux; `idu_iu_rf_pipe2_func/offset` assign wrapped in `ifdef UISA_P2` with legacy direct assign kept verbatim in the `else` branch. |

No `ct_idu_ir_dp.v`, `ct_idu_ir_ctrl.v`, or `ct_idu_rf_ctrl.v` edits were
needed.  No `core/rtl` module was modified (p2map/p2det used as frozen in
`INTEGRATION2-CONTRACT.md` §4.4).

## 2. Transport path and lifecycle alignment

1. **Source projection (ct_idu_top).** The Pass-1 `ct_idu_uop_pack` already
   registers `shadow_luop0..3` on `!ctrl_ir_stall` in lockstep with the legacy
   178-bit IR word (`ct_idu_ir_dp.v:1320-1341`).  In a new `ifdef UISA_P2`
   block in `ct_idu_top`, each slot is sliced by field name:

   ```
   uisa_p2_irN = {luop[UISA_LUOP_IMM], luop[UISA_LUOP_ATTRIBUTES],
                  luop[UISA_LUOP_FUNCTION_ID], luop[UISA_LUOP_OP_CLASS]}
   ```

   yielding the 57-bit `UISA_P2X` LSB-first layout (`op_class[4:0]`,
   `function_id[12:5]`, `attributes[24:13]`, `imm[56:25]`).  No packer change.

2. **IR→IS staging (is_dp + is_pipe_entry).** The legacy 271-bit IS pipeline
   entry (`ct_idu_is_pipe_entry`) and its shift muxes (`is_instN_create_data`)
   are replicated bit-for-bit for the payload sibling using the same
   `ctrl_xx_is_inst0_sel` / `ctrl_xx_is_inst_sel` selects, `create_clk`, and
   `x_create_dp_en` enable.  This stage was required to keep payload aligned
   with the opcode/IS word; see §4 findings.

3. **IS→BIQ create (is_dp).** The 4→2 BIQ create0/create1 muxes for payload use
   the same `ctrl_dp_is_dis_biq_create0/1_sel` as `is_biq_create0/1_data`.
   `dp_biq_create0/1_p2x` are gated by `ctrl_biq_create0/1_gateclk_en` exactly
   like `dp_biq_create0/1_data`; `dp_biq_bypass_p2x` derives from
   `is_biq_create0_p2x` exactly like `dp_biq_bypass_data`.

4. **BIQ entries (is_biq + biq_entry).** All 12 instances receive a sibling
   `x_create_p2x` selected with the same `biq_entry_create_sel[N]` as the
   legacy create data.  Inside each entry, `p2x` is registered by `create_clk`
   on `x_create_dp_en` (same as `opcode`), resets with `cpurst_b` to 0, holds
   otherwise, and is never cleared by flush (flush clears `vld` only).  Read
   output is exported as `x_read_p2x`.

5. **BIQ issue/bypass (is_biq).** Entry read payload mux uses the same
   `biq_entry_issue_en[11:0]` case; empty-queue bypass uses the same
   `biq_create_bypass_empty` select.  Both `biq_dp_issue_read_p2x` and the
   legacy `biq_dp_issue_read_data` have identical select expressions.

6. **RF pipe2 boundary (rf_dp).** `rf_pipe2_p2x` registers on `rf_pipe2_clk`
   with `biq_xx_issue_en`, reset to 0, hold otherwise, mirroring
   `rf_pipe2_data`.  `ct_idu_uop_p2map` consumes `rf_pipe2_p2x`;
   `ct_idu_uop_p2det` receives legacy decoder outputs, mapper outputs, final
   mux outputs, `issue_vld`, `flush = rtu_idu_flush_fe | rtu_idu_flush_is`, and
   `legacy_opcode = rf_pipe2_data[31:0]` (`BIQ_OPCODE=31`).  Final outputs:
   `UISA_P2_SWITCH ? uop : legacy`; under `UISA_P2` the
   `idu_iu_rf_pipe2_func/offset` assigns use the final mux, with the original
   direct assigns preserved in the `else` branch.

## 3. Pairing assertions (U2)

All counters/displays are inside `ifdef UISA_P2`; each `$display` is capped at
64 violations per site and each site emits a `final` summary line in the frozen
format.

| Site | Location | Check |
|---|---|---|
| `is_mux` | `ct_idu_is_dp.v` | When `ctrl_biq_create0/1_dp_en` active, selected create payload equals `is_instN_read_p2x` for the slot named by `ctrl_dp_is_dis_biq_create0/1_sel`; ignored during `rtu_idu_flush_fe|is`. |
| `entry` | `ct_idu_is_biq_entry.v` | After a cycle with `x_create_dp_en`, stored `p2x` equals the sampled `x_create_p2x` (same enable as opcode). |
| `bypass` | `ct_idu_is_biq.v` | When `biq_bypass_en`, `dp_biq_bypass_p2x == dp_biq_create0_p2x`. |
| `issue` | `ct_idu_is_biq.v` | When `biq_xx_issue_en` (not flushing), `biq_dp_issue_read_p2x` equals the entry selected by `biq_entry_issue_en`, or `dp_biq_bypass_p2x` when `biq_create_bypass_empty`. |
| `freeze` | `ct_idu_is_biq_entry.v` | While `frz` is held without create/frz_clr, `p2x` read payload is stable cycle-to-cycle. |
| `replay` | `ct_idu_is_biq.v` | **Proxy chosen:** per-entry `uisa_p2_entry_replay_seen[11:0]` sticky bit in `ct_idu_is_biq.v`; set when the entry is observed frozen (`biq_entryN_vld && !biq_entryN_vld_with_frz`) or on launch-fail clear (`biq_entryN_frz_clr`), cleared on `biq_entry_create_en[N]`, `flush`, or when counted at issue. `uisa_p2pair_replay_count` increments when `biq_xx_issue_en` selects an entry whose sticky bit was already set (i.e. entry did not issue cleanly on first attempt). Emits frozen line `UISA_P2PAIR FINAL site=replay count=<n> errors=0`; no independent violation is derivable from this proxy, so `errors` stays 0. |

Emissions: `UISA_P2PAIR VIOLATION site=<site> ...` and
`UISA_P2PAIR FINAL site=<site> errors=<n>` (plus the frozen
`UISA_P2PAIR FINAL site=replay count=<n> errors=0` line).  Because all 12
`biq_entry` instances instantiate the entry/freeze checks, there are 12 `FINAL`
lines for `site=entry` and 12 for `site=freeze` with identical format; B3
should sum per-site error counts across lines.

## 4. Contract findings / deviations (reported, not improvised)

1. **`ctrl_rf_pipe2_inst_vld` is not a port of `ct_idu_rf_dp`.** It is an
   internal wire of `ct_idu_rf_ctrl` (`ct_idu_rf_ctrl.v:506,912`).  To avoid
   editing `ct_idu_rf_ctrl.v`, B1 used the existing top-level wire
   `idu_iu_rf_bju_gateclk_sel`, which is driven by
   `assign idu_iu_rf_bju_gateclk_sel = ctrl_rf_pipe2_inst_vld;`
   (`ct_idu_rf_ctrl.v:1437`), and connected it to a new `ifdef UISA_P2` input
   port named `ctrl_rf_pipe2_inst_vld` on `ct_idu_rf_dp`.  It is the same
   signal and same cycle as contracted.
2. **IS stage payload staging required `ct_idu_is_pipe_entry.v`.** Contract §3
   step 1 names the IR register (already present in the Pass-1 packer), and
   step 2 names the 4→2 BIQ mux; between them the legacy opcode traverses the
   IR→IS shift mux and `ct_idu_is_pipe_entry` 271-bit register.  Without a
   sibling there, payload and opcode would misalign on shifted/split dispatch.
   This file was already listed in the B1 write scope as "only if required".
3. **Added sibling registers reset to 0 with `cpurst_b`** to mirror the exact
   reset shape of `entry_opcode`/`opcode`/`rf_pipe2_data`.  Contract says "no
   reset needed" (data only observed when valid); resetting to 0 is harmless
   and matches the legacy register templates; no flush clears data.
4. **p2det flush behavior is owned by B2.** The frozen skeleton in
   `core/rtl/ct_idu_uop_p2det.v` keeps counters cumulative across `flush` and
   only combinationally masks compare-enable, while contract §5 describes
   `rtu_idu_flush_fe/is` masking compares combinationally (contract amended 2026-12-29: counters are cumulative evidence, never reset on flush).  B1 only wires the frozen
   `flush` port as contracted and did not modify `core/rtl`.
5. **`UISA_P2X_WIDTH` and `UISA_LUOP_*` macros require leading backticks**
   (`UISA_DEFS` uses Verilog-2001 macro declarations); the top uses
   `` [`UISA_P2X_WIDTH-1:0] `` and field slices inside part-selects.

## 5. Self-audit (payload is pure data)

Grep audit of all added lines shows payload bits are consumed only by:
- payload-to-payload transport (`*_p2x` assignments, shift muxes, create/issue/
  bypass muxes, payload registers),
- `ct_idu_uop_p2map` / `ct_idu_uop_p2det` at the contracted RF boundary,
- the `UISA_P2_SWITCH` final mux driving `idu_iu_rf_pipe2_func/offset`,
- U2 assertion comparators (display/counters only; no functional fanout).
No dependency-, ready-, issue-, stall-, or control-generating logic reads
payload bits; legacy `BIQ_WIDTH` layouts and all legacy packed vectors are
untouched.

## 6. Validation evidence

Commands run from `/home/yanlu/m68k-c910` (TMPDIR on disk to avoid `/tmp`
tmpfs exhaustion from concurrent lane builds; no RTL/CI change):

- **(a) default build:** `REBUILD_SIM=1 ci/baseline/run_baseline.sh`
  -> **exit 0**.  `hello_world` PASS and `ISA_IMAC` PASS (`ci/baseline/logs/*.report`
  = `TEST PASS`, `run_baseline.stdout` reports both PASS).
  Netlist-identity evidence: no netlist comparison script exists in `ci/`;
  proven by Verilator `-E` default (no-define) preprocessed non-blank token
  comparison of all 6 modified vendor files vs `HEAD` — all identical (the
  only `HEAD` delta in `ct_idu_top.v` is the concurrently-edited
  `UISA_SHADOW` monitor block, not B1).  See §4/§5 of notes.
- **(b) shadow build/run:** `REBUILD_SIM=1 ci/shadow/run_shadow.sh
  hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER` -> simulator **build exit 0**;
  `hello_world` PASS (total_valid=3992 err=0), `csr` PASS (103/0),
  `ISA_AMO` PASS (23550/0), `ISA_BARRIER` PASS (9078/0).  `ISA_IMAC` reported
  `TEST FAIL` (monitor still `total_valid=3453 error_count=0 divergence=0`).
  Cause isolated to concurrent non-B1 change: `ci/floor/preprocess_asm.py`
  (modified by floor lane during this run) now prepends `.option arch, +zfh`
  to staged `ct_imac_smoke.s`, producing a different ELF; the same failure is
  visible in lane-B's `ci/shadow/logs_laneb/ISA_IMAC.result`.  Our 6 vendor
  files with `+define+UISA_SHADOW` preprocess identically to `HEAD` (except
  top's concurrent `UISA_SHADOW` monitor block), and default baseline passes.
  No B1 `UISA_P2` code is active in shadow builds.
- **(c) p2 compile-only elaboration:** Verilator `-cc --exe --top-module top
  -O0 --x-assign 0 -Wno-fatal --no-timing +define+NO_DUMP
  +define+UISA_SHADOW +define+UISA_P2 +incdir+core/generated -f
  ../logical/filelists/sim_verilator.fl core/rtl/{ct_idu_uop_rv64,ct_idu_uop_pack,ct_idu_uop_mon,ct_idu_uop_p2map,ct_idu_uop_p2det}.v`
  (from `smart_run/work`) -> **exit 0**; same with `+define+UISA_P2_SWITCH`
  -> **exit 0**.  Elaboration succeeded after adding the `site=replay` block.
- **(d) new-module instantiation lint:** `ct_idu_uop_p2map` /
  `ct_idu_uop_p2det` instantiations produce no warnings/errors in either compile
  log; B1 edits produce no width/implicit/latch warnings (only pre-existing
  vendor `TIMESCALEMOD` and `ct_idu_is_pipe_entry.v:183 entry_expt`
  MULTIDRIVEN warnings, unchanged from vendor).
- **(e) self-audit:** grep of added lines shows payload feeds only payload
  transport, mapper/detector at the RF boundary, `UISA_P2_SWITCH` final
  output mux, and assertion comparators; no dependency/ready/issue/control
  logic reads payload.  Clean.

## 7. Known gaps / notes for B3

- Runtime execution of p2-parallel / p2-switch is B3's matrix (B1 delivered
  compile-only elaboration + structural assertions).
- `ISA_IMAC` shadow-script failure under the concurrently-modified
  `ci/floor/preprocess_asm.py` is external (not B1); rerun after floor lane
  settles or use baseline-preprocessed input to confirm.
- B3 should sum `site=entry`/`site=freeze` `FINAL` lines across the 12 entry
  instances; `site=replay` is emitted once from `ct_idu_is_biq`.
