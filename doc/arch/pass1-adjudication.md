# Pass 1 裁决备忘录 — A1/A2 编码冲突对账（2026-12-29）

> lane A1（adapter）与 A2（golden）返回后，对契约灰色地带的冲突临时编码做
> 一次性裁决。本文件是**双方修复的唯一权威依据**。修复后 GOLDEN.md §4 与
> ADAPTER-PORTS.md §4 必须收敛为同一套编码（引用本文件而非各自重述）。

## A. spec 变更（已入 core/generator/uisa_spec.py + 重新生成 uisa_defs.v）

- FN 新增：`ROTR=0x23`（INT_SHIFT）、`FF0=0x15`、`SWAP=0x14`（INT_ALU）。
- `attributes` 8→**12 bit**；LUOP_WIDTH 158→**162**。
- attributes 位分配（规范见 uisa_spec.py 注释）：
  `[3:0]=cond`，`[4]=aq/cache_share`，`[5]=rl/cache_flush`，`[6]=ur_zext`，
  `[7]=UNSUPPORTED`，`[8]=cache_mmu`，`[11:9]` 保留。
  ⚠ 原 UNSUPPORTED=[0] 与 cond LSB 冲突（真 bug），移至 [7]。

## B. 逐条裁决

1. **CSR 打包**：`imm[11:0]=csr地址`、`imm[16:12]=zimm`（零扩展）、高位 0。
   采 golden 方案；adapter 的 `ext_func[4:0]=zimm`/`ext_func[5]` **废除**。
   CSR 变体区分（reg vs imm form）已隐含于 function_id（CSR_RW/RS/RC 不区分
   imm——❗修正：imm form 用 `attributes[9]=1` 标记，`attributes` [11:9] 原为
   保留，现 [9]=CSR_IMM。）执行侧按 attributes[9] 选择 src0 vs zimm。
   imm form 时 `src0`（rs1 字段）语义 = zimm 载体，**仍按 opcode 字段正常输出**
   （执行侧忽略）。
2. **FENCE**：`imm=(fm<<8)|(pred<<4)|succ`、`imm_kind=INLINE`（golden 方案）；
   adapter 的 ext_func fence 打包**废除**。
3. **SFENCE.VMA**：`src0=rs1`、`src1=rs2` 按 opcode 字段如实输出（valid=1，
   x0 亦然）；无 ext_func 打包。两侧统一。
4. **EXT/EXTU**：`imm[5:0]=lsb(op[25:20])`、`imm[11:6]=width-1`（零扩展），
   `imm_kind=INLINE`。两侧当前均丢 lsb（golden 仅 width-1、adapter 同），
   **均需修复**。宽度语义：`msb-lsb`（T-Head manual 宽度-1 语义，与 legacy
   pipe0 `ext_offset` 一致）。
5. **mveqz/mvnez 操作数序**：采 golden：`src0=rs1(数据)`、`src1=rs2(条件)`、
   `src2=rd(旧值)`、`dst=rd`。adapter 修复。
6. **SRRI/SRRIW**：`INT_SHIFT/ROTR`（ROTRW 用词形式 result_mode=W32 表达，
   同 FN ROTR）。废除 LSR+ext_func 变体。FF0 → `INT_ALU/FF0`。
7. **mul-acc 家族**：维持 `INT_MUL/MUL|MULW + ext_func[3:0]`
   （1=MULA..6=MULSH），`src2=rd(旧值)`。两侧已一致。
8. **CACHEOP/SYNC 子操作**：`ext_func[10:0]=opcode[25:15]` 原样（adapter
   方案，无损零维护）；golden 的 `(family<<12)|(op<<8)|(mode<<4)` 重打包**废除**。
9. **ATOMIC（raw AMO 表示）**：`op_class=ATOMIC`，function=ALU 语义
   （amoswap→SWAP、amoadd→ADD…amomaxu→MAXU），`attributes[4/5]=aq/rl`。
   raw LR→`LOAD/LD_EXCL`、raw SC→`STORE_ADDR/ST_EXCL`。
   store 数据 src2；sc 的成功写回走 dst。split piece 表示见 §C。
10. **x0/pc_src/result_mode/operand_size**：两侧既有一致处不动；
    `pc_src=1` 覆盖 auipc/pseudo-auipc/全部跳转分支（含压缩与 split piece）。
11. **伪 auipc link piece（PSEUDO_AUIPC）**：`INT_ALU/ADD` + `pc_src=1` +
    `imm=4`（或 inst_len 对应值）、`imm_kind=INLINE`、dst=link 寄存器
    （opcode rd 字段，split 已重写）。与 special unit 行为（PC + sext20(未移位
    imm)）一致。两侧统一。
12. **HINT/非法**：维持 golden GOLDEN.md §3 表为权威；adapter 对齐。
13. **`srriw` 合法性**：采 **ID 表**（bit25 固定 0 才合法）——vendor-effective
    行为以 trap 判定为准；ID vs RF 通配差异记为 legacy quirk（白名单 c 类）。
    adapter 修复（当前跟 RF 通配）。golden 核对。
