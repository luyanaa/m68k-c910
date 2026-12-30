# NWISA ABI 规范（v0.1 草案）

> 状态：**草案（2026-12-30）**。本文件定义 NWISA（v1 = Base + P + 基本 D，
> 64-bit）的用户态函数调用约定、栈帧、系统调用、ELF/重定位、信号帧/调试/
> 上下文切换，以及汇编器与 LLVM 后端的实施契约。它是 LLVM 后端
> `CallingConv.td` / `CalleeSavedRegs` 的编写输入，也是未来内核/libc 移植
> 的参考。
>
> **输入与层级**：
> 1. `doc/arch/nwisa.md` **v0.4.3【语义冻结】**——规范权威（§7.2 系统侧骨架、
>    §11 内存序、§13.7 陷入/故障、§16.1 控制流、§16.3 操作数通则、§12/§14 谓词
>    与 `@n`）。本文档任何条款与 spec 冲突，**以 spec 为准**。
> 2. `doc/arch/pass-vliw0-plan.md` Q13-1 / Q13-2 / Q13-3（2026-12-30 用户裁决）——
>    本 ABI 的冻结核心。
> 3. `doc/arch/nwisa/llvm-exploration.md`（L1）§3/§4——LLVM 侧寄存器类、
>    谓词与调用约定要求。
> 4. `doc/arch/nwisa/toolchain-design.md` v0.2——汇编器语法/伪操作/ELF 草稿。
>
> **标注约定**：
> - `【Q13】` = 2026-12-30 用户裁决 / spec v0.4.3 已冻结项，**不可更动**；
> - `【spec】` = nwisa.md v0.4.3 冻结语义；
> - `【推荐】` = 本文档起草的建议（附一行理由），待复核后冻结。所有
>   Q13 未覆盖的 ABI 细节都显式标为 `【推荐】`，不冒充已裁决项。

---

## 1. 范围与文档关系

本文档覆盖 **v1（Base + P + 基本 D）** 的整数/指针 ABI：LP64（64-bit 指针/
`long`/`size_t`）、ELF64、小端默认（`.be` 是访存后缀而非全局大端模型）。
不覆盖：F/V/M/S/A/H 扩展、`@n` 的跨调用语义（见下）、C++ EH/unwind、动态链接、
TLS、内核态函数调用约定（仅 syscall 边界与上下文切换契约）。

- **对 LLVM 后端**：§3/§4/§5/§11 是 `CallingConv.td`、`CalleeSavedRegs`、
  `getReservedRegs`、`NWISAFrameLowering` 的直接输入。
- **对内核/libc**：§6（syscall）、§7（ELF）、§8（signal/ptrace/上下文）、
  §5（栈帧）是系统调用与进程管理契约。
- **对汇编器**：§10 给出伪操作与调用序列模板；ABI 约束依赖汇编器已有的
  约束检查器（toolchain-design §1.3.2）静态兑现。

---

## 2. 数据类型与对齐

### 2.1 标量尺寸

| NWISA 尺寸后缀 | 位宽 | 字节 | C 对应（LP64） | 自然对齐 |
|---|---|---|---|---|
| `.b` / `.bu` | 8 | 1 | `char`/`bool` | 1 |
| `.h` / `.hu` | 16 | 2 | `short` | 2 |
| `.w` / `.wu` | 32 | 4 | `int` | 4 |
| `.d` | 64 | 8 | `long`/指针/`long long` | 8 |

- 基础位宽 64-bit【spec §4】；指针 64-bit（LP64）；寄存器宽度 64-bit。
- **字节序**：默认 LE；`.be` 后缀仅改变单条 load/store 的数据字节序解释，
  取指一律 LE【spec §11.3】。ABI 层面**不存在 BE 数据模型**（`.be` 是显式
  访存原语，不是进程级字节序）。DataLayout 固定为 LE（L1 §6.2）。
- `.w` 运算结果符号扩展至 64-bit 写回；32-bit literal 符号扩展至 64-bit，
  64-bit literal 全宽；小立即数 6-bit 字段符号扩展（域 −32..+31）【spec §16.3】。

### 2.2 对齐规则

- **对齐定义**：地址 ≡ 0 (mod 访问尺寸)【spec §11.3】。
- 对齐 ≤8 字节访存**单副本原子**；非对齐访存架构允许但硬件拆分、有性能惩罚、
  且不保证单副本原子性【spec §11.3 / §16.2-2】。编译器按自然对齐摆放数据；
  ABI 不做"非对齐类型"约定。
- **聚合（struct/union/数组）**：对齐 = 成员最大自然对齐；尺寸不自动补齐到
  对齐（但作为参数/返回值打包规则见 §4）；布局遵循常规 C psABI 填充规则。
- **栈对齐**：`sp`（r30）在**所有时刻** 16 字节对齐（`sp ≡ 0 mod 16`）【Q13-3】。
  推论：任何调用点、任何陷入/异常投递点都满足 16B 对齐；函数帧尺寸是 16 的
  倍数；栈上参数区向上补齐到 16B。
