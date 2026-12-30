# NWISA — 原生数据流 VLIW 架构设计文档 v0.3.3

> 状态：v0.3.3 草案（未冻结），2026-12-30。v0.3.3 落用户裁决 R5
>（小立即数 6-bit Scheme A6）。T2 裁决：v1.0 维持 D8 8-reg duplex 基线
>（16-reg 待真实编译器试点，V0-E2 §2）；冻结候选目录 T4 草案在案
>（`doc/arch/nwisa/encoding-validation.md` §4）。v0.3.1 吸收 V0-T 工具链
> spec-gap 反馈（SG-01…17）：新增 §16 控制流/访存语义、§13.7/13.8 异常细化、
> §12.1/12.2 谓词与 carry 修订、§3.2 快照可见性精确化；SG 关闭核对见 §17 末注。冻结程序见 `doc/arch/pass-vliw0-plan.md`：
> A 类项本文成文冻结（待 oracle 评审），B 类项（编码布局）待 V0-E lane 评估矩阵，
> C 类项（规格空洞）本文首次成文。相对 v0.2 的变化：A1–A7 冻结、用户裁决
> R1/R2 落文、新增 §11 内存序模型、§12 谓词/Carry 模型、§13 异常模型、
> §14 temp 窗口裁决、§15 寄存器堆冻结评估。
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
| 操作并行关系 | 是 | Bundle / Stop Bit |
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
- **推论（v0.3 新增）：Bundle 内操作之间禁止存在未声明的数据依赖。**
  所有真依赖必须经由 `@n` 显式引用或架构寄存器+`;;` 边界表达；
  编译器若放置隐式依赖（bundle 内写后读同一架构寄存器且无 `@n`），
  行为**未定义**——汇编器 constraint checker 负责静态拒绝（见工具链设计）。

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
- `;;` Group 边界的语义（A3，v0.3 冻结）：**纯可见性/依赖语义，
  不做 checkpoint 状态机**。边界前的架构寄存器写在该点变得对后续操作
  可见且按程序序。它是编译器声明的快照**提示**，供后端可选优化
  （OoO 已有 checkpoint 机制；架构化 checkpoint 是 Itanium CFM 式包袱，
  规则 9 同源论证）。
- **bundle/group 内架构寄存器精确可见性规则（v0.3.1 增补冻结，
  关闭工具链 SG-04/SG-10）**：
  (a) 同一 group 内操作读取架构寄存器，一律看到 **group 入口快照值**；
      group 内写在本 group 内**不可见**（即使 program order 在前）。
  (b) 写在该 group 的 `;;` 边界对后续 group 可见，按 program order。
  (c) **同 group 内禁止对同一架构寄存器的 WAW**（两次写）；
      同 group RAW/WAR 合法但按 (a) 快照语义定义——因此同 group 内
      经架构寄存器传值是**无效表达**（读到的是旧值），编译器必须用 `@n`。
      上例 `add.d r1,r1,8` 的两次出现分属两个 group 维度解读：
      它们同 group 时各自读写入口快照（结果各自独立，末写生效于边界）。
  (d) 违反 (c) 属依赖级非法——行为未定义（见 §3.1 推论与 §13.7 职责划分）。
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

| 项目 | 建议 | v0.3 状态 |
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
| 内存模型 | 明确定义的弱序模型 | **v0.3 成文（§11）** |
| 特权级 | U/S/H/M | 冻结（借 RV64 特权架构） |
| 页表 | 第一版复用 Sv39/Sv48 | 冻结 |
| 无传统 CCR | 显式 Predicate + 显式 Carry | **v0.3 成文（§12）** |

## 5. 扩展划分（冻结）

`Base`（64-bit 整数+Bundle）/ `P` Predicate / `F` 浮点 / `L` Loop（轻量）/
`D` Explicit Dataflow / `S` Software Speculation / `V` Vector / `M` Matrix /
`A` Async+Event / `H` 多 ISA 虚拟化。
**第一版 = Base + P + 基本 D。**

## 6. NWISA → Common µISA 映射目标（一对一优先）

