# Pass 3 裁决记录（PC / 长度 / 控制流元数据泛化）

> 状态：**oracle 裁决 v1.0（2026-12-31）**，Pass 3 plan/contract lane 的绑定
> 输入；`core/rtl/P3-CONTRACT.md`（拟）须逐条吸收本文。
> 输入：`doc/arch/recon/pass3-recon.md`（4e393c4；§2 基座事实、§3 可加性、
> §4 lane、§5 风险、§6 Q1–Q13）；`doc/arch/nwisa/decoder-arch-adjudication.md`
> （#3/#4/#11/#13、§2.8.3 PIN、§8 round-2）；`core/rtl/NWISA-DECODER-CONTRACT.md`
> §6/§8/§10/§12（8f721b4 + round-2）；`doc/arch/README.md` §7–§8；
> `doc/arch/uop-spec.md`；Pass 2 契约（`INTEGRATION3/4/5-CONTRACT.md`）与
> `P2D-UISA030-REPORT.md`/`P2D-B3-REPORT.md` 的冻结/中性先例。
>
> **冻结约束**：NWISA 语义/编码不可动；uISA v0.3 已冻结视图（默认 170-bit
> luop / 49-bit macro_t；`UISA_SHADOW` 162/47；P2X 57 / P2BX 84）一字节不改；
> **默认 RV64 构建 netlist/行为逐位不变为一票否决**；生成时选择 ISA，v1 无
> 运行时 `ISA_MODE`；Pass 3 不提前实现 Pass 4/5/6/7 物理语义。

---

## 0. 裁决总纲

1. **Pass 3 的“生效”= 元数据完整、可传、可见、可断言**：`control_flow_kind`
   与 `commit_kind` 由 decoder 产出并进入 NWISA 元数据/旁表/pcfifo/BIQ/ROB
   sideband；**`control_flow_kind` 可作为 CF/next-PC 分类字段被 BJU/pcfifo/ROB
   读取；`commit_kind` 仅透传可见，不驱动提交/异常/中断门控**。GROUP 原子
   提交、Macro ROB、中断边界、fault slot 仲裁、isa_meta 完整表/raw sidecar、
   trap/fault 返回点执行归属 = **Pass 4**（README “生效”按此精确化）。
2. **PC 模型**：NWISA 架构/接口**规范表示为 byte PC**（`PC_W` 参数，v1=40，
   low2=0 为 bundle 入口）；C910 内部 39-bit halfword PC 保留为 legacy 承载，
   仅在 ifdef/适配层做 `half = byte[PC_W-1:1]` / `byte = {half,1'b0}` 边界
   转换；NWISA 目标算术与对齐/canonical 检查全部在 byte 域。v1 不把 vendor
   pcgen/ROB/BJU 扩成 64-bit；64-bit 间接目标**完整送入 BJU 并判定**，不静默
   截断。
3. **元数据载体**：`macro_t` 保持 49-bit（无 `pc/sequential_pc/context_id/
   fetch_tag`）；全宽 bundle PC + 7-bit len + CF kind/trap 标志放 **Macro
   Meta Table（MMT）旁表**，索引 = 既有 `macro_t.isa_meta_ref[7:0]`
   （0 无效、1..255；R2-S6 分配器接口复用），MMT entry 字段与 `isa_meta`
   核心记录同名同序（Pass 3 填静态字段、其余零填；Pass 4 原地补全 + sidecar，
   零重构）；`sequential_pc` 为派生值不存储；`context_id/fetch_tag` 延后。
4. **消费侧**：NWISA 构建下用新 `ct_nwisa_*` 模块 + vendor `ifdef
   NWISA_FRONTEND` 受控接缝（新 NWISA pcfifo、NWISA BIQ 视图、NWISA ROB
   sideband/PC 恢复、BJU NWISA 分支臂）；默认 RV64 路径不动。真实 IFU
   splice 属 Pass 3 P3-B。
5. **Pass 3 不等于 Pass 4/5/6/7**：不实现 Macro ROB/原子提交/中断边界/
   完整 isa_meta/异常 CSR；不实现 PRED/64GPR/TEMP/BJU guard/链接写回执行
   门控；不实现 LSU `.be/.so`/AMO；不删 legacy decoder/opcode/p2map。

---

## 1. 裁决表（Q1–Q13 + 横切）

> recon §6 共 Q1–Q11 主问题 + Q12/Q13 追加问题；本文全部裁决。
> “契约措辞”列为写入 `P3-CONTRACT.md` 的绑定措辞。

