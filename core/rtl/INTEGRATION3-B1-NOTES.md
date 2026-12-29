# Pass 2b Lane B1 — AIQ0/AIQ1 P2BX payload transport notes

Date: 2026-12-29
Contract: `core/rtl/INTEGRATION3-CONTRACT.md` v1.0 (§2 frozen 84-bit P2BX
layout, §3 transport, §11 module ports).
Generator: `core/generator/vendor_surgery.py` (`--queue all`, `--check`
validates the applied final state for all 8 touched vendor files).

## 0. Structural decision — IS staging chain (contract item 5)

**Decision: (b) add a parallel 84-bit `x_create_p2b` / `x_read_p2b` sibling
chain in the *same* four shared `ct_idu_is_pipe_entry` instances; keep the
existing 57-bit `x_create_p2x` / `x_read_p2x` BIQ staging chain untouched.**

Evidence / rationale:
* `ct_idu_is_pipe_entry` in `ct_idu_is_dp.v` is instantiated 4× generically
  (`x_ct_idu_is_dp_inst0..3`) and serves both BIQ and AIQ dispatch slots
  (`is_dp` selects each queue via `ctrl_dp_is_dis_*_sel`).  There is no
  per-queue pipe_entry instance.  Therefore a second sibling register in the
  same module instance is the minimal shared staging path for AIQ0/AIQ1.
* The 2a 57-bit P2X view is **not a contiguous bit-slice** of the 84-bit P2BX
  superset: P2X = `{imm[31:0], attributes[11:0], function_id[7:0],
  op_class[4:0]}` while P2BX = `{attributes[11:0], pc_src, imm_kind[1:0],
  imm[31:0], result_mode[3:0], operand_size[3:0], ext_func[15:0],
  function_id[7:0], op_class[4:0]}`.  The only contiguous common slice is
  `[12:0]` (function_id+op_class); imm and attributes move bit positions.
  Widening the existing 2a port to 84 bits would therefore force:
  (1) conditional port/register width changes across every 2a block
  (`pipe_entry`, `is_dp` shift muxes, BIQ create muxes),
  (2) a re-slicing/re-assembly projection at every BIQ boundary, and
  (3) alteration of committed 2a code tokens.
  That is strictly more invasive and risks a 2a regression (the hard boundary
  says "DO NOT regress any UISA_P2 logic").
* Option (b) keeps the 2a 57-bit blocks byte-identical (no-define preprocess
  of all 8 touched files remains token-identical to HEAD) while the **projection
  happens once at the ID→IR boundary** in `ct_idu_top.v`: `uisa_p2_irN`
  (2a P2X view) and `uisa_p2b_irN` (2b P2BX view) are both assembled by
  field-name concat from the same registered `uisa_shadow_luopN` buses.
  Downstream, P2X and P2BX stage through the same four `pipe_entry` instances
  in parallel sibling ports/registers; each queue consumes its own view.
* Both views therefore derive from the single shadow canonical superset; the
  84-bit P2BX stored by `entry_p2b` is itself a canonical superset that can
  serve both AIQ0 and AIQ1 (single shared chain, not two per-queue copies).
  A future cleanup can collapse P2X onto P2BX views once 2a code churn is
  acceptable; B1 does not alter 2a.

## 1. Edit inventory

All additions are gated by `` `ifdef UISA_P2B `` (switch mux inside
`` `ifdef UISA_P2B_SWITCH ``); all new blocks are bracketed by DO-NOT-EDIT
marker comments inside their ifdef.  Existing 2a `UISA_P2` blocks were not
edited.

