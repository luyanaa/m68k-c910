# NWISA TC2 测试向量通道报告（T6 + T7）

> 状态：**T6 完成，T7 完成，D3 runner 完成**。
> 日期：2026-12-30。事实源：`doc/arch/nwisa.md` v0.4.1 +
> `doc/arch/nwisa/toolchain-design.md` v0.2 + `core/nwisa/spec/nwisa_spec.py`。
> 本 lane 仅写入 `core/nwisa/gen/`、`core/nwisa/tests/feature/`、
> `core/nwisa/tests/v2corpus/`、`core/nwisa/tests/run_v2.py`、
> `core/nwisa/tests/TC2-REPORT.md`；未修改任何既有工具链文件，未提交。

---

## 1. 交付物状态

| 交付物 | 路径 | 状态 |
|---|---|---|
| D1 = T6 定向特征向量矩阵 | `core/nwisa/tests/feature/` | ✅ 完成（45 正向 + 6 负向；覆盖矩阵零缺口） |
| D2 = T7 约束随机生成器 | `core/nwisa/gen/` | ✅ 完成（合法 200 程序 + 非法变异 200 例） |
| D3 runner + 报告 | `core/nwisa/tests/run_v2.py`、本报告 | ✅ 完成（全 PASS，exit 0） |

`core/nwisa/gen/` 文件：
- `spec_util.py`：spec 版本/哈希、generator 版本、catalog_id 元数据
- `coverage.py`：从 spec 表派生覆盖矩阵并扫描 `.nwisa` 源码
- `feature_builder.py`：T6 定向模板构建器 + 期望冻结（模拟器产生）
- `legal.py`：spec 表驱动的合法 bundle/程序约束随机生成器
- `negative.py`：61 种 checker 非法变异模板（精确错误码声明）
- `driver.py`：`generate` / `verify` 驱动（冻结 expected.jsonl、regen 字节比对）

---

## 2. T6 定向特征向量（V1 覆盖矩阵）

### 2.1 覆盖矩阵证据

`core/nwisa/tests/feature/coverage_matrix.json` 由 `gen/coverage.py`
从 `nwisa_spec.OPS` 机读表推导并扫描全部定向用例源码生成，重算零缺口：

| 维度 | 要求 | 已覆盖 | 缺口 |
|---|---:|---:|---:|
| 操作 × size 变体 | 98 | 98 | 0 |
| cmp 条件 × size（10 conds × `.w/.d`） | 20 | 20 | 0 |
| 操作允许的后缀修饰符（`.be/.aq/.rl/.so`） | 38 | 38 | 0 |
| 可守卫操作（白名单 + 控制流 jmp/call） | 13 | 13 | 0 |

`run_v2.py` 每次运行都从当前 `feature/cases/*/case.nwisa` 重算覆盖矩阵、
检查 `gaps == []`，并与提交的 `coverage_matrix.json` 的
`required_count/covered_count/gaps` 比对，防止用例与矩阵漂移。

### 2.2 V1 矩阵条目 ↔ 定向用例

