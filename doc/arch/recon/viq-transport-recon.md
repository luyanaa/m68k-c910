# VIQ 传输结构侦察（Pass 2d / lane R，recon，2026-12-30）

> 范围：只做结构侦察，不改 RTL/契约/生成器。路径约定：
> `IDU = C910_RTL_FACTORY/gen_rtl/idu/rtl/`，`CP0 = C910_RTL_FACTORY/gen_rtl/cp0/rtl/`，
> `VFPU = C910_RTL_FACTORY/gen_rtl/vfpu/rtl/`，生成器 = `core/generator/vendor_surgery.py`。
> 本文件服务 `pass2-plan.md` 的 **2d = pipe6+7 VIQ**（含“需先扩 ext_func 16→32”前置）
> 的契约冻结；解码语义本身不重做，pipe6/7 摘要引用
> `doc/arch/recon/rf-pipe-decoder-semantics.md` §6（下称 `semantics`）。

---

## 0. 前提核验（读前必看）

### 0.1 任务前提中已核实为真的部分 ✅

| 任务前提 | RTL 实测 | 证据 |
|---|---|---|
| VIQ 存在 | 存在，且是**两个队列** `viq0`/`viq1` | `IDU/ct_idu_is_viq0.v`（1857 行）、`IDU/ct_idu_is_viq0_entry.v`（1492 行）、`IDU/ct_idu_is_viq1.v`（1840 行）、`IDU/ct_idu_is_viq1_entry.v`（1482 行） |
| 文件名 | `ct_idu_is_viq0.v` / `ct_idu_is_viq0_entry.v` / `ct_idu_is_viq1.v` / `ct_idu_is_viq1_entry.v` | 目录实测 + `is_ctrl.v:1485-1514` 注释 “VFPU Issue Queue 0/1 (VIQ0/VIQ1)” |
| entry 数 | **每队 8 个**（`[7:0]` one-hot） | `ct_idu_is_viq0.v:525` `viq0_ctrl_full=(cnt==4'd8)`；`ct_idu_is_viq1.v:519`；create 优先级 `viq0.v:629-691` |
| 载荷宽度 | **VIQ0 = 151 bit**（`[150:0]`）、**VIQ1 = 150 bit**（`[149:0]`）；两队不对称 | `viq0_entry.v:392,396,438`（`VIQ0_WIDTH=151`）、`viq0.v:468`；`viq1_entry.v:388,392,433`（`VIQ1_WIDTH=150`）、`viq1.v:462`；dispatch 同表 `is_dp.v:1817,1868` |
| 发射 pipe | **VIQ0→pipe6（VFPU0）**，**VIQ1→pipe7（VFPU1）** | `viq0_dp_issue_read_data` 只在 `rf_dp.v:673,4541` 捕获进 `rf_pipe6_data[VIQ0_WIDTH-1:0]`，pipe6 解码器 `rf_dp.v:4749-4764`；`viq1_dp_issue_read_data` 捕获进 `rf_pipe7_data`（`:677,4948`），pipe7 解码器 `:5156` 附近；top 连线 `ct_idu_top.v:3335-3350,5628-5725,6398-6403` |
| 单口 issue | 每队**单 issue 口**（8:1 mux），与 LSIQ 的“一队双 issue 口”不同 | `viq0.v:1068-1114`、`viq1.v:1059-1105`；仲裁 `viq0.v:1030-1055` |

### 0.2 必须对任务/计划表述做的前提修正 ⚠

**修正 1 — VIQ 不是“一个队列双发射口”，而是“双队列 pair + 各自单发射口 + 跨队 DLB”。**
`viq0`/`viq1` 各 8 entry、各自 `create0/create1` 双 create 口、各自 8:1 issue mux；
两队在 ID 侧由 `ctrl_ir_inst*_viq01` 的“可去任意 VIQ”类型通过
`ctrl_viq_dlb_en` 动态负载均衡改派到 VIQ1（`ir_ctrl.v:1377-1408,1329-1337`；
DLB 计数逻辑 `ir_ctrl.v:1268-1325` 附近，`viq0/1_ctrl_entry_cnt_updt` 端口 `ir_ctrl.v:285-288`）。
因此 2d 结构形态更接近 **2b AIQ0/AIQ1 的双队列**（不是 2c LSIQ 的一队双口）。

**修正 2 — 本 vendored openC910 RTL 的向量 ISA 被硬关断；“VIQ=vector issue queue”只是 RTL 命名，活语义面是标量 FP。**
证据链（全部实测）：
- ID 侧：`ct_idu_id_decd.v:2839` `assign x_vec_inst = 1'b0;` →
  `:2849` `decd_inst_vec = x_vec_inst = 0`；`:794` `assign decd_sel[5] = 1'b0;`
  因此整张 vector 译码表 `decd_vec_inst_type` 永不选中（`:851-949` case 的第 5 路死）；
  `:714-715` `decd_vlsu_illegal=0; vlsu_ld_srcv2_vld=0;`（VLSU/`x_vmb` 亦死，`:460-465`）。
- RF 侧：`ct_idu_rf_pipe6_decd.v:478` 与 `ct_idu_rf_pipe7_decd.v:485`
  `assign decd_vec_inst = 1'b0;` → pipe6/7 的 vector 译码表全死，输出恒走
  `decd_fpu_*` 路径（`pipe6_decd_eu_sel` 高位 7 位恒 0：`:481-482`）。
- CP0 侧：`cp0/rtl/ct_cp0_regs.v:2589-2591` `vtype_vill=1'b1; vtype_vsew=0; vtype_vlmul=0;`
  且 `:2614` `vl_vl=8'b0`；`cp0_idu_vill` 恒 1（`:2596`）。因此所有 vector 编码在 ID 被判
  illegal / 走 SPECIAL，永远不进 VIQ。
- **活的 VIQ 内容 = 标量 FP（含 zfh half 与 FMA）**：ID FP 译码 `decd_fp_sel`
  = OP-FP `1010011` 或 FMA `{op[6:4],op[1:0]}==5'b10011`（`id_decd.v:403-404`），
  FP 行归 `PIPE67`/`PIPE6`/`PIPE7`（`id_decd.v:1700-2240`），
  `IR_INST_TYPE` 的 PIPE6/7/67 位经 `ir_dp.v:1418-1431` 映射成
  `IS_CTRL_PIPE6/7/67`，再由 `ir_ctrl.v:1237-1250` 进入 `viq0/viq1` 分派。
  floor `ISA_FP`（180 条 half/full FP）在 p2 矩阵中确实跑通（`ci/floor/FLOOR.md:154`、
  `P2C-B3-REPORT.md:157,229`），反证 FP 路径活。

**修正 3 — 计划前提“ext_func 16→32”只需（且只应）针对 canonical 编码裁决，不是现有 RTL 的硬阻塞；**
`uop-spec.md:58` 已写明“VFPU 现状需 func[19:0]+eu_sel[11:0]”，正好 32 bit；
pipe6/7 解码器实测输出 `eu_sel[11:0]` + `func[19:0]`（`pipe6_decd.v:32-33`）。
但当前活路径只用 `decd_fpu_eu_sel[4:0]`（高位 7 位 0）+ `decd_fpu_func[19:0]`，
vector 专属的 `decd_vec_*` 全是死逻辑；故 16→32 是“为未来/全量 canonical 微功能面预留”，
还是“仅为 scalar FP 路径编码”，属 oracle 级范围裁决（见 §F/§H）。

**结论**：任务要求核验的“VIQ 存在、文件名、entry 数、载荷宽度、issue pipe6+pipe7”**全部为真**，
无前提性阻塞；但 0.2 的三条修正必须写入 2d 契约范围声明，否则会把死 vector 逻辑当成可验证活语义面。

---

## A. VIQ 队列结构

### A1. entry 数、宽度、文件名

| 事实 | 证据 |
|---|---|
| 队列文件 `ct_idu_is_viq0.v`（1857 行）、`ct_idu_is_viq1.v`（1840 行）；entry 文件 `ct_idu_is_viq0_entry.v`（1492 行）、`ct_idu_is_viq1_entry.v`（1482 行） | 目录 wc 实测 |
| 每队 entry 数 = **8**，one-hot 向量 `[7:0]` | `viq0.v:525` `viq0_ctrl_full=(cnt==4'd8)`；`viq1.v:519`；`viq0.v:610-617` `entry_vld[7:0]`；`viq0.v:629-691` 8 entry 优先级 |
| VIQ0 载荷宽度 **151**，VIQ1 载荷宽度 **150**；仅最高位布局相差 1 bit（见 A4） | `viq0_entry.v:392` / `viq0.v:468` / `is_dp.v:1817`；`viq1_entry.v:388` / `viq1.v:462` / `is_dp.v:1868` |
| 每队 8 个 `ct_idu_is_viq{0,1}_entry` 实例 | `viq0.v:1227` 起实例连接（每 entry 一段，共 8 个，`viq0.v:1227..1857`；`viq1.v` 同构） |

### A2. Create 端口结构（**与 BIQ/LSIQ 同族：内部优先级分配 + 双 create0/1**）

- create 端口使能：VIQ0/VIQ1 各有 create0/1 × de/dp_en/gateclk_en，来自 `is_ctrl`：
  `ctrl_viq0_create0_en = is_dis_viq0_create0_en && !ctrl_is_dis_stall`；
  `ctrl_viq0_create0_dp_en = is_dis_viq0_create0_en && !viq0_ctrl_full`；
  `ctrl_viq0_create0_gateclk_en = is_dis_viq0_create0_en`（`is_ctrl.v:1485-1491`；
  create1 同构 `:1496-1502`；viq1 `:1504-1514`）。**full 只看 cnt==8，不按 1_left 抑制 create1**
  （`is_ctrl.v:1488,1498`；`viq0.v:525`）。
- dispatch 侧（IR 4 slot → 每队 2 create）：
  `ctrl_ir_pre_dis_viq0/1_create0/1_en/sel`（`ir_ctrl.v:74-81,331-338,2159-2392`）；
  IR 分派新类型为 `IS_CTRL_PIPE6`（VIQ0）、`IS_CTRL_PIPE7`（VIQ1）与
  `IS_CTRL_PIPE67`（任一 VIQ），`ir_ctrl.v:1237-1250`；DLB 把 `viq01` 改派到 viq1
  （`ir_ctrl.v:1377-1408`）。IS 寄存：`is_ctrl.v:1028-1035,1076-1083,1124-1135` 区。
- entry slot 内部优先级分配：
  - create0：从 entry 0→7 找第一个 `!vld`（`viq0.v:629-658` 注释 + 优先级链）；
  - create1：从 entry 7→0 找第一个 `!vld`（`viq0.v:662-690`）；
  - 二者不互相排除（`create1_in` 只看 `entry_vld`，见 `:673-689`），由
    `ctrl_viq*_create*_dp_en` 门控。
- create enable 合并：`viq0_entry_create_en[7:0] = {8{create0_en}}&create0_in |
  {8{create1_en}}&create1_in`（`viq0.v:702-704`），dp_en/gateclk 同构（`:721-738`）。
- per-entry data/frz/agevec mux：12 个/此处 8 个 `if(!viq0_entry_create_sel[i])`
  （`viq0.v:770-980`）；`viq0_entry_create_sel[7:4] = {4{create1_dp_en}}&create1_in[7:4]`，
  `[3:0] = ~({4{create0_dp_en}}&create0_in[3:0])`（`viq0.v:764-766`）。
  **极性分段与 BIQ/LSIQ 完全同形**；高半选 create1、低半默认选 create0。
  `create_frz = viq0_bypass_dp_en` 仅 create0 分支（`viq0.v:778-779,785`）。
- **跨队 create-entry 广播**：`viq0_viq_create0/1_entry[7:0]`（`viq0.v:696-697`）
  是 `create0/1_in` 的 one-hot，输出给其它队列/自身 entry 的 `ct_idu_is_aiq_lch_rdy_1`
  （见 A6/Q10）；`viq0/is_viq1` 端口都有 `viq0/viq1_viq_create0/1_entry`。
- **与 AIQ/BIQ/LSIQ 模板偏差**：
  - create0/1 4→2 mux 来自 `is_dp.v:6424-6545`（viq0）与 `:6699-6820`（viq1），
    sel==0 在 **全部** create0/1 均合法映射 inst0..3（`is_dp.v:6442-6470` 等），
    不像 LSIQ create1 sel0 invalid；
  - 每 entry 的 `create_lch_rdy` 需从 cross-queue create-entry 位图计算（见 A6），
    `create_data` 含 16 bit `LCH_RDY_VIQ0/VIQ1`（见 A4）。

### A3. Issue 结构（每队单口 → pipe6/pipe7）

- type 掩码：VIQ **没有** load/store/bar 类型过滤；`viq0_entry_ready[i] = viq0_entryi_rdy`
  （`viq0.v:1008-1015`），entry 内 `x_rdy` 已综合 vld/frz/stall/vdiv/src-ready（`viq0_entry.v:1480-1487`）。
