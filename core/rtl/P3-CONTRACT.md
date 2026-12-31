# Pass 3 冻结契约：PC / 长度 / 控制流元数据泛化（`P3-CONTRACT.md`）

> 状态：**❄ 冻结契约候选 v1.1（P3-A，2026-12-31；已应用 round-2 裁决回写
> `pass3-adjudication.md` §6 A1–A11 + OQ-P3-1..12 + §6.3 新增问题）**。
> 上游绑定裁决：`doc/arch/recon/pass3-adjudication.md`（v1.0，commit cf24414，
> 下称 **ADJ**：Q1–Q13、C1–C8、§2、§3 大纲；以及 **ADJ §6 round-2 补遗**，
> 在两者冲突处以 §6 为准，例：commit_kind 不作 MMT/pcfifo/BIQ 字段；
> Pass 3 pcfifo `PCF_DEPTH=32` 固定）。上游侦察事实：
> `doc/arch/recon/pass3-recon.md`（4e393c4，下称 **RECON**）。
> 本契约逐条吸收 ADJ（含 §6），**不与 ADJ 冲突**；凡 ADJ 未覆盖而实现必需
> 的信号级选择，显式标记 `[D-A-FREE]` 并登记于 `core/rtl/P3-A-NOTES.md`
> （I 编号）。原 STOP-A1..A11 已按 ADJ §6.1/§6.2 全部 **CLOSED**（§13.3 关闭
> 索引）；当前无开放 STOP 阻断项。
>
> 追溯记号：`[ADJ Qn]` = ADJ 裁决表第 n 条；`[ADJ Cx]` = 横切裁决；
> `[ADJ §x.y]` = ADJ 章节；`[RECON §x]` = 侦察章节；`[DEC §x]` =
> `core/rtl/NWISA-DECODER-CONTRACT.md`；`[UISA §x]` = `doc/arch/uop-spec.md` /
> `core/generator/uisa_spec.py`；`[D-A-FREE]` = 契约实现自由度/实现级选择。
>
> **冻结约束（一票否决级，逐条贯穿全文）**：NWISA 语义/编码不可动；uISA v0.3
> 冻结视图（默认 170-bit luop / 49-bit macro_t；`UISA_SHADOW` 162/47；P2X 57 /
> P2BX 84）一字节不改；**默认 RV64 构建（无 NWISA define）netlist/行为逐位
> 不变**；生成时选择 ISA、v1 无运行时 `ISA_MODE`；Pass 3 不提前实现
> Pass 4/5/6/7 物理语义 `[ADJ 总纲]`。

---

## 1. 范围、边界与阶段 1 不变量

### 1.1 Pass 3 交付范围与“生效”定义

- **范围（做什么）** `[ADJ C1][ADJ Q1][ADJ Q7][ADJ Q13]`：
  1. **PC / 长度 / 控制流元数据载体泛化**：byte PC（`PC_W` 参数，v1=40）、7-bit
     byte `bundle_len`、4-bit `cf_kind`、`trap_present`、per-µop sideband；
  2. **Macro Meta Table（MMT）** 旁表（`isa_meta_ref[7:0]` 索引，字段与
     `isa_meta` 核心记录同名同序）；
  3. **NWISA pcfifo**（新 `core/rtl/ct_nwisa_bju_pcfifo.v`）、**NWISA BJU 臂**
     （目标算术 + 对齐/canonical 判定 token + call link 元数据 + `link_we`
     预留）、**NWISA BIQ 视图**（独立字段视图，不改 P2X/P2BX 冻结布局）；
  4. **ID/IR/IS/ROB NWISA sideband 与 ROB PC 恢复**（去 `IR_LENGTH`/`pc_offset`
     依赖，改用 MMT `bundle_pc`/`bundle_len`/CF 结果）；
  5. **真实 IFU splice**（`NWISA_FRONTEND` ifdef：vendor IFU `ifdp→ipdp` tap +
     BFI wrap，NWISA 构建旁路 RVC legacy 指令流）；
  6. **预测接口冻结**（hint-only；实现/接通可作 P3-B 可选，`pred_hint_en=0`
     可接受退出）；
  7. **验证/CI 收口**（默认中性硬门 + NWISA 独立 TB + 真实 splice 元数据冒烟）。
- **“生效”定义（精确化 README §7 Pass 3）** `[ADJ Q1][ADJ 总纲 1]`：
  Pass 3 的“生效” = **元数据完整、可传、可见、可断言（produced / transported /
  visible / assertable）**。`control_flow_kind` 复用 4-bit `CF_KIND` 作为
  MMT/pcfifo/BIQ/ROB 显式字段并被 BJU/ROB next-PC 分类消费；`commit_kind`
  的唯一权威载体为 `macro_t.commit_kind`（NWISA 恒 `GROUP(1)`；D4 egress
  断言每槽 `macro_t.commit_kind==GROUP(1)`），per-µop sideband 可选 3-bit 镜像
  （若实现须 == `macro_t`）；冻结的 MMT/isa_meta core schema、pcfifo entry/pop、
  BIQ 81-bit 视图**均不新增 `commit_kind` 字段**；Pass 3 不驱动任何 commit /
  exception / interrupt 门控（Pass 4 GROUP 门控从 `macro_t`/常量 GROUP 取得；
  未来若需非 GROUP NWISA 宏，另升 uISA/isa_meta 契约加法扩字段）
  `[ADJ §6.1 A1][ADJ Q1]`。GROUP 原子提交、Macro ROB、中断边界、fault slot
  仲裁、isa_meta 完整表/raw sidecar、trap/fault 返回点执行归属 = **Pass 4**。
- **CF_KIND 冻结值（NWISA）** `[ADJ Q1][ADJ Q9][UISA §5]`：
  `SEQ=0、JMP=2、CALL=3、RET=4、TRAP=8、INDIRECT_BR=9`；**COND_BR(1) 不用**
  （guard 是挂在 JMP/CALL 上的属性，不改变 CF kind）；`LOOP(5)/DELAY_SLOT(6)/
  ERET(7)/INDIRECT_CALL(10)` 不在 v1 NWISA 产出集合，消费者按保留值断言拒绝。
  legacy `jmp/condbr/pcall/pret` 仅在默认 RV64 路径保留。
- **Pass 3 不做（禁止提前/越界）** `[ADJ C1][ADJ Q1][ADJ Q11][ADJ Q12]`：
  Macro ROB / µop ROB 双层退休 / GROUP 原子提交 gating / 中断 bundle 边界采样 /
  min fault_slot 仲裁 / 完整 isa_meta + raw sidecar / trap-fault 返回点执行二分
  （Pass 4）；PRED RAT/PRF / 64 GPR / TEMP / SCRATCH / BJU guard 谓词读取与门控
  / call `link_we` 物理写回门控 / `MERGE64/MERGE_W32` 执行（Pass 5）；
  LSU `.be/.so` / ldx/stx / AMO/SC 排序（Pass 6）；异常 `cause↔EXC_CLASS` /
  `EPC/mtval` / CSR / 特权最终映射（Pass 7）；legacy decoder/disassembler/
  opcode/p2map/p2det 删除；RVC IBUF 语义重写；64-bit vendor 全链宽化。

### 1.2 Pass 边界表（metadata live / commit gating / execution / exceptions）

| 能力/字段 | Pass 3（本契约） | Pass 4 | Pass 5 | Pass 6 | Pass 7 |
|---|---|---|---|---|---|
| `macro_t`/MMT `bundle_pc/len/fmt/cf_kind` | **产出/写入/可读/断言** | 原地补全 core 其余字段 + sidecar；Macro ROB 释放 ref | 消费 guard/link | — | — |
| `commit_kind=GROUP` | 仅 `macro_t` 透传/可见、断言=1；**无 gating** | **GROUP 原子提交 gating** | — | — | — |
| `control_flow_kind` | 作为 CF 分类字段进入 MMT/pcfifo/BIQ/ROB，BJU/ROB 用于 next-PC 分类/返回点元数据 | Macro 聚合/boundary | BJU 架构执行消费 | — | — |
| pcfifo 条目（PC/len/CF/guard/bht/chk/ref） | **新 NWISA pcfifo 条目创建/读/完成回写/pop 宽总线** | Macro ROB 释放/仲裁 | guard 读取结果 | — | — |
| BJU 目标算术/对齐/range-canon token | **datapath + 判定 token + `link_value` 元数据 + `link_we` 预留** | — | guard 谓词读取/假不写门控；link 物理写回 | — | **最终 cause/mtval/CSR + canonical 位级定稿** |
| ROB PC 恢复 | **NWISA sideband + MMT 查询，`cur_pc=bundle_pc`，同 macro 不递增** | Macro/µop ROB 拆分 | — | — | — |
| trap/fault 返回点元数据 | **fault=`bundle_pc`；trap=next bundle entry（CF taken 目标或 pc+len）；导出内部 byte PC 信号** | trap/fault 执行二分/投递选择；中断 bundle 边界采样 | — | — | **EPC/mtval CSR 写、cause 映射、trap 投递** |
| 取指异常旁带 | BFI `EXC_CLASS 1/2/3` 协议贯穿（D2 拥有语义） | — | — | — | 最终 C910 cause↔EXC_CLASS 对齐 |
| `fault_slot/first/last/group_seq` | per-µop sideband 传输（D4 已产） | 聚合/min fault_slot 仲裁 | — | — | 返回点/异常槽语义 |
| 预测 | hint-only 接口冻结；可选实现 | — | — | — | — |
| 完整 isa_meta 核心 + 512-bit raw sidecar | Pass 3 写静态 5 字段、其余零填；**不写 sidecar** | **原地补全 + sidecar** | — | — | — |

### 1.3 冻结输入与 nil 布局（一字节不改）

- `uisa_spec.py` / `uisa_defs.v` 冻结视图：默认 170-bit luop / 49-bit macro_t；
  `UISA_SHADOW` 162/47；`UISA_NWISA_PROFILE` 202/49；P2X 57 / P2BX 84；
  `ISA_META_CORE_FIELDS` 99-bit 布局（`bundle_pc(64) bundle_len(7) fmt(6)
  fault_slot(4) exception_class(6) exception_valid(1) dlc_rule(5) cf_kind(4)
  trap_present(1) privileged(1)`，LSB-first）`[ADJ Q3][RECON §3.3]`。
- `macro_t` 保持 49-bit（NWISA）/47-bit（shadow）；**不新增**
  `pc/sequential_pc/context_id/fetch_tag` 字段、不新开 PC profile；
  `macro_t.pc_off` 恒 0/legacy 镜像 `[ADJ Q3][ADJ Q8]`。
- `context_id/fetch_tag` **deferred**：无字段、无接口承诺；MMT schema 预留未来
  扩展（不在 Pass 3 冻结表内）`[ADJ Q3]`。
- 既有 D2/D3/D4 独立链语义冻结：D4 `macro_t`/uop 映射字段与 golden 语义不变
  `[ADJ Q13]`；Pass 3 只允许对 D4 发射加**加法式元数据旁路端口**（§5.2）。

### 1.4 默认 RV64 netlist bit-identical 硬不变量（一票否决）

- **默认配置（无任何 NWISA define）几何/行为/展开 token 逐位不变**
  `[ADJ Q7][DEC §1.2][README §8]`。证明方式采用 Pass 2 先例：**token identity
  + 行为回归**（不要求综合/形式等价）`[ADJ Q13][P2D-B3-REPORT §3.8]`。
- **允许的 A+C 混合机制** `[ADJ Q7]`：
  1. vendor 内 `ifdef NWISA_FRONTEND` **加法分支**；**端口声明亦必须在 ifdef 内**
     （禁止默认端口列表/几何改变）；
  2. 新 `core/rtl/ct_nwisa_*` 模块在 NWISA 构建实例化/替换旧实例（ifdef mux）；
  3. NWISA ifdef 分支内 `PC_W` 等参数化模块（默认 legacy 参数/例化不变）。
- **禁止** `[ADJ Q7]`：改变默认共享布局（IR/IS/ROB/BIQ/pcfifo/ID 字域/端口）；
  接受“行为等价”豁免代替 bit-identical；删除/停用默认路径的 legacy 信号；
  在默认连接中直通 NWISA 新逻辑（必须 ifdef 门控）。
- **build define 单一构建门** `[ADJ Q7]`：vendor 侧只用 `NWISA_FRONTEND`；
  NWISA C910 构建**同时**定义 `UISA_NWISA_PROFILE`；**不新增 per-lane
  define**；`NWISA_FRONTEND` 不得与 `UISA_SHADOW` 组合；`NWISA_FRONTEND`
  必须与 `UISA_NWISA_PROFILE` 同时出现（否则构建断言失败/不编译）。详细矩阵
  见 §10.1。
- **释放/CI 门**：每 RTL lane 硬门 + P3-E 收口硬门见 §10/§11。

---

## 2. 术语与 PC 模型

### 2.1 byte PC 权威表示与 `PC_W`

- **byte PC 为 NWISA 架构/接口权威表示**；`PC_W` 参数默认 **40**、取值域
  **40..64**（编译期参数，v1 交付 40-bit 实现）`[ADJ Q2][DEC §8.1]`。
  bundle 起始 PC（bundle entry）必须 **4B 对齐**：`bundle_pc[1:0] == 2'b00`
  `[ADJ Q2][DEC §2.1/§8.1]`。
- **C910 物理事实（legacy 承载，不改写）** `[RECON §2.1][ADJ Q2][ADJ C7]`：
  `ct_ifu_pcgen` 外部 `PC_WIDTH=40` byte PC，内部 `if_pc[38:0]` 为 39-bit
  halfword 地址；ID/IR 低位段 `IR_PC[167:153]` 为 **15-bit**（勘误 C7，非
  14-bit）；ROB `pc_offset[2:0]` 为 halfword；BJU halfword 加。**halfword PC
  仅为 C910 legacy 物理表示**。
- **边界转换公式（仅在 ifdef 适配层）** `[ADJ Q2]`：
  - `byte→half`：`half_pc = byte_pc[PC_W-1:1]`（bundle aligned 时 low2=0，
    无 bit0 丢失；对 v1 `PC_W=40`：`half[38:0] = byte_pc[39:1]`）。
  - `half→byte`：`byte_pc = {half_pc, 1'b0}`（低位补 0；half_pc 的 bit0 成为
    byte bit1）。C910 2B 对齐 halfword 源（half_pc[0]=1）得到 `byte[1]=1` →
    **非 4B 对齐** → tap/wrapper 产生 `FETCH_MISALIGNED` frame，**不得**截成
    halfword 丢弃 bit1 `[ADJ Q2][ADJ Q12]`。
  - **禁止**在 NWISA 内部（FAB/framer/DBR/D4 emit/MMT/pcfifo/BJU NWISA 臂/
    ROB sideband/返回点/BIQ 视图/预测 adapter）出现 halfword 域运算或 halfword
    路径项；halfword 转换只允许出现在 `ct_nwisa_ifu_tap` / redirect adapter /
    `ct_ifu_top` 内的 ifdef 适配点。
- **v1 不宽化 vendor**：不把 vendor pcgen/ROB/BJU 全链改成 64-bit；`PC_W`
  在所有 NWISA 新模块/接口/字段全程参数化，不写死 15/40-bit；
  `bundle_pc` 在 MMT/isa_meta 中以 **64-bit 冻结存储**（§3.2；
  `ISA_META_CORE_FIELDS` 同名同宽 64，非 `PC_W` 宽）；Pass 3 v1 由
  `head_pc[PC_W-1:0]` **零扩展**写入
  `{ {(64-PC_W){1'b0}}, head_pc[PC_W-1:0] }`（非符号扩展），高 `64-PC_W` 位
  断言为 0；读口切片 `[PC_W-1:0]`；`PC_W>40` 未来在同一字段高位有效、零重排
  schema；64-bit 全链留终局 `[ADJ Q2][ADJ Q3][ADJ §6.1 A2]`。

