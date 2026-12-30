# LSIQ 传输结构侦察（Pass 2c / lane R，recon，2026-12-30）

> 范围：只做结构侦察，不改 RTL/契约。路径约定：
> `IDU = C910_RTL_FACTORY/gen_rtl/idu/rtl/`，`LSU = C910_RTL_FACTORY/gen_rtl/lsu/rtl/`，
> 生成器 = `core/generator/vendor_surgery.py`。
> 本文件服务 `core/rtl/INTEGRATION4-CONTRACT.md` §1/§3/§1.1 冻结；解码语义本身
> 不重做，引用 `doc/arch/recon/rf-pipe-decoder-semantics.md`（下称 `semantics`）。

---

## A. LSIQ 队列结构

### A1. entry 数、宽度、文件名

| 事实 | 证据 |
|---|---|
| 文件名确认为 `IDU/ct_idu_is_lsiq.v`（4114 行）与 `IDU/ct_idu_is_lsiq_entry.v`（1325 行） | 目录实测 |
| entry 数 = **12**，one-hot 向量为 `[11:0]` | `IDU/ct_idu_is_lsiq.v:250-253`（issue_entry 12bit）、`:1001-1018`（create_sel/issue_en 12bit）、`:1386`（`lsiq_ctrl_full = (lsiq_entry_cnt[3:0] == 4'd12)`）；12 个 entry 实例在 `:2769,2881,2993,3105,3217,3329,3441,3553,3665,3777,3889,4001` |
| entry 宽度 = **163 bit**（`[162:0]`） | `IDU/ct_idu_is_lsiq_entry.v:435`（`parameter LSIQ_WIDTH = 163`）与 `IDU/ct_idu_is_lsiq.v:1092`（同名参数）；端口 `x_create_data/x_read_data [162:0]` 在 entry `:187,:225`，在 is_lsiq 端口 decl `:158,160,168` 等 |
| 注意：LSIQ entry 没有 per-pipe 字；全 163-bit 一个 entry | 见 A4 |

### A2. Create 端口结构

**结论：LSIQ 是单队列、双 create 端口（create0/create1，同拍可同时创建 2 条），
每个 create 有 en / dp_en / gateclk_en 三种使能。** 与 AIQ0/AIQ1 的对照：
AIQ0 和 AIQ1 是**两个独立队列**，每个队列各有一对 create0/create1；
LSIQ 是**一个队列**把两条 create 端口灌进同一组 12 个 entry。

- create 端口使能输入：`IDU/ct_idu_is_lsiq.v:144-149`（6 根：create0/1 × en/dp_en/gateclk_en）。
- entry 创建使能：`lsiq_entry_create_en[11:0] = create0_en & create0_in | create1_en & create1_in`
  （`ct_idu_is_lsiq.v:1580-1581`）；data-path 使能同构 `:1605-1606`；gateclk 使能同构 `:1624-1625`。
- 两个 create 可同拍有效（上游 is_ctrl/ir_ctrl 的 create1 条件要求 ≥2 个 LSIQ slot）：
  `IDU/ct_idu_ir_ctrl.v:1987-1998`，`IDU/ct_idu_is_ctrl.v:1458-1464`。
- 内部空位分配（优先级编码，非外部指定 slot）：
  - create0 从 entry 0→11 找第一个 `!vld`：`IDU/ct_idu_is_lsiq.v:1488-1525`（注释 `:1487`）。
  - create1 从 entry 11→0 找第一个 `!vld`：`ct_idu_is_lsiq.v:1527-1568`（注释 `:1526`）。
  - 两者由 `ctrl_lsiq_create0_dp_en / create1_dp_en` 门控；两者之一或都不为 1
    （`lsiq_entry_create0/1_in` 设计为互斥 one-hot/全 0，注释 `:1694-1697`）。
- per-entry data 选择信号 `lsiq_entry_create_sel[11:0]`（`ct_idu_is_lsiq.v:1698-1700`）：
  - `[11:6] = {6{create1_dp_en}} & lsiq_entry_create1_in[11:6]`（正极性：1 选 create1）
  - `[5:0]  = ~({6{create0_dp_en}} & lsiq_entry_create0_in[5:0])`（负极性：0 选 create0，
    否则选 create1；仅为时序优化的分段极性，功能等价于 “create0 命中→0，否则→1”）。
  - 每个 entry 的 create payload/frz/agevec 多路器统一形如
    `if(!lsiq_entry_create_sel[i]) ... dp_lsiq_create0_data ... else ... dp_lsiq_create1_data`
    （entry0 在 `:1710-1738`，entry11 在 `:2109-2130`，12 个同构）。
- 与 AIQ0/AIQ1 对比：模板里 AIQ 每个队列也是 create0/create1 双口，但选择来自外部
  `ctrl_dp_is_dis_aiqX_create{0,1}_sel[1:0]` 做 4→2；LSIQ 的 4→2 选择同样存在
  （见 B8），但创建时的 entry slot 由 LSIQ 内部优先级分配决定（非外部 slot 指定）。

### A3. Issue 结构（pipe3 / pipe4）

**结论：pipe3 与 pipe4 是两条独立 issue 端口，各有一个 12:1 issue-read 选择器，
同一拍可发射两条不同的 entry；不存在“同一 entry 同时发往两口”的结构（按构造互斥）。**

- entry 类型数组：`lsiq_entry_load[11:0]`、`lsiq_entry_store[11:0]`、`lsiq_entry_bar[11:0]`
  汇总于 `IDU/ct_idu_is_lsiq.v:2156-2180`。
- pipe3 ready / issue enable（仅 load 类）：
  `lsiq_pipe3_entry_ready = lsiq_entry_ready & lsiq_entry_load`
  （`ct_idu_is_lsiq.v:2344-2345`），`lsiq_pipe3_entry_issue_en[11:0] = lsiq_pipe3_entry_ready`
  （`:2377`）；`lsiq_xx_pipe3_issue_en = |{pipe3_bypass_en, pipe3_entry_ready}`（`:2357-2358`）。
- pipe4 ready / issue enable（store 与 bar 类）：
  `lsiq_pipe4_entry_ready = lsiq_entry_ready & (lsiq_entry_store | lsiq_entry_bar)`
  （`:2347-2349`），`lsiq_pipe4_entry_issue_en`（`:2378`）；`lsiq_xx_pipe4_issue_en`
  （`:2359-2360`）。
- 仲裁方式：不是两套独立 age 记分板，而是 entry 自身 `x_rdy` 实现“同类型内最老就绪优先”：
  `entry x_raw_rdy = vld && !frz && src0/1/srcvm rdy`（`IDU/ct_idu_is_lsiq_entry.v:1309-1313`），
  `x_rdy = x_raw_rdy && !older_entry_rdy_mask`，其中 `older_entry_rdy_mask =
  |(agevec & x_other_raw_rdy)`（`:1316-1320`）。`agevec` 在同类型内建立
  （load 与 load 互排；store 与 bar 共享同一类型互排：`ct_idu_is_lsiq.v:1634-1658`，
  entry `:685-706`）。
  - 所以：load 队列内按年龄单发射到 pipe3；store/bar 共享顺序单发射到 pipe4。
    load 与 store 之间**没有** agevec 互排，跨类型顺序由源依赖/AMO 拆分依赖链
    （`amo_dep_info`，见 `doc/arch/recon/idu-inventory.md:84-89`）和 bar-mode 保证。
- 同一拍两口能否发不同 entry：**能**。load 与 store/bar 类型掩码互不相交，
  两条选择器各自独立工作。
- 同一 entry 能否同时发两口：**结构上不能**，因为两口的使能分别要求 `load=1` 与
  `store|bar=1`。上游 IR 译码保证 load/store/bar 互斥
  （`IDU/ct_idu_ir_decd.v:237-365` 的 `decd_load`/`decd_store`，`:494` 的 `decd_bar`；
  AMO 的 load/store 由 `x_opcode[14] ? x_type_vload/!x_type_vload :
  !x_type_staddr/x_type_staddr` 分派，互斥；fence 仅进 bar，fence.i/sfence 仅进
  store，不同时进 bar）。**但 LSIQ 侧没有额外互锁**：如果出现非法的
  `load=1 && (store|bar)=1` 的 create，两个 ready 向量会同时选中该 entry 并同拍
  从两口读出同一 payload（`ct_idu_is_lsiq_entry.v:834-836` 的 read 字段直接由
  该 entry 存储值驱动）——建议 oracle 评审确认是否需要在 B1/B2 加断言，或作为
  上游不可达不变记载入契约。
- AMO 双半：`lr.w/lr.d` 只注册为 load（pipe3 的 `inst_type=01`）；AMO store-half 与
  `sc.w/sc.d` 为单独的 store entry（pipe4）；AMO 宏在 ID long splitter 已拆成独立
  pieces（`semantics` §7.1-4），因此 LSIQ 里是两个独立 entry（可能同拍分别发到
  pipe3/pipe4），不是“同一 entry 双口发”。

### A4. Entry 163-bit 内容布局

- 单一 OPCODE 字段在 `[31:0]`（`LSIQ_OPCODE = 31`），无 per-pipe opcode：
  `IDU/ct_idu_is_lsiq_entry.v:474,481`（参数表），写入 `:778-779`，读出 `:825`。
