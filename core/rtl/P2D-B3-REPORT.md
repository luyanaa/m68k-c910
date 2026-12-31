# Pass 2d Lane B3 — Pass 2d 收口验证报告（定向覆盖 + 矩阵 + parity + trace + Q8/Q9 + seam）

日期：2026-12-31
契约：`core/rtl/INTEGRATION5-CONTRACT.md` v1.0（FROZEN，tag `pass2d-contract-frozen`）§0/§2/§3/§4/§5/§6/§7
前序：GEN ✅（`3c854d3`）/ B1 ✅（`37d4c51`，`core/rtl/P2D-B1-REPORT.md`）/ B2 ✅（`4bc5a6a`，`core/rtl/P2D-B2-REPORT.md`）
本 lane：B3（Pass 2d 最终收口；无 commit）
基线状态：当前 HEAD `4b85506`；收口证据运行期间工作树 vendored RTL 为 B1 commit 状态、uISA v0.3（U0）已独立提交（`2cdd3c9`/`4b85506`，`uisa_defs.v` 以 `ifdef UISA_SHADOW` 冻结 v0.2 162-bit/P2B/P2C/P2D 视图）；`git diff core/generated/uisa_defs.v` 在最终证据时为 clean（stable，不属本 lane 修改）。

## 0. 结论摘要

| 任务 | 状态 | 关键证据 |
|---|---|---|
| T1 定向用例（§7.2 全部 7 例 + B1 stress） | ✅ | `p2d_fp_matrix/p2d_fp_convert/p2d_fp_fma_chain/p2d_viq_fill/p2d_viq_dlb/p2d_vdiv_busy/p2d_q9_corner` 全部自检 PASS；p6/p7 detector errors=0/type_viol=0；VIQ pairing errors=0 |
| T2 全回归矩阵（p2dparallel+p2dswitch × 32 用例） | ✅ | 64/64 PASS（`p2dparallel` 32 + `p2dswitch` 32）；`matrix_p2d rc=0`；逐 case `UISA_P2DDET` errors=0/type_viol=0、VIQ pairing errors=0、无 `UISA_P2DDET/P2DPAIR VIOLATION`；日志 `ci/p2a/logs/`、`/tmp/opencode/p2d_b3/matrix_p2d.log` |
| T3 并行 vs 切换 parity（2d analog: 32/32 EQ 扩展) | ✅ | `p2d_parity_check.py` exit 0：32/32 用例 `UISA_MON total_valid` EQ、P2DDET/P2DPAIR 聚合计数与 Q9 观测计数逐用例相等、零 VIOLATION（日志 `/tmp/opencode/p2d_b3/parity.log`）；`MMU`/`p2c_tlb_busy` 的既有 sfence shadow-monitor error_count 2/10 两构建相同 |
| T4 三向 retire tracecmp（legacy/parallel/switch） | ✅ | 15/15 PASS：默认三向 trace 11/11（`ISA_FP` + 全部 8 个 p2d 用例 + hello_world/ISA_IMAC）+ 追加 4 个小 floor（csr/MMU/ISA_THEAD/cache_op）；全部 `ref==switch==parallel retire streams identical`（`tracecmp rc=0` / `tracecmp_extra rc=0`，日志 `/tmp/opencode/p2d_b3/tracecmp*.log`） |
| T5 Q8（`cnt==7` 双 create）最终处置 | ✅（观察 0 命中 + 结构/类型分布论证，按 oracle Q8 observation-only） | 定向 `p2d_q9_corner` + B1 stress + 矩阵全部用例 `trig=conflict=cnt9=0`；legacy/switch 观测一致；RTL 分析见 §3.5 |
| T6 RTL-adapter seam 闭合评估 | ✅（**已闭合 decoder 域**，2 非 FP accepted 差异登记） | 以真实 `ct_idu_uop_rv64` 上游重跑 B2 878,140 向量：mapper↔legacy `err=tvmis=safe=0`，live 行 58/84 全覆盖，det compares 100,897/117,831 errors=0；adapter 与 golden 模型 2/878,140 差异为非 FP SYSTEM/BARRIER（dom7 cls8） |
| T7 P2DDIV 死域登记最终一致性 | ✅ | 新鲜重跑 `run_p2d_exhaustive.sh` PASS；`divergence_rows.txt` 8,963 行 sha256 `d084d719...` 与 B2 报告逐字节一致；class 1–13 覆盖 §2.5 全字段 |
| T8 非回归证据 | ✅ | token identity 5/5 ok（对 pre-2D `37d4c51^`）；driver audit PASS；非回归矩阵 p2/p2b 4 构建×floor9 36/36 PASS（rc=0）、p2c 2 构建×floor9+p2c5 28/28 PASS（rc=0）；shadow 5/5 error=0 violations=0（+shadow ISA_FP 9015/0/0）；baseline 2/2 PASS；floor 7/7 PASS；8 个 shadow 配置 floor9 `UISA_MON`/P2DET 计数全等（P2BDET 6 构建、P2CDET 4 构建全等）、errors/tv=0；见 §3.8 |
| T9 收口报告 | ✅ | 本文件 |

未修改 vendored RTL、generator、B2 mapper/detector、契约核心；未提交 commit。CI 仅增量修改 `ci/p2a/run_p2a.sh`（`case_info` 追加 7 个 `p2d_*` 路径映射）并新增 `p2d_parity_check.py`、`run_p2d_trace_cmp.sh`（2c-B3 同构）。

## 1. 新增/修改交付物

新增测试用例（纯 RV64 自检 asm，`TEST_EXIT`/`TEST_FAIL` 机制；全部在 `smart_run/tests/cases/`）：