- **栈上参数槽**：每槽 8 字节、8 字节对齐；聚合按自身对齐但槽宽向上取整到 8。
- 16B 对齐为未来 F/V 扩展的 16 字节对象/对齐访存预留了自然基座【推荐】。

---

## 3. 寄存器约定

### 3.1 GPR 分区（r0–r63）【Q13-3】

| 寄存器 | ABI 角色 | 跨调用保存方 | 依据 |
|---|---|---|---|
| `r0` | 硬零（hard zero），写丢弃、恒读 0、不可分配 | — | Q13-3 / spec §15 |
| `r1`–`r8` | 参数/返回值寄存器（volatile） | caller | Q13-3 |
| `r9`–`r16` | 易失临时（volatile temporaries） | caller | Q13-3 |
| `r17`–`r28` | callee-saved | callee | Q13-3 |
| `r29` | `fp` 帧指针（callee-saved 角色） | callee | Q13-3 |
| `r30` | `sp` 栈指针（callee-saved 角色，16B 对齐恒成立） | callee | Q13-3 |
| `r31` | `ra` 链接寄存器（volatile 角色，见 §4.4） | caller | Q13-3 / Q13-1 |
| `r32`–`r47` | 易失临时（volatile temporaries） | caller | Q13-3 |
| `r48`–`r63` | callee-saved | callee | Q13-3 |

**关键说明**：

- `r0` 是**架构冻结的硬零**：写 r0 结果丢弃且不计架构写（不参与 RAW/WAW 判定）
  【spec §3.2(c1)/§15】。任何 ABI 机制不得把返回值写 r0（v0.3.1 草案写 r0 已
  作废【spec §7.2】）。LLVM 侧必须进 `getReservedRegs`（见 §11）。
- **r1–r8 的角色细分**【Q13-3】：整数/指针类参数第 1–8 个依次进 r1–r8；单一
  返回值在 r1；64-bit 成对/128-bit 返回值在 r1(+r2)（§4.2）。
- **r8 双重角色**：函数调用 ABI 中 r8 是第 8 个参数寄存器；syscall ABI 中 r8 是
  **系统调用号**（Q13-2，§6）。两者由指令区分（`call` vs `syscall`），不冲突；
  syscall 的参数只用 r1–r6（§6）。
- **r29/r30 的"callee-saved 角色"**：值是跨调用不变的（callee 若改则恢复），
  但它们的语义由帧约定固定（sp/fp），不是普通可自由分配的保存寄存器。
- **r31 的"volatile 角色"**：`call` 硬件隐式写 r31 = 下一 bundle 入口地址【Q13-1】；
  因此任何在调用点仍需要返回地址的函数（非叶函数）必须先把 r31 存到栈上；
  叶函数无需保存 r31（不被 `call` 覆写）。

### 3.2 谓词寄存器（p0–p31）【Q13-3】

| 谓词 | 角色 | 依据 |
|---|---|---|
| `p0` | 恒真只读（写 p0 = 格式级非法），无条件执行锚点 | spec §12.1 |
| `p1`–`p31` | **全部 volatile**（v1）；跨调用不可依赖 | Q13-3 |

- **PR 全易失的裁决理由**（Q13-3，L1 §4 证据）：NWISA **没有 GPR→PR 的任意
  move，也没有谓词的内存 load/store**；唯一 GPR→PR 路径是 `cmp`，而 `cmp`
  **恒写偶/奇互补对**（pd 必须偶编号 p2–p30，+1 为互补写）【spec §12.1】。
  因此把谓词做成 callee-saved 的保存/恢复代价不成比例地高——需 `sel` 读成 GPR
  +`st`、恢复时用 `cmp` 且会覆写对偶成员，故 v1 直接全易失。
- `cmp` 可用对：`p2/p3, p4/p5, …, p30/p31`，共 **15 个可用对**【spec §12.1】。
  `p1` 不能由 `cmp` 写（对基址 p0 非法），但可由 carry `cout` 或谓词逻辑
  （`pand/por/pxor/pnot/pmov`，单目标 p1–p31）写【spec §12.1/§12.2】。
- 谓词假时操作不写回、无异常、无副作用；静态合法性判定仍按"写目标"计
  （守卫写不豁免）【spec §12.1(d)】。

### 3.3 `@n` 局部临时——**非 ABI 项**

- `@n` 仅 bundle 作用域存活（`.end` 即死亡），不入架构状态、不进异常/调用
  上下文、不进 signal frame【spec §3.2/A7/§14】；**永远不是参数、返回值、
  callee-saved 或 caller-saved 的一部分**。
- `@n` 仅承载 64-bit 整数值；谓词/FP/vector 不可由 `@n` 承载【spec §3.2/§14】。
- `@n` 与 `;;`/内存序正交；不参与任何跨调用传值【spec §11.1-6】。

