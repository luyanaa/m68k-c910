# NWISA v1.0 编码重设计提案（Lane ENCRE）—— 修订轮

> 状态：**v1.0 编码冻结门闭合提案（DESIGN PROPOSAL，非冻结）**，2026-12-30。
> 本轮已应用 oracle **FREEZE-WITH-AMENDMENTS** 全部 blocking/major/minor 修订
> （B-1..B-4 / M-1..M-4 / minor）：X 字段改为**字节对齐主方案**、短 X 格式
> 回归、容量资源契约补齐、decoder 合法性完整化、D 证据修正与双模型重跑、
> 密度叙事纠偏、机读目录补全。
> 上游语义冻结：`doc/arch/nwisa.md` v0.4.1（§8 Q1 冻结门 (a)–(g)、§16.4、
> §12、§3、R3）。被否基线：`doc/arch/nwisa/encoding-validation.md` T4。
> R4 冻结方向保留：格式目录制变长、6-bit 格式号、Scheme A6 操作数字节、
> 尾部固定 literal 槽、8-bit opcode、group 掩码入 header。
> 证据全部由 `core/nwisa/analysis/` 脚本基于真实汇编器（`core/nwisa/asm`）与
> `core/nwisa/spec/nwisa_spec.py`（只读导入）确定性生成；复现命令见 §13。
> **本文件是提案，不是编码冻结**；剩余开放点见 §12。

---

## 0. 结论摘要

| 门/修订 | 闭合状态与机制（一句话） | 定量证据（修订后） |
|---|---|---|
| **(a)** 4–5 操作数通道 | **共享 32-bit 辅助音节 X**；**B-1 主方案：byte-aligned 字段**（每谓词/guard/mod 字段 1 byte；adc/sbc=2 bytes），O 操作数字节仍 ≤3 | 语料 O 操作数字节需求 max=3（平均 2.66/2.75 B/op）；byte-aligned 相对原 bit-packed 密度代价 **+0.64–0.86 b/op 类 ALU / +0.32–0.43 b/op m68k**（在 oracle 估 +0.3–1.0 内）；W 宽音节比 X 再差 +4.04/+4.54 b/op |
| **(b)** guard + `.aq/.rl/.be/.so` | X 字节字段承载 5-bit guard/谓词额外字段与 3-bit modifier；**guard/modifier 存在性用 opcode 变体**（+20/+44） | base **114** + guard 20 + modifier 44 = **178/256**，余 78；完整 modifier 组合进 opcode 为 312/256 溢出 56；语料 guard 5.96%（smoke）/13.21%（合成程序），modifier 5.30%/6.74% |
| **(c)** 64-bit literal | LIT-ref 4-bit = width(1)+base index(3)；64-bit 偶对齐 pair、低字在前、恒 LE；规范化宽度/去重；**非规范 64-bit 解码 MUST 接受并解全 64-bit**（encoder 负责规范化） | 最大 L 槽：草案 4 / 架构上限 8；literal 需求 smoke 7.95% ops / 合成程序 24.83% ops；去重省 1/16 word（smoke）、6/190 word（程序）；width=0 索引边界与 pair 对齐为 decoder ILLEGAL 规则（DLC-03/04） |
| **(d)** D 音节语义 | D8: `opcode4+A3+B3+C3+flags3`；A 恒 GPR r0–7，B/C 由 `B_imm/C_imm` 选 GPR r0–7 或 SIMM unsigned 0..7；flags=`size,B_imm,C_imm`；9 函数+7 保留；D 两半同 group | 合法 op/variant 组合 **68/128**（8 函数×8 + `not`×4：C_imm 必须 0）；D 窗口内 smoke 7.3%、程序 0%；D-capable **忽略寄存器窗上界 15.9%/29.7%**（明确标注 UB）；pair 捕获 optimistic vs constrained 见 §9.3 |
| **(e)** opcode 预算重计 | 由 `nwisa_spec.py` 54 项精确展开；neg/mov 伪操作 0；reg/imm 区分为 0；**保留 li/nop 各 1 码（178）** | **178/256**（余 78，`0xB2–0xFF` 保留 V/M/A）；反事实 reg/imm 进 opcode +65；完整 modifier 组合 312/256（溢出 +56） |
| **(f)** 目录覆盖缺口 | **B-2：修订 16 格式**（R4 12–16 带内）：恢复 96-OL，新增 96-OX、128-O2X、128-OXL 短 X 格式；替换 4 个长格式；覆盖 no-L/≥2-L 完整 | 目录校验 0 error；合法长度集 = `{64,96,128,256,384,480,512}`；尾 workloads（1–3 op bundle）由 old16 96.64/103.78 → **new16 72.48/77.10 b/op**（-24.16/-26.67），短 X 使用统计见 §9.4 |
| **(g)** 容量上限 | **B-3 资源契约冻结**：ops=13（catalog-derived/可升）、groups=13、ops/group=13、payload 总槽 ≤15、max_x_syllables=2、max_aux_bits_per_bundle=64（byte 模式 max_aux_bytes=8） | 所有目录条目校验通过；13 guarded ALU（byte 模式 13 B/104 bit；packed 65 bit）、13 adc（26 B/208 bit）超过 8 B/64 bit；13 O+2L 需 15 槽但无 O13L2 目录条目（格式匹配 E_FORMAT_NO_FIT） |
| **B-4** decoder 合法性 | 完整 DLC-01..16 规则：LIT 边界、非规范 64-bit、O 未用字节=0、谓词 dst 域、非法 modifier 组合、X 溢出、X/L grp_mask=0、reserved=0 | `.so`-on-AMO 按 nwisa.md v0.4.1 §16.4 atomic 行权威：原子仅 `.aq/.rl`；`.so` 仅 load/store；`.be` 原子禁用（与 nwisa_spec 一致，已明文） |
| **M-1** D 证据 | 修 `idx>31→idx>63`；D 组合 72→**68**；density_v1 实现 adjacency+R6 约束 pair 捕获 | optimistic vs constrained dpx（p=.5）：ALU 3.9%→0.9%，m68k 2.1%→0.5%；bpo +0.13/+0.02 |
| **M-2** 密度叙事 | 删除任意 catalog-vs-aux 分解；明确 T4 under-modeled；声明 RVC 密度在冻结 R4 下不可达、无 spec 密度门 | p=.5 总成本 T4 40.96→45.77 / 46.16→50.83（+4.81/+4.67 b/op） |
| **M-3** opcode/未来 | presence 变体在 rule-12 下永久保持，后续不得静默改常驻字段；78 空闲码保留给 V/M/A；li/nop 保留已分配；spec-grooming note 登记 | 178/256 固定且分段 0x00–0xB1；78 码 `0xB2–0xFF` |
| **M-4** 机读完整 | `catalog_draft.py` 增补全 256 opcode 的 aux 需求/顺序表、字段提取规则、访存偏移类别声明、未用字段规则与扩展校验 | `opcode_table_256` 长度 256：base114/guard20/mod44/free78；aux_bytes 分布 0:187, 1:67, 2:2；validate_catalog 0 error |

---

## 1. 需求输入与拒绝基线

### 1.1 必须编码的操作字段（来自 nwisa_spec.py §16.4）

对 54 个操作表项解析后，**每个操作需要的 O 操作数字节数最大为 3**；超过 3
字节的部分全部是**谓词/guard/modifier 额外字段**（进 X）：

