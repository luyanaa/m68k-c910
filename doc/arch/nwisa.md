# NWISA — 原生数据流 VLIW 架构设计文档 v0.2

> 状态：v0.2，2026-12-28。Elbrus/EPIC 研究已回填（`doc/arch/research/elbrus-e2k.md`、
> `doc/arch/research/epic-lessons.md`），研究结论已合并为 §3.4 设计约束与 §8 修订。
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
| 循环流水 | 是 | Rotating Register（L 扩展） |
| 完成事件 | 是 | Event Register（A 扩展） |
| 执行资源偏好 | Hint only | Resource Class |
| 物理寄存器编号 / IQ / ROB / 端口 / 固定延迟 / MSHR | **否** | Rename/调度器/硬件互锁管理 |

**一条总原则：暴露数据流语义，隐藏资源分配细节。**

## 3. 关键语义问题：Bundle 在 OoO 后端上意味着什么（核心分析）

这是整个 NWISA 设计最需要说清的地方。用户在原则 4/5 中明确：硬件保留执行
时间与资源分配权，同一二进制可跑在不同发射宽度实现上。由此推导：

### 3.1 Bundle 的语义 = 合法性断言，不是执行承诺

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

### 3.2 局部引用 `@n` 的语义 = 架构化的临时结果命名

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
  （ recon 发现的 C910 reg32 机制的泛化）。这是 NWISA 与内部 µISA
  最自然的接合点：**NWISA 的局部引用就是 µISA 的 temp 寄存器，一对一。**
- `;;` Group 边界的语义：**寄存器快照组**——边界前的架构寄存器写在该点
  变得对后续操作可见且按程序序；用于编译器表达软件流水的寄存器生命周期。
  候选细化：边界是 cheap checkpoint 提示，还是纯可见性语义？（开放问题 Q3）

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
1. **谓词执行的硬件代价**（P 扩展）：C910 后端无 predication。选项：
   (a) 谓词作为额外 src 操作数 + 条件写回/条件发射（后端大改）；
   (b) 谓词化为分支（失去 predication 意义）；
   (c) cmov 融合 + 选择性 predication（Itanium 教训：全面谓词化代价高）。
   **倾向：谓词第一版映射为 µop 级条件选择操作（SEL_CMOV 类），
   硬件不实现全谓词化执行。** 研究证据支持：Mahlke 测量显示全谓词化动态
   指令数在 0.83–1.29× 间波动（有赢有亏）；谓词域是固定编码成本；
   选择性用于短 if-conversion 与向量尾部（设计规则 10）。
2. **64 GPR × 96 PRF 的重命名空间紧张**（用户已指出）：高性能版评估
   160–192 物理寄存器 + banking；temp 结果可走独立小 PRF（不再占用
   整数 PRF 的 speculative 空间——因为 @n 无架构可见性，恢复语义更简单）。
3. **编译器不存在**：LLVM 后端 + 调度器是从零工作量，是第一版真正的
   瓶颈而非硬件。见 §8 混合路线（先 RV64 系统 + native 用户态）。
   Itanium/Elbrus 的回顾一致表明编译器复杂度是 VLIW 的主导成本。
4. **推测内存模型**：OoO 后端已是推测执行，S 扩展的 speculative load
   语义需要与后端 speculation 对齐。研究结论：Itanium NaT 与 Mill NaR
   同构且都被验证——**fault-on-realize 的 poison 元数据是正确模型**，
   但第一版（Base+P+D）不含 S 扩展，推迟决策。

### 3.4 研究合并后的设计约束（epic-lessons 12 条规则，全部采纳）

完整论证见 `doc/arch/research/epic-lessons.md` §6。对本设计影响最深的：

- **架构化依赖而非时序**（规则 1）：bundle/group 只声明独立性与依赖边。
  这证实并强化了 §3.1 的推导。
- **不绑定执行单元类型/槽配额**（规则 2）：Itanium template 的核心失败。
  因此 NWISA 的 Resource Class 只能是 hardware-may-ignore 的 hint，
  **译码路由不得依赖它**。
- **宽度是实现参数**（规则 3）：与冻结原则 5 一致；推论是 bundle 拆分/
  融合必须合法，宏提交边界语义必须对拆分鲁棒。
- **变长自定界块，杜绝固定槽+填充**（规则 4）vs 译码简单性的折中 → §8 Q1。
- **块 = 原子提交与精确异常单位**（规则 5）：Hexagon packet、TRIPS block、
  Transmeta rollback 三重证据。**NWISA bundle/group 直接映射 macro_t +
  COMMIT_GROUP**——我们既有 µISA 设计已具备载体，这是重要的交叉验证。
- **块内数据流局部有界，高 fanout 走后备**（规则 8）：TRIPS 的 fanout/move
  开销教训。`@n` 的每 bundle 8–16 上限与此一致；跨块值必须落地架构寄存器。
- **OoO 后端上不架构化旋转寄存器**（规则 9）：与用户草案 L 扩展存在张力，
  见 §8 冲突标注。
- **DBT 硬件 assists**（规则 11）：shadow+commit/rollback+gated store buffer。
  我们的 OoO 后端（ROB 精确异常 + store commit gating）**已天然具备大部分**；
  缺口为 alias 硬件与翻译页子页保护，归入 H/A 扩展候选。Ditzel 的
  「OoO 硬件上做 DBT 比所有人预期好」直接支持硬件兼容+DBT 并存路线。