| 文件 | 用途 |
|---|---|
| `p2d_fp_matrix/p2d_fp_matrix.s` | T1：H/S/D × OP-FP/FMA × rm/fmt；fadd/fsub/fmul/fdiv/fsqrt/fsgnj* / fmin/fmax/feq/flt/fle/fclass / FMA 四变体；H/S/D 全格式边界（±0/subnormal/inf/NaN）；静态 `rne/rtz/rdn/rup/rmm` 与动态 `fcsr.frm` 五模式循环 |
| `p2d_fp_convert/p2d_fp_convert.s` | T1：`fcvt.{w,wu,l,lu}.{h,s,d}`、`fcvt.{h,s,d}.{w,wu,l,lu}`、跨格式 `fcvt.{s.d/d.s/s.h/h.s/d.h/h.d}`、`fmv.*.x`/`fmv.x.*`、`fclass.{h,s,d}` 全 10 类、`feq/flt/fle` H/S/D（含 NaN unordered）；非法 FP 边界（illegal rm funct3=5 + `.word 0xffffffff`）经 mtvec trap handler 校验 trap 计数=2；dead-fcvt divergence 说明见用例头注释 |
| `p2d_fp_fma_chain/p2d_fp_fma_chain.s` | T1：H/S/D 长依赖 FMA 链（VMLA forward/freeze replay）、FMA 四变体、FMV/MTVR（`fmv.{h,w,d}.x`/`fmv.x.*`）与 pipe1 mult/div 交错（`ctrl_viq*_stall`/lch_rdy sideband hold） |
| `p2d_viq_fill/p2d_viq_fill.s` | T1：8 entry 队列填充压力；14-deep VIQ0/12-deep VIQ1（pipe7-only convert）依赖链；fdiv/fsqrt 长延迟 source 的依赖消费者链（freeze/stable/replay）；空队 bypass 路径；独立 burst 双 create/entry 路径 |
| `p2d_viq_dlb/p2d_viq_dlb.s` | T1：PIPE6-only（fdiv/fsqrt）+ PIPE7-only（fcvt）+ flexible PIPE67（fadd/fmul/fma）4-slot 混合流；DLB 双队列均衡/跨队 create-entry 广播；结果自检 |
| `p2d_vdiv_busy/p2d_vdiv_busy.s` | T1：H/S/D 背靠背 fdiv/fsqrt 12 轮（VDIV busy 阻塞 x_rdy/bypass），精确结果自检 + 依赖消费者链 |
| `p2d_q9_corner/p2d_q9_corner.s` | T1/T5：Q8（`cnt==7` 双 create）定向尝试：依赖 parked entries + 密集直行 PIPE6 fdiv/fsqrt 流、flexible PIPE67 prelude + 密集 PIPE6 流、单/双 create 混合 packet；结果自检；命中由 `UISA_P2D_Q9` 计数器观测 |

CI/脚本（2c-B3 同构增量）：

| 文件 | 说明 |
|---|---|
| `ci/p2a/run_p2a.sh` | 仅在 `case_info()` 追加 7 个 `p2d_*` 用例路径映射（其余逻辑零改动；B1 已加入 p2dparallel/p2dswitch 构建与 P2D 解析/硬门） |
| `ci/p2a/p2d_parity_check.py` | p2dparallel vs p2dswitch 全矩阵 workload parity + 零违例硬门：`UISA_MON` total_valid/error_count、`UISA_P2DDET` 每 pipe compares/errors/type_viol、`UISA_P2DPAIR` 每 queue/site count/errors、`UISA_P2D_Q9` trig/conflict/cnt9 全部逐用例相等；无 VIOLATION 行 |
| `ci/p2a/run_p2d_trace_cmp.sh` | Pass 2d 三向 retire trace 比对（ref=legacy / par=p2dparallel / sw=p2dswitch；`trace_diff.py` RET 流精确比对） |
| `core/rtl/P2D-B3-REPORT.md` | 本报告 |

证据日志（工作树，未提交）：`ci/p2a/logs/`（矩阵 sim/result、parity、tracecmp）、`/tmp/opencode/p2d_b3/`（RTL adapter exhaustive、B2 重跑、token identity、driver audit、q9 probes）、`/home/yanlu/gentmp/`。

## 2. 契约条款对照（§3.3/§4/§6/§7）

- **§7.2 定向用例清单**：7 个 `p2d_*` 定向用例全部交付并 PASS（§3.1）；B1 stress 亦纳入矩阵。
- **§4 等价语义**：8 路输出全比对、无掩蔽；矩阵 `UISA_P2DDET` 每 case `errors=0 type_viol=0`；live 行零 mismatch 由 B2 穷举 + 本 lane RTL-adapter 上游重跑双证（§3.6）。
- **§3.4 Q8/Q9**：定向 `p2d_q9_corner` + B1 stress + 全部矩阵用例观测 `q9_trig=0 conflict=0 cnt9=0`（legacy/switch 一致）；未修 RTL、未加门控；最终处置与结构/类型分布论证见 §3.5。
- **§6 证明架构**：B2 穷举/变异/invariance/fuzz 由 B2 报告给出；本 lane 重跑穷举与 P2DDIV（§3.7）并以真实 RTL adapter 上游重跑同一 878,140 向量基线（§3.6）。
- **§7.1 构建矩阵**：p2dparallel/p2dswitch 默认矩阵构建 + default/shadow/p2/p2b/p2c 非回归（§4）。
- **§2.5 死 vector/dead scalar**：P2DDIV 8,963 行逐行表重新生成并校验 sha 一致（§3.7）；vector tie-off 证据引用不变（`id_decd.v:2839,794`、`pipe6_decd.v:478`/`pipe7_decd.v:485`、`cp0_regs.v:2589-2591,2614`、`golden_rv64.py:2179-2255`），仍登记为不可达覆盖缺口，不做 vector 等价声明。

## 3. 逐任务证据

### 3.1 T1 定向用例（7 例）

全部在 `run_p2a.sh` 的 `p2dparallel`/`p2dswitch` 构建下运行；自检 `TEST PASS`；`UISA_P2DDET` p6/p7 `errors=0 type_viol=0`；`UISA_P2DPAIR` 全站点 `errors=0`。逐用例计数见 §4.3 矩阵表与日志 `ci/p2a/logs/p2d{parallel,switch}__p2d_*.sim.log`。

- `p2d_fp_matrix`：覆盖 live 标量 FP decode 的算术/符号/比较/分类/FMA 行与 H/S/D 格式边界、静态/动态舍入模式；所有断言自检 PASS。
- `p2d_fp_convert`：覆盖全部 `fcvt.*` 方向（含跨格式）、`fmv`、`fclass`、`feq/flt/fle` 与 NaN unordered；两个非法 FP 边界经 trap handler 计数=2 PASS。
- `p2d_fp_fma_chain`：H/S/D 依赖 FMA 链（16/32/16 深）+ FMA 四变体 + FMV/MTVR 与 mult/div 交错；PASS。
- `p2d_viq_fill`：VIQ0/VIQ1 >8 深依赖链、长延迟 source 消费者链、dense burst/bypass；PASS。
- `p2d_viq_dlb`：PIPE6/PIPE7/PIPE67 混合流与 DLB 均衡；PASS。
- `p2d_vdiv_busy`：H/S/D 背靠背 fdiv/fsqrt 12 轮 VDIV busy；PASS。
- `p2d_q9_corner`：见 §3.5；结果自检 PASS、观测计数 0。