14. **T-Head pseudo min/max（含 word 形）**：raw 流中**非法**（ID 表无条目，
    与 vendor trap 行为一致）；仅在 `slot_role=AMO_ALU` 的合成 opcode 语境合法。
    adapter 修复（当前无条件合法）；golden 同。raw opcode 遇之 → illegal。
15. **vector**：两侧维持 vill 门控（契约有意偏离 vendor `x_vec_inst=0`）；
    Lane B monitor 不对 vector 指令做 op_class↔INST_TYPE 断言（白名单）。
    记为 contract-deviation，Pass 5+ 重审。
16. **memidx type2/type3 raw**：维持两侧现状（raw illegal；它们总被上游
    split）——A1 的 ports 分析已确认 type2/3 重写为普通 ALU+load/store piece，
    无独立 raw 通路。
17. **inst_type 宽度 [9:0]**（TYPE_WIDTH=10）采 adapter 实测。
18. **AMO_ALU 操作数**：split 合成 opcode 寄存器字段清零，adapter/golden 均
    按 opcode 译出零操作数——此为**已记录的 Pass 1 有损限制**（O2），
    差分两侧一致即可；真实操作数由 Lane B packer 从 IR 字 overlay
    （Pass 1 不验证 overlay 正确性，仅结构）。Pass 2 microcode 化后自然消解。

## C. slot_role 与 golden 的角色语义

- `slot_role` 编码采 ADAPTER-PORTS.md §3.2 表（0=NORMAL,1=PSEUDO_AUIPC,
  2=LINK_JMP,3=AMO_LR,4=AMO_SC,5=AMO_LOAD,6=AMO_ALU,7=AMO_STORE,
  8=FENCE_PIECE）为权威；golden `decode()` 增加 `role` 参数（默认 0）。
- 角色语义（两侧统一）：
  - AMO_LR → `LOAD/LD_EXCL`；AMO_LOAD → `LOAD/LD`；AMO_STORE → `STORE_ADDR/ST`；
    AMO_SC → `STORE_ADDR/ST_EXCL`（dst=成功标志寄存器）。
  - AMO_ALU → 按合成 opcode 正常译（操作数为 0，见 B18），role 仅作标记。
  - LINK_JMP → JAL/JALR 正常译但 `dst_vld=0`（link 已由 piece-0 写）。
  - FENCE_PIECE/PSEUDO_AUIPC → adapter/golden 在 role=0 时亦按 opcode 识别
    （幂等），角色仅强化语义。

## D. 已知限制登记（不阻塞 Pass 1）

- ISA_THEAD floor SKIP：汇编器缺 T-Head 助记符（rev/ff0/ff1/ext/lr*/sr*/
  lbib 系/flrw 系）。后续在 `ci/floor/preprocess_asm.py` 扩 .word 编码表
  （cache_op 已验证此路线可行）。
- floor ISA_FP 依赖 `.option arch,+zfh` hack；不影响 RTL 正确性结论。
- vector/FP 语义未验证（Pass 1 范围外）。
- vendor `x_vec_inst=0`：本快照向量全部非法（vendor 现实），与 vill 门控
  的 contract-deviation 已记录。

## E. 补充裁决（2026-12-29 第二轮，golden 修复观察点）

1. **AMO/LR/SC result_mode**：LR.w/AMO-load.w/ATOMIC.w（load 半）= `SEXT`
   （符号扩展语义，与 LW 一致）；SC.w = `NONE`（成功标志写回，无扩展）。
   adapter 的 W32 已修。注意 W32 与 SEXT 对 32-bit load 效果相同，取语义诚实者。
2. **aq/rl 属性**：split piece 与 raw 一致，均从 opcode bit 译出——adapter
   `amo_attrs` 已如此，两侧一致，无需改动。
3. **AMO_STORE/SC 布局**：STORE_ADDR + src2=数据 + SC dst=成功标志——adapter
   修复后已一致（golden 观察基于并发修复前的快照）。
4. **operand_size 零值默认原则**：无数据操作数语义的操作（BARRIER/FP/
   VECTOR-unsupported/SYSTEM 非 CSR/非法路径）`operand_size=B8`（编码零值）。
   CSR 形式、分支/跳转、ALU 保持机器宽度语义值。adapter 已修（v_opsz 归一化块）。
   原则动机：无意义字段取编码零值利于形式化与差分一致性。
5. mulah/mulsh `operand_size=B32`（两侧已收敛，确认）。

## F. 补充裁决（2026-12-29 第三轮，Lane A 首跑 5 簇）

Lane A full 首跑：844/181,549（0.46%），106 组 5 簇。逐簇裁决：

