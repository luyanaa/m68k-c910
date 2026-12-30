# LSIQ 生成器扩展覆盖报告（Pass 2c / lane GEN）

本表逐项对应任务书能力项 1–7；site 名字以 `core/generator/vendor_surgery.py`
生成的 `Site.name` 为准。总新增 P2C 站点 **82** 个（entry 6 + iq 30 + dp 4 +
rf_dp 36 + top 6；`ct_idu_is_pipe_entry.v` 复用 P2B，新增 0）。

## 能力 1：`is_lsiq_entry.v` 载荷 sibling 写入/读出 + lsu_frz_clr + stability 断言

- 文件：`ct_idu_is_lsiq_entry.v`（6 sites）
  - `lsiq.entry.port_list`
  - `lsiq.entry.inputs`
  - `lsiq.entry.outputs`
  - `lsiq.entry.regs`
  - `lsiq.entry.staging`
  - `lsiq.entry.read_and_pair`
- 关联 `ct_idu_is_lsiq.v` 侧接线（25 sites）
  - `lsiq.create_sels`（1）：12 × per-entry create payload selector
  - `lsiq.entry0..11.create_conn`（12）：`.x_create_p2c`
  - `lsiq.entry0..11.read_conn`（12）：`.x_read_p2c`、`.x_lsu_frz_clr`、6 个计数口
- 生成要点：`x_create_p2c`/`x_read_p2c` 84-bit sibling；`p2c` 寄存器同
  `create_clk` / `x_create_dp_en`；`x_lsu_frz_clr = lsu_frz_clr` 导出；
  stability 断言 `vld && !x_create_dp_en`；freeze hold 追加 `!lsu_frz_clr`。

## 能力 2：`is_lsiq.v` 双 create 投影 / 双 issue 口 / bypass 分派 / 断言 / 二 flush

- 文件：`ct_idu_is_lsiq.v`（30 sites）
  - 基础设施 6：`lsiq.port_list`、`lsiq.inputs`、`lsiq.outputs`、`lsiq.decls`、
    `lsiq.create_sels`、`lsiq.issue_read_and_assert`
  - entry 接线 24：`lsiq.entry0..11.create_conn`（12）、
    `lsiq.entry0..11.read_conn`（12）
- 生成内容计数
  - 双 12:1 read mux：pipe3/pipe4 各 2 个 case 块（output + expected），共 4 块、
    48 个 one-hot arm、4 个 84-bit default x；选择器为
    `lsiq_pipe3/4_entry_issue_en`（非 `lsiq_entry_issue_en`）。
  - per-port bypass dispatch：2 条 `uisa_p2c_lsiq_pipe3/4_bypass_en`（由
    `lsiq_bypass_en && dp_lsiq_create0_load/store` 派生）。
  - pairing/assert FINAL：`site=issue pipe=pipe3/pipe4`（2）、
    `site=bypass pipe=pipe3/pipe4`（2）、`site=bypass_mutex`（1）、
    `site=create`（1）、`site=entry`（1）、`site=freeze`（1）、`site=stable`（1）、
    `site=replay pipe=pipe3/pipe4`（2）。
  - 第二 flush 域：`uisa_p2c_lsiq_pair_clr = rtu_idu_flush_fe ||
    rtu_idu_flush_is || rtu_yy_xx_flush`（`QueueSpec.flush_extra`）。
  - replay：12 entry `replay_ev` 含 `frz_clr || (vld && !vld_with_frz) ||
    lsu_frz_clr`；sticky `seen`/`seen_lsu`/`seen_wakeup` 3 组；每 pipe 5 个计数器
    （count/err/lsu/bar/wakeup），共 10 个。

## 能力 3：`is_dp.v` 双 create sibling 投影（create1 sel0 invalid）+ bypass

- 文件：`ct_idu_is_dp.v`（4 sites）
  - `lsiq.dp.port_list`
  - `lsiq.dp.outputs`
  - `lsiq.dp.decls`
  - `lsiq.dp.create_mux`
- 生成内容：create0 `2'd0..3` 四 arm；create1 `2'd1..3` 三 arm + `default`
  84-bit x（无 `2'd0` arm）；`dp_lsiq_create0/1_p2c` 经 gateclk 门控；
  `dp_lsiq_bypass_p2c = is_lsiq_create0_p2c`（ungated create0 投影）；
  `site=is_mux` 与 `site=bypass_src` 两个 FINAL/断言。

## 能力 4：`rf_dp.v` 双 RF staging + 字段表 11/18 wrap + mapper/detector + SC override

