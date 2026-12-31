# NWISA LLVM B2 报告：P 扩展谓词语义与保守 if-conversion

> 状态：**B2 完成**，2026-12-31。
> 输入：`doc/arch/nwisa.md` v0.4.3（§12 谓词/carry 模型为绑定规范，§3.2/§16.4 依赖与操作语义）、
> `doc/arch/nwisa/abi.md`（PR 全易失、pair 域、r1/r31 约定）、
> `doc/arch/nwisa/llvm-exploration.md`（§3.3 TableGen 建模草案、§4 ABI、规则 10 选择性谓词化）、
> `doc/arch/nwisa/llvm-b0-report.md`、`llvm-b1-report.md`、
> `doc/arch/nwisa/toolchain-design.md` §1.1、`core/nwisa/asm/`、`core/nwisa/sim/`、`core/nwisa/spec/nwisa_spec.py`。
> 实现提交（`nwisa-llvm`，基于 B1 `0b12f6eba`）：
> - **`e53eb08fa`**：谓词基础设施 + 保守 if-conversion pass；
> - **`1a2c353cd`**：B2 验证 battery（`b2-tests/`）。
> 范围：B2.1 谓词基础设施与 ISA 表层；B2.2 目标局部保守 if-conversion；B2.3 验证 battery；
> B2.4 本报告。**未改**调度器/RA 算法，无 `@n`，无 D-slot/格式工作，无内存操作谓词化，
> 无 guarded `sel`；冻结编码/语义未动。

---

## 0. 结论摘要

- **谓词 ISA 表层已补齐并通过项目汇编器 + SRM 端到端验证**：
  - 32 × 1-bit PR 类 `PredRegs`（`p0` 常量/保留、`PredNoP0` 可写类）、15 个偶/奇
    谓词对超寄存器 `P2_P3…P30_P31`（`PredPair`，`sub_pred_even/odd`，
    `CoveredBySubRegs=1`）；
  - `cmp.<cond>.<sz>` 全 10 条件 × `.w/.d`（20 条 TableGen 指令）、4 操作数
    `sel.d`、冻结白名单内 guarded 整数 ALU/move（含寄存器/立即数源形式）、
    `pand/por/pxor/pnot/pmov`、guarded 分支 `(pq) jmp`；
  - AsmPrinter 打印全部新形式，输出经 `core/nwisa/asm` parser+checker 接受，
    SRM 执行语义一致。
- **保守 if-conversion pass 已实现并可控**：
  - 新 pass `NWISAIfConversion`（`addPreEmitPass` 中位于 bundler 之前），
    分两阶段：① 谓词对分配（把固定 p2 的 `P_CMP_SEL`/`P_BR_COND` 伪操作展开为真实
    `cmp + sel.d/(pq) jmp`，15 对轮转分配）；② `-nwisa-ifcvt`（默认 `true`，
    `-nwisa-ifcvt=false` / clang `-mllvm -nwisa-ifcvt=false` 可关）控制的小
    diamond/triangle if-conversion。
  - **只谓词化冻结白名单**（add/sub/and/or/xor/not/sll/srl/sra + move），
    从不谓词化访存、`sel`、`cmp`、`mul/div`、call、trap/barrier；小阈值
    （每臂 ≤8 条含 LI，≤4 条实际 ALU/move）外的 CFG 保持分支。
  - 支持：公共 join diamond、尾复制 RET 菱形、单臂 fall-through 并入另一臂的
    triangle、嵌套小菱形（保守地只转换最内层叶子，外层保持分支）。
- **R6 依赖已贯通**：bundler 收集谓词 super-register 时按子寄存器展开，
  `cmp` 对写与 guard/`sel`/分支读的 RAW、以及多目标（对展开）WAW 在同 group
  被拒绝并拆 `;;`；守卫写仍计架构写（WAW 也拆组）。Bundler 容量需求同步计入
  guard aux byte 与 guarded-immediate literal 槽。
- **验证结果全绿**：
  - B0 battery **14/14 PASS**（exit 0），B1 battery **22/22 PASS**（exit 0）；
  - 新增 **b2 battery 14/14 PASS**（exit 0）：12 个新程序/定向用例（C + IR）
    + 1 个手写 MIR 形式全覆盖 + 负向汇编器规则检查；每个 C/IR 用例编译
    （bundle on/off）×（ifcvt on/off）四种模式、经项目汇编器、SRM 执行，
    程序结果与 ABI 可观察架构状态（r1、callee-saved/fp/sp/ra、PR、栈内存）
    四模式一致，且与预期值一致。
  - 选择性谓词化实际发生：packed 编译输出静态条件分支 **off 10 → on 4**，
    共转换 **6** 个条件分支（5 个菱形/三角 + 嵌套内层 1 个），产生 11 条 guarded
    操作；静态操作数 469 → 450（−19）。非转换用例（访存臂/调用臂/大臂）仍保留
    条件分支且正确。
  - 18 个 `?:`（18 个 select / 18 个 cmp）压力程序实际打印出全部 15 个 pair 基址
    `p2..p30` 并回绕复用。
- **共享 LLVM/clang 文件改动 = 0**：全部改动在 `llvm/lib/Target/NWISA/`。
  m68k-c910 仅新增本报告。
- 未触发 STOP：未发现 §12 在目标工具链/模拟器上不可实现，也未发现 SRM 与 §12
  语义冲突（详见 §5 的冻结规范反馈，仅为文案/组合事实登记）。

---

## 1. 架构与实现

### 1.1 谓词基础设施（B2.1）

#### 寄存器建模

`NWISARegisterInfo.td`：

- `PredRegs`：32 个 1-bit PR（`P0..P31`），`P0 isConstant=true`；仍
  `isAllocatable=0`（v1 ABI 无 PR spill/重载路径，见 §5/deviation）。
- `PredNoP0 = (sub PredRegs, P0)`：单谓词写目标类（`p1..p31`），谓词逻辑指令
  使用；`p0` 写非法在 TableGen 目标类层面已排除，checker 再报
  `E_PRED_ILLEGAL_DEST`。
