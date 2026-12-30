# Pass 2d lane 2d-A 过程与冻结就绪证据（2026-12-30）

状态：**契约冻结候选就绪（READY-WITH-NOTES）**。本文件记录 2d-A（VIQ transport
canonical encoding lane）的过程、逐行枚举证据、对 oracle 裁决的解释决策（均标注供
orchestrator 复审）、以及 STOP 项检查。契约本体见
`core/rtl/INTEGRATION5-CONTRACT.md`；约束性输入为
`doc/arch/recon/viq-transport-adjudication.md`（v1.0）、
`doc/arch/recon/viq-transport-recon.md`、
`doc/arch/recon/viq-gen-feasibility.md`。本 lane 未提交任何 commit。

## 1. 交付物路径

| 交付 | 路径 | 说明 |
|---|---|---|
| D1 契约 | `core/rtl/INTEGRATION5-CONTRACT.md` | 冻结候选 v1.0；§2.3 为 live FP 90 行逐行编码表 |
| D2 `uisa_spec` 加法 | `core/generator/uisa_spec.py` | 新增 34 个 FP `FN` 条目（0x58–0x6F/0x71–0x7A）、`FP_EXT_FUNC_BITS`、`FP_FMT_TO_OPERAND_SIZE`、`FP_OPERAND_SIZE_TO_SCALAR_SIZE`；未改 LUOP/P2BX/P2CX 任何布局/位段 |
| D2 新 adapter/mapper 草案 | `core/generator/uisa_fp_adapter.py` | canonical 编码模型（替代 UNSUPPORTED stub 的 Python 草案）+ per-pipe mapper 表（canonical↔legacy 8 路输出）+ `--selfcheck`（解析两 decoder RTL 与 adapter 合法性表做全量对照） |
| D2 golden 表接入 | `core/generator/golden_rv64.py` | 仅加法：导入 `uisa_fp_adapter.fp_golden_canonical` 为 `fp_golden_canonical_row`；既有 `_make_fp` stub 行为不变（见 §3-7） |
| D3 证据/笔记 | `core/rtl/P2D-A-NOTES.md` | 本文件 |

未触碰：vendored RTL、`vendor_surgery.py` 逻辑、测试文件、`core/generated/uisa_defs.v`、
`ct_idu_uop_rv64.v`、`ct_idu_uop_p*map.v`（写入范围约束）。

## 2. 过程

1. 按顺序读 binding oracle 裁决（Q1–Q12）、recon、`INTEGRATION4-CONTRACT.md` 模板、
   `uisa_spec.py`/`uop-spec.md`、`vendor_surgery.py` p2b/p2c 编码规则实现形态、
   `viq-gen-feasibility.md`、floor `ISA_FP`（`smart_run/tests/cases/ISA/ISA_FP/`
   `ct_fpu_smoke.s`，180 条 half/full FP）。
2. **逐行读 pipe6/pipe7 decoder RTL 的标量 FP 解码块**：
   - 非 FMA：`pipe6_decd.v:495-839`（casez 键 `{op[31:25],op[21:20],op[13:12]}`）、
     `pipe7_decd.v:503-897`；FMA：`pipe6_decd.v:845-918`/`pipe7_decd.v:904-977`
     （casez 键 `{op[26:25],op[3:2]}`）。
   - 确认 `decd_vec_inst=1'b0`（`pipe6_decd.v:478`/`pipe7_decd.v:485`），vector
     casez（`pipe6_decd.v:1096+`）全部死逻辑，不纳入枚举。
   - 确认标量输出：`eu_sel={7'b0,decd_fpu_eu_sel[4:0]}`、`func=en 20-bit`、
     `ready_stage` 常量；`imm0=op[14:12]`（`:98`）、`vimm=op[19:15]`（`:490`）、
     `scalar_size` 由 `op[26:25]` 一热派生（`:103-108`）。
3. **程序化解析两 decoder RTL**（临时脚本 `/tmp/opencode/parse_decd.py`、
   `map_rows.py`；最终逻辑固化在 `uisa_fp_adapter.py --selfcheck`）：
   - 解析 `parameter X = 20'b...` 常量表与所有**非注释** casez 子句及逐行行号；
   - 将每条子句按解码键语义归类为 `(function_id, operand_size)`；
   - 验证同一 pipe 内 `(fn, opsz)` 唯一对应一组 `(eu,func,rs)`；共享行跨 pipe
     output 完全一致（diff=0）。