- 两个 pipe 的 decoder 都吃各自 RF staging 寄存器里的同一个 `[31:0]` 字段：
  `pipe3_decd_opcode = rf_pipe3_data[LSIQ_OPCODE:LSIQ_OPCODE-31]`
  （`IDU/ct_idu_rf_dp.v:3359`），`pipe4_decd_opcode = rf_pipe4_data[...]`（`:3597`）。
- 163-bit 布局参数全表在 `IDU/ct_idu_is_lsiq_entry.v:435-481`（与 `IDU/ct_idu_is_dp.v:1712-1747`
  的 LSIQ 投影参数一致）：
  `OPCODE[31:0]`、`IID[38:32]`、`SRC0/1/SRCVM_VLD[39..41]`、`DST_VLD[42]`、`DSTV_VLD[43]`、
  `DST_PREG[50:44]`、`DST_VREG[57:51]`、`SRC*_RDY/WB/…`、`LOAD[88]/STORE[89]/BAR[90]`、
  `BAR_TYPE[94:91]`、`PC[109:95]`、`STADDR[110]`、`SDIQ_ENTRY[122:111]`、`SPLIT[123]`、
  `NO_SPEC[124]/NO_SPEC_EXIST[125]/SPEC_FAIL[126]/UNALIGN_2ND[127]`、`ALREADY_DA[128]`、
  `AGEVEC_ALL[139:129]`、`BKPTA[140]/BKPTB[141]`、`VLMUL[143:142]`、`VSEW[146:144]`、
  `VL[162:147]` 等。
- 输出侧并非“按 pipe 分区”：pipe3 和 pipe4 各自寄存一份**完整 163-bit** staging
  寄存器（`rf_pipe3_data` / `rf_pipe4_data`，见 A7），再由各自 decoder 取自己需要的
  字段。因此 §1 中 pipe3/pipe4 字段都是各自 decoder 从同一布局上的 opcode 派生，
  非共享预切字段。

### A5. Issue-read mux 结构

- 位置：**在 `IDU/ct_idu_is_lsiq.v` 内部**，每 pipe 一个 **12:1** one-hot case mux：
  - pipe3：`ct_idu_is_lsiq.v:2393-2438`（`case(lsiq_pipe3_entry_issue_en[11:0])`，
    12'h001..12'h800 → entry0..11，default `{163{1'bx}}`）。
  - pipe4：`ct_idu_is_lsiq.v:2439-2484`（`case(lsiq_pipe4_entry_issue_en[11:0])`）。
  - bypass mux（两口各自在 mux 之后判断 `lsiq_create_bypass_empty`）：
    `:2485-2492`，指向 `dp_lsiq_bypass_data[162:0]`。
- 选择源不是单一 `entry_issue_en`，而是按类型过滤后的
  `lsiq_pipe3_entry_issue_en` / `lsiq_pipe4_entry_issue_en`（`:2377-2378`）。
- 输出的 issue_entry 指标号也已按口分开：`lsiq_dp_pipe3_issue_entry` /
  `lsiq_dp_pipe4_issue_entry`（`:2383-2386`）。
- rf_dp 中**没有** issue-read mux；rf_dp 只做 RF staging（A7）。

### A6. Freeze / replay / bypass / flush 机制

**骨架与 AIQ/BIQ 同族，但有三处 LSIQ 特有增量**：

相同骨架（`IDU/ct_idu_is_lsiq_entry.v`）：
- `vld`：create 置 1；`rtu_idu_flush_fe || rtu_idu_flush_is` 清 0；外部 pop
  `lsu_idu_lsiq_pop_vld && x_pop_cur_entry` 清 0（`:637-654`，pop_cur_entry 来自
  `lsu_idu_lsiq_pop_entry[11:0]`，`ct_idu_is_lsiq.v:2499-2540`）。
- `frz`：create 置 `x_create_frz`；issue 置 1；`x_frz_clr || lsu_frz_clr` 清 0（`:659-678`）。
- `x_vld_with_frz = vld && (!frz || bar)`（`:656`）；`frz`/`vld` 状态与 AIQ entry
  `aiq0_entry.v:915-941` 同构。
- agevec 更新、`x_rdy` 见 A3。

LSIQ 特有 / 需注意的分歧：
1. **LSU 侧 pop（可双弹）**：pop 源是 LSU 的 `lsu_idu_lsiq_pop0_vld/lsiq_pop1_vld/
   lsiq_pop_vld/lsiq_pop_entry[11:0]`（`ct_idu_is_lsiq.v:2499-2540`，`:1357-1380` 区
   计数器逻辑），每拍最多 pop 2 条；AIQ/BIQ 用 `ctrl_aiq0_rf_pop_vld` 单弹。发射
   （issue）不直接清 entry，而是发 frz + 通知 LSU，LSU 消费后回 pop；这决定
   replay 是 LSU 驱动的。
2. **per-pipe launch-fail 清 freeze**：`lsiq_entry_frz_clr = pipe3_frz_clr |
   pipe4_frz_clr | lsu_idu_wakeup`（`ct_idu_is_lsiq.v:2536-2542`），其中
   `pipe3_frz_clr = {12{ctrl_lsiq_rf_pipe3_lch_fail_vld}} & dp_lsiq_rf_pipe3_lch_entry`
   （`:2536-2537`），pipe4 同构 `:2538-2539`。`dp_lsiq_rf_pipe3/4_rdy_clr[2:0]`
   分别清 src0/1/srcvm 的 rdy（`:2557-2589`）。
3. **entry 内 LSU 子状态机**：`bar_check/no_spec_check/lq_full/sq_full/rb_full/wait_old/
   wait_fence/tlb_busy` 这些 per-entry 位共同合成 `entry.lsu_frz_clr`
   （`ct_idu_is_lsiq_entry.v:1015-1024`，子状态在 `:850-1013`），还会被
   `lsu_idu_wakeup[11:0]` 外部清；另有 `spec_fail/bkpta_data/bkptb_data/unalign_2nd/
   already_da` 等 sticky 位（`:1030-1123`）。这些在 AIQ/BIQ 中不存在。
   - `lsu_idu_spec_fail[11:0]` → `lsiq_entry*_spec_fail_set`（`ct_idu_is_lsiq.v:2725`）
     → entry `spec_fail`（`ct_idu_is_lsiq_entry.v:1091-1100`）→ read_data
     `LSIQ_SPEC_FAIL` → `idu_lsu_rf_pipe3/4_spec_fail`（`rf_dp:3423,3665`）。
     这是**LSU 异常/快照失败状态位**，不是 RF 译码覆盖输入。
   - `no_spec/no_spec_exist` 与 `lsiq_dp_no_spec_store_vld`（`ct_idu_is_lsiq.v:
     1682-1689`）参与 store/load 顺序与 bypass 禁用；bar 模式 `lsiq_bar_mode` 与
     `bar_type[3:0]`（bef/aft load/store）在 entry 内 `bar_check` 控制。
4. **bypass**：只允许 create0 旁路（`lsiq_create0_rdy_bypass`，`ct_idu_is_lsiq.v:
   1438-1465`），条件含 `!cp0_idu_iq_bypass_disable && !bar && !(no_spec&&load) &&
   src*_rdy_for_bypass`；`lsiq_bypass_en = lsiq_create_bypass_empty && !bar_mode &&
   lsiq_create0_rdy_bypass`（`:1575-1578`）；空队条件
   `lsiq_create_bypass_empty = !(|entry*_vld_with_frz)`（`:1467-1472`）。
   bypass 数据 `dp_lsiq_bypass_data` 是**双口共享**的，但按类型限定发往哪口：
   `pipe3_bypass_en = bypass_en && create0_load`（`:2351-2352`），
   `pipe4_bypass_en = bypass_en && create0_store`（`:2353-2354`）。因为 `LOAD/STORE`
   互斥，同拍至多一口吃到 bypass。
5. **flush**：entry vld 由 `rtu_idu_flush_fe/is` 清；计数器 `lsiq_entry_cnt` 另受
   `rtu_yy_xx_flush` 清（`ct_idu_is_lsiq.v:1372-1380`）；data 不清（flush 只清 valid
   语义，RF 侧同理，见 A7）。

### A7. RF staging 寄存器位置与使能 / valid

- **pipe3**：
  - 寄存器：`reg [162:0] rf_pipe3_data;`（`IDU/ct_idu_rf_dp.v:1057`）。
  - 时钟：`rf_pipe3_clk`，gated cell 使能 `rf_pipe3_clk_en =
    lsiq_xx_gateclk_issue_en`（`rf_dp:3195-3212`）。
  - 写使能：`else if(lsiq_xx_pipe3_issue_en)`（`rf_dp:3237-3253`），捕获
    `lsiq_dp_pipe3_issue_read_data[162:0]`；无 flush 清 data。
  - 同样使能的 sibling 源寄存器：`rf_pipe3_prf/fwd_src*_preg`、
    `rf_pipe3_prf_srcvm_vreg`（`rf_dp:3261-3276`）。
- **pipe4**：
  - 寄存器：`reg [162:0] rf_pipe4_data;`（`rf_dp:1063`）。
  - 时钟：`rf_pipe4_clk`，`rf_pipe4_clk_en = lsiq_xx_gateclk_issue_en`
    （`rf_dp:3444-3461`）。
  - 写使能：`else if(lsiq_xx_pipe4_issue_en)`（`rf_dp:3466-3479`），捕获
    `lsiq_dp_pipe4_issue_read_data[162:0]`。
