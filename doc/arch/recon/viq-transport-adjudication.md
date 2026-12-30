# VIQ 传输 Oracle 裁决记录（Pass 2d，2026-12-30）

状态：**Oracle 裁决 v1.0（2026-12-30）— 2d 契约冻结的约束性输入**。
本文件逐条裁决 `doc/arch/recon/viq-transport-recon.md` §J 的 Q1–Q12
（recon commit `85496d9`），并给出 P2DX 编码规则、canonical 扩展规范、
Q9 边角处置、死 vector 空间策略与 2d 契约骨架。契约草案（2d-A/GEN/B1/B2/B3）
必须遵守本文件；偏离需 oracle 复审。事实行号沿用 recon 实测（本裁决另做了
Q2/Q3/Q4 与 Q8 的独立复核，新增证据在文中标注）。

> 裁决风格沿用 `core/rtl/INTEGRATION4-CONTRACT.md`（2c）与
> `P2CX-ENCODING.md` 的“总原则 + 精确谓词 + 逐行表义务 + 硬门”格式。

---

## 0. 裁决摘要表（Q1–Q12）

| Q | 问题 | 裁决 |
|---|---|---|
| Q1 | 范围 | **仅活标量 FP**（pipe6/7 RF decoder 输出面 + VFPU 输入侧带）；vector decode 硬关断为**不可达覆盖缺口**，不切不验，仅保留 legacy sideband；死 vector 空间用 type_viol + 安全零 + 逐行接受分歧表显式登记 |
| Q2 | ext_func 16→32 作用域 | **不扩 `logical_uop`（保持 162-bit / ext_func 16），不重开 84-bit，不新增 100-bit 视图**；FP 采用 ISA-neutral canonical 编码，作为 **P2DX 编码规则层**复用冻结的 P2BX 84-bit 布局 |
| Q3 | ext_func 编码语义 | **ISA-neutral 语义编码优先**（op_class=FP + FP 子命名空间 function_id + operand_size 格式）；**禁止**把 T-Head `{eu_sel[11:0],func[19:0]}` 作为 canonical 编码；raw 侧带（imm0/vimm/vm）放 `ext_func[8:0]` 分域，mapper 表把语义翻译为 legacy decoder 输出 |
| Q4 | P2BX/P2CX 冻结与新视图 | **P2BX 84-bit 与 P2CX 规则冻结不动**；`P2DX` 定义为 84-bit 布局上的编码规则层（复用 `UISA_P2B_*` 宏与既有 p2b sibling 链，不新开位宽/字段），仍服务 AIQ/LSIQ；无 `UISA_P2D_*` 布局宏 |
| Q5 | vl/vsew/vlmul 归属 | **13-bit 配置快照保持 legacy sideband**（不进 canonical、不做打包快照）；p6map/p7map 增 `vsew[1:0]` 同拍组合输入（与 legacy decoder 同一 payload 切片）；`vl=0` NOP/dynamic vset 留待 RVV 未来 pass |
| Q6 | split/调度标记 | **16-bit（VDIV/VMUL/VMUL_UNSPLIT/VMLA_SHORT/VMLA_TYPE/VMLA/MFVR/SPLIT_NUM/SPLIT_LAST）全部留 legacy sideband**，不进 canonical、不由 canonical 派生、不参与 detector；活标量 FP 的 VDIV/VMLA/MFVR 逐拍保留 |
| Q7 | lch_rdy 与 vm_bit/vimm/imm0 | **LCH_RDY[15:0] 仅 legacy/dispatch 预测**，不 canonical 化不进 detector；**imm0/vimm/vm_bit 并入 canonical FP `ext_func` 分域**（`[2:0]/[7:3]/[8]`），switch 切断 `opcode[25]` 直读，detector 扩为 8 路输出（含 vm_bit）；opcode 字段仍留作 legacy 参照与残留 |
| Q8 | cnt==7 双 create 边角（Q9 边角） | **结构可达的真实 C910 缺陷，不是“上游不可达”**；本 pass 不改 RTL、不加门控（会破坏 additive-only/default 净表与 switch==legacy）；处置 = **B1/B3 观察计数器 + 断言/定向表征，逐拍保留 legacy 行为**（同 entry OR 写、cnt→9、full 预测丢失）；修复若需要另立授权 pass |
| Q9 | DLB 与跨队 create | **只按 legacy 网复制**（`ctrl_viq_dlb_en`、跨队优先级 `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1`、`viq0/1_viq_create0/1_entry` 广播）；不重算/不改写 DLB；B1 断言 DLB 改派与 create-entry 对应、跨队 create 优先级 |
| Q10 | FP 边界 | 2d 只切 **pipe6/7 decoder 输出面（7 路 + vm_bit）与 VFPU 输入侧带**；不触碰 FP load/store（2c P2CX）、`fmv.*.x` pipe0 ALU/MTVR（2b）、`vmv.vx/vmv.sx` pipe0（2b）、`ct_vfpu` 内部 |
| Q11 | generator 锚点/DONOTEDIT | 允许共享 `is_dp/rf_dp/top/pipe_entry` 新增 `ifdef UISA_P2D`（+`UISA_P2D_SWITCH`）块；**复用既有 p2b singleton/sibling（无第三份 pipe_entry sibling）**；硬门 default/shadow/p2b/p2c 净表 token 逐位一致、`--check --queue viq0/viq1` 幂等；既有 VIQ 锚点去重 |
| Q12 | Q9/FLUSH/counter 断言域 | 断言域纳入**双 flush 域**（`rtu_idu_flush_fe/is` + `rtu_yy_xx_flush`）、`ctrl_viq*_stall`（MTVR）、`vdiv_busy` 门控、DLB 计数更新、Q9 边角观察计数器；Q9 计数为 ifdef 内**纯观测插桩**（不改功能），需 GEN 支持导出 port/counter |

---

## 1. 前提与范围裁决（Q1）

### Q1 裁决（范围）

- 2d 范围 = **VIQ0/VIQ1 的 RF pipe6/pipe7 decoder 输出面**（`eu_sel[11:0]`、
  `func[19:0]`、`imm0[2:0]`、`inst_type[5:0]`、`oper_size[2:0]`、
  `ready_stage[2:0]`、`vimm[4:0]`）+ 被裁决纳入的 `vm_bit`（Q7）= 8 路；
  外加 VFPU 输入侧带保持（配置/调度/依赖字段原样 legacy）。
