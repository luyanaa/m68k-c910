# NWISA 前端集成面侦察（C910 前端 ↔ NWISA Decoder 立项）

> 状态：recon（只读侦察报告，2026-12-30）。范围：C910 IFU/ID/IR/IS/RTU
> 现有前端与交接面；NWISA 语义/编码冻结文档；µISA 规范与现有 shadow 插件边界。
> 目的：为 **NWISA decoder RTL 立项** 提供精确的集成面、规格缺口与 lane 划分输入，
> 不产出 RTL、不预设实现方案。所有路径相对 `/home/yanlu/m68k-c910`。
> 引用格式：`path:line`。

---

## 0. 关键发现摘要

1. **C910 前端是 RV64/RVC 硬连线，不存在 ISA 模式概念。** 取指预译码直接匹配
   RISC-V 7-bit/压缩分支 opcode（`ct_ifu_precode.v:131-139`），ID 用
   `x_inst[1:0]==2'b11` 定义长度（`ct_idu_id_decd.v:400-401`），x0 在 RAT 中
   硬连（`doc/arch/recon/idu-inventory.md:68-69`），fence/csr 靠固定 opcode
   识别（`ct_idu_id_ir_decd.v` 等）。插件边界目前只是 **ID→IR 的 RV64 shadow
   adapter/packer**（`doc/arch/README.md:13`、`core/rtl/ADAPTER-PORTS.md`）。
2. **取指侧每拍只有 1 条 128-bit cache line / 8 个 halfword（16 B）的带宽；IBUF
   总容量 32 个 halfword（16 词=512 bit）。** icache 每 way 数据口 128 bit
   （`ct_ifu_icache_if.v:118-124`）；IF 级向 IP 级传 h1..h8 共 8 个 16-bit
   halfword/way（`ct_ifu_ifdp.v:374-419`）；IBUF 深度 32 项×16 bit
   （`ct_ifu_ibuf.v:3190`、`ct_ifu_ibuf_entry.v:185` 注释）。一个 512-bit NWISA
   bundle 恰好占满整个 IBUF，且至少需要 4 个取指周期才能取齐。
3. **现有 RVC 长度累积机制是“halfword 流 + 每 halfword `32_start` 标记”。**
   IP 级预译码按低 2 位产生 32-bit 起始位（`ct_ifu_precode.v:237-266`），
   IBUF 为每个 halfword 条目存 `entry_32_start`，弹出时用 5-bit `32_start`
   位图（最多前移 6 个 halfword）把 halfword 拼成 3 条指令
   （`ct_ifu_ibuf.v:5643-5648, 7918-8412, 3396-3474`）。该结构可推广为
   “32-bit syllable + bundle 头长度”流，但**不是**现成可变长 bundle 重组器。
4. **当前发射/译码吞吐链：IFU→ID 3 条/拍、ID→IR/IR→IS 4 槽/拍、ROB 创建 4/拍、
   退休 3/拍。** IFU→ID 3×73 bit（`ct_ifu_top.v:381-387,2427-2432`）；
   ID 输出 4×178 bit IR 字（`ct_idu_id_dp.v:138-141,442-492`）；IR→IS 4 槽
   （`ct_idu_ir_dp.v:1323-1341`）；ROB 最多 4 create/3 retire
   （`ct_idu_is_dp.v:2789-2851,3158-3252`、`ct_rtu_rob.v:612-626`）。NWISA
   bundle 最多 13 个操作，**发射粒度必然要选“分块多拍”或“后端加宽”**；
   4-wide 后端决定了近期只能分块。
5. **bundle 边界由 header 6-bit `fmt` 自含长度**（`header_layout`:
   fmt[5:0]+grp_mask[20:6]+reserved[31:21]；`core/nwisa/dec/golden_decode_tables.json`，
   见 `core/nwisa/spec/catalog_draft.py:48-62`、`doc/arch/nwisa/encoding-v1-design.md:297-332`）。
   合法长度集 `{64,96,128,256,384,480,512}` bit。32-bit 对齐下，顺序流只需从
   上一 bundle 头部算出长度即可定界；重定向目标只做 32-bit 对齐检查（运行时
   fetch-alignment exception），非“真实入口”属软件责任
   （`doc/arch/nwisa.md:758-764`）。
6. **语义输出面远比 RV64 复杂：** 每 bundle 可达 13 op + 2 X + 4 L + D 双半；
   操作数编码 Scheme A6；X 辅助字节通道（guard/sel/carry/modifier）；64-bit
   literal；sentinel；DLC-01..23 格式级合法性；fault slot 编号见
   `doc/arch/nwisa.md:661-717`、`doc/arch/nwisa/encoding-v1-design.md:499-528`。
   这要求 decoder 是“字段提取 + 合法性检查 + µop 路由”，而不是 RVC 式译码。
7. **µISA 字段面已有基础但缺口明确：** `logical_uop_t` 162 bit 已有
   src0/1/2、pred_src/pred_dst、attributes、group_seq/first/last、macro_ref
   （`core/generator/uisa_spec.py:247-263`）；但谓词物理寄存器文件/rename
   在 C910 后端不存在（RAT 33 项、PRF 96 项仅 int/fp/vec；
   `doc/arch/recon/idu-inventory.md:68-72`），carry/cmp 对写/PRED_OP/
   predicated merge 写回/`.be`/`.so`/imm64/inst_len 扩容均未在编码载体上闭合
   （`doc/arch/nwisa.md:923` Q16）。
8. **控制流/PC 存在多处 RV 假设需要泛化：** IR/ID 只携带 15-bit PC 低段；
   ROB 存 3-bit halfword `pc_offset`（`ct_idu_is_dp.v:1941-1965,2645-2659`）；
   分支目标计算用 21-bit halfword 偏移加 PC（`ct_iu_bju.v:112,673-681`），
   而 NWISA 是 32-bit 字节偏移、基准=bundle 起始 PC、范围 ±2GB
   （`doc/arch/nwisa.md:767-777`，`encoding-v1-design.md:217-222`）。
   C910 PC 宽度是 40 bit（`ct_ifu_pcgen.v:370`），NWISA 间接跳转为全 64-bit
   寄存器值（`nwisa.md:776-777`）。
9. **bundle 原子提交是前端契约（即使 Pass 4 才实现）：** bundle 必须是
   `macro_t` 语义边界（固定 PC、`@n` 作用域、fault slot、异常返回点、中断
   采样点）；分块发射跨拍时必须保证所有 piece 共享同一 macro/bundle 身份、
   `group_seq` 连续、flush 原子清除、不得产生孤儿 continuation。`commit_kind`
   已有 `GROUP/ATOMIC` 枚举（`uisa_spec.py:204-207`），但 `README.md:91-99`
   的 Macro ROB/Assist Engine 尚未实现，且 13-op bundle（叠加 store/AMO 裂化）
   可能超过“普通 macro 8/16 µops”阈值，需要立项时裁决。
10. **可复用验证设施成熟：** Lane A 三方差分 harness（独立 golden +
    legacy 参考 + JSONL + 4-state + 白名单）、Pass 2b/2c 穷举/变异矩阵、
    `ci/baseline`、`ci/floor`；NWISA 侧已有独立参考解码器/黄金表
   （`core/nwisa/dec/decoder.py`、`golden_decode_tables.json`、
   `doc/arch/nwisa/toolchain-design.md:501-513,600-638` 明示两条验证通道）。

---

## 1. 阅读基准（冻结前提）

| 输入 | 状态 | 关键引用 |
|---|---|---|
| NWISA 语义 | v0.4.3 冻结 | `doc/arch/nwisa.md:1-40`；§3 bundle/group `:92-210`；§6 µISA 映射 `:274-308`；§12 谓词/carry `:562-653`；§13 异常 `:661-717`；§16.1 控制流 `:750-784`；§16.4 操作表 `:838-905` |
| NWISA 编码 | v1.0 冻结 | `doc/arch/nwisa/encoding-v1-design.md:1-14`；header/格式目录 `:297-332`；X/A6/D 布局 `:97-181`；DLC `:499-528`；译码复杂度 `:543-553` |
| 机读事实源 | catalog + golden 表 | `core/nwisa/spec/catalog_draft.py:48-62`；`core/nwisa/dec/golden_decode_tables.json`（16 格式、256 opcode、A6 256 字节、DLC-01..23）；生成器 `core/nwisa/dec/gen_decode_tables.py:1-18` |
| µISA | v0.2 | `doc/arch/uop-spec.md`；机器可读 `core/generator/uisa_spec.py` |
| 迁移边界 | Pass 1/2a-2c 已实施 | `doc/arch/README.md:13-20,130-149`；`core/rtl/ADAPTER-PORTS.md`、`INTEGRATION-MAP.md`、`INTEGRATION2/3/4-CONTRACT.md` |
| 前端立项登记 | 已登记为独立立项 | `doc/arch/pass-vliw0-plan.md:87-92`（“后续 NWISA 前端 RTL（独立立项）”） |

---

## 2. IFU 结构（取指/预译码/IBUF）

### 2.1 流水级地图（`ct_ifu_top.v`）

顶层实例顺序（`ct_ifu_top.v:1736-4306`）：

```
pcgen (取指 PC/redirect) → icache_if (数据/标签/预译码阵列)
   → ifdp (IF 级：从 icache 取 128b/way，输出 h1..h8 与 precode 到 IP)
   → ipdp (IP 级：预译码/对齐/分支首条识别/向 IBUF 写 up to 9 halfword)
   → ibuf (IBUF 32×16b) / lbuf (循环缓冲 16×16b) / bypass 3 条
   → ibdp (IB 级：弹出 3 条 32-bit 指令，拼 73-bit ID 字)
   → IDU (ct_idu_id_dp)
```

- IFU 输出给 ID：3 路 73-bit（`ifu_idu_ib_inst0..2_data[72:0]` +
  `_vld`）与 `pipedown_gateclk`（`ct_ifu_top.v:381-387,2427-2432`）。
- ID 给 IFU 的反压：`idu_ifu_id_stall` / `idu_ifu_id_bypass_stall`
  （`ct_ifu_top.v:273-274,2051-2053`）。
