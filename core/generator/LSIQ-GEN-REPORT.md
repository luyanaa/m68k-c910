# Pass 2c LSIQ 生成器扩展实施报告（lane GEN）

日期：2026-12-30
契约依据：`core/rtl/INTEGRATION4-CONTRACT.md`（FROZEN v1.0，
tag `pass2c-contract-frozen`）
设计依据：`core/generator/LSIQ-GEN-FEASIBILITY.md`
实现文件：`core/generator/vendor_surgery.py`
覆盖报告：`core/generator/LSIQ-GEN-COVERAGE.md`

## 0. 结论

- 九项新能力已全部实现为模板化生成（no hand-edited generated block），
  全部新增生成逻辑包在 `` `ifdef UISA_P2C``（switch mux 内层
  `` `ifdef UISA_P2C_SWITCH``）与 DO-NOT-EDIT 标记内。
- 生成输出未写入 vendored RTL；只写入 `/tmp/opencode/lsiq_gen_out` 作为验证产物。
- 既有 `--check`（8 文件默认态）保持 exit 0 逐字节一致；LSIQ 全量
  `--emit --queue lsiq` 输出可再次 `--check` 逐字节一致且幂等。
- 6 个 LSIQ 生成文件（含共享 `is_dp/rf_dp/top`）使用 iverilog 全量
  elaboration 编译检查（3 种宏组合）均 exit 0。
- 锚点缺失时仍按既有纪律硬失败（负向测试 exit 2）。

## 1. 生成器实现要点

### 1.1 数据模型（`core/generator/vendor_surgery.py`）

在 `IssuePortSpec`（PoC 已有）基础上新增（均带默认值，旧路径零改动）：

- `StagingPipeSpec`：queue=lsiq 与 staging pipe3/4 解耦；clk、
  data_enable、read_src、payload_reg、inst_vld_strobe。
- `CreatePortSpec`：per-create `sel_signal` / `gateclk_en` / `sel_map`
  （`None` 表示 invalid x，create1 `0→None`）。
- `OverrideRule`：`predicate`（legacy 域表达式）+ `legacy_when_true`。
- `DecodedFieldSpec`：`field` / `width` / `legacy_expr` / `override`。
- `QueueSpec` 新字段：`staging_pipes`、`create_ports`、`decoded_fields`、
  `bypass_source`（`flush_extra`/`issue_ports` 为 PoC 已有）。
- `QUEUE_SPECS["lsiq"]` 填全 2 个 staging pipe、2 个 create port、
  pipe3 11 字段 / pipe4 18 字段表（含 3 个 SC override rule）。

### 1.2 新 site builder（全部独立 `_lsiq_*`，未改 `_aiq_*`/`_biq_*`）

- `_lsiq_entry_sites`（6 sites）：entry 端口/寄存器/staging/read+断言；
  `x_lsu_frz_clr` 导出（方案 A）；create/stability/freeze 断言；
  stability 条件显式为 `vld && !x_create_dp_en`。
- `_lsiq_iq_sites`（30 sites）：12 entry create selectors；双 12:1 read mux
  （pipe3/pipe4 独立 selector 各 2 个 case 块）；per-port bypass dispatch；
  issue/bypass/mutex/create/entry/freeze/stable/replay 断言与 FINAL 行；
  `rtu_yy_xx_flush` 纳入 queue 级 clear；replay 含 `lsu_frz_clr`、lsu/bar/wakeup
  per-pipe 计数；12×create/read 实例连接。
- `_lsiq_dp_sites`（4 sites）：create0 全 4 arm / create1 3 arm + default x；
  gated create 输出；ungated create0 bypass 源；is_mux / bypass_src 断言。
- `_lsiq_rf_dp_sites`（36 sites）：双 RF staging sibling；
  p3map/p4map/p3det/p4det 实例（契约 §5 冻结端口）；
  字段表驱动 11+18 输出 wrap；SC 三字段 `OverrideRule` 条件 mux；
  p4map 3 路 cp0 输入；`ctrl_rf_pipe3/4_inst_vld` 新输入端口。
- `_lsiq_top_sites`（6 sites）：P2C include/wires、is_dp/is_lsiq/rf_dp 连接、
  `ctrl_rf_pipe3/4_inst_vld` 接 `idu_lsu_rf_pipe3/4_gateclk_sel`、
  projection 复用注释/tie-off。

### 1.3 驱动

- `build_lsiq_final_sites`：在既有 `build_all_sites`（BIQ+P2A+P2B）之上叠加
  P2C sites，产出 LSIQ 最终态 6 文件表。
- `generate_lsiq_all` / `run_emit_lsiq` / `run_check_lsiq`：
  `--queue lsiq` 全量 emit/check；check 含结构能力不变量校验
  （`validate_lsiq_generated`）与按目标目录状态执行 byte-exact 比较。
