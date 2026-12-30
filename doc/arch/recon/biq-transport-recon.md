# BIQ 传输结构侦察（Pass 2d / lane R，recon，2026-12-30）

> 范围：只做结构侦察，不改 RTL/契约。路径约定：
> `IDU = C910_RTL_FACTORY/gen_rtl/idu/rtl/`，`IU = C910_RTL_FACTORY/gen_rtl/iu/rtl/`，
> `LSU = C910_RTL_FACTORY/gen_rtl/lsu/rtl/`，生成器 = `core/generator/vendor_surgery.py`。
> 本文件服务未来 2d 契约（§1/§3/§1.1）冻结；解码语义本身不重做，引用
> `doc/arch/recon/rf-pipe-decoder-semantics.md`（下称 `semantics`）§3（pipe2）。

---

## 0. 前提勘误（读前必看：与任务描述的三处硬冲突）

本 recon 按要求对 `ct_idu_is_biq.v` / `ct_idu_is_biq_entry.v` 做全量盘点，但 RTL 事实与
任务描述中的 "BIQ = branch issue queue, pipe0" 有**三处必须自顶向下纠正的前提冲突**；
本文所有章节以 RTL 实测为准。若编排的本意不是下述任一"BIQ 二阶段"范围，请按 §2d
可行性末段重新派单。

1. **BIQ 发射的是 pipe2/BJU，不是 pipe0。** 证据链：
   - `ct_idu_is_biq.v` 唯一发射数据输出 `biq_dp_issue_read_data[81:0]` / `biq_dp_issue_entry[11:0]`
     接到 `ct_idu_rf_dp.v:5944,5950`（top 连线 `ct_idu_top.v:5242-5245`），在 rf_dp 中
     锁进 `rf_pipe2_data` / `rf_pipe2_iq_entry`（`ct_idu_rf_dp.v:3057-3067`），时钟使能
     `rf_pipe2_clk_en = biq_xx_gateclk_issue_en`（`:3032`）。
   - BJU 取数选择 `idu_iu_rf_bju_sel = ctrl_rf_pipe2_pipedown_vld`、
     `idu_iu_rf_bju_gateclk_sel = ctrl_rf_pipe2_inst_vld`（`ct_idu_rf_ctrl.v:1436-1437`），
     BJU 端口吃 `idu_iu_rf_pipe2_*`（`ct_iu_bju.v:109-120`，锁存 `:572-588`）。
   - `pipe0` 是 AIQ0 / IU ALU 管：`rf_pipe0_data <= aiq0_dp_issue_read_data`
     （`ct_idu_rf_dp.v:2260-2271`），解码器 `ct_idu_rf_pipe0_decd.v`（`semantics` §1）。
     **`ct_idu_rf_pipe0_decd.v` 不是分支解码器**；分支 RF 解码器是
     `ct_idu_rf_pipe2_decd.v`（`semantics` §3，`:375-384`）。BIQ 没有 per-pipe opcode 双份
     （与 LSIQ 不同，见 §A4），因为 BIQ 只喂一条 pipe2。

2. **BIQ/pipe2 的首次 opcode→canonical 切换（Pass 2a）已于 2026-12-29 完成并 signoff**：
   - 57-bit 载荷 `UISA_P2X`：`INTEGRATION2-CONTRACT.md §1/§2`，
     `core/generator/uisa_spec.py:283-298`（`PIPE2_EXEC_FIELDS`），
     `core/generated/uisa_defs.v:346-362`（`UISA_P2X_WIDTH=57`）。
   - 传输链（IR→IS→BIQ 12 entries→bypass→issue mux→RF pipe2→p2map/p2det→switch mux）
     已落地且默认净表 token 不变：`core/rtl/INTEGRATION2-B1-NOTES.md §1-§3`、
     `core/rtl/INTEGRATION2-B2-NOTES.md §1-§7`、`core/rtl/INTEGRATION2-CONTRACT.md §7`。
   - signoff 引用：`core/rtl/INTEGRATION3-CONTRACT.md:5`（`pass2a-phase1-signoff`）、
     `core/rtl/INTEGRATION4-CONTRACT.md:10`。

3. **官方 Pass 2d 计划是 pipe6+7 VIQ，不是 BIQ。** `doc/arch/pass2-plan.md:4-7` 写明：
   `2b = pipe0+1，2c = pipe3+4 LSIQ，2d = pipe6+7 VIQ（需先扩 ext_func 16→32）`。
   同时 `doc/arch/pass2-plan.md:14` 明确 2a 阶段"不做 BIQ opcode 字段删除"；保留
   "pcall/rts/pcfifo/length/IR-decoder 的 cutover（属 Pass 2a 第二阶段候选，独立门禁）"
   作为后续候选（`:15` 附近）。

**因此本文件回答的"Pass 2d BIQ"= 唯一与 RTL 相容的解释**：BIQ 二阶段/残余收口
（P2X 57-bit 与 84-bit P2BX 统一？`pcall/rts/length/pid/vl/vsew/vlmul` 等侧带字段
canonical 化/归属？BIQ opcode 字段与 legacy pipe2 decoder/p2det 退役？），而不是
"pipe0 分支队列"（该实体不存在）。若编排实际意图是 `pass2-plan.md` 的 VIQ 2d，
则 `ct_idu_is_viq0/1` 需另派 recon；本文件不冒充 VIQ。

---

## A. BIQ 队列结构

### A1. entry 数、宽度、文件名

| 事实 | 证据 |
|---|---|
| 文件名 `IDU/ct_idu_is_biq.v`（2583 行）与 `IDU/ct_idu_is_biq_entry.v`（658 行） | 目录实测 |
| entry 数 = **12**，one-hot 向量 `[11:0]` | `IDU/ct_idu_is_biq.v:602`（`biq_ctrl_full = (biq_entry_cnt[3:0] == 4'd12)`）；12 个实例在 `ct_idu_is_biq.v:1802,1867,1932,1997,2062,2127,2192,2257,2322,2387,2452,2517` |
| 队列 **legacy 宽度 = 82 bit**（`[81:0]`），entry 参数 `BIQ_WIDTH=82` | `IDU/ct_idu_is_biq.v:548`；`IDU/ct_idu_is_biq_entry.v:239`；端口 `x_create_data/x_read_data [81:0]` 在 entry `:113,:127`，iq 端口 decl `:104-106`；`is_dp` 同表参数 `ct_idu_is_dp.v:1716-1738` |
| 附带 **57-bit sibling 载荷**（Pass 2a `UISA_P2X`，`ifdef UISA_P2`）：`x_create_p2x/x_read_p2x [56:0]`、`biq_dp_issue_read_p2x [56:0]` | entry `:114-116,128-130`；`is_biq.v:108-110,152`；`is_dp.v:627-629`；`rf_dp.v:527,1057` |

### A2. Create 端口结构

**结论：单队列、双 create 端口（create0/create1，同拍可创建 2 条分支），每个端口有
en/dp_en/gateclk_en 三种使能；slot 由 BIQ 内部优先级分配（非外部指定）。结构与 LSIQ
同族，但 create1 的 4→2 选择映射与 LSIQ 不同（见下）。**

- create 端口使能输入：`IDU/ct_idu_is_biq.v:34-39`（6 根：create0/1 × en/dp_en/gateclk_en），
  上游生成于 `is_ctrl.v:1431-1446`：
  - `ctrl_biq_create0_en = is_dis_biq_create0_en && !ctrl_is_dis_stall`（`:1431-1432`）
  - `ctrl_biq_create0_dp_en = is_dis_biq_create0_en && !biq_ctrl_full`（`:1433-1434`）
  - gateclk 不受 stall 门控（`:1435`）；create1 同构（`:1440-1444`）。
- IR 侧双分支配对选择：`ctrl_ir_pre_dis_biq_create0_en` 为 4 个 slot 中任一 `BJU` 有效
  （`ct_idu_ir_ctrl.v:1884-1890`）；create0 按 inst0→3 优先级（`:1892-1907`）；
  create1 仅在有两个以上 BJU 时有效（`:1909-1920`），select 编码 1/2/3（`:1921-...`）。
  `ctrl_ir_inst*_biq` 来自 IR `IS_CTRL_BJU = 3`（`ct_idu_ir_ctrl.v:862,1207-1210,1439-1442`），
  即 BIQ 内容由 IR 类型严格门控为 BJU（纯分支/跳转）。
- IS 级寄存：`is_dis_biq_create0/1_en/sel` 同拍寄存器（`ct_idu_is_ctrl.v:1020-1023,1068-1071,1116-1119,1164-1167`）；
  向外输出 `ctrl_dp_is_dis_biq_create0/1_sel[1:0]`（`:1437,1446`）。
- 内部空位分配（优先级编码，与 LSIQ 同向）：
  - create0 从 entry 0→11 找第一个 `!vld`（`ct_idu_is_biq.v:694-735`，注释 `:694`）。
  - create1 从 entry 11→0 找第一个 `!vld`（`:737-778`，注释 `:737`）。
  - 两者由 `ctrl_biq_create0/1_dp_en` 门控；`biq_entry_create_en = create0_en&in0 | create1_en&in1`
    （`:788-789`），dp_en 同构 `:811-812`，gateclk 同构 `:830-831`。
  - **create 端口输出到 AIQ**：`biq_aiq_create0_entry/1_entry = biq_entry_create0_in/1_in`
    （`:781-782`），用于其它队列（AIQ/VIQ）跨队列依赖追踪；top 连到各 AIQ 实例
    （`ct_idu_top.v:4612-4613,5000-5001,5129-5130`）。
- per-entry create payload/frz/agevec 多路器：12 个同构 `if(!biq_entry_create_sel[i])`
  （legacy `:868-1190`，entry0 `:868-891`；p2x sibling `:1199-1308`）。
  `biq_entry_create_sel[11:0]`（`:861-864`）：
  - `[11:6] = {6{ctrl_biq_create1_dp_en}} & biq_entry_create1_in[11:6]`（1 选 create1）
  - `[5:0]  = ~({6{ctrl_biq_create0_dp_en}} & biq_entry_create0_in[5:0])`（0 选 create0）
  ——与 LSIQ 的极性分段**完全同形**（LSIQ recon A2）。`biq_entry_create0/1_in` 设计为互斥
  （注释 `:859-860`）。
- **agevec 创建**：`biq_entry_create0_agevec = vld & ~(pop & lch_entry)`；
  `create1_agevec = 上式 | create0_in`（`:847-854`），即新 entry 的 agevec 位图反映
  "旧 entry 中谁比它更老"（create0 先于 create1）。entry0 特化 `:868-891`。
- **与 LSIQ 的 create 差异（GEN/B1 必读）**：
  1. **create1 的 4→2 sel==0 在 BIQ legacy 是合法映射到 inst0**（`ct_idu_is_dp.v:5758-5760`：
     `2'd0: is_biq_create1_data = is_inst0_read_data`），而 LSIQ legacy create1 `sel==0`
     落 default x（LSIQ recon B8）。生成器必须照抄 BIQ legacy case，不能套 LSIQ 特例。
  2. **BIQ create1 仅门控 `!biq_ctrl_full`，未按"仅剩 1 空位"抑制**；且 `create1_in`
     计算未排除 `create0_in`（`is_biq.v:737-778,847-854`）。若同拍双 create 且仅 1 个空位，
     两者可能命中同一 entry（`:861-864` 对高 6 位会选 create1 数据、低 6 位选 create0 数据），
     且 `biq_ctrl_full_updt` / `biq_ctrl_1_left_updt`（`:615-645`）在 count==11 + create2
     情形没有显式分支。**这是本 recon 观察到的结构边角，列入 oracle 问题**（§2d Q9）；
     是否上游 IR/IS 保证"仅剩 1 空位不双发"或用其它 stall 覆盖，需要专项确认。