- 分支预测/重定向单元：`btb`（4 way，tag 10b / target 20b，
  `ct_ifu_btb.v:92-105,365-366`）、`bht`（pred/sel 阵列，index 10b/7b，
  `ct_ifu_bht.v:131-135,548-557`）、`l0_btb`（16 entries，`ct_ifu_l0_btb.v:139-202`）、
  `ras`（12 entries，`ct_ifu_ras.v:69-104`）、`ind_btb`（间接跳转预测）、
  `sfp`（向量/no-spec shadow fetch predictor，`ct_ifu_sfp.v`）。
- 重定向/冲刷入口：`iu_ifu_chgflw_pc/vld`（BJU 分支解析）、
  `rtu_ifu_chgflw_pc/vld` + `rtu_ifu_flush`（退休恢复/异常），
  `had_ifu_pcload`、`vector_pcgen_pc`；顶层信号见
  `ct_ifu_top.v:135-166,278-302`；`pcgen` 优先级 mux 见
  `ct_ifu_pcgen.v:408-424,669-682`。

### 2.2 取指宽度与缓存行

- icache 数据阵列 2 way × **128 bit/way**（4 bank ×32 bit）：
  `ct_ifu_icache_data_array0.v:54-58`；`ct_ifu_icache_if.v:100-124`。
- 预译码位由 refill 路径写入每个 halfword 的 4-bit precode：
  `ct_ifu_precode.v:23-24`（128b→32b precode）；icache 预译码阵列
  `ct_ifu_icache_predecd_array0/1.v`；refill 生成 precode
  `ct_ifu_l1_refill.v` + top `ct_ifu_top.v:1499`。
- IF 级按 way0/way1 分别接收 128 bit（8 个 halfword），每个 halfword 分成
  高 14 bit + 低 2 bit 传到 IP（`ct_ifu_ifdp.v:374-419,264-265`）。
- IP 级一次处理 h1..h8（8 个 halfword）加上携带的 head `h0`（1 个 halfword），
  IBUF 最多写入 9 个 halfword/拍（注释“There are most 9 Half will be wrote
  into ibuf”，`ct_ifu_ibuf.v:3438-3439`；create 指针 9 组
  `ct_ifu_ibuf.v:3422-3440`；IP→IB 的 `ipdp_ibdp_hn_vld[7:0]` 与 h0
  `ct_ifu_ipdp.v:6126-6204`）。
- 因此**现有取指数据通路预算 = 每拍 128 bit（16 B，8 halfword）进入 IF/IP；
  IBUF 写 9 halfword（含跨拍 head）**。最大 512-bit bundle 需要 4 个取指行/
  周期（若完全对齐）。

### 2.3 IBUF / loop buffer / bypass

- IBUF：`ENTRY_NUM=32`，每项 16-bit `entry_inst_data`（
  `ct_ifu_ibuf.v:3190`；`ct_ifu_ibuf_entry.v:78,106,185`）。总计 **512 bit**。
  另带 per-halfword 元数据：`entry_pc[14:0]`、`entry_32_start`、
  expt/pgflt/acc_err、`split0/1`、`fence`、`bkpta/b`、`no_spec`、
  向量 `vl/vlmul/vsew`（`ct_ifu_ibuf_entry.v:72-88,180-200`）。
- 循环缓冲 LBUF：`ENTRY_NUM=16`（16×16 bit=256 bit；`ct_ifu_lbuf.v:1217`），
  存同类 halfword 元数据。
- bypass 路径：空 IBUF 时把 IP 输出的 3 条指令直接送 IB 输出端（
  `ct_ifu_ibuf.v:9570-9618`；merge 路径 `:9391-9561`）。
- 弹出：IB 级一拍最多弹 3 条指令，按 `pop_h0..h4` 的 `32_start` 位图 casez
  从 5/6 个 halfword 拼装（`ct_ifu_ibuf.v:7918-8412`；retire 步长 casez
  `+3..+6` halfword `:3396-3474`；head `h0_32_start` 来自上拍
  `ct_ifu_ibuf.v:5642-5648`）。

### 2.4 IFU 内的 RV64 专属预译码

- `ct_ifu_precode.v` 对 8 个 halfword 逐位检查 RISC-V/压缩分支 opcode，
  产生 `{ab_br, br, bry1, bry0}` precode（`ct_ifu_precode.v:112-139,237-266`）。
- IP 级 `ct_ifu_ipdecode.v` 逐 halfword 识别 `jal/jalr/branch/auipc/ld/st/
  fence/csr/vsetvli`、取 21-bit 偏移、源/目的寄存器（`ct_ifu_ipdecode.v:97-160`，
  实例连接 `ct_ifu_ipdp.v:2140-2200`）。
- IP 级用 `bry0/bry1` 推导指令起始，`h1_vld_after_head`、`hn_vld_after_head`
  及“首个分支截断 tail”掩码（`ct_ifu_ipdp.v:3690,3802,4259-4460,4586-4660`）。
- `ct_ifu_decd_normal.v` 是 IFU 内部普通指令分类辅助（fence/ld/st/
  `32_start` 相关）；`ct_ifu_vector.v` 处理向量取指特殊规则。
- **结论：IFU 预译码与 IP 级分支预测全部以 RV64 指令边界/操作码为前提；
  NWISA 不能沿用这些匹配逻辑，只能复用其“数据流+缓存+预测框架”。**

---

## 3. 当前译码路径（IFU→ID→IR→IS）

### 3.1 IFU→ID 73-bit 字

`ct_ifu_ibdp.v:1819-1835` 参数：

| 位段 | 字段 | 说明 |
|---|---|---|
| [31:0] | `ID_OPCODE` | 32-bit 指令（16-bit 压缩时高 16 位为 0；`ibuf.v:7922` 等） |
| [32] | `ID_EXPT_VLD` | 取指/MMU/访问异常有效 |
| [36:33] | `ID_EXPT_VEC` | 异常向量 |
| [37] | `ID_HIGH_HW_EXPT` | 32-bit 指令低 half 命中异常 |
| [38] | `ID_SPLIT_LONG` | long split（AMO/fence）标记 |
| [39] | `ID_FENCE` | fence 标记 |
| [40] | `ID_SPLIT_SHORT` | short split 标记 |
| [41] | `ID_BKPTB_INST` / [42] `ID_BKPTA_INST` | 断点匹配 |
| [43] | `ID_NO_SPEC` | 禁止推测命中 |
| [45:44] | `ID_VLMUL` / [48:46] `ID_VSEW` | 向量元数据 |
| [63:49] | `ID_PC`（15 bit） | 仅 PC 低 15 bit |
| [71:64] | `ID_VL` / [72] `ID_VL_PRED` | 向量元数据 |

打包与异常向量覆写见 `ct_ifu_ibdp.v:2771-2830`。**没有 bundle 长度、fault slot、
ISA 模式、谓词、prediction tag 字段。**

### 3.2 ID 级译码/展开

- ID 输入 3 路 73-bit（`ct_idu_id_dp.v:109-111`）；每条先译码长度/寄存器域
  （`ct_idu_id_decd.v:400-401` 长度；`ct_idu_id_dp.v:732-830` 实例）。
- ID 输出 4 路 178-bit IR 字（`ct_idu_id_dp.v:138-141`；位域参数 `:442-492`）；
  4 路来自“3 条输入 + short/long split/fence 展开”（`ct_idu_id_dp.v:1582-1676`；
  split 模块 `ct_idu_id_split_short.v`、`ct_idu_id_split_long.v`、
  `ct_idu_id_fence.v`）。
- 异常路径：IFU exception 与 ID illegal 汇成 `id_expt_inst*`，写
  `IR_EXPT`/`IR_ILLEGAL`，`IR_INST_TYPE=SPECIAL`（`ct_idu_id_dp.v:1177-1310`）。
- 长度：`IR_LENGTH` 1 bit（4B/2B）；ROB 侧存 `pc_offset[2:0]` halfword 步长
  （`ct_idu_is_dp.v:2645-2659,1941-1965`）；BJU 另拷一份 `BIQ_LENGTH`
  （`ct_idu_is_dp.v:5886,5906`）。
- x0 特判：ID 生成 `IR_DST_X0`，IR 抑制物理分配（
  `doc/arch/recon/idu-inventory.md:68-69`）。
- 现有 split 机制（`ct_idu_id_split_long.v` AMO/LR/SC 1–5 pieces，`short`
  JAL/link、indexed load/store 2 pieces；详见
  `doc/arch/recon/idu-inventory.md:74-91`）本质是重写 RISC-V opcode，而非直接
  产出 logical µop（`idu-inventory.md:91`）；NWISA decoder 应直接产出 µop 序列。

### 3.3 IR / IS / ROB 宽度

- IR→IS 边界：4×271 bit + match/dep/ctrl（`ct_idu_ir_dp.v:1089-1140,1323-1341`；
  `doc/arch/recon/idu-inventory.md:97-101`）。
- IS dispatch：4 个 slot 有效（`ctrl_dp_is_inst0..3_vld`，`ct_idu_is_ctrl.v:986-989`；
  `ct_idu_is_dp.v:1990-1993`）；各队列从 4 slot 中选 create0/create1
  （`ct_idu_ir_ctrl.v:1503-1549`、`ct_idu_is_dp.v:5230 附近`、recon
  `idu-inventory.md:19`）。
- ROB 创建最多 4 条/拍（`ct_idu_is_dp.v:2789-3252`；`ROB_WIDTH=40`, `ROB_PC_OFFSET=6`
  `:1941-1965`）；退休最多 3 条/拍（`ct_rtu_rob.v:612-626`）。
- PC/控制流：`IR_PC` 15 bit 低段；全 40-bit PC 走 pcfifo（`ct_ifu_pcfifo_if.v:42-61`
  40-bit `cur_pc/tar_pc`；`ct_iu_bju_pcfifo_entry.v:83-86`）；BJU 使用 pcfifo
  中的 40-bit PC 与 21-bit offset 计算 target（`ct_iu_bju.v:112,673-718,740-742`）。
- 异常：IFU expt 标志随 IFU→ID→IR→IS→ROB 传递（`IR_EXPT`/`IS_EXPT`，
  `ct_idu_ir_dp.v:2106` 等）；`ct_rtu_rob_expt.v` 汇总各 pipe 异常，RTU 退休送
  CP0 `rtu_cp0_expt_vld/mtval`（`ct_rtu_retire.v:500-502`）。
- 非法指令：`IR_ILLEGAL` 权威在 ID；IR 重译码用 `!x_illegal` 门控所有类别
  匹配（`ct_idu_ir_decd.v:185-212`）；uop-spec 约定 illegal 唯一权威在
  `macro_t.exception_class`（`doc/arch/uop-spec.md:135-137`）。

