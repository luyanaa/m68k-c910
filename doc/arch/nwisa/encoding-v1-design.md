# NWISA v1.0 编码重设计提案（Lane ENCRE）

> 状态：**v1.0 编码冻结门闭合提案（DESIGN PROPOSAL，非冻结）**，2026-12-30。
> 上游语义冻结：`doc/arch/nwisa.md` v0.4.1（§8 Q1 冻结门 (a)–(g)、§16.4 操作表、
> §12 谓词/carry、§3 bundle/group、R3 音节粒度变长）。
> 被否基线：`doc/arch/nwisa/encoding-validation.md` T4 16 格式冻结候选
> （oracle C1/C2 判定 UNSAFE——缺 4–5 操作数通道、guard/修饰符通道、D 语义、
> opcode 预算未重计、目录覆盖缺口、容量上限未明文）。
> 本提案**只**关闭编码冻结门 (a)–(g)，不修改任何语义冻结条款；保留 R4 冻结方向：
> 格式目录制变长、6-bit 格式号、Scheme A6 操作数字节、尾部固定 literal 槽、
> 8-bit opcode、group 掩码入 header。
> 证据全部由 `core/nwisa/analysis/` 下脚本基于真实工具链（`core/nwisa/asm`）
> 与 `core/nwisa/spec/nwisa_spec.py`（只读导入）确定性生成；命令见 §12。
> **本文件是提案，不是编码冻结**；开放裁决点见 §10。

---

## 0. 结论摘要

| 门 | 闭合机制（一句话） | 定量证据 |
|---|---|---|
| (a) 4–5 操作数通道 | **共享 32-bit 辅助音节 X 池**（bit-packed 顺序字段），opcode 子块声明每操作 aux 需求；操作数字节仍 ≤3 | 全部语料/程序操作 O 操作数字节需求 max=3；W 64-bit 宽音节备选比 X 多 +4.24/+4.69 b/op（p=0.5, measured rates）；纯 opcode 子块最小字段位宽 adc/sbc=36–42 bit >32 不可行 |
| (b) guard + `.aq/.rl/.be/.so` | X 池承载 5-bit guard/谓词额外交付与 3-bit modifier 字段；opcode **存在性变体**（guarded ALU/CF + modifier mem/atomic）声明 aux 消耗 | opcode 预算闭合：base 114 + guard 20 + modifier 44 = **178/256**，余 78；若 modifier 组合全体进 opcode 则 312/256（溢出 56）不可行；语料 guard 5.96%（smoke）/13.21%（程序），modifier 5.30%/6.74% |
| (c) 64-bit literal | LIT-ref 4-bit 载荷 = **1-bit width + 3-bit 基槽号**；64-bit 占偶对齐 L 对（低字在偶槽、高字在奇槽，恒 LE）；规范化宽度/去重（signed32 必用 32-bit，域外必用 64-bit） | 最大 L 槽 4（草案）/架构上限 8；语料 literal 需求 smoke 7.95% ops / 程序 24.83% ops；去重节省 1/16 word（smoke）、6/190 word（程序）；width bit 使槽索引 4→3 bit（仍覆盖最大 4 槽、架构上限 8 槽） |
| (d) D 音节语义 | D8：`opcode4 + A3 + B3 + C3 + flags3`；A 恒 GPR r0–7，B/C 由 flags 的 `B_imm/C_imm` 区分 GPR r0–7 或 SIMM 0–7；flags=size+B_imm+C_imm；4-bit opcode 表 9 函数+7 保留；D 槽两半同 group（grp_mask 仅音节边界） | 9 函数 × 8 flag 状态 = **72/128** op/variant 码；D-capable（忽略寄存器窗）smoke 15.9%、程序 29.7%；D8 窗口内 smoke 7.3%、程序 0%（生成器未做 D 窗分配）；维持 T2 D8 基线 |
| (e) opcode 预算重计 | 从 `nwisa_spec.py` 54 操作精确展开 size/cond；伪操作 neg/mov 不占码；操作数字节自描述 reg/imm 故无额外 opcode | **base 114** + guard 20 + modifier presence 44 = **178/256**（余 78）；反事实若 reg/imm 进 opcode 则 +65；完整 modifier 组合为 opcode 则 312/256 溢出 |
| (f) 目录覆盖缺口 | 修订 16 格式目录（R4 12–16 带内）：64/128/256/384/512 均有 no-L；128/256/384/512 均 ≥2-L；384 ≥2-L 补齐；明文“机制允许 N=1..15，v1.0 合法长度集 = 目录条目长度集” | 目录校验脚本 0 error；合法长度集 = {64,128,256,384,480,512}；16/64 格式码占用，余 48；扩展到 33 格式仅回收 0.18–0.93 b/op（见 §9.4） |
| (g) 容量上限冻结 | **max_ops_per_bundle=13，max_groups_per_bundle=13，max_ops_per_group=13**（沿用 T4 事实帽 13；最大 payload 槽 15 来自 grp_mask；D 对不可半槽分组；每 group 非空） | 目录全部条目 `nO+2*nD ≤ 13`；语料观测 max ops/bundle 13（smoke）/9（程序），max ops/group 11/5，max groups/bundle 5/3；`@n` 上限 16 独立于 ops 上限 |

**密度对照（n=4000, seed=1234, 真实 V0-E2 mixes，p_dup=0.5，measured 语料 aux 率）：**
T4 基线 ALU-heavy 40.96 b/op / m68k-like 46.16 b/op；
重设计 16 格式 **44.31 (+3.35) / 49.61 (+3.45) b/op**。
增量来自 T4 完全没有承载的 guard/wide/modifier 语义与 X 音节粒度/目录选择；
在 guard=5% 敏感度下增量为约 +3.0/+3.4 b/op；完整数据见 §9。

---

## 1. 需求输入与拒绝基线

### 1.1 必须编码的操作字段（来自 nwisa_spec.py §16.4）

对 54 个操作表项逐项解析操作数签名后，**每个操作需要进入 O 音节的操作数字节数
（Mem 操作展开 base+offset/index）最大为 3**；超出 3 字节的部分全部是
**谓词类字段 / guard / 修饰符**：