- 15 个偶/奇配对超寄存器 `P2_P3, P4_P5, …, P30_P31`：
  `RegisterWithSubRegs` + `SubRegIndex<1,0>` / `SubRegIndex<1,1>` +
  `CoveredBySubRegs=1`；`sub_pred_even` / `sub_pred_odd` 可抽取偶/奇成员。
  `PredPair` 类只含这 15 个合法 `cmp` 目标基址（p2..p30，偶编号）。
- 谓词对是「原子对写 + 成员 alias」的直接建模（RISC-V `GPRPair` 先例）：
  谓词对操作数的 def 经子寄存器展开即得到 `p2,p3` 两个架构写。

#### 指令定义（`NWISAInstrInfo.td`）

- `CMP_<COND>_{W,D}`：10 条件 × `.w/.d` = 20 条；`(outs PredPair:$pd),
  (ins GPR:$ra, GPR:$rb)`，语义 `cmp.<cond>.<sz> pd, ra, rb`；`pd` 写互补对。
- `SEL_D`：`(outs GPR:$rd), (ins PredRegs:$pq, GPR:$ra, GPR:$rb)`，4 操作数，
  无守卫变体，`.d` only（§16.4）；`pq` 是普通源操作数（不是谓词化标记）。
- 白名单 guarded ALU（仅 `add/sub/and/or/xor/sll/srl/sra`）：
  `G<OP>_{W,D}`（寄存器源）与 `G<OP>_{W,D}_IMM`（立即数第二源）；
  `GNOT_{W,D}`；`GMOV` / `GMOV_IMM`。opcode 命名上把 guard 谓词作为显式
  `PredRegs` 输入操作数（如 `GADD_D $rd, $pq, $ra, $rb`），不是通用
  `isPredicated` 标志。`hasSideEffects=0`。
- 谓词逻辑：`PAND/POR/PXOR`（3 op）、`PNOT/PMOV`（2 op），目标 `PredNoP0`。
- 控制流谓词消费：`JMP_PRED (ins brtarget:$target, PredRegs:$pq)`，
  `isBranch/isBarrier/isTerminator`，打印 `(pq) jmp target`。
- 保留 B0 的固定 p2 伪操作 `P_CMP_SEL` / `P_BR_COND` 及其 `CMP_FIXED` /
  `SEL_FIXED` / `JMP_P2` 兼容展开（predalloc pass 正常运行时不再产生它们）。

#### AsmPrinter（`NWISAAsmPrinter.cpp`）

- `cmp.<cond>.<sz>`：从 `PredPair` 操作数抽 `sub_pred_even` 打印偶基址
  `p<2i>`（奇成员由 cmp 语义隐含写）。
- `sel.d rd, pq, ra, rb`。
- guarded 指令：`(pN) add.d rd, ra, rb` / `(pN) add.d rd, ra, imm` /
  `(pN) not.d rd, ra` / `(pN) mov rd, ra` / `(pN) mov rd, imm`，与
  `toolchain-design.md` §1.1 的 `(pq) op ...` 语法一致；汇编器 parser 将
  `mov` 展开为带 guard 的 `or`（白名单内）。
- `pand/por/pxor/pnot/pmov` 与 `(pq) jmp`。
- 所有上述输出均能被 `core/nwisa/asm` parser/checker 接受（b2 battery 中
  每个 `.s` 先单独过 assembler）。

### 1.2 谓词分配与保守 if-conversion（B2.2）

新文件 `NWISAIfConversion.cpp`，单个 `MachineFunctionPass` 挂在
`NWISAPassConfig::addPreEmitPass()`，顺序在 `NWISAPostRABundler` 之前：

```
... -postrapseudos -post-RA-sched -block-placement -nwisa-ifcvt -nwisa-postra-bundler -nwisa-asm-printer
```

#### 阶段 1：谓词对分配（`allocatePredicates`）

- 把 `P_CMP_SEL` 展开为 `CMP_<cond>_<sz> pair, lhs, rhs` +
  `SEL_D rd, even, tval, fval`；
- 把 `P_BR_COND` 展开为 `CMP_<cond>_<sz> pair, lhs, rhs` +
  `JMP_PRED target, even`；
- 每次分配取下一对（15 对 round-robin）。因为每个谓词只在紧邻的
  `sel`/分支前使用、消费后即死，轮转不会制造 live 冲突；同时让编译器在
  多 select 函数中实际触及全部 15 对（b2_12 验证）。
- **不依赖 LLVM 寄存器分配器分配 PR**：虚拟谓词寄存器/pair spill 不在 v1 ABI
  能力内（无 GPR↔PR move、无谓词 load/store、cmp 恒对写）；本 pass 在
  post-RA 物理 MIR 上做确定性 pair 分配。`PredRegs`/`PredPair` 类仍完整建模
  32 PR / 15 对的合法域，MIR 校验与 bundler 依赖分析都看到精确别名。

#### 阶段 2：if-conversion（`tryConvert`，受 `-nwisa-ifcvt` 控制）

识别模式（后 RA，GPR 已物理化，无 SSA/phi）：

1. 头块 `H` 以 `JMP_PRED T, p` 结尾（可选随后无条件 `JMP F`），两后继为
   `T`（p 真）与 `F`（p 假）。
2. 臂块满足以下之一：
   - **普通 diamond**：`T`、`F` 均单前驱 `H`，二者汇聚到同一 `Join`
     （`JMP Join` 或 layout fall-through 到 `Join`）；删两臂，guarded 序列
     + `JMP Join`。
   - **尾复制 RET 菱形**：`T`、`F` 均为 leaf `RET` 结尾（`-O1` 默认
     tail duplication 产生）；合并 guarded 序列 + 单 `RET`。
   - **单臂 fall-through triangle**：`F` 的落点恰是 `T`（`T` 已有 join 语义，
     前驱 `{H,F}`），只谓词化 `F` 的臂操作并保留 `T`；对称情况同理。
