# Pass 2b AIQ0/AIQ1 site inventory (analysis only — no AIQ generation yet)

Date: 2026-12-29
Status: Phase 4 readiness analysis for `core/generator/vendor_surgery.py`.
Payload widths / uop field layouts for Pass 2b are **unfrozen**; the generator
has reserved `aiq0`/`aiq1` `QueueSpec` entries marked `implemented=False` and
refuses to emit them until widths and field maps are signed off.

Line numbers below are **pristine `vendor-openc910-baseline`** line numbers.
`ct_idu_is_aiq0*.v` / `ct_idu_is_aiq1*.v` are untouched by Pass 2a so baseline
== current. `ct_idu_is_dp.v` / `ct_idu_rf_dp.v` currently carry Pass 2a B1
insertions (+~92 lines in dp create region, +~19 lines in rf_dp pipe2 region);
current-tree anchors are noted where they differ. All generator anchors are
matched textually (rstrip-insensitive), never by fixed line number.

## Queue-level parameters vs BIQ

| Parameter | BIQ | AIQ0 | AIQ1 |
|---|---|---|---|
| Entry count | 12 | 8 | 8 |
| Create mux selectors | `biq_entry_create_sel[11:0]` | `aiq0_entry_create_sel[7:0]` | `aiq1_entry_create_sel[7:0]` |
| Issue read select | `biq_entry_issue_en[11:0]` (`12'h001..800`) | `aiq0_entry_issue_en[7:0]` (`8'h01..80`, multi-line assign form) | `aiq1_entry_issue_en[7:0]` |
| Bypass select | `biq_create_bypass_empty` | `aiq0_create_bypass_empty` | `aiq1_create_bypass_empty` |
| Read bus width | `BIQ_WIDTH` = 82 | `AIQ0_WIDTH` = 227 | `AIQ1_WIDTH` = 214 |
| Create0/1 data width | `[81:0]` | `[226:0]` | `[213:0]` |
| Issue enable | `biq_xx_issue_en` | `aiq0_xx_issue_en` | `aiq1_xx_issue_en` |
| RF pipe clock/enable | `rf_pipe2_clk` / `biq_xx_issue_en` | `rf_pipe0_clk` / `aiq0_xx_issue_en` | `rf_pipe1_clk` / `aiq1_xx_issue_en` |
| Create scan order | (legacy) 12-entry create0/1 | create0: entry 0→7; create1: entry 7→0 | same as AIQ0 |
| Freeze priority | n/a | AIQ0 entry: `x_issue_en` **above** `x_frz_clr` | AIQ1 entry: `x_frz_clr` **above** `x_issue_en` |
| Other freeze delta | — | AIQ0 entry has `iu_idu_div_busy` extra port; AIQ1 entry has `x_mla_fwd_vld` and `iu_idu_ex1_pipe1_mult_stall` | — |

## Site inventory by surgery shape

Legend: `A0` = `ct_idu_is_aiq0.v`, `A1` = `ct_idu_is_aiq1.v`,
`E0`/`E1` = `ct_idu_is_aiq0_entry.v` / `ct_idu_is_aiq1_entry.v`,
`DP` = `ct_idu_is_dp.v`, `RF` = `ct_idu_rf_dp.v`.

### 1. Module port additions (input/output declarations)

| Target | Anchor (baseline line) | Required AIQ shape |
|---|---|---|
| A0 | `input   [226:0]  dp_aiq0_create1_data;` (187); `output  [226:0]  aiq0_dp_issue_read_data;` (249) | add `dp_aiq0_bypass_p2x`, `dp_aiq0_create0_p2x`, `dp_aiq0_create1_p2x` inputs + `aiq0_dp_issue_read_p2x` output (width `[UISA_P2X_WIDTH-1:0]`, frozen later) |
| A1 | `input   [213:0]  dp_aiq1_create1_data;` (189); `output  [213:0]  aiq1_dp_issue_read_data;` (251) | same for `aiq1` |
| E0 | `input   [226:0]  x_create_data;` (217); `output  [226:0]  x_read_data;` (228) | `x_create_p2x` input + `x_read_p2x` output + four `uisa_p2pair_*_o` counter/error outputs (post-repair shape, matches BIQ) |
| E1 | `input   [213:0]  x_create_data;` (218); `output  [213:0]  x_read_data;` (230) | same |
| DP | `output  [226:0]  dp_aiq0_create0_data;` (530); `output  [213:0]  dp_aiq1_create0_data;` (537) | add `dp_aiq0/1_bypass_p2x`, `dp_aiq0/1_create0_p2x`, `dp_aiq0/1_create1_p2x` outputs (current baseline+? same region) |
| RF | `input   [226:0]  aiq0_dp_issue_read_data;` (481, current 485); `input   [213:0]  aiq1_dp_issue_read_data;` (485, current 489) | add `aiq0_dp_issue_read_p2x`, `aiq1_dp_issue_read_p2x` inputs; pipe0/1 `inst_vld` equivalent (if needed for p2det) must be sourced like pipe2's `ctrl_rf_pipe2_inst_vld` apport |

