# NWISA v1.0 二进制编码路径实现报告（Lane TC3：T9 + T8 + 容量契约集成）

> 状态：**完成（未 commit）**。基准：编码冻结 commit `2eb3de6`
> （tag `nwisa-v1.0-encoding-freeze`）。规范事实源：
> `doc/arch/nwisa/encoding-v1-design.md` +
> `core/nwisa/analysis/catalog_draft.py`（只读导入，未复制、未修改）。
> 代码/注释为英文；本报告为中文。Python 3 stdlib only；未修改任何既有文件。

---

## 1. 交付物状态

| 交付物 | 状态 | 说明 |
|---|---|---|
| **D1 = T9** `core/nwisa/enc/` FormatCatalog provider + binary encoder | ✅ 完成 | `BinaryFormatProvider` 实现 `FormatCatalog` 接口（`capability` / `select_format` / `encode` / `decode`），另提供程序布局与 round-trip 比较；li 伪操作在编码前降级（R-12）；容量契约精确诊断；永不拆 bundle。 |
| **D2 = T8** `core/nwisa/dec/` 参考译码器 + golden decode tables | ✅ 完成 | 参考译码器实现 DLC-01..23 的格式级非法检查（拒绝时带确切 rule id）；`gen_decode_tables.py` 生成 JSON + Python 机器可读表（256 opcode、16 format、A6 256-byte 表、D 表、容量、DLC 注册表）。 |
| **D3** 集成验证 + 语料统计 + 报告 | ✅ 完成 | `core/nwisa/tests/run_encode.py`、9 个 `encode_negative` 用例目录、本报告。smoke/feature round-trip、DLC 定向变异覆盖、字节确定性、fuzz、v2corpus 200 程序统计均已完成。 |

---

## 2. 设计映射（从冻结目录派生，不手抄知识）

### 2.1 单一事实源导入（只读）

`core/nwisa/enc/opmodel.py` 集中从 `core/nwisa/analysis/catalog_draft.py` 读取：

- `FORMAT_SPECS` / `make_formats()` → 16 格式布局、槽位、容量、bit offset；
- `_opcode_table()` → 256 项 opcode 表（base 113 + guard 20 + modifier 44 +
  `0xB1` sentinel + free 78）；同时读取 `_aux_excluded_indices()` 复用
  aux 字段与 spec operand 的对应关系；
- `CAPACITY`（13 ops/groups/group-ops、effective literal 4、max_aux 8B/64b、
  max_x 2、payload slots 15、cliff shapes）；
- `SENTINELS`（O `0xB1` / D `9`）、`D_OPCODE_TABLE` / `D_RESERVED_OPCODES` /
  `D_IMM_DOMAIN`、`AUX_FIELD_BITS`、`SIMM_ENCODING_RULES`、`D_HALF_LAYOUT`、
  `D_SYLLABLE_LAYOUT`、`O_SYLLABLE_LAYOUT`、`HEADER_LAYOUT`、
  `DECODER_LEGALITY_RULES`、`CONTROL_FLOW_TRAP_RULES`、`BRANCH_OFFSET_RULES`。

bit 位置（header/O word/D half 字段）由机器可读 layout 字符串/列表解析得到
（`opmodel._parse_bits`），不是重新手写常量。Scheme A6 字节编码/解码集中
在 `opmodel.a6_enc_*` / `a6_decode_byte`，对照 `SCHEME_A6_BYTE_MAP`（E-3）：
GPR `00`、FPR `01`、TEMP `10 0 0`、LITREF `10 0 1`、PRED `10 1`、SIMM `11`。

### 2.2 编码路径（`core/nwisa/enc/encoder.py`）

1. **li 伪操作降级（R-12）**：`lower_op()` 把 `li rd, imm` 降为
   `or.d rd, r0, imm`（`decisions.pseudo_source="li"`），永不为 li 分配 opcode。
   其他伪操作 neg/mov 已由 parser 降级。