- **注意**：pipe3/pipe4 的 `rf_pipeX_clk_en` 共用同一个
  `lsiq_xx_gateclk_issue_en`，但数据写使能各自独立（`lsiq_xx_pipe3_issue_en` /
  `lsiq_xx_pipe4_issue_en`），因此两个 staging 寄存器可同拍各自更新。
- **“inst_vld / launch-fail 尝试” strobe**：在 `IDU/ct_idu_rf_ctrl.v`：
  - `rf_pipe3_inst_vld <= lsiq_xx_pipe3_issue_en`（flush 清 0），
    `ctrl_rf_pipe3_inst_vld = rf_pipe3_inst_vld`（`:917-927`）。
  - `rf_pipe4_inst_vld <= lsiq_xx_pipe4_issue_en`，
    `ctrl_rf_pipe4_inst_vld = rf_pipe4_inst_vld`（`:934-942`）。
  - 这是 2b `ctrl_rf_pipeX_inst_vld` 的类比对等物，**包含 launch-fail 尝试**：
    `ctrl_rf_pipe3/4_lch_fail = dp_ctrl_rf_pipe3/4_src_no_rdy ||
    ctrl_rf_pipe3/4_other_lch_fail`（`:1293-1298`），其中 other_lch_fail 来自
    preg/vreg 端口共享（pipe3 与 pipe0 src2、pipe6 vreg；pipe4 与 pipe7 vreg）
    （`:1213-1240,1250-1257`）；`ctrl_lsiq_rf_pipe3/4_lch_fail_vld =
    ctrl_rf_pipe3/4_inst_vld && lch_fail`（`:1332-1335`）。
  - downstream LSU 的 RF 阶段选通：`idu_lsu_rf_pipe3_sel =
    ctrl_rf_pipe3_pipedown_vld`、`idu_lsu_rf_pipe3_gateclk_sel =
    ctrl_rf_pipe3_inst_vld`（`:1443-1444`）；pipe4 同构 `:1449-1450`。
- **decoded 控制输出没有单独的 RF 输出寄存器**：decoder 输出是
  `rf_pipe3_data`/`rf_pipe4_data` 的组合函数（见 C10），直接组合扇出到
  `idu_lsu_rf_pipe3_*` / `idu_lsu_rf_pipe4_*`（`rf_dp:3406-3434` / `3645-3680`），
  由 LSU 的 AG 级寄存器接收（D14）。
- `rf_pipe3_clk` 另有 `rf_pipe03_clk` 与 aiq0 共享（`rf_dp:3214-3231`），只影响
  src preg 寄存器？不影响数据 staging（pipe3_data 用 `rf_pipe3_clk`）。

---

## B. Dispatch 路径（is_dp → LSIQ）

### B8. 271-bit dispatch word → LSIQ create data 投影

- dispatch 控制源（上游 IR 控制器）：
  - `ctrl_ir_pre_dis_lsiq_create0_en = inst0_lsiq || inst1_lsiq || inst2_lsiq ||
    inst3_lsiq`（`IDU/ct_idu_ir_ctrl.v:1946-1949`）。
  - create0 选择：按 inst0→1→2→3 优先级编码 `ctrl_ir_pre_dis_lsiq_create0_sel[1:0]`
    （`ct_idu_ir_ctrl.v:1952-1984`）。
  - create1 选择：仅 inst1/2/3 可能，`sel` 编码 1/2/3（`ct_idu_ir_ctrl.v:1987-2032`）。
- IS 级寄存与使能派生（`IDU/ct_idu_is_ctrl.v`）：
  - `is_dis_lsiq_create0/1_en/sel` 同拍寄存器（`:1024-1027,1072-1075,1120-1123,1168-1171`）。
  - `ctrl_lsiq_create0_en = is_dis_lsiq_create0_en && !ctrl_is_dis_stall`（`:1449-1450`），
    `ctrl_lsiq_create0_dp_en = is_dis_lsiq_create0_en && !lsiq_ctrl_full`（`:1451-1452`），
    `ctrl_lsiq_create0_gateclk_en = is_dis_lsiq_create0_en`（`:1453`）；
    create1 同构（`:1458-1464`）。`ctrl_dp_is_dis_lsiq_create0/1_sel = is_dis_lsiq_create*_sel`
    （`:1455,1464`）。
- `is_dp` 内部 4→2 选择（从 4 个 IS pipe_entry 槽的 271-bit `is_instN_read_data`）：
  - `ctrl_dp_is_dis_lsiq_create0/1_sel[1:0]` 输入在 `IDU/ct_idu_is_dp.v:428-429`。
  - create0：`case(sel) 0..3 → is_inst0..3_read_data`，default x
    （`is_dp:5913-5946`）。
  - create1：`case(sel) 1..3 → is_inst1..3_read_data`，**`sel==0` 落 default x**
    （`is_dp:5954-5977`）——与 create0/2b 模板（0→inst0）**不同**，是 LSIQ 特别项。
  - 选中的 `is_lsiq_create0/1_data[270:0]` 带 iid 一并取出（`:5925-5943,5960-5973`）。
- 271→163 投影（逐位 assign）：`is_dp:6006-6111`。
  - create0 data 输出被 `{163{ctrl_lsiq_create0_gateclk_en}}` 门控（`:6006-6007`），
    create1 同构（`:6060-6061`）；bypass data 由 create0 投影派生（`:6115-6170`），
    但其 `AGEVEC_ALL` 特化为 `{10'b0,!lsiq_dp_create_bypass_oldest}`（`:6122`），
    `SRC*_LSU_MATCH/RDY/LSU_MATCH` 等部分字段清零/bypass 特化（`:6136-6152`）。
  - 投影映射要点：`LSIQ_OPCODE ← IS_OPCODE`（`:6057,6111,6164`）、`LOAD/STORE/BAR ←
    IS_LOAD/STORE/BAR`（`:6030-6032,6084-6086,6133-6135`）、`DST_PREG ← IS_DST_PREG`
    （`:6047,6101,6154`）、`IID ← is_lsiq_create*_iid`（`:6056,6110,6163`）、
    `NO_SPEC_EXIST ← lsiq_dp_no_spec_store_vld`（`:6023,6077,6126`）等。
  - `dp_lsiq_create0_load/store/bar` 直接来自初始 271-bit `is_lsiq_create0_data` 的
    `IS_LOAD/IS_STORE/IS_BAR`（`:6173-6176`），create1 同构（`:6178-6181`）。
- **是否单/双发射到 LSIQ：双 create/拍**（最多同时两条），受 create1 条件（≥2 LSIQ
  slot）与 `lsiq_ctrl_full` 门控。

### B9. `dst_preg` 元数据路径（追溯 `pipe4_decd_dst_preg`）

1. IR 级分配：`ir_instN_dst_preg = {7{!IR_DST_X0}} & rtu_idu_alloc_pregN`，即普通物理
   寄存器分配结果；`ir_pipedown_instN_dst_preg = {7{IR_DST_VLD}} & ir_instN_dst_preg`
   （`IDU/ct_idu_ir_dp.v:1484-1488,1505-1508`）。SC 在 long splitter 里是普通 piece：
   `amo_sc_inst_data` 仅设 `IR_OPCODE`、`IR_INST_TYPE=LSU_P5`、`SRC0/1_VLD/REG`、
   `IR_DST_VLD=1`、`IR_DST_REG=amo_rd`、`IR_SPLIT=amo_aq`、`IR_LENGTH=1`
   （`IDU/ct_idu_id_split_long.v:1288-1299`），**没有任何特殊 tag 编码**。
2. 271-bit IS 边界：`dp_ir_instN_data[IS_DST_PREG:IS_DST_PREG-6] =
   ir_pipedown_instN_dst_preg`（`ct_idu_ir_dp.v:2149,2241,2333,2425`，`IS_DST_PREG=84`
   在 `:1271` / `is_dp:1571`）。
3. IS 4-slot pipe_entry 存储并读出（`is_dp` 的 `x_ct_idu_is_dp_inst0..3`，实例
   `is_dp:2134..2456`；`is_instN_read_data` 为 271-bit）。
4. LSIQ 投影：`lsiq_create0/1_data[LSIQ_DST_PREG:LSIQ_DST_PREG-6] =
   is_lsiq_create*_data[IS_DST_PREG-6]`（`is_dp:6047,6101`），bypass 同 `:6154`。
   `LSIQ_DST_PREG=50`（`ct_idu_is_lsiq_entry.v:474` / `is_dp:1745` 附近同表）。
5. entry 存储：entry 有独立时钟域 `create_preg_clk`，订阅 `create_preg_clk_en =
   x_create_gateclk_en && x_create_data[LSIQ_DST_VLD]`（`ct_idu_is_lsiq_entry.v:524`），
   `dst_preg <= x_create_data[LSIQ_DST_PREG:...]` 仅由 `x_create_dp_en` 使能
   （`:711-722`）；读出 `x_read_data[LSIQ_DST_PREG...] = dst_preg`（`:832`）。
   **结论：`dst_preg` 是 163-bit entry 字的一部分（[50:44]）**。
