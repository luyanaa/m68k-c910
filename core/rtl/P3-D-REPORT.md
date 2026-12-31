# Pass 3 Lane P3-D 报告：NWISA pcfifo / BJU 臂 / vendor IU anchors

> 日期：2026-12-31  
> 契约：`core/rtl/P3-CONTRACT.md` **v1.1 FROZEN**（commit `1c53293`，
> tag `pass3-contract-frozen`）§2 / §4 / §6 / §7 / §11 / §12.1 / §13  
> 上游侦察：`doc/arch/recon/pass3-recon.md`；过程注记：`core/rtl/P3-A-NOTES.md`  
> 本 lane：P3-D（pcfifo / BJU NWISA arm / vendor IU）  
> 无 commit；未修改任何 vendored 文件、契约文档、冻结 golden、P3-B/P3-C/P3-E
> 写域文件。

---

## 0. 结论摘要

| 交付项 | 状态 | 证据 |
|---|---|---|
| 1. `core/rtl/ct_nwisa_bju_pcfifo.v` | ✅ | 冻结 §6.3 端口/参数精确实现；PCF_DEPTH=32 / PCF_ID_W=5 / PC_W=40..64；2 create/拍、3 pop/拍、BJU+special 读、完成回写、flush、低位优先 free-list；pop 记录 135 bit 无截断 |
| 2. `core/rtl/ct_nwisa_bju_arm.v` + `ct_nwisa_bju_tgt_pred.v` | ✅ | §7.2 byte 域目标公式（direct sext32 全宽加 / indirect+ret 64-bit 不截断 / fallthrough=pc+len / call link=pc+len）；对齐/range/canon token + raw 全套导出；provisional `exc_class_fetch`；可替换谓词模块；CF 元数据 + `cmplt_*` |
| 3. Vendor IU integration specs | ✅（spec/staged，待 P3-C 生成） | `core/rtl/p3d_iu_anchors.spec`（JSON）+ `core/rtl/p3d_iu_staged/*.blocks.vh` + README；7 个 anchor exact-once、7 个 block 完整、4 个 no-edit 文件；未手改 vendor |
| 4. Unit TBs | ✅ | pcfifo TB + golden；BJU 目标数学 TB + golden；fault token TB + golden（含两种谓词模式）；BIQ-view-consumption 集成 TB（pcfifo+arm 行为 BIQ driver） |
| 5. Verification | ✅ | Verilator lint `-Wall` PC_W=40/64 全 0 warning；所有 TB 零 mismatch/零 errors；staging default-neutral 检查通过 |
| 6. 本报告 | ✅ | `core/rtl/P3-D-REPORT.md` |

关键结果行（实测，未编造）：

```
NWDEC_P3_PCFIFO FINAL depth=32 creates=2494 pops=1850 reads=1262 max_occ=32 full_bp=373 flush_clears=30 create_gated=502 errors=0
NWDEC_P3_BJU FINAL cases=5142 direct=1778 indirect=1651 misalign=1855 range_canon=782 link=874 cmplt=2635 errors=0
NWDEC_P3_FAULT FINAL cases=2028 misalign=1065 range=496 canon=406 bare_rc=76 mmu_rc=80 modes=2 csr_writes=0 errors=0
NWDEC_P3D_BIQCONSUME FINAL vectors=7 fields=99 mismatches=0 errors=0
NWDEC_P3D_IU_ANCHORS sites=7 anchors_once=7 blocks=7 no_edit=4 default_neutral=1 errors=0
```

未声称 Pass 3 架构执行 / switch 完成；未伪造 `NWDEC_P3_GATE`；最终
FINAL 聚合由 P3-E 收口。

---

## 1. 新增/修改交付物

| 文件 | 说明 |
|---|---|
| `core/rtl/ct_nwisa_bju_pcfifo.v` | 新 NWISA pcfifo（冻结 §6 端口表、entry/pop 位段在文件头冻结） |
| `core/rtl/ct_nwisa_bju_arm.v` | 新 NWISA BJU 组合 datapath（目标数学 + raw/token + CF 元数据 + link + completion hook） |
| `core/rtl/ct_nwisa_bju_tgt_pred.v` | 可整体替换的 range/canon 谓词（`CANON_MODE=0` provisional / `1` strict-sign 演示） |
| `core/rtl/p3d_iu_anchors.spec` | 机器可读 JSON：vendor IU anchor/site、动作、块引用、no-edit 文件、叶端口清单、generator 兼容说明、契约 gap 登记 |
| `core/rtl/p3d_iu_staged/README.md` | staged 目录说明（**PENDING P3-C GENERATION**） |
| `core/rtl/p3d_iu_staged/ct_iu_bju.blocks.vh` | `ct_iu_bju.v` 参考块：decls/legacy ifndef wrap/pcfifo 替换/arm/EX1-EX2/端口表 |
| `core/rtl/p3d_iu_staged/ct_iu_top.blocks.vh` | `ct_iu_top.v` 参考块：叶端口列表/声明/`x_ct_iu_bju` 连接 |
| `core/tb/nwisa_p3d_golden.py` | Python golden：pcfifo + BJU arm/fault token（独立公式，完整位段/打包/算术） |
| `core/tb/tb_p3d_pcfifo.v` + `nwisa_p3d_pcfifo_check.py` | pcfifo 事件驱动 TB + directed/seeded-random golden 生成/逐字段比对 |
| `core/tb/tb_p3d_bju_arm.v` + `nwisa_p3d_bju_check.py` | BJU target math TB + directed/seeded-random golden |
| `core/tb/tb_p3d_fault_token.v` + `nwisa_p3d_fault_check.py` | fault token / MMU-on vs bare / 谓词模式替换 TB + 无 CSR 端口结构检查 |
| `core/tb/tb_p3d_biq_consume.v` | BIQ-view-consumption 集成 TB（行为 BIQ driver + pcfifo+arm 闭环） |
| `core/tb/nwisa_p3d_anchor_check.py` | anchor exact-once / block 标记 / no-edit / default-neutral staging 检查 |
| `core/tb/run_nwisa_p3d.sh` | 本 lane 统一验证脚本（lint + compile + sim + golden/check） |