| Native Operation | µop 数目标 | 备注 |
|---|---|---|
| ADD/SUB/AND/CMP/Shift/谓词逻辑 | 1 | |
| MUL / 普通 Load / Branch / FMA | 1 | |
| Store | 1 逻辑操作（可拆地址+数据 µop，C910 现状即如此） | |
| 三源整数 / 地址更新访存 | 1–2 | |
| 非对齐访存 | 动态拆分（复用现有 secd 机制） | |
| Vector | 1 逻辑或拆分执行 µop | |
| Matrix | 异步命令或展开 | |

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

### 7.2 系统侧规格骨架（C4，v0.3 成文草案）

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

## 8. 编码设计问题（v0.3 状态更新）

- **Q1 音节/格式**：格式目录制变长，**冻结方向用户背书（R4，2026-12-30）**：
  F3 派生格式目录（12–16 种合法布局）+ **6-bit 格式号字段**（回收 13 个
  预留 header 位中的 2 个；16 格式穷竭问题零成本消除）+ 尾部固定 literal 槽
  （每尺寸类配 no-L / ≥2-L / O+D+L 混合格式）+ **8-bit opcode**（124/256 已
  分配，132 空闲演进位）+ `;;` group 掩码入 header。音节位置在每种格式内固定。
  依据：V0-E 评估矩阵（`doc/arch/nwisa/encoding-exploration.md`）——密度
  ALU-heavy 39.6–52.1 b/op（视 duplex 捕获率），结构性下界 32+32/N，
  duplex 捕获率与 literal 压力是唯二能动杠杆。**v1.0 冻结尚待**：
  真实 duplex 捕获率标定、duplex 16 寄存器窗评估、T1 重跑（R3 后的
  pad% 消除量化）三项补充原型验证 + oracle 评审。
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

## 11. 内存序模型（C1，v0.3 成文草案）

**定位：明确定义的弱序模型，与 RVWMO 同族**——因为系统侧借 RISC-V 特权
架构（§7），混合系统（M/S=RV64，U=NWISA）中两种 ISA 的访存必须共享
一致的内存序语义，否则 per-ISA 内存模型将使共享内存交互无法定义。

具体规则（草案，v0.3）：

1. **默认弱序**：普通 load/store 无跨操作排序保证，除单地址原子性
  （对齐 ≤8 字节访存单副本原子）与依赖序（地址依赖、数据依赖经 `@n`/
   架构寄存器的真依赖链保持顺序）。
2. **显式排序注释**：load/store 操作可带 `.aq`（acquire）/`.rl`（release）
   后缀，语义同 RVWMO 的 aq/rl 位。`fence` 操作（Base）提供全序屏障，
   `fence.rw`/`fence.ro`/`fence.wo` 变体细化方向。
3. **Bundle 内内存操作无相互排序**：bundle 并行性断言（§3.1）的推论——
   编译器若需要两个内存操作有序，必须用 `.aq/.rl`/`fence` 显式表达或
   放置于不同 bundle。这与规则 1（架构化依赖而非时序）一致：
   bundle 内不声明内存序，只声明独立。
4. **原子操作**：v1 Base 含 load-exclusive/store-exclusive（映射 µISA
   LD_EXCL/ST_EXCL）；read-modify-write 原子操作族（amoswap/amoadd 等）
   草案纳入 Base，语义对齐 RV64A。⚠ 待裁决：RISC-V 体系外定义 AMO
   是否值得，或 v1 仅 LR/SC（见 §16）。
5. **I/O 与强序**：设备访存走 `.so`（strongly-ordered）后缀或页表属性
   （借 RISC-V PMA/PMP 体系），不作 ISA 级特殊操作。
6. **`@n` 与内存序正交**：temp 引用是纯寄存器数据流，不参与内存序。

与 µISA 的接合：ordering 属性走 logical_uop_t.attributes（ordering 位已
预留）；exclusive 经 LD_EXCL/ST_EXCL function_id——µISA 已具备全部载体，
无需扩展。

## 12. 谓词与显式 Carry 模型（A5/C2，v0.3 冻结+成文）

### 12.1 谓词架构（P 扩展，v1 必选组件）

