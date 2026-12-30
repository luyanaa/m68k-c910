# NWISA LLVM B0 脚手架报告（正确性基线）

> 状态：**B0 完成**，2026-12-30。
> 输入：`doc/arch/nwisa/llvm-exploration.md`（L1，§6.2 最小部件清单）、
> `doc/arch/nwisa/abi.md` v0.1（冻结 ABI v1）、`doc/arch/nwisa.md` v0.4.3（语义冻结）、
> `core/nwisa/spec/nwisa_spec.py`、`core/nwisa/asm/`、`core/nwisa/sim/`。
> LLVM 基线：`llvmorg-23.1.8`（`/home/yanlu/nwisa-llvm`，shallow clone）。
> 实现提交：`nwisa-llvm` 提交 `bd55cec68`（`Add NWISA B0 target scaffolding (LLVM 23.1.8)`）。
> 实现范围严格为 **B0 正确性基线**：`-O0`、单操作 `.bundle`、无打包、无 `@n`、
> 无数据谓词化、仅文本 `.nwisa` 输出；不实现编码器/对象输出/反汇编器/调度优化。

---

## 0. 结论摘要

B0 端到端闭环已打通：

```
C 源 (clang --target=nwisa-unknown-elf -O0 -S)
  -> .nwisa 文本（单操作 .bundle）
  -> core/nwisa/asm 汇编器（parser + checker）无错误接受
  -> core/nwisa/sim SRM 模拟器执行
  -> 返回寄存器 r1（及全局内存终值）与预期一致
```

验证结果：**13 个 C 测试程序 + 1 个 `llc -mtriple=nwisa` 路径冒烟，
14/14 全部 PASS**；`llc -mtriple=nwisa` 可正常产出 `.nwisa` 文本；
对象输出（`-filetype=obj`）按设计关闭并干净报错。

---

## 1. 交付项状态

### 1.1 目标注册（Target registration）— 完成

- `NWISA` 已加入 `llvm/CMakeLists.txt` 的 `LLVM_ALL_TARGETS`，CMake 目标
  `LLVM_TARGETS_TO_BUILD=NWISA` 可构建。
- Triple：规范架构名 **`nwisa`**（64-bit、小端、LP64、ELF 默认格式）；
  为兼容性额外接受 `nwisa64` 作为同一 `Triple::nwisa` 的解析别名
  （不新增 enum 值）。
- DataLayout：`e-m:e-p:64:64-i64:64-i128:128-n32:64-S128`（LE、LP64、
  指针/`long`/`long long` 64-bit，栈 128-bit 对齐；与 clang
  `NWISATargetInfo` 一致）。
- `llc -mtriple=nwisa` / `llc -mtriple=nwisa64` 可生成 `.nwisa` 文本
  （`-filetype=asm`，默认）。
- **ELF 对象输出按 L1 决定关闭**：未注册 `MCCodeEmitter`；
  `llc -filetype=obj` 干净返回 `error: createMCCodeEmitter failed`（exit 1，
  不崩溃）。MC 层仅注册文本路径所需的
  `MCAsmInfo/MCInstrInfo/MCRegisterInfo/MCSubtargetInfo/MCInstPrinter/
  MCAsmBackend`（`MCAsmBackend` 为最小 stub，含一个占位 ELF target writer
  供 `MCAsmStreamer` 构造，不用于对象输出）。
- clang TargetInfo：新增 `clang/lib/Basic/Targets/NWISA.{h,cpp}`，
  `clang --target=nwisa-unknown-elf -O0 -S` 可直接输出 `.nwisa` 文本
  （driver 通过 Generic_ELF 默认路径工作；未改 driver target args）。
- 寄存器/系统寄存器约定：`r0` 硬零（`isConstant=true` + reserved）、
  `r29=fp`、`r30=sp`、`r31=ra`、`p0` 恒真（`isConstant=true`）。

### 1.2 TableGen 层 — 完成（B0 所需子集）

文件：`NWISA.td`、`NWISAInstrFormats.td`、`NWISARegisterInfo.td`、
`NWISACallingConv.td`、`NWISAInstrInfo.td`。

- 寄存器：64 个 GPR `R0..R63`（名称 `r0..r63`），32 个 PR `P0..P31`
  （名称 `p0..p31`）；`GPR` 寄存器类（`[i32, i64]`，64-bit，分配顺序
  易失优先：r9-r13、r32-r47、r1-r8、callee-saved r17-r28/r48-r63/r29；
  reserved 放末尾）；`PredRegs` 32 PR 类（1-bit、`CopyCost=-1`、
  `isAllocatable=0`；B0 不分配 PR）。