| 操作族 | 显式操作数 | O 操作数字节载荷（重设计） | X 辅助字段 |
|---|---:|---|---|
| `sel` | 4（rd,pq,ra,rb） | rd,ra,rb = 3 | pq 5 bit |
| `add.c` / `sub.c` | 4（rd,cout,ra,rb） | rd,ra,rb = 3 | cout 5 bit |
| `adc` / `sbc` | 5（rd,cout,ra,rb,cin） | rd,ra,rb = 3 | cout 5 + cin 5 = 10 bit |
| 守卫 ALU/移位（白名单） | 4（guard,dst,ra,rb） | dst,ra,rb = 3 | guard 5 bit |
| 守卫 `jmp`/`call` | 2（guard,target） | target = 1 | guard 5 bit |
| 带后缀访存/原子 | 2–3 | dst/rt,base,offset/index ≤3 | modifier 3 bit |
| `cmp` / 谓词逻辑 | 3 | pd,pa/pb 各 1 byte（PRED 类） | 0 |
| `ldx/stx/amo/sc` | 3 | base+index/off 2 + dst/rt 1 =3 | modifier 3 bit |
| `li` / `not`/移位单源 | 2 | 2 | 0 |
| 无操作数系统/屏障 | 0 | 0 | 0 |

`measure_corpus.py` 用真实汇编器验证：smoke 151 ops 与程序 757 ops 中
**O 操作数字节需求 max=3**（直方图 3B: 115/151，649/757；平均 2.66/2.75
字节/op，即 O 操作数字节利用率约 89–92%）；
22.1% 的程序操作带 aux 需求（0.98 bit/op；单操作 aux_bits 分布
0:590, 3:51, 5:114, 10:2）。这证明把谓词额外字段移入 X 后，**32-bit O 音节
永不溢出**，无需宽操作数音节承载基本操作数。

### 1.2 T4 被拒点

T4 的 O 音节固定 3 操作数字节，`sel`/carry/守卫 ALU/`adc` 无法编码；无
guard/修饰符字段；D 语义空缺；opcode 124 计数来自过时枚举；目录缺
256/384/512 no-L、384 ≥2-L；容量上限未明文。下面逐门闭合。

---

## 2. Gate (a)：4–5 操作数编码通道

### 2.1 方案位宽核算（32-bit O 音节 const）

| 操作 | opcode 8 + 3 操作数字节 24 + 额外谓词字段 | 合计 | 32-bit O 是否可行 |
|---|---:|---:|---|
| `sel` | 8+24+5 | 37 | 否（超 5 bit） |
| 守卫 ALU | 8+24+5 | 37 | 否 |
| `add.c`/`sub.c` | 8+24+5 | 37 | 否 |
| `adc`/`sbc` | 8+24+5+5 | 42 | 否（超 10 bit） |

**方案 C（纯 opcode 子块 + 紧凑字段）**：若把目标/源寄存器压成 6-bit GPR 字段
（丢类别前缀）：`sel` = 8+3×6+5 = 31 bit 可放入，但 §16.3 允许 sel 的 `ra/rb`
为寄存器/小立即数/literal，压缩为 GPR-only 会破坏冻结语义；`add.c` 同理源可为
立即数；`adc` 即使全 GPR 仍 8+3×6+5+5 = **36 bit > 32** 不可行。
⇒ **纯 opcode 子块不可行**（不是位宽不够就是语义能力缺口）。

**方案 W（每操作 64-bit 宽音节 W）**：固定 `opcode8 + opA/B/C 24 + aux 32`
（或 5 操作数字节+8 flags；本文按 64 bit/op 计）可容纳全部字段，译码最简
（无前缀解析）。密度代价：每个带 aux 的操作固定 +32 bit。
`density_v1.py` 以“aux 操作数占比 × 32 bit − X 槽位已付代价”给 W 相对 X 的
下界损失：p=0.5、measured guard 率下 **ALU-heavy +4.24 b/op、m68k-like
+4.69 b/op**（见 §9.3 W 列）。⇒ 密度不可接受（除非修 R3 允许半槽/非 32 位音节，
已冻结不可）。

**方案 X（共享 32-bit 辅助音节池，采用）**：O 音节只放 opcode+3 操作数字节；
额外字段（全是谓词/guard/修饰符）按 opcode 分类顺序 bit-packed 进格式中
固定位置的 **X 音节**。X 槽位 32 bit 可容纳至多 6 个 5-bit guard 字段或
3 个 adc 的 10-bit 字段或 10 个 modifier 3-bit 字段；多个带 aux 的操作共享
同一 X 池。格式声明 X 槽数（草案 0/1/2），total aux_bits ≤32×nX 即合法。
**字段分配**：按 program order 遍历 O 槽操作（D 槽两半 aux=0），累加每 op
的 aux 需求得到 bit offset；需求表由 opcode 分类唯一确定（见 §3）。
语料 aux 需求 0.98 bit/op，预算 X 槽/op ≈0.09–0.10（≈2.9–3.2 b/op raw
容量），远优于 W。

**草案路由表（机器可读见 `catalog_draft.py`）**：

| opcode 类别 | O 字节映射 | X 字段（顺序，LSB-first 打包） |
|---|---|---|
| 默认 3 操作数 | opA=操作数0, opB=操作数1, opC=操作数2 | 无 |
| `sel` | opA=rd, opB=ra, opC=rb | `pq` 5b |
| `add.c`/`sub.c` | opA=rd, opB=ra, opC=rb | `cout` 5b |
| `adc`/`sbc` | opA=rd, opB=ra, opC=rb | `cout` 5b, `cin` 5b |
| guarded ALU/移位/jmp/call（guard 变体 opcode） | 原映射 | `guard` 5b |
| modifier 变体（访存/原子） | 原映射 | `modifier` 3b（bit2=be；bit[1:0]: 0=none,1=aq,2=rl,3=so） |
| `cmp`/谓词逻辑/其他 | 原映射 | 无 |

X 槽位顺序固定在 L 之前（规范槽序 `O^a D^b X^c L^d`），X 不承载操作、不占
fault-slot 序号；其 grp_mask 位必须为 0（保留位非法由 decoder 检查）。

---

## 3. Gate (b)：guard 谓词与 `.aq/.rl/.be/.so` 修饰符通道

### 3.1 guard 谓词（P 扩展）

- guard 白名单：`add/sub/and/or/xor/not/sll/srl/sra`（9 函数 × `.w/.d` =18 个
  base 码点）+ 控制流 `jmp/call`（2 个码点，guard 是独立分支条件机制）。
  `neg/mov` 伪操作展开为 `sub/or`，继承其 guarded 变体。
- 编码：5-bit 字段直接存 p0–p31（p0 即无条件，guard 变体 opcode 允许 p0；
  语义等价于未守卫但也合法）。O 操作数字节不动。
