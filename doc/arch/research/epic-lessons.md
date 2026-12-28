# Itanium / Transmeta / Mill / Hexagon / EDGE 经验教训研究（2026-12-28）

> 来源：explorer lane `epic-lessons-research`。Confirmed = 手册/论文/当事人证言；
> Interpretation = 综合判断。链接从略，完整引用见 lane 原始报告；此处保留结论性内容。

## 1. Itanium / EPIC

### 编码机制（confirmed）
- Bundle 固定 128-bit、16B 对齐：3×41-bit 音节 + 5-bit template。
- 音节 = 14-bit 主 opcode + 3×7-bit 寄存器域 + **6-bit 谓词域**（每条都有）。
- template 是 **24 种合法组合的固定目录**（M/I/F/B/L/X 槽型 × stop 位置），
  不是通用类型向量——全组合需要 11 bit，只定义了 24/32。
- stop 结束 instruction group；组内不得有 RAW/WAW；组可跨 bundle。
- template 表达的是**端口类型配额**而非具体单元/时序。

### 暴露的架构机制（confirmed）
- 固定延迟假设：编译器按假设调度，错了不死但整组 stall（in-order）。
- 旋转寄存器：128 GR（65-bit 含 NaT）/128 FP/64 谓词；`r32+`/`f32+`/`p16+`
  旋转，CFM/RRB 控制，循环分支递减 RRB——硬件执行的编译器驱动 rename。
- NaT/NaTVal：`ld.s` fault 不产生异常而置 poison token，沿依赖传播，
  `chk.s` 检查跳补偿。
- ALAT：`ld.a` 登记地址，store 重叠则失效，`ld.c`/`chk.a` 验证或补偿；
  允许零表项实现（必须永远有软件恢复路径）。
- 谓词化指令即使谓词为假**仍占槽位与发射带宽**。

### 成败（测量与回顾）
- 编译器调度质量是性能决定因素，通用代码难以维持（Gray et al. USENIX'05）。
- **内存延迟稀释了 ILP 变换的收益**（Sias ISCA'04）——静态调度无法预测
  执行时间，作者本人指向 OoO 作为修复方向。
- in-order issue 是瓶颈；split issue 整组停滞。
- 全谓词化动态指令数变化 0.83–1.29×（Mahlke）——有赢有亏，不是免费午餐。
- 码密度差：固定 3 槽 = 42.67 bit/槽起步 + nop 填充 + 16B 对齐。
- **二进制正确性可移植，性能不可移植**（调度按旧资源配额调优）。

### 关键问题：template 类型绑定如何制约演进
- Merced/McKinley 同为 6 槽双 bundle 窗口，但单元数 2M→4M。
- 增长只能在既有类型配额内加法；**新单元类别无合法 template 可表达**。
- McKinley 被迫加 I→M 动态重映射——正是 EPIC 想从硬件里删掉的逻辑。
  **结论：槽型配额是错误的架构层。**

## 2. Transmeta Crusoe/Efficeon

- 原生 VLIW 从不暴露：molecule 64/128-bit（Efficeon 256-bit/8 atoms），
  2–4 个 32-bit atoms；6 种 molecule 格式（AA/AB/AI/LA/LAAB/LAAI，
  AI 系带 32-bit 立即数逃逸——**少数固定格式 + 立即数逃逸**的密度方案）。
- 64 GR + 32 FP；x86 状态映射到专用寄存器；in-order，几乎无 interlock。
- **DBT 硬件 assists（核心遗产）**：
  1. shadow 寄存器 + commit/rollback（工作副本↔架构副本，commit 近零成本）；
  2. gated store buffer（commit 才放行，rollback 丢弃）；
  3. alias 硬件（ldp/stam：load 登记，重叠 store 触发 trap → 安全提升 load）；
  4. 翻译页隐藏位 + 子页保护/自校验序言（自修改代码）。
- 四级自适应 gear：解释→快速翻译→优化→激进多块优化（与 Elbrus RTC 同构）。
- Ditzel 回顾：**无硬件 assists 的 DBT 约慢 2×，有则可媲美原生**；
  「在 OoO 硬件上做二进制翻译比所有人预期的都好」。
- Pardo 教训：rollback 漏了非 shadow 资源导致状态残留 bug →
  **commit/rollback 覆盖的资源清单必须完备可校验**。
- 对我们的另一个教训：Transmeta 能跨代重设原生 ISA 因为只有 CMS 看得到——
  **我们的 NWISA 是软件合约，没有这种自由，必须前向兼容编码。**

## 3. Mill

- 无 GPR，**belt**：结果进 belt 前端，操作数按**时序位置**寻址；
  寿命以「插入的结果数」计而非周期；私有 belt/帧，多返回值调用。