| File | New sites | Purpose |
|---|---:|---|
| `ct_idu_top.v` | 8 Pass-2b sites (+7 reproduced Pass-2a/shadow legacy sites) | `uisa_p2b_ir0..3` P2BX projection from `uisa_shadow_luop0..3`; top wires for AIQ0/AIQ1 bypass/create0/create1/issue_read; connections to `is_dp`, `is_aiq0`, `is_aiq1`, `rf_dp`; `UISA_P2B` include of `uisa_defs.v` |
| `ct_idu_is_pipe_entry.v` | 4 new P2B sites | parallel `x_create_p2b` / `x_read_p2b` [83:0] ports, `entry_p2b` register on existing `create_clk`/`x_create_dp_en`, read assign |
| `ct_idu_is_dp.v` | 16 new P2B sites | `dp_ir_inst0..3_p2b` inputs, 4 IR→IS P2BX shift muxes following legacy `ctrl_xx_is_inst*_sel`, pipe_entry `.x_create_p2b/.x_read_p2b` connections, 4× 4→2 create muxes following `ctrl_dp_is_dis_aiq{0,1}_create{0,1}_sel`, gated create outputs, ungated bypass outputs, per-queue `site=is_mux` assertions/FINALs |
| `ct_idu_is_aiq0.v` | 22 sites | ports/decls, 8 entry create payload selectors following `aiq0_entry_create_sel[7:0]`, 8:1 issue read mux (`8'h01..8'h80`) + bypass, issue/bypass/replay assertions, 8-entry aggregated entry/freeze sums, one FINAL per site with `queue=aiq0`, 8 entry instance port connections (create/read/counter exports) |
| `ct_idu_is_aiq0_entry.v` | 6 sites | `x_create_p2b`/`x_read_p2b` + 4 counter export ports, `p2b` register on `create_clk`/`x_create_dp_en` (same as opcode), entry/freeze assertions; AIQ0 freeze priority (`x_issue_en` before `x_frz_clr`) reflected in freeze hold expression |
| `ct_idu_is_aiq1.v` | 22 sites | same as AIQ0 for `aiq1` (queue=aiq1) |
| `ct_idu_is_aiq1_entry.v` | 6 sites | same as AIQ0 entry; AIQ1 freeze priority (`x_frz_clr` before `x_issue_en`) reflected in hold expression |
| `ct_idu_rf_dp.v` | 22 new P2B sites (+7 existing 2a sites reproduced) | pipe0/pipe1 P2B ports (`aiq{0,1}_dp_issue_read_p2b`, `ctrl_rf_pipe{0,1}_inst_vld`), `rf_pipe{0,1}_p2b` staging registers on `rf_pipe{0,1}_clk`/`aiq{0,1}_xx_issue_en`, `ct_idu_uop_p0map/p1map` instances, switch mux (`UISA_P2B_SWITCH`), `ct_idu_uop_p0det/p1det` instances, downstream output/functional-assignment wraps |

### Payload projection (`ct_idu_top.v`)

P2BX field concat (MSB→LSB) verified against contract §2 and generated
`core/generated/uisa_defs.v` `UISA_LUOP_*` macros (widths sum to 84):
`{UISA_LUOP_ATTRIBUTES[11:0], UISA_LUOP_PC_SRC, UISA_LUOP_IMM_KIND[1:0],
UISA_LUOP_IMM[31:0], UISA_LUOP_RESULT_MODE[3:0],
UISA_LUOP_OPERAND_SIZE[3:0], UISA_LUOP_EXT_FUNC[15:0],
UISA_LUOP_FUNCTION_ID[7:0], UISA_LUOP_OP_CLASS[4:0]}` →
bit map `[4:0] op_class`, `[12:5] function_id`, `[28:13] ext_func`,
`[32:29] operand_size`, `[36:33] result_mode`, `[68:37] imm`,
`[70:69] imm_kind`, `[71] pc_src`, `[83:72] attributes`.  Each `uisa_p2b_irN`
is projected directly from `uisa_shadow_luopN` exactly as Pass 2a projected
`uisa_p2_irN`; no new packing stage.

### RF boundary wiring (`ct_idu_rf_dp.v`)