### 3.2 T2 最终矩阵

主矩阵为 `p2dparallel` + `p2dswitch` × 32 用例（floor 9 + p2a 4 + p2b 6 + p2c 5 + p2d 8）共 **64 单元 `PASS`**（`matrix_p2d rc=0`）；逐用例 `UISA_P2DDET p6/p7 errors=0 type_viol=0`、VIQ pairing 全站点 `errors=0`、无 `UISA_P2DDET VIOLATION`/`UISA_P2DPAIR VIOLATION`；矩阵聚合硬门（form_cov/path_cov、p2b/p2c/p2d pairing 正计数、detector compares>0）通过。逐用例结果表见 §4.3；命令/退出码见 §4.1。非回归构建（default/p2/p2b/p2c）矩阵与 baseline/floor/shadow 结果见 §3.8。

### 3.3 T3 并行/切换 parity

`python3 ci/p2a/p2d_parity_check.py <32 cases>` exit 0，`P2D PARITY CHECK PASS: 32 cases; total_valid parity, counters parity and zero detector/pairing violations`。逐用例校验：同一用例在 `p2dparallel` 与 `p2dswitch` 日志中 `UISA_MON total_valid/error_count/divergence` 相等、`UISA_P2DDET FINAL` 每 pipe `compares/errors/type_viol` 聚合相等且 errors=0/type_viol=0、`UISA_P2DPAIR FINAL` 每 queue/site `count/errors` 聚合相等且 errors=0、`UISA_P2D_Q9` trig/conflict/cnt9 相等；无 VIOLATION 行。32/32 `EQ/PASS`（`total_valid` 逐项相等，见 §4.3）。`MMU` 与 `p2c_tlb_busy` 的 `UISA_MON error_count=2/10` 为既有 S-mode `sfence.vma` shadow-monitor 误报，两构建计数相同并如实报告（与 2c-B3 同因）。

### 3.4 T4 三向 tracecmp

命令/退出码见 §4.1。默认三向 trace 集 11/11 PASS（`ref == switch == parallel` retire stream 逐条一致，`tracecmp rc=0`）：hello_world(2325 RET)、ISA_IMAC(1947)、ISA_FP(5346)、p2d_fp_matrix(390)、p2d_fp_convert(374)、p2d_fp_fma_chain(312)、p2d_viq_fill(145)、p2d_viq_dlb(206)、p2d_vdiv_busy(198)、p2d_q9_corner(156)、p2d_viq_fp_stress(802)。追加 4 个小 floor（`tracecmp_extra rc=0`）：csr(71)、MMU(150)、ISA_THEAD(1428)、cache_op(123)，合计 **15/15**。`p2dtracecmp_*_swdiff.log`/`pardiff.log` 无 divergence；构建 `obj_dir_p2dtrace_{ref,par,sw}` sha stamp 校验复用/重建通过。大 floor `ISA_AMO`/`ISA_BARRIER` 未做逐用例 trace（单次仿真极大；由完整矩阵 64/64 PASS、parity 32/32 EQ、detector/pairing 零违例覆盖；契约要求的 `ISA_FP` 已包含在 trace 集内）。

### 3.5 T5 Q8/Q9（`cnt==7` 双 create）最终处置

**契约/oracle 处置**：oracle Q8 裁决为**结构可达的真实 C910 实现缺陷**（不是“上游不可达”），本 pass **不修 RTL、不加门控、不掩蔽**，纯观测计数器（B1 导出 `UISA_P2D_Q9`）与定向表征；等价定义包含该边角下 legacy 与 switch 逐拍一致。

**本 lane 定向用例尝试**：`p2d_q9_corner` 包含三段：(1) `fdiv` 长延迟后 7 级依赖 `fadd`（parked entries）+ 32×双 `fdiv` 直行 PIPE6 流；(2) 4×flexible PIPE67 prelude + 24×双 `fsqrt` 密集 PIPE6 流；(3) 单/双 create 混合 `fdiv/fadd` packet。结果：自检 PASS；四队列/pipe 观测均为 `trig=0 conflict=0 cnt9=0`。B1 stress（含 16×fdiv/fsqrt）与全矩阵全部 32 用例同样为 0（§4.3）。（额外探索性 probe：不同对齐/直行长度、parked 依赖源、单 create 前缀 + 密集 PIPE6 流等 30+ 变体，见 `/tmp/opencode/p2d_b3/qpar*`、`qzr/`，均 0 命中；不伪称触发。）

**结构分析与类型分布证据（为何该 workload 未命中，不是结构不可达）**：
1. 触发谓词（GEN 观测计数器）：`!flush && cnt==7 && ctrl_viq0_create0_en && ctrl_viq0_create1_en`（`ct_idu_is_viq0.v` 生成块；viq1 同构）。即需要 cnt==7 的当拍双 create 使能同时有效。
2. **满队列路径的 parity/full-pred 动力学**：单拍双 create 使 cnt 增加 2；从空队 `0→2→4→6→8`，`cnt==7` 被跳过。队列到 8 后 `ctrl_is_iq_full` 预测置位并 stall dispatch；当 entry 可发射产生 pop 时 `cnt` 8→7→6，但 `viq0_ctrl_1_left_updt` 覆盖 `(cnt==8 && create_0 && pop)`，而 stall 期间 `create0_en=0`（即 `create_0=1`）且持有的 `is_dis_viq0_create1_en=1` 让 `ctrl_is_iq_full_updt` 继续为 1；同时 `cnt==7 && create_2` 与 `(cnt==7 && create_2 && pop)` 两项缺失，full 预测仅在 cnt 回落到 6 才清 0；恢复 dispatch 时从 cnt=6 双 create 直接回到 8（被 `(cnt==6 && create_2 && !pop)` 覆盖，非缺陷路径）。因此“满队列后 pop 到 7”这一常见路径中 `create0/1_en` 被 stall 掩蔽，不会在 cnt==7 同拍触发（这正是 Q8 计数器 0 命中的主要动力学原因）。
3. **从下方到达 cnt==7 的难度与 ID 类型分布**：ID 3 路 IFU 字/4 IR slot 分发；`id_decd.v` 中固定 **PIPE6=VIQ0** 的活 FP 行仅 FDIV/FSQRT（`:1721,1728,1875,1882,2002,2009` 等；全部带 VDIV 标记，均受 `vfpu_idu_vdiv_busy` 门控），纯固定 PIPE6 流要么 create 2/拍→满队列偶 parity，要么 VDIV busy 阻塞 issue；固定 **PIPE7=VIQ1** 为 FCVT 行（`:1825-1846,2048-2055` 等），issue 可及时排空；其余算术/比较/FMA 行均为 flexible **PIPE67**（`id_decd.v:1700-1714,1735-1797,1854-2083` 等），受 DLB 平衡分流并在两队列间分配，viq0 占用难以稳定达到 7 并保持双 create 使能。需要“奇数初始占用（单 create）且无 pop 的连续双 create”组合才最直接，但在普通 3 路取指/packet 对齐与上述队列/full 预测动力学下未被本 workload 命中。
4. 结论按契约 §3.4 表述：**该边角结构可达**（oracle §4.1 trace 保留，不加门控/不修 RTL 授权），**本 workload（定向 + 全矩阵 + B1 stress）未触发**（计数器实报 0）；本 pass 等价性包含该边角 legacy vs switch 逐拍一致，观测/计数设施存活并由 `UISA_P2D_Q9` FINAL 行证明（legacy/switch 观测计数逐用例相等，§3.3）。**非阻塞，observation-only final disposition**。