未改：`C910_RTL_FACTORY/**`、`core/generator/**`、`ci/**`、契约文档、
`ct_nwisa_uop_*` / `ct_nwisa_ifu_*` / `ct_nwisa_biq_view.v` / MMT/ROB/
sideband 等 P3-C 文件、P3-B 文件、冻结 golden。

---

## 2. 实现要点

### 2.1 NWISA pcfifo（`ct_nwisa_bju_pcfifo.v`）

- **参数**：`PC_W=40`（40..64 编译通过）、`PCF_DEPTH=32`、`PCF_ID_W=5`、
  `CHK_IDX_W=25`。
- **静态 record** `PCF_REC_W=PC_W+51`（v1 91 bit，LSB-first）：
  `bundle_pc`、`bundle_len[6:0]`、`cf_kind[3:0]`、`guard_vld`、
  `guard_pred[4:0]`、`bht_pred`、`chk_idx[24:0]`、`macro_ref[7:0]`。
  `create_data` 端口 i 在 `[i*(PC_W+51) +: (PC_W+51)]`；BJU/special 读返回
  同一静态 record。
- **pop record** `NWISA_PCF_POP_W=2*PC_W+55`（v1 135 bit），位段在文件头冻结：
  `[2W+54]=rec_flush, [2W+53]=rec_cmplt, [2W+52]=rec_vld,
  [2W+51:W+52]=next_pc, [W+51]=taken, [W+50:51]=bundle_pc,
  [50:44]=bundle_len, [43:40]=cf_kind, [39]=guard_vld, [38:34]=guard_pred,
  [33]=bht_pred, [32:8]=chk_idx, [7:0]=macro_ref`（按 §6.2 字面拼接顺序
  MSB-first；无任何字段截断/丢弃）。
- **create**：2/拍；`create_vld[i] && create_ready[i]` 成交；free-list 低位
  idx 优先；同拍 pop 先释放容量再分配（I-18）。`create_ready[0]` = 有 ≥1
  容量；`create_ready[1]` = 若 port0 同拍请求需 ≥2 容量，否则 ≥1；容量 0
  时双 0（反压、不丢不重）。`create_idx_vld` 指示成交端口，未成交端口
  `create_idx` 输出 0。
- **pop**：3/拍；仅当 idx 有效且非 flush 且非重复（低 slot 优先）才成交；
  `pop_pop_vld` 表示成交；无效/已释放/重复 idx 返回确定性 0；成交后释放
  条目。pop record 在释放前按 pre-edge 状态生成（读优先）。
- **BJU/special 读**：组合读 1/拍 + special 1/拍（保留 legacy 结构语义），
  不分配/不释放；有效时返回静态 record + `cmplt`；读与 pop 同 idx 同拍返回
  pop 前数据。
- **完成回写**：`cmplt_vld && cmplt_idx` 写 `next_pc/taken` 并置
  `cmplt=1`；对无效 idx 忽略。沿更新优先级 `flush > create > pop > cmplt`。
- **flush**：组合门控 `create_ready=0`、`pop_pop_vld=0`；时钟沿原子清
  `vld/cmplt/flush` 全部标志，下一拍 32 槽全可用。flush 同拍 `pop_data` 对
  请求的有效条目仍给出 pre-flush 记录并置 `rec_flush=1`（已发 pop 可见性）。
- **full**：`&vld_vec`（实际占满 32 条）；`mon_bundle_pc` 为最近一次有效
  BJU 读的 `bundle_pc` 寄存，`mon_cmplt_guard_pred_vld` 为最近一次有效
  completion 条目的 `guard_vld` 寄存（debug/assertion 观测）。

### 2.2 NWISA BJU 臂（`ct_nwisa_bju_arm.v` + `ct_nwisa_bju_tgt_pred.v`）

- **输入**：81-bit BIQ view（§7.1）、`pcf_rec`（§6.2 静态 record）、
  `src0_value[63:0]`（全 64-bit，不截断）、`mmu_en`、
  `guard_taken_i`（Pass 3 stub，可常量/TB override）、`trap_present_i`、
  `valid_i`、`pcfifo_id_i[4:0]`。
- **目标公式（byte 域，无 halfword 运算）**：
  - direct（cf_kind∈{JMP,CALL} 且 BIQ src0_vld=0）：
    `target = bundle_pc + sext32(imm[31:0])`（PC_W 位全宽 byte 加，
    `direct_sum_pw1[PC_W]` 作为 carry/borrow → `tgt_range_viol`）；
    `tgt_raw = zero_ext_64(bundle_pc) + sext32_64(imm)`。
  - indirect/ret（INDIRECT_BR/RET；JMP/CALL 且 src0_vld=1 作 fallback）：
    `target = src0_value[PC_W-1:0]`，`tgt_raw=src0_value[63:0]`；
    `range_viol = |src0[63:PC_W]`；`canon_viol` 由可替换谓词判定。
  - untaken/fallthrough/无 CF：`next_pc = bundle_pc + bundle_len`（byte 加，
    模 `2^PC_W` 回绕）。
  - taken = cf_kind∈{JMP,CALL,INDIRECT_BR,RET} ? guard_taken_i : 0；
    `next_bundle_pc = taken ? branch_target : fallthrough_pc`。
  - call link：`link_vld=(cf_kind==CALL)`，`link_value=bundle_pc+bundle_len`，
    `link_dst=BIQ dst（vld=1）否则常量 r31 INT 描述符 11'h5F0`，
    `link_we=link_vld & guard_taken_i`（Pass 5 `&= guard_true`）。