4. **解析 adapter 合法性模式表**（`ct_idu_uop_rv64.v:146-252` `fp0_legal`/`fp1_legal`），
   对每个合法 pattern 构造代表 opcode 调 `fp_canonical_payload_fields()`，验证 90 个
   合法模式与 90 个 union live decoder 行**双射**（`78 非 FMA + 12 FMA`）。
5. 设计 ISA-neutral canonical 编码：34 个语义操作、`function_id` 全局无碰撞值块、
   `operand_size` 格式、`ext_func[8:0]` raw 侧带；逐行填入契约 §2.3 表（含 RTL 行号）。
6. 编写 `uisa_fp_adapter.py`（canonical decoder + mapper 表 + self-check），跑通并
   记录证据；仅加法更新 `uisa_spec.py` 与 `golden_rv64.py` 导入钩子。
7. 验证：`uisa_fp_adapter.py --selfcheck` PASS；`golden_rv64.py --selftest` 205 PASS；
   `vendor_surgery.py --check --queue all` rc=0；`uisa_gen.py --check` 预期 DRIFT（§4）。

## 3. 对 oracle 裁决的解释决策（**全部标注，供 orchestrator/oracle 复审**）

1. **`live FP 行` 定义 = decoder RTL 非注释标量 casez 行（per pipe）**。未注释但经 ID
   路由不到 VIQ 的 `fmv.{h,w,d}.x` 行（pipe6 仅 `fmv.h.x` L820 活跃；pipe7
   `fmv.h.x/w.x/d.x` L793/613/763 活跃；ID 实际路由 ALU：`id_decd.v:1807,1963,2116`，
   Q10 属 2b）仍纳入 canonical 表与 decoder 面映射（否则 decoder 面穷举会出现非注释
   行的合法行 mismatch）。实际 VIQ 活流不执行 `fmv.f.x`。**请复审确认**：若 oracle 认为
   Q10 要求 `fmv.f.x` 完全留在 2d canonical 表之外（保持 Pass1 stub），则需把这 3 个
   行转入 dead scalar 接受分歧表并同步调整 §2.3 表；当前按“decoder 行全集 + decoder 面
   零失配”解释。
2. **p0/p1 消费者 `fmv` 判别式冲突（§2.6，需复审文本确认）**。oracle Q3 规定
   `operand_size` 对所有 live FP 行携带格式（B16/B32/B64）。既有 `p0map.v:348-375`/
   `p1map.v:332-358` 的 fmv 分支只判 `oc==FP && opsz∈{B16,B32,B64}`，因此 fadd.s 等
   新 FP 行会误命中 fmv。拟冻结修正：post-freeze 加 `fn==UISA_FN_FMV_F_X` 门（保持
   `fmv.*.x` 既有输出、其余 FP 恢复 type_viol+安全零；p3/p4 `LD_FP/ST_FP` 不变），并
   重跑 p2b/p2c mapper 穷举证明。**非 STOP**（可实现、无宽度/布局变更），但需 oracle
   复审并在 B2/GEN 回归前闭合。
3. **per-pipe mapper 合法集 = 本 pipe live 行子集**（非共享全集）。同一 canonical
   `(fn,opsz)` 在某 pipe 是 dead 行（如 fcvt 在 pipe6、fdiv/fsqrt 在 pipe7、fmv.f.x
   B32/B64 在 pipe6）则该 pipe mapper 输出 `type_viol=1`+安全零，进入逐行接受分歧表；
   live 行零 mismatch。依据 oracle Q3 “mapper 只承认冻结的 live 标量 FP 行；按行可附加
   格式/上下文约束；其它 → type_viol+安全零”。
4. **`result_mode` 对所有 FP 行 = `NONE`**。oracle Q3 仅允许 fcvt 需要时分配
   result_mode；本 lane 将 fcvt 变体（w/wu/l/lu、FP→int/int→FP、FP↔FP 六对）全部编码为
   独立 `function_id`（8-bit 子命名空间充足），因此不需要 result_mode 例外。
5. **`function_id` 值块选择**：oracle 允许跨 class 数值重叠（由 op_class 消歧），且禁止
   把 T-Head `func/eu_sel` 常量当身份。本 lane 选用 0x58–0x6F/0x71–0x7A（34 值），
   经核验与**全部既有 `FN` 值全局无碰撞**，且避开 T-Head eu 一热值 (1/2/4/8/16) 与
   20-bit func 常量。语义命名独立于 T-Head 微码。
