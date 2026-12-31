# Pass 3 P3-E 报告：验证 / CI 收口与最终门禁（Pass 3 Closure）

> Lane：**P3-E**（验证 / CI 收口；P3-CONTRACT v1.1 §11 / §12.1 / §13）。
> 契约基线：`core/rtl/P3-CONTRACT.md` v1.1（commit `1c53293`，tag
> `pass3-contract-frozen`）。当前 HEAD：`74aadfc`（P3-B `8593786`、P3-D
> `40774a2`、P3-C `df6094c` + integration `74aadfc` 全部落地）。
> 写域遵守 §12.1：仅新增 `ci/nwisa/**`、`core/tb/p3e_*` /
> `core/tb/tb_p3e_splice_smoke.v` / `core/tb/run_p3e_splice_smoke.sh` 与本
> 报告；**未修改 RTL / vendor / 冻结 golden / 契约文档 / 既有 RTL TB**；无
> commit。
>
> **重要结论（诚实登记）**：默认/legacy 中性、双确定性生成器、NWISA 单元
> TB、D1–D4 回归、真实 splice 元数据冒烟均实测通过；但 **NWISA C910 全芯片
> 集成编译未通过**（`ct_iu_bju.v` 缺 port 方向声明、`ct_idu_is_dp.v` 对
> output net 做过程赋值、`ct_core.v` 3-bit 索引 `[3]` 越界），均位于 P3-C/P3-D
> 已落地 vendor 生成物中、不在 P3-E 写域，本 lane 不修 RTL。因此
> `NWDEC_P3_GATE FINAL` 如实为 **非 0**（仅该编译硬门失败）。

---

## 0. 交付物一览

| # | 交付物 | 状态 | 文件 |
|---|---|---|---|
| 1 | token identity 固化脚本 | 完成 | `ci/nwisa/token_identity.py`、`ci/nwisa/token_identity_nwisa.sh` |
| 2 | NWISA block audit + 双生成器确定性证据 | 完成 | `ci/nwisa/p3_nwisa_block_audit.py` |
| 3 | NWISA×P2*/SHADOW 静态互斥 / define 组合检查 | 完成（含 1 项偏差登记） | `ci/nwisa/mutual_exclusion_check.py` |
| 4 | 构建配置矩阵（default/legacy P2/NWISA standalone/NWISA integration） | 完成（NWISA 集成编译失败如实登记） | `ci/nwisa/build_matrix.py`、`ci/nwisa/build_matrix_nwisa.sh` |
| 5 | 生成器 `--check` 收集器 | 完成 | `ci/nwisa/gen_checks.py` |
| 6 | 缺失冻结 FINAL 行适配器（TAP/BFI/PRED） | 完成 | `ci/nwisa/p3_final_adapters.py` |
| 7 | 真实 splice 元数据冒烟 TB + generator + golden checker | 完成 | `core/tb/p3e_splice_smoke_gen.py`、`core/tb/tb_p3e_splice_smoke.v`、`core/tb/p3e_splice_smoke_check.py`、`core/tb/run_p3e_splice_smoke.sh` |
| 8 | `NWDEC_P3_GATE FINAL` 硬门解析/聚合脚本 | 完成 | `ci/nwisa/p3_gate.py` |
| 9 | 全收口一键脚本 | 完成（可复现） | `ci/nwisa/run_p3_closure.sh` |
| 10 | Pass 3 收口报告 | 完成 | 本文件 `core/rtl/P3-E-REPORT.md` |

---

## 1. 硬门 ①–⑤ 状态与证据

### 1.1 逐门状态表

| 硬门 | 状态 | 关键证据 / 说明 |
|---|---|---|
| ① 默认/legacy 中性 + 确定性生成 + block audit + NWISA 可 lint/编译 + baseline/floor/shadow | **部分通过 / FAIL** | token identity 6 配置全 `ok=1`；双 `surgery --check` + 全部生成器/自检 `rc=0`；block audit `check=1 audit_errors=0`；baseline 2/2、floor 7/7、shadow 5/5 全 PASS；互斥矩阵 `matrix_combines=0`；但 **NWISA C910 全芯片集成编译失败**（Verilator 71 errors / iverilog 88 errors，根因见 §3），且编译期互斥 guard 缺失（`code_guard=0`，偏差登记） |
| ② NWISA 独立 TB 全绿 + MMT 报告 + D4 meta tap TB | **PASS** | MMT/PCFIFO/BJU/BIQ/ROBPC/SIDEBAND/TAP/BFI/PRED 冻结行全部 `errors=0` / `mismatches=0` / `violations=0`；附加 D4_META、PCF_ADAPTER、FAULT、BIQCONSUME 全零错；MMT 读口/时序/面积报告在 `P3-C-REPORT.md` §1 |
| ③ 真实 splice 元数据冒烟 | **PASS**（best-reading，bridge gap 显式 TB 注入） | `NWDEC_P3_SPLICE FINAL frames=11 bundles=11 uops=14 meta_matched=14 errors=0`；11 bundle/14 µop/6 CF pcfifo create/11 MMT write/14 ROB retire 全字段与独立 Python golden 一致；illegal/fetch-exc 占位 `trap_present=0`、`macro_t.exception_*` 权威、MMT exception 字段保持 0；架构与注入边界见 §2 |
| ④ 不声称架构执行 + D1–D4 回归 + D4 golden/selfcheck | **PASS** | D2/D3/D4 FINAL 全 `errors=0/mismatches=0/violations=0`；D1 harness 174+368 `schema_errors=0`；D4 golden selfcheck `rc=0`；本报告明确**不声称 NWISA 架构执行/switch 完成** |
| ⑤ `NWDEC_P3_GATE FINAL` | **FAIL（非 0）** | 见 §1.3；唯一失败项为硬门 ① 中的 NWISA C910 集成编译 |

