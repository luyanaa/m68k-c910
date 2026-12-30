# NWISA Decoder 架构裁决记录（D0 契约绑定输入）

> 状态：**oracle 裁决 v1.0（2026-12-30）**。本文对 D0 契约 lane 及后续
> D1–D5 **具约束力**；D0 产出的 `decoder-contract.md` 必须逐条吸收本文裁决。
> 输入（只读消费）：
> - `doc/arch/recon/nwisa-frontend-recon.md`（commit b3878fd；§12 集成矩阵、
>   §13 lane、§14 17 项开放问题、§15 风险登记）
> - `doc/arch/nwisa.md` **v0.4.3 语义冻结**
> - `doc/arch/nwisa/encoding-v1-design.md` **v1.0 编码冻结** +
>   `core/nwisa/spec/catalog_draft.py` + `core/nwisa/dec/golden_decode_tables.json`
> - `doc/arch/pass-vliw0-plan.md`（R1–R8/Q13 用户裁决）
> - `doc/arch/uop-spec.md` v0.2 + `core/generator/uisa_spec.py`
> - `doc/arch/README.md`、`doc/arch/pass2-plan.md`、`doc/arch/recon/idu-inventory.md`、
>   `core/rtl/ADAPTER-PORTS.md`、`core/rtl/INTEGRATION4-CONTRACT.md`
>
> **冻结声明**：本文只裁决**实现架构**，不重开任何语义或编码条款。
> NWISA `nwisa.md` v0.4.3（bundle/group、谓词/carry、异常/返回点、控制流）
> 与编码 v1.0（16 格式目录、Scheme A6、X byte-aligned、D/L/sentinel、
> DLC-01..23、13/13/13 容量）是**不可动输入**。凡是与实现冲突的，改实现，
> 不改熔冻结语义/编码（编码文档 §11/§12 明示：~7 级 X 译码时序若失败，
> 只允许流水化/µop cache）。
>
> **阶段 1 工程纪律（一票否决项）**：重构后的 µISA 后端先跑通**原始 RV64
> 软件**（`nwisa.md:474-476`、`README.md:20-22`）。本立项全部 lane 均为
> **并行/加法/生成时隔离**工作：默认 RV64 构建 netlist 必须逐位不变，
> 任何 NWISA lane 不得阻塞或劣化 Pass 2d/3/4/5/6/7 的 RV64 主线。

---

## 0. 裁决总纲

1. **NWISA 是终局主 ISA，RV64 是启动/系统管理，m68k 是第一兼容目标**
   （`nwisa.md` §0）。所有实现决策须同时满足：近期可验证、可增量落地；
   长期不被一次性选择锁死（A→B 迁移、64-bit PC、PRED/64GPR 扩容均保留终局路径）。
2. **Bundle 原子提交是架构，不是可选优化**（`nwisa.md` §13.1）。其硬件载体是
   双层退休中的 Macro 边界：`bundle = 1 macro_t`，`commit_kind=GROUP`，
   所有 µop（含裂化 piece、跨拍 continuation）共享 macro 身份与原子提交门控。
3. **Bundle 合法性/元数据必须先于任何 µop 发射完成**：解码以完整 bundle
   frame 为输入，全局 DLC 结果确定后才允许 egress（本文 §2.1 的分块发射契约）。
4. **4-wide 分块发射 + 整 bundle 解码暂存（DBQ）** 是近期唯一现实发射方案；
   13-wide 后端正交重构（方案 C）明确排除在首个 decoder RTL 交付之外。
5. **格式级非法零信任**：硬件必须检出全部 decoder 可判定 DLC（§13.8(a) 语义
   冻结义务）；可“信任”的仅是编码不可观测部分与软件/checker 责任项（本文 §2.5）。
6. **PRED 与 64 GPR 是独立后端资源域，不能借用/拼凑整数 PRF**；但可以在
   D0–D4 先行完成逻辑契约与解码/映射验证，后端物理 slice 落地属 Pass 4/5 依赖。

---

## 1. 17 项开放问题裁决表（`recon` §14 逐条）

> 每行给：裁决（含关键参数）/ 主要理由 / 对 D0 契约的落地后果。
> 展开论证见 §2、§3。

| # | 问题（recon §14） | 裁决 | 对 D0 契约的后果 |
|---:|---|---|---|
| 1 | macro 粒度与 8/16 µop 阈值 | **一个 NWISA bundle ≡ 恰好一个 `macro_t`**；普通 macro 展开上限对 NWISA 提升到 **64 logical µop**（对齐 `group_seq` 6-bit 0..63）；合法 Base+P bundle **绝不**拆多 macro、**绝不**走 Assist（`assist=0`）；`commit_kind=GROUP` 统一用于所有 bundle；D4 映射必须给出最坏展开 ≤64 的证明表（当前最坏 13×3+2=41 等，见 §2.2） | D0 冻结 `macro_t` 与 bundle 一一对应、`commit_kind=GROUP` 语义、bundle 级 first/last/group_seq 契约；Pass 4 Macro ROB 按展开 ≤64 预算；`COMMIT_ATOMIC` 不用于 NWISA bundle（保留） |
| 2 | 发射粒度/多 bundle 交错 | **接受 4-wide 分块发射**；发射流是**单一严格 program-order 的 µop 流**，packet 是 4-slot 滑动窗，**允许相邻 bundle 在同一 packet 内跨界打包**（A 尾 + B 首，按序），**禁止非连续交错**（A 未发完不得发 B，再回 A）；跨拍 continuation 以 `macro_t` 复制 + `group_seq` 连续 + `first/last` 唯一维护；flush 原子清除发射状态与 DBQ | D0 写出 §2.1 全部可 RTL 化契约条款；D4 packer 实现 continuation 状态机；Pass 3/4 按 `macro_ref` 仅 packet 作用域、跨拍身份靠 first/last/group_seq + macro_t 相等性 |
| 3 | PC 宽度与目标语义 | **v1 实现宽度 = C910 40-bit PC**；64-bit 间接目标完整送入 BJU/取指，**不得静默截断**：超实现宽度/非规范目标 → fetch access/page fault（由 MMU/取指异常路径处理）；直接分支 = **signed 32-bit 字节偏移、基准=bundle 起始 PC**，全宽加法，越界 fault；BJU offset 21-bit halfword → 32-bit byte 的泛化与 pcfifo/BJU/BIQ 扩展属 **Pass 3** 前置；64-bit PC 为诚实终局，v1 不要求、接口参数化 `PC_W` | D0 冻结：bundle PC 为全宽旁路（pcfifo/Macro Table）、分支 `imm[31:0]`=字节偏移、间接目标=GPR 64-bit 全值、canonical/range 检查责任在 BJU/取指（非 decoder 截断）；列出 Pass 3 的 BJU/BIQ/pcfifo 需求清单 |
| 4 | `inst_len`/长度元数据载体 | **`macro_t.inst_len` 5→7 bit（字节，8..64）**，作为 uISA v0.3 加法扩展；**不用** isa_meta 旁表替代长度；`pc_off[14:0]` 保持 legacy 镜像、NWISA 不依赖；ROB 3-bit halfword `pc_offset` 由 Pass 3 改为 macro PC+len 元数据恢复，IR_LENGTH 对 NWISA 无意义；pcfifo entry length 1-bit → 7-bit | D0 记录 uISA diff（macro 47→49 bit）；D0 冻结 bundle `pc`/`len`/next-PC 语义；Pass 3 前置清单登记；D1 更新生成器/偏移表并回归 RV64 |
| 5 | 谓词寄存器后端承载 | **独立 32-entry PRED RAT + 独立 1-bit PRED 物理寄存器文件**（推荐 64 项，可配置 32–96）；p0 硬连真、无物理分配；**不改用整数 PRF 位片/复用入口**；cmp 对写按 pair 原子分配（最坏 4 个 cmp/拍 → 8 谓词目标/拍，端口预算写入 Pass 5）；checkpoint 恢复总线上新增 PRED 类；架构状态 32×1b 随上下文/异常保存 | D0 冻结架构寄存器模型与 `pred_src/pred_dst` 字段语义/判别（见 #7）；D4 映射只产出逻辑谓词引用；Pass 4/5 负责 RAT/PRF/checkpoint/异常保存；D0 声明 p0 硬连、写 p0 为 DLC ILLEGAL |
| 6 | 64 GPR 与 temp 窗口 | **整数 RAT 扩到 64 架构项（r0 硬连零）+ 整数 PRF 目标 192（可配 160–192）**（`nwisa.md` §15 评估）；`@n` 走**独立 TEMP rename/PRF slice**（逻辑 16/bundle：class=TEMP_INT idx 0..15 → 物理 temp tag；每 bundle 16 项映射状态，共享物理 temp 池推荐 64–96 项，write-once，提交/flush 回收；无架构可见性、无 checkpoint/异常保存）；NWISA 配置退役 `reg32` 占用的第 33 项；r0 复用/泛化现有 x0 硬连逻辑 | D0 冻结 RegisterModel：64 GPR/r0 语义、32 PRED/p0 语义、16 `@n`→TEMP_INT 1:1 映射与生命周期；D0 记录后端配置要求（RAT 64、PRF 160–192、temp pool、checkpoint 宽度）；Pass 5 实施；D0–D3 不依赖这些物理资源即可做解码 golden 验证 |
| 7 | `pred_src/pred_dst` 语义判别 | **以 `op_class` + `function_id` 为主判别，仅 guard 需要 `attributes[PREDICATED]` 显式位**；语义表冻结（§2.4.4）：BRANCH/白名单 ALU `PREDICATED=1` → guard；`SEL_CMOV/CSEL` → pq；`INT_ALU` carry 新 FN（ADC/SBC）→ cin/cout；`CMP_TEST/CMP` pred_dst=偶 pair 基；`PRED_OP` 源走 `src0/src1.class=PRED`、目标走 `pred_dst`；guard=p0 或无 guard 规范化为 `PREDICATED=0`/`pred_src.vld=0`（sel pq=p0 保留 valid） | D0 冻结该语义表与 canonical 规则，写入 D0 字段约定章节；D4 按表生成映射；D1 golden 表同步；无需新判别字段 |
| 8 | 属性位扩展 | **`attributes` 12→16 bit**（uISA v0.3 加法扩展，低位不变）：`[12]` PREDICATED、`[13]` BE、`[14]` SO、`[15]` 保留；并：`RESULT_MODE` 新增 `MERGE64`（谓词化 ALU 假写旧值/merge-preserve）；NWISA profile 配置 **`IMM_W=64`**（literal 64-bit 内联，不走 POOL 热路径）；bundle-atomic 由 `commit_kind=GROUP` 承载、不占属性位；base+selected+PRED 不设 `BUNDLE_ATOMIC` 属性 | D0 给出字段 diff 表（attributes +4、imm 64 配置、MERGE64、新 FN 清单见 §5）；RV64 冻结的 P2X/P2BX 84-bit 视图**不改**（NWISA 自己的消费者视图在 D4/Pass 5 定义，携带新位/64-bit imm）；D1 重新生成 uisa_defs 并回归 shadow |
| 9 | AMO/LR/SC 与 `.aq/.rl` | **现有映射足够**：AMO = `LD_AMO`(load-half) + 既有 INT_ALU 9 个 AMO 函数之一（SWAP/ADD/AND/OR/XOR/MIN/MAX/MINU/MAXU）+ `ST_AMO`(store-half)，`.aq/.rl` 经 `attributes[4]/[5]` 传播；LR=`LOAD/LD_EXCL`，SC=`STORE_ADDR/ST_EXCL`（dst=rd 成败 0/1）；若 C910 排序实现需 fence piece，由 D4 在同一 bundle macro 内附加 `BARRIER/FENCE` 内部 piece 并计入 ≤64 展开预算；**不新增 ATOMIC op_class 依赖**；AMO `.w` 旧值符号扩展用 operand_size+result_mode=W32；SC 的 `dst_preg` 物理 tag 侧信道是 rename/Pass 2c 既有机制，D4 switch 必须保留同一通路（`INTEGRATION4-CONTRACT.md` §8） | D0 记录映射约定、属性传播、SC 写回/dst_preg 兼容性依赖；D4 冻结逐 op piece 表与 aq/rl fence 策略；Pass 6 负责 LSU aq/rl/原子最终语义 |
| 10 | `.so`/`.be` 语义落地 | **decoder 只输出属性位（BE/SO），不为 `.so` 追加 fence/barrier µop**；`.so` 是每条访存的强序属性，不是全局 fence 的等价展开；`.be` 是 LSU 字节序数据通路属性；实现落点在 **Pass 6 LSU 通用化**（ordering/endian 属性化）；在 Pass 6 到位前，NWISA 执行门对含 `.so/.be` 的访问策略由 D4/D5 定为未支持/陷阱，不影响 decoder 字段级验证；DLC-10/16（atomic 禁 `.be/.so`）在 decoder 硬件强制 | D0 冻结 `.be→attr[13]`、`.so→attr[14]`、`ord` 值映射与 DLC-10/16 检查；D0 标注 Pass 6 依赖；D4 不在 decoder 侧生成额外 µop |
| 11 | 格式级 ILLEGAL 检查边界（信任模型） | **零信任格式面 / 全检可判定 DLC**：硬件必须检出并报 ILLEGAL 全部 decoder 可判定规则（DLC-01..14/16..23 含字段零检查、角色/类别/范围/放置规则；DLC-05 必须**接受**非规范 64-bit literal 并解码完整值）；**仅以下信任**：DLC-15（catalog 编译期不变量，非运行时）、DLC-17 的“未用槽必须填 sentinel”encoder 义务（不可观测）、编码 canonical 去重/未用槽填充、依赖级非法（§3.2 R6 RAW/WAW、`@n` 序、`;;`）由 checker/软件、跳转目标“真实 bundle 入口”由软件；取指 32-bit 对齐异常属运行时取指异常而非 decoder ILLEGAL | D0 冻结 DLC 硬/软边界表（§2.5）；D0 规定非法 bundle 输出 **1 个零操作 ILLEGAL 占位 µop**（op_class=ILLEGAL，macro.exception_class=ILLEGAL，`exception_valid=1`，first=last=1）或等价的单 macro 非法载体（D0 与 D4 固定统一选择，本文裁决为 1 占位 µop）；D3 逐 rule_id 对齐 golden；D1 建 23 条负向穷举矩阵 |
| 12 | fault slot / isa_meta 字段级规则（Q17） | **每 logical µop 增 `fault_slot[3:0]`**（bundle 内 real op program-order 紧凑序号 0..12；展开展开所有 piece 继承同 op slot；D 双 real 半各一、sentinel/literal 不计）；多故障按 **min fault_slot** 选最早；`isa_meta_ref[7:0]` = **每 macro 旁表索引**，记录分两级：**核心记录**（bundle PC 全宽、len 7b、fmt 6b、fault_slot、exception_class、DLC rule_id 可选 debug）必选；**原始 bundle 字节（≤64B）sidecar** 存储（供 mtval/debug/反汇编；可放 Assist RAM/冷表），不是多口热路径；表深度 ≥ Pass 4 Macro ROB 项数，写一次于 decode、读于 trap/commit 冷路径；trap/fault 返回点按语义二分（fault→bundle 入口；syscall/ebreak→下一 bundle 入口，若分支生效则分支目标）；中断只在 bundle 边界采样 | D0 冻结 fault_slot 字段/编号/仲裁、isa_meta 核心记录字段表与 ref 生命周期、非法/取指异常优先级、返回点元数据来源（macro PC+len+CF 结果）；Pass 4/7 实现表与 mepc/中断逻辑；D0 在此关闭 Q17 的字段级契约（系统 CSR 映射细节留 D5/Pass 7） |
| 13 | 精确预测接口 | **BTB/L0-BTB/ind-BTB 目标扩到 PC 宽度（v1 40-bit，接口参数化 64）**，按 **bundle 起始 PC** 索引/打 tag；BHT 保留二值结果学习（**per-bundle guard 结果预测**，v1 不做谓词寄存器值预测）；RAS 保留 12 项但条目宽度=PC 宽；`call` push 地址 = **bundle PC + bundle 长度（下一 bundle 入口）**，`ret` 映射 pop（语义=jmp r31）；pcfifo **每 CF bundle 一条**，条目长度 1→7 bit、带全宽 bundle PC/CF kind/guard/pred 提示；间接 `jmp ra/call ra/ret` 用 ind-BTB/RAS；prediction 一律 hint-only（错误→执行解析 flush，不影响正确性） | D0 冻结 decoder 产出的 CF 元数据（`control_flow_kind`、PC 相对 32-bit 字节偏移、间接目标 src、call dst=r31/link 语义、guard 谓词/PREDICATED）；D2 在 D0 后重定义 BTB/BHT/RAS/pcfifo 接口并实现（受 Pass 3 PC/长度泛化约束）；D0 不要求 RD 预测细节 |
| 14 | 取指缓冲容量/结构 | **NWISA 不复用 RVC halfword+`32_start` IBUF；新增 32-bit syllable 粒度的 Bundle Assembly Buffer（FAB）**：最小容量 **≥128 B（2×最大 64B bundle）**，推荐 192–256 B，环形/syllable 指针 + per-syllable valid/PC 元数据，支持 4B 对齐起始与跨 128b line 拼接；**LBUF 在 NWISA 模式 v1 禁用/tie-off**（256b 连一个 max bundle 都装不下；后续可重定义）；解码后另有 **Decoded Bundle Queue（DBQ）**：≥4 条 bundle 记录且 ≥26 个 canonical op 槽（≥2 个 max bundle + 小 bundle 打包余量）；µop cache 仅作为**实现侧时序缓解**可选（不阻塞、不替代 FAB；编码冻结允许 `nwisa.md:441-443`），暂不列入 v1 交付 | D0 冻结 FAB 最小容量/语义、DBQ 容量/接口、LBUF tie-off 策略、无 `32_start`；D2 实现 bundle framer+assembly+DBQ/BFI；D3 输出 DBR 写入 DBQ |
| 15 | 生成时 ISA 选择 vs 运行时切换 | **v1 确认生成时选择 ISA**（`README.md:18`）：NWISA 与 legacy RV64 前端在各自构建中单路径编入（`ifdef`/生成式配置），默认构建 netlist 不变；**v1 不引入 IFU/ID/IR 的 `ISA_MODE` 字段**；接口保持 ISA 中性（BFI、logical µop、macro_t），使未来运行时切换可在插件边界加 mux/context 而不返工前端内部；`Architecture Context` 第二阶段不在 v1 范围 | D0 冻结构建隔离与默认净表不变门禁；D0 不分配 `ISA_MODE` 边界位；D0 要求 A→B/BFI 与 µISA 接口不泄漏具体 ISA 模式假设 |
| 16 | 向量/T-Head 遗留 | **v1 NWISA 前端 tie-off/排除全部 C910 RV64 F/V 与向量路径**（VIQ0/1、向量 predecode、`ID_VL/VSEW/VLMUL`、向量 split、cskyee 定制译码）；NWISA 接口不携带 RVV 元数据；NWISA 自身 `ldx/stx` 走 decoder→`LOAD/STORE_ADDR` + `INDEXED` 标记（无缩放语义由 D4/Pass 6 验证，不能直接套 T-Head scaling）；未来 V/M 扩展经预留 free opcode 0xB2–0xFF + 版本升级 + 新格式/字段演进，不复活 RVV 元数据通道 | D0 冻结 v1 NWISA 前端能力裁剪清单与 tie-off 约定；D0 冻结 ldx/stx µISA 映射约定（LOAD/STORE_ADDR + INDEXED，src0=base/src1=index，imm=0）；D2/D4 实现时按此裁剪 |
| 17 | `nop` 与零操作语义 | **`nop` 映射为恰好 1 个 logical µop**：新增 `INT_ALU/NOP` function_id（§5 分配），所有 src/dst 字段 invalid、无副作用、`imm_kind=NONE`；**不采用零 µop + 旁表记账**；nop 仍占 program-order 序号与 fault_slot（与 `nwisa.md:903-904` 一致），fault_slot 索引连续性/多故障仲裁与普通 op 同构；执行侧 NOP 为无副作用 µop（或由后端折叠，但不得丢 macro/序号元信息） | D0 记录 FN 分配（Q16 演化项）、映射语义与 fault_slot 占位规则；D4 按 1 µop 输出；D1 golden 表同步 |

