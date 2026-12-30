# NWISA — 原生数据流 VLIW 架构设计文档 v0.4.3【语义冻结】

> 状态：**✅ v0.4.3 语义冻结（2026-12-30）**。v0.4.3 = v0.4.2 + errata
> R-14/R-15 + Q13 用户裁决落章（oracle 编码评审第三轮建议，2026-12-30）：
> - erratum R-14（operand 精确化）：§16.3 排除项"寄存器"的含义逐位置
>   明确（基址/索引=架构 GPR；AMO/SC 数据=GPR 或 @n）——记录既有工具链
>   实现意图，无行为变更；
> - erratum R-15（§16.1-5/§7.2 Q13 落章）：链接寄存器 r31 架构冻结、
>   syscall ABI 冻结（Q13 用户裁决 2026-12-30，见 §16.1-5/§7.2）。
> v0.4.2 = v0.4.1 + erratum
> R-3（oracle 编码评审第二轮裁决，2026-12-30）：§16.4 后缀行 `.so` 组合
> 范围精确化——`.so` 仅限普通 load/store（v0.4.1 行文"可与 load/store/
> AMO 组合"与原子行仅许 `.aq/.rl` 存在矛盾，erratum 取限制性解释：
> `.so` 是设备访存通道，与一致性内存原子操作语义域不相交）。
> **✅ v1.0 编码冻结（2026-12-30）**：编码面经 oracle 四轮评审 FREEZE
> APPROVED——16 格式目录/Scheme A6/X 辅助音节/literal 规则/D 音节语义/
> opcode 预算 178/256/容量契约/DLC-01..23 全部冻结，事实源 =
> `doc/arch/nwisa/encoding-v1-design.md` + `core/nwisa/analysis/catalog_draft.py`，
> 摘要见 §8。RTL 时序验证为实施门非冻结门。
> 冻结路径：v0.3（A 类冻结）
> → v0.3.1（SG 反馈）→ v0.3.2/0.3.3（R3/R4/R5）→ oracle 评审
> FREEZE-WITH-AMENDMENTS → v0.4（R6/R7/R8 + 全 blocking 修订）→
> oracle 复核 → v0.4.1（B-1..B-5/M-1..M-4/m-1..m-11）→ oracle 终验
> R-1/R-2/R-3 残余修正。**本版起 §1–§16 语义条款冻结**——汇编器/模拟器/
> 编译器以此为准实现；变更需 oracle 复审+版本升级。v1.0 编码冻结门
> （§8 Q1 a–g）独立悬置，不阻塞软件 lane。v0.4.1 修订记录：
> oracle 复核第二轮B-1 §3.1 WAR 范围修正、B-2 小立即数符号扩展语义冻结（R5 精化
> 为 −32..+31 符号域——移位量密度证据不受影响）、B-3 guard 谓词可读
> bundle 入口活跃值、B-4 非对齐拆分纯微架构化（无部分完成态）、B-5
> 陷入/故障交互规则（故障优先+单陷入+返回点=提交的下一边界）、
> M-1..M-4 + m-1..m-11 全落。v0.4 修订内容如下——
> 用户裁决 R6（同 group 严格合法性——拆除快照
> rename 陷阱，group 对硬件透明）/R7（内存序：跨址无序+同址程序序，
> bundle 原子性与内存序正交）/R8（LR/SC+AMO 全族冻结）落文；
> §11 内存序重写、§16.4 规范性操作语义表新增（模拟器 golden 事实源）、
> §12 谓词/carry 精确化、§13.7 返回点二分、§16.1 控制流精确化、
> §6 µISA 映射要求修订、§8 Q1 v1.0 编码冻结门登记。
> 冻结程序见 `doc/arch/pass-vliw0-plan.md`。
> 本文档定义处理器**对软件暴露的主架构**。与 `doc/arch/uop-spec.md`（内部 µISA）
> 和 `doc/arch/README.md`（迁移计划）构成三层文档体系。

## 0. 处理器定位（用户定调，冻结）

**一颗以 openC910 为动态执行底座，以 RV64 为启动和系统管理架构，以原生数据流
VLIW 为高性能编程接口，以 m68k 为第一个历史二进制兼容目标的多 ISA 处理器。**

四层能力模型：

```
Software Architecture    NWISA（原生宽 ISA）
Compiler Architecture    VLIW + Predication + 显式局部数据流
Compatibility            Binary Translation（DBT 并存允许）
Hardware Compatibility   Pluggable ISA Decode（m68k/RV64/…）
```

三个接口的兼容性承诺：

| 接口 | 公开 | 跨代兼容承诺 |
|---|---|---|
| Native Wide ISA | 是 | **是**（长期二进制兼容） |
| Common Logical µISA | 可公开规范 | 内部版本化 |
| Physical µOP | RTL 实现细节 | 否 |

## 1. 八条冻结原则（用户指定）

1. Native VLIW 是独立、稳定、公开的软件 ISA。
2. Native VLIW、传统 ISA Decoder 和微码共享 Common Logical µISA。
3. 允许软件表达并行性、谓词和局部数据流。
4. 硬件保留最终执行时间和物理资源分配权。
5. 同一 Native 二进制可在不同发射宽度的实现上运行。
6. 传统 ISA 允许硬件译码和 DBT 两种实现同时存在。
7. 原生用户态与系统特权架构可以独立演进。
8. 内部 µOP 可以版本化，Native ISA 不依赖具体 C910 实现。

## 2. 核心设计哲学：暴露数据流语义，隐藏资源分配

| 硬件能力 | 暴露 | 形式 |
|---|---|---|
| 运算（int/fp/vec/matrix） | 是 | 普通 Operation |
| 操作并行关系 | 是 | Bundle（长度自含于 header，无 stop bit——A4） |
| 数据依赖 | 是 | Group / 局部引用 `@n` |
| 条件执行 | 是 | Predicate（显式，非隐式 flags） |
| 推测执行 | 可选 | Speculative Load（S 扩展） |
| 预取 | 是 | Prefetch Hint |
| 循环流水 | 是 | Loop 支持（L 扩展，轻量定位——见 §8 Q7 裁决） |
| 完成事件 | 是 | Event Register（A 扩展） |
| 执行资源偏好 | Hint only | Resource Class |
| 物理寄存器编号 / IQ / ROB / 端口 / 固定延迟 / MSHR | **否** | Rename/调度器/硬件互锁管理 |

**一条总原则：暴露数据流语义，隐藏资源分配细节。**

## 3. 关键语义问题：Bundle 在 OoO 后端上意味着什么（核心分析）

### 3.1 Bundle 的语义 = 合法性断言，不是执行承诺（A1，v0.3 冻结）

- 编译器在 Bundle 内放置的操作声明了「**架构语义上相互独立，或依赖关系已
  通过局部引用/Group 边界显式表达**」。
- 硬件**没有义务**同拍发射 Bundle 内全部操作；窄实现可以拆分、OoO 后端
  可以重排，只要尊重显式依赖。
- 与 Itanium 的本质区别：模板位不绑定执行单元类型，不假设固定延迟，
  不暴露资源轮廓。Bundle 宽度**超过**当前实现发射宽度是合法的（硬件拆分）；
  小于也不浪费（硬件融合/并行发射后续 Bundle 操作）。
- 「并行性」因此是一种**编译器给出的调度提示 + 依赖事实声明**，后端 OoO
  调度器可用来：跳过部分依赖检查（显式依赖已声明）、扩大有效调度窗口、
  简化 rename 时的反依赖分析。
- **推论（v0.3 新增，v0.4 按 R6 修订精确化）：Bundle 内操作之间禁止存在
  未声明的数据依赖。**所有真依赖必须经由 `@n` 显式引用或架构寄存器+`;;`
  边界表达。依赖的**声明方式只有两种**：`@n` 数据流边（可同 group）；
  架构寄存器+`;;` group 边界（跨 group 有序）。**同一 group 内跨操作
  RAW（program order 先写后读）或 WAW = 未声明依赖 = 依赖级非法**；
  WAR 与自读写合法（行为未定义仅适用于非法情形，checker 静态拒绝，
  R6——见 §3.2 (c) 精确规则）。

### 3.2 局部引用 `@n` 的语义 = 架构化的临时结果命名（A2/A7，v0.3 冻结）

```
.bundle
    ld.d    @0, [r1+0]
    ld.d    @1, [r2+0]
    add.d   r1, r1, 8
    add.d   r2, r2, 8
;;
    mul.d   @2, @0, @1
;;
    add.d   r3, r3, @2
.end
```

- `@n` 只在 Bundle 作用域内有效；跨越 `;;`（Group 边界/快照点）仍可被引用
  （如上例 @2 跨边界），但**不得跨越 `.end`**。
- 语义作用：(a) 编译器无需把每个中间结果耗费在架构寄存器上；
  (b) 显式表达生产者→消费者依赖边（数据流图）；
  (c) `@n` 结果**不出现在架构状态**——异常边界只需恢复 r1/r2/r3。
- 硬件实现映射：`@n` 直接映射为 **logical µop 的 temp 寄存器窗口**
  （recon 发现的 C910 reg32 机制的泛化）。这是 NWISA 与内部 µISA
  最自然的接合点：**NWISA 的局部引用就是 µISA 的 temp 寄存器，一对一。**
- **temp 窗口宽度裁决（A2，v0.3 冻结）：每 Bundle 架构上限 16 个 `@n`**。
  依据：规则 8（块内数据流局部有界，高 fanout 走后备）+ µISA reg_index
  6bit 物理上不约束 + 256bit bundle 理论最大 8 操作、512bit 16 操作——
  temp 数不超操作数。编译器不应依赖超过 8 个活跃 temp 的调度
  （8 为基础 256bit bundle 的自然上限）；9–16 仅为扩展宽度保留。
  **fanout 无架构限制**，但规则 8 提示高 fanout 值应落地架构寄存器。