### 2.2 NWISA 语义量（全在 byte 域定义）

| 量 | 定义/公式 | 溯源 |
|---|---|---|
| `bundle_pc` | bundle 起始 byte PC（`PC_W` 位，low2=0）；MMT/pcfifo/BIQ/ROB 权威值 | `[ADJ Q2][ADJ Q3][ADJ Q8]` |
| `bundle_len` | 7-bit byte 长度（8..64；0= DLC-01/fetch header 未知特例）；权威源 = `macro_t.inst_len`，与 MMT/pcfifo/BIQ 相等断言 | `[ADJ Q3][ADJ Q8][DEC §6.3]` |
| `sequential_pc` / `next_bundle_pc`（非 CF） | **派生不存储**：`bundle_pc + bundle_len`（`PC_W` 位 byte 加，模 `2^PC_W`） | `[ADJ Q3][ADJ Q8]` |
| direct CF offset | `imm[31:0]` 有符号 byte 偏移；`target = bundle_pc + sext32(imm)`（全宽 byte 加） | `[ADJ Q11][DEC §8.1]` |
| indirect/ret target | `src0[63:0]` 完整 64-bit 值（不截断） | `[ADJ Q2][ADJ Q11]` |
| CF taken target | BJU 解析的 `next_bundle_pc`（见 §7） | `[ADJ Q5][ADJ Q8]` |
| call link | `link_value = bundle_pc + bundle_len`（`PC_W` 位 byte 加） | `[ADJ Q5][ADJ Q11]` |
| fault 返回点 | `bundle_pc`（重执行 bundle 入口） | `[ADJ Q5]` |
| trap 返回点 | `next_bundle_pc`：CF bundle taken→分支目标，否则 `bundle_pc+bundle_len` | `[ADJ Q5]` |
| 取指对齐检查 | bundle PC / redirect / target `low2!=0` → `FETCH_MISALIGNED` | `[ADJ Q2][ADJ Q12]` |

- **非 4B 对齐处理**：`bf_pc/bf_redirect_pc[1:0]=0` 强制于 tap/wrapper/framer
  （D2 契约）；BJU 目标 `low2!=0` → `TGT_MISALIGNED`（§7）；任何非 4B 重定向/
  取指 PC → `FETCH_MISALIGNED`（§7.2）。
- **legacy 信号不动清单**（默认路径保持原语义/位宽）：
  `iu_ifu_chgflw_pc[62:0]`、`rtu_ifu_chgflw_pc[38:0]`、`ifu_rtu_cur_pc[38:0]`、
  `ifu_mmu_va[62:0]`、`ID_PC[63:49]`、`IR_PC[167:153]`、`IS_LSU_PC[199:185]`、
  `ROB.pc_offset[2:0]`、`IR_LENGTH`(1-bit)、`IS_PCFIFO/PCALL/RTS`、
  `BIQ_PCALL/RTS/LENGTH/OPCODE`、`rtu_cp0_epc/mtval[63:0]`、
  `ct_ifu_pcgen` 内部 halfword、`ct_idu_rf_pipe2_decd`/`p2map`/`p2det`。
  `[ADJ Q2][ADJ Q7][ADJ Q8][ADJ Q10]`

---

## 3. 元数据载体：MMT 与 sideband

### 3.1 `macro_t` 载体（冻结，49-bit）

- `macro_t` 字段/宽度/位号沿用 `[DEC §6.3]` / `uisa_defs.v`：
  `pc_off[14:0]`（NWISA 恒 0 legacy 镜像）、`inst_len[21:15]`（7-bit，decode/emit
  权威）、`exception_class[27:22]`、`exception_valid[28]`、`serial_before[29]`、
  `serial_after[30]`、`privileged[31]`、`assist[32]`、`restartable[33]`、
  `commit_kind[36:34]`、`control_flow_kind[40:37]`、`isa_meta_ref[48:41]`。
- **Pass 3 不改 `macro_t` 布局**；`inst_len` 为 MMT `bundle_len` 相等断言权威；
  `control_flow_kind` 为 MMT/pcfifo/BIQ `cf_kind` 相等断言权威；
  `commit_kind[2:0]` 唯一权威 = `macro_t.commit_kind`（§5.3）：
  - NWISA 恒 `GROUP(1)`；Pass 3 在 D4 egress 断言每个 NWISA
    `macro_t.commit_kind == GROUP(1)`；
  - per-µop sideband 可选 3-bit 镜像（非必需；若实现须 == `macro_t`）；
  - 冻结的 MMT/isa_meta core（99-bit）、pcfifo entry/pop、BIQ 81-bit 视图
    字段表**不新增** `commit_kind`；Pass 4 GROUP gating 从 `macro_t`/常量
    GROUP 取得；未来若需非 GROUP NWISA 宏，另升 uISA/isa_meta 契约加法扩字段
    `[ADJ §6.1 A1][ADJ §6.2 OQ-P3-1]`。
- `macro_t` 在 egress packet 中每槽逐位复制所属 bundle（D4 已实现/C5）。

### 3.2 Macro Meta Table（MMT）冻结 schema

- **索引**：`isa_meta_ref[7:0]` = `macro_t.isa_meta_ref`；`ref=0` 保留无效/无
  表项（兼容 RV64）；有效 `1..255`；MMT 深度参数 `MMT_DEPTH`，默认 **64**，
  参数范围 `32..255`（硬顶 255=8-bit ref 上限；推荐 32/64/128 二的幂；在飞宏
  超上限必须反压；>255 须未来升版扩宽） `[ADJ Q3][DEC §6.11][ADJ §6.1 A11①]`。
- **entry 字段布局冻结 = `isa_meta` 核心记录同名同宽同序（99 bit，LSB-first）**
  `[ADJ Q3][DEC §6.11][uisa_spec.py ISA_META_CORE_FIELDS]`：

| 位段 | 字段 | 宽 | Pass 3 填充 | 语义/来源 |
|---|---|---:|---|---|
| `[63:0]` | `bundle_pc` | 64 | **写**（`{ {(64-PC_W){1'b0}}, head_pc }` 零扩展；高 `64-PC_W` 位断言 0） | DBR `bundle_pc` / D4 `head_pc` |
| `[70:64]` | `bundle_len` | 7 | **写**（= `macro_t.inst_len`） | DBR `len_bytes` |
| `[76:71]` | `fmt` | 6 | **写** | DBR `fmt` / D4 `head_fmt` |
| `[80:77]` | `fault_slot` | 4 | **0 预填**（Pass 4 owned） | 返回点/mtval 槽（Pass 4 填） |
| `[86:81]` | `exception_class` | 6 | **0 预填**（Pass 4 owned；Pass 3 占位异常类在 `macro_t`） | EXC_CLASS（Pass 4 填） |
| `[87]` | `exception_valid` | 1 | **0 预填**（Pass 4 owned） | （Pass 4 填） |
| `[92:88]` | `dlc_rule` | 5 | **0 预填**（Pass 4 owned） | 0=无/1..23 DLC（Pass 4 填） |
| `[96:93]` | `cf_kind` | 4 | **写**（= `macro_t.control_flow_kind`） | §1.1 冻结 CF_KIND 值 |
| `[97]` | `trap_present` | 1 | **写** | bundle 含 syscall/ebreak（§5.2 派生） |
| `[98]` | `privileged` | 1 | **0 预填**（Pass 4/7 owned） | 特权汇总（Pass 4 填） |

- **Pass 3 零填/Pass 4 原地补全契约（零重构保证）** `[ADJ Q3][ADJ C8]`：
  Pass 3 只需在宏形成（`isa_meta_ref` 分配/首 µop 发射前）写入
  `bundle_pc/bundle_len/fmt/cf_kind/trap_present` 五项，其余五字段置 0；
  **特别确认（OQ-P3-11）**：Pass 3 的 MMT `exception_class/exception_valid/
  fault_slot` 保持 0 预填；illegal/取指占位的权威异常类在
  `macro_t.exception_class/exception_valid`；消费者与真实 splice 冒烟读
  `macro_t` 而非 MMT exception（Pass 3 不得同步写 MMT exception）；
  每 µop `fault_slot` 走 sideband（§3.3）。Pass 4 在同一 entry/同一 `ref` 上
  原地写其余字段并新增 raw sidecar（同 ref），**无需重排、无需改 `ref` 语义、
  无需改读写接口**；`context_id/fetch_tag` 不在 Pass 3 schema 内，Pass 4+ 若需
  扩展须另升版 `[ADJ §6.2 OQ-P3-11]`。
- **`sequential_pc`** 恒派生 `bundle_pc + bundle_len`，**不存储** `[ADJ Q3]`。
- **分配/释放/反压** `[ADJ Q3][DEC §6.11 R2-S6][ADJ §6.1 A11④]`：
  - 分配点 = NWISA 宏形成（D4 `ct_nwisa_uop_emit` 装载 DBQ 头进入展开窗口之前，
    即该 bundle 首 µop 发射前）；接口 = 既有 R2-S6 `meta_alloc_req/gnt/ref`；
  - 表满/无空闲 ref → `meta_alloc_gnt=0`，反压停发，**禁止重用未释放 ref**；
  - **中心化 allocator/manager 拥有释放**：
    - 正常释放 = ROB/RTU `last` piece 退休释放对应 `ref`；
    - **flush/cancel**：canonical NWISA flush 输入 allocator，在 flush 当拍/
      边沿**原子释放全部已分配且未释放的 ref**（含 D4 展开窗口/µop queue/DBQ、
      ID/IR/IS 队列、ROB 在飞），并清 sideband valid；**禁止仅依赖 ROB 逐条
      枚举**；flush 优先，flush 拍禁止 alloc/write；
    - Pass 4 仅替换“正常释放源”为 Macro ROB 释放，中心化 allocator 接口/
      字段不变；
  - 断言：flush 后 `live_ref_count==0`（0 live after flush）、无泄漏、无重复
    释放、无未分配释放、重用前必须已写不再改写（no double-free / no rewrite
    before reuse）；所有未被释放的 `ref` 禁止再分配；写 `ref=0`/读未分配 ref
    为断言违例 `[ADJ §6.1 A11④][ADJ §6.2 OQ-P3-12]`。
- **读写端口（逻辑冻结，实现自由保留）** `[ADJ §6.1 A11③][ADJ §4-3]`：
  - 逻辑读口需求：**3 退休槽 + 1 BJU/commit**（每拍最多 4 次冷读，逻辑端口
    `mmt_rd_ref[4×8]`/`mmt_rd_data[4×99]`）；写口 1 个（宏形成时一次写 5 字段；
    Pass 4 增加原地补全写口语义不变）；
  - 实现可选共享冷表多口，或 per-ROB inline 镜像 + 相等断言；若选镜像：镜像
    字段（`bundle_pc/len/cf_kind`）须在写拍/读拍与共享 MMT 逐位断言一致，
    flush 释放以共享 allocator allocated-set 为准（不依赖镜像存在）；
  - **M4 前报告义务**：P3-C 须在 M4 前报告选定实现、读口数量、时序/面积粗评
    及镜像一致证明 `[ADJ §6.3-5]`。
- **MMT 断言（RTL environ/硬门）**：
  1. `macro_t.inst_len == MMT[ref].bundle_len`（发射首槽时）；
  2. 所有 piece 共享同一 `isa_meta_ref`、同一 `bundle_pc`、同一 `bundle_len`；
  3. `MMT[ref].cf_kind == macro_t.control_flow_kind`；
  4. `trap_present` ⇒ `cf_kind==TRAP` 或存在合法 CF+trap 组合（CF 优先规则见
     `[DEC §8.2]`，不得误判）；
  5. `mmt_wr_en` 仅对 `ref∈1..MMT_DEPTH`（或完全空闲 ref）且每 ref 在 Pass 3
     生命周期内只写一次（Pass 4 补全例外）；未释放禁止复用；
  6. 读 `ref==0` 或未分配项为违例（返回确定性 0 并计数）；
  7. **MMT `bundle_pc[63:PC_W]` 高位断言为 0（v1 零扩展写入）**
     `[ADJ §6.1 A2]`。

### 3.3 Per-µop NWISA sideband（ID→IR→IS→ROB）

- **字段/宽度冻结（NWISA 最小 sideband = 26 bit）** `[ADJ Q8][ADJ Q1][D-A-FREE]`：

| 字段 | 宽 | 语义 | 生成 | 消费 |
|---|---:|---|---|---|
| `isa_meta_ref` | 8 | MMT 索引（同 macro_t） | D4 egress sideband → ID/IR | IS/ROB/pcfifo create/BJU 读 |
| `group_seq` | 6 | macro 内 piece 序号（0..N-1，D4 已产） | D4 `logical_uop_t[179:174]` | IS/ROB（Pass 4 聚合） |
| `first` | 1 | macro 首 piece | D4 `[180]` | IS/ROB/pcfifo create |
| `last` | 1 | macro 尾 piece | D4 `[181]` | IS/ROB（释放 placeholder）/返回点 |
| `fault_slot` | 4 | 父 canonical op 槽（Pass 4 防返工） | D4 `[201:198]` | IS/ROB（Pass 4 仲裁） |
| `pcfifo_vld` | 1 | 本 macro 有 CF/pcfifo 条目 | D4 egress/宏形成（先于首 µop） | ROB（CF bundle 读/释放） |
| `pcfifo_id` | 5 | pcfifo 条目索引（§6；固定 5-bit 对齐 `PCF_DEPTH=32`） | D4 egress/宏形成（pcfifo `create_idx` 最终值） | BJU/ROB 读/pop |

- **可选镜像** `[D-A-FREE][ADJ §6.1 A1]`：实现可在 sideband 内联
  `bundle_len[6:0]`、`cf_kind[3:0]` 作为镜像以减少 MMT 读，但必须与
  `MMT[ref]` 逐位断言相等；可选 `commit_kind[2:0]` 镜像（非必需；若实现须
  == `macro_t.commit_kind`）；缺省允许只存上表 26 bit 核心，由 MMT 查询供给。
- **流向与生成/消费（含 pcfifo 创建/id 时序 6.3-1）**：
  - **CF 宏 pcfifo 条目创建与 id 分配在 NWISA 宏形成/egress（首 µop 发射前）
    完成**：`pcfifo_vld/id` 在 ID→IR sideband 写出时已是最终值，并与 pcfifo
    create 输出 `create_idx` 相等断言；IS/ROB **不得事后改写** `pcfifo_id`；
  - **egress gating**：CF 宏发射/包构建受 pcfifo `create_ready` 反压门控
    （同拍最多接受 2 个 CF create；其余留队列/拆包，不丢不重）；非 CF 宏不占
    pcfifo 条目；
  - 生成：D4 egress packet（`pkt_luop/pkt_macro_t/pkt_meta`）→ P3-C ID 边界
    装配 sideband，随每 slot 进入 IR/IS/ROB；
  - ID/IR/IS：sideband 随槽寄存器/搬运（与 legacy 信号并行、同写使能）；
  - ROB：NWISA sideband 独立数组（64 entry × 26 bit），不改 legacy 40-bit
    entry 几何；`pcfifo_vld/id` 供 CF bundle 退休读 `next_pc`/释放；
  - 默认 RV64 路径不实例化/不携带（ifdef） `[ADJ §6.3-1]`。
