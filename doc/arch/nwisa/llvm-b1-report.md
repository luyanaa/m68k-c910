# NWISA LLVM B1 报告：post-RA 打包器（post-RA bundler）与容量感知构造

> 状态：**B1 完成**，2026-12-31。
> 输入：`doc/arch/nwisa/llvm-exploration.md`（§2.2/§2.3 bundler 架构建议）、
> `doc/arch/nwisa.md` v0.4.3（§3/§11/§14/§16 语义冻结）、
> `doc/arch/nwisa/encoding-v1-design.md`（v1.0 编码冻结候选 CAPACITY / 16 格式目录）、
> `core/nwisa/spec/catalog_draft.py`、`core/nwisa/asm/`（parser/checker）、
> `core/nwisa/sim/`（SRM 执行语义）、`doc/arch/nwisa/llvm-b0-report.md`。
> 实现提交：`nwisa-llvm` **`7e061361c`**（bundler 实现）+ **`0b12f6eba`**
> （B1 验证 battery），基于 B0 commit `bd55cec68`。
> 范围：B1.1 post-RA bundler；B1.2 验证 battery 扩展（差分 + stress + 打包统计）；
> B1.3 密度分析；B1.4 `@n` **明确不做**（见 §5 注记）。无调度器改动、无指令重排。

---

## 0. 结论摘要

- **post-RA bundler 已实现**：位于 `addPreEmitPass`（Hexagon packetizer 位置），
  在物理寄存器 MIR 上把相邻指令打成真实多操作 `.bundle`/`;;` group 结构。
  默认开启；`-mllvm -nwisa-bundle=false`（llc 直接 `-nwisa-bundle=false`）
  可产生未打包输出，用于差分验证。
- **正确性基线不回归**：B0 battery **14/14 PASS**（打包默认开启）。
- **B1 battery 22/22 PASS**：13 个 B0 C 程序 + 8 个 B1 stress C 程序 +
  1 个 llc smoke；每个程序都在 packed/unpacked 两种模式编译、经项目汇编器
  检查、SRM 执行，结果与预期一致，且 packed 与 unpacked 的规范化执行结果
  **逐项一致**（final GPR/PR/stack memory、逐操作 detail trace、memory-write
  序列、trap 序列）。
- **打包确实发生**：21 个唯一程序共 1884 ops / 287 bundles，平均 **6.56 ops/bundle**，
  **98.4%** 的 op 位于多操作 bundle，最大 13 ops/bundle（89% 的 bundle ≥3 ops）。
- **独立 oracle 交叉验证**：Python 参考分区器（读取
  `catalog_draft.FORMAT_SPECS`，独立重实现容量/依赖规则）从 unpacked 平坦指令流
  预测出的 ops-per-bundle 序列在全部 22 项上与实际 packed 输出**完全一致**；
  在固定指令序 + 保守容量模型下，本 bundler 达到最优分区。
- **只改 NWISA target 目录**：shared LLVM/clang 文件改动为 **0**；
  m68k-c910 仅新增本报告。未发现不可实现或自相矛盾的冻结语义规则，
  未触发 STOP。

---

## 1. Bundler 架构

### 1.1 位置与可控制性

- 新 pass `NWISAPostRABundler`（`MachineFunctionPass`，legacy PM），挂在
  `NWISAPassConfig::addPreEmitPass()`；实际管线位置：
  `... -patchable-function -nwisa-postra-bundler -funclet-layout -... -nwisa-asm-printer`
  （与 `llvm-exploration` §2.2 推荐及 Hexagon packetizer 一致）。
- 输入是已定序、已分配物理寄存器的 MIR（`-O0` 路径无 post-RA scheduler），
  不修改任何调度器/RA；**零指令移动**：只插入 bundle/group 边界标记，
  以及在原地把 B0 的两个固定比较伪操作展开为两个相邻的模型操作（见 §1.3）。
- 开关：`cl::opt<bool> nwisa-bundle`（默认 `true`）。关闭时不插入任何标记，
  AsmPrinter 走原 B0 单操作路径（包括伪操作的双 bundle 展开），从而同一源码
  可产出 packed/unpacked 两套 `.nwisa`。

### 1.2 标记与打印

- bundle 成形用 LLVM 标准 MIR bundle：范围 `finalizeBundle(MBB, FirstMI, LastMI)`
  插入 `TargetOpcode::BUNDLE` 头并设置 `BundledPred/Succ`；
- group 边界用新增 target 伪指令 **`NWISA::GROUP_SEP`**（无操作数、无副作用）
  放在 bundle 内部，AsmPrinter 遇到它打印 `;;`；