### 1.2 门 ① 子项实测（精确命令 + 退出码）

| 检查 | 命令 | 退出码 | 结果 |
|---|---|---:|---|
| token identity | `bash ci/nwisa/token_identity_nwisa.sh <log>` | 0 | 14 个 P3 触碰 vendor 文件 × 6 配置（`none/SHADOW/SHADOW_P2/SHADOW_P2_P2B/SHADOW_P2_P2B_P2C/SHADOW_P2_P2B_P2C_P2D`）全 `NWDEC_P3_TOKEN_IDENTITY cfg=... ok=1` |
| 双 surgery + block audit | `python3 ci/nwisa/p3_nwisa_block_audit.py` | 0 | `NWDEC_P3_NWISA_SURGERY check=1 audit_errors=0`；`vendor_surgery --check --queue all`、`nwisa_surgery --check` 均 byte-identical；grep audit 无未标记/非受管 NWISA ifdef |
| 生成器/自检 | `python3 ci/nwisa/gen_checks.py` | 0 | 12 项 `NWDEC_P3_GENCHECK ... rc=0`（vendor_surgery / nwisa_surgery / uisa_gen / nwisa_uop_map / golden selfcheck / d2_gen_fmt_lut / nwisa_gen_d4_directed / nwisa_gen_dlc_matrix / nwisa_gen_corpus / nwisa_dec_tables / p3b_ifu_surgery / nwisa_p3d_anchor_check） |
| 互斥静态检查 | `python3 ci/nwisa/mutual_exclusion_check.py` | 0 | `NWDEC_P3_MUTEX matrix_combines=0 code_guard=0 errors=0`（配置从不组合；**源码缺编译期 `error` guard**，偏差登记） |
| 构建矩阵 | `bash ci/nwisa/build_matrix_nwisa.sh <log>` | **1** | default + SHADOW + P2/P2B/P2C/P2D/SWITCH 7 个 chip 配置与 14 个 NWISA standalone 模块 lint 全 `rc=0`；**`NWISA_C910` chip `rc=1`**（见 §3） |
| baseline | `THREADS=16 REBUILD_SIM=1 TMPDIR=... bash ci/baseline/run_baseline.sh` | 0 | hello_world / ISA_IMAC 2/2 `TEST PASS`（重建 default `obj_dir/Vtop`） |
| floor | `THREADS=16 TMPDIR=... bash ci/floor/run_floor.sh` | 0 | csr/MMU/ISA_FP/ISA_AMO/ISA_BARRIER/ISA_THEAD/cache_op 7/7 PASS |
| shadow | `THREADS=16 REBUILD_SIM=1 TMPDIR=... bash ci/shadow/run_shadow.sh hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER` | 0 | 5/5 PASS（重建 `obj_dir_shadow`，`error_count=0 violations=0`） |