---

## 2. 关键架构契约（可直接作为 RTL/契约设计输入）

### 2.1 Bundle 解码与分块发射微架构契约（Q1/Q2 核心，D0 核心交付）

> 本节回答：13-op bundle 以 4 µop/拍发射时“到底发生了什么”，包括暂存、
> 跨拍 continuation、flush/异常、跨 bundle 打包，以及与“整 bundle 暂存后
> 下游原子可见”备选的诚实比较。以下条款为 **D0 必录条款**，D4/D2 RTL
> 必须逐条实现并有断言/定向测试证据。

#### 2.1.1 术语与缓冲角色

- **BF（Bundle Frame）**：一个 NWISA bundle 的原始字节流，长度由 header
  `fmt[5:0]` 确定，合法 64/96/128/256/384/480/512 bit = **8/12/16/32/48/60/64 B**。
- **FAB（Fetch / Bundle Assembly Buffer）**：见 §2.6；原始字节/syllable 重组缓冲。
- **DBR（Decoded Bundle Record）**：D3 对**完整 BF** 的解码结果，含：
  - bundle 级：`pc`（全宽）、`len_bytes[6:0]`、`fmt[5:0]`、`illegal`（1）、
    `dlc_rule[4:0]`（debug 可选）、`real_op_count[3:0]`（0..13）、取指异常
    旁带（若 BF 带 fetch fault）；
  - canonical op 列表（program order = payload slot-word 序：O 槽升序→D 槽
    H0=bits[31:16]→H1=bits[15:0]；sentinel 丢弃；fault_slot 在 real ops 中
    紧凑 0..12）；每 op 含解码后的操作数类别/值、guard/pq/cin/cout/modifier
    辅助字段、literal 值（32/64-bit 已解析）、sentinel 已剔除、组边界信息仅
    用于 DLC 检查（`;;` 对硬件透明，不进入 µop 元数据）；
  - 每个 canonical op 已判定是否合法（整 bundle 任一 DLC 违规 ⇒ 整记录
    `illegal=1`，不产生任何合法 op 输出）。
- **DBQ（Decoded Bundle Queue / Bundle Decode Staging Buffer）**：保存已完整
  解码且合法性已确定的 DBR 的 FIFO；即“整 bundle 暂存”中的**解码暂存**。
- **Egress packet（发射包）**：复用/对齐现有 ID→IR 4-slot 边界（4×IR 字 +
  4×valid + 4×macro_t + 逐槽 logical µop 载荷）。每拍最多 4 个 logical µop，
  槽 0 最老。

#### 2.1.2 发射契约条款（C1–C14）

- **C1（完整解码先于发射）**：任何 µop 不得在所属 bundle 的**全部字节到齐
  且整 bundle DLC 判定完成**之前发射。D3 以 BF 为原子输入，输出 DBR 写入
  DBQ；DBQ 记录为原子项，不允许“半解码 bundle”进入 DBQ。
- **C2（非法 bundle 单占位）**：`illegal=1` 的 bundle 不产生任何合法 µop；
  发射流中产生**恰好 1 个占位 logical µop**：`op_class=ILLEGAL`、
  `function_id=ILLEGAL_OP`、所有 src/dst/pred invalid、`first=last=1`、
  `group_seq=0`、`macro_ref=0`、`commit_kind=GROUP`、`macro_t.exception_class=ILLEGAL`、
  `exception_valid=1`、`inst_len=bf_len`（若 fmt 有效）。取指异常优先于
  格式 DLC：BF 带 fetch exception 时，macro exception class 取取指类
  （FETCH_* 映射），不执行/不报告格式 DLC，仍按 bundle 入口为返回点。
  **DLC-01（fmt≥16/保留）不可定界**：硬件无法从 header 得长度；取指前端
  必须**停止顺序 framing**（不继续顺流取下一个 bundle），decoder 产出
  `illegal=1`、`inst_len=0` 的占位 macro；等待重定向（或该非法 bundle 提交
  陷阱）后从入口重定向恢复。此策略写入 D2/取指契约。
- **C3（严格顺序流）**：从 DBQ 到 ID→IR 的发射是一个**单一 program-order
  的 logical µop 序列**。bundle 内部 µop 顺序固定为：canonical op 升序，
  每 op 的展开 piece 按 D4 映射表的固定升序（AMO load→ALU→store 等）。
  **禁止非连续交错**：bundle A 开始发射后，其剩余 µop 必须先于任何更年轻
  bundle B 的 µop 出现在发射流中（中途不得切到 B 再回 A）。
- **C4（packet 可跨界打包）**：一个 egress packet（4 槽）**可以**包含相邻
  bundle 的尾+头（例：A 剩 2 µop + B 首 2 µop），前提：B 的 DBR 已在 DBQ
  且合法、A 的剩余 µop 先于 B 占槽。每槽独立携带其所属 bundle 的 `macro_t`
  与 `macro_ref`（packet 作用域索引，同 macro 的槽 `macro_ref` 相同；单 macro
  packet 恒 0/固定值）；跨 bundle 打包不允许改变 program order 与 macro 边界。
  `macro_ref` **不是全局 ID**：跨拍/全局 macro 身份由 macro_t 复制相等 +
  `first/last/group_seq` 连续性在 Pass 4 packer/Macro Table 侧聚合保证。
- **C5（continuation 复制规则）**：同一 bundle 的所有发射槽（含跨拍、跨
  packet）：
  - `macro_t` 字段**逐位相同**（bundle PC、inst_len、exception_class/vld、
    commit_kind、control_flow_kind、isa_meta_ref、serial/privileged/assist 等）；
  - `first=1` 仅出现在该 bundle 的第一条被发射 logical µop，`last=1` 仅出现
    在最后一条；
  - `group_seq` = 该 bundle 内 logical µop 的**连续稠密序号 0..N-1**（**不是**
    NWISA `;;` group 号；`;;` 对硬件透明），跨拍连续递增；
  - 每 bundle 恰好一个 first、一个 last；N ≤64（`group_seq` 6 bit 0..63）；
  - 发射 FSM 在 bundle 发射期间持有当前 bundle 上下文（直到 `last` 发射并
    握手），不得提前释放/改写。
- **C6（空槽/气泡）**：packet 中无合法 µop 的槽 `valid=0`；由于下游 stall/
  DBQ 暂空导致的空槽不改变已发 µop 的顺序与编号；不得为填槽跳过/重排。
  **同一 bundle 的 µop 在无 stall 的推进拍内必须连续发射**（若当前 bundle
  尚有未发 µop 且 DBQ 有完整 DBR，不得插入无关 bundle 的 µop）。
- **C7（stall 语义）**：下游反压（`idu_ifu_id_stall`/IR stall/背压）时，
  发射游标与当前 packet 内容必须稳定保持（valid/order/macro 元数据不变），
  不丢不重；可使用标准 valid/ready 或与 legacy IR 相同的 gate/stall 条件。
- **C8（flush/kill 原子清除）**：任何 flush/cancel（`rtu_idu_flush_fe` /
  `iu_yy_xx_cancel` / legacy 等价 flush 条件；含分支重定向冲刷与异常重定向）：
  1. 当拍发射输出 `valid` 必须被门控为 0（下游不得采到半包新 µop）；
  2. 发射状态机 `emit_active`、bundle 游标、DBQ 全部有效项**原子无效化**
     （前端从重定向 PC 重新取指/解码；不存在“旧 bundle 的孤儿 continuation”）；
  3. 已进入下游 rename/ROB 的部分 piece 由同一 flush 清掉（下游按 legacy
     同等 flush 语义）；bundle 原子提交门确保其永不提交；
  4. flush 与 stall 同拍时 flush 优先。
- **C9（异常/中断位置）**：
  - 解码发现的 ILLEGAL/取指异常由 C2 在发射前决定，整 bundle 只发一个占位
    macro，无部分合法 µop 外泄；
  - 运行时故障（load/store fault、对齐等）在执行侧发现，随 µop 的
    `fault_slot`/macro 身份传播；提交逻辑必须等 macro 完整（见 `last`）且
    **任一 piece 有故障 ⇒ 整个 macro 的所有架构效应不提交**，按 min fault_slot
    报最早故障（§13.7 语义冻结）；
  - 中断只在 bundle 边界（macro 提交边界）采样，发射契约不产生 bundle 内
    中断点；Pass 4 以 macro first/last 判定边界；
  - 部分已发射但尚未提交的 bundle 在更老故障/重定向时按 C8 整个丢弃；从
    重定向点重取（若指向该 bundle 入口则重执行，返回点按 §13.7 二分）。
- **C10（DBQ 容量/顺序保证）**：DBQ 最小契约：**≥4 条 DBR 记录且 ≥26 个
  canonical op 槽**（覆盖 2 个 13-op 最大 bundle 双缓冲 + 至多 4 个 1-op 小
  bundle 打包）；DBQ 严格 FIFO，不重排；允许实现更大容量。若 DBR 展开后 µop
  数 >64 违反 C5，属 D4 映射契约错误（见 §2.2），DBQ 不接收。
