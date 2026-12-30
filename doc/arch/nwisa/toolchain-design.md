# NWISA 工具链设计 —— 汇编器 / ISA 语义参照模拟器 / 测试向量策略

> 状态：**v0.2（同步 nwisa.md v0.4.1 语义冻结），2026-12-30**。
> Lane V0-T 设计交付物 + T-SYNC 同步修订。
> 输入：`doc/arch/nwisa.md` **v0.4.1【语义冻结】**（§1–§16 规范——
> 本文档全部"候选/待冻结"标记已按冻结条文关闭，见 §6 SG 关闭表）、
> `doc/arch/pass-vliw0-plan.md`（裁决 R1–R8、R5′）、
> `doc/arch/uop-spec.md` v0.2（µISA 边界）、
> `doc/arch/research/epic-lessons.md`（设计规则 10/12）、
> `core/generator/uisa_spec.py`（机读事实源纪律）、
> `core/tb/golden_run.py` + `core/tb/compare_lanea.py`（差分比对先例）。
>
> 本文档是**设计**，不是实现；不新增代码文件。文中的建议路径
> （`core/nwisa/…`、`smart_run/tests/cases/NWISA/…`）均标记为"建议"，
> 具体落地在实现 lane 决定。
>
> **事实源等级（v0.2 明确）**：语义以 **nwisa.md v0.4.1 §16.4 规范性
> 操作语义表**为唯一权威；本文档 §1.2 操作表是其工具链镜像（机读表
> `nwisa_spec` 必须与 §16.4 对齐生成，冲突以 spec 为准）。
>
> **范围约束（冻结）**：v1 工具链只覆盖 **Base + P + 基本 D**。F/V/M/S/A/H
> 不在 v1 工具链范围内，但本文档的全部接口（操作表、操作数类别、临时窗口、
> 跟踪格式、格式目录接口）按"扩展可增补"设计，不写死 v1 子集。
> **编码未冻结（v1.0 冻结门 §8 Q1 a–g 悬置中）**：汇编器后端编码器、对象
> 格式与测试向量二进制语料全部以**格式目录接口**参数化；前端语法、约束
> 检查器、模拟器执行语义只依赖已冻结语义面（v0.4.1），可在编码冻结前
> 完成后端之外的全部工具链。

---

## 0. 总览与核心设计决策

```
            .nwisa 文本
                │
        ┌───────▼────────┐
        │ 前端 parser    │  语法 → Bundle IR（与编码无关）
        └───────┬────────┘
                │
        ┌───────▼────────┐   合法 bundle 断言自检（§3.1 的核心兑现）
        │ 约束检查器     │◄── nwisa_spec 机读规则表（单一事实源）
        └───────┬────────┘
        ┌───────┴────────┐
        │                │
   ┌────▼─────┐    ┌─────▼─────────────┐
   │ 编码器   │    │ 模拟器（语义参照）│  ← 共享同一 spec 表与合法性规则
   │ (可插拔) │    │ 顺序参照执行      │
   └────┬─────┘    └─────┬─────────────┘
        │                │
   平二进制 / ELF     trace JSONL ──► 差分比较器 ◄── RTL trace JSONL
```

关键决策（后文逐条论证）：

| # | 决策 | 理由 |
|---|---|---|
| D1 | 汇编器=**前端 + 约束检查器 + 可插拔编码器**三段；前端/检查器在编码冻结前完成 | B1/B2/B3 未冻结；约束检查器是汇编器对硬件的核心价值（§3.1 合法性断言由编译器侧静态兑现） |
| D2 | **Bundle IR 是一等中间表示**；模拟器可直接消费 IR，不依赖编码 | 编码冻结前即可验证全部语义；向量生成不必先等编码器 |
| D3 | **机读 spec 表单一事实源**（操作、操作数、寄存器、约束、格式能力接口） | 沿用 `uisa_spec.py` 纪律：汇编器/模拟器/生成器/RTL include 从同一表派生，杜绝手写漂移 |
| D4 | 模拟器 = **bundle 粒度的顺序参照**（非周期精确）；精确异常以 bundle 为原子单位，`@n` 永不进架构状态 | 作为 RTL 与未来 OoO 后端的 golden model；§3.2/§3.4 规则 5 |
| D5 | 差分验证沿用 Lane A 哲学：**独立 golden、JSONL、whitelist 起初为空、非法路径精确一致、>20% 系统偏差预算止损** | `golden_run.py`/`compare_lanea.py` 已证明该纪律有效；NWISA 复用同一比较器骨架 |
| D6 | 测试向量最终由 **spec 机读表 + 生成器**产生，手写汇编仅限早期 smoke 与不可再生的回归锚点 | pass-vliw0-plan §5 风险：模拟器漂移会污染下游 |
| D7 | LLVM 只做**探索界定**：先冻结编码/语义/ABI；baseline 可先发保守 bundle（单操作 group），打包与 `@n` 是优化层 | §3.1 核心推论：bundle 是合法性断言而非执行承诺，OoO 后端吸收延迟 → 编译器无需周期精确调度即可正确，显著降低 Itanium 式停顿风险 |
| D8 | 输出格式分阶段：**IR/平二进制（早期）→ ELF64 对象 + 重定位（编码冻结后）→ 可执行/加载器契约** | 早期验证不等 ELF/ABI；ELF 机器号与重定位模型需外部协调（见 §6 SG-14） |

---

## 1. 汇编器设计

### 1.1 语法规范草案（覆盖全部已冻结语义元素）

设计目标：覆盖 nwisa.md §3.2 的全部元素（bundle 定界、`;;` group 边界、
`@n` 局部引用、谓词、基本操作），同时保持语法小、可机读解析、
可被工具（生成器/LLVM asm printer）稳定输出。**nwisa.md §3.2 的示例是
合法输入，逐字节可接受**（补充可选标签/指示符后）：

```asm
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

#### 1.1.1 词法与布局

| 元素 | 草案 | 说明 |
|---|---|---|
| 注释 | `#` 或 `//` 到行尾 | 汇编器不把注释写入对象 |
| bundle 定界 | 指示符 `.bundle` … `.end` | `.end` 为编译期定界符，对应编码的 bundle 边界；`@n` 生命周期止于此 |
| group 边界 | 独立 token `;;`（可独占一行或跟在操作后） | 等价于 nwisa.md 的 stop/group 边界；跨行 group 合法（空白不敏感） |
| 每行操作数 | 一行一个操作（推荐）；生成器输出保持一行一操作 | 语法上允许多个操作同行（空白分隔），但格式目录可能限制排版，交给编码器 |
| 标签 | `name:` 位于 `.bundle` 之外的顶层 | 标签指向 **bundle 入口**（规则 5：禁止跳入块中间） |
| 寄存器 | `r0`…`r63`（r0 恒零）；谓词 `p0`…`p31`（p0 恒真）；局部临时 `@0`…`@15` | W=16 已冻结（v0.4.1 §14） |
| 立即数 | 十进制/`0x` 十六进制/标签（重定位） | 立即数宽度限制由格式目录能力接口在检查期查询 |
| 指示符 | `.bundle`/`.end`/`.text`/`.globl`/`.align`/`.isa`/`.byte` 等 | `.isa base,p,d` 声明启用扩展（v1 字母表 `base/p/d`；未声明扩展的操作被检查器拒绝） |
| 大小后缀 | `.b`=8 / `.h`=16 / `.w`=32 / `.d`=64 | 与 §3.2 一致的 `<op>.<size>` 形态；纯寄存器操作缺省 `.d`（使 `cmp.lt` 等写法合法） |

#### 1.1.2 谓词语法（P 扩展；v0.4.1 冻结语义同步）

- **guard 前缀**：`(pN) op ...` 表示该操作仅在谓词 `pN` 为真时生效。
  guard 是"选择性谓词化"（规则 10）的显式表达，**不是默认执行模式**。
  **互补谓词由 cmp 对立对写天然提供**（`cmp` 写 pd/pd+1 互补对）——
  汇编器可提供 `(!pN)` 纯语法糖 = guard 用对偶成员 `p(N^1)`（无需
  `pnot` 物化）；糖的有效性取决于程序确实经 cmp 对写生产了该对
  （谓词逻辑单目标写不提供互补保证）——检查器不做此数据流证明，
  属程序员/编译器责任。
- **守卫合法性（R6/v0.4.1 冻结）**：数据写回谓词化仅限白名单
  （整数 ALU add/sub/and/or/xor/not/sll/srl/sra + move）；控制流守卫
  `(pq) jmp/call` 是独立机制（假 = 不转移/不写链接寄存器）。
  guard 谓词依赖规则按 program-order 精确判定（§1.3.2 检查器）。