> token identity 基线 ref 固化为 **`1c53293`（`pass3-contract-frozen`）**：
> 该树包含 Pass 2 的 vendor 生成物但不含任何 NWISA 块，是 Pass 3 的
> “pristine pre-P3 vendor 树”；`vendor-openc910-baseline` 早于 Pass 2
> surgery，在带 `UISA_P2*` define 的 legacy 配置下会与合法 Pass 2 块产生
> 非中性差异，故不作为 P3 对照基线。方法：`git show <ref>:<path>` +
> `verilator -E` + 去注释/`line 指令/split token 精确比较；NWISA 配置不与
> 基线比较（按契约仅用 block audit + compile 证明）。

### 1.3 `NWDEC_P3_GATE FINAL` 实测结果

```
NWDEC_P3_GATE_NOTE mutex_compile_guard=0(config matrix never combines)
NWDEC_P3_GATE_FAIL gate1_build_NWISA_C910
NWDEC_P3_GATE FINAL errors=1 failures=gate1_build_NWISA_C910
```

（完整聚合输出见 `ci/nwisa/p3_gate.py` 运行时 stdout / 证据日志
`gate.log`；失败枚举来自实际日志解析，未屏蔽。若后续 lane 修复 §3 的
vendor 集成缺陷，重新运行 `ci/nwisa/run_p3_closure.sh` 即可使该行变为
`errors=0 failures=none`。）

---

## 2. 真实 splice 元数据冒烟（硬门 ③）：架构与注入边界

驱动：`TMPDIR=/home/yanlu/gentmp/tmp bash core/tb/run_p3e_splice_smoke.sh <workdir>`，实测
`rc=0`；`NWDEC_P3_SPLICE FINAL frames=11 bundles=11 uops=14 meta_matched=14 errors=0`。

### 2.1 数据通路（RTL-real vs TB-injected，逐项透明）

| 阶段 | 实现 | 类别 | 说明 |
|---|---|---|---|
| C910 IFU fetch beat | ifdp 128-bit halfword 精确切片 + way0/way1 mux + halfword vpc + line 粒度 `acc_err/pgflt`（与 `tb_p3b_splice.v` 同源、对照 `ct_ifu_ifdp.v` 行号复核） | **TB 模型** | 不能声称全 vendor `ct_ifu_top` RTL 仿真（需 icache/SoC 环境，P3-B 报告 §8 已登记）；生成 `ct_ifu_top` 的 tap 实例化/连线由 `nwisa_surgery --check` + `p3b_ifu_surgery --check` 静态证明 |
| tap | `ct_nwisa_ifu_tap`（真实） | **RTL-real** | `fetch_addr/wmask/exc_vec` 检查 `tap_err=0` |
| redirect/flush | `ct_nwisa_redirect_adapter`（真实），所有 redirect 源 tie 0 | RTL-real / 固定输入 | 本冒烟为顺序 fetch 流，不驱动架构重定向（Pass 4/7 归属） |
| FAB/framer/BFI | `ct_nwisa_bfi_wrap`（真实）→ `ct_nwisa_decode_core`（真实 D3）→ `ct_nwisa_uop_emit`+`ct_nwisa_uop_map`（真实 D4） | **RTL-real** | `bfi_frames=11 dbr_frames=11`，D4 `mon_violations=0` |
| MMT | `ct_nwisa_mmt`（真实 allocator + 写/读口） | **RTL-real** | 11 次 `meta_wr_en`，每条 entry 由 golden 校验；`mmt_err=0`，`mmt_live=11` |
| pcfifo 创建/静态记录/完成 | `ct_nwisa_pcf_create_adapter` + `ct_nwisa_bju_pcfifo`（真实） | **RTL-real** | 6 个 CF 宏（JMP/CALL/RET/INDIRECT/TRAP×2）创建 idx 0..5，静态记录逐字段校验 |
| BJU 目标/返回元数据 | `ct_nwisa_bju_arm`（真实；`guard_taken_i=1`、`mmu_en=0`、`src0_value=0x80000100` stub 输入，`trap_present_i` 取自 MMT 读口） | RTL-real / 固定 stub 输入 | 完成回写真实写入 pcfifo；`BJU` 日志逐字段对 golden（next/taken/trap/link/view_consistent） |
| ID 边界打包 | `ct_nwisa_sb_assemble` + 4×`ct_nwisa_biq_view`（真实） | **RTL-real** | 26-bit sideband + 81-bit BIQ 与 golden 逐位一致 |
| ID→IR | vendor `ct_idu_id_dp` → `ct_idu_ir_dp` 真实寄存器 | **RTL-real 模块 + TB 注入 legacy 写使能** | 因 **bridge gap**（P3-C 补充 §8.3 item 6）：`ct_core` 未构造 D4→IDU 3-slot legacy 指令/valid/gateclk 桥，vendor sideband 寄存器与 legacy 写使能同拍；本 TB 在集成边界注入 `ctrl_dp_id_stall` / `ctrl_ir_stall` 的写窗口，直接驱动真实 `nwisa_sb_id_in[103:0]`（契约 §5.1 字段流）。ID/IR 输出逐 slot 与 golden sideband 一致 |
| IR→IS | vendor `ct_idu_is_pipe_entry` ×4（真实） | **RTL-real 模块 + TB 注入 slot 映射/写使能** | 未实例化 vendor `ct_idu_is_dp`：其生成 NWISA 块对 `output wire` 做过程赋值，见 §3 编译缺陷；TB 显式替代其 slot 选择与 `x_create_dp_en`，IR sideband 仍真实进入 `ct_idu_is_pipe_entry` 并读回 `x_read_nwisa` |
| IS→ROB | `ct_nwisa_rob_meta`（真实；vendor `ct_rtu_rob` 内实际实例化的新模块） | **RTL-real 模块 + TB 注入指针/读 shadow 控制** | 未实例化 `ct_rtu_rob`（内部指针生成属 vendor 巨型模块且顶层集成编译受阻）；TB 注入 create one-hot 指针/retire read 指针与 shadow 控制，真实侧带数组存储与 retire shadow 读出；ROB retire sideband 逐 slot 与 golden 一致 |
| ROB PC / 返回点 | `ct_nwisa_rob_pc`（真实） | **RTL-real** | 每 µop `cur_pc=bundle_pc`、last `next_bundle_pc`、`fault_pc`、`trap_pc`、`seq_pc` 全与 golden 一致；pcfifo pop 135-bit record 逐字段对 golden |
| 架构执行 | 无 | — | **不声称 NWISA 架构执行/switch 完成**；无 commit/exception/CSR 写；`rtu_cp0_epc/mtval` 未改 |

### 2.2 注入 fetch 流与 golden 模型

- 11 个 bundle 顺序布局于 `0x80000000..0x80000050`（10 个 8B + 末尾
  1 个 fetch-exc）：
  1. `alu.add.w.reg`（SEQ）
  2. `br.jmp.direct`（direct JMP，target 0x80000018）
  3. `br.call.direct`（direct CALL，link=pc+8）
  4. `br.ret`（RET，src0 const）
  5. `br.jmp.indirect_r1`（INDIRECT_BR）
  6. `sys.syscall`（TRAP，`trap_present=1`）
  7. `amo.add.d.base`（4-piece 宏，piece sideband/`cur_pc` 不递增验证）
  8. `sys.nop`（SEQ）
  9. `DLC-02.reserved_nonzero.01`（decoder-illegal 占位：`macro_t.exception_class=4,valid=1`，MMT exception 字段=0，`trap_present=0`）
  10. `sys.ebreak`（TRAP，`trap_present=1`）
  11. `fetch_exc_line_start @0x80000050`（`acc_err` 异常 beat，`vec=1`：`macro_t.exception_class=1,valid=1`，MMT exception 字段=0，`trap_present=0`，MMT `bundle_len=0`）
- 6 个 fetch beat（5 个 normal 16B line，way0/way1 互补 + way mux 交替；
  1 个 exception beat），全部经真实 tap→BFI→D3→D4。
- golden 由冻结 `core/tb/nwisa_golden_decode.py` +
  `core/tb/nwisa_uop_map_golden.py` 独立计算（不读 RTL）；校验项：
  `META` 写 tap（pc/len/fmt/cf/trap）、`PCREATE` 静态记录/idx、
  `PKT` 每槽 49-bit `macro_t` / 26-bit sideband / 81-bit BIQ、
  `TRANS` ID/IR/IS 每槽 sideband 一致、`BJU` 6 个 CF 宏 arm 输出、
  `RET` MMT 99-bit entry + ROB PC/返回点 + pop 135-bit record、`STAT`
  计数器（frames/bundles/uops/tap_err/D4/MMT）。
- `meta_matched=14` 语义：14 个 uop 记录（sideband+MMT+ROB PC+pop）全部
  逐字段 matched；`errors=0` 表示零 mismatch/零 TB 违规。

### 2.3 bridge-gap 裁决

**裁决：契约可满足（采用选项 a，TB 注入写使能/控制，全透明登记），无 STOP。**
该裁决仅覆盖“元数据搬运路径在模块级真实 RTL 上可被驱动/观测”；**不**声称
已经补上 `ct_core` 的 D4→IDU legacy 指令桥。对 Pass 4 的直接影响：
- Pass 4/5 若要在 NWISA 构建中让语义 µop 真正经 IDU/RTU/ROB 退休/提交，
  必须先实现一项之一：(a) D4 egress 4-slot → vendor ID 3-slot legacy
  instruction/valid/gateclk bridge（含占位指令语义），或 (b) 在 vendor
  IDU/ROB 增加 NWISA 独立写使能/valid 分量（不改默认 token）。当前
  `ct_core` 只有 sideband 接线，legacy valid/gateclk 仍为 0（P3-C 补充
  §8.3 item 6），因此真实架构执行/退休提前到 Pass 4 前不可用。
- 冒烟已证明 MMT/BIQ/BIQ-view/ROB-PC/返回点元数据公式在真实 RTL 中正确；
  Pass 4 GROUP 门控/Macro ROB 只需替换释放源（`last` retire placeholder）
  并复用现有 MMT ref/字段布局。
- 若要运行**无 TB 注入**的 `ct_core` 级全链冒烟，必须先关闭 §3 的集成
  编译缺陷（`ct_iu_bju` port 方向、`ct_idu_is_dp` output reg、`ct_core`
  `nwisa_biq_oor/rsvd/norm` 位宽）并补上上述 bridge；这些均需跨
  P3-C 单 owner / 生成器改动，不在 P3-E 写域。

---

## 3. NWISA 集成编译失败（硬门 ① 唯一实测失败项；不在 P3-E 写域）

### 3.1 Verilator（契约 §10.1 NWISA 构建目标）

命令（`ci/nwisa/build_matrix.py` 的 `NWISA_C910` 配置）：
`verilator --lint-only -Wno-fatal -Wno-NULLPORT --no-timing --top-module top
+define+NO_DUMP +define+NWISA_FRONTEND +define+UISA_NWISA_PROFILE
+incdir+core/generated -f ../logical/filelists/sim_verilator.fl core/rtl/ct_nwisa_*.v`
→ **rc=1，71 个 `%Error`（`--error-limit 0` 诊断运行）；构建矩阵默认
error-limit 在 50 条处报告 51 行（50 errors + exiting）**：
- `C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_bju.v:99-133`：36 个错误
  （35 个 `BJU_PORT_LIST` 端口缺 `input`/`output` 方向声明 + `nwisa_biq_view`
  未声明）；`ct_iu_bju.v:595` 使用 `nwisa_biq_view` 找不到定义。
- `C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_top.v:1112-1146`：35 个
  `Instance attempts to connect to '...', but it is a variable`（上游
  `ct_iu_bju` 端口缺方向导致）。
- **根因**：P3-D staged `ct_iu_bju.blocks.vh` 仅含 `BJU_PORT_LIST`，未含
  对应的 `input/output` 声明；P3-C 转录生成后未做全芯片 NWISA lint。

### 3.2 Icarus 补充证据（`-s ct_core`，全 vendor filelist + `ct_nwisa_*.v`）

`iverilog` rc=88，额外暴露两处集成缺陷：
- `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_is_dp.v:7483-7511`：对
  `output [25:0] idu_rtu_rob_create{0,1,2}_nwisa_sb`（声明为默认 wire，
  lines 825-828）在 `always @(*)` 中做过程赋值（非法 l-value）。应改为
  `output reg` + `assign` 或组合 `assign`。
- `C910_RTL_FACTORY/gen_rtl/cpu/rtl/ct_core.v:5655-5657`：`nwisa_biq_oor/
  rsvd/norm` 在 lines 2356-2358 声明为 `wire [2:0]`，但 4 个
  `ct_nwisa_biq_view` 实例索引 `[3]`（应 `[3:0]`）。
- 另有 `ct_iu_bju` 端口方向同级错误（与 Verilator 同源）。

### 3.3 影响与建议（交接 P3-C / 后续 lane）

- 这些是**真实全芯片 NWISA 构建阻断项**，未用 `-Wno-*` 屏蔽或伪造编译
  通过；`ci/nwisa/build_matrix.py` 对 `NWISA_C910` 如实输出 `rc=1`。
- 建议后续单 owner 通过确定性生成器（`core/generator/nwisa_surgery.py`
  或 P3-D anchor spec 修订）补齐 `ct_iu_bju` port 方向声明、将
  `ct_idu_is_dp` 三个 output 改为 `wire`+`assign`（或 `output reg`）、把
  `ct_core` 三个诊断 wire 改为 `[3:0]`，并重跑本 lane
  `ci/nwisa/build_matrix_nwisa.sh` + `ci/nwisa/run_p3_closure.sh`。
- 本 lane 未修改任何 vendor/RTL/golden/契约文件（`git status` 仅本 lane
  新增文件）。

---

## 4. 单元 TB 证据汇总（§11.3 冻结 FINAL 行）

实测全量收集（均由本 lane 最终状态下重新执行对应脚本产生，日志在
`/home/yanlu/gentmp/tmp/p3e/logs/` 与 `/tmp/opencode/p3e_*`）：

| FINAL 行（冻结格式） | 实测值 | 来源 / 说明 |
|---|---|---|
| `NWDEC_P3_TOKEN_IDENTITY cfg=none ok=1`（及 SHADOW/SHADOW_P2/SHADOW_P2_P2B/SHADOW_P2_P2B_P2C/SHADOW_P2_P2B_P2C_P2D） | 6/6 `ok=1` | `ci/nwisa/token_identity_nwisa.sh` |
| `NWDEC_P3_NWISA_SURGERY check=1 audit_errors=0` | 通过 | `ci/nwisa/p3_nwisa_block_audit.py` |
| `NWDEC_P3_MMT FINAL ops=1854 alloc=1014 rel=640 max_occ=32 full_bp=12 flush_clears=17 live_after_flush=0 errors=0` | 通过 | `run_p3c.sh`（原行直接输出） |
| `NWDEC_P3_PCFIFO FINAL depth=32 creates=2494 pops=1850 reads=1262 max_occ=32 full_bp=373 flush_clears=30 create_gated=502 errors=0` | 通过 | `run_nwisa_p3d.sh`（原行） |
| `NWDEC_P3_BJU FINAL cases=5142 direct=1778 indirect=1651 misalign=1855 range_canon=782 link=874 cmplt=2635 errors=0` | 通过 | `run_nwisa_p3d.sh`（原行） |
| `NWDEC_P3_BIQ FINAL vectors=412 fields=34608 mismatches=0 errors=0` | 通过 | `run_p3c.sh`（原行） |
| `NWDEC_P3_ROBPC FINAL cases=413 macros=413 retires=413 mismatches=0 errors=0` | 通过 | `run_p3c.sh`（原行） |
| `NWDEC_P3_SIDEBAND FINAL uops=1200 checks=2745 violations=0` | 通过 | `run_p3c.sh`（原行） |
| `NWDEC_P3_TAP FINAL checks=1257 beats=59 errors=0` | 通过（适配） | `p3_final_adapters.py` 从 `P3B_SPLICE TB_SUMMARY` 派生：`checks=1257 beats=59 errors=violations(0)+tap_err(0)` |
| `NWDEC_P3_BFI FINAL frames=271 exc=6 halt=2 errors=0` | 通过（适配） | 从 `NWDEC_D2_BFI FINAL` 派生：`frames=271 exc=fetch_exc(6) halt=dlc01_halt(2) errors=errors(0)+protocol_viol(0)` |
| `NWDEC_P3_SPLICE FINAL frames=11 bundles=11 uops=14 meta_matched=14 errors=0` | 通过 | 本 lane 冒烟 checker 实测输出 |
| `NWDEC_P3_PRED FINAL checks=30 errors=0 pred_en=1` | 通过（适配） | 从 `P3B_PRED FINAL` 直接映射；`pred_en=1` 为 TB 测试模式，集成默认 `pred_hint_en=0` |
| `NWDEC_P3_GATE FINAL errors=1 failures=gate1_build_NWISA_C910` | 如实失败 | `ci/nwisa/p3_gate.py` 聚合，见 §1.3 |

附加（契约 §11.3 列表外、硬门 ② 要求的 lane TB 证据）：`D4_META
cases=11 mismatches=0 errors=0`、`PCF_ADAPTER checks=30 errors=0`、`FAULT
cases=2028 ... errors=0`、`BIQCONSUME vectors=7 fields=99 mismatches=0
errors=0`，以及 P3-D `IU_ANCHORS sites=7 anchors_once=7 ... default_neutral=1
errors=0`。

> 说明：P3-B/P3-D 的既有单元 TB 并未直接打印 `NWDEC_P3_TAP/BFI/PRED`
> 冻结行；`p3_final_adapters.py` 仅做**字段映射**（明确记录在文件头），
> 未编造计数；P3-B/P3-D 原 TB 未改动（遵守“不改 RTL TB”）。

---

## 5. 里程碑 M1–M6 状态

| 里程碑 | 状态 | 说明 |
|---|---|---|
| M1 契约 + 门禁脚本/schema | **完成** | P3-CONTRACT v1.1 冻结；P3-E 固化 token identity / block audit / mutex / build matrix / gate 脚本 |
| M2 独立 NWISA 单元 TB | **完成** | MMT/alloc、pcfifo、BJU 目标/token/fault、ROB PC、BIQ view、sideband、D4 meta tap、adapter 全绿；`run_p3c.sh`/`run_nwisa_p3d.sh` rc=0 |
| M3 ifdef splice + tap 复核 + BFI→D2/D3/D4 冒烟 | **完成** | P3-B 复核证据在 `P3-B-REPORT.md` §2；`run_p3b_splice.sh` rc=0；P3-E 冒烟真实走 BFI→D2→D3→D4 |
| M4 ID/IR/IS/ROB sideband/BIQ/MMT/ROB 元数据集成 + 真实 splice 冒烟 | **完成（带集成编译缺陷登记）** | MMT 读口/时序/面积报告在 `P3-C-REPORT.md` §1（M4 前已提交）；真实 splice 冒烟 PASS（bridge-gap TB 注入透明登记）；全芯片 NWISA 集成编译受 §3 阻断，属后续修复项 |
| M5 call link/trap/fault 返回元数据 + 预测 adapter TB | **完成** | P3-D BJU/FAULT TB 全绿（含 link_value、trap/fault 返回点、csr_writes=0）；P3-B pred adapter TB 30 checks rc=0；`pred_hint_en=0` 可接受退出 |
| M6 Pass 3 收口报告/FINAL + Pass4/5/7 交接 | **完成（门禁如实非 0）** | 本报告 + `p3_gate.py`；唯一未关闭项为 NWISA C910 集成编译失败（RTL/vendor 修复不在 P3-E 写域） |

---

## 6. 偏差 / 注册 / deferred（诚实清单）

1. **NWISA C910 集成编译失败**：见 §3（Verilator 71 errors / iverilog
   88 errors）。`build_matrix.py` 现代码 22 项检查中 default+legacy 7 +
   NWISA standalone 14 = 21 项通过、1 项（`NWISA_C910` chip）失败。
   根因均属 P3-C/P3-D 已落地生成物，P3-E 不改 RTL；已列 failure
   `gate1_build_NWISA_C910`。
2. **编译期互斥 guard 缺失**：`mutual_exclusion_check.py` 实测
   `code_guard=0`（源码中无对 `NWISA_FRONTEND×UISA_SHADOW/UISA_P2*` 的
   `` `error `` 或断言；非法组合 probe 也能被预处理）。本 lane 按任务
   允许的替代方案验证 **所有构建配置从不组合**（`matrix_combines=0`）；
   契约 §10.1 的“编译期 error/断言”仍建议后续在生成器中补 guard。
