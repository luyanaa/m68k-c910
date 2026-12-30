# LSIQ 生成器扩展可行性分析（Pass 2c / lane G）

日期：2026-12-30
事实源：`core/generator/vendor_surgery.py`、`core/rtl/INTEGRATION4-CONTRACT.md` §3/§8b、
`doc/arch/recon/lsiq-transport-recon.md`、Oracle Q5 能力分类。

## 0. 结论摘要

- **锚点存在性**：逐项核验 **115 条锚点检查**（展开 12 个 entry 的 create/read/rdy_clr
  实例连接锚点与 source-fact 证据行），全部在 pristine baseline
  （`vendor-openc910-baseline`）与当前 vendored 树（含 Pass 2b 插入）双查唯一命中。
  **missing = 0，blocker = 0**。两处 legacy 自身多重匹配（`dp` 的
  `ctrl_dp_is_dis_lsiq_create1_sel` 在 4 处出现、`top` 里 `dp_lsiq_create1_data`
  连接行在 is_dp/is_lsiq 两个实例各出现一次）已定位并以**上下文多行锚点**规避。
- **LSIQ 模板九大偏差 + Oracle 十项新能力**：全部判定 **可行（Feasible）**；其中能力 1
  （双 issue 口 + 双 12:1 read mux）已完成 **PoC 实现并仿真通过**，其余 2–10 均给出
  minimal-delta 设计与对应 RTL 锚点/事实证据。
- **PoC**：在 `vendor_surgery.py` 增加 `IssuePortSpec`、`QueueSpec.issue_ports`、
  `QueueSpec.flush_extra`、`wrap_p2c` 与 LSIQ PoC site 表（5 个 site）；
  生成 `ct_idu_is_lsiq.v` 片段，`--check --queue lsiq` 结构性校验通过，
  `--emit` 输出与 expected 目录 byte-identical，`iverilog -g2012` 独立仿真
  `POC_MUX_SIM_PASS`（pipe3/pipe4 同拍选不同 entry，FINAL count=1 errors=0）。
- **零回归**：`python3 core/generator/vendor_surgery.py --check` 全部 8 个既有共享/队列
  文件 byte-identical（exit 0）；`--queue aiq0` / `--queue aiq1` exit 0；`--queue biq`
  的代码路径未改动，biq 两文件 byte-identical（共享文件 drift 为既有单队列校验与
  combined-tree 的固有差异，与本次 PoC 无关）。
- **交付**：`core/generator/LSIQ-GEN-FEASIBILITY.md`（本文件）+
  `core/generator/vendor_surgery.py`（PoC 扩展）；**未**应用任何生成结果到 vendored RTL。

---

## 1. 方法与路径解析

`vendor_surgery.py` 的路径解析约定（与实现逐行核对）：

- `VENDOR_REL_DIR = Path("C910_RTL_FACTORY/gen_rtl/idu/rtl")`；
- baseline 文本来自 `git show vendor-openc910-baseline:<VENDOR_REL_DIR>/<file>`
  （`--baseline-dir` 可替换为扁平目录 fixture）；
- 目标树默认 `REPO_ROOT / VENDOR_REL_DIR`（当前 vendored 树）；
- 锚点按行 `rstrip()` 后**精确匹配一次**，缺失或多次命中均为硬错误（带 file:line）；
- 对共享文件（`ct_idu_is_dp.v` / `ct_idu_rf_dp.v` / `ct_idu_top.v` /
  `ct_idu_is_pipe_entry.v`），baseline 为 pristine vendor 文件，当前树已含 Pass 2a/2b
  插入块。LSIQ 新锚点均要求**在 baseline 与当前树都唯一命中**（当前树=baseline 经
  p2a/p2b sites 后的状态，所以 p2c sites 在组合生成时锚点仍可用）。
- `ct_idu_is_lsiq.v` / `ct_idu_is_lsiq_entry.v` 尚未被任何 pass 修改，
  baseline == 当前树。

下表行号为**当前 vendored 树**的 1-based 行号（对 LSIQ 两文件与 baseline 相同；共享
文件行号因 p2b 插入略后移，但文本锚点不变，匹配不依赖行号）。

---

## 2. Task 1：LSIQ 锚点核验表

标记说明：`GEN` = 生成站点真正使用的锚点（action = before/after/replace）；
`FACT` = 生成器设计依赖的源事实/证据行（不直接作为写站点，但需确认存在）。
所有行 `Verified = YES`（baseline 与当前树均唯一命中）。

### 2.1 `ct_idu_is_lsiq.v`（role = iq，尚未有 `UISA_*` 块）

| # | Site name | Type | Anchor line content (rstrip) | Line(s) | Action | Verified |
|---|---|---|---|---|---|---|
| 1 | `iq.port_list` | GEN | `  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,` / `  vfpu_idu_ex1_pipe7_preg_dupx,` | 131–132 | replace | YES |
| 2 | `iq.inputs` | GEN | `input   [162:0]  dp_lsiq_create1_data;` | 168 | after | YES |
| 3 | `iq.outputs` | GEN | `output  [162:0]  lsiq_dp_pipe4_issue_read_data;` | 253 | after | YES |
| 4 | `iq.decls` | GEN | `reg     [162:0]  lsiq_pipe4_entry_read_data;` | 314 | after | YES |
| 5 | `iq.create_sels` | GEN | `//==========================================================` / `//             LSU Issue Queue Issue Control` / `//==========================================================` | 2131–2133 | before | YES |
| 6 | `iq.issue_read_and_assert`（PoC 采用） | GEN | `//-----------------issue data path selection----------------` | 2388 | before | YES |
| 7 | `iq.issue_assert_alt_banner`（备选） | GEN | `//==========================================================` / `//            LSU Issue Queue Launch Control` / `//==========================================================` | 2494–2496 | before | YES |
| 8 | `iq.entry{i}.create_conn` (i=0..11) | GEN | `.x_create_data (lsiq_entry{i}_create_data)`（生成器 `conn()` 格式） | 2832, 2944, 3056, 3168, 3280, 3392, 3504, 3616, 3728, 3840, 3952, 4064 | after | YES |
| 9 | `iq.entry{i}.read_conn` (i=0..11) | GEN | `.x_rdy (lsiq_entry{i}_rdy)`（生成器 `conn()` 格式） | 2858, 2970, 3082, 3194, 3306, 3418, 3530, 3642, 3754, 3866, 3978, 4090 | after | YES |
| 10 | `iq.entry{i}.read_conn_rdyclr` (i=0..11) | FACT | `.x_rdy_clr (lsiq_entry{i}_rdy_clr)` | 2859, 2971, 3083, 3195, 3307, 3419, 3531, 3643, 3755, 3867, 3979, 4091 | — | YES |
| 11 | `iq.flush_counter`（第二 flush 域） | FACT | `  else if(rtu_idu_flush_fe \|\| rtu_idu_flush_is \|\| rtu_yy_xx_flush)` | 1378 | — | YES |
| 12 | `iq.replay_source_arrays` | FACT | `assign lsiq_entry_frz_clr[11:0]       = lsiq_entry_pipe3_frz_clr[11:0]` | 2540 | — | YES |