---

## 4. 关键问题：NWISA 可变长 bundle 取指与边界

### 4.1 NWISA bundle 格式与边界自含性

- Header 32 bit：`fmt[5:0]`、`grp_mask[14:0]`（位于 bits[20:6]）、
  `reserved[31:21]`（必须 0，`encoding-v1-design.md:133-181`；
  `catalog_draft.py:48-62`；golden JSON `header_layout`）。
- `fmt` 0..15 对应 16 格式目录，bundle 总长 = 32 + 32×(nO+nD+nX+nL) bits：
  合法 **64/96/128/256/384/480/512 bit = 2..16 个 32-bit 词**；
  `nO+nD+nX+nL ≤ 15`、`max_ops=13`、`nX≤2`、`nL≤4(effective)`（
  `encoding-v1-design.md:297-332,338-354`；`catalog_draft.py:130-160`）。
- 载荷槽类型 O/D/X/L 的位置由 `fmt` 固定查表；**不需要 stop bit/逐槽长度
  判别**：得到 header 的 6-bit fmt 就能确定整个 bundle 的字节长度及每个槽的
  类型/偏移（`encoding-v1-design.md:302-320`）。
- 32-bit 音节对齐：bundle 起始 = 4-byte 对齐；顺序下一 bundle = 当前起点 +
  长度。分支/间接跳转目标仅做运行时 32-bit 对齐检查（`nwisa.md:758-764`）；
  是 bundle 入口由软件/链接器保证，硬件不验证“是否真实入口”。

**与 RVC 的对比**：RVC 是“每条指令 16/32-bit、需从低位 opcode 逐条判断边界”，
因此 C910 要在每个 halfword 上存 `32_start` 并预译码；NWISA 是“bundle 头在
起始 32-bit 词内显式给总长，内部槽固定由目录定义”，**边界查找比 RVC 简单
（只需读 header 的 fmt，不需要逐条长度链）**，但**需要跨 cache line 缓存
整个 bundle 并完成槽/辅助字节/literal 的字段抽取**。

### 4.2 现有半字长度累积结构能否推广？

现有结构（见 §2.2-2.3）可抽象为：

1. 取指流：128 bit/拍（8 halfword），加跨拍 head `h0`；
2. IFU 预译码：每个 halfword 附 4-bit precode（分支+32_start）；
3. IBUF：32×16-bit 环形缓冲，per-halfword `32_start`；写 up to 9 halfword/拍；
4. IB 弹出：按 `32_start` 位图把 1–6 个 halfword 拼成 3 条 32-bit 指令，
   指针前进 3–6 halfword（`ibuf.v:3396-3474,7918-8412`）。

推广到 NWISA 的可行性：

- **可复用的部分**：128-bit/拍取指带宽、环形缓冲+指针+valid/retire 机制、
  per-halfword 元数据（可换成 per-syllable 元数据）、跨拍 head 对齐思路、
  `pcgen` 的重定向/对齐框架、pcfifo 的全 PC 旁路。
- **必须替换/新增的部分**：
  1. 逐 halfword 的 RVC `32_start` 判别 → 每 2 个 halfword 固定合成 1 个
     32-bit syllable，并按 bundle 头 `fmt` 确定 bundle 长度（**不是**根据
     低 2 bit 逐指令猜测）；
  2. IBUF 条目语义从“16-bit halfword/32-bit 指令”升为“32-bit syllable +
     bundle 起始/槽序元数据”，且需要能容纳**整个 bundle**（至少 16 词=64 B）。
     现有 32×16b 恰好 512b **没有余量**：一个最大 bundle 占满全部 IBUF，
     无法同时保留下一个 bundle/对齐余量/重定向重叠；LBUF 16×16b=256b
     也装不下最大 bundle。立项须决定扩 IBUF（例如 64+ halfword 或改为
     32-bit×N 的 bundle 缓冲）或另设 bundle assembly buffer。
  3. 现行 IB 弹出固定 3 条指令/拍（最多 6 halfword/拍）→ NWISA 需按
     “bundle 内 µop 分块”弹出（见 §5）。
- **逐拍比特预算证据**：icache 128b/拍、IFU→IP 8 halfword/拍、IP→IB 9 halfword/拍、
  IFU→ID 3×73b=219b/拍、ID→IR 4×178b=734b/拍。NWISA 一个 512-bit bundle
  最少需 4 拍取指（128b/拍）和 4 拍 ID→IR 发射（4 槽/拍，13 op）；典型
  128/256-bit bundle 需 1–2 拍取指、1–2 拍发射。

### 4.3 header 抽取需要多少逻辑

- Header 位于 bundle 起始 32-bit 词，需在第一个 syllable 到齐后立即译出
  `fmt/grp_mask/reserved`；若 bundle 起始不在当前 128-bit 取指窗首，需要
  **跨 beat 对齐移位 mux**（按 syllable 索引 0..3 选择 2-word 拼接），然后
  查 16 格式目录得到 `nO/nD/nX/nL` 与槽偏移。
- X 辅助字节是 **byte-aligned**（每 guard/sel/carry/modifier 1B，adc/sbc 2B），
  目录给出每 op 的 aux 记录数，按 program order 在 X 槽字节数组上前缀求和
  定位（`encoding-v1-design.md:82-127,131-181`）；译码深度约 7 级
  （`encoding-v1-design.md:543-553`）——这是 decoder RTL 的关键时序风险，
  oracle 已冻结“若时序失败只能流水化/µop cache，不改编码”（
  `encoding-v1-design.md:565-570`）。
- D 音节双 half：H0=bits[31:16] 为 program-order first，H1=bits[15:0] second；
  sentinel D=9、O=0xB1 不占 program order/fault slot/group（
  `encoding-v1-design.md:150-176,2.3`；`nwisa.md:410-413`）。
- Literal：L 槽按 (value,width) canonical 去重；64-bit 为偶对齐 L 槽对/低字
  在前恒 LE；LITREF 编码 `bits[7:6]=10, bit5=0, bit4=1, bit3=width, bits[2:0]=index`；
  非规范 64-bit 必须接受并解完整 64-bit（DLC-05）（
  `encoding-v1-design.md:200-229`；`catalog_draft.py` DLC-03..05/13/20/23）。
- 所有这些字段都在 **bundle 字节**上，与“RVC 高 16 位扰动/长度判定”无关；
  decoder 需要的是 bundle 级缓冲+字段提取，而不是指令级预译码。

---

## 5. 译码宽度与 µop 发射粒度

### 5.1 NWISA 容量与现有后端接受能力

- NWISA：max 13 ops/bundle、max 13 groups、max 15 payload slots；
  一组 bundle 可能带 D 双 half（每槽 2 op）与 X/L（`catalog_draft.py` CAPACITY；
  `encoding-v1-design.md:338-354`）。
- 现有后端：
  - IFU→ID：3 条/拍（`ct_ifu_top.v:381-387`）；
  - ID→IR：固定 4 槽 178 bit（`ct_idu_id_dp.v:138-141`）；
  - IR→IS：4 slot（`ct_idu_ir_ctrl.v:1503-1549`、`ct_idu_is_dp.v:1990-1993`）；
  - dispatch 每队列 create0/1 两口，4 slot 中选取（`ct_idu_is_dp.v:5230 附近`，
    `INTEGRATION3-CONTRACT.md:37-45`）；
  - ROB create 4/拍、retire 3/拍（`ct_idu_is_dp.v:2789-3252`、`ct_rtu_rob.v:612-626`）。
- 结论：**“一 bundle 一拍译码成 13 µop”与现有 4-wide 后端不兼容**。
  不把 4 槽扩到 13 槽就需要分块（bundle spans multiple cycles），每拍最多
  4 个 µop（IR 槽上限），剩余 op 以 continuation piece 跨拍发送。
  若坚持 one-bundle-per-cycle，则 ID→IR、rename RAT 端口、IS dispatch、
  ROB create、IQ create 全线需要宽化到 ≥13（见 §12 备选 C）。

### 5.2 发射粒度建议与约束

- 逻辑 µop 数 ≠ NWISA op 数：store 可能拆 STORE_ADDR+STORE_DATA；AMO 拆
  load/ALU/store 2–5 pieces（`uop-spec.md:274-286`；`INTEGRATION4-CONTRACT.md:85-98`）；
  unaligned split 动态拆；因此 13-op bundle 理论 µop 数可远超 13
  （衬底风险见 §9）。
- 分块发射必须携带 bundle 级身份：`macro_t` 复制、`first/last`、`group_seq`
  跨拍连续（uop-spec §6 `:147-157`），且分块不能改变 program order
  （NWISA program order = slot-word 序 O槽升序→D槽 H0→H1；
  `encoding-v1-design.md:159-176`）。
- `logical_uop_t` 的 `macro_ref` 只有 4 bit（最多 16 macro/slot packet），
  当前每拍最多 4 槽，足够标识同一 bundle 内各 µop；`group_seq` 6 bit 可容纳
  13 op/多 piece（`uisa_spec.py:258-261`）。跨拍时 macro_ref 只是拍内索引，
  需 macro_t 的聚合状态保证跨拍同一 macro。

---

## 6. PC、控制流预测与异常元数据

### 6.1 Bundle PC 粒度

- 现有 ID/IR：`ID_PC[14:0]` 仅 15-bit 低段（`ct_ifu_ibdp.v:1823`）；
  全 40-bit PC 通过 IFU pcfifo 给 BJU/特殊单元（`ct_ifu_pcfifo_if.v:25-61`；
  `ct_iu_bju.v:123-140`）；ROB 存 `pc_offset[2:0]` halfword 累加，退休 PC
  通过 pcfifo+offset 重建（`ct_idu_is_dp.v:2645-2659`、`ct_rtu_retire.v:78-108`）。
- NWISA：所有 µop 必须归属 **bundle 起始 PC**（异常/分支基准/返回点/fault slot
  都以 bundle PC 为锚，`nwisa.md:661-692,767-777`）；`call` 链接写
  `bundle_start + bundle_len` 到 r31（`nwisa.md:767-773`）。
