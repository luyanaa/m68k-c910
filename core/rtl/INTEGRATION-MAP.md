# Pass 1 Lane B — ID→IR Shadow Chain Integration Map

Status: Stage 1/2 deliverable, 2026-12-29.
Scope: additive integration of `ct_idu_uop_pack` + `ct_idu_uop_mon` at the
openC910 IDU ID→IR boundary.  No vendor module ports are added.  All vendor
changes are inside `` `ifdef UISA_SHADOW``.

## 1. Where ID pipes into IR (verified file:line)

`ct_idu_top` is the IDU-level interconnection module
(`C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_top.v:17`).  It instantiates:

* `x_ct_idu_id_ctrl` — `ct_idu_top.v:3509-3695` (ID control, pipedown valids)
* `x_ct_idu_id_dp` — `ct_idu_top.v:3400-3465` (ID datapath, post-split IR words)
* `x_ct_idu_ir_ctrl` — `ct_idu_top.v:3509-3695` (IR control, IR valid flops)
* `x_ct_idu_ir_dp` — `ct_idu_top.v:3697-3970` (IR datapath, IR word flops)

The **post-split IR word is an output of ID and an input of IR**:

* `dp_id_pipedown_inst0..3_data[177:0]` are outputs of `ct_idu_id_dp`
  (`ct_idu_id_dp.v:138-141`; driven by the post-split mux at
  `ct_idu_id_dp.v:1582-1677`; `IR_WIDTH=178` at `ct_idu_id_dp.v:442`), wired
  in `ct_idu_top.v:2132-2135`, `3445-3448` (id_dp), `3789-3792` (ir_dp).
* They are **registered inside `ct_idu_ir_dp`**, not inside `ct_idu_id_dp`
  or `ct_idu_ir_ctrl`.  `ir_inst0..3_data[177:0]` registers:
  `ct_idu_ir_dp.v:1320-1341`.
  * reset: synchronous `!cpurst_b` clear to 0 (`:1323-1326`); no flush clear
    on datapath (only valid is cleared on flush).
  * advance condition: `else if (!ctrl_ir_stall)` loads
    `dp_id_pipedown_instN_data[177:0]` (`:1329-1333`); otherwise hold
    (`:1336-1340`).
  * behavioral gated clock: `ir_inst_clk` from
    `gated_clk_cell x_ir_inst_gated_clk` with
    `local_en = ctrl_id_pipedown_gateclk || ctrl_dp_ir_inst0_vld`
    (`ct_idu_ir_dp.v:1297-1315`).  In this snapshot
    `gated_clk_cell.v` is a pass-through (`assign clk_out = clk_in;`), so the
    observable simulation state transition is exactly `!cpurst_b` reset /
    `!ctrl_ir_stall` load.

The IR **valid flops** are in `ct_idu_ir_ctrl`:
`ct_idu_ir_ctrl.v:899-925`:

* reset `!cpurst_b` -> 0 (`:901-905`);
* `rtu_idu_flush_fe || iu_yy_xx_cancel` -> 0 (`:907-911`) — this is the
  IR-stage flush/kill clear;
* `else if (!ctrl_ir_stall)` loads `ctrl_id_pipedown_inst0..3_vld`
  (`:913-917`);
* else hold (`:919-923`).

The `control` side valid source is `ct_idu_id_ctrl`:

* `ctrl_id_pipedown_inst0_vld` assignment `ct_idu_id_ctrl.v:434-438`;
* `inst1/2/3` combinational always blocks `ct_idu_id_ctrl.v:444-566`;
* `ctrl_id_pipedown_gateclk = id_inst0_vld` (`ct_idu_id_ctrl.v:320`);
* `ctrl_ir_stall` comes from IR stage (`ct_idu_ir_ctrl.v:1078`).

Signal names visible at `ct_idu_top` for the ID→IR boundary:

| Signal | `ct_idu_top.v` declaration / connection |
|---|---|
| `dp_id_pipedown_inst0..3_data[177:0]` | wire `:2132-2135`; id_dp out `:3445-3448`; ir_dp in `:3789-3792` |
| `ctrl_id_pipedown_gateclk` | wire `:1737`; id_ctrl out `:3351`; ir_ctrl in `:3522`; ir_dp in `:3703` |
| `ctrl_id_pipedown_inst0..3_vld` | wire `:1738-1741`; id_ctrl out `:3352-3355`; ir_ctrl in `:3523-3526` |
| `ctrl_ir_stall` | wire `:1795`; ir_ctrl out `:3580`; ir_dp in `:3704` |
| `ctrl_top_ir_inst0..3_vld` | wire `:1835-1838`; ir_ctrl out `:3594-3597` (= `ir_instN_vld`) |
| `iu_yy_xx_cancel` | input `:473`, `:890`; wire `:2862` |
| `rtu_idu_flush_fe` | input `:360?`, `:1041`; wire `:3089` |
| `rtu_yy_xx_flush` | input `:643`, `:1060`; wire `:3108` (not used by IR boundary) |
| `cpurst_b`, `forever_cpuclk` | input `:817-818`; wires `:1639`, `:2337` |
| `cp0_idu_fs/frm/vill/cskyee` | inputs `:799-808`; wires `:1621-1630`; id_dp inputs `:3402-3405` |

### Boundary qualification used by the shadow

The shadow IR register chain (`ct_idu_uop_pack` sequential block) mirrors the
two legacy boundaries exactly:

* **payload FFs**: update when `!ctrl_ir_stall` (no flush clear, matching
  `ct_idu_ir_dp.v:1329-1340`); no reset on payload by Lane B requirement
  (legacy resets datapath to 0, but shadow payload is only observed when
  `shadow_vld=1`).
* **valid FFs**: reset `!cpurst_b` -> 0; `rtu_idu_flush_fe ||
  iu_yy_xx_cancel` -> 0; else `!ctrl_ir_stall` -> `ctrl_id_pipedown_instN_vld`;
  else hold (matching `ct_idu_ir_ctrl.v:899-925`).
* **grouping FSM state FFs**: same reset/flush-clear/!stall qualification as
  valid FFs; grouping state resets on flush/kill so no continuation survives a
  flush.

All ctx inputs (`cp0_idu_fs/frm/vill/cskyee`) are available at
`ct_idu_top` (`:799-808`, wires `:1621-1630`) and are wired directly to the
packer's adapter context ports.

### Post-split slot view mapping (per slot 0..3)

Packer consumes each `dp_id_pipedown_instN_data[177:0]` slice:

| Adapter input | IR word field | Bit slice in `ct_idu_id_dp.v` |
|---|---|---|
| `slot_opcode` | `IR_OPCODE=31` | `[31:0]` (`id_dp.v:459, 984`) |
| `slot_length` | `IR_LENGTH=118` | `[118]` (`id_dp.v:457`) |
| `slot_inst_type` | `IR_INST_TYPE=115` | `[115:106]` (10-bit one-hot; `id_dp.v:456`) |
| `slot_split` | `IR_SPLIT=116` | `[116]` (`id_dp.v:457`) |
| `slot_role` | synthesized (no legacy field) | from opcode/inst_type/length + split marker, §3 below |
| `ctx` | `cp0_idu_*` | top inputs |

Packer also reads the legacy IR mirror fields for `macro_t`/overlay:
`IR_PC=167` (`[167:153]`, 15-bit pc_off), `IR_DST_VLD=47`,
`IR_DST_X0=137`, `IR_DST_REG=[53:48]`, `IR_SRC0_REG=[38:33]`,
`IR_SRC1_REG=[45:40]`, `IR_SRC0_VLD=32`, `IR_SRC1_VLD=39` (all in
`ct_idu_id_dp.v:442-496`).

### Number of simultaneously valid slots

* Fixed 4 slots (`inst0..inst3`), max 4 pieces per cycle.
* Split macros can span cycles only for long AMO aq+rl (5 pieces over 2
  cycles: 4 pieces in cycle N, 1 trailing fence piece in cycle N+1; see
  `ct_idu_id_split_long.v:1497-1582` and `amo_more_than_4` at
  `:1158`/`amo_cur_state` FSM `:1170-1210`).
* split_short (JAL/JALR/C.JALR + indexed load/store) and fence expansion
  complete within one cycle (2 slots each, up to 2 macros/4 pieces per cycle).

## 2. Existing legacy IR-stage signals used by the monitor

`ct_idu_ir_dp` exposes IS-stage views of the IR registers that let the monitor
check the shadow without new vendor ports (all wired in `ct_idu_top`):

* `ctrl_top_ir_inst0..3_vld` (`ir_ctrl` outputs) = legacy IR slot valid.
* `dp_ir_instN_data[270:0]` (`ir_dp` outputs, `ct_idu_ir_dp.v:486-492`):
  * `IS_OPCODE[31:0]` = IR opcode (`:2682` region);
  * `IS_SPLIT` (`IS_SPLIT=204`), `IS_LENGTH` (`IS_LENGTH=203`),
    `IS_LSU_PC` = `IR_PC` (`IS_LSU_PC=199`, 15 bits);
  * `IS_DST_VLD` (`:2458+`), `IS_ALU..IS_PIPE7` mirror `IR_INST_TYPE` bits.
* `dp_ctrl_ir_instN_ctrl_info[12:0]` (`ct_idu_ir_dp.v:400-431`): the 10
  one-hot `IR_INST_TYPE` bits are visible as:
  `ALU=ctrl_info[0]`, `BJU=ctrl_info[3]`, `MULT=ctrl_info[1]`,
  `DIV=ctrl_info[2]`, `LSU=ctrl_info[4]`, `STADDR/LSU_P5=ctrl_info[7]`,
  `PIPE67=ctrl_info[9]`, `PIPE6=ctrl_info[10]`, `PIPE7=ctrl_info[11]`,
  `SPECIAL=ctrl_info[8]` (mapping from `ct_idu_ir_dp.v:1373-1431` and
  `IS_CTRL_*` parameters `ct_idu_ir_dp.v:1100-1120`).
* `dp_ctrl_ir_instN_dst_vld`, `dp_ctrl_ir_instN_dst_x0`
  (`ct_idu_ir_dp.v:403-404, 590-591`) = `IR_DST_VLD`, `IR_DST_X0`.

The monitor reconstructs legacy `slot_inst_type` as
`{ctrl_info[8], ctrl_info[11], ctrl_info[10], ctrl_info[9], ctrl_info[7],
ctrl_info[4], ctrl_info[2], ctrl_info[1], ctrl_info[3], ctrl_info[0]}`.

## 3. `slot_role` synthesis and the AMO_ALU case

### 3.1 Combinational synthesis (ADAPTER-PORTS §3.2)

`ct_idu_uop_pack` synthesizes `slot_role[3:0]` per slot from the post-split
IR word, priority order:

| Role | Condition (per ADAPTER-PORTS §3.2, refined by legacy IR facts) |
|---:|---|
| `8 FENCE_PIECE` | `slot_opcode == 32'h0ff0000f` or `32'h01b0000b` |
| `1 PSEUDO_AUIPC` | `slot_inst_type[9]` (SPECIAL) && `slot_opcode[6:0] == 7'b0011111` |
| `2 LINK_JMP` | BJU && (JAL/JALR opcode with `rd != 0`, or C.JALR encoding) && `!IR_DST_VLD` |
| `6 AMO_ALU` | ALU && `IR_SPLIT` && `IR_DST_REG == 6'd32` (see §3.2) |
| `3 AMO_LR` | inst_type == LSU && opcode 0101111 && funct3 010/011 && funct5 00010 |
| `4 AMO_SC` | inst_type == LSU_P5 && opcode 0101111 && funct3 010/011 && funct5 00011 |
| `5 AMO_LOAD` | inst_type == LSU && opcode 0101111 && funct3 010/011 && funct5 in 9 AMO ops |
| `7 AMO_STORE` | inst_type == LSU_P5 && opcode 0101111 && funct3 010/011 && funct5 in 9 AMO ops |
| `0 NORMAL` | default |