| 操作族 | 显式操作数 | O 操作数字节载荷 | X aux 字段（byte-aligned） |
|---|---:|---|---|
| `sel` | 4（rd,pq,ra,rb） | rd,ra,rb = 3 | pq 1 byte（bits[4:0]） |
| `add.c`/`sub.c` | 4（rd,cout,ra,rb） | rd,ra,rb = 3 | cout 1 byte |
| `adc`/`sbc` | 5（rd,cout,ra,rb,cin） | rd,ra,rb = 3 | cout 1 byte + cin 1 byte（2 bytes） |
| guard ALU/shift | 4（guard,dst,ra,rb） | dst,ra,rb = 3 | guard 1 byte |
| guard `jmp`/`call` | 2 | target = 1 | guard 1 byte |
| 带 modifier 访存/原子 | 2–3 | ≤3 | modifier 1 byte |
| `cmp`/谓词逻辑 | 3 | 3（PRED 操作数字节） | 0 |
| `li`/`not`/单源移位等 | 2 | 2 | 0 |
| 0 操作数 system/barrier | 0 | 0 | 0 |

`measure_corpus.py` 用真实汇编器：smoke 151 ops 与 3 个**合成代表程序** 757
ops 中 O 操作数字节需求 **max=3**（直方图 3B: 115/151，649/757；平均
2.66/2.75 B/op，利用率 ~89–92%）；`aux_bytes` 分布 0B:590, 1B:165, 2B:2
（程序）；smoke 为 0B:125,1B:22,2B:4（30 bytes）。
**注：程序语料是确定性生成的合成代表程序（见 §13），不是真实 NWISA 编译器/DBT
动态流；所有引用该语料的比例均标注为 synthetic proxy。**

### 1.2 T4 被拒点

T4 的 O 音节 3 操作数字节无法编码 `sel`/carry/guard ALU/`adc`；无 guard/
modifier 字段；D 语义空缺；opcode 124 计数过时；目录缺 256/384/512 no-L、
384 ≥2-L；容量上限未明文；B-3 的 checker-legal/unencodable 情况未约束。
本轮逐项闭合。

---

## 2. Gate (a)：4–5 操作数编码通道 + B-1 X 译码路径

### 2.1 方案位宽核算

| 操作 | opcode8 + 3 操作数字节24 + 额外谓词字段 | 合计 | 32-bit O 可行? |
|---|---:|---:|---|
| `sel` | 8+24+5 | 37 | 否（超 5 bit） |
| guard ALU | 8+24+5 | 37 | 否 |
| `add.c`/`sub.c` | 8+24+5 | 37 | 否 |
| `adc`/`sbc` | 8+24+5+5 | 42 | 否（超 10 bit） |

- **纯 opcode 子块 + 紧凑字段（否决）**：全 GPR 6-bit 压缩后 sel=31 bit 可
  放但破坏 §16.3 立即数/literal 源语义；adc 即使全 GPR 仍 36 bit>32 不可行。
- **W 每操作 64-bit 宽音节（否决）**：可容纳全部字段但每 aux op 固定 +32 bit；
  measured synthetic 率下比 X 再差 **ALU +4.04 / m68k +4.54 b/op**（p=0.5；
  guard sweep 5/10/15% 下 ALU +1.54/+2.86/+4.25，m68k +3.03/+4.41/+5.82）。
- **共享 32-bit X 音节（采用）**：O 只放 opcode+3 操作数字节；X 池按 opcode
  顺序承载谓词/guard/modifier 字段；多个 aux 操作共享同一 X 池。

### 2.2 B-1 主方案：byte-aligned X 字段

X 音节 = 4 个 8-bit byte lane（`X` 槽在槽序 `O^a D^b X^c L^d` 中位于 L 前）：

| aux 记录 | byte 数 | 字节 bit 布局 |
|---|---:|---|
| guard_predicate | 1 | bits[4:0]=p index（p0..p31），bits[7:5]=0 |
| sel_pq | 1 | bits[4:0]=p index，bits[7:5]=0 |
| carry_cout | 1 | bits[4:0]=p index（p1..p31；p0 ILLEGAL），bits[7:5]=0 |
| carry_cin | 1 | bits[4:0]=p index（p0 合法=+1），bits[7:5]=0 |
| modifier | 1 | bits[2:0]={be, ord[1:0]}（ord 0=none,1=aq,2=rl,3=so），bits[7:3]=0 |
| adc/sbc | 2 | byte0=cout，byte1=cin |

- **分配顺序 / 跨 X 槽策略（显式）**：按 program order 遍历 O 槽（D 两半
  aux=0）；某 op 的 byte offset = 此前所有 op 的 aux_bytes 之和；字段 lane =
  `offset // 4`、槽内字节 = `offset % 4`。**选择 ALLOWED-WITH-RULE**：格式内
  X 音节按字节拼接为连续 `4*nX` 字节数组（X0 byte0..3, X1 byte0..3…）；adc/sbc
  的 2-byte 记录允许跨 X0/X1 边界；单字节字段不跨；任何字段不得越过
  `4*nX-1`。**溢出规则**：`Σ aux_bytes > 4*nX` ⇒ **格式级 ILLEGAL**（decoder
  DLC-11；encoder/catalog 也必须拒绝）。
- **译码成本**：aux byte index 前缀和（≤13 槽，~4 级加法树）+ ≤8:1 byte lane
  mux（3 级）+ 固定位切片（无 variable bit shift）≈ **7 级**；相比原全局
  bit-packed（opcode 表 + 前缀和 + 64-bit 可变移位，~10–12 级）消除可变字段
  位置风险；O/D 操作数字段仍并行译码。
- **未用字段/字节规则**：未被某 bundle aux 需求消耗的 X 字节必须为 `0x00`；
  已用字节的保留高位（pred[7:5], modifier[7:3]）必须为 0；否则 decoder
  ILLEGAL（DLC-13）。

### 2.3 B-1 混合方案评估：fixed byte lanes + lane_split bit packing

`catalog_draft.py` 记录为 `lane_split`：每个 X byte lane 固定拆成
`bits[4:0]` = 5-bit 谓词/guard 子域、`bits[7:5]` = 3-bit modifier 子域；
谓词字段与 modifier 字段各自形成独立序号流，lane index = `ordinal // 4`；
一个 lane 可同时承载一条谓词字段与一条 modifier 字段。溢出：
`nPred>4*nX 或 nMod>4*nX ⇒ ILLEGAL`。译码仍是两个独立前缀计数 + byte lane
mux + 固定位切片（与 byte_aligned 同属 bounded mux）。

**密度实测（n=4000, p=.5，byte_aligned primary vs 混合 vs bit-packed）：**

| mix | T4 b/op | bitpacked | lane_split 混合 | byte_aligned 主 | ba−bp | hyb−bp |
|---|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 40.96 | 44.99 | 45.23 | 45.77 | +0.78 | +0.24 |
| m68k-like | 46.16 | 50.51 | 50.63 | 50.83 | +0.32 | +0.12 |

- 跨全 p 网格 byte_aligned−bitpacked：ALU +0.64..+0.86、m68k +0.32..+0.43
  b/op ⇒ **验证 oracle 估 +0.3–1.0 b/op**（无夸大/隐瞒；ALU 高端接近 1.0）。
- 混合 lane_split 相对 byte_aligned 回收约 **0.54 b/op（ALU p=.5）/0.20
  b/op（m68k）**，相对 bitpacked 仅 +0.12–0.24 b/op，且保持 bounded lane
  decode。是否升级为主方案列为开放点 §12-2；按 oracle 指示**主方案仍取
  byte-aligned**。
- `bitpacked_legacy` 仅保留为测量对照，不进入实现（variable field-position
  风险）。

---

## 3. Gate (b)：guard 谓词与 `.aq/.rl/.be/.so` 修饰符通道

### 3.1 guard

- 白名单：`add/sub/and/or/xor/not/sll/srl/sra`（9 函数×2 size=18 码点）+
  控制流 `jmp/call`（2 码点）；`neg/mov` 伪操作展开后继承。
