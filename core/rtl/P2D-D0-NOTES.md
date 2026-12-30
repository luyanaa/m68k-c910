# P2D-D0 过程注记（NWISA Decoder 契约冻结 lane D0）

> 状态：D0 lane 交付伴随注记（**v1.1，2026-12-31 已应用 oracle round-2
> ADJ §8 回写**；原 2026-12-30 v1.0）。本文件记录：
> 1) 对 ADJ（`doc/arch/nwisa/decoder-arch-adjudication.md`，commit 8f2850b）
>    的逐项解释决定；
> 2) STOP-and-report 清单（**round-2 已全部关闭，§2 为历史记录**）；
> 3) oracle 问题候选与未决观察（**round-2 已裁决，§5 为最终应用记录**）。
> 本 lane 只写：
> - `core/rtl/NWISA-DECODER-CONTRACT.md`（绑定契约）
> - `core/rtl/P2D-D0-NOTES.md`（本文件）
> 不写 RTL、不改 `uisa_spec.py`/golden/catalog/spec、不 commit。

---

## 0. 完成度自评

| 契约章节 | 状态 | 说明 |
|---|---|---|
| §1 范围与排序 | ✅ 完整 | 逐元素追溯 ADJ §2.8.x；阶段 1 门禁全部列出 |
| §2 BFI | ✅ 完整 | 信号表/字节序/握手/flush/redirect/fetch-exc 编码/特例 len=0/实现中立性；含 `[D0-FREE]` 端口与协议解释 |
| §3 FAB + framer | ✅ 完整 | 容量下限/推荐、syllable 组装、定界算法与长度表、跨行/跨页/异常/回压/LBUF tie-off |
| §4 解码核心 + DLC 矩阵 | ✅ 完整（23 条逐条） | 硬件/编译期/信任边界逐条追溯 ADJ §2.5；含占位 µop 全字段、DLC-05 正向门、rule_id 精确门、优先级顺序、全 bundle 扫描要求、COR/DBR 字段与宽度 |
| §5 DBQ + 发射 | ✅ 完整（C1–C14 逐条） | DBR/DBQ 容量、straddle、macro_t 逐位复制、group_seq、flush/stall、macro_ref 作用域、时序隔离/寄存要求 |
| §6 uISA v0.3 diff | ✅ 完整（round-2 已回写） | attributes/inst_len/fault_slot/IMM_W/MERGE64/**MERGE_W32=9**/新 FN/cond/GROUP/**SCRATCH_INT=9**/STORE_DATA 保留无 FN/isa_meta 记录与 sidecar、RV64 nil 证明、重生成门；原 STOP-S3 已关闭（§6.5/§7.13） |
| §7 映射规范 | ✅ 完整（round-2 已回写） | 全部冻结 op 已逐类映射表（含 D-half/AMO 4-piece/LR/SC/carry/cmp/sel/branch/load/store/nop/sys/fence）；双立即数物化 + `SCRATCH_INT`；`STORE_DATA` 保留无 FN；最坏展开 **p_max=4/N_max=13×4=52≤64**（无 decoder fence） |
| §8 PC/分支/预测 | ✅ 完整 | PC_W、direct offset、call/ret、CF 输出、预测 hint-only 重定义、Pass3 PIN-1..6 |
| §9 验证架构 | ✅ 完整 | 三信道差分适配、表驱动流、DLC 23 矩阵格式、语料复用、字节确定、FINAL 证据格式、结构断言 |
| §10 Lane 结构 | ✅ 完整 | D1–D4 + U0（2d-A 后）写域/验证归属/证据/依赖边 |
| §11 边界与风险 | ✅ 完整（24 项，round-2 更新 R8–R13/R14–R16/R24） | 含 flush 角、DBQ ≥6/≥30、straddle+flush、fetch-exc、DLC-05、sentinel/空槽、DLC-01 framing halt、DLC 优先级、isa_meta 0/1..255、p_max=4/52 等 |
| §12 Round-2 关闭索引 | ✅ | STOP-S1..S6 全部 CLOSED；OQ-7..13 APPLIED；无开放阻断 |

**结论（round-2 后）**：STOP-S1..S6 全部由 oracle round-2 裁决关闭，
OQ-7..OQ-13 全部确认/否决并已回写；契约 v1.1 可支撑 D1–D4 与 U0 完整
执行，**无开放阻断项**。历史问题与最终处置见 §5。

---

## 1. ADJ 解释决定登记（D0-level）

> 每项给：决定、依据（ADJ 条款/冻结 spec/必要 RTL 约束）、为何是
> 解释而非语义重开。契约正文均有对应 `[D0-FREE]` 标注。

### I-01 新 FN 数值钉死（ADJ §5 只给区间/原则）
- **决定**：`INT_ALU`：`NOP=0x17, NOT=0x18, ADD_C=0x19, ADC=0x1A,
  SUB_C=0x1B, SBC=0x1C`；`CMP_TEST/CMP=0x60`；`PRED_OP`：
  `PAND=0xF0, POR=0xF1, PXOR=0xF2, PNOT=0xF3, PMOV=0xF4`。
- **依据**：ADJ §5 表格逐项点名“NOP、NOT、ADD_C、ADC、SUB_C、SBC”
  （建议 0x17..0x1C 或 D0 分配空位）；CMP=0x60；PRED_OP 建议
  0xF0..0xF4 避开 0xFF ILLEGAL_OP；`uisa_spec.py` 现状 INT_ALU
  0x00..0x16、CMP_TEST 0x60..0x6F 空、PRED_OP 0xF0..0xFE 空。
- **冲突校验**：断言无重复、避开已用/0xFF；全部加法。

### I-02 CMP cond 编码 6..9 顺序
- **决定**：`LE=6, GT=7, LEU=8, GTU=9`；既有 `EQ=0,NE=1,LT=2,GE=3,
  LTU=4,GEU=5, AL=14,NV=15` 不变；10..13 保留。
- **依据**：ADJ §2.4.4“在保留码位分配 LE/GT/LEU/GTU”；ADJ 未指定
  6..9 内部顺序；`uisa_spec.py COND` 中 6..13 保留。属 D0 数值钉死。

### I-03 `RESULT_MODE MERGE64=8`
- **决定**：取空闲值 8；9..15 保留。
- **依据**：ADJ §2.4.5“MERGE64=8（或 D0 指定空闲值）”；现状 0..7 已
  用（`uisa_spec.py RESULT_MODE`）。`.w` 与 W32 的组合问题已由 round-2
  裁决以 `MERGE_W32=9` 显式解决（§5；现 §6.5/§7.13）。