- **活语义面仅标量 FP**（OP-FP `0x53` 与 FMA `{op[6:4],op[1:0]}==10011` 经
  `id_decd.v:403-404,1700-2240` 归 PIPE6/7/67 → VIQ0/1）。vector ISA 在本
  vendored RTL 硬关断是**基板事实**，不是设计选项：
  `id_decd.v:2839`（`x_vec_inst=1'b0`）、`:794`（`decd_sel[5]=0`）、
  `pipe6_decd.v:478`/`pipe7_decd.v:485`（`decd_vec_inst=1'b0`）、
  `cp0_regs.v:2589-2591,2614`（vill=1/vsew=0/vlmul=0/vl=0）。
- **契约语言后果**：
  1. §0 范围声明必须写明“vector decode 表不可达、不切/不验；本 pass 不解除
     RTL/CP0 tie-off；不做 vector 语义等价声明；未来开 RVV 另立 pass”。
  2. 死 vector 解码空间策略见 §2.5：mapper 对一切非 live-FP payload 一律
     `type_viol=1` + **确定性安全零输出**（eu_sel/func/imm0/inst_type/
     oper_size/ready_stage/vimm/vm_bit 全 0），并在接受分歧表中**逐行显式登记**
     （不得以“default 安全零”静默吞掉，B2 穷举 harness 的 divergence 行表
     必须含 VECTOR class 及死 scalar 行）。
  3. 剩余侧带（VL/VSEW/VLMUL、调度/路由标记、lch_rdy、srcv/dst/IID、
     opcode）保持 legacy，不改名不迁移（见 §2 No-Canonical-Home 清单）。

### Q2/Q3/Q4 的复核证据（独立于 recon 的关键事实）

- `pipe6_decd.v` 活标量 FP 行是 **~50 个固定行**（FADD/FSUB/FMUL/FDIV/
  FSQRT/FSGNJ/N/X/FMIN/FMAX/FEQ/FLT/FLE × H/S/D；FMV/FCLASS × 格式；
  FMA 4 变体 × H/S/D；`decd_scalar_size/oper_size` 由 `op[26:25]` 一热派生
  `:107-108`；`imm0=op[14:12]`、`vimm=op[19:15]` 为纯 raw 直通 `:93-104,
  488-490`；`decd_fpu_eu_sel` 5-bit 一热、高位 7 bit 恒 0 `:481-482`）。
- FCVT 等若干 RV64F/G 行在 decoder 中**注释掉**（`pipe6_decd.v:561-626,
  680-736` 等），而 ID splitter 会把 fcvt 改写成 pseudo 形态
  （`id_split_short.v:656-730`）——**2d-A 必须以“实际可达 decoder 行集合”为
  唯一事实源枚举**，不能照抄 RISC-V 手册全集；详见 §2.3 证明义务。
- `eu_sel/func/ready_stage` 是 (操作身份, 格式, raw imm0/vimm) 的**确定函数**，
  可由 mapper 表逐行精确重建；`func` 的位结构（格式 H/S/D 在上位、低 16 位
  操作位图）不改变这一事实。
- `logical_uop` 现宽 162（`uisa_spec.py:247-263`）；P2BX 84-bit 冻结
  （`INTEGRATION3-CONTRACT.md` §2：「已冻结 2026-12-29」）；P2CX 为 84-bit
  上的编码规则层（`INTEGRATION4-CONTRACT.md:108-158`，uisa_spec 无
  `PIPE2C_*` 字段/宏）。2b/2c 先例的实际形态是“**语义 op_class/function_id
  为主 + 必要的小段 native/raw 子功能放 ext_func**”（mul-acc 4b、shift 3b、
  cache raw 11b），且 2c 明确选择编码规则层而非新位宽。

---

## 2. Canonical 扩展规范裁决（Q2/Q3/Q4/Q5/Q6/Q7）

### Q2 裁决（ext_func 16→32 作用域）

**裁决：不扩 `logical_uop_t.ext_func`（保持 16 bit、LUOP 保持 162 bit）；
不重开 P2BX/P2CX 84-bit 布局；不新建 100-bit 的 P2DX 宽视图。**
Pass 2 计划中“2d 需先扩 ext_func 16→32”的前提由本裁决**更正**为：活标量 FP
的 canonical 编码在现有 84-bit + 16-bit ext_func 内**完全可表达**；“16→32”
只在未来若要把完整 T-Head VFPU 原生 32-bit 微功能作为 canonical 旁带时才可能
被考虑，本 pass 不做，且届时也应作为 **VIQ/消费者专属视图字段**（不得宽化
`logical_uop`、不得移动既有 P2BX 位段）单独裁决。

**理由**：
1. **信息论上 native 32-bit 是冗余的**：legacy decoder 的 7 路输出是
   (FP 语义操作, 格式 fmt, raw funct3/rm, raw rs1-vimm) 的确定函数；操作身份
   用 8-bit function_id（FP op_class 子命名空间）覆盖，格式用已存在的
   `operand_size`（B16/B32/B64，2b 已为 fmv 分配）；无需携带 20+12 bit 原生
   微码。mapper 表由 legacy 行逐行派生，天然精确。
2. **宽化 `logical_uop` 爆炸半径大且方向错误**：162→178 会改
   `uisa_defs.v` `UISA_LUOP_*`/pack/mon/top/tb 全部 `[161:0]` 常数与 shadow
   总线（recon R3）；更本质的是把 T-Head 执行单元局部微码灌进 ISA 中性
   canonical 载荷，违背 `uisa_spec.py:96-97`（“Never copy T-Head pipe-local
   func/eu_sel values here”）与 `uop-spec.md:111-112` 的设计原则。`uop-spec.md:58`
   的“VFPU 现状需 func[19:0]+eu_sel[11:0]”是**预算备注**，不是要求把原生
   编码原样写入 canonical 的强制条款；“exotics 走 ext_func/Assist”
   (`uop-spec.md:112`) 亦只支持把**必要的非语义旁带**放 ext_func，而非把
   整个执行单元微码提升为 canonical 身份。
3. **新 100-bit 视图无收益**：会增加第三套 payload sibling/投影与宽度，
   违反“视图是 logical_uop 的字段名投影、不是第二编码”
   (`uisa_spec.py:282-303`)；在 84-bit 语义编码下不需要。
4. **NWISA 终局**：`doc/arch/nwisa.md:252-257,740,908` 明确 v1 base 无 F/V
   扩展（仅保留寄存器编号空间），F/V/M/A 均推迟。NWISA 启用 FP/vector 时
   需要的正是 **ISA 中性 function_id/op_class/operand_size/result_mode/
   attributes** 命名空间；T-Head 微码应留在各 ISA 插件的 mapper 翻译层。
   现在把语义 FP 编码立住，未来 NWISA/D 扩展零重开；现在塞原生微码则是
   供应商特定债务，后续必然改版。
5. **2b/2c 先例一致性**：2b/2c 在 84-bit 冻结布局内用新 fn/attrs/ext_func
   子域加法（P2CX）完成编码扩展，并重跑既有 mapper 回归；2d 沿用同一做法
   风险最低、证据链同形。

