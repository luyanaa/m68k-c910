# NWISA LLVM 探索报告（L1 Spike）

> 状态：**探索/界定（不实现后端）**，2026-12-30。
> 输入：`doc/arch/nwisa.md` **v0.4.1【语义冻结】**（§1–§3、§12、§16）、
> `doc/arch/nwisa/toolchain-design.md` v0.2 §4（探索问题与工程量级）。
> LLVM 基线：**LLVM 23.1.8**（release tag `llvmorg-23.1.8`，2026-12-15），
> 源码核对自 `github.com/llvm/llvm-project` 的 `main`（2026-12-30）。
> 方法：逐文件核对 in-tree 源码，重点 Hexagon（唯一生产级 VLIW），
> 次选 ARM/Thumb-2 谓词化与 X86/RISC-V 寄存器类先例。文中路径均为
> `llvm/` 下的真实文件路径，行号按核对时 `main` 快照标注（可能随上游漂移）。

## 0. 结论摘要

| §4.2 问题 | 推荐结论 | 关键 LLVM 证据 | 量级 |
|---|---|---|---|
| 1 TableGen/bundle | **选 (c)：LLVM 只发射 `.nwisa` 文本**；TableGen 只建模单操作 ISel；bundle 成形用自定义 post-RA pass（或保守单操作 group），编码/格式选择交本工具链汇编器 | Hexagon `finalizeBundle`/`BUNDLE`、`HexagonMCCodeEmitter`、`Target.td` 单指令编码假设 | 文本路径 **S**；若走 (b) 集成 MC 编码为 M |
| 2 调度器/`@n` | **post-RA bundler 单独足够保正确性**；不建模固定延迟、不使用 DFA 资源配额；`@n` 是优化层，建议 post-RA bundle 内作用域临时寄存器分配（16 槽），baseline 完全不用 `@n` | `MachineScheduler`（pre-RA）vs `PostRAScheduler`（post-RA）；`finalizeBundle` 的 internal-read 机制；`RegisterScavenging`/`LiveRegUnits` | baseline 不增成本；`@n` 分配属优化层 L |
| 3 选择性谓词化 | 用通用 `IfConverter` + 自定义代价/合法性 hook；谓词类 **可分配**（31 个 + 15 个偶/奇 pair 超寄存器）；guard 仅在白名单 opcode 上开放；默认不全谓词化 | `IfConversion.cpp`、ARM `isProfitableToIfCvt`、Hexagon `PredRegs`/`PredicateInstruction`、ARM `tGPREven`、RISC-V `GPRPair` | 优化层 L（baseline 仅 cmp+分支） |
| 4 ABI/寄存器压力 | 64 GPR 无结构性问题；**主要风险是 32 个 1-bit PR 的 spill/reload**（无直接 PR↔GPR move、cmp 恒写对），建议避免 PR spill或自定义 pair 级 spill hook | `RegisterClassInfo` 压力集/CSR 顺序、X86 `VK1WM`、RISC-V `X0`/`GPRNoX0`、`Register` `isConstant` | 含在 baseline M / 优化 L |
| 5 格式选择/密度 | **可以完全下放给组装器 FormatCatalog，LLVM 不感知编码**；LLVM 只需保持冻结语义面的结构性合法性并输出抽象 bundle | `CodeGenTargetMachineImpl.cpp` 的 AssemblyFile 路径仅需 InstPrinter/AsmInfo/AsmBackend、不强制 MCCodeEmitter；Hexagon 在 MC 层做 compound/duplex 选择；`MCAssembler`/RISC-V 长度松弛先例 | LLVM 侧 **S**；格式选择/编码属 T9 组装器 |
| 6 正确性闭环 | 最小件：Target/MC 描述 + 单操作 InstrInfo/ISel + 寄存器/调用约定/帧 lowering + 文本 AsmPrinter；无优化 `-O0` 即可闭环 `C→LLVM→.nwisa→汇编器→SRM` | `CodeGenTargetMachineImpl.cpp` 文本/对象路径分离；in-tree target 文件分工（以 Hexagon 为参照） | **M**（确认 §4.3） |

---

## 1. TableGen 与 bundle 建模的适配性

### 1.1 LLVM 的通用 bundle 机制：MIR 容器 `BUNDLE` + `finalizeBundle`

LLVM 的 `finalizeBundle`（`llvm/lib/CodeGen/MachineInstrBundle.cpp:137-260`；声明
`llvm/include/llvm/CodeGen/MachineInstrBundle.h:22-40`）提供的是**扁平指令序列 +
一个 `BUNDLE` 头**，不是"按格式的槽位容器"：

- 组装 `MIBundleBuilder` 在序列前插入一条 `TargetOpcode::BUNDLE` 伪指令；
  成员 MI 以 `BundledPred`/`BundledSucc` 标志串起来
  （`MachineInstr.h:500-525`，`isInsideBundle()/isBundledWithPred()/isBundledWithSucc()`；
  `Target.td:1395-1400` 定义 `BUNDLE : StandardPseudoInstruction`，操作数为
  `variable_ops`）。
- `finalizeBundle` 扫描 bundle 内 def/use：**bundle 内部定义**使对应的内部 use 被标成
  `IsInternalRead`（`MachineInstrBundle.cpp:170`）；**外部可见的 def/use** 被汇总复制到
  `BUNDLE` 头指令的操作数上（`MachineInstrBundle.cpp:154,176,234-247`）。因此对
  寄存器分配/调度器而言，bundle 是"一条对外有 def/use 的超级指令"；内部值是
  bundle-local 的。
- 该机制**支持 pre-RA 成形**：代码显式记录 tied virtual-register 约束，注释说明
  "so that bundles that are formed pre-register allocation reflect the relevant
  constraints"（`MachineInstrBundle.cpp:185-191`）。但 regalloc 仍把 bundle 内
  vreg 当普通 vreg 分配，没有"作用域临时寄存器"概念（见 §2.3）。
- 裸的 `finalizeBundle` **不检查 NWISA 语义**：不检查同 group RAW/WAW、不检查
  `;;` 可见性、不检查控制流位置、不检查 `@n` 作用域。这些必须由 target 自己的
  packetizer/bundler 或汇编器 checker 完成。

**关键适配点**：`BUNDLE` 头可以对 NWISA "bundle 是容器"给出近似，但 LLVM 的
`Instruction`/`InstructionEncoding` 假设**单条指令**拥有自己的 `Inst` 位域与
`Size`（`llvm/include/llvm/Target/Target.td:550-556,613-644`；各指令长度可不同，
但一个 `Instruction` 不是一个多操作/多格式 bundle 容器）；`variable_ops`
只表达"操作数个数可变"（`Target.td:872-876`），不能表达"多个子操作 + 格式号 +
group 掩码 + 尾部 literal 槽 + 可变布局"。因此 **TableGen 无法把 NWISA 的
format/bundle 当作一等指令定义**。

### 1.2 Hexagon：生产级 VLIW 的实际做法

Hexagon 是当前 LLVM 树内唯一生产级 VLIW 后端。它的 bundle 是**post-RA 成形**，
而非预定义格式容器：

#### (a) MIR 级：`HexagonPacketizer` + `finalizeBundle`