- 仲裁：每队 **全局 agevec 最老就绪优先**：
  `viq0_older_entry_ready[i] = |(agevec & other_ready)`（`viq0.v:1030-1051`），
  `viq0_entry_issue_en[7:0] = ready & ~older_entry_ready`（`viq0.v:1055`）；
  至多 1 entry/拍发射。
- issue 使能：`viq0_xx_issue_en = |{viq0_bypass_en, viq0_entry_ready[7:0]}`（`viq0.v:1017-1018`）；
  `viq0_xx_gateclk_issue_en = bypass_gateclk_en || |entry*_vld_with_frz`
  （`viq0.v:1020-1028`，包含所有 vld_with_frz 而非仅 ready）。
- issue 指示号：`viq0_dp_issue_entry[7:0] = viq0_create_bypass_empty ?
  viq0_entry_create0_in[7:0] : viq0_entry_issue_en[7:0]`（`viq0.v:1068-1070`）；
  bypass 时给的是 **create0_in 的 one-hot 槽号**，RF `rf_pipe6_iq_entry` 据此 pop
  （`rf_dp.v:4540`；`dp_viq0_rf_lch_entry = rf_pipe6_iq_entry`: `rf_dp.v:4731`）。
- bypass：
  `viq0_create0_rdy_bypass = ctrl_viq0_create0_en && !cp0_idu_iq_bypass_disable &&
  !ctrl_viq0_stall && !(dp_viq0_create_vdiv && vfpu_idu_vdiv_busy) && srcv0/1/2/vm_rdy_for_bypass`
  （`viq0.v:584-591`），create0-only；
  空队条件 `viq0_create_bypass_empty = !|entry*_vld_with_frz`（`viq0.v:619-626`）；
  `viq0_bypass_en = empty && create0_rdy_bypass`（`viq0.v:699-700`），dp/gateclk 同构 `:715-718`。
  bypass 数据由 `is_dp` 从 **未门控** create0 派生并特化（`is_dp.v:6635-6650`、viq1 `:6907-6964`；
  见 B8）；`dp_viq0_bypass_data`。

### A4. Entry 载荷位图（VIQ0 151-bit；VIQ1 150-bit，差异标注）

参数全表在 `viq0_entry.v:390-438`（`viq0.v:468`、`is_dp.v:1817-1863` 同表）；
VIQ1 在 `viq1_entry.v:386-433`、`is_dp.v:1868-1913`。下表字段范围按参数起点推导
（LSB-first，单位 bit）：

| 位段（VIQ0） | 位段（VIQ1） | 宽 | 字段 | 读/写事实与分类 |
|---|---|---:|---|---|
| `[150:143]` | `[149:142]` | 8 | VL | 向量运行配置快照；VIQ0/1 均从 IR/IS `IS_VL[7:0]` 进入 create（`is_dp.v:6538` 等），传入 VFPU `idu_vfpu_rf_pipeX_vl`（`rf_dp.v:4856`）。当前父环境 `vl_vl=0` 恒 0（`cp0_regs.v:2614`）。**配置侧带，非 canonical** |
| `[142:140]` | `[141:139]` | 3 | VSEW | 配置快照（3 bit 存，但 pipe decoder 只用低 2 bit：`RF` 切片 `VSEW-1:VSEW-2`，`rf_dp.v:4764`）；传入 VFPU `vsew[1:0]`（`:4855`）。当前恒 0（`cp0_regs.v:2590`） |
| `[139:138]` | `[138:137]` | 2 | VLMUL | 配置快照；传入 VFPU `vlmul`（`rf_dp.v:4854`）；当前恒 0（`cp0_regs.v:2591`） |
| `[137]` | — | 1 | **VMUL** | VIQ0 独有；IS_VMUL（`is_dp.v:6541`）；同时 RI 解码的向量乘标记（`ir_decd.v:625-645`，当前 vector 路径死）；`rf_ctrl.v:1254` 使用；偏调度微控制 |
| — | `[136]` | 1 | VMUL_UNSPLIT | VIQ1 独有（等价替代 VDIV 位）；`is_dp.v:6865`；`rf_dp.v:5141` 消费 `dp_ctrl_rf_pipe7_vmul_unsplit`；`rf_ctrl.v:1251-1252` |
| `[136]` | `[135]` | 1 | VMLA_SHORT | 调度标记；`is_dp.v:6542`；`rf_dp.v:4853` 传 `idu_vfpu_rf_pipeX_vmla_short` / `dp_ctrl_is_viq*_issue_vmla_short`（`:4522`） |
| `[135]` | — | 1 | **VDIV** | VIQ0 独有；IS_VDIV（`is_dp.v:6543`），产生自 `decd_vdiv`（ID/IR 均按 opcode 模式，标量 fdiv/fsqrt + 向量 div/sqrt：`ir_decd.v:528-537`）；用于 `x_rdy` 的 `!vdiv && vfpu_idu_vdiv_busy`（`viq0_entry.v:1483`）与 bypass 同条件（`viq0.v:587-589`）；**活（fdiv/fsqrt）** |
| `[134:127]` | `[134:127]` | 8 | LCH_RDY_VIQ1 | 跨队 launch-ready 位图；`is_dp.v:6545,6594` 写入；`rf_dp.v:4524` 输出集合成 `dp_ctrl_is_viq0_issue_lch_rdy[15:0]` |
| `[126:119]` | `[126:119]` | 8 | LCH_RDY_VIQ0 | 同上 `is_dp.v:6545,6594` |
| `[118:116]` | `[118:116]` | 3 | VMLA_TYPE | 微调度类别；`is_dp.v:6546`；传 VFPU `vmla_type`（`rf_dp.v:4851`）与 RF control `vmla_rf`（`:4523`） |
| `[115:109]` | `[115:109]` | 7 | SPLIT_NUM | 向量/FP split 序号（来自 `IR_SPLIT_NUM`，`ir_dp.v:2090`、`split_long.v:3205` 等）；传 VFPU `split_num`（`rf_dp.v:4852`） |
| `[108]` | `[108]` | 1 | SPLIT_LAST | split 尾片标记；`is_dp.v:6548` |
| `[107]` | `[107]` | 1 | MFVR | `decd_mfvr`（`ir_decd.v:539-545`：fmv.x.w/h/d、fclass 等；活）→ RF control `ctrl_rf_pipeX_mfvr_vld`（`rf_ctrl.v:1144-1146`） |
| `[106]` | `[106]` | 1 | VMLA | `ir_rt_inst*_vmla = IR_FMLA || IR_VMLA`（`ir_dp.v:1705-1709` 区）；标量 FMA（`x_fmla`，`id_decd.v:437`）与向量 vmla 共用；`rf_dp.v:4737/5144` `dp_fwd_rf_pipeX_vmla`；VFPU 链接 `x_entry_vmla` |
| `[105:96]` | `[105:96]` | 10 | SRCVM 包 | `[105]` LSU_MATCH，`[104:98]` VREG[6:0]，`[97]` WB，`[96]` RDY；`is_dp.v:6551-6552`；entry 读/依赖见 §A6 |
| `[95:85]` | `[95:85]` | 11 | SRCV2 包 | `[95]` LSU_MATCH，`[94]` MLA_RDY，`[93:87]` VREG[6:0]，`[86]` WB，`[85]` RDY（`viq0_entry.v:412-416,956-966`；`ct_idu_dep_vreg_srcv2_entry.v:??` 包映射：`x_create_data[10:0]`） |
| `[84:75]` | `[84:75]` | 10 | SRCV1 包 | `[84]` LSU_MATCH，`[83:77]` VREG[6:0]，`[76]` WB，`[75]` RDY（`viq0_entry.v:408-411,889-891`） |
| `[74:65]` | `[74:65]` | 10 | SRCV0 包 | `[74]` LSU_MATCH，`[73:67]` VREG[6:0]，`[66]` WB，`[65]` RDY（`viq0_entry.v:402-406,831-833`） |
| `[64:60]` | `[64:60]` | 5 | DST_EREG | FP/EREG 目的物理 tag（`rtu_idu_alloc_ereg`；`ir_dp.v:1499-1502,1733-1734`） |
| `[59:53]` | `[59:53]` | 7 | DST_VREG | 向量/FP 目的物理 tag（`ir_rt_inst0_dst_vreg`: `ir_dp.v:1727-1730`；高 bit 区分 vreg/FP） |
| `[52:46]` | `[52:46]` | 7 | DST_PREG | 整数目的物理 tag（`rtu_idu_alloc_preg`；`ir_dp.v:1505-1508`） |
| `[45]` | `[45]` | 1 | DSTE_VLD | EREG 目的有效 |
| `[44]` | `[44]` | 1 | DSTV_VLD | 向量/FP 目的有效 |
| `[43]` | `[43]` | 1 | DST_VLD | 整数目的有效 |
| `[42]` | `[42]` | 1 | SRCVM_VLD | 向量 mask（v0）源有效 |
| `[41]` | `[41]` | 1 | SRCV2_VLD | srcv2 有效 |
| `[40]` | `[40]` | 1 | SRCV1_VLD | srcv1 有效 |
| `[39]` | `[39]` | 1 | SRCV0_VLD | srcv0 有效 |
| `[38:32]` | `[38:32]` | 7 | IID | ROB 年龄元数据 |
| `[31:0]` | `[31:0]` | 32 | OPCODE | **legacy pipe6/7 decoder 唯一译码输入**（`rf_dp.v:4763,5169` 附近）；另有直接位 `opcode[25]` 作为 `vm_bit` 旁带（`rf_dp.v:4857,5263`）；本 pass 不删 |

**宽度求和校验**：VIQ0 = 8+3+2+1+1+1+1 +8+8+3+7+1+1+1 +10+11+10+10 +5+7+7+3 +4+1 +7+32
= 16+16+16+41+22+4+7+32 = **151**；VIQ1 去掉 VDIV 位 = **150**（`viq0/viq1` 顶部差 1 bit 的
`VMUL` vs `VMUL_UNSPLIT` 占用位置：`viq0_entry.v:394-405` vs `viq1_entry.v:390-401`）。
注意 VIQ1 的 `VMUL_UNSPLIT`=136、`VMLA_SHORT`=135、`LCH_RDY_VIQ1`=134，与 VIQ0 的
`VMUL`=137、`VMLA_SHORT`=136、`VDIV`=135、`LCH_RDY_VIQ1`=134 不一致；**sibling 载荷宽度必须
分别参数化 151/150（或统一 151 并对 VIQ1 做高位对齐），不能硬编码单一宽度**。

补充：VIQ entry 内还有内部状态字段（不在 `x_read_data` 的 151/150 payload 里）：
`vld`/`frz`/`agevec[6:0]`/`lch_rdy_viq0/viq1_create*_src_match` 等（`viq0_entry.v:181-205`），
`x_read_data` 只读 payload + 跨队 lch_rdy（`:748-766,1248-1270`）。

---

## B. Dispatch 路径（is_dp → VIQ0/VIQ1）

### B8. 271-bit IS word → VIQ 151/150 create 数据投影

- 上游 IS 4-slot 存储共用通用 271-bit `ct_idu_is_pipe_entry`（4 个 `is_instN_read_data`，
  `is_dp.v:2134-2456`；VIQ 没有独立 pipe_entry）。IS word 字段表见 `is_dp.v:1498-1680`
  （`IS_VL=269, IS_VSEW=253, IS_VLMUL=250, IS_VMUL=248, IS_VMUL_UNSPLIT=247,
  IS_VMLA_SHORT=246, IS_VMLA_TYPE=245, IS_SPLIT_NUM=242, IS_SPLIT_LAST=231,
  IS_MFVR=230, IS_VMLA=228, IS_VDIV=227, IS_VIQ_SRCV12_SWITCH=256, IS_DST_EREG=170,
  IS_DST_VREG=158, ...`）。
- is_dp 4→2 选择（viq0）：
  - create0：`case(ctrl_dp_is_dis_viq0_create0_sel[1:0]) 0..3 → is_inst0..3_read_data`
    并同步取 `is_instN_iid`、`is_instN_lch_rdy_viq0/1`（`is_dp.v:6424-6475`）；
  - create1 同 case 0..3 全合法（`:6478-6525`）；viq1 同构 `:6699-6775` 等。