| # | 裁决（一行） | 契约后果（精确措辞） |
|---:|---|---|
| **Q1** | Pass 3 的 `commit_kind/control_flow_kind` “生效”= **产出/传输/可见/可断言**；`control_flow_kind` 复用 4-bit `CF_KIND` 作为 pcfifo/BIQ/ROB/MMT 显式字段并被 BJU/ROB next-PC 分类消费；`commit_kind` 仅透传（sideband/MMT/macro_t），不驱动任何 commit/exception/interrupt 门控；GROUP 原子提交/Macro ROB/中断边界/isa_meta 归 Pass 4 | “Pass 3 README‘生效’精化为**元数据生效（produced/transported/visible）**；不实现消费式提交语义。`control_flow_kind[3:0]` 取值复用 `uisa_spec.CF_KIND`（NWISA：JMP=2/CALL=3/RET=4/INDIRECT_BR=9/TRAP=8/SEQ=0；COND_BR 不用；guard 不改变 CF kind）。`commit_kind` 仅作为 `macro_t`/MMT 透传字段，Pass 3 无消费者；Pass 4 才按 GROUP 门控。legacy `jmp/pcall/pret/condbr` 仅在默认 RV64 路径保留，NWISA 路径由 CF_KIND 派生/替代。” |
| **Q2** | **v1 = 40-bit byte PC**（`PC_W` 参数 40..64，默认 40）；不做 64-bit vendor 全链宽化；NWISA 规范表示 byte PC，低 2 位=0 for bundle entry；C910 39-bit halfword 仅 legacy 内部承载，边界转换 `half=byte[PC_W-1:1]` / `byte={half,1'b0}`；NWISA 分支加法/对齐/越界判定在 byte 域；重定向统一 `PC_W` byte PC，非 4B 对齐→FETCH_MISALIGNED | “`PC_W` 默认 40、可参数化为 40..64；Pass 3 交付 40-bit 实现，不要求 vendor pcgen/ROB 64-bit 宽化。**byte PC 为 NWISA 权威表示；halfword PC 仅为 C910 legacy 物理表示**；仅允许在 ifdef 适配层转换：`byte→half: pc[PC_W-1:1]`（NWISA 入口 low2=0 保证无 bit0 丢失）、`half→byte: {pc,1'b0}`。任何 NWISA 目标计算/链接/返回点/对齐检查不得使用 halfword 域。`iu_ifu_chgflw_pc[62:0]`/`rtu_ifu_chgflw_pc[38:0]` 保持 legacy 默认语义；NWISA 新重定向总线为 `PC_W`-bit byte PC（低 2 位非 0 = 取指对齐异常，不截断）。MMU 口 v1 由适配器把 `PC_W=40` byte PC 按现有 `ifu_mmu_va` 规则映射；64-bit MMU 接口留终局。” |
| **Q3** | **`macro_t` 不扩宽/不加 PC 字段**（保持 49-bit）；全宽 bundle PC + 7-bit len + CF/trap 标志放 **Macro Meta Table（MMT）**，索引=`isa_meta_ref[7:0]`（0 无效/1..255；MMT entry 采用 `isa_meta` 核心记录字段名/宽度/顺序，Pass 3 填 `bundle_pc[63:0]/bundle_len[6:0]/fmt[5:0]/cf_kind[3:0]/trap_present`，其余零填；Pass 4 原地补全+sidecar）；`sequential_pc = bundle_pc + bundle_len` **派生不存储**；`context_id/fetch_tag` **不进入 Pass 3**（延后） | “`macro_t` 保持 49-bit（NWISA）/47-bit（shadow）/默认不变；`pc_off=0` 仅 legacy 镜像；不新增 `pc/sequential_pc/context_id/fetch_tag` 字段、不新开 profile。新增 **MMT**：`isa_meta_ref` 索引，entry 字段与契约§6.11 isa_meta core 同名同序（Pass 3 只写静态可得字段，Pass 4 owned 字段置 0 预留）。`isa_meta_ref=0` 无效、1..255 有效；分配在 NWISA 宏形成（首 µop 发射前）经 R2-S6 req/grant，释放于宏退休/flush（Pass 3 placeholder：macro last piece retire/flush；Pass 4 替换为 Macro ROB 释放，接口不变）。`sequential_pc` 恒派生 `pc+len`，不存储；`context_id/fetch_tag` 明确 deferred、字段/位置留 Pass 4+ 新增。” |
| **Q4** | 新建 **`core/rtl/ct_nwisa_bju_pcfifo.v`（参数化 NWISA pcfifo）**，NWISA 构建在 ifdef 分支实例化/替换；**不改 vendor `ct_iu_bju_pcfifo` 默认布局**；条目格式见 §2.4；设计容量 32（`PCF_DEPTH` 参数≥32），创建≥2/拍、pop≥3/拍与退休对齐、BJU 读 1/拍、special 读保留；满则反压（不丢）；NWISA 条目由 decode/dispatch 宏元数据创建，不依赖 vendor IFU RVC precode/BHT；pop 显式宽带无 48-bit 静默截断 | “NWISA pcfifo entry（`PC_W` 参数）冻结字段：`bundle_pc[PC_W-1:0]`、`bundle_len[6:0]`、`cf_kind[3:0]`、`guard_vld`、`guard_pred[4:0]`（Pass3 逻辑索引 hint；Pass5 物理 tag 以参数化宽度加法扩展）、`bht_pred`、`chk_idx[24:0]`（保留）、`macro_ref[7:0]`（=isa_meta_ref），完成时 BJU 写 `next_pc[PC_W-1:0]`/`taken`；pop 输出同一 record + valid/cmplt/flush 显式字段（≥79+PC_W bits，严禁 48-bit 截断/丢字段）。深度≥32 参数化；满反压 dispatch/emit；flush/cancel 原子清。创建源为 NWISA 宏元数据/预测 hint（D4/ID 侧），默认 RV64 `ct_ifu_pcfifo_if`/vendor pcfifo 完全不动；NWISA 构建用新模块（ifdef top mux）。” |
| **Q5** | **链接/返回点：Pass 3 冻结公式+元数据路径+可观测计算**；`link_value = bundle_pc + bundle_len` 在 BJU EX 路径由 pcfifo 条目 PC/len 计算并导出（CF 结果 bundle 含 `link_vld/dst/src?/link_value[PC_W or 64]`）；`dst=r31` 意图随 NWISA BIQ 视图携带；**实际 r31 架构写回 + guard 假不写门控 = Pass 5**（Pass 3 接口 `link_we` 预留，Pass3 归约=CF CALL 意图/常量 1，Pass5 `&= guard_true`）。返回点：**公式与元数据 Pass 3**（fault→bundle_pc；trap→next bundle entry=分支目标若 CF taken 否则 pc+len）；**实际 EPC/mtval CSR 写入、cause 映射、trap 投递 = Pass 7**；中断仅 bundle 边界采样=**Pass 4**（Pass3 提供 bundle last/first/ref/PC/len 元数据，不实现采样点） | “Pass 3 输出 CF 结果元数据：`bundle_pc[PC_W-1:0]`、`bundle_len[6:0]`、`next_bundle_pc[PC_W-1:0]`（taken target 或 pc+len）、`taken`、`cf_kind[3:0]`、`trap_present`、`link_vld`、`link_dst`（CALL→r31）、`link_value[PC_W-1:0]`（=`bundle_pc+bundle_len`，全宽字节加，扩展至 64 按 canonical 规则）；元数据可经 MMT/pcfifo/ROB sideband 冷读。**Pass 3 不做**：GPR 写回通路物理集成、guard 谓词求值/门控（Pass5）；EPC/mtval/cause 格式化与 CSR 写（Pass7）；中断边界仲裁（Pass4）。NWISA 路径不使用 `ct_idu_id_split_short` 的 +2/+4 pseudo-auipc 链接；该路径仅默认 RV64 保留。” |
| **Q6** | **授权并归属 P3-B 完成真实 IFU splice**：在 vendor IFU（`ifdp`/`ipdp` 相关 tap 点，`ifdef NWISA_FRONTEND`）实例化 `ct_nwisa_ifu_tap`/`ct_nwisa_bfi_wrap`，接 BFI；NWISA 构建下旁路/tie-off RVC precode/ipdecode/IBUF 至 ID 的 legacy 指令流（不改默认）；**tap 语义复核与修复归 P3-B**（halfword PC、way 选择、h1..h8 顺序、异常 beat 部分掩码、`fetch_ready`→IF/IP stall）；NWISA 4B bundle 对齐在 tap/adapter 检查，redirect 非 4B→`len=0+FETCH_MISALIGNED`；`bf_redirect_pc` 全宽 byte PC 由 NWISA BJU/RTU 新 byte-PC 源提供，经 ifdef 适配器映射；legacy halfword 流/pcgen 内部不重写 | “**Pass 3 明确授权并硬门要求 P3-B 的 `NWISA_FRONTEND` 真实 splice**：vendor IFU ifdef 实例化 tap/BFI wrap（`ifdp→ipdp` 取指流/PC tap），NWISA 构建下 vendor RVC predecode/ipdecode/IBUF→ID 路径 tie-off/旁路（默认构建零改动）。P3-B 负责 `ct_nwisa_ifu_tap` 对真实 vendor 信号的复核/修复与米字位序/way/异常 beat/反压；D2 负责 BFI/FAB/framer 协议语义，缺陷按归属修复。**byte-alignment 检查在 tap/wrapper**：`bf_pc/bf_redirect_pc` 低 2 位必须 0；非 0→`len=0, vec=FETCH_MISALIGNED` halt 语义按契约§2.4/§2.6。redirect 源：NWISA 新 `PC_W` byte redirect 总线（BJU 目标/RTU 返回点/异常）经 `ct_nwisa_*` 适配器送 BFI；legacy `iu_ifu_chgflw_pc[62:0]`/`rtu_ifu_chgflw_pc[38:0]` 默认语义保留。vendor `pcgen` 内部 halfword 表示不重写（仅 ifdef 输入适配）；不重写 RVC IBUF 语义（NWISA 用 FAB；默认保留 legacy）。” |
| **Q7** | **允许 A+C 混合，禁止 B/默认行为等价豁免**：默认 RV64 构建必须 bit-identical；允许 (i) vendor `ifdef NWISA_FRONTEND` 加法分支（含 ifdef 包裹端口）、(ii) 新 `core/rtl/ct_nwisa_*` 模块在 NWISA 构建实例化/替换、(iii) NWISA ifdef 分支内 `PC_W` 等参数化模块（默认 legacy 参数不变）；禁止改变默认共享布局/接受“行为等价”；define 只用一个构建门 `NWISA_FRONTEND`（NWISA C910 构建同时定义既有 `UISA_NWISA_PROFILE`；不新增 per-lane define；`UISA_NWISA_PROFILE` 与 `UISA_SHADOW` 仍互斥；`NWISA_FRONTEND` 不与 `UISA_SHADOW` 组合）；参数 `PC_W` 内部默认 40 | “默认配置（无 define）几何/行为/展开 token 逐位不变；仅允许 `ifdef NWISA_FRONTEND` 包裹的 vendor 加法（**端口声明亦必须在 ifdef 内**）、新 `ct_nwisa_*` 模块 ifdef 实例化、NWISA 分支内参数化。禁止默认改 IR/IS/ROB/BIQ/pcfifo 几何或“行为等价”豁免。构建矩阵：default（无 define）；RV64 shadow（`UISA_SHADOW`）；NWISA standalone（`UISA_NWISA_PROFILE`）；NWISA C910（`NWISA_FRONTEND`+`UISA_NWISA_PROFILE`）。每 lane 硬门：`ci/baseline`、`ci/floor`、`ci/shadow` 回归、`vendor_surgery.py --check --queue all`、`uisa_gen.py --check`、相关生成器 `--check`、默认 token identity（源展开 5 配置 + default 组合）。接受 token-identity + 回归作为 bit-identical 门（Pass2 先例），不要求综合/形式等价。” |
| **Q8** | **仅 NWISA 路径去除 `IR_LENGTH`/`pc_offset` 依赖**；默认 RV64 保留并保持 bit-identical；NWISA 宏内所有 logical µop/piece（含 D4 展开≤52、跨拍 continuation）**共享同一 bundle PC/len**（经 MMT ref）不再 pc_offset 累加；macro 聚合/group_seq/原子提交归 Pass4；Pass3 保证载体与 all-pieces-share 断言；`macro_t.pc_off` 保持 0/legacy 镜像，不改其含义 | “NWISA 路径消费端禁止使用 `IR_LENGTH`/`IR_SPLIT`/3-bit halfword `pc_offset` 作 PC 恢复；默认 RV64 路径一字节不改。NWISA 每个 logical µop/slot 在 ID→IR→IS→ROB 的 NWISA sideband 携带 `isa_meta_ref[7:0]`、`group_seq[5:0]`、`first`、`last`、`fault_slot[3:0]`（Pass4 防返工字段）；所有 piece 断言同 `isa_meta_ref`/同 `bundle_pc`/同 `bundle_len`。ROB 退休 PC 语义：同 bundle 的每个 µop `cur_pc = MMT[ref].bundle_pc`（不递增）；macro 最后 µop 的 `next_bundle_pc = CF taken target 或 pc+len`；不再跨 entry 累加 `pc_offset`。`macro_t.pc_off` 恒 0（legacy 镜像），不塞 bundle PC 低 15 位。`macro_t.inst_len` 7-bit 为 decode/emit 权威，MMT.bundle_len 相等断言。” |
| **Q9** | **Pass 3 冻结并实现 NWISA BIQ 视图（ifdef 加法）**，不改 P2X 57/P2BX 84 冻结布局、不改默认 82-bit BIQ/legacy pipe2；NWISA BIQ 视图直接携带 canonical `imm[31:0]` 字节偏移 + CF kind + guard hint + 操作数描述符 + len 镜像；BJU NWISA 臂直接消费该视图，**不经过 `ct_idu_uop_p2map.v`**（p2map 保留默认 RV64，退役 Pass5/显式跟进） | “NWISA BIQ 视图（与 legacy 82-bit 并存/替换于 NWISA ifdef 构建；字段/宽度冻结，`PC_W`/tag 宽度参数化）：`isa_meta_ref[7:0]`、`cf_kind[3:0]`、`imm[31:0]`（direct signed byte offset，byte 域全宽加；indirect/ret=0/ignored）、`src0` 操作数描述符（class4+idx6+vld=11，间接/ret 目标 GPR/TEMP；物理 tag 解析沿 rename→RF 既有通路，`PRED_TAG_W`/preg 宽 Pass5 参数化加法）、`dst` 操作数描述符（call 链接 r31 写意图，同 11b）、`guard_vld`、`guard_pred[4:0]`、`pred_hint`、`bundle_len[6:0]`（与 MMT/pcfifo 相等断言）；legacy `PCALL/RTS/LENGTH/OPCODE` 在 NWISA 视图不使用（默认保留）；`BRCC`/legacy cond 不用；`pipe2_decd_offset[20:0]` 不在 NWISA 臂使用。**不改 P2X/P2BX 84-bit 冻结表；`ct_idu_uop_p2map.v` 不删除/不扩展为 NWISA 视图**（Pass5 或显式跟进退役）。” |
| **Q10** | **Pass 3 不删除 legacy decoder/disassembler/opcode/p2map/p2det**；默认 RV64 与 detector 参照全部保留并回归；NWISA 构建可 ifdef 不实例化 legacy pipe2 decoder/p2det（新 NWISA BJU 视图走独立验证），但源文件/模块不删；反汇编器 NWISA 扩展非 Pass3 必需（P3-D TB/调试可用 Python/D4 golden），retirement 在 Pass5 BJU 重编码或显式 oracle 批准 | “Pass 3 明确**禁止**删除/停用默认构建的 `ct_idu_rf_pipe2_decd`、p2map、p2det、BIQ opcode 字段、反汇编器；默认配置等价/可编译/测试保持。NWISA 构建对 legacy pipe2 decoder/p2det 可 ifdef 不实例化（非必须），其正确性由独立 NWISA BJU/TB golden 覆盖；删除时机留 Pass5/显式跟进。” |
| **Q11** | **Pass 3 在 BJU 实现目标数据通路 + 对齐/越界/canonical 判定**（direct ±2GB byte add、indirect/ret 全 64-bit 目标捕获/判定；不对 halfword/低40 截断）；输出 ISA-neutral 内部 fault token：`low2!=0 → FETCH_MISALIGNED`；超出实现宽度/非 canonical → **MMU 关闭（bare）`FETCH_ACCESS`，MMU 开启（翻译）`FETCH_PAGE`**；**Pass5** 仅剩 guard 谓词读取/门控、条件链接写回的架构执行；**Pass7** 负责最终 CSR cause/mtval/canonical 位级规则与异常投递 | “Pass 3 BJU（NWISA 臂）冻结：direct `target = bundle_pc + sext32(imm[31:0])`（byte 域全宽加，溢出到实现宽度外视为 range/canonical 违规）；indirect/ret `target = src0[63:0]`（完整 64-bit 值进入判定，不截断）；`low2 != 0 → FETCH_MISALIGNED`（token `TGT_MISALIGNED`）；canonical/range 违规 token `TGT_RANGE_CANON` 映射 bare=`FETCH_ACCESS`、MMU-on=`FETCH_PAGE`（最终 cause/mtval 由 Pass7 与 Sv39/Sv48 对齐；Pass3 不写 CSR）。direct 分支未取 `next_pc = bundle_pc + bundle_len`；call `link_value = bundle_pc + bundle_len`（同 Q5）。重点划分：**Pass3 拥有目标算术与判定 datapath/token；Pass5 拥有 BJU 谓词 guard 读/执行、false guard 抑制（分支不转移、call 不写 r31）、link 写回执行；Pass7 拥有架构异常投递/cause/mtval**。Pass3 NWISA 构建不得把 guard 假定为真用于架构执行门（metadata smoke 可用注入 `guard_taken` 常量/override）。NWISA 路径不再使用 halfword 加/丢弃 offset bit0/`bju_br_page_fault` 40-bit 规则；legacy 默认分支保留。” |
| **Q12** | **Pass 3 只做 PC/len/CF + 真实 splice 所需的 tap 异常 beat/临时 EXC_CLASS 映射**（`acc_err/pgflt/misalign → EXC_CLASS 1/2/3` 保持 BFI 协议），**最终 C910 cause↔EXC_CLASS/mtval/CSR 对齐归 Pass 7**；DLC-01 halt/非4B 对齐/取指异常恢复语义属 D2 BFI wrapper 契约，P3-B splice 不得破坏并由 P3-D 复核；4B 对齐在 tap/wrapper 检查，C910 2B 半字流以 byte PC 转换并在非4B 时发 FETCH_MISALIGNED | “Pass 3 不关闭最终异常 cause/mtval/CSR 映射（Pass7）；但真实 splice 必须保留 BFI 契约：tap 异常 beat 的部分 wmask/异常向量按 D2 临时映射（EXC_CLASS 1/2/3）贯穿 BFI，P3-B 复核并修复真实 vendor 信号到该协议的转换；BFI 语义（DLC-01 len=0 halt、redirect 非4B→len=0+FETCH_MISALIGNED halt、flush 清状态）由 D2 模块拥有、Pass3 接线不得破坏；P3-D 在真实 splice TB 覆盖。`bf_pc/bf_redirect_pc[1:0]=0` 在 tap/wrapper 强制；C910 半字源 bit0=1（2B 对齐）转成 byte PC 低 bit1=1→FETCH_MISALIGNED frame；不修改 RVC 流语义作 NWISA。” |
| **Q13** | **退出/验证**：(a) 默认 bit-identical 门 = token identity（default+5 配置） + baseline/floor/shadow + vendor/uisa/gen `--check`（Pass2 先例；不要求形式/综合等价）；(b) 硬门 = 独立 NWISA TB（BJU/pcfifo/MMT/ROB golden/异常 token）+ 默认 RV64 全绿 + **NWISA build 真实 IFU splice→BFI→D2/D3/D4→ID/IR sideband→ROB 元数据最小冒烟**（不声称架构执行/switch 完成）；端到端执行留 Pass4/5/6/7；(c) D4 `macro_t`/映射不变（Q3），跑 D1–D4 自检/回归；新增 PC/len/CF 旁表接口 golden，不修改冻结 golden 语义 | “Pass 3 退出硬门：① 默认/各 RV64 配置 token identity=1、`vendor_surgery --check --queue all`、`uisa_gen --check`、生成器 `--check`、baseline/floor/shadow 全绿；② NWISA build 单元/定向 TB 全绿（BJU ±2GB/64-bit/对齐/canonical、pcfifo 32/创建/pop/flush/反压、MMT/isa_meta_ref 分配释放、ROB PC 恢复、splice tap/BFI 异常/halt、call link/trap/fault 元数据 token）；③ 真实 splice 元数据冒烟（NWISA build, hint/guard stub 允许）：BFI→D2 FAB→D3/D4→ID/IR sideband→IS/ROB 读出 MMT PC/len/CF/返回点元数据一致；④ 不声称 NWISA 架构执行/switch 完成（留 Pass4/5/6/7）；D2/D3/D4 独立链回归零 mismatch；D4 golden/selfcheck 重跑（无 macro_t/映射语义变化）。” |

