# NWISA — 原生数据流 VLIW 架构设计文档 v0.4

> 状态：v0.4 草案（未冻结），2026-12-30。v0.4 = oracle FREEZE-WITH-
> AMENDMENTS 修订轮：用户裁决 R6（同 group 严格合法性——拆除快照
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
  读写同一架构寄存器 = 未声明依赖 = 依赖级非法**（行为未定义，checker
  静态拒绝，R6——见 §3.2 (c) 精确规则）。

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
      - `cmp` 写 p2/p3 与 guard 读 p2 在同一 group → **非法**；
        guard 须读上一 group 或更早 group 写的谓词。
      - 上例 `add.d r1, r1, 8` 两次出现：各自为自读写（合法），
        二者之间无跨操作依赖（写不同寄存器 r1/r2）。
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

- **syscall ABI**：`syscall` 操作（Base）。语义 = 同步异常，bundle 边界
  精确。寄存器分配**草案作废重议**（v0.3.1 注：原草案返回值写 r0 与
  §15 r0 恒零冻结冲突——Q13 登记，终稿随汇编器 ABI 文档；
  方向：参数/返回值统一走高编号段或仿 RISC-V a0–a7 低编号段，
  但避开 r0/r31 锚点）。
- **ELF**：新 machine type `EM_NWISA`（申请正式号前用 OS-specific 范围
  占位）；relocation 类型最小集：绝对 64/32、PC 相对 32/26（branch 距离）、
  bundle 对齐约束由 section alignment 表达而非重定位。
- **signal frame**：保存 GPR × 64 + PR × 32 + PC（bundle 对齐）+
  fault-slot/exception 元数据；**不保存任何 `@n`**（已死态，A7）。
- **ptrace**：debug 借 RISC-V Debug 体系；NWISA 视角仅需暴露 GPR/PR/PC。

## 8. 编码设计问题（v0.4 状态）

- **Q1 音节/格式**：格式目录制变长，**冻结方向用户背书（R4，2026-12-30）**：
  F3 派生格式目录（12–16 种合法布局）+ **6-bit 格式号字段** + 尾部固定
  literal 槽 + **8-bit opcode** + `;;` group 掩码入 header。音节位置在每种
  格式内固定。依据：V0-E/V0-E2 评估——冻结候选 T4 密度 ALU-heavy
  38.1–41.8 / m68k-like 44.9–47.0 b/op（p=0→1），填充 2–6%。
  **v1.0 冻结门（v0.4 oracle C1/C2 增补——全部关闭前不得冻结目录）**：
  (a) **4–5 操作数操作编码通道**——`sel`（4）、`add.c`（4）、`adc`（5）、
      守卫 ALU（dst+2src+guard=4）超出 O 音节 3 操作数字节容量；需宽
      操作音节/第二操作数音节/opcode 子块其一；
  (b) **guard 谓词与 `.aq/.rl/.be/.so` 修饰符通道**——T4 无承载字段；
  (c) **64-bit literal 规则**：宽度判别、高低字序/对槽对齐、LIT-ref 索引
      语义、32/64 去重交互；
  (d) **D 音节语义**：3-bit 操作数的寄存器/立即数判别、flags 定义、
      opcode 表映射、`;;` 与 D 槽的 grp_mask 交互；
  (e) **opcode 预算重计**——v0.3.2 的"124/256 已分配"基于过时枚举
      （cmp 10 条件非 6、mul/div 8 操作非 4、缺 carry/pred-logic/fence/
      system/LR-SC-AMO/ld 全尺寸族）；按 v0.4 操作表（§16.4）精算约
      **160–190 码点**（未含修饰符变体），8-bit opcode 仍可容纳但
      余量 ~60–90 而非 132；修饰符若走 opcode 变体可能溢出——冻结前
      必须产出从 §16.4 生成的完整分配表；
  (f) **目录覆盖缺口**（V0-E2 §4.1 修正）：256/384/512 缺 no-L 格式、
      384 缺 ≥2-L 格式（64-bit literal 无法放置）；R3"任意变长"与有限
      格式集的关系需明文（**合法长度集 = 格式目录条目集**——R3 含义
      是编码机制允许任意 N，目录选定条目）；
  (g) **Q15 容量上限冻结**（T4 事实帽 13 ops/bundle——架构上限须明文）。
  原三项补验（duplex 标定/16-reg 窗/T1 重跑）已由 V0-E2 完成或裁决
  （T2 结论：v1.0 维持 D8 8-reg 基线）。
- **Q2 `@n` 编码**：**Scheme A 冻结方向（R4 涵盖）**——操作数字节 =
  2-bit 类别前缀 + 6-bit 载荷 + bit5 子类细分；arch-reg 64 GPR/FPR 无需
  算术直译；temp 4 bit 子域；小立即数免费编码。依据：V0-E §5 量化——
  240/256 有用码点、7-bit 平铺+逃逸不可行（208–216 目标 > 128 码）。
  终稿随 v1.0。
