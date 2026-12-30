# P2CX 规范扩展报告（Pass 2c / lane 2c-A）

状态：**完成，待 oracle 复审解除 INTEGRATION4 冻结 NO-GO**（2026-12-30）。
本报告记录 oracle Q1 六项语义缺口的编码分配、实现位置、回归证据与
84-bit 表达性结论。权威编码规则见 `core/rtl/P2CX-ENCODING.md`；INTEGRATION4
§2 的替换正文已写入契约并标记 `ORCHESTRATOR INSERTION MARKER — 2c-A §2
replacement text`。

## 1. 编码分配摘要（同 84-bit P2BX 布局，无新宽度）

| 分配处 | 新增/变更 | 作用 |
|---|---|---|
| `uisa_spec.FN` / LOAD | `LD_FP=0x92`、`LD_AMO=0x93` | FP 标量 load 形式；AMO load-half piece（atomic-half 标记） |
| `uisa_spec.FN` / STORE_ADDR | `ST_FP=0xA2`、`ST_AMO=0xA3` | FP 标量 store 形式；AMO store-half piece（atomic-half 标记） |
| `uisa_spec.ATTR_BITS` / `uisa_defs` | `attributes[10]=INDEXED`、`attributes[11]=COMP_SP` | indexed load/store `inst_ldr/inst_str`；压缩 SP `lsfifo=0`；`[6]=OFF_ZEXT` 不变 |
| `ext_func[1:0]`（LOAD/STORE_ADDR） | shift 指数（0..3） | legacy `shift = 4'b0001 << ext_func[1:0]`；与 `imm` offset 域彻底分离 |
| `ext_func[1:0]`（BARRIER/SFENCE） | `inst_mode`（00/01/10/11） | rs1/rs2 零检测编码，pipe4 `inst_mode` 可重建 |
| `imm[11:0]`（LOADS/STORES） | 所有 memory form 的最终 decoder offset | 索引/atomic 置 0；FP memory offset 已补齐；FENCE 保留 raw `op[31:20]` 冻结约定 |
| `operand_size`（FP memory） | `B16/B32/B64` | 不再强制 B8；低 2 位=legacy `inst_size` |
| `result_mode`（FP load） | `flrw/flurw` 为 `SEXT` | 编码 legacy `sign_extend=1` quirk；其余 FP load `NONE` |
| cache/sync | `ext_func[10:0]=opcode[25:15]` 不变 | pipe4 `inst_size`/`inst_mode` 等由 ext_func 子操作表派生（**非** `operand_size`） |

新增位全部落在既有 `attributes[11:10]` 保留位与 `LOAD/STORE_ADDR`
function_id 保留区间 `0x90-0x9F / 0xA0-0xAF`；不改变任何已冻结字段偏移。

## 2. Oracle Q1 六项缺口关闭核对

1. **FP memory stub → 完整 canonical**：flh/flw/fld、fsh/fsw/fsd、
   c.fld/c.fsd/c.fldsp/c.fsdsp、flrw/flrd/flurw/flurd/fsrw/fsrd/fsurw/fsurd
   均映射至 `LOAD/LD_FP` 或 `STORE_ADDR/ST_FP`；宽度、offset、shift、ur
   标记、comp_SP 标记及 `flrw/flurw` sign_extend quirk 全部入载荷。
   FP 算术（FMA/OP-FP）仍保持 Pass 1 `FP/UNSUPPORTED` stub 不变。
2. **索引 shift vs offset 冲突**：shift 改由 `ext_func[1:0]` 承载；
   `imm[11:0]` 对所有 memory form 均为最终 decoder offset（索引形式 0）；
   `attributes[10]=INDEXED` 提供 `inst_ldr/inst_str` 标记，
   `attributes[6]=OFF_ZEXT` 继续承载 ur。
3. **压缩 SP lsfifo**：c.lwsp/c.ldsp/c.fldsp/c.swsp/c.sdsp/c.fsdsp 置
   `attributes[11]=COMP_SP`；mapper 可据此重建 `lsfifo=0`。
4. **AMO 裂化半片身份**：ROLE_AMO_LOAD→`LOAD/LD_AMO`、
   ROLE_AMO_STORE→`STORE_ADDR/ST_AMO`（aq=rl=0 仍与普通 LD/ST 区分，不用
   imm_kind 代用）；LR/SC 仍 `LD_EXCL`/`ST_EXCL`；fence 片→`BARRIER/FENCE`，
   trailer→`BARRIER/DRAIN`；piece→pipe 表见 P2CX-ENCODING.md §3。
5. **SFENCE.VMA inst_mode**：`ext_func[1:0]` 直接编码
   `00/01/10/11`（来自 rs1/rs2 零检测）。
6. **imm 补齐/冻结约定**：FP memory imm 已填；FENCE imm 保持 raw
   `op[31:20]`（`fence_mode_sel` 由 `imm[7,5,3,1]` 重算）；cache/sync
   经 `ext_func[10:0]` 完备承载，pipe4 `inst_size` 对 cache 行由 ext_func
   子操作表派生而非 `operand_size`（后者恒 B8）。

## 3. 回归证据（精确命令与退出码）