* **pipe0 mapper** `ct_idu_uop_p0map` (`x_ct_idu_uop_p0map`): `.p2bx` =
  `rf_pipe0_p2b[83:0]`, `.expt_vld` = `pipe0_decd_expt_vld` (verified this is
  assigned from `rf_pipe0_data[AIQ0_EXPT_VLD]` at legacy line 2232), outputs
  `eu_sel[3:0]`, `func[4:0]`, `imm[5:0]`, `sel[20:0]`, `src1_imm[63:0]`,
  `type_viol`.
* **pipe1 mapper** `ct_idu_uop_p1map` (`x_ct_idu_uop_p1map`): same plus
  `mult_func[7:0]`, no `expt_vld` per §11.
* **Mux semantics**: `uisa_p2b_aiq{0,1}_final_*` = legacy
  `pipe{0,1}_decd_*` by default (parallel build), and `uop_*` when
  `UISA_P2B_SWITCH` defined; mirrors 2a `rf_pipe2` final mux.
* **Detectors** `ct_idu_uop_p0det` / `p1det` instantiated with frozen §11
  port names; pipe0 adds `expt_vld` and `src1_vld =
  rf_pipe0_data[AIQ0_SRC1_VLD]`; pipe1 adds `*_mult_func[7:0]` trio and
  `src1_vld = rf_pipe1_data[AIQ1_SRC1_VLD]`.  `flush =
  rtu_idu_flush_fe || rtu_idu_flush_is` combinationally; counters cumulative.
