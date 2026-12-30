# Pass 2d Lane 2d-GEN 实现与验证报告

日期：2026-12-30
契约：`core/rtl/INTEGRATION5-CONTRACT.md`（FROZEN，tag `pass2d-contract-frozen` / commit `b5eabab`）
生成器：`core/generator/vendor_surgery.py`
编码层事实源：`core/generator/uisa_spec.py` / `core/generator/uisa_fp_adapter.py`（只读消费）

本 lane 仅做生成器扩展与生成输出验证；**未修改 vendored C910 RTL**（`C910_RTL_FACTORY/` 下
`git diff` 为空），未提交 commit。所有 P2D 生成块为加法、`` `ifdef UISA_P2D `` /
`` `ifdef UISA_P2D_SWITCH `` 门控。

## 0. 交付摘要

| 交付 | 状态 | 关键证据 |
|---|---|---|
| G1 生成器扩展（QueueSpec viq0/viq1 + `_viq_*` 参数化站点族） | ✅ | `--emit --queue viq0/viq1` rc=0，pair 输出逐字节同；`--check` 验证器通过 |
| rf_dp pipe6/7 新端口 `ctrl_rf_pipe6/7_inst_vld` + vsew 输入 | ✅ | 生成文本 + Verilator lint rc=0 |
| Q8/Q9 观察计数器（ifdef 内纯观测） | ✅ | grep 15 处/队列 + lint 编译通过；`UISA_P2DPAIR FINAL ... site=q9_corner_obs` |
| VIQ 域配对断言生成 | ✅ | 13（viq0）/12（viq1）个 FINAL 站点，详见 §4 |
| `UISA_P2D(+SWITCH)` define/guard 正交组合 | ✅ | lint `p2dparallel`/`p2dswitch` rc=0；`p2d_nop2c` 正交校验 rc=0 |
| uisa_gen 重生成（DRIFT 闭合） | ✅ | `uisa_gen.py --check` rc=0；仅新增 34 个 `UISA_FN_*` 宏 |
| p0map/p1map fmv 判别式修正（§2.6） | ✅ | `p2bmap_gen.py --check` rc=0；`p2bmap_audit.py` PASS；单模块 lint rc=0 |
| `--check --queue all`（含 viq 队列） | ✅ | 当前树 rc=0；P2D 应用后模拟树 rc=0；`--check --queue lsiq` 仍 rc=0 |
| `--emit` 站点 Verilator lint（build smoke） | ✅ | parallel / switch 均 rc=0、`%Error`=0（B2 模块以临时 stub 代替，见 §7） |
| 默认/既有配置 token 净表一致 | ✅ | none/SHADOW/P2/P2B/P2C 五配置 × 8 文件 token identity ok=1 |
| golden 重生成非回归 | ✅ | `golden_rv64.py --selftest` 205 cases PASS，rc=0 |
| G3 本报告 | ✅ | `core/rtl/P2D-GEN-REPORT.md` |

## 1. 契约实现映射