### 2. Port-list entries (module header comma list)

| Target | Anchor (baseline line) | Shape |
|---|---|---|
| A0 | `  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,` / `  vfpu_idu_ex1_pipe7_preg_dupx` (132–133) | insert `dp_aiq0_bypass_p2x`, `dp_aiq0_create0_p2x`, `dp_aiq0_create1_p2x`, `aiq0_dp_issue_read_p2x` before last port |
| A1 | same pair (133–134) | same for `aiq1` |
| E0 | `  x_rdy,` / `  x_read_data,` / `  x_vld,` / `  x_vld_with_frz` (119–122) | insert `x_create_p2x`, `x_read_p2x`, four counter outputs |
| E1 | `  x_rdy,` ... (120–123) | same |
| RF | module port list header around `aiq0_dp_issue_read_data,` / `aiq1_dp_issue_read_data,`; and pipe2's existing block near `viq1_xx_gateclk_issue_en` | add pipe0/1 payload port names (parameterized `rf_dp.port_list`) |
| DP | module port list header; AIQ outputs are separate from BIQ block added near `viq0_viq_create1_entry` | add `dp_aiq0/1_*_p2x` entries in header |

### 3. Wire / reg declarations

| Target | Anchor (baseline line) | Shape |
|---|---|---|
| A0 | `reg     [226:0]  aiq0_entry_read_data;` (282) | add `aiq0_entry0..7_create_p2x` regs, `aiq0_entry0..7_read_p2x` wires, `aiq0_entry_read_p2x` reg, per-entry counter wires, assertion regs/wires (replay seen `[7:0]`, replay ev `[7:0]`) |
| A1 | corresponding line (~284) | same 8-entry set for `aiq1` |
| E0 | `reg     [31 :0]  opcode;` (257) | add `p2x` reg + entry/freeze prev/err/count regs |
| E1 | `reg     [31 :0]  opcode;` (256, note AIQ1 width/layout differs) | same |
| DP | `reg     ...` region around `is_aiq0/1_*` declarations (existing wire/reg section ~700–800 baseline) | add `is_aiq0/1_create0/1_p2x`, `is_inst*` already exist; add `is_aiq0/1_bypass_p2x` if needed; `uisa_p2_ismux_*` assertions per queue (likely shared/renamed to avoid duplicate names) |
| RF | `reg     [226:0]  rf_pipe0_data;` (941, current 949); `reg     [213:0]  rf_pipe1_data;` (954, current 962) | add `rf_pipe0_p2x`, `rf_pipe1_p2x` and pipe0/1 mapper/detector wires |

### 4. Sibling capture registers (same clock/enable as legacy data register)

| Target | Legacy anchor | Required sibling |
|---|---|---|
| E0 | `always @(posedge create_clk ...)` at 972 (opcode/field block) | `p2x` on `create_clk`, `x_create_dp_en`, reset `cpurst_b`, flush clears valid only |
| E1 | `always @(posedge create_clk ...)` at 894 | same (AIQ1 opcode block clocked by `create_clk`) |
| RF | pipe0 staging `always @(posedge rf_pipe0_clk ...)` at 2083 (current 2102); pipe1 at 2373 (current 2392) | sibling `rf_pipe0_p2x` / `rf_pipe1_p2x` on same clock with `aiq0_xx_issue_en` / `aiq1_xx_issue_en`, reset 0 |
| Team note | BIQ's `ct_idu_is_pipe_entry` stage is shared already (4 generic IR→IS entries); no per-AIQ pipe entry file exists | — |

