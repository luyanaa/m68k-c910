# 统一 µISA 规范 v0.2

> 状态：v0.2，2026-12-28。合并 oracle 设计评审（Pass 1 gate，attempt 1）。
> 评审否决/修正已并入：适配器边界、立即数策略、function_id 分层、
> pred/flags 统一操作数、reg_class 扩宽、operand_size/result_mode 扩宽、
> shadow 实现与验证策略。事实依据见 recon/research 文档。

## 0. 实现决策

**D1 — 物理载体 = 表驱动生成的 Verilog-2001 位域宏。**
从第一天起用 Python 表生成器（`core/generator/`，后续扩展）同时产出：
Verilog include、Verilator SV typedef 视图、Python golden 模型偏移。
三处偏移若手写必漂移。宏只作用于简单标识符（Verilog-2001 不允许
`(expr)[hi:lo]`），命名空间 `UISA_*`，带 include guard，禁用 SV 语法。
验证侧可用 SV typedef。

**D2 — Pass 1 shadow 并行，不切换消费者；`` `ifdef UISA_SHADOW`` 门控，
默认构建 netlist 与基线完全一致。**

**D3 — 逻辑寄存器泛化现有 reg32 机制**：temp 是独立 reg_class
（TEMP_INT/TEMP_FP/TEMP_VEC），Pass 1 窗口=1（对齐 legacy index 32），
NWISA 目标 8–16/bundle，Assist Engine 用私有 temp。

**D4 — 适配器边界 = post-split slot 视图**（oracle S1）：
`dec_slot_rv64` 消费 `{重写后 opcode, IR_INST_TYPE, split/role, decode_ctx,
pc/length}`，**不**在适配器内重做 split_long/short/fence 展开。
split/microcode 直接产 µop 是 Pass 2+ 的目标态；Pass 1 把 legacy 伪指令
编码显式映射为语义 function（伪指令表见 §7）。

## 1. 数据结构

### 1.1 macro_t（冷路径，Decode→Commit；47 bit + PC 旁置）

| 字段 | 位宽 | 说明 |
|---|---|---|
| pc_off | 15 | legacy IR_PC 镜像（Pass 1）；全宽 PC 走 pcfifo/Macro Table |
| inst_len | 5 | 字节长度（m68k ≤22、x86 ≤15；NWISA 64B bundle 需复核→候选 6 bit） |
| exception_class | 6 | §4；illegal 的唯一权威位置（µop 不双重表达） |
| exception_valid | 1 | |
| serial_before/after | 2 | |
| privileged | 1 | |
| assist | 1 | |
| restartable | 1 | m68k/x86 部分进度必需 |
| commit_kind | 3 | §commit 策略 |
| control_flow_kind | 4 | §5 |
| isa_meta_ref | 8 | ISA 元数据旁表索引（含原始指令位流入口——mtval/debug 必需） |

合计 47 bit（修正 v0.1 的 ≈40/46 两处错误；机器可读事实源为 core/generator/uisa_spec.py）。
README §3.1 的 `sequential_pc/context_id/fetch_tag` 与本文差异**待 Pass 3
定稿**（全宽 PC/上下文 id 的归属：macro_t vs pcfifo/Macro Table 旁表）。

### 1.2 logical_uop_t（Decode→Rename）

| 字段 | 位宽 | 说明 |
|---|---|---|
| op_class | 5 | §2 |
| function_id | 8 | **canonical 标量命名空间**（整数/访存/分支/系统）；FP/向量/自定义走 ext_func |
| ext_func | 16 | 执行单元微功能旁带（VFPU 现状需 func[19:0]+eu_sel[11:0]，cold/exec payload 承载） |
| src0/1/2 | 3×(4+6+1)=33 | reg_class(4)+index(6)+valid(1) |
| dst | 4+6+1=11 | 同上 |
| pred_src/pred_dst | 2×(4+6+1)=22 | **统一条件/谓词操作数**：class ∈ {FLAGS, PRED, VEC(v0 mask)}；RV64 恒 invalid |
| operand_size | 4 | {8,16,32,64,128,256,512,80,96,rsvd}；向量 = SEW |
| result_mode | 4 | 符号/零扩展、W 截断、merge-preserve、饱和、NaN-box 等 |
| imm | 32 | **per-slot 内联 canonical 立即数**（符号/零扩展/移位在译码时完成） |
| imm_kind | 2 | NONE/INLINE/POOL（POOL 仅 >32bit 逃逸，x86-64/NWISA 配置可 IMM_W=64） |
| pc_src | 1 | 隐式 PC 源需求（AUIPC/link/branch；PC 经 pcfifo 分发，§9） |
| macro_ref | 4 | packet 内 macro 索引（配合 first/连续性不变量） |
| group_seq | 6 | macro 内 µop 序号，跨周期连续（AMO 5 piece 2 周期） |
| first/last | 2 | macro 边界（**不**等于 legacy IR_SPLIT/SPLIT_LAST，映射表见 §6） |
| attributes | 12 | ISA 中性属性位（位分配见 uisa_spec.py 注释）（ordering/exclusive/predicated/move-hint…），细节由生成器分配 |

合计 162 bit/slot（v0.1 为 110；增长来自 oracle 修正与三轮裁决：
ext_func/pred/imm 内联/macro_ref/attributes 12bit。机器可读事实源：
core/generator/uisa_spec.py，本文位宽均为派生引用。）**位宽是预算，由生成器按配置裁剪**（无 FP/向量配置
可裁 ext_func/pred）。热点路径在 physical_uop 层再三分（hot/exec/cold），
logical 层不在时序关键路径上长期存在。

### 1.3 physical_uop_t

src/dst/pred 替换为物理 tag；exec payload ≈ 50–96 bit 承载
op_class/function_id/ext_func/operand_size/result_mode/imm；
cold 路径经 macro_ref → Macro Table。
**立即数随 µop 走**（oracle 否决 per-packet pool：packet 在 IS dispatch 后
消散到 7 个队列，pool 生命周期不成立）。

## 2. op_class / function_id

op_class[4:0] 修订版（oracle S6）：

```
0  INT_ALU     1  INT_SHIFT   2  INT_MUL    3  INT_DIV
4  BITFIELD    5  CMP_TEST    6  SEL_CMOV   7  LEA_AGU
8  LOAD        9  STORE_ADDR  10 STORE_DATA 11 ATOMIC(rsvd,见注)
12 BRANCH      13 BARRIER     14 SYSTEM     15 FP
16 VECTOR      17 PRED_OP(rsvd NWISA)      18–30 reserved
31 ILLEGAL
```

变更与规则：
- **删除 MOVE_MERGE / NOP_ASSIST**：move/merge/MLA 是优化 hint（attributes），
  NOP 是 function 级操作，Assist 是 macro 级 commit_kind。
- ATOMIC 保留待定：RV64 走 LOAD/INT_ALU/STORE/BARRIER 展开，ATOMIC 仅为
  未来单 µop LSU 原子预留；m68k CAS/x86 LOCK 映射在各自插件设计中定。
- CMP_TEST 仅限**只写标志/谓词的比较**；RISC-V slt/sltu 写 GPR，
  属 INT_ALU/CMP_SLT。
- AUIPC/LUI：AUIPC = INT_ALU/ADD + `pc_src=1`（PC 隐式源）；LUI = 立即数
  物化（INT_ALU 功能）；**不**走 SYSTEM/SPECIAL。⚠ Pass 2 物理前提：
  目前 pcfifo PC 只路由到 ct_iu_special（`bju_special_pc`），AUIPC/link 移入
  ALU 管需要新 PC 路由——列入 Pass 2 范围。
- BRANCH 条件码：function_id 子域或 attributes（RV 8、m68k 14、x86 ~16 种）。
- function_id 为 **ISA 中性 canonical 表**（单一事实源）；T-Head pipe 局部
  func/eu_sel 值**不**进入 canonical 命名空间；exotics 走 ext_func/Assist。

## 3. 立即数策略（oracle 否决后定稿）

- per-slot 内联 canonical 值：译码时完成符号/零扩展与移位（U 型 <<12、
  B/J 拼接等），执行单元不再做任何格式提取。
- RV64/m68k 最大有效立即数 32 bit；x86 imm64 / NWISA literal 经 IMM_W=64
  配置或 POOL 逃逸（macro/Assist 旁表索引，非 per-packet）。
- canonical 规范化表（Pass 1 Lane A 的比对基准）：
  pipe0 LUI src1_imm 现状为**未移位 raw** `{44'b0,op[31:12]}`（SPECIAL 单元内
  才移位）；AUIPC/pseudo-auipc 在 special 单元符号扩展规则不同；I-type 64-bit
  符号扩展；pipe2 offset 21-bit；pipe3/4 raw 12-bit。µop 一律输出**语义值**。

## 4. exception_class（ISA 无关分类）

```
0 NONE        1 FETCH_ACCESS   2 FETCH_PAGE    3 FETCH_MISALIGNED
4 ILLEGAL     5 PRIVILEGE      6 ECALL         7 EBREAK
8 LOAD_ACCESS 9 LOAD_PAGE      10 LOAD_MISALIGN
12 STORE_ACCESS 13 STORE_PAGE  14 STORE_MISALIGN
16 ASYNC_BUS  17 INTERRUPT     18 DEBUG        19 ASSIST
```

约定：**illegal 只由 macro.exception_class 表达**（无 µop 或 1 个零操作数
ILLEGAL µop）；exception detail（mtval、原始指令位、m68k SSW frame）走
isa_meta 旁表。插件负责分类→架构 cause 映射。

## 5. control_flow_kind

```
0 SEQ   1 COND_BR   2 JMP      3 CALL     4 RET
5 LOOP  6 DELAY_SLOT 7 ERET    8 TRAP     9 INDIRECT_BR
10 INDIRECT_CALL（RAS 提示区分）
```

## 6. first/last/group_seq 与 legacy 的映射（oracle S5 修正）

- `IR_SPLIT` = 「还有后续 piece」，`IR_SPLIT_LAST = !IR_SPLIT` **仅 split 流内
  有效**；普通指令根本不置 SPLIT_LAST。因此 shadow 断言不得直接比对：
  普通 macro = 单 µop，first=last=1；split macro：first piece first=1/SPLIT=1，
  末 piece last=1/SPLIT=0。
- `IR_SPLIT_NUM` 是向量元数据复用，**不是** group_seq；`IR_IID_PLUS` 是 ROB
  IID 偏移而非序号。group_seq 由监控逻辑按 macro 边界状态机跟踪。
- 跨周期 split（AMO aq+rl 5 piece / 2 周期）：macro_t 复制保持、group_seq
  跨周期连续、flush/kill 后不得有孤儿 continuation。

## 7. Legacy 伪指令编码表（Pass 1 适配器必须显式映射）

| 伪编码 | 来源 | µop 语义 |
|---|---|---|
| `7'b0011111` pseudo-auipc | split_short type0（JAL/JALR link piece） | INT_ALU/ADD + pc_src（写 link 寄存器） |
| `32'h0ff0000f` 合成 fence | split_long AMO/fence 展开 | BARRIER/FENCE（ordering 属性） |
| `32'h01b0000b` 合成 sync | fence 展开（csky sync） | BARRIER/DRAIN |
| AMO 原 opcode 复用（lr/sc/amoload/amoalu/amostore） | split_long，仅靠 INST_TYPE/角色区分 | 按 role 映射 LOAD.excl/INT_ALU op/STORE.excl |

## 8. x0 与隐式操作数规则（oracle 裁定）

- dst.valid = **架构写意图 AND 非零寄存器**（RV：`IR_DST_VLD && !IR_DST_X0`），
  压缩/32-bit 的 legacy vld 怪癖统一canonical化。
- x0 作为**源**保持 explicit valid（class=INT index=0），由 RegisterModel
  映射常量零；不用 valid=0 表示零。
- 隐式操作数必须显式化或标 attribute：PC（pc_src 位）；未来 m68k SP/x86
  rsp/rdx:rax 由各自插件 lower 为显式 src/dst 或进 isa_meta——否则 rename
  依赖分析会漏。

## 9. PC 作为隐式操作数（recon 补充发现）

C910 的 AUIPC 不在译码期拿 PC：SPECIAL 单元从 `bju_special_pc[39:0]` 读
（`ct_iu_special.v:301-363`），分支/auipc 在 dispatch 时经
`iu_idu_pcfifo_dis_inst*_pid` 分配 pcfifo 条目。IR_PC 仅是 15-bit 偏移
（LSU 用）。µISA 化保留此结构：logical_uop 用 `pc_src` 标记需求，
全宽 PC 继续走 pcfifo/Macro Table 旁路。Pass 3 定稿变长 ISA 顺序 PC 机制。

## 10. 验证策略（oracle 修正版）

**Lane A 单元差分 = 正确性引擎与硬门**：
- 比较对象：adapter vs Python golden（权威）+ legacy pipe0/1/2/3/**4**
  decoder（等价参考，含 pipe4！）。pipe6/7 FP/向量 Pass 1 标记 UNSUPPORTED
  并断言约定，不留未验证暗区。
- 激励：全 RV64IMAC 形式 + T-HEAD 自定义 + 压缩形式（高 16 位垃圾扰动）+
  **全部 split/fence 伪指令流** + decode_ctx 变体（fs/frm/cskyee/vill）+
  约束随机非法/HINT 编码 + split 组装配（JAL 拆分、AMO 1–5 piece 跨周期、
  fence 展开）。
- x-aware：legacy decoder 非法时输出 `{N{1'bx}}`，用 iverilog 4-state 比对
  或将 x 作 wildcard；golden 覆盖非法检测（在 ID 而非 RF）。
- 白名单分类计数：(a) 表示法差异（raw vs shifted imm 等）；(b) adapter bug；
  (c) legacy bug/lossy。零未解释 mismatch 才算过门。

**Lane B 集成 = 结构证明（非语义证明）**：
- shadow 仅证：valid/stall/kill 对齐、槽位数、canonical src/dst 一致性、
  class↔INST_TYPE 映射、len/pc_off、grouping/seq/macro_t 一致性、imm 结构
  不变量；baseline 不回归。
- 不可证：function_id/立即数值/异常 detail/PC 重建/ROB 语义（属 Lane A
  或 Pass 2 cutover 后的执行测试）。
- **可观测性**：Verilator 会 DCE 零消费 shadow 链——必须经 monitor 模块/
  debug 端口导出或 public 标注，否则断言看到的可能是空。
- shadow 链规模：Pass 1 仅 ID→IR（≈0.75–0.9 kFF），贯穿 IS 留待 Pass 2
  骨架需要时。
- baseline 只有 2 用例是地板而非套件——Pass 2 cutover 前必须扩充
  （csr/MMU/exception/ISA_FP 等）为 floor suite。

## 11. 迁移顺序建议（oracle Q4 采纳）

Lane A + golden + 扩充 floor suite 完成后，Pass 2 **逐 pipe 增量 cutover**
（A/B trace 比对），不做一次性后端大翻转；shadow 作为结构/布线检查器
随 cutover 逐 pipe 退役。