2. **每操作分析**：由 IR canonical mnemonic（`SPEC.resolve_mnemonic`）匹配
   catalog opcode entry：有 guard → `guard_variant`；有 modifier → `modifier_variant`；
   否则 `base`。按 opcode table 的 `o_operand_schema` 生成 O operand bytes
   （Scheme A6；MEM 展开为 base+offset/index；未用 byte 强制 0x00）；
   按 `aux_fields` 生成 X byte_aligned 记录（guard/pq/cout/cin/modifier；
   adc/sbc 为 2 个字节记录）。
3. **literal 规范化 + 去重（冻结门 c）**：signed32 域内用 width=0（32-bit
   literal）；域外用 width=1（64-bit pair）；按 (canonical width, value)
   bundle 内去重；64-bit pair 先在偶索引 `2k/2k+1` 分配（低字在前恒 LE），
   然后 32-bit literal 顺排。SIMM signed-6 域内不占 literal；shift amount
   按 `SIMM_ENCODING_RULES.shift_special` 用低 6 bit raw 编码（零 literal）。
   访存偏移：signed-6 内 SIMM；否则 width=0 literal 且检查 imm12
   `[-2048,2047]`（DLC-20 前置防护）。分支目标：signed-6 或 width=0
   literal（signed32 域，DLC-23 前置防护）。非分支 LABEL（数据重定位）
   编码为绝对地址 literal（见 §5 摩擦点）。
4. **D 音节资格（冻结门 d）**：由 `D_OPCODE_TABLE` 派生函数集合
   `{add,sub,and,or,xor,not,sll,srl,sra}`；仅 `.w/.d`、无 guard、无 modifier、
   ext base；A=dst ∈ r0..r7；B/C ∈ GPR r0..r7 或 unsigned SIMM 0..7
   （not 要求 C=0、C_imm=0）；`not` 支持 B_imm。D 半编码从
   `D_HALF_LAYOUT` 的 bits 打包；未用半槽填 D sentinel `9`（全 0 字段）。
5. **容量契约（CAPACITY）**：在格式选择前检查并给出精确 reason/violations：
   `max_ops_per_bundle`、`max_groups_per_bundle`、`max_ops_per_group`、
   `max_literal_slots_effective_v1`（>4 literal words）、
   `max_aux_bytes_per_bundle`（>8B）、`max_x_syllables`（>2）、
   `payload_slot_budget`（最小 O/D 槽 + X + L >15）。容量违规 → `EncodeError`
   code=`E_FORMAT_NO_FIT`, reason=`CAPACITY`, `violations=[...]`。
   容量合法但无目录格式 → reason=`NO_CATALOG_FORMAT`，并附匹配的
   `cliffs=[CLIFF-1..6]` 与 shape（ops/aux/x/lit/min_slots）。
   **编码器绝不拆分显式 `.bundle`。**
6. **格式选择（cheapest fit）**：遍历 16 个 `FORMAT_SPECS`，按
   `(bundle_bits, fmt)` 取最小可行格式。可行条件：`x_needed<=nX`、
   `lit_words<=nL`、ops 在 O 前缀 + D 后缀分配规则下能装入（见下）。
7. **O/D 槽与程序序**：物理 payload 槽顺序即程序序（槽扫描）：O 槽各 1 op，
   D 槽 H0→H1（H0=bits[31:16] program-order first/low；H1=bits[15:0]
   second/high）。分配规则：前 `o=min(nO,m)` 个 op 放 O 槽；余下后缀 op
   必须全部 D-eligible，且按其 IR group 分段、组内两两配对进 D 槽（每 D 槽
   两 real 或 1 real+1 sentinel；跨 group 不配对，满足 R-8“两 real halves
   同 group”与槽粒度 grp_mask）。未用 O 槽填 `0xB1` sentinel、未用 D 槽填
   双 D sentinel；mixed real+sentinel 槽按 canonical 放 real H0 / sentinel H1。