- **全 macro 相等断言** `[ADJ Q8][ADJ C4]`：同一 macro 的所有 piece
  （含 D4 展开 ≤52、跨拍 continuation）断言同 `isa_meta_ref`/`bundle_pc`/
  `bundle_len`；`group_seq` 稠密 `0..N-1`，恰一 `first`/`last`；非法/取指
  占位 macro 为单 piece（`first=last=1,group_seq=0,fault_slot=0`）。

### 3.4 ROB PC 恢复与返回点（NWISA 路径）

- **禁用项** `[ADJ Q8]`：NWISA 路径**禁止**使用 `IR_LENGTH`、`IR_SPLIT`、
  3-bit halfword `pc_offset[2:0]`、ROB `addend0+addend1` 累加链、BJU
  `+{length,!length}`(+2/+4) 作为 PC 恢复来源；默认 RV64 路径一字节不改。
- **cur_pc**：同一 bundle 的**每个** µop/piece 退休 `cur_pc = MMT[ref].bundle_pc`
  （**不递增**、不跨 entry 加） `[ADJ Q8]`。
- **next_bundle_pc**：macro 级；CF bundle = pcfifo 由 BJU 解析写回的 `next_pc`
  （taken 目标或 `bundle_pc+bundle_len`）；非 CF = `bundle_pc+bundle_len`；
  ROB 仅在 `last==1` 的 piece 使用该 `next_bundle_pc` 作为架构下一入口；
  非 last piece 的 "next" 不构成架构 fallthrough（可复用 `bundle_pc`/don't-care，
  但禁止据此推进 PC 累加器） `[ADJ Q8][ADJ Q5]`。
- **退休 3 槽 PC**：slot0/1/2 的 NWISA `cur_pc` 均按各自 entry 的 sideband
  `ref` 查 `MMT.bundle_pc`（3 独立读口）；不再用前一条 `pc_offset` 步进。
- **异常/陷阱返回点** `[ADJ Q5][ADJ C5]`：
  - fault（含取指异常/非法/执行 fault）返回点 = `bundle_pc`（重执行入口）；
  - trap（syscall/ebreak，legal bundle 的 `MMT.trap_present=1`）=
    `next_bundle_pc`（CF bundle taken→分支目标，否则 `bundle_pc+bundle_len`）；
    illegal/fetch-exc 占位 bundle `MMT.trap_present=0`；
  - 中断只在 macro 边界采样（Pass 4）；Pass 3 暴露 `first/last/ref/PC/len`
    元数据，不实现采样点；
  - Pass 3 提供内部本次 `PC_W`-bit byte PC 返回点信号（`nwisa_fault_pc`/
    `nwisa_trap_pc`/`nwisa_next_pc`）给 Pass 7；**不修改** `rtu_cp0_epc/mtval`
    默认输出格式/位宽语义 `[ADJ C5]`。

---

## 4. D4 → Pass 3 接口与最小侵入集成

### 4.1 D4 现状（事实锚点）

- `ct_nwisa_uop_map.v`（纯组合）：输入 `len/illegal/fetch_exc/real_op_count/COR/
  isa_meta_ref/macro_ref`，输出 `macro_t[48:0]/uops_flat[64×202]/n_pieces/
  n_scratch/n_gt64`；**无 `PC_W`/`bundle_pc/fmt/trap_present` 输出**
  `[RECON §0.5/§3.4][ct_nwisa_uop_map.v:28-39]`。
- `ct_nwisa_uop_emit.v`（`PC_W` 参数默认 40）：DBQ 存完整 DBR（含 `dbr_bundle_pc/
  len/fmt/...` + COR）；`meta_alloc_req` 在展开窗口空且 DBQ 非空时拉高，仅
  `meta_alloc_gnt=1` 才装载 DBQ 头并写 `macro_t.isa_meta_ref=meta_alloc_ref`
  （首 µop 发射前）`[NWDEC-D4-REPORT §1.5]`。当前 `head_pc/head_fmt/
  head_dlc_rule` 被 `_unused_map` 丢弃、不输出；`pkt_macro_t` 49-bit 无 PC；
  `pkt_luop` 4-slot 202-bit 不含 PC（imm 含分支偏移等）；无 `trap_present`。
  `[ct_nwisa_uop_emit.v:150-176,259-283]`
- D4 的 `isa_meta_ref` 分配点与 `load_cond` 内部信号是 MMT 写入的天然时机：
  `load_cond = (~flush) & (exp_rem==0) & (dbq_count!=0) & meta_alloc_gnt &
  ~m_n_gt64`，该拍 `head_pc/head_len(head_len)/head_fmt` 与 `m_macro_t`
  （含 `control_flow_kind`）均已可获得 `[ct_nwisa_uop_emit.v:176-179,121-126]`。

### 4.2 冻结主选：加法式 D4 元数据端口（A3 批准）

> `[ADJ §6.1 A3][ADJ §6.2 OQ-P3-3]`：本契约原 STOP-A3 主选（加法式 D4 端口）
> 获 oracle 批准并冻结；DBQ 镜像备选**不采用/已否决**（若必须避免改 D4
> 端口须另案 oracle）。

