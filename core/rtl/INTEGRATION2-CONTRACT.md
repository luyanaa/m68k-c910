# Pass 2a 接口冻结契约 — pipe2/BJU cutover

> 冻结时间：2026-12-29。上位文档：`doc/arch/pass2-plan.md` v1.0（oracle 裁决版）。
> 本文是 B1（结构）/B2（译码面）/B3（验证）三个 lane 的**唯一接口事实源**。
> lane 发现与本文冲突的事实时必须上报停工，不得即兴裁决。

## 1. 载荷定义（已生成，禁手改）

pipe2 执行载荷 = **57 bit**，宏在 `core/generated/uisa_defs.v`：
`UISA_P2X_WIDTH=57`；布局 LSB-first：

| 字段 | 位 | 宽 | 来源（logical µop 同名字段的逐位拷贝） |
|---|---|---|---|
| op_class | `UISA_P2X_OP_CLASS` [4:0] | 5 | luop.op_class |
| function_id | `UISA_P2X_FUNCTION_ID` [12:5] | 8 | luop.function_id |
| attributes | `UISA_P2X_ATTRIBUTES` [24:13] | 12 | luop.attributes |
| imm | `UISA_P2X_IMM` [56:25] | 32 | luop.imm |

- 投影按**字段名**不按位偏移；由 packer 在 ID→IR 边界逐 slot 装配。
- 载荷是纯数据：dependency/ready/issue/控制逻辑**不得**依赖载荷任何位。

## 2. 构建矩阵（define 层级）

| 构建 | defines | 行为 |
|---|---|---|
| default | （无） | 净表与 baseline 逐位一致（硬门） |
| shadow | `UISA_SHADOW` | Pass 1 现状 |
| p2-parallel | `UISA_SHADOW`+`UISA_P2` | 载荷传输+mapper+detector 就位；BJU 仍由 legacy decoder 驱动；detector 比对并行 |
| p2-switch | 同上+`UISA_P2_SWITCH` | mux 切到 µop 路径；legacy decoder 降级为 detector 参照 |

`UISA_P2` 隐含依赖 `UISA_SHADOW`（载荷源是 packer）；dc/lint 不允许无 shadow 的 P2 组合。

## 3. 传输契约（B1 范围）

载荷随 slot 走与 opcode **完全相同的生命周期**，全部 sibling 寄存器/总线
（`ifdef UISA_P2` 门控，legacy `BIQ_WIDTH` 布局一字节不动）：

1. packer 输出（已存在）→ IR 流水寄存（与 178-bit IR 字同 enable/valid/flush）。
2. IS dispatch：过同一 4→2 选择 mux（`ct_idu_is_dp.v:5230-5363` 区域），
   进 `biq_create0_data`/`biq_create1_data` 的 sibling 位段与 bypass 数据。
3. 全部 12 个 `ct_idu_is_biq_entry` 实例：与 opcode 同 `x_create_dp_en`/
   gateclk/freeze 语义；flush 只清 valid 不清数据（镜像 opcode，
   `ct_idu_is_biq_entry.v:289-319`）。
4. 空队 create→issue bypass（`ct_idu_is_biq.v:576,1261-1263`）必须携带载荷。
5. issue 读出 mux → RF pipe2 流水寄存（`ct_idu_rf_dp.v:2636-2793` 区域）。
6. ct_idu_top 连线全部 `ifdef` 门控、additive-only。

配对断言（U2，B1 实现，可归入 detector 模块或独立 mon）：
- IS dispatch：载荷源 slot == legacy create 选择 slot；
- entry 写与 opcode 同 enable；bypass 载荷 == create0 载荷；
- issue 读出载荷 == 该拍 `biq_entry_issue_en` 选中 entry 的载荷；
- freeze 期间读出载荷稳定。

## 4. mapper 契约（B2 范围，`core/rtl` 新模块，纯组合）

输入 57-bit 载荷；输出 `func[7:0]`、`offset[20:0]`。规则表（**唯一权威**）：

### 4.1 func[7:0] 位图（非单调，最易错——穷举测试覆盖）

