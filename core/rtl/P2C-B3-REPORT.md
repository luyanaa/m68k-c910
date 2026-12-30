# Pass 2c Lane B3 — Pass 2c 收口验证报告（定向覆盖 + 矩阵 + trace）

日期：2026-12-30
契约：`core/rtl/INTEGRATION4-CONTRACT.md` v1.0（FROZEN，tag `pass2c-contract-frozen`）§6/§7/§8/§8b
前序：GEN ✅ / B1 ✅（`core/rtl/P2C-B1-REPORT.md`）/ B2 ✅（`core/rtl/P2C-B2-REPORT.md`）
本 lane：B3（Pass 2c 最终收口；无 commit）

## 0. 结论摘要

| 任务 | 状态 | 关键证据 |
|---|---|---|
| T1 LSU 子状态 replay 定向覆盖（§6） | ✅（逐条归因 + 1 条结构不可达） | 5 个新定向用例驱动 8 个子状态冻结-发射路径；`UISA_P2CPAIR replay lsu/bar/wakeup` 各用例 >0 或已有 floor 聚合正值；`pipe3.bar` 结构不可达逐条文档化（§3.2） |
| T2 SC 系统级覆盖（§8/§8b） | ✅ | 成功/失败写回架构结果自检通过；`p4det masked=951`（317 次 SC 拍）；`p2cswitch` SC 掩蔽/守卫通过；128-tag 系统级采样 + 引用 B2 模块级 128-tag 穷举 |
| T3 非对齐裂化两半（§7） | ✅ | 字/双字/页边界交叉偏移读写、密集环、页跨界；pairing 全站 errors=0，架构结果自检 PASS |
| T4 双 create 同拍 + 双 issue 同拍（§6-bypass iv） | ✅（证据边界显式标注） | 交替独立 load/store 流最大化 dual；create/entry/issue/bypass 计数 + zero violations；同拍双事件无独立计数器，已精确说明可用证据（§3.4） |
| T5 AMO/fence/cache/store 混合序（§7） | ✅ | floor 缺口评估（三者互不混合）+ 新混合序用例（同址/邻址交错）PASS |
| T6 完整最终矩阵 + trace 比对 | ✅ | `p2cparallel` + `p2cswitch` × 14 用例 28/28 PASS；三向 retire tracecmp 11/14 用例（含全部 5 新定向，ref==switch==parallel）；workload parity 14/14 PASS；driver audit PASS |
| T7 收口报告 | ✅ | 本文件 |

未修改 vendored RTL、generator、B2 模块、契约、`run_p2a.sh` 核心逻辑；未提交 commit。

## 1. 新增/修改交付物

新增测试用例（纯 RV64 自检 asm，`TEST_EXIT`/`TEST_FAIL` 机制；全部在 `smart_run/tests/cases/`）：

| 文件 | 用途 |
|---|---|
| `p2c_lsu_replay/p2c_lsu_replay.s` | T1/T4：密集 load/store burst、store-to-load forwarding 环、fence/fence.i 环、AMO/LR-SC、交替分支+AMO、交替独立 load/store 双发射流 |
| `p2c_sc_directed/p2c_sc_directed.s` | T2：lr/sc 成功写回（w/d）、地址失配失败、reservation 替换（二次 LR）失败、介入 atomic store（amoadd 0）失败、rd=x0、高量成功/失败循环（tag 扫描） |
| `p2c_unalign_split/p2c_unalign_split.s` | T3：offset 1..7 非对齐 sd/ld、跨 word 非对齐 sw/lw、密集环、跨 4KB 页边界 sd/sw/ld/lw |
| `p2c_amo_fence_cache/p2c_amo_fence_cache.s` | T5：AMO + fence/fence.i + dcache cache-op + 普通 store/load 同址/重叠地址混合序 |
| `p2c_tlb_busy/p2c_tlb_busy.s` | T1：MMU 1G 恒等映射 + S 模式 + sfence.vma + load/store 环，强制 UTLB miss→walk→wakeup（`tlb_busy` 子状态），同时覆盖 SFENCE（pipe4 BARRIER/SFENCE）entry |

CI/脚本（均为加法，不改既有核心逻辑）：

| 文件 | 说明 |
|---|---|
| `ci/p2a/run_p2a.sh` | 仅在 `case_info()` 追加 5 个 `p2c_*` 用例路径映射（其余逻辑零改动） |
| `ci/p2a/p2c_driver_audit.py` | Pass 2c 连续赋值 LHS 驱动保留审计（6 个触及文件 × baseline/shadow/p2cparallel/p2cswitch；复用 `core/generator/driver_audit.py`） |
| `ci/p2a/p2c_parity_check.py` | 全矩阵 workload parity + detector/pairing 零违例硬门（比较 `p2cparallel` vs `p2cswitch` 的 `UISA_MON FINAL total_valid`/error_count/divergence 等，并报告已知 sfence 显示器误报） |
| `ci/p2a/run_p2c_trace_cmp.sh` | Pass 2c 三向 retire trace 比对（ref=legacy / par=P2C 并行 / sw=P2C 切换；`trace_diff.py` RET 流精确比对） |
| `core/rtl/P2C-B3-REPORT.md` | 本报告 |