- 编码：X byte（bits[4:0]=p0..p31；p0 = unconditional/合法）；存在性由
  **guard 变体 opcode**（0x72–0x85，共 20 码点）声明，decoder 由 opcode
  即可知消耗 1 个 guard byte；未守卫操作零位开销。

### 3.2 修饰符

- 3-bit 字段编码：`bit2=be`，`bits[1:0]=ord ∈ {0 none,1 aq,2 rl,3 so}`；
  占 1 byte（bits[7:3]=0）。
- 44 个访存/原子 base 码点各配一个 modifier 变体 opcode（0x86–0xB1）声明
 消耗 1 个 modifier byte；无 modifier 用 base opcode（aux=0）。
- 完整组合若走 opcode：load/store `2(be)×4(ord)=8`、原子 `3` ⇒ 展开 242 码
  + 其余 70 = **312/256 溢出 56**（`opcode_budget.py`），所以值必须字段化；
  presence 仍用 opcode 变体（178/256，余 78）。
- **`.so`-on-AMO 裁决（B-4）**：nwisa.md v0.4.1 §16.4 原子行明确只列
  `LR/SC/AMO 可带 .aq/.rl`，并排除 `.be`；`.so` 未在原子行显式许可，与
  `nwisa_spec` atomics `modifiers=(aq,rl)` 一致。**以 nwisa.md 为权威，采用
  限制性读法：原子操作仅允许 `.aq/.rl`（无 `.so`、无 `.be`）；`.so` 仅限
  load/store；`.be` 原子禁用。** 对应 decoder 规则 DLC-10/DLC-16：原子
  modifier 记录 `be=1` 或 `ord=3(.so)` ⇒ ILLEGAL；load/store 8 种组合合法。

### 3.3 频率证据（synthetic proxy，真实编译器/DBT 标定前不作为单一真值）

- smoke：guard 9/151=**5.96%**（ALU 7+CF 2）；modifier 8/151=**5.30%**。
- 合成程序：guard 100/757=**13.21%**（ALU-heavy 14.4%，m68k-like 10.4%，
  guard-pressure 17.9%）；modifier 51/757=**6.74%**（4.4%/7.1%/12.5%）。
- guard 敏感度 5–15% 全表见 §9.5；这些是生成器假设，不是测量真值。

---

## 4. Gate (c)：64-bit literal 规则

### 4.1 宽度判别 / LIT-ref 语义

- Scheme A6 `cat10` 且 `bit4=1` 为 LIT-ref；4-bit 载荷：
  **bit3=width(0=32-bit,1=64-bit)**，**bits[2:0]=base slot index(0..7)**。
  width bit 占原 index 1 bit ⇒ 架构上限 `max_literal_slots=8`（3-bit index）；
  当前目录最大 nL=4。
- index = bundle 尾部 L 区域内基槽号（0 起）；32-bit 引用单槽；64-bit 引用
  偶对齐 pair 起始槽；literal 槽不计 fault-slot 序号。

### 4.2 对齐、高低字序

- 64-bit literal 必须占偶对齐 pair `2k/2k+1`；基槽号偶数、`index+1<nL`；
  违反 ⇒ decoder ILLEGAL（DLC-04）；width=0 要求 `index<nL`（DLC-03）。
- 字序恒低字在前（偶槽低 32、奇槽高 32）；编码恒 LE，`.be` 数据后缀不影响
  取指/编码字节序。
- 规范化布局：64-bit pairs 从偶槽 0,2,… 开始，32-bit literal 随后；无需对齐
  填充槽。示意（非语料；例：3 个 32-bit + 1 个 64-bit 需 5 槽）：
  `[lo,hi][32a][32b][32c]`，对应 width/index 引用。

### 4.3 宽度规范化、非规范 64-bit 与去重

- **Encoder 规范化规则**：值 ∈ signed32 `[−2^31, 2^31−1]` 必须用 32-bit
  literal（符号扩展后精确重建）；域外值必须用 64-bit pair。bundle 内按
  规范化 (value,width) 去重；多个操作数字节可引用同一 base slot。
- **非规范 64-bit 处理（B-4）**：若编码器写出 width=1 但值实际落 signed32，
  **decoder MUST 接受并按完整 64-bit pair（lo/hi）解出 64-bit 值**，不得
  拒绝或按 32-bit 重解释（DLC-05，class C 语义规则；规范化是 encoder 义务）。
- **`.w` unsigned32 规范化适用范围**：`.w` 操作截断低 32 位；unsigned32
  常量与 signed32 等价表示的 low32 相同，**汇编器可选**把 `.w` 立即数归一
  为 32-bit literal；decoder 恒按 `§16.3` 符号扩展 32-bit literal，不因
  `.w` 改变规则。仅在 `.w` 操作源位置允许该优化；`.d` 必须按 64-bit 域外
  规则使用 64-bit pair。（此条仅是 assembler/encoder 规范化说明，不改变
  decoder 语义。）
- 语料 literal 压力（synthetic）：smoke 12/151 ops=7.95%（raw/dedup words
  16/15，64b=4）；合成程序 239/757=24.83%（241/233，64b=2）。规则不增加
  word 数，只消费 1 bit width 判别（原冗余 index bit）。

---

## 5. Gate (d)：D 音节语义（D8）与修正后的 D 证据

### 5.1 D8 半音节布局与语义（维持 D8 8-register 基线，SIMM unsigned 0..7）

| bit | 字段 | 宽 | 定义 |
|---|---|---:|---|
| 15:12 | opcode | 4 | 9 函数 0–8 + 7 保留 9–15（ILLEGAL） |
| 11:9 | A | 3 | 恒目的 GPR r0–7（写 r0 结果丢弃） |
| 8:6 | B | 3 | 源1：`B_imm=0` GPR r0–7；`=1` SIMM unsigned 0–7 |
| 5:3 | C | 3 | 源2/移位量：`C_imm=0` GPR r0–7；`=1` SIMM unsigned 0–7 |
| 2:0 | flags | 3 | bit2=size(0=.w,1=.d)，bit1=B_imm，bit0=C_imm |

- D 槽不允许 TEMP `@n`、PRED、FPR、LIT-ref、Mem；这些操作 opcode 不在 D
  表，必须走 O+X。
- **SIMM 域**：oracle M-1 建议保留 **unsigned 0..7**；R5′ 6-bit 符号扩展域
  −32..+31 只适用于 A6 操作数字节。确定为 D 局部规则，不再列为开放点。
- **flags 与组合计数修正（M-1）**：`not` 无 C 源 ⇒ `C 字段必须为 0 且
  C_imm=0`（否则 ILLEGAL）；`not` 只有 2(size)×2(B_imm)=**4** 个合法 flag
  状态；其余 8 函数各 8 个状态 ⇒ 合法 op/variant 组合 = 8×8 + 4 = **68 / 128**
  （此前粗算 72 已修正；剩余 7 保留 opcode）。
- **D opcode 表**：`0 add,1 sub,2 and,3 or,4 xor,5 not,6 sll,7 srl,8 sra`；
  `9..15 reserved`。`neg/mov` 伪操作展开为 `sub/or`（r0 可作为 D GPR）。
- **`;;`/grp_mask 交互**：grp_mask 1 bit/32-bit payload 槽；D 槽两半同属一个
  group，无半槽边界 bit。两半必须满足 R6 同 group 合法（禁止同 group RAW/
  WAW；WAR/自读写合法；r0 写不计架构写）；D 槽不接受 TEMP，故两半之间不能
  以 `@n` 传值，必须互不依赖（除 WAR）。需要 `;;` 分隔的两操作不能用同一
  D 槽。fault-slot：低半先、高半后，各占一个序号。