- split-stream 编码：两条变长流（访存/流控/大立即数 vs 普通算术），
  双译码器锁步；单入口多出口 EBB；相位化流水使一条指令内可链 6 个依赖操作；
  高端模型 30+ ops/cycle（vendor claim，无硅验证）。
- NaR/None：每值带元数据；fault 只在 **realize**（store/跳转 side effect）时发生；
  None 更高级，side effect 直接消失。FP 异常标志同样延迟到 realize。
- 批评：固定延迟+静态调度对内存延迟脆弱；belt 容量（~64）小于 OoO PRF；
  非法组合 **fault 而非 interlock**——正确性负担全在编译器。无商业硅片。
- **对我们的价值**：belt 是显式数据流元数据的最好公开模型；但**时序寻址
  与 OoO 动态完成序不兼容**——借元数据与块内数据流纪律，不借周期制时序寻址。

## 4. Hexagon

- packet 1–4 指令，单 PC，原子提交（异常在 packet 前，全部效果完成后进下一
  packet）；编译器显式分组且不超订单元；
- **但硬件解决流水冒险**：「pipeline restrictions do not constrain instruction
  scheduling」——分组表达并行性，硬件兜底延迟。
- duplex 把两条常用指令压进一个 32-bit 字提密度。
- **这是对 OoO 后端最贴切的模板**：编译器暴露并行与分组，硬件保证
  packet 原子性与延迟吸收。

## 5. TRIPS / TFlex / WaveScalar

- TRIPS（EDGE）：≤128 指令的 **block 原子执行** + 块内直接数据流通信
  （每指令最多 2 个 target，fanout 高需插 mov）；16 tile 网格、8 block 在飞
  = 1024 指令窗口；简单 benchmark 赢 Core 2 约 10%，复杂 SPEC 输——
  **fanout/move 开销与操作数网络争用是核心问题**。
- TFlex：同 ISA 在 32 核可组合基板上动态变形（32×双发 ~ 1×64 宽），
  **二进制不变**——证明静态数据流编码可以跨宽度执行。
- WaveScalar：wave 序号 + wave-ordered memory——显式数据流下保持
  顺序内存语义的注解机制，但 tag 管理成本高。

## 6. 综合设计规则 12 条（lane 原文，全部采纳为 NWISA 设计约束）

1. **架构化依赖与数据流，而非时序。** 不编码周期延迟/流水级。
2. **不把操作绑定到执行单元类型或槽配额。** 操作只命名语义，后端映射端口。
3. **发射宽度与执行资源是实现参数，不是二进制语义。** 硬件可拆分/融合/
   重叠分组。
4. **变长自定界块；杜绝固定 3 槽 + 强制填充。** 长度/stop 元数据进 header
   或侧流；常用对提供紧密双指令形式。
5. **块/区域 = 原子提交与精确异常单位。** 禁止跳入块中间。
6. **每值可选 poison/延迟异常元数据，仅在 realize 时 fault。**
7. **数据推测 = 硬件检查 + 软件恢复契约，允许保守失败**（ALAT 式）。
8. **数据流边块内局部且有界；高 fanout/跨块走寄存器/广播后备。**
9. **OoO 后端上不架构化旋转寄存器基址/寄存器窗口/寄存器栈引擎。**
   循环编译为普通虚拟寄存器，硬件 rename 已提供新鲜物理寄存器。
10. **谓词/None 掩码选择性使用，不作默认执行模式。** 短 if-conversion 与
    向量尾部用谓词；大区域交给分支预测。
11. **若要支持 DBT/运行时优化，提供 commit/rollback 与代码失效硬件。**
    shadow 状态、gated store buffer、检查点回滚、子页翻译保护。
12. **原生二进制契约稳定，即使调度是模型特定的。** 语义稳定；调度 hint
    可选，由硬件或安装时重定向器解决，不作正确性前提。

## 与 Elbrus 报告的交叉结论

- 规则 9 与 E2K 旋转环/Itanium RRB 一致：OoO 后端上旋转机制冗余
  （两者都是为无 rename 机器设计的）。**NWISA 的 L 扩展应重新定位为
  编译器可见的循环支持（trip count/回边提示），而非架构化旋转状态**——
  与用户草案存在张力，已在 nwisa.md §8 标注。
- 规则 4/5 与 E2K 两端打包的教训合并：**格式目录制**（少数固定布局，
  Transmeta 6 种 molecule 格式为先例）= 密度与译码简单的折中。
- 规则 5 与我们既有 macro_t/COMMIT_GROUP 设计天然吻合：NWISA bundle
  ≈ macro，块原子提交已有载体。
- Transmeta commit/rollback  assists 与 OoO ROB/checkpoint 同构——
  我们后端**已经拥有**大部分 DBT 所需硬件（ROB 精确异常 + store commit
  gating），缺口在 alias 硬件与翻译页保护，属于 H/A 扩展候选。