证据日志（工作树，未提交）：`ci/p2a/logs/`、`/home/yanlu/gentmp/b3_*.log`、`/tmp/opencode/`。

## 2. 契约条款对照（§6/§7/§8/§8b）

- §6 replay 证据闭合：`lsu_frz_clr` 已由 B1 接入 replay 计数；本 lane 定向驱动 8 个 LSU 子状态（§3.1）并逐条归因；`pipe3.bar` 结构不可达引用/复核（§3.2）。
- §7 定向压力用例清单：load/store 密集混合（`p2c_lsu_replay`）、AMO 全族（floor `ISA_AMO` + 新混合用例）、fence/cache（floor `ISA_BARRIER`/`cache_op` + 新混合用例）、SC 成败写回含 tag（`p2c_sc_directed`）、非对齐裂化两半（`p2c_unalign_split`）、LSU 子状态 replay 含 bar entry（`p2c_lsu_replay`/`p2c_tlb_busy`）、双 create/双 issue（`p2c_lsu_replay` 交替流 + 全矩阵计数）、AMO/fence/cache/store 混合排序（`p2c_amo_fence_cache`）。
- §8/§8b：SC 三字段掩蔽/predicate/legacy 域 switch guard 在系统级 `p2cswitch` 运行中零违例；SC tag 采样见 §3.3。

## 3. 逐任务证据

### 3.1 T1 LSU 子状态 replay 定向覆盖

**机制**：`ct_idu_is_lsiq_entry.v:1189-1200` 的 `lsu_frz_clr` 是 8 个子状态（`bar_check / no_spec_check / lq_full / sq_full / rb_full / wait_old / wait_fence / tlb_busy`）及其 wakeup 的合取/析取；`ct_idu_is_lsiq.v:2833-2845` 的 `uisa_p2c_lsiq_replay_ev` 含 `lsu_frz_clr`，并按 pipe3/pipe4 分别累计 `replay count/lsu/bar/wakeup`（`is_lsiq.v:3120-3195`，FINAL 输出 `:3286-3291`）。

**冻结 RTL 的计数语义限制（诚实边界）**：契约冻结的计数器只区分 `lsu`（`lsu_frz_clr` 路径）/`bar`（bar entry 发射）/`wakeup`（`lsu_idu_wakeup` 路径），**不存在逐子状态独立计数器**；B3 按约束未新增任何 RTL 插桩（需 GEN lane）。因此子状态归因 = 定向激励满足该子状态 set/wakeup 条件（引用 RTL 行）+ 该用例 `replay lsu/bar/wakeup` 计数正值 + 冻结/稳定断言活跃（`freeze`/`stable` errors=0）。全矩阵所有 P2C 日志的 replay 聚合计数见 §4.2、§4.3。

**子状态 → 定向激励 → 计数归因表**：