- 谓词寄存器作为显式操作数：`cmp.lt.d p2, r1, r2` 写**对立对**
  （pd 偶编号 p2–p30；写 p0/奇编号 = 格式级非法，汇编器静态拒绝——
  冻结规则）；谓词逻辑 `pand/por/pxor/pnot/pmov` 单目标。
- 谓词假时语义**已冻结**：不写回、无异常、无副作用（v0.4.1 §12.1）；
  静态合法性判定中守卫写**仍计架构写**（依赖检查不豁免）。

#### 1.1.3 `@n` 局部引用语法

- `@n` 可出现在任何 GPR 操作数位置（源或目的），类别为 `LOCAL_TEMP`，
  对应 µISA 的 `TEMP_INT`（reg_class=3，index=n；nwisa.md §3.2 一对一）。
- 作用域：**bundle 内**，可跨 `;;` group 边界读（§3.2 示例 `@2` 在
  group 2 定义、group 3 读）；**不得跨 `.end`**：`.end` 处所有 `@n` 死亡，
  之后的 bundle 若引用未重定义（或借用上一 bundle 的 `@n`）被检查器拒绝。
- `@n` 只是数据依赖边的命名，**不是架构寄存器**：不进架构状态、不进异常
  保存上下文、不参与调用 ABI。
- 临时语义**已冻结（v0.4.1 §14/§3.2，关闭 SG-05）**：**W=16**（`@0`–`@15`），
  bundle 内 **write-once**（单定义）、program order 先定义后使用、
  仅 64-bit 整数数据、谓词不可为 `@n`。`;;` 边界可跨读不可重写。
  检查器按规则表执行，规则表项与 spec 表同源。

#### 1.1.4 资源类 / D 扩展注解（可选）

- 操作尾可选注解 `{rc=N}`（resource class hint）。按规则 2，
  **硬件可忽略**，汇编器/检查器**不得**依据它做合法性或路由判断，
  仅原样记录进编码器/元数据（若格式目录定义 hint 字段）。
- 基本 D 的 `@n`+`{rc=N}` 已冻结（§14）；其余 D 操作待后续扩展定义（§6 SG-12 参数化）；语法槽位先预留。

#### 1.1.5 地址操作数（v0.4.1 冻结语义同步，关闭 SG-09）

- 访存语法：`ld.<size> dst, [rBase + imm12]`、`st.<size> src, [rBase + imm12]`；
  索引形 `[rBase + rIndex]` 入 Base（`ldx/stx` 变体助记符——**无缩放**，
  T-Head lrb 族先例，缩放由显式移位表达）。基址/索引必须寄存器。
- 大小变体：`ld.b/bu/h/hu/w/wu/d`（`u` = 零扩展）、`st.b/h/w/d`；
  地址更新访存不做 v1。
- **后缀修饰符**（v0.4.1 冻结）：`.be`（BE 数据字节序，取指恒 LE）、
  `.aq`/`.rl`（acquire/release 排序，同 RVWMO）、`.so`（strongly-ordered
  设备访存）——后缀可与 load/store/AMO 组合（`.be` 不适用原子操作）。
  语法形态：`<op>.<sz>[.be][.aq|.rl|.so]`（后缀组合规则入操作表机读字段）。
- 非对齐访存架构允许（模拟器按单操作原子语义执行——拆分是纯微架构
  机制，SRM 不可见）。

### 1.2 操作集（v1 = Base + P + 基本 D；v0.2 同步 nwisa.md v0.4.1 §16.4 冻结表）

> **事实源等级**：nwisa.md §16.4 规范性操作语义表是语义唯一权威；
> 本表是其工具链镜像。机读表（建议 `core/nwisa/spec/nwisa_spec.py`）
> 必须从 §16.4 对齐生成，含扩展归属、操作数签名、守卫合法性、后缀
> 组合、目标 µISA op_class 提示——汇编器/模拟器/生成器共用。

**Base（整数 64-bit + bundle）**

| 类 | 助记符 | 操作数（dst, src…） | 备注 / µISA 目标 |
|---|---|---|---|
| 算术 | `add`, `sub` | `rd, rs1, rs2/imm` | INT_ALU；mod 2^64 环绕无溢出异常 |
| 逻辑 | `and`, `or`, `xor`, `not`（单源 `rd, rs1`） | `rd, rs1, rs2/imm` | INT_ALU |
| 伪操作 | `neg`（=`sub rd,r0,rs`）、`mov`（=`or rd,rs,r0`）、`nop` | — | 不独立分配 opcode；守卫性继承展开形式 |
| 移位 | `sll`, `srl`, `sra` | `rd, rs1, rs2/imm` | INT_SHIFT；量取低 6bit（`.w` 低 5bit） |
| 乘法 | `mul`、**`mulh`/`mulhu`/`mulhsu`** | `rd, rs1, rs2` | INT_MUL；mulh 族仅 `.d`（高位积三件套，v0.4.1 含 mulhsu——v0.1 表缺漏修复） |
| 除法 | `div`, `divu`, `rem`, `remu` | `rd, rs1, rs2` | INT_DIV；边界语义冻结：除零不异常（div 商=-1/全1，rem 余=被除数），INT_MIN/-1 溢出商=INT_MIN 余=0；`.w` 的 INT_MIN=−2^31，结果符号扩展 |
| 访存 | `ld.b/bu/h/hu/w/wu/d`；`st.b/h/w/d`；`ldx/stx` 索引形 | `dst/src, [rBase+imm12]` 或 `[rBase+rIndex]` | LOAD / STORE_ADDR+STORE_DATA；无缩放；地址更新访存不做 v1 |
| 原子 | `lr.w/lr.d`、`sc.w/sc.d`；`amoswap/amoadd/amoand/amoor/amoxor/amomin/amomax/amominu/amomaxu .w/.d` | `lr rd,[ra]`；`sc rd,rt,[ra]`；`amo rd,rt,[ra]` | LD_EXCL/ST_EXCL/AMO 裂化（R8 全族冻结）；必须对齐；`.w` 旧值符号扩展；可带 `.aq/.rl` |
| 控制流 | `(pq) jmp label/imm`、`(pq) jmp rs`（间接）、`(pq) call label`、`ret`（=`jmp r31` 语义糖） | — | BRANCH；每 bundle 至多一个且末 group；无延迟槽；call 链接值=下一 bundle 入口；目标须 bundle 入口（软件保证）/音节对齐（硬件检查） |
| 系统 | `syscall`、`ebreak`、`fence`、`ifence`、`nop` | — | SYSTEM；陷入类每 bundle 至多一个；fence=RVWMO fence rw,rw；ifence=fence.i 等价 |
| 立即数物化 | `li rd, imm`（伪操作——32/64-bit literal 槽由汇编器消解） | `rd, imm64` | literal 槽机制（Q6 冻结方向）；32-bit literal 符号扩展、64-bit 全宽（§16.3c） |

**P（Predicate）**

| 类 | 助记符 | 说明 |
|---|---|---|
| 谓词逻辑 | `pand`, `por`, `pxor`, `pnot`（单源）, `pmov` | PRED_OP（uisa op_class 17 预留）；**单目标**（非对立对）；写 p0=格式级非法 |
| 比较(→PR) | `cmp.<cond>.<sz> pD, rs1, rs2/imm`，cond∈{eq,ne,lt,le,gt,ge,ltu,leu,gtu,geu} | **三显式操作数**；写**对立对** pD/pD+1；pD 偶编号 p2–p30（15 对，写 p0/奇编号=格式级非法）；cond 语义：lt/le/gt/ge 有符号、ltu/…无符号、`.w` 低32位按条件解释（§16.4 M-3 冻结） |
| 选择 | `sel.d rd, pN, rs1, rs2` | **仅 .d、四操作数、无守卫变体**；pN 真取 rs1 假取 rs2；SEL_CMOV 映射 |
| 守卫执行 | `(pN)` 前缀 | 白名单=整数 ALU（add/sub/and/or/xor/not/sll/srl/sra）+ move；访存/sel/cmp/系统一律不可守卫；控制流守卫独立机制；白名单内伪操作继承 |

**显式 carry 链（Base，§12.2 冻结公式）**

| 助记符 | 操作数 | 语义要点 |
|---|---|---|
| `add.c` | `rd, cout, ra, rb/imm` | rd=(ra+rb) mod 2^64；cout=(ra+rb ≥ 2^64) 写谓词 |
| `adc` | `rd, cout, ra, rb/imm, cin` | 含 cin 进位加；cin 读谓词（p0 合法——加 1 正当用法） |
| `sub.c` | `rd, cout, ra, rb/imm` | cout=borrow-out（ra <u rb） |
| `sbc` | `rd, cout, ra, rb/imm, cin` | cout=(ra <u rb+cin) 含 cin 借位 |