**契约语言后果**：2d 契约 §0/§2 明确“无宽度变更；`UISA_LUOP_WIDTH=162`、
`UISA_P2B_WIDTH=84` 不变；`P2DX` 名称仅指编码规则层”。任何 2d-A 发现若
需要 >84 bit 表达某 live 行，必须 **STOP-and-report**，由 oracle 重新裁决；
禁止草案自行引入新宽度或改 P2BX/P2CX 位图。

### Q3 裁决（canonical FP 编码语义）

**裁决：ISA-neutral 语义编码优先 + raw 侧带入 `ext_func`，native
`{eu_sel[11:0],func[19:0]}` 不入 canonical。**

FP 行 `P2DX`（=P2BX 84-bit 字段）语义冻结如下（事实源仍为
`core/generator/uisa_spec.py` + 2d-A `P2DX-ENCODING.md`）：

| 字段 | 位段 | FP 行值/语义 |
|---|---|---|
| `op_class` | [4:0] | `UISA_OC_FP`（15） |
| `function_id` | [12:5] | **FP 子命名空间**（按 op_class 子命名；分配表由 2d-A 在 `uisa_spec.FN` 增加，每类内唯一；值与其它 class 允许数值重叠，由 op_class 消歧；禁止使用 T-Head `func/eu_sel` 常量值作为语义 fn 的身份） |
| `ext_func` | [28:13] | **FP raw 侧带分域**：`[2:0]=imm0`（raw `opcode[14:12]`）；`[7:3]=vimm`（raw `opcode[19:15]`）；`[8]=vm_bit`（raw `opcode[25]`）；`[15:9]=0`（保留） |
| `operand_size` | [32:29] | FP 格式：H=`B16`、S=`B32`、D=`B64`（由 `opcode[26:25]` 译码：`10→B16`、`00→B32`、`01→B64`；与 2b fmv 宽度映射一致）；其它=0/reserved |
| `result_mode` | [36:33] | FP 行默认 `NONE`；2d-A 仅在 fcvt 类需要区分符号/扩展方向等语义时分配并文档化；禁止复用为 raw 位中转 |
| `imm` | [68:37] | FP 行 = 0（标量 FP 无架构立即数；`imm0/vimm` 已在 ext_func） |
| `imm_kind` | [70:69] | `NONE` |
| `pc_src` | [71] | 0 |
| `attributes` | [83:72] | 活 FP canonical 行 = 0；**`attributes[7]=UNSUPPORTED` 对 live FP 行清除**（canonical 已完整表达译码语义，非 stub）；VECTOR stub 行保留 `0x080`；其它位默认 0（若 2d-A 需 FP 子位，须文档化并保持 per-class 复用规则） |

> 注：上表 `ext_func[...]` 均指 16-bit `ext_func` 字段**域内位号**
> （P2BX 全局位 = 域内位 + 13）；下同。

**理由**：
- `function_id` 8-bit 对活标量 FP 操作集合足够（~50 行按操作去重后 <64；
  格式放 `operand_size`；fcvt/pseudo 变体如需区分用 fn 或 `ext_func[15:9]`
  7 bit 余量，仍 ≤16 bit）。因此无需 32-bit ext_func，也无需在 canonical 里
  放 T-Head 微码。
- `imm0/vimm/vm` 是 legacy decoder 直接透传的 opcode 原始位（`pipe6_decd.v:93-104,
  488-490`；`rf_dp.v:4857,5263`），语义编码无法从操作身份唯一重建（尤其
  compare/fcvt 的 funct3 与 rs1 字段），必须原样承载；放 `ext_func[8:0]`
  与 2c 把 `opcode[25:15]` raw 放 ext_func 的先例同形，保证 mapper 纯透传、
  detector 全位比对。
- `attributes[7]` 活行清除是对 2c “FP memory 不再是 stub 不用 UNSUPPORTED”
  的同类处理；vector 行继续保持 stub/UNSUPPORTED（Q1）。

**与既有 ext_func 域无冲突**：`ext_func[15:0]` 在 uisa_spec/P2CX 是按
`op_class/function_id` 分域解释（LOAD/STORE shift、SFENCE inst_mode、
BARRIER/CACHE raw、T-Head mul-acc 在 pipe1）；FP 行使用独立 op_class 分域，
数值不冲突。`function_id` 8-bit 现有 scalar class 命名空间不变；FP 使用
按 op_class 子命名空间（`uisa_spec.py:95-97` 已声明此规则）。

**契约语言后果**：P2DX 编码表（`P2DX-ENCODING.md`）必须逐 live 行给出
`legacy opcode 形态 → (function_id, operand_size, ext_func raw, attrs) →
(eu_sel,func,imm0,inst_type,oper_size,ready_stage,vimm,vm_bit)` 的三段映射；
mapper 表由该表单一事实源生成/导出；adapter/golden 必须逐位一致。

### Q4 裁决（P2BX/P2CX 冻结与 P2DX 视图）

**裁决：P2BX 84-bit 与 P2CX 规则冻结不变；P2DX = 同一 84-bit 布局上的
编码规则层（无新位宽、无新字段、无 `PIPE2D_*` 布局宏；复用 `UISA_P2B_*` 与
共享 `ct_idu_is_pipe_entry` 的现有 `x_create_p2b/x_read_p2b` sibling 链）。
AIQ/LSIQ 继续由 84-bit 服务；VIQ 不引入第三份 pipe_entry sibling，也不改
P2BX/P2CX 任何既有位段/宏。**

**P2DX 视图位图（与 P2BX 完全相同，LSB-first）**：

```
[4:0]   op_class        [12:5]  function_id     [28:13] ext_func
[32:29] operand_size    [36:33] result_mode     [68:37] imm
[70:69] imm_kind        [71]    pc_src          [83:72] attributes
```

- 2d-A 只在 `uisa_spec.py` 的 `FN`（新增 FP 条目）、注释/域表、以及
  （若需要）`ATTR_BITS` 语义文档上加法；**不改** `LUOP_FIELDS`、
  `PIPE2B_EXEC_FIELDS`、位宽和既有 2b/2c 分配。
- `uisa_gen.py` 重生成 `uisa_defs.v`（新增 `UISA_FN_*` 宏）；`--check` 必须
  match；default/shadow/p2b/p2c token 净表硬门必须重跑通过。

**契约语言后果**：2d 契约 §2 标题写“P2DX 编码规则（P2BX 84-bit 冻结布局）”；
任何清单/回归都必须重跑 p2b/p2c mapper 穷举（证明新 FN/attrs/ext_func
分配不与 p0/p1/p3/p4 分类冲突——FP 行在那些 mapper 中仍为 type_viol/安全零
或既有 LD_FP/ST_FP 行不受影响）。