---

## 4. 函数调用约定

### 4.1 参数传递

1. **整数/指针类参数**：按参数顺序，前 8 个整数类参数依次进 `r1`–`r8`；
   第 9 个起溢出到栈（§4.2/§5）。
2. **栈上参数**【推荐】：溢出参数从 `[sp + 0]` 起、按 8 字节槽向上排位（低地址
   对应更靠前的溢出参数）；调用点 `sp` 已 16B 对齐，调用者负责把参数区补齐到
   16 的倍数（理由：RISC-V psABI 惯例，偏移固定且与 callee 无关）。
3. **聚合按值传递**【推荐】：≤16 字节的聚合用至多 2 个整数寄存器（/栈槽）按
   小端字段顺序传递（对齐按聚合自身对齐，最小槽宽 8）；>16 字节聚合**按引用**
   传递——调用者分配临时副本，把指针当整数参数传入（理由：与 RISC-V psABI
   同构，避免无限寄存器需求）。
4. **可变参数（varargs）**【推荐】：实参按普通整数规则传；被调者在 prologue 把
   `r1`–`r8` 溢出到栈上的 register save area；`va_start` 指向该保存区，之后衔接
   溢出栈参数区。`va_list` 的精确布局与 `va_arg` 取值属 libc/编译器契约，v1
   可先按此约定实现（理由：v1 无 FP，无需 FP 保存区）。
5. **浮点/向量参数**：v1 无 F/V，**规则位置预留**——F 扩展将定义独立浮点参数
   寄存器类/返回值规则（§12），本文档当前不分配 FP 参数寄存器。

### 4.2 返回值

- 标量/指针：`r1`【Q13-3】。
- **128-bit / 成对返回**：`r1` + `r2`【Q13-3】；**顺序**【推荐】：`r1` 为低 64 位、
  `r2` 为高 64 位（小端字段序，与 RISC-V `a0:a1` 一致）。
- 聚合返回【推荐】：≤16 字节按值经 `r1`(+`r2`) 返回；>16 字节由调用者提供
  隐藏返回指针（**作为第一个整数参数占用 `r1`**，显式参数相应后移一位）。
- 返回值不受"每个函数必写 r1"约束：无返回值/填充值由调用者按类型解释。

### 4.3 保存纪律

- **Caller-saved / volatile**：`r1`–`r8`、`r9`–`r16`、`r32`–`r47`、`r31`、全部
  `p1`–`p31`（`p0` 恒真除外）【Q13-3】。
- **Callee-saved**：`r17`–`r28`、`r48`–`r63`、`r29`(fp)、`r30`(sp)【Q13-3】。
  callee 若修改 callee-saved 寄存器必须在返回前恢复其值；`sp` 必须在返回时恢复
  到入口值（并保持 16B 对齐）。
- 调用者若在调用点后仍需 `r31` 中的旧返回地址，必须在 `call` 前自行保存
  （典型做法：prologue 存 `r31` 到栈；见 §4.5）【Q13-3/Q13-1】。
- 谓词全易失：调用者不得假设任何 `p1`–`p31` 跨 `call` 存活（§9）。

### 4.4 `call` / `ret` 语义【Q13-1 / spec §16.1-5】

- `call` 硬件隐式写 **r31 = 下一 bundle 入口地址**（本 bundle 起始 PC + 本
  bundle 字节长；变长编码下由译码得出）。`call` 编码**无 rd 字段**，链接目标
  寄存器 r31 是架构冻结契约，非软件约定。
- `ret` 是 `jmp r31` 的语义糖；也可直接写 `(pq) jmp rX` 做间接跳转。
- 分支/跳转偏移：PC 相对**有符号字节偏移**，基准 = **本 bundle 起始 PC**，
  范围 ±2GB 档（编码冻结时定夺）【spec §16.1-6】；间接目标为全 64-bit 寄存器值，
  必须音节对齐。
- **谓词守卫的 call**：`(pq) call` 在谓词假时**不转移且不写 r31**
  【spec §12.1/§16.1-4】。
- **bundle 边界由构造保证**：`call`/`ret`/控制流操作每 bundle 至多一个且必须在
  末 group【spec §16.1-1】；函数入口/出口因此**天然落在 bundle 入口**。
  bundle 原子性/精确异常在函数边界处**不产生额外 ABI 约束**——调用点就是
  bundle 边界，故障类异常返回"重执行 bundle 入口"、陷入类返回"下一 bundle
  入口"【spec §13.7】，与调用约定自洽。

### 4.5 典型 prologue / epilogue【推荐】

非叶函数标准帧（`;;` 保证跨 group 传值合法——同 group 跨操作 RAW/WAW 非法
【spec §3.2(c)】）：

