# NWDEC-D4 报告：NWISA µop 映射 / 宏组装 / DBQ + 4-slot 发射与集成验证

- Lane：**D4**（canonical→logical µop 映射、macro_t 组装、DBQ + 4-slot
  packer/egress、独立差分/链式冒烟/不变量/最坏展开证明；契约 §5/§6/§7/
  §9/§10.4）
- 契约基线：`core/rtl/NWISA-DECODER-CONTRACT.md`（v1.1，tag
  `nwisa-decoder-contract-frozen`）
- 软 golden 权威：`core/tb/nwisa_uop_map_golden.py`（§7/§6 映射模型）+
  `core/nwisa/dec/decoder.py`（解码合法性，只读未改）
- uISA 宏：真实 `core/generated/uisa_defs.v`（`UISA_NWISA_PROFILE`：
  logical uop 202 bit / macro_t 49 bit；`UISA_RC_SCRATCH_INT`、
  `UISA_RM_MERGE_W32` 等均取自该文件）
- 约束遵守：未 commit；所有验证脚本/TB/RTL/报告未触碰 D1 冻结表/矩阵/
  语料/decoder.py 与 D2/D3 既有 RTL；**唯一授权的 D1 文件修改是
  `core/tb/nwisa_uop_map_golden.py` 的 fault_slot 缺陷修复 + 自检增强**
  （详见 §1.3，已获 orchestrator 书面授权）。

---

## 1 交付物映射与设计选择

### 1.1 交付物清单

| 交付物 | 文件 | 状态 |
|---|---|---|
| 映射描述符生成器（读 D1 golden JSON，`--check`） | `core/generator/nwisa_uop_map.py` | DONE |
| Canonical→logical µop + macro_t mapper RTL（202/49 profile） | `core/rtl/ct_nwisa_uop_map.v`（生成块 + 手写算法） | DONE |
| DBQ + 展开窗口 + 8-entry µop queue + 4-slot 寄存发射 packer | `core/rtl/ct_nwisa_uop_emit.v` | DONE |
| D3 DBR→map 差分 TB / JSONL 发射器 | `core/tb/tb_nwisa_uop_map.v`、`core/tb/nwisa_d4_rtl_emit.py` | DONE |
| 定向扩展向量生成器 + 328 例语料 | `core/tb/nwisa_gen_d4_directed.py`、`core/tb/nwisa_d4_directed.jsonl`（gitignore 需 force-add） | DONE |
| Emitter 压力/停顿/flush/fetch-exc 事件驱动 TB + 检查器 | `core/tb/tb_nwisa_d4_emit.v`、`core/tb/nwisa_d4_emit_run.py` | DONE |
| D2+D3+D4 端到端链冒烟 TB + 检查器 | `core/tb/tb_nwisa_chain_smoke.v`、`core/tb/nwisa_d4_chain_run.py` | DONE |
| 最坏展开矩阵/上界证明脚本 | `core/tb/nwisa_d4_matrix.py` | DONE |
| 一键门禁 + FINAL 行聚合 | `core/tb/nwisa_d4_gate.py`、`core/tb/run_nwisa_d4.sh` | DONE |
| 本报告 | `core/rtl/NWDEC-D4-REPORT.md` | DONE |

### 1.2 生成 vs 手写实现选择（如实评估）

选定：**手写算法 RTL + 生成式 opcode 描述符块**（介于直接手写与全表生成
之间）：

- 映射器主体不是“逐 opcode 平表查写”：同一操作类别内 operand 类别
  （GPR/TEMP/SIMM/LITREF/PRED）、单/双立即数、guard、AMO 4-piece、
  D-half 与材料化 piece 是运行时条件分支，因此主体采用手写组合
  `always @*` 算法（直观、可审计、结构不变量明确）。
- 但 per-opcode 的“canonical mnemonic → 内部操作 kind / size / cond /
  guardable”编码若手写 177 条 case 易漂移；故在
  `ct_nwisa_uop_map.v` 模块内以 `// @@BEGIN_GEN_DESC@@` 标记块由
  `core/generator/nwisa_uop_map.py` 从冻结
  `core/nwisa/dec/golden_decode_tables.json`（与 D1 生成表同源，SHA-256
  `c9c8c4c39179dea22e2e4a84b7c24783d2b547b017c927694829f880c0243123`）
  生成 `function [13:0] map_desc(opcode)`（kind 6 + size 3 + cond 4 +
  guardable 1）；`--check` 重生成逐字节一致。
