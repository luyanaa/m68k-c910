# INTEGRATION3 契约：Pass 2b pipe0/pipe1（AIQ0/AIQ1）控制面 cutover

状态：**已冻结 v1.0（2026-12-29）+ 第三轮修订（§12）**。
本契约是 Pass 2b 的唯一接口事实源。Pass 2a（pipe2/BJU）已 signoff
（tag `pass2a-phase1-signoff`），其契约修订与 oracle 先例全部适用于本 pass，
不重复抄写，只引用 `INTEGRATION2-CONTRACT.md` §7。

## 0. 范围声明

**做**：pipe0/pipe1 的 RF 重译码输出面（eu_sel/func/imm/sel/mult_func/src1_imm）
从 opcode 依赖切换为 canonical 载荷供给；双模式构建（parallel/switch）；
逐队列载荷传输 + 双 mapper + 双 detector；穷举/变异/矩阵/trace 证据链。
**不做**：`ct_iu_special`/`ct_cp0_iui` 的 opcode 直接消费（见 §8 残留清单）；
BJU/pipe3-7；opcode 字段删除；legacy decoder 删除；AUIPC PID/pcfifo 路径
（已在载荷中，随 func cutover 自动解决）；时序签核（仿真项目，STA 另案）。

## 1. 切割面（oracle 终审事实）

| 输出 | pipe0 宽度 | pipe1 宽度 | 性质 |
|---|---|---|---|
| eu_sel | 4（one-hot ALU/DIV/SPECIAL/CP0） | 2（ALU/MULT） | 控制 |
| func | 5 | 5 | 控制 |
| imm | 6 | 6 | ALU 微控（仅 ADDSL[1:0]/EXT[5:0] 活） |
| sel | 21 | 21 | 控制（与队列位 ALU_SHORT 联合消歧） |
| mult_func | — | 8 | 控制（仅 eu_sel==MULT 活） |
| src1_imm | 64 | 64 | 操作数数据（选择器恒 one-hot，64'bx 分支死码） |

pipe0 附加输入 `expt_vld`（已是队列载荷位 AIQ0_EXPT_VLD）：覆盖 eu_sel/func/sel，
**不**影响 imm/src1_imm——mapper 必须复刻此精确覆盖语义。

## 2. 载荷布局（**已冻结 2026-12-29**）

单一共享 canonical superset 布局 `P2BX` 服务 AIQ0/AIQ1（oracle Q2 裁决）。
**`UISA_P2B_WIDTH = 84`**，位图（uisa_spec 单一事实源生成 `uisa_defs.v` 宏，
禁手改）：

