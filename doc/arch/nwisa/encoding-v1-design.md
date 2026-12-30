# NWISA v1.0 编码重设计提案（Lane ENCRE）—— 修订轮 2

> 状态：**v1.0 编码冻结门闭合提案（DESIGN PROPOSAL，非冻结）**，2026-12-30。
> 上游语义冻结：`doc/arch/nwisa.md` v0.4.1 + **v0.4.2 勘误（.so 限制 to
> load/store；atomics 仅 .aq/.rl）**；被否基线：`doc/arch/nwisa/encoding-validation.md` T4。
> 本文件已应用 oracle 第 2 轮 **FREEZE-WITH-AMENDMENTS** 全部条目：
> **R-1 sentinel、R-2 DLC 补洞、R-3 .so 勘误对齐、R-4 nX2+L 格式修复与
> literal 容量说明、R-5 byte_aligned 最终冻结**，以及 minor residuals。
> 保留 R4 冻结方向：格式目录制变长、6-bit 格式号、Scheme A6 操作数字节、
> 尾部固定 literal 槽、8-bit opcode、group 掩码入 header；**X 编码
> byte_aligned 为 v1.0 最终形态（R-5，不得后冻结换编码）**。
> 证据由 `core/nwisa/analysis/` 脚本基于真实汇编器（`core/nwisa/asm`）与
> `nwisa_spec.py`（只读导入）确定性生成；复现命令见 §13.2。
> **本文件是提案，不是编码冻结**；剩余开放点见 §12。

---

## 0. 结论摘要与第 2 轮修订闭合

### 0.1 Gate (a)–(g) 摘要

| 门 | 机制 / 闭合 | 定量证据（修订后最终） |
|---|---|---|
| **(a)** 4–5 op 通道 | 共享 32-bit X 音节；**R-5 最终：byte_aligned 字段**（每谓词/guard/modifier 字段 1 byte；adc/sbc 2 bytes），O 操作数字节 ≤3 | O 操作数字节 max=3（合成语料 avg 2.66/2.75 B/op）；ba−bitpacked = **ALU +0.40..+0.59 / m68k +0.36..+0.45 b/op**（p=.5: 45.42→46.02 / 50.62→51.04）；W 备选再差 +3.92/+4.48 b/op |
| **(b)** guard + modifier | X byte 字段 5-bit guard/谓词、3-bit modifier；presence 用 opcode 变体（+20/+44） | 语义 178/256 + O sentinel 0xB2 = **分配 179/256，空闲 77（0xB3–0xFF）**；完整 modifier 组合进 opcode 312/256 溢出 56；synthetic guard 5.96%/13.21%，mod 5.30%/6.74% |
| **(c)** 64-bit literal | LIT-ref 4-bit = width(1)+index(3)；64b 偶对齐 pair，低字在前恒 LE；canonical width/dedup；**非规范 64b decoder 必须接受解全 64b** | 最大 L：草案 4 / 架构 cap 8（v1.0 **effective=4**）；literal 需求 smoke 7.95%/程序 24.83% ops；DLC-03/04/05/13/20 闭合 |
| **(d)** D 音节 | D8: `opcode4+A3+B3+C3+flags3`；A GPR r0–7，B/C 由 B_imm/C_imm 选 GPR r0–7 / SIMM unsigned0–7；flags=`size,B_imm,C_imm`；9 函数+**sentinel 9**+reserved 10..15；两半同 group | 合法 op/variant **68/128**（8 funcs×8 + not×4）；**R-1 D sentinel opcode 9**；D 窗口 smoke 7.3%/程序0%；D-capable UB 15.9%/29.7%；pair opt vs con（UB）见 §9.3 |
| **(e)** opcode 预算 | 由 nwisa_spec 精确展开；neg/mov 0；reg/imm 0；li/nop 各 1 保留 | **语义 178** + **O sentinel 0xB2 1** = 分配 **179/256**，**free 77** `0xB3–0xFF`（v1.0 ILLEGAL, reserved V/M/A）；反事实 +65/312；D 表 68/128 |
| **(f)** 目录覆盖 | **16 格式**（R4 带内）：短 96/128 格式 + **R-4 fmt14 = 512-O11 X2 L2** 修复 nX2+L；覆盖率校验含 nX≥2&nL≥1 与 `nO≥6,nX≥2,nL≥1` | 校验 0 error；合法长度集 `{64,96,128,256,384,480,512}`；tail old16→new16 −24.16/−26.67 b/op；regular 替换代价见 §7.3；R-4 替换 512-O11X2L2 常规代价 +0.25/+0.21 b/op（p=.5） |
| **(g)** 容量契约 | **R-1 sentinel + R-2 DLC + R-4 effective literal**：CAPACITY fields 全表；13 catalog-derived/可升 | 5 guarded ALU +1 literal 现由 fmt14 编码（nO11≥6,X2 bytes8,L2）；9 guarded ALU 9B>8B；>4L E_FORMAT_NO_FIT；13 guarded 13B/104bit >8B/64bit；13 adc 26B/208bit；O13L2 容量内但无条目 E_FORMAT_NO_FIT |

### 0.2 第 2 轮 R-1..R-5 闭合状态

| 条目 | 状态 | 实现摘要 |
|---|---|---|
| **R-1 sentinel** | **Closed** | O sentinel **opcode 0xB2** `EMPTY`（zero ops，不进 program order/fault/R6/group）；D half sentinel **opcode 9** 同语义；encoder 填满全部未用 O 槽与未用 D 半槽；sentinel 字段必须全 0、grp_mask 位必须 0、不得携带 literal/aux 引用；为什么不用 header op-count：需要 duplex 感知计数+count-pattern 一致性校验，decoder 校验更复杂无收益，sentinel 每槽自描述。`opcode_table_256` 与 `validate_catalog` 已更新；密度模型显式统计 sentinel slots（padding 槽不变，density 不变，校验断言 `sentinel_slots <= padding_slots`）。 |
| **R-2 DLC** | **Closed** | 6 子项：(1) free O `0xB3–0xFF` v1.0 格式级 ILLEGAL，版本化保留（DLC-18）；(2) per-opcode `o_operand_schema`（opA/opB/opC allowed categories, roles dst/src/base/index/offset/pred）全 256 表 + mismatch ILLEGAL（DLC-19）；(3) 内存 literal offset 超 [-2048,2047] ⇒ **格式级 ILLEGAL**（DLC-20），推荐决策已采纳（更大 offset 用显式 add+indexed）；(4) DLC-12 修复 trailing-group hole：last_op_slot 之后/最后 op-bearing slot 位必须 0；(5) DLC-13 精确化：`not` C=0/C_imm=0 显式、L pair-half 引用计数冲突 ILLEGAL、literal tracking ignores sentinel slots；(6) negative-SIMM raw-bits 编码语义写入 `SIMM_ENCODING_RULES`（two's-complement raw bits、decoder 符号扩展 bit5；shift 低6 raw bits）。 |
| **R-3 .so-on-AMO** | **Closed** | DLC-16 保持：拒绝 atomic 的 `.so`（及 `.be`）；文档/机读规则改引用 **spec erratum v0.4.2**（§16.4 memory row: .so 仅 load/store；atomics .aq/.rl only），不再声称 v0.4.1 限制性读法。 |
| **R-4 nX2+L / literal 容量** | **Closed** | 评估 `512-O11 X2 L2` 与 `480-O10 X2 L2` 替换现有格式：最佳替换 **512-O11 X2 L2 替换原 fmt14 512-O13X L1**（常规代价 p=.5 +0.25/+0.21 b/op；tail 无变化；gap 修复巨大）；5 guarded ALU+1 literal 现可单 bundle 编码（O6≤11, 5B≤8, L1≤2）；CAPACITY 增 `max_literal_slots_effective_v1=4`（catalog max nL=4 为 v1.0 有效上限，架构 cap8 留未来），cliff examples 增 >4L / 9 guarded / O13L2 等。 |
| **R-5 byte_aligned final** | **Closed** | v1.0 冻结 byte_aligned 为最终 X 编码；删除升级/回退到 lane_split 或 W 的语言；如 ~7 级译码路径后冻结时序失败，缓解仅实现侧（decode 流水级/µop cache），**绝不换编码**；lane_split（固定 byte lanes 5b+3b 子域）作为 rule-12 不可后冻结升级的**明确否决备选**（相对 byte_aligned 回收 0.26–0.47 b/op，p=.5 0.47/0.33）。开放点 2 关闭；开放点 4 改为实现侧验证项。 |