| 契约条款 | 实现位置/方式 |
|---|---|
| §0 范围（仅 live 标量 FP；无宽度变更） | 复用 P2BX 84-bit sibling，无新布局宏/无 `PIPE2D_*`；`UISA_LUOP_WIDTH=162`、`UISA_P2B_WIDTH=84` 不变 |
| §1.1 8 路输出（7 decoder 输出 + `vm_bit`） | `QueueSpec.decoded_fields` 每 pipe 8 字段表（含 `vm_bit` legacy 源 `rf_pipe{6,7}_data[VIQ{0,1}_OPCODE-6]`） |
| §1.1 `vsew[1:0]` 活组合输入 | `rf_dp` 中 `p6map/p7map` `.vsew(rf_pipe{6,7}_data[VIQ{0,1}_VSEW-1:VIQ{0,1}_VSEW-2])` |
| §1.1 strobe `ctrl_rf_pipe6/7_inst_vld` | `rf_dp` 新增两 input 端口并接 `p6det/p7det` `.issue_vld`；top 接 `idu_vfpu_rf_pipe{6,7}_gateclk_sel` |
| §2 P2DX 84-bit 编码规则 | mapper/detector 仅以 84-bit `rf_pipe6_p2b/rf_pipe7_p2b` 为载荷；无新字段/无第三份 sibling |
| §2.5 死 vector/dead scalar | mapper 由 B2 实现 type_viol+安全零；GEN 仅保证 84-bit 载荷与 8 路输出接线 |
| §2.6 p0map/p1map `fn==FMV_F_X` | `core/generator/p2bmap_gen.py` 三条 FP 规则加 `fn == \`UISA_FN_FMV_F_X`，重新生成 `core/rtl/ct_idu_uop_p0map.v/p1map.v` |
| §3.2 is_dp 双 create 4→2 投影 | 每队列 4 路 `is_inst{0..3}_read_p2b` 经 `ctrl_dp_is_dis_viq{0,1}_create{0,1}_sel` 4→2（4 sel 全合法）；gated `dp_viqX_create{0,1}_p2d`；ungated `dp_viqX_bypass_p2d = is_viqX_create0_p2d` |
| §3.2 is_viq/entry p2d 总线/寄存器 | `viqX_dp_issue_read_p2d`、`dp_viqX_{bypass,create0,create1}_p2d`；entry `x_create_p2d/x_read_p2d` 随 `create_clk`/`x_create_dp_en`；entry create mux 复刻 `viqX_entry_create_sel` 极性 |
| §3.2 rf_dp staging/mapper/mux/det | `rf_pipe6_p2b`/`rf_pipe7_p2b` 随 `rf_pipe{6,7}_clk`/`viq{0,1}_xx_issue_en`；p6map/p7map → `UISA_P2D_SWITCH` 逐字段 mux → p6det/p7det；8 路输出 `ifdef UISA_P2D/else` wrap |
| §3.2 top 连线/投影 | 新增 8 根 p2d wire 与 is_dp/is_viq0/is_viq1/rf_dp 连接；复用既有 `uisa_p2b_ir0..3` 投影（无新投影逻辑） |
| §3.2 `QueueSpec` 双宽度参数化 | `legacy_width=151/150`、`legacy_width_macro=VIQ0_WIDTH/VIQ1_WIDTH`、`width/width_last=84/83` 独立；`pipe_idx=6/7`；所有新 builder 参数化 `w/wl/p`，无硬编码 84/lsiq 字面量 |
| §3.2 锚点/DO-NOT-EDIT | 全部新站点复用既有单行/双行/四行稳定锚点或新唯一锚点；所有块带 marker（见 §3） |
| §3.2 pairing 证据格式 | `UISA_P2DPAIR FINAL queue=<viq0\|viq1> pipe=<6\|7> site=<name> count=%0d errors=%0d`（站点见 §4） |
| §3.3 Q12 断言/计数域 | `lch_rdy_hold`、`dlb_cnt`、`stall_hold`、`vdiv_gate`（仅 viq0）、`flush_cnt`、`q9_corner_obs` 纯观测导出（不改功能） |
| §3.4 Q8 观察-表征 | `q9_trig_cnt`（`!flush && cnt==7 && create0_en && create1_en`）、`q9_conflict_cnt`（同上且 `create0_in & create1_in != 0`）、`q9_cnt9_cnt`（`cnt==9`）；RTL/门控/行为不改 |
| §5.1/§5.2 mapper/detector 端口 | `ct_idu_uop_p{6,7}map`、`ct_idu_uop_p{6,7}det` 实例按契约 §5 字段表机械生成（两模块本体由 B2 实现） |
| §7.1 构建矩阵 define | 所有 P2D 块在 `UISA_P2D`；switch mux 在 `UISA_P2D_SWITCH`；不依赖 `UISA_P2C` 才定义的信号 |
| §10 GEN 验证所有权 | anchors 唯一性、`--check` byte-identical、default/shadow/p2b/p2c token 一致、P2D 组合可编译、Q8 计数器存在性 |

## 2. QueueSpec 扩展

新增通用字段（默认值保持既有 4 个 spec 行为不变）：

- `legacy_width_macro: str = ""`：legacy 宽度宏名（VIQ0_WIDTH / VIQ1_WIDTH），用于
  rf_dp staging 锚点与 legacy 位段注释；与 sibling `width/wl` 解耦。
- `pipe_idx: int = -1`：关联 RF staging pipe（6/7），驱动 pipe 编号名与 pairing token。

新增两个 `QueueSpec`：

| key | entries | width/wl | legacy_width/range/macro | pipe | iq/entry 文件 |
|---|---:|---|---|---:|---|
| `viq0` | 8 | 84/83 | 151 / `[150:0]` / `VIQ0_WIDTH` | 6 | `ct_idu_is_viq0.v` / `ct_idu_is_viq0_entry.v` |
| `viq1` | 8 | 84/83 | 150 / `[149:0]` / `VIQ1_WIDTH` | 7 | `ct_idu_is_viq1.v` / `ct_idu_is_viq1_entry.v` |

`decoded_fields`：pipe6/7 各 8 项（`eu_sel[12]`、`func[20]`、`imm0[3]`、
`inst_type[6]`、`oper_size[3]`、`ready_stage[3]`、`vimm[5]`、`vm_bit[1]`）。
legacy 表达式单源与 `_VIQ_RF_OUTPUT_LINES` 表逐行对齐现有 RTL。