- AsmPrinter `runOnMachineFunction` 改为用 `instr_begin()/instr_end()` 遍历，
  遇到 BUNDLE 头打印 `.bundle`，逐个成员打印操作/`;;`，遇到 bundle 尾打印 `.end`；
  非 bundle 指令走原单操作 bundle 路径。标签仍按 MBB 输出在 bundle 之前，
  **bundle 不跨 MBB**（解析器要求标签只能挂在 `.bundle` 外部）。
- 新增四个表驱动模型操作（target-local TableGen）：
  - `CMP_FIXED`（lhs/rhs/cond/size，隐式 `Defs=[P2,P3]`）
  - `SEL_FIXED`（rd/tval/fval，隐式 `Uses=[P2]`）
  - `JMP_P2`（target，隐式 `Uses=[P2]`，`isBranch/isTerminator`）
  - `GROUP_SEP`
  这些伪指令不改变外部文本语法：打印仍为 `cmp.<cond>.<sz> p2, ...`、
  `sel.d rd, p2, ...`、`(p2) jmp label`，输出与 B0 AsmPrinter 展开文本相同。

### 1.3 伪操作展开（B0 的固定 p2 序列）

B0 用单个 MI `P_CMP_SEL` / `P_BR_COND` 表示 `cmp p2` + `sel`/`(p2) jmp`，
AsmPrinter 之前一次性展开为两个独立单操作 bundle。打包时必须在分组前看到
两个真实操作的寄存器访问，因此 bundler 在遍历 MBB 时原地展开：

- `P_CMP_SEL rd, lhs, rhs, tval, fval, cond, size`
  → `CMP_FIXED(lhs, rhs, cond, size)` + `SEL_FIXED(rd, tval, fval)`；
- `P_BR_COND target, lhs, rhs, cond, size`
  → `CMP_FIXED(lhs, rhs, cond, size)` + `JMP_P2(target)`。

因为 `CMP_FIXED` 写 p2/p3、`SEL_FIXED`/`JMP_P2` 读 p2，同 group RAW 规则会
把 cmp 与消费者放进同一 bundle 的不同 group（`;;` 跨 group 有序可见），
而不是必须拆成两个 bundle；`JMP_P2` 作为 CF 位于末 group 并结束 bundle。

### 1.4 分组/分 bundle 算法（`buildPlan`）

按 MBB 内顺序（不重排）贪心构造连续 bundle/group：

1. 收集本 MBB 中所有“会打印的操作”的 `OpInfo`（跳过 debug/KILL/EH_LABEL/CFI 等）。
   每个 `OpInfo` 含物理寄存器 reads/writes（显式+隐式寄存器操作数；r0 读写忽略）、
   CF/trap/barrier 分类、估计的 literal/aux 需求。
2. 若首个 op 是 CF/trap/barrier：单独成一个 bundle 并立即关闭。
3. 否则开启 bundle（当前 group = {首 op}），顺序尝试后续 op：
   - 下一个是 barrier/trap → 停止当前 bundle（该 op 下轮单独成 bundle）；
   - 下一个是 CF：
     - 若加入后容量 fit 且与当前 group 无同 group RAW/WAW → 追加到当前 group；
     - 否则若 bundle 还可加一个 group 且容量 fit → 开新 group 追加（跨 `;;`）；
     - 无论如何追加 CF 后**立即关闭 bundle**；装不下则先关闭当前 bundle，CF 下轮
       单独成 bundle；
   - 普通 op：
     - 若加入后容量不 fit → 关闭当前 bundle，下轮以该 op 开启新 bundle；
     - 容量 fit 且 `sameGroupLegal` → 加入当前 group 并更新该 group 的 prior writes；
     - 容量 fit 但同 group 冲突 → 若 groups<13 开新 group（`;;`）放该 op
       （跨 group 无寄存器依赖限制）；否则关闭当前 bundle；
4. MBB 结束即关闭最后一个 bundle。

**移动规则**：无任何指令移动/调度；仅做上述边界插入。唯一“结构性改写”是
§1.3 的原地固定展开（两个伪操作变成同序的两个相邻操作）。

---

## 2. 正确性规则实现映射（逐条对冻结语义）