---

## 1. 需求输入与证据标注

### 1.1 O 操作数字节需求 ≤3（assumption note）

- 54 个 `nwisa_spec` 操作展开后，**每个操作进入 O 音节的 O 操作数字节数 ≤3**
  （谓词额外字段 sel/carry/guard 移入 X）；`opcode_table_256` 对全部 256 项
  校验 `o_operand_bytes ≤3` 且 `len(o_operand_schema)==3`。
- 合成代表语料（`measure_corpus.py`，真实汇编器）：smoke 151 ops 与 3 个
  **合成代表程序（synthetic proxy，非真实编译器/DBT）** 757 ops 中
  O 操作数字节 max=3（3B: 115/151，649/757；平均 2.66/2.75 B/op，利用率 ~89–92%）；
  byte-aligned aux bytes/op = 0.20/0.22；packed aux bits/op =0.89/0.98。
  **所有语料比例均为 synthetic proxy 标注，不是测量真值。**

### 1.2 T4 被否点（略述）

T4 缺 4–5 op/guard/modifier 通道、D 语义、opcode 精确计、目录覆盖、容量与
decoder 完整性；本轮全部闭合。

### 1.3 内存地址类别确认（minor residual）

核对 nwisa.md v0.4.1 §16.3：通用源操作数自由（寄存器/小立即数/literal）的
**排除项**为访存基址 `ra`/索引形索引 `rb`/AMO 数据 `rt`，并要求其“必须为
寄存器”；`@n` 不是架构寄存器（§3.2/§14），parser 明确拒绝 `@n` 作为地址
寄存器。因此本文对齐当前 spec/parser/nwisa_spec：
- **MEM base/index 仅 GPR（r0..r63）**，绝不允许 TEMP/SIMM/LITREF/PRED/FPR；
- **AMO/SC 数据 rt** 使用 `KINDS_DATA=(ARCH_REG, LOCAL_TEMP)` ⇒ GPR 或 TEMP
  （不能 immediate/literal）；
- **st 数据 rt** 使用 `KINDS_SRC` ⇒ GPR/TEMP/SIMM/LITREF（§16.3 允许）；
- 如果 oracle/spec 后续明确 `@n` 也能作基址寄存器，则须显式修改 spec/
  parser（本提案不假设）。
`catalog_draft.OPERAND_CATEGORY_RULES.mem_base_index_gpr_only` 已机读记录。

---

## 2. Gate (a)：4–5 操作数通道与 X 译码路径（B-1 / R-5）

### 2.1 方案对比（位宽）

| 操作 | opcode8+3操数字节24+额外谓词 | 合计 |
|---|---:|---:|
| `sel`/guard ALU/`add.c`/`sub.c` | 8+24+5 | 37 (>32) |
| `adc`/`sbc` | 8+24+5+5 | 42 (>32) |

纯 opcode 子块：全 GPR 压 6-bit 后 sel 31bit 但丢 imm/lit 源语义；adc 36bit>32
不可行。W 宽音节 64-bit/op：比 X 再差 **+3.92/+4.48 b/op**（measured
synthetic, p=.5；sensitivity 见 §9.5），否决且不得后冻结回退（R-5）。

### 2.2 byte_aligned X 字段（v1.0 FINAL）

X 音节 = 4 bytes（`O^a D^b X^c L^d`，X 在 L 前）。

| aux 记录 | bytes | byte bit 布局 |
|---|---:|---|
| guard_predicate | 1 | bits[4:0]=p0..p31，bits[7:5]=0 |
| sel_pq | 1 | bits[4:0]=p0..p31，bits[7:5]=0 |
| carry_cout | 1 | bits[4:0]=p1..p31（p0 ILLEGAL），bits[7:5]=0 |
| carry_cin | 1 | bits[4:0]=p0..p31（p0 合法 +1），bits[7:5]=0 |
| modifier | 1 | bits[2:0]={be, ord[1:0]}，bits[7:3]=0 |
| adc/sbc | 2 | byte0=cout，byte1=cin |

- **分配/跨槽策略**：按 program order 遍历 O 槽（D 半 sentinel/aux=0）；
  `byte_offset = Σ 前面 op aux_bytes`；lane=`offset//4`、槽内 byte=`offset%4`；
  **ALLOWED-WITH-RULE**：格式内 X 音节拼接为连续 `4*nX` 字节数组；2-byte
  adc/sbc 可跨 X0/X1 边界；单 byte 不跨；不得越 `4*nX-1`。
- **溢出规则**：`Σ aux_bytes > 4*nX` ⇒ 格式级 ILLEGAL（DLC-11）。
- **未用/保留位**：未消耗 X 字节必须 `0x00`；记录保留高位（pred[7:5]、
  mod[7:3]）必须 0；否则 ILLEGAL（DLC-13）。
- **译码成本**：byte-index 前缀和（≤13 槽，~4 级加法树）+ ≤8:1 byte lane
  mux（3 级）+ 固定位切片 ⇒ **~7 级**，无 variable bit shift；O/D 操作数
  字段并行译码。**R-5：byte_aligned 是 v1.0 最终编码**；后冻结若时序不达标，
  缓解只能实现侧（decode 流水级/µop cache），**不得换编码**。

### 2.3 混合 lane_split 评估（R-5 明确否决备选）

`lane_split`（固定 byte lane：bits[4:0]=5b 谓词、bits[7:5]=3b modifier；
两个独立序号流，lane index=ordinal//4）保持 bounded lane mux，相对
byte_aligned 回收 **0.26–0.47 b/op**（p=.5：ALU 0.47、m68k 0.33）。但它是
不同的二进制编码，rule-12 下不能作为冻结后升级/回退；**v1.0 明确否决**，
仅作为评估记录（catalog `x_modes.lane_split.status` 标注 CONSCIOUSLY
REJECTED）。`bitpacked_legacy`（~10–12 级 variable field）同样否决。