- 跨 `;;` 引用的精化（A7，v0.3 冻结）：`@n` 跨 Group 边界**可读**；
  跨边界后**禁止写同一编号**（`@n` 编号在 bundle 内 write-once，
  数据流图是 DAG 而非 SSA 重命名序列）。此规则使硬件 temp 窗口
  生命周期管理退化为简单的 bundle-scope 分配。
- `;;` Group 边界的语义（A3，v0.3 冻结；v0.4 R6 修订后角色重新定位）：
  **纯可见性/依赖语义，不做 checkpoint 状态机**。边界前的架构寄存器写
  在该点变得对后续 group 可见且按程序序。这是**规范性的架构可见性规则**
  （非可选提示）；"提示"属性仅限于后端优化自由——OoO 已有 checkpoint
  机制可跳过部分依赖检查，硬件无须为实现语义做任何额外动作
  （架构化 checkpoint 是 Itanium CFM 式包袱，规则 9 同源论证）。
- **bundle/group 内架构寄存器精确可见性规则（v0.3.1 冻结，v0.4 R6
  修订——严格合法性，oracle 评审 D1/A1-A3 裁决）**：
  (a) 同一 group 内操作读取架构寄存器，一律看到 **group 入口快照值**——
      规范性语义。在 R6 严格合法性下，此规则由普通顺序 rename **天然
      满足**（见 (c)），后端无需 group 感知快照 rename。
  (b) 写在该 group 的 `;;` 边界对后续 group 可见，按 program order——
      **跨 group 的架构寄存器 RAW/WAW 合法且有序**（后者生效）。
      这是经架构寄存器在 group 间传值的唯一合法通道。
  (c) **同 group 内架构寄存器依赖合法性（R6 严格规则，2026-12-30 用户
      裁决）**：
      - 跨操作 RAW（op1 写 rX、同 group 的 op2 读 rX）：**依赖级非法**
        （行为未定义，checker 静态拒绝）。理由：该读到的是旧值，几乎
        总是编译器 bug；合法化它则要求后端实现 group 感知快照 rename
        （RAT 延迟更新+group 元数据），成本远大于收益——编译器必须用
        `@n`（同 group 传值）或 `;;`（跨 group 传值）显式表达。
      - WAW（同 group 两操作写同一架构寄存器）：**依赖级非法**（沿用）。
      - WAR（op1 读 rX、同 group 的 op2 写 rX）：**合法**——op1 读到
        入口快照值，正是直觉语义；顺序 rename 天然正确。
      - 自读写（同一操作读写同一寄存器，如 `add.d r1, r1, 8`）：**合法**——
        读入为 group 入口值，写回新值，顺序 rename 天然正确。
      - 谓词寄存器适用完全相同的规则（§12 一视同仁）。
  (c1) **合法性判定的三项补充规则（v0.4.1 冻结，oracle M-2/复核任务 3）**：
      - **r0 写不计架构写**：写 r0 的操作结果丢弃（§16.4 注）且不参与
        RAW/WAW/WAR 判定（r0 恒零无依赖含义）；操作本身的内存/异常
        效应不受影响。读 r0 恒得 0，不构成依赖。
      - **多目标操作按全部目标展开判定**：`cmp`（谓词对）、`add.c/adc`
        （GPR+谓词）等写多个架构寄存器的操作，RAW/WAW 检查对其
        **全部**目标逐一展开。
      - **program order 前提**：译码/rename 按 program order（汇编/
        槽位序）处理操作——这是 WAR/自读写合法性在顺序 rename 下
        天然正确的前提（rename 后的执行可任意乱序）。谓词化 ALU 的
        假守卫微架构 merge 写回（§6 注 2）不产生对外架构写事件
        （trace/commit 过滤，§17 Q16），但**静态合法性判定仍按
        §12.1(d) 将该操作目标计为架构写**（不受动态谓词真假影响）。
  (d) 合法化效果（oracle D1 陷阱拆除）：**group 结构对硬件正确性完全
      透明**——`;;` 不需要任何 µop 元数据承载，bundle 成为唯一硬件相关
      单元；`;;` 退化为纯编译器/checker 契约。这是 v0.4 相对 v0.3.x 的
      最重要语义简化。
  (e) **规范性对抗用例**（oracle B3，作为规则解释基准）：
      - op1 在 group1 写 r5；op2 在 group2 读 r5 → **合法**，op2 见
        group1 的写（(b)）。
      - op1 在 group1 写 r5；op3 同 group1 读 r5 → **非法**（(c)-RAW，
        checker 拒绝；若不拒绝则读到 group1 入口旧值——行为未定义）。
      - op1 写 @0；op4 在 group2 写 `r5 = @0`；op5 同 group2 读 r5 →
        op4/op5 构成同 group RAW → **非法**（checker 拒绝）。
      - `cmp` 写 p2/p3 且 guard 在同一 group **program-order 之后**
        读 p2 → **非法**（同 group RAW）；同 group 内 guard 读 p2 在
        program-order **先于**写 p2 的 cmp 属 WAR——**合法**（guard 读
        group 入口快照）。guard 读本 bundle 内生产的谓词须跨 `;;`
        （先前 group），读 bundle 入口已活跃谓词（前 bundle 生产/p0）
        无限制。
      - 上例 `add.d r1, r1, 8` 与 `add.d r2, r2, 8`：各自为自读写
        （合法），二者之间无跨操作依赖（写不同寄存器 r1/r2）。
- **`@n` 定义-使用序（v0.3.1 增补冻结，关闭 SG-05 残余）**：
  `@n` 的生产者必须在 bundle 内 program order 上**先于**全部消费者
  （单遍译码的数据流图前提）；同 group 内生产→消费合法（显式依赖边，
  正是 `@n` 的存在意义）。`@n` 仅承载 64-bit 整数值（v1）；
  谓词/FP/vector 值**不可**由 `@n` 承载（随扩展再议）。

### 3.3 与 OoO 后端的收益/成本核算

收益：
1. **译码极轻**：Bundle 是预切分的固定字段，无变长识别、无寻址模式译码
   爆炸；NWISA Decoder 接近「字段提取 + 路由」。
2. **rename 简化**：显式依赖声明可降低依赖矩阵的部分工作；
   temp 窗口免架构寄存器压力。
3. **宽发射友好**：同一 Bundle 的操作天然可并行进入不同队列/端口，
   与 C910 的 4-wide dispatch 对齐。
4. **µop cache 亲和**：Bundle→µop 映射规整，缓存命中率高。

成本/风险：
1. **谓词执行的硬件代价**（P 扩展）：v0.3 冻结处置见 §12。
2. **64 GPR × 96 PRF 的重命名空间紧张**：见 §15 冻结评估。
3. **编译器不存在**：LLVM 后端 + 调度器是从零工作量，是第一版真正的
   瓶颈而非硬件。用户裁决 R2：spec+汇编器+模拟器优先，LLVM 并行探索。
4. **推测内存模型**：S 扩展推迟，v1 不含。

### 3.4 研究合并后的设计约束（epic-lessons 12 条规则，全部采纳）

完整论证见 `doc/arch/research/epic-lessons.md` §6。对本设计影响最深的：

- **架构化依赖而非时序**（规则 1）：bundle/group 只声明独立性与依赖边。
- **不绑定执行单元类型/槽配额**（规则 2）：Resource Class 只能是
  hardware-may-ignore 的 hint，**译码路由不得依赖它**。
- **宽度是实现参数**（规则 3）：bundle 拆分/融合必须合法，宏提交边界语义
  必须对拆分鲁棒（见 §13 异常模型）。
- **变长自定界块，杜绝固定槽+填充**（规则 4）vs 译码简单性的折中 → §8 Q1。
- **块 = 原子提交与精确异常单位**（规则 5）→ §13。
- **块内数据流局部有界，高 fanout 走后备**（规则 8）→ A2 temp 窗口裁决。
- **OoO 后端上不架构化旋转寄存器**（规则 9）→ 用户裁决 R1，§8 Q7 关闭。
- **DBT 硬件 assists**（规则 11）：OoO 后端已天然具备大部分；
  缺口为 alias 硬件与翻译页子页保护，归入 H/A 扩展候选。

## 4. 寄存器与系统架构建议规格（v0.3 冻结评估见 §15）

| 项目 | 建议 | 状态（v0.4） |
|---|---|---|
| 基础位宽 | 64 bit | 冻结 |
| GPR | 64 × 64 | 冻结（§15） |
| FPR | 64 × 64 | 冻结（F 扩展启用时；v1 无 F 但保留编号空间） |
| 谓词 | 32 | 冻结（§12） |
| 局部临时引用 | 每 Bundle ≤16 | **冻结 16 上限**（A2） |
| 向量 | 32 可变 VLEN（V 扩展，吸收 RVV） | 推迟 |
| Tile/Matrix | 8–16 可选（M 扩展，参考 Aurora 语义） | 推迟 |
| Event 寄存器 | 16–32 可选（A 扩展） | 推迟 |
| Loop 寄存器 | 4–8（L 扩展） | **重定位**（R1 裁决，§8 Q7） |
| Branch Target | 8 可选 | 推迟（见 §16 开放问题） |
| Bundle | **32-bit 音节粒度任意变长**（用户裁决 R3，2026-12-30）：{64/128/256/384/512} 退化为典型/最大类而非唯一合法集；长度由格式号自含 | 冻结（R3），布局随 B 类 |
| 字节序 | 默认 LE，支持显式 BE 访存 | 冻结 |
| 内存模型 | 明确定义的弱序模型 | **v0.4 冻结（§11，R7/R8）** |
| 特权级 | U/S/H/M | 冻结（借 RV64 特权架构） |
| 页表 | 第一版复用 Sv39/Sv48 | 冻结 |
| 无传统 CCR | 显式 Predicate + 显式 Carry | **v0.4 冻结（§12 精确化）** |