### A3. Issue 结构（单口，pipe2）

**结论：BIQ 是单 issue 口队列（只有 pipe2），12 entry 全部同类型（BJU），按全局 agevec
最老就绪优先单发射；不存在"同一 entry 双发"或"类型过滤双口"结构。**

- 类型：无 LSIQ 的 `load/store/bar` 类型掩码；`biq_entry_ready[i] = biq_entryi_rdy`
  （`ct_idu_is_biq.v:1340-1351`），entry 内 `x_rdy = vld && !frz && src0_rdy_for_issue &&
  src1_rdy_for_issue`（`ct_idu_is_biq_entry.v:650-653`）。
- 全局最老仲裁：`older_entry_ready[i] = |(agevec & 其它 entry ready)`（`is_biq.v:1370-1402`），
  `biq_entry_issue_en[11:0] = biq_entry_ready[11:0] & ~biq_older_entry_ready[11:0]`
  （`:1407-1409`；逐 entry rename `:1410-1421`）。因此同拍至多 1 个 entry 发射。
- issue 使能：`biq_xx_issue_en = |{biq_bypass_en, biq_entry_ready[11:0]}`（`:1353-1354`）；
  `biq_xx_gateclk_issue_en = biq_bypass_gateclk_en || |entry*_vld_with_frz`
  （`:1357-1368` 区）。注意 gateclk 项**包含所有 vld_with_frz entry**，不是按类型过滤。
- 无 `biq_entry_issue_en` 全类型别名与 per-pipe 选择器分离问题（LSIQ 有）：BIQ 的
  mux 选择器就是 `biq_entry_issue_en[11:0]`（`:1447`），bypass 判定用
  `biq_create_bypass_empty`（`:1479-1482`）。
- entry 指标号：`biq_dp_issue_entry[11:0] = biq_create_bypass_empty ? biq_entry_create0_in[11:0]
  : biq_entry_issue_en[11:0]`（`:1424-1426`）。**bypass 时输出 create0_in 的 one-hot 槽号**
  （即使 entry 已在同拍创建），RF pipe2 的 `rf_pipe2_iq_entry` 据此 pop（`rf_dp.v:3061`；
  `entry:327` pop_cur_entry；`dp_biq_rf_lch_entry` 回接 `rf_dp:3154`）。

### A4. Entry 82-bit 内容布局

参数表全量在 `IDU/ct_idu_is_biq_entry.v:239-261`（并与 `is_dp.v:1716-1738` 投影一致）：

| 位段 | 字段 | 宽 | 性质 | 产生/使用 |
|---|---|---|---|---|
| `[31:0]` | `OPCODE` | 32 | **opcode-derived 解码输入**（2a 后仅 legacy decoder + p2det 参照；BJU 无 opcode 端口） | entry `:386,428`；`rf_dp:3168,3204` |
| `[38:32]` | `IID` | 7 | rename/ROB 元数据（非译码载荷） | `is_dp:5893,5913`；`rf_dp:3260`；BJU `:572` |
| `[39]` | `SRC0_VLD` | 1 | 依赖/rename | `:388,430`；entry dep_reg |
| `[40]` | `SRC1_VLD` | 1 | 依赖/rename | `:389,431` |
| `[41]` | `SRC0_RDY` | 1 | 依赖就绪（读出恒 0，内部 `src0_rdy_for_issue` 来自 dep_reg） | `:581`；`:580,650-653` |
| `[49:43]`（参数 `PREG=49` 起 7 位） | `SRC0_PREG` | 7 | 物理寄存器号 | `:579,642`；`is_dp:5890` |
| `[42]` | `SRC0_WB` | 1 | 依赖（写回/前递选择） | `:578` |
| `[50]` | `SRC0_LSU_MATCH` | 1 | LSU 前递匹配（读出恒 0；create 用它 + data 拼 `create_src0_data[9:0]`） | `:523-524,582` |
| `[51]` | `SRC1_RDY` | 1 | 同 src0 | `:644`；`:643,650-653` |
| `[59:53]`（`PREG=59`） | `SRC1_PREG` | 7 | 同 src0 | `:642` |
| `[52]` | `SRC1_WB` | 1 | 同 src0 | `:641` |
| `[60]` | `SRC1_LSU_MATCH` | 1 | 同 src0 | `:586,645` |
| `[61]` | `LENGTH` | 1 | **控制/侧带**：指令长度（0=压缩/2B，1=32-bit/4B）；BJU 用它算 untaken 目标 +2/+4 | `is_dp:5886`；`rf_dp:3273`；BJU `:577,680-681` |
| `[66:62]` | `PID` | 5 | **预测对齐元数据**：pcfifo 索引（IS 分配 `is_instN_pid`） | `is_dp:5885,5921`；`rf_dp:3274`；BJU `:579,975-976` |
| `[67]` | `RTS` | 1 | **IR 译码标志**（return 语义，`decd_return`）：BJU 用于 RAS/mispred 抑制 | `is_dp:5884`；`rf_dp:3275`；IR `ct_idu_ir_decd.v:445-463,189`；BJU `:578,745,940` |
| `[68]` | `PCALL` | 1 | **IR 译码标志**（call/sub-call，`decd_sub_call`）：BJU/pcfifo 压栈 | `is_dp:5883`；`rf_dp:3276`；IR `ct_idu_ir_decd.v:448-465,190`；BJU `:579,941` |
| `[70:69]` | `VLMUL` | 2 | 向量配置侧带（BJU 仅转发给 IFU chgflw） | `is_dp:5882`；`rf_dp:3277`；BJU `:587,989` |
| `[73:71]` | `VSEW` | 3 | 同上 | `is_dp:5881`；`rf_dp:3278`；BJU `:588,990` |
| `[81:74]` | `VL` | 8 | 同上 | `is_dp:5880`；`rf_dp:3279`；BJU `:589,991` |

- entry 内 opcode 与其余字段共用 `create_clk`（`x_create_gateclk_en` 门控）/
  `x_create_dp_en`（`:370-411`）；sibling `p2x[56:0]` 用同一 `create_clk` /
  `x_create_dp_en`（`:413-425`），与 legacy 同拍、flush 只清 valid 不清 data。
- **无 per-pipe opcode**、无 dst_preg 路径（BIQ 没有 dst 字段；JAL/JALR 的 link 由
  split piece0 的伪 AUIPC 在 pipe0/Special 完成，见 §C；BIQ 只携带 jump/cond 的源
  + 控制）。

### A5. Issue-read mux 结构

- 位置在 `IDU/ct_idu_is_biq.v` 内部，**单口 12:1 one-hot case**：
  `case(biq_entry_issue_en[11:0]) 12'h001..12'h800 → entry0..11`，default `{82{1'bx}}`
  （`:1438-1475`）；bypass mux 在 `:1479-1482`（`biq_create_bypass_empty ? dp_biq_bypass_data :
  biq_entry_read_data`）。
- sibling 负载同步：p2x 12:1 case `:1498-1522`（default `{57{1'bx}}`），同
  `biq_entry_issue_en` + `biq_create_bypass_empty` 选择（`:1522-1523`）。
- `rf_dp` 中**没有** issue-read mux；rf_dp 只做 RF staging（A7）。

### A6. Freeze / replay / bypass / flush 机制

骨架与 AIQ/LSIQ 同族；BIQ 特点（逐条与 LSIQ 对照）：

1. **vld**：create 置 1；`rtu_idu_flush_fe || rtu_idu_flush_is` 清 0；外部 pop
   `ctrl_biq_rf_pop_vld && x_pop_cur_entry` 清 0（`ct_idu_is_biq_entry.v:318-331`）。
   pop 源为 `ctrl_biq_rf_pop_vld = ctrl_rf_pipe2_pipedown_vld`（`rf_ctrl:1349`），
   **单弹**；`dp_biq_rf_lch_entry` 给出当前选中 entry（`rf_dp:3154`）。
   `pop_other_entry` 清 agevec 对应位（entry `:361-362`；`is_biq:1737-1758`）。
2. **frz**：create 置 `x_create_frz`；issue 置 1；`x_frz_clr` 清 0（entry `:337-349`）。
   `x_frz_clr` 仅来自 **launch-fail**：`biq_entryN_frz_clr = ctrl_biq_rf_lch_fail_vld &&
   dp_biq_rf_lch_entry[N]`（`is_biq:1760-1790` 区），其中
   `ctrl_biq_rf_lch_fail_vld = ctrl_rf_pipe2_inst_vld && ctrl_rf_pipe2_lch_fail`
   （`rf_ctrl:1330-1331`），`ctrl_rf_pipe2_lch_fail = dp_ctrl_rf_pipe2_src_no_rdy`
   （`rf_ctrl:1287`，源 `rf_dp:3219-3220,3242-3243`）。
   **没有** LSIQ 的 LSU 子状态机 / `lsu_frz_clr` / `lsu_idu_wakeup` / `spec_fail` /
   `bkpt` / `unalign_2nd` / `already_da`（对照 LSIQ recon A6 第3点）。
   `x_vld_with_frz = vld && !frz`（entry `:336`）；agevec 更新见 `:354-365`。
3. **create 时 frz 特例（bypass）**：create0 路 `create_frz = biq_bypass_dp_en`，
   create1 路 `0`（`is_biq:875-887` 等 12 个 mux）。即 create0 若同拍 bypass 被选中，
   entry 以 frozen 状态建立（等待 pop）；create1 不可 bypass（见下）。read 时
   `src*_rdy/x_read_data[BIQ_SRC*_RDY/LSU_MATCH]` 恒 0（entry `:578-582,641-645`）。
4. **bypass**：仅 create0 可 bypass（`is_biq:652-668`：
   `biq_create0_rdy_bypass = ctrl_biq_create0_en && !cp0_idu_iq_bypass_disable &&
   dp_biq_create_src0_rdy_for_bypass && dp_biq_create_src1_rdy_for_bypass`），空队条件
   `biq_create_bypass_empty = !|entry*_vld_with_frz`（`:679-693`）；
   `biq_bypass_en = empty && create0_rdy_bypass`（`:784-785`）；dp/gateclk 同构
   `:657-668,804-807`。bypass 数据是**单路共享**（只有一条 issue 口），
   `dp_biq_bypass_data` 由 `is_biq_create0_data` 特化（`is_dp:5916-...`：
   `SRC*_LSU_MATCH=0`，其余取 create0）。