- **不改** `ct_nwisa_uop_map` 的 `macro_t`/`uops_flat`/`n_pieces` 语义与
  `ct_nwisa_uop_emit` 既有输出（`pkt_*`/DBQ 握手/计数）——D4 golden/selfcheck
  语义零变化 `[ADJ Q13]`。

  `ct_nwisa_uop_map` 新增（组合、纯加法）：
  ```
  output             trap_present
  ```
  `trap_present` 语义冻结：
  - **仅** legal 且 **非 fetch-exc** bundle：`!illegal && !fetch_exc_vld &&
    OR_{i < real_op_count, COR[i].form==0}(COR[i].opcode ∈ syscall/ebreak)`；
  - `illegal` 或 `fetch_exc_vld` bundle **强制 0**；
  - opcode 匹配表与 D1/D3 golden 同源**单一事实源**（不得手写第二表）
    `[ADJ §6.1 A3][ADJ §6.3-2]`。

  `ct_nwisa_uop_emit` 新增（纯加法观测端口，旧端口/值不变）：
  ```
  // Macro meta write tap (valid the cycle the DBQ head is consumed into expansion)
  output             meta_wr_en,        // == load_cond (pre-edge qualify; only with meta_alloc_gnt)
  output [7:0]       meta_wr_ref,       // == meta_alloc_ref
  output [PC_W-1:0]  meta_bundle_pc,    // == head_pc
  output [6:0]       meta_bundle_len,   // == head_len (== DBR len_bytes)
  output [5:0]       meta_fmt,          // == head_fmt
  output [3:0]       meta_cf_kind,      // == m_macro_t.control_flow_kind
  output             meta_trap_present  // == m_trap_present (from map)
  ```
  约束/时序/断言冻结 `[ADJ §6.1 A3][ADJ §6.3-2]`：
  - `meta_wr_en == load_cond`，且仅当 `meta_alloc_gnt`（无 grant 不写）；
  - `meta_wr_ref == meta_alloc_ref`；`meta_bundle_pc == head_pc`；
    `meta_bundle_len == head_len`；`meta_fmt == head_fmt`；
    `meta_cf_kind == m_macro_t[`UISA_MACRO_CONTROL_FLOW_KIND]`；
    `meta_trap_present == m_trap_present`；
  - MMT manager 在 `meta_wr_en` 拍时钟沿写入
    `MMT[meta_wr_ref] = { { {(64-PC_W){1'b0}}, meta_bundle_pc }, meta_bundle_len,
    meta_fmt, 0(fault_slot), 0(exception_class), 0(exception_valid),
    0(dlc_rule), meta_cf_kind, meta_trap_present, 0(privileged) }`；
  - **先后断言**：MMT 写发生在 `load_cond` 时钟沿，首 µop 最早下一拍由 egress
    packet 输出 → **首 µop 发射前 MMT 已可读**；
  - 断言 `meta_wr_ref == pkt_macro_t[`UISA_MACRO_ISA_META_REF]`（首槽）且
    `meta_bundle_len == macro_t.inst_len`；
  - D4 TB 更新连线并重跑 selfcheck（旧 golden 期望不变）
    `[ADJ §6.1 A3]`。
- **备选（已否决）**：DBQ 镜像旁路 + 首槽补写 `cf_kind` 方案不采用（不能保证
  首 µop 发射前 MMT 完整）；如有必要避免 D4 端口改动须另案 oracle。
- **bundle PC 源**：新增端口取自 `head_pc`（D3→emit DBQ 中已存在，零扩展写入
  64-bit MMT），不由 `macro_t.pc_off`（恒 0）推导。
- **pmap/BIQ 视图 emission**：NWISA BIQ 视图由 P3-C 在 ID/IS 边界从
  `pkt_luop`（canonical 202-bit）+ sideband（`pkt_macro_t`/ref/`cf_kind`）打包
  生成，**不经过 `ct_idu_uop_p2map.v`**（§7.1）；p2map 保留默认 RV64 不删不改
  `[ADJ Q9][ADJ Q10]`。
- **D4→ROB/MMT ref 生命周期**：D4 只发 `req/gnt/ref`；MMT/allocator 在 P3-C
  提供（§3.2）；正常释放输入来自 ROB last-piece retire，flush 由中心化
  allocator 原子释放全部在飞 ref（§3.2/§5.2）；Pass 4 仅替换正常释放源，
  接口不变。

---

## 5. 逐 µop sideband 流转与 ID/IR/IS/ROB 契约

### 5.1 字段流/端口（ifdef `NWISA_FRONTEND`）

- NWISA 构建下，ID/IR/IS/ROB 新增**并行 sideband 总线**（不改变 legacy
  IR 178-bit / IS 271-bit / ROB 40-bit entry 几何/位域）：
  - ID→IR：`nwisa_sb_id[4×26]`（4 slot）+ 写使能与 legacy IR 槽同拍；
  - IR→IS：`nwisa_sb_ir[4×26]`；
  - IS→ROB：`nwisa_sb_is[4×26]`（随 ROB 创建写 26-bit 独立数组）；
  - ROB 读：每退休槽 26-bit + `ref → MMT` 查 `bundle_pc`；`pcfifo_vld/id`
    用于 pcfifo pop（§6）。
  - 26-bit 字段位布局（LSB-first，冻结）：
    `[7:0]=isa_meta_ref, [13:8]=group_seq, [14]=first, [15]=last,
    [19:16]=fault_slot, [20]=pcfifo_vld, [25:21]=pcfifo_id`。
- **legacy 信号保留**：默认路径下上述端口/寄存器不存在（ifdef 外零改动）；
  NWISA 构建可保留 legacy 信号用于调试但不作为 PC/len/CF 权威（断言其不被
  NWISA PC 恢复消费）。
- **ID/IR/IS 槽映射**：D4 egress 4-slot packet → ID/IR/IS 槽；每个 slot 的
  `isa_meta_ref` 来自同槽 `macro_t.isa_meta_ref`；`group_seq/first/last/
  fault_slot` 从 `pkt_luop` 对应字段拷贝（`UISA_LUOP_GROUP_SEQ/FIRST/LAST/
  FAULT_SLOT`）`[DEC §6.4]`。
- **pcfifo 创建/id 时序（6.3-1）** `[ADJ §6.3-1]`：CF 宏的 pcfifo 条目创建与
  id 分配在 NWISA 宏形成/egress（首 µop 发射前）完成；`pcfifo_vld/id[4:0]`
  （固定 5-bit）在 **ID→IR sideband 写出时即最终值**，与 pcfifo create 输出
  `create_idx` 相等断言；IS/ROB 不得事后改写 `pcfifo_id`。CF 宏 emission 受
  pcfifo `create_ready` 反压门控（同拍最多接受 2 个 CF create，其余留队列/拆包，
  不丢不重）；非 CF 宏不占 pcfifo 条目。

### 5.2 ROB 元数据与 PC 恢复（NWISA）

- ROB 创建：sideband 随 legacy ROB 写使能写入独立数组；`ref` 只读 MMT。
- **退休 PC 公式**（3 槽并行）：
  - `cur_pc_i = MMT[sideband_i.isa_meta_ref].bundle_pc[PC_W-1:0]`；
  - `next_bundle_pc_i`：若 `sideband_i.last && sideband_i.pcfifo_vld` 且
    `cf_kind(pcfifo record)!=SEQ` → pcfifo 完成记录 `next_pc`；否则
    `MMT.bundle_pc + MMT.bundle_len`；
  - `trap_pc_i = next_bundle_pc_i`（`MMT.trap_present`）；`fault_pc_i = MMT.bundle_pc`。
- **释放（中心化 allocator；A11④/OQ-P3-12）** `[ADJ §6.1 A11④]`：
  - 正常释放 = ROB/RTU `last` piece 退休释放对应 `isa_meta_ref`（Pass 3
    placeholder；Pass 4 仅替换该正常释放源）；
  - **flush/cancel**：canonical NWISA flush 输入中心化 MMT allocator/manager，
    在 flush 当拍/边沿**原子释放全部已分配未释放 ref**（含 D4 展开窗口/
    DBQ/queue、ID/IR/IS 队列、ROB 在飞；**禁止仅依赖 ROB 逐条枚举**），并清
    sideband valid；flush 优先，flush 拍禁止 alloc/write；不再接受“仅
    last-piece retire + flush 组合”的宽松实现；
  - 断言：flush 后 `live_ref_count==0`、无泄漏、无重复释放、无未分配释放、
    重用前重写违例=0。
- **断言**：
  - NWISA 路径无 `pc_offset`/`IR_LENGTH` 进入 PC 公式（结构/静态审计 + 运行
    计数 `nwisa_legacy_pc_use_err=0`）；
  - 同 macro 全部 piece `cur_pc` 相等；`next_pc` 仅在 last 生效；
  - `MMT.bundle_len == macro_t.inst_len`；
  - 3 槽读 port 冲突仲裁：若同拍多槽同 ref（同 macro 多 piece），允许同值
    多读；实现需保证 3 槽独立读或镜像相等。

### 5.3 commit_kind 路径（A1 冻结）

- `commit_kind[2:0]` 唯一权威 = `macro_t.commit_kind`：随 `macro_t` 在 D4
  egress 每槽复制可见；NWISA 恒 `GROUP(1)` 断言；Pass 3 不消费、不加 ROB
  gating；Pass 4 GROUP 门控从 `macro_t`/常量 GROUP 取得 `[ADJ §6.1 A1]`。
- per-µop sideband 可选 3-bit `commit_kind` 镜像（非必需；若实现须
  == `macro_t.commit_kind`）；冻结的 MMT/isa_meta core 99-bit、pcfifo
  entry/pop、BIQ 81-bit 视图**均不新增 `commit_kind` 字段**；撤回第 1 轮
  “commit_kind 进入 MMT/pcfifo/BIQ sideband”措辞 `[ADJ §6.1 A1]
  [ADJ §6.2 OQ-P3-1]`。

---

## 6. NWISA pcfifo：`ct_nwisa_bju_pcfifo.v`

### 6.1 模块/参数/总体规则

- **新模块** `core/rtl/ct_nwisa_bju_pcfifo.v`；参数
  `PC_W`（默认 40，40..64）、**`PCF_DEPTH = 32`（Pass 3 v1 固定）**、
  **`PCF_ID_W = 5`（Pass 3 v1 固定，与 `PCF_DEPTH=32` 一致）**、
  `CHK_IDX_W=25`；NWISA 构建在 ifdef 分支实例化/替换；**不改** vendor
  `ct_iu_bju_pcfifo`/`ct_iu_bju_pcfifo_entry` 默认布局
  `[ADJ Q4][ADJ §6.1 A11②]`。
  - **不支持 `PCF_DEPTH>32`**：若未来需 >32，须把 sideband `pcfifo_id` 宽度
    参数化并升版契约（v1 冻结 5-bit）；删除原“32/64 均可”参数语言。
- **容量/带宽** `[ADJ Q4][ADJ §6.1 A11②][ADJ §6.3-1]`：
  - 深度 **32**（每 CF bundle 一条，DEC 冻结每 bundle ≤1 CF）；
  - 创建 **2 条/拍**（匹配 128b/拍两 64b bundle；同拍最多接受 2 个 CF create，
    其余留队列/拆包，不丢不重）；
  - pop ≥ **3 条/拍**（与退休 3 槽对齐）；
  - BJU 读 1 条/拍；special 读保留（1 条/拍）；
  - 满则反压 create（`create_ready=0`，不丢）；flush/cancel 原子清条目/指针。
- **创建源与创建时序** `[ADJ Q4][ADJ §6.3-1]`：来自 NWISA 宏元数据/预测
  hint；**创建与 id 分配在 NWISA 宏形成/egress（首 µop 发射前）完成**，
  由 egress 侧产生（不是 ID/IS dispatch 侧事后分配）；`pcfifo_vld/id[4:0]`
  在 ID→IR sideband 写出时即最终值并与 `create_idx` 相等断言；IS/ROB 不得
  改写；**CF 宏 emission 受 `create_ready` 反压门控**（egress 包构建/发射
  gating，≤2 create/拍，其余保留/拆包）；**非 CF 宏不占 pcfifo 条目**；
  **不依赖** vendor IFU RVC precode/BHT/`ct_ifu_pcfifo_if`。
- **pop 宽总线**：输出完整 record + 显式 `valid/cmplt/flush`；**严禁**
  legacy 48-bit 截断或丢字段 `[ADJ Q4]`。
- **索引分配**：模块内置 32-entry free-list；create 握手时分配并输出
  `create_idx`；pop/flush 释放。`pcfifo_id` **固定 5-bit**
  （`[4:0]`，对齐 `PCF_DEPTH=32` / `PCF_ID_W=5`）随 sideband 传给 BJU/ROB。  

### 6.2 Entry 字段（冻结，含静态字段 + 完成字段）

| 字段 | 宽 | 位段（LSB-first） | 说明 |
|---|---:|---|---|
| `bundle_pc` | `PC_W` | `[PC_W-1:0]` | bundle 起始 byte PC |
| `bundle_len` | 7 | `+7` | byte 长度（与 MMT/macro_t 相等） |
| `cf_kind` | 4 | `+4` | CF_KIND（§1.1） |
| `guard_vld` | 1 | `+1` | guard 谓词有效（无 guard/p0 规范化 0） |
| `guard_pred` | 5 | `+5` | 逻辑谓词索引 p0..p31（`pred_src.idx` 低 5 位；idx≥32 违例；Pass5 物理扩展参数化） |
| `bht_pred` | 1 | `+1` | guard 结果预测 hint（hint-only；== BIQ `pred_hint[0]` 断言） |
| `chk_idx` | 25 | `+25` | BHT pre/sel/VGHR 索引保留（NWISA 可置 0/预测用） |
| `macro_ref` | 8 | `+8` | == `isa_meta_ref`（同源断言） |

- 静态 record 宽 `PCF_REC_W = PC_W + 51`（v1 PC_W=40 → **91 bit**）；
  完成字段：`next_pc[PC_W-1:0]`、`taken`（1）→ +`PC_W+1`；
  显式状态：`rec_vld`、`rec_cmplt`、`rec_flush`（3）。
- **pop 输出 record 宽** `NWISA_PCF_POP_W = 2*PC_W + 55`（v1 = **135 bit**
  ≥ ADJ 要求的 79+PC_W=119）：
  `{[rec_flush, rec_cmplt, rec_vld], next_pc[PC_W-1:0], taken,
  [bundle_pc, bundle_len, cf_kind, guard_vld, guard_pred[4:0], bht_pred,
  chk_idx[24:0], macro_ref[7:0]]}`（具体位段在实现文件头冻结，映射清理见
  §6.3；pop 记录禁止任何字段被截断/丢弃）。

### 6.3 端口列表（冻结语义/命名）

```
module ct_nwisa_bju_pcfifo #(
  parameter PC_W = 40,
  parameter PCF_DEPTH = 32,      // Pass3 v1 FIXED 32; >32 requires sideband id widening + contract version bump
  parameter CHK_IDX_W = 25,
  parameter PCF_ID_W = 5         // Pass3 v1 FIXED 5 (=clog2(32))
)(
  input                     clk,
  input                     cpurst_b,
  input                     flush,        // 原子清除条目/指针/free-list

  // ---- create: up to 2/cycle from macro metadata / prediction adapter ----
  input  [1:0]              create_vld,
  output [1:0]              create_ready,
  input  [2*(PC_W+51)-1:0]  create_data,  // port i at [i*(PC_W+51) +: (PC_W+51)]
  output [2*PCF_ID_W-1:0]   create_idx,   // allocated idx per accepted port
  output [1:0]              create_idx_vld,

  // ---- BJU read port (1/cycle) + special read port retained ----
  input                     bju_rd_en,
  input  [PCF_ID_W-1:0]     bju_rd_idx,
  output                    bju_rd_vld,
  output [PC_W+51-1:0]      bju_rd_data,  // static record
  output                    bju_rd_cmplt,
  input                     special_rd_en,
  input  [PCF_ID_W-1:0]     special_rd_idx,
  output                    special_rd_vld,
  output [PC_W+51-1:0]      special_rd_data,
  output                    special_rd_cmplt,

  // ---- BJU completion writeback (EX2 resolve) ----
  input                     cmplt_vld,
  input  [PCF_ID_W-1:0]     cmplt_idx,
  input  [PC_W-1:0]         cmplt_next_pc, // taken target or bundle_pc+len
  input                     cmplt_taken,
  // optional CF-result wide export hook (metadata to ROB/Pass5); record fields
  output [PC_W-1:0]         mon_bundle_pc, // observability of last read (debug)
  output                    mon_cmplt_guard_pred_vld, // debug/assertion

  // ---- pop: up to 3/cycle (retire slots) ----
  input  [2:0]              pop_vld,
  input  [3*PCF_ID_W-1:0]   pop_idx,      // packed per slot
  output [2:0]              pop_pop_vld,  // accepted/pop result valid
  output [3*NWISA_PCF_POP_W-1:0] pop_data,// pop record per slot (§6.2)
  output                    full
);
```

- 端口语义/契约约束：
  1. `create_vld && create_ready` 在同一上升沿为成交；`create_ready=0` 时
     producer 必须保持 `create_data` 稳定；**不得丢失**；
  2. create 与 pop 同拍：若 capacity 允许（含 pop 释放）必须不丢；`full`
     输出反映实际占用；满反压 dispatch/emit；
  3. BJU 读返回条目静态字段 + `cmplt` 标志；BJU 在完成拍通过 `cmplt_*` 写
     `next_pc/taken` 并置 `cmplt=1`；
  4. pop 返回完整 record（含完成字段与显式 `rec_vld/rec_cmplt/rec_flush`）；
     pop 后释放条目（Pass 3 placeholder）；对不存在/已释放 idx 的 pop 为
     断言违例（返回确定性 0 + 计数）；
  5. `flush` 当拍：组合门控 create/pop 接收为 0（或按实现定义明示），
     时钟沿原子清全部 `vld/cmplt` 与 free-list；flush 后首拍可用全部槽；
     `rec_flush` 标记在 flush 同拍被取消条目（对已发 pop 的可见性）；
  6. special 读保留：结构等价于 legacy BJU special 读口（NWISA 可按需消费/
     断言未用）；不得破坏端口/语义；
  7. 断言：`bundle_len` 与 MMT/macro_t/BIQ 相等（环境 bound）；`macro_ref`
     有效且 !=0 且 == `isa_meta_ref`（同源断言）；`cf_kind` ∈ 冻结集合；
     create 的 `bundle_pc[1:0]==0`（CF 目标非对齐由 BJU 判定，bundle 入口
     仍对齐）；`pcfifo_id[4:0]` == 该 CF 宏 sideband 的 `pcfifo_id` == create
     输出 `create_idx`（首 µop 发射前最终值，IS/ROB 不改写）；`chk_idx[24:0]`
     保留；`guard_vld=0` 或 `guard_pred[4:0]` 合法（p0/无 guard →
     guard_vld=0，idx≥32 违例）；`bht_pred == BIQ.pred_hint[0]` 且
     `pred_hint[1]==0` `[ADJ §6.1 A10][ADJ §6.1 A11②][ADJ §6.3-1]`。
- **唤醒/pop record 显式字段**：pop_data 每个槽给出 `rec_vld/rec_cmplt/
  rec_flush` + 全 record + `next_pc/taken`；ROB 据 `rec_cmplt`/`last` 决定
  `next_bundle_pc`（§5.2），据 `rec_vld` 门控；无“48-bit 截断”。
- **公平性/顺序**：条目按分配 idx 索引（非 FIFO 顺序释放）；ROB 按程序序
  pop；模块不重排。free-list 分配须确定性（低 idx 优先或环形指针）供 TB golden
  预测（`[D-A-FREE]` 冻结为低 idx 优先）。

---

## 7. NWISA BJU 臂与 NWISA BIQ 视图

### 7.1 NWISA BIQ 视图（冻结字段/位宽，`[ADJ Q9]`）

- **载体**：NWISA 构建下独立 BIQ 视图（与 legacy 82-bit BIQ 并存/替换于
  `NWISA_FRONTEND` ifdef 构建）；不改 P2X 57 / P2BX 84 冻结布局，不改默认
  82-bit BIQ / legacy pipe2；`ct_idu_uop_p2map.v` 保留默认，**不**用于 NWISA
  臂 `[ADJ Q9][ADJ Q10]`。
- **字段/位段冻结（81 bit；tag 宽度 Pass5 参数化）**：

| 位段 | 字段 | 宽 | 语义 |
|---|---|---:|---|
| `[7:0]` | `isa_meta_ref` | 8 | = macro_t.isa_meta_ref（MMT 索引） |
| `[11:8]` | `cf_kind` | 4 | CF_KIND（§1.1） |
| `[43:12]` | `imm` | 32 | direct signed byte offset；indirect/ret 置 0/ignored |
| `[54:44]` | `src0` desc | 11 | `{vld[10], idx[9:4], class[3:0]}`（indirect/ret 目标 GPR/TEMP） |
| `[65:55]` | `dst` desc | 11 | `{vld[10], idx[9:4], class[3:0]}`（call 链接 r31 写意图） |
| `[66]` | `guard_vld` | 1 | guard 谓词有效（无 guard/guard p0 规范化 0） |
| `[71:67]` | `guard_pred` | 5 | 逻辑谓词索引 p0..p31（`pred_src.idx` 低 5 位；idx≥32 违例） |
| `[73:72]` | `pred_hint` | 2 | bit0=guard 结果预测 hint（== pcfifo `bht_pred` 相等断言）；bit1 Pass3 必须 0（断言） |
| `[80:74]` | `bundle_len` | 7 | 与 MMT/pcfifo 相等断言（v1.1a 订正：原表误写 `[80:73]`，8 位与宽 7 矛盾且与 `pred_hint[1]` 重叠；`[80:74]` 为唯一自洽读法，P3-C/P3-D 实现一致） |

- `NWISA_BIQ_W = 81`；describe bit 序与 `logical_uop_t` class/idx/vld 一致。
- 语义约束 `[ADJ Q9][DEC §8.2]`：
  - `cf_kind`：direct jmp→JMP(2)、direct call→CALL(3)、ret→RET(4)、间接
    jmp→INDIRECT_BR(9)、trap 元数据→TRAP(8)、无 CF→SEQ(0)；**不用 COND_BR**；
    guard 不改变 CF kind；
  - direct JMP/CALL：`imm[31:0]` 为 signed byte 偏移（全宽），`src0` vld=0；
  - indirect/ret：`imm=0/ignored`，目标 `src0` 描述符（GPR/TEMP；ret 按
    DEC 语义 src0=r31/GPR）；`src0` 物理 tag 解析沿 rename→RF 既有通路
    （Pass 5 `PRED_TAG_W`/preg 宽参数化加法，不重排字段）；
  - call：`dst`=INT r31 vld=1 写意图；`link_value` 由 BJU 算（§7.2），
    物理写回 Pass 5；
  - guard 信息仅 `guard_vld/guard_pred/pred_hint`；Pass 3 不读谓词；
  - **guard/pred 规范化与断言（A10/OQ-P3-8）** `[ADJ §6.1 A10]`：
    - `guard_pred[4:0]` = 逻辑谓词索引 p0..p31（`pred_src.idx` 低 5 位）；
      guard 为 p0/无 guard 时规范化 `guard_vld=0`、`guard_pred` 不使用；
      `guard_pred` 编码 idx≥32 为违例（断言拒绝）；
    - `pred_hint[1:0]`：bit0 = guard 结果预测 hint，**与 pcfifo `bht_pred`
      相等断言**；bit1 Pass 3 必须 0（**断言**）；Pass 3 不预留更宽槽位；
    - Pass 5 物理 PRED tag 用参数化加法扩展字段（`PRED_TAG_W`/新 field），
      保留逻辑字段语义/顺序、**不重排 81-bit 视图**；
  - legacy `PCALL/RTS/LENGTH/OPCODE` 在 NWISA 视图不使用（默认保留）；
    `BRCC`/legacy cond 不用；`pipe2_decd_offset[20:0]` 在 NWISA 臂不使用。
- **集成 seam**：NWISA BIQ 视图由 P3-C 在 ID/IS 边界打包（canonical
  `imm[31:0]` 取 `pkt_luop` 的 imm 字段，`src0/dst` 取 uop 操作数描述符，
  guard 取 `attributes[PREDICATED]` + `pred_src`，cf_kind 取 macro_t/MMT），
  通过 NWISA BIQ entry/sideband 进入 RF pipe2 → BJU；P3-C 写 vendor IDU
  ifdef；P3-D 的 BJU 臂直接消费该 81-bit 视图（接口冻结）。
- 默认 82-bit BIQ 与 legacy RF pipe2 在 NWISA 构建可由 ifdef 不实例化
  （非必须）；`ct_idu_rf_pipe2_decd`/p2det 源文件不删、默认保留
  `[ADJ Q10]`。

### 7.2 NWISA BJU 目标算术与判定（冻结公式） `[ADJ Q11][ADJ Q5]`

- **输入**：pcfifo 读 record（`bundle_pc/bundle_len/cf_kind/...`）、BIQ 视图
  （`imm/src0/dst/guard_vld/guard_pred/pred_hint/ref/len`）、`src0_value[63:0]`
  （rename→RF 全 64-bit 值）、`mmu_en`、Pass 3 guard stub
  `guard_taken_i`（默认常数 1 / TB override；Pass 5 接谓词读）。
- **目标公式（byte 域）**：
  - **direct（JMP/CALL，cf_kind ∈ {JMP,CALL} 且 `imm_kind` 非间接）**：
    `target_ext = sext32(imm[31:0])`（符号扩展至 `PC_W+1`）；
    `target[PC_W-1:0] = bundle_pc + target_ext[PC_W-1:0]`；
    `range_viol_direct = carry/borrow`（结果超出实现宽度 `2^PC_W` 可表示
    有符号/规范范围；具体 canonical 位规则见下）；**不做 halfword 对齐/
    不丢弃 offset bit0**；
  - **indirect/ret（cf_kind ∈ {INDIRECT_BR,RET}）**：
    `target64[63:0] = src0_value[63:0]`（**完整 64-bit 进入判定，不截断**）；
    `target[PC_W-1:0] = target64[PC_W-1:0]`；
    `range/canon_raw = target64[63:PC_W]` 保留并送入判定；
  - **untaken/fallthrough**：`next_pc = bundle_pc + bundle_len`（byte 全宽）；
  - **taken**：`next_pc = target`（direct/indirect 同上）；`taken` 输出由
    cf_kind（JMP/CALL/INDIRECT_BR/RET 无条件视为转移意图）+ Pass 5 guard
    决定；Pass 3 CF 结果元数据 `taken = (guard_stub_taken)`（JMP/CALL/
    INDIRECT_BR/RET）或 0（SEQ）；**metadata smoke 可用注入 `guard_taken`**；
  - **call link**：`link_value[PC_W-1:0] = bundle_pc + bundle_len`；
    `link_vld = (cf_kind==CALL)`；`link_dst = r31（INT idx=31/INT class，
    11-bit 描述符，来自 BIQ dst 或常量）`；`link_we` 预留 = `link_vld &
    guard_stub_taken`（Pass 3 reduction 常量=1；Pass 5 `&= guard_true`）；
    `link_value64` 的扩展位按 canonical 规则由 Pass 5/7 定，Pass 3 输出
    `link_value[PC_W-1:0]` 与断言低位一致；
  - **RET 回退**：target = src0[63:0]（`ret` 语义 src0=r31）。
- **对齐/range-canon 判定 token（ISA-neutral）与 A4 边界**
  `[ADJ Q11][ADJ §6.1 A4][ADJ §6.2 OQ-P3-4]`：
  - `tgt_misaligned = (target[1:0] != 2'b00)` → 内部 token
    `TGT_MISALIGNED`（分类映射 → `FETCH_MISALIGNED=EXC_CLASS 3`）；
  - `range_viol`（direct 溢出/越界；indirect 超出实现宽度）与
    `canon_viol`（indirect/ret 非规范扩展）合为内部 token
    `TGT_RANGE_CANON`；Pass 3 必须导出**整套 raw + 判定 + 返回点元数据**：
    - raw：`tgt_raw[63:0]`（direct 为 sext 后全宽结果，indirect 为
      `src0[63:0]`）、`tgt_impl_width = PC_W`、`tgt_hi[63:PC_W]`；
    - 判定输出：`tgt_ok`、`tgt_misaligned`、`tgt_range_viol`、
      `tgt_canon_viol`；
    - 元数据：`bundle_pc[PC_W-1:0]`、`bundle_len[6:0]`、
      `next_bundle_pc[PC_W-1:0]`、`link_value[PC_W-1:0]`、`mmu_en`；
    - provisional 分类输出：`exc_class_fetch[5:0]`
      （`TGT_MISALIGNED→3`；`TGT_RANGE_CANON→ mmu_en==0 (bare) ? 1 :
      2`）；
  - **可替换谓词接口**：canonical 谓词必须以参数化表/函数实现、可整体替换
    （v1 临时谓词：对 indirect/ret 检查 `src0[63:PC_W]` 是否为
    `target[PC_W-1]` 的合法符号/零扩展；direct 溢出/越界检测）；Pass 3
    **禁止不可替换硬编码最终 cause/CSR**；
  - **最终表归属**：最终 canonical 位级规则（40-bit 符号扩展 vs
    Sv39/Sv48 bit38）与 cause/mtval/CSR 表由 **Pass 7 契约 lane 主笔 +
    P3-A 契约 owner 联签**，在 Pass 7 实现前联合冻结；冻结后以同一表重跑
    P3 fault-token TB；Pass 3 不写 CSR/mtval `[ADJ §6.1 A4]`。
- **Pass 5 seam（Pass 3 不执行）**：guard 谓词读取/求值（`guard_taken_i`
  由常量/TB override）；`link_we` 物理写回门控（`link_we &= guard_true`）；
  BJU 架构分支执行完成/架构状态更新；Pass 3 只做目标数据通路 + 判定 token +
  CF 结果元数据 + pcfifo 完成回写。
- **CF 结果元数据（BJU 导出，冻结字段）** `[ADJ Q5][ADJ §6.1 A4]`：
  `bundle_pc[PC_W-1:0]`、`bundle_len[6:0]`、`next_bundle_pc[PC_W-1:0]`
  （taken target 或 `pc+len`）、`taken`、`cf_kind[3:0]`、`trap_present`、
  `link_vld`、`link_dst[10:0]`、`link_value[PC_W-1:0]`、`link_we`(预留)、
  `tgt_raw[63:0]/tgt_impl_width/tgt_hi[63:PC_W]`、
  `tgt_ok/tgt_misaligned/tgt_range_viol/tgt_canon_viol`、`mmu_en`、
  provisional `exc_class_fetch[5:0]`（供 Pass 7/取指异常路径）。元数据可经
  MMT/pcfifo/ROB sideband 冷读；不写 CSR/GPR。
- **pcfifo 完成回写**：BJU EX2 完成时 `cmplt_vld/cmplt_idx/cmplt_next_pc/
  cmplt_taken` 写 pcfifo（§6.3）；`cmplt_next_pc` 为 resolved
  `next_bundle_pc`（taken?target:`bundle_pc+bundle_len`）。
- **默认保留**：NWISA 路径不使用 halfword 加/`bju_br_page_fault` 40-bit 规则/
  `src0+12-bit offset`/split_short +2/+4 link；legacy 默认分支保留
  `[ADJ Q11][ADJ Q5]`。
- **时序** `[ADJ §2.6 R6]`：32-bit byte 全宽加 + 判定插入 EX1 可能加深关键
  路径；P3-D 允许流水化/寄存（不改语义），并在报告给出评估。

---

## 8. 真实 IFU splice（P3-B）：`NWISA_FRONTEND` 接线架构

### 8.1 接线总体架构 `[ADJ Q6][ADJ Q12][DEC §2.7]`

- **tap 点**：vendor IFU `ifdp→ipdp` 取指流/PC/wmask/异常 beat（`ct_ifu_top.v`
  内 `ifdp_ipdp_*` 总线，连接 `x_ct_ifu_ifdp` → `x_ct_ifu_ipdp`）
  `[RECON §2.1.1/§7.2]`。
- **NWISA 构建（`ifdef NWISA_FRONTEND`）在 `ct_ifu_top.v` 实例化**：
  1. `ct_nwisa_ifu_tap`（修正版；半字 PC/way/异常 beat/backpressure）；
  2. `ct_nwisa_bfi_wrap`（FAB+framer+BFI，D2 模块，参数 `PC_W`）；
  3. 将 `fetch_valid/data/addr/wmask/exc_vld/exc_vec` 从 tap 接 FAB；
     `fetch_ready` 反压 vendor IF/IP stall（见 §8.3）；
  4. NWISA 构建下 **vendor RVC precode / `ct_ifu_ipdecode` / `ct_ifu_ibuf` →
     ID 的 legacy 指令流 tie-off/旁路**（valid 门控/隔离），使 vendor ID 不
     接收 legacy 指令；NWISA 前端经 BFI→D2 FAB/framer→D3→D4→egress 驱动
     NWISA ID 边界（§5）；默认 RV64 构建该 ifdef 外零改动
     `[ADJ Q6][ADJ C1]`。
- **不改写**：vendor `pcgen` 内部 halfword 表示（仅 ifdef 输入适配）；RVC
  IBUF 语义不重写（NWISA 构建禁用/不使用，默认保留）`[ADJ Q6]`。
- **BFI 冻结**：`ct_nwisa_bfi_wrap` 的 BFI 端口严格按 `[DEC §2.1]`；
  `bf_pc/bf_redirect_pc[1:0]=0` 在 tap/wrapper/framer 强制
  `[ADJ Q12]`；BFI 语义（DLC-01 len=0 halt、redirect 非 4B→len=0+
  `FETCH_MISALIGNED` halt、flush 清状态）由 D2 模块拥有，Pass 3 接线不得破坏
  `[ADJ Q12]`。

### 8.2 tap 复核/修复义务（P3-B，C6） `[ADJ C6][ADJ §6.1 A7][RECON §7.4]`

P3-B **必须**逐项在真实 vendor 源码复核并在报告附 **file:line 证据 + 定向
TB** 后才能签核 splice（M3/M4 签核硬门）；复核假设在 tap 模块内部修正即可，
无需 oracle 裁决；若复核发现契约级字段/接口/语义变更须报 oracle + 契约升版
`[ADJ §6.1 A7]`：

1. `ifdp_ipdp_vpc[38:0]` 单位 = halfword 地址；`fetch_addr =
   {vpc[PC_W-2:3],4'b0000}`（16B line base byte addr）；
2. `ifdp_ipdp_h1..h8_inst_{high[13:0],low[1:0]}_way{0,1}` 拼装 16-bit
   halfword 的位序（`h1` = line 内最低地址、program order）；
3. way 选择（`ipctrl_ipdp_icache_way0_hit` / `_short` 或实际有效 way 选择
   信号与拍对齐）；
4. **异常 beat 部分掩码（A8）**：默认保守 `wmask=0000` 可接受；P3-B 必须
   复核 vendor 异常 beat/部分 word 有效信息是否可用并按需细化；**无论保守
   或精确，均须定向 TB 证明真实 splice 下异常附着到正确 bundle PC/边界**
   （line 偏移 0/4/8/12、mid-bundle、跨行、重定向、stale data 不泄漏）且
   BFI 语义不变；若保守导致错边界，必须修 tap 或提供精确部分 wmask/异常 PC
   偏移后才准签核。D2 拥有 BFI/framer halt/恢复语义；P3-D（新）真实 splice
   TB 覆盖；Pass 7 最终 cause `[ADJ §6.1 A8][ADJ Q12]`；
5. 有效/PC onehot（`ct_ifu_ifdp.v:1425` `pc[2:0]` onehot、`ifctrl_ifdp`
   beat valid 与 `ifdp_ipdp_vpc` 对齐）；
6. `fetch_ready` → vendor IF/IP stall 映射（`ifctrl_ifdp_stall`/
   `ipctrl_ipdp_stall` 或等价；`fetch_valid` 不得组合依赖 `fetch_ready`）；
7. 预测/`offset_ind_br[20:0]` 单位语义复核（若预测 adapter 实现）
   `[RECON §7.4 #5-6]`。
- 未复核/无证据前不得签核 splice（硬门）；复核结果写入 P3-B 报告并附
  file:line 证据 + 定向 TB（跨行/跨页/重定向/异常 beat/backpressure/flush）
  `[ADJ C6][ADJ §6.1 A7]`。

### 8.3 4B 对齐、重定向与取指异常 `[ADJ Q6][ADJ Q12]`

- **对齐检查在 tap/wrapper/redirect adapter**：
  - tap 由 halfword 源转 byte PC：`byte_pc = {half_pc,1'b0}`；若 `half_pc[0]=1`
    （2B 对齐）→ `byte_pc[1]=1` → 非 4B → wrapper/framer 产生 `FETCH_MISALIGNED`
    (`len=0, vec=3`) halt（D2 语义），**不截断**；
  - `bf_pc/bf_redirect_pc[1:0]` 必须 0；非 0 → framer 走 §2.4 非对齐异常路径。
- **`bf_redirect_pc` 全宽 byte PC 来源（NWISA 新总线）** `[ADJ Q6]`：
  - `nwisa_redirect_pc[PC_W-1:0]` 来自：BJU NWISA 臂目标输出
    `next_bundle_pc`（taken 转移）、RTU NWISA 返回点（trap/fault/retire
    byte PC）、异常重定向；
  - 经 `ct_nwisa_redirect_adapter`（P3-B 新模块）送 `ct_nwisa_bfi_wrap`
    的 `cf_redirect_vld/cf_redirect_pc`（+ 同拍 flush）；
  - legacy `iu_ifu_chgflw_pc[62:0]`/`rtu_ifu_chgflw_pc[38:0]` 默认语义保留；
    NWISA 构建下适配器把 byte PC 映射到 vendor pcgen 输入（仅 ifdef 输入
    适配）：`half_pc39 = byte_pc[PC_W-1:1]`（v1 PC_W=40：
    `byte_pc[39:1]`），`hi24 = 24'b0`（v1；PC_W>40 扩展留终局）；`low2!=0`
    不送 pcgen 作为合法目标而走 `FETCH_MISALIGNED` frame；
  - `bf_redirect_pc[1:0]=0` 强制；适配层断言非法重定向不进入奇 halfword。
- **取指异常路径** `[ADJ Q12][DEC §2.5][ADJ §6.1 A8]`：
  - tap 保留临时/协议映射：`acc_err→EXC_CLASS 1 (FETCH_ACCESS)`、
    `mmu_pgflt→2 (FETCH_PAGE)`、`misalign→3 (FETCH_MISALIGNED)`；
    BFI 旁带 `bf_fetch_exc_vld/vec[4:0]` 贯穿 D3（取指异常优先于格式 DLC）；
  - 异常 beat 部分掩码/向量映射由 P3-B 复核/修复真实 vendor 信号到 BFI 协议；
    默认保守 `wmask=0000` 可接受；**必须**用真实 splice 定向 TB 证明异常附着
    到正确 bundle PC/边界（line 偏移 0/4/8/12、mid-bundle、跨行、redirect、
    stale data 不泄漏）；否则阻断签核（§8.2 item4）；
  - **最终 C910 cause↔EXC_CLASS / mtval / CSR 对齐归 Pass 7**，Pass 3 不关闭
    最终映射；tap/D2 临时映射保持 BFI 协议。
- **DLC-01 halt / 不可定界/非 4B 对齐/取指异常恢复语义**：由 D2 BFI
  wrapper/framer 契约拥有；P3-B splice 不得破坏；P3-D（新）复核覆盖
  `[ADJ Q12]`；取指异常恢复后从 redirect PC 重起。
- **tap 信号表（输入）**：见 `ct_nwisa_ifu_tap.v` header 与 §8.2；P3-B 修正
  后需保持模块参数 `PC_W=40` 且支持 40..64 接口。

### 8.4 vendor touch-point 清单（P3-B 写域；全部经 generator，§10.2）

- `C910_RTL_FACTORY/gen_rtl/ifu/rtl/ct_ifu_top.v`：`ifdef NWISA_FRONTEND`
  实例化 tap/bfi_wrap/redirect adapter、tap 采样连线、`fetch_ready`→stall、
  legacy precode/ipdecode/IBUF→ID 流 tie-off、pcgen 重定向输入适配；
- 仅在 top 不可见时允许触及 `ct_ifu_ifdp.v`/`ct_ifu_ipdp.v`/`ct_ifu_pcgen.v`
  （ifdef 加法端口/连线；不改逻辑默认）；
- 新增/修改 core/rtl：`ct_nwisa_ifu_tap.v`、`ct_nwisa_bfi_wrap.v`（如需要）、
  `ct_nwisa_redirect_adapter.v`、可选 `ct_nwisa_pred_adapter.v`；
- 不触碰 IDU/RTU/IU 厂商文件（P3-C/P3-D 写域）；跨 top 连接由 P3-C 单 owner
  在 `ct_core.v` 完成（§12）。

---

## 9. 预测接口（hint-only；接口冻结，实现可选）

`[ADJ C3][ADJ §2.4][DEC §8.3]`

- **hint-only**：正确性不依赖预测；预测错误由执行解析 flush/redirect 纠正。
- **BTB / L0-BTB / ind-BTB**：lookup key = **bundle 起始 PC**（4B 对齐，
  `PC_W`）；target 宽度 = `PC_W`（v1=40；不得 20-bit）；条目带 CF 类型
  （direct JMP/CALL、indirect JMP、ret）供预测选择。
- **RAS**：`RAS_DEPTH=12` 项保留；entry 宽度 `PC_W`；`call push =
  bundle_pc + bundle_len`（下一 bundle 入口）；`ret pop`。
- **BHT**：per-bundle guard 结果预测（按 bundle PC 索引）；v1 无谓词值预测；
  无 guard 的 JMP/CALL 恒 taken；结果写入 pcfifo `bht_pred` / BIQ `pred_hint`。
- **adapter 生命周期**：接口本契约冻结；实现可落 P3-B（或可选），
  **`pred_hint_en=0` 可接受退出**（默认 stub 关闭）；默认 RV64 不动；
  adapter 不改变 decoder/DBU 正确性；与 pcfifo `bht_pred`/`guard_pred`/
  `chk_idx` 字段对接；写入真实 target 需走显式 `bf_redirect_* + flush`。
- 冻结 adapter 信号（示意，P3-B 实现按此命名）：
  ```
  module ct_nwisa_pred_adapter #(parameter PC_W=40)(
    input  clk, cpurst_b, pred_hint_en,
    input  [PC_W-1:0]        pred_lookup_pc,     // accepted bundle PC
    input  [6:0]             pred_bundle_len,
    input  [3:0]             pred_cf_kind,
    input                    pred_guard_vld,
    input  [4:0]             pred_guard_pred,
    output                   pred_btb_hit,
    output [PC_W-1:0]        pred_btb_target_pc,
    output [3:0]             pred_btb_cf_kind,
    output                   pred_bht_taken,
    output                   pred_hint_vld,
    output [PC_W-1:0]        pred_hint_target_pc,
    output                   pred_ras_push, pred_ras_pop,
    output [PC_W-1:0]        pred_ras_push_val  // bundle_pc+bundle_len
  );
  ```
- **交互**：预测 hit 可预填 pcfifo `bht_pred`/`chk_idx`/`guard_pred`；预测
  仅经 bfi_wrap `pred_hint_*` 或执行解析 redirect 生效（hint-only）。

---

## 10. 构建与中性门禁

### 10.1 build 矩阵与 define 精确集合 `[ADJ Q7][ADJ Q13]`

| 构建 | defines（精确） | 说明 |
|---|---|---|
| default | （无） | RV64 基线；token 冻结基准 |
| shadow | `UISA_SHADOW` | 冻结 v0.2 162/47 视图 |
| NWISA standalone | `UISA_NWISA_PROFILE` | NWISA 模块独立/新 TB；不含 FW 门 |
| NWISA C910 | `NWISA_FRONTEND` + `UISA_NWISA_PROFILE` | 真实 splice + NWISA 元数据路径 |
| 既有 RV64 矩阵 | `UISA_SHADOW` + `UISA_P2` (+`_SWITCH`) + `UISA_P2B` (+`_SWITCH`) + `UISA_P2C` (+`_SWITCH`) + `UISA_P2D` (+`_SWITCH`) | 与 Pass 2 冻结组合完全一致；不含 NWISA define |

- **组合规则（A6 冻结）** `[ADJ Q7][ADJ §6.1 A6][ADJ §6.2 OQ-P3-6]`：
  - NWISA C910 精确 defines = **`{NWISA_FRONTEND, UISA_NWISA_PROFILE}`**；
  - **编译期互斥断言**：`NWISA_FRONTEND` × 任一 `UISA_P2`/`UISA_P2_SWITCH`/
    `UISA_P2B`/`UISA_P2B_SWITCH`/`UISA_P2C`/`UISA_P2C_SWITCH`/`UISA_P2D`/
    `UISA_P2D_SWITCH`/`UISA_SHADOW` 一律互斥（编译期 `error`/断言，
    `NWISA_FRONTEND ⇒ UISA_NWISA_PROFILE`）；**不新增 per-lane define**；
  - Pass 2 canonical transport **不通过组合 `UISA_P2*` 进入 NWISA 构建**：
    NWISA 构建不实例化/不依赖 vendor Pass2 canonical transport
    （`UISA_P2*` 仅 RV64 构建/回归）；NWISA 共享后端队列/ID/IR/IS/ROB 以
    `NWISA_FRONTEND` 自有 sideband/视图/新模块接入；后端消费路径（Pass 3
    sideband/BIQ/pcfifo/MMT；Pass 4/5+ 队列/RF NWISA 视图）一律在
    `NWISA_FRONTEND` 分支内加法实现，**不复用冻结 RV64 P2X/P2BX 视图**；
    未来合并构建需新契约/升版，不在 Pass 3；
  - 合法 `UISA_P2*` 构建仍仅属 RV64 回归矩阵；`UISA_NWISA_PROFILE` ×
    `UISA_SHADOW` 仍互斥（既有冻结）；`UISA_P2..P2D` 组合规则不变
    `[ADJ Q7][P2D-UISA030]`。
- 编译/构建基础设施：新 NWISA 构建目标在 `ci/nwisa/`（P3-E）驱动 Verilator
  `+define+NWISA_FRONTEND +define+UISA_NWISA_PROFILE`、新 core/rtl 文件加入
  该目标文件列表；不改 default/shadow/p2* 目标的 define/文件列表
  `[ADJ Q7]`。`smart_run` 默认构建保持无 define。

### 10.2 默认 bit-identical 证明方法论（token identity + 回归）

- **token identity（Pass 2 先例）** `[ADJ Q13][P2D-B3-REPORT §3.8]`：
  - 工具：`ci/nwisa/token_identity.py`（从 `/tmp/opencode/p2d_b3/token_identity.py`
    固化为仓库版；P3-E 写域），对每个被 Pass 3 触及的 vendor 文件做
    `verilator -E` 展开（去注释/line）token 序列比较：
    - 对照基线 = pristine vendor baseline（`git show` 冻结 ref，如
      `vendor-openc910-baseline` 或 `HEAD` 前 pristine 树；P3-E 固化 ref）；
    - **5 个 legacy 配置**：`none`、`SHADOW`、`SHADOW_P2`、
      `SHADOW_P2_P2B`、`SHADOW_P2_P2B_P2C`（及如涉及 P2D 文件则加
      `SHADOW_P2_P2B_P2C_P2D`）；全部必须 `TOKEN_IDENTITY cfg=<..> ok=1`；
    - **NWISA C910 配置处理**：因有意 ifdef 加法，NWISA 配置**不与 pristine
      基线比较**（预期不同）；改为两项证明：(a) 上述 legacy 配置全 1 覆盖
      “默认/非 NWISA token 不变”；(b) **NWISA block 审计**
      （`ci/nwisa/p3_nwisa_block_audit.py`）：所有相对基线的插入/改写行严格
      位于 `` `ifdef NWISA_FRONTEND `` 块内，块外行 token 与基线一致；
      并且 NWISA 构建可 lint/编译。禁止把 NWISA 配置加入基线等价比较。
    - 新增 core/rtl 文件不参与 vendor token identity（不进入默认构建）。
- **`vendor_surgery.py --check --queue all` 与确定性 NWISA generator
  （A5 冻结）** `[ADJ Q7][ADJ §6.1 A5][ADJ §6.2 OQ-P3-5][ADJ §6.3-3]`：
  - **强制确定性生成，禁止手改受管 vendor 文件**；单 owner = **P3-C**；
  - `vendor_surgery.py` 承载**受管 IDU 文件**（`ct_idu_id_dp.v`/
    `ct_idu_ir_dp.v`/`ct_idu_is_dp.v`/`ct_idu_rf_dp.v`/`ct_idu_is_biq_entry.v`/
    `ct_idu_is_*entry.v`/`ct_idu_top.v`）的 NWISA additive site family（或在其
    生成阶段串接 NWISA block stage），`--check --queue all` 从 pristine 重生成
    （legacy + NWISA）逐字节一致、rc=0；
  - **未受管 vendor 文件**（IFU/IU/RTU/`cpu/rtl/ct_core.v` 等）用同一
    generator 扩展或 companion **`core/generator/nwisa_surgery.py`**（同纳入
    硬门，`--check`；可等价为 `vendor_surgery.py --queue nwisa`），单 owner
    = P3-C，从 pristine legacy 行确定性生成；
  - **anchor 约束**：所有 block 带 `` `ifdef NWISA_FRONTEND `` +
    DO-NOT-EDIT markers；anchor 必须 exact-once 匹配 **pristine legacy 行**，
    不得锚在 `UISA_P2*` 生成行（NWISA 构建不定义它们）；默认（无 define）
    展开 token 不变（token identity 门保证）；
  - P3-B/P3-D **只提交 anchor/spec/generated 片段**给 P3-C，不得直接编辑
    受管 vendor 生成块；P3-E 将两 generator `--check` + NWISA block audit
    + `NWDEC_P3_NWISA_SURGERY` 证据行列为硬门。
- **`uisa_gen --check`**：rc=0（uisa_spec/uisa_defs 不变；Pass 3 不新增 uISA
  字段；`ISA_META_*` 宏已存在）`[ADJ Q7]`。
- **生成器 `--check`**：`nwisa_uop_map.py --check`、`d2_gen_fmt_lut.py --check`、
  `nwisa_gen_d4_directed.py --check`、以及 P3 新生成器（如 MMT schema golden/
  pcfifo layout 生成器）均须 rc=0；D4 golden/selfcheck 重跑零 mismatch
  `[ADJ Q13]`。
- **行为回归**：`ci/baseline`、`ci/floor`、`ci/shadow` 全绿；NWISA 独立 TB
  全绿；真实 splice 元数据冒烟全绿（§11）。

### 10.3 新模块/写域快速清单（供 §12 细化）

- core/rtl 新增：`ct_nwisa_mmt.v`、`ct_nwisa_mmt_alloc.v`（或合并）、
  `ct_nwisa_bju_pcfifo.v`、`ct_nwisa_bju_arm.v`、`ct_nwisa_biq_view.v`、
  `ct_nwisa_rob_meta.v`（或等价名字）、`ct_nwisa_redirect_adapter.v`、
  可选 `ct_nwisa_pred_adapter.v`；修改：`ct_nwisa_uop_map.v`/
  `ct_nwisa_uop_emit.v`（加法元数据 tap）、`ct_nwisa_ifu_tap.v`/
  `ct_nwisa_bfi_wrap.v`（splice 修正）。
- vendor ifdef：IFU（P3-B）、IDU/RTU（P3-C）、IU（P3-D）、`cpu/rtl/ct_core.v`
  （P3-C 单 owner）；**全部经确定性 generator 生成**（受管 IDU 经
  vendor_surgery NWISA stage，未受管 IFU/IU/RTU/ct_core 经
  `nwisa_surgery.py --check`），禁止手改。

---

## 11. 验证架构与退出标准（M1–M6） `[ADJ Q13]`

### 11.1 验证分层/所有权

- **独立 NWISA TB（P3-B/C/D 各自所有权；P3-E 汇总）**：
  1. **MMT golden**（P3-C）：独立 Python 模型实现 entry schema/分配释放/表满
     反压/相等断言；RTL `ct_nwisa_mmt` 逐字段比对；覆盖 ref 0/1..255 边界、
     表满、正常 release 后重用、**flush 原子释放全部 allocated-set（含
     frontend/DBQ/队列/ROB 在飞 ref）+ flush 后 0 live + 无泄漏/无重复/无未
     分配释放/重用前重写=0**、`bundle_pc/len/fmt/cf_kind/trap_present` 写与
     零填字段、`bundle_pc[63:PC_W]` 高零断言；**MMT 读口选择（共享/镜像）与
     时序/面积报告须在 M4 前提交（§3.2）** `[ADJ §6.1 A2/A11④]`。
  2. **pcfifo TB**（P3-D）：**`PCF_DEPTH=32`、`PCF_ID_W=5` 固定（v1）**、
     2-create/3-pop 压力、BJU 1-read + special、满反压不丢、flush 原子清、
     pop 宽 record 字段完整（≥135 bit v1、无截断）、completion 回写、idx 分配/
     释放、`rec_vld/cmplt/flush` 显式字段；定向（满→pop→create、create+pop
     同拍、flush 同拍）；**pcfifo 创建/id 时序 6.3-1 覆盖**：CF 宏 create 在
     egress/首 µop 发射前完成、`pcfifo_id[4:0]` 在 ID→IR 已最终值、与
     `create_idx` 相等、IS/ROB 不改写；**egress 受 `create_ready` 反压门控**
     （≤2/拍接受、其余保留/拆包，不丢不重）；非 CF 宏零 pcfifo 条目。
  3. **BJU 目标数学 TB**（P3-D）：direct ±2GB 边界（含 `imm=0x7fffffff/
     0x80000000`、sext、全宽 byte 加不丢 bit0/bit1）、indirect/ret 全 64-bit
     目标（>40-bit 不截断）、`TGT_MISALIGNED`（low2=1/2/3）、
     `TGT_RANGE_CANON`（direct 溢出、indirect 高段越界/非规范）、call
     `link_value=pc+len`、untaken=`pc+len`、`link_we` 预留、guard stub override、
     CF 结果元数据字段、pcfifo 完成回写；**导出全套 raw/token 字段**
     （`tgt_raw/tgt_impl_width/tgt_hi/tgt_ok/misaligned/range_viol/canon_viol/
     bundle_pc/len/next_bundle_pc/link_value/mmu_en/exc_class_fetch`）；定向 +
     随机（seeded）。
  4. **NWISA BIQ 视图 golden**（P3-C）：81-bit 字段/位段逐位 golden，
     `cf_kind`/`imm`/src0/dst/guard/len 映射自 D4 egress；与 MMT/pcfifo
     `bundle_len` 相等；默认 P2X/P2BX 84-bit 不变（仅默认构建回归证明）；
     **guard/pred canonical 断言**：`guard_vld=0` for p0/无 guard、idx≥32
     违例、`pred_hint[0]==bht_pred`、`pred_hint[1]==0`。
  5. **ROB PC 恢复 golden**（P3-C）：多 macro（含 52-piece 最坏、跨拍
     continuation、trap/CF+trap、多 slot 同 ref）模型；断言每 piece
     `cur_pc=bundle_pc`、last `next_pc` 规则、fault/trap 返回点、flush 清
     sideband、无 `IR_LENGTH/pc_offset` 消费；定向 corner。
  6. **Fault token 测试**（P3-D/合并）：全部 token→EXC_CLASS 分类（bare vs
     MMU-on）与边界；确认 Pass 3 不写 CSR；canonical 谓词以可替换表/参数测试
     （Pass 7 主笔 + P3-A 联签冻结后重跑同一表）。
  7. **真实 splice 元数据冒烟**（P3-B/P3-C/P3-E）：NWISA build（hint/guard stub
     允许）下：C910 IFU fetch beats → tap → BFI → D2 FAB/framer → D3 →
     D4 → ID/IR sideband → IS/ROB 读出 MMT `PC/len/CF/返回点` 元数据一致；
     验证 illegal/fetch-exc 占位 `MMT.trap_present=0`、`macro_t.exception_*`
     权威、MMT `exception_*` 保持 0；**不声称架构执行/switch 完成**（无
     Pass4/5/6/7 语义）。
  8. **Splice tap/BFI 定向**（P3-B）：跨行/跨页/重定向/redirect 非 4B→
     `FETCH_MISALIGNED`/异常 beat/backpressure/flush/DLC-01 halt/异常帧；
     **A7 tap 复核信号映射证据（file:line + TB，M3 前）**；**A8 异常 PC 边界
     证明**（line 偏移 0/4/8/12、mid-bundle、跨行、redirect、no stale data；
     保守或精确 wmask 均须正确，D2 拥有 BFI halt/恢复语义）。
  9. **预测 adapter TB**（P3-B 可选）：hint-only、`pred_hint_en=0` 关闭、RAS
     push=pc+len/ret pop、target `PC_W`、BHT per-bundle；不影响正确性。
  10. **D4 加法元数据端口 TB**（P3-C）：`trap_present`（legal 非 fetch-exc
      扫描 vs syscall/ebreak 单一表；illegal/fetch 强制 0）、`meta_wr_en ==
      load_cond && meta_alloc_gnt`、`meta_wr_ref == pkt_macro_t.isa_meta_ref`、
      首 µop 发射前 MMT 可读、旧 D4 golden/selfcheck 零 mismatch `[ADJ §6.1 A3]`。

### 11.2 D1–D4 回归与冻结回归

- 重跑：`core/tb/run_d2_fab.sh`（D2）、`core/tb/run_nwisa_d3.sh`（D3）、
  `core/tb/run_nwisa_d4.sh`（D4）、`nwisa_uop_map_golden.py --selfcheck`；
  D4 `macro_t`/映射 golden 语义不变（Pass 3 仅加法端口，不改变 golden 期望；
  重跑零 mismatch）`[ADJ Q13]`。
- 默认回归矩阵：`ci/baseline`（2/2）、`ci/floor`（7/7）、`ci/shadow`（5/5 及
  ISA_FP 等既有配置）全绿；`ci/p2a` 各既有构建矩阵非回归（floor9 等）。
- `vendor_surgery --check --queue all`、`uisa_gen --check`、生成器 `--check`。

### 11.3 FINAL 证据行格式（冻结；P3-E 解析硬门）

```
NWDEC_P3_TOKEN_IDENTITY cfg=<none|SHADOW|SHADOW_P2|SHADOW_P2_P2B|SHADOW_P2_P2B_P2C> ok=<0|1>
NWDEC_P3_NWISA_SURGERY check=<0|1> audit_errors=<n>
NWDEC_P3_MMT FINAL ops=<n> alloc=<n> rel=<n> max_occ=<n> full_bp=<n> flush_clears=<n> live_after_flush=<n> errors=<n>
NWDEC_P3_PCFIFO FINAL depth=<n> creates=<n> pops=<n> reads=<n> max_occ=<n> full_bp=<n> flush_clears=<n> create_gated=<n> errors=<n>
NWDEC_P3_BJU FINAL cases=<n> direct=<n> indirect=<n> misalign=<n> range_canon=<n> link=<n> cmplt=<n> errors=<n>
NWDEC_P3_BIQ FINAL vectors=<n> fields=<n> mismatches=<n> errors=<n>
NWDEC_P3_ROBPC FINAL cases=<n> macros=<n> retires=<n> mismatches=<n> errors=<n>
NWDEC_P3_SIDEBAND FINAL uops=<n> checks=<n> violations=<n>
NWDEC_P3_TAP FINAL checks=<n> beats=<n> errors=<n>
NWDEC_P3_BFI FINAL frames=<n> exc=<n> halt=<n> errors=<n>
NWDEC_P3_SPLICE FINAL frames=<n> bundles=<n> uops=<n> meta_matched=<n> errors=<n>
NWDEC_P3_PRED FINAL checks=<n> errors=<n> pred_en=<0|1>
NWDEC_P3_GATE FINAL errors=<n> failures=<none|...>
```

- 既有 D2/D3/D4 FINAL 行格式不变；多实例计数按既有先例 SUM/OR。
- **禁止伪造 FINAL**：未执行/未具备依赖的项必须如实登记为 deferred/skip，
  不得编造计数或声称架构执行/switch 完成 `[ADJ Q13][P2D-B3-REPORT]`。

### 11.4 退出硬门（M6 签核）

1. ① 默认/各 legacy 配置 token identity 全 `ok=1`；`vendor_surgery.py --check
   --queue all` rc=0；**`nwisa_surgery.py --check`（或 `--queue nwisa`）rc=0**；
   `uisa_gen --check` rc=0；相关生成器 `--check` rc=0；baseline/floor/shadow
   全绿；**NWISA block audit（`audit_errors=0`）通过**；`NWDEC_P3_NWISA_SURGERY`
   证据行通过 `[ADJ Q13][ADJ §6.1 A5]`。
2. ② NWISA 独立 TB 全绿：BJU（±2GB/64-bit/对齐/range-canon + 全套 raw/token）、
   pcfifo（`PCF_DEPTH=32/PCF_ID_W=5`/create2/pop3/read/flush/反压/宽 record/
   create gating/id 最终值）、MMT/alloc（含 flush 原子释放/0 live/高零断言）、
   ROB PC 恢复、BIQ view（guard/pred 断言）、sideband、tap/BFI 异常/halt
   （A7/A8 证据）、call link/trap/fault 元数据 token；**MMT 读口选择/时序/
   面积报告（M4 前）**；**D4 加法 meta tap 断言 TB**。
3. ③ 真实 splice 元数据冒烟通过（NWISA build，hint/guard stub 允许）：
   BFI→D2→D3/D4→ID/IR sideband→IS/ROB 读出 MMT PC/len/CF/返回点一致；
   illegal/fetch 占位 `trap_present=0`、`macro_t.exception_*` 权威、MMT
   exception 保持 0。
4. ④ 不声称 NWISA 架构执行/switch 完成（留 Pass 4/5/6/7）；D2/D3/D4 独立链
   回归零 mismatch；D4 golden/selfcheck 重跑。
5. `NWDEC_P3_GATE FINAL errors=0 failures=none`。

### 11.5 里程碑 M1–M6（与 §12 lane 对应）

- **M1**：P3-A 契约 + 门禁脚本/schema（本 lane + gate 规范）；无 RTL。
- **M2**：独立 NWISA 单元 TB（BJU 目标/token、pcfifo、MMT/alloc、ROB PC
  golden、BIQ view）；对应 P3-C/P3-D 单元验证可先行。
- **M3**：ifdef splice + tap 复核证据 + BFI→D2/D3/D4 冒烟（P3-B）。
- **M4**：ID/IR/IS/ROB sideband/BIQ/MMT/ROB 元数据集成 + 真实 splice 元数据
  路径冒烟（P3-C + 跨 lane；P3-C 单 owner top）；**M4 前提交 MMT 读口选择/
  时序/面积报告**。
- **M5**：call link/trap/fault 返回元数据 + 预测 adapter TB（P3-D/P3-B）。
- **M6**：Pass 3 收口报告/FINAL + Pass4/5/7 交接清单（P3-E）。

---

## 12. Lane 结构、写域、依赖与交接

> `[ADJ C2][ADJ §2.7][ADJ §6.1 A9]`：**冻结命名（不保留原名可选措辞）**：
> P3-A（契约）；**P3-B**（IFU splice/BFI/redirect/pred）；**P3-C**（MMT/
> sideband/ID-IR-IS-ROB/BIQ/top/generator）；**P3-D**（pcfifo/BJU/IU）；
> **P3-E**（验证/CI 收口）。**旧 ADJ §2.7 名映射表**：旧 P3-B 的
> pcfifo/BJU → 新 P3-D；旧 P3-D 验证 → 新 P3-E；新 P3-C 吸收 MMT/sideband/
> BIQ/top/generator；IFU/pred 保留新 P3-B。功能/写域/单 owner/验收不变，
> 以本节为准；ADJ §2.7 名称按本表解释，无功能变化。

### 12.1 lane 划分/写域（互斥）

- **P3-A（本 lane，完成）**：写 `core/rtl/P3-CONTRACT.md` +
  `core/rtl/P3-A-NOTES.md`；无 RTL/generator/vendor 改动。先于所有 RTL lane。
- **P3-B（IFU splice / tap / BFI / redirect adapter / prediction）**：
  - 写：`core/rtl/ct_nwisa_ifu_tap.v`（修正）、`ct_nwisa_bfi_wrap.v`（如需）、
    新 `ct_nwisa_redirect_adapter.v`、可选 `ct_nwisa_pred_adapter.v`；
    vendor IFU 叶文件 ifdef：`ct_ifu_top.v`（及仅当 top 不可见时的
    `ct_ifu_ifdp.v`/`ct_ifu_ipdp.v`/`ct_ifu_pcgen.v`，经确定性 generator
    `nwisa_surgery.py` 生成，P3-B 只提交 anchors/spec）；
    P3-B TB 脚本与报告。
  - 验证所有权：tap C6 复核证据、BFI/tap 定向 TB、redirect/alignment/异常
    beat/halt/backpressure、prediction adapter TB（若实现）。
  - 依赖：P3-A；D2 `ct_nwisa_ifu_tap`/`bfi_wrap`；与 P3-C 按冻结接口并行。
- **P3-C（MMT / D4 meta tap / sideband / ID-IR-IS-ROB / BIQ view / ROB PC 恢复
  / 返回点）**：
  - 写：新 `ct_nwisa_mmt*.v`、`ct_nwisa_biq_view.v`、`ct_nwisa_rob_meta.v`
    （名字可等价）；加法修改 `ct_nwisa_uop_map.v`/`ct_nwisa_uop_emit.v`
    （§4.2 元数据 tap）；vendor IDU 叶
    `ct_idu_id_dp.v`/`ct_idu_ir_dp.v`/`ct_idu_is_dp.v`/`ct_idu_rf_dp.v`/
    `ct_idu_is_biq_entry.v`（及需要时 `ct_idu_is_*entry.v`/`ct_idu_top.v`）、
    RTU 叶 `ct_rtu_rob*.v`/`ct_rtu_retire.v`/`ct_rtu_top.v`（经
    vendor_surgery NWISA stage / nwisa_surgery.py 确定性生成）；**单 owner**：
    `cpu/rtl/ct_core.v` 跨 lane top 接线、`core/generator/vendor_surgery.py`
    NWISA block 集成、`core/generator/nwisa_surgery.py`、所有跨 top NWISA net
    声明。
  - 验证所有权：MMT/alloc golden、sideband/BIQ golden、ROB PC golden、
    D4 meta tap lint/selfcheck、D1–D4 回归重跑。
  - 依赖：P3-A；P3-D 的 pcfifo/BJU 格式（接口 P3-A 已冻结，可并行）；
    D2/D3/D4 链。
- **P3-D（pcfifo / BJU NWISA arm / vendor IU）**：
  - 写：新 `ct_nwisa_bju_pcfifo.v`、`ct_nwisa_bju_arm.v`（及需要时
    `ct_nwisa_bju_*.v`）；vendor IU 叶 `ct_iu_bju.v`/`ct_iu_bju_pcfifo*.v`/
    `ct_iu_special.v`/`ct_iu_top.v`（仅 ifdef，经 `nwisa_surgery.py` 确定性
    生成，P3-D 只提交 anchors/spec；pcfifo 新模块实例化/替换）；BJU/pcfifo TB
    与报告。
  - 验证所有权：pcfifo TB、BJU 目标数学/对齐/range-canon/link/completion
    TB、fault token TB、pcfifo 完成回写/BIQ 消费集成。
  - 依赖：P3-A；P3-C 的 BIQ view/pcfifo create 适配（接口冻结，可并行设计）。
- **P3-E（验证/CI 收口）**：
  - 写：`core/tb/` 新 NWISA P3 TB/golden 脚本、`ci/nwisa/` 构建/矩阵/token
    identity/block audit/FINAL 解析、报告；不改 RTL/vendor/冻结 golden
    （除非 oracle 授权；报告如实）。
  - 验证所有权：默认矩阵 + NWISA TB + 真实 splice 冒烟 + D1–D4 回归 +
    `NWDEC_P3_GATE FINAL`；不伪造 FINAL。
  - 依赖：贯穿；最终矩阵需 P3-B/C/D 落地。
- **单 owner 与跨 lane 冲突规则**：
  - 跨 top vendor 连接（`cpu/rtl/ct_core.v`：bf_redirect_pc 源→IFU、pcfifo
    create/read/pop IDU↔IU、D4 egress→IDU、MMT ref 释放→分配器、byte redirect
    源汇总）由 **P3-C 单 owner** 在 P3-B/P3-D 端口落地后一次性 `ifdef
    NWISA_FRONTEND` 合入；P3-B/D 在契约冻结端口名/位宽后交付自己的叶端口
    清单，不编辑 `ct_core.v`。
  - `vendor_surgery.py`（受管 IDU）+ `nwisa_surgery.py`（IFU/IU/RTU/ct_core）
    NWISA 生成集成**单 owner = P3-C**；P3-B/D 只提交 site anchors/spec
    （不直接编辑 vendor 生成块）；P3-E 双 `--check` + block audit 硬门。
  - 任何 lane 不得改另一 lane 的写域；跨 lane 接口变更需 P3-A 契约升版。

### 12.2 依赖/并行/里程碑映射

```
P3-A (契约)
  ├─> P3-B (IFU splice/pred；M3)  ──┐
  ├─> P3-C (MMT/sideband/BIQ；M2/M4) ├─(P3-C top 集成 M4)─> P3-E 收口 (M6)
  └─> P3-D (pcfifo/BJU；M2/M5)     ──┘
P3-E harness 可先建 (M2 前后)；最终矩阵 M6
```

- P3-B 与 P3-C 并行（接口由本契约冻结）；P3-C 与 P3-D 并行（frozen BIQ view /
  pcfifo record）；P3-E 测试设施先行，收口需 B/C/D 全部落地。
- 与 Pass 4/5/7 交接清单（M6 输出）：
  - **Pass 4**：MMT entry 原地补全（`fault_slot/exception_class/
    exception_valid/dlc_rule/privileged` + raw sidecar 同 ref）；ref 释放替换为
    Macro ROB；GROUP 原子提交 gating；中断 bundle 边界采样（first/last/ref/
    PC/len 已提供）；min fault_slot 仲裁；trap/fault 执行二分。
  - **Pass 5**：BIQ `src0/dst` 物理 tag 参数化；`guard_pred` 物理 PRED 索引
    参数化；BJU `guard_taken_i` 接谓词读、`link_we &= guard_true`；r31 物理
    写回通路；64 GPR/TEMP/SCRATCH/MERGE64/MERGE_W32 执行。
  - **Pass 4/5 后端交接声明（A6）** `[ADJ §6.1 A6][ADJ §6.3-4]`：若 Pass 4/5
    在 NWISA 构建中需要队列/RF 消费 NWISA uop，**必须设计 `NWISA_FRONTEND`
    专属视图/端口/分支**（在 `NWISA_FRONTEND` 下加法实现），**不得启用
    `UISA_P2*` 复用 RV64 57/84-bit 冻结载荷/组合 define**；未来合并构建需
    新契约/升版；避免返工。
  - **Pass 7**：`TGT_RANGE_CANON` 的 Sv39/Sv48 canonical 位级规则与 cause/
    mtval/CSR 最终表由 **Pass 7 契约 lane 主笔 + P3-A 契约 owner 联签**，在
    Pass 7 实现前联合冻结（冻结后以同一表重跑 P3 fault-token TB）；取指异常
    cause↔EXC_CLASS 最终映射；内部 byte PC 返回点 → `rtu_cp0_epc/mtval` 映射；
    特权/上下文保存。
- **Pass 3 不声称**：NWISA 架构执行/switch 完成（留 Pass 4/5/6/7）。

---

## 13. 边缘用例、风险登记与 STOP 列表

### 13.1 边缘用例（必须定向覆盖）

1. **reset/flush/redirect 时序**：reset 后首拍 `boot_pc` 采样；flush 同拍
   create/pop/BFI valid 门控；flush 与 redirect 同拍（redirect 优先/伴随
   flush）；多拍 flush；redirect 非 4B → `FETCH_MISALIGNED` len=0 halt；
   flush 清 FAB/framer/D3/D4/DBQ/exp/queue/pcfifo/sideband valid、**中心化
   allocator 原子释放全部已分配未释放 ref（含 frontend/DBQ/队列/ROB 在飞，
   flush 后 0 live）**，无孤儿 continuation `[ADJ C8][DEC §2.3/§2.4]`。
2. **MMT 分配/表满反压**：`meta_alloc_gnt=0` 不发射/不写；表满停发不重用
   ref；正常 last-piece release 后重用；flush 原子释放全部 allocated-set；
   `ref=0`/未分配读写断言；同拍 release+alloc；flush 拍禁止 alloc/write；
   无泄漏/无重复释放/无未分配释放/重用前重写=0。
3. **pcfifo 满与创建时序**：深度固定 32 满反压 create/egress，不丢；pop
   释放后恢复；create 2/拍 + pop 3/拍同拍；BJU read + pop 同 idx（同拍读已
   pop 项）定义（读优先/断言）；special read；**CF 宏 create/id 在 egress/首
   µop 发射前完成，`pcfifo_id[4:0]` 已是最终值且 == `create_idx`，IS/ROB 不改
   写；egress 被 `create_ready` gating，同拍 >2 CF 留队列/拆包不丢不重；非
   CF 宏不占条目**。
4. **spec/异常 beat**：header 未知 len=0；header 已知 mid-bundle 异常；
   DLC-01 halt；异常 beat 部分掩码/way；取指异常优先于格式 DLC；
   异常后 redirect 恢复。
5. **PC 非对齐**：redirect 非 4B；direct/indirect target low2!=0；halfword
   2B 源（bit1=1）不截断；`bf_pc/bf_redirect_pc[1:0]!=0` 协议违例断言。
6. **fault+redirect race**：fault 返回点 `bundle_pc` 与 pending redirect/flush
   优先级；trap+CF 同 bundle 返回点（CF 优先/trap_present=1 双条件）；
   flush 与 fault PC 元数据更新同拍。
7. **guard unknown / stub**：`guard_vld=0`（无 guard 规范化）；`guard_pred=0`
   (p0) 规范化；`guard_taken_i` 注入/常量与 Pass5 seam；false guard 不产生
   架构写（Pass3 仅元数据 `link_we` 预留）。
8. **64-bit PC 参数角落**：`PC_W=40` v1 全链；`PC_W>40` 新模块接口/字段编译
   通过（不要求 vendor pcgen 宽化）；indirect/ret 64-bit 目标高段判定；
   direct ±2GB byte add 溢出；`bundle_pc+bundle_len` 进位/回绕（不静默截断）。
9. **跨 lane 顶层 mux/端口冲突**：`ct_core.v` 单 owner 合入；叶 top ifdef
   端口不重复驱动；`ifdef` 嵌套/组合（`NWISA_FRONTEND` × `UISA_SHADOW` /
   任意 `UISA_P2*`/`_SWITCH` 编译期互斥）；生成块 anchor exact-once 匹配
   pristine legacy 行；vendor_surgery/nwisa_surgery 确定性 `--check` 幂等。
10. **多 piece macro**：D4 最坏 52 piece、跨拍 continuation、同 macro sideband
    相等、`group_seq` 稠密、first/last 唯一、ROB 同 ref 多 slot 读；
    非法/取指占位单 piece。

### 13.2 风险登记（诚实版）

| ID | 风险 | 证据/触发 | 缓解 |
|---|---|---|---|
| R1 | 默认 RV64 netlist 非中性（ifdef 泄漏/端口改变） | `[ADJ Q7][DEC §1.2]` | 每 lane token identity（5 配置）+ block audit + baseline/floor/shadow；默认零编辑 |
| R2 | 触碰 Pass 2 冻结布局（macro_t/IR/IS/BIQ/P2X/P2BX/UISA_SHADOW） | `[ADJ Q7][RECON §3.1]` | 默认/影子视图不改；NWISA 新字段进新模块/MMT/独立 BIQ 视图 |
| R3 | PC 流/ROB 恢复缺等价验证 | `[ADJ Q13][RECON §5 R3]` | 独立 NWISA golden + 默认回归 + 真实 splice 冒烟 |
| R4 | 异常/flush/redirect 边角 PC 恢复错误 | `[RECON §5 R4]` | 定向 corner + 断言；tap/BFI 复核 |
| R5 | pcfifo 深度/时序压力（32-entry、宽 record、多口 mux） | `[ADJ §2.6 R5]` | P3-D 时序评估/必要流水化/新模块参数；TB 压力 |
| R6 | BJU 32-bit byte 全宽加 + 判定关键路径 | `[ADJ §2.6 R6]` | 允许流水/寄存；报告评估；不改编码 |
| R7 | link 写路径误用 split_short +2/+4 | `[ADJ Q5][RECON §5 R7]` | NWISA 禁 split_short link；BJU 算 `pc+len`；物理写回 Pass5 |
| R8 | 预测宽度/语义截断 | `[RECON §5 R8]` | hint-only；接口 PC_W 参数化；默认不动；pred_hint_en=0 |
| R9 | 真实 splice 位序/way/异常 beat/RVC 残余 | `[ADJ C6][RECON §5 R9]` | P3-B 复核证据 + 定向 TB；先 M3 后 M4 |
| R10 | 40/64-bit PC 语义混淆/静默截断 | `[ADJ Q2][ADJ Q11]` | v1 40 + 完整 64 间接判定；不截断；raw/判定分离 |
| R11 | pcfifo pop 位宽丢弃/打包不一致 | `[ADJ Q4][RECON §5 R11]` | 冻结 135-bit pop record + 宽度断言 + 字段比对 TB |
| R12 | Pass3/4 越界（提前 GROUP/异常/isa_meta） | `[ADJ C1][ADJ Q1]` | 契约边界表；Pass3 不设 gating |
| R13 | vendor_surgery --check drift（手工 ifdef 块） | `[ADJ Q7]` | 生成器纳入 NWISA block 生成；单 owner P3-C；block audit |
| R14 | MMT 读端口/时序（3 退休 + BJU） | `[ADJ §4-3]` | P3-C 选共享冷表或镜像+相等断言并报告 |
| R15 | 跨 lane top 端口冲突/写域冲突 | `[ADJ C2]` | 单 owner + 冻结 net/端口清单 |
| R16 | canonical 位级规则未与 Pass7 联合定稿导致错 cause | `[ADJ §6.1 A4]` | Pass3 只暴露 raw/token/可替换谓词；分类 provisional；最终表 Pass7 主笔 + P3-A 联签在 Pass7 实现前冻结（A4 CLOSED） |

### 13.3 STOP 关闭索引（原 STOP-A1..A11 全部 CLOSED） `[ADJ §6]`

> 原第 1 轮 STOP-A1..A11 已由 `pass3-adjudication.md` §6.1/§6.2 全部裁决并
> 回写本契约 v1.1；**当前无开放 STOP 阻断项**。以下为逐项关闭索引（规则
> 正文见对应章节，裁决出处 `[ADJ §6.1 A<n>]`）。

| STOP | 状态 | 裁决 | 回写/落实位置 |
|---|---|---|---|
| A1 | **CLOSED** | 确认 P3-A 处置：commit_kind 权威=macro_t（GROUP=1，egress 断言）；sideband 可选镜像；MMT/isa_meta core、pcfifo、BIQ **不加字段**；撤回第 1 轮冲突措辞 | §1.1、§3.1、§5.3、§7.1 |
| A2 | **CLOSED** | 确认 MMT `bundle_pc[63:0]` 64-bit；v1 由 `head_pc` 零扩展写入，高 `64-PC_W` 位断言 0；读切低 `PC_W` 位；`PC_W>40` 同字段高位 | §2.1、§3.2、§4.2、§11.1 |
| A3 | **CLOSED** | 批准加法 D4 端口：map `trap_present`（legal 非 fetch-exc 扫描 syscall/ebreak 单源，illegal/fetch 强制 0）；emit `meta_wr_*`；MMT 于 `meta_wr_en` 沿写、首 µop 前可读；DBQ 镜像备选否决 | §4.2、§11.1 |
| A4 | **CLOSED** | Pass 3 冻结 token 分类 + raw 暴露 + 可替换谓词；导出全套 raw/token/返回点/mmu_en/exc_class_fetch；最终 canonical 位级表 + cause/mtval/CSR 由 Pass7 主笔 + P3-A 联签在 Pass7 实现前冻结；Pass3 不硬编码最终 cause/不写 CSR | §7.2、§11.1、§12.2 |
| A5 | **CLOSED** | 强制确定性生成：受管 IDU 经 vendor_surgery NWISA stage；未受管 IFU/IU/RTU/ct_core 经 `nwisa_surgery.py`（同硬门 `--check`）；anchor 匹配 pristine legacy 行（不得锚 UISA_P2 生成行）；单 owner P3-C；P3-B/D 只交 anchors/spec；P3-E 双 check + block audit 硬门 | §8.4、§10.2、§11.3、§11.4、§12.1 |
| A6 | **CLOSED** | 确认 NWISA C910 define 集精确 `{NWISA_FRONTEND, UISA_NWISA_PROFILE}`；`NWISA_FRONTEND` × 任意 `UISA_P2*`/`_SWITCH`/`UISA_SHADOW` 编译期互斥；Pass2 canonical transport 不组合进入 NWISA 构建；后端 NWISA 路径在 `NWISA_FRONTEND` 分支加法实现；Pass4/5 交接声明 | §10.1、§12.2 |
| A7 | **CLOSED** | P3-B 真实 vendor 源码逐项复核 RECON §7.4 1–7 + file:line 证据 + 定向 TB 作为 M3/M4 签核硬门；tap 内部修正无需 oracle；契约级变更须报 oracle 升版 | §8.2、§11.4 |
| A8 | **CLOSED（含 gate）** | 保守 `wmask=0000` 默认可接受；P3-B 必须复核 vendor 部分掩码信息并用真实 splice TB 证明异常 PC/边界正确（0/4/8/12、mid-bundle、跨行、redirect、no stale）；错误则修 tap/给精确掩码；D2 拥有 BFI halt/恢复语义、P3-D 测试、Pass7 最终 cause | §8.2 item4、§8.3、§11.1、§11.4 |
| A9 | **CLOSED** | 接受 lane 命名重映射并冻结 P3-B/C/D/E；删原名可选措辞；旧→新映射见 §12 抬头 | §12 抬头、§12.1 |
| A10 | **CLOSED** | `guard_pred[4:0]`=逻辑 p0..p31（p0/无 guard→guard_vld=0；idx≥32 违例）；`pred_hint[1:0]` bit0=guard hint（==`bht_pred`）、bit1 Pass3 强制 0（断言）；Pass5 物理 tag 参数化加法不重排 81-bit 视图、不预留更宽槽位 | §6.2、§7.1 |
| A11 | **CLOSED** | ① MMT depth 默认 64/范围 32..255/ref 1..255 硬顶 255/推荐 2 的幂；② **修正 pcfifo `PCF_DEPTH=32`、`PCF_ID_W=5` 固定（v1）**，sideband `pcfifo_id[4:0]` 固定，>32 须升版；③ MMT 读口实现自由保留（3 退休 + BJU 4 读口 + M4 报告）；④ **修正 flush 释放**：中心化 allocator 当拍/边沿原子释放全部 allocated-set（含 frontend 队列/DBQ/ROB 在飞）清 sideband、flush 拍禁 alloc/write，正常释放 = last-piece retire，Pass4 只换正常释放源，断言 0 live/无泄漏/无重复/无未分配/重用前无重写；删宽松读法 | §3.2、§3.3、§5.1、§5.2、§6.1、§6.3、§11、§13.1 |

- **OQ-P3-1..12**：全部并入上表对应裁决并在正文落文（OQ-P3-11 另确认：Pass 3
  占位异常 MMT `exception_class/exception_valid` 与 `fault_slot` 保持零填，
  `macro_t.exception_*` 为非法/取指占位权威，消费者读 `macro_t` 不读 MMT
  exception，Pass 4 原地补全 MMT） `[ADJ §6.2 OQ-P3-11]`。
- **新增 6.3-1 pcfifo 创建/id 时序**：已写入 §3.3/§5.1/§6.1/§6.2/§6.3
  （CF 宏 create/id 在 macro formation/egress 首 µop 前完成；sideband
  `pcfifo_id[4:0]` 最终值 == `create_idx`；IS/ROB 不改写；egress 被
  `create_ready` gating；非 CF 宏不占条目；5-bit 固定） `[ADJ §6.3-1]`。
- **残余 oracle 问题**：**NONE**（截至 v1.1 回写无新发现的契约级矛盾；
  若后续实现发现契约级冲突按流程 STOP-and-report + 契约升版）。

---

## 附录 A 引用锚点

- 裁决：`doc/arch/recon/pass3-adjudication.md` §0/§1（Q1–Q13、C1–C8）/§2/§3/§4；
  **§6 round-2 补遗（A1–A11、OQ-P3-1..12、§6.3 新增问题、§6.4 回写清单）**。
- 侦察：`doc/arch/recon/pass3-recon.md` §0/§1/§2/§3/§4/§5/§6/§7。
- 既有契约：`core/rtl/NWISA-DECODER-CONTRACT.md` §1/§2/§6.3/§6.4/§6.11/§8/§9；
  `doc/arch/README.md` §7/§8；`doc/arch/uop-spec.md` §1/§5/§9；
  `core/rtl/INTEGRATION4-CONTRACT.md`、`INTEGRATION5-CONTRACT.md`；
  `core/rtl/P2D-B3-REPORT.md`。
- 生成物：`core/generator/uisa_spec.py`（`CF_KIND`/`COMMIT_KIND`/`EXC_CLASS`/
  `MACRO_FIELDS`/`ISA_META_CORE_FIELDS`）；`core/generated/uisa_defs.v`
  （`UISA_ISA_META_*`/`UISA_MACRO_*`/`UISA_LUOP_*`）。
- D2/D3/D4：`core/rtl/NWDEC-D2-REPORT.md`、`NWDEC-D3-REPORT.md`、
  `NWDEC-D4-REPORT.md`；`core/rtl/ct_nwisa_ifu_tap.v`、`ct_nwisa_bfi_wrap.v`、
  `ct_nwisa_uop_map.v`、`ct_nwisa_uop_emit.v`。
- Vendor 锚点：`C910_RTL_FACTORY/gen_rtl/{ifu,idu,iu,rtu}/rtl/`（RECON §7.2）；
  `ctrl0/ifdp→ipdp` `ct_ifu_top.v:1000-1086,3071-3157,3419-3623`。

*（本契约由 P3-A 起草；变更需 oracle 复审 + 契约升版。过程注记与 oracle
问题候选见 `core/rtl/P3-A-NOTES.md`。）*