| 载荷条件 | func 值 | 位 |
|---|---|---|
| BRCC + cond=EQ(0) | `8'b0010_0000` | [5] |
| BRCC + cond=NE(1) | `8'b0001_0000` | [4] |
| BRCC + cond=LT(2) | `8'b0000_1000` | [3] |
| BRCC + cond=GE(3) | `8'b0000_0010` | [1] ⚠ 非单调 |
| BRCC + cond=LTU(4) | `8'b0000_0100` | [2] ⚠ 非单调 |
| BRCC + cond=GEU(5) | `8'b0000_0001` | [0] |
| function_id ∈ {JMP(0xB1), CALL(0xB2)} | `8'b0100_0000` | [6] 直接 |
| function_id ∈ {RET(0xB3), JMPR(0xB4), CALLR(0xB5)} | `8'b1000_0000` | [7] 间接 |
| 其他任何输入（含 op_class≠BRANCH、BRCC+cond 保留值 6-15、ILLEGAL） | `8'b0` | — |

- LINK_JMP piece-1（dst_vld=0，function 仍 CALL/CALLR）按上表照常映射——
  dst 抑制不在 func 内，legacy 亦如此。
- op_class≠BRANCH 的载荷出现在 mapper 输入 = 结构错误：func=0 输出
  **并且** 拉起 `type_violation` 输出信号给 detector 计数（不停机）。

### 4.2 offset 恒等式

`offset[20:0] = payload.imm[20:0]`，逐位拷贝，无逻辑。恒等式本身属穷举
验收（canonical imm 已在适配器符号扩展完成；压缩形式已展开为等价 32-bit 值）。
BJU 侧使用事实（仅文档，不影响 mapper）：分支用 `offset[20:1]` 符号位 [20]
（`ct_iu_bju.v:673-675`）；JALR 用 `offset[11:0]` 无移位、符号位 [11]
（`ct_iu_bju.v:698-699`）——**JALR imm[0] 可为 1**，测试必须覆盖。
c.jr/c.jalr 的 canonical imm=0，恒等式自动成立。

### 4.2a 已知良性分歧（裁决 2026-12-29，源自 B2 穷举证据）

legacy pipe2 decoder 的压缩形态 casez 为 10-bit 视图（省略 op[4:2]），
`1000??_??10`/`1001??_??10` 会把 **c.mv/保留 c.jr、c.add/c.ebreak** 等
非法/非分支编码别名成 `func=0x80`；canonical 路径正确给出 func=0。
这些编码**永远不会合法路由进 BIQ**（ID 译码即标 ILLEGAL/非 BJU），
故分歧不可观测、detector 永不触发——裁决为**接受分歧**，不重引入
opcode 依赖去复制 legacy 别名行为。非分支 legacy offset 的 X/定义行为
同理仅对 canonical BRANCH 载荷有比对意义（B2 NOTES 有逐条证据）。

### 4.3 退役条件（写入注释）

mapper 是过渡产物：BJU 重编码为 canonical 接口时（Pass 5 或显式跟进）删除；
在此之前任何其他消费者不得消费 legacy func/offset。

## 4.4 模块/端口冻结（B1↔B2 唯一接缝）

```
// core/rtl/ct_idu_uop_p2map.v — B2 拥有，纯组合
module ct_idu_uop_p2map(
  input  [56:0] p2x,            // UISA_P2X 布局载荷
  output [7:0]  func,           // legacy pipe2 func 位图（§4.1）
  output [20:0] offset,         // = p2x.imm[20:0]（§4.2）
  output        type_viol       // op_class != BRANCH
);

// core/rtl/ct_idu_uop_p2det.v — B2 拥有；B1 在 rf_dp ifdef 块例化
module ct_idu_uop_p2det(
  input         clk,
  input         cpurst_b,
  input         flush,          // rtu_idu_flush_fe | rtu_idu_flush_is
  input         issue_vld,      // ctrl_rf_pipe2_inst_vld
  input  [7:0]  legacy_func,    // pipe2_decd_func
  input  [20:0] legacy_offset,  // pipe2_decd_offset
  input  [7:0]  uop_func,       // mapper 输出
  input  [20:0] uop_offset,
  input         uop_type_viol,
  input  [7:0]  final_func,     // mux 后 BJU 去向
  input  [20:0] final_offset,
  input  [31:0] legacy_opcode,  // rf_pipe2_data[31:0]，仅覆盖分类用
  output [31:0] error_count,    // 组合导出（计数器或门），防 DCE
  output [31:0] compare_count
);
```