补充核验：LSIQ 的 entry 实例名模式与 AIQ 相同（`.x_create_data` / `.x_rdy` /
`.x_read_data` / `.x_issue_en` / `.x_issue_en` 均在），只是 **12 个实例**、payload
宽度 163；`iq.read_conn`/`create_conn` 的 `conn()` 锚点 12×2 全部唯一。

### 2.2 `ct_idu_is_lsiq_entry.v`（role = entry）

| # | Site name | Type | Anchor line content (rstrip) | Line(s) | Action | Verified |
|---|---|---|---|---|---|---|
| 1 | `entry.port_list`（LSIQ 专用形状） | GEN | `  x_rdy,` / `  x_rdy_clr,` / `  x_read_data,` | 106–108 | replace | YES |
| 2 | `entry.port_list_tail`（备选尾部） | GEN | `  x_wait_old_set` / `);` | 123–124 | replace | YES |
| 3 | `entry.inputs` | GEN | `input   [162:0]  x_create_data;` | 187 | after | YES |
| 4 | `entry.outputs` | GEN | `output  [162:0]  x_read_data;` | 225 | after | YES |
| 5 | `entry.regs` | GEN | `reg     [31 :0]  opcode;` | 254 | after | YES |
| 6 | `entry.staging` | GEN | `//rename for read output` | 824 | before | YES |
| 7 | `entry.read_and_pair` | GEN | `assign x_read_data[LSIQ_OPCODE:LSIQ_OPCODE-31]         = opcode[31:0];` | 825 | after | YES |
| 8 | `entry.create_dp_en` | FACT | `input            x_create_dp_en;` | 188 | — | YES |
| 9 | `entry.lsu_frz_clr` | FACT | `assign lsu_frz_clr  =  ( bar_check  \|\| no_spec_check \|\| lq_full` | 1015 | — | YES |
| 10 | `entry.frz_block` | FACT | `  else if(x_frz_clr \|\| lsu_frz_clr)` | 672 | — | YES |

**锚点偏差确认**：AIQ entry 模板锚点
`["  x_rdy,", "  x_read_data,", "  x_vld,", "  x_vld_with_frz", ");"]`
在 `ct_idu_is_lsiq_entry.v` 中 **0 次命中**（实测），确认必须使用上表 LSIQ 专用锚点。
`x_rdy` 后为 `x_rdy_clr`，`x_vld` 后仍有 `x_wait_fence.../x_wait_old_set`。

### 2.3 `ct_idu_is_dp.v`（role = dp，共享文件）

| # | Site name | Type | Anchor line content (rstrip) | Line(s) | Action | Verified |
|---|---|---|---|---|---|---|
| 1 | `dp.port_list` | GEN | `  viq1_viq_create0_entry,` | 380 | before | YES |
| 2 | `dp.outputs` | GEN | `output  [162:0]  dp_lsiq_create1_data;` | 662 | after | YES |
| 3 | `dp.decls` | GEN | `reg     [270:0]  is_lsiq_create1_data;` | 921 | after | YES |
| 4 | `dp.create_mux`（4→2 + 投影 + bypass） | GEN | `//----------------------------------------------------------` / `//                  Create Data for LSIQ` | 5910–5911 | before | YES |
| 5 | `dp.create0_projection`（可作拆分锚点） | GEN/FACT | `assign dp_lsiq_create0_data[LSIQ_WIDTH-1:0]                  = {LSIQ_WIDTH{ctrl_lsiq_create0_gateclk_en}}` | 6006 | — | YES |
| 6 | `dp.bypass_projection`（可作拆分锚点） | GEN/FACT | `assign dp_lsiq_bypass_data[LSIQ_VL:LSIQ_VL-7]                  = is_lsiq_create0_data[IS_VL:IS_VL-7];` | 6115 | — | YES |
| 7 | `dp.create1_sel0_invalid` | FACT | `  case(ctrl_dp_is_dis_lsiq_create1_sel[1:0])` | **4 处：3836, 4266, 4679, 5958** | — | YES（须上下文） |

**多重匹配 observation**：`ctrl_dp_is_dis_lsiq_create1_sel` 的 case 在 launch-ready
区域亦出现（3836/4266/4679），最后才是 create-data 块（5958，`default` 落 x，
`2'd1..3` 映射 inst1..3）。生成器不可使用该单行作锚点；上表 #4 的节标题上下文锚点
唯一命中，且 legacy create1 `sel==0 → default {IS_WIDTH{1'bx}}` 确认存在（与 AIQ
模板 `0→inst0` 不同）。

补充：`dp_lsiq_create0/1_data` gateclk 门控在 6006/6060；bypass 由
`is_lsiq_create0_data`（未门控原始 4→2 输出）逐字段派生（6115–6170），
不是 `dp_lsiq_create0_data`（gateclk 门控后）——设计必须显式区分。

