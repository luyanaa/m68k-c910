# P3-A 过程注记（`P3-A-NOTES.md`）

> 状态：P3-A（Pass 3 契约冻结 lane，2026-12-31；**v1.1 已应用 round-2 裁决
> `pass3-adjudication.md` §6 回写**）。本文件记录 `core/rtl/P3-CONTRACT.md`
> 起草过程中的实现级选择（`[D-A-FREE]`，I 编号）、STOP/oracle 问题裁决
> 关闭结果与流程注记。**STOP-A1..A11 与 OQ-P3-1..12 已全部 CLOSED；残余
> oracle 问题 NONE**。无 RTL/generator/vendor 改动，无 commit。

---

## 0. 输入/读取清单（已完成）

已按任务顺序阅读：`doc/arch/recon/pass3-adjudication.md`（cf24414）、
`doc/arch/recon/pass3-recon.md`（4e393c4）、`doc/arch/README.md` §7–§8、
`core/rtl/NWISA-DECODER-CONTRACT.md` §1/§2/§6/§8/§9/§12、
`doc/arch/nwisa/decoder-arch-adjudication.md`（经裁决/契约引用）、
`core/rtl/INTEGRATION5-CONTRACT.md`、`INTEGRATION4-CONTRACT.md`、
`core/rtl/P2D-B3-REPORT.md`、`core/generator/vendor_surgery.py`、
`/tmp/opencode/p2d_b3/token_identity.py`（Pass 2 先例脚本；仓库内无固化版）、
`doc/arch/uop-spec.md`、`core/generator/uisa_spec.py`、
`core/generated/uisa_defs.v`（NWISA profile 宏/`UISA_ISA_META_*`）、
`core/rtl/NWDEC-D2/DR3/D4-REPORT.md`、`ct_nwisa_ifu_tap.v`、
`ct_nwisa_bfi_wrap.v`、`ct_nwisa_uop_map.v`、`ct_nwisa_uop_emit.v`，以及
vendor IFU/IDU/IU/RTU 相关锚点（`ct_ifu_top.v`/`ct_ifu_ifdp.v`/
`ct_idu_is_biq_entry.v`/`ct_idu_rf_dp.v`/`ct_iu_bju*.v`/`ct_rtu_rob_rt.v`/
`ct_core.v` 等）。

---

## 1. 实现级解释决定（I 编号）

> 以下均为 ADJ 未逐信号决定、但实现必需的选择；契约正文以 `[D-A-FREE]` 标注
> 或直接按本表落文。semantic/契约级问题已由 round-2 裁决（§2/§3）。

- **I-01（MMT `bundle_pc` 宽度）**：round-2 **A2 确认**：MMT 存储 **64-bit**
  （与 `ISA_META_CORE_FIELDS` 同名同宽同序，非 `PC_W` 宽）；v1 由 `head_pc`
  **零扩展**写入，`bundle_pc[63:PC_W]` **断言为 0**；读口切低 `PC_W` 位；
  `PC_W>40` 未来沿同一字段高位、零重排。→ STOP-A2 CLOSED。
- **I-02（Pass 3 MMT 填充范围）**：严格按 ADJ Q3 + **round-2 OQ-P3-11 确认**：
  Pass 3 只写 `bundle_pc/bundle_len/fmt/cf_kind/trap_present`；
  `fault_slot/exception_class/exception_valid/dlc_rule/privileged` 保持 0
  预填（含非法/取指占位；Pass 3 不得同步写 MMT exception）；
  `macro_t.exception_class/valid` 是非法/取指占位的权威，消费者/真实 splice
  冒烟读 `macro_t` 而非 MMT exception；每 µop `fault_slot` 走 sideband；
  Pass 4 原地补全 MMT。