- **存在性判定**：使用 **guard 变体 opcode**（每可守卫 base 码点 +1 个码点）：
  `0x72–0x85` 20 个码点。这样 decoder 仅由 opcode 就知道该 op 消耗 5-bit X
  字段；避免“所有白名单 ALU 无条件消耗 5 bit（即使未守卫）”的常驻成本。
  （若未来 opcode 压力过大可改常驻字段，但当前 178/256 有 78 余量，不采用。）

### 3.2 修饰符 `.aq/.rl/.be/.so`

- 合法组合语义：`.be` 独立 1 bit；顺序修饰符 aq/rl/so 至多一个（`split_token`
  冻结规则），编码为 2 bit：`00=none, 01=aq, 10=rl, 11=so`。合计 **3 bit** 字段
  （8 个编码状态覆盖全部合法组合；原子不带 `.be` 由 checker 拒绝）。
- 修饰符可施加于 `ld/st/ldx/stx/lr/sc/amo*`：base 码点 7+4+7+4+2+2+18 = **44**。
- **存在性判定**：modifier 变体 opcode（+44 码点）表示该 op 消耗 3-bit X 字段；
  无修饰符用 base opcode、aux_bits=0。
- **为何不做完整组合 opcode 变体**：`modifier_combinations` 对 load/store 为
  2(be)×4(ord)=8，对原子为 3；44 个 base 码点展开为 242 个码点，加上其余
  70 个非修改码点 = **312/256，溢出 56**（脚本 `opcode_budget.py` 精算）。
  ⇒ 修饰符**值**必须进字段；本提案把值放入 X 的 3-bit 字段，仅把“存在性”
  放入 opcode 变体（+44，仍只 178/256）。作为对照，若存在性也移入常驻字段
  （所有访存无条件耗 3-bit aux）可省 44 码点但增加约 0.5–1 b/op；列为开放点。

### 3.3 语料频率证据（真实汇编器）

`measure_corpus.py`：
- smoke：guard 9/151 ops = **5.96%**（ALU 7 + CF 2）；modifier 8/151 = **5.30%**
  （aq2/be3/rl2/so1）。
- 代表程序（ALU-heavy / m68k-like / guard-pressure）：
  guard 100/757 = **13.21%**（alu_heavy 14.4%，m68k_like 10.4%，
  guard_mod_pressure 17.9%）；modifier 51/757 = **6.74%**
  （alu_heavy 4.4%，m68k_like 7.1%，pressure 12.5%）。
- 注：guard 频率受生成器 50% 分支守卫影响，属**代理区间**；§9.3 给出
  guard=5/10/15% 敏感度，真实 NWISA 编译器/DBT 标定前不得把单值当测量值。

---

## 4. Gate (c)：64-bit literal 规则

冻结方向（R4/R5′）：尾部固定 L 槽；6-bit 小立即数字段符号扩展（域 −32..+31），
移位量取低 6 bit（32..63 仍免费）；32-bit literal 符号扩展，64-bit 全宽。

### 4.1 宽度判别与 LIT-ref 语义

- Scheme A6 操作数字节：`cat10` 且 `bit4=1` 为 LIT-ref；剩余 4 bit 载荷分配为
  **`bit3 = width`（0=32-bit，1=64-bit），`bits[2:0] = base slot index`（0..7）**。
  T4/A6 原先把 4 bit 全作 index（0..15）；改为 1+3 后最大 index 7 ⇒ 架构上限
  `max_literal_slots = 8`；本草案目录最大 nL=4，完全覆盖（3-bit 余量充足）。
  若未来格式需 >8 L 槽，须新增操作数类别/转义（列为开放点，不破坏现有码点）。
- index 语义 = **该 bundle 尾部 L 区域内的基槽号**（0 起）；32-bit 引用指向单槽，
  64-bit 引用指向偶对齐对的起始槽；literal 槽不是操作，不占 fault-slot 序号
  （§13.7 语义保持）。

### 4.2 对齐、高低字序

- 64-bit literal 必须占 **偶对齐 pair**：基槽号 `2k`，占 `2k`（低 32 位）与
  `2k+1`（高 32 位）；decoder 对 `width=1` 且 index 奇数或 `index+1 ≥ nL` 报
  格式级 ILLEGAL（§13.8a 类，编码可判定）。
- 字序恒为 **低字在前、高字在后**；取指/编码恒 LE（§11.3），**不随 `.be`
  数据后缀变化**（`.be` 只影响数据访存字节序）。
- 布局规范化：64-bit pairs 先放在偶槽 0,2,…，32-bit literal 随后放；这样 32-bit
  槽可为奇数（无对齐要求），64-bit pair 永远偶数且无需填充槽。例：3 个 32-bit +
  1 个 64-bit 需 5 L 槽，排布 `[lo,hi][32][32][32]`，ref 分别 width/index
  指向合理槽号。

### 4.3 32/64 去重交互

- 规范化宽度规则：**能由 32-bit 符号扩展精确重建的值（v ∈ [−2^31, 2^31−1]）
  必须使用 32-bit literal；域外值必须使用 64-bit pair**。同一 bundle 内按
  规范化后的 (value,width) 去重；共享同一 base slot 可被多个操作数字节引用。
- 后果：同一数学值不会同时存在 32-bit 与 64-bit 两份 representation；若某 bundle
  同时有 `.d` 与 `.w` 使用同一常量，只有能符号扩展的 signed32 值共享 32-bit，
  否则走 64-bit。`.w` 操作截断低 32 位的特例（unsigned 32 常量在 `.w` 中可用
  32-bit 槽）不在编码层特判，汇编器如需优化可把它归一到 signed32 等价表示；
  列为开放优化点（不改变解码规则）。
- 去重与宽度证据：语料程序 literal 239 ops 需 241 raw words，去重后 233
  （节省 8 words）；smoke 12 ops/16 raw/15 dedup；64-bit 字面量极少（程序 2 个，
  smoke 4 个），32/64 规则不会引入额外槽位，只增加 1 bit 宽度判别（原本浪费的
  一个 index bit）。

---

## 5. Gate (d)：D 音节语义（D8 基线冻结）

T2 已裁决 v1.0 维持 **D8 8-register 窗口**；§5 完成其语义定义。

### 5.1 D8 半音节布局（16 bit）

| bit | 字段 | 宽 | 定义 |
|---|---|---:|---|
| 15:12 | `opcode` | 4 | D 表 9 函数（0–8）+ 7 保留（9–15 必须 ILLEGAL） |
| 11:9 | `A` | 3 | **恒为目的寄存器 GPR r0–r7**（写 r0 结果丢弃§16.4 注） |
| 8:6 | `B` | 3 | 源1：由 flags.B_imm 决定 GPR r0–r7 或 SIMM 0–7 |
| 5:3 | `C` | 3 | 源2/移位量：由 flags.C_imm 决定 GPR r0–r7 或 SIMM 0–7 |
| 2:0 | `flags` | 3 | bit2=size（0=.w,1=.d）；bit1=B_is_imm；bit0=C_is_imm |

