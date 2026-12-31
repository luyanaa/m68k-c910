# Pass 3 P3-C 报告：MMT / sideband / ID-IR-IS-ROB / BIQ 视图 / ROB PC 恢复 / top / 确定性生成

> Lane：**P3-C**（MMT / D4 meta tap / sideband / ID-IR-IS-ROB / BIQ view /
> ROB PC 恢复 / 返回点 / `ct_core.v` 单 owner 跨 lane 接线 / 生成器）。
> 契约：`core/rtl/P3-CONTRACT.md` v1.1（tag `pass3-contract-frozen`，commit
> `1c53293`）冻结版本，本报告不改契约、不做 commit。
> 写域严格遵守 §12.1：新增 `ct_nwisa_mmt*.v` / `ct_nwisa_biq_view.v` /
> `ct_nwisa_rob_meta.v` / `ct_nwisa_rob_pc.v` / `ct_nwisa_sideband.v`，
> 加法修改 `ct_nwisa_uop_map.v` / `ct_nwisa_uop_emit.v`，受管/未受管 vendor
> 文件**全部经确定性生成器生成**（未手改 vendor），
> `core/generator/vendor_surgery.py` NWISA stage 与新增
> `core/generator/nwisa_surgery.py`，`core/tb/` 新增 P3-C 单元 TB 脚本。

---

## 0. 交付一览（逐项状态）

| # | 交付物 | 状态 | 关键文件 |
|---|---|---|---|
| 1 | 确定性生成基础设施（受管 IDU NWISA stage + 未受管 RTU/ct_core generator） | **完成** | `core/generator/vendor_surgery.py`、`core/generator/nwisa_surgery.py` |
| 2 | MMT + 中心化 allocator | **完成** | `core/rtl/ct_nwisa_mmt.v` |
| 3 | D4 加法式 meta tap | **完成** | `core/rtl/ct_nwisa_uop_map.v`（`trap_present`）、`core/rtl/ct_nwisa_uop_emit.v`（`meta_wr_*` 7 端口） |
| 4 | NWISA BIQ 81-bit 视图 | **完成** | `core/rtl/ct_nwisa_biq_view.v` + IDU/BIQ/RF pipe2 additve ifdef 通路 |
| 5 | ID/IR/IS/ROB sideband 传输（26-bit） | **完成** | `ct_idu_id_dp.v`/`ct_idu_ir_dp.v`/`ct_idu_is_pipe_entry.v`/`ct_idu_is_dp.v`/`ct_idu_is_biq_entry.v`/`ct_idu_is_biq.v`/`ct_idu_rf_dp.v`/`ct_idu_top.v`/`ct_rtu_rob.v`/`ct_rtu_top.v`（ifdef 生成） + `ct_nwisa_sideband.v` + `ct_nwisa_rob_meta.v` |
| 6 | ROB PC 恢复 NWISA 路径 / 返回点 | **完成** | `core/rtl/ct_nwisa_rob_pc.v` + `ct_core.v` NWISA 集成块（暴露 `nwisa_fault_pc/trap_pc/next_pc`） |
| 7 | `ct_core.v` top 集成（单 owner） | **完成（跨 lane 叶连接按契约冻结端口落地，P3-B/P3-D 部分以 0 占位并明确登记）** | `C910_RTL_FACTORY/gen_rtl/cpu/rtl/ct_core.v`（`ifdef NWISA_FRONTEND` 生成块） |
| 8 | 验证证据（MMT/ROB PC/BIQ/sideband/D4 meta + D1–D4 回归 + lint + generator `--check`） | **完成（全部 rc=0）** | `core/tb/p3c_*_test.py`、`core/tb/run_p3c.sh` |
| 9 | 本报告 | **完成** | `core/rtl/P3-C-REPORT.md` |

---

## 1. MMT 实现选择 + 时序/面积粗评（契约 §3.2 / ADJ §6.3-5）

### 1.1 选择：共享冷表（4 独立组合逻辑读口）

- **实现**：`ct_nwisa_mmt.v` 采用 **single shared cold table**
  `MMT_DEPTH × 99 bit`（默认 64，参数范围 32..255 已验证 lint：`MMT_DEPTH=32`
  与 `MMT_DEPTH=255, PC_W=64` 均零 warning），**不采用 per-ROB inline 镜像**。
- **写口**：1 个（D4 meta write tap）。写值与冻结 schema 完全一致：
  `[63:0] bundle_pc`（零扩展 `{0,head_pc}`；读侧断言 `bundle_pc[63:PC_W]==0`，
  v1 `PC_W=40` 高 24 位恒 0）、`[70:64] bundle_len`、`[76:71] fmt`、
  `[80:77] fault_slot=0`、`[86:81] exception_class=0`、`[87] exception_valid=0`、
  `[92:88] dlc_rule=0`、`[96:93] cf_kind`、`[97] trap_present`、`[98] privileged=0`。
- **逻辑读口**：4 个独立组合读口（3 退休槽 + 1 BJU/commit）。每个读口
  `ref ∈ 1..MMT_DEPTH` 且 allocated 才返回表项，否则返回确定性 0；
  `rd_en[3:0]` 限定违例计数（ref=0/未分配/读端口未使能不误报）。**无读口冲突
  仲裁问题**（4 口独立；同拍同 ref 多槽读返回同值，满足 §5.2 末条）。
- **分配/释放**：
  - 分配策略冻结为 **低 ref 优先**（`[D-A-FREE]`，ref 0 保留无效），
    `free_mask = ~allocated | same-cycle release_mask`；
  - `alloc_gnt = alloc_req & found & ~flush`；表满 `alloc_gnt=0` 反压，不重用
    已分配 ref；
  - 正常释放 = ROB/RTU `last` piece 退休（`rel_en[2:0]` / `rel_ref0..2`，
    在 `ct_core` 中由 `nwisa_retire_vld & rob_nwisa_sb[15]` 驱动）；
  - **写前分配/写一次**：写仅在 `meta_wr_en && ~flush` 且 `meta_wr_ref` 等于
    本拍分配的 `alloc_ref`（或本拍同 ref 释放后立即重用）时接受；写已分配
    且未释放 ref（重用前重写）、写 ref 0/越界均确定性不写 + 计数；
  - **flush 优先**：flush 拍 `alloc_gnt=0`、忽略写/释放，时钟沿原子清空
    allocated-set/entry 初值（`live_count=0`），`mon_live_count` 输出；并计数
    `mon_flush_clears`（flush 时 live!=0）。断言：flush 后 0 live、无泄漏、
    无重复释放/未分配释放、重用前重写=0（TB 全命中，见 §4）。
- **计数出口**：`mon_alloc/mon_rel/mon_full_bp/mon_flush_clears/mon_err/
  mon_max_occ/mon_live_count`，对应 `NWDEC_P3_MMT FINAL`。

### 1.2 时序/面积粗评（初评，M4 前提交）

- **存储**：64×99 = **6,336 FF**（默认 `MMT_DEPTH=64`）；32 depth = 3,168 FF；
  255 depth = 25,245 FF（仅参数上界，默认不综合）。
- **读路径**：4 个 64:1 × 99-bit 组合 mux（约 4×6,336 = 25k “mux input bit”）。
  Verilator 零 warning；无跨拍反馈。时序上单个 64:1 mux（~6 级 2:1 mux，
  99-bit 并行）为冷读路径（retire/BJU），位于 registered 表项到
  `ct_nwisa_rob_pc` / ROB 返回点之间；v1 40-bit PC 切片只需 40-bit mux，
  可接受单拍；如后端时序紧张可在顶层读口加寄存器/拆分（不改接口语义；
  `P3-C` 已把 4 读口独立，便于后续实现自由）。
- **写路径**：1 个写译码 + 99-bit 写数据，写发生在 `meta_wr_en`（宏装载拍，
  首 µop 发射前），冷路径；写选择为 low-free 优先编码器（64-bit priority
  encoder，组合深度 ~6 级 LUT）。
- **alloc/release 控制面**：allocated mask 64 FF + live counter 9 FF；
  rel_mask 组合（3 口比较）；flush 清空为同步清 64 FF（无异步）。
- **无 per-ROB 镜像**：若镜像需 64×26? 不，MMT 字段 40+7+4+... 需 64 项副本 +
  写/读口逐位相等断言，面积与 6.3k FF 共享表相比并无优势，且引入一致证明
  负担；冷表单实例足够，故按契约选择共享表。
- **实现级考虑**：`M_PC_HI`/高位读断言用 `>> PC_W` 处理 `PC_W=64`（避免零宽
  切片），默认与 `PC_W∈40..64` 参数化均可 lint。

---

## 2. D4 加法式 meta tap（契约 §4.2）

- `ct_nwisa_uop_map.v`：新增 `output reg trap_present`。
  - `trap_seen` 由合法 COR 操作循环里 `map_desc(opc)` 产生的 `K_SYSCALL`/
    `K_EBREAK` 置位（**单一事实源**：`map_desc` 由
    `core/generator/nwisa_uop_map.py` 从
    `core/nwisa/dec/golden_decode_tables.json` 生成，未手写第二表）；
  - 输出 `trap_present = trap_seen & ~illegal & ~fetch_exc_vld`；`illegal` /
    `fetch_exc_vld` 强制 0；`form==0` 限定在 mapper 分支内。
  - 既有 `macro_t/uops_flat/n_pieces/n_scratch/n_gt64` 语义不变。