新增成对参数化 builder（viq0/viq1 共用一套代码）：
`_viq_dp_sites`、`_viq_entry_sites`、`_viq_iq_sites`、`_viq_rf_dp_sites`、
`_viq_top_sites(specs)`。`build_viq_final_sites = build_lsiq_final_sites + P2D`；
`pipe_entry` 无新站点（复用既有 P2B 84-bit sibling）。

## 3. 最终锚点表（draft→final 校正）

锚点按 `rstrip()` 精确匹配且要求唯一；下表为实际落地锚点（`--emit`/`--check`
全表重放验证通过）。

| 文件 | 站点（site 名） | 锚点（需唯一） | action | 新增行数 |
|---|---|---|---|---:|
| `ct_idu_is_dp.v` | `viq{0,1}.dp.port_list` | `  viq1_viq_create0_entry,` | before | 3×2（含 marker 7×2） |
| `ct_idu_is_dp.v` | `viq{0,1}.dp.outputs` | `output  [150/149:0]  dp_viq{0,1}_create1_data;` | after | 3×2（7×2） |
| `ct_idu_is_dp.v` | `viq{0,1}.dp.decls` | `reg     [270:0]  is_viq{0,1}_create0_data;` | after | 11×2（15×2） |
| `ct_idu_is_dp.v` | `viq{0,1}.dp.create_mux` | 2 行：`//----` + `//                  Create Data for VIQ{0,1}` | before | 122×2（dp P2D 合计 +302） |
| `ct_idu_is_viqX.v` | `viqX.port_list` | `  viqX_dp_issue_read_data,` | after | 4（含 marker 8） |
| `ct_idu_is_viqX.v` | `viqX.inputs` | `input   [150/149:0]  dp_viqX_bypass_data;` | after | 3（7） |
| `ct_idu_is_viqX.v` | `viqX.outputs` | `output  [150/149:0]  viqX_dp_issue_read_data;` | after | 1（5） |
| `ct_idu_is_viqX.v` | `viqX.decls` | `reg     [150/149:0]  viqX_entry0_create_data;` | after | 106（viq0）/103（viq1） |
| `ct_idu_is_viqX.v` | `viqX.create_sels` | `//----------------entry0 flop create signals----------------` | before | 80（含 marker 82） |
| `ct_idu_is_viqX.v` | `viqX.issue_read_and_assert` | `//-----------------issue data path selection----------------` | before | 460（viq0）/434（viq1；viq1 无 vdiv_gate） |
| `ct_idu_is_viqX.v` | `viqX.entry{i}.create_conn` (i=0..7) | `conn(x_create_data, 38/37)` 行 | after | 1×8（含 marker 5×8） |
| `ct_idu_is_viqX.v` | `viqX.entry{i}.read_conn` (i=0..7) | `conn(x_rdy, 38/37)` 行 | after | 7×8（含 marker 11×8） |
| `ct_idu_is_viqX_entry.v` | `viqX.entry.port_list` | `  x_rdy,` + `  x_read_data,`（2 行） | replace | 8 端口 |
| `ct_idu_is_viqX_entry.v` | `viqX.entry.inputs` | `input   [150/149:0]  x_create_data;` | after | 1 |
| `ct_idu_is_viqX_entry.v` | `viqX.entry.outputs` | `output  [150/149:0]  x_read_data;` | after | 7 |
| `ct_idu_is_viqX_entry.v` | `viqX.entry.regs` | `reg     [31 :0]  opcode;` | after | 13 |
| `ct_idu_is_viqX_entry.v` | `viqX.entry.staging` | `//rename for read output` | before | 12 |
| `ct_idu_is_viqX_entry.v` | `viqX.entry.read_and_pair` | `assign x_read_data[VIQ{0,1}_VL:...VL-7]   = vl[7:0];` | after | ~170 |
| `ct_idu_rf_dp.v` | `rf_dp.viqX.port_list` | `  viq1_xx_issue_en` + `);`（2 行） | replace | 2×2 |
| `ct_idu_rf_dp.v` | `rf_dp.viqX.inputs` | `input   [150/149:0]  viqX_dp_issue_read_data;` | after | 2×2 |
| `ct_idu_rf_dp.v` | `rf_dp.viqX.decls` | `reg     [150/149:0]  rf_pipe{6,7}_data;` | after | 12×2 |
| `ct_idu_rf_dp.v` | `rf_dp.viqX.staging` | `rf_pipe{6,7}_dst_vreg_dup3[6:0] <= ...;` + `  end` + `end`（3 行） | after | 13×2 |
| `ct_idu_rf_dp.v` | `rf_dp.viqX.mapper_mux_det` | `assign pipe{6,7}_decd_opcode[31:0]         = rf_pipe{6,7}_data[VIQ{0,1}_OPCODE:...-31];` | after | 81×2 |
| `ct_idu_rf_dp.v` | `rf_dp.viqX.wrap_{8 fields}` | 8 条 `assign idu_vfpu_rf_pipe{6,7}_* = pipe{6,7}_decd_*;` | replace(`ifdef/else`) | 7×8+7×8（含 marker/ifdef；rf_dp P2D 合计 +368） |
| `ct_idu_top.v` | `top.p2d.include` | `// &ModuleBeg; @24` | before | 5 |
| `ct_idu_top.v` | `top.p2d.wires` | `wire             dp_biq_create_src0_rdy_for_bypass;` | before | 8 |
| `ct_idu_top.v` | `top.p2d.is_dp_conns` | 既有 4 行 `dp_aiq_sdiq_create1_src_sel/dp_biq_*` | after | 6 |
| `ct_idu_top.v` | `top.p2d.viq{0,1}_conns` | `viq{0,1}_dp_issue_read_data` 连接行（38/37） | after | 4×2 |
| `ct_idu_top.v` | `top.p2d.rf_dp_viq{0,1}_conns` | 3 行：`viqX_dp_issue_entry`/`viqX_dp_issue_read_data`/`viqX_xx_gateclk_issue_en`（39/38） | after | 2×2 |
| `ct_idu_top.v` | `top.p2d.projection` | `// &ModuleEnd; @269` | before | 7 |