3. **BIQ `bundle_len` 位段勘误**：§7.1 原表 `[80:73]`（8 位，与
   `pred_hint[1]` 重叠）与 `NWISA_BIQ_W=81` 矛盾；P3-C/P3-D 实际及本
   冒烟 golden 采用唯一自洽 `[80:74]`（7 位）。已在报告中登记，契约
   未改。
4. **冒烟起始边界**：未实例化全 vendor `ct_ifu_top` RTL；使用与 P3-B
   `tb_p3b_splice.v` 同源的 C910 IFU 格式模型（ifdp halfword 位切片/
   way mux/vpc/line 异常语义），RTL-real 从 `ct_nwisa_ifu_tap` 开始；
   `ct_ifu_top` 生成物 tap 连线由 `nwisa_surgery --check` /
   `p3b_ifu_surgery --check`（18 sites + default neutral）静态证明。
5. **冒烟中 TB 注入清单（bridge gap）**：ID/IR legacy write enable
   (`ctrl_dp_id_stall/ctrl_ir_stall`)、IS `x_create_dp_en` + slot 映射
   （替代 `ct_idu_is_dp`）、ROB create/read 指针与 shadow 控制（替代
   `ct_rtu_rob` 内部指针生成）、BJU `guard_taken_i=1`/`mmu_en=0`/
   `src0_value=0x80000100` stub 输入。其余 MMT/sideband/BIQ/pcfifo/
   rob_pc/rob_meta/ID/IR/IS 侧带寄存器均为真实 RTL；详见 §2.1。