6. RF：`rf_pipe4_data` 捕获完整 163-bit；`pipe4_decd_dst_preg[6:0] =
   rf_pipe4_data[LSIQ_DST_PREG:LSIQ_DST_PREG-6]`（`IDU/ct_idu_rf_dp.v:3598`）。
   旁注：`pipe4_decd_dst_preg` 是 decoder 的**输入**，不是输出；`rf_dp:3204`
   在当前树中对应的是 src0_no_rdy 区，实际 `dst_preg` 接线在 `:3598`。
7. 谁写/何时写：写者 = IR 重命名/PST 分配（`rtu_idu_alloc_preg*`）；写入时机 = IR→IS
   流水寄存器在 IS 创建该 entry 时随 271-bit 载荷存入，再由 `x_create_dp_en` 装入
   LSIQ entry；不需要 ID/IR 额外生成元数据。

---

## C. Issue → decoder 边界

### C10. `rf_dp` 中 LSIQ issue 输出到 pipe3/pipe4 decoder 的精确接线

- `rf_dp` 端口：`lsiq_dp_pipe3_issue_entry[11:0]`、`lsiq_dp_pipe3_issue_read_data[162:0]`、
  `lsiq_dp_pipe4_issue_entry[11:0]`、`lsiq_dp_pipe4_issue_read_data[162:0]`
  （`IDU/ct_idu_rf_dp.v:602-605`）。
- 数据 staging 见 A7（`rf_pipe3_data` / `rf_pipe4_data`）。
- pipe3 decoder 实例：`ct_idu_rf_pipe3_decd x_ct_idu_rf_pipe3_decd`
  （`rf_dp:3343-3359`）；唯一输入 = `pipe3_decd_opcode[31:0] =
  rf_pipe3_data[LSIQ_OPCODE:LSIQ_OPCODE-31]`（`:3359`）。**无 cp0 输入、无 dst_preg、
  无 exception/valid 输入**（decoder 端口表 `IDU/ct_idu_rf_pipe3_decd.v:17-44`）。
- pipe4 decoder 实例：`ct_idu_rf_pipe4_decd x_ct_idu_rf_pipe4_decd`
  （`rf_dp:3570-3596`）；输入：
  - `pipe4_decd_opcode[31:0] = rf_pipe4_data[LSIQ_OPCODE:LSIQ_OPCODE-31]`（`:3597`）
  - `pipe4_decd_dst_preg[6:0] = rf_pipe4_data[LSIQ_DST_PREG:...]`（`:3598`）
  - `cp0_lsu_fencei_broad_dis`、`cp0_lsu_fencerw_broad_dis`、`cp0_lsu_tlb_broad_dis`
    （`rf_dp:3571-3573` 端口接法；decoder 端口 `ct_idu_rf_pipe4_decd.v:17-21,44-48`）。
  - 无 exception/valid 输入。
- valid / strobe：decoder 本身没有 valid 输入；RF 边界有效语义由
  `ctrl_rf_pipe3_inst_vld` / `ctrl_rf_pipe4_inst_vld` 承载（`rf_ctrl:924-927,939-942`），
  detector 应据此作 compare strobe（含 launch-fail）；flush 信号
  `rtu_idu_flush_fe || rtu_idu_flush_is`（与 rf_ctrl 清 inst_vld 的 flush 一致
  `rf_ctrl:920-922,935-937`）。
- **插入边界候选（沿用 2a/2b“RF decoder 输出边界”）**：
  1. legacy 输出 = `ct_idu_rf_pipe3_decd` / `ct_idu_rf_pipe4_decd` 输出 wire
     （`pipe3_decd_*`、`pipe4_decd_*`）。
  2. mapper 输入 = `rf_pipe3_data` / `rf_pipe4_data` 对应的 sibling payload 寄存器
     （将来 `rf_pipe3_p2c` / `rf_pipe4_p2c`）；pipe4 mapper 额外接 3 路 cp0 广播位
     （§1.1-1），必要时参见 E15 对 SC 的 `dst_preg` 处置。
  3. switch mux 与 detector 应放在 **decoder 输出与 `assign idu_lsu_rf_pipe3_*`
     （`rf_dp:3406-3434`）/ `assign idu_lsu_rf_pipe4_*`（`rf_dp:3645-3680`）之间**；
     mux 上游是 detector 比对点，mux 输出即下游 LSU 实际所见（与 2b §11 同构）。
  4. 注意 pipe4 的 30 个输出中 `icc/inst_mode/fence_mode` 在 SC 情形来自
     `dst_preg`（E15/§8），switch mux 不能把它们无条件切到静态 canonical 值。
- 另：`rf_dp` 中 pipe4 还输出 `idu_lsu_rf_pipe4_inst_code[31:0] =
  rf_pipe4_data[LSIQ_OPCODE...]`（`rf_dp:3645`），这是 opcode 残留（见 C11/C12），
  不属于本次 18 个控制输出面。

### C11. 译码输出消费者与残余 opcode 消费者

- 解码控制输出全部只去 **LSU 两个模块**（`ct_lsu_top.v` 输入端口清单
  `:579-607` pipe3 / `:608-649` pipe4，及实例连接 `x_ct_lsu_ld_ag` `:2797`、
  `x_ct_lsu_st_ag` `:2943`）：
  - pipe3 → `ct_lsu_ld_ag.v`（输入 `:174-202`；解码字段使用 `:546-547,663-688,
    718,733,748,764`）：
    - `atomic`→`ld_ag_atomic`；`inst_type`→`ld_ag_inst_type`；
      `inst_size`→`ld_ag_inst_size`；`sign_extend`→`ld_ag_sign_extend`；
      `inst_fls`→`ld_ag_inst_fls`；`lsfifo`→`ld_ag_lsfifo`；
      `off_0_extend`→`ld_rf_off_0_extend`/动态偏移逻辑；`inst_ldr`→
      `ld_rf_inst_ldr`；`offset`→`ld_ag_offset`（符号扩展）；
      `offset_plus`→`ld_ag_offset_plus`；`shift`→`ld_ag_offset_shift`。
    - 分类语义见 `semantics` §4.1 / `ct_lsu_ld_ag.v:816-870`（`ld_inst/lr_inst/
      ldamo_inst`、`ld_ag_inst_vfls`、`lsfifo`、`offset_aftershift`）。
  - pipe4 → `ct_lsu_st_ag.v`（输入 `:178-211`；解码字段使用 `:551-552,671-697,
    725,740,754,770`）：
    - `atomic/st/sync_fence/icc/inst_flush/inst_mode/inst_share/inst_size/inst_str/
      inst_type/lsfifo/mmu_req/off_0_extend/offset/offset_plus/shift/fence_mode/inst_fls`
      全部被 `st_ag` 接收（`st_ag` 内分类 `:817-857`、`st_ag_inst_vld` 门控 `:589-596`、
      `lsu_mmu_st_inst1`/`lsu_mmu_stamo_vld` `:1054-1068`、dcache 仲裁 `:1128-1145`）。
- 残余 opcode 消费者（供 §8 残留清单）：
  - pipe4：`idu_lsu_rf_pipe4_inst_code[31:0]` 被 `ct_lsu_st_ag.v:47,185` 接收，存入
    `st_ag_inst_code`（`:672`），并在异常值构造中作为 `st_ag_mt_value =
    {..., st_ag_inst_code[31:0]}`（`ct_lsu_st_ag.v:1197-1201`）——即 **mtval 架构
    必需原始指令字**，与 2b §8 的 mtval 残留同类。pipe4 的 `pipe4_decd_opcode`
    仍用于 decoder 自身（本 pass 之后若 opcode 删除需另行处理，但 §0 明示本 pass 不删）。
  - pipe3：`ct_lsu_ld_ag.v:633,665` 中 `ld_ag_inst_code` 赋值被注释掉；pipe3 没有
    `idu_lsu_rf_pipe3_inst_code` 输出（rf_dp 无此 assign），即 pipe3 无 opcode 残余
    消费者。
  - `pipe4_decd_dst_preg` 仅给 decoder（SC 元数据，E15）；没有其它消费者。
- `ct_lsu_top` 之后：decoded 字段先寄存进 `ld_ag_*`/`st_ag_*`，再向下游
  `ct_lsu_ld_dc/ld_da`、`ct_lsu_st_dc/st_da/st_wb`、SQ/RB/WMB 传递（列表见
  `doc/arch/recon/rf-pipe-decoder-semantics.md` §4/§5 及本 doc E15）。

### C12. `expt_vld` 等价物？

**pipe3/pipe4 没有 exception-override 输入。** 精确核对：
- `ct_idu_rf_pipe3_decd.v:17-44` 端口表：仅 `pipe3_decd_opcode` 一个输入；
  `ct_idu_rf_pipe4_decd.v:17-66` 端口表：`pipe4_decd_opcode`、
  `pipe4_decd_dst_preg[6:0]`、3 个 `cp0_lsu_*_broad_dis`，无 `expt_vld`/valid/illegal 输入。
- 默认分支两 decoder 都输出 `x`（pipe3 `ct_idu_rf_pipe3_decd.v:706-719`；
  pipe4 `ct_idu_rf_pipe4_decd.v:1459-1482`），不是异常处理语义；与 pipe0
  `expt_vld=1` 强制 SPECIAL/NOP/NON_ALU（`semantics` §0.2 / §1.1）完全不同。