### 3.6 T6 RTL-adapter seam 评估与闭合

B2 报告 §6.1 留下边界：1.74M 穷举 harness 的 canonical P2DX 载荷来自 golden adapter 模型（`uisa_fp_adapter.py`），而 RTL 适配器 `ct_idu_uop_rv64.v` 仅由 B1 做 90 live 行代表 opcode 比对。本 lane 在 B1 已落地的 canonical 生产路径上**实际闭合该 seam（scalar FP/vector 校验域）**：

**方法**：在 `/tmp/opencode/p2d_b3/tb_p2d_rtladapter.v`（基于 B2 `tb_p2d_exhaustive.v`，不改仓库 harness）中例化真实 `ct_idu_uop_rv64`（`slot_opcode/长度/类型/split/role` + `cp0_idu_{fs,frm,vill,cskyee}` 来自同一向量），取其 `luop` 字段投影为 84-bit P2DX 驱动真实 `p6map/p7map/p6det/p7det` 与 legacy `pipe6/7_decd`，使用同一 `p2d_checks.vh` 期望、同一 878,140 向量集（契约 §6.1 mandatory 868,352/pipe ×2 =1,736,704 + extra 域，`VEC_N=878140`），32 shard 全量运行（iverilog，`-DUISA_SHADOW`，当前稳定 `uisa_defs`）。

**结果**（`/tmp/opencode/p2d_b3/rtl_adapter_aggregate.log`）：
- `pipe6 vec=878140 valid=100897 tv=777243 err=0 tvmis=0 xmap=0 xleg=0 safe=0`；`pipe6 det compares=100897 errors=0 type_viol=0`
- `pipe7 vec=878140 valid=117831 tv=760309 err=0 tvmis=0 xmap=0 xleg=0 safe=0`；`pipe7 det compares=117831 errors=0 type_viol=0`
- `rowhits pipe6 58 / pipe7 84`（live 行全命中；与 B2 报告计数完全一致）
- 即 **mapper ∘ RTL adapter == legacy decoder 在全部 878,140 向量（含 mandatory 1,736,704 比较）零 mismatch/零 type_viol 失配**；B2 的 golden-model 上游边界对活标量 FP 域已由 RTL adapter 重跑闭合。
- **2/878,140 差异登记（接受分歧，非 FP 语义面）**：RTL adapter 与 golden 模型 p2dx 在 dom7 class8 `illegal_other_class` 两个代表向量不同：`op=0x00000073`（SYSTEM/ecall）与 `op=0x0000000f`（BARRIER/fence）。golden 模型 `canonical_p2d()` 仅建模 FP/VECTOR，其它 class 一律映射 ILLEGAL；真实 `ct_idu_uop_rv64` 按完整 ISA 分类为 SYSTEM/BARRIER。两者均非 FP payload → `p6map/p7map` 对两者都输出 `type_viol=1` + 8 路确定性安全零（与 legacy 在该类不比对一致）；这些非 FP 指令在 ID 不会进入 VIQ。该差异属“接受分歧表 class8”登记范围，P2D 语义输出完全一致（mapper 检查全 0 失配）。**seam：CLOSED for live scalar FP + decoder domain；2 条非 FP accepted divergence 显式登记。**

### 3.7 T7 P2DDIV 死 vector/dead scalar 最终登记

- 新鲜重跑 `core/tb/run_p2d_exhaustive.sh`（当前最终树，exit 0，`P2D_EXHAUSTIVE_RESULT PASS`；日志 `/tmp/opencode/p2d_b3/b2_exh_rerun.log`）：mandatory 868,352/pipe ×2=1,736,704；逐域 `err=0 tvmis=0 xmap=0 xleg=0 safe=0`；generator/domain 计数逐项 `OK`；invariance 5,670 rows/11,340 checks 0；fuzz 163,840 payloads/1,310,720 checks 0；det compares/errors/type_viol 与 B2 一致。
- `P2DDIV` 行表 `/tmp/opencode/p2d/divergence_rows.txt` 重新生成：**8,971 行（8 表头 + 8,963 记录）**，sha256 `d084d7199271193de47a724852d2ba5310e5fb7202a2eeeed5bf3fcdffcfb4b2`，与 `P2D-B2-REPORT.md` §3.3 **逐字节一致**；每行 9 列齐全（`bad_cols=0`）。
- 契约 §2.5 覆盖对照：VECTOR 死域 cls9 `vector_dead_domain_vill0` 4,484 + cls10 `vector_dead_illegal_vill1` 3,708；dead scalar cls1 `dead_scalar_pipe6_dead` 96 + cls2 `dead_scalar_pipe7_dead` 18（38 个 dead 行实例 ×3 raw）；非法边界 cls3–8,11 合计 403（fs0 90、rm/funct3 35、rs2_high 126、fmt11 5、unmatched 8、other_class 4、frm_reserved 135）；死 vector 表 cls13 `dead_vector_table_row` 254（pipe6 135 + pipe7 119）。全部类别逐行登记，无仅类别描述。结论：契约/B2/最终状态一致。

### 3.8 T8 非回归证据