carry 载体 = **谓词寄存器**（无独立 CARRY 架构位——v0.4.1 冻结，关闭
SG-02）；cout 单谓词写 p1–p31；**64-bit only**（无 `.w` 变体）。
语法注：carry 操作有两个显式目标（rd + cout 谓词）——操作数签名
含 `PRED_DST` 类别。

**基本 D（Explicit Dataflow）**

| 类 | 草案 | 说明 |
|---|---|---|
| 局部临时 | `@n` 源/目的操作数（`@0`–`@15`，跨 `;;`、bundle 作用域、write-once） | TEMP_INT 窗口；v0.4.1 §14 冻结 |
| 资源类 hint | `{rc=N}` 注解 | hardware-may-ignore；记录用 |
| （其余 D 操作） | 待后续扩展定义（SG-12 保持参数化） | 工具链按扩展描述符表门控，不加硬编码分支 |

**已删除项（相对 v0.1 草案——spec 冻结裁决）**：
`slt/sltu` 不设独立操作（§16.4 注：cmp+sel 两操作序列表达）；
`shl/shr/sar` 更名 `sll/srl/sra`（对齐 RISC-V 惯例与 spec 冻结命名）。

**扩展门控**：机读操作表每条含 `ext` 字段（`base`/`p`/`d`/预留 `f`/`v`/…），
检查器按 `.isa` 声明过滤。新增扩展只需加表项，不改工具代码——
满足"架构不排斥后续扩展"。

### 1.3 汇编器架构与约束检查器（核心价值）

```
.nwisa ──parser──► Bundle IR ──checker──► Legal Bundle IR ──encoder──► object
                       │                      ▲                    ▲
                       │                      │                    │
                 (JSON, 可序列化)        nwisa_spec 规则表      FormatCatalog
                       │                                        (编码未冻结:
                       └──► 模拟器直接执行                        逻辑/临时 provider)
```

#### 1.3.1 Bundle IR（编码无关）

Bundle IR 是设计中的独立中间表示（建议可序列化为 JSON，供模拟器、生成器、
差分工具复用）。每条：

```
BundleIR = {
  label?, bundle_id,
  groups: [ GroupIR, ... ],        # 以 ;; 切分，顺序保留
  isa_set: {"base","p","d"},
}
GroupIR = { ops: [ OpIR, ... ] }
OpIR = {
  mnemonic, ext, guard: PredRef|None,
  suffixes: { be?, aq?, rl?, so? },       # v0.2 新增：冻结后缀修饰符显式字段
  operands: [ {kind: ARCH_REG|PRED_REG|PRED_DST|LOCAL_TEMP|IMM|LABEL|MEM, value, width} ],
  hints: { rc?: int },
  decisions: {...}                  # 可选：检查/编码期附加信息
}
# PRED_DST：谓词写目标（cmp 对立对基址 pd 偶编号 / carry cout / 谓词逻辑目标）；
# 与 PRED_REG（读源，含 guard/cin）区分使检查器 WAW/RAW 展开无需特判。
```

IR 是冻结层：语法改进（助记符别名、注解格式化）只改 parser；编码演进只改
encoder 后端；模拟器与检查器只消费 IR。

#### 1.3.2 约束检查器 —— 汇编器对硬件的核心价值

nwisa.md §3.1：bundle 是**合法性断言**，硬件假设编译器已声明依赖/独立性。
汇编器因此不是"翻译助记符"，而是**在编译期静态兑现硬件假设的守法器**。
检查器与模拟器的运行期解码合法性检查**共用同一规则表**（避免工具间漂移）。

检查项（规则表驱动，每项有稳定错误码供负向测试断言）：

| 组 | 规则（草案） | 说明/来源 |
|---|---|---|
| 结构 | `.bundle`/`.end` 配平；每 bundle/group 非空；无嵌套；标签仅在顶层且指向 bundle 入口 | 规则 5 禁止跳入块中 |
| 扩展门控 | 操作/操作数类别属于 `.isa` 声明集；v1 之外扩展拒绝 | 范围约束 |
| 操作数签名 | 类别、个数、寄存器域（r0–r63、p0–p31）、local temp 索引 < W | 规范一致性 |
| 立即数范围 | 按格式目录能力查询可编码性（早期逻辑 provider 只查架构位宽） | 编码解耦 |
| **依赖正确性**（组内，R6 严格合法性 v0.4.1 冻结，关闭 SG-04/SG-10） | 同一 group 内跨操作：**RAW（program-order 先写后读）非法**；**WAW 非法**；**WAR 合法**；**自读写（同一操作读写同寄存器）合法**。**r0 写不计架构写**（多操作写 r0 不冲突）；多目标操作（cmp 对立对/carry 双目标）按全部目标展开判定；谓词适用完全相同的规则；cmp 对立对**展开后**查 WAW；守卫写仍计架构写（静态判定不豁免） | nwisa.md §3.2(c)/(c1)/§12.1(d) |
| **`@n` 作用域** | 仅在 bundle 内；不得跨 `.end` 使用；program order 先定义后使用；write-once（单定义/bundle，冻结）；索引 0–15；仅 TEMP_INT 64-bit；谓词不可为 `@n` | v0.4.1 §14/§3.2 冻结，关闭 SG-05 |
| **group 边界** | 跨 `;;` 架构寄存器 RAW/WAW **合法且有序**（后者生效——group 间传值唯一合法通道）；跨 `;;` 使用 `@n` 合法；`;;` 不构成内存序点；group 对硬件透明（纯编译器/checker 契约，R6 推论） | nwisa.md §3.2(b)/§11.1-4 冻结 |
| 谓词 | guard 仅白名单操作（数据写回）或控制流操作；guard 操作数必须是 PR；谓词写/读类别合法；**guard 谓词依赖**：同 group 内 program-order 先于 reader 的写 = RAW 非法；program-order 后于 reader 的写 = WAR 合法；读本 bundle 内生产的谓词须生产者在先前 group；bundle 入口已活跃谓词无限制 | v0.4.1 §16.1-7/§12.1 冻结 |
| 控制流 | 每 bundle 至多一个控制流操作且必须在末 group（违例 = 格式级非法）；无延迟槽；分支目标为 bundle 入口（汇编器/链接器保证对齐）；至多一个陷入类操作（syscall/ebreak） | v0.4.1 §16.1/§13.7(iii) 冻结，关闭 SG-06/SG-13 |
| 格式可容纳性 | **调用 FormatCatalog 查询**：存在合法格式容纳本 bundle 的操作数/立即数/group 布局；早期平权 provider 仅检查逻辑上限 | B1/B2/B3 未冻结 → 接口化 |
| 资源类 hint | 语法/范围合法；**不参与任何合法性判断** | 规则 2 |

**依赖正确性规则的设计说明（重要，v0.2 按 R6 冻结重写）**：R6 严格合法性
下，同 group 内跨操作 RAW 与 WAW 一律非法（行为未定义由检查器静态拒绝）；
WAR 与自读写合法且语义平凡正确（顺序 rename/顺序参照天然满足——读到的
是 group 入口值）。**因此检查器的依赖判定不需要任何快照模拟**——它只
验证"不存在非法依赖边"，可见性语义由模拟器执行模型自然实现（§2.1）。
典型报错模式（错误码稳定，供负向测试断言）：

- 同 group 跨操作写后读同架构寄存器（含经展开目标的 cmp/carry 谓词）→ `E_DEP_RAW_SAME_GROUP`；
- 同 group 双写同架构寄存器/同一谓词（含 cmp 对立对展开重叠）→ `E_DEP_WAW_SAME_GROUP`；
- cmp 写 p0/奇编号 pd、谓词逻辑/carry 写 p0 → `E_PRED_ILLEGAL_DEST`（格式级非法的汇编期镜像）；
- guard 不在白名单/访存或 sel 带守卫 → `E_GUARD_NOT_ALLOWED`；
- `@n` 跨 `.end` 引用 → `E_TEMP_OUT_OF_SCOPE`；
- `@n` 读未定义/读前定义/重复定义/索引 ≥16/谓词位写 `@n` → 对应错误码；
- 多控制流/多陷入同 bundle、控制流不在末 group → `E_CF_PLACEMENT`；
- bundle 操作数超格式容量 → `E_FORMAT_NO_FIT`（编码冻结后才可能触发）。

> 检查器实现注意：WAR 合法性依赖 program order——IR 的 op 序即汇编文本序，
> 判定按"先读后写 = 合法、先写后读 = 非法"的方向性执行，不要简化为
> "同 group 同寄存器一读一写即非法"。