**最终 X 模式密度（n=4000，p=.5）：**

| mix | T4 | bitpacked(否决) | hyb lane_split(否决) | **byte_aligned FINAL** | ba−bp | hyb→ba 差 |
|---|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 40.96 | 45.42 | 45.55 | **46.02** | +0.59 | 0.47 |
| m68k-like | 46.16 | 50.62 | 50.71 | **51.04** | +0.42 | 0.33 |

全 p 网格 ba−bp：ALU **+0.40..+0.59**、m68k **+0.36..+0.45** b/op（在 oracle
估 +0.3–1.0 内，诚实报告）；lane_split−bp：ALU +0.06..+0.14、m68k +0.06..+0.11。

### 2.4 R-1：未用 O/D 槽 sentinel 机制

| 槽 | sentinel | 语义 |
|---|---|---|
| O 槽 | **opcode 0xB2** `EMPTY` | 解码为 **0 个操作**；不计入 program order、fault-slot 序号、R6 依赖分析、group membership；opA/opB/opC 必须 `0x00`；grp_mask 位必须 0；不得携带 literal/aux 引用 |
| D 半槽 | **D opcode 9** `EMPTY` | 同上 zero-op 语义；A/B/C 字段与 flags 必须全 0；一个真实 op + 一个 sentinel 可共用一个 D 音节（sentinel 不计；该槽有真实 op 则 grp_mask 边界仍允许在槽后） |

- encoder **必须**用 sentinel 填满所有未用 O 槽与未用 D 半槽（包括单 op D
  音节的另一半）；sentinel 占用原 padding payload 槽，**padding/bit 成本
  不变、density 不变**（`density_v1.pack_v1` 显式计数 sentinel_O /
  sentinel_Dhalf 并断言 `sentinel_slots <= padding_slots`）。
- **为什么不用 header op-count**：op-count 需要 duplex-aware 计数规则（D
  两半）、count 与 per-slot sentinel pattern 一致性校验，且会把 op count 与
  group/fault-slot 合法性耦合；sentinel **每槽自描述**，decoder 直接跳过
  零 op 槽，无额外 header 位。
- 编码预算影响：O sentinel 占 0xB2，语义 opcode 178 + sentinel 1 = **分配
  179/256**；free 由 78 降为 **77**（0xB3–0xFF）。D sentinel 使用 D 表原
  第一个保留码 9；D reserved 变为 **10..15**（6 个）。
- DLC-17 定义 sentinel 完整语义；DLC-12/13 约束 sentinel grp_mask/字段；
  `opcode_table_256[0xB2]` 与 `validate_catalog`（sentinel 唯一性/零字段/
  free 77/0xB3 起点/D 分区 0..15）已校验。

---

## 3. Gate (b)：guard 与修饰符通道 / .so erratum

### 3.1 guard / modifier

- guard 白名单 9 函数×2 size=18 + jmp/call=2 ⇒ guard 变体 +20（0x72–0x85）；
  X guard byte 5-bit p0..p31（p0=unconditional）。
- modifier：3-bit {be,ord} 占 1 byte；44 访存/原子 base 码点 modifier 变体
  +44（0x86–0xB1）；完整组合进 opcode 312/256 溢出 56 ⇒ 值必须字段化。
- `.so`-on-AMO **R-3**：spec erratum **v0.4.2** §16.4 memory row 限制 `.so`
  只可 load/store，atomics 仅 `.aq/.rl`（且 `.be` 禁用）——与 nwisa_spec
  atomics modifiers=(aq,rl) 一致；DLC-16 继续拒绝 atomic `.so`；文档不再
  说“v0.4.1 限制性读法”，改引 v0.4.2 erratum。

### 3.2 频率（synthetic proxy）

smoke guard 5.96% / modifier 5.30%；合成程序 guard 13.21%（ALU-heavy14.4、
m68k10.4、pressure17.9）、modifier 6.74%；guard 敏感度 5–15% 见 §9.5。

---

## 4. Gate (c)：64-bit literal / R-2 精确规则

- LIT-ref `cat10 bit4=1`，4-bit = bit3 width(0=32,1=64) + bits[2:0] index
  0..7；架构 cap 8，**v1.0 effective catalog max nL=4**（见 §9 CAPACITY）。
- Pair：64-bit 占偶对齐 pair `2k/2k+1`，低字偶槽、高字奇槽，恒 LE；width0
  `index<nL`（DLC-03）；width1 `index` 偶且 `index+1<nL`（DLC-04）；违反 ILLEGAL。
- **非规范 64-bit**：decoder **必须接受并解出完整 64-bit pair**（值即使落
  signed32），不得拒绝/按 32-bit 重解释（DLC-05）；encoder 负责 canonical：
  signed32 必用 32-bit，域外必用 64-bit pair；bundle 内 canonical (value,width)
  去重。
- **R-2 L pair-half 引用计数**：width1 ref 声明槽 `2k`=64-low 与 `2k+1`=64-high；
  width0 ref 声明单槽=32；每 L 槽只能有一种一致角色（同角色多引用允许去重
  共享）；32/64 重叠或两个 64 pair 重叠共享槽 ⇒ 格式级 ILLEGAL（DLC-13）；
  未被引用的 L 槽必须 0；literal tracking 忽略 sentinel O/D 槽（sentinel 不是
  操作、不是 literal、不可被 LIT-ref）。
- **内存 offset 类别与范围（R-2）**：MEM offset byte 只能 SIMM 或 LITREF
  （绝不为 GPR/TEMP）；LITREF 解析为 sign-extended 32-bit literal 后必须
  落 **imm12 [-2048,2047]**，否则 **格式级 ILLEGAL**（DLC-20；更大 offset
  用显式 add+indexed 表达，推荐决策已采纳）；base/index 仅 GPR（§1.3）。
- **negative SIMM raw bits（R-2 minor）**：A6 6-bit SIMM two's-complement raw
  bits，encoder 发 `value & 0x3F`（-1=0x3F），decoder sign-extend bit5；
  shift 量取低 6 bit raw（32..63 raw 仍合法）；mem offset SIMM 同规则；
  D 3-bit SIMM 是 unsigned0..7 zero-extend（D 局部规则）。机读见
  `SIMM_ENCODING_RULES`。
- `.w` unsigned32 归一化仅 assembler/encoder 可选优化（low32 等价），decoder
  恒按 §16.3 符号扩展 32-bit literal；适用于 `.w` 源位置，`.d` 不行。
- 语料（synthetic）：smoke literal ops 7.95%（raw/dedup words16/15,64b4）；
  合成程序 24.83%（241/233,64b2）。

---

## 5. Gate (d)：D 音节语义（D8）与 M-1 证据

### 5.1 D8 布局/语义