- Pass 管线：`HexagonTargetMachine.cpp:420-442` 的 `addPostRegAlloc()` 里包含
  `IfConverter` 等；`addPreEmitPass()`（`HexagonTargetMachine.cpp:451-476`）在
  `BranchRelaxation`、`KCFI` 之后才加入 `createHexagonPacketizer(NoOpt)`（line 476），
  属于 **post-RA、pre-emit** 的最终打包阶段。post-RA scheduler 另由
  `HexagonSubtarget::enablePostRAScheduler()` 开启；pre-RA 另有
  `HexagonConvergingVLIWScheduler`（`HexagonMachineScheduler.cpp`、通用
  `VLIWMachineScheduler.h` 的 `VLIWMachineScheduler : ScheduleDAGMILive`）。
- `HexagonPacketizer::runOnMachineFunction`（`HexagonVLIWPacketizer.cpp:173-240`）
  按 scheduling region 调 `PacketizeMIs`。基类通用包化循环在
  `llvm/lib/CodeGen/DFAPacketizer.cpp:150-243`：逐条指令询问 DFA
  `canReserveResources`、与当前 packet 内每条指令做
  `isLegalToPacketizeTogether`/`isLegalToPruneDependencies`，不可加入则
  `endPacket`。
- **资源/槽约束**：DFA 由 `Schedule.td` 自动生成
  （`DFAPacketizer.cpp:1-16` 文件头）；Hexagon 通过
  `HexagonInstrInfo::CreateTargetScheduleState`（`HexagonInstrInfo.cpp:2035-2038`）
  从 `InstrItineraryData` 建 `DFAPacketizer`。它建模的是 Hexagon 固定 4 槽/功能单元
  配额——这与 NWISA **规则 2（不绑定槽配额；`{rc=N}` 仅是 hint）** 直接冲突。
- `endPacket` 调 `finalizeBundle`：基类在 `DFAPacketizer.cpp:141-142`，Hexagon 覆写版
  在 `HexagonVLIWPacketizer.cpp:1894-1928`（line 1926
  `finalizeBundle(*MBB, FirstMI, LastMI)`）。
- Hexagon 的冲突规则也**比 NWISA 宽**：同一 packet 内两操作可同时写同一寄存器
  仅当它们"互补谓词化"（`hasDeadDependence` 注释与逻辑，
  `HexagonVLIWPacketizer.cpp:1210-1240`）；predicate def/use 通过 `.new` 机制可在
  同一 packet 内发生。NWISA R6 严格规则规定：**同 group 跨操作 RAW/WAW 静态非法
  （含谓词展开、守卫写仍计写），谓词消费必须跨 `;;`**——Hexagon 的 packetizer
  合法化/裁剪逻辑不能直接复用。

#### (b) MC 级：Hexagon 用容器 MCInst + 自定义 MCCodeEmitter

Hexagon 是**唯一把 bundle 作为 MC 层容器一直带到编码器**的 in-tree 目标：

- `HexagonAsmPrinter::emitInstruction`（`HexagonAsmPrinter.cpp:754-786`）看到
  `MachineInstr::isBundle()` 后构造 `MCInst` opcode `Hexagon::BUNDLE`，把成员 MI
  经 `HexagonLowerToMC` 降为嵌套 `MCInst` 操作数；随后调用
  `HexagonMCInstrInfo::canonicalizePacket`（`HexagonMCInstrInfo.cpp:124-166,169-186`）
  做 MC 级合法性检查 + compound/duplex/shuffle + slot 数上限检查，再
  `OutStreamer->emitInstruction(MCB)`。
- 编码在 `HexagonMCCodeEmitter.cpp`：
  - `encodeInstruction`（line 396）要求 `isBundle`，遍历
    `HexagonMCInstrInfo::bundleInstructions(HMB)`，对每个子指令调
    `encodeSingleInstruction`（line 427）。
  - **没有独立 bundle header**；每个 32-bit 指令字的 bit 15:14 是 2-bit parse 字段
    （`HexagonBaseInfo.h:291-296`：`INST_PARSE_MASK=0xc000`、`PACKET_END/LOOP_END/
    NOT_END/DUPLEX`）。`parseBits`（`HexagonMCCodeEmitter.cpp:369-394`）按
    `State.Index` 与 `Last` 计算该字段，`encodeSingleInstruction` 里
    `Binary |= Parse` 写入。
  - 指令本体位域由 TableGen `Instruction::Inst` 生成，`getBinaryCodeForInstr`
    来自编码字段；`HexagonInstrFormats.td:48-50` 明确 **"Parse bits are explicitly
    NOT defined in the opcode space to prevent TableGen from using them for decoder
    tables"**——parse bits 是编码器计算出的 packet/format 元数据，不在指令 opcode
    位域。
  - 槽位分配、compound、duplex 的最终编码选择在 MC 层完成：
    `HexagonMCShuffler.cpp`（`HexagonUnitAuction`/`HexagonBid` 做 slot 分配）、
    `HexagonMCCompound.cpp`、`HexagonMCDuplexInfo.cpp`；即 **codegen 只声明 packet
    合法性/成员，MC 层决定最终打包格式**。
- Hexagon 的 `BUNDLE` MCInst 是嵌套容器（`MCOperand::createInst` 持有子 MCInst，
  `HexagonMCInstrInfo::bundleInstructions` 的 `PacketIterator` 迭代），但编码仍按
  成员逐字写出，不是"一个 bundle 一个头 + 槽表"。

#### (c) 其它 in-tree bundling 先例

- **ARM Thumb-2 IT block**：`Thumb2ITBlockPass.cpp:195-280` 用
  `finalizeBundle` 把 `t2IT` 与后续谓词化指令组成 MIR bundle，但 `addPreEmitPass`
  的 `UnpackMachineBundles`（`ARMTargetMachine.cpp:532-545`）在 AsmPrinter 前
  **拆包**；最终编码仍是逐条 16/32-bit 指令（IT 条件掩码在 `t2IT` 指令的立即数
  字段里）。这说明 MIR bundle 还可仅作为 pass 间的"不可拆分分组"标记，不必进入
  MC 容器。
- **AArch64 prefix pseudo**：`AArch64ExpandPseudoInsts.cpp:707,774` 用
  `finalizeBundle` 把 PRFX 与 DOP 粘在一起，同理是 MIR 分组约束。
- **文本汇编交接**：LLVM 普遍支持 `-filetype=asm` 输出（并由 driver 可接外部
  `as`；见 §5），但**没有 in-tree 目标把 bundle 编码主导权交给外部 assembler
  作为默认对象路径**；Hexagon 的 MC 级 bundle 是唯一生产级"LLVM 自带 bundle
  编码器"先例。

### 1.3 对 NWISA 三个选项的评估