| V1 矩阵要求 | 对应用例（`feature/cases/`） |
|---|---|
| 每操作 × 每 size × 有符号/无符号边界；`.w` 符号扩展；pseudo `neg/mov` | `alu_wd_boundaries`、`alu_immediates_small_literal`、`li_literal_boundaries` |
| 移位量边界（0/1/31/32/33/63/64/65/127/-1）与寄存器/立即数同源掩码（`.w` 低 5bit、`.d` 低 6bit） | `shift_amounts_boundaries` |
| mul/div 角（0、±1、INT_MIN、INT_MIN/-1、all-ones、32/64 位边界、向零截断、`mulh/mulhu/mulhsu`） | `mul_corners_boundaries`、`div_rem_corners_boundaries` |
| 访存对齐边（各 size 全部 offset 0..size-1，含对齐/每小时非对齐）；索引形 `ldx/stx`；BE/LE 交叉；全部后缀接受；同 bundle store→load 转发（含部分重叠/同址后者胜/跨 group） | `memory_alignment_loads_all_sizes`、`memory_alignment_stores_all_sizes`、`memory_indexed_all_sizes_misaligned`、`memory_be_le_cross_checks`、`memory_modifiers_all_mnemonics`、`memory_same_bundle_forwarding` |
| 分支 taken/not-taken × guard、无条件 p0、PC 相对 imm、间接 `jmp rX` / `jmp @n` | `branch_guard_taken_not_taken`、`control_flow_indirect_jmp_and_temp` |
| group 可见性：跨 `;;` RAW 链、WAR 读取入口值、自 RMW、跨 group WAW 后者胜 | `group_visibility_cross_group_raw_war_self_rmw` |
| `@n` 作用域：跨 `;;` 读、fanout、bundle 间独立复用、高索引 `@15` | `temp_scope_cross_group_fanout`、`temp_window_high_indices` |
| 谓词：10 cmp 条件 × `.w/.d` 有/无符号边界、`.w` 截断（高 32 位不同）、对立对原子写、pand/por/pxor/pnot/pmov 恒等式（含 p0 读取）、guard 假无写、sel 双臂/立即数/互补对 | `predicates_cmp_all_conditions`、`predicate_pair_atomicity`、`predicate_logic_identities`、`predicate_sel_both_arms`、`guard_semantics_whitelist` |
| carry 链：128/192-bit 加减传播、cin 边界（p0/真/假谓词）、`add.c/adc/sub.c/sbc` 精确公式 | `carry_128_192_multiprecision_add_sub`、`carry_cin_edges` |
| 原子：LR/SC 成功序列、失败路径（无 LR、跨 64B 块、重复 SC、`sc_force_fail`）、全部 9 AMO × `.w/.d` 语义与 `.w` 旧值符号扩展、`.aq/.rl` 全操作接受 | `atomics_lr_sc_success_sequences`、`atomics_lr_sc_fail_paths`、`atomics_sc_force_fail`、`atomics_amo_all_ops_semantics`、`atomics_modifiers_aq_rl_all_ops` |
| 控制流：嵌套 call/ret（保存 `r31`）、守卫 call（假不写链接）、call 立即数偏移 | `control_flow_call_ret_nesting`、`control_flow_guarded_call`、`control_flow_call_immediate` |
| 系统：`fence/ifence/nop` | `system_fence_ifence_nop` |
| 异常：fault slot 0/多 group 中途/末尾、最早故障优先（load/store 两种先后）、回滚完整性（GPR/PR/暂存内存）、fault vs trap 优先（syscall 前后）、syscall/ebreak 提交后陷入返回点、分支与陷入同 bundle（返回=分支目标）、原子非对齐故障（LR/SC/AMO） | `exc_fault_slot0`、`exc_fault_slot_multi_group_rollback`、`exc_earliest_fault_store_before_load`、`exc_earliest_fault_load_before_store`、`exc_fault_wins_over_syscall_first/later`、`exc_syscall_commits_and_trap_return`、`exc_ebreak_with_branch_trap_return`、`exc_ebreak_trap_commit`、`exc_misaligned_lr_fault`、`exc_misaligned_sc_and_amo_fault`、`exc_misaligned_amo_fault` |

### 2.3 负向用例与错误码覆盖

既有 `core/nwisa/tests/negative/` 已覆盖 21/22 个稳定错误码，唯缺
`E_SYNTAX`。本 lane 在 `feature/negative/` 增加 6 个语法错误定向用例
（括号不平衡、行内 `;;`、未知指示符、畸形 guard、行内标签冒号、空操作数），
精确断言 `E_SYNTAX`。合计 checker 错误码覆盖 **22/22**。
`feature/cases/*` 每例目录含 `case.nwisa` + `expected.jsonl`（模拟器冻结）
+ 可选 `init.json`；正负向用例均检查重跑确定性（模拟器两次 trace 完全相同）。

---