- 这要求：
  1. bundle 内所有 µop 共享 `bundle PC`；不能再沿用“每条指令各有 4B/2B
     pc_offset 累加”的隐含假设；`IR_PC`/LSU PC 字段可复用为 bundle PC 低段，
     但 `IR_LENGTH`/ROB pc_offset 必须泛化为 bundle 字节长度（Pass 3 已登记，
     `README.md:139-141`）；
  2. `macro_t.pc_off` 是 15-bit legacy 镜像、`inst_len` 5-bit
     （`uop-spec.md:36-37`；`uisa_spec.py:266-279`）→ bundle 最大 64B 需
     ≥7-bit（`nwisa.md:303-305` Q16）；C910 PC 当前 40-bit，而 NWISA 寄存器/
     间接跳转全 64-bit（`nwisa.md:776-777`）→ 高位/canonical 地址处理需立项
     裁决。
- pcfifo：当前为“分支指令”建 40-bit PC 条目（`ifu_iu_pcfifo_create*`，
  `ct_ifu_top.v:111-130`、`ct_iu_bju_pcfifo_entry.v:83-86`）。NWISA 每 bundle
  至多 1 个控制流且位于末 group（`nwisa.md:752-756`），因此 pcfifo 粒度可保持
  “每 bundle 一条 branch 条目”，但条目中 `length` 只有 1 bit（`bju_pcfifo_entry.v:50,84`），
  `pcall` 链接长度计算用 `{length, !length}` 得 2/4 字节（`ct_iu_bju.v:677-681`），
  对 64B bundle 完全不适用 → 必须扩宽并改为 bundle 字节长度。

### 6.2 分支预测与目标计算接口

- BTB：4-way，tag 10-bit、target **[19:0]**（低 20 bit）、pred 2-bit
  （`ct_ifu_btb.v:92-105,365-366`）；L0 BTB 16 entries，target 20-bit +
  tag 15-bit（`ct_ifu_l0_btb.v:139-180`）；BTB 索引/标签由 `addrgen` 用
  分支 instr PC 产生（`ct_ifu_addrgen.v:62-89,177-178`）。20-bit target 对
  NWISA ±2GB 分支/64-bit 间接目标需要扩宽或重新定义预测接口。
- BHT：1024 pred index / 128 sel index（`ct_ifu_bht.v:131-135,548-557`），
  每 halfword 的 RV 分支位置参与预测；NWISA 固定 bundle 末尾最多 1 个
  guard 分支，预测粒度可变为“每 bundle 1 个 guard 预测 + BTB 目标”，
  需重做 IFU `pcfifo` 的 `bht_pred/chk_idx` 语义（
  `ct_ifu_pcfifo_if.v:42-61`、`ct_iu_bju_pcfifo_entry.v:75-86`）。
- RAS：12 项，支持 pcall/preturn push/pop（`ct_ifu_ras.v:69-104,139-151`；
  IFU 侧 push pc 来自 `ibdp_ras_push_pc`，`ct_ifu_ras.v:29,65`）。NWISA
  `call` 写 r31、`ret`=jmp r31（`nwisa.md:767-773`）；硬件无专用 link
  寄存器，但 `call/ret` 可映射 RAS push/pop，`call` 的返回地址必须
  由 bundle 起始 PC+长度给出（现有 IFU 用 `inc_pc` 近似 2/4B，见
  `ct_ifu_pcgen.v:467-473,595`；需按 bundle 长度生成）。
- 分支条件：NWISA 分支条件 = guard 谓词 `(pq)`，不是 GPR 比较/flags，
  且 `jmp/call` guard 假时不发生控制流、不写链接寄存器（`nwisa.md:765-766`）。
  C910 BJU 目前以 GPR 比较/cond 码解析（BJU 端口
  `ct_iu_bju.v:104-140`、`CT_KIND` 枚举 `uisa_spec.py:199-203`）；
  新分支类型需要 BJU/µop 侧可读谓词（见 §8）。
- 分支偏移基准：NWISA 直接目标偏移为 32-bit signed 字节偏移，基准=bundle
  start PC（`nwisa.md:774-777`；`encoding-v1-design.md:217-222`）。现有 BJU：
  `idu_iu_rf_pipe2_offset` 仅 21-bit，分支按 halfword 对齐加到 PC[39:1]
  （`ct_iu_bju.v:112,673-675`），JALR 12-bit（`:698-705`）。→ BJU 的 offset
  宽度与对齐/字节单位必须泛化；PC 基准若是 bundle start，则需在 µop/BIQ
  载荷中携带 bundle PC（或保证所有 µop PC 字段为 bundle PC）。

### 6.3 异常/中断元数据路径

- 现有异常信息流：
  IFU/MMU → `ID_EXPT_VLD/EXPT_VEC/HIGH_HW_EXPT`（`ct_ifu_ibdp.v:2788-2795`）
  → ID illegal/expt 合并 `IR_EXPT[125:120]`、`IR_ILLEGAL`（`ct_idu_id_dp.v:1177-1310`）
  → IR 重译码以 `x_illegal` 门控（`ct_idu_ir_decd.v:185-212`）
  → IS 载荷 `IS_EXPT` → 各 pipe 送 `cpu` 侧 `iu_rtu_pipe*_expt_vec/vld`、
  `lsu_rtu_wb_pipe*_expt_*` → `ct_rtu_rob_expt.v` 汇总/去重后经
  `ct_rtu_retire.v` 输出 `rtu_cp0_expt_vld/mtval`（`:500-502`），
  同时 `rtu_ifu_xx_expt_vec/vld` 冲刷 IFU（`ct_rtu_top.v` 端口 / `ct_ifu_top.v:210-211`）。
- NWISA 需要新增：
  - **bundle PC + fault slot index**（program-order 序号，从 0 起；literal 不算、
    D 双半各一、sentinel 不算；`nwisa.md:665-692`）作为异常报告；
  - 每 bundle `exception_class` 唯一权威在 `macro.exception_class`
    （illegal 由格式级 DLC 判定，`nwisa.md:705-717`；
    `uop-spec.md:135-137`）；
  - `isa_meta_ref[7:0]` 旁表承载 bundle 原始字节/故障槽/`mtval` 细节
    （`nwisa.md:326,923-924` Q16/Q17；`uop-spec.md:46`）；
  - 中断只能在 bundle 边界采样（`nwisa.md:675-676`）；fault 返回点=重执行
    bundle 入口，syscall/ebreak 返回点=下一 bundle 入口（`nwisa.md:679-704`）；
  - 前端必须把“最早 program-order 故障”所需序号和同 bundle 多故障信息
    保留给后端/提交逻辑。

---

## 7. 插件边界与 ISA 模式现状

### 7.1 当前“插件边界”究竟在哪里

`README.md:13-18` 声明插件边界 = **ID（译码）与 IR（重命名准备）之间**、
默认**生成时选择** ISA。现实现：

- Pass 1 shadow：`ct_idu_uop_rv64`（纯组合 post-split adapter）+ 
  `ct_idu_uop_pack`（grouping FSM + macro_t）+ `ct_idu_uop_mon`
  （结构断言），在 ID→IR 的 4×178-bit legacy IR 字旁并行产生 4×
  `luop[161:0] + macro_t[46:0]`（`core/rtl/ADAPTER-PORTS.md:1-60`；
  `doc/arch/pass1-integration-design.md:1-60`；`core/rtl/INTEGRATION-MAP.md:1-140`）。
- 适配器输入是 **post-split slot 视图**：`slot_opcode[31:0]`,
  `slot_length`, `slot_inst_type[9:0]`, `slot_split`, `slot_role[3:0]`,
  `cp0_idu_fs/frm/vill/cskyee`（`ADAPTER-PORTS.md:10-60`）；输出
  `luop[161:0]` + `cf_kind/exc_class/exc_vld/privileged/serial_*/inst_len[4:0]`。
- Packer 读 legacy IR 字段做 `macro_t` 镜像：`IR_PC[167:153]`、`IR_LENGTH`、
  split/grouping，生成 `pc_off/inst_len/exception_class/control_flow_kind/
  commit_kind/serial/privileged`（`INTEGRATION-MAP.md:105-118`；
  `pass1-integration-design.md:40-58`）。
- 边界寄存器：`ir_inst0..3_data[177:0]` 在 `ct_idu_ir_dp.v:1323-1341`，valid
  在 `ct_idu_ir_ctrl.v:899-925`；ID→IR 有效/停/冲刷信号清单见
  `INTEGRATION-MAP.md:46-85`。
- Pass 2a/2b/2c 已把 RF 重译码输出面切到 canonical 载荷（P2X 57-bit /
  P2BX 84-bit / LSIQ 载荷；`doc/arch/pass2-plan.md:10-52`；
  `core/rtl/INTEGRATION2-CONTRACT.md`、`INTEGRATION3-CONTRACT.md:1-60`、
  `INTEGRATION4-CONTRACT.md:1-98`），但 **IFU/ID 前端仍是 RV64 legacy**。

### 7.2 C910 是否有 ISA-mode 概念？——没有，纯 RV64 硬连线

证据：
- IFU 分支预译码直接匹配 RISC-V opcode（`ct_ifu_precode.v:131-139`）。
- IP 级 `ipdecode` 只识别 RISC-V/JAL/RVC/fence/csr/vsetvli
  （`ct_ifu_ipdecode.v:97-160`、`ct_ifu_ipdp.v:2140-2200`）。
- ID 长度判定固定为 16/32-bit：`decd_length = (x_inst[1:0]==2'b11)`
  （`ct_idu_id_decd.v:400-401`）。
- ID 解码/系统指令识别按 RISC-V opcode：CSR/fence/ecall/AMO 匹配
  （`ct_idu_id_decd_special.v`、`ct_idu_id_decd_special.v:188-223`；
  `ct_idu_id_fence.v:375-429`）。
- x0 与 RAT：33 项 RAT（x0 硬连 + x1..x31 + reg32 split 临时），
  无谓词/条件码寄存器域（`doc/arch/recon/idu-inventory.md:68-72`）。
- 只有 `cp0_idu_*`（fs/frm/vill/cskyee 等扩展配置），没有 `ISA_MODE`
  控制信号；`README.md:18` 明确第一阶段是**生成时选择** ISA，不支付多套
  译码器面积/时序。

### 7.3 NWISA 插件需要产出什么 / 边界放在哪

按 `README.md:22-38` 的 ISAPlugin 职责，NWISA 需要替换的不止 ID 译码：

- **FetchPolicy/Predecoder**：bundle 长度/对齐/跨 cache line 重组、
  32-bit syllable 流、无 RVC 长度链；IFU 预译码与 branch 识别（不能靠
  RV opcode 匹配）。