8. **X 槽**：所有 op 的 aux byte 按 program order 顺排到 `4*nX` 字节数组
   （byte_aligned；2-byte 记录可跨 X0/X1），未用字节 0x00。
9. **L 槽**：按分配写入 32-bit word，未引用 L 槽 0x00000000。
10. **header**：`fmt` bits[5:0]、`grp_mask` bits[20:6]（每个非末 group 最后
    一个 real op 槽之后置 1；末 group 尾槽不置位）、reserved bits[31:21]=0。
    输出：header + 槽序列，每个 32-bit word 小端字节序（O 槽 byte0=opC、
    byte1=opB、byte2=opA、byte3=opcode；与 E-3 一致）。

### 2.3 程序布局与标签（`core/nwisa/enc/program.py`）

- 直接分支标签操作数编码为相对当前 bundle 起点的字节偏移（R-9）。由于
  “标签需要 SIMM 还是 LITREF”会影响 bundle 格式/大小，进而影响偏移，采用
  有界不动点迭代（最多 100 轮）求 bundle offsets + label addresses；
  确定性收敛（测试程序 2 轮收敛）。
- 非分支 LABEL 操作数（如 `mov.d r10, target` 作为数据地址）按绝对地址
  literal 写入（standalone 二进制使用 SRM 默认逻辑基址/stride
  `0x80000000 + 16*bundle_index` 作为重定位占位值；外部链接器应走 §7.2
  最小重定位集 ABS32/ABS64，本二进制流无带内重定位表）。

### 2.4 参考译码器（`core/nwisa/dec/decoder.py`）

`decode_bundle(data)` / `decode_program(data)` 按 header fmt 表长切分；实现：

- DLC-01 fmt 未分配；DLC-02 reserved≠0；DLC-03/04 LITREF base index / pair
  alignment+range；DLC-05 接受非规范 64-bit pair 并解完整 64-bit（class C）；
  DLC-06 未用 O operand byte 必须 0；DLC-07 cmp pair pd 偶数 p2..p30；
  DLC-08 谓词逻辑单目标 p1..p31；DLC-09 carry_cout p0 非法（cin p0 合法）；
  DLC-10/DLC-16 modifier 合法性（原子 `.be`→DLC-10、`.so`→DLC-16；ld/st/ldx/stx
  8 组合合法；lr/sc 仅 aq/rl）；DLC-11 X aux 累计需求 > `4*nX`；DLC-12
  grp_mask 位合法性（X/L、zero-op/sentinel、last_op_slot trailing hole、
  ≥payload_slots 均须 0）；DLC-13 未用/保留位=0（aux 高位 bits[7:5]/bits[7:3]、
  未用 X/L、sentinel 字段、L pair-half 角色冲突、未引用 L 非零）；
  DLC-14 D reserved 10..15 / not C=0&C_imm=0；DLC-15 catalog validation
  不变量（见 §4 行 DLC-15）；DLC-17 sentinel 字段全 0 且零 op 语义；
  DLC-18 O `0xB2..0xFF` reserved；DLC-19 每 opcode operand-category schema
  不匹配（含 FPR 禁止、MEM base/index GPR-only、offset SIMM/LITREF）；
  DLC-20 访存偏移 LITREF width=0 且值∈[-2048,2047]；DLC-21 CF/trap 放置
  （≤1 real CF 在最后非空 group、≤1 real trap，sentinel 忽略，trap+CF 共存合法）；
  DLC-22 全 sentinel bundle 非法；DLC-23 branch LITREF width=1 非法。
- D 半译码从 `D_HALF_LAYOUT` 取字段；H0→H1 程序序；sentinel 半排除
  program order/group/fault；D `not` 校验 C=0 且 C_imm=0。

### 2.5 Golden decode tables（`core/nwisa/dec/gen_decode_tables.py`）