3. 每个被移动/谓词化的臂：
   - 仅允许白名单指令：`ADD/SUB/AND/OR/XOR/SLL/SRL/SRA/NOT`、
     `MOV`/`COPY`、以及纯 `LI`。任何 `LD/ST`、`CALL`、`RET`、`CMP`、
     `SEL`、`JMP`、`MUL/DIV`、trap/barrier/未知 opcode 立即拒绝转换。
   - 阈值：臂内非 debug 指令 ≤ **8**（含 LI 物化），实际 ALU/move 操作
     ≤ **4**。超阈值保持分支（b2_11 验证）。
   - `LI` 折叠：臂内 `li rT, imm` 若 `rT` 仅在臂内作为白名单 ALU/move 源
     （且最终未在臂外被读出）则删除 LI，把立即数折入 guarded ALU/move 的
     立即数形式（`(p) add.d rd, ra, imm` / `(p) mov rd, imm`）；越过 `[-32,31]`
     时由 bundler 计 literal 槽、汇编器消解（b2_13 用 1e9/-2e9 验证）。
     折叠前做跨块使用安全检查（`isReadOutside`：只在未被本地重定义遮蔽的
     读上保守拒绝）。
4. 谓词守卫：`T` 臂操作使用 `cmp` 结果的**偶**谓词 `p`，`F` 臂操作使用其
   **互补奇**谓词 `p+1`（由 cmp 对写保证恰一真）；`H` 原有产生该对的
   `cmp` 保留，分支指令删除。
5. **失败即保守不转换**：任何条件不满足都保持原分支，不改变 GPR 写入。
6. 被丢弃 LI 在目标块间的可见性、CFG 边/前驱后继更新均显式处理；无指令
   调度/移动其他操作、无 GPR 重命名、无 RA 改动。

**关于标准 `MachineIfConversion`**：评估了 `llvm/lib/CodeGen/IfConversion.cpp`
（§3.1 exploration），但 NWISA 的条件分支是“融合比较+分支”的历史伪操作
（`P_BR_COND` 携带 `lhs/rhs/cond/size`，不是单一谓词条件），且 `cmp` 原子写
互补对、无 PR spill/RA 建模；通用 `IfConversion` 的
`isProfitableToIfCvt/PredicateInstruction/SubsumesPredicate` 钩子假设单谓词
条件与可改写为 predicated opcode 的指令，适配反而需要引入 PR 虚拟寄存器/
分支重构，风险与改动面更大。故采用**目标局部 post-RA pass**，以白名单与
小阈值保证保守性（与 exploration §3.3 第 5 条「baseline 可完全关闭，
post-RA 先例」一致）。

### 1.3 依赖与打包适配（bundler 扩展）

`NWISAPostRABundler.cpp` 扩展：

- `isKnownBundleable` 加入全部新 opcode（`CMP_*`、`SEL_D`、`G*`、`P*`、
  `JMP_PRED` 等）；未知 opcode 仍保守按 barrier 单独 bundle。
- `isCFOpcode` 加入 `JMP_PRED`（每 bundle ≤1 CF、末 group、调用后关闭）；
  `isCFOpcode` 仍含 `CALL/RET/JMP/JMP_P2/P_BR_COND`。
- **谓词对子寄存器展开**：`analyzeMI` 对每个物理寄存器操作数除自身外遍历
  `MCSubRegIterator` 加入 `Reads/Writes`。`CMP_*` 目标 `P2_P3` 的写因此同时
  记入 `p2,p3`；guard/`sel`/`JMP_PRED` 读 `p2` 与写集相交 → 触发
  same-group RAW，被迫跨 `;;`；`cmp` 对写与单谓词写（如 `pnot p3`）相交 →
  WAW 拆组。守卫写仍计架构写。
- **容量需求**：guard byte 计入 `AuxBytes=1`（`(pq)` 由 X 辅助字节承载，
  与 B1 的 `JMP_P2`/`SEL_FIXED` 一致）；`SEL_D` aux=1；`JMP_PRED` aux=1 +
  分支目标 32-bit literal 1 槽；guarded-immediate 操作数按既有
  `immLiteralKey` 计 literal（SIMM 域 0 槽，signed32 1 槽，64-bit 2 槽）。
- 保留旧固定 p2 展开路径作兼容回退（predalloc 正常运行时不会触发）。

### 1.4 编译管线与开关

- `-nwisa-ifcvt`（`cl::opt<bool>`，默认 `true`）：`llc ... -nwisa-ifcvt=false`
  或 clang `-mllvm -nwisa-ifcvt=false` 关闭阶段 2（阶段 1 仍运行，保证输出
  恒为真实 *cmp/sel/分支* 指令）；与既有 `-nwisa-bundle=false` 正交。
- 未改 pass 排序/调度器；仅 `addPreEmitPass()` 在 bundler 前插入新 pass。
- 为支持 `-O1` 端到端验证，`NWISAInstrInfo.td` 的 `RET` 增加隐含读
  `Uses=[R31,R1]`（ABI §4.2 返回寄存器约定；见 §6 偏差/说明）。

---

## 2. 冻结规范逐条映射（§12 为核心）