#### 1.3.3 解码器（逆向）共享约束

同一规则表也驱动：
- 模拟器的运行期 legality 检查（对恶意/损坏 bundle 返回 `ILLEGAL` 异常，
  对应 uisa exception_class=ILLEGAL；`macro_t.exception_class` 是唯一权威位
  置，见 uop-spec §4）；
- 测试生成器的合法 bundle 构造器；
- 未来 NWISA 解码器 RTL 的规范化合法性断言（v1.0 编码冻结后——§8 Q1 冻结门关闭项提供）。

### 1.4 输出格式与分阶段（推荐）

| 阶段 | 输出 | 内容 | 何时用 |
|---|---|---|---|
| P0 | **Bundle IR JSON** + 可选 listing | 无编码；模拟器可执行；供测试向量/生成器 | 编码冻结前立即 |
| P1 | **平二进制** `*.nwb` + JSON manifest | 每 bundle 多字节流（按临时目录格式目录）；manifest 记符号/bundle 偏移/标签；无重定位（链接期地址固定或加载时） | MVP、早期 RTL/模拟器 |
| P2 | **ELF64 可重定位对象**（`EM_NWISA`）+ 重定位草稿 | `.text`（bundle 对齐）、`.rodata`、`.symtab`、`.rela.text`、`e_flags` 扩展位集 | 编码冻结 + 外部机器号协调后 |
| P3 | 可执行 ELF + 加载契约 | Linux 侧 ELF loader/syscall ABI/signal frame（nwisa.md §7、C4） | 系统集成 |

**P1 manifest（草案字段）**：`{"format_catalog_id": ..., "entry": "main",
"bundle_size_align": ..., "symbols": {"main": {"bundle_index":0,
"byte_offset":0}}, "bundles": [...]}`。让早期测试不依赖 ELF 也能定位入口。

**P2 ELF 与重定位草稿**（编码未冻结 → 全部字段宽度/槽位参数化）：

- `e_machine`：建议 `EM_NWISA`（需向标准注册机构申请/协调；未获批前用文档
  明示的临时私有值，见 §6 SG-14）。
- `e_flags`：扩展位集（bit0=Base、bit1=P、bit2=D、后续扩展递增；仅声明
  **语义**必需集，编码版本随 `e_ident`/ABI 版本或独立 note 约定）→ 支撑
  规则 12 二进制契约稳定与"同二进制跨代运行"（冻结原则 5）。
- 重定位类型草案（最少集）：
  - `R_NWISA_ABS64`：符号绝对地址，落入 literal 槽（B3）。
  - `R_NWISA_BUNDLE_PCREL`：到目标 bundle 入口的相对偏移（目标为标签/bundle）。
  - `R_NWISA_LIT`：literal 槽内容重定位（统一大立即数逃逸槽）。
  - `R_NWISA_ADDR_HI/LO`（可选，若地址物化被拆分）。
- **链接稳定性策略**（规则 12）：未解析符号一律走**固定宽度字段或 literal
  槽**，汇编器不做"因立即数宽度变化而改格式"的链接期松弛（初期禁用 linker
  relaxation）；格式选择在汇编期确定（除非未来显式定义 relax 协议）。
- P2 只依赖 P1 的编码接口与冻结格式目录；**不阻塞前端/模拟器/向量**。

### 1.5 实现语言建议

**Python 3（纯标准库）**，与 `core/generator/*.py`（`uisa_spec.py`、
`golden_rv64.py`、`uisa_gen.py`）一致。理由：

1. **机读 spec 表与生成器的生态一致**：`uisa_spec.py` 已是事实源；NWISA
   的 `nwisa_spec` 表应同样可被 Python 工具直接 import，并生成 RTL include
   （复用 `uisa_gen.py` 表驱动生成模式）。
2. **正确性/可读性优先**：汇编器核心难点是约束检查器的规则表达与报错质量，
   不是吞吐；Python 迭代快、可直写规则测试。
3. **与差分脚手架同语言**：trace 比较器、向量生成器天然同进程/同仓库。
4. 性能不是早期瓶颈；若未来需要，编码器/模拟器可保持同一 spec 表生成 C/Rust
   快速实现（语义定义不复制）。**禁止**为性能 fork 语义（漂移风险）。

### 1.6 编码解耦（B1/B2/B3 未冻结）

编码器后端通过 `FormatCatalog` 抽象访问：

```
FormatCatalog:
  capability() -> {max_ops_per_group, max_ops_per_bundle,
                   imm_ranges, temp_index_max, operand_classes_supported}
  select_format(bundle_ir) -> format_id | NO_FIT
  encode(bundle_ir, format_id) -> bytes
  decode(bytes) -> bundle_ir | ILLEGAL     # 供逆向测试/未来解码器对照
```

- 编码冻结前提供两个 provider：`LogicalProvider`（仅架构上限，用于检查器/
  语义测试）与 `ProvisionalFlatProvider`（V0-T 临时固定布局，仅用于打通
  字节级/vectors 流程，**不承诺最终编码**，标注 `catalog_id="provisional-0"`）。
- V0-E 产出格式目录后，直接实现 `FormatCatalog` 真实 provider；汇编器前端、
  检查器、模拟器零改动。
- 参数化项清单：格式号位宽/布局集、操作数域类别前缀方案、立即数槽位置/
  逃逸、group 边界编码（1 bit/音节或格式属性）、bundle 最大操作数/宽度。
  这些**只**出现在 FormatCatalog 与 spec 的格式表，不写入 parser/checker/模拟器。

---

## 2. ISA 语义参照模拟器设计

定位：**架构精确的顺序参照模型（Sequential Reference Model, SRM）**，
不是周期精确模型，不是流水线模型。它是 RTL 前端/执行语义、未来 OoO 后端
行为以及编译器正确性的**唯一语义裁决者**（golden model）。原则同
`golden_rv64.py`："独立于 RTL，从规范派生，不是 RTL 的 Python 翻译"。

### 2.1 "顺序参照"对 bundle 语义的精确定义

逐 bundle 执行、bundle 内按 IR 的 program order（group 顺序、group 内操作
顺序）求值，**不模拟任何时间/发射宽度/乱序/端口**。算法（规范化伪码）：

```
state = initial_arch_state()               # §2.2
while running:
    B = fetch_bundle(PC)
    validate_legality(B)                   # 共用检查器规则表；非法 → ILLEGAL 异常
    snap = state.clone()                   # bundle 入口架构快照（精确异常用）
    temps = {}                             # 本 bundle @n 环境；bundle 结束即销毁
    staged_mem = []                        # 暂存的 store（group 顺序）
    for g in B.groups:                     # 顺序可见性点
        # group 内所有操作：读取看到"上一 group 提交后"的架构值
        # 以及已定义的 temps（`@n` 显式依赖，可跨 group）
        for op in g.ops:
            if op.guard is not None and not eval_predicate(op.guard, state):
                continue                   # 谓词假：不写回、无异常、无副作用（v0.4.1 冻结）
            vals = read_operands(op, state, temps)
            res  = semantic_eval(op, vals) # 共享语义表：唯一操作语义定义
            write_dest(op, res, state_staging, temps)   # 写架构寄存器或 temps
            if op is load:  staged_mem reads see memory + prior staged commits
            if op is store: staged_mem.append(...)
            on fault: record_fault(bundle_pc=PC, slot=op.index,
                                   class=..., cause=...)   # v0.2：收集而非即时抛出
            on trap (syscall/ebreak): record_trap(slot=op.index, kind=...)
        commit_group(state, state_staging)  # group 边界：架构写可见（按 group 顺序）
    # v0.2 同步（B-5 冻结）：故障优先于陷入
    if faults:                             # 任一故障 → bundle 不提交
        state = snap                      # 架构状态回滚到 bundle 入口
        raise PreciseException(earliest_fault)   # program order 最靠前；返回=重执行入口
    commit_memory(staged_mem)              # 无异常才提交
    state.register_commit(staged_mem, B, snap)
    PC = next_bundle_pc(B, state)          # 顺序下一 bundle，或控制流目标
    if traps:                              # 提交后投递陷入（返回 PC = 已提交的下一入口）
        raise TrapException(return_pc=PC, kind=traps[0])
    temps = {}                            # === .end：@n 全部死亡，永不入架构状态
```

**精确语义要素**：

1. **bundle 原子性 = 精确异常单位（规则 5）**：异常时架构状态恢复到该 bundle
   的入口快照；该 bundle 的架构写与内存写均不可见（store 需 gated/暂存后
   丢弃）。临时 `@n` 从不在快照中——异常只需恢复架构寄存器（§3.2(c)）。