- **Q3 `;;` Group 边界语义**：**已冻结**（A3，§3.2）。
- **Q4 谓词深度**：**已冻结**（A5，§12）。
- **Q5 stop/bundle end**：**已冻结**——bundle 长度由 header 格式号自含，
  无独立 stop bit 流；group 边界（`;;`）是独立的 1 bit/音节或格式属性（A4）。
- **Q6 立即数**：**尾部固定 L 槽冻结方向（R4 涵盖）**——格式号声明
  literal 槽数；32-bit literal 占 1 字、64-bit 占 2 字；bundle 内 literal
  去重。小立即数免费编码进操作数字节，**宽度裁决 6-bit（0–63），
  Scheme A6（用户裁决 R5，2026-12-30）**——修订 v0.2 C6 的 0–31 条款。
  依据：V0-E2 T3 量化——64-bit 移位立即数 70.1% 落在 32..63，密度收益
  ALU-heavy -4.98 / m68k-like -2.82 b/op（p=0.5）；代价（操作数字节
  256 码点占满、损失 ~40 个类别预留子码）经评估可承受——LIT-ref 迁入
  TEMP16–31 原 16 码（4-bit 索引正好覆盖最大 15 槽），演进主渠道是
  opcode 空间（132 空闲）。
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
   (b) `fence` 全序屏障 + `ifence` 指令流同步屏障（**v1 冻结为此两件套**——
       修订 v0.3 草案的 rw/ro/wo 变体承诺：方向细化变体 deferred v1.x，
       双核同步软件绝大多数只需全屏障）；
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
- 非对齐访存架构允许、硬件动态拆分（§16.2 既有冻结）；**单副本原子性
  与 `.aq/.rl` 排序保证仅对对齐访问成立**——非对齐拆分的两半各自有序，
  两半之间无原子性/排序保证（跨页拆分可能部分完成+精确异常重执行）。
- LR/SC/AMO **必须对齐**，非对齐 = 对齐异常。

### 11.4 与 µISA 的接合

ordering 属性走 logical_uop_t.attributes；exclusive 经 LD_EXCL/ST_EXCL
function_id——载体已具备。**AMO 两半拆分、`.aq/.rl`、`.be` 后缀的
µop 属性编码属 µISA 演进项**（§17 Q16 登记），不影响本节架构语义冻结。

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
- **v1 谓词化操作白名单**（选择性使用的操作集，v0.3.1 收紧，v0.4 终稿）：
  **整数 ALU（add/sub/and/or/xor/sll/srl/sra）+ move**——此外一律不可守卫。
  边界澄清：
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
  同 group 内 cmp 写谓词后 guard 读之 = 非法，须跨 `;;`——见 §3.2 (e)
  对抗用例）。

### 12.2 显式 Carry（Base）

- **无独立 CARRY 架构状态位**（v0.3.1 增补冻结，关闭 SG-02）：
  carry 的载体**就是谓词寄存器**——既不多设 1-bit 架构位，也不占用
  GPR。这是 Itanium 无 flags 哲学的推广：所有条件信息统一收敛到
  谓词域，谓词逻辑操作（pand/por/pxor/pnot）可直接组合 carry 与比较
  结果。上下文切换/异常不引入额外状态种类。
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
    p1–p31（写 p0 非法），cin 可读任意谓词含 p0（恒真——`adc` 配
    cin=p0 等价于加 1 进位，正当用法）。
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
8. **非法 bundle 的职责划分（v0.3.1 增补冻结，关闭 SG-17）**：
   (a) **格式级非法**（格式号非法、字段越界、`@n` 超窗、立即数槽错位等
       编码可判定项）：解码器**必须**检出并报 ILLEGAL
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
| 谓词 | **谓词不可为 `@n`**（§12.2 裁决）；谓词走架构 p0–p31 |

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
5. **链接（v0.4 冻结精确语义）**：`call` 写返回地址 = **下一 bundle
   入口地址**（当前 bundle 起始 PC + 本 bundle 字节长——变长编码下
   由译码得出，无歧义）到 ABI 约定 GPR；`ret` 语义 = 间接跳转到
   寄存器目标（ABI 约定同一 GPR，候选 r31——终稿随 ABI 文档，Q13
   合并处理）。不引入专用链接寄存器种类（RISC-V JAL 哲学简化版）。
6. **分支偏移语义（v0.4 冻结）**：PC 相对**有符号字节偏移**，
   基准 = **本 bundle 起始 PC**；偏移宽度/范围随 v1.0 编码冻结
   （预期 32-bit literal 或字段，范围 ±2GB 档）；间接跳转（`jmp rX`/
   `ret`）目标为全 64-bit 寄存器值（音节对齐，见规则 3）。