**静态/生成硬门**：
- `python3 core/generator/p2dmap_gen.py --check` rc 0（p6map/p7map/p2d_checks 3 文件 match）；`python3 core/generator/uisa_fp_adapter.py --selfcheck` rc 0（`pipe6_rows=58 pipe7_rows=84 union_rows=90 ops=34 payload_width=84 luop_width=170`；170 为 U0 已提交的 RV64 v0.3 默认 profile，`UISA_LUOP_WIDTH=162` 由 `ifdef UISA_SHADOW` 冻结视图保持）；`python3 core/generator/vendor_surgery.py --check --queue all` rc 0（14 文件 byte-identical）。
- `python3 ci/p2a/p2d_driver_audit.py` rc 0（`AUDIT PASS: no baseline continuous-assign drivers lost in 3 P2D configs`）。
- Token 身份硬门（本 lane 对 pre-2D `37d4c51^` 的 8 个触及 RTL 文件，5 个非 P2D 配置 none/SHADOW/SHADOW_P2/SHADOW_P2_P2B/SHADOW_P2_P2B_P2C，当前 `uisa_defs`）：`TOKEN_IDENTITY cfg=... ok=1` **5/5**（`/tmp/opencode/p2d_b3/token_identity.py`；与 B1 结论一致）。

**行为非回归**：
- 非回归矩阵：`p2parallel p2switch p2bparallel p2bswitch` × floor9（hello_world ISA_IMAC csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op）**36/36 PASS, rc 0**（`matrix_nonreg_p2p2b.log`）；`p2cparallel p2cswitch` × floor9+p2c5 **28/28 PASS, rc 0**（`matrix_nonreg_p2c.log`）；无任何 result FAIL；b/c 构建 p2det/p2bdet/p2cdet `errors=0 type_viol=0`。
- 跨构建行为一致（`/tmp/opencode/p2d_b3/nonreg_equality.log`）：floor9 在 8 个 shadow 配置（p2/p2b/p2c/p2d 的 parallel+switch）逐用例 `UISA_MON (total_valid,error_count,divergence)` **全等**（hello_world 3992, ISA_IMAC 4387, csr 103, MMU 208/error_count=2 既有 sfence 误报, ISA_FP 9015, ISA_AMO 23550, ISA_BARRIER 9078, ISA_THEAD 2249, cache_op 164）；`UISA_P2DET` compares/errors/type_viol 在 8 构建全等（ISA_FP 928/0/0）；`UISA_P2BDET` 在 6 构建（p2b/p2c/p2d）全等（ISA_FP p0=4943/p1=2106 errors=0）；`UISA_P2CDET` 在 4 构建（p2c/p2d）全等（ISA_FP p3=16/p4=9 errors=0）。
- `ci/shadow/run_shadow.sh hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER`（`REBUILD_SIM=1 THREADS=8 SIM_TIMEOUT=3600`，因与预构建并发收紧编译线程；仿真仍使用 `+verilator+seed+12345`）：**5/5 PASS, rc 0**，均 `error_count=0 violations=0`（`hello_world 3992 / ISA_IMAC 4387 / csr 103 / ISA_AMO 23550 / ISA_BARRIER 9078`）。
- 追加 shadow ISA_FP（独立 shadow `obj_dir_shadow/Vtop` + staged `p2dparallel__ISA_FP` pat）：`report=TEST PASS rc=0`，`UISA_MON FINAL total_valid=9015 error_count=0 divergence=0`，`exemptions exc_fp_src=1533`（与 p2d 构建一致）。
- `ci/baseline/run_baseline.sh` **2/2 PASS, rc 0**（hello_world / ISA_IMAC）；`ci/floor/run_floor.sh` **7/7 PASS, rc 0**（csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op）。

**`ct_idu_uop_rv64.v` FP canonical 变更（operand_size/attrs/fn/ext_func）对非 P2D 配置影响评估**：
1. **功能数据通路中性**：adapter 仅在 `ct_idu_top.v` 的 `ifdef UISA_SHADOW` shadow 链内实例化/消费（`uisa_shadow_luop*` 只进 `ct_idu_uop_pack/mon` 及 p2x 投影；default 构建无 shadow 链）。非 P2D shadow 配置（p2/p2b/p2c）中旧 FP 行 stub → canonical FP 行的变化只进入 shadow 观测/既有 p0–p4 mapper 输入；架构执行结果由全部用例 `TEST PASS` 与 baseline/floor/shadow 回归证明不变。
2. **消费者判别式协调已验证**：canonical FP 行 `operand_size∈{B16,B32,B64}` / `fn` FP 命名空间下，B2 §2.6 已将 p0map/p1map 的 fmv 分支收紧 `fn==UISA_FN_FMV_F_X && opsz∈{B16,B32,B64}`，B2 重跑 p2b/p2c 穷举 PASS；本 lane 非回归矩阵 + 跨构建 equality 进一步显示 `UISA_P2DET`（含 p0/p1 投射前影子）与 `UISA_P2BDET` p0/p1、`UISA_P2CDET` p3/p4 计数/零错误在全构建一致。
3. **观测中性**：shadow ISA_FP `UISA_MON 9015/0/0`、`exc_fp_src=1533` 计数与 P2D 之前一致；floor9 的 MON/P2DET（8 配置）、P2BDET（6 配置）、P2CDET（4 配置）逐项全等；无新增 monitor violation/divergence。
4. **U0 并发状态说明**：收口期间并行 U0 lane 已提交 `2cdd3c9`/`4b85506`（当前 HEAD `4b85506`）；`core/generated/uisa_defs.v` 内容稳定（mtime 06:09:40 未变，`git diff` clean），其 `ifdef UISA_SHADOW` 保留 v0.2 162-bit/P2B/P2C/P2D 冻结视图；本 lane 全部 P2D/非回归构建均定义 `UISA_SHADOW`，故证据与 U0 默认 170-bit 配置位宽变化无关（token identity、vendor check、p2dmap check 均在该最终状态重跑通过）。结论：**非 P2D 配置行为中性（已证）；operand_size 变更仅影响 canonical/shadow 观测域且消费者协调零回归**。

### 3.9 Q12 观测/配对域覆盖（矩阵聚合）

主矩阵 64 单元日志的 `UISA_P2DPAIR FINAL` 聚合（`p2dparallel` 与 `p2dswitch` 逐项完全相同；`errors_total=0`）：