```asm
# 入口：sp 16B 对齐，r31 持有返回地址
.bundle
    add.d   sp, sp, -32          # 分配帧（16 的倍数）
;;
    st.d    r31, [sp+0]          # 保存 ra（此函数还需调用）
    st.d    r29, [sp+8]          # 保存 fp
;;
    add.d   r29, sp, 0           # fp = sp（建立帧指针）
;;
    ...
.end

# 返回前
.bundle
    add.d   sp, r29, 0           # 恢复 sp = fp
;;
    ld.d    r31, [sp+0]
    ld.d    r29, [sp+8]
;;
    add.d   sp, sp, 32
;;
    ret
.end
```

- **叶函数**：若不用 callee-saved、不需要局部栈，可**无帧**：直接用 volatile
  寄存器、`r31` 不经 `call` 不被覆写，结尾 `ret`。若叶函数用到 `r17`–`r28`/
  `r48`–`r63` 或需要栈空间，仍须按上述保存/恢复并保持 16B 对齐。
- `fp` 可选：固定帧可只用 `sp` 相对寻址；需要动态栈分配/可变参数/调试回溯时
  使用 `fp`（必须保存/恢复，callee-saved 角色）。

---

## 5. 栈帧布局

- **栈向低地址增长**（`sp` 递减分配）【推荐】（理由：与 RISC-V/常见 psABI 一致，
  立即数负偏移（−32..+31 免费编码）直接可用）。
- **帧结构（以 fp 为锚）**【推荐】：

```
高地址
  调用者的栈上参数区（若有）：[caller sp + 0 ..]
  调用者帧
  ─────────────────────────  ← 调用点 sp（16B 对齐）
  [fp + 8]  保存的 r29(fp)
  [fp + 0]  保存的 r31(ra)
  ─────────────────────────  ← 帧基地址 = fp
  [fp - 8]  局部变量/溢出槽/出参出栈区（向下增长）
  ...
  ─────────────────────────  ← 当前 sp（16B 对齐）
低地址
```

- `fp` 指向保存的 `fp/ra` 区域顶端（本帧基址）；`sp` 随局部空间/出参栈区动态
  变化，但**始终 16B 对齐**【Q13-3】。
- 帧尺寸向上取整到 16 的倍数；出参栈区位于当前 `sp` 处，调用前补齐。
- **Red zone：v1 无**【推荐】。理由：(a) 异常/陷阱/信号投递需在内核栈或信号帧
  写入，若无 `sp` 以下受保护约定，信号帧可能覆写 red zone 内容（Linux 经验：
  红区必须与信号栈模型协同）；(b) 精确异常/陷入返回点与栈状态模型尚未定义
  红区豁免；(c) 收益有限（OoO 后端无寄存器窗口/无延迟槽，叶函数本可无帧）。
  因此编译器不得在 `sp` 以下假设安全写下溢数据；需要局部内存的叶函数必须显式
  调整 `sp`。
- **叶函数优化空间**：无帧叶函数、`sp` 不动的叶函数；即使无帧也不得跨越
  `sp` 以下（no red zone）。
- 系统调用/陷入要求栈对齐恒成立：内核进入点 `sp` 16B 对齐（§6/§8）。

---

## 6. 系统调用（syscall）约定

### 6.1 寄存器与返回【Q13-2 / spec §7.2 / §13.7】

| 项 | 约定 |
|---|---|
| 系统调用号 | `r8` |
| 参数 | `r1`–`r6`（第 1–6 个） |
| 返回值 | 内核写 `r1` |
| 错误编码 | 返回值落在 `[-4095, -1]` 表示错误：`errno = -retval`（Linux/RISC-V 效果等价） |
| 硬件行为 | **硬件不写任何 GPR**；`syscall` 为同步陷入 |

- **错误判定规则**：内核返回 `r1`；若 `r1 ∈ [-4095, -1]`（即 `-4095..-1`），
  用户态把 `retval` 取负作为 `errno`；`r1 ≥ 0` 为成功值。内核须保证正常返回值
  不落入 `[-4095,-1]` 区间（与 RISC-V/Linux 相同约定）。无独立 flags/错误
  寄存器——错误信息完全内联在返回值中。
- **硬件陷入语义**【spec §13.7/§7.2】：`syscall` 是同步陷入类操作，**返回点 =
  下一 bundle 入口**（陷入操作不重执行；若 bundle 内控制流生效则返回点含分支
  目标）；每 bundle 至多一个陷入类操作（`syscall`/`ebreak`）；陷入仅在 bundle
  无故障类异常且完整提交后投递（故障优先）。硬件不保存上下文、不写 GPR；
  保存/恢复由系统软件完成（§8）。
- `syscall` **不是 `call`**：硬件不写 `r31`；返回通过陷入返回机制（非 `ret`），
  因此陷入点处被中断函数的 `r31` 是活的（见 §6.2 保留义务）。

### 6.2 易失/保留约定【推荐】（Q13-2 未覆盖，基于 Q13 提示扩展）