| 选项 | 机制可行性 | NWISA 适配/风险 | 结论 |
|---|---|---|---|
| **(a) 每种格式做容器指令 + 槽位子操作** | TableGen `Instruction` 单指令/单 `Inst` 位域假设（`Target.td:550-644`）；`variable_ops` 仅变操作数个数；`BUNDLE` 只是伪指令头，嵌套型操作数只在 Hexagon MC 层由自定义 C++ 构造 | 12–16+ 格式 × 变长操作数组合爆炸；格式/编码尚未冻结（§8 Q1）；把 FormatCatalog 事实源复制进 TableGen，违背 D3 单一事实源与规则 12"新增格式/操作"成本；R6/`;;`/`@n` 语义仍要自定义验证 | **不推荐** |
| **(b) 单操作 TableGen ISel + 自定义 post-RA bundler + 自定义 encoder** | Hexagon 路径已证明可行：`finalizeBundle` + 后置 pass + `MCInst` BUNDLE + `MCCodeEmitter` | 需实现完整 MC 层（`MCInstrInfo`/`MCInstPrinter`/`MCAsmInfo`/`MCCodeEmitter`/`MCAsmBackend`/对象 writer + 编码位域）；编码冻结前无法定稿；编码器与我们的汇编器形成**两份编码实现**（除非从同一 spec 表生成） | **可选后置路径**（待编码冻结且需 LLVM 直接出对象时） |
| **(c) LLVM 只输出 `.nwisa` 文本，由本工具链汇编器编码** | 文本路径仅需 AsmPrinter + MCInstPrinter/AsmInfo（`CodeGenTargetMachineImpl.cpp:170-187`；不强制 MCCodeEmitter）；可通过 target AsmPrinter/raw text/target streamer 输出 `.bundle/;;/.end` 与 `@n`；格式选择与编码是汇编器 `FormatCatalog` 的既有职责（toolchain-design §1.6/T9） | 完全保持 LLVM 对编码/格式无知，符合 D7 与 §4.1"编码未冻结时的文本 asm 闭环"；单份编码实现（本工具链）且新增操作/格式只改 `.td` 的 AsmString/ISel 与 `nwisa_spec`/assembler；代价是 LLVM 无法依赖指令尺寸做布局/松弛（见 §5） | **推荐 baseline 路径** |

**推荐理由（展开）**：
1. 与 D7 一致：bundle 是合法性断言、不是执行承诺，baseline 可以输出保守单操作
   group；bundle 打包与格式选择可分层演进，不被未冻结编码阻塞。
2. (a) 会在 TableGen 里引入未冻结的格式目录，且 TableGen 指令模型不是嵌套槽容器，
   会使后端随 FormatCatalog 演进不断改大量指令定义；直接违反规则 12 的可演进性。
3. 即使未来需要 LLVM 直接产出 ELF 对象，(b) 的 MC bundle 机制也已被 Hexagon 验证，
   可作为第二阶段；baseline 先用 (c) 把正确性闭环打通。

---

## 2. 调度器与 `@n` 窗口的交互

### 2.1 MachineScheduler 与 post-RA 调度的现状

- **pre-RA MachineScheduler**：`llvm/include/llvm/CodeGen/MachineScheduler.h:1504`
  附近 `MachineSchedulerPass` / `SSAMachineSchedulerPass`，核心 DAG 类
  `ScheduleDAGMILive`（`MachineScheduler.h:531` `hasVRegLiveness() { return true; }`；
  `MachineScheduler.cpp:1611` 起）维护 `LiveIntervals`、虚拟寄存器使用与寄存器
  压力；`GenericScheduler` 支持 `TopDown/BottomUp/Bidirectional`，
  `MachineScheduler.cpp:3983-3986` 说明 generic 目标默认 **bottom-up**
  （"simpler and more compile-time optimizations ... in that direction"），
  `OnlyBottomUp` 由 `RegionPolicy`/subtarget `overrideSchedPolicy` 控制。
- **post-RA 调度**：`PostMachineSchedulerPass` / `PostRAScheduler`
  （`PostRASchedulerList.cpp:47-94`，`SchedulePostRATDList : ScheduleDAGInstrs`；
  `PostRASchedulerLegacy::getRequiredProperties()` 要求 `setNoVRegs()`），
  面向物理寄存器与结构 hazard/反依赖，不维护 vreg 寄存器压力；
  `ScheduleDAGMI`（`MachineScheduler.h:310-409` `hasVRegLiveness() = false`）是
  pre/post-RA 共用的轻量 DAG 基类。Hexagon 两者都开
  （`HexagonSubtarget.h:367,379`），并在最后 packetizer 里仅用
  `DefaultVLIWScheduler : ScheduleDAGInstrs` 建依赖图来辅助合法性判断
  （`DFAPacketizer.cpp:44-55,64-110`），**不靠它重排指令**。
- **没有任何固定延迟/槽配额假设进入 NWISA 正确性**：NWISA §3.1/OoO 后端吸收延迟
  （规则 1/3）意味着 scheduler 质量只影响性能，不影响正确性。LLVM 的
  `TargetSchedule.td` `SchedMachineModel`/itinerary 在 baseline 可以设得很粗
  （甚至极简模型），不要用 DFAPacketizer 做 NWISA 的打包合法性（NWISA 无固定
  槽资源约束，只有语义依赖/结构规则/格式容量）。

### 2.2 post-RA bundler 单独是否足够？

**是——足够正确性 baseline，且是推荐的第一里程碑。**
- Baseline 输出每个 bundle 仅 1 个 group/1 个操作：不需要打包、不需要 `@n`，
  不需要调度器感知 bundle；`finalizeBundle` 甚至可不用（AsmPrinter 直接按单操作
  打印 `.bundle ... .end`）。
- 优化层加一个**自定义 post-RA bundler**：在已定序的物理寄存器 MIR 上（参考
  Hexagon `addPreEmitPass` 的位置），按 NWISA 规则将相邻/可本地移动的指令放进
  bundle 的 group，检验同 group RAW/WAW、guard 谓词跨 group 可见性、控制流唯一且
  末 group、谓词对展开、立即数/结构限制；成形用 `finalizeBundle`（若要继续走 pass
  管线）或只设 MIR 标记供 AsmPrinter 输出。
- **不必改 MachineScheduler**：若要提升打包率，可后续再引入 pre-RA VLIW-aware
  scheduler（复用 `VLIWMachineScheduler`/`ConvergingVLIWScheduler` 框架），但这不是
  正确性前提。注意 post-RA bundler 若要从不同源顺序把指令"拉进同一 group"，
  需自己做局部指令移动（`finalizeBundle` 本身不重排；Hexagon packetizer 主循环按
  原序迭代，见 `DFAPacketizer.cpp:185-239`），并保持 terminator/异常/屏障顺序。
- IT/ARM 的教训反过来支持：ARM 的 `IfConverter` 在 `addPreSched2`（post-RA,
  `ARMTargetMachine.cpp:505-520`）后由 `Thumb2ITBlockPass` 组 IT bundle；Hexagon
  在全部后置调度之后才 packetize。NWISA 同样可以"先常规调度，再 post-RA 打包"。

### 2.3 `@n`（bundle-local 虚拟寄存器）的分配与先例

**LLVM 没有现成的"作用域非架构寄存器"概念**。相关机制与先例：

1. **bundle 内部 def/use 可见性**：`finalizeBundle` 把 bundle 内定义、内部使用的
   寄存器标为 `IsInternalRead`，不把它们提升为 `BUNDLE` 头的对外 def/use
   （`MachineInstrBundle.cpp:154-247`）。这是结构上最接近 `@n` 的语义：值对
   bundle 外不可见。但 regalloc 依然按 target 寄存器类分配它，且没有 bundle 结束
   即死亡的打包分配器。
2. **post-RA 临时寄存器/scratch**：`RegScavenger`/`LiveRegUnits`
   （`llvm/lib/CodeGen/RegisterScavenging.cpp:1-43,60-110`；
   `RegisterScavenging.h` `FindUnusedReg`/`isRegUsed`）可在 post-RA 精确查到某
   程序点未被使用/活跃的物理寄存器；`LivePhysRegs`/`LiveRegUnits` 同样用于
   post-RA liveness。这不是作用域分配器，但给了 post-RA bundler 证明"某物理寄存器
   在本 bundle 外不活跃"的手段。