- 该选择避免 D4 独立复制表/宏冲突：mapper 不需要 include D1 的
  `nwisa_dec_tables.vh`（函数作用域 include guard 会与 D3 模块冲突），
  opcode 分类仍来自同一 JSON 单源；枚举/字段宏全部使用真实
  `uisa_defs.v` 的 NWISA profile 宏，避免硬编码位偏移/枚举。

### 1.3 授权偏差：D1 golden fault_slot 缺陷修复（显著记录）

- **文件/行**：`core/tb/nwisa_uop_map_golden.py`
  - 修复：`map_bundle()` 中 `_map_one_op` 调用后逐 piece 统一赋值
    `u["fault_slot"] = fault_slot`（当前行 983–990 附近）。
  - 自检增强：`selfcheck()` 新增多 canonical op bundle 用例（当前行
    318–336 附近）：`nop`(fault 0) + 双立即数 `add.d`（物化+消费 = 1,1）+
    `sel.d`(2) + 直接 `jmp`(3)，断言 `fault_slot == [0,1,1,2,3]` 且
    `n_pieces == 5`。
- **缺陷性质**：修复前 `_new_uop()` 默认 `fault_slot=0`，`_map_one_op`
  仅对 `_mat_piece` 与 AMO p1..p4 写入 `fault_slot=parent`；其余所有
  canonical op 的 µop（ALU/shift/mul/div/carry/pred/cmp/sel/ld/st/lr/sc/
  branch/system/barrier/nop/D-half）均留在 0，违反契约 §6.10 “每个
  canonical op 的所有 piece 继承同一 fault_slot（稠密 0..real_op_count-1）”
  及 golden 自身 docstring。
- **证据（修复前）**：368 例语料 map diff 共 `mismatches=1247`（310 个
  用例），**全部**为 `map.uops[].fault_slot`；`macro_t` 及其余全部 uop
  字段 0 mismatch。例：
  `feature__atomics_lr_sc_fail_paths__b000` golden `uops[1..4].fault_slot=0`，
  RTL=`1..4`。原 selfcheck 全为单 op bundle（fault_slot=0），结构性无法
  发现。
- **修复后**：368 例语料 `mismatches=0`，DLC 矩阵 174 例 `mismatches=0`，
  定向 328 例 `mismatches=0`；多 op selfcheck 通过（见 §2）。
- **最小性**：仅上述两处改动（+22 行），无其他重塑/语义编辑；golden
  其余输出行为不变（单 op 用例 fault_slot 仍为 0）。
- 授权来源：orchestrator 对 D4 STOP-and-report 的裁决（确认 golden
  缺陷，授权 bounded fix；如再发现进一步 golden 缺陷须再次 STOP；本 lane
  未再发现其他 golden 缺陷）。

### 1.4 Mapper 实现映射（契约 §7 / §6）

`ct_nwisa_uop_map.v` 纯组合：输入 DBR（`len_bytes/illegal/fetch_exc_vld/
fetch_exc_class/real_op_count/cor[13×269]` + `isa_meta_ref`/`macro_ref`），
输出 `macro_t[48:0]`、`uops_flat[64×202]`、`n_pieces`、`n_scratch`、
`n_gt64`。实现要点：

- **输入**：逐 COR `fault_slot=0..real_op_count-1`；form=0 用 `map_desc(opcode)`，
  form=1 用 `d_func` 1:1 映射到同 kind（D-half 9 功能）并取 `d_size`；
  opnd 次序按 D3 COR 布局与 D1 G7：O opnd[0..2] 为 spec 顺序（MEM
  base/offset 或 base/index 分列）；carry `[rd,ra,rb]` + `aux_cout/cin`；
  sel `[rd,ra,rb]` + `aux_pq`；cmp `[pd,ra,rb]`；ld `[rd,base,offset]`；
  st `[rt,base,offset]`；ldx/stx 第 3 源为 index；lr `[rd,base]`；
  sc/AMO `[rd,rt,base]`。
- **op_class / FN / size / result_mode**：按 §7.2 全表（新增 FN NOT/
  ADD_C/ADC/SUB_C/SBC/CMP/PAND..PMOV/NOP 与既有复用 FN；MERGE64/
  MERGE_W32 仅对应 .d/.w 谓词化 ALU；`mulh*` 固定 B64/NONE；load SEXT/
  ZEXT/NONE；lr .w W32；store/SC NONE）。
- **寄存器/操作数**：GPR→INT idx=vld1（dst r0→vld0；源 r0 保留）；
  TEMP→TEMP_INT；PRED 专用；未用 invalid 全 0；`ext_func=0`。