| 冻结规范 | 实现/强制方式 | 证据 |
|---|---|---|
| §12.1 32 PR `p0–p31`，`p0` 恒真只读 | `PredRegs` 32 PR；`P0 isConstant=true` + `getReservedRegs` 保留；`PredNoP0` 排除写目标；assembler checker `PRED_DST` 单目标 p1..p31、`p0` 报 `E_PRED_ILLEGAL_DEST`；SRM `_read_pred_str` 对 p0 恒返回 1；allocator 从未写 p0 | 负向检查 `cmp.lt.d p0`、`pnot p0,p1` → `E_PRED_ILLEGAL_DEST`；MIR 测试 `(p0) add.d`、`sel.d ..., p0, ...` |
| §12.1 `cmp.<cond>.<sz>` 写互补对；`pd` 偶编号 p2..p30（15 对） | 20 条 `CMP_*` TableGen 指令目标 `PredPair`（仅 15 个偶/奇超寄存器）；`sub_pred_even/odd`；assembler checker `pair` 校验偶 p2..p30，写集展开为 `pd,pd+1`；SRM `_write_pred_pair`；bundler 由超寄存器展开为两个成员 | 负向 `cmp.lt.d p3` → `E_PRED_ILLEGAL_DEST`；b2_12 输出覆盖 p2..p30 全部 15 基址；MIR 测试验证 p2/p3、p10/p11、p30/p31 互补 |
| §12.1 guard `(pq)` 假 = 不写回/无异常/无副作用 | `G*` opcode 仅存在于白名单；SRM 执行前读 guard，假则 `continue`（不写状态、不产生 detail/mem/exception）；ifcvt 仅转换无异常/无副作用的纯 ALU/move，故假臂不执行即等价；`sel` 无守卫变体 | MIR 测试 `(p2) add.d ...`（假）不改 r1、`(p9) mov ...`（假）不写、`(p31) add`（假）不写；ifcvt 两向取值正确 |
| §12.1 白名单 = 整数 ALU（add/sub/and/or/xor/not/sll/srl/sra）+ move；mem/cmp/sel/mul/div/系统不可守卫 | TableGen 只为白名单生成 guarded 变体；无 guarded `LD/ST/CMP/SEL/MUL/DIV/...`；`GUARD_WHITELIST` checker + parser guard 前缀规则；ifcvt `planArm` 硬拒绝任何非白名单 op（访存/调用/大臂保持分支） | 负向：guard on div/sel/ld/cmp 均 `E_GUARD_NOT_ALLOWED`；b2_09（访存臂）、b2_10（调用臂）、b2_11（大臂）均保留条件分支 |
| §12.1 guard 假时 `call` 不写链接寄存器（控制流 guard 独立机制） | `(pq) jmp` 与 `JMP_PRED` 支持谓词分支；平铺 `(pq) call` 在组装器/模拟器由既有 checker/SRM guard 处理（B2 不选择 call 守卫）；ifcvt 不谓词化 call | b2_10 call 臂保持分支；B0/B1 calls 回归通过 |
| §12.1(d) 守卫写仍计架构写（RAW/WAW 不豁免，静态判定） | checker `_collect_accesses` 对 `PRED_REG` guard 仅加读、对目标加写；bundler `analyzeMI` 对 def 独立收集（与 guard 无关），guard 操作数作为 use 收集 | 负向：同 group `cmp p2` + `(p2) add` → `E_DEP_RAW_SAME_GROUP`；ifcvt 输出中两臂同写 r1 被拆 `;;`（assembled checker 二次验证）；同 group guard 先于 cmp 的 WAR 合法 |
| §12.1 谓词 WAW：对展开后判定，cmp 与谓词逻辑重叠写同 group 非法 | checker 展开 `pair` 写；bundler 子寄存器展开；assembler negative + SRM 运行时 checker | 负向：同 group `cmp p2` + `pnot p3, p4` → `E_DEP_WAW_SAME_GROUP`；`cmp` 与另一 `cmp` 偶对无重叠（见 §5 反馈） |
| §12.1 谓词逻辑 `pand/por/pxor/pnot/pmov` 单目标，写 p0 非法 | TableGen `PAND/POR/PXOR/PNOT/PMOV` 目标 `PredNoP0`；AsmPrinter 打印；assembler/SRM 支持；MIR 测试执行全部 5 条并校验 PR 位 | b2_14 `pred_forms` direct/bundled 输出，expected 2253 一致；负向 `pnot p0` |
| §12.1 `sel.d rd, pq, ra, rb` 4 操作数、无 guard、`.d` only | `SEL_D` TableGen；AsmPrinter；ISel `SELECT_CC` → `P_CMP_SEL` → predalloc `cmp + SEL_D`；checker 拒 guarded sel | b2_01/02（clang C，10 条件 i64 signed/unsigned）、b2_03（IR：`cmp.lt.d`/`cmp.gtu.d`/`cmp.lt.w`/`cmp.gtu.w` + `sel.d`）、负向 guarded sel |
| §12.1 carry `add.c/adc/sub.c/sbc`（谓词载体、64-bit only） | B2 未生成/未扩展这些操作（B0/G6 范围之外）；TableGen 尚无 carry 指令（既有 B0 gap G6 不变） | 回归中无 carry 用例；报告 §4 说明未纳入 |
| §12 谓词初值复位 0（p0=1）、异常/上下文随 GPR 保存 | SRM `ArchState` 既有实现（B0 基线）；B2 未改模拟器 | B0/B1/B2 全部执行无异常偏差 |
| §3.2(c) R6 同 group RAW/WAW（谓词一视同仁） | bundler `sameGroupLegal` 扩展 pair 子寄存器；predalloc/ifcvt 生成顺序经过 checker；输出 `.s` 全部过 assembler checker | b2 all outputs assembled ok；negative RAW/WAW；B1 `s06_pred_select` 等回归通过 |
| §3.2(c) WAR 合法、自读写合法 | bundler 只比较 prior writes；checker 既有规则 | 负向 WAR legal 通过；`b2_02` 等自更新链通过 |
| §3.2(c1) r0 写不计架构写；多目标按全部目标展开 | bundler/checker 既有 r0 跳过 + pair 展开扩展 | 回归通过；MIR 测试使用 `r0` 源/目标 |
| §16.1-1 每 bundle ≤1 CF 且末 group | bundler 既有 CF 规则扩展到 `JMP_PRED`；ifcvt 输出 `JMP Join`/`RET` 作为末操作；assembler checker 复核 | 所有输出无 `E_CF_PLACEMENT` |
| §16.1-7 control-flow guard 可见性（同 group RAW 非法、WAR 合法、前置活跃谓词可读） | `JMP_PRED` 读谓词作为 use 参与 bundler same-group；predalloc 保证 cmp 与分支分离（RAW 拆 `;;`）；bundle 入口活跃谓词读取合法 | b2_05 等输出 `cmp` 与 `(p) jmp`/guarded op 不同 group；assembled ok |
| §16.3 操作数来源通则（ALU/cmp/sel/move 源可为 GPR/小立即数/literal） | guarded immediate 形式打印 `(p) add.d rd, ra, imm`，汇编器接受 IMM；bundler 计入 literal；SRM `eval_alu` 读取 IMM | b2_13 1e9/-2e9 经 guarded add/literal 执行正确；MIR 测试 guarded imm |
| §16.4 `cmp` 条件语义（eq/ne 位相等、lt/le/gt/ge 有符号、ltu/.. 无符号、`.w` 低 32 位解释） | 既有 ISel cond 映射 + 新增 CMP opcode 对应；SRM `eval_cmp` 冻结实现；B2 select 用例覆盖 signed/unsigned `.w/.d` | b2_01/02/03/12 预期值全部匹配 |
| §11 内存序/异常 | B2 不谓词化任何访存；非转换分支保持原内存操作程序序；SRM 无异常 | b2_09 栈访存用例 expected 正确；全 battery 无 exception |
| ABI §3.2 PR 全易失、不保存/恢复；pair 域；无 PR spill | 编译不跨调用保谓词；无 PR spill 路径；`PredRegs/PredPair` 建模 pair 域；ifcvt 仅短生命周期局部谓词 | 回归 b0/b1（含调用/递归）通过；无 PR spill 生成 |