- 调用约定（严格按冻结 ABI）：
  - `CC_NWISA`：i8/i16 提升到 i32；前 8 个 i32/i64 参数依次进 r1-r8；
    其余 `CCAssignToStack<8,8>`（8B 槽、8B 对齐）。
  - `RetCC_NWISA`：i8/i16 提升；i32/i64 返回值进 r1（r2 预留给成对返回）。
  - `CSR_NWISA`：`r17-r28, r48-r63, r29, r31`（见 §4.1 关于 r31 的说明）。
- 指令集（B0 C 子集）：
  - 整数 ALU/移位：`add/sub/and/or/xor/sll/srl/sra`（`.w/.d`）、
    `not`（`.w/.d`）、`mul/div/divu/rem/remu`（`.w/.d`）、
    `mulh/mulhu/mulhsu`（`.d`）。
  - 立即数/搬移：`li`、`mov`。
  - 访存：`ld.b/ld.bu/ld.h/ld.hu/ld.w/ld.wu/ld.d`、`st.b/st.h/st.w/st.d`
    （`[base+imm12]` 基址偏移形式；基址来自 GPR 或 FrameIndex 操作数）。
  - 控制流：`jmp`、`call`、`ret`、`P_BR_COND`（cmp+cond-branch 伪操作）、
    `P_CMP_SEL`（cmp+sel 伪操作）。
  - 帧/调用伪操作：`LEA_FI`（取栈对象地址，PEI 期展开）、
    `ADJCALLSTACKDOWN/UP`（PEI 期删除）。
  - 完整性占位：`nop/fence/ifence/syscall/ebreak` 有定义但 B0 不选择。
- **未建模（B0 之外，见 §5）**：`PredPair` 15 对超寄存器、`TempRegs`
  (`@0..@15`)、`add.c/adc/sub.c/sbc`、`pand/por/pxor/pnot/pmov`、
  `sel` 独立指令（`sel.d` 由 `P_CMP_SEL` 打印展开）、`ldx/stx`、
  LR/SC/AMO 原子族。
- TableGen 选择模式仅保留一条占位 `Pat<(i64 imm:$imm), (LI imm:$imm)>`
  （用途：避免零模式生成零长 `MatcherTable` 触发编译错误；实际
  `ISD::Constant` 全部由手写 `Select()` 拦截，该模式不会生效）。
  真实指令选择全部在 `NWISAISelDAGToDAG.cpp` 手写（见 §4.2）。

### 1.3 C++ 后端骨架 — 完成

- `NWISATargetMachine`/`NWISASubtarget`：TargetMachine 注册、Subtarget
  （无特性模型，`generic` CPU 占位）、`TargetLoweringObjectFileELF`
  （文本路径不使用段输出）。
- `NWISAFrameLowering`：
  - 固定 `StackGrowsDown`、栈对齐 16B、无 red zone、始终无帧指针
    （`hasFPImpl=false`，SP-relative 寻址；ABI 允许 fp 可选）；
  - `hasReservedCallFrame=true`（静态帧一次分配；出参区位于 `[sp+0..]`）；
  - prologue：`LI r16, size; sub.d sp, sp, r16`（size 为 16 倍数）；
  - epilogue：`LI r16, size; add.d sp, sp, r16`，插入在 CSR restore
    之后、`ret` 之前；
  - `eliminateCallFramePseudoInstr` 删除 `ADJ*` 伪指令（PEI 已计算
    `MaxCallFrameSize` 并计入帧尺寸）。
- `NWISAInstrInfo`：
  - `copyPhysReg` -> `mov`；`storeRegToStackSlot`/`loadRegFromStackSlot`
    仅支持 GPR（8 字节 spill 槽，`st.d`/`ld.d`）；
  - `expandPostRAPseudo` 不处理自定义序列（`P_CMP_SEL`/`P_BR_COND` 在
    AsmPrinter 展开；`COPY` 由 `TargetInstrInfo::lowerCopy` 调
    `copyPhysReg` 展开）；
  - `analyzeBranch`/`removeBranch`/`insertBranch`/`reverseBranchCondition`
    支持 `JMP` + `P_BR_COND`（条件操作数 = `[lhs, rhs, cond, size]`）。