### I-04 attributes 位与布局
- **决定**：`[12]=PREDICATED, [13]=BE, [14]=SO, [15]=reserved(0)`；
  `attributes` 原位 12→16 bit（低 12 位偏移/语义不变）；逻辑布局在
  末尾追加 `fault_slot[3:0]`（保持既有字段偏移不变）；`imm` 按 profile
  参数化为 32(RV64)/64(NWISA)。
- **依据**：ADJ #8/§2.4.5/§5；ADR“低位分配不动/加法扩展”；D0 追加
  位置保证 RV64 既有偏移不变（§6.4 精确偏移表已给）。

### I-05 BFI `bf_fetch_exc_vec[4:0]` 编码
- **决定**：直接采用 uISA `EXC_CLASS` 的取指类枚举值：
  `1=FETCH_ACCESS, 2=FETCH_PAGE, 3=FETCH_MISALIGNED`；0/4..31 保留
  （vld=1 时协议违例）。C910 cause→枚举映射由 D2 wrapper/Pass3/7 对齐。
- **依据**：ADJ §2.7 BFI 只声明“取指异常向量（映射到 macro
  exception_class）”，未给数值；ADJ §3.3 明确 `FETCH_ACCESS/PAGE/
  MISALIGNED` 映射；`uisa_spec.py EXC_CLASS` 已有 1/2/3。D0 选 ISA
  中性枚举避免 C910 向量语义泄漏进 BFI（满足实现中立性）。
- **未决/风险**：C910 实际 `ID_EXPT_VEC[3:0]` 只有 4 bit 且 mcause 数值
  混编（recon §3.1/rtu-lsu-cp0-inventory），D2 需按 Pass3/7 的 cause
  表做映射；若 oracle 希望 BFI 直接携带 C910 向量而非 EXC_CLASS，需
  BFI 版本变更（记录为 oracle 候选 OQ-8）。

### I-06 BFI `bf_len_bytes=0` 双特例与字节序
- **决定**：正常 frame `len∈8..64` 且必须等于 fmt 表定长度；`len=0`
  仅：(a) DLC-01 不可定界特例（`fetch_exc_vld=0`，`bf_data[31:0]`
  = header 字，producer halt）；(b) fetch-exc 且 header 未知
  （`fetch_exc_vld=1`，`bf_data` 无关）。`bf_data` 字节 k 位于
  `[8k+7:8k]`；≥len 位 don't-care 且 D3 不得使用。
- **依据**：ADJ §2.7“bf_len_bytes 8..64（非法 fmt 特例见 C2）”、
  C2“inst_len=0”；§2.2 与 `decoder.py` 小端字节序一致性推导。

### I-07 `bf_redirect_*` / `flush` 参与关系
- **决定**：decoder 不消费 `bf_redirect_vld/pc`；其状态只由 `flush`
  清除。producer 在 redirect 时丢弃陈旧 frame 并从 redirect PC 重启；
  任何改变取指流的 redirect 需伴随使陈旧 frame 不可被 consumer 接受的
  `flush`；redirect PC 非 4B 对齐时 producer 发 `len=0,
  vec=FETCH_MISALIGNED` frame 并 halt 等下一次 redirect/flush。
- **依据**：ADJ §2.7 只列信号名与“顺序保证：重定向时 producer 丢弃
  陈旧 frame、从 redirect PC 重起；consumer 见 flush 按 C8 清 DBQ/
  发射”。ADJ 未 pin 周期关系；D0 取可实现且与 A/B 兼容的最简协议。

### I-08 非法占位 µop/macro 全字段零值默认
- **决定**：见契约 §4.5 表：`operand_size=B8(0)`、`result_mode=NONE(0)`、
  `attributes=0`、`imm=0/NONE`、`pc_src=0`、`fault_slot=0`、
  `control_flow_kind=SEQ`、`serial_before/after=0`、`inst_len` =
  `bf_len_bytes`（fmt 有效）或 0；取指异常占位 `exception_class=
  FETCH_*`、`dlc_rule=0`；格式非法 `exception_class=ILLEGAL(4)`、
  按 §4.7 规则 id。`first=last=1, group_seq=0, macro_ref=0,
  commit_kind=GROUP`。
- **依据**：ADJ C2 明确列出的字段（op_class ILLEGAL/function_id
  ILLEGAL_OP/src/dst/pred invalid/first=last=1/group_seq=0/
  macro_ref=0/commit_kind=GROUP/exception_class=ILLEGAL/
  exception_valid=1/inst_len=bf_len 若 fmt 有效）；未列字段的零值/
  默认值由 D0 填充为确定性约定（`operand_size/result_mode` 参考
  ADJ §3.7 NOP 的“NONE 默认或 B64”原则取默认）。

### I-09 取指异常 vs 格式 DLC 与 fmt 无效组合
- **决定**：`bf_fetch_exc_vld=1` 时 D3 不扫描 DLC、不读 `bf_data`
  （不校验 `bf_pc` 对齐）；`bf_len_bytes`：header 已得且 fmt 合法 =
  表定长度，否则 0；占位 macro `exception_class=FETCH_*`、`illegal=1`、
  `dlc_rule=0`、`restart` 行为按 C2/§4.5。
- **依据**：ADJ C2“取指异常优先于格式 DLC…不执行/不报告格式 DLC…
  inst_len=bf_len（若 fmt 有效）”；header 未知时的 len/数据未明，D0
  选 0/ignore。

### I-10 `macro_t.control_flow_kind` 推导与 trap 表示
- **决定**：bundle 含唯一 CF op → 该 op 的 CF_KIND；否则含 trap
  （syscall/ebreak）→ `TRAP(8)`；否则 `SEQ(0)`；CF+trap 同 bundle 时
  CF_KIND 优先。`syscall/ebreak` 的 decoder 期 `macro_t.exception_class
  =NONE`、`exception_valid=0`（不是 decoder ILLEGAL）；其同步陷入由
  SYSTEM µop/执行侧/Pass7 触发（运行时返回点=下一 bundle 入口/分支
  目标，§8.2/§6.11）。
- **依据**：ADJ §3.3 把 decoder 期 exception 权威限定为 ILLEGAL 与
  FETCH_*；“运行时故障可经 macro 汇总或执行 pipe expt 路径，但提交
  侧以 macro 为裁决单元”。`CF_KIND` 枚举已有 TRAP=8。ADJ 未明言 CF+
  trap 的 macro CF_KIND 优先级，D0 取 CF 优先（返回点仍按 SPEC
  §13.7(iii)）。

