# NWISA Decoder D1 验证基础设施接口说明

本文件面向 D2/D3/D4，说明 `core/generator/nwisa_dec_tables.py`、
`core/generated/nwisa_dec_tables.vh`、`core/tb/nwisa_*` 的接口与运行入口。
契约依据：`core/rtl/NWISA-DECODER-CONTRACT.md` §4/§6/§7/§9/§10.1
（冻结提交 `4bdc62d` / tag `nwisa-decoder-contract-frozen`）。

---

## 1. RTL 解码表 include（D3 使用）

生成器：`core/generator/nwisa_dec_tables.py`

- 输入（只读）：`core/nwisa/dec/golden_decode_tables.json`
- 输出：`core/generated/nwisa_dec_tables.vh`（Verilog-2001，纯 `case` 查找
  函数 + `` `define``；无 SystemVerilog 数组/结构体/自动函数）
- 确定性：固定排序、无时间戳/路径/随机；`--check` 重生成并逐字节比对，
  exit 0=一致、1=漂移/缺失。

用法：在 D3 解码模块**内部**包含一次（查找函数定义在模块作用域内）：

```verilog
module ct_nwisa_decode_core (...);
    `include "nwisa_dec_tables.vh"
    ...
endmodule
```

表组织（按 `.vh` 内 Section 注释）：

| Section | 内容 | 函数/常量 |
|---|---|---|
| 0 | 布局宏 | `NWISA_HDR_*` / `NWISA_OWORD_*` / `NWISA_DHALF_*`，`NWISA_HEADER_W`/`NWISA_SLOT_W`，H0/H1 选择宏 |
| 1 | 符号 id | `NWISA_CAT_*`（0=GPR 1=TEMP 2=PRED 3=SIMM 4=LITREF 5=FPR）、`NWISA_ROLE_*`、`NWISA_SIZE_*`、`NWISA_COND_*`（契约 §6.8）、`NWISA_RANGE_*`、`NWISA_MN_*`、`NWISA_FAM_*`、`NWISA_DFUNC_*`、`NWISA_AUX_*`、`NWISA_SLOT_*` |
| 2 | 16 格式目录 | `nwisa_fmt_valid/payload_slots/nO/nD/nX/nL/len_bytes/bundle_bits/max_ops/aux_bytes_capacity/literal_words_capacity(fmt)`、`nwisa_fmt_slot_code(fmt,slot)`（0=invalid,1=O,2=D,3=X,4=L）、`nwisa_slot_bit_lo(slot)`（=32+32*slot） |
| 3 | 256 opcode 表 | `nwisa_op_range/is_alloc/is_real/is_sentinel/is_free/mnemonic_id/family_id/size_id/cond_id/aux_bytes/operand_bytes/aux_count(opcode)`；`nwisa_op_aux_field_id(opcode, aux_index)`；`nwisa_op_schema_role/allowed(opcode,pos)`（allowed 为 6-bit 类别位掩码，bit=类别 code：bit0 GPR…bit5 FPR；pos=0..2 对应 opA/opB/opC schema 位置） |
| 4 | 256 A6 字节表 | `nwisa_a6_cat/index/lit_width/simm_raw/simm_value(byte)`；cat code 同 `NWISA_CAT_*`；LITREF `lit_width=0→32b / 1→64b`；SIMM 为 6-bit 补码 |
| 5 | D 半字节表 | `nwisa_d_kind(d_opcode)`（0=function 1=sentinel 2=reserved）、`nwisa_d_func_valid`、`nwisa_d_mnemonic_id` |
| 6 | aux 元数据 + DLC 常量 | `nwisa_aux_bits/byte_width(aux_id)`；容量宏 `NWISA_MAX_*`/`NWISA_TEMP_WINDOW`；sentinel `NWISA_O_SENTINEL_OPCODE`/`NWISA_D_SENTINEL_OPCODE`；D imm 域；`NWISA_DLC_01..23` 与 `NWISA_DLC_xx_CLASS`（0=F,1=C） |