生成物（均机器生成、可重复）：
- `core/nwisa/dec/golden_decode_tables.json`（236 KB）
- `core/nwisa/dec/golden_decode_tables.py`（317 KB，`TABLES = {...}`）

内容：header/O/D 字段位布局、D 音节 H0/H1 放置、16 格式槽位/位偏移/容量、
256 项 opcode 表（mnemonic/size/cond/family/range/sentinel/aux_bytes/
aux_fields/o_operand_bytes/o_operand_schema）、D 16 码表（function/sentinel/
reserved）、Scheme A6 256 字节分类表、aux 字段位宽、CAPACITY、sentinel、
DLC-01..23 注册表。`--check` 做逐字节确定性与完整性校验。

---

## 3. 验证证据（精确命令 + exit code）

```bash
cd /home/yanlu/m68k-c910
python3 -m py_compile core/nwisa/enc/*.py core/nwisa/dec/*.py core/nwisa/tests/run_encode.py
# exit 0
python3 core/nwisa/dec/gen_decode_tables.py --check
# golden decode tables OK (nwisa-v1.0-golden-decode-tables-1)
# exit 0
python3 core/nwisa/tests/run_encode.py --quiet
# smoke:      13 passed (3 expected capacity rejects), 0 failed
# feature:    45 passed (7 expected capacity rejects), 0 failed
# encode-neg: 9 passed, 0 failed
# DLC 01..23: 23 passed, 0 failed
# provider:   58 cases, 0 failed
# golden:     PASS
# xcheck:     6 passed, 0 failed
# D-directed: 3 passed, 0 failed
# fuzz:       200/200 round-trip; corruption accepted=55 rejected=145
# v2 stats:   programs 0/200 encodable; bundles 7843/11886 encodable
# RESULT: PASS
# exit 0
```

### 3.1 Round-trip 证据

- **smoke**：13 个用例中 10 个可编码 → 编码两次字节完全相同（byte
  determinism）→ 参考译码 → `compare_ir_programs` 精确语义比较（操作序列、
  group 划分、mnemonic、guard、suffixes、operand；canonical lowering: li→or.d，
  label 解析为编码偏移/绝对重定位值，shift amount 比较低 6 bit，IMM 宽度按
  canonical width 比较）→ 10/10 零 mismatch。
- **feature**：45 个用例中 38 个可编码 → 全部编码/译码/精确 IR 比较通过，
  零 mismatch。
- **encode-negative**：9 个容量/cliff 用例全部精确匹配 reason/violations/cliffs。
- **D 定向**：3 个 D 路径用例通过（7 个 D-eligible 操作进 fmt7 的 D 槽两个 real
  half，含 D `not` + B_imm、D shift、`.w/.d`；6 个 D 操作 single real+sentinel
  canonical H0/H1；强制 fmt10 的 mixed real+sentinel + group boundary；
  roundtrip 全匹配）。
- **fuzz 合法编码**：从 v2corpus 200 程序抽取 200 个可编码且无 LABEL 的合法
  bundle，provider 编码 → 自身译码 → 精确比较：**200/200**；单 bundle 编码
  重复性同样验证一致。
- **随机破坏 fuzz**：对 200 个合法编码随机翻转 1–3 bit，共 200 试验：
  decoder 接受 55（翻转后仍合法）、以 `DecodeError` 拒绝 145，无未捕获异常；
  触发规则含 DLC-01/02/03/04/06/07/12/13/14/17/18/19/20 与 E_BUNDLE_LENGTH。
- **格式选择交叉验证**：6/6 与 catalog_draft 预期一致（fmt0/fmt14/fmt7/fmt3 等；
  含 R-4 已修复的 5 guarded + 1 literal → fmt14 512-O11X2L2；6 D-eligible →
  fmt7 256-O5DX 优于 384，2 D-eligible 用更小的 fmt3 128-O3）。