5. **flush 两域**：entry vld 由 `rtu_idu_flush_fe/is` 清；计数器 `biq_entry_cnt`
   另受 `rtu_yy_xx_flush` 清（`is_biq:592-594`，注释明确 "after flush fe/is, the rf may
   wrongly pop before rtu_yy_xx_flush / need flush also when rtu_yy_xx_flush"）。
   `is_ctrl` 的 `ctrl_is_iq_full` 与 `is_ctrl` 状态同样被 `rtu_yy_xx_flush` 清
   （`ct_idu_is_ctrl.v:1690-1697` 区，`rtu_idu_flush_fe||flush_is||rtu_yy_xx_flush`）。
   data 不清（flush 只清 valid 语义）。
6. **计数器/满信号**：`biq_entry_cnt` 10-bit? 这里 `[3:0]`（`is_biq:195`），
   `biq_ctrl_full = cnt==12`（`:602`）；`biq_ctrl_full_updt` / `biq_ctrl_1_left_updt`
   组合预测（`:615-645`）；`biq_top_biq_entry_cnt[3:0] = cnt`（`:604`）。
   `biq_ctrl_empty = !|vld`（`:691-693` 区）。

### A7. RF staging 寄存器位置与使能 / valid

- 寄存器：`reg [81:0] rf_pipe2_data;`（`IDU/ct_idu_rf_dp.v:1055`）。
- 时钟：`rf_pipe2_clk`，gated cell `local_en = rf_pipe2_clk_en = biq_xx_gateclk_issue_en`
  （`rf_dp:3032,3036-3056`）。
- 写使能：`else if(biq_xx_issue_en)`（`rf_dp:3057-3067`），捕获
  `biq_dp_issue_read_data[81:0]` 与 `biq_dp_issue_entry[11:0]`；无 flush 清 data。
- sibling：`reg [56:0] rf_pipe2_p2x;`（`rf_dp:1057`），同一 `rf_pipe2_clk` /
  `biq_xx_issue_en` 捕获 `biq_dp_issue_read_p2x[56:0]`（`:3075-3081`）。
- **valid / launch-fail strobe**：`rf_pipe2_inst_vld <= biq_xx_issue_en`
  （`rf_ctrl:905-912`，flush fe/is 清），`ctrl_rf_pipe2_inst_vld = rf_pipe2_inst_vld`；
  `ctrl_rf_pipe2_pipedown_vld = inst_vld && !lch_fail`（`rf_ctrl:1310-1311`）；
  `ctrl_biq_rf_lch_fail_vld = inst_vld && lch_fail`（`:1330-1331`）；
  detector strobe 即 `ctrl_rf_pipe2_inst_vld`（含 launch-fail 尝试）。
- 其它 sibling 源寄存器（`rf_pipe2_prf/fwd_src0/1_preg`，`rf_dp:3083-3150` 区）与
  legacy 同构，非载荷 sibling；`dp_biq_rf_lch_entry = rf_pipe2_iq_entry`（`:3154`）；
  `dp_biq_rf_rdy_clr[1:0] = {rf_pipe2_src1_no_rdy, src0_no_rdy}`（`:3253-3254`）。

---

## B. Dispatch 路径（is_dp → BIQ）

### B8. 271-bit IS word → BIQ create data 投影

- 上游 IR 控制器：`ctrl_ir_pre_dis_biq_create0/1_en/sel`（`ct_idu_ir_ctrl.v:1884-1935`）；
  IS 级寄存与使能派生见 `ct_idu_is_ctrl.v:1116-1119` 与 `:1431-1446`。
- `is_dp` 内部 4→2 选择（从 4 个 IS pipe_entry 槽的 271-bit `is_instN_read_data` +
  独立 `is_instN_iid`/`is_instN_pid`）：
  - create0：`case(ctrl_dp_is_dis_biq_create0_sel[1:0]) 0..3 → `is_inst0..3_read_data`
    + `is_instN_iid` + `is_instN_pid`，default x（`ct_idu_is_dp.v:5694-5745` 区，:5713-5735）。
  - create1：同 case，**0→inst0、1→inst1、2→inst2、3→inst3 全部合法**（`:5748-5780`，
    注意 `:5758` `2'd0` 是 inst0）。与 LSIQ create1 `sel==0` default x 不同。
- 271→82 投影（逐位 assign，`ct_idu_is_dp.v:5874-5914`）：
  `OPCODE ← IS_OPCODE`（`:5894,5914`）、`VL/VSEW/VLMUL ← IS_*`（`:5880-5882,5900-5902`）、
  `PCALL ← IS_PCALL`、`RTS ← IS_RTS`、`LENGTH ← IS_LENGTH`、`PID ← is_biq_create*_pid`
  （`:5883-5886,5919-5922`）、`IID ← is_biq_create*_iid`、`SRC*_VLD/DATA/PREG/WB/LSU_MATCH`
  （`:5887-5893,5907-5913`）。create0/1 数据输出被 `{82{ctrl_biq_create*_gateclk_en}}` 门控
  （`:5877-5878,5897-5898`）。bypass 数据由 create0 派生并特化（`:5916-...`，
  `SRC*_LSU_MATCH=0`、`SRC*_RDY=0`、`SRC*_PREG/WB` 取 create0）。
  - **注意 `IS_PCFIFO` 不进 BIQ**：BIQ 只携带 `PCALL/RTS/PID/LENGTH`；pcfifo 本体在
    IS→BJU 的 `ct_iu_bju_pcfifo` 内独立维护（`is_dp:1558` 只给 AIQ0/ROB 等使用
    `AIQ0_PCFIFO`，**BIQ 参数表无 PCFIFO**；BJU 侧 `ct_iu_bju.v:398-471,975-990`）。
    这是 BIQ 与 LSIQ 在"字段来源"上的重要差异：`pid` 是 IS 生成的 5-bit 索引，不是
    IR opcode 派生。
- sibling 57-bit P2X 路径（Pass 2a 已实现，若 2d 改字段即在此链扩展）：
  - `ct_idu_top.v:6873-6888` 从 `uisa_shadow_luop0..3` 按字段切出 `uisa_p2_irN[56:0]`；
  - `is_pipe_entry.v` 已有 `entry_p2x[56:0]` sibling（`ct_idu_is_pipe_entry.v:84-91,
    163-171,210-215,840-851,948`），与 `is_instN_read_p2x` 同拍；
  - `is_dp.v:5799-5825` 4→2 BIQ create0/1 p2x mux（同 `ctrl_dp_is_dis_biq_create*_sel`）+
    gateclk 门控输出 `dp_biq_create0/1_p2x` 与 `dp_biq_bypass_p2x = is_biq_create0_p2x`
    （ungated，`:5825`）；
  - top 连线 `ct_idu_top.v:4734-4755`（is_dp 侧）与 `:5245,5270-5272,5946`（is_biq/rf_dp 侧）。
- **没有 IR 流水寄存 sibling 的额外改动**（Pass 2a B1 notes §4-2 曾发现并补
  `ct_idu_is_pipe_entry`）；`ct_idu_ir_dp`/`ir_ctrl`/`rf_ctrl` 不需要改（`INTEGRATION2-B1-NOTES.md §1`）。

### B9. 分支元数据路径（比 LSIQ 更"外置"）

- BIQ **没有 dst_preg**、没有 `create_preg_clk` 等派生时钟；只有 `create_clk`
  （由 `entry_clk`/`x_create_gateclk_en` 派生，`ct_idu_is_biq_entry.v:266-303`）。
- 链接寄存器写入不在 BIQ：`ct_idu_id_split_short.v:313-350` 把 JAL/JALR/C.JALR 拆为
  piece0（伪 opcode `7'b0011111`，`IR_INST_TYPE=SPECIAL`，在 pipe0 做伪 AUIPC 写 link）
  + piece1（`IR_INST_TYPE=BJU`，跳转本体入 BIQ）（`semantics §7.3`，`rf-pipe-decoder-semantics.md:674`
  及 `ct_idu_id_split_short.v:341-350`）。因此 BIQ 只有分支本体的源寄存器（JAL 可 0 源，
  branch 可 2 源，JALR 1 源），没有 dst。
- 分支判定所需 PC 不在 BIQ：BJU 从 **pcfifo** 读当前 PC（`pcfifo_bju_pc`，`ct_iu_bju.v:581`），
  预测信息（`pcfifo_bju_bht_pred/chk_idx/jmp_mispred`）也从 pcfifo 读（`bju:582-583,380-383`），
  它由 IFU 侧 `ifu_iu_pcfifo_create0/1_*`（`bju:421-449`）创建，以 `pid` + `iid`
  对齐；BIQ 只是把 `pid`（及 `pcall/rts/length`）带到 RF/BJU。
- `RTS/PCALL` 的 IR 译码事实（`ct_idu_ir_decd.v:445-465,189-190`）：
  `decd_return`（`c.jr x1/x5`, `c.jalr x5`, `jalr x1/x5` 且 rs1≠rd）、
  `decd_sub_call`（`c.jalr`, `jal x1/x5`, `jalr x1/x5`）。注意 **c.jalr x5 同时命中
  `decd_return` 与 `decd_sub_call`**（`:445-465`），故 `RTS=1 && PCALL=1` 可能同时出现；
  这不能用 canonical `function_id=CALLR/RET` 的单值无损推导（§F 无家可归清单）。
- `LENGTH` 来自 ID：`decd_length = (x_inst[1:0] == 2'b11)`（`ct_idu_id_decd.v:400`），
  `x_length`：压缩=0、32-bit=1；BJU 用 `{length,!length}` 加 2/4（`ct_iu_bju.v:674-681`），
  并有 c.jalr 拆片时 link 长度取 c.jalr 原长而非 jmp 片长的注释（`ct_iu_bju.v:678-679`）。

---

## C. Issue → decoder 边界

### C10. `rf_dp` 中 pipe2 issue 输出到解码器/p2map/p2det 的精确接线

- `rf_dp` 输入：`biq_dp_issue_entry[11:0]`、`biq_dp_issue_read_data[81:0]`、
  `biq_dp_issue_read_p2x[56:0]`、`biq_xx_gateclk_issue_en`、`biq_xx_issue_en`、`ctrl_rf_pipe2_inst_vld`
  （端口 `:524-531,477`；`ifdef UISA_P2` 相关 `:477,527`）。
- staging：`rf_pipe2_data[81:0]`（`:1055,3057-3067`）、`rf_pipe2_p2x[56:0]`（`:1057,3075-3081`）。
- legacy pipe2 解码器（唯一输入 opcode）：
  `ct_idu_rf_pipe2_decd x_ct_idu_rf_pipe2_decd`（`rf_dp:3160-3165`）；
  `pipe2_decd_opcode[31:0] = rf_pipe2_data[BIQ_OPCODE:BIQ_OPCODE-31]`（`:3168`）。
  解码器端口只有 `pipe2_decd_opcode` 一个输入，输出 `func[7:0]`、`offset[20:0]`、
  `src1_imm[63:0]=64'b0`（`ct_idu_rf_pipe2_decd.v:17-28,55`）；无 cp0/exception/valid
  输入；default func=0、offset=x 仅在某些 illegal 选择下（`:107-109,132-134,1459-1482` 不适用，
  pipe2 具体见 `:84,132-134,145-147`；`semantics` §3）。