- `NWISARegisterInfo`：
  - reserved：`r0, r14, r15, r16, r30, r31, p0`（r14-r16 为保留 scratch，
    供 prologue/epilogue 与帧/地址物化使用；`r31` 保留不参与分配）；
  - `getCalleeSavedRegs = CSR_NWISA_SaveList`；
    `getCallPreservedMask = CSR_NWISA_RegMask`；
  - `eliminateFrameIndex`：
    - `LEA_FI` -> `mov`/`li r16, off; add.d rd, sp, r16`；
    - 访存 base=FrameIndex：计算 `objOffset + StackSize + disp`，落在
      imm12（`[-2048,2047]`）内直接改写为 `sp+disp`；否则用 scratch r15
      物化 `sp+off` 后 `[scratch+0]`；
    - 其余指令中的 FI 操作数（如地址算术的 `add.d`）用 scratch r14/r15
      物化地址寄存器。
    - 帧内偏移无 FP，采用 `objectOffset + stackSize` 统一正偏移。
- `NWISAISelLowering`：
  - 合法类型 `i32`/`i64`（同 GPR 类）；`getSetCCResultType` 返回 `i64`；
  - `BR_CC`/`SETCC`/`SELECT_CC` custom lowering 为自定义 SDNode
    `NWISAISD::BR_CC` / `NWISAISD::SELECT_CC`；`SELECT`/`BRCOND` Expand；
  - load/store 扩展/截断合法化（i8/i16/i32↔i32/i64 的
    `sextload/zextload/extload` 与 trunc store 全部 Legal）；
  - `LowerFormalArguments`：寄存器参数经 `CopyFromReg` + Assert/Truncate；
    栈参数 `CreateFixedObject(8, offset, true)` + load；varargs 直接
    `report_fatal_error` 拒绝；
  - `LowerCall`：`CALLSEQ_START/END`、参数 `CopyToReg`/栈 store（出参区
    补齐到 16 的倍数）、`CallPreservedMask` RegMask、直接符号调用
    （GlobalAddress/ExternalSymbol），间接调用明确拒绝；返回值从 r1 取；
  - `LowerReturn`：返回值 `CopyToReg r1` + `RET_GLUE`；
  - `CanLowerReturn`：按 `RetCC_NWISA` 校验；varargs 拒绝。
- `NWISAISelDAGToDAG`（手写 `Select()`）：
  - 立即数/符号 -> `LI`（64-bit 全宽立即数交给汇编器 `li` 伪操作消解）；
  - 全局地址/外部符号 -> `LI` 携带符号操作数；
  - `FrameIndex` -> `LEA_FI`；
  - `LOAD/STORE`：按 MemVT/扩展类型选 `ld.*`/`st.*`；地址折叠
    `ADD(base, const imm12)` -> 访存位移；越界常量不折叠（走普通 `LI`+`ADD`）；
  - `ADD/SUB/.../SHL/SHR/SRA/MUL/DIV/REM` 按 i32/i64 选 `.w`/`.d`；
    `MULHS/MULHU` i64 -> `mulh/mulhu`；`MULHSU` 无 ISD 节点（见 §5）；
  - `TRUNCATE` -> `add.w rd, rs, r0`（取低 32 位并按 `.w` 符号扩展）；
    `SIGN_EXTEND`/`ANY_EXTEND` i32->i64 -> `add.w rd, rs, r0`；
    `ZERO_EXTEND` i32->i64 -> `li tmp, 0xffffffff; and.d rd, rs, tmp`；
    `SIGN_EXTEND_INREG` -> `add.w`（i64<-i32）或移位对
    （`li amt; sll; sra`）；
  - `BR` -> `JMP`；`NWISAISD::BR_CC` -> `P_BR_COND`；`SELECT_CC` ->
    `P_CMP_SEL`；`CALL` -> `CALL`；`RET_GLUE` -> `RET`；
    `CALLSEQ_START/END` -> `ADJCALLSTACKDOWN/UP`；
  - 其余叶子（`CopyToReg/CopyFromReg/RegisterMask/TokenFactor/...`）
    交回 `SelectCode`（命中 `SelectCodeCommon` 的特殊处理列表）。
- EH/unwind/varargs：`MCAsmInfo ExceptionsType = None`、
  `SupportsDebugInformation = false`、`MaxAtomicSizeInBitsSupported = 0`、
  varargs 在 ISelLowering 明确拒绝对话/`report_fatal_error`。