| site | viq0 AGG count | viq1 AGG count |
|---|---:|---:|
| is_mux | 2655 | 1159 |
| bypass_src | 2655 | 1159 |
| create | 2655 | 1159 |
| entry | 3036 | 1348 |
| freeze | 151581 | 131042 |
| stable | 31327 | 6668 |
| issue | 2146 | 938 |
| bypass | 545 | 160 |
| replay | 19 | 7 |
| q9_corner_obs | 0 | 0 |
| lch_rdy_hold | 2146 | 938 |
| dlb_cnt | 3612 | 1558 |
| stall_hold | 1126 | 314 |
| vdiv_gate | 1882 | —（viq1 无 VDIV） |
| flush_cnt | 3984 | 3984 |

- 全部契约 §3.2/§4 站点均出现在两队列、`errors=0`；正向站点聚合 count>0（`q9_corner_obs` 按契约观测性允许 0；`vdiv_gate` 仅 viq0/pipe6）。`issue` 含 bypass 与 entry 两路（聚合包含 `via_bypass/via_entry` 子计数，日志见每 case `UISA_P2DPAIR FINAL`）。
- `UISA_P2D_Q9`：主矩阵 64 单元 × 4 行（两队列×两实例）=256 行，全部 `trig=0 conflict=0 cnt9=0`；`p2dparallel` 与 `p2dswitch` 逐用例一致（§3.3/§3.5）。
- detector 聚合：`UISA_P2DDET` 每 case p6/p7 `errors=0 type_viol=0`；live FP 负载（`ISA_FP` 810/219、`p2d_*` cases 及 stress）覆盖 p6/p7 compare；`type_viol` 从未被误触发（真实 workload 无 dead/vector payload）。

## 4. 最终矩阵、证据与复现

### 4.1 执行命令与退出码

```bash
# --- 0) 静态/生成/自检硬门 ---
python3 core/generator/p2dmap_gen.py --check                         # rc 0 (3 files match)
python3 core/generator/uisa_fp_adapter.py --selfcheck                # rc 0 (rows 58/84 union 90 payload 84)
python3 core/generator/vendor_surgery.py --check --queue all         # rc 0 (14 files byte-identical)
python3 ci/p2a/p2d_driver_audit.py                                   # rc 0 (AUDIT PASS)
python3 /tmp/opencode/p2d_b3/token_identity.py                       # rc 0 (5/5 configs ok=1)

# --- 1) 主矩阵：p2dparallel+p2dswitch × 32 用例 (64 单元) ---
TMPDIR=/home/yanlu/gentmp/tmp THREADS=16 SIM_JOBS=12 SIM_TIMEOUT=3600 \
  BUILDS="p2dparallel p2dswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_IMAC csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op \
  p2a_branch_matrix p2a_branch_compress p2a_branch_linksplit p2a_biq_fill \
  p2b_alu_matrix p2b_muldiv_storm p2b_aiq_fill p2b_cmp_forms p2b_dlb_pressure p2b_expt_matrix \
  p2c_lsu_replay p2c_sc_directed p2c_unalign_split p2c_amo_fence_cache p2c_tlb_busy \
  p2d_fp_matrix p2d_fp_convert p2d_fp_fma_chain p2d_viq_fill p2d_viq_dlb p2d_vdiv_busy p2d_q9_corner p2d_viq_fp_stress \
  > /tmp/opencode/p2d_b3/matrix_p2d.log 2>&1                     # exit 0; 64/64 PASS; matrix_p2d rc=0

# --- 2) workload parity + 零违例 hard gate ---
python3 ci/p2a/p2d_parity_check.py \
  hello_world ISA_IMAC csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op \
  p2a_branch_matrix p2a_branch_compress p2a_branch_linksplit p2a_biq_fill \
  p2b_alu_matrix p2b_muldiv_storm p2b_aiq_fill p2b_cmp_forms p2b_dlb_pressure p2b_expt_matrix \
  p2c_lsu_replay p2c_sc_directed p2c_unalign_split p2c_amo_fence_cache p2c_tlb_busy \
  p2d_fp_matrix p2d_fp_convert p2d_fp_fma_chain p2d_viq_fill p2d_viq_dlb p2d_vdiv_busy p2d_q9_corner p2d_viq_fp_stress \
  > /tmp/opencode/p2d_b3/parity.log 2>&1                         # exit 0; 32/32 EQ PASS

# --- 3) 三向 retire tracecmp (ref=legacy / par=p2dparallel / sw=p2dswitch) ---
TMPDIR=/home/yanlu/gentmp/tmp THREADS=16 SIM_JOBS=12 SIM_TIMEOUT=3600 \
  ci/p2a/run_p2d_trace_cmp.sh hello_world ISA_IMAC ISA_FP \
  p2d_fp_matrix p2d_fp_convert p2d_fp_fma_chain p2d_viq_fill p2d_viq_dlb p2d_vdiv_busy \
  p2d_q9_corner p2d_viq_fp_stress > /tmp/opencode/p2d_b3/tracecmp.log 2>&1   # exit 0; 11/11 PASS
TMPDIR=/home/yanlu/gentmp/tmp THREADS=16 SIM_JOBS=12 SIM_TIMEOUT=3600 \
  ci/p2a/run_p2d_trace_cmp.sh csr MMU ISA_THEAD cache_op \
  > /tmp/opencode/p2d_b3/tracecmp_extra.log 2>&1                 # exit 0; 4/4 PASS (builds reused)

# --- 4) 非回归矩阵 ---
TMPDIR=/home/yanlu/gentmp/tmp THREADS=16 SIM_JOBS=12 SIM_TIMEOUT=3600 \
  BUILDS="p2parallel p2switch p2bparallel p2bswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_IMAC csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op \
  > /tmp/opencode/p2d_b3/matrix_nonreg_p2p2b.log 2>&1            # exit 0; 36/36 PASS
TMPDIR=/home/yanlu/gentmp/tmp THREADS=16 SIM_JOBS=12 SIM_TIMEOUT=3600 \
  BUILDS="p2cparallel p2cswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_IMAC csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op \
  p2c_lsu_replay p2c_sc_directed p2c_unalign_split p2c_amo_fence_cache p2c_tlb_busy \
  > /tmp/opencode/p2d_b3/matrix_nonreg_p2c.log 2>&1             # exit 0; 28/28 PASS

# --- 5) baseline / floor / shadow ---
THREADS=16 SIM_TIMEOUT=3600 ci/baseline/run_baseline.sh          # exit 0; 2/2 PASS
THREADS=16 SIM_TIMEOUT=3600 ci/floor/run_floor.sh                # exit 0; 7/7 PASS
REBUILD_SIM=1 THREADS=8 SIM_TIMEOUT=3600 ci/shadow/run_shadow.sh \
  hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER                   # exit 0; 5/5 PASS
# shadow ISA_FP extra: staged p2dparallel__ISA_FP pat -> obj_dir_shadow/Vtop +verilator+seed+12345
#   exit 0 report=TEST PASS UISA_MON total_valid=9015 error_count=0 divergence=0

# --- 6) B2 穷举/P2DDIV 重跑 + RTL-adapter 上游 exhaustive (scratch harness) ---
core/tb/run_p2d_exhaustive.sh > /tmp/opencode/p2d_b3/b2_exh_rerun.log 2>&1   # exit 0; PASS; sha 一致
python3 /tmp/opencode/p2d_b3/aggregate.py > /tmp/opencode/p2d_b3/rtl_adapter_aggregate.log 2>&1  # exit 0
```