- Pass 2a 已插入的 P2X 边界块：`rf_dp:3175-3208`：
  - `ct_idu_uop_p2map x_ct_idu_uop_p2map(.p2x(rf_pipe2_p2x), .func(uisa_p2_uop_func),
    .offset(uisa_p2_uop_offset), .type_viol(uisa_p2_type_viol))`（`core/rtl/ct_idu_uop_p2map.v:10-75`；
    func 位图与非单调 cond 映射见 `:38-74`，offset 恒等 `p2x.imm[20:0]` `:74`，
    `type_viol = ~is_branch` `:76`）。
  - switch mux：`UISA_P2_SWITCH ? uop : legacy`（`rf_dp:3185-3189`），最终输出
    `idu_iu_rf_pipe2_func/offset` 受 `ifdef UISA_P2` 包裹（`:3260-3271`）。
  - detector：`ct_idu_uop_p2det`（`core/rtl/ct_idu_uop_p2det.v:39-...`），输入 legacy/uop/final
    func/offset、`issue_vld=ctrl_rf_pipe2_inst_vld`、`flush=rtu_idu_flush_fe|flush_is`、
    `legacy_opcode=rf_pipe2_data[31:0]`（`rf_dp:3192-3208`）；form_cov 14 位分类与
    path_cov=0 的裁决见 `INTEGRATION2-CONTRACT.md §4.4`、`INTEGRATION2-B2-NOTES.md §4-§5`。
- `rf_pipe2_src1_data` 表达式仍引用 `pipe2_decd_src1_imm`（恒 0）当 `!SRC1_VLD`
  （`rf_dp:3227-3236`）——该常量不依赖 opcode，但若 2d 删除 legacy decoder 需同步改成 0 常量。
- 其余 BJU 控制输出**不经过 decoder/mapper**，直接来自 legacy BIQ payload 位：
  `idu_iu_rf_pipe2_length/pid/rts/pcall/vlmul/vsew/vl`（`rf_dp:3273-3279`）、
  `iid`（`:3260`）、`src0/src1`（`:3266-3267`，数据经 RF 读/前递逻辑而非 decoder）。

### C11. 译码输出消费者与残余 opcode 消费者

- **BJU（`ct_iu_bju.v`）是 func/offset 的唯一消费者**：
  - `bju_inst_br = ex1_pipe2_func[6]`（直接跳转/无链接判据）；
    `bju_inst_jmp = ex1_pipe2_func[7]`（间接跳转/返回——注意命名：pipe2 decoder 的
    `func[7]` 对应间接，`func[6]` 对应直接，见 `ct_idu_rf_pipe2_decd.v:121-141`）
    `ct_iu_bju.v:618-620`。
  - 条件分支：`bju_inst_condbr = |ex1_pipe2_func[5:0]`（`:654`），
    `condbr_taken` 的 6 位选通 `:656-661`（EQ→func[5]、NE→[4]、LT→[3]、GE→[1]、
    LTU→[2]、GEU→[0]，非单调；`p2map.v:44-64` 镜像）。
  - 分支目标：`bju_br_taken_tarpc = pc + {{19{offset[20]}}, offset[20:1]}`
    （`:673-675`，符号位 [20]、bit0 恒 0，因为分支 imm 是 2 字节步进）；untaken
    `+ {length,!length}`（`:680-681`）；间接 `bju_jump_tarpc = src0[39:0] +
    {{28{offset[11]}}, offset[11:0]}`（`:698-699`，**JALR offset[0]=op[20] 可为 1**，
    见 `INTEGRATION2-CONTRACT.md §4.2`）；64-bit 目标溢出检查 `:715-716`。
  - 源操作数比较 `:635-646`；`RTS` 影响 `bju_jmp_mispred`（`:744-745`，返回值不比对
    RAS 目标）与 pcfifo pop；`PCALL/RTS` 送入 pcfifo（`:940-941,975-981,1024-1038`）；
    `VL/VSEW/VLMUL` 仅送到 IFU change-flow 上下文（`:989-993`）。
- BJU **没有 opcode 端口**，也**没有 inst_code/mtval** 式残留（对照 LSIQ pipe4 的
  `st_ag_mt_value`，`INTEGRATION4-CONTRACT.md §8`）：BJU 端口表 `ct_iu_bju.v:109-120`
  只含 func/iid/length/offset/pcall/pid/rts/src0/src1/vl/vlmul/vsew；指令字不进入 IU。
  因此 BIQ opcode 字段在 switch 构建下对执行端**完全无功能消费**。
- **残余 opcode 消费者（仅验证/参照面）**：
  1. legacy `ct_idu_rf_pipe2_decd`（`rf_dp:3168`）——parallel/default 构建的功能路径，
     switch 构建的 detector 参照；
  2. `ct_idu_uop_p2det.legacy_opcode`（`rf_dp:3204`）——仅用于 form_cov 压缩/32-bit
     形状分类（`ct_idu_uop_p2det.v:83-121`），不影响执行；
  3. BIQ entry 内 `opcode[31:0]` 存储（`entry:386,428`）——随 legacy 载荷传输，switch 下
     仅喂上述两项；不可用于其它控制（payload 纯数据，`INTEGRATION2-B1-NOTES.md §5`）。
- BJU 之后的执行/writeback/redirect 链：EX1 锁存 `ex1_pipe2_*`（`bju:540-588`，使能
  `idu_iu_rf_bju_gateclk_sel` / 有效 `idu_iu_rf_bju_sel`）；EX2 写 pcfifo & 发 change-flow
  （`:927-997`：`bju_pcfifo_ex2_*`、`iu_ifu_chgflw_vld/pc`、`iu_yy_xx_cancel =
  ex2_pipe2_chgflw_vld` `:1003`）；EX3 pcfifo bypass 回写（`:1054-1112`）。

### C12. 分支特化：jal/jalr/branch-conditional 的携带差异；fence/ctrl 是否入 BIQ

**BIQ 是纯控制流（BJU）队列，不是 fence/ctrl 队列。** 证据：

- ID/IR 分类：`ct_idu_id_decd.v:762` `BJU = 10'b0000000010`；16-bit BJU 行仅
  c.j/c.beqz/c.bnez/c.jr/c.jalr（`:1094-1135`，其中 c.jr/c.jalr 在 `x_inst[6:2]==0`
  时 BJU，否则 ALU；c.jalr rd=0 时 SPECIAL `:1132`）；32-bit BJU 行仅
  jal/jalr/B 条件 6 形式（`:1199-1234`）。`x_illegal` 语义见 `:741`；非法/特殊指令
  不进 BIQ。
- `ct_idu_id_split_short` 将 JAL/JALR/C.JALR 拆成伪 AUIPC piece0（SPECIAL→pipe0）
  + BJU 跳转 piece1（`:313-350`）；C.JR/C.JALR 不拆者直接 BJU。`decd_return`/
  `decd_sub_call` 只做 RTS/PCALL 标志送入 BIQ，不改变 `func`；
- fence/bar（`decd_bar`）、CSR/SRET/MRET/WFI（`decd_csr`/special fence 重写，
  `semantics §7.7`）、AUIPC/link piece0 等一律转到 pipe0/LSIQ 等其它队列，**BIQ 无 bar/
  fence/ctrl op**。因此原任务 Q3 的 "fence/ctrl 操作是否 routed through BIQ" 答案为：
  **否**（只有 BJU 类指令，`ctrl_ir_inst*_biq = IR_INST_TYPE BJU` 门控，
  `ct_idu_ir_ctrl.v:1207-1210`）。
- 形式差异汇总：

| 形式 | canonical `function_id` | `attributes` | `imm` | 源/侧带 | func 位图 |
|---|---|---|---|---|---|
| B 条件（beq/bne/blt/bge/bltu/bgeu） | `BRCC`(0xB0) | `[3:0]=cond`（EQ/NE/LT/GE/LTU/GEU） | B 型 21-bit 符号扩展 | src0/src1 | `[5]/[4]/[3]/[1]/[2]/[0]` |
| JAL rd=0 / rd≠0 | `JMP`(0xB1) / `CALL`(0xB2) | —（LINK_JMP 片 canonical 不变，仅 `dst_vld` 在 golden 抑制，57-bit 载荷不含） | J 型 21-bit | 无源/0 源；`PCALL`（rd=1/5） | `[6]` |
| JALR rd=0 rs1∉{1,5} / rd=0 rs1∈{1,5} / rd≠0 | `JMPR`(0xB4) / `RET`(0xB3) / `CALLR`(0xB5) | — | I 型 12-bit，**imm[0] 可 1** | src0；`RTS`/`PCALL` | `[7]` |
| c.j / c.beqz / c.bnez | `JMP` / `BRCC` / `BRCC` | cond（EQ） | C 型展开为 32-bit 等价 imm | c.beqz/c.bnez src0 | `[6]` / `[5]` / `[4]` |
| c.jr / c.jalr | `RET`/`JMPR` 或 `CALLR`/`RET+CALLR` 语义（见 §F） | — | 0 | src0；`RTS`/`PCALL`；link 拆片 | `[7]` |
| 预测元数据（BHT pred/tar PC/chk_idx/jmp_mispred） | **不在 BIQ** | — | — | 由 IFU→pcfifo 创建，BJU 以 `pid`/`iid` 读；`pcfifo_bju_*`（`bju:380-383,581-583`） | — |

> 注：`p2map` 的 `is_direct` 把 `JMP/CALL` 归到 `func[6]`、`is_indirect` 把
> `RET/JMPR/CALLR` 归到 `func[7]`，与 legacy decoder 的 32-bit 表一致
> （`ct_idu_rf_pipe2_decd.v:121-141`；`p2map.v:28-64`）。

---

## D. Generator 相关事实

### D13. BIQ 在 `vendor_surgery.py` 中的现状与模板缺口

- `QueueSpec` 定义 `core/generator/vendor_surgery.py:135-168`（含 2c 的
  `IssuePortSpec/StagingPipeSpec/CreatePortSpec/DecodedFieldSpec/QueueSpec` 参数）。
  BIQ 规格 `:176-185`：
  `key="biq", prefix="biq", entries=12, width=57, width_last=56, markers=False,
  implemented=True, pass_label="Pass 2a B1"`。
  ⚠ **`width=57` 是 sibling P2X 载荷宽度，不是 legacy 82-bit 宽度**；`markers=False`
  因 BIQ 是 Pass 2a 手写后由生成器"复现"的（`vendor_surgery.py:1-22` 明确说明；
  `INTEGRATION3-CONTRACT.md §9-3` 称 58 站点字节级复现全部 BIQ 手术）。
- BIQ 走的是**专用硬编码站点函数**，没有使用 2b/2c 的通用参数化机制：
  - `_pipe_entry_sites`（`:469-545`，`assert sp.key == "biq"`；硬编码 `[56:0]`）
  - `_biq_entry_sites`（`:546-723`，硬编码 57-bit、12 entry 的 entry create/read 断言）
  - `_dp_sites`（`:724-974`，硬编码 4 个 `dp_ir_instN_p2x`、BIQ 4→2 create0/1 mux、
    `is_mux` 断言、`biq_*` 名称）
  - `_iq_sites`（`:975-1339`，硬编码 12 个 entry、单 issue 12:1 mux、bypass mux、
    `site=issue/bypass/replay` 断言及聚合）
  - `_rf_dp_sites`（`:1340-1586`，硬编码 pipe2 p2x staging、p2map/p2det 实例化、
    `UISA_P2_SWITCH` mux、`idu_iu_rf_pipe2_func/offset` wrap）
  - `_top_sites`（`:4139+`，同时含 BIQ p2x 与 AIQ/LSIQ p2b/p2c 站点）