`opcode4|A3|B3|C3|flags3`：
- A 恒 GPR r0–7；B/C 由 `B_imm/C_imm` 选 GPR r0–7 或 **SIMM unsigned 0–7**
  （oracle M-1 建议保留；R5′ signed 6-bit 仅 A6 field）；
- flags：bit2=size(0=.w,1=.d), bit1=B_imm, bit0=C_imm；
- D opcode 表：`0 add,1 sub,2 and,3 or,4 xor,5 not,6 sll,7 srl,8 sra`，
  **9 = D-half EMPTY sentinel（R-1）**，`10..15 reserved ILLEGAL`；
- 合法 op/variant 组合 **68/128**：8 非 not 函数×8 flag + `not`×4
  （`not` 无 C 源 ⇒ C 字段=0 且 C_imm=0，否则 ILLEGAL）；7 -> 6 reserved
  opcodes + sentinel9；
- D 槽不接受 TEMP/PRED/FPR/LIT/MEM；两半同 group（grp_mask 仅槽边界），
  禁止同 group RAW/WAW（r0 写忽略、WAR/自读写合法），D 两半不能通过 `@n`
  传值；fault slot 低半→高半。

### 5.2 D 证据（M-1）

- 修 `idx>31 → idx>63`；**D-capable ignoring GPR window 是上界 UB**：
  smoke 15.9%、合成程序 29.7%；窗口内 smoke 7.3%、程序 0%（生成器未做 D 窗）。
- pair-capture：optimistic（任意 2 eligible）vs **constrained（UB 标注：
  adjacency + canonical low→high + R6 RAW/WAW only；suffix/group constraints
  not modeled）**。最终 p=.5：ALU optimistic dpx 4.0% / constrained UB 1.1%
  （bpo 46.02→46.26，+0.25）；m68k 2.0% / 0.5%（51.04→51.18，+0.14）。
- D 表 68/128、unsigned SIMM 0..7 已关闭开放点。

---

## 6. Gate (e)：opcode 预算（最终）

`opcode_budget.py`：

| 项 | 码点 | 区间 |
|---|---:|---|
| base（54 操作展开） | 114 | `0x00–0x71` |
| guard presence variants | +20 | `0x72–0x85` |
| modifier presence variants | +44 | `0x86–0xB1` |
| **语义合计** | **178** | |
| **O-slot EMPTY sentinel (R-1)** | **+1** | **`0xB2`** |
| **已分配合计** | **179 / 256** | |
| **free reserved** | **77** | **`0xB3–0xFF`** |

族级：INT_ALU18, INT_SHIFT6, INT_MUL5, INT_DIV8, PRED_OP5, CMP_TEST20,
SEL_CMOV1, LOAD16, STORE_ADDR10, ATOMIC18, BRANCH3, SYSTEM2, BARRIER2 = 114
（逐 mnemonic 见附录 A / `--json`）。
- `neg`/`mov` 伪操作 0 码点；`li`/`nop` **保留各 1 码**（与当前 spec 表对齐；
  spec-grooming note 见 §12-5）；若未来降为伪操作则语义 176，加 sentinel 1 = 177，free 79；文档只登记注记。
- 立即数/寄存器区分：A6 字节自描述 ⇒ 额外 opcode 0（反事实 +65）。
- 反事实 modifier 完整组合 = 312/256（溢出 56）；guard 谓词进 opcode 不可行。
- **Rule-12（M-3）**：presence 变体永久保持，不得后冻结静默改常驻字段；
  **77 free `0xB3–0xFF` 明确保留 V/M/A 扩展**；v1.0 decoder 对 0xB3–0xFF
  报 ILLEGAL（DLC-18），未来分配需版本升级。
- **D 表**：68/128，opcode 0..8 函数 + 9 sentinel + 10..15 reserved。

---

## 7. Gate (f)：16 格式目录（R-4 后最终）

### 7.1 合法长度集

机制允许 N=1..15（15 长度）；**v1.0 合法长度集 = 目录条目长度集** =
`{64,96,128,256,384,480,512}`；未分配 fmt 码格式级 ILLEGAL（DLC-01）。

### 7.2 最终 16 格式表

| fmt | 名称 | bits | 槽 | max_ops | aux bytes | L | 角色 |
|---:|---|---:|---|---:|---:|---:|---|
| 0 | 64-O | 64 | O | 1 | 0 | 0 | 64 no-L |
| 1 | 96-OL | 96 | O L | 1 | 0 | 1 | 短格式恢复 |
| 2 | 96-OX | 96 | O X | 1 | 4 | 0 | 短 X |
| 3 | 128-O3 | 128 | O3 | 3 | 0 | 0 | 128 no-L |
| 4 | 128-OL2 | 128 | O L2 | 1 | 0 | 2 | 128 ≥2L |
| 5 | 128-O2X | 128 | O2 X | 2 | 4 | 0 | 短 X |
| 6 | 128-OXL | 128 | O X L | 1 | 4 | 1 | 短 X+L |
| 7 | 256-O5DX | 256 | O5 D X | 7 | 4 | 0 | 256 no-L+aux |
| 8 | 256-O4X L2 | 256 | O4 X L2 | 4 | 4 | 2 | 256 ≥2L+aux+L |
| 9 | 384-O8D2X | 384 | O8 D2 X | 12 | 4 | 0 | 384 no-L+aux |
| 10 | 384-O6D2X L2 | 384 | O6 D2 X L2 | 10 | 4 | 2 | 384 ≥2L+aux+L |
| 11 | 480-O10X L3 | 480 | O10 X L3 | 10 | 4 | 3 | 长 aux+L |
| 12 | 512-O13X2 | 512 | O13 X2 | 13 | 8 | 0 | 512 no-L+aux |
| 13 | 512-O10X L4 | 512 | O10 X L4 | 10 | 4 | 4 | 512 ≥2L+aux |
| 14 | **512-O11 X2 L2** | 512 | O11 X2 L2 | 11 | 8 | 2 | **R-4 nX2+L 修复（原 O13X L1 被替换）** |
| 15 | 512-O12X L2 | 512 | O12 X L2 | 12 | 4 | 2 | 12 ops+aux |

校验（`validate_catalog()` 0 error）：
- 64/128/256/384/512 no-L 与 128/256/384/512 ≥2L 全覆盖（含 384 ≥2L）；
- 短 X ≤128（fmt2/5/6）；X+L（fmt6/8/10/11/13/14/15）；
- **nX≥2 且 nL≥1**（fmt14）且 **nO≥6,nX≥2,nL≥1**（5 guarded ALU+1 literal
  可单 bundle 编码：O6≤11, aux5≤8, L1≤2）；
- 全部格式 `O+D+X+L≤15`、`O+2D≤13`、`nX≤2`、`nL≤4≤effective4≤arch8`；
- 16/64 fmt 码，余 48。

### 7.3 目录 diff 与替换代价（最终）

相对 Round-1 之前 old16：
- **新增**：96-OL、96-OX、128-O2X、128-OXL（短格式） + **512-O11 X2 L2**
  (R-4)；
