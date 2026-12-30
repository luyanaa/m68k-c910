# P2CX 规范编码规则（Pass 2c / lane 2c-A，2026-12-30）

状态：**2c-A 冻结提案**（供 INTEGRATION4 §2/§4/§5 引用）。
本文是 **编码规则（encoding rules）**，不是新的载荷位宽：P2CX 直接复用
P2BX 的 84-bit 布局（`uisa_spec.INTEGRATION3-CONTRACT.md §2` 已冻结）：

```
[4:0]   op_class        [12:5]  function_id     [28:13] ext_func
[32:29] operand_size    [36:33] result_mode     [68:37] imm
[70:69] imm_kind        [71]    pc_src          [83:72] attributes
```

所有编码分配以 `core/generator/uisa_spec.py` 为单一事实源；adapter
（`core/rtl/ct_idu_uop_rv64.v`）与 golden（`core/generator/golden_rv64.py`）
必须逐位一致。本文表格覆盖 `doc/arch/recon/rf-pipe-decoder-semantics.md`
§4.2（pipe3）与 §5.2/§5.3（pipe4）的全部操作行。

## 1. 全局分配（新增项均为编码空间加法）

### 1.1 function_id 新增（LOAD 0x90-0x9F / STORE_ADDR 0xA0-0xAF 命名空间）

| op_class | function_id | 值 | 语义 / 对应 pipe 片 |
|---|---|---:|---|
| LOAD | `LD` | 0x90 | 普通/压缩/索引整数 load（既有） |
| LOAD | `LD_EXCL` | 0x91 | LR piece → pipe3（既有；atomic=1, inst_type=01） |
| LOAD | `LD_FP` | 0x92 | 标量 FP load 形式（flh/flw/fld、c.fld/c.fldsp、flrw/flrd/flurw/flurd）；`inst_fls=1` |
| LOAD | `LD_AMO` | 0x93 | AMO load-half piece → pipe3（atomic-half 标记；atomic=1, inst_type=00） |
| STORE_ADDR | `ST` | 0xA0 | 普通/压缩/索引整数 store（既有） |
| STORE_ADDR | `ST_EXCL` | 0xA1 | SC piece → pipe4（既有；atomic=1, inst_type=01） |
| STORE_ADDR | `ST_FP` | 0xA2 | 标量 FP store 形式（fsh/fsw/fsd、c.fsd/c.fsdsp、fsrw/fsrd/fsurw/fsurd）；`inst_fls=1` |
| STORE_ADDR | `ST_AMO` | 0xA3 | AMO store-half piece → pipe4（atomic-half 标记；atomic=1, inst_type=00, mmu_req=0） |

AMO 半片不再与普通 load/store 同码：`aq=rl=0` 时 `LD` vs `LD_AMO`、
`ST` vs `ST_AMO` 仍可区分，满足 oracle Q1-4 与 §1.1-4 piece→pipe 表。

### 1.2 attributes[11:0] 新增位（保留既有位含义不变）

| 位 | 名称 | 语义 |
|---:|---|---|
| [3:0] | COND | BRCC/SEL 条件码（既有） |
| [4] | AQ / CACHE_SHARE | AMO/LR/SC AQ；BARRIER cache/sync share（既有） |
| [5] | RL / CACHE_FLUSH | AMO/LR/SC RL；BARRIER sync.i/sync.is flush（既有） |
| [6] | OFF_ZEXT | 索引访存 `ur` 低位清零标记（既有；`off_0_extend=1`） |
| [7] | UNSUPPORTED | Pass 1 FP/VECTOR 执行语义未支持标记（既有；FP memory 不再是 stub，不使用该位） |
| [8] | CACHE_MMU | BARRIER/CACHEOP mmu_req（既有） |
| [9] | CSR_IMM | CSR 立即形式（既有） |
| **[10]** | **INDEXED** | 新增：custom-0 索引 load/store 标记；pipe3 `inst_ldr=1` / pipe4 `inst_str=1` |
| **[11]** | **COMP_SP** | 新增：压缩栈指针访存标记（c.lwsp/c.ldsp/c.fldsp/c.swsp/c.sdsp/c.fsdsp）；pipe3/4 `lsfifo=0` |