* **`issue_vld` strobe** uses new inputs `ctrl_rf_pipe0_inst_vld` /
  `ctrl_rf_pipe1_inst_vld` on `ct_idu_rf_dp`, wired at top to
  `idu_iu_rf_pipe0_cbus_gateclk_sel` / `idu_iu_rf_pipe1_cbus_gateclk_sel`.
  **Verification:** `ct_idu_rf_ctrl.v:1416` assigns
  `idu_iu_rf_pipe0_cbus_gateclk_sel = ctrl_rf_pipe0_inst_vld`, and
  `ct_idu_rf_ctrl.v:1431` assigns
  `idu_iu_rf_pipe1_cbus_gateclk_sel = ctrl_rf_pipe1_inst_vld`; those are the
  `rf_pipe{0,1}_inst_vld` registered launch-attempt strobes (not pipedown),
  identical in role to Pass 2a's `idu_iu_rf_bju_gateclk_sel =
  ctrl_rf_pipe2_inst_vld` (`ct_idu_rf_ctrl.v:1437`).  `gateclk_sel` outputs
  were avoided because they are `eu_gateclk_sel`, not the inst_vld strobe.
* **Downstream consumption cutover**: under `UISA_P2B`, the legacy decoder
  dependency points in rf_dp are wrapped so both parallel and switch builds
  consume `final_*` mux outputs:
  * `dp_ctrl_rf_pipe{0,1}_eu_sel` ← final_eu_sel;
  * `rf_pipe{0,1}_src1_data` imm branch ← final_src1_imm (and
    `final_src1_imm` added to the combinational always sensitivity list under
    `UISA_P2B`);
  * `idu_iu_rf_pipe0_func`, `idu_iu_rf_pipe0_imm`,
    `idu_iu_rf_pipe0_rslt_sel`, `idu_iu_rf_pipe0_special_imm`,
    `idu_cp0_rf_func`; `idu_iu_rf_pipe1_func`, `idu_iu_rf_pipe1_imm`,
    `idu_iu_rf_pipe1_mult_func`, `idu_iu_rf_pipe1_rslt_sel`.
  Default (no-define) build keeps the original direct assigns verbatim in
  the `else` branches.
* Detector instances are elaboration-only test stubs in `/tmp` during B1;
  final tree references the real frozen module names `ct_idu_uop_p0map`,
  `p1map`, `p0det`, `p1det`.

### AIQ pairing evidence

Per queue and site, one aggregated FINAL line, format
`UISA_P2PAIR FINAL queue=<aiq0|aiq1> site=<name> count=<n> errors=<n>`
(plus `via_bypass`/`via_entry` on site=issue as in 2a).  Sites:
`is_mux` in `ct_idu_is_dp` (one FINAL per queue); `entry`, `freeze`, `issue`,
`bypass`, `replay` in AIQ IQ modules (entry/freeze counters exported from all
8 entry instances and summed once in the IQ, no per-instance FINALs).  All
comparisons use 4-state `!==`; event counters are quantified (issue/bypass
split, replay hit count).  Existing 2a BIQ lines untouched.

## 2. Generator / check behavior

* `python3 core/generator/vendor_surgery.py --check` (default `--queue all`)
  regenerates all 8 files from `vendor-openc910-baseline` and compares
  byte-exactly against the working tree.  Exit 0 = committed/applied state
  matches generator; drift/missing/ambiguous anchor = nonzero with file:site
  and line(s).
* `--queue biq` retains the original 2a-only 5-file reproduction mode.
* New Pass-2b blocks have `markers=True` by default; `--markers off` emits
  unmarked blocks (not used for committed state).
* Legacy 2a + Pass-1 shadow top blocks are reproduced in `_top_sites()` so
  `--check` is strictly byte-exact for `ct_idu_top.v` too (baseline→HEAD
  shadow block + 2a B1 wiring + 2b additions).

## 3. Validation evidence

All scratch artifacts are under `/tmp/opencode/gentest/` and
`/home/yanlu/gentmp/` (no scratch files in the repository).

1. **Generator --check (hard gate 1)**
   ```
   python3 core/generator/vendor_surgery.py --check
   ```
   exit **0**:
   ```
   OK   ct_idu_is_dp.v: 26 sites, byte-identical
   OK   ct_idu_is_pipe_entry.v: 10 sites, byte-identical
   OK   ct_idu_is_aiq0.v: 22 sites, byte-identical
   OK   ct_idu_is_aiq0_entry.v: 6 sites, byte-identical
   OK   ct_idu_is_aiq1.v: 22 sites, byte-identical
   OK   ct_idu_is_aiq1_entry.v: 6 sites, byte-identical
   OK   ct_idu_rf_dp.v: 30 sites, byte-identical
   OK   ct_idu_top.v: 15 sites, byte-identical
   ```
   (emitted files were applied from the generator output; check re-derives
   from `vendor-openc910-baseline` and matches the working tree byte-exact).
   `--emit --out /tmp/opencode/gentest/out2b` exit 0 for all 8 files.

2. **No-define (and shadow / 2a-only) preprocess token identity (hard gate 2)
   - `verilator -E` no-define on HEAD-vs-current for all 8 touched files:
     all exits 0/0, normalized token streams (blank lines and `` `line ``
     directives stripped) **identical**:
     `ct_idu_is_dp.v` 5648, `ct_idu_is_pipe_entry.v` 1127,
     `ct_idu_is_aiq0.v` 1915, `ct_idu_is_aiq0_entry.v` 2059,
     `ct_idu_is_aiq1.v` 1944, `ct_idu_is_aiq1_entry.v` 1989,
     `ct_idu_rf_dp.v` 3553, `ct_idu_top.v` 6503 lines.
   - `+define+UISA_SHADOW`: all 8 exits 0/0, identical (top 6601).
   - `+define+UISA_SHADOW +define+UISA_P2 +incdir+core/generated`: all 8
     exits 0/0, identical (dp 5802, pipe_entry 1142, rf_dp 3602, top 6638,
     AIQ files unchanged at 1915/2059/1944/1989).  This demonstrates the new
     `UISA_P2B` blocks are fully excluded from 2a-only token streams and do
     not regress Pass-2a logic.

