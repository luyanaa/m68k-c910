# Pass 2d Lane B1 — VIQ0/VIQ1 载荷传输结构验证报告

日期：2026-12-31
契约：`core/rtl/INTEGRATION5-CONTRACT.md`（FROZEN v1.0，tag `pass2d-contract-frozen`）§3/§4/§5/§7
生成器：`core/generator/vendor_surgery.py`（GEN 交付 commit `3c854d3`，未手改任何生成块）
B2 译码面：commit `4bc5a6a`（`ct_idu_uop_p6map/p7map/p6det/p7det.v` 真实模块已落地；端口按契约 §5 逐一核对，未修改 B2 模块）
适配器：`core/rtl/ct_idu_uop_rv64.v` FP 分支按协调通知由本 lane 落为 canonical 生产路径（§5.3）

## 0. 结论摘要

| 任务 | 状态 | 关键证据 |
|---|---|---|
| A 生成产物应用到 vendored RTL | ✅ | `--emit --queue viq0` rc 0（8 文件）；`--check --queue viq0/viq1/all` rc 0（14 文件逐字节一致）；纯加法删除行 0 |
| B 默认/既有配置净表硬门 + LHS 驱动审计 | ✅ | token 净表 5 配置 × 8 文件全等 `ok=1`；`p2d_driver_audit.py` PASS rc 0 |
| C 构建矩阵扩展（UISA_P2D / +SWITCH） | ✅ | `run_p2a.sh` 新增 `p2dparallel`/`p2dswitch`（默认矩阵）与 P2D 解析/硬门；`run_signoff.sh` 同步 |
| D 构建 + 仿真冒烟（真实 B2 模块） | ✅ | `p2dparallel`/`p2dswitch` 构建 rc 0；hello_world + ISA_FP + p2d_viq_fp_stress 6/6 PASS |
| E 结构配对断言（transport pairing） | ✅ | 两队列 14 站点（viq0 含 `vdiv_gate`）`errors=0`、`count` 聚合全正（`q9_corner_obs` 观测性 0）；`UISA_P2DPAIR VIOLATION`=0 |
| F B2 接口就绪 + 适配器 seam | ✅ | 真实 B2 模块零改口直接落入生成 `rf_dp` 接线，lint parallel/switch rc 0 `%Error`=0；RTL 适配器 90/90 live 行与冻结模型一致 |
| G Q8 `cnt==7` 双 create 观测表征 | ✅（观测到 0） | `UISA_P2D_Q9 ... trig=0 conflict=0 cnt9=0`（两队列 × 两构建 × 三用例）；如实报告未触发，见 §4 |
| H 本报告 | ✅ | `core/rtl/P2D-B1-REPORT.md` |

未写 B2 真实模块、未改契约、未改生成器（冻结）、未提交 commit。B2 落地前曾用 `/tmp` 临时
stub 做早期 lint；B2 commit `4bc5a6a` 后已切换到真实模块并重建仿真器（§5.2），临时 stub
不在仓库中。

## 1. 生成产物应用与硬门

### 1.1 应用命令与结果

所有命令在 `/home/yanlu/m68k-c910` 执行。

```bash
python3 core/generator/vendor_surgery.py --emit --queue viq0 \
  --out C910_RTL_FACTORY/gen_rtl/idu/rtl
# exit 0; WROTE 8 文件（sites 数）：
#   ct_idu_is_dp.v (38) / ct_idu_is_pipe_entry.v (10) /
#   ct_idu_is_viq0.v (22) / ct_idu_is_viq0_entry.v (6) /
#   ct_idu_is_viq1.v (22) / ct_idu_is_viq1_entry.v (6) /
#   ct_idu_rf_dp.v (92) / ct_idu_top.v (29)
```

应用后 `git diff --numstat C910_RTL_FACTORY`（全部为 `UISA_P2D` ifdef 内加法，删除行 0）：

```
302/0   ct_idu_is_dp.v
796/0   ct_idu_is_viq0.v
170/0   ct_idu_is_viq0_entry.v
767/0   ct_idu_is_viq1.v
170/0   ct_idu_is_viq1_entry.v
368/0   ct_idu_rf_dp.v
71/0    ct_idu_top.v
```

`ct_idu_is_pipe_entry.v` 无 P2D 新站点（复用 P2B 84-bit sibling），emit 产物与树内现有
文件逐字节相同（0 diff）。

### 1.2 生成器校验闭合