- mux 逻辑本身是 rf_dp 内的三行 ifdef（B1 写）：`final = `ifdef UISA_P2_SWITCH
  uop : legacy`。mapper 输入载荷来自 B1 的 RF 寄存 sibling。
- **pairing 检查不走 p2det**（信号在 is/biq 深处，拉到 rf_dp 会制造大量 vendor
  端口）：B1 在检查点就近写内联 `ifdef` 断言块，每处自计数+
  `$display("UISA_P2PAIR VIOLATION site=<is_mux|entry|bypass|issue|freeze> ...")`+
  final 行 `UISA_P2PAIR FINAL site=<name> errors=<n>`。多处并存，B3 逐行解析。
- **path_cov 裁决（2026-12-29）**：p2det 端口无法观测 bypass/entry/replay
  （BIQ 内部信号），p2det 的 path_cov 恒 0 为设计使然；路径覆盖证据改由
  B1 pairing 站点（`UISA_P2PAIR FINAL site=bypass|entry|issue|freeze` 各行
  errors 与覆盖存在性）+ B1 在 BIQ 内加的 replay 覆盖计数承担——**格式已冻结**：
  `UISA_P2PAIR FINAL site=replay count=<n> errors=0`（count 代理语义：
  issue 时该 entry 曾历至少一拍 freeze/launch-fail 的非首发命中计数）。B3 的
  硬门相应改为：form_cov 必达位>0 + pairing 各站点行存在且 errors=0 +
  replay 覆盖计数>0。
- 覆盖分类：p2det 内部用 legacy_opcode[1:0]/[15:10] 等区分压缩形态，用
  uop_func/cond 区分条件形态——分类表 B2 实现时对照 §4.1 与
  `ct_idu_rf_pipe2_decd.v:120-166` 形态表；link-piece 识别=
  opcode 为 jal/jalr 编码且 p2x function 为 CALL/CALLR 即可（粗分类足够，
  目标是防覆盖死区不是精确统计）。

## 5. mux / detector 契约（B2 范围）

- mux 位置：**RF decoder 输出边界**——`ct_idu_rf_dp.v` 内 pipe2 decoder 输出
  与 `idu_iu_rf_pipe2_func/offset` 输出线之间（`:2783-2793` 区域）。
  legacy 布局不动；mux 与 detector 引线 `ifdef` 门控。
- detector = `core/rtl` 新模块，例化进 rf_dp 的 ifdef 块（Pass 1 monitor 同款模式）。
- 比对对象（两模式同）：**mux 后最终 BJU 去向的 func/offset** vs legacy
  pipe2 decoder 输出；并行模式附加比对 mapper 原始输出 vs legacy（定位 mux 故障）。
- 门控：仅当寄存的 issue-valid（`ctrl_rf_pipe2_inst_vld`，`ct_idu_rf_ctrl.v:905-912`
  区域）为真时比对；flush **组合掩蔽**比对使能（`cmp_en = issue_vld & ~flush`），
  **不复位计数器**——计数器是跨全程的累积证据，复位会让测试末尾读不到真值
  （裁决修订：原「清 detector 状态」表述作废；valid 本身 flush 清零已保证
  不比对陈旧数据，B2 实现与 MUTATION FLUSH_GATE PASS 证据为准）。
- 计数器（必须导出到 testbench 可见层次+`$display` final 报告，防 DCE）：
  error_count、compare_count、type_violation_count、per-form 覆盖位图
  （beq/bne/blt/bge/bltu/bgeu/jal/jalr/c.j/c.beqz/c.bnez/c.jr/c.jalr/link-piece
  各一 bit 或计数）、路径覆盖（bypass/queue-entry/replay 各一 bit）。
- 硬门语义：compare_count 必须 == 仿真中 BJU issue 总数（防 detector 死代码假绿）；
  per-form/路径覆盖每项>0。
- **报告格式冻结**（B3 解析依赖）：final 块一行——
  `UISA_P2DET FINAL compares=<n> errors=<n> type_viol=<n> form_cov=<hex> path_cov=<hex>`；
  违例逐条 `UISA_P2DET VIOLATION kind=<kind> cycle=<n> ...`（kind ∈
  func/offset/mux/type/pairing 五类）。模块名 `ct_idu_uop_p2det`，例化名
  `x_ct_idu_uop_p2det`。issue 总数旁证：detector 内部以 issue-valid 计数，
  compare_count 与之同义——「==BJU issue 总数」等价于 detector 对每个
  issue-valid 拍都执行了比对（实现上为同一事件，门在 B3 的交叉证据：
  compare_count>0 且与用例分支规模同数量级）。

## 6. lane 分工与验收（摘要，详见 pass2-plan §6-§7）

- **B1 结构**：§3 全部 + U2 断言 + S1 队列压力测试资产。写范围：vendor
  `ct_idu_is_dp.v`/`ct_idu_is_biq.v`/`ct_idu_is_biq_entry.v`/`ct_idu_rf_dp.v`/
  `ct_idu_top.v`（+ir/is staging 涉及文件，动工前先报清单）+ 本目录文档更新。
- **B2 译码面**：§4 mapper（已由 orchestrator 按 §4.1/§4.2 直写，B2 负责证伪）
  + §5 detector 模块内部 + U1 穷举等价（mapper vs legacy
  decoder，全合法分支编码+压缩高位扰动+JALR bit0+LINK_JMP+边界偏移+非法输入）
  + S3 mutation + S5 自包含（tie-off 实验证明）。写范围：`core/rtl/ct_idu_uop_p2det.v`、
  `core/tb/` 自有 harness、`core/generator/`。不改 packer——无 packer 投影步骤，
  载荷抽取是 B1 在 ct_idu_top ifdef 内对 luop 总线的纯连线切片（字段名稳定，
  宏取自 uisa_defs.v）。
- **B3 验证**：S2/S4/S6 + trace 比对 + 报告。写范围 `ci/`、`core/tb` 部分。
- 依赖：B1/B2 可并行（接口=本文 §1/§3/§5 已冻结）；汇流点在 rf_dp ifdef 块——
  B2 的 mux/detector 例化依赖 B1 的 RF 寄存载荷就位，integration 冲突由我先
  reconcile 再合验。B3 设施可先行，矩阵回归在 B1+B2 就绪后。


## 7. 第二轮修订（2026-12-29，oracle 实现抽审 finding 1-5）

1. **pairing 站点语义重标定**：is_mux/issue/entry/bypass/freeze 各站点的逐拍比较是
   **实现一致性/布线笔误检查**（same-net 性质，不能独立证明 provenance）——
   真正的对齐证据链是：B2 穷举等价 + detector 每 issue 终值比对 + trace 比对。
   冻结格式扩展为 `UISA_P2PAIR FINAL site=<name> count=<n> errors=<n> [附加kv]`：
   count=事件计数（覆盖量化，硬门 count>0），errors 保持违例计数。
   issue 附加 `via_bypass=/via_entry=` 路径拆分。12 实例的 entry/freeze 证据
   **在 is_biq 聚合为单行**（禁 per-instance FINAL，2b 必须沿用此模式）。
2. **X 安全**：全部违例比较用 case-inequality（`!==`），X 必计为违例；
   p2det 附加显式 unknown-payload 检查（issue_vld ⇒ 控制字全已知）。
   Verilator 2 态下不可见，但对任何 4 态仿真器是硬证据。
3. **detector 计数语义注记**：compare_count 含 launch-fail 尝试
   （strobe 是 inst_vld 非 pipedown_vld）——不得收紧为与 BJU 接受数相等。
4. **多实例聚合规则**：测试台复制核心逻辑，每个 monitor 每实例一行 FINAL；
   计数器 SUM、coverage OR——harness 已按此实现（run_p2a.sh）。
5. **is_pipe_entry staging 正名**：IR→IS 位移 mux 与 entry staging 是契约 §3
   传输链的必要环节（B1 发现并实施），正式列入传输清单。
6. **2b 先例约束**（oracle finding 6）：AIQ0/AIQ1 不得复制手工 sibling 展开——
   用 generate/打包数组或脚本化 vendor patch；计数聚合每队列一次；
   per-consumer 视图应生成化而非 ct_idu_top 内联切片堆砌；staging 时钟
   必须用与下游完全相同的 gated clock+enable，不得靠 superset 不变量。