- **内核保证保留**：callee-saved 集合 `r17`–`r28`、`r48`–`r63`、`r29`(fp)、
  `r30`(sp)；**并保留 `r31`**（理由：`syscall` 非 `call`，被中断函数体中的
  `r31` 可能持有其返回地址，内核必须原样恢复）。`p0` 恒真天然保留。
- **内核可 clobber**：`r1`–`r8`、`r9`–`r16`、`r32`–`r47`（易失段），以及
  `p1`–`p31` 全部谓词（理由：与 Q13-3 的 volatile 分区一致，避免内核保存
  昂贵谓词/临时寄存器；用户态跨越 syscall 不得依赖任何 `p1`–`p31` 或 volatile
  临时值，除 `r1` 返回值外）。
- **用户态契约**：跨越 `syscall` 仅可直接依赖返回值 `r1` 与保留集合；`sp` 保持
  16B 对齐。
- 注：`r8` 既是 syscall 号（输入）也属易失段（可被 clobber）——调用号不保留。

---

## 7. ELF 与重定位

### 7.1 ELF 对象骨架【spec §7.2 / toolchain-design §1.4 D8】

- **ELF64**、小端（默认 LE）；`e_machine` 使用 **`EM_NWISA`**——正式机器号获批
  前使用 **OS-specific/私有范围占位值**并在文档/note 中明示（toolchain-design
  SG-14）；`e_flags` 记扩展位集（bit0=Base、bit1=P、bit2=D，后续递增）支撑
  二进制契约稳定（冻结原则 5）。
- 代码节 `.text`、只读数据 `.rodata`、符号表 `.symtab`、重定位 `.rela.*`。
- **bundle 对齐经 section alignment 表达，不用重定位**：
  - 汇编器把 bundle 边界对齐要求写为节对齐/section alignment 属性；
  - **链接时义务**：链接器必须保持 bundle 入口对齐、标签指向 bundle 入口
    （`label:` 位于 `.bundle` 外的顶层【toolchain-design §1.1.1】）；硬件仅检查
    32-bit 音节对齐，**"对齐但非真实入口"的跳转属软件禁止义务（UB）**
    【spec §16.1-3】，由汇编器/链接器保证；
  - 目标为 bundle 入口的绝对/相对地址必须落在 bundle 起始地址。

### 7.2 最小重定位集【spec §7.2】

| 重定位类型 | 语义 | 适用字段/槽 |
|---|---|---|
| `R_NWISA_ABS64` | 符号绝对地址（64-bit） | 64-bit literal 槽 / 数据指针 |
| `R_NWISA_ABS32` | 符号绝对地址（32-bit，符号扩展/截断按字段语义） | 32-bit literal 槽 |
| `R_NWISA_PCREL32` | PC 相对 32-bit 有符号字节偏移，`S + A - P`，基准 P = 当前 bundle 起始 PC | 分支目标字段 / literal 槽 |
| ~~`R_NWISA_PCREL26`~~ | **退役**（E-4，v1.0 编码冻结后清理 2026-12-30）：分支目标编码冻结为 width=0 32-bit literal（§16.1-6/DLC-23），±2GB 全程由 PCREL32 承载，26-bit 短分支档无编码载体 | — |

- **分支偏移语义**【spec §16.1-6 + v1.0 编码冻结 DLC-23 落章】：PC 相对**有符号
  字节偏移**，基准 = **本 bundle 起始 PC**；宽度冻结为 **32-bit literal（width=0）**
  ——范围 ±2GB，由 `R_NWISA_PCREL32` 唯一承载；width=1 64-bit literal 分支目标 =
  格式级非法。
- 遗留工具链草稿中的 `R_NWISA_LIT`（literal 槽内容重定位）与可选
  `R_NWISA_ADDR_HI/LO`（拆分地址物化）【toolchain-design §1.4】可在编码冻结后
  并入实现清单；§7.2 的冻结最小集为 ABS64/ABS32/PCREL32（PCREL26 已退役）。
- **链接稳定性**：未解析符号走**固定宽度字段或 literal 槽**；初期禁用链接期
  松弛（linker relaxation），格式选择在汇编期确定【toolchain-design §1.6】；
  `li` 的 64-bit 立即数由汇编器用 literal 槽 + 上述重定位消解。
- 位置无关/动态链接（GOT/PLT/TLS）不在 v1 最小 ABI 内（§12）。

---

## 8. signal frame / ptrace / 上下文切换【spec §7.2 展开】

### 8.1 信号帧（signal frame）

架构上下文 = **GPR × 64 + PR × 32 + PC（bundle 对齐）+ fault-slot/异常元数据**；
**不保存任何 `@n`**（`@n` 在 bundle 边界已死亡，无架构可见性，A7）【spec §7.2/A7】。