- **I-03（`trap_present` 来源）**：round-2 **A3/OQ-P3-3 批准主选并冻结**：
  `ct_nwisa_uop_map` 组合输出 `trap_present = !illegal && !fetch_exc_vld &&
  OR_{i<real_op_count}(COR[i].form==0 && COR[i].opcode ∈ syscall/ebreak 冻结
  表)`（表与 D1/D3 golden 单一事实源）；`illegal/fetch_exc` 强制 0；
  `ct_nwisa_uop_emit` 输出 `meta_wr_en/meta_wr_ref/meta_bundle_pc/
  meta_bundle_len/meta_fmt/meta_cf_kind/meta_trap_present`（§4.2）；MMT 于
  `meta_wr_en` 沿写、首 µop 前可读。**DBQ 镜像备选已否决**。→ STOP-A3
  CLOSED。
- **I-04（`commit_kind` 载体）**：round-2 **A1/OQ-P3-1 确认**：`macro_t.commit_kind`
  唯一权威（NWISA 恒 `GROUP(1)`，D4 egress 每槽复制/断言）；per-µop sideband
  可选 3-bit 镜像（非必需，若实现须 == macro_t）；冻结 MMT/isa_meta core
  99-bit、pcfifo entry/pop、BIQ 81-bit 视图**不加** `commit_kind` 字段（撤回
  第 1 轮冲突措辞）；Pass 4 GROUP 门控由 `macro_t`/常量 GROUP 取得；未来非
  GROUP 另升 uISA 契约。→ STOP-A1 CLOSED。
- **I-05（per-µop sideband 26-bit 冻结）**：ADJ Q8 必需 5 字段
  `isa_meta_ref[7:0]/group_seq[5:0]/first/last/fault_slot[3:0]`（20 bit）；因
  本契约把 pcfifo 条目索引 `pcfifo_id[4:0]` 作为 ROB 读/pop pcfifo 的绑定
  （替代 legacy pid 侧带），追加 `pcfifo_vld + pcfifo_id[4:0]`（6 bit），
  合计 **26 bit**，LSB-first 位段在 §5.1 冻结。可选镜像
  `bundle_len/cf_kind/commit_kind` 须与 MMT/macro_t 相等断言。
- **I-06（pcfifo 条目/pop record 位宽与分配策略）**：
  - 静态 record `PCF_REC_W = PC_W + 51`（v1 91 bit）；
  - pop record `NWISA_PCF_POP_W = 2*PC_W + 55`（v1 **135 bit** ≥ ADJ 的
    79+PC_W=119），含 `rec_vld/rec_cmplt/rec_flush` 显式 3 bit + 完整静态/完成
    字段；
  - **round-2 A11② 修正**：Pass 3 v1 **固定 `PCF_DEPTH=32`、`PCF_ID_W=5`**
    （sideband `pcfifo_id[4:0]` 固定 5-bit；删除 32/64 可选/参数化语言；
    >32 须 sideband 宽度参数化并升契约版）；模块内部 free-list，分配策略冻结
    为**低 idx 优先/确定性**（供 TB golden），create 输出 `create_idx`；
  - **round-2 6.3-1**：CF 宏 create/id 在宏形成/egress 首 µop 前完成，
    `pcfifo_id[4:0]` 在 ID→IR 即最终值并 == `create_idx`，IS/ROB 不改写；
    egress 受 `create_ready` 反压门控（≤2/拍接受，其余留队列/拆包，不丢不重）；
    非 CF 宏不占条目；
  - pop 语义：读取完整 record 后释放条目；BJU read 不释放；flush 原子清。
  - 端口命名/语义见契约 §6.3（`create0/1_data` 打包位段、BJU/special read、
    `cmplt_*`、3 pop 口、`full`）。→ STOP-A11 CLOSED。