- 默认 `--check`（all）仍使用原 `build_all_sites`（未含 P2C），保证现有
  vendored tree 逐字节一致；P2C 站点仅由 `--queue lsiq` 入口输出。

## 2. 与可行性设计的偏差及原因

1. **`lsu_frz_clr` 方案选择 A（entry 导出端口）**
   - 实现：`ct_idu_is_lsiq_entry.v` 增加 `output x_lsu_frz_clr` 并
     `assign x_lsu_frz_clr = lsu_frz_clr;`；is_lsiq 侧连接数组并纳入
     `replay_ev` / `replay_seen_lsu` / freeze hold。
   - 原因：契约 §3/§6 要求 entry 导出 `lsu_frz_clr` 或 entry 内 direct
     replay_ev；可行性 §3.7 建议优先方案 A，且不引入 entry 内部额外计数
     端口协议。
2. **`dp_lsiq_bypass_p2c` 与 legacy 163-bit bypass 的字段特化差异**
   - 实现：按契约 §3 oracle (b) 与 §6(i)，canonical 84-bit sibling 中
     `dp_lsiq_bypass_p2c = is_lsiq_create0_p2c`（ungated create0 投影），
     并生成同源同拍 equality 断言 `site=bypass_src`。
   - 原因：可行性 §3.6 指出 legacy 163-bit `dp_lsiq_bypass_data` 含
     AGEVEC_ALL/SRC_LSU_MATCH/RDY 等 entry 元数据特化，而这些字段不属于
     P2CX 84-bit canonical 载荷；契约冻结的规则优先且已明确要求 equality，
     故未在 canonical sibling 中复制 legacy 的非 C P2CX 字段特化。
3. **B2 mapper/detector 实例化使用契约 §5 冻结骨架**
   - 实现：生成器按契约 §5 端口名/字段序生成 `ct_idu_uop_p3map` /
     `p4map` / `p3det` / `p4det` 实例连接；field-table 单一来源。
   - 原因：B2 模块属 B2 lane（实现时仓库中仅有未跟踪 `p3map.v`，`p4map`
     / `p3det` / `p4det` 尚未落地）；GEN 不修改 B2 模块，按冻结端口生成。
     验证编译时用契约端口 stub 补齐 B2 模块，不阻塞 GEN 交付。
4. **第二 flush 域只进 queue 级 clear**
   - 实现：`rtu_yy_xx_flush` 加入 `uisa_p2c_lsiq_pair_clr`（全部生成计数器/
     断言 clear 生效），未加入 entry 文件内 `vld`/freeze 断言。
   - 原因：可行性 §3.10 + recon A6：legacy entry `vld` 只受 `flush_fe/is`
     清，`rtu_yy_xx_flush` 只清 queue 计数器；避免生成断言与 legacy 语义错位。
5. **`is_pipe_entry` / top projection 复用 P2B**
   - 实现：`ct_idu_is_pipe_entry.v` P2C 新增 0 site；top 无新投影逻辑，
     仅生成复用注释 + unused tie-off（`top.p2c.projection`）。
   - 原因：lane A 冻结 P2CX 复用 84-bit P2BX 布局，is_dp 直接读
     `is_instN_read_p2b`；不新增第三份 payload sibling。
6. **旧 PoC slice 已由全量 `_lsiq_iq_sites` 取代**
   - 实现：删除原 `_lsiq_issue_mux_poc_sites` 及 PoC-only 驱动；其 dual
     12:1 mux/断言逻辑完整并入 `lsiq.issue_read_and_assert`。
   - 原因：避免同文件保留两套不一致的 LSIQ 生成路径。

## 3. 验证证据（命令 + exit code）

所有命令在 `/home/yanlu/m68k-c910` 或 `/tmp/opencode` 执行。

### 3.1 既有目标回归（byte-exact）

```bash
python3 core/generator/vendor_surgery.py --check
# exit 0
# OK ct_idu_is_dp.v: 26 sites ...
# OK ct_idu_is_pipe_entry.v: 10 sites ...
# OK ct_idu_is_aiq0.v: 22 sites ...
# OK ct_idu_is_aiq0_entry.v: 6 sites ...
# OK ct_idu_is_aiq1.v: 22 sites ...
# OK ct_idu_is_aiq1_entry.v: 6 sites ...
# OK ct_idu_rf_dp.v: 30 sites ...
# OK ct_idu_top.v: 15 sites ...
```

### 3.2 LSIQ 全量 emit + byte-exact + 幂等