- **Decoder**：bundle bytes → logical µop 序列 + macro_t（含 bundle PC、
  length、fault slot、exception、isa_meta、group_seq/first/last）。
- **RegisterModel**：64 GPR（r0=0、r1..r63、r31 link）、32 PRED（p0=1）、
  TEMP_INT(@n 0..15) 映射；现状 C910 只有 32-int/33-RAT/96-PRF、
  32 FP/64 PFP；无 PRED PRF。
- **BranchSemantics/ExceptionModel/MemoryModel**：guard 谓词分支、
  32-bit byte offset 基准 bundle PC、call/ret r31、bundle 边界异常返回点、
  `.aq/.rl/.so/.be`、AMO/LR/SC 语义。
- **ArchitecturalCommit**：bundle 原子提交（`commit_kind=GROUP/ATOMIC`）/
  fault slot / trap 返回点二分 / 中断边界。
- 边界若严格保持在 ID/IR，则 **IFU→ID（3×73-bit）必须改造成 bundle 级新接口**
  （或旁路出新的 NWISA frontend 数据流）；现有 73-bit 字无法容纳 bundle 元数据
  与 13 µop。因此“插件边界 ID/IR”是后端共享边界，**不是**“IFU 不用改”。

---

## 8. NWISA→µISA 映射面与 gap list

### 8.1 现有 µISA 字段面

- `logical_uop_t` 162 bit：op_class[4:0], function_id[7:0], ext_func[15:0],
  src0/1/2（各 class4+idx6+vld1=11），dst（11），pred_src/pred_dst（各 11），
  operand_size[3:0], result_mode[3:0], imm[31:0], imm_kind[1:0], pc_src,
  macro_ref[3:0], group_seq[5:0], first, last, attributes[11:0]
  （`core/generator/uisa_spec.py:247-263`）。
- `macro_t` 47 bit：pc_off[14:0], inst_len[4:0], exception_class[5:0],
  exception_valid, serial_before/after, privileged, assist, restartable,
  commit_kind[2:0], control_flow_kind[3:0], isa_meta_ref[7:0]
  （`uisa_spec.py:266-279`）。
- 枚举：REG_CLASS 已含 INT/FP/VEC/TEMP_INT/TEMP_FP/TEMP_VEC/FLAGS/PRED/EREG
  （`uisa_spec.py:51-62`）；OP_CLASS 含 PRED_OP(17, reserved NWISA)、
  SEL_CMOV、CMP_TEST、ATOMIC(reserved)（`:69-90`）；FN 表 `:99-162`；
  attributes 位分配 `:172-194`；commit_kind `:204-207`。
- 映射目标（`doc/arch/nwisa.md:274-308`）：ADD/SUB/AND/XOR/CMP/Shift/谓词
  逻辑 1 µop；MUL/Load/Branch/FMA 1；Store 1 逻辑（可拆地址+数据）；
  AMO 2（C910 既有裂化）；三源/地址更新 1–2；谓词化 ALU 1（旧目标准第三源）；
  非对齐动态拆分。

### 8.2 逐类评估（1:1 vs 需新增）

| NWISA 操作类（`nwisa.md:844-905`） | 现有 µISA 载体 | 缺口/结论 |
|---|---|---|
| add/sub/and/or/xor/mov/neg 伪 | INT_ALU ADD/SUB/AND/OR/XOR/MOV（`uisa_spec.py:100-113`） | 1:1；`not` 无独立 FN（可 XOR all-ones 或新增 FN/NOT）；`.w` 用 operand_size B32+result_mode W32 |
| sll/srl/sra | INT_SHIFT LSL/LSR/ASR（`:115`） | 1:1；移位量语义低 6/5 bit 由执行侧复刻；立即数/寄存器同源 |
| mul/mulh/mulhu/mulhsu | INT_MUL MUL/MULH/MULHU/MULHSU（`:120-121`） | 1:1；`.w` 高位积不可用（spec .d only） |
| div/divu/rem/remu | INT_DIV DIV/DIVU/REM/REMU + W 变体（`:123-124`） | 1:1（`.w` 零/溢出规则需确认 W32 语义匹配） |
| add.c/adc/sub.c/sbc（显式 carry 链） | 无对应 FN；pred_src/pred_dst 类 PRED 可承载 cin/cout 索引，但只有 1 个 pred_src 与 1 个 pred_dst，且 adc 是 3 GPR+2 谓词（三源+双写） | **缺口**：新增 4 个 function_id（INT_ALU）、三源读+谓词读写编码规则、gurad/cin 判别位、cout 写单谓词/pair 一致性；Q16（`nwisa.md:923`） |
| cmp.<cond>.<sz> 写谓词对 | CMP_TEST 类存在（reserved till NWISA），COND 仅 EQ/NE/LT/GE/LTU/GEU（`uisa_spec.py:165-170`）；pred_dst 只有一个谓词索引 | **缺口**：新增 10 cond（含 LE/GT/LEU/GTU）编码；pred_dst 约定为偶数对基址+“pair write atomic”语义；`.w` 截宽比较规则；ROB/commit 对写原子（Q16） |
| pand/por/pxor/pnot/pmov | OP_CLASS PRED_OP=17 保留；无 FN | **缺口**：新增 5 个 function_id；3 谓词源/1 谓词目标利用 src0/1/2+class=PRED 与 dst/pred_dst 承载，但字段语义需冻结 |
| sel.d rd,pq,ra,rb | SEL_CMOV/CSEL 已有（`uisa_spec.py:127`） | 1 µop 可映射（pred_src=pq，src0/src1=ra/rb，dst=rd）；需 pred_src 作为 select 控制（非 guard）的判别位；真假源顺序约定（Q16） |
| 谓词化 ALU（白名单） | 无 predicated 写回语义载体；ATTR_BITS 无 PREDICATED 位（`uisa_spec.py:183-194`） | **缺口**：单 µop + 旧目标临时第三源 + 假写旧值（merge-preserve）；需 attributes 位/function 子族 + result_mode merge 语义；commit/trace 假守卫过滤（`nwisa.md:291-302,584-588`；Q16） |
| 普通 ld/st/ldx/stx（.w/.d/b/h） | LOAD/LD、STORE_ADDR/ST、STORE_DATA（`uisa_spec.py:130-139`） | 1 逻辑→可拆地址+数据；尺寸在 operand_size，符号扩展在 result_mode；索引形已有 INDEXED attribute（[10]）但语义是 T-Head custom-0（需确认 NWISA ldx/stx 复用）；`.be` 无属性位；`.aq/.rl/.so` 中 AQ/RL 已有 attributes[4/5]（`:183-187`），SO 无位 |
| LR/SC/AMO 全族 | LD_EXCL/ST_EXCL/LD_AMO/ST_AMO 已有（`uisa_spec.py:132-139`）；ATOMIC 类 reserved；INT_ALU SWAP/MAX/MIN 等 ALU 函数存在 | AMO 可走两半/裂化映射（`INTEGRATION4-CONTRACT.md:85-98`）；**缺口**：9 AMO（swap/add/and/or/xor/min/max/minu/maxu）function_id 约定、LD_AMO/ST_AMO aq/rl 载荷、`.w` 旧值符号扩展、对齐异常分类；`.be/.so` 不适用原子（DLC-16） |
| jmp/call/jmp ra/ret | BRANCH JMP/CALL/RET/JMPR/CALLR/BRCC（`:141-142`）；pred_src 可载 guard 谓词 | **缺口**：分支条件为谓词而非 BRCC cond；BJU 需谓词源；call 写 r31、ret=jmp r31 隐式目标需显式化或 pc_src/attributes 约定；直接偏移 32-bit 字节基址 bundle start（BJU 现有 21-bit halfword）；`control_flow_kind` 已有 JMP/CALL/RET/INDIRECT_BR |
| fence/ifence | BARRIER FENCE/FENCE_I（`:143-148`）；现有 pipe4 bar | 语义接合：NWISA fence=RVWMO fence rw,rw；ifence 同 fence.i；需确认 ordering attribute/mapper 对 `.so` 强序的扩展 |
| syscall/ebreak | SYSTEM ECALL/EBREAK（`:149-151`） | 1:1；返回点下一 bundle；syscall ABI（r8/r1-r6/r1）由软件约定（`nwisa.md:340-346`） |
| nop | 无 NOP FN；可用零操作/ADD r0,r0,r0；spec 称 nop 是真实分配 opcode 且占 program order/fault slot（`nwisa.md:410-413,903-905`） | **需冻结**：nop 映射成 1 个无副作用 µop（保留 slot 语义）还是零 µop（若零 µop 则 fault slot/program order 需旁表补偿）；Q16 未列 |
| @n 局部引用 | TEMP_INT/TEMP_FP 类（`uisa_spec.py:55-59`；`nwisa.md:134-146,719-729`） | 1:1：`@n` ↔ TEMP_INT idx n；write-once、bundle 作用域；必需按 bundle 分配/回收 temp 物理窗口（现 C910 仅 1 个 reg32 split temp） |
| literal 64-bit / 大常量 | imm[31:0] 内联 + imm_kind INLINE/POOL（`uisa_spec.py:216-236`）；POOL 仅 >32bit 逃逸 | **缺口**：NWISA literal 可到 64-bit；Q16 需 IMM_W=64 配置或 POOL 旁表（`nwisa.md:306-308`；`uop-spec.md:114-123`） |

### 8.3 µISA/后端结构 gap（decoder 交付必须对齐）

1. **谓词寄存器架构缺失**：uisa_spec 定义了 REG_CLASS PRED，但 C910 无谓词
   RAT/PRF/分配/唤醒/恢复；32 个 1-bit 谓词 + cmp 对写 + p0 恒真 + 谓词逻辑
   操作 + guard 写回 merge 都需要新的物理寄存器域/rename 路径（参考
   `doc/arch/README.md:149` 的“Flags backend 独立 RAT/PRF”路线）。
2. **64 GPR**：NWISA 64 架构 GPR（r0 硬零、r1..r63）vs C910 RAT 33 项、
   PRF 96 项（`idu-inventory.md:68-72`）；6-bit 寄存器索引总线在 IR 字段中
   已存在（`IR_SRC0_REG[38:33]` 6 bit，`ct_idu_id_dp.v:490`），但 RAT/PRF 需扩容
   到 64+ 及 temp 窗口（`nwisa.md:733-738`）。