3. **非分配/特殊寄存器类**：`RegisterClass` 可设 `isAllocatable = 0`
   （`Target.td:340-343`）；Hexagon 的 `V65Regs`（含 `VTMP`）就是
   `isAllocatable=0` 的寄存器类（`HexagonRegisterInfo.td:712-715`）。可用来定义
   `TempRegs`（T0..T15）仅供特定 pass/打印使用，而**不进入全局 regalloc 分配**。
4. **成对/复合寄存器**：`RegisterWithSubRegs` + `SubRegIndex`
   （`Target.td:250`；Hexagon `Rdd`、X86 `KPAIRS`、RISC-V `GPRPair`，见 §3）用于
   超寄存器和子寄存器 liveness。

**推荐 `@n` 方案（分层）**：
- **Baseline：不用 `@n`**（§4.2-2 的洞察成立）。优化层再启用。
- **优化层（推荐）**：不要把 `@n` 交给全局 regalloc 当普通 vreg 分配（会产生跨
  bundle 活跃区间、spill reload 破坏 `.end` 作用域，W=16 与 write-once 也难约束）。
  而是在 **post-RA bundler 内做 bundle-scoped 分配**：
  - TableGen 定义 16 个物理寄存器 `T0..T15`（64-bit、无 ABI/CSR 语义、不属于
    GPR 类；`TempRegs` class 可 `isAllocatable=0`，仅作操作数模型），AsmPrinter 将其
    打印为 `@0..@15`；
  - bundler 对 bundle 内源→内部消费者的依赖边，在确认原物理 GPR 在本 bundle 外
    不活跃（用 `LiveRegUnits`/`LivePhysRegs` 检查 bundle 入口/出口及外部 use）后，
    将该内部链改写为 Tn；每个 bundle 内重新分配 `@0..`，write-once、先定义后使用、
    可跨 `;;`、`.end` 即释放；上限 16（设计目标 ≤8，超出时保留在架构 GPR）；
  - 不允许为 `@n` 生成 spill（临时值不跨 `.end`，且语义上无架构寄存器恢复）；
    若压力超过 16 则不生成 `@n` 链（回退 GPR）。
  该方案的结构等价物是 `finalizeBundle` 的内部值隐藏 + `RegisterScavenging` 的
  死寄存器判定；LLVM 树内没有更直接的 bundle-scoped allocator 可复刻。

---

## 3. 选择性谓词化

### 3.1 LLVM if-conversion 机制

- 通用 pass：`llvm/lib/CodeGen/IfConversion.cpp` 的 `IfConverterImpl`（line 78），
  识别 simple/triangle/diamond/forked-diamond CFG，调用 target 的
  `TargetInstrInfo` hook：
  `isProfitableToIfCvt`（line 245,345）、`isProfitableToDupForIfCvt`
  （line 669,710）、`isPredicable`（line 1161）、`PredicateInstruction`
  （line 2146,2201）、`ClobbersPredicate`（line 761,1158）、
  `SubsumesPredicate`（line 1196）、`reverseBranchCondition`、`getPredicationCost`
  （line 1133,2194）、`extraSizeToPredicateInstructions`（line 333）、
  `predictBranchSizeForIfCvt`（line 284）。`PreRegAlloc = MRI->isSSA()`
  （line 464）说明它**同时支持 pre-RA 与 post-RA**；ARM 在 `addPreSched2`（post-RA）
  运行（`ARMTargetMachine.cpp:505-520`），Hexagon 除 pre-RA 早期 if-conv
  （`HexagonEarlyIfConv.cpp`，SSA 上只对 store 等 speculate/predicate 的保守版本）
  外也把通用 `IfConverter` 放在 `addPostRegAlloc()`（`HexagonTargetMachine.cpp:441`）。
- **选择性代价模型先例（ARM）**：`ARMBaseInstrInfo::isProfitableToIfCvt`
  （`ARMBaseInstrInfo.cpp:1964-2078`）分别对单边 triangle 和双边 diamond 比较
  `PredCost` 与 `UnpredCost`，计入分支预测/误预测惩罚、`extraSizeToPredicateInstructions`
  （Thumb2 的 IT 指令要额外 2 字节/每 4 条，line 2054 起）；并且 `hasOptSize`/
  `hasMinSize` 时退回不谓词化以防代码膨胀。这直接对应 NWISA 规则 10
  "选择性谓词化、非默认全谓词化"。

### 3.2 ARM / Hexagon 谓词建模先例

- **ARM 条件码（隐式 CCR，不分配）**：
  - `ARMInstrFormats.td:163-168` `def pred : PredicateOperand<OtherVT, (ops i32imm,
    CCR), (ops (i32 14), (i32 zero_reg))>`：4-bit cond code 操作数 + 可选 CCR
    寄存器操作数，默认 `AL=14`；`class I` 把 `p` 放进 `Inst{31-28}`
    （`ARMInstrFormats.td:559-573`），`AsmString = opc + "${p}" + asm`。
  - `cc_out : OptionalDefOperand`（line 176-182）把 CPSR 写建模为"输入操作数，
    默认 zero_reg，展开为 def"的特殊操作数；`CCR : RegisterClass<...,(add CPSR)>`
    设 `CopyCost=-1, isAllocatable=0`（`ARMRegisterInfo.td:414-418`）。
  - Thumb2 没有指令内条件码，改用 `t2IT` 前缀 + IT block：`Thumb2ITBlockPass`
    （`Thumb2ITBlockPass.cpp:195-280`）把 IT + 谓词化指令 `finalizeBundle`；这是
    "谓词化需要分组约束时用 bundle 容器"的先例。
  - ARM 还有 `tGPREven` 奇数/偶数寄存器类 + `DiagnosticString = "operand must be
    an even-numbered register"`（`ARMRegisterInfo.td:405-412`），是"偶寄存器约束"
    在 TableGen operand class / 诊断中的先例。
- **Hexagon 谓词（显式谓词寄存器类 + 谓词化 opcode 变体）**：
  - `HexagonRegisterInfo.td:140-145,637-639`：P0–P3 四个谓词寄存器，`PredRegs`
    类（Size=32，类型含 `i1` 与向量 mask 类型）。
  - `HexagonInstrFormats.td:81-86` 用 TSFlags 标 `isPredicated`/
    `isPredicatedFalse`/`isPredicatedNew`；谓词化指令不是通用 guard operand，而是
    **独立的 opcode 变体**，并额外接受显式 `PredRegs:$Pu4` 输入
    （`HexagonDepInstrInfo.td:632,648` 等）。
  - `HexagonInstrInfo::PredicateInstruction`（`HexagonInstrInfo.cpp:1707-1765`）
    在 `isPredicable` 检查后，通过 `getCondOpcode` 换 opcode、插入谓词寄存器
    操作数并清 kill flag，完成就地谓词化；`SubsumesPredicate` 等 hook 接入通用
    `IfConverter`。
  - `HexagonExpandCondsets.cpp`（文件头注释）在 post-SSA/pre-RA 处理 mux→条件
    transfer→谓词化的选择性改写，并详细维护 live interval，说明"谓词写目标与
    旧值/其它路径的 liveness"是真实复杂度来源。