- **D 证据（M-1 修正）**：
  * `measure_corpus.py` 修正 `idx>31 → idx>63`（GPR 64 个），并明确标注
    **D-capable ignoring GPR window 是上界（UB）**（假设全部 64 GPR 可分配到
    r0–r7；不是实际捕获率）。结果：smoke D8 窗口内 7.3%、D-capable(UB)
    **15.9%**；合成程序窗口内 0%（生成器写新寄存器 r8+，未做 D 窗分配）、
    D-capable(UB) **29.7%**。此前 15.9/29.7 未标注 UB，现已显式标注。
  * `density_v1.py` 新增 **optimistic vs constrained** pair-capture 模型：
    optimistic = 任意 2 个 D-eligible op 可配对（旧模型）；constrained =
    **相邻流序**两 op 均 D-eligible + 规范低半→高半顺序 + R6 同 group
    RAW/WAW 合法检查（r0 写忽略；WAR 合法）才可配对。结果见 §9.3：optimistic
    dpx（p=.5）ALU 3.9% / m68k 2.1%；constrained 仅 0.9% / 0.5%（bpo 影响
    +0.13/+0.02 b/op）。两者均保留展示；真实捕获率受编译器调度/寄存器分配
    支配，作为后续真实编译器标定项。

---

## 6. Gate (e)：opcode 预算精确重计（nwisa_spec.py 生成）

`python3 core/nwisa/analysis/opcode_budget.py` 结果（exact）：

| 族（op_class） | 码点 | 展开 |
|---|---:|---|
| INT_ALU | 18 | add/sub/and/or/xor/not 6×2(w,d)=12；carry 4；nop 1；li 1 |
| INT_SHIFT | 6 | sll/srl/sra 3×2 |
| INT_MUL | 5 | mul 2；mulh/mulhu/mulhsu 3 |
| INT_DIV | 8 | div/divu/rem/remu 4×2 |
| PRED_OP | 5 | pand/por/pxor/pnot/pmov |
| CMP_TEST | 20 | cmp 10 cond ×2 size |
| SEL_CMOV | 1 | sel.d |
| LOAD | 16 | ld 7；ldx 7；lr 2 |
| STORE_ADDR | 10 | st 4；stx 4；sc 2 |
| ATOMIC | 18 | 9 AMO ×2 size |
| BRANCH | 3 | jmp/call/ret |
| SYSTEM | 2 | syscall/ebreak |
| BARRIER | 2 | fence/ifence |
| **base 合计** | **114** |  |

- `neg`（→sub）、`mov`（→or）伪操作 **0 码点**；`li`/`nop` **各保留 1 码点**
  （本提案决定：与 spec 表对齐；详见 §12 的 spec-grooming note）。
- **立即数/寄存器区分**：Scheme A6 操作数字节自描述 ⇒ **额外 opcode=0**；
  反事实若进 opcode 需 +65 个码点。
- **变体与溢出（M-3 固定）**：

| 项 | 码点 | 说明 |
|---|---:|---|
| base | 114 | `0x00–0x71` |
| + guard 存在性变体 | +20 | `0x72–0x85`（9 ALU/shift×2 + jmp/call） |
| + modifier 存在性变体 | +44 | `0x86–0xB1`（访存/原子 base 各一） |
| **总用** | **178 / 256** | 余 **78**（`0xB2–0xFF`） |
| 反事实 modifier 全体组合 | 312 / 256 | 溢出 +56 ⇒ 必须字段化 |
| 反事实 guard 谓词进 opcode | 不可行 | 18×2×32 远超 256 |

- **Rule-12 持续性（M-3）**：presence 变体一旦冻结即永久保持；**不允许后续
  版本静默切回常驻 aux 字段**（opcode 含义/bit 语义会破坏二进制兼容）。若
  未来确需调整须发新架构版本并保留旧码语义。
- **未来预留（M-3）**：78 空闲码 `0xB2–0xFF` **明确保留给 V/M/A 扩展**
  （向量/矩阵/异步事件）及未来系统扩展；不挪作 v1.0 其他用途。
- **D 表（独立 4-bit）**：**68/128** 合法组合（8 函数×8 + not 4；7 保留
  opcode），见 §5。
- `--json` 输出逐码点分配（opcode/range/mnemonic/size/cond/family）+ 完整
  256 项 `opcode_table_256`（见 §8.4/cat draft）。

---

## 7. Gate (f)：目录覆盖缺口、B-2 短 X 格式与合法长度集

### 7.1 合法长度集关系（明文）

- 机制允许：`N=1..15` payload 槽 ⇒ 15 个长度（64..512 step 32）。
- **v1.0 合法长度集 = 目录条目长度集** = `{64,96,128,256,384,480,512}`
  （本草案 7 个长度；`fmt` 未分配码点 = 格式级 ILLEGAL DLC-01）。未来通过
  6-bit 格式号剩余 48 码加目录条目扩展（规则 12）。

### 7.2 修订 16 格式草案（B-2：短 X 回归）

槽序 `O^a D^b X^c L^d`，i 槽固定 `bits[32+32i+31:32+32i]`；bundle bits =
32+32×(a+b+c+d)；`max_ops=a+2b`；X 容量 `32c bit / 4c byte`；L 容量 d 字。

| fmt | 名称 | bits | 槽序列 | max_ops | aux byte | L | 角色 |
|---:|---|---:|---|---:|---:|---:|---|
| 0 | 64-O | 64 | O | 1 | 0 | 0 | 64 no-L |
| 1 | 96-OL | 96 | O L | 1 | 0 | 1 | **恢复 96-OL** |
| 2 | 96-OX | 96 | O X | 1 | 4 | 0 | **短 X（单 guarded add）** |
| 3 | 128-O3 | 128 | O3 | 3 | 0 | 0 | 128 no-L |
| 4 | 128-OL2 | 128 | O L2 | 1 | 0 | 2 | 128 ≥2L |
| 5 | 128-O2X | 128 | O2 X | 2 | 4 | 0 | **短 X（2 op + aux）** |
| 6 | 128-OXL | 128 | O X L | 1 | 4 | 1 | **短 X + literal（单 op）** |
| 7 | 256-O5DX | 256 | O5 D X | 7 | 4 | 0 | 256 no-L + aux |
| 8 | 256-O4X L2 | 256 | O4 X L2 | 4 | 4 | 2 | 256 ≥2L + aux+L |
| 9 | 384-O8D2X | 384 | O8 D2 X | 12 | 4 | 0 | 384 no-L + aux |
| 10 | 384-O6D2X L2 | 384 | O6 D2 X L2 | 10 | 4 | 2 | 384 ≥2L + aux+L |
| 11 | 480-O10X L3 | 480 | O10 X L3 | 10 | 4 | 3 | 长 bundle aux+L |
| 12 | 512-O13X2 | 512 | O13 X2 | 13 | 8 | 0 | 512 no-L + aux |
| 13 | 512-O10X L4 | 512 | O10 X L4 | 10 | 4 | 4 | 512 ≥2L + aux |
| 14 | 512-O13X L1 | 512 | O13 X L1 | 13 | 4 | 1 | 13 ops+aux |
| 15 | 512-O12X L2 | 512 | O12 X L2 | 12 | 4 | 2 | 12 ops+aux |

覆盖校验（`validate_catalog()` 0 error）：
- 64 no-L(fmt0)；96 恢复 OL(fmt1)+短 X(fmt2)；
- 128 no-L(fmt3/5) / ≥2L(fmt4)；256 no-L(7)/≥2L(8)；384 no-L(9)/≥2L(10)；
  512 no-L(12)/≥2L(13)；**修复 256/384/512 no-L 与 384 ≥2L 缺口**；
- 短 X（≤128b）存在：96-OX、128-O2X、128-OXL；X+L 存在（fmt6/8/10/11/13/14/15）；
- 16/64 fmt 码占用，余 48；所有格式 `nO+nD+nX+nL≤15`、`nO+2nD≤13`、
  `nX≤2`、`nL≤4≤8`。