- **raw/token 导出**：`tgt_raw[63:0]`、`tgt_impl_width[7:0]`、`tgt_hi[63:0]`
  （高位在 `[63:PC_W]`、低位补 0，保证 PC_W=64 可编译）、`tgt_ok`、
  `tgt_misaligned`、`tgt_range_viol`、`tgt_canon_viol`、`mmu_en_o`、
  `exc_class_fetch[5:0]`。
  provisional 分类：`misaligned→3`；`range|canon→mmu_en?2:1`；否则 0；
  优先级 misalign 高于 range/canon。
- **可替换谓词**：`ct_nwisa_bju_tgt_pred #(.CANON_MODE(0|1))`；
  `0`=v1 provisional（高段全 0 零扩展合法；或高全 1 且 target 顶位=1 符号扩展
  合法）；`1`=strict-sign 备选（高段全等于 target 顶位）。fault token TB 同时
  实例化两种模式验证参数可替换；Pass 7 只替换该模块/表，臂接口不变。
- **CF 元数据与旁路**：导出 §7.2 全部字段 + guard/bht/chk/macro_ref/
  isa_meta_ref/biq_src0_desc 辅助观测 + `mon_view_consistent`（环境相等断言
  的硬件汇总：len/cf/gvld/gpred/pred_hint[0]==bht/pred_hint[1]==0/ref）。
  `cmplt_vld/idx/next_pc/taken` 供 pcfifo 完成回写。
- **Pass 3 边界**：不读谓词、不写 GPR/CSR/mtval、不做 guard 假门控、不做架构
  分支执行；`link_we` 仅预留。
- **时序注记**：40-bit 全宽加 + 判定在单组合阶段（EX1）；流水化/寄存由集成
  （EX1 捕获、EX2 完成）承担，合同 §7.2 允许且不改语义；本 lane 未做综合
  timing 数字。

---

## 3. Vendor IU integration spec / staged 方案

### 3.1 坐标与生成器协调

- P3-D 执行期间 **`core/generator/nwisa_surgery.py`（P3-C）出现**：其文件表已
  预留空槽 `"ct_iu_top.v": []`、`"ct_iu_bju.v": []`，并基于
  `vendor_surgery.Site`（actions `before`/`after`/`replace`）+ `wrap_nwisa()`
  自动包 `` `ifdef NWISA_FRONTEND `` / DO-NOT-EDIT markers。
- 本 lane 因此交付：
  - `core/rtl/p3d_iu_anchors.spec`：JSON，含动作 `insert_before` /
    `insert_after` / `insert_between`（后者等价于对 `[lastport, ");"]`
    两行 anchor 的 replace 并保留两行）、anchor 行、block 引用、no-edit 文件、
    叶端口清单、`_generator_compat` 与 `_contract_gaps`；
  - staged block 文件含独立参考用 `ifdef` guard 行；**P3-C 转录时应剥离参考
    guard 行交给 `wrap_nwisa()`，或增加 stage 包装**；
  - P3-C 拥有 generator；P3-D 未编辑 `nwisa_surgery.py`、未手改 vendor。
- 已用 `nwisa_p3d_anchor_check.py` 验证 7 个 anchor 在 pristine vendor 文件中
  **exact-once** 匹配（按 rstrip 对比，多行 anchor 连续）、7 个 block 标记
  存在、4 个 no-edit 文件存在、staged 块所有内容行均在
  `ifdef NWISA_FRONTEND` 内、当前 vendor IU 文件无任何 NWISA token →
  `default_neutral=1`。

### 3.2 块概览

- `ct_iu_bju.v`：
  - `BJU_PRE_INSTANCE`：`insert_before`
    `// &Instance("ct_iu_bju_pcfifo", "x_ct_iu_bju_pcfifo"); @40`
    — ifdef 声明新 reg/wire，并 `ifndef NWISA_FRONTEND` 包住 legacy pcfifo
    实例；
  - `BJU_POST_INSTANCE`：`insert_after` legacy pcfifo 实例结束（含
    `.rtu_yy_xx_flush` + `);` 6 行 anchor）——`endif` 关闭 ifndef，ifdef 内
    实例化 `ct_nwisa_bju_pcfifo #(...) x_nwisa_pcfifo`、`ct_nwisa_bju_arm
    x_nwisa_bju_arm`、EX1 捕获（BIQ view/pcf record/pcfifo_id/pcfifo_vld）、
    EX2 completion 寄存与回写、legacy 输出 tie-off/legacy read wire 赋值；
  - `BJU_PORT_LIST`：`insert_between` (`rtu_yy_xx_flush`, `);`) 插入按逗号
    前缀的 ifdef 叶端口列表。
- `ct_iu_top.v`：
  - `TOP_PORT_LIST`：`insert_between` (`vfpu_iu_ex2_pipe7_mfvr_preg`, `);`)；
  - `TOP_DECLS_IO`：`insert_after` 最后 `input ... vfpu_iu_ex2_pipe7_mfvr_preg;`
    插入 input/output 声明；
  - `TOP_DECLS_WIRE`：`insert_after` 对应 wire 声明；
  - `TOP_BJU_CONNECTIONS`：`insert_after` bju 实例最后两行连接
    （`.rtu_iu_rob_read_pcfifo_gateclk_vld` + `.rtu_yy_xx_flush`）插入按逗号
    前缀的 35 个叶端口连接。