> 编译线程说明：`default/p2parallel/p2switch/p2bparallel/p2bswitch/p2cparallel/p2cswitch` 模拟器在并行预构建时以 `THREADS=8` 编译（`REBUILD_SIM` 未设置），最终矩阵命令仍按 `THREADS=16` 校验 stamp 并复用同一 Verilator flags 产物；shadow 模拟器重建为 `THREADS=8`（同上，仿真 seed/行为不变）；其余矩阵/trace/baseline/floor 均按 `THREADS=16`、`SIM_JOBS=12`（baseline/floor 脚本无 SIM_JOBS）。所有仿真均 `+verilator+seed+12345`。

### 4.2 定向用例计数证据

| 用例 | total_valid par/sw | p2ddet par p6/p7 compares | p2ddet sw p6/p7 compares | UISA_P2D_Q9 par/sw (trig,conflict,cnt9) | errors/type_viol |
|---|---:|---:|---:|---|---:|
| `p2d_fp_matrix` | 667/667 | 108/62 | 108/62 | (0,0,0)/(0,0,0) | 0 |
| `p2d_fp_convert` | 553/553 | 61/59 | 61/59 | (0,0,0)/(0,0,0) | 0 |
| `p2d_fp_fma_chain` | 1004/1004 | 103/22 | 103/22 | (0,0,0)/(0,0,0) | 0 |
| `p2d_viq_fill` | 362/362 | 83/65 | 83/65 | (0,0,0)/(0,0,0) | 0 |
| `p2d_viq_dlb` | 477/477 | 129/94 | 129/94 | (0,0,0)/(0,0,0) | 0 |
| `p2d_vdiv_busy` | 479/479 | 148/68 | 148/68 | (0,0,0)/(0,0,0) | 0 |
| `p2d_q9_corner` | 304/304 | 151/44 | 151/44 | (0,0,0)/(0,0,0) | 0 |
| `p2d_viq_fp_stress` | 1630/1630 | 502/297 | 502/297 | (0,0,0)/(0,0,0) | 0 |

注：8 个定向/FP 压力用例均在两构建下 `TEST PASS`；p6/p7 detector `errors=0 type_viol=0`；Q9 观测计数全部 0（见 §3.5）；全矩阵 VIQ pairing 站点聚合 count/errors 见 §3.9（两构建逐项相同）。

### 4.3 最终矩阵结果

| 用例 | total_valid par/sw | p2ddet par p6/p7 compares | p2ddet sw p6/p7 compares | errors/type_viol | matrix |
|---|---:|---:|---:|---:|---|
| `hello_world` | 3992/3992 | 0/0 | 0/0 | 0/0 | PASS |
| `ISA_IMAC` | 4387/4387 | 24/0 | 24/0 | 0/0 | PASS |
| `csr` | 103/103 | 0/0 | 0/0 | 0/0 | PASS |
| `MMU` | 208/208 | 0/0 | 0/0 | 0/0 | PASS |
| `ISA_FP` | 9015/9015 | 810/219 | 810/219 | 0/0 | PASS |
| `ISA_AMO` | 23550/23550 | 0/0 | 0/0 | 0/0 | PASS |
| `ISA_BARRIER` | 9078/9078 | 0/0 | 0/0 | 0/0 | PASS |
| `ISA_THEAD` | 2249/2249 | 14/1 | 14/1 | 0/0 | PASS |
| `cache_op` | 164/164 | 0/0 | 0/0 | 0/0 | PASS |
| `p2a_branch_matrix` | 1679/1679 | 0/0 | 0/0 | 0/0 | PASS |
| `p2a_branch_compress` | 521/521 | 0/0 | 0/0 | 0/0 | PASS |
| `p2a_branch_linksplit` | 2391/2391 | 0/0 | 0/0 | 0/0 | PASS |
| `p2a_biq_fill` | 1908/1908 | 0/0 | 0/0 | 0/0 | PASS |
| `p2b_alu_matrix` | 7730/7730 | 0/0 | 0/0 | 0/0 | PASS |
| `p2b_muldiv_storm` | 2886/2886 | 0/0 | 0/0 | 0/0 | PASS |
| `p2b_aiq_fill` | 2728/2728 | 0/0 | 0/0 | 0/0 | PASS |
| `p2b_cmp_forms` | 1318/1318 | 11/0 | 11/0 | 0/0 | PASS |
| `p2b_dlb_pressure` | 4851/4851 | 0/0 | 0/0 | 0/0 | PASS |
| `p2b_expt_matrix` | 4695/4695 | 0/0 | 0/0 | 0/0 | PASS |
| `p2c_lsu_replay` | 3808/3808 | 0/0 | 0/0 | 0/0 | PASS |
| `p2c_sc_directed` | 1590/1590 | 0/0 | 0/0 | 0/0 | PASS |
| `p2c_unalign_split` | 1832/1832 | 0/0 | 0/0 | 0/0 | PASS |
| `p2c_amo_fence_cache` | 521/521 | 0/0 | 0/0 | 0/0 | PASS |
| `p2c_tlb_busy` | 210/210 | 0/0 | 0/0 | 0/0 | PASS |
| `p2d_fp_matrix` | 667/667 | 108/62 | 108/62 | 0/0 | PASS |
| `p2d_fp_convert` | 553/553 | 61/59 | 61/59 | 0/0 | PASS |
| `p2d_fp_fma_chain` | 1004/1004 | 103/22 | 103/22 | 0/0 | PASS |
| `p2d_viq_fill` | 362/362 | 83/65 | 83/65 | 0/0 | PASS |
| `p2d_viq_dlb` | 477/477 | 129/94 | 129/94 | 0/0 | PASS |
| `p2d_vdiv_busy` | 479/479 | 148/68 | 148/68 | 0/0 | PASS |
| `p2d_q9_corner` | 304/304 | 151/44 | 151/44 | 0/0 | PASS |
| `p2d_viq_fp_stress` | 1630/1630 | 502/297 | 502/297 | 0/0 | PASS |