- 271→151/150 投影（逐位 assign）：
  - `is_dp.v:6538-6560`（viq0 create0）、`:6589-6611`（cre1）、`:6635-6650`（viq0 bypass）；
    viq1 `:6819-6841`、`:6863-6885`、`:6907-6959`。
  - `VL/VSEW/VLMUL ← IS_*`、`VMUL/VMUL_UNSPLIT/VMLA_SHORT/VMLA_TYPE/SPLIT_NUM/SPLIT_LAST/
    MFVR/VMLA/VDIV ← IS_*`、`DST_* ← IS_*`、`SRCV*` 包 ← `IS_SRCV*`；
  - **`IS_VIQ_SRCV12_SWITCH` 特化**：当交换位=1 时，`SRCV1`/`SRCV2` 的 vld/vreg/wb/lsu_match
    在 create0/1 与 bypass 上互换（`is_dp.v:6553-6608`、viq1 `:6876-6938`）；
    这是 VIQ 独有的源序号交换（配合 `vmla_srcv2`/`.vf` 形式与复用同发 slot），2d payload
    投影不得漏掉。
  - **bypass 数据特化**（`is_dp.v:6635-6675` / viq1 `:6907-6964`）：
    `SRCVM_LSU_MATCH=0, SRCV2_LSU_MATCH=0, SRCV*_RDY=0, SRCV2_DATA 高位=0`，
    其余取自 `is_viq*_create0_data`（**未门控**而不是 `dp_viq*_create0_data`）；
    `SRCV1/2` 按 `IS_VIQ_SRCV12_SWITCH` 交换。
  - `dp_viq*_create0/1_data` 输出有 `{W{gateclk_en}}` 门控（`is_dp.v:6535,6585`；
    viq1 `:6810,6860` 附近），bypass 无 gateclk 门控——与 LSIQ oracle 增补 (b) 同构，
    2d sibling 必须遵守：`dp_viq*_bypass_p2d` 取 **ungated** create0 sibling。
  - bypass ready 标志：`dp_viq0_create_srcv0/1/2/vm_rdy_for_bypass`（`is_dp.v:6961-6964`
    为 viq1；viq0 在其前 `is_dp.v:...` 附近）与 `dp_viq0_create_vdiv`（viq0 only，`is_dp.v:...`）。
- `viq0_viq_create0_entry/1_entry` 反向输出用于 `ct_idu_is_aiq_lch_rdy_1` 的跨队 lch_rdy 计算，
  见 B9。
- **dispatch 同拍多 VIQ**：IR 每拍最多 4 个 VIQ 类型（`ctrl_ir_pre_dis_3/4_viq*` 条件
  `ir_ctrl.v:1459-1505` 区、2136-2154）；VIQ0/VIQ1 各 2 create，4 种优先级
  `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1`（`ir_ctrl.v:2157-2186` 注释 + 表达式），
  生成器必须复刻此跨队 create 选择优先级（不是单队 sel 映射）。

### B9. 元数据路径（dst_*、srcv* 包、lch_rdy）

- **dst_ereg/dst_vreg/dst_preg**：IR stage 分配自 rename：
  `ir_instN_dst_preg = rtu_idu_alloc_pregN`、`dst_ereg = rtu_idu_alloc_eregN`、
  `dst_vreg = rtu_idu_alloc_vregN`（`ir_dp.v:1489-1508`）；
  IR→IS 写入 `IS_DST_EREG/IS_DST_VREG/IS_DST_PREG`（`ir_dp.v:2125-2129,2149`）；
  is_dp 投影到 VIQ `DST_*`（`is_dp.v:6558 区`）。
  FP 目的寄存器的合并：`dstv_vld = IR_DSTF_VLD || IR_DSTV_VLD`（`ir_dp.v:1709` 区），
  `dst_vreg` 高位区分 FP(`1'b0`) 与 vector(`1'b1`)（`ir_dp.v:1727-1730`）。
- **srcv* 包**：IS 的 `IS_SRCV*_VLD` 由 `IR_SRCF*_VLD || IR_SRCV*_VLD` 合并（FP/vector 源共路，
  `ir_dp.v:1705-1707`）；srcv*_data 由 `ct_idu_dep_vreg_entry`/`..._srcv2_entry` 的
  `x_read_data` 回来：
  `VIQ0_SRCV0_WB ← read_srcv0_data[1]`、`VREG ← read[8:2]`、`srcv0_rdy_for_issue ← read[9]`
  （`viq0_entry.v:831-833`），`srcv2_rdy_for_issue ← read[10]`、`VREG ← [8:2]`（`:961-963`），
  srcvm 同（`:1024-1026`）；`x_rdy` 取四个 ready（`:1480-1487`）。
  依赖更新源：`vfpu_idu_ex1/2/3_pipe6/7_*`、`lsu_idu_*_pipe3_vload_*`（`dep_vreg_entry.v:120-160`
  区），以及 VMLA 转发 `vfpu0/1_vreg_fwd_vld` / `x_entry_vmla`（`dep_vreg_srcv2_entry.v:367-392`）。
- **lch_rdy_viq0/1**：`is_dp.v:3995-4040` 等（每 slot 一套）用 `is_inst01/02/03_src_match[3]`
  比较当前 slot 的 `srcv2_vreg` 与同拍其它 slot 的 srcv2_vreg，再与目标队列的
  `ctrl_is_viq{0,1}_create{0,1}_entry[7:0]` 相与，得到 8-bit `is_instN_lch_rdy_viq0/1`；
  `is_inst3_lch_rdy_viq0/1 = 8'b0`（`is_dp.v:4930-4931`）。该 16-bit 打包为
  `LCH_RDY_VIQ0/VIQ1` 进 VIQ entry；entry 内每个 `ct_idu_is_aiq_lch_rdy_1` 额外接
  `x_create_entry[1:0]={create1,create0}` 与 `src_match`（`viq0_entry.v:1077-1113`），输出
  `x_read_data[LCH_RDY_*]` 供 RF/下游做同拍 vreg 依赖加速。**这是 VIQ 独有的跨队/跨 slot
  vreg 依赖旁路，不能当普通 load 数据搬；B1 必须保留其 create/issue 同拍关系。**
- 与 2c/BIQ 类比：VIQ **无 dst_preg 独立时钟分组**（所有 payload 字段除 `dst_vreg`/`dst_ereg`/
  `dst_preg` 有各自的 `create_vreg/ereg/preg_clk` 派生始终使能外，其余字段共用 `create_clk`；
  `viq0_entry.v:481-541,644-742`）。`dst_preg`/`dst_ereg`/`dst_vreg` 有各自 gateclk
  （`create_vreg_clk_en = x_create_gateclk_en && x_create_data[DSTV_VLD]` 等，`:481-526`），
  generator sibling 需复用同条件或与主字段同拍（payload 数据不参与控制，沿用 2c 的
  “payload sibling 跟随主 create_clk/x_create_dp_en”原则即可）。

---

## C. Issue → decoder 边界

### C10. `rf_dp` 中 VIQ issue 输出到 pipe6/pipe7 decoder / VFPU 的精确接线

- `rf_dp` 输入：`viq0_dp_issue_entry[7:0]`、`viq0_dp_issue_read_data[150:0]`、
  `viq1_dp_issue_entry[7:0]`、`viq1_dp_issue_read_data[149:0]`（`rf_dp.v:672-677`），
  `viq0/1_xx_issue_en`、`viq0/1_xx_gateclk_issue_en`（`:674-679`）。
- staging：
  - pipe6：`reg [150:0] rf_pipe6_data`（`rf_dp.v:1169`），`rf_pipe6_clk_en =
    viq0_xx_gateclk_issue_en`（`:4478`），写入 `else if(viq0_xx_issue_en)` 捕获
    `viq0_dp_issue_read_data` 与 `viq0_dp_issue_entry`（`:4525-4545`）；同时存储重复
    `rf_pipe6_dst_vreg_dup0..3[6:0]`（同 `VIQ0_DST_VREG` 切片）；
  - pipe7：`reg [149:0] rf_pipe7_data`（`:1190`），`rf_pipe7_clk_en =
    viq1_xx_gateclk_issue_en`（`:4886`），`else if(viq1_xx_issue_en)` 捕获（`:4935-4955`）。
- 更新 strobe：`rf_pipe6_inst_vld <= viq0_xx_issue_en`（flush 清 0：
  `rf_ctrl.v:974-987`），`ctrl_rf_pipe6_inst_vld = rf_pipe6_inst_vld`；pipe7 `:1003-1016`。
  含 launch-fail 尝试：`ctrl_rf_pipe6_lch_fail = dp_ctrl_rf_pipe6_src_no_rdy`
  （`rf_ctrl.v:1295-1297`），`ctrl_viq0_rf_lch_fail_vld = inst_vld && lch_fail`
  （`:1338-1341`）；`ctrl_viq0_rf_pop_vld = ctrl_rf_pipe6_pipedown_vld = inst_vld &&
  !lch_fail`（`:1318-1321,1350-1351`）。detector strobe 应接 `ctrl_rf_pipe6/7_inst_vld`
  （与 2a/2b/2c 先例同）。
- decoder 接线：
  - pipe6 decoder `ct_idu_rf_pipe6_decd x_ct_idu_rf_pipe6_decd`（`rf_dp.v:4749-4759`）；
    输入 `pipe6_decd_opcode[31:0] = rf_pipe6_data[VIQ0_OPCODE:VIQ0_OPCODE-31]`
    （`:4763`），`pipe6_decd_vsew[1:0] = rf_pipe6_data[VIQ0_VSEW-1:VIQ0_VSEW-2]`（`:4764`）。
  - pipe7 decoder `x_ct_idu_rf_pipe7_decd`（`rf_dp.v:5156-5164`），
    输入 `pipe7_decd_opcode = rf_pipe7_data[VIQ1_OPCODE:VIQ1_OPCODE-31]`，
    `pipe7_decd_vsew = rf_pipe7_data[VIQ1_VSEW-1:VIQ1_VSEW-2]`（`rf_dp.v:5169-5170`）。
  - decoder 端口表：`ct_idu_rf_pipe6_decd.v:17-39` / pipe7 `:17-39`：
    输入仅 `opcode[31:0]` + `vsew[1:0]`；输出 `eu_sel[11:0]`、`func[19:0]`、
    `imm0[2:0]`、`inst_type[5:0]`、`oper_size[2:0]`、`ready_stage[2:0]`、`vimm[4:0]`。
  - **没有 exception/valid 输入**；decoder 本身无 valid，valid 由 RF strobe 承载。
- RF→VFPU 输出（`rf_dp.v:4837-4865` pipe6；`:5250-5265` pipe7）：
  - 解码输出：`idu_vfpu_rf_pipe6_eu_sel[11:0] ← pipe6_decd_eu_sel`、`func[19:0] ←
    pipe6_decd_func`、`imm0[2:0] ← pipe6_decd_imm0`、`vimm[4:0] ← pipe6_decd_vimm`、
    `ready_stage[2:0] ← pipe6_decd_ready_stage`、`inst_type[5:0] ← pipe6_decd_inst_type`、
    `oper_size[2:0] ← pipe6_decd_oper_size`（`:4844-4859`）；
  - 非解码侧带（payload 直读）：`iid`、`dst_vld/preg/dstv_vld/dst_vreg/dste_vld/dst_ereg`、
    `mla_srcv2_vreg/vld`（`SRCV2`）、`split_num`、`vmla_type`、`vlmul`、`vsew`、`vl`；
    `vm_bit = opcode[25]`（`rf_dp.v:4857`；pipe7 `:5263`）；
    `vimm_vld = !rf_pipe6_data[SRCV1_VLD]`（`:4848`，pipe7 `:5254`）；
  - 源数据：`rf_pipe6_srcv*_fr/vr0/vr1_data` 先选 `WB ? prf : fwd`（`:4770-4799`），
    再输出给 VFPU（`:4860-4870` 区）；`rf_pipe6_srcv*_no_rdy` 来自 VLD && !WB && !fwd
    （`:4801-4812`），汇总成 `dp_ctrl_rf_pipe6_src_no_rdy` 与 `dp_viq0_rf_rdy_clr[3:0]`
    （`:4820-4831`）。

### C11. 解码输出消费者与残余 opcode 消费者

- **唯一消费者 = VFPU（`ct_vfpu_ctrl`/`ct_vfpu_dp`/`ct_vfpu_top`）**：
  `CT_IDU` 输出 `idu_vfpu_rf_pipe6/7_*`（`ct_vfpu_top.v:33-60,278-286`；`ct_vfpu_ctrl.v:87-92,1043-1071`；
  `ct_vfpu_dp.v:142-160,276-294,920,1396-1420`）；
  VFPU 内部再按 `eu_sel[4]`（`dp_vfmau_pipe6_vfmau_sel = idu_vfpu_rf_pipe6_eu_sel[4]`，
  `ct_vfpu_dp.v:1420`；pipe7 `:1944`）与 `func[19:0]` 分派执行单元；VFPU 端口没有
  `opcode`/`inst_code` 输入（grep 无），即 **VFPU 不做二次 opcode 译码；RF decoder 是
  唯一的 opcode→微功能译码层**。
- **opcode 残余消费者**：
  1. `ct_idu_rf_pipe6_decd` / `pipe7_decd`（`rf_dp.v:4749,5156` 附近）；
  2. `vm_bit = rf_pipeX_data[OPCODE-6]`（即 `opcode[25]`）直接作 VFPU 掩码位旁带
     （`rf_dp.v:4857,5263`）；
  3. VIQ entry `opcode[31:0]` 存储（`viq0_entry.v:674-736`），随 legacy 载荷搬运；
  4. 无 `mtval`/`inst_code` 出口、无 exception 覆盖输入：VIQ 没有类似 LSIQ pipe4 的
     `mtval` 残留；非法/异常在 ID 阶段即归 `SPECIAL`（`semantics §0.2`），不会进 VIQ。
  因此 pipe6/7 的 opcode 穿透面是“decoder 唯一输入 + opcode[25] 掩码位旁带”，
  没有跨模块的其它 opcode 消费者。

### C12. 是否存在 `expt_vld` 等价物？无。