- **移除**：480-O9D2X L2、512-O10DX L3、512-O11X L3、512-O7D3X L4、
  **512-O13X L1**（R-4 替换）；
- **R-4 候选评估**（n=1000 blended reg + tail，替换不同低价值格式）：
  512-O11X2L2 替换原 fmt14 代价最小（reg +0.149，tail −0.002）；480-O10X2L2
  替换 fmt14 代价 +0.171；替代 fmt15 或更高代价均劣。最终选 512-O11X2L2。
- **常规密度 diff（n=4000, byte_aligned, optimistic D）：**

| mix | p | T4 | old16 | new16 | new−old |
|---|---:|---:|---:|---:|---:|
| ALU-heavy | 0.0 | 41.79 | 45.94 | 46.27 | +0.33 |
| ALU-heavy | 0.5 | 40.96 | 45.06 | 46.02 | +0.95 |
| ALU-heavy | 1.0 | 38.11 | 42.93 | 44.78 | +1.85 |
| m68k-like | 0.0 | 47.00 | 50.99 | 51.08 | +0.09 |
| m68k-like | 0.5 | 46.16 | 50.22 | 51.04 | +0.82 |
| m68k-like | 1.0 | 44.87 | 49.24 | 50.68 | +1.44 |

  （其中 R-4 替换单独贡献 p=.5 +0.25/+0.21 b/op；tail 无退化，收益见 §9.4）

### 7.4 目录大小研究（33 格式，更新）

`catalog_study.py` n=4000：33 格式扩展（updated primary + extras，低于 64
码上限）比最终 16 格式回收 0.35–2.48 b/op（p/size 相关）：

| mix | p | T4 | 16fmt | 33fmt | 16−T4 | 33−T4 |
|---|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 41.79 | 46.27 | 45.92 | +4.48 | +4.13 |
| ALU-heavy | 0.50 | 40.96 | 46.02 | 44.65 | +5.06 | +3.69 |
| ALU-heavy | 1.00 | 38.11 | 44.78 | 42.30 | +6.66 | +4.19 |
| m68k-like | 0.00 | 47.00 | 51.08 | 50.69 | +4.08 | +3.69 |
| m68k-like | 0.50 | 46.16 | 51.04 | 50.09 | +4.88 | +3.93 |
| m68k-like | 1.00 | 44.87 | 50.68 | 48.77 | +5.81 | +3.90 |

维持 16 格式（R4 12–16 带、余 48 码）为草案；扩展为开放点 §12-1。

---

## 8. Gate (g) + B-3/R-1/R-2/R-4 容量与资源契约

### 8.1 CAPACITY（machine-readable）

| 字段 | 值 | 依据 |
|---|---:|---|
| max_payload_slots | 15 | header+15×32=512b；grp_mask 15 bit |
| total_slot_budget_rule | `nO+nD+nX+nL <= 15` | validate 强制 |
| max_ops_per_bundle | 13 | catalog-derived（当前 max a+2b=13）；可升 |
| max_groups_per_bundle | 13 | group 非空且 ops≤13 |
| max_ops_per_group | 13 | 同 bundle 上限 |
| max_literal_slots | 8 | 架构 cap（3-bit index） |
| **max_literal_slots_effective_v1** | **4** | **R-4：catalog max nL=4 是 v1.0 有效 literal 上限**；arch8 留未来 |
| max_x_syllables | 2 | catalog-derived max nX=2 |
| max_aux_bits_per_bundle | 64 | 32 × 2 |
| max_aux_bytes_per_bundle | 8 | 4 × 2（byte_aligned 主方案） |
| aux_x_syllable_bits/bytes | 32 / 4 | X 定义 |
| temp_window | 16 | v0.4.1 §14 独立 |

### 8.2 13 vs 15 裁决与 sentinel 作用

- `max_ops_per_bundle=13` 是 **catalog-derived、可升**：13 vs 15 无硬件位宽
  差异（grp_mask 已15槽；fault slot 0..12 与 0..14 均4bit），但声明15会
  造成 v1.0 无 O14/O15 格式的 checker-legal/unencodable 缺口，故冻结13；
  未来加格式可无 header 改动地提升 capacity 版本。
- **R-1 sentinel** 保证每个格式未用 O/D 槽可明确填充 zero-op，不改变
  padding 成本；encoder 必须填满；decoder 按 DLC-17 跳过。
- `max_x_syllables=2`/aux64/8 同样 catalog-derived，可随容量版本提升。

### 8.3 可编码性契约与 cliff 例子（checker 后续 lane 实施）

bundle 必须满足 ops≤13、groups≤13、ops/group≤13、literal line ≤ effective
4（架构8）、所需 X≤2、aux bytes≤8（aux bits≤64）、总槽≤15；不满足 ⇒
LogicalProvider/checker 拒绝；满足仍须 format-fit（E_FORMAT_NO_FIT）。

| 例子 | 结果 |
|---|---|
| 13 guarded ALU | byte_aligned 13 bytes=104bit >8bytes/64bit；bitpacked 65>64 ⇒ 容量拒绝 |
| 13 adc/sbc | 26 bytes=208bit >8B；且 slot budget 不足 ⇒ 容量拒绝 |
| 13 O ops + 2 literal words (O13L2) | 15 槽在 slot budget 内，但目录无 O13L2 ⇒ E_FORMAT_NO_FIT（容量必要非充分） |
| **5 guarded ALU + 1 literal** | **R-4 已由 fmt14 (512-O11 X2 L2) 修复**：O6≤11、aux5≤8、L1≤2（此前 nX2+L 缺口；greedy packer 可能因 bpo 选择拆分，但单 bundle 编码能力已存在） |
| 9 guarded ALU | 9 bytes>8 ⇒ 容量拒绝 |
| >4 literal words（如 3×64b=6 L slots） | 超过 **effective v1 4**（架构cap8未来）⇒ E_FORMAT_NO_FIT |

**注**：本 lane 只更新机读 CAPACITY 契约+文档；checker/LogicalProvider 实现
更新是后续 lane。

### 8.4 机读完整性（M-4 + R-1/R-2）

`catalog_draft.py`：
- `CAPACITY` 全表 + `cliff_examples` + `effective_literal_limit_note`；
- `opcode_table_256`：256 项（base114/guard20/mod44/**sentinel_o 1**/
  free_reserved 77）：每项含 range/mnemonic/size/cond/family/sentinel、
  `aux_fields` order/name/bits/byte_width/byte_layout/domain、aux bytes/bits、
  `o_operand_bytes`、**`o_operand_schema` opA/opB/opC**（role 与
  allowed_categories：dst→GPR/TEMP、src→GPR/TEMP/SIMM/LITREF、pred→PRED、
  base/index→GPR only、offset→SIMM/LITREF）；sentinel/free 项 schema 全 null；
- `sentinels` 定义（O 0xB2 / D 9 / encoder 规则 / 为什么不用 header op-count）；
- `x_modes`（byte_aligned FINAL；lane_split REJECTED；bitpacked legacy）；
  cross-X/overflow/decode-cost；