6. **pipe6/7 decoder 内 dead scalar 行**：pipe6 注释掉的 FCVT/pseudo 行、pipe7 注释掉
   的 fdiv/fsqrt 行、以及某 pipe 缺失格式（FMV_F_X B32/B64 于 pipe6）均按 §2.5
   `P2DDIV` 逐行登记；B2 穷举对全 OP-FP/FMA 域仍覆盖这些编码以生成分歧表。ID splitter
   伪重写后形态（`id_split_short.v:656-733`）以 post-split opcode 的 raw ext_func 承载，
   解码行选键不变；split fcvt type1 pipe7 片 `op[19:15]=00001` 作为 raw vimm 透传
   （已写入 §6.1）。
7. **golden `_make_fp` 保持 Pass 1 stub 行为，仅加法接入表**。写入范围约束只允许
   “golden-table additions”，且当前 2d-A 不改 `ct_idu_uop_rv64.v`；若单改 golden 语义
   会造成 adapter-vs-golden（lanea）失配。故 2d-A 交付表访问器
   `fp_golden_canonical_row`（已在 `golden_rv64.py` 导入，行为中性）与 `uisa_fp_adapter.py`
   的 per-row golden 视图；`_make_fp` 表驱动切换 + selftest 期望更新 + lanea FP 期望
   更新留待 post-freeze B lane。**请复审确认该职责任务切分**（oracle 裁决 §5.3 原列
   2d-A 更新 golden；本 prompt 写入约束收窄为表加法）。
8. **`uisa_gen --check` 预期 DRIFT**：新增 34 个 `FN` 必然生成新 `UISA_FN_*` 宏，但
   写入范围禁止改 `core/generated/uisa_defs.v`。post-freeze GEN/B1 首件必须重生成并令
   `uisa_gen --check` match；无任何布局/宽度宏变化（`UISA_P2B_WIDTH=84`、
   `UISA_LUOP_WIDTH=162`）。本 lane 只要求并已保持 `vendor_surgery.py --check` 为 0。
9. **read-set/扰动语义**：mapper 合法谓词只读 `op_class`/`function_id`/`operand_size`
   与 `ext_func[8:0]`；`ext_func[15:9]`、`result_mode`、`imm`、`imm_kind`、`pc_src`、
   `attributes` 非读取位（扰动 mapper 输出不变）；ext raw 翻转必变 8 路输出。`vsew[1:0]`
   作为冻结活输入接受，标量 FP 输出与其无关（穷举 ×4 证明）。
10. **穷举因式分解为建议值，B2 冻结精确表**（§6.1）。标量 FP 解码空间小且有限：
   OP-FP 17-bit（11-bit 行 + `op[14]` + 5-bit `rs1`）⇒ 131,072 类/pipe；
   含 rs2 高位/上下文边界与 FMA 后建议约 1.74M 必需比对向量（×vsew4 已含），完整
   2^20 raw 闭包 4.19M/pipe；**可行全穷举、无需抽样**，与 2c 0.49M 同量级偏大但可执行。
11. **Q8 观测计数器**：冻结必需两个（`q9_trig_cnt`: `cnt==7 && create0_en && create1_en`
   （flush 排除）；`q9_conflict_cnt`: 同拍 `create0_in & create1_in != 0`），建议附
   `q9_cnt9_cnt`（`cnt==9`）并可按 pop 分层；不改功能、不加门控、不硬 fail。
12. **`fmv.f.x` decoder 行与 Q10 行为保持**：`fmv.*.x` 实际流水线执行仍 2b pipe0 ALU/
   MTVR；P2DX 表覆盖其 decoder 行仅为 decoder 面穷举完整性；p0/p1 行为由 §3-2 修正保持。

## 4. D3 自检矩阵（枚举证据，非抽样）

### 4.1 命令与结果

```
$ python3 core/generator/uisa_fp_adapter.py --selfcheck
UISA_P2D_SELFCHECK PASS pipe6_rows=58 pipe7_rows=84
pipe_row_instances=142 union_rows=90 ops=34 adapter_patterns=90
fn_collisions=0 payload_width=84 max_used_bitlen=31 luop_width=162
rc=0
```

自检内容（`uisa_fp_adapter.py:selfcheck`，每次运行重新解析 RTL，不依赖缓存）：
1. **逐行覆盖**：解析 `pipe6_decd.v`/`pipe7_decd.v` 全部非注释标量 casez 行（58/84），
   对每行按解码键独立分类 `(fn,opsz)`，与 `P6_LEGACY_TABLE`/`P7_LEGACY_TABLE` 逐项比对
   `(eu,func,rs)` 与行号；表-行集合双向差集必须为空（无缺失/无多余）。