- **C11（展开位置自由度）**：D4 的 canonical→logical µop 展开（含裂化/
  fence piece）可发生在 D3→DBQ 写入前或 DBQ→egress 之间，但必须满足：
  任何 µop 不得早于其 bundle 合法性判定发射（C1）；展开后顺序固定（C3）；
  egress 每拍最多 4 µop；不得因展开实现造成死锁/非顺序。推荐 DBQ 存 canonical
  DBR，egress 侧带小展开窗口（或预展开到有界 µop 暂存），由 D4 按时序选择。
- **C12（与 legacy IR 构建对齐）**：在 C910 shadow/parallel/switch 集成模式
  中，NWISA egress packet 的 valid/stall/flush/clock-enable 与 legacy 4-slot
  IR 边界信号严格同拍对齐（Lane B 先例）；默认 RV64 构建不实例化该路径
  （或 ifdef 剔除）且 netlist 不变。
- **C13（可观测性）**：为断言/覆盖器暴露：每 bundle 的 DBR 发射起止、
  issued µop 数、first/last/group_seq 单调性、DBQ 占用、跨边界 packet 计数、
  flush 清零、非法占位计数；Verilator 不得 DCE（monitor/debug 端口导出，
  `uop-spec.md:206-208` 先例）。
- **C14（时序解耦）**：D3 的 X byte 前缀和/8:1 byte mux ~7 级 + 全局 DLC 检查
  与 egress 4-slot 路径解耦（DBQ 位于两者之间）；允许 D3 流水化/多拍/每 bundle
  多拍解码（吞吐以 1 bundle/≥1 拍计，与取指 128b/拍匹配），也允许未来在其前
  或后加 µop cache；均属实现自由，不改编码/语义。

#### 2.1.3 与“整 bundle 暂存、完整后下游原子可见”备选的诚实比较

- **备选 A（本文采用，DBQ 解码暂存 + 分块发射）**：以完整 BF 解码得到
  DBR（合法性与全部元数据一次确定），再 4 µop/拍按序发射；下游在 speculative
  pipeline 中**逐块看到** µop（每槽带 macro 身份），bundle 的“原子可见性”由
  Pass 4 macro 级提交/异常门控保证，而非在 ID→IR 口上瞬间出现 13 个 µop
  （4-slot 物理接口也做不到）。
- **备选 B（“原子出现”字面实现）**：下游要一次性接收整 bundle 的 13+ µop，
  等价于把 ID→IR/rename/dispatch/ROB 全线加宽到 ≥13（方案 C），或把 ID→IR
  接口改成“整 bundle 描述符+后端自行展开”。前者正是被排除的 13-wide 重构
  （面积/时序/验证爆炸、与 RV64 先跑通序贯冲突，`recon` §12）；后者并不减少
  后端加宽问题，只是把展开搬到 rename/IS，且需重做 4-wide 框架。
- **备选 C（纯组合单拍解码+当拍发首块，无 DBQ）**：看似省缓冲，但全局 DLC
  （DLC-11 X 溢出、DLC-12 grp_mask/last_op_slot、DLC-13 literal 角色、DLC-21/22
  全局计数）依赖整 bundle 扫描，且 X 译码 ~7 级；若边解边发，首块 µop 在
  合法性结果前已出，需要回滚/重发（会破坏顺序/产生孤儿）或把整条合法性路径
  串进发射门（时序最差）；流水化后仍需逐 bundle 暂存状态。DBQ 方案用
  ~1–2×max-bundle 的 canonical 记录（约 3–5 kbit FF/记录，DBQ 26 op 约
  4–5 kbit 量级）换取合法性一次判定、时序隔离、flush 语义简单、可跨界打包，
  代价是 bundle 级延迟（小 bundle 在 128b/拍取指本就 1–2 拍；最大 bundle 取指
  已需 4 拍，解码延迟可被双缓冲隐藏）。**结论：采用备选 A；字面
  “下游一次原子出现”不是必要且不现实；需要原子的是架构提交/异常边界
  （Pass 4 macro 门控），不是发射口。**

#### 2.1.4 吞吐/延迟核算（供 D2/D3 预算）

- 取指 128 bit/拍（16 B）；最大 512-bit bundle 取齐 4 拍；D3 解码吞吐至少
  1 bundle/拍（流水化）即不成为瓶颈；egress 13 logical µop 需 ≥4 拍（展开可能
  更多拍，如含 store/AMO 裂化；≤64 上限）。
- DBQ 双缓冲隐藏 1 拍 decode 延迟；跨 bundle 打包使小 bundle 流在发射口可填满
  4 槽，但实际受 128b/拍取指限制（64-bit 1-op bundle 最多 2 个/拍进入）。
- 时序门纳入 D3 交付：X byte-aligned ~7 级 + 前缀和/byte mux 若单拍不达，
  增加解码流水级（DBQ 前后皆可）或后续 µop cache；绝不改编码（R-5 冻结）。

### 2.2 Bundle = 一个 `macro_t` 与阈值策略（Q1）

- **冻结关系**：一个 bundle 严格等于一个 macro/架构提交单元。一个 bundle
  的所有 logical µop（含 store/AMO 裂化、aq/rl fence 内部 piece、跨拍
  continuation）都挂在同一 macro 上；`first`/`last`/`group_seq` 覆盖完整
  bundle。**不允许多个 macro_t 拼接一个 bundle**（会制造多个提交单元，
  需额外 commit-group 机制，破坏“bundle 是唯一硬件相关单元”的冻结简化），
  **不允许把合法 Base+P bundle 送 Assist**（`nwisa.md` §13.6：v1 无可中断
  部分进度状态；Assist 面向复杂微码/未来扩展）。
- **阈值政策**：README §4 的“普通 macro 8 或 16 µops”是 RV64/m68k 的初期
  预算，不是架构常量。NWISA 普通 macro 展开上限裁决为 **64 logical µop**
  （与 `logical_uop_t.group_seq` 6-bit 容量一致，0..63）。Pass 4 Macro ROB
  必须按“单 macro 最多 64 µop、按 bundle 原子组提交”设计容量与元数据。
- **最坏展开预算**（D4 必须产出并冻结逐 op 展开表与最坏值证明）：
  - 1:1 类（ALU/shift/mul/div/cmp/sel/分支/系统/barrier/nop）≤1 µop；
  - store：1 µop（若 C910 LSU 通路需 addr+data 拆分则最多 2）；
  - AMO：3 pieces（load-half + ALU + store-half），`.aq/.rl` 若需 C910 旧式
    fence piece 最多 +2；单 bundle 13 AMO 全带 aq+rl 的朴素上界 13×5=65
    略超 64。裁决：**D4 映射必须保证单 bundle ≤64**：优先把 bundle 内
    aq/rl 排序表达为共享/合并的 fence piece（如每 bundle 至多一对首尾 barrier，
    对语义是“更强排序”，在弱序模型中允许），或借助属性位由 LSU 排序；给出
    最坏值 ≤64 的证明；若 D4 发现无法满足，须回 D0 修订（如 group_seq 扩
    7 bit / 上限 128），不得静默溢出 6-bit。
- **`commit_kind` 裁决**：NWISA bundle 统一 `commit_kind=GROUP`（沿用既有枚举
  与 `nwisa.md` §13.4 “macro_t + COMMIT_GROUP 载体已具备”的表述）：GROUP 语义
  在 D0 中明确为“该 macro 的全部 µop 构成一个原子架构提交/异常/中断边界；
  任一 µop 故障 ⇒ 全体不提交；SINGLE µop bundle 亦用 GROUP 以统一路径”。
  `COMMIT_NORMAL` 不用于 NWISA；`COMMIT_ATOMIC` 保留（未来单 µop 原子/
  其他 ISA 用）；`COMMIT_ASSIST` 保留；`COMMIT_SERIAL` 仅在需要时用于
  `fence/ifence/syscall/ebreak` 等（D4 映射表决定 serial_before/after 位）。
- **异常/非法**：解码 ILLEGAL 与取指异常亦用这 1 个 GROUP macro（C2 占位
  µop），保证 commit 路径统一。

### 2.3 PC / 长度 / 分支目标 / 间接目标的泛化（Q3/Q4）

#### 2.3.1 最小可行泛化（v1）与诚实终局

- **地址语义**：NWISA 架构面 GPR 为 64-bit；间接跳转/`ret` 目标为全 64-bit
  寄存器值；直接 `jmp/call` 为 `bundle_pc + sext(imm32)`（±2GB，32-bit 有符号
  字节偏移，基准=本 bundle 起始 PC；编码 `R-9` 冻结）。v1 实现载体是 C910
  40-bit PC（`ct_ifu_pcgen.v:370`）。
- **最小可行裁决**：
  1. **不静默截断**：间接目标作为 64-bit 值送入 BJU/取指判定；低 2 位必须
     为 0（否则取指对齐异常，属运行时异常非 decoder ILLEGAL，`nwisa.md:759-763`）；
     超出已实现地址宽度（v1 40-bit）或不符合平台 canonical 形式（与 Sv39/
     Sv48 规则一致）⇒ **fetch access/page fault**（具体 cause 由 Pass 3/7
     对齐 MMU 定义），不得回绕成错误地址。
  2. **直接分支**：decoder 在 µop `imm[31:0]` 放 `sext(offset32)` 字节偏移
     （`imm_kind=INLINE`，`pc_src=1`）；执行侧以**全宽字节加法** `target =
     bundle_pc + imm`，结果越出实现宽度/canonical 失败同上 fault；不得按
     halfword 对齐或半字偏移解释。
  3. **`call` 链接写 r31 = bundle_pc + bundle_len**（下一 bundle 入口，
     `nwisa.md:767-773`）；不是 PC+2/4。`ret` = 间接 `jmp r31`。
  4. **PC/长度载体**：decoder/egress 提供完整 bundle PC（40-bit v1）与
     7-bit 字节长度；全宽 PC 经 pcfifo/Macro Table 旁路（与 `uop-spec.md` §9
     一致），`macro_t.pc_off` 仅 legacy 镜像、NWISA 置 0 不依赖；`inst_len`
     7-bit；每 µop 的 PC 语义 = bundle 起始 PC（不按 op 累加）；ROB 不再使用
     3-bit halfword `pc_offset`（Pass 3 改由 macro 元数据恢复 PC）。
  5. **BJU/BIQ/pcfifo 必须泛化（Pass 3 前置清单）**：BJU offset 21-bit
     halfword → 32-bit signed byte + 全宽加 + 越界检查；BJU/BIQ 接收 bundle
     PC 基准与 7-bit bundle 长度（call 链接、trap 返回点）；pcfifo 条目每
     CF bundle 一条、length 1→7 bit、携带全宽 PC/CF kind/guard hint；分支
     条件由 GPR compare/cond 改为**谓词 guard**（BJU 需读谓词，依赖 Pass 5
     PRED slice；可拆分为 Pass 3 PC/长度/偏移泛化 + Pass 5 谓词/64-bit
     目标执行）；`PIPE2_EXEC` 57-bit 已有完整 `imm[31:0]`，NWISA 新解释即可，
     但须为 NWISA 定义自己的 BIQ 载荷视图（RV64 冻结的 P2X/P2BX 84-bit 布局
     一个字节不改）。
  6. **decoder 侧不承担**：decoder 不截断目标、不做 MMU/对齐异常的最终实现，
     只输出完整语义字段（`imm` 字节偏移、间接 src、call dst=r31、CF kind、
     guard）；Pass 3/5/7 负责载体/执行/异常。
- **诚实终局（不阻塞 v1，但接口不得封死）**：64-bit PC 贯穿 pcgen/pcfifo/
  BJU/ROB/MMU/CSR；当 NWISA 成为主架构且需要 >40-bit 地址空间时由 Pass 3+
  扩展。D0 冻结接口以 `PC_W`（40→64）参数化，不写死 15-bit/40-bit 字段。

#### 2.3.2 `inst_len` 载体裁决（Q4）

- `macro_t.inst_len` 5→**7 bit**（字节，覆盖 8..64；64 需 7 bit）。作为
  uISA v0.3 加法扩展写入 `uisa_spec.MACRO_FIELDS`（47→49 bit）；D1 重新
  生成 Verilog/SV/Python 偏移并回归 Pass 1/2 shadow（RV64 的 2/4 值语义不变）。
- `isa_meta` **不**承担 norm 长度（避免长度语义分裂）；可存冗余副本供
  debug/trap。
- `pc_off[14:0]` 保持 legacy 镜像；NWISA 不使用。ROB/RTU 现 `pc_offset[2:0]`
  halfword + `IR_LENGTH` 1 bit 的整条链在 Pass 3 改为 macro PC+len 元数据；
  NWISA 路径不得依赖 `IR_LENGTH`。

### 2.4 PRED / 64 GPR / TEMP 后端承载与 µISA 字段（Q5–Q8）

#### 2.4.1 架构寄存器模型（D0 冻结）

| 域 | 架构数量 | 语义要点 | µISA 类/字段 |
|---|---:|---|---|
| GPR | 64（r0..r63） | r0 恒 0，写 r0 丢弃但操作/内存/异常效应照常；r31 = 架构链接寄存器（`call` 写 PC+len；`ret`=jmp r31） | class=INT，idx 6-bit（正好 0..63）；decoder 对 dst=r0 置 `dst.vld=0`、源 r0 保留 `vld=1`（沿用 uop-spec §8） |
| PRED | 32（p0..p31），各 1 bit | p0 硬连真只读；cmp 对写偶基址 p2..p30（15 对）；谓词逻辑/carry cout 写 p1..p31；写 p0/奇 pd = 格式级 ILLEGAL（DLC-07/08/09） | class=PRED，idx 6-bit（低 5 有效）；`pred_src`/`pred_dst` 及 `srcN`（PRED_OP）按 §2.4.4 |
| TEMP | 16/bundle（@0..@15） | write-once、bundle 作用域、定义先于使用、跨 `;;` 可读不可重写、`.end` 死亡；不参与异常/上下文保存；仅 64-bit 整数值 | class=TEMP_INT，idx=@n（1:1 无转换表，`nwisa.md` §14）；TEMP_FP/VEC 保留未来 |

#### 2.4.2 PRED 后端 slice 裁决（Q5）

- **独立 32-entry PRED RAT + 独立物理 PRED 文件（1-bit × 物理项）**。
  推荐物理项 64（可配 32–96；物理 tag 6–7 bit），p0 硬连常量真、无 rename
  分配；物理 payload 只有 1 bit（PRF 位宽极小），成本主要在 RAT/端口/检查点/
  free list 控制，不在数据存储。