```bash
python3 core/generator/vendor_surgery.py --check --queue viq0   # exit 0, 8 文件 byte-identical
python3 core/generator/vendor_surgery.py --check --queue viq1   # exit 0, 8 文件 byte-identical
python3 core/generator/vendor_surgery.py --check --queue all    # exit 0, 14 文件 byte-identical
```

⚠ **已知入口语义（未手改生成器）**：在已应用 P2D 的树上执行
`python3 core/generator/vendor_surgery.py --check --queue lsiq` 得 **exit 1**
（`ct_idu_is_dp.v / rf_dp.v / top.v` DRIFT），因为 `--queue lsiq` 使用
`build_lsiq_final_sites()`（P2C 最终表，不含 P2D 站点）。这是 GEN 交付的入口设计
（GEN 报告 §6.1 当时仅在未应用 P2D 的树上验证该入口）；应用态逐字节硬门由
`--check --queue all`（`build_viq_final_sites()` = P2C+VIQ 最终表）覆盖，且 rc 0 同时
校验 P2C 6 文件与 VIQ 8 文件。未修改冻结生成器。

### 1.3 Token 净表逐位一致硬门（默认/shadow/p2b/p2c）

对 8 个触及文件比较当前树与 `HEAD` 基线在 5 个**不含 `UISA_P2D`** 的配置下的
`verilator -E` 归一化 token 流（去注释/`\`line`/空行）：

```bash
python3 /tmp/opencode/p2d_token_identity.py
# exit 0:
TOKEN_IDENTITY cfg=none ok=1
TOKEN_IDENTITY cfg=SHADOW ok=1
TOKEN_IDENTITY cfg=SHADOW_P2 ok=1
TOKEN_IDENTITY cfg=SHADOW_P2_P2B ok=1
TOKEN_IDENTITY cfg=SHADOW_P2_P2B_P2C ok=1
```

即 default / shadow / 2a / 2b / 2c 配置的预处理网表与改动前 token 级逐位一致
（P2D 加法全部在新 `ifdef UISA_P2D` 分支内，legacy `else` 行逐字保留）。

### 1.4 LHS 驱动审计

沿用 `driver_audit.py` 连续赋值 LHS 保留检查，新增 `ci/p2a/p2d_driver_audit.py`
（8 文件 × baseline/shadow/p2dparallel/p2dswitch）：

```bash
python3 ci/p2a/p2d_driver_audit.py
# exit 0:
# OK ... (8 files) baseline continuous-assign LHS preserved in all 3 defined configs
# AUDIT PASS: no baseline continuous-assign drivers lost in 3 P2D configs
```

## 2. 构建矩阵扩展

### 2.1 修改文件

- `ci/p2a/run_p2a.sh`
  - 新增构建（默认矩阵）：
    - `p2dparallel` = `UISA_SHADOW + UISA_P2 + UISA_P2B + UISA_P2C + UISA_P2D`
    - `p2dswitch` = 上述 + `UISA_P2_SWITCH + UISA_P2B_SWITCH + UISA_P2C_SWITCH + UISA_P2D_SWITCH`
    - 默认 `builds=(default p2parallel p2switch p2bparallel p2bswitch p2cparallel p2cswitch p2dparallel p2dswitch)`
  - `build_need_p2d()` / `build_need_p2/p2b/p2c` 组合继承；`p2_extra_files()` 注入
    `ct_idu_uop_{p6map,p7map,p6det,p7det}.v`；缺文件时 `SKIP-NOT-IMPLEMENTED`
    （文件在且构建失败则硬 FAIL，沿用 2c 语义）。
  - 新增 `parse_p2d_det()`（`UISA_P2DDET FINAL pipe=6|7 compares= errors= type_viol=`，
    多实例 SUM）与 `p2d_pair_check()`（`UISA_P2DPAIR FINAL queue=viq0|viq1 pipe=6|7
    site=... count= errors=...`，按 `queue/site` 检查必需站点齐全且 errors=0）。
  - 逐用例硬门（P2D 构建）：两 pipe detector FINAL 必报、`errors=0`、`type_viol=0`、
    无 `UISA_P2DDET VIOLATION`；两队列 14 站点齐全且 `errors=0`、无
    `UISA_P2DPAIR VIOLATION`。
  - 矩阵聚合硬门：两队列配对站点聚合 `count>0`（`q9_corner_obs` 观测性除外，
    `vdiv_gate` 仅 viq0）；detector 聚合 `compares` p6/p7 均 >0。
- `ci/p2a/run_signoff.sh`：`DEFAULT_BUILDS` 追加 `p2dparallel p2dswitch`。