- **provider ↔ checker 集成**：用 `BinaryFormatProvider` 作为 checker
  `catalog` 重新汇编 13 smoke + 45 feature 共 58 用例：可编码全通过，不可编码
  全部只报 `E_FORMAT_NO_FIT`（无其它错误码）。

### 3.2 不可编码既有语料（按设计为 encode-negative 期望）

- **smoke 13**：10 可编码；3 个预期 `E_FORMAT_NO_FIT`：
  - `s03_mul_div`：`CAPACITY:max_literal_slots_effective_v1`（bundle0 10 ops /
    5 dedup literal words > effective4）。
  - `s05_pred_cmp_sel`：`CAPACITY:payload_slot_budget`（bundle1 13 ops +
    aux8→2X + 1L = 16 payload slots > 15；E-2 容量过载）。
  - **`s04_carry_chain`（额外发现）**：`CAPACITY:max_aux_bytes_per_bundle`,
    `CAPACITY:max_x_syllables`（9 ops / 10 aux bytes > 8，x=3>2）。任务说明只
    点名 s03/s05；本实现如实将 s04 也登记为容量拒绝（capability 必要非充分）。
- **feature 45**：38 可编码；7 个预期容量拒绝：
  `alu_immediates_small_literal`、`alu_wd_boundaries`、
  `atomics_modifiers_aq_rl_all_ops`、`carry_cin_edges`、
  `guard_semantics_whitelist`、`li_literal_boundaries`、
  `memory_modifiers_all_mnemonics`（均因 >4 literal words / >8 aux bytes /
  16-slot 过载，精确 diagnostics 见 runner 输出）。
- 所有不可编码情况 code 均为 `E_FORMAT_NO_FIT`（checker contract）；encoder
  未拆分任何 bundle；未修改语料。

### 3.3 编码器容量/cliff 负向用例（`core/nwisa/tests/encode_negative/`，9 个）

| 目录 | 期望 reason | 期望 violations / cliffs |
|---|---|---|
| capacity_ops_gt13 | CAPACITY | max_ops_per_bundle, max_ops_per_group |
| capacity_aux_gt8 | CAPACITY | max_aux_bytes_per_bundle, max_x_syllables |
| capacity_literal_gt4 | CAPACITY | max_literal_slots_effective_v1 |
| capacity_literal_pairs_gt4 | CAPACITY | max_literal_slots_effective_v1（3×64b pair = 6 words） |
| capacity_slot_budget | CAPACITY | payload_slot_budget（cliffs CLIFF-1,CLIFF-3） |
| cliff1_13ops_1lit | NO_CATALOG_FORMAT | cliffs CLIFF-1 |
| cliff2_aux_gt4_lit_gt2 | NO_CATALOG_FORMAT | cliffs CLIFF-2 |
| cliff4_12ops_3lit | NO_CATALOG_FORMAT | cliffs CLIFF-4, CLIFF-6 |
| cliff6_11ops_3lit | NO_CATALOG_FORMAT | cliffs CLIFF-6 |

（这些用例由 Parser 直接解析后进 encoder，以便容量 >13 ops 等情形不被
logical checker 提前拦截；其余正常测试用例走完整 assembler+checker。）

### 3.4 v2corpus 200 legal 程序编码率（诚实统计，不拆分）

| 指标 | 数值 |
|---|---:|
| 程序总数 | 200 |
| 完整程序可编码（不拆分，全部 bundle 可容纳） | **0 / 200 (0.0%)** |
| 程序首个失败 reason | CAPACITY 191；NO_CATALOG_FORMAT 9 |
| 程序首个失败 violations | literal effective4 183；payload slot budget 108；max_aux 3；max_x 3 |
| bundle 总数 | 11,886 |
| bundle 可编码（label 乐观取 0，仅形状评估） | **7,843 / 11,886 (65.99%)** |
| bundle 失败 reason | CAPACITY 3,895；NO_CATALOG_FORMAT 148 |
| bundle 失败 violations | literal 3,656；slot budget 2,302；max_aux 13；max_x 13 |
| 可编码程序 round-trip | 0/0（无可完整编码程序） |