- 理由：整数 PRF 96/192 对 64 GPR 已紧张，谓词并入整数 PRF 每谓词占一个
  64-bit 物理寄存器不可接受；位片方式 port/rename/commit 逻辑会与整数通道
  耦合且无谓词恢复语义。独立 slice 与 README Pass 8 “Flags backend 独立
  RAT/PRF”路线一致，且 checkpoint 恢复只需增加一小类（PRED 快照窄）。
- **端口/原子性要求（Pass 5 预算）**：4-wide 发射最坏 4 个 cmp 同拍 → 8 个
  谓词 pair 目标/拍；RAT 写口/空闲分配需支持 pair 原子分配（2 tag/op），
  或由 rename 侧反压节流（不得违反 bundle 原子/顺序）；谓词读口最坏每 µop
  1 个（guard/pq/cin）+ 谓词逻辑 2 源；p0 读映射常量。失败/恢复：预测
  flush 恢复 RAT checkpoint 的 PRED 类；异常/上下文切换保存 32×1b 架构
  谓词（与 signal frame/GPR 一起，`nwisa.md:350-352`）。
- **排序（能否先用无谓词子集？）**：不把 PRED 做成“可选架构模式”；但允许
  **解码/映射验证与硬件 bring-up 分阶段**：D0–D4 字段级/映射 golden 验证
  不需要 PRED 物理资源；若首个 NWISA 执行 smoke 需要在 PRED slice 落地前
  进行，可使用**仅 p0（无谓词写、无 guard 读非 p0）的受限 bring-up 配置**
  作为临时验证态（非架构模式、不作为合同 gate）；任何含 cmp/谓词逻辑/carry/
  非 p0 guard 的 bundle 在 slice 落地前标记 UNSUPPORTED/不执行。端到端
  NWISA 语义门必须在 Pass 5 PRED slice 完成后才开。

#### 2.4.3 64 GPR / TEMP slice 裁决（Q6）

- **GPR**：NWISA 配置整数 RAT 扩为 **64 架构项 + r0 硬连**；整数 PRF 目标
  **192 项**（可配 160–192；6-bit 架构索引不变，物理 tag 7→8 bit，Pass 4/5
  内部实现），3× 比例依据 `nwisa.md` §15 冻结评估。现有 33 项中的合成
  `reg32`（split 临时）在 NWISA 配置由 TEMP slice 取代，不占 GPR RAT。
  RV64 构建保持 33/96 配置不变（生成器配置选择，Pass 1/2 既有基线不失真）。
- **TEMP slice**：独立于 GPR PRF 的 **TEMP rename/PRF**：
  - 逻辑引用 `@n` 已在 `logical_uop_t` 中表示为 `TEMP_INT idx=n`（1:1，
    不引入转换表）；
  - rename 维护**当前 bundle 的 16 项 @n→物理 temp tag 映射**（bundle 首
    µop 建表/写时分配，bundle 内读查表，遇到 `last` 结束表）；物理 temp 池
    推荐 64–96 项（≥16；由 free list 分配，池空自然反压 rename），64-bit
    整数数据；
  - **write-once**（bundle 内重复写由 checker 拒绝，硬件不保证检出）；
    无 WAW/WAR rename 历史；**无 checkpoint/异常保存**（异常/提交/flush
    时整 bundle 释放窗口/物理 tags）；`;;` 不产生额外元数据。
  - 理由：若把 `@n` 放入整数 RAT，需 16 个架构 temp 名 + 推测恢复；而
    temp 无架构可见性且生命周期 bundle 局部，独立窗口/映射即可，减轻整数
    RAT/PRF 压力（`nwisa.md:134-146`、§15 “temp 走独立小 PRF 进一步减压”）。
- **r0 复用**：现有 x0 硬连逻辑泛化为 r0（读常量 0、写丢弃、不分配物理）；
  decoder 侧 dst.vld=0 规则同 uop-spec §8（RISC-V 先例）。
- **排序**：64 GPR/192 PRF、TEMP slice、PRED slice 属 **Pass 5 执行能力**
  范畴（或 Pass 4/5 后端扩容里程碑）；**D0–D3 及 D4 字段映射验证不依赖它们**；
  首个 NWISA 端到端执行门必须在三者落地后（可先用 r0..r31/p0 受限 smoke 但
  不作为架构 gate）。

#### 2.4.4 `pred_src/pred_dst` 语义判别表（Q7，D0 冻结）

| 操作类/场景 | `pred_src` | `pred_dst` | 判别依据 |
|---|---|---|---|
| 白名单 ALU（add/sub/and/or/xor/not/sll/srl/sra/mov 伪）带 guard | guard 谓词（`PREDICATED=1`） | 无（dst 仍架构目标） | opcode presence 变体 → decoder 置 `PREDICATED=1`；guard p0/无 guard → `PREDICATED=0`, pred_src.vld=0 |
| `(pq) jmp/call` | guard 谓词（`PREDICATED=1`） | 无 | 同上；guard 假=不发生控制流、call 不写 r31 |
| `sel.d rd, pq, ra, rb` | pq（`PREDICATED=0`，pq=p0 保留 vld=1） | 无 | `op_class=SEL_CMOV`, FN=CSEL；真选 ra(src0)，假选 rb(src1)（D0 冻结真假源序） |
| `cmp.<cond>.<sz> pd, ra, rb` | 无 | pair 基址 pd（偶 p2..p30） | `op_class=CMP_TEST`, FN=CMP；cond 在 `attributes[3:0]`（扩展 10 cond 编码）；pair 写原子语义由 CMP_TEST 隐含（不另设判别位） |
| `add.c/sub.c` | 无 | cout 单谓词 p1..p31 | `INT_ALU` 新 FN ADD_C/SUB_C |
| `adc/sbc` | cin 谓词（p0 合法） | cout 单谓词 p1..p31 | `INT_ALU` 新 FN ADC/SBC；`pred_src`=cin 与 guard 用 `PREDICATED` 区分（carry 非白名单不可 guard，PREDICATED=0） |
| `pand/por/pxor` | 无 | 目标谓词 p1..p31 | `op_class=PRED_OP`；源走 `src0/src1.class=PRED` |
| `pnot/pmov` | 无 | 目标谓词 p1..p31 | `PRED_OP`；源走 `src0.class=PRED`（或统一 src0 桥接） |
| 其余无谓词操作 | invalid | invalid | 默认 |

- 结论：**不需要新增判别字段**；`op_class+function_id` 足以区分，guard 用
  `PREDICATED` 位，carry/cmp/PRED_OP 由 FN 定义；同名字段多义性在 D0 字典中
  逐 op_class 固定。`attributes[3:0]` cond 扩到 10 cond（在保留码位分配
  LE/GT/LEU/GTU；D0/D1 生成器同步）。

#### 2.4.5 `attributes`/`result_mode`/`imm` 扩展（Q8，uISA v0.3 diff 摘要）

- `attributes` 12→16 bit（低位保持全部 RV64 既有分配）：
  - `[12]` **PREDICATED**：`pred_src`=guard；假守卫不产生架构写/副作用；
    谓词化 ALU 用 merge-preserve 写回（见下）且 commit/trace 过滤按
    `PREDICATED`+guard 结果处理（D5/Pass 4 规范）。
  - `[13]` **BE**：大端访存数据字节序。
  - `[14]` **SO**：强序访存（`.so`；仅普通 load/store 含 ldx/stx，DLC-16）。
  - `[15]` 保留（未来扩展；不分配给 bundle atomic——那由 commit_kind 承载）。
- `RESULT_MODE` 新增 `MERGE64=8`（或 D0 指定空闲值）：谓词化 ALU 单 µop
  假守卫写旧目标值；rename 把旧目标作为隐含第三源（或执行侧读旧值 merge），
  架构观察等价“不写回”（`nwisa.md:295-299`）。其余 `.w` 用现有 W32，
  load 符号/零扩展用 SEXT/ZEXT，AMO.w 旧值符号扩展用 W32 组合。
- `imm`：NWISA logical µop 配置 **IMM_W=64**（`imm[63:0]`，`imm_kind=INLINE`
  为主）；literal 最多 64-bit 且出现率不低（编码文档 §4 smoke 7.95% /
  synthetic 24.83% ops 的 literal 需求），不走 POOL 热路径；分支偏移仅用
  低 32 bit（signed byte）。RV64 逻辑 μop 保持 32-bit imm（配置参数化，
  冻结 P2X/P2BX 84-bit 视图不改）。
- 新增 logical µop 字段 **`fault_slot[3:0]`**（§2/§3.3；RV64 恒 0）。
- 新 FN/枚举清单见 §5（Q16 演化 diff，D1 生成器/回归与 D0 fiel diff 表
  落地）。

### 2.5 格式级合法性信任模型与 DLC 硬件/软件边界（Q11）

**裁决总纲：格式面零信任，硬件全检 decoder 可判定 DLC；仅信任不可观测的
编码义务与软件/checker 责任项。** 依据：`nwisa.md` §13.8(a) 冻结条款
“格式级非法：解码器**必须**检出并报 ILLEGAL（macro.exception_class 权威）”，
不可重开；§13.8(b) 明确依赖级非法行为未定义、硬件不保证。因此不能以
“假设软件已验证二进制”为由削减 DLC 检查；实现复杂度通过表驱动生成
（golden JSON 同源）+ DBQ 暂存流水化缓解，而不是删检查。

| 规则 | 分类/处置 | 说明 |
|---|---|---|
| DLC-01 fmt 非法/未分配 | **硬件必检** | 且触发不可定界 framing 停止策略（C2） |
| DLC-02 header reserved≠0 | **硬件必检** | |
| DLC-03/04 LITREF 索引/pair 边界 | **硬件必检** | |
| DLC-05 非规范 64b literal 接受 | **硬件必须接受并解全 64b** | 非拒绝规则（class C） |
| DLC-06 未用 O operand bytes 非 0 | **硬件必检** | |
| DLC-07/08/09 谓词目标域（p0/奇 pair） | **硬件必检** | |
| DLC-10/16 modifier 合法性（atomic .be/.so 等） | **硬件必检** | |
| DLC-11 X 溢出 Σaux>4*nX | **硬件必检** | 前缀和逻辑本就需要 |
| DLC-12 grp_mask 约束（last_op_slot） | **硬件必检** | 共享 real-op 扫描 |
| DLC-13 保留位=0 + literal 角色冲突 | **硬件必检** | |
| DLC-14 D opcode 保留/操作数域/not 约束 | **硬件必检** | |
| DLC-15 容量不变量 | **编译期 catalog 校验**（非运行时） | 16 格式静态目录已 OS 验证；fmt 合法即槽结构固定，无须运行时重算容量 |
| DLC-17 sentinel 字段全 0/grp/引用检查 | **硬件必检可判定部分** | “未用槽必须填 sentinel”的 fill 义务 **encoder contract，decoder 不可检测 ⇒ 信任** |
| DLC-18 0xB2–0xFF 预留 opcode | **硬件必检** | |
| DLC-19 操作数类别 schema（含地址仅 GPR 等） | **硬件必检** | 按机读 opcode schema 生成表 |
| DLC-20 内存偏移 literal width0/范围 | **硬件必检** | literal 解析后比较 |
| DLC-21 CF/trap 放置与计数 | **硬件必检** | 全局 real-op/group 扫描 |
| DLC-22 空 bundle | **硬件必检** | |
| DLC-23 分支偏移 LITREF width0 only | **硬件必检** | |
| 取指目标 32-bit 对齐 | **取指运行时异常**（非 decoder DLC ILLEGAL） | 由 fetch/pcgen 检查并报 fetch-alignment；目标“是否真实入口”=软件义务信任 |
| 依赖级非法（R6 同 group RAW/WAW、`@n` def-use 序/跨 `.end`） | **软件/checker 责任，硬件不保证**；可选 debug 检查 | `nwisa.md` §13.8(b)；不得进关键路径作为架构义务 |
| 编码 canonical 化/去重/未用槽填充/signed32→32b | **信任 encoder，不可观测** | decoder 接受非规范 64b（DLC-05） |
| `{rc=N}`/hints | 逻辑层注解，不编码 | 无 decoder 字段 |

- **DLC 负向验证门（D1/D3 硬门）**：DLC 负向穷举矩阵覆盖 23 条 × 格式/
  字段/边界组合；RTL 输出 `rule_id` 与 golden `decoder.py` 精确一致（含
  DLC-05 accept 正向与非法路径）；fuzz/mutation 证明活位翻转报错、未用位
  不误报。非法路径 golden 权威（Lane A 先例）。

### 2.6 取指缓冲与 bundle 重组架构（Q14）

- **现状约束**：IBUF 32×16b = 512b，恰好一个最大 bundle、无余量；每拍取指
  128b（16 B，8 halfword），最大 bundle 至少 4 拍才能取齐；LBUF 16×16b=256b
  不足；`32_start`/halfword 机制是 RVC 逐条边界判别，不适合 NWISA 固定槽目录。
- **裁决**：
  1. **NWISA 前端不复用 RVC IBUF 语义**；新增 **FAB（Bundle Assembly Buffer）**
     ：32-bit syllable（word）粒度的环形缓冲 + 字节/word 指针 + per-word
     valid + PC 偏移元数据；容量 **≥128 B（2×最大 bundle）**，推荐 192–256 B
     以吸收对齐（bundle start 4B 对齐，可落在 128b line 内偏移 0/4/8/12）、
     跨 line/跨拍和重定向重叠；每拍从 IFU 128b 流写入 4 个 32-bit syllable。
  2. **bundle 定界**：bundle 起始 32-bit 词 header；`fmt[5:0]` 查 16 目录得
     长度（8..64 B）与槽布局；顺序 next PC = pc + len；无需 stop bit/逐条长度
     链；不存储/使用 `32_start`。跨 line 只需从 FAB 按 bundle 起点的 4-word
     移位组装；重定向目标仅做 32-bit 对齐检查（异常在 fetch 侧）。
  3. **LBUF**：NWISA 模式 v1 **禁用/tie-off**（性能特性，不影响正确性；
     未来可重定义为 bundle loop buffer ≥64 B）。
  4. **DBQ/FAB 分离**：FAB 存原始字节（未解码），DBQ 存解码后 DBR（§2.1）；
     两者容量独立预算。DBQ 契约见 C10。
  5. **µop cache / bundle cache**：允许作为**实现侧**时序/性能缓解（
     `nwisa.md` §8.1 实施门明确允许 decode 流水化/µop cache），不阻塞 v1，
     不替代 FAB/DBQ，不改编码。
  6. **取指带宽事实**：128b/拍决定小 bundle 流吞吐上限（64b 1-op ≤2/拍）；
     D2 验证跨 2–4 cache line/跨页 bundle、重定向/backpressure/flush 无丢字
     错序、孤儿 continuation（recon §15 R1/R2）。