6. **未运行项 / deferred**：`ci/p2a` 全矩阵行为回归未在本 lane 重新跑
   （任务交付 3 要求 baseline/floor/shadow + D1–D4；P2 矩阵的编译配置
   已在 build matrix 中覆盖 default+legacy P2/P2B/P2C/P2D/SWITCH 的
   lint/elab 侧；如需要全 P2 case 回归可在后续追加）。全芯片 NWISA
   仿真（含真实 `ct_ifu_top`/SRAM/SoC）因 §3 编译阻断及环境依赖未执行；
   合成/时序/形式等价不在本契约范围（按 §1.4 token identity + 行为回归）。
7. **预测 adapter**：`pred_hint_en=0` 默认关闭；P3-B 独立 TB 以 en=1/0
   验证 stub，未接真实 BTB/BHT/RAS 表；报告 `PRED` 行 `pred_en=1`
   仅表示 TB 测试模式。
8. **无 commit**；未改 RTL/vendor/冻结 golden/契约。

---

## 7. Pass 4 / 5 / 7 交接清单刷新（契约 §12.2 + 实际落地）

### Pass 4
- **已落地可复用**：MMT entry 冻结 99-bit 布局与中心化 allocator
  （`ct_nwisa_mmt`：ref 1..255 低 ref 优先、表满反压、flush 原子释放
  全 allocated-set、0 live after flush、写一次/高 PC 位 0 断言）；
  D4 meta write tap (`meta_wr_*` + `trap_present`)；sideband 26-bit
  已完整携带 `isa_meta_ref/group_seq/first/last/fault_slot/pcfifo_vld/id`；
  BIQ 81-bit 视图；ROB PC `/返回点` 内部 byte PC 信号
  `nwisa_fault_pc/trap_pc/next_pc`（当前 slot0）；sfx return-point 公式
  （fault=bundle_pc，trap=next_bundle_pc）。