Justification of the `!IR_DST_VLD` refinement on LINK_JMP: all JAL/JALR/C.JALR
with `rd != 0` are split short (`ct_idu_id_decd_special.v:78-84`), so in the
post-split view every such piece-1 has `IR_DST_VLD=0` (`ct_idu_id_split_short.v:339-350`).
The qualifier makes an unsplit JAL/JALR with `rd!=0` (not generated by this
RTL) decode with a real link destination rather than suppressing it.

### 3.2 AMO_ALU: split FSM visibility decision

The split-long FSM (`ct_idu_id_split_long.v`) exposes only
`split_long_ctrl_inst_vld[3:0]` and the four `split_long_dp_instN_data`
buses; its `amo_cur_state`/`dp_split_long_type` state is internal and not
wired to `ct_idu_top` (no vendor port addition is allowed).  However, the
post-split IR word itself carries an unambiguous marker for AMO_ALU:

* `amo_amoalu_inst_data` sets `IR_INST_TYPE=ALU`, `IR_SPLIT=1`,
  `IR_DST_REG=6'd32` (temp register index 32), `IR_DST_VLD=1`
  (`ct_idu_id_split_long.v:1359-1425`, esp. `:1419-1421`).
* The only other split ALU piece in this config is the indexed-load/store
  rewrite `lsi_inst0_data` (`ct_idu_id_split_short.v:379-408`), which writes
  architectural `rd = rs1 <= 31` (6-bit `{1'b0, lsi_inst[19:15]}`), never 32.