`uisa_defs.v` 生成 `UISA_ATTR_<name>`（12-bit mask）与
`UISA_ATTR_BIT_<name>`（位号）宏，供 adapter 使用。

### 1.3 ext_func[15:0] 解释（按 op_class/function 分域）

| 域 | ext_func 位段 | 含义 |
|---|---|---|
| LOAD / STORE_ADDR（全部 fn） | `[1:0]` | **shift 指数**（0..3）；legacy one-hot `shift = 4'b0001 << ext_func[1:0]`。普通/压缩/atomic 形式为 0（`4'b0001`）；索引形式为 `opcode[26:25]`。`[15:2]=0` |
| BARRIER / SFENCE | `[1:0]` | SFENCE.VMA `inst_mode`（00=rs1/rs2 均零，01=仅 rs1 零，10=仅 rs2 零，11=均非零）；`[15:2]=0` |
| BARRIER / CACHEOP / DRAIN | `[10:0]` | 既有 B8：`opcode[25:15]` 原始值（`[10:5]`=子操作 `opcode[25:20]`，`[4:0]`=rs1 字段）；`[15:11]=0` |
| BARRIER / FENCE / FENCE_I | `[15:0]` | 0 |

### 1.4 imm / imm_kind 约定

- **所有 LOAD/STORE_ADDR 访存形式**：`imm[11:0]` = legacy decoder 最终
  `offset`（12-bit 原值；I/S/压缩立即数在 canonical imm 中的低 12 位）。
  索引形式与 atomic 形式 decoder offset 恒为 0，故 `imm[11:0]=0`。
  **禁止 offset 域复用**（旧实现索引形式把 shift 放进 imm 的冲突已消除）。
  `imm[31:12]` 对 I/S 型保持既有符号扩展规范值，对压缩/索引/atomic 为 0。
- `imm_kind`：普通/压缩 load/store（含 FP）为 `INLINE`；索引 load/store
  canonical imm=0 且保持 `INLINE`；atomic 形式为 `NONE`（imm=0）；
  FENCE 为 `INLINE`（raw），FENCE_I/SFENCE/cache/sync 为 `NONE`（imm=0）。
- **BARRIER/FENCE 例外（冻结约定）**：`imm = opcode[31:20]` 原始未移位
  12-bit（`{op[31:20]}` 零扩展 32-bit），使 `fence_mode_sel` 可由
  `imm[7], imm[5], imm[3], imm[1]` 重算；pipe4 decoder 的 `offset` 仍固定 0。
- `offset_plus = {offset[11], offset[11:0]} + 13'h10`（mapper 纯组合，从
  `imm[11:0]` 生成；对 FENCE/cache/sync/sfence offset=0 → `13'h10`）。

### 1.5 operand_size / result_mode 约定

- LOAD/STORE_ADDR：`operand_size` 为访问宽度 `B8/B16/B32/B64`，其低 2 位
  恰等于 legacy `inst_size`（`B8=00` 字节、`B16=01` 半字、`B32=10` 字、
  `B64=11` 双字）。
  - FP 访存：`flh/fsh=B16`，`flw/fsw/flrw/flurw/fsrw/fsurw=B32`，
    `fld/fsd/c.fld/c.fsd/c.fldsp/c.fsdsp/flrd/flurd/fsrd/fsurd=B64`。
- `result_mode`：
  - 整数 load：`SEXT`=有符号、`ZEXT`=无符号、`B64/NONE`=自然宽度。
    pipe3 `sign_extend = (result_mode == SEXT)`。
  - FP load：`flrw/flurw` 置 `SEXT`（编码 oracle Q1-1 记录的 legacy
    `sign_extend=1` quirk）；`flh/flw/fld/flrd/flurd` 为 `NONE`（sx=0）。
  - FP store / 整数 store / SC / AMO store-half：`NONE`。
  - LR/AMO load-half（含 `ATOMIC` 单 uop）：`.w` 为 `SEXT`，`.d` 为 `NONE`。
- BARRIER/FENCE/FENCE_I/SFENCE/CACHEOP/DRAIN：`operand_size=B8`、
  `result_mode=NONE`（既有零默认）。

## 2. P2CX 可按 op_class/function_id 重放的完整编码表

### 2.1 LOAD（pipe3 目标）