- 建议布局（ucontext 风格）【推荐】：
  - `gpr[0..63]`：64 × 8B = 512B；
  - `pr`：32 bit（可存为 32-bit 位图，若按 32 个 1-bit 字段则逐项按 1 bit/饱满
    存储，实现自定）；
  - `pc`：8B，**bundle 入口对齐**；
  - `fault metadata`：`bundle_pc`、`fault slot index`（program order 序号，
    从 0 起）、`exception cause` / `isa_meta`（fault slot/cause 由硬件以
    `isa_meta_ref` 旁表机制报告【spec §13.2】）。
- **PC 恢复语义**：故障类异常返回点 = 重执行 bundle 入口；同步陷入类返回点 =
  提交的下一 bundle 入口【spec §13.7】。信号帧记录的 `pc` 即应恢复的架构 PC，
  须为 bundle 入口地址。
- 无 `@n` 字段、无独立 CARRY 字段（carry 就是谓词，已含在 PR 中）【spec §12.2】。
- 信号栈/信号帧由内核在进程栈（或专用信号栈）上构造；信号帧的 `sp` 写入需
  尊重 §5 的 no-red-zone 约定与 16B 对齐。

### 8.2 ptrace / 调试

- debug 借 **RISC-V Debug 体系**；NWISA 视角**仅需暴露 GPR / PR / PC**
  【spec §7.2】。
- 不暴露 `@n`（非架构状态）；无 flags 寄存器/无独立 carry 状态可暴露。
- 写入 `pc` 必须为合法 bundle 入口并音节对齐（写入非入口/非对齐属 UB，调试器
  须遵守）【spec §16.1-3】。

### 8.3 上下文切换

- 内核线程/进程切换保存/恢复完整架构状态：**GPR × 64、PR × 32（含 p0 的恒真
  语义无需存但可按位图存）、PC + 特权/CSR**；**不保存 `@n`**。
- 保存所有 GPR 意味着函数调用 ABI 的 volatile/callee-saved 细分与上下文切换
  无关（切换保存全集）；但 `sp` 的 16B 对齐必须在切换点保持。
- 异常/上下文保存只含架构状态（GPR/PR/PC/特权状态）；`@n` 绝不保存恢复
  【spec §7.2/§13.7】。

---

## 9. 谓词纪律细化

- **无 flags 寄存器**【spec §12】。所有条件信息（比较结果、carry）只存在于
  **谓词寄存器** `p0`–`p31`。因此谓词的跨调用存活问题与"条件能否跨调用"是
  同一问题——答案是不能（v1 PR 全易失）。
- **跨调用点**：任何 `p1`–`p31` 的值在 `call`（以及 `syscall`）之后**不可依赖**；
  调用者若需要在调用后使用某条件，必须在调用后**重新 `cmp`** 生成。唯一跨调用
  稳定的谓词是 `p0`（恒真只读，架构常数）。
- **cmp + 分支/call 重算模式**：`cmp` 生产谓词，消费该谓词的 guard/分支/call
  必须在**后续 group 或后续 bundle**（同 group 内 program-order 后读该谓词 =
  同 group RAW 非法；guard 读 bundle 入口已活跃谓词合法）【spec §16.1-7/§3.2(e)】。
  典型写法：一个 bundle 做 `cmp`，下一 bundle 做 `(pN) call`/`(pN) jmp`。
- **对立对作为单元**：`cmp` 原子写 `p<偶>`/`p<偶+1>` 互补对【spec §12.1】。
  跨调用时整对同时失效（全易失），不得只依赖/保存其中一员；`pnot` 可物化求反
  但不提供"跨调用恢复"；`(!pN)` 仅是汇编语法糖（guard 用对偶成员，前提是该对
  确经 `cmp` 生产，程序员/编译器责任【toolchain-design §1.1.2】）。
- **carry 谓词**：`add.c/sub.c/adc/sbc` 的 `cout` 是单谓词写（p1–p31）；多精度链
  的 carry 必须走架构谓词（`@n` 不能承载谓词【spec §12.2】），因此**跨调用点的
  多精度链若中间有调用，carry 同样丢失**，需在调用后重算或提前物化——与 PR
  全易失一致。
- **守卫与调用**：`(pq) call` 假守卫不转移、不写 r31；被消费的 guard 谓词必须在
  bundle 入口已活跃（不能在同 bundle 同 group 生产）。

---

## 10. 汇编器层面的 ABI 实施要点

- **伪操作**【spec §16.4】：`li rd, imm64`（literal 槽 + `ABS64/ABS32` 重定位
  消解 32/64-bit 立即数，符号扩展按 §16.3）；`neg rd, ra` = `sub rd, r0, ra`；
  `mov rd, ra` = `or rd, ra, r0`；`nop`；`ret` = `jmp r31`。伪操作不独立分配
  opcode，守卫性继承展开形态（白名单内）。
- **硬零的利用**：`r0` 硬零使 `mov`/`neg` 合法且免特殊编码；汇编器/检查器须
  接受写 r0（结果丢弃、不计架构写）。