### 3.3 NWISA 的 TableGen 建模草案

1. **谓词寄存器类**：
   - `PredRegs : RegisterClass<"NWISA", [i1], 1, (add (sequence "P%u", 0, 31))>`；
     32 个 1-bit 寄存器；`p0` 恒真只读，写入目标类用 `PredNoP0 = (sub PredRegs, P0)`
     （先例：X86 `VK1WM = (sub VK1, K0)` 把恒 1 mask `K0` 排除出可写 mask 类，
     `X86RegisterInfo.td:407,844`；RISC-V `GPRNoX0 = (sub GPR, X0)`，
     `RISCVRegisterInfo.td:382`，`X0` `isConstant=true` line 195）。
   - `p0` 是否用 `isConstant` 标记需谨慎：LLVM `isConstantPhysReg` 主要服务硬连
     零/常量折叠（`TargetRegisterInfo.h:451-452`，`MachineRegisterInfo.cpp:573-587`）；
     `p0` 是恒真，但建议先以 `getReservedRegs` + `PredNoP0` 源/目标区分处理，
     不要让通用 pass 按"零"折叠 guard 语义，Truncate/ISel 里显式把省略 guard
     当作无条件。
2. **`cmp` 的对立对写**：
   - 建模为**15 个偶/奇 pair 超寄存器**（`P2_P3`, `P4_P5`, …, `P30_P31`），
     `SubRegIndex` `sub_pred_even`/`sub_pred_odd`，`CoveredBySubRegs=1`；
     `cmp.<cond>` 单指令 def 一个 `PredPair` 超寄存器，消费者（guard、`sel`、
     `pand/...`）通过子寄存器提取读取 `pD`/`pD+1`，从而天然保证"偶基址 + 原子
     对写"，且检查器/格式级非法（p0/奇基址）可在 ISel/打印前由 TableGen operand
     class `DiagnosticString` 门控（ARM `tGPREven` 先例）。
   - 直接先例：RISC-V `GPRPair` 用 `RegisterWithSubRegs` + `sub_gpr_even`/
     `sub_gpr_odd` + `CoveredBySubRegs=1`  + `CoerceFromRegClass` 建模偶/奇
     GPR 对（`RISCVRegisterInfo.td:91-96,494-535`）；X86 `KPAIRS : RegisterTuples<
     [sub_mask_0,sub_mask_1], [(add K0,K2,K4,K6),(add K1,K3,K5,K7)]>` 及
     `VK1PAIR..VK16PAIR`（`X86RegisterInfo.td:416-417,838-842`）建模 mask 对。
   - 若需要 subreg liveness 让分配器正确看到 pair 与单个 p 的别名，可参考
     Hexagon `enableSubRegLiveness() { return true; }`
     （`HexagonSubtarget.h:381, HexagonSubtarget.cpp:1065`）。
3. **guard 与白名单**：
   - 不建议用 ARM 式 cond-code 操作数（NWISA guard 是**谓词寄存器**，且有 32 个
     可分配谓词）；可给白名单指令定义两种 operand/opcode 形式（无 guard / `(pq)`
     显式 `PredRegs` guard 输入），或定义 target `PredicateOperand` 子类 + 自定义
     `PredicateInstruction` 改写（Hexagon 先例）；`isPredicable`/`isUnpredicable`
     在 TableGen 上精确限制白名单（add/sub/and/or/xor/not/sll/srl/sra/move 及其
     伪操作展开；访存/sel/cmp/系统不可守卫；控制流 guard 独立）。`sel.d` 把
     `PredRegs` 作为普通源操作数，不是 guard。
   - **语义注意**：NWISA 谓词假 = 不写回/无异常/无副作用（§12.1）；LLVM 的
     predicated def 在 SSA/liveness 上通常仍算 def（与 §12.1(d)"守卫写仍计静态
     架构写"一致），但若目标寄存器旧值在假路径仍活跃，直接谓词化一条指令会丢失
     旧值语义。需像 Hexagon `ExpandCondsets`/ARM `IfConverter` 那样只在旧值死或
     用 `sel` 合并的场景做谓词化；不要假设 LLVM 谓词指令天然有"merge 旧值"语义。
4. **carry**：
   - `add.c/sub.c` 定义 GPR + `PredNoP0` 单谓词；`adc/sbc` 读 `GPR,GPR,PredRegs`
     （cin 可含 p0）；无独立 flags/CPSR。TableGen 多目标 def 与普通寄存器分配
     兼容（与 Hexagon 双目标类似），但多精度链跨 bundle 必须走架构谓词，`@n`
     不能承载 carry（§12.2）。
5. **选择策略实施**：
   - 让通用 `IfConverter` 跑在 post-RA（ARM/Hexagon 先例），自定义
     `isProfitableToIfCvt` 只对白名单纯寄存器操作返 true，并对 bundle/group 约束
     与 `.end`/分支位置做保守检查；baseline 可完全关闭（`-O0` 只用 cmp+分支）。

---

## 4. ABI / 寄存器压力

### 4.1 64 GPR 与 32 PR 的 TableGen/regalloc 事实

- **TableGen 寄存器类**：`RegisterClass` 支持任意大小成员列表、`AllocationPriority`
  （0–31）、`CopyCost`、`GeneratePressureSet`、`CoerceFromRegClass`
  （`Target.td:340-405`）；64 个 GPR 对 LLVM 不是结构性问题（in-tree 有 32 GPR 的
  RISC-V/ARM、256 VGPR 的 AMDGPU 等规模先例）。`RegisterClassInfo` 会：
  - 根据 allocatable 数生成压力集上限（`RegisterClassInfo.cpp:144-176`，
    `PSetLimits`/`getNumRegPressureSets`）；
  - 以 volatile 优先、CSR alias 置后的方式构造 allocation order
    （`RegisterClassInfo.cpp:193-240`），并把 reserved reg 过滤掉（line 284 附近）。
  - NWISA 的 ABI 需在 `CallingConv.td`/`CalleeSavedRegs`（先例：
    `HexagonRegisterInfo.td` 末尾 `HexagonCSR : CalleeSavedRegs<...>`）里明确
    callee-saved GPR；r0 恒零需于 `getReservedRegs` 保留（RISC-V `X0`
    `isConstant=true` + `GPRNoX0`/`GPRX0` 类，`RISCVRegisterInfo.td:195-196,365-383`；
    MIPS 同）。