2. **异常定位与陷入/故障交互（v0.4.1 冻结，关闭 SG-07）**：异常记录
   `(bundle_pc, slot_index, class)`；`slot_index` = bundle 内操作的
   program order 序号（**从 0 起计**，literal 槽不计数——SRM 直接消费
   IR，序号即 IR 展平序，跨 group 连续）。多故障同 bundle 报告
   **program order 最靠前**者。**返回点二分**：故障类（load/store fault/
   非法指令/对齐异常等）= 重执行 bundle 入口；同步陷入类（syscall/ebreak）
   = bundle 提交的**下一入口**（含分支生效时的分支目标）。**交互规则**：
   陷入仅当 bundle 无故障类异常且完整提交时才投递（全部架构效应先完成）；
   存在故障 → 故障优先、bundle 不提交、陷入不投递。SRM 实现：先求值完
   整个 bundle 收集 fault 集；有 fault → 回滚到 snap 并报最早 fault；
   无 fault 且有 trap → 提交全部效应（含 next-PC），然后投递 trap，
   记录返回 PC = 已提交的下一入口。
   `uisa_spec` 侧对应 `macro_t.exception_class` + `isa_meta_ref` 保存原始
   bundle 位流/PC（uop-spec §1.1、§4）。
3. **`;;` group 边界 = 可见性点**：group 内读取看到该 group 入口时的架构值
   （不看到同 group 内其它操作的架构写）；group 结束后其写对下一 group 及
   bundle 外可见。显式依赖用 `@n` 表达。**不做 checkpoint 状态机**（Q3 已定）。
4. **`@n` 生命周期**：`@n` 在 bundle 内定义、可跨 `;;` 使用、`.end` 处死亡；
   不写入架构寄存器堆、不进 trace 的架构状态、不进异常上下文、不跨调用。
   模拟器内部仅以 `temps` 字典存在，供调试/映射验证的 detail trace 可选导出。
5. **谓词（v0.4.1 冻结，关闭 SG-08）**：guard 假 → 不写回、无异常、
   无副作用（白名单仅纯寄存器操作，副作用条款自然平凡化）。SRM 中
   假守卫操作**不产生架构写事件**（trace 不记录——与硬件 merge 写回的
   微架构行为等价于架构不写回，§6 注 2）。谓词初值复位为 0，**p0 恒真
   只读**（硬件常数——写 p0 编码即非法，不存在运行时 p0 写路径）；
   谓词依赖/可见性适用统一 R6 规则：guard 读本 bundle 内生产的谓词须
   生产者在先前 group——SRM 按 group 提交点模型自然实现（同组 guard
   读入口值是合法的 WAR 序或非法 RAW，合法性由检查器管，SRM 对合法
   输入的语义唯一）。cmp 写对立对原子生效（pd 与 pd+1 同 group 提交点
   同时可见）。
6. **内存模型范围（v0.2 同步，关闭 SG-09 内存语义部分）**：SRM v1 是
   单 hart 模型——跨地址弱序/`.aq/.rl`/fence 在单 hart program-order
   字节内存视图下**语义平凡化**（不改变可见行为），但**指令本身可执行**
   （fence/ifence = nop 效果，合法操作必须被接受）。**LR/SC/AMO 必须建模**：
   LR 建立保留（记录保留地址+粒度 64B 对齐），SC 检查保留有效性
   （SRM 单 hart 简化：保留仅被自身上下文切换/显式事件失效——单 hart
   模型下 SC 几乎恒成功，但保留语义必须存在以便向量可表达失败路径：
   提供 `sc_force_fail` 测试钩）；AMO 读-改-写作为单原子操作求值。
   非对齐访存按**单操作**语义执行（拆分纯微架构——SRM 无拆分可见性）。
   `.be` 后缀按 BE 解释数据字节序（必须建模——影响字节序语义）。
   多 hart 交互/一致性留 `memory_model` 接口（§2.4）。
7. **确定性**：相同输入 IR/二进制 + 相同初始状态 → 相同 trace，逐字节可复现；
   无时间戳、无随机数。

### 2.2 状态模型

**架构可见状态（异常/上下文保存/比对的对象）**：

| 成分 | 规模/形态 | 说明 |
|---|---|---|
| `GPR` | 64 × 64-bit（`r0..r63`） | **r0 恒零已冻结**（v0.4.1 §15，关闭 SG-03）；写 r0 结果丢弃、不计架构写（依赖判定豁免） |
| `PR` | 32 × 1-bit（`p0..p31`） | 谓词；**p0 恒真只读已冻结**；复位初值 p1–p31=0 |
| `PC` | bundle 地址（64-bit） | 指向 bundle 入口；对齐/fetch 模型随编码 |
| `CARRY` | — | **删除**（v0.2 同步）：carry 载体 = 谓词寄存器（v0.4.1 §12.2 冻结，关闭 SG-02），无独立架构位 |
| `MEM` | 字节寻址空间 | 默认 LE；`.be` 后缀按 BE 数据字节序（冻结）；稀疏页表或平坦数组后端 |
| `RESERV` | LR/SC 保留状态 | v0.2 新增：保留地址/粒度（64B 对齐）/有效位——架构意义仅借 SRM 表达 LR/SC 语义，不进异常上下文 |
| 特权/CSR stub | 可选 | v1 用户态模拟最小集；`mode`/CSR 接口预留（借 RV64 特权面 §7） |

**非架构状态（永不进架构上下文）**：

| 成分 | 生命周期 | 说明 |
|---|---|---|
| `temps[@n]` | bundle 入口创建 → `.end` 销毁 | 每 bundle 窗口 ≤ W；bundle 间无继承；异常/调用不保存 |
| `staged_mem` | bundle 内 → commit/fault | 异常即丢弃（精确异常） |
| `snap` | bundle 内 | 仅实现精确回滚用，不属于架构状态 |

**异常暴露原则**：异常处理程序/`mret`/trap 保存的上下文只含架构状态
（GPR/PR/PC/特权状态）；`@n` 绝不保存恢复。返回点按 v0.4.1 二分：
故障类 = 重执行 bundle 入口；陷入类 = 已提交的下一入口（见 §2.1-2）。
编译器无需为临时间隔安排恢复代码。

### 2.3 跟踪 / 差分比较接口

沿用 Lane A 差分哲学（`golden_run.py` + `compare_lanea.py`）：

- 独立 golden（本模拟器 + spec 表），非 RTL 翻译；
- **JSONL**：每行一个 JSON 对象，字段序固定、紧凑分隔符
  （`json.dumps(..., separators=(",", ":"))`）；输出序号 `idx` 连续、
  输入/输出行数一致；不匹配时 harness 报 **HARNESS ERROR**（比较器现有行为）；
- **分层比较**：
  1. **架构 trace 层**（golden 模拟器 vs RTL 执行）——语义正确性门；
  2. **解码/映射层**（RTL NWISA 解码器输出 `logical_uop_t` vs 独立 golden
     解码表）——字段级比对（同 adapter-vs-golden）；
  3. **非法路径**（illegal bundle/编码）——`exc_vld`/`exc_class` **必须精确一致**
     （对应 compare_lanea.py 第 2 层）；
- **whitelist 起初为空**：每个差异均报告并按 `(field, tag, pattern)` 聚类，
  区分"待裁决 / 表示差异 PROPOSED vs 已裁决白名单"（同 compare_lanea.py）；
- **预算止损**：系统性不匹配 >20% 时输出 top 组而非全量转储（同现有比较器）。

**建议 trace 记录格式**（JSONL，草案）：

```json
// 架构提交记录（每 retired bundle 一条；用于 golden vs RTL 比对）
{"idx":0,"kind":"commit","pc":"0x80000000","bundle":0,"tag":"smoke_add",
 "arch_writes":{"gpr":{"1":"0x1"},"pr":{"2":1}},   # carry 已并入 pr（v0.2）
 "mem_writes":[{"addr":"0x80001000","len":8,"data":"0x..."}],
 "exception":null}

// 异常记录（bundle 原子回滚；仅架构快照恢复）
{"idx":5,"kind":"exception","pc":"0x80000040","bundle":3,"tag":"fault_slot2",
 "bundle_pc":"0x80000040","slot":2,"exc_class":"LOAD_ACCESS",
 "arch_writes":{},"mem_writes":[],"exception":{"bundle_pc":"0x80000040","slot":2}}

// 可选 detail 记录（非架构，仅映射/调试验证；不参与架构比对门）
{"idx":0,"kind":"detail","bundle":0,"op":0,"dest":"@0","value":"0x...",
 "uop_hint":{"op_class":"LOAD","function_id":"LD","size":"B64"}}

// 终止记录（最终架构状态摘要，便于小规模 smoke 断言）
{"idx":N,"kind":"final","pc":"...","gpr":{...},"pr":{...},"mem_hash":"..."}
```