3. **pred_src/pred_dst 语义多义**：同一个字段要表达 guard 谓词、sel 的 pq、
   adc 的 cin、cmp 的 pair 写目标、谓词逻辑源/目标；需要 attributes 的
   判别位或 function_id 子族（Q16）。
4. **属性位不足**：ATTR_BITS 已用 [3:0] cond、[4] AQ/CACHE_SHARE、[5]
   RL/CACHE_FLUSH、[6] OFF_ZEXT、[7] UNSUPPORTED、[8] CACHE_MMU、[9] CSR_IMM、
   [10] INDEXED、[11] COMP_SP；无 `PREDICATED`、`BE`、`SO`、`BUNDLE_ATOMIC`、
   `FALSE_GUARD_FILTER` 等位（`uisa_spec.py:172-194`）。
5. **`macro_t.inst_len`/pc_off/宽度**：inst_len 5 bit 不足 64B（`uop-spec.md:37`；
   `nwisa.md:303-305`）；`pc_off` 15 bit 仅 legacy 镜像，需全宽 PC 旁路
   （`uop-spec.md:36`、`:177-183`）。
6. **exception/fault slot/isa_meta**：现有 `exception_class/valid` 与
   `isa_meta_ref[7:0]` 字段可承载，但无 bundle PC/fault slot 的字段级契约
   （`nwisa.md:924` Q17），且 isa_meta 表/提交路径尚未实现（
   `pass1-integration-design.md:42` 中 `isa_meta_ref=0`）。
7. **Assist/大 macro 阈值**：`README.md:98` “普通 Macro 最大展开 8 或 16 µops；
   超长进 Assist Engine”。一个 13-op bundle 若含 store/AMO 裂化可超过 16
   logical µop（13×2 或 13×3–5），与“bundle=一个 macro_t”冲突或需 Assist
   （见 §9/§14 开放问题）。

---

## 9. Bundle-原子提交对前端的约束（Pass 4 前置义务）

虽 Pass 4 才实现 Macro ROB/µop ROB（`README.md:141-142`），decoder/frontend
现在就必须输出可支持语义的元数据：

1. **bundle = 一个架构提交单元**：`macro_t first/last/group_seq` 必须覆盖
   整个 bundle 的所有 logical µop（含 store/AMO 裂化 piece、跨拍 continuation）；
   `commit_kind` 用 `GROUP/ATOMIC`（`uisa_spec.py:204-207`；`README.md:88`）
   或待 Pass 4 冻结的新映射；bundle 内任一 op fault → 整个 bundle 不提交
   （`nwisa.md:663-665`）。
2. **program order 保真**：bundle 内 op 顺序 = slot-word 序（O→D H0→H1；
   `encoding-v1-design.md:159-176`）；front-end 发射顺序必须与 fault slot/
   `@n` 定义-使用/同 group 依赖判定一致；不得按执行单元/槽位重排。
3. **fault slot 编号**：program-order 序号 0..12；literal/sentinel 不计数；
   D real halves 各一；frontend 必须为每个 µop 标注（或能在 isa_meta 中重建）
   bundle 内 op 序号；多故障“program order 最前者”需要后端按序号裁决
   （`nwisa.md:679-692`）。
4. **`@n` 作用域**：temp 在 bundle 开始可用、`.end` 死亡、write-once、
   跨 `;;` 可读不可重写；异常恢复不保存 `@n`；frontend 需要确保同一 bundle
   的 temp 分配互不冲突且跨拍不提前释放（`nwisa.md:134-146,719-729`）。
5. **分块鲁棒性**：窄实现/4-wide 分块发射时，`macro_t` 复制 + continuation
   聚合必须在 flush/kill 时原子清除；不允许某拍先提交一部分 op；
   `README.md:91-99` 的 Macro ROB 正是承载该语义的目标结构。
6. **ILLEGAL/空 bundle**：格式级 ILLEGAL（DLC-01..23）由 decoder 检出并作为
   `macro.exception_class=ILLEGAL` 报告（无 µop 或 1 个零操作 ILLEGAL µop，
   `uop-spec.md:125-137`；`nwisa.md:705-717`）；全 sentinel（DLC-22）、
   多 CF/不在末 group（DLC-21）、写 p0/奇 pred 对（DLC-07..09）等都必须在
   decoder 的合法性检查表内。
7. **turn/return point/trap**：syscall/ebreak 返回点 = 下一 bundle 入口（分支
   生效时为分支目标）；fault 返回点 = bundle 入口；每 bundle ≤1 trap
   （DLC-21）；trap+CF 同 bundle 合法（`nwisa.md:679-704`）。
8. **中断只可在 bundle 边界采样**（`nwisa.md:675-676`）：frontend 不得在部分
   bundle 已取/已译码时产生可提交中断点；Pass 4 需能等待整 bundle 到齐。

---

## 10. 复杂指令 / Assist Engine 检查

- NWISA v1 操作集本身刻意简单（`nwisa.md:274-310`），但 C910 执行载体仍有：
  - AMO/LR/SC：现有 long splitter 可产 1–5 pieces（`idu-inventory.md:74-89`；
    `INTEGRATION4-CONTRACT.md:85-98`）；NWISA 映射目标 2 halves（§6），
    需 ATOMIC/functional 约定，但不需要新的执行单元（LSU 已有原子/独占机制）。
  - 非对齐访存：架构允许、微架构动态拆分，复用 secd（`nwisa.md:540-553,
    791-794`）；**一个 fault slot / bundle 原子提交**要求拆分两半的门控写回
    与缓冲（后端 store 提交写内存天然满足，`nwisa.md:544-553`）。
  - fence/ifence：现有 BARRIER/FENCE/FENCE_I 可映射；`.so` 强序/`.be` 字节序
    无现成 C910 µop 语义（Q16 属性编码 + Pass6 LSU 通用化，
    `README.md:149`；`nwisa.md:558-560`）。
  - 64-bit literal：imm 32 bit / POOL（`uop-spec.md:114-123`）——不是执行单元
    复杂指令，而是译码/操作数通道缺口。
  - `sel`/谓词化 ALU/carry 链：无 C910 原生谓词执行单元（UISA 已把 predication
    列为属性/功能问题）；没有“无法映射到 µop”的 op，但有“后端缺物理 PRF/
    merge 语义”的 gap。
  - max 13 op + 裂化：超过 README 所述普通 macro 8/16 µop 上限的风险真实
    存在（例如 13 op 全为 store 需 26 logical µop；全 AMO 更甚）。若“一
    bundle 一 macro_t”坚持，则要么提高普通 macro 上限/允许多拍，要么把
    Assist 阈值与 bundle 对齐；立项需裁决（§14 Q1）。

---

## 11. 验证策略输入（可复用 harness）

1. **Lane A 三方差分（ID 译码硬门）**：
   - `core/tb/stimulus_gen.py` → `tb_lanea.v` → `rtl_out.jsonl`；
     `core/generator/golden_rv64.py` → `golden_out.jsonl`；
     `core/tb/compare_lanea.py` 纯 Python 比对（
     `doc/arch/pass1-harness-design.md:14-70`）。
   - 方法论：独立 golden 为权威；legacy pipe decoder 为等价参考；X-aware
     4-state 比对；白名单三类（表示差异/adapter bug/legacy bug/lossy）；
     非法路径 golden 权威（`doc/arch/pass1-harness-design.md:30-50`；
     `doc/arch/uop-spec.md:185-211`）。
2. **Pass 2b/2c 穷举+变异矩阵**：
   `core/tb/run_p2b_exhaustive.sh`、`run_p2bmutation.sh`、
   `run_p2c_exhaustive.sh`、`run_p2c_mutation.sh`、`tb_p2b_*.v`、
   `tb_p2c_*.v`、`p2b_checks.vh`、`p2bmutation.v` 等；结构断言 + 全域枚举 +
   mutation（活位翻转必报错、死位翻转不报错）+ per-form 覆盖计数
   （`doc/arch/pass2-plan.md:73-84`；`INTEGRATION3-CONTRACT.md:78-112`；
   `INTEGRATION4-CONTRACT.md`）。
3. **NWISA 独立 golden/语料**：
   - `core/nwisa/dec/decoder.py`（从 `nwisa_spec`/`opmodel` 派生的参考解码器，
     强制 DLC-01..23）；`core/nwisa/dec/golden_decode_tables.json/.py`
     （256 opcode 表、A6 表、16 format 表、capacity、sentinels、DLC）；
   - `core/nwisa/tests/feature/cases/` 45 正向+6 负向；`v2corpus/` 约束随机
     200 程序；`core/nwisa/tests/run_v2.py` 覆盖矩阵+期望冻结+regen 字节比对
     （`core/nwisa/tests/TC2-REPORT.md:1-60`）；
   - `core/nwisa/tb/compare_trace.py` 架构 trace 比对骨架；
   - `doc/arch/nwisa/toolchain-design.md:501-513,600-638` 已明确规划两条验证
     通道：**(i) NWISA 解码器 RTL 输出 vs 独立 golden 解码模型
     (`decode(bundle_bytes) -> [op fields]`)；(ii) µISA 映射 vs golden 映射
     表**，沿用 Lane A 字段级差分 + 不变量/异常分类断言。
4. **系统回归与构建矩阵**：
   - `ci/baseline/run_baseline.sh`（hello_world/ISA_IMAC 基线）、
     `ci/floor/run_floor.sh`（7 个 floor 用例，`ci/floor/FLOOR.md`）；
   - `core/rtl` shadow/parallel/switch 构建矩阵与 default 净表不变原则
     （`doc/arch/README.md:130-149`、`pass2-plan.md:48-52`）；
   - Verilator lint/DCE 注意：零消费 shadow 链需 monitor/debug 端口导出
     （`doc/arch/uop-spec.md:206-208`）。

**对 decoder 立项的直接复用建议**：
- 以 `golden_decode_tables.json` + `decoder.py` 作为唯一 golden（不手写期望），
  RTL 侧表由同一 JSON 生成（延续 `uisa_spec.py` D1 生成器纪律，
  `uop-spec.md:10-15`）；
- 建立 **DLC 负向穷举表**（23 条规则 × 格式/字段/边界组合）；
- 复用 Lane A JSONL + 白名单 + 4-state 框架做 decoder RTL vs golden 字段级比对；
- 复用 p2b/p2c 的“穷举+mutation+coverage counter”模板做 A6/AUX/D/LIT 域；
- 用 `compare_trace.py` + NWISA 模拟器（`core/nwisa/sim/`）做端到端架构 trace
  门（bundle PC/fault slot/trap 返回点/@n 不保存）；