2. **adapter 合法模式双射**：解析 `ct_idu_uop_rv64.v` `fp0_legal`(78)+`fp1_legal`(12)=90
   条合法 pattern，各构造代表 opcode 调 `fp_canonical_payload_fields()`；分类集合必须
   == union live 90 键（无未分类/无多余）。
3. **`function_id` 无碰撞**：34 值内部唯一且与其它所有 `FN` 条目值无重叠。
4. **≤84 bit 守卫**：对 90 键构造代表 payload，断言 `PIPE2B_EXEC_WIDTH==84`、
   `LUOP_WIDTH==162`、packed word < 2^84、最高非零位 bit30（bit_length=31）；未出现
   任何需要 >84 bit 的行。
5. **mapper 往返**：对 90 键代表 opcode，`pack_p2d(fp_canonical_payload_fields(op))`
   喂 `p6map`/`p7map`；live 键输出等于表值+raw 侧带+scalar_size，非 live 键输出
   `type_viol=1`+全零；两 pipe 全覆盖。

### 4.2 枚举统计

| 指标 | 值 |
|---|---:|
| pipe6 live 标量行 | 58（非 FMA 46 + FMA 12） |
| pipe7 live 标量行 | 84（非 FMA 72 + FMA 12） |
| pipe 行实例合计 | 142 |
| union 去重解码行 | 90（非 FMA 78 + FMA 12） |
| 共享行 | 52（非 FMA 40 + FMA 12，跨 pipe output 一致） |
| 不同语义操作（`function_id`） | 34 |
| `function_id` 碰撞 | 0（FP 内 + 全局） |
| 规范固定布局宽 | 84（P2BX 不变） |
| canonical 最高非零位 | bit 30（bit_length 31；active 信息 26 bit） |
| `UISA_LUOP_WIDTH` | 162（不变） |
| 死行（某 pipe `—`） | 38 行实例（pipe6 dead 32 = pipe7-only；pipe7 dead 6 = pipe6-only） |
| adapter 合法 pattern ↔ live 行 | 90 ↔ 90 双射 |
| 建议穷举必需比对向量（两 pipe×vsew4） | ≈1.74M（§6.1；B2 冻结精确表） |

pipe 独占语义操作：pipe6-only = `FDIV`/`FSQRT`；pipe7-only = 全部 14 个 `FCVT_*`
语义 fn + `FMV_F_X` 的 B32/B64 行（B16 为共享行）。

### 4.3 其它校验（本 lane 执行）

| 检查 | 命令 | 结果 |
|---|---|---|
| 编码层自检 | `python3 core/generator/uisa_fp_adapter.py --selfcheck` | PASS，rc=0 |
| golden 自测行为中性 | `python3 core/generator/golden_rv64.py --selftest` | `205 cases PASS`，rc=0 |
| 生成器基线门 | `python3 core/generator/vendor_surgery.py --check --queue all` | 全文件 byte-identical，rc=0 |
| `uisa_gen` 预期漂移 | `python3 core/generator/uisa_gen.py --check` | `DRIFT`（仅新增 `UISA_FN_*` 宏；§3-8，rc=1，待 post-freeze 重生成） |

未运行（不在本 lane 验证范围）：p2b/p2c mapper 穷举、shadow 回归、B2/B3 穷举仿真。

## 5. STOP 项检查

- **>84 bit 表达需求**：无。全部 90 行在冻结 84-bit P2DX/P2BX 布局内表达（§4.1-4）。
- **不可实现的 oracle 裁决**：无。Q1–Q12 全部可在现有 84-bit 编码规则层 +
  GEN/B1/B2/B3 计划内实现。
- **需 orchestrator/oracle 复审确认的协调项**（非 STOP，已列 §3）：
  - §3-1 `fmv.f.x` 行纳入 canonical 表 vs Q10 边界的措辞确认；
  - §3-2 p0/p1 `fmv` 判别式收紧 `fn==FMV_F_X`（需 oracle 复审确认并纳入 B2 回归）；
  - §3-7 golden `_make_fp` 切换职责归 post-freeze B lane（写入约束所致）；
  - §3-8 `uisa_defs.v` 重生成由 post-freeze GEN/B1 首件执行。
