# Pass 2c Lane B1 — LSIQ 载荷传输结构验证报告

日期：2026-12-30
契约：`core/rtl/INTEGRATION4-CONTRACT.md`（FROZEN v1.0，tag `pass2c-contract-frozen`）§3/§6/§8b
生成器：`core/generator/vendor_surgery.py`（lane GEN 交付，未手改任何生成块）
B2 译码面：commit `aa2ab09`（`ct_idu_uop_p3map/p4map/p3det/p4det.v`，已落地，未修改）

## 0. 结论摘要

| 任务 | 状态 | 关键证据 |
|---|---|---|
| T1 应用生成外科手术到 vendored RTL | ✅（默认 `--check` 有 GEN 检查模式遗留项，见 §1.2） | `--emit --queue lsiq` rc 0；`--check --queue lsiq` rc 0 6 文件逐字节一致；默认/`SHADOW`/`+P2`/`+P2B` 4 配置预处理 token 全等；LHS 驱动审计 PASS |
| T1 default 净表硬门 + 默认构建仿真 | ✅ | token 逐位一致（4 配置×6 文件全等）+ 默认 floor 6/6 PASS，sim 日志与 2b 参考 6/6 逐字节一致 |
| T2 构建矩阵扩展（UISA_P2C / +SWITCH） | ✅ | `ci/p2a/run_p2a.sh` + `run_signoff.sh` 新增 `p2cparallel`/`p2cswitch`（默认矩阵）与 `p2conly*`（正交能力）；真实 B2 模块完整构建/仿真 12/12 PASS |
| T3 并行模式配对标定（floor suite） | ✅ | 6 用例 × 2 构建 12/12 PASS；13 个 `UISA_P2CPAIR FINAL` 站点每例 errors=0，矩阵聚合全部 count>0（§3） |
| T4 replay/freeze 断言存活 | ✅ | replay 主计数 + lsu/bar/wakeup 子计数全部有实测命中；唯一恒零 `pipe3.bar` 结构不可达（§4） |
| T5 SC override（§8b） | ✅（switch 模式已实测；B3 定向 128-tag 扫描待 B3） | 3 路 mux 谓词静态核对 legacy 域派生 + switch `ISA_IMAC`（含 `lr.w/sc.w`）p4det `masked=3 errors=0`，`UISA_P2CDET VIOLATION`=0（§5） |

未写任何 B2 模块、未改契约、未手改生成块；B2 模块已落地，故未使用 stub 回退路径。

## 1. Task 1 — 生成产物应用到 vendored RTL 树

### 1.1 应用命令与结果矩阵

所有命令在 `/home/yanlu/m68k-c910` 执行。

```bash
python3 core/generator/vendor_surgery.py --emit --queue lsiq \
  --out C910_RTL_FACTORY/gen_rtl/idu/rtl
# exit 0; WROTE 6 文件：
#   ct_idu_is_dp.v (30 sites) / ct_idu_is_pipe_entry.v (10) /
#   ct_idu_is_lsiq.v (30) / ct_idu_is_lsiq_entry.v (6) /
#   ct_idu_rf_dp.v (66) / ct_idu_top.v (21)
```

应用后 `git diff --numstat C910_RTL_FACTORY`（全部为 `UISA_P2C` ifdef 内加法，删除行 0）：

```
149/0   ct_idu_is_dp.v
1114/0  ct_idu_is_lsiq.v
174/0   ct_idu_is_lsiq_entry.v
549/0   ct_idu_rf_dp.v
51/0    ct_idu_top.v
```

`ct_idu_is_pipe_entry.v` 无 P2C 新站点（复用 P2B 84-bit sibling），emit 输出与树内现有文件逐字节相同（0 diff）。

### 1.2 生成器校验

```bash
python3 core/generator/vendor_surgery.py --check --queue lsiq
# exit 0:
# OK ct_idu_is_dp.v: 30 sites, byte-identical
# OK ct_idu_is_pipe_entry.v: 10 sites, byte-identical
# OK ct_idu_is_lsiq.v: 30 sites, byte-identical
# OK ct_idu_is_lsiq_entry.v: 6 sites, byte-identical
# OK ct_idu_rf_dp.v: 66 sites, byte-identical
# OK ct_idu_top.v: 21 sites, byte-identical
```