| 冻结规则 | 实现方式 |
|---|---|
| §3.2(c) R6 同 group **RAW 非法**（GPR 与谓词一致） | `sameGroupLegal` 检查候选 op 的 reads 是否与当前 group 的 prior writes 相交；相交则禁止同 group（开新 group 或新 bundle）。reads/writes 取自 MI 全部寄存器操作数（含隐式 defs/uses），`r0` 跳过。`CMP_FIXED` 隐式写 p2/p3，`SEL_FIXED`/`JMP_P2` 隐式读 p2，故 cmp→消费谓词同 group 被拒绝。 |
| §3.2(c) 同 group **WAW 非法** | `sameGroupLegal` 检查候选 op 的 writes 是否与当前 group 的 prior writes 相交；相交则禁止同 group。多目标（cmp 对写 p2/p3）按全部目标展开。 |
| §3.2(c) 同 group **WAR 合法**、自读写合法 | 只维护/比较 prior writes；prior read 不阻止后续 write；候选 op 自身 reads 与 writes 不互相比较。 |
| §3.2(c1) r0 写不计架构写/不参与依赖 | 寄存器访问收集时显式跳过 `R == NWISA::R0`（读/写均跳过）。 |
| §3.2(b) 跨 group（`;;`）顺序语义 | 新 group 时清空 `GroupWrites`；跨 group 的 RAW/WAR/WAW 在 checker/SRM 中本就有序，bundler 直接允许（依赖寄存器跨 `;;` 传值）。 |
| §3.1/§3.2 `@n` temp 窗口 | **B1 不使用/不生成 `@n`**（B0 MIR 无 temp 操作数）。若未来 codegen 引入 `@n`，bundler 必须追加 temp 定义-使用/write-once/作用域依赖模型与容量检查；当前无此路径。见 §5。 |
| §16.1-1 每 bundle ≤1 CF 且必须在末 group | CF 识别：`JMP`/`JMP_P2`/`CALL`/`RET`（`JMP_P2`=`isBranch`，`CALL`=`isCall`，`RET`=`isReturn`；与 checker 的 `is_cf` 一致，**call 也计 CF**）；CF 只作为当前 bundle 的最后一个 op 加入，加入后立即 `EndBundle`；若为 group 首 op 则单独成 bundle。 |
| §16.1-1 CF/格式级非法避免 | 输出由 checker 复核，22 项 packed 输出全部通过 `E_CF_PLACEMENT` 检查。 |
| §16.1-5 `call` 写 r31 / `ret` 读 r31 | TableGen `CALL Defs=[R31]`、`RET Uses=[R31]` 在 MI 操作数中表现为隐式 def/use，参与同 group 依赖检查；`ret` 是 CF，结束 bundle。 |
| §16.1-7 guard 谓词可见性 | 当前 B0 仅 `P_BR_COND` 的 `(p2) jmp`；展开为 `JMP_P2` 隐式读 p2，同 group 写 p2 的 cmp 被 RAW 规则分离到不同 group（跨 `;;`）。 |
| §16.1-2/3 无延迟槽、跳转目标是 bundle 入口 | 不重排；不跨 MBB；每个 MBB 首 op 必为新 bundle（标签绑定 bundle 入口）；分支目标标签只在 MBB 首 bundle 上。 |
| §3.2(a3) 每 bundle ≤1 trap | `SYSCALL`/`EBREAK` 归类 trap，单独成 bundle（不在同 bundle 与其他 op 共存；比冻结规则“最多 1 个”更保守）。 |
| §11.1/§11.1.4 内存序 | 不重排任何访存。允许同 group 或多个 group 内共置 load/store：冻结规则保证同址按程序序（SRM 用 staged writes + `_mem_read` 读 staged 实现），跨址弱序无新保证；`;;` 不是内存序点。故 alias 不确定性不构成正确性 hazard（stress `s03_mem_alias` 验证 packed/unpacked 一致）。 |
| §11.1 `fence/ifence` 屏障 | 归 barrier，单独 bundle（保守），不与其他 op 共 bundle；不改变屏障前后程序序。 |
| §13/§16 未建模副作用 op | 采用显式 whitelist `isKnownBundleable`（B0 子集）；未知新 opcode 一律按 barrier 单独成 bundle（保守）。 |
| §14 temp 窗口 / `@n` | 未涉及（B1 非范围）。 |
| §8 CAPACITY 容量契约 | 构造期硬限制：ops≤13、groups≤13、literal words≤4（dedup 后）、aux bytes≤8、nX≤2、总 payload slots（保守全 O）≤15；并做 16 格式目录 fit 查询（见 §3）。超限在构造期 split，绝不产出会被 `E_FORMAT_NO_FIT` 拒绝的 bundle。 |

### 2.1 容量估计模型（保守、文档化）

在 `NWISAPostRABundler.cpp` 中实现 `BundleDemand`：

