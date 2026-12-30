# P2D-D1 报告：NWISA Decoder Golden / 语料 / 验证基础设施

- Lane：**D1**（golden 表 / 语料 / 工具 / harness 基础设施）
- 契约基线：`core/rtl/NWISA-DECODER-CONTRACT.md`（冻结提交 `4bdc62d`，tag
  `nwisa-decoder-contract-frozen`），写域按 §10.1。
- 约束遵守：未 commit；未修改任何冻结 golden/catalog/decoder.py/enc 文件；
  生成器/harness 仅用 Python 3 stdlib。

---

## 1. 交付物映射（§10.1）

| # | 交付物 | 文件 | 状态 |
|---:|---|---|---|
| 1 | RTL 解码表生成器 + include | `core/generator/nwisa_dec_tables.py` → `core/generated/nwisa_dec_tables.vh` | DONE |
| 2 | DLC 23 规则负向矩阵 + 覆盖闭合 | `core/tb/nwisa_dlc_spec.py`、`core/tb/nwisa_gen_dlc_matrix.py`、`core/tb/nwisa_dlc_matrix.jsonl`、`core/tb/nwisa_check_dlc_matrix.py`、`core/tb/nwisa_dlc_coverage.json` | DONE |
| 3 | Lane-A 风格 JSONL 比较 harness | `core/tb/nwisa_compare_schema.json`、`core/tb/nwisa_whitelist.json`、`core/tb/nwisa_golden_decode.py`、`core/tb/nwisa_golden_emit.py`、`core/tb/nwisa_compare.py`、`core/tb/nwisa_harness_README.md` | DONE |
| 4 | 语料适配（binary + expected decode 对，regen-check） | `core/tb/nwisa_gen_corpus.py` → `core/tb/nwisa_corpus/`（`cases/*.bin` + `*.expect.json` + `manifest.json`）+ `core/tb/nwisa_corpus.jsonl` | DONE |
| 5 | Golden 映射模型（§7/§6，含 round-2） | `core/tb/nwisa_uop_map_golden.py` | DONE |
| 6 | 本报告 | `core/rtl/P2D-D1-REPORT.md` | DONE |

写入范围核查：新增文件全部位于
`core/generator/nwisa_dec_tables.py`、`core/generated/nwisa_dec_tables.vh`、
`core/tb/nwisa_*`、`core/rtl/P2D-D1-REPORT.md` 内；未触碰冻结源。
`*.jsonl`（`nwisa_dlc_matrix.jsonl`、`nwisa_corpus.jsonl`）被仓库
`.gitignore` 忽略，需 orchestrator force-add。
（工作树中另见其他 lane 的并行改动，不属于 D1。）

---

## 2. 验证证据（精确命令 + exit 码）

所有命令在仓库根 `/home/yanlu/m68k-c910` 执行；日志/临时产物在
`/tmp/opencode/d1v/`（可复现）。

### 2.1 RTL 表确定性（交付物 1）

```bash
python3 core/generator/nwisa_dec_tables.py --check
# exit 0
# nwisa_dec_tables OK (nwisa-rtl-dec-tables-1)
# json_sha256=c9c8c4c39179dea22e2e4a84b7c24783d2b547b017c927694829f880c0243123
# file_sha256=ef0bd17dd044b67fa674daba1a873f68356c803d8582abf3327cb10730aac7e0
```

- 输入 JSON：`core/nwisa/dec/golden_decode_tables.json`
  SHA-256 = `c9c8c4c39179dea22e2e4a84b7c24783d2b547b017c927694829f880c0243123`
- 输出 include：`core/generated/nwisa_dec_tables.vh`
  SHA-256 = `ef0bd17dd044b67fa674daba1a873f68356c803d8582abf3327cb10730aac7e0`
  （274,186 bytes，6,978 行）