- 对比：AIQ0/1 已用 `_aiq_iq_sites（:1587）/ _aiq_entry_sites（:1930）/
  _dp_aiq_sites（:2292）/ _rf_dp_aiq_sites（:2432）` 加共享
  `_pipe_entry_p2b_sites（:2109）/ _dp_p2b_common_sites（:2176）`；LSIQ 用
  `_lsiq_entry_sites（:2742）/ _lsiq_iq_sites（:2949）/ _lsiq_dp_sites（:3532）/
  _lsiq_rf_dp_sites（:3778）/ _lsiq_top_sites（:4021）` 与 `QueueSpec` 的
  `issue_ports/staging_pipes/create_ports/decoded_fields/bypass_source`。
  **BIQ 若在 2d 改宽度/字段/新增 create 断言，要么继续扩 BIQ 专用函数，要么把 BIQ
  迁移到通用参数化形状（风险与工作量需 2d-G 评估）。**
- 现有 sibling 资产可复用性：
  - `ct_idu_is_pipe_entry.v` 现已有 **p2x 57-bit** 与 **p2b 84-bit** 两套 sibling
    （`:84-91,163-171,210-215,840-868,943-948`），LSIQ 复用 p2b（不新增 p2c sibling，
    见 LSIQ recon D13-3 与 `P2C-B1-REPORT.md §1.1`）。**因此若 2d 把 BIQ 统一到 84-bit
    P2BX，`is_pipe_entry` 无需第三套 sibling**，可像 LSIQ 那样直接从已有的
    `is_instN_read_p2b` 取（或在 `is_dp` 新增 BIQ 的 p2b 4→2 投影）；但 BIQ 现有
    p2x chain（top/is_dp/is_biq/entry/rf_dp 全链）需要另立/替换，且需保持 `UISA_P2`
    旧构建可编译（双构建矩阵）。
  - `ct_idu_top.v` 已有 `uisa_p2b_ir0..3`（`:1955-1968,6891-6916`）与
    `uisa_p2_ir0..3`（`:1945-1952,6873-6888`）。BIQ 当前只吃 p2x；AIQ0/1 吃 p2b。
    若 2d 复用 P2BX，需要 top 新增 BIQ 的 p2b 端口/连线或用参数化站点生成。
- 生成器锚点/可复现性：BIQ 当前 `--check` 复现依赖 `markers=False` 的手写基线形状
  （`vendor_surgery.py:19-22,176-185`）；2d 新增块必须改回 `markers=True`（或
  明确保留 legacy 复现字节 + 新 `ifdef UISA_P2D/...` 块）。`--check --queue all` 的
  历史状态见 `P2C-B1-REPORT.md §1.2`（应用 P2C 后默认 all 不识别 P2C 站点，2d GEN
  需在同一入口扩展）。

### D14. 组合消费 / sibling 需复制 payload 的点（B1 类比清单）

- **RF 边界是组合消费**：BIQ entry → issue_read_data/p2x → `rf_pipe2_data`/`rf_pipe2_p2x`
  （唯一流水打拍）→ pipe2 decoder/p2map 组合输出 → switch mux → BJU 输入；BJU 在
  `idu_iu_rf_bju_gateclk_sel` 拍把输入寄存进 `ex1_pipe2_*`（`ct_iu_bju.v:571-588`）。
  因此 2d 若改 mapper/mux，必须保证 RF staging 与 legacy 同拍、同 enable，且 mux 在
  decoder 输出与 `idu_iu_rf_pipe2_*` 之间。
- 需同步复制/对齐 sibling 的路径（若宽度/内容调整，照 2a B1 notes §2）：
  1. `ct_idu_top.v` `uisa_shadow_luopN` → 载荷视图投影（`:6873-6888` 为 p2x；若改
     P2BX，可改用/扩展 `:6891-6916` 的 `uisa_p2b_irN`）；
  2. `is_pipe_entry.v` sibling（p2x or p2b）；
  3. `is_dp.v` 4 个 IR→IS shift mux（`dp.shift_muxes` 区，见 `vendor_surgery.py:842-880`）、
     pipe_entry 实例端口、4→2 BIQ create0/1 mux、gateclk 门控输出、bypass 派生；
  4. `is_biq.v` 12 entry 的 create 选择（`biq_entry_create_sel` 同条件）→ entry
     `x_create_p2x` → `x_read_p2x` → 12:1 issue mux + bypass mux；
  5. `rf_dp.v` RF staging sibling（同 `rf_pipe2_clk` / `biq_xx_issue_en`）→ mapper →
     switch mux → detector；
  6. **bypass 源规则（2a/2c 已裁）**：`dp_biq_bypass_p2x`（或 2d 新视图）必须等于
     **ungated** create0 sibling（`dp_biq_bypass_p2x = is_biq_create0_p2x`，
     `is_dp.v:5825`），而 create0/1 输出有 gateclk 门控（`:5821-5824`）——与 LSIQ
     oracle 增补 (b) 同构（`INTEGRATION4-CONTRACT.md §3`）。
  7. **无 BJU 内二次 bypass**：BJU 内全是寄存后的 EX1/EX2/EX3，无解码组合旁路；
     仅 pcfifo 读 PC/pred 与 RF→EX1 注册。

---

## E. Entry 生命周期与依赖/排序（BIQ vs LSIQ/AIQ 的验证风险）

### E15. 生命周期结构对照表

| 项目 | BIQ（本队列） | LSIQ（2c） | AIQ（2b） |
|---|---|---|---|
| entry 数 | 12（`is_biq:602`） | 12 | 8 |
| create 口 | 双 create0/1（`:788-864`） | 双 create0/1，`create1 sel0→x` | 双 create0/1 |
| slot 分配 | 内部优先级 0→11 / 11→0（`:694-778`） | 同左 | 外部 sel 4→2 |
| issue 口 | **单口**（pipe2，`is_biq:1353,1438-1482`） | 双口（pipe3/pipe4） | 单口（pipe0/1 各队） |
| 仲裁 | 全局 12 entry agevec 最老（`:1370-1409`） | 类型内 agevec（load / store+bar） | 队列内 agevec |
| pop | **单弹** `ctrl_biq_rf_pop_vld`（rf_ctrl:1349），`dp_biq_rf_lch_entry` 选 entry | LSU `pop0/1_vld + pop_entry` 可双弹 | 单弹 `ctrl_aiqX_rf_pop_vld` |
| frz_clr | 仅 launch-fail：`ctrl_biq_rf_lch_fail_vld & lch_entry`（`:1760-1790`） | pipe3/4 lch_fail + `lsu_idu_wakeup` + entry 内 `lsu_frz_clr` | lch_fail |
| 子状态机/sticky | **无**（无 LSU subsys / spec_fail / bkpt / unalign / already_da） | 有 8 子状态 + sticky | 无 |
| bypass | create0-only，空队且源 ready；bypass 建 entry frz=1（`:875-887`） | create0-only，按 load/store 分派两 pipe | create0-only |
| flush 域 | vld 由 `rtu_idu_flush_fe/is` 清；**计数器另由 `rtu_yy_xx_flush` 清**（`:592-594`） | vld fe/is；计数器 yy_xx_flush（2c 增补 a） | vld fe/is；计数器模板未含 yy_xx?（2b 先例） |
| RF staging | 单 `rf_pipe2_data` + `rf_pipe2_p2x`（`rf_dp:3057-3081`） | 双 pipe3/pipe4 + p2c | 单 pipe0/pipe1 + p2b |
| replay 代理 | `frz_clr \|\| (vld && !vld_with_frz)`，issue 时出现于 `uisa_p2pair_replay_count`（`is_biq:1606-1650`） | 同型 + lsu_frz_clr/wakeup/bar 分计（2c 修复） | 同型 |

**关键差异：BIQ 比 LSIQ 简单（无 LSU 子状态、无双 issue、无 dst_preg），但共享
"双 create + 单 issue + bypass + 两 flush 域"骨架；2c 的配对/计数/断言机器有大量可
直接镜像，且 2a 已经证明过一遍。**

### E16. 分支与 RTU/flush/预测的排序交互（风险清单）

1. **mispredict/cancel 与 BIQ 清空是不同拍/不同域**：
   - BIQ entry vld 靠 `rtu_idu_flush_fe/is` 清（`is_biq:323-324`；`entry:323-324`），
     counter 另由 `rtu_yy_xx_flush` 清（`:592-594`）。
   - BJU 流水本身在 `rtu_yy_xx_flush` 清 ex1/ex2/ex3（`ct_iu_bju.v:540-542,804,826,
     888-890,1054-1055`）；mispredict 产生 `bju_chgflw_vld = bju_mispred &&
     !rtu_iu_flush_chgflw_mask && bju_older_inst_vld`（`:762-764`），经 EX2 发
     `iu_yy_xx_cancel`（`:1003`）与 `iu_ifu_chgflw_vld/pc`（`:1008-1013`）。
   - **验证风险**：launch-fail 与 flush 之间 `ctrl_biq_rf_pop_vld` 可能误弹（RTL 注释
     `:592`）；2d 断言/计数器需区分 `flush_fe/is` 与 `yy_xx_flush`，不要仅按 2b 模板。
   - `bju_older_inst_vld = ex1_pipe2_inst_vld && ex1_pipe2_iid_oldest`（`:752-753`），
     `ex1_pipe2_iid_oldest` 来自 `bju_rf_iid_oldest`/`ct_rtu_compare_iid`（`:495-506,
     585`）——分支只允许最老 IID 触发 change-flow；2d 若动载荷传输必须保持 `iid` 等
     级联字段不动（iid 不属 canonical 载荷，禁止放进/替换）。
2. **双向多源依赖**：BIQ 的 src0/src1 就绪依赖 `ct_idu_dep_reg_entry` 监视：
   - ALU pipe0/pipe1 forward 结果 `ctrl_biq_rf_pipe0/1_alu_reg_fwd_vld`（`is_biq:44-45,
     1356-1369`；top `ct_idu_top.v:1688-1689` 由 `rf_ctrl:1046,1082` 从
     `rf_pipe0/1_alu_reg_fwd_vld` 派生）；
   - LSU pipe3 load（`ag/dc/wb pipe3`）、pipe6/7 vfpu mfvr（entry 端口 `:36-49`）；
   - BIO 需要等待这些写回/前递，故 branch launch-fail 只可能来自 RF 的
     `dp_ctrl_rf_pipe2_src_no_rdy`（`rf_dp:3219-3220,3242-3243`）→ `rf_ctrl:1287` →
     `is_biq:1760-1790`。
   - 与 LSIQ 不同：BIQ **没有** `ctrl_rf_pipe2_other_lch_fail` 的共享端口逻辑
     （`rf_ctrl:1287` 直接 `= dp_ctrl_rf_pipe2_src_no_rdy`，而 pipe3/4/5/6/7 有
     `|| ctrl_rf_pipeX_other_lch_fail` `:1293-1298` 区）；因此 BIQ replay 源较单一，
     但 2d 若增 replay 证据仍需覆盖 `lch_fail` 与 source-ready 路径。