## 4. 寄存器与系统架构建议规格（用户草案，未冻结）

| 项目 | 建议 |
|---|---|
| 基础位宽 | 64 bit |
| GPR | 64 × 64 |
| FPR | 64 × 64 |
| 谓词 | 32 |
| 局部临时引用 | 每 Bundle 8–16 |
| 向量 | 32 可变 VLEN（V 扩展，吸收 RVV） |
| Tile/Matrix | 8–16 可选（M 扩展，参考 Aurora 语义） |
| Event 寄存器 | 16–32 可选（A 扩展） |
| Loop 寄存器 | 4–8（L 扩展） |
| Branch Target | 8 可选 |
| Bundle | 基础 64/128/256 bit；扩展 384/512 bit，变长（header 描述 syllable 存在性，Elbrus 风格） |
| 字节序 | 默认 LE，支持显式 BE 访存 |
| 内存模型 | 明确定义的弱序模型 |
| 特权级 | U/S/H/M |
| 页表 | 第一版复用 Sv39/Sv48 |
| 无传统 CCR | 显式 Predicate + 显式 Carry（`add.c/adc/cmp.lt` 风格） |

## 5. 扩展划分（冻结）

`Base`（64-bit 整数+Bundle）/ `P` Predicate / `F` 浮点 / `L` Loop+Rotating /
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

## 8. 编码设计问题（研究回填后的当前立场）

- **Q1 音节/格式：倾向「格式目录制」变长**。证据：Itanium 24-template 固定
  目录是演进枷锁（类型配额）；E2K 两端打包字段漂移是译码噩梦；Transmeta
  6 种 molecule 格式 + 立即数逃逸是验证过的折中。**提议：32-bit 基础音节
  + header 内 4–6 bit 格式号（8–16 种合法布局，含 stop/长度信息），音节位置
  在每种格式内固定**。密度损失用常用双操作紧缩格式（Hexagon duplex 式）弥补。
  待原型译码器评估后冻结。
- **Q2 `@n` 编码**：E2K 操作数字节的类别前缀（2–3 bit 区分窗口/全局/立即数）
  是先例。提议操作数域 8 bit：类别前缀区分 arch-reg / `@n` temp / 小立即数，
  arch 6 bit（64 GPR）+ temp 4 bit（16/bundle）。开放。
- **Q3 `;;` Group 边界语义**：研究后倾向**纯可见性/依赖语义，不做 checkpoint
  状态机**（OoO 已有 checkpoint；架构化 checkpoint 是 Itanium CFM 式包袱）。
  Group 边界 = 编译器声明的快照点，供后端可选优化。
- **Q4 谓词深度**：已定（§3.3）：SEL_CMOV 映射，选择性使用。
- **Q5 stop/bundle end**：bundle 长度由 header 格式号自含（Q1），无需独立
  stop bit 流；group 边界（`;;`）是独立的 1 bit/音节或格式属性。
- **Q6 立即数**：格式目录内含立即数槽格式（32/64-bit literal syllable，
  E2K LTS 概念但固定位置）；小立即数（0–31 类）按 E2K 先例免费编码进操作数字节。
- **Q7 Rotating register**：**研究结论是不做架构化旋转**（规则 9：E2K/Itanium
  的旋转机制都是为无硬件 rename 的机器设计；OoO rename 已天然提供新鲜物理
  寄存器）。⚠ **与用户草案（L 扩展 = Loop/Rotating Register）存在张力**：
  建议 L 扩展重新定位为「循环支持」（trip-count 寄存器、零成本回边提示、
  软件流水友好的 loop 指令）而非旋转寄存器状态机。E2K loop_mode 的
  单指令循环思想仍值得以轻量形式保留。**待用户裁决**——若坚持架构化旋转，
  代价是 rename 时额外基址折叠逻辑 + 异常/上下文切换额外状态（CFM 式）。
- **Q8（新增）Macro 边界与 bundle 拆分鲁棒性**：规则 3/5 合并推论的工程
  约束——同一 bundle 在窄实现上拆成多个 dispatch 组时，原子提交语义必须
  保持。macro_t 的 group_seq/first/last 字段已预留；Pass 4 双层退休设计
  需显式验证此场景。

## 9. 对迁移计划的影响（doc/arch/README.md 修订要点）

- Pass 8 之后的 m68k 前端接入不再是终点，而是**兼容模式验证**；
  NWISA 前端是并行的第二条前端，且是主架构。
- µop-spec 的 temp 窗口设计（开放问题 3）升级为**架构级 `@n` 局部引用的
  直接载体**，宽度/数量按 NWISA Bundle 需求定（8–16/bundle），而非仅 reg32
  单特例。
- commit_kind/control_flow_kind/exception_class 设计需覆盖 NWISA 需求
  （Bundle PC + 故障槽位）。
- 第一版硬件验证不变：仍先 RV64 跑通。NWISA 编译器/汇编器/ISA 模拟器
  是与硬件 Pass 并行的软件 lane，不阻塞 RTL 重构。

## 10. 对照实验设计（项目科学目标）

同一后端上的三组对照：RV64 / m68k / NWISA。
度量：IPC、发射宽度利用率、rename/调度功耗占比、代码密度、编译时间。
这回答项目的核心科学问题：**显式并行 ISA 在相同 OoO 执行底座上的
性能与能效收益究竟是多少。**
