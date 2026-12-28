# 统一 µISA 规范 v0.1（草案）

> 状态：草案，待 oracle 评审与 Pass 1 实施校准。
> 事实依据：`doc/arch/recon/idu-inventory.md`、`doc/arch/recon/rtu-lsu-cp0-inventory.md`。
> 本文档定义**逻辑接口**；位宽为预算，最终由 Generator 按配置生成。

## 0. 关键实现决策（先行说明）

**D1 — 不用 SystemVerilog struct/interface 做物理载体。**
vendored RTL 为 Verilog-2001 + `\`define` 位域宏风格，且需兼容 iverilog。
µop 容器的物理实现 = ** Generator 生成的位域宏 include 文件**（与现有
`IR_OPCODE`/`IS_OPCODE` 参数风格一致），逻辑上仍按下文结构体理解。
验证环境（Verilator）可另外生成 SV typedef 视图用于断言与参考模型。
运行时 ISA 切换不受影响：位宽按最宽配置生成，运行时切换只是插件选择问题。

**D2 — Pass 1 采用 shadow 并行，不切换任何消费者。**

**D3 — 逻辑寄存器模型沿用并泛化现有「架构寄存器 + 合成临时寄存器」机制**：
C910 已有 reg32 作为 macro 内临时寄存器（`ct_idu_ir_rt.v:835`、
`ct_idu_id_split_long.v:1324`），这与 logical_uop 的语义天然一致，
µISA 把它从「index 32 特例」泛化为**每 macro 一组临时寄存器窗口**。

## 1. 数据结构

### 1.1 macro_t（冷路径，Decode→Commit）

| 字段 | 位宽预算 | 说明 |
|---|---|---|
| pc_off | 15 | 相对 PC 偏移（沿用现有 IR_PC 14bit + 符号/低位惯例，Pass 3 重审） |
| inst_len | 5 | 字节长度（1–22，覆盖 m68k/x86；RV 用 2/4） |
| seq_pc_delta | — | 不单独存，由 inst_len + control_flow_kind 推导（Pass 3 定稿） |
| exception_class | 6 | ISA 无关异常分类（见 §4） |
| exception_valid | 1 | |
| serial_before/after | 2 | |
| privileged | 1 | |
| assist | 1 | 进 Assist Engine |
| commit_kind | 3 | COMMIT_NORMAL/GROUP/PROGRESS/SERIAL/ATOMIC/ASSIST/DELAYED_CF |
| control_flow_kind | 4 | 见 §5 |
| isa_meta_ref | 8 | ISA 元数据旁表索引（SPARC nPC、ARM 状态位等） |

预算合计 ≈ 40 bit + PC 全宽旁置。第一版 RV64 映射中大部分字段为常数。

### 1.2 logical_uop_t（Decode→Rename）

| 字段 | 位宽预算 | 说明 | 现状对应 |
|---|---|---|---|
| op_class | 5 | §2 操作类 | 由 INST_TYPE+opcode 派生 |
| function_id | 8 | 类内功能号 | 目前藏在 RF pipe decoder 的 funct 重译码中 |
| src0/1/2 | 3×(3+6+1)=30 | reg_class(3)+index(6)+valid(1) | IR_SRC*/DST* 现有 6-bit+valid |
| dst | 3+6+1=10 | 同上 | 同上 |
| flag_src/flag_dst | 2×(4+1)=10 | flags 组 id(4)+valid(1)；RV64 恒 invalid | 无（RV 无 flags） |
| operand_size | 2 | 8/16/32/64（log2 编码） | 散落在 size/func |
| result_mode | 3 | 符号扩展/零扩展/饱和/合并等 | 同上 |
| immediate_ref | 16 | Immediate Pool 索引或直接小立即数 | 目前在 RF 从 opcode 重提取 |
| group_seq | 6 | macro 内 µop 序号 | 现 IR_SPLIT_NUM/IID_PLUS |
| first/last | 2 | macro 边界 | 现 SPLIT/SPLIT_LAST |
| attributes | 8 | 端口能力提示之外的 ISA 中性属性 | — |

预算合计 ≈ 110 bit/slot。**对照现状：IR 字 178 bit、IS 字 271 bit
（含 32-bit opcode + 重复元数据）。µop 化后热点路径目标 48–80 bit，
冷路径旁置。**

### 1.3 physical_uop_t（Rename→Execute）

logical_uop_t 中 src/dst/flag 的 class+index 替换为物理 tag（现有 preg 7-bit/
freg-vreg 6-bit），其余字段不变；hot/exec/cold 三分在物理实现上发生在此层：
- hot：tags+ready/age+fu_capability+rob/iid → 发射队列
- exec：op_class/function_id/size/result_mode/imm_ref → payload RAM
- cold：macro 引用 → Macro Table

## 2. op_class / function_id 分配（RV64 首版映射）

op_class[4:0] 首版分配：

```
0  INT_ALU     1  INT_SHIFT   2  INT_MUL    3  INT_DIV
4  BITFIELD    5  CMP_TEST    6  SEL_CMOV   7  LEA_AGU
8  LOAD        9  STORE_ADDR  10 STORE_DATA 11 ATOMIC
12 BRANCH      13 BARRIER     14 SYSTEM     15 FP
16 VECTOR      17 MOVE_MERGE  18 NOP_ASSIST 31 ILLEGAL
```

RV64 映射要点（证明覆盖性，非完整表）：