## 5. 扩展划分（冻结）

`Base`（64-bit 整数+Bundle）/ `P` Predicate / `F` 浮点 / `L` Loop（轻量）/
`D` Explicit Dataflow / `S` Software Speculation / `V` Vector / `M` Matrix /
`A` Async+Event / `H` 多 ISA 虚拟化。
**第一版 = Base + P + 基本 D。**

## 6. NWISA → Common µISA 映射目标（一对一优先；v0.4 oracle D1/D2/D3 修订）

| Native Operation | µop 数目标 | 备注 |
|---|---|---|
| ADD/SUB/AND/CMP/Shift/谓词逻辑 | 1 | cmp 为**谓词对写**（见下注 3） |
| MUL / 普通 Load / Branch / FMA | 1 | |
| Store | 1 逻辑操作（可拆地址+数据 µop，C910 现状即如此） | |
| 三源整数 / 地址更新访存 | 1–2 | |
| 谓词化 ALU（白名单内） | **1** | 注 2——旧目标值为隐含第三源 |
| AMO | 2（load-half + store-half，C910 既有裂化机制） | |
| 非对齐访存 | 动态拆分（复用现有 secd 机制） | |
| Vector | 1 逻辑或拆分执行 µop | |
| Matrix | 异步命令或展开 | |

**v0.4 映射要求（oracle D1/D2/D3 裁决落文——µop 级需求冻结，
具体 µISA 编码载体属 §17 Q16 演进项）**：

1. **group 边界无 µop 元数据需求**（R6 推论的确认）：严格合法性下
   普通顺序 rename 天然满足快照语义——`;;` 不下放 µop，bundle 是唯一
   硬件相关单元（macro_t first/last/group_seq 承载 bundle 粒度足够）。
   v0.3 草案隐含的快照 rename 需求**撤销**。
2. **谓词化 ALU µop 语义要求**：单 µop；目标物理寄存器总是写回——
   谓词真写运算结果、假写**旧目标值**（旧值为隐含第三源操作数）。
   架构观察层面等价于"假 = 不写回"。µISA 需：predicated 写回语义
   （属性位或 function_id 子族）+ 三源读端口能力——属后端实施时
   的 µISA 演进设计项。
3. **cmp 谓词对写 µop 约定**：单 µop 写 pred_dst 隐含的**对**
   （pred_dst 必须为偶编号，+1 为互补写）——架构语义（§12.1）的
   直接映射；ROB/提交按对原子处理。
4. **macro_t.inst_len 宽度**：R3 音节粒度变长下 bundle 可达 64 字节
   （512-bit），µISA macro_t.inst_len 5-bit 不足——扩容（≥7 bit 或
   isa_meta 承载）属 Q16 µISA 演进项，NWISA 译码器设计前提。
5. **64-bit literal 的 µop imm 载体**：`imm` 32-bit 定宽不足，
   需 IMM_W=64 配置或 POOL 机制（uop-spec §3 既有选项）——随
   NWISA 译码器实施定夺，Q16 登记。

推论：NWISA Decoder 可以做成**最轻量前端**；m68k 前端承担变长/复杂寻址/
flags/微码展开的全部复杂度。两条路径共享全部后端——这正是对照实验
（同一后端上 RV64 vs m68k vs NWISA 的性能/能效对比）的架构基础。

## 7. 系统路线：借 RISC-V 特权架构（推荐第一路线，用户背书）

| 层次 | 建议 |
|---|---|
| 用户态整数 ISA / VLIW 编码 / Predicate | 独立设计 |
| Vector | 吸收 RVV |
| Matrix | 参考 Aurora 语义 |
| CSR 模型 / 页表 / PMP / 中断 / SBI / Debug / AXI | 复用或扩展 RISC-V 体系 |

早期混合系统：`Machine=RV64, Supervisor=RV64, User=NWISA/RV64`。
Linux 侧只需补：ELF loader、native context switch、syscall ABI、signal frame、
ptrace、fault handling。硬件侧需扩展异常入口/返回以保存 Bundle PC、
故障槽位与寄存器上下文（macro_t 的 isa_meta_ref 旁表预留了此能力）。

### 7.1 进程级 ISA 上下文（第二阶段目标）

```
Architecture Context = { ISA_MODE, Address Width, Endianness, Register Mapping,
                         Privilege Model, Memory Ordering, Exception Model, FP State }
```

ISA 切换 = 串行化操作 + 流水线/预测器/TLB/µop cache/寄存器状态同步。
第一阶段仍是**生成时选择**；进程级切换不进入第一版硬件验证范围。

### 7.2 系统侧规格骨架（C4，v0.4 状态）

- **syscall ABI**（v0.4.3 冻结，Q13-2 用户裁决 2026-12-30）：`syscall`
  操作（Base）。语义 = 同步陷入，bundle 边界精确，返回点 = 下一 bundle
  入口（§13.7）。寄存器分配：**系统调用号 r8；参数 r1–r6；返回值由
  内核写 r1**；错误 = 返回值负数内联编码（Linux/RISC-V 惯例效果等价——
  硬件不写任何 GPR，返回值纯软件约定）。v0.3.1 原草案返回值写 r0 与
  §15 r0 恒零冻结冲突，作废。参数寄存器与函数调用 ABI 共享 r1–r6 段
  （见 ABI 文档 Q13-3 分区）。
- **ELF**：新 machine type `EM_NWISA`（申请正式号前用 OS-specific 范围
  占位）；relocation 类型最小集：绝对 64/32、PC 相对 32/26（branch 距离）、
  bundle 对齐约束由 section alignment 表达而非重定位。
- **signal frame**：保存 GPR × 64 + PR × 32 + PC（bundle 对齐）+
  fault-slot/exception 元数据；**不保存任何 `@n`**（已死态，A7）。
- **ptrace**：debug 借 RISC-V Debug 体系；NWISA 视角仅需暴露 GPR/PR/PC。

## 8. 编码设计（**v1.0 编码冻结，2026-12-30**）

> **状态：✅ v1.0 编码冻结**。冻结路径：V0-E/V0-E2 设计空间评估 → R3/R4/
> R5/R5′ 用户裁决 → T4 冻结候选（oracle 判不安全 C1/C2）→ ENCRE 重设计
> （`doc/arch/nwisa/encoding-v1-design.md`）→ oracle 四轮评审
> （B-1..B-4/M-1..M-4 → R-1..R-5 → R-6..R-13 → 终审 **FREEZE APPROVED**）。
> **规范性事实源**：`doc/arch/nwisa/encoding-v1-design.md`（设计文档）+
> `core/nwisa/analysis/catalog_draft.py`（机读目录/DLC/容量契约——与文档
> 同源维护，冲突时以机读文件经校验的版本为准）。本节为摘要级登记；
> 比特级细节以事实源为准。

### 8.1 冻结的编码架构（Q1/Q2/Q6 终局）

- **格式目录制变长**：16 种合法格式，6-bit 格式号入 header（48 个格式
  码空闲预留未来扩展）；合法长度集 = {64, 96, 128, 256, 384, 480, 512}
  bit（R3 含义：编码机制允许任意 N，目录选定条目）。音节位置在每种
  格式内固定；音节类型：O（操作，32-bit）/ D（duplex 紧缩，32-bit 两
  半）/ X（辅助通道，32-bit）/ L（literal，32-bit/字）。payload 容量
  **15 音节**（grp_mask 15 bit）。
- **16 格式目录**（`(nO,nD,nX,nL)` 四元组，机读 `FORMAT_SPECS` 为准）：
  fmt0 64-O；fmt1 96-OL；fmt2 96-OX；fmt3 128-O3；fmt4 128-OL2；
  fmt5 128-O2X；fmt6 128-OXL；fmt7 256-O5DX；fmt8 256-O4XL2；
  fmt9 384-O8D2X；fmt10 384-O6D2XL2；fmt11 480-O10XL3；fmt12 512-O13X2；
  fmt13 512-O10XL4；fmt14 512-O11X2L2；fmt15 512-O12XL2。
  覆盖性质：全部长度类有 no-L 与 ≥2-L 条目；**短 X 格式存在**（96/128——
  单 guard/sel 操作不再强迫 256-bit，尾部小 bundle 密度修复 −24/−27 b/op）。
- **操作数字节 = Scheme A6 冻结**：2-bit 类别前缀 + 6-bit 载荷 + bit5
  子类细分；ARCH_REG/TEMP/PRED/SIMM/LITREF 五类；小立即数 6-bit 符号
  扩展域 −32..+31（R5+R5′）；比特级映射见设计文档规范性章节（E-3）。
- **X 辅助音节通道（v1.0 冻结门 a/b 的解答）**：4–5 操作数操作（sel/
  add.c/adc/sbc）、guard 谓词、`.aq/.rl/.be/.so` 修饰符全部由 X 音节
  承载——**byte-aligned 字段冻结**（每字段 1 字节：guard/pq/cout/cin/
  modifier；adc/sbc 2 字节；可跨 X 槽界；Σaux > 容量 = 格式级非法
  DLC-11）。译码深度 ~7 级（前缀计数+8:1 字节 mux+固定切片），无变长
  移位器；bit-packed/lane_split/W 方案经量化评估**明示否决**（rule-12
  二进制兼容——冻结后无编码替换回退，时序风险缓解纯实施侧：译码
  流水化/µop cache）。
