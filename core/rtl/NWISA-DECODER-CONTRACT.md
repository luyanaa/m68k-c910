# NWISA Decoder 冻结契约（D0 契约 v1.0）

> 状态：**冻结契约候选（D0 契约 v1.1，2026-12-31；已应用 oracle round-2
> ADJ §8 回写）**。
> 本文是 D1–D4 实现 lane 及后续 uISA v0.3 实现合并 lane 的**绑定规范**；
> 上游裁决输入是 `doc/arch/nwisa/decoder-arch-adjudication.md`（下称
> **ADJ**）：round-1（17 项裁决、C1–C14 分块发射契约、BFI 定义、信任
> 模型、排序矩阵、§5 uISA v0.3 diff 提案）+ **round-2 §8 补遗**（STOP-S1..S6
> 裁决关闭、OQ-7..OQ-13 裁决、§8.5 回写清单）。本文逐条吸收并将 round-2
> 裁决回写进正文；**本文不与 ADJ 冲突**。凡 ADJ 未覆盖、必须作出
> 实现级选择之处，文中显式标注 `[D0-FREE]`，并登记在
> `core/rtl/P2D-D0-NOTES.md`（过程注记）。所有原 `[STOP-Sn]` 均已关闭
> （§12 关闭索引），**无开放阻断项**。
>
> 冻结输入（只读，不可重开）：
> - 语义：`doc/arch/nwisa.md` v0.4.3（bundle/group §3、µISA 映射目标 §6、
>   谓词/carry §12、异常 §13、控制流/操作表 §16、开放项 §17）
> - 编码：`doc/arch/nwisa/encoding-v1-design.md` v1.0 +
>   `core/nwisa/spec/catalog_draft.py` + `core/nwisa/spec/nwisa_spec.py`
> - 软件 golden：`core/nwisa/dec/decoder.py` +
>   `core/nwisa/dec/golden_decode_tables.json` + `core/nwisa/enc/`
> - µISA：`doc/arch/uop-spec.md` v0.2 + `core/generator/uisa_spec.py`
> - 计划/先例：`doc/arch/pass-vliw0-plan.md`、
>   `core/rtl/INTEGRATION4-CONTRACT.md`、`doc/arch/recon/nwisa-frontend-recon.md`
>
> 追溯记号：`[ADJ #n]` = ADJ 开放问题裁决表第 n 条；`[ADJ §x.y]` =
> ADJ 章节；`[SPEC §x]` = `nwisa.md`；`[ENC §x]` = encoding-v1-design；
> `[UISA §x]` = uop-spec / `uisa_spec.py`；`[D0-FREE]` = D0 实现级
> 选择（记录于 NOTES）；`[R2-Sn]` = round-2 ADJ §8 裁决回写（已关闭，
> 见 §12）；`[OQ-n]` = round-2 ADJ §8.4 确认项（见 §12）。

---

## 1. 范围、冻结输入与阶段 1 不变量

### 1.1 契约范围与 lane 角色

- **D0（本文）**：只产出契约/规范 markdown（本文件 +
  `P2D-D0-NOTES.md`）。**不写 RTL、不改 `uisa_spec.py`、不改任何
  冻结 golden/catalog/spec 文件、不 commit**。
- **D1**：golden 表/语料/工具 + 验证 harness 基础设施（§9/§10）。
- **D2**：BFI/FAB/framer 与取指侧 RTL（§2/§3/§8）。
- **D3**：解码核心 RTL（§4）。
- **D4**：µISA 映射/打包/发射与集成验证（§5/§7）。
- **U0（uISA v0.3 实现合并 lane）**：在 2d-A release `uisa_spec.py` 后
  按 §6 diff 修改 `uisa_spec.py` 并重生成 uisa_defs 与回归（§6.14/§10.5）。
  **本 D0 lane 明确不实现该 diff**。
- 本文不重开任何冻结语义/编码条款。若实现与 `nwisa.md` v0.4.3 或
  encoding v1.0 冲突，**改实现，不改冻结输入**（ADJ 冻结声明）。

### 1.2 阶段 1 工程纪律（一票否决项 `[ADJ 总纲/§2.8.1]`）

1. **默认 RV64 构建（无 NWISA define）的行为/netlist 必须逐位不变**。
   所有 NWISA 逻辑以**新文件 / `ifdef NWISA_FRONTEND` / 生成式配置**
   进入，不改写 RV64 既有路径（`README.md:20-22`、ADJ §2.7.1）。
2. **NWISA 任何 lane 不得阻塞或劣化 Pass 2d/3/4/5/6/7 的 RV64 主线**；
   并行 lane 写域不相交（ADJ §2.8.1）：
   `doc/arch/nwisa/`、`core/nwisa/`、新 `core/rtl/ct_nwisa_*`、新 `core/tb`
   NWISA harness。只有 D2 vendor IFU ifdef 接线与 D4 ID/IR 集成触碰 vendor
   文件，须单列协调并保持默认构建逐位不变。
3. 每步必跑 `ci/baseline` + `ci/floor`；shadow/parallel/switch 矩阵沿用
   Pass 2 先例（ADJ §2.8.1、`INTEGRATION2/3/4-CONTRACT` 先例）。
4. 生成时选择 ISA（ADJ #15）：v1 不引入 IFU/ID/IR `ISA_MODE` 边界字段；
   NWISA 与 legacy RV64 前端在各自构建单路径编入。所有接口（BFI、
   logical µop、macro_t）保持 ISA 中性，为未来运行时切换/方案 B 保留路径。
5. **方案 C（13-wide 全后端）明确不纳入首个 decoder RTL 交付**
   `[ADJ §2.7.3]`；方案 A 为主线，方案 B 作为可替换后手，BFI（§2）是
   A→B 迁移的唯一数据边界 `[ADJ §2.7.4]`。
6. v1 能力裁剪 `[ADJ #16]`：NWISA = Base + P + 基本 D；不启用 F/V/C910
   T-Head cskyee 定制译码；IFU/ID 向量 predecode/`ID_VL/VSEW/VLMUL`/VIQ0/1
   在 NWISA 前端构建整体 tie-off/排除，不进入 BFI/µop 接口；LBUF 在
   NWISA 模式 v1 tie-off（§3.1）；不复用 RVC halfword/`32_start` IBUF
   语义（§3）。

### 1.3 可立即建设 vs 必须等待（逐元素追溯 ADJ §2.8.2/§2.8.4 矩阵）

| 元素/能力 | D0–D4 何时可建 | 必须先等待（阻塞点） | 追溯 |
|---|---|---|---|
| BFI/FAB/framer（D2 非 CF 部分）、DBQ/BFI 端口、解码表、DLC、DBR、D4 独立 golden decode→map 差分 | **现在**（D0 后设计/可并行） | 无 | ADJ §2.8.4 |
| 解码核心 D3（header/slot/A6/X/D/L/sentinel/DLC-01..23/DBR） | **现在**（D0+D1 后立即） | 无（纯解码） | ADJ §2.8.2 D3 |
| µISA 映射表/映射 golden/最坏展开证明（D4） | **现在**（D0 后） | 无（§7 全部映射规格已冻结，round-2 关闭全部 STOP-S1..S6） | ADJ §2.8.2 D4；ADJ §8 |
| 单拍/多拍解码时序评估（R3 X ~7 级） | D3 交付内 | 无（允许流水化/µop cache，不改编码） | ADJ §2.6/§6.1 |
| vendor IFU 的 CF/重定向/pcfifo/BJU/预测语义改动（D2 真实 CF） | 接口设计可先行 | **Pass 3**（PC/长度/offset/pcfifo 泛化）+ **Pass 5**（谓词 guard/BJU 执行） | ADJ §2.8.2/§2.8.3 |
| C910 ID/IR shadow 的真实 PC/长度/分支元数据（D4 shadow） | 独立 RTL harness 可先行 | D2+D3 + **Pass 3** | ADJ §2.8.2 D4 |
| switch/端到端执行 | — | **Pass 4**（Macro ROB/GROUP/isa_meta/中断边界）+ **Pass 5**（PRED/64GPR/TEMP 执行/BJU guard）+ **Pass 6**（`.be/.so`/ldx/stx/原子排序 LSU）+ **Pass 7**（trap/返回点/特权/CSR） | ADJ §2.8.2/§2.8.3 |
| D5 系统/异常/提交语义 | 客户端字段已冻结（§6.11），契约设计可先行 | Pass 4 + Pass 7 | ADJ §2.8.2 D5 |

明确**等待**、不得在首个 decoder RTL 交付中声称完成的项：vendor IFU CF/
重定向/pcfifo/BJU/预测；真实 C910 shadow PC/长度/分支；PRED/64GPR/TEMP
物理实现；Macro ROB/isa_meta/原子提交/中断边界；`.be/.so` 执行；端到端
switch/trap/异常；64-bit PC 全链；运行时 ISA_MODE；F/V/矩阵扩展；µop
cache；Assist Engine 用于 NWISA 合法 bundle；LBUF 重定义；单 µop ATOMIC
类。以上均在 §11 风险登记与 §8.5 PIN 清单中显式记录。

---

## 2. BFI（Bundle Frame Interface）冻结规范

> 追溯：ADJ §2.7.4（BFI 信号骨架）、ADJ #14/#15、ADJ §2.1.1（BF/
> DBR/DBQ）、C2/C8。BFI 是 **fetch/assembly producer 与 decoder consumer
> 之间的唯一数据边界**；对方案 A（C910 ifdp tap + framer）与方案 B
> （独立 mini-frontend）必须完全同语义可替换。

### 2.1 信号列表（frozen，producer → consumer 方向标注）

| 信号 | 方向（相对 decoder） | 宽度 | 语义 |
|---|---|---:|---|
| `clk` | input | 1 | 共用时钟（`[D0-FREE]` 极性沿按C910 既有约定） |
| `cpurst_b` | input | 1 | 共用低有效复位（同步/异步按既有平台约定） |
| `bf_valid` | input | 1 | producer 有效，含一个完整 BF 的原始字节与元数据；无有效 frame 时 0 |
| `bf_ready` | output | 1 | consumer 可接收本拍 frame；与 `bf_valid` 构成 bundle 粒度握手 |
| `bf_data` | input | 512 | BF 原始字节，≤64 B；字节序见 §2.2；≥`bf_len_bytes` 的位**无关** |
| `bf_len_bytes` | input | 7 | 字节长度；正常合法 frame = 8..64 且必须等于 fmt 推导长度；`0` = 特例（§2.6）；其余值协议违例 |
| `bf_pc` | input | `PC_W` | bundle 起始 PC 全宽（参数化 40→64）；正常 frame 要求 bit[1:0]=0 |
| `bf_fetch_exc_vld` | input | 1 | 该 bundle 取指/MMU 异常旁带有效（见 §2.5） |
| `bf_fetch_exc_vec` | input | 5 | 取指异常向量，编码见 §2.5；`bf_fetch_exc_vld=0` 时无关 |
| `bf_redirect_vld` | input | 1 | 前端重定向入口有效（由 BJU/RTU 驱动经 wrapper 进入边界；见 §2.4） |
| `bf_redirect_pc` | input | `PC_W` | 重定向目标全宽 PC；低 2 位非 0 属取指运行时对齐异常（§2.4/§8） |
| `flush` | input | 1 | 与下游一致的重定向/取消冲刷（C8）；优先级高于 valid/ready（§2.4） |

- `PC_W` 参数默认 v1 = 40（C910 PC），可取 40..64（ADJ #3/§2.3）；
  `bf_pc`/`bf_redirect_pc`/DBR/macro 旁路均按 `PC_W` 参数化，**不得写死
  15/40 bit 字段**。
- 本表不含任何预测提示信号：预测只能经**独立 prompt 接口**（hint-only）
  传入（§2.8），不得混入 BFI 载荷。
- 本表不含 RVC/向量/cskyee/`ISA_MODE`/`32_start` 元数据（§2.7 隔离断言）。
- `[D0-FREE]` `clk/cpurst_b` 是 ADJ BFI 骨架未列出但 RTL 必需的实现端口。

### 2.2 `bf_data[511:0]` 字节/音节组织（冻结）

- `bf_data` 是**按地址递增排列的小端字节流**：
  `bf_data[8*k+7 : 8*k] = 内存地址 (bf_pc + k) 处的字节`，
  `k = 0 .. bf_len_bytes-1`。
- 等价地，bundle 第 `j` 个 32-bit syllable 字（内存小端读取）= 字节
  `4j..4j+3` 组成 `word_j`，映射到 `bf_data[32*j+31 : 32*j]`。
  这与 `decoder.py` 的 `int.from_bytes(data[0:4], "little")`（header）、
  `data[4+4*i : 8+4*i]`（payload slot）完全一致：`byte0`（`bf_data[7:0]`）
  是 bundle 起始 PC 处最低地址字节。O 音节字内位布局为
  `opcode=bits[31:24], opA=[23:16], opB=[15:8], opC=[7:0]`（ENC §2.5），
  其内存字节序由本映射自动保持。
- `bf_len_bytes` 之外的位（`8*k` 以上，`k >= bf_len_bytes`）**don't-care**；
  consumer D3 必须**不读取/不使用**这些位（X 检查需按 len 屏蔽）。
  producer 应驱动 0，但契约不依赖其值。
- `bf_len_bytes == 0` 特例：`bf_data[31:0]` 仅在 DLC-01 特殊 frame 中
  承载 offending 32-bit header 字（§2.6）；fetch-exc len=0 frame 的
  `bf_data` 无关。

### 2.3 握手/时序规则（frozen）

1. **单 frame、bundle 粒度**：`bf_valid && bf_ready` 在时钟上升沿采样为
   一次 frame 传输；每拍至多一个 BF。producer 不得在 `bf_valid=1` 且
   `!bf_ready` 时改变 `bf_data/bf_len_bytes/bf_pc/bf_fetch_exc_*` 任一
   字段；valid 保持高直到握手完成或 flush。
2. producer **不得等待 `bf_ready=1` 才拉高 `bf_valid`**（无组合死锁）。
   `bf_ready` 允许由 consumer 的状态（DBQ 容量/解码槽空闲）组合生成，
   但**不得**组合依赖 `bf_valid`（防止 valid-ready 组合环）。
3. 握手完成后 producer 方可推进到下一 BF 或推进 FAB 消费指针；
   consumer 在接收后可在后续拍拉低 `bf_ready` 直至该 BF 的 DBR 完成/
   入 DBQ（或非法占位入发射状态）。**BFI 按 program order 交付**，
   consumer 不得重排、不得跳过、不得并发处理两个不同顺序的 BF。
4. `bf_len_bytes` 正常值必须是所选 fmt 的表定长度（§3.3 表），且
   8..64。`bf_pc[1:0] != 0` 且 `bf_fetch_exc_vld=0` 属**BFI 协议违例**
   （assertion，不是 DLC ILLEGAL）；producer 必须在产生取指异常时走
   `bf_fetch_exc_vld=1` 路径（§2.5）。
5. **flush**：`flush` 为高时，当拍任何 `bf_valid` 传输必须被 suppressor
   （`valid_eff = bf_valid && !flush`），consumer 不接收新 frame；
   consumer 按 C8 原子清除发射状态与 DBQ。producer 必须在 flush 当拍
   丢弃陈旧 frame、清空 FAB/framing-halt 状态，并从 redirect PC 重新
   开始；flush 释放后第一个合法 frame 必须来自重定向后的 PC。
6. flush 与 stall/ready 同拍时 **flush 优先**（C8.4）。

### 2.4 顺序、重定向与 flush 交互（frozen）

- **顺序保证**：producer 按 program order 交付 BF（顺序下一 bundle =
  当前 `bf_pc + bf_len_bytes`，指针按 4B 词对齐）；consumer 见到 BF
  即按其 `bf_pc` 处理。
- **`bf_redirect_vld`/`bf_redirect_pc`**：属于 BJU/RTU 驱动、在 BFI
  边界可见的前端重定向入口。**decoder 自身不消费 `bf_redirect_*`**
  （其状态只由 `flush` 清除）；producer（framer/前端 wrapper）负责在
  redirect 生效时丢弃陈旧 frame 并从 `bf_redirect_pc` 重起。
  `[D0-FREE]` 协议：任何改变取指流的 redirect 必须伴随（同拍或在其
  使陈旧 frame 被 consumer 看到之前生效的）`flush`；decoder 合法性只
  依赖 `flush`；producer 必须以 redirect PC 作为 flush 后首帧来源。
  `bf_redirect_pc[1:0] != 0` 时 producer 不产生正常取指，而是按 §2.5
  产生一个 `bf_pc=bf_redirect_pc`、`len=0`、`vec=FETCH_MISALIGNED` 的
  fetch-exc frame 并进入等待下一次 redirect/flush（运行时取指对齐
  异常，不是 decoder DLC；SPEC §16.1-3、ADJ #11）。**round-2 OQ-11
  已确认**本协议（含 redirect 必须伴随 flush、decoder 不消费
  `bf_redirect_*`）。
- **DQ/C8 原子性**：flush 后不得存在旧 bundle 的孤儿 continuation；
  DBQ 所有有效项清空，发射 FSM/cursor 清空。

### 2.5 取指异常旁带编码（`bf_fetch_exc_vld`/`vec`）

- `bf_fetch_exc_vld=1` 表示该 bundle 在取指/MMU 阶段遭遇异常；BF 可能
  不完整。**取指异常优先于格式 DLC**（C2）：D3 不执行/不报告格式 DLC
  扫描，直接产生取指异常占位 macro（§4.5），返回点 = bundle 入口。
- `bf_fetch_exc_vec[4:0]` 冻结为直接采用 uISA `EXC_CLASS`（UISA §4）
  的取指类值 `[D0-FREE]`：
  - `0` = 无/保留（`vld=1` 时 0 视为协议违例）；
  - `1` = `FETCH_ACCESS`；`2` = `FETCH_PAGE`；`3` = `FETCH_MISALIGNED`；
  - `4..31` 保留（`vld=1` 时为协议违例）。
  D2 wrapper 负责把 C910 `ID_EXPT_VEC`/pcgen 对齐错误/MMU cause 映射到
  本枚举（C910 cause→枚举的最终对齐属 Pass 3/7；D0 只冻结 BFI 枚举）。
- `bf_len_bytes`：header 已取到且 fmt 合法 → 送 fmt 表定长度（即使后续
  MMU 异常）；header 本身未取到/不可用 → 0；此时 `bf_data` 无关。
- `bf_fetch_exc_vld=1` 与 `bf_len_bytes=0` 组合合法（header 未知）。
  `bf_fetch_exc_vld=1` 时 D3 **不检查 `bf_pc[1:0]` 对齐**（对齐错误本身
  由此路径报告）。
- **round-2 OQ-8 确认**：`bf_fetch_exc_vec` 采用 uISA `EXC_CLASS` 值
  `1=FETCH_ACCESS, 2=FETCH_PAGE, 3=FETCH_MISALIGNED`（`vld=1` 时
  0/4..31 协议违例）；不携带 C910 4-bit 原始向量（保持 A/B 实现
  中立性）；D2 wrapper/Pass3/7 负责 C910 cause↔EXC_CLASS 与 CSR
  mtval/cause 映射。

### 2.6 特例 frame：`bf_len_bytes=0` 且 `bf_fetch_exc_vld=0`（DLC-01 不可定界）

`[ADJ §2.1.2 C2]`：DLC-01（fmt≥16/未分配）无法从 header 得长度，
producer 必须**停止顺序 framing**（不继续顺流取下一 bundle），并交付
恰好一个特例 frame：

- `bf_pc` = 非法 bundle 起始 PC（4B 对齐）；
- `bf_len_bytes = 0`；
- `bf_fetch_exc_vld = 0`；
- `bf_data[31:0]` = 该 bundle 起始处 32-bit header 字（小端，byte0 在
  `bf_data[7:0]`），供 D3 确认/报告 DLC-01；更高位无关；
- 该 frame 握手完成后，producer 进入 framing halt：**不得**产生下一
  顺序 bundle；等待 `flush`/redirect（或该非法 bundle 提交陷阱后由系统
  重定向恢复）。

D3 对该 frame 必须复核 header `fmt` 未分配（否则为 BFI 协议违例），
并产生 `illegal=1`、`dlc_rule=DLC-01`、`len_bytes=0` 的 DBR 占位
（§4.5）。该占位 macro 发射后 DBQ/发射侧无更多该路径 bundle；恢复须由
flush/redirect 完成（见 §11 R7）。**round-2 OQ-11 已确认** `len=0`
仅上述两种特例（DLC-01 frame 与 fetch-exc header 未知）。

### 2.7 实现中立性要求（方案 A / 方案 B 可替换，frozen）

1. **唯一数据边界**：D3 及下游模块（DBQ/egress/packer）**只能**引用
   BFI 端口与内部 DBQ/µop 状态；**不得**引用任何 C910
   `ibuf/precode/32_start/ipdecode`、BHT/BTB/pcfifo/RAS 内部信号或
   RVC 73-bit 字格式/RVV 元数据（ADJ §2.7.4 隔离性断言）。
2. A（C910 ifdp 128b 流 + PC tap → framer）与 B（独立 mini-frontend）
   必须在同一存储器/取指事件序列下产生**逐位相同的 BF 流**（相同
   `bf_pc`/`bf_len_bytes`/`bf_data` 有效字节/`bf_fetch_exc_vld`/
   `bf_fetch_exc_vec`）；A/B 共用 BFI 回归语料（跨行/跨页/重定向/
   异常/backpressure/flush）。换 producer+prediction wrapper，decoder/
   DBQ/egress/packer **零改动**（ADJ §2.7.4）。
3. BFI 不携带 RVC/向量/cskyee/`ISA_MODE` 元数据；预测只经独立 prompt
   接口（§2.8），A/B 可各自实现 predictor；decoder 正确性不依赖预测。
4. A 的 vendor IFU 改动必须纯加法 + `ifdef NWISA_FRONTEND`（或生成式
   单路径）；默认构建 netlist 逐位不变；vendor 改动仅限 `ifdp→ipdp`
   取指流/PC tap 与 IFU→ID 边界 ifdef 旁路/接线，bundle 逻辑放
   `core/rtl/ct_nwisa_*` 新模块（ADJ §2.7.1/§2.7.2）。
5. BFI 接口位宽以 `PC_W` 参数化；A/B 必须支持同一 `PC_W` 配置。
6. 任何 A/B 特有逻辑（含异常 cause 映射、对齐检查、预测）留在 producer
   wrapper 侧，不得泄漏进 BFI 字段定义或 D3。

### 2.8 预测提示接口（非 BFI 核心）

- `[ADJ #13/§3.4/§2.7]` 预测（BTB/BHT/RAS/pcfifo）一律 **hint-only**；
  预测错误由执行解析 flush 纠正，不影响正确性。
- D0 不把预测信号并入 BFI。D2 可定义独立 prompt 接口（仅 consumer/
  producer 侧 predictor 消费，可含 bundle PC、guard 结果预测、
  目标提示等）并实现重定义（§8.4）；decoder/DBQ/egress 不得依赖该接口
  才能正确解码/发射。若 D2 选择把预测提示用于取指方向（例如选择顺序
  取指或 redirect），也必须显式走 `bf_redirect_*` + `flush`，且预测错误
  时 flush 恢复正确。

---

## 3. FAB（Bundle Assembly Buffer）+ Framer 契约（D2 输入）

> 追溯：ADJ #14、ADJ §2.6、C2；recon §2.2/§4。实现载体为 `core/rtl`
> 新模块（如 `ct_nwisa_bundle_framer`），vendor IFU 仅取指流/PC tap 接线。

### 3.1 容量、结构与 tie-off（frozen 下限）

- **新增 FAB**：32-bit syllable（word）粒度的环形/线性缓冲 + word/字节
  指针 + per-word valid + 每 word 地址/PC 或等价可重建元数据；容量
  **≥128 B = 32 个 32-bit word（2× 最大 64B bundle）**；**推荐 192–256 B
  （48–64 words）**以吸收 4B 对齐偏移/跨行/跨拍/重定向重叠
  `[ADJ #14/§2.6]`。实现可更大，但不得低于 128 B。
- **写法**：从 IFU 128-bit/拍流写入，每拍最多 4 个 32-bit syllable；
  必须支持 bundle 起始落在 128b line 内偏移 0/4/8/12 字节的任意 4B
  对齐情形与跨 line/跨页拼接（ADJ §2.6.1）。
- **不复用 RVC IBUF 语义**；不使用/不存储 `32_start`、halfword 长度链、
  RVC precode 或 `ct_ifu_ipdecode` 分支判定（ADJ §2.6、#14）。
- **LBUF**：NWISA 模式 v1 **禁用/tie-off**（性能特性，不影响正确性；
  未来可重定义为 ≥64B bundle loop buffer，不在 v1）（ADJ §2.6.3）。
- **µop/bundle cache**：允许作为实现侧时序/性能缓解（不阻塞 v1、不替代
  FAB/DBQ、不改编码，ADJ §2.6.5）；若引入不得改变 BFI 语义/§2.3 顺序。
- FAB 存**原始字节**（未解码），DBQ 存**解码后 DBR**，两者容量独立预算
  （ADJ §2.6.4）。

### 3.2 32-bit syllable 组装与对齐规则

- bundle 起始必须 4B 对齐（`pc[1:0]==2'b00`）；32-bit 音节是唯一组装
  粒度；bundle 总长 L 恒为 4 的倍数（8..64 B，§3.3 表）。
- 顺序下一 bundle 起始 = 当前 bundle 起始 + L（无需 stop bit/逐条长度
  链；边界由 header `fmt[5:0]` 自含，ENC §2.5/§7、ADJ §2.6.2）。
- 重定向/分支目标只要求 32-bit 对齐；**不要求是真实 bundle 入口**
  （后者是软件/链接器义务，SPEC §16.1-3）；对齐检查在取指侧产生
  `FETCH_MISALIGNED` 取指异常（§2.5），非 decoder DLC。
- 取指 beat 的 128-bit（4 word）按地址对齐写入 FAB 对应 word 槽；
  per-word valid 标记有效；异常 beat 可携带部分有效字掩码与异常标记。

### 3.3 bundle 定界算法（exact，frozen）