- **32 PR（1-bit）的注意点**：
  1. `RegisterClass` 的 `Size`/`Alignment`、`RegInfo<RS,SS,SA>` 决定 spill 槽
     （`Target.td:81-88,314-321`）；PR 是 1-bit 语义，但若允许 spill，堆栈槽
     对齐/大小与 `storeRegToStackSlot`/`loadRegFromStackSlot` 需 target 实现。
     建议在 TableGen 显式设定 PR 的 `RegInfo`/spill 表达，而不要依赖默认推导。
  2. **PR 不能直接 load/store**：NWISA 没有 GPR→PR 的任意 move，也没有到谓词的
     memory load/store；唯一从 GPR 写入谓词的是 `cmp`（**恒写偶/奇互补对**），
     而 `pand/por/pxor/pnot/pmov` 只在谓词间传输。因此：
     - 单谓词 spill/reload 无法用普通的 `ld/st` 表达；若用 `sel` 把 p 读到 GPR 再
       store，reload 时用 `cmp` 恢复会**同时覆写互补谓词**（尤其 p1/奇谓词无法
       独立恢复），必须做 pair/整段 carry 的语义感知恢复，或由 `sel`+`cmp` 序列
       配合保存对偶值；
     - 结论：**baseline/优化层都应尽量避免 PR spill**。做法：PR 寄存器类给高
       `AllocationPriority`（或 `GlobalPriority`），`GeneratePressureSet` 对
       pair/约束专用类（只用于 operand 校验、`isAllocatable=0`）关闭（TableGen
       `Target.td:374`）；谓词生命周期短（cmp→分支/if-conv 生成的局部谓词），
       31 个可分配谓词通常足够；真需 spill 时再实现自定义 pair 级 spill/reload
       hook（在 `TargetInstrInfo` 的 `storeRegToStackSlot`/`loadRegFromStackSlot`
       里生成 `sel` + `st/ld` + `cmp` 对恢复）。
  3. `PredPair` 超寄存器与单个 p 是 alias 关系，压力集/拷贝成本需按 pair 设置
     （参考 RISC-V `GPRPairRegisterClass` 的 `CopyCost=2, CoerceFromRegClass=GPR`，
     `RISCVRegisterInfo.td:512-535`）；pair 超寄存器不要额外生成重复压力集。
- **显式 carry 跨 IR**：LLVM IR 无 carry 位。`add.c/adc/sub.c/sbc` 需要在 ISel/
  DAG 合法化阶段**模式匹配**（例如 `i128`/多字加法拆分、`uadd.with.overflow`
  等），或在 baseline 只支持 64-bit 整数、把 `i128` 留出 C 子集；carry 谓词跨
  指令 live range 是架构状态（不是 `@n`），跨 bundle 传递合法（§12.2）。
- **大立即数/栈/调用约定**：`li rd, imm64` 作为伪操作由汇编器 literal 槽消解
  （§16.3/§1.1.3）；在文本路径中 LLVM 只需打印 `li`/符号标签，汇编器负责
  literal 槽与 `R_NWISA_LIT` 等重定位（toolchain-design §1.4）。栈帧/调用约定是
  Q13 开放项，LLVM side 需冻结：sp/fp/ra 寄存器选择（ret 用链路 GPR 候选 r31）、
  参数/返回值寄存器、callee-saved 集合、栈对齐、PR 是否 callee-saved（建议
  易失 + 由调用点/胶水保存，或按 ABI 草案冻结）。

---

## 5. 格式选择与代码密度：是否可完全交给汇编器？

**结论：可以；而且推荐 baseline 全部下放给本工具链汇编器的 `FormatCatalog`，
LLVM 保持对编码无知。** 依据：

1. **LLVM 的文本输出路径与编码器解耦**：`llvm/lib/CodeGen/CodeGenTargetMachineImpl.cpp:170-215`：
   - `CodeGenFileType::AssemblyFile`（line 170）只创建 `MCInstPrinter`
     （line 174）、`MCAsmInfo` 等，并**仅在 `ShowMCEncoding` 时才创建
     `MCCodeEmitter`**（line 179-181）；但仍会调用
     `createMCAsmBackend`（line 183）并传给 `createAsmStreamer`。因此文本路径
     不需要 `MCCodeEmitter`，也不需要对象 writer/ELF writer；需要一个最小
     `MCAsmBackend` stub + `MCInstPrinter`/`MCAsmInfo`/`AsmPrinter`。
   - `ObjectFile`（line 189-215）才强制 `MCCodeEmitter` 与 `MCAsmBackend` 并建
     `MCObjectStreamer`。这印证了"只输出 `.nwisa` 文本"可避开编码/对象层。
2. **外部汇编器交接先例**：LLVM/clang 通过 `-no-integrated-as`
   （`llvm/include/llvm/MC/MCTargetOptions.h:71` 的 `DisableIntegratedAS`；
   `CodeGenTargetMachineImpl.cpp:67-75` 调用 `setUseIntegratedAssembler(false)`；
   `clang/lib/CodeGen/BackendUtil.cpp:381`）普遍支持"LLVM 出 asm 文本、外部 as
   编码"。树内**没有**某个 target 把"指令格式选择/编码"默认委托给外部汇编器
   作为对象生成路径；但**LLVM 内部已有"在更低层做最终打包/长度选择"的明确先例**：
   - **Hexagon**：codegen packetizer 只决定 packet 成员/合法性，`HexagonInstPrinter`/
     `canonicalizePacket`/`HexagonMCShuffle`/`HexagonMCCompound`/
     `HexagonMCDuplexInfo` 在 MC 层再决定 compound/duplex/slot 布局，最后
     `MCCodeEmitter` 按 `parseBits` 编码（见 §1.2）。
   - **MC 层可变长度松弛**：`llvm/lib/MC/MCAssembler.cpp:700-705` 的
     `while ((FirstStable = relaxOnce(FirstStable)) > 0)` 循环 + `fixupNeedsRelaxation`
     （line 869-897）；RISC-V `RISCVAsmBackend::fixupNeedsRelaxationAdvanced`
     （`MCTargetDesc/RISCVAsmBackend.cpp:101-140`）在汇编/布局阶段在 16/32-bit
     形式间松弛。这支持"格式/长度选择可由低于 codegen 的汇编层决定"。
   - Hexagon 的 `.cur`/`.new`/duplex 等最终编码选择甚至晚到 MC 层，说明
     编译器不必预先决定最终编码格式。
3. **对 NWISA 的具体约束（LLVM 不知道编码但必须保持的）**：
   - LLVM 仍需保证**语义冻结的结构规则**：每 bundle 至多一个控制流且末 group、
     至多一个陷入、同 group 同操作 RAW/WAW 禁止、guard 白名单、cmp 偶 pair、
     `@n` 作用域/index<16/write-once、`.isa` 扩展声明对应操作集合——这些由
     LLVM 的 post-RA bundler/AsmPrinter 生成并由汇编器 checker 复核；格式容量
     （某 bundle 超出 FormatCatalog 最大 op 数/立即数槽）由汇编器在 T2/T9 报
     `E_FORMAT_NO_FIT`，LLVM baseline 保持保守（单操作 bundle 或 ≤ 保守上限）。
   - **LLVM 不能依赖指令/ bundle 的最终字节尺寸**：文本路径下分支目标/标签由
     汇编器解析；避免 jump table、constant island、需要精确 code size 的布局
     优化；分支用固定宽度 PC 相对字段 + 汇编器/linker 解析（对应 toolchain-design
     §1.4 的"链接期不做松弛、固定宽度字段/literal 槽"策略）。`AsmPrinter` 只需
     打印符号标签；bundle 对齐由汇编器/链接器负责（`.align`/section alignment）。
   - 代码密度来源（格式选择/duplex/紧缩）因此归 T9 汇编器 FormatCatalog，而不是
     LLVM 后端；LLVM 后端只需在优化层做"打包/`@n`/选择性谓词化"以给汇编器提供
     更好的 bundle 结构。这与 toolchain-design §4.3 "格式/伪指令后增加"的编码成本
     归入工具链而非 LLVM 的划分一致。

---

## 6. 正确性验证闭环（no-optimization baseline）

### 6.1 闭环