- **literal 规则冻结（冻结门 c）**：32-bit 占 1 字、64-bit 占偶对齐字对
  （低字在前、恒 LE）；宽度判别 + 3-bit 基索引入 LITREF 载荷；canonical
  宽度（signed32→32b）+ 按 (值,宽度) 去重；非 canonical 编码 decoder
  必须接受（encoder canonicalize）；架构上限 8 槽、**v1 有效上限 4 槽**
  （目录最大 nL=4）。
- **D 音节语义冻结（冻结门 d）**：`opcode4|A3|B3|C3|flags3`——9 功能
  （add/sub/and/or/xor/not/sll/srl/sra）×8 flags 态 = 68/128 有效组合；
  A/B/C ∈ r0–r7；B/C 可为 unsigned SIMM 0–7（flags 判别）；两 halves 同
  group；无 aux/literal/temp/predicate；D 是尽力密度形式，回退 O 无损。
  **跨 O/D program-order（erratum E-5，oracle 确认）= payload slot-word
  序**（O 槽序 → D 槽序，D 内 H0→H1；非 LE 字节地址序）；encoder 后缀
  契约：D 选操作必须源序后缀，绝不重排。
- **opcode 预算终稿（冻结门 e）**：113 基 + 20 guard 变体 + 44 修饰符
  变体 = **177 语义码点** + EMPTY sentinel（`0xB1`）= **178/256 已分配**，
  **空闲 78（`0xB2–0xFF`）明示预留 V/M/A 未来扩展**（v1.0 译码器视其为
  格式级非法，DLC-18；版本化分配）。`li` 为纯汇编伪操作不占码点
  （§16.4 无 li 行——操作数来源统一原则的实例）；`neg/mov` 伪操作
  同；`nop` 为真实分配操作。presence-variant 编码（guard/修饰符在场性
  入 opcode）在 rule-12 下**永久**，无"后转常驻字段"兼容路径。
- **未用槽位 = EMPTY sentinel 填充（R-1）**：O 槽 sentinel opcode `0xB1`、
  D half sentinel opcode 9——译码为**零操作**（不计 program order/
  fault-slot/R6/group）；encoder 契约填充全部未用槽；全 sentinel bundle
  = 格式级非法（DLC-22）。
- **分支偏移宽度冻结（R-9）**：直接 `jmp/call` 目标 = 6-bit SIMM 小偏移
  或 **width=0 32-bit literal 唯一**（±2GB，PC 相对基准 = 本 bundle 起始
  PC，重定位 PC-rel32）；width=1 64-bit 分支 literal = 格式级非法
  （DLC-23）；访存偏移 literal 同限 width=0 + imm12 域（DLC-20）。
- **容量冻结（冻结门 g + R-4 资源契约）**：max_ops/groups/ops-per-group
  = **13**（catalog-derived，未来版本可升——15 无硬件宽度差但会造成
  14-15-op checker-legal-unencodable 缺口）；**max_aux 64 bit/8 byte**、
  max_x=2、payload 总槽 nO+nD+nX+nL ≤ 15、v1 有效 literal ≤ 4。容量界
  为**必要非充分**：format-fit 是目录查询（E_FORMAT_NO_FIT）；
  **checker 合法 ⊋ 可编码**是明文架构性质，cliff 形态（CLIFF-1..6 登记
  于 CAPACITY）由**编译器/bundler 在 bundle 构造期拆分**消解——编码器
  对已成形显式 `.bundle` 绝不透明拆分（原子提交边界/`@n` 作用域不可
  变），不可编码即报错。
- **译码器合法性完备表 DLC-01..23**：格式号非法/空闲 opcode/操作数
  类别 schema（DLC-19，逐 opcode opA/opB/opC 允许类别机读表）/literal
  宽度-对齐-范围-角色冲突/谓词目标域（cmp 对立对偶编号 p2–p30 等）/
  修饰符合法性（原子仅 .aq/.rl）/X 溢出/grp_mask 规则/CF-trap placement
  （≤1 CF 在末非空 group、≤1 陷入，DLC-21）/空 bundle（DLC-22）/分支
  宽度（DLC-23）。机读全文在 `catalog_draft.py`。
- **密度终值（合成代理流，未经真实编译器校准——诚实标注）**：
  byte-aligned 冻结方案 ALU-heavy 44.8–46.3 / m68k-like 50.7–51.1 b/op
  （duplex p=0→1 全域）；对 T4 基线 +5.06/+4.88 b/op（p=0.5——T4 为
  欠建模基线，不含 guard/修饰符/wide 操作成本）；RVC 级密度在 R4 冻结
  方向下**结构性不可达**且无 spec 密度门——密度是编译器可调面，
  非冻结门。
- **资源类提示 `{rc=N}` 不编码**：纯逻辑层注解（checker/分配分析消费），
  v1.0 二进制无字段，编码器丢弃。
- **实施门（非冻结门）**：~7 级 X 译码路径 RTL 时序/面积验证为实施期
  验证项——若不达标，缓解为译码流水化/µop cache，**绝无编码替换**
  （oracle 终审裁决背书：纸面冻结可接受，硬件实现自由原则 4/规则 3）。
- **原三项补验**（duplex 标定/16-reg 窗/T1 重跑）已由 V0-E2 完成或裁决
  （T2 结论：v1.0 维持 D8 8-reg 基线）；D 捕获率证据诚实标注为
  window-ignored 上限（受约束模型 0.9%/0.5%），密度主张不依赖 D。

### 8.2 编码无关问题（维持原冻结/裁决状态）

- **Q3 `;;` Group 边界语义**：**已冻结**（A3，§3.2）。
- **Q4 谓词深度**：**已冻结**（A5，§12）。
- **Q5 stop/bundle end**：**已冻结**——bundle 长度由 header 格式号自含，
  无独立 stop bit 流；group 边界（`;;`）是独立的 1 bit/音节或格式属性（A4）。
- **Q7 Rotating register**：**已关闭（用户裁决 R1，2026-12-30）**——
  不做架构化旋转。L 扩展重新定位为**轻量循环支持**：
  (a) trip-count 寄存器（4–8 个，Loop 寄存器草案保留）；
  (b) 零开销回边提示（loop-end branch 变体，供后端静态分支预测覆盖）；
  (c) 软件流水友好的 loop 指令族（`loop`/`loop.setup` 类，E2K loop_mode
  单指令循环思想的轻量形式）。**无旋转基址状态机、无 CFM 式异常状态。**
- **Q8 Macro 边界与 bundle 拆分鲁棒性**：工程约束保留——同一 bundle 在窄
  实现上拆成多个 dispatch 组时，原子提交语义必须保持。macro_t 的
  group_seq/first/last 字段已预留；异常模型见 §13。

## 9. 对迁移计划的影响（doc/arch/README.md 修订要点）

- Pass 8 之后的 m68k 前端接入不再是终点，而是**兼容模式验证**；
  NWISA 前端是并行的第二条前端，且是主架构。
- µop-spec 的 temp 窗口设计升级为**架构级 `@n` 局部引用的直接载体**：
  宽度 16/bundle（A2 冻结），而非仅 reg32 单特例。µISA reg_index 6bit
  物理足够；**逻辑映射规则：NWISA `@n` = TEMP_INT/TEMP_FP 类 index n**，
  一对一、无转换表（v0.3 冻结）。
- commit_kind/control_flow_kind/exception_class 设计需覆盖 NWISA 需求
  （Bundle PC + 故障槽位——§13 已细化）。
- 第一版硬件验证不变：仍先 RV64 跑通。NWISA 编译器/汇编器/ISA 模拟器
  是与硬件 Pass 并行的软件 lane（用户裁决 R2：spec+汇编器+模拟器优先，
  LLVM 并行探索），不阻塞 RTL 重构。

## 10. 对照实验设计（项目科学目标）

同一后端上的三组对照：RV64 / m68k / NWISA。
度量：IPC、发射宽度利用率、rename/调度功耗占比、代码密度、编译时间。
这回答项目的核心科学问题：**显式并行 ISA 在相同 OoO 执行底座上的
性能与能效收益究竟是多少。**

## 11. 内存序模型（C1，v0.4 冻结——R7/R8 用户裁决落文）

**定位：明确定义的弱序模型，与 RVWMO 同族**——系统侧借 RISC-V 特权
架构（§7），混合系统（M/S=RV64，U=NWISA）中两种 ISA 的访存必须共享
一致的内存序语义，否则 per-ISA 内存模型将使共享内存交互无法定义。

### 11.1 基本排序规则（冻结）

1. **默认弱序**：普通 load/store 跨地址无相互排序保证——硬件可自由调度，
   编译器/程序必须显式表达所需排序。显式排序通道：
   (a) `.aq`（acquire）/`.rl`（release）访存后缀，语义同 RVWMO aq/rl 位；
   (b) `fence` 全序屏障（语义 = RVWMO `fence rw,rw`——前后全部读写
       排序）+ `ifence` 指令流同步屏障（取指流与数据访存同步，自修改
       代码/DBT 翻译写后必需——RISC-V fence.i 同语义）（**v1 冻结为
       此两件套**——修订 v0.3 草案的 rw/ro/wo 变体承诺：方向细化变体
       deferred v1.x，双核同步软件绝大多数只需全屏障）；
   (c) `.so` strongly-ordered 后缀（设备访存），语义 = 对本核访存流
       强序 + 不可合并不可推测；I/O 页表属性借 RISC-V PMA/PMP 体系。
2. **同址一致性**（R7 裁决——单线程直觉底线）：同一核内**同一地址**的
   load/store 按程序序保持一致——store→load 同址必见新值（无 fence
   要求）。对齐 ≤8 字节访存单副本原子。