- `ct_idu_rf_pipe6_decd.v:17-39` / pipe7 `:17-39` 端口仅 `opcode` + `vsew`；
  无 expt/valid/非法覆盖输入。VIQ entry 也无 `EXPT`/`EXPT_VLD` 字段。
- 非法指令在 ID 阶段由 `x_illegal` 判为 illegal 并归 `SPECIAL`（`id_decd.v:741-750`；
  `ir_decd.v:185-212` 抑制功能位），不进 VIQ；VIQ 只承接合法路由的 FP/（死）vector。
- 因此 2d mapper 的唯一“非载荷”输入类别 = **`vsew[1:0]`**（当前取自 VIQ 载荷的配置
  快照，非活 CP0 值；仍不是 payload 的 opcode 派生位）。这是 2c pipe4 的 3 路 cp0 输入之外
  的**新输入类别**：mapper 要么接受 `vsew` 输入端口，要么把 vsew 派生结果并入 canonical。
  注意：当前 RTL `vsew` 恒 0（`cp0_regs.v:2590`），但契约仍需写明其冻结语义。

---

## D. Generator 相关事实

### D13. `vendor_surgery.py` 的 QueueSpec 覆盖现状与 VIQ 缺口

- `QueueSpec`/`IssuePortSpec`/`StagingPipeSpec`/`CreatePortSpec`/`DecodedFieldSpec`
  定义在 `core/generator/vendor_surgery.py:79-165`；`QUEUE_SPECS` 仅含
  `biq`（`:176-185`）、`aiq0`（`:187-206`）、`aiq1`（`:207-226`）、`lsiq`（`:230-344`）。
  **VIQ0/VIQ1 完全未建模**（无 `viq0`/`viq1` QueueSpec，无 iq/entry 站点函数，
  `ALL_GENERATED_FILES` `:351-368` 不含 `ct_idu_is_viq0*.v`）。
- **已有锚点**：`is_dp.port_list` 使用
  `["  viq0_viq_create0_entry,", "  viq0_viq_create1_entry,", "  viq1_viq_create0_entry,"]`
  （`vendor_surgery.py:744-752`）与 `rf_dp.*.port_list` 使用
  `["  viq1_xx_gateclk_issue_en,", "  viq1_xx_issue_en", ");"]`（`:1350-1358,2448-2454,3797-3801`）；
  `is_dp`/`rf_dp`/`top` 的 VIQ 端口行已被 2a/2b 生成器当锚点使用。这意味着新增 VIQ sibling
  块必须**避让这些既有锚点**，或在同一锚点后串行追加（要重新做 `--check` 唯一性核验）。
- VIQ 结构需要生成器新增能力（相对 2b/2c）：
  1. **两个 8-entry 队列**（viq0/viq1）而非一个 12/8-entry；
  2. **每队宽度不同 151/150**，且 VIQ0/VIQ1 的 `VMUL/VDIV/VMLA_SHORT` 位段位置不同；
  3. **每队双 create（create0/1）+ 内部优先级 slot 分配 + 极性分段 create_sel**（同 BIQ/LSIQ
     模板，但 8 entry + 两队列跨队优先级 `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1`）；
  4. **每队单 issue 8:1 mux**（无 lsiq 双口需求；写 `_iq_sites` 的 8-entry 版本）；
  5. **双 RF staging（pipe6/pipe7）** 与 `rf_pipeX_clk`/`viqX_xx_issue_en` 一对一，类似
     AIQ 的 `StagingPipeSpec`，但 `rf_pipe6/7` 的 strobe = `ctrl_rf_pipe6/7_inst_vld`；
  6. **跨队 create-entry 信号** `viq0/1_viq_create0/1_entry[7:0]` 在 is_viq、entry 内
     `ct_idu_is_aiq_lch_rdy_1` 与 `LCH_RDY_*` 字段投影中处处出现；
  7. **`lch_rdy` 16-bit 字段的 4→2 投影与 bypass 特化**（是 payload 数据但来源为
     `is_dp` 的 lch_rdy 生成逻辑，不是 decode payload）；
  8. **DLB 重定向**：payload create/type 必须跟随 `ctrl_viq_dlb_en` 改变后的 `viq0/1`
     选择，生成器只能复制 legacy 的 create 使能/选择网，不得自行推导；
  9. **Q9 dual-create counter 边角**（A2 + E16）在生成 pairing 断言时要覆盖/记录。
- 生成器可复用项：`ct_idu_is_pipe_entry.v` 已有 p2b 84-bit sibling（`vendor_surgery.py:2109`
  等），VIQ 无独立 pipe_entry，若 2d 视图复用 84-bit 或其扩展 P2DX，则无需新增第三份
  pipe_entry sibling（同 LSIQ 结论），只需在 is_dp 新增 viq0/1 的 4→2 p2d 投影；若 P2DX
  是新宽度，则要新增 `x_create_p2d/x_read_p2d` sibling（同时影响 4 个 is_inst read bus）。
- `vendor_surgery.py` `--check --queue all` 的既有缺态（P2C-B1-REPORT §1.2）：默认入口
  不识别 LSIQ 站点，VIQ 加入后必须一并规划 `--queue viq0/viq1` 或 `all` 组合入口。

### D14. 组合消费 / sibling payload 需复制/对齐的点（B1 类比清单）

1. `ct_idu_top.v` `uisa_shadow_luopN` → 2d 载荷视图投影（若 ext_func 16→32 改 LUOP，
   投影宏和 LUOP 总线宽度会变；见 §F）；当前 p2x/p2b 投影位置 `top.v:6873-6932`；
2. `ct_idu_is_pipe_entry.v`：复用 p2b sibling 或新增 p2d sibling（is_dp 4 槽 read bus）；
3. `is_dp.v`：4 个 IR→IS shift mux（复用）、4 个 pipe_entry 实例端口、viq0/viq1 两对
   4→2 create mux（`is_dp.v:6424-6545,6699-6841` 等）、`{W{gateclk_en}}` 门控输出、
   `dp_viq*_bypass_p2d`（ungated create0 派生 + 特化字段）、`lch_rdy` 16-bit 切片；
4. `is_viq0/1.v`：8 entry 的 create payload 选择（复用 `viq*_entry_create_sel[i]` 同一
   条件，注意**极性分段** `:764-766`）、entry `x_create_p2d/x_read_p2d`、8:1 issue read
   mux + bypass mux、`lch_rdy` 保持路径（非 payload 或按原样复制）；
5. `is_viq0/1_entry.v`：payload sibling 寄存器跟随 `create_clk`/`x_create_dp_en`（与
   `opcode/...` 同拍；`entry.v:674-742`），`x_read_p2d = p2d`；
6. `rf_dp.v`：`rf_pipe6_p2d`/`rf_pipe7_p2d`（各自用 `rf_pipe6_clk/rf_pipe7_clk` 与
   `viq0/1_xx_issue_en`/gateclk）→ p6map/p7map → switch mux → detector → VFPU 输入；
7. **bypass 源规则**：`dp_viq0/1_bypass_p2d` 必须等于 ungated create0 sibling 投影
   （`is_dp.v:6535` gate vs `:6635` bypass）；
8. **VFPU 输入包边界**：switch mux 必须在 decoder 输出→`assign idu_vfpu_rf_pipe6/7_*`
   之前（`rf_dp.v:4837-4865,5250-5265`），并在 `assign pipe6/7_decd_opcode`（`rf_dp.v:4763,
   5169`）处取得 mapper 输入；与 2a/2b 一致。

---

## E. Entry 生命周期与向量/FP 特殊不安全角落

### E15. 生命周期与 BIQ/LSIQ/AIQ 对照

| 项目 | VIQ0/VIQ1（本队列） | BIQ（2a） | LSIQ（2c） | AIQ（2b） |
|---|---|---|---|---|
| entry 数 | 8 × 2 队 | 12 | 12 | 8 |
| create 口 | 每队双 create0/1，内部 0→7 / 7→0 | 双 create0/1，内部 | 双 create0/1，内部 | 双 create0/1（外部 sel 4→2） |
| slot 分配 | 内部优先级（`viq0.v:629-691`） | 内部 | 内部 | 外部 sel |
| issue 口 | **每队单口**（VIQ0→pipe6，VIQ1→pipe7，`viq0.v:1068-1114`） | 单口 pipe2 | 双口 pipe3/4 | 单口 pipe0/1 |
| 仲裁 | 队内全局 agevec 最老（`viq0.v:1030-1055`） | 全局 agevec | 类型内 agevec | 队列内 agevec |
| pop | RF 单弹 `ctrl_viq0_rf_pop_vld`（`rf_ctrl.v:1350-1351`），`dp_viq0_rf_lch_entry` 选 entry（`rf_dp.v:4731`） | RF 单弹 | LSU 可双弹 | RF 单弹 |
| frz_clr | 仅 launch-fail `ctrl_viq0_rf_lch_fail_vld && lch_entry`（`viq0.v:1146-1160`），无 LSU 子状态 | 仅 launch-fail | lch_fail + LSU wakeup/子状态 | lch_fail |
| bypass | create0-only，空队+源 ready，`vdiv&&vdiv_busy` 禁止；bypass 建 entry frz=1（`viq0.v:584-607,778-779`） | create0-only | create0-only 分 load/store | create0-only |
| flush | vld 清 `rtu_idu_flush_fe/is`；计数器另清 `rtu_yy_xx_flush`（`viq0.v:514-520`）；data 不清 | 同左 | 同左 | 同左 |
| RF staging | `rf_pipe6_data` 151 / `rf_pipe7_data` 150（各自 clk/en） | 1 × 82 | 2 × 163 | 1 × 227/214 |
| 跨队依赖 | 双队互相 `lch_rdy_viq0/1` + VMLA/VFPU 转发 + `ctrl_viq*_stall`（`rf_ctrl.v:1173-1176`） | 有 | 有 | 有 DLB |
| DLB | **有**（VIQ01→VIQ1 动态均衡，`ir_ctrl.v:1377-1408,1329-1337`） | 无 | 无 | 有 |

### E16. 关键特有不变量与风险（2d 必须处置）

1. **Q9 双 create 边角（同源，需明确裁决）**：VIQ 与 BIQ 共享“双 create 口 + 内部优先级
   分配 + `create_sel` 极性分段 + `full` 仅按 cnt==8 判定”的结构，因此 **BIQ recon Q9
   的 count==满-1 双创建边角在 VIQ 上同样存在，且因为每队只有 8 entry，触发态是
   cnt==7（而非 11）**：
   - `viq0_entry_cnt_create_2 = ctrl_viq0_create1_en`（`viq0.v:538`）；
   - `viq0_ctrl_full_updt` 只有 `cnt==6&&create_2&&!pop`、`cnt==7&&create_1&&!pop`、
     `cnt==8&&create_0&&!pop`（`viq0.v:545-553`）；`viq0_ctrl_1_left_updt` 的项
     `cnt==7&&create_?` 只覆盖 create_0/create_1，**缺少 `cnt==7 && create_2`**
     （`:555-573`）；viq1 同（`viq1.v:539-570`）；
   - `create0_in` 与 `create1_in` 各自独立从 `entry_vld` 找空位，create1 **不排除
     create0_in**（`viq0.v:629-691`）；`entry_create_en = create0_en&in0 |
     create1_en&in1`（`:702-704`）在只剩 1 空位且同拍双 create 时把两位 OR 到同一 entry；
     该 entry 只创建一次（数据按 `create_sel` 按高/低半选一队），但计数器
     `entry_cnt_updt_val += create0 + create1` 加 2（`:502-508,542-544`）→ cnt 从 7 变 **9**
     而 `ctrl_full=(cnt==8)` 仍为 0（`:525`），队列 full 信号丢失、IS 继续 dispatch；
   - 上游 `ir_ctrl` 允许同队 2 创建（`ctrl_ir_pre_dis_viq0_create1_en` 的 al_2_viq0 项，
     `ir_ctrl.v:2163-2169`；viq1 `:2177-2186`），IS 仅按 `!ctrl_viqX_full` 门控 create0/1
     dp_en（`is_ctrl.v:1488,1493,1498,1506,1511,1516` 区），**没有 1_left 门控**。
   - 结论：**VIQ 确实继承 Q9 边角，且比 BIQ 更易因 8-entry 浅深度而触发满-1 同拍双创建**；
     需 oracle 决定（文档化上游不变式 / B1 断言 / 是否修 RTL bid分值）。2d 不能默默忽略。
2. **`lch_rdy_viq0/1` 跨队旁路**：每 entry 用 `ct_idu_is_aiq_lch_rdy_1` 维护 lch_rdy
   （`viq0_entry.v:1077-1113`；`is_dp.v:4020-4105` 输入）；payload 在 issue 后
   `rf_dp.v:4524` 输出给 `dp_ctrl_is_viq*_issue_lch_rdy[15:0]`。它是 dispatch 同拍
   vreg 依赖预测（`is_inst01/02/03_src_match[3]` 比较），**不属于 decode payload**；
   canonical 化不得替换/丢掉，2d sibling 必须和 legacy 字段同拍复制且保持
   `is_dp` 的 lch_rdy 生成逻辑不动。