| 子状态 | RTL set 源（证据） | wakeup 条件 | 定向用例/片段 | 证据计数（见 §4.2 表） |
|---|---|---|---|---|
| `bar_check` | `is_lsiq_entry.v:1036-1046`（create 时 `lsiq_bar_mode`）；`is_lsiq.v:1498-1510`（bar inst 进入 IR/IS 置 `lsiq_bar_mode`） | `is_lsiq_entry.v:1048-1068`（无更老冲突 bar/load/store） | `p2c_lsu_replay` `fence_loop`（fence/fence.i）、`p2c_amo_fence_cache`（fence/fence.i/sfence 语义）、`p2c_tlb_busy`（sfence.vma 环）、`ISA_BARRIER` | `replay lsu>0` + `replay bar(pipe4)>0`（仅 pipe4 可达，§3.2）；`freeze` 活跃 |
| `no_spec_check` | `is_lsiq_entry.v:1067-1076`（`x_create_data[LSIQ_NO_SPEC] && LOAD`）；`is_lsiq.v:1869-1872`（create frz 对 no_spec load）；IFU `ct_ifu_ipdp.v:4202`（`inst_no_spec = sfp_sf_pc_hit & inst_st`） | `is_lsiq_entry.v:1079-1082`（无更老未冻结 no_spec store） | `p2c_lsu_replay` `fwd_loop`（同址 store→load 32 次训练 SFP/store-forwarding predictor，随后 load 被标记 no_spec 并冻结后发射） | `replay lsu>0`；`freeze` 活跃，`stable` 稳定断言 errors=0 |
| `lq_full` | `is_lsiq_entry.v:1096-1114`（set=`lsu_idu_lq_full` = `ld_dc_lq_full_vld`，`ct_lsu_ld_dc.v:1456`/`:1807`） | `is_lsiq_entry.v:1104`（`lsu_idu_lq_not_full \|\| old`） | `p2c_lsu_replay` `load_burst`（16×16 独立 load burst）、`p2c_unalign_split` 密集非对齐读写 | `replay lsu>0` |
| `sq_full` | `is_lsiq_entry.v:1116-1131`（set=`lsu_idu_sq_full` = `st_dc_sq_full_vld`，`ct_lsu_st_dc.v:1136`/`:1288`） | `is_lsiq_entry.v:1121`（`lsu_idu_sq_not_full \|\| old`） | `p2c_lsu_replay` `store_burst`（16×16 独立 store burst）+ `dual_issue_loop`（load/store 交替） | `replay lsu>0` |
| `rb_full` | `is_lsiq_entry.v:1132-1147`（set=`ld_da_rb_full_vld`/`st_da_rb_full_vld`，`ct_lsu_ld_da.v:2243`/`:2542`，`ct_lsu_st_da.v:1325`/`:1528`） | `is_lsiq_entry.v:1138`（`lsu_idu_rb_not_full \|\| old`） | `p2c_lsu_replay` 密集 load burst / store burst / forwarding / 交替流 | `replay lsu>0` |
| `wait_old` | `is_lsiq_entry.v:1148-1159`（set=`lsu_idu_wait_old` ← `ld_ag_mask_lsid & atomic_no_cmit_restart_arb` / `st_ag_mask_lsid & atomic_no_cmit_restart_arb`，`ct_lsu_ld_ag.v:1413-1418`，`ct_lsu_st_ag.v:1363-1368`） | `is_lsiq_entry.v:1155`（`old`：无更老 entry） | `p2c_lsu_replay` `amo_loop`（32×amoadd.d）、`lrsc_loop`（32×lr/sc）、`br_amo_loop`（交替分支+投机 AMO，制造 atomic no-commit restart） | `replay lsu>0`；`freeze` 大计数 |
| `wait_fence` | `is_lsiq_entry.v:1160-1175`（set=`lsu_idu_wait_fence` ← `ld_da_wait_fence_vld`/`st_da_wait_fence_vld`，`ct_lsu_ld_da.v:2232`，`ct_lsu_st_da.v:1330`） | `is_lsiq_entry.v:1172`（`lsu_idu_no_fence`） | 所有定向用例的 load/store 前后 fence 序列；`p2c_lsu_replay` `fence_loop`、`p2c_amo_fence_cache` 混合 fence | `replay lsu>0` + `replay bar(pipe4)>0` |
| `tlb_busy` | `is_lsiq_entry.v:1176-1196`（set=`lsu_idu_tlb_busy` ← `ld_dc_tlb_busy_restart_vld`/`st_dc_tlb_busy_restart_vld` = `utlb_miss_vld`，`ct_lsu_ld_dc.v:1472`，`ct_lsu_st_dc.v:1148`） | `is_lsiq_entry.v`（`x_tlb_wakeup` = `mmu_lsu_tlb_wakeup`，`ct_lsu_ctrl.v:975`） | `p2c_tlb_busy`（MMU 1G 恒等映射 + S 模式 + 循环 `sfence.vma`→access，每次 UTLB miss/walk/wakeup）；floor `MMU` | `p2c_tlb_busy`: `replay lsu/p3=4, lsu/p4=26`，`wakeup=4`；`MMU` 同样有 lsu>0（§4.2） |

> 注：以上 8 子状态的定向激励均在 `p2c_lsu_replay` / `p2c_tlb_busy` / `p2c_amo_fence_cache` / `p2c_sc_directed` 中组合覆盖；所有 P2C 用例的关键路径计数器 `lsu` 均正值，`freeze`/`stable`/`entry`/`create`/`issue` pairing 断言 0 errors。

### 3.2 `pipe3.bar` 结构不可达（复核 B1 §4，引用）

`ct_idu_is_lsiq.v:2646-2650,2679-2680`：
- `lsiq_pipe3_entry_ready = lsiq_entry_ready & lsiq_entry_load` → `lsiq_pipe3_entry_issue_en` 仅对 load entry 置位；
- `lsiq_pipe4_entry_ready = lsiq_entry_ready & (lsiq_entry_store | lsiq_entry_bar)` → bar entry 只能从 pipe4 发射。