3. **dispatch 多分支同拍**：IR 最多 4 slot 中可有 3 个 BJU（`ctrl_ir_pre_dis_3_biq_inst`
   `ct_idu_ir_ctrl.v:1459-1463` 触发 `type_stall_pipedown2` `:1490`），但 BIQ 只有 2 个
   create 口，故同拍最多 2 个分支入队；`create1` sel 来自 3 种非 0 映射
   （`ir_ctrl:1921-1935`）。**验证风险**：混合分支形式同拍 inst0..3 的 slot-mux 交换
   陷阱（`pass2-plan.md §6 S1`）；旁路 + 队列创建同拍；`biq_ctrl_full/1_left` 预测与
   实际 pop/create 双计数（`is_biq:615-645`；`is_ctrl:1675-1677,1690-1697`）。
4. **12 entry 容量与填充压力**：>12 条依赖分支会填满 BIQ、触发 `ctrl_is_iq_full`/
   dispatch stall；`p2a_biq_fill` 即针对此（§H）。**验证风险**：满队/回放/旁路的
   计数与 agevec 更新须在 2d 构建下不回归；`biq_entry_cnt` 的 yy_xx_flush 清零必须
   纳入断言（2c oracle 增补 (a) 的 BIQ 等价物）。
5. **预测对齐是跨模块不变量**：pcfifo 用 `pid`（5-bit，IS 分配）与 `iid` 对齐分支；
   BJU 从 pcfifo 取 `pc/pred/chk_idx/jmp_mispred`（`bju:380-383,581-583`），并在 EX2/
   EX3 把结果写回 pcfifo（`:975-990,1112+`）。BIQ 载荷变化**不得扰动 `pid/iid/length/
   pcall/rts`** 的拍级对齐；否则预测/返回栈/RAS 行为变，而 p2det 只看 func/offset
   会漏检——这是 2d 若扩 canonical 字段必须新增专项验证的原因（§2d 风险表）。

---

## F. 宽度与 canonical 编码评估

### F1. 现有三套视图对照

| 视图 | 宽度 | 位图（LSB-first） | 来源 |
|---|---:|---|---|
| BIQ legacy entry | 82 | `{VL[7:0],VSEW[2:0],VLMUL[1:0],PCALL,RTS,PID[4:0],LENGTH,SRC1_LSU_MATCH,SRC1_DATA/PREG[6:0],SRC1_WB,SRC1_RDY,SRC0_LSU_MATCH,SRC0_DATA/PREG[6:0],SRC0_WB,SRC0_RDY,SRC1_VLD,SRC0_VLD,IID[6:0],OPCODE[31:0]}` | `ct_idu_is_biq_entry.v:239-261`；`is_dp.v:1716-1738` |
| Pass 2a P2X sibling | **57** | `op_class[4:0] \| function_id[12:5] \| attributes[24:13] \| imm[56:25]` | `uisa_defs.v:346-362`；`uisa_spec.py:283-298`；`INTEGRATION2-CONTRACT.md §1` |
| Pass 2b/2c P2BX（84） | **84** | `op_class[4:0] \| function_id[12:5] \| ext_func[28:13] \| operand_size[32:29] \| result_mode[36:33] \| imm[68:37] \| imm_kind[70:69] \| pc_src[71] \| attributes[83:72]` | `uisa_defs.v:364-408`；`uisa_spec.py:300-...`；`INTEGRATION3-CONTRACT.md §2` |

注意：P2X 的 4 个字段**全部**在 P2X 视图中语义等价地存在于 P2BX，但**位段位置不同**
（P2BX 的 `attributes` 在 `[83:72]`、`imm` 在 `[68:37]`，P2X 分别在 `[24:13]`/`[56:25]`）；
所以"统一到 P2BX"不是简单加前缀/零填充，而是重投影字段并改 `p2map` 的宏切片（`P2X_*` →
`P2B_*`），同时改 E2 门控条件/回归向量。P2BX 比 P2X 多出的字段（ext_func/operand_size/
result_mode/imm_kind/pc_src）对分支而言：adapter 已填 `operand_size=B64`、`result_mode=NONE`、
`pc_src=1`（`golden_rv64.py:760-829` 的 BRANCH 分支；`_imm` 会设 `imm_kind=INLINE`），
但 `p2map` 目前**不消费**它们（只用 `op_class`、`function_id`、`attributes[低4]`、`imm[20:0]`）。

### F2. 哪些字段有 canonical 槽、哪些没有（2d 契约必须裁决的诚实边界）

**已可进 canonical（P2X 现有 57 bit / P2BX 84 bit 都覆盖）**：

- `op_class=BRANCH`、`function_id`（BRCC/JMP/CALL/RET/JMPR/CALLR）、`attributes[3:0]=cond`、
  `imm[31:0]=分支偏移（canonical 符号扩展后的语义值）`。P2BX 额外可携带且 adapter 已填：
  `pc_src=1`（可用于校验/未来 PC 路由）、`operand_size/result_mode/imm_kind`（可作为
  `type_viol` 约束或规范化字段；目前 BJU/mapper 都不消费）。
- 现有 `p2map` 语义 = **mapper ∘ P2X ⊆ P2BX**；结论：**分支解码控制面（func/offset）
  无任何 84-bit 无法表达的需求**（同 2c §2.3 的 LSIQ 结论形态）。

**没有 canonical 槽的字段（No-Canonical-Home 清单）**：

1. **`PCALL`（1 bit）与 `RTS`（1 bit）**：IR-decoder flags（`ct_idu_ir_decd.v:445-465,189-190`），
   不属于 P2BX 任何字段。语义上 `RTS` 部分可由 `function_id∈{RET}` 推导（但 c.jr/ j
   `RET` 与 `JMPR` 的 rd/rs1 规则在 adapter 已分叉；见 golden：`rs1∈{1,5},rd=0 → RET`），
   `PCALL` 可由 `CALL`/`CALLR` 推导；**但 c.jalr x5 同时是 return+call**（`decd_return`
   与 `decd_sub_call` 都对 `c.jalr x5` 成立），canonical 单值 `function_id` 无法同时
   表达"pop+push"，且 BJU 用 `RTS` 抑制 return 的 jmp_mispred（`:744-745`）、用 `PCALL`
   驱动 pcfifo push（`:940-941`）。**必须裁决**：增加 canonical attribute bit（如
   RAS_POP/RAS_PUSH）vs 保留 legacy 侧带位 vs 从 `function_id + 源/目的寄存器号`
   推导（后者 P2BX 无寄存器号字段，不可行）。另：LINK_JMP 片（`ROLE_LINK_JMP`）在
   golden 中仅清 `dst_vld`（`golden_rv64.py:770,795,2294-2302`），P2X/P2BX 均不含
   dst，故 LINK_JMP 不影响 P2X/P2BX 内容；但 2d 若把 "link 跳转" 信息入 canonical，
   需先决定是否需要新槽（当前无需，BJU 不消费）。
2. **`LENGTH`（1 bit）**：指令字节长度（压缩 vs 32-bit；ID `ct_idu_id_decd.v:400`）。
   P2BX 无 inst_len（`macro_t.inst_len=5` 在 macro 层，不在 uop 执行载荷）。BJU 用它
   算 untaken 目标 +2/+4（`ct_iu_bju.v:680-681`）；c.jalr 拆片时 link 长度取原 c.jalr
   而非 jmp 片（`:678-679`），**不能仅从当前片 op_class/function_id**推断。需要新增
   canonical 位（候选 attributes 剩余位或独立 attr）或保留 BIQ 侧带；两案均需 oracle。
3. **`PID`（5 bit）**：pcfifo 预测表索引，**IS 运行时分配**（`is_dp:5713-5735,5885`），
   不是 ID/IR 译码产物，不属 canonical decode payload；无 canonical 槽且**不应**放入
   decode 载荷（否则会破坏"载荷与 opcode 同生命周期"纯数据原则，且 IS 侧才产生）。
   建议保留 legacy 侧带/或未来 macro_t/pcfifo context。
4. **`IID`（7 bit）**：ROB/年龄元数据（IS 分配），同 PID，无 canonical 槽。
5. **`SRC0/1_VLD`、`SRC0/1_PREG`、`SRC0/1_WB`、`SRC0/1_RDY`、`SRC0/1_LSU_MATCH`**
   （共 1+1+1+7+1+1+1+1+7+1+1=22 bit）：rename/依赖/前递字段，非译码载荷。P2BX 也
   **不含**寄存器操作数（`uisa_spec.py` 的 P2BX 是裁剪执行视图）；这些必须留在 legacy
   entry（除非未来 physical_uop 把 rename 字段独立承载，超出本 pass）。
6. **`VL[7:0]`、`VSEW[2:0]`、`VLMUL[1:0]`**（13 bit）：向量配置侧带；BJU 只用于 IFU
   change-flow 上下文传递（`ct_iu_bju.v:989-993`），分支本身不解码向量。P2BX 无这些
   字段（P2BX 的 `operand_size` 是标量宽度），不可能从 BRANCH canonical 推导。建议
   保留 legacy 侧带（且明确"非载荷、不得由 mapper 生成"）；若 2d 考虑从 BIQ 移除，
   必须证明 change-flow 场景不丢上下文（不建议，UX 变化大）。
7. **`OPCODE[31:0]`**：2a 后仅存 legacy decoder 输入 + detector 覆盖分类（`rf_dp:3168,
   3204`），**无 BJU/执行消费者**；它是"待退役残留"，不是 canonical 缺口。删除它 =
   删除/停用 legacy pipe2 decoder 与 p2det 的 `legacy_opcode` 分类（需替代 form 覆盖
   证据），按 `pass2-plan.md §1 明确不做`与全局退出标准由 oracle 定时机。

**结论（宽度评估）**：当前 BIQ 有效载荷宽度 = legacy 82 bit / canonical sibling 57 bit；
**84-bit P2BX 可无损承载全部现有分支解码控制语义（func/offset/type_viol/cond）**，
但不会新增分支专属预测/PC/侧带字段——那些本来就在 BIQ 之外的 pcfifo/IS/IFU，或
legacy 侧带。若 2d 只做"P2X→P2BX 统一 + opcode 读取面收口"，无需改变 BJU 接口；
若 2d 要把 `PCALL/RTS/LENGTH` 也 canonical 化，则需要在 P2BX 现有 12-bit attributes 中
分配新位（见 P2CX 已占 `[10]/[11]`、`[4-9]` 各语义；剩余可用位需查 `uisa_spec.py ATTR_BITS`），
或新开 P2D 视图——这是一个 oracle 级编码空间裁决，不应由 recon 擅自决定。

---

## G. Pipe0 / Pipe2 RF-decoder opcode 穿透（回答 Q6 的正确版本）