3. **VMLA / FMA 链与源交换**：`VMLA` 标志 = `IR_FMLA || IR_VMLA`（`ir_dp.v:1705-1709`），
   标量 FMA（`x_fmla`, `id_decd.v:437`）与向量 vmla 都置位；`IS_VIQ_SRCV12_SWITCH`
   决定 `SRCV1/SRCV2` 的 vld/vreg/wb/lsu_match 互换（`is_dp.v:6553-6608`）。
   `x_entry_vmla` 驱动 `dep_vreg_srcv2_entry` 的 `vfpu0/1_vmla_data_ready` 及
   `vfpu0/1_vdsp_fwd_data_ready`（`dep_vreg_srcv2_entry.v:367-388`）；
   `rf_dp.v:4737/5144` `dp_fwd_rf_pipeX_vmla` 传回 VFPU。若 2d 改动 vmla 位/源交换切片，
   会直接改变 FMA 链的数据 ready 与功能结果。
4. **VDIV busy**：VIQ0 的 `x_rdy`（`viq0_entry.v:1483`）与 bypass（`viq0.v:587-589`）
   都看 `!(VDIV && vfpu_idu_vdiv_busy)`；`VDIV` 是标量 fdiv/fsqrt 与向量 div/sqrt 共用
   （`ir_decd.v:528-537`）。VIQ1 无 VDIV 位（`viq1_entry.v` 表），VDIV 只在 pipe6/VFPU0；
   这是两个队列的非对称点之一。
5. **`ctrl_viq*_stall`**：`ctrl_viq0_stall = ctrl_rf_pipe0_mtvr_vld`（`rf_ctrl.v:1173`），
   `ctrl_viq1_stall = ctrl_rf_pipe1_mtvr_vld`（`:1176`）——由 pipe0/1 的 MTVR（move-to-vector）
   路径产生，VIQ entry `x_rdy` 与 bypass 均受其门控（`viq0_entry.v:1482`；`viq0.v:585,596`）。
   因此 **FP/vector 与 pipe0/1 的 `fmv.*.x` MTVR 路径存在跨队列 stall**；这不是 VIQ 内
   独立状态机，而是 RF/全局 stall 线。2d 若只切 VIQ decoder 面，必须保留该 stall 输入。
6. **config 快照与 vsetvli 串行化**：
   - 结构上 vsetvli/vsetvl 在 ID vector 表归 `SPECIAL`（`id_decd.v:3169-3178`），
     理论上走 pipe0 SPECIAL；vtype/vl 由 `rtu_cp0_vsetvl_*` 写入 CP0
     （`cp0_regs.v:2571-2581,2607-2621`），每个指令 packet 由 IFU 携带 `ID_VL/ID_VSEW/
     ID_VLMUL`（`id_dp.v:736-744`）进入 ID/IR/IS/VIQ。VIQ entry 自身不做 vset 比较/阻塞；
     顺序性依赖上游 IFU/ID/ROB 机制（本树无额外“等待 vset”在 VIQ 内的逻辑）。
   - 本 RTL 实际把上述 CP0 输出硬连为 `vill=1,vsew=0,vlmul=0,vl=0`（`cp0_regs.v:2589-2591,
     2614`），所以 **vset 串行化在 openC910 配置中不可达**；2d 契约应明确“不改变
     vl/vsew/vlmul 侧带字段与快照链路”，并把它列为将来开 RVV 时的独立任务。

---

## F. 宽度、canonical 编码与 ext_func 分析（2d 核心裁决输入）

### F1. 当前 canonical 布局事实（字段事实源）

| 视图 | 宽度 | 位图（LSB-first） | 事实源 |
|---|---:|---|---|
| `logical_uop_t` | **162** | `op_class[4:0] \| function_id[7:0] \| ext_func[15:0] \| src0..2/dst/pred refs(6×11) \| operand_size[3:0] \| result_mode[3:0] \| imm[31:0] \| imm_kind[1:0] \| pc_src[1] \| macro_ref[3:0] \| group_seq[5:0] \| first[1] \| last[1] \| attributes[11:0]` | `uisa_spec.py:247-263`；`uisa_defs.v:219,228-231`；`uop-spec.md:54-74` |
| P2BX | **84** | `op_class[4:0] \| function_id[12:5] \| ext_func[28:13] \| operand_size[32:29] \| result_mode[36:33] \| imm[68:37] \| imm_kind[70:69] \| pc_src[71] \| attributes[83:72]` | `uisa_spec.py:309-319`；`INTEGRATION3-CONTRACT.md:36-49`；`uisa_defs.v:365-408` |
| P2X（BIQ，2a） | 57 | `op_class[4:0] \| function_id[12:5] \| attributes[24:13] \| imm[56:25]` | `uisa_spec.py:291-296` |
| P2CX（2c） | 84（复用 P2BX 布局） | 同 P2BX；`ext_func` 低 11 bit 被 LOAD/STORE shift、SFENCE inst_mode、cache raw 复用 | `INTEGRATION4-CONTRACT.md:108-158`；`uisa_spec.py:24-46`；`P2CX-ENCODING.md:53-150` |

**重要事实：P2BX/P2CX 的 84-bit 位图在 `INTEGRATION3-CONTRACT.md` 已冻结，且
`INTEGRATION4-CONTRACT.md:110` 明言 P2CX“不新开宽度/不新增独立视图”。因此若把
`ext_func` 16→32 直接写进 `PIPE2B_EXEC_FIELDS`，会移动后续所有字段位段、令 P2BX 84
变成 100，破坏 2b/2c 已冻结布局与所有 mapper/golden/coverage 切片——**必须是显式重开冻结
的 oracle 级变更，不能由 2d 草案默认进行**。相对安全的路径是：
- 仅扩 `logical_uop_t.ext_func` 16→32，并**新建 VIQ 专属 per-consumer 视图**（如 P2DX /
  VIQ_EXEC，`ext_func[31:0]`，宽度 100 bit 若其余字段同 P2BX：5+8+32+4+4+32+2+1+12=100）；
- 冻结的 P2BX/P2CX 84-bit 保持不变（AIQ/LSIQ 不受影响）。

### F2. ext_func 今天是什么、谁消费、位宽限制

- 定义：`uisa_spec.py:250` `"ext_func", 16`；P2BX `uisa_spec.py:312` `("ext_func",16)`。
  头注释 `:6-8` 明言 Pass 1 “FP/vector execution functions are UNSUPPORTED，ext_func reserved,
  must carry zero”。
- 现有消费者（均为低 16 bit 的不同域解释，非全宽通用）：
  1. T-Head mul-acc：`golden_rv64.py:79,611-624` `ext_func[3:0]=1..6`（B7）；
  2. P2CX LOAD/STORE_ADDR：`ext_func[1:0]` = shift 指数（`uisa_spec.py:39-42`；
     `golden_rv64.py:434,679,701,1223,1247`；`P2CX-ENCODING.md:57`）；
  3. P2CX BARRIER/SFENCE：`ext_func[1:0]` = inst_mode（`uisa_spec.py:43-44`；
     `golden_rv64.py:1175-1187`）；
  4. BARRIER/CACHEOP/DRAIN：`ext_func[10:0]` = raw `opcode[25:15]`（`uisa_spec.py:44-46`；
     `golden_rv64.py:502-503,1536`；`P2CX-ENCODING.md:131,139-142`）。
- 当前 FP/VECTOR：适配器 `ct_idu_uop_rv64.v` 对 OP-FP/vector 产出
  `op_class=FP/VECTOR, function_id=0, ext_func=0, attributes[7]=UNSUPPORTED`
  （`ct_idu_uop_rv64.v:745-747,1629,1657,1770`；`GOLDEN.md:136-138`；
  `golden_rv64.py:380-387,2245-2253`）；
  VECTOR 仅 vsetvli/vsetivli/vsetvl/vmv.v.x/vmv.s.x 有 function_id 0xE0-0xE4
  （`uisa_spec.py:153-159`；`golden_rv64.py:2185-2255`），其余向量 op `function_id=0`。
- **注意**：`uop-spec.md:57-58` 已明确写 “function_id[8] canonical 标量命名空间，FP/向量/
  自定义走 ext_func”；同一行又写 `ext_func[16]` “执行单元微功能旁带（VFPU 现状需
  func[19:0]+eu_sel[11:0]，cold/exec payload 承载）”。这是 ext_func 16→32 的直接文本依据，
  也是与“T-Head pipe-local func/eu_sel 值不得进入 canonical function_id 命名空间”
  （`uisa_spec.py:96-97`；`uop-spec.md:111-112`）之间的张力点：16→32 实为把 T-Head
  pipe6/7 decoder 的 20+12-bit 微功能整体塞进 ext_func 旁带，而不是 ISA-neutral 编码。

### F3. 为什么是 32（substantiate or correct）

实测 pipe6/7 decoder 输出与宽度（`pipe6_decd.v:32-39`；`semantics §6`）：
`eu_sel[11:0]`（执行引擎选择：高 7 bit register/vector 子单元变体；FP 活路径只用 [4:0]）、
`func[19:0]`（20-bit 子功能，含格式/类别/SIMD/SCALAR 位，见 `pipe6_decd.v:180-450`）、
`imm0[2:0]`（=`opcode[14:12]`）、`vimm[4:0]`（=`opcode[19:15]`）、
`inst_type[5:0]`（=`{3'b0, scalar_size[2:0]}` 由 `opcode[26:25]` 派生，`:107-108`）、
`oper_size[2:0]`（同 scalar_size）、`ready_stage[2:0]`（由 opcode 类别 + `pipeX_decd_vsew`
  决定，`:1889-1898,1938-1960`）。

- `func[19:0] + eu_sel[11:0] = 32 bit` **精确吻合** `uop-spec.md:58`；16-bit ext_func
  不可能无损承载完整 VFPU 微功能（差 12 bit），这 substantiate “16→32” 作为**原生微功能
  旁带**方案。
- 但需 **correct** 一点：若采用 ISA-neutral canonical（推荐方向，符合 uisa_spec 原则），
  canonical 不必等于 T-Head 的 20+12 位；scalar 活路径的 FP 操作集合（OP-FP+FMA 的 H/S/D
  形式）用 8-bit function_id（FP op_class 独立 256 值域）+ 4-bit operand_size + rm/属性
  **可能**可在 84-bit 内表达；vector 全量（RVV 基础 + T-Head 扩展）操作与格式组合更多，
  但也未必需要完整 32-bit 原样漏斗，因为 `eu_sel` 高 7 位与 `func` 内部分格式位可由
  function_id+operand_size 推导。**因此“ext_func 16→32”是“把原生 decoder 微功能原样
  作为 canonical 旁带”的一种选择，不是唯一可能的编码方案；oracle 必须在两种方向间裁决。**
- 活路径（标量 FP）：仅需 `decd_fpu_eu_sel[4:0]`（一 hot 5 bit）+ `decd_fpu_func[19:0]`
  = 25 bit；`pipeX_decd_eu_sel[11:0]` 高 7 bit 恒 0（`pipe6_decd.v:481-482`）。
  但 8+16=24 bit（fn+ext_func）仍差 1 bit，且 canonical FP function 目前全 0；
  仅按 `uop-spec` 原样搬运仍不够，除非扩 ext_func 或把 FP 编码进 attributes/function_id。

### F4. VIQ 载荷的 canonical 归家评估（No-Canonical-Home 清单）

按 A4 的 151/150 bit 分类：

**可进 canonical（语义译码面，canonical 视图可承载/派生）**
- `op_class` / `function_id`：FP/vector 操作身份（目前适配器 stub `fn=0`；2d-A 必须先建立
  FP（若含 vector，则 VPU）function_id/ext_func 编码）。
- `operand_size[3:0]`：可承载 FP/vector 宽度（B16/B32/B64、SEW 类）；`result_mode`/`imm`
  可承载转换模式/舍入/立即数等（如 `.vi` 的 5-bit 立即可放 imm；rm 可由 attributes 新位或
  ext_func 编码）。
- `attributes[11:0]`：可承载 `vm_bit`(mask)、交换/form 类标记等（但 84-bit P2BX 当前
  attributes 已用 `[3:0] cond/[4] AQ/[5] RL/[6] OFF_ZEXT/[7] UNSUPPORTED/[8] CACHE_MMU/
  [9] CSR_IMM/[10] INDEXED/[11] COMP_SP`；仅 `[7]` UNSUPPORTED 对 GP/vector 可重定义，位余量
  紧张，需 2d-A 明确）。
- 解码器 sideband `imm0/vimm/inst_type/oper_size` 可由 canonical `imm`/`operand_size` 或
  `ext_func` 经 mapper 派生；`ready_stage` 由 function+宽度+vsew 派生。

**无 canonical 家（No-Canonical-Home edge list，oracle 裁决输入）**
1. `VL[7:0]`(8) + `VSEW[2:0]`(3) + `VLMUL[1:0]`(2) = **13 bit 向量运行配置快照**:
   P2BX 无对应字段；来自 IFU/CP0 上下文，不是指令译码产物。当前 RTL 父环境恒 0/硬连
   （`cp0_regs.v:2589-2591,2614`），但结构上必须保留 legacy sideband，不能从 opcode 重建。