### 1.1 横切裁决（C1–C8）

| # | 裁决 |
|---|---|
| **C1** | Pass 3 范围 = PC/len/CF 元数据载体 + BJU/pcfifo/BIQ/ROB 泛化 + 真实 IFU splice；非目标 = Macro ROB/GROUP 原子提交/中断边界/完整 isa_meta/raw sidecar（Pass4）、PRED/64GPR/TEMP/BJU guard/link 写回执行（Pass5）、`.be/.so`/LSU/AMO/SC 侧信道（Pass6）、异常 CSR/mtval/特权（Pass7）、legacy 删除、RVC IBUF 重写、64-bit vendor 全链。 |
| **C2** | lane 划分确认 P3-A（契约冻结，先于 RTL；写 `core/rtl/P3-CONTRACT.md`）→ P3-B（IFU splice/tap/pcfifo/BJU/prediction adapter；vendor IFU/IU ifdef + 新 `ct_nwisa_pcfifo*`/tap 修）与 P3-C（ID/IR/IS/ROB sideband、NWISA BIQ 视图、MMT、PC 恢复、返回点元数据；vendor IDU/RTU ifdef + 新 `ct_nwisa_*`）可并行，接口由 P3-A 冻结；P3-D（验证/CI 矩阵贯穿）收口；写域互斥、top ifdef mux 单 owner 由 P3-A 指定。 |
| **C3** | 预测：hint-only，正确性不依赖；接口冻结 BTB/L0/ind-BTB target `PC_W`、key bundle PC(4B aligned)；RAS 12 项、entry `PC_W`、call push=`bundle_pc+bundle_len`、ret pop；BHT per-bundle guard 结果预测（按 bundle PC）；v1 无谓词值预测。Pass3 在 NWISA build 实现/接通为 P3-B 预测适配器（可 `pred_hint_en=0` 禁用，不阻塞 exit），默认 RV64 不动；pcfifo/BIQ 字段已预留 `guard_pred/bht_pred/chk_idx`。 |
| **C4** | `macro_t`/uISA profile 冻结：不新开 PC profile；不扩 luop/macro_t 宽度；`isa_meta_ref` 复用 R2-S6 语义（0 无效/1..255）；D4 已产出的 `fault_slot`/`first/last/group_seq` 进入 NWISA sideband，Pass4 可直接聚合（无返工）。 |
| **C5** | 异常/返回点/CSR：Pass3 只提供 byte PC、len、CF 结果、trap_present、fault_slot、MMT/pcfifo 元数据与内部 token；不改默认 `rtu_cp0_epc/mtval` 输出格式；NWISA build 提供内部 byte-PC 返回点信号给 Pass7 映射。 |
| **C6** | 修复 recon §7.4 的未验证点必须由 P3-B 在真实 vendor 源码复核并给出证据（tap 半字位序/way/异常 beat/`ifdp` pc onehot、pcfifo offset 单位、`ipdp` offset_ind_br）；未复核前不得签核 splice。 |
| **C7** | 书面记录 recon 勘误：`IR_PC` 15-bit（非 14-bit）；`ct_ifu_pcgen` 外部 40-bit byte PC / 内部 39-bit halfword；默认/冻结视图不改。 |
| **C8** | 不得顺手修 RVC/IBUF/legacy decoder/p2map；不得提前实现 Pass4/5/6/7；Pass3 交付后 Pass4 可在同一 MMT/ref/sideband/BIQ/pcfifo 接口上直接扩，不需重排。 |

---

## 2. 关键决策展开

### 2.1 Pass 3 / Pass 4 / Pass 5 / Pass 7 边界（Q1/Q11/Q12）

- **Pass 3 活字段/通路**：`macro_t.commit_kind=GROUP` 产出与透传；`macro_t.control_flow_kind`
  4-bit 产出并进入 MMT/pcfifo/BIQ/ROB 可见，作为 CF 分类（next-PC 选择、
  link/trap 元数据计算）；`control_flow_kind` 值直接复用 `CF_KIND`（JMP/CALL/
  RET/INDIRECT_BR/TRAP/SEQ），NWISA 无 `COND_BR`（guard 是 JMP/CALL 上的
  PREDICATED 属性），guard 信息走独立 guard hint 字段；legacy `condbr/jmp/
  pcall/pret` 仅在默认 RV64 路径。
- **Pass 3 只做定性、不做提交门控**：`commit_kind=GROUP` 不在 Pass3 驱动任何
  ROB 行为（不是“读到 GROUP 就门控”）；`CONTROL_FLOW_KIND` 可用于 BJU/ROB
  字段分类/next-PC 元数据，但不新增异常/trap 投递语义。