- 文件：`ct_idu_rf_dp.v`（36 sites）
  - `lsiq.rf_dp.port_list`、`lsiq.rf_dp.inputs`、`lsiq.rf_dp.decls`（3）
  - `lsiq.rf_dp.pipe3.staging`、`lsiq.rf_dp.pipe4.staging`（2）
  - `lsiq.rf_dp.pipe3.mapper_mux_det`、`lsiq.rf_dp.pipe4.mapper_mux_det`（2）
  - `lsiq.rf_dp.pipe3.wrap_*`（11：atomic/sign_extend/inst_type/inst_size/
    inst_fls/lsfifo/off_0_extend/inst_ldr/offset/offset_plus/shift）
  - `lsiq.rf_dp.pipe4.wrap_*`（18：atomic/st/inst_type/inst_size/fence_mode/
    icc/inst_flush/inst_mode/inst_share/mmu_req/inst_fls/inst_str/lsfifo/
    off_0_extend/offset/offset_plus/shift/sync_fence）
- 生成内容：`rf_pipe3_p2c`/`rf_pipe4_p2c` 分别用 `rf_pipe3/4_clk` +
  `lsiq_xx_pipe3/4_issue_en`；新增输入 `ctrl_rf_pipe3/4_inst_vld`；
  4 个 B2 接口实例（`ct_idu_uop_p3map` / `p4map` / `p3det` / `p4det`）；
  p4map 3 路 cp0 输入；SC 三字段 `icc/inst_mode/fence_mode` 在
  `UISA_P2C_SWITCH` 分支使用 predicate
  `(pipe4_decd_atomic && (pipe4_decd_inst_type == 2'b01)) ? legacy : uop`；
  p4det 显式接 `legacy_atomic_pred` / `legacy_inst_type_pred`。

## 能力 5：`ct_idu_top.v` 接线

- 文件：`ct_idu_top.v`（6 sites）
  - `top.p2c.include`
  - `top.p2c.wires`（5 条 84-bit wire）
  - `top.p2c.is_dp_conns`（3 条）
  - `top.p2c.is_lsiq_conns`（5 条）
  - `top.p2c.rf_dp_conns`（4 条：2 条 issue_read_p2c + `ctrl_rf_pipe3/4_inst_vld`
    接 `idu_lsu_rf_pipe3/4_gateclk_sel`）
  - `top.p2c.projection`（复用 P2B projection 的注释 + unused tie-off）

## 能力 6：entry 端口增量（`lsu_frz_clr` 导出）

- 入口：`lsiq.entry.port_list` / `outputs` / `read_and_pair` 增加
  `x_lsu_frz_clr`；`lsiq.entry0..11.read_conn` 12 条连接；
  `lsiq.decls` 中 `lsiq_entry0..11_lsu_frz_clr` 12 个 wire +
  `lsiq_entry_lsu_frz_clr[11:0]` 数组；`lsiq.issue_read_and_assert` 中进入
  `replay_ev` / `replay_seen_lsu` / freezen hold 条件。
- 同组增量端口还包括 6 个 entry 计数输出（`uisa_p2c_lsiq_entry/freeze/stable_*_o`），
  在 `lsiq.decls` 声明并在 12 个 `read_conn` 中连接。

## 能力 7：replay 断言（per-pipe + lsu-wakeup/bar 路径）

- 全部位于 `lsiq.issue_read_and_assert`（`ct_idu_is_lsiq.v`）：
  - 12× `replay_ev`（含 `frz_clr`、`vld && !vld_with_frz`、`lsu_frz_clr`）
  - 3× sticky 数组（`seen` / `seen_lsu` / `seen_wakeup`）
  - per-pipe 5×计数器（count/err/lsu/bar/wakeup），共 10 个
  - 2 行 `UISA_P2CPAIR FINAL site=replay pipe=pipe3/pipe4 ...`
  - flush_extra `rtu_yy_xx_flush` 纳入 `uisa_p2c_lsiq_pair_clr`
  - 无 `lsiq_xx_issue_en` 依赖：strobe 用 `lsiq_xx_pipe3/4_issue_en`，
    issue 选择器用 `lsiq_pipe3/4_entry_issue_en`。

## 生成文件/站点总数对照

| 文件 | 既有（P2A/P2B）sites | 新增 P2C sites | emit 总数 |
|---|---:|---:|---:|
| `ct_idu_is_dp.v` | 26 | 4 | 30 |
| `ct_idu_is_pipe_entry.v` | 10 | 0 | 10 |
| `ct_idu_is_lsiq.v` | 0 | 30 | 30 |
| `ct_idu_is_lsiq_entry.v` | 0 | 6 | 6 |
| `ct_idu_rf_dp.v` | 30 | 36 | 66 |
| `ct_idu_top.v` | 15 | 6 | 21 |
| **合计** | 81 | **82** | 163 |