- `literal_rules`（含 non_canonical、unreferenced L、w_scope）、
  `simm_encoding_rules`（negative raw bits）、`operand_category_rules`
  （mem base/index GPR-only、offset SIMM/LITREF、imm12 literal range、AMO/st
  data categories、operand≤3 note）、`decoder_legality_rules` DLC-01..20、
  `d_decoder_rules`（含 sentinel/reserved）；
- `validate_catalog()`：槽预算、ops、nX、nL effective==catalog max、aux
  bits/bytes、capacity 自洽/catalog maxima、coverage（no-L/≥2L/short X/
  nX2+L/nO≥6+nX2+nL1）、opcode table 256/sentinel uniqueness/zero fields/
  free77 0xB3 起、schema length3 & roles base/index/offset categories、
  D opcode 0..15 partition、sentinel encodability。返回 `[]`。

---

## 9. 密度验证（最终，n=4000, seed=1234, synthetic proxy rates）

### 9.1 主表（含 X 三模式与 D 两模型）

| mix | p | T4 | bp(否决) | hyb(否决) | **ba FINAL** | ba−bp | pad% | dpx%opt | dpx%con(UB) | ba con bpo | auxB/op | X槽/op |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 41.79 | 45.87 | 45.93 | **46.27** | +0.40 | 3.82 | 0.0 | 0.0 | 46.27 | 0.23 | 0.09 |
| ALU-heavy | 0.25 | 41.62 | 45.85 | 45.99 | **46.28** | +0.43 | 3.84 | 1.1 | 0.4 | 46.21 | 0.23 | 0.10 |
| ALU-heavy | 0.50 | 40.96 | 45.42 | 45.55 | **46.02** | +0.59 | 4.05 | 4.0 | 1.1 | 46.26 | 0.23 | 0.10 |
| ALU-heavy | 0.75 | 39.53 | 45.06 | 45.14 | **45.58** | +0.52 | 4.28 | 7.8 | 2.1 | 46.07 | 0.23 | 0.10 |
| ALU-heavy | 1.00 | 38.11 | 44.34 | 44.44 | **44.78** | +0.43 | 4.27 | 13.3 | 4.0 | 46.01 | 0.23 | 0.10 |
| m68k-like | 0.00 | 47.00 | 50.65 | 50.72 | **51.08** | +0.43 | 5.15 | 0.0 | 0.0 | 51.08 | 0.25 | 0.10 |
| m68k-like | 0.25 | 46.67 | 50.68 | 50.74 | **51.13** | +0.45 | 5.27 | 0.7 | 0.1 | 51.10 | 0.25 | 0.10 |
| m68k-like | 0.50 | 46.16 | 50.62 | 50.71 | **51.04** | +0.42 | 5.42 | 2.0 | 0.5 | 51.18 | 0.25 | 0.10 |
| m68k-like | 0.75 | 45.62 | 50.67 | 50.77 | **51.03** | +0.36 | 5.75 | 4.1 | 1.1 | 51.10 | 0.25 | 0.10 |
| m68k-like | 1.00 | 44.87 | 50.24 | 50.35 | **50.68** | +0.44 | 6.14 | 7.0 | 2.4 | 51.20 | 0.25 | 0.10 |

- sentinel 显式计数且不改变密度（padding 槽不变）：p=.5 ALU O-sentinel 85 /
  D-half sentinel 40；m68k 239 / 38；`pack_v1` 断言 sentinel slots ≤ padding
  slots。§2.3/7.3 的所有密度模型从旧到下均以 sentinel 填充模型重跑，数值
  与未显式填充时期一致（仅格式替换造成差值）。
- ba−bp 验证 oracle 估 +0.3–1.0（ALU +0.40..+0.59，m68k +0.36..+0.45）。
- dpx%opt 与 dpx%con(UB) 均列出；constrained 标注 **UPPER BOUND**（只建模
  adjacency+canonical+R6 RAW/WAW；suffix/group constraints 未建模）。
- pad% 3.8–6.1%，与 T4 同量级。

### 9.2 成本叙事（M-2）

- 不做任意 catalog-vs-aux 分解。**总成本 vs under-modeled T4（p=.5，ba）**：
  ALU 40.96→46.02 **+5.06 b/op**；m68k 46.16→51.04 **+4.88 b/op**。T4 没有
  guard/modifier/4–5op 承载且 D 语义/容量未闭合；该成本包含 R-4 替换与短
  格式替换（§7.3）。RVC 级密度在冻结 R4 下不可达；spec 无密度门；密度是
  编译器可调优目标，不是冻结门。

### 9.3 D pair capture（p=.5）

ALU optimistic dpx 4.0% / constrained UB 1.1%（bpo 46.02→46.26，+0.25）；
m68k 2.0% / 0.5%（51.04→51.18，+0.14）。corpus D-capable UB 15.9%/29.7%；
窗口内 smoke 7.3%/程序 0%。维持 D8 + unsigned SIMM0..7。

### 9.4 Tail-heavy（B-2，n=2000, seed=1234）

`tail_density.py`（**SYNTHETIC forced-segment proxy model**，非实测二进制
布局；1–3 op 分段 40/35/25%；byte_aligned，optimistic D **upper bound**；
seed 已修为 args.seed）：

| mix | p | T4 tail | old16 tail | new16 tail | new−old | new−T4 |
|---|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 65.06 | 96.64 | **72.48** | −24.16 | +7.42 |
| ALU-heavy | 0.50 | 64.11 | 96.64 | **72.48** | −24.16 | +8.37 |
| ALU-heavy | 1.00 | 61.81 | 96.64 | **72.48** | −24.16 | +10.67 |
| m68k-like | 0.00 | 70.00 | 103.78 | **77.10** | −26.67 | +7.10 |
| m68k-like | 0.50 | 69.44 | 103.78 | **77.10** | −26.67 | +7.66 |
| m68k-like | 1.00 | 67.73 | 103.78 | **77.10** | −26.67 | +9.38 |

短格式使用（p=.5）：96-OL 162/245、96-OX 133/143、128-O2X 179/178、
128-OXL 35/49（ALU/m68k）。R-4 fmt14 不影响 tail（n=2000 tail 数值不变）。

### 9.5 Guard 敏感度与 W 备选（ba，p=.5）

| mix | guard% | bpo | pad% | auxB/op | W_alt_lb_delta |
|---|---:|---:|---:|---:|---:|
| ALU-heavy | 5.0 | 45.55 | 5.0 | 0.13 | +1.51 |
| ALU-heavy | 10.0 | 45.66 | 4.1 | 0.18 | +2.78 |
| ALU-heavy | 15.0 | 45.96 | 4.0 | 0.23 | +4.12 |
| ALU-heavy | 14.4 (synthetic) | 46.02 | 4.1 | 0.23 | +3.92 |
| m68k-like | 5.0 | 50.73 | 5.5 | 0.19 | +2.99 |
| m68k-like | 10.0 | 51.03 | 5.4 | 0.24 | +4.36 |
| m68k-like | 15.0 | 51.50 | 5.7 | 0.29 | +5.70 |
| m68k-like | 10.4 (synthetic) | 51.04 | 5.4 | 0.25 | +4.48 |