- **立即数/`SCRATCH_INT` 物化（§7.1.2，S1）**：0 源 imm=0/NONE；1 源
  入 `imm` INLINE 且该源位置 vld=0；2 源前者入 `imm`、后者物化
  `SCRATCH_INT k`（前置 `INT_ALU/ADD` piece：dst=SCRATCH、src0=INT r0
  vld1、imm=后者、B64/NONE、fault_slot=父、无 pred/guard）；`st/stx`
  的 `rt` 立即数/literal 物化到 SCRATCH 并 `src2=SCRATCH`（st imm 仍
  offset；stx imm=0/NONE+INDEXED）；D-half 双 SIMM 同一路径。
- **AMO（§7.7，S2/OQ-13）**：固定 4 piece 升序
  `LOAD/LD_AMO → INT_ALU/<op> → STORE_ADDR/ST_AMO → INT_ALU/MOV(COPY LAST)`；
  `k_old/k_new` bundle 内定义序密集分配；`.w` 各 piece B32（p1/p2 W32
  符号扩展，p4 B64/NONE）；`.d` B64/NONE；`.aq/.rl` 与属性复制全部
  piece；**无 decoder-side fence piece**；rd=r0/别名安全由顺序保证。
- **guard / pred / attr（§6.2/§7.3/§7.13）**：guardable（guard_variant）
  且 `guard_pred != 0` → `PREDICATED` + `pred_src`；p0 归一化为无 guard；
  sel 的 pq 恒 `pred_src` vld=1（PREDICATED=0），carry cin/cout 按
  `pred_src/pred_dst`；cmp `pred_dst`=偶基 pd + cond 在 `attributes[3:0]`；
  pred logic 目标 `pred_dst`、源走 src0/src1 class=PRED；`.be/.so/.aq/.rl`
  映射 attrs[13]/[14]/[4]/[5]；`ldx/stx` attrs[10]=INDEXED；其余位 0。
- **fault_slot**：所有同 canonical op 的 piece（并发/materialization/
  AMO）继承父 fault_slot；非法/取指占位=0。
- **macro_t（§6.3/§7.1.7）**：`pc_off=0`；`inst_len=DBR.len`（0 特例）；
  合法唯一 `commit_kind=GROUP(1)`、`exception=NONE/0`（含 syscall/ebreak，
  OQ-9）；含 fence/ifence/syscall/ebreak → `serial_before/after=1`；
  `control_flow_kind`：ret/call/direct jmp/indirect jmp 优先，否则 trap→
  TRAP(8)，否则 SEQ(0)；`privileged/assist/restartable=0`；
  `isa_meta_ref` 来自 allocator 分配接口。
- **非法/取指占位（§4.5/OQ-12）**：单 `ILLEGAL/0xFF` µop（B8/NONE、
  attrs=0、fault_slot=0、first=last=1、group_seq=0、macro_ref 输入）；
  macro `exception_valid=1`，取指异常优先用 `fetch_exc_class`，否则
  `ILLEGAL(4)`；`commit_kind=GROUP`、CF=SEQ、serial=0。
- **全局后处理**：`group_seq=0..N-1`、first 仅首、last 仅尾、macro_ref
  填充；`n_scratch` 输出；`n_gt64 = (N>64)` 断言标志。

### 1.5 DBQ + 发射 packer（契约 §5 C1–C14）

`ct_nwisa_uop_emit.v` 结构与时序：

- **DBQ**：8 条 DBR 记录（≥6）FIFO + **32 canonical op 槽**（≥30）双账本；
  记录满载/op 槽不足即 `dbr_ready=0` 反压 D3；占位 macro 计 1 record、
  0 canonical op 槽（按 D3 `real_op_count=0`）；记录含完整 DBR 字段+
  13×269 COR；原子入队，严格 FIFO。
- **展开窗口**：仅从 DBQ 头取完整 DBR → mapper 组合 → 注册进 expansion
  window（整 bundle N / macro_t / uops）；`DBQ head 寄存器 → mapper →
  expansion register` 与 `packet 输出寄存` 构成 §5.5/C14 的寄存边界，
  不存在 `bf_data/D3 组合 → egress` 直通。
- **isa_meta_ref 请求/授权 seam（R2-S6）**：`meta_alloc_req` 在需要装载
  下一 bundle 且 DBQ 非空时拉高；仅 `meta_alloc_gnt=1` 才消费 DBQ 头并把
  `meta_alloc_ref` 作为该 bundle `macro_t.isa_meta_ref` 写入（首 µop 发射
  前）；无 grant 时反压/停发；Pass 4 负责实际 allocator/回收/表。TB 用
  grant 0→1 定向验证“无 ref 不发射”，并测出 DBQ 满载反压。
- **µop queue（8 entry）**：展开窗口按 program order 以每拍 ≤4 推入
  队列；展开窗口可跨 bundle，使同一 packet 容纳 A 尾+B 头或连续多个小
  bundle（C3/C4）。