- **Pipe2（BIQ 实际对应，分支管）**：
  - 解码器 `ct_idu_rf_pipe2_decd.v` 唯一输入 `pipe2_decd_opcode`（`:25,47`），输出
    `func[7:0]`/`offset[20:0]`/`src1_imm=0`；无 `expt_vld`、无 cp0、无 dst_preg、无
    exception 覆盖（`semantics §3`，`ct_idu_rf_pipe2_decd.v:17-28`）。
  - Pass 2a `UISA_P2_SWITCH` 后功能路径的 `func/offset` 已完全由 `rf_pipe2_p2x` →
    `ct_idu_uop_p2map` 提供（`rf_dp:3175-3189,3260-3271`）；自包含性（S5，tie-off/
    randomize legacy opcode 输出不变）已在 2a B2 证明（`INTEGRATION2-CONTRACT.md §6
    S5`、`INTEGRATION2-B2-NOTES.md`）。
  - 残余 opcode 依赖面仅剩：legacy decoder 实例（default/parallel 功能，switch 参照）、
    p2det `legacy_opcode` 形状分类（验证用）、BIQ entry `opcode` 存储（数据搬运）。
    **执行/架构层无 opcode 穿透。**
- **Pipe0（`ct_idu_rf_pipe0_decd.v`，AIQ0/IU ALU 管）**：不是分支管；Pass 2b 已完成
  `p0map/p0det` cutover（`INTEGRATION3-CONTRACT.md §0/§11`，`p0map.v/p0det.v` 已落地）。
  其 opcode 穿透残留不在 RF decoder 输出面，而在 `ct_iu_special`/`ct_cp0_iui` 的
  vset 配置字段与 mtval 原始指令（`INTEGRATION3-CONTRACT.md §8`），与 BIQ 无关。
- 因此若 2d 的目标表述为"消除 pipe0/分支管 RF decoder 的 opcode 穿透"：**pipe2 已完
  成（2a），pipe0 已完成（2b）；剩余工作只有 opcode 字段/legacy decoder/p2det 的
  终态退役与 sideband canonical 化**，不是重新做一次 decode-face cutover。

---

## H. 矩阵 / 测试覆盖评估（供 2d B1/B3 证据规划）

1. **Floor / baseline**：
   - Floor 7 case：`csr, MMU, ISA_FP, ISA_AMO, ISA_BARRIER, ISA_THEAD, cache_op`
     （`ci/floor/FLOOR.md` 汇总；`ci/floor/run_floor.sh:7,72`）；不含专门分支压力用例。
   - Baseline 2 case：`hello_world, ISA_IMAC`（`ci/baseline/run_baseline.sh:6,207`）；
     ISA_IMAC 含常用控制流但非分支全覆盖。
   - `coremark` 存在于 `smart_run/tests/cases/coremark`，但 baseline/floor 文档明示
     未纳入 signoff（`ci/baseline/BASELINE.md:191-196`），2d 若需真实 workload 分支
     压力可评估纳入但需工具链/时间预算评估。
2. **Pass 2a 专用分支用例（2d 直接复用/扩展）**：
   - `smart_run/tests/cases/p2a_branch_matrix/p2a_branch_matrix.s`（1011 行，
     6 条件 × 边界值 + taken/untaken）；`p2a_branch_compress`（272 行，c.j/c.beqz/
     c.bnez/c.jr/c.jalr）；`p2a_branch_linksplit`（329 行，jal/jalr/link split）；
     `p2a_biq_fill`（182 行，>12 依赖分支填 BIQ + freeze/replay/bypass）。
   - 门控：`ci/p2a/run_p2a.sh:65-105`（form 覆盖 mask：matrix 0x3f、compress 0x1f00、
     linksplit 0x20c0、biq_fill 0x73f；biq_fill path mask 0x6 = queue-entry+replay，
     且允许用 B1 `site=bypass/entry/issue/freeze` errors=0 + `site=replay count>0` 满足
     path gate，见 `run_p2a.sh:740-760` 区）。`ci/p2a/run_signoff.sh:22,26` 已把这四个
     用例列入 signoff。
   - 已有 P2A B2 穷举证据可复用：`core/tb/tb_p2map_exhaustive.v` /
     `run_p2map_exhaustive.sh`（1,581,516 向量，`INTEGRATION2-B2-NOTES.md §1`）；
     `core/tb/run_p2mutation.sh`（106 cases，§6）。若 2d 只做 P2BX 重投影，
     这些 harness 可改宏/端口后直接复用（类似 2c 对 2a 穷举的继承）。
3. **覆盖缺口（2d 若扩展需补）**：
   - 定向 **mispredict / flush `rtu_yy_xx_flush` 后立即分支**（2a pass2-plan S1 有要求，
     现有 `p2a_branch_matrix` 未必显式造 mispredict 交替流）；
   - `PCALL/RTS` 边角（c.jalr x5 双标志、c.jr x1/x5、jalr x1/x5 rd≠rs1、link split）
     的专项/真值表（若 2d canonical 化这些 flags）；
   - `LENGTH`（压缩/32-bit/拆片 c.jalr link 长度）专项；
   - dual branch create 同拍（IR 4 slot 多 BJU + slot-mux 交换）与 1-left/full 边角
     （对应 A2 边角 Q9）；
   - BIQ entry freeze/replay 在 launch-fail（依赖 pipe0/1 ALU 前递 & pipe3 load &
     pipe6/7）下的覆盖计数；
   - pcfifo/coremark 类真实分支 workload（可选）。
4. **构建矩阵建议（沿用 2a/2b/2c 先例）**：default（无 define，净表 token 逐位一致）、
   shadow、p2parallel/p2switch（既有，不可回归）、若新开 2d 则 `UISA_P2D`(parallel) +
   `UISA_P2D_SWITCH`（与 `UISA_P2/P2B/P2C` 正交组合至少覆盖 2a+2d、2a+2b+2c+2d），
   以及三向 tracecmp（legacy/parallel/switch）在 4 个分支用例上比较 retire 流。

---

## 契约冻结输入表（供未来 2d 契约 §1/§3/§1.1 填表）

| 空白项 | RTL 事实（file:line） |
|---|---|
| 队列本质/目标 pipe | **非 pipe0**；BIQ→pipe2/BJU：`is_biq` outputs → `rf_dp:3057-3067`，`rf_pipe2_clk_en=biq_xx_gateclk_issue_en` (`:3032`)，`idu_iu_rf_bju_sel=ctrl_rf_pipe2_pipedown_vld` (`rf_ctrl:1436-1437`)，BJU 端口 `ct_iu_bju.v:109-120` |
| entry 数 | **12**（`ct_idu_is_biq.v:602`；12 实例 `:1802..2517`） |
| entry 宽度 | legacy **82 bit**（`is_biq:548`；entry `:239`）；sibling **57 bit P2X**（`uisa_defs.v:346-362`；entry `:114-116,128-130`） |
| 文件名 | `ct_idu_is_biq.v`、`ct_idu_is_biq_entry.v`；共享 `ct_idu_is_dp.v`、`ct_idu_is_pipe_entry.v`、`ct_idu_rf_dp.v`、`ct_idu_rf_ctrl.v`、`ct_idu_top.v` |
| create 端口结构 | 单队列双 create0/1（en/dp_en/gateclk_en `is_biq:34-39`；使能 `is_ctrl:1431-1444`）；内部优先级 create0 0→11 / create1 11→0（`is_biq:694-778`）；`create_sel` 极性分段（`:861-864`）；4→2 select `is_dp:5694-5780`；**create1 sel==0→inst0 合法**（`:5758-5760`，区别于 LSIQ）；盲区：create1 仅 `!full` 门控、`create1_in` 未排除 `create0_in`（`:737-778,847-864`）→ §2d Q9 |
| issue 仲裁 | **单口**（pipe2），12 entry 全局 agevec 最老就绪（`is_biq:1340-1421`）；单 12:1 mux（`:1438-1475`）+ bypass mux（`:1479-1482`）；无类型过滤/无双发 |
| RF staging | `rf_pipe2_data[81:0]`（`rf_dp:1055,3057-3067`）+ `rf_pipe2_p2x[56:0]`（`:1057,3075-3081`）；同一 `rf_pipe2_clk`/`biq_xx_issue_en`；无独立 RF 输出寄存器 |
| valid strobe（detector） | `ctrl_rf_pipe2_inst_vld`（`rf_ctrl:905-912`，来自 `biq_xx_issue_en`，flush fe/is 清）；launch-fail `ctrl_biq_rf_lch_fail_vld`（`:1330-1331`）；pipedown/pop `ctrl_biq_rf_pop_vld = ctrl_rf_pipe2_pipedown_vld`（`:1310-1311,1349`） |
| 载荷/投影 | entry 布局见 `entry:239-261`；is_dp 投影 `:5874-5914`；bypass 派生 `:5916-...`（SRC*_LSU_MATCH=0）；p2x sibling chain `top:6873-6888`→`is_pipe_entry.v:840-851`→`is_dp:5799-5825`→`is_biq:1199-1308,1498-1523`→`rf_dp:3075-3081`→`p2map:3177-3183`→switch mux `:3185-3189`→`p2det:3192-3208` |
| bypass | create0-only；条件 `is_biq:652-668,679-707,784-807`；空队且源 ready；bypass entry create_frz=1（`:875-887`）；`dp_biq_bypass_p2x = is_biq_create0_p2x`（ungated，`is_dp:5825`）；bypass 时 `biq_dp_issue_entry=create0_in`（`:1424-1426`） |
| freeze / replay / flush | vld flush_fe/is + pop（`entry:318-331`）；frz create/issue/frz_clr（`:337-349`）；`frz_clr` 仅 launch-fail（`is_biq:1760-1790`）；计数器另受 `rtu_yy_xx_flush` 清（`:592-594`）；无 LSU 子状态；baseline 2a replay 代理 `is_biq:1606-1650` |
| dst_preg 元数据路径 | **BIQ 无 dst_preg / 无 dst 字段**；link 写回走 split piece0 伪 AUIPC→pipe0（`ct_idu_id_split_short.v:313-350`，`semantics §7.3`） |
| 分支侧带字段 | `PCALL,RTS` IR-decoder flags（`ir_decd:445-465,189-190`）；`PID` IS 分配（`is_dp:5713-5735,5885`）；`IID` IS 分配；`LENGTH` ID length（`id_decd:400`）；`VL/VSEW/VLMUL` 向量上下文侧带（BJU 仅送 IFU `bju:989-993`）；预测/PC 在 pcfifo，不在 BIQ（`bju:380-383,581-583`） |
| 外部依赖/确认 | BJU 无 opcode/mtval 端口（`bju:109-120`）；残余 opcode 仅 legacy decoder（`rf_dp:3168`）+ p2det `legacy_opcode`（`:3204`）+ entry 存储（`entry:386,428`） |
| 生成器现状 | `QueueSpec biq width=57 markers=False`（`vendor_surgery.py:176-185`）；专用函数 `:469/546/724/975/1340` 硬编码 57-bit/12-entry/单 issue；未用 2c 参数化机制；`is_pipe_entry` 已有 p2x57+p2b84 两套 sibling（`ct_idu_is_pipe_entry.v:84-91,163-171,210-215,840-868,943-948`），可复用 p2b 勿新增第三套 |

---

## 2d 可行性评估

### 可整体复用 2c（及 2a/2b）机器