- 异常/非法指令不进入 LSIQ：IR 译码 `x_load = !x_illegal && decd_load`、
  `x_store = !x_illegal && decd_store`、`x_bar = !x_illegal && decd_bar`
  （`IDU/ct_idu_ir_decd.v:187-192`），且 `x_illegal` 时 class bits 被抑制
  （`semantics` §0.2；`ct_idu_ir_decd.v:185-212`），异常/非法按 SPECIAL 路由到 pipe0。
- LSU 侧异常/重放由 LSU 自己的 expt 逻辑和 entry 状态位处理：
  `lsu_idu_spec_fail[11:0]` → entry `spec_fail` → `idu_lsu_rf_pipe3/4_spec_fail`
  （A6 第3点），以及 `lsu_idu_lsiq_*` 的 spec/no_spec/unalign/wait/tlb 状态；这些是
  LSU 状态回灌，不是译码覆盖输入。因此 §1.1 所提“pipe0 expt_vld 覆盖先例”在本
  pass 没有 pipe3/4 对应物；唯一非 payload 的译码输入是 **pipe4 的 3 路 cp0 广播
  位 + pipe4 的 dst_preg（SC）**。

---

## D. Generator 相关事实

### D13. 各文件锚点 / 与 AIQ/BIQ 模板的差异（模板缺口）

先给生成器现状参照：`core/generator/vendor_surgery.py` 的 `QueueSpec`（`:79-95`）
目前只有 `biq/aiq0/aiq1`（`:106-158`）；AIQ 的 iq/entry/rf_dp 站点函数在
`:1371`（`_aiq_iq_sites`）、`:1714`（`_aiq_entry_sites`）、`:2240`（`_rf_dp_aiq_sites`）；
pipe_entry 站点 `_pipe_entry_p2b_sites:1893`；dp 站点 `_dp_p2b_common_sites:1964`
与 `_dp_aiq_sites:2080`。这些函数里大量硬编码（8 entry、8-bit one-hot、单 issue
口、`xx_issue_en`、`is_mux` 0→inst0）——这些是 LSIQ 必须参数化扩展的模板缺口。

逐文件锚点：

1. **`IDU/ct_idu_is_lsiq.v`**（新 p2c 手术文件，目前无 `UISA_*` 生成块，实测 grep 为空）
   - 端口列表/decl：模块头 `:15-120`，输入 decl `:137-239`（含 create 使能 `:144-149`、
     `dp_lsiq_*_data [162:0]` `:158,160,168`、issue bypass `:156-168` 区），输出 decl
     `:250-258`（`lsiq_dp_pipe3/4_issue_entry/read_data`、`lsiq_xx_pipe3/4_issue_en`），
     寄存器/线网 decl `:262-1020`（`lsiq_entry0..11_create_data [162:0]` `:262-309`，
     `lsiq_pipe3/4_entry_read_data [162:0]` `:313-314`）。
   - create 数据选择：优先级分配 `:1488-1568`，create_sel `:1698-1700`，per-entry
     payload/frz/agevec mux `:1708-2131`（12 个同构 `if(!lsiq_entry_create_sel[i])`），
     这对应模板 `iq.create_sels`（`vendor_surgery.py:1461-1490`）的锚点，但注意
     LSIQ 的 sel 不是从外部 4→2 create sel 派生，而是内部分配后的 per-entry sentinel；
     且极性与来源已在上文说明。生成器若要加 sibling payload，只需在每个 entry mux
     中并联一条 `lsiq_entry{i}_create_p2c` 分支，选择条件复用同一
     `lsiq_entry_create_sel[i]`。
   - entry 实例端口连接：12 个实例 `:2769..4012`，每个 `.x_create_data(...)` /
     `.x_read_data(...)` / `.x_issue_en(...)` / `.x_rdy(...)` 等（entry0
     `:2843..2877` 区，entry1 `:2955..` 等）；对应模板
     `iq.entry{i}.create_conn`/`read_conn`（`vendor_surgery.py:1683-1710`），锚点形状
     相同但需 12 个实例且 **payload/freeze/replay 全都按两 pipe 复制**。
   - issue 控制：`lsiq_entry_ready` 汇总 `:2164-2168`，类型过滤
     `lsiq_pipe3/4_entry_ready` `:2344-2349`，bypass `:2351-2360`，gateclk issue
     `:2362-2376`，entry issue_en `:2377-2378`，issue_entry `:2381-2386`，双 12:1
     read mux `:2393-2484`，bypass 选择 `:2485-2492`。模板 `iq.issue_read_and_assert`
     （`vendor_surgery.py:1492-1680`）**假设单口**（`xx_issue_en`、
     `entry_issue_en`、单个 `case 8'h...`、单个 `dp_..._issue_read`）；LSIQ 要写两套
     （pipe3/pipe4），且 one-hot case 宽度 12bit、bypass 是共享 `dp_lsiq_bypass_data`
     门控到两路。另 replay proxy 在该模板用 `{p}_entry{i}_frz_clr ||
     ({p}_entry{i}_vld && !{p}_entry{i}_vld_with_frz)`（`:1585-1592`），LSIQ 上这些
     per-entry 信号都存在（`lsiq_entry{i}_frz_clr/vld/vld_with_frz`，见
     `ct_idu_is_lsiq.v:2543-2556` 及 entry `:656`），可复用；但 LSIQ 还有
     `lsu_frz_clr`（entry 内合成 `:1015`）不在外部数组里，proxy 是否覆盖需 GEN/B1
     决定（可作为附加证据，不是硬门）。
   - 计数器/满信号：`:1368-1430`（entry_cnt、full/1_left/bypass_oldest）。

2. **`IDU/ct_idu_is_lsiq_entry.v`**（目前无 `UISA_*` 块）
   - 模块端口尾部：`:96-120`（`... x_rdy, x_rdy_clr, x_read_data, x_spec_fail_set,
     ... x_vld, x_vld_with_frz, ...);`）。**注意**：与 AIQ entry 模板锚点
     `["x_rdy,", "x_read_data,", "x_vld,", "x_vld_with_frz", ");"]`
     （`vendor_surgery.py:1724`）**不匹配**：LSIQ 的 `x_rdy` 后是 `x_rdy_clr`，且
     `x_vld` 后还有 `x_wait_*` 等。必须为 LSIQ 写专用 port_list 锚点（例如
     `["  x_rdy,", "  x_rdy_clr,", "  x_read_data,"]` + 尾部插 `x_create_p2c,x_read_p2c`，
     或整段 replace）。其余锚点可用：
     - 输入 decl `input   [162:0]  x_create_data;`（`:187`，格式注意 `[162:0]` 无
       空格 in range；模板 `_rng` 可生成同形）→ 插 `x_create_p2c`；
     - 输出 decl `output  [162:0]  x_read_data;`（`:225`）→ 插 `x_read_p2c`；
     - 寄存器 decl `reg     [31 :0]  opcode;`（`:254`）→ 插 `reg [WL:0] p2c` 等；
     - staging 锚点 `//rename for read output`（`:824`）与 read assign 锚点
       `assign x_read_data[LSIQ_OPCODE:LSIQ_OPCODE-31]         = opcode[31:0];`（`:825`）
       ——与模板 `aiq.entry.staging/read_and_pair` 结构一致；
     - `x_create_dp_en` 在 LSIQ entry 存在（`:188` 端口，`:778` 起 `else if(x_create_dp_en)`），
       且 staging 时钟是 `create_clk`（`:505-522`），与模板 `p2b` staging 用
       `x_create_dp_en` 同构。
   - **额外注意**：entry 还有 `create_preg_clk`（`dst_preg` 独立 gated clock，
     `:524-541,711-722`）、`create_vreg_clk`、`create_bar_clk`、`create_sdiq_clk`
     多个派生时钟；generator 不应触碰 `dst_preg` 路径（§8 保留 legacy）。payload
     sibling 必须跟随主 `create_clk` / `x_create_dp_en`（与 `opcode` 同拍）。