- **4-slot packet builder + 寄存 egress**：`pkt_valid/slot_vld/luop/
  macro_t/macro_ref` 全由寄存器驱动；槽 0 最老，有效槽 0..k-1 连续；
  每槽逐位复制所属 bundle `macro_t`（C5）；`macro_ref` 仅 packet 作用域：
  slot0=0，之后遇 `first=1` 递增，同 bundle 同值，且同步写回 luop
  `[173:170]`；`first/last/group_seq` 来自 mapper（C5 稠密 0..N-1）。
  满 4 槽或上游流结束即发；上游仍有关联 bundle 时等待补齐（不造成空洞/
  重排）。
- **stall/flush**：`pkt_valid && !pkt_ready` 时输出寄存器与内部状态稳定
  （不丢不重、不推进 group_seq）；`flush` 同拍组合门控 `pkt_valid=0`
  （C8.1），时钟沿原子清 DBQ/展开窗口/queue/输出（C8.2），flush 优先于
  stall（C8.4），多拍保持清零。
- **N>64 拒绝**：mapper `n_gt64` 时禁止装载/消费 DBQ 头并递增
  `mon_n_gt64`/`mon_violations`；按 §7.15 构造上界 N≤52 该路径不可达。
- **C13 可观测端口**：`mon_dbq_records/ops`、`mon_packets`、
  `mon_straddles`、`mon_uops`、`mon_flush_clears`、`mon_violations`、
  `mon_n_gt64`；TB 对其做边界断言（result 中可见）。

---

## 2 验证证据（精确命令、exit 码、FINAL 行）

工作目录：`/home/yanlu/m68k-c910`；`TMPDIR=/home/yanlu/gentmp/tmp`；
门禁日志目录 `/home/yanlu/gentmp/tmp/nwisa_d4_gate/`。

### 2.1 一键门禁（主门）

```bash
TMPDIR=/home/yanlu/gentmp/tmp core/tb/run_nwisa_d4.sh
# exit 0
```

输出（各步骤均 rc=0；日志见上述目录）：

```text
[d4] gen_map_desc           rc=0
[d4] golden_selfcheck       rc=0
[d4] directed_check         rc=0
[d4] lint_map               rc=0
[d4] lint_emit              rc=0
[d4] build_map              rc=0
[d4] build_emit             rc=0
[d4] build_chain            rc=0
[d4] corpus_golden/rtl/compare rc=0
[d4] map corpus   cases=368 fields=77408 mismatches=0 schema=0 inv_checks=10228
[d4] matrix_golden/rtl/compare rc=0
[d4] map matrix   cases=174 fields=8220 mismatches=0 schema=0 inv_checks=1505
[d4] directed_golden/rtl/compare rc=0
[d4] map directed cases=328 fields=21344 mismatches=0 schema=0 inv_checks=3160
[d4] emit_run               rc=0
[d4] chain_run              rc=0
[d4] worst_matrix           rc=0
NWDEC_D4_MAP FINAL bundles=869 ops=2174 pieces=3017 mismatches=0 errors=0
NWDEC_D4_EMIT FINAL packets=759 straddles=396 emitted_uops=3031 errors=0 violations=0
NWDEC_D4_INV FINAL checks=61093 violations=0
NWDEC_D4_WORST FINAL max_pieces_per_op=4 max_bundle_pieces=52 ceiling_ok=1
NWDEC_D4_GATE FINAL errors=0 failures=none
```

（MAP `bundles=869` = 368 语料 + 173 矩阵实跑 + 328 定向；`ops=2174`
canonical op 数；`pieces=3017` logical µop 数。）

### 2.2 Golden 差分（map stage，零 mismatch 门）

各 input 的命令（均可从 `*_compare.log` 复现）：

```bash
python3 core/tb/nwisa_golden_emit.py --input <IN> --output <GOLD> --stage map
python3 core/tb/nwisa_d4_rtl_emit.py --input <IN> --output <RTL> \
  --vvp $TMPDIR/nwisa_d4_gate/map_tb.vvp --tmp-dir $TMPDIR/nwisa_d4_gate
python3 core/tb/nwisa_compare.py --golden <GOLD> --rtl <RTL> --stage map \
  --mismatch-out <MISM> --report <REP>
```

结果（全部 exit 0，mismatch 文件 0 行）：

- 全量 368 例语料：`compare stage=map cases=368 fields=77408
  mismatches=0 schema_errors=0`；`NWDEC_D1_HARNESS FINAL cases=368
  schema_errors=0`；TB `invariant_errors=0 invariant_checks=10228`。