### I-11 `commit_kind=GROUP` 统一 + serial 位策略（ADJ 文本张力）
- **决定**：所有 NWISA macro（含 fence/syscall/ebreak/非法占位）一律
  `commit_kind=GROUP`；序列化经 `macro_t.serial_before/after` 表达；
  D4 默认对含合法 fence/ifence/syscall/ebreak 的 bundle 置
  `serial_before=1, serial_after=1`，否则 0；`COMMIT_SERIAL` 不用于
  NWISA，`COMMIT_NORMAL` 不用，`ATOMIC/ASSIST` 保留。
- **依据**：ADJ #1/§2.2 要求统一 GROUP 与 bundle 原子提交；同段又有
  “`COMMIT_SERIAL` 仅在需要时用于 fence/ifence/syscall/ebreak 等
  （D4 映射表决定 serial_before/after 位）”。D0 解释为 commit_kind
  保持 GROUP、serial_before/after 承载序列化（避免 fence bundle 失去
  GROUP 原子边界）。**round-2 OQ-7 已确认**（§5；契约 §6.9 已去除
  待确认标记）。

### I-12 DLC 多违规优先级 = `decoder.py` 实现检查顺序
- **决定**：冻结 `decoder.py` 的检查顺序为 RTL 优先级（契约 §4.7 列出
  摘要：header fmt→reserved→按槽序 sentinel/opcode 等→逐 operand→
  扫描后 trailing/unref/empty/grp/CF/trap）；期望 rule_id 一律由 D1
  调用 `decoder.py` 对精确字节串实算；D3 按此顺序实现。
- **依据**：ADJ §2.5“RTL 输出 rule_id 与 golden decoder.py 精确一致
  （含 DLC-05 accept 正向与非法路径）”。多违规的先后在 ADJ 未单列，
  但 golden 已唯一确定（raise 顺序）；D0 将其文档化。

### I-13 映射规则中的若干默认选择
- **决定**（均标 `[D0-FREE]`/§7）：
  - `.w` 运算统一 `operand_size=B32` + `result_mode=W32`；`.d`
    `B64` + `NONE`；
  - load 符号/零扩展：无 u → SEXT，u → ZEXT，ld.d → NONE；
  - `lr.w` → W32，`lr.d` → NONE；`sc` → `result_mode=NONE`（成功标志
    0/1），`.w/.d` 用 operand_size；
  - `nop` → `operand_size=B8`、`result_mode=NONE`、`imm_kind=NONE`、
    src/dst/pred invalid；
  - `sel` 真选 `src0`（ra）、假选 `src1`（rb）；`pred_src`=pq、
    `PREDICATED=0`、pq=p0 保留 vld=1；
  - carry：cout 入 `pred_dst`、cin 入 `pred_src`（p0 合法 vld=1）、
    `PREDICATED=0`；
  - `pred` 逻辑目标入 `pred_dst`（p1..p31）、源走 `src0/src1
    class=PRED`、`dst` invalid；
  - `cmp`：`pred_dst`=偶基、`dst` invalid、cond 入 `attributes[3:0]`；
  - `ret`：显式 `src0=INT r31 vld=1`、CF_KIND=RET、`pc_src=1`；
  - `jmp` 直接→JMP、间接→JMPR、call→CALL+dst r31；`CALLR` 不用；
  - guard p0/无 guard 规范化 `PREDICATED=0, pred_src.vld=0`；
  - branch 直接偏移入 `imm[31:0]`（signed byte，sext 至 imm 宽）；
    indirect/ret `imm_kind=NONE`；
  - `ldx/stx`：`attributes[10]=INDEXED`、src0=base、src1=index、
    imm=0/NONE、`ext_func=0`（无缩放）；
  - `.be→attr[13]`、`.so→attr[14]`、`.aq→attr[4]`、`.rl→attr[5]`，
    全 piece 复制；`.so` 不追加 fence；
  - AMO FN 复用既有 9 个 INT_ALU FN（SWAP/ADD/AND/OR/XOR/MIN/MAX/
    MINU/MAXU）；原 3 piece 顺序 + shared fence 已由 round-2 改为
    **4 piece（load-old→ALU-new→store-new→MOV rd=old）+ 0 fence**（见 §5）。
- **依据**：ADJ §2.4.4 判别表、§3.1/§3.2/§3.6/§3.7/§5、§6 映射目标
  与 SPEC §16.4；未定默认值属字段放置/平凡默认，不改变语义。

### I-14 AMO shared fence 语义与属性并存的解释（**round-2 OQ-13 已否决/删除**）
- **历史决定（已被推翻）**：aq/rl 属性保留在所有 piece；曾设 D4 每
  bundle 至多一前一后各 1 个 shared `BARRIER/FENCE`（41 上界）。
- **round-2 终裁（§5/OQ-13）**：**删除** shared 首尾 fence 机制；首/尾
  fence 不约束 bundle 内 aq/rl 与同 bundle 其他访存顺序，语义不足；
  D4 对 `.aq/.rl` 一律生成 **0** 个 decoder-side fence piece；属性
  `attributes[4]/[5]` 为唯一载体并复制全部 piece；Pass6 LSU/commit
  按属性实现每 op 排序（含 bundle 内）。显式 `fence/ifence` 仍映射
  `BARRIER/FENCE(FENCE_I)` 不变。

### I-15 DBQ 占位计费与容量（**round-2 S5 已更新**）
- **历史决定（已更新）**：原取 ≥4 record/≥26 op 字面下限。
- **round-2 终裁（§5/S5）**：下限修正为 **≥6 record 且 ≥30 canonical
  op 槽**（覆盖 2×13+4×1=30 op / 6 record）；推荐 ≥8 record/≥32 op 槽；
  占位 macro 占 1 record、按 0 canonical op 计（实现可 max(N,1) 保守）；
  D2 报告 record/op 双账本。

### I-16 `isa_meta` sidecar 用法（**round-2 S6 已补齐 ref 域/生命周期**）
- **决定**：核心记录字段/宽度冻结（契约 §6.11）；sidecar 为
  `raw_bytes[511:0]`，有效长度取核心记录 `bundle_len`，≥len 字节写 0
  于 decode（无单独 valid_len 字段）；写一次、冷读；可选/可配置冷
  RAM；与核心记录共用同一 `isa_meta_ref`。
- **round-2 S6（§5）**：`ref=0` 保留无效（RV64 兼容），有效 1..255；
  D4/宏形成时（首个 µop 发射前）申请/分配并写核心记录+sidecar；
  Pass4 唯一回收（commit/retire/flush）；表满反压不得重用；>255 在飞
  宏需升版扩宽。