---

## 3. 验证证据

### 3.1 构建与命令（命令 + 退出码）

```bash
cd /home/yanlu/nwisa-llvm
ninja -C build -j 32 llc clang            # exit 0
cd llvm/lib/Target/NWISA/b0-tests
python3 run_b0.py                         # exit 0；B0 validation: 14/14 passed
cd ../b1-tests
python3 run_b1.py                         # exit 0；B1 validation: 22/22 passed
cd ../b2-tests
python3 run_b2.py                         # exit 0；B2 validation: 14/14 passed
```

### 3.2 B2 battery 逐项结果（packed 模式统计；四种模式结果一致）

`ops(on/off)` = 编译器输出静态操作数（ifcvt on vs off）；`br(on/off)` =
静态条件分支数（`(pN) jmp`）；`guarded`/`sel` 为 ifcvt on 输出计数。
每项均通过 assembler parser+checker（无 error）、SRM 执行无 exception、
预期 r1 命中、且四模式（bundle×ifcvt）ABI 可观察状态一致。

| 用例 | 类别/覆盖 | ops on/off | cond-br on/off | guarded | sel | 结果 |
|---|---|---:|---:|---:|---:|---|
| b2_01_select_signed_d | C `-O0`，i64 signed 10 条件 `?:` → cmp+sel | 101/101 | 0/0 | 0 | 10 | PASS |
| b2_02_select_unsigned_d | C `-O0`，i64 unsigned 比较 → cmp+sel | 84/84 | 0/0 | 0 | 8 | PASS |
| b2_03_select_kinds_ir | IR `-O1`，i64/i32 signed/unsigned select → `cmp.{lt,gtu}.{d,w}` + `sel.d` | 22/22 | 0/0 | 0 | 4 | PASS |
| b2_05_if_then_else | IR diamond `a<b ? a+11 : b-7`（两向运行） | 4/8 | 0/1 | 2 | 0 | PASS |
| b2_06_if_triangle | IR triangle（仅 then 写，false 保留输入；两向运行） | 4/5 | 0/1 | 1 | 0 | PASS |
| b2_07_if_nested | IR 嵌套小菱形（内层转换，外层保留分支；3 组输入） | 9/13 | 1/2 | 2 | 0 | PASS |
| b2_08_if_seq_join | IR 顺序两 diamond（保留 join CFG；4 组输入） | 9/15 | 0/2 | 4 | 0 | PASS |
| b2_09_nonconv_memory | IR 臂含 alloca/store/load → 拒绝转换、保持分支 | 11/11 | 1/1 | 0 | 0 | PASS |
| b2_10_nonconv_call | IR 臂含 call（callee 另函数）→ 拒绝转换、保持分支 | 15/15 | 1/1 | 0 | 0 | PASS |
| b2_11_nonconv_large | IR 臂 5 个非折叠 ALU 操作（>4 阈值）→ 拒绝转换、保持分支 | 10/10 | 1/1 | 0 | 0 | PASS |
| b2_12_pred_pressure | C `-O0`，18 个 select / 18 个 cmp，验证 15 对全用 + 回绕 | 177/177 | 0/0 | 0 | 18 | PASS |
| b2_13_if_guard_imm64 | IR ifcvt + 大立即数（1e9 / −2e9 literals） | 4/8 | 0/1 | 2 | 0 | PASS |
| b2_14_pred_forms | 定向 MIR：全部 TableGen 谓词形式/守卫/对写/谓词逻辑/p0/p1/p30/p31，direct 与 bundled 两模式 | — | — | — | — | PASS |
| negative_spec_checks | 10 条冻结 §12 负向/合法规则（见下） | — | — | — | — | PASS |

**聚合（12 个 C/IR 用例 packed 编译器 `.s`）**：
- 静态操作：ifcvt on **450** / off **469**（−19）；
- 条件分支：on **4** / off **10** → **转换 6 个条件分支**
  （b2_05 1 + b2_06 1 + b2_07 内层 1 + b2_08 2 + b2_13 1）；
- guarded 操作 11 条；`sel.d` 40 条；
- 非转换用例（memory/call/large）条件分支 on/off 均为 1/1，未被误转换。
- 嵌套 b2_07：外层分支保留（on 1），内层被转换（off 2 → on 1）；嵌套完整
  双层谓词化未做（见 §4/§5）。

**MIR 定向用例 `b2_14_pred_forms`**（手写 `.mir`，经
`llc -start-before=nwisa-asm-printer`（direct）与
`-start-before=nwisa-postra-bundler`（bundled）两路打印 → 项目汇编器 →
SRM）验证：
- `cmp` 对写及互补：`cmp.lt.d p2`（false → p2=0,p3=1）、`cmp.eq.d p10`
  （true → p10=1,p11=0）、`cmp.lt.d p30` 边界对（p30/p31）；
- 全部 guarded 白名单操作类别（按其支持的寄存器/立即数形式分别覆盖）：`(p) add.d`（假不写回）、
  `(p) add.d rd,ra,-3`、`(p) sub.d`、`(p) and.d`、`(p) or.d`、`(p) xor.d`、
  `(p) not.d`、`(p) sll/srl/sra.d`、`(p) mov rd,ra`、`(p) mov rd,imm`
  （假 guard 不写）；
- 谓词逻辑 `pnot/pmov/pand/por/pxor` 全部 5 条，结果 PR 位校验；
- `sel.d`（p2/p6/p10/p11/p0）；`p1` 单目标写；`(p0)` 恒真 guard；
- 最终 r1 = 2253（direct 与 bundled 一致），PR 位图符合预期，无异常。
- bundled 输出还验证新指令进入 bundler 分组/依赖/容量路径（含谓词逻辑
  指令的 RAW/WAW 分离）且仍被 checker 接受。

**负向/规则检查（`assemble_text` 结果）**：