- 语法/语义冒烟（Verilog-2001，将 include 放在 module 内）：
  `iverilog -g2001 -I core/generated -o /tmp/opencode/d1v/tb_tables.vvp /tmp/opencode/d1v/tb_tables.v && vvp /tmp/opencode/d1v/tb_tables.vvp`
  → exit 0，输出 `fmt0 len=8 nO=1 slot0=1`、`fmt15 len=64 slots=15`、
  `B1 sent=1 B2 free=1`、`a6 0x98 cat=4 width=1`、`dlc=23,1 temp=16`。

```
NWDEC_D1_TABLES FINAL files=1 byte_mismatch=0 check_exit=0
```

### 2.2 DLC-01..23 矩阵（交付物 2）

```bash
python3 core/tb/nwisa_gen_dlc_matrix.py --check
# exit 0; nwisa_dlc_matrix OK cases=174
python3 core/tb/nwisa_check_dlc_matrix.py
# exit 0
NWDEC_D1_DLC_MATRIX FINAL rules=23 cases=174 subcovered=96 uncovered=0 errors=0
```

- 所有 reject/accept 期望由 `decoder.py` 对精确 `bundle_hex` 实算；生成器与
  校验器双重核对（校验器独立重跑 decoder.py）。无手写期望冲突。
- 多违规优先级向量：34 个 pair，覆盖 §4.7 各检查阶段顺序关系；期望
  `rule_id` 为 decoder.py 首次 raise，生成时逐条断言。
- DLC-05 class C：3 个 accept 正向向量（含 signed32-fit 值 5、full64
  `0x100000002`、`0xffffffffffffffff`），`accept_check` 强制 `cat=4`、
  `imm_w=2` 与完整 64-bit `imm`。
- DLC-15：仅编译期 `catalog_draft.validate_catalog()` 变异探针，
  `rtl_gate=false`，不计入 RTL reject。
- 覆盖计数 96 = 62 个基础子条件 + 34 个优先级 pair；0 uncovered。

### 2.3 比较 harness 与 golden 模型（交付物 3/5）

```bash
python3 core/tb/nwisa_uop_map_golden.py --selfcheck
# exit 0; nwisa_uop_map_golden OK LUOP_WIDTH=202 MACRO_WIDTH=49
python3 core/tb/nwisa_golden_decode.py --selfcheck
# exit 0; nwisa_golden_decode OK nop_fmt0 fmt=0 len=8
```

harness 自测（golden vs golden，全部语料 case，decode+map）：

```bash
python3 core/tb/nwisa_golden_emit.py \
  --input core/tb/nwisa_corpus.jsonl \
  --output /tmp/opencode/d1v/corpus_golden.jsonl          # exit 0, cases=368
python3 core/tb/nwisa_compare.py \
  --golden /tmp/opencode/d1v/corpus_golden.jsonl \
  --rtl /tmp/opencode/d1v/corpus_golden.jsonl \
  --report /tmp/opencode/d1v/compare_report.md
# exit 0; mismatches=0 schema_errors=0 whitelist_hits=0 dc_hits=0
NWDEC_D1_HARNESS FINAL cases=368 schema_errors=0
```

DLC 矩阵 decode-only 比对：

```bash
python3 core/tb/nwisa_golden_emit.py \
  --input core/tb/nwisa_dlc_matrix.jsonl \
  --output /tmp/opencode/d1v/dlc_golden.jsonl            # exit 0, cases=174
python3 core/tb/nwisa_compare.py \
  --golden /tmp/opencode/d1v/dlc_golden.jsonl \
  --rtl /tmp/opencode/d1v/dlc_golden.jsonl --stage decode \
  --report /tmp/opencode/d1v/compare_dlc_decode.md
# exit 0; fields=3112 mismatches=0 schema_errors=0
```

比较器负向自测（证明能检出差异/X，非门禁失败）：对一 accept case 改
`decode.len_bytes += 1` 并把 `map.uops[0].imm` 设为 `"x"` →
`nwisa_compare.py` 报 `mismatches=2`（value mismatch + unexpected X），
exit 1；加入一条 `D_dc` 临时白名单覆盖 `map.uops[*].imm` 后 `dc_hits=1`，
剩余 `len_bytes` mismatch 仍 exit 1。白名单默认文件保持为空。

### 2.4 语料 regen-check（交付物 4）