### 7.3 格式替换 diff 与代价（B-2）

相对于上一轮 16 格式：
- **新增**：96-OL `(1,0,0,1)`、96-OX `(1,0,1,0)`、128-O2X `(2,0,1,0)`、
  128-OXL `(1,0,1,1)`；
- **移除**（4 个最低密度价值长格式，按 V0-E2 mixes 用量/尾负载测试）：
  - 480-O9D2X L2 `(9,2,1,2)`
  - 512-O10DX L3 `(10,1,1,3)`
  - 512-O11X L3 `(11,0,1,3)`
  - 512-O7D3X L4 `(7,3,1,4)`
- **常规密度代价**（n=4000，byte_aligned，p=0/0.5/1，T4 参考）：
  | mix | p | T4 | old16 | new16 | new−old |
  |---|---:|---:|---:|---:|---:|
  | ALU-heavy | 0.0 | 41.79 | 45.94 | 45.98 | +0.04 |
  | ALU-heavy | 0.5 | 40.96 | 45.06 | 45.77 | +0.70 |
  | ALU-heavy | 1.0 | 38.11 | 42.93 | 44.59 | +1.66 |
  | m68k-like | 0.0 | 47.00 | 50.99 | 50.85 | −0.14 |
  | m68k-like | 0.5 | 46.16 | 50.22 | 50.83 | +0.61 |
  | m68k-like | 1.0 | 44.87 | 49.24 | 50.52 | +1.28 |
  常规长 bundle 最高 +1.66 b/op（为短 bundle 能力付出的显式代价）。
- **尾 bundle 收益**见 §9.4（old16→new16 −24.16/−26.67 b/op），远超该代价。

### 7.4 目录大小开放研究（33 格式，更新）

`catalog_study.py`（n=4000）：33 格式扩展示例（低于 64 码上限）在 amended
16 基础上额外回收：

| mix | p | T4 | 16fmt | 33fmt | 16−T4 | 33−T4 |
|---|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 41.79 | 45.98 | 45.75 | +4.19 | +3.96 |
| ALU-heavy | 0.50 | 40.96 | 45.77 | 44.61 | +4.81 | +3.65 |
| ALU-heavy | 1.00 | 38.11 | 44.59 | 42.23 | +6.48 | +4.12 |
| m68k-like | 0.00 | 47.00 | 50.85 | 50.60 | +3.85 | +3.60 |
| m68k-like | 0.50 | 46.16 | 50.83 | 50.18 | +4.67 | +4.02 |
| m68k-like | 1.00 | 44.87 | 50.52 | 48.78 | +5.65 | +3.91 |

33 格式比 16 格式好 0.22–2.36 b/op（p/size 相关），但突破 R4 12–16 带并消耗
格式码。仍作为开放点 §12-1。

---

## 8. Gate (g) + B-3 容量/资源契约冻结提案

### 8.1 架构容量表（CAPACITY，machine-readable in catalog_draft.py）

| 字段 | 冻结值 | 依据 |
|---|---:|---|
| max_payload_slots | 15 | header 32 + 15×32 = 512b；grp_mask 15 bit |
| total_slot_budget_rule | `nO+nD+nX+nL <= 15` | 每格式槽数上限；validate 强制 |
| max_ops_per_bundle | **13** | catalog-derived（当前格式 max a+2b=13）；可升（见 §8.2） |
| max_groups_per_bundle | **13** | 每 group 非空（≥1 op）且 ops≤13；D 两半共享 group |
| max_ops_per_group | **13** | 单 group 可含全部 ops；与 ops/bundle 一致 |
| max_literal_slots | 8 | LIT-ref 3-bit index 上限（草案 max4） |
| max_x_syllables | **2** | catalog-derived max nX=2 |
| max_aux_bits_per_bundle | **64** | 32 bit × max_x_syllables=2 |
| max_aux_bytes_per_bundle | **8** | 4 byte × max_x_syllables=2（byte_aligned 主方案） |
| aux_x_syllable_bits/bytes | 32 / 4 | X 音节定义 |
| temp_window | 16 | v0.4.1 §14 冻结；独立（13 ops 最多 13 个 `@n` 写） |

### 8.2 13 vs 15 的裁决与理由

- **13 是 catalog-derived 而非硬件位宽 derived**：本提案冻结 v1.0
  `max_ops_per_bundle=13`（所有目录条目 ≤13），可在未来 v1.x 通过增加格式
  提升；oracle 指出 13 vs 15 无硬件宽度差异：grp_mask 已是 15 槽、fault-slot
  index 0..12 与 0..14 都是 4 bit。**仍选 13 的理由**：若现在声明 15，则
  14–15 op bundle 会成为新的“checker-legal 但无 v1.0 格式可编码”缺口
  （catalog 当前 max 13）；声明 13 与 v1.0 catalog 能力一致。未来加 O14/O15
  格式时提升上限无需改 header/硬件位宽，仅升 capacity 版本。
- `max_x_syllables=2`/`max_aux_bits=64`/`max_aux_bytes=8` 同样 catalog-derived
  （当前 nX≤2，13 ops+2X=15 槽边界）；未来增加格式/容量版本可升。
- `max_groups_per_bundle=13`：ops 上限 13 且 group 非空 ⇒ ≤13；payload 槽
  15 亦不更宽松。`max_ops_per_group=13`：同 bundle 上限。

### 8.3 Checker-legal 但 unencodable 的例子与契约职责（B-3）

以下 bundle 通过语义/语法 checker 但当前容量/目录不可编码，LogicalProvider/
checker 后续 lane **必须**按 CAPACITY 契约拒绝（`NO_FIT`/新错误码；实施不在
本 lane）：
- **13 个 guarded ALU**：byte_aligned 需 13 个 guard byte = 104 bit >64 bit
  （8 bytes）；old bitpacked 也 65 bit>64；超过 `max_aux_bits_per_bundle`/
  `max_aux_bytes_per_bundle` ⇒ 必须拒绝。
- **13 个 `adc`**：每 op 2 aux bytes ⇒ 26 bytes=208 bit >8 bytes；且需要
  X 槽，slot budget 也不允许 ⇒ 拒绝。
- **13 O ops + 2 literal words**：需 15 槽（O13L2）虽满足 payload 槽预算
  ≤15，但当前 16 格式中无 O13L2 条目 ⇒ 容量契约是必要非充分条件，格式
  匹配仍由 catalog query 报 `E_FORMAT_NO_FIT`。若未来新增 O13L2 格式即可
  编码，无需改容量上限。
- 契约公式（documented in CAPACITY.checker_contract）：bundle 必须满足
  `ops ≤ max_ops_per_bundle`、`groups ≤ max_groups_per_bundle`、
  `ops_per_group ≤ max_ops_per_group`、literal words ≤ max_literal_slots、
  所需 X 音节 ≤ max_x_syllables、aux 需求 ≤ max_aux_bits_per_bundle
  （byte 模式 ≤ max_aux_bytes_per_bundle）且所需总槽 ≤ 15；不满足者
  LogicalProvider/checker 必须拒绝；满足者仍须 format-fit 查询。
  注：本 lane 只改机读契约+文档，**不改 checker 实现**（后续 lane）。

### 8.4 机读目录完整性（M-4）

`catalog_draft.py` 现包含：
- `CAPACITY` 全表（上表）含 derivation/checker_contract；
- `opcode_table_256`：**全部 256 个 opcode**（base114 + guard20 + modifier44 +
  free_reserved 78）：每项 `opcode/range/mnemonic/size/cond/family`、
  `aux_fields`（order/name/bits/byte_width/byte_layout/domain）、`aux_bytes`、
  `aux_bits_bitpacked`、`aux_bits_bytealigned`、`o_operand_bytes`；
  aux_bytes 分布 0:187, 1:67, 2:2；