- DLC 矩阵 174 行（173 RTL frame，含 23 规则 reject 占位 + DLC-05 accept
  + DLC-15 compile 对齐）：`cases=174 fields=8220 mismatches=0
  schema_errors=0`；`FINAL cases=174 schema_errors=0`；
  `invariant_errors=0 invariant_checks=1505`。
- 定向 328 例：`cases=328 fields=21344 mismatches=0 schema_errors=0`；
  `FINAL cases=328 schema_errors=0`；`invariant_checks=3160`。

定向向量覆盖（`nwisa_gen_d4_directed.py`，全部 golden accept 实算生成）：

- 5 个 ALU op × .w/.d × {reg, ra imm, rb imm, both imm, guard p1,
  guard p31+imm, guard p0, dst r0, temp src}（90）；
- not .w/.d（reg/imm/guard/r0）；shift sll/srl/sra .w/.d（reg/单/双
  立即数/guard）；mul/mulh/mulhu/mulhsu .w/.d（reg/单/双立即数）；
  div/divu/rem/remu .w/.d（reg/单/双立即数）；
- carry add.c/adc/sub.c/sbc（reg/单/双立即数、cout p1/p2/p31、cin p0/p4）；
- pred pand/por/pxor/pnot/pmov（p0/p31）；cmp 10 cond × .w/.d reg + 单/双
  立即数；sel p0/p1 + 单/双立即数 + r0；
- ld/ldx 全 7 尺寸 + be/so/aq/rl/组合；st/stx 全尺寸 + rt 立即数物化/
  temp + modifiers；lr/sc .w/.d aq/rl/none；
- AMO 9 op × .w/.d + aq/rl + rd=r0 + 别名 rd=ra/rd=rt + temp rt；
- 分支 direct/neg/guard p0/p1/p31、间接 reg/temp/guard、call guard、ret；
- syscall/ebreak/fence/ifence/nop 及 serial 组合；
- D-half（强制 fmt9 O8 D2 X）：4 组 12-op bundle 覆盖 9 功能 × .w/.d、
  GPR/SIMM/双 SIMM 操作数；
- 最坏展开 13 条 `amoadd.d` bundle（N=52）。

### 2.3 Emitter 压力 / 定向 flush / fetch-exc

```bash
python3 core/tb/nwisa_d4_emit_run.py \
  --vvp $TMPDIR/nwisa_d4_gate/emit_tb.vvp --tmp-dir $TMPDIR/nwisa_d4_gate
# exit 0
```

日志输出：

```text
stress: inv_checks=39333 frames=869 bundles=869 uops=3017 packets=755
        straddles=393 flush_clears=0 bp_dbr=1245 bp_bf=1242
        max_rec=8 max_ops=32 errors=0
flush: held_straddle=True old_prefix_bundles=0 partial=False
       new_bundles=4/4 flush_cycles=40..41 flush_clears=1 errors=0
fetch_exc: bundles=3 errors=0
NWDEC_D4_EMIT FINAL packets=759 straddles=396 emitted_uops=3031 errors=0 violations=0
NWDEC_D4_EMIT_INV checks=42025 violations=0
```

要点：

- **压力流**：869 帧 = 328 定向 + 368 语料 + 173 矩阵实跑（含非法占位）
  全量经 D3→DBQ→mapper→packet 输出；`bundles=869` 与 golden 逐一逐字段
  （除 packet-scope macro_ref 按规则校验外）全等，uops=3017 与 MAP
  `pieces=3017` 吻合。
- **跨 bundle 打包**：`straddles=393`（压力）+3（flush/fetch）=396；每个
  packet 校验 slot0 macro_ref=0、之后仅 `first=1` 递增、同 bundle 同值且
  等于 luop 字段；每 bundle `macro_t` 逐槽逐位相等、`group_seq` 稠密、
  恰一 first/last（压力+flush/链式均 0 违例）。
- **stall 稳定性**：压力期周期 `pkt_ready=0` 窗口输出逐字段稳定保持
  （TB 逐拍 4 字段比较 + Python 复核）；无违例。
- **DBQ 容量/反压**：`max_rec=8`、`max_ops=32` 双账本均抵达上限；
  `bp_dbr=1245`（`dbr_valid&&!dbr_ready`）、`bp_bf=1242`
  （`bf_valid&&!bf_ready`）证明满队列反压贯通 D3→BFI 且释放后无丢失/
  重复（869 全发出，顺序全等）。
- **allocator seam**：压力流在 cycle 0 置 `meta_alloc_gnt=0` 至 cycle 12，
  Python 断言握手发射最早 cycle ≥12（无 ref 不发射）。