### P2DX mapper/detector 端口冻结草案（供 2d 契约 §5 最终定稿）

```
module ct_idu_uop_p6map（p7map 同构，pipe6/pipe7 各自实例化）:
  input  [83:0] p2bx,            // P2DX 编码规则（P2BX 布局）
  input  [1:0]  vsew,            // 活组合输入：rf_pipeX_data 的 VSEW 低位切片（与 legacy decoder 同拍同源）
  output [11:0] eu_sel,          // [11:5] 恒 0（活路径 decd_fpu_eu_sel 5-bit 一热）
  output [19:0] func,
  output [2:0]  imm0,            // = ext_func[2:0]（raw opcode[14:12]）
  output [5:0]  inst_type,       // = {3'b0, scalar_size}
  output [2:0]  oper_size,       // = scalar_size（由 operand_size 格式派生）
  output [2:0]  ready_stage,
  output [4:0]  vimm,            // = ext_func[7:3]（raw opcode[19:15]）
  output        vm_bit,          // = ext_func[8]（raw opcode[25]）
  output        type_viol        // 非 live FP 合法类 → 1 且全部输出确定性 0
);
```
- 合法类 = `op_class==FP && function_id∈FP 冻结表`（按行可附加格式/上下文
  约束）；任何其它 84-bit payload → `type_viol=1` + 安全零。
- `p6det/p7det`：8 路输出 × 3 总线（`legacy_*`/`uop_*`/`final_*`）+ `type_viol`
  + `compare_count/error_count/type_viol_count`；strobe =
  `ctrl_rf_pipe6/7_inst_vld`（含 launch-fail 尝试，`rf_ctrl.v:974-1016`），
  flush 组合掩蔽、不复位计数器；X 检查覆盖全部三总线；无 SC 类掩蔽字段。
  FINAL 行 `UISA_P2DDET FINAL pipe=<6|7> compares=<n> errors=<n>
  type_viol=<n>`。
- mux 位置 = RF decoder 输出组合边界（`rf_dp.v:4837-4865,5250-5265` 之前），
  含 vm_bit（原 `rf_dp.v:4857,5263` 直读点改为 switch 可选 canonical 源）；
  legacy decoder 输入 `pipe6/7_decd_opcode/vsew`（`rf_dp.v:4763-4764,
  5169-5170`）保留作 detector 参照。

### Q5 裁决（VL/VSEW/VLMUL 归属）

- **13-bit 配置快照（VL[7:0]/VSEW[2:0]/VLMUL[1:0]）保持 legacy sideband**，
  不进 canonical、不打包快照；映射到 P2DX 无字段。
- **`vsew[1:0]` 是 mapper 新的活组合输入**（与 2c pipe4 cp0 输入先例同法理：
  同拍同线网、非快照、无竞态）：p6map/p7map 端口接 `rf_pipeX_data` 的
  `VSEW` 低位切片（legacy decoder `pipe6/7_decd_vsew` 的同一 `[1:0]`），
  并复刻 `ready_stage` 等对 vsew 的依赖（活路径标量 FP 其实无 vsew 依赖，
  但契约必须冻结该输入并覆盖 vsew∈{00,01,10,11} 穷举证明等价）。
- **detector 不需要独立 vsew 端口**：legacy decoder 与 mapper 同拍见同一
  vsew 切片，比对已覆盖；mapper 对 vsew 的错误使用会被逐拍暴露。
- `vl=0` NOP/vset 串行化：本 RTL `vl` 恒 0/vill=1（`cp0_regs.v:2589-2591,
  2614`），结构上不可达；2d 契约明确“不改 vl/vsew/vlmul 链路、不做 dynamic
  vset 语义，留待 RVV 未来 pass”。

### Q6 裁决（split/调度/路由标记）

全部 16 bit 保持 **legacy sideband**，不进 canonical、不由 canonical 派生、
不参与 detector 比对：
`VDIV`(1, VIQ0-only)、`VMUL`(1, VIQ0)、`VMUL_UNSPLIT`(1, VIQ1)、
`VMLA_SHORT`(1)、`VMLA_TYPE[2:0]`、`VMLA`(1)、`MFVR`(1)、
`SPLIT_NUM[6:0]`、`SPLIT_LAST`(1)（VIQ1 对应项同）。

- 理由：(i) 它们驱动队列 ready/freeze/forwarding/split 链控制，**载荷位
  不得驱动控制**（Pass 2 原则）；(ii) `SPLIT_NUM/LAST` 是 ID splitter 运行时
  元数据，P2BX 无对应槽（`IR_SPLIT_NUM` 不是 `group_seq`，`uop-spec.md:149-155`）；
  (iii) 活标量 FP 会置位 VDIV（fdiv/fsqrt）、VMLA（FMA）、MFVR（fmv.x/fclass）
  （`ir_decd.v:528-545`、`id_decd.v:437`、`ir_dp.v:1705-1709`），这些必须
  逐拍原样保留，不能被 canonical 重建替代。
- 契约后果：No-Canonical-Home 清单列明；B1 断言/DL 静态审计覆盖这些
  legacy 字段/控制未被 p2d 块改写（同拍同 enable）；B3 定向覆盖 FMA 链
  （VMLA forward）、VDIV busy、MFVR/MTVR 交错；不要求 detector 比对它们。

### Q7 裁决（lch_rdy、vm_bit/vimm/imm0）

- **LCH_RDY_VIQ0/VIQ1[15:0]**：仅 legacy/dispatch 预测（`is_dp.v:3995-4105,
  4920-4931` 来源 `src_match` 与 create-entry one-hot；`ct_idu_is_aiq_lch_rdy_1`
  维护 `viq*_entry.v:1077-1113`；RF 输出 `rf_dp.v:4524` → VFPU）；不 canonical
  化、不参与 detector；B1 必须原样保留生成逻辑与 create/issue 同拍关系，
  payload sibling 不得覆盖/丢失这 16 bit。
- **imm0 / vimm**：作为 decoder 输出进入等价证明，必须从 canonical 供给
  （不能从 opcode 直读，否则 `RF decoder 不再依赖 OPCODE` 与 S5 自证明不成立）：
  冻结入 FP `ext_func[2:0]`（imm0=raw `opcode[14:12]`）与 `ext_func[7:3]`
  （vimm=raw `opcode[19:15]`），mapper 纯透传，detector 比对。