- `aux_syllable.x_modes`：byte_aligned（PRIMARY）、lane_split（hybrid）、
  bitpacked_legacy（rejected）；含每模式 cross-X 策略、overflow 规则、decode cost；
- `operand_category_rules`：memory offset = SIMM 或 LIT-ref，**永不为 GPR/TEMP**；
  base/index GPR only；超出 [-32,31] 的 imm12 使用 32-bit literal；out-of-range
  imm12 在 checker 阶段拒绝；
- `literal_rules` incl. non_canonical_64_decoder_rule / w_unsigned32_scope；
- `decoder_legality_rules`（16 条）与 `d_decoder_rules`；
- `d_half_syllable.valid_combos=68`/`flag_states`；
- 扩展 `validate_catalog()`：除哨兵槽/覆盖外，检查每格式
  `nO+nD+nX+nL≤15`、`nO+2nD≤max_ops`、`nX≤max_x_syllables`、
  `aux_bits_capacity≤max_aux_bits`、`aux_bytes_capacity≤max_aux_bytes`、
  `nL≤max_literal`、CAPACITY 自洽（`max_aux_bits==32*max_x`、
  `max_aux_bytes==4*max_x`、各上限关系、catalog maxima 与 capacity 一致）。

---

## 9. 密度验证（修订后全部重跑，n=4000, seed=1234, synthetic proxies）

### 9.1 主表：T4 基线 vs X 三模式 + D optimistic/constrained

| mix | p | T4 b/op | bp b/op | hyb(lane_split) b/op | **ba 主 b/op** | ba−bp | ba pad% | dpx%opt | dpx%con | ba con b/op | auxB/op | X槽/op |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 41.79 | 45.30 | 45.60 | **45.98** | +0.68 | 3.34 | 0.0 | 0.0 | 45.98 | 0.23 | 0.09 |
| ALU-heavy | 0.25 | 41.62 | 45.32 | 45.38 | **45.96** | +0.64 | 3.64 | 1.1 | 0.2 | 45.94 | 0.23 | 0.09 |
| ALU-heavy | 0.50 | 40.96 | 44.99 | 45.23 | **45.77** | +0.78 | 3.71 | 3.9 | 0.9 | 45.90 | 0.23 | 0.09 |
| ALU-heavy | 0.75 | 39.53 | 44.74 | 45.08 | **45.60** | +0.86 | 4.35 | 7.5 | 1.7 | 45.86 | 0.23 | 0.09 |
| ALU-heavy | 1.00 | 38.11 | 43.95 | 44.20 | **44.59** | +0.64 | 4.25 | 14.0 | 4.0 | 45.77 | 0.23 | 0.10 |
| m68k-like | 0.00 | 47.00 | 50.50 | 50.66 | **50.85** | +0.34 | 4.86 | 0.0 | 0.0 | 50.85 | 0.25 | 0.10 |
| m68k-like | 0.25 | 46.67 | 50.54 | 50.70 | **50.86** | +0.32 | 4.94 | 0.6 | 0.0 | 50.85 | 0.25 | 0.10 |
| m68k-like | 0.50 | 46.16 | 50.51 | 50.63 | **50.83** | +0.32 | 5.19 | 2.1 | 0.5 | 50.85 | 0.25 | 0.10 |
| m68k-like | 0.75 | 45.62 | 50.51 | 50.56 | **50.87** | +0.36 | 5.68 | 4.4 | 1.1 | 50.78 | 0.25 | 0.10 |
| m68k-like | 1.00 | 44.87 | 50.09 | 50.15 | **50.52** | +0.43 | 6.03 | 7.2 | 2.5 | 50.85 | 0.25 | 0.10 |

- bp = 原 bit-packed（否决）；hyb = lane_split 混合；ba = byte_aligned 主方案。
  **ba−bp：ALU +0.64..+0.86，m68k +0.32..+0.43 b/op**，验证 oracle 估
  +0.3–1.0 b/op（诚实报告 ALU 高端近 1.0）。
- 混合 lane_split 在 p=.5 相对 bp 仅 +0.24/+0.12，相对 ba 回收 0.54/0.20 b/op。
- D 捕获率与 bpo 均列出 optimistic 与 constrained；constrained 捕获率低
  （p=.5 ALU 3.9%→0.9%，m68k 2.1%→0.5%），bpo 影响 +0.13/+0.02 b/op。
  两个模型都保留（真实捕获依赖编译器分配）。
- pad% 3.3–6.0%，与 T4（2.1–5.7%）同量级。

### 9.2 密度叙事纠偏（M-2）

- **删除**上一轮“catalog-fix vs aux”任意分解；不再把成本强行拆成两项。
- **总成本 vs T4（p=.5，byte_aligned 主方案）**：T4 40.96→45.77（ALU
  **+4.81 b/op**）；46.16→50.83（m68k **+4.67 b/op**）。必须明确：**T4 是
  under-modeled 基线**——它没有 guard/modifier/4–5 操作数承载，D 语义/容量
  也未闭合；这些 b/op 是关闭冻结门的真实编码成本（含短格式替换的常规代价，
  见 §7.3）。
- W 宽音节备选在各 guard 敏感度下均比 X 再差（§9.5 W 列；measured
  +4.04/+4.54 b/op），确认 X 选择。
- **RVC 级密度在冻结 R4 方向下不可达**（32-bit 基础音节 + header + 8-bit
  opcode + A6 操作数字节 + 固定槽位）；**spec 没有密度门**；密度是编译器可
  调优目标（temp/bundle 调度/寄存器分配），不是 v1.0 冻结门。不得以密度
  为由重开 R4 冻结方向。

### 9.3 D pair capture 模型（M-1）

- optimistic：任意 2 个 D-eligible 可配对；constrained：相邻流序 + 规范
  低→高半序 + R6 同 group RAW/WAW 合法（r0 写忽略，WAR 合法）。完整 p 表格
  见 §9.1（dpx%opt/dpx%con 与 ba con b/op 列）。p=.5 摘要：
  ALU optimistic 3.9% / constrained 0.9%（bpo 45.77→45.90，+0.13）；
  m68k 2.1% / 0.5%（50.83→50.85，+0.02）。
- 另报告 corpus **D-capable 忽略寄存器窗上界**（非捕获率）：smoke 15.9%、
  合成程序 29.7%；真实窗口内 smoke 7.3%、程序 0%（无 D 窗分配）。维持 D8
  与 unsigned SIMM 0..7（oracle M-1 建议）。

### 9.4 Tail-heavy 与短格式（B-2）

`tail_density.py`（n=2000, seed=1234；强制分段 1/2/3 op = 40%/35%/25%，
独立打包模拟函数入口/出口/分支目标小 bundle；byte_aligned，optimistic D）：

| mix | p | T4 tail b/op | old16 tail b/op | new16 tail b/op | new−old | new−T4 |
|---|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 65.06 | 96.64 | **72.48** | −24.16 | +7.42 |
| ALU-heavy | 0.50 | 64.11 | 96.64 | **72.48** | −24.16 | +8.37 |
| ALU-heavy | 1.00 | 61.81 | 96.64 | **72.48** | −24.16 | +10.67 |
| m68k-like | 0.00 | 70.00 | 103.78 | **77.10** | −26.67 | +7.10 |
| m68k-like | 0.50 | 69.44 | 103.78 | **77.10** | −26.67 | +7.66 |
| m68k-like | 1.00 | 67.73 | 103.78 | **77.10** | −26.67 | +9.38 |