### 1.4 AsmPrinter — 完成

`NWISAAsmPrinter`（`NWISAAsmPrinter.cpp`）完全接管文本输出（覆盖
`doInitialization`/`doFinalization`/`runOnMachineFunction`，绕开 LLVM
通用指令流/指令/段指令输出，使用 `OutStreamer->emitRawText`）：

- `doInitialization`：输出 `.isa base,p,d`（顶层）与 `.text`。
- 每个函数：
  - 非 local linkage 输出 `.globl <func>`；
  - 函数符号（`test:`）与内部基本块标签
    `<func>__bbN:`（标签字符清洗满足 `.nwisa` 的
    `[A-Za-z_][A-Za-z0-9_]*`；符号名非字母数字转 `_`，数字开头补 `_`）；
  - 每条 MachineInstr 输出为一个单操作 bundle：
    ```
    \t.bundle
    \t<operation>
    \t.end
    ```
    无 `;;`（单 group，无需组分隔）、无 `@n`；
    terminator 天然位于最后 group；
  - `P_CMP_SEL` 展开为两个连续 bundle：
    `cmp.<cond>.<sz> p2, lhs, rhs` + `sel.d rd, p2, true, false`；
  - `P_BR_COND` 展开为两个连续 bundle：
    `cmp.<cond>.<sz> p2, lhs, rhs` + `(p2) jmp <label>`；
    cmp 与消费谓词的分支分属不同 `.bundle`（跨 `.end` 边界），满足
    bundle 入口谓词活跃规则与 R6 同 group 依赖禁止；
  - `li` 保留为汇编器伪操作（立即数/符号原样打印）；
  - 访存打印 `ld.<sz> rd, [rB+imm]` / `st.<sz> rt, [rB+imm]`（负偏移打印
    `[rB-N]`，零偏移打印 `[rB]`）；
  - 寄存器名统一以 `MCRegisterInfo::getName` 转小写（`r0..r63`）。
- `.align` 未发射：P0 汇编器语法虽接受 `.align` 但为 inert；LLVM 文本
  路径不依赖字节尺寸，bundle/节对齐由未来汇编器/链接器负责（见 §5）。

### 1.5 构建与验证证据 — 完成

#### 构建配置（命令与退出码）

构建目录：`/home/yanlu/nwisa-llvm/build`（out-of-tree，Ninja，
**Release + `LLVM_ENABLE_ASSERTIONS=ON`**；选择理由：Review/验证速度快，
同时保留 LLVM 内部断言以捕获不变量错误；使用 ccache；`-j 32` 控制
并行链接内存/CPU 压力；机器 125GB RAM / 64 核）。

```bash
cd /home/yanlu/nwisa-llvm
cmake -G Ninja -S llvm -B build \
  -DCMAKE_BUILD_TYPE=Release \
  -DLLVM_ENABLE_PROJECTS=clang \
  -DLLVM_TARGETS_TO_BUILD=NWISA \
  -DLLVM_ENABLE_ASSERTIONS=ON \
  -DCMAKE_C_COMPILER_LAUNCHER=ccache \
  -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
  -DLLVM_ENABLE_TERMINFO=OFF -DLLVM_ENABLE_LIBXML2=OFF \
  -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_ZLIB=OFF \
  -DCLANG_ENABLE_ARCMT=OFF -DCLANG_ENABLE_STATIC_ANALYZER=OFF \
  -DLLVM_BUILD_TESTS=OFF -DLLVM_INCLUDE_TESTS=OFF \
  -DLLVM_INCLUDE_EXAMPLES=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
  -DLLVM_INCLUDE_DOCS=OFF -DLLVM_BUILD_DOCS=OFF
# exit 0
```

```bash
cd /home/yanlu/nwisa-llvm
ninja -C build -j 32 llc clang
# exit 0
```

（开发迭代中按目标分别构建 `ninja -C build -j 32 llc` / `clang` 均 exit 0；
最终合并构建 `llc clang` exit 0。）

#### 验证命令与退出码

```bash
cd /home/yanlu/nwisa-llvm/llvm/lib/Target/NWISA/b0-tests
python3 run_b0.py
# exit 0；13 C 测试 + llc_smoke 共 14/14 PASS
```

`run_b0.py` 每个测试执行：
1. `build/bin/clang --target=nwisa-unknown-elf -O0 -S cases/<t>.c -o out/<t>.s`
2. 拼接 wrapper（`_start: call test; halt: ebreak`），若测试含全局变量则
   追加与全局同名的 label-anchor bundle（`nop`）；