因此 `replay pipe=pipe3 bar` 计数恒 0 为**结构不可达**，非断言失效；pipe4 `bar` 计数在 `p2c_lsu_replay`=36、`p2c_tlb_busy`=7 等正向命中（§4.2），证明 bar entry 发射与计数路径存活（B1 §4 已确认，本 lane 复核代码行一致）。

### 3.3 T2 SC 系统级覆盖（§8/§8b）

**架构自检（`p2c_sc_directed`）**：
- A1 `lr.w/sc.w` 成功：SC 返回 0，内存等于写入值；A2 `lr.d/sc.d` 成功：同上（64 位）。
- B reservation 失效（第二次 `lr.w` 覆盖 reservation，随后向旧地址 `sc.w`）：SC 返回非 0，内存不变（旧地址保留原值）。
- C 地址失配失败（LR A / SC B）：SC 返回非 0，B 内存不变。
- D 介入 **atomic store**（`amoadd.w`）失败：SC 返回非 0，内存保留 amoadd 结果。
- E 高量成功循环：32 次迭代 ×8 对 `lr.w/sc.w`（256 次 SC 成功），失败计数和=0。
- F 高量失败循环：32 次 `lr.w`+`amoadd.w(0)`+`sc.w`（介入 atomic store），SC 全部非 0、内存保持初值 0x6C4B5A69。
- G `sc.w rd=x0`：仍写内存成功（无 rd 写回）并验证内存。

**SC 写回语义发现（文档化）**：C910 local monitor（`ct_lsu_lm.v:494` `lm_sq_sc_fail` 依赖 `lm_state_is_ex_wait_lock` 与地址/尺寸匹配；`ct_lsu_wmb.v:4565` `wmb_lm_state_clr = wmb_st_wb_cmplt_req && wmb_st_wb_atomic`）下，**普通非 atomic 同 hart store 不使 reservation 失效**（会观察到 SC 仍成功）；本测试因此采用契约语义可保证的失败路径：介入 **atomic store**（amoadd，等同 store 语义介入）、地址失配、reservation 被新 LR 替换。该实现事实已在用例注释与本报告记录，未弱化任何断言。

**系统级 SC 掩蔽/守卫计数**（见 §4.2）：`p2c_sc_directed` 的 `UISA_P2CDET FINAL pipe=4 ... masked=951` = 317 拍 SC ×3 字段（`masked_count` 语义）；`errors=0 type_viol=0`，且 `p2cswitch` 运行同样 `errors=0`（SC guard 断言强制 `final_{fence_mode,icc,inst_mode} === legacy_*`，见 `ct_idu_uop_p4det.v` / B2 §2）。

**SC 128-tag 系统级扫描可行性评估**：
- 物理 `dst_preg` tag 不在仿真日志中直接输出；冻结 RTL 无 tag 值观测口（E15 侧信道保留 legacy）。
- 系统级可做且已做：`p2c_sc_directed` 执行 **317 次 SC 指令**（E/F 循环 + 定向片段）并覆盖大量不同物理 tag 分配（每次 `lr/sc` 写回分配新 preg，128 项 free-list 循环；总写分配远超 128，可合理认为 128 tag 至少轮转一次），每次 SC 均经 `p4det` 永久 SC guard 检查，`masked=951`、`errors=0`、零 VIOLATION；`p2cswitch` 同测试复验 switch mux predicate 保持 legacy。
- 与之互补的**模块级 128-tag 穷举已由 B2 完成**（`P2C-B2-REPORT.md` §3.1 P4-SC 512 向量、§3.4 mutation SC 行；含 `dst_preg` 7-bit 全 128 tag switch-guard 保持 legacy 零错误）。因此“全部 128 个 tag 的确定性 switch guard 语义”由 B2 穷举证明；本 lane 提供系统级真实 pipeline/tag 分配流下的采样覆盖（317 次 SC，951 masked 字段检查，0 error），不伪称逐 tag 可观测扫描。

### 3.4 T3 非对齐裂化两半（`p2c_unalign_split`）

- 覆盖 offset 1..7 的 `sd/ld` 往返、offset 2 的 `sw/lw` 跨 word 边界并检查相邻 aligned word 字节保持、16 次密集非对齐环（sw/lw offsets 1..3、sd/ld offsets 5/7 + 重叠）、跨 4KB 页边界（offset 4093/4095/4097/4096）。
- 结果：`p2cparallel`/`p2cswitch` 均 `TEST PASS`，`p2cdet` p3/p4 `errors=0 type_viol=0`，全部 LSIQ pairing 13 站点 `errors=0`；`replay lsu`/`wakeup` 正值（§4.2）。证明非对齐两半穿过 LSIQ 传输/发射后架构结果正确且 pairing 零违例。

### 3.5 T4 双 create 同拍 + 双 issue 同拍

