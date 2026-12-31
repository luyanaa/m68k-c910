# Pass 3 侦察：PC / 长度与控制流元数据泛化

> 状态：**recon（只读侦察报告，2026-12-31）**。范围：Pass 2d 收口（tag
> `pass2-complete`，HEAD `31cbec7`）之后、Pass 3 立项之前的 C910 前端/后端
> PC、指令长度、控制流元数据与预测接口基座盘点。
> 本文只产出本文件，不写 RTL、不改契约/生成器、不 commit。所有路径相对
> `/home/yanlu/m68k-c910`；`IDU = C910_RTL_FACTORY/gen_rtl/idu/rtl/`，
> `IFU = C910_RTL_FACTORY/gen_rtl/ifu/rtl/`，`IU = C910_RTL_FACTORY/gen_rtl/iu/rtl/`，
> `RTU = C910_RTL_FACTORY/gen_rtl/rtu/rtl/`。
> 引用格式：`path:line`。凡未直接验证之处显式标 **（未验证）**。

---

## 0. 关键发现摘要

1. **C910 的 PC 在取指/分支/ROB 主链上是“半字粒度”的 40-bit 外部字节 PC**：
   `pcgen` 外部参数 `PC_WIDTH=40`（`IFU/ct_ifu_pcgen.v:370`），但内部
   `if_pc[38:0]` 实际只存 `PC[39:1]`（半字地址）；16B 行递增是
   `if_pc[38:3]+1`（`ct_ifu_pcgen.v:466-471`），重定向端口
   `iu_ifu_chgflw_pc[62:0]`、`rtu_ifu_chgflw_pc[38:0]`、`ifu_rtu_cur_pc[38:0]`
   均是 39-bit 半字 PC（`ct_ifu_pcgen.v:175-178, 408-416, 935-939`；
   `ct_ifu_top.v:278,300,412`）。
2. **长度假设链完整且多处独立**：ID 长度唯一定义为
   `decd_length = (x_inst[1:0]==2'b11)`（`IDU/ct_idu_id_decd.v:400-401`）；
   `IR_LENGTH` 只是 IR 字 bit 118 的位号参数，其值 1 bit（`IDU/ct_idu_id_dp.v:464,973`）；
   IS 把它换算成 **3-bit halfword** `pc_offset`（`IDU/ct_idu_is_dp.v:2703-2717`），
   折叠时求和后写进 ROB 40-bit entry 的 `[6:4]`（`RTU/ct_rtu_rob_entry.v:97,192,471,513`）；
   ROB/RTU 用该 halfword 步长重建退休 PC（`RTU/ct_rtu_rob_rt.v:2134-2173,2240-2242,2385-2392`）；
   BJU 另拷 1-bit `length`，未跳转目标按 `+{length,!length}` 半字加 1/2
   （`IU/ct_iu_bju.v:111,577,680-681`）；pcfifo entry 的 `length` 也只有
   1 bit（`IU/ct_iu_bju_pcfifo_entry.v:84,248,389,410`）。
3. **BJU 目标计算硬截断到半字、偏移只有 21 bit**：分支目标
   `ex1_pipe2_pc[39:1] + {{19{offset[20]}}, offset[20:1]}`（`ct_iu_bju.v:673-675`），
   跳转目标 `src0[39:0] + {{28{offset[11]}}, offset[11:0]}`（`:698-699`），
   均以 `[39:1]` 半字域运算并丢弃 offset bit0；而 NWISA 直接分支是
   **32-bit signed 字节偏移、基准 bundle 起始 PC、全宽字节加法**
   （`doc/arch/nwisa/decoder-arch-adjudication.md:58`；`NWISA-DECODER-CONTRACT.md:1707-1712`）。
   当前 BJU 在读入 `src0[63:0]`（`ct_iu_bju.v:116,194`）后只取低 40 bit 参与
   目标与 canonical 判定（`:698-718`），64-bit 间接目标“不静默截断”尚未闭合。
4. **pcfifo 是两级 32 项结构，不是“每指令一条”而是“每控制流一条”**：
   IFU `ct_ifu_pcfifo_if` 每拍生成 ≤2 条 40-bit `cur_pc/tar_pc` 预测条目
   （`IFU/ct_ifu_pcfifo_if.v:1025-1069`，无 length 字段）；BJU 侧
   `ct_iu_bju_pcfifo` 有 **32 entry**（`IU/ct_iu_bju_pcfifo.v:2237`，entry0..31
   实例 `:629..`、读 mux `:2323-2354`），创建时存 110-bit `{cur_pc[39:0],
   tar_pc[39:0],bht_pred,jal,jalr,dst_vld,jmp_mispred,chk_idx[24:0]}`，BJU EX2
   完成时写入 1-bit `length`（`ct_iu_bju_pcfifo_entry.v:248,362-410`）；写 51-bit
   `x_rt_read_data`，但 pop 给 ROB 的输出只有 **48 bit**
   （`ct_iu_bju_pcfifo.v:156-158,2641-2674`，`RTU/ct_rtu_rob_rt.v:269-271,1003`）。
   `length` 值到 ROB 即 `rob_read0_pcfifo_data[47]`
   （`RTU/ct_rtu_rob_rt.v:2072`）。
5. **`macro_t` 已有 7-bit `inst_len`，但没有全宽 PC 字段**：U0 把
   `macro_t` 47→49 bit、`inst_len` 5→7 bit（`core/generated/uisa_defs.v:596-604`；
   `core/generator/uisa_spec.py:475-481`），D4 映射置 `pc_off=0`、
   `inst_len=DBR.len`、`control_flow_kind=CF_*`、`commit_kind=GROUP`
   （`core/rtl/ct_nwisa_uop_map.v:1088-1115`；`NWDEC-D4-REPORT.md:127`）；
   但 49-bit `macro_t` 仍只有 15-bit legacy `pc_off`，输出仅
   `pkt_macro_t[4*49-1:0]`（`core/rtl/ct_nwisa_uop_emit.v:65,282`），全宽
   bundle PC 仍作为独立 DBR 字段 `dbr_bundle_pc[PC_W-1:0]`
   （`ct_nwisa_decode_core.v:88,261`）存在。**PIN-1 的全宽 PC 旁路和
   `uop-spec.md` §9 遗留的 `sequential_pc` 归属尚未落 RTL**。
6. **Pass 3 的可加性边界取决于“默认 RV64 netlist 逐位不变”是否允许使用
   profile/ifdef 切换宽化共享信号**：既有 Pass 2 契约冻结了
   P2X(57)/P2BX(84) 布局、`UISA_SHADOW` 下 162-bit luop / 47-bit macro_t 视图
   （`core/rtl/INTEGRATION5-CONTRACT.md:10-13,100-113`；
   `core/rtl/P2D-UISA030-REPORT.md:172-189`）。若 Pass 3 扩宽 pcfifo/IR/ROB
   共享信号，默认构建必须走到不变的 legacy 分支（ifdef/参数默认值），否则
   违反一票否决项（`NWISA-DECODER-CONTRACT.md:50-56`）。
7. **Pass 3 与 Pass 4 的 `commit_kind/control_flow_kind` 边界存在文字冲突**：
   README 把“commit_kind/control_flow_kind 生效”列在 Pass 3
   （`doc/arch/README.md:139-140`），而 ADJ §2.8.3 明确把 **Macro ROB/GROUP
   原子提交/isa_meta/中断边界** 列入 Pass 4（`ADJ:564-566`），Pass 3 只负责
   元数据载体泛化（ADJ:551-563）。须 oracle 裁定“生效”的准确边界（见 §6 Q1）。

---

## 1. 目标与退出标准

### 1.1 冻结定义（Pass ladder + decoder PIN 清单）

- **Pass ladder 定义**（`doc/arch/README.md:139-140`，逐字）：
  > “Pass 3 PC/长度与控制流元数据泛化：去除 16/32-bit LENGTH 位假设，
  > ROB PC 恢复改走 macro 元数据；commit_kind/control_flow_kind 生效。”
- **Decoder 侧最小泛化（ADJ §2.8.3，`doc/arch/nwisa/decoder-arch-adjudication.md:549-563`）**：
  1. 全宽 bundle PC 旁路（pcfifo/Macro Table 每 macro 一条；IR_PC/`pc_off`
     不再权威）+ bundle len 7-bit（`macro_t.inst_len`）贯穿 ID/IR/IS/ROB；
  2. ROB PC 恢复去掉 3-bit halfword `pc_offset` + `IR_LENGTH` 1-bit 依赖，
     改按 macro PC+len（或 sequential PC）；
  3. BJU offset 21-bit halfword → **32-bit signed byte**（`imm[31:0]`）+
     全宽字节加法 + 越界/canonical 检查；基准 = bundle 起始 PC；
  4. pcfifo 条目每 CF bundle 一条，length 7-bit、全宽 PC、CF kind/pred hint；
  5. 为 NWISA 分支/链接/trap 返回提供 bundle PC/len 路径（call r31=PC+len，
     trap 下一入口，fault 重执行入口）；
  6. 64-bit 间接目标通路（BJU 读 GPR 全值 + 对齐/canonical 检查）。
  - 诚实终局：64-bit PC 全链（`PC_W` 参数化）后续扩展；v1 40-bit +
    canonical 检查可满足 C910/Sv39 语义，不静默截断（ADJ:560-562）。
- **契约 §8.4 逐条 PIN 绑定**（`core/rtl/NWISA-DECODER-CONTRACT.md:1762-1781`）：
  PIN-1 全宽 PC 旁路 + `inst_len` 7-bit 贯穿 ID/IR/IS/ROB；
  PIN-2 ROB PC 恢复去 `pc_offset`/`IR_LENGTH`；
  PIN-3 BJU offset 21-bit halfword → 32-bit signed byte + 全宽字节加法 +
  越界/canonical，基准 bundle 起始 PC；
  PIN-4 pcfifo 每 CF bundle 一条，length 7-bit、全宽 PC、CF kind/guard/pred hint；
  PIN-5 NWISA 分支/链接/trap 返回 bundle PC/len 路径；
  PIN-6 64-bit 间接目标通路（BJU 读 GPR 全值 + 对齐/canonical 检查）；
  NWISA 自有 BIQ 载荷视图，冻结 P2X/P2BX 84-bit 布局一字节不改。
- **相关裁决**：
  - ADJ #3（PC 宽度/目标语义，ADJ:58）：v1 实现宽度 40-bit；64-bit 间接目标
    完整送入 BJU/取指，不静默截断；直接分支 signed 32-bit 字节偏移；
    BJU offset 21-bit halfword → 32-bit byte 及 pcfifo/BJU/BIQ 扩展属 Pass 3 前置。
  - ADJ #4（`inst_len` 载体，ADJ:59）：`macro_t.inst_len` 7 bit；`pc_off[14:0]`
    保持 legacy 镜像；ROB 3-bit halfword `pc_offset` 由 Pass 3 改 macro PC+len；
    `IR_LENGTH` 对 NWISA 无意义；pcfifo entry length 1→7 bit。
  - ADJ #13（预测接口，ADJ:68）：BTB/L0-BTB/ind-BTB 目标扩到 `PC_W`；BHT
    per-bundle guard 结果预测；RAS 12 项、条目宽 `PC_W`、call push=PC+len；
    pcfifo 每 CF bundle 一条、length 7-bit、全宽 PC/CF kind/guard/pred hint；
    prediction 一律 hint-only。
  - 契约 §8.1-§8.3（`NWISA-DECODER-CONTRACT.md:1700-1760`）：`PC_W` 默认 40、
    可取 40..64；不得写死 15/40-bit；直接 `jmp/call`=bundle_pc+sext(imm32)；
    call 链接=r31=bundle_pc+bundle_len；返回点元数据来源 macro PC+len+CF。

### 1.2 Pass 3 的退出标准（本 recon 建议，待 oracle 冻结）

1. **契约冻结**：Pass 3 契约（PC 表示、PC_W、len 载体、pcfifo entry 格式、
   PC/len/CF 在 ID/IR/IS/ROB/BJU 的传输与消费者）落文并由 oracle 关闭 §6 问题。
2. **默认 RV64 构建逐位不变**：无 NWISA define 的默认构建 netlist/行为与
   `pass2-complete` 基线一致（token identity + baseline/floor 全绿）。
3. **基座泛化可验证**：在 NWISA/profile 构建（或经 oracle 批准的可加性路径）中，
   - 全宽 bundle PC（至少 40-bit byte PC）与 7-bit byte len 从 IFU/pcfifo/ID/IR/IS
     贯通到 ROB/RTU；
   - ROB 退休 PC 恢复走 macro PC+len（不再使用 3-bit halfword `pc_offset` +
     `IR_LENGTH`）；
   - BJU 接受 32-bit signed 字节偏移并作全宽字节加法、对齐/范围/canonical 检查；
   - pcfifo 每 CF bundle 一条（30..64-bit `PC_W` + 7-bit len + CF kind/guard hint）；
   - call r31=PC+len、trap 下一入口、fault 重执行入口的元数据路径可观测；
   - 64-bit 间接目标（GPR 全 64-bit）不静默截断（完整送入判定/异常路径）。
4. **验证**：新增定向/随机 PC-len-CF 差分用例与断言通过；NWISA D2/D3/D4 独立链
   继续通过；真实 C910 shadow 集成按依赖（D2+D3+D4+Pass 3）推进，若未具备
   Pass 4/5/6/7 条件，不得声称端到端 switch 执行完成（ADJ:546、契约 §1.3）。
5. **不越界**：Pass 4/5/6/7 的物理实现不纳入 Pass 3 交付（见 §1.3）。

### 1.3 Pass 3 **不是**什么（边界澄清）

- **不是 Pass 4**：Macro ROB/µop ROB 双层退休、单 macro 展开 ≤64 µop、
  GROUP 原子提交（任一 fault 全 macro 不提交）、bundle 边界中断采样、
  min fault_slot 仲裁、isa_meta 表（核心记录+512-bit sidecar）、trap/fault
  返回点二分、跨拍 continuation 聚合——这些属 Pass 4
  （ADJ:564-566；`NWISA-DECODER-CONTRACT.md:1782-1786`）。
  Pass 3 只负责为它们提供**正确的 PC/len/CF 元数据载体与 BJU/pcfifo/BIQ/ROB 通路**。
- **不是 Pass 5**：PRED RAT/PRF、64 GPR RAT/PRF、TEMP slice、BJU 谓词 guard
  读/执行、NOP/carry/PRED_OP、64-bit 目标/canonical fault 的**执行**、
  `MERGE64`/`MERGE_W32` 写回——属 Pass 5（ADJ:567-571；
  `NWISA-DECODER-CONTRACT.md:1786-1788`）。Pass 3 只落“数据通路/元数据”与
  BJU 目标载体，不执行 guard（guard 提示可为 hint-only）。