### 2.7 集成矩阵确认与 A→B 迁移契约（需求 8）

- **确认方案 A 为主线**（IFU 内插件化：复用 C910 icache/MMU/PTW/预取/重定向/
  预测框架，旁路 RVC predecode/ibuf，新增 bundle framer/assembly/decoder/
  egress，4-wide 分块发射），并做以下**细化约束**：
  1. A 的 vendor IFU 改动必须**纯加法 + `ifdef NWISA_FRONTEND`（或生成式
     单路径）**；默认 RV64 构建 netlist 与基线逐位一致；每一步 CI
     `ci/baseline` + `ci/floor` 回归（recon R9，`README.md` §5）。
  2. **所有 NWISA 新逻辑放 `core/rtl` 新模块**（如 `ct_nwisa_bundle_framer`、
     `ct_nwisa_decode`、`ct_nwisa_dbq`、`ct_nwisa_uop_emit`/packer）；vendor
     IFU 只在 `ifdp→ipdp` 取指流/PC tap 点和 IFU→ID 边界做 ifdef 旁路/接线；
     不把 bundle 逻辑深嵌 vendor RVC 状态机（降低回归风险、便于 B 替换）。
  3. 方案 C（13-wide 全后端）**明确不纳入首个 decoder RTL 交付**，仅未来
     benchmark 实验可选；与“RV64 先跑通”序贯冲突且后端重构不现实
     （recon §12 已在成本/风险栏否决为首发）。
  4. **方案 B 作为可替换后手**保留（若 A 的 vendor IFU 纠缠风险 R9 恶化或
     需独立前端）；A 的接口设计必须使 B 可无障碍替换。
- **A→B 迁移契约 = BFI（Bundle Frame Interface，D0 冻结）**：
  - BFI 是 fetch/assembly 与 decoder 之间的**唯一数据边界**，源无关：
    ```
    bf_valid / bf_ready            // 流控（bundle 粒度）
    bf_data[511:0]                 // BF 原始字节，最多 64B；小端字节序，
                                   // byte0 = bundle 起始 PC 处字节；>len 位无关
    bf_len_bytes[6:0]              // 8..64（非法 fmt 特例见 C2）
    bf_pc[PC_W-1:0]                // bundle 起始 PC 全宽（PC_W 参数化 40→64）
    bf_fetch_exc_vld               // 取指/MMU 异常旁带
    bf_fetch_exc_vec[4:0]          // 取指异常向量（映射到 macro exception_class）
    bf_redirect_vld / bf_redirect_pc[PC_W-1:0]  // 前端重定向入口（由 BJU/RTU 驱动）
    flush                          // 与下游一致的重定向/取消冲刷
    ```
    - 顺序保证：BFI 按 program order 交付 bundle；重定向时 producer 丢弃
      陈旧 frame、从 redirect PC 重起；consumer 见 flush 按 C8 清 DBQ/发射。
    - **A 实现**：C910 `ifdp` 128b 流 + PC tap → `ct_nwisa_bundle_framer`/
      FAB → BFI；预测/重定向由 C910（按 §3.4 扩宽后的）BTB/BHT/RAS/pcfifo
      驱动，经 wrapper 输出 `bf_redirect_*`/预测提示。
    - **B 实现**：独立 NWISA mini-frontend（共享 icache/MMU 读口或独立取指
      子系统）→ 同一 BFI；decoder/DBQ/egress/µop packer/ID 插件**完全不变**。
    - **隔离性断言**：decoder 及下游模块不得引用任何 C910 ibuf/precode/
      `32_start`/BHT/BTB/pcfifo 内部信号或 RVC 73-bit 字格式；BFI 不含
      RVC/向量元数据；预测只经独立 prompt 接口传入（hint-only）。
    - **A→B 迁移步骤**：替换 BFI producer+prediction wrapper；保留同一
      BFI 回归语料（跨行/重定向/异常/backpressure）与字段级/架构 trace 门；
      vendor IFU 改动可整体 `ifdef` 排除或删除，后端/decoder 零改动。

### 2.8 解码 lane × Pass 依赖与排序（需求 5）

#### 2.8.1 阶段 1 纪律（一票否决）

- 默认 RV64 构建（无 define）netlist/行为逐位不变；所有 NWISA 工作以
  **新文件/`ifdef`/生成式配置**进入，不改写 RV64 既有路径。
- 每步必跑 `ci/baseline` + `ci/floor`；shadow/parallel/switch 矩阵沿用 Pass
  2 先例（`README.md` §5.2、`INTEGRATION2/3/4-CONTRACT`）。
- NWISA 不得成为 Pass 2d/3/4/5/6/7 的前置阻塞；并行 lane 写域不相交：
  `doc/arch/nwisa/`、`core/nwisa/`、新 `core/rtl/ct_nwisa_*`、新 `core/tb`
  NWISA harness；只有 D2 vendor IFU ifdef 接线与 D4 ID/IR 集成触碰 vendor
  文件，须单列协调并保持默认构建不变。

#### 2.8.2 Lane 依赖矩阵

| Lane | 可立即启动？ | 硬依赖 | Pass 依赖（阻塞点） | 备注 |
|---|---|---|---|---|
| **D0 契约与语义仲裁** | **现在**（本文为输入） | recon + 冻结文档 + 本文 | 无 | 产出 `doc/arch/nwisa/decoder-contract.md` + uisa_spec/golden 字段 diff 表；不写 RTL |
| **D1 golden 表/语料/工具** | **现在，与 D0 并行** | `golden_decode_tables.json` / `decoder.py` / D0 字段命名 | 无 | 表驱动生成 D3 RTL 表 include；DLC 23 条负向穷举；Lane A JSONL/白名单/4-state 骨架；可先于 RTL |
| **D2 取指/预译码/bundle 组装** | **D0 后设计即可启动；非 CF RTL 可并行** | D0（BFI/FAB/DBQ、C2 策略、缓冲容量） | **Pass 3**（pcfifo/BJU length/PC/offset 泛化）+ **Pass 5**（谓词 guard/BJU 目标执行）完成后才能闭合真实 CF/重定向语义；预测器接口 D2 设计可按 §3.4 先行 | vendor IFU ifdef tap/bypass；FAB/DBQ/BFI 在 core/rtl；默认构建净表不变；跨 line/重置/异常 flush 验证 |
| **D3 解码核心** | **D0/D1 后立即** | D0 + D1 | 无（纯解码） | header/目录/slot/A6/X/D/L/sentinel + DLC-01..23；DBR 输出；时序/面积评估（X ~7 级）；可流水化，不阻塞 |
| **D4 µISA 映射/打包与集成** | 映射表生成：D0 后；独立 golden 差分：D1+D3 后 | D0（字段/映射约定、pred/attr/fault_slot）| **C910 shadow/parallel**：需 D2+D3 + **Pass 3**（PC/长度/macro 元数据）；**switch/端到端执行**：需 **Pass 4**（Macro ROB/GROUP 原子/isa_meta）+ **Pass 5**（PRED/64GPR/TEMP 执行）+ **Pass 6**（`.be/.so`/ldx/stx LSU）+ **Pass 7**（异常/返回点/特权） | 独立 RTL harness（decode→map vs golden）可先行，不需任何 Pass；C910 集成占位 shadow 需协调 vendor ID/IR 接口 |
| **D5 系统/异常/提交语义** | D0 后契约设计（客户端字段已冻结） | D0 + D4 | **Pass 4**（Macro/µop ROB、fault slot/isa_meta/中断边界）+ **Pass 7**（trap/返回点/CSR 上下文） | 不在首个 decoder RTL 里程碑硬阻塞；D0 先留字段/表契约 |

#### 2.8.3 Pass 3/4/5/6/7 对 decoder 的前置需求（PIN 清单）

- **Pass 3（decoder 侧可见的最小泛化）**：
  1. 全宽 bundle PC 旁路（pcfifo/Macro Table 每 macro 一条；IR_PC/pc_off 不
     再权威）+ bundle len 7-bit（`macro_t.inst_len`）贯穿 ID/IR/IS/ROB；
  2. ROB PC 恢复去掉 3-bit halfword `pc_offset` + `IR_LENGTH` 1 bit 依赖，
     改按 macro PC+len（或 sequential PC）；
  3. BJU offset 21-bit halfword → 32-bit signed byte（`imm[31:0]`）+ 全宽
     字节加法 + 越界/canonical 检查；基准 = bundle 起始 PC；
  4. pcfifo 条目每 CF bundle 一条，length 7-bit、全宽 PC、CF kind/pred hint；
  5. 为 NWISA 分支/链接/trap 返回提供 bundle PC/len 路径（call r31=PC+len，
     trap 下一入口，fault 重执行入口）；
  6. 64-bit 间接目标通路（BJU 读 GPR 全值 + 对齐/canonical 检查）。
  - **诚实终局**：64-bit PC 全链（PC_W 参数化）后续扩展；v1 40-bit + canonical
    检查可满足 C910/Sv39 地址空间与语义正确性（不静默截断）。
- **Pass 4**：Macro ROB/µop ROB 双层退休；单 macro 展开 ≤64 µop；GROUP
  原子提交（任一 fault 全 macro 不提交）；bundle 边界中断采样；min fault_slot
  仲裁；isa_meta 表（核心记录+raw sidecar）；trap/fault 返回点二分；跨拍
  continuation 聚合（first/last/group_seq/macro_t 相等）。
- **Pass 5**：PRED RAT/PRF（独立 32/64；pair 分配；checkpoint/异常保存）、
  64 GPR RAT + 160–192 PRF、TEMP slice、BJU 谓词 guard 读/执行、NOP/carry/
  PRED_OP 执行、64-bit 目标/canonical fault、`MERGE64` merge-preserve 写回/
  false-guard commit filter。注：Flags backend 独立 RAT/PRF 路线与 PRED 合并。
- **Pass 6**：LSU 通用化（`.be` 字节序、`.so` 强序、ldx/stx 无缩放索引、
  非对齐动态拆分门控、AMO/LR/SC 属性与 aq/rl 排序、SC dst_preg 侧信道保留）。
- **Pass 7**：异常分类/特权插件（exception_class 映射、syscall/ebreak 陷入、
  trap 返回点、CSR/signal frame 保存 64 GPR+32 PRED+PC、无 `@n`；illegal/
  fetch exception 集成；上下文切换）。

#### 2.8.4 可立即开始 vs 必须等待（汇总）

- **现在并行可做**：D0 契约与 uISA diff；D1 golden/表生成/语料/DLC 负向
  harness/差分框架；D2 BFI/FAB/framer/DBQ 设计与非 CF RTL；D3 解码核心 RTL +
  golden 差分 + 时序评估；D4 映射表与独立 decode→map 差分；DBQ/DLC/打包
  断言与定向/随机测试基础设施。
- **必须等待**：vendor IFU 的 CF/重定向/pcfifo/BJU/预测语义改动（Pass 3/5）；
  C910 ID/IR shadow 的真实 PC/长度/分支元数据（Pass 3）；PRED/64GPR/TEMP
  物理实现（Pass 5）；Macro ROB/isa_meta/原子提交/中断边界（Pass 4）；`.be/
  .so` 执行（Pass 6）；端到端 switch/trap/异常（Pass 4+7）。任何会改变默认
  RV64 构建或阻塞 Pass 2d/3/4 的工作均不得启动。

---

## 3. 其余裁决细节（Q9/Q10/Q12/Q13/Q15/Q16/Q17）

### 3.1 AMO/LR/SC 与 `.aq/.rl`（Q9）

- 采用既有 µISA 载体：`LOAD/LD_AMO`（pipe3 atomic-half 标记）、既有
  `INT_ALU` 9 个 AMO 函数（SWAP/ADD/AND/OR/XOR/MIN/MAX/MINU/MAXU）、
  `STORE_ADDR/ST_AMO`（pipe4 atomic-half 标记）；`LR=LOAD/LD_EXCL`；
  `SC=STORE_ADDR/ST_EXCL`（dst=rd 写 0/1 成功标志）。
- `.aq/.rl`：decoder 解 X modifier 的 `ord` 位，映射到 `attributes[4]` AQ /
  `attributes[5]` RL，复制到该 AMO/LR/SC 展开的所有 piece；需要 C910 旧式
  fence piece 时由 D4 以 `BARRIER/FENCE` 作为同 bundle 内部 piece 加入
  （计入 ≤64 预算；可共享化，见 §2.2）。架构语义由 aq/rl 属性 + Pass 6
  LSU/commit 顺序保证。
- `SC` 的 C910 `dst_preg` 物理 tag 侧信道（`INTEGRATION4-CONTRACT.md` §8）：
  不是 decoder 字段；D4 集成/switch 必须沿用 legacy 物理 tag 路径，保证 SC
  成功写回能到达 `dst`（`ST_EXCL` logical dst 正常分配物理 preg），不得在
  mux 中误替换三字段；纳入 D4 集成验证专项。
- AMO `.w` 旧值符号扩展：`LD_AMO`/ALU 结果路径用 `operand_size=B32` +
  `result_mode=W32`（D4 冻结逐 form；AMO ALU `.w` 的 32-bit 操作与符号扩展
  与 `nwisa.md` §16.4 一致）。LR/SC 仅 `.w/.d`；`.be/.so` 禁（DLC-16/10）。
- 不启用 `ATOMIC` 预留 op_class（保留未来单 µop LSU 原子）；无需新 AMO FN。

### 3.2 `.so`/`.be` 语义落地（Q10）

- decoder 仅输出 `attributes[13]=BE`、`attributes[14]=SO`（从 X modifier
  字节 `{be, ord}` 解出；ord 值域 none/aq/rl/so，DLC-10/16 校验）；**不生成
  额外 fence/barrier µop**（`.so` 是逐访存强序通道，与全局 fence 语义不同：
  `nwisa.md` §11.1/§11.4）。`.be` 仅数据字节序、取指恒 LE。
- 执行语义依赖 **Pass 6 LSU 通用化**（endian/size/alignment/ordering 属性化，
  `.so` 不可合并/不可推测 + 强序排序约束，`.be` 数据字节交换/处理，ldx/stx
  无缩放索引，非对齐拆分的门控写回与单 fault slot/bundle 原子）。
- 在 Pass 6 落地前：decoder 字段/映射验证照常；端到端执行对含 `.so/.be`
  访问按 D4/D5 策略返回未支持/陷阱（不得错误地当 LE/弱序执行）；Pass 6 是
  NWISA 执行门依赖，不阻塞 D0–D3。