- **3-bit 操作数判别**：不是用值域前缀，而是由 **flags 的 form 位**（B_imm/C_imm）
  按操作数位置判别。A 永远 GPR；B/C 在 GPR 与 SIMM 之间切换。D 槽内**不允许**
  TEMP `@n`、PRED、FPR、LIT-ref、Mem 操作数（3-bit 字段无类别位）；这些操作
  opcode 不在 D 表，编码器必须令其走 O 槽。
- **SIMM 域**：草案定义 **unsigned 0..7**（D 局部规则）；R5′ 的 6-bit 符号扩展
  域 −32..+31 仅适用于 A6 操作数字节。若 oracle 要求 D 也符号扩展为 −4..+3，
  会降低 4..7 值的 duplex 捕获率（T2 密度需重跑）；列为开放点 §10-3。
- **flags 定义**（完整）：`size` 复用为 `.w/.d`；`B_imm/C_imm` 同时承担
  “立即数 vs 寄存器”判别，因此无需额外 form opcode；每个函数仍有 8 个 flag
  状态，覆盖 2 size × 4 form = 8。对 `not`（2 操作数）C 字段必须为 0、
  C_imm 必须为 0（非零 = 格式级 ILLEGAL）；对 3 操作数函数全字段使用。
- **D opcode 表映射**：`0 add, 1 sub, 2 and, 3 or, 4 xor, 5 not, 6 sll, 7 srl,
  8 sra`；`9..15 reserved`（解码 ILLEGAL）。`neg/mov` 为汇编伪操作，展开为
  `sub rd,r0,ra` / `or rd,ra,r0`（D 表可直接承载 r0 作 GPR）。
  9 函数 ×8 flag 状态 = **72 个合法 op/variant 码**，占 128 码空间的 72/128
  （16 opcode×8 flags）；7 个 opcode 可留扩展。这覆盖 nwisa_spec 中全部
  9 个 guardable 非伪 ALU/shift 的 w/d 变体（18 function-size 对）。
- **guard/修饰符与 D 的互斥**：guarded 操作、带 modifier 访存、sel/carry/
  cmp/原子/控制流均不在 D 表，只能 O+X；因此 D 槽操作 aux_bits 恒为 0，
  X 池字段分配跳过 D 槽。

### 5.2 `;;` 与 D 槽的 grp_mask 交互

- grp_mask 仍是**每 32-bit payload 槽 1 bit**（header[20:6]）。一个 D 槽包含
  两个 16-bit 半操作；**没有任何 bit 可表达两半之间的 `;;` 边界**。
- 规范语义：D 槽的两半属于**同一个 group**（该 group 的边界由 D 槽之后或更后
  的 grp_mask 位标记；D 槽前的边界在其前一槽的 bit）。因此：
  1. 编译器把两操作配入同一 D 槽，必须满足 R6 同 group 合法：两半之间禁止
     同 group RAW/WAW（可通过各自独立操作或 WAR/自读写合法）；不能通过 `@n`
     配对因为 D 槽不接受 TEMP 操作数——所以 D 槽两半必须互不依赖（除 WAR）。
  2. 若两半需要 `;;` 分隔（例如中间有架构寄存器 RAW/WAW 依赖需要跨 group），
     必须改选 O 槽格式，不能用 D 槽。
  3. fault-slot 编号仍按语义 program order：D 槽低半为前、高半为后，各自占
     序号（§13.7）；L/X 槽不计序号。
  4. grp_mask 在 X/L 槽位置的位必须为 0（保留非法）；写 0 的 D 槽边界规则
     与普通槽一致，仅粒度是“整 D 槽”。

### 5.3 证据

`measure_corpus.py`：D8 窗口内合格率 smoke 7.3%（11/151），程序生成器 0%
（未做 D 窗寄存器分配）；忽略 GPR 窗口（编译器可分配 r0–r7）的 **D-capable**
比例 smoke 15.9%、程序 29.7%。这与 V0-E2 T2 proxy 区间（W8 全操作数落入
10–45%）方向一致，支持维持 D8（T2 裁决）而不扩大到 D16。

---

## 6. Gate (e)：opcode 预算精确重计（由 nwisa_spec.py 生成）

`python3 core/nwisa/analysis/opcode_budget.py` 直接从 54 操作机读表展开：
伪操作 `neg`（→sub）与 `mov`（→or）**不占 opcode**；`nop`/`li` 在 spec 表中为
独立表项（尚无 pseudo 字段），本提案各分配 1 码点；若后续把 `li` 作为
literal 物化伪操作降为 `or`、`nop` 降为 `add.d r0,r0,r0`，可各减 1 码
（列为开放点 §10-5）。

### 6.1 族级预算表（exact，脚本输出）

| 族（op_class） | 码点数 | 展开依据 |
|---|---:|---|
| INT_ALU | 18 | add/sub/and/or/xor/not 6×2(w,d)=12；carry add.c/adc/sub.c/sbc 4；nop 1；li 1 |
| INT_SHIFT | 6 | sll/srl/sra 3×2(w,d) |
| INT_MUL | 5 | mul 1×2(w,d)；mulh/mulhu/mulhsu 3×1(.d) |
| INT_DIV | 8 | div/divu/rem/remu 4×2(w,d) |
| PRED_OP | 5 | pand/por/pxor/pnot/pmov 单目标 |
| CMP_TEST | 20 | cmp 10 cond ×2 size(w,d) |
| SEL_CMOV | 1 | sel.d 仅 .d |
| LOAD | 16 | ld 7 sizes；ldx 7 sizes；lr 2 sizes |
| STORE_ADDR | 10 | st 4 sizes；stx 4 sizes；sc 2 sizes |
| ATOMIC | 18 | 9 AMO ops ×2 sizes(w,d) |
| BRANCH | 3 | jmp/call/ret |
| SYSTEM | 2 | syscall/ebreak |
| BARRIER | 2 | fence/ifence |
| **base 合计** | **114** | 脚本 `base_opcode_points` |

- **立即数/寄存器区分**：Scheme A6 操作数字节自描述 GPR/TEMP/SIMM/LIT-ref，
  同一 opcode 同时服务 reg 与 imm 形式 ⇒ **额外 opcode = 0**。
  反事实：若把 reg/imm 区分编码进 opcode，需为 65 个相关码点再复制一份
  （+65）；即使如此仍可能在 256 内，但完全没必要且浪费余量。