- **不是 Pass 6/7**：LSU `.be/.so`/ldx/stx/AMO 排序/SC 侧信道（Pass 6）；
  异常分类/特权/CSR mtval/cause 最终映射/上下文保存（Pass 7）
  （ADJ:573-577；契约 `:1788-1792`）。取指 cause↔EXC_CLASS 对齐 ADJ 明示
  由 D2/Pass3/7 分担（ADJ:825；`NWISA-DECODER-CONTRACT.md:204`），但 Pass 3
  是否触碰 vendor `ID_EXPT_VEC` 细节见 §6 Q12。
- **不是 legacy 路径删除**：
  - `pass2-plan.md:8` 把“legacy decoder 与反汇编器删除”列为 Pass 2 整体退出
    标准，但 `:14` 明确本 pass 不删 legacy pipe2 decoder/BIQ opcode；实际
    P2 各契约均保留 opcode 字段作 detector 参照（`INTEGRATION3-CONTRACT.md:14`、
    `INTEGRATION4-CONTRACT.md:23`、`INTEGRATION5-CONTRACT.md:40`）。
    BIQ recon 记录“删除 opcode = 删除/停用 legacy pipe2 decoder + p2det
    legacy_opcode 分类”，时机由 oracle 定（`biq-transport-recon.md:604-612`）。
  - `INTEGRATION2-CONTRACT.md:98` 明确 p2map 是过渡产物，**BJU 重编码为
    canonical 接口时（Pass 5 或显式跟进）删除**。因此 Pass 3 不应假定
    legacy decoder/disassembler 删除已完成；应保留其默认 RV64 行为或按
    oracle 裁定处理。
- **不是 16/32-bit RVC 预译码/IBUF 的完整重写**：IFU 的 RVC halfword/
  `32_start`/precode 语义替换属 D2 + Pass 3 接口协作面（D2 报告
  `NWDEC-D2-REPORT.md:188-193` 与 `ct_nwisa_ifu_tap.v:14-17` 将真实 splice
  列为 Pass 3 待办），但 NWISA 前端取指路径的完整实现（FAB/framer/DBQ）
  已在 D2/D3/D4 完成于独立模块；Pass 3 只负责 PC/长度/offset/CF/pcfifo 等
  被 decoder PIN 明确要求的泛化与接缝。

### 1.4 `commit_kind` / `control_flow_kind` “生效”的调和（登记为 OQ-1）

- **事实**：D4 已产出 `macro_t.commit_kind=GROUP`、`macro_t.control_flow_kind`
  = CF_KIND（direct jmp/call/ret/indirect jmp/trap/seq），并冻结在 49-bit
  macro_t（`ct_nwisa_uop_map.v:1090-1115`；`uisa_spec.py:328-333`；
  `NWISA-DECODER-CONTRACT.md:1730-1740`）。但 C910 现有 ROB/RTU 没有
  `commit_kind` / `control_flow_kind` 字段，只有 1-bit `ROB_SPLIT`、
  `ROB_BJU`、`ROB_PCFIFO`、`pc_offset`、pcfifo 的 `condbr/jmp/pcall/pret`
  （`RTU/ct_rtu_rob_entry.v:80-100`；`IU/ct_iu_bju_pcfifo_entry.v:47-53,80-90`）。
- **Pass 3 可交付的“生效”**：把 macro PC/len/CF kind（及 `commit_kind` 的
  透传或旁路）进入 pcfifo/BIQ/ROB 可见通路，使消费者可读取；`control_flow_kind`
  可作为 pcfifo/BJU/ROB 的显式类型字段；“correctness/atomic commit gating”
  由 Pass 4 Macro ROB 执行。
- **冲突点**：README:140 的“commit_kind/control_flow_kind 生效”若被解释为
  “commit 语义/CF 行为立即由它们驱动”，则与 ADJ Pass 4 的 GROUP 原子提交/
  Macro ROB 归属冲突（且 Pass 3 没有 Macro ROB 载体）。需 oracle 明确：
  Pass 3 仅要求元数据可见/完整，还是要求在现有 C910 ROB 上增加
  `commit_kind`/CF 消费逻辑？见 §6 Q1。

---

## 2. 基座事实清单（substrate inventory）

### 2.1 PC 表示、宽度与全链路径

#### 2.1.1 取指侧（IFU）

| 事实 | 证据 |
|---|---|
| `pcgen` 外部 `PC_WIDTH=40`（40-bit 字节 PC），内部 PC 半字化 | `IFU/ct_ifu_pcgen.v:370`（参数）；`:236-244,487-493`（`if_pc[38:0]` 寄存）；`:466-471`（16B 行递增 `if_pc[38:3]+1`） |
| 重定向入口宽度不一致：BJU `iu_ifu_chgflw_pc[62:0]`（63 bit）、RTU `rtu_ifu_chgflw_pc[38:0]`（半字 39 bit）、`had_ifu_pc[38:0]`、`vector_pcgen_pc[38:0]` | `ct_ifu_pcgen.v:175-178`（输出端口）；`:408-416`（优先级 mux，`iu_ifu_chgflw_pc` 取 `[15:0]` 片段参与 `pc_bus`）；`:487-493`（`if_pc`）；`:514-515`（高 24-bit `if_pc_high_spe` 取自 `iu_ifu_chgflw_pc[62:39]`） |
| `pc_bus` 仅 16-bit 参与 mux；`pcgen_icache_if_index[15:0]` | `ct_ifu_pcgen.v:244,335,433-458,1049` |
| `ifu_mmu_va[62:0]` 由 24-bit 高扩展 + 39-bit 半字 PC 组成；`if_pc_high_spe_vld` 时用 BJU 63-bit 高段 | `ct_ifu_pcgen.v:881-884`；`:503-530` |
| IFU→RTU 当前 PC 是 39-bit 半字 PC：`ifu_rtu_cur_pc[38:0]` | `ct_ifu_pcgen.v:175-178,935-939`；`ct_ifu_top.v:412` |
| IFU→ID 字：3×73-bit；`ID_PC[63:49]` 为 15-bit 低段 PC；`ID_PC` 参数=63；`ID_OPCODE[31:0]` | `IFU/ct_ifu_ibdp.v:1810-1838`（参数）；`:2822-2824`（输出打包）；`ct_ifu_top.v:381-386` |
| `ibuf_ibdp_inst*_pc` / `ibuf_pop_inst*_pc` / `entry_create_pc` 均为 15-bit；IBUF 32×16b halfword | `IFU/ct_ifu_ibuf.v:314-365,482,499,516,3190`（`ENTRY_NUM=32`）；`IFU/ct_ifu_ibuf_entry.v:72-88,180-200`（字段注释含 `32_start`）；PC 单位**推断为半字地址**（未逐位验证，需 Pass 3 复核） |
| RVC 预译码按 `data[1:0]==2'b11` 推导 32/16-bit 起始与 `bry0/bry1` | `IFU/ct_ifu_precode.v:236-253`（`h1_bry1_32` 等）；`:265-275`（`bry0`）；IBUF 弹出 `retire_num_pre` 按 halfword +3..+6（`ct_ifu_ibuf.v:3396-3414`）、`pop_h*_32_start`（`:5640-5648`）；prior recon `nwisa-frontend-recon.md:24-28,145-152` |
| 取指带宽/IBUF 容量：IF 128-bit/拍（8 halfword）、IBUF 32×16-bit=512 bit；一个 512-bit bundle 占满整个 IBUF | `IFU/ct_ifu_ibuf.v:3190,3438-3440`；`nwisa-frontend-recon.md:14-18,122-128` |
| 预测器目标宽度：BTB target 20-bit/tag 10-bit；L0-BTB entry target 20-bit；RAS 38:0 半字 PC；ind-BTB target 20-bit | `IFU/ct_ifu_btb.v:66,78-79,92-105,365-366`；`IFU/ct_ifu_l0_btb.v:477-499`；`IFU/ct_ifu_ras.v:55-65,70-125,252`；`IFU/ct_ifu_ind_btb.v:70,283-287` |

#### 2.1.2 ID/IR/IS

| 事实 | 证据 |
|---|---|
| ID 输入 3×73-bit；`ID_PC=63`；ID→IR 把 `ID_PC[63:49]` 拷到 `IR_PC[167:153]`（15 bit） | `IDU/ct_idu_id_dp.v:100-111,425,447,960,1046,1131` |
| IR 字 178-bit；`IR_PC=167`（`[167:153]` 15 bit）；`IR_LENGTH=118`（1-bit 值） | `IDU/ct_idu_id_dp.v:442-464`；`IDU/ct_idu_ir_dp.v:1089-1111`；ID 长度赋值 `ct_idu_id_dp.v:973,1059,1144`（异常路径 `:1250,1280,1310`） |
| IR→IS 4×271-bit；`IS_LENGTH=203`、`IS_PCFIFO=202`、`IS_PCALL=201`、`IS_LSU_PC=199`（`[199:185]` 15 bit） | `IDU/ct_idu_ir_dp.v:1186,1228-1232,2111-2118`（实例 0；1/2/3 在 `:2206-2394`） |
| IS 另存 `IS_RTS`、`IS_BJU`、`IS_SPLIT` 等；`IS_PC` 实为 `IS_LSU_PC` 低 15 bit 给 LSU | `IDU/ct_idu_is_dp.v:1615-1629`；`ct_idu_ir_dp.v:2117-2118`；LSIQ 传递 `ct_idu_is_dp.v:6235,6289,6338` |
| LSU 使用 15-bit `LSIQ_PC`/`IS_LSU_PC`（用途/宽度 15 bit；是否仅 debug/mtval 需 Pass 3/7 复核，**未全面追踪下游**） | `IDU/ct_idu_is_dp.v:1619,6235`；`ct_idu_is_biq_entry.v` 无 PC 字段 |
| ID 长度定义 `decd_length=(x_inst[1:0]==2'b11)`；`x_length=decd_length` | `IDU/ct_idu_id_decd.v:400-401`；split/fence 伪指令硬写 `IR_LENGTH=1'b1`（`IDU/ct_idu_id_fence.v:353,367,402,419,445`；`ct_idu_id_split_long.v:1230...`）；short split 写 `IR_LENGTH=!jal_cjalr`（`ct_idu_id_split_short.v:324,350`） |
| **recon 勘误**：prior `idu-inventory.md` 称 `IR_PC` 为 14 bit，但 `IR_PC:IR_PC-14` 实际为 15 bit（`IDU/ct_idu_id_dp.v:447,960`、`ct_idu_ir_dp.v:1094,2118`）；prior `nwisa-frontend-recon.md:360` 的 15-bit 说法正确 | 见上述行；本 recon 按 15-bit 记录 |

#### 2.1.3 ROB / RTU（PC 恢复与退休/异常 PC）

| 事实 | 证据 |
|---|---|
| ROB entry 40-bit payload，**64 entries**（entry0..entry63）；`ROB_PC_OFFSET=6`；`pc_offset[2:0]` 存于 `[6:4]` | `RTU/ct_rtu_rob_entry.v:97,192,451-491,513`；`RTU/ct_rtu_rob.v:6003-6018`（entry63）；`RTU/ct_rtu_rob_rt.v:970-1003`；prior `rtu-lsu-cp0-inventory.md:7-10` |
| IS 计算 `pc_offset = (IS_SPLIT||IS_BJU)?0 : (IS_LENGTH?2:1)`（halfword）；折叠时累加 | `IDU/ct_idu_is_dp.v:2703-2717`；求和 `:2770-2774,2918-2923,3147-3149`；写 ROB `:2847,2875,2903,3020,3048,3076,3104,3132,3216,3244,3272,3310` |
| pcfifo vld 按 `ROB_PCFIFO` 发起；ROB 输入 `iu_rtu_pcfifo_pop*_data[47:0]`；`rob_read*_next_pc[38:0]=pcfifo_data[39:1]` | `RTU/ct_rtu_rob_rt.v:1483-1485,1712-1739`；端口 `:269-271,574-576`；`ROB_PCFIFO=10`（`:990`） |
| ROB 当前 PC 用 39-bit `addend0` + 5-bit halfword `addend1` 表示；`rob_cur_pc = addend0 + addend1` | `RTU/ct_rtu_rob_rt.v:537-541,674-675,2340-2392` |
| 退休 slot0/1/2 当前 PC：slot0=`rob_cur_pc`（特殊 split fof flush 用 `+2`）；slot1/2 由 `pc_offset[4:0]` 累加 | `RTU/ct_rtu_rob_rt.v:2134-2173`；`rob_retire_inst1_cur_pc` `:2266-2267`；`rob_retire_inst2_cur_pc` `:2302` |
| 分支退休 `bju_inc_pc = cur_pc + {37'b0, bju_length, !bju_length}`（仅 +2/+4 字节，即半字 +1/+2）；`bju_length` 取自 pcfifo bit47 | `RTU/ct_rtu_rob_rt.v:2071-2072,2240-2242` |
| `rob_cur_pc` 更新来自 `ifu_rtu_cur_pc_load`、retire entry 更新、ROB flush；`retire_rob_split_fof_flush` 加 `+5'd2` halfword | `RTU/ct_rtu_rob_rt.v:2359-2361,2348-2357,2385-2392` |
| 异常 `mtval`：取指/MMU 异常用 `{rob_retire_inst0_cur_pc[38:0],1'b0}`，跨页 high-half 用 `rob_retire_inst0_next_pc[38:11],12'b0` | `RTU/ct_rtu_retire.v:1216-1232` |
| `retire_inst0_epc`：异常/断点取 `cur_pc`，否则 `next_pc`；`rtu_cp0_epc` 右移拼 bit0，40-bit sign/zero 扩展 | `RTU/ct_rtu_retire.v:1315-1325` |
| `rtu_ifu_chgflw_pc[38:0] = rob_retire_inst0_cur_pc[38:0]`（半字 PC，无高 24 bit） | `RTU/ct_rtu_retire.v:1582`；端口 `:580`；`ct_ifu_top.v:300` |

#### 2.1.4 BJU / BIQ / 链接写路径