- **无编辑**：`ct_iu_special.v`（v1 40-bit 接口无需改；legacy split_short
  link 路径在 NWISA 不使用，link 元数据由 arm 计算，Pass5 再落物理写回）、
  `ct_iu_bju_pcfifo.v` / `ct_iu_bju_pcfifo_entry.v` /
  `ct_iu_bju_pcfifo_read_entry.v`（保留默认 legacy 路径；NWISA 新模块替换
  `ct_iu_bju` 内实例）。

### 3.3 集成行为（staged 块语义）

- `x_nwisa_pcfifo`：`clk=forever_cpuclk`、`cpurst_b`、`flush=nwisa_flush`；
  create 接叶端口；BJU read：`bju_rd_en = nwisa_bju_pcfifo_vld &
  idu_iu_rf_bju_gateclk_sel`、`bju_rd_idx=nwisa_bju_pcfifo_id`；special read：
  `special_rd_en=1'b1`、`special_rd_idx=idu_iu_rf_pipe0_pid`（等价 legacy
  pipe0 pid 特殊读）；pop 接叶端口；completion `.cmplt_vld(ex2_pipe2_inst_vld
  & nwisa_ex2_pcf_vld)` 等；`full` 驱动叶输出与 legacy `bju_top_pcfifo_full`/
  `iu_ifu_pcfifo_full`。
- legacy 遗留输出 tie-off：`iu_rtu_pcfifo_pop{0,1,2}_data=48'b0`、
  `iu_idu_pcfifo_dis_inst{0..3}_pid=5'b0`、`bju_special_pc` 来自新 special
  read 低 40 位、`pcfifo_bju_pc/bht/chk/jmp_mispred` 来自新静态读 record
  （保持 legacy 内部逻辑不悬空；NWISA 权威路径为 `nwisa_cf_*`/宽 pop）。
- EX1 捕获（`ex1_inst_clk`, `idu_iu_rf_bju_gateclk_sel`）：`nwisa_ex1_pcf_rec
  <= nwisa_bju_rd_data; nwisa_ex1_biq_view <= nwisa_biq_view;
  nwisa_ex1_pcfifo_id <= nwisa_bju_pcfifo_id; nwisa_ex1_pcf_vld <=
  nwisa_bju_pcfifo_vld;`。
- arm：`valid_i = ex1_pipe2_inst_vld & nwisa_ex1_pcf_vld`；
  `src0_value=ex1_pipe2_src0`（legacy EX1 已寄存的 64-bit RF 值）；
  `guard_taken_i=1'b1`（Pass 3 stub，Pass 5 seam）；`trap_present_i=
  nwisa_bju_trap_present`；`pcfifo_id_i=nwisa_ex1_pcfifo_id`。
- EX2 completion 寄存（`ex2_inst_clk`, `ex1_pipe2_inst_vld`）：
  `nwisa_ex2_cmplt_next_pc/taken/pcfifo_id/pcf_vld` 来自 arm
  `cmplt_next_pc/taken/idx` 与 `nwisa_ex1_pcf_vld`；随后回写 pcfifo。
- CF 元数据 `nwisa_cf_*` 为 EX1 arm 组合输出 + `nwisa_cf_valid =
  ex1_pipe2_inst_vld & nwisa_ex1_pcf_vld`；P3-C 可在 ct_core/IFU redirect/
  ROB 侧寄存消费。

---

## 4. 叶端口 handoff 清单（P3-C `ct_iu_top` / `ct_core` 接线）

以下端口位于 `ct_iu_top` / `ct_iu_bju` 边界（同 `p3d_iu_anchors.spec`
`leaf_ports`；v1 PC_W=40 位宽写死，未来 PC_W>40 需契约升版参数化）。

### 4.1 输入（ct_core/IDU/RTU → `ct_iu_top` → `ct_iu_bju`）

| 端口 | 宽 | 来源 / 说明 |
|---|---:|---|
| `nwisa_flush` | 1 | P3-C canonical NWISA flush/cancel（原子清 pcfifo 条目/free-list；flush 拍 gate create/pop） |
| `nwisa_pcf_create_vld` | 2 | D4 egress / 宏形成 create 请求（首 µop 发射前；≤2/拍；受 create_ready 反压） |
| `nwisa_pcf_create_data` | 182 | 2×91 bit 静态 record，port i 在 `[i*91 +: 91]`（§6.2 LSB-first） |
| `nwisa_bju_pcfifo_id` | 5 | IDU RF pipe2 NWISA sideband `pcfifo_id`（BJU pcfifo 读索引/cmplt_idx） |
| `nwisa_bju_pcfifo_vld` | 1 | IDU sideband `pcfifo_vld`（本 macro 有 CF/pcfifo 条目） |
| `nwisa_biq_view` | 81 | IDU NWISA BIQ 视图（§7.1；与 P3-C `ct_nwisa_biq_view` 位段一致，bundle_len `[80:74]`） |
| `nwisa_bju_trap_present` | 1 | MMT/macro_t `trap_present`（未接线时可合法 tie 0 做元数据 smoke） |
| `nwisa_pcf_pop_vld` | 3 | RTU/ROB retire 槽 pop 有效（3 槽） |
| `nwisa_pcf_pop_idx` | 15 | 3×5 bit packed `pcfifo_id[4:0]`（slot k 在 `[k*5 +: 5]`） |

### 4.2 输出（`ct_iu_bju` → `ct_iu_top` → ct_core/IDU/RTU/IFU）