- **守卫与括号糖**：`(pN) op` guard 前缀；`(!pN)` 语法糖映射到对偶成员
  `p(N^1)`（依赖 cmp 对写前提）。
- **约束检查器必须兑现的 ABI 相关规则**（toolchain-design §1.3.2）：
  同 group 跨操作 RAW/WAW 非法（含 cmp 对展开、守卫写仍计写）；`@n` 不跨 `.end`；
  控制流每 bundle 至多一个且末 group；分支目标须 bundle 入口；`@n` 仅 64-bit
  整数。
- **调用序列模板**（跨 group 传值必须用 `;;`；`call`/`ret` 位于末 group）：

```asm
# 保存 ra 并调用
.bundle
    add.d   sp, sp, -16
;;
    st.d    r31, [sp+0]
;;
    call    callee
;;
    ld.d    r31, [sp+0]
;;
    add.d   sp, sp, 16
    ret
.end
```

- **返回值/参数装载模板**（整数 8 参）：

```asm
.bundle
    mov     r1, r10
    mov     r2, r11
    mov     r3, r12
    mov     r4, r13
    mov     r5, r14
    mov     r6, r15
    mov     r7, r16
    mov     r8, r17
;;
    call    callee   # 第 9+ 个参数已放在 [sp+0..]
.end
```

- 汇编器负责重定位生成（ABS64/ABS32/PCREL32）与 bundle 入口对齐的
  section alignment 记录（§7）。

---

## 11. 与 LLVM 后端的映射对照表

（对应 L1 `llvm-exploration.md` §3/§4 的 LLVM 侧要求；左侧为本 ABI 条款。）

| ABI 条款 | LLVM 建模 | 证据/先例 |
|---|---|---|
| r1–r8 参数/返回（§3.1/§4.1） | `CallingConv.td`：`CCIfType<[i64], CCAssignToReg<[R1,R2,R3,R4,R5,R6,R7,R8]>>`，溢出用 `CCAssignToStack<8,8>` | RISC-V/ARM `CallingConv.td` 序列先例 |
| 返回值 r1 (+r2)（§4.2） | `CCState::AnalyzeReturn`：`r1` 单值；`i128`/pair 返回 `r1:r2`（custom lowering 或 `CCIfType` 组合） | RISC-V `a0:a1` |
| callee-saved 集合（§3.1） | `CalleeSavedRegs`（`NWISACSR` 组）= `(r17..r28, r48..r63, r29)`；**不含** `r31`（volatile）、`r1..r16,r32..r47` | Hexagon `HexagonCSR` 先例 |
| r0 硬零 + reserved（§3.1） | `getReservedRegs` 含 `r0`；`R0` `isConstant=true`，`GPRNoR0 = (sub GPR, R0)` 可写类，源/目标区分 `GPRNoR0`/`GPR` | RISC-V `X0`/`GPRNoX0`，MIPS 同 |
| sp/fp/ra（§3.1/§5） | `r30`(sp) reserved；`r29`(fp) 在需要帧指针时 reserved，否则作 callee-saved 类；`r31`(ra) 作返回地址寄存器（`Return` 隐式写 ra，`call` 隐式 def ra） | `NWISAFrameLowering`/CallingConv |
| 栈对齐/帧（§5） | `FrameLowering`：栈对齐 16；帧尺寸向上取整 16；无 red zone（`getRedZoneSize()=0`）；`sp` 16B 对齐 | RISC-V 无 red zone、16B 对齐先例 |
| PR 全易失（§3.2/§9） | `PredRegs`（32 个 1-bit，`p0` reserved+恒真）；**PR 不进 `CalleeSavedRegs`**；`p0` 排除可写类（`PredNoP0 = (sub PredRegs, P0)`，写 p0 由 operand class/诊断门控）；cmp 用 15 个偶/奇 pair 超寄存器（`P2_P3`…`P30_P31`，`CoveredBySubRegs=1`） | L1 §3.1/§4.1；X86 `VK1WM`、RISC-V `GPRPair`；ARM `tGPREven` |
| 避免 PR spill（§3.2/§9） | 给 PR 高 `AllocationPriority`/短生命周期；pair 超寄存器 `GeneratePressureSet` 关闭（仅 operand 校验）；若被迫 spill，须自定义 pair 级 `storeRegToStackSlot`/`loadRegFromStackSlot`（`sel`+`st/ld`+`cmp` 对恢复）；baseline 不生成 PR spill | L1 §4.1 事实：无 PR↔GPR move、无谓词 load/store、cmp 恒写对 |
| 显式 carry（§9） | ISel/DAG 合法化模式匹配 `add.c/adc/sub.c/sbc`；carry 走架构 PR（非 `@n`）；baseline 可先支持 i64，`i128` 留待优化层 | spec §12.2；L1 §4.1 |
| `@n` 非 ABI（§3.3） | TableGen 定义 `T0..T15`（非 GPR 类、`isAllocatable=0`、无 ABI/CSR 语义，仅打印 `@0..@15`）；post-RA bundler 做 bundle-scoped 分配；不进 regalloc/不 spill；baseline 禁用 | L1 §2.3/§4；Hexagon `V65Regs` `isAllocatable=0` |
| 大立即数/重定位（§7/§10） | ISel 落 `li` 伪操作 + 符号/literal 槽；输出 `.nwisa` 文本由本工具链汇编器消解重定位 | L1 §4.1/§6 |