```bash
python3 core/tb/nwisa_gen_corpus.py --check
# exit 0
# corpus cases=368 bytes=14492 categories=feature:100,smoke:19,v2corpus_legal_sample:249
# records=276 kinds=checker_negative:243,encode_negative:9,parser_negative:6,unencodable_program:10,v2_sample_summary:8
# nwisa_corpus OK files=738 cases=368
```

---

## 3. DLC 23 规则覆盖表

`NWDEC_D1_DLC_MATRIX FINAL rules=23 cases=174 subcovered=96 uncovered=0 errors=0`

| Rule | reject 向量 | accept 向量 | compile 行 | 优先级向量 | 所需子条件覆盖 |
|---|---:|---:|---:|---:|---:|
| DLC-01 | 3 | 0 | 0 | 1 | 3/3 |
| DLC-02 | 4 | 0 | 0 | 2 | 3/3 |
| DLC-03 | 5 | 0 | 0 | 3 | 5/5 |
| DLC-04 | 6 | 0 | 0 | 3 | 5/5 |
| DLC-05 | 0 | 3 | 0 | 0 | 2/2 |
| DLC-06 | 5 | 0 | 0 | 3 | 5/5 |
| DLC-07 | 3 | 0 | 0 | 0 | 3/3 |
| DLC-08 | 5 | 0 | 0 | 0 | 1/1 |
| DLC-09 | 4 | 0 | 0 | 0 | 1/1 |
| DLC-10 | 2 | 0 | 0 | 0 | 2/2 |
| DLC-11 | 7 | 0 | 0 | 4 | 7/7 |
| DLC-12 | 7 | 0 | 0 | 1 | 6/6 |
| DLC-13 | 11 | 0 | 0 | 4 | 10/10 |
| DLC-14 | 5 | 0 | 0 | 1 | 5/5 |
| DLC-15 | 0 | 0 | 1 | 0 | 1/1 |
| DLC-16 | 4 | 0 | 0 | 1 | 3/3 |
| DLC-17 | 11 | 0 | 0 | 4 | 8/8 |
| DLC-18 | 4 | 0 | 0 | 2 | 4/4 |
| DLC-19 | 12 | 0 | 0 | 4 | 11/11 |
| DLC-20 | 3 | 0 | 0 | 0 | 3/3 |
| DLC-21 | 3 | 0 | 0 | 0 | 3/3 |
| DLC-22 | 3 | 0 | 0 | 1 | 3/3 |
| DLC-23 | 2 | 0 | 0 | 0 | 2/2 |
| **合计** | **109** | **3** | **1** | **34** | **96/96** |

（含正向控制 `class=P` 61 行；总计 174 行：reject 109、accept 64、compile 1。
子条件细目见 `core/tb/nwisa_dlc_coverage.json`。）

---

## 4. 语料统计（§9.4 适配）

- bundle 二进制+期望对：**368 cases**，共 **14,492 bytes**（736 个
  `.bin`/`.expect.json` + `manifest.json`；`nwisa_corpus.jsonl` 368 行）。
- 分类：`feature:100`、`smoke:19`、`v2corpus_legal_sample:249`。
- metadata 记录 276：
  - `parser_negative:6`（feature/negative，parser/syntax）
  - `v2corpus_negative checker` 200 + `negative checker` 43 = 243
    （`checker_negative`，全部 `rtl_gate=false`，按 §4.4/§9.4 不得当
    decoder DLC 向量）
  - `encode_negative:9`（encoder LLD `E_FORMAT_NO_FIT`/CLIFF 容量拒收，
    `rtl_gate=false`，非 decoder RTL DLC 向量）
  - `unencodable_program:10`（smoke 3 + feature 7，v1 容量超限）
  - `v2_sample_summary:8`（前 8 个 v2 程序：程序整体不能无拆分编码，仅
    单独可编码且无 label 的 bundle 被适配；其余记录在 summary）