## 3. T7 约束随机生成器设计

### 3.1 合法 bundle 按构造生成

- **事实源**：操作集合、size、cmp 条件、后缀修饰符、操作数种类与合法
  地址模式全部从 `nwisa_spec.OPS` 读取；生成器不实现任何运算语义，期望
  结果一律由 SRM 模拟器产生并冻结。
- **R6 依赖合法性按构造保证**：
  - 每个 group 维护已写架构寄存器/谓词集合（展开 cmp 对立对、carry cout、
    implicit call 写 r31，r0 按 spec 豁免），新操作若产生同 group RAW/WAW
    则自动插入 `;;` 开启新 group；
  - `@n` 仅在 bundle 内 write-once 分配，源操作数只能选已定义 temp，
    跨 `;;` 读取合法；writes 后登记，重复写被禁止；
  - guard 谓词读纳入依赖集（与 checker 一致），跨 `;;` 合法读取；
  - 每 bundle 操作数 ≤12（预留 CF 槽位）/最终 ≤13（LogicalProvider 上限），
    group 上限 13。
- **安全守套**：driver 生成时对每个程序调用真实汇编器+checker，任何非法
  bundle/格式超限都会立即报错中止；模拟后再检查无运行期 `ILLEGAL`。
- **init 多样性**：每程序由确定 seed 生成初始 GPR（边界值/随机 64-bit 混合）、
  PR（p1..p31 随机位）、0x10000000 起 8KiB 随机字节内存；保留只读基址
  寄存器 r60–r63（8 字节对齐，避免原子非对齐、避免写指针）。

### 3.2 覆盖旋钮（`MergeConfig` / `--config JSON`）

默认配置（写入 `v2corpus/meta.json` 的 `generator_config`）：

| 旋钮 | 默认值 | 说明 |
|---|---|---|
| `op_mix` | alu22 shift9 muldiv11 carry9 pred8 cmp10 sel5 mem18 atomic10 system5 li6 | 类别权重 |
| `imm_prob` | 0.35 | 一般源操作数选择立即数的概率 |
| `imm_profile` | small 0.40 / boundary 0.30 / random 0.30 | 小立即数(-32..31)/边界池/全 64-bit 随机 |
| `guard_freq` | 0.25 | 可守卫操作加 `(pN)` 概率 |
| `mem_modifier_freq` | 0.25 | 访存/原子后缀采样概率 |
| `temp_dest_prob` / `temp_src_prob` | 0.16 / 0.22 | `@n` 目的/源概率 |
| `bundle_ops_dist` | 1–3:0.2, 4–6:0.4, 7–10:0.3, 11–12:0.1 | bundle 大小分布 |
| `bundle_count_range` | [20, 100] | 每程序 bundle 数范围（均值 59.43） |
| `control_flow_freq` / `call_freq` | 0.45 / 0.30 | 前向分支/调用频率 |
| `loop_freq` | 0.12 | 有界计数循环程序比例 |

### 3.3 合法控制流生成

- **前向分支**：随机挑选 body bundle 追加独立末 group `(pN) jmp Lx`
  或无条件 `jmp Lx`，目标为更晚的已生成 bundle 入口标签；主流程末 bundle
  强制 `jmp Lend` 跳过函数区；全部前向跳转保证终止。
- **call/ret 配对**：call 目标为函数 bundle 标签 `Fk`（末 group `ret`），
  链接值=下一 body bundle 入口；函数体随机 ops 不写 `r31`；call 位于
  非末 body bundle 避免返回落入函数区。
- **有界循环**：`li r59, N`（N∈1..4）；循环 bundle 随机 body → 独立 group
  `add.d r59,r59,-1` → `cmp.ne.d p2,r59,r0` → `(p2) jmp Lloop`；body 禁止
  写计数器 r59，保证有限次迭代后退出。
- **终止点**：`Lend` 终结 bundle 多为 `nop`，约 24% 为 `syscall`/`ebreak`
  陷入类（合法 bundle，模拟器产生 trap 记录）。