- 架构比对字段：`arch_writes`（gpr/pr——carry 已并入 pr）精确相等、
  `mem_writes` 序列精确相等、异常三元组 `(bundle_pc, slot, exc_class)` 精确
  相等；**trap 记录**（陷入类：kind + return_pc）同样精确比对；最终状态/`mem_hash` 可选。
- `detail` 层（`@n` 值、每操作 µISA 字段提示）明确标记**非架构**，只在
  解码/映射验证时启用；不污染架构 trace，防止 `@n` 误当架构状态。
- 比较器实现建议：复用 `compare_lanea.py` 的框架（解析、计数、分组、
  whitelist/PROPOSED、报告导出 Markdown），替换输入层为 NWISA trace；
  建议路径 `core/nwisa/tb/compare_trace.py`（设计建议）。

### 2.4 实现架构

**第一实现：Python 3 纯标准库参考模型**（正确性/清晰性优先）。

建议包布局（设计建议，未实现）：

```
core/nwisa/
  spec/            # 机读事实源（类似 uisa_spec.py 的角色）
    nwisa_spec.py  # 操作表、操作数、寄存器计数、扩展位、合法性规则表、参数
    formats/       # FormatCatalog 实现（V0-E 冻结后接入；早期 provisional）
  asm/             # parser → BundleIR → checker → encoder
  sim/             # SRM：state.py / execute.py（语义表）/ trace.py / memory.py
  decode/          # golden_nwisa_decode.py（bundle bytes → 每操作 canonical 字段）
  gen/             # 测试向量生成器（spec 表驱动）
  tb/              # trace 比较器、harness
```

- **语义表共享**：`execute.py` 的每操作语义函数从 spec 操作表索引；
  golden 解码模型、生成器期望值都引用同一表——**单一事实源**；
- **运行期合法性**：`validate_legality` 直接调用与汇编器检查器同一规则表；
- **内存后端可插拔**：`FlatMem`（小向量）/`SparseMem`（大地址）、可选
  watchpoints / 半主机 I/O（后续）；
- **快版本路径**：若向量规模需要，由同一 spec 表生成/编译 C/Rust 模拟器
  实现（同 `uisa_spec.py`→RTL include 生成模式）；**不复制**语义逻辑，
  快版本通过"同一向量集 golden 结果一致"自证等价。Python 版永远保留为
  语义裁决与可读参考。

---

## 3. 测试向量策略

### 3.1 分阶段

| 阶段 | 来源 | 内容 | 退出标准 |
|---|---|---|---|
| **V0 手写 smoke**（允许） | 手写 `.nwisa` | 语法全覆盖：`.bundle/;;/.end`、`@n` 跨 `;;`、bundle 死亡、guard、SEL、每操作类 1–2 例、最小异常；期望由模拟器产生后**冻结**为回归 | 汇编器接受+模拟器可跑；语法/IR 验证 |
| **V1 定向特征测试** | 手写/生成器模板 | 按操作类与边界：各 size、signed/unsigned、移位边界、mul/div 角、访存对齐/大小端、分支取/不取、group 可见性、`@n` 作用域、谓词、SEL、精确异常（故障槽/回滚）；**负向**：汇编器非法 bundle/编码非法 | 每操作类覆盖矩阵；负向测试逐错误码通过 |
| **V2 约束随机（目标态）** | **spec 机读表 + 生成器** | 合法 bundle 约束随机流 + 非法语料；确定性 seed、manifest 记录生成器版本/参数；期望 trace 由模拟器产生 | "生成即事实源"；CI `regen` 重生成与提交逐字节一致 |

**V2 生成器纪律（沿用 uisa_spec.py 先例）**：

- 生成器**不重写语义**（同 `stimulus_gen.py` 原则）：合法 bundle 由 spec
  操作表/操作数类别/约束规则构造，期望结果一律调用模拟器得到，不在生成器
  里独立算；
- 每条向量目录含 `meta.json`（seed、spec 版本/哈希、生成器版本、用例标签、
  catalog_id），源码/期望可重生成；手改期望即违规；
- 手写向量转化路径：V0/V1 手写例只作为**不可再生的回归锚点**或 smoke；
  任何由手写发现的问题必须回灌为生成器规则/定向模板，避免手写向量扩散；
- 非法语料分两类：(a) 违反合法性规则 → 汇编器应**拒绝**（检查器负向测试）；
  (b) 合法语法但损坏的编码/位流 → 模拟器/RTL 应报 `ILLEGAL`（解码器负向）。

### 3.2 双重用途：解码器 RTL 验证 + µISA 映射验证

同一向量语料对两层实现形成两条验证通道（均复用 Lane A 比较器哲学）：

**(i) NWISA 解码器 RTL 验证（未来前端）**

- 输入：合法/非法 bundle 二进制（来自 V2 语料 + 格式目录覆盖矩阵：每个合法
  格式、每个操作、每类操作数、立即数边界、group 边界位置、`@n` 索引）。
- 对照：RTL 解码器输出（`logical_uop_t` 字段 + 异常）vs **独立 golden 解码
  模型**（`decode(bundle_bytes) -> [op fields]`，从格式目录表派生，非 RTL 翻译）。
- 比较器：字段级 exact + 非法路径 `exc_vld/exc_class` 精确一致；
  whitelist 起初为空；按 `(field, tag, pattern)` 聚类；>20% 系统偏差止损。

**(ii) µISA 映射验证（NWISA op → `logical_uop_t` 正确性）**

- 对每个 NWISA 操作，spec 表给出**预期 µISA 形态**：`op_class`、`function_id`、
  `operand_size`、`result_mode`、`pred_src/pred_dst`、`attributes` 位、
  `pc_src`、temp 表示（`reg_class=TEMP_INT`，index=n）、µop 数目标。
- 依据 nwisa.md §6 的一对一目标与 uop-spec 枚举，检查映射不变量：

| NWISA 形态 | 预期 µISA 映射要点（uisa_spec 枚举） | 约束 |
|---|---|---|
| int ALU/移位/比较 | `INT_ALU`/`INT_SHIFT`/`CMP_TEST`，单 µop | 1 µop |
| mul/div | `INT_MUL`/`INT_DIV` | 1 µop |
| 普通 load | `LOAD` | 1 µop |
| store | `STORE_ADDR`(+`STORE_DATA` 拆分) | 1 逻辑操作 |
| 分支 | `BRANCH`，`pc_src`/control_flow_kind | 1 µop |
| 三源整数/地址更新访存 | 1–2 µop | 允许 1–2 |
| 谓词逻辑/比较 | `PRED_OP`(预留)/`CMP_TEST`；`pred_src/dst` 显式 | P 扩展 |
| SEL/CMOV | `SEL_CMOV` | 规则 10 选择性 |
| `@n` | `reg_class=TEMP_INT`、`index=n`，不出现在 arch reg 映射 | 1:1 |
| bundle | `macro_t` 边界：`group_seq/first/last`、`exception_class`、`isa_meta_ref` | 与 uop-spec §1.1 对齐 |

- 验证方式：(1) golden 映射表 vs RTL NWISA 解码器输出的字段级比对（同 Lane A
  adapter-vs-golden）；(2) 不变量测试：µop 计数、TEMP 类别、异常分类
  （LOAD_ACCESS/STORE_* 等，uop-spec §4）；(3) 映射变更必须同步改 golden 表
  （单一事实源），不允许 RTL 暗区（延续 uop-spec §10 的零未解释 mismatch 纪律）。
- 延迟扩展预留：F/V/M/S/A/H 的映射由扩展描述符驱动表项扩展，不改变通道结构。

### 3.3 与既有 `smart_run/` 用例基础设施的集成

现状（ls 概要）：`smart_run/tests/cases/<类>/<case>/`（如 `ISA/ISA_IMAC/
ct_imac_smoke.s`）以**一目录一用例**组织；`tests/lib/` 提供 `crt0.s`、
`linker.lcf`、`clib`；`tests/bin/Srec2vmem` 做镜像转换；`Makefile` +
`tests/regress/report_gen.pl` 驱动回归与报告；`work/` 存运行产物。

建议复用模式（不复制构建系统，只借组织约定）：