### 4.4 Parity / trace / 非回归摘要

- **Workload parity**：`p2d_parity_check.py` exit 0；32/32 用例 `total_valid` 两构建相等（见 §4.3）；`UISA_P2DDET`/`UISA_P2DPAIR`/`UISA_P2D_Q9` 每用例聚合计数相等、零 errors/type_viol、零 VIOLATION；`MMU`/`p2c_tlb_busy` 既有 `UISA_MON error_count=2/10` 两构建相同。
- **三向 trace**：15/15 用例 `ref==switch==parallel` retire stream 完全一致（含 `ISA_FP` 与全部 8 个 p2d 用例 + hello_world/ISA_IMAC/csr/MMU/ISA_THEAD/cache_op）。
- **非回归**：token identity 5/5；driver audit PASS；非回归矩阵 36/36 + 28/28 PASS；shadow 5/5 + shadow ISA_FP 9015/0/0；baseline 2/2；floor 7/7；floor9 跨构建 MON/P2DET 8 构建全等，P2BDET 6 构建、P2CDET 4 构建全等（errors/tv=0）。
- **Q8/Q9**：全部 256 条 `UISA_P2D_Q9`（64 单元×4）`trig=conflict=cnt9=0`；legacy/switch 观测一致；最终处置 observation-only（§3.5）。
- **seam**：RTL adapter 上游 exhaustive 878,140 向量 mapper↔legacy 0 mismatch/0 type_viol；live rows 58/84；det compares 100,897/117,831 errors=0；2 条非 FP SYSTEM/BARRIER accepted divergence 登记（§3.6）。

## 5. 剩余缺口与 Pass 2d close 就绪评估

1. **Q8（`cnt==7` 双 create）未被本 workload 触发**：结构可达（oracle §4.1），本 pass observation-only、不修 RTL/不加门控；`p2d_q9_corner` + B1 stress + 主矩阵 64 单元/256 条 Q9 观测均 0 命中，结构/类型分布论证与满队列 full-pred 动力学见 §3.5。**非阻塞**（按契约/裁决允许的诚实登记）。
2. **RTL-adapter seam 的 2 条 non-FP 接受分歧**：RTL adapter exhaustive 878,140 向量中有 2 行（dom7 cls8 `illegal_other_class`: `op 0x00000073` SYSTEM/ecall、`op 0x0000000f` BARRIER/fence）与 golden 模型（仅建模 FP/VECTOR，其它 class→ILLEGAL）p2dx 不同；二者均非 FP payload，mapper 对两者都 `type_viol+安全零`，ID 不会送进 VIQ；活标量 FP/decoder 域 seam 已闭合。**非阻塞，已登记**。
3. **Vector 覆盖缺口**：按契约 §0/§2.5/Q1，vector decode 在本 RTL 硬关断不可达（`id_decd.v:2839,794`、`pipe6_decd.v:478`/`pipe7_decd.v:485`、`cp0_regs.v:2589-2591,2614`）；本 pass 不切不验、不做 vector 等价声明；死 vector 空间已按 `P2DDIV` 逐行登记（§3.7），未来开 RVV 另立 pass。**非阻塞（契约显式范围）**。
4. **Trace 覆盖范围**：三向 retire trace 15/15 用例包含 `ISA_FP` + 全部 p2d 用例 + 6 个小 floor/integer 用例；大 floor `ISA_AMO`/`ISA_BARRIER` 仿真时间开销极大未逐用例 trace，由完整矩阵 64/64 PASS + parity 32/32 EQ + detector/pairing 零违例覆盖（沿用 2c 先例，且契约要求的 `ISA_FP` 已 trace）。**非阻塞，透明记录**。
5. **非回归矩阵范围**：非 P2D 早期构建（p2/p2b/p2c）行为回归跑 floor9（p2c 另加 p2c5）而非全部 32 用例；p2a/p2b 压力用例在 P2D 构建的 32 用例主矩阵中通过，且 token identity 5/5 证明非 P2D 预处理网表对 8 个触及 RTL 文件逐 token 一致；floor9 的 MON/P2DET（8 构建）、P2BDET（6 构建）、P2CDET（4 构建）计数全等。**非阻塞**。
6. **既知 `UISA_MON` 误报**：`MMU`/`p2c_tlb_busy` 的 S-mode `sfence.vma` operand 误报（2/10）为 Pass-1 shadow monitor 既有问题，两构建计数相同且非 2d 引入。**非阻塞**。
7. **U0 并发提交说明**：`uisa_defs.v` 在收口期间由并行 U0 lane 提交（HEAD `4b85506`）并保持 `ifdef UISA_SHADOW` 冻结 v0.2 162-bit 视图；本 lane 证据均在其稳定后重跑（mtime 06:09 未再变，工作树 clean）；未修改该文件。**非阻塞**。

**Pass 2d close 评估**：T1–T9 全部完成；契约 §3/§4/§6/§7 条款均有矩阵/parity/trace/穷举/seam/Q8 观测/非回归实测证据或逐条不可达/accepted-divergence 登记；主矩阵 64/64 PASS、parity 32/32 EQ、三向 trace 15/15 PASS、shadow 5/5、baseline 2/2、floor 7/7、非回归矩阵 36/36+28/28 PASS、token identity 5/5、driver audit PASS。所有剩余项均为契约内已登记/观测性缺口，无阻塞项。**最终判定：PASS-2d-CLOSED**。

## 6. 交付物清单

- 测试：`smart_run/tests/cases/p2d_fp_matrix/`、`p2d_fp_convert/`、`p2d_fp_fma_chain/`、`p2d_viq_fill/`、`p2d_viq_dlb/`、`p2d_vdiv_busy/`、`p2d_q9_corner/`（新增）；`p2d_viq_fp_stress/`（B1 交付，本 lane 沿用）
- CI：`ci/p2a/run_p2a.sh`（仅 case_info 加法）、`ci/p2a/p2d_parity_check.py`、`ci/p2a/run_p2d_trace_cmp.sh`
- 报告：`core/rtl/P2D-B3-REPORT.md`
- 未改动：vendored RTL、generator、B2 mapper/detector、契约、`uisa_defs.v`（U0 独立提交）；无 commit。