| 事实 | 证据 |
|---|---|
| BJU 输入 `idu_iu_rf_pipe2_length`（1 bit）、`offset[20:0]`（21 bit halfword）、`pcall`、`rts`、`src0[63:0]`、`src1[63:0]` | `IU/ct_iu_bju.v:111-124`；`IDU/ct_idu_rf_dp.v:3345-3352`（输出） |
| BJU EX1 锁存 `ex1_pipe2_pc[39:0]` 来自 `pcfifo_bju_pc[39:0]`（pcfifo 读 67-bit 的 `[39:0]`） | `IU/ct_iu_bju.v:558-601`；`IU/ct_iu_bju_pcfifo.v:2360,2441` |
| 分支目标：taken=`pc[39:1] + sext(offset[20:1])`（halfword）；untaken=`pc[39:1] + {length,!length}`（+1/+2 halfword）；`tar_pc[38:0]` 半字 | `IU/ct_iu_bju.v:673-684,724-727` |
| 跳转目标：`src0[39:0] + sext(offset[11:0])`（byte 加但有 12-bit 偏移）；`src0[63:0]` 仅参与 canonical 上界判断 | `IU/ct_iu_bju.v:698-718` |
| 越界/canonical：分支 `bju_br_page_fault = mmu_en && (tarpc[38]^tarpc[37])`；跳转 `bju_jump_tarpc_no_overflow` 检查 `[39:38]` 与 `src0[63:38]` 四种符号扩展 | `IU/ct_iu_bju.v:688-690,702-713` |
| `iu_ifu_chgflw_pc[62:0]={tar_pc_msb[23:0],tar_pc[38:0]}`（63 bit，半字 + 24-bit 高段）；`iu_ifu_cur_pc[38:0]=ex2_pipe2_cur_pc` | `IU/ct_iu_bju.v:1010-1012` |
| BJU EX2 给 pcfifo 完成数据：`pc={tar_pc[38:0],1'b0}`（40-bit byte PC）、`length` 1-bit、`condbr/jmp/pcall/pret`、`bht_*` | `IU/ct_iu_bju.v:974-984`；EX3 同构 `:1107-1116` |
| BJU 自己的 `pcall/pret` 是送入 pcfifo/RTU retire 的标志；JAL/JALR 的**链接寄存器值**实际由 ID short-split 生成一个 pseudo-auipc 片（SPECIAL 单元） | `IU/ct_iu_bju.v:191-193,212-216,940-942`；`IDU/ct_idu_id_split_short.v:308-324`（imm=12'd2/4 硬编码）；`IU/ct_iu_special.v:301-315,355-363`（`special_ex1_pc` 来自 `bju_special_pc[39:0]`，`special_auipc_rslt = pc_addend + sext(imm)`） |
| `bju_special_pc[39:0]` 来自 pcfifo `pcfifo_special_data[39:0]`（按 pid 读 67-bit 条目） | `IU/ct_iu_bju_pcfifo.v:2360,2441`；`IU/ct_iu_special.v:64,131,315` |
| BIQ 82-bit 布局含 `PCALL[68]`、`RTS[67]`、`PID[66:62]`、`LENGTH[61]`、`OPCODE[31:0]`；无全 PC、无 CF kind、无 32-bit byte offset 字段 | `IDU/ct_idu_is_biq_entry.v:239-263`；`IDU/ct_idu_is_dp.v:5941-5980`（BIQ create 映射） |
| RF pipe2 legacy decoder 从 `BIQ_OPCODE` 提取 21-bit `offset[20:0]`（6-bit `decd_imm_sel`，含 21-bit halfword B/J/C 立即数） | `IDU/ct_idu_rf_pipe2_decd.v:55-97`；`IDU/ct_idu_rf_dp.v:3240-3280`（在 `UISA_P2` shadow 中有 `p2map` 21-bit offset；`UISA_P2_SWITCH` 换成 uop offset） |
| Pass 2 冻结 P2X(57)/P2BX(84) 布局，NWISA 自己的 BIQ 视图留 D4/Pass5；P2X `imm[31:0]` 已完整但 `p2map` 只输出 `offset[20:0]=p2x.imm[20:0]` | `core/generator/uisa_spec.py:519-...`；`core/rtl/ct_idu_uop_p2map.v:57-60`（`offset[20:0]=p2x[IMM_LO+20:IMM_LO]`）；`INTEGRATION2-CONTRACT.md:98`；`NWISA-DECODER-CONTRACT.md:1775-1779` |

#### 2.1.5 总结：PC 宽度使用点统计（按主体）

- **40-bit 字节 PC 使用点**：pcgen（`PC_WIDTH=40`、`pc_bus[15:0]` 低段、
  `ifu_rtu_cur_pc` 半字）、IFU pcfifo create `cur_pc/tar_pc[39:0]`、
  BJU pcfifo entry `pc[39:0]`、BJU `ex1_pipe2_pc[39:0]`、ROB `next_pc` 取自
  pcfifo `[39:1]`、`rob_retire_inst*_pc` 40-bit pad、special PC 40-bit。
- **39-bit 半字 PC 使用点**：pcgen `if_pc[38:0]`、`ifu_rtu_cur_pc[38:0]`、
  `rtu_ifu_chgflw_pc[38:0]`、BJU `ex1_pipe2_pc[39:1]`/`tar_pc[38:0]`、
  ROB `rob_cur_pc[38:0]`、retire slot PC、RAS `[38:0]`。
- **63/64-bit PC 相关点**：BJU `iu_ifu_chgflw_pc[62:0]`、`ifu_mmu_va[62:0]`、
  `if_pc_high_spe[23:0]`、`rtu_cp0_epc/mtval[63:0]`、BJU `src0[63:0]`；
  但内部运算多数截回 `[39:0]`/`[38:0]`（BJU target `:698-718`、
  special `:355-363`）。
- **15-bit PC 低段**：IFU→ID 73-bit 的 `ID_PC[63:49]`、IR `IR_PC[167:153]`、
  IS `IS_LSU_PC[199:185]`、LSIQ `LSIQ_PC`；仅作低偏移/LSU 用途，
  **不是全 PC**（`IFU/ct_ifu_ibdp.v:2822-2824`；`IDU/ct_idu_id_dp.v:960`；
  `IDU/ct_idu_ir_dp.v:1094,2118`）。
- **pcfifo / BJU / RTU 合计**：pcfifo `IFU/ct_ifu_pcfifo_if.v`（2 路由 40-bit）、
  `IU/ct_iu_bju_pcfifo.v`（32 entry，110-bit create / 67-bit read / 51-bit rt /
  48-bit pop）、`IU/ct_iu_bju_pcfifo_entry.v`（1-bit length / 40-bit pc）、
  3 个寄存器文件/旁路、BJU EX1/EX2/EX3、ROB 3 个 retire slot + cur_pc。

### 2.2 指令长度 / 偏移假设全清单（含 16/32-bit 与 halfword）

| # | 假设 | 位置（vendor / core） |
|---|---|---|
| L1 | 长度由低 2 位 `==2'b11` 判定（仅 16/32-bit） | `IDU/ct_idu_id_decd.v:400-401` |
| L2 | 长度 1 bit 在 IR bit 118 | `IDU/ct_idu_id_dp.v:464,973,1059,1144`；`ct_idu_ir_dp.v:1111,2114`；`ct_idu_is_dp.v:1615`（`IS_LENGTH=203`） |
| L3 | 若干伪指令硬写长度=1（4B） | `IDU/ct_idu_id_fence.v:353,367,402,419,445`；`ct_idu_id_split_long.v:1230...`（多处）；`ct_idu_id_split_short.v:324,350` |
| L4 | IS `pc_offset[2:0]` = halfword 步长 1/2，split/BJU=0；折叠求和 | `IDU/ct_idu_is_dp.v:2703-2717,2770-2774,2918-2923,3147-3149` |
| L5 | ROB entry `pc_offset[2:0]` at bits[6:4] | `RTU/ct_rtu_rob_entry.v:97,192,471,513`；`IDU/ct_idu_is_dp.v:2023`；`RTU/ct_rtu_rob_rt.v:990,994` |
| L6 | ROB 退休当前 PC 按 halfword `addend1` 累加 `+5'd2` 步进；`rob_cur_pc` 加法 | `RTU/ct_rtu_rob_rt.v:2134-2173,2348-2392` |
| L7 | 分支退休增量 `+{length,!length}`（+1/+2 halfword） | `RTU/ct_rtu_rob_rt.v:2240-2242`（`length` 来自 `:2072`） |
| L8 | BJU `length` 1 bit；未跳转目标 +1/+2 halfword | `IU/ct_iu_bju.v:111,188,577,680-681` |
| L9 | BJU pcfifo entry `length` 1 bit（创建时 0，EX2 完成写 1-bit） | `IU/ct_iu_bju_pcfifo_entry.v:50,84,248,362-410`；`IU/ct_iu_bju.v:983,1115` |
| L10 | pcfifo pop 给 RTU 的 48-bit 数据中 bit47=length | `IU/ct_iu_bju_pcfifo.v:2641-2674`；`RTU/ct_rtu_rob_rt.v:2072` |
| L11 | BJU 分支/跳转 offset 仅 21 bit halfword；target 用 `pc[39:1]` | `IU/ct_iu_bju.v:112,189,673-675,698-699` |
| L12 | BIQ `BIQ_LENGTH=61`（1 bit） | `IDU/ct_idu_is_biq_entry.v:247,390,432`；`ct_idu_is_dp.v:5944,5964,5980` |
| L13 | RF pipe2 legacy decoder 从 opcode 生成 21-bit halfword offset | `IDU/ct_idu_rf_pipe2_decd.v:55-97`；`ct_idu_rf_dp.v:3232-3280` |
| L14 | split_short pseudo-auipc 链接值用常量 `12'd2` / `12'd4`（c.jalr / jal） | `IDU/ct_idu_id_split_short.v:308-324` |
| L15 | IFU RVC predecode 每 halfword `32_start` 位图，IBUF 32×16b 半字存储；每拍弹 3 条指令，按 halfword +3..+6 步进；`pcfifo_if` 目标随 halfword | `IFU/ct_ifu_precode.v:236-275`；`IFU/ct_ifu_ibuf.v:3190,3396-3414,5640-5648`；`IFU/ct_ifu_ibuf_entry.v:180-200`；`IFU/ct_ifu_pcfifo_if.v:96,293-299`（`ind_br_offset[20:0]`） |
| L16 | `macro_t.inst_len`：U0 默认 profile 已 7-bit（49-bit macro_t）；`UISA_SHADOW` 保留 5-bit/47-bit 旧视图 | `core/generated/uisa_defs.v:414-422`（47/5-bit shadow）；`:596-604`（49/7-bit 默认/NWISA）；`core/generator/uisa_spec.py:475-481`；`P2D-UISA030-REPORT.md:172-189` |
| L17 | DBR len 7-bit `dbr_len_bytes`；D4 `macro_t.inst_len=len_bytes` | `core/rtl/ct_nwisa_decode_core.v:75,89,262`；`core/rtl/ct_nwisa_uop_map.v:1091`；`NWDEC-D4-REPORT.md:127` |

### 2.3 pcfifo 结构（entry 字段、深度、写/读接口）

**两级结构**（不是同一 FIFO 的两个端口；IFU 预测创建 + BJU 执行完成/退休 pop）：

| 级/模块 | 结构与字段 | 证据 |
|---|---|---|
| IFU `ct_ifu_pcfifo_if` | 输入 8 halfword cur_pc[38:0]、`hn_jal/jalr/con_br/dst_vld/pc_oper`、`ind_br_offset[20:0]`、`vghr[21:0]`；输出 create0/1 各 `cur_pc[39:0]`、`tar_pc[39:0]`、`bht_pred`、`chk_idx[24:0]`、`jal/jalr/dst_vld/jmp_mispred/en/gateclk_en`；**无 length/CF kind**；`PC_WIDTH=40`；目标计算 `{ind_target_pc[38:0],1'b0} - sext(offset[20:0])`（半字域偏移） | `IFU/ct_ifu_pcfifo_if.v:42-124`（端口）；`:252,293-299`（参数/目标）；`:1025-1069`（create0/1 赋值） |
| BJU `ct_iu_bju_pcfifo` | **32 entries**（entry0..31；`pcfifo_full=|(create5_ptr & entry_vld[31:0])`）；create 指针 one-hot 32-bit，3 个 create ptr；每 entry create 数据 **110 bit**（`cur_pc[39:0],tar_pc[39:0],bht_pred,jal,jalr,dst_vld,jmp_mispred,chk_idx[24:0]`）；BJU 读回 **67 bit** `x_rf_read_data`；RTU 读回 **51 bit** `x_rt_read_data`（含 length 等）；输出给 RTU `iu_rtu_pcfifo_pop0/1/2_data[47:0]`（**高 3 bit vld/flush/cmplt 被丢弃**，但 length 在 bit47） | `IU/ct_iu_bju_pcfifo.v:165-193`（寄存器）；`:2237`（full）；`:1677-1693`（`ifu_create*_data` 110-bit 组装）；`:1826-1842`（字段解码）；`:1852-1863`（create en）；`:1869-1926`（create0/1/2 数据/PC mux）；`:2323-2363`（RF read mux）；`:2441`（special pc）；`:2488-2506`（EX2/EX3 bypass 48-bit）；`:2641-2674`（pop 输出 `POP_WIDTH-4:0`）；`:2017-2019`（32-bit create 指针） |
| `ct_iu_bju_pcfifo_entry` | 寄存器：`pc[39:0]`、`length`(1b)、`condbr/jmp/pcall/pret/bht_pred/bht_mispred/jmp_mispred`、`chk_idx[24:0]`、`vld/cmplt/flush`；create 时 `pc=create_pc`、`length=0`；`x_cmplt_en` 时 `pc=ex2_pc`、`length=ex2_length`；`x_rt_read_data[50:0]` bit48=vld、47=length、46=bht_pred、45=bju、44=bht_mispred、43=jmp、42=pret、41=pcall、40=condbr、39:0=pc；`x_rf_read_data[66:0]` 含 `chk_idx[66:42]`、`jmp_mispred[41]`、`bht_pred[40]`、`pc[39:0]` | `IU/ct_iu_bju_pcfifo_entry.v:47-71`（端口）；`:80-90`（寄存器）；`:243-272`（create/read 打包）；`:360-410`（cmplt 写 pc/length） |
| ROB 侧读取 | `rtu_iu_rob_read{0,1,2}_pcfifo_vld` 由 retire entry 的 `ROB_PCFIFO` 门控；ROB 读入 48-bit pop 数据，`next_pc[38:0]=[39:1]`；`retire_inst0_bju_length=[47]`、`pcal=[41]`；`ROB_PCFIFO` bit10 | `RTU/ct_rtu_rob_rt.v:1483-1485,1712-1739,2071-2072,990` |
| 分配/释放 | IDU/IS 用 `iu_idu_pcfifo_dis_inst*_pid` 分配 pid（`IS_PCFIFO` 标记）；BJU 使用 `idu_iu_rf_pipe2_pid` 读 pcfifo；retire 用 pid 乱序 pop | `IDU/ct_idu_is_dp.v:3628-3662,3618-3621`；`IU/ct_iu_bju_pcfifo.v:2320+`；`IU/ct_iu_bju.v:159-162`；`RTU/ct_rtu_rob_rt.v:1483-1485` |

**容量/带宽含义**：pcfifo 当前深度 32、每拍最多 3 条 create、每退休 3 槽可 pop
3 条；NWISA 每 bundle ≤1 个 CF（ADJ/D0 冻结），故粒度仍是“每 CF bundle 一条”
（prior recon `nwisa-frontend-recon.md:377-380`），但条目宽度与字段需从
40-bit PC/1-bit len/BHT-only 扩为 `PC_W`/7-bit len/CF kind/guard hint。