7. **控制流操作的谓词守卫**：guard 谓词必须在**先前 group** 生产
   （R6：同 group cmp→guard 非法——§3.2 (e) 对抗用例）。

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
4. **移位量**：寄存器移位量取低 6 bit（64 位数据）——掩码语义，
   不异常（RISC-V 惯例；变量移位全宽判定的硬件成本不值得）。
5. **`mulh` 族**：`mulh`（signed×signed）、`mulhu`（unsigned）、
   `mulhsu`（signed×unsigned）三件套入 Base，高位语义同 RISC-V。

### 16.3 操作数通则（v0.4 新增，配合 §16.4）

- 汇编语法上**任何源操作数位置**（非目标、非谓词位）都可为：寄存器 /
  小立即数 / literal——编码差异由汇编器消解（§8 Q2/Q6），语义层统一。
  下文操作表写 `ra/rb/rt` 时均可代入立即数（除非另注）。
- 立即数符号规则：算术/逻辑操作的立即数按**符号扩展**至 64-bit 参与
  运算；移位量取低 6 bit（§16.2-4）；访存偏移 imm12 符号扩展。
- 操作尺寸后缀 `.sz ∈ {.w, .d}` 的通则：`.d` = 全 64-bit；`.w` = 低 32 位
  参与运算，**结果符号扩展至 64-bit** 写回（RISC-V W 惯例）。访存尺寸
  后缀独立规定（§16.4 内存行）。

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

**比较与谓词逻辑**：`cmp.<cond>.<sz> pd, ra, rb`（10 条件，对立对写，
§12.1）；`pand/por/pxor/pnot/pmov`（单目标，§12.1）。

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
| `.aq` / `.rl` / `.so` 后缀 | 排序注释（§11.1）；可与 load/store/AMO 组合 |

**原子**（§11.2 冻结，R8）：`lr.w/lr.d`/`sc.w/sc.d`；`amoswap/amoadd/
amoand/amoor/amoxor/amomin/amomax/amominu/amomaxu .w/.d`——全部必须
对齐（非对齐 = 对齐异常）；AMO `.w` 旧值符号扩展。

**控制流**（§16.1）：`(pq) jmp <imm>` / `(pq) jmp ra`（间接）/
`(pq) call <imm>` / `ret`（=`jmp r31` 语义糖，ABI 寄存器终稿随 Q13）。
guard 省略 = 无条件。

**系统**：`syscall` / `ebreak`（§13.7-7(b) 陷入类）；`fence` / `ifence`
（§11.1）；`nop`（= 空操作占位音节，伪操作=`add.d r0,r0,r0` 亦可——
汇编器自由）。

> **操作数来源注记**：`slt/sltu` 不设独立操作——`cmp`+`sel` 两操作序列
> 表达（条件进谓词域正是本架构的设计意图）。地址更新访存不做 v1
> （§16.2-1）。FP 操作随 F 扩展，不在 v1 Base。

## 17. 开放问题登记（v0.4 快照）

| # | 问题 | 状态 | 去处 |
|---|---|---|---|
| Q1 | 格式目录具体布局 | R4 方向背书；**v1.0 冻结门 (a)–(g) 见 §8 Q1** | v1.0 冻结 |
| Q2 | 操作数域编码 | **Scheme A6（R4/R5）** | v1.0 冻结 |
| Q6 | 立即数槽布局 | **尾部固定 L 槽（R4）**；64-bit literal 细则转 §8 Q1(c) | v1.0 冻结 |
| ~~Q10~~ | ~~Base AMO 族 vs 仅 LR/SC~~ | **✅ 关闭（R8，2026-12-30）：LR/SC+AMO 全族 v1 冻结（§11.2）** | — |
| Q11 | 对立谓词对/4–5 操作数操作编码通道 | v0.4 并入 §8 Q1 冻结门 (a)(b) | 随 B 类冻结 |
| Q12 | v1 谓词化操作白名单终稿 | **✅ v0.4 终稿（§12.1）**：整数 ALU/shift/move；sel 自身非谓词化、守卫 sel 排除、访存排除 | oracle 复核 |
| Q13 | syscall ABI 寄存器分配终稿（r0 恒零冲突待解）+ call/ret 链接寄存器 | 草案在 §7.2/§16.1（候选 r31） | 随汇编器 ABI |
| Q14 | Branch Target 寄存器（8 可选）是否需要 | 未评估 | v1.x 再议 |
| Q15 | bundle/group 容量上限 | 待冻结——§8 Q1(g) 冻结门；T4 事实帽 13 ops/bundle | 随 B 类冻结 |
| Q16 | µISA 演进需求包（v0.4 oracle D 系新增登记） | 新开放：predicated 写回语义载体、cmp 对写约定、macro_t.inst_len 扩容、64-bit literal imm 载体、AMO/.aq/.rl/.be 属性编码 | 随 NWISA 译码器/后端实施 |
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