- **ops / groups**：直接计数；`ops≤13`、`groups≤13`、`ops/group≤13`。
- **literal slots（dedup-aware）**：按 canonical key（值+宽度 / reloc 符号）去重；
  每个唯一 literal 占 1（32-bit）或 2（64-bit pair）槽，总槽数 ≤ **4**
  （`max_literal_slots_effective_v1`）。估计规则：
  - `li rd, imm`：`imm∈[-32,31]` → 0 槽（A6 SIMM，`li ≡ or.d r0,lit` 源操作数可用
    SIMM）；signed32 → 1 槽（key 32-bit value）；否则 2 槽（64-bit pair）；
  - `li` 的全局/符号地址 → 2 槽（独立 reloc key）；
  - `jmp`/`call`/`jmp_p2` 目标为 label/符号/立即数 → 1 槽（R-9 branch LITREF
    width=0，PC-rel32；与普通数值 literal 不跨类去重）；
  - `ld/st` 位移：`disp∈[-32,31]` → 0 槽（SIMM）；否则 1 槽（width0 LITREF）；
  - 64-bit pair 槽数计 2，按目录 nL 总量检查（pair 优先占偶槽，不额外加 padding）。
- **aux bytes**：`SEL_FIXED` = 1（sel_pq byte）；`JMP_P2` = 1（guard_predicate byte）；
  其余 B0 操作 = 0（B0 无数据谓词 guard、无 `.be/.aq/.rl/.so` modifier、无 carry）。
  （若后续引入 guard/modifier/carry 操作，此表需同步扩展；当前与 B0 子集一致。）
- **格式 fit（保守 all-O）**：要求存在 16 格式目录中的某个格式 `f` 满足
  `f.nO ≥ ops`、`f.nL ≥ litSlots`、`4*f.nX ≥ auxBytes`（**不依赖 D-slot 打包**；
  D8 选择留给未来 encoder）。该判据自动排除 R-10 CLIFF-1..6 与无目录条目形状
  （例如 13 ops+1L、11 ops+3L、12 ops+3L 等都会因没有 `nO≥ops & nL≥lit` 的格式
  而被拒绝）。
- 保守性体现：忽略 D-slot 可用性；`li` 非 SIMM 的 signed32 常量一律计 1 槽；
  branch 目标一律计 1 个 reloc 槽（不做松弛假设）；aux 按当前 B0 最大需求计。
- C++ 中的 `kFormats[16]` 与 `core/nwisa/spec/catalog_draft.py::FORMAT_SPECS`
  逐项对应（fmt,nO,nD,nX,nL）；已加注释说明同步源。验证脚本中的 Python
  参考模型直接 import `catalog_draft`，与 C++ 硬表独立交叉校验，22 项预测一致。

---

## 3. 验证证据

### 3.1 构建与命令（命令 + 退出码）

```bash
cd /home/yanlu/nwisa-llvm
ninja -C build -j 32 llc clang
# exit 0（CMake 自动重配；含 NWISAPostRABundler.cpp）

cd /home/yanlu/nwisa-llvm/llvm/lib/Target/NWISA/b0-tests
python3 run_b0.py
# exit 0；B0 validation: 14/14 passed（打包默认开启）

cd /home/yanlu/nwisa-llvm/llvm/lib/Target/NWISA/b1-tests
python3 run_b1.py
# exit 0；B1 validation: 22/22 passed
```

`run_b1.py` 每项执行：
1. clang `--target=nwisa-unknown-elf -O0 -S`（packed，默认）与追加
   `-mllvm -nwisa-bundle=false`（unpacked）各编译一份 `.s`；
2. 项目汇编器对编译器 `.s` 单独 parse+check，要求 `ok`（无 `E_DEP_RAW_SAME_GROUP`/
   `E_DEP_WAW_SAME_GROUP`/`E_CF_PLACEMENT`/`E_FORMAT_NO_FIT` 等）；
3. 拼接 `_start: call test; halt: ebreak` wrapper 后汇编 + SRM 执行
   （`emit_detail=True`），两种模式都要求匹配预期 r1（及全局终值）；
4. **差分门**：规范化后的 packed vs unpacked 执行结果必须完全相等；
5. **独立 oracle**：Python 参考分区器用同一保守模型从 unpacked 平坦流预测
   ops-per-bundle 序列，必须与实际 packed 序列逐项一致；
6. 输出每程序 ops-per-bundle 统计与汇总。

### 3.2 差分语义与规范化说明

packed/unpacked 的 bundle 数量/编号不同，故**架构冻结的 PC 派生值必然不同**：
`call` 写入 r31 的返回地址（下一 bundle 入口 PC）以及 `li` 全局/标签地址。
这些不是程序语义差异。差分门把“等于某 bundle 起始 PC（或 +<16B 偏移）”的值
按其**逻辑平坦操作序号**规范化（同一平坦指令流中该序号两种模式一致），并比较：