- **I-07（NWISA BIQ 视图 81-bit）**：按 Q9 字段冻结 LSB-first 位段
  `isa_meta_ref[7:0]/cf_kind[11:8]/imm[43:12]/src0[54:44]/dst[65:55]/
  guard_vld[66]/guard_pred[71:67]/pred_hint[73:72]/bundle_len[80:73]`；
  desc 位序 `{vld[10],idx[9:4],class[3:0]}`（与 logical_uop 的 class/idx/vld
  字段语义一致）；**round-2 A10 确认** `pred_hint[1:0]`：bit0=guard 结果
  hint（== pcfifo `bht_pred` 相等断言），bit1 Pass3 强制 0（断言）；Pass5
  物理 tag 参数化加法、不重排视图、不预留更宽槽位。→ STOP-A10 CLOSED。
- **I-08（`guard_pred` 5-bit 逻辑索引）**：round-2 **A10 确认** `[4:0]`
  （逻辑 p0..p31；`pred_src.idx` 低 5 位；idx≥32 违例；guard p0/无 guard
  规范化 `guard_vld=0`、guard_pred 不使用）；logical_uop `pred_idx` 为 6-bit
  但 NWISA v1 仅用低 5 位；Pass 5 物理 PRED tag 以参数化加法扩展，不重排字段
  顺序。→ STOP-A10 CLOSED。
- **I-09（BJU guard/link Pass 3 归约）**：`guard_taken_i` 输入 Pass 3 缺省
  常量 1 / TB override；`taken`（CF 结果元数据）按 `guard_taken_i`；
  `link_vld=(cf_kind==CALL)`；`link_dst`=INT r31 描述符；`link_we` 预留 =
  `link_vld & guard_taken_i`；Pass 3 **不做** GPR 写回/guard 谓词读取/假 guard
  门控（Pass 5 接 `&= guard_true`）。CF 结果元数据字段见契约 §7.2。
- **I-10（range/canonical provisional 谓词）**：round-2 **A4/OQ-P3-4 确认
  边界**：Pass 3 冻结 token 分类 + raw 暴露 + 可替换谓词接口，不写死最终位级
  规则/不写 CSR：
  - direct：以 `PC_W+1` 位加法检测进位/借位 → `tgt_range_viol`；
  - indirect/ret：`target64=src0[63:0]` 完整；v1 provisional canonical 谓词
    = `src0[63:PC_W]` 为 `target[PC_W-1]` 的符号/零扩展合法性；同时输出
    `tgt_raw[63:0]/tgt_hi[63:PC_W]/tgt_impl_width=PC_W`；谓词以参数化表/
    函数实现可整体替换；
  - token 分类：`TGT_MISALIGNED→FETCH_MISALIGNED(3)`；
    `TGT_RANGE_CANON→bare FETCH_ACCESS(1) / MMU-on FETCH_PAGE(2)`
    （provisional `exc_class_fetch`，Pass3 不写 CSR）；
  - 最终 canonical 位级规则（40-bit 符号扩展 vs Sv39/Sv48 bit38）与
    cause/mtval/CSR 表由 **Pass 7 契约 lane 主笔 + P3-A 契约 owner 联签**、
    在 Pass 7 实现前联合冻结；冻结后以同一表重跑 P3 fault-token TB。
    → STOP-A4 CLOSED。
- **I-11（D4 → MMT 加法接口）**：round-2 **A3 批准主选并冻结**：在
  `ct_nwisa_uop_map` 加 `trap_present` 输出、`ct_nwisa_uop_emit` 加 §4.2 的
  `meta_wr_en/ref/bundle_pc/bundle_len/fmt/cf_kind/trap_present` 观测端口
  （`meta_wr_en == load_cond` 且仅当 `meta_alloc_gnt`），不改变既有
  `macro_t/uops_flat/pkt_*/DBQ` 输出或 golden 语义；断言 `meta_wr_ref ==
  pkt_macro_t.isa_meta_ref`、首 µop 发射前 MMT 可读；**DBQ 镜像备选否决**；
  D4 TB 更新连线 re-run selfcheck。→ STOP-A3 CLOSED。