- 新增 bundle 跨行/重定向/backpressure/partial-bundle flush 的定向与随机测试。

---

## 12. 集成点推荐矩阵（2–3 备选方案，含诚实成本/风险）

> 下列方案均为“把 NWISA frontend 接到共享后端”的高层架构，不涉及 RTL
> 细节实现承诺。共同前提：插件边界仍是 ID/IR（Rename 前），生成时选择 ISA
> （`README.md:13-18`），后端 4-wide 当前不变；NWISA 语义/编码按 v0.4.3/v1.0
> 冻结。

| 维度 | 方案 A：IFU 内插件化（复用 C910 取指/预测/缓存，bundle 分块发射） | 方案 B：并行 NWISA mini-frontend（绕过 RV64 IFU/ID 前沿，共享后端） | 方案 C：宽发射 NWISA 前端（1 bundle/拍，13-wide 后端） |
|---|---|---|---|
| 集成点 | 复用 `icache_if`/`pcgen`/BTB/BHT/RAS/pcfifo 骨架；在 ifdp→ipdp 的 128b 取指流旁新增 bundle framer/header 解析与 32-bit syllable 缓冲；替换/旁路 RVC predecode 与 ibuf；decoder 置于 IFU 后（新 bundle 接口）+ ID 插件（ID→IR 4 槽分块） | 新建 NWISA fetch/bundle 缓冲 + decoder + packer 子系统，向 icache/MMU 申请取指端口（或共享 icache 读口），在 ID→IR 边界与 legacy 路径并列/切换；RV64 IFU 保持原样作兼容模式 | 在线方案 A/B 基础上把 ID→IR、rename、IS dispatch、IQ create、ROB create 扩到 ≥13 槽；decoder 一拍吐完 bundle 全部 µop |
| 对现有 RTL 改动面 | 中–大：改 vendor IFU 多模块（ibuf 深度语义、predecode 旁路、ipdecode/ibdp、pcfifo/BJU length/offset）；加新 decoder/packer；不改 RF/IQ/ROB 宽度 | 中–大：新增独立前端子系统 + icache/MMU 取指口仲裁/一致性/flush 接线 + 新 decoder/packer；IFU 查表/预测需接重定向与异常；旧 IFU 不动，隔离好 | 很大：全后端 4→13 宽度重构（RAT/PRF 端口、checkpoint、IS 每队列 create、ROB、RTU 3→13、IQ entry/issue）；几乎等于重做发射/退休 |
| 复用资产 | 高：icache/MMU/PTW/预取/错误校正/重定向/pcfifo/BTB/BHT/RAS（需改语义但框架在）；ID/IR/IS/RTU 后端 100% 复用 | 中–高：icache/MMU/pcfifo 需新建或复用；后端 100% 复用；可保留 RV64 前端不动 | 低：后端全部改；仅 decoder 概念复用 |
| 发射粒度/性能天花板 | 4 logical µop/拍（受 ID→IR 4 槽限制）；13-op bundle 至少 4 拍发射，平均 IPC 取决于 bundle 大小；对科学对照实验足够、可验证 | 同左（后端仍 4-wide）；但取指/bundle 缓冲独立，可预取整 bundle、避免 RVC 路径互相阻塞；可独立调前端带宽 | 13 µop/拍峰值，需 13-wide 发射/端口；理论上限最高，但面积/功耗/时序风险极高 |
| 相对风险 | (a) 改 vendor IFU 与 RVC/向量逻辑互相纠缠，易回归；(b) IBUF 32×16b 容量/语义不足，扩缓冲影响时序；(c) 预测/BTB target 20-bit、BJU offset 21-bit/length 1-bit 需改造；(d) 与 Pass 2/3/4 进度强耦合 | (a) 共享 icache/MMU 口仲裁与 flushed/ifence 一致性复杂；(b) 两套前端并存期间面积成本（README 说不为第一版支付多套译码器面积，但生成时选择可只编译一套）；(c) 重定向/异常/pcfifo 需重新对齐；(d) 需新验证设施覆盖 fetch/MMU 接口 | (a) 后端全宽度重做工作量/验证爆炸；(b) 与“先 RV64 跑通（`nwisa.md:474-476`）”序贯不一致；(c) 13 端口时序/面积不现实（尤其 PRF/RAT/queue） |
| 何时选择 | **近期（NWISA decoder RTL 立项首选/推荐）**：验证语义/µop 映射与软件栈，用最小后端改动拿到真实执行；可先做 shadow/co-sim，不阻塞 RV64 | **中长期终态（若 NWISA 成为主架构）**：先立项设计/契约，等 RVC 路径退役或需要独立 ISA mode 时落地；当前可先按方案 A 冻结接口使 B 可替换 | 仅当科学目标要求验证“宽发射显式并行收益”且后端已具备 Macro/µop ROB 与多端口能力；不纳入首个 decoder RTL 交付 |

**推荐路径**：以 **方案 A** 作为立项主线（冻结 NWISA frontend↔ID/IR 契约与
bundle 接口），同时把接口设计成 **方案 B 可替换**（decoder/packer 不依赖
RVC ibuf 细节、以 bundle frame IR 为输入）；方案 C 仅作为 benchmark 阶段的
后续实验可选项，不作为合同义务。

---

## 13. Decoder 项目 lane 结构提案

建议 5 个写域不相交 lane（可并行，按门串行），第一交付物均为契约/设计文档，
而非直接 RTL；每个 lane 的验证门沿用现有 shadow/差分纪律。

| lane | scope | 主要产出 | 验收门 / 依赖 |
|---|---|---|---|
| **D0 契约与语义仲裁** | 冻结 NWISA frontend 接口：bundle frame（bytes→header/slots/literal/aux/D）、bundle PC/length/fault slot/isa_meta、`macro_t` 粒度（bundle=1 macro?）/commit_kind、chunked µop packet 格式、pred/carry/sel/cmp/AMO/store 映射约定、`ISA_MODE`/生成时选择、与 Pass 3/4 的接口边界 | `doc/arch/nwisa/decoder-contract.md`（或 `doc/arch/` 下契约）、字段/枚举 diff 表（对 `uisa_spec.py`/`golden_decode_tables.json`） | oracle/user 评审 APPROVE；D1/D2 依赖此契约；不写 RTL |
| **D1 黄金表与验证语料工具** | 固化 golden 来源：从 `golden_decode_tables.json`/`decoder.py` 生成 RTL 表 include；扩展 NWISA DLC/格式/边界/负向语料；建立 decoder 字段级比对脚本骨架（复用 Lane A JSONL/白名单/4-state） | 生成器（`core/generator/nwisa_dec_tables.py` 或扩展 `gen_decode_tables.py`）、`core/tb` decoder harness、DLC 负向矩阵、`feature`/`v2corpus` 复用清单 | `golden_decode_tables.json --check` 通过；RTL 表与 golden 同源 diff=0；负向语料覆盖 DLC-01..23；可与 D2 并行 |
| **D2 取指/预译码与 bundle 组装** | NWISA fetch policy：32-bit syllable 对齐、header fmt→bundle 长度、跨 128b line/跨拍 bundle assembly buffer、IBUF 新语义/容量、重定向/目标 32-bit 对齐检查、预测接口重定义（bundle 级 BTB/BHT/RAS/pcfifo）、flush/backpressure | IFU 改造设计+实现（方案 A）或独立 fetch subsystem 设计（方案 B）；bundle frame IR 定义；定向/随机跨行/跨页/对齐异常验证 | 跨 2–4 cache line bundle 无丢字/错序；重定向/异常冲刷无孤儿；与 legacy RV64 路径构建隔离/默认净表不变；依赖 D0 |
| **D3 解码核心** | Header/目录/slot/aux A6/D/literal/sentinel 字段提取 + DLC-01..23 合法性检查；输出 canonical op 字段（bundle IR）；X byte_aligned 前缀和/byte mux；D 双半/sentinel/grp_mask；literal 64-bit/canonical；纯组合/流水化边界 | RTL decoder（表驱动生成）+ golden 差分测试 + 全局/随机/非法 fuzz + 时序/面积评估报告（是否需流水化/µop cache） | RTL vs `decoder.py` 字段级零 mismatch（含 64-bit 非规范 DLC-05）；DLC 负向精确 rule_id；lint 零 warning；依赖 D0/D1 |
| **D4 µISA 映射/打包与集成验证** | NWISA op → `logical_uop_t` 映射表（含新增 function_id/attributes/result_mode/imm64/pool、@n→TEMP、pred pair/carry/sel/guard、AMO/LR/SC/store 裂化、fault slot/isa_meta、macro_t 组装、4-slot 分块打包与跨拍 continuation）；ID/IR 插件集成（shadow→parallel→switch）；端到端 trace 验证 | 映射表/生成器、packer/decoder 集成、`core/rtl`/vendor ifdef 接线、shadow monitor、Lane A 式差分 + NWISA 模拟器 trace 比对 + 性能/覆盖报告 | 映射 golden vs RTL 字段级零 mismatch；macro/分块/flush 不变式零违例；`ci/baseline` + `ci/floor` 不回归；trace vs NWISA golden sim 全 PASS；依赖 D0/D2/D3 |
| **D5（后置，可独立）系统/异常与提交语义** | bundle 原子提交模型、fault slot 传递、trap/返回点、中断边界、isa_meta/CP0 字段、Pass 4 Macro/µop ROB 对接、Assist 阈值 | 与 Pass 4/系统侧联合设计；异常/trap/中断测试；性能用例 | 依赖 D0/D4，且 Pass 4 进度；不在首个 decoder RTL 里程碑硬阻塞（但接口字段需 D0 先留） |

---

## 14. 关键开放问题（需 oracle/user 裁决）

1. **macro 粒度**：一个 NWISA bundle 是否严格 = 一个 `macro_t`？若 bundle
   的 13 op 经 store/AMO 裂化超过普通 macro 8/16 µop 阈值（`README.md:98`），
   是提高普通 macro 上限、允许 bundle 分片（多 macro + bundle commit group）、
   还是走 Assist Engine？需在 D0 前冻结，否则 `commit_kind/组号/isa_meta`
   接口无法定稿。