- final GPR（64 个，PC 派生值以逻辑序号规范化）、final PR（32 个）；
- 栈内 final memory 快照（帧基址 b0 固定，8 字节对齐字中的 PC 派生值同样规范化；
  全局内存位于布局相关的标签地址，由 harness 按符号名单独校验终值）；
- `emit_detail=True` 的**逐操作 detail 序列**（dest、规范化 value、uop_hint）；
- 全部 memory-write 事件序列（addr、len、规范化 8 字节 data）；
- trap 记录 kind 序列（wrapper ebreak），且两种模式均无 exception。

另：编译器 `.s` 的平坦操作流（含 label 位置）packed 与 unpacked 逐 op 完全一致
（`run_b1.py` 先做该断言），证明 bundler 不丢/不重排任何操作。

### 3.3 差分结果与打包统计（逐程序）

`Diff` 列全部为 IDENTICAL（含 expected r1/全局检查 PASS）；`hist` 为
ops-per-bundle 分布 `{ops: bundles}`。21 个唯一程序（13 B0 + 8 stress；
`llc_smoke` 为 t01 经 `llc` 路径，统计与 t01 相同）：

| 程序 | 类别 | bundles | ops | avg ops/b | max | multi% | hist | Diff |
|---|---|---:|---:|---:|---:|---:|---|---|
| t01_alu64 | B0 | 10 | 97 | 9.70 | 13 | 100.0 | {2:1,4:1,10:3,12:4,13:1} | IDENTICAL |
| t02_control | B0 | 24 | 92 | 3.83 | 9 | 92.4 | {1:7,3:2,4:5,5:6,6:2,8:1,9:1} | IDENTICAL |
| t03_calls | B0 | 14 | 128 | 9.14 | 13 | 100.0 | {3:1,5:1,6:2,7:1,10:4,11:1,12:2,13:2} | IDENTICAL |
| t04_mem_sizes | B0 | 21 | 173 | 8.24 | 13 | 99.4 | {1:1,4:3,5:3,7:1,9:3,10:6,12:1,13:3} | IDENTICAL |
| t05_globals | B0 | 2 | 20 | 10.00 | 10 | 100.0 | {10:2} | IDENTICAL |
| t06_pointers | B0 | 18 | 109 | 6.06 | 13 | 97.2 | {1:3,3:1,4:3,5:3,6:1,8:2,9:1,10:2,12:1,13:1} | IDENTICAL |
| t07_compare_select | B0 | 22 | 156 | 7.09 | 12 | 98.7 | {1:2,3:5,6:2,7:1,9:2,10:9,12:1} | IDENTICAL |
| t08_div_rem | B0 | 9 | 73 | 8.11 | 12 | 100.0 | {2:1,6:3,9:1,10:2,12:2} | IDENTICAL |
| t09_recursion | B0 | 22 | 109 | 4.95 | 10 | 98.2 | {1:2,3:4,4:2,5:6,6:4,7:1,8:2,10:1} | IDENTICAL |
| t10_switch | B0 | 24 | 79 | 3.29 | 8 | 92.4 | {1:6,2:1,3:6,4:7,5:2,7:1,8:1} | IDENTICAL |
| t11_large_frame | B0 | 8 | 55 | 6.88 | 12 | 98.2 | {1:1,4:1,5:3,11:1,12:2} | IDENTICAL |
| t12_int32 | B0 | 12 | 94 | 7.83 | 12 | 100.0 | {3:1,4:1,6:2,8:3,9:3,12:2} | IDENTICAL |
| t13_pressure | B0 | 18 | 142 | 7.89 | 10 | 99.3 | {1:1,6:1,8:12,9:1,10:3} | IDENTICAL |
| s01_dense_dep_chain | B1 stress | 10 | 117 | 11.70 | 13 | 100.0 | {4:1,10:1,12:1,13:7} | IDENTICAL |
| s02_war_raw | B1 stress | 8 | 56 | 7.00 | 12 | 98.2 | {1:1,3:1,4:1,5:1,10:2,11:1,12:1} | IDENTICAL |
| s03_mem_alias | B1 stress | 11 | 96 | 8.73 | 12 | 100.0 | {2:1,6:1,8:3,10:4,12:2} | IDENTICAL |
| s04_calls_branches | B1 stress | 15 | 75 | 5.00 | 13 | 97.3 | {1:2,2:1,3:1,4:5,5:2,6:1,8:1,11:1,13:1} | IDENTICAL |
| s05_literal_pressure | B1 stress | 8 | 37 | 4.62 | 10 | 100.0 | {2:2,3:2,4:1,6:1,7:1,10:1} | IDENTICAL |
| s06_pred_select | B1 stress | 20 | 87 | 4.35 | 10 | 95.4 | {1:4,2:1,3:2,4:2,5:7,6:1,8:2,10:1} | IDENTICAL |
| s07_mem_offsets | B1 stress | 8 | 59 | 7.38 | 12 | 98.3 | {1:1,4:1,5:2,10:2,12:2} | IDENTICAL |
| s08_war_raw_min | B1 stress | 3 | 30 | 10.00 | 13 | 100.0 | {5:1,12:1,13:1} | IDENTICAL |
| llc_smoke (llc 路径) | B0 smoke | 10 | 97 | 9.70 | 13 | 100.0 | {2:1,4:1,10:3,12:4,13:1} | IDENTICAL |