- **Pass 4 才实现**：Macro ROB/µop ROB、GROUP 原子提交 gating、中断仅在
  bundle 边界采样、min fault_slot 仲裁、isa_meta 完整核心记录 + raw sidecar
  （在 Pass3 MMT schema 上原地补全）、trap/fault 返回点执行二分与投递选择。
- **Pass 5 才实现**：PRED RAT/PRF/谓词 guard 读取与门控（分支条件、call
  写回门控）、64 GPR/TEMP/SCRATCH、`MERGE64/MERGE_W32`、BJU 架构级分支执行
  完成（Pass3 提供目标数据/判定/token，Pass5 提供 guard 决策与写回使能）；
  `link_value` 的物理写回通路 + guard 门控归 Pass5（Pass3 只需 `link_value`
  元数据/输出口与 `link_we` 预留）。
- **Pass 7 才实现**：`exception_class`→CSR cause 映射、EPC/mtval 位级格式与
  写 CSR、trap 投递、fetch cause 最终规则与 canonical 位级规则联合定稿
  （Pass3 冻结 token 分类：misalign/range-canon；final Sv39/Sv48 predicate
  与 cause 表 Pass7 复核，P3-A 仅留接口）。

### 2.2 PC 模型与半字/字节桥接（Q2）

- **规范模型：byte PC**。`PC_W` 参数（默认 40，范围 40..64）；bundle 起始
  PC 要求 4B 对齐（`PC[1:0]=0`）。所有 NWISA 语义量：`bundle_pc`、
  `bundle_len`（字节）、direct offset（signed 32-bit byte）、link=`pc+len`、
  返回点、pcfifo/BJU/MMT/MMU 适配入口均为 byte 域。
- **C910 现实**：pcgen 外部 40-bit byte PC（`PC_WIDTH=40`），内部 `if_pc[38:0]`
  为 39-bit halfword 地址（recon §2.1.1）；ID/IR 只有 15-bit 低段；ROB
  `pc_offset[2:0]` halfword；BJU 半字加；这些是 legacy 物理表示。桥接规则：
  - `byte_pc[PC_W-1:0]` low2=0 ⇒ `half_pc = byte_pc[PC_W-1:1]`（丢弃恒 0
    bit0；bundle aligned 还保证 half_pc[0]=0）；反向 `byte_pc = {half_pc,1'b0}`。
  - **仅在 ifdef 适配层发生转换**；NWISA 内部（FAB/Framer/DBR/D4 emit/MMT/
    pcfifo/BJU NWISA 臂/ROB sideband/返回点）不得出现 halfword 域运算。
  - 4B 对齐异常：直接/间接目标 low2!=0 → FETCH_MISALIGNED；C910 2B 半字源
    redirect（half_pc bit0=1）经 `{half,1'b0}` 得 byte low bit1=1 → 非 4B →
    FETCH_MISALIGNED frame（tap/wrapper 检查）；不得把非对齐目标截成 halfword。
  - `iu_ifu_chgflw_pc[62:0]`（63-bit legacy 高段技巧）保持默认；NWISA 新重定向
    总线 `PC_W` byte PC；`rtu_ifu_chgflw_pc[38:0]` 默认保持 halfword，NWISA
    返回点用内部 byte PC 信号（Pass7 最终映射 CSR）。
- **v1 40-bit / 终局 64-bit**：Pass3 不宽化 vendor pcgen/ROB 到 64；`PC_W`
  在 NWISA 接口/新模块全程参数化（BFI/DBR/MMT/pcfifo/BIQ/BJU 臂/适配器）；
  v1 40-bit 实现 + 完整 64-bit 间接目标判定（Q11）；64-bit 全链留终局/Pass3+
  扩展，不得写死 15/40-bit 新字段。
- **MMU 边界**：v1 适配器将 byte PC 按现有 `ifu_mmu_va[62:0]`/pcgen 规则
  映射；64-bit VA 接口变更不属 Pass3；canonical 检查 token 在 BJU/取指，最终
  MMU/cause 规则 Pass7 对齐。

### 2.3 元数据载体与 ROB PC 恢复（Q3/Q8）

**载体裁决表**：

| 元数据 | 归属 | 说明 |
|---|---|---|
| `macro_t.inst_len[6:0]` | `macro_t`（U0 已有） | decode/emit 权威；与 MMT.bundle_len 相等断言；不扩 macro_t |
| `macro_t.control_flow_kind[3:0]` | `macro_t` + MMT/pcfifo/BIQ/ROB 可见 | Pass3 可读分类；值=`CF_KIND` |
| `macro_t.commit_kind[2:0]` | `macro_t` 透传/可见（+MMT reserved） | Pass3 不消费；Pass4 GROUP 门控 |
| `macro_t.isa_meta_ref[7:0]` | `macro_t` + NWISA sideband 逐 µop | MMT 索引；0 无效/1..255；R2-S6 分配 |
| `bundle_pc[63:0]` | **MMT**（+ pcfifo entry 执行副本） | 全宽 PC；v1 低 40 有效，高位规范零/扩展；不在 macro_t/IR 字域 |
| `bundle_len[6:0]` | `macro_t.inst_len` + MMT + pcfifo + NWISA BIQ len 镜像 | 7-bit byte；不再用 1-bit IR_LENGTH/3-bit pc_offset |
| `sequential_pc` | **派生不存储** | `bundle_pc+bundle_len`（fallthrough/next entry） |
| `context_id/fetch_tag` | **Pass3 不引入（deferred）** | 无字段、无接口承诺；表 schema 留未来扩展 |
| `fault_slot[3:0]`/`first/last`/`group_seq[5:0]` | NWISA sideband 逐 µop（D4 已有字段） | 供 Pass3 返回点/Pass4 聚合；RV64 恒 0/不动 |
| `cf_kind/trap_present` 在 MMT | MMT 静态字段 | Pass4 可直接用于返回点/异常 |

- **MMT（Macro Meta Table）**：索引 `isa_meta_ref`（1..255）；深度
  `MMT_DEPTH` 参数（最小 ≥ ROB/在飞宏数，推荐 64–128，8-bit ref 上限 255；
  表满反压 D4 宏形成/发射，禁重用未释放 ref）。Entry 字段采用契约 §6.11
  `isa_meta` 核心记录同名同宽同序：`bundle_pc[63:0]`、`bundle_len[6:0]`、
  `fmt[5:0]`、`fault_slot[3:0]`、`exception_class[5:0]`、`exception_valid`、
  `dlc_rule[4:0]`、`cf_kind[3:0]`、`trap_present`、`privileged`（Pass3 仅写
  `bundle_pc/len/fmt/cf_kind/trap_present`，其余置 0 预留；Pass4 原地补全）。
  写入：宏观形成时（D4/ID，首 µop 发射前）一次；读：BJU/ROB 冷路径；
  释放：Pass3 placeholder 宏 last piece 退休/flush；Pass4 换 Macro ROB 释放，
  接口/字段不变。
- **NWISA sideband（ID→IR→IS→ROB）**：在 `NWISA_FRONTEND` 构建下随每槽/
  每 entry 携带 `{isa_meta_ref[7:0], group_seq[5:0], first, last,
  fault_slot[3:0], cf_kind?}`；默认 IR/IS/ROB 几何与位域不动。逻辑 µop 202-bit
  字段已含 first/last/group_seq/fault_slot，Pass3 sideband 是传输载体；允许
  实现以 MMT 查询或 inline 镜像（等价断言）实现 ROB 读，接口字段语义不变。
- **ROB PC 恢复**：NWISA 构建下 ROB entry **不再存/用 `pc_offset[2:0]`/
  `IR_LENGTH`**；每 entry sideband 存 ref（以及可选 `first/last`）；退休
  slot 当前 PC = `MMT[ref].bundle_pc`（同 bundle 所有 µop/piece 相同，不因
  piece/µop 递增）；`next_bundle_pc` = CF bundle 由 pcfifo 提供 resolved
  `next_pc`（BJU EX2 完成）或非 CF `bundle_pc + bundle_len`；call/fallthrough/
  trap/fault 返回元数据均由这组字段导出。默认 64-entry/40-bit entry 几何
  不变（NWISA sideband 独立数组/端口）。
- **异常/中断 PC 路径**：Pass3 暴露内部 byte PC（bundle_pc / next_bundle_pc）、
  `fault_slot`、`trap_present`/`cf_kind`；fault 返回=bundle_pc；trap 返回=
  next_bundle_pc（CF taken 则分支目标）；中断采样点=macro 边界（Pass4），
  Pass3 只提供 `first/last`/ref/PC/len 供 Pass4；`rtu_cp0_epc/mtval` 默认
  legacy 路径不改，NWISA CSR/mtval 包装归 Pass7。

### 2.4 pcfifo / BJU / BIQ / 预测（Q4/Q5/Q9/Q11）

- **pcfifo**：新 `ct_nwisa_bju_pcfifo.v`（`PC_W` 参数，`PCF_DEPTH≥32`
 默认 32）；NWISA 构建 ifdef 替换/并行接入；默认 `ct_iu_bju_pcfifo` 不改。
  创建源为 NWISA 宏元数据/预测 adapter（每 CF bundle 一条），不依赖 vendor
  RVC precode/BHT/IFU pcfifo_if；带宽 ≥2 create/拍（匹配 128b/拍两 64b bundle）、
  ≥3 pop/拍（与退休槽对齐）、BJU 读 1/拍 + special 读保留；满则反压
  dispatch/emit，绝不静默丢弃；flush/cancel 原子清条目/指针；pop 宽总线
  含显式 valid/cmplt/flush，不再 48-bit 截断丢弃。字段见 §1 Q4。