- 脚本同时输出逐 mnemonic 完整表（54 行；见附录 A/ `<script> --json`
  `base_rows`），确保可机读复核。

### 6.2 变体扩展与溢出反事实

| 项 | 码点数 | 说明 |
|---|---:|---|
| base（无修饰符、无 guard 变体） | 114 | 不可少于规范表展开 |
| + guard 存在性变体 | +20 | 9 白名单 ALU/shift ×2 size=18 + jmp/call=2 |
| + modifier 存在性变体 | +44 | 访存/原子 base 码点各一份 |
| **重设计合计** | **178 / 256** | 余 **78** 码点（0xB2–0xFF） |
| 反事实：modifier 全体组合走 opcode | **312 / 256** | 溢出 **+56** ⇒ 必须用字段承载修饰符值 |
| 反事实：guard 与全部 32 谓词走 opcode | 不可行 | 18×2×32+…远超 256 |

脚本给出确定性分配区间：base `0x00–0x71`（114）、guard 变体 `0x72–0x85`（20）、
modifier 变体 `0x86–0xB1`（44）、空闲 `0xB2–0xFF`（78）。`--json` 输出逐码点
分配表（opcode、range、mnemonic、size、cond、family），可直接供未来
FormatCatalog provider 消费。

### 6.3 D 表预算（独立 4-bit 命名空间）

9 函数 ×8 flag 状态 = **72 / 128** 组合；7 保留 opcode。D 表独立于 8-bit O
opcode 空间（D 半音节自带 4-bit opcode）。

---

## 7. Gate (f)：目录覆盖缺口与合法长度集

### 7.1 合法长度集关系（明文）

- 编码机制（R3）：bundle 长度 = 32-bit header + N×32-bit payload 音节，
  N = 1..15（grp_mask 15 bit 上限）⇒ 机制允许长度集
  `{64,96,128,160,192,224,256,288,320,352,384,416,448,480,512}`（15 值）。
- **v1.0 冻结合法长度集 = 格式目录条目长度集**（本草案
  `{64,128,256,384,480,512}`）；未列入目录的 N 在 v1.0 解码视为未定义格式号
  （`fmt` 未被分配的码点 = 格式级 ILLEGAL）。R3 的“任意变长”含义是编码机制
  允许任意 N 且格式号自含，不是要求所有 N 都在 v1.0 目录中各有条目；未来
  扩展通过 6-bit 格式号 48 个空闲码新增条目（规则 12 兼容）。

### 7.2 修订 16 格式草案（R4 12–16 带内，机器可读 `catalog_draft.py`）

槽序规范 `O^a D^b X^c L^d`；槽 i 固定占据 `bits[32+32i+31:32+32i]`；
bundle bits = 32+32×(a+b+c+d)；`max_ops = a + 2b`；X 容量 32c bit；L 容量 d 字。

| fmt | 名称 | bits | 槽序列（O/D/X/L） | max_ops | aux_bits | L 字 | 覆盖角色 |
|---:|---|---:|---|---:|---:|---:|---|
| 0 | 64-O | 64 | O | 1 | 0 | 0 | no-L 64 |
| 1 | 128-O3 | 128 | O3 | 3 | 0 | 0 | no-L 128 |
| 2 | 128-OL2 | 128 | O L2 | 1 | 0 | 2 | ≥2L 128 |
| 3 | 256-O5DX | 256 | O5 D X | 7 | 32 | 0 | **no-L 256** + aux |
| 4 | 256-O4X L2 | 256 | O4 X L2 | 4 | 32 | 2 | ≥2L 256 + aux+L |
| 5 | 384-O8D2X | 384 | O8 D2 X | 12 | 32 | 0 | **no-L 384** + aux |
| 6 | 384-O6D2X L2 | 384 | O6 D2 X L2 | 10 | 32 | 2 | **≥2L 384** + aux+L |
| 7 | 480-O10X L3 | 480 | O10 X L3 | 10 | 32 | 3 | 长 bundle aux+L |
| 8 | 480-O9D2X L2 | 480 | O9 D2 X L2 | 13 | 32 | 2 | 长 bundle D+aux |
| 9 | 512-O13X2 | 512 | O13 X2 | 13 | 64 | 0 | **no-L 512** + aux |
| 10 | 512-O10X L4 | 512 | O10 X L4 | 10 | 32 | 4 | ≥2L 512 + aux |
| 11 | 512-O10DX L3 | 512 | O10 D X L3 | 12 | 32 | 3 | D+aux+L |
| 12 | 512-O11X L3 | 512 | O11 X L3 | 11 | 32 | 3 | 高 O+aux+L |
| 13 | 512-O7D3X L4 | 512 | O7 D3 X L4 | 13 | 32 | 4 | 高 D+aux+L |
| 14 | 512-O13X L1 | 512 | O13 X L1 | 13 | 32 | 1 | 13 ops+aux |
| 15 | 512-O12X L2 | 512 | O12 X L2 | 12 | 32 | 2 | 12 ops+aux |

覆盖检查（`catalog_draft.validate_catalog()`，0 error）：
- 64 no-L（fmt0）；128 no-L（fmt1）/≥2L（fmt2）；
- 256 no-L（fmt3）/≥2L（fmt4）；
- 384 no-L（fmt5）/≥2L（fmt6）——**修复 T4 384 缺 ≥2-L**；
- 512 no-L（fmt9）/≥2L（fmt10,13）——**修复 512 缺 no-L**；
- 256/384/512 的 no-L 均具备——**修复 T4 缺口**；
- 含 X 格式 13 个（fmt3–fmt15）且含 X+≥2L（fmt4/6/7/8/10/11/12/13/14/15）。
- 16 格式占 6-bit 64 码中的 16，余 48 码（R4 演进预留）。
- 目录选型由 V0-E2 mixes 密度压力筛选（保留 T4 长 bundle 的近优 slot 容量、
  用 X 替代 L 槽构造 aux 变体）；**不是**纯 greedy top-K 过拟合；密度对比见 §9。
- 注：T4 的 96-OL / 64-D / 128-D3 未进入 16 带内；这是 16 槽预算下按烤制
  mixes 密度选择的取舍（若需保留短 duplex 格式可替换长格式，密度代价约
  +0.3–0.4 b/op，见 §9.4/开放点）。

### 7.3 目录大小开放点（16 vs 33）

`catalog_study.py` 在同一候选池上给出 33 格式扩展示例（仍占 6-bit 64 码内，
余 31 码）。结果（n=4000, seed=1234）：