聚合（21 个唯一程序，compiler `.s` 输出）：

- **1884 ops / 287 bundles，avg = 6.56 ops/bundle，max = 13**；
- 多操作 bundle 承载 **98.4%** 的 op；1-op bundle 31 个（均为 standalone CF
  op 开 bundle，见下）；
- ops-per-bundle 分布：
  `{1:31, 2:8, 3:26, 4:34, 5:37, 6:21, 7:6, 8:27, 9:12, 10:43, 11:4, 12:22, 13:16}`
  （16/287 = 5.6% 达 13-op 硬上限）；
- groups：总 1159 groups，ops/group 分布
  `{1:534, 2:474, 3:123, 4:19, 5:7, 9:1, 10:1}`，平均 **1.71 ops/group**；
- bundle-end 原因（参考模型与实现一致）：`capacity=115`、`cf_end=141`、
  `special_single=31`（合计 287；测试程序无 barrier/trap，MBB 末尾均为 CF）。

### 3.4 新增 stress 覆盖

| 测试 | 针对 hazard |
|---|---|
| `s01_dense_dep_chain` | 长依赖链（连续 RAW/WAW 写读链），验证同 group 分离与跨 `;;` 正确性 |
| `s02_war_raw` | 循环内读后写（WAR 合法）与写后读（RAW 非法同 group）交替；naive bundler 误把 RAW 放同 group 会被 checker 拒绝 |
| `s03_mem_alias` | 指针参数别名 / 精确同址 / 不相交地址的 load/store 混排；验证 §11.1.4 下同址程序序与 packed/unpacked 一致 |
| `s04_calls_branches` | 循环内条件分支 + 多次调用（call 计入 CF，强制 bundle 关闭）交错 |
| `s05_literal_pressure` | 多个不同 64-bit `li` 常量 + 重复常量（dedup），触发 literal 容量 split |
| `s06_pred_select` | 多重 `?:` 产生 `cmp+sel`（固定 p2 对写）链，验证 cmp→sel 跨 group 及 CF 末 group |
| `s07_mem_offsets` | 局部数组多种栈偏移（含超 SIMM 范围需 LITREF 的访存位移） |
| `s08_war_raw_min` | 极小手工 WAR/RAW 混合序列（`c=a+b; a=c; b=a^b...`） |

---

## 4. 密度分析与理论上限

- **硬上限**：ISA `max_ops_per_bundle = 13`。本实现平均 **6.56** ops/bundle
  （约硬上限 50%），最高 13，16/287 (5.6%) 达 13。
- **固定序容量最优性**：容量约束对追加 op 单调（ops/literal 并集/aux 只增不减，
  format-fit 单调）；在此约束下，按程序序取最长可行前缀的贪心分段对“最小
  bundle 数/最大平均 ops-per-bundle”是最优的（区间覆盖单调性）。独立 Python
  参考分区器在全部 22 项上给出与实际完全相同的 ops-per-bundle 序列，验证
  本实现达到**固定指令序 + 本保守容量模型下的最优**。
- **依赖结构的作用（关键发现）**：冻结语义允许一个 bundle 内任意多 group
  （≤13），且跨 group 无寄存器依赖限制；因此只要 op 数 ≤13，任何连续指令段
  都可通过“每 op 一个 group”放进同一 bundle。**寄存器依赖（RAW/WAW）
  只消耗 group（`;;`），不降低 ops/bundle**。数据也显示：avg ops/bundle=6.56，
  但 avg ops/group=1.71（同 group 冲突把大量 op 拆到不同 group）。
  所以本 lane 的实际密度上限由**容量 + CF 关闭 + MBB/标签边界**决定：
  - capacity 115 次 split（literal/ops/aux 容量）；
  - CF 结束 141 个 bundle（含 call/ret/jmp，且 CF 必须末 group 并关闭）；
  - standalone CF 31 个；(13+8 个程序中的短基本块/分支密集，如 t10_switch
    avg 3.29、t02_control 3.83；字面量压力 s05 avg 4.62)。