1. **CSR sidebands（769 向量）→ 采 adapter**：全部 CSR 形式（reg/imm）
   `privileged=1, serial_before=1, serial_after=1`。理由：CSR 写改变机器状态
   （fcsr/satp/…），C910 实际串行化处理；uniform 串行是保守正确的首阶模型。
   纯读优化（rs1=x0 的 csrrs/csrrc 免 serial_after）留作 Pass 2+ 优化问题，
   文档记录。**golden 修复**。
2. **c.jr/c.jalr imm_kind（59）→ 采 golden**：`INLINE + imm=0`。压缩规范化
   教义：c.jalr ≡ `jalr x1, 0(rs1)`，32-bit 等价形**有**立即数字段且值为 0；
   INLINE/NONE 区分应反映「语义上立即数存在性」而非编码字面。白名单提案
   否决（这是语义收敛点不是表示法差异）。**adapter 修复**。
3. **LINK_JMP piece（9）→ 采 golden**：保持 CALL/CALLR + cf_kind
   CALL/INDIRECT_CALL 不变，**仅** dst_vld=0。adapter 重写为 JMP/JMPR+INDIRECT_BR
   会丢失 RAS 预测提示（call/ret 栈推送），是性能语义损失而非纯形式差异。
   分裂的唯一目的 = 抑制重复 link 写。**adapter 修复**。
4. **T-Head tst result_mode（7）→ 采 golden ZEXT**：bit test 结果 0/1 无符号。
   **adapter 修复**。
5. **vset* 与 vill（3，非法路径）→ 采 golden**：`vill=1` 时 vsetvli/vsetivli/
   vsetvl **豁免**非法化（RISC-V  spec：vill 下仅 vset* 可执行以清除 vill），
   其余 vector 非法。两侧本就 contract-deviation 于 vendor（x_vec_inst=0），
   采 spec 行为为 canonical 以利未来向量配置。**adapter 修复**。
6. 文档勘误：pass1-contract.md §2.1 luop 宽度 157→161（[161:0]）；
   ADAPTER-PORTS.md §1 同。orchestrator/adapter 各修自家文档。

## G. 补充裁决（2026-12-29 第四轮，oracle Pass 1 门评审发现）

1. **CSR imm form 的 src0_vld 规则修正（语义危险修复）**：csrrwi/csrrsi/csrrci
   的 rs1 字段是 zimm 立即数而非寄存器读——`src0_vld` 必须为 **0**（原规则
   valid=1 + idx=zimm 会让 rename 制造虚假寄存器依赖）。zimm 仍携于
   `imm[16:12]`，`attributes[9]=CSR_IMM` 不变。adapter/golden 同步修，Lane A 重跑。
2. **TEMP_INT 通用规则**：寄存器字段 idx=32（RV 无 x32）**一律**译为
   `reg_class=TEMP_INT, idx=0`（temp 窗口 Pass 1 尺寸=1）。适用于所有
   src/dst/pred 操作数与所有指令形态（split 合成 addi、AMO pieces 等）。
   idx 33-63 保留。packer overlay 同样规则。FP/向量 temp（freg32/vreg32）
   Pass 1 不覆盖（FP 语义范围外），登记为已知缺口。
3. **AMO_STORE src2 修复（现役 bug）**：legacy split 中 amostore 的存储数据
   在 temp32（`ct_idu_id_split_long.v:1347-1348`）而非原 opcode rs2——但 opcode
   字段未重写，须由 packer 从 legacy IR 字 overlay。monitor 增强为
   逐字段 src/dst 比对（本可提前抓获）。overlay 机制在 Pass 1 内接受，
   Pass 2+/microcode 直接发射时消解。
4. **ATOMIC 澄清（spec 矛盾消除）**：raw AMO 的 ATOMIC 表示是**架构canonical
   表示**（测试与将来单 µop LSU 原子的目标形）；C910 实现路径永远走 split
   piece 展开。uop-spec §2 ATOMIC 注释修订：非「保留未用」而是「canonical
   架构表示 + 未来硬件选项」。
5. **pcall/rts both-true 问题登记**：legacy `x_pcall`/`x_rts` 是独立位且可同时
   为真（如 `jalr x1,0(x5)`）；cf_kind 单值无法完整表达。Pass 2 第二阶段
   （metadata cutover）必须定义派生表或 hint 属性位并验证——列为 Pass 2
   范围项而非现状修复。
6. **mon 的 SV `final` 块**：monitor 是 ifdef 门控纯验证组件，不入综合网表；
   作为「验证侧 SV 例外」文档化（D1 的精神是数据通路 Verilog-2001）。
7. **文档漂移修正**：uop-spec/pass1-contract 的 158bit/8bit attributes 陈旧
   表述改为引用 uisa_spec.py 为唯一事实源。
8. **vill deviation 的 monitor 盲区**：adapter 可对 vset* 报合法 VECTOR 而
   legacy 置 IR_ILLEGAL——monitor 增加显式 exception-path 分歧计数（不视同
   违例，但须可观测）。exception 通路 cutover 前必须重审 canonical vs vendor。