- **BJU NWISA 臂**：读 pcfifo 条目（PC/len/CF kind/guard hint），读 BIQ
  NWISA 视图（offset/CF kind/src0/dst/guard）；目标算术（Q11）：
  - direct：`target = bundle_pc + sext32(imm32)`（byte 全宽；溢出/非规范 token）；
    `untaken/next = bundle_pc + bundle_len`；
  - indirect/ret：`target = src0[63:0]`（完整 64-bit；low2 对齐检查；canonical/
    range token）；`ret` target src0=r31；
  - `call`：`link_value = bundle_pc + bundle_len`（Q5；写回/guard 门控 Pass5）；
  - guard：Pass3 不读谓词（`guard_taken` 预留/常量/TB override；hint
    `bht_pred` 只作预测），Pass5 接 PRED 读/门控；CF kind 分类由 NWISA 字段，
    不再用 `PCALL/RTS`/opcode 推导。
- **NWISA BIQ 视图**：见 Q9 字段；由 D4/IS 集成填入；默认 BIQ 82-bit 与
  P2X/P2BX 冻结布局不改；p2map 保留默认；NWISA 臂直接消费 canonical `imm[31:0]`。
- **预测（C3）**：hint-only，disableable；BTB/L0/ind-BTB target `PC_W` 按
  bundle PC 4B 对齐；RAS 12 项 PC 宽、call push=`bundle_pc+bundle_len`、ret
  pop；BHT per-bundle guard 结果（bundle PC 索引）；pcfifo 条目已带
  guard/bht/chk hint；无谓词值预测；预测错由执行 flush 纠正，不影响正确性。
  Pass3 P3-B 实现/接通预测 adapter（NWISA build ifdef），允许 `pred_hint_en=0`。

### 2.5 真实 IFU splice 与默认中性（Q6/Q7/Q12）

- **真实 splice（P3-B）**：vendor IFU ifdef 实例化 `ct_nwisa_ifu_tap` +
  `ct_nwisa_bfi_wrap`，tap 点 `ifdp→ipdp` 的 128b 取指流/PC/wmask/异常 beat；
  复核并修正 D2 tap 假设（halfword 位序/way/异常 beat 部分掩码/`fetch_ready`
  →IF/IP stall）；NWISA 构建下 vendor RVC precode/ipdecode/IBUF→ID legacy
  流 tie-off/旁路，NWISA 前端通过 BFI→FAB/Framer→D3→D4→ID/IR egress 驱动；
  默认 RV64 分支完全不通电（ifdef 外无变化）。**不做** RVC IBUF 语义重写
  （NWISA 构建禁用/不使用，默认保留）。
- **对齐/重定向**：NWISA byte PC 4B 对齐检查在 tap/wrapper/redirect adapter；
  `bf_pc/bf_redirect_pc` 低 2 位=0；非 4B→`FETCH_MISALIGNED` len=0 halt（契约
  §2.4/§2.6）；`bf_redirect_pc` 全宽 byte PC 来源=BJU 新 byte 目标输出/RTU
  byte 返回点/异常；legacy 63/39-bit redirect 保持默认。
- **默认中性机制（Q7）**：A+C 混合；`NWISA_FRONTEND` 单构建门（NWISA C910
  同时 `UISA_NWISA_PROFILE`）；不新增 per-lane define；`UISA_SHADOW` 互斥；
  vendor 加法全部 ifdef 包裹（含端口）；新模块 `core/rtl/ct_nwisa_*`；
  `PC_W` 仅 NWISA 分支内参数。硬门：token identity default+5 配置 +
  baseline/floor/shadow + vendor/uisa/gen `--check`；禁止默认布局改动或
  “行为等价”豁免。token identity 证明方式按 Pass2 先例，不要求综合等价。

### 2.6 风险/缺口与 Pass3 不可闭合项

- **Pass4 依赖**：GROUP 原子提交门控、Macro ROB/µop ROB、中断 bundle 边界
  采样、min fault_slot 仲裁、isa_meta 核心+raw sidecar 补全、trap/fault 返回
  点执行二分、macro 跨拍聚合（first/last/group_seq 已由 Pass3 sideband 预留）。
- **Pass5 依赖**：PRED RAT/PRF 与 guard 读取/门控（分支条件/call 不写）、
  64GPR/TEMP/SCRATCH、`MERGE64/MERGE_W32`、link 写回物理通路 + guard 位、
  BJU 架构级分支执行（Pass3 提供目标算术/token/元数据，guard 用注入/常量
  做 metadata smoke）。
- **Pass6/7 依赖**：`.be/.so`/LSU/ldx/stx/AMO/SC 侧信道（Pass6）；异常
  cause/mtval/CSR/特权/上下文保存/最终 canonical 位级规则与 trap 投递（Pass7）。
- **Pass3 自身风险**：默认 netlist 非中性（R1）、碰 Pass2 冻结布局（R2）、
  pcfifo 深度/时序（R5）、BJU 32-bit add/canonical 关键路径（R6）、IFU splice
  位序/RVC 残余（R9）、40/64-bit 语义混淆（R10）、pcfifo pop 截断（R11）、
  Pass3/4 越界（R12）。缓解 = ifdef/新模块、P3-A 冻结字段、P3-D 每 lane
  token identity + 定向/随机 TB、tap 复核证据、BJU 时序评估/流水化预留。
- **诚实登记**：真实 splice 的 vendor 信号假设（recon §7.4 1–7 项）必须
  P3-B 复核后才能硬签；Pass3 的 NWISA 构建**不得声称架构执行/switch 完成**；
  Pass3 只证明元数据/通路/判定正确。

### 2.7 lane、写域、依赖、里程碑、最终切换

- **P3-A（契约冻结）**：写 `core/rtl/P3-CONTRACT.md` + 选项/字段表/构建门
  定义；无 RTL；输出本文裁决逐条落文；依赖无；**先于所有 RTL lane**。
- **P3-B（IFU/pcfifo/BJU/prediction）**：写 vendor `IFU/rtl/ct_ifu_*` ifdef
  only + `IU/rtl/ct_iu_bju*.v`/`ct_iu_top.v` ifdef only + `core/rtl/ct_nwisa_ifu_tap.v`
  /`ct_nwisa_bfi_wrap.v` 修正 + 新 `ct_nwisa_pcfifo*.v`/`ct_nwisa_bju_*` +
  prediction adapter；依赖 P3-A、D2/BFI 模块；与 P3-C 按 P3-A 冻结接口并行。
- **P3-C（ID/IR/IS/ROB 元数据/BIQ/MMT/ROB PC 恢复/返回点）**：写 vendor
  `IDU/rtl/{ct_idu_id_dp,ir_dp,is_dp,rf_dp,is_biq_entry,...}`、`RTU/rtl/ct_rtu_rob*,
  ct_rtu_retire.v` ifdef only + top ifdef mux（写域由 P3-A 指定单 owner）+
  新 `core/rtl/ct_nwisa_mmt*.v`/NWISA BIQ view/ROB sideband；依赖 P3-A、P3-B
  pcfifo/BJU 格式、D2/D3/D4。
- **P3-D（验证/CI 收口）**：写 `core/tb/`、`ci/`、报告；贯穿；硬门见 Q13；
  包括默认矩阵 + NWISA TB + 真实 splice 元数据冒烟 + D1–D4 回归 + golden/
  selfcheck；不做伪造 FINAL。
- **依赖顺序**：P3-A →（P3-B ‖ P3-C 设计/RTL，接口冻结）→ P3-D 收口；P3-D
  测试设施可先行。Pass3 与 D2/D3/D4：D2/D3/D4 独立链已绿，Pass3 接真实
  splice/ID-IR/ROB；与 Pass4：Pass3 提供 MMT/ref/sideband/pcfifo/BJU token，
  Pass4 直接扩展不返工；与 Pass5：Pass3 提供 guard 字段/link_value/BIQ
  view/谓词逻辑索引，Pass5 加 PRED/写回/门控；与 Pass7：Pass3 提供 byte PC/
  token/返回元数据，Pass7 定 CSR/cause。
- **最终 NWISA-vs-RV64 切换方式**：生成时选择不变；未来 NWISA C910 构建
  为 `NWISA_FRONTEND`+`UISA_NWISA_PROFILE` 单前端路径（vendor IFU tap 取
  NWISA 流、legacy RVC 前端 tie-off、D2–D4 驱动 NWISA egress 在 ID/IR 边界
  替换 legacy 槽）；RV64 与 NWISA 各自构建；验证采用独立 golden/差分 + 默认
  RV64 回归，不引入运行时 `ISA_MODE`/双前端同构建（除非 oracle 另行追加
  define/预算）。Pass3 只完成该切换的 PC/len/CF 元数据半幅骨架；完整切换
  （架构执行）待 Pass4/5/6/7。
- **小里程碑**：M1 P3-A 契约+门禁脚本；M2 独立 NWISA 单元 TB（BJU 目标/
  token、pcfifo、MMT/alloc、ROB PC golden）；M3 ifdef splice + tap 复核 +
  BFI→D2/D3/D4 冒烟；M4 ID/IR/IS/ROB sideband/BIQ/MMT/ROB 元数据集成 +
  真实 splice 元数据路径冒烟；M5 call link/trap/fault 返回元数据 + 预测
  adapter TB；M6 Pass3 收口报告/FINAL + Pass4/5/7 交接清单。

---

## 3. Pass 3 绑定契约大纲（`core/rtl/P3-CONTRACT.md` 可直接转写）

1. **范围/语义边界/不变量**：阶段1 默认净表不变；Pass3/4/5/6/7 边界（§1
   Q1/Q11/Q12/C1）；冻结输入与 nil 布局（170/49/47、P2X57/P2BX84）。
2. **术语与表示**：byte PC/`PC_W`（默认40，40..64）；halfword 仅 legacy；
   边界转换公式；4B bundle 对齐/异常；`bundle_pc/bundle_len/next_bundle_pc/
   link_value` 定义。
3. **元数据载体**：`macro_t` 保持 49-bit（无新增字段）；**MMT** entry schema
   （isa_meta core 同名同序；Pass3 填充字段/零填字段）；`isa_meta_ref` 0 无效/
   1..255/分配释放/表满反压（R2-S6）；NWISA sideband 字段（ref/group_seq/
   first/last/fault_slot）；`sequential_pc` 派生；`context_id/fetch_tag` deferred。
4. **D4 接口契约**：macro_t/emit 输出不得改变；NWISA sideband 映射；D4 ref
   allocator req/grant 对接 MMT manager；DBR bundle_pc/len 写 MMT。