3. **依赖序**：地址依赖、数据依赖经 `@n`/架构寄存器的真依赖链保持顺序
   （与 RVWMO 依赖规则同族）——**bundle 内亦然**：bundle 不消除显式
   依赖边的排序效力。
4. **bundle 内内存操作**（R7 裁决，修订 v0.3 草案第 3 条）：
   - **跨地址无序**：bundle 内不同地址的访存无相互排序（硬件自由调度）；
   - **同址程序序**：同址者按程序序（规则 2）——bundle 内多 store 合法，
     同址多 store 程序序后者胜；
   - 编译器需要跨地址排序时，必须用 `.aq/.rl`/`fence` 显式表达——
     **`;;` group 边界不构成内存序点**（依赖语义≠内存序；v0.3 草案
     "放置于不同 bundle 即可排序"的暗示**废除**）。
5. **bundle 原子性与内存序正交**（R7 关键澄清）：§13 的 bundle 原子提交
   是**异常/提交粒度**概念——它约束本核架构状态何时可见化，**不构成
   跨核可见性保证**：其他核观察本核 bundle 内多个 store 的次序不受
   bundle 原子性约束（可能见到任意交错）。需要跨核排序语义者用
   `.aq/.rl`/`fence`/AMO。
6. **`@n` 与内存序正交**：temp 引用是纯寄存器数据流，不参与内存序。

### 11.2 原子操作（R8 裁决，2026-12-30：LR/SC + AMO 全族 v1 冻结，关闭 Q10）

语义对齐 RV64A（混合系统一致性要求）：

- **LR/SC**：`lr.<sz> rd, [ra]` / `sc.<sz> rd, rt, [ra]`（`.sz ∈ {.w, .d}`）。
  LR 建立保留（reservation），粒度 = **对齐 64 字节**（实现可更大，
  软件不得依赖更小）；SC 成功写内存且 `rd = 0`，失败不写内存且
  `rd = 1`；地址对齐于访问尺寸，否则对齐异常；保留失效条件同 RV64A
  精神（任何核写保留粒度、上下文切换、实现定义事件——软件必须用
  LR/SC 循环重试，不允许假定保留存活）。
- **AMO 全族**：`amoswap/amoadd/amoand/amoor/amoxor/amomin/amomax/
  amominu/amomaxu .w/.d`——`rd = [ra]` 旧值（`.w` 时符号扩展），
  `[ra] = [ra] <op> rt`；单副本原子。带 `.aq/.rl` 后缀同 RVWMO
  aq/rl 排序语义。
- LR/SC/AMO 均入 Base 操作表（§16.4）；µop 映射经 µISA LD_EXCL/
  ST_EXCL/AMO 两半机制（C910 后端既有载体）。

### 11.3 字节序与对齐

- 默认 LE；`.be` 后缀访存按 BE 解释数据字节序（`ld.be`：地址处字节为
  MSB）。**取指一律 LE**（bundle 编码字节序不随后缀/模式变化）。
- 非对齐访存架构允许、硬件动态拆分（§16.2 既有冻结）。**拆分是纯微
  架构机制**（v0.4.1 oracle B-4 精确化）：一次非对齐访存架构上是**一个不可分割
  操作**（随所属 bundle 原子提交；一个 fault slot）——任何一半故障时该操作的
  **全部架构内存效应均不可见**（拆分 store 必须门控/缓冲至两半均可
  完成方可生效——OoO 后端 store 本来就在提交时才写内存，此性质天然
  成立）；`.aq/.rl`/`.so` 排序注释作用于**整个访问**。**单副本原子性
  仅对对齐访问成立**；非对齐访问可能被其他核观察到半更新状态
  （两半各自对齐部分的单副本原子性仍成立，两半之间无原子性保证）。
- **对齐定义**：地址 ≡ 0 (mod 访问尺寸)。
- LR/SC/AMO **必须对齐**，非对齐 = 对齐异常。

### 11.4 与 µISA 的接合

ordering 属性走 logical_uop_t.attributes（**AQ/RL 位载体已具备**——
`.aq/.rl` 无编码缺口）；exclusive 经 LD_EXCL/ST_EXCL function_id。
**属 µISA 演进项（§17 Q16）的仅为**：`.be`/`.so` 后缀属性编码与
AMO 两半拆分的属性细节——不影响本节架构语义冻结。

## 12. 谓词与显式 Carry 模型（A5/C2，v0.4 精确化冻结）

### 12.1 谓词架构（P 扩展，v1 必选组件）

- **32 个谓词寄存器** `p0–p31`，各 1 bit。`p0` 恒真（只读 1），
  保留作无条件执行的编码锚点（Itanium p0 先例）。
- **谓词生产**：比较操作写**一对**互补谓词（Itanium 验证过的设计——
  免除谓词求反操作）。形式冻结（v0.4，oracle A4 修订）：
  `cmp.<cond>.<sz> pd, ra, rb`——**三显式操作数**：`pd` 为目标谓词对编号，
  `ra/rb` 为比较源（立即数源编码同普通 ALU）。`cond ∈ {eq, ne, lt, le,
  gt, ge, ltu, leu, gtu, geu}`（10 条件）；`.sz` 语义同 §16.4 操作表。
  **写语义**：`pd` ← 条件结果，`pd+1` ← 互补；对写**原子**（对异常/
  提交而言是一次写）。**pd 合法域冻结**：偶编号 `p2, p4, …, p30`——
  共 **15 个可用对**（p2/p3 … p30/p31；修正 v0.3 草案 §15"16 对"计数：
  p0 恒真只读不可写，写 p0 或奇编号 pd = **格式级非法**，decoder 必报
  ILLEGAL）。⚠ 对立对编码代价（pair 索引压缩位宽）待 B 类编码冻结
  量化——oracle Q11 注：Scheme A6 操作数字节无独立 pair 索引通道，
  编码冻结时或需 opcode 子块承载，属 v1.0 冻结门（§17 Q11）。
- **谓词消费**：操作可带 `(pq)` 前缀守卫（**守卫执行**）——v0.3 冻结
  原则（A5）：**谓词不作为全谓词化执行模式**。守卫为假的操作**不写回、
  无异常、无副作用**（v0.3.1 冻结保持）。**µop 映射修订（v0.4，oracle
  D2 裁决）**：v0.3 草案"SEL_CMOV µop 映射"是语义错位——SEL_CMOV 是纯
  选择器、无 ALU 子功能，且总是写回；正确的 µop 级要求为：**单 µop，
  旧目标寄存器值为隐含第三源，谓词假 = 写回旧值（merge）**——架构
  观察层面等价于"不写回"（新物理寄存器承载与旧值相同的数据，rename/
  trace 均无架构可见差异）。具体 µISA 编码载体（predicated 属性位 /
  function_id 子族）属 µISA 演进项，随后端实施冻结（§17 Q16）。
  大区域 if-conversion 仍交给分支预测（规则 10——Mahlke 测量全谓词化
  动态指令数 0.83–1.29× 有赢有亏，不做默认模式）。
- **谓词逻辑操作（列表冻结，v0.4）**：`pand pd, pa, pb` /
  `por pd, pa, pb` / `pxor pd, pa, pb` / `pnot pd, pa` / `pmov pd, pa`——
  全部**单谓词目标**（非对立对写）；写 p0 = 格式级非法。
- **v1 谓词化操作白名单**（选择性使用的操作集，v0.3.1 收紧，v0.4.1 终稿）：
  **整数 ALU（add/sub/and/or/xor/not/sll/srl/sra）+ move**——伪操作 neg/mov
  继承其展开形式的守卫性。白名单管辖的是**数据写回谓词执行**；
  控制流守卫（`(pq) jmp/call`，§16.1-4）是分支条件机制，独立于此
  白名单——守卫假 = 不发生控制流转移（call 守卫假 = 不写链接寄存器），
  不属于"谓词化写回"。其余操作一律不可守卫。边界澄清：
  (a) `sel` 自身是 4 操作数无守卫操作（`sel.d rd, pq, ra, rb`：pq 真选
      ra、假选 rb），不属于谓词化操作；
  (b) **守卫 sel 排除 v1**（oracle B4：三向输入+守卫的语义/编码复杂度
      不值，等价表达 = 守卫化两个 move 或 sel+分支）；
  (c) **访存（load/store/atomic）一律排除**（v0.3.1 论证保持：假谓词
      load 无性能意义且引入异常抑制语义分裂；Itanium 谓词化 load 依赖
      NaT/推测机制，属 S 扩展范畴）。条件访存用 sel 序列或分支表达。
  (d) **守卫写仍计架构写**（oracle B4 增补）：谓词化操作的目标寄存器
      在依赖检查中一律按写处理（无论谓词真假——依赖检查是静态的，
      谓词值是动态的）；WAW/RAW 合法性判定不豁免。
- **谓词 WAW 精确规则（v0.4 增补，oracle B4）**：§3.2 (c) 依赖规则对
  谓词一视同仁，且**按对立对展开后判定**——`cmp` 写 pd/pd+1 两个谓词；
  同 group 内两个 `cmp` 写重叠对（如 pd1+1 == pd2）、或 `cmp` 与
  谓词逻辑操作写同一谓词，均为同 group WAW = 依赖级非法。checker
  必须先展开对再查重。
- **谓词寄存器状态**：初值复位为 0（p0 恒真除外）；异常/上下文切换随
  GPR 一并保存恢复；可见性适用 §3.2 (a)-(c) 统一规则（含 R6 严格合法性：
  同 group 内 cmp 写谓词后（program-order 序）guard 读之 = 非法；
  WAR 序合法；bundle 内生产须跨 `;;`，bundle 入口已活跃谓词读取
  无限制——精确措辞见 §3.2 (e) 与 §16.1-7）。