与可行性草稿的差异（已按实际 RTL 校正，非契约偏离）：
- rf_dp staging 锚点：草稿写“`rf_pipe6_data[...] <= ...` 紧跟 `end`”，实际该行后还有
  `dst_vreg_dup{0..3}` 保持行；改用唯一的 `rf_pipe{6,7}_dst_vreg_dup3` 尾三行锚点。
- `rf_dp.viqX.port_list` 沿用既有 2 行锚点；`top` 的 viq 连接行宽度为 38/37（is_viq）
  与 39/38（rf_dp），已实测校正（viq1 rf_dp 最后一端口无逗号，故用前 3 行锚点）。
- `lch_rdy_hold` 使用固定 `[134:119]` 位段；`VIQX_LCH_RDY_*` 是 entry 模块局部
  parameter，不在 viqX 顶层可见（与 recon/entry RTL 一致）。

站点总数（`--queue all` emit）：
dp 38 sites（含 P2C 30 + P2D 8）、pipe_entry 10（无 P2D）、viq0 22、viq0_entry 6、
viq1 22、viq1_entry 6、rf_dp 92（含 P2C 66 + P2D 26）、top 29（含 P2C 21 + P2D 8）。
相对当前 P2C 树，P2D emit diff 为纯加法：`dp +302`、`viq0 +796`、`viq0_entry +170`、
`viq1 +767`、`viq1_entry +170`、`rf_dp +368`、`top +71`，**删除行 0**。

## 4. 配对断言 / 观察计数器（GEN 导出）

所有块在 `UISA_P2D` ifdef 内、带 DO-NOT-EDIT marker；均为纯观测/断言，不改功能。

### 4.1 配对 FINAL 站点（`UISA_P2DPAIR FINAL queue=... pipe=... site=... count= errors=`）

| site | 位置 | 语义 |
|---|---|---|
| `is_mux` | is_dp | `is_viqX_create{0,1}_p2d` 与 legacy create sel 4→2 期望逐位一致；count=create dp_en 拍 |
| `bypass_src` | is_dp | `dp_viqX_bypass_p2d === ungated is_viqX_create0_p2d`（同拍） |
| `create` | viqX iq | `entry_create_dp_en[i] -> entry{i}_create_p2d == (create_sel[i]?create1:create0)`；**不假设 create0_in/create1_in 互斥**（Q8 允许同 entry OR 写） |
| `entry` | viqX iq（聚合 8 entry） | entry 模块 capture 断言：`x_create_dp_en` 拍捕获后 payload 应为输入值 |
| `freeze` | viqX iq（聚合） | `frz && !x_create_en && !x_create_dp_en && !x_frz_clr` 期间 read payload 稳定 |
| `stable` | viqX iq（聚合） | `vld && !x_create_dp_en` 期间 payload 稳定 |
| `issue` | viqX iq | issue payload == `entry_issue_en[7:0]` 选中 entry（或 `create_bypass_empty` 时 bypass payload）；附 via_bypass/via_entry 计数 |
| `bypass` | viqX iq | `create_bypass_empty && bypass_en -> issue payload == bypass_p2d` |
| `replay` | viqX iq | per-entry sticky proxy（frz 观测或 launch-fail clear；create/flush/issue 清除） |
| `q9_corner_obs` | viqX iq | Q8 观察（见 4.2）；`count=q9_trig_cnt`，`errors=0`（不硬失败） |
| `lch_rdy_hold` | viqX iq | legacy `lch_rdy[15:0]`（`[134:119]`）在 issue read payload 与 legacy 选区一致 |
| `dlb_cnt` | viqX iq | `ctrl_entry_cnt_updt_vld/val` 与 legacy create/pop-dlb 公式逐位一致 |
| `stall_hold` | viqX iq | `ctrl_viqX_stall -> entry_ready[7:0]==0`（MTVR 交错保持） |
| `vdiv_gate` | viq0 iq（仅 pipe6） | `bypass_en && dp_viq0_create_vdiv && vfpu_idu_vdiv_busy == 0`（viq1 无 VDIV） |
| `flush_cnt` | viqX iq | 双 flush 域（fe/is/yy）后下一拍 `entry_cnt==0`；计数 flush 拍 |