独立复算对照（排除 check 实现自身问题）：

```bash
rm -rf /tmp/opencode/b1_lsiq_out
python3 core/generator/vendor_surgery.py --emit --queue lsiq --out /tmp/opencode/b1_lsiq_out
# exit 0
python3 core/generator/vendor_surgery.py --check --queue lsiq \
  --target-dir /tmp/opencode/b1_lsiq_out
# exit 0 (6 文件 byte-identical)
# 再与 vendored 树逐一 cmp：6/6 BYTE-IDENTICAL
```

⚠ **遗留项（GEN 侧检查模式，未手改生成器）**：应用后执行默认
`python3 core/generator/vendor_surgery.py --check`（`--queue all`）得
**exit 1**：

```
DRIFT ct_idu_is_dp.v: 26 sites, +149/-0 lines
OK    ct_idu_is_pipe_entry.v / aiq0 / aiq0_entry / aiq1 / aiq1_entry
DRIFT ct_idu_rf_dp.v: 30 sites, +549/-0 lines
DRIFT ct_idu_top.v: 15 sites, +51/-0 lines
```

原因：`run_check_all()` 使用 `build_all_sites()`（P2B 最终表，未叠加 P2C
站点），这是 GEN 交付说明 §1.3/§3.2 的设计现状（"默认 `--check` 仍使用原
`build_all_sites`…P2C 站点仅由 `--queue lsiq` 入口输出"）。因此**默认
`--check` 只在未应用 P2C 的旧树（或应用前的 P2A/P2B 树）上 exit 0**；
应用 P2C 后逐字节校验入口为 `--check --queue lsiq`。生成块本身经独立
`--emit` 复算 + `cmp` 6/6 逐字节一致。若编排要求默认 `--check` 在已应用
P2C 的树上也 exit 0，需要 GEN 让 `run_check_all()` 在目标文件含
`UISA_P2C` 时切到 `build_lsiq_final_sites()`（B1 不改生成器、不手补）。
其余 3 个未 DRIFT 站点（pipe_entry/aiq0/aiq1 系）在 P2C 应用中无新增块，
默认 `--check` 仍 OK，无副作用。

### 1.3 Default 净表逐位一致硬门（token 级）

沿用 2a/2b 先例（2a B1-NOTES §6 / 2b B1-NOTES §3.2）：对 6 个触及文件在
4 个**不含 `UISA_P2C`** 的配置下用 `verilator -E` 预处理 current 与
`HEAD`，归一化（去掉 `` `line ``、空行、压缩空白）后 token 流 md5 全等：

```bash
# cfg ∈ {none, UISA_SHADOW, UISA_SHADOW+UISA_P2, UISA_SHADOW+UISA_P2+UISA_P2B}
# 6 文件 (dp, pipe_entry, lsiq, lsiq_entry, rf_dp, top) 逐一比较
# 结果：
TOKEN_IDENTITY cfg=[none] ok=1
TOKEN_IDENTITY cfg=[SHADOW] ok=1
TOKEN_IDENTITY cfg=[SHADOW P2] ok=1
TOKEN_IDENTITY cfg=[SHADOW P2 P2B] ok=1
```

即默认 / shadow / 2a / 2b 配置的预处理网表与改动前 token 级逐位一致
（所有 P2C 加法均在新 `ifdef UISA_P2C` 分支内，legacy `else` 分支逐字保留）。

补充 driver 审计（等价于 2b `driver_audit.py` 的连续赋值 LHS 保留检查，
临时脚本，不改仓库工具）：对 6 文件比较 baseline 连续赋值 LHS 集合在
`p2cparallel`（`SHADOW+P2+P2B+P2C`）与 `p2cswitch`（再 +`P2_SWITCH+
P2B_SWITCH+P2C_SWITCH`）配置下是否仍全部被驱动：

```
OK ct_idu_is_dp.v: baseline_assign_lhs=957
OK ct_idu_is_pipe_entry.v: baseline_assign_lhs=116
OK ct_idu_is_lsiq.v: baseline_assign_lhs=436
OK ct_idu_is_lsiq_entry.v: baseline_assign_lhs=94
OK ct_idu_rf_dp.v: baseline_assign_lhs=505
OK ct_idu_top.v: baseline_assign_lhs=27
LHS_AUDIT PASS   (exit 0)
```

无 baseline 连续赋值驱动器丢失（防 2b `eu_sel` 类回归）。

### 1.4 Default 模式构建 + floor 仿真

```bash
TMPDIR=/home/yanlu/gentmp/tmp REBUILD_SIM=1 THREADS=16 SIM_JOBS=10 \
  SIM_TIMEOUT=1800 BUILDS="default" ci/p2a/run_p2a.sh \
  hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER cache_op