| fn | 对应 recon §4.2 行 | atomic | inst_type | inst_size | sign_extend | inst_fls | lsfifo | off_0_extend | inst_ldr | offset | shift |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---|---|
| `LD` | lb/lh/lw/ld/lbu/lhu/lwu、c.lw/c.ld、lrb..lurwu 整数索引 | 0 | 00 | `opsz[1:0]` | `rmode==SEXT` | 0 | `!COMP_SP` | `attrs[6]` | `attrs[10]` | `imm[11:0]` | `4'b1 << ext_func[1:0]` |
| `LD_FP` | flh/flw/fld、c.fld/c.fldsp、flrw/flrd/flurw/flurd | 0 | 00 | `opsz[1:0]` | `rmode==SEXT`（flrw/flurw=1） | 1 | `!COMP_SP` | `attrs[6]` | `attrs[10]` | `imm[11:0]` | `4'b1 << ext_func[1:0]` |
| `LD_EXCL` | lr.w/lr.d（LR piece，role=3） | 1 | 01 | `opsz[1:0]` | `rmode==SEXT` | 0 | 0 | 0 | 0 | 0 | `4'b0001` |
| `LD_AMO` | amoswap/amoadd/.../amomaxu `.w/.d` load-half（role=5） | 1 | 00 | `opsz[1:0]` | `rmode==SEXT` | 0 | 0 | 0 | 0 | 0 | `4'b0001` |

`inst_size = operand_size[1:0]` 对所有 LOAD 成立；`inst_fls=(fn==LD_FP)`；
`inst_ldr=(op_class==LOAD && attrs[10])`；`lsfifo = !(atomic ||
attrs[11])`（LD/LD_FP 普通/索引=1，COMP_SP=0；LR/AMO=0）。
AQ/RL 位 `attrs[4]/attrs[5]` 保留在 canonical 中（decoder 不输出，
但用于 AMO 语义）。

### 2.2 STORE_ADDR（pipe4 目标）

| fn | 对应 recon §5.2 行 | atomic | st | inst_type | inst_size | mmu_req | inst_fls | inst_str | lsfifo | off_0_extend | offset | shift |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|
| `ST` | sb/sh/sw/sd、c.sw/c.sd、srb..surd 整数索引 | 0 | 1 | 00 | `opsz[1:0]` | 1 | 0 | `attrs[10]` | `!COMP_SP` | `attrs[6]` | `imm[11:0]` | `4'b1 << ext_func[1:0]` |
| `ST_FP` | fsh/fsw/fsd、c.fsd/c.fsdsp、fsrw/fsrd/fsurw/fsurd | 0 | 1 | 00 | `opsz[1:0]` | 1 | 1 | `attrs[10]` | `!COMP_SP` | `attrs[6]` | `imm[11:0]` | `4'b1 << ext_func[1:0]` |
| `ST_EXCL` | sc.w/sc.d（SC piece，role=4） | 1 | 1 | 01 | `opsz[1:0]` | 1 | 0 | 0 | 0 | 0 | 0 | `4'b0001` |
| `ST_AMO` | amoswap/amoadd/.../amomaxu `.w/.d` store-half（role=7） | 1 | 1 | 00 | `opsz[1:0]` | 0 | 0 | 0 | 0 | 0 | 0 | `4'b0001` |

公共零值（本表未列）：`fence_mode=0`、`icc=0`、`inst_flush=0`、
`inst_mode=0`、`inst_share=0`、`sync_fence=0`。
**SC 例外（§8 E15 冻结残留）**：`ST_EXCL` 的 `icc/inst_mode/fence_mode`
在 legacy RTL 来自 `pipe4_decd_dst_preg`（物理分配 tag 侧信道，非译码
语义）；canonical 不携带该值，detector 对 SC 掩蔽三字段并单独计数，
switch mux 必须保留 legacy dst_preg 通路（§8b）。

### 2.3 BARRIER（pipe4 目标；FENCE/FENCE_I/SFENCE/cache/sync）