3. **Verilator `-cc` elaboration, 4 build combinations (hard gate 3)**
   Command pattern (from `smart_run/work`, `CODE_BASE_PATH` and
   `TOOL_EXTENSION` exported as in `ci/p2a/run_p2a.sh`;
   B2 modules supplied as `/tmp/opencode/gentest/stubs/ct_idu_uop_{p0map,
   p1map,p0det,p1det}.v` stubs per frozen §11 ports; p2map/p2det real files):
   ```
   verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal --no-timing      +define+NO_DUMP +incdir+core/generated      -f ../logical/filelists/sim_verilator.fl      core/rtl/ct_idu_uop_{rv64,pack,mon}.v [comb defines/extra files]      --Mdir <scratch>
   ```
   Results (logs `/home/yanlu/gentmp/{default,shadow,par,switch}.log`):
   | Build | Defines | Exit |
   |---|---|---:|
   | default | none | **0** |
   | shadow | `UISA_SHADOW` | **0** |
   | parallel | `UISA_SHADOW UISA_P2 UISA_P2B` | **0** |
   | switch | `UISA_SHADOW UISA_P2 UISA_P2B UISA_P2_SWITCH UISA_P2B_SWITCH` | **0** |
   All logs have 0 `%Error`; warning classes/counts are identical to baseline
   (no warnings on any generated block; existing `TIMESCALEMOD`,
   `entry_expt` MULTIDRIVEN and UNOPTFLAT only).

4. **Lint / elaboration cleanliness (hard gate 4)**
   No `%Warning` references any newly generated signal/line in the parallel or
   switch logs; the only touched-file warnings are the pre-existing
   `ct_idu_is_pipe_entry.v:195 entry_expt` MULTIDRIVEN and module
   TIMESCALEMOD warnings present in default/shadow builds.

5. **Not run / explicitly out of scope**
   - Full Pass-2a simulation matrix was not re-run in B1 (B3 owns matrix);
     token identity under `+UISA_SHADOW+UISA_P2` and parallel/switch
     elaboration are the B1 regression evidence.
   - B2 mapper/detector functional behavior is B2/B3; B1 only elaborated
     exact frozen-port stubs.

## 4. Deviations / open issues

1. **Generated `uisa_defs.v` lacks `UISA_P2B_*` view macros** at B1 time
   (`uisa_spec.py`/`uisa_gen.py` owned by another lane concurrently).  B1
   used the frozen 84-bit literal width and existing generated `UISA_LUOP_*`
   field macros for the projection; no generated file was hand-edited.
   When GEN adds `UISA_P2B_*` macros, the top projection / decl widths can be
   switched to those macros without changing bit semantics.
2. **B2 modules were not present** during B1; elaboration used exact-port
   `/tmp` stubs for `ct_idu_uop_p0map/p1map/p0det/p1det` matching contract
   §11 (including `legacy/uop/final_mult_func` on p1det).  Final vendor tree
   references the real module names.
3. **`p1det` mult_func port names** are inferred by the frozen "同构 + three
   mult_func paths" wording as `legacy_mult_func`, `uop_mult_func`,
   `final_mult_func`; if B2 chooses different names, re-run generator anchor
   update (no interface semantic change).
4. **AIQ0/AIQ1 read widths remain 227/214 legacy**; payload width is the
   shared canonical P2BX 84 bits.  Freeze-priority difference parameterized
   in `QueueSpec.freeze_issue_over_clr` (AIQ0 true, AIQ1 false) and applied
   to the freeze assertion hold condition.
5. `ct_idu_top.v` shadow and Pass-2a wiring blocks are reproduced from the
   committed integration state so generator `--check` covers the whole top
   file; these are not new B1 edits (marked as legacy sites, no DO-NOT-EDIT
   markers because they are pre-existing committed code).

## 5. Repair round (2026-12-30): pipe0/pipe1 `dp_ctrl_rf_pipe*_eu_sel` driver loss

### Root cause