未改 `smart_run/logical/filelists/*`（UISA_P2D 为编译期 ifdef，文件列表无需新增；
B2 模块由 `run_p2a.sh` 额外文件机制注入，与 2a/2b/2c 同构）。

### 2.2 构建 + 仿真冒烟（真实 B2 模块）

B2 commit `4bc5a6a` 已落地真实 `p6map/p7map/p6det/p7det`，本 lane 未写任何 B2
stub 进仓库（早期 `/tmp` 临时 stub 已不参与最终构建/仿真）。构建产物：

```
ci/p2a/logs/sim_build_p2dparallel.log  (Verilator -cc + make exit 0)
ci/p2a/logs/sim_build_p2dswitch.log    (Verilator -cc + make exit 0)
smart_run/work/obj_dir_p2dparallel/Vtop
smart_run/work/obj_dir_p2dswitch/Vtop
```

```bash
TMPDIR=/home/yanlu/gentmp/tmp REBUILD_SIM=1 THREADS=16 SIM_JOBS=10 \
  SIM_TIMEOUT=3600 BUILDS="p2dparallel p2dswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_FP p2d_viq_fp_stress
# exit 0; 6/6 PASS
```

| build | case | result | p2ddet p6 | p2ddet p7 | p2bdet p0/p1 | p2cdet p3/p4 |
|---|---|---|---:|---:|---|---|
| p2dparallel | hello_world | PASS | 0/0/0 | 0/0/0 | 1306/0/0, 731/0/0 | 475/0/0, 358/0/0 |
| p2dparallel | ISA_FP | PASS | 810/0/0 | 219/0/0 | 4943/0/0, 2106/0/0 | 16/0/0, 9/0/0 |
| p2dparallel | p2d_viq_fp_stress | PASS | 502/0/0 | 297/0/0 | 323/0/0, 133/0/0 | 0/0/0, 1/0/0 |
| p2dswitch | hello_world | PASS | 0/0/0 | 0/0/0 | 1306/0/0, 731/0/0 | 475/0/0, 358/0/0 |
| p2dswitch | ISA_FP | PASS | 810/0/0 | 219/0/0 | 4943/0/0, 2106/0/0 | 16/0/0, 9/0/0 |
| p2dswitch | p2d_viq_fp_stress | PASS | 502/0/0 | 297/0/0 | 323/0/0, 133/0/0 | 0/0/0, 1/0/0 |

（每格 `compares/errors/type_viol`，多实例 SUM。）全部 P2D/既有检测器
`errors=0`、`type_viol=0`；6 份 P2D sim log 中 `UISA_P2DDET VIOLATION` 与
`UISA_P2DPAIR VIOLATION` 计数均为 0。`p2bdet p0/p1 errors=0` 同时佐证 §2.6
p0map/p1map `fn==FMV_F_X` 判别式修正在 canonical FP 载荷下无回归。

## 3. 结构配对验证（transport pairing）

`UISA_P2DPAIR FINAL` 多实例聚合（tb 双实例，每条站点含 1 条有效行 + 1 条全零行，
SUM 后如下）。`p2dparallel` 与 `p2dswitch` 计数**逐项完全相同**（切换仅在 RF mux
`final` 选择处不同，传输/配对路径同源）。

### 3.1 每队列 × 站点聚合 count（errors 全 0）

| site | viq0 AGG | viq1 AGG |
|---|---:|---:|
| is_mux | 1388 | 520 |
| bypass_src | 1388 | 520 |
| create | 1388 | 520 |
| entry | 1558 | 568 |
| freeze | 122579 | 108675 |
| stable | 14483 | 3185 |
| issue | 1312 | 516 |
| bypass | 412 | 67 |
| replay | 4 | 7 |
| q9_corner_obs | 0 | 0 |
| lch_rdy_hold | 1312 | 516 |
| dlb_cnt | 2236 | 841 |
| stall_hold | 651 | 205 |
| vdiv_gate | 829 | —（viq1 无 VDIV） |
| flush_cnt | 1308 | 1308 |

- 全部站点 `errors=0`（两构建、三用例逐例均 0）；`q9_corner_obs` 为契约 §3.4
  允许的信息性站点（count=0，errors 固定 0，观测计数走 `UISA_P2D_Q9` 行，见 §4）。