- **vm_bit**：原为 `rf_dp.v:4857,5263` 直读 `opcode[25]` 喂 VFPU
  `idu_vfpu_rf_pipe6/7_vm_bit`。**裁决并入 canonical FP `ext_func[8]`
  （raw `opcode[25]`）**，switch 构建的 `final vm_bit` 源 canonical；
  `p6map/p7map` 增加 `vm_bit` 输出，detector 扩为 8 路全比对。parallel
  构建 final=legacy（opcode[25]），legacy 参照与残留清单继续保留 opcode。
  这消除了 pipe6/7 RF 面除 legacy decoder/detector 参照外的全部 opcode
  直读（Q10/P2B 残留清单更新）。
- 理由：`ext_func[15:9]` 仍有 7 bit 余量；raw 侧带集中一个小分域，避免
  canonical `imm`/attributes 语义空间被污染；同时使 S5“opcode 随机化/断开后
  switch 输出不变”可在 pipe6/7 全输出面成立。

### No-Canonical-Home 清单（Q5/Q6/Q7 落文；151-bit 中非译码侧带）

| 类别 | 宽度 | 处置（本 pass） |
|---|---:|---|
| VL[7:0]+VSEW[2:0]+VLMUL[1:0] | 13 | legacy sideband（不改名不打包）；仅 `vsew[1:0]` 作为 p6map/p7map 活组合输入（与 legacy decoder 同切片） |
| VDIV/VMUL/VMUL_UNSPLIT/VMLA_SHORT/VMLA_TYPE/VMLA/MFVR/SPLIT_NUM/SPLIT_LAST | 16 | 全部 legacy sideband；不进 canonical、不参与 detector；控制/调度路径原样 |
| LCH_RDY_VIQ0/VIQ1 | 16 | legacy/dispatch 预测（`is_dp` 生成、entry 内 `ct_idu_is_aiq_lch_rdy_1` 维护）；不 canonical 化、不进 detector；B1 断言保持 |
| SRCV0/1/2/SRCVM 依赖包 | 45 | legacy entry 依赖字段（含 SRCV12 switch 特化）；canonical 视图不携带寄存器操作数；不比对 |
| DST_PREG/DST_VREG/DST_EREG + DST*/DSTV/DSTE_VLD | 22 | legacy rename 元数据/物理 tag 侧带；不改不比对（VFPU 输入侧带从 legacy 切片原样驱动） |
| IID | 7 | legacy ROB/年龄元数据；不改 |
| OPCODE | 32 | 保留 legacy：legacy decoder/detector 参照与残留清单（本 pass 不删）；switch 译码面不再消费（`vm_bit` 已切 canonical；`imm0/vimm` 已 canonical） |
| `vm_bit`/`imm0`/`vimm` | 1+3+5 | **已并入 canonical FP `ext_func[8:0]`**（上述清单的例外项；detector 8 路含 vm_bit） |

---

## 3. 死 vector 空间策略（Q1 延伸）

1. **mapper 侧**：p6map/p7map 只承认冻结的 live 标量 FP 行；其它一切
   （op_class=VECTOR、其它 op_class、未分配 FP fn、格式不合法等）→
   `type_viol=1` + **全部输出确定性 0**（不是 X/latch）。
2. **显式登记而非静默**：B2 穷举 harness 必须生成逐行接受分歧表
   （`P2DDIV` 格式，参照 P2C §4-5 的 `P2CDIV`），显式含：
   - VECTOR 行/opcode 空间（golden 在 vill=0 时 legal `VECTOR/UNSUPPORTED`
     vs RTL ID illegal/永不入 VIQ 的既有分歧类，`golden_rv64.py:2185-2255`、
     `ct_idu_uop_mon.v:56-59`）；
   - decoder 内注释/默认零的 scalar 行（FCVT/pseudo 等）以及 ID splitter
     pseudo 重写后实际可达的形态（必须以**实际可达集合**枚举，见 §5）；
   - 非法 funct3/fmt/rs2 代表行。
   每行给 opcode/上下文/legacy 值/mapper 值/分类；不接受仅类别描述。
3. **不做的事**：不把 `decd_vec_*` 表搬进 mapper 做“dead 逻辑等价证明”；
   不解除 tie-off；不声称 vector 穷举通过；B3 报告把 vector 列为覆盖缺口，
   引用 tie-off 证据。若未来开 RVV，另立 pass 并重开此处裁决。
4. **detector**：真实 workload 中 vector 永不进入 VIQ，`type_viol_count`
   应恒 0；B3 需报告 live 行覆盖计数并证明 type_viol 未被误触发。

---

## 4. Q8（recon Q9 边角：cnt==7 双 create）处置

### 4.1 可达性 trace（独立复核）

结论：**不是“上游不可达”；是结构可达的 C910 实现缺陷**。证据链：

1. **上游 IR 可同拍给同一 VIQ 两个 create**：`ir_ctrl.v:2157-2186`
   显式优先级 `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1`；`al_2_viq0_inst`
   产生 `viq0_create1_en`，`al_3_viq01_inst`/`al_4_viq01_inst` 项在 3/4 个
   flexible VIQ 指令时也给 viq0 create1（2 个 flexible 分到 viq0/viq1 各一，
   3 个 flexible → viq0 两个 + viq1 一个）。ID 对 FP 既有 PIPE6/PIPE7 固定
   类型行（`id_decd.v` PIPE6 31 处/PIPE7 16 处，如 `:1721-1728` fdiv/fsqrt、
   `:1825-1846` fcvt PIPE7 等，`:1875-1882` 等），也有 PIPE67（141 处）。
   因此例如“同一 4-slot packet 含 2 条 PIPE6 FP 指令”或“3 条 PIPE67 FP 指令”
   即触发 viq0 同拍 create0+create1。
2. **IS create 使能无 1_left 门控**：`is_ctrl.v:1485-1515`：
   `ctrl_viq0_create0/1_dp_en = is_dis_viq0_create0/1_en && !viq0_ctrl_full`；
   `full` 仅 `cnt==8`（`viq0.v:525`）。cnt==7 时 create0/1_dp_en 均可为 1。
   `is_dis_stall` 只由 `ctrl_is_iq_full`（预测满，非 1_left）等组成
   （`is_ctrl.v:1756`），而到达 cnt==7 时上一拍 `full_updt`/`1_left_updt`
   不置 `ctrl_is_iq_full`（见 3）。
3. **计数器预测在高-1 双创建处缺口**：`viq0.v:545-573`（viq1 `:539-570`）
   `full_updt` 项覆盖 (6,create2,!pop)/(7,create1,!pop)/(8,create0,!pop)；
   `1_left_updt` 覆盖 (5,2,0)/(6,1,0)/(6,2,1)/(7,0,0)/(7,1,1)/(8,0,1)；
   **缺 `cnt==7 && create_2 && !pop`（→9）与 `cnt==7 && create_2 && pop`
   （→8）两项**。`ctrl_is_iq_full` 每拍由 `ctrl_is_iq_full_updt`
   重载（`is_ctrl.v:1732-1746,1684-1698`），cnt 一旦 9 后各更新项都不匹配，
   预测 full 丢失。