- `ct_nwisa_uop_emit.v`：新增 7 个纯观测端口（旧端口/行为不变）：
  `meta_wr_en`（`= load_cond`，已含 `meta_alloc_gnt`）、`meta_wr_ref`
  （`= meta_alloc_ref`）、`meta_bundle_pc`（`= head_pc`）、`meta_bundle_len`
  （`= head_len`）、`meta_fmt`（`= head_fmt`）、`meta_cf_kind`
  （`= m_macro_t[UISA_MACRO_CONTROL_FLOW_KIND]`）、`meta_trap_present`
  （`= m_trap_present`，来自 map 新端口）。
  - 时序：`meta_wr_en` 拍时钟沿写 MMT；首 µop 最早下一拍由 egress packet 输出，
    满足“首 µop 发射前 MMT 可读”。
- **D4 golden 模型**：`core/tb/nwisa_uop_map_golden.py` **保持未修改**（遵守
  “不改冻结 golden”）；既有输出期望零变化，D4 gate 重跑零 mismatch。新增
  `core/tb/p3c_d4_meta_test.py` 独立校验 `trap_present`（对照
  `golden_decode_tables.json` 的 syscall 0x6C/ebreak 0x6D）与 `meta_wr_*`
  一致性（含 `meta_wr_en` 仅在 grant 拍、`meta_wr_ref==meta_alloc_ref`、
  `meta_wr_en` 帧与首槽 `pkt_macro_t` 的 ref/len/cf 匹配、trap 预期匹配）。

---

## 3. NWISA BIQ 视图 + sideband 传输 + ROB PC 恢复

### 3.1 `ct_nwisa_biq_view.v`（81-bit 冻结布局）

- 实现字段（LSB-first，严格按 §7.1）：
  `[7:0] isa_meta_ref`、`[11:8] cf_kind`、`[43:12] imm`、
  `[54:44] src0 desc {vld,idx[5:0],class[3:0]}`、`[65:55] dst desc`、
  `[66] guard_vld`、`[71:67] guard_pred`、`[73:72] pred_hint`、
  `[80:74] bundle_len`（**契约笔误说明见 §6**）。
- 语义映射：direct JMP/CALL `imm = luop.imm[31:0]` 且 `src0=0`；
  indirect/ret `imm=0`、`src0` 取 uop src0 描述符；CALL `dst = {vld=1,
  idx=31(INT r31), class=INT(0)}`，其余透传 uop dst；guard 取
  `attributes[PREDICATED] & pred_src_vld`，`guard_pred = pred_src_idx[4:0]`，
  额外输出断言标志 `guard_pred_oor`（idx≥32）、`guard_norm_bad`
  （PREDICATED 但 pred_src_vld=0）、`cf_kind_rsvd`（非冻结 CF 集合）；
  `pred_hint[1]` 恒 0（Pass 3 断言）。
- vendor 通路：`ct_idu_is_dp` 新增 4-slot 81-bit 输入 `nwisa_biq_in0..3`，
  按 legacy `ctrl_dp_is_dis_biq_create0/1_sel` 生成 `nwisa_biq_create0/1` +
  `nwisa_biq_bypass` → `ct_idu_is_biq`（12 entry 并行 81-bit 存储/mux，镜像
  legacy create/issue/bypass 选择）→ `ct_idu_is_biq_entry` 81-bit 寄存器
  （`create_clk`/`x_create_dp_en`，与 legacy 82-bit entry 几何分离）→
  `ct_idu_rf_dp` pipe2 staging（`rf_pipe2_clk`/`biq_xx_issue_en`）→
  `ct_idu_top` 输出 `idu_iu_rf_pipe2_nwisa_biq[80:0]`（P3-D BJU 消费；默认
  82-bit BIQ 布局/P2X/P2BX 不变）。打包源由 `ct_core` 在 ID 边界用
  `ct_nwisa_biq_view` 从 D4 `pkt_luop` + `pkt_macro_t` 生成 `nwisa_biq_slot0..3`。

### 3.2 26-bit per-µop sideband（§3.3 冻结布局）

- **装配**：`ct_nwisa_sideband.v::ct_nwisa_sb_assemble` 从 D4 4-slot 包
  `pkt_slot_vld/pkt_luop/pkt_macro_t` + pcfifo create final
  `pcfifo_vld[3:0]/pcfifo_id[4×5]` 装配 26-bit：
  `[7:0] isa_meta_ref, [13:8] group_seq, [14] first, [15] last,
  [19:16] fault_slot, [20] pcfifo_vld, [25:21] pcfifo_id`。
- **ID→IR**：`ct_idu_id_dp.v` 新增 ifdef 端口
  `nwisa_sb_id_in/nwisa_sb_id_out[103:0]`，寄存器 `nwisa_sb_id_r` 使用
  `id_inst_clk` 且 `!ctrl_dp_id_stall`（并把 `rtu_idu_flush_fe` 清 0）；
  `ct_idu_ir_dp.v` 端口 `nwisa_sb_id_in`/`nwisa_sb_ir_out`，寄存器
  `nwisa_sb_ir_r` 使用 `ir_inst_clk` 且 `!ctrl_ir_stall`（与 legacy IR 槽同写
  使能）。4 slot 直通（NWISA 不使用 legacy split 语义）。
- **IR→IS**：`ct_idu_is_dp.v` 对 4×26 使用与 legacy 相同的
  `ctrl_xx_is_inst0_sel` / `ctrl_xx_is_inst_sel` 移位 mux 生成
  `is_instN_create_nwisa_sb`；`ct_idu_is_pipe_entry.v` 新增
  `x_create_nwisa[25:0]`/`x_read_nwisa[25:0]`，在 `create_clk`/`x_create_dp_en`
  下寄存（`create_clk`/使能与 legacy 一致），`is_dp` 输出
  `nwisa_sb_is_out` 并把各槽 sideband 经 `ctrl_dp_is_dis_rob_create0..3_sel`
  选择为 `idu_rtu_rob_create0..3_nwisa_sb`。
- **IS→ROB**：`ct_rtu_rob.v` 新增 4 个 create sideband 输入与 3 个 retire
  sideband 输出，在 `ifdef NWISA_FRONTEND` 内实例化
  `ct_nwisa_rob_meta`（64×26 独立数组）；create 写用 ROB 内部 4 个 create
  指针 + `dp_en`；6 个 retire read 指针 + `retire_entry{0,1,2}_updt_vld` +
  `rob_read_vld`/`read_entry_vld` 镜像 vendor read-entry shadow 更新，输出
  `rob_nwisa_sb0/1/2` 与 `read_entry{0,1,2}_read_data` 同拍对齐；flush 清空
  整个数组与 shadow。**未改动 legacy 40-bit ROB entry 几何/位域**。
- **ct_rtu_top**：新增端口 `idu_rtu_rob_create0..3_nwisa_sb`（输入）、
  `rob_nwisa_sb0..2` 与 `nwisa_retire_vld[2:0]`（输出，用于 MMT 正常释放与
  ROB 读口 qualify）。

### 3.3 ROB PC 恢复 / 返回点（`ct_nwisa_rob_pc.v`）

- 组合逻辑，3 个并行 slot，公式严格按 §3.4/§5.2：
  - `cur_pc_i = MMT[ref_i].bundle_pc[PC_W-1:0]`（同 macro 每 piece 不递增）；
  - `seq_pc_i = bundle_pc + bundle_len`（模 `2^PC_W` byte 加）；
  - `macro_next_i = (last && pcfifo_vld && cf_kind!=SEQ && pcfifo_cmplt)
    ? pcfifo_next_pc : seq_pc_i`；
  - `next_bundle_pc_i = last ? macro_next_i : bundle_pc`（非 last 不推进
    fallthrough，`next_vld_i=last`）；
  - `fault_pc_i = bundle_pc`；`trap_pc_i = macro_next_i`（`trap_present_i`
    由 MMT[97] 输出）；
  - 输出 `cf_kind/trap_present/last/first/pcfifo_vld/pcfifo_id/isa_meta_ref/
    ref_invalid`。
  - **不出现** `IR_LENGTH` / `pc_offset` / halfword addend 依赖。
- `ct_core` 中实例化 `x_nwisa_rob_pc`，输入 `rob_nwisa_sb0..2` + MMT
  3 个读口数据 + `nwisa_retire_vld`；输出内部 `nwisa_rob_cur_pc/
  next_bundle_pc/fault_pc/trap_pc/seq_pc`，并暴露标量返回点信号
  `nwisa_fault_pc`/`nwisa_trap_pc`/`nwisa_next_pc`（slot0）给 Pass 7；
  `rtu_cp0_epc/mtval` 默认格式/位宽语义完全未改。

### 3.4 `ct_core.v` 顶层集成（单 owner）