---

## 10. Decoder 合法性完整规则（B-4 + R-2/R-3/R-4）

机读 `catalog_draft.DECODER_LEGALITY_RULES`（DLC-01..20）；class F =
格式级 ILLEGAL（decoder 必须报），C = 接受语义规则。

| ID | 规则 |
|---|---|
| DLC-01 | fmt≥16 或保留 fmt 码 ⇒ ILLEGAL |
| DLC-02 | header reserved[31:21]≠0 ⇒ ILLEGAL |
| DLC-03 | LIT-ref width=0：index < nL，否则 ILLEGAL |
| DLC-04 | width=1：index 偶数且 index+1 < nL，否则 ILLEGAL |
| DLC-05 (C) | 非规范 64-bit（值落 signed32）：decoder **必须接受并解完整 64-bit lo/hi**；encoder 负责规范化 |
| DLC-06 | 未用 O operand bytes（schema 非 null 位置之外）必须 `0x00`，否则 ILLEGAL |
| DLC-07 | cmp pair dst pd 偶数 p2..p30；p0/奇数 ILLEGAL |
| DLC-08 | 谓词逻辑单 dst p1..p31；p0 ILLEGAL |
| DLC-09 | carry cout aux p1..p31（p0 ILLEGAL）；cin 可 p0；guard/sel pq 可 p0 |
| DLC-10 | 非法 modifier：atomic op be=1 或 ord=3(.so) ⇒ ILLEGAL；atomics 仅 ord none/aq/rl；load/store 8 组合合法 |
| DLC-11 | X 溢出：byte_aligned Σaux_bytes>4*nX；lane_split nPred/nMod>4*nX；legacy bits>32*nX ⇒ ILLEGAL |
| DLC-12 | grp_mask：last_op_slot=最高含 ≥1 真实 op 的槽。slot j 为 X/L、slot j 为零 op（sentinel O 或两半 sentinel D）、j==last_op_slot（R-2 trailing-group hole：最后 op-bearing 槽后不得有边界）、或 j≥payload_slots ⇒ bit 必须 0；仅当 O/D 槽含 ≥1 真实 op 且 j<last_op_slot 时可 1；否则 ILLEGAL |
| DLC-13 | 未用/保留位必须 0：X 记录高位（pred[7:5]/mod[7:3]）、未消耗 X 字节、未引用 L 槽、sentinel 字段、D `not` C=0 且 C_imm=0（显式）；L pair-half 引用计数：width1 声明 even(base 64-low)+base+1(64-high)，width0 声明单槽(32)；每槽仅一种一致角色（同角色重复引用允许去重共享）；32/64 重叠或 pair 重叠 ⇒ ILLEGAL；literal tracking 忽略 sentinel 槽；否则 ILLEGAL |
| DLC-14 | D opcode 10..15 reserved ⇒ ILLEGAL；9 为 sentinel（DLC-17）；D 操作数 GPR r0–7/SIMM0–7；`not` C/C_imm=0 |
| DLC-15 | 格式容量不变量（O+D+X+L≤15, O+2D≤13, nX≤2, nL≤8/effective4）由 catalog validation 保证 |
| DLC-16 | **.so-on-AMO（spec erratum v0.4.2）**：nwisa.md v0.4.2 §16.4 memory row 限制 .so 仅 load/store；atomics 仅 .aq/.rl；拒绝 atomic `.so`/`.be`（与 nwisa_spec 一致） |
| DLC-17 | **R-1 sentinel**：O 0xB2 / D 9 解码为 0 操作；不计 program order/fault/R6/group；sentinel 字段全 0（O opA/B/C=0；D A/B/C/flags=0）；grp_mask on zero-op/sentinel 槽必须 0；sentinel 不得携带 literal/aux 引用；encoder 必须填满全部未用 O/D 半槽，否则 ILLEGAL |
| DLC-18 | **R-2** reserved free O **0xB3–0xFF 在 v1.0 格式级 ILLEGAL**（77 码保留 V/M/A；未来版本仅在版本升级后可分配） |
| DLC-19 | **R-2 operand-category schema**：每 O operand byte category 必须在 `opcode_table_256[opcode].o_operand_schema[pos].allowed_categories` 内（GPR/TEMP/PRED/SIMM/LITREF；FPR v1 不允许）；mismatch ILLEGAL；base/index 仅 GPR；offset 仅 SIMM/LITREF；AMO/SC data rt GPR/TEMP；st data rt GPR/TEMP/SIMM/LITREF；未用位置 0x00 |
| DLC-20 | **R-2 memory offset range**：offset byte 为 LITREF 时解析 sign-extended 32-bit literal 必须落 [-2048,2047]，否则 ILLEGAL；更大 offset 用显式 add+indexed；SIMM signed6 恒在范围 |
| SIMM 规则 | negative SIMM raw two's-complement（-1=0x3F）、decoder sign-extend bit5；shift 低6 raw；D SIMM unsigned0..7 |
| D 规则 | D reserved 10..15 ILLEGAL；D sentinel9；`not` C/C_imm=0；D 两半同 group；fault slot 低半→高半 |

---

## 11. 译码复杂度（R-5 后）

| 机制 | 规模 | 深度/mux | 说明 |
|---|---|---|---|
| 6-bit fmt + 16 格式 | format ROM 16×15 slot-kind ~480b | fmt0级 + ROM 4级 + slot 字段 ≤2级（4 类） | 固定槽位并行 |
| **X byte_aligned FINAL** | opcode→aux_bytes 表 256×2b；byte offset 前缀和 ≤13 槽 ~4 级加法树；≤8:1 byte-lane mux 3 级；固定位切片 | **~7 级**，无 variable shift | 并行 O/D 字段；R-5 冻结；时序失败只做实现侧流水/µop cache 缓解 |
| lane_split | 双序号前缀计数 + lane mux + 5b/3b 切片 | ~7 级 | **否决备选**（rule-12 不可后冻结升级） |
| bitpacked legacy | 256 表 + 前缀 + 64b 可变移位 | ~10–12 级 | 否决 |
| W 宽音节 | 64b 固定布局 | ~2 级 | 否决（密度 +3.92/+4.48 b/op） |
| D8 + sentinel | D 表 0..8 函数 + 9 sentinel + 10..15 reserved；flags 3b；form mux | 1 级查表 +1 级 mux；两半并行 | sentinel 零 op 跳过；无 group 元数据 |
| 64-bit literal | LIT-ref width+index；边界/pair-half 角色检查；L mux | 比较 + 3 级 mux | encoder 规范化；decoder 接受非规范 |
| sentinel O 0xB2 | opcode 比较；零 op；字段零校验 | 1 级比较 | header op-count 免去 |

---

## 12. 开放裁决点（第 2 轮更新）

**已关闭（本轮 oracle 裁决/实现）：**
- R-1 sentinel O 0xB2/ D9，预算 179/256、free77；
- R-2 六项 DLC 补洞（reserved O 0xB3–0xFF、operand schema、imm12 范围、
  trailing group、DLC-13 精度、negative SIMM）；