2. `VDIV`(1, VIQ0 only) / `VMUL`(1, VIQ0) / `VMUL_UNSPLIT`(1, VIQ1) / `VMLA_SHORT`(1) /
   `VMLA_TYPE[2:0]`(3) / `MFVR`(1) / `SPLIT_NUM[6:0]`(7) / `SPLIT_LAST`(1) / `VMLA`(1)
   = **16 bit 微调度/split/流水控制标记**（VIQ1 16 bit 对应项）：它们是 C910 VFPU 内部
   调度（VMLA 链、VMLA forward、VDIV stall、split 片属于同一 macro 的续片、FMV/Fclass
   路由），其中部分可由 opcode/canonical 操作身份重建（mfvr/vdiv/fmla），但 `SPLIT_NUM/
   SPLIT_LAST` 是 ID splitter 运行时元数据，P2BX 84-bit 没有 group_seq/first/last 槽；
   不能假设全部进 canonical。可选：保留 legacy sideband，或 2d-A 为 VIQ 视图新增字段。
3. `LCH_RDY_VIQ0[7:0]` + `LCH_RDY_VIQ1[7:0]` = **16 bit 跨队 launch-ready 位图**：
   由 `is_dp` 比较同拍 srcv2_vreg 与 create entry one-hot 生成（`is_dp.v:3995-4105`;
   `is_inst3_lch_rdy` 恒 0，`:4930-4931`），是 dispatch 时序预测，完全不属于 decode
   payload，无 canonical 槽；必须保留 legacy / 由 IS 重新计算。
4. `SRCV0/1/2/SRCVM` 四个依赖包（4×vld + 10+10+11+10 = **45 bit**）：
   vreg 物理 tag、vld/wb/rdy/lsu_match/mla_rdy；rename/依赖/前递元数据，P2BX 是裁剪
   payload，不包含寄存器操作数（与 BIQ F2 清单第 5 条、LSIQ/AIQ 先例相同）。