3. 调用 `core/nwisa/asm/assembler.py::assemble_text` 解析+检查，要求
   `ok=True`（无任何 `AsmError`）；
4. 构造 `init`（`r30=0x70000000` 作为模拟栈顶；全局初值写入 anchor bundle
   所在 PC 的 sparse memory，8 字节小端）；
5. 调用 `core/nwisa/sim/simulator.py::Simulator::run(max_steps=500000)`；
   要求无 `exception` 记录、末记录为 `final`、`r1` 与预期 64-bit 值一致；
   全局测试额外检查最终模拟内存中的全局值。

`llc_smoke`：`clang -S -emit-llvm` -> `llc -mtriple=nwisa -O0 -filetype=asm`
-> 拼接 wrapper -> 汇编器 -> SRM，返回 `t01_alu64` 预期值。

额外验证：

```bash
# llc 文本路径（直接 .ll）：
/home/yanlu/nwisa-llvm/build/bin/llc -mtriple=nwisa -O0 -filetype=asm \
  /tmp/opencode/nwisatest/t1.ll -o /tmp/opencode/nwisatest/t1.nwisa
# exit 0

# 对象输出按设计关闭（预期非 0，干净报错而非崩溃）：
/home/yanlu/nwisa-llvm/build/bin/llc -mtriple=nwisa64 -O0 -filetype=obj \
  /tmp/opencode/nwisatest/t1.ll -o /tmp/opencode/nwisatest/t1.o
# exit 1；stderr: llc: error: createMCCodeEmitter failed
```

#### 测试矩阵（battery results）

| 测试 | 覆盖类别 | 结果 | 观测（r1） |
|---|---|---|---|
| `t01_alu64` | 64-bit 整数 ALU/位运算/变量移位（含移位量 40/60）、64-bit 乘、符号除/余 | PASS | `0x07cbebf58fa0b929` |
| `t02_control` | `if/else`、`for`、`while`、`do-while`、`&&`/`||` 短路条件 | PASS | `0xffffffffffffffcb` |
| `t03_calls` | 12 参数调用（第 9–12 参数走栈）、嵌套调用、r1-r8 参数传递 | PASS | `0x327` |
| `t04_mem_sizes` | `ld/st` 全宽度 `b/bu/h/hu/w/wu/d`、signed/unsigned 扩展、字节/half/word/dword 回读 | PASS | `0xfffff70522f64d93` |
| `t05_globals` | extern 全局读取/写入/写后读；anchor+init 初值；最终内存校验 | PASS | `0xe10` (3600)，`g1=1200,g2=2400` |
| `t06_pointers` | 局部数组、指针算术、指针参数、swap、`p[i]`/`*(p+3)` | PASS | `0xd1` (209) |
| `t07_compare_select` | `lt/le/gt/ge/eq/ne/ltu/leu/gtu/geu`（i64）、i32 有/无符号比较、`?:`/select | PASS | `0x181` (385) |
| `t08_div_rem` | signed/unsigned 64-bit 与 32-bit 除/余、负被除数 | PASS | `0x13b13b13d34a626e` |
| `t09_recursion` | 递归（fact/fib）、嵌套调用、r31 跨调用保存恢复 | PASS | `0x311` (785) |
| `t10_switch` | `switch` 多分支（默认路径 + 5 case） | PASS | `0x10d` (269) |
| `t11_large_frame` | 2400B 大栈帧、`>2KB` 访存偏移物化（sp+offset 溢出 imm12 路径） | PASS | `0x8cb` (2251) |
| `t12_int32` | i32 全部 ALU/移位/位运算、`char/short/int` 符号/零扩展、`sext/zext i32↔i64` | PASS | `0xffffffffd4979450` |
| `t13_pressure` | 30 个跨调用活跃局部变量（寄存器压力、callee-saved spill/restore、spill 槽） | PASS | `0x1d5` (469) |
| `llc_smoke` | `clang -emit-llvm` + `llc -mtriple=nwisa` 文本路径端到端 | PASS | `0x07cbebf58fa0b929` |

---

## 2. 共享 LLVM/Clang 文件改动清单（fork 维护面）

写入范围严格限制在 `llvm/lib/Target/NWISA/`（新增）与下列最小注册改动。
**上游共享文件仅 7 个（+1 个新增 clang TargetInfo 对）**：