### 2.4 BJU / BIQ 分支目标与链接写路径

- **入口**：BIQ 82-bit -> RF pipe2 寄存 -> `ct_iu_bju`（`IDU/ct_idu_is_biq_entry.v:239-263`；
  `IDU/ct_idu_rf_dp.v:3204-3352`；`IU/ct_iu_bju.v:107-140`）。
- **偏移**：legacy `pipe2_decd_offset[20:0]` 由 `ct_idu_rf_pipe2_decd`
  从 opcode 解码：B-type 21-bit（末位 0）、JAL 21-bit（末位 0）、JALR 12-bit；
  `offset[20:0]` 存 `ex1_pipe2_offset[20:0]`（`IDU/ct_idu_rf_pipe2_decd.v:73-95`；
  `IU/ct_iu_bju.v:189,558-596`）。
- **目标计算**（均在 halfword 域，`pc[39:1]`）：
  - branch taken：`pc[39:1] + sext(offset[20:1])`（偏移 bit0 被丢弃，
    `ct_iu_bju.v:673-675`）；
  - branch untaken：`pc[39:1] + {length,!length}`（+1/+2 halfword，
    `:680-681`）；
  - jump：`src0[39:0] + sext(offset[11:0])`（byte 低 40 bit 加，偏移仅 12 bit，
    `:698-699`）；
  - 目标截为 `bju_tar_pc[39:1]`/`[38:0]` 半字，`bju_tar_pc_msb` 高段；
    `bju_jump_tarpc_full[63:0]` 仅用于取高 24 bit 作 canonical check
    （`:715-718`）。
- **canonical/越界**：`bju_br_page_fault = mmu_en && (tarpc[38]^tarpc[37])`；
  `bju_jump_tarpc_no_overflow` 查 `[39:38]` 与 `src0[63:38]` 四种符号扩展；
  `bju_jump_page_fault = mmu_en && !no_overflow`（`:688-700,702-713`）。
  **注意这是 40-bit/Sv39 符号扩展检查，不是 NWISA 要求的 32-bit byte
  add 后越界/canonical 检查**；无目标低 2 位（或低 1 位）对齐检查。
- **链接写**：BJU 自身不产生 link 值。`JAL/JALR rd!=0` 在 ID short-split
  变成 2 片：片0 是 pseudo-auipc（`SPECIAL` 类型，`imm=12'd4` 或 `12'd2`），
  片1 是 BJU 分支（`IDU/ct_idu_id_split_short.v:308-350`）。片0 执行时
  `special_ex1_pc` 取自 `bju_special_pc[39:0]`（pcfifo 入口的 40-bit PC），
  `special_auipc_rslt[63:0] = pc_addend + offset`，`pc_addend` 用 40-bit 符号扩展
  （`IU/ct_iu_special.v:301-315,355-363`）。**即当前 link = 40-bit PC + {2,4}
  字节常量，完全依赖 ID 的 16/32-bit 长度选择**。NWISA 需要 link=r31=PC+len
  （7-bit bundle 长度），不能经 ID split 的常量 imm 路径（PIN-5、contract
  `:1384,1570-1571,1718-1720`）。
- **`bju_special_pc`/pcfifo 关系**：`pcfifo_bju_pc[39:0] = pcfifo_bju_data[39:0]`
  读 RF 读口（BJU EX1 用）；`bju_special_pc[39:0] = pcfifo_special_data[39:0]`
  读特殊读口（pipe0 SPECIAL 用）（`IU/ct_iu_bju_pcfifo.v:2360,2441`）。

### 2.5 ROB/RTU PC 恢复 + 异常 PC 路径

- **正常退休 PC**：
  - `rob_cur_pc` = `rob_cur_pc_addend0[38:0] + rob_cur_pc_addend1[4:0]`
    （39-bit 半字 + 5-bit halfword 偏移）（`RTU/ct_rtu_rob_rt.v:2385-2392`）。
  - `rob_read0_cur_pc = rob_cur_pc`（特例 `rob_cur_pc_plus_2`，`:2145-2147`）；
    `rob_read1_cur_pc_addend0` 若前一条是 BJU 则用 `rob_read0_next_pc`，
    否则用 `rob_cur_pc`；`addend1=rob_read0_pc_offset[4:0]`（`:2149-2153`）；
    `rob_read2_cur_pc` 按 BJU/offset 组合（`:2155-2174`）。
  - `rob_retire_inst0_cur_pc` 经 `retire_inst0_cur_pc` 寄存；`next_pc` 取
    `retire_inst1_cur_pc`（若有）否则 `rob_cur_pc`（`:2221-2247`）。
  - 对 BJU 指令，`next_pc` 实际通过 pcfifo 的 `[39:1]` 提供（ROB 的
    `rob_read0_next_pc` 来自 pcfifo；`RTU/ct_rtu_rob_rt.v:1737-1739`），
    `bju_inc_pc` 只用 1-bit length 做 +2/+4（`:2240-2242`）。
- **异常/陷阱 PC**（RTU）：
  - `retire_expt_mtval_src[39:0]`：async=ae_phy_addr；immu 异常且非 high_hw=
    `{cur_pc[38:0],1'b0}`；high_hw= `{next_pc[38:11],12'b0}`；其余= pipe mtval
    （`RTU/ct_rtu_retire.v:1216-1232`）。
  - `retire_inst0_epc = expt_vld||bkpt ? cur_pc : next_pc`；`retire_cp0_epc`
    async 取 `rob_cur_pc`；`rtu_cp0_epc[63:0]` 按 `mmu_en` 作 40-bit 符号/零
    扩展并左移 1 bit（补 bit0）（`:1315-1325`）。
  - `rtu_ifu_chgflw_pc[38:0] = rob_retire_inst0_cur_pc[38:0]`；
    `rtu_ifu_flush` 等（`:1582,1965` 附近；端口 `:580`）。
  - **NWISA 需要的返回点区分**（fault→bundle 入口；syscall/ebreak→下一
    bundle 入口，若 CF 生效则分支目标）目前 C910 没有“macro PC+len+CF 结果”
    计算路径；异常点仅由 retire 当前/下一 PC 与 pcfifo next_pc 拼出
    （`NWISA-DECODER-CONTRACT.md:1713-1721`；ADJ:67）。
- **pcfifo 与退休 PC 的关系**：pcfifo `next_pc` 是 40-bit byte PC
  （BJU `{tar_pc[38:0],1'b0}`）；ROB 取 `[39:1]` 回半字。非 BJU 指令靠
  `pc_offset[2:0]` 半字步进；BJU 指令靠 pcfifo `next_pc` 覆盖，且 BJU
  `length` 仅用于 `bju_inc_pc` 与 RAS push（`RTU/ct_rtu_rob_rt.v:2072,2240-2242`；
  `IFU/ct_ifu_ras.v:55-65,233`）。
- **pcfifo pop 通道限制**：`x_rt_read_data` 为 51 bit，但 `iu_rtu_pcfifo_pop*_data`
  只输出 `[47:0]`（丢弃 `[50:48]`=cmplt/flush/vld）；ROB 端输入 48 bit，
  `PCFIFO_POP_WIDTH=48`（`IU/ct_iu_bju_pcfifo.v:2641-2674`；
  `RTU/ct_rtu_rob_rt.v:269-271,1003`）。若 Pass 3 增加字段必须重新设计
  位宽/打包，并避免类似丢弃。

### 2.6 当前已有 vs NWISA 需要的控制流元数据

| 元数据 | C910 现状 | NWISA 需要（契约/ADJ） |
|---|---|---|
| bundle PC 全宽（`PC_W`，v1 40） | 仅 40-bit `pcfifo cur_pc/tar_pc`、`ID_PC/IR_PC` 15-bit、`IS_LSU_PC` 15-bit、`macro_t.pc_off` 15-bit；无 `macro_t.pc`；D4 DBR 有 `dbr_bundle_pc[PC_W-1:0]` 但 emit 输出 `pkt_macro_t`（49-bit，无 PC） | PC_W 参数 40→64；全宽 PC 经 pcfifo/Macro Table 旁路，`IR_PC`/`pc_off` 不权威；`macro_t`/BFI/DBR/macro 接口按 `PC_W` 参数化（`NWISA-DECODER-CONTRACT.md:121-123,1700-1706,1764-1766`；`ct_nwisa_decode_core.v:74,82,88`；`ct_nwisa_uop_emit.v:36,45,65`） |
| bundle 长度 7-bit byte | `macro_t.inst_len` 7-bit 已生成（D4），`dbr_len_bytes[6:0]` 已有；但 pcfifo/IR/IS/ROB 仍 1-bit length/3-bit halfword offset | 7-bit `inst_len` 贯穿 ID/IR/IS/ROB；pcfifo length 7-bit；ROB 不再依赖 `pc_offset`/`IR_LENGTH`（ADJ:551-561；契约:1764-1771） |
| `control_flow_kind` 4-bit | D4 `macro_t.control_flow_kind` 已产出（SEQ/COND_BR/JMP/CALL/RET/LOOP/DELAY_SLOT/ERET/TRAP/INDIRECT_BR/INDIRECT_CALL）；C910 无此字段，只有 `jmp/condbr/pcall/pret` 1-bit flag（pcfifo） | 进 pcfifo/BIQ/ROB 可见；CF budget 每 bundle ≤1 CF；decoder 输出契约已冻结（`NWISA-DECODER-CONTRACT.md:1730-1740`；`uisa_spec.py:328-331`） |
| guard / pred hint | C910 BHT 是 condbr taken/not-taken 预测（`bht_pred` 1 bit）+ `chk_idx[24:0]`（BHT pre/sel 索引/VGHR）；无 guard 谓词元数据 | pcfifo 条目带 CF kind/guard/pred hint（hint-only）；BHT per-bundle guard 结果预测（ADJ:68；契约:1754-1756）；BJU guard 执行留 Pass 5 |
| 直接 32-bit byte 偏移 | BJU `offset[20:0]` halfword；`p2map` 输出 `offset[20:0]=imm[20:0]`；P2X `imm[31:0]` 完整但未接到 BJU 21-bit 端口 | `imm[31:0]` signed byte + 全宽字节加 + 越界/canonical 检查；不得 halfword 对齐/丢弃 bit0（PIN-3；契约:1707-1712） |
| 间接 64-bit 目标 | BJU 读 `src0[63:0]` 但目标用 `src0[39:0]+12-bit`，仅 canonical 检查高段；低 2 位未检查 | 全 64-bit 目标送入 BJU/取指，不静默截断；低 2 位非 0→Fetch_Misaligned；超 40-bit/non-canonical→fetch fault（ADJ:58,273；契约:1713-1715；PIN-6） |
| `call` 链接 r31=PC+len | ID split_short pseudo-auipc 写 `PC+4`/`PC+2` 常量；BJU 自身无 link 计算 | decoder 标记 `dst=r31`；执行侧 BJU 按 macro PC+len 生成 `bundle_pc+bundle_len`；guard 假不写（契约:1384,1570-1571,1718-1720） |
| trap 返回点 | C910 retire 异常 EPC/mtval 只知 cur_pc/next_pc（40-bit 半字约定） | fault 重执行 bundle 入口；syscall/ebreak 下一 bundle 入口（若 CF 生效则分支目标）；中断只在 bundle 边界采样（契约:1713-1721；ADJ:67）；trap 执行语义留 Pass 4/7 |
| `commit_kind` | D4 `macro_t.commit_kind=GROUP` 已产出；C910 ROB 无该字段 | NWISA 全 bundle GROUP；Pass 4 Macro ROB/原子提交消费；见 §1.4/OQ-1 |
| `isa_meta` / fault_slot | D4 已产 `fault_slot[3:0]` 与 `isa_meta_ref[7:0]`；C910 ROB 无 fault_slot/isa_meta 表 | Pass 4 建表；Pass 3 只需元数据载体（契约:1782-1786；D4-DEFERRED `NWDEC-D4-REPORT.md:440`） |

---

## 3. Delta 设计空间（可加性/ifdef-gated 泛化选项）

### 3.1 硬约束（必须先满足）

1. **默认 RV64 构建（无 NWISA define）行为/netlist 逐位不变**
   （`NWISA-DECODER-CONTRACT.md:50-56`；`README.md:130-149` §8 不变量；
   Pass 2 先例 `P2D-B3-REPORT.md:7,119-134`；`P2D-UISA030-REPORT.md:183-189`）。
2. **vendor 快照 + 可重复 patch；不得破坏性原地改写**（README §5.1）。
3. **Pass 2 冻结面不可动**：
   - P2X 57-bit / P2BX 84-bit 布局与命名冻结（`INTEGRATION3-CONTRACT.md:31-35,148-149`；
     `INTEGRATION5-CONTRACT.md:10-13,100-113`）；
   - `uisa_defs.v` 的 `UISA_SHADOW` 分支冻结 v0.2 162-bit luop / 47-bit
     macro_t / 5-bit inst_len（`core/generated/uisa_defs.v:286-288,414-422`；
     `P2D-UISA030-REPORT.md:172-189`）；
   - `UISA_NWISA_PROFILE` 与 `UISA_SHADOW` 不能同时定义（`P2D-UISA030-REPORT.md:189`）；
   - 默认宏/生成物 `--check` 与 `vendor_surgery --check --queue all` 必须继续通过
     （`P2D-B3-REPORT.md:119`；`P2D-UISA030-REPORT.md:77,165-167`）。
4. **生成时选择 ISA，v1 不引入 IFU/ID/IR `ISA_MODE` 边界字段**（ADJ #15；
   `NWISA-DECODER-CONTRACT.md:74-78`）；NWISA 与 legacy RV64 前端在各自构建
   单路径编入；所有接口保持 ISA 中性。
5. **NWISA decoder/frontend 现有独立模块不阻断 Pass 2 主线**：
   `ct_nwisa_*` 与 `core/nwisa` 是独立写域；只有 D2 vendor IFU ifdef 接线与
   D4 ID/IR 集成触碰 vendor，须单列协调（`NWISA-DECODER-CONTRACT.md:55-63`）。
6. **诚实终局允许 v1 40-bit PC + canonical 检查，但接口参数化 `PC_W` 不得
   写死 15/40-bit 字段**（ADJ #3/契约 §8.1；契约:121-123,1702-1711）。

### 3.2 三个候选路径

#### 选项 A：纯可加性双路径（推荐主选，ifdef/profile 门控）