`pair_clr = rtu_idu_flush_fe || rtu_idu_flush_is || rtu_yy_xx_flush`（双 flush
组合掩蔽；不阻断计数器自增）。

### 4.2 Q8（`cnt==7` 双 create）观察计数器

每个 viqX 模块内新增 3 个 32-bit `reg`（`ifdef UISA_P2D` 纯观测，无行为改动）：

- `uisa_p2d_viqX_q9_trig_cnt`：`!flush(fe/is/yy) && viqX_entry_cnt==4'd7 &&
  ctrl_viqX_create0_en && ctrl_viqX_create1_en` 拍数；
- `uisa_p2d_viqX_q9_conflict_cnt`：上述同拍且
  `|(viqX_entry_create0_in[7:0] & viqX_entry_create1_in[7:0])`（同 entry 冲突）；
- `uisa_p2d_viqX_q9_cnt9_cnt`：`!flush && viqX_entry_cnt==4'd9`（预测 full 丢失态）。

导出：
- `UISA_P2DPAIR FINAL queue=viqX pipe=6|7 site=q9_corner_obs count=<trig> errors=0`
- `UISA_P2D_Q9 queue=viqX pipe=6|7 trig=<n> conflict=<n> cnt9=<n>`
（`q9_corner_obs` 的 `errors` 恒 0，冲突/计数通过 `UISA_P2D_Q9` 信息行导出，避免
B1/B3 把 Q8 边角当硬失败；契约 §3.4 允许信息性站点并在报告文档化。）

### 4.3 p0map/p1map §2.6 修正

`core/generator/p2bmap_gen.py` 中 FMV 三条规则由
`oc==FP && opsz==B16/B32/B64` 收紧为
`oc==FP && fn==UISA_FN_FMV_F_X && opsz==B16/B32/B64`；重新生成
`core/rtl/ct_idu_uop_p0map.v` / `ct_idu_uop_p1map.v`（各 3 行变化）。
`fmv.h.x/fmv.w.x/fmv.d.x` 输出保持既有值；其它 live FP 行（fadd.s 等）落入 default
`type_viol=1` + 安全零；`LD_FP/ST_FP`（p3/p4）不受影响。

## 5. 构建 define / 正交组合

- 所有 P2D 站点用 `UISA_P2D` 包装；switch mux 用 `UISA_P2D_SWITCH`（共 2 处，位于
  rf_dp pipe6/7 mapper block）。
- 不引用 P2C 才定义的信号；矩阵组合验证见 §6。
- `uisa_defs.v` 已在 top 的 `UISA_P2D` include 块中 include（文件本身有
  `` `ifndef UISA_DEFS_V `` guard，多次包含安全）。
- 构建矩阵脚本 `ci/p2a/run_p2a.sh` 的 P2D 分支解析/用例门属 B1/B3 范围（契约 §7.2）；
  本 lane 未修改该文件（不在 GEN 写入范围），仅保证 define/guard/站点输出对齐。
  已用 Verilator 直接组合验证 `p2dparallel`/`p2dswitch`/`p2d 无 P2C`/`p2c 无 P2D`。

## 6. 验证证据（命令与退出码）

所有命令在 `/home/yanlu/m68k-c910` 执行（lint 在 `smart_run/work`，`SCR` 为临时模拟树）。

### 6.1 生成器 --emit / --check

```bash
python3 core/generator/vendor_surgery.py --emit --queue viq0 \
  --out /tmp/opencode/viq_emit
# exit 0; WROTE 8 文件: dp(38) pipe_entry(10) viq0(22) viq0_entry(6)
# viq1(22) viq1_entry(6) rf_dp(92) top(29)

python3 core/generator/vendor_surgery.py --emit --queue viq1 \
  --out /tmp/opencode/viq_emit1
diff -r /tmp/opencode/viq_emit /tmp/opencode/viq_emit1
# exit 0 (EMIT_PAIR_IDENTICAL=YES; viq0/viq1 为同一 pair 最终态)