- 在 `ifdef NWISA_FRONTEND` 中声明全部跨 top net，并实例化：
  `ct_nwisa_bfi_wrap`（D2：FAB+framer+BFI）→ `ct_nwisa_decode_core`（D3）→
  `ct_nwisa_uop_emit`（D4；内部含 `ct_nwisa_uop_map`）→
  `ct_nwisa_sb_assemble` + 4×`ct_nwisa_biq_view` → `ct_nwisa_mmt`（64 depth）+
  `ct_nwisa_rob_pc`；并连接 `ct_idu_top` 的 `nwisa_sb_id_in`/
  `nwisa_biq_slot0..3`/`nwisa_sb_is_out`/`idu_rtu_rob_create*_nwisa_sb`/
  `idu_iu_rf_pipe2_nwisa_biq`，以及 `ct_rtu_top` 的
  `idu_rtu_rob_create*_nwisa_sb`/`rob_nwisa_sb0..2`/`nwisa_retire_vld`。
- MMT alloc seam 接 `x_nwisa_uop_emit.meta_alloc_req/gnt/ref`；D4 meta write
  tap 接 `x_nwisa_mmt.meta_wr_*`；MMT 正常释放由
  `nwisa_retire_vld[s] && rob_nwisa_sb_s[15]` 生成（Pass 3 placeholder，
  Pass 4 只替换正常释放源，接口不变）；flush = `rtu_yy_xx_flush`。
- **PENDING 占位（如实登记）**：
  - P3-B：`nwisa_fetch_valid/data/addr/wmask/exc_*` 暂 tie 0；
    `boot_pc/restart_pc/cf_redirect_vld/pc`、`pred_hint_*` 暂 tie 0；
    `ct_ifu_top` tap/BFI 端口未落地前需由 P3-B 接线到 ct_core 这些 net。
  - P3-D：`ct_nwisa_sb_assemble` 的 `pcfifo_vld/pcfifo_id` 暂 tie 0；
    `ct_nwisa_rob_pc` 的 `pcfifo_next_pc/pcfifo_cmplt` 暂 tie 0；
    `ct_nwisa_mmt.rd_ref3/rd_en[3]`（BJU 读口）暂 tie 0；
    pcfifo 实例/BJU 臂未在 ct_core 实例化（属 P3-D 写域）。接口 net 名已冻结
    在本块，P3-D 落地后直接在 ct_core 内替换 0 占位即可。
  - 全 NWISA C910 顶层在 P3-B/P3-D 叶模块落地前不可完整仿真；本 lane 提供
    单元 TB + 模块级语法/lint + 生成器证据；真实 splice 冒烟属 M4/P3-E 收口。

---

## 4. 生成器确定性与默认中性证据

### 4.1 生成器结构与 anchor 约束

- **受管 IDU**（`vendor_surgery.py`）：
  - 新增 `NWISA_GUARD/ wrap_nwisa` 与
    `_nwisa_id_dp_sites/_nwisa_ir_dp_sites/_nwisa_pipe_entry_sites/
    _nwisa_is_dp_sites/_nwisa_biq_entry_sites/_nwisa_biq_iq_sites/
    _nwisa_rf_dp_sites/_nwisa_idu_top_sites`，**追加在 legacy P2A/2B/2C/2D
    sites 之后**（先 legacy 后 NWISA；所有 anchor 均精确匹配 pristine
    legacy 行，且逐文件在基线中验证 exact-once，不锚 `UISA_P2*` 生成行）；
  - `ct_idu_id_dp.v`/`ct_idu_ir_dp.v`/`ct_idu_is_biq.v`/`ct_idu_is_biq_entry.v`
    加入 `ALL_GENERATED_FILES` 与 `build_lsiq_final_sites`/
    `build_viq_final_sites`（`--check --queue all` 现在重生成全部受管文件
    legacy+NWISA）；
  - 结构改造：`_build_lsiq_legacy_sites` + `_append_nwisa_sites`，保证
    P2D/VIQ legacy 也先于 NWISA apply。
- **未受管 vendor**（新 `nwisa_surgery.py`）：
  - 同一 anchor/site/`--check`/`--emit` 机制，`ifdef NWISA_FRONTEND` +
    `DO-NOT-EDIT` markers；覆盖 `ct_rtu_rob.v`、`ct_rtu_top.v`、
    `ct_core.v`；`ct_rtu_rob_rt.v`/`ct_rtu_rob_entry.v`/`ct_rtu_retire.v`
    当前无 site（保持 pristine；legacy EPC/返回路径未改）；
    `ct_ifu_top.v`/`ct_ifu_ifdp.v`/`ct_ifu_ipdp.v`/`ct_ifu_pcgen.v`/
    `ct_iu_top.v`/`ct_iu_bju.v` 作为 P3-B/P3-D anchor-spec 预留槽（当前
    0 sites，pristine == tree）。
- **生成块**：`markers=True`（`DO-NOT-EDIT ... site=nwisa.*` /
  `END-DO-NOT-EDIT`），全部位于 `` `ifdef NWISA_FRONTEND `` 内（端口声明亦
  在 ifdef 内；端口列表分隔逗号放入 ifdef 内以免改变默认 token）。

### 4.2 字节一致 `--check` 证据

```
$ python3 core/generator/vendor_surgery.py --check --queue all   # rc=0
OK   ct_idu_is_dp.v: 48 sites, byte-identical
OK   ct_idu_is_pipe_entry.v: 16 sites, byte-identical
OK   ct_idu_is_aiq0.v: 22 sites, byte-identical
OK   ct_idu_is_aiq0_entry.v: 6 sites, byte-identical
OK   ct_idu_is_aiq1.v: 22 sites, byte-identical
OK   ct_idu_is_aiq1_entry.v: 6 sites, byte-identical
OK   ct_idu_rf_dp.v: 98 sites, byte-identical
OK   ct_idu_top.v: 38 sites, byte-identical
OK   ct_idu_id_dp.v: 5 sites, byte-identical
OK   ct_idu_ir_dp.v: 5 sites, byte-identical
OK   ct_idu_is_biq.v: 48 sites, byte-identical
OK   ct_idu_is_biq_entry.v: 12 sites, byte-identical
OK   ct_idu_is_lsiq.v: 30 sites, byte-identical
OK   ct_idu_is_lsiq_entry.v: 6 sites, byte-identical
OK   ct_idu_is_viq0.v: 22 sites, byte-identical
OK   ct_idu_is_viq0_entry.v: 6 sites, byte-identical
OK   ct_idu_is_viq1.v: 22 sites, byte-identical
OK   ct_idu_is_viq1_entry.v: 6 sites, byte-identical

$ python3 core/generator/nwisa_surgery.py --check                # rc=0
OK   ct_rtu_rob.v: 6 sites, byte-identical
OK   ct_rtu_top.v: 7 sites, byte-identical
OK   ct_rtu_rob_rt.v: 0 sites, byte-identical
OK   ct_rtu_rob_entry.v: 0 sites, byte-identical
OK   ct_rtu_retire.v: 0 sites, byte-identical
OK   ct_core.v: 4 sites, byte-identical
... (IFU/IU 预留槽 0 sites, byte-identical)
```

### 4.3 默认/legacy token identity 自检（ad-hoc，非 ci 脚本）

- 用 `iverilog -E` 对 11 个被触碰 vendor 文件预处理，比较 **HEAD
  (`1c53293`, pass3-contract-frozen)** 与工作树 token 序列；配置
  `none`/`SHADOW`/`SHADOW_P2`/`SHADOW_P2_P2B`/`SHADOW_P2_P2B_P2C`/
  `SHADOW_P2_P2B_P2C_P2D` 全部一致：`TOKEN_IDENTITY_ALL ok=1`。
- 说明：正式的 `ci/nwisa/token_identity.py` 与 block audit 属 P3-E 写域；
  本 lane 的生成块严格在 ifdef 内且有 markers，供 P3-E 硬门复核。

---

## 5. 验证命令与结果（精确命令 + 退出码）

统一运行（全部 rc=0）：

```
TMPDIR=/home/yanlu/gentmp/tmp bash core/tb/run_p3c.sh      # rc=0
```

其中逐项：

| 命令 | 退出码 | 结果摘要 |
|---|---:|---|
| `python3 core/generator/vendor_surgery.py --check --queue all` | 0 | 18 文件 byte-identical |
| `python3 core/generator/nwisa_surgery.py --check` | 0 | 12 文件 byte-identical |
| `python3 core/generator/nwisa_uop_map.py --check` | 0 | `OK --check=1 json_sha256=c9c8c4c3…` |
| `python3 core/tb/nwisa_uop_map_golden.py --selfcheck` | 0 | `OK LUOP_WIDTH=202 MACRO_WIDTH=49` |
| `verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP -Icore/generated --top-module <m> core/rtl/<m>.v`（`ct_nwisa_mmt`, `ct_nwisa_biq_view`, `ct_nwisa_rob_meta`, `ct_nwisa_rob_pc`, `ct_nwisa_sb_assemble/ct_nwisa_sideband.v`） | 0 | 零 warning（另 `-GMMT_DEPTH=255 -GPC_W=64` 零 warning） |
| `python3 core/tb/p3c_mmt_test.py` | 0 | `NWDEC_P3_MMT FINAL ops=1854 alloc=1014 rel=640 max_occ=32 full_bp=12 flush_clears=17 live_after_flush=0 errors=0`（注：其中 `mon_err=2003` 为定向/随机**负向用例期望违例计数**已验证与 golden 一致；FINAL `errors` 记录 RTL↔golden 差异=0） |
| `python3 core/tb/p3c_robpc_test.py` | 0 | `NWDEC_P3_ROBPC FINAL cases=413 macros=413 retires=413 mismatches=0 errors=0` |
| `python3 core/tb/p3c_biq_sb_test.py` | 0 | `NWDEC_P3_BIQ FINAL vectors=412 fields=34608 mismatches=0 errors=0`；`NWDEC_P3_SIDEBAND FINAL uops=1200 checks=2745 violations=0` |
| `python3 core/tb/p3c_d4_meta_test.py` | 0 | `NWDEC_P3_D4_META FINAL cases=11 mismatches=0 errors=0` |
| `TMPDIR=… bash core/tb/run_nwisa_d3.sh` | 0 | `NWDEC_D3_RUNNER FINAL matrix_rc=0 corpus_rc=0 PASS` |
| `TMPDIR=… bash core/tb/run_nwisa_d4.sh` | 0 | `NWDEC_D4_MAP FINAL bundles=869 … mismatches=0 errors=0`；`NWDEC_D4_EMIT FINAL … errors=0 violations=0`；`NWDEC_D4_GATE FINAL errors=0 failures=none` |

模块级语法检查（NWISA defines）：

```
iverilog -g2001 -DNWISA_FRONTEND -DUISA_NWISA_PROFILE -Icore/generated -Icore/rtl \
  -I<vendor dir> -o /tmp/chk.vvp -s <module> <changed vendor file>