**L1 §4 ABI 要求自检**：① `CallingConv.td` 参数序列（r1–r8 + 栈）✅ §4.1/§11；
② `CalleeSavedRegs`（r17–r28,r48–r63,r29；r31 不入 CSR）✅ §3.1/§11；
③ `getReservedRegs` 含 r0（+sp/fp/p0）✅ §3.1/§11；
④ PR 处理（全易失、无 CSR、无 spill、pair 超寄存器、p0 排除）✅ §3.2/§9/§11；
⑤ sp/fp/ra 选型与栈对齐/帧 ✅ §3.1/§5；
⑥ 显式 carry 跨 IR ✅ §9/§11；
⑦ `@n` 非 ABI / TempRegs ✅ §3.3/§11；
⑧ 大立即数 `li` 与重定位 ✅ §7/§10。

---

## 12. 开放项与演进

| 项 | 当前处置 | 演进条件/预留 |
|---|---|---|
| FP（F 扩展） | v1 无 FP；FPR 64×64-bit 编号空间已保留【spec §4/§15】 | 定义独立浮点参数/返回寄存器类与 FP 返回规则；栈对齐可能需提升到 16B（已满足） |
| Vector（V 扩展） | 推迟 | 可变 VLEN 对齐/参数传递规则随 V 定义；16B 栈对齐基座可扩展 |
| Red zone | v1 无【推荐 §5】 | 需与信号栈模型协同后重议（例如专用 sigaltstack 豁免） |
| PR callee-saved 子集 | v1 全易失【Q13-3】 | 若未来出现 PR↔GPR 搬运操作或 pair 级 spill/reload hook，可重估子集 |
| `va_list` 精确布局 | 仅给 register save area 约定【推荐 §4.1】 | libc/编译器共同冻结字段布局 |
| 动态链接 / PIE / TLS | 不在 v1 最小集 | 引入 GOT/PLT/TLS 重定位与地址模型（PCREL32 可支撑 PIC） |
| ~~`R_NWISA_PCREL26` 与 ±2GB 范围~~ | **已消解**（v1.0 编码冻结 DLC-23：分支 width=0 32-bit only） | — |
| syscall `r7` 角色 / 内核 clobber 精确集合 | 本文档 §6.2 给建议 | 内核实现冻结时确认（当前 r7 在 syscall 无角色，属易失） |
| 非对齐/大端 ABI | 无 BE 数据模型；`.be` 是访存原语 | 若未来进程级 BE，另行定义 |

### 记录的 spec 张力（不静默消解）

1. ~~**`PCREL26` vs ±2GB 分支范围**~~：**已消解（v1.0 编码冻结，2026-12-30）**——
   分支目标宽度冻结为 width=0 32-bit literal（DLC-23），±2GB 由 PCREL32 唯一
   承载，PCREL26 退役（见 §7 表格与开放项表注销行）。
   原张力存档：spec §7.2 最小重定位集曾写"PC 相对 32/26（branch 距离）"，
   与 §16.1-6 ±2GB 冻结方向不一致（26-bit 仅 ±32MB）——v1.0 编码冻结以
   width=0-only 裁决后此张力不复存在。
2. **r8 双重角色**（第 8 参数寄存器 vs syscall 号，§3.1/§6）：由指令区分，语义
   不矛盾；但意味着 syscall 最多 6 参数（r1–r6）且 r8 在 syscall 中不是参数。
   已显式记录，无静默消解。
3. **r31 在函数调用 ABI 中 volatile，但在 syscall 边界建议保留（§6.2）**：
   并非矛盾——两套约定由 `call`（硬件写 r31）vs `syscall`（硬件不写 r31、
   返回点由硬件给出）区分；函数调用 ABI 的 volatile 性不否定内核必须保存被中断
   上下文的 r31。该保留项是本文档【推荐】，待内核冻结确认。
4. **fp/sp 的 callee-saved 角色 vs getReservedRegs（§3.1/§11）**：语言 ABI 角色
   与 LLVM 分配器把 sp/fp 保留不分配是不同层次；不矛盾，映射表已注明。

---

> 本文档只覆盖 v1 Base+P+基本D 的整数 ABI；F/V/M/S/A/H 与动态链接留待扩展
> 冻结；任何与 `doc/arch/nwisa.md` v0.4.3 冲突以 spec 为准。