### I-17 `PREDICATED` 与 `.w` 结果模式（**round-2 S3 已关闭**）
- **历史问题**：单 `result_mode` 不能兼表 MERGE64 与 W32 符号扩展。
- **round-2 终裁（§5/S3）**：新增 `RESULT_MODE.MERGE_W32=9`；`.d`→
  B64+MERGE64(8)；`.w`→B32+MERGE_W32(9)；非法组合 `MERGE64+B32`/
  `MERGE_W32+B64` 断言拒绝（§6.5/§7.13）。

### I-18 `.so/.be` 与 Pass6 门
- **决定**：decoder 仅输出属性位（+`DLC-10/16` 检查）；D4 不生成
  额外 fence/barrier；Pass6 落地前端到端对含 `.so/.be` 访存按
  D4/D5 策略未支持/陷阱（不得错当 LE/弱序执行）；`ldx/stx` 属性化
  无缩放，D4 核对既有 C910 indexed 动态偏移等价性，否则登记 Pass6。
- **依据**：ADJ #10/§3.2、#16/§3.6。

### I-19 BFI clk/reset 端口与 valid/ready 无环
- **决定**：契约表补 `clk`/`cpurst_b`（标记 `[D0-FREE]`）；valid 不得
  等 ready；ready 不得组合依赖 valid；单 frame 顺序。
- **依据**：ADJ BFI 骨架未列时钟/复位（仅列数据/流控），RTL 必需；
  valid/ready 无死锁是接口可实现的必要协议约束。

### I-20 证据格式与 FINAL 行
- **决定**：各 lane 报告 `core/rtl/P2D-<lane>-REPORT.md` +
  `NWDEC_<LANE> FINAL ...` 行格式（契约 §9.6）；沿用 `INTEGRATION4`
  FINAL 先例风格（`UISA_P2CDET FINAL ...`）。
- **依据**：任务/ADJ §9“证据链”要求与 2c 先例；ADJ 未给具体字符串，
  D0 钉死以便自动 grep 门。

---

## 2. STOP-and-report 清单（ADJ 缺口/不自洽；需 orchestrator/oracle）

> **Round-2 状态（2026-12-30）**：本节 STOP-S1..S6 与 OQ-7..OQ-13 已由
> oracle round-2 裁决（`decoder-arch-adjudication.md` §8）**全部关闭/
> 确认**，并已回写契约 v1.1。**以下为历史记录**；最终处置、应用决定与
> 契约回写位置见本文件 §5（Round-2 裁决应用记录）。当前**无开放 STOP
> 项、无阻断项**。


> 每项：证据/来源、为什么是缺口、对 lane 的影响、可选方案与建议。
> D0 契约正文不作语义臆造，只在可写处冻结形状/字段并标注依赖。

### STOP-S1（**历史记录—round-2 CLOSED**）多立即数/literal 源操作数无承载

- **事实**：
  - 冻结编码的 `o_operand_schema` 允许 ALU/shift/mul/div/cmp/sel 的
    **两个源操作数位置**各自为 `SIMM` 或 `LITREF`（例如 `add` 的 ra/rb
    allowed=`GPR,TEMP,SIMM,LITREF`；`golden_decode_tables.json`
    opcode_table_256 / `catalog_draft._o_operand_schema`；
    `nwisa_spec.py` `_gpr_src` 用 `KINDS_SRC`含 IMM/LABEL）。
  - `st` 的 `rt`（KINDS_SRC）与 mem offset（SIMM/LITREF）也可**同时**
    为立即数/literal；`sel` 的 ra/rb 同；`cmp` 的 ra/rb 同。
  - `logical_uop_t` 只有**单个** `imm` 字段（NWISA profile 64-bit）与
    src0/1/2 寄存器引用（`uisa_spec.py:247-263`）；无第二立即数通道；
    `imm_kind` 只有 NONE/INLINE/POOL（POOL 是 macro/Assist 旁表，非
    per-slot 多值，且 ADJ #8 明确 NWISA 不走 POOL 热路径）。
  - ADJ §6 映射目标/§2.2 的最坏展开把 ALU/shift/mul/div/cmp/sel 归为
    “1:1 类 ≤1 µop”，未讨论双立即数源；ADL §5 diff 也未增加字段。
  - 这是**格式上合法可编码**的操作（DLC-19 只查类别合法性，不会拒
    “两个立即数”），decoder 必须解码并映射；D4 不能用“忽略第二个”
    或“假装不存在”。
- **影响**：D4 对这类合法 bundle 的映射未定义；最坏展开/ceil 证明需
  纳入（若需 1 个 materialization piece，则 ALU 类 2 piece，但
  `13×3+2=41` 上界仍成立——见 STOP-S2 的 scratch 载体依赖）。D3/DLC
  解码与字段输出不受影响（D3 必须正确解出两个 immediate 到 COR 的
  `opnd[0..2].imm`）。
- **候选方案（未选，待 oracle）**：
  1. 定义**内部 TEMP 物化**：为首个立即数生成 1 个 `INT_ALU/LI` 或
     `LUI` materialization µop 写入隐藏 temp（见 STOP-S2 的 temp 分配
     前置），原 ALU 以该 temp 为源；展开 +1 piece。
  2. 扩展 logical µop 第二立即数字段或改为多 imm 通道（写入 §6 diff，
     但会影响宽度/views/generator；正交性需重新验证）。
  3. 在 checker/encoder contract 层禁止“同 op 双立即数源”（但 decoder
     仍会收到这类合法格式 bundle；若 encoder 永不产生，decoder 仍需
     行为定义——至少不能死锁/静默错；可能需要定义为 decoder 侧
     “检查器信任”不拒但映射不支持，风险大；更可能需方案 1/2）。
  4. 利用 `POOL`/旁表 multi-imm 机制（ADJ NWISA profile 明示不走 POOL，
     不推荐）。
- **建议**：优先方案 1 + STOP-S2 的“内部 temp 索引/容量”裁决（逻辑
  `REG_INDEX_W=6` 有空间，但 Pass5 TEMP slice 契约需扩展）；同时在
  `uisa_spec` 注释/checker 文档记录规范化责任（但 decoder 行为必须
  定义）。**若 oracle 选 1，建议在契约升版把 materialization piece
  纳入 §7.2/最坏表并明确其 `fault_slot`/`group_seq` 继承与顺序。**