`ct_idu_rf_dp.v` had `dp_ctrl_rf_pipe0_eu_sel[3:0]` / `dp_ctrl_rf_pipe1_eu_sel[1:0]`
driven only in the `` `else `` (non-`UISA_P2B`) branch of the generated
RF-boundary wrap.  In every `UISA_P2B` build the control-path `eu_sel` wire was
therefore **undriven** (Verilator resolves undriven wires to 0 without `-Wall`
diagnostics), corrupting execution-unit routing on every pipe0/pipe1
instruction.  The output-cluster wraps (func/imm/rslt_sel/special_imm/cp0_func,
pipe1 mult_func) were already present; only the `eu_sel` driver living in the
RF-decoder region was missing from the generator's boundary site body.

Generator fix: `_rf_dp_aiq_sites().boundary` now emits inside the `UISA_P2B`
branch:
```
assign dp_ctrl_rf_pipe0_eu_sel[3:0] = uisa_p2b_aiq0_final_eu_sel[3:0];
assign dp_ctrl_rf_pipe1_eu_sel[1:0] = uisa_p2b_aiq1_final_eu_sel[1:0];
```
while preserving the legacy assigns in the `else` branch, inside the existing
DO-NOT-EDIT-marked block.  Regenerated `ct_idu_rf_dp.v` (only file changed),
`vendor_surgery.py --check` exit 0.

### Systematic driver audit (permanent artifact)

`core/generator/driver_audit.py` preprocesses each of the 8 touched vendor
files with `verilator -E` under:
1. baseline (no defines)
2. `UISA_SHADOW`
3. `UISA_SHADOW UISA_P2 UISA_P2B` (p2bparallel)
4. `UISA_SHADOW UISA_P2 UISA_P2B UISA_P2_SWITCH UISA_P2B_SWITCH` (p2bswitch)

and extracts every continuous-assign LHS expression, asserting every baseline
LHS is driven in all three defined configs.  Standalone exit semantics: 0
pass, 1 missing driver(s), 2 tool/preprocess error.

**Before repair** (`driver_audit.py` exit **1**):
```
OK   ct_idu_is_dp.v / ct_idu_is_pipe_entry.v / ct_idu_is_aiq0.v /
     ct_idu_is_aiq0_entry.v / ct_idu_is_aiq1.v / ct_idu_is_aiq1_entry.v /
     ct_idu_top.v : baseline continuous-assign LHS preserved in all 3 configs
FAIL ct_idu_rf_dp.v: 2 baseline continuous-assign LHS net(s) undriven in config p2bparallel:
       - dp_ctrl_rf_pipe0_eu_sel[3:0]
       - dp_ctrl_rf_pipe1_eu_sel[1:0]
FAIL ct_idu_rf_dp.v: 2 baseline continuous-assign LHS net(s) undriven in config p2bswitch:
       - dp_ctrl_rf_pipe0_eu_sel[3:0]
       - dp_ctrl_rf_pipe1_eu_sel[1:0]