- 短 X 格式使用统计（p=.5，new16 tail）：96-OL 162/245 次、96-OX 133/143、
  128-O2X 179/178、128-OXL 35/49（ALU/m68k）；新格式显著消除 256-bit
  强制填充。
- new16 tail 仍比 T4 高 +7.1–10.7 b/op：T4 无 guard/mod/wide 语义且带
  64-D/128-D3 短 duplex 格式（new16 为 16 槽预算按 tiling 选择无短 D）；
  常规密度代价见 §7.3。短 X 带来的 tail 收益（−24/−27）远大于常规代价
  （+0.04..+1.66）。格式替换 diff 见 §7.3。

### 9.5 Guard 敏感度与 W 备选（byte_aligned、p=.5）

| mix | guard% | bpo | pad% | auxB/op | W_alt_lb_delta |
|---|---:|---:|---:|---:|---:|
| ALU-heavy | 5.0 | 45.09 | 4.2 | 0.13 | +1.54 |
| ALU-heavy | 10.0 | 45.41 | 3.8 | 0.18 | +2.86 |
| ALU-heavy | 15.0 | 45.80 | 3.8 | 0.23 | +4.25 |
| ALU-heavy | 14.4 (synthetic) | 45.77 | 3.7 | 0.23 | +4.04 |
| m68k-like | 5.0 | 50.66 | 5.4 | 0.19 | +3.03 |
| m68k-like | 10.0 | 50.84 | 5.2 | 0.24 | +4.41 |
| m68k-like | 15.0 | 51.54 | 6.0 | 0.29 | +5.82 |
| m68k-like | 10.4 (synthetic) | 50.83 | 5.2 | 0.25 | +4.54 |

---

## 10. B-4 完整 Decoder 合法性规则（格式级 ILLEGAL 除注明 C）

机读列表 `catalog_draft.DECODER_LEGALITY_RULES`（DLC-01..16）：

| ID | 规则 |
|---|---|
| DLC-01 | fmt 字段 ≥16 或保留 fmt 码 ⇒ ILLEGAL |
| DLC-02 | header reserved[31:21] ≠0 ⇒ ILLEGAL |
| DLC-03 | LIT-ref width=0：base index 必须 `< nL`，否则 ILLEGAL |
| DLC-04 | LIT-ref width=1：index 必须偶数且 `index+1 < nL`，否则 ILLEGAL |
| DLC-05 (C) | 非规范 64-bit literal（值落 signed32）：decoder **必须接受并解出完整 64-bit（lo/hi）**，不得拒绝/按 32-bit 重解释；encoder 负责规范化 |
| DLC-06 | 未用 O operand bytes（opcode 使用 <3 字节）必须 `0x00`，非零 ILLEGAL（`opcode_table_256[].o_operand_bytes` 给期望数） |
| DLC-07 | cmp 对目标 pd 必须偶数 p2..p30（p0/奇数 ILLEGAL）；对写 pd/pd+1 原子 |
| DLC-08 | 谓词逻辑单目标 pd (pand/por/pxor/pnot/pmov) 必须 p1..p31；p0 ILLEGAL |
| DLC-09 | carry cout aux 必须 p1..p31（p0 ILLEGAL）；cin 可 p0（合法 +1）；guard/sel pq 可 p0 |
| DLC-10 | 非法 modifier 组合：原子 op 的 modifier `be=1` 或 `ord=3(.so)` ⇒ ILLEGAL；原子允许 ord∈{none,aq,rl}；load/store 允许全部 8 组合 |
| DLC-11 | X 溢出：byte_aligned `Σaux_bytes > 4*nX`；lane_split `nPred>4*nX` 或 `nMod>4*nX`；legacy bitpacked `Σbits>32*nX` ⇒ ILLEGAL |
| DLC-12 | grp_mask 在 X/L 槽位必须 0；槽号 ≥ payload_slots 的位必须 0；最后 payload 槽位必须 0（无尾空 group）；否则 ILLEGAL |
| DLC-13 | 未用/保留位必须 0：X 记录保留高位（pred[7:5]/mod[7:3]）、未被消耗的 X 字节、未被引用的 L 槽、D `not` 未用 C/flags；非零 ⇒ ILLEGAL |
| DLC-14 | D opcode 9..15 保留 ⇒ ILLEGAL；D 操作数仅 GPR r0–7 或 SIMM0–7（按 B_imm/C_imm） |
| DLC-15 | 格式容量不变量（`nO+nD+nX+nL≤15`、`nO+2nD≤13`、`nX≤2`、`nL≤8`）由 catalog validation 保证；decoder 按格式表译码 |
| DLC-16 | **`.so`-on-AMO 裁决**：nwisa.md v0.4.1 §16.4 原子行仅许可 `.aq/.rl`、排除 `.be`；`.so` 未列于原子行，与 nwisa_spec atomics(modifiers=aq,rl) 一致 → 限制性读法权威：原子仅 aq/rl，`.so` 仅 load/store，`.be` 原子禁用 |

- D 附加规则见 `d_decoder_rules`：D opcode 9–15 ILLEGAL；`not` 的 C 字段与
  C_imm 必须 0；D 两半同 group；fault-slot 低半→高半。
- 说明：DLC-07/08/09 的谓词目标域是**格式级**（decoder 必须报 ILLEGAL），
  与 checker 静态规则重叠但不可省略（§13.8a 语义）。

---

## 11. 译码复杂度评估（修订后）

| 机制 | 表/逻辑规模 | 串行深度 / mux | 并行性 | 说明 |
|---|---|---|---|---|
| 6-bit fmt + 16 格式 | format ROM 16×15 slot-kind ≈ 480 bit | fmt 提取 0 级；format ROM 4 级（bundle 共享一次）；槽字段 mux ≤4 类（2 级） | 槽种类仅由 fmt 决定，O/D/X/L 可并行 | 固定槽位原则保持 |
| **X byte_aligned（主）** | opcode→aux_bytes 表（256×2 bit，可由 `opcode_table_256` 派生）；byte offset 前缀和 ≤13 槽（~4 级加法树）；≤8:1 byte lane mux（3 级）；固定位切片直连 | **~7 级**（前缀和+mux）；无 variable bit shift；O/D 操作数字段并行 | 是（X 字段依赖 opcode 前缀计数，但 bounded） | 比原 bit-packed ~10–12 级显著收敛；cross-X 允许-with-rule（byte 拼接） |
| X lane_split 混合 | 两个独立序号前缀计数（pred/mod）；同一 lane mux；固定 5b/3b 切片 | ~7 级（同 bounded） | 是 | 回收 0.20–0.54 b/op；复杂度略增（双计数器/lane 共享） |
| X bitpacked legacy | 256 表 + 前缀和 + 64-bit 可变移位 | ~10–12 级 | X 提取串行 | **否决** |
| W 宽音节备选 | 64-bit 固定布局 | 2 级 slot mux，无前缀和 | 是 | 译码最简但密度再差 +4.0–4.5 b/op |
| D8 | D opcode 表 16 项（9 用+7 ILLEGAL）；flags 3 bit 直连；B/C form 1-bit mux | 1 级查表 + 1 级 form mux；两半并行 | 是 | 无额外 group 元数据（R6 透明）；fault slot 低半先 |
| 64-bit literal | LIT-ref width+index；边界/偶数 pair 比较；L 槽 8:1 mux | 1 级比较 + 3 级 mux | L 槽固定位置并行 | 去重/对齐/宽度规范化是 encoder 职责；decoder 接受非规范 64-bit（DLC-05） |
| opcode 变体 | 178/256 已分配；78 free | 0 额外级 | 是 | guard/mod 变体区间 0x72–0xB1；D 表独立 |

---

## 12. 开放裁决点（修订后）