| 端口 | 宽 | 去向 / 说明 |
|---|---:|---|
| `nwisa_pcf_create_ready` | 2 | egress create 反压门控 |
| `nwisa_pcf_create_idx` | 10 | 2×5 bit 分配 idx（成交端口；== sideband `pcfifo_id` 相等断言） |
| `nwisa_pcf_create_idx_vld` | 2 | 各端口分配 idx 有效 |
| `nwisa_pcf_pop_pop_vld` | 3 | 各 retire 槽 pop 成交有效 |
| `nwisa_pcf_pop_data` | 405 | 3×135 bit 宽 pop record（§6.2 位段，含 rec_vld/cmplt/flush、next_pc/taken 与全部静态字段） |
| `nwisa_pcf_full` | 1 | pcfifo 满（实际占用 32/32；egress 反压） |
| `nwisa_cf_valid` | 1 | EX1 CF 元数据有效（`ex1_pipe2_inst_vld & pcf_vld`） |
| `nwisa_cf_bundle_pc` | 40 | §7.2 CF 元数据 |
| `nwisa_cf_bundle_len` | 7 | §7.2 |
| `nwisa_cf_next_bundle_pc` | 40 | taken 目标或 pc+len（redirect/ROB next PC 源） |
| `nwisa_cf_taken` | 1 | §7.2 taken |
| `nwisa_cf_kind` | 4 | CF_KIND |
| `nwisa_cf_trap_present` | 1 | trap 元数据（来自 `nwisa_bju_trap_present` 透传） |
| `nwisa_cf_link_vld` | 1 | `cf_kind==CALL` |
| `nwisa_cf_link_dst` | 11 | r31 INT 描述符（BIQ dst vld=1 优先，否则常量 0x5F0） |
| `nwisa_cf_link_value` | 40 | `bundle_pc + bundle_len` |
| `nwisa_cf_link_we` | 1 | Pass 3 预留 `link_vld & guard_taken_i`（集成 tie 1） |
| `nwisa_cf_tgt_raw` | 64 | direct sext 全宽结果 / indirect src0[63:0] / no-CF zero-ext fallthrough |
| `nwisa_cf_tgt_impl_width` | 8 | `PC_W`（v1 40） |
| `nwisa_cf_tgt_hi` | 64 | 高位 `[63:PC_W]` 原地、低位补 0（PC_W=64 可编译为 0） |
| `nwisa_cf_tgt_ok` | 1 | `~(misaligned|range|canon)` |
| `nwisa_cf_tgt_misaligned` | 1 | target low2 != 0 |
| `nwisa_cf_tgt_range_viol` | 1 | direct 进位/借位；indirect 高段非零 |
| `nwisa_cf_tgt_canon_viol` | 1 | indirect 非规范扩展（可替换谓词） |
| `nwisa_cf_mmu_en` | 1 | mmu_en 透传 |
| `nwisa_cf_exc_class_fetch` | 6 | provisional: misalign→3；range/canon→bare 1 / MMU 2；否则 0 |

### 4.3 P3-C / 跨 lane 对接注意

- `nwisa_pcf_create_idx`/`idx_vld` 在宏形成/egress 产生后必须写入 ID→IR
  sideband `pcfifo_id[4:0]`（固定 5-bit），并断言 `pcfifo_id == create_idx`；
  IS/ROB 不得事后改写；非 CF 宏不请求 create（零条目）。
- `nwisa_pcf_create_ready` 必须门控 CF 宏 egress 包构建/发射（同拍最多接受
  2 create，其余留队列/拆包，不丢不重）。
- BJU read 使用 IDU RF pipe2 的 `nwisa_bju_pcfifo_id/vld`；`src0_value` 复用
  vendor 既有 `idu_iu_rf_pipe2_src0[63:0]`（EX1 寄存 `ex1_pipe2_src0`）。
- ROB/RTU 侧需按退役槽提供 `nwisa_pcf_pop_vld/pop_idx` 并消费 405-bit
  `nwisa_pcf_pop_data`；旧 48-bit `iu_rtu_pcfifo_pop*_data` 在 NWISA 构建
  tie 0（不再权威）。
- P3-B redirect/IFU 可从 `nwisa_cf_next_bundle_pc`（taken 解析结果）与
  `nwisa_cf_*` token 取源；trap/fault 返回点由 P3-C ROB 侧按 §3.4 公式派生。
- `nwisa_flush` 建议由 P3-C `ct_core` 以 canonical NWISA flush 源统一驱动。

---

## 5. Golden 模型方法与 TB

### 5.1 Golden 模型（`core/tb/nwisa_p3d_golden.py`）

- 全部公式用 Python 精确整数独立实现，不读 RTL 常量/不调用 RTL；包括：
  - pcfifo 位段打包/解包（静态 record LSB-first、pop record 字面拼接
    MSB-first 布局）、free-list 低位分配、pop-first 容量规则、duplicate/
    invalid 处理、read-before-pop/create、cmplt 优先级、flush 原子清、
    monitor 寄存；
  - BJU arm byte 域 target（direct sext32 全宽加 + 进位检测、indirect 64-bit、
    fallthrough/wrap、link、taken/next、misalign/range/canon、bare/MMU
    `exc_class_fetch`、两种 canon 模式、全部 CF 元数据/cplt 字段）。
- 与 RTL 观测逐字段比对（非仅 PASS/FAIL）；TB 在 `negedge` 驱动事件、在
  active `posedge`（NBA 前）采样全部组合输出/组合读口，日志每周期一行；
  Python 生成同周期期望逐字段比较并计数 mismatch。