1. **Recon 模板与契约文体**：本文件 + LSIQ recon/METHOD；2c 的"事实源 file:line + oracle
   问题清单 + lane 划分 + 风险表"结构直接沿用（2a 已有 `INTEGRATION2-CONTRACT.md` 与
   BIQ 站点基线，2d 若只是扩 BIQ 可复用其 §1/§4/§5/§7 编号）。
2. **84-bit P2BX canonical 视图**：分支所需 `op_class/function_id/attributes[3:0]/imm`
   已全部存在于 P2BX；adapter/golden 已为 BRANCH 填 `pc_src=1`、`operand_size=B64`、
   `result_mode=NONE`（`golden_rv64.py:760-829`）；**无需新增宽度/新视图即可表达现有
   func/offset 控制面**（与 2c §2.3 同结论形态）。
3. **传输链骨架**：BIQ 的双 create、单 issue、bypass、agevec、entry vld/frz、两 flush
   域、RF staging、组合 decoder 边界均与 2a/2c 同构；pairing 断言（is_mux/entry/
   bypass/issue/freeze/replay）、FINAL 聚合格式、DO-NOT-EDIT/`--check`/幂等、默认
   净表 token 一致、4 态 `!==`/X 检查、mutation 方法论全部可直接镜像；LSIQ 的
   `QueueSpec` 扩展（issue_ports/staging_pipes/create_ports/decoded_fields/bypass_source）
   与 2c GEN/B1 报告可作实现蓝本。
4. **验证设施**：`ci/p2a/run_p2a.sh`/`run_signoff.sh` 的构建矩阵与分支用例门控、4 个
   p2a 用例、p2map 穷举 1.58M 向量 harness 与 106-case mutation 套件、tracecmp 工具可
   直接复用/扩展；`is_pipe_entry`/`top` 已有 p2b 84-bit 投影可省去新增 sibling。
5. **已冻结的 BIQ 先例**：2a 的 `UISA_P2`/`UISA_P2_SWITCH` 定义、bypass=ungated
   create0 规则、`p2det` form_cov/path_cov 裁决、accepted-divergence（压缩别名过匹配）
   表、replay proxy 语义可直接引用。

### 需要新裁决（oracle-worthy questions）

1. **Q1（范围/命名）**：确认 2d 的本意。若按 `pass2-plan.md:4-7` 是 VIQ pipe6+7，则
   BIQ 不在 2d；若坚持"BIQ 2d"，请确认目标为 **BIQ 二阶段**（P2X→P2BX 统一 / 侧带
   canonical 化 / opcode 退役），而 **不是** pipe0（pipe0 已 2b 完成；BIQ=pipe2）。
2. **Q2（视图统一）**：是否把 BIQ sibling 从 **57-bit P2X** 升级为 **84-bit P2BX**
   （复用 `uisa_p2b_ir*`/`is_instN_read_p2b`，改 `p2map` 宏切片）还是保留 P2X 独立视图？
   两案都需保持 `UISA_P2` 旧构建向后兼容或明确双视图废弃策略；FF 成本
   27bit×(12 entry + bypass + RF + pipe_entry 4 slot) 需评估。
3. **Q3（侧带归属）**：`PCALL/RTS/LENGTH/PID/IID/VL/VSEW/VLMUL/SRC*` 哪些进 canonical
   （若进，新增 `attributes` 位/新 P2D 视图？注意 P2CX 已用 attributes 的已知位）、
   哪些明确保留 legacy 侧带、哪些移出 BIQ（如 PID/IID 本属 IS/rename）？
   **特别裁决 c.jalr x5 同时 `RTS=1 && PCALL=1`** 的 canonical 表达（单值 function_id
   不足）；以及 c.jalr link split 的 `LENGTH` 取值（原 c.jalr 长度 vs jmp 片长度）。
4. **Q4（opcode/legacy 退役时机）**：BIQ `opcode[31:0]` 在 switch 下只喂 legacy decoder
   + p2det 分类。是否 2d 删除/停用该字段？若删，`p2det.legacy_opcode` 的 form_cov
   分类如何替代（改用 canonical `function_id`/cond 或保留独立 sideband opcode 仅验证）？
   legacy pipe2 decoder 是否随之退役？与 `pass2-plan.md:14` "本 pass 不删"及 Pass 2
   全局退出标准如何对齐（2d 还是最后收口 pass）？
5. **Q5（mapper 契约扩展）**：若改用 P2BX，`p2map` 是否只消费 `op_class/function_id/
   attributes/imm`（现有 2a 语义），还是额外校验 `pc_src/imm_kind/operand_size/
   result_mode/ext_func` 并扩充 `type_viol` 条件？`offset` 是否仍恒等 `imm[20:0]`
   （21-bit），还是为 m68k/远分支扩展 BJU offset 宽度（`pass2-plan.md:39` 保留全宽
   imm 但 BJU 现阶段只用 21/12 bit）？
6. **Q6（预测/pcfifo 接口冻结）**：确认 BHT/RAS/pcfifo 预测元数据继续留在 IFU→pcfifo，
   不加入 BIQ 载荷；PI/pid 对齐与 pcfifo create/read 协议不变。2d 是否允许改动 BIQ
   之外的 `ct_iu_bju_pcfifo`（若 sideband 迁移）？建议禁止，明确 2d 只动 IDU 载荷传输面。
7. **Q7（replay 证据闭合）**：BIQ 的 replay 只有 launch-fail frz_clr + frozen proxy；
   无 LSIQ 的 LSU 子状态/ wakeup。是否需要像 2c §6 末那样要求 entry 导出 `lch_fail`/
   source-not-ready 分计并冻结覆盖计数，还是接受 2a 代理并避免"假绿"论证？
8. **Q8（flush/mispredict 断言）**：是否在 2d B1 把 `rtu_yy_xx_flush` 与 `rtu_idu_flush_fe/is`
   双域纳入配对/清空断言（2c oracle 增补 (a) 的 BIQ 版）？是否需新增 mispredict/cancel
   交互专用断言（flush 后 1 拍内旧 entry 误 pop/issue 不得发生）？
9. **Q9（双 create 1-left 边角）**：BIQ `create1` 仅 `!biq_ctrl_full` 门控、`create1_in`
   未排除 `create0_in`、`biq_ctrl_full_updt`/`1_left_updt` 在 count==11 + dual create
   无显式分支（`is_ctrl:1431-1444`；`is_biq:615-645,737-778,847-864`）。请 oracle 裁定
   上游是否结构不可达；若不可达记录为不变式，若可达需修复（或 B1 加断言并见证）。
10. **Q10（dual-branch create / slot-mux 断言）**：BIQ 最多 2 create/拍（IR 4 slot 最多
    3 BJU 触发 type stall `ir_ctrl:1459-1463,1490`），`create1` sel∈{1,2,3}；2d 是否要求
    与 2c "双 create 同拍" 等价的定向场景与断言（注意 BIQ create1 sel==0→inst0 与 LSIQ
    不同，生成器/断言必须按 BIQ 实况）？

### 建议 2d lane 结构（若 oracle 确认 BIQ 为 2d 对象）

- **R lane（本文件）**：BIQ 传输/侧带/编码/矩阵 recon ✅。
- **2d-A canonical/scope lane**：裁决并冻结（a）BIQ 视图 P2X 保留 or P2BX 统一/新视图，
  （b）`PCALL/RTS/LENGTH` 是否/如何入 canonical（attributes 位分配或新视图），
  （c）PID/IID/SRC*/VL 侧带保留规则，并交付 uisa_spec/golden/adapter 变更 + 编码表。
- **2d-G GEN 可行性/实施 lane**：评估把 BIQ 专用 `_biq*/_iq/_dp/_rf_dp/_top` 站点转为
  参数化（或扩展现有 QueueSpec 能力）以支持新宽度/视图；核验全部 BIQ 锚点（12 entry、
  双 create 极性、create1 sel 映射、bypass=ungated create0、12:1 mux）、`--check`
  幂等、与 `UISA_P2/P2B/P2C` 组合构建；必要时一并处置 A2/Q9 边角。
- **B1 结构 lane**：按冻结视图更新 BIQ 传输链（top/is_dp/is_pipe_entry/is_biq/entry/
  rf_dp）+ pairing 断言（is_mux/entry/bypass/issue/freeze/replay，含双 create 同拍、
  1-left 边角、双 flush 域、bypass ungated）与配对证据；默认净表 token 一致。
- **B2 译码面 lane**：更新 `p2map`（P2BX 宏/新增 sideband mapper 若需要）+ `p2det`
  （含 `legacy_opcode` 替代覆盖分类方案）+ 复用/扩展 1.58M 穷举（B/JAL/JALR/压缩/
  LINK_JMP/JALR bit0/非法）+ mutation + mapper-universe fuzz + 4 态 X 检查。
- **B3 验证 lane**：p2a 四分支用例 + 新增定向（mispredict/flush/yy_xx、c.jalr 双 flag、
  LENGTH/link split、dual create/slot-mux、launch-fail replay）+ 全构建矩阵 + 三向
  tracecmp + signoff 报告。
- 依赖：R ✅ → 2d-A（parallel 与 2d-G）→ oracle 契约冻结 → GEN 实施 → B1/B2 并行 → B3。

### 风险登记表

| 风险 | 级别 | 说明/缓解 |
|---|---|---|
| **前提错位**：任务写 "BIQ pipe0" / "2d BIQ" 与 plan 的 VIQ 2d 不一致 | 高 | 本文件已标注；契约冻结前必须由 oracle/编排明确对象，否则 lane 会白做或改错队列 |
| 2a 已 signoff 的 BIQ 被"重做"引入回归 | 高 | 保持 UISA_P2 构建与 4 个 p2a 用例/1.58M 穷举回归；双构建矩阵（2d 与 2a 正交） |
| P2X→P2BX 位段不同导致重投影错位 | 中高 | 单一事实源 uisa_spec + 宏切片；字段级比对 + 4 态 X + 穷举/mutation |
| 侧带 canonical 化破坏 pcfifo/RAS/预测对齐 | 高 | PID/IID/LENGTH/PCALL/RTS/VL 明确不入改动或需新编码与专项用例；tracecmp+架构自检 |
| c.jalr 双 flag / LENGTH 语义单值不可推 | 中高 | 列入 Q3；若入 canonical 需新属性位/新视图并由 oracle 冻结 |
| BIQ create 1-left / dual-create 边角 | 中高 | Q9 裁定；若可达需修 RTL/断言并加定向用例 |
| 生成器 BIQ 专用硬编码/`markers=False` | 中 | 2d-G 先可行性；参数化迁移或扩专用函数；`--check` 幂等+anchor 唯一性硬门 |
| 删 opcode 后 p2det form_cov 无分类源 | 中 | Q4 先裁；可保留验证专用 sideband 或改 canonical 分类；B3 覆盖证据重做 |
| flush/mispredict 双域时序误判 | 中 | 两 flush 域断言 + 定向 mispredict/flush 用例 + 保留 `yy_xx` 清零验证 |
| 工量误判（按 LSIQ 双口/多类型复杂度估） | 低-中 | BIQ 实际更简单（单 issue、无 LSU 子状态、无 dst_preg），但双 create 与侧带多，勿照搬 LSIQ 的双口/SC 复杂度 |

---

*本 recon 未改动任何 RTL/契约/生成器；仅写本文件。*