- **Pass 4 必做**：
  1. MMT entry 原地补全 `fault_slot/exception_class/exception_valid/
     dlc_rule/privileged` + raw sidecar（同 ref，不重排）；
  2. 正常释放源从“last piece retire placeholder”替换为 Macro ROB；
     flush 中心化释放接口不变；
  3. GROUP 原子提交 gating（`macro_t.commit_kind` 唯一权威）；
  4. 中断 bundle 边界采样（`first/last/ref/PC/len` 已提供）；min
     fault_slot 仲裁；trap/fault 执行二分；
  5. **必须解决 bridge gap**（P3-C 补充 §8.3 item 6 + 本报告 §2.3）：
     D4 egress 4-slot → vendor ID 3-slot legacy valid/gateclk bridge 或
     NWISA 独立 IDU 写使能分量；否则架构 µop 无法推进 retiring/commit；
  6. 关闭 §3 的 NWISA 集成编译缺陷（`ct_iu_bju` port 方向、
     `ct_idu_is_dp` output reg、`ct_core` biq 诊断位宽、编译期互斥
     guard），并恢复全芯片 NWISA build + 无注入 smoke；
  7. 交接声明（A6）：Pass 4/5 的 NWISA 队列/RF 视图必须在
     `NWISA_FRONTEND` 分支加法实现，不得复用 `UISA_P2*` 57/84-bit
     冻结载荷/组合 define。