结论：v2corpus 在逻辑层生成，未建模编码容量；单 bundle 约 66% 可编码，
但因程序含 20–100 个 bundle，完整程序“无拆分全编码”为 0/200（架构明文
性质 `checker-legal ⊋ encodable`）。cliff/容量违例应由 compiler/bundler 在
bundle 构造期拆分规避；encoder 对已成形 bundle 只报 `E_FORMAT_NO_FIT`。

### 3.5 DLC-01..23 定向变异覆盖表（每行至少一个精确触发测试）

| DLC | 变异/测试方法 | 结果 |
|---|---|---|
| DLC-01 | header fmt ↔ 16（未分配） | rejected:DLC-01 |
| DLC-02 | header reserved bit21 ↔ 1 | rejected:DLC-02 |
| DLC-03 | fmt1 LITREF width0 index 0→1（nL=1） | rejected:DLC-03 |
| DLC-04 | fmt4 LITREF width1 index 0→1（奇数） | rejected:DLC-04 |
| DLC-05 (C) | 64-bit pair 值改为 5（非规范） | accepted:value=5 width=64（class C 接受并解全 64b） |
| DLC-06 | nop 未用 opB byte → 0xFF | rejected:DLC-06 |
| DLC-07 | cmp.eq.d pd p2→p3（奇数） | rejected:DLC-07 |
| DLC-08 | pand pd p5→p0 | rejected:DLC-08 |
| DLC-09 | add.c carry_cout aux p2→p0 | rejected:DLC-09 |
| DLC-10 | atomic `.aq` modifier→`.be.aq` | rejected:DLC-10 |
| DLC-11 | fmt7 (nX=1) 5 个 guarded O op（需求 5B>4B） | rejected:DLC-11 |
| DLC-12 | grp_mask bit at last_op_slot := 1 | rejected:DLC-12 |
| DLC-13 | fmt2 未用 X byte1 := 1 | rejected:DLC-13 |
| DLC-14 | D half opcode := 10（reserved） | rejected:DLC-14 |
| DLC-15 | 变异 FORMAT_SPECS 加入 nX=3 格式后 catalog validation | catalog_reject:n_errors=5（DLC-15 由 catalog validation 保证，非 decoder runtime） |
| DLC-16 | atomic `.aq` modifier→`.so` | rejected:DLC-16 |
| DLC-17 | O sentinel `0xB1` 未用槽 opA := 1 | rejected:DLC-17 |
| DLC-18 | nop opcode → `0xB2`（free reserved） | rejected:DLC-18 |
| DLC-19 | ldx base operand GPR r2→TEMP @0 | rejected:DLC-19 |
| DLC-20 | 访存偏移 literal 1000→3000（>imm12） | rejected:DLC-20 |
| DLC-21 | 两个 CF op；jmp 在非末 group | rejected:DLC-21 |
| DLC-22 | fmt0 单 O sentinel（全 sentinel bundle） | rejected:DLC-22 |
| DLC-23 | branch target LITREF width=1 | rejected:DLC-23 |

---

## 4. 集成摩擦点 / Gap 备注（供 Orchestrator 裁决，未擅自改动）

1. **catalog_draft.py 位置**：现位于
   `core/nwisa/analysis/catalog_draft.py`（设计证据目录），`enc/opmodel.py`
   通过 sys.path 只读导入。建议后续迁移到更规范的 `core/nwisa/spec/`（或
   暴露公开访问器），但本 lane 未移动。另：`catalog_draft.py` 没有模块级
   `opcode_table_256` 变量，实际由私有 `_opcode_table()` / `catalog_to_dict()`
   构造；本实现只读调用 `_opcode_table()` 与 `_aux_excluded_indices()`
   （未复制内容）。若迁移建议同时提供公开常量/函数。