```
- 11 个被触碰 vendor 文件在 `+define+NWISA_FRONTEND +define+UISA_NWISA_PROFILE`
  与默认无 define 下均无语法错误（仅报告未提供的 vendor 其他模块
  `Unknown module type`，非本 lane 写域；完整 NWISA 顶层编译待 P3-B/P3-D 落地）。

测试覆盖要点（对应契约 §11.1）：
- MMT：alloc/free/flush/release、表满反压、0 live after flush、无泄漏/无重复/
  无未分配释放、重用前重写=0、`ref=0/1..255` 边界、参数 32/255 与 PC_W=64、
  `bundle_pc/len/fmt/cf_kind/trap_present` 写入与零填字段、高位 0 断言；
- ROB PC：多 macro/52nd piece/跨拍 continuation 等价、trap/CF+trap、多 slot 同
  ref、非 last 不推进、pcfifo complete/未 complete、fault/trap 返回点、
  `pc+bundle_len` 回绕；
- ROB sideband 数组：4 create 端口 + 6 read 指针 + retire/shadow 更新控制 +
  flush 清空，逐拍对齐 golden；
- BIQ view：81-bit 逐位 golden 412 向量（含 cf 全集/保留值/guard p0/idx≥32/
  call dst r31/pred_hint bit1=0/len 断言对应标志）；
- sideband：1200 uop（4 slot）26-bit 逐位 golden + 45 项 vendor transport
  结构/使能/guard/marker 检查；
- D4 meta：trap_present 单源 golden 8 case + emit meta tap 3 frames（grant
  门控/ref/pc/len/fmt/cf/trap/首槽 macro_t 一致）。

---

## 6. 偏差 / 最佳读数 / STOP 登记

- **STOP：无开放 STOP（0 项）**。未发现需要 oracle 的契约级语义冲突。
- **契约笔误（最佳读数，非 STOP）**：§7.1 BIQ 字段表 `bundle_len` 位段写
  `[80:73]`（宽 7），但 `pred_hint` 占 `[73:72]`，bit 73 重叠；按总宽
  `NWISA_BIQ_W=81` + 字段宽度加和，唯一无重叠布局为 **`bundle_len[80:74]`**
  （8+4+32+11+11+1+5+2+7=81）。RTL 与 golden TB 均采用 `[80:74]`；请 P3-E/
  P3-A 在收口文档中登记该位段勘误。
- **最佳读数实现（已登记）**：
  1. ID sideband 传输在 NWISA 构建不使用 legacy split 语义（4 slot 直接寄存/
     搬运，与 legacy IR/IS 写使能同拍）；sideband 无独立 valid 位，valid 清
     除由 flush（ID dp/ROB/MMT）与 legacy valid 控制协同完成（见 §3.2）、
     flush 清 sideband 数据（ROB/MMT 侧）。
  2. ROB create sideband 槽映射（同一 create 组取首 slot）：
     create0 sel 0/1/2→inst0；create1 sel 0/1/4→inst1、2→inst2、3→inst3；
     create2 sel 0/2→inst2、3→inst3；create3→inst3；非法 sel 输出 x
     （与 legacy create data sel 的组首一致）。
  3. `ct_idu_is_biq.v` 与 `ct_idu_is_pipe_entry.v` 虽未在 prompt 列表逐个
     点名，但属受管 IDU（`vendor_surgery` 单 owner）及 BIQ/sideband 传输必需，
     按契约 §12.1 `ct_idu_is_*entry.v` / vendor_surgery 单 owner 纳入；
     `ct_idu_is_biq.v` 已加入 `ALL_GENERATED_FILES`。`ct_idu_top.v` 同属 P3-C
     单 owner。
  4. `ct_idu_is_dp` 到 ROB 的 `last` release → MMT 由 `ct_core` 用
     `nwisa_retire_vld & rob_nwisa_sb[15]` 生成（Pass 3 placeholder，Pass 4
     仅替换正常释放源）。
  5. D4 golden 模型 `nwisa_uop_map_golden.py` 未改（冻结 golden 禁止修改）；
     `trap_present` 语义用独立 `p3c_d4_meta_test.py` 对照同一
     `golden_decode_tables.json` 验证；P3-E 重跑 D1–D4 回归零 mismatch。
  6. D4 `s_`/`ir_dp`/`is_dp` 等 vendor 文件新端口默认不连接（旧实例化端口
     缺省），仅 `ifdef NWISA_FRONTEND` 分支在 NWISA 构建启用；默认构建 token
     不变。
  7. `ct_core` 中 P3-B/P3-D 叶接口占位 tie 0（见 §3.4），不是最终语义缺失，
     只是依赖未落地；在报告中明确。

---

## 7. 交接 P3-E / 后续 lane

- **P3-E 硬门**：
  - 将新 `core/rtl` 文件加入 NWISA 构建文件列表：
    `ct_nwisa_mmt.v`、`ct_nwisa_biq_view.v`、`ct_nwisa_rob_meta.v`、
    `ct_nwisa_rob_pc.v`、`ct_nwisa_sideband.v`（另有既有 `ct_nwisa_*`）；
  - 运行 `core/tb/run_p3c.sh`（内含双 generator `--check`、lint、5 个单元
    TB、D3/D4 回归）作为 M2/M4 证据；
  - 运行 `ci/nwisa/p3_nwisa_block_audit.py`：所有新增 vendor 行均在
    `ifdef NWISA_FRONTEND` + `DO-NOT-EDIT` 块内；token identity 5+1 配置
    本 lane 自检 `TOKEN_IDENTITY_ALL ok=1`（对照 HEAD
    `pass3-contract-frozen`；正式固化 ref/脚本由 P3-E 完成）；
  - `NWDEC_P3_MMT/ROBPC/BIQ/SIDEBAND` FINAL 行由上述脚本输出（MMT 负向用例
    的 `mon_err` 非 FINAL `errors`，P3-E 解析时不要把 `mon_err` 当错误）；
- **P3-B 接线点**：`ct_ifu_top` 的 tap/BFI fetch beat 与
  flush/redirect/boot/restart/pred_hint 输出接到 `ct_core.v` NWISA 块中
  `nwisa_fetch_*`/`nwisa_bf_*`/`nwisa_pred_*` 等 net（当前 tie 0）；
  若 P3-B 需要 IFU 侧 ifdef anchor，提交 anchors/spec 给 `nwisa_surgery.py`
  （IFU 槽已预留）。
- **P3-D 接线点**：
  - BJU 消费 `ct_idu_top`/`ct_core` 的 `idu_iu_rf_pipe2_nwisa_biq[80:0]`；
  - pcfifo create 输出（`pcfifo_vld/create_idx[4:0]`）接入
    `ct_core` 的 `ct_nwisa_sb_assemble.pcfifo_vld/pcfifo_id`；
  - pcfifo completion（`cmplt_next_pc/cmplt_taken/cmplt`）接入
    `ct_nwisa_rob_pc` 对应 slot；
  - BJU pcfifo read/complete + `link_value`/返回点元数据接 MMT 第 4 读口
    （`rd_ref3/rd_en[3]`）与 `ct_rtu_top` 的 `nwisa_retire_vld` 等；
  - IU vendor ifdef anchor 提交给 `nwisa_surgery.py` 预留槽。
- **Pass 4 交接**：MMT entry 原地补全（fault_slot/exception_class/
  exception_valid/dlc_rule/privileged + raw sidecar 同 ref）接口不变；
  正常释放源从 `last piece retire` 替换为 Macro ROB；`trap_present` 与
  `cf_kind` 已写；`group_seq/first/last/fault_slot` sideband 已完整传输；
  flush 中心化原子释放已实现；Pass 4 只需扩写/扩源，无需改 ref 语义/接口。
- **Pass 5/7 交接**：BIQ `src0/dst` 物理 tag 参数化不重排 81-bit 视图；
  `nwisa_fault_pc/nwisa_trap_pc/nwisa_next_pc`（内部 PC_W-bit byte PC）供
  Pass 7 映射到 `rtu_cp0_epc/mtval`；当前默认 `rtu_cp0_epc/mtval` 未改。
- **MMT 读口/时序/面积报告**：见本报告 §1.2（M4 前已具备）。

---

## 8. 集成补充（P3-B / P3-D 落地后的 follow-up，2026-12-31）

> 本节为 P3-B（`8593786`）/ P3-D（`40774a2`）落地后的 P3-C 单 owner
> 集成补充：IFU/IU anchor 转录、`ct_core` 最终接线、剩余 tie 说明与验证
> 证据。未改契约、未改 P3-B/P3-D 的 RTL/spec/staged 文件、无 commit。

### 8.1 生成转录状态（P3-B IFU / P3-D IU）

- **P3-B `ct_ifu_top.v`（18 sites）**：
  - 全部 `P3B-IFU-TOP-01..18` 已转录进
    `core/generator/nwisa_surgery.py::_ifu_top_sites()`（anchor 原样取自
    `p3b_ifu_anchors.spec`；全部 anchor 在 pristine 基线 exact-once；
    `wrap_ifdef` 原行保留在 `else` 分支）；
  - 生成结果与 `core/tb/p3b_staged/ct_ifu_top.v` **字节差异仅 36 行
    DO-NOT-EDIT/END-DO-NOT-EDIT marker 注释**（每 site 2 行；契约 §10.2
    要求 marker）；非注释行 100% 一致（已 `diff -u` 核对）；
  - `core/tb/p3b_ifu_surgery.py --check` rc=0（staged sha256
    `984c00b8…299757` 不变）。因该脚本原先从**当前 vendor 树**取 src，
    P3-C 生成后 vendor 树已含 NWISA 块，故将该脚本的 pristine source 读取
    改为 `git show vendor-openc910-baseline:<path>`（fallback 当前树）；
    spec/staged 内容与 anchor 未改。
  - 其余 IFU 槽 `ct_ifu_ifdp.v`/`ipdp.v`/`pcgen.v` 按 P3-B 说明保持 0 site
    （pristine == tree）。
- **P3-D `ct_iu_bju.v`（3 sites）+ `ct_iu_top.v`（4 sites）**：
  - `ct_iu_bju.v`：`BJU_PRE_INSTANCE`（`insert_before` 于 legacy pcfifo 实例
    注释前，打开 `ifdef NWISA_FRONTEND` regs/wires 并打开
    `` `ifndef NWISA_FRONTEND `` 包住 legacy pcfifo 实例）；
    `BJU_POST_INSTANCE`（`insert_after` legacy 实例 6 行 anchor，先
    `` `endif `` 关闭 ifndef 再 `` `ifdef NWISA_FRONTEND `` 实例化
    `ct_nwisa_bju_pcfifo`/`ct_nwisa_bju_arm`、EX1/EX2、tie-off）；
    `BJU_PORT_LIST`（`insert_between` `[rtu_yy_xx_flush, ");"]`，逗号前缀
    35 个叶端口）；
  - `ct_iu_top.v`：`TOP_PORT_LIST`（`insert_between`
    `[vfpu_iu_ex2_pipe7_mfvr_preg, ");"]`）、`TOP_DECLS_IO`/`TOP_DECLS_WIRE`
    （`insert_after` 对应 input/wire）、`TOP_BJU_CONNECTIONS`（`insert_after`
    bju 实例末两行连接）；
  - 块内容取自 `p3d_iu_staged/*.blocks.vh`：剥离 `// @BLOCK` 分隔行与过时
    `// PENDING P3-C GENERATION` 注释，保留参考 guard 结构（PRE/POST 成对
    ifndef/ifdef）并加入 DO-NOT-EDIT markers（NWISA 分支内）；所有 anchor
    对 pristine vendor exact-once；
  - `nwisa_p3d_anchor_check.py` 因原脚本断言“vendor IU 无 NWISA token”且
    直接在当前 vendor 树匹配 anchor，P3-C 生成后改为对 frozen
    `vendor-openc910-baseline` 做 anchor/neutral 校验（spec/staged 未改）；
    `bash core/tb/run_nwisa_p3d.sh /tmp/opencode/p3d` rc=0；
  - `ct_iu_special.v`/`ct_iu_bju_pcfifo*.v` 按 spec `no_edit_files` 保持
    pristine。