**已由 oracle 裁决并关闭（本轮）：**
- B-1 X 译码路径：采用 **path (b) byte_aligned 主方案**；bit-packed legacy 否决；
  hybrid lane_split 已评估（数据见 §2.3/§9.1）；cross-X 策略与溢出规则已定义。
- B-2 短 X 目录悬崖：修复（96-OL 恢复 + 96-OX/128-O2X/128-OXL），尾负载
  量化。
- B-3 容量契约：CAPACITY 字段+checker contract 文档化；13 定为 catalog-derived
  /可升（理由见 §8.2）；13 guarded ALU/13 adc/O13L2 示例记录。
- B-4 decoder 合法性完整化 + `.so`-on-AMO 限制性读法（DLC-01..16）。
- M-1 D：idx>63 修正、D 合法组合 68、D-capable 标 UB、pair capture 双模型、
  D SIMM 保持 unsigned 0..7。
- M-2 密度叙事纠偏（删除任意分解；RVC 不可达；无密度门）。
- M-3 presence 变体 rule-12 永久性；78 码保留 V/M/A；li/nop 保留已分配。
- M-4 机读目录完整化+扩展校验。

**仍开放（需要后续裁决/标定）：**
1. **目录大小 16 vs 33 扩展**：16 格式（R4 带内、余 48 码）vs 33（余 31 码）
   回收 0.22–2.36 b/op（§7.4）。建议维持 16；若 oracle 允许突破 R4 布局数
   可裁决扩展。
2. **X byte_aligned vs lane_split 混合**：lane_split 在 p=.5 回收 0.20–0.54
   b/op（相对 byte_aligned）且同属 bounded lane decode，但译码需两个前缀
   计数器/lane 共享逻辑；建议维持 byte_aligned 主方案，是否升级由 oracle/
   RTL 时序评审决定。
3. **真实 guard/modifier 频率标定**：当前密度率来自 smoke + 合成代表程序
   （synthetic proxy），无 NWISA 编译器/DBT 动态流；冻结前应以真实流重跑
   density_v1（guard 敏感度 5–15% 已给）。
4. **X byte_aligned 译码 RTL 时序/面积验证**：本 lane 无 NWISA 译码 synthesis
   flow；~7 级 mux 为代理估计，RTL 立项后需综合确认（若超时可回退 lane_split
   或 W，密度代价已量化）。
5. **LIT-ref index 容量演进**：3-bit index 上限 8 槽（当前目录 max L=4）；
   未来若需 >8 L 槽须新增操作数类别/转义或改 LIT-ref 方案（规则 12 前向
   兼容约束）。
6. **spec-grooming note（不阻塞本 lane）**：`nwisa_spec.py` 将 `li` 列为
   独立表项而 `toolchain-design.md` 将其描述为伪操作；同时 `nop` 编码分配
   在 §16.4 待定。本提案为与当前 spec 表一致保留 `li`/`nop` 各 1 码
   （178/256）；若后续由 orchestrator 在 nwisa.md/toolchain 统一为伪操作
   展开（`li→or`、`nop→add r0,r0,r0`），预算为 176/256（余 80）。**本 lane
   不修改 nwisa.md/spec 文件**，仅登记该对齐项。
7. **`.w` unsigned32 归一化**：§4.3 已限定 `.w` 可选归一为 32-bit literal 的
   范围；是否让编译器/汇编器默认启用该优化属工具链策略（不改变 decoder
   语义）。可作后续工具链优化项。
8. **格式替换偏好**：B-2 用短格式替换 4 个长格式（常规密度代价 +0.04..+1.66
   b/op，尾收益 −24/−27 b/op）。若 oracle 工作负载偏好长 bundle，可在此
   16 槽预算内重调被替换长格式（需重新跑两套 workload）。

---

## 13. 交付物、复现命令与验证记录

### 13.1 交付物路径

- `doc/arch/nwisa/encoding-v1-design.md`（本文件，中文）
- `core/nwisa/analysis/opcode_budget.py` — 精确 opcode 预算/分配/D 表（68/128）
- `core/nwisa/analysis/catalog_draft.py` — amended 16 格式机读草案：CAPACITY、
  X 模式/字段提取、256 opcode 表、literal/operand/decoder 规则、扩展校验
- `core/nwisa/analysis/measure_corpus.py` — 真实汇编器语料测量（idx>63 修正、
  D UB 标注、aux bytes/bits 双报）
- `core/nwisa/analysis/make_programs.py` + `programs/*.nwisa` — 合成代表程序
- `core/nwisa/analysis/density_v1.py` — T4 vs redesign，三 X 模式，D opt/
  constrained，guard 敏感度，W 备选
- `core/nwisa/analysis/tail_density.py` — 尾 bundle（1–3 op）old16/new16/T4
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

### 13.3 验证结果（如实）

- 已运行：以上全部命令；`catalog_draft.validate_catalog()` 返回 `[]`（含扩展
  M-4 校验：槽预算、max_ops、max_x、aux bits/bytes、capacity 自洽/catalog
  maxima 一致、coverage 短 X）；`opcode_budget.py` D 表输出 68/128；
  `make_programs.py` 重生成合成语料；`measure_corpus.py` 用真实汇编器上全部
  13 smoke + 3 合成程序 0 失败。
- `density_v1.py --n 4000` 复现 §9.1/9.5 全部数字（T4 基线一致：ALU-heavy
  p=0/0.5/1 =41.79/40.96/38.11；m68k=47.00/46.16/44.87）；`tail_density.py
  --n 2000` 复现 §9.4；`catalog_study.py --n 4000` 复现 §7.4。
- **未运行/跳过**：完整 `core/nwisa/tests/run_tests.py`（非本 lane 指派）；
  NWISA 译码器 RTL synthesis（本项目无此 flow，B-1 已说明）；checker/
  LogicalProvider 实现修改（后续 lane，按 B-3 仅提供契约+文档）。
- 未修改 `nwisa.md`/`toolchain-design.md`/`encoding-validation.md`/任何既有
  toolchain 文件；未 commit。

---

## 附录 A：opcode 预算逐 mnemonic 明细（由 `opcode_budget.py` 生成，同前）

| mnemonic | class | size/cond | 码点 |
|---|---|---|---:|
| add | INT_ALU | w,d | 2 |
| sub | INT_ALU | w,d | 2 |
| and | INT_ALU | w,d | 2 |
| or | INT_ALU | w,d | 2 |
| xor | INT_ALU | w,d | 2 |
| not | INT_ALU | w,d | 2 |
| sll | INT_SHIFT | w,d | 2 |
| srl | INT_SHIFT | w,d | 2 |
| sra | INT_SHIFT | w,d | 2 |
| neg | INT_ALU | pseudo→sub | 0 |
| mov | INT_ALU | pseudo→or | 0 |
| mul | INT_MUL | w,d | 2 |
| mulh/mulhu/mulhsu | INT_MUL | d | 1 each |
| div/divu/rem/remu | INT_DIV | w,d | 2 each |
| add.c/adc/sub.c/sbc | INT_ALU | 64 only | 1 each |
| pand/por/pxor/pnot/pmov | PRED_OP | — | 1 each |
| cmp | CMP_TEST | 10 cond×w,d | 20 |
| sel | SEL_CMOV | d | 1 |
| ld / ldx | LOAD | b,bu,h,hu,w,wu,d | 7 each |
| st / stx | STORE_ADDR | b,h,w,d | 4 each |
| lr / sc | LOAD / STORE_ADDR | w,d | 2 each |
| amoswap..amomaxu (9) | ATOMIC | w,d | 2 each |
| jmp/call/ret | BRANCH | — | 1 each |
| syscall/ebreak | SYSTEM | — | 1 each |
| fence/ifence | BARRIER | — | 1 each |
| nop / li | INT_ALU | — | 1 each |
| **合计** | | | **114** |