- **做法**：默认 RV64 路径保留所有既有 40-bit/1-bit length/3-bit pc_offset/
  48-bit pcfifo pop 逻辑；NWISA 侧以 `ifdef NWISA_FRONTEND`（vendor）/
  `UISA_NWISA_PROFILE`（uisa/生成物）或独立参数化模块增加：
  1. 新的 `ct_nwisa_*` PC/len/CF 旁路（或 `macro_t`/sideband 表）；
  2. BJU 内 `ifdef NWISA_FRONTEND` 的 32-bit byte offset + 全宽加 +
     canonical/对齐检查分支，以及 64-bit 间接目标判定；默认分支不动；
  3. pcfifo 新增 NWISA-only entry 字段/侧带（或独立 NWISA pcfifo 模块），
     默认 110/67/51/48-bit 布局不变；
  4. ID/IR/IS/ROB 的 NWISA-only 宽字段/旁路（新端口/新 sideband），默认
     `pc_offset/IR_LENGTH` 路径不动；
  5. `PC_W` 参数默认 40，NWISA 可选 40..64。
- **优点**：默认 netlist 由构造保证逐位不变；与 Pass 2 的 `UISA_SHADOW`/
  `P2X_SWITCH` 先例同构；可逐 lane 并行、每步跑 token identity +
  baseline/floor；不改冻结契约；NWISA 与 RV64 各自构建单路径，不支付双译码器
  运行时成本。
- **代价/风险**：
  - 双路径维护量；vendor IFU/ID/IR/ROB 文件会出现较多 `ifdef` 块，需严格
    driver audit 与 token identity（Pass 2 已有 `p2d_driver_audit.py` 先例，
    `P2D-B3-REPORT.md:119-121`）；
  - 若同一构建需要同时验证 legacy/NWISA（shadow/parallel），需明确是
    “NWISA 构建编译 NWISA 前端 + 共享后端”还是“双前端并存”；因 ADJ #15
    要求生成时选择，建议**编译期二选一**，shadow 通过独立构建/trace 比对
    而非同时编译两套前端（或仅保留小规模对照模块）；
  - 需要 oracle 明确“默认 netlist 逐位不变”是否允许 `ifdef` 内部新增
    combinational/寄存逻辑而不影响默认分支（Pass 2 已按此先例执行，见
    `INTEGRATION2-CONTRACT.md:98`、`P2D-UISA030-REPORT.md:183-184`）。
- **关键判断**：**Pass 3 可以做到 additive-only 并保持默认 RV64 netlist
  位不变，但前提是“宽化共享信号”必须在 NWISA profile/ifdef 分支内完成，
  或通过 `PC_W`/`LEN_W` 参数默认值=legacy 使默认综合结果不变**。纯“只加新
  模块、完全不碰共享模块接口”不足以完成 PIN-2/PIN-3/PIN-4：因为 pcfifo/
  BJU/ROB 是 legacy 共享模块，NWISA 的 PC/len/CF 必须进入这些消费者路径，
  否则只是旁路观测。因此需要至少：
  - vendor IFU/BJU/pcfifo/ROB/IDU 的 `ifdef NWISA_FRONTEND` 受控接线；或
  - 在 `core/rtl/` 新建 NWISA 版 BJU/pcfifo/ROB 旁路模块并在 NWISA 构建替换
    legacy 实例（需 `ct_iu_top`/`ct_idu_top`/`ct_rtu_top` 顶层 ifdef mux）。
  具体许可属 OQ-7。

#### 选项 B：共享信号直接宽化（单一 netlist）

- **做法**：直接把 `IR_LENGTH` 1→7、ROB `pc_offset` 3→字节 len/PC、pcfifo
  40→64-bit、BJU offset 21→32、pcfifo entry 110/67/51→更宽，全构建统一。
- **优点**：无双路径，语义最干净，无需 ifdef 协调，NWISA 与 RV64 共用一个
  后端格式（“去除 16/32-bit 假设”字面最彻底）。
- **缺点/约束冲突**：
  - 直接违反 `README.md:130-149` 不变量与契约 §1.2 第 1 条（默认 RV64
    netlist 逐位不变）；必须在 oracle 层面获豁免，否则不可选；
  - 改动面大：ROB entry 40-bit 全部重排（64 entries × 多端口）、pcfifo
    32×entry 重排、IR 178/IS 271 位域重排、RF pipe2 decoder/`p2map` 边界
    与 `UISA_SHADOW` 冻结视图冲突；Pass 2 的 token identity/baseline/
    floor 全部需要重建，风险高；
  - P2X/P2BX 84-bit 冻结与 `uisa_defs` 170/202/162 多 profile 需要重新协调
    （`INTEGRATION5-CONTRACT.md:10-13`；`P2D-UISA030-REPORT.md:172-189`）。
- **结论**：不建议作为 Pass 3 默认；只有在 oracle 明确放弃阶段 1 默认
  netlist 不变、并重开 Pass 2 契约时才考虑。可作为长期“单一格式”终局。

#### 选项 C：按 ISA profile 参数化宽度（生成式单路径）

- **做法**：把关键宽度做成参数（`PC_W=40/64`、`LEN_W=1/7`、
  `PC_OFF_W=3/…`、`PCFIFO_WIDTH` 等），在 `ct_ifu_*`/`ct_iu_bju*`/
  `ct_rtu_*`/`ct_idu_*` 顶层根据 `ISA_PROFILE`/define 实例化不同参数；
  默认参数保持与 legacy 逐位相同，NWISA 参数取 40/7/…。
- **优点**：比大量 `ifdef` 更结构化；接口中立；未来 64-bit PC 终局可
  平滑扩展；与契约 §8.1 `PC_W` 参数化一致。
- **缺点/风险**：
  - 需要修改 vendor 模块参数化端口且默认参数下综合网表是否逐位相同需
    形式/综合-level 证明（不能只靠意图）；`pc_offset`/length 是硬编码
    位域而非参数，需大量重构；
  - 参数化可能引入 `generate`/宽度 mux，默认构建下仍可能改变
    Verilator/综合优化结果，token identity 不能直接证明；
  - 仍会触碰 Pass 2 冻结 IR/IS/BIQ/RF 布局（若参数进入共享 178/271-bit
    字域），除非 NWISA 使用独立 sideband/新模块。
- **结论**：适合作为选项 A 的内部实现方式（在 ifdef 分支内用参数化新模块），
  不建议直接替换默认共享模块。即 **A+C 混合**：默认路径完全不变；NWISA
  profile 内用 `PC_W`/`LEN_W` 参数化的新 `ct_nwisa_*`/ifdef 分支。

### 3.3 既有契约/生成物对“宽化共享信号”的约束核对

- **P2X/P2BX 冻结**：`INTEGRATION3-CONTRACT.md:31-35`（84-bit 冻结）；
  `INTEGRATION4-CONTRACT.md:110`（P2CX 规则层不改宽度）；
  `INTEGRATION5-CONTRACT.md:10-13,100-113`（P2DX 规则层、84-bit 不变、
  STOP 守卫 >84 bit 必须上报）。**Pass 3 不可改 P2X/P2BX 位图/宽度**；
  NWISA 的 32-bit byte offset 已有 canonical `imm[31:0]`（P2X/P2BX 的 imm32），
  不需改 84-bit 布局，只需在 NWISA 消费者视图/BJU 侧把 `p2map` 的 21-bit
  offset 镜像替换为 NWISA 自有 32-bit 视图或直接读 canonical imm[31:0]
  （见 §2.4 / §4 P3-C）。
- **`UISA_SHADOW` 冻结**：`uisa_defs.v:286-288,414-422`；`P2D-UISA030-REPORT.md:172-189`
  要求 162-bit luop / 47-bit macro_t / 5-bit inst_len 保留。**Pass 3 若扩
  macro_t（例如加入全宽 PC/sequential_pc）不能改默认 49-bit 或 shadow 47-bit
  布局；只能在 NWISA profile（`UISA_NWISA_PROFILE`）另开字段或走旁表**。
  `uisa_defs.v:464-466` 已为 `UISA_NWISA_PROFILE` 单独定义 202-bit luop /
  49-bit macro_t；但当前 `UISA_NWISA_PROFILE` 下 macro_t 仍是 49-bit 且无
  PC 字段（`uisa_defs.v:596-644`）——若 Pass 3 要加 PC 到 macro_t，需决定
  是否新增 profile 变体（如 `NWISA_PC_W`）并更新 D4 golden/selfcheck；
  默认/`UISA_SHADOW`/旧 NWISA 49-bit 视图的兼容性须 oracle 批准。
- **Pass 2d/3 主线不阻塞**：`NWISA-DECODER-CONTRACT.md:55-63`、ADJ §2.8.1
  （:527-533）要求并行 lane 写域不相交；Pass 3 不改变 Pass 2d 的生产路径
  与默认构建；vendor 改动集中 IFU/IDU/RTU ifdef 接线，新模块放 `core/rtl`。
- **默认 token identity 先例**：`P2D-B3-REPORT.md:119-121` 使用 5 配置
  `TOKEN_IDENTITY ok=1` + `vendor_surgery --check` + `p2dmap_gen --check`
  作为默认/非 P2D 配置无回归硬门；Pass 3 应沿用并扩展。

### 3.4 对 `macro_t` 字段归属的特别说明（README §3.1 vs uop-spec）

- `doc/arch/README.md` §3.1（:76-80）列出 `macro_t` 草案字段
  `pc, sequential_pc, inst_bytes, context_id, fetch_tag, exception_class/valid,
  serial_before/after, privileged, assist, restartable, commit_kind,
  control_flow_kind`；但 `doc/arch/uop-spec.md:49-50` 明确：
  “README §3.1 的 `sequential_pc/context_id/fetch_tag` 与本文差异**待 Pass 3
  定稿**（全宽 PC/上下文 id 的归属：macro_t vs pcfifo/Macro Table 旁表）”。
- `uop-spec.md:183`：“全宽 PC 继续走 pcfifo/Macro Table 旁路。Pass 3 定稿
  变长 ISA 顺序 PC 机制。”
- **当前事实**：D4 `macro_t` 49-bit 仅 `pc_off`（legacy 镜像）+ `inst_len`
  （7-bit）+ 其他；`pc_off=0`，无 `pc/sequential_pc/context_id/fetch_tag`
  （`ct_nwisa_uop_map.v:1088-1115`；`uisa_defs.v:596-644`）。
  DBR 有 `bundle_pc`（`PC_W`）/`len_bytes`/`fmt` 等，但 emit 输出
  `pkt_macro_t` 不包含 PC（`ct_nwisa_uop_emit.v:45,65,282`）。
- **Pass 3 必须裁决**：全宽 PC 与 `sequential_pc` 放哪里？若放 Macro Table/
  pcfifo 旁表，则 `macro_t` 保持 49-bit（当前 D4 已符合）；若放 `macro_t`，
  则需扩宽/新 profile/改冻结视图，影响 D4/D1 golden 与 Pass 1/2 shadow，
  属于 OQ-3 的 oracle 决策。

---

## 4. 最小工作分解（lane 划分、写域、依赖、验证）

> 以下为 recon 建议的最小 lane 划分，供 Pass 3 计划立项参考；实际 lane
> 编号/命名由 orchestrator/oracle 定。

### P3-A：Pass 3 契约与冻结（前置，无 RTL）

- **内容**：回答 §6 OQ；冻结：
  - PC 表示（byte PC / 半字内部表示 / `PC_W` 参数范围）；
  - `macro_t` vs pcfifo/Macro Table 旁表归属、`sequential_pc`/`context_id`/
    `fetch_tag` 增删；
  - pcfifo entry 格式/深度/接口（IFU 侧 vs BJU 侧；length 7-bit、全宽 PC、
    CF kind/guard hint）；
  - BJU offset 32-bit byte + 全宽加 + 越界/canonical 检查的精确语义；
  - call r31=PC+len、trap/fault 返回点的精确公式与执行侧归属；
  - NWISA BIQ 载荷视图（不复用/不改 P2X/P2BX 84-bit 布局）；
  - default-build neutrality 用什么机制（ifdef 名、profile 名、参数默认值）；
  - 与 Pass 4/5/7 的边界（commit_kind/CF 生效、guard 执行、cause 映射）。
- **写域**：`doc/arch/`、`core/rtl/P3-CONTRACT.md`（若按 Pass 2 先例新增）、
  不改 RTL/generator；不改冻结输入。
- **依赖**：无（可先于所有 RTL lane）。
- **退出**：契约冻结 + OQ 关闭 + 默认构建/生成物检查门定义。

### P3-B：IFU / pcfifo / BJU 泛化（vendor IFU 与 IU）

- **写域**：`C910_RTL_FACTORY/gen_rtl/ifu/rtl/ct_ifu_*`（ifdef NWISA_FRONTEND
  接线）、`ifu/rtl/ct_ifu_pcfifo_if.v`、`iu/rtl/ct_iu_bju.v`、
  `iu/rtl/ct_iu_bju_pcfifo*.v`、以及新 `core/rtl/ct_nwisa_*`（如
  NWISA PC/CF 旁路、pcfifo wrapper）；可能触及 `ct_iu_top.v` 连线。
- **工作项**：
  1. **真实 IFU splice**（Pass 3 待办，D2 报告 `NWDEC-D2-REPORT.md:188-193`）：
     在 IFU `ifdp→ipdp` 以 `ifdef NWISA_FRONTEND` 接入
     `ct_nwisa_ifu_tap`/`ct_nwisa_bfi_wrap`；复核 C910 halfword 位序
     （`ct_nwisa_ifu_tap.v:26-31,87-93`；`ct_ifu_pcgen.v:467`；
     `ct_ifu_ifdp.v:1425` 未直接读，**未验证**）、way 选择、异常 beat；
     用 `fetch_ready` 反压 IF/IP stall（`ct_nwisa_ifu_tap.v:55-56` 注释）。
  2. **pcfifo 泛化**：为 NWISA 每 CF bundle 条目增加全宽 `PC_W`、
     7-bit `length`、CF kind（4-bit）、guard/pred hint（hint-only）；
     IFU 侧能否在创建时提供长度/CF kind 或由 BJU 完成时补写；
     处理 pcfifo 32-entry 深度/3-create/3-pop 带宽、flush/cancel、bypass
     （EX2/EX3）以及 48-bit pop 截断问题。
  3. **BJU 目标/链接**：32-bit signed byte offset 全宽加法（40/64-bit PC）、
     低 2 位对齐与越界/canonical 检查、`call` link=PC+len 的执行侧生成路径、
     indirect/ret 全 64-bit GPR 目标不截断、trap/return 元数据；BJU 读
     `src0[63:0]` 已有但需送入判定。
  4. **预测接口（可选/Pass 3 受约束）**：BTB/L0-BTB/ind-BTB target 20-bit→
     `PC_W`；RAS 条目 38:0→`PC_W`；call push=PC+len；BHT per-bundle guard
     结果预测；全部 hint-only，错误靠执行 flush（ADJ #13；契约 §8.3）。
- **依赖**：P3-A；D2 的 `ct_nwisa_bfi_wrap`/`ct_nwisa_ifu_tap` 已存在；D2 真实
  CF/重定向闭合另需 Pass 5 guard 执行（ADJ:544；契约:83）。