* All long-split types except type0 AMO are tied off in this snapshot
  (`ct_idu_id_decd_special.v:166-176`), so `IR_SPLIT` + ALU + dst 32 is unique
  to AMO_ALU here (and remains distinctive if vector long-splits are enabled
  later, since they do not use INST_TYPE=ALU).

**Decision**: synthesize `ROLE_AMO_ALU` from `ALU && IR_SPLIT &&
IR_DST_REG==32` instead of degrading it to plain ALU.  This preserves the
adapter/golden B14/B18 behavior for synthetic min/max/minu/maxu AMO ALU
opcodes (which are only legal under `slot_role=AMO_ALU`) and lets the packer
overlay the real register operands from the legacy IR word (adjudication
B18/O2: `amo_amoalu_inst_data` zeroes register fields in the synthetic opcode
while the legacy IR carries `src0/src1/dst`; `IR_SRC0_REG=[38:33]`,
`IR_SRC1_REG=[45:40]`, `IR_DST_REG=[53:48]`).  The overlay is applied for `ROLE_AMO_ALU` (all operands), for the
`ROLE_AMO_LOAD` destination (legacy temp index 32 when rd==0), and for
FP/VECTOR/ILLEGAL adapter outputs (the Pass 1 adapter leaves FP/vector
operand/dst fields undecoded and zeroes illegal operands; overlay restores
the canonical legacy destination fields).  This keeps `luop.dst_vld` matching
the canonical `IR_DST_VLD && !IR_DST_X0` rule universally.  If a future config
makes `IR_DST_REG==32` ambiguous for ALU split pieces, the documented fallback
is to degrade to `NORMAL` (plain ALU decode; still semantically honest per
B18/O2/O3, with min/max synthetic opcodes landing in ILLEGAL per B14).