- **默认构建中性**：新增 IFU/IU/`ct_core` 全部在
  `ifdef NWISA_FRONTEND`/`ifndef NWISA_FRONTEND` 内；ad-hoc
  `iverilog -E` token 对比（14 个被触碰 vendor 文件 ×
  `none/SHADOW/SHADOW_P2/SHADOW_P2_P2B/SHADOW_P2_P2B_P2C/…P2D`，对照 HEAD
  `df6094c`）全部一致 `TOKEN_IDENTITY_ALL ok=1`。

### 8.2 `ct_core.v` 最终接线表（source → sink）

所有连线位于 `ifdef NWISA_FRONTEND`（经 `nwisa_surgery.py` 生成，markers
齐全）；默认分支保持 legacy 原行。

| 信号 / 路径 | 源 | 汇 | 说明 |
|---|---|---|---|
| `nwisa_bf_valid/data/len_bytes/pc/fetch_exc_vld/vec` | `ct_ifu_top`（P3-B staged BFI 输出） | `ct_nwisa_decode_core`（D3） | 删除 P3-C 早期重复 `ct_nwisa_bfi_wrap` 占位；BFI 仅由 P3-B IFU top 内实例化 |
| `nwisa_bf_ready` | `ct_nwisa_decode_core.bf_ready` | `ct_ifu_top.nwisa_bf_ready` | D3 反压回 IFU BFI/FAB |
| `nwisa_bf_flush` | `ct_ifu_top.nwisa_bf_flush`（adapter flush_out/pred hint 合并） | `nwisa_pipe_flush` → D3 `.flush`、D4 emit `.flush`、MMT `.flush`、create adapter `.flush`、IU leaf `nwisa_flush` | canonical NWISA pipeline flush（含 redirect flush） |
| `nwisa_flush` | `rtu_yy_xx_flush` | `ct_ifu_top.nwisa_flush`（adapter flush_in） | 全局 flush 源 |
| `nwisa_pred_pc/bundle_len/bundle_vld` | `ct_ifu_top`（BFI accepted bundle 观测） | `ct_nwisa_pred_adapter` 观测输入 / lint consume | hint-only 观测 |
| `nwisa_redirect_bju_vld/pc` | `nwisa_cf_valid & nwisa_cf_taken`、`nwisa_cf_next_bundle_pc`（IU BJU arm） | `ct_ifu_top.nwisa_redirect_bju_*` | taken CF 重定向；untaken fallthrough=顺序 pc+len 无需 redirect |
| `nwisa_redirect_rtu_vld/pc` | tie `1'b0` / `40'd0` | `ct_ifu_top` | **Pass 4/7 domain**（trap/fault delivery / 返回点 redirect 事件源未在 Pass 3）；内部 byte PC 已由 `nwisa_fault_pc/trap_pc/next_pc` 暴露 |
| `nwisa_redirect_exc_vld/pc` | tie `1'b0` / `40'd0` | `ct_ifu_top` | **Pass 4/7 domain**（取指异常恢复 redirect；Pass 3 BFI 负责 FETCH_MISALIGNED/异常 frame halt，恢复 redirect 归 Pass 7） |
| `nwisa_restart_pc` | `nwisa_rob_next_bundle_pc[39:0]`（ROB PC 恢复 slot0） | `ct_ifu_top.nwisa_restart_pc` | best-reading：flush-only 重启点取 ROB 可恢复下一 bundle 入口；Pass 4/7 架构 redirect 覆盖 |
| `nwisa_boot_pc` | `40'd0` | `ct_ifu_top.nwisa_boot_pc` | v1 与 legacy `ct_ifu_pcgen` reset `if_pc=0`（byte PC 0）一致；平台 boot vector 覆盖留后续 |
| `nwisa_pred_hint_en` | `1'b0` | `ct_ifu_top`、`ct_nwisa_pred_adapter` | 契约 §9 `pred_hint_en=0` 可接受退出；pred adapter 输出仅 lint consume |
| `ct_ifu_top` legacy `iu_ifu_chgflw_*`/`rtu_ifu_chgflw_*` 输入 | NWISA 分支 tie `0`（宽度对应） | 同上（`else` 保留原连接） | P3-B caveat：避免 legacy IU/RTU 覆盖 pcgen NWISA redirect；仅 IFU 实例连接处 ifdef 替换，默认 token 不变 |
| `meta_wr_en/ref/bundle_pc` | D4 `ct_nwisa_uop_emit` meta tap | `ct_nwisa_mmt` + `ct_nwisa_pcf_create_adapter`（`pc_by_ref[ref]`） | create 记录 bundle_pc 来源 |
| `pkt_valid/slot_vld/luop/macro_t` | D4 emit egress packet | `ct_nwisa_pcf_create_adapter`、`ct_nwisa_sb_assemble`、4×`ct_nwisa_biq_view` | ID 边界打包源 |
| `pcf_create_vld[1:0]/data[181:0]` | `ct_nwisa_pcf_create_adapter` | `ct_iu_top` → `ct_iu_bju` `x_nwisa_pcfifo` | CF 宏 first slot 在 egress 创建；≤2/拍；非 CF 不请求 |
| `pcf_create_ready/idx/idx_vld` | `x_nwisa_pcfifo` | `ct_nwisa_pcf_create_adapter` | `pkt_ready` 受 create gating（包内 >2 CF 宏分多拍保持包；`create_ready=0` 时保持不丢） |
| `nwisa_pkt_ready` | `ct_nwisa_pcf_create_adapter.pkt_ready` | D4 emit `pkt_ready` | 替代早期 `1'b1` 占位；ensure 所有包内 CF first slot 已获得 idx 才发射 |
| `sb_pcfifo_vld[3:0]/id[19:0]` | create adapter（含 continuation 继承 active id） | `ct_nwisa_sb_assemble` → `nwisa_sb_id_in[103:0]` → `ct_idu_top` | pcfifo_id 在 ID→IR 写时已为 `create_idx` 终值 |
| `idu_iu_rf_pipe2_nwisa_biq[80:0]` | `ct_idu_top`（IDU RF pipe2 BIQ 视图输出） | `ct_iu_top.nwisa_biq_view`；同时 `[7:0]` 作为 BJU ref | 与 P3-D arm `biq[80:74]` 一致 |
| `nwisa_bju_pcfifo_vld/id[4:0]` | create adapter `ref2pcf` map（`bju_ref=pipe2 BIQ ref`） | `ct_iu_top` → BJU pcfifo read/cmplt idx | map 在 create 成交写入、release/flush 清除 |
| `nwisa_bju_trap_present` | 注册后的 `nwisa_mmt_rd3[97]`（`rd_ref3=pipe2 BIQ ref`、`rd_en[3]=bju_pcfifo_vld`；`idu_iu_rf_bju_gateclk_sel` 使能寄存） | `ct_iu_top` → arm `trap_present_i` | **对齐说明**：staged `ct_iu_bju` EX1 捕获 BIQ view 时未单独寄存 trap；此 register 与 staged EX1 捕获同使能，保证 EX1 周期 trap 与 BIQ view 同 macro |
| `nwisa_pcf_pop_vld[2:0]/pop_idx[14:0]` | `nwisa_retire_vld[k] & rob_nwisa_sb_k[15] & rob_nwisa_sb_k[20]`；idx=`sb[25:21]` | `ct_iu_top` → pcfifo pop | 仅 last piece 且 pcfifo_vld 时 pop |
| `nwisa_pcf_pop_pop_vld/pop_data[404:0]` | `x_nwisa_pcfifo` | `ct_nwisa_rob_pc`：`pcfifo_next_pc[k] = pop_data[k*135+92 +:40]`；`pcfifo_cmplt[k] = pop_pop_vld & rec_cmplt[133] & rec_vld[132]` | next_bundle_pc / trap 返回点由 pop 完成记录驱动 |
| `nwisa_pcf_full` | `x_nwisa_pcfifo.full` | lint consume / P3-D legacy `pcfifo_full` tie-off 已在 IU staged 内部 | — |
| `nwisa_cf_*`（CF result metadata/tokens/link） | `ct_iu_top`（P3-D BJU arm EX1） | `ct_core` 内部网：`nwisa_cf_valid/taken/next_bundle_pc` → redirect；其余 lint consume / 供后续 Pass4/5/7 | 完整 §7.2 字段；Pass3 不写 CSR/GPR |
| MMT allocator `meta_alloc_req/gnt/ref` | D4 emit ↔ `x_nwisa_mmt` | — | 不变 |
| MMT normal release `rel_en/rel_ref0..2` | `nwisa_retire_vld & rob_nwisa_sb[15]`，ref=`sb[7:0]` | `x_nwisa_mmt` + create adapter（清 ref2pcf） | Pass 3 last-piece retire placeholder（Pass4 换释放源） |
| MMT read ports 0..2 | ROB retire sideband refs（`rd_en=retire_vld`） | `ct_nwisa_rob_pc`（`rd_data0..2`） | 3 退休槽 |
| MMT read port 3 | `idu_iu_rf_pipe2_nwisa_biq[7:0]` / `bju_pcfifo_vld` | `nwisa_mmt_rd3[97]` → trap register | BJU/commit 读口 |
| `ct_rtu_top` / `ct_idu_top` NWISA sideband | 既有 P3-C 连线 | `rob_nwisa_sb0..2`、`nwisa_retire_vld` | 保持 |
| `ct_nwisa_pred_adapter` | `pred_hint_en=0`、IFU accepted bundle 观测 + D4 first-slot cf/guard | 输出仅 `_unused_nwisa_core` 消费 | hint-only，不改变 decoder 正确性 |
| 新增模块 | `core/rtl/ct_nwisa_pcf_create_adapter.v` | `ct_core` 实例化 | P3-C 集成基础设施：create gating + 4-slot 包→pcfifo + ref map |