python3 core/generator/vendor_surgery.py --check --queue viq0 \
  --target-dir /tmp/opencode/viq_emit
# exit 0; 8 文件 byte-identical
python3 core/generator/vendor_surgery.py --check --queue viq1 \
  --target-dir /tmp/opencode/viq_emit
# exit 0; 8 文件 byte-identical

python3 core/generator/vendor_surgery.py --check --queue all
# exit 0 (当前 P2C 树 + viq 基线未应用 P2D：14 文件 byte-identical)

python3 core/generator/vendor_surgery.py --check --queue lsiq
# exit 0 (6 文件 byte-identical; P2C 无回归)

rm -rf /tmp/opencode/viq_all_emit
python3 core/generator/vendor_surgery.py --emit --queue all \
  --out /tmp/opencode/viq_all_emit
# exit 0; WROTE 14 文件
python3 core/generator/vendor_surgery.py --check --queue all \
  --target-dir /tmp/opencode/viq_all_emit
# exit 0; 14 文件 byte-identical (P2D 已应用模拟树)
```

说明：`run_check_all()` 新增目标探测：目标文件含 `` `ifdef UISA_P2D `` 时使用
`build_viq_final_sites`（P2D 最终表），否则使用 `build_lsiq_final_sites`（P2C 最终表，
viq 四文件为空站点）。因此 `--check --queue all` 在 P2C 树与 P2D 树均 exit 0
（同时闭合 2c B1-REPORT §1.2 遗留的默认 `--check` 漂移项）。

### 6.2 编码层/生成器一致性

```bash
python3 core/generator/uisa_gen.py
python3 core/generator/uisa_gen.py --check
# exit 0 (match); git diff 仅新增 34 个 UISA_FN_*(FP) 宏

python3 core/generator/p2bmap_gen.py
python3 core/generator/p2bmap_gen.py --check
# exit 0 (match)

python3 core/generator/uisa_fp_adapter.py --selfcheck
# exit 0: UISA_P2D_SELFCHECK PASS ... union_rows=90 ops=34 payload_width=84 luop_width=162

python3 core/generator/p2bmap_audit.py
# exit 0: P2B_AUDIT RESULT PASS

python3 core/generator/golden_rv64.py --selftest
# exit 0: golden_rv64 selftest: 205 cases PASS
```

### 6.3 默认/既有配置 token 净表一致（8 文件 × 5 配置）

用 `verilator -E --no-timing` 预处理当前 vendored 树与 P2D 应用模拟树
（`/tmp/opencode/viq_all_emit`），去 `\`line`/注释/空行/压缩空白后逐文件比较：

```
TOKEN_IDENTITY cfg=none ok=1
TOKEN_IDENTITY cfg=SHADOW ok=1
TOKEN_IDENTITY cfg=SHADOW_P2 ok=1
TOKEN_IDENTITY cfg=SHADOW_P2_P2B ok=1
TOKEN_IDENTITY cfg=SHADOW_P2_P2B_P2C ok=1
# exit 0; 非 P2D 配置下 8 个 vendored 文件 token 净表逐位一致
```

vendored 树实际未被本 lane 修改：`git diff --stat C910_RTL_FACTORY` 无输出（0 文件）。
`core/generated/uisa_defs.v` 只新增 FN 宏、无既有宏/位图改动；`p0map/p1map` 改动是
契约 §2.6 要求的消费者判别式修正（仅影响 P2B+ 构建中的非 fmv FP payload）。

### 6.4 Verilator lint（build smoke；B2 模块用临时 stub）

模拟树：`/tmp/opencode/viq2d_build` = 拷贝 `C910_RTL_FACTORY` + `core/generated` +
`core/rtl`，用 `--emit --queue viq0` 产物覆盖 8 个 vendored 文件，并加入临时
`core/rtl/ct_idu_uop_p{6,7}map.v` / `p{6,7}det.v` stub（按契约 §5 端口，
**不在仓库、未提交**；B2 真实模块落地后替换）。

```bash
cd smart_run/work
SCR=/tmp/opencode/viq2d_build
CODE_BASE_PATH=$SCR/C910_RTL_FACTORY verilator --lint-only --top-module top \
  -O0 --x-assign 0 -Wno-fatal --no-timing +define+NO_DUMP \
  +define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2B +define+UISA_P2C \
  +define+UISA_P2D +incdir+$SCR/core/generated \
  -f ../logical/filelists/sim_verilator.fl $SCR/core/rtl/ct_idu_uop_*.v
# exit 0; %Error=0  (并行模式)

# switch 模式再加 +define+UISA_P2_SWITCH +UISA_P2B_SWITCH +UISA_P2C_SWITCH
#   +define+UISA_P2D_SWITCH
# exit 0; %Error=0

# 正交：P2D 不带 P2C（+UISA_SHADOW P2 P2_SWITCH P2B P2B_SWITCH P2D P2D_SWITCH）
# exit 0; %Error=0
# 非回归：P2C 不带 P2D（+UISA_SHADOW P2 P2B P2C）
# exit 0; %Error=0
```