### 2.4 `ct_idu_is_pipe_entry.v`（reuse 决策，无新增 site）

| # | Site name | Type | Anchor line content (rstrip) | Line(s) | Verified |
|---|---|---|---|---|---|
| 1 | `pipe_entry.p2b` reuse | FACT | existing p2b block（current tree 由 Pass 2b 生成；is_dp 读出 `is_instN_read_p2b`） | current tree 存在（`--check` 10 sites byte-identical） | YES |

结论：在 lane A 确认复用同一 84-bit P2BX 布局前提下，LSIQ 的 is_dp 投影直接读
`is_instN_read_p2b` 即可，**无需第三个 `x_create_p2c/x_read_p2c` sibling**；baseline
本身无 p2b 文本（p2b 是生成结果），因此该文件对 LSIQ **0 个新 site**。若 §2 裁决
独立 P2CX 宽度，则既有 `pipe_entry.p2b` 锚点形状同形可复用（已存在）。

### 2.5 `ct_idu_rf_dp.v`（role = rf_dp，共享文件）

| # | Site name | Type | Anchor line content (rstrip) | Line(s) | Action | Verified |
|---|---|---|---|---|---|---|
| 1 | `rf_dp.port_list` | GEN | `  viq1_xx_issue_en` / `);` | 492–493 | replace | YES |
| 2 | `rf_dp.inputs` | GEN | `input   [162:0]  lsiq_dp_pipe4_issue_read_data;` | 605 | after | YES |
| 3 | `rf_dp.decls` | GEN | `reg     [162:0]  rf_pipe4_data;` | 1063 | after | YES |
| 4 | `rf_dp.pipe3.staging` | GEN | `    rf_pipe3_data[LSIQ_WIDTH-1:0]  <= rf_pipe3_data[LSIQ_WIDTH-1:0];` + `end/end/blank/Source Pipeline Registers` block | 3250–3255 | replace | YES |
| 5 | `rf_dp.pipe4.staging` | GEN | `    rf_pipe4_data[LSIQ_WIDTH-1:0]  <= rf_pipe4_data[LSIQ_WIDTH-1:0];` + same block | 3478–3483 | replace | YES |
| 6 | `rf_dp.pipe3.after_decd` | GEN | `assign pipe3_decd_opcode[31:0]  = rf_pipe3_data[LSIQ_OPCODE:LSIQ_OPCODE-31];` | 3359 | after | YES |
| 7 | `rf_dp.pipe4.after_decd` | GEN | `assign pipe4_decd_opcode[31:0]          = rf_pipe4_data[LSIQ_OPCODE:LSIQ_OPCODE-31];` / `assign pipe4_decd_dst_preg[6:0]         = rf_pipe4_data[LSIQ_DST_PREG:LSIQ_DST_PREG-6];` | 3597–3598 | after | YES |
| 8 | `rf_dp.wrap.pipe3.*`（11 路） | GEN | 见下字段表 | 3413, 3414, 3415, 3417, 3418, 3419, 3420, 3429, 3430, 3431, 3434 | replace | YES |
| 9 | `rf_dp.wrap.pipe4.*`（18 路） | GEN | 见下字段表 | 3651–3661, 3671–3676, 3680 | replace | YES |
| 10 | `rf_dp.cp0_wires` | FACT | `wire             cp0_lsu_fencei_broad_dis;` / `cp0_lsu_fencerw_broad_dis` / `cp0_lsu_tlb_broad_dis` | 1134–1136 | — | YES |
| 11 | `rf_dp.pipe4.decd_cp0_conn` | FACT | `  .cp0_lsu_fencei_broad_dis  (cp0_lsu_fencei_broad_dis ),` | 3571–3573 | — | YES |

字段表（每行一个 `assign idu_lsu_rf_pipe3_*` / `pipe4_*` 包装锚点，全部唯一）：

- **pipe3（11 个 decoded 输出）**：`offset(3413)`, `shift(3414)`,
  `offset_plus(3415)`, `atomic(3417)`, `sign_extend(3418)`, `inst_type(3419)`,
  `inst_size(3420)`, `inst_fls(3429)`, `inst_ldr(3430)`, `off_0_extend(3431)`,
  `lsfifo(3434)`。
- **pipe4（18 个 decoded 输出）**：`atomic(3651)`, `sync_fence(3652)`, `icc(3653)`,
  `st(3654)`, `mmu_req(3655)`, `inst_share(3656)`, `inst_flush(3657)`,
  `inst_type(3658)`, `inst_size(3659)`, `inst_mode(3660)`, `fence_mode(3661)`,
  `offset(3671)`, `offset_plus(3672)`, `inst_fls(3673)`, `shift(3674)`,
  `inst_str(3675)`, `off_0_extend(3676)`, `lsfifo(3680)`。
- **SC §8b 三字段子集**：`pipe4.icc(3653)`, `pipe4.inst_mode(3660)`,
  `pipe4.fence_mode(3661)` —— field_override 规则的作用对象。

注意：`rf_dp` 当前没有 `ctrl_rf_pipe3_inst_vld` / `ctrl_rf_pipe4_inst_vld` 端口
（仅有 pipe2 版本），需通过 `rf_dp.port_list`(492–493) + `rf_dp.inputs`(605) 新增；
top 侧连接源见下。

### 2.6 `ct_idu_top.v`（role = top，共享文件）