2. **发射粒度策略**：接受 4-wide 分块（每拍 ≤4µop，13-op bundle 跨 ≥4 拍）
   还是目标宽发射（13-wide）？若接受分块，是否允许多个 bundle 交错发射
   （bundle A 的尾 piece 与 bundle B 的首 piece 同拍，只要 macro/组序正确）？
   跨拍 continuation 的 `macro_t`/packet 规则需冻结。
3. **PC 宽度与目标语义**：C910 PC 40-bit（`ct_ifu_pcgen.v:370`）vs NWISA
   64-bit GPR/间接跳转目标（`nwisa.md:776-777`）；⊗ 40-bit 以上目标如何应对
   （取指对齐/访问异常/截断/扩展 MMU）？直接分支 ±2GB 与 32-bit 字节偏移
   需扩 BJU offset（21→32 bit）与 PC 基准机制，是否修改 BJU/BIQ 契约？
4. **`inst_len`/长度元数据载体**：macro_t.inst_len 5→≥7 bit 还是
   isa_meta 旁表承载（Q16，`nwisa.md:303-305`）？ROB/pc_offset 3-bit halfword
   如何泛化到 bundle 字节长度（Pass 3 前置）？
5. **谓词寄存器后端承载**：32 个 1-bit 谓词（p0 恒真、15 可写对、单谓词逻辑）
   需要独立 32-entry PRED RAT/PRF，还是映射到整数 PRF 的位/专用位片？
   映射会影响 rename/ROB/commit/exception/context save 与 ISA 切换设计。
6. **64 GPR 与 temp 窗口**：64 架构 GPR + 16 `@n` temp 在 C910 33-entry RAT/
   96-PRF 上的扩容方案；`@n` 是否使用独立 TEMP PRF（`uisa_spec` 有
   TEMP_INT 类）而不是占用整数 PRF？`r0` 硬零与 C910 x0 逻辑的复用/替换。
7. **pred_src/pred_dst 语义判别**：guard（谓词化 ALU）、sel_pq、carry cin、
   cmp pair 目标、谓词逻辑源/目标共用字段时，如何编码判别（attributes 位
   还是 function_id 子族/新 op_class）？Q16 登记项。
8. **属性位扩展**：`.be`/`.so`、PREDICATED、false-guard commit filter、
   bundle-atomic/group 语义等如何分配（attributes 12 bit 已用太多；是否扩
   attributes/ext_func 或新字段）？
9. **AMO/LR/SC 与 `.aq/.rl`**：NWISA AMO 映射用现有两半（LD_AMO/ST_AMO +
   9 ALU FN）是否足够？LR/SC aq/rl 在 µop 属性上的传递、SC 成功写回
   `dst` 与 C910 SC 侧信道（`INTEGRATION4-CONTRACT.md:98` 提到 SC dst_preg
   侧信道）如何兼容？
10. **`.so`/`.be` 语义落地**：`.so` 强序 load/store 与 `.be` 字节序需要
    LSU 数据通路/属性（Pass 6）支持；前端只输出属性位还是要新增 fence/
   屏障 µop？`.so` 是否等效于对每条访存附加更强 ordering 约束？
11. **格式级 ILLEGAL 的检查边界**：全部 DLC-01..23 都由 decoder 硬件检查
   还是可把部分（如 reserved 零位、grp_mask 约束）交给软件/验证器？
   需冻结硬件必检最小集（与 `nwisa.md:705-717`“格式级必须检出”一致）。
12. **fault slot / isa_meta 字段级规则**：Q17（`nwisa.md:924`）未闭；
    `isa_meta_ref[7:0]` 旁表存哪些字节（原始 bundle、bundle PC、slot、
   mtval、trap cause）？100+ 字节 bundle 是否需 Assist RAM/多口？
13. **精确预测接口**：NWISA 每 bundle 最多 1 个 guard 分支、目标为 32-bit
    offset 基准 bundle PC，且存在间接跳转；BTB target 20-bit 需扩宽；
   BHT 是否改为 per-bundle guard 预测（predicate register 值预测）还是保留
   分支结果学习？RAS 对 call/ret r31 的 push/pop 与 bundle length 返回地址
   如何生成？这些改变会触及 `ct_ifu_bht/btb/ras/pcfifo` 接口。
14. **取指缓冲容量/结构**：IBUF 32×16b 只能装一个 max bundle；扩为多大
   （例如 64/128 halfword 或 32-bit word 粒度×N）？是否引入 bundle 级
   预取队列/µop cache（`nwisa.md:441-443` 允许实现侧 µop cache 缓解 X
   译码时序）？LBUF 是否对 NWISA 禁用/重定义？
15. **生成时 ISA 选择 vs 运行时切换**：第一版是否确认只支持生成时选择
   （`README.md:18`）且 legacy RV64 IFU 与 NWISA frontend 用 ifdef 旁路？
   是否要为未来 `ISA_MODE` 预留 IFU/ID/IR 边界字段（`Architecture Context`
   第二阶段，`nwisa.md:328-336`）？
16. **向量/T-Head 遗留**：NWISA v1 Base+P 不含 F/V；C910 IFU/ID 中向量
   split/元数据路径是否在 NWISA 模式下整体 tie-off/退役，还是保留给未来
   V/M 扩展？这影响 IFU→ID 73-bit 字的简化与新接口宽度。
17. **`nop` 与零操作语义**：nop 占 program-order/fault slot，µISA 映射成
   1 个无副作用 µop（需分配 function_id/保留 dst/src invalid）还是零 µop
   由旁表记账？影响 fault slot/ROB 语义。

---

## 15. 风险登记

| # | 风险 | 可能性 | 影响 | 缓解/验证 |
|---|---|---:|---:|---|
| R1 | 把 NWISA bundle 当作 RVC 式半字流处理，导致跨 cache line/重定向时边界错乱、partial bundle 提交 | 高 | 高 | D2 单独立项：bundle frame IR + 跨 line/跨页/重定向/异常 flush 随机验证；长度由 header 显式算，不靠低 2 bit 猜 |
| R2 | IBUF/LBUF 容量与 512-bit bundle 不匹配（32 halfword 恰一 max bundle；LBUF 16 halfword 不足），性能/时序退化 | 高 | 中–高 | 立项时定缓冲容量与是否 bundle cache；用典型/最大 bundle 流做 occupancy/阻塞模拟；评审面积/时序 |
| R3 | X 辅助字节 byte-aligned 译码 ~7 级 + 前缀和/跨 X 槽 mux 时序不达标 | 中 | 高 | oracle 明确只能实现侧缓解（流水化/µop cache），不得改编码（`encoding-v1-design.md:565-570`）；D3 设时序/面积门与流水化备选 |
| R4 | 谓词 PRED 物理寄存器/RAT/ROB/commit 未实现，导致 guard/sel/cmp pair/carry 语义无法落地 | 高 | 高 | D0 冻结 PRED 承载方案；与“Flags backend 独立 RAT/PRF”（`README.md:149`）合并路线；先做纯 decode 验证再切后端 |
| R5 | 13-op bundle + store/AMO 裂化超过 macro/Assist 阈值，bundle-atomic 语义迫使大 macro 或分片策略冲突 | 中–高 | 高 | D0 与 Pass 4 联合裁决 macro 粒度/commit group/Assist；最坏估算（13 store=26µop、13 AMO 更多）纳入契约 |
| R6 | BJU offset 21-bit halfword/PC 40-bit/pcfifo length 1-bit 与新 32-bit 字节偏移/64-bit 目标不匹配，分支结果错误或截断 | 高 | 高 | Pass 3 前置：泛化 BJU/BTB/pcfifo/length 字段；方向性测试覆盖 ±2GB、非对齐、bundle 末分支、call/ret r31 |
| R7 | 前端元数据（bundle PC/fault slot/isa_meta/exception_class）缺失或分片不一致，破坏精确异常/返回点 | 高 | 高 | D0 冻结字段级契约（Q17）；D4 集成验证 fault slot 0..12、多故障最早优先、trap+CF 同 bundle、中断边界测试 |
| R8 | 与现有 Pass 2a/2b/2c/Pass 3/4 进度串行依赖导致进门顺序冲突（decoder 不能用未泛化的 PC/Length/ROB） | 中 | 高 | decoder 项目拆 D0/D1/D2/D3/D4/D5，D0–D3 可与 Pass 3/4 并行；D4 占位 shadow 接口；PIN 出前置依赖清单（Pass 3 泛化、PRED PRF、Macro ROB） |
| R9 | vendor IFU 修改与 RVC/向量/调试逻辑互相牵连，破坏默认 RV64 基线/净表不变 | 中 | 高 | 沿用 README §5 快照/ifdef/默认净表纪律；方案 A 的 IFU 改动全部 ifdef/生成式；先 shadow/parallel 再 switch；CI 基线+floor 每步回归 |
| R10 | 验证只测架构 trace 或只测字段，漏掉 DLC 非法/字节目录/literal 角色/P1 p0 等格式级内容 | 中 | 中–高 | D1 强制 golden 表同源生成 + DLC 负向矩阵 + mutation 覆盖；字段级 diff 与 trace 双通道（toolchain-design:600-638） |
| R11 | ISA-mode/多前端并存面积与验证矩阵爆炸；生成时选择若未隔离干净可能两套路径同时编入 | 中 | 中 | 冻结生成时选择（README:18）；ifdef 单路径编译；接口设计支持后续运行时切换但不在 v1 实现 |
| R12 | `.be`/`.so`/非对齐原子/unusual alignment 语义与 C910 LSU 现有路径不一致，变成后端隐蔽 bug | 中 | 中–高 | 纳入 Q16/Pass 6 契约；前置 golden trace 用例（BE 访存、.so 排序、原子非对齐 fault、bundle 原子 store 缓冲） |

---

## 16. 结论建议（一句话）

NWISA decoder RTL 立项的**第一硬门不是 RTL 代码，而是 D0 契约**：冻结
bundle frame、bundle=macro_t/分块发射/Assist 阈值、PC/length/fault slot/
isa_meta、PRED/64GPR/属性位映射；随后按 D1（golden 表/语料）→ D2（bundle
取指组装，方案 A 为主线且接口可替换为方案 B）→ D3（解码核心）→ D4（µISA
映射+ID/IR shadow/集成验证）推进。4-wide 后端与现有 128-bit/拍 IFU/32×16b
IBUF 决定：**近期必须采用 bundle 分块发射与 IBUF/缓冲语义升级，而不是
one-bundle/13-wide 一拍发射**。