| mix | p | T4 b/op | 16 格式 b/op | 33 格式 b/op | 16−T4 | 33−T4 |
|---|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 41.79 | 45.16 | 44.87 | +3.37 | +3.08 |
| ALU-heavy | 0.50 | 40.96 | 44.31 | 43.43 | +3.35 | +2.47 |
| ALU-heavy | 1.00 | 38.11 | 42.26 | 41.33 | +4.14 | +3.22 |
| m68k-like | 0.00 | 47.00 | 50.35 | 50.03 | +3.35 | +3.03 |
| m68k-like | 0.50 | 46.16 | 49.61 | 49.43 | +3.45 | +3.27 |
| m68k-like | 1.00 | 44.87 | 48.59 | 48.38 | +3.72 | +3.50 |

⇒ 扩到 33 格式最多回收 **0.18–0.93 b/op**，但违反 R4 “12–16 布局”方向并消耗
格式码演进余量。**建议维持 16 格式草案**；若 oracle 更重密度可裁决扩到
33（≤64 码）——列为开放点 §10-1。

---

## 8. Gate (g)：容量上限冻结提案

| 架构上限 | 冻结值 | 依据 |
|---|---:|---|
| max_payload_slots | 15 | grp_mask 15 bit；header 32+15×32=512 bit 最大 bundle |
| **max_ops_per_bundle** | **13** | T4 事实帽 13；本目录全部条目 `nO+2nD ≤13`；fault-slot 序号 4 bit 可覆盖；保持 LogicalProvider 默认参数 |
| **max_groups_per_bundle** | **13** | 每 group 必须非空（parser 拒绝空 group，至少 1 op）；D 槽不可分割两半；故 group 数 ≤ ops 数 ≤13 |
| **max_ops_per_group** | **13** | 一个 group 可含 bundle 全部操作；与 max_ops_per_bundle 一致；无额外硬件/语义成本 |
| max_literal_slots | 8 | LIT-ref 1-bit width + 3-bit index；架构上限 8（草案用 ≤4） |
| temp_window | 16 | v0.4.1 §14 已冻结，独立于 ops 上限（注：13 ops 最多写 13 个不同 `@n`） |

补充：控制流每 bundle 至多 1 且末 group；陷入每 bundle 至多 1（§16.1/§13.7），
不改变上述上限；D 槽两半共享 group 是槽语法约束而非容量值。
语料观测：smoke max ops/bundle=13、max ops/group=11、max groups/bundle=5；
程序 max=9/5/3——均在冻结上限内。

---

## 9. 密度验证 vs T4 基线

### 9.1 基准与模型

`density_v1.py` 直接 import V0-E2 原型 `core/generator/nwisa_enc_proto.py`
（只读）复现 T4 基线，并用同一 synthetic op stream（`gen_ops`, n=4000,
seed=1234, mixes ALU-heavy/m68k-like）在修订 16 格式 + X 模型下重打包。
Aux 率取 `measure_corpus.py` 的 **measured 代表程序**：
ALU-heavy guard 14.4% / modifier 4.4% / carry 2.5%；
m68k-like guard 10.4% / modifier 7.1% / carry 2.5%。这些是显式假设（无真实
NWISA 编译器），并给出一条 guard 敏感度曲线（§9.3）。

### 9.2 主密度表（n=4000, seed=1234）

| mix | p_dup | T4 b/op | T4 pad% | T4 dpx% | 重设计 b/op | pad% | dpx% | Δ b/op | aux_ops% | aux_b/op | X槽/op |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ALU-heavy | 0.00 | 41.79 | 2.1 | 0.0 | 45.16 | 2.3 | 0.0 | +3.37 | 21.9 | 1.05 | 0.08 |
| ALU-heavy | 0.25 | 41.62 | 3.5 | 4.3 | 45.05 | 3.0 | 3.0 | +3.42 | 21.9 | 1.05 | 0.09 |
| ALU-heavy | 0.50 | 40.96 | 4.8 | 11.6 | 44.31 | 3.4 | 9.1 | +3.35 | 21.9 | 1.05 | 0.09 |
| ALU-heavy | 0.75 | 39.53 | 4.9 | 20.4 | 43.18 | 3.7 | 16.6 | +3.65 | 21.9 | 1.05 | 0.09 |
| ALU-heavy | 1.00 | 38.11 | 4.6 | 28.6 | 42.26 | 3.8 | 21.9 | +4.14 | 21.9 | 1.05 | 0.09 |
| m68k-like | 0.00 | 47.00 | 3.8 | 0.0 | 50.35 | 4.7 | 0.0 | +3.35 | 24.2 | 1.09 | 0.09 |
| m68k-like | 0.25 | 46.67 | 4.5 | 3.0 | 50.04 | 4.7 | 2.3 | +3.37 | 24.2 | 1.09 | 0.09 |
| m68k-like | 0.50 | 46.16 | 5.1 | 7.8 | 49.61 | 5.2 | 6.4 | +3.45 | 24.2 | 1.09 | 0.10 |
| m68k-like | 0.75 | 45.62 | 5.6 | 12.2 | 49.27 | 5.4 | 9.7 | +3.65 | 24.2 | 1.09 | 0.10 |
| m68k-like | 1.00 | 44.87 | 5.7 | 16.9 | 48.59 | 5.8 | 14.3 | +3.72 | 24.2 | 1.09 | 0.09 |

- 填充率与 T4 同量级（重设计 2.3–5.8%，T4 2.1–5.7%），说明目录修订未引入
  额外填充退化。
- duplex 捕获率略降（ALU p=1 28.6→21.9%；m68k 16.9→14.3%）：这是语义
  必然——guarded/modifier/sel/carry 操作不能进入 D（无 guard/PRED/LIT 字段），
  T4 未建模这些语义所以未扣除。已在 §5 定义 D 资格排他。
- 3.35–4.14 b/op 的增量是**关闭 gate (a)(b)(c)(d) 的真实成本**：T4 基线
  根本没有承载 guard/mod/wide，D 语义也未定义；重设计给出可解码完整编码。

### 9.3 机制分解与备选对比

**W 宽音节 vs X 共享池（p=0.5, measured rates）：**

| mix | guard% | 重设计 b/op | pad% | aux_b/op | W 替代相对 X 的下界增量 |
|---|---:|---:|---:|---:|---:|
| ALU-heavy | 5.0 | 43.95 | 4.5 | 0.56 | +1.61 b/op |
| ALU-heavy | 10.0 | 44.17 | 3.8 | 0.82 | +2.97 |
| ALU-heavy | 14.4 (measured) | 44.31 | 3.4 | 1.05 | **+4.24** |
| ALU-heavy | 15.0 | 44.34 | 3.4 | 1.09 | +4.44 |
| m68k-like | 5.0 | 49.57 | 5.8 | 0.81 | +3.15 |
| m68k-like | 10.4 (measured) | 49.61 | 5.2 | 1.09 | **+4.69** |
| m68k-like | 15.0 | 49.79 | 5.1 | 1.31 | +6.06 |