- R-3 .so erratum v0.4.2 对齐（DLC-16）；
- R-4 fmt14 = 512-O11 X2 L2、effective literal4、cliff examples；
- R-5 byte_aligned 为 v1.0 最终编码；lane_split/W 不得作后冻结换编码；
- 前轮开放点 2（lane_split 升级）关闭（明确否决）。

**仍开放（不阻塞本提案）：**
1. **目录大小 16 vs 33 扩展**：33 格式回收 0.35–2.48 b/op（§7.4），但突破
   R4 12–16 带并消耗格式码（余31）。建议维持 16。
2. **真实 guard/modifier 频率标定**：当前 synthetic proxy；需真实 NWISA
   编译器/DBT 流重跑（guard 5–15% 敏感度已给）。
3. **X byte_aligned 译码 RTL 时序/面积验证**：~7 级为代理估计；本项目无
   NWISA 译码 synthesis flow。**若后冻结时序失败，缓解仅实现侧（decode
   pipelining/µop cache），不得换编码（R-5）**——此为实现验证项，不是编码
   备选。
4. **LIT-ref >8 槽演进**：3-bit index 上限 8；v1.0 effective4；未来 >8 需
   新操作数类别/转义或改 LIT-ref（规则12）。
5. **spec-grooming note（非本 lane 修改）**：li/nop 与 nwisa.md/toolchain
   对齐；当前保留 li/nop 各1（178语义+sentinel=179）；若降伪操作，语义变
   176（+sentinel=177）。由 orchestrator 处理 nwisa.md。
6. **`.w` unsigned32 归一化**：可选 assembler/encoder 优化范围已文档化；
   是否默认启用属工具链策略（decoder 语义不变）。
7. **格式替换偏好**：最终 16 格式按密度+tail 选择（短格式 + R-4 fmt14）；
   若 oracle workload 更偏长 bundle，可在 16 槽内重调并重跑两套 workload。

---

## 13. 交付物、复现与验证记录

### 13.1 交付物

- `doc/arch/nwisa/encoding-v1-design.md`（本文件）
- `core/nwisa/analysis/opcode_budget.py` — 精确预算/分配/EMPTY sentinel0xB2/
  D sentinel9/D 68 组合
- `core/nwisa/analysis/catalog_draft.py` — 最终 16 目录、CAPACITY、
  sentinel、X byte_aligned final/lane_split rejected、256 opcode 表含
  o_operand_schema、literal/SIMM/operand/decoder DLC-01..20、扩展校验
- `core/nwisa/analysis/measure_corpus.py` — 真实汇编器语料（idx>63、UB 标注、
  synthetic 标注、aux bits/bytes）
- `core/nwisa/analysis/make_programs.py` + `programs/*.nwisa`
- `core/nwisa/analysis/density_v1.py` — T4 vs bp/hyb/ba、D opt/con(UB)、
  sentinel 显式计数、guard 敏感度、W alt
- `core/nwisa/analysis/tail_density.py` — 尾负载（seed 修复；synthetic 标注）
- `core/nwisa/analysis/catalog_study.py` — 16 vs 33 目录研究（更新）

### 13.2 精确复现命令（全部 exit 0）

```bash
cd /home/yanlu/m68k-c910
python3 core/nwisa/analysis/opcode_budget.py
python3 core/nwisa/analysis/opcode_budget.py --json
python3 core/nwisa/analysis/catalog_draft.py
python3 core/nwisa/analysis/make_programs.py
python3 core/nwisa/analysis/measure_corpus.py
python3 core/nwisa/analysis/density_v1.py --n 4000 --seed 1234
python3 core/nwisa/analysis/tail_density.py --n 2000 --seed 1234
python3 core/nwisa/analysis/catalog_study.py --n 4000 --seed 1234
```

### 13.3 验证记录（如实）

- 已运行上述全部命令，exit 0；`py_compile` 全部 analysis 脚本通过；
  `catalog_draft.validate_catalog()` 返回 `[]`（含 R-1 sentinel 一致性
  O0xB2/D9/free77 0xB3–0xFF、opcode_table 256 项 schema 3 位且 base/index
  GPR-only/offset SIMM-LITREF、nO+2nD≤13、O+D+X+L≤15、nX≤2、aux 64b/8B
  capacity 自洽、catalog maxima 一致、effective nL=4==catalog max nL、
  coverage no-L/≥2L/short X/nX2+L/nO≥6+nX2+nL1）。
- `opcode_budget.py` 输出：语义 178 + sentinel 1 = 179/256, free 77,
  D 68/128, sentinel D9, reserved10..15。
- `density_v1.py --n 4000` 复现 §9.1/9.3/9.5；`tail_density.py --n 2000`
  复现 §9.4；`catalog_study.py --n 4000` 复现 §7.4；sentinel 断言通过且
  density 与未显式填充一致（仅格式替换变化）。
- 未运行/跳过：完整 `run_tests.py`（非本 lane 指派）；NWISA 译码器 RTL
  synthesis（无 flow）；checker 实现更新（后续 lane，本 lane 仅契约+文档）。
- 未修改 `nwisa.md`/`tc-design`/`encoding-validation.md`/既有 toolchain 文件；
  未 commit。

---

## 附录 A：opcode 预算逐 mnemonic（语义 114；+20+44=178；+O sentinel=179；free77）

| mnemonic | class | size/cond | 码点 |
|---|---|---|---:|
| add/sub/and/or/xor/not | INT_ALU | w,d | 2 each (=12) |
| sll/srl/sra | INT_SHIFT | w,d | 2 each (=6) |
| neg/mov | INT_ALU | pseudo→sub/or | 0 |
| mul | INT_MUL | w,d | 2 |
| mulh/mulhu/mulhsu | INT_MUL | d | 1 each (=3) |
| div/divu/rem/remu | INT_DIV | w,d | 2 each (=8) |
| add.c/adc/sub.c/sbc | INT_ALU | 64 only | 1 each (=4) |
| pand/por/pxor/pnot/pmov | PRED_OP | — | 1 each (=5) |
| cmp | CMP_TEST | 10 cond×w,d | 20 |
| sel | SEL_CMOV | d | 1 |
| ld/ldx | LOAD | b,bu,h,hu,w,wu,d | 7 each (=14) |
| st/stx | STORE_ADDR | b,h,w,d | 4 each (=8) |
| lr/sc | LOAD/STORE_ADDR | w,d | 2 each (=4) |
| amo* (9) | ATOMIC | w,d | 2 each (=18) |
| jmp/call/ret | BRANCH | — | 1 each (=3) |
| syscall/ebreak | SYSTEM | — | 1 each (=2) |
| fence/ifence | BARRIER | — | 1 each (=2) |
| nop/li | INT_ALU | — | 1 each (=2) |
| **语义合计** | | | **114** |
| guard 变体 | | | +20 |
| modifier 变体 | | | +44 |
| **语义 op 总** | | | **178** |
| **O sentinel EMPTY (0xB2)** | | | **+1** |
| **已分配 / free** | | | **179 / 77** |