### STOP-S2（**历史记录—round-2 CLOSED**）µop 展开缺内部 scratch 寄存器载体

- **事实**：
  - ADJ §3.1 冻结 AMO 映射 = `LOAD/LD_AMO`（load-half）+ 既有
    `INT_ALU` 某个 AMO FN（ALU）+ `STORE_ADDR/ST_AMO`（store-half）；
    `LD_AMO` 写回 `rd` 的语义是**旧值**（AMO 架构结果），ALU 的结果
    **新值**不能被 `rd` 覆盖，`ST_AMO` 需要 `new` 作为 store 数据源
    （既有载体 `STORE_ADDR/ST_AMO` 把 store data 放 `src2`：
    `ADAPTER-PORTS.md:169-171`、`GOLDEN.md` slot roles）。
  - 传统 C910 split_long 用**隐藏寄存器 index 32（reg32）**承载 ALU
    新值并把 amostore 的 data source 指向 reg32
    （`C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_id_split_long.v:1318-1326,
    1343-1348,1356-1408` 附近；amoalu dst_reg=6'd32，amostore
    src1_reg=6'd32）。
  - ADJ §2.4.3 明确 **NWISA 配置退役 reg32 占用的第 33 项**，`@n` 用
    独立 TEMP slice：**逻辑 16/bundle（@0..@15，write-once，
    class=TEMP_INT idx0..15 1:1 无转换表）**，Pass5 维护当前 bundle
    的 16 项 @n→物理 temp tag 映射；**没有**定义 decoder 内部 scratch
    的额外逻辑索引/物理 temp。
  - `logical_uop_t` `REG_INDEX_W=6`（0..63）物理上可放更多 idx，但
    RegisterModel 合同只有 idx 0..15；NWISA `@n` 可被用户占用所有
    16 个槽且 write-once，decoder 不得借用（会与用户 @n 冲突/违反
    write-once 与架构可见性假设）。
  - 同样，STOP-S1 的 materialization 也需要隐藏 temp 目标。
- **影响**：D4 AMO 3 piece 的 ALU→store 数据流无法在逻辑 µop 字段上
  闭合；D4 无法在“不改 rd 语义/不借 @n”前提下完成映射；Pass5 TEMP
  slice 契约（仅 16 项 @n）也阻断执行。**D3/DLC/解码/发射契约不受
  影响**（可先做）。
- **候选方案（待 oracle）**：
  1. **保留内部 TEMP_INT 索引区间**（如 idx 16..(16+K)，K≥同时在飞
     AMO/物化需求；逻辑 REG_INDEX_W=6 可容 0..63），RegisterModel 扩
     “架构 @n（0..15）+ 内部 scratch（16..N）”样式；Pass5 TEMP
     rename/PRF 为内部索引建非架构映射（write-once、bundle 作用域、
     无 checkpoint/异常保存；与 @n 同生命周期但不可见）。物理 temp
     池从推荐 64–96 划拨/计入；需更新 §6 diff/REG_CLASS 语义（不新增
     class，只扩 TEMP_INT idx 域语义与 TEMP 合同）。
  2. **执行侧内部 sideband/隐式转发**：定义 `LD_AMO`/ALU/`ST_AMO`
     之间的显式 piece-role/序列依赖，让 ALU 结果通过专用执行管道
     隐式送到 ST_AMO data（不占寄存器字段）；但这会新增 µISA 字段/
     语义（如 AMO role/marker）与后端执行通路，超出 ADJ “现有载体足够”
     的假设，需重新评估。
  3. **把 AMO 映射改为更少/不同 piece**（如 ALU 内嵌于 LSU 原子通道或
     4 piece 含 move）；会把 AMO 从 3 piece 改动（可能仍 ≤64 但 ADJ
     §3.1 已冻结 3-piece 形状/“不新增 ATOMIC”）。
  4. 降低 TEMP 窗口用户可用上限以留 spare（会改变架构 @0..@15 语义，
     不可取）。
- **建议**：方案 1 最符合 ADJ §2.4.3 精神（TEMP slice 本就是逻辑
  temp 域），但需 oracle 明确“内部 TEMP_INT 索引区间/是否存在”及
  Pass5 PRF 端口/容量预算；在裁决前 D4 只可完成不涉及 AMO/物化的
  映射（其余 op 均不依赖内部 temp）。

### STOP-S3（**历史记录—round-2 CLOSED**）`.w` 谓词化 `RESULT_MODE` MERGE64 与 W32 不能同时表达

- **事实**：
  - ADJ §12.1/SPEC §12.1/§6 注 2 要求谓词化 ALU 假守卫 merge-preserve
    （旧目标值）；ADJ §2.4.5 新增 `RESULT_MODE=MERGE64`。
  - SPEC §16.3(d) 要求 `.w` 运算结果符号扩展至 64（对应既有
    `RESULT_MODE=W32`）；ADJ §2.4.5 说“其余 `.w` 用现有 W32”。
  - 谓词化白名单包含 `.w` 形式（add/sub/.../sll/srl/sra + mov 伪）；
    单 `result_mode[3:0]` 字段不能既=8（MERGE64）又=3（W32）。
  - ADJ 未定义 MERGE64 对 `.w` 是否隐含 W32 符号扩展，也未分配
    第二个组合值。
- **影响**：D4 `.w` 谓词化 ALU 映射结果模式字段无合法编码；U0 固化
  `uisa_spec.py` 时无法同时保证两语义（`.d` 不影响）。阻断 `.w` 谓词化
  映射与对应 U0 验证门。
- **候选方案（待 oracle）**：
  1. 定义 `MERGE64` 语义**按 `operand_size` 复合**：若 `operand_size=B32`
     则真守卫计算低 32 位并符号扩展（W32 语义）后写回、假守卫保留旧 64
     位；若 `B64` 自然 64 位。即 MERGE64 取代 W32，尺寸语义由
     operand_size 决定（需 exec merge/符号扩展实现；Pass5）。
  2. 新增枚举值 `MERGE_W32 = 9`（或其它空闲值）表达“merge + 结果
     sign-ext32”；`.d` 用 MERGE64=8，`.w` 用 MERGE_W32=9。
  3. 限制 MERGE64 只用于 `.d`，`.w` 谓词化以额外 piece 实现（会超
     1 µop 目标/展开预算，不推荐）。
- **建议**：方案 1（语义统一、省枚举）或方案 2（显式无歧义、exec 实现
  直接）。需要 oracle 二选一并在 ADJ/§6 diff 明确；在此之前契约 §6.5/
  §7.13 标阻断，不固化 `.w` 语义。