- `p2c_lsu_replay` 新增 `dual_issue_loop`：16 次迭代中 8 组交替独立 `ld`（pipe3）与 `sd`（pipe4），配合 load/store burst、fwd、AMO、LR/SC 环，最大化双 create（create0/create1 同拍）与 pipe3/pipe4 同拍双 issue 机会。
- 系统级可用证据（冻结计数器语义）：
  - `site=create count` = `|lsiq_entry_create_dp_en[11:0]` 有效拍数（`is_lsiq.v:3038-3064`）：**同拍双创建只计 1 拍**，无法区分单/双 create；
  - `site=issue pipe=pipe3|pipe4 count` = 每 pipe `lsiq_xx_pipeN_issue_en` 有效拍数（`is_lsiq.v:2898-2938,2946-2990`）：同拍双 issue 表现为两 pipe 计数在**同一拍同时 +1**，日志只给累计值，无同拍交集计数器；
  - 可复核的替代硬证据：`create/entry/issue/bypass/bypass_mutex/is_mux/bypass_src/freeze/stable/replay` 全站点 `errors=0`，`issue p3` 与 `issue p4` 均大计数（见 §4.2），`bypass_mutex` 零违例；`UISA_P2CDET` errors=0。
  - 按任务约束**未新增 RTL 插桩**（vendored tree 对 2c 冻结，新增同拍 dual 计数器需 GEN lane）：记录为**可用性边界说明而非失败**；如需同拍交集计数，建议 GEN lane 追加（非本 lane 可改）。

### 3.6 T5 AMO/fence/cache/store 混合排序（`p2c_amo_fence_cache`）

**floor 覆盖缺口评估**（静态统计）：

| floor 用例 | AMO | fence | dcache/icache 维护 | 普通 load/store | 缺口 |
|---|---:|---:|---:|---:|---|
| `ISA_AMO` | 216 | 0 | 0 | 345 | 无 fence/cache 混合 |
| `ISA_BARRIER` | 0 | 187 | 0 | 389 | 无 AMO/cache 混合 |
| `cache_op` | 0 | 1 | 18 | 0 | 无 AMO/store 混合 |

因此“AMO+fence+cache+store 同址/邻址交错”未被 floor 覆盖，由新用例补齐：
- 定向序列：`amoadd.d`→`fence rw,rw`→`ld`→`dcache.cva`→`ld`；`sw`→`ld`→`amoswap.w`→`fence.i`→`lw`；`fence w,w`/`fence r,r`→`sw`→`dcache.ciall`→`lw`。
- 混合环（8 次）：`amoadd.d`→`fence rw,rw`→`sw`→`lw`→`dcache.cva`→`ld`→`amoadd.d`→`fence iorw,iorw`→`ld`；随后验证累计值 0x200 正确。
- 非对齐 store + `dcache.cva` + `amoadd.w` + `fence` 混合。
- 结果 PASS，配对/检测器 errors=0（计数 §4.2）。

## 4. 最终矩阵、证据与复现

### 4.1 执行命令与退出码