### 3.4 变异负向语料

`negative.py` 提供 61 个变异模板（`dep_*` 依赖级同 group RAW/WAW/谓词
guard RAW/谓词对 WAW、temp 未定义/重写/跨 `.end`/越窗/入谓词、谓词非法
目的 p0/奇对、白名单外守卫、imm/operand 界、扩展门控、后缀、结构、CF
布局/双陷阱、格式容量、hint、重复标签、未知助记符、语法等）。每个模板
**显式声明**期望精确错误码；driver 调用 checker 后断言
`sorted(actual)==sorted(expected)`，不匹配立即失败（不是从 checker 输出
倒填期望）。

### 3.5 元数据与确定性

- 每程序 `meta.json`：`case`、`label`、`seed`、`kind`、`bundle_count`、
  `op_count`、`spec_version`、`spec_hash`（sha256 `nwisa_spec.py`）、
  `generator_version`（`nwisa-gen-1.0.0`）、`catalog_id`（`logical-0`）；
  负向另含 `mutation`、`expected_error_codes`、`provider`。
- 顶层 `v2corpus/meta.json`：总 seed/负向 seed、数量、bundle/op 统计、
  合法种类直方图、负向错误码/变异直方图、完整 `generator_config`、spec
  版本/哈希/生成器版本/catalog_id。
- 所有随机数来自显式 `random.Random(seed)`；JSON 使用 `sort_keys=True`；
  无时间戳/路径/无序集合影响生成字节。

---

## 4. 验证证据（精确命令与退出码）

以下命令均在本机 `/home/yanlu/m68k-c910` 实测：

```text
$ python3 core/nwisa/tests/run_v2.py --quiet
== NWISA spec self-check ==
NWISA spec self-check PASS: 54 operations, 22 error codes, vnwisa-v0.4.1-semantic-freeze
== T6 directed feature corpus ==
== T7 generated legal corpus ==
== T7 generated negative mutation corpus ==

== Summary ==
feature (positive+negative): 51 passed, 0 failed
coverage matrix: PASS
v2 legal:   200 passed, 0 failed
v2 negative:200 passed, 0 failed
RESULT: PASS
EXIT: 0
```

（feature suite 正向 45 + 负向 6 = 51；覆盖率矩阵每次重算并校验无缺口；
合法语料 200/200 汇编通过 checker、模拟 trace 与冻结 expected.jsonl
逐字节一致且 compare_trace mismatch=0；负向 200/200 精确错误码一致。）

**regen 字节确定性（提交语料校验）**：

```text
$ python3 core/nwisa/gen/driver.py verify \
    --legal-dir core/nwisa/tests/v2corpus/legal \
    --neg-dir core/nwisa/tests/v2corpus/negative \
    --count 200 --neg-count 200 \
    --seed 20261230 --neg-seed 20261231
regen byte-determinism PASS: 1401 files identical
EXIT: 0
```

**两次独立 regen 生成逐字节一致**：

```text
$ rm -rf /tmp/opencode/regenA /tmp/opencode/regenB
$ python3 core/nwisa/gen/driver.py generate \
    --legal-dir /tmp/opencode/regenA/legal \
    --neg-dir /tmp/opencode/regenA/negative \
    --count 200 --neg-count 200 --seed 20261230 --neg-seed 20261231 --quiet
generated legal=200 negative=200 bundles_avg=59.43 ops_avg=357.32
EXIT: 0
$ python3 core/nwisa/gen/driver.py generate \
    --legal-dir /tmp/opencode/regenB/legal \
    --neg-dir /tmp/opencode/regenB/negative \
    --count 200 --neg-count 200 --seed 20261230 --neg-seed 20261231 --quiet
generated legal=200 negative=200 bundles_avg=59.43 ops_avg=357.32
EXIT: 0
$ diff -r /tmp/opencode/regenA /tmp/opencode/regenB
EXIT: 0   （无输出，0 行差异）
```