5. **pcfifo 契约**：新 `ct_nwisa_bju_pcfifo` 端口/字段（Q4 列表）/深度≥32/
   创建≥2/pop≥3/读1/flush/cancel/bypass/满反压；pop 宽 record 无截断；创建源
   =宏元数据/预测 hint；默认 vendor pcfifo 不动。
6. **BJU 契约**：NWISA 臂输入（BIQ 视图+pcfifo 读）；direct/indirect/ret/call
   公式；byte 域全宽加；low2/FETCH_MISALIGNED、range-canonical token 映射；
   link_value 导出与 `link_we` 预留；guard 逻辑/物理 seam 预留；输出
   `{next_bundle_pc,taken,link_value,...}`；默认分支不动。
7. **NWISA BIQ 视图**：精确字段/宽度/语义/与 legacy 字段关系；默认 82-bit
   与 P2X/P2BX 不改；p2map 保留；IS/RF pipe2 集成 seam。
8. **ID/IR/IS/ROB 契约**：NWISA sideband 字段/位宽/端口（ifdef）；ROB entry
   不增几何，sideband 独立；PC 恢复公式/退休 3 槽 PC/异常 EPC 内部 byte PC；
   `IR_LENGTH`/`pc_offset` NWISA 禁用断言；默认路径不变。
9. **IFU splice/BFI**：vendor ifdef 实例化点/tap 信号表/way/位序/异常 beat/
   stall/redirect/对齐/tap 复核证据；RVC 路径 tie-off；BFI 语义归属；默认零
   改动；`bf_redirect_pc` 全宽 byte 来源与映射。
10. **预测契约**：hint-only；BTB/L0/ind-BTB target `PC_W`/bundle PC 索引；
    RAS 12/`PC_W`/push=pc+len/ret pop；BHT per-bundle guard 结果；pcfifo/BIQ
    hint 字段；disableable；默认不动。
11. **构建/中性门禁**：define 矩阵（default / shadow / NWISA standalone /
    NWISA C910）；ifdef 包裹含端口；token identity 5 配置 + default；baseline/
    floor/shadow/vendor/uisa/gen `--check`；新模块/写域清单。
12. **验证/golden/TB**：NWISA 单元 TB（BJU 边界/64-bit/token、pcfifo 压力、
    MMT/alloc、ROB PC 恢复、返回点、splice tap/BFI/BFI halt、sideband/BIQ）；
    D1–D4 回归；真实 splice 元数据冒烟；默认回归矩阵；FINAL 行格式（沿用
    `P2D-*` 先例）；不伪造/不声称未执行项。
13. **Lane/里程碑/交接**：P3-A/B/C/D 写域/依赖/顺序；M1–M6；Pass4/5/7 交接
    清单（MMT→isa_meta、sideband→Macro ROB、pcfifo/BJU→guard/link写回/
    cause 映射）；风险登记（§2.6）。

---

## 4. 附加问题/交接项（非阻塞）

1. **canonical/range 位级规则与 Sv39/Sv48/MMU 的最终联合定稿**：Pass3 冻结
   token 分类（`TGT_MISALIGNED`、`TGT_RANGE_CANON`；bare→FETCH_ACCESS、
   MMU-on→FETCH_PAGE），但具体 bit 规则（40-bit PC 符号扩展 vs Sv39 bit38
   规则）必须 Pass7/P3-A 用同一表冻结；Pass3 不得写死错误 cause。
2. **Pass5 物理写回/谓词 tag 宽度**：Pass3 预留 `link_vld/link_dst/link_value/
   link_we` 与 `guard_pred` 逻辑索引字段；Pass5 需给出物理 PRED tag/写回
   通路方案（参数化加法，不重排字段）。
3. **MMT 物理实现/时序**：Pass3 允许“共享冷表”或“每 ROB entry inline 镜像
   +表相等断言”两种实现；P3-C 需报告读端口/时序（3 退休槽 + BJU）并选定。
4. **预测 adapter 实现取舍**：Pass3 硬门允许 `pred_hint_en=0`；预测 target/
   RAS 宽化/接通可作 P3-B 里程碑内交付，但接口字段必须 P3-A 冻结，默认不动。
5. **D4/ID-IR 集成写域协调**：D4 已独立链；真实 C910 ID/IR 集成在本 Pass3
   增加 NWISA sideband/BIQ/MMT 接线与 ifdef mux，需在 P3-A 指定 top 文件单
   owner（vendor 改动跨 P3-B/P3-C 且保持默认零差异）。

---

## 5. 引用锚点

- `doc/arch/recon/pass3-recon.md` §0/§1/§2/§3/§4/§5/§6（Q1–Q13）/§7。
- `doc/arch/nwisa/decoder-arch-adjudication.md` #3/#4/#11/#13、§2.8.3、§8
  round-2；`core/rtl/NWISA-DECODER-CONTRACT.md` §6/§8/§10/§12（含 PIN-1..6）。
- `doc/arch/README.md` §7–§8；`doc/arch/uop-spec.md` §1/§5/§9。
- Pass2 冻结/中性先例：`INTEGRATION3-CONTRACT.md` §2、`INTEGRATION4-CONTRACT.md`
  §2/§8、`INTEGRATION5-CONTRACT.md` §0/§10、`P2D-UISA030-REPORT.md`、
  `P2D-B3-REPORT.md`；D2/D3/D4 报告 `NWDEC-*-REPORT.md`。
- Vendor 锚点见 recon §7.2/§7.3（未复核项 §7.4 由 P3-B 复核登记）。

---

## 6. Round-2 裁决补遗（P3-A STOP-A1..A11 + OQ-P3-1..12）

> 状态：**oracle round-2 裁决（2026-12-31）**；输入
> `core/rtl/P3-CONTRACT.md`（fe02032，§1–§13+附录）与
> `core/rtl/P3-A-NOTES.md`（I-01..I-20、STOP-A1..A11、OQ-P3-1..12）。
> 本节对 P3-A 契约回写具约束力；**取代本文第 1 轮冲突措辞**：
> (i) 第 1 轮 Q1/§2.3 把 `commit_kind` 列入 MMT/pcfifo/BIQ sideband 的
> 表述 → 以 A1/OQ-P3-1 为准（仅 `macro_t` 权威 + 可选 sideband 镜像，冻结
> schema 不加字段）；(ii) P3-A 契约 §6.1 `PCF_DEPTH>=32/建议 64` 与冻结
> sideband `pcfifo_id[4:0]` 冲突 → 以 A11 为准（Pass 3 v1 冻结 `PCF_DEPTH=32`）。
> 其余语义/边界/冻结约束不变。

### 6.1 STOP-A1..A11 裁决表（一行裁决 + 契约回写精确措辞）