- **验证建议**：独立 TB 定向测试 pcfifo entry 字段/32-depth/redirect/flush/
  3-create+3-pop；BJU 目标计算针对 ±2GB 边界、odd offset、40/64-bit
  canonical、call link=PC+len、indirect 64-bit；IFU tap 定向（跨行/跨页/
  重定向/异常/backpressure/flush）；默认构建 baseline/floor + token identity。

### P3-C：ID / IR / IS / ROB PC 恢复与元数据承载（IDU + RTU + IU 消费侧）

- **写域**：`C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_id_dp.v`、
  `ct_idu_ir_dp.v`、`ct_idu_is_dp.v`、`ct_idu_rf_dp.v`（NWISA BIQ 视图/
  pipe2 消费）、`ct_idu_is_biq_entry.v`、`iu/rtl/ct_iu_special.v`（link/特殊
  PC 若改）、`rtu/rtl/ct_rtu_rob*.v`、`ct_rtu_retire.v`、以及 `core/rtl/ct_nwisa_*`
  的宏/打包接口；如果新增 NWISA 专用 ROB 元数据路径，可能触及 `ct_rtu_top.v`
  / `ct_idu_top.v` 顶层 ifdef mux。
- **工作项**：
  1. **承载 7-bit len / 全宽 PC**：决定走现有 IR/IS 位域旁路新增 sideband 还是
     NWISA 独立格式；保留默认 RV64 的 `IR_LENGTH`（1-bit）与 `pc_offset`
     （3-bit halfword）路径不变；NWISA 路径以 macro PC + 7-bit len（或
     sequential PC）替代（PIN-1/PIN-2）。
  2. **ROB PC 恢复**：NWISA 构建下取消 `pc_offset[2:0]`/`IR_LENGTH` 依赖；为
     ROB entry 提供 bundle PC/len 或 macro 索引（28-bit/40-bit/64-bit）并
     重写 retire 当前/下一 PC 生成；保持 RV64 默认 64-entry/40-bit entry
     几何不变。
  3. **异常/EPC/trap 返回点**：按 OQ 结论将 fault 入口 / trap 下一入口 / CF
     分支目标路径接入 retire/ECP/mtval；注意 40-bit 半字 PC 与 NWISA 4B 对齐
     byte PC 的转换（OQ-5/OQ-6）。
  4. **链接与 BIQ 消费**：ID split_short 的 +2/+4 常量路径不再作为 NWISA link
     来源；为 NWISA BIQ 定义自有 32-bit byte offset/CF kind/guard 载荷视图
     （不改 P2X/P2BX 84-bit 冻结布局；canonical `imm[31:0]` 已存在）并让
     BJU/RF pipe2 读取 NWISA 视图（PIN-6；ADJ #3）。
  5. **pcfifo/BIQ/ROB 往返一致性**：pcfifo pop 48-bit 与 51-bit rt data、
     ROB `ROB_PCFIFO` 等的宽度协调；flush/cancel/异常清理不得丢孤儿条目。
- **依赖**：P3-A；P3-B 的 pcfifo/BJU PC/len/CF 格式；D2+D3+D4（真实 C910
  shadow 还需它们；见 ADJ:546）。
- **验证建议**：
  - 单元 TB：对 NWISA 构建注入 bundle PC（含 40/64-bit 边界）、len 8..64、
    CF kind、guard hint、fault_slot，检查 ID→IR→IS→ROB→retire/EPC；
  - 差分：parity/switch 构建型（类似 Pass 2）比较 legacy vs NWISA 的
    non-CF 字段；默认 RV64 baseline/floor 全绿；
  - 定向 corner：异常/断点/中断边界、split/多 µop（D4 展开最大 52）
    共享 bundle PC/len、fault 重执行入口、trap 下一入口、call/ret r31、
    间接 64-bit 目标。
- **明确不主张**：Macro ROB/µop ROB 拆分/GROUP 原子提交（Pass 4）、
  PRED/64GPR/TEMP/BJU guard 执行（Pass 5）、exception_class/CSR/cause
  最终映射（Pass 7）。

### P3-D：验证 harness / 差分 / 回归（并行/收口）

- **写域**：`core/tb/`（新 NWISA Pass 3 TB/golden 脚本）、`ci/`（新增
  Pass 3 构建矩阵脚本/日志/硬门）、`doc/`；不改 vendor/冻结 golden（除非
  oracle 授权）。
- **工作项**：
  1. **默认回归硬门**：`ci/baseline/run_baseline.sh`、`ci/floor/run_floor.sh`、
     `ci/shadow/run_shadow.sh`（Pass 2d 先例 `P2D-B3-REPORT.md:141-160`）、
     `vendor_surgery.py --check --queue all`、`uisa_gen.py --check`、token
     identity（默认/各 shadow 配置）。
  2. **Pass 3 差分 harness**：
     - pcfifo/ROB/retire PC 金模型（输入 bundle PC/len/CF/fault slot/redirect/
       flush，期望 EPC/next_pc/retire stream/返回点）；
     - BJU 目标/边界/64-bit 间接目标检查；
     - bundle len 8..64、32-bit byte offset ±2GB、4B 对齐/非对齐异常、
       40/64-bit PC 边界；
     - pcfifo 满/3-create/3-pop/FLUSH/redirect/backpressure 定向压力；
     - D2/D3/D4 独立链保持零 mismatch；真实 C910 shadow 若具备 D2+D3+D4+
       Pass 3 条件则跑定向/矩阵，否则如实标注未集成（不伪造 FINAL）。
  3. **与 NWISA decoder 侧的 tie-in**：
     - 可直接用 D2/D3/D4（已有独立链）在 BFI 边界注入 `bf_pc/bf_len_bytes/
       control_flow_kind`；
     - 真实 C910 shadow/parallel/switch 需 D2+D3+D4 + Pass 3 完成；端到端
       执行需 Pass 4/5/6/7（ADJ:546；契约 §1.3 表 :79-93）；
     - D4 独立 harness（decode→map）不阻塞于 Pass 3，但 `macro_t` PC/len
       字段变化时须重跑 golden/selfcheck（`P2D-B3-REPORT.md:119`；
       `NWDEC-D4-REPORT.md:434-445`）。

### 4.1 依赖/顺序建议

```
P3-A (contract/OQ 冻结)
   ├──> P3-B (IFU/pcfifo/BJU; 可与 P3-C 设计并行，接口由 P3-A 冻结)
   └──> P3-C (ID/IR/IS/ROB/metadata; 依赖 P3-B pcfifo/BJU 格式)
              └──> P3-D (验证收口; 贯穿，但最终矩阵需 B+C)
```
- 与 NWISA D2/D3/D4 的关系：D4 独立链（BFI→DBR→uop map/emit）可在 P3-A/B/C
  前通过；真实 C910 ID/IR shadow 需 D2+D3+D4+Pass 3（ADJ:546）。
- 与 Pass 4 的关系：Pass 4 可在 Pass 3 提供 PC/len/CF 载体后启动 Macro ROB/
  GROUP/isa_meta/中断边界；Pass 3 不应把 Pass 4 内容提前实现。

---

## 5. 风险登记（诚实版）

| ID | 风险 | 证据/触发点 | 严重度 | 缓解/待 oracle |
|---|---|---|---|---|
| R1 | **默认 RV64 netlist 非中性**：ifdef/参数改动不知不觉影响默认路径，违反一票否决 | `NWISA-DECODER-CONTRACT.md:50-56`；Pass 2 token identity 先例 `P2D-B3-REPORT.md:119-121` | 高 | 每 lane 跑 baseline/floor/token identity/vendor check；默认分支零编辑或 `ifdef` 隔离；P3-A 冻结门禁 |
| R2 | **触碰 Pass 2 冻结布局**：宽化 `macro_t`/IR/IS/BIQ/P2X/P2BX 或破坏 `UISA_SHADOW` 162/47 视图 | `INTEGRATION5-CONTRACT.md:10-13`；`uisa_defs.v:286-288,414-422`；`P2D-UISA030-REPORT.md:172-189` | 高 | 默认/影子视图不改；NWISA 新字段只进新 profile/旁表；OQ-3/OQ-7 |
| R3 | **PC 流改动缺 shadow/parallel 等价验证**：现有 ROB 很可能与 NWISA 路径并存，若只测单路径易漏跌 | `NWISA-DECODER-CONTRACT.md:59-63`（shadow 迁移策略）；Pass 2 先例 | 高 | P3-D 双路径/构建矩阵 + tracecmp；若无法同时编译两前端，做 legacy vs NWISA 各配置等价/差分 + 独立 golden |
| R4 | **异常/flush/redirect 边角 PC 恢复错误**：pcfifo flush/cancel、flush 与 redirect 同拍、trap/fault 返回点、非 4B 对齐重定向、mid-bundle fetch exception、DLC-01 halt | `IU/ct_iu_bju_pcfifo_entry.v:292-328`（vld/cmplt/flush）；`ct_nwisa_bfi_wrap.v:106-119`；`NWISA-DECODER-CONTRACT.md:2.4/§8.1` | 高 | P3-D 定向 corner + 断言；pcfifo flush/chk 语义复核；OQ-5 |
| R5 | **pcfifo 容量/时序压力**：深度 32、每拍 3 create/3 pop、32:1 67-bit mux 已较宽；entry 扩宽/字段增加使 mux/比较更宽；慢退休堆满导致 stall | `IU/ct_iu_bju_pcfifo.v:2237,2323-2354,2441`；`RTU/ct_rtu_rob_rt.v:1483-1485` | 中-高 | P3-B 评估深度/切分；必要时 NWISA wrapper 新模块；时序签核列风险；每 CF bundle 一条可限流 |
| R6 | **BJU 时序/加法路径**：32-bit byte 全宽加 + canonical/对齐检查插入 EX1，与现有 `pc[39:1]` 半字加相比可能增加关键路径 | `IU/ct_iu_bju.v:673-727,931-942`；`ct_nwisa_bfi_wrap.v` 前级 | 中 | P3-A 时序预算；可流水/寄存；与 BJU 重编码（Pass 5）协调；不损害默认 RV64 |
| R7 | **链接写路径错误/依赖 ID 常量**：link 现由 split_short pseudo-auipc 生成，若 NWISA 仍走该路径会得到 PC+2/4 而非 PC+len；guard 假不写 r31（Pass 5） | `IDU/ct_idu_id_split_short.v:308-324`；`IU/ct_iu_special.v:355-363`；契约:1384,1570-1571 | 高 | Pass 3 建 PC+len 元数据/BJU 链接路径；明确 link 在 Pass 3 的载体，执行门控留 Pass 5；OQ-6 |
| R8 | **预测目标宽度/语义截断**：BTB/L0/ind-BTB target 仅 20-bit、RAS 39-bit；call push 用旧 `bju_inc_pc` +2/+4；若 NWISA 依赖预测走错路径虽 flush 可纠正但性能/验证误导 | `IFU/ct_ifu_btb.v:365-366`；`ct_ifu_l0_btb.v:497-499`；`ct_ifu_ras.v:55-65,233`；`ct_ifu_ind_btb.v:283-287` | 中 | hint-only，不作为正确性依据；Pass 3 可参数化 `PC_W` 并更新 call push=PC+len；预测重定义按 D2/契约 §8.3 |
| R9 | **IFU 真实 splice 引入 RVC 残余/位序错误**：halfword 顺序、way 选择、异常 beat 部分掩码、跨行/跨页、`fetch_ready` 反压未验证；真实 splice 可能连带必须绕开 precode/ipdecode/IBUF | `core/rtl/ct_nwisa_ifu_tap.v:14-56`；`NWDEC-D2-REPORT.md:179-193,249`（推测 halfword PC，待复核）；`ct_ifu_precode.v:236-275`；`ct_ifu_ibuf.v:3190,3396-3414` | 高 | P3-B 只接 tap/PC 泛化并保留默认 IFU；D2 非 CF FAB/framer 已独立；跨行/跨页/异常/backpressure TB 定向；OQ-6 |
| R10 | **40-bit vs 64-bit PC 语义混淆**：间接目标 >40-bit 可能被截断/错误 fault；`rtu_cp0_epc`/mtval 40-bit sign-ext；`ifu_mmu_va` 63-bit 但 pcgen 内部 39-bit | `IU/ct_iu_bju.v:698-718`；`RTU/ct_rtu_retire.v:1322-1325`；`ct_ifu_pcgen.v:881-884` | 高 | 按 ADJ #3 “不静默截断”做完整 64-bit 目标判定/异常路径；v1 40-bit 实现 + canonical；OQ-2/OQ-11 |
| R11 | **pcfifo pop 位宽丢弃/打包不一致**：51-bit `x_rt_read_data` 仅输出 48-bit（丢 vld/flush/cmplt），新增字段若无规划会再截断或打乱 ROB 解析 | `IU/ct_iu_bju_pcfifo.v:156-158,2641-2674`；`RTU/ct_rtu_rob_rt.v:269-271,1003,2072` | 中 | P3-A 冻结新 entry/pop 位图；P3-B/C 用独立 NWISA 输出总线/位段并加宽度断言 |
| R12 | **Pass 3/4 边界误做/漏做**：`commit_kind/CF 生效` 若按 README 字面提前做原子提交或修改 ROB 语义，会与 Pass 4 Macro ROB/GROUP 依赖冲突 | `README.md:139-140` vs ADJ:564-566；契约:1782-1786 | 中 | OQ-1 先裁决；Pass 3 只做元数据/载体，不实现 GROUP 门控 |
| R13 | **RVC/非 PC 元数据连带**：IBUF 容量 32×16b、precode/IP decode 分支识别、vector metadata 等可能被误纳入或遗漏 | `ct_ifu_precode.v:236-275`；`ct_ifu_ibuf.v:3190`；`NWDEC-D2-REPORT.md:179-193` | 中 | 范围守门：Pass 3 只做 PC/len/CF/pcfifo/BJU 泛化；RVC/IBUF 语义替换归 D2/Pass 3 接缝界定，不顺手重写全 IFU |
| R14 | **legacy decoder/disassembler 删除时机误判**：Pass 2 退出标准文字 vs 实际保留 opcode；若 Pass 3 顺手删会破坏默认 RV64/P2 detector 参照 | `pass2-plan.md:8,14`；`INTEGRATION2-CONTRACT.md:98`；`biq-transport-recon.md:604-612` | 中 | OQ-10；默认构建保留；NWISA BJU canonical 化与 legacy 退役按 Pass 5/显式跟进 |

---

## 6. 待 oracle 裁决问题（精确化）

> 以下问题按“影响 Pass 3 契约/实现路径”排序；每条给出冲突/缺口证据。