```
C 源 / LLVM IR
   │  clang -O0 -S -emit-llvm（或先手写 .ll）
   ▼
LLVM IR ── llc -O0 -mtriple=nwisa64 -filetype=asm ──►  .nwisa 文本
                                                    （单操作 group，无 @n）
   │  T1 parser → Bundle IR；T2 checker（结构/依赖/谓词/guard/格式能力）
   ▼
合法 Bundle IR ── T4 ProvisionalFlatProvider / T9 真实 FormatCatalog ──► .nwb/ELF
   │                    │
   │                    └──► T3 SRM（顺序参照，直接消费 IR 或编码）
   ▼
T3 架构 trace JSONL  ◄── T5 比较器（复用 compare_lanea 纪律：空 whitelist、
                         非法路径精确一致、>20% 停止损失）
```

- **同一二进制/同一 IR 的 SRM vs RTL**：架构 trace（`arch_writes`/`mem_writes`/
  异常/trap）精确比对（toolchain-design §2.3）；LLVM 不参与语义裁决，SRM 是
  golden。
- **C-level 差分**：LLVM `-O0` vs `-O2`（未来）不要求逐条 trace 相同，只要求程序
  可观察输出/checkpoint 架构状态一致；用自检测试程序或 syscall 输出字节比对，
  避免把调度差异当错误。V2 生成向量/T5 harness 复用。
- baseline 先手写少量 `.ll` 走通，再用 clang 生成 C 子集（整数、64-bit 访存、
  分支、循环、简单调用/返回、`syscall`/退出）；逐步扩到 C 标准库最小集。

### 6.2 最小 LLVM 部件清单（按文件职责）

参考 in-tree Hexagon 文件布局即可（`llvm/lib/Target/Hexagon/*` 与
`llvm/lib/Target/Hexagon/MCTargetDesc/*`），最小 baseline 需要：

1. **Target/MC 描述与注册**：
   - `NWISATargetInfo`/`MCTargetDesc` 注册（`MCInstrInfo`、`MCRegisterInfo`、
     `MCSubtargetInfo`、`MCAsmInfo`、`MCInstPrinter`；以及文本路径仍需的最小
     `MCAsmBackend` stub）；
   - Triple/DataLayout（64-bit、LE、指针 64；`.be` 是访存后缀不是全局大端）。
2. **TableGen 寄存器与指令**：
   - `NWISARegisterInfo.td`：GPR 64（r0 reserved）、`PredRegs` 32（p0 reserved，
     `PredPair` 15 对超寄存器用于 cmp）、可选 `TempRegs`（先只保留定义，baseline
     不用）；调用约定/CSR mask；
   - `NWISAInstrInfo.td`/`NWISAInstrFormats.td`：Base+P 单操作定义（add/sub/and/
     or/xor/not/sll/srl/sra/mul/div/rem/ld/st/ldx/stx/cmp/sel/分支/call/ret/
     syscall/fence/ifence/nop/li 伪操作等），`AsmString` 严格匹配 `.nwisa` 语法
     （含 `.w/.d`、size 后缀、`.be/.aq/.rl/.so` 后缀、`(pq)` guard 打印）；给每个
     指令标 `isTerminator/isBranch/isReturn/mayLoad/mayStore/isPseudo` 与
     `isPredicable`（baseline 可只对分支控制流使用 cmp 谓词，不做数据谓词化）；
   - SelectionDAG 匹配模式（或最小 GlobalISel 路径；baseline 推荐 SelectionDAG，
     与 `-O0` 和 `llc` 流程最直接）。
3. **C++ 后端骨架**（以 Hexagon 对照）：
   - `NWISATargetMachine`/`NWISASubtarget`/`NWISAFrameLowering`/`NWISAISelLowering`/
     `NWISAISelDAGToDAG`（把大立即数落为 `li`，地址 `[base+imm12]`，超过 imm12
     用 `li`/add 或 literal；分支 `analyzeBranch`/`insertBranch`/
     `reverseBranchCondition`；call/ret 调用约定与栈操作；无 EH/unwind/varargs
     可先禁用）；
   - `NWISAInstrInfo`：`copyPhysReg`（`mov`/`or rd, rs, r0`）、`storeRegToStackSlot`/
     `loadRegFromStackSlot`（先只支持 GPR）、`expandPostRAPseudo`（`li` 可原样留给
     汇编器或展开为 literal 伪指令）、`isPredicable` 等 hook（baseline 可最小）。
4. **AsmPrinter/打印层**：
   - 自定义 `NWISAAsmPrinter`（或 target streamer）输出：
     `.bundle` / 每 group 操作 / `;;` / `.end`，`;;` 与 terminator 在末 group，
     `.text/.globl/.align/.isa base,p,d`、符号标签；`@n` 打印（优化层）与 guard
     前缀 `(pN)`；`li` 保留为汇编器伪操作；
   - `mcinstprinter` 只负责单操作打印；不需要 `MCCodeEmitter`/ELF writer。
5. **Pass 配置**：`addPreEmitPass` 挂自定义 post-RA bundler（baseline 可先只做
   "单操作 group + 每 bundle 一个操作" 的规范化；优化层再加打包）；`-O0` 时可用
   `-O0`/关闭 if-conversion；不需要 `TargetSchedule` 精细 itinerary（但需提供
   可用的基本 `MCSchedModel`/默认模型，避免 MachineScheduler 异常）。
6. **clang/driver（可选后置）**：`clang --target=nwisa64-unknown-elf` 需要
   TargetInfo/Triple 识别、`__NWISA__` 宏、LP64/char signed 等 ABI 参数；baseline
   可先用 `clang -target <LP64-LE-target> -S -emit-llvm` 生成等价 IR 再 `llc
   -mtriple=nwisa64`（需保持 DataLayout 一致），或直接手写 `.ll` 测试；完整 C
   驱动属于 M 类 baseline 的自然部分。

**baseline 关键约定**（不依赖调度/格式）：
- 每 bundle 单操作、单 group；cmp 与其消费谓词的分支**分属不同 bundle**（或不同
  group），避免同 bundle 内 guard 读未跨 group 生产的谓词（§3.2/§16.1-7）；
- 不做 `@n`、不做数据谓词化、不做 bundle 打包、不做格式选择；
- 分支用固定宽度 PC-relative/汇编器标签解析；`li` literal 槽由汇编器消解；
  不使用 jump table/异常处理/可变大小依赖；
- 先验证 `llc -filetype=asm` 输出能被 T1/T2 接受且 T2/T3 闭环，再扩大指令覆盖。

---

## 7. 证据-推荐表与工程量级修订

### 7.1 证据-推荐汇总