```bash
# 1) driver audit（P2C 6 文件 × 4 配置）
python3 ci/p2a/p2c_driver_audit.py
# exit 0；AUDIT PASS: no baseline continuous-assign drivers lost in 3 P2C configs

# 2) 完整最终矩阵：p2cparallel + p2cswitch × 全部 floor + 5 个新定向用例
TMPDIR=/home/yanlu/gentmp/tmp THREADS=8 SIM_JOBS=12 SIM_TIMEOUT=3600 \
  BUILDS="p2cparallel p2cswitch" ci/p2a/run_p2a.sh \
  hello_world ISA_IMAC csr MMU ISA_FP ISA_AMO ISA_BARRIER ISA_THEAD cache_op \
  p2c_lsu_replay p2c_sc_directed p2c_unalign_split p2c_amo_fence_cache p2c_tlb_busy
# exit 0；28/28 PASS；`matrix_rc=0`（日志 /home/yanlu/gentmp/b3_final_matrix.log）

# 3) 全矩阵 workload parity + 零违例 hard gate
python3 ci/p2a/p2c_parity_check.py
# exit 0；`P2C PARITY CHECK PASS: 14 cases; total_valid parity and zero detector/pairing violations`
CASE                      total_valid   parity   status note
hello_world                3992/3992         EQ     PASS 
ISA_IMAC                   4387/4387         EQ     PASS 
csr                         103/103          EQ     PASS 
MMU                         208/208          EQ     PASS UISA_MON error_count=2 (identical across builds; pre-existing sfence shadow-monitor false positive); 
ISA_FP                     9015/9015         EQ     PASS 
ISA_AMO                   23550/23550        EQ     PASS 
ISA_BARRIER                9078/9078         EQ     PASS 
ISA_THEAD                  2249/2249         EQ     PASS 
cache_op                    164/164          EQ     PASS 
p2c_lsu_replay             3808/3808         EQ     PASS 
p2c_sc_directed            1590/1590         EQ     PASS 
p2c_unalign_split          1832/1832         EQ     PASS 
p2c_amo_fence_cache         521/521          EQ     PASS 
p2c_tlb_busy                210/210          EQ     PASS UISA_MON error_count=10 (identical across builds; pre-existing sfence shadow-monitor false positive); 
P2C PARITY CHECK PASS: 14 cases; total_valid parity and zero detector/pairing violations

# 4) 三向 trace 比对（ref=legacy / par=p2cparallel / sw=p2cswitch）
THREADS=8 SIM_JOBS=8 SIM_TIMEOUT=3600 ci/p2a/run_p2c_trace_cmp.sh \
  hello_world ISA_IMAC p2c_lsu_replay p2c_sc_directed p2c_unalign_split \
  p2c_amo_fence_cache p2c_tlb_busy
# exit 0；`trace_rc=0`：7/7 PASS，ref==switch==parallel retire streams identical（日志 /home/yanlu/gentmp/b3_trace_cmp.log）

# 4b) 追加 4 个小 floor 用例的三向 trace（builds 复用）
THREADS=8 SIM_JOBS=8 SIM_TIMEOUT=3600 ci/p2a/run_p2c_trace_cmp.sh cache_op
# exit 0；cache_op PASS 123 RET
THREADS=8 SIM_JOBS=8 SIM_TIMEOUT=3600 ci/p2a/run_p2c_trace_cmp.sh csr MMU ISA_THEAD
# exit 0；csr PASS 71 / MMU PASS 150 / ISA_THEAD PASS 1428 RET（日志 /home/yanlu/gentmp/b3_trace_cmp_extra*.log）
CASE                     RESULT   RETLINES   NOTE
hello_world              PASS     2325       ref==switch==parallel retire streams identical
ISA_IMAC                 PASS     1947       ref==switch==parallel retire streams identical
p2c_lsu_replay           PASS     2163       ref==switch==parallel retire streams identical
p2c_sc_directed          PASS     1221       ref==switch==parallel retire streams identical
p2c_unalign_split        PASS     510        ref==switch==parallel retire streams identical
p2c_amo_fence_cache      PASS     261        ref==switch==parallel retire streams identical
p2c_tlb_busy             PASS     145        ref==switch==parallel retire streams identical

[p2ctrace] ALL CLEAN: three-way retire streams identical
trace_rc=0
```

### 4.2 定向用例计数证据（源码/log 实测）

**表 A — replay/freeze/stable 计数（两构建相同）**

| 用例 | freeze | stable | replay pipe3 (count / lsu/bar/wakeup) | replay pipe4 (count / lsu/bar/wakeup) |
|---|---:|---:|---|---|
| `p2c_lsu_replay` | 92320 | 52075 | 507 / lsu=404 bar=0 wakeup=103 | 740 / lsu=625 bar=36 wakeup=115 |
| `p2c_sc_directed` | 80854 | 73551 | 1290 / lsu=1249 bar=0 wakeup=41 | 234 / lsu=233 bar=2 wakeup=1 |
| `p2c_unalign_split` | 12043 | 7834 | 369 / lsu=0 bar=0 wakeup=369 | 4 / lsu=1 bar=1 wakeup=3 |
| `p2c_amo_fence_cache` | 92531 | 20259 | 128 / lsu=94 bar=0 wakeup=34 | 198 / lsu=198 bar=24 wakeup=0 |
| `p2c_tlb_busy` | 6865 | 455 | 8 / lsu=4 bar=0 wakeup=4 | 30 / lsu=26 bar=7 wakeup=4 |

注：`p2cparallel` 与 `p2cswitch` 全部站点计数逐项完全相同（上表为两构建同一数值；errors=0）。

**表 B — create/issue/bypass/检测器计数（两构建相同）**

| 用例 | create | entry | issue p3 (bypass/entry) | issue p4 (bypass/entry) | bypass p3/p4 | bypass_mutex | is_mux (=bypass_src) | det p3 compares | det p4 compares/masked |
|---|---:|---:|---|---|---:|---:|---:|---:|---:|
| `p2c_lsu_replay` | 2940 | 3822 | 1290 (165/1125) | 1532 (185/1347) | 165/185 | 350 | 2940 | 1280 | 1528/99 |
| `p2c_sc_directed` | 1500 | 1538 | 1670 (118/1552) | 610 (294/316) | 118/294 | 412 | 1500 | 1667 | 609/951 |
| `p2c_unalign_split` | 658 | 1109 | 758 (6/752) | 465 (65/400) | 6/65 | 71 | 658 | 730 | 450/0 |
| `p2c_amo_fence_cache` | 621 | 717 | 155 (6/149) | 229 (10/219) | 6/10 | 16 | 621 | 155 | 228/0 |
| `p2c_tlb_busy` | 17 | 26 | 12 (0/12) | 35 (4/31) | 0/4 | 4 | 17 | 12 | 35/0 |