| 位段 | 字段 | 说明 |
|---|---|---|
| [4:0] | op_class | INT_ALU/INT_SHIFT/INT_MUL/INT_DIV/BITFIELD/SYSTEM/FP/VECTOR |
| [12:5] | function_id | 含 2b 扩展：MOV=0x07, LI=0x16, VSETVLI/IVLI/VL=0xE0-E2, VMV_V_X/S_X=0xE3/E4 |
| [28:13] | ext_func | 全 16 bit 不剪枝（T-Head mul-acc 1..6 在 [2:0]；信息完备优先于 FF 成本） |
| [32:29] | operand_size | 含 fmv 宽度区分 B16/B32/B64 |
| [36:33] | result_mode | |
| [68:37] | imm | canonical 归一化立即数（LUI/AUIPC=移位语义值 {op31:12,12'b0}） |
| [70:69] | imm_kind | |
| [71] | pc_src | AUIPC/pseudo-AUIPC 判别要素之一 |
| [83:72] | attributes | |

判别式冻结：AUIPC ⇔ pc_src=1 & fn=ADD & imm[11:0]==0；pseudo-AUIPC ⇔
pc_src=1 & fn=ADD & imm∈{2,4}。c.mv=MOV(fn 0x07) vs add=ADD(0x00)；
c.li=LI(0x16) vs addi=ADD。fmv.* 由 op_class=FP+operand_size 区分。
vsetvli/vsetivli/vsetvl/vmv 由 VECTOR fn 0xE0-0xE4 区分。

## 3. 传输契约（沿用 Pass 2a 模式，模板化生成）

- sibling ifdef 载荷总线/寄存器，与 legacy AIQx 字同 enable/select/clock，
  物理独立；legacy 字布局一字节不动；载荷不进任何控制逻辑。
- 链路：packer shadow_luop → IR 流水 sibling → IS staging（pipe_entry 同构物）
  → is_dp 4→2 create mux（跟随 `ctrl_dp_is_dis_aiqX_createY_sel`，**不是** BIQ
  选择信号）→ AIQ0/AIQ1 8 entry（create0/1 双口、create0-only bypass）
  → 8:1 issue read mux → RF staging reg。
- AIQ0/AIQ1 仲裁复杂度（DLB/跨队优先级）不改变传输同构性：载荷 mux 只跟随
  与 legacy 相同的选择网络。
- **模板化生成为硬约束**（oracle Q5）：Python 生成器解析 legacy anchor
  （entry create/readmux/实例端口/is_dp 选择/rf 寄存器），机械生成 sibling
  接线 + pairing 断言；幂等 `--check` 再生成 diff 为零；anchor 缺失/重复即失败；
  生成块标 DO-NOT-EDIT；default 净表逐位一致为硬门；mapper 表与 uisa_defs
  视图宏同源于 uisa_spec。
- pairing 证据每队列聚合单行 FINAL（禁 per-instance），格式沿用
  `UISA_P2PAIR FINAL site=<name> count=<n> errors=<n>`。

## 4. 等价语义（oracle Q4 终审：consumer-live 掩蔽）

1. `src1_imm` 默认 64'bx **不可达**（五选择器对任意字恒 one-hot）——无 legacy
   X 不关心位；mapper 内部 default 必须是已知 0/1。4 态检查：iverilog mapper
   级 X 检查 + detector unknown-payload 检查（Pass 2a 先例）。
2. 比对域 = 消费者活位：
   - src1_imm：仅当 `!AIQx_SRC1_VLD`（或 AUIPC/pseudo special_imm 路径）比对，
     按 function 活宽（LUI [19:0]、CLI/移位 [5:0]/word [4:0]、TST [5:0]、
     EXT [11:0]、adder/logic 全 64；证据 `ct_iu_alu.v:496-512,585-685,703-705,742-760`）。
   - imm[5:0]：仅 ADDSL（[1:0]）与 EXT/EXTU（全 6）。
   - mult_func：仅 eu_sel==MULT（其余是 ungated 原始逻辑，canonical 不可推
     也不需推——死位）。
   - eu_sel/func/sel：全宽逐位（含 expt_vld=1 覆盖情形）。
3. 活位比对一律 `!==`（X 计违例）；掩蔽计数单独上报，禁静默盲区；
   mutation 必须展示活位翻转违例、死位翻转而否。
4. 压缩别名分歧接受表（Pass 2a §4.2a 先例的 2b 版）：pipe0 c.ebreak vs pipe1
   c.add 10-bit 过匹配等——冻结时逐条列表。

## 5. 双 mapper + 双 detector

- 两个生成 mapper（pipe0 版含 expt_vld 覆盖输入、SPECIAL/CP0/DIV/AUIPC 行；
  pipe1 版含 mult_func、MULT 行），同源于一张表/spec。
- 跨 pipe 不可达类 → type_viol + 安全零输出。
- detector 位置同 2a 先例：RF decoder 输出边界，比对 mux 后终值；
  strobe = ctrl_rf_pipeX_inst_vld（含 launch-fail 尝试，不得收紧为 pipedown）；
  flush 组合掩蔽不复位；compare_count 语义注记沿用。
- mux 在 detector 比对点上游；switch 构建 mux 切 µop 路径。

## 6. 证明架构（oracle Q6 终审：因式分解穷举）

1. 16-bit 全域：2^16 × expt_vld（pipe0）——压缩别名/保留模式全覆盖。
2. 32-bit 控制：2^15 V={op[31:25],op[14:12],op[6:2]} × op[1:0]=11 × expt_vld；
   mult_func 7 依赖位 ⊆ V；其余位不变性检查或静态读集证明。
3. 32-bit imm[5:0]：V × op[24:20] = 2^20。
4. 32-bit src1_imm：sel0 2 opcodes × 2^20 高位立即数；sel1 每立即数形态
   2^12 op[31:20] 全枚举。
5. 合成/语境语料：pseudo-AUIPC、AMO 伪 min/max、fence 重写、fs/frm/vill/
   cskyee 语境变体、canonical-ILLEGAL-but-legacy-defined 行；+ 1-2M 约束随机
   全字（仅验证依赖审计，非主证明）。
6. mapper 全域 fuzz：canonical 载荷笛卡尔采样 → 无 X/latch、确定性 default、
   golden 语料的每个产出载荷都被分类（无静默 default）。
7. mutation：载荷/控制/imm/src1_imm 活位翻转必违例；死位翻转必不违例。

## 7. 矩阵与 trace（沿用 Pass 2a 设施）

- 构建：default / p2b-parallel / p2b-switch（define 名 PENDING：建议
  `UISA_P2B`/`UISA_P2B_SWITCH`，与 2a 的 `UISA_P2` 并存组合——2a+2b 联合
  构建矩阵在 2b 落地时必须四种pipe组合可编译）。
- 用例：floor 7 + baseline 2 + p2a 4 + 新增 ALU 压力用例（整数全形态、
  mul/div 风暴、AIQ 填充/replay、DLB 跨队压力、c.mv/c.li/fmv/vset 覆盖）。
- trace 比对：legacy-vs-switch 退休流逐条一致（run_trace_cmp 扩展 pipe0/1 构建）。

## 8. opcode 残留清单（oracle Q3 终审：本 pass 显式不切）

| 消费者 | 用途 | 证据 |
|---|---|---|
| ct_iu_special | vsetvl 配置字段 opcode[26:20]/[19:15] | ct_iu_special.v:312,373-386 |
| ct_iu_special | mtval[31:0] = 原始指令（架构必需） | ct_iu_special.v:636-640 |
| ct_cp0_iui | CSR 地址 [31:20]/uimm [19:15]/mtval | ct_cp0_iui.v:763,793-797,1431,1563 |

mtval 架构上**永远**需要原始指令字——queue opcode 字段在终态也可能以
isa_meta 形式存续；vset 配置留待 canonical-vset 扩展的后续 pass。
S5 自包含性证明范围 = RF decoder 面（pipe1 可端到端，pipe0 除上述残留）。

## 9. 冻结前置条件（oracle NO-GO 解除清单）

1. ☑ canonical 扩展 lane 完成 @00d229b：MOV 0x07/LI 0x16/fmv 宽度/VSET+VMV
   0xE0-E4；lanea 181,549 零 mismatch + shadow 5/5 + p2 全矩阵 + p2map/mutation
   全绿；监视器豁免计数逐例不变（行为中性证实）。
2. ☑ §2 位图冻结（84 bit）；§7 define 命名冻结：`UISA_P2B`（parallel）、
   `UISA_P2B_SWITCH`（switch），与 `UISA_P2`/`UISA_P2_SWITCH` 正交可组合。
3. ☑ 生成器机制验证超额完成：58 站点字节级复现 Pass 2a 全部 BIQ 手术
   （--check exit 0，orchestrator 独立复验同结果）；aiq0/aiq1 参数化已预留。
4. ☑ 静态读集方法裁决：经验性不变量扰动（穷举框架内固定 V 扰动非 V 位，
   输出不得变）+ casez 模式位宽脚本审计双轨；不依赖形式工具。

**契约冻结 v1.0（2026-12-29）**——§2/§7 位图与命名自此冻结；
§4 掩蔽表细节与 §6 证明清单由 B2 lane 实现中填充精确行号，冻结语义不变。

## 10. lane 划分（冻结后 dispatch）

- **GEN lane**：模板化生成器（vendor 手术 + uisa_spec 视图宏 + mapper 表
  单一事实源）。
- **B1 结构 lane**：AIQ0/AIQ1 双队列载荷传输（生成器产出物应用 + 手工程度
  最小的 anchor 补丁 + pairing 证据）。
- **B2 译码面 lane**：双 mapper + 双 detector + 因式分解穷举 + mutation。
- **B3 验证 lane**：压力用例 + 矩阵扩展 + trace 比对。
依赖：GEN 首件 → B1/B2 并行（接口 = 冻结位图）→ B3 收口。

## 11. 模块端口冻结（B1/B2 并行接口契约）

### ct_idu_uop_p0map.v / ct_idu_uop_p1map.v（B2 撰，core/rtl）

```
module ct_idu_uop_p0map(
  input  [83:0] p2bx,          // canonical payload view (§2)
  input         expt_vld,      // AIQ0_EXPT_VLD queue bit (legacy-carried)
  output [3:0]  eu_sel,        // one-hot ALU/DIV/SPECIAL/CP0
  output [4:0]  func,
  output [5:0]  imm,           // ALU microcontrol (addsl/ext)
  output [20:0] sel,
  output [63:0] src1_imm,
  output        type_viol      // payload class not pipe0-reachable
);
module ct_idu_uop_p1map(
  input  [83:0] p2bx,
  output [1:0]  eu_sel,        // ALU/MULT (no expt input on pipe1)
  output [4:0]  func,
  output [5:0]  imm,
  output [7:0]  mult_func,
  output [20:0] sel,
  output [63:0] src1_imm,
  output        type_viol
);
```

### ct_idu_uop_p0det.v / ct_idu_uop_p1det.v（B2 撰）

```
module ct_idu_uop_p0det(
  input clk, input cpurst_b, input flush, input issue_vld,
  input         src1_vld,     // AIQ0_SRC1_VLD (operand-routing, live-mask input)
  input         expt_vld,
  input  [3:0]  legacy_eu_sel, input [4:0] legacy_func, input [5:0] legacy_imm,
  input  [20:0] legacy_sel,    input [63:0] legacy_src1_imm,
  input  [3:0]  uop_eu_sel,    input [4:0] uop_func,    input [5:0] uop_imm,
  input  [20:0] uop_sel,       input [63:0] uop_src1_imm,
  input  [3:0]  final_eu_sel,  input [4:0] final_func,  input [5:0] final_imm,
  input  [20:0] final_sel,     input [63:0] final_src1_imm,
  input         type_viol,
  output [31:0] error_count,   output [31:0] compare_count
);
```
p1det 同构（eu_sel[1:0]、加 mult_func[7:0] 三路、无 expt_vld）。
比对语义：consumer-live 掩蔽（§4）在 detector 内实现，活位 `!==`，
掩蔽位独立计数上报；FINAL 行格式 `UISA_P2BDET FINAL pipe=<0|1> compares=
<n> errors=<n> type_viol=<n> masked=<n>`；多实例聚合规则同 2a（SUM）。
mux 在 detector 比对点上游、RF decoder 输出边界（2a 先例）；switch 构建
mux 选择 µop 路径驱动下游。BJU 式 func/offset 命名不存在——本 pass 直接
暴露五/六路输出。

### vendor 实例化（B1 撰，生成器产出）

rf_dp 中 pipe0/pipe1 各：mapper 实例 + mux + detector 实例 + RF staging
sibling 寄存器；is_aiq0/aiq1(+entry) 载荷传输；is_dp dispatch 投影与 create
mux sibling；ct_idu_top 投影切片连线。全部 `ifdef UISA_P2B` 门控、生成器
锚点插入、DO-NOT-EDIT 标记。


## 12. 第三轮修订（2026-12-29，B2 实现证据固化）

1. **consumer-live 掩蔽表精化**（§4 的实施细化，证据 `INTEGRATION3-B2-NOTES.md` §2/§4）：
   - `eu_sel/func/sel`：每 cmp_en 周期全宽比对（含 expt 覆盖）。
   - `mult_func`：仅 legacy_eu_sel==MULT。
   - `imm[5:0]`：仅 EXT/EXTU（sel==SHIFTER_EXT 0x200，全 6 bit）与 ADDSL（[1:0]）。
   - `src1_imm`：(a) SPECIAL AUIPC/pseudo 路径即使 src1_vld 也比对；或
     (b) !src1_vld 且 ALU 消费者实际使用 src1_data（adder/logic/LUI/CLI/
     移位/ROTR/EXT/TST 按形宽 [63:0]/[19:0]/[5:0]/[4:0]/[11:0]）。
     明确掩蔽：MISC_MV、unary 字节/位操作、FMV、CP0/CSR（用 src0）、
     SPECIAL NOP/TRAP/VSET、post-expt 覆盖输出。
   - expt_vld=1 时 mapper 保持 imm/src1_imm 逐位不变（独立验证）；
     detector 的 src1_imm 掩蔽仅因强制输出路径不消费。
2. **form_cov 位图**（detector 内部寄存器，LSB-first）：精确掩码
   p0=`0x03fe_ffff`、p1=`0x02c1_7fff`（保留位/跨 pipe 位恒 0）；
   mutation 套件验证 exact-match。harness 可选读取（B3 门预留）。
3. **accepted-divergence 表 A1-A7** 冻结于 `INTEGRATION3-B2-NOTES.md` §4
   （malformed pseudo-AUIPC、canonical-ILLEGAL vs legacy-defined 行、
   16-bit 别名过匹配、32-bit 非 V 合法性约束、死 src1_imm 形态、
   vsetivli→SPECIAL/NOP 一致默认、跨 pipe type_viol/安全零策略）——
   与 2a §4.2a 同法理的 2b 版本。
4. B1/B2/B3 接缝确认：detector src1_vld/expt_vld/legacy/uop/final 总线
   接线符合 §11（rf_dp 实例化抽验通过）。

## 13. oracle 实施评审裁决记录（2026-12-30，signoff 前）

评审结论：整体 APPROVE，无重设计需求；两项 blocking、若干 post-signoff 项。

**Blocking-1（修复中）**：HINT 压缩形态（`c.add x0, rs2≠x0` 等）触发 detector
src1_imm 假阳性——hardware src1_vld=0 解锁比对，但 canonical 载荷无寄存器号字段，
mapper 结构上无法复现 legacy 的 sext(rs2-field) 值。裁决修复：detector 掩蔽扩展
`dst_vld`（dst_vld=0 时 ALU 结果无架构写，src1 值恒死）。证据：
ct_idu_id_decd.v:1131-1138 / ct_idu_rf_pipe0_decd.v:73-115。
**Blocking-2（修复中）**：expt_vld=1 集成路径无真实 workload 覆盖（p2b 全部用例
设计性无异常）——增加 exception 类用例进 signoff 矩阵+trace。
**Post-signoff 项**：driver_audit 扩展 procedural/port 驱动审计；form_cov 分层读取
或移除误导字段；P2X 归并到 P2BX（待 2a 编辑解冻）；detector 架构不变更（裁决确认）。
**残余风险记录**：trace parity 是 workload 依赖证据非形式连通性证明；
driver_audit 仅覆盖 continuous assign。

## 14. 第四轮修订（2026-12-30，oracle blocking 修复固化）

1. **detector 端口扩展**：`p0det`/`p1det` 增加 `input dst_vld`（rf_dp 实例化接
   `rf_pipeX_data[AIQx_DST_VLD]`，生成器模板已更新）。src1_imm 掩蔽语义修订为：
   `src1_live = dst_vld && (原 consumer-live 条件)`——dst_vld=0 时 ALU 结果无架构
   写/转发（`ct_iu_alu.v:1034,327-328`），src1 值恒死。完备性论证（无反例）见
   `INTEGRATION3-B2-NOTES.md` §7。
2. **HINT 形态处置表**（穷举域全覆盖，非豁免而是按语义分类）：
   - `c.add x0,rs2`/`c.addi x0`：dst_vld=0 → 掩蔽（修复目标形态）。
   - `c.li x0`/`c.lui x0`/`c.slli x0` 等：hardware dst_vld=1 → 比对，mapper 匹配。
   - `c.mv x0,rs2`：MISC_MV 消费者规则掩蔽。
   - `c.addiw x0`：保留非法（expt 流程），A2 分歧类。
3. **证明对齐**：穷举/mutation harness 的掩蔽判定改用 hardware-accurate ID-level
   vld 模型（`core/tb/p2b_hwvld.vh`，源 `ct_idu_id_decd.v` 行引用在案），
   取代 canonical-adapter vld——消除 oracle 指出的证明-硬件掩蔽错位。
   mutation 99/99（含 8 个新 HINT/repair 用例）。
4. **expt 集成覆盖**：`p2b_expt_matrix` 用例（56 traps/iter × 1400 ALU ops）
   提供 expt_vld=1 端到端证据；注册进 signoff 矩阵与 trace 比对（pending
   signoff 完成后的 harness 应用）。既有 `exception` 用例在 default 上自身
   FAIL（crt0 `mxstatus.mm` 环境性问题），不作为 signoff 参考——记录为
   legacy 遗留项不阻塞本 pass。