4. **同 entry 冲突**：create0_in 0→7 首个 `!vld`、create1_in 7→0 首个
   `!vld`（`viq0.v:629-691`）；仅 1 个空位时二者同位为 1（注释 `:859-861`
   声称“cannot be both 1”与实现不符）；`entry_create_en` 按位 OR
   （`viq0.v:702-704`）把两者 OR 到同一 entry；`entry_cnt_create` 加 2
   （`:500-508,538-544`）→ cnt=7→9；`full=(cnt==8)` 为 0；`create_sel`
   极性分段（`:764-766`）决定该 entry 取哪一路 payload（高半 create1_dp_en
   & create1_in → create1 数据；低半 create0_dp_en & create0_in 使 sel=0 →
   create0 数据），另一路 payload 被丢弃。
5. **先例**：2b 已冻结的 AIQ0/AIQ1 有完全同构的计数逻辑与同样缺口
   （`ct_idu_is_aiq0.v:699-737`，缺 `cnt==7 && create_2` 项），2b 契约
   未修改 vendor 行为；本项目先例是**记录并保持 C910 实现行为**，不是修 RTL。

### 4.2 裁决

**选 (b)，但修正其前提为“已知结构边角（可达）”，不是“已知不可达”**：

- **拒绝 (a) 上游门控证明/上游加 1_left 门控**：
  - “不可达”证明不成立（上述 trace 给出可达路径）；
  - 给 `is_ctrl`/`ir_ctrl` 加 1_left 门控是**修改 vendored 行为**，会破坏
    所有既有 pass 的 default 净表 token 一致硬门与 `switch == legacy`
    （对所有程序等价）证明前提，属 2d 范围外。
- **拒绝 (c) 本 pass 修 RTL `full_updt/1_left_updt`（或 create1 门控）**：
  同上；且无上游 C910 参考可验证；若项目确实要修，需另立“vendor bug fix”
  独立授权 pass（自有契约/回归），不能作为 2d 前置或夹带项。
- **选 (b) 保留 legacy 行为 + 观测/表征**：
  - p2d payload sibling 必须**逐拍复制** legacy create 数据选择条件
    （`viq*_entry_create_sel` 极性分段 mux），不得 OR 合并两路、不得额外
    抑制；同 entry 冲突时落盘 payload 与 legacy 所取那一路一致；
  - B1 增加 **ifdef 内纯观测计数器**（不改功能）：至少统计
    `cnt==7 && create0_en && create1_en`（触发条件）与
    `create0_in & create1_in != 0`（同 entry 冲突）拍数/次数，FINAL/日志
    导出（Q12 的 GEN 导出能力）；
  - B1 pairing 断言不得假设 create0_in/create1_in 互斥；entry create 配对
    断言按 `entry_create_en = c0en&in0 | c1en&in1` 与 `create_sel` 条件公式化；
  - B3 定向用例必须尝试触发该边角（填 VIQ0 至 7 entry + 同 packet 2 条
    PIPE6 或 ≥3 条 PIPE67 FP + 当拍无 pop），记录 legacy vs switch 观察一致
    （含计数异常/预测丢失在两边一致），并报告该用例是否命中；若未命中，
    以 §4.1 的结构论证 + ID 类型分布证据说明“可达但该 workload 未触发”，
    **不得**写成“结构不可达”；
  - 契约 §4/§8 写明“Q9 边角为 C910 实现行为，本 pass 不修、不掩蔽、
    不据其修正任何负载/控制；等价的定义包含该边角下 legacy 与 switch 行为
    逐拍相同”。

---

## 5. 传输契约骨架（Q9/Q10/Q11/Q12 落点）

### 5.1 结构事实（回填契约 §3）

- 双队列 VIQ0（151-bit）/VIQ1（150-bit），各 8 entry；VIQ0→pipe6、VIQ1→pipe7；
  create0/1 内部优先级（0→7 / 7→0）+ `create_sel` 极性分段 + 4→2 sel 全合法；
  每队单 issue 口（8:1 agevec 最老）；bypass create0-only、空队+源 ready+
  `!ctrl_viq*_stall`+`!(VDIV&&vdiv_busy)`；RF staging `rf_pipe6_data[150:0]`/
  `rf_pipe7_data[149:0]`；跨队 lch_rdy 16-bit；双 flush 域；DLB；151/150
  非对称位段（VMUL/VMUL_UNSPLIT/VMLA_SHORT/VDIV 位置差，QueueSpec 必须分宽度
  参数化，不能硬编码单一宽度）。
- **payload 传输**：复用共享 `ct_idu_is_pipe_entry` 现有 84-bit p2b sibling
  （`x_create_p2b/x_read_p2b`），is_dp 复用现有 4 槽 p2b read bus，为 viq0/1
  新增 4→2 create mux/投影（跟随 `ctrl_dp_is_dis_viq0/1_create0/1_sel`）、
  gated create 输出与 **ungated bypass 输出**（2c oracle 增补 (b) 同形：
  `dp_viq*_bypass_p2d == ungated create0 p2b 投影`，与 `dp_viq*_bypass_data`
  的 SRCV 特化无关——canonical 字段只从 IS 译码字段投影，bypass 特化字段
  不参与 p2d 投影）；is_viq0/1 与 entry 新增 p2d 总线/寄存器跟随
  `create_clk`/`x_create_dp_en` 与 `entry_create_sel` 极性；rf_dp 新增
  `rf_pipe6_p2b`/`rf_pipe7_p2b` 寄存器（各自 clk/en）→ p6map/p7map →
  switch mux → p6det/p7det → VFPU 输入边界；top 连线/投影。
- **DLB 与跨队 create 复制（Q9）**：generator 只复制 legacy 选择网
  （`ctrl_viq_dlb_en` 改派 `ir_ctrl.v:1377-1408`、跨队优先级
  `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1` `:2157-2186`、跨队 create-entry
  广播 `viq0/1_viq_create0/1_entry[7:0]`）；不重算、不改写 DLB 计数逻辑；
  B1 断言 DLB 改派与 create-entry 对应/跨队优先级。
- **FP 边界（Q10）**：仅 pipe6/7 decoder 输出 8 路 + VFPU 输入侧带；FP
  load/store 仍 2c P2CX；`fmv.*.x` pipe0 ALU/MTVR 仍 2b；`vmv.vx/vmv.sx`
  pipe0 仍 2b；`ct_vfpu` 内部不碰；`ctrl_viq*_stall = ctrl_rf_pipe0/1_mtvr_vld`
  保留 legacy 跨管线 stall 输入。