### 3.3 fault slot 与 isa_meta 字段级契约（Q12 / Q17 关闭）

- **fault_slot[3:0]**：program order = payload slot-word 序（O 槽升序→D 槽
  H0 bits[31:16]→H1 bits[15:0]）；sentinel/literal/X 不计数；D real 两半各
  占一序号；紧凑编号 0..12。每 canonical op 携带；展开 µop 全 piece 继承
  同 op 的 fault_slot。同 bundle 多故障报 **min fault_slot**（最早 program
  order）；同 slot 内多个异常（如拆分 store 两半/addr+data piece）由 D5/
  Pass 7 定确定性优先级（推荐先发生的具体 cause，例如先对齐后访问）。
- **`macro_t.exception_class`/`exception_valid`**：权威承载 decoder 检出
  ILLEGAL 与取指异常（FETCH_ACCESS/PAGE/MISALIGNED 映射）；
  `exception_class` 取值沿用 uop-spec ISA 无关枚举（ILLEGAL/ECALL/EBREAK/
  LOAD_*/STORE_* 等），Pass 7 负责到架构 cause/CSR 的映射。运行时故障可
  经 macro 汇总或执行 pipe expt 路径，但提交侧必须以 macro 为裁决单元。
- **`isa_meta_ref[7:0]`**：索引**每 macro** 的冷旁表记录；生命周期随 Pass 4
  Macro ROB 分配/释放（decode 写一次，commit/trap 读；冷路径，无需多口高速
  RAM）。记录字段级约定：
  - **核心记录（必选）**：`bundle_pc`（全宽/64-bit，v1 40-bit 高位零/规范
    扩展）、`bundle_len[6:0]`、`fmt[5:0]`、`fault_slot[3:0]`（提交异常时填
    有效值）、`exception_class[5:0]`、`exception_valid`、`dlc_rule[4:0]`
    （可选 debug）、`priv/CF 汇总位`（若需要）；
  - **原始字节 sidecar（推荐/可配置 Assist RAM）**：≤512 bit 原始 bundle
    字节（含 `valid_len`），用于 Illegal mtval/original-bits/debug/反汇编；
    表深 ≥ Macro ROB 项数（8-bit ref 足够编址 256；未用高位为 0 或保留）。
    主存实现可放 SRAM/Assist RAM；写/读端口不进入 decode/rename 关键路径。
  - `mtval` 类语义（故障地址/原始位/etc.）由 Pass 7 按架构映射填充；D0
    只冻结“原始位/PC/槽/类”的可得性与字段布局，`mtval` 具体归档留 D5/
    Pass 7（对 §17 Q17 的字段级契约在此闭合，CSR 细节非本轮阻塞）。
- **返回点二分**（`nwisa.md` §13.7 冻结）：故障类→重执行 bundle 入口；
  `syscall/ebreak` 陷入类→下一 bundle 入口（若该 bundle 控制流生效则为
  分支目标）。硬件由 macro PC/len + CF 解析结果生成；每 bundle ≤1 trap
  （DLC-21）；trap+CF 同 bundle 合法由 DLC-21 检查与断言语义承载。
- **中断**：仅 bundle 边界采样；Pass 4/7 在 macro 完整提交后、下一 macro
  提交前采样，返回点=下一 bundle 入口（含分支目标）。decoder/发射不得在
  bundle 内产生可提交中断点；C8 flush 语义保持一致。

### 3.4 预测接口重定义要点（Q13）

- **BTB/L0-BTB/ind-BTB**：索引/tag 改按 **bundle 起始 PC**（4B 对齐）；
  target 位宽扩到 `PC_W`（v1 40-bit；接口参数 64）；现有 20-bit target 不足。
  条目带 CF 类型（direct jmp/call/indirect jmp/call/ret）以便预测选择。
- **BHT**：保留二值结果预测框架，改为**每 bundle 至多 1 个 guarded CF 的
  结果预测**（按 bundle PC 索引）；v1 不建谓词寄存器值预测试验；无 guard
  的 jmp/call 恒 taken；顺序/条件 guard 预测错由执行解析 flush（hint-only）。
- **RAS**：条目宽度=PC_W；`call` push = **bundle PC + bundle 长度**（下一
  bundle 入口；由 header/fmt 得长度）；`ret` pop；`call/ret` 的 r31 架构写
  仍由执行侧 BJU 完成（RAS 仅提示；call guard 假时不写 r31，需执行语义门控）。
- **pcfifo/BJU**：见 §2.3；pcfifo 每 CF bundle 一条、length 7-bit、全宽 PC/
  CF kind/guard hint；分支条件以谓词 guard，BJU 需谓词输入（Pass 5）与
  32-bit 字节偏移/全宽目标（Pass 3）。直接/间接目标、对齐/canonical 检查
  在 BJU/取指侧（非 decoder）。
- **decoder 侧输出契约**：`BRANCH` op_class + `control_flow_kind`
  （JMP/CALL/RET/INDIRECT_* 按 `uisa_spec.CF_KIND`；RET/INDIRECT 映射，
  D4 冻结表）、`pc_src=1`、直接偏移 `imm[31:0]` 字节、间接目标 `src0` GPR、
  `call` 的 `dst`=r31、guard `pred_src`+`PREDICATED`；预测由 D2 接入，不
  影响 decoder 正确性。

### 3.5 生成时 ISA 选择（Q15）

- 确认 **生成时选择**：NWISA 前端与 legacy RV64 前端在各自构建单路径存在
  （`ifdef NWISA_FRONTEND`/生成配置）；不在同一构建同时编译两套译码器以
  避免面积/时序（`README.md:18`）。shadow 并行仅用于验证构建，不进入默认。
- v1 **不引入运行时 `ISA_MODE`** 与 IFU/ID/IR 边界模式位；但 BFI、logical
  µop（含 REG_CLASS/PRED/TEMP）、macro_t 等均为 ISA 中性，未来 `Architecture
  Context`（`nwisa.md:328-336`）运行时切换可在插件边界加 mux/上下文管理，
  不需要重开前端内部数据格式。

### 3.6 向量/T-Head 遗留（Q16）

- NWISA v1 = Base + P（+ 基本 D）；无 F/V。C910 IFU/ID 的向量 predecode/split/
  `ID_VL/VSEW/VLMUL`/VIQ0/1 路径在 NWISA 前端构建中**整体 tie-off/排除**，
  不进入 BFI/µop 接口；cskyee/T-Head custom 译码仅属 RV64 legacy，不复用。
- 未来 V/M 扩展经 v1 预留 78 个 free O opcode（0xB2–0xFF，v1.0 视为 ILLEGAL）
  + 版本升级 + 新格式/字段演进；不把 RVV 专属元数据通道塞回 NWISA 前端。
- NWISA 索引访存 `ldx/stx`（无缩放）在 NWISA decoder 内直接解为
  `LOAD/STORE_ADDR` + `attributes[10]=INDEXED`（src0=base、src1=index、
  imm=0）；D4 需核对现有 `inst_ldr/str` 动态偏移语义是否等价（无缩放），
  不等价则登记 Pass 6 LSU 需求；不启用 T-Head `shift` 缩放。D0 冻结此映射
  约定。

### 3.7 `nop`（Q17）

- 见裁决表 #17：1 个 `INT_ALU/NOP` logical µop（新 FN，§5），src/dst invalid、
  无副作用、`imm_kind=NONE`、`operand_size`/`result_mode` 取 NONE 默认或
  B64；占 group_seq 与 fault_slot 序号（例如在 op 第 3 位则 fault_slot=3，
  后续 op 从 4 起）。禁止零 µop 旁表记账（会破坏 fault_slot/program-order
  与宏展开计数一致性）。可选微架构：执行侧把 NOP 折叠为 no-op（但 decode
  元数据不丢）。

---

## 4. D0 契约骨架（`doc/arch/nwisa/decoder-contract.md` 必含章节）

> D0 lane 据此起草，逐条款回填本文裁决；oracle/user 评审后冻结。
> 变更需 oracle 复审 + 契约升版。

1. **范围、冻结输入与阶段 1 不变量**
   - 语义/编码冻结引用；RV64 默认构建 netlist 不变门禁；lane 排序（§2.8）。
2. **边界与接口定义**
   - **BFI** 端口/语义/顺序/flow-control/redirect/fetch-exc（§2.7 逐信号）。
   - **Decoder Core 接口**：BF → DBR 字段结构（canonical op 字段 schema、
     `illegal`/`dlc_rule`、real_op_count、fault_slot 分配规则）。
   - **DBQ/发射接口**：§2.1 C1–C14 全部条款；DBQ 最小容量/队列语义；4-slot
     egress 对齐 legacy ID→IR 信号；`macro_t`/`macro_ref`/`first`/`last`/
     `group_seq` 约定；跨界打包与禁止交错；flush/stall/异常/中断。
   - 插件边界 = ID/IR（后端共享）；NWISA 前端独立模块且可被 B 替换。
3. **Bundle 解码与合法性契约**
   - header/fmt 目录/槽布局/X byte-aligned/D 半/sentinel/literal 规则摘要与
     权威表（`golden_decode_tables.json` 同源）；
   - **DLC-01..23 硬件/软件/编译期边界表**（§2.5 逐条）；
   - 非法 bundle 单占位 µop 约定（C2）；DLC-01 不可定界 framing 停止策略；
   - 取指异常优先级/映射；依赖级非法不保证（§13.8(b)）；目标真实入口/
     32-bit 对齐责任划分。
4. **Bundle/Macro 元数据契约**
   - `bundle = 1 macro_t`；`commit_kind=GROUP` 语义；展开 ≤64；
   - `macro_t` 字段定义（uISA v0.3：`inst_len 7b`；`pc_off` legacy 不依赖；
     exception/isa_meta/serial/privileged/assist）；
   - full bundle PC 旁路（pcfifo/Macro Table）与 `PC_W` 参数化；next-PC/
     长度语义；call/link/ret/trap/fault 返回点元数据来源；
   - `group_seq` 语义澄清（µop 序号 ≠ `;;` group）；`first/last/macro_ref`；
   - `fault_slot[3:0]` 字段/编号/多故障 min 仲裁。
5. **µISA 映射与字段 diff 契约（D4 依据）**
   - op_class/function_id 新增与映射表（§5 diff）：NOP/carry/PRED_OP/CMP cond/
     SEL/LOAD/STORE/AMO/indexed/BRANCH/RET/SYSTEM/BARRIER；
   - `pred_src/pred_dst` 判别表（§2.4.4）；`attributes[15:12]`；`RESULT_MODE
     MERGE64`；`IMM_W=64`；`TEMP_INT @n` 1:1；r0/p0 canonical 规则；
   - 逐 op 展开 piece 表（AMO/LR/SC/STORE/分支/系统/fence/nop）与最坏展开
     ≤64 证明；`.aq/.rl` fence 策略；`ldx/stx` 无缩放映射；
   - 与 Pass 2c 冻结视图隔离说明（P2X/P2BX 84-bit 不改；NWISA 新视图）。
6. **寄存器/后端契约**
   - 64 GPR/r0、32 PRED/p0、16 TEMP 模型（§2.4.1）；
   - PRED RAT/PRF slice（§2.4.2）+ 端口/pair 原子/checkpoint/保存；
   - 64 GPR RAT/PRF 160–192 + TEMP slice（§2.4.3）；配置选择与 RV64 隔离；
   - 排序：D0–D4 逻辑验证 vs Pass 4/5/6 物理执行依赖。
7. **异常/提交/系统契约**
   - illegal 权威在 macro.exception_class；fault slot/isa_meta 核心记录字段
     表与 raw sidecar；trap/fault 返回点二分；中断 bundle 边界；非法/取指
     优先级；Pass 4/7 实现接口；
   - 与 `nwisa.md` §13 逐条对照表（不改语义，只映射实现字段）。
8. **取指/预测/缓冲契约（D2 输入）**
   - FAB 最小容量/结构、LBUF tie-off、无 `32_start`、bundle framing/对齐/
     跨 line/跨页规则；
   - 预测接口要求（BTB/BHT/RAS/pcfifo 扩宽/语义）；pcfifo 7-bit length/每
     bundle 一条；预测 hint-only；
   - 方案 A 的 vendor IFU ifdef/默认净表纪律 + BFI 可替换 B 要求；
   - 方案 C 不纳入首发。
9. **构建/验证/门禁**
   - 生成时选择/ifdef 矩阵（default/shadow/parallel/switch，NWISA 独立）；
   - D1 golden 表同源生成/--check；DLC 负向 23 条矩阵；字段级差分（golden
     decode 模型）；架构 trace 通道（模拟器，`toolchain-design.md:600-638`）；
     mutation/覆盖/跨行/flush/斜边界/重定向/backpressure 用例；
     Lane A JSONL/白名单/4-state 先例；
   - CI baseline/floor 每步回归；可观测性/monitor 端口。
10. **排序与风险登记**
    - §2.8 lane × Pass 依赖矩阵/PIN 清单；最坏展开/PRED 端口/BJU 泛化/
      isa_meta 容量/FAB 时序等风险与缓解；Q16 演化项跟踪表。

---

## 5. µISA v0.3 演化 diff 提案（Q16 对应；D0 记录、D1/D4 落地）

> 原则：全部**加法**；RV64 既有低位/既有 FN/既有字段语义不变；冻结的
> P2X/P2BX 84-bit 视图不改（NWISA 新消费者视图在 D4/Pass 5 定义）。