| RV64 | µop |
|---|---|
| add/addw | INT_ALU/ADD, size=32/64, result_mode 按 W 截断 |
| sll/srl/sra | INT_SHIFT/{LSL,LSR,ASR} |
| mul/mulh/mulw | INT_MUL/{MUL,MULH,MULW} |
| div/rem | INT_DIV/{DIV,REM}±U±W |
| beq/bne/… | BRANCH/BRCC + cond code（cond 作为 function 子域，不占 flags） |
| jal/jalr rd≠x0/x1 | **macro 展开 2 µops**：link（INT_ALU 写 rd）+ BRANCH（沿用现 split_short type0 机制，µop 化后不再伪造 opcode） |
| load/store | LOAD/STORE_ADDR(+STORE_DATA)，size/sign_extend 入 result_mode |
| lr/sc/amo | 沿用多 µop 展开：LOAD.excl / INT_ALU op / STORE.excl / BARRIER，**aq/rl 不再映射为伪造 fence 指令而由 ordering 属性表达**（Pass 6 落地） |
| fence/fence.i | BARRIER/{FENCE,DRAIN,ICACHE_SYNC} |
| csr*/mret/sret/ecall/ebreak | SYSTEM/{SYS_READ,SYS_WRITE,TRAP,ERET} |
| zicsr/zba/zbb 等 | INT_ALU/BITFIELD 扩展 function_id |

## 3. 立即数策略

- 小立即数（≤12 bit 有效位 + 移位量）内联于 immediate_ref。
- 大立即数（U-type、64-bit 合成）进 **Immediate Pool**（每 macro 或每 packet
  索引）。RV64 的 LUI/AUIPC 走 ALU 立即数路径，与现状一致。
- **关键变化**：立即数在 **ID 译码时一次性提取**，不再由 7 个 RF pipe decoder
  各自从 opcode 重新提取（现状证据：idu-inventory §3）。

## 4. exception_class（ISA 无关分类 → ISA 具体 cause 由插件映射）

```
0 NONE        1 FETCH_ACCESS   2 FETCH_PAGE    3 FETCH_MISALIGNED
4 ILLEGAL     5 PRIVILEGE      6 ECALL         7 EBREAK
8 LOAD_ACCESS 9 LOAD_PAGE      10 LOAD_MISALIGN
12 STORE_ACCESS 13 STORE_PAGE  14 STORE_MISALIGN
16 ASYNC_BUS  17 INTERRUPT     18 DEBUG        19 ASSIST
```

ISA 插件负责分类→架构 cause 值映射（RV: mcause 数值；m68k: exception vector
number）。现状 mcause 数值硬编码散落点清单见 recon rtu-lsu-cp0 §3，是
Pass 7 的替换对象。

## 5. control_flow_kind

```
0 SEQ   1 COND_BR   2 JMP      3 CALL     4 RET
5 LOOP  6 DELAY_SLOT 7 ERET    8 TRAP     9 INDIRECT_BR
```

BIU/BJU 预测与 ROB 的 next_pc 语义按 kind 驱动，替代现状
`IS_BJU → pc_offset=0` 的特判（`ct_idu_is_dp.v:2359-2361`）。

## 6. fu_capability（dispatch 用，Generator 编译为端口掩码）

`{int_add,int_shift,int_mul,int_div,bitfield,flag_write,branch,
load,store_addr,store_data,floating,vector}` —— 12 bit 预算。
发射队列选择由「指令类别路由」（现状 INST_TYPE one-hot）改为
「能力匹配」，但 **Generator 把能力集合编译进静态路由逻辑**，
不做周期动态匹配。

## 7. 对现状关键问题的映射答案

| recon 发现的问题 | µISA 方案 |
|---|---|
| opcode 穿透到执行单元（5 次重译码） | function_id/immediate 在 ID 一次译码；Pass 2 切换 RF consumer |
| PC_OFFSET 只支持 16/32bit（halfword 3-bit） | macro_t.inst_len 字节长度 + control_flow_kind；Pass 3 替换 ROB PC 重建 |
| bju_inc_pc 只能 +2/+4 | 同上 |
| x0 硬wired + reg32 特例 | RegisterModel 插件声明 zero-reg 语义与 temp 窗口；Pass 2/3 参数化 |
| AMO 伪造 fence 指令 | ordering 属性化；第一版仍可映射为 BARRIER µop 保持语义 |
| LE 硬连 | memory_op_t.endian；Pass 6 |
| 异常槽 expt_vec 4-bit + mcause 硬编码 | exception_class 抽象 + 插件映射；Pass 7 |
| vector 元数据穿透全线 | isa_meta_ref 旁表；RVV 插件自理 |

## 8. 开放问题（oracle 评审输入）

1. immediate_ref 16 bit 是否够 RV64 最宽场景（64-bit 立即数经 pool）？pool 索引与内联如何复用该字段？
2. flags 域宽度：m68k XNZVC 5 bit + x86 6+ bit；flag_src/dst 用组 id 还是位掩码？
3. temp 寄存器窗口：每 macro 几个？（现 reg32 只有 1 个；REP MOVS/vectorsplit 需要更多）是否独立 reg_class？
4. operand_size 2 bit 只到 64；vector/fp80 如何编码（走 attributes？）
5. shadow 一致性断言的具体策略：哪些信号可逐拍比对（inst_type vs op_class 映射），哪些只能终态比对？
6. Pass 1 shadow 的物理实现：ID 内新增打包逻辑 + 旁路寄存器链 vs 复用 IR 字未用位？（178→271 有空位可蹭，但污染 legacy 布局，倾向独立链）