- **I-12（IFU splice/tap 位域与重定向映射）**：
  - tap 采样点选在 `ct_ifu_top.v` 内 `ifdp_ipdp_*` 连线（避免改 ifdp/ipdp
    内部），若 top 不可见才允许 ifdef 加法端口；
  - v1 `PC_W=40`：`half39 = byte_pc[39:1]`、`hi24 = 24'b0`（写入
    `iu_ifu_chgflw_pc[62:0]` 适配）；`half→byte = {half,1'b0}`；
  - `low2!=0` 不送 pcgen 作为合法目标，走 BFI `FETCH_MISALIGNED` len=0 halt；
  - `bf_pc/bf_redirect_pc[1:0]=0` 强制于 tap/wrapper/framer；
  - `fetch_ready` → 实际 IF/IP stall 信号名/时序由 P3-B 复核（C6）并写入
    P3-B 报告；`fetch_valid` 不组合依赖 `fetch_ready`。
  → STOP-A7/A8。
- **I-13（确定性 vendor generator 与 token identity 处理）**：round-2 **A5/
  OQ-P3-5 确认强制确定性生成**：
  - 所有 vendor `ifdef NWISA_FRONTEND` 加法必须由 generator 产出、禁止手改
    受管文件；单 owner P3-C；
  - `vendor_surgery.py` 承载受管 IDU 文件 NWISA additive site family（或串接
    NWISA block stage），`--check --queue all` 从 pristine 重生成（legacy +
    NWISA）逐字节一致 rc=0；
  - 未受管 IFU/IU/RTU/`cpu/rtl/ct_core.v` 用同一 generator 扩展或 companion
    `core/generator/nwisa_surgery.py`（同纳入硬门、`--check`）；
  - 所有 block 带 `` `ifdef NWISA_FRONTEND `` + DO-NOT-EDIT；anchor exact-once
    匹配 **pristine legacy 行**（不得锚 `UISA_P2*` 生成行）；P3-B/D 只提交
    anchors/spec；P3-E 双 `--check` + block audit + `NWDEC_P3_NWISA_SURGERY`
    证据行硬门；
  - token identity：固化 `ci/nwisa/token_identity.py`（P3-E）；legacy 5 配置
    对 pristine 基线 `ok=1`；**NWISA C910 配置不参与基线等价比较**（有意
    ifdef 加法必致不同），由 block audit（所有基线外增/改行严格位于
    `ifdef NWISA_FRONTEND` 内）+ NWISA 编译/lint 证明。
    → STOP-A5 CLOSED。
- **I-14（NWISA C910 define 集）**：round-2 **A6/OQ-P3-6 确认**定义集精确
  `{NWISA_FRONTEND, UISA_NWISA_PROFILE}`；**编译期互斥断言**：
  `NWISA_FRONTEND` × 任意 `UISA_P2*`/`UISA_P2*_SWITCH`/`UISA_SHADOW` 互斥；
  `NWISA_FRONTEND⇒UISA_NWISA_PROFILE`；Pass 2 canonical transport 不组合进入
  NWISA 构建；NWISA 共享后端消费路径（Pass3 sideband/BIQ/pcfifo/MMT；Pass4/5
  队列/RF NWISA 视图）一律在 `NWISA_FRONTEND` 分支加法实现、不复用冻结 RV64
  P2X/P2BX；禁止 per-lane define。→ STOP-A6 CLOSED。
- **I-15（lane 拆分/单 owner）**：round-2 **A9/OQ-P3-7 接受重映射并冻结**：
  P3-B(IFU splice/BFI/redirect/pred)、P3-C(MMT/sideband/ID-IR-IS-ROB/BIQ/top/
  generator)、P3-D(pcfifo/BJU arm/IU)、P3-E(验证/CI)；旧→新映射见契约 §12
  抬头；`cpu/rtl/ct_core.v` 跨 lane 连接 + `vendor_surgery.py`/`nwisa_surgery.py`
  NWISA 生成单 owner = P3-C；各子系统 leaf top 由对应 lane 所有；**删原名
  可选措辞**。→ STOP-A9 CLOSED。
- **I-16（MMT 读端口/实现）**：round-2 **A11③ 确认保留实现自由**：逻辑端口
  = 3 退休槽 + 1 BJU/commit（每拍最多 4 冷读）+ 1 写口；实现允许共享冷表
  多口或 per-ROB inline 镜像 + 相等断言（镜像字段写/读拍逐位断言，flush 释放
  以共享 allocator allocated-set 为准）；P3-C 在 **M4 前**提交选择/读口数量/
  时序/面积粗评报告。→ STOP-A11 CLOSED。
- **I-17（MMT 深度/释放/flush）**：round-2 **A11①④/OQ-P3-12 确认并修正**：
  `MMT_DEPTH` 默认 64、范围 32..255、硬顶 255（8-bit ref 上限）、推荐
  32/64/128 二的幂、表满反压；**中心化 MMT allocator/manager** 负责释放：
  正常释放 = ROB/RTU last-piece retire；**flush/cancel 同一 canonical NWISA
  flush 输入 allocator，当拍/边沿原子释放全部已分配未释放 ref（含 D4 展开/
  DBQ/queue、ID/IR/IS 队列、ROB 在飞）并清 sideband valid；禁止仅依赖 ROB
  逐条枚举；flush 拍禁 alloc/write**；断言 0 live after flush/无泄漏/无重复/
  无未分配/重用前无重写；Pass 4 仅替换正常释放源，中心化接口不变；**删除
  “仅 last-piece retire + flush 组合”宽松读法**。→ STOP-A11 CLOSED。
- **I-18（pcfifo 同拍/优先级约定）**：create 与 pop 同拍按 “pop 先释放容量
  再判 full” 优先保证不丢（若实现不同须在 P3-D 报告明示并保证不丢）；
  BJU read 与 pop 同 idx：读返回读前/读后必须一致（pop 释放前读）并在 TB
  断言；flush 与 create/pop 同拍：flush 优先（接收门控 0，沿清全部）。
- **I-21（round-2 6.3-1 pcfifo 创建/id 时序落文）**：CF 宏 create/id 在宏
  形成/egress（首 µop 发射前）完成；`pcfifo_id[4:0]`（固定 5-bit）在 ID→IR
  即最终值并 == create 输出 `create_idx` 断言，IS/ROB 不改写；egress 受
  `create_ready` 反压门控（同拍 ≤2 create，其余留队列/拆包，不丢不重）；
  非 CF 宏不占 pcfifo 条目；sideband `pcfifo_id` 固定 5-bit 与 `PCF_DEPTH=32`
  一致 `[ADJ §6.3-1]`。
- **I-22（A7/A8 splice gate 落文）**：P3-B 必须逐项复核 RECON §7.4 1–7 并附
  file:line 证据 + 定向 TB（M3/M4 签核硬门）；tap 内部修正无需 oracle，契约级
  变更须报 oracle 升版；保守 `wmask=0000` 可默认接受，但须用真实 splice TB
  证明异常附着到正确 bundle PC/边界（0/4/8/12、mid-bundle、跨行、redirect、
  no stale），错误则修 tap/给精确掩码；D2 拥有 BFI halt/恢复语义、P3-D 测试、
  Pass7 最终 cause `[ADJ §6.1 A7/A8]`。
- **I-23（A4 最终表 owner 落文）**：最终 canonical 位级规则与 cause/mtval/CSR
  表由 Pass 7 契约 lane 主笔 + P3-A 契约 owner 联签，在 Pass 7 实现前联合
  冻结；Pass 3 导出全套 raw/token/mmu_en/exc_class_fetch，禁止不可替换硬编码
  最终 cause `[ADJ §6.1 A4]`。
- **I-24（A11④ flush 释放 ref 与 D4/队列在飞覆盖）**：分配器维护 allocated-set
  位图，flush 沿清零并使 `live_ref_count==0`；D4 在飞（exp/queue/DBQ）、
  ID/IR/IS 队列、ROB 在飞 ref 均被覆盖；Pass 4 仅换正常 release 源。
- **I-25（A6 Pass4/5 后端交接约束）**：Pass 4/5 若需 NWISA 队列/RF 消费 uop，
  必须设计 `NWISA_FRONTEND` 专属视图/端口/分支，不得组合 `UISA_P2*` 复用 RV64
  57/84-bit 冻结载荷；未来合并构建需新契约/升版 `[ADJ §6.3-4]`。
- **I-19（ROB 非 last piece next 语义）**：只有 `last==1` 的 piece 产生架构
  `next_bundle_pc`；非 last piece 的 "next" 不构成 fallthrough、不得推进 PC；
  同 macro 所有 piece `cur_pc=bundle_pc`。trap/fault 返回点按 §3.4/§7.2
  公式；CF+trap 同 bundle 时 `trap_present=1` 且 `cf_kind=CF`，返回点按
  “taken 分支目标否则 pc+len”（Pass 4/7 最终投递）。
- **I-20（预测 adapter 为可选 stub 接口）**：冻结 §9 信号名/字段；默认
  `pred_hint_en=0` 关闭；`pred_hint_en=1` 时 hint 只能走显式
  `bf_redirect_*+flush`；允许 `pred_hint_en=0` 作为 Pass 3 退出状态。

---

## 2. STOP 清单（已全部 CLOSED，round-2 ADJ §6 裁决）

> 原 STOP-A1..A11 与 OQ-P3-1..12 已由 `doc/arch/recon/pass3-adjudication.md`
> §6.1/§6.2 全部裁决并回写契约 v1.1。**当前无开放 STOP 阻断项**。逐项结果：

| STOP | 状态 | 裁决要点 | 契约落文 |
|---|---|---|---|
| A1 | **CLOSED** | commit_kind 权威=macro_t（恒 GROUP=1，egress 断言）；sideband 可选镜像；MMT/pcfifo/BIQ 不加字段；撤回第 1 轮冲突措辞 | §1.1/§3.1/§5.3 |
| A2 | **CLOSED** | MMT `bundle_pc[63:0]` 64-bit；v1 零扩展写、高 `64-PC_W` 位断言 0；读切低 `PC_W`；`PC_W>40` 同字段 | §2.1/§3.2/§4.2 |
| A3 | **CLOSED** | 批准加法 D4 端口 `trap_present`（legal 非 fetch-exc 扫描单源；illegal/fetch=0）+ `meta_wr_*`；MMT 于 `meta_wr_en` 沿写、首 µop 前可读；DBQ 镜像否决 | §4.2 |
| A4 | **CLOSED** | Pass3 冻结 token 分类 + raw 暴露 + 可替换谓词；导出全套 raw/token/返回点/mmu_en/exc_class_fetch；最终表 Pass7 主笔 + P3-A 联签、Pass7 实现前冻结；不写 CSR/不硬编码 cause | §7.2/§11.1/§12.2 |
| A5 | **CLOSED** | 强制确定性生成：受管 IDU 经 vendor_surgery NWISA stage；未受管 IFU/IU/RTU/ct_core 经 `nwisa_surgery.py --check`；anchor 匹配 pristine legacy 行；单 owner P3-C；P3-B/D 只交 anchors/spec；P3-E 双 check + block audit 硬门 | §8.4/§10.2/§11/§12.1 |
| A6 | **CLOSED** | 精确 define 集 `{NWISA_FRONTEND, UISA_NWISA_PROFILE}`；与任意 `UISA_P2*`/`_SWITCH`/`UISA_SHADOW` 编译期互斥；Pass2 transport 不组合；NWISA 后端路径在 NWISA_FRONTEND 分支加法实现；Pass4/5 交接声明 | §10.1/§12.2 |
| A7 | **CLOSED** | P3-B 真实 vendor 源码逐项复核 RECON §7.4 1–7 + file:line 证据 + 定向 TB 为 M3/M4 签核硬门；tap 内部修正无需 oracle，契约级变更报 oracle 升版 | §8.2/§11.4 |
| A8 | **CLOSED（含 gate）** | `wmask=0000` 默认可接受；P3-B 须复核部分掩码并用真实 splice TB 证明异常 PC/边界正确（0/4/8/12、mid-bundle、跨行、redirect、no stale），错误则修 tap/给精确掩码；D2 halt/恢复、P3-D 测试、Pass7 cause | §8.2 item4/§8.3/§11 |
| A9 | **CLOSED** | 接受并冻结 P3-B/C/D/E 命名；删原名可选措辞；旧→新映射见契约 §12 抬头 | §12 |
| A10 | **CLOSED** | `guard_pred[4:0]` 逻辑 p0..p31（p0/无 guard→guard_vld=0，idx≥32 违例）；`pred_hint[1:0]` bit0=guard hint（==bht_pred）、bit1 Pass3 强制 0；Pass5 参数化加法不重排 | §6.2/§7.1 |
| A11 | **CLOSED** | ① MMT depth 默认 64/范围 32..255/硬顶 255/推荐 2 的幂；② **pcfifo `PCF_DEPTH=32`、`PCF_ID_W=5` 固定 v1**（sideband `pcfifo_id[4:0]` 5-bit，>32 须升版）；③ 读口实现自由 + M4 报告；④ **flush 释放改中心化 allocator 原子释放全部 allocated-set（含 frontend/DBQ/队列/ROB 在飞）、flush 拍禁 alloc/write、断言 0 live/无泄漏/无重复/无未分配/重用前无重写**；删宽松读法 | §3.2/§3.3/§5.1/§5.2/§6.1/§6.3/§11/§13.1 |

- **OQ-P3-11 追加确认**：Pass 3 MMT `exception_class/exception_valid/fault_slot`
  保持 0 预填；`macro_t.exception_*` 为非法/取指占位权威；消费者/真实 splice
  冒烟读 `macro_t` 而非 MMT exception；Pass 4 原地补全 MMT。
- **round-2 6.3-1**：pcfifo 创建/id 时序（egress/首 µop 前完成、sideband
  `pcfifo_id` 最终值、`create_ready` gating、非 CF 不占条目）已落文（I-21）。

---

## 3. Oracle 问题裁决结果（OQ-P3-1..12 已全部关闭；残余 NONE）

| OQ | 对应 | 结果（round-2 裁决） |
|---|---|---|
| OQ-P3-1 | =A1 | CLOSED：macro_t 权威 + 可选 sideband 镜像；MMT/pcfifo/BIQ 不加字段；撤回第 1 轮措辞 |
| OQ-P3-2 | =A2 | CLOSED：MMT `bundle_pc` 64-bit（isa_meta 同宽同序），v1 低 PC_W 有效高零扩展 |
| OQ-P3-3 | =A3 | CLOSED：批准 map `trap_present` + emit `meta_wr_*` 加法端口；旧输出/golden 语义不变；DBQ 镜像不采用 |
| OQ-P3-4 | =A4 | CLOSED：Pass3 provisional 谓词+可替换表+不写 CSR；最终表 Pass7 主笔 + P3-A 联签、Pass7 实现前冻结；导出全套 raw/token |
| OQ-P3-5 | =A5 | CLOSED：强制确定性生成；受管 IDU 经 vendor_surgery（或串接 NWISA stage）；未受管 vendor 经 companion generator `--check`；单 owner P3-C；P3-B/D 交 specs；P3-E 双检查+block audit |
| OQ-P3-6 | =A6 | CLOSED：精确 define 集 `{NWISA_FRONTEND,UISA_NWISA_PROFILE}`；增加与 UISA_P2*/_SWITCH/UISA_SHADOW 编译期互斥；NWISA 后端路径加法实现；不组合 RV64 Pass2 select |
| OQ-P3-7 | =A9 | CLOSED：接受新 lane 命名 P3-B/C/D/E；映射入 §12/附录；功能/写域/单 owner 不变 |
| OQ-P3-8 | =A10 | CLOSED：`pred_hint[1:0]` bit0==bht_pred、bit1 强制 0；`guard_pred[4:0]` p0..p31；Pass5 参数化加法无更宽占位 |
| OQ-P3-9 | =A8 | CLOSED：`wmask=0000` 默认可接受；P3-B 复核 vendor 掩码信息 + 真实 splice TB 证明异常 PC/边界；错误则修 tap/给精确掩码；D2 语义 owner、P3-D 测试、Pass7 最终 cause |
| OQ-P3-10 | =A11①② | CLOSED：MMT_DEPTH 默认 64/范围 32..255/ref 1..255；pcfifo `PCF_DEPTH=32`、`PCF_ID_W=5` 固定；`chk_idx[24:0]` 保留；`macro_ref==isa_meta_ref` 同源断言 |
| OQ-P3-11 | 独立 | CLOSED：Pass3 MMT `exception_class/exception_valid`（及 `fault_slot`）保持 0 预填；`macro_t.exception_*` 权威；消费者读 macro_t；Pass4 补全；Pass3 不得同步写 MMT exception |
| OQ-P3-12 | =A11④ | CLOSED：纠正为中心化 MMT allocator flush/cancel 当拍/边沿原子释放全部已分配未释放 refs（含 frontend/DBQ/egress/ID-IS-queue/ROB 在飞）+ 清 sideband；正常释放=last-piece retire；flush 拍禁 alloc/write；Pass4 只换正常释放源；停用宽松读法 |

- **残余 oracle 问题：NONE**（v1.1 回写未发现新的契约级矛盾；后续实现若发现
  契约级冲突按流程 STOP-and-report + 契约升版）。

---

## 4. 流程注记

- 本 lane 仅写 `core/rtl/P3-CONTRACT.md` 与 `core/rtl/P3-A-NOTES.md`；
  未修改任何 RTL/generator/vendor/冻结文件；未 commit。
- 契约章节按任务书 1–13 对齐：§1 范围/边界/不变量、§2 术语/PC、§3 MMT/
  sideband、§4 D4 接口、§5 ID/IR/IS/ROB、§6 pcfifo、§7 BJU/BIQ、§8 IFU
  splice、§9 预测、§10 构建/中性门、§11 验证/M1–M6、§12 lane/交接、§13
  边缘/风险/STOP；引用锚点列附录 A。
- 契约正文所有条款均带 `[ADJ Qn/Cx/§x]`、`[DEC §x]`、`[RECON §x]` 或
  `[D-A-FREE]` 追溯；与 ADJ（含 §6 round-2）无已知矛盾；原 STOP-A1..A11 与
  OQ-P3-1..12 已全部 CLOSED 并回写正文/§13.3；残余 oracle 问题 NONE。
- **v1.1 round-2 回写自检（grep 级）**：无仍作为开放的 STOP-A*；pcfifo
  `PCF_DEPTH=32`/`PCF_ID_W=5`/`pcfifo_id[4:0]` 在 §3.3/§5.1/§6 一致；commit_kind
  权威=macro_t + 可选 sideband 镜像、MMT/pcfifo/BIQ 不加字段措辞全文一致；
  6.3-1 pcfifo 创建/id 时序写入 §3.3/§5.1/§6.1/§6.2/§6.3；A3 D4 端口冻结、
  A4 raw/token 导出、A5 generator 双 check、A6 互斥 define、A7/A8 splice gate、
  A9 lane 映射、A10 guard/pred、A11 深度/读口/flush 中心化均已落文。
- 校验：本 lane 无 RTL/生成物，未运行仿真/门禁（契约类 lane）；D1–D4/
  baseline 等由后续 RTL/验证 lane 按契约 §10–§11 执行。