- **定向 flush（straddle+flush）**：`pkt_ready=0` 保持含 ≥2 bundle 的
  straddle packet；cycle 40–41 连续 flush（与 stall 同拍）；`pkt_valid`
  当拍/多拍恒 0，`flush_clears` 递增，held straddle 包整体丢弃无任何槽
  泄漏；flush 后新发 4 bundle 精确匹配 golden（`new_bundles=4/4`，
  无旧 bundle 孤儿 continuation）。
- **fetch-exc 占位**：3 例（header 已知 vec=2、header 未知 len=0 vec=3、
  fetch-exc 优先级高于非法 fmt vec=1）均输出单 `ILLEGAL/0xFF` uop +
  macro `exception_class=vec, exception_valid=1, inst_len=len,
  commit_kind=GROUP, CF=SEQ`。
- **非法/合法占位**：矩阵 173 实跑含全部 reject 占位，macro/uop 字段
  与 golden 全等（MAP 门覆盖）。

### 2.4 端到端链冒烟（D2 framer + D3 decode + D4 map/emit）

```bash
iverilog -g2001 -Icore/generated -o $TMPDIR/nwisa_d4_gate/chain_tb.vvp \
  core/rtl/ct_nwisa_fab.v core/rtl/ct_nwisa_fmt_lut.v \
  core/rtl/ct_nwisa_bundle_framer.v core/rtl/ct_nwisa_bfi_wrap.v \
  core/rtl/ct_nwisa_decode_core.v core/rtl/ct_nwisa_uop_map.v \
  core/rtl/ct_nwisa_uop_emit.v core/tb/tb_nwisa_chain_smoke.v   # exit 0

python3 core/tb/nwisa_d4_chain_run.py \
  --vvp $TMPDIR/nwisa_d4_gate/chain_tb.vvp --tmp-dir $TMPDIR/nwisa_d4_gate
# exit 0
```

输出：

```text
chain: rows=328 bytes=3308 beats=207 bundles=328/328 uops=544
       packets=136 straddles=113 errors=0
NWDEC_D4_CHAIN_FINAL bundles=328 packets=136 uops=544 straddles=113 errors=0
NWDEC_D4_CHAIN_INV checks=4175 violations=0
```

说明：把 328 条定向 bundle 的原始字节从 `BOOT_PC=0x80000000` 连续布局为
207 个 128-bit fetch beat（跨 16B line），经 D2 `ct_nwisa_bfi_wrap`
（FAB+framer+BFI）→ D3 `ct_nwisa_decode_core`（DBR）→ D4
`ct_nwisa_uop_emit`（DBQ+mapper+packer），在周期性 `pkt_ready` 反压
（13 周期中 2 周期 stall）下输出 136 个 packet / 544 logical µop /
328 macro，逐 bundle 每字段与 golden 链式期望（map stage）全等；
`straddles=113` 证明链式小/中 bundle 跨包持续发生；0 error/violation。

### 2.5 门禁/生成/自检/编译 lint 单独命令

```bash
python3 core/generator/nwisa_uop_map.py --check
# exit 0: nwisa_uop_map OK --check=1 json_sha256=c9c8c4c3...23123

python3 core/tb/nwisa_uop_map_golden.py --selfcheck
# exit 0: nwisa_uop_map_golden OK LUOP_WIDTH=202 MACRO_WIDTH=49
# （含新增 multi-op fault_slot 继承用例）

python3 core/tb/nwisa_gen_d4_directed.py --check
# exit 0: nwisa_gen_d4_directed OK --check=1 cases=328

verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP \
  -Icore/generated --top-module ct_nwisa_uop_map core/rtl/ct_nwisa_uop_map.v
# exit 0; 零 warning

verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP \
  -Icore/generated --top-module ct_nwisa_uop_emit \
  core/rtl/ct_nwisa_uop_emit.v core/rtl/ct_nwisa_uop_map.v
# exit 0; 零 warning

iverilog -g2001 -Icore/generated -o $TMPDIR/nwisa_d4_gate/map_tb.vvp \
  core/rtl/ct_nwisa_decode_core.v core/rtl/ct_nwisa_uop_map.v \
  core/tb/tb_nwisa_uop_map.v                                # exit 0

iverilog -g2001 -Icore/generated -o $TMPDIR/nwisa_d4_gate/emit_tb.vvp \
  core/rtl/ct_nwisa_decode_core.v core/rtl/ct_nwisa_uop_map.v \
  core/rtl/ct_nwisa_uop_emit.v core/tb/tb_nwisa_d4_emit.v   # exit 0
```

> 上述 lint 日志：`$TMPDIR/nwisa_d4_gate/lint_map.log`、
> `lint_emit.log`（Verilator 5.032，零 `%Warning`/`%Error`）。