```bash
rm -rf /tmp/opencode/lsiq_gen_out
python3 core/generator/vendor_surgery.py --emit --queue lsiq \
  --out /tmp/opencode/lsiq_gen_out
# exit 0; 6 文件写入（dp 30 / pipe_entry 10 / lsiq 30 / entry 6 / rf_dp 66 / top 21）

python3 core/generator/vendor_surgery.py --check --queue lsiq \
  --target-dir /tmp/opencode/lsiq_gen_out
# exit 0; 全部 6 文件 OK ... byte-identical

python3 core/generator/vendor_surgery.py --emit --queue lsiq \
  --out /tmp/opencode/lsiq_gen_out2 >/dev/null
diff -r /tmp/opencode/lsiq_gen_out /tmp/opencode/lsiq_gen_out2
# exit 0（两次生成逐字节相同）
```

默认 vendor tree 上：

```bash
python3 core/generator/vendor_surgery.py --check --queue lsiq
# exit 0; 非 P2C 目标走结构不变量校验（结构校验通过）
```

### 3.3 锚点缺失硬失败（负向）

将 pristine baseline 复制到 `/tmp/opencode/lsiq_bad_baseline`，把
`ct_idu_is_lsiq_entry.v` 的 read assign 锚点改名后：

```bash
python3 core/generator/vendor_surgery.py --emit --queue lsiq \
  --baseline-dir /tmp/opencode/lsiq_bad_baseline --out /tmp/opencode/neg_out
# exit 2
# ERROR: ct_idu_is_lsiq_entry.v: site 'lsiq.entry.read_and_pair' anchor matched 0 time(s) ...
```

### 3.4 iverilog 编译/elaboration 检查

辅助 stub（仅 `/tmp/opencode`，未入库）：

- `stub_gated.v`：`gated_clk_cell` 最小 stub；
- `stubs_p2c_b2.v`：按契约 §5 冻结端口写的 `ct_idu_uop_p3map` /
  `p4map` / `p3det` / `p4det` stub（补偿 B2 模块尚未全部落地）。

命令（`$Y` 为所有 `C910_RTL_FACTORY/gen_rtl/*/rtl`、`core/rtl`、
`core/generated` 的 `-y` 搜索路径）：

```bash
# LSIQ 6 文件整体 elaboration（UISA_P2C + UISA_P2C_SWITCH + 既有 P2/P2B）
iverilog -g2012 -DUISA_P2C -DUISA_P2B -DUISA_P2 -DUISA_SHADOW \
  -DUISA_P2C_SWITCH -I core/generated $Y \
  -o /tmp/opencode/all_compile \
  stubs_p2c_b2.v stub_gated.v \
  lsiq_gen_out/ct_idu_is_dp.v lsiq_gen_out/ct_idu_is_pipe_entry.v \
  lsiq_gen_out/ct_idu_is_lsiq.v lsiq_gen_out/ct_idu_is_lsiq_entry.v \
  lsiq_gen_out/ct_idu_rf_dp.v \
  .../ct_idu_dep_reg_entry.v .../ct_idu_dep_vreg_entry.v \
  lsiq_gen_out/ct_idu_top.v
# exit 0

# 同上去掉 UISA_P2C_SWITCH（parallel 路径）
# exit 0

# 同上去掉 UISA_P2C（默认 legacy 路径，验证 ifdef gating 不破坏默认网表）
# exit 0

# 生成的 ct_idu_is_lsiq_entry.v 独立编译
iverilog -g2012 -o /tmp/opencode/entry_compile stub_gated.v \
  .../ct_idu_dep_reg_entry.v .../ct_idu_dep_vreg_entry.v \
  lsiq_gen_out/ct_idu_is_lsiq_entry.v
# exit 0
```

验证范围说明：上述覆盖 6 个生成文件的**完整 elaboration**（含共享文件
`is_dp/rf_dp/top` 的 P2C 插入与 `is_lsiq`/`is_lsiq_entry` 全部新逻辑；
`ct_idu_is_pipe_entry.v` 为复用 P2B 原样输出）。B2 的 mapper/detector 以
契约端口 stub 参与 elaboration，未执行 B2 语义/功能仿真（属 B2/B3 scope）。
未执行 vendored RTL 应用后仿真（属 B1 scope）。

## 4. 覆盖报告

能力 1–7 对应生成站点明细与计数见
`core/generator/LSIQ-GEN-COVERAGE.md`（新增 P2C site 共 **82** 个；
emit 6 文件共 163 个 site 应用）。

## 5. 修改/交付清单

- 修改：`core/generator/vendor_surgery.py`
- 新增：`core/generator/LSIQ-GEN-REPORT.md`（本文件）
- 新增：`core/generator/LSIQ-GEN-COVERAGE.md`
- 未修改：`core/rtl/INTEGRATION4-CONTRACT.md`、`doc/arch/recon/lsiq-transport-recon.md`、
  `core/generator/LSIQ-GEN-FEASIBILITY.md`、任何 B2 mapper/detector 模块、
  任何 vendored RTL（`C910_RTL_FACTORY/` 无改动）。