| 检查 | 期望/实际错误码 |
|---|---|
| `(p2) div.d r1,r2,r3`（guard 非白名单） | `E_GUARD_NOT_ALLOWED` |
| `(p2) sel.d r1,p3,r2,r3`（guard sel 排除） | `E_GUARD_NOT_ALLOWED` |
| `(p2) ld.d r1,[r2+0]`（guard 访存排除） | `E_GUARD_NOT_ALLOWED` |
| `(p2) cmp.lt.d p4,r1,r2`（guard cmp 排除） | `E_GUARD_NOT_ALLOWED` |
| `cmp.lt.d p3,...`（奇编号 pair 目标） | `E_PRED_ILLEGAL_DEST` |
| `cmp.lt.d p0,...`（p0 目标） | `E_PRED_ILLEGAL_DEST` |
| `pnot p0,p1`（谓词逻辑写 p0） | `E_PRED_ILLEGAL_DEST` |
| 同 group `cmp.lt.d p2` + `(p2) add.d`（R6 RAW） | `E_DEP_RAW_SAME_GROUP` |
| 同 group `cmp.lt.d p2` + `pnot p3,p4`（对展开 WAW） | `E_DEP_WAW_SAME_GROUP` |
| 同 group `(p2) add.d` 先于 `cmp.lt.d p2`（WAR 合法） | **OK**（无错误） |

**差分门细节**：每个 C/IR 用例以
`(bundle on/off) × (ifcvt on/off)` 四模式编译，均经 assembler 单文件检查
（`res["ok"]`）、wrapper 后 SRM 执行（`emit_detail=True`），逐 run 校验
r1 预期；同时将四模式最终架构状态规范化后比较：
- 规范化：代码地址范围 `[BASE_PC, BASE_PC+len(bundles)*stride)` 与符号表
  地址映射到 token；栈内存 8 字节字中含 PC/符号地址者也 token 化；
- 比较集合：ABI 可观察状态——`r1`、callee-saved `r17–r28 / r48–r63`、
  `fp(r29)/sp(r30)/ra(r31)`、32 PR 位、栈内存快照。
  未比较易失 scratch（`r9–r16,r32–r47` 等）在 ifcvt 前后的值：LI 折叠会让
  这些死亡临时寄存器不再写入，属合法优化差异（程序结果与 ABI 可观察状态
  全四模式一致）。
- 结果：全部用例全部 run 四模式规范化状态 **逐项一致**。

**手写 `.s` 直接语义验证**：另用 `core/nwisa/asm` + SRM 对生成的
`b2_14` 输出（direct/bundled）与 ifcvt 输出直接执行校验；无错误。

### 3.3 回归（未破既有 battery）

- `b0-tests/run_b0.py`：14/14 PASS（exit 0），与 B0 报告一致。
- `b1-tests/run_b1.py`：22/22 PASS（exit 0）；打包统计聚合从 B1 的
  1884 ops/287 bundles 变为 1885 ops/287 bundles（t06_pointers +1 op，来自
  `RET` 增补隐含 `r1` use 导致的拷贝保留；bundle 数/平均 6.56→6.57、
  multi-op 98.4% 不变），独立 Python 参考分区器预测仍逐项一致。
- B1 的 `s06_pred_select` 等 select/分支用例在 predalloc 轮转 pair 分配下
  仍全部通过 checker 执行与 packed/unpacked 差分。

---

## 4. 启发式、阈值与理由

| 规则 | 取值/行为 | 理由 |
|---|---|---|
| 谓词对分配 | 15 对 p2..p30 round-robin（每函数重置） | 无 PR spill/RA 虚拟谓词路径；consumer 紧邻 cmp，pair 立即死亡，轮转无活区间重叠且覆盖全部合法对 |
| if-conversion 只处理纯整数 ALU/move | `add/sub/and/or/xor/not/sll/srl/sra`、`MOV/COPY`、纯 `LI` | 冻结 §12.1 白名单；这些操作无异常/无内存副作用，假守卫语义直接等于“不执行” |
| 禁止内存/调用/mul-div/sel/cmp/系统/barrier | 臂内出现任一即拒绝整次转换 | 访存明确被 §12.1 排除；call/trap/异常/多结果不满足“假 guard 无副作用”；`cmp` 非可守卫，嵌套外层因此保守 |
| 臂阈值 | 非 debug 指令 ≤8（含 LI），实际 ALU/move ≤4 | 规则 10：选择性谓词化、非默认全谓词化；小臂才可能收益，避免大区域膨胀/寄存器压力；超阈值保持分支可被预测 |
| 臂控制流形状 | 普通 diamond（双单前驱+共同 Join）、尾复制 RET 菱形、单臂 fall-through 并入另一臂 | 覆盖 `-O1` 默认 taildup 与保留 join CFG 两种常见形态；均保证 guards 覆盖全部路径、删除的臂不再有别的入口 |
| LI 折叠 | 折入 guarded ALU/move 立即数形式；仅当臂内使用可安全替换且臂末端未被跨块读取 | 白名单不含 `li`；折叠后无需额外写寄存器，避免假路径污染；大立即数按 §16.3 literal 处理 |
| 嵌套 | 只转换最内层叶子；外层含内层 `cmp`/分支保持 branchy | 外层 guard 需要 AND 组合谓词（`pand`）并把内层 `cmp` 提升为无条件（会改变谓词架构写）；保守不做，保证语义与可验证性 |
| 开关 | `-nwisa-ifcvt` 默认 on；`-nwisa-ifcvt=false` 仅关阶段 2 | 满足差分验证需求；阶段 1 恒开保证指令形式一致 |

**已知性能/度量说明（不构成性能基准承诺）**：
- 本 battery 仅验证正确性/选择性/可执行性；未做性能测量，不声称 speedup；
- 转换的 6 个分支均来自小臂定向用例；静态操作净减 19 条；guarded 操作
  不减少动态写回次数（假路径仍占操作槽/执行），收益依赖硬件谓词合并与
  分支预测权衡——符合规范规则 10 的“有赢有亏、选择性使用”，故默认仅
  小臂转换且可一键关闭。

---

## 5. 冻结规范反馈（如实登记）