**Q1（Pass 3 vs Pass 4：`commit_kind/control_flow_kind` “生效”边界）**
README:139-140 将“commit_kind/control_flow_kind 生效”列入 Pass 3；但 ADJ
§2.8.3（:564-566）与契约 §8.4（:1782-1786）将 Macro ROB/µop ROB、GROUP 原子
提交、isa_meta、中断边界、trap/fault 返回点二分列为 Pass 4，Pass 3 仅列
PC/len/offset/pcfifo/BIQ/间接目标元数据 PIN 1–6。请裁决：
(a) Pass 3 的“生效”是否 = 仅是 `macro_t`/DBR 产出并在 pcfifo/BIQ/ROB 可见
（供后续消费），而 GROUP 原子提交/异常门控/中断边界仍留 Pass 4？
(b) 还是 Pass 3 必须让现有 C910 ROB/commit 路径消费 `commit_kind`/
`control_flow_kind`（若如此，ROB entry 40-bit 是否允许加宽/新增字段，如何
保持默认 RV64 netlist 不变）？
(c) `control_flow_kind` 在 pcfifo/BJU 的表示是否直接复用 4-bit CF_KIND
（`uisa_spec.py:328-331`），并与 legacy BJU `func/condbr/jmp/pcall/pret`
并存/映射？

**Q2（PC 宽度与表示：v1 40-bit byte PC vs 64-bit；内部半字/字节约定）**
ADJ #3/契约 §8.1 规定 `PC_W` 默认 40、可取 40..64，不得写死字段；业内
C910 实际是 40-bit 外部字节 PC、内部 39-bit 半字 PC（`ct_ifu_pcgen.v:370,487-493`；
`ct_iu_bju.v:673-727`）；而 NWISA BFI/DBR/PC_W 已有参数（`ct_nwisa_decode_core.v:74,82,88`；
`ct_nwisa_fab.v:87`）。请裁决：
(a) Pass 3 是否必须让 IFU/pcfifo/BJU/ROB 全链支持 64-bit `PC_W` 参数，还是
仅要求 v1 40-bit + 完整 64-bit 间接目标判定（超 40-bit → fetch access/page
fault，不静默截断）并保留参数化接口？
(b) C910 内部半字 PC `[39:1]` 与 NWISA bundle byte PC（4B 对齐）如何桥接：
是新增 byte PC 通路/转换层（`{halfword_pc,1'b0}`？bit1 如何处理），还是把
NWISA 也映射到半字 PC 域？若映射，32-bit byte offset 的 bit0/bit1 与 4B
对齐检查在哪个模块完成？
(c) `iu_ifu_chgflw_pc[62:0]`（63-bit）与 `rtu_ifu_chgflw_pc[38:0]`（39-bit）
宽度不一致，Pass 3 是否统一为 `PC_W`（如何与 MMU `ifu_mmu_va[62:0]` 对齐）？

**Q3（全宽 PC / sequential PC 的载体：macro_t 还是 pcfifo/Macro Table 旁表）**
`uop-spec.md:49-50,183` 明示 README §3.1 的 `sequential_pc/context_id/fetch_tag`
差异待 Pass 3 定稿、全宽 PC 继续走 pcfifo/Macro Table 旁路；当前 `macro_t`
49-bit 无 PC（`uisa_defs.v:596-644`；`ct_nwisa_uop_map.v:1088-1115`），D4
emit 不输出 PC（`ct_nwisa_uop_emit.v:65,282`），但 `NWISA-DECODER-CONTRACT.md:1764-1766`
PIN-1 说“全宽 bundle PC 旁路（pcfifo/Macro Table 每 macro 一条）”。请裁决：
(a) `macro_t` 是否**不**增加 `pc/sequential_pc/context_id/fetch_tag`（保持
当前 49-bit；由 pcfifo/Macro Table/DBR sideband 携带）？
(b) 若增加，字段宽度/顺序/所在 profile 是什么？是否允许新开 NWISA v0.4
profile，同时保留默认 170/49 与 `UISA_SHADOW` 162/47 冻结视图？
(c) `sequential_pc` 是 macro PC+len（由消费者计算）还是显式存储？`context_id`/
`fetch_tag` 是否进入 Pass 3 或明确延后？

**Q4（pcfifo entry 格式/深度/写读接口）**
当前 pcfifo 32-entry、110-bit create 数据、67-bit RF read、51-bit RT read、
48-bit pop 输出（§2.3）；NWISA 每 CF bundle 一条需全宽 PC、7-bit len、CF kind、
guard/pred hint（PIN-4）。请裁决：
(a) NWISA 条目字段清单/位宽/顺序（`PC_W`、7-bit len、4-bit CF kind、guard
hint 宽、CF target/hint 是否入条目、是否保留 `chk_idx/chk` 字段）？
(b) 是在 vendor `ct_iu_bju_pcfifo*` 内 `ifdef NWISA_FRONTEND` 扩宽条目，还是
在 `core/rtl/ct_nwisa_*` 新建 NWISA pcfifo（由 NWISA 前端从 decode 直接灌入，
不依赖 legacy IFU BHT/IBTB 预测）？两者对 `iu_rtu_pcfifo_pop*`/ROB 接口分别
怎么接？
(c) 条目深度 32 是否保持？每 CF bundle 一条与现有 IFU 预测 create（可能
同拍 3 条）如何映射？是否允许更大深度/多拍写？
(d) IFU `pcfifo_if` 创建时是否需带 7-bit len（当前 IFU 只有 halfword/分支
预测，无 7-bit bundle len），还是长度由 BJU EX2/decoder 侧补齐？

**Q5（`call` 链接、trap 返回点、fault 重执行入口的精确语义/归属）**
契约 §8.1（:1713-1721）、§8.2（:1570-1571）、PIN-5 要求 call r31=PC+len、
trap 下一入口、fault 重执行入口；当前 link 由 ID split_short 常量 +2/+4
（`ct_idu_id_split_short.v:308-324`），C910 EPC/mtval 用 39/40-bit halfword
约定（`ct_rtu_retire.v:1216-1232,1315-1325`）。请裁决：
(a) 链接寄存器值在 Pass 3 由谁生成（BJU 执行侧直接计算？宏元数据预计算？
`dst=r31` 指令的 `imm` 字段带偏移？），如何与 Pass 5 guard 假不写 r31 协调？
(b) `rtu_cp0_epc/mtval` 的位宽/单位是否改为 NWISA byte PC + 4B 对齐约定
（还是保持 C910 40-bit 半字格式由 Pass 7 适配）？fault 重执行 vs trap 下一
入口的二分在 Pass 3 只做“元数据可算”，实际 CSR 写入留 Pass 7？
(c) 中断仅 bundle 边界采样的“边界”在 Pass 3 是否已有对应 ROB/pcfifo 字段，
还是留给 Pass 4 Macro ROB？

**Q6（C910 IFU ↔ `ct_nwisa_*` BFI 接口与真实 splice 责任划分）**
D2 报告将真实 IFU splice 列为 Pass 3 待办（`NWDEC-D2-REPORT.md:188-193`；
`ct_nwisa_ifu_tap.v:14-17`），且 D2 零 vendor 编辑。请裁决：
(a) Pass 3 是否授权在 `ct_ifu_ifdp→ct_ifu_ipdp` 等 vendor 文件新增
`ifdef NWISA_FRONTEND` 实例化 `ct_nwisa_ifu_tap`/`ct_nwisa_bfi_wrap`，还是
仍维持独立模块/后续 Pass 集成？
(b) `ct_nwisa_ifu_tap` 假定 C910 内部 PC 为 halfword PC（`ct_nwisa_ifu_tap.v:26-31,87-93`），
需复核 `ifdp_ipdp_vpc[38:0]`、way 选择、h1..h8 halfword 顺序、部分异常
beat。该复核与修改归属 D2 还是 P3-B？
(c) NWISA 4B bundle 对齐与 C910 16-bit 半字指令流如何共享 `pcgen`/重定向？
是否需要在 IFU 内新增 bundle 级 PC 寄存器/重定向入口（`PC_W` byte PC），
并以 ifdef 绕过 RVC precode/IBUF？
(d) BFI 的 `bf_pc[PC_W-1:0]` / `bf_len_bytes[6:0]` / `bf_redirect_pc[PC_W-1:0]`
已冻结（`NWISA-DECODER-CONTRACT.md:114-123`）；Pass 3 是否要求 vendor IFU
提供 `bf_redirect_pc` 的全宽来源（当前 BJU/RTU `iu_ifu_chgflw_pc[62:0]` 与
`rtu_ifu_chgflw_pc[38:0]` 均可映射）？映射 bit 定义/对齐检查归谁？

**Q7（默认构建中性 vs 宽化共享信号的实现机制许可）**
一票否决项要求默认 RV64 构建 netlist 逐位不变（`NWISA-DECODER-CONTRACT.md:50-56`），
但 PIN-2/PIN-3/PIN-4 要求替换共享的 ROB pc_offset/IR_LENGTH、BJU offset/
pcfifo entry。请裁决：
(a) 允许的实现机制层级：(i) vendor 内 `ifdef NWISA_FRONTEND` 新增分支；
(ii) 参数化模块默认参数=legacy；(iii) 新建 `core/rtl/ct_nwisa_*` 并在
NWISA 构建替换 vendor 实例；(iv) 允许默认构建也改布局但接受 “行为等价”
而非 bit-identical？请明确允许/禁止项。
(b) 若用 (i)/(iii)，是否要求 Pass 3 每个 lane 提供 token identity（类似
`P2D-B3-REPORT.md:119-121`）与 `vendor_surgery --check` 作为硬门？
(c) 是否允许新增 `NWISA_FRONTEND` 之外的 define 名（如 `NWISA_PC_GEN`/
`NWISA_PROFILE_PC_W`）？与现有 `UISA_NWISA_PROFILE`/`UISA_SHADOW`
互斥规则（`P2D-UISA030-REPORT.md:189`）如何组合？

**Q8（`IR_LENGTH` / `pc_offset` “去除”的范围与 legacy 保留）**
PIN-2/ADJ #4 说 ROB PC 恢复“去掉 3-bit halfword `pc_offset` + `IR_LENGTH`
1-bit 依赖”，NWISA 路径不得依赖 `IR_LENGTH`。请裁决：
(a) 是仅 NWISA 构建/路径不依赖（legacy 默认 `IR_LENGTH`/`pc_offset` 保留，
保证 RV64 netlist/Pass 2 不变），还是要求默认 RV64 也改成 macro PC+len？
(b) 现有 `IR_SPLIT`/split pieces（AMO 1–5 piece、short split）共享父 PC 的
机制如何迁移到 NWISA macro 的多个 logical uop（D4 最坏 52 µop，跨拍
continuation）？是否由 Pass 4 的 Macro ROB/group_seq 接管，Pass 3 只保证
“所有 piece 共享同一 bundle PC/len 元数据”？
(c) `pc_off[14:0]` legacy 镜像（契约 §6.3/§8.1）在 NWISA profile 恒 0 是否
已足够，还是需要把 `macro_t.pc_off` 改成 bundle PC 低 15 位（与“仅 legacy
镜像”矛盾）？

**Q9（NWISA BIQ 载荷视图与 32-bit byte offset 接线；不改 P2X/P2BX 84-bit）**
BIQ 目前 82-bit 含 opcode/21-bit offset（`IDU/ct_idu_is_biq_entry.v:239-263`；
`ct_idu_rf_pipe2_decd.v:73-95`）；P2X 57/P2BX 84 冻结且 `p2map` 只输出
`offset[20:0]`（`ct_idu_uop_p2map.v:57-60`）；契约 PIN-6 说 NWISA 自有 BIQ
视图在 D4/Pass 5 定义，`PIPE2_EXEC` 57-bit 已有 `imm[31:0]`
（`NWISA-DECODER-CONTRACT.md:1775-1779`）。请裁决：
(a) Pass 3 是否在 vendor BIQ 内以 `ifdef NWISA_FRONTEND` 新增 NWISA 视图
（`imm[31:0]` + CF kind + guard/pred hint + 7-bit len），还是新建独立
`ct_nwisa_*` 分支载荷通路（在 NWISA 构建替换 BIQ/RF pipe2 视图）？
(b) 该 NWISA 视图字段清单/宽度/与 `control_flow_kind`、`guard`、
`pcall/rts`、`call dst=r31`、`ret` 的编码；`PCALL/RTS/LENGTH` legacy 侧带是否
保留或替换（`biq-transport-recon.md:735-750` Q3/Q4 遗留）？
(c) 是否允许在 Pass 3 把 `pipe2_decd_offset`（21-bit）替换为 canonical
`imm[31:0]`（直接读 uop）而不动 P2X/P2BX 冻结布局？`ct_idu_uop_p2map.v`
是否仅为过渡器、退役时机是否提前到 Pass 3？

**Q10（legacy decoder / 反汇编器删除是否属 Pass 5 或显式跟进）**
`pass2-plan.md:8` 将“legacy decoder 与反汇编器删除”列为 Pass 2 整体退出标准，
但 `:14`/P2 各契约保留 opcode；`INTEGRATION2-CONTRACT.md:98` 明确 p2map
“BJU 重编码为 canonical 接口时（Pass 5 或显式跟进）删除”；BIQ recon
`biq-transport-recon.md:604-612` 把 opcode/legacy pipe2 decoder 退役时机列为
Q4。请裁决：
(a) 是否确认 Pass 3 **不**删除 legacy decoder/disassembler/opcode 字段
（保留默认 RV64 与 detector 参照），退役在 Pass 5 BJU 重编码或另行 oracle
批准？
(b) 若 Pass 3 引入 NWISA BIQ 视图，legacy `ct_idu_rf_pipe2_decd`/`p2det`
是否仍必须在默认/NWISA 构建下保持等价/可编译，还是仅默认构建保留？
(c) 反汇编器（canonical→legacy 视图生成器）在 Pass 3 是否需要扩展以覆盖
NWISA 的 32-bit offset/CF kind（供验证/调试），或留给 D4/工具链？

**Q11（64-bit 间接目标：Pass 3 vs Pass 5 的执行/判定边界）**
ADJ #3/PIN-6 将“64-bit 间接目标通路（BJU 读 GPR 全值 + 对齐/canonical 检查）”
列 Pass 3；但 ADJ §2.8.3 Pass 5 列“64-bit 目标/canonical fault”执行
（ADJ:567-571；契约:1786-1788）。当前 BJU 已读 `src0[63:0]`（`ct_iu_bju.v:116,194`）
但只用低 40-bit 计算+高段 canonical（`:698-718`）。请裁决：
(a) Pass 3 是否要求 BJU 对 indirect/ret 完成“全 64-bit 目标送入 + 低 2 位
对齐检查 + 超 40-bit/non-canonical fault 判定”（可与 Pass 5 的 guard/
PRED 执行解耦）？还是 Pass 3 只提供 64-bit 目标数据通路/端口，判定留 Pass 5？
(b) v1 “超 40-bit/non-canonical → fetch access/page fault”的具体 cause
（Fetch access vs page）与 `mtval` 编码由 Pass 3/7 哪方定（ADJ:273,825 均称
Pass 3/7 对齐）？
(c) direct `jmp/call` 的 ±2GB byte offset 越界检查是否同样归属 Pass 3
BJU（BJU 现有 `bju_br_page_fault` 仅 40-bit 符号检查）？