### 12.2 显式 Carry（Base）

- **无独立 CARRY 架构状态位**（v0.3.1 增补冻结，关闭 SG-02）：
  carry 的载体**就是谓词寄存器**——既不多设 1-bit 架构位，也不占用
  GPR。这是 Itanium 无 flags 哲学的推广：所有条件信息统一收敛到
  谓词域，谓词逻辑操作（pand/por/pxor/pnot/pmov）可直接组合 carry
  与比较结果。上下文切换/异常不引入额外状态种类。
- 无隐式 flags。多精度算术经显式 carry 链（**精确语义冻结，v0.4**）：
  - `add.c rd, cout, ra, rb`：`rd = (ra + rb) mod 2^64`；
    `cout = carry-out`（即 `(ra + rb) ≥ 2^64`，无符号溢出位）写**谓词**。
  - `adc rd, cout, ra, rb, cin`：`cin` 为谓词输入（0/1）；
    `t = ra + rb + cin`；`rd = t mod 2^64`；`cout = (t ≥ 2^64)`。
  - `sub.c rd, cout, ra, rb`：`rd = (ra − rb) mod 2^64`；
    `cout = borrow-out`（即 `ra <u rb`，无符号借位）。
  - `sbc rd, cout, ra, rb, cin`：`t = ra − rb − cin`（模 2^65 意义）；
    `rd = t mod 2^64`；`cout = (ra <u rb + cin)`（含 cin 引发的借位：
    等价式 `(ra <u rb) || (ra == rb && cin == 1)`）。
  - 操作数位数冻结：**64-bit only**（v1 无 .w carry 变体——多精度链
    以 64 位字为单位是自然用法；m68k 32 位多精度可经掩码构造）。
  - cout 为**单谓词写**（非对立对——carry 不是比较）；cout 合法域
    p1–p31（**写 p0 = 格式级非法**，decoder 必报 ILLEGAL——与 §12.1
    cmp/谓词逻辑写 p0 及奇编号 pd 同分类，§13.8(a)），cin 可读任意
    谓词含 p0（恒真——`adc` 配 cin=p0 等价于加 1 进位，正当用法）。
  - ⚠ 4–5 操作数操作的**编码通道未解决**（oracle C1：T4 O 音节仅 3 个
    操作数字节）——属 v1.0 编码冻结门（§17 Q11 合并登记），不影响
    语义冻结。
- 进位链跨 `@n`：carry 是谓词，谓词不能是 `@n`（`@n` 仅整数值 64bit）——
  **裁决（v0.3）**：多精度链的 carry 必须走架构谓词寄存器；bundle 内
  carry 链经 `;;` 边界可见性规则传递。此约束接受——多精度链操作数少、
  链路短，架构谓词压力可忽略。
- 移位/位操作不写任何标志；溢出检测经显式比较序列（无 OF——RISC-V 哲学，
  编译器验证表明溢出检测实际用例极少且可用无符号比较构造）。

### 12.3 与传统 CCR ISA 的对照意义

m68k 前端（兼容目标）的 flags 在插件内处理：m68k CCR → µop 级显式
flags 操作数（µISA pred_src class=FLAGS）——NWISA 的显式谓词/Carry 与
m68k 的隐式 flags 在 µISA 层统一为**条件操作数**，这正是统一 µISA
设计（uop-spec §1.2 pred_src/pred_dst）的架构验证。

## 13. 异常模型（C5，v0.4 冻结）

1. **精确异常粒度 = Bundle 边界**。规则 5（块 = 原子提交与精确异常单位）。
   bundle 内操作要么全部完成，要么全部不发生（从架构状态视角）。
2. **异常报告**：`bundle PC`（bundle 起始地址）+ `fault slot index`
   （bundle 内故障操作序号）+ exception cause（ISA 无关分类映射，
   µISA exception_class 直接复用）。细节经 isa_meta 旁表机制（mtval 类）。
3. **`@n` 不参与异常恢复**：temp 值无架构可见性（A2）；异常边界只需
   架构寄存器一致。这取消了 TRIPS 式块内回滚的复杂度——因为 `@n`
   write-once 且无架构别名，恢复语义天然简单。
4. **拆分鲁棒性**（Q8 落地）：窄实现把 bundle 拆成多个 dispatch 组时，
   精确异常语义不退化——提交粒度仍是 bundle（macro_t + COMMIT_GROUP
   载体已具备）。实现代价：拆分后的 µop 组必须聚合退休，这正是既有
   双层退休设计（README §4）的目标场景之一。
5. **中断**：仅可在 bundle 边界采样（无 bundle 内中断点）——与精确
   异常粒度一致，简化恢复。
6. **重入/重启**：v1 无部分进度状态（m68k 式 restartable 是兼容前端的
   内部机制，不暴露于 NWISA 架构面）。
7. **多故障与返回点（v0.3.1 冻结，v0.4 oracle B5 修订二分）**：同 bundle
   内多个操作故障时报告 **program order 最靠前**者。返回点按异常类别
   二分（v0.4 冻结——修订 v0.3.1"一律重执行入口"：该规则使 syscall
   无限重入）：
   (a) **故障类**（load/store fault、非法指令、对齐异常等被动异常）：
       返回点 = **重执行 bundle 入口**（bundle 原子提交的推论——无
       部分完成态可返回）；
   (b) **同步陷入类**（`syscall`/`ebreak`——主动陷入，操作本身语义完整）：
       返回点 = **下一 bundle 入口**（陷入操作不重执行——与 RISC-V
       mepc+4 惯例的软件效果等价，由硬件直接给出）。
   fault slot index 编号规则（v0.4 冻结）：操作在 bundle 内的
   **program order 序号**（汇编文本序），**从 0 起计**；literal 槽不是
   操作不计数；duplex 半音节两个操作各占一个序号。编码槽位是布局概念，
   fault slot 是语义序号，二者解耦。
   **陷入/故障交互规则（v0.4.1 冻结，oracle B-5）**：
   (i) 陷入类仅当 bundle **无任何故障类异常**且完整提交时才投递——
       bundle 全部架构效应（寄存器写、内存、控制流 next-PC）先完成，
       然后陷入；返回点 = **bundle 提交的下一入口**（含分支生效时
       的分支目标——控制流语义的直接推论）。
   (ii) bundle 内存在任何故障类异常 → 故障优先（program order 最靠前
       者），bundle 不提交，陷入**不投递**（重执行时若故障消失则
       陷入按 (i) 正常发生——无丢失无重复）。
   (iii) **简化冻结**：每 bundle 至多一个陷入类操作（syscall/ebreak），
       违例 = 格式级非法；陷入类与控制流操作**同 bundle 共存合法**
       （返回点规则 (i) 已消解歧义——返回点为分支目标恰是正确语义：
       陷阱返回后从跳转后的世界继续）。
8. **非法 bundle 的职责划分（v0.3.1 增补冻结，关闭 SG-17）**：
   (a) **格式级非法**（格式号非法、字段越界、`@n` 超窗、立即数槽错位、
       写 p0/奇编号 cmp 目标、多控制流/多陷入同 bundle、控制流不在
       末 group 等编码可判定项）：解码器**必须**检出并报 ILLEGAL
       （macro.exception_class 权威，µISA 既有机制）。
   (b) **依赖级非法**（同 group 跨操作 RAW、同 group WAW、`@n` 先用后产、
       跨 `.end` 引用等数据流图合法性——v0.4 R6 扩充）：行为**未定义**
       （§3.1 推论）——汇编器
       constraint checker 承担静态拒绝，硬件**不保证**检出；
       硬件可实现性检查作为 debug 辅助属实现自由，不构成架构契约。
   理由：依赖级检查进硬件译码关键路径 = 把编译器成本转嫁为每拍硬件
   成本，违背 EPIC 分工哲学（编译器声明、硬件信任）；格式级检查廉价
   且是非法编码防护的必要最小集。

## 14. temp 窗口与 µISA 的接合细则（A2 补充，v0.3）

| 项 | 规则 |
|---|---|
| 窗口大小 | 16/bundle（架构上限）；编译器目标 ≤8 活跃 |
| 编号 | `@0`–`@15`，bundle 内 write-once |
| 映射 | NWISA `@n` ↔ µISA TEMP_INT idx n（FP 时 TEMP_FP idx n），一对一 |
| 生命周期 | bundle 开始分配，`.end` 死亡；`;;` 边界可跨读不可重写 |
| 异常 | 无架构可见性，不参与保存/恢复 |
| 类型 | 整数值 64bit（v1）；FP/vector temp 随扩展定义 |
| 谓词 | **谓词不可为 `@n`**（`@n` 仅承载 64-bit 整数值——§3.2 定义-使用序条款）；谓词走架构 p0–p31 |

## 15. 寄存器堆冻结评估（C3，v0.3）

- **64 GPR**：冻结。依据：(a) 编码 6bit/寄存器，操作数字节 8bit 可容纳
  类别前缀（B2 评估前提）；(b) rename 张力（§3.3 用户指出 64×96 PRF
  紧张）的量化：C910 现状 32 架构 → 96 物理整数（ratio 3×）；
  64 架构同 ratio 需 192 物理——**评估结论：高性能版 160–192 物理寄存器
  + banking 是既有认识，不改架构计数**；temp 走独立小 PRF 进一步减压
  （`@n` 无推测恢复需求——A2 无架构可见性推论）。
- **r0 = 0**：冻结（硬零寄存器，RISC-V 先例；编码上免特殊 case）。
- **64 FPR**：冻结（v1 无 F 扩展但编号空间保留，避免未来二进制断裂——
  规则 12）。