3. **`IDU/ct_idu_is_pipe_entry.v`**
   - 该文件是 **4 个 IS 流水槽共用的通用 271-bit pipe_entry**（`is_dp:2134..2456` 的
     `x_ct_idu_is_dp_inst0..3`），**LSIQ 没有自己的 pipe_entry**；其 create 投影直接
     从这 4 个槽的 `is_instN_read_data[270:0]` 取（B8）。
   - 该文件已有 p2b 84-bit sibling（`UISA_P2B` 块在 `ct_idu_is_pipe_entry.v:87-91,
     163-167,209-212,855-868,942-945`），锚点形状 `_pipe_entry_p2b_sites`
     （`vendor_surgery.py:1893-1955`）已确立。
   - **结构简化点**：若 §2 裁决 LSIQ 复用同一 84-bit P2BX superset，且 packer 仍是
     每条 µop 一个 payload（AIQ/BIQ 当前就是共用 `dp_ir_instN_p2b` 并各自从同一
     `is_instN_read_p2b` 取数，见 `vendor_surgery.py:1964-2080` 的 `dp.p2b` 与
     `_dp_aiq_sites`/`_dp_biq_sites`），则 **pipe_entry 与 is_dp 的 p2b staging 可
     直接复用，无需新增第 3 份 payload sibling**；只需在 is_dp 新增 LSIQ 的 4→2
     投影（从 `is_instN_read_p2b` 取）与 LSIQ 端口输出。这是与“每队列各加一份
     sibling”模板假定的一处潜在省略，需 GEN 首件确认（若 §2 裁决 P2CX 独立宽度，
     则按 p2b 同形再加 `x_create_p2c/x_read_p2c`，锚点仍可用，但要注意
     `["  x_read_data", ");"]` 锚点在已有 p2b 插入后仍只匹配一次
     ——因为 p2b 块中不重复这两行——可用 `--check` 验证）。
   - `is_dp` 侧（`IDU/ct_idu_is_dp.v`）：已有 p2b 公共站点（`vendor_surgery.py:
     1964-2080`）与 AIQ 4→2 站点；LSIQ 投影锚点：
     `//                  Create Data for LSIQ`（`is_dp:5900` 区，`vendor_surgery.py`
     可仿 `dp.*.create_mux` 加在 `//------------------Create Data for LSIQ` 前），
     4→2 case 块在 `:5911-5977`，投影 `:6000-6170`，输出端口 decl `:652-665`，
     输入 decl `ctrl_dp_is_dis_lsiq_create*_sel` `:428-429`。**gap**：create1 的
     `2'd0` 在 legacy 是 default x（`:5972`），AIQ 模板却 `2'd0→is_inst0`；LSIQ 的
     sibling 4→2 必须与 legacy 同映射（copy legacy case 而非复用 AIQ 模板循环）。
   - `IDU/ct_idu_top.v`：已有 p2b top 站点（`top.p2b.wires` `:1948-1962`、
     `is_dp_conns` `:4712-4724`、`aiq0/1_conns` `:4965-4971,5096-5102`、
     `rf_dp_conns` `:5898-5904`、`projection` `:6852-6896`）。LSIQ 实例在
     `:5286`，rf_dp 实例在 `:5895`，ls_dp 实例在 `:4592`；p2c 需新增 top 站点
     （`lsiq_conns`、`is_dp_conns`、`rf_dp_conns`，投影切片如 P2CX 所需）。锚点可从
     现有 p2b top 站点同形获得。

4. **`IDU/ct_idu_rf_dp.v`**
   - pipe3/pipe4 staging 锚点：`rf_pipe3_data[LSIQ_WIDTH-1:0] <= ...` 块
     `:3237-3253`（end anchor 可类比 `_rf_dp_aiq_sites` 的
     `rf_pipeX_data[...] <= rf_pipeX_data[...]`），pipe4 `:3466-3479`；
     **需要两个独立 sibling 寄存器**（`rf_pipe3_p2c` 用 `lsiq_xx_pipe3_issue_en`
     + `rf_pipe3_clk`；`rf_pipe4_p2c` 用 `lsiq_xx_pipe4_issue_en` + `rf_pipe4_clk`）。
     AIQ 模板 `_rf_dp_aiq_sites` 只生成 `rf_pipe{idx}_p2b` 一个；LSIQ 需要
     “一个队列两个 staging”的参数化（GEN 需把 pipe 编号与队列分开：queue=lsiq,
     staging pipe=3/4, strobe=ctrl_rf_pipe3/4_inst_vld）。
   - mapper/mux/detector 插入点：decoder 实例输出之后、`assign idu_lsu_rf_pipe3_*`
     (`:3406-3434`) / `assign idu_lsu_rf_pipe4_*` (`:3645-3680`) 之前；以及
     `pipe3_decd_opcode`/`pipe4_decd_opcode` 赋值行 (`:3359,3597`)。与 AIQ 模板
     `rf_dp.{p}.p2map_mux_det`（`vendor_surgery.py:2221+` 区块，锚点 `rf_dp.p2b.*`
     实践）同构；但 LSIQ **没有** `idu_iu_rf_pipeX_func/offset` 这种“一个主输出”的
     收口 assign——pipe3 有 11 个、pipe4 有 18 个 decoded 输出，switch mux 必须
     逐字段包所有输出（或整体打包成结构体等价物，本 repo 风格为逐 assign 包
     `` `ifdef UISA_P2C ``/`` `else ``）。生成器 `_rf_dp_aiq_sites` 仅包
     `eu_sel/func/imm/sel/src1_imm`（2b 的 6 路），需要扩展为按字段表驱动。
   - 新增 mux/detector 端口：`ctrl_rf_pipe3_inst_vld` / `ctrl_rf_pipe4_inst_vld`
     （`rf_dp` 需新增输入，当前不存在该名字的 pipe3/4 端口，只有 `ctrl_rf_pipe2_inst_vld`；
     见 `rf_dp:602-608` 只有 `lsiq_xx_pipe3/4_issue_en`）。注意 2b 模板的 rf_dp
     `ctrl_rf_pipe2_inst_vld` 是从 top 接 `idu_iu_rf_pipe2_cbus_gateclk_sel`
     （top `:5899-5903`），而 pipe3/4 对应 top 线是 `idu_lsu_rf_pipe3_gateclk_sel`
     / `idu_lsu_rf_pipe4_gateclk_sel`（`rf_ctrl:1444,1450` 驱动，
     但 top 里是 rf_ctrl 输出接口，需要新增 top conn 锚点）。
   - **SC 特殊点（E15）**：pipe4 的 `icc/inst_mode/fence_mode` 三个输出在 SC 时必须
     保留 legacy `dst_preg` 派生值；switch mux 不能无条件替换。生成器/B1 应对这 3 个
     信号做条件 mux（或让 p4map 额外接 `dst_preg` 并复刻切片），这没有 AIQ/BIQ 先例。
   - **cp0 输入**：p4map 需增加 3 路 cp0 广播输入并接 `rf_dp` 内已有 cp0 广播线
     （pipe4 decoder 端口 `rf_dp:3571-3573` 已连接，可直接复用同网）；p3map 无 cp0 输入。
     这是 2b mapper（输入只有 payload，pipe0 另有 expt_vld）之外的新输入类别。

### D14. 组合消费 / bypass 需复制 sibling payload 的点

- **decoded 控制是“RF 寄存后的同拍组合消费”**：
  - LSIQ entry → issue_read_data → `rf_pipe3_data`/`rf_pipe4_data`（RF staging 寄存器）
    是唯一流水打拍；decoder 输出是 `rf_pipe*_data` 的组合函数（无额外 RF 输出寄存器）。
  - LSU 在下一拍把 `idu_lsu_rf_pipe3/4_*` 寄存进 `ld_ag_*`/`st_ag_*`
    （`ld_ag:663-764`、`st_ag:671-770`），使能 `st_rf_inst_vld =
    idu_lsu_rf_pipe4_gateclk_sel`（`st_ag:550`）等。因此插入的 switch mux 输出必须
    同拍组合有效到 LSU 的 RF 输入端；参考 2b 的 `final_*` mux 同位置语义。
  - RF staging 本身在 `lsiq_xx_pipeX_issue_en` 拍捕获；`rf_pipe3_data`/`rf_pipe4_data`
    可在同拍各自捕获（A7），sibling payload 也必须各自同拍捕获（不能只登一个共享
    payload 寄存器）。
- **需要 sibling payload 复制/对齐的路径（B1）**：
  1. `is_dp` 的 `dp_lsiq_create0_*` / `dp_lsiq_create1_*` 输出（数据投影带 gateclk
     门控）以及 **`dp_lsiq_bypass_data`**（由 create0 派生但字段特化，见 B8）——
     bypass 是 LSIQ 独有、且在两口选择器前共用的路径，必须同步复制。
  2. `is_lsiq` 内部：`dp_lsiq_bypass_data`/`create0/1_data` → 每 entry create payload
     选择（12 个）→ entry `x_create_p2c` → `p2c` 寄存器 → `x_read_p2c` → 两个 12:1
     read mux → `lsiq_dp_pipe3/4_issue_read_data`（含 bypass mux 分支）。
  3. `rf_dp`：`lsiq_dp_pipe3/4_issue_read_p2c` → `rf_pipe3_p2c` / `rf_pipe4_p2c`
     （分别用 `rf_pipe3_clk`/`rf_pipe4_clk` 和 `lsiq_xx_pipe3/4_issue_en`）→ mapper
     → switch mux → detector → LSU 输入。
  4. 注：LSIQ entry 的 payload sibling 不需要每个 entry 一份独立拍内选择以外的特殊
     存储；entry `x_create_p2c` 与 legacy `x_create_data` 共用 `x_create_dp_en` 和
     `create_clk`，与 2b entry 模板一致。
- 无“LSU 内二次 bypass”：LSU 侧 decoded 输入在 AG 寄存后再分发，未见绕过 RF
  staging 的组合旁路；`st_rf_inst_vld` 只是 RF→AG 使能。

---

## E. SC dst_preg 之谜（§8.3c-1）

### E15. 深挖结论：不是“无意义死逻辑”，而是**故意的物理 tag 侧信道传输**；也不是 PST 专门雕出的 fence_mode 编码