| # | 文件 | 改动内容 |
|---|---|---|
| 1 | `llvm/CMakeLists.txt` | `LLVM_ALL_TARGETS` 增加 `NWISA`（1 行） |
| 2 | `llvm/include/llvm/Config/Targets.h.cmake` | 增加 `#cmakedefine01 LLVM_HAS_NWISA_TARGET`（3 行） |
| 3 | `llvm/include/llvm/TargetParser/Triple.h` | `enum ArchType` 增加 `nwisa`，`LastArchType = nwisa`（2 行） |
| 4 | `llvm/lib/TargetParser/Triple.cpp` | 增加 `nwisa` 到 arch 名/前缀/解析（含 `nwisa64` 别名）、默认 ELF 格式、指针宽 64、32-bit 变体（UnknownArch）、64-bit 变体（自身）、大端变体（UnknownArch）、小端判定；默认异常类型保持 `None`（不加入 DwarfCFI 列表） |
| 5 | `llvm/lib/TargetParser/TargetDataLayout.cpp` | `computeDataLayout` 增加 `case Triple::nwisa` 返回 LP64 LE 数据布局（3 行） |
| 6 | `clang/lib/Basic/Targets.cpp` | `#include "Targets/NWISA.h"`；`AllocateTarget` 增加 `Triple::nwisa` 分支（4 行） |
| 7 | `clang/lib/Basic/CMakeLists.txt` | 源文件列表增加 `Targets/NWISA.cpp`（1 行） |

新增 clang TargetInfo 文件（新文件，非上游修改）：
`clang/lib/Basic/Targets/NWISA.h`、`NWISA.cpp`（NWISA64 LP64 基本类型宽度、
GPR 名/别名 `sp/fp/ra`、宏 `__nwisa__`/`__nwisa64__`、无浮点/varargs 约定）。

未修改：`llvm/lib/Target/CMakeLists.txt`（`foreach LLVM_TARGETS_TO_BUILD` 自动包含）、
`llvm/include/llvm/Config/AsmPrinters.def.in`（由 CMake 按 `*AsmPrinter.cpp` 自动生成）、
clang driver（Generic_ELF 默认路径即够用）、`core/nwisa` 任何文件。

---

## 3. 文件清单（新增）

`llvm/lib/Target/NWISA/`：

- `CMakeLists.txt`
- `NWISA.td`
- `NWISAInstrFormats.td`
- `NWISAInstrInfo.td`
- `NWISARegisterInfo.td`
- `NWISACallingConv.td`
- `NWISA.h`
- `NWISACondCode.h`
- `NWISASubtarget.h/.cpp`
- `NWISATargetMachine.h/.cpp`
- `NWISAInstrInfo.h/.cpp`
- `NWISARegisterInfo.h/.cpp`
- `NWISAFrameLowering.h/.cpp`
- `NWISAISelLowering.h/.cpp`
- `NWISAISelDAGToDAG.cpp`
- `NWISASelectionDAGInfo.h/.cpp`
- `NWISAAsmPrinter.cpp`
- `MCTargetDesc/CMakeLists.txt`
- `MCTargetDesc/NWISAMCTargetDesc.h/.cpp`
- `MCTargetDesc/NWISAAsmInfo.h/.cpp`
- `MCTargetDesc/NWISAInstPrinter.h/.cpp`
- `MCTargetDesc/NWISAAsmBackend.cpp`
- `TargetInfo/CMakeLists.txt`
- `TargetInfo/NWISATargetInfo.h/.cpp`
- `b0-tests/run_b0.py`
- `b0-tests/.gitignore`（忽略运行产物 `out/`）
- `b0-tests/cases/t01_alu64.c` … `t13_pressure.c`（13 个 C 测试）

`clang/lib/Basic/Targets/`：`NWISA.h`、`NWISA.cpp`。

`sun m68k-c910`：本报告 `doc/arch/nwisa/llvm-b0-report.md`（仅此文件）。

---

## 4. 与 L1 建议的偏差及理由

1. **TableGen 不写 SelectionDAG pattern**：L1 §6.2 建议 SelectionDAG
   （模式或手写均可）。本实现全部用手写 `NWISAISelDAGToDAG::Select()`，
   仅留一条占位 `Pat` 规避空 matcher 表的编译错误。理由：B0 指令选择逻辑
   简单且需要精确控制伪操作展开（`P_CMP_SEL`/`P_BR_COND`）与地址折叠/溢出
   物化；手写选择避免为每条指令维护 pattern/ComplexPattern 的 TableGen
   复杂度，后续优化层仍可逐步引入 pattern 或保持手写。