生成代码无新增 Verilator 告警（除全仓既有 TIMESCALEMOD/UNOPTFLAT 外无本 lane 文件
告警）。单模块 `p0map/p1map` lint 亦 rc=0、`%Error=0`。

### 6.5 Q8 计数器存在性

```bash
grep -c "q9_trig_cnt\|q9_conflict_cnt\|q9_cnt9_cnt" \
  /tmp/opencode/viq_all_emit/ct_idu_is_viq0.v \
  /tmp/opencode/viq_all_emit/ct_idu_is_viq1.v
# viq0:15  viq1:15
grep -c "UISA_P2DPAIR FINAL" \
  /tmp/opencode/viq_all_emit/ct_idu_is_dp.v \
  /tmp/opencode/viq_all_emit/ct_idu_is_viq0.v \
  /tmp/opencode/viq_all_emit/ct_idu_is_viq1.v
# dp:4  viq0:13  viq1:12
```

配合 §6.4 lint（含 `q9_*` 块）→ grep 级 + 编译级存在性双证。

## 7. 偏离/缺口登记

1. **B2 模块未落地（依赖，不是偏离）**：`ct_idu_uop_p6map/p7map/p6det/p7det` 属 B2
   lane；GEN lint smoke 使用临时 stub（端口严格按契约 §5.1/§5.2，p6det/p7det 端口
   为 `legacy_/uop_/final_` 逐字段三总线 + `type_viol` + `compare_count/error_count/
   type_viol_count`）。B2 必须保持该端口名/位宽；若 B2 冻结的端口排序/命名与契约
   示意不同，需要同步 `vendor_surgery.py::_viq_rf_dp_sites` 并重跑 `--emit/--check`。
2. **配对推理模型未包含 Q8 硬失败**：`q9_corner_obs` 的 `errors=0` 固定，冲突计数
   走 `UISA_P2D_Q9` 日志行；符合 §3.4 “不把 Q8 当硬失败”，B1/B3 解析器需读
   `UISA_P2D_Q9`（或把 `count` 当观测计数）。
3. **Q8/Q9 计数无新增模块端口**：导出形式为 FINAL/日志 + 内部 reg（§3.4
   “FINAL/日志导出”）。若 B1 需要 top 级观测端口，可在 UISA_P2D 内加法扩展，不影响
   现有站点。
4. **构建矩阵脚本未改动**：`ci/p2a/run_p2a.sh` / `run_signoff.sh` 的 P2D 分支及
   检测器/配对解析器属 B1/B3 范围（写入范围约束）；本 lane 仅提供 define 名称、
   supervisor 站点 token 格式与 lint 组合验证。
5. **`--queue viq0/viq1` 语义为 pair 全量**：两个队列共享 is_dp/rf_dp/top，任一
   `--queue viq0` 或 `--queue viq1` 都从基线重放并输出/校验完整 VIQ0+VIQ1 对的 8 个
   文件（保证 byte-identical 幂等）。与可行性 §5.2 “viq pair 处理”一致。
6. **`--check --queue viq0/viq1` 在未应用 P2D 的目标树**打印 structural invariants
   verified（同 2c `run_check_lsiq` 语义），不因目标未应用而返回 1；应用后要求逐字节
   一致。
7. **`lch_rdy_hold` 固定 `[134:119]`**：`VIQX_LCH_RDY_*` 是 entry 模块局部 parameter，
   顶层不可见；按 RTL 参数实测两队列均 `[134:119]`（recon A4）。
8. **vendored RTL 未 application**：GEN 交付为生成器 + emit 产物 + 验证；B1 首件按
   流程执行 `--emit --queue viq0 --out C910_RTL_FACTORY/gen_rtl/idu/rtl`（或 `all`）
   落盘。当前 vendored 树保持 P2C 状态，`--check --queue all` 已兼容两种状态。
9. **本 lane 未跑完整仿真矩阵**（B3 范围）：未跑 shadow 5/5、ISA_FP tracecmp、
   Q8/Q9 定向用例、p2b/p2c mapper 穷举重跑；`p2bmap_audit` 与 `uisa_fp_adapter`
   自检仅覆盖结构与编码层，§2.6 行为回归需 B2/B3 按契约执行。
10. **`core/rtl/NWISA-DECODER-CONTRACT.md` 在 `git status` 中显示 modified**：非本 lane
    改动（本 lane 未触碰该文件），保留原状。

## 8. B1 / B2 交接说明

### B1（结构 lane）可依赖

