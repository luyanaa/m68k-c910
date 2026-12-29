# Pass 2a 计划 — pipe2/BJQ 试点 cutover（消 opcode 穿透第一刀）

> 状态：v1.0，2026-12-29。合并 oracle Pass 2 计划评审全部裁决。
> 本文原名 Pass 2 计划；评审后明确为 **Pass 2a（试点）**，增量路线：
> 2b = pipe0+1 共享 ALU 对（含 AUIPC PC 路由）；2c = pipe3+4 LSIQ 双口；
> 2d = pipe6+7 VIQ（需先扩 ext_func 16→32）。**Pass 2 整体退出标准**：
> 6 个 opcode 携带队列全部切换、RF decoder 不再依赖 OPCODE、legacy decoder
> 与反汇编器删除。

## 1. 目标与边界

**目标**：pipe2/BJU 的控制信号（func[7:0]+offset[20:0]）从 RF 重译码切换为
µop 载荷供给，端到端回归全绿 + detector 零违例 + 自包含性证明。
**明确不做**：BJU 内部重编码；legacy pipe2 decoder 或 BIQ opcode 字段删除
（保留作 detector 参照）；pcall/rts/pcfifo/length/IR-decoder 的 cutover
（属 Pass 2a 第二阶段候选，独立门禁）；其他 pipe；AUIPC PC 路由（2b）；
中央 µop RAM；macro_t/ROB 改动（Pass 3/4）；FP/向量语义。

## 2. 载体裁决（oracle，终审）

**队列 entry 内嵌载荷（方案 A），逐队列逐消费者生成视图；拒绝中央 RAM；
拒绝独立 shadow 链穿越 IS。** 决定因素：
1. 生命周期对齐：entry 是 valid/freeze/replay/pop/flush/bypass 的原子单位，
   内嵌免费继承全部语义（`ct_idu_is_biq_entry.v:289-319`）；旁路链必须复制且必错。
2. IID 不是安全 µop 键：ROB folding 共享 IID（`ct_idu_ir_ctrl.v:2537`）、
   split piece 用 IID_PLUS——RAM 键会撞。
3. 端口/时序：6 队列同拍发射，中央 store 需 6-7 读端口 + 同步读延迟无法替代
   同拍 dispatch→issue bypass。
4. 面积：BIQ 增 ~57bit×12 entry + bypass + RF reg ≈ 800-900 FF，温和；
   终局全队列 3-5kFF，legacy opcode 逐队列切换后回收。
5. 不提前扩宽未切换队列（视图未冻结、parallel 期双载荷并存纯浪费）。
6. Pass 4/5 若有稳定 macro/µop 表+唯一 tag，可重评中央表——届时再说。
修正：opcode 携带队列是 **6** 个（SDIQ 27bit 无 opcode 无 decoder）；
LSIQ 双发射口（pipe3+pipe4）影响 2c 设计。

## 3. pipe2 执行载荷视图（uisa_spec 新增，生成器产出）

`{op_class[4:0], function_id[7:0], attributes[11:0], imm[31:0]}` = **57 bit**。
保留全宽 imm：m68k 远分支/原生 BJU 不再改 BIQ 布局。文档明示：
这是 physical_uop 的**按消费者裁剪视图**，不是完整 logical µop；
不载 macro_ref/macro_t/pred/ext_func。

## 4. 结构（vendor 改动面）

- IR→IS staging、4→2 dispatch mux（`ct_idu_is_dp.v:5230-5363`）、12 个
  `ct_idu_is_biq_entry` 实例、bypass（`ct_idu_is_biq.v:576,1261-1263`）、
  issue 读出 mux、RF pipe2 寄存器（`ct_idu_rf_dp.v:2636-2793`）、ct_idu_top 连线。
- **原则：sibling ifdef 门控载荷总线/寄存器，与 legacy 82bit BIQ_WIDTH 路径
  同 enable/select 但物理独立**；legacy 布局一个字节不动。
- 载荷只做数据：任何 dependency/ready/issue 控制不得依赖载荷位。
- 编译配置矩阵：default（无 define，净表一致）/ shadow / pipe2-parallel /
  pipe2-switch——四种构建各自可验证。

## 5. 反汇编器与 mux/ detector 位置（oracle 裁决）

- 反汇编器 = canonical→legacy 视图生成器，`core/rtl` 新模块，映射表生成器
  单一事实源。**退役条件现在就写明**：BJU 重编码为 canonical 接口时删除
  （Pass 5 或显式跟进）；在此之前任何其他消费者不得消费 legacy func/offset。
- cond→func 位图非单调（LT→[3]、GE→[1]、LTU→[2]、GEU→[0]）——最易手写
  翻转点，必须穷举单测。