| # | Site name | Type | Anchor line content (rstrip) | Line(s) | Action | Verified |
|---|---|---|---|---|---|---|
| 1 | `top.p2c.include` | GEN | `// &ModuleBeg; @24` | 26 | before | YES |
| 2 | `top.p2c.wires` | GEN | `wire             dp_biq_create_src0_rdy_for_bypass;` | 1964 | before | YES |
| 3 | `top.p2c.projection` | GEN | `// &ModuleEnd; @269` | 6899 | before | YES |
| 4 | `top.p2c.is_dp_conns`（上下文） | GEN | `.dp_aiq_sdiq_create1_src_sel` / `.dp_biq_bypass_data` / `.dp_biq_create0_data` / `.dp_biq_create1_data` 连接 4 行块 | 4708–4711 | after | YES |
| 5 | `top.p2c.is_lsiq_conns`（上下文） | GEN | `.lsiq_dp_pipe3_issue_entry` / `.lsiq_dp_pipe3_issue_read_data` / `.lsiq_dp_pipe4_issue_entry` / `.lsiq_dp_pipe4_issue_read_data` 连接 4 行块（is_lsiq 实例） | 5343–5346 | after | YES |
| 6 | `top.p2c.rf_dp_conns`（上下文） | GEN | `.lsiq_dp_pipe3_issue_entry` ... `.lsiq_dp_pipe4_issue_read_data` 连接 4 行块（rf_dp 实例，不同对齐） | 6305–6308 | after | YES |
| 7 | `top.p2c.rf_ctrl_gateclk_outputs` | FACT | `  .idu_lsu_rf_pipe3_gateclk_sel         (idu_lsu_rf_pipe3_gateclk_sel        ),` / pipe4 同形 | 5864, 5866 | — | YES |
| 8 | `top.p2c.rf_ctrl_instance_context` | FACT | `  .lsiq_xx_pipe3_issue_en               (lsiq_xx_pipe3_issue_en              ),` / pipe4 | 5879–5880 | — | YES |
| 9 | `top.p2c.rf_dp_lsiq_line` | FACT | `  .lsiq_xx_pipe3_issue_en                 (lsiq_xx_pipe3_issue_en                ),` | 6310 | — | YES |

**多重匹配 observation**：`  .dp_lsiq_create1_data                    (dp_lsiq_create1_data                   ),`
在当前树命中 **2 次**（is_dp 实例 4783、is_lsiq 实例 5315），同形连接较多；
`top` 的 is_dp/is_lsiq/rf_dp 连接插入必须使用上表上下文多行锚点（已实测唯一），不可
按单行锚点。gateclk 选通源：`idu_lsu_rf_pipe3_gateclk_sel` /
`idu_lsu_rf_pipe4_gateclk_sel` 在 top 作为 `rf_ctrl` 输出连接（5864/5866），由
`ct_idu_rf_ctrl.v` 1443/1449 驱动，可作为 rf_dp 新端口
`ctrl_rf_pipe3/4_inst_vld` 的顶层连线源。

### 2.7 `ct_idu_rf_ctrl.v`（无写站点，仅事实核验）

| # | Site name | Type | Anchor line content | Line(s) | Verified |
|---|---|---|---|---|---|
| 1 | `rf_ctrl.ctrl_rf_pipe3_inst_vld` | FACT | `assign ctrl_rf_pipe3_inst_vld    = rf_pipe3_inst_vld;` | 927 | YES |
| 2 | `rf_ctrl.ctrl_rf_pipe4_inst_vld` | FACT | `assign ctrl_rf_pipe4_inst_vld     = rf_pipe4_inst_vld;` | 942 | YES |
| 3 | `rf_ctrl.gateclk_sel_pipe3` | FACT | `assign idu_lsu_rf_pipe3_gateclk_sel = ctrl_rf_pipe3_inst_vld;` | 1443 | YES |
| 4 | `rf_ctrl.gateclk_sel_pipe4` | FACT | `assign idu_lsu_rf_pipe4_gateclk_sel = ctrl_rf_pipe4_inst_vld;` | 1449 | YES |

### 2.8 锚点缺失/歧义汇总

- 缺失（missing）：**0**。
- 生成站点锚点歧义：**0**（所有 GEN 锚点在 baseline + 当前树唯一）。
- 源事实/单行候选多重匹配：2 处（`dp` create1 sel case 4×，`top`
  `dp_lsiq_create1_data` 2×），均已给出唯一的上下文锚点方案；非 blocker。

---

## 3. Task 2：生成器架构扩展设计（minimal delta）

现有架构要点：`QueueSpec`（prefix/entries/width/files/markers/queue_index/
legacy_width/legacy_range/freeze_issue_over_clr）→ 每文件 role 的 `Site` 表
（anchor 精确一次、before/after/replace）→ `wrap_p2b` 包 `` `ifdef UISA_P2B`` →
`build_all_sites()` 组合 BIQ+AIQ0+AIQ1。LSIQ 需要在不改变既有 `_aiq_*`/`_biq_*`
生成逻辑（zero-diff）的前提下增加参数化维度。

### 3.1 扩展的数据模型（全部以默认值保持旧路径不变）

```python
@dataclass(frozen=True)
class IssuePortSpec:      # 已实现（PoC）
    key: str; entry_issue_en: str; xx_issue_en: str
    entry_read_p2c: str; dp_read_p2c: str; bypass_data_p2c: str

@dataclass(frozen=True)
class StagingPipeSpec:    # 能力 2：queue=lsiq, pipe=3/4
    key: str; pipe_idx: int
    clk: str; data_enable: str
    read_src: str; capture_bus: str
    inst_vld_strobe: str

@dataclass(frozen=True)
class CreatePortSpec:     # 能力 3：per-create sel_map / invalid
    key: str; sel_signal: str; gateclk_en: str
    sel_map: tuple[tuple[int, int | None], ...]  # None = invalid (x)

@dataclass(frozen=True)
class DecodedFieldSpec:   # 能力 4：字段表驱动 mux + detector 3xN 总线
    field: str; width: int
    legacy_expr: str; canonical_expr: str
    override: OverrideRule | None = None

@dataclass(frozen=True)
class OverrideRule:       # 能力 8：SC 三字段条件覆盖
    predicate: str        # "atomic && inst_type == 2'b01"
    legacy_when_true: bool = True