### Pass 5
- BIQ `src0/dst` 物理 tag 参数化（逻辑字段/81-bit 顺序不重排）；
- `guard_pred` 物理 PRED 索引参数化（当前逻辑 p0..p31 / idx≥32 违例
  断言已实现）；`guard_taken_i` 接谓词读（当前集成 tie 1）；`link_we
  &= guard_true`；r31 物理写回通路（arm 已输出 `link_vld/link_dst(0x5F0
  r31)/link_value/link_we`）；
- 64 GPR/TEMP/SCRATCH/MERGE64/MERGE_W32 执行；
- 真实 BTB/BHT/RAS/预测（当前 hint-only stub、`pred_hint_en=0`）；
- ⚠️ 遗留：`ct_idu_is_dp` 编译缺陷与侧带槽映射属 P3-C/IDU 集成，
  建议在 Pass 4 桥接时一并清理。

### Pass 7
- `TGT_RANGE_CANON` 最终 canonical 位级规则（Sv39/Sv48 bit38 等）与
  cause↔`exc_class_fetch` / `mtval`/CSR 最终表：Pass 7 契约 lane 主笔 +
  P3-A 联签冻结后，替换 `ct_nwisa_bju_tgt_pred.v` 并重跑 fault-token TB
  （当前 `CANON_PRED_MODE=0` provisional；`exc_class_fetch`：misalign→3、
  range/canon→bare 1 / MMU 2；`csr_writes=0`）；