### 3.3 Grouping and `macro_t` ownership

Packer owns the cross-cycle state (only new sequential logic), per
pass1-integration-design §3 and uop-spec §6:

* `first=1` on a macro's first piece (start of a new macro), `last=~IR_SPLIT`
  (`IR_SPLIT=1` means more pieces follow, `0` means final piece).
* `group_seq` starts at 0 per macro, increments per piece, persists across
  cycles; `macro_ref` allocates a fresh 4-bit id per macro and is replicated
  across all pieces of the macro (including cross-cycle AMO 5-piece).
* `commit_kind = GROUP` for a macro whose first piece had `IR_SPLIT=1`
  (multi-uop macro), else `NORMAL`; replicated to all pieces.
* `macro_t` other fields: `pc_off = IR_PC` mirror, `inst_len` from adapter
  sideband (equals `IR_LENGTH?4:2`), `exception_class/valid`,
  `serial_before/after`, `privileged` from adapter sideband,
  `control_flow_kind` from adapter sideband, `assist=0`, `restartable=0`,
  `isa_meta_ref=0`.  For a split macro these are aggregated over the pieces
  present when the macro starts (serial/privileged/exception OR across pieces;
  first non-SEQ cf_kind; first piece pc/len), captured in packer state and
  replicated to continuation pieces so macro_t equality holds across pieces
  and across cycles.  (For the only cross-cycle RTL macro, AMO aq+rl, all
  macro-level fields are already covered by the first cycle's 4 pieces.)
* Grouping/`macro_t` state is cleared on reset and on
  `rtu_idu_flush_fe || iu_yy_xx_cancel`; held on `ctrl_ir_stall`.

## 4. Monitor assertions and observability

`ct_idu_uop_mon` checks (all under `UISA_SHADOW`):

1. `shadow_vld[N] == legacy_ir_instN_vld` every cycle (including stall).
2. Per valid slot: `luop.dst_vld == (IR_DST_VLD && !IR_DST_X0)`.
3. `op_class` ↔ `IR_INST_TYPE` whitelist mapping; `VECTOR` exempt (B15),
   `ILLEGAL` allowed for any INST_TYPE.  `FP` is allowed under `ALU` because
   the split-short FP write path uses `IR_INST_TYPE=ALU` for its piece-0
   (`ct_idu_id_split_short.v:697-700`).  Table is documented in-file.
4. Exactly one `first` and one `last` per macro; group_seq 0-based strictly
   incremental continuity across slots and cycles; macro_ref and full 47-bit
   `macro_t` replication equality across pieces; no orphan continuation after
   flush/kill (monitor resets its open-macro state on flush).
5. `macro_t.inst_len == (IR_LENGTH ? 4 : 2)` on each macro's first piece.
6. Counters: `total_valid_count` (slot-cycles), per-op_class distribution
   `class_count[0:31]`, per-check violation counters; violation `$display`
   includes cycle, slot, pc and opcode.
7. Live report: monitor output ports `error_count` / `total_valid_count` are
   wired in `ct_idu_top`; additionally the monitor prints a final summary via
   an end-of-simulation `final` block and `$display` on every violation.  The
   `$display`/`final` side effects keep the monitor and its counters live
   under Verilator DCE (no changes to the vendor testbench needed).

## 5. Vendor change list (minimum, additive)

Only `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_top.v`:

* one `` `ifdef UISA_SHADOW`` block near the end of the module (before
  `endmodule`, line ~6620) declaring shadow wires and instantiating:
  * `ct_idu_uop_pack` connected to `dp_id_pipedown_inst0..3_data`,
    `ctrl_id_pipedown_inst0..3_vld`, `cp0_idu_fs/frm/vill/cskyee`,
    `forever_cpuclk`, `cpurst_b`, `ctrl_ir_stall`,
    `rtu_idu_flush_fe || iu_yy_xx_cancel`;
  * `ct_idu_uop_mon` connected to pack shadow outputs,
    `ctrl_top_ir_inst0..3_vld`, `dp_ir_inst0..3_data`,
    `dp_ctrl_ir_inst0..3_ctrl_info`, `dp_ctrl_ir_inst0..3_dst_vld`,
    `dp_ctrl_ir_inst0..3_dst_x0`, `ctrl_ir_stall`, flush.
* No new ports on any vendor module; no new wires outside the ifdef.

Build mechanism (no vendored filelist edits): `ci/shadow/run_shadow.sh`
invokes Verilator with the existing `smart_run/logical/filelists/sim_verilator.fl`
unchanged, adding `+define+UISA_SHADOW`, `+incdir+<root>/core/generated`,
and the three `core/rtl/ct_idu_uop_*.v` files in a separate build directory
`smart_run/work/obj_dir_shadow`.  Logs/results land in `ci/shadow/logs/`.
Default baseline (`ci/baseline/run_baseline.sh`, no define) does not read
`ci/shadow/` and sees byte-identical vendored RTL except for the inert
`` `ifdef UISA_SHADOW`` text block.