### 5. Instance port connections

| Target | Anchor (baseline line) | Required connections |
|---|---|---|
| A0 | `.x_create_data` lines 1328,1439,1550,1661,1772,1883,1994,2105; `.x_rdy` lines 1337..2114 (stride 111) | for each entry 0..7: after `.x_create_data` add `.x_create_p2x`; after `.x_rdy` add `.x_read_p2x` + four counter outputs |
| A1 | `.x_create_data` 1350,1462,1574,1686,1798,1910,2022,2134; `.x_rdy` 1360..2144 (stride 112) | same for `aiq1_entry0..7` |
| DP | No `ct_idu_is_aiq*` instances in is_dp (queues instantiated in top, not dp); only `ct_idu_is_pipe_entry` instances already done | instance wiring lives in `ct_idu_top.v` (out of this file's scope; Pass 2b lane should add top connections) |
| RF | none to entry modules | — |

### 6. 4→2 create-mux sibling logic (dp)

| Target | Anchor (baseline line) | Deviation from BIQ |
|---|---|---|
| DP AIQ0 create0 | `case(ctrl_dp_is_dis_aiq0_create0_sel[1:0])` at 4688 (current 4791); region 4660–4834 | legacy block has `begin/end` per case and selects 8 fields (`data,iid,pid,lch_rdy_*`); sibling payload mux can follow same 4:1 select over `is_inst0..3_read_p2x`, plus gated output from `ctrl_aiq0_create0_gateclk_en`, bypass payload from create0 |
| DP AIQ0 create1 | `case(ctrl_dp_is_dis_aiq0_create1_sel[1:0])` at 4778 (current 4881); region ends before `// Reorganize for AIQ0 create` (4834/current 4937) | same; legacy `dp_aiq0_create1_data` gate uses `ctrl_aiq0_create1_gateclk_en` |
| DP AIQ1 create0 | `case(ctrl_dp_is_dis_aiq1_create0_sel[1:0])` at 4991 (current 5094) | same for AIQ1; legacy block has no `pid` field; uses `AIQ1` fields |
| DP AIQ1 create1 | `case(ctrl_dp_is_dis_aiq1_create1_sel[1:0])` at 5072 (current 5175) | same |
| Important anchor trap | `ctrl_dp_is_dis_aiq*_create*_sel` also appears in earlier launch-ready blocks: baseline 3384/3400/3441/3457, 3821/3836/3876/3891, 4241/4253/4294/4308 | must anchor on the final create-data block context (e.g. `is_aiq0_create0_data[IS_WIDTH-1:0]` case or surrounding section comment). Multiple-match must be a hard error per generator policy. |

### 7. Entry create selection expansion (in A0/A1)

| Target | Anchor (baseline line) | Shape / deviations |
|---|---|---|
| A0 | `//----------------entry0 flop create signals----------------` (836); legacy selectors `if(!aiq0_entry_create_sel[i])` for i=0..7 in blocks 837..1050 | sibling payload mux: if(!sel) create0 else create1, using `aiq0_entry_create_sel[7:0]`; 8 entries, no `[8..11]`; legacy blocks contain `create_frz = aiq0_bypass_dp_en` in create0 arm and `1'b0` in create1 arm (payload sibling does not need agevec sensitivity list) |
| A1 | `//----------------entry0 flop create signals----------------` (849) | same 8-entry shape for `aiq1`; note AIQ1 create_sel polarity is also low=create0 / high=create1 (`assign aiq1_entry_create_sel[7:4] = ...create1...; [3:0] = ~(...create0...)`) |
| Scan order | A0 create0 input priority 0→7 lines 709–725; create1 priority 7→0 lines 741–757; A1 create0/1 at ~722–770 | legacy allocation scan is 0→7 for create0 and 7→0 for create1 in both AIQs; this affects which entry gets payload, but the payload selector only needs to follow `entry_create_sel` (no re-encoding) |

### 8. Issue read mux sibling (in A0/A1)

| Target | Anchor (baseline line) | Shape |
|---|---|---|
| A0 | legacy mux `case (aiq0_entry_issue_en[7:0])` around 1144–1176; output assign at 1178 | sibling `always` with case `8'h01..8'h80` over `aiq0_entry0..7_read_p2x`, `default = {W{1'bx}}`; note vendor style in AIQ is multi-line assignment (`8'h01 : aiq0_entry_read_data[...] =\n               aiq0_entry0_read_data[...];`), so generator must parameterize line layout vs BIQ one-line style |
| A1 | around 1166–1198, assign at 1200 | same with AIQ1 width/prefix |

### 9. Bypass path sibling (in A0/A1)

| Target | Anchor (baseline line) | Shape |
|---|---|---|
| A0 | `assign aiq0_dp_issue_read_data[AIQ0_WIDTH-1:0] =` (1178) + `(aiq0_create_bypass_empty)` line; `aiq0_bypass_en` uses `aiq0_create_bypass_empty && aiq0_create0_rdy_bypass` | sibling: `(aiq0_create_bypass_empty) ? dp_aiq0_bypass_p2x : aiq0_entry_read_p2x`; pairing assertion site=bypass uses `aiq0_bypass_en` |
| A1 | assign at 1200 (note trailing space after `=` in legacy line); bypass assign uses `aiq1_create_bypass_empty` | same for `aiq1` |
| DP | `assign dp_aiq0_bypass_p2x = is_aiq0_create0_p2x` mirrors `dp_aiq0_bypass_data` derived from `is_aiq0_create0_data`; same for AIQ1 | bypass path in dp is a direct copy of create0 payload, unlike BIQ which also has a bq-specific bypass output name |

### 10. Pairing assertion blocks (entry files + IQ files + dp)

| Site | BIQ location | AIQ location / deviation |
|---|---|---|
| `is_mux` | DP site=is_mux block after create mux | DP must assert both AIQ0/AIQ1 create0/1 selections and payload gating; legacy selectors reused four times in dp (see §6 trap) |
| `entry` | E0/E1 each entry instance | same inside `ct_idu_is_aiq0_entry.v` / `ct_idu_is_aiq1_entry.v`; check `p2x` against sampled `x_create_p2x` with `x_create_dp_en`; AIQ0/AIQ1 both have `x_create_dp_en` |
| `freeze` | E0/E1 each entry | same read-payload stability check; **AIQ0 entry** freeze always block (893–908) has priority `x_create_en` > `x_issue_en` > `x_frz_clr`; **AIQ1** (841–856) has `x_create_en` > `x_frz_clr` > `x_issue_en`. Assertion hold expression must mirror the queue's actual priority if using hold-state derivation, or stay cycle-to-cycle stable while `frz && !x_create_en && !x_frz_clr` as in BIQ. |
| `issue` | A0/A1 IQ issue read | same with `aiq0/1_xx_issue_en`, `aiq*_entry_issue_en[7:0]`; selection width 8 bits not 12 |
| `bypass` | A0/A1 IQ | same with `aiq*_bypass_en` and `dp_aiq*_bypass_p2x` |
| `replay` | A0/A1 IQ | per-entry sticky `[7:0]` (not `[11:0]`); events use `aiq*_entryN_frz_clr || (aiq*_entryN_vld && !aiq*_entryN_vld_with_frz)`, create/issue masks 8 bits; AIQ0/AIQ1 `frz_clr` generated from `ctrl_aiq*_rf_lch_fail_vld && dp_aiq*_rf_lch_entry[N]` |
| Entry counter export | E0/E1 | already requires `uisa_p2pair_entry_cnt_o/err_o/freeze_cnt_o/freeze_err_o` ports; AIQ entry instances must wire these out for aggregation in IQ |

### 11. Aggregated FINAL display blocks

| Target | Anchor/shape | Deviation |
|---|---|---|
| A0 / A1 IQ | after issue/assertion block; `final begin` with `site=issue/bypass/entry/freeze/replay` | aggregate sums over **8** entries (`aiq*_entry0_uisa_*` .. `7`), not 12; keep exactly one FINAL per site per queue; `site=issue` has `via_bypass/via_entry` splits like BIQ |
| E0 / E1 | no per-instance FINAL (post-repair shape); export counters via output ports | matches BIQ post-repair shape |
| DP | `site=is_mux FINAL` one per queue or one aggregated for AIQ0+AIQ1; BIQ has one block for BIQ; decide shared/aggregated naming before width freeze | — |

### 12. RF staging register sibling (rf_dp)

| Target | Anchor (baseline line) | Deviation |
|---|---|---|
| Pipe0 (AIQ0) | pipeline register `always @(posedge rf_pipe0_clk ...)` at 2083 (current 2102), followed by `rf_pipe0_data` hold at 2103-ish; `// Source Pipeline Registers` banner at 2115 (current 2134) | sibling `rf_pipe0_p2x` register on `rf_pipe0_clk`, enable `aiq0_xx_issue_en`, reset 0, hold; data source `aiq0_dp_issue_read_p2x`; width `[UISA_P2X_WIDTH-1:0]` |
| Pipe1 (AIQ1) | pipeline register `always @(posedge rf_pipe1_clk ...)` at 2373 (current 2392); banner at 2405 (current 2424) | sibling `rf_pipe1_p2x` on `rf_pipe1_clk`, `aiq1_xx_issue_en`, source `aiq1_dp_issue_read_p2x` |
| Decoder boundary | `assign pipe0_decd_opcode...` at 2212 (current 2231); `assign pipe1_decd_opcode...` at 2508 (current 2527) | p2map/p2det instances if Pass 2b mirrors B1 RF boundary. **Structural deviation:** pipe0/1 decoders expose `func[4:0]`, `imm[5:0]`, `sel`, `src1_imm`/`mult_func` etc. (lines 2303, 2308, 2318; 2590, 2595, 2596), not the pipe2 `func[7:0]`/`offset[20:0]` contract; output assigns are `idu_iu_rf_pipe0_func[4:0]`, `idu_iu_rf_pipe0_imm[5:0]`, `idu_iu_rf_pipe1_func[4:0]`, `idu_iu_rf_pipe1_mult_func[7:0]`, so the RF boundary map must be re-parameterized and payload field layouts must be frozen before generation |
| Extra alias | pipe2 B1 added `ctrl_rf_pipe2_inst_vld` port; no equivalent `ctrl_rf_pipe0/1_inst_vld` exists as an rf_dp port in baseline. Top-level wiring/alias needed before pipe0/1 detector uses issue_vld | — |

## Open issues / generator parameterization requirements

1. **Width/field freeze.** AIQ read widths are 227/214 bits but the uISA P2X
   payload width and field layout for ALU pipes 0/1 are not frozen. Generator
   spec keeps `aiq0`/`aiq1` as `implemented=False`; `--queue aiq0` returns
   exit 2 until widths/fields are supplied.
2. **Anchor multiplicity in dp.** AIQ create-selector expressions appear in
   four legacy blocks each (launch-ready/ready pulses plus final create data).
   All AIQ anchors must include the `is_aiq*_create*_data` context or section
   banner; naive `case(ctrl_dp_is_dis_aiq*...)` anchors would match 4× and
   must be rejected by the uniqueness rule.
3. **Entry formatting deviations.** AIQ IQ issue mux and entry instances use
   different indent/line-wrap style from BIQ (e.g. multi-line `8'h01 : ... =`
   assignment; AIQ entry port spacing appears 2–3 columns narrower than BIQ).
   Template formatter should be chosen per vendor file, not globally.
4. **Freeze priority.** AIQ0 and AIQ1 differ in `frz` always block priority
   (`x_issue_en` vs `x_frz_clr`); generator must take a per-queue
   `freeze_prio` parameter and derive any freeze assertion from the same
   source order.
5. **RF pipe0/1 decoder boundary differs from pipe2** (5-bit func + imm vs
   8-bit func + 21-bit offset, plus `mult_func`/`mla` on pipe1); do not reuse
   pipe2 B1 mapper contract without a new frozen field map.
6. **Top-level wiring not covered here.** `ct_idu_top.v` carries the actual
   AIQ0/AIQ1 and RF pipe0/pipe1 port connections (BIQ B1 had 173 lines there);
   this generator's table currently targets the five B1-scoped files only.
   Pass 2b will need a top-level health/wiring site table in the same
   framework.
7. **Markers.** Committed Pass-2a BIQ blocks have no DO-NOT-EDIT comments (B1
   predates the marker rule and the tree must stay byte-exact). The generator
   supports `--markers on` for future/AIQ insertion; BIQ's spec keeps
   `markers=False` to prove zero-diff against the committed tree.