2. **B0 不建立 `PredPair` 15 对超寄存器 / PR spill hook**：L1 §3.3 与
   ABI §11 建议对 cmp 用偶/奇 pair 超寄存器；B0 的正确性基线不做数据
   谓词化，只在 `P_CMP_SEL`/`P_BR_COND` 内部固定使用 `p2`（及互补 p3），
   不经过寄存器分配，因此无 PR liveness/pair/spill 需求。`PredRegs` 类
   已定义（32 PR，`isAllocatable=0`），PR pair 与 spill hook 留到
   predication 优化里程碑（见 §5）。
3. **`CSR_NWISA` 包含 `r31`（额外于 ABI 的 callee-saved 集）**：ABI 中
   r31 是 caller-saved/volatile，但 `call` 硬件写 r31，非叶函数必须保存
   自己的返回地址。LLVM 的常规建模是把 RA 放入 callee-saved 列表并由
   PEI 在函数修改它时（即含 `call` 时）自动保存/恢复；该行为对调用者
   是 ABI 兼容的（callee 保存了比要求更多的寄存器）。r31 仍 reserved
   不参与分配；叶子函数不保存/恢复 r31（仅当 `call` 改写它时才生成）。
4. **保留 3 个 scratch：`r14/r15/r16`**（ABI 中为 volatile）。用于
   prologue/epilogue 栈调整、帧偏移超 imm12 物化、LEA_FI 与通用 ALU 中的
   FI 地址物化。理由：B0 不启用 RegScavenger；固定 scratch 更简单且不影响
   ABI（volatile 寄存器本就可被 clobber，且这些寄存器在跨调用处不需保活）。
   代价是可用易失 GPR 少 3 个（61 个可分配 GPR 仍远大于需求）。
5. **无 FP（始终 `hasFP=false`）**：ABI 允许 fp 可选；B0 使用 SP-relative
   统一正偏移（`objOffset+stackSize`），r29 作为普通 callee-saved 可分配
   寄存器（PEI 在用到时保存）。帧指针/动态栈/backtrace 留待后续。
6. **立即数与 ALU 形式**：所有立即数常量（除访存 imm12 折叠外）经 `li`
   物化到寄存器，ALU 指令只接受寄存器源；这是为避免依赖小立即数 6-bit
   字段语义（超出 [-32,31] 需 literal 槽）所做的保守选择，语义完全正确，
   密度留给后续优化/汇编器。大立即数 `li` 原文打印，由本工具链汇编器
   按 §16.3/§16.4 消解 literal 槽。
7. **全局变量不发射数据定义**：项目 P0 汇编器语法不支持 `.data/.word/
   .quad/.space` 等数据指令（仅接受 `.isa/.text/.globl/.align` 与
   `.bundle/.end`/标签）。因此 AsmPrinter 不输出全局数据；B0 全局访问
   验证用“同名 label-anchor bundle（nop）+ SRM sparse memory init”完成，
   见 `t05_globals`。这验证了 LLVM 全局地址 lowering（`li rX, symbol`）、
   汇编器接受符号、模拟器符号解析与访存语义，但数据段/重定位输出是
   明确缺口（§5 G1）。
8. **未发射 `.align`/`.section`**：同因 P0 汇编器不支持 `.section`；
   `.align` 虽被接受但 inert，且 LLVM 文本路径无指令尺寸信息（L1 §5），
   bundle/节对齐应由未来汇编器/链接器按 section alignment 处理。
9. **未实现 NewPM CodeGenPassBuilder**：clang 23 默认
   `EnableNewPMCodeGen=false`（legacy codegen PM），llc 也走
   `addPassesToEmitFile`，因此 B0 只需 legacy `TargetPassConfig`。
   若显式开启 `-enable-new-pm-codegen`，会因未覆盖
   `buildCodeGenPipeline` 而失败（§5 G3）。
10. **32-bit 线性函数返回寄存器**：B0 的 `t01/t03/...` 测试函数统一
    返回 `long`（i64），避免 P0 模拟器无 ABI 调用者来定义 i32 返回值的
    高 32 位扩展约定；i32 值在寄存器中按 `.w` 语义符号扩展（`add.w`/
    `ld.w` 等），i32→i64 的 sext/zext 由 ISel 显式发射（`add.w` /
    `li+and.d`），与 spec §16.3 一致。