5. `DST_PREG[6:0] + DST_VREG[6:0] + DST_EREG[4:0] + DST_VLD/DSTV_VLD/DSTE_VLD`
   (= **22 bit**）：rename 目的 tag 与三 reg_class 有效位；不含于 canonical。
6. `IID[6:0]` = **7 bit**：ROB/年龄元数据，IS 分配，不是 decode payload。
7. `OPCODE[31:0]`：legacy decoder 输入；2d 后作为 detector 参照与 `opcode[25]` `vm_bit`
   旁带；指挥终止态退役（不在本 pass）。
8. `vm_bit`（`opcode[25]` 直取）与 `vimm`/`imm0` 若不由 canonical 编码：属于
   “原始 opcode 位旁带”类别，2d-A 必须定义是否并入 attributes/ext_func 或保留 legacy
   opcode 直喂（当前 `rf_dp.v:4857,5263` 直接读 opcode[25] → VFPU）。

**小结**：151/150 bit 中，真正可能被 canonical 执行载荷替代的只有 opcode 派生译码面
（约 32+16 ≈ 48 bit，含 16 bit 微调度）；其余 ~103 bit（配置 13 + lch_rdy 16 + 依赖/dst 67 + IID 7 等）本来就是非译码侧带，必须留在 legacy entry / 新视图侧带。**84-bit P2BX
若只看现有字段，能承载“安全零/UNSUPPORTED”FP/vector stub，但不能承载完整 VFPU
decoder 原生 32-bit 微功能（eu_sel12+func20）；且 84-bit 没有 vl/vsew/vlmul/lch_rdy/
split 槽。因此 2d 必须裁决新视图宽度与 No-Canonical-Home 保留清单，不能仅靠扩 ext_func
字段就声称全部 VIQ 载荷 canonical 化。**

---

## G. 特殊向量/FP 危险与跨域路由（回答 Q6/Q8）

1. **FP/vector 管线归属**：
   - pipe6/pipe7 = VFPU0/VFPU1 执行管线，**同时承接标量 FP 与 vector（本树 vector 硬关断）**；
     标量 FP 算术（OP-FP `0x53` 与 FMA `0x43/47/4B/4F`）按 `PIPE67/PIPE6/PIPE7`
     路由到 VIQ0/VIQ1（`id_decd.v:403-404,1700-2240`；`ir_dp.v:1418-1431`）。
   - FP load/store（`0x07/0x27` funct3=1..3）归 LSIQ pipe3/pipe4（2c 已覆盖为
     `LD_FP`/`ST_FP`，`INTEGRATION4-CONTRACT.md:125-135`），不进 VIQ。
   - `fmv.*.x`/`fmv.x.*`/`fclass`：部分走 pipe0/1 ALU + MTVR 路由到 VFPU
     （`id_decd.v:2117` `fmv.d.x` type=ALU；`semantics §1.2` `ALU_MISC_FMV`）；
     `fmv.x.w/fmv.x.h/fmv.x.d/fclass` 产生 `mfvr` 标志进 VIQ（`ir_decd.v:539-545`）。
   - VFPU 只消费已译码字段，自身无 opcode 端口；没有独立 FP 队列，**FP 与（死）vector
     共用 VIQ**。因此若 2d 只切 FP，仍会触碰与 vector 共用的 payload 字段
     （srcv/vmla/配置/跨队 lch_rdy），不存在“只切 FP 子集而完全不动 vector 结构”的
     隔离墙——必须在契约中明确“vector 字段原样保留、不纳入比对域”。
2. **向量内存 vs 向量算术路由**：完整 RVV 设计里，向量 load/store 经 ID splitter 产生
   `IR_INST_TYPE=LSU/LSU_P5` + `IR_VMB`（`split_long.v:3228,5745,6113` 等；
   `id_decd.v:460-465` `x_vmb` + `vlsu_ld_srcv2_vld`），走 LSIQ pipe3/4 + LSU VMB
   （`is_dp.v:3389-3537`）；向量算术走 `PIPE6/PIPE7/PIPE67` → VIQ。本树
   `vlsu_ld_srcv2_vld=0`（`id_decd.v:715`）使 `x_vmb=0`，VLSU 路径亦整体死；
   `vec_ld/vec_st` split 逻辑（`split_long.v:2853-2855,3018-3025`）永不激活。
3. **向量 mask / v0**：VIQ 的 `SRCVM_VLD/VREG/LSU_MATCH/WB/RDY` 字段是 vector mask 源
   （`srcvm_rdy_for_issue` → `x_rdy`）；`id_decd.v:451-453` `x_srcvm_vld` 由
   `x_vec_inst && ...` 门控，本树为 0；`vm_bit = opcode[25]` 直喂
   `idu_vfpu_rf_pipe6_vm_bit`（`rf_dp.v:4857`），不由 canonical 字段产生。
   `pred_src/pred_dst` 统一谓词/掩码操作数在 `logical_uop` 有（`uisa_spec.py:252`），
   但 P2BX 裁剪视图没有；2d 新视图需决定是否携带。
4. **whole-register/mask 与 split-uop**：ID `ct_idu_id_split_long.v` 对向量规约/宽窄/
   permute/vslide/vrgather/fcvt 等产生多片（`IR_INST_TYPE=PIPE67/PIPE6/PIPE7`，设置
   `IR_VMLA`/`IR_VMB`/`IR_SPLIT_NUM`；`split_long.v:3018-3030,3144-3228,3555-3601,3806-3850`）；
   每片独立成为 VIQ entry（共享 IID 关系由 `IR_IID_PLUS`/`split_num` 维护）。VIQ entry 的
   `split_num/split_last/vmla/vmla_type/vmla_short` 用于 VFPU 识别续片/链。
   `vl==0` 时 ID 将 vector 掩蔽成 NOP（`id_decd.v:4436-4474`）；`decd_vec_nop` 逻辑在
   本树因 `x_vec_inst=0` 也死。
5. **FP 特殊**：pipe6/7 decoder 的 `decd_fpu_*` 路径是活路径，`decd_fp_sel` 不包含
   压缩 FP（c.fld/c.fsd 在 ID 走 load/store→LSIQ；2c 覆盖）。FMA opcodes 走 `decd_fp1`
   （`id_decd.v:2240-2300`）→ PIPE67 → VIQ；`x_fmla` 置 `IR_FMLA` → `IS_VMLA`。
   pipe7 独有 `VMUL_UNSPLIT` 与 pipe6 独有 `VDIV` 是管线非对称性（`viq0/1` payload 位图差
   的根源）。
6. **vdiv busy / vmla forward / MTVR stall** 见 E16-3..5，均跨 VIQ0/1 与 VFPU/pipe0/1；
   任何 load-bearing 的 2d mux 改动必须保持这些路径的拍级对齐。

---

## H. 生成器/实现可落地性与测试覆盖评估（含验证风险）

### H1. 现有测试/设施覆盖（证据规划）

- Floor 7：`csr, MMU, ISA_FP, ISA_AMO, ISA_BARRIER, ISA_THEAD, cache_op`（`ci/floor/FLOOR.md`）；
  **只有 `ISA_FP` 触及 VIQ 活路径**（`ct_fpu_smoke.s`，180 条 half/full FP 指令，含
  zfh/fxcr/CVT，`ci/floor/FLOOR.md:159-161`）；无 vector 测试。
- Baseline 2：`hello_world, ISA_IMAC`（`ci/baseline/BASELINE.md`）——无 FP/vector。
- Pass2 矩阵：`ci/p2a/run_p2a.sh` 默认 builds 含 `default p2parallel p2switch
  p2bparallel p2bswitch p2cparallel p2cswitch`，用例表含 `ISA_FP`（`:226`）；
  `P2C-B3-REPORT.md:157,229` 表明 `ISA_FP` 已作为 floor 用例跑过 p2c 矩阵（通过，
  trace 未覆盖该大用例）。**但这些矩阵未切 pipe6/7，未产生 VIQ pairing/detector 证据。**
- 专用 VIQ 压力用例：**无**（`smart_run/tests/cases` 现有 p2a/p2b/p2c 用例均为整数/
  AMO/fence，无 FP 风暴、无 VIQ 填充/双 create/双 issue/DLB/VMLA 链/`vdiv_busy` 定向）。
- Lane A 差分：`core/tb/run_lanea.sh` 只编译 `ct_idu_rf_pipe0..4_decd.v`（`run_lanea.sh:28-35`）；
  `LANEA-REPORT.md:50-54` 覆盖 pipe0..4，**不含 pipe6/7**。
  `uop-spec.md:188-190` 明说 “pipe6/7 FP/向量 Pass 1 标记 UNSUPPORTED 并断言约定，
  不留未验证暗区”；`golden_rv64.py` 对 vector 的合法输出是 `op_class=VECTOR, function_id=0,
  ext_func=0, attrs[7]=1`（`golden_rv64.py:2179-2195,2237-2253`），而 RTL 侧 vector 因
  `decd_sel[5]=0`/`x_vec_inst=0` 被归 illegal，两者已存在**已登记的分歧类**
  （monitor `div_vill`/`exc_class_vector`，`ct_idu_uop_mon.v:28-60`；P2C 契约 §4-5
  `INTEGRATION4-CONTRACT.md:251-258` 已把 `VECTOR/UNSUPPORTED` 行进“接受分歧表”）。
- p2c 契约 §4-5 的记录说明：**ID 禁用 vector decode（`:794`）而 adapter 在 vill=0 时仍
  分类 legal `VECTOR`**；这条分歧在 2d 将扩大为 pipe6/7 decoder 的整张 vector 表死
  代码/永不比对。

### H2. 2d 验证的诚实边界（vector 语义面）

- 标量 FP 定向可覆盖：OP-FP 的 H/S/D 形式（fadd/fsub/fmul/fdiv/fsqrt/fsgnj/jn/jx/
  fmin/fmax/fcvt 各方向/fmv/fclass/fle/flt/feq），FMA 4 个 opcode × 3 格式，舍入模式
  `rm`/动态 `frm`，`fs=0/1`（非法/合法边界），`decd_fp_sel` 的非法 funct3/保留位，
  `vdiv` busy、`vmla` FMA 链、FMV/MTVR 路径。这部分是**有限且可穷举**的（decoder 15-bit
  视图 V={op[31:25],op[14:12],op[6:2]} × op[1:0] × rm/fmt/fs/frm 语境，规模与 2b/2c
  相当）。
- **但完整 RVV 语义面不可在 2d 由 directed 覆盖诚实证明**：真实 RVV 有数百操作 ×
  SEW/LMUL/掩码/宽窄化/规约/置换/聚集/slide/vamo/segment/紧缩等组合，且本树 **vector
  decode 被硬连为 0、CP0 vtype/vl 硬连常量** —— RTL 根本不会执行任何 vector 指令，
  既无法用端到端测试触发，也无法在仿真中验证 vector mux/detector 的活语义。若只做
  “单元级把 dead vector 表硬塞进 canonical mapper 的等价证明”，那验证的是**永不激活
  的逻辑**，不能声称 Pass 2 exit 的“RF decoder 不再依赖 OPCODE / 行为对所有程序等价”。
- 因此 2d 的 B3 证据必须写成：
  1. scalar FP 全 opcode/fmt/rm 穷举 + VIQ 结构压力 + trace 对比（legacy vs switch
     在 `ISA_FP` 及新增 FP 压力用例上逐条一致）；
  2. 对于 vector：**仅登记为“当前 RTL 不可达/未覆盖”的覆盖缺口**，并引用
     `id_decd.v:2839`/`pipe6_decd.v:478`/`cp0_regs.v:2589-2614` 的 tie-off 证明，
     或用 `ifdef UISA_P2D` 强迫 cadence 的单元测试（明确不是端到端语义证明）；
  3. 若未来开 RVV 才重启 vector 2d 子 pass（需解锁 decoder/CP0、建 vector floor
     用例与 golden 等价桥）。

---

## I. 2d 可行性评估与建议 lane 划分

### I1. 可行性结论（条件 GO / 先 2d-A 与 oracle 裁决）

- **结构传输可行**：VIQ 双队列的 create/entry/bypass/issue/RF staging 骨架与 2b AIQ
  高度同构（单 issue/队、双 create/队、内部优先级分配、单 pop、RF 单弹、flush 双域），
  但增加 DLB、跨队 `lch_rdy` 16-bit、VMLA/VDIV/MTVR 跨管线旁带以及 151/150 宽度差异。
  生成器需新增 viq0/viq1 两个 QueueSpec 与新站点（无现成模板，但有 AIQ/BIQ/LSIQ 参照）；
  工作量中等偏大（两个队列、混合宽度、跨队 create 选择）。**无结构性 blocker**。
- **语义/编码不可直接 GO**：当前实现两件事必须先由 oracle 裁决：
  (a) 2d 是否只切标量 FP（活）并把 vector 列为 tie-off 不可达缺口，还是要一并处理
      死 vector 表（后者无可验证端到端语义）；
  (b) `ext_func` 16→32 是扩 `logical_uop` + 新 VIQ 专属视图（保 P2BX/P2CX 84-bit 冻结），
      还是重开 P2BX 84-bit 冻结；以及 canonical 是“原生 VFPU func+eu_sel”还是
      “ISA-neutral FP/vector function_id”。
  在上述裁决前不能冻结 VIQ 25/32-bit decoder 负载接口；否则会重演 BIQ recon 的前提错位。
- **Q9 边角**：必须在契约中显式处置（见 §I3 风险 R1），不能默认沿用 BIQ 的“结构边角”
  记录而不做断言/上游不变式证据。

### I2. 建议 lane 结构（2d-A / 2d-G / B1 / B2 / B3，类 2c）

- **2d-R（本 recon，已完成）**：VIQ 传输事实、Q9、ext_func/canonical 归家清单。
- **2d-A canonical 扩展 lane（前置）**：
  - 定义 FP canonical 编码（至少覆盖 label FP opcodes/FMA/rm/fmt/fs 语境）并（若纳入）
    vector 编码策略；
  - 裁决并落文 ext_func 16→32 的**作用域**：`logical_uop` 字段扩宽（162→178？影响
    `uisa_shadow_luop`/`ct_idu_uop_pack`/`ct_idu_uop_mon`/`tb_lanea` 等宽度宏，需列清单）
    + 新建 VIQ 视图（建议名 `P2DX`/`VIQX`，字段建议见 §I3 Q2）；**不触碰冻结的
    P2BX/P2CX 84-bit**（或者若 oracle 选择重开 P2BX，则须同步升版 INTEGRATION3/4 契约与
    p0/p1/p3/p4 mapper/golden/coverage——高风险，默认不建议）；
  - 决定 vl/vsew/vlmul/lch_rdy/split_num 的归属（建议留 legacy sideband / 新视图侧带）；
  - 更新 adapter (`ct_idu_uop_rv64.v`)、golden、uisa_spec、uisa_gen、coverage、
    `tb_lanea`/mon 宽度/期望；交付 `P2DX-ENCODING.md`/`P2DX-REPORT.md` 与证据
    （标量 FP 全量 + vector/stub 分歧表）。
- **2d-G GEN 可行性 lane**：
  - QueueSpec 增 `viq0`/`viq1`（entries=8，宽度 151/150 或 sibling 视图宽度，注意
    VIQ0/VIQ1 位段差、双 create、单 issue、双 RF staging、DLB 不独立改写）；
  - 新增/复用 `_pipe_entry_p2d_sites`、`_viq_iq_sites`、`_viq_entry_sites`、
    `_viq_dp_sites`（含 4→2 create、lch_rdy 切片、bypass ungated 规则、DLB）、
    `_viq_rf_dp_sites`（pipe6/7 staging + mapper/detector 接入）、`_viq_top_sites`；
  - 锚点清单：复用已存在 `is_dp.port_list`/`rf_dp.*.port_list` 锚点需防多重匹配；
    验证无 VIQ 专用 `ct_idu_is_viq_pipe_entry`（共用 `ct_idu_is_pipe_entry`），in-place
    sibling 方案需复核 `--check` 逐字节；PoC 一个双 queue/双宽度投影与 Q9 counter 断言；
  - 交付 `VIQ-GEN-FEASIBILITY.md`（锚点表、QueueSpec、新能力、byte-identical 校验）。
- **B1 结构 lane**：
  - 生成器应用 VIQ0/VIQ1 sibling 载荷链（如果复用 84-bit P2BX sibling 则只需新增
    is_dp/rf_dp 投影；若新视图则同步 pipe_entry sibling + top 投影）；
  - pairing 断言（沿用 `UISA_P2PAIR FINAL site=...`）：create0/1、entry、freeze、issue
    （每队单口）、bypass（ungated create0 源规则）、replay（frz_clr/(vld&&!vld_with_frz)，
    无 LSU 子状态）；加 `lch_rdy`/VMLA 路径的保持断言或静态驱动审计；
  - 若 2d-A 改 LUOP 宽度，B1 同步 top/mon/pack/tb 的 shadow 总线宽度并跑 default token
    级净表一致；处理 Q9 边角（断言或文档化）与 DLB。
- **B2 译码面 lane**：
  - `p6map`/`p7map`（输入 canonical 视图 + `vsew[1:0]` 活/sideband 输入；输出
    `eu_sel/func/imm0/inst_type/oper_size/ready_stage/vimm`，或按 decoder 输出端口）；
    `p6det`/`p7det`（strobe `ctrl_rf_pipe6/7_inst_vld`，flush 掩蔽；覆盖字段 7 路）；
  - 穷举：对活标量 FP 域做因式分解全枚举（opcode 15-bit V × op[1:0] × fmt × rm ×
    fs/frm 语境；FMA 4 opcode 表；非法/保留行做接受分歧表）；mapper universe fuzz；
    X 检查/确定性 default/type_viol；mutation 矩阵（legacy/opcode/func/eu_sel/imm0/
    vsew/field 翻转必报错；掩蔽/死域单独计数）；
  - vector 死域：要么在 mapper 中定义 `type_viol` + 安全零并生成**逐行分歧表**（与
    P2C §4-5 同形），要么显式登记“管线6/7 vector 不通、detector 不激活”，由 oracle 裁决；
    不伪造 vector 穷举通过。
- **B3 验证 lane**：
  - 新增 FP/VIQ 定向压力用例（放 `smart_run/tests/cases/`）：`p2d_fp_matrix`（H/S/D ×
    OP-FP/FMA × rm/fmt 边界）、`p2d_fp_convert`（fcvt/fmv/fclass/fle/flt/feq × illegal）、
    `p2d_fp_fma_chain`（FMA 链 + vmla forward + fmv/mtvr 交错）、`p2d_viq_fill`
    （>8 同队依赖 FP 触发 freeze/replay、双 create 同拍、bypass 与 entry 两路）、
    `p2d_viq_dlb`（VIQ01 指令混合触发 DLB 双队列均衡）、`p2d_vdiv_busy`（fdiv/fsqrt
    背靠背 + VDIV busy 阻塞）；每例要求 pairing 站点 errors=0 且 count>0；
  - 扩展 `ci/p2a/run_p2a.sh` 支持 p2d 构建（default/shadow/p2d-parallel/p2d-switch）与
    tracecmp（至少 `ISA_FP` + 新用例）；把 vector 覆盖缺口写入报告；
  - 新增 VIQ pairing/detector 聚合日志解析；与 legacy-vs-switch 三向 retire trace 对比。

---

## J. Oracle 裁决问题清单（2d 冻结前必须逐条回答）

- **Q1（范围）**：2d 的“VIQ”范围是否明确为**当前 RTL 活路径 = 标量 FP**，并接受
  vector decode 硬关断（`id_decd.v:2839`、`pipe6_decd.v:478`、`cp0_regs.v:2589-2614`）
  作为不可达覆盖缺口（vector 表不切/不验，只保 legacy sideband 不变）？若要求 2d 覆盖
  死 vector 表的 canonical 等价，需先解禁 RTL/CP0 并另派 pass（否则 no semantic oracle）。
- **Q2（ext_func 16→32 作用域）**：是把 `logical_uop_t.ext_func` 扩到 32 bit（LUOP
  162→178，需改 `uisa_spec.py:247-263`、`uisa_defs.v`、`ct_idu_uop_pack.v`、
  `ct_idu_uop_mon.v:79-84`、`ct_idu_top.v:6763-6766,6873-6932`、`tb_lanea.v` 所有
  `[161:0]` 常数）并新增 VIQ 专属 100-bit 视图（保 P2BX 84 冻结），还是直接重开
  P2BX/P2CX 的 84-bit 布局？后者会破坏 2b/2c 冻结与双 mapper 宽度，建议前者；请明示。
- **Q3（ext_func[31:0] 编码语义）**：若扩到 32，高 16 bit 是原样承载 T-Head VFPU
  `{eu_sel[11:0], func[19:0]}`（与 `uop-spec.md:58` 一致），还是承载 ISA-neutral 的
  FP/vector function/attribute 位？两者 `eu_sel/func` 位置、低 16 bit 与既有
  mul-acc/SHIFT/CACHE 域是否冲突、`function_id` 8 bit 是否也参与，需冻结位图与域表。
- **Q4（P2BX 是否保持不变）**：确认 P2BX 84-bit 与 P2CX 规则冻结不被 2d 改动；若需
  为 VIQ 新建视图，请确认视图名/宽度/字段（建议 `P2DX = 100 bit`，字段
  `op_class, function_id, ext_func[31:0], operand_size, result_mode, imm[31:0], imm_kind,
  pc_src, attributes[12]`），并确认 84-bit 仍服务 AIQ/LSIQ。
- **Q5（vsew/vl/vlmul 归属）**：VIQ 配置字段（13 bit）是否保持 legacy sideband
  （不进 canonical，mapper 额外接 `vsew[1:0]` 输入如 2c pipe4 cp0 先例）？若进 canonical，
  哪个字段槽（attributes/新字段），以及 `vl=0` NOP 语义/dynamic vset 如何对齐？
- **Q6（split/调度标记）**：`SPLIT_NUM/SPLIT_LAST/VMLA/VMLA_TYPE/VMLA_SHORT/VDIV/VMUL/
  VMUL_UNSPLIT/MFVR` 这 16 bit 哪些留 legacy sideband、哪些由 canonical 操作身份派生？
  注意标量 FP FMA/`fdiv`/`fsqrt`/`fmv.x` 会使部分标记在活路径上也置位（`ir_decd.v:528-545`、
  `id_decd.v:437`、`ir_dp.v:1705-1709`）。
- **Q7（lch_rdy 与 opcode[25] vm_bit）**：16-bit `LCH_RDY_VIQ0/1` 是否确认仅作 legacy
  sideband/dispatch 预测（不 canonical 化、不参与 detector）；`vm_bit`（`opcode[25]` 直读）
  与 `vimm/imm0` 是并入 canonical 还是保留 opcode 旁带？
- **Q8（Q9 count==7 双 create 边角）**：VIQ0/VIQ1 在 `cnt==7`（满-1）同拍双 create 会
  把两个 create OR 到同一 entry、计数器加到 9、`ctrl_full` 丢失（`viq0.v:502-553,702-704,
  764-766`；`ir_ctrl.v:2163-2169`；`is_ctrl.v:1488-1514`）。是 (a) 要求上游/IS 增加
  1_left 门控；(b) 仅在 B1 加断言并记录“结构边角/上游不可达”；还是 (c) 修 RTL
  `full_updt/1_left_updt`（会触碰 vendored 逻辑，需独立授权）？
- **Q9（DLB 与跨队 create）**：2d 生成器需复制 VIQ0/VIQ1 跨队 DLB/优先级选择
  （`ir_ctrl.v:1377-1408,2157-2186`）与 `viq0/1_viq_create0/1_entry` 广播；请确认不要求
  生成器重算/改写 DLB，只按 legacy 同网复制。
- **Q10（FP 边界）**：确认 VIQ 2d 只覆盖 RF pipe6/7 decoder 的输出面（`eu_sel/func/
  imm0/inst_type/oper_size/ready_stage/vimm`）与相关 VFPU 侧带；不触碰 FP load/store
  （已在 2c P2CX）、不触碰 `fmv.*.x` 的 pipe0 ALU/MTVR 路径（2b/pipe0 scope），不触碰
  `ct_vfpu` 内部执行；请明确 `vmv.vx/vmv.sx` 在 pipe0（`semantics §6`）的归属不变。
- **Q11（generator 锚点/DONOTEDIT）**：VIQ0/1 两个文件（`ct_idu_is_viq0/1.v`、entry）
  未有任何 UISA 块；是否允许在共享 `is_dp/rf_dp/top/pipe_entry` 中新增 `ifdef UISA_P2D`
  块（沿用 2c `wrap_p2d` 风格），并要求 default/shadow/p2b/p2c 配置净表 token 一致？
- **Q12（Q9/FLUSH/counter 断言域）**：VIQ 计数器 `rtu_yy_xx_flush` 清零与
  `ctrl_viq0/1_stall`（MTVR）、`vdiv_busy` 门控、DLB 计数更新应纳入 B1 pairing/断言域；
  请确认是否要求为 Q9 边角新增独立计数器（会加 RTL 插桩，需 GEN）。

---

## K. 风险登记表

| ID | 风险 | 证据 | 严重度 | 处置建议 |
|---|---|---|---|---|
| R1 | **Q9 双 create 满-1 边角**（cnt==7+双创建→同 entry/计数 9/full 丢失），VIQ 8-entry 更易触发 | `viq0.v:502-553,629-691,702-704,764-766`；`viq1.v:539-570`；`is_ctrl.v:1488-1514`；`ir_ctrl.v:2163-2186` | 高 | oracle Q8 裁决；B1 加断言/计数器或文档化不可达证明；不得静默继承 |
| R2 | **vector 语义不可达**：当前 RTL vector decode 硬关断，2d 无法端到端验证 vector 行为；若 2d 声称全 vector canonical 化会造假证据 | `id_decd.v:2839,794,714-715`；`pipe6_decd.v:478`；`pipe7_decd.v:485`；`cp0_regs.v:2589-2591,2614` | 高 | oracle Q1 限定范围；B3 登记覆盖缺口；vector 另立 pass |
| R3 | **ext_func/LUOP 宽度变更爆炸半径**：LUOP 162→178 会改 `uisa_defs` 宏、shadow 总线、mon/pack/top/tb 常数，漏改导致编译/断言错位 | `uisa_spec.py:247-263`；`uisa_defs.v:219,228-231`；`ct_idu_uop_mon.v:79-84`；`ct_idu_top.v:6763-6766,6873-6932` | 高 | 2d-A 先做宽度影响清单 + default token 门；优先“LUOP 扩 + 新 VIQ 视图”，不动 P2BX84 |
| R4 | **P2BX/P2CX 冻结冲突**：若扩 ext_func 直接改 P2B 布局，会破坏 2b/2c 已冻结 84-bit 与 p0-p4 mapper | `INTEGRATION3-CONTRACT.md:36-49`；`INTEGRATION4-CONTRACT.md:108-110`；`uisa_spec.py:309-319` | 高 | oracle Q2/Q4；默认保留 P2BX84，新增视图；改冻结需契约升版+全套回归 |
| R5 | **vsew 额外 mapper 输入**：pipe6/7 decoder 依赖载荷 `vsew`，mapper 必须接该输入（新输入类别，2b/2c 仅 cp0/expt） | `pipe6_decd.v:479,1889-1898`；`rf_dp.v:4764`；`pipe7_decd.v:487` | 中 | 写进 B2 端口冻结；如考虑活 RTL 恒 0 仍须冻结切片/默认值 |
| R6 | **DLB + 跨队 create 优先级**：`viq01→viq1` 改派、跨队 create 选择、`viq0/1_viq_create*_entry` 广播，生成器若只做单队会错接 | `ir_ctrl.v:1377-1408,2157-2192,1329-1337`；`viq0.v:696-697`；`is_dp.v:4020-4105,6442-6545` | 中高 | 2d-G 显式建模跨队选择/广播；B1 断言 DLB 改派与 create-entry 对应 |
| R7 | **lch_rdy / vm_bit / no-canonical-home 字段丢失**：误把这些当 decode payload 替换/剪枝会破坏 vreg 依赖预测与 v0 mask | `is_dp.v:3995-4105`；`viq0_entry.v:1077-1113`；`rf_dp.v:4857,5263`；`uisa_spec.py:252` | 中高 | 契约 §No-Canonical-Home 清单；B1 payload sibling 原样复制并与 legacy 同 enable；B2 不消费这些位 |
| R8 | **VMLA/FMA 链/MTVR stall/vdiv_busy 拍级对齐**：标量 FMA 也走 VMLA 并驱动 dep_vreg_ready，VDIV 只 pipe6 有，MTVR stall 来自 pipe0/1 | `dep_vreg_srcv2_entry.v:367-392`；`rf_dp.v:4737,5144`；`rf_ctrl.v:1173-1176`；`viq0_entry.v:1480-1487`；`viq0.v:584-607` | 中高 | B1 保留这些侧带/控制线同拍；B3 加 FMA 链/vdiv busy/MTVR 交错定向用例与断言 |
| R9 | **151/150 宽度与非对称位段**：VIQ0/VIQ1 位图在 VMUL/VMUL_UNSPLIT/VMLA_SHORT/VDIV 不同；sibling 若统一宽度会错位 | `viq0_entry.v:392-405`；`viq1_entry.v:388-401`；`is_dp.v:1817-1913` | 中 | QueueSpec 两套宽度参数（或统一 151 对齐并显式映射）；2d-G byte/位级校验 |
| R10 | **生成器锚点/组合 --check**：既有 VIQ 锚点被 P2A 使用，新块易多重匹配；默认 `--check` 已有 LSIQ 缺态 | `vendor_surgery.py:744-752,1350-1358`；`P2C-B1-REPORT.md §1.2` | 中 | 2d-G 重跑锚点唯一性；分离 `--queue viq0/viq1` 与 `all` 组合；幂等校验 |
| R11 | **验证覆盖不足**：无 FP 压力/VIQ fill/DLB/FMA/Vdiv 用例，Lane A 不含 pipe6/7，ISA_FP 无 trace，vector 无任何测试 | `ci/floor/FLOOR.md:159`；`ci/baseline/BASELINE.md`；`core/tb/run_lanea.sh:28-35`；`LANEA-REPORT.md:50-54`；`P2A` 用例表 | 中高 | B3 新增定向用例+扩展 trace；B2 建 p6/p7 mapper/detector 单元穷举；把缺口逐条文档化 |
| R12 | **vm_bit/opcode[25] 旁带残留与 opcode 退役时机**：pipe6/7 decoder 外仍有 opcode[25] 直读、VFPU 无 opcode；opcode 字段删除属 future；detector 必须覆盖 vimm/imm0 等 | `rf_dp.v:4857,5263`；`pipe6_decd.v:490`；`semantics §6` | 中 | 契约 §residual 清单写明保留 opcode[25] 直读或 2d-A 编码；detector 比对含全部 7 路输出 |
| R13 | **FP/vector 共路字段的 accepted divergence**：adapter 对 vector legal/FP stub 与 RTL 非法/死解码的分歧已有先例；若 2d 比较范围延伸到 vector 会出现大量预期分歧 | `golden_rv64.py:2179-2255`；`ct_idu_uop_mon.v:28-60`；`INTEGRATION4-CONTRACT.md:251-258`；`id_decd.v:794` | 中 | B2 建逐行接受分歧表；oracle 限定 vector 不进比对或明确豁免类 |

---

## L. 契约冻结输入表（供 2d 契约 §1/§3/§1.1 填表）

| 项 | RTL 事实（file:line） |
|---|---|
| 队列/entry | **两独立队列** VIQ0（151-bit）/VIQ1（150-bit），各 **8 entry**（`viq0.v:525,629-691`；`viq1.v:519,625-690`；`is_dp.v:1817,1868`） |
| 文件名 | `ct_idu_is_viq0.v`、`ct_idu_is_viq0_entry.v`、`ct_idu_is_viq1.v`、`ct_idu_is_viq1_entry.v`；共享 `ct_idu_is_dp.v`、`ct_idu_is_pipe_entry.v`（271-bit 通用）、`ct_idu_rf_dp.v`、`ct_idu_rf_ctrl.v`、`ct_idu_top.v` |
| create 端口 | 每队双 create0/1（各 en/dp_en/gateclk_en，`is_ctrl.v:1485-1514`），create0 低址 0→7、create1 高址 7→0（`viq0.v:629-691`）；内部优先级 + `create_sel` 分段极性（`viq0.v:764-766`）；4→2 sel 3 位全合法（`is_dp.v:6442-6470,6478-6525`）；**Q9 满-1 双创建缺陷**（`viq0.v:538,545-573,702-704`） |
| issue 仲裁 | 每队**单 issue 口**，队内全局 agevec 最老就绪优先（`viq0.v:1008-1055,1078-1114`）；至多 1 entry/拍；无 type 掩码；bypass create0-only（`viq0.v:584-607,619-626,699-718`） |
| pipe 映射 | VIQ0→pipe6（`rf_dp.v:4525-4545,4749-4859`）；VIQ1→pipe7（`rf_dp.v:4935-4955,5156-5263`）；`rf_pipe6_data[150:0]`/`rf_pipe7_data[149:0]`（`rf_dp.v:1169,1190`） |
| 解码器 | `ct_idu_rf_pipe6_decd`/`pipe7_decd` 输入仅 opcode[31:0]+vsew[1:0]（`rf_dp.v:4763-4764,5169` 区；`pipe6_decd.v:17-39`）；输出 `eu_sel[11:0]/func[19:0]/imm0[2:0]/inst_type[5:0]/oper_size[2:0]/ready_stage[2:0]/vimm[4:0]`；无 expt/valid；**当前 `decd_vec_inst=1'b0`，仅 FP 路径活**（`pipe6_decd.v:478`；`pipe7_decd.v:485`） |
| strobe | `ctrl_rf_pipe6/7_inst_vld`（`rf_ctrl.v:974-1016`，含 launch-fail 尝试；flush 清）；`ctrl_viq0/1_rf_pop_vld`（`:1350-1351`）；`ctrl_viq0/1_rf_lch_fail_vld`（`:1338-1341`） |
| bypass | create0 only，空队 + src ready + `!ctrl_viq*_stall` + `!(VDIV&&vdiv_busy)`；`dp_viq0/1_bypass_data` 由 ungated create0 派生并特化（`is_dp.v:6635-6675,6907-6964`）；两队列各自 bypass |
| flush / counter | entry vld 清 `rtu_idu_flush_fe/is`；entry_cnt 另清 `rtu_yy_xx_flush`（`viq0.v:514-520`；`viq1.v:508-514`）；`full=cnt==8`（`:525`/`:519`）；`full_updt/1_left_updt` 缺 `cnt==7&&create_2`（`:545-573`；`viq1.v:539-570`） |
| 跨队/旁带 | `VL/VSEW/VLMUL`（13 bit 配置快照）；`LCH_RDY_VIQ0/VIQ1`（16 bit，`is_dp.v:4020-4105`）；`IS_VIQ_SRCV12_SWITCH` 源交换（`is_dp.v:6553-6608`）；DLB（`ir_ctrl.v:1377-1408,1329-1337`）；`ctrl_viq*_stall = ctrl_rf_pipe0/1_mtvr_vld`（`rf_ctrl.v:1173-1176`） |
| 活语义面 | 仅**标量 FP**（OP-FP 0x53/FMA 0x43/47/4b/4f→PIPE6/7/67→VIQ；`id_decd.v:403-404,1700-2240`）；vector 硬关断（`id_decd.v:2839,794`；`cp0_regs.v:2589-2591,2614`） |
| 生成器现状 | `QueueSpec` 仅 `biq/aiq0/aiq1/lsiq`（`vendor_surgery.py:175-345`）；VIQ 无 spec/无站点，已有 `is_dp/rf_dp` 锚点引用 `viq0/1` 端口（`:744-752,1350-1358`） |
| 测试现状 | floor `ISA_FP` 触达活 VIQ；无 vector/VIQ 压力/DLB/VMLA/VDIV 用例；Lane A 只编译 pipe0..4；golden/vector stub 与 RTL illegal 有已登记分歧（`run_lanea.sh:28-35`；`LANEA-REPORT.md:50-54`；`FLOOR.md:159`；`ct_idu_uop_mon.v:28-60`） |

---

## M. 交付结论（一句话）

**VIQ 前提核实为真（存在、双队列 `viq0/1`、8 entry、151/150-bit、VIQ0→pipe6 / VIQ1→pipe7），
但当前 vendored RTL 的 vector ISA 被 `x_vec_inst=0`/`decd_vec_inst=0`/CP0 硬连全面关断，
VIQ 活语义面仅为标量 FP；2d 结构传输可行（同 2b 双队列+DLB 模型但需新增两套
QueueSpec/混合宽度/Q9 边角/跨队 lch_rdy/VMLA 链），而 canonical 面必须先经 oracle
裁决 `ext_func 16→32` 的作用域、P2BX 84-bit 冻结是否保持、以及 vector 死域是否纳入
范围；在裁决前不应冻结 VIQ decode payload 接口（详见 §I/§J/§K）。**