```
No other file/net was lost (pipe1's full output cluster and all other
unconditional rf_dp continuous assigns were verified present).

**After repair** (`driver_audit.py` exit **0**):
```
OK   ct_idu_is_dp.v: baseline continuous-assign LHS preserved in all 3 defined configs
OK   ct_idu_is_pipe_entry.v: baseline continuous-assign LHS preserved in all 3 defined configs
OK   ct_idu_is_aiq0.v: baseline continuous-assign LHS preserved in all 3 defined configs
OK   ct_idu_is_aiq0_entry.v: baseline continuous-assign LHS preserved in all 3 defined configs
OK   ct_idu_is_aiq1.v: baseline continuous-assign LHS preserved in all 3 defined configs
OK   ct_idu_is_aiq1_entry.v: baseline continuous-assign LHS preserved in all 3 defined configs
OK   ct_idu_rf_dp.v: baseline continuous-assign LHS preserved in all 3 defined configs
OK   ct_idu_top.v: baseline continuous-assign LHS preserved in all 3 defined configs
AUDIT PASS: no baseline continuous-assign drivers lost in any config
```
Logs: `/home/yanlu/gentmp/audit_before.log`, `/home/yanlu/gentmp/audit_after.log`.

### Repair validation gates

1. **Generator check after repair**
   ```
   python3 core/generator/vendor_surgery.py --check
   ```
   exit **0**, all 8 files byte-identical (`ct_idu_rf_dp.v` regenerated with the
   missing eu_sel drivers; only that vendor file changed in this repair round).

2. **Driver audit after repair** — `python3 core/generator/driver_audit.py`
   exit **0** (full before/after output above; log
   `/home/yanlu/gentmp/audit_after.log`).

3. **No-define preprocess token identity re-verified** for all 8 touched
   vendor files vs `HEAD`: all `verilator -E` exits 0/0, normalized token
   streams identical (dp 5648, pipe_entry 1127, aiq0 1915, aiq0_entry 2059,
   aiq1 1944, aiq1_entry 1989, rf_dp 3553, top 6503).

4. **Matrix rebuild + run** — exact command (disk `TMPDIR`, harness
   `SIM_JOBS` left at default 6, `SIM_TIMEOUT=5400` for contended matrix;
   healthy expected 36,864 units, old broken run exceeded 200k units and
   timed out at 1800s):
   ```
   TMPDIR=/home/yanlu/gentmp/tmp REBUILD_SIM=1 THREADS=16 SIM_TIMEOUT=5400 \
     BUILDS="p2bparallel p2bswitch" ci/p2a/run_p2a.sh \
     p2b_alu_matrix p2b_cmp_forms p2b_muldiv_storm
   ```
   Harness exit **0** (log `/home/yanlu/gentmp/harness_p2b.log`), all 6 cells
   **PASS**:
   | Build | Case | Verdict | P2BDET p0 | P2BDET p1 | Pairing |
   |---|---|---|---|---|---|
   | p2bparallel | p2b_alu_matrix | PASS | compares=4219 errors=0 tv=0 | compares=2531 errors=0 tv=0 | aiq0:ok aiq1:ok |
   | p2bparallel | p2b_cmp_forms | PASS | compares=658 errors=0 tv=0 | compares=474 errors=0 tv=0 | aiq0:ok aiq1:ok |
   | p2bparallel | p2b_muldiv_storm | PASS | compares=1397 errors=0 tv=0 | compares=1097 errors=0 tv=0 | aiq0:ok aiq1:ok |
   | p2bswitch | p2b_alu_matrix | PASS | compares=4219 errors=0 tv=0 | compares=2531 errors=0 tv=0 | aiq0:ok aiq1:ok |
   | p2bswitch | p2b_cmp_forms | PASS | compares=658 errors=0 tv=0 | compares=474 errors=0 tv=0 | aiq0:ok aiq1:ok |
   | p2bswitch | p2b_muldiv_storm | PASS | compares=1397 errors=0 tv=0 | compares=1097 errors=0 tv=0 | aiq0:ok aiq1:ok |
   Sim logs contain `UISA_P2BDET FINAL pipe=0 ... errors=0 type_viol=0`
   and `pipe=1 ...` active compare lines in every cell; 0 non-zero
   errors/type_viol across all P2BDET/P2PAIR FINAL lines
   (`/home/yanlu/gentmp/gate_ab.log`).

5. **Workload parity probe** — standalone `p2b_alu_matrix` run on the rebuilt
   `obj_dir_p2bparallel/Vtop` binary with stderr probe capture:
   ```
   cd smart_run/work/p2a_runs/p2bparallel__p2b_alu_matrix
   timeout 5400 ../../obj_dir_p2bparallel/Vtop +verilator+seed+12345 \
     > /home/yanlu/gentmp/probe_alu.out 2> /home/yanlu/gentmp/probe_alu.err
   ```
   Exit **0** (`PROBE_RC:0` in `/home/yanlu/gentmp/probe_alu.rc`).  Probe
   lines at 4096-unit intervals: 4096, 8192, ..., **36864** (9 ticks; last
   tick `[probe] time=36864`), matching the healthy reference
   `p2parallel` completion 36,864 time-units within the 4096 probe quantum
   (and report `UISA_MON FINAL total_valid=7730 error_count=0 divergence=0`
   matches the healthy reference log's total_valid=7730 exactly).  No
   timeout; sim finished successfully.