W 单操作 64-bit 宽音节密度明显更差（额外 +4.2–4.7 b/op）；X 共享池以
前缀和取字段的译码代价换取密度，选择 X。

**目录/aux 分解（p=0.5）：**
- 16 格式草案上：T4→重设计总增量 ALU +3.35 / m68k +3.45；其中
  “目录换成含 X 的 16 格式（对无 aux 操作流）”已占 +2.84/+3.68，
  其余 aux 边际 +0.51/−0.23（因为 X 槽已因目录形态支付；aux 填满原本浪费
  的槽容量）。这说明 16 带内容纳 X 的代价主要体现为**目录形态/长度选择**，
  而非 aux 位本身。
- 在 33 格式保持 T4 基底的对照中：目录增量 +1.26/+1.04，aux 增量
  +1.21/+2.23（最终 43.43/49.43）。即 X aux 机制真实位成本约 **1.2–2.2 b/op**；
  其余是目录覆盖/容量限制。
- 32/64 literal 规则：不改变槽位数（仅 width 1 bit 替换冗余 index bit），
  密度增量 0；收益是语义可解码。
- D 语义：无位宽增量（D8 与 T4 相同 16-bit 半音节）；72/128 表覆盖全部
  ALU/shift w/d 变体；代价仅 D 捕获率因 guard/修饰符排他略降（已在主表）。
- 容量冻结 13：目录所有条目 max_ops ≤13；不改变每操作 b/op。

### 9.4 目录大小影响（16 vs 33）

见 §7.3 表：33 格式仅比 16 格式好 **0.18–0.93 b/op**，却把 6-bit 格式码
占用从 16 提到 33。维持 16 格式的 R4 带内草案，同时把扩展选项与数据留作
oracle 裁决。

---

## 10. 开放裁决点（显式）

1. **格式目录条目数**：本提案主选 **16 格式**（R4 12–16 带内，余 48 个 6-bit
   码）；`catalog_study.py` 证明扩到 33 格式仅再省 0.18–0.93 b/op。若 oracle
   允许放宽 R4 布局数上限，可采用 33 格式扩展（仍需保留 31 码给未来扩展）。
2. **guard / modifier 存在性编码方式**：本提案用 +20/+44 个 opcode 变体承载
   “存在位”，使无 aux 操作零位开销（178/256，余 78）；替代是“常驻 aux 字段”
   （省 64 个 opcode 码点但每白名单 ALU/访存多 5/3 bit）。建议保留当前方案，
   若未来 opcode 压力上升可切换。
3. **D 3-bit SIMM 域**：草案取 unsigned 0..7（与 T2 proxy 窗口口径一致）；
   R5′ 6-bit 符号扩展仅对 A6 操作数字节。是否把 D 3-bit 也改为 signed
   −4..+3 需 T2 密度重跑与用户裁决。
4. **LIT-ref 索引宽度上限**：1-bit width 吃掉 4-bit LIT-ref 的一个 index bit，
   架构上限 8 L 槽（3-bit index）；当前目录最大 L=4 足够。若未来格式需 >8
   L 槽，需新增操作数类别/转义或改 LIT-ref 方案。
5. **`li`/`nop` opcode 分配**：本预算按 nwisa_spec 表将两者各计 1 码点；
   toolchain-design 将 `li` 声明为伪操作。若最终决定 `li→or`+literal、
   `nop→add r0,r0,r0` 展开，预算降为 176/256（178−2=176，余 80）；需与工具链 lane 统一。
6. **真实 guard/modifier 频率标定**：当前用代表性生成程序（guard 10.4–17.9%，
   modifier 4.4–12.5%）与 smoke（5.96%/5.30%）作区间；没有 NWISA 编译器/DBT
   动态流。冻结前应以实际 m68k DBT/NWISA 编译器统计重跑 `density_v1.py`；
   guard 敏感度已给 5–15%。
7. **X 池译码时序**：bit-packed 顺序字段需要 opcode 分类表（256×4 bit）+ 13 槽
   前缀和（约 4 级加法树）+ 64-bit 池变量移位/提取（约 6 级 mux）。若 RTL 时序
   不达标，可改为字节对齐 aux 字段（每字段 8 bit，省前缀加法/mux 但增加
   约 0.3–1.0 b/op）或回到 W 宽音节（密度代价见 §9.3）。
8. **`.w` 操作的 unsigned 32 立即数规范化**：可允许 `.w` 操作把 low32 常量
   归一为 32-bit literal（截断后等价）；若不允许则一律按 64-bit pair。此为
   汇编器/编码器规范化优化，不影响解码规则。
9. **短格式保留**：16 格式草案按 density 压力舍去 64-D/96-OL/128-D3 等短
   格式；若 oracle 要求保留短 duplex/短 literal 格式，需在 16 槽预算内替换
   长格式（预估 +0.3–0.4 b/op，ALU-heavy）或采用扩展目录。

---

## 11. 译码复杂度评估（每机制）

| 机制 | 表/逻辑规模 | 串行深度 / mux | 并行性 | 说明 |
|---|---|---|---|---|
| 6-bit fmt + 16 格式 | format ROM 16×15 slot-kind（2 bit/槽）≈ 16×30 bit | fmt 提取 0 级；format ROM ceil(log2 16)=4 级（全 bundle 共享一次） | 槽 i 的 O/D/X/L 种类只由 fmt 决定，可并行译码 | 槽字段 mux 最多 4 类 ⇒ 2 级 |
| X 辅助池 | opcode→aux_demand 表 256×4 bit（或 class 译码）；aux offset 前缀和 13 槽（~4 级 4-bit 加法树）；字段提取 X 池 ≤64 bit（当前 nX≤2）/变量移位 ~6 级 2:1 mux | 约 4+6=10 级 mux/加法，在 O opcode 译码之后，但 O 操作数字段并行 | O/D 操作数字段并行；仅 aux 字段提取依赖前缀 opcode | 比 W 复杂但可流水；可选字节对齐简化（§10-7）；表规模 <1 kbit |
| 4–5 操作数/guard/修饰符 | 由 opcode 类别直接给出（guard 变体/ modifier 变体/ sel/carry）/ 无额外数据表 | 与 X 池共享；字段固定 5b/10b/3b | 是 | 无宽音节；无需 64-bit 对齐逻辑 |
| W 备选 | 64-bit 固定布局 | slot 字段 2 级 mux；无前缀和 | 是 | 译码更简但密度差 4.2–4.7 b/op |
| D8 语义 | D opcode 表 16 项（9 用+7 保留 ILLEGAL）；flags 3 bit 直连；B/C form 1-bit mux（4 路操作数选择） | 1 级查表 + 1 级 form mux | 两半并行译码 | 无额外 group 元数据（R6 透明）；D 对 fault slot 低半先于高半 |
| 64-bit literal | LIT-ref 4-bit：width 1+index 3；索引边界比较 1 级；L 槽 8:1 读 mux | 1 级比较 + 3 级 mux | L 槽按 fmt 固定位置并行可用 | 去重/对齐/宽度规范化为**编码器**职责（decoder 仅按 width/index 取值与检查 ILLEGAL） |
| opcode 变体/预算 | 8-bit opcode 表；guard/modifier 变体区间 0x72–0xB1；D 表独立 | 0 级额外（opcode 直接分类） | 是 | 178/256 使用，78 空闲 |