| fn | 对应 recon §5.3 行 | atomic | st | inst_type | inst_size | inst_mode | fence_mode | icc | inst_flush | inst_share | mmu_req | sync_fence | offset | shift | inst_fls/lsfifo/ldr/str/o0 |
|---|---:|---|---:|---:|---|---|---|---:|---:|---|---|---:|---:|---|---|---|
| `FENCE` | fence | 0 | 0 | 01 | 00 | 00 | `any(imm[7],imm[5],imm[3],imm[1]) ? 4'b1111 : 4'b1100` | 0 | 0 | `!cp0_lsu_fencerw_broad_dis` | 0 | 1 | 0 | `4'b1` | 0 |
| `FENCE_I` | fence.i | 0 | 0 | 01 | 00 | 00 | 0 | 1 | 0 | `!cp0_lsu_fencei_broad_dis` | 0 | 0 | 0 | `4'b1` | 0 |
| `SFENCE` | sfence.vma | 0 | 0 | 00 | 00 | `ext_func[1:0]` | 0 | 1 | 0 | `!cp0_lsu_tlb_broad_dis` | 0 | 0 | 0 | `4'b1` | 0 |
| `CACHEOP` | 21 条 dcache/icache/l2cache 行（见下；另 4 条 DRAIN 行合计 25 行） | 0 | 0 | 表派生 | 表派生 | 表派生 | 0 | 1 | 0 | `attrs[4]`（=表派生） | `attrs[8]`（=表派生） | 0 | 0 | `4'b1` | 0 |
| `DRAIN` | sync / sync.s / sync.i / sync.is | 0 | 0 | 00 | 00 | 00 | `4'b1111` | 0 | `attrs[5]`（flush=1 for sync.i/is） | `attrs[4]`（share=1 for sync.s/is） | 0 | 1 | 0 | `4'b1` | 0 |

**cache/sync 表派生规则（oracle Q1-6 冻结说明）**：`CACHEOP`/`DRAIN` 的
`ext_func[10:5] = opcode[25:20]`（子操作号）索引下表（与
`ct_idu_rf_pipe4_decd.v:842-1457` / `golden_rv64.CACHE_TABLE` 一致）：
`inst_type`（dcache=10, icache=01, l2cache=11, sync=00）、`inst_size`
（含 cache 子操作复用语义；**由 ext_func 表派生，禁止取 `operand_size`**，
后者恒 B8）、`inst_mode`（00/01/10/11 表值）、`inst_share`、
`inst_flush`、`mmu_req`。`attrs[4]/[5]/[8]` 是同一事实的冗余编码，mapper
可任选其一但必须与表一致。
所有 BARRIER 行 `inst_fls=0`、`inst_ldr/inst_str=0`、`off_0_extend=0`、
`lsfifo=0`、`offset=0`、`shift=4'b0001`。FENCE 例外仅 `imm` 承载 raw
`opcode[31:20]`；其余 BARRIER 行 `imm=0`。

cache/sync 子操作表（`ext_func[10:5]=opcode[25:20]`）：

| subop | 行 | family | inst_type | inst_size | inst_mode | share | flush | mmu |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 0x02 | dcache.iall | dcache | 10 | 10 | 00 | 0 | 0 | 0 |
| 0x01 | dcache.call | dcache | 10 | 01 | 00 | 0 | 0 | 0 |
| 0x03 | dcache.ciall | dcache | 10 | 11 | 00 | 0 | 0 | 0 |
| 0x22 | dcache.isw | dcache | 10 | 10 | 10 | 0 | 0 | 0 |
| 0x21 | dcache.csw | dcache | 10 | 01 | 10 | 0 | 0 | 0 |
| 0x23 | dcache.cisw | dcache | 10 | 11 | 10 | 0 | 0 | 0 |
| 0x26 | dcache.iva | dcache | 10 | 10 | 01 | 0 | 0 | 1 |
| 0x25 | dcache.cva | dcache | 10 | 01 | 01 | 0 | 0 | 1 |
| 0x27 | dcache.civa | dcache | 10 | 11 | 01 | 0 | 0 | 1 |
| 0x24 | dcache.cval1 | dcache | 10 | 00 | 01 | 0 | 0 | 1 |
| 0x2A | dcache.ipa | dcache | 10 | 10 | 11 | 1 | 0 | 0 |
| 0x29 | dcache.cpa | dcache | 10 | 01 | 11 | 1 | 0 | 0 |
| 0x28 | dcache.cpal1 | dcache | 10 | 00 | 11 | 0 | 0 | 0 |
| 0x2B | dcache.cipa | dcache | 10 | 11 | 11 | 1 | 0 | 0 |
| 0x10 | icache.iall | icache | 01 | 00 | 00 | 0 | 0 | 0 |
| 0x11 | icache.ialls | icache | 01 | 00 | 00 | 1 | 0 | 0 |
| 0x30 | icache.iva | icache | 01 | 00 | 01 | 0 | 0 | 1 |
| 0x38 | icache.ipa | icache | 01 | 00 | 11 | 1 | 0 | 0 |
| 0x16 | l2cache.iall | l2cache | 11 | 10 | 00 | 0 | 0 | 0 |
| 0x15 | l2cache.call | l2cache | 11 | 01 | 00 | 0 | 0 | 0 |
| 0x17 | l2cache.ciall | l2cache | 11 | 11 | 00 | 0 | 0 | 0 |
| 0x18 | sync | sync | 00 | 00 | 00 | 0 | 0 | 0 |
| 0x19 | sync.s | sync | 00 | 00 | 00 | 1 | 0 | 0 |
| 0x1A | sync.i | sync | 00 | 00 | 00 | 0 | 1 | 0 |
| 0x1B | sync.is | sync | 00 | 00 | 00 | 1 | 1 | 0 |