- 取指异常 cause↔EXC_CLASS 对齐（tap 临时：acc_err→1、pgflt→2、
  misalign→3）；
- 内部 byte PC 返回点 → `rtu_cp0_epc/mtval` 映射（Pass 3 未改默认
  `rtu_cp0_epc/mtval`；`nwisa_fault_pc/trap_pc/next_pc` 已暴露）；
- 当前 `ct_core` 仍 tie 0：`nwisa_redirect_rtu_vld/pc`、
  `nwisa_redirect_exc_vld/pc`、`nwisa_boot_pc=0`、`pred_hint_en=0`；
  `nwisa_restart_pc = rob_next_bundle_pc[39:0]` 为 flush-only
  best-reading；`nwisa_bju_trap_present` 经与 EX1 同使能寄存对齐；
  特权/上下文保存未做。

---

## 8. 实测命令、退出码与日志位置

证据目录：`/home/yanlu/gentmp/tmp/p3e/logs/`；P3-B 日志目录：
`/tmp/opencode/p3e_p3b/`；冒烟工作区：`/home/yanlu/gentmp/tmp/p3e/smoke_gen/`。

| 命令 | 退出码 | 备注 |
|---|---:|---|
| `TMPDIR=/home/yanlu/gentmp/tmp bash ci/nwisa/token_identity_nwisa.sh logs/token_identity.log` | 0 | 6 配置全 ok=1 |
| `TMPDIR=... python3 ci/nwisa/p3_nwisa_block_audit.py` | 0 | `NWDEC_P3_NWISA_SURGERY check=1 audit_errors=0` |
| `python3 ci/nwisa/mutual_exclusion_check.py` | 0 | `matrix_combines=0 code_guard=0 errors=0` |
| `python3 ci/nwisa/gen_checks.py` | 0 | 12/12 rc=0 |
| `TMPDIR=... bash ci/nwisa/build_matrix_nwisa.sh logs/build_matrix.log` | **1** | 21/22 子项通过；`NWISA_C910` chip 失败 |
| `THREADS=16 REBUILD_SIM=1 TMPDIR=... bash ci/baseline/run_baseline.sh` | 0 | 2/2 PASS |
| `THREADS=16 TMPDIR=... bash ci/floor/run_floor.sh` | 0 | 7/7 PASS |
| `THREADS=16 REBUILD_SIM=1 TMPDIR=... bash ci/shadow/run_shadow.sh hello_world ISA_IMAC csr ISA_AMO ISA_BARRIER` | 0 | 5/5 PASS |
| `TMPDIR=... bash core/tb/run_d2_fab.sh /tmp/opencode/p3e_d2` | 0 | D2 zero mismatch/violation |
| `TMPDIR=... bash core/tb/run_nwisa_d3.sh` | 0 | D3 PASS（matrix 174 + corpus 368） |
| `TMPDIR=... bash core/tb/run_nwisa_d4.sh` | 0 | D4 MAP/EMIT/INV/WORST/GATE 全零错 |
| `TMPDIR=... bash core/tb/run_p3b_splice.sh /tmp/opencode/p3e_p3b` | 0 | splice 55 frames/0 err；pred 30 checks/0 err |
| `TMPDIR=... bash core/tb/run_nwisa_p3d.sh /tmp/opencode/p3e_p3d` | 0 | pcfifo/BJU/fault/BIQ-consume/anchors 全零错 |
| `TMPDIR=... bash core/tb/run_p3c.sh` | 0 | MMT/ROBPC/BIQ/SIDEBAND/D4_META/PCF_ADAPTER + D3/D4 全零错 |
| `TMPDIR=... bash core/tb/run_p3e_splice_smoke.sh .../smoke_gen` | 0 | `NWDEC_P3_SPLICE FINAL frames=11 bundles=11 uops=14 meta_matched=14 errors=0` |
| `TMPDIR=... python3 ci/nwisa/p3_gate.py --evidence-dir logs --p3b-dir /tmp/opencode/p3e_p3b --smoke-dir .../smoke_gen` | **1** | `NWDEC_P3_GATE FINAL errors=1 failures=gate1_build_NWISA_C910` |

一键复现：`TMPDIR=/home/yanlu/gentmp/tmp ci/nwisa/run_p3_closure.sh [outdir]`
（含全部上述步骤；`REBUILD_SIM=1` 强制重建 default/shadow 模拟器）。

*P3-E 报告结束（无 commit；未改 RTL/vendor/golden/契约；失败项如实登记）。*