1. **RTL 里没有任何“为 SC 特意雕 tag”的分配逻辑**：
   - SC 的 IR 字是 ID long splitter 的普通 piece：`IR_INST_TYPE=LSU_P5`、
     `IR_DST_VLD=1`、`IR_DST_REG=amo_rd`，opcode 保持原字，无元数据编码
     （`IDU/ct_idu_id_split_long.v:1288-1299`）。
   - `dst_preg` 就是 IR 阶段普通物理寄存器分配结果：
     `ir_instN_dst_preg = {7{!IR_DST_X0}} & rtu_idu_alloc_pregN`
     （`IDU/ct_idu_ir_dp.v:1484-1488`），`ir_pipedown_instN_dst_preg =
     {7{IR_DST_VLD}} & ir_instN_dst_preg`（`:1505-1508`）。即 SC 的 `dst_preg`
     是 rename/PST 随机分配的一个 7-bit 物理 tag（rd=x0 或 dst 无效时为 0）。
     ID/IR 无任何“把 fence mode 编进 tag”或“为 SC 特殊编码 tag”的痕迹。
2. **decoder 的过载切片是有意设计的 7-bit tag 拆运**：
   - `ct_idu_rf_pipe4_decd.v:280-285`（sc.w）与 `:331-337`（sc.d）：
     `icc = dst_preg[6]`、`inst_mode = dst_preg[5:4]`、`fence_mode = dst_preg[3:0]`，
     即把 7-bit tag 完整拆成 1+2+4 三个控制字段，没有丢位也没有加位。
   - LSU 在 st_ag 把它们照存不改（`ct_lsu_st_ag.v:675-681`：`st_ag_inst_mode <=
     inst_mode`，`st_ag_fence_mode <= fence_mode`，`st_ag_icc <= icc`），并一路
     传至 SQ/WMB：`st_da:951-958` → `wmb_entry:994-995`。
   - **关键回收点**：`LSU/ct_lsu_wmb_entry.v:2087-2089`：
     `wmb_entry_preg[6:0] = {wmb_entry_icc, wmb_entry_inst_mode[1:0],
     wmb_entry_fence_mode[3:0]};` —— 把三字段重新拼回原 7-bit 物理 tag；
     `wmb_entry_preg_v`（`:2275`）→ `wmb.v:4527-4534` 的 `wmb_ld_wb_preg` 选择 →
     送入 `ct_lsu_ld_wb.v:579,610-611` 作为写回目标 preg（`wmb_ld_wb_data[0] =
     !wmb_ld_wb_data_success`，`:4556`，`wmb_ld_wb_data_success` 由 SC 的
     `wmb_entry_sc_wb_success` 产生，`wmb.v:4557-4569`；`wmb_entry_sc_wb_set`
     `wmb_entry.v:2071-2084`）。即 **LSU 用这三个字段把 SC 的 1-bit 成败结果写回
     rd 对应的物理寄存器**。
3. **SC 下这三字段作为“fence/cache 语义”确实是死的，但作为“tag 载体”是活的**：
   - 语义消费者全部就用 `atomic` 互斥屏蔽 SC：
     - `ct_lsu_st_ag.v:817-821`：`st_ag_stamo_inst = atomic && type==00`；
       `st_ag_icc_inst = !atomic && !sync_fence && icc`（SC atomic=1 ⇒ 0）；
     - `:839-848`：icache/l2cache 类都要求 `!atomic`；`:852-856`：`st_ag_st_inst`
       要求 `!icc && !atomic && !sync_fence && type==00`（SC type=01 ⇒ 0）；
       `st_ag_statomic_inst = inst_vld && atomic`（SC ⇒ 1，与 icc/mode/fence 无关）。
     - `ct_lsu_st_da.v:1052-1084`：`sync/fence/ctc/dcache/l2cache/st_inst` 全部
       带 `!st_da_atomic`，SC 下这些分类恒 0。
     - `ct_lsu_sq_entry.v:1042-1046`：`sq_entry_dcache_inst`/`sq_entry_st_inst`
       带 `!sq_entry_atomic`；`st_dcache` 专用 `inst_mode` 分支（`sq_entry:1052`）
       在 SC 下不可达。（SQ/WMB 的 `fence_mode`/`inst_mode` 对 fence/cache 类
       的消费者，如 `rb_entry.v:1193,1426`、`wmb_entry.v:1482-1488`、`wmb_ce.v:
       522-543`，也都在 `!atomic` 分类之后才使用。）
   - 所以：`icc/inst_mode/fence_mode` 对 SC **既不是可用的 fence 元数据，也不是
     逻辑死路**；它们是 7-bit 物理 tag 通过 decoder 字段拆分—LSU 透传—WMB 重组的
     一条**有意但别扭的 tag 通道**。SC 的架构结果仅由这三个字段重拼的 tag 决定写回
     目标。
4. **对契约 §8 冻结的评估**：
   - §8 的“保留 legacy dst_preg 路径 + detector 对 SC 的 icc/inst_mode/fence_mode
     掩蔽并单独计数”**处置方向正确**：canonical 静态载荷不含（也不应该含）物理
     tag，无法重建 SC 写回目标；这三字段在 SC 下不能由 mapper 用静态值替换。
   - **必须修正/强化的两点**：
     a. §8/§1.1-2 把这解释为“疑似 RTL 陈迹 / 死逻辑 / 重载误用”**不准确**；实为
        “tag 字段拆分复用，LSU 回收，SC 写回必需”。文档注记应改为“SC 物理 tag
        侧信道（有意过载，LSU 经 WMB 重组为 `wmb_entry_preg`）”。
     b. **switch mux 实现约束**：不仅 detector 要掩蔽，B1 的 P2C switch mux **不能**
        在 SC 时把 `ICU/inst_mode/fence_mode` 从 legacy decoder 值切走，否则 LSU 拿到
        错 tag，SC 写回目标寄存器会坏。必须：
        - 对这三字段保留 `pipe4_decd_*`（legacy `dst_preg` 路径）输出；或
        - 若走 mapper，则 mapper 需额外接 `dst_preg` 并复刻 `dst_preg[6]/[5:4]/[3:0]`
          切片（但这实质把物理 tag 带入 canonical 面，违背 §0/§8 的“不做 dst_preg
          路径”边界，需 oracle 裁决）。
        无论哪种，这三字段不是“掩蔽了就不影响功能”的输出——detector 掩蔽只保证
        等价比对不误报，不代表消费端无所谓。
   - 同时，§8 说“本 pass 保留 legacy 路径”，p4 detector 的 SC 掩蔽是比对完备性
     需要，正确；但应把“dead”措辞改成“live tag channel, omitted from canonical
     payload”。

---

## 契约冻结输入表（供 INTEGRATION4 §3 / §1 / §1.1 填表）

| §3 空白项 | RTL 事实（file:line） |
|---|---|
| entry 数 | **12**（`ct_idu_is_lsiq.v:1386` 满判定 4'd12；12 个 entry 实例 `:2769..4012`） |
| entry 宽度 | **163 bit**（`ct_idu_is_lsiq.v:1092`；`ct_idu_is_lsiq_entry.v:435,187,225`） |
| 文件名 | `ct_idu_is_lsiq.v`、`ct_idu_is_lsiq_entry.v`；dispatch 共用 `ct_idu_is_dp.v`、4-slot `ct_idu_is_pipe_entry.v`；RF `ct_idu_rf_dp.v`、`ct_idu_rf_ctrl.v`；top `ct_idu_top.v` |
| create 端口结构 | **单队列双 create 口** create0/1，各有 en/dp_en/gateclk_en（`ct_idu_is_lsiq.v:144-149,1580-1581,1605-1606,1624-1625`）；create0 从低址 0→11、create1 从高址 11→0 分配（`:1488-1568`）；可同拍双创建（ir_ctrl `:1987-1998`）；选择来自 is_dp 4→2（`is_dp:5913-5977`）与内部 `lsiq_entry_create_sel`（`:1698-1700`）；bypass 仅 create0（`:1575-1578`） |
| issue 仲裁 | **两口独立、同类型内最老就绪优先**（entry `x_rdy = raw_rdy && !older_same_type`，`entry:1309-1320`；agevec 同类型 load / store+bar，`is_lsiq:1634-1658`）；无跨类型互排（跨类型靠依赖/bar-mode），两 12:1 read mux（`:2393-2484`） |
| pipe3/pipe4 发射关系 | **不同 entry、可同拍并发**：pipe3=load（`:2344-2345,2377`），pipe4=store\|bar（`:2347-2349,2378`）；同一 entry 不可同时发两口（上游 load/store/bar 互斥，`ir_decd:237-365,494`）；**LSIQ 结构自身无 load/store 互锁断言**（建议 oracle 决定是否加）；AMO 拆成独立 entry，不是同 entry 双口 |
| issue-read mux | 两个独立 **12:1 one-hot case**，位于 `ct_idu_is_lsiq.v:2393-2484`，选择 `lsiq_pipe3/4_entry_issue_en`，bypass 在 `:2485-2492`；rf_dp 只做 staging |
| RF staging 寄存器 | `rf_pipe3_data[162:0]`（`rf_dp:1057,3237-3253`；clk `rf_pipe3_clk` gated by `lsiq_xx_gateclk_issue_en`；en `lsiq_xx_pipe3_issue_en`）与 `rf_pipe4_data[162:0]`（`rf_dp:1063,3466-3479`；clk `rf_pipe4_clk`；en `lsiq_xx_pipe4_issue_en`）；解码输出无独立 RF 输出寄存器 |
| valid strobe（供 detector） | `ctrl_rf_pipe3_inst_vld`（`rf_ctrl:917-927`，来自 `lsiq_xx_pipe3_issue_en`）、`ctrl_rf_pipe4_inst_vld`（`:934-942`），flush_fe/is 清；含 launch-fail 尝试（`rf_ctrl:1293-1298,1332-1335`） |
| dst_preg 元数据路径 | IR 普通分配 `rtu_idu_alloc_preg`（`ir_dp:1484-1488,1505-1508`）→ 271-bit `IS_DST_PREG=84`（`ir_dp:1271,2149...`）→ `is_dp` 投影 `LSIQ_DST_PREG=50`（`is_dp:6047,6101,6154`）→ entry `[50:44]`（`lsiq_entry:711-722`，独立 `create_preg_clk`）→ rf `pipe4_decd_dst_preg`（`rf_dp:3598`）；`no special SC crafting`（`id_split_long:1288-1299`） |
| dispatch 选择信号 | `ctrl_dp_is_dis_lsiq_create0/1_sel[1:0]`（`is_dp:428-429`），由 `is_ctrl`:1024-1027,1120-1123,1455,1464 提供；create1 `sel==0` 为 invalid x（`is_dp:5954-5977`），**不同于 AIQ 模板 0→inst0** |
| bypass | `dp_lsiq_bypass_data` 由 create0 投影特化（`is_dp:6115-6170`）；仅 create0 可 bypass（`is_lsiq:1438-1465`）；空队条件 `lsiq_create_bypass_empty`（`:1467-1472`）；两 pipe 共享数据、按 `create0_load/store` 分派（`:2351-2354`）；无 `lsiq_xx_issue_en`（只有 `lsiq_xx_pipe3/4_issue_en` + `lsiq_xx_gateclk_issue_en`） |
| flush / pop / freeze | 骨架同 AIQ/BIQ；但 pop 来自 LSU `lsu_idu_lsiq_pop0/1_vld&pop_entry`（可双弹，`is_lsiq:2499-2540`），发射只置 frz；`frz_clr = pipe3_lch_fail_vld&lch_entry \| pipe4_... \| lsu_idu_wakeup`（`:2536-2542`）；entry 还有 LSU 子状态合成 `lsu_frz_clr`（`entry:1015-1024`）与 `spec_fail` 等 sticky 位（`:1050-1123`） |