- **32 PR**：冻结（§12；对立对写法下 pd 合法域为偶编号 p2–p30 →
  **15 个可用对**（v0.4 修正 v0.3 草案"16 对"计数——p0 恒真只读
  不可写），对齐 Itanium 经验密度）。
- **断言**：寄存器计数的二进制契约稳定性（规则 12）要求**一次定对**；
  本节冻结是基于编码/物理/证据三维的当前最优，v1.0 评审时复核。

## 16. 控制流与访存操作数形式（v0.3.1 增补冻结，关闭 SG-06/SG-13/SG-09/SG-16）

### 16.1 控制流（关闭 SG-06/SG-13）

1. **每 bundle 至多一个控制流操作**，且必须在 bundle 的**最后一个
   group**；branch 生效点语义上在 bundle 末尾（bundle 原子提交的推论——
   否则块内分裂出两个提交单位）。**违例分类冻结（v0.4）**：bundle 内
   出现第二个控制流操作、或控制流操作不在末 group = **格式级非法**
   （编码可判定——decoder 必报 ILLEGAL，§13.8a 类）。
2. **无延迟槽**（MIPS 教训为业界共识；OoO 后端上延迟槽是纯包袱）。
3. **跳转目标必须是 bundle 入口**（规则 5：禁止跳入块中间）。
   **硬件可执行检查（v0.4 oracle B5 精确化）**：R3 音节粒度变长下，
   硬件**无法**从地址本身判定其是否为真实 bundle 入口——硬件仅检查
   **32-bit 音节对齐**（非对齐目标 = 取指对齐异常）；跳入"对齐但非
   真实入口"的目标属**软件防止义务**（行为未定义——译码将命中垃圾
   编码，多数因格式级非法而 ILLEGAL，但不保证）。汇编器/链接器负责
   对齐与入口保证。
4. **分支条件 = 谓词 guard**（`(pq) jmp` 形式）；无隐式 flags 分支；
   无条件跳转 = guard 省略或 `(p0)`。
5. **链接（v0.4 冻结精确语义；链接寄存器 v0.4.3 Q13 用户裁决落章）**：
   `call` 写返回地址 = **下一 bundle 入口地址**（当前 bundle 起始 PC +
   本 bundle 字节长——变长编码下由译码得出，无歧义）到 **r31**；
   `ret` 语义 = 间接跳转 `jmp r31`。**r31 为架构冻结的链接寄存器**
   （Q13-1 用户裁决 2026-12-30：`call` 编码无 rd 字段，链接目标寄存器
   是硬件隐式固定的架构契约，非纯软件约定——故从"ABI 约定"升格为
   架构冻结项）。不引入专用链接寄存器种类（RISC-V JAL 哲学简化版）。
6. **分支偏移语义（v0.4 冻结）**：PC 相对**有符号字节偏移**，
   基准 = **本 bundle 起始 PC**；偏移宽度/范围随 v1.0 编码冻结
   （预期 32-bit literal 或字段，范围 ±2GB 档）；间接跳转（`jmp rX`/
   `ret`）目标为全 64-bit 寄存器值（音节对齐，见规则 3）。
7. **控制流操作的谓词守卫**（v0.4.1 冻结）：guard 谓词不得被同 group
   内 **program-order 先于 reader 的操作**写（同 group RAW，R6）；
   同 group 内 program-order 在 reader **之后**写该谓词属 WAR——
   **合法**（guard 读 group 入口快照值，写在边界生效）。若 guard 读
   本 bundle 内生产的谓词，生产者须在**先前 group**；**bundle/group
   入口时已活跃的谓词**（含 p0 恒真、前 bundle/前 group 定义的）读取
   完全合法——普通条件分支的典型用法正是读前 bundle 生产的谓词。

### 16.2 访存操作数与边界语义（关闭 SG-09/SG-16）

1. **地址形式**：`[base + imm12]` 为基本形；索引形 `[base + idx]`（T-Head
   lrb/srb 族先例）入 Base；**地址更新访存不做 v1**（auto-inc 留给编译器
   显式 add——v0.2 §6 映射表 1–2 µop 目标不变）。
2. **非对齐访存**：架构语义**允许**，硬件动态拆分（复用 C910 secd 机制，
   §6 映射表既有决策）；编译器应假设非对齐性能惩罚存在但语义透明。
   显式 `.be` 大端限定访存（load/store 后缀）纳入 Base（§4 字节序行
   已冻结"支持显式 BE 访存"）。
3. **除零/溢出**（RISC-V 惯例采纳，依据：无 flags 架构不应让算术边界
   产生控制流副作用）：`div/divu/rem/remu` 除零**不异常**——div 商 = -1
   （有符号）/全 1（无符号），rem 余 = 被除数；有符号溢出
   （INT_MIN / -1）商 = INT_MIN、余 = 0。
4. **移位量**：移位量取低 6 bit（`.d`）/ 低 5 bit（`.w`），寄存器与
   立即数同源规则——掩码语义，不异常（RISC-V 惯例；变量移位全宽判定
   的硬件成本不值得）。
5. **`mulh` 族**：`mulh`（signed×signed）、`mulhu`（unsigned）、
   `mulhsu`（signed×unsigned）三件套入 Base，高位语义同 RISC-V。

### 16.3 操作数通则（v0.4 新增，配合 §16.4）

- 汇编语法上**任何非目标、非谓词位、非访存地址组成的源操作数位置**
  （含 `sel` 的 `ra/rb`、`st` 数据 `rt`、cmp/ALU/shift 源）都可为：
  寄存器 / 小立即数 / literal——编码差异由汇编器消解（§8 Q2/Q6），
  语义层统一。**排除项仅**（**erratum R-14 v0.4.3 逐位置精确化**——
  "寄存器"含义原行文未分化 GPR 与 `@n`，精确化记录既有实现意图，
  无行为变更）：（i）访存基址 `ra`、索引形索引 `rb` 必须为**架构
  GPR**（`@n` 不可用作地址组成——地址生成属持久数据流，`@n` 是
  bundle 局部瞬态通道）；（ii）AMO/SC 数据 `rt` 必须为**架构 GPR 或
  `@n` temp**（寄存器类操作数，排除立即数/literal）；（iii）`st` 数据
  `rt` 不受排除（依通则：GPR/`@n`/小立即数/literal）。排除项设计理由：
  地址计算不引入立即数代数——地址形式冻结于
  §16.2-1；AMO 数据经寄存器是裂化实现的自然约束）。
- **立即数语义分层（v0.4.1 冻结，oracle B-2——R5 精化）**：
  (a) **6-bit 小立即数字段语义 = 符号扩展**（解释域 **−32..+31**）——
      精化 R5"0–63"字面表述：同 64 码点、同编码成本，但符号解释
      使算术负常量（栈调整/递减/掩码——高频）可免费编码；超出范围
      的正负常量走 literal 槽。
  (b) **移位量语义不受 (a) 影响**：寄存器/立即数移位量一律取**低 6 bit**
      （`.w` 时低 5 bit）——6-bit 字段经符号扩展后低 6 bit 恒等于字段
      原值，故 32–63 移位量全覆盖（R5 密度证据保持有效：70.1% 落在
      32..63 的移位立即数不受影响）。
  (c) **32-bit literal 符号扩展**至 64-bit；**64-bit literal** 全宽。
      `.w` 操作结果按通则符号扩展，立即数输入先按本条扩展再参与
      32 位截断运算。
  (d) 访存偏移 imm12 符号扩展（§16.2-1）。
- 操作尺寸后缀 `.sz ∈ {.w, .d}` 的通则：`.d` = 全 64-bit；`.w` = 低 32 位
  参与运算，**结果符号扩展至 64-bit** 写回（RISC-V W 惯例）。访存尺寸
  后缀独立规定（§16.4 内存行）。`div/rem` 的 `.w` 形式 INT_MIN 指
  **32 位** INT_MIN（−2^31），溢出/除零规则同 §16.2-3 按 32 位判定，
  结果符号扩展。

### 16.4 Base/P 操作语义表（v0.4 规范性冻结——oracle B1；模拟器 golden 模型的单一事实源）

> 本表是 v1 操作语义的**规范性定义**。`doc/arch/nwisa/toolchain-design.md`
> §1.2 的操作表若与本表冲突，以本表为准。表内 `rd` 写 r0 的语义：结果
> 丢弃但操作**执行**（含内存/异常效应——RISC-V 惯例）。

**整数算术/逻辑/移位**（格式 `op.<sz> rd, ra, rb`；可带 `(pq)` 守卫——
白名单内，§12.1）：

| 操作 | 语义（mod 2^64 环绕，无溢出异常——§16.2-3 精神） |
|---|---|
| `add` | `rd = ra + rb` |
| `sub` | `rd = ra - rb` |
| `and` / `or` / `xor` | 位运算 |
| `not` | `rd = ~ra`（单源，`op.<sz> rd, ra`） |
| `sll` / `srl` / `sra` | 移位，量取低 6 bit（`.w` 时低 5 bit）；sra 算术右移 |
| `neg` / `mov` | 汇编伪操作（=`sub rd, r0, ra` / `or rd, ra, r0`），不独立分配 opcode |

**乘法/除法**（`.sz ∈ {.w, .d}`；除零/溢出规则冻结于 §16.2-3——不异常，
RISC-V 惯例结果值）：

| 操作 | 语义 |
|---|---|
| `mul` | `rd = (ra × rb) mod 2^64`（低位积；`.w` = 32×32 低 32 符号扩展） |
| `mulh` / `mulhu` / `mulhsu` | 64×64 高 64 位，signed×signed / unsigned×unsigned / signed×unsigned。**仅 .d**（`.w` 高位积可经 `.d` mul+移位构造） |
| `div` / `divu` / `rem` / `remu` | 商/余，舍入向零（RISC-V）；div 除零商=-1/全1，rem 除零余=被除数，INT_MIN/-1 溢出商=INT_MIN 余=0 |