### 5.2 TB 覆盖

- **pcfifo TB**（定向 + 3000 拍 seeded random）：
  - 32 满反压（held create 不丢）、满→pop→create 同拍、port1-only + pop、
    port0/port1 双 create 同时、低频/重复/无效 pop、valid/invalid BJU/
    special 读、读+pop 同 idx、cmplt 回写（含完成记录 pop）、flush 同拍
    create+pop gate + `rec_flush` 可见性 + 清后复用、连续 flush、宽 135 bit
    pop 全字段比较、monitor、full；随机阶段 producer 在 ready=0 时保持
    vld/data（backpressure no-drop）。
  - directed+random 实际计数见 §0 FINAL 行。
- **BJU target math TB**（5142 vectors：directed + 5000 seeded random）：
  direct ±2GB 边界 `imm=0x7fffffff/0x80000000/0xffffffff/...`、pc 上下界
  溢出/回绕、sext、全宽 byte 加不丢 bit0/bit1；indirect/ret 全 64-bit
  目标（>40-bit/高段模式/canonical/非规范/回绕/link）；SEQ/TRAP
  fallthrough/wrap；call `link_value=pc+len`、`link_dst` BIQ/常量 r31；
  `link_we` guard stub override；misalign low2 0..3；range/canon；bare/MMU
  exc class；双方 tokens；bulk CF 元数字段/完成回写；view 一致性包含
  故意 mismatch directed。
- **fault token TB**（2028 vectors，双 arm 实例模式 0/1）：
  direct 所有边界 × pc 边界 × bare/MMU；indirect/ret 高段 pattern（全 0/
  全 1/混合/单 bit/顶位）× low2 × bare/MMU；SEQ/TRAP 零 token；随机 token
  向量；`CANON_MODE=0` vs `1` 双模式逐字段比较（包含两模式差异向量）；
  结构检查 arm 无 CSR/mtval/epc/cause 输出端口（`csr_writes=0`），确认
  Pass 3 不写 CSR。
- **BIQ-view-consumption 集成 TB**（7 vectors，99 字段检查）：
  - 行为 BIQ-view driver（`make_biq`）按冻结 §7.1 位段装配 81-bit；
  - pcfifo create（宏元数据静态 record）→ `create_idx` == `pcfifo_id`
    → BJU read（`bju_rd_data` 静态 record 精确）→ arm 消费 BIQ view +
    pcf record + src0（经 `mon_view_consistent` 断言 len/cf/guard/ref/
    pred_hint 一致）→ arm 输出 CF 元数据/token/link → EX2 `cmplt_*`
    直连 pcfifo 完成回写 → pop 返回 rec_cmplt=1/next_pc/taken 与全部静态
    字段（无截断）；覆盖 direct JMP、direct CALL（wrap、r31 link）、
    INDIRECT_BR、misaligned RET（exc=3）、非 CF SEQ 零条目、flush 清后
    低位 idx 复用、双 create 端口同拍。

---

## 6. 验证命令与退出码

### 6.1 本 lane 统一入口（实际执行）

```bash
TMPDIR=/home/yanlu/gentmp/tmp core/tb/run_nwisa_p3d.sh /tmp/opencode/p3d
# overall exit=0
```

脚本内部逐项退出码（实测）：

| 步骤 | 命令 | rc |
|---|---|---:|
| 1 lint | `verilator --lint-only -Wall --top-module ct_nwisa_bju_pcfifo core/rtl/ct_nwisa_bju_pcfifo.v` | 0（零 warning） |
| 1 lint PC64 | `verilator --lint-only -Wall -GPC_W=64 --top-module ct_nwisa_bju_pcfifo core/rtl/ct_nwisa_bju_pcfifo.v` | 0 |
| 1 lint | `verilator --lint-only -Wall --top-module ct_nwisa_bju_arm core/rtl/ct_nwisa_bju_tgt_pred.v core/rtl/ct_nwisa_bju_arm.v` | 0（零 warning） |
| 1 lint PC64 | `verilator --lint-only -Wall -GPC_W=64 --top-module ct_nwisa_bju_arm core/rtl/ct_nwisa_bju_tgt_pred.v core/rtl/ct_nwisa_bju_arm.v` | 0 |
| 2 iverilog | `iverilog -g2001 -o /tmp/opencode/p3d/tb_p3d_pcfifo.vvp core/rtl/ct_nwisa_bju_pcfifo.v core/tb/tb_p3d_pcfifo.v` | 0 |
| 2 iverilog | `iverilog -g2001 ... tb_p3d_bju_arm.v` | 0 |
| 2 iverilog | `iverilog -g2001 ... tb_p3d_fault_token.v` | 0 |
| 2 iverilog | `iverilog -g2001 ... tb_p3d_biq_consume.v` | 0 |
| 3 pcfifo | `python3 core/tb/nwisa_p3d_pcfifo_check.py --vvp .../tb_p3d_pcfifo.vvp --workdir /tmp/opencode/p3d`（内部 `vvp +EV/+OBS`） | 0 |
| 4 BJU | `python3 core/tb/nwisa_p3d_bju_check.py --vvp .../tb_p3d_bju_arm.vvp --workdir /tmp/opencode/p3d` | 0 |
| 5 fault | `python3 core/tb/nwisa_p3d_fault_check.py --vvp .../tb_p3d_fault_token.vvp --workdir /tmp/opencode/p3d` | 0 |
| 6 BIQ 集成 | `vvp /tmp/opencode/p3d/tb_p3d_biq_consume.vvp` + `NWDEC_P3D_BIQCONSUME ... errors=0` 检查 | 0 |
| 7 anchors | `python3 core/tb/nwisa_p3d_anchor_check.py` | 0 |