2. **O/D 槽程序序解释（重要实现裁定）**：冻结文本明确了 D 半 H0→H1 顺序与
   两 halves 同 group，但未逐字写明 O 槽与 D 槽之间如何交织为 program
   order。本实现采用自然硬件规则：**物理 payload 槽扫描序 = program order**
   （O 槽区全部先于 D 槽区；D 槽内 H0→H1），因此编码分配为 “O 前缀 + D 后缀
   （组内配对）”。这与 grp_mask 槽粒度、R-8 同 group、fault-slot 紧凑编号
   一致，并在 smoke/feature/fuzz 全部 round-trip 验证通过。若未来硬件
   decoder 设计意图不同（如 D 可与 O 任意交错），需冻结补充规则并同步
   encoder/decoder。
3. **非分支 LABEL 数据重定位**：设计冻结 R-9 分支 PC-rel32、§7.2 最小重定位
   集含 ABS32/ABS64，但编码流未定义带内重定位表。本实现为 standalone
   round-trip 把非分支 LABEL 编码为绝对地址 literal（默认
   `0x80000000 + 16*bundle_index`，与参考 SRM 逻辑基址/stride 一致）；
   外部链接器场景应改为 ABS32/ABS64 重定位占位（需工具链/linker 约定）。
4. **header 字节序**：设计中 E-3 明确了 O 音节与 D half 的比特/小端字节序，
   header 未逐字声明内存字节序；本实现按同构小端 32-bit word 输出（byte0
   含 fmt/grp_mask 低字节，byte3 含 reserved bit24–31 高字节），decoder 对称。
   建议后续文档明确。
5. **smoke/feature 额外不可编码用例**：除任务点名的 s03/s05 外，实测
   `s04_carry_chain`（10 aux bytes >8）及 7 个 feature 用例也容量拒绝；
   已如实登记为期望 diagnostics（不修改语料）。v2corpus 完整程序 0/200 可
   无拆分编码，bundle 级 65.99% 可编码（label 乐观）——属架构既定
   “checker-legal ⊋ encodable”，需 compiler/bundler 拆分。
6. **Golden tables 体积**：当前 JSON 236KB / Python 317KB（256-entry A6 表
   较大）；机器可读完整导出便于 RTL 讨论，若提交体积敏感可后续拆分/压缩，
   本 lane 保持完整。
7. **runner 使用少量私有入口**：`run_encode.py` 为统计/定向测试调用
   `ENC._plan` 等私有函数；若后续希望稳定 API，可在 `enc` 暴露公开
   `plan_bundle` / `analyze_bundle`。
8. **未运行/跳过**：未运行既有 `run_tests.py` / `run_v2.py`（非本 lane
   指派且未修改既有文件）；未 commit。`.gitignore` 含 `*.jsonl`（本 lane
   未新增 jsonl；orchestrator 提交时按约定处理）。

---

## 5. 文件清单

新增文件（仅以下路径；未修改任何既有文件）：

```
core/nwisa/enc/__init__.py
core/nwisa/enc/opmodel.py
core/nwisa/enc/encoder.py
core/nwisa/enc/program.py
core/nwisa/dec/__init__.py
core/nwisa/dec/decoder.py
core/nwisa/dec/gen_decode_tables.py
core/nwisa/dec/golden_decode_tables.json
core/nwisa/dec/golden_decode_tables.py
core/nwisa/tests/run_encode.py
core/nwisa/tests/TC3-REPORT.md
core/nwisa/tests/encode_negative/capacity_ops_gt13/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/capacity_aux_gt8/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/capacity_literal_gt4/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/capacity_literal_pairs_gt4/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/capacity_slot_budget/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/cliff1_13ops_1lit/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/cliff2_aux_gt4_lit_gt2/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/cliff4_12ops_3lit/{case.nwisa,expect.json}
core/nwisa/tests/encode_negative/cliff6_11ops_3lit/{case.nwisa,expect.json}
```