11. **`sel`/`cmp` 固定 p2**：所有比较-选择/比较-分支伪操作展开都用 p2
    （偶 pair 基址），满足 `cmp` 偶 pair 写规则，但未使用通用寄存器分配
    的 PR 类；B0 数据谓词化关闭，属于 L1 baseline 约定内的保守实现。
12. **无 `MCCodeEmitter` / 对象输出**：按 L1 §1.3 选项 (c) 实现文本路线。
    `MCAsmBackend` 为文本流所需 stub（提供占位 ELF target writer 以满足
    `MCAsmStreamer` 构造）；对象输出关闭。

---

## 5. Blocker / Gap 登记（B0 明确不做，后续里程碑）

| 编号 | 缺口 | 当前处置 |
|---|---|---|
| G1 | 全局变量数据段定义（assembler P0 无数据指令）、`.rodata`/初始化数据、literal 槽/重定位文本生成 | 测试用 label-anchor + SRM init 提供初值；真实数据/重定位输出待汇编器/链接器或对象路径里程碑 |
| G2 | 对象/ELF 输出、`MCCodeEmitter`、反汇编器、MCAsmParser | 按 L1 选项 (c) 关闭；`-filetype=obj` 干净报错 |
| G3 | NewPM CodeGen 管线（`-enable-new-pm-codegen`） | 未实现 `buildCodeGenPipeline`；默认 legacy clang/llc 正常 |
| G4 | 数据谓词化、`PredPair` 超寄存器、PR pair 级 spill/reload、`sel` 通用谓词操作数 | B0 仅 `p2` 固定比较+分支/选择伪操作；等待 predication 里程碑 |
| G5 | `@n`（`T0..T15`）与 post-RA bundler、打包、调度 | B0 单操作 bundle、不使用 `@n`；优化层里程碑 |
| G6 | 操作覆盖缺口：`add.c/adc/sub.c/sbc`、`pand/por/pxor/pnot/pmov`、`sel` 独立指令、`ldx/stx`、LR/SC/AMO、原子/fence 语义、`mulhsu`（LLVM ISD 无对应节点） | B0 C 整数子集不产生这些操作；指令未在 TableGen 建模或未选择（`syscall/ebreak/fence/nop` 仅定义占位） |
| G7 | varargs、byval/聚合参数、间接调用（函数指针）、i128、浮点/向量、动态 alloca | ISelLowering 明确 `report_fatal_error` 拒绝（或未合法化）；B0 C 子集不含 |
| G8 | 调试信息（`-g`）、DWARF CFI、异常/栈展开 | `SupportsDebugInformation=false`，`ExceptionsType=None`；不发射 CFI |
| G9 | 调试/测试工程化：LLVM 自带 lit 测试、b0-tests 仍为独立 harness | 按任务约定 B0 仅提供验证证据；lit 化留待后续 |
| G10 | 帧偏移超 imm12 时使用固定 scratch 而非 RegScavenger；未支持动态 alloca/可变栈 | B0 静态帧 + scratch 物化；动态栈特性关闭 |

---

## 6. 复现验证的最小命令序列

```bash
# 1) 构建（若 build 目录已有则跳过 cmake）
cd /home/yanlu/nwisa-llvm
cmake -G Ninja -S llvm -B build \
  -DCMAKE_BUILD_TYPE=Release -DLLVM_ENABLE_PROJECTS=clang \
  -DLLVM_TARGETS_TO_BUILD=NWISA -DLLVM_ENABLE_ASSERTIONS=ON \
  -DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
  -DLLVM_ENABLE_LIBXML2=OFF -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_ZLIB=OFF \
  -DCLANG_ENABLE_ARCMT=OFF -DCLANG_ENABLE_STATIC_ANALYZER=OFF \
  -DLLVM_BUILD_TESTS=OFF -DLLVM_INCLUDE_TESTS=OFF \
  -DLLVM_INCLUDE_EXAMPLES=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
  -DLLVM_INCLUDE_DOCS=OFF -DLLVM_BUILD_DOCS=OFF
ninja -C build -j 32 llc clang

# 2) B0 端到端验证
cd /home/yanlu/nwisa-llvm/llvm/lib/Target/NWISA/b0-tests
python3 run_b0.py
```

预期：cmake/ninja exit 0；`run_b0.py` 输出 14/14 PASS 且 exit 0。