### 发现与 AIQ/BIQ 传输模板的偏差（GEN / B1 必处）

1. **双 issue 口 / 双 read mux**：通用 `_aiq_iq_sites` 只生成单口（`xx_issue_en`、
   `entry_issue_en`、单 `case 8'h`、单 `*_dp_issue_read`）。LSIQ 需两套
   pipe3/pipe4 信号、`12'h` one-hot、双 issue_entry；`lsiq_entry_issue_en` 为全类型
   ready，而实际发射选择应按 `lsiq_pipe3/4_entry_issue_en`（`is_lsiq:2327-2378,
   2393-2492`）。
2. **无 `lsiq_xx_issue_en`**：只有 `lsiq_xx_pipe3_issue_en` / `lsiq_xx_pipe4_issue_en`
   / `lsiq_xx_gateclk_issue_en`（`is_lsiq:2357-2376,257-258`）；RF 时钟共用 gateclk
   但数据使能分开（`rf_dp:3195,3237,3243,3444,3466,3472`）。
3. **双 RF staging 寄存器**：`rf_pipe3_data` 与 `rf_pipe4_data` 各配一份 sibling
   payload 寄存器与各自管路；`_rf_dp_aiq_sites` 是按 idx 一一对应（1 队列 1 寄存器），
   需改成 queue=lsiq、staging=pipe3/4（strobe `ctrl_rf_pipe3/4_inst_vld`）。
4. **1 条队列 = 2 个 create 口 + 2 个 issue 口（4 个逻辑端口）**：QueueSpec 目前假设
   `entries/width/files/queue_index`，需增加 “issue_port 数/名”“create0/1 sel 极性/
   映射特例（create1 sel0 invalid）”“entry create_sel 来源”。这是 AIQ/BIQ 之外
   唯一的“一对多 pipe”结构。
5. **entry port-list 锚点不同**：AIQ entry 锚点 `x_rdy,x_read_data,x_vld,
   x_vld_with_frz,);` 不匹配 LSIQ（`x_rdy` 后 `x_rdy_clr`、`x_read_data` 后还有多个
   x_*，`x_vld` 后还有 x_wait_*），见 `ct_idu_is_lsiq_entry.v:96-120` 与
   `vendor_surgery.py:1724`。需 LSIQ 专用 port_list 锚点。
6. **entry create 数据选择不是外部 4→2 直连**：lsiq 内部有优先级分配
   `create0_in/create1_in`（`is_lsiq:1488-1568`）与分段极性的
   `lsiq_entry_create_sel`（`:1698-1700`）；payload sibling 可复用同一 sel 条件但
   **锚点/注释不是 AIQ 的 `*_entry_create_sel` 语义**。
7. **pipe4 decoder 有额外非 payload 输入**：3 路 cp0 广播位
   （`rf_dp:3571-3573`）+ `dst_preg[6:0]`（`:3598`）；p4map 需接 cp0 输入（契约
   §1.1-1），p3map 无。AIQ/BIQ mapper 只有 payload（pipe0 加 expt_vld）先例。
8. **pipe4 输出面 30 路控制信号**（18 decoded + 其它），无单一收口 assign；
   switch mux 要逐字段包全部 decoded 输出（`rf_dp:3651-3680`），generator 的
   “单输出 final_*” 模板需扩成“字段表驱动”。
9. **SC 特殊 mux**：`icc/inst_mode/fence_mode` 在 SC 下必须保留 legacy
   `dst_preg` 派生值（否则破坏 SC 写回 tag），不应被静态 canonical 值替换；无
   AIQ/BIQ 先例，见 E15。
10. **可能可省略 pipe_entry 新增**：LSIQ 的 IS 输入就是 4-slot 共享
    `ct_idu_is_dp_instN` 的 271-bit `is_instN_read_data`，当前 AIQ/BIQ 已共用同一份
    `x_create_p2b/x_read_p2b` 与 `is_instN_read_p2b`；若 §2 复用 P2BX 84bit，GEN
    应确认 LSIQ 可直接从 `is_instN_read_p2b` 做 4→2 投影，不必对 `is_pipe_entry.v`
    再加 sibling（若 §2 需 P2CX，则按 p2b 同形另插，锚点仍存在：
    `ct_idu_is_pipe_entry.v:87-91,163-167,209-212,855-868,942-945`）。
11. **replay proxy 覆盖语义**：模板 replay proxy 用 per-entry
    `frz_clr || (vld && !vld_with_frz)`；LSIQ 上该 proxy 名字可用，但 entry 内还有
    `lsu_frz_clr`（`ct_idu_is_lsiq_entry.v:1015`）和其它 LSU wakeup 子状态，proxy
    不是全量 replay 事件；GEN/B1 需明确是否扩展或按 2b 先例注记。
12. **两个 flush 域**：RF/entry valid 用 `rtu_idu_flush_fe||flush_is`，队列计数器另受
    `rtu_yy_xx_flush` 清（`is_lsiq:1372-1380`）；2b 模板只假设 flush_fe/is。

### 未能从 RTL 单独裁定的问题（oracle 问题）

1. **LSIQ 无 load/store/bar 互锁**：是否在 B1 加结构断言（若上游被破坏会同拍双发
   同一 entry）或仅记为不可达？依据见 A3。
2. **SC switch mux 方案**：保留 legacy 三字段（与 `dst_preg` 路径共存） vs 给 p4map
   加 `dst_preg` 输入复刻切片——需 oracle 在 §8 明确选其一并更新措辞（E15）。
3. **P2BX 复用到 LSIQ 时是否需要独立 P2CX 视图**（`shift` 编码、cache 子分类是否装入
   `attributes/ext_func`——§2 原本就留给 GEN lane 核对）。

### E15 最终裁决（给契约冻结）

- **不是 buggy-dead，也不是 PST 为 SC 特意编码 fence_mode**。
- 真实机制：decoder 把 7-bit `dst_preg` **有意拆分**成 `{icc[6], inst_mode[5:4],
  fence_mode[3:0]}`（`ct_idu_rf_pipe4_decd.v:280-285,331-337`），LSU 原样透传
  （`ct_lsu_st_ag.v:675-681`→`st_da:951-958`→`wmb_entry:994-995`），最后在
  `ct_lsu_wmb_entry.v:2087-2089` **重拼** `wmb_entry_preg = {icc, inst_mode,
  fence_mode}`，经 `ct_lsu_ld_wb.v:579,610-611` 用于 SC 写回。
- 因此：三字段作为 fence/cache **语义**在 SC 下确实被 `atomic` 门控屏蔽为死
  （`st_ag:817-856`、`st_da:1052-1084`、`sq_entry:1042-1052` 等），但作为 **物理
  tag 通道是 live 且功能必需**。
- 契约 §8 采用“保留 legacy dst_preg + detector 掩蔽三字段并计数”**方向正确**，
  但必须（a）改文档措辞为“有意 tag 过载侧信道”，（b）在 B1 switch mux 中禁止对
  SC 替换这三字段（detector 掩蔽 ≠ 消费端无关），否则会损坏 SC 写回目标。