- 全部 368 个 bin case 经 `decoder.py` 解出 accept；sha256 记录在 manifest。
- 注意：`v2corpus_legal_sample` 的 `pc` 为对被适配 bundle 依序合成的
  0x80000000 起始地址（原程序若有跳过 bundle，不保证等于原程序 PC）；
  decode 字段比较不依赖 PC 语义的可变部分。

---

## 5. D3/D4 接口概览

完整说明见 `core/tb/nwisa_harness_README.md`（中文）与
`core/tb/nwisa_compare_schema.json`（机器可读）。摘要：

### D3（解码核心）

1. include 表：`ct_nwisa_decode_core.v` 内 `` `include "nwisa_dec_tables.vh" ``
   （在 module 内一次；Verilog-2001 函数查找表 + 常量宏）。Section 3/4/5
   直接提供 opcode/schema/A6/D 表；Section 6 提供容量/sentinel/DLC id。
2. RTL 输出 JSONL：`{"case_id", "decode": {DBR 8 字段 + "cor":[...]}}`；
   COR 每项 `form, opcode, d_func, d_size, fault_slot, guard_vld,
   guard_pred, be, ord, opnd[3]{cat,idx,imm,imm_w}, aux_pq, aux_cout,
   aux_cin`。非法 bundle 输出 `illegal=1, real_op_count=0, cor=[]`。
3. 门禁入口：对 `core/tb/nwisa_corpus.jsonl`（或任意 bundle 向量 JSONL）
   运行 `nwisa_golden_emit.py` 得 golden；与 D3 RTL JSONL 用
   `nwisa_compare.py --stage decode` 比较，零 mismatch/零 schema error 为过。
   DLC 规则矩阵用 `nwisa_dlc_matrix.jsonl`；DLC-01 行按 `len_bytes=0` 特例
   帧处理（`bundle_hex` 为 4B header）。

### D4（映射/打包/发射）

1. golden 映射：`nwisa_uop_map_golden.py` 的 `map_bundle` /
   `map_illegal_bundle`，输出 `map.macro_t`（49-bit 字段）+ `map.uops`
   （202-bit logical uop 字段），逐 bundle `group_seq` 稠密 `0..N-1`、
   `first/last` 在首尾、`fault_slot` 继承父 op、`macro_ref=0`（单 bundle
   golden 默认）。D4 将 packet 流展平后按 bundle 对齐提供同名 `map` 对象。
2. 映射 golden 包含 round-2 全部语义：双立即数 `SCRATCH_INT` 物化前置
   `INT_ALU/ADD` piece、`st/stx` 立即数数据物化、AMO 固定 4 piece
   （load-old→ALU-new→store-new→MOV rd=old，COPY LAST）、谓词化
   `.d=B64+MERGE64` / `.w=B32+MERGE_W32`、`guard p0` 归一化、nop/非法占位
   默认值（OQ-12）、`macro_t.commit_kind=GROUP`、serial 位默认策略、
   `control_flow_kind` 推导。
3. 位打包/偏移自检：`pack_luop`/`pack_macro` 与 `--selfcheck` 断言 §6.4
   202-bit / §6.3 49-bit 偏移；U0 落地后以其 post-v0.3 `uisa_defs` 对齐。
4. 门禁入口：`nwisa_compare.py --stage map|all`；`isa_meta_ref` 默认严格比较
   golden 值 1（有效域 1..255，运行时由 Pass4 分配，见 gap G4）。

---

## 6. Gap / Question 登记（未擅自改契约；请 oracle/D0/D3/D4 确认）

| ID | 位置 | 事实/歧义 | D1 采纳（已写入 golden 并文档化） | 影响/建议 |
|---|---|---|---|---|
| G1 | §4.8 COR `opnd.imm_w` | 定义 `0=none,1=32b,2=64b`，但未显式说明 SIMM（signed6 / D unsigned3）的 `imm_w` | SIMM 与 LITREF width=0 → `imm_w=1`；LITREF width=1 → `2`；非立即数 → `0` | 影响 D3 COR 字段期望；请 D3/D0 确认一致 |
| G2 | §4.8 COR `opnd.idx` | `idx[5:0]` 对 GPR/TEMP/PRED 明确；对 SIMM/LITREF（已解析进 `imm`）未说明是否保留字面量 index | 立即数/字面量 `idx=0`（literal 原始 index/字节留在 isa_meta sidecar） | 如 D3 希望保留 LITREF index，请统一后更新 golden emitter；当前仅解码字段比较 |
| G3 | §4.8 COR `guard_vld` | guard-variant 且 aux `guard_predicate=p0` 时 `guard_vld` 是否仍为 1 未逐字说明 | `guard_vld=1, guard_pred=0`（按 opcode 变体）；D4 按 §7.1.5 归一化 `PREDICATED=0/pred_src.vld=0` | D3 COR 与 D4 解码判别需一致 |
| G4 | §6.11 / §9.6 `isa_meta_ref` | golden 映射模型需给值；运行时为 Pass4 分配（有效 1..255，0 无效） | golden 默认 `1`；比较器默认严格比较，动态分配需 oracle 批准后在白名单加 `D_dc` template（`nwisa_whitelist.json` 现为空） | 集成 shadow 阶段协调 Pass4/白名单；不阻塞独立 harness |
| G5 | §9.3 DLC-15 行格式 | schema 字段 `expect` 仅列 `reject/accept`，但 DLC-15 明确为编译期 / 不进 RTL reject | 矩阵新增 `expect:"compile"`, `expected_exception_class:"COMPILE"`, `rtl_gate:false`, `bundle_hex:null` | 校验器按此处理；若下游工具只认 reject/accept 需 filter `rtl_gate` |
| G6 | §2.6 / §9.3 DLC-01 输入 | DLC-01 为 len=0 特例帧，`bundle_hex` 仍需 header 字节 | 矩阵 DLC-01 行 `len_bytes=0`、`bundle_hex`=4B header；golden decode `len_bytes=0, fmt=raw` | D2/D3 harness 按特例帧驱动，勿按 fmt 表定长度要求字节数 |
| G7 | §7 映射 fine print | D-half COR opnd 次序：§4.8 写 `[dst,src1,src2]/not[dst,src]`，§7.14 命名 B=src0、C=src1 | golden COR 采用 spec 顺序 `[dst, B, C]`（not `[dst,B]`），与 decoder IR/§7.14 对齐 | 若 D3 COR 采用不同命名，请统一比较字段语义 |
| G8 | §9.4 v2corpus 适配粒度 | v2corpus 200 legal 程序整体均多不可无拆分编码 | 适配前 8 程序中单独可编码且无 label 的 bundle（249 个）；未适配/不可编码记录到 `v2_sample_summary`；PC 顺序合成 | 如需全量 200 程序样本或不同子集，修改 `V2_SAMPLE_PROGRAMS` 重生成并 --check |
| G9 | 生成 include 的 Verilog 作用域 | Verilog-2001 无 package；本 include 提供模块作用域查找函数 | 约定在 D3 解码 module 内 `include` 一次 | 若 D3 多模块复用，需在共享子模块/同一 module 内包含；不改变表内容 |
| G10 | §7.1.2 SCRATCH 分配顺序 | 仅要求 bundle-local 唯一稠密 idx（建议按定义顺序） | golden 按 piece 产生/program 顺序分配 `0..N_scratch-1`（AMO 先 k_old 后 k_new；物化在消费者前） | 若 D4 选择不同编号但语义等价，需要在 oracle 批准下加映射白名单；当前严格比较 |

---

## 7. 跳过/未执行项（如实说明）

- 未执行 RTL 仿真（D1 无 RTL；D3/D4 RTL 尚未存在于本 lane）。harness 自测
  使用 golden-vs-golden 与负向变异验证比较器；真实 RTL JSONL 由 D3/D4 产生。
- 未执行 `ci/baseline`、`ci/floor`、shadow/parallel/switch（D1 不改 vendor/
  RTL；按 §10.1 D1 验证归属为表/矩阵/harness/语料确定性）。
- 未 commit（用户/约束要求）；`.jsonl` 产物按 `.gitignore` 需 orchestrator
  force-add。