---

## 3 展开矩阵与最坏上界证明（§7.15 / R24）

脚本 `core/tb/nwisa_d4_matrix.py` 输出（exit 0）：

```bash
python3 core/tb/nwisa_d4_matrix.py
# op_inventory_entries=95 p_max=4 max_ops_per_bundle=13 N_max=52 group_seq_capacity=64
# observed vectors=869 max_pieces_per_op=4 max_bundle_pieces=52 max_group_seq=51
# NWDEC_D4_WORST FINAL max_pieces_per_op=4 max_bundle_pieces=52 ceiling_ok=1
```

| 操作类 | 最坏 piece 数 | 形状（§7.15） |
|---|---:|---|
| AMO 9 op × .w/.d | **4** | load-old(LD_AMO)→ALU-new→store-new(ST_AMO)→MOV rd=old(COPY LAST) |
| ALU/shift/mul/div/carry/cmp/sel（含 D-half） | 2 | 双立即数：物化 ADD(SCRATCH) + 消费者 |
| st/stx（rt 立即数/literal） | 2 | 物化 rt 到 SCRATCH + ST(src2=SCRATCH) |
| not/pred logic/ld/ldx/lr/sc/branch/sys/bar/ nop | 1 | 单 piece（无 decoder-side fence piece） |

- 95 个 allocated mnemonic/size 条目全部分类（无未归类 mnemonic）。
- `p_max = 4`（由 AMO 决定）；`max_ops_per_bundle = 13`；
  `N_max = 13 × 4 = 52 ≤ 64`（`group_seq` 6-bit 余量 12）。
- 经验交叉校验：869 个向量中实测 `max_pieces_per_op=4`、
  `max_bundle_pieces=52`（定向 `worst.13amo_n52` 13×AMO 实际通过 D3→
  D4 全链）、`max_group_seq=51`。
- RTL/TB 断言：mapper 输出 `n_gt64`（N>64）；map TB 断言
  `n_pieces ∈ [1,52]` 且 `group_seq/first/last` 合法；emit TB 每拍断言
  `mon_n_gt64==0` 且 DBQ `m_n_gt64` 阻止装载并计入 violation；`run_*`
  全流程 `n_gt64=0`、`violations=0`。

---

## 4 不变量验证汇总（§9.7 D4）

`NWDEC_D4_INV FINAL checks=61093 violations=0`：

- map TB（3 次运行）14893 checks：每帧 N≤52/非零、`group_seq` 稠密、
  恰一 first/last、macro_ref、非法单占位；`invariant_errors=0`。
- emit TB：`stress 39333` + 其它场景 checks = 42025：flush 当拍/
  多拍 valid=0、slot 有效前缀/连续、macro_ref 包作用域/上限、stall
  逐字段稳定保持、DBQ record≤8/op≤32、monitor violation/N>64 为 0。
- chain TB 4175 checks：packet 前缀、macro_ref slot0=0、握手统计、
  链式 DBQ 边界/违例 0；Python 逐 bundle golden 比较 0 error。
- 定向 corner：straddle+stall+flush 同拍 + 多拍 flush
  （`held_straddle=True`、`flush_cycles=40..41`、`flush_clears=1`、
  无旧 continuation）；DBQ 满载反压（`bp_dbr=1245`、`bp_bf=1242`、
  `max_rec=8`、`max_ops=32`）；allocator grant 撤销期间零发射；
  fetch-exc 3 变体。

---

## 5 延迟项登记（Deferred / 未主张）

按契约 §10.4 独立 harness 可先行，以下依赖 Pass 3/4/5/6/7，**本 lane
明确未实现、不主张**（对应 D4 FINAL 行 `NWDEC_D4_DSTPREG` 未执行）：