### STOP-S4（**历史记录—round-2 CLOSED（条件未触发）**）`STORE_DATA` op_class 无 function_id 分配

- **事实**：
  - `uisa_spec.py` 定义 `OP_CLASS STORE_DATA=10`，但 `FN` 表中没有
    STORE_DATA 的任何函数（`FN` 只有 STORE_ADDR 0xA0-0xA3；
    `uisa_spec.py:135-139`）。
  - 既有 RV64 store 载体为单 `STORE_ADDR/ST`（data 放 src2，见
    ADAPTER-PORTS/GOLDEN）；ADJ §7/§5 映射表未给 STORE_DATA FN。
  - 若 store 数据为立即数/literal 且 offset 亦立即数（STOP-S1 的
    `st` 情形），单 `STORE_ADDR` 的 `imm` 无法同时承载 offset 与 data；
    可能需 `STORE_ADDR`(addr/offset) + `STORE_DATA`(data imm) 拆两
    piece，或 materialization + `STORE_ADDR/ST`（依赖 STOP-S2 temp）。
- **影响**：若 oracle 的 STOP-S1 决议需要 STORE_DATA piece，则无
  合法 function_id 可编码；否则可不触发。条件阻断。
- **候选方案**：按 op_class 命名空间分配 `STORE_DATA/ST_DATA`（或复用
  0xA0-0xAF 空位如 `0xA4`；需校验 FN 唯一性与 P2X/P2BX nil 影响）；
  或在 §6.1 diff 增列；或采用 materialization 方案避免 STORE_DATA。
- **建议**：与 STOP-S1 一并裁决；优先用内部 temp 物化 + `STORE_ADDR/
  ST`（src2=temp）避免新增 STORE_DATA FN，但如选择拆 store 则需分配。

### STOP-S5（**历史记录—round-2 CLOSED**）DBQ op-slot 容量下限 26 vs 解释性场景 30

- **事实**：ADJ C10 “≥4 条 DBR 记录且 ≥26 个 canonical op 槽（覆盖
  2 个 13-op 最大 bundle 双缓冲 + 至多 4 个 1-op 小 bundle 打包）”。
  两条 13-op =26 槽，再加 4 条 1-op 需要 4 op 槽 ⇒ 同时覆盖需 30 槽；
  且 4 record 同时容纳 2×13 + 4×1 需 6 record，20/26 槽下限本身只是
  分开表述。
- **影响**：D2 容量参数/区域预算选择；不影响协议正确性（下限取字面
  ≥4 record/≥26 op 即可满足 C10 文本；实现可更大）。
- **建议**：oracle/orchestrator 明确是否把下限解释为：
  (a) 仅 ≥4 record ∧ ≥26 op（字面）、(b) 同时覆盖两 max + 四小 bundle
  需 ≥4 record? 实际需 ≥6 record 或 ≥4 record 且 ≥30 op 的可行组合；
  D0 契约采用字面下限并要求/建议 D2 实现 ≥32 op 槽 & ≥6 记录（或按
  实际预算说明）。请确认推荐值。

### STOP-S6（**历史记录—round-2 CLOSED**）`isa_meta_ref` 分配/表深/8-bit 宽度

- **事实**：
  - ADJ §3.3 说 `isa_meta_ref[7:0]`（256 项）表深 ≥ Pass 4 Macro ROB
    项数；Pass 4 Macro ROB 尚未实现，深度未知；8-bit ref 最多 256 个
    在飞/可索引项，若 Macro ROB 项数 >256 则 ref 不够。
  - 谁分配 ref（D3/D4 decode 侧还是 Pass4 Macro Table 入口）与表满
    反压/回收（write once、commit/trap 读）未定；核心记录 + raw
    sidecar 是同一 ref 还是分表（ADJ 允许 Assist RAM/冷表可选）；sidecar
    可选性/D5 若裁剪需确认。
  - 本契约冻结字段/记录格式与“写一次/冷读/表满反压不得重用”的语义，
    但分配接口/深度需 Pass4 定义。
- **影响**：不影响 D3/D4 字段级与发射验证（可先接 stub/单调 ref）；
  Pass4 集成/系统 trap 路径需确定。
- **建议**：Pass4 契约定 ref 分配/回收接口、表深与 8-bit 上限（若
  Macro ROB >256 建议扩宽 ref 或表分区）+ sidecar 可选裁剪策略；
  同时确认 `isa_meta_ref=0` 是否为无效保留（RV64 既有 `isa_meta_ref=0`
  约定——若 NWISA 合法 ref 0 与“无表项”冲突需定义有效性字段/保留 0）。

### 非 STOP 的观察（供 oracle 顺带确认）

- **OQ-7**：`commit_kind` 统一 GROUP 与 `COMMIT_SERIAL` 提法的协调
  （契约解释 I-11：GROUP + serial_before/after）。请确认。
- **OQ-8**：`bf_fetch_exc_vec` 用 `EXC_CLASS` 值 1/2/3 是否满足
  A/B wrapper 需求，或需直接携带 C910 4-bit 向量 + 映射表在 D3。
- **OQ-9**：`syscall`/`ebreak` 的 decoder 期 `exception_class` 是否
  应为 NONE（契约 I-10，由运行时 SYSTEM/Pass7 触发），还是在 decoder
  期就置 ECALL/EBREAK（会影响 C9/Pass4 与异常返回点元数据）。
- **OQ-10**：DLC 多违规 rule_id 优先级按 `decoder.py` 实现顺序冻结
  （契约 I-12/§4.7）是否被接受为 gate 权威（不改 decoder.py）。
- **OQ-11**：`bf_len_bytes=0` 双特例与 `bf_redirect`/`flush` 协议
  （契约 I-06/I-07）请确认，尤其是 DLC-01 frame 的 `bf_data[31:0]`
  header 承载约定。
- **OQ-12**：`nop` 的 `operand_size`/`result_mode` 默认值（B8/NONE）与
  非法占位零值默认（B8/NONE、全 0）是否可被 D1/D4 golden 采纳。
- **OQ-13**：AMO shared fence 策略（全局≤2/bundle 首尾 FENCE）——
  **round-2 已否决并删除（§5）；D4 生成 0 fence piece，Pass6 按属性
  逐 op 排序**。

---

## 3. 交叉引用与工作边界声明

- 本次 D0 lane **未修改**：`core/generator/uisa_spec.py`、`core/nwisa/**`
  （含 `decoder.py`/`golden_decode_tables.json`/`catalog_draft.py`/
  `nwisa_spec.py`/`enc/`/`tests/`）、任何 `doc/arch/**`、vendor RTL。