| 项 | 现状（uisa_spec v0.2） | NWISA v0.3 提案 | 影响 |
|---|---|---|---|
| `macro_t.inst_len` | 5 bit | **7 bit**（字节 8..64） | MACRO_WIDTH 47→49；uisa_defs 重生成；Pass 1/2 shadow 回归（值 2/4 不变） |
| `logical_uop.attributes` | 12 bit | **16 bit**：`[12]` PREDICATED、`[13]` BE、`[14]` SO、`[15]` rsvd | 低位分配不动；NWISA 视图携带新位 |
| `logical_uop.fault_slot` | 无 | **4 bit**（新增字段；RV64 恒 0） | NWISA meta；D0/D1 生成偏移 |
| `imm` 宽度 | 32 bit | NWISA profile 配置 **IMM_W=64**（生成器参数；RV64 保持 32） | NWISA logical 宽度按配置增大；literal64 内联 |
| `RESULT_MODE` | 0..7 | 新增 **MERGE64=8**（谓词化 ALU 旧值 merge） | 枚举加法；D4 映射 |
| `INT_ALU` FN | 0x00..0x16 | 新增 **NOP、NOT、ADD_C、ADC、SUB_C、SBC**（建议 0x17..0x1C 或 D0 分配空位） | 0x17–0x1C 空闲（0x17 起；D0 与生成器固定） |
| `CMP_TEST` FN | 未分配具体 FN（类保留） | **CMP=0x60**（单 FN + `attributes[3:0]` cond；cond 扩 10：eq/ne/lt/le/gt/ge/ltu/leu/gtu/geu，分配 LE/GT/LEU/GTU 到保留码位 6..9） | `pred_dst`=偶 pair 基；pair 原子写 |
| `PRED_OP` FN | 无 | **PAND/POR/PXOR/PNOT/PMOV**（建议 0xF0..0xF4，FN 空间空闲；避开 0xFF ILLEGAL_OP） | 谓词逻辑；源走 src0/src1 PRED，目标 pred_dst |
| `SEL_CMOV` | CSEL 0x70 | 复用 CSEL；`pred_src`=pq，真选 src0/假选 src1（D0 冻结真/假源序） | 映射约定，无需新 FN |
| `LOAD/STORE_ADDR` | LD/LD_EXCL/LD_FP/LD_AMO、ST/ST_EXCL/ST_FP/ST_AMO | NWISA 复用；`ldx/stx` 用 `attributes[10]=INDEXED`（无缩放），AMO/LR/SC 见 §3.1；`.be/.so` 走 attributes[13/14] | P2CX RV64 语义不变；NWISA D4 逐 form |
| `ATOMIC`（11） | reserved | NWISA v1 **不使用**（保留未来单 µop） | — |
| `BRANCH` FN | JMP/CALL/RET/JMPR/CALLR/BRCC | NWISA 复用 JMP/CALL/RET/JMPR/CALLR；guard=`pred_src`+PREDICATED；direct 偏移 `imm[31:0]` 字节；call `dst`=r31；无 BRCC（条件=谓词） | CF_KIND/BIQ 视图 D2/D4 扩展 |
| `BARRIER` | FENCE/FENCE_I/SFENCE/DRAIN/CACHEOP | NWISA `fence→FENCE`、`ifence→FENCE_I`；`.so` 不展开 barrier；旧 csky 定制不复用 | — |
| `SYSTEM` | ECALL/EBREAK/MRET/... | NWISA `syscall→ECALL`、`ebreak→EBREAK`；返回点下一 bundle 由 Pass 4/7 | — |
| `PRED`/`TEMP` 字段语义 | pred_src/pred_dst 统一条件字段 | §2.4.4 判别表冻结；`@n`=TEMP_INT idx n（1:1） | 无转换表 |

**D0 待固定的小项（不阻塞架构）**：建议 FN 具体数值表由 D0/D1 与
`uisa_spec.py` 空位比对后钉死（本文给建议区间/原则；必须保证是加法、无冲突、
生成器单一事实源）。

---

## 6. 实现门、风险与未决（微架构自由项）

1. **时序门（R3）**：D3 的 X byte-aligned ~7 级 + 前缀和/8:1 byte mux 是首要
   时序风险。已裁决实现侧只能流水化/µop cache（编码不可改）；DBQ 解耦
   发射路径；D3 交付需给时序/面积评估与流水级方案。
2. **DBQ/FAB 面积**：FAB ≥128 B + DBQ ≥26 op / ≥4 记录是 D0 容量契约下限；
   实现可加大（推荐 FAB 256 B）；需在 D2 评估 128b 取指与前端的阻塞/占用。
3. **PRED 端口**：4-wide 最坏 8 谓词目标/拍（4 cmp pair）与谓词 pair 原子
   分配；Pass 5 需给出端口/分配器/checkpoint 方案；允许 rename 反压节流但
   不得破坏顺序/原子性。
4. **64-bit 间接目标/40-bit PC**：v1 canonical/越界 fault 策略需与 MMU/
   Sv39/Sv48/异常 cause 在 Pass 3/7 对齐；若未来需 >40-bit 地址空间，按
   `PC_W` 参数化升 64-bit（不返工接口）。
5. **DLC-01 fmt 非法**：不可定界 framing 停止策略需 D2/fetch 实现明确信号
   与验证（不继续顺流取指、非法 macro 占位、等待重定向/陷阱）。
6. **isa_meta raw sidecar 容量**：每 bundle ≤64 B × Macro ROB 深度；可选
   Assist RAM，写一次/冷读；若 D5 决定 mtval 不需原始位可裁剪为可选，但
   D0 需保留字段索引与核心记录。
7. **最坏展开 ≤64**：D4 必须给出逐 op 展开矩阵与最坏值证明（含 aq/rl fence
   策略）；若不可满足须回 D0 修订（group_seq 7b/上限 128），不得静默溢出。
8. **未纳入 v1 的终局项**（不阻塞、接口预留）：64-bit PC 全链、运行时
   ISA_MODE/Architecture Context、F/V/矩阵扩展、µop cache、Assist Engine
   用于 NWISA 合法 bundle、LBUF 重定义、单 µop ATOMIC 类。

---

## 7. 引用锚点

- Recon：`doc/arch/recon/nwisa-frontend-recon.md` §0, §4, §5, §6, §9, §12,
  §13, §14（337–793）；IDU/RTU 结构：`doc/arch/recon/idu-inventory.md` §4–§8。
- 语义冻结：`doc/arch/nwisa.md` v0.4.3 §3（92–210）、§6（274–308）、
  §12（562–659）、§13（661–717）、§14（719–730）、§15（731–746）、
  §16.1–§16.4（750–908）、§17（910–936）。
- 编码冻结：`doc/arch/nwisa/encoding-v1-design.md` v1.0：header/格式
  （297–332）、X/A6/D（80–181）、literal（200–229）、DLC（499–528）、
  复杂度（543–553）、门（64–46）；机读 `core/nwisa/spec/catalog_draft.py`、
  `core/nwisa/dec/golden_decode_tables.json`、`core/nwisa/dec/decoder.py`。
- µISA/接口：`doc/arch/uop-spec.md`、`core/generator/uisa_spec.py`、
  `core/rtl/ADAPTER-PORTS.md`、`core/rtl/INTEGRATION-MAP.md`、
  `core/rtl/INTEGRATION4-CONTRACT.md`。
- 计划：`doc/arch/README.md`、`doc/arch/pass-vliw0-plan.md`、
  `doc/arch/pass2-plan.md`、`doc/arch/nwisa/toolchain-design.md`
  （验证通道 501–513/600–638）、`doc/arch/research/epic-lessons.md`（规则 5
  与 macro/COMMIT_GROUP）。

---

> 本文即 D0 契约的**绑定仲裁输入**。D0 `decoder-contract.md` 如与本文冲突，
> 以本文（经 oracle 复审更新前）为准；任何语义/编码重开均不在本任务范围。

---

## 8. Round-2 裁决补遗（µISA 承载层：STOP-S1..S6 + OQ-7..OQ-13）

> 状态：**oracle round-2 裁决（2026-12-30）**，针对
> `core/rtl/NWISA-DECODER-CONTRACT.md`（commit 8f721b4）§6/§7/§12 的 STOP
> 项与 `core/rtl/P2D-D0-NOTES.md` 的 oracle 候选，**具契约回写约束力**。
> 约束不变：语义/编码冻结不可动；uISA v0.3 全部加法；RV64 冻结
> P2X/P2BX 84-bit 与默认构建逐位不变。本节为**承载层**裁决，**取代本文
> 第 1 轮冲突条款**：§2.1 C10 的 26/4 容量下限 → 见 S5；§2.2/§3.1 的
> AMO 3-piece 与 41 上界 → 见 S2（4-piece、52 上界）；§2.2/§3.1 允许
> “每 bundle 首尾 shared fence” 实现 `.aq/.rl` → 见 OQ-13（否决）。

### 8.1 STOP 裁决总表（一行裁决 + 契约回写）

| STOP | 裁决（一行） | 契约/D0 回写（精确措辞） |
|---|---|---|
| **S1** | **选 (a) 物化裂化**：双立即数源的操作以 1 个前置物化 piece 写入**新 `REG_CLASS=SCRATCH_INT`** 内部临时（无架构索引），单 `imm[63:0]` 不变；不新增 `imm2`；不采用“小立即数打包 ext_func”（一般情形不成立）；D3 仍解出全部操作数到 COR，变化只在 D4 映射 | §6.1 增量表增列 `SCRATCH_INT=9` class（§6.4 NWISA 宽仍 202 bit）；§7.1.2/§7.2/§7.9/§7.14/§7.15 增“双立即数物化规则”：`imm` 承载操作唯一剩余立即数位置；物化 piece=`INT_ALU/ADD`（dst=SCRATCH k，src0=INT r0 vld=1，src1 invalid，imm=canonical 64-bit 值 INLINE，B64/NONE，PREDICATED=0，attrs=0，继承 parent `fault_slot`）+ 原 op；`src1`/`src2` 引用 SCRATCH k；最坏 p_max=4，N_max=52 |
| **S2** | **内部 scratch 无架构索引**：新增微架构专用 `REG_CLASS=SCRATCH_INT`（class 9），bundle-local 索引 0..K-1、write-once、无架构可见性/无 checkpoint/异常保存/无二进制编码对应；`TEMP_INT`/用户 `@n` 0..15 语义不动；AMO 统一扩展为 **4 piece**（load-old→ALU-new→store→rd=old copy），绕开 rd/rt/ra 别名与 rd=r0 | §6.1/§6.4/§6.13/§6.14 增 `SCRATCH_INT=9`（4-bit class 既有，无宽度变化；RV64 永不产生）；§7.7 AMO 表改 4 piece 并冻结 piece 字段（见 8.2）；§7.15 `N_max=13×4=52≤64`；§12 STOP-S2 关闭 |
| **S3** | **新增 `RESULT_MODE.MERGE_W32=9`**（显式组合，不采用 MERGE64 按 operand_size 隐式复合）：`.d` 谓词化 → `B64+MERGE64(8)`；`.w` 谓词化 → `B32+MERGE_W32(9)` | §6.1/§6.5 `RESULT_MODE` 增 `MERGE_W32=9`（9 占用原保留 8 后下一空闲）；§7.1.5/§7.13 `.w` 谓词化固定 `operand_size=B32,result_mode=MERGE_W32`；非法组合断言：`MERGE64` 仅 B64、`MERGE_W32` 仅 B32；§12 STOP-S3 关闭 |
| **S4** | **不分配 `STORE_DATA` FN**：S1 走内部 temp 物化 + 既有 `STORE_ADDR/ST`（src2=scratch，imm=offset），无需拆 store data piece；`STORE_DATA`（op_class 10）在 NWISA v0.3 继续保留无 FN | §6.7 注明 `STORE_DATA` 无 FN 且 NWISA v1 不使用；§7.2 `st/stx` 双立即数路径写明物化 rt；§12 STOP-S4 关闭（条件未触发） |
| **S5** | **C10 容量下限修正为 ≥6 条 DBR 记录且 ≥30 canonical op 槽**（同时覆盖 2×13 + 4×1 = 30 op / 6 record；推荐实现 ≥8 record / ≥32 op 槽）；占位 macro 占 1 record、按 0 op 计（可不占/按 max(N,1) 保守计） | §5.1（C10）替换数字与括号解释；§5.3/§11 R12 同步；D2 报告实际配置（record/op 双账本）；§12 STOP-S5 关闭 |
| **S6** | **`isa_meta_ref=0` 保留为无效/无表项（RV64 兼容）；有效 ref 1..255**；生命周期所有权：**D4/宏形成时向 Pass4 宏生命周期管理器请求/分配 ref 并写核心记录+sidecar（先于该 bundle 首个 µop 发射），Pass4 为唯一回收方**（commit/retire/flush 释放）；表满反压（不得重用未释放 ref）；8-bit 上限 255 → 在飞宏 ≤255（Macro ROB 32–48 余量充足），>255 须 uISA 升版扩宽 ref | §6.11 明确 ref 0 无效、有效域 1..255、分配/释放/反压接口与“首个 µop 发射前已分配”；§11 R13 同步；§12 STOP-S6 关闭（字段级；Pass4 实现 allocator/release） |

### 8.2 S1 + S2 详细契约：`SCRATCH_INT` 与双立即数物化

#### 8.2.1 冻结事实复核（为何不能走“小立即数打包”）

- 冻结 O 操作数 schema 允许同一操作多个源位置为 SIMM/LITREF：
  `add` 的 `ra/rb`、`cmp` 的 `ra/rb`、`sel` 的 `ra/rb`、carry 的 `ra/rb`、
  `sll/srl/sra/mul/div...` 两源均为 `GPR,TEMP,SIMM,LITREF`
  （`golden_decode_tables.json` `o_operand_schema`；`nwisa_spec.py` `_gpr_src`
  → `KINDS_SRC`）；`st` 的 `rt` 与 offset 均可 SIMM/LITREF（offset 恒
  立即量）；`stx` 的 `rt` 亦可 SIMM/LITREF；D-half 的 B/C 均可 SIMM
  unsigned 0..7。**两个源可同时为 LITREF width=1（两个 64-bit literal，
  nL≤4 合法）**，因此“总有一个是小立即数”**不成立**（选项 (c) 作为通用
  解被否决；仅在 SIMM+SIMM 等子情形可压缩，但无法覆盖 64+64 literal，且
  会把执行语义绑到 ext_func 特殊解码）。选项 (b) 第二 imm 字段（+64 bit/
  µop 及所有 NWISA 消费者视图）被否决：收益仅是省 1 个罕见 piece，代价
  是全前端/后端载荷变宽与双立即数执行语义，且不解决 S2；选项 (d) 按类
  特例无必要——统一规则覆盖全部类。D3 必须按冻结编码把**两个** immediate
  值都解进 COR；D4 负责下述 lowering。

#### 8.2.2 `SCRATCH_INT`（内部 scratch，无架构索引）

- `REG_CLASS` 新增 **`SCRATCH_INT = 9`**（9..15 原保留；class 4-bit 既有，
  **不增加任何字段宽度**）；`TEMP_INT=3` 仍严格只表示架构可见用户 `@n`
  （idx 0..15，1:1，无转换表）。
- 语义：`SCRATCH_INT` 是**纯微架构内部临时**：
  - 永不出现在 NWISA 二进制编码/spec 中，无架构寄存器编号、无架构可见性、
    不参与异常/上下文保存、无 checkpoint/RAT 架构恢复；
  - 编码器/decoder 在 bundle 内为每个内部定义分配**唯一** `idx`（建议按
    定义顺序 0..N_scratch-1；最坏 13 AMO ×2 = 26 <64，6-bit idx 足够）；
    跨 bundle 可复用；
  - rename/Pass5：与 `TEMP_INT` 共用/并置的**物理 temp 池**（推荐原 64–96
    项上调为可配 ≥96；反压允许），维护当前 bundle 的
    `SCRATCH idx → phys temp tag` 映射；写时分配、bundle 内读、bundle
    commit/flush 整批释放；write-once、无 checkpoint/无架构保存；
  - `src/dst` class=SCRATCH_INT、vld=1；`pred_*` 永不使用 SCRATCH。