| 项 | 阻塞依赖 | 本 lane 处置 |
|---|---|---|
| C910 vendor IFU/BJU/预测真实集成、pcfifo 全宽 PC/长度/offset、shadow/parallel/switch 构建矩阵与 C12 legacy 4-slot IR 控制同拍对齐 | Pass 3（PC/长度/offset 泛化）+ Pass 5（guard/BJU）；D4 ID/IR ifdef 接线协调 | 未实现；独立 D2+D3+D4 链式冒烟已覆盖 BFI→DBR→packet 数据语义 |
| `isa_meta_ref` allocator 表/回收/核心记录+512-bit sidecar 写入存储、Macro ROB/GROUP/中断边界、`macro_ref` 跨拍 macro 聚合 | Pass 4（R2-S6；sidecar 原始字节需更上游提供，DBR 不含 raw bytes） | 已实现 request/grant seam 与 ref 传播（TB stub grant）；表/回收/sidecar/Pass4 聚合 deferred |
| PRED RAT/PRF、64-GPR/TEMP/SCRATCH 物理 temp 池、BJU guard、MERGE64/MERGE_W32 执行语义、谓词 pair 物理分配 | Pass 5 | 仅产出逻辑字段；映射字段差分已零 mismatch |
| `.be/.so` 执行、`ldx/stx` 无缩放与 C910 动态偏移等价性核对、`.aq/.rl` 逐 op LSU/commit 排序、AMO/LR 对齐、SC `dst_preg` 物理 tag 侧信道 / switch 三字段 legacy 保持及 mutation 专项 | Pass 6（§7.6/§7.8/§7.13 INTEGRATION4-CONTRACT §8） | decoder 仅产属性/字段（无 decoder-side fence/SC tag）；`NWDEC_D4_DSTPREG` deferred，**未主张** |
| trap/异常/返回点/CSR/mtval/特权、运行时同步陷入、C910 cause↔EXC_CLASS 映射 | Pass 7（+Pass 3/7 取指异常） | decoder 期字段已按 OQ-9/OQ-12 产出（syscall/ebreak 不置 decoder exception）；执行/系统语义 deferred |
| `ci/baseline` / `ci/floor` / shadow/parallel/switch 回归 | orchestrator 未指派；本 lane 未改默认 RV64 既有文件（除授权 golden D1 自检文件），新文件不进入默认构建 | **未运行（如实）**；默认 RV64 构建逐位不变不受新文件影响；无默认 netlist 改动声明 |
| `NWDEC_D4_DSTPREG FINAL` | 同上 Pass 3/4/6 | 跳过（deferred），不伪造 FINAL |

---

## 6 文件清单 / diff 声明（不 commit）

本 lane 新增/修改：

```text
M core/tb/nwisa_uop_map_golden.py      (授权缺陷修复 + multi-op selfcheck，+22 行)
?? core/generator/nwisa_uop_map.py
?? core/rtl/ct_nwisa_uop_map.v
?? core/rtl/ct_nwisa_uop_emit.v
?? core/tb/nwisa_gen_d4_directed.py
?? core/tb/nwisa_d4_directed.jsonl     (gitignore *.jsonl，需 force-add，已生成)
?? core/tb/tb_nwisa_uop_map.v
?? core/tb/nwisa_d4_rtl_emit.py
?? core/tb/tb_nwisa_d4_emit.v
?? core/tb/nwisa_d4_emit_run.py
?? core/tb/tb_nwisa_chain_smoke.v
?? core/tb/nwisa_d4_chain_run.py
?? core/tb/nwisa_d4_matrix.py
?? core/tb/nwisa_d4_gate.py
?? core/tb/run_nwisa_d4.sh
?? core/rtl/NWDEC-D4-REPORT.md
```

工作树中其他 lane 的既有未跟踪/修改文件（`ci/p2a/*`、`smart_run/tests/cases/*`）
与本 lane 无关，未触碰。所有改动未 commit。

---

## 7 偏差/风险注记

1. **D1 golden fault_slot 修复**：唯一授权范围外文件修改，详见 §1.3；
   除此之外无任何 golden/表/语料/D2/D3 文件改动。
2. **D-half 编码载体**：测试用 `fmt="fmt9"` 强制 12-op bundle 使尾部 4 操作
   落入 D slot（form=1 COR），确保 9 个 D 功能 × .w/.d、GPR/SIMM/双 SIMM
   全部进入实测 golden diff（零 mismatch）。
3. **DBQ 配置**：实现取 8 records / 32 op slots（契约下限 6/30，推荐
   ≥8/≥32）；占位 macro 按 0 canonical op 槽计费；最大观测正好顶满
   8/32，已验证反压链路。
4. **sidecar raw bytes**：契约 §6.11 的 512-bit 原始字节旁表需 raw bundle
   字节，D3 DBR 接口未携带 raw bytes；本 lane 实现 allocator 请求/授予
   seam 与 ref 传播，core record/sidecar 写入留待 Pass 4/D3 提供 raw 路径
   的集成项（登记于 §5），不虚构存储实现。
5. **UI/TB 语法**：RTL 全部 Verilog-2001 + Verilator 5.032 零 warning；
   TB 按既有 `iverilog -g2001` 模式（事件数组/文件 I/O，不含 SV 结构）。
6. **`nwisa_d4_directed.jsonl`**：因仓库 `.gitignore` 的 `*.jsonl` 规则
   默认被忽略，文件已实际写入磁盘（328 例，generator `--check` 通过）；
   提交时按 D1 先例由 orchestrator force-add。