1. **目录形态**：建议 `smart_run/tests/cases/NWISA/<case>/`
   - `case.nwisa`（汇编源；生成用例另含 `meta.json`、`expected.jsonl`）
   - `expected.jsonl`（模拟器产生的期望架构 trace；生成用例可由 `regen` 重建）
   - `meta.json`（seed/spec 版本/generator 版本/catalog_id）
   - 可选 testbench 启动/自检脚本（smoke 可由固定初态 + `final` 记录断言）
2. **两阶段集成**：
   - **模拟器阶段（无 RTL）**：用例由 `nwisa-sim` 跑 `.nwisa`/`.nwb`，与
     `expected.jsonl` 比对（退出码 + 报告，可接 `regress/report_gen.pl` 风格）；
     早期纯语义用例不需要 `crt0`/linker，仅裸状态初态。
   - **RTL 阶段（前端立项后）**：把 `.nwb`/ELF 镜像转 vmem（类比
     `Srec2vmem`，或新增 `nwb2vmem`），以现有 case 目录加载方式跑，导出 RTL
     trace JSONL，再走同一比较器；裸机 NWISA 程序可复用 `linker.lcf` 风格的
     启动布局（在 ABI/ELF 冻结后）。
3. **回归可发现性**：每用例在列表/清单中声明类型（sim-only、rtl、negative），
   预期结果与源码同目录；生成用例用 `make regen` 校验确定性（diff 必须为空）。
4. 不侵入现有 RV64 用例；NWISA 为独立分类，共享的仅目录约定、report 框架与
   镜像转换模式。

---

## 4. LLVM 探索范围（并行轨道，只界定不设计后端）

按裁决 R2：LLVM 后端并行探索，不作为硬件/语义验证阻塞项。以下只给
**启动前置条件、早期探索问题、工程量级**，不设计后端内部。

### 4.1 后端实质性开工前必须冻结的 ISA 面

| 前置面 | 必须冻结的内容 | 未冻结时的替代探索 |
|---|---|---|
| 编码（B1/B2/B3） | 格式目录布局集、格式号、操作数域类别前缀、立即数槽、group 边界位、bundle 对齐 | TableGen 可行性/自定义 encoder vs 文本汇编路径研究；不写死二进制 |
| 操作语义 | Base+P+D 操作集、size/signedness、carry 与谓词语义、异常/故障行为、分支/链接约定 | 用 `nwisa_spec` 机读表做 IR 降低与指令选择实验 |
| ABI 草稿 | 调用约定（保留/易失、帧/栈对齐）、PR 跨调用规则、`@n` 不跨调用、ELF/重定位与 syscall ABI（Q13 开放）、位置无关性 | ABI 纸面草案（nwisa.md §7.2 系统侧骨架 + Q13 裁决）；仅语义级代码生成实验 |
| 工具链链路 | 汇编器可编码 + 模拟器可执行（V0-T 交付后） | LLVM 文本 asm 输出 → 我们汇编器 → 模拟器，形成**编译器正确性闭环** |

### 4.2 建议早期探索问题

1. **TableGen 与 bundle 打包约束的适配性**
   - 标准 LLVM `Instruction` 假设固定宽度单指令；NWISA bundle 是"多操作 +
     格式选择"的容器且**非 Itanium 式槽配额**（规则 2）。
   - 探索选项：(a) 把每种 bundle format 建模为"容器指令"+槽位子操作；
     (b) 只为单操作语义用 TableGen 做 ISel，bundle 成形/编码交给自定义
     post-RA pass + 自定义 encoder；(c) **LLVM 只输出 `.nwisa` 文本**，由
     本工具链汇编器编码（单一编码实现，避开 MC bundle 编码复杂度）。
   - 评估维度：可维护性/演进性（规则 12：新增操作/格式成本）、汇编器/
     反汇编器可生成性、与 LLVM MC 生态的兼容性。**不预设结论**。
2. **调度器与 `@n` 窗口的交互**
   - 关键洞察（§3.1）：bundle 是合法性断言非执行承诺 → **baseline 编译器
     可先发最保守 bundle（每 group 单操作、不用 `@n`）即正确**；打包/`@n`
     是优化层而非正确性前提。探索这能否作为 LLVM 第一里程碑，规避
     Itanium"调度质量决定一切"的陷阱（OoO 后端吸收延迟，规则 1/3）。
   - 具体：bundle/group 在 MIR 中的表示（bundle pseudo / 标记 /
     `MachineInstr::Bundle` 机制评估）；`@n` 作为 bundle-local 虚拟寄存器
     的分配与生命周期；temp 窗口上限 W（8/16）对 regalloc/post-RA bundler
     的约束；从 MachineScheduler DAG 到 bundle 成形的合法性检查（group 内
     RAW/WAW 禁止）；是否仅需 post-RA bundler 而非改调度器；不做固定延迟
     建模。
3. **选择性谓词化**：LLVM if-conversion 对短 if/select 的启发式（规则 10），
   `sel`/谓词寄存器类映射；避免默认全谓词化（Itanium/Mahlke 教训）。
4. **ABI/寄存器压力**：64 GPR 编码与分配、32 PR、显式 carry 跨 IR 的表示；
   大立即数物化路径（literal 槽）；栈/调用约定与 ELF 重定位。
5. **格式选择与代码密度**：编译器是否需参与 bundle format 选择（duplex
   紧缩等），还是全交汇编器后端（本地优化）。
6. **正确性验证闭环**：C → LLVM → `.nwisa` → 汇编器 → 模拟器，对照独立
   规格化结果/差分；复用 V2 向量与 trace 比较器。

### 4.3 工程量级（仅数量级，无虚假精度）

参考：Itanium 编译器生态与 Elbrus VLIW 编译器/二进制翻译的历史教训
（`epic-lessons.md` §1/§2/§6：编译器与调度是主导成本，非硬件）。

| 层 | 量级类 | 说明（数量级） |
|---|---|---|
| MC/汇编-反汇编-编码集成 | **S–M** | 编码冻结后，Base+P+D 的指令定义/编码层：约人月量级（含格式/伪指令后增加）；可被"文本汇编"路线进一步削减 |
| Baseline 正确性后端（单操作 group、无 `@n`、无谓词优化、int+访存+分支+ABI） | **M** | 约数人月到半年量级（单/小团队）；目标跑通 C 子集与系统调用，**不追求性能** |
| 优化层（bundle 打包、`@n` 分配、选择性谓词化、调度质量、格式选择） | **L** | 人年级；主导成本，正是 Itanium/Elbrus 教训所在；因 OoO 后端语义可延后/降级为可选 |
| 生产级完整度（FP/向量化、调试信息、ABI 稳定、跨代兼容验证、运行时/加载器） | **L+** | 多人多年量级 |

结论：**正确性基线（M 类）可在编码/语义/ABI 冻结后独立交付，且不依赖
调度质量**；优化层（L 类）是长期主线而非硬件验证前置。这是 Pass VLIW-0
"先 spec+汇编器+模拟器、LLVM 并行探索"策略的工程依据。

---

## 5. 里程碑排序（工具链交付物与依赖）

| ID | 交付物（设计→实现） | 依赖 | 解除的阻塞 |
|---|---|---|---|
| **T0** | 机读 `nwisa_spec` 表：操作/操作数/寄存器/扩展/约束规则/参数——**从 nwisa.md v0.4.1 §16.4+§12/§14 冻结条文对齐生成**（无临时规则残留） | v0.4.1 语义冻结（✅ 已达成） | 所有工具的共同事实源 |
| **T1** | 汇编器前端：parser → Bundle IR（§1.1 语法）+ listing 往返 | T0 | 可写/可解析 NWISA 汇编；IR 成为共享入口 |
| **T2** | 约束检查器（规则表驱动、稳定错误码、FormatCatalog 能力接口+LogicalProvider） | T0, T1 | **静态合法性门**：把 §3.1 断言变成可执行验证；负向测试可写 |
| **T3** | 模拟器 SRM MVP：bundle 顺序执行、`@n` 生命周期、精确异常、状态 dump/架构 trace（直接消费 IR，**不经编码**） | T0, T1/T2 规则表 | 编码冻结前即可验证全部语义；向量期望值来源 |
| **T4** | 编码器接口 + `ProvisionalFlatProvider`：平二进制 `.nwb` + manifest（§1.4 P1） | T2；临时目录布局（V0-T 自定，非最终编码） | 字节级流程打通；RTL 前端可与字节流对接；V0-E 可替换真实目录 |
| **T5** | 差分比较器 + harness：架构 trace/非法路径比对（复用 compare_lanea 哲学）+ 极小 smoke 向量（V0） | T3（+T4 用于二进制语料） | 语义回归门；RTL/模拟器差分模板 |
| **T6** | 定向特征向量（V1）+ 负向向量（检查器/解码器）覆盖矩阵 | T2, T3/T5 | 每操作类/边界覆盖；解码器开发验证语料 |
| **T7** | 测试生成器 + 确定性/`regen` 纪律 + 约束随机/非法语料（V2） | T0, T2, T3, T5 | **spec 机读生成**目标态；RTL 解码器与 µISA 映射验证语料库 |
| **T8** | 独立 golden 解码表（bytes→canonical op 字段）+ µISA 映射预期表 | T0、T4（格式目录）、`uisa_spec` | 解码器 RTL 验证通道 + NWISA→µISA 映射验证通道 |
| **T9** | 编码冻结后接入真实 `FormatCatalog`（V0-E 产物）；重跑 T4 语料 | B1/B2/B3 冻结（v1.0） | 真正 NWISA 编码；编码器/解码器测试 |
| **T10** | ELF64 对象写出 + 重定位草稿（P2）；符号/重定位测试 | T4, T9（编码冻结）、SG-14 协调 | 链接器、ELF loader、LLVM 对象输出、ABI/系统集成 |
| **T11** | 可执行入口/加载契约骨架与系统侧规格协同（P3） | T10、Q13 ABI 裁决 + nwisa.md §7.2 | 端到端 NWISA 用户程序运行 |
| **L1/L2/L3** | LLVM 并行探索 spike（TableGen/bundler 可行性、文本汇编闭环、ABI 纸面） | 可先于 T9；正确性闭环使用 T3/T4/T5 | 降低编码冻结后的后端试错成本 |