- **Q12 断言/计数域**：双 flush 域（`rtu_idu_flush_fe/is` 清 vld；
  `rtu_yy_xx_flush` 清计数器 `viq0.v:514-520`/`viq1.v:508-514`）、
  `ctrl_viq*_stall`、`vdiv_busy` 门控、DLB 计数更新（`cnt_updt_val/vld`）、
  Q9 观察计数器，全部纳入 B1 pairing/静态审计/定向计数；GEN 需支持 counter
  导出/额外 port；不新增功能 RTL。
- **Q11 generator 约束**：`ifdef UISA_P2D` / `UISA_P2D_SWITCH`；新增 QueueSpec
  `viq0`/`viq1`（entry=8，legacy 宽度 151/150 分别参数化）；锚点复用
  `is_dp.port_list`/`rf_dp.*.port_list` 既有 VIQ 行时注意去重
  （`vendor_surgery.py:744-752,1350-1358,2448-2454,3797-3801`）；DO-NOT-EDIT
  标记；`--emit --queue viq0/viq1`、`--check --queue viq0/viq1` 幂等
  byte-identical；default/shadow/p2b/p2c 配置 token 净表一致硬门；
  LHS driver 审计；`--check --queue all` 组合入口由 GEN 一并规划（2c
  P2C-B1-REPORT §1.2 既有缺态）。

### 5.2 pairing/detector 证据格式

- pairing：`UISA_P2DPAIR FINAL queue=<viq0|viq1> pipe=<6|7> site=<name>
  count=<n> errors=<n>`（FINAL 按多实例 SUM；参照 2c 站点命名：`is_mux`、
  `bypass_src`、`create`、`entry`、`freeze`、`stable`、`issue/pipe6|7`、
  `bypass/pipe6|7`、`replay/pipe6|7`、`q9_corner_obs`、`lch_rdy_hold` 等）。
- detector：见 §2 端口草案；`UISA_P2DDET FINAL pipe=<6|7> compares=<n>
  errors=<n> type_viol=<n>`。
- 额外断言：bypass 源规则（ungated create0 p2b）、per-pipe bypass issue 读
  检查、bypass 互斥（若同时可 bypass 则断言）、双 create 同拍定向、
  `lch_rdy`/VMLA/VDIV/MTVR 路径保持、DLB 改派、双 flush 域清空/计数。

### 5.3 证明与验证义务

- **B2 穷举**（因式分解精确计数表由 B2 冻结并在报告中给出，参照 2c §6）：
  - 域 = 全部 OP-FP/FMA 32-bit 编码（按 decoder 依赖位因式分解：OP-FP
    `V={op[31:25],op[14:12],op[6:2]}` × 上下文 `fs/frm/vill` 等与 Q2C 先例；
    FMA 4 opcode × fmt × rm；含 ID splitter pseudo 重写后的 fmv/fcvt 形态），
    × vsew 4；adapter→mapper vs legacy pipe6/7 decoder 全 8 路输出比对；
    合法行零 mismatch，非法/死行逐行接受分歧表（§3）；
  - mapper-universe fuzz：84-bit 结构扫描（op_class×fn）+ 随机 payload ×
    vsew 4：无 X/latch、确定性 default、type_viol+安全零、无静默 default、
    FP 活行全分类；
  - invariance/读集扰动（rd、rs 高/低未读位、ext_func[15:9]、attributes、
    imm、pc_src 等按 2b §9-4 方法）；
  - mutation：8 路输出逐位翻转必报错（含 eu_sel 高位 7 bit、vm_bit、
    imm0/vimm）、type_viol/X/flush/strobe；ext_func 非读取位翻转不报错但
    计数；mapper 对 vsew 敏感行翻转 vsew 必报错（若死行则按分类）。
- **B3**：新增定向用例（`p2d_fp_matrix`、`p2d_fp_convert`（含 dead fcvt
  divergence 说明）、`p2d_fp_fma_chain`、`p2d_viq_fill`、`p2d_viq_dlb`、
  `p2d_vdiv_busy`、`p2d_q9_corner` 等）；扩展 `run_p2a.sh` 支持
  `p2dparallel/p2dswitch`（+可选 p2donly）；tracecmp legacy-vs-switch 至少
  `ISA_FP` + 新用例；配对站点聚合 count>0、errors=0；detector compares>0、
  errors=0、type_viol=0；shadow 回归 5/5 error=0 violations=0。
- **S5 自包含性**：switch 构建下 pipe6/7 mapper 输出仅依赖 canonical p2b +
  vsew，不读 opcode；legacy decoder/检测参照以外无 opcode 直读（vm_bit 已
  移 canonical）；提供 mapper 级自包含证明 + 集成 tie-off/扰动验证。
- **golden/adapter/monitor 更新义务（2d-A）**：
  1. `uisa_spec.py`：新增 FP `FN` 条目/注释（per-class 唯一，值分配由
     2d-A 定稿，可在 `P2DX-ENCODING.md` 冻结）；不改 LUOP/P2BX 布局；
     `uisa_gen --check` match；
  2. `ct_idu_uop_rv64.v`：FP 分支改为语义 canonical（fn/opsz/raw ext_func/
     attrs 清除 UNSUPPORTED）；vector 分支与 stub 保持不变；`fs/frm/vill/
     cskyee` 合法性与 `ILLEGAL` 优先级不变；operand refs 仍按既有行为
     （monitor `exc_fp_src` 跳过继续有效）；
  3. `golden_rv64.py`：`_make_fp` 改为**同一行表的表驱动推导**（合法活行
     canonical 值与 adapter 逐位一致；vector/死行维持既有 stub/期望并逐行
     列出）；所有 golden 自测期望更新；Lanea FP 覆盖/期望更新（`compare_lanea`
     若触及 FP 行需同步）；
  4. 2d-A 交付 `P2DX-ENCODING.md`（逐行表：opcode 形态 → canonical 元组 →
     legacy 8 路输出 → 接受分歧）与 `P2DX-REPORT.md`；A 类证据 lanea 扩展
     零失配；记录 monitor/shadow 行为中性。
- **回归**：p2b/p2c mapper 穷举/fuzz/coverage 重跑（证明新 fn/域无冲突），
  默认/影子 floor 回归，`ISA_FP` 矩阵运行。

---

## 6. 2d 契约骨架大纲（供 2d-A 冻结）