1. **§12.1 谓词 WAW 示例 `pd1+1 == pd2` 在偶目标域下不可能**：
   冻结规定所有 `cmp` 目标 `pd` 必须为偶编号 `p2,p4,…,p30`（`p0` 只读），
   因此任何 `pd1+1` 为奇数，不可能等于另一个合法偶 `pd2`。两个 `cmp` 的
   互补对在 15 对域内两两不相交；**实际会发生的对重叠 WAW 只可能是 `cmp`
   展开对与单目标谓词写（`pnot/pmov/pand/...` 或未来 carry `cout`）撞到同一
   成员**。我们仍按“先展开对再查重”实现（bundler/checker 均已展开），并
   用 `cmp p2 + pnot p3` 验证了该 WAW。wording 的示例在 v0.4.3 下无解，
   建议后续修订时改为与该单目标写重叠的例子。
2. **“false guard 无异常”的定向用例受白名单约束不可构造（非矛盾）**：
   §12.1 白名单排除 `div/rem`，且 §16.2-3 冻结 `div/rem` 除零为不异常结果
   （商 -1/全 1，余=被除数）；白名单内 ALU/move 本身均无异常语义。因此
   “假守卫抑制除零异常”在 NWISA 冻结语义下无对应操作可测；我们改为：
   (a) 负向验证 guard 施加在 `div`/`sel`/`ld`/`cmp` 被 checker 以
   `E_GUARD_NOT_ALLOWED` 拒绝；(b) 正向验证假 guard 对 ALU/move 严格不写回
   （MIR 定向用例与 ifcvt 两向取值）。如实登记，不静默改变范围。
3. **`sel` 仅 `.d` 与“select `.w`”措辞**：§16.4 冻结 `sel.d` 仅 .d（值选择
   恒 64-bit），比较可用 `.w`/`.d`。B2 按此解释：`.w` select lowering =
   `cmp.<cond>.w` + `sel.d`（b2_03 验证），与规范一致。
4. **`RET` / r1 的建模张力（deviation，非规范矛盾）**：ABI §4.2 规定返回值
   在 r1（软件约定），架构 `ret` 语义只是 `jmp r31`，并不读 r1。`-O1`
   greedy RA + 死指令消除下，表意 `$r1 = COPY phi` 被删导致返回值留在临时
   寄存器（B0 仅在 `-O0` 验证未暴露此问题）。本 lane 在 TableGen 给 `RET`
   加 `Uses=[R31,R1]`（目标局部、仅影响 MIR 活跃性与 bundler 保守依赖，
   不改变打印/架构语义）；代价是 `ret` 前写 r1 的操作与 `ret` 被保守分到
   不同 group（b1 t06 +1 op 的来源）。这是使 `-O1` if-conversion 验证可行
   的必要目标局部修正，回归 b0/b1 全过。
5. **`-O1` tail duplication 与 join 形状**：默认 `-O1` 管线在
   `early-tailduplication`/placement 会把公共 join 尾部复制进两臂
   （diamond 变成双臂 `RET` 或单臂 fall-through 并入另一臂）。本 pass 已
   原生支持这些形态（RET 菱形/单臂并入）；b2_08 为定向覆盖公共 join 路径，
   harness 对该用例显式关闭 taildup/branch-fold（`KEEPJOIN` 标志）。这不影响
   普通 `-O1` 路径（b2_05/06/07/13 均默认 `-O1` 自动转换）。
6. **嵌套完全 if-conversion 的语义/建模限制**：外层臂含内层 `cmp`+分支，
   若要把内层也纳入外层谓词需要将内层 `cmp` 条件化（`cmp` 不可守卫，规范
   §12.1）或提升为无条件执行（改变谓词架构写），并用 `pand` 组合两 guard。
   本 lane 按“白名单只含数据写回 ALU/move；无条件 `cmp` 不在可转换臂内”保守
   只转换内层，外层保持分支；b2_07 验证值正确与 `ops/br` 变化。若未来要
   全嵌套，需要明确谓词提升/组合的语义与代价模型（预计在规范层无需改，
   属编译器策略扩展）。
7. **PR 无 spill / 不交给 LLVM RA 的结构性事实**（L1/ABI 既有结论，再确认）：
   `cmp` 原子对写 + 无 GPR↔PR 任意 move + 无谓词 load/store，使 LLVM 通用
   RA/spill 框架无法安全表达单谓词恢复（会覆写互补成员）。本 lane 保持
   `PredRegs/PredPair` 仅作合法域/别名建模（`isAllocatable=0`），由目标局部
   round-robin 物理 pair 分配器承担实际分配；这与 ABI §3.2/§11 建议一致，
   非规范矛盾。
8. **工具链摩擦（非语义）**：
   - `core/nwisa/asm` checker 把 `li` 排除在 guard whitelist 外（`li` 是伪
     操作，白名单为 `mov`），因此编译器折叠常量时使用 guarded
     `add/or.d` 立即数形式或 `(p) mov rd,imm`（parser 展开为 guarded `or`），
     汇编器接受且 SRM 语义一致；若未来希望直接打印 `(p) li`，需在
     `nwisa_spec.py` 白名单/伪操作规则中同步。
   - `AsmPrinter` 打印的 `(p) mov rd, imm` 依赖 parser 对 `mov` 的伪展开保留
     guard；b2_14 已验证。
   - `llc -filetype=mir` 不可用，但 `-stop-after=...` / 手写 `.mir` +
     `-start-before=nwisa-asm-printer|nwisa-postra-bundler` 可用于直接验证
     TableGen/AsmPrinter 形式（本 lane 用后者做 b2_14）。
9. **未发现 SRM 与 §12 语义冲突**：已核对 `core/nwisa/sim/simulator.py` 的
   guard 假 `continue`、`_write_pred_pair` 原子互补对写、`execute.py` 的
   `eval_cmp`/`eval_alu`/`sel`/谓词逻辑；b2 定向/差分执行一致。未触发 STOP。

---

## 6. 偏差与范围边界

1. **未实现标准 `MachineIfConversion` 钩子方案**，采用目标局部 post-RA
   pass（理由见 §1.2/§5-6）；`-nwisa-ifcvt=false` 提供等价差分关闭能力。