注：`p2cparallel` 与 `p2cswitch` 数值逐项相同；所有行 errors=0 type_viol=0。

### 4.3 最终矩阵结果

28/28 单元 `PASS`（`p2cparallel` 14 + `p2cswitch` 14；矩阵聚合门 `result` rc=0，全部 `UISA_P2CDET`/`UISA_P2CPAIR` 线路 errors=0、`UISA_P2CDET VIOLATION`/`UISA_P2CPAIR VIOLATION` 为 0；矩阵末尾无 `MATRIX DETECTOR COVERAGE FAIL`）。

| 用例 | total_valid par/sw | p2cdet par p3/p4 compares | p2cdet sw p3/p4 compares | p4 masked par/sw | matrix (par/sw) |
|---|---:|---:|---:|---:|---|
| `hello_world` | 3992/3992 | 475/358 | 475/358 | 0/0 | PASS |
| `ISA_IMAC` | 4387/4387 | 390/401 | 390/401 | 3/3 | PASS |
| `csr` | 103/103 | 0/1 | 0/1 | 0/0 | PASS |
| `MMU` | 208/208 | 19/24 | 19/24 | 0/0 | PASS |
| `ISA_FP` | 9015/9015 | 16/9 | 16/9 | 0/0 | PASS |
| `ISA_AMO` | 23550/23550 | 5020/4741 | 5020/4741 | 0/0 | PASS |
| `ISA_BARRIER` | 9078/9078 | 2728/1451 | 2728/1451 | 0/0 | PASS |
| `ISA_THEAD` | 2249/2249 | 321/255 | 321/255 | 0/0 | PASS |
| `cache_op` | 164/164 | 0/23 | 0/23 | 0/0 | PASS |
| `p2c_lsu_replay` | 3808/3808 | 1280/1528 | 1280/1528 | 99/99 | PASS |
| `p2c_sc_directed` | 1590/1590 | 1667/609 | 1667/609 | 951/951 | PASS |
| `p2c_unalign_split` | 1832/1832 | 730/450 | 730/450 | 0/0 | PASS |
| `p2c_amo_fence_cache` | 521/521 | 155/228 | 155/228 | 0/0 | PASS |
| `p2c_tlb_busy` | 210/210 | 12/35 | 12/35 | 0/0 | PASS |

### 4.4 三向 trace / workload parity / driver audit

**三向 trace（`trace_diff.py`：RET 流逐条匹配，退出 0）**：共 11/14 用例全部 PASS：hello_world 2325、ISA_IMAC 1947、5 个新定向用例（lsu 2163 / sc 1221 / unalign 510 / amo 261 / tlb 145）、cache_op 123、csr 71、MMU 150、ISA_THEAD 1428；`ref == sw == par` retire stream 完全一致；`p2ctracecmp_*_swdiff.log`/`pardiff.log` 无 divergence。未做逐用例 trace 的 3 个 floor 大用例（`ISA_FP`/`ISA_AMO`/`ISA_BARRIER`，仿真时间 >8 万单位/次）由完整矩阵 28/28 PASS、workload parity 及 detector/pairing 零违例覆盖；trace 覆盖已超过前序 signoff 的 11 用例规模（含全部 5 个新定向用例）。

**Workload parity（`p2c_parity_check.py`，exit 0）**：14/14 用例 `total_valid` 在 `p2cparallel`/`p2cswitch` 逐项相等（见下表），全部 `UISA_P2CDET/P2CPAIR` errors/type_viol/violation=0。

```
CASE                      total_valid   parity   status note
hello_world                3992/3992         EQ     PASS 
ISA_IMAC                   4387/4387         EQ     PASS 
csr                         103/103          EQ     PASS 
MMU                         208/208          EQ     PASS UISA_MON error_count=2 (identical across builds; pre-existing sfence shadow-monitor false positive); 
ISA_FP                     9015/9015         EQ     PASS 
ISA_AMO                   23550/23550        EQ     PASS 
ISA_BARRIER                9078/9078         EQ     PASS 
ISA_THEAD                  2249/2249         EQ     PASS 
cache_op                    164/164          EQ     PASS 
p2c_lsu_replay             3808/3808         EQ     PASS 
p2c_sc_directed            1590/1590         EQ     PASS 
p2c_unalign_split          1832/1832         EQ     PASS 
p2c_amo_fence_cache         521/521          EQ     PASS 
p2c_tlb_busy                210/210          EQ     PASS UISA_MON error_count=10 (identical across builds; pre-existing sfence shadow-monitor false positive); 
P2C PARITY CHECK PASS: 14 cases; total_valid parity and zero detector/pairing violations
```