| STOP | 裁决（一行） | 契约回写（精确措辞） |
|---|---|---|
| **A1** | **确认 P3-A 处置**：`commit_kind` 权威载体=`macro_t`（NWISA 恒 `GROUP=1`，每槽复制、egress 可见/断言）；per-µop sideband 可选镜像（须 == `macro_t`）；**MMT 99-bit core schema、pcfifo record、BIQ 81-bit 视图均不加 `commit_kind` 字段**；Pass 4 GROUP gating 从 `macro_t`/常量取得 | 改写 §3.1/§5.3/§13 STOP-A1：“`commit_kind[2:0]` 唯一权威=`macro_t.commit_kind`；Pass3 在 D4 egress 断言每个 NWISA macro_t==GROUP(1)；sideband 可选 3-bit 镜像（非必需，若实现须==macro_t）；冻结 MMT/isa_meta core、pcfifo entry/pop、BIQ 视图字段表**不新增** commit_kind（schema 冻结不变）；Pass4 GROUP 门控取 macro_t/常量 GROUP；未来若需非 GROUP NWISA 宏，另升 uISA/isa_meta 契约加法扩字段。” 并撤回第 1 轮相应措辞 |
| **A2** | **确认 64-bit MMT `bundle_pc` 存储**（与 `ISA_META_CORE_FIELDS` 同名同宽 64，非 `PC_W` 宽）；v1 由 `head_pc` **零扩展**写入（高 `64-PC_W` 位必须 0），读口切低 `PC_W` 位；`PC_W>40` 未来在同一字段高位有效、零重排 | §3.2/§2.1 明确：“MMT `bundle_pc[63:0]` 64-bit 冻结；Pass3 写 `{ {(64-PC_W){1'b0}}, head_pc[PC_W-1:0] }`（零扩展，非符号扩展）；读切片 `[PC_W-1:0]`；断言高 `64-PC_W` 位为 0（v1）；`PC_W` 参数 >40 时未来高位沿用同一字段，不重排 schema。” |
| **A3** | **批准 P3-C 加法式 D4 元数据端口主选**：`ct_nwisa_uop_map` 增 `trap_present` 输出；`ct_nwisa_uop_emit` 增 §4.2 `meta_wr_*` 观测端口；纯加法、旧输出/握手/计数/golden 语义不变；`trap_present = !illegal && !fetch_exc_vld && OR_{real ops}(syscall/ebreak)`（opcode 匹配表与 D1/D3 golden 同源单一事实源）；MMT manager 于 `meta_wr_en` 拍沿写 entry；备选镜像 DBQ 不采用 | §4.2 升为冻结主选并加约束：“map 新输出 `trap_present` 组合；仅 legal 且非 fetch-exc bundle 扫 COR `i<real_op_count` 的 O-opcode 匹配 syscall/ebreak 冻结表；`illegal/fetch_exc` 强制 0。emit 新输出 `meta_wr_en==load_cond`、`meta_wr_ref==meta_alloc_ref`、`meta_bundle_pc==head_pc`、`meta_bundle_len==head_len`、`meta_fmt==head_fmt`、`meta_cf_kind==m_macro_t.control_flow_kind`、`meta_trap_present==m_trap_present`；不改任何既有输出与 golden 期望；MMT manager 在 `meta_wr_en` 拍沿写入（PC 零扩展 64、余字段零填）；断言 `meta_wr_ref==pkt_macro_t.isa_meta_ref`、首 µop 发射前 MMT 已可读、`meta_wr_en` 仅当 `meta_alloc_gnt`。D4 TB 更新连线/re-run selfcheck。” 备选不采用；若必须避免改 D4 端口须另案 oracle，当前不批 |
| **A4** | **确认 STOP-A4 边界**：Pass 3 仅冻结 token 分类 + raw 暴露 + 可替换谓词接口；**最终 canonical 位级规则（40-bit 符号扩展 vs Sv39/Sv48 bit38）与 cause/mtval/CSR 表由 Pass 7 契约 lane 主笔、P3A 契约 owner 联签、在 Pass 7 实现前联合冻结**；Pass 3 不写死/不写 CSR；Pass3 TB 用可替换谓词表 | §7.2/§13 STOP-A4 增：“Pass3 必须导出 raw `tgt_raw[63:0]`、`tgt_impl_width=PC_W`、`tgt_hi[63:PC_W]`、`tgt_ok/tgt_misaligned/tgt_range_viol/tgt_canon_viol`、`bundle_pc/len/next_bundle_pc/link_value`、`mmu_en`、provisional `exc_class_fetch`（`TGT_MISALIGNED→3`，`TGT_RANGE_CANON→bare 1/MMU-on 2`）；canonical 谓词以参数化表/函数实现可整体替换；最终 bit 级谓词与 cause/mtval/CSR 表由 Pass7 契约 lane 主笔 + P3A 契约 owner 联签冻结（Pass7 实现前），冻结后以同一表重跑 P3 fault-token TB；Pass3 禁止不可替换硬编码最终 cause。” |
| **A5** | **强制确定性生成**：所有 vendor `ifdef NWISA_FRONTEND` 加法必须由 generator 产出、禁止手改受管文件；**单 owner = P3-C**；vendor_surgery 受管 IDU 文件纳入其 NWISA site family（或由 pristine→legacy 后串接 NWISA block stage），保 `--check --queue all` rc=0 且 byte-identical；vendor_surgery 未覆盖的 IFU/IU/RTU/cpu/ct_core 文件用同一 generator 扩展或 companion `nwisa_surgery.py`（同纳入硬门、`--check`）；P3-B/D 只提交 anchor/spec/generated 片段，不直接编辑 vendor 生成块 | §10.2/§12.1 改写：“`vendor_surgery.py`（P3-C 单 owner）承载 IDU 受管文件 NWISA additive site family（或在其生成阶段串接 NWISA block generator），`--check --queue all` 从 pristine 重生成（legacy+NWISA）逐字节一致；新增确定性 NWISA generator/queue（可同脚本 `--queue nwisa` 或 `core/generator/nwisa_surgery.py`，P3-C owner）覆盖 IFU/IU/RTU/`cpu/rtl/ct_core.v` 等未受管 vendor 文件并设 `--check`；所有 block `ifdef NWISA_FRONTEND`+DO-NOT-EDIT markers，anchor exact-once 匹配 pristine legacy 行（不得锚在 UISA_P2 生成行）；P3-B/D 向 P3-C 提交 anchors/specs，不得手改受管 vendor 文件；P3-E 将两 generator `--check`+NWISA block audit 列为硬门。” |
| **A6** | **确认 NWISA C910 define 集精确 = `{NWISA_FRONTEND, UISA_NWISA_PROFILE}`**；**不叠加** `UISA_SHADOW`、任何 `UISA_P2`/`P2B`/`P2C`/`P2D`（含 `_SWITCH`）；Pass 2 canonical 传输**不通过组合 `UISA_P2*` 进入 NWISA 构建**：NWISA 共享后端队列/ID/IR/IS/ROB 以 `NWISA_FRONTEND` 自有 sideband/视图/新模块接入；合法 `UISA_P2*` 构建仍仅属 RV64 回归矩阵；新增编译期互斥断言 | §10.1 增冻结规则：“NWISA C910 精确 defines = `NWISA_FRONTEND + UISA_NWISA_PROFILE`；**`NWISA_FRONTEND` × 任一 `UISA_P2*`/`UISA_P2*_SWITCH`/`UISA_SHADOW` 编译期互斥（error/断言）**；NWISA 构建不实例化/不依赖 vendor Pass2 canonical transport（`UISA_P2*` 仅 RV64 构建/回归）；NWISA 后端消费路径（Pass3 sideband/BIQ/pcfifo/MMT；Pass4/5+ 队列/RF NWISA 视图）一律在 `NWISA_FRONTEND` 分支内加法实现，不复用冻结 RV64 P2X/P2BX 视图；未来合并构建需新契约/升版，不在 Pass3。” |
| **A7** | **确认** recon §7.4 1–7 splice 信号假设由 **P3-B 真实 vendor 源码复核 + 定向 TB 证据**作为唯一 gate（M3/M4 签核前完成）；现在不需要 oracle 另行给出信号答案；若复核发现契约级接口/语义变更（非 tap 内部映射）须报 oracle + 契约升版；否则 P3-B 修正 tap 并入库 file:line 证据报告 | §8.2/§13 STOP-A7 明确：“P3-B 必须逐项复核 RECON §7.4 1–7（vpc 单位、h1..h8 位序/way、异常 beat/wmask、pc onehot、stall 映射、`offset_ind_br` 单位）并在报告附 file:line 证据+定向 TB；未复核不得签核 splice；假设在 tap 模块内修正即可，无需 oracle 裁决；若导致契约字段/语义更改，报 oracle 升版。” |
| **A8** | **确认分解**：D2 拥有 BFI/framer 异常 beat/halt/恢复语义；P3-B 拥有真实 C910 异常 beat/way/valid→canonical beat/wmask/vpc 转换与复核；P3-D（新）真实 splice TB 覆盖；Pass 7 最终 cause/mtval/CSR。**保守 `wmask=0000` 可接受为默认**，但 P3-B 必须验证 vendor bus-return 是否有可用部分掩码信息，并用 TB 证明真实 splice 下异常附着到正确 bundle PC/边界（line offset 0/4/8/12、mid-bundle、跨行、重定向、不泄露旧数据）；若保守导致错边界，必须修 tap 或提供精确部分 wmask/异常 PC 偏移后才准签核 | §8.2 item4/§8.3/§13 STOP-A8 改写：“默认保守 `wmask=0000` 可接受；P3-B 复核 vendor 异常 beat/部分 word 有效信息并按需细化；无论保守或精确，必须定向 TB 证明异常 PC 边界正确（line 偏移 0/4/8/12、mid-bundle、跨行、redirect、stale data 不泄漏）且 BFI 语义不变；否则阻断签核。D2 拥有 BFI halt/恢复语义；P3-D 复跑；Pass7 最终 cause 映射。” |
| **A9** | **接受 lane 命名重映射**：P3-A 契约；P3-B IFU splice/BFI/redirect/pred；P3-C MMT/sideband/ID-IR-IS-ROB/BIQ/top/generator；P3-D pcfifo/BJU/IU；P3-E 验证/CI 收口（旧 ADJ §2.7 名映射：旧 P3-B pcfifo/BJU→新 P3-D；旧 P3-D 验证→新 P3-E；新 P3-C 吸收 MMT/sideband/BIQ/top/generator；IFU/pred 保留新 P3-B）。功能/写域/单 owner/验收不变，§12 为准 | §12 冻结当前命名并删“若 oracle 坚持原名可...”可选措辞；附录映射表记录旧→新；ADJ §2.7 名称按此映射解释，无功能变化 |
| **A10** | **确认 `guard_pred[4:0]` 逻辑谓词索引 p0..p31**（`pred_src.idx` 低 5 位；guard p0/无 guard 规范化 `guard_vld=0`、guard_pred 不使用；idx≥32 违例）；**`pred_hint[1:0]`：bit0=guard 结果预测 hint（== pcfifo `bht_pred` 相等断言），bit1 Pass3 必须 0（断言）**；Pass5 物理 PRED tag 用参数化加法扩展字段（`PRED_TAG_W`/新 field），保留逻辑字段语义/顺序、不重排 81-bit 视图；Pass3 不预留更宽槽位 | §7.1/§6.2/§13 STOP-A10 明确位义/断言；pcfifo `bht_pred` == BIQ `pred_hint[0]`；`pred_hint[1]==0` 断言；`guard_vld/guard_pred` canonical 规则；Pass5 seam 表述保留 |
| **A11** | ① **MMT depth/idx**：确认默认 64、参数范围 32..255、`isa_meta_ref[7:0]` 0 无效/1..255 有效、表深上限 255（8-bit 硬顶；在飞宏满则反压，>255 须未来升版）；推荐 32/64/128 二的幂。② **修正 pcfifo 参数**：Pass3 v1 **冻结 `PCF_DEPTH=32`, `PCF_ID_W=5`**（sideband `pcfifo_id[4:0]` 5-bit 冻结）；`PCF_DEPTH>32` 不支持（若未来 >32 须把 sideband `pcfifo_id` 宽度参数化并升版）；`chk_idx[24:0]` 保留；`macro_ref[7:0]==isa_meta_ref` 同源断言。③ **MMT 读口实现**：保留 P3-C 实现自由（共享冷表多口或 per-ROB inline 镜像+相等断言），不设 oracle 预设；逻辑端口 3 退休槽+1 BJU/commit 每拍最多 4 冷读、写 1 口；P3-C 在 M4 前报告选择/时序/面积并证明镜像一致。④ **flush ref 释放**：由**中心化 MMT allocator/manager** 负责；正常释放 = ROB/RTU last-piece retire；**flush/cancel 同一 canonical NWISA flush 输入 allocator，当拍/边沿原子释放全部已分配未释放 ref（含 D4 exp/queue/DBQ、ID/IR/IS 队列、ROB 在飞）并清 sideband valid**；禁止仅依赖 ROB 逐条枚举；flush 优先、flush 拍禁 alloc；断言无泄漏/无重复/无未分配释放/重用前重写；Pass4 替换正常释放源，中心化接口不变 | §3.2/§5.2/§6.1/§13 STOP-A11 改写：① 添加 MMT_DEPTH/ref 硬顶/反压与推荐值；② `ct_nwisa_bju_pcfifo` 参数范围改为 **`PCF_DEPTH=32`（Pass3 固定；`PCF_ID_W=5`）**，删“32/64 均可”，并注 >32 需 sideband 宽度参数化/升版；③ 保留实现自由但加逻辑端口数与 M4 报告义务；④ 改写 flush 释放为“中心化 allocator 原子清全部 allocated set（含 frontend 未入 ROB refs）+ 正常 last-piece retire 释放；flush 输入来自 canonical NWISA flush；assert 0 live after flush、无未分配释放/重复释放、flush 拍无 alloc/write；Pass4 仅替换正常释放源。” 删 OQ-P3-12 原“仅 last-piece retire+flush 组合”之宽松读法 |