```

`QueueSpec` 追加（均带默认值）：
`issue_ports: tuple[IssuePortSpec, ...] = ()`（**PoC 已实现**）、
`staging_pipes: tuple[StagingPipeSpec, ...] = ()`、
`create_ports: tuple[CreatePortSpec, ...] = ()`、
`decoded_fields: dict[int, tuple[DecodedFieldSpec, ...]] = {}`、
`entry_port_shape: str = "aiq"`（LSIQ 用专门 template）、
`flush_extra: tuple[str, ...] = ()`（**PoC 已实现**，LSIQ 填 `("rtu_yy_xx_flush",)`）、
`replay_ports: tuple[str, ...] = ()`、
`bypass_source: str | None = None`。`QueueSpec.lsiq` 已加入 `QUEUE_SPECS`
（entries=12, width=84, width_last=83, legacy_width=163,
legacy_range=`[162:0]`, issue_ports=(pipe3,pipe4), flush_extra=(rtu_yy_xx_flush,)）。

### 3.2 能力 1：双 issue 口 + 双 12:1 read mux（**PoC 已实现**）

新增通用 site 生成器 `_issue_read_mux_sites(sp, markers, port_scope)`，按
`sp.issue_ports` 循环，输出：

- 每个 port 一个 `always @(... or <entry_issue_en>[11:0]) case (...)` 12:1 one-hot
  mux（`12'h001..12'h800`，default `{84{1'bx}}`）；选择器是 `lsiq_pipe3_entry_issue_en`
  / `lsiq_pipe4_entry_issue_en`，**不是** `lsiq_entry_issue_en`；
- 每个 port 一个独立 `uisa_p2c_lsiq_issue_exp_<port>` 期望 mux；
- 每个 port 一个 bypass 选择 assign（共享 `dp_lsiq_bypass_p2c`，条件
  `lsiq_create_bypass_empty`，与 legacy 同构）；
- 每个 port 独立 `issue_bad`/`issue_err`/`issue_count` + `UISA_P2CPAIR FINAL
  site=issue pipe=<port>`，compare strobe 用 legacy `lsiq_xx_pipe3/4_issue_en`；
- `flush_extra` 追加到 `pair_issue_clr`。

BIQ/AIQ 单口保持原 `_iq_sites`/`_aiq_iq_sites`（zero regression）。LSIQ PoC 使用
`issue_read_and_assert` 锚点 2388（见 §4）。

### 3.3 能力 2：双 RF staging（queue=lsiq, pipe=3/4）

当前 `_rf_dp_aiq_sites` 用 `queue_index` 直接拼 `rf_pipe{idx}_p2b`，假设 1 queue = 1
staging。扩展为 `StagingPipeSpec` 列表，令 **queue key 与 staging pipe 编号解耦**：

- `pipe3`：`rf_pipe3_p2c` 在 `rf_pipe3_clk`，数据使能 `lsiq_xx_pipe3_issue_en`，
  源 `lsiq_dp_pipe3_issue_read_p2c[83:0]`；strobe `ctrl_rf_pipe3_inst_vld`。
- `pipe4`：`rf_pipe4_p2c` 在 `rf_pipe4_clk`，数据使能 `lsiq_xx_pipe4_issue_en`，
  源 `lsiq_dp_pipe4_issue_read_p2c[83:0]`；strobe `ctrl_rf_pipe4_inst_vld`。
- 共享 `lsiq_xx_gateclk_issue_en` 仅驱动 legacy 时钟门控；sibling 寄存器分别用
  `rf_pipe3_clk` / `rf_pipe4_clk`（既有时钟），数据使能独立（锚点 `rf_dp:3250–3255`
  与 `3478–3483` 两处 replace，已核验）。
- 新输入端口 `ctrl_rf_pipe3/4_inst_vld` 经 `rf_dp.port_list`(492–493)+`inputs`(605)
  加入；top 连接源 `idu_lsu_rf_pipe3/4_gateclk_sel`（top 5864/5866；rf_ctrl
  1443/1449 驱动）。

### 3.4 能力 3：create1 sel==0 invalid（per-create sel_map）

`CreatePortSpec.sel_map`：LSIQ create0 = `{0:0,1:1,2:2,3:3}`；create1 =
`{0:None,1:1,2:2,3:3}`，`None` 生成 `default: {84{1'bx}}`（不生成 `2'd0` arm）。
生成 4→2 mux 时 case 块 arm 由 sel_map 表驱动；assertion 的 `ismux_exp` 同表生成
（create0 0→inst0，create1 0→x 非 inst0）。锚点 `dp.create_mux`
（5910–5911，唯一；单行 `case(ctrl_dp_is_dis_lsiq_create1_sel...)` 4× 不可用）。
改造点位于 `_dp_p2c_sites` 的 create 块生成器，AIQ 模板路径不变。

### 3.5 能力 4：字段表驱动 mux + detector（11/18 路，3×N 总线）

AIQ/BQ 只有单一「主输出」收口（`final_func/sel/...` 数路），LSIQ 无单一收口：pipe3
有 11 个 decoded 输出、pipe4 有 18 个，**每一条都必须包**（锚点见 §2.5 字段表）。
设计：

- `decoded_fields[3]`（11 项）/`decoded_fields[4]`（18 项），每项
  `DecodedFieldSpec(field, width, legacy_expr, canonical_expr)`；
- 对每个字段生成 `` `ifdef UISA_P2C`` / `` `else`` 包装：
  `assign <sig> = uisa_p2c_final_<field>;` / legacy 原 assign；
- mapper `p3map` 输出 11 个 canonical 字段（p4map 18 个，另加 cp0 输入）；
- detector `p3det`/`p4det` 接口用 **3×N buses**（legacy[N] / uop[N] / final[N]），
  逐字段 compare，输出 `compares/errors/type_viol/masked`，FINAL 行格式
  `UISA_P2CDET FINAL pipe=<3|4> compares=<n> errors=<n> type_viol=<n> masked=<n>`；
- 生成器只负责 wrap、实例连接与字段表一致性；`ct_idu_uop_p3map/p3det/p4map/p4det`
  属 B2 lane（当前 repo 尚未存在这些 RTL 模块）。PoC 未触碰该能力，全部 29 个
  wrap 锚点已逐一验证存在且唯一。

### 3.6 能力 5：共享 create0-only bypass（未门控 create0 投影）

- `is_dp` 侧：新 `BypassSpec(source="is_lsiq_create0_p2c" 未门控原始投影,
  output="dp_lsiq_bypass_p2c")`；bypass 字段特化（AGEVEC_ALL =
  `{10'b0,!lsiq_dp_create_bypass_oldest}`、SRC*_LSU_MATCH/RDY 清零、SRC*_VLD 条件等）
  按字段表复用 create0 投影布局。**关键**：源是 4→2 mux 输出 `is_lsiq_create0_p2c`
  **不是** gateclk 门控后的 `dp_lsiq_create0_p2c`（legacy `dp_lsiq_bypass_data` 在
  6115 由 `is_lsiq_create0_data` 派生，gateclk 门控只在 6006 的
  `dp_lsiq_create0_data`）。
- `is_lsiq` 侧：两个 pipe 共享同一 `dp_lsiq_bypass_p2c`，各自 read mux 后按
  `lsiq_create_bypass_empty` 选择；pipe 分派由 legacy
  `lsiq_pipe3_bypass_en = lsiq_bypass_en && dp_lsiq_create0_load`、
  `lsiq_pipe4_bypass_en = ... && dp_lsiq_create0_store` 完成，已反映在
  `lsiq_xx_pipe3/4_issue_en` 与 per-port assert strobe 中。生成器需 per-port
  bypass 选择与 assert。
- 注意：因字段特化，`dp_lsiq_bypass_p2c` 与 `dp_lsiq_create0_p2c` 并非全位等值，
  bypass 断言不能简单套用 AIQ/BIQ 的 `bypass === create0`，应比较 bypass 投影期望
  或针对特化字段单独断言（证据行 `is_dp:6115–6170` 已核验）。

### 3.7 能力 6：p4map 额外 cp0 输入 + rf_dp `ctrl_rf_pipe3/4_inst_vld` + top 连接

- `MapperSpec(extra_inputs)`：p4map 增加
  `.cp0_lsu_fencei_broad_dis(cp0_lsu_fencei_broad_dis)`、
  `.cp0_lsu_fencerw_broad_dis(...)`、`.cp0_lsu_tlb_broad_dis(...)`，直连 rf_dp
  既有内部 wire（rf_dp 1134–1136；decoder 端口连接 3571–3573 同网）；p3map 无。
- rf_dp 新端口 `ctrl_rf_pipe3_inst_vld` / `ctrl_rf_pipe4_inst_vld` 仅用于 detector
  strobe（和 2b 的 `ctrl_rf_pipe2_inst_vld` 先例同形），port_list(492–493) +
  input decl(605)；top 连接端到端 `idu_lsu_rf_pipe3/4_gateclk_sel`（top
  5864/5866），由 rf_ctrl 1443/1449 驱动（ci 侧无需改动）。
- top 需新增 p2c 连接（rf_dp 6305–6308 上下文锚点；is_lsiq 5343–5346；is_dp
  4708–4711），以及 top.p2c.wires(1964) / projection(6899) / include(26)。

### 3.8 能力 7：replay assertion 适配

- **无 `lsiq_xx_issue_en`**：replay hit/count 的 strobe 改为 per-port
  `lsiq_xx_pipe3/4_issue_en`；`entry_issue_en` 掩码为两 port 的
  `lsiq_pipe3_entry_issue_en | lsiq_pipe4_entry_issue_en`（或分别计数）。
- **`lsu_frz_clr` 未导出**：entry 内部已有 `assign lsu_frz_clr = ...`（entry 1015）
  且 frz 块使用 `x_frz_clr || lsu_frz_clr`（entry 672）。两条可行路径（均锚点可行）：
  (A) 生成器在 entry 加输出端口 `x_lsu_frz_clr`（复用 port_list 106–108 / outputs
  225 / read_and_pair 825 锚点）并连接到 is_lsiq 数组，replay proxy 加入该信号；
  (B) 直接在 entry 内部生成 sticky replay 证据寄存器（不外引端口）。建议 B1/oracle
  按 §3 pairing 覆盖缺口决定；生成器两种都可参数化。
- 普通 replay event 复用 legacy `lsiq_entry{i}_frz_clr || (vld &&
  !vld_with_frz)`（源数组锚点 is_lsiq 2540 已核验），proxy 注记沿用 2b。

### 3.9 能力 8：SC 三字段条件覆盖（§8b，新 rule type）

- 新增 `OverrideRule`（见 3.1）挂在 `pipe4.icc / pipe4.inst_mode /
  pipe4.fence_mode` 三个 `DecodedFieldSpec` 上；predicate 为 legacy
  `pipe4_decd_atomic && pipe4_decd_inst_type == 2'b01`（SC 情形）。
- 生成 switch mux 时，对这三路生成条件选择：
  predicate 为真保持 legacy `pipe4_decd_*`（物理 tag 侧信道，live），否则走
  canonical `uisa_p2c_final_*`；detector 在 predicate 为真时掩蔽三字段并计入
  `masked`（不报 error）。三个 wrap 锚点 3653/3660/3661 已核验唯一。
- 这是 AIQ/BIQ 之外唯一的新 rule 类型；不改变普通字段 wrap 的生成路径。

### 3.10 能力 9：第二 flush 域（`rtu_yy_xx_flush`）

- `QueueSpec.flush_extra = ("rtu_yy_xx_flush",)`（**PoC 已实现**），在生成队列级
  跟踪/断言 clear 表达式时追加；LSIQ legacy 事实是 entry 计数器
  `lsiq_entry_cnt` 另受 `rtu_yy_xx_flush` 清（is_lsiq 1378），entry `vld` 仍只受
  `flush_fe/is` 清（entry 637–654 区）。
- 生成器按 scope 使用：队列级 counter/replay/pair-clr 可加，entry `vld` 断言不可
  盲加。PoC 中已用该参数在 `uisa_p2c_lsiq_pair_issue_clr` 体现。

### 3.11 能力 10：`is_pipe_entry` 复用与 entry create/write

- 假设 lane A 确认同一 84-bit P2BX 布局：LSIQ is_dp 投影读 `is_instN_read_p2b`，
  无需新增 pipe_entry sibling（`--check` 当前 10 p2b sites byte-identical）。
- `is_lsiq_entry.v` create/write sibling：在 `entry.regs`(254) 插 `p2c` reg +
  assertion regs；`entry.staging`(824) 插 staging always（`create_clk` /
  `x_create_dp_en`，与 legacy `opcode` 同拍）；`entry.read_and_pair`(825) 插
  `x_read_p2c` assign + entry/freeze pairing。`dst_preg` 独立 `create_preg_clk`
  路径不动（§8 保留 legacy）。
- `is_lsiq.v` 12 个 per-entry create payload 选择器：复用 legacy
  `if(!lsiq_entry_create_sel[i])` 形状（payload 选 create0 else create1，注意
  legacy [11:6] 正极性/[5:0] 负极性分段，但同一个 `if(!sel)` 表达式功能等价），
  生成器在 `iq.create_sels` 锚点 2131–2133 前发 12 个 parallel selectors；12 个
  实例 `.x_create_p2c` 连接锚点（§2.1 #8）与 `.x_read_p2c` + 计数器输出连接锚点
  （§2.1 #9）。

### 3.12 实施顺序（migration / sequencing）

1. **数据模型**：加入带默认值的 `IssuePortSpec`（done）、`StagingPipeSpec`、
   `CreatePortSpec`、`DecodedFieldSpec`、`OverrideRule`、`QueueSpec` 新字段
   （`issue_ports`/`flush_extra` done）。
2. **LSIQ 专用 site builder**（`_lsiq_*`，不改 `_aiq_*`/`_biq_*`）：
   - (a) iq dual read mux/assert/FINAL（**PoC done**；
   *b) iq create_sels + entry create/read 连接 + entry port_list/inputs/outputs/
   regs/staging/read_pair；
   - (c) dp port_list/outputs/decls + 4→2 dual mux（create1 sel_map）+ 投影 +
   bypass（未门控 create0 源）+ ismux assertion；
   - (d) rf_dp port_list/inputs/decls + pipe3/pipe4 staging + mapper/mux/detector
   字段表 + 11/18 wrap + SC override + p4 cp0 输入；
   - (e) top p2c wires/conns/projection + rf_dp gateclk strobe 连接；
   - (f) replay/flush_extra + `lsu_frz_clr` 方案（A/B 二选一，B1 冻结）。
3. **驱动**：`--queue lsiq` 独立入口（PoC 已实现 `run_emit_lsiq_poc` /
   `run_check_lsiq_poc`）；组合 `--check`（all）保持现有 BIQ+AIQ0+AIQ1 表；待 B1 把
   p2c 应用到 vendored 树后再将 lsiq sites 加入 combined final-state 表并做
   byte-exact 检查。
4. **每步门禁**：`python3 core/generator/vendor_surgery.py --check` 必须 8 文件
   byte-identical；随后 `--queue lsiq` anchor/结构校验 + 生成 diff review。
5. 依赖 B2 的 `ct_idu_uop_p3map/p4map/p3det/p4det` 模块落地后，才可将 (d) 的
   mapper/detector 实例接入并跑通完整 target 检查；当前 PoC 不依赖它们。

---

## 4. Task 3：可行性判 verdict 与 PoC 结果

### 4.1 PoC 选择与实现

选 **能力 1（dual issue ports + dual 12:1 read muxes）** 作为最强结构新颖点，已在
`core/generator/vendor_surgery.py` 实现：

- 新增 `IssuePortSpec` / `QueueSpec.issue_ports` / `QueueSpec.flush_extra`；
- 新增 `QUEUE_SPECS["lsiq"]`（entries=12, width=84, width_last=83,
  legacy_width=163, pipe3/pipe4 port specs, flush_extra=rtu_yy_xx_flush）；
- 新增 `wrap_p2c()`（`` `ifdef UISA_P2C``，带 DO-NOT-EDIT markers）；
- 新增 `_lsiq_issue_mux_poc_sites(sp, markers)`，生成 5 个 site：
  `lsiq.poc.port_list`(131–132 replace)、`lsiq.poc.inputs`(168 after)、
  `lsiq.poc.outputs`(253 after)、`lsiq.poc.decls`(314 after)、
  `lsiq.poc.issue_read_mux`(2388 before)；
- 新增 `generate_lsiq_poc` / `run_emit_lsiq_poc` / `run_check_lsiq_poc` 与 main
  的 `--queue lsiq` 分支（`--check` 做锚点+结构不变量校验，若 `--target-dir`
  含已生成 `UISA_P2C` 树则做 byte-exact 比较）。

生成内容（每 port）：
- 12:1 one-hot mux（`case (<entry_issue_en>[11:0])`，`12'h001..12'h800`，
  default `{84{1'bx}}`）；
- 期望 mux `uisa_p2c_lsiq_issue_exp_<port>`（供 pairing assertion）；
- bypass 选择 `lsiq_dp_<port>_issue_read_p2c = lsiq_create_bypass_empty ?
  dp_lsiq_bypass_p2c : ...`；
- 独立 `pair_issue_bad/err/count` always 块和
  `UISA_P2CPAIR FINAL site=issue pipe=<port> count=%0d errors=%0d`；
- pair_issue_clr = `rtu_idu_flush_fe || rtu_idu_flush_is || rtu_yy_xx_flush`
  （能力 9 参数化体现）。

### 4.2 PoC 校验结果

1. **`--check --queue lsiq`**：
   `OK   ct_idu_is_lsiq.v: 5 PoC sites, structural invariants verified (dual 12:1
   read mux)`，exit 0。结构校验检查：每 port 2 个生成 case 块（output mux +
   expected mux）、12 个 one-hot arm 全在、FINAL 行在、selector 为
   `lsiq_pipe3/4_entry_issue_en`、**不**使用 `lsiq_entry_issue_en` 作 case sel、
   4 个 84-bit default x、markers 完整。
2. **emit + byte-exact**：
   `python3 core/generator/vendor_surgery.py --emit --queue lsiq --out
   /tmp/opencode/lsiq_poc` → `WROTE ... (5 PoC sites)`；
   再 `--check --queue lsiq --target-dir /tmp/opencode/lsiq_poc` →
   `OK ct_idu_is_lsiq.v: 5 PoC sites, byte-identical`。生成结果位于 vendored 树外，
   未改动 RTL。
3. **语义仿真**：从生成文件抽取 `UISA_P2C` read-mux 块，在 `/tmp/opencode` 的
   standalone wrapper 中 `iverilog -g2012` 编译并 `vvp` 运行：
   - pipe3 选 entry2 (`12'h004`)、pipe4 选 entry11 (`12'h800`) 同拍 →
     读出 102 / 111（独立操作）；
   - 交换 pipe3 entry9 (`12'h200`) / pipe4 entry0 (`12'h001`) → 读出 109 / 100；
   - 输出 `POC_MUX_SIM_PASS`，且生成的 FINAL 行
     `UISA_P2CPAIR FINAL site=issue pipe=pipe3 count=1 errors=0`、
     `... pipe=pipe4 count=1 errors=0`，exit 0。
   证明生成的 dual 12:1 mux 选择、位宽、default/assert 逻辑正确。
4. **零回归**（现有 aiq/biq 目标）：
   - `python3 core/generator/vendor_surgery.py --check`：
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
     exit 0。
   - `--check --queue aiq0` / `--queue aiq1` 均 exit 0（与 all 相同 combined
     final-state 检查）。
   - `--check --queue biq` 仍走原 `run_check` 路径（未修改）：`ct_idu_is_biq.v` 30
     sites / `ct_idu_is_biq_entry.v` 6 sites OK；共享文件对 pristine baseline 的
     BIQ-only 生成与当前 combined 树必然 drift（既有行为，非本次改动引起；默认
     `--check` 的 combined final-state 包含 BIQ sites 并已 byte-exact）。

### 4.3 能力逐项 verdict

| # | Oracle Q5 能力 | 可行性结论 | 依据 / 状态 |
|---|---|---|---|
| 0 | 纯参数化：12 entry、84/legacy163、entry port 锚点、per-entry if/else、gateclk、top 锚点 | **Feasible** | 锚点全在（§2），entry port 专用锚点 106–108 已确认 AIQ 锚点 0 命中 |
| 1 | dual issue ports + dual 12:1 read mux（per-port selector/assert/FINAL） | **Feasible — PoC done** | §4；`--check --queue lsiq` OK、iverilog sim PASS；selector 正确用 pipe3/4 |
| 2 | dual RF staging（queue=lsiq, pipe3/4，独立 data enable 共享 gateclk） | **Feasible** | 设计 §3.3；anchors 3250–3255 / 3478–3483 / 605 / 492–493 唯一；top 源 5864/5866 |
| 3 | create1 sel==0 invalid mapping（per-create sel_map） | **Feasible** | 设计 §3.4；`dp.create_mux` 上下文锚点 5910–5911 唯一；legacy create1 default x 确认 |
| 4 | 字段表驱动 11/18 路输出 wrap + detector 3×N 总线 | **Feasible** | 设计 §3.5；29 个 wrap 锚点全唯一；B2 mapper/detector 模块待建（不阻塞 GEN 站点） |
| 5 | shared create0-only bypass（未门控 create0 投影，按 pipe 分派） | **Feasible** | 设计 §3.6；anchors 6006/6115 + issue mux；注意 bypass 与 gated create0 非全等，断言需特化 |
| 6 | p4map cp0 输入 + rf_dp `ctrl_rf_pipe3/4_inst_vld` + top 连接 | **Feasible** | 设计 §3.7；cp0 wires 1134–1136 / decoder conn 3571–3573；rf_dp ports 492–493,605；top 5864/5866, 6305–6308 |
| 7 | replay 适配（无 lsiq_xx_issue_en、lsu_frz_clr 未导出、per-pipe issue en） | **Feasible** | 设计 §3.8；entry 1015/672 存在；可加 port 或 in-entry 断言；per-pipe xx_issue_en 已生成 |
| 8 | SC 三字段条件覆盖 §8b（新 field_override rule） | **Feasible** | 设计 §3.9；wrap anchors 3653/3660/3661 唯一；predicate atomic&&type==01 |
| 9 | 第二 flush 域（rtu_yy_xx_flush 清 LSIQ counter） | **Feasible** | 设计 §3.10；is_lsiq 1378 确认；`QueueSpec.flush_extra` 已实现并在 PoC clear 中生效 |
| 10 | is_pipe_entry 复用（同 84-bit 布局无需第三 sibling） | **Feasible（前提：lane A 确认同布局）** | 当前树 p2b 已有且 byte-exact；is_dp 直接读 `is_instN_read_p2b`；pipe_entry 0 新 site |

**总 verdict**：LSIQ 生成器扩展 **GO / feasible**；无锚点 blocker；唯一需后续
冻结/落地的事项是 B2 mapper/detector RTL 模块、`lsu_frz_clr` replay 方案 A/B、
以及 §2 的 84-bit 布局确认（lane A），这些都不阻塞 GEN 站点与生成器骨架实现。

---

## 5. 交付与修改边界

- `core/generator/LSIQ-GEN-FEASIBILITY.md`（本文件）
- `core/generator/vendor_surgery.py`（仅新增 LSIQ spec / IssuePortSpec /
  wrap_p2c / PoC site builder / `--queue lsiq` 驱动；既有 site 表与函数未改动）
- 未修改契约、recon 文档、vendored RTL；未把生成的 PoC 输出写回
  `C910_RTL_FACTORY/`（仅在 `/tmp/opencode/lsiq_poc` 作为验证产物）。
