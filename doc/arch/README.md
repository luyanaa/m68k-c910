# C910 可插拔 ISA / 统一 µISA 重构 — 总体设计

> 状态：草案 v0.2（2026-12-28）。本文档是迁移的唯一权威计划；细节接口在
> `doc/arch/uop-spec.md` 与 `core/` 源树中落地。
> **项目定位已于 v0.2 升级**：处理器主架构为原生数据流 VLIW（NWISA，见
> `doc/arch/nwisa.md`），RV64 为启动/系统管理架构，m68k 为第一个历史二进制
> 兼容目标。本文档的迁移工程目标不变，且是 NWISA 路线的前置条件。

## 1. 目标

将 openC910 改造为：**ISA 前端可插拔、后端共享**的乱序核。

- 插件边界：**ID（译码）与 IR（重命名准备）之间**，即 Rename 之前。
- Rename 之后的一切（Rename/Dispatch/Issue/Execute/LSU 数据通路/ROB 执行面）
  逐步改造为公共后端。
- retirement 与架构可见状态（commit / exception / MMU / privileged）
  拆分为**架构无关骨架 + ISA 插件语义**。
- 默认**生成时选择 ISA**；不为第一版支付多套译码器的面积/时序成本，
  但接口设计不阻碍未来运行时切换。
- 第一阶段最高优先级目标：
  **C910 运行原有 RV64 软件，内部完全通过公共 µISA 驱动**。
  即先用 RISC-V 前端验证重构正确性，再接入 m68k。

## 2. 每个 ISA 提供的插件组件

```
ISAPlugin
├── FetchPolicy        # 取指长度/对齐/跨页/Thumb 类状态
├── Predecoder         # 指令边界切分、长度、初步分类
├── Decoder            # 核心插件：架构指令 → logical µop 序列
├── Microcode          # 核心插件：复杂指令展开/Assist
├── RegisterModel      # 架构寄存器域定义（整数/浮点/flags/扩展）
├── BranchSemantics    # 控制流种类、延迟槽、条件码语义
├── MemoryModel        # 字节序、对齐、ordering、原子操作映射
├── ExceptionModel     # 异常分类、精确度、部分进度规则
├── PrivilegedState    # 特权态/系统寄存器（riscv: csr/mmu 配置）
├── MMU                # 翻译格式插件（第一版共享 RISC-V PTW 实现）
└── ArchitecturalCommit# 提交策略与架构状态可见边界
```

Decoder 与 Microcode 是每个 ISA 必须实现的核心插件；其余组件可选择
共享模板或自行实现。

## 3. 统一 µISA 三段式数据结构

| 数据结构         | 存在阶段           | 描述                       |
|------------------|--------------------|----------------------------|
| `macro_t`        | Decode → Commit    | 架构指令描述（冷路径）     |
| `logical_uop_t`  | Decode → Rename    | 逻辑寄存器版本的微操作     |
| `physical_uop_t` | Rename → Execute   | 物理寄存器版本的微操作     |

物理实现上将 µop 拆为三条路径，避免整包数百位穿透所有流水级：

| 路径   | 内容                                     | 存储        | 位宽预算   |
|--------|------------------------------------------|-------------|------------|
| Hot    | src/dst tag、ready/age、FU 能力、ROB/组号 | FF/CAM      | 48–80 bit  |
| Exec   | function_id、操作数宽度、result_mode、imm ref | Banked RAM | 48–96 bit  |
| Cold   | PC/next-PC、异常信息、ISA 元数据、debug   | Macro Table | 128–256 bit|

大立即数与长元数据旁置（Immediate Pool / Assist RAM）。

### 3.1 macro_t（草案，字段宽度由 Generator 按配置生成）

```
pc, sequential_pc, inst_bytes, context_id, fetch_tag,
exception_class/valid, serial_before/after, privileged, assist,
restartable, commit_kind, control_flow_kind
```

不为少数架构把全部架构状态塞进公共字段；SPARC 双 PC 之类走
ISA 元数据旁表。

### 3.2 logical_uop_t（草案）

```
op_class, function_id,
src[2:0] (reg_class+index+valid), dst,
flag_src, flag_dst,
operand_size, result_mode, immediate_ref,
group_seq, first, last, attributes
```

关键主张：三源一目的 + 独立条件码输入/输出；多目的复杂操作拆分或走
可选执行单元；大立即数旁置。避免为极少数四源/三目的指令支付 PRF 端口。

### 3.3 提交策略（commit_kind 枚举，初版）

