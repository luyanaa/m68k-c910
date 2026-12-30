# NWISA v1.0 编码重设计提案（Lane ENCRE）—— 修订轮 3（冻结候选版）

> 状态：**FREEZE-CANDIDATE（oracle FREEZE APPROVED；第 3 轮 R-6..R-13 +
> 最终非阻塞 errata E-1..E-3 已应用，待执行 v1.0 编码冻结盖章；纯文档/
> 精度修订，未改 format/opcode/DLC 语义）**，2026-12-30。
> 上游语义：`doc/arch/nwisa.md` **v0.4.3**（commit b48a2d0；含 R-14
> operand-category precision、R-15 Q13 rulings、v0.4.2 `.so` erratum）。
> `nwisa_spec.py` = `nwisa-v0.4.3-semantic-freeze`（只读导入）。
> 本文件应用 R-6..R-13 全部 blocking/major/minor amendments；保留 R4 冻结
> 方向（格式目录制变长、6-bit 格式号、Scheme A6 操作数字节、尾部固定
> literal 槽、8-bit opcode、group 掩码入 header）；**X byte_aligned 为
> v1.0 最终编码（R-5），不得后冻结换编码**。
> 证据由 `core/nwisa/analysis/` 脚本基于真实汇编器与 `nwisa_spec.py` 生成；
> 复现命令见 §13.2。**没有剩余编码设计选择点；仅余实现验证项（§12）**。

---

## 0. 摘要与 R-6..R-13 闭合

### 0.1 Gate (a)–(g) 摘要（最终）