```
# INTEGRATION5 契约：Pass 2d pipe6/pipe7（VIQ0/VIQ1）控制面 cutover

## 0 范围声明
 - 做：VIQ0/VIQ1 RF pipe6/7 decoder 输出面（7 路 + vm_bit）从 opcode
   依赖切换为 canonical 载荷；双模式构建；VIQ 载荷传输 + p6map/p7map +
   p6det/p7det；穷举/变异/矩阵/trace 证据链。
 - 不做：vector decode（硬关断不可达，见 §8/§1）；FP load/store（2c）；
   fmv.*.x pipe0（2b）；vmv.vx/vmv.sx（2b）；ct_vfpu 内部；opcode 字段删除；
   legacy decoder 删除；Q9 边角 RTL 修复；时序签核。

## 1 切割面（pipe6/pipe7 输出表 + vsew 输入 + 边界）
 - 8 路输出表（7 decoder 输出 + vm_bit）；每路宽度/语义/来源；
 - vsew[1:0] mapper 活输入；strobe ctrl_rf_pipe6/7_inst_vld；无 expt 等价物。

## 1.1 新增复杂性
 - 双队列 DLB/跨队 create 优先级/广播；151/150 宽度与非对称位段；
   lch_rdy 16-bit；VMLA/VDIV/MTVR 跨管线旁带；Q9 cnt==7 双 create 边角；
   vector dead space；FCVT/pseudo dead 行。

## 2 载荷布局（P2DX 编码规则，P2BX 84-bit 冻结）
 - 位图（同 P2BX）；FP 子域表（function_id/ft/operand_size/result_mode/
   imm/attributes/ext_func[2:0]/[7:3]/[8]）；新增分配表；
   No-Canonical-Home 清单（13 配置/16 调度标记/16 lch_rdy/45 srcv/22 dst/
   7 iid/32 opcode）。

## 3 传输契约
 - VIQ 结构事实；共享 pipe_entry p2b sibling 复用；is_dp/viq/entry/rf_dp/top
   站点；ungated bypass 规则；DLB 同网复制；双宽度 QueueSpec；双 flush 域；
   generator 锚点/--check/DO-NOT-EDIT/default token 硬门；pairing FINAL 格式。

## 4 等价语义
 - 8 路全比对、vsew 活输入、无掩蔽；接受分歧表逐行枚举义务（vector 死域、
   dead scalar 行、非法边界）；Q9 边角保留不修/不掩蔽；S5 自包含。

## 5 双 mapper + 双 detector
 - p6map/p7map 端口（§2 草案）；p6det/p7det 端口/计数/guard/X；strobe/flush；
   type_viol+safe zero；mux 位置；vm_bit final 源。

## 6 证明架构
 - 因式分解穷举精确计数表（B2 冻结）；mapper-universe fuzz × vsew 4；
   invariance/read-set；mutation 矩阵；接受分歧行表；Q9 reachability 证据/
   观察计数；lch_rdy/VMLA/VDIV/MTVR hold；bypass/dual-create/双 flush 断言。

## 7 矩阵与 trace
 - p2d builds/定向用例清单（§5.3）；tracecmp ISA_FP+新用例；shadow 回归。

## 8 opcode 残留清单
 - legacy decoder/detector 参照；vm_bit 已切（switch canonical）；sideband
   清单；vector tie-off 证据与覆盖缺口登记。

## 9 冻结前置条件
 - R recon ✅ → 2d-A P2DX-ENCODING/REPORT（adapter/golden/lanea）→
   2d-G FEASIBILITY（QueueSpec/锚点/--check）→ shadow 回归 → oracle 复审 →
   freeze → GEN/B1/B2 并行 → B3 收口。

## 10 lane 划分
 - 2d-A canonical 扩展；2d-G GEN 可行性；B1 结构；B2 译码面；B3 验证。
```

---

## 7. 2d-A / 2d-G 待定稿项（裁决约束内）

1. FP `function_id` 数值分配表（per-op_class 唯一；含 pseudo/fmv/fcvt 形态
   的命名）；必须覆盖 **实际可达** decoder 行集合，逐行给出 canonical 元组。
2. `P2DX-ENCODING.md` 逐行编码/派生表与接受分歧表（含 VECTOR/dead scalar/
   非法边界），以及 `P2DX-REPORT.md`。
3. `ext_func` FP 分域边界（`[8:0]` 已冻结；`[15:9]` 保留=0；若 2d-A 发现需
   要区分同语义不同 legacy 输出的伪形态，使用 `[15:9]` 并在表中文档化；
   若仍不足 → STOP-and-report）。
4. golden/adapter/compare_lanea 同步 + monitor/shadow 中性证据。
5. GEN：viq0/viq1 QueueSpec 双宽度、跨队 create 优先级、lch_rdy 切片、
   rf_dp 8 输出 mux/detector 接线、Q9 观察计数器导出、锚点去重、
   `--check --queue viq0/viq1` 幂等与 default token 硬门；`--check --queue all`
   组合入口规划。
6. B3 定向用例命名/命令与矩阵脚本扩展。

---

## 8. 关键事实引用（裁决依据）

- 范围/死域：`id_decd.v:403-404,794,2839`；`pipe6_decd.v:478,481-482`；
  `pipe7_decd.v:485`；`cp0_regs.v:2589-2591,2614`；`golden_rv64.py:2179-2255`；
  `ct_idu_uop_mon.v:28-60,598-605`；`uop-spec.md:186-190`。
- canonical/布局：`uisa_spec.py:95-97,99-162,183-194,242-263,291-319,328-331`；
  `uop-spec.md:52-76,111-112`；`INTEGRATION3-CONTRACT.md` §2；
  `INTEGRATION4-CONTRACT.md:108-158`；`doc/arch/nwisa.md:252-257,740,908`。
- decoder：`pipe6_decd.v:17-39,93-108,467-495,497-845,845-960`；
  `pipe7_decd.v:17-39,474-495`；`rf_dp.v:4525-4865,4935-5263`。
- 载荷/传输：`viq0_entry.v:390-438`；`viq1_entry.v:386-433`；
  `viq0.v:500-573,584-718,764-766,1008-1114`；`viq1.v:508-570,1008-1105`；
  `is_dp.v:3995-4105,6424-6964`；`is_ctrl.v:1485-1515,1756`；
  `rf_ctrl.v:974-1016,1173-1176,1338-1351`；`rf_dp.v:4524,4731,4837-4865,
  5250-5265`；`ir_ctrl.v:1377-1408,2157-2192`；`is_ctrl.v:1684-1698,1732-1746`。
- Q9 边角：`viq0.v:500-573,629-691,702-704,764-766`；`viq1.v:508-570`；
  `is_ctrl.v:1485-1515`；`ir_ctrl.v:2163-2186`；`aiq0.v:699-737`；
  `id_decd.v:1700-2240`（PIPE6/PIPE7/PIPE67 分布）。
- 生成器/测试：`vendor_surgery.py:744-752,1350-1358,2448-2454,3797-3801`；
  `P2C-B1-REPORT.md §1.2`；`run_p2a.sh`；`FLOOR.md:149-161`。