- 本次只新增/覆盖：
  - `core/rtl/NWISA-DECODER-CONTRACT.md`
  - `core/rtl/P2D-D0-NOTES.md`
- 未 commit（遵守用户 no-commit 约束）。
- 引用文件路径相对 `/home/yanlu/m68k-c910`；上游 commit 输入包括
  ADJ 8f2850b、encoding freeze、nwisa v0.4.3 等（见契约头部）。
- 后续动作建议（给 orchestrator；**round-2 后状态**）：
  1. ~~就 STOP-S1/S2/S3（及条件 S4）取得 oracle 裁决~~ ✅ 已完成
     （ADJ §8；本契约 v1.1 已回写，全部 CLOSED）；
  2. 放行 D1/D2(非CF)/D3 立即并行；D4 映射现已无阻断，可按契约
     §7.1.2/§7.7/MERGE_W32/DBQ 6/30/isa_meta 1..255 全量实施；
  3. 2d-A release `uisa_spec.py` 后启动 U0（§6 diff，含 SCRATCH_INT=9/
     MERGE_W32=9）；
  4. D4 独立 harness 按已冻结映射（含双立即数物化/AMO 4-piece/
     p_max=4/N_max=52）实施并跑 golden 差分；
  5. D2 若已选 DBQ 参数须满足 ≥6 record/≥30 op 槽并报告双账本。

---

## 4. 交付路径

- `core/rtl/NWISA-DECODER-CONTRACT.md` — D0 冻结契约（完整边界见 §0 表）
- `core/rtl/P2D-D0-NOTES.md` — 本过程注记（解释决定 + STOP + oracle 候选）


---

## 5. Round-2 裁决应用记录（2026-12-30 / 契约 v1.1）

> 输入：`doc/arch/nwisa/decoder-arch-adjudication.md` §8（round-2 裁决
> 补遗 + §8.5 回写清单）。本 lane 仅更新本文件与
> `core/rtl/NWISA-DECODER-CONTRACT.md`（契约升 v1.1），未改其他文件、
> 未 commit。

### 5.1 已应用裁决与契约回写位置（全部 CLOSED/APPLIED）

| 项 | 裁决应用 | 契约章节 |
|---|---|---|
| STOP-S1 | **CLOSED**：双立即数源采用物化裂化——操作数序在前者留 `imm`（INLINE）、后者物化进 `SCRATCH_INT`（紧邻消费者前的 `INT_ALU/ADD` piece，字段精确按 §8.1/§8.2.3）；不新增 `imm2`；D3 仍解全操作数到 COR，变化只在 D4；`p_max=4`、`N_max=52` | §6.1 XIX/XX、§6.4、§7.1.2、§7.2、§7.9、§7.14、§7.15 |
| STOP-S2 | **CLOSED**：新增 `REG_CLASS=SCRATCH_INT=9`（无架构索引、bundle-local 唯一 idx、write-once、无架构可见性/checkpoint/异常保存/无二进制编码对应；与 TEMP_INT 并置物理 temp 池；`pred_*` 不用）；`TEMP_INT`/@n 0..15 语义不动；AMO 改 **4 piece**（load-old→ALU-new→store-new→MOV rd=old，COPY LAST，别名/rd=r0 安全）；逻辑 uop 仍 202 bit；`N_max=13×4=52` | §6.1 XIX、§6.4、§6.13、§6.14、§7.1.1、§7.7、§7.15 |
| STOP-S3 | **CLOSED**：`RESULT_MODE.MERGE_W32=9` 显式组合；`.d`→B64+MERGE64(8)；`.w`→B32+MERGE_W32(9)；非法组合 `MERGE64+B32`/`MERGE_W32+B64` 断言/golden 拒绝 | §6.1 V、§6.5、§6.13、§6.14、§7.1.5、§7.13 |
| STOP-S4 | **CLOSED（条件未触发）**：不分配 `STORE_DATA` FN；op_class 10 保留 reserved-no-FN、NWISA v1 不使用；store 双立即数走 S1 物化 + 既有 `STORE_ADDR/ST`（`src2=SCRATCH`、`imm=offset`） | §6.1 X/XX、§6.7、§7.2、§7.9 |
| STOP-S5 | **CLOSED**：DBQ 下限改 **≥6 record 且 ≥30 canonical op 槽**（覆盖 2×13+4×1=30 op / 6 record；推荐 ≥8/≥32）；占位 macro 占 1 record、按 0 canonical op 计（可 `max(N,1)` 保守）；D2 报告 record/op 双账本 | §5.1 |
| STOP-S6 | **CLOSED**：`isa_meta_ref=0` 保留无效（RV64 兼容）；有效 1..255；D4/宏形成时（首个 µop 发射前）申请/写核心记录+sidecar；Pass4 唯一回收（commit/retire/flush）；表满反压不得重用；>255 在飞宏需升版扩宽 | §6.1 XV、§6.11、§11 R13 |
| OQ-7 | **APPLIED**：commit_kind 全 NWISA GROUP；serial_before/after 表达序列化；含合法 fence/ifence/syscall/ebreak 默认 1/1，否则 0；SERIAL/NORMAL 不用；.so 不生成 fence | §6.1 XI、§6.9、§7.1.5/7、§11 R14 |
| OQ-8 | **APPLIED**：`bf_fetch_exc_vec` 采用 `EXC_CLASS` 1/2/3；不携带 C910 4-bit 原始向量；D2/Pass3/7 负责 cause↔EXC_CLASS/CSR 映射 | §2.5、§11 R15 |
| OQ-9 | **APPLIED**：syscall/ebreak decoder 期 exception=NONE/0；运行时陷入由 SYSTEM/Pass7 触发；`isa_meta.trap_present=1`/`control_flow_kind=TRAP` 提供返回点元数据；Pass4 不混淆 | §7.1.5、§7.11、§6.11 |
| OQ-10 | **APPLIED**：多违规 rule_id 优先级以 `decoder.py` raise 顺序为唯一 gate 权威（不改 decoder.py）；D1 实算期望、D3 同序实现 | §4.7、§9.1/9.3、§11 R16 |
| OQ-11 | **APPLIED**：`bf_len_bytes=0` 双特例（DLC-01 frame、fetch-exc header 未知）；redirect 非 4B 对齐→len=0+FETCH_MISALIGNED 并 halt；decoder 不消费 `bf_redirect_*`、只由 flush 清状态；redirect 需伴随 flush | §2.4、§2.6、§11 R15 |
| OQ-12 | **APPLIED**：nop 默认 B8/NONE/imm=0/NONE/src,dst,pred invalid；非法/取指占位全零默认（B8/NONE, attrs=0, fault_slot=0, SEQ, first=last=1, group_seq=0, macro_ref=0, GROUP, inst_len=bf_len/0） | §4.5、§7.2、§7.11 |
| OQ-13 | **APPLIED（否决原机制）**：**删除** shared 首尾 fence 机制（§7.7、§7.1.4、§7.15、§11 I-14 相关表述）；`.aq/.rl` 仅由 `attributes[4]/[5]` 承载并复制全部 piece；D4 生成 **0** 个 aq/rl fence piece；Pass6 LSU/commit 按属性实现每 op 排序（含 bundle 内）；显式 `fence/ifence` 仍 `BARRIER/FENCE(FENCE_I)` 1 piece 不变；将来旧式 fence 回退须按每 memory-op 边界并另行 oracle 批准 | §7.1.4、§7.7、§7.11、§7.15、§11 |