| # | 命令 | 退出码 | 结果 |
|---:|---|---:|---|
| 1 | `python3 core/generator/uisa_gen.py && python3 core/generator/uisa_gen.py --check` | 0 | 生成 `core/generated/uisa_defs.v`，`--check` 输出 `match` |
| 2 | `python3 core/generator/golden_rv64.py --selftest` | 0 | `golden_rv64 selftest: 205 cases PASS` |
| 3 | `python3 core/generator/p2bmap_gen.py --check` | 0 | p0map/p1map 生成物 `match`（mapper 未改） |
| 4 | `python3 core/generator/p2bmap_audit.py` | 0 | `P2B_AUDIT RESULT PASS` |
| 5 | `core/tb/run_lanea.sh --full` | 0 | 181,549 向量，adapter-vs-golden mismatch=0；illegal-path mismatch=0；legacy advisory 35,643 mapped / 0 mismatch；L1 1268、L2 281、L3 180000 全 100% |
| 6 | `core/tb/run_p2b_exhaustive.sh` | 0 | `P2B_EXHAUSTIVE_RESULT PASS`：compressed 131072/65536 checks，control32 65536，imm32 1048576，sel0 2097152，sel1 86016，synth 92，invariance 14336，fuzz 73728；全部 err/tviol/safe/x=0 |
| 7 | `core/tb/run_p2map_exhaustive.sh` | 0 | `P2MAP_EXHAUSTIVE RESULT PASS`：vectors=1,581,516；branch=1,474,830；nonbranch=106,686；offset_identity_ok=1,581,516；type_viol_ok=1,581,516；func/offset/type_viol/identity mismatch=0 |
| 8 | `python3 core/tb/p2cx_coverage.py` | 0 | recon 127 行（pipe3 54 + pipe4 73）+ 7 条 SFENCE/FENCE 模式向量 = 134 条；canonical 重放 vs legacy pipe3/pipe4 mismatch=0 |

证据细节：

- Lane A 报告：`core/tb/LANEA-REPORT.md`（**VERDICT: PASS — zero
  adapter-vs-golden and illegal-path mismatch vectors**）。
- p2b 穷举日志摘录：`P2B_EXHAUSTIVE_RESULT PASS`、`P2B_AUDIT RESULT PASS`。
- p2map 穷举日志摘录：`P2MAP_EXHAUSTIVE RESULT PASS`、`func_mismatch=0
  offset_mismatch=0 type_viol_mismatch=0 offset_identity_mismatch=0
  nonbranch_map_func_fail=0`。
- 覆盖率矩阵：`core/rtl/P2CX-COVERAGE.md`（127 行逐行 PASS；每行列出
  合成 opcode、canonical oc/fn/ext/sz/rm/attr、重建字段数；SC 的
  `icc/inst_mode/fence_mode` 按契约 §8 E15 掩蔽）。

### 兼容性/监视器影响说明

- `uisa_spec.py` 只新增 FN 值与 `ATTR_BITS`；`uisa_defs.v` 仅追加宏，
  pass1/2a/2b 已有宏/位图不变。
- p2b mapper 未改：其 FP 分支要求 `oc=FP && operand_size∈{B16,B32,B64}`，
  因此 FP memory 移到 `LOAD/STORE_ADDR` 后不会误入 fmv 行；LOAD/STORE/
  BARRIER 仍按既有 `type_viol` 安全零路径处理（p2b 穷举全绿证实）。
- p2map 只消费 `BRANCH`；非 BRANCH 仍 `type_viol`/`func=0`（p2map 穷举
  全绿证实）。
- `compare_lanea.py` 的 advisory 期望更新为读取新 canonical 标记
  `LD_AMO/ST_AMO`（不放松 adapter-vs-golden 硬门；Lane A 全绿）。
- 阴影监视器 `ct_idu_uop_mon` 仅比对 `op_class` 与操作数字段，不比对
  `function_id/ext_func/imm/operand_size/attributes`：普通/压缩/索引
  整数访存、AMO 裂化、SFENCE 的位域改动对其不可见；FP memory 的
  `op_class` 迁移与 legacy `IR_INST_TYPE`（LSU/LSU_P5）一致，adapter
  补充 base `src0`（及索引 FP 的 `src1`）以对齐 legacy IR 视图，FP
  算术仍保持 `FP/UNSUPPORTED` stub（`exc_fp_src` 仅继续服务 FP 算术）。
  本 lane 未重跑 vendor shadow 构建（不在本 lane 交付硬门内），已做
  字段级影响核对。

## 4. 84-bit 表达性结论

**未发现 84-bit 无法表达的需求**：全部 pipe3/pipe4 解码输出（含 FP
memory、索引/压缩/atomic half、fence/sfence/cache/sync 复合子操作）均可
由 P2CX 字段重建；SC 的 `icc/inst_mode/fence_mode` 是物理 dst_preg 侧
信道，按 §8 E15 保留 legacy 并由 detector 掩蔽，非编码缺口。

## 5. 交付物路径

- 编码规则与 §2 替换正文：`core/rtl/P2CX-ENCODING.md`；
  `core/rtl/INTEGRATION4-CONTRACT.md` §2（标记为 orchestrator insertion）。
- 单一事实源与生成物：`core/generator/uisa_spec.py`（FN/ATTR_BITS）、
  `core/generator/uisa_gen.py`（新增 `--check` 幂等校验）、
  `core/generated/uisa_defs.v`。
- Adapter / Golden：`core/rtl/ct_idu_uop_rv64.v`；
  `core/generator/golden_rv64.py`。
- 覆盖率矩阵与审计工具：`core/rtl/P2CX-COVERAGE.md`；
  `core/tb/p2cx_coverage.py`。
- 既有回归工具小更新：`core/tb/compare_lanea.py`（advisory AMO 标记）。
- 同步文档：`core/generator/GOLDEN.md`、`core/rtl/ADAPTER-PORTS.md`。
- 本报告：`core/rtl/P2CX-REPORT.md`。