依赖要点：

- **T3 不依赖 T4/T9**：模拟器消费 Bundle IR，故语义验证可在编码冻结前完成
  （呼应 D2/D7）。
- **T2 不依赖真实编码**：检查器的格式适配经 `FormatCatalog` 接口；Logical
  Provider 足以完成语义期检查；真实目录在 T9 接入，前端/规则表不变。
- **T7/T8 可在 T3 后尽早开始**：生成语料反馈 v1.0 编码冻结门（格式覆盖
  需求——§8 Q1(a)–(g)）与 spec 变更评审（若有），形成闭环。
- **LLVM 优化层不阻塞任何里程碑**：M 类正确性基线的启动条件是编码+语义+ABI
  冻结（T9 + Q13 ABI），与 T10 并行即可。

---

## 6. Spec gaps 关闭登记表（v0.2 转置：nwisa.md v0.4.1 语义冻结后的 SG 终态）

> v0.1 的 SG 表登记于 nwisa.md v0.2 时代；v0.4.1 语义冻结后绝大多数已
> 关闭。本表为**关闭状态登记**（每条给出冻结条文指针），不再是开放问题
> 清单。仍开放的仅编码/系统集成类，不阻塞 T0–T8。

| ID | v0.1 缺口 | v0.4.1 终态 | 规格指针 |
|---|---|---|---|
| **SG-01** | Base 操作集未枚举 | **✅ 关闭**——§16.4 规范性操作语义表冻结（含尺寸/有符号/边界行为全定义）；§1.2 已对齐 | nwisa.md §16.4 |
| **SG-02** | carry 载体形态 | **✅ 关闭**——carry 载体=谓词寄存器（无独立 CARRY 位）；`add.c/adc/sub.c/sbc` 精确公式冻结，64-bit only，cout 单谓词 p1–p31 | §12.2 |
| **SG-03** | r0 恒零？ | **✅ 关闭**——r0 硬零冻结；写 r0 丢弃且不计架构写 | §15/§16.4 注 |
| **SG-04** | group 内依赖合法性精确定义 | **✅ 关闭**——R6 严格合法性：跨操作 RAW/WAW 非法、WAR/自读写合法、r0/多目标/谓词展开规则齐备 | §3.2(c)/(c1) |
| **SG-05** | `@n` 细化（W/单定义/类型） | **✅ 关闭**——W=16（`@0`–`@15`）、write-once、先定义后使用、仅 64-bit 整数、谓词不可为 `@n` | §14/§3.2 |
| **SG-06** | 控制流位置/延迟槽/原子单位 | **✅ 关闭**——每 bundle 至多一个控制流操作且末 group（违例格式级非法）；无延迟槽；bundle=原子提交/异常单位；目标=bundle 入口（软件保证+硬件音节对齐检查） | §16.1 |
| **SG-07** | 异常精确模型/返回点/槽索引 | **✅ 关闭**——bundle 原子回滚；最早故障；返回点二分（故障=重执行入口/陷入=提交的下一入口）；陷入/故障交互冻结（故障优先）；slot=program order 序从 0 起 | §13.7 |
| **SG-08** | 谓词假语义/初始值/白名单 | **✅ 关闭**——假=不写回无异常无副作用；p0 恒真只读、余复位 0；白名单=整数 ALU+move（含 not）；守卫写仍计静态架构写 | §12.1 |
| **SG-09** | 内存语义/对齐/BE/地址形式 | **✅ 关闭**——`[base+imm12]`+`[base+idx]` 索引形（无缩放）；非对齐允许（SRM 单操作语义）；`.be` 后缀冻结；fence+ifence 两件套 | §16.2/§11 |
| **SG-10** | `;;` 语义精确定义 | **✅ 关闭**——纯可见性/依赖语义（R6 后 group 对硬件透明）；跨 group RAW/WAW 合法有序；非内存序点非提交单位 | §3.2(b) |
| **SG-11** | bundle/group 容量上限 | **🔄 部分**——逻辑上限参数化保留；架构上限冻结属 v1.0 编码冻结门（§8 Q1(g)，T4 事实帽 13 ops/bundle 参考）；不阻塞 T0–T8（LogicalProvider 按参数运行） | §8 Q1(g)/§17 Q15 |
| **SG-12** | 基本 D 完整定义 | **🔄 参数化保持**——`@n`+`{rc=N}` 已冻结足够 v1；其余 D 操作后续扩展定义 | §14 |
| **SG-13** | 链接约定/分支语义 | **✅ 关闭**——分支条件纯谓词 guard；call 链接值=下一 bundle 入口（候选链接寄存器 r31 随 ABI 文档 Q13 终稿——**ABI 层开放项，不阻塞语义工具链**）；分支偏移 PC 相对字节（基准=本 bundle 起始） | §16.1 |
| **SG-14** | ELF/ABI 标识/机器号 | **🔄 保持开放**——P2 前置协调项；不阻塞 T0–T8 | §17 Q13/系统集成 |
| **SG-15** | 大立即数物化/扩展规则 | **✅ 语义关闭**——`li` 为伪操作（literal 槽由汇编器消解）；32-bit literal 符号扩展/64-bit 全宽/小立即数符号扩展 −32..+31（R5′）/imm12 符号扩展全部冻结；**槽位编码**属 v1.0 冻结门 | §16.3/§8 Q1(c) |
| **SG-16** | 运算边界语义 | **✅ 关闭**——除零/溢出/移位量/mulh 三件套全冻结 | §16.2-3/4/5 |
| **SG-17** | 非法 bundle 架构行为 | **✅ 关闭**——格式级非法（decoder 必须报 ILLEGAL）vs 依赖级非法（行为未定义、checker 静态拒绝）二分冻结；运行期解码器仅对格式级负责 | §13.8 |

**结论**：v0.1 的 8 项"阻塞"缺口（SG-02/04/05/06/07/08/10/17）全部关闭；
剩余开放项均为编码/ABI/系统集成类（SG-11/12/13-ABI/14），按设计不阻塞
T0–T8 语义工具链。工具链实现 lane 可全文按冻结语义实施，无临时规则残留。

---

## 附：与其他文档的接合点

- **spec（已闭环）**：v0.1 的 §1.2 操作表草案与 SG 列表已全部回灌 nwisa.md——
  v0.4.1 语义冻结达成（SG-01…17 关闭登记见 §6）；本文件 §1.2/§2 已反向
  按冻结条文同步，后续 spec 演进走 oracle 复审+版本升级程序。
- **V0-E**：本文件 §1.6 的 `FormatCatalog` 接口是编码评估产物的消费接口；
  §3.2 格式覆盖矩阵是 V0-E 原型译码器验证语料的需求来源。
- **µISA/硬件 lane**：§3.2(ii) 映射不变量与 uop-spec §2/§4/§6 枚举对齐；
  bundle≈`macro_t`、group_seq/first/last、`@n`↔`TEMP_INT` 为交叉验证锚点。
- **既有验证**：`core/tb/golden_run.py` + `compare_lanea.py` 的"独立 golden、
  JSONL、空 whitelist、非法路径精确一致、预算止损"纪律是 §2.3 比较器的直接先例。