FAB consumer（framer）逐 bundle 执行：

1. 等待 bundle 起始 word（地址=`next_pc`，4B 对齐）在 FAB 中 valid；
   读出 32-bit header：`fmt = bits[5:0]`、`grp_mask = bits[20:6]`、
   `reserved = bits[31:21]`（ENC §2.5 / golden `header_layout`）。
2. 查 16 格式目录（与 `golden_decode_tables.json` 同源）：
   `fmt∈0..15` 时表定 `payload_slots`、`L = 4 + 4*payload_slots` 字节
   （= 64/96/128/256/384/480/512 bit 对应 8/12/16/32/48/60/64 B）。
   `fmt∉0..15`（fmt≥16/未分配）→ **DLC-01 不可定界**：按 §2.6 发出
   特例 frame 并进入 framing halt；**不**继续顺序 framing。
3. 等齐 L 字节（`L/4` 个连续 word valid；跨 128b line/跨页由 FAB
   连续地址槽完成；若期间取指异常见 §3.4）。
4. 组帧：把 word `j`（j=0..L/4-1）写成小端字节流到 `bf_data`（§2.2）；
   `bf_len_bytes=L`、`bf_pc=next_pc`、`bf_fetch_exc_vld=0`；`bf_data`
   的 bits ≥ `8*L` 无关（producer 置 0 亦可）。
5. 交 BFI `valid/ready` 握手（§2.3）；**握手完成前不得释放/覆盖该
   bundle 的 FAB word**；握手成功后消费指针前进 L 字节（L/4 words），
   `next_pc += L`，重复 1。
6. 若 `flush`/有效 redirect 到来：立即清空 FAB 有效位/framing 状态/
   halt 标志，`next_pc = bf_redirect_pc`（若仅 flush 无 redirect，则由
   前端 wrapper 提供用于重启的 PC；见 §2.4），回到步骤 1；不得继续
   旧流，不得产生孤儿 frame。

**定长表（与 golden 同源，D2 从 JSON 生成，不得手写）**：

| fmt | L(B) | slots | fmt | L(B) | slots |
|---:|---:|---|---:|---:|---|
| 0 | 8 | O | 8 | 32 | O4 X L2 |
| 1 | 12 | O L | 9 | 48 | O8 D2 X |
| 2 | 12 | O X | 10 | 48 | O6 D2 X L2 |
| 3 | 16 | O3 | 11 | 60 | O10 X L3 |
| 4 | 16 | O L2 | 12 | 64 | O13 X2 |
| 5 | 16 | O2 X | 13 | 64 | O10 X L4 |
| 6 | 16 | O X L | 14 | 64 | O11 X2 L2 |
| 7 | 32 | O5 D X | 15 | 64 | O12 X L2 |

### 3.4 跨 line/跨页拼接、取指异常 mid-bundle、backpressure

- **跨 line/跨页**：FAB 以 32-bit 地址索引环形槽；128b beat 可能只覆盖
  bundle 的一部分，相邻 beat 可能跨 128b line/cache page；framer 仅按
  连续 word 地址读取，**不允许**把 bundle 假设在单 line 内或有半字对齐
  拼接（ADJ §2.6.6）。跨页缺页/访问异常按 §3.4 异常规则处理。
- **取指异常 mid-bundle**：若在 bundle 起始 header word 尚未取得时发生
  取指/MMU 异常 → 发 fetch-exc frame：`bf_pc=next_pc`、`bf_len_bytes=0`、
  `bf_fetch_exc_vld=1`、`vec`=映射 cause；随后进入 halt 等待 redirect/
  flush。若 header 已取得且 fmt 合法，但后续 word 取指异常 → 发
  fetch-exc frame：`bf_pc=next_pc`、`bf_len_bytes=L`、`vld=1`、`vec`；
  `bf_data` 可用部分无关；随后进入 halt 等待 redirect/flush（异常将
  触发系统重定向）。**不得**把部分 bundle 当正常 frame 交付，不得基于
  不完整字节解码。
- **backpressure**：`bf_ready=0` 时完成组帧的 frame 保持在 FAB/待发
  状态（payload 稳定）；FAB 满时 framer 必须反压 IFU 写流（deassert
  上游 ready）且不得丢字/覆盖未消费 word；backpressure 解除后按序
  继续。不得因为下游 stall 跳过/重排 bundle。
- **flush**：清空 FAB valid、framing halt、待发 frame、指针；同拍不
  产生有效 `bf_valid` 传输（§2.3）。
- **reset**：`cpurst_b=0` 清全部 valid/指针/halt，回到初始等待重定向
  入口 PC（由前端 wrapper 提供；BFI 不定义复位 PC 来源）。

### 3.5 D2 验证义务（摘要，详见 §9/§10）

- 跨 2–4 cache line / 跨页 bundle 无丢字/错序；重定向/异常冲刷无
  孤儿 continuation；backpressure 不丢不重；4B 偏移 0/4/8/12 全覆；
  fmt 0..15 全长度回归；DLC-01 halt 行为定向；异常 mid-bundle 定向；
  与方案 B BFI 同语料逐字节一致（若 B 已实现；否则 BFI producer
  模型做参考）。
- 断言/覆盖器：FAB occupancy、word valid、写 4 word/拍、跨行计数、
  halt 计数、flush 清零、BFI frame 计数、协议违例计数（§9.7）。

---

## 4. 解码核心契约（D3）

> 追溯：ADJ §2.1.1/§2.1.2 C1/C2、ADJ §2.5（Q11 信任模型）、ADJ §3.3；
> ENC §10（DLC-01..23）、golden `decoder.py`/`golden_decode_tables.json`。

### 4.1 输入原子性与完整扫描要求（C1）

- D3 以**完整 BF** 为原子输入（BFI 握手得到）；在**全部字节到齐且整
  bundle DLC 判定完成**之前，不得产生/发射任何 µop（C1）。
- D3 输出一个 **DBR**（Decoded Bundle Record，§4.10）写入 DBQ；DBR 是
  原子项，**不允许半解码 bundle 进入 DBQ**。
- **全 bundle 扫描架构要求** `[ADJ C1/§2.1.3 备选 C 论证]`：以下规则
  必须基于整 bundle 全局信息判定，D3 必须维护全局累加状态/整 bundle
  可见性后一次性决定 `illegal/dlc_rule` 与 canonical op 列表：
  - **DLC-11**：Σaux_bytes（按 program order 逐 O op 累加）与 `4*nX`
    的全局比较（前缀和/累加）；
  - **DLC-12**：`grp_mask` 需对照全 payload 的 `payload_slots`、
    `last_op_slot`（最高 real op 槽）、各槽是否含 real op/X/L 的所有位；
  - **DLC-13**：L 槽 pair-half 角色计数（全局每槽角色唯一/不重叠）、
    未引用 L 槽零检查、尾部未用 X 字节零检查；
  - **DLC-21**：real CF 总数 ≤1 且在最后非空 group、real trap 总数 ≤1；
    需要从全 bundle real ops 与 grp_mask 派生 group；
  - **DLC-22**：bundle 必须 ≥1 real non-sentinel op（全局非空）；
  - 所有逐 op 局部错误（DLC-03/04/06/07/08/09/10/14/16/17/18/19/20/23
    及局部 DLC-13 高位检查）也必须先折叠进整 bundle 结果，再一次性
    决定是否整体 `illegal=1`（**任一违规 ⇒ 整记录 illegal=1，不产生任何
    合法 op 输出**，§4.5/C2）。
  - 规则优先级见 §4.7；全 bundle 扫描禁止“边解边发”（ADJ §2.1.3
    备选 C 已否决）。

### 4.2 解码流程摘要（权威表/算法来自 golden，同源生成）

D3 必须实现的字段/表处理（**机器事实源**：`golden_decode_tables.json`
/ `catalog_draft.py`；RTL 表由 D1 从 JSON 生成，不得手写）：

1. header：`fmt=bits[5:0]`、`grp_mask=bits[20:6]`、`reserved=bits[31:21]`；
   先查 fmt（DLC-01），再查 reserved=0（DLC-02）。
2. 16 格式目录 → `slots` 序列（canonical `O^a D^b X^c L^d`）、每槽
   bit offset（header 32 + 32*i）。
3. O 槽：32-bit 字 `opcode[31:24], opA[23:16], opB[15:8], opC[7:0]`；
   O sentinel `0xB1`（zero ops，字段零检查）；否则查 256-entry
   `opcode_table`（mnemonic/size/cond/family/range/aux_fields/
   aux_bytes/o_operand_bytes/o_operand_schema）；未分配 0xB2–0xFF →
   DLC-18。
4. X 槽：按格式拼接为 `4*nX` 字节数组（X0 byte0..3, X1 byte0..3…）；
   aux 字节按 program order over O slots 的前缀和定位（D aux=0）；
   单字节记录不跨 X 槽、2 字节 adc/sbc 可跨 X0/X1、不得越过
   `4*nX-1`；溢出 DLC-11。
5. Scheme A6 操作数字节解码（256-byte golden 表，ENC §2.5/E-3）：
   `00=GPR`、`01=FPR`（v1 不合法）、`10 bit5=1=PRED`、
   `10 bit5=0 bit4=0=TEMP`、`10 bit5=0 bit4=1=LITREF`（bit3=width,
   bits[2:0]=index）、`11=SIMM`（signed 6-bit raw）。
6. L 槽：尾部 `nL` 个 32-bit 字；LITREF 解析：
   width0 index<nL → 单槽 32-bit 符号扩展值；
   width1 index 偶且 index+1<nL → `lo=L[idx]`, `hi=L[idx+1]`,
   `value=(lo | hi<<32)`（恒 LE 低字偶槽/高字奇槽；**必须接受非规范
   64-bit，DLC-05**）；literal 角色计数/未引用零/DLC-04/03/13/20/23
   按 golden。
7. D 槽：每 32-bit 字拆 H0=bits[31:16]（program-order first/low）、
   H1=bits[15:0]（second/high）；每 half `opcode[15:12],A[11:9],
   B[8:6],C[5:3],flags[2:0]`；D sentinel opcode=9（零 op，字段必须全 0）；
   D opcode 10..15 reserved ILLEGAL；func 0..8 mnemonic
   add/sub/and/or/xor/not/sll/srl/sra；flags bit2=size(.d=1/.w=0)、
   bit1=B_imm、bit0=C_imm；B/C 为 GPR r0–7 或 SIMM unsigned 0–7；
   `not` C=0 且 C_imm=0；real halves 按 H0→H1 进入 program order。
8. sentinel/O/D/X/L：sentinel 槽不产生 op、不计 program order/fault
    slot/group；O sentinel 0xB1 的 opA/B/C 必须 0；D sentinel
   A/B/C/flags 必须 0；`grp_mask` 在 zero-op/sentinel 槽必须 0。
9. program order = payload slot-word 序：O 槽升序 → D 槽按槽序、每 D
   槽 H0→H1（sentinel/X/L 不产生 op）；real op 紧凑编号
   `fault_slot=0..real_op_count-1`（≤12）。

### 4.3 DLC-01..23 硬件检查矩阵（逐条，绑定）