- 逐用例分布（`p2dparallel`，与 `p2dswitch` 相同）：hello_world 无 FP 流量故仅
  `flush_cnt=181/队列`；ISA_FP 命中 viq0/viq1 全部核心站点（viq0 issue 810、bypass 374、
  replay 4、vdiv_gate 1；viq1 issue 219、bypass 57、replay 0）；定向
  `p2d_viq_fp_stress` 命中 viq0 issue 502 / vdiv_gate 828、viq1 issue 297 / replay 7。
  聚合后两队列 required 站点 count 全部 >0（矩阵硬门 `rc=0`）。
- `issue` 旁路/入口拆分：viq0 agg 1312 = via_bypass 412 + via_entry 900；
  viq1 agg 516 = via_bypass 67 + via_entry 449。
- `vdiv_gate` 仅在 viq0/pipe6（`VDIV && vfpu_idu_vdiv_busy` 禁止 create0 bypass）；
  `bypass_src` 验证 `dp_viq0/1_bypass_p2d === ungated is_viq0/1_create0_p2d`（逐拍，
  与 is_mux 同 count）。
- `flush_cnt` 覆盖双 flush 域（`rtu_idu_flush_fe/is` + `rtu_yy_xx_flush`）；下一拍
  `entry_cnt==0` errors=0。
- `dlb_cnt` 验证 `ctrl_entry_cnt_updt_vld/val` 与 legacy create/pop-dlb 公式逐位一致。
- `stall_hold` 验证 `ctrl_viq*_stall`（MTVR/vdiv stall）期间 `entry_ready==0`。
- `replay`（per-entry sticky proxy，frz_clr/vld&frz 观测）两队列均实测 >0：viq0 4
  （来自 ISA_FP 的 launch-fail），viq1 7（来自定向 stress 的 MFVR/pipe1 mult stall
  交错）。无断言失效。
- 全部配对逻辑在 `UISA_P2D` ifdef 内、纯观测/断言，不改功能；生成块带
  DO-NOT-EDIT marker。

## 4. Q8（`cnt==7` 双 create）观测表征

每队列 3 个 32-bit 纯观测计数器由 GEN 导出并已编译通过：
`uisa_p2d_viq{0,1}_q9_trig_cnt`（`!flush && cnt==7 && create0_en && create1_en`）、
`q9_conflict_cnt`（同拍 `create0_in & create1_in != 0`）、`q9_cnt9_cnt`（`cnt==9`）。
FINAL 日志导出格式：

```
UISA_P2D_Q9 queue=viq{0,1} pipe={6,7} trig=<n> conflict=<n> cnt9=<n>
```

实测（两队列 × `p2dparallel`/`p2dswitch` × hello_world/ISA_FP/定向 stress，
含 16×fdiv/fsqrt 连续 PIPE6 填充尝试）：

```
UISA_P2D_Q9 queue=viq0 pipe=6 trig=0 conflict=0 cnt9=0
UISA_P2D_Q9 queue=viq1 pipe=7 trig=0 conflict=0 cnt9=0
```

**如实结论**：本 lane 的 FP-heavy 负载（含 ISA_FP 与密集 fdiv/fsqrt PIPE6 填充压力）
在仿真中**未观测到** `cnt==7` 同拍双 create（trig=0），亦无同 entry 冲突（conflict=0）
或 `cnt==9` 预测 full 丢失态（cnt9=0）。按契约 §3.4 该边角为结构可达的实现缺陷、
本 pass 仅观测不修不掩蔽；计数器存在性已由 grep + 真实 lint/仿真编译双证，报告不将
零命中表述为“结构不可达”。contract §7.2 的 B3 `p2d_q9_corner` 定向构造（填满 VIQ0
至 7 entry + 同 packet 双 create）与 legacy-vs-switch 逐拍一致性仍属 B3 范围；
`q9_corner_obs` 站点在 `run_p2a.sh` 中按信息性站点处理（不要求 count>0、errors 恒 0）。

## 5. B2 接口就绪与适配器 seam

### 5.1 生成 `rf_dp` 接线对契约 §5 端口规格

- mapper 端口：`ct_idu_uop_p6map/p7map` 实例化使用 `p2bx(rf_pipe{6,7}_p2b[83:0])`、
  `vsew(rf_pipe{6,7}_data[VIQ{0,1}_VSEW-1:VIQ{0,1}_VSEW-2])`，输出 8 路与
  `type_viol`；与 §5.1 完全一致。
- detector 端口：`ct_idu_uop_p6det/p7det` 实例化 8 字段 `legacy_/uop_/final_` 三总线 +
  `type_viol` + `clk/cpurst_b/flush/issue_vld` + 三计数输出；`issue_vld =
  ctrl_rf_pipe{6,7}_inst_vld`，`flush = rtu_idu_flush_fe || rtu_idu_flush_is`；与
  §5.2 完全一致（B2 真实模块零改口直接编译通过）。