日志：`/tmp/opencode/p3d/{lint_*.log,iverilog_*.log,pcfifo_check.log,bju_check.log,fault_check.log,biq_consume.log,anchor_check.log}`。
典型 lint 输出为 Verilator report 行、无 warning/error。

### 6.2 未运行 / 跳过项（如实登记）

- **未运行** 完整 `ci/baseline` / `ci/floor` / `ci/shadow` / P2 矩阵 / D1–D4
  回归：本 lane 任务书验证只分配新模块 lint、lane TB、staging 中性检查；
  默认/legacy 全矩阵由 P3-C/P3-E 收口硬门执行（本 lane 无 vendor 编辑，
  未触碰共享文件）。
- **未运行** `core/generator/nwisa_surgery.py --check`：P3-C 尚未把本 lane
  spec 转录进 generator；当前 IU slots 为空且 vendor IU 文件 pristine；待
  P3-C 生成后由 P3-E 双 check 硬门运行。本 lane 的 anchor/block/default-
  neutral staging 检查已通过（`NWDEC_P3D_IU_ANCHORS ... default_neutral=1
  errors=0`）。
- **未做** 综合/时序面积量化；仅给出 BJU EX1 关键路径评估与流水化建议，
  pcfifo 为 32-entry 多口 mux + 组合读口（R5/R6 风险登记由 P3-E/Pass 后续
  实测）。
- PC_W 仅 lint 40/64 与仿真 40（v1 交付 40）；其他 40..64 未逐一仿真。

---

## 7. 契约 gap / 实现偏差登记（显式）

1. **§7.1 BIQ 位段印刷 gap（严重笔误，已按唯一自洽读法实现）**：
   契约表 `bundle_len[80:73]` 与同表 `宽=7`、`NWISA_BIQ_W=81` 矛盾：
   `[80:73]` 为 8 bit 且 bit73 与 `pred_hint[1]`（`[73:72]`）重叠；
   自洽唯一读法为 `bundle_len=[80:74]`（7 bit），bit73=pred_hint[1]=0。
   **P3-C 实际 `core/rtl/ct_nwisa_biq_view.v` 也打包为 bundle_len 7 bit
   占 `[80:74]`、`1'b0` 在 bit73**，与本 lane arm `biq[80:74]` 完全一致。
   本 lane 未改契约；建议 P3-A 后续契约勘误/升版登记。
2. **§6.2 pop record 位段**：契约给出拼接顺序并声明“具体位段在实现文件头
   冻结”；本 lane 在 `ct_nwisa_bju_pcfifo.v` 头冻结为字面 MSB-first
   `{rec_flush,rec_cmplt,rec_vld,next_pc,taken,bundle_pc,bundle_len,cf_kind,
   guard_vld,guard_pred,bht_pred,chk_idx,macro_ref}`；静态 create/read record
   保持 §6.2 表 LSB-first（bundle_pc 最低、macro_ref 最高）。`NWISA_PCF_POP_W`
   精确 135 bit，无截断。
3. **pcfifo create_ready / full 语义**（§6.3 / I-18 实现自由，已在文件头与
   报告明示）：容量 = 当前空条目 + 同拍成交 pop 释放；`create_ready[0]` 仅需
   ≥1；`create_ready[1]` 在 port0 同拍请求时需 ≥2、否则 ≥1；`full` 仅反映
   当前实际占用（32/32），不组合吸收同拍 pop；flush 拍 `create_ready=0`、
   `pop_pop_vld=0`；pop_data 仍可见 pre-flush 记录并 `rec_flush=1`。
4. **pop / read / cmplt / create 同拍优先级**：沿更新
   `flush > create > pop > cmplt`；pop 与 create 复用同 idx 时 pop 返回旧记录、
   create 写入新条目；读与 pop 同 idx 同拍返回 pop 前数据；重复 pop idx 低
   slot 优先、后者按无效返回 0。无效/已释放 idx 返回确定性 0；硬件无额外
   计数端口（冻结端口表），计数由 TB/golden 断言统计。
5. **`guard_pred[4:0]` 与 idx≥32**：5-bit 字段无法表示 `idx>=32`；该违例为
   BIQ view/encoder 侧环境断言（P3-C `ct_nwisa_biq_view` 的 `guard_pred_oor`），
   pcfifo/arm 无法在 5-bit 字段内自检。
6. **BJU CF 元数据 `trap_present` 来源**：§6.2 pcfifo entry 不含
   `trap_present`，§7.2 CF 元数据含之；本 lane 在 arm 增加输入
   `trap_present_i`（叶端口 `nwisa_bju_trap_present`），由 P3-C 从
   MMT/macro_t 提供；未接线时 tie 0 为合法 Pass 3 元数据 smoke 值。
7. **`taken` / no-CF / TRAP**：`taken = guard_taken_i` 仅对
   JMP/CALL/INDIRECT_BR/RET；SEQ/TRAP 为 0；`tgt_misaligned` 对无 CF 路径在
   fallthrough `bundle_pc+bundle_len` 上计算（与 §2.2 “任意非 4B redirect/
   fetch PC → FETCH_MISALIGNED”一致）；`link_dst` 在非 CALL 时输出 0，CALL
   且 BIQ dst vld=1 用 BIQ dst，否则常量 r31 `{1,6'd31,4'd0}=11'h5F0`。