- **32 个谓词寄存器** `p0–p31`，各 1 bit。`p0` 恒真（只读 1），
  保留作无条件执行的编码锚点（Itanium p0 先例）。
- **谓词生产**：比较操作 `cmp.<cond>`（eq/ne/lt/le/gt/ge/ltu/leu/gtu/geu）
  写**一对**互补谓词 `cmp.lt pd, pa, rb, rc` 形式（pd = 结果，pd+1 = 互补——
  **写对立谓词对是 Itanium 验证过的设计**： eliminates 谓词求反操作，
  编码代价 1 bit 对齐到偶编号）。⚠ 对立谓词对细节标记草案，待 B 类编码
  评估确认位宽代价。
- **谓词消费**：操作可带 `@pq ?` 前缀谓词（**守卫执行**）——但 v0.3 冻结
  原则（A5）：**谓词不作为全谓词化执行模式**。硬件映射为：
  (a) 短 if-conversion：编译器生成谓词化操作，硬件以 SEL_CMOV µop 实现
      （映射 µISA SEL_CMOV op_class，谓词经 pred_src 操作数）；
  (b) 大区域：交给分支预测（规则 10——Mahlke 测量全谓词化动态指令数
      0.83–1.29× 有赢有亏，不做默认模式）。
- **谓词逻辑操作**：`pand/por/pxor/pnot`（谓词域布尔组合，PRED_OP op_class
  预留）。
- **v1 谓词化操作白名单**（选择性使用的操作集，v0.3.1 修订）：
  整数 ALU/shift/move/select。**访存（load/store）一律排除 v1**——
  理由（v0.3.1 论证，关闭 SG-08）：SEL_CMOV 映射的本质是**寄存器写回
  门控**；谓词化 load 无法抑制访存本身（假谓词 load 仍访问内存，既无
  性能意义又引入"是否抑制异常"的语义分裂——Itanium 谓词化 load 依赖
  NaT/推测机制，属 S 扩展范畴）。条件访存用 cmov 序列或分支表达。
- **谓词假值语义（v0.3.1 增补冻结，关闭 SG-08）**：守卫为假的操作
  **不写回、无异常、无副作用**——但因白名单仅含纯寄存器操作，
  "无副作用"退化为恒真（无内存/控制流影响可谈）。谓词寄存器是
  普通架构状态：初值复位为 0（p0 恒真除外），异常/上下文切换随
  GPR 一并保存恢复；同 group 内谓词写读可见性适用 §3.2 (a)-(c)
  统一快照规则（谓词与 GPR 一视同仁）。

### 12.2 显式 Carry（Base）

- **无独立 CARRY 架构状态位**（v0.3.1 增补冻结，关闭 SG-02）：
  carry 的载体**就是谓词寄存器**——既不多设 1-bit 架构位，也不占用
  GPR。这是 Itanium 无 flags 哲学的推广：所有条件信息统一收敛到
  谓词域，谓词逻辑操作（pand/por/pxor/pnot）可直接组合 carry 与比较
  结果。上下文切换/异常不引入额外状态种类。
- 无隐式 flags。多精度算术经显式 carry 链：
  - `add.c rd, cout, ra, rb`：64 位加法，结果写 rd，进位输出写**谓词** cout
    （carry-out 是谓词域值，不是 GPR bit——统一条件通道）。
  - `adc rd, cout, ra, rb, cin`：带进位加，cin 为谓词输入。
  - `sub.c/sbc` 对称定义（借位）。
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

## 13. 异常模型（C5，v0.3 成文草案）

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
7. **多故障与返回点（v0.3.1 增补冻结，关闭 SG-07）**：同 bundle 内多个
   操作故障时报告 **program order 最靠前**者；异常返回点 = **重执行
   bundle 入口**（bundle 原子提交的直接推论——bundle 内无部分完成态
   可返回）。fault slot index 按操作在 bundle 内的 program order 序编号
   （与编码槽位解耦——编码槽是布局概念，fault slot 是语义序号）。