注意：`nwisa_op_schema_allowed`/`role` 的输入 pos 是 O 字节 position
（0=opA,1=opB,2=opC），与 golden JSON `o_operand_schema` 顺序一致；
`o_operand_schema` 中 `None` 位置 role=0、allowed=0（DLC-06 要求字节为 0）。

---

## 2. DLC-01..23 负向矩阵（§9.3）

文件：

- 生成器：`core/tb/nwisa_gen_dlc_matrix.py`
- 规格/覆盖元数据：`core/tb/nwisa_dlc_spec.py`
- 矩阵（JSONL）：`core/tb/nwisa_dlc_matrix.jsonl`
- 校验器：`core/tb/nwisa_check_dlc_matrix.py`
- 覆盖统计（校验器生成）：`core/tb/nwisa_dlc_coverage.json`

生成命令（`--check` 为字节确定重生成比对）：

```bash
python3 core/tb/nwisa_gen_dlc_matrix.py
python3 core/tb/nwisa_gen_dlc_matrix.py --check
python3 core/tb/nwisa_check_dlc_matrix.py
```

每行字段（§9.3 + D1 扩展）：

```json
{"case_id":"DLC-11.overflow_one_over.01",
 "rule_id":"DLC-11","class":"F","expect":"reject",
 "expected_rule_id":"DLC-11","expected_exception_class":"ILLEGAL",
 "bundle_hex":"...","pc":"0x80000000","len_bytes":32,"fmt":7,
 "tags":["aux","boundary","fmt7","x_syllable"],
 "golden_note":"decoder.py decode_bundle raises DLC-11",
 "source":"core/tb/nwisa_gen_dlc_matrix.py",
 "subcondition":"overflow_one_over","rtl_gate":true}
```

- `rule_id=null` 的行为正向控制向量（`class="P"`, `expect="accept"`）。
- `DLC-05` 为 `class="C"`, `expect="accept"`，含 `accept_check`
  (`cat=4, imm_w=2, imm=...`)，校验器会重算确认 64-bit 值完整。
- `DLC-15` 为编译期用例：`expect="compile"`,
  `expected_exception_class="COMPILE"`, `rtl_gate=false`,
  `bundle_hex=null`，不进入 RTL reject 计数；校验器执行
  `catalog_draft.validate_catalog()` 变异探针。
- 多违规优先级行：`case_id=<winner>.priority_over_<loser>.01`，
  `tags` 含 `priority` 与 `over:<loser>`，`subcondition=priority_<W>_over_<L>`，
  期望 `expected_rule_id` 由 `decoder.py` 实际首次 raise 计算并断言。
- **所有** reject/accept 行的期望均由 `decoder.py` 对精确 `bundle_hex`
  实算；生成器与校验器双重核对。DLC-01 行 `len_bytes=0` 且 `bundle_hex`
  为 4 字节 header 特例帧。
- 校验器输出固定 FINAL 行：

```
NWDEC_D1_DLC_MATRIX FINAL rules=23 cases=<n> subcovered=<n> uncovered=<n> errors=<n>
```

D3 运行门建议：读取矩阵中 `rtl_gate=true` 行，把 `bundle_hex`（DLC-01 按
len=0 特例帧）送 D3 RTL harness；观测 `illegal`/`dlc_rule` 数值与
`expected_rule_id` 映射（`DLC-NN`→NN，0=无）精确相等；accept 行要求
`illegal=0`。禁止只比较“是否非法”。

---

## 3. Lane-A 风格 JSONL 比较 harness（§9.1）

组件：