> 追溯：ADJ #11（§2.5 表逐行）；`golden_decode_tables.json
> "decoder_legality_rules"`；`decoder.py` 为**权威期望输出**。
> 表列：分类（F=格式级 ILLEGAL，C=接受规则）；执行（HW=硬件必须检出；
> COMPILE=编译期；TRUST=信任）；检测要求（D3 RTL 必须实现）。
> **精确 rule_id 等价门**见 §4.7。

| Rule | 类 | 执行 | 检测逻辑要求（必须与 `decoder.py` 语义一致） | 追溯 |
|---|---|---|---|---|
| DLC-01 | F | **HW** | header `fmt` 不在已分配 0..15（`FORMAT_BY_ID`）⇒ DLC-01。且触发 C2：framer halt/len=0 特例（§2.6）；优先级先于 DLC-02。 | ADJ §2.5 #11；C2 |
| DLC-02 | F | **HW** | `header.reserved[31:21] != 0` ⇒ DLC-02（在 fmt 合法后检查）。 | ADJ §2.5 |
| DLC-03 | F | **HW** | LITREF width=0：`base index >= nL`（nL 为所选 fmt 尾 L 槽数）⇒ DLC-03。 | ADJ §2.5 |
| DLC-04 | F | **HW** | LITREF width=1：index 奇数或 `index+1 >= nL` ⇒ DLC-04（偶对齐/pair 越界）。 | ADJ §2.5 |
| DLC-05 | **C** | **HW 必须接受** | 任何对齐 width=1 pair（经 DLC-04 边界检查后）**必须解出完整 64-bit** `(lo|hi<<32)`，即使值落入 signed32 也不得拒绝/截断/改写；非拒绝规则。正向接受测试为硬门（§4.6）。 | ADJ #11/§2.5 |
| DLC-06 | F | **HW** | 对每个 O opcode，`o_operand_schema` 为 `None` 的 O operand 字节位置（未用位置）必须 `0x00`；非零 ⇒ DLC-06（在 DLC-19 逐字段检查之前）。 | ADJ §2.5 |
| DLC-07 | F | **HW** | `cmp` 的 pd 谓词（PRED 类操作数，role=pd）必须为偶数且 `p2..p30`；否则 DLC-07（pair 写原子语义由 CMP_TEST 隐含）。 | ADJ #7/§2.5 |
| DLC-08 | F | **HW** | 谓词逻辑（pand/por/pxor/pnot/pmov）目标 pd 必须 `p1..p31`；`p0` ⇒ DLC-08。 | ADJ §2.5 |
| DLC-09 | F | **HW** | `carry_cout` aux 谓词值必须 `p1..p31`（`p0` ⇒ DLC-09）；`carry_cin` 允许 `p0`；guard/sel pq 允许 `p0`（合法）。 | ADJ §2.5/§2.4.4 |
| DLC-10 | F | **HW** | modifier 合法性：按 opcode spec `modifiers` 集合，禁止非法 `be`/`ord` 组合（load/store 含 ldx/stx 允许全部 8 组合；atomic-like 的 `.be` 属 DLC-10；非允许 ord/be 属 DLC-10）。**与 DLC-16 的优先关系按 decoder.py：atomic ord=3 先命中 DLC-16，再判 allowed/be。** | ADJ §2.5；decoder.py `_validate_modifier` |
| DLC-11 | F | **HW** | byte_aligned 模式：按 program order 累加 O op 的 `aux_bytes`（D/sentinel aux=0），`Σaux_bytes > 4*nX` ⇒ DLC-11（逐 op 检查 `cursor + demand > 4*nX` 等价；**全 bundle 前缀和/累加**）。 | ADJ §2.5/§11；ENC §2.2 |
| DLC-12 | F | **HW** | `grp_mask` 校验：令 `last_op_slot` = 最高含 ≥1 real non-sentinel op 的 payload 槽号；对 j=0..14：若 bit j=1，则必须满足 j<payload_slots、槽 j 为 O/D 且含 ≥1 real op、`j < last_op_slot`；j==last_op_slot（trailing-group hole）、j 在 X/L/zero-op/>=payload_slots 均必须 0；否则 DLC-12。**全 bundle**。 | ADJ §2.5；ENC §10 |
| DLC-13 | F | **HW** | 未用/保留位=0 + literal 角色：aux 谓词/guard/carry 字节 bits[7:5]=0（含 carry_cout/cin 5-bit 字段）、modifier 字节 bits[7:3]=0；未消耗 X 字节=0；未引用 L 槽=0；sentinel 字段零（见 DLC-17）；L pair-half 角色计数（width1 声明偶槽 64-low+奇槽 64-high、width0 声明单槽 32；每槽只能一种一致角色；32-vs-64 或 pair 重叠冲突 ⇒ DLC-13；同角色重复引用允许 dedup）；D `not` C=0 且 C_imm=0（其 rule_id 以 decoder.py 为准：DLC-14，不在此条）。检查顺序与子条件按 decoder.py。 | ADJ §2.5/§3.3；ENC §2.5/§10 |
| DLC-14 | F | **HW** | D opcode 10..15 reserved（9 为 sentinel，不属于此条）⇒ DLC-14；未知 D func ⇒ DLC-14；`not` 时 C!=0 或 C_imm!=0 ⇒ DLC-14；D operand GPR/SIMM 3-bit 域检查（恒在 r0–7 / 0–7，但按 golden 实现）。 | ADJ §2.5 |
| DLC-15 | F | **COMPILE** | 格式容量不变量（O+D+X+L≤15、O+2D≤13、nX≤2、nL≤4/8）由 catalog validation 保证；**硬件不运行时重算**，仅使用格式表（fmt 合法 ⇒ 槽结构固定）。不是 RTL 负向门（§4.4/§9.3）。 | ADJ §2.5；ENC §10 |
| DLC-16 | F | **HW** | atomic `.so`：atomic-like（ATOMIC family 或 lr/sc）且 modifier `ord=3(.so)` ⇒ DLC-16（优先于 DLC-10）；`ld/st/ldx/stx`（含索引）的 8 组合合法；atomics 仅 ord∈{none,aq,rl}、无 be/so。 | ADJ §2.5；ENC §3/§10 |
| DLC-17 | F | **HW（可判定部分）** | O sentinel `0xB1` 解为 zero op 且 `opA/opB/opC` 必须 0；D sentinel `9` 解为 zero op 且 A/B/C/flags 必须 0；否则 DLC-17。zero-op/sentinel 槽 `grp_mask` bit 必须 0（由 DLC-12 判）。无 literal/aux 引用（zero op 不消费 aux/ref；未用 X/L 非零由 DLC-13 判）。**“encoder MUST 填满所有未用 O 槽/D 半槽为 sentinel”是不可观测 encoder contract，硬件信任，不构成额外 DLC 条件**。 | ADJ #11/§2.5；ENC §2.3/§10 |
| DLC-18 | F | **HW** | 保留/未分配 O opcode `0xB2..0xFF`（opcode table range=free_reserved）⇒ DLC-18（在 sentinel/0xB1 检查之后）。 | ADJ §2.5 |
| DLC-19 | F | **HW** | 操作数类别 schema：每个 O operand 字节类别必须 ∈ `o_operand_schema[pos].allowed_categories`（GPR/TEMP/PRED/SIMM/LITREF；FPR v1 一律不允许）；MEM base/index 仅 GPR；offset 仅 SIMM/LITREF；AMO/SC data 仅 GPR/TEMP；st data ∈ GPR/TEMP/SIMM/LITREF；否则 DLC-19。 | ADJ §2.5 |
| DLC-20 | F | **HW** | memory offset：若 offset 字节为 LITREF 且 width=1 ⇒ DLC-20；否则解析 signed32 值必须 ∈[-2048,2047]，越界 ⇒ DLC-20；SIMM signed6 恒在范围。 | ADJ §2.5；ENC §4 |
| DLC-21 | F | **HW** | 全局 CF/trap 放置：计数忽略 sentinel；real CF（jmp/call/ret）≤1 且必须在**最后非空 group**（含 last_op_slot 的 group；group 由 real op 槽间 grp_mask 派生；尾部 sentinel/X/L 不产生 group）；real trap（syscall/ebreak）≤1；违规 ⇒ DLC-21；trap+CF 同 bundle 合法（各受 1 限制）。**全 bundle**。 | ADJ §2.5；ENC §10 R-6 |
| DLC-22 | F | **HW** | bundle 必须含 ≥1 real non-sentinel op；全 sentinel bundle ⇒ DLC-22（在 sentinel 解码之后；last_op_slot 仅对非空 real 集定义）。 | ADJ §2.5；ENC §10 R-7 |
| DLC-23 | F | **HW** | 直接 jmp/call target：LITREF width=0 合法（32-bit signed byte offset ±2GB，基准 bundle 起始 PC）；LITREF width=1 ⇒ DLC-23；间接 jmp reg/TEMP 无 literal width 规则；取指 32-bit 对齐是运行时 fetch-alignment 异常（§2.5/§8），非 decoder DLC。 | ADJ §2.5；ENC §4/§10 R-9 |

### 4.4 信任/软件/编译期/运行时边界（冻结，ADJ #11/§2.5）

**硬件必须检出并可报 ILLEGAL 的格式面**：DLC-01..14、DLC-16..23 的全部
decoder 可判定条件（含字段零检查、类别/范围/放置/计数/角色冲突）。
**仅以下不属硬件 DLC 义务**：

1. **DLC-15**：编译期 catalog validation（`catalog_draft.validate_catalog`）；
   硬件仅信任格式表（fmt 合法即固定槽结构）。
2. **DLC-17 的 encoder fill 义务**：未用槽填 sentinel 不可观测，信任
   encoder；但 sentinel 字段零/zero-op 语义可判定部分硬件必检。
3. **依赖级非法**（同 group 跨 op RAW/WAW、`@n` 先读后产/跨 `.end` 重写、
   同 group WAW 等，SPEC §3.2 R6/§13.8(b)）：行为未定义，软件/checker
   负责；硬件不保证、不得作为架构义务进关键路径（可做 debug 辅助）。
4. **编码 canonical 化/去重/未用槽填充/signed32→32b 规范化**：信任
   encoder（不可观测）；DLC-05 要求 decoder 接受非规范 64-bit。
5. **跳转目标是“真实 bundle 入口”**：软件/链接器义务；硬件只查 32-bit
   音节对齐（运行时取指对齐异常，非 decoder DLC）。
6. **`{rc=N}`/hints**：逻辑层注解，不编码，decoder 无字段（ENC §10
   R-11）。
7. **取指 32-bit 对齐异常**：运行时取指异常（§2.5），非 decoder
   ILLEGAL。

### 4.5 非法 bundle 单占位 µop 规范（C2，冻结）

`illegal=1` 的 bundle **不产生任何合法 µop**；发射流中产生**恰好 1 个
占位 logical µop**，整 bundle 仍为 1 个 `macro_t`（§5.1）。字段冻结：

**占位 logical µop** `[ADJ C2 + D0-FREE 零值填充]`：

| 字段 | 值 |
|---|---|
| `op_class` | `ILLEGAL` (31) |
| `function_id` | `ILLEGAL_OP` (0xFF) |
| `ext_func` | 0 |
| `src0/src1/src2` | class=INT idx=0 `vld=0` |
| `dst` | class=INT idx=0 `vld=0` |
| `pred_src` / `pred_dst` | class=PRED idx=0 `vld=0` |
| `operand_size` | B8 (0)（默认零值；`[D0-FREE]`） |
| `result_mode` | NONE (0) |
| `imm` | 0（NWISA profile imm64=0） |
| `imm_kind` | NONE (0) |
| `pc_src` | 0 |
| `macro_ref` | 0（单 macro packet 固定值） |
| `group_seq` | 0 |
| `first` | 1 |
| `last` | 1 |
| `attributes` | 0（16-bit 全 0） |
| `fault_slot` | 0 |
| `ext_func`/`restartable` 等仅存在于 macro/逻辑字段，见下 |

**占位 macro_t**（每 bundle 一份，逐槽复制到该唯一 µop）：

| macro_t 字段 | 格式/非法 DLC 情形 | 取指异常情形（优先） |
|---|---|---|
| `pc_off[14:0]` | 0（legacy 镜像，NWISA 不依赖） | 0 |
| `inst_len[6:0]` | `bf_len_bytes`（fmt 有效时；DLC-01/fmt 未知时 0） | 0 或 fmt 表定长度（§2.5） |
| `exception_class[5:0]` | `ILLEGAL` (4) | `FETCH_ACCESS`(1)/`FETCH_PAGE`(2)/`FETCH_MISALIGNED`(3)（由 `bf_fetch_exc_vec`） |
| `exception_valid` | 1 | 1 |
| `serial_before/serial_after` | 0/0 | 0/0 |
| `privileged` | 0 | 0 |
| `assist` | 0（绝不走 Assist） | 0 |
| `restartable` | 0 | 0 |
| `commit_kind` | `GROUP` (1) | `GROUP` (1) |
| `control_flow_kind` | `SEQ` (0) | `SEQ` (0) |
| `isa_meta_ref` | 分配的合法旁表索引（有效域 1..255，0 保留无效；§6.11；核心记录含 bundle_pc/len/fmt/fault_slot/exception_class/exception_valid/dlc_rule；须在该 bundle 首个 µop 发射前分配） | 同左，exception_class=FETCH_*，dlc_rule=0 |

- 非法 bundle 若同时含 ui 格式错误与取指异常：**取指异常优先**，不报告
  格式 DLC（C2）；`illegal` 侧视为取指异常占位 macro（DBR
  `fetch_exc_vld=1`、`fetch_exc_class`=FETCH_*、`dlc_rule=0`、`illegal=1`）。
- `fault_slot=0`、`group_seq=0`、`first=last=1` 保证单 µop macro 完整。
- 占位 µop/macro 零值默认（B8/NONE、`attrs=0`、`fault_slot=0`、`SEQ`、
  `first=last=1`、`group_seq=0`、`macro_ref=0`、`commit_kind=GROUP`、
  `inst_len=bf_len/0` 特例）**已由 round-2 OQ-12 确认**并由 D1/D4
  golden 采纳；任何等价冻结值须 D1/D4 一致并写入 golden 期望。

### 4.6 DLC-05 强制接受语义（正向硬门）

- **定义**：任何 fmt 下 LITREF width=1 且 index 偶、`index+1<nL` 的合法
  pair（满足 DLC-04/13 角色一致）**必须被 D3 接受**并输出完整 64-bit
  值 `(L[i] | L[i+1]<<32)`（低字偶槽/高字奇槽，恒 LE）；即使该值在
  signed32 范围内也不得改判 DLC-03/04/05 或拒绝、不得只取低 32 位。
- **D1 门**：23 规则负向矩阵必须包含 DLC-05 **accept 正向向量**（值
  fits signed32 的 width=1 pair，以及 64-bit 真值向量），期望
  `accept=true`、无 `rule_id`、操作数 `imm` 值为完整 64-bit（黄金值由
  `decoder.py` 计算）。另含"若被误判为 reject 则门失败"断言。
- 注意 DLC-05 与 DLC-20/23 的交互：memory offset / branch target 若用
  width=1 LITREF，按 DLC-20/23 是 ILLEGAL（width 规则独立于 DLC-05 的
  accept 义务；DLC-05 只约束合法 pair 的解码值语义）。golden 为首要。

### 4.7 精确 `rule_id` 匹配门与多违规优先级（冻结）

- **验证门定义**：对每个负向向量，D1 以 `decoder.py` 运行同一 bundle
  字节串，捕获 `DecodeError.rule_id` 作为**唯一期望**；D3 RTL 的非法
  输出必须报告**完全相同**的 `rule_id` 字符串（映射到 5-bit
  `dlc_rule` 数值：`DLC-01`→1 … `DLC-23`→23；0=无）。禁止仅比较
  “是否为非法”或类别。
- **多违规优先级** `[D0-FREE]`：`decoder.py` 的实现检查顺序即冻结
  优先级（ADJ 要求“精确一致含非法路径 golden 权威”）：
  1. fmt → DLC-01；2. reserved → DLC-02；3. 按 payload 槽序扫描：
  O 槽顺序为 sentinel-字段零(DLC-17) → free opcode(DLC-18) →
  schema 未用字节(DLC-06) → aux 溢出(DLC-11) → 逐 aux 字段高位
  (DLC-13)/carry_cout p0(DLC-09)/modifier(DLC-16→DLC-10) → 逐
  operand：类别(DLC-19) → LITREF 解析与 claim(DLC-03/04/13) →
  offset width/range(DLC-20) → branch width(DLC-23) → pred pd
  (DLC-07/DLC-08)；D 槽顺序为 sentinel 字段(DLC-17) → reserved
  (DLC-14) → func/not(DLC-14)；4. 扫描后检查：尾部未用 X 非零
  (DLC-13) → 未引用 L 非零(DLC-13) → 全空(DLC-22) → grp_mask
  (DLC-12，按 j 升序) → group 构建 → CF 数(DLC-21) → CF 非末 group
  (DLC-21) → trap 数(DLC-21)。
  **权威仍是 `decoder.py` 对精确字节串的首次 raise**；D1 负向矩阵的
  多违规向量必须由 golden 生成期望，RTL 按上述顺序实现。
- **round-2 OQ-10 确认**：多违规 `rule_id` 优先级以现有
  `core/nwisa/dec/decoder.py` 的 raise 检查顺序为唯一 gate 权威（不改
  decoder.py）；D1 对精确字节串实算期望，D3 按同序实现；属确定性验证
  约定，不改冻结语义。
- fetch-exc frame 不进入 DLC 扫描（§2.5）；`bf_len_bytes` 与 fmt 不匹配
  属 BFI 协议违例（assertion），不产出 DLC（§2.3.4）。
- D1 的 23 规则矩阵格式/覆盖要求见 §9.3；D3 必须零 mismatch。

### 4.8 DBR 字段（Decoded Bundle Record，D3→DBQ）

DBR 是 D3 对完整 BF 的解码结果，原子写入 DBQ。字段/宽度冻结如下
（实现可压缩/重排位序，但必须无损提供以下语义字段；`[D0-FREE]` 仅
位打包序与可省略未用宽度的实现自由）：

**Bundle 级（`W_bundle`）**

| 字段 | 宽度 | 语义 |
|---|---:|---|
| `bundle_pc` | `PC_W` | bundle 起始 PC 全宽；v1 40-bit（`42`/高位由系统扩展）；`bf_pc` 直通 |
| `len_bytes` | 7 | 表定字节长度 8..64；DLC-01/fetch-exc header 未知 = 0 |
| `fmt` | 6 | 原始 fmt 字段（DLC-01 也保留原值） |
| `illegal` | 1 | 任一格式 DLC 违规或 fetch-exc 占位 = 1 |
| `dlc_rule` | 5 | 0=无；1..23 = DLC 编号（多违规按 §4.7 首条）；fetch-exc=0 |
| `fetch_exc_vld` | 1 | 取指异常标记（BFI 直通；取指优先时=1） |
| `fetch_exc_class` | 6 | `EXC_CLASS` 枚举（FETCH_* 或 0，`fetch_exc_vld` 有效时） |
| `real_op_count` | 4 | 0..13；非法/取指异常占位=0；legal = canonical op 数 |

**Canonical Op Record（COR，每个 real op 一条；最多 13 条）**：

| 字段 | 宽度 | 语义 |
|---|---:|---|
| `form` | 2 | 0 = O 音节操作；1 = D-half 操作；2..3 保留 |
| `opcode` | 8 | form=0：catalog 8-bit O opcode（含 base/guard/modifier、size/cond 由条法确定）；form=1 时=0 |
| `d_func` | 4 | form=1：D opcode 0..8（add/sub/and/or/xor/not/sll/srl/sra）；form=0 时=0 |
| `d_size` | 2 | form=1：0=.w, 1=.d；form=0 时=0 |
| `fault_slot` | 4 | program order 紧凑序号 0..12（real ops only；见 §6.10/§7） |
| `guard_vld` | 1 | 该操作带 guard 谓词（guard_variant） |
| `guard_pred` | 5 | guard 谓词索引 p0..p31（`guard_vld` 时有效） |
| `be` | 1 | `.be` modifier（来自 modifier aux；否则 0） |
| `ord` | 2 | 0=none,1=aq,2=rl,3=so（modifier aux；否则 0） |
| `opnd[0..2]` | 3 × 75 | 最多 3 个 spec O 操作数（按 spec 顺序/槽展开；MEM base_imm→[base,offset]、base_idx→[base,index]、base_only→[base]；D 操作数按 [dst,src1,src2]/not[dst,src]）：每项 `{cat[2:0] (0=GPR,1=TEMP,2=PRED,3=SIMM,4=LITREF), idx[5:0], imm[63:0], imm_w[1:0] (0=none,1=32b,2=64b)}` |
| `aux_pq` | 5 | `sel` 的 pq（`sel_pq` aux）；否则 0 |
| `aux_cout` | 5 | `add.c/sub.c/adc/sbc` 的 carry_cout；否则 0 |
| `aux_cin` | 5 | `adc/sbc` 的 carry_cin；否则 0 |

- COR 共 16+4+1+5+1+2+225+15 = **269 bit**（每 bundle 最多 13 条 ≈
  3.5 kbit/记录，与 ADJ §2.1.3 的约 3–5 kbit/记录量级一致；
  `[D0-FREE]` 位打包）。
- 未用 `opnd` 槽全 0（cat=0/idx=0/imm=0/imm_w=0）；`cat` 编码值 5..7
  保留（D3 不得产生）。
- `imm` 已按 canonical 语义解析并符号/零扩展至 64 bit（§7.1）：
  SIMM signed6 sign-extend；D SIMM unsigned3 zero-extend；LITREF width0
  sign-extend signed32；width1 full 64；非立即数操作数 `imm=0, imm_w=0`。
- guard/sel/carry/aux 已解出具体谓词索引值（重复存储 guard 与 opcode
  变体信息；`guard_vld`/opcode 决定 D4 的 PREDICATED 或 sel pq 语义）。
- `grp_mask`/`;;` group 信息**不进入 COR**（对硬件/µop 透明，SPEC
  §3.2(d)、ADJ C5）；仅用于 D3 内 DLC-12/21 检查。
- literal 原始 32/64-bit 值已解析进对应操作数 `imm`；原始 bundle 字节
  在 `isa_meta` sidecar（§6.11）保持供 mtval/debug。
- `COR` 中的 `cat=PRED` 操作数既可能是一般谓词源（pand/pa）也可能是
  cmp pair 目标 pd/PRED_OP 目标，D4 按 opcode schema/role 判别（§7.3）。

### 4.9 DBR 宽度/存储说明

- DBR 宽度参数化：`W_bundle(PC_W) = PC_W + 7+6+1+5+1+6+4` =
  `PC_W + 30`；加 13×COR(=3497) => v1 `40+30+3497 = 3567 bit`（实现
  可按 `real_op_count` 仅存有效条，但 DBQ 容量按最坏/槽计费，§5.1）。
- D3 不得输出任何“clipped”字段：`bundle_pc` 全宽、`fault_slot` 完整、
  `imm` 64-bit 完整（DLC-05/64-bit literal）。

---

## 5. DBQ 与发射契约（D3/D4→ID/IR）

> 追溯：ADJ §2.1（C1–C14）、ADJ §2.2、§3.3。C1–C14 为绑定条款，以下
> 展开为可直接 RTL 化规则；每条具名。

### 5.1 DBQ（Decoded Bundle Queue）容量与队列语义（C1/C10）

- DBQ 保存**完整解码且合法性已确定**的 DBR（含 illegal/fetch-exc 占位
  记录），**严格 FIFO、不重排**；DBR 仅在整 bundle 扫描结束后**原子
  入队**（半解码不可入）。
- **容量下限**（round-2 **R2-S5** 修正，取代 round-1 C10 的 26/4）：
  - `record_capacity >= 6` 条 DBR 记录；
  - `canonical_op_slot_capacity >= 30` 个 canonical op 槽（同时覆盖
    `2×13 + 4×1 = 30` op 槽 / `2+4 = 6` record 的场景）；
  - **推荐实现 ≥8 record / ≥32 op 槽**；容量只可更大，不可更小。
  - D2 报告中须列实际配置的 record/op 双账本（record 计数与 op 槽计数
    分开核算）。
- **计费/入队规则**（round-2 **R2-S5**）：每条 DBR 占 1 record；op 槽按
  `real_op_count` 计；占位 macro（illegal/fetch-exc）占 1 record、按
  **0 个 canonical op** 计（实现可不占 op 槽，或按 `max(N,1)` 保守计
  1 槽）。入队前必须确认 record 与 op 槽均有空间，否则 D3 对 BFI
  `bf_ready=0` 停顿（反压 FAB/producer），**不得丢/覆盖/部分入队**。
- **溢出>64 展开**（C10/C5）：D4 展开后 logical µop 数 `N` 必须 ≤64
  （§7.15 证明：`p_max=4`, `N_max=13×4=52≤64`）；若任何 DBR 展开 N>64，
  属 **D4 映射契约错误**，DBQ 不得接收/发射并触发 assertion（不得静默
  溢出 6-bit `group_seq`）。
- 队列满/回压边界：D3 可完成解码但无空间时，保持 BF 输出（`bf_ready`
  低），不得在 DBQ 满时启动下一 bundle 的发射；flush 原子清所有有效项
  （§5.5 C8）。

### 5.2 Egress packet（4-slot）格式（C4/C12）

复用/对齐现有 ID→IR 4-slot 边界（ADJ §2.1.1）；每拍最多 4 个 logical
µop，槽 0 最老。每槽 `i=0..3`：

| 字段 | 宽度 | 语义 |
|---|---:|---|
| `valid` | 1 | 本槽含合法 logical µop；空槽=0（气泡） |
| `luop` | NWISA profile logical_uop_t 宽度（§6：202 bit） | logical µop 全字段（含 `group_seq/first/last/macro_ref`、`fault_slot`、16-bit attrs、64-bit imm） |
| `macro_t` | NWISA macro_t 宽度 49 bit（§6.4） | 该 µop 所属 bundle 的 macro_t 逐位复制（C5） |
| `macro_ref` | 4 | **packet 作用域** bundle 索引（§5.3）；同 macro 槽相同 |

- 槽 0 最老；packet 内按 program order 从 slot0 起**连续填充**有效
  µop（`valid` 有效前缀 `0..k-1`，其后 0；不制造中间空洞、不跳过/重排，
  C6）`[D0-FREE 连续性]`；下游 stall 时整 packet 稳定保持（C7）。
- 4 槽外另与 legacy IR 对齐的控制面（C12）：packet valid/stall/flush/
  clock-enable 与 legacy 4-slot IR 边界信号严格同拍对齐（Lane B 先例）；
  默认 RV64 构建不实例化该路径（ifdef/生成式剔除）且 netlist 不变。
- `macro_t` **每槽一份**（不是 packet 共用一份），以支持跨 bundle 打包。

### 5.3 C1–C14 可 RTL 化条款展开（逐条绑定）

- **C1 完整解码先于发射**：D3 产出 DBR 才可入 DBQ；发射游标只能从
  DBQ 头部 DBR 取 µop；DBQ 为空不得发射任何 µop（`valid=0`）。
- **C2 非法 bundle 单占位**：见 §4.5；整 bundle 1 个占位 macro µop，
  `first=last=1, group_seq=0, macro_ref=0, commit_kind=GROUP`，不允许
  “部分合法 µop 外泄”。取指异常优先、DLC-01 定界停止见 §2.6/§4.5。
- **C3 严格顺序流**：从 DBQ 到 egress 的 logical µop 序列是**单一
  program-order 流**。bundle 内顺序固定：canonical op 升序
  （fault_slot 0..N-1），每 op 的展开 piece 按 D4 映射表固定升序
  （AMO: load-old→ALU-new→store-new→MOV rd=old，4 piece；物化 piece 在
  其消费者 piece 紧邻之前；无 decoder-side fence piece，见 §7.7）。
  **禁止
  非连续交错**：A 开始发射后，A 剩余 µop 必须先于任何更年轻 bundle B
  出现在发射流；不得中途切到 B 再回 A（bundle A 的 `last` 发射并握手
  前，B 的 µop 不得出现在 A 剩余 µop 之前）。
- **C4 packet 可跨界打包**：一个 4-slot packet 可以包含相邻 bundle 的
  尾+头（例：A 剩 2 µop + B 首 2 µop），前提：
  1. A 的剩余 µop 全部先于 B 占槽（严格 program order）；
  2. B 的 DBR **已在 DBQ 且合法/占位完整**（B 已完成 C1 合法性判定）；
  3. 每槽独立携带所属 bundle 的 `macro_t` 与 `macro_ref`；
  4. 跨 bundle 打包不改变 macro 边界与 program order；A 的 `last` 在
     其最后一个槽，B 的 `first` 在其第一个槽。
- **C5 continuation 复制/编号规则**（同一 bundle 所有发射槽，含跨拍/
  跨 packet）：
  - `macro_t` 字段逐位相同（bundle PC、inst_len、exception_class/vld、
    commit_kind、control_flow_kind、isa_meta_ref、serial_before/after、
    privileged、assist、restartable、pc_off legacy）。
  - `first=1` 仅在该 bundle **第一条被发射 logical µop**；`last=1` 仅在
    最后一条；每 bundle 恰好一个 first、一个 last（单 µop macro 同一
    µop 同时 first=last=1）。
  - `group_seq` = 该 bundle 内 logical µop 的**连续稠密序号 0..N-1**
    （**不是** NWISA `;;` group 号；`;;` 对硬件透明，SPEC §3.2(d)）；
    跨拍/跨 packet 连续递增；N ≤64（6-bit 0..63）；不得跳号/重号。
  - 发射 FSM 在 bundle 发射期间持有当前 bundle 上下文（DBR/展开状态/
    下一 `group_seq`/总 N/本 bundle macro_t）直到 `last` 发射并握手；
    期间不得提前释放/改写；DBQ 对应项在 `last` 握手后释放（或按实现
    在吸收入发射窗口后释放但不得影响元数据一致性）。
- **C6 空槽/气泡**：无合法 µop 的槽 `valid=0`；因下游 stall/DBQ 暂空
  导致的空槽**不得**改变已发 µop 顺序/编号；不得为填槽跳过/重排；同一
  bundle 尚有未发 µop 且 DBQ 有完整 DBR 时不得插入无关 bundle 的 µop
  （连续性）。packet 内有效槽从槽 0 连续填充（`[D0-FREE]`）。
- **C7 stall 语义**：下游反压（`idu_ifu_id_stall`/IR `stall`/背压）时，
  发射游标、DBQ 头上下文、当前 packet 内容及所有 valid/order/macro
  元数据必须**稳定保持**（valid/order/macro 不变），**不丢不重**，
  不推进 `group_seq`、不释放 DBQ 项；可使用标准 valid/ready 或与
  legacy IR 相同 gate/stall 条件；stall 解除后从原状态继续，不得重复
  已握手 µop。
- **C8 flush/kill 原子清除**（`rtu_idu_flush_fe` / `iu_yy_xx_cancel` /
  legacy 等价 flush，含分支重定向冲刷与异常重定向）：
  1. **当拍**发射输出 `valid` 必须门控为 0（下游不得采到半包新 µop）；
  2. 发射状态机 `emit_active`、bundle 游标、展开窗口、DBQ **全部有效
     项**原子无效化（同拍/生效沿，前端从 redirect PC 重取/重解码；不
     存在“旧 bundle 孤儿 continuation”）；
  3. 已进入下游 rename/ROB 的部分 piece 由同一 flush 清掉（下游按
     legacy 同等 flush 语义）；bundle 原子提交门（GROUP）确保永不提交；
  4. flush 与 stall 同拍：**flush 优先**；flush 持续多拍时每拍均保持
     valid=0 与状态清除，直到释放后重新起始。
- **C9 异常/中断位置**：
  - 解码 ILLEGAL/取指异常由 C2 在发射前决定，整 bundle 仅 1 占位
    macro，无部分合法 µop 外泄；
  - 运行时故障（load/store fault、对齐等）执行侧发现，随 µop 的
    `fault_slot` 与 macro 身份传播；提交逻辑必须等 macro 完整（`last`）
    且任一 piece 有故障 ⇒ 整个 macro 的所有架构效应不提交，按 **min
    fault_slot** 报最早故障（SPEC §13.7）；
  - 中断只在 bundle 边界（macro 提交边界）采样；发射契约不产生
    bundle 内中断点；Pass 4 以 macro first/last 判定边界；
  - 部分已发射未提交 bundle 在更老故障/重定向时按 C8 整体丢弃并从
    重定向点重取（返回点按 §13.7 二分，§6.11/§8）。
- **C10 DBQ 容量/顺序**：见 §5.1；严格 FIFO，不重排；允许实现更大
  容量；超 64 展开不接收。
- **C11 展开位置自由度**：D4 的 canonical→logical µop 展开（含裂化/
  fence piece）可发生在 (a) D3→DBQ 写入前（DBQ 存展开后 µop）或
  (b) DBQ→egress 之间，但必须满足：任何 µop 不得早于所属 bundle 全部
  合法性判定发射（C1）；展开后顺序固定（C3）；egress 每拍 ≤4 µop；
  不得造成死锁/非顺序；**发射第一条 µop 前必须已确定该 bundle 展开
  总 N 与 piece 序列**（因 first/last/group_seq 需完整一致；D4 映射
  确定性可静态计算）。推荐 DBQ 存 canonical DBR，egress 侧带小展开
  窗口（或预展开到有界 µop 暂存）；由 D4 按 §5.6 时序选择。
- **C12 与 legacy IR 构建对齐**：shadow/parallel/switch 集成中 NWISA
  egress packet valid/stall/flush/clock-enable 与 legacy 4-slot IR 边界
  信号严格同拍对齐；默认 RV64 构建不实例化（ifdef 剔除）且 netlist
  不变；构建矩阵 default/shadow/parallel/switch 见 §9/§10。
- **C13 可观测性**：为断言/覆盖器暴露（Verilator 不得 DCE；经 monitor/
  debug 端口导出，UISA §10 先例）：每 bundle DBR 发射起止、issued µop
  数、first/last/group_seq 单调性、DBQ occupancy、跨边界 packet 计数、
  flush 清零计数、非法占位计数、每 bundle macro_t 逐槽相等违例计数、
  N>64/group_seq 越界计数。
- **C14 时序解耦**：D3 的 X byte 前缀和/8:1 byte mux ~7 级 + 全局 DLC
  与 egress 4-slot 路径解耦（DBQ 位于两者之间）；允许 D3 流水化/多拍
  （吞吐 ≥1 bundle/拍流水化，匹配取指 128b/拍），允许未来 µop cache；
  **不改编码/语义**；D3 交付需给时序/面积评估与流水方案（R3）。

### 5.4 跨 bundle 打包与 `macro_ref` packet 作用域（C4 展开）

- 打包器状态：`cur_bundle`（DBQ 头 DBR 的展开游标/总 N/next group_seq/
  macro_t）+ 可选 `next_bundle`（DBQ 次头，仅当本拍可尾+头跨界时使用）。
  每拍从槽 0 起按 program order 填充，最多 4 slot；可跨 1 个 bundle
  边界（单 packet 最多容纳 1 个切分点，即最多 2 个 bundle；更多小 bundle
  仍可在同一 packet 连续放入，slot 0..3 可含 3–4 个 1-op bundle，属
  “相邻 bundle 尾+头”的连续推广；任何情况下相邻、有序、非交错）。
- `macro_ref[3:0]` **仅 packet 作用域**：packet 内按出现顺序给 bundle
  分配索引 0,1,2,…（同 bundle 的所有槽用相同 `macro_ref`；单 bundle
  packet 固定 0；0..3 足够，4-bit 上限 15 远大于 packet 内最多 4 bundle）。
- **跨拍/全局 macro 身份不靠 `macro_ref`**：由 Pass 4 packer/Macro Table
  用 `macro_t` 逐位相等 + `first/last/group_seq` 连续性聚合（ADJ C4/C5；
  recon §5.2）。D4 必须产生一致的一致性；不得把 `macro_ref` 当全局 ID。
- straddle packet 中若 A 的 `last` 与 B 的 `first` 同包，A 槽必须在 B
  槽之前；`macro_ref` 在包内可为 0/1（举例）；`macro_t` 各自携带所属
  bundle 值（不同则正确反映不同 bundle；相同 pc 不可能相邻除非 pc 相同
  的重定向前后，仍按 DBR 实例）。

### 5.5 时序隔离与 egress 寄存（C14 展开，冻结要求）

- **要求**：从 BFI 输入/D3 解码组合链（~7 级 X 前缀和+byte mux+全局
  DLC 扫描）到 egress packet 输出之间必须有**DBQ 存储级/流水寄存边界**；
  **egress packet 输出必须由寄存器驱动**（packet 寄存器/输出寄存），不得
  存在从 `bf_data`/D3 解码组合输出直通到 egress 4-slot 多路选择/输出的
  组合路径（允许 egress 侧从寄存后的 expanded 窗口组合选槽，但输出
  再寄存）。**理由**：断开 R3 时序最差路径与 4-slot 宏复制/group_seq/
  stall 保持/flush 门控/跨界打包逻辑；使 flush 当拍 valid 门控与 packet
  稳定保持无组合长路径；支持 D3 多拍流水化而 egress 每拍仍可发射 ≤4
  µop；满足 Pass 3/4 时序收敛（ADJ C14/§2.1.4）。
- DBQ 双缓冲/流水隐藏 decode 延迟（最大 512b bundle 取指 4 拍；decode
  多拍可隐藏）；吞吐以流水化后 ≥1 bundle/拍为设计目标，egress ≤4 µop/
  拍（含展开可更多拍，≤64）。若单拍 X 译码时序不达，**只允许流水化或
  µop cache 缓解，不改编码**（R-5 冻结，ADJ §6.1）。

---

## 6. uISA v0.3 增量 diff 规格（文档级，待 U0 实现）

> 追溯：ADJ §5（Q16 对应）、ADJ §2.4.5、ADJ #4/#8/#12/#17；UISA
> `uisa_spec.py` 现状。原则：**全部加法**；RV64 既有低位/既有 FN/既有
> 字段语义不变；冻结 P2X 57-bit / P2BX 84-bit 视图**一个字节不改**。
> 本节是 U0 lane 的绑定规范；D0/D1/D4 的 golden/映射须与此一致。

### 6.1 改动总表（逐项、精确值）

| # | 项 | 现状 v0.2 | NWISA v0.3 增量 | 追溯 |
|---:|---|---|---|---|
| I | `logical_uop.attributes` | 12 bit | **16 bit**：低 12 不变；`[12]` PREDICATED、`[13]` BE、`[14]` SO、`[15]` reserved（must 0） | ADJ #8/§2.4.5 |
| II | `macro_t.inst_len` | 5 bit | **7 bit**（字节 8..64；0 为 DLC-01/未知特例）；MACRO_WIDTH 47→**49** | ADJ #4/§2.3.2 |
| III | `logical_uop.fault_slot` | 无 | 新增 **4 bit** 字段（每 µop；RV64 恒 0） | ADJ #12/§3.3 |
| IV | `logical_uop.imm` | 32 bit | **NWISA profile 配置 `IMM_W=64`**（RV64 profile 保持 32）；literal64 内联，不走 POOL 热路径 | ADJ #8/§2.4.5 |
| V | `RESULT_MODE` | 0..7 | 新增 **`MERGE64 = 8`**（`.d` 谓词化假守卫写旧目标/merge-preserve）与 **`MERGE_W32 = 9`**（`.w` 谓词化假守卫保留旧值 + 真守卫 W32 符号扩展）；非法组合断言见 §6.5 | ADJ #8/§2.4.5；round-2 **R2-S3** |
| VI | `INT_ALU` FN | 0x00..0x16 | 新增 **NOP=0x17、NOT=0x18、ADD_C=0x19、ADC=0x1A、SUB_C=0x1B、SBC=0x1C** | ADJ #17/§5；§6.8 |
| VII | `CMP_TEST` FN | 类保留无具体 FN | **CMP=0x60**（cond 走 `attributes[3:0]`，10 cond 编码见 §6.9） | ADJ #7/§5 |
| VIII | `PRED_OP` FN | 类保留（17） | **PAND=0xF0、POR=0xF1、PXOR=0xF2、PNOT=0xF3、PMOV=0xF4** | ADJ #7/§5 |
| IX | `SEL_CMOV` | CSEL=0x70 | 复用 `CSEL`；`pred_src`=pq（PREDICATED=0），真选 `src0`/假选 `src1` | ADJ §2.4.4/§5 |
| X | `LOAD`/`STORE_ADDR` | LD/LD_EXCL/LD_FP/LD_AMO、ST/ST_EXCL/ST_FP/ST_AMO | NWISA 复用；`ldx/stx` 用 `attributes[10]=INDEXED`（无缩放）；AMO/LR/SC 见 §7；`.be/.so` 属性位 [13]/[14]；`STORE_DATA`（op_class 10）保留无 FN，NWISA v1 不使用（双立即数 store 走物化+`STORE_ADDR/ST`） | ADJ §3.1/§3.6/§5；round-2 **R2-S4** |
| XI | `commit_kind` | NORMAL/GROUP/PROGRESS/SERIAL/ATOMIC/ASSIST/DELAYED_CF | NWISA 统一 **GROUP=1**（语义精化见 §6.9）；NORMAL/SERIAL 不用于 NWISA；ATOMIC/ASSIST 保留；序列化由 `serial_before/after` 位表达（round-2 **OQ-7** 确认） | ADJ #1/§2.2；OQ-7 |
| XII | `ATOMIC` op_class (11) | reserved | NWISA v1 **不使用**（保留未来单 µop） | ADJ §3.1/§5 |
| XIII | `BRANCH` FN | JMP/CALL/RET/JMPR/CALLR/BRCC | 复用 JMP/JMPR/CALL/RET（v1 无 call-reg 编码；CALLR 不用）；guard=`pred_src`+PREDICATED；direct offset `imm[31:0]` 字节；call `dst`=r31；无 BRCC（条件=谓词） | ADJ #13/§3.4/§5 |
| XIV | `BARRIER`/`SYSTEM` | FENCE/FENCE_I/...；ECALL/EBREAK/... | NWISA `fence→FENCE`、`ifence→FENCE_I`；`.so` 与 `.aq/.rl` 均不展开 decoder-side fence piece（属性 [4]/[5]/[14] 唯一载体）；`syscall→ECALL`、`ebreak→EBREAK`（decoder 期 exception=NONE/0，OQ-9） | ADJ #10/§3.2/§5；OQ-13；OQ-9 |
| XV | `isa_meta_ref` 侧表 | 无记录字段契约 | 冻结核心记录字段 + 512-bit 原始字节 sidecar（§6.11）；**`ref=0` 保留无效，有效 ref 1..255**；D4/宏形成时分配（先于首个 µop 发射），Pass4 唯一回收，表满反压；>255 在飞宏需升版扩宽 | ADJ #12/§3.3；round-2 **R2-S6** |
| XVI | `pred_src/pred_dst` 判别 | 统一条件操作数 | 冻结 ADJ §2.4.4 判别表（§7.3）；无需新判别字段 | ADJ #7/§2.4.4 |
| XVII | `COND` 码 | EQ/NE/LT/GE/LTU/GEU=0..5，AL=14,NV=15 | 保留 0..5；**LE=6、GT=7、LEU=8、GTU=9**；10..13 保留；14/15 不变 | ADJ §2.4.4/§5；`[D0-FREE]` 映射顺序 |
| XVIII | `TEMP_INT @n` | 逻辑 class/idx | 1:1 `@n` ↔ TEMP_INT idx n（0..15）；无转换表；`TEMP_INT` 仍严格只表示架构可见用户 `@n` | ADJ §2.4.1/§2.4.3 |
| XIX | `REG_CLASS` 新类 | INT0..FP1..TEMP_INT3..PRED7..EREG8；9..15 reserved | 新增 **`SCRATCH_INT = 9`**：纯微架构内部临时（无架构索引/无可见性/无 checkpoint/异常保存/无二进制编码对应）；bundle-local 唯一 idx（建议按定义顺序 0..N_scratch-1；最坏 13 AMO×2=26<64，6-bit idx 足够）；write-once；与 TEMP_INT 并置物理 temp 池；`src/dst` 可用、`pred_*` 永不用；**class 4-bit 既有字段，不增加宽度（NWISA logical uop 仍 202 bit）**；RV64 永不产生 | round-2 **R2-S1/S2** |
| XX | `STORE_DATA` FN | 无 FN | **不分配 FN**；NWISA v1 继续保留 reserved-no-FN（store 数据立即数通过 S1 物化 + 既有 `STORE_ADDR/ST` src2=SCRATCH 解决） | round-2 **R2-S4** |

### 6.2 `attributes[15:0]` 位语义（冻结）

| 位 | 名 | 含义/使用约束 | 追溯 |
|---:|---|---|---|
| [3:0] | COND | BRCC/SEL cond 编码（既有；NWISA 用于 CMP_TEST cond，§6.8） | UISA；ADJ §2.4.4 |
| [4] | AQ / CACHE_SHARE | NWISA: `.aq`（AMO/LR/SC 以及允许 aq 的 load/store）ordering 位；复制到该 op 展开所有 piece | ADJ #9/§3.1 |
| [5] | RL / CACHE_FLUSH | NWISA: `.rl`；复制所有 piece | ADJ #9/§3.1 |
| [6] | OFF_ZEXT | 既有（RV64 indexed ur）；NWISA 不使用（置 0） | UISA |
| [7] | UNSUPPORTED | 既有（RV64 pass1 FP/VEC 标记）；NWISA 不使用（置 0；除非 Pass6 未支持 `.so/.be` 执行门策略另行使用——decoder 不置） | UISA |
| [8] | CACHE_MMU | 既有 BARRIER；NWISA fence 不使用（置 0） | UISA |
| [9] | CSR_IMM | 既有 RV64；NWISA 不使用（置 0） | UISA |
| [10] | INDEXED | NWISA `ldx/stx` 无缩放索引访存标记（`LOAD/STORE_ADDR`；src0=base、src1=index、imm=0） | ADJ #16/§3.6 |
| [11] | COMP_SP | 既有 RV64；NWISA 置 0 | UISA |
| **[12]** | **PREDICATED** | 本 op 带 guard：`pred_src`=guard 谓词；假守卫不产生架构写/副作用；谓词化 ALU 用 `RESULT_MODE=MERGE64`（`.d`, B64）或 `MERGE_W32`（`.w`, B32）merge-preserve（§6.5/§7.13）；commit/trace 过滤按 PREDICATED+guard 结果（D5/Pass4）。仅白名单/分支（§7.3）置 1；guard=p0/无 guard 规范化为 0。 | ADJ #8/§2.4.5/§2.4.4；R2-S3 |
| **[13]** | **BE** | 该访存数据字节序为大端（仅普通 load/store 含 ldx/stx；atomic 禁，DLC-10/16）；取指恒 LE；decoder 只置属性，Pass6 LSU 执行。 | ADJ #10/§3.2 |
| **[14]** | **SO** | 强序访存属性（仅普通 load/store 含 ldx/stx；atomic 禁，DLC-16）；decoder 只置属性、**不追加 fence/barrier µop**；Pass6 LSU 执行。 | ADJ #10/§3.2 |
| **[15]** | RFU | v1 NWISA 必须 0；不用于 bundle-atomic（由 `commit_kind=GROUP` 承载）。 | ADJ #8/§2.4.5 |

### 6.3 `macro_t` 新布局（inst_len 7 bit，frozen）

字段顺序与宽度（LSB first；`macro_t` 为冷路径元数据；MACRO_WIDTH=49）：

| 字段 | 宽度 | 位（新） | 语义变化 |
|---|---:|---|---|
| `pc_off` | 15 | [14:0] | legacy IR_PC 镜像；NWISA 恒 0 不依赖（全宽 PC 走 pcfifo/Macro Table 旁路） |
| `inst_len` | **7** | **[21:15]** | 字节长度 8..64（64 需 7 bit）；0 = DLC-01/fetch header 未知特例；RV64 的 2/4 值语义不变 |
| `exception_class` | 6 | [27:22] | 不变（取值 `EXC_CLASS`）；illegal 权威 |
| `exception_valid` | 1 | [28] | 不变 |
| `serial_before` | 1 | [29] | 不变 |
| `serial_after` | 1 | [30] | 不变 |
| `privileged` | 1 | [31] | 不变 |
| `assist` | 1 | [32] | 不动；NWISA 合法 bundle 恒 0 |
| `restartable` | 1 | [33] | 不变 |
| `commit_kind` | 3 | [36:34] | NWISA GROUP（§6.10） |
| `control_flow_kind` | 4 | [40:37] | §8.3 |
| `isa_meta_ref` | 8 | [48:41] | §6.11 |

- 所有 inst_len 之后的字段相对 v0.2 偏移 +2（`inst_len` 原位扩宽）；
  生成器/偏移表/U0 必须同步更新；RV64 macro 行为（length 2/4）不变。

### 6.4 `logical_uop_t` 新布局（字段/宽度/偏移，frozen）

字段顺序保持 v0.2 顺序；`attributes` 原位扩为 16 bit；`fault_slot`
追加在末尾；`imm` 宽度按 profile：

**字段宽度（两 profile）**

| 字段 | 宽度 (RV64 default) | 宽度 (NWISA profile) |
|---|---:|---:|
| op_class | 5 | 5 |
| function_id | 8 | 8 |
| ext_func | 16 | 16 |
| src0/src1/src2（各 class4+idx6+vld1=11） | 33 | 33 |
| dst (11) | 11 | 11 |
| pred_src / pred_dst（各 11） | 22 | 22 |
| operand_size | 4 | 4 |
| result_mode | 4 | 4 |
| **imm** | **32** | **64** |
| imm_kind | 2 | 2 |
| pc_src | 1 | 1 |
| macro_ref | 4 | 4 |
| group_seq | 6 | 6 |
| first / last | 2 | 2 |
| **attributes** | **16** | **16** |
| **fault_slot** | **4** | **4** |
| **合计** | **170** | **202** |

**具体偏移（LSB-first；供 D0/D1 golden 与 U0 校验）**

- 公共前缀（两 profile 相同）：op_class [4:0]；function_id [12:5]；
  ext_func [28:13]；src0_class [32:29]、src0_idx [38:33]、src0_vld [39]；
  src1_class [43:40]、src1_idx [49:44]、src1_vld [50]；src2_class [54:51]、
  src2_idx [60:55]、src2_vld [61]；dst_class [65:62]、dst_idx [71:66]、
  dst_vld [72]；pred_src_class [76:73]、pred_src_idx [82:77]、
  pred_src_vld [83]；pred_dst_class [87:84]、pred_dst_idx [93:88]、
  pred_dst_vld [94]；operand_size [98:95]；result_mode [102:99]。
- **RV64 profile（170 bit）**：imm [134:103]；imm_kind [136:135]；
  pc_src [137]；macro_ref [141:138]；group_seq [147:142]；first [148]；
  last [149]；attributes [165:150]（低 12 位 [161:150] 位语义不变，
  [165:162] = PREDICATED/BE/SO/RFU）；fault_slot [169:166]。
- **NWISA profile（202 bit）**：imm [166:103]；imm_kind [168:167]；
  pc_src [169]；macro_ref [173:170]；group_seq [179:174]；first [180]；
  last [181]；attributes [197:182]；fault_slot [201:198]。
- `[D0-FREE]` 位以上精确偏移为 D0 指定（追加在末尾保持既有偏移不变）；
  U0 生成器以字段表和 `IMM_W` 参数计算/断言这些偏移。
- **宽度不变断言（round-2 R2-S1/S2）**：新增 `REG_CLASS=SCRATCH_INT(9)`
  与 `RESULT_MODE` 新值均利用既有 4-bit 字段编码空间，**不新增任何字段
  宽度**；NWISA logical uop 宽度仍为 **202 bit**（RV64 profile 仍 170 bit）；
  不新增 `imm2`/第二立即数字段（§7.1.2 以物化 piece 解决双立即数）。

### 6.5 `RESULT_MODE` 新增 `MERGE64=8` 与 `MERGE_W32=9`

- `RESULT_MODE` 枚举：既有 0=NONE,1=SEXT,2=ZEXT,3=W32,4=MERGE8,
  5=MERGE16,6=MERGE32,7=SAT；**新增 8=MERGE64、9=MERGE_W32**（10..15
  reserved）。`[D0-FREE]` 8/9 为连续占用空闲值；round-2 **R2-S3** 明确
  采用显式组合（不采用 MERGE64 按 operand_size 隐式复合）。
- 语义（谓词化 ALU 单 µop；假守卫写回**旧目标值** merge-preserve，真守卫
  写运算结果；rename 把旧目标作为隐含第三源或执行侧读旧值 merge，架构
  观察等价“不写回”；SPEC §12.1/§6 注 2）：
  - **`.d` 谓词化**：`operand_size=B64(3)` + `result_mode=MERGE64(8)`；
    真守卫写 64-bit 结果；假守卫保留旧 64-bit。
  - **`.w` 谓词化**：`operand_size=B32(2)` + `result_mode=MERGE_W32(9)`；
    真守卫写低 32 位结果并按 W32 符号扩展至 64；假守卫保留旧 64-bit。
  - **非法组合断言/golden 拒绝**：`MERGE64` 伴 `B32`、`MERGE_W32` 伴
    `B64` 均非法（D3/D4/D1/U0 断言/覆盖器）；只有 `B64+MERGE64` 与
    `B32+MERGE_W32` 合法。
- 仅用于谓词化白名单 ALU（§7.13）；`W32(3)` 仍用于非谓词化 `.w` 运算；
  `MERGE64`/`MERGE_W32` 不用于访存/atomic/sel。

### 6.6 `imm` 配置 `IMM_W=64`（NWISA profile）

- 生成器参数 `IMM_W`：RV64 default = 32（布局/行为与 v0.2 逐位一致）；
  NWISA profile = 64（`imm[63:0]`）。`imm_kind` 语义不变
  （NONE/INLINE/POOL）；NWISA 以 `INLINE` 为主，literal 32/64-bit 与
  SIMM 均在 decode 时 canonical 符号/零扩展进 `imm`（§7.1）；不走 POOL
  热路径。
- 分支偏移仅用 `imm[31:0]`（signed byte offset，低 32 位；高位可按
  sext32 复制）；NWISA profile 下 uop 宽度 202 bit（§6.4）。
- 冻结的 P2X 57-bit（`PIPE2_EXEC_FIELDS`）与 P2BX 84-bit
  （`PIPE2B_EXEC_FIELDS`）显式字段表**保持 imm 32 bit / attrs 12 bit**，
  不被 profile 参数化修改；NWISA 自己的消费者视图由 D4/Pass5 定义
  （§6.13 证明）。

### 6.7 新 `function_id` 分配（精确值，写入 `FN` 单一事实源）

| op_class | function | 数值 | 备注 |
|---|---|---:|---|
| INT_ALU | NOP | **0x17** | §ADJ #17；1 个无副作用 µop；src/dst invalid |
| INT_ALU | NOT | **0x18** | NWISA `not` 独立 FN（不再用 XOR all-ones；ADJ §5 建议） |
| INT_ALU | ADD_C | **0x19** | `add.c`：写 GPR + cout 单谓词 |
| INT_ALU | ADC | **0x1A** | `adc`：读 cin、写 cout |
| INT_ALU | SUB_C | **0x1B** | `sub.c` |
| INT_ALU | SBC | **0x1C** | `sbc` |
| CMP_TEST | CMP | **0x60** | `cmp.<cond>.<sz>`；cond 在 `attributes[3:0]`；pred_dst=偶 pair 基 |
| PRED_OP | PAND | **0xF0** | `pand pd,pa,pb` |
| PRED_OP | POR | **0xF1** | `por` |
| PRED_OP | PXOR | **0xF2** | `pxor` |
| PRED_OP | PNOT | **0xF3** | `pnot pd,pa` |
| PRED_OP | PMOV | **0xF4** | `pmov pd,pa` |
| SEL_CMOV | CSEL | 0x70（复用） | `sel.d`；真选 src0/假选 src1；pred_src=pq |
| LOAD | LD/LD_EXCL/LD_AMO | 0x90/0x91/0x93（复用） | ldx 复用 LD + INDEXED；LR=LD_EXCL；AMO load-half=LD_AMO |
| STORE_ADDR | ST/ST_EXCL/ST_AMO | 0xA0/0xA1/0xA3（复用） | stx 复用 ST + INDEXED；SC=ST_EXCL；AMO store-half=ST_AMO |
| BRANCH | JMP/JMPR/CALL/RET | 0xB1/0xB4/0xB2/0xB3（复用） | BRCC 0xB0 不用；CALLR 0xB5 不用（v1 无 call-reg） |
| BARRIER | FENCE/FENCE_I | 0xC0/0xC1（复用） | `.so` 不加 fence |
| SYSTEM | ECALL/EBREAK | 0xD0/0xD1（复用） | return point handled by Pass4/7 |

- 冲突校验（写入 `uisa_spec.py` 时断言）：INT_ALU 0x17..0x1C 当前空；
  CMP_TEST 0x60 类内唯一；PRED_OP 0xF0..0xF4 空且避开 0xFF
  ILLEGAL_OP；其余为既有复用。全部加法；RV64 golden 不产生这些新 FN。
- **`STORE_DATA`（op_class 10，round-2 R2-S4）**：**不分配任何
  function_id**；NWISA v0.3/v1 继续保留为 reserved-no-FN 且不使用。
  store 数据立即数/literal 通过 S1 物化（§7.1.2/§7.2：物化 `rt` 到
  SCRATCH，`STORE_ADDR/ST` 用 `src2=SCRATCH` + `imm=offset`）解决，无需
  拆 STORE_DATA piece；若未来分配需版本升级并另经 oracle。

### 6.8 `CMP` cond 编码（`attributes[3:0]`，10 cond）

| cond（NWISA spec） | 名 | 编码 | 说明 |
|---|---|---:|---|
| eq | EQ | 0 | 既有 |
| ne | NE | 1 | 既有 |
| lt | LT | 2 | signed，既有 |
| ge | GE | 3 | signed，既有 |
| ltu | LTU | 4 | unsigned，既有 |
| geu | GEU | 5 | unsigned，既有 |
| le | **LE** | **6** | 新增（保留码位） |
| gt | **GT** | **7** | 新增 |
| leu | **LEU** | **8** | 新增 |
| gtu | **GTU** | **9** | 新增 |
| — | 10..13 | — | 保留 |
| — | AL/NV | 14/15 | 既有 RV64；NWISA 不用 |

`[D0-FREE]` 6..9 的具体顺序（LE=6,GT=7,LEU=8,GTU=9）由 D0 钉死；
`cmp.<cond>.<sz>` 的 cond 未进 opcode 码点，而由 `attributes[3:0]` 携带
（CMP_TEST 单 FN 0x60；编码层 cond 差异由 decoder 从 O opcode 条目
`cond` 字段取并写入 attrs[3:0]）。`.w/.d` 用 operand_size B32/B64。

### 6.9 `commit_kind=GROUP` 语义精化

- 所有 NWISA bundle（含单 µop bundle、裂化/跨拍 continuation、非法/
  取指异常占位 macro）**统一 `commit_kind=GROUP` (1)**
  `[ADJ #1/§2.2]`。
- **GROUP 语义冻结**：该 macro 的全部 µop（bundle 内全部 logical µop，
  含展开 piece、跨拍 continuation）构成**一个原子架构提交/异常/中断
  边界**：任一 µop 故障 ⇒ 全体不提交（无部分架构效应）；中断只在 macro
  边界采样；所有 µop 共享同一 `macro_t`/first-last/group_seq 身份。
- `COMMIT_NORMAL` 不用于 NWISA；`COMMIT_ATOMIC`/`COMMIT_ASSIST` 保留
  （不用于 NWISA 合法 bundle；辅助/未来）；`COMMIT_PROGRESS/DELAYED_CF`
  不用。
- **序列化/`COMMIT_SERIAL` 与 serial 位** `[D0-FREE]`：ADJ 同时说出
  “统一 GROUP”与“COMMIT_SERIAL 仅在需要时用于 fence/ifence/syscall/
  ebreak”。D0 冻结：**NWISA commit_kind 始终 GROUP**（保持原子边界），
  序列化意图通过 `macro_t.serial_before/serial_after` 位表达；D4 默认
  策略：若 bundle 含合法 `fence/ifence/syscall/ebreak`，置
  `serial_before=1`、`serial_after=1`，否则 0；Pass4 按此位放宽/加强
  提交顺序。**round-2 OQ-7 已确认**（`COMMIT_SERIAL`/`NORMAL` 不用于
  NWISA；`.so` 不生成 fence；不改变 GROUP 原子性）。

### 6.10 `fault_slot[3:0]` 字段（每 logical µop，冻结）

- **字段**：每 logical µop 新增 `fault_slot[3:0]`（§6.4 布局）；RV64
  profile 恒 0（既有 RV64 golden 输出不变）。
- **编号规则**（ADJ #12/§3.3；SPEC §13.7）：program order = payload
  slot-word 序（O 槽升序 → D 槽按槽序、每槽 H0=bits[31:16] →
  H1=bits[15:0]）；sentinel/literal/X 不计；D real 半各占一序号；real op
  在 bundle 内**紧凑编号 0..real_op_count-1（≤12）**。
- **展开继承**：一个 canonical op 展开的所有 piece（AMO 4 piece、双立即数
  物化 piece、store 物化+ST、carry 单 piece；无 decoder-side fence piece）
  **继承同一 `fault_slot`**；nop 占序（无副作用但仍占 fault_slot/
  group_seq）；非法/取指占位 = 0。
- **多故障仲裁**：同 bundle 多故障报 **min fault_slot**（最早 program
  order；SPEC §13.7）；同 slot 内多异常（如 store 拆分两半）由 D5/Pass7
  定确定性优先级（推荐先发生 cause，如先对齐后访问）。
- **验证**：D1 golden 期望每 op fault_slot；D3/D4 断言 fault_slot 序列
  0..real_op_count-1 无跳号、所有 piece 相同、占位=0；Pass4 按 min 仲裁
  （§9.6）。

### 6.11 `isa_meta_ref[7:0]` 与旁表记录（冻结字段格式）

- **索引（round-2 R2-S6 修正/关闭）**：`macro_t.isa_meta_ref[7:0]` =
  每 macro 的冷旁表索引；**`ref=0` 保留为无效/无表项（兼容 RV64
  `isa_meta_ref=0` 既有约定）**；**有效 ref 值域 1..255**；8-bit 可编址
  256 项（含无效 0）；深度 ≥ Pass 4 Macro ROB 项数（ADJ §3.3 + R2-S6），
  未用高位 0/保留。
- **分配/释放所有权与反压（R2-S6）**：**D4/宏形成时**向 Pass 4 宏生命
  周期管理器请求/分配 ref，并在**该 bundle 首个 µop 发射之前**写核心
  记录（+sidecar）；**Pass 4 为唯一回收方**（commit/retire/flush 释放）；
  分配失败/表满时**反压**（停发，不得重用未释放 ref）；8-bit ref 上限
  255 → 同时在飞宏 ≤255（Macro ROB 32–48 余量充足）；若需 >255 个在飞
  宏必须 uISA 版本升版扩宽 `isa_meta_ref`。Pass 4 实现具体 allocator/
  release 与表（字段级+接口已冻结）。
- **核心记录（必选字段）**（位打包序 `[D0-FREE]`，字段+宽度冻结）：

| 字段 | 宽度 | 语义 |
|---|---:|---|
| `bundle_pc` | 64 | 全宽 bundle 起始 PC（v1 PC_W=40 低 40 位有效，高 24 位零/规范扩展；64-bit 终局直接可容） |
| `bundle_len` | 7 | 字节长度 8..64；DLC-01/fetch-unknown=0 |
| `fmt` | 6 | 原始 fmt 字段 |
| `fault_slot` | 4 | 提交异常/陷阱时的 fault slot（无异常时 0）；用于 mtval/返回点 |
| `exception_class` | 6 | `EXC_CLASS` 值（与 macro_t 一致；trap/fault 类） |
| `exception_valid` | 1 | 与 macro_t 一致 |
| `dlc_rule` | 5 | 0=无；1..23 = DLC id（可选 debug，建议始终填；trap/illegal mtval 用） |
| `cf_kind` | 4 | bundle 的 `control_flow_kind`（CF 汇总/返回点元数据） |
| `trap_present` | 1 | bundle 含 `syscall/ebreak`（返回点二分用） |
| `privileged` | 1 | 特权操作汇总（若 D5/Pass7 需要） |

- `[D0-FREE]` 可另有实现附加 summary 位，但上述字段必须可得；核心记录
  合计 64+7+6+4+6+1+5+4+1+1 = 99 bit（外加可选位）。
- **原始字节 sidecar（≤64B bundle，推荐/可配置 Assist RAM）**：
  - 字段：`raw_bytes[511:0]` = bundle 原始字节（§2.2 字节序；有效长度
    = 核心记录 `bundle_len`；无效字节（≥len）必须为 0，写一次于
    decode）；可配置为可选表项（ADJ §3.3/§6.6）。
  - 用途：illegal mtval/原始位/debug/反汇编；冷路径，不进入
    decode/rename 关键路径；写一次、commit/trap 冷读。
  - 表深 ≥ Macro ROB 项数；有效 ref 1..255、ref=0 无表项；若在飞宏需
    >255 则升版扩宽（R2-S6）；`[D0-FREE]` sidecar 与核心记录可同表或
    分表（推荐分表冷 SRAM），但 ref 语义统一（同一 macro 记录+sidecar
    使用同一 ref）。
- **`mtval` 类语义**由 Pass 7 按架构映射填充；D0 只冻结“原始位/PC/槽/
  类”的可得性与布局（ADJ §3.3）。
- **生命周期**：D4/宏形成时（首个 µop 发射前）向 Pass4 申请 ref 并写
  核心记录（+sidecar）；发射/提交期间 macro_t 复制该 ref；trap/commit/
  异常冷路径读；**Pass4 是唯一回收方**（commit/retire/flush 释放）；
  表满/分配失败必须反压/停发，不得重用未释放 ref（机制由 Pass4 实现；
  字段/接口于 R2-S6 冻结）。

### 6.12 `pred_src/pred_dst` 字段语义（跨引用 ADJ §2.4.4）

- 判别以 `op_class + function_id` 为主，仅 guard 用
  `attributes[PREDICATED]` 显式位（无新字段；见 §7.3）。字段保留
  class=PRED、idx 6-bit（低 5 有效）、vld 位。
- 规范规则（§7.3/§7.3 表）：guard 用 `pred_src`+PREDICATED=1；`sel` pq 用
  `pred_src` 且 PREDICATED=0（pq=p0 保留 vld=1）；carry cin 用
  `pred_src`（PREDICATED=0，p0 保留 vld=1）；carry cout 用 `pred_dst`
  （p1..p31）；cmp pair 目标用 `pred_dst`（偶基 p2..p30）；PRED_OP 目标
  用 `pred_dst`（p1..p31），源走 `src0/src1` class=PRED。
- 无参数默认：`pred_src`/`pred_dst` invalid（vld=0）。

### 6.13 与冻结 RV64 布局的 nil-interaction 证明（逐项）

| 增量 | 冻结 RV64 消费者视图/黄金是否受影响 | 证明/约束 |
|---|---|---|
| attributes 12→16 | P2X 57 / P2BX 84 字段表显式 `attributes` 12 bit，**不随逻辑布局扩张**；RV64 golden 只产生低 12 位；新增 [15:12] 恒 0（或不在视图） | `PIPE2_EXEC_FIELDS`/`PIPE2B_EXEC_FIELDS` 字段表不改（uisa_spec.py:291-318）；低位偏移在逻辑布局中不变（[150..161] 原位），新增位在 [162..165]；视图按 12-bit 切片不读新增位 |
| fault_slot 新增 | P2X/P2BX 不含该字段；RV64 golden 恒 0；既有逻辑字段偏移不变（追加末尾 [166..169]） | 视图字段表不改；RV64 逻辑 uop 宽度虽增（shadow）但语义/视图字节不变；默认构建验证见 §6.14 |
| inst_len 5→7 | 冻结 IR/P2X/P2BX 不含 macro_t；macro_t 仅 shadow packer/monitor 使用；RV64 length 2/4 值语义不变且仍可编码 | `MACRO_WIDTH` 仅影响 packer/monitor shadow；默认 RV64 路径不实例化；值域加法 |
| imm 32→64（profile） | RV64 profile `IMM_W=32`：逻辑宽度/偏移与 v0.2 完全一致；P2X 57/P2BX 84 固定 imm32 | profile 参数默认 32，不在 RV64 构建启用 64；视图字段表不改；NWISA profile 独立宽度 |
| MERGE64=8 / MERGE_W32=9 | RV64 golden 不产生 8/9；枚举加法 | 仅新值；既有 result_mode 值不变；10..15 仍保留 |
| 新 FN（NOP/NOT/carry/CMP/PRED_OP） | RV64 golden/adapter 不产生这些值/类组合；RV64 原有 FN 值不变；新增值在空闲码位 | 断言 FN 无冲突（§6.7）；RV64 视图 op_class/fn 位宽不变 |
| COND 6..9 | 既有 0..5/14/15 值不变；RV64 不使用 6..9（原保留） | 枚举加法 |
| commit_kind GROUP 语义 | RV64 既有 commit_kind 值/用法不变；GROUP 枚举既有；语义精化仅 NWISA 解释 | 不改变任何 RV64 golden/映射 |
| isa_meta_ref 记录/侧表 | RV64 既有 `isa_meta_ref=0` 约定不变（pass1 `isa_meta_ref=0`）；记录布局仅在 NWISA/未来系统实现消费 | 字段本身既有（8-bit）；ref=0 保留无效与 RV64 兼容；新增记录格式只约束 NWISA 写表；不改 RV64 |
| REG_CLASS=SCRATCH_INT(9) | RV64 golden/adapter 永不产生 class=9；P2X/P2BX 布局不含 class 字段宽度变化（class 4-bit 既有）；RV64 golden 不产生 | 仅新枚举值（9..15 原 reserved）；逻辑 uop 宽度不变（202/170）；RV64 视图字段宽度不变 |
| STORE_DATA 保留无 FN | RV64 既有 STORE_DATA 无 FN 现状不变；NWISA v1 不使用 | 无新 FN 分配；不改变既有映射/视图 |
| pred_src/pred_dst 判别表 | RV64 恒 invalid（UISA §1.2）；判别表仅 NWISA | 无字段新增；既有语义不变 |
| ATOMIC op_class | RV64 既有用法（ATOMIC 仅 raw role=0 B9）不变；NWISA 不使用 | 不新增加载依赖 |

**净证明**：上述每项或为（a）未出现在 P2X/P2BX/冻结 IR 字段表中的字段，
（b）仅扩展空闲枚举值/新增 MSB 字段/追加字段保持既有偏移不变，
（c）profile（IMM_W）默认对 RV64 关闭、NWISA 独立布局；因此 RV64
冻结视图（P2X 57 / P2BX 84 / 既有 golden 输出）逐字节无关。

### 6.14 实现/重生成/验证要求（U0 lane，绑定）

U0 只能在 **2d-A release `uisa_spec.py` 之后**启动（避免写冲突）；必须：

1. 修改 `core/generator/uisa_spec.py`：`LUOP_FIELDS`（`IMM_W` profile
   参数化、attributes 16、fault_slot 4）、`MACRO_FIELDS`（inst_len 7）、
   `FN`（§6.7；不新增 STORE_DATA FN）、`COND`（§6.8）、
   `RESULT_MODE`（MERGE64=8、**MERGE_W32=9**）、
   `ATTR_BITS`（新增位名）、`REG_CLASS`（**新增 SCRATCH_INT=9**，
   `TEMP_INT` 语义不变）、注释说明 NWISA profile。
2. 重生成 `core/generated/uisa_defs.v`（`core/generator/uisa_gen.py`）
   与任何 Python 偏移派生模块；生成器支持 `--check` 字节一致。
3. 断言：RV64 profile 的 162→170 变更仅由 attributes 扩宽+fault_slot
   追加产生、既有字段位偏移不变、P2X/P2BX 字段表与宽度不变；
   NWISA profile 偏移与 §6.4 表一致；**新增 SCRATCH_INT=9 与
   MERGE_W32=9 不改宽度**；`MERGE64` 仅伴 B64、`MERGE_W32` 仅伴 B32
   断言（§6.5）。
4. 回归：`ci/baseline`、`ci/floor`、Pass 1/2 shadow 回归、RV64 Lane A
   全量零 mismatch（默认 RV64 构建 netlist/行为逐位不变；若任何默认
   构建消费者因 LUOP/MACRO 宽度变化改变 netlist，必须 profile-gate 或
   改由 shadow-only 承载，禁止破坏 §1.2 一票否决项）。
5. 产出门禁证据（§9.6 格式）与报告 `core/rtl/P2D-UISA030-REPORT.md`；
   不修改冻结 golden/catalog/decoder.py；不改语义/编码。
6. D1/D4 的 golden/映射模型在 U0 落地后以其为单一事实源重跑；U0 前
   D4 可先按本文 §6 数值建 Python 映射 golden，但最终 RTL 证据必须对应
   post-U0 生成的 `uisa_defs`。

---

## 7. NWISA → µISA 映射规范（D4 绑定输入）

> 追溯：ADJ §2.2、§2.4.1/§2.4.4、§3.1/§3.2/§3.6/§3.7、ADJ #1/#3/#5/#6/
> #7/#8/#9/#10/#11/#12/#13/#16/#17、ADJ §5、**round-2 ADJ §8**；SPEC
> §6/§12/§13/§16.4；UISA §1/§2/§8。本节为 D4 提供“逐 op 查表 + 机械
> 转写”的规则。原 `[STOP-Sn]` 均已由 round-2 裁决关闭并回写为下述确定
> 规则（§12 关闭索引）；不存在开放阻断项。

### 7.1 公共操作数/属性 lowering 规则

1. **寄存器类别映射**（1:1，无转换表）：
   - NWISA GPR `rN` → `REG_CLASS=INT`，idx=N(6-bit)，vld=1；
     **dst.r==0 ⇒ `dst.vld=0`**（写 r0 丢弃但操作/异常/内存效应保留）；
     源 r0 保留 `vld=1, idx=0`（UISA §8、ADJ §2.4.1）。
   - `@n` → `REG_CLASS=TEMP_INT`，idx=n（0..15），vld=1；
     `TEMP_INT` 严格只表示架构可见用户 `@n`，不用于 decoder 内部临时。
   - **`SCRATCH_INT`（round-2 R2-S1/S2；class=9）**：decoder 内部
     物化/中间结果临时。`{class=SCRATCH_INT, idx=k, vld=1}`；**无架构
     索引/无架构可见性/不参与异常或上下文保存/无 checkpoint/无二进制
     编码对应**；bundle-local 唯一 idx k（建议按定义顺序 0..N_scratch-1；
     最坏 13 AMO × 2 = 26 <64，6-bit idx 足够），跨 bundle 可复用；
     write-once；与 `TEMP_INT` 并置物理 temp 池（Pass5 维护当前 bundle
     `SCRATCH idx → phys temp tag` 映射，写时分配、bundle 内读、
     commit/flush 整批释放）；`src/dst` 可用，**`pred_*` 永不使用
     SCRATCH**；RV64 永不产生。
   - PRED `pN` → `REG_CLASS=PRED`，idx=N（6-bit，低 5 位），vld=1。
   - 非法占位/未用：class=INT/PRED idx=0 vld=0。
2. **立即数 canonical 化与双立即数物化（S1 回写）**（decode 时完成；
   exec 不再做格式提取；canonical 值规则沿用 §7.1）：
   - A6 SIMM signed6 → sign-extend 至 64-bit 值；`imm` 写该 64-bit 值
     （NWISA profile），`imm_kind=INLINE`。
   - D 半 SIMM unsigned3（0..7）→ zero-extend 至 64-bit 值；同样
     `imm_kind=INLINE`。
   - LITREF width=0 → 32-bit 字符号扩展至 64-bit 值（SPEC §16.3(c)）；
     `imm_kind=INLINE`。
   - LITREF width=1 → 完整 64-bit 值（DLC-05 必须解全；低字偶槽/高字
     奇槽）；`imm_kind=INLINE`。
   - **单 `imm[63:0]` 承载语义**（不新增 `imm2`；D3 仍把全部操作数解出
     到 COR，变化只在 D4 映射）：按每 op 的“可立即数源位置”（冻结
     schema 的 SIMM/LITREF 位置，按 program/spec 操作数序）：
     1. **0 个立即数源**：`imm=0`, `imm_kind=NONE`。
     2. **1 个立即数源**：该 canonical 64-bit 值入 `imm`
        （`imm_kind=INLINE`）；该源位置的寄存器引用字段 `vld=0`
        （class=INT/idx0 保守占位）。`imm` 对应 `src0/src1` 中唯一
        `vld=0` 的可立即数源位置。
     3. **2 个立即数源**：**操作数序在前**的源值留在 `imm`
        （`imm_kind=INLINE`）；**后者**物化进新的 `SCRATCH_INT k`，
        **紧邻消费者 piece 之前**生成 1 个物化 piece：
        - `INT_ALU/ADD(0x00)`；`dst={SCRATCH_INT,k,vld=1}`；
          `src0={INT,r0,vld=1}`（读常量 0）；`src1 invalid`；
          `src2 invalid`；`imm=`后者 canonical 64-bit 值，
          `imm_kind=INLINE`；`operand_size=B64`；`result_mode=NONE`；
          `PREDICATED=0`；`attributes=0`；guard invalid/pred invalid；
          `pc_src=0`；`fault_slot`=父 op；`macro_t` 复制；`group_seq`
          在父 op 之前；`first/last` 按整 bundle 边界（仅当它是 bundle
          首/末 µop 时置位）。结果 `0 + imm = imm`（全 64 位精确）。
        - 消费者 piece：后者源位置改用 `{SCRATCH_INT,k,vld=1}`；前者
          立即数入 `imm`；`imm_kind=INLINE`；其余字段按原映射表。
     操作数序“前者/后者”定义：
       - 双寄存器源类（ALU/shift/mul/div/cmp/sel/carry）：`ra`=`src0`
         为前者，`rb`=`src1` 为后者（`sel` 真选 src0/假选 src1 不变；
         `cmp` 有/无符号与左右序不变；carry `ra/rb` 同）。
       - D-half：`B`=`src0` 为前者，`C`=`src1` 为后者（两者均 SIMM 时
         零扩展）。
       - `st`（base_imm）：`imm` 恒为 memory offset（offset 恒立即量）；
         若 `rt` 为立即数/literal → 物化 `rt` 到 `SCRATCH`，`ST`
         `src2=SCRATCH`；若 `rt` 为 GPR/TEMP → `src2=rt`（不物化）。
       - `stx`（base_idx）：`imm` 约定恒 `0/NONE`（无 offset）；若 `rt`
         为立即数/literal → 物化 `rt` 到 `SCRATCH`，`ST`(INDEXED)
         `src2=SCRATCH`、`imm=0/NONE`；否则 `src2=rt`。
       - 单立即数源操作（`not`、`ld` offset、直接 `jmp/call`、D `not`）
         沿用单 imm 规则，不物化。
   - **执行侧判别不引入新字段**：双源 op 在 `imm_kind=INLINE` 时，`imm`
     对应 `src0/src1` 中唯一 `vld=0` 的可立即数源位置（物化后保证至多
     1 个）；base_imm 内存 op 约定 `imm`=offset；indexed 内存 op
     `imm=NONE`；单源 op 按 FN/arity。D4 断言双立即数未物化状态不得
     进入执行（illegal/占位除外）。
3. **尺寸与结果模式**：
   - `.d` 非谓词化运算：`operand_size=B64(3)`，`result_mode=NONE(0)`。
   - `.w` 非谓词化运算：`operand_size=B32(2)`，`result_mode=W32(3)`
     （低 32 位参与、结果符号扩展至 64；SPEC §16.3(d)）。
   - 访存宽度（load/store/LR/SC/AMO）：`.b/.bu→B8(0)`、`.h/.hu→B16(1)`、
     `.w/.wu→B32(2)`、`.d→B64(3)`。
   - load 结果扩展：有符号（无 u）`result_mode=SEXT(1)`；无符号/`u`
     变体 `result_mode=ZEXT(2)`；`ld.d` `NONE(0)`；`lr.w` 按 `.w` 通则
     `W32(3)`、`lr.d` `NONE(0)`。
   - AMO：4 piece 均 `operand_size=B32/B64`；`.w` 时 load-old/ALU-new
     `result_mode=W32`（符号扩展入 scratch），`.d` `NONE`；
     store-new `operand_size` 访问宽度、`result_mode=NONE`；
     MOV rd=old 为 `B64+NONE`（§7.7）。SC 成功标志 `result_mode=NONE`。
   - 谓词化 ALU 的结果模式见 §7.1.5/§7.13（`.d`: B64+MERGE64；
     `.w`: B32+MERGE_W32）。
4. **modifier 属性传播**：
   - `.be` → `attributes[13]=BE`；`.so` → `attributes[14]=SO`；不可用于
     atomic（DLC-10/16 已拒）。
   - `.aq` → `attributes[4]=AQ`；`.rl` → `attributes[5]=RL`；
     **复制到该 op 展开的所有 piece**（AMO 4 piece、物化 piece、
     LR/SC；以及普通 load/store 带 aq/rl 时该单 µop）。
   - **OQ-13（round-2 否决 shared fence）**：`.aq/.rl` **只由
     `attributes[4]/[5]` 承载**；D4 对 `.aq/.rl` **一律不生成
     decoder-side fence/barrier piece（fence 计数 = 0）**；Pass6
     LSU/commit 必须按属性实现每 op 排序（含 bundle 内：acquire 先于
     其后访存、release 后于其前访存）；`.so` 也不生成 fence。显式
     `fence/ifence` 操作本身仍映射 `BARRIER/FENCE(FENCE_I)` 1 piece
     不变（§7.11）。
5. **guard lowering**（仅白名单 ALU 与 jmp/call；SPEC §12.1）：
   - 操作码为 guard presence variant（`range=guard_variant`）：
     - guard 谓词 = aux `guard_predicate[4:0]`；
     - 若 `guard_pred == 0`（p0，恒真）→ canonical：
       `attributes[PREDICATED]=0`、`pred_src.vld=0`（等价无 guard）；
     - 否则 `attributes[PREDICATED]=1`、`pred_src={class=PRED,idx=guard_pred,vld=1}`。
   - 非 guard 变体/不可 guard 操作：`attributes[PREDICATED]=0`、
     `pred_src` invalid（vld=0）。
   - 谓词化 ALU 语义：单 µop；真守卫写运算结果；假守卫 merge-preserve；
     **`.d`：`operand_size=B64` + `result_mode=MERGE64(8)`；`.w`：
     `operand_size=B32` + `result_mode=MERGE_W32(9)`**（§6.5；非法组合
     断言）；执行侧 trace/commit 过滤按 PREDICATED+guard（D5/Pass4）。
   - **syscall/ebreak（round-2 OQ-9 确认）**：decoder 期仍按普通 SYSTEM
     op 映射，不置 decoder exception（`macro_t.exception_class/valid =
     NONE/0`）；返回点元数据经 `isa_meta.trap_present=1` /
     `control_flow_kind=TRAP`（若 bundle 无 CF）提供。
6. **其他属性**：NWISA 不使用 attrs [6][7][8][9][11]（置 0）；`[15]`
   必须 0；`INDEXED=attributes[10]` 仅 ldx/stx 置位；无 BUNDLE_ATOMIC
   属性（GROUP 由 commit_kind 承载）。
7. **macro_t 组装（D4）**：每 bundle 一份；`pc_off=0`；`inst_len=DBR.len`
   （0 特例）；`exception_class/valid` 取自 DBR（illegal/fetch）或
   NONE/0（含 syscall/ebreak）；`commit_kind=GROUP`（§6.9）；`serial_*`
   按 §6.9 默认策略（OQ-7 确认）；`control_flow_kind`（§8.3）；
   `privileged/assist=0`；`restartable=0`；`isa_meta_ref`：有效域
   1..255（0 保留无效），**在 macro 形成时（bundle 首个 µop 发射前）**
   向 Pass4 申请/分配并写核心记录+sidecar（§6.11/R2-S6）。
8. **each piece 身份**：所有 piece（含物化 piece、AMO 4 piece）继承
   同一 `fault_slot`、同一 macro_t 复制（§5.3）、`group_seq` 在展开后
   统一连续编号 0..N-1（§5.3 C5）；**无 decoder-side fence piece**。
9. **program order/piece order**：canonical op 升序（fault_slot 升序）；
   每 op piece 按本节固定升序（物化 piece 紧邻其消费者之前；AMO
   load-old→ALU-new→store-new→MOV rd=old）；不得按执行单元重排
   （SPEC §9.2）。

### 7.2 逐操作类映射表（frozen；D4 查表转写）

> 表中 `dst/src0/src1/src2` 为 logical uop 字段；`pred_src/pred_dst` 按
> §7.3；`imm` 按 §7.1 规则；`pieces=1` 表示单 logical µop（双立即数时
> 额外 +1 物化 piece）；未提字段 invalid/0。`D-half` 操作（add/sub/and/or/xor/not/sll/srl/sra）
> 复用对应行语义（D 源为 GPR r0–7 或 SIMM unsigned0–7；size 来自 D
> flags bit2；见 §7.14）。

| NWISA 操作（冻结 op 集） | op_class / function_id | 操作数映射（dst/src/aux） | operand_size / result_mode | pieces | 备注/追溯 |
|---|---|---|---:|---:|---|
| `add/sub/and/or/xor` | INT_ALU / ADD/SUB/AND/OR/XOR | dst=rd；src0=ra；src1=rb；单立即数源入 imm；**双立即数：ra(前者)入 imm、rb(后者)物化到 SCRATCH 并 `src1=SCRATCH`（前置 ADD piece）** | B32/B64；.w→W32/.d→NONE | 1；双立即数 2（物化+op） | guard 白名单；ADJ §2.4.4/§5；R2-S1 |
| `not` | INT_ALU / **NOT(0x18)** | dst=rd；src0=ra；src1 invalid | 同上 | 1 | ADJ §5；新 FN |
| `sll/srl/sra` | INT_SHIFT / LSL/LSR/ASR | dst=rd；src0=ra；src1=rb；单立即数源入 imm；双立即数按 §7.1.2 物化后者（ra 入 imm/ rb→SCRATCH） | 同上 | 1；双立即数 2 | 移位量低6/5 由 exec 复刻（SPEC §16.2-4/§16.3(b)）；R2-S1 |
| `mul` | INT_MUL / MUL | dst=rd；src0=ra；src1=rb；双立即数按 §7.1.2 物化 | B32/B64；.w→W32/.d→NONE | 1；双立即数 2 | .w=32×32 低32 符号扩展；R2-S1 |
| `mulh/mulhu/mulhsu` | INT_MUL / MULH/MULHU/MULHSU | dst=rd；src0=ra；src1=rb；双立即数按 §7.1.2 物化 | B64；NONE | 1；双立即数 2 | .d only；R2-S1 |
| `div/divu/rem/remu` | INT_DIV / DIV/DIVU/REM/REMU | dst=rd；src0=ra；src1=rb；双立即数按 §7.1.2 物化 | B32/B64；.w→W32/.d→NONE | 1；双立即数 2 | 除零/溢出规则 exec（SPEC §16.2-3）；R2-S1 |
| `add.c` | INT_ALU / **ADD_C(0x19)** | dst=rd；pred_dst=cout aux(5b,PRED vld=1)；src0=ra；src1=rb（双立即数按 §7.1.2 物化后者）；pred_src invalid；PREDICATED=0 | B64；NONE | 1；双立即数 2 | cout p1..p31（DLC-09）；ADJ §12.2/§2.4.4；R2-S1 |
| `adc` | INT_ALU / **ADC(0x1A)** | dst=rd；pred_dst=cout；pred_src=cin aux(PRED vld=1，p0 合法)；src0=ra；src1=rb（双立即数按 §7.1.2 物化后者）；PREDICATED=0 | B64；NONE | 1；双立即数 2 | cin 读 p0 合法 +1；ADJ §2.4.4/§12.2；R2-S1 |
| `sub.c` | INT_ALU / **SUB_C(0x1B)** | 同 add.c（cout；双立即数物化同） | B64；NONE | 1；双立即数 2 | R2-S1 |
| `sbc` | INT_ALU / **SBC(0x1C)** | 同 adc（cout+cin；双立即数物化同） | B64；NONE | 1；双立即数 2 | R2-S1 |
| `pand/por/pxor` | **PRED_OP** / **PAND(0xF0)/POR(0xF1)/PXOR(0xF2)** | pred_dst=pd（PRED idx p1..p31, vld=1）；src0=pa（class PRED idx,vld=1）；src1=pb（class PRED）；dst invalid；pred_src invalid | B8/NONE（无尺寸） | 1 | 源走 src0/src1 class=PRED（ADJ §2.4.4）；p0 写由 DLC-08 拒 |
| `pnot/pmov` | PRED_OP / **PNOT(0xF3)/PMOV(0xF4)** | pred_dst=pd；src0=pa（PRED）；src1 invalid；dst invalid | B8/NONE | 1 | 单源 |
| `cmp.<cond>.<sz>` | **CMP_TEST / CMP(0x60)** | pred_dst=pd（PRED idx 偶基 p2..p30, vld=1）；src0=ra；src1=rb；**双立即数：ra 入 imm、rb 物化到 SCRATCH 并 src1=SCRATCH（前置 ADD piece，左右序不变）**；dst invalid；pred_src invalid；**attributes[3:0]=cond 编码（§6.8）** | B32/B64；NONE | 1；双立即数 2 | pair 写原子 pd/pd+1（ADJ §2.4.4/§12.1；DLC-07）；R2-S1 |
| `sel.d` | SEL_CMOV / CSEL(0x70) | dst=rd；pred_src=pq aux（PRED vld=1，PREDICATED=0；pq=p0 保留 vld=1）；src0=ra（真选）；src1=rb（假选）；**双立即数：ra 入 imm、rb 物化到 SCRATCH 并 src1=SCRATCH（前置 ADD piece；真/假源序不变）**；pred_dst invalid | B64；NONE | 1；双立即数 2 | 真/假源序冻结（ADJ §2.4.4/§5）；R2-S1 |
| `ld`（base_imm） | LOAD / LD(0x90) | dst=rd（r0→vld=0）；src0=base GPR；src1 invalid；offset→imm（SIMM/LITREF 解析 signed 值）；attributes(be/so/aq/rl) | B8/B16/B32/B64；SEXT/ZEXT/NONE | 1 | base/index 仅 GPR（R-14）；OFFSET 范围 DLC-20 |
| `ldx`（base_idx） | LOAD / LD(0x90) | dst=rd；src0=base GPR；src1=index GPR；imm=0 imm_kind=NONE；**attributes[10]=INDEXED**；ext_func[1:0]=0（无缩放） | 同上 | 1 | ADJ §3.6/§16；D4 校验 C910 indexed 动态偏移无缩放（不等价→Pass6） |
| `st`（base_imm） | STORE_ADDR / ST(0xA0) | dst invalid；src0=base GPR；src1 invalid；`imm`=offset（恒 SIMM/LITREF，INLINE）；rt 为 GPR/TEMP→`src2=rt`；**rt 为立即数/literal→物化 rt 到 SCRATCH（前置 ADD piece），`src2=SCRATCH`**；attributes(be/so/aq/rl) | 访问宽度；NONE | 1；rt 立即数时 2 | store data in src2（既有载体，GOLDEN/ADAPTER-PORTS）；R2-S1/S4；DLC-19 |
| `stx`（base_idx） | STORE_ADDR / ST(0xA0) | dst invalid；src0=base GPR；src1=index GPR；`imm=0/NONE`；rt 为 GPR/TEMP→`src2=rt`；**rt 为立即数/literal→物化 rt 到 SCRATCH（前置 ADD piece），`src2=SCRATCH`**；**attributes[10]=INDEXED**；ext_func[1:0]=0 | 同上 | 1；rt 立即数时 2 | 无缩放；R2-S1 |
| `lr.<sz>` | LOAD / LD_EXCL(0x91) | dst=rd；src0=base GPR；imm=0 imm_kind=NONE；attributes aq/rl（无 be/so） | B32/B64；.w→W32/.d→NONE | 1 | base_only；对齐异常运行时；ADJ §3.1 |
| `sc.<sz>` | STORE_ADDR / ST_EXCL(0xA1) | dst=rd（成功 0/1 标志；r0→vld=0）；src0=base GPR；src1 invalid；src2=rt（GPR/TEMP）；imm=0 imm_kind=NONE；attrs aq/rl | B32/B64；NONE | 1 | **dst_preg 物理 tag 侧信道保留**（§7.8）；CRIT-4；LSU 对齐 |
| `amo<swap/add/and/or/xor/min/max/minu/maxu>.<sz>` | **4 piece**：LOAD/LD_AMO(0x93) + INT_ALU/<SWAP|ADD|AND|OR|XOR|MIN|MAX|MINU|MAXU> + STORE_ADDR/ST_AMO(0xA3) + INT_ALU/MOV(0x07) | 见 §7.7 4-piece 表 | 见 §7.7；.w→W32 | **4（无 decoder fence）** | R2-S2（S1/S2 关闭） |
| `jmp <imm>` | BRANCH / JMP(0xB1) | dst invalid；src0/1/2 invalid；imm=sext(offset32 字节偏移)；pc_src=1；guard 按 §7.3 | 无操作数；B8/NONE；imm_kind=INLINE | 1 | 直接偏移基准 bundle 起始 PC（§8） |
| `jmp ra`（间接） | BRANCH / JMPR(0xB4) | dst invalid；src0=ra（GPR/TEMP，class INT/TEMP_INT vld=1）；imm_kind=NONE；pc_src=1；guard | B8/NONE | 1 | 全 64-bit 目标（§8） |
| `call <imm>` | BRANCH / CALL(0xB2) | dst=INT r31 vld=1（链接写 r31）；src0/1/2 invalid；imm=sext(offset32)；pc_src=1；guard | B8/NONE；imm_kind INLINE | 1 | 链接值=bundle_pc+bundle_len 由 BJU/Pass3 生成（§8）；guard 假不写 |
| `ret` | BRANCH / RET(0xB3) | src0=INT r31 vld=1（显式化隐式读 r31，依赖追踪）；dst invalid；imm_kind=NONE；pc_src=1；无 guard | B8/NONE | 1 | 语义=jmp r31；CF_KIND=RET；SPEC §16.1-5/Q13 |
| `syscall` | SYSTEM / ECALL(0xD0) | 无操作数（全 invalid） | B8/NONE | 1 | 返回点=下一 bundle 入口（Pass4/7）；DLC-21 每 bundle ≤1 trap |
| `ebreak` | SYSTEM / EBREAK(0xD1) | 无操作数 | B8/NONE | 1 | 同上 |
| `fence` | BARRIER / FENCE(0xC0) | 无操作数；imm=0 imm_kind=NONE | B8/NONE | 1 | RWMO；serial 位策略 §6.9；`.so` 不生成 |
| `ifence` | BARRIER / FENCE_I(0xC1) | 无操作数 | B8/NONE | 1 | 语义同 fence.i |
| `nop` | INT_ALU / **NOP(0x17)** | dst/src0/1/2/pred_src/dst invalid；imm=0 imm_kind=NONE | B8/NONE | 1 | ADJ #17；占 fault_slot/group_seq；`[D0-FREE]` B8/NONE 默认 |
| D-half funcs | 同 O 对应行（INT_ALU/INT_SHIFT FN） | dst=A(GPR r0–7)；src1=B（GPR 或 SIMM unsigned0–7）；src2=C（GPR 或 SIMM；not 时仅一个源） | .w/.d 由 D flags bit2 | 1 | §7.14；imm 为 unsigned zero-ext（§7.1） |

- `neg`/`mov`/`li` 为汇编伪操作（无独立 opcode；`neg→sub`、`mov→or`、
  `li≡or.d rd,r0,lit`），decoder 不会看到对应 opcode（ENC §6/R-12）；
  工具链语义由已编码 op 表达。`li64` 极值经 LITREF width=1 64-bit
  literal 进入 `imm` 全 64 位（§7.9）。

### 7.3 `pred_src/pred_dst` 语义判别表（冻结，ADJ §2.4.4）

| 操作类/场景 | `pred_src` | `pred_dst` | 判别依据 / `attributes[PREDICATED]` |
|---|---|---|---|
| 白名单 ALU（add/sub/and/or/xor/not/sll/srl/sra；伪 neg/mov）带 guard | guard 谓词（PRED vld=1） | 无（vld=0） | guard opcode 变体 → PREDICATED=1；guard p0/无 guard → PREDICATED=0、pred_src.vld=0 |
| `(pq) jmp/call` | guard 谓词（PRED vld=1） | 无 | 同上；guard 假 = 不发生控制流、call 不写 r31 |
| `sel.d` | pq（PRED vld=1，p0 保留 vld=1） | 无 | `op_class=SEL_CMOV`、`FN=CSEL`，**PREDICATED=0**；真选 src0、假选 src1 |
| `cmp` | 无 | pair 基 pd（PRED，偶 p2..p30） | `op_class=CMP_TEST`、`FN=CMP`；cond 在 `attributes[3:0]`；pair 原子写隐含（无判别位） |
| `add.c/sub.c` | 无 | cout 单谓词（PRED，p1..p31） | `INT_ALU` FN ADD_C/SUB_C；PREDICATED=0 |
| `adc/sbc` | cin 谓词（PRED vld=1，p0 合法） | cout 单谓词（PRED，p1..p31） | `INT_ALU` FN ADC/SBC；carry 非白名单不可 guard，PREDICATED=0；cin 与 guard 由 FN 判别 |
| `pand/por/pxor` | 无（源走 src0/src1 class=PRED） | 目标谓词（PRED，p1..p31） | `op_class=PRED_OP`、FN PAND/POR/PXOR；PREDICATED=0 |
| `pnot/pmov` | 无（源走 src0 class=PRED） | 目标谓词（PRED，p1..p31） | `PRED_OP`、FN PNOT/PMOV；PREDICATED=0 |
| 其余（load/store/atomic/div/mul/system/barrier/nop/ret 等） | invalid | invalid | 默认 PREDICATED=0；mem/atomic 一律不可 guard（SPEC §12.1 白名单） |

- 结论：**不新增判别字段**；`op_class+function_id` 为主判别，guard
  唯一需要 `attributes[PREDICATED]` 显式位（ADJ §2.4.4）。
- 规范：`pred_src.class=PRED` 仅当上述场景；`pred_dst.class=PRED` 仅当
  cmp/carry/PRED_OP 写目标；其余 invalid（class 0/idx0/vld0）。

### 7.4 cmp pair 写（frozen）

- 单 µop `CMP_TEST/CMP(0x60)`；`pred_dst` = PRED idx **偶数基 pd**
  （合法 p2..p30，DLC-07 硬件已拒 p0/奇数）；`pd+1` 为互补结果，**pair
  写原子**（对异常/提交是一次写；SPEC §12.1/§16.4 M-3）。双立即数
  源按 §7.1.2 物化后者（ra 入 imm、rb→SCRATCH；左右序不变，展开 2
  piece）；单立即数源按单 imm 规则（源 `vld=0`）。
- `dst` invalid（不写 GPR）；`pred_src` invalid；`src0=ra`、`src1=rb`
  按 §7.1 操作数规则（可即时数/单立即数）；`attributes[3:0]=cond` 编码
  （§6.8）；`operand_size=B32/B64`；`result_mode=NONE`；`PREDICATED=0`；
  `imm` 按单源规则。
- `.w` 比较：两源低 32 位按 cond 有/无符号解释（SPEC §16.4 M-3）；
  decoder 只传操作数/尺寸/cond，执行侧截断判定；立即数源先按 §7.1
  canonical 扩展再截断。
- Pass5 需读取/重命名 pair 原子语义；D0 只冻结逻辑字段与 pair 约定。

### 7.5 carry 操作（frozen）

- `add.c/sub.c/adc/sbc` 64-bit only；`operand_size=B64`；
  `result_mode=NONE`；1 个 logical µop。
- `dst=rd`（GPR/TEMP，r0→vld=0 但 carry 计算仍执行）；`pred_dst=cout`
  （PRED idx p1..p31，vld=1 — aux `carry_cout`）；`pred_src=cin`（PRED
  vld=1，p0 合法 — 仅 adc/sbc；aux `carry_cin`）；`src0=ra`、`src1=rb`；
  单立即数源入 `imm`；`PREDICATED=0`（carry 不在 guard 白名单，DLC/
  编码层无 guard 变体）；`attributes[3:0]` 不使用。
- 语义（SPEC §12.2）：add.c=`rd=(ra+rb) mod 2^64`, cout=(ra+rb≥2^64)；
  sub.c=`rd=(ra-rb) mod`, cout=borrow(`ra<u rb`)；
  adc `t=ra+rb+cin`, `rd=t mod`, cout=(t≥2^64)；
  sbc `t=ra-rb-cin`（模 2^65 意义），cout=`ra<u rb+cin`（等价
  `(ra<u rb) || (ra==rb && cin==1)`）。执行侧实现由 Pass5；decoder
  只产出字段。
- cout 写 p0/越界由 DLC-09 硬件拒绝；cin=p0 合法保留 `pred_src.vld=1`；
  `src0/src1` 若为立即数按 §7.1.2（单立即数入 imm；双立即数：ra 入
  imm、rb 物化到 SCRATCH + 前置 ADD piece，展开 2 piece；cout/cin 字段
  不变）。

### 7.6 `ldx/stx` 映射（frozen）

- `ldx.<sz>[u]` → `LOAD / LD(0x90)`；`stx.<sz>` →
  `STORE_ADDR / ST(0xA0)`；**`attributes[10]=INDEXED`**；`src0=base`
  （架构 GPR，R-14 仅 GPR）、`src1=index`（架构 GPR）、`imm=0`、
  `imm_kind=NONE`；`ext_func[1:0]=0`（**无缩放**；不启用 T-Head shift
  缩放）；`operand_size` 按访问宽度；load `result_mode` SEXT/ZEXT/NONE；
  store `result_mode=NONE`；modifier（be/so/aq/rl）走属性位；store 数据
  `src2=rt`（GPR/TEMP）；`dst` 对 load 为 rd/对 store invalid。
- **stx 数据立即数（R2-S1/S4）**：`stx` 的 `rt` 为 SIMM/LITREF 时，
  `imm` 约定恒 `0/NONE`（无 offset），`rt` 经 §7.1.2 物化到 SCRATCH
  （前置 ADD piece），`ST`(INDEXED) `src2=SCRATCH`；`rt` 为 GPR/TEMP 时
  `src2=rt`（1 piece）。
- `[ADJ §3.6]` D4 必须核对既有 C910 `inst_ldr/inst_str` 动态偏移语义是否
  等价于“无缩放”（若不等价登记 Pass 6 LSU 需求，不直接套 T-Head
  scaling）。Pass 6 负责实际 LSU 索引地址生成。

### 7.7 AMO 4-piece 展开与 `.aq/.rl` 属性策略（frozen，round-2 R2-S2/OQ-13）

**每一条 AMO 操作（`amo<op>.<sz> rd, rt, [ra]`）统一 4 piece 固定升序**
（load-old → ALU-new → store-new → MOV rd=old）：

| 顺序 | piece | op_class / FN | 字段映射（冻结） | 属性/尺寸 |
|---:|---|---|---|---|
| 1 | load-old | `LOAD / LD_AMO(0x93)` | `dst={SCRATCH_INT,k_old,vld=1}`；`src0=ra`（INT GPR）；`src1/src2 invalid`；`imm=0/NONE`；`fault_slot=parent`；`pc_src=0` | `operand_size=B32/B64`；`.w→result_mode=W32`、`.d→NONE`；`attributes[4/5]`=aq/rl |
| 2 | ALU-new | `INT_ALU / <SWAP|ADD|AND|OR|XOR|MIN|MAX|MINU|MAXU>`（既有 FN） | `dst={SCRATCH_INT,k_new,vld=1}`；`src0={SCRATCH_INT,k_old,vld=1}`；`src1=rt`（原 GPR/TEMP user，KINDS_DATA 恒 reg/temp）；`src2 invalid`；`imm=NONE`；`fault_slot=parent` | `B32/B64`；`.w→W32`、`.d→NONE`；aq/rl 复制 |
| 3 | store-new | `STORE_ADDR / ST_AMO(0xA3)` | `dst invalid`；`src0=ra`（INT GPR）；`src1 invalid`；`src2={SCRATCH_INT,k_new,vld=1}`；`imm=0/NONE`；`fault_slot=parent` | `operand_size` 按访问宽度；`result_mode=NONE`；aq/rl 复制 |
| 4 | rd=old | `INT_ALU / MOV(0x07)` | `dst=rd`（GPR/TEMP；rd=r0 ⇒ `dst.vld=0`，仍发此 piece 保持 4-piece 统一）；`src0={SCRATCH_INT,k_old,vld=1}`；`src1/src2 invalid`；`imm=NONE`；`fault_slot=parent` | `B64/NONE`；aq/rl 复制 |

- **FN 映射**（9 AMO op → 既有 INT_ALU FN，ADJ §3.1/§5）：
  `swap→SWAP(0x14)、add→ADD(0x00)、and→AND(0x04)、or→OR(0x05)、
  xor→XOR(0x06)、min→MIN(0x0B)、max→MAX(0x09)、minu→MINU(0x0C)、
  maxu→MAXU(0x0A)`。
- **顺序与别名安全（R2-S2）**：piece1/2/3/4 顺序固定；**MOV copy 必须在
  store-new 之后**——`rd==ra` 或 `rd==rt` 别名时 base/data 读取均先于
  rd 写回；piece1 只写内部 old（SCRATCH，不写架构寄存），piece4 才写
  rd；`rd==r0` 时结果丢弃（`dst.vld=0`）但内存更新照常；`rt` 与
  `ra`/`rd` 别名全部天然正确。
- **`.w` 语义**：piece1 old 经 `B32+W32` 符号扩展入 `k_old`；piece2 按
  `B32+W32` 算 32 位新值并符号扩展入 `k_new`；piece3 `operand_size=B32`
  写低 32；piece4 `B64/NONE` 把符号扩展后的 64-bit old 复制给 rd。
- **`swap`**：ALU piece 语义 `new=rt`（既有 SWAP FN 语义）；`k_old` 仍供
  piece4 rd=old 使用。
- **`.aq/.rl` 属性（round-2 OQ-13）**：`attributes[4]=AQ` /
  `attributes[5]=RL` 是**唯一载体**，复制到全部 4 piece；**D4 对
  `.aq/.rl` 一律不生成任何 decoder-side fence/barrier piece（fence 计数
  = 0）**；Pass6 LSU/commit 必须按属性实现每 op 排序（含 bundle 内：
  acquire 需该操作先于其后访存、release 需先前访存先于该操作）；bundle
  原子提交与内存序正交。**已删除**首/尾 shared fence 机制（round-2
  §8.4 OQ-13 否决其语义不足）。
- **显式 fence/ifence 不变**：`fence→BARRIER/FENCE(0xC0)`、
  `ifence→BARRIER/FENCE_I(0xC1)` 各 1 piece（§7.11）；不因 `.aq/.rl`
  增删。
- **禁止**：不新增 ATOMIC op_class 依赖（保留未来）；不启用
  `.be/.so`（DLC-10/16）；AMO 非对齐 = 对齐异常（运行时 Pass6）；SC
  仍是单 piece `ST_EXCL`（§7.8 不改）。

### 7.8 LR/SC 映射与 SC `dst_preg` 侧信道保留

- **LR**：`LOAD/LD_EXCL(0x91)`（单 µop）；`dst=rd`；`src0=base GPR`；
  `imm=0 imm_kind=NONE`；`operand_size=B32/B64`、`.w→W32/.d→NONE`；
  `attributes[4/5]`=aq/rl；`base_only`；对齐由 LSU/Pass6 判定。
- **SC**：`STORE_ADDR/ST_EXCL(0xA1)`（单 µop）；`dst=rd`（写回成功标志
  0/1；r0→`vld=0`）；`src0=base GPR`；`src1` invalid；`src2=rt`
  （GPR/TEMP，KINDS_DATA 不允许立即数/literal）；`imm=0 imm_kind=NONE`；
  `operand_size=B32/B64`、`result_mode=NONE`；`attributes[4/5]`=aq/rl；
  对齐由 LSU/Pass6 判定。
- **SC `dst_preg` 物理 tag 侧信道**（`INTEGRATION4-CONTRACT.md` §8，
  E15 终裁）：C910 SC 的成功写回经 `dst_preg` 物理 tag 侧信道（legacy
  `icc/inst_mode/fence_mode` 三字段被 `atomic` 门控语义 dead，但 7-bit
  tag 位型透传并在 `wmb_entry` 重拼用于 SC 写回）。**decoder 不产
  `dst_preg`**（rename 产物）；D4 集成/switch mux 必须保留 legacy
  物理 tag 通路：SC 情形不得替换 `icc/inst_mode/fence_mode` 三路
  legacy 派生值，排除谓词必须由 legacy 域派生
  （`legacy_atomic && legacy_inst_type==2'b01`，§8b），且
  `ST_EXCL` logical `dst` 正常分配物理 preg。纳入 D4 集成验证专项：
  SC 成功/失败两 token 写回正确、switch mux SC 三字段保持 legacy、
  mutation 测试（§9/§10）。

### 7.9 `li`/`li64` literal 流与双立即数物化（frozen）

- `li` 永不编码（ENC §6/R-12）；`li ≡ or.d rd,r0,lit`，decoder 从不会
  看到 `li` opcode；golden/编解码不存在 li 码点。
- 立即数/literal canonical 化与单 `imm` 承载按 **§7.1.2**（round-2
  R2-S1）：0 源→imm=0/NONE；1 源→该 canonical 64-bit 值入 imm（INLINE，
  该源寄存器引用 `vld=0`）；2 源→操作数序在前者入 imm，后者物化进
  `SCRATCH_INT k`（紧邻消费者前的 `INT_ALU/ADD` piece，字段精确见
  §7.1.2），消费者用 `{SCRATCH_INT,k,vld=1}` 引用后者。
  - 32-bit literal（LITREF width=0）符号扩展至 64 进 `imm`；
  - 64-bit literal（LITREF width=1，非规范也接受 DLC-05）全 64 位进
    `imm`；NWISA 配置 `IMM_W=64`（§6.6），不走 POOL 热路径；两个 64-bit
    literal 同时出现时按 §7.1.2 物化后者（`nL≤4` 合法；不改编码）。
  - D 半 SIMM unsigned 3-bit 零扩展进 `imm`（双 D 立即数 B/C：B 入 imm、
    C 物化到 SCRATCH，§7.14）。
  - `st`/`stx`：`st` 的 `imm` 恒为 offset，`rt` 为立即数/literal 时物化
    `rt` 到 SCRATCH（`src2=SCRATCH`）；`stx` 无 offset（`imm=0/NONE`），
    `rt` 为立即数/literal 时同样物化（§7.2/§7.6）。
- 分支目标 literal 仅 width=0（DLC-23）；`imm[63:0]` 低 32 位为 signed
  byte offset（高位按 sext32 复制；执行用低 32）；单源，不物化。
- 执行侧判别不引入新字段：`imm_kind=INLINE` 时 `imm` 对应 `vld=0` 的
  唯一可立即数源位置（物化后保证至多 1 个）；base_imm 内存 op `imm`=
  offset；indexed 内存 op `imm=NONE`；D4 断言未物化双立即数不进入执行。
- **STORE_DATA**：不分配 FN、不使用（round-2 R2-S4）；store 数据立即数
  走上述物化 + 既有 `STORE_ADDR/ST`。

### 7.10 branch / call / ret（frozen 映射；语义见 §8）

- `jmp <imm>`：`BRANCH/JMP(0xB1)`；操作数由解析后的 signed32 字节偏移
  填入 `imm`（低 32 位即偏移；`imm_kind=INLINE`）；`pc_src=1`；`dst`
  invalid；`src0/1/2` invalid；无 guard 时 `PREDICATED=0`/`pred_src.vld=0`；
  有 guard 时 `PREDICATED=1`+`pred_src`=guard（p0 规范化，§7.1.5）。
- `jmp <reg|@n>`（间接）：`BRANCH/JMPR(0xB4)`；`src0`=目标（GPR→INT
  或 @n→TEMP_INT，vld=1）；`imm_kind=NONE`；`pc_src=1`；`dst` invalid；
  guard 同；全 64-bit 目标交由 BJU 检查（§8）。
- `call <imm>`：`BRANCH/CALL(0xB2)`；`dst=INT r31 vld=1`（架构链接写）；
  `imm`=signed32 字节偏移；`pc_src=1`；`src0/1/2` invalid；guard 同
  （guard 假=不发生控制流、不写 r31，执行语义门控）。链接值 =
  `bundle_pc + bundle_len`（下一 bundle 入口）由 BJU/Pass3 按 macro PC+
  len 生成，**不是** decoder literal（§8.2）。
- `ret`：`BRANCH/RET(0xB3)`；显式 `src0=INT r31 vld=1`（把隐式读 r31
  显式化供 rename 依赖追踪，UISA §8）；`dst`/src1/src2 invalid；
  `imm_kind=NONE`；`pc_src=1`；无 guard（SPEC ret 无 guard 变体）；
  `control_flow_kind=RET`（§8.3）。语义=jmp r31。
- `macro_t.control_flow_kind` 由 D4 从 bundle 的 CF op 推导（§8.3）；
  每 bundle ≤1 CF 且末 group 由 DLC-21 硬件已拒违例。
- `call` 的目标若为 `@n`/reg 的非规范编码不存在于 v1（nwisa_spec call
  target 仅 LABEL/IMM）；CALLR 不使用。

### 7.11 syscall / trap 与 fence/ifence（frozen）

- `syscall` → `SYSTEM/ECALL(0xD0)`；`ebreak` → `SYSTEM/EBREAK(0xD1)`；
  无操作数（src/dst/pred invalid，imm=0/NONE，B8/NONE，attrs=0，
  PREDICATED=0）；1 µop。**decoder 不把它们编码为 decoder-time
  exception**：`macro_t.exception_class/exception_valid` 保持 NONE/0
  （**round-2 OQ-9 确认**；除非同 bundle 另有格式 ILLEGAL/取指异常——
  那时整 bundle 占位，见 §4.5）；运行时同步陷入由执行/Pass7 按 SYSTEM
  op 触发（返回点=下一 bundle 入口；若 CF 生效=分支目标；SPEC §13.7；
  `isa_meta.trap_present=1`/`control_flow_kind=TRAP` 提供返回点元数据）。
  Pass4 不得把 decoder `exception_valid` 与 trap 混淆。DLC-21 保证
  ≤1 trap/bundle 且 CF+trap 合法。
- `fence` → `BARRIER/FENCE(0xC0)`；`ifence` → `BARRIER/FENCE_I(0xC1)`；
  无操作数，1 µop；`.so` 是逐访存属性、**不生成**额外 fence/barrier
  µop；`.aq/.rl` 亦不生成任何 decoder-side fence piece（OQ-13；由
  attributes[4]/[5] 承载、Pass6 按属性逐 op 排序）。`macro_t.serial_before/after` 默认策略见 §6.9（含 fence/ifence/
  syscall/ebreak 的 bundle 置 1/1；否则 0）`[D0-FREE]`；Pass6/Pass4
  消费排序/提交语义。
- `nop` → `INT_ALU/NOP(0x17)`；1 µop、无副作用、占 fault_slot/
  group_seq；默认 `operand_size=B8(0)`, `result_mode=NONE(0)`,
  `imm=0/NONE`, src/dst/pred invalid（round-2 OQ-12 确认）；§7.2。

### 7.12 `sel`（frozen）

- `sel.d rd, pq, ra, rb` → `SEL_CMOV/CSEL(0x70)`；`dst=rd`（GPR/TEMP；
  r0→vld=0）；`pred_src={PRED,idx=pq,vld=1}`，**`PREDICATED=0`**（pq=p0
  仍保留 vld=1）；`src0=ra`（**真选源**）、`src1=rb`（**假选源**）；
  `pred_dst` invalid；`operand_size=B64`、`result_mode=NONE`；无 guard
  （sel 不可 guard，SPEC §12.1）；无立即数时 imm=0/NONE；单立即数源按
  §7.1.2（源 vld=0）；**双立即数：ra(真源)入 imm、rb(假源)物化到
  SCRATCH 并 src1=SCRATCH（前置 ADD piece）**。1 µop（双立即数 2）。
- 真/假源序由 D0 冻结（ADJ §2.4.4/§5）：`pq` 真 → `rd=ra(src0)`；
  假 → `rd=rb(src1)`。

### 7.13 谓词化执行属性标记（frozen）

- 白名单 = 整数 ALU `add/sub/and/or/xor/not/sll/srl/sra` + `mov` 伪
  （展开为 or 的 guard 变体）；`sel` 自身非谓词化；访存/atomic 排除；
  控制流守卫是独立机制（`jmp/call` guard，不属谓词化写回）；伪
  `neg` 继承 sub guard 变体（SPEC §12.1）。
- 谓词化 ALU 单 µop 字段：`attributes[PREDICATED]=1`；
  `pred_src`=guard（p0→规范化无 guard）；`dst`=架构目标；
  **真守卫写运算结果；假守卫 merge-preserve 写旧目标值**：
  - **`.d`**：`operand_size=B64(3)` + `result_mode=MERGE64(8)`
    （真守卫写 64-bit 结果；假守卫保留旧 64-bit）；
  - **`.w`**：`operand_size=B32(2)` + `result_mode=MERGE_W32(9)`
    （真守卫写低 32 位结果并按 W32 符号扩展至 64；假守卫保留旧 64-bit）；
  - **非法组合断言/golden 拒绝**：`MERGE64+B32`、`MERGE_W32+B64`；
    仅 `B64+MERGE64` 与 `B32+MERGE_W32` 合法（round-2 R2-S3）。
  - 旧目标作为隐含第三源/执行 merge；rename/执行可读旧值实现 merge，
    架构观察等价“不写回”。
- `PREDICATED` 还用于 `jmp/call` guard（不涉及写回 merge，只有控制流
  门控）；无 guard 的操作该位必须 0。
- commit/trace 过滤规则（D5/Pass4 规范）：假守卫不产生架构写/副作用
  （trace/commit 过滤按 `PREDICATED`+guard 结果）；但静态依赖合法性
  仍按目标计为架构写（SPEC §3.2(c1)）。

### 7.14 D-half 操作映射（frozen）

- D-half 操作解码为与 O 等价语义（`add/sub/and/or/xor/not/sll/srl/sra`），
  `form=1` COR，`fault_slot` 按 H0→H1 顺序；D4 映射到对应
  `INT_ALU` FN（add/sub/and/or/xor/not；`not` 用新 NOT 0x18）或
  `INT_SHIFT` FN（sll/srl/sra）；`operand_size=B32/B64` 由 D flags bit2
  （0=.w /1=.d）；`.w`→`result_mode=W32`、`.d`→NONE；`dst`=GPR r0–7
  （r0→vld=0）；`src0`=B（GPR r0–7→INT；或 D SIMM unsigned0–7→立即数入
  imm，零扩展至 64，INLINE）；`src1`=C（同理；not 时无 C）；`src2`
  invalid；guard 无→PREDICATED=0。
- **D 双立即数（round-2 R2-S1）**：B=`src0` 为前者、C=`src1` 为后者；
  两者均 SIMM（或任一立即数）时，前者 B 值入 `imm`，后者 C 物化进
  `SCRATCH_INT k`（紧邻消费者前的 `INT_ALU/ADD` piece，§7.1.2），消费者
  `src1={SCRATCH_INT,k,vld=1}`；单立即数源按单 imm 规则（源 vld=0）；
  无立即数 `imm=0/NONE`。展开 1 piece（双立即数 2 piece）。
- D 立即数语义为**无符号**0..7（ENC §5/§4，与 A6 signed 不同），已在
  §7.1 写明；执行侧按 operand_size 处理。

### 7.15 多 piece 操作与最坏展开 ≤64 证明（裁决 #1 门；round-2 R2-S1/S2/OQ-13）

**哪些操作展开多 piece**：
- **AMO**：固定 **4 piece**（load-old + ALU-new + store-new + MOV rd=old），
  见 §7.7；
- **双立即数物化**：ALU/shift/mul/div/cmp/sel/carry/D 双立即数源时额外
  +1 个前置 `INT_ALU/ADD` 物化 piece（§7.1.2）；`st/stx` 的 `rt` 为
  立即数/literal 时额外 +1 物化 piece；消费者仍为 1 piece；
- **store**：`st/stx` 在 `rt` 为 GPR/TEMP 时 1 piece（`STORE_ADDR/ST`，
  data 在 src2）；`rt` 为立即数/literal 时 2 piece（物化+ST）；无
  STORE_DATA 拆 piece（STORE_DATA 保留无 FN，R2-S4）；
- **fence piece**：**无** decoder-side aq/rl fence piece（OQ-13；`.aq/
  .rl` 只走 attributes[4]/[5]）；显式 `fence/ifence` 操作自身固定 1
  piece；
- **非对齐访存拆分**：属执行侧动态微架构拆分（SPEC §16.2-2/B-4），
  **不产生 decoder logical µop**；同一 `fault_slot`/bundle 原子语义由
  LSU/Pass6 保证（不占 decoder 展开预算）；
- **其余**（ALU 单立即数/shift/mul/div/cmp/pred logic/sel/carry/nop/
  load/ldx/lr/sc/branch/system/barrier/D-half）：1 piece。

**最坏展开上界（冻结证明，ADJ §2.2 + round-2 §8.2.3/§8.2.4）**：

- 设每 canonical op 最大 decoder logical piece 数 `p_max`：
  - AMO = **4**（load-old + ALU-new + store-new + MOV rd=old）；
  - 双立即数 ALU/shift/mul/div/cmp/sel/carry/D = ≤2（1 物化 + 1 消费）；
  - `st/stx` = ≤2（rt 立即数；1 物化 + 1 ST）；
  - 其余 = 1；
  - => **`p_max = 4`**（由 AMO 4-piece 决定）。
- bundle 最多 13 个 canonical op（CAPACITY `max_ops_per_bundle=13`）。
- **无 decoder-side fence piece**（fence 项 = 0；OQ-13 已删除 shared
  首尾 fence 机制）。
- **N_max = 13 × 4 = 52 ≤ 64**；`group_seq` 6-bit（0..63）余量 12。
- 特例：占位 macro N=1（非法/取指异常）；单 µop bundle N=1。
- **门**：D4 必须产出逐 op 展开矩阵（canonical mnemonic × piece 数 ×
  piece 形状，含物化 piece 行与 AMO 4-piece 字段/顺序证明）与 bundle
  组合最坏表；断言 `N ≤ 64` 且 `group_seq ∈ [0,N-1]`；DBQ/C10 对 N>64
  拒收并报 D4 契约错误。当前最坏 52，余量 12。
- 若未来映射演进使某 op/piece 超过上述（导致 N>64），须回 D0 修订
  （group_seq 7 bit/上限 128，或重新界定展开），**不得静默溢出 6-bit**。

## 8. PC / 分支 / 预测契约

> 追溯：ADJ #3（§2.3）、#13（§3.4）、§2.8.3 PIN 清单；SPEC §16.1/§13.7。

### 8.1 PC 宽度参数化与地址语义

- `PC_W` 参数：默认 v1 = **40**（C910 `ct_ifu_pcgen.v:370`），可取
  40..64；所有 decoder/DBR/macro/BFI/pcfifo/接口按 `PC_W` 参数化；
  **不得写死 15-bit/40-bit 字段**；64-bit PC 为诚实终局（不阻塞 v1，
  接口预留，ADJ §2.3.1.6）。`macro_t.pc_off[14:0]` 仅 legacy 镜像，
  NWISA 恒 0 不依赖；全宽 bundle PC 经 pcfifo/Macro Table 旁路。
- **地址面**：GPR 64-bit；间接跳转/`ret` 目标 = GPR 完整 64-bit 值；
  直接 `jmp/call` 目标 = `bundle_pc + sext(imm32)`（±2GB，32-bit 有符号
  字节偏移，基准=本 bundle 起始 PC，SPEC §16.1-6）。
- **不静默截断**（ADJ #3）：decoder 只输出完整语义字段（imm 字节偏移、
  间接 src、call dst=r31、CF kind、guard）；**不**做截断/对齐/MMU 异常
  最终实现。目标低 2 位非 0 ⇒ 取指对齐异常（运行时，§2.5）；
  超出已实现地址宽度（v1 40-bit）或非平台 canonical（Sv39/Sv48 规则）
  ⇒ fetch access/page fault（由 BJU/取指/MMU 路径处理；cause 对齐
  Pass3/7）；不得回绕成错误地址。
- **返回点元数据来源**：fault 类返回点 = 重执行 bundle 入口；同步陷入
  类（syscall/ebreak）= 下一 bundle 入口（若该 bundle CF 生效则分支
  目标）；由 macro PC+len+CF 结果生成（SPEC §13.7；§6.11/§8.2）；
  中断只在 bundle 边界采样。`call` 链接写 r31 = `bundle_pc + bundle_len`
  （下一 bundle 入口，非 PC+2/4；SPEC §16.1-5/Q13），由执行侧 BJU 按
  macro PC+len 完成（decoder 仅在 uop 上 `dst=r31` 标记写意图）。

### 8.2 分支/控制流 decoder 输出契约

- `op_class=BRANCH`；`function_id`：`JMP/JMPR/CALL/RET`（§7.10）；
  `control_flow_kind`：direct jmp→`JMP(2)`、direct call→`CALL(3)`、
  `ret`→`RET(4)`、间接 jmp→`INDIRECT_BR(9)`（`INDIRECT_CALL` 不用 v1）；
  `pc_src=1`（所有分支/跳转，含间接）；直接偏移放 `imm[31:0]`
  （signed byte，`imm_kind=INLINE`；NWISA profile 高位 sext32 复制）；
  间接目标 `src0`=GPR/TEMP；`call` 的 `dst`=INT r31 vld=1；guard =
  `pred_src` + `attributes[PREDICATED]=1`（p0/无 guard 规范化 0/vld0）；
  `imm_kind=NONE` 对间接/ret；`BRCC` 不使用、`attributes[3:0]` 对
  branch 不使用。
- **macro_t.control_flow_kind**（D4 推导，`[D0-FREE]` 汇总规则）：
  若 bundle 含唯一 CF op（DLC-21 保证 ≤1 且末 group）→ 该 op 的
  CF_KIND；否则若含 trap（syscall/ebreak）→ `TRAP(8)`；否则 `SEQ(0)`。
  CF + trap 同 bundle 合法时 CF_KIND 优先（返回点按 trap + CF 语义由
  Pass4/7，SPEC §13.7(iii)）。
- decoder **不做** branch target 范围/canonical/MMU 检查；只输出字段。

### 8.3 预测接口 NWISA 模式行为（hint-only；D2 重定义）

- **BTB / L0-BTB / ind-BTB**：索引/tag 按 **bundle 起始 PC**（4B 对齐）；
  target 位宽扩到 `PC_W`（v1 40-bit，接口参数 64；现有 20-bit 不足）；
  条目带 CF 类型（direct jmp/call、indirect jmp/call、ret）供预测选择。
- **BHT**：保留二值结果学习框架，改为**每 bundle 至多 1 个 guarded CF
  的结果预测**（按 bundle PC 索引）；v1 不做谓词寄存器值预测；无 guard
  的 jmp/call 恒 taken；预测错误由执行解析 flush（hint-only，不影响
  正确性）。
- **RAS**：12 项保留，条目宽度=`PC_W`；`call` push = **bundle PC +
  bundle length**（下一 bundle 入口，由 header/fmt 得长度）；`ret` pop；
  call/ret 的 r31 架构写仍由执行侧 BJU 完成（RAS 仅提示；call guard 假
  不写 r31 需执行语义门控）。
- **pcfifo/BJU**：每 CF bundle 一条 pcfifo 条目、length 7-bit、携带
  全宽 PC、CF kind、guard/pred hint；分支条件以谓词 guard（BJU 需读
  谓词，Pass5 PRED slice）；直接/间接目标、对齐/canonical 检查在 BJU/
  取指侧（非 decoder）。prediction 一律 hint-only（ADJ #13）。
- **decoder 正确性独立**：预测器丢失/错误不影响 decoder/DBQ/egress
  正确性；只通过 flush/redirect 纠正。D2 在 D0 后重定义 BTB/BHT/RAS/
  pcfifo 接口并实现（受 Pass3 PC/长度泛化约束）；D0 不要求 RD 预测细节。

### 8.4 Pass 3 前置需求（PIN 清单，ADJ §2.8.3；逐条绑定）

- **PIN-1**：全宽 bundle PC 旁路（pcfifo/Macro Table 每 macro 一条；
  IR_PC/`pc_off` 不再权威）+ bundle len 7-bit（`macro_t.inst_len`）贯穿
  ID/IR/IS/ROB。
- **PIN-2**：ROB PC 恢复去掉 3-bit halfword `pc_offset` + `IR_LENGTH`
  1-bit 依赖，改按 macro PC+len（或 sequential PC）。
- **PIN-3**：BJU offset 21-bit halfword → **32-bit signed byte**
  （`imm[31:0]`）+ 全宽字节加法 + 越界/canonical 检查；基准 = bundle
  起始 PC；不得按 halfword 对齐/半字偏移解释。
- **PIN-4**：pcfifo 条目每 CF bundle 一条，length 7-bit、全宽 PC、
  CF kind / guard / pred hint。
- **PIN-5**：为 NWISA 分支/链接/trap 返回提供 bundle PC/len 路径
  （call r31=PC+len，trap 下一入口，fault 重执行入口）。
- **PIN-6**：64-bit 间接目标通路（BJU 读 GPR 全值 + 对齐/canonical
  检查）；NWISA 定义自己的 BIQ 载荷视图（`PIPE2_EXEC` 57-bit 已有完整
  `imm[31:0]`；**冻结的 P2X/P2BX 84-bit 布局一个字节不改**；NWISA
  消费者视图在 D4/Pass5 定义）。
- **诚实终局**：64-bit PC 全链（`PC_W` 参数化）后续扩展；v1 40-bit +
  canonical 检查可满足 C910/Sv39 地址空间与语义正确性（不静默截断）。
- Pass 4/5/6/7 对 decoder 的前置（ADJ §2.8.3，摘要）：Pass4 Macro ROB/
  GROUP/isa_meta/min fault_slot/中断边界；Pass5 PRED slice/64GPR/TEMP/
  BJU guard/merge-preserve；Pass6 LSU `.be/.so`/ldx/stx/原子排序/SC
  dst_preg；Pass7 异常/特权/CSR 映射。

---

## 9. 验证架构（D1–D4 共用门禁）

> 追溯：ADJ §2.5 负向门、§9 验证（recon §11）、`toolchain-design.md`
> 501–513/600–638 双通道、Lane A/Pass 2b/2c 先例（`INTEGRATION4-CONTRACT.md`）。

### 9.1 Lane-A 风格三方差分适配（NWISA）

Lane A 先例（`stimulus_gen`→RTL→JSONL、独立 golden、legacy 参考、
4-state X-aware、白名单分类、非法路径 golden 权威）适配为**三条独立
信道**（NWISA 无 legacy 管道译码器可作第三参考，替换为模拟器/语料
一致性通道）：

1. **Leg I（RTL）**：D3/D4 RTL 经 Verilator/iverilog harness 输出
   JSONL（decode 字段 + 映射 logical µop 字段 + 发射元数据）。
2. **Leg II（独立 golden，权威）**：
   - decode 字段：`core/nwisa/dec/decoder.py` 对同一 bundle 字节串的
     `decode_bundle`/`DecodeError`；DLC 非法路径**唯一权威**；
   - 映射字段：由 D0 §7 生成的 Python golden mapper（输入 = decoder.py
     IR/COR，输出 = logical µop 序列）；与 D4 RTL 对照；
   - 禁止手写期望；所有期望由脚本从 frozen golden/§7 表生成。
3. **Leg III（参考/一致性通道）**：
   - NWISA 编码器/语料一致性：`core/nwisa/enc/encoder.py` 生成合法
     canonical bundle，decoder.py 解码回语义，round-trip 语义一致；
     v2corpus/feature/smoke 的冻结期望（`run_v2.py` TC2/TC3 报告）；
   - 架构 trace：NWISA 模拟器（`core/nwisa/sim/`/toolchain-design 通道）
     与 D4 发射/映射语义级比对（bundle PC/fault_slot/trap 返回点/
     `@n` 不保存/内存脚注）；
   - 结构不变式（§9.7）。
- **比较方法**：纯 Python 比较器 + JSONL；X-aware 4-state（legacy
  illegal 输出/DBR don't-care 按 §2.2/§4.5 屏蔽；不得掩盖真实差异）；
  白名单机器可读分类：(a) 表示差异（DBR 内部打包/COR vs decoder IR
  字段名）、(b) 已知 golden 接受差异（仅 compiler/checker 级，不进
  架构 DLC 门）、(c) 无开放阻断项（round-2 已关闭 STOP-S1..S6 与
  OQ-7..13；不得保留永久豁免）、(d) X/don't-care 位。**零未解释
  mismatch 才算过门**。
- 非法路径 golden 权威（`decoder.py` rule_id 精确匹配，§4.7）。

### 9.2 golden 表驱动 RTL 验证流（绑定）

1. **唯一事实源**：`core/nwisa/spec/catalog_draft.py` →
   `core/nwisa/dec/gen_decode_tables.py` → `golden_decode_tables.json`
   （`--check` 验证字节一致）。D1 的 RTL 表生成器
   （建议 `core/generator/nwisa_dec_tables.py`，新文件；不改冻结源）
   **只读** JSON，生成 RTL include（如 `core/generated/nwisa_dec_tables.vh`
   或 `core/nwisa` 生成路径），确定性排序，提供 `--check`。
2. **同源 diff=0 门**：生成器输出与 RTL include 字节一致；RTL 使用的
   每个表（header/O/D 布局、16 格式、256 opcode、256 A6 byte、D 16、
   aux_field_bits、CAPACITY、sentinels、DLC-23 规则表）逐项来自 JSON；
   D1 报告记录 JSON SHA-256 与生成文件 SHA-256、`--check` exit 0。
3. **穷举数据驱动**：RTL 单元测试遍历 golden 表的每一行（256 opcode
   × 可编码操作数组合/边界、16 格式 × slots、256 A6 字节、D 16
   opcodes、aux 字段、DLC 23），期望由 `decoder.py` 生成；不得手写
   期望常量（除结构协议常量如 sentinel 0xB1 等引用 JSON 断言）。
4. **mutation**：对 golden JSON/生成表做定向翻转（活位：format length、
   O opcode→mnemonic/aux、A6 category、schema allowed categories、
   D func、DLC 条件位）→ 对应测试必须失败/报错；死位/无关位翻转不得
   误报；报告 live/dead 计数；`--check` 确保未修改生成物。
5. RTL 不得内嵌独立复制的表；任何 RTL 表更新必须走生成器。

### 9.3 DLC 23 规则负向穷举矩阵格式（冻结）

- **文件**：machine-readable（建议 JSONL/CSV，D1 命名
  `core/tb/nwisa_dlc_matrix.jsonl` 或等价；每行一个向量）。字段：
  - `case_id`（稳定唯一字符串，如 `DLC-11.fmt7.aux_overflow.01`）
  - `rule_id`（`DLC-01`..`DLC-23`；compile-time/case 类注明）
  - `class`（`F`/`C`/`COMPILE`）
  - `expect`（`reject`/`accept`；DLC-05 为 accept）
  - `expected_rule_id`（reject 时为对应 `DLC-xx`；accept 时 `null`）
  - `expected_exception_class`（非法=ILLEGAL；编译期/semantic 标注）
  - `bundle_hex`、`pc`、`len_bytes`、`fmt`（向量输入）
  - `tags`（覆盖维度：fmt/opcode/aux/literal/grp/slot/boundary）
  - `golden_note`/`source`（由 decoder.py 实算核验；不得手写冲突）
- **覆盖闭合门**：
  - 23 条规则每条 ≥1 个对应 reject 向量（DLC-05 为 ≥1 accept 正向
    向量 + 至少一个“若误判 reject 则失败”的断言；DLC-15 仅作为
    `catalog_draft.validate_catalog()==[]` 的编译期用例，不进 RTL
    reject 计数）；
  - DLC-13 每个子条件（aux 高位、unused X、unreferenced L、pair-half
    角色冲突、denot `not` 以 DLC-14 为准）独立向量；DLC-12 各种
    slot 位置（X/L/zero-op/last_op_slot/超过 payload）；DLC-10/16
    各 modifier 组合边界；DLC-11 阈值 `=4*nX` 合法 vs `>4*nX` 非法；
    DLC-20/23 width0/width1 边界；DLC-07/08/09 p0/奇偶/p30/p31 边界；
    DLC-01 fmt=16/63；DLC-02 reserved 非零；DLC-04 偶满/奇/越界；
    DLC-06 未用 operand 非零；DLC-14 D reserved 10..15 与 not C/C_imm；
    DLC-18 0xB2/0xFF；DLC-19 每类类别不匹配（含 FPR）；
    DLC-21 CF 多/非末 group/trap 多/trap+CF 合法；DLC-22 全 sentinel；
  - **格式 × 字段边界交叉**：每个 DLC 至少覆盖其相关 fmt/槽组合；
    D1 报告 coverage counter（每条规则命中数、每子条件命中数）；
  - **多违规优先级向量**：每对相关规则至少一组同时违规向量，期望
    `expected_rule_id` 由 `decoder.py` 实算（§4.7），RTL 必须匹配；
- **执行/证据**：RTL harness 对每向量输出 observed rule/accept；门 =
  observed==expected 精确（rule_id 字符串/数值）且无 X/unknown；
  报告 FINAL 行与 mismatch 明细文件；`expected` 值生成脚本必须调用
  decoder.py 对 `bundle_hex` 实算并交叉核验 `rule_id`，不允许仅按
  `rule_id` 标签期望。
- D3 必须零 mismatch、零未覆盖子条件。

### 9.4 语料复用（冻结清单）

| 语料 | 用途 | 说明 |
|---|---|---|
| `core/nwisa/tests/feature/cases/`（45 正向）+ `feature/negative/`（6） | D3 字段 diff + 映射 golden + trace | 正向合法 bundle 解出全字段；负向按 golden 期望 |
| `core/nwisa/tests/smoke/s01..s13` | 特性覆盖（ALU/carry/pred/cmp/sel/mem/atomic/CF/system/trap/fault/temp/SC fail） | 冻结 smoke 语义期望；含不可编码 s03/s05 记录（容量/CLIFF 非 D3 合法输入，见 §8.3 ENC） |
| `core/nwisa/tests/v2corpus/legal`（200 程序）+ `negative` + `run_v2.py` 覆盖矩阵/期望 | 约束随机 decode/字段/映射/trace；regen 字节比对 | v2corpus 期望冻结；D1 纳入 harness；负向分类按 checker/encoder 层 vs decoder DLC 层区分 |
| `core/nwisa/tests/encode_negative/*` | 编码器/容量契约交叉核对（CLIFF-1..6/容量过载） | 期望 `E_FORMAT_NO_FIT`/capacity reject（encoder LLD）；**不是** decoder RTL DLC 向量；不得要求 RTL 从任意截断字节“检出”编码器拒绝；仅用于验证 CAPACITY 契约与 D4 不透明拆分禁令（ADR §8.3） |
| `core/nwisa/tests/negative/*` | checker/软件层负向（同 group RAW/WAW、`@n` 作用域/rewrite、guard 白名单、temp in pred 等） | **依赖级/检查器责任**（§4.4 信任边界）；不属 decoder 架构 DLC 门（硬件不保证检出）；复用为“不得误报为架构 ILLEGAL”/文档对照；不得加入 RTL reject 门 |
| `core/nwisa/spec/nwisa_spec.py` 操作语义表 | 映射/期望/覆盖维度 | 与 catalog/ocr 同源 |
| `core/rtl/INTEGRATION*` /test 先例 | Lane B/2b/2c/4 格式与结构断言模板 | 证据格式/穷举/mutation 模板（§9.6） |

- 语料输入为 bundle 字节串（由编码器/手工向量生成）；D1 harness 按
  JSONL 输入输出；D3 不依赖 encoder 规范化（非规范 DLC-05 必须手工
  造向量进入 §9.3 矩阵）。

### 9.5 字节确定性要求（冻结）

- 所有生成物（`golden_decode_tables.json/.py`、D1 RTL 表 include、
  harness JSONL 规范输出、报告摘要）必须**字节确定**：固定排序
  （case_id/字段名）、无时间戳/随机/绝对路径依赖、固定 seed（若随机
  语料生成）、固定换行/LF；`--check` 重新生成必须逐字节一致。
- 修改 gold/表后必须跑 `gen_decode_tables.py --check` 与 D1 generator
  `--check`（exit 0）；`uisa_defs` 生成同规则。
- D1 输出 JSONL 排序稳定；报告 diff 可复现；frozen 语料期望不得
  因运行环境变化；Verilator DCE 可观测性需 monitor 端口（§5 C13）。

### 9.6 B 风格 lane 证据格式（各 lane 必须产出）

每 lane 交付报告 `core/rtl/P2D-<lane>-REPORT.md`（D1/D2/D3/D4/U0），
含：范围、命令、exit 码、日志路径、逐门 PASS/FAIL、mismatch/豁免
（无开放 STOP 豁免；仅允许已文档化的表示/don't-care 类；新豁免须
oracle 批准）、跳过项显式说明（未跑=未跑，不得声称）。
报告/日志须含以下 **FINAL 行**（机器 grep 门）：

- D1：
  - `NWDEC_D1_TABLES FINAL files=<n> byte_mismatch=<n> check_exit=<0|1>`
  - `NWDEC_D1_DLC_MATRIX FINAL rules=23 cases=<n> subcovered=<n> uncovered=<n> errors=<n>`
  - `NWDEC_D1_HARNESS FINAL cases=<n> schema_errors=<n>`
- D2：
  - `NWDEC_D2_FAB FINAL frames=<n> crossline=<n> crosspage=<n> redirects=<n> flushes=<n> stalled=<n> errors=<n>`
  - `NWDEC_D2_BFI FINAL frames=<n> dlc01_halt=<n> fetch_exc=<n> protocol_viol=<n> errors=<n>`
  - `NWDEC_D2_INV FINAL checks=<n> violations=<n>`
- D3：
  - `NWDEC_D3_FIELD FINAL vectors=<n> fields=<n> mismatches=<n> errors=<n>`
  - `NWDEC_D3_DLC FINAL rules=23 vectors=<n> rule_mismatch=<n> accepts=<n> errors=<n>`
  - `NWDEC_D3_MUT FINAL live=<n> caught=<n> dead=<n> silent=<n> errors=<n>`
  - `NWDEC_D3_TIMING FINAL pipeline_stages=<n> est_levels=<n> notes=<path>`（R3 评估）
- D4：
  - `NWDEC_D4_MAP FINAL bundles=<n> ops=<n> pieces=<n> mismatches=<n> errors=<n>`
  - `NWDEC_D4_EMIT FINAL packets=<n> straddles=<n> emitted_uops=<n> errors=<n> violations=<n>`
  - `NWDEC_D4_INV FINAL checks=<n> violations=<n>`
  - `NWDEC_D4_WORST FINAL max_pieces_per_op=<4> max_bundle_pieces=<52> ceiling_ok=<0|1>`
  - `NWDEC_D4_DSTPREG FINAL sc_tags=<n> errors=<n>`
- U0：
  - `NWDEC_U0_DIFF FINAL fields=<n> width_old=<n> width_new=<n> offset_mismatch=<n> errors=<n>`
  - `NWISA_UISA030 FINAL --check=<0|1> baseline=<n> floor=<n> errors=<n>`
- 结构回归/构建：引用 `ci/baseline`、`ci/floor` 日志路径与 exit 0；
  shadow/parallel/switch 各构建日志（若适用）；默认净表不变声明与
  diff 路径。
- 所有 lane 报告给出 `git diff --stat`/文件清单（不 commit，按用户
  约束）；验证跳过项如实列明。

### 9.7 结构/不变量断言（D2/D3/D4；Verilator 不 DCE）

- D2：FAB write beat ≤4 words、occupancy ≤capacity、valid 清理、
  BFI 握手稳定、flush 清零、DLC-01 halt 不再发帧、fetch-exc 帧字段、
  重定向后首帧 pc=redirect_pc、地址 4B 对齐断言。
- D3：DBR 原子入队（仅完整扫描）、illegal 单占位、rule_id 优先序、
  fault_slot 0..real_op_count-1 连续、LITREF pair 角色、aux 累加、
  全文 DLC 表覆盖、X/don't-care 屏蔽仅限 §2.2/§4.5、无半解码入 DBQ。
- D4：每 bundle `macro_t` 逐槽逐位相等（C5）、`group_seq` 稠密
  0..N-1 跨拍/跨 packet 单调、每 bundle 恰一 first/last、N≤64、
  跨界 packet program order 与槽归属、stall 稳定不丢不重、flush 当拍
  valid=0 且状态/DBQ 清、straddle+flush 无半包泄漏、SC switch 三字段
  legacy 保持、DBQ record/op-slot 容量断言、BFI/stall 反压链。

---

## 10. Lane 结构、写域、验证归属与依赖

### 10.1 D1（golden 表 / 语料 / 工具 / harness 基础设施）

- **写域（新文件/目录；不改冻结源）**：
  `core/generator/nwisa_dec_tables.py`（或等价新文件）、
  `core/generated/nwisa_dec_tables*.vh`（D1 生成产物）、
  `core/tb/nwisa_*`（harness/比较器/语料驱动/矩阵）、
  `core/rtl/P2D-D1-REPORT.md`。**只读**：catalog/golden/decoder.py/enc。
- **范围**：RTL 表生成器（读 JSON、确定性 `--check`）、DLC 23 负向
  matrix（§9.3）、Lane A 风格 JSONL 比较器/白名单/4-state 模板、
  golden 表驱动测试生成、语料复用适配（§9.4）、golden 映射表 Python
  模型（与 D4 协同；按 §7/§6 数值）。
- **验证归属**：表字节一致 `--check`、矩阵覆盖闭合、decoder.py
  期望一致性、harness schema/确定性；提供 D3/D4 运行入口。
- **依赖**：D0（冻结）；可与 D2/D3/D4 并行；无 Pass 依赖。

### 10.2 D2（BFI / FAB / framer RTL）

- **写域**：`core/rtl/ct_nwisa_bundle_framer.v` / `ct_nwisa_fab.v` /
  BFI 包装/预测接口新模块（`ct_nwisa_*`）、vendor IFU 纯加法 ifdef
  接线（与 Pass 3/5 协调，默认构建不变）、
  `core/rtl/P2D-D2-REPORT.md`。
- **范围**：FAB（§3）、framer/header 定界、跨行/跨页拼接、fetch
  exc/DLC-01 halt、BFI 握手/flush/redirect、LBUF/32_start/rvc predecode/
  vector tie-off、预测接口重定义（§8.3，Pass3 约束下）。
- **验证归属**：FAB/BFI 定向+随机（跨 2–4 line、跨页、4B 偏移、重定向、
  backpressure、flush、异常 mid-bundle、DLC-01 halt）、协议违例断言、
  默认 netlist 不变（ifdef）、FINAL 行（§9.6）。真实 CF/重定向/pcfifo/
  BJU/预测语义闭合等待 Pass 3/5（本 lane 可先完成设计与非 CF RTL；
  未完成项如实标注）。
- **依赖**：D0；非 CF 可与 D3 并行；CF 语义/预测执行受 Pass3/5 阻塞。

### 10.3 D3（解码核心 RTL）

- **写域**：`core/rtl/ct_nwisa_decode*.v`（含生成表 include 引用）、
  `core/rtl/P2D-D3-REPORT.md`；不改 golden/catalog/decoder.py。
- **范围**：header/format/slot/A6/X/D/L/sentinel 解码、DLC-01..23
  全 bundle 扫描（§4）、COR/DBR 输出（§4.8）、时序/面积与流水化方案
  （R3，C14 隔离）、观测端口。
- **验证归属**：golden 字段 diff（decoder.py，零 mismatch）、DLC 23
  矩阵精确 rule_id/accept 零 mismatch、mutation、X 屏蔽、lint 零
  warning、DBR 不变量断言、时序/面积报告、FINAL 行。活门由 D1 harness
  驱动；D3 负责 RTL 修正。
- **依赖**：D0 + D1（表/矩阵/harness）；无 Pass 依赖（纯解码）；不阻塞
  Pass 3/4。

### 10.4 D4（映射 / packer / 发射 / 集成验证）

- **写域**：`core/generator/nwisa_uop_map.py`（或等价映射表/生成器，
  按 §7/§6）、`core/rtl/ct_nwisa_uop_emit*.v`/packer/mapper
  （`ct_nwisa_*`）、ID/IR 集成 ifdef 与 SC dst_preg 接线（与 Pass3
  协调）、`core/rtl/P2D-D4-REPORT.md`。
- **范围**：canonical→logical µop 映射（§7）、pred/attr/fault_slot/
  macro_t/isa_meta_ref 组装、4-slot pack/跨界/stall/flush 发射（§5）、
  DBR→发送、最坏展开矩阵与证明（§7.15）、独立 decode→map golden 差分、
  shadow/parallel/switch 集成与 SC 侧信道专项。
- **验证归属**：映射 golden vs RTL 字段级零 mismatch、最坏展开 ≤64
  证明、发射/宏/分组/flush/stall 不变式零违例、跨界与 flush 定向、
  SC dst_preg 集成专项、trace/模拟器比对、`ci/baseline`+`ci/floor`、
  FINAL 行（§9.6）。独立 harness 可先行；C910 shadow 需 D2+D3+Pass3；
  switch/端到端需 Pass4/5/6/7。
- **依赖**：D0（§6/§7 字段与映射）；D1（golden/harness）；D3（DBR/
  解码 golden 对接）；D2（BFI/framer 真实集成）；U0（RTL 使用 NWISA
  profile uisa_defs 宏前）；Pass3/4/5/6/7（集成/执行阶段）。§6/§7 的
  round-2 裁决（SCRATCH_INT/物化/4-piece AMO/MERGE_W32/DBQ 6/30/
  isa_meta 0/1..255）已并入正文，无阻断项。

### 10.5 U0（uISA v0.3 实现合并 lane）

- **启动条件**：2d-A lane release `uisa_spec.py` 之后（写冲突门）；
  建议在 D4 RTL 集成编译前完成；可与 D1/D2/D3/D4 的 Python/golden/
  独立 harness 工作并行。
- **写域**：`core/generator/uisa_spec.py`、`core/generator/uisa_gen.py`
  （如需）、`core/generated/uisa_defs.v`（生成物）、相关偏移派生模块
  与回归脚本；`core/rtl/P2D-UISA030-REPORT.md`。**不改**冻结语义/编码/
  golden decode 表/NWISA catalog。
- **范围**：§6 全部增量（attributes/inst_len/fault_slot/IMM_W/MERGE64/
  **MERGE_W32=9**/**REG_CLASS SCRATCH_INT=9**/STORE_DATA 保留无 FN/FN/
  COND/commit_kind 注释/isa_meta ref 0 无效+1..255 与记录说明）；
  重生成与 `--check`；RV64 默认净表/行为逐位不变证明；P2X/P2BX 冻结
  视图 nil-interaction 证明（§6.13）；Pass1/2 shadow + baseline/floor
  回归；与 D1/D4 golden 同步验证（含物化 piece/AMO 4-piece/MERGE_W32
  期望）。
- **验证归属**：FINAL 行（§9.6）；零 RV64 regression、`uisa_defs`
  byte-identical `--check`、offsets 与 §6.4 一致；报告列出已应用
  round-2 项（无未实施 STOP）。

### 10.6 依赖图（边）

```
D0 ──► D1 ──► D3 ──► D4(独立 harness/golden)
 │       └────► D4
 ├──► D2(设计/非CF) ──► D4(真实发射集成)
 │        └──(Pass3/5)──► D2 CF/预测闭合
 ├──► U0(需 2d-A release uisa_spec.py) ──► D4 RTL 编译(profile macros)
 └──► D3 ──► D4 ──►[Pass3 shadow]──►[Pass4/5/6/7 switch/e2e]
```
- D0 不依赖任何 Pass；D1/D2(非CF)/D3/D4(独立 harness) 可并行；所有
  lane 每步跑 baseline/floor；写域不相交（§1.2/各 lane 声明）；任何
  默认 RV64 改动禁止。

---

## 11. 边界用例与风险登记（诚实枚举）

| ID | 边界/风险 | 契约行为/处置 | Owner / 验证 |
|---|---|---|---|
| R1 | 发射中 flush 时序角：flush 恰在 packet 待发/已发部分、flush 与 stall 同拍、flush 持续多拍 | flush 当拍 `valid` 门控 0；emit FSM/cursor/展开窗口/DBQ 原子清；flush>stall；多拍保持清；下游清 partial piece；不允许孤儿 continuation（C8） | D4 + D3；定向 flush 同拍/stall/多拍测试、断言 |
| R2 | DBQ 溢出/背压角：DBQ 满时 D3 有新 DBR；DBQ 空导致 packet 气泡；record/op-slot 双重容量；占位记录（0 op）计费 | `bf_ready=0` 反压、不可丢/覆盖/半入；占位占 1 record；op 槽按 §5.1；record/op 容量断言；空 DBQ 只发气泡不重排（C6） | D2/D3/D4；容量/背压定向/随机测试 |
| R3 | straddle + flush 交互：A 尾+B 头同包时 flush、跨界时 B 合法性未定、A 剩余未发完时 B 是否可发 | 跨界前提 B 完整合法在 DBQ 且 A 剩余先发（C4/C3）；flush 当拍整包含 B 槽全部有效门控 0；状态原子清；不得泄漏半包/孤儿 B | D4；straddle+flush 定向、不变量断言 |
| R4 | 取指异常优先级：fetch exc + 格式非法/多 DLC；fmt 非法且 header 未知；取指异常 mid-bundle 字节不完整；取指异常 + DLC-01 | fetch exc 优先、不报 DLC、不扫描数据；len=fmt 表定（header 已知）或 0（未知）；placeholder macro exception_class=FETCH_*；返回点 bundle 入口（C2/§2.5/§4.5） | D2/D3；定向向量/矩阵优先级 |
| R5 | 非规范 64-bit literal 接受：width1 pair 值 fits signed32；pair 角色与 width0 复用；memory offset/branch width1 也会 ILLEGAL（DLC-20/23 与 DLC-05 交互）；mm literal 边界 | DLC-05 强制接受并解全 64（lo|hi<<32）；DLC-04 校验对齐/范围；DLC-13 角色一致（重复同角色允许）；offset/branch width1 仍拒（DLC-20/23）；decoder 不截断/不改写 | D1（矩阵 accept 向量）/D3；正向+变异测试 |
| R6 | sentinel/empty-slot 边界：O 0xB1 非零 operand；D sentinel 非零字段；mixed real+sentinel D 槽 grp 边界；both-sentinel 槽 grp bit；全 sentinel bundle；zero-op 槽计入 groups/fault；尾部 X/L 非零 | sentinel 解 zero op、不计 program/fault/group；字段非零 DLC-17；grp bit 在 zero-op/sentinel 槽必须 0（DLC-12）；全空 DLC-22；尾部未用 X/L 非零 DLC-13；D real H0→H1 紧凑编号（§4.2/§4.3/§11） | D3/D1；矩阵各子条件 |
| R7 | DLC-01 不可定界 framing-stop：framer 停顺流取下一 bundle、特例 frame len=0/header 承载、halt 至 redirect/trap、恢复入口 | §2.6：frame len=0/`bf_pc`=坏起点/`bf_data[31:0]`=header；halt 不再发顺流 bundle；D3 复核 fmt 未分配→DLC-01 占位 len=0/illegal=1；恢复经 flush/redirect 或 trap 提交后重定向；DBQ 无后续假 bundle | D2/D3；halt 定向 + 异常/重定向测试 |
| R8 | 多立即数源（round-2 S1 CLOSED）：ALU/shift/mul/div/cmp/sel/carry/D 双立即数；st data+offset 双立即数/literal | 物化裂化：imm 存操作数序在前者，后者物化到 `SCRATCH_INT`（前置 `INT_ALU/ADD` piece 精确字段见 §7.1.2）；消费者后源用 `SCRATCH_INT`；`st/stx` 的 rt 立即数同样物化到 SCRATCH + 既有 ST(imm=offset/INDEXED)；p_max=4/N_max=52；无 imm2 | D4 映射/展开矩阵；D1 golden；§7.1.2/§7.2/§7.9 回归 |
| R9 | AMO 中间值载体（round-2 S2 CLOSED）：原 3-piece 方案缺隐藏 temp（已改 4 piece） | 新增 `REG_CLASS=SCRATCH_INT(9)`（无架构索引、bundle-local idx、write-once、无 checkpoint/异常保存、无二进制编码对应）；AMO 改 **4 piece**：load-old(→k_old)→ALU-new(→k_new)→store-new(src2=k_new)→MOV rd=old（COPY LAST）；别名/rd=r0 安全；`.w` 逐 piece W32；逻辑 uop 仍 202-bit；N_max=52 | D4/D5/Pass5；§7.7 4-piece 专项、别名/rd=r0/swap 测试 |
| R10 | 谓词化 `.w` 结果模式（round-2 S3 CLOSED） | 新增 `RESULT_MODE.MERGE_W32=9`；`.d`=B64+MERGE64(8)、`.w`=B32+MERGE_W32(9)；非法组合 `MERGE64+B32`/`MERGE_W32+B64` 断言拒绝 | U0/D1/D4 golden+断言；§6.5/§7.13 |
| R11 | `STORE_DATA` 无 FN（round-2 S4 CLOSED） | 不分配 FN；STORE_DATA（op_class 10）保留 reserved-no-FN，NWISA v1 不使用；store 数据立即数由 S1 物化 + 既有 `STORE_ADDR/ST`（src2=SCRATCH，imm=offset）解决，不拆 STORE_DATA piece | U0/D4；§6.7/§7.2/§7.9 |
| R12 | DBQ 容量下限（round-2 S5 CLOSED） | 下限改为 **≥6 record 且 ≥30 canonical op 槽**（覆盖 2×13+4×1=30 op / 6 record）；推荐 ≥8/≥32；占位 macro 占 1 record、按 0 canonical op 计（可 max(N,1) 保守）；D2 报告 record/op 双账本 | D2；§5.1 容量/反压测试 |
| R13 | `isa_meta_ref` 生命周期/深度（round-2 S6 CLOSED） | `ref=0` 保留无效（RV64 兼容）；有效 1..255；D4/宏形成时（首个 µop 发射前）向 Pass4 申请/分配并写核心记录+sidecar；Pass4 唯一回收（commit/retire/flush）；表满反压不得重用；>255 在飞宏需升版扩宽（Macro ROB 32–48 余量充足）；sidecar 可选/冷 | Pass4/D4；§6.11 字段/接口验证 |
| R14 | `commit_kind`/serial 张力（OQ-7 确认） | 统一 GROUP；序列化经 serial_before/after；含合法 fence/ifence/syscall/ebreak 默认 1/1，否则 0；COMMIT_SERIAL/NORMAL 不用于 NWISA；.so 不生成 fence | D4/Pass4；§6.9 保持（已确认，非待定） |
| R15 | 取指异常 vec/BFI 协议（OQ-8/OQ-11 确认） | vec=EXC_CLASS 1/2/3（不携带 C910 原始向量）；redirect 需伴随 flush、decoder 不消费 bf_redirect_*；len=0 双特例（DLC-01 frame / fetch-exc header 未知）；redirect 非 4B 对齐→len=0+FETCH_MISALIGNED halt；C910 cause↔EXC_CLASS 由 D2/Pass3/7 对齐 | D2/D0；BFI 定向/协议测试 |
| R16 | DLC rule 优先级/多违规（OQ-10 确认） | 以 `decoder.py` raise 检查顺序为唯一 gate 权威（不改 decoder.py）；D1 对精确字节串实算期望；D3 按 §4.7 同序实现；零 mismatch 门 | D1/D3；组合向量 |
| R17 | 跨页/跨行/重定向 FAB：包跨 2–4 line、page fault mid-bundle、重定向覆盖已有 FAB word、orphan continuation | §3.4 规则；flush 清 FAB/流；异常 frame 不部分解码；回压不丢不重；无 32_start/RVC 长度链假设 | D2；定向/随机 + BFI 语料 |
| R18 | D-half 顺序/半槽边界：H0/H1 程序序 vs bit 位置、mixed real+sentinel 槽 grp 边界、sentinel half 不计数 | 依 ENC §2.5/R-8：H0=bits[31:16] 先，H1=bits[15:0] 后；sentinel excluded；grp 仅 real op 槽；fault 紧凑 | D3/D4；D-half 专项向量 |
| R19 | 目标 canonical/越界/对齐：间接 64-bit 目标超出 40-bit/canonical、直接分支 ±2GB 越界、目标低 2 位非 0、非真实入口 | decoder 不截断/不判；BJU/pcgen/MMU 检查（v1 40-bit/canonical fault；对齐=Fetch_Misaligned 运行时）；“真实入口”软件义务；Pass3/7 对齐 cause | D0 契约/D2/D4 集成；Pass3/7 定向 |
| R20 | `.so/.be` 执行依赖：Pass6 未落地时端到端含 `.so/.be`；decoder 仍输出属性不生成 fence；`ldx/stx` 无缩放与 C910 动态偏移差异 | decoder 字段/映射验证可先做（属性位 DLC 检查）；Pass6 前端到端按 D4/D5 策略未支持/陷阱（不得当 LE/弱序执行）；ldx/stx 不等价则登记 Pass6 | D4/Pass6；golden/执行定向 |
| R21 | 发射/解码时序（R3）：X ~7 级+全局 DLC 与 4-slot egress 违例；单拍不达 | DBQ 解耦+egress 寄存（§5.5）；允许 D3 流水化/µop cache；编码不可改；时序评估报告+门 | D3/D4；est/stages 报告 |
| R22 | RV64 默认构建回归（R9 一票否决）：任何生成/ifdef/宽度改动泄漏默认构建 | 所有增量新文件/profile/ifdef；U0 必须证明默认 netlist 逐位不变；每步 baseline+floor+shadow 回归 | 全 lane + U0；CI 日志 |
| R23 | 观测性 DCE：Verilator 消除未消费断言链（C13） | monitor/debug 端口导出（UISA §10 先例）；报告列出导出端口；断言/C13 计数可见 | D2/D3/D4；lint/仿真验证 |
| R24 | 最坏展开上限演进（round-2 已重算）：p_max=4（AMO 4-piece），N_max=13×4=52≤64（无 decoder fence 项，OQ-13 已删 shared fence） | 当前余量 12；D4 逐 op 展开矩阵+最坏表断言 N≤64；若未来映射演进导致某 op>4 piece 或 N>64，须回 D0 修订（group_seq 7-bit/上限 128）不得静默溢出 | D4→D0；最坏表/逻辑证明/断言 |

---

## 12. Round-2 裁决关闭索引（原 STOP/OQ 项；无开放阻断）

> 依据 `doc/arch/nwisa/decoder-arch-adjudication.md` §8（round-2 裁决，
> 2026-12-30）与 §8.5 回写清单。所有原 STOP-S1..S6 已由 oracle 裁决并
> 在本契约正文回写；OQ-7..OQ-13 已确认/否决并应用。**无剩余开放 STOP、
> 无阻断项**。详细应用过程与解释见 `core/rtl/P2D-D0-NOTES.md`。

| 项 | round-2 裁决摘要（已应用） | 回写位置 | 状态 |
|---|---|---|---|
| S1 | 双立即数源：操作数序在前者留 `imm`、后者物化到 `SCRATCH_INT`（前置 `INT_ALU/ADD` piece，精确字段 §7.1.2）；不新增 `imm2`；D3 仍解全操作数到 COR，变化只在 D4 映射；`p_max=4`、`N_max=52` | §6.1 XIX/XX、§6.4、§7.1.2、§7.2、§7.9、§7.14、§7.15 | **CLOSED** |
| S2 | 新增微架构专用 `REG_CLASS=SCRATCH_INT(9)`（无架构索引/无可见性/无 checkpoint/异常保存/无二进制编码对应；bundle-local 唯一 idx；write-once；与 TEMP_INT 并置 temp 池；`pred_*` 永不用）；`TEMP_INT`/`@n` 0..15 语义不动；AMO 统一 **4 piece**（load-old→ALU-new→store-new→MOV rd=old COPY LAST，别名/rd=r0 安全）；逻辑 uop 仍 202 bit；`N_max=13×4=52≤64` | §6.1 XIX、§6.4、§6.13、§6.14、§7.1.1、§7.7、§7.15、§11 R9 | **CLOSED** |
| S3 | 新增 `RESULT_MODE.MERGE_W32=9`（显式组合，不隐式复合）；`.d` 谓词化→`B64+MERGE64(8)`；`.w` 谓词化→`B32+MERGE_W32(9)`；非法组合 `MERGE64+B32` / `MERGE_W32+B64` 断言/golden 拒绝 | §6.1 V、§6.5、§6.13、§6.14、§7.1.5、§7.13、§11 R10 | **CLOSED** |
| S4 | **不分配 `STORE_DATA` FN**；op_class 10 保留 reserved-no-FN、NWISA v1 不使用；store 双立即数走 S1 物化 + 既有 `STORE_ADDR/ST`（`src2=SCRATCH`、`imm=offset`），无 STORE_DATA 拆 piece | §6.1 X/XX、§6.7、§7.2、§7.9、§11 R11 | **CLOSED** |
| S5 | DBQ 容量下限修正为 **≥6 条 DBR 记录且 ≥30 canonical op 槽**（覆盖 2×13+4×1=30 op / 6 record；推荐实现 ≥8 record / ≥32 op 槽）；占位 macro 占 1 record、按 0 canonical op 计（实现可不占 op 槽或 max(N,1) 保守）；D2 报告 record/op 双账本 | §5.1、§5.3、§11 R12 | **CLOSED** |
| S6 | `isa_meta_ref=0` 保留无效/无表项（RV64 兼容）；有效 ref 1..255；D4/宏形成时（该 bundle 首个 µop 发射前）向 Pass4 宏生命周期管理器申请/分配并写核心记录+sidecar；Pass4 为唯一回收方（commit/retire/flush）；表满反压不得重用未释放 ref；8-bit 上限 255→在飞宏 ≤255（Macro ROB 32–48 余量充足），>255 须升版扩宽 | §6.1 XV、§6.11、§11 R13 | **CLOSED** |
| OQ-7 | **确认** commit_kind 全 NWISA 一律 GROUP；serial_before/after 表达序列化；含合法 fence/ifence/syscall/ebreak 默认 1/1，否则 0；COMMIT_SERIAL/NORMAL 不用于 NWISA；.so 不生成 fence | §6.1 XI、§6.9、§7.1.5/§7.1.7、§11 R14 | **APPLIED** |
| OQ-8 | **确认** `bf_fetch_exc_vec` 采用 EXC_CLASS 1=FETCH_ACCESS/2=FETCH_PAGE/3=FETCH_MISALIGNED（vld=1 时 0/4..31 协议违例）；不携带 C910 4-bit 原始向量；D2/Pass3/7 负责 cause↔EXC_CLASS 与 CSR 映射 | §2.5、§11 R15 | **APPLIED** |
| OQ-9 | **确认** syscall/ebreak decoder 期 `macro_t.exception_class/exception_valid=NONE/0`；运行时同步陷入由 SYSTEM/Pass7 触发；`isa_meta.trap_present=1`/`control_flow_kind=TRAP` 提供返回点元数据；Pass4 不得混淆 decoder exception_valid 与 trap | §7.1.5、§7.11、§6.11、§11 | **APPLIED** |
| OQ-10 | **确认** DLC 多违规 rule_id 优先级以现有 `decoder.py` raise 检查顺序为唯一 gate 权威（不改 decoder.py）；D1 实算期望，D3 按同序实现；确定性验证约定不改语义 | §4.7、§9.1/§9.3、§11 R16 | **APPLIED** |
| OQ-11 | **确认** `bf_len_bytes=0` 仅两种特例：DLC-01 frame（fetch_exc_vld=0、bf_data[31:0]=header 字、producer halt）与 fetch-exc header 未知（vld=1、data 无关、len=0）；redirect PC 非 4B 对齐→producer 发 len=0+FETCH_MISALIGNED 并 halt；decoder 不消费 bf_redirect_*、只由 flush 清状态；任何改变取指流的 redirect 必须伴随使陈旧 frame 失效的 flush | §2.4、§2.6、§11 R15 | **APPLIED** |
| OQ-12 | **确认** nop 默认 `operand_size=B8(0)`, `result_mode=NONE(0)`, `imm=0/NONE`, src/dst/pred invalid；非法/取指占位 µop 全零默认（B8/NONE、attrs=0、fault_slot=0、SEQ、first=last=1、group_seq=0、macro_ref=0、commit_kind=GROUP、inst_len=bf_len/0 特例）；D1/D4 golden 采纳 | §4.5、§7.2、§7.11 | **APPLIED** |
| OQ-13 | **否决并删除**“首/尾 shared pair fence 实现 aq/rl”机制：首尾 fence 不约束 bundle 内 aq/rl 与同 bundle 其他访存顺序，语义不足。**修正裁决**：D4 对 `.aq/.rl` 一律不生成 decoder-side fence piece（fence 计数=0）；`attributes[4]/[5]` 是唯一载体并复制全部 piece；Pass6 LSU/commit 必须按属性实现每 op 排序（含 bundle 内）；显式 fence/ifence 仍 `BARRIER/FENCE(FENCE_I)` 1 piece 不变；将来若需旧式 fence 回退须按每 memory-op 边界并另行 oracle 批准 | §7.1.4、§7.7、§7.11、§7.15、§11（删除 shared fence 相关表述） | **APPLIED（否决原机制）** |

---

> 本文为 D0 lane 冻结契约文档（v1.1，已应用 round-2 ADJ §8 回写）；
> 与 ADJ 冲突时以 ADJ（含 §8 round-2）为准，任何语义/编码重开均不在本
> 任务范围。未 commit；变更需 oracle 复审 + 升版。