- top 接线：`ctrl_rf_pipe6/7_inst_vld` 新增端口在 `ct_idu_top` 接
  `idu_vfpu_rf_pipe6/7_gateclk_sel`（`ct_idu_rf_ctrl.v:1460` 等
  `= ctrl_rf_pipe6/7_inst_vld`，定义一致）；`rf_pipe6_p2b`/`rf_pipe7_p2b` 在
  `rf_pipe{6,7}` 时钟 / `viq{0,1}_xx_issue_en` 使能下捕获 p2d issue read payload；
  switch mux 在 decoder 输出边界逐字段切换 `final`（parallel 保持 legacy decoder，
  switch 切 mapper，`vm_bit` 同拍切 `ext_func[8]`）。
- 静态 Lint（真实 B2 模块 + 当前 vendored 树）：

```bash
# p2dparallel 定义集（SHADOW+P2+P2B+P2C+P2D），全部 core/rtl/ct_idu_uop_*.v
# exit 0; %Error=0
# p2dswitch（再加 P2_SWITCH/P2B_SWITCH/P2C_SWITCH/P2D_SWITCH）
# exit 0; %Error=0
```

日志：`/tmp/opencode/p2d_b1_lint_real_parallel.log` / `..._switch.log`。

### 5.2 临时 stub → 真实 B2 模块切换说明

- B2 commit 前，为并行推进 lint 使用过 `/tmp/opencode/p2d_b1_stubs/` 下临时
  `p6map/p7map/p6det/p7det`（端口严格按 §5，仓库外）；B2 commit `4bc5a6a` 落地后，
  真实模块覆盖 `core/rtl/`，本 lane 全部最终构建/仿真/lint 均使用**真实 B2 模块**，
  临时 stub 已不在仓库（仅留 `/tmp` 备查）。未修改任何 B2 模块。
- B2 穷举证明基于冻结 golden adapter 模型；协调通知明确本 lane 负责让
  `ct_idu_uop_rv64.v` FP 路径具备 canonical 生产能力。

### 5.3 `ct_idu_uop_rv64.v` FP 分支（canonical 生产路径）

按契约 §2.1/§2.2/§2.3 实现 live 标量 FP 的 P2DX 载荷：
`op_class=FP`、`function_id` 34 操作 FP 子命名空间（`UISA_FN_*`）、
`operand_size` 由 `op[26:25]` 派生 B16/B32/B64、`ext_func[8:0] =
{7'b0, op[25], op[19:15], op[14:12]}`、`attributes=0`（清除 UNSUPPORTED）、
`result_mode=NONE`/`imm=0`/`imm_kind=NONE`/`pc_src=0`；并移除了旧逻辑中把非
`fmv.f.x` FP 行 `operand_size` 强清零为 B8 的覆盖（否则 mapper 对 FP 算术行全部
`type_viol`）。验证：

- 以 `uisa_fp_adapter.py` 90 个 live `(fn, opsz)` 代表 opcode 驱动 RTL 适配器
  （iverilog），逐字段比对 `luop` canonical 字段：`RV64_FP_CHECK rows=90 errors=0`；
  `uisa_fp_adapter.py --selfcheck` rc 0（`pipe6_rows=58 pipe7_rows=84
  pipe_row_instances=142 union_rows=90 ops=34 adapter_patterns=90 fn_collisions=0
  payload_width=84 max_used_bitlen=31 luop_width=162`）。
- 端到端：真实 B2 mapper/detector + 真实 adapter 在 `ISA_FP`（p6 810 拍 / p7 219 拍）
  与定向 stress（p6 502 / p7 297）上 `errors=0 type_viol=0`；p0/p1 消费者
  （§2.6 `fn==FMV_F_X` 判别式）detector 大样本 `errors=0 type_viol=0`。
- 残余 seam（供 B3/后续）：B2 的 1.74M 穷举 harness 以 golden adapter 模型作为
  上游；本 lane 只对 90 个 live 代表 opcode 做了 RTL adapter 与模型逐字段等价比对，
  未重跑 RTL adapter 全空间穷举（属 B2 已声明的证明边界；本 lane 未改 B2 证据）。

## 6. 偏离 / 限制 / 待办