| 门 | 机制 / 闭合 | 最终定量证据 |
|---|---|---|
| **(a)** 4–5 op | 共享 32-bit X，**byte_aligned FINAL**（1 byte/guard/谓词/mod，adc/sbc 2B）；O 操作数字节 ≤3 | O 字节 max=3（合成语料 avg 2.66/2.75 B/op）；ba−bitpacked = ALU +0.40..+0.59 / m68k +0.36..+0.45 b/op；W 再差 +3.92/+4.48 b/op |
| **(b)** guard/modifier | X byte 5b guard/谓词 + 3b modifier；presence opcode 变体 +20/+44；`.so` load/store（含 ldx/stx）仅，atomic aq/rl | **语义 177/256 + O sentinel 0xB1 = 178/256，free 78（0xB2–0xFF）**；完整 modifier 组合反事实 311/256 溢出 +55；synthetic guard 5.96%/13.21%，mod 5.30%/6.74% |
| **(c)** 64-bit literal | LIT-ref width1+index3；64b 偶对齐 pair 低字先恒 LE；canonical width/dedup；非规范 64b decoder 必须接受解全 64b | literal 需求 smoke 7.95%/synthetic 24.83% ops；effective literal4 / arch8；DLC-03/04/05/13/20 |
| **(d)** D 音节 | D8 op4+A3+B3+C3+flags3；B/C 由 flags 选 GPR r0–7 或 SIMM unsigned0–7；9 函数 0–8 + **sentinel9** + reserved10..15；两半同 group | 合法 op/variant **68/128**；D 窗口 smoke7.3%/synth0%；D-capable UB 15.9%/29.7%；pair opt4.0/con(UB)1.1（ALU p=.5） |
| **(e)** opcode 预算 | 54 项展开；neg/mov/**li** 伪操作 0；nop 实码；reg/imm 0 | **base 113 + guard20 + modifier44 = 语义177**；+O sentinel 0xB1 = **分配178/256**，**free 78**（0xB2–0xFF，v1.0 ILLEGAL，保留 V/M/A）；D 表 68/128 |
| **(f)** 目录覆盖 | 最终 **16 格式**（R4 带内、budget FINAL，R-10 不再加格式）；短 X + R-4 fmt14 512-O11X2L2 修复 nX2+L | 目录校验 0 error；合法长度 `{64,96,128,256,384,480,512}`；tail −24.16/−26.67 b/op；cliff shapes 见 §8.2/§8.3 |
| **(g)** 容量契约 | CAPACITY 全字段 + R-10 cliffs + R-6/7 CF/trap/empty + R-9 branch width + R-11 no rc field | 13 catalog-derived/可升；effective literal4；5 guarded+1L 由 fmt14 编码；cliff 频率见 §8.3（**>1% 警告**） |

### 0.2 R-6..R-13 闭合状态（本轮）

| 条目 | 状态 | 实现摘要 |
|---|---|---|
| **R-6 CF/trap DLC** | **Closed** | DLC-21：计数忽略 sentinel；每 bundle 至多 1 个 real CF（jmp/call/ret），且必须属于最后一个非空 group（last nonempty group = 含 last_op_slot 的 group；group 由 real op 槽间 grp_mask 界定；尾随 sentinel/X/L 不产生 group）；每 bundle 至多 1 个 real trap（syscall/ebreak）；违规格式级 ILLEGAL；trap+CF 同 bundle 合法（各自 1 限制）。新增 `CONTROL_FLOW_TRAP_RULES` 机读。 |
| **R-7 empty-bundle** | **Closed** | DLC-22：bundle 必须含 ≥1 real non-sentinel op；全 sentinel bundle ⇒ 格式级 ILLEGAL（与 parser 拒绝空 `.bundle` 一致）；last_op_slot 仅对非空 real op 集定义；使用 last_op_slot 的规则仅适用非空 bundle。 |
| **R-8 D fault-slot/group** | **Closed** | `D_DECODER_RULES` 更新：D sentinel half 排除 program-order/fault-slot 计数/R6/group；real halves 按 **H0(bits[31:16], program-order first/"low") → H1(bits[15:0], program-order second/"high")** 排序，fault-slot index 在 real ops 间紧凑编号；sentinel half 非 group 成员；mixed real+sentinel D 槽含 1 real op 可带 grp 边界；both-sentinel 槽为零 op 槽 grp bit=0。可选 canonical 放置注记：real 放 H0(bits[31:16])、sentinel 放 H1(bits[15:0])；decoder 对称接受。 |
| **R-9 branch-offset width** | **Closed** | 直接 jmp/call target = SIMM signed-6 或 **LITREF width=0 only**（32-bit signed byte offset，±2GB，PC-relative base=current bundle start，reloc PC-rel32 per spec §7.2）；width=1 64-bit branch LITREF ⇒ 格式级 ILLEGAL（DLC-23）；memory offset LITREF 必须 width=0 且 sign-extended 值 ∈[-2048,2047]，width=1 ⇒ ILLEGAL（DLC-20）；取指对齐仍是运行时 fetch-alignment exception（§16.1-3），非 decoder ILLEGAL；机读 `BRANCH_OFFSET_RULES`。 |
| **R-10 capacity cliffs** | **Closed（决策：文档化，不加格式）** | 16-format budget FINAL；CAPACITY 增 **6 个 cliff shapes（CLIFF-1..CLIFF-6；E-1 补 11 ops+3L）** + cliff_examples + checker_contract 明确引用 `max_literal_slots_effective_v1=4`。新增 `cliff_frequency.py` 量化：**smoke CLIFF-1/CLIFF-3 各 1/25=4%（s05 bundle1）、synthetic programs CLIFF-2 5/87=5.75%（combined 4.46%），density streams 0/1313；>1% 已按 oracle 要求 prominent 报告（§8.3）——决策仍为权威且 s05 实为 16 槽 >15 容量过载（E-2，strengthens no-new-format）；split obligation 属 compiler/bundler 在 bundle construction 时，已形成显式 unencodable `.bundle` 必须报 `E_FORMAT_NO_FIT`，encoder 不得透明拆分。** |
| **R-11 resource-class hint** | **Closed** | v1.0 编码无 resource-class hint 字段；`{rc=N}` 为逻辑层注解，checker/allocation analysis 使用，从不编码进 binary；encoder 丢弃；decoder 无字段；无 parser 不对称（hint 接受属 frontend 行为）。机读 `RESOURCE_CLASS_HINT.encoded_in_v1_binary=False`。 |
| **R-12 li / spec v0.4.3** | **Closed** | `li` 仅为 assembler pseudo（`li ≡ or.d rd,r0,lit`），**永不编码**；opcode_budget/catalog opcode_table 移除 li；**语义 177 + sentinel1 = 178/256，free 78（0xB2–0xFF）**；O sentinel 重编号 **0xB1**（pre-freeze renumbering 免费）；base codes 0x00–0x70(113), guard 0x71–0x84(20), mod 0x85–0xB0(44), sentinel 0xB1(1), free 0xB2–0xFF(78)。`nop` 保留为真实分配操作。spec 版本引用全部更新到 **v0.4.3**；`nwisa_spec.py` 中 li 表项在 opcode 分配中特判 pseudo（不改 spec 文件）。 |
| **R-13 wording** | **Closed** | DLC-11 只写 byte_aligned `Σaux_bytes >4*nX`（删除 lane_split/legacy）；DLC-17 把 encoder-fill 改为 **encoder contract**（decoder 不可检测，不是 decoder ILLEGAL 条件）；DLC-16 明确 `.so` 适用于 plain load/store **含 indexed ldx/stx**（nwisa_spec 允许 ld/st/ldx/stx 全部四 modifier；atomics aq/rl only）；D sentinel optional canonicalization note 已加。 |

| **E-1 cliff taxonomy** | **Closed** | CLIFF-6 = 11 ops + 3 literal words（X0/X1；14–15 槽，capacity 内）；CLIFF-1 标签改 `≥1 literal word`；validate_catalog `max_ops≥11 & nL≥3` 替代 nL≥4；§8.3 增 smoke s03_mul_div bundle0（10 ops / 5 dedup literal words > effective4）第二不可编码 smoke bundle。 |
| **E-2 cliff narrative** | **Closed** | s05 bundle1 记录为 **16 payload slots >15 capacity-overloaded**（13 non-D-eligible ops+2X+1L；非目录格式缺口；无论加何格式在 15-slot header capacity 内永久不可编码 → 强化 no-new-format）；**删除 “encoder must split”**：split obligation 属 compiler/bundler 在 bundle construction 阶段；已形成显式 unencodable `.bundle` 必须产生 `E_FORMAT_NO_FIT` error；encoder 绝不透明拆分（exception granularity/fault-slot PC/@n scope）。 |
| **E-3 normative bit layout** | **Closed** | §2.5 增：Scheme A6 完整 byte 真值表 + **LITREF 精确前缀 bits[7:6]=10, bit5=0, bit4=1**（PRED bit5=1 消歧）；O 字节偏移 `opcode bits[31:24]/opA[23:16]/opB[15:8]/opC[7:0]`，LE byte0=opC, byte1=opB, byte2=opA, byte3=opcode；D half **H0=program-order first/low=bits[31:16]**，**H1=second/high=bits[15:0]**；DLC-13 显式覆盖 carry_cout/carry_cin byte bits[7:5]=0。机读 O/D/A6 layout dicts。 |

（Round-2 的 R-1..R-5 仍保持生效；R-5 的 byte_aligned FINAL 仍冻结。）

---

## 1. 需求输入与 spec 对齐（v0.4.3）

### 1.1 O 操作数字节 ≤3 assumption note

全部 `nwisa_spec` 操作展开后 O 操作数字节 ≤3（sel/carry/guard 谓词额外字段
移入 X）；`opcode_table_256` 对 256 项校验 `o_operand_bytes≤3`、
`len(o_operand_schema)==3`。合成代表语料（真实汇编器；**synthetic proxy，
非真实编译器/DBT**）：smoke 151 ops + 3 合成程序 757 ops，O 字节 max=3
（smoke 3B:115/151；prog 649/757），平均 2.66/2.75 B/op；byte-aligned
aux bytes/op 0.20/0.22，packed bits/op 0.89/0.98。Synthetic 比例均标注。

### 1.2 内存/谓词操作数类别（v0.4.3 R-14/R-15 对齐）

核对 nwisa.md **v0.4.3 §16.3 (erratum R-14)** 与 `nwisa_spec`（spec-conformant）：
- **MEM base/index：架构 GPR only**（r0..r63；parser 拒绝 @n 作地址）；
- **AMO/SC 数据 rt**：`KINDS_DATA=(ARCH_REG, LOCAL_TEMP)` ⇒ GPR 或 `@n` TEMP
  （不允许 imm/literal）；
- **st 数据 rt**：`KINDS_SRC` ⇒ GPR/TEMP/SIMM/LITREF（unrestricted source data）；
- MEM offset：SIMM 或 LITREF（width=0 only），**永不为 GPR/TEMP**；base_idx
  索引仅 GPR。
- R-15 Q13：link register = **r31 architectural**（call/ret 隐式 r31）；syscall
  ABI 由 spec 处理；本编码无 link-register 字段（隐式固定 r31），无额外编码
  影响；call/ret 操作数与 opcode 不变。
- 机读 `OPERAND_CATEGORY_RULES` 与 `o_operand_schema` 已与 v0.4.3 对齐。

---

## 2. Gate (a)：X 编码（byte_aligned FINAL）与 sentinel R-1/R-8

### 2.1 方案结论

- O 32-bit：opcode8 + 3×8 操作数字节 = 24；额外谓词字段超出 32-bit
  （sel/add.c 37b, adc 42b）⇒ 纯 opcode 子块不可行；W 64-bit 宽音节密度
  再差 +3.92/+4.48 b/op（§9.5）⇒ 否决。
- 共享 X 音节（32 bit）— **byte_aligned FINAL**（R-5）：
  每 guard/sel_pq/cout/cin/modifier 字段 1 byte（bits 布局见 §2.2），adc/sbc
  2 bytes。跨 X 槽 **ALLOWED-WITH-RULE**：格式内 X 拼接为 `4*nX` 字节数组，
  2-byte 字段可跨 X0/X1，单 byte 不跨，越界 ⇒ ILLEGAL；溢出
  `Σaux_bytes > 4*nX` ⇒ 格式级 ILLEGAL（DLC-11，仅 byte_aligned 措辞）。
- 译码 ~7 级（前缀和 ~4 + 8:1 byte lane mux3 + 固定位切片），无 variable
  shift。**R-5：后冻结若时序失败，缓解仅实现侧（decode pipelining/µop
  cache），绝不换编码**；lane_split（回收 0.26–0.47 b/op）与 bitpacked/W 是
  明确否决备选（rule-12 不可后冻结升级）。

### 2.2 byte_aligned 字段布局

| aux 记录 | bytes | bit 布局 |
|---|---:|---|
| guard_predicate | 1 | bits[4:0]=p0..p31；bits[7:5]=0 |
| sel_pq | 1 | bits[4:0]=p0..p31；bits[7:5]=0 |
| carry_cout | 1 | bits[4:0]=p1..p31（p0 ILLEGAL）；bits[7:5]=0 |
| carry_cin | 1 | bits[4:0]=p0..p31（p0 合法 +1）；bits[7:5]=0 |
| modifier | 1 | bits[2:0]={be,ord[1:0]}；bits[7:3]=0 |
| adc/sbc | 2 | byte0=cout，byte1=cin |

Allocation：program order over O slots（D ops aux=0）；`offset=Σ prior aux_bytes`；
lane=`offset//4`，slot byte=`offset%4`；未消耗 X byte=0x00，记录保留高位=0。

### 2.3 R-1/R-8 sentinel（O **0xB1**，D **9**）

- **O sentinel opcode 0xB1 `EMPTY`**；**D sentinel opcode 9**：解码 zero ops；
  不计 program order、fault-slot、R6 dependency、group membership；字段必须
  全 0（O opA/B/C=0x00；D A/B/C=0 flags=0）；zero-op/sentinel 槽 grp_mask bit
  必须 0；不得携带 literal/aux 引用。
- Encoder contract：encoder MUST 填满所有未用 O 槽与未用 D 半槽（含单 op D
  槽另一半）为 sentinel；**该 fill 义务是 encoder contract，decoder 不可
  检测**（DLC-17）。
- **R-8 D fault/group**：sentinel D half 排除 fault-slot/program-order/R6/group
  计数；real halves 按 **H0(bits[31:16], program-order first/low) → H1
  (bits[15:0], program-order second/high)** 排序，fault-slot 在 real ops 中紧凑
  编号；mixed real+sentinel D 槽有 1 real op 可带 grp 边界；both-sentinel 为零
  op 槽 grp bit 0。Optional canonical placement：real H0(bits[31:16]) / sentinel
  H1(bits[15:0]) 建议；decoder 对称接受。
- 为什么不用 header op-count：需 duplex-aware 计数 + count/sentinel pattern
  一致性校验，decoder 校验更复杂无收益；sentinel 每槽自描述。
- 预算：O sentinel 占 **0xB1**；语义 op 177 + sentinel 1 = **178/256**；
  **free 78 = 0xB2–0xFF**（v1.0 ILLEGAL reserved V/M/A）。

### 2.5 E-3 规范 bit-level 布局（normative，decoder-critical）

**Scheme A6 操作数字节（8-bit）完整判别真值表**（bits[7] MSB）：

| bits[7:6] / 条件 | 类别 | 载荷编码 |
|---|---|---|
| `00` | GPR | bits[5:0] = r0..r63 |
| `01` | FPR | bits[5:0] = f0..f63（v1 预留/no F） |
| `10`, bit5=0, bit4=0 | TEMP | bits[3:0] = @n 0..15 |
| `10`, bit5=0, bit4=1 | **LITREF** | **精确编码前缀 `bits[7:6]=10, bit5=0, bit4=1`**（与 PRED bit5=1 消歧）；bit3=width（0=32b,1=64b）；bits[2:0]=base L 槽 0..7 |
| `10`, bit5=1 | PRED | bits[4:0] = p0..p31（bit5=1 与 TEMP/LITREF 消歧） |
| `11` | SIMM | bits[5:0] = two's-complement raw −32..+31 |

**O 音节 32-bit 固定位/字节偏移**（与 frozen V0-E/T4 O 布局一致；bit31 为
word MSB）：`opcode = bits[31:24]`，`opA = bits[23:16]`，`opB = bits[15:8]`，
`opC = bits[7:0]`。小端内存相对 syllable start 字节偏移：**byte0=opC
(bits[7:0], LSB)、byte1=opB、byte2=opA、byte3=opcode (bits[31:24], MSB)**。
（机读 `O_SYLLABLE_LAYOUT`。）

**D 音节 16-bit half 放置**（decoder-critical）：**H0 = program-order
first / "low" = bits[31:16]**；**H1 = program-order second / "high" =
bits[15:0]**。`low/high` 是 program-order 标签，不是 bit-position 标签：
H0 恒为 bits[31:16]，H1 恒为 bits[15:0]。每 half 内布局仍为
`opcode bits[15:12], A[11:9], B[8:6], C[5:3], flags[2:0]`。real halves
fault-slot 与 program order 为 H0 先于 H1；optional canonical mixed placement
real 放 H0 / sentinel 放 H1；decoder 对称接受 sentinel 在任一 half。（机读
`D_SYLLABLE_LAYOUT`。）

**E-5 跨 O/D program-order（erratum，oracle 复核确认 2026-12-30——precision
非行为变更，zero design freedom）**：bundle 的 program order = **payload
slot-word 序**：O 槽按槽序升序，随后 D 槽按槽序、每 D 音节 H0(bits[31:16])
→ H1(bits[15:0])；sentinel/X/L 槽不产生操作。**措辞精确化警告**：这是
**slot-word 序不是小端字节地址序**——因 payload word 小端，H1 的字节
实际占据比 H0 更低的内存地址；"序"的定义域是 slot/word 不是 byte address。
依据唯一性论证：二进制除 slot 布局外不携带任何排序信息（grp_mask 是
slot 粒度、槽类型由格式决定），source-order 交错在冻结比特中**不可表示**，
D-before-O 与 slot 序/目录布局矛盾——payload slot-word 序是唯一编码连贯
语义。**encoder 后缀契约（normative）**：保持汇编文本序要求被选入 D 槽的
操作必须是 bundle 源序的**后缀**——encoder 仅选择 O/D 切点；若某源序
靠前的操作进 D 槽而更靠后的操作留 O 槽，将重排 program order 并腐蚀
fault/RAW/WAR 语义（此类束必须 all-O 或 E_FORMAT_NO_FIT，绝不重排）。
交互确认（oracle）：O 与 D 可在切点处同 group（O 成员先于 D 成员、D
halves 同 group、无 D 音节跨 group 边界、mixed real+sentinel 槽可带 group
边界）；同 group 内 O-write→D-read = RAW 非法、O-read→D-write = WAR 合法
（读 group 入口快照）；CF/trap 非 D-eligible，DLC-21 不受影响；fault-slot
跨 sentinel 紧凑编号不受 paired sentinel 半槽位置影响。

**DLC-13 高位清零（E-3 显式扩展）**：所有 predicate/guard/carry 谓词 byte
的 **bits[7:5] 必须为 0**——显式包括 **carry_cout 与 carry_cin 的 5-bit
字段**（`AUX_FIELD_BITS` 定义 5-bit width）；modifier byte bits[7:3] 必须
为 0；其余未用 X byte/L 槽/sentinel 字段同样 0，nonzero ⇒ ILLEGAL。

---

## 3. Gate (b)：guard / modifier / `.so` erratum

- guard：白名单 9 函数×2 size=18 + jmp/call=2 ⇒ guard 变体 +20（0x71–0x84）；
  guard byte 5b p0..p31（p0=unconditional）。
- modifier：3b {be,ord} 1 byte；44 访存/原子 base 码点 modifier 变体 +44
  （0x85–0xB0）；完整组合若走 opcode 反事实 311/256（溢出 +55）；值必须字段化。
- **`.so`**：v0.4.2 erratum（carried in v0.4.3）限制 `.so` 仅用于 plain
  load/store **含 indexed ldx/stx**（nwisa_spec ld/st/ldx/stx 允许全部四个
  modifier）；atomics 仅 `.aq/.rl`（无 `.so`、无 `.be`）；DLC-16 拒绝 atomic
  `.so`/`.be`。**R-3 的 erratum 引用已更新为 v0.4.2 carried in v0.4.3**。
- Presences 变体在 rule-12 下永久保持（不得后冻结改常驻字段）；DLC-10/16。
- synthetic 频率：guard 5.96%/13.21%，mod 5.30%/6.74%；敏感度见 §9.5。

---

## 4. Gate (c)：64-bit literal / R-2/R-9 精确规则

- LIT-ref `cat10 bit4=1`：4-bit = width(1)+index(3)（0..7）；架构 cap 8，
  **v1.0 effective catalog max nL=4**（CAPACITY）。
- 64-bit：偶对齐 pair `2k/2k+1`，低字偶槽/高字奇槽，恒 LE；width0 index<nL
  （DLC-03）；width1 index 偶且 index+1<nL（DLC-04）；否则 ILLEGAL。
- 非规范 64-bit：decoder **必须接受并解出完整 64-bit pair**（DLC-05，
  C rule）；encoder canonical：signed32→32b，域外→64b；去重 canonical
  (value,width)。
- **L pair-half 引用计数**：width1 声明槽 2k=64-low, 2k+1=64-high；width0 声明
  单槽 32；每槽只能一种一致角色（同角色重复引用允许 dedup）；32/64 或 pair
  重叠冲突 ⇒ ILLEGAL（DLC-13）；未引用 L 槽=0；literal tracking 忽略 sentinel
  O/D 槽。
- **Memory offset（R-9/R-2）**：offset byte 只能 SIMM 或 LITREF；若 LITREF，
  **width 必须 0**（width1 ⇒ ILLEGAL），解析 sign-extended 32-bit literal
  必须 ∈[-2048,2047] 否则 ILLEGAL（DLC-20）；超范围用显式 add+indexed；
  base/index 仅 GPR。
- **Branch offset（R-9 冻结）**：direct jmp/call target = SIMM signed-6 或
  **LITREF width=0 only**：32-bit signed byte offset，范围 ±2GB，PC-relative
  base=current bundle start；relocation **PC-rel32** per spec §7.2；width=1
  64-bit branch LITREF ⇒ 格式级 ILLEGAL（DLC-23）；indirect jmp register/TEMP
  无 literal width 规则；branch target 32-bit syllable alignment 仍是运行时
  fetch-alignment exception（§16.1-3），不是 decoder ILLEGAL。
- **negative SIMM raw bits**：A6 6-bit two's-complement raw bits（-1=0x3F），
  decoder sign-extend bit5；shift 低6 raw bits（32..63 raw 合法）；mem offset
  SIMM 同；D 3-bit SIMM unsigned0..7 zero-extend；机读
  `SIMM_ENCODING_RULES`。
- `.w` unsigned32 归一化仅 assembler/encoder 可选优化；decoder 恒按 §16.3
  符号扩展 32-bit literal；`.w` 源位置限定，`.d` 不行。
- synthetic literal 需求 smoke7.95%（16/15,64b4）、程序24.83%（241/233,64b2）。

---

## 5. Gate (d)：D8 语义 + R-8

### 5.1 D8 最终

`opcode4|A3|B3|C3|flags3`：
- A 恒 GPR r0–7；B/C 由 B_imm/C_imm 选 GPR r0–7 或 SIMM **unsigned 0..7**；
  flags bit2=size, bit1=B_imm, bit0=C_imm。
- D opcode：0..8 = add/sub/and/or/xor/not/sll/srl/sra；**9 = EMPTY sentinel**；
  **10..15 reserved ILLEGAL**（6 reserved）。
- 合法 op/variant **68/128**：8 非 not 函数×8 + not×4（C 字段=0 且 C_imm=0）。
- D 槽不接受 TEMP/PRED/FPR/LIT/MEM；无半槽 grp bit；**R-8**：两 real halves
  同 group，程序序 H0(bits[31:16], first/low) → H1(bits[15:0], second/high)；
  sentinel half 非 group 成员/不计 fault；mixed real+sentinel 1 real op 可 grp
  边界；both-sentinel grp bit 0；fault-slot index 在 real ops 紧凑编号。可选
  canonical placement（real H0 / sentinel H1，decoder 对称）。
- D 证据：idx>63 修正；D-capable **窗口忽略 UB** smoke15.9%/synth29.7%；
  窗口内 smoke7.3%/synth0%；pair opt p=.5 ALU4.0%/con(UB)1.1%（bpo
  46.02→46.26,+0.25），m68k 2.0%/0.5%（51.04→51.18,+0.14）；constrained
  UB 标注 adjacency+R6 only、suffix/group constraints 未建模。

---

## 6. Gate (e)：opcode 预算最终（R-12 li 移除）

`opcode_budget.py`（v0.4.3 表；li 特判 pseudo，绝不编码；nop 真实分配）：

| 族 | 码点 | 说明 |
|---|---:|---|
| INT_ALU | **17** | add/sub/and/or/xor/not 12 + carry 4 + nop 1（li 0） |
| INT_SHIFT | 6 | sll/srl/sra ×2 |
| INT_MUL | 5 | mul2 + mulh/mulhu/mulhsu3 |
| INT_DIV | 8 | 4×2 |
| PRED_OP | 5 | pand/por/pxor/pnot/pmov |
| CMP_TEST | 20 | 10 cond×2 size |
| SEL_CMOV | 1 | sel.d |
| LOAD | 16 | ld7+ldx7+lr2 |
| STORE_ADDR | 10 | st4+stx4+sc2 |
| ATOMIC | 18 | 9×2 |
| BRANCH | 3 | jmp/call/ret |
| SYSTEM | 2 | syscall/ebreak |
| BARRIER | 2 | fence/ifence |
| **base** | **113** | |

| 项 | 码点 | 区间 |
|---|---:|---|
| base | 113 | `0x00–0x70` |
| guard presence variants | +20 | `0x71–0x84` |
| modifier presence variants | +44 | `0x85–0xB0` |
| **语义 op 合计** | **177** | |
| **O sentinel EMPTY (R-1/R-12)** | **+1** | **`0xB1`** |
| **已分配** | **178 / 256** | |
| **free reserved** | **78** | **`0xB2–0xFF`**（v1.0 ILLEGAL，V/M/A 保留） |

- `neg`/`mov`/`li` **0 码点**；`li ≡ or.d rd,r0,lit` 由汇编器降级，永不编码；
  `nop` 保留真实分配。
- imm/reg 区分额外 0（反事实 +65）；完整 modifier 组合反事实 **311/256
  （溢出 +55）**；+sentinel 则为312；guard 谓词进 opcode 不可行。
- rule-12：presence 变体永久；78 free `0xB2–0xFF` 保留 V/M/A；v1.0 decoder
  对 0xB2–0xFF 报 ILLEGAL（DLC-18），未来分配需版本升级。
- D 表 68/128；D sentinel9；reserved10..15。
- 逐 mnemonic 见附录 A（`--json` 机读）。

---

## 7. Gate (f)：16 格式目录（FINAL；R-10 不再加格式）

合法长度集 = 目录条目集 = `{64,96,128,256,384,480,512}`；机制允许 N=1..15；
未分配 fmt 码 ILLEGAL（DLC-01）。

| fmt | 名称 | bits | 槽 | max_ops | auxB | L |
|---:|---|---:|---|---:|---:|---:|
| 0 | 64-O | 64 | O | 1 | 0 | 0 |
| 1 | 96-OL | 96 | O L | 1 | 0 | 1 |
| 2 | 96-OX | 96 | O X | 1 | 4 | 0 |
| 3 | 128-O3 | 128 | O3 | 3 | 0 | 0 |
| 4 | 128-OL2 | 128 | O L2 | 1 | 0 | 2 |
| 5 | 128-O2X | 128 | O2 X | 2 | 4 | 0 |
| 6 | 128-OXL | 128 | O X L | 1 | 4 | 1 |
| 7 | 256-O5DX | 256 | O5 D X | 7 | 4 | 0 |
| 8 | 256-O4X L2 | 256 | O4 X L2 | 4 | 4 | 2 |
| 9 | 384-O8D2X | 384 | O8 D2 X | 12 | 4 | 0 |
| 10 | 384-O6D2X L2 | 384 | O6 D2 X L2 | 10 | 4 | 2 |
| 11 | 480-O10X L3 | 480 | O10 X L3 | 10 | 4 | 3 |
| 12 | 512-O13X2 | 512 | O13 X2 | 13 | 8 | 0 |
| 13 | 512-O10X L4 | 512 | O10 X L4 | 10 | 4 | 4 |
| 14 | 512-O11 X2 L2 | 512 | O11 X2 L2 | 11 | 8 | 2 |
| 15 | 512-O12X L2 | 512 | O12 X L2 | 12 | 4 | 2 |

校验 0 error：no-L/≥2L、短 X、X+L、nX≥2&nL≥1、nO≥6&nX≥2&nL≥1（5 guarded
+1L）、槽预算、max_ops13、max_nX2、max_nL4==effective4；**R-10 cliff 不变量
验证**（目录不含以下 cliff 可用格式：max_ops≥13&nL≥1；nX≥2&nL≥3；
nX≥2&max_ops≥12&nL≥1；max_ops≥12&nL≥3；max_ops≥11&nL≥4）。

**最终目录 diff（vs 初版 old16）**：新增 96-OL/96-OX/128-O2X/128-OXL +
512-O11 X2 L2；移除 480-O9D2X L2、512-O10DX L3、512-O11X L3、
512-O7D3X L4、512-O13X L1。常规密度代价（n=4000 ba）：ALU p0/.5/1
46.27/46.02/44.78 vs old 45.94/45.06/42.93（+0.33/+0.95/+1.85）；
m68k 51.08/51.04/50.68 vs 50.99/50.22/49.24（+0.09/+0.82/+1.44）；
tail 收益 −24.16/−26.67 b/op（§9.4）。**16 格式 budget 为 FINAL（R-10），
不再新增格式**；33 格式扩展研究（回收0.35–2.48 b/op）仅记录、不作为 v1.0。

---

## 8. Gate (g) + CAPACITY / R-10 cliffs / cliff frequency

### 8.1 CAPACITY（machine-readable，最终）

| 字段 | 值 | 依据 |
|---|---:|---|
| max_payload_slots | 15 | header+15×32=512b；grp_mask15bit |
| total_slot_budget_rule | `nO+nD+nX+nL <= 15` | validate 强制 |
| max_ops_per_bundle | 13 | catalog-derived/可升 |
| max_groups_per_bundle | 13 | group 非空且 ops≤13 |
| max_ops_per_group | 13 | 同 bundle 上限 |
| max_literal_slots | 8 | 架构 cap (3-bit index) |
| **max_literal_slots_effective_v1** | **4** | **v1 有效 literal 上限（catalog max nL=4；arch8 留未来）** |
| max_x_syllables | 2 | catalog-derived |
| max_aux_bits_per_bundle | 64 | 32×2 |
| max_aux_bytes_per_bundle | 8 | 4×2（byte_aligned） |
| aux_x_syllable_bits/bytes | 32 / 4 | X 定义 |
| temp_window | 16 | v0.4.3 §14 独立 |

`checker_contract` 明确引用 `max_literal_slots_effective_v1=4`；LogicalProvider/
checker 后续 lane 必须拒绝超限 bundle 并返回 NO_FIT（容量必要非充分；
format-fit 仍 E_FORMAT_NO_FIT）。13 为 catalog-derived/可升（13 vs15 无硬件
位宽差异；声明15会造14-15 op 无格式缺口）。

### 8.2 R-10 cliff shapes（16 budget FINAL；文档化，不加格式）

| ID | cliff shape | 需要的目录能力（不存在） |
|---|---|---|
| CLIFF-1 | 13 ops + ≥1 literal word | max_ops≥13 & nL≥1 |
| CLIFF-2 | aux_bytes >4 + literal words >2 | nX≥2 & nL≥3 |
| CLIFF-3 | aux_bytes >4 + ops 12–13 + ≥1 literal | nX≥2 & max_ops≥12 & nL≥1 |
| CLIFF-4 | 12 ops + ≥3 literal words | max_ops≥12 & nL≥3 |
| CLIFF-5 | 11 ops + ≥4 literal words | max_ops≥11 & nL≥4 |
| **CLIFF-6** | **11 ops + 3 literal words（X0/X1；14–15 槽，capacity 内）** | **max_ops≥11 & nL≥3（E-1 补全）** |

以上全部 E_FORMAT_NO_FIT；**split obligation 属 compiler/bundler 在 bundle
construction 阶段**；已形成（already-formed）显式 unencodable `.bundle` 必须
产生 **`E_FORMAT_NO_FIT` error（一致 checker contract）**；**encoder 绝不
透明拆分显式 `.bundle`**（会改变 exception granularity/fault-slot PC/@n
scope）。另 capacity reject 例：13 guarded ALU (13B/104bit>8B/64bit)、13 adc
(26B/208bit)、9 guarded (9B>8B)；>4 literal words (effective4) E_FORMAT_NO_FIT；
13 O+2L (O13L2) 容量内但无条目 E_FORMAT_NO_FIT；5 guarded+1L 已由 fmt14
修复（O6≤11,5B≤8,1L≤2）。**E-1: >4 literal words capacity reject 发生于
smoke `s03_mul_div` bundle0（10 ops / 5 dedup literal words ≥ effective4）——
第二个已知不可编码 smoke bundle。**

### 8.3 R-10 cliff 频率量化（`cliff_frequency.py`，**PROMINENT WARNING**）

| corpus/dataset | bundles | CLIFF-1 | CLIFF-2 | CLIFF-3 | CLIFF-4 | CLIFF-5 | CLIFF-6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| smoke（真实手写，13 sources） | 25 | **1 (4.00%)** | 0 | **1 (4.00%)** | 0 | 0 | 0 |
| synthetic programs（3 sources，proxy） | 87 | 0 | **5 (5.75%)** | 0 | 0 | 0 | 0 |
| combined corpus | 112 | 1 (0.89%) | **5 (4.46%)** | 1 (0.89%) | 0 | 0 | 0 |
| density-stream packed bundles（n=2000,p∈{0,.5,1}） | 1313 | 0 | 0 | 0 | 0 | 0 | 0 |

**⚠ 警告（oracle 要求 prominent；E-1/E-2 精确化）：**
- **smoke `s05_pred_cmp_sel` bundle1**（13 ops, aux8 bytes → 2 X 槽, lit1）按
  ops/lit 形状命中 CLIFF-1 与 CLIFF-3（smoke 25 bundle 中 1 个 = **4.00%**；
  combined 0.89%）。**E-2 精确化：该 bundle 需要 16 payload slots
  （13 non-D-eligible ops + 2 X + 1 L）> 15 容量** ⇒ **capacity-overloaded，
  不是单纯目录格式缺口**；即使未来增加任意 catalog format，在 15-slot header
  capacity 下也永远无法编码（其 13 ops 均非 D-eligible）。这**强化了
  no-new-format 决策**：最坏 smoke 反例属于容量过载而非可补格式缺口。
- **E-1：smoke `s03_mul_div` bundle0**（10 ops / 5 dedup literal words ≥
  effective4）命中 **>4 literal words capacity reject**——第二个已知不可编码
  smoke bundle（effective literal limit 4；arch cap8 为未来）。
- **synthetic programs** 命中 CLIFF-2 **5/87 = 5.75%**（combined 4.46% >1%）：
  合成生成器在 9-op bundle 中同时放入 >4 aux bytes 与 >2 literal words
  （高 guard/modifier + 大 offset/常量假设产物，非真实编译器分布）。
- density-stream 实际 packed bundles **0/1313（0.00%）**：packer 总是选择
  可编码 bundle（自然避开 cliff）。CLIFF-6 在全部数据中 0 次。
- **结论**：CLIFF-1/3 在 smoke 达 4%（且由 E-2 证实是容量过载）、CLIFF-2 在
  synthetic programs 达 5.75%（>1%）**挑战 R-10 不新增格式决策**；按
  orchestrator 决策仍保持 16 格式 FINAL，不新增格式。**split obligation 属
  compiler/bundler 在 bundle construction 阶段**；已形成显式 unencodable
  `.bundle` 必须返回 **`E_FORMAT_NO_FIT` error**（与 checker contract 一致），
  **encoder 绝不透明拆分**（否则改变 exception granularity/fault-slot PC/@n
  scope）；真实工作负载上线后监控频率。生产真实编译器分布预期远低于
  synthetic proxy，但 smoke 用例本身是明确反例，必须记录且不可忽略。

### 8.4 机读完整性（M-4 + R-1..R-13）

`catalog_draft.py`：CAPACITY + cliff_shapes/cliff_examples、`opcode_table_256`
（base113/guard20/mod44/sentinel_o 0xB1/free_reserved 78 0xB2–0xFF；每项
`o_operand_schema` roles/categories；sentinel/free schema null）、`sentinels`
（O0xB1/D9/encoder contract/why-not-opcount/canonical note）、`x_modes`
（byte_aligned FINAL；lane_split/bitpacked rejected）、`literal_rules`、
`simm_encoding_rules`、`operand_category_rules`（v0.4.3 R-14 conformant）、
`branch_offset_rules`（R-9 + reloc PC-rel32 + alignment note）、
`resource_class_hint`（R-11 not encoded）、`control_flow_trap_rules`
（R-6/R-7）、`d_decoder_rules`（R-8）、`decoder_legality_rules` DLC-01..23。
`validate_catalog()`：全部扩展校验 + 新 DLC 一致性（ID 连续、DLC-11 只
byte_aligned、DLC-13 carry_cout/carry_cin bits[7:5]、DLC-17 0xB1+encoder
contract、DLC-16 ldx/stx+v0.4.3、DLC-21/22/23 存在、无 li opcode、
resource hint false、cliff shapes CLIFF-1..6 文档化、max_ops≥11 & nL≥3 cliff
不变量、checker_contract 引用 effective4）→ 返回 `[]`。**E-1..E-3 增补**：
CAPACITY CLIFF-6（11 ops+3L）、known smoke s03/s05 notes、`o_syllable_layout`、
`d_syllable_layout`、`scheme_a6_byte_map`。

---

## 9. 密度验证（最终数字；R-12 li 移除已 VERIFY 无变化）

**R-12 li 验证**：density model 从未把 `li` 作为独立 opcode 编码（proto mixes
使用 MOV/OTHER/ALU；spec li 是 assembler 伪操作）；移除 li 分配后重跑
density 数字**完全不变**（与下表一致）。若模型曾计 li 独立 opcode，会在
T4/redesign 两侧同时受影响；已确认无此情况。

### 9.1 主表（n=4000, seed=1234, synthetic proxy rates）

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

sentinel 显式计数、padding 槽不变（p=.5 ALU O-sentinel85/Dhalf40；m68k
239/38，density 不变）。ba−bp 验证 oracle 估 +0.3–1.0。constrained dpx 标注
UB（仅 adjacency+R6；suffix/group constraints 未建模）。

### 9.2 成本叙事（M-2）

总成本 vs under-modeled T4 p=.5：ALU 40.96→46.02 **+5.06 b/op**；m68k
46.16→51.04 **+4.88 b/op**。T4 无 guard/mod/4–5op 承载、D 语义/容量未闭合；
成本含目录短格式与 R-4 替换。RVC 密度在冻结 R4 下不可达；无 spec 密度门；
密度是编译器可调优目标。

### 9.3 Tail-heavy（n=2000, seed=1234，SYNTHETIC forced-segment proxy model）

| mix | p | T4 tail | old16 tail | new16 tail | new−old |
|---|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 65.06 | 96.64 | **72.48** | −24.16 |
| ALU-heavy | 0.50 | 64.11 | 96.64 | **72.48** | −24.16 |
| ALU-heavy | 1.00 | 61.81 | 96.64 | **72.48** | −24.16 |
| m68k-like | 0.00 | 70.00 | 103.78 | **77.10** | −26.67 |
| m68k-like | 0.50 | 69.44 | 103.78 | **77.10** | −26.67 |
| m68k-like | 1.00 | 67.73 | 103.78 | **77.10** | −26.67 |

短格式使用 p=.5：96-OL 162/245、96-OX133/143、128-O2X179/178、128-OXL35/49。
seed 已修 args.seed；1–3 op 段模型为 synthetic proxy 非实测布局。

### 9.4 Guard 敏感度与 W（ba, p=.5）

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

## 10. Decoder 合法性（DLC-01..23 最终）

机读 `catalog_draft.DECODER_LEGALITY_RULES`；class F = 格式级 ILLEGAL，C =
接受语义规则。完整 23 条：

| ID | 规则 |
|---|---|
| DLC-01 | fmt≥16/保留 fmt 码 ILLEGAL |
| DLC-02 | header reserved[31:21]≠0 ILLEGAL |
| DLC-03 | LIT-ref width0 index<nL |
| DLC-04 | width1 index 偶、index+1<nL |
| DLC-05 (C) | 非规范 64b decoder 必须接受并解完整 64b pair |
| DLC-06 | 未用 O operand bytes（schema 非 null 外）=0x00，否则 ILLEGAL |
| DLC-07 | cmp pair pd 偶数 p2..p30（p0/奇数 ILLEGAL） |
| DLC-08 | 谓词逻辑单 dst p1..p31（p0 ILLEGAL） |
| DLC-09 | carry cout p1..p31（p0 ILLEGAL）；cin p0 合法；guard/sel pq p0 合法 |
| DLC-10 | illegal modifier：atomic be=1 或 ord=3(.so) ILLEGAL；atomics ord∈{none,aq,rl}；load/store（含 ldx/stx）8 组合合法 |
| **DLC-11** | **X overflow（v1 decoder 仅 byte_aligned）：Σaux_bytes >4*nX ⇒ ILLEGAL**（无 lane_split/legacy 措辞） |
| DLC-12 | grp_mask：last_op_slot（最高 real op 槽）；X/L、zero-op/sentinel 槽、j==last_op_slot（trailing-group hole）、j≥payload_slots 的 bit 必须 0；仅 O/D real 槽且 j<last_op_slot 可 1；否则 ILLEGAL |
| DLC-13 | 未用/保留位=0：X 记录高位——**所有 predicate/guard/carry 谓词 byte bits[7:5] 必须 0（显式含 carry_cout 与 carry_cin 5-bit 字段；AUX_FIELD_BITS 定义 5-bit width）**、modifier bits[7:3] 必须 0；未用 X byte、未引用 L 槽、sentinel 字段；D `not` C=0 且 C_imm=0 显式；L pair-half 角色计数（32/64-low/64-high 不重叠；冲突 ILLEGAL）；literal tracking 忽略 sentinel 槽；否则 ILLEGAL |
| DLC-14 | D opcode 10..15 reserved ILLEGAL；D sentinel9；D 操作数 GPR r0–7/SIMM0–7；not C/C_imm=0 |
| DLC-15 | 格式容量不变量（O+D+X+L≤15, O+2D≤13, nX≤2, nL≤8/effective4）由 catalog validation 保证 |
| **DLC-16** | **.so-on-atomic**：v0.4.2 erratum carried in v0.4.3：`.so` 仅 plain load/store **含 indexed ldx/stx**（nwisa_spec ld/st/ldx/stx 四 modifier）；atomics 仅 `.aq/.rl`（无 .so/.be）；拒 atomic .so/.be 权威 |
| **DLC-17** | **O sentinel 0xB1 / D sentinel 9**：zero ops，不计 program order/fault/R6/group；字段全 0；zero-op/sentinel grp bit 0；不得带 literal/aux refs；**encoder contract 填满未用槽/半槽，decoder 不可检测，非 decoder ILLEGAL 条件** |
| **DLC-18** | **reserved O 0xB2–0xFF v1.0 格式级 ILLEGAL**（78 码 reserved V/M/A；未来版本升级才可分配） |
| DLC-19 | operand-category schema mismatch ILLEGAL：per-opcode opA/opB/opC allowed categories；base/index GPR only；offset SIMM/LITREF only；AMO/SC data GPR/TEMP；st data GPR/TEMP/SIMM/LITREF；未用=0x00 |
| **DLC-20** | memory offset LITREF **width=0 only**（width1 ILLEGAL）且 sign-extended 值 ∈[-2048,2047]，否则 ILLEGAL；SIMM signed6 恒在范围 |
| **DLC-21** | **CF/trap placement（R-6）**：计数忽略 sentinel；≤1 real CF（jmp/call/ret），必须在最后非空 group（last nonempty group=含 last_op_slot 的 group；group 由 real op 槽间 grp_mask 界定；尾随 sentinel/X/L 不产生 group）；≤1 real trap（syscall/ebreak）；违规 ILLEGAL；trap+CF 同 bundle 合法（各受1限制） |
| **DLC-22** | **empty-bundle（R-7）**：bundle 必须 ≥1 real non-sentinel op；全 sentinel bundle ⇒ 格式级 ILLEGAL（与 parser 一致）；last_op_slot 仅非空集定义 |
| **DLC-23** | **branch-offset width（R-9）**：direct jmp/call target = SIMM signed6 或 LITREF **width=0 only**（32-bit signed byte offset ±2GB，PC-relative base=current bundle start；reloc PC-rel32 §7.2）；width1 64b branch LITREF ⇒ ILLEGAL；indirect jmp reg/TEMP 无 width 规则；取指对齐是 runtime fetch-alignment exception §16.1-3 非 decoder ILLEGAL |

**R-11 resource-class hint**：v1.0 编码无 `{rc=N}` 字段；`{rc=N}` 是逻辑层
注解（checker/allocation analysis），encoder 丢弃，decoder 无字段；parser
接受 hint 属 frontend 行为，无 parser 不对称。机读
`RESOURCE_CLASS_HINT.encoded_in_v1_binary=False`。

**D 附加规则（R-8）**：D sentinel9 excluded from fault/program/group；real
halves 程序序 H0(bits[31:16], first/low) → H1(bits[15:0], second/high)，fault
index 在 real ops 紧凑编号；mixed real+sentinel 1 real op 可 grp boundary；
both-sentinel grp bit0；optional canonical real-H0(bits[31:16])/sentinel-H1
(bits[15:0])；`not` C/C_imm=0。

---

## 11. 译码复杂度（最终）

| 机制 | 规模 | 深度/mux | 说明 |
|---|---|---|---|
| 6-bit fmt + 16 格式 | ROM16×15 slot ~480b | fmt0 + ROM4 + slot≤2 | 固定槽并行 |
| **X byte_aligned FINAL** | opcode→aux_bytes 256×2b；前缀和≤13槽 ~4 级；≤8:1 byte lane mux 3 级；固定切片 | **~7 级**，无 variable shift | R-5 冻结；后冻结时序失败仅实现侧 pipelining/µop cache，不换编码 |
| lane_split / bitpacked / W | — | — | 明确否决备选（rule-12 不可后冻结升级；W 再差 +3.92/+4.48 b/op） |
| D8 + sentinel | D opcode0..8函数、9 sentinel、10..15 reserved；flags3b | 1级查表+1级 form mux；两半并行 | sentinel 零op跳过；R-8 fault/group |
| sentinel O 0xB1 | opcode 比较 + 字段零检查 | 1 级 | 零 op；无 header op-count |
| 64-bit literal / branch | width+index；边界/pair角色/width0 branch检查；L mux | 比较+3级mux | encoder规范化；decoder接受非规范64b；branch offset width0 only |
| opcode variants | 178/256 已分配（含 sentinel），free78 | 0 额外级 | li 无 opcode（pseudo）；nop 真码 |

---

## 12. 开放裁决点（冻结候选：编码设计选择点已全部关闭）

**已关闭**：R-1..R-5（round2）、R-6..R-13（round3）全部；目录大小 16 格式
FINAL（R-10，不再扩33）；R-4 fmt14 final；R-5 byte_aligned final；li 伪操作
（R-12）；`.so` erratum（R-3/v0.4.3）；spec-grooming note li 已由 orchestrator
裁决（本 lane nwisa_spec 特判 li pseudo；不改 spec 文件）；D SIMM unsigned；
所有 DLC 01..23。

**仅余实现验证项（非编码选择，不阻塞冻结盖章）：**
1. **X byte_aligned ~7 级译码 RTL 时序/面积验证**：无 NWISA synthesis flow；
   若后冻结时序失败，仅实现侧缓解（decode 流水级/µop cache），**绝不换编码
   （R-5）**。
2. **真实编译器/DBT guard/modifier 频率标定**：当前 synthetic proxy；真实流
   重跑 density 作工具链验证，不改冻结编码。
3. **Cliff 拆分实现与监控（R-10/E-1/E-2）**：smoke s05 bundle1 为 16 槽 >15
   容量过载（CLIFF-1/3 标签，4%）；smoke s03 bundle0 为 5 dedup literals
   > effective4（E-1，第二不可编码 smoke bundle）；synthetic CLIFF-2 5.75%；
   compiler/bundler 在 **bundle construction** 阶段实现 cliff 规避/拆分；
   已形成显式 unencodable `.bundle` 必须产生 **`E_FORMAT_NO_FIT` error**，
   **encoder 绝不透明拆分**；真实工作负载上线后监控频率；16 格式 budget
   FINAL（orchestrator 决策不加格式；E-2 s05 容量过载强化该决策）。
4. 未来 v1.x 演进（非 v1.0 开放项）：>8 L 槽 / capacity 提升 / 新 V/M/A
   格式使用 78 free 码，需版本升级。

---

## 13. 交付物、复现与验证

### 13.1 交付物

- `doc/arch/nwisa/encoding-v1-design.md`（本文件）
- `core/nwisa/analysis/opcode_budget.py` — base113/guard20/mod44=177；
  sentinel O0xB1=178；free78 0xB2–0xFF；D 68/128 + sentinel9/reserved10..15；
  li 特判 pseudo；v0.4.3
- `core/nwisa/analysis/catalog_draft.py` — 16 目录 final、CAPACITY/cliffs、
  sentinel O0xB1/D9、256 opcode 表（base113+sentinel1+free78）、DLC-01..23、
  branch rules/reloc、resource hint、CF/trap rules、v0.4.3 refs、extended
  validation
- `core/nwisa/analysis/measure_corpus.py` — 真实汇编器语料（idx>63, UB,
  synthetic 标注, aux bits/bytes）
- `core/nwisa/analysis/make_programs.py` + `programs/*.nwisa`
- `core/nwisa/analysis/density_v1.py` — T4 vs bp/hyb/ba、D opt/con(UB)、
  sentinel 计数/assert、guard 敏感度、W
- `core/nwisa/analysis/tail_density.py` — 尾负载（seed 修复、synthetic）
- `core/nwisa/analysis/catalog_study.py` — 16 vs 33 研究（仅记录）
- **`core/nwisa/analysis/cliff_frequency.py`** — R-10 cliff 形状频率
  （smoke / synthetic programs / density streams，>1% warning/JSON）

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
python3 core/nwisa/analysis/cliff_frequency.py --n 2000 --seed 1234
```

### 13.3 验证记录（如实）

- 已运行上述全部命令，exit 0；`py_compile` 全部 analysis 脚本通过；
  `catalog_draft.validate_catalog()` 返回 `[]`（扩展检查：sentinel O0xB1/D9
  唯一与零字段、free78 0xB2–0xFF、opcode range partition 113+20+44+1+78=256、
  无 li opcode、schema 3 位/roles/categories、R-10 cliff 不变量/文档/
  checker_contract effective4、DLC-01..23 连续及 R-6/R-7/R-9/R-13 内容校验、
  branch/resource hint、D partition 0..15、slot budget/capacity 自洽）。
- `opcode_budget.py` 最终：base113 + guard20 + mod44 = **语义177**；+
  sentinel O0xB1 = **178/256**；free **78** `0xB2–0xFF`；D 68/128；
  sentinel D9/reserved10..15；反事实 modifier 311/256 (+55)。
- `density_v1.py --n 4000` 复现 §9.1/9.4 最终数字（T4 基线一致）；li 移除后
  **density 不变 VERIFIED**；sentinel 断言通过、padding 槽不变。
- `tail_density.py --n 2000` 复现 §9.3；`catalog_study.py --n 4000` 复现
  仅记录研究；`cliff_frequency.py --n 2000` 复现 §8.3 表格与 >1% warning
  （smoke CLIFF-1/3 4%；synthetic CLIFF-2 5.75%；density 0/1313）。
- 未运行/跳过：完整 `run_tests.py`（非本 lane 指派）；NWISA 译码器 RTL
  synthesis（无 flow）；checker/LogicalProvider 实现更新（后续 lane）；
  未修改 nwisa.md/spec/toolchain/encoding-validation 等既有文件；未 commit。

---

## 附录 A：opcode 预算（最终）

| mnemonic | class | size/cond | 码点 |
|---|---|---|---:|
| add/sub/and/or/xor/not | INT_ALU | w,d | 2 each (=12) |
| sll/srl/sra | INT_SHIFT | w,d | 2 each (=6) |
| neg/mov/**li** | INT_ALU | pseudo（li≡or.d rd,r0,lit） | **0** |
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
| nop | INT_ALU | — | 1 |
| **base 合计** | | | **113** |
| guard 变体 | | | +20 |
| modifier 变体 | | | +44 |
| **语义 op 总** | | | **177** |
| **O sentinel EMPTY (0xB1)** | | | **+1** |
| **已分配 / free** | | | **178 / 78 (0xB2–0xFF)** |