- **到理论上限的差距来源 / 未来方向**（不在本 lane 实现）：
  1. 若要提高 ops/bundle：需**调度/重排**（把 CF/barrier 与不相干 op 组织，
     减少边界损失；本 lane 零移动），或容量模型层面利用 D-slot（D8 可容纳
     r0-r7 小立即数 ALU，当前保守 all-O 模型未计），或格式/容量版本提升；
  2. 若要提高**同拍并行宽度（ops/group）**：需依赖感知调度，把独立 op 聚到
     同一 group；当前贪心只保证合法、不优化 group 颜色数（avg 1.71 ops/group
     与“无依赖时全部可同 group”的 6.56 上限差距明显，说明数据依赖仍是
     组内并行宽度的主要限制）。
  3. 当前 literal 模型对 `[-32,31]` 以外的 signed32 常量计 1 槽（保守），
     若真实编码/汇编器能进一步利用 SIMM 字段或 D-slot，容量 split 会减少。

---

## 5. 冻结语义反馈（如实登记）

未发现不可实现或自相矛盾的冻结规则；以下为在真实编译器压力下观察到的
结构性事实/摩擦，供后续 lane 参考：

1. **R6 + 无限 `;;` group ⇒ 依赖不限制 ops/bundle**：只要 group 数上限（13）
   不小于 op 数上限（13），连续指令段总能通过拆 group 塞进同一个 bundle。
   因此 bundle 密度上限由容量/CF 决定，而不是“依赖结构”；依赖只影响
   group 内并行宽度。若未来硬件/实现希望 group 有成本或限制 bundle 内 group
   数，需在规则/容量中显式体现，否则 bundler 没有动机减少 `;;`。
2. **§11.1.4 同址程序序 + `;;` 非内存序点**：使访存 alias 不确定性**不构成
   bundler 正确性约束**（同址顺序由架构保证，跨址弱序本就不保证）。因此本实现
   不对 load/store 做保守 alias 分离，`s03_mem_alias` 差分一致；SRM 的 staged
   write + 读 staged 也与该语义一致。若要更强顺序需 `.aq/.rl/fence`（B0 未生成）。
3. **`call` 计 CF**：冻结 §16.1/checker 将 `jmp/call/ret` 都算控制流，因此
   call 也必须位于 bundle 末 group 且每 bundle 仅 1 个，本 bundler 因此在 call
   后强制关闭 bundle。这对 call 密集代码（t03、s04）是真实密度成本；规则
   自洽，仅记录其影响。
4. **固定 p2 伪操作（B0）需要展开后才能做依赖判定**：B0 用单 MI 表示 cmp+sel /
   cmp+branch；bundler 必须在分组前展开为 CMP/SEL 或 CMP/JMP_P2 模型操作，
   否则无法把 p2 写/读体现为 R6 依赖。固定 p2 在 B0 足够；后续若 PR 可分配，
   谓词读写需按真实分配寄存器建模。
5. **工具链摩擦（非语义矛盾）**：B0 TableGen 指令类未显式设置
   `hasSideEffects`，TableGen 的 `guessInstructionProperties` 会保守猜测为有
   副作用，导致 `MI.hasUnmodeledSideEffects()` 对所有 B0 指令为真；bundler 不能
   依赖该属性，改用显式 `isKnownBundleable` opcode whitelist（未知 opcode
   一律 barrier）。建议后续在 TableGen 给纯 ALU/访存/伪操作显式
   `hasSideEffects=false` 以利于其他通用 pass。
6. **`@n`（B1.4 非范围）**：B0 MIR 不产生 local temp，bundler 不分析/分配
   `@n`；若未来启用 `@n`，需在依赖分析加入 temp 的 write-once、先定义后使用、
   跨 `;;` 可读不可重写、`.end` 作用域，并在容量中保持 temp≤16（目标≤8）；
   当前无正确性缺口。
7. **B1 stress 发现的两个与 bundler 无关的 B0 观察（已规避/登记）**：
   - 带 `int i` 循环的 `s06_pred_select` 在 **unpacked** 模式也死循环，根因是
     B0 帧布局中 4 字节局部槽与相邻 8 字节临时槽重叠（`st.d [sp+16]` 覆写
     `[sp+20]` 的 `i` 高位），非打包导致。stress 改用 `unsigned long i` 后通过；
     建议 B0/帧布局后续修复。
   - `s03_mem_alias` 初版用常量初始化局部数组，clang 生成 `__const_test_buf`
     只读全局，触及 B0 G1（无数据段/全局常量发射，SRM 无法解析符号）；改为
     运行时逐元素初始化后通过；属已知 B0 缺口 G1，不影响 bundler。

