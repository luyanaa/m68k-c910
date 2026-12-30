# Pass VLIW-0 计划 — NWISA 规格冻结第一阶段（v0.3）

> 状态：v1.0，2026-12-30。用户指令"开启 VLIW 部分设计"的启动计划。
> 输入：nwisa.md v0.2 + epic-lessons 12 规则 + elbrus-e2k 研究 + 两项用户裁决
> （L 扩展重定位、软件 lane 分层）。本文档定义 lane 划分、冻结顺序、验收门。

## 0. 用户裁决登记（2026-12-30，冻结）

| # | 裁决 | 内容 |
|---|---|---|
| R1 | L 扩展定位 | **重新定位为轻量循环支持**：trip-count 寄存器、零开销回边提示、软件流水友好 loop 指令；**不做架构化旋转寄存器**（规则 9 背书：E2K 旋转环/Itanium RRB 均为无 rename 机器设计，OoO rename 已天然提供新鲜物理寄存器）。 |
| R2 | 软件 lane 分层 | **spec + 汇编器 + ISA 模拟器优先，LLVM 后端并行探索**。编译器是主导成本（Itanium/Elbrus 教训）但硬件不阻塞；先用汇编器+模拟器建立测试向量来源与语义参照。 |

## 1. 目标与退出标准

**目标**：产出 NWISA spec v0.3——在 nwisa.md v0.2 骨架基础上冻结全部
"非编码依赖"语义面，并给出编码设计空间的完整评估矩阵（为 v1.0 冻结做准备）。

**退出标准**：
1. nwisa.md 升 v0.3：A 类可直接冻结项 + C 类规格空洞草案全部成文。
2. 编码评估报告（Lane E）覆盖格式目录设计空间，含译码复杂度/密度/
   演进性三维矩阵与原型译码器复杂度实测。
3. 工具链设计文档（Lane T）：汇编器语法/模拟器语义参照/测试向量策略。
4. oracle 设计评审 APPROVE 方可标 v0.3 冻结（沿用 pass1/2 评审纪律）。

## 2. 冻结面分级（nwisa.md §8 + 本计划裁决）

**A 类 — 本 pass 直接冻结**（证据充分，研究已背书）：
- A1 Bundle 语义 = 合法性断言非执行承诺（§3.1，已事实冻结）→ 成文。
- A2 `@n` temp ↔ µISA TEMP_INT 一对一映射 + **temp 窗口上限裁决**
  （候选 8 vs 16/bundle；µISA reg_index 6bit 足够，需评估 fanout 成本——规则 8）。
- A3 `;;` Group 边界 = 纯可见性/依赖语义，不做 checkpoint 状态机。
- A4 stop bit 免独立流，长度自含于 header 格式号（随格式目录制方向）。
- A5 谓词深度：SEL_CMOV 映射、选择性使用（短 if-conversion/向量尾部）。
- A6 L 扩展轻量循环支持定位（用户裁决 R1）→ 操作集草案。
- A7 `@n` 不得跨 `.end`；跨 `;;` 可见性规则细化。

**B 类 — 原型评估后冻结**（本 pass 产出评估矩阵，v1.0 冻结）：
- B1 Q1 格式目录制具体布局：格式号位数、合法布局集（8–16 种）、
  duplex 紧缩对选择。
- B2 Q2 `@n`/arch-reg/小立即数的操作数域编码（8bit 类别前缀方案 vs 备选）。
- B3 Q6 立即数槽格式（32/64-bit literal syllable 位置与逃逸）。

**C 类 — 规格空洞起草**（nwisa.md 只有方向无细节，本 pass 成文）：
- C1 内存序模型：弱序到 acquire/release/fence 粒度定义；与 RV64 WMO 的关系
  （复用 RISC-V 特权架构路线下的兼容性约束）。
- C2 显式 Carry/比较-谓词模型：`add.c/adc/cmp.lt` 语义细化、谓词读写规则、
  与 SEL_CMOV 的接合。
- C3 寄存器堆计数冻结评估：64 GPR/64 FPR/32 PR 草案的编码/物理代价核对
  （含 ×96 PRF rename 张力 §3.3 的量化）。
- C4 syscall ABI/signal frame/ELF 扩展系统侧规格骨架（借 RV64 路线 §7）。
- C5 异常模型：Bundle PC + 故障槽位 + `@n` 不参与架构状态保存的规则细化。

## 3. lane 划分（并行，写域不相交）

| lane | scope | 写域 | 验收 |
|---|---|---|---|
| **V0-S** | spec v0.3 起草：A 类冻结成文 + C 类空洞草案 + R1/R2 裁决落文 | `doc/arch/nwisa.md`、`doc/arch/nwisa/`（新目录） | oracle 评审 |
| **V0-E** | 编码设计空间探索：格式目录布局族、密度/译码复杂度量化、B 类评估矩阵 + 原型译码器 | `doc/arch/nwisa/encoding-exploration.md`、`core/generator/nwisa_enc_proto*.py` | 矩阵完整 + 原型可跑 |
| **V0-T** | 工具链设计：汇编语法草案、模拟器语义参照架构、测试向量策略、LLVM 探索范围界定 | `doc/arch/nwisa/toolchain-design.md` | 评审通过 |

依赖关系：V0-E/V0-T 只消费**已冻结**语义（nwisa.md v0.2 + 本文档 A 类清单），
不依赖 V0-S 成文进度；V0-S 吸收 E/T 的反馈入 v0.3 终稿。

## 4. 与硬件 Pass 的关系

- 本 pass 为**纯文档+原型探索**，不触碰 RTL，与 Pass 2c/2d 完全解耦、可并行。
- 硬件侧不变量不破：第一版硬件验证仍先 RV64 跑通（nwisa.md §9）。
- V0 产出（v0.3 冻结）是后续 NWISA 前端 RTL（独立立项）与 µISA temp 窗口
  扩展（Pass 3/4 输入）的规格前提。

## 5. 风险

- 编译器工作量不可压缩（R2 已接受）；模拟器语义参照若与 spec 漂移将污染
  全部下游——测试向量必须由 spec 机读生成而非手写（沿用 uisa_spec.py 纪律）。
- 编码评估若只看密度会重蹈 Itanium；评估矩阵必须含**演进性维度**
  （新增操作/格式的扩展成本，规则 12 二进制契约稳定）。