| # | 推荐路径 | 直接证据（LLVM 源文件/机制） | 量级（LLVM 侧） |
|---|---|---|---|
| 1 | **文本汇编路线 (c)**：TableGen 建模单操作/谓词/寄存器；自定义 post-RA bundler（或 baseline 单操作 group）+ 自定义 AsmPrinter 出 `.nwisa`；不建模 format 容器、不写 MCCodeEmitter/对象 writer。未来若需 LLVM 自带对象输出，再评估 Hexagon 式 MC BUNDLE + encoder | `MachineInstrBundle.cpp:137-260`（`finalizeBundle`、internal read）；`Target.td:1395-1400`（`BUNDLE` 伪指令/`variable_ops`）、`Target.td:550-644`（单指令 `Inst`/`Size`）；Hexagon `HexagonVLIWPacketizer.cpp:173-240,1894-1928`；`HexagonMCCodeEmitter.cpp:369-450`（parseBits/逐字编码）；`HexagonAsmPrinter.cpp:754-786`；`HexagonMCInstrInfo.cpp:124-186`（MC 层 compound/duplex/shuffle） | S（文本）；M（若做 (b) 到对象） |
| 2 | **post-RA bundler 单独保正确性**；不用固定延迟/DFA 槽模型；`@n` 属优化层，post-RA bundle-scoped 分配 T0–T15，不跨 bundle、不 spill，baseline 禁用 | `MachineScheduler.cpp:3983-4006,4685-4699`（pre/post-RA），`MachineScheduler.h:310-409,531`；`PostRASchedulerList.cpp:47-94`（`setNoVRegs`）；`DFAPacketizer.cpp:1-16`（DFA 来自 Schedule.td）、`HexagonInstrInfo.cpp:2035-2038`；`MachineInstrBundle.cpp:185-191`（pre-RA bundle 对 vreg 的支持有限）；`RegisterScavenging.cpp:1-43,60-110`/`RegisterScavenging.h` | baseline 0；优化层 L（含打包/`@n`） |
| 3 | 通用 `IfConverter` + 选择性代价/白名单 hook；`PredRegs` 可分配 32（p0 reserved），`PredPair` 15 个偶/奇超寄存器建模 cmp 对写；guard 只开放白名单；baseline cmp+分支、不全谓词化 | `IfConversion.cpp:78,464,1119-1211,2146,2201`；`ARMBaseInstrInfo.cpp:1964-2078`；`ARMInstrFormats.td:163-182,559-573`；`ARMRegisterInfo.td:405-418`；`Thumb2ITBlockPass.cpp:195-280`；`HexagonInstrFormats.td:81-86`；`HexagonInstrInfo.cpp:1702-1765`；`HexagonRegisterInfo.td:637-639`；`RISCVRegisterInfo.td:91-96,494-535`（pair 超寄存器）；`X86RegisterInfo.td:416-417,844`（K0/WM） | baseline 含在 M；if-conv+predication 优化 L |
| 4 | 64 GPR 正常分配（r0 reserved）；PR 31 可分配 + pair 别名管理；**避免 PR spill**（或自定义 pair 级 spill hook）；carry 在 ISel 匹配 `add.c/adc`；baseline 可先只支持 i64、大立即数走 `li` 伪操作 | `Target.td:81-88,235-237,314-405`（RegInfo/Size/`isConstant`/`AllocationPriority`/`GeneratePressureSet`）；`RegisterClassInfo.cpp:144-176,193-240,284`；`RISCVRegisterInfo.td:195-196,365-383`；`X86RegisterInfo.td:407,844`；`HexagonRegisterInfo.td` `HexagonCSR`；`MachineRegisterInfo.cpp:573-587` | M（baseline ABI/骨架内） |
| 5 | 格式选择/代码密度**完全交给本工具链 FormatCatalog**；LLVM 只输出语义 bundle 文本。不要依赖字节尺寸/松弛；固定宽度分支字段/literal 槽；LLVM 不实现 encoder/ELF writer | `CodeGenTargetMachineImpl.cpp:150-215`（AssemblyFile 不强制 MCCodeEmitter；ObjectFile 才强制）；`MCTargetOptions.h:71` + `BackendUtil.cpp:381`（`-no-integrated-as` 先例）；`HexagonMCInstrInfo.cpp:124-186` + `HexagonMCShuffle`/`MCCompound`/`MCDuplex`（MC 层选择打包格式）；`MCAssembler.cpp:700-705,869-897` + `RISCVAsmBackend.cpp:101-140`（汇编层长度松弛） | LLVM 侧 S；编码/格式在 T9 组装器 |
| 6 | 最小部件 = Target/MC 描述 + 单操作 InstrInfo/ISelLowering/DAGToDAG + RegInfo/CallingConv/FrameLowering + 文本 AsmPrinter/InstPrinter/AsmInfo + 最小 AsmBackend stub + PassConfig；`-O0` 不打包/无 `@n`/无数据谓词化，cmp 与分支分 bundle；先手写 `.ll` 再接 clang | `CodeGenTargetMachineImpl.cpp:120-215`（pass/文本流路径）；文件职责参照 `llvm/lib/Target/Hexagon/`（`HexagonTargetMachine.cpp`、`*InstrInfo`、`*ISelLowering`、`*AsmPrinter`、`MCTargetDesc/*`）；目标基线 `llc -filetype=asm` | **M**（确认 §4.3） |

### 7.2 对 toolchain-design §4.3 工程量级的修订

| 层 | §4.3 原量级 | 本报告修订 | 说明 |
|---|---|---|---|
| MC/汇编-反汇编-编码集成（LLVM 侧） | **S–M** | **S（推荐文本路线）**；若未来 (b) 集成 MC/对象则 **M** | 文本路径只需 `AsmPrinter/MCInstPrinter/MCAsmInfo` + 最小 `MCAsmBackend` stub；编码器/格式选择由本工具链汇编器（T9 FormatCatalog）承担，不算 LLVM 后端工作量。注意这仍包含 We 需提供的最小 MC 描述/打印层，不是零成本。 |
| Baseline 正确性后端（单操作 group、无 `@n`、无谓词优化、int+访存+分支+ABI） | **M** | **M（确认）** | 仍需 ISel/寄存器分配/帧/调用约定/分支/cmp+guard/文本打印；64 GPR/32 PR 的 TableGen 类与 ABI CSR 草稿、PR 无 spill 约束、clang/triple 最小适配是主要成本；文本路线削掉了编码/对象层的部分，但不足以降为 S。 |
| 优化层（bundle 打包、`@n` 分配、选择性谓词化、调度质量、格式选择） | **L** | **L（LLVM 内：打包/`@n`/谓词化/调度）；格式选择+编码从 LLVM 移到工具链 T9，不计入 LLVM 优化层** | OoO 后端使调度质量可降级为性能选项；但 `@n` scoped 分配、post-RA 打包合法性、选择性 if-conv 与 bundle 约束交互仍是长期主线（Itanium/Elbrus 教训：优化层是主导成本）。格式选择由 FormatCatalog 承担，使 LLVM 不必承担 VLIW 格式枚举/编码优化，但仍需在打包时考虑保守的结构上限。 |
| 生产级完整度（FP/向量化、调试信息、ABI 稳定、运行时/加载器） | **L+** | **L+（确认，超出本 spike）** | 本报告只覆盖 Base+P+基本 D 的正确性/探索边界。 |

**总体判断**：`toolchain-design §4.3` 的三档量级方向正确；本报告确认 **Baseline M / 优化 L**，并把 **编码-格式选择明确移出 LLVM 侧**：推荐路线下 LLVM 的 MC 集成降为 **S（文本输出）**，而真实编码复杂度由本工具链 T9/FormatCatalog 承担（与 D1/D3/D7 的单一编码实现原则一致）。后续实施前建议先验证三个小实验（不改变本结论）：(i) 用最小 MC stub 打通 `llc -filetype=asm` 输出 `.bundle/;;/.end`；(ii) 用 `PredPair` 超寄存器 + RISC-V `GPRPair` 模式验证 `cmp` 对写与 regalloc；(iii) 用 `-O0` 单操作 bundle 跑通 T1/T2/T3/T5 闭环。