8. **非法 bundle 的职责划分（v0.3.1 增补冻结，关闭 SG-17）**：
   (a) **格式级非法**（格式号非法、字段越界、`@n` 超窗、立即数槽错位等
       编码可判定项）：解码器**必须**检出并报 ILLEGAL
       （macro.exception_class 权威，µISA 既有机制）。
   (b) **依赖级非法**（同 group WAW、`@n` 先用后产、跨 `.end` 引用等
       数据流图合法性）：行为**未定义**（§3.1 推论）——汇编器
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
- **32 PR**：冻结（§12；每比较写对立对 → 有效谓词对 16 个，对齐 Itanium
  经验密度）。
- **断言**：寄存器计数的二进制契约稳定性（规则 12）要求**一次定对**；
  本节冻结是基于编码/物理/证据三维的当前最优，v1.0 评审时复核。

## 16. 控制流与访存操作数形式（v0.3.1 增补冻结，关闭 SG-06/SG-13/SG-09/SG-16）

### 16.1 控制流（关闭 SG-06/SG-13）

1. **每 bundle 至多一个控制流操作**，且必须在 bundle 的**最后一个
   group**；branch 生效点语义上在 bundle 末尾（bundle 原子提交的推论——
   否则块内分裂出两个提交单位）。
2. **无延迟槽**（MIPS 教训为业界共识；OoO 后端上延迟槽是纯包袱）。
3. **跳转目标必须是 bundle 入口**（规则 5：禁止跳入块中间）。
   汇编器/链接器负责对齐保证；跳入块中间的编码行为 = 格式级非法
   （取指对齐检查，§13.8a）。
4. **分支条件 = 谓词 guard**（`(pq) jmp` 形式）；无隐式 flags 分支。
5. **链接**：`call` 写返回地址到 ABI 约定 GPR（不引入专用链接寄存器
   种类——RISC-V JAL 哲学的简化版）；具体寄存器号属 ABI 文档
   （草案候选 r31，避开参数/返回值低编号区）。
6. 分支偏移语义：bundle 相对 PC 的有符号字节偏移（细节随 B1 编码冻结）。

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

## 17. 开放问题登记（v0.3.1 快照）

| # | 问题 | 状态 | 去处 |
|---|---|---|---|
| Q1 | 格式目录具体布局 | **R4 方向背书**；三项补验后冻结 | v1.0 冻结 |
| Q2 | 操作数域编码 | **Scheme A（R4）** | v1.0 冻结 |
| Q6 | 立即数槽布局 | **尾部固定 L 槽（R4）** | v1.0 冻结 |
| Q10 | Base 是否含 AMO 族或仅 LR/SC | 新开放 | v1.0 前裁决 |
| Q11 | 对立谓词对写法的编码代价确认 | 依赖 Q1/Q2 | 随 B 类冻结 |
| Q12 | v1 谓词化操作白名单终稿 | v0.3.1 已收紧为纯寄存器操作 | oracle 评审确认 |
| Q13 | syscall ABI 寄存器分配终稿（r0 恒零冲突待解） | 草案在 §7.2 | 随汇编器 ABI |
| Q14 | Branch Target 寄存器（8 可选）是否需要 | 未评估 | v1.x 再议 |
| Q15 | bundle/group 容量上限（ops/group、ops/bundle、groups/bundle） | 待 V0-E 输入 | 随 B 类冻结 |

> SG 关闭核对（V0-T spec-gap 反馈，2026-12-30）：SG-02 关闭（§12.2 无独立
> CARRY 位）、SG-03 关闭（§15 r0=0）、SG-04/10 关闭（§3.2 快照规则）、
> SG-05 关闭（A2 W=16 + 定义-使用序）、SG-06/13 关闭（§16.1）、SG-07 关闭
> （§13.7）、SG-08 关闭（§12.1 假值语义+访存排除）、SG-09/16 关闭（§16.2）、
> SG-17 关闭（§13.8 职责划分）。残余参数化项 SG-01/11/12/14/15 随 B 类与
> ABI 流程关闭（SG-11 转 Q15）。

---

> v0.2 历史注记：初版 2026-12-28，Elbrus/EPIC 研究回填。v0.3 变化点
> 已在头部状态段列明；本节以下为 v0.2 遗留说明性内容的位置索引，
> 全部实质内容已并入上方对应章节。