# exit 0; 6/6 PASS（日志 /home/yanlu/gentmp/b1/default_floor.log）
```

- 默认仿真器 `obj_dir/Vtop` 从当前 vendored 树（无 `UISA_P2C` 定义）重新
  构建：`ci/p2a/logs/sim_build_default.log` 完成、无编译错误。
- 6 个 floor 用例 `run_case.report=TEST PASS`，日志含
  `simulation finished successfully`。
- **行为逐字节等同**：与变更前 2b signoff 留存参考日志
  （`/home/yanlu/gentmp/b1/ref_2b_logs/default__*.sim.log`）逐文件 `cmp`：
  `hello_world / ISA_IMAC / csr / ISA_AMO / ISA_BARRIER / cache_op`
  **6/6 IDENTICAL_LOG**（确定性 `+verilator+seed+12345`，整份 sim log
  逐字节一致）。即默认净表逐位一致 + 默认行为一致双证。

## 2. Task 2 — 构建矩阵扩展

### 2.1 修改文件

- `ci/p2a/run_p2a.sh`
  - 新增构建（默认矩阵）：`p2cparallel` =
    `UISA_SHADOW + UISA_P2 + UISA_P2B + UISA_P2C`；`p2cswitch` =
    `UISA_SHADOW + UISA_P2 + UISA_P2_SWITCH + UISA_P2B + UISA_P2B_SWITCH
    + UISA_P2C + UISA_P2C_SWITCH`。默认 `builds=(default p2parallel
    p2switch p2bparallel p2bswitch p2cparallel p2cswitch)`。
  - 正交纯 2c 能力（不进默认矩阵）：`p2conlyparallel` = `SHADOW + P2C`，
    `p2conlyswitch` = `SHADOW + P2C + P2C_SWITCH`。
  - P2C 额外文件/桩检测：`build_need_p2c()`；构建时显式加入
    `ct_idu_uop_{p3map,p4map,p3det,p4det}.v`；若 B2 文件缺失则
    `SKIP-NOT-IMPLEMENTED`（同 2b 语义：缺文件 SKIP，文件在且构建失败 FAIL）。
  - 新增解析器 `parse_p2c_det()`（`UISA_P2CDET FINAL pipe=3|4 compares=
    errors= type_viol= masked=`，多实例 SUM，每 pipe 必报、`masked=` 必存）
    与 `p2c_pair_check()`（`UISA_P2CPAIR FINAL [queue=lsiq] [pipe=pipe3|4]
    site=... count= errors=...`，按 `site`/`site/pipe` 键 SUM）。
  - 逐用例硬门：P2C 构建要求 `UISA_P2CDET FINAL` 两 pipe 均出现、
    `compares` 任一 pipe 有进展（合计 >0）、`errors=0`、`type_viol=0`、
    无 `UISA_P2CDET VIOLATION`；`UISA_P2CPAIR` 13 个站点全部出现且
    `errors=0`、无 `UISA_P2CPAIR VIOLATION`。
  - 矩阵聚合硬门：P2C 构建所有用例聚合后 13 个站点 `count>0`（单点配置
    `P2C_REQ_PAIR_SITES` / `P2C_REQ_PAIR_POS_SITES`），且 p2c 检测器
    `compares>0` 于 pipe3 与 pipe4 两侧。
  - P2C 构建同时继承 2a/2b 检测器门（`need_p2=1, need_p2b=1`），
    P2/P2BDET 证据与既有矩阵一致（每例 note 展示 p2det/p2bdet/p2cdet）。
- `ci/p2a/run_signoff.sh`：`DEFAULT_BUILDS` 追加
  `p2cparallel p2cswitch`。

未改 `smart_run/logical/filelists/*`（UISA_P2C 与 P2/P2B 同属编译期
`ifdef`，文件列表无需新增；B2 模块由 `run_p2a.sh` 额外文件列表注入，
与 2a/2b mapper/detector 同一机制）。

### 2.2 完整构建证据（真实 B2 模块，无 stub）

B2 commit `aa2ab09` 已落地 `p3map/p4map/p3det/p4det`；未向仓库写任何
stub。构建日志：

```
ci/p2a/logs/sim_build_p2cparallel.log  (Verilator -cc + make exit 0)
ci/p2a/logs/sim_build_p2cswitch.log    (Verilator -cc + make exit 0)
```

产物：`smart_run/work/obj_dir_p2cparallel/Vtop`、
`smart_run/work/obj_dir_p2cswitch/Vtop`。冒烟与完整 floor 跑均 PASS：

```bash
# 冒烟（构建 + hello_world）
TMPDIR=/home/yanlu/gentmp/tmp REBUILD_SIM=1 THREADS=16 SIM_JOBS=10 \
  SIM_TIMEOUT=1800 BUILDS="p2cparallel p2cswitch" \
  ci/p2a/run_p2a.sh hello_world
# exit 0; 2/2 PASS

# 完整 floor
TMPDIR=/home/yanlu/gentmp/tmp THREADS=16 SIM_JOBS=10 SIM_TIMEOUT=1800 \
  BUILDS="p2cparallel p2cswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER cache_op
# exit 0; 12/12 PASS（日志 /home/yanlu/gentmp/b1/floor_p2c.log）
```

并行构建 `p2cparallel` 与 2b 参考 `p2bparallel` 在相同 6 个 floor 用例上
**p2det/p2bdet 指标逐项完全相同**（compares/errors/type_viol/form_cov/
masked 全等，逐用例比对 MATCH 6/6），即 P2C 并行模式（payload 传输但
`final=legacy`）对 legacy 行为中性。

## 3. Task 3 — 并行/切换模式配对证据（floor suite）

`UISA_P2CPAIR FINAL` 采用多实例聚合（tb 内核心逻辑双实例，日志每个站点
出现 1 条有效行 + 1 条全零行，契约 2a 先例 SUM；下表为 SUM 后数值）。
`p2cparallel` 与 `p2cswitch` 计数逐项完全相同（并行与切换仅 `final` mux
不同，传输/配对路径同源）。

### 3.1 每站点 × 每用例 count（errors 全 0；`UISA_P2CPAIR VIOLATION`=0）

| site | hello_world | ISA_IMAC | csr | ISA_AMO | ISA_BARRIER | cache_op | AGGREGATE |
|---|---:|---:|---:|---:|---:|---:|---:|
| is_mux | 686 | 401 | 1 | 7780 | 5294 | 16 | 14178 |
| bypass_src | 686 | 401 | 1 | 7780 | 5294 | 16 | 14178 |
| issue/pipe3 | 478 | 394 | 0 | 5077 | 2777 | 0 | 8726 |
| issue/pipe4 | 361 | 403 | 1 | 4757 | 1476 | 23 | 7021 |
| bypass/pipe3 | 181 | 50 | 0 | 634 | 151 | 0 | 1016 |
| bypass/pipe4 | 9 | 48 | 0 | 254 | 51 | 5 | 367 |
| bypass_mutex | 190 | 98 | 0 | 888 | 202 | 5 | 1383 |
| create | 686 | 401 | 1 | 7780 | 5294 | 16 | 14178 |
| entry | 876 | 559 | 1 | 8882 | 6876 | 23 | 17217 |
| freeze | 45500 | 55192 | 7 | 552276 | 237071 | 58025 | 948071 |
| stable | 5359 | 11237 | 6 | 312877 | 118311 | 206 | 447996 |
| replay/pipe3 | 20 | 197 | 0 | 4020 | 1710 | 0 | 5947 |
| replay/pipe4 | 28 | 189 | 1 | 3894 | 888 | 5 | 5005 |

全部 13 站点在矩阵聚合上 `count>0` 且 `errors=0`（矩阵聚合门已强制）。
逐用例的 0 值原因：`csr`/`cache_op` 不含 load（pipe3 0）；`csr` 仅 1 条
store 且无 bypass；其余如 `bypass/pipe3` 在无 load-store 并发的测试可 0
——属用例输入不含该路径，非断言失效（矩阵聚合已覆盖所有站点正值）。

`issue` 站点旁路/入口拆分（v1: 总 count 中 via_bypass/via_entry）：
- `issue/pipe3`: agg 8726 = bypass 1016 + entry 7710
- `issue/pipe4`: agg 7021 = bypass 367 + entry 6654

`is_mux`/`bypass_src`（`ct_idu_is_dp`）配对断言：`bypass_src` 每拍检查
`dp_lsiq_bypass_p2c === is_lsiq_create0_p2c`（ungated create0 投影，
契约 §3 oracle(b)/§6(i)），计数与 `is_mux` 同步（14178），errors=0。

### 3.2 检测器（`UISA_P2CDET`，cmp/err/type_viol/masked）

| case | p2cparallel p3 | p2cparallel p4 | p2cswitch p3 | p2cswitch p4 |
|---|---|---|---|---|
| hello_world | 475/0/0/0 | 358/0/0/0 | 475/0/0/0 | 358/0/0/0 |
| ISA_IMAC | 390/0/0/0 | 401/0/0/3 | 390/0/0/0 | 401/0/0/3 |
| csr | 0/0/0/0 | 1/0/0/0 | 0/0/0/0 | 1/0/0/0 |
| ISA_AMO | 5020/0/0/0 | 4741/0/0/0 | 5020/0/0/0 | 4741/0/0/0 |
| ISA_BARRIER | 2728/0/0/0 | 1451/0/0/0 | 2728/0/0/0 | 1451/0/0/0 |
| cache_op | 0/0/0/0 | 23/0/0/0 | 0/0/0/0 | 23/0/0/0 |
| **AGG** | 8613/0/0/0 | 6975/0/0/3 | 8613/0/0/0 | 6975/0/0/3 |

`UISA_P2CDET VIOLATION`=0；全部 P2C 日志零 VIOLATION。`masked=3` 出现在
`ISA_IMAC`（含 `lr.w`/`sc.w`）p4 检测器——SC 掩蔽谓词命中 1 拍×3 字段。

## 4. Task 4 — replay / freeze 断言实时性

`lsu_frz_clr` 由 entry 导出 `x_lsu_frz_clr`（方案 A）并接入
`uisa_p2c_lsiq_replay_ev`、`replay_seen_lsu` 与 freeze hold；per-pipe
replay 计数含 lsu-wakeup 与 bar 路径。实测（SUM 后，p2cparallel 与
p2cswitch 相同）：

| replay pipe | metric | hello_world | ISA_IMAC | csr | ISA_AMO | ISA_BARRIER | cache_op | AGG |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| pipe3 | count | 20 | 197 | 0 | 4020 | 1710 | 0 | 5947 |
| pipe3 | lsu | 0 | 90 | 0 | 3410 | 1298 | 0 | 4798 |
| pipe3 | bar | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| pipe3 | wakeup | 19 | 107 | 0 | 610 | 412 | 0 | 1148 |
| pipe4 | count | 28 | 189 | 1 | 3894 | 888 | 5 | 5005 |
| pipe4 | lsu | 1 | 162 | 1 | 3894 | 773 | 5 | 4836 |
| pipe4 | bar | 1 | 15 | 1 | 394 | 265 | 2 | 678 |
| pipe4 | wakeup | 27 | 27 | 0 | 0 | 115 | 0 | 169 |

结论与零值处置：
- `lsu`（`lsu_frz_clr` 包含路径）两 pipe 均实测 >0（pipe3 agg 4798；
  pipe4 agg 4836），证实 `lsu_frz_clr` 闭合进入 replay 计数。
- `wakeup` 两 pipe 均实测 >0（1148 / 169）；`bar` pipe4 agg 678。
- **pipe3 bar 恒 0 为结构不可达**：契约 §3 明确 pipe3 仅发 load
  （`ready & load`）、pipe4 仅发 store/bar（`ready & (store|bar)`），
  bar entry 永不从 pipe3 发射，故 `lsiq_pipe3_entry_issue_en & bar` 恒 0；
  这不是断言失效（pipe4 bar 正向命中 678）。
- 逐用例 0 值（如 `csr` 仅 1 条 store、`cache_op` 仅 cache 操作）为用例
  未触发对应路径；矩阵聚合均正向命中。B3 的定向 LSU 子状态
  （bar_check/no_spec_check/lq_full/sq_full/rb_full/wait_old/wait_fence/
  tlb_busy 冻结后发射 + bar entry，契约 §6）仍由 B3 补建，本 lane 已确认
  计数基础设施全部存活（主计数、lsu、bar、wakeup、freeze、stable、entry）。
- `site=freeze` agg 948071、`site=stable` agg 447996、`site=entry` agg
  17217，均 errors=0，证明 freeze/stability/entry 断言在真实负载上活跃。

## 5. Task 5 — SC override 验证（契约 §8b）

### 5.1 静态核对（vendored `ct_idu_rf_dp.v`）

生成块在 `UISA_P2C_SWITCH` 分支对 pipe4 三字段使用同一 legacy 域谓词
`pipe4_decd_atomic && (pipe4_decd_inst_type == 2'b01)`，命中时选 legacy
`pipe4_decd_*`，否则选 mapper `uop`；谓词不依赖 mux 后/mapper 输出：

```
L3931 assign uisa_p2c_p4_final_fence_mode[3:0] = (pipe4_decd_atomic && (pipe4_decd_inst_type == 2'b01)) ? pipe4_decd_fence_mode[3:0] : uisa_p2c_p4_uop_fence_mode[3:0];
L3932 assign uisa_p2c_p4_final_icc = (pipe4_decd_atomic && (pipe4_decd_inst_type == 2'b01)) ? pipe4_decd_icc : uisa_p2c_p4_uop_icc;
L3934 assign uisa_p2c_p4_final_inst_mode[1:0] = (pipe4_decd_atomic && (pipe4_decd_inst_type == 2'b01)) ? pipe4_decd_inst_mode[1:0] : uisa_p2c_p4_uop_inst_mode[1:0];
```

（谓词在 `rf_dp.v` 出现 3 次，正好 3 个 SC 字段；其余 15 字段 switch
模式直接选 uop，符合 §4 总原则。）并行构建（`UISA_P2C` 无 `_SWITCH`）
三字段直接等于 legacy（L3950/3951/3953），行为中性。

### 5.2 Switch 模式实测

- `ISA_IMAC` 含 `lr.w` + `sc.w`（`smart_run/tests/cases/ISA/ISA_IMAC/
  ct_imac_smoke.s:1818-1825`），为唯一 floor 用例触发 SC。
- `p2cswitch__ISA_IMAC`：`UISA_P2CDET FINAL pipe=4 compares=401 errors=0
  type_viol=0 masked=3`；`p2cparallel__ISA_IMAC` 同为 `masked=3 errors=0`
  （并行/切换均命中 SC 掩蔽 1 拍×3 字段）。
- `ct_idu_uop_p4det.v` 的 SC guard 由专用 legacy 输入派生
  `sc_hit = (legacy_atomic_pred===1'b1) && (legacy_inst_type_pred===2'b01)`，
  且为**永久断言**（不依赖 `cmp_en`）：`guard_* = sc_hit & (final_* !==
  legacy_*)`，违例计入 error items。因此 switch 构建 `masked=3 errors=0`
  直接证明 SC 拍 `final_{fence_mode,icc,inst_mode} === legacy_*`。
- B2 交付（`core/rtl/P2C-B2-REPORT.md`）已证实 `p4map` 对 SC 三字段输出
  确定性 0（非 legacy tag），且 SC guard 对全部 128 `dst_preg` tag 在
  switch 语义下保持 legacy 零错误；B2 mutation 矩阵覆盖 SC 掩蔽位翻转
  （final 翻转→guard error；uop 翻转→不报错但 masked 递增）。
- 全部 P2C 日志 `UISA_P2CDET VIOLATION` / `UISA_P2CPAIR VIOLATION` 均为 0。

结论：§8b 谓词/mux 守卫在真实 switch 构建上验证通过；B3 仍需补建契约
§6 的 2^7 tag 定向扫描 + mux guard/predicate 反转 mutation 定向测试（B2
已在模块级覆盖 guard 语义，系统级定向留 B3）。

## 6. 待办 / 阻塞 / 偏差

1. **GEN 检查模式遗留（需编排/GEN 处置，非手改项）**：默认
   `vendor_surgery.py --check`（`--queue all`）在应用 P2C 后的树上 exit 1
   （3 个共享文件 DRIFT），因 `run_check_all()` 未叠加 P2C 站点；应用态
   逐字节门使用 `--check --queue lsiq`（exit 0）。未修改生成器。
2. **B3 定向覆盖（本 lane 不越界）**：LSU 子状态 replay 定向（含 bar
   entry、全子状态冻结后发射）、双 create 同拍 + 双 issue 同拍、SC 128-tag
   扫描 + mux guard mutation、AMO/fence/cache/store 混合序等，见契约 §6/§7；
   本 lane 仅完成结构基础设施与 floor 实测（各计数器均确认存活）。
3. **未跑项**：`p2conlyparallel` / `p2conlyswitch` 仅加入矩阵可选构建，
   未在本次 floor 跑；默认全矩阵（含 p2a/p2b）未重跑（本 lane 只跑默认
   + P2C floor，2a/2b 回归由既有 signoff 与并行指标 MATCH 6/6 佐证）。
4. **未使用 stub 回退**：B2 模块已 commit `aa2ab09`，未向仓库写 stub。
5. `ct_idu_is_pipe_entry.v` 无改动（P2C 复用 P2B 84-bit sibling，0 新 site）。

## 7. 交付/修改清单

修改（vendored RTL，生成器应用结果，未手改）：
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_dp.v`
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_lsiq.v`
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_lsiq_entry.v`
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_dp.v`
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_top.v`
（`ct_idu_is_pipe_entry.v` emit 后与树内逐字节相同，无 diff）

修改（CI 矩阵）：
- `ci/p2a/run_p2a.sh`
- `ci/p2a/run_signoff.sh`

新增：
- `core/rtl/P2C-B1-REPORT.md`（本文件）

证据日志（工作树/scratch，未提交）：
- `ci/p2a/logs/{result,sim.log,sim_build.log}`（`p2cparallel__*`、
  `p2cswitch__*`、`sim_build_p2c*`、新的 `default__*` / `result_default__*`）
- `/home/yanlu/gentmp/b1/{floor_p2c.log,default_floor.log,
  evidence_summary.txt,tables.md,smoke_p2c.log}`

## 8. 复现命令汇总（含 exit code）

```bash
# T1 应用 + 校验
python3 core/generator/vendor_surgery.py --emit --queue lsiq \
  --out C910_RTL_FACTORY/gen_rtl/idu/rtl                       # rc 0
python3 core/generator/vendor_surgery.py --check --queue lsiq   # rc 0 (6/6 byte-identical)
# 默认 --check（旧语义）                                        # rc 1 (GEN 检查模式遗留)
# 4 配置 verilator -E token 比较 6 文件                         # 全等 ok=1
# 连续赋值 LHS 保留审计                                         # PASS rc 0

# T2/T3/T4/T5 构建 + floor
TMPDIR=/home/yanlu/gentmp/tmp REBUILD_SIM=1 THREADS=16 SIM_JOBS=10 \
  SIM_TIMEOUT=1800 BUILDS="p2cparallel p2cswitch" \
  ci/p2a/run_p2a.sh hello_world                                 # rc 0 (2/2 PASS)
TMPDIR=/home/yanlu/gentmp/tmp THREADS=16 SIM_JOBS=10 SIM_TIMEOUT=1800 \
  BUILDS="p2cparallel p2cswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER cache_op         # rc 0 (12/12 PASS)
```