**显式 carry 链**（语义公式冻结于 §12.2）：`add.c` / `adc` / `sub.c` /
`sbc`——64-bit only；cout 写单谓词（p1–p31），cin 读谓词。

**比较与谓词逻辑**：`cmp.<cond>.<sz> pd, ra, rb`（对立对写，§12.1）。
**条件语义冻结（v0.4.1 oracle M-3）**：`eq/ne` = 截宽后位相等性；
`lt/le/gt/ge` = **有符号**解释；`ltu/leu/gtu/geu` = **无符号**解释。
`.sz` 决定参与比较的位宽：`.d` 全 64 位；`.w` 取两源低 32 位，
按条件的有/无符号性解释（与 §16.3 截断通则一致）；比较结果本身
无符号扩展问题（输出是 1-bit 谓词）。立即数源按 §16.3 (a)/(c) 扩展后截断参与。`pand/por/pxor/pnot/pmov`（单目标，§12.1）。

**select**：`sel.d rd, pq, ra, rb`——`pq` 真 `rd = ra`、假 `rd = rb`；
**仅 .d**、无守卫变体（§12.1 白名单注）；pq 可读 p0（恒选 ra——无意义
但合法）。

**内存**（地址形式 §16.2-1；`[ra+imm12]` 或 `[ra+rb]` 索引形）：

| 操作 | 语义 |
|---|---|
| `ld.b` / `ld.bu` / `ld.h` / `ld.hu` / `ld.w` / `ld.wu` / `ld.d` | load，尺寸 b/h/w/d；无 u 符号扩展、u 零扩展 |
| `st.b` / `st.h` / `st.w` / `st.d` | store（`st.<sz> rt, [addr]`——rt 为数据，操作数序 store 数据在前） |
| `ldx.<sz>[u]` / `stx.<sz>` | 索引形变体（T-Head lrb 族先例；**无缩放**——缩放由显式移位表达） |
| `.be` 后缀 | 数据字节序按 BE（§11.3）；可与上表任意 load/store 组合 |
| `.aq` / `.rl` / `.so` 后缀 | 排序注释（§11.1）。**组合范围（v0.4.2 erratum R-3 精确化）**：`.aq`/`.rl` 可与 load/store/LR/SC/AMO 组合（原子行下详）；**`.so` 仅可与普通 load/store 组合**——`.so` 修饰原子操作 = 格式级非法。理由：`.so` 是设备访存强序通道，原子操作面向一致性内存同步，二者语义域不相交；强序设备访存不需要原子 RMW（MMIO 读改写由驱动经普通访存+fence 编排） |

**原子**（§11.2 冻结，R8；语法形式 v0.4.1 冻结）：`lr.<sz> rd, [ra]`；
`sc.<sz> rd, rt, [ra]`；`amo<op>.<sz> rd, rt, [ra]`（`op ∈ {swap, add,
and, or, xor, min, max, minu, maxu}`，`.sz ∈ {.w, .d}`）——`ra`/`rt`
必须寄存器（§16.3 排除项）。全部必须对齐（非对齐 = 对齐异常）；
AMO `.w` 旧值符号扩展。**LR/SC/AMO 可带 `.aq/.rl` 后缀**（同 RVWMO
aq/rl 位语义）；**`.be` 与 `.so` 均不适用于原子操作**（`.be`：原子
数据单元无字节序 reinterpret 空间——BE 环境用 `.be` 普通访存组合或
软件处理；`.so`：v0.4.2 erratum R-3，见上表后缀行）。

**控制流**（§16.1）：`(pq) jmp <imm>` / `(pq) jmp ra`（间接）/
`(pq) call <imm>` / `ret`（=`jmp r31` 语义糖，ABI 寄存器终稿随 Q13）。
guard 省略 = 无条件。

**系统**：`syscall` / `ebreak`（§13.7-7(b) 陷入类）；`fence` / `ifence`
（§11.1）；`nop`（独立操作，占一个操作槽/program order 序号；汇编器亦可
生成 `add.d r0,r0,r0` 形式——编码冻结时定夺占位 opcode 分配）。

> **操作数来源注记**：`slt/sltu` 不设独立操作——`cmp`+`sel` 两操作序列
> 表达（条件进谓词域正是本架构的设计意图）。地址更新访存不做 v1
> （§16.2-1）。FP 操作随 F 扩展，不在 v1 Base。

## 17. 开放问题登记（v0.4 快照）

| # | 问题 | 状态 | 去处 |
|---|---|---|---|
| ~~Q1~~ | ~~格式目录具体布局~~ | **✅ 关闭（v1.0 编码冻结，2026-12-30）**：冻结门 (a)–(g) 全部关闭——X 辅助音节（4-5 操作数/guard/修饰符通道）、byte-aligned 字段、16 格式目录、opcode 预算 178/256、容量契约——见 §8 | — |
| ~~Q2~~ | ~~操作数域编码~~ | **✅ 关闭（v1.0 编码冻结）**：Scheme A6 比特级映射冻结（§8.1，E-3 规范性章节） | — |
| ~~Q6~~ | ~~立即数槽布局~~ | **✅ 关闭（v1.0 编码冻结）**：尾部固定 L 槽 + 宽度判别/偶对齐对/canonical 去重规则全冻结（§8.1） | — |
| ~~Q10~~ | ~~Base AMO 族 vs 仅 LR/SC~~ | **✅ 关闭（R8，2026-12-30）：LR/SC+AMO 全族 v1 冻结（§11.2）** | — |
| ~~Q11~~ | ~~对立谓词对/4–5 操作数操作编码通道~~ | **✅ 关闭（v1.0 编码冻结）**：X 音节 byte-aligned 通道（§8.1 冻结门 a/b 解答） | — |
| Q12 | v1 谓词化操作白名单终稿 | **✅ 终稿（§12.1，v0.4.1 含 not）**：整数 ALU（add/sub/and/or/xor/not/sll/srl/sra）+ move；sel 自身非谓词化、守卫 sel 排除、访存排除 | oracle 复核通过 |
| ~~Q13~~ | ~~syscall ABI 寄存器分配终稿 + call/ret 链接寄存器~~ | **✅ 关闭（用户裁决 2026-12-30，v0.4.3 落章）**：r31 架构链接寄存器；syscall 号 r8/参 r1–r6/返 r1；函数分区见 `doc/arch/nwisa/abi.md` | — |
| Q14 | Branch Target 寄存器（8 可选）是否需要 | 未评估 | v1.x 再议 |
| ~~Q15~~ | ~~bundle/group 容量上限~~ | **✅ 关闭（v1.0 编码冻结）**：13/13/13 catalog-derived + aux/槽位资源契约（§8.1） | — |
| Q16 | µISA 演进需求包（v0.4.1 补全登记） | 新开放：predicated 写回语义载体、cmp 对写约定、macro_t.inst_len 扩容、64-bit literal imm 载体、`.be`/`.so` 属性编码、AMO 裂化属性细节、carry 四操作 function_id 与谓词进位语义、PRED_OP 谓词逻辑 function_id（pand/por/pxor/pnot/pmov）、sel→SEL_CMOV 映射与真假源序、pred_src guard vs cin 数据判别位、假守卫写回的 trace/commit 过滤规范 | 随 NWISA 译码器/后端实施 |
| Q17 | syscall/trap 元数据的 CSR/isa_meta 字段级规则 | oracle B5 登记：bundle PC+fault slot+cause 的字段级映射 | 随系统侧实施（非 v0.4 阻塞） |

> SG 关闭核对保持 v0.3.1 记录；v0.4 oracle 评审（2026-12-30，FREEZE-
> WITH-AMENDMENTS）修订核对：A1/A2/A3 ✅ §3 严格合法性重写（R6）；
> A4 ✅ §12.1 cmp 形式/pd 域/对计数；A5 ✅ §12.2 精确公式；A6 ✅ §12.1
> µop 映射修订+§6 注 2；B1 ✅ §16.4 规范性操作表；B2 ✅ §11 重写（R7）；
> B3 ✅ §3.2(e) 对抗用例；B4 ✅ §12.1 谓词 WAW/列表/p0 规则；B5 ✅ §13.7
> 返回点二分+§16.1 精确化+fault slot 编号；C1/C2 → §8 Q1 冻结门登记
> （不阻塞 v0.4 spec 冻结，阻塞 v1.0 编码冻结）；D1 ✅ §6 注 1（R6 拆除
> rename 陷阱）；D2 ✅ §6 注 2/§12.1；D3 ✅ §6 注 3。**toolchain-design.md
> 需同步**（其 checker 规则与 v0.4 严格合法性方向一致但条文措辞、
> mulhsu 缺失、SG-02/03 陈旧状态需修订——同步责任在工具链 lane 启动时，
> 以本文件为准）。

---

> v0.4 修订注记（2026-12-30）：用户裁决 R6（同 group 严格合法性）/
> R7（跨址无序+同址程序序内存模型）/R8（LR/SC+AMO 全冻结）落文；
> oracle FREEZE-WITH-AMENDMENTS 全部 blocking/major 项修订完成。
> v0.3 历史注记：初版 2026-12-28，Elbrus/EPIC 研究回填。
---

> v0.2 历史注记：初版 2026-12-28，Elbrus/EPIC 研究回填。v0.3 变化点
> 已在头部状态段列明；本节以下为 v0.2 遗留说明性内容的位置索引，
> 全部实质内容已并入上方对应章节。