| 文件 | 作用 |
|---|---|
| `core/tb/nwisa_compare_schema.json` | 机器可读字段 schema（DBR/COR 字段、opnd、macro_t/uop 字段、X 策略、白名单类别） |
| `core/tb/nwisa_whitelist.json` | 机器可读白名单；**初始为空**（契约 §9.1/§9.6 无开放豁免）；支持 `A_representation`/`B_golden_accept`/`C_none`(禁用)/`D_dc` |
| `core/tb/nwisa_golden_decode.py` | golden DBR/COR 生成（decoder.py 权威合法性 + 字节重建 COR） |
| `core/tb/nwisa_uop_map_golden.py` | golden 映射模型（§7/§6，含 round-2；见 §5） |
| `core/tb/nwisa_golden_emit.py` | 输入向量 JSONL（矩阵/语料/manifest）→ golden JSONL（decode+map） |
| `core/tb/nwisa_compare.py` | golden JSONL vs RTL JSONL 字段级精确比较器 |

### 3.1 向量输入与 golden 输出

`nwisa_golden_emit.py --input <vector.jsonl> --output <golden.jsonl>`：

输入行最少需 `case_id` + `bundle_hex`（可选 `pc` 默认 `"0x80000000"`、
`len_bytes`；若给 `expect`/`expected_rule_id` 会与 decoder.py 实算交叉校验）。
`bundle_hex=null` / `expect="compile"` 视为编译期行（decode/map=null）。

输出 golden 行：

```json
{"case_id":"...","pc":"0x80000000","bundle_hex":"...","len_bytes":12,
 "fmt":1,"expect":"accept","expected_rule_id":null,
 "expected_exception_class":"NONE",
 "decode":{"bundle_pc":2147483648,"len_bytes":12,"fmt":1,"illegal":0,
           "dlc_rule":0,"fetch_exc_vld":0,"fetch_exc_class":0,
           "real_op_count":1,
           "cor":[{"form":0,"opcode":1,"d_func":0,"d_size":0,
                   "fault_slot":0,"guard_vld":0,"guard_pred":0,"be":0,
                   "ord":0,"opnd":[{"cat":0,"idx":1,"imm":0,"imm_w":0}, ...],
                   "aux_pq":0,"aux_cout":0,"aux_cin":0}]},
 "map":{"macro_t":{"pc_off":0,"inst_len":12,"exception_class":0,
                   "exception_valid":0,"serial_before":0,"serial_after":0,
                   "privileged":0,"assist":0,"restartable":0,
                   "commit_kind":1,"control_flow_kind":0,"isa_meta_ref":1},
        "uops":[{"op_class":0,"function_id":0,"ext_func":16, ...}]}}
```

### 3.2 D3 RTL 输出接口

D3 harness 每 case 输出一行 JSONL（顺序不限，按 `case_id` 对齐）：

```json
{"case_id":"...",
 "decode":{"bundle_pc":..., "len_bytes":..., "fmt":..., "illegal":...,
           "dlc_rule":..., "fetch_exc_vld":..., "fetch_exc_class":...,
           "real_op_count":...,
           "cor":[{"form":...,"opcode":...,"d_func":...,"d_size":...,
                   "fault_slot":...,"guard_vld":...,"guard_pred":...,
                   "be":...,"ord":...,
                   "opnd":[{"cat":...,"idx":...,"imm":...,"imm_w":...}, x3],
                   "aux_pq":...,"aux_cout":...,"aux_cin":...}]}}
```

`decode` 内字段集合必须与 schema 一致（未知字段/缺字段计 `schema_errors`；
`_` 开头键可忽略）。非法 bundle 必须 `illegal=1, real_op_count=0, cor=[]`。
值编码：整数或十进制/`0x` 字符串；4-state 未知写字符串 `"x"`（金标准永不
为 x；在比较字段上出现 x 且无 `D_dc` 白名单即 mismatch）。

### 3.3 D4 RTL 输出接口

D4 对其映射/发射结果按 bundle 输出（把 packet 流按 program order 展平后
归入对应 bundle；同一 bundle 的 uop 依 `group_seq` 排序）：

```json
{"case_id":"...",
 "map":{"macro_t":{...49-bit macro_t 字段...},
        "uops":[{...202-bit logical uop 字段...}, ...]}}
```