**Q12（取指异常 cause ↔ EXC_CLASS 映射与 Pass 3/7 接口）**
`bf_fetch_exc_vec` 已冻结 EXC_CLASS 1/2/3（`NWISA-DECODER-CONTRACT.md:199-214`；
OQ-8），D2 tap 是临时映射（`NWDEC-D2-REPORT.md:245,249`；`ct_nwisa_ifu_tap.v:44-49`），
最终 C910 `ID_EXPT_VEC`/MMU cause/mtval 对齐被列为 “D2/Pass3/7”
（ADJ:825；契约:204,213）。请裁决：
(a) Pass 3 是否只做 PC/len/CF 泛化，不触碰 C910 cause↔EXC_CLASS/mtval/CSR
映射（留给 Pass 7），仅要求 BFI 旁带字段能贯穿？还是 Pass 3 需在 IFU/tap
完成真实 `acc_err/pgflt/misalign` → EXC_CLASS 映射与异常 beat 部分掩码
（`ct_nwisa_ifu_tap.v:43-49` 标 Pass 3/7）？
(b) DLC-01/redirect 非 4B 对齐/取指异常的 halt/恢复与 PC 语义在真实 IFU
splice 后如何保持（`ct_nwisa_bfi_wrap.v:106-119`；D2 报告 §5.6）？责任在
D2 还是 Pass 3？
(c) `bf_pc/bf_redirect_pc` 要求 `bit[1:0]=0`（4B 对齐），C910 取指可能产生
2B 半字流；真实 IFU 上如何保证 NWISA frame 的 4B 对齐/异常报告边界？

**Q13（验证门禁/退出标准：默认 bit-identical 的证明方式与 Pass 3 测试面）**
Pass 2d 以 token identity 5 配置 + baseline/floor/shadow + tracecmp 收口
（`P2D-B3-REPORT.md:119-160`）；Pass 3 改 PC/len/CF 共享路径更难。请裁决：
(a) Pass 3 默认 RV64 bit-identical 的硬门是 token identity（源文本等价）
还是要求综合/等价性证明（或 Verilator 网表对比）？是否允许 `ifdef` 新增逻辑
但要求默认配置 token identity=1 + baseline/floor 全绿即可？
(b) Pass 3 最小测试面是否接受“独立 NWISA TB + default/RV64 回归全绿”，
而真实 C910 shadow/switch 端到端因 D2+D3+D4+Pass3 及 Pass 4/5/6/7 依赖
延后（如实标注）？还是要求 Pass 3 内必须完成真实 C910 shadow 最小
PC/len/CF 集成冒烟？
(c) 与 D4 的关系：D4 已尽力于独立链（`NWDEC-D4-REPORT.md:434-445` 未实现
真实 C910 shadow/pcfifo）；Pass 3 是否要求同步更新 D4 golden/macro_t 字段
（若 Q3 改 macro_t）并重跑 `nwisa_uop_map_golden.py --selfcheck` 等？

---

## 7. 证据附录（搜索日志摘要 + file:line 锚点表）

### 7.1 搜索/阅读日志摘要

- 文档输入：`doc/arch/README.md` §7（Pass ladder）；`doc/arch/nwisa/decoder-arch-adjudication.md`
  §2.3/§2.8/§3/§8；`core/rtl/NWISA-DECODER-CONTRACT.md` §2/§6/§8/§10/§11；
  `doc/arch/uop-spec.md` §1/§5/§9；`doc/arch/recon/nwisa-frontend-recon.md`；
  `doc/arch/recon/viq-transport-recon.md`；`core/rtl/P2D-B3-REPORT.md`；
  `core/rtl/NWDEC-D2/D3/D4-REPORT.md`；`P2D-UISA030-REPORT.md`；
  `INTEGRATION2/3/4/5-CONTRACT.md`；`doc/arch/pass2-plan.md`；
  `doc/arch/recon/idu-inventory.md`、`rtu-lsu-cp0-inventory.md`、
  `biq-transport-recon.md`、`viq-transport-adjudication.md`。
- Vendor 搜索关键词：`PC_WIDTH`、`if_pc`、`ifu_rtu_cur_pc`、`iu_ifu_chgflw_pc`、
  `rtu_ifu_chgflw_pc`、`ID_PC`、`IR_PC`、`IR_LENGTH`、`IS_LENGTH`、`IS_LSU_PC`、
  `pc_offset`、`ROB_PC_OFFSET`、`PCFIFO_POP_WIDTH`、`pcfifo`/`pcfifo_entry`、
  `bju_pcfifo`、`bju_special_pc`、`idu_iu_rf_pipe2_offset`、`bju_br_untaken_tarpc`、
  `bju_jump_tarpc`、`bju_lo`、`32_start`、`decd_length`、`pop_h*_32_start`、
  `BTB/BHT/RAS/ind_btb` target、`rob_retire_inst0_bju_inc_pc`、
  `retire_inst0_epc`/`rtu_cp0_epc`/`retire_expt_mtval_src`、
  `rob_cur_pc_addend1`、`x_rt_read_data`/`x_rf_read_data`。
- NWISA 侧搜索：`macro_t`、`inst_len`、`pc_off`、`control_flow_kind`、
  `commit_kind`、`dbr_bundle_pc`、`dbr_len_bytes`、`PRED`、`bf_pc`、`bf_len_bytes`、
  `PC_W`、`UISA_SHADOW`、`UISA_NWISA_PROFILE`。

### 7.2 锚点表（vendor）

| 主题 | 路径:行 |
|---|---|
| pcgen PC 宽度/半字递增/高段 | `IFU/ct_ifu_pcgen.v:370,175-178,236-244,466-471,487-493,503-530,881-884,896-939` |
| IFU→ID 73-bit & ID_PC | `IFU/ct_ifu_ibdp.v:1810-1838,2822-2824`；`IFU/ct_ifu_top.v:381-386` |
| ID PC/IR PC/IR_LENGTH | `IDU/ct_idu_id_dp.v:100-111,425,447,464,960,973,1046,1059,1131,1144,1250,1280,1310`；`IDU/ct_idu_id_decd.v:400-401` |
| IR/IS 宽度/PC/长度/PCFIFO/PCALL | `IDU/ct_idu_ir_dp.v:1089-1111,1186,1228-1232,2114-2118` |
| IS pc_offset / BIQ / ROB 创建 | `IDU/ct_idu_is_dp.v:1615-1629,2023-2042,2703-2717,2770-2774,2847,2918-2923,3147-3149,3310,5941-5980,6235-6338` |
| BIQ 82-bit 布局 | `IDU/ct_idu_is_biq_entry.v:239-263,390,432` |
| RF pipe2 legacy offset/BIQ/LENGTH | `IDU/ct_idu_rf_pipe2_decd.v:55-97`；`IDU/ct_idu_rf_dp.v:3204-3280,3345-3352`；`IDU/ct_idu_uop_p2map.v:57-60` |
| short split link/length | `IDU/ct_idu_id_split_short.v:308-324,350` |
| IFU pcfifo_if | `IFU/ct_ifu_pcfifo_if.v:42-124,252,293-299,1025-1069` |
| BJU pcfifo 32 entry/entry fields/create/read/pop | `IU/ct_iu_bju_pcfifo.v:165-193,2237,1677-1693,1826-1862,1869-1926,2323-2363,2441,2488-2506,2641-2674` |
| BJU pcfifo entry length/pc | `IU/ct_iu_bju_pcfifo_entry.v:47-71,80-90,243-272,360-410` |
| BJU offset/target/canonical/chgflw | `IU/ct_iu_bju.v:111-124,189-194,558-601,673-727,742-747,931-942,974-984,1010-1012,1107-1116` |
| BJU special PC / auipc link | `IU/ct_iu_special.v:64,131,301-315,355-363`；`IU/ct_iu_bju_pcfifo.v:2360,2441` |
| ROB entry/pc_offset/64 entries | `RTU/ct_rtu_rob_entry.v:97,192,451-491,513`；`RTU/ct_rtu_rob.v:6003-6018` |
| ROB PC 恢复/退休 PC/pcfifo/异常 | `RTU/ct_rtu_rob_rt.v:970-1003,1483-1485,1712-1739,1915-1917,2071-2072,2134-2173,2189-2197,2221-2247,2353,2385-2392` |
| RTU 异常 EPC/mtval/chgflw | `RTU/ct_rtu_retire.v:1216-1232,1315-1325,1582,1965`；`RTU/ct_rtu_top.v:688-691,842-843` |
| IFU RVC predecode/IBUF | `IFU/ct_ifu_precode.v:236-275`；`IFU/ct_ifu_ibuf.v:3190,3396-3414,3438-3440,5640-5648`；`IFU/ct_ifu_ibuf_entry.v:72-88,180-200` |
| 预测器位宽 | `IFU/ct_ifu_btb.v:66,78-79,92-105,365-366`；`IFU/ct_ifu_l0_btb.v:477-499`；`IFU/ct_ifu_ras.v:55-65,70-125,252`；`IFU/ct_ifu_ind_btb.v:70,283-287` |

### 7.3 锚点表（core / doc / NWISA）

| 主题 | 路径:行 |
|---|---|
| Pass ladder/Pass 3/Pass 4 | `doc/arch/README.md:139-140,141-142`；不变量 `:130-149` |
| ADJ PIN 清单/裁决 | `doc/arch/nwisa/decoder-arch-adjudication.md:549-563,57-59,67-68,273,285-297,527-546,825,1010-1016` |
| 契约 §8 契约/PIN | `core/rtl/NWISA-DECODER-CONTRACT.md:1696-1792,50-63,114-123,199-214,1700-1760,1762-1781` |
| 契约 §6/§7 macro_t/串行 | `core/rtl/NWISA-DECODER-CONTRACT.md:541,606-665,747,906,1336-1384,1558-1576` |
| uop-spec 差异/CF/Pass3 注 | `doc/arch/uop-spec.md:44-50,139-144,183` |
| U0 macro_t 布局/uisa_defs | `core/generated/uisa_defs.v:286-288,414-422,455-458,464-466,596-644,647,777-...` |
| uisa_spec macro/CF/COMMIT | `core/generator/uisa_spec.py:60-86,326-341,460-481,519-...` |
| D4 macro_t/PC/DBR | `core/rtl/NWISA-DECODER-CONTRACT.md:1336-1384`；`core/rtl/ct_nwisa_uop_map.v:1088-1115`；`core/rtl/ct_nwisa_uop_emit.v:36,45,65,142-157,282`；`core/rtl/ct_nwisa_decode_core.v:74-95,261-262`；`core/rtl/NWDEC-D4-REPORT.md:127,434-445` |
| D2 独立模块/Pass3 待办 | `core/rtl/NWDEC-D2-REPORT.md:170-193,230-270`；`core/rtl/ct_nwisa_ifu_tap.v:1-60,87-93`；`core/rtl/ct_nwisa_bfi_wrap.v:57-119,190-193`；`core/rtl/ct_nwisa_fab.v:87,99,106,110,125` |
| Pass 2 冻结/中性证据 | `core/rtl/P2D-B3-REPORT.md:7,101,119-134,141-160`；`core/rtl/P2D-UISA030-REPORT.md:17-19,34-37,152-189,230-234` |
| P2X/P2BX/P2CX/P2DX 冻结 | `core/rtl/INTEGRATION3-CONTRACT.md:31-35,148-149`；`core/rtl/INTEGRATION4-CONTRACT.md:23,110,160-162`；`core/rtl/INTEGRATION5-CONTRACT.md:10-13,40-42,100-113,300-307` |
| p2map 退役/BIQ 遗留 | `core/rtl/INTEGRATION2-CONTRACT.md:98`；`doc/arch/pass2-plan.md:8,14,54-56`；`doc/arch/recon/biq-transport-recon.md:604-612,735-750` |
| 基线/回归设施 | `ci/baseline/BASELINE.md:1-20`；`ci/floor/FLOOR.md:1-35`；`ci/shadow/`；`core/tb/nwisa_uop_map_golden.py`；`core/tb/tb_nwisa_decode_core.v` |

### 7.4 未验证/待复核项（诚实登记）

1. `IP/IBUF` 中 `entry_pc`/`ID_PC[14:0]` 的确切单位（半字 vs 字节）未逐位
   验证；仅由 `if_pc[38:0]` 半字架构及 `ct_nwisa_ifu_tap.v:26-31` 推断为
   半字低段。
2. `ct_ifu_ifdp.v:1425` 的 `pc[2:0]` onehot 与 h1..h8 halfword 顺序未直接
   读取验证；D2 tap 注释基于 prior recon；需 P3-B 复核（OQ-6）。
3. `ct_ifu_ibdp.v:1823` 参数 `ID_PC=63`；`:73` 位域表 `ID_PC[63:49]`
   是否正确对应（15 bit）需以实际位域参数表 `:1817-1835` 为准；已核对
   `[ID_PC:ID_PC-14]` 为 15 bit。
4. prior `idu-inventory.md` 的 `IR_PC` “14 bit” 为算术笔误，本 recon 按
   vendor 15-bit `[167:153]` 记录。
5. BJU `bju_jump_tarpc`/`pcfifo_ind_target_pc` 的 21-bit offset 单位
   （halfword vs byte）在部分路径（`ct_ifu_pcfifo_if.v:293-299` 直接以
   byte 目标减 `offset[20:0]`）与 BJU 半字 `offset[20:1]` 之间可能存在
   单位细节不一致；未逐位追踪所有预测路径，Pass 3 实现前需复核。
6. `ct_ifu_ipdp.v` 中 `offset_ind_br` 生成（21-bit）与 `pcfifo_if`
   消费细节未完整追踪；只确认端口 `[20:0]` 与 `vghr[21:0]`。
7. 未读取 `ct_ifu_top.v` 全部 4k+ 行与 `ct_iu_top.v` 全部连线；仅核对与
   PC/pcfifo/BJU 相关端口/实例。
8. `rtu_cp0_epc/mtval` 的 40-bit sign/zero 扩展与 MMU 模式下 63/64-bit
   地址的具体交互未运行仿真核对；按源码注释记录。
9. 未进行任何 RTL 修改或仿真（本 recon 只读）；所有“可验证/测试建议”为
   计划性建议，不是已执行结果。

---

*本文结束。建议 Pass 3 启动前先由 oracle 关闭 §6 Q1–Q13，特别是 Q1（Pass 3/4
边界）、Q2（PC 宽度/半字-字节桥接）、Q3（macro_t vs 旁表 PC 归属）、Q7
（默认 netlist 中性机制许可）与 Q4/Q5/Q9（pcfifo/BJU/BIQ 格式与返回点）。*