---

## 12. 交付物、复现命令与验证记录

### 12.1 交付物路径

- `doc/arch/nwisa/encoding-v1-design.md`（本文件，中文提案）
- `core/nwisa/analysis/opcode_budget.py` — 从 nwisa_spec.py 生成精确 opcode
  预算/分配表（`--json` 机读；含反事实溢出）
- `core/nwisa/analysis/catalog_draft.py` — 机读格式目录草案（16 格式、header、
  容量、D 表、X 字段、literal 规则、合法长度集、校验器；`__main__` 输出 JSON）
- `core/nwisa/analysis/measure_corpus.py` — 用真实汇编器汇编 smoke + 代表程序，
  测量操作数分布/guard/修饰符/literal/D 资格/syllable 利用率
- `core/nwisa/analysis/make_programs.py` — 确定性生成代表性 `.nwisa` 程序
  （ALU-heavy / m68k-like / guard-mod-pressure；R6 合法）
- `core/nwisa/analysis/programs/*.nwisa` — 生成的测量语料
- `core/nwisa/analysis/density_v1.py` — T4 基线 vs 重设计密度、W 备选、guard
  敏感度、机制分解
- `core/nwisa/analysis/catalog_study.py` — 16 vs 33 格式目录大小研究

### 12.2 精确复现命令

```bash
cd /home/yanlu/m68k-c910
python3 core/nwisa/analysis/opcode_budget.py
python3 core/nwisa/analysis/opcode_budget.py --json
python3 core/nwisa/analysis/catalog_draft.py        # JSON + validation
python3 core/nwisa/analysis/make_programs.py        # 重生成 programs/*.nwisa
python3 core/nwisa/analysis/measure_corpus.py
python3 core/nwisa/analysis/density_v1.py --n 4000 --seed 1234
python3 core/nwisa/analysis/catalog_study.py --n 4000 --seed 1234
```

### 12.3 验证结果（如实记录）

- 已运行：上述全部命令；均退出码 0；`catalog_draft.validate_catalog()`
  返回空错误列表；`nwisa_spec.py` 只读导入。
- `measure_corpus.py` 成功用真实汇编器 `assemble_file` 汇编全部 13 个 smoke
  case 与 3 个生成程序（0 个 `ASSEMBLE FAIL`），并产出所有统计数字。
- `density_v1.py --n 4000` 复现 V0-E2 T4 基线数字与文中表格（ALU-heavy
  p=0/0.5/1: 41.79/40.96/38.11；m68k-like 47.00/46.16/44.87），确定性与
  seed/参数一致。
- **未运行/跳过**：完整 toolchain 测试套件 `core/nwisa/tests/run_tests.py`
  （非本 lane 被指派验证；未触碰任何既有 toolchain/文档文件）；RTL 时序综合
  验证（X 池译码路径属后续译码器 RTL 立项，本提案只给代理深度）。
- 未修改：`doc/arch/nwisa.md`、`doc/arch/nwisa/toolchain-design.md`、
  `doc/arch/nwisa/encoding-validation.md`、任何既有 toolchain 源文件；未提交
  git commit。

---

## 附录 A：opcode 预算逐 mnemonic 明细（由 `opcode_budget.py` 生成）

| mnemonic | op_class | size/cond | 码点 |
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
| mulh | INT_MUL | d | 1 |
| mulhu | INT_MUL | d | 1 |
| mulhsu | INT_MUL | d | 1 |
| div | INT_DIV | w,d | 2 |
| divu | INT_DIV | w,d | 2 |
| rem | INT_DIV | w,d | 2 |
| remu | INT_DIV | w,d | 2 |
| add.c | INT_ALU | 64 only | 1 |
| adc | INT_ALU | 64 only | 1 |
| sub.c | INT_ALU | 64 only | 1 |
| sbc | INT_ALU | 64 only | 1 |
| pand | PRED_OP | — | 1 |
| por | PRED_OP | — | 1 |
| pxor | PRED_OP | — | 1 |
| pnot | PRED_OP | — | 1 |
| pmov | PRED_OP | — | 1 |
| cmp | CMP_TEST | 10 cond ×w,d | 20 |
| sel | SEL_CMOV | d | 1 |
| ld | LOAD | b,bu,h,hu,w,wu,d | 7 |
| st | STORE_ADDR | b,h,w,d | 4 |
| ldx | LOAD | b,bu,h,hu,w,wu,d | 7 |
| stx | STORE_ADDR | b,h,w,d | 4 |
| lr | LOAD | w,d | 2 |
| sc | STORE_ADDR | w,d | 2 |
| amoswap | ATOMIC | w,d | 2 |
| amoadd | ATOMIC | w,d | 2 |
| amoand | ATOMIC | w,d | 2 |
| amoor | ATOMIC | w,d | 2 |
| amoxor | ATOMIC | w,d | 2 |
| amomin | ATOMIC | w,d | 2 |
| amomax | ATOMIC | w,d | 2 |
| amominu | ATOMIC | w,d | 2 |
| amomaxu | ATOMIC | w,d | 2 |
| jmp | BRANCH | — | 1 |
| call | BRANCH | — | 1 |
| ret | BRANCH | — | 1 |
| syscall | SYSTEM | — | 1 |
| ebreak | SYSTEM | — | 1 |
| fence | BARRIER | — | 1 |
| ifence | BARRIER | — | 1 |
| nop | INT_ALU | — | 1 |
| li | INT_ALU | — | 1 |
| **合计** | | | **114** |