- 生成器入口：`python3 core/generator/vendor_surgery.py --emit --queue viq0 \
  --out C910_RTL_FACTORY/gen_rtl/idu/rtl`（或 `--queue all` 写全 14 文件）；
  产物 8 文件（viq pair + 共享 dp/pipe_entry/rf_dp/top），纯加法、ifdef 门控。
- 已生成且可直接消费的适配信号：
  - is_dp: `dp_viq{0,1}_{bypass,create0,create1}_p2d`（bypass=ungated create0）；
  - is_viqX: 输入 `dp_viqX_{bypass,create0,create1}_p2d`，输出
    `viqX_dp_issue_read_p2d`；
  - entry: `x_create_p2d/x_read_p2d`；配对计数输出
    `uisa_p2d_viqX_{entry,freeze,stable}_{cnt,err}_o`；
  - rf_dp: 输入 `viq{0,1}_dp_issue_read_p2d`、`ctrl_rf_pipe{6,7}_inst_vld`，
    `rf_pipe{6,7}_p2b` 寄存器，映射/切换/检测器接线齐全。
- Pairing FINAL 站点名（可用于 `run_p2a.sh` 解析器）：
  `is_mux`、`bypass_src`、`create`、`entry`、`freeze`、`stable`、`issue`、
  `bypass`、`replay`、`q9_corner_obs`、`lch_rdy_hold`、`dlb_cnt`、`stall_hold`、
  `vdiv_gate`（仅 viq0）、`flush_cnt`；字段 `queue=viq{0,1} pipe={6,7}`。
- Q8 额外 token：`UISA_P2D_Q9 queue=viqX pipe=6|7 trig=<n> conflict=<n> cnt9=<n>`。
- B1 新增断言/解析器可直接在 `UISA_P2D` 内加法扩展；现有 legacy 选择网
  （`viqX_viq_create{0,1}_entry`、DLB/跨队优先级 `ctrl_dp_is_dis_viqX_create{0,1}_sel`）
  未改动，B1 断言可引用其恒等式。

### B2（译码面 lane）可依赖

- mapper 实例端口（`ct_idu_uop_p6map` / `p7map`）：
  `p2bx[83:0]`、`vsew[1:0]`、`eu_sel[11:0]`、`func[19:0]`、`imm0[2:0]`、
  `inst_type[5:0]`、`oper_size[2:0]`、`ready_stage[2:0]`、`vimm[4:0]`、
  `vm_bit`、`type_viol`；输入 payload 为 `rf_pipe{6,7}_p2b[83:0]`；
  `vsew` 取自 `rf_pipe{6,7}_data[VIQ{0,1}_VSEW-1:VIQ{0,1}_VSEW-2]`。
- detector 端口（`ct_idu_uop_p6det` / `p7det`）：
  `clk/cpurst_b/flush/issue_vld`，8 字段 `legacy_/uop_/final_` 三总线
  （`eu_sel/func/imm0/inst_type/oper_size/ready_stage/vimm/vm_bit`），
  `type_viol`，`compare_count[31:0]`、`error_count[31:0]`、
  `type_viol_count[31:0]`；`issue_vld = ctrl_rf_pipe{6,7}_inst_vld`；
  `flush = rtu_idu_flush_fe || rtu_idu_flush_is`；legacy 参照来自
  `pipe{6,7}_decd_*`（`vm_bit` 为 `rf_pipe{6,7}_data[VIQ{0,1}_OPCODE-6]`）。
- 输出边界 wrap：parallel 模式 final=legacy decoder（等价 legacy）；switch 模式
  final=canonical mapper（`UISA_P2D_SWITCH`），`vm_bit` 同步切 canonical
  `ext_func[8]`；`vimm_vld` 仍 legacy。
- `core/rtl/uisa_defs.v` 已包含 34 个 FP `UISA_FN_*` 宏；`p0map/p1map` 已按 §2.6
  收紧 `fn==UISA_FN_FMV_F_X`（B2 需重跑 p2b/p2c mapper 穷举/冲突检查）。
- B2 模块落地后，应将 `p6map/p7map/p6det/p7det` 加入构建文件集（`run_p2a.sh` 的
  extra files glob 目前未涵盖 `p6*/p7*`，由 B1/B3 扩展）并重跑本报告 §6.4 lint。

## 9. 未运行/跳过项

- 完整仿真矩阵（default/shadow/p2a/p2b/p2c/p2d 用例、tracecmp、shadow 5/5）：
  B3 范围；本 lane 仅 lint/token/生成器/自检级证据。
- P2D 定向用例与 Q8 触发验证：B3 范围。
- B2 mapper/detector 穷举、P2DDIV、mutation、S5 自包含：B2 范围。
- p2b/p2c mapper 穷举重跑（§2.6 行为回归）：B2/B3 范围。