- **offset 语义修正（recon 文档错误）**：JALR `offset[0]=op[20]` 可为 1
  （`ct_idu_rf_pipe2_decd.v:83` 无移位 12-bit 加）；分支用 `offset[20:1]` 符号位
  [20]，JALR 用 [11:0] 符号位 [11]。`offset == imm[20:0]` 恒等式对全部形式成立，
  测试向量必须含 JALR imm[0]=1。recon 文档勘误（`rf-pipe-decoder-semantics.md:408`）。
- 非 BRANCH 载荷进 BIQ = monitor 违例报警（防御性，BIQ 内容已核验纯分支：
  create 由 `IS_CTRL_BJU` 门控 `ct_idu_ir_ctrl.v:1207`）。
- mux 位置：**RF decoder 输出边界**（`ct_idu_rf_dp.v:2783-2793` 输出线前）。
  不在 RF 寄存器输入（混淆布局、毁 detector 参照），不在 BJU 内部（侵入执行单元）。
- detector 比对**最终 BJU 去向的控制字**（mux 后）vs legacy decoder 输出，
  两种模式都比；以寄存后的 issue-valid 门控（`ctrl_rf_pipe2_inst_vld`），
  覆盖 bypass/replay/launch-fail；flush 清 detector 状态、不比对陈旧寄存。

## 6. 验证矩阵（硬门，oracle 增补版）

| 层 | 内容 | 门 |
|---|---|---|
| U1 穷举等价 | mapper vs legacy pipe2 decoder 全合法分支编码（B/J/CJ/CB/JALR 立即数位组合 × cond × 压缩高 16 位扰动 × LINK_JMP × 非法/非分支→func=0 × 边界偏移；~2M 组合可行）+ `offset==imm[20:0]` 恒等式 | 零 mismatch |
| U2 配对断言 | IS dispatch 载荷源 slot==legacy 选择 slot；entry 写==opcode 同 enable；bypass==create0；issue 读出==issue_en 选中 entry 且 freeze 期稳定 | 零违例 |
| S1 队列压力 | >12 依赖分支填满 BIQ 触发 freeze/replay；混合分支类型同拍 inst0..3（slot-mux 交换陷阱）；flush/mispredict 后立即分支；bypass 与 entry 两路径覆盖计数 | 回归 PASS+计数达标 |
| S2 detector 活度 | compare_count==bju_issue_count 硬门；per-form 覆盖计数（6 cond+jal/jalr+c.j/c.beqz/c.bnez/c.jr/c.jalr/link-jmp+bypass/queue/replay 路径标志）每项>0 | 硬门 |
| S3 mutation | 自动多点注错（cond 位/direct-indirect 位/offset 高位与符号/JALR bit0/LINK_JMP/BIQ 驻留期载荷位/bypass 载荷/mux select）：每点 error_count>0 且仿真失败；对照组（detector 关闭时定向端到端测试真失败） | 硬门 |
| S4 端到端真值表 | 6 cond × 符号/无符号边界值（0,1,-1,0x7fff,0x8000）× taken/untaken 架构标记；前向/后向/最大偏移含页溢出；mispredict 交替流；退役 PC/分支结果 trace legacy vs switch 比对 | 全 PASS |
| S5 自包含性 | 切换模式下 legacy opcode 输入 tie-off/随机化后输出不变 | 硬门 |
| S6 矩阵回归 | 四种构建 × baseline 2 + floor 7（ISA_THEAD 就位后）全绿 + detector 零违例 | 硬门 |

等价性证明链（oracle Q5 答案）：(1) mapper ≡ legacy decoder 穷举/形式级；
(2) 传输保配对+时序（断言+覆盖）；(3) 每 issue 控制字逐位相等（detector）；
(4) BJU 本体未改——则分支行为对**所有程序**等价而非仅测试程序。

## 7. lane 划分

- **B1 结构 lane**：BIQ 链路载荷嵌入（staging/entries/bypass/readmux/RF reg/
  ct_idu_top）+ 构建矩阵 + U2 断言 + S1 压力测试。写范围：vendor idu 文件
  （清单预估先行报告）+ core/rtl/INTEGRATION2-MAP.md。
- **B2 译码面 lane**：uisa_spec 载荷视图 + mapper 模块 + mux/detector +
  U1 穷举 + S3 mutation + S5 自包含。写范围：core/rtl、core/generator、core/tb。
- **B3 集成验证 lane**：S2/S4/S6 + trace 比对设施 + 报告。写范围：ci/、core/tb 部分。
依赖：B1/B2 接口冻结点 = 载荷位布局 + detector 信号契约（dispatch 前由我钉死
进 uisa_spec 与 INTEGRATION2 契约）；B3 在 B1/B2 就位后启动但测试设施可先行。

前置（Pass 1 残余修复，已并行）：CSR src0_vld/TEMP_INT/AMO_STORE overlay/
monitor 强化——完成后 Lane A + shadow 重跑确认零回归，再 dispatch B1/B2。