### 8.3 仍保留的 tie / 边界（精确说明，不伪造连接）

1. **`nwisa_redirect_rtu_vld/pc = 0`、`nwisa_redirect_exc_vld/pc = 0`**：
   Pass 3 不实现 trap/fault 执行二分与取指异常恢复 redirect（Pass 4/7
   归属）。ROB PC 恢复已产生内部 byte 返回点 `nwisa_fault_pc`（bundle 入口，
   重执行）、`nwisa_trap_pc`（CF taken 目标或 pc+len 下一 bundle 入口）、
   `nwisa_next_pc`；Pass 4/7 只需产生对应 vld 并切换这两根源线。
2. **`nwisa_boot_pc = 0`**：v1 与 `ct_ifu_pcgen` reset `if_pc=0` 对齐；
   C910 平台 boot vector/RVBA 覆盖不在 Pass 3 范围。
3. **`nwisa_restart_pc = nwisa_rob_next_bundle_pc[39:0]`**：flush-only 重启点
   best-reading；若 ROB 无有效恢复元数据则退化为 MMT[ref0] 读 0（与 reset
   PC 0 一致）；Pass 4/7 架构重定向/异常重启源落地后覆盖。
4. **`nwisa_pred_hint_en = 0`**：契约 §9 明确 hint-only、`pred_hint_en=0`
   可接受退出；pred adapter 输出不接 bfi_wrap hint（staged IFU top 中
   `.pred_hint_vld(1'b0)`）。
5. **`nwisa_bju_trap_present` 寄存对齐**：见上表；为适配 staged `ct_iu_bju`
   不在 EX1 单独寄存该 leaf 输入的既有结构，ct_core 以
   `idu_iu_rf_bju_gateclk_sel` 同使能寄存 MMT 查表结果；若后续统一在 IU 内
   寄存可去掉此 register，接口不变。
6. **ID/IR/IS legacy 写使能依赖（未在本次范围新增模拟数据流）**：
   本 lane 的 vendor sideband 传输按契约 §5.1 “与 legacy 信号并行、同写使能”
   实现；而 P3-B staged `ct_ifu_top` 在 NWISA 构建将
   `ifu_idu_ib_inst*_vld/data`、`ifu_idu_ib_pipedown_gateclk` tie 0（旁路
   legacy ID 指令流）。当前 `ct_core` 已把 `nwisa_sb_id_in`/`nwisa_biq_slot*`
   接到 `ct_idu_top`，但尚未用 D4 egress 包构造 legacy ID 3-slot 指令/valid
   /gateclk 来驱动 vendor ID/IR/IS 的时钟使能（4-slot D4 包 vs 3-slot legacy
   ID 输入的映射属额外 gearbox + 指令占位语义）。若 P3-E 真实 splice 元数据
   冒烟需要完整 D4→ID→IR→IS→ROB 推进，需要下一步在此处接
   D4→IDU 控制/数据 bridge 或在 vendor IDU 侧增加 NWISA 独立写使能分量；
   本报告不声称已打通此 legacy 写使能路径，也不以 tie 0 冒充它。
7. **PC_W**：P3-B/P3-D vendor 叶端口按契约 v1 固定 40-bit；`PC_W>40` 需按
   P3-B/P3-D 报告契约升版参数化 vendor 侧（新 `ct_nwisa_*` 模块保持 PC_W
   参数化）。
8. **pcfifo 创建时机 best-reading**：将契约“宏形成/egress 首 µop 发射前”
   落为 D4 4-slot egress 包边界创建（`ct_nwisa_pcf_create_adapter`）：包内
   所有 CF first slot 获得 `create_idx` 后才 `pkt_ready`，故 `pcfifo_id`
   在 ID→IR sideband 写出时已是终值；>2 CF 宏/包时保持包分拍创建，不丢不重；
   非 CF（`cf_kind==SEQ`）不占条目；guard 字段取 first µop 规范化 guard
   （与 `ct_nwisa_biq_view` 同式），bht/chk 置 0（预测 stub）。

### 8.4 Follow-up 验证命令与退出码（实测）