`macro_t` 字段：`pc_off, inst_len, exception_class, exception_valid,
serial_before, serial_after, privileged, assist, restartable, commit_kind,
control_flow_kind, isa_meta_ref`。
`uops` 字段：`op_class, function_id, ext_func, src0/1/2_{class,idx,vld},
dst_{class,idx,vld}, pred_src/dst_{class,idx,vld}, operand_size,
result_mode, imm, imm_kind, pc_src, macro_ref, group_seq, first, last,
attributes, fault_slot`（NWISA profile 202-bit，偏移见 §6.4）。
逐 bundle 的 `group_seq` 期望为稠密 `0..N-1`、`first/last` 在 bundle 首尾、
`macro_ref=0`（golden 单 bundle 默认；运行时 packet 作用域由 D4 自测）。

### 3.4 比较器命令行与退出码

```bash
python3 core/tb/nwisa_golden_emit.py --input core/tb/nwisa_corpus.jsonl \
    --output /tmp/golden.jsonl
python3 core/tb/nwisa_compare.py --golden /tmp/golden.jsonl \
    --rtl /tmp/rtl.jsonl --stage all \
    --mismatch-out /tmp/mism.jsonl --report /tmp/compare_report.md
```

- `--stage decode|map|all`：D3 用 `decode`；D4 用 `map` 或 `all`。
- 容差：**无**（整数精确相等）。比较器打印并写入报告：
  `NWDEC_D1_HARNESS FINAL cases=<n> schema_errors=<n>`。
- 退出码：0 当且仅当 `mismatches==0 && schema_errors==0`；否则 1。
- 4-state/白名单模板：见 `nwisa_compare_schema.json` 的
  `whitelist_classes`/`dc_templates` 与 `nwisa_whitelist.json`。entry 结构：
  `{"class":"D_dc","stage":"map","field":"map.macro_t.isa_meta_ref",
  "cases":"*","note":"..."}`（`field` 支持 `*` 通配；`cases` 为 `"*"` 或
  case_id 列表/通配）。`isa_meta_ref` 由 Pass4 分配、golden 模型默认值 1；
  集成时如动态分配需 oracle 批准后显式加入白名单/模板，默认严格比较。
  `class="C_none"` 永远不生效。

---

## 4. 语料适配（§9.4）

生成器：`core/tb/nwisa_gen_corpus.py`；产物：

- `core/tb/nwisa_corpus/cases/<case_id>.bin`：原始 bundle 字节（小端内存序）
- `core/tb/nwisa_corpus/cases/<case_id>.expect.json`：golden decode 期望
  （DBR+COR，含 `pc`/`len_bytes`/`fmt`）
- `core/tb/nwisa_corpus/manifest.json`：统计 + 每 case 的 sha256/来源 +
  不可编码/负向分类记录
- `core/tb/nwisa_corpus.jsonl`：JSONL 索引（可直接作为
  `nwisa_golden_emit.py --input` 输入；`*.jsonl` 按仓库 gitignore 由
  orchestrator force-add）

```bash
python3 core/tb/nwisa_gen_corpus.py          # 写/刷新
python3 core/tb/nwisa_gen_corpus.py --check  # 重生成逐字节比对（exit 0/1）
```

适配清单与分类：

| 类别 | 来源 | 处理 |
|---|---|---|
| `smoke` | `tests/smoke/*` (13) | 可编码程序逐 bundle 生成 `.bin`+期望；s03/s04/s05 容量拒收记录为 `unencodable_program` |
| `feature` | `tests/feature/cases/*` (45) | 可编码逐 bundle 生成；7 个已知容量拒收记录 |
| `feature_negative` | `tests/feature/negative/*` (6) | parser/syntax 负向，仅 metadata，`rtl_gate=false` |
| `v2corpus_legal_sample` | `tests/v2corpus/legal` 前 8 程序 | 逐 bundle 尝试编码；仅无 label 且可单独编码的 bundle 生成二进制+期望；其余计入 sample_summary |
| `v2corpus_negative` | `tests/v2corpus/negative/*` (200) | checker/software 层负向，metadata，`rtl_gate=false`（不得当 decoder DLC） |
| `negative` | `tests/negative/*` (43) | checker 层负向，metadata 对照，`rtl_gate=false` |
| `encode_negative` | `tests/encode_negative/*` (9) | encoder LLD 容量/CLIFF 拒收，metadata（`E_FORMAT_NO_FIT`/reason/violations）；**不是** decoder RTL DLC 向量 |