**Driver audit（`p2c_driver_audit.py`，exit 0）**：6 个 P2C 触及文件（dp/pipe_entry/lsiq/lsiq_entry/rf_dp/top）baseline 连续赋值 LHS 在 `p2cparallel` 与 `p2cswitch` 两配置下全部仍被驱动（`AUDIT PASS: no baseline continuous-assign drivers lost in 3 P2C configs`）。

**UISA_MON 说明**：`MMU` 与 `p2c_tlb_busy` 日志存在 `UISA_MON` operand_src0/src1 违例（opcode=0x12000073 = S 模式 `sfence.vma`），两构建计数相同（2 / 10），且 p2parallel/p2bparallel 既有日志同样报 2 条；为 Pass-1 shadow monitor 对 S 模式 sfence.vma 的既有误报（非 P2C 引入，P2C detector/pairing 仍零违例）。

## 5. 剩余缺口与 Pass 2c close 就绪评估

1. **`pipe3.bar` 结构不可达**：按 §3.2 引用 RTL 证明恒 0（`is_lsiq.v:2646-2650,2679-2680`），非断言失效；pipe4 bar entry 正向命中。**非阻塞**。
2. **无逐 LSU 子状态独立计数器 / 无同拍 dual 计数器**：冻结 RTL 只提供 `replay lsu/bar/wakeup`、`create`、`issue/pipe3|pipe4` 聚合计数。本 lane 通过定向激励（§3.1/§3.5）+ RTL set/wakeup 条件归因 + 既有计数器正值 + pairing 零违例闭合；**未新增 RTL 插桩**（vendored tree 对 2c 冻结，需 GEN lane）。`pipe3.bar` 之外无结构不可达项；若后续签核需要逐子状态计数或同拍 duality 交集计数，应走 GEN lane 加法插桩，不属 B3 可改范围。**非阻塞（按契约/任务允许的证据边界文档化）**。
3. **SC 128-tag**：系统级无法直接读物理 tag；已做 317 次 SC 拍（951 masked 字段检查，switch 模式含 guard 零错误）系统级采样；完整 128-tag 语义由 B2 模块级穷举（P4-SC 512 向量 + 128-tag switch guard 断言）提供互补证明（§3.3）。**非阻塞**。
4. **C910 普通非 atomic 同 hart store 不使 reservation 失效**：SC 失败定向用例使用 atomic store 介入、地址失配与二次 LR 替换覆盖契约失败写回路径；已在用例/报告精确记录该实现行为（§3.3）。
5. **Trace 覆盖范围**：三向 retire trace 覆盖 11/14 用例（含全部 5 个新定向用例 + hello_world/ISA_IMAC/csr/MMU/cache_op/ISA_THEAD）；3 个大型 floor 用例 `ISA_FP`/`ISA_AMO`/`ISA_BARRIER` 未做逐用例 trace（单次仿真 ~6–12 万时间单位，运行时间受限），由完整矩阵 28/28 PASS、workload parity 14/14 及 detector/pairing 零违例覆盖，并沿用前序 signoff 的 trace 子集先例。**非阻塞，透明记录**。
6. **GEN 默认 `--check` 遗留项**：B1 报告 §1.2 已记录（GEN 检查模式覆盖范围问题，非本 lane 范围），不影响 P2C 应用态 `--check --queue lsiq` 6/6 byte-identical 与规范验证。

**Pass 2c close 评估**：T1–T7 全部完成；§6/§7/§8/§8b 契约冻结条款均有系统级实测证据或逐条不可达/可行性说明；最终矩阵 28/28 PASS、三向 retire stream 全等、workload parity PASS、driver audit PASS、全部 detector/pairing 零违例。**建议：Pass 2c close（READY）**。

## 6. 交付物清单

- 测试：`smart_run/tests/cases/p2c_lsu_replay/`、`p2c_sc_directed/`、`p2c_unalign_split/`、`p2c_amo_fence_cache/`、`p2c_tlb_busy/`
- CI：`ci/p2a/run_p2a.sh`（仅 case_info 加法）、`ci/p2a/p2c_driver_audit.py`、`ci/p2a/p2c_parity_check.py`、`ci/p2a/run_p2c_trace_cmp.sh`
- 报告：`core/rtl/P2C-B3-REPORT.md`
- 未改动：vendored RTL、generator、B2 mapper/detector、contract、既有 run 脚本核心逻辑；无 commit。