| 命令 | 退出码 | 结果 |
|---|---:|---|
| `python3 core/generator/nwisa_surgery.py --check` | 0 | 12 文件 byte-identical（含 `ct_ifu_top.v` 18 sites、`ct_iu_top.v` 4、`ct_iu_bju.v` 3、`ct_core.v` 12） |
| `python3 core/generator/vendor_surgery.py --check --queue all` | 0 | 18 文件 byte-identical |
| `python3 core/tb/p3b_ifu_surgery.py --check` | 0 | `P3B_IFU_SURGERY check OK operations=18 default_tokens=21230 staged_sha256=984c00b8…299757` |
| `bash core/tb/run_p3b_splice.sh` | 0 | overall exit=0 |
| `bash core/tb/run_nwisa_p3d.sh /tmp/opencode/p3d` | 0 | `NWDEC_P3D_BIQCONSUME FINAL … errors=0`；`NWDEC_P3D_IU_ANCHORS sites=7 anchors_once=7 blocks=7 no_edit=4 default_neutral=1 errors=0`；overall exit=0 |
| `bash core/tb/run_p3c.sh` | 0 | 见下：P3-C 单元/D3/D4 全绿；含新增 adapter test 与 lint |
| `verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP -Icore/generated --top-module ct_nwisa_pcf_create_adapter core/rtl/ct_nwisa_pcf_create_adapter.v` | 0 | 零 warning |
| `iverilog -g2001 -DNWISA_FRONTEND -DUISA_NWISA_PROFILE -Icore/generated -Icore/rtl -s <mod> <ct_ifu_top/ct_iu_top/ct_iu_bju/ct_core>.v` | 0（无 syntax error） | 仅缺全 chip 其他 vendor 模块（未提供文件），非语法错误 |
| ad-hoc token identity（14 vendor 文件 × 6 legacy 配置 vs HEAD `df6094c`） | 0 | `TOKEN_IDENTITY_ALL ok=1` |

`run_p3c.sh` 关键 FINAL 行（本次实测）：

```
NWDEC_P3_MMT FINAL ops=1854 alloc=1014 rel=640 max_occ=32 full_bp=12 flush_clears=17 live_after_flush=0 errors=0
NWDEC_P3_ROBPC FINAL cases=413 macros=413 retires=413 mismatches=0 errors=0
NWDEC_P3_BIQ FINAL vectors=412 fields=34608 mismatches=0 errors=0
NWDEC_P3_SIDEBAND FINAL uops=1200 checks=2745 violations=0
NWDEC_P3_D4_META FINAL cases=11 mismatches=0 errors=0
NWDEC_P3_PCF_ADAPTER FINAL checks=30 errors=0
NWDEC_D3_RUNNER FINAL matrix_rc=0 corpus_rc=0 PASS
NWDEC_D4_MAP FINAL bundles=869 ops=2174 pieces=3017 mismatches=0 errors=0
NWDEC_D4_EMIT FINAL packets=759 straddles=396 emitted_uops=3031 errors=0 violations=0
NWDEC_D4_GATE FINAL errors=0 failures=none
```

`NWDEC_P3_PCF_ADAPTER` 测试覆盖：两 CF 宏同包（idx 0/1）、continuation slot
继承 active pcfifo_id、4 CF 宏单包分 2 拍 create + `pkt_ready` 门控、pcfifo
静态 record 逐字段回读（bundle_pc/len/cf/guard/ref）、`ref→pcfifo_id` BJU
查表、release 清 map、flush 清 pcfifo/map 并门控 `pkt_ready/create`。

### 8.5 偏差 / STOP / 交接

- **STOP：无**（所有 P3-B/P3-D anchor 对 pristine vendor exact-once，无需改
  anchor/spec/staged；未发现契约级不可解语义冲突）。
- **脚本适配（非 anchor/语义修改）**：`p3b_ifu_surgery.py` 与
  `nwisa_p3d_anchor_check.py` 原先以“当前 vendor 树 = pristine”为前提读取
  源码；P3-C 生成后 vendor 树必然包含 NWISA 块，故将 pristine source/anchor
  校验改为 `git show vendor-openc910-baseline:<path>`（fallback 当前树）。
  `p3b_ifu_surgery.py --check`、`run_nwisa_p3d.sh` 均恢复 rc=0；P3-B/P3-D
  spec/staged/RTL 文件未改。
- **生成物差异**：`ct_ifu_top.v` 相对 P3-B staged 仅 36 行 DO-NOT-EDIT
  marker 注释；`ct_iu_bju.v`/`ct_iu_top.v` 相对 staged block 内容一致（剥离
  `@BLOCK`/过时 `PENDING` 注释，保留 guard 配对，加 marker）。
- **新增文件**：`core/rtl/ct_nwisa_pcf_create_adapter.v`、
  `core/tb/p3c_pcf_adapter_test.py`（P3-C 集成基础设施/单元验证）；
  `core/tb/run_p3c.sh` 增加 adapter lint + test。
- **P3-E 交接**：NWISA 构建文件列表需加入
  `core/rtl/ct_nwisa_pcf_create_adapter.v`；`fixed N WDEC_P3_NWISA_SURGERY`
  双 `--check` + block audit 应覆盖新增 IFU/IU vendor 文件与 `ct_core`；
  完整 NWISA chip 编译/矩阵仍由 P3-E 收口（本次未运行全 vendor 编译；
  无 syntax error 证据 + token identity + 各 lane TB）。
- **P3-E 真实 splice 冒烟注意点**：若冒烟需要 metadata 经 vendor I/D/IR/IS
  时钟推进，请先与 P3-C/后续确认 §8.3 item 6 的 D4→IDU legacy 写使能 bridge
  是否已在 E 侧或其他 lane 补齐；当前顶层已将 sideband/BIQ/pcfifo/MMT/ROB
  路径连到 IDU/RTU/IU 但未构造 legacy ID 指令流 valid/gateclk。

---

## 9. 修复补充：P3-E 集成编译缺陷生成器层修复（2026-12-31）

> 依据 `core/rtl/P3-E-REPORT.md` §3/§6 偏差与 P3-C 单 owner 修复要求：
> 全部缺陷均在**生成器层**（`core/generator/nwisa_surgery.py` /
> `core/generator/vendor_surgery.py`）修复并重新生成，未手改生成物；
> 为保持下游可重转录一致性，仅补充了 P3-D 源真相文件
> `core/rtl/p3d_iu_anchors.spec` 与
> `core/rtl/p3d_iu_staged/ct_iu_bju.blocks.vh` 的 `BJU_DECLS_IO`
> 块（其余 P3-B/P3-D 冻结内容未改）。无 commit。

### 9.1 逐缺陷根因与修复