2. **PR 不由 LLVM RA 分配虚拟谓词寄存器**；由 predalloc round-robin 物理
   pair 分配（理由见 §1.2/§5-7）。未实现 PR spill/reload。
3. **新建 target-local pass 与指令形式**：`NWISAIfConversion.cpp`、
   guarded opcode / CMP 20 op / SEL_D / P* / JMP_PRED；未改共享 LLVM/clang
   文件（见 §7 清单）。
4. **新增 `RET Uses=[R31,R1]`**（见 §5-4）：目标局部建模修正，用于 `-O1`
   返回值链活性；打印仍为 `ret`；b0/b1 回归通过（b1 t06 +1 op）。
5. **nested 只转换最内层**（见 §4/§5-6）；不谓词化 `mem/call/mul/div/sel/cmp/
   carry`；`sel`/分支/谓词逻辑不由 ifcvt 生成 guarded 形式。
6. **未做 carry（`add.c/adc/sub.c/sbc`）谓词化/生成**：B2 范围未要求；B0
   G6 缺口保持；谓词基础设施可容纳 `PredNoP0` 单目标 cout（若后续实现）。
7. **未做 `@n`、调度/RA、D-slot/编码器、访存谓词化**（按约束）。
8. **测试 flags**：b2_08 为覆盖公共 join 路径显式关闭 taildup；b2_05/06/07/13
   等使用默认 `-O1`（自动触发 RET/并入路径）。MIR 用例经
   `-start-before=...` 直走 AsmPrinter/bundler。
9. **差分状态范围**：四个模式比较 ABI 可观察状态（r1、callee-saved/fp/sp/ra、
   PR、栈内存，代码/符号地址 token 化）；不比较死亡易失 scratch（LI 折叠
   导致其值可合法不同）。程序结果与预期值逐 run 精确校验。
10. **b2_04 编号空缺**：battery 用例编号 01..13 中 04 未单独建文件（select
    变体合并进 b2_03/b2_01/02），不影响覆盖矩阵（实际 12 个程序 + MIR +
    负向检查）。

---

## 7. 共享 LLVM/clang 文件改动清单

**零。** `git status` 仅显示 `llvm/lib/Target/NWISA/` 内文件改动/新增；
未改 `llvm/CMakeLists.txt`、Triple/TargetParser、clang TargetInfo 等任何
共享文件（B0 时的 7 个注册点保持不变）。

`m68k-c910` 仅新增本报告：
`doc/arch/nwisa/llvm-b2-report.md`。

---

## 8. 文件清单

**`nwisa-llvm`（提交 `e53eb08fa`、`1a2c353cd`）**

修改：
- `llvm/lib/Target/NWISA/CMakeLists.txt`（加入 `NWISAIfConversion.cpp`）
- `llvm/lib/Target/NWISA/NWISA.h`（新 pass 创建/初始化声明）
- `llvm/lib/Target/NWISA/NWISATargetMachine.cpp`（注册 pass；`addPreEmitPass`
  顺序：ifcvt → bundler）
- `llvm/lib/Target/NWISA/NWISARegisterInfo.td`（`PredNoP0`、15 个 pair 超寄存器
  `P2_P3..P30_P31` + `sub_pred_even/odd` + `PredPair`）
- `llvm/lib/Target/NWISA/NWISAInstrInfo.td`（`CMP_*` ×20、`SEL_D`、guard 白名单
  ALU/move ×寄存器/立即数、`PAND/POR/PXOR/PNOT/PMOV`、`JMP_PRED`、`RET`
  隐含 `R1` use）
- `llvm/lib/Target/NWISA/NWISAAsmPrinter.cpp`（打印全部新指令/guard 形式）
- `llvm/lib/Target/NWISA/NWISAPostRABundler.cpp`（新 opcode 白名单、CF 识别、
  pair 子寄存器展开、guard aux/literal 容量需求）

新增：
- `llvm/lib/Target/NWISA/NWISAIfConversion.cpp`（谓词 pair 分配 + 保守
  if-conversion）
- `llvm/lib/Target/NWISA/b2-tests/run_b2.py`
- `llvm/lib/Target/NWISA/b2-tests/.gitignore`
- `llvm/lib/Target/NWISA/b2-tests/cases/b2_01_select_signed_d.c`
- `.../b2_02_select_unsigned_d.c`
- `.../b2_03_select_kinds.ll`
- `.../b2_05_if_then_else.ll`
- `.../b2_06_if_triangle.ll`
- `.../b2_07_if_nested.ll`
- `.../b2_08_if_seq_join.ll`
- `.../b2_09_nonconv_memory.ll`
- `.../b2_10_nonconv_call.ll`
- `.../b2_11_nonconv_large.ll`
- `.../b2_12_pred_pressure.c`
- `.../b2_13_if_guard_imm64.ll`
- `.../b2_14_pred_forms.mir`

**`m68k-c910`**
- 新增：`doc/arch/nwisa/llvm-b2-report.md`（本报告）。

---

## 9. 复现命令（最小序列）

```bash
cd /home/yanlu/nwisa-llvm
ninja -C build -j 32 llc clang                         # exit 0
cd llvm/lib/Target/NWISA/b0-tests && python3 run_b0.py # exit 0; 14/14 PASS
cd ../b1-tests && python3 run_b1.py                    # exit 0; 22/22 PASS
cd ../b2-tests && python3 run_b2.py                    # exit 0; 14/14 PASS
```

单独观察 if-conversion on/off 与打包统计：
```bash
cd /home/yanlu/nwisa-llvm
# default: if-conversion on + bundled
build/bin/llc -mtriple=nwisa -O1 -filetype=asm \
  llvm/lib/Target/NWISA/b2-tests/cases/b2_05_if_then_else.ll -o /tmp/b2_on.s
# if-conversion off
build/bin/llc -mtriple=nwisa -O1 -nwisa-ifcvt=false -filetype=asm \
  llvm/lib/Target/NWISA/b2-tests/cases/b2_05_if_then_else.ll -o /tmp/b2_off.s
# 同时关闭打包
build/bin/llc -mtriple=nwisa -O1 -nwisa-bundle=false -nwisa-ifcvt=false \
  -filetype=asm llvm/lib/Target/NWISA/b2-tests/cases/b2_05_if_then_else.ll \
  -o /tmp/b2_off_unpacked.s
```