### 5.2 应用期间的解释/措辞决定（本 lane 作出，供 orchestrator复核）

1. **I-21（已关闭项措辞）**：契约正文对原 `[STOP-Sn]` 标记统一改为
   `[R2-Sn]`/“round-2 …”并保留历史追溯（§12 关闭索引 + §11 Risks 表格
   CLOSED 标注）；**不删除历史来源**但明确“无开放阻断项”。本文件 §2 以
   横幅标注历史记录。属文档编辑决定，非语义变更。
2. **I-22（AMO 4-piece 中 `MOV rd=old` 的 `rd=r0`）**：按裁决 §8.2.4
   “rd=r0 ⇒ `dst.vld=0`，仍发此 piece 保持 4-piece 统一”——契约 §7.7
   物理仍发 piece 但 `dst.vld=0`；不折叠掉 piece（保持 N 上界与
   fault_slot/piece 形状统一）。
3. **I-23（`st`/`stx` 物化顺序与操作数序）**：严格按 §8.2.3：`st`
   `imm` 恒为 offset（不参与“前者/后者”双立即数排序；rt 立即数单独
   物化到 SCRATCH，前置 ADD piece）；`stx` `imm=0/NONE`，rt 立即数同样
   物化。`st` 的 rt 与 offset 同时立即数时**不会**出现“两个 imm 争用”：
   offset 占 imm、rt 物化；契约 §7.2/§7.9 已明确。
4. **I-24（D-half 单立即数情形）**：按 §8.2.3“单立即数源沿用单 imm 规则、
   不物化”；D-half 双立即数按 B 前者入 imm / C 后者物化（§7.14）；D 立即
   数若只一个则仅该源 `vld=0`；`not` 单源不物化。属对 §8.2.3 条款在
   D-half 的直接套用（裁决明文给出 B/C 前者/后者，无歧义）。
5. **I-25（`imm` 唯一源判别与 `st/stx`）**：契约 §7.1.2/§7.9 明确
   “base_imm 内存 op `imm`=offset（不按 vld=0 判别）；indexed 内存 op
   `imm=NONE`；双源 op 物化后 `imm` 对应唯一 vld=0 可立即数源位置”；
   执行侧无新字段。属对 §8.2.3“执行侧判别不引入新字段”的落地措辞。
6. **I-26（SCRATCH idx 编号）**：契约采用裁决建议“bundle-local 唯一
   idx、建议按定义顺序 0..N_scratch-1；最坏 13 AMO×2=26<64”；Pass5
   不得把 SCRATCH idx 当架构索引或与用户 @n 0..15 混用；物理 temp 池
   推荐按裁决可配 ≥96（原 64–96 上调）。契约标记为裁决实施自由
   （`[D0-FREE]` 级别细节）由 D4/Pass5 报告。
7. **I-27（`isa_meta_ref` 分配“宏形成时”定义）**：契约将“宏形成时”
   落地为“该 bundle 首个 µop 发射之前”；即 D4 在开始发射/展开前申请
   并写核心记录+sidecar（DBR 已确定宏内容，可在发射前完成）；表满时
   D4 停发/反压（**不得**重用未释放 ref）。属对 §8.1 S6 的操作化措辞。
8. **I-28（`MERGE_W32` 非法组合的校验层）**：契约把非法组合断言落在
   D3/D4/D1/U0 的 golden/断言/覆盖器（编码/映射表为准）；decoder RTL
   本身不产生该组合（映射层生成），故为映射/生成器断言而非 DLC。属
   执行落点选择，不改语义。
9. **I-29（OQ-13 删除范围）**：删除契约中所有“shared 首尾 fence”机制
   及 §7.15 的 fence 项/41→52 重算；保留“显式 fence/ifence 映射
   BARRIER/FENCE”不动；并在 §7.15 保留“未来旧式 fence 回退若需须另行
   oracle 批准”的说明（裁决明文）。属裁决应用/文本对齐。
10. **I-30（§12 结构）**：原“STOP 阻断索引”改为“Round-2 关闭索引 +
    OQ-7..13 确认/否决表”，保留可追溯性并明确无开放项。

### 5.3 残余 oracle 问题

- **无**。round-2 §8 已裁决 S1–S6 与 OQ-7–OQ-13；本 lane 应用时未发现
  新的语义/编码歧义。上述 §5.2 I-21..I-30 全属文档/操作化措辞决定，
  可按契约现有自洽解释执行；如 orchestrator 需要，仅需 confirm 措辞
  （非阻塞）。
- 后续实施 lane 提示：U0 必须固化 `REG_CLASS.SCRATCH_INT=9` 与
  `RESULT_MODE.MERGE_W32=9`；D1 golden 映射模型纳入 SCRATCH/物化
  piece/4-piece AMO/MERGE_W32 期望；D4 展开矩阵与最坏表更新为
  `p_max=4`/`N_max=52`；D2 若已选 DBQ 参数须满足 ≥6 record/≥30 op 槽
  并报告 record/op 双账本。

### 5.4 Round-2 自检（本 lane）

- 契约中无作为“开放”呈现的 STOP 项（原 `[STOP-Sn]` 仅历史/关闭语境）；
  §12 全部 CLOSED/APPLIED；§11 R8/R9/R10/R11/R12/R13/R24 已更新。
- 展开上限数字一致：`p_max=4`、`N_max=13×4=52`（§5.1/§7.15/§11 R24）。
- 无 dangling “shared fence” 机制残留（仅历史“已删除/否决”说明）。
- 无 commit；仅修改本文件与契约文件。