`COMMIT_NORMAL / COMMIT_GROUP / COMMIT_PROGRESS / COMMIT_SERIAL /
COMMIT_ATOMIC / COMMIT_ASSIST / COMMIT_DELAYED_CF`

## 4. 双层退休结构（目标态）

- **Macro ROB**：程序顺序、架构状态、异常边界（第一版 32–48 项）。
- **µop ROB**：执行完成、年龄、回收（64 → 128+ 项）。
- **Rename History Buffer**：映射与恢复。
- **Store Commit Buffer**：有序释放访存副作用。

普通 Macro 最大展开长度受限（8 或 16 µops）；超长指令进 **Assist Engine**
（分段执行、私有临时寄存器、按 ISA 规则保存进度、可中断、可独占退休端）。
正确性基线建立前关闭原 ROB folding 的激进复用。

## 5. 迁移策略（关键工程决策）

1. **vendor 快照 + 可重复 patch**：`C910_RTL_FACTORY/` 视为 vendored 上游，
   不做破坏性原地改写；改造以 patch/ overlay 形式可重复生成，
   保证任何时候可对比原版 PPA/功能。
2. **并行容器（shadow）迁移**：µop 容器先与现有控制信号**并行流水**，
   下游消费者逐个接口切换；每一步 RV64 软件回归保持通过。
   直到所有消费者切换完毕才删除 legacy 路径（opcode 穿透）。
3. **基线先行**：任何 RTL 改动前，`ci/baseline/` 的一键脚本必须
   在原始 RTL 上通过 hello_world + ISA 用例。
4. **位宽是预算不是承诺**：所有结构位宽由 Generator 依据 PRF 数量、
   队列深度、端口配置生成，配置样例见 `configs/*.yaml`（待建）。

## 6. 目标目录结构（逐步引入）

```
core/
├── generator/   # Python：uop/regdomain/scheduler/execution 生成
├── rtl/         # 公共后端新模块（frontend/rename/dispatch/issue/execute/lsu/commit/cache）
├── isa/         # riscv/ m68k/ ... 插件
├── vendor/      # openc910 快照（现状为 C910_RTL_FACTORY，后续搬迁或保留软链）
configs/         # rv64_baseline.yaml / m68k_small.yaml / ...
verification/    # differential / formal / microbench / system
ci/              # baseline 与回归脚本（已建）
```

## 7. 迁移 Pass 计划

每 pass 结束：可提交的可用状态 + 回归通过 + 已知问题清单。
详细 scope 在各 pass 启动时依据 recon 定稿。

- **Pass 0 基线与侦察**（进行中）：smart_run 一键基线；IDU/RTU/LSU 耦合盘点。
- **Pass 1 µISA 骨架（shadow）**：`logical_uop_t`/`macro_t` 打包宏定义 +
  RV64 译码适配器在 ID→IR 边界产出 µop 视图，与 legacy 信号并行流水；
  下游不改。验证：并行一致性断言 + 基线回归。
- **Pass 2 消除 Opcode 穿透**：RF 各 pipe decoder 改为 µop 局部控制译码
  （输入 function_id 而非 opcode/funct）；IR/IS 不再依赖原始指令位。
- **Pass 3 PC/长度与控制流元数据泛化**：去除 16/32-bit LENGTH 位假设，
  ROB PC 恢复改走 macro 元数据；commit_kind/control_flow_kind 生效。
- **Pass 4 双层退休**：Macro ROB/µop ROB 拆分骨架（先保持 RV64 一宏一微
  的平凡映射），关闭 folding 建立基线。
- **Pass 5 执行单元能力化**：fu_capability 掩码驱动 dispatch；
  乘除/浮点/向量/bitmanip 可选模块配置化。
- **Pass 6 LSU 通用化**：endian/size/alignment/ordering/atomic 属性化
  memory_op_t；存储字节序语义与转发统一。
- **Pass 7 异常与特权插件化**：exception_class 抽象、cp0 配置面、
  commit 策略落地。
- **Pass 8+**：µop cache、Flags backend 独立 RAT/PRF、Assist Engine、
  m68k 前端接入（独立立项文档）。

## 8. 不变量（任何 pass 不得破坏）

- RV64 基线用例全部通过（hello_world、ISA_*、MMU、csr、exception……
  以 `ci/baseline/BASELINE.md` 清单为准）。
- vendored RTL 可还原（patch 流程可重复）。
- 单 pass 内不留半切换接口：要么 shadow 并行，要么切换完成。