（注：DCache 共 14 行、ICache 4 行、L2 3 行、sync 4 行 = 25 行；
其中 CACHEOP 21 行 + DRAIN 4 行。barrier 行的 `fence_mode/icc/inst_share`
等 cp0 依赖由 mapper 接受 `cp0_lsu_*_broad_dis` 组合输入复刻，见 §1.1-1
oracle Q2。）

## 3. piece-role → pipe 映射（oracle Q7-1 冻结）

| piece 角色 | canonical 编码 | 目标 pipe |
|---|---|---|
| LR piece | `LOAD/LD_EXCL`（atomic-half 标记由显然 fn 区分；attrs AQ/RL） | pipe3 |
| AMO load-half | `LOAD/LD_AMO`（atomic-half 标记，新增） | pipe3 |
| AMO store-half | `STORE_ADDR/ST_AMO`（atomic-half 标记，新增） | pipe4 |
| SC piece | `STORE_ADDR/ST_EXCL` | pipe4 |
| AMO ALU piece | 2b 已覆盖（INT_ALU/INT_MUL 等） | pipe0/1（2c 范围外） |
| fence 重写片 `32'h0ff0000f` | `BARRIER/FENCE`（imm raw） | pipe4 |
| fence-expander trailer `32'h01b0000b` | `BARRIER/DRAIN`（ext_func raw） | pipe4 |

原始未裂化 AMO 指令（role=0）canonical 为 `ATOMIC/<op>`，属于宏级
单 uop 视图（不由 LSIQ 直接消费）；LSIQ 只承载上表裂化片。`ATOMIC` 类
的 `operand_size/result_mode/attrs AQ/RL` 已含足够信息重建其 pipe3/4
half 视图（`atomic=1/inst_type=00/size/sx/lsfifo=0/mmu_req=0`），
但 piece→pipe 分流只按上表确定。

## 4. 84-bit 表达性结论

**未发现 84-bit 无法表达的载荷需求**：
- load/store 全部控制位（width/offset/shift/ur/indexed/comp_sp/FP/atomic
  half/AQ/RL）由 `function_id` + `operand_size` + `result_mode` +
  `ext_func[1:0]` + `imm[11:0]` + `attributes[10:6,4:5]` 完全覆盖；
- fence/cache/sync 复合子操作由 `function_id` + `ext_func[10:0]`（+ raw
  FENCE imm）完全覆盖，所需 mapper 输入 `cp0_lsu_*_broad_dis` 是 RF 边界
  组合输入（按 §1.1-1 oracle Q2，不进载荷）；
- SC 的 `icc/inst_mode/fence_mode` 是物理 dst_preg 侧信道，按 §8 E15
  显式不 canonical 化（detector 掩蔽），不构成编码缺口；
- `offset_plus`、`fence_mode_sel`、`inst_mode`（sfence）均为 canonical
  字段的纯组合函数。