D3/D4 入口：用 `nwisa_corpus.jsonl` 生成 golden，再与 RTL 输出比较；或直接
读取 `.bin` + `.expect.json`。负向 metadata 不进入 RTL reject 门（契约
§4.4/§9.4）。

---

## 5. Golden 映射模型（§7/§6）

`core/tb/nwisa_uop_map_golden.py`（纯 Python stdlib，独立可导入）：

- 常量：NWISA v0.3 profile 数值（`REG_CLASS.SCRATCH_INT=9`、
  `RESULT_MODE.MERGE64=8`/`MERGE_W32=9`、新 FN、COND 6..9、
  attributes[15:0]、fault_slot、IMM_W=64）。
- API：
  - `map_bundle(bundle_ir, bundle_len, bundle_pc, fmt, isa_meta_ref=1,
    macro_ref=0)` → `{macro_t, uops, n_pieces, n_scratch, ...}`
  - `map_illegal_bundle(bundle_len, fmt, dlc_rule, ...)` / fetch-exc 占位
  - `pack_luop(u)`（202-bit）/ `pack_macro(m)`（49-bit）
  - `layout` / `selfcheck()` 断言 §6.3/§6.4 偏移与宽度。
- 实现要点：
  - 单/双立即数：0→NONE；1→`imm` INLINE + 源位置 vld=0；2→前者入 `imm`，
    后者物化到 `SCRATCH_INT k`（前置 `INT_ALU/ADD` piece，字段按 §7.1.2）。
  - `st/stx` 的 `rt` 立即数/literal 物化到 `SCRATCH_INT`，`ST` 用
    `src2=SCRATCH`；`st` 的 `imm`=offset，`stx` 的 `imm=0/NONE`+INDEXED。
  - AMO 固定 4 piece：load-old(`LD_AMO`) → ALU-new → store-new(`ST_AMO`) →
    MOV rd=old(COPY LAST)；`SCRATCH_INT` k_old/k_new 按 bundle 内定义顺序
    分配；aq/rl 属性复制全部 piece；`.w` 各 piece W32 规则按契约。
  - 谓词化 ALU：`.d`→`B64+MERGE64`，`.w`→`B32+MERGE_W32`；guard p0 归一化
    为无 guard。
  - `nop` 与非法/取指占位默认值按 OQ-12/§4.5。
  - `macro_t`：`commit_kind=GROUP(1)`；含 fence/ifence/syscall/ebreak 时
    `serial_before/after=1`；`control_flow_kind` 按 CF/trap 推导；
    `isa_meta_ref` 默认 1（有效域 1..255，运行时由 Pass4 分配）。
- 自检：`python3 core/tb/nwisa_uop_map_golden.py --selfcheck`。

---

## 6. 快速验证命令一览

```bash
python3 core/generator/nwisa_dec_tables.py --check
python3 core/tb/nwisa_gen_dlc_matrix.py --check
python3 core/tb/nwisa_check_dlc_matrix.py
python3 core/tb/nwisa_uop_map_golden.py --selfcheck
python3 core/tb/nwisa_golden_decode.py --selfcheck
python3 core/tb/nwisa_gen_corpus.py --check
# golden 自比较（harness 自测）：
python3 core/tb/nwisa_golden_emit.py --input core/tb/nwisa_corpus.jsonl \
    --output /tmp/nwisa_golden.jsonl
python3 core/tb/nwisa_compare.py --golden /tmp/nwisa_golden.jsonl \
    --rtl /tmp/nwisa_golden.jsonl --stage all
```