### 6.2 OQ-P3-1..12 裁决表（对应关系/补充）

| OQ | 裁决 |
|---|---|
| **OQ-P3-1** | = A1：确认 `macro_t` 权威 + 可选 sideband 镜像、冻结 MMT/pcfifo/BIQ 不加字段；无需 Pass4 前扩字段（NWISA 恒 GROUP=1）；撤回第1轮“MMT/pcfifo/BIQ sideband 均带 commit_kind”措辞。 |
| **OQ-P3-2** | = A2：确认 MMT `bundle_pc` 64-bit（isa_meta core 同宽同序），v1 低 PC_W 有效、高零扩展；任务书 `PC_W` 表述以 isa_meta 64 为准。 |
| **OQ-P3-3** | = A3：批准 `ct_nwisa_uop_map` `trap_present` + `ct_nwisa_uop_emit` `meta_wr_*` 加法观测端口（旧输出/golden 语义不变）；备选镜像 DBQ 不采用；`trap_present` 仅 legal 非 fetch-exc 扫描；MMT 于 `meta_wr_en` 沿写、首 µop 发射前可读。 |
| **OQ-P3-4** | = A4：Pass3 接受 provisional 谓词+可替换表+不写 CSR；最终位级 canonical（40-bit vs Sv39/Sv48 bit38）与 cause/mtval/CSR 表由 Pass7 主笔 + P3A owner 联签在 Pass7 实现前冻结；Pass3 导出 raw/token/可替换谓词全套。 |
| **OQ-P3-5** | = A5：必须是确定性生成；受管 IDU 文件扩展 vendor_surgery（或串接 NWISA stage）使 `--check --queue all` rc=0；未受管 vendor 文件另建/扩展同一 generator `--check`；单 owner P3-C；P3-B/D 提交 anchors/specs；不得手改；P3-E 双检查+block audit 硬门。 |
| **OQ-P3-6** | = A6：确认精确 define 集 `{NWISA_FRONTEND,UISA_NWISA_PROFILE}`；**增加 `NWISA_FRONTEND` × `UISA_P2*`（含 `_SWITCH`）/`UISA_SHADOW` 编译期互斥**；NWISA 后端路径在 NWISA_FRONTEND 分支加法实现（Pass3 sideband/MMT/BIQ/pcfifo；Pass4/5 新 NWISA 队列/RF 视图），不组合 RV64 Pass2 selects；`UISA_P2*` 仅 RV64 回归。 |
| **OQ-P3-7** | = A9：接受新 lane 命名 P3-B/C/D/E（映射表入 §12/附录）；保留功能/写域/单 owner。 |
| **OQ-P3-8** | = A10：确认 `pred_hint[1:0]` bit0=guard 结果 hint（==bht_pred）、bit1 保留强制 0；`guard_pred[4:0]` 逻辑 p0..p31；Pass5 物理 tag 参数化加法，无需现在更宽占位。 |
| **OQ-P3-9** | = A8：保守 `wmask=0000` 可默认接受；P3-B 需复核 vendor 可用掩码信息并用真实 splice TB 证明异常 PC/边界正确；错误则必须修 tap/给精确掩码；D2 语义 owner、P3-D 测试、Pass7 最终 cause。 |
| **OQ-P3-10** | = A11①②：确认 MMT_DEPTH 默认 64/范围 32..255/ref 1..255；**pcfifo `PCF_DEPTH=32`、`PCF_ID_W=5` 固定（v1）**；`chk_idx[24:0]` 保留；`macro_ref[7:0]==isa_meta_ref` 同源。 |
| **OQ-P3-11** | **确认 Pass3 占位异常 MMT `exception_class/exception_valid` 等保持 0 预填**；`macro_t.exception_class/valid` 是 illegal/fetch 占位的权威；消费者/真实 splice 冒烟读 macro_t 而非 MMT exception；Pass4 原地补全 MMT；Pass3 不偏离 Q3 零填清单（不得同步写 MMT exception）。另：MMT `fault_slot` 亦零填；每 µop `fault_slot` 走 sideband。 |
| **OQ-P3-12** | = A11④：**纠正为“中心化 MMT allocator 在 flush/cancel 当拍/边沿原子释放全部已分配未释放 refs（含 frontend/DBQ/egress/ID-IS-queue/ROB 在飞），清 sideband valid；正常释放为 last-piece retire；flush 拍禁 alloc/write；Pass4 仅换正常释放源”**；不再接受“仅 last-piece retire+flush 组合”的宽松实现（会漏 D4/队列里未入 ROB 的 ref）。 |

### 6.3 新增 surfaced 问题与补充回写（不阻塞，但须契约升版前落文）

1. **pcfifo 创建/id 时序与带宽（A11 连带，契约 §3.3/§6.1/§6.3 需补）**：
   `nwisa_sb_id[4×26]` 在 ID→IR 已含 `pcfifo_vld/id[4:0]`，但契约 §6.1 写
   “create 源=ID/IS dispatch 侧”。裁决要求 **CF 宏的 pcfifo 条目创建与 id
   分配必须在 NWISA 宏形成/egress 首 µop 发射前完成**（先于 ID→IR sideband
   写出），使 ID→IR 的 `pcfifo_id` 即为最终值；IS/ROB 不得事后改写该字段。
   pcfifo create 带宽 **2/拍**对 egress 可能从 DBQ 突发打包 >2 个 CF 小 bundle
   （4 槽跨 bundle）不足：**以 `create_ready` 反压 gating CF 宏发射/包构建**
   （同拍最多接受 2 个 CF create，其余留队列/拆包，不丢不重）；非 CF 宏不占
   pcfifo 条目；持续吞吐受 128b/拍取指上限（≤2 个 64b bundle/拍）匹配。写入
   §5.1/§6.1/§6.3：id 在宏形成/egress 分配；`pcfifo_vld/id` 在 ID→IR 已有效
   并与 create 输出 `create_idx` 相等断言；CF macro emission gated by create_ready；
   `pcfifo_id` sideband 宽度固定 5-bit（与 PCF_DEPTH=32 一致）。
2. **A3 tap 细节补写**：`meta_wr_en` 拍写入 MMT 与首 µop 发射的先后断言
   （MMT 写发生在 load_cond 时钟沿；首 µop 最早下一拍由 egress packet 输出），
   `meta_wr_ref == pkt_macro_t.isa_meta_ref`（首槽）；`meta_cf_kind` 取
   `m_macro_t.control_flow_kind`；`meta_trap_present=0` for `illegal/fetch_exc`；
   高位零扩展 64。
3. **A5 generator 约束补写**：NWISA block anchors 必须匹配 pristine legacy
   行；不得依赖 `UISA_P2*` 生成行（NWISA 构建不定义它们）；生成检查输出
   `NWDEC_P3_NWISA_SURGERY`/token identity 证据行纳入 P3-E 硬门。
4. **A6 后端交接说明**：Pass4/5 若在 NWISA 构建中需要队列/RF 消费 NWISA
   uop，必须设计 `NWISA_FRONTEND` 专属视图/端口/分支（不得启用 `UISA_P2*`
   复用 RV64 57/84-bit 冻结载荷）；此约束写入 §12 Pass4/5 交接清单，避免
   未来以“组合 define”方式返工。
5. **A11 MMT 镜像等价断言**：若 P3-C 选择 per-ROB inline 镜像，镜像字段
   （bundle_pc/len/cf_kind）与共享 MMT 在写拍/读拍逐位断言，flush 释放
   以共享 allocator allocated-set 为准（不依赖镜像存在）；报告需含读口
   数量/时序粗评。

### 6.4 P3-A 契约回写清单（按章节）

1. §2.1/§3.2：A2 64-bit PC 零扩展/高零断言；A1 commit_kind 措辞改写；
   A11 MMT depth/ref 上限/释放中心化；A11 读口实现自由+报告。
2. §3.3/§5.1/§6.1/§6.3：A11 pcfifo `PCF_DEPTH=32/PCF_ID_W=5` 修正；
   §6.3 新增 A11 pcfifo 创建/id 时序/反压门槛（6.3-1）。
3. §4.2：A3 冻结加法 D4 tap 端口 + `trap_present` 定义/优先级 + MMT
   写沿/首 µop 断言；备选否决。
4. §7.1/§7.2：A10 pred_hint/guard_pred 断言；A4 raw/token/可替换谓词边界
   与 Pass7 联签 owner；A8 conservative wmask 规则引用。
5. §8.2/§8.3：A7 tap 复核硬门；A8 保守 wmask+异常 PC TB 门；A5 所有
   vendor 触达经 generator。
6. §10.1/§10.2：A6 精确 define 集 + `NWISA_FRONTEND × UISA_P2*/UISA_SHADOW`
   编译期互斥 + NWISA 后端路径声明；A5 vendor_surgery/NWISA generator
   单 owner/双 check/anchors pristine 约束。
7. §12：A9 冻结 P3-B/C/D/E 命名与映射表（删原名可选）；A6 Pass4/5 交接
   声明；A5 单 owner 保持。
8. §13.3：A1..A11 全部标 closed/resolved（写明按本文回写；不保留 STOP 阻断）；
   OQ-P3-1..12 裁决并入正文；新增 6.3-1 pcfifo id/创建时序条款。
9. §11/P3-E：FINAL 行/门新增 NWISA surgery check 与 pcfifo create gating
   覆盖（M4 前 MMT 读口选择报告；A3 D4 tap 断言）；其余门不变。

> 回写后 `core/rtl/P3-CONTRACT.md` 升版（v1.1 或按既有流程），P3-A-NOTES
> STOP 表标注 resolved；本文与契约冲突处以本节 round-2 为准。