8. **token 优先级与 provisional 规则**：`exc_class_fetch` 优先级
   `TGT_MISALIGNED(3) > TGT_RANGE_CANON(bare 1/MMU 2) > 0`；direct
   `range_viol` = PC_W 位全宽加进位/借位（`PC_W+1` 位和 bit`PC_W`）；indirect
   `range_viol` = `|src0[63:PC_W]`；canon 谓词 `CANON_MODE=0` 为
   `hi_all_zero || (hi_all_one && target_top)`，`CANON_MODE=1` strict-sign
   `hi == sign(target_top)`；`tgt_ok = ~(misaligned|range_viol|canon_viol)`。
   最终 canonical 位级规则/cause/mtval/CSR 仍由 Pass 7 主笔 + P3-A 联签冻结，
   届时只替换 `ct_nwisa_bju_tgt_pred.v`，arm 端口/语义不变。
9. **`tgt_hi` 输出形状**：契约写 `tgt_hi[63:PC_W]`；为在 PC_W=64 时仍可编译，
   arm 输出固定 64-bit `tgt_hi`，高位在 `[63:PC_W]` 原地、低位 `[PC_W-1:0]`
   恒 0（PC_W=64 时全 0）；语义等价于契约切片。
10. **pcfifo 参数边界**：模块参数化 `PCF_DEPTH`/`PCF_ID_W`，但 v1 冻结
    32/5；未加 >32 支持（按契约须升版契约 + sideband id 加宽）。内部
    `CHK_IDX_W=25` 使用参数；PC_W=64 编译通过。
11. **`mon_*` 语义**：`mon_bundle_pc` 为最近一次有效 BJU 读的 `bundle_pc`
    寄存；`mon_cmplt_guard_pred_vld` 为最近一次有效 cmplt 回写条目的
    `guard_vld` 寄存（debug/assertion 用途，非架构状态）。
12. **vendor 侧 no-edit**：`ct_iu_special.v` 不改（v1 PC_W=40 一致；legacy
    split_short link 路径 NWISA 不使用；Pass 5 物理 r31 写回再评估）。

**STOP 项**：未发现需要 STOP 的语义级不可解冲突；§7.1 位段矛盾有唯一自洽
读法且已被 P3-C 实际实现独立印证，按 best-reading 实施并登记（见 #1）。

---

## 8. Generation transcription notes（给 P3-C）

1. 读取 `core/rtl/p3d_iu_anchors.spec` `files[].sites[]`：每条含 `id`、
   `action`、`anchor`（rstrip 比较、多行连续）、`block_file`、`block_id`；
   `insert_between` 等价于 replace 两行 anchor 并在中间插入 block 行（保留
   anchor 两行原文）。
2. 块内容位于 `core/rtl/p3d_iu_staged/*.blocks.vh`，按
   `// @BLOCK <id>_BEGIN` / `_END` 提取；块内当前含独立参考用
   `` `ifdef NWISA_FRONTEND`` guard 与占位 `ifndef` guard，转录时请按
   `wrap_nwisa()` 方案剥离参考 guard 行（或增加 stage 包装），并加
   DO-NOT-EDIT markers；`BJU_PRE_INSTANCE`+`BJU_POST_INSTANCE` 需成对：前者
   打开 `ifndef NWISA_FRONTEND` 包住 legacy pcfifo 实例，后者先关闭它再开
   NWISA 块。
3. 锚点约束：使用 pristine legacy 行（本 lane 已对当前 `ct_iu_bju.v`/
   `ct_iu_top.v` 验证 exact-once；`p3d_iu_anchors.spec` 不含 `UISA_P2*`
   生成行锚点）。
4. 集成顺序建议：先在 `ct_iu_bju` 落块，再 `ct_iu_top` 透传叶端口，最后
   `ct_core` 以 P3-C 单 owner 连接第 4 节叶端口；`ct_nwisa_bju_pcfifo.v` /
   `ct_nwisa_bju_arm.v` / `ct_nwisa_bju_tgt_pred.v` 已加入 NWISA 构建文件
   列表（P3-C/P3-E）。生成后运行
   `python3 core/generator/nwisa_surgery.py --check` 及 P3-E 双 check +
   NWISA block audit。
5. `ct_iu_top` 叶端口位宽按 v1 PC_W=40 固定（create 182 / pop_data 405 /
   create_idx 10 / pop_idx 15 / CF tgt_raw/tgt_hi 64）；`nwisa_biq_view`
   字段 `[80:74]` 与 P3-C `ct_nwisa_biq_view.v` 一致。
6. 若 P3-C 选择把 `ct_nwisa_bju_pcfifo` create/pop 直接放到 `ct_iu_top`
   而非 `ct_iu_bju`，叶端口名/位宽保持不变，只需按 staged 块把实例连接
   重定向；本 lane 的叶端口契约以 `p3d_iu_anchors.spec leaf_ports` 为准。

---

## 9. 交接/后续（Pass 4/5/7）

- **Pass 4**：pcfifo 条目释放/创建 arbitration、Macro ROB 释放；CF 元数据
  trap/fault 返回点聚合；本 lane 已提供 `rec_vld/cmplt/flush`、`next_pc/
  taken`、宽 pop 记录与 CF 元数据。
- **Pass 5**：`guard_taken_i` 接谓词读（现 tie 1）；`link_we &= guard_true`；
  r31 物理写回（arm 已输出 `link_vld/link_dst/link_value/link_we`）；
  `guard_pred`/`PRED_TAG` 物理扩展（BIQ view 81-bit 不重排）。
- **Pass 7**：`TGT_RANGE_CANON` 最终 canonical 位级表 + cause/mtval/CSR 映射
  替换 `ct_nwisa_bju_tgt_pred.v` 并重跑 fault token TB；`exc_class_fetch`
  provisional 映射由 Pass 7 定稿。