1. **`--check --queue lsiq` 在 P2D 树上 exit 1**：GEN 入口 `run_check_lsiq` 仅
   `build_lsiq_final_sites()`（不含 P2D 站点），应用态请用 `--check --queue all`
   （rc 0，覆盖 14 文件）。生成器冻结，未手改。
2. **Q8 观测 0 命中**：见 §4；计数器存在且编译/仿真运行正常，B3 `p2d_q9_corner`
   定向尝试与逐拍等价未跑。
3. **B2 穷举与 RTL adapter 边界**：B2 证据依赖 golden adapter 模型；本 lane 完成
   RTL 适配器 90 行代表比对 + 仿真零误差，未重跑 RTL-adapter 全量穷举。
4. **本 lane 未跑项（B3 范围）**：完整回归矩阵（含 default/shadow/p2a/p2b/p2c 全
   用例）、tracecmp、shadow 5/5、`p2d_*` 其余定向用例（fp_matrix/fp_convert/
   fp_fma_chain/viq_fill/viq_dlb/vdiv_busy/q9_corner）。本 lane gate = 结构配对 +
   传输冒烟 + 静态硬门。
5. **`p2donly*` 构建未加入**：契约 §7.1 明确 p2donly 不纳入默认矩阵（P2D 依赖
   P2B sibling/投影），故仅新增 `p2dparallel`/`p2dswitch` 组合构建。
6. `run_p2a.sh` 的 P2D 聚合 gate 按信息性处理 `q9_corner_obs`（不要求 count>0）。

## 7. 交付 / 修改清单

修改（vendored RTL，生成器应用结果，未手改）：
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_dp.v` (+302/0)
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_viq0.v` (+796/0)
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_viq0_entry.v` (+170/0)
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_viq1.v` (+767/0)
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_viq1_entry.v` (+170/0)
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_dp.v` (+368/0)
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_top.v` (+71/0)
（`ct_idu_is_pipe_entry.v` emit 后与树内逐字节相同，无 diff）

修改（CI 矩阵）：
- `ci/p2a/run_p2a.sh`
- `ci/p2a/run_signoff.sh`

修改（适配器 canonical 生产能力，协调通知归属本 lane）：
- `core/rtl/ct_idu_uop_rv64.v`

新增：
- `ci/p2a/p2d_driver_audit.py`
- `smart_run/tests/cases/p2d_viq_fp_stress/p2d_viq_fp_stress.s`
- `core/rtl/P2D-B1-REPORT.md`（本文件）

证据日志（工作树/scratch，未提交）：
- `ci/p2a/logs/sim_build_p2d{parallel,switch}.log`
- `ci/p2a/logs/{p2dparallel,p2dswitch}__{hello_world,ISA_FP,p2d_viq_fp_stress}.sim.log`
- `ci/p2a/logs/result_p2d*`
- `/tmp/opencode/p2d_b1_table.txt`、`/tmp/opencode/p2d_b1_smoke4.log`、
  `/tmp/opencode/p2d_b1_lint_real_{parallel,switch}.log`、
  `/tmp/opencode/p2d_b1_stubs/`（早期临时 stub 与 90 行 RTL adapter 检查，仓库外）

## 8. 复现命令汇总（含 exit code）

```bash
# 应用 + 闭合
python3 core/generator/vendor_surgery.py --emit --queue viq0 \
  --out C910_RTL_FACTORY/gen_rtl/idu/rtl                       # rc 0
python3 core/generator/vendor_surgery.py --check --queue viq0   # rc 0 (8 files)
python3 core/generator/vendor_surgery.py --check --queue viq1   # rc 0 (8 files)
python3 core/generator/vendor_surgery.py --check --queue all    # rc 0 (14 files)
# --check --queue lsiq (P2D 树上预期 drift)                      # rc 1

# 硬门
python3 /tmp/opencode/p2d_token_identity.py                     # rc 0 (5/5 ok=1)
python3 ci/p2a/p2d_driver_audit.py                              # rc 0 (AUDIT PASS)
python3 core/generator/uisa_fp_adapter.py --selfcheck           # rc 0

# 构建 + 冒烟（真实 B2 模块）
TMPDIR=/home/yanlu/gentmp/tmp REBUILD_SIM=1 THREADS=16 SIM_JOBS=10 \
  SIM_TIMEOUT=3600 BUILDS="p2dparallel p2dswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_FP p2d_viq_fp_stress                           # rc 0 (6/6 PASS)

# 真实模块 lint
# p2dparallel/p2dswitch 定义集 Verilator --lint-only            # rc 0, %Error=0
```