| # | 缺陷 | 根因 | 生成器层修复 | 证据 |
|---|---|---|---|---|
| 1 | `ct_iu_bju.v` NWISA 35 个 leaf 端口缺 `input/output` 方向/宽度声明（Verilator 36 errors，并连带 `ct_iu_top` 35 errors） | **P3-D 源 spec/staged 遗漏**：`p3d_iu_anchors.spec` 与 `ct_iu_bju.blocks.vh` 只有 `BJU_PORT_LIST` / `BJU_PRE_INSTANCE` / `BJU_POST_INSTANCE`，从未提供与 `ct_iu_top` `TOP_DECLS_IO` 对应的 BJU 端口声明块；P3-C 转录忠实未擅自补声明 | 在 `p3d_iu_staged/ct_iu_bju.blocks.vh` 增加 `BJU_DECLS_IO` staged 块（9 input + 26 output，宽度逐项取自 spec 冻结 `leaf_ports`）；`p3d_iu_anchors.spec` 增加 `BJU_DECLS_IO` site（anchor `// &Ports; @32`，pristine exact-once）；`nwisa_surgery.py::_iu_bju_sites()` 新增 `nwisa.iu_bju.BJU_DECLS_IO` 生成 site（`wrap_nwisa`）；重新生成 `ct_iu_bju.v`。与 `ct_iu_top.v` 已有 `TOP_DECLS_IO` 声明宽度/种类逐项校验一致（missing=[] bad_width=[] wrong_kind=[]） | `nwisa_p3d_anchor_check`: `sites=8 anchors_once=8 blocks=8 no_edit=4 default_neutral=1 errors=0`；`nwisa_surgery.py --check` rc=0；NWISA_C910 全芯片 lint/compile 通过（见 §9.3） |
| 2 | `ct_idu_is_dp.v` 过程赋值到 output net（`idu_rtu_rob_create{0,1,2}_nwisa_sb`，Icarus illegal l-value） | **vendor_surgery NWISA stage 生成遗漏**：`_nwisa_is_dp_sites()` 在 `nwisa.is_dp.outputs` 只写了 `output [25:0] ...;`（隐式 wire），`nwisa.is_dp.regs` 未为在 `always @(*)` 中赋值的 3 个输出补 Verilog-2001 `reg` 重声明；legacy 输出用 `output + reg` 成对声明 | 在 `_nwisa_is_dp_sites()` 的 `nwisa.is_dp.regs` 生成块增加 `reg [25 :0] idu_rtu_rob_create{0,1,2}_nwisa_sb;`（与 legacy `output`+`reg` 模式一致）；重新生成 `ct_idu_is_dp.v`。并对所有含 NWISA 块的生成 vendored 文件 + `core/rtl/ct_nwisa_*.v` 做过程赋值到非 reg output 的静态审计：0 命中 | `vendor_surgery.py --check --queue all` rc=0（48 sites, byte-identical）；`run_p3c.sh` rc=0；NWISA_C910 编译通过 |
| 3 | `ct_core.v` slot3 `nwisa_biq_oor[3]/rsvd[3]/norm[3]` 越界（wire 声明 `[2:0]` 却 4 实例索引 0..3） | **nwisa_surgery 生成宽度笔误**：`NWISA_CORE_WIRES` 将 4-slot 诊断向量写成 `[2:0]`（误按 3 retire slot 宽度） | `NWISA_CORE_WIRES` 三个向量改为 `[3:0]`；核查其它 slot 数组：`nwisa_biq_slot0..3` 为 4 个独立标量 wire，`nwisa_retire_vld[2:0]` 为真实 3 retire slot，无同类宽度/索引缺陷 | `nwisa_surgery.py --check` rc=0；NWISA_C910 编译通过 |
| 4 | 编译期 NWISA×P2*/SHADOW 互斥 guard 缺失（`code_guard=0`） | P3-C 生成块只做静态互斥设计（配置矩阵不组合），未在 RTL 中放编译期哨兵 | 在 `nwisa_surgery.py::NWISA_CORE_BODY` 顶部（位于 `ifdef NWISA_FRONTEND` 内，因此默认构建 token 中性）为每个禁用 define（`UISA_SHADOW`、`UISA_P2/P2_SWITCH`、`UISA_P2B/P2B_SWITCH`、`UISA_P2C/P2C_SWITCH`、`UISA_P2D/P2D_SWITCH`）生成嵌套 `ifdef ... `endif`：内含 `error "NWISA_FRONTEND is mutually exclusive with <DEFINE>"` 与 Verilog-2001 可移植哨兵实例化 `nwisa_mutex_violation__NWISA_FRONTEND_with_<DEFINE> illegal();`。`error 使 verilator、iverilog `-g2001` 均在编译期报错；即使工具忽略 `error，不存在的模块实例化也会在 elaboration 失败 | `mutual_exclusion_check.py`: `NWDEC_P3_MUTEX matrix_combines=0 code_guard=1 errors=0`；正/负测试见 §9.4 |

### 9.2 生成器 / 源真相变更清单

- `core/generator/nwisa_surgery.py`：新增 `nwisa.iu_bju.BJU_DECLS_IO`；`nwisa_biq_*` 宽度 `[3:0]`；新增 9 组编译期互斥 guard 行。
- `core/generator/vendor_surgery.py`：`nwisa.is_dp.regs` 增加 3 个过程赋值输出 `reg` 重声明。
- `core/rtl/p3d_iu_anchors.spec`：仅新增 `BJU_DECLS_IO` site（10 行，其余未动）。
- `core/rtl/p3d_iu_staged/ct_iu_bju.blocks.vh`：仅新增 `@BLOCK BJU_DECLS_IO`（35 声明，宽度来自 spec 冻结 `leaf_ports`）。
- 重新生成（`--emit` 后覆盖目标，无手改）：`ct_core.v`、`ct_iu_bju.v`、`ct_idu_is_dp.v`。
- 未改：P3-B/P3-D RTL/TB/golden、P3-B staged `ct_ifu_top.v`（仍与生成物仅差 36 行 marker 注释）、契约、`ci/nwisa/**` 验收 harness。

### 9.3 验证命令与退出码（实测）

| 命令 | 退出码 | 结果摘要 |
|---|---:|---|
| `python3 core/generator/nwisa_surgery.py --check` | 0 | 12 文件 byte-identical（`ct_iu_bju.v` 现 4 sites、`ct_core.v` 12 sites） |
| `python3 core/generator/vendor_surgery.py --check --queue all` | 0 | 18 文件 byte-identical（`ct_idu_is_dp.v` 48 sites） |
| `python3 core/tb/p3b_ifu_surgery.py --check` | 0 | `operations=18 default_tokens=21230 staged_sha256=984c00b8…299757` |
| `bash core/tb/run_p3b_splice.sh` | 0 | overall exit=0（P3-B 未被扰动） |
| `bash core/tb/run_nwisa_p3d.sh` | 0 | `NWDEC_P3D_IU_ANCHORS sites=8 anchors_once=8 blocks=8 no_edit=4 default_neutral=1 errors=0`；overall exit=0 |
| `bash core/tb/run_p3c.sh` | 0 | P3-C 全部 FINAL 行 `errors=0`/`PASS`；`NWDEC_D4_GATE FINAL errors=0 failures=none` |
| `python3 ci/nwisa/p3_nwisa_block_audit.py` | 0 | `NWDEC_P3_NWISA_SURGERY check=1 audit_errors=0` |
| `python3 ci/nwisa/gen_checks.py` | 0 | 全部生成器/自检 `rc=0` |
| `python3 ci/nwisa/mutual_exclusion_check.py` | 0 | `NWDEC_P3_MUTEX matrix_combines=0 code_guard=1 errors=0` |
| `bash ci/nwisa/token_identity_nwisa.sh` | 0 | 6 legacy 配置 × 14 个被改 vendor 文件全部 `ok=1`（详见 §9.5） |
| `bash ci/nwisa/build_matrix_nwisa.sh /tmp/opencode/bm.log` | 0 | `NWDEC_P3_BUILD_MATRIX FINAL checks=22 passed=22 failed=0`；8 个 chip 配置（含 `NWISA_C910`）与 14 个 NWISA standalone lint 全 `rc=0`（日志 22/22 `NWDEC_P3_BUILD ... rc=0`） |

| `iverilog -g2001 -DNO_DUMP -DNWISA_FRONTEND -DUISA_NWISA_PROFILE -Icore/generated -Icore/rtl -I<gen_rtl headers> -s ct_core <全部 vendor .v + core/rtl/ct_nwisa_*.v>` | 0 | 全芯片 Icarus 编译通过（0 errors/warnings，日志 0 行；含 `cpu_cfig.h`/`sysmap.h`） |

### 9.4 互斥 guard 正/负测试证据

- 负向（合法 NWISA 定义，`NWISA_FRONTEND + UISA_NWISA_PROFILE`，不含禁用 define）：
  - `verilator -E +define+NWISA_FRONTEND +define+UISA_NWISA_PROFILE ct_core.v` rc=0，无 mutex 报错；
  - `iverilog -g2001 -DNWISA_FRONTEND -DUISA_NWISA_PROFILE ct_core.v` 无 mutex/syntax 报错（仅全芯片未给模块的常规缺失）。
- 正向（非法组合 `NWISA_FRONTEND + UISA_SHADOW`）：
  - `verilator -E +define+NWISA_FRONTEND +define+UISA_SHADOW +define+UISA_NWISA_PROFILE ct_core.v` rc=1：
    `%Error: ct_core.v:5492:8: "NWISA_FRONTEND is mutually exclusive with UISA_SHADOW"`（随后列出 `nwisa_mutex_violation__NWISA_FRONTEND_with_UISA_SHADOW illegal();`）；
  - `iverilog -g2001 -DNWISA_FRONTEND -DUISA_SHADOW -DUISA_NWISA_PROFILE ... -s ct_core ct_core.v` rc=2：
    `ct_core.v:5492: syntax error`（`error 行直接拒绝非法组合；Verilog-2001 哨兵实例化在忽略 `error 的工具上仍会以未知模块报错）。

### 9.5 默认中性重证（normalized `verilator -E`）

- 方法：`ci/nwisa/token_identity_nwisa.sh`（P3-E 固化脚本），基线
  `1c53293`（`pass3-contract-frozen`），对 `git diff` 列出的全部
  **14 个被 P3 触碰的 vendor 文件**，在 6 个 legacy 配置
  （`none` / `SHADOW` / `SHADOW_P2` / `SHADOW_P2_P2B` /
  `SHADOW_P2_P2B_P2C` / `SHADOW_P2_P2B_P2C_P2D`）逐文件预处理后比较
  去注释 token 流。
- 计数：**14 文件 × 6 配置 = 84 次比较，全部一致；6/6
  `NWDEC_P3_TOKEN_IDENTITY cfg=… ok=1`，脚本 rc=0**。本次修复新增的
  `ct_iu_bju` decls / `ct_idu_is_dp` reg / `ct_core` 宽度与 mutex guard
  全部位于 `ifdef NWISA_FRONTEND` 分支内，默认/legacy token 不变。

### 9.6 残余事项

- 修复后 `NWDEC_P3_BUILD_MATRIX` 全 22/22 通过（见 §9.3）；
  `ct_core` 全芯片编译缺陷全部关闭。§8.3 中登记的非编译类边界
  （Pass4/5/7 tie-off、pred_hint_en=0、D4→IDU legacy 写使能 bridge gap）
  不变，仍按 §8.3/§8.5 交接后续 lane。
- `BJU_DECLS_IO` 为对 P3-D 源真相文件的最小一致性补充（P3-E 已登记
  该 Compile 缺陷源自 P3-D spec 遗漏）；后续如需再次转录 spec，anchor
  `// &Ports; @32` 对 pristine vendor exact-once。