- RV64 nil：RV64 golden/adapter 永不产生 class=9；P2X/P2BX 布局不改；默认
  构建不变。

#### 8.2.3 双立即数物化规则（S1，D4 绑定）

- 记每个 op 的“可立即数源位置”（冻结 schema 的 SIMM/LITREF 位置）。
  **单 `imm[63:0]` 承载语义**（canonical 化规则沿用 §7.1.2：SIMM signed6
  符号扩展；D SIMM unsigned3 零扩展；LITREF width0 符号扩展；width1 全
  64 位）：
  1. 0 个立即数源：`imm=0, imm_kind=NONE`；
  2. 1 个立即数源：该 canonical 64-bit 值入 `imm`（INLINE），对应源引用
     `vld=0`（与既有 §7.1/§7.2 一致）；
  3. **2 个立即数源**：保留**操作数序在前**的源值在 `imm`（INLINE），把
     **后者**物化进新的 `SCRATCH_INT k`：
     - 物化 piece（紧邻消费者 piece 之前、同一 `fault_slot`、`macro_t` 复制、
       `group_seq` 在前、`first/last` 按整 bundle 边界）：
       `INT_ALU/ADD(0x00)`，`dst={SCRATCH_INT,k,vld=1}`，
       `src0={INT,r0,vld=1}`（读常量 0），`src1 invalid`，
       `imm=后者 canonical 64-bit 值`，`imm_kind=INLINE`，
       `operand_size=B64`，`result_mode=NONE`，`PREDICATED=0`，`attrs=0`；
       结果 `0 + imm = imm`（全 64 位精确）。**无需新 FN、不改编码。**
     - 消费者 piece：后者源位置改用 `{SCRATCH_INT,k,vld=1}`；前者立即数
       入 `imm`；`imm_kind=INLINE`；其余字段按原映射表。
  - 操作数序“前者/后者”定义：
    - 双寄存器源类（ALU/shift/mul/div/cmp/sel/carry）：`ra`=src0 为前者，
      `rb`=src1 为后者（`sel` 真选 src0、假选 src1不变；`cmp` 有/无符号
      与左右序不变；carry `ra/rb` 同）；
    - D-half：B=src0 为前者，C=src1 为后者（两者均 SIMM 时零扩展）；
    - `st`（base_imm）：`imm` 恒为 memory offset（该 op 的 offset 总是
      SIMM/LITREF）；若 `rt` 为立即数/literal → 物化 `rt` 到 SCRATCH，`ST`
      `src2=SCRATCH`；若 `rt` 为 GPR/TEMP → `src2=rt`（不物化）；
    - `stx`（base_idx）：`imm` 约定恒 `0/NONE`（无 offset）；若 `rt` 为
      立即数/literal → 物化 `rt` 到 SCRATCH，`ST`(INDEXED) `src2=SCRATCH`、
      `imm=0/NONE`；否则正常 `src2=rt`；
    - 单立即数源操作（`not`、`ld` offset、直接 `jmp/call`、D `not`）沿用原
      单 imm 规则，不物化。
- **执行侧判别不引入新字段**：双源 op 在 `imm_kind=INLINE` 时，`imm` 对应
  `src0/src1` 中唯一 `vld=0` 的可立即数源位置（物化后保证至多 1 个）；
  base_imm 内存 op 约定 `imm`=offset；indexed 内存 op `imm=NONE`；单源 op
  按 FN/arity。D4 断言双立即数未物化状态不得进入执行（illegal/占位除外）。
- **展开影响**：双立即数 op 最多 2 piece；`st/stx` data 立即数 2 piece；
  与 AMO 4 piece 组合下 **p_max = 4，N_max = 13×4 = 52 ≤ 64**（无 decoder
  侧 fence；见 OQ-13）；D4 逐 op 展开表须加入物化 piece 行与字段/顺序证明。

#### 8.2.4 AMO 4-piece 映射（S2 落契约）

冻结 AMO piece 表（替换契约 §7.7 的 3-piece；`amo<op>.<sz> rd, rt, [ra]`）：

| 顺序 | piece | op_class / FN | 字段映射（冻结） |
|---:|---|---|---|
| 1 | load-old | `LOAD / LD_AMO(0x93)` | `dst={SCRATCH_INT,k_old,vld=1}`；`src0=ra` (INT GPR)；`src1/src2 invalid`；`imm=0/NONE`；`operand_size=B32/B64`；`.w→result_mode=W32`、`.d→NONE`；attrs[4/5]=aq/rl；`fault_slot=parent`；`PC_SRC=0` |
| 2 | ALU-new | `INT_ALU / <SWAP|ADD|AND|OR|XOR|MIN|MAX|MINU|MAXU>` | `dst={SCRATCH_INT,k_new,vld=1}`；`src0={SCRATCH_INT,k_old,vld=1}`；`src1=rt`（原 GPR/TEMP user，KINDS_DATA 恒为 reg/temp）；`imm=NONE`；`operand_size=B32/B64`；`.w→W32`、`.d→NONE`；aq/rl 复制；`fault_slot=parent` |
| 3 | store-new | `STORE_ADDR / ST_AMO(0xA3)` | `dst invalid`；`src0=ra` (INT GPR)；`src1 invalid`；`src2={SCRATCH_INT,k_new,vld=1}`；`imm=0/NONE`；`operand_size` 按访问宽度；`result_mode=NONE`；aq/rl 复制；`fault_slot=parent` |
| 4 | rd=old | `INT_ALU / MOV(0x07)` | `dst=rd`（GPR/TEMP；rd=r0 ⇒ `dst.vld=0`，仍发此 piece 保持 4-piece 统一）；`src0={SCRATCH_INT,k_old,vld=1}`；`src1/src2 invalid`；`imm=NONE`；`operand_size=B64`；`result_mode=NONE`；aq/rl 复制；`fault_slot=parent` |

- piece1/2/3/4 顺序固定；**copy 必须在 store 之后**（保证 `rd==ra` 或
  `rd==rt` 别名时，base/data 读取均先于 rd 写回；piece1 写内部 old、不写
  任何架构寄存；piece4 才写 rd）。`rt` 与 `ra`/`rd` 别名全部由该结构天然
  正确；`rd==r0` 时结果丢弃但内存更新照常。
- `swap`：ALU piece 语义 `new=rt`（按既有 SWAP FN 语义映射，`k_old` 仍
  供 piece4 rd=old 使用）；其余 8 op 按既有 FN 语义。
- `.w`：piece1 old 经 `B32+W32` 符号扩展入 `k_old`；piece2 按 `B32+W32`
  算 32 位新值并符号扩展入 `k_new`；piece3 `operand_size=B32` 写低 32；
  piece4 `B64/NONE` 把符号扩展后的 64-bit old 复制给 rd（架构结果正确）。
- `.aq/.rl` 属性复制到全部 4 piece；**不生成 decoder-side fence**（OQ-13）；
  LSU/commit 按属性 + 原子标记执行；SC 仍是单 piece `ST_EXCL`（§7.8 不改）。
- 展开上界/风险回写：§7.15 `p_max=4`、`N_max=13×4=52≤64`；§11 R8/R9/R24
  文本更新；DBQ/`group_seq` 6-bit 仍余量 12，无需扩宽。

### 8.3 S3 `.w` 谓词化 RESULT_MODE（详细）

- 采用**显式枚举**：`RESULT_MODE` 新增 `MERGE_W32=9`；与既有 `W32=3`、
  `MERGE64=8` 并列：
  - `.d` 谓词化 ALU：`operand_size=B64 + result_mode=MERGE64(8)`（真守卫写
    64-bit 结果；假守卫保留旧 64-bit）；
  - `.w` 谓词化 ALU：`operand_size=B32 + result_mode=MERGE_W32(9)`（真守卫
    写低 32 位结果并按 W32 符号扩展至 64；假守卫保留旧 64-bit）；
  - 非法组合（断言/golden 拒绝）：`MERGE64` 伴 B32、`MERGE_W32` 伴 B64。
- 理由：保持字段正交（`operand_size` 管运算宽度，`result_mode` 管完整
  结果变换），执行侧/验证/golden 无需“看 operand_size 解释 MERGE64”的
  隐式复合语义；值 9 空闲、加法不变 RV64。契约 §6.5 停用阻断、§7.13
  `.w` 改为上述明确组合；U0 在 `RESULT_MODE` 固化 9；`.w` STOP-S3 关闭。

### 8.4 OQ-7..OQ-13 裁决（一行一项）

| OQ | 裁决（对 NOTES 候选的确认/修正） |
|---|---|
| **OQ-7** | **确认** `commit_kind` 全 NWISA 一律 `GROUP`；序列化经 `macro_t.serial_before/serial_after` 表达；含合法 `fence/ifence/syscall/ebreak` 的 bundle 默认 `serial_before=serial_after=1`（否则 0）；`COMMIT_SERIAL`/`NORMAL` 不用于 NWISA；`.so` 不生成 fence。契约 §6.9（I-11）保持并删“待确认”标记。 |
| **OQ-8** | **确认** `bf_fetch_exc_vec` 采用 uISA `EXC_CLASS` 值 `1=FETCH_ACCESS, 2=FETCH_PAGE, 3=FETCH_MISALIGNED`（`vld=1` 时 0/4..31 协议违例）；不携带 C910 4-bit 原始向量（保持 A/B 实现中立性）；D2 wrapper/Pass3/7 负责 C910 cause↔EXC_CLASS 映射与 CSR mtval/cause 映射。 |
| **OQ-9** | **确认** `syscall/ebreak` 的 decoder 期 `macro_t.exception_class/exception_valid = NONE/0`（不是 decoder ILLEGAL/取指异常）；运行时同步陷入由 SYSTEM µop/Pass7 触发；`isa_meta.trap_present=1`/`control_flow_kind=TRAP` 提供返回点元数据（返回点=下一 bundle 入口/分支目标）；Pass4 不得把 decoder exception_valid 与 trap 混淆。 |
| **OQ-10** | **确认** DLC 多违规 `rule_id` 优先级以现有 `core/nwisa/dec/decoder.py` 的 raise 检查顺序为唯一 gate 权威（不改 decoder.py）；D1 用它对精确字节串实算期望 `rule_id`，D3 按同序实现；多违规顺序属确定性验证约定，不改变任何冻结语义。 |
| **OQ-11** | **确认** `bf_len_bytes=0` 仅两种特例：DLC-01 不可定界 frame（`fetch_exc_vld=0`、`bf_data[31:0]`=header 字、producer halt）与取指异常且 header 未知（`fetch_exc_vld=1`、data 无关、len=0）；redirect PC 非 4B 对齐时 producer 发 `len=0 + FETCH_MISALIGNED` 并 halt；decoder 不消费 `bf_redirect_*`、只由 `flush` 清状态；任何改变取指流的 redirect 必须伴随使陈旧 frame 失效的 `flush`。 |
| **OQ-12** | **确认** `nop` 默认 `operand_size=B8(0)`、`result_mode=NONE(0)`、`imm=0/NONE`、src/dst/pred invalid；非法/取指异常占位 µop 全零默认（`B8/NONE`、`attrs=0`、`fault_slot=0`、`SEQ`、`first=last=1`、`group_seq=0`、`macro_ref=0`、`commit_kind=GROUP`、`inst_len=bf_len/0` 特例）由 D1/D4 golden 采纳；不改变语义。 |
| **OQ-13** | **否决“首尾 shared pair fence 实现 aq/rl”**：首/尾 2 个 FENCE 只约束 bundle 与外部，**不约束 bundle 内 aq/rl 操作与同 bundle 其他访存之间的顺序**（acquire 需该操作先于其后访存；release 需先前访存先于该操作；bundle 原子提交与内存序正交），故语义不足。**修正裁决：D4 对 `.aq/.rl` 一律不生成 decoder-side fence piece（fence 计数=0）；属性 `attributes[4]/[5]` 是唯一载体并复制到全部 piece；Pass 6 LSU/commit 必须按属性实现逐 op 排序（含 bundle 内）。契约 §7.7/I-14/§7.15 删除 shared 首尾 fence 机制；任何旧式 fence 回退若将来仍需，须按每个 memory-op 边界放置并另行 oracle 批准（不在当前映射内）。** 显式 `fence/ifence` 操作本身仍映射 `BARRIER/FENCE(FENCE_I)` 1 piece 不变。 |

### 8.5 回写清单（D0/契约升版必须逐条应用）

1. §6.1 diff 增 `SCRATCH_INT=9`（class）与 `MERGE_W32=9`；§6.4 宽度断言
   NWISA 逻辑 uop 仍 **202 bit**（无 `imm2`）；§6.5 增 MERGE_W32；§6.7
   注明 STORE_DATA 不使用；§6.11 写 ref 0 保留/1..255/分配归属与反压；
   §6.13 nil 证据增 SCRATCH 与 MERGE_W32（RV64 不产生）。
2. §7.1.2/§7.9 增双立即数物化规则与 `imm` 唯一源判别；§7.2 行更新
   `st/stx`（rt 立即数物化）、`cmp/sel/carry/D`（双立即数）；§7.7 AMO
   改 4-piece 表；§7.13 `.w`→MERGE_W32；§7.14 D 双立即数说明；§7.15
   p_max=4、N_max=52、删除 fence 项；§7.3 不变；§7.6 STX data 立即数
   物化；§7.8 LR/SC 不变。
3. §5.1/C10 DBQ 下限改 **≥6 record / ≥30 op 槽**（推荐 8/32）；§11 R8/R9/
   R10/R11/R12/R13/R24 文本与 §12 STOP 索引全部标记 closed/updated
   （S1/S2/S3/S4/S5/S6 关闭；OQ-7..13 已裁决并入正文；不保留阻断项）。
4. U0 固化：REG_CLASS 9、RESULT_MODE 9、其余加法不变；D1 golden 映射模型
   纳入 SCRATCH/mat-piece/4-piece AMO/MERGE_W32 期望；D4 展开矩阵与
   `N≤64` 证明相应更新；D2 若已选 DBQ 参数需满足新下限并报告。
5. 回写后契约与本文冲突处一律以本节（round-2）为准，其余仍以 round-1
   ADJ 为准；任何语义/编码重开不在范围。