---

## 6. 偏差（与 L1/B0 建议/基线相对）

1. **pass 位置用 `addPreEmitPass`**（按任务与 Hexagon 位置）；其后仍有
   `funclet-layout`/`stackmap-liveness`/`livedebugvalues` 等 bookkeeping pass，
   BUNDLE/GROUP_SEP 结构在这些 pass 下保持正常（14/14 + 22/22 验证）。
2. **新增 4 个 target-local TableGen 模型伪指令**（`CMP_FIXED`/`SEL_FIXED`/
   `JMP_P2`/`GROUP_SEP`）用于展开与 `;;` 标记；不影响现有 AsmString/文本语法。
3. **伪操作展开位置迁移**：`P_CMP_SEL`/`P_BR_COND` 在 packed 模式由 bundler
   展开；AsmPrinter 保留 unpacked 模式的原有双单操作展开作为兼容回退。
4. **容量保守模型**：忽略 D-slot；signed32 非 SIMM `li` 计 1 槽；branch 目标
   恒定计 1 个 32-bit reloc 槽；aux 仅按 B0 两种带 aux 的展开操作计 1 byte。
   目的：绝不构造 `E_FORMAT_NO_FIT` bundle；代价是可能比真实编码能力更保守。
5. **差分规范化**：架构 PC 派生值（r31 link、标签地址）随 bundle 数必然变化；
   harness 以“逻辑平坦操作序号”规范化后比较 final GPR/PR、栈内存、detail trace、
   memory writes；程序可观察结果（r1、全局终值）另行逐项精确校验。
6. **B1 tests 独立目录** `b1-tests/`，B0 `b0-tests` 未改；新增 8 个 stress C
   用例与 `run_b1.py`。
7. **shared LLVM/clang 文件改动 = 0**：仅 NWISA target 目录内文件；
   m68k-c910 仅新增本报告。
8. 无调度器/RA 改动，无指令重排，无 `@n`，无格式编码器改动。

---

## 7. 文件清单

**`nwisa-llvm`（NWISA target 内）**
- 修改：
  - `llvm/lib/Target/NWISA/CMakeLists.txt`（加入 `NWISAPostRABundler.cpp`）
  - `llvm/lib/Target/NWISA/NWISA.h`（pass 声明）
  - `llvm/lib/Target/NWISA/NWISATargetMachine.cpp`（pass 注册 + `addPreEmitPass`）
  - `llvm/lib/Target/NWISA/NWISAInstrInfo.td`（CMP_FIXED/SEL_FIXED/JMP_P2/GROUP_SEP）
  - `llvm/lib/Target/NWISA/NWISAAsmPrinter.cpp`（新 opcode 打印 + bundle/`;;` 输出）
- 新增：
  - `llvm/lib/Target/NWISA/NWISAPostRABundler.cpp`（capacity/dependency/分组/展开/标记）
  - `llvm/lib/Target/NWISA/b1-tests/run_b1.py`、`.gitignore`
  - `llvm/lib/Target/NWISA/b1-tests/cases/s01_dense_dep_chain.c`
  - `.../s02_war_raw.c`、`s03_mem_alias.c`、`s04_calls_branches.c`、
    `s05_literal_pressure.c`、`s06_pred_select.c`、`s07_mem_offsets.c`、
    `s08_war_raw_min.c`
- 提交：`7e061361c`（bundler）、`0b12f6eba`（B1 tests）。

**`m68k-c910`**
- 新增：`doc/arch/nwisa/llvm-b1-report.md`（本报告，仅此文件）。

---

## 8. 复现命令（最小序列）

```bash
cd /home/yanlu/nwisa-llvm
ninja -C build -j 32 llc clang                         # exit 0
cd llvm/lib/Target/NWISA/b0-tests && python3 run_b0.py # exit 0; 14/14 PASS
cd ../b1-tests && python3 run_b1.py                    # exit 0; 22/22 PASS
```

可选：产出 unpacked 文本用于人工对比：
```bash
/home/yanlu/nwisa-llvm/build/bin/clang --target=nwisa-unknown-elf -O0 -S \
  -mllvm -nwisa-bundle=false case.c -o case.unpacked.s
# 或 llc 直接：
/home/yanlu/nwisa-llvm/build/bin/llc -mtriple=nwisa -O0 -filetype=asm \
  -nwisa-bundle=false case.ll -o case.unpacked.s
```