**既有工具链回归（未修改既有文件，仅确认基线未受影响）**：

```text
$ python3 core/nwisa/tests/run_tests.py --quiet
...
smoke:    13 passed, 0 failed
negative: 43 passed, 0 failed
directed: 15 passed, 0 failed
RESULT: PASS
EXIT: 0
```

运行时间：生成 + 冻结 200 合法 + 200 负向约 **17.4s**；`run_v2.py`
约 **18.7s**；regen verify 约 **23.0s**；远低于 10 分钟预算。

---

## 5. 语料统计

| 项目 | 数值 |
|---|---:|
| feature 正向定向用例 | 45（期望 trace 共 149 条记录） |
| feature 负向定向用例 | 6（全部精确 `E_SYNTAX`） |
| feature 覆盖矩阵 | op×size 98/98，cmp×size 20/20，modifier 38/38，guardable 13/13，gaps 0 |
| 生成合法程序 | 200（straight 98 / cf 84 / loop 18） |
| 生成合法 bundle 总数/均值 | 11,886 / **59.43**（单程序 22..103） |
| 生成合法操作总数/均值 | 71,464 / **357.32** |
| 生成负向程序 | 200，61 种变异模板，覆盖全部 **22/22** 错误码 |
| 追溯文件总计（含 meta/init/expect） | 1,401 文件，regen 字节全等 |

---

## 6. 缺陷 / 阻塞说明

- **未发现阻塞本 lane 的 checker/simulator 缺陷**；未修改任何既有工具链
  文件。所有定向边界语义（carry 链、原子 `.w` 符号扩展、BE/LE 字节序、
  cmp `.w` 截断、guard 假无写、精确异常回滚/最早故障/fault-vs-trap、
  非对齐原子故障分类等）冻结 trace 与规范预期一致，生成语料 200/200
  通过真实 checker + SRM 模拟。
- 观察项（非缺陷，仅覆盖缺口）：既有负向语料缺 `E_SYNTAX`；已在
  `feature/negative/` 补齐，checker 错误码覆盖达 22/22。
- 备注：`.gitignore` 含 `*.jsonl`，因此 `feature/cases/*/expected.jsonl`
  与 `v2corpus/legal/*/expected.jsonl` 在提交时需由 orchestrator
  `git add -f`（或调整规则），否则会被忽略；其余 `case.nwisa`/`init.json`/
  `expect.json`/`meta.json`/`coverage_matrix.json` 正常跟踪。

---

## 7. 文件清单

```text
core/nwisa/gen/__init__.py
core/nwisa/gen/spec_util.py
core/nwisa/gen/coverage.py
core/nwisa/gen/feature_builder.py
core/nwisa/gen/legal.py
core/nwisa/gen/negative.py
core/nwisa/gen/driver.py
core/nwisa/tests/run_v2.py
core/nwisa/tests/TC2-REPORT.md
core/nwisa/tests/feature/coverage_matrix.json
core/nwisa/tests/feature/cases/<45 cases>/{case.nwisa, expected.jsonl, init.json?}
core/nwisa/tests/feature/negative/<6 cases>/{case.nwisa, expect.json}
core/nwisa/tests/v2corpus/meta.json
core/nwisa/tests/v2corpus/legal/p0000..p0199/{case.nwisa, init.json, expected.jsonl, meta.json}
core/nwisa/tests/v2corpus/negative/n0000..n0199/{case.nwisa, expect.json, meta.json}
```

复现命令：
- 重建 T6 定向语料并冻结期望：`python3 core/nwisa/gen/feature_builder.py`
- 重建 T7 语料：`python3 core/nwisa/gen/driver.py generate --legal-dir core/nwisa/tests/v2corpus/legal --neg-dir core/nwisa/tests/v2corpus/negative --count 200 --neg-count 200 --seed 20261230 --neg-seed 20261231`
- 全量校验：`python3 core/nwisa/tests/run_v2.py`（加 `--regen-check` 附带提交语料 regen 比对）
