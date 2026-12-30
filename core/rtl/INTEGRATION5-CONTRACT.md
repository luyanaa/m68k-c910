# INTEGRATION5 契约：Pass 2d pipe6/pipe7（VIQ0/VIQ1）控制面 cutover

状态：**❄ 冻结候选 v1.0（2026-12-30，lane 2d-A 全量落文）**。本契约的所有条款
可逐条溯源至 binding oracle 裁决 v1.0（`doc/arch/recon/viq-transport-adjudication.md`，
Q1–Q12）；§9 冻结前置条件闭合（oracle 复审、shadow 回归等）后生效。本契约对
GEN/B1/B2/B3 具约束力；变更需 oracle 复审 + 契约升版。格式沿用
`INTEGRATION3-CONTRACT.md` / `INTEGRATION4-CONTRACT.md`（2c）的“总原则 + 精确谓词
+ 逐行表义务 + 硬门”。

> 硬约束（oracle Q2/Q3/Q4，贯穿全文）：**无宽度变更**——`UISA_LUOP_WIDTH=162`
> （`ext_func` 保持 16 bit）、`UISA_P2B_WIDTH=84`、`PIPE2B_EXEC_FIELDS` 冻结不变；
> **P2DX 仅是 84-bit 布局上的编码规则层**（无新字段、无 `PIPE2D_*` 布局宏、无第三份
> `pipe_entry` sibling）；任何 live 行若发现需要 >84 bit 表达必须 **STOP-and-report**
> 而非自行扩宽（本契约 §2.4 已证不需要）。

## 0. 范围声明（oracle Q1/Q10 落文）

**做**：
- VIQ0/VIQ1 的 RF pipe6/pipe7 decoder 输出面 8 路（`eu_sel[11:0]`、`func[19:0]`、
  `imm0[2:0]`、`inst_type[5:0]`、`oper_size[2:0]`、`ready_stage[2:0]`、`vimm[4:0]`
  7 路 + 裁决并入的 `vm_bit`）从 opcode 依赖切换为 canonical 载荷供给；
- 双模式构建（parallel / switch；开关 `UISA_P2D` / `UISA_P2D_SWITCH`）；
- VIQ0/VIQ1 载荷传输（复用冻结 84-bit P2B sibling 链）+ 双 mapper（p6map/p7map）
  + 双 detector（p6det/p7det）+ 穷举/变异/矩阵/trace 证据链；
- P2DX 编码规则（live 标量 FP）在 `uisa_spec.py`/adapter/golden 单一事实源落文；
- Q8（recon Q9）`cnt==7` 双 create 边角：**纯观测表征**（观察计数器+断言/定向用例），
  不修 RTL、不加门控、逐拍保持 legacy 行为（§4/§6）。

**不做（oracle Q1/Q10 非目标，逐条有约束力）**：
- **vector decode**：本 vendored RTL 硬关断不可达（基板事实，不是设计选项）：
  `id_decd.v:2839`（`x_vec_inst=1'b0`）、`:794`（`decd_sel[5]=0`）、
  `pipe6_decd.v:478`/`pipe7_decd.v:485`（`decd_vec_inst=1'b0`）、
  `cp0_regs.v:2589-2591,2614`（vill=1/vsew=0/vlmul=0/vl=0）。**vector decode 表不切、
  不验；本 pass 不解除 RTL/CP0 tie-off；不做 vector 语义等价声明；未来开 RVV 另立
  pass**。死 vector 解码空间按 §2.5 显式登记（`type_viol` + 安全零 + 逐行接受分歧表）。
- FP load/store（2c P2CX，`LD_FP`/`ST_FP` 已冻结）；
- `fmv.*.x` 的 pipe0 ALU/MTVR 路径（2b；见 §2.6 的消费者判别式协调注记）；
- `vmv.vx`/`vmv.sx` pipe0（2b）；
- `ct_vfpu` 内部执行单元；
- opcode 字段删除、legacy decoder 删除（opcode 保留作 detector 参照/残留清单）；
- Q8 边角 RTL 修复或上游/IS 门控（会破坏 default 净表与 `switch == legacy` 证明前提）；
- 时序签核；`logical_uop`/`ext_func` 宽化；P2BX/P2CX 位图改动；新增 100-bit 视图。

**范围语义**：2d 的“活语义面 = 标量 FP”（OP-FP `0x53` 与 FMA `{op[6:4],op[1:0]}==10011`
经 `id_decd.v:403-404,1700-2240` 归 PIPE6/PIPE7/PIPE67 → VIQ0/1）。本 pass 仅切
pipe6/7 decoder 输出面与 VFPU 输入侧带；151/150-bit 剩余侧带保持 legacy（§2 No-Canonical-Home）。

## 1. 切割面（pipe6/pipe7 输出表 + vsew 输入 + 边界）

### 1.1 8 路输出表（7 decoder 输出 + vm_bit）

| 输出 | 宽度 | 性质 | canonical 来源 / 语义 |
|---|---:|---|---|
| `eu_sel` | 12 | 控制（执行单元一热） | live 标量 FP 仅用 [4:0]（FSPU=0x01/FADD=0x02/FCNVT=0x04/FDSU=0x08/FMAU=0x10）；`[11:5]` 恒 0（`pipe6_decd.v:481-482` / `pipe7_decd.v:489-490`） |
| `func` | 20 | 控制（子功能） | 按 `(function_id, operand_size)` 查 per-pipe legacy 表（§2.3）；T-Head 微码只出现在 mapper 翻译层，不进 canonical |
| `imm0` | 3 | 数据（raw） | `= ext_func[2:0]`（raw `opcode[14:12]`；含 funct3/rm/保留位），mapper 纯透传 |
| `inst_type` | 6 | 控制 | `= {3'b0, scalar_size[2:0]}`；由 `operand_size` 格式派生（B16→100/B32→010/B64→001） |
| `oper_size` | 3 | 控制 | `= scalar_size[2:0]`（同上） |
| `ready_stage` | 3 | 控制 | 按 `(function_id, operand_size)` 查 per-pipe legacy 表；标量 FP 无 vsew 依赖 |
| `vimm` | 5 | 数据（raw） | `= ext_func[7:3]`（raw `opcode[19:15]`；含 split 后重写值），mapper 纯透传 |
| `vm_bit` | 1 | 数据（raw，VFPU 掩码侧带） | `= ext_func[8]`（raw `opcode[25]`）；原 `rf_dp.v:4857,5263` 直读点在 switch 构建改为 canonical 源，parallel 保持 legacy |

- decoder 输入仅 `opcode[31:0] + vsew[1:0]`（`pipe6_decd.v:17-39`/`pipe7_decd.v:17-39`），
  **无 exception/valid 输入**（recon C12）。valid 由 RF strobe 承载。
- **`vsew[1:0]` 为 mapper 新的活组合输入**（Q5）：p6map/p7map 端口接与 legacy decoder
  同拍的 payload 切片（`rf_pipe6_data[VIQ0_VSEW-1:VIQ0_VSEW-2]` / pipe7 对应，
  `rf_dp.v:4763-4764,5169-5170`）。标量 FP 无 vsew 依赖（`vfmul/vfmadd_ready_stage` 等
  vsew 逻辑仅死 vector 路径），但契约冻结该输入并要求 vsew∈{00,01,10,11} 穷举等价。
- strobe = `ctrl_rf_pipe6_inst_vld` / `ctrl_rf_pipe7_inst_vld`（`rf_ctrl.v:974-1016`，
  含 launch-fail 尝试，flush 清 0）；不得收紧为 pipedown。
- mux 位置 = RF decoder 输出组合边界（`rf_dp.v:4837-4865,5250-5265` 之前），含 vm_bit；
  legacy decoder 输入 `pipe6/7_decd_opcode/vsew`（`rf_dp.v:4763-4764,5169-5170`）保留作
  detector 参照。

### 1.2 新增复杂性（相对 2b/2c 的增量挑战，冻结时逐条处置）

1. **双队列对 + 跨队网络**：VIQ0/VIQ1 各 8 entry，各自双 create0/1（内部优先级 0→7 /
   7→0）、各自单 issue 8:1 口；新增 DLB 改派 `ctrl_viq_dlb_en`（`ir_ctrl.v:1377-1408`）、
   跨队选择优先级 `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1`（`:2157-2186`）、跨队
   create-entry 广播 `viq0/1_viq_create0/1_entry[7:0]`（`viq0.v:696-697`）、跨队
   `lch_rdy` 16-bit（`is_dp.v:3995-4105`；`viq0_entry.v:1077-1113`）。
2. **151/150 混合 legacy 宽度 + 位图不对称**：VIQ0=151（`VMUL=137/VMLA_SHORT=136/
   VDIV=135`），VIQ1=150（`VMUL_UNSPLIT=136/VMLA_SHORT=135`），`LCH_RDY_*` 同在
   `[134:119]`；`QueueSpec` 必须按队列参数化宽度/字段表，不能硬编码单宽度
   （recon A4/R9）。
3. **配置快照/调度/依赖侧带**：VL/VSEW/VLMUL 13、调度 16、LCH_RDY 16、SRCV 45、
   DST 22、IID 7、OPCODE 32 均保持 legacy（§2 No-Canonical-Home）。
4. **VMLA/VDIV/MTVR 跨管线路径**：VDIV 仅 VIQ0；`vdiv_busy` 门控 `x_rdy`/bypass；
   VMLA（含标量 FMA）驱动 VFPU 转发链；`ctrl_viq0/1_stall = ctrl_rf_pipe0/1_mtvr_vld`
   （`rf_ctrl.v:1173-1176`）。这些控制/侧带逐拍原样保留。
5. **Q8 `cnt==7` 双 create 边角**（§3.4）：结构可达的 C910 实现缺陷，本 pass 仅观测，
   不修不掩蔽。
6. **死 vector 解码空间**（§2.5）+ **decoder 内注释/不可达 scalar 行**（pipe6 无 fcvt；
   pipe7 无 fdiv/fsqrt；`fmv.f.x` 经 ID 路由 ALU 的 VIQ 不可达性）：逐行登记接受分歧。
7. **`vsew[1:0]` mapper 活输入** + **`vm_bit` 并入 canonical**：RF 面除 legacy decoder/
   detector 参照外不再有 opcode 直读（switch 构建）。
8. **消费者判别式协调**：FP `operand_size` 改为所有 live 行携带格式后，p0map/p1map 的
   `fmv` 判别式必须加入 `fn==UISA_FN_FMV_F_X`（§2.6 冻结义务）。

## 2. 载荷布局（**P2DX 编码规则，P2BX 84-bit 冻结布局**；oracle Q2/Q3/Q4）

**P2DX = 既有 P2BX 84-bit 布局上的编码规则层，不新开宽度/不新增视图/无 `PIPE2D_*`
布局宏**。位图与 INTEGRATION3 §2 完全相同（`uisa_spec.PIPE2B_EXEC_FIELDS`）：

```
[4:0]   op_class        [12:5]  function_id     [28:13] ext_func
[32:29] operand_size    [36:33] result_mode     [68:37] imm
[70:69] imm_kind        [71]    pc_src          [83:72] attributes
```

P2DX 复用 `UISA_P2B_*` 宏与共享 `ct_idu_is_pipe_entry` 的既有 `x_create_p2b/x_read_p2b`
sibling 链；AIQ/LSIQ 继续由 84-bit 服务；VIQ 不引入第三份 `pipe_entry` sibling，也不改
P2BX/P2CX 任何既有位段/宏。`logical_uop_t.ext_func` 保持 16 bit、`UISA_LUOP_WIDTH=162`
不变。

### 2.1 FP 行语义冻结（oracle Q3）

| 字段 | 位段 | FP 行值/语义 |
|---|---|---|
| `op_class` | [4:0] | `UISA_OC_FP`（15） |
| `function_id` | [12:5] | **FP 子命名空间**（§2.2；值与其它 class 不冲突且语义独立于 T-Head `func/eu_sel` 常量） |
| `ext_func` | [28:13] | **FP raw 侧带分域**：域内 `[2:0]=imm0`（raw `opcode[14:12]`）；`[7:3]=vimm`（raw `opcode[19:15]`）；`[8]=vm_bit`（raw `opcode[25]`）；`[15:9]=0`（保留，P2DX 全局位 `[28:22]`） |
| `operand_size` | [32:29] | FP 格式：H=`B16`、S=`B32`、D=`B64`（由 `opcode[26:25]`：`10→B16`、`00→B32`、`01→B64`；`11` 非 live） |
| `result_mode` | [36:33] | FP 行恒 `NONE`（fcvt 变体已由 `function_id` 区分，不复用为 raw 位） |
| `imm` | [68:37] | 0（标量 FP 无架构立即数；imm0/vimm 在 ext_func） |
| `imm_kind` | [70:69] | `NONE` |
| `pc_src` | [71] | 0 |
| `attributes` | [83:72] | 活 FP 行 = 0（**`attributes[7]=UNSUPPORTED` 对 live FP 行清除**）；VECTOR stub 保留 `0x080`；其它位 0 |

> 位号约定：上表 `ext_func[...]` 均指 16-bit `ext_func` 字段**域内位号**；P2BX/P2DX 全局
> 位 = 域内位 + 13（`uisa_spec.py` / `uisa_defs.v` 单一事实源）。

### 2.2 function_id FP 子命名空间（新增分配；`uisa_spec.FN` 单一事实源）

34 个语义操作，值 `0x58–0x6F`、`0x71–0x7A`（与全部既有 `FN` 值无冲突；与 T-Head
`func[19:0]`/`eu_sel[4:0]` 常量无关；格式由 `operand_size` 承载，fcvt 变体用独立 fn）：

| fn | 值 | 语义 |
|---|---:|---|
| `FADD` / `FSUB` / `FMUL` / `FDIV` / `FSQRT` | 0x58/0x59/0x5A/0x5B/0x5C | 标量 FP 加/减/乘/除/开方 |
| `FSGNJ` / `FSGNJN` / `FSGNJX` | 0x5D/0x5E/0x5F | 符号注入三变体 |
| `FMIN` / `FMAX` | 0x60/0x61 | 最小/最大 |
| `FEQ` / `FLT` / `FLE` | 0x62/0x63/0x64 | 比较 |
| `FMV_X_F` | 0x65 | `fmv.x.{h,w,d}`（FP→int；legacy mfvr 侧带保留） |
| `FMV_F_X` | 0x66 | `fmv.{h,w,d}.x`（int→FP） |
| `FCLASS` | 0x67 | 分类 |
| `FMADD` / `FMSUB` / `FNMSUB` / `FNMADD` | 0x68/0x69/0x6A/0x6B | FMA 四变体 |
| `FCVT_W` / `FCVT_WU` | 0x6C/0x6D | `fcvt.w.{h,s,d}` / `fcvt.wu.{h,s,d}`（FP→有/无符号 32） |
| `FCVT_L` / `FCVT_LU` | 0x6E/0x6F | `fcvt.l.{h,s,d}` / `fcvt.lu.{h,s,d}`（FP→有/无符号 64） |
| `FCVT_F_W` / `FCVT_F_WU` | 0x71/0x72 | `fcvt.{h,s,d}.w` / `.wu`（有/无符号 32→FP） |
| `FCVT_F_L` / `FCVT_F_LU` | 0x73/0x74 | `fcvt.{h,s,d}.l` / `.lu`（有/无符号 64→FP） |
| `FCVT_S_D` / `FCVT_D_S` | 0x75/0x76 | `fcvt.s.d` / `fcvt.d.s` |
| `FCVT_S_H` / `FCVT_H_S` | 0x77/0x78 | `fcvt.s.h` / `fcvt.h.s` |
| `FCVT_D_H` / `FCVT_H_D` | 0x79/0x7A | `fcvt.d.h` / `fcvt.h.d` |

`operand_size` 格式编码（`FP_FMT_TO_OPERAND_SIZE`）：
`op[26:25]=10→B16(half)`、`00→B32(single)`、`01→B64(double)`；mapper 反向派生
`FP_OPERAND_SIZE_TO_SCALAR_SIZE = {B16:3'b100, B32:3'b010, B64:3'b001}`，
`inst_type={3'b0,scalar_size}`、`oper_size=scalar_size`。
`ext_func` raw 打包（`FP_EXT_FUNC_BITS`）：
`ext = imm0<<0 | vimm<<3 | vm_bit<<8`（`[15:9]=0`）；`imm0=raw op[14:12]`、
`vimm=raw op[19:15]`、`vm_bit=raw op[25]`。

### 2.3 Canonical FP 逐行枚举表（**契约核心，唯一 live 事实源**）

**枚举事实源 = pipe6/pipe7 decoder RTL 的活标量 casez 行**（不是 RISC-V 手册全集；未把
被注释的 FCVT/fdiv/fsqrt 行当作 live；ID splitter 伪重写以 post-split opcode 的 raw
侧带承载，见 §6）。解码选行键：
- OP-FP（`opcode[6:0]=0x53`）非 FMA：`key11 = {op[31:25], op[21:20], op[13:12]}`
  （`pipe6_decd.v:495-497,504`；pipe7 `:503-505,512`）；
- FMA（opcode `0x43/0x47/0x4B/0x4F`）：`key4 = {op[26:25], op[3:2]}`
  （`pipe6_decd.v:845-847,853`；pipe7 `:904-906,912`）。

欧拉输出三元组记为 `eu/func/rs`（`eu` = `eu_sel[4:0]` 一热，高 7 位恒 0；`rs` =
`ready_stage[2:0]`）；`@L<n>` 为该 pipe decoder RTL 行号。`—` 表示该行在该 pipe
decoder 中不存在（注释掉或未列），属**该 pipe 的 dead scalar 行**（接受分歧表逐行登记，
见 §2.5）：live 行必须零 mismatch；dead 行按 §2.5 处理。

#### 2.3.1 OP-FP 非 FMA 行（78 行 = 40 共享 + 6 pipe6-only + 32 pipe7-only；合计 118 pipe 实例）

| fn (val) | opsz | decode key | pipe6 eu/func/rs @line | pipe7 eu/func/rs @line |
|---|---|---|---|---|
| FADD 0x58 | B16 | 11'b0000010???? | `02/21000/001` L760 | `02/21000/001` L838 |
| FADD 0x58 | B32 | 11'b0000000???? | `02/29000/001` L510 | `02/29000/001` L518 |
| FADD 0x58 | B64 | 11'b0000001???? | `02/31000/001` L630 | `02/31000/001` L638 |
| FSUB 0x59 | B16 | 11'b0000110???? | `02/20800/001` L765 | `02/20800/001` L843 |
| FSUB 0x59 | B32 | 11'b0000100???? | `02/28800/001` L515 | `02/28800/001` L523 |
| FSUB 0x59 | B64 | 11'b0000101???? | `02/30800/001` L635 | `02/30800/001` L643 |
| FMUL 0x5A | B16 | 11'b0001010???? | `10/40000/001` L505 | `10/40000/001` L513 |
| FMUL 0x5A | B32 | 11'b0001000???? | `10/20000/010` L520 | `10/20000/010` L528 |
| FMUL 0x5A | B64 | 11'b0001001???? | `10/10000/010` L640 | `10/10000/010` L648 |
| FDIV 0x5B | B16 | 11'b0001110???? | `08/20001/000` L810 | — |
| FDIV 0x5B | B32 | 11'b0001100???? | `08/28001/000` L525 | — |
| FDIV 0x5B | B64 | 11'b0001101???? | `08/30001/000` L645 | — |
| FSQRT 0x5C | B16 | 11'b010111000?? | `08/20002/000` L815 | — |
| FSQRT 0x5C | B32 | 11'b010110000?? | `08/28002/000` L530 | — |
| FSQRT 0x5C | B64 | 11'b010110100?? | `08/30002/000` L650 | — |
| FSGNJ 0x5D | B16 | 11'b0010010??00 | `01/20041/001` L770 | `01/20041/001` L848 |
| FSGNJ 0x5D | B32 | 11'b0010000??00 | `01/28041/001` L535 | `01/28041/001` L543 |
| FSGNJ 0x5D | B64 | 11'b0010001??00 | `01/30041/001` L655 | `01/30041/001` L663 |
| FSGNJN 0x5E | B16 | 11'b0010010??01 | `01/20042/001` L775 | `01/20042/001` L853 |
| FSGNJN 0x5E | B32 | 11'b0010000??01 | `01/28042/001` L540 | `01/28042/001` L548 |
| FSGNJN 0x5E | B64 | 11'b0010001??01 | `01/30042/001` L660 | `01/30042/001` L668 |
| FSGNJX 0x5F | B16 | 11'b0010010??10 | `01/20044/001` L780 | `01/20044/001` L858 |
| FSGNJX 0x5F | B32 | 11'b0010000??10 | `01/28044/001` L545 | `01/28044/001` L553 |
| FSGNJX 0x5F | B64 | 11'b0010001??10 | `01/30044/001` L665 | `01/30044/001` L673 |
| FMIN 0x60 | B16 | 11'b0010110??00 | `02/20100/001` L785 | `02/20100/001` L863 |
| FMIN 0x60 | B32 | 11'b0010100??00 | `02/28100/001` L550 | `02/28100/001` L558 |
| FMIN 0x60 | B64 | 11'b0010101??00 | `02/30100/001` L670 | `02/30100/001` L678 |
| FMAX 0x61 | B16 | 11'b0010110??01 | `02/20200/001` L790 | `02/20200/001` L868 |
| FMAX 0x61 | B32 | 11'b0010100??01 | `02/28200/001` L555 | `02/28200/001` L563 |
| FMAX 0x61 | B64 | 11'b0010101??01 | `02/30200/001` L675 | `02/30200/001` L683 |
| FEQ 0x62 | B16 | 11'b1010010??10 | `02/20401/001` L795 | `02/20401/001` L873 |
| FEQ 0x62 | B32 | 11'b1010000??10 | `02/28401/001` L575 | `02/28401/001` L583 |
| FEQ 0x62 | B64 | 11'b1010001??10 | `02/30401/001` L690 | `02/30401/001` L698 |
| FLT 0x63 | B16 | 11'b1010010??01 | `02/20402/001` L800 | `02/20402/001` L878 |
| FLT 0x63 | B32 | 11'b1010000??01 | `02/28402/001` L580 | `02/28402/001` L588 |
| FLT 0x63 | B64 | 11'b1010001??01 | `02/30402/001` L695 | `02/30402/001` L703 |
| FLE 0x64 | B16 | 11'b1010010??00 | `02/20404/001` L805 | `02/20404/001` L883 |
| FLE 0x64 | B32 | 11'b1010000??00 | `02/28404/001` L585 | `02/28404/001` L593 |
| FLE 0x64 | B64 | 11'b1010001??00 | `02/30404/001` L700 | `02/30404/001` L708 |
| FMV_X_F 0x65 | B16 | 11'b11100100000 | `01/20024/001` L825 | `01/20024/001` L778 |
| FMV_X_F 0x65 | B32 | 11'b11100000000 | `01/28024/000` L570 | `01/28024/000` L578 |
| FMV_X_F 0x65 | B64 | 11'b11100010000 | `01/30024/000` L740 | `01/30024/000` L748 |
| FMV_F_X 0x66 | B16 | 11'b11110100000 | `01/20021/001` L820 | `01/20021/001` L793 |
| FMV_F_X 0x66 | B32 | 11'b11110000000 | — | `01/28021/000` L613 |
| FMV_F_X 0x66 | B64 | 11'b11110010000 | — | `01/30021/001` L763 |
| FCLASS 0x67 | B16 | 11'b11100100001 | `01/60000/000` L830 | `01/60000/000` L888 |
| FCLASS 0x67 | B32 | 11'b11100000001 | `01/68000/000` L590 | `01/68000/000` L598 |
| FCLASS 0x67 | B64 | 11'b11100010001 | `01/70000/000` L705 | `01/70000/000` L713 |
| FCVT_W 0x6C | B16 | 11'b110001000?? | — | `04/2408a/001` L768 |
| FCVT_W 0x6C | B32 | 11'b110000000?? | — | `04/2808a/001` L568 |
| FCVT_W 0x6C | B64 | 11'b110000100?? | — | `04/2a08a/001` L718 |
| FCVT_WU 0x6D | B16 | 11'b110001001?? | — | `04/24082/001` L773 |
| FCVT_WU 0x6D | B32 | 11'b110000001?? | — | `04/28082/001` L573 |
| FCVT_WU 0x6D | B64 | 11'b110000101?? | — | `04/2a082/001` L723 |
| FCVT_L 0x6E | B16 | 11'b110001010?? | — | `04/2608a/001` L818 |
| FCVT_L 0x6E | B32 | 11'b110000010?? | — | `04/2c08a/001` L618 |
| FCVT_L 0x6E | B64 | 11'b110000110?? | — | `04/3008a/001` L738 |
| FCVT_LU 0x6F | B16 | 11'b110001011?? | — | `04/26082/001` L823 |
| FCVT_LU 0x6F | B32 | 11'b110000011?? | — | `04/2c082/001` L623 |
| FCVT_LU 0x6F | B64 | 11'b110000111?? | — | `04/30082/001` L743 |
| FCVT_F_W 0x71 | B16 | 11'b110101000?? | — | `04/22285/001` L783 |
| FCVT_F_W 0x71 | B32 | 11'b110100000?? | — | `04/28285/001` L603 |
| FCVT_F_W 0x71 | B64 | 11'b110100100?? | — | `04/2c285/001` L728 |
| FCVT_F_WU 0x72 | B16 | 11'b110101001?? | — | `04/22284/001` L788 |
| FCVT_F_WU 0x72 | B32 | 11'b110100001?? | — | `04/28284/001` L608 |
| FCVT_F_WU 0x72 | B64 | 11'b110100101?? | — | `04/2c284/001` L733 |
| FCVT_F_L 0x73 | B16 | 11'b110101010?? | — | `04/36085/001` L808 |
| FCVT_F_L 0x73 | B32 | 11'b110100010?? | — | `04/2a285/001` L628 |
| FCVT_F_L 0x73 | B64 | 11'b110100110?? | — | `04/30285/001` L753 |
| FCVT_F_LU 0x74 | B16 | 11'b110101011?? | — | `04/36084/001` L813 |
| FCVT_F_LU 0x74 | B32 | 11'b110100011?? | — | `04/2a284/001` L633 |
| FCVT_F_LU 0x74 | B64 | 11'b110100111?? | — | `04/30284/001` L758 |
| FCVT_S_D 0x75 | B32 | 11'b010000001?? | — | `04/2a086/001` L688 |
| FCVT_D_S 0x76 | B64 | 11'b010000100?? | — | `04/2c086/001` L693 |
| FCVT_S_H 0x77 | B32 | 11'b010000010?? | — | `04/24086/001` L798 |
| FCVT_H_S 0x78 | B16 | 11'b010001000?? | — | `04/22086/001` L803 |
| FCVT_D_H 0x79 | B64 | 11'b010000110?? | — | `04/26086/001` L828 |
| FCVT_H_D 0x7A | B16 | 11'b010001001?? | — | `04/36086/001` L833 |

#### 2.3.2 FMA 行（12 行 = 12 共享；24 pipe 实例）

| fn (val) | opsz | decode key | pipe6 eu/func/rs @line | pipe7 eu/func/rs @line |
|---|---|---|---|---|
| FMADD 0x68 | B16 | 4'b1000 | `10/40001/010` L854 | `10/40001/010` L913 |
| FMADD 0x68 | B32 | 4'b0000 | `10/20001/100` L874 | `10/20001/100` L933 |
| FMADD 0x68 | B64 | 4'b0100 | `10/10001/100` L894 | `10/10001/100` L953 |
| FMSUB 0x69 | B16 | 4'b1001 | `10/40003/010` L859 | `10/40003/010` L918 |
| FMSUB 0x69 | B32 | 4'b0001 | `10/20003/100` L879 | `10/20003/100` L938 |
| FMSUB 0x69 | B64 | 4'b0101 | `10/10003/100` L899 | `10/10003/100` L958 |
| FNMSUB 0x6A | B16 | 4'b1010 | `10/40007/010` L864 | `10/40007/010` L923 |
| FNMSUB 0x6A | B32 | 4'b0010 | `10/20007/100` L884 | `10/20007/100` L943 |
| FNMSUB 0x6A | B64 | 4'b0110 | `10/10007/100` L904 | `10/10007/100` L963 |
| FNMADD 0x6B | B16 | 4'b1011 | `10/40005/010` L869 | `10/40005/010` L928 |
| FNMADD 0x6B | B32 | 4'b0011 | `10/20005/100` L889 | `10/20005/100` L948 |
| FNMADD 0x6B | B64 | 4'b0111 | `10/10005/100` L909 | `10/10005/100` L968 |

**统计**（`uisa_fp_adapter.py --selfcheck` 机器核验，解析两 decoder RTL 全量行非抽样）：
pipe6 live 行 **58**，pipe7 live 行 **84**，pipe 行实例合计 **142**；共享行 52；union 去重
行 **90**；语义操作 **34**；`function_id` 冲突 **0**；固定载荷宽 **84**，最高非零位
bit 30（active 信息 26 bit：op_class 5 + fn 8 + ext raw 9 + operand_size 4）；
`LUOP_WIDTH=162` 不变。

**mapper 派生规则（全部 90 行统一）**：
- 合法类（per-pipe）：`op_class==FP` 且 `(function_id, operand_size)` ∈ 该 pipe 的 live
  表（pipe6 = §2.3 表中 pipe6 非 `—` 的 58 个键；pipe7 = 非 `—` 的 84 个键）。
  任何其它 payload（含 VECTOR、其它 op_class、未分配/存在但本 pipe 非 live 的 FP 行、
  非法格式）→ `type_viol=1` + 8 路输出确定性安全零。
- `eu_sel = {7'b0, eu5}`；`func = 表值`；`ready_stage = 表值`；
  `imm0 = ext_func[2:0]`；`vimm = ext_func[7:3]`；`vm_bit = ext_func[8]`；
  `inst_type = {3'b0, scalar_size}`；`oper_size = scalar_size`；
  `scalar_size = FP_OPERAND_SIZE_TO_SCALAR_SIZE[operand_size]`。
- **读集冻结**：mapper 仅读 `op_class[4:0]`、`function_id[7:0]`、`operand_size[3:0]`、
  `ext_func[8:0]`；`ext_func[15:9]`、`result_mode`、`imm`、`imm_kind`、`pc_src`、
  `attributes` 为**非读取位**（扰动的 mapper 输出不变，由 invariance/mutation 覆盖）。
- 映射关系与 `uisa_fp_adapter.py` 的 `P6_LEGACY_TABLE`/`P7_LEGACY_TABLE` 单源一致。

### 2.4 84-bit 表达性结论与 STOP 守卫（oracle Q2/Q4）

**未发现任何 live 行需要 >84 bit 表达**：全部 34 操作/90 行由
`op_class(5)+function_id(8)+ext_func[8:0](9)+operand_size(4)` 完整表达（合计 26 bit
信息位，落在冻结 84-bit P2BX 布局的 [32:0] 字段范围内）；其余 P2BX 字段恒 0。
`ext_func[15:9]`（7 bit）保留未用；也不需要 100-bit 新视图或 32-bit ext_func。

> **STOP 守卫**：实现中若任何 live 行/上下文被证明需要 >84 bit（含需要移动既有
> P2BX/P2CX 位段、扩 LUOP/ext_func、或新增字段），必须立即 STOP 并上报 oracle 重新
> 裁决；禁止草案自行扩宽或改位图。

### 2.5 死 vector / dead scalar 空间登记格式（oracle Q1/Q3/Q5.3）

1. **mapper 侧**：p6map/p7map 只承认本 pipe 的 live 标量 FP 行（§2.3）；其它一切 →
   `type_viol=1` + 全部 8 路输出**确定性 0**（不是 X/latch）。
2. **显式逐行登记而非静默 default**：B2 穷举 harness 必须生成逐行接受分歧表
   （**`P2DDIV`**，参照 `P2CDIV`/P2C §4-5），每行至少含列：
   `class | opcode/context | legacy_pipe6 | legacy_pipe7 | canonical(adapter) |
   mapper_p6 | mapper_p7 | divergence_kind`；不接受仅类别描述。必须覆盖：
   - **VECTOR 死域行/opcode 空间**：golden 在 vill=0 时 legal `VECTOR/UNSUPPORTED` 与
     RTL ID illegal/永不入 VIQ 的既有分歧（`golden_rv64.py:2185-2255`；
     `ct_idu_uop_mon.v:28-60`）；以及 pipe6/7 decoder 的 `decd_vec_*` 死表行。
   - **dead scalar 行**：pipe6 中被注释的 FCVT/pseudo 行 + pipe7 中被注释的
     fdiv/fsqrt 行 + `fmv.f.x` 在 pipe6 缺失的 B32/B64 行等（即 §2.3 表中 `—` 的行）；
     以及 ID splitter 伪重写后实际可达的形态（post-split fcvt opcode，raw vimm 可为
     重写值 00001；`id_split_short.v:656-733`）。
   - **非法边界代表行**：非法 funct3/fmt/rs2、rs2 高位非零的 fcvt/fmv/fsqrt、
     `op[14]` 非法 rm、fs=0/frm 保留组合等。
3. **不做的事**：不把 `decd_vec_*` 表搬进 mapper 做“dead 逻辑等价证明”；不解除
   tie-off；不声称 vector 穷举通过；B3 报告把 vector 列为覆盖缺口并引用 tie-off 证据
   （§7/§8）。若未来开 RVV 另立 pass 并重开裁决。
4. **detector**：真实 workload 中 vector 永不进入 VIQ，`type_viol_count` 应恒 0；
   B3 需报告 live 行覆盖计数并证明 `type_viol` 未被误触发。

### 2.6 跨 pass 消费者判别式协调（冻结义务，oracle 复审标注）

oracle Q3 把 `operand_size` 定义为**所有 live FP 行**的格式（B16/B32/B64）。既有
2b p0map/p1map 对 FMV 的判别仅用 `oc==FP && opsz==B16/B32/B64`
（`core/rtl/ct_idu_uop_p0map.v:348-375`、`p1map.v:332-358`），因此其它 live FP 行
（如 fadd.s，opsz=B32）在新编码下会误命中 fmv 分支。**冻结义务**：post-freeze 2d
消费者修正必须把 p0map/p1map 的 fp fmv 分支条件收紧为
`oc==FP && fn==UISA_FN_FMV_F_X && opsz ∈ {B16,B32,B64}`（对 `fmv.h.x/w.x/d.x` 保持
既有输出；非 fmv FP 行恢复 `type_viol` + 安全零；p3map/p4map 对 `LD_FP`/`ST_FP`
不受影响；`fmv.*.x` 的 pipe0 ALU/MTVR 行为与 canonical P2BX 投影除此之外不变，遵守
Q10）。B2 必须重跑 p2b/p2c mapper 穷举并逐行证明：新 `FN`/`ext_func`/`attributes`
分配不与 p0/p1/p3/p4 分类冲突。本项需 oracle 复审确认（不构成宽度或 STOP 项）。

## 3. 传输契约（R recon 回填，事实源 `doc/arch/recon/viq-transport-recon.md`）

### 3.1 结构事实

- **双队列 pair**：VIQ0（151-bit，`[150:0]`）→ pipe6（VFPU0）；VIQ1（150-bit，
  `[149:0]`）→ pipe7（VFPU1）；各 **8 entry**（`viq0.v:525`/`viq1.v:519`、
  `viq0_entry.v:392`/`viq1_entry.v:388`）。`rf_pipe6_data[150:0]`/`rf_pipe7_data[149:0]`
  （`rf_dp.v:1169,1190`）。
- **每队双 create0/1 + 内部优先级**：create0 低址 0→7、create1 高址 7→0
  （`viq0.v:629-691`）；`entry_create_en` 按位 OR（`:702-704`）；`create_sel` 极性分段
  `[7:4]=create1_dp_en&create1_in[7:4]`、`[3:0]=~(create0_dp_en&create0_in[3:0])`
  （`:764-766`）；4→2 create mux 全 4 sel 合法（`is_dp.v:6424-6525,6699-6820`）。
- **每队单 issue 口**：队内全局 agevec 最老就绪优先（`viq0.v:1008-1055,1068-1114`），
  至多 1 entry/拍；无 type 掩码；bypass create0-only（空队+源 ready+`!ctrl_viq*_stall`
  +`!(VDIV&&vdiv_busy)`，`viq0.v:584-607,619-626,699-718`）。
- **pop/frz/flush**：RF 单弹 `ctrl_viq0/1_rf_pop_vld`（`rf_ctrl.v:1350-1351`）；
  frz_clr 仅 launch-fail `lch_fail`（`viq0.v:1146-1160`）；entry vld 清
  `rtu_idu_flush_fe/is`，entry_cnt 另清 `rtu_yy_xx_flush`（`viq0.v:514-520`；
  `viq1.v:508-514`）。
- **VL/VSEW/VLMUL 13-bit 配置快照**：留 legacy sideband（不改名不打包）；仅
  `vsew[1:0]` 作为 p6map/p7map 活组合输入（§1）；`vl=0` NOP/dynamic vset 留待 RVV。
- **调度/split/路由标记 16-bit**（`VDIV/VMUL/VMUL_UNSPLIT/VMLA_SHORT/VMLA_TYPE/VMLA/
  MFVR/SPLIT_NUM/SPLIT_LAST`）：全部留 legacy sideband；不进 canonical、不由 canonical
  派生、不参与 detector；活标量 FP 的 VDIV/VMLA/MFVR 逐拍保留。
- **LCH_RDY_VIQ0/1[15:0]**：仅 legacy/dispatch 预测（`is_dp.v:3995-4105` 生成、entry
  内 `ct_idu_is_aiq_lch_rdy_1` 维护 `viq0_entry.v:1077-1113`、`rf_dp.v:4524` 输出）；
  不 canonical 化、不进 detector；payload sibling 不得覆盖/丢失。
- **SRCV/DST/IID**：依赖/rename 侧带（45+22+7 bit）原样 legacy；不携带于 canonical
  视图、不比对。
- **No-Canonical-Home 清单（Q5/Q6/Q7 落文；151-bit 中非译码侧带）**：

| 类别 | 宽度 | 本 pass 处置 |
|---|---:|---|
| VL[7:0]+VSEW[2:0]+VLMUL[1:0] | 13 | legacy sideband；仅 `vsew[1:0]` 为 p6/p7map 活输入 |
| VDIV/VMUL/VMUL_UNSPLIT/VMLA_SHORT/VMLA_TYPE/VMLA/MFVR/SPLIT_NUM/SPLIT_LAST | 16 | legacy sideband；不进 canonical、不进 detector；控制路径原样 |
| LCH_RDY_VIQ0/VIQ1 | 16 | legacy/dispatch 预测；不 canonical 化/不比对 |
| SRCV0/1/2/SRCVM 依赖包 | 45 | legacy entry 依赖字段（含 SRCV12 switch 特化）；不携带/不比对 |
| DST_PREG/DST_VREG/DST_EREG + DST*/DST*V/DSTE_VLD | 22 | legacy rename 元数据/物理 tag；VFPU 侧带原样 legacy |
| IID | 7 | legacy ROB/年龄元数据；不改 |
| OPCODE | 32 | 保留 legacy 参照/残留（本 pass 不删）；switch 译码面不再消费（vm_bit/imm0/vimm 已 canonical） |
| `vm_bit`/`imm0`/`vimm` | 1+3+5 | **例外项：并入 canonical FP `ext_func[8:0]`**；detector 8 路含 vm_bit |

### 3.2 载荷传输（generator 站点；Q11 约束）

- **复用共享 `ct_idu_is_pipe_entry` 的既有 84-bit p2b sibling**（`x_create_p2b/x_read_p2b`），
  **不新增第三份 pipe_entry sibling**；`is_dp` 复用现有 4 槽 p2b read bus。
- `is_dp` 新增 viq0/viq1 的 4→2 create mux/投影（跟随 `ctrl_dp_is_dis_viq0/1_create0/1_sel`）、
  gated create 输出与 **ungated bypass 输出**：`dp_viq*_bypass_p2d == ungated create0 p2b
  投影`（2c oracle 增补 (b) 同形；canonical 字段只从 IS 译码字段投影，SRCV12 switch/
  bypass 特化字段不参与 p2d 投影）。
- `is_viq0/1` 与 `entry` 新增 p2d 总线/寄存器，跟随 `create_clk` / `x_create_dp_en` 与
  `entry_create_sel` 极性；`rf_dp` 新增 `rf_pipe6_p2b`/`rf_pipe7_p2b` 寄存器（各自 clk/en）
  → p6map/p7map → switch mux → p6det/p7det → VFPU 输入边界；top 连线/投影纯字段 concat
  （复用 `uisa_p2b_irN` 投影，不新增布局宏）。
- **DLB 与跨队 create 复制（Q9）**：generator 只复制 legacy 选择网（`ctrl_viq_dlb_en`
  改派 `ir_ctrl.v:1377-1408`、跨队优先级 `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1`
  `:2157-2186`、`viq0/1_viq_create0/1_entry[7:0]` 广播）；**不重算、不改写 DLB 计数逻辑**；
  B1 断言 DLB 改派与 create-entry 对应/跨队优先级。
- **RF 侧新增端口**：`rf_dp` 新增 `ctrl_rf_pipe6_inst_vld`/`ctrl_rf_pipe7_inst_vld`
  输入端口（当前不存在，2c oracle(c) 同构）及 top 接线；两 mapper 均接受 `vsew[1:0]`。
- **QueueSpec 双宽度参数化**：新增 `viq0`/`viq1`（entry=8；legacy 宽度 151/150 分离，
  字段位图按队列参数化，禁止硬编码单宽度；`width/wl` 与 `legacy_width_macro` 分离）。
- **生成器锚点/DO-NOT-EDIT**：允许共享 `is_dp/rf_dp/top/pipe_entry` 新增
  `` `ifdef UISA_P2D ``（+`` `ifdef UISA_P2D_SWITCH ``）块；复用既有 p2b singleton/sibling；
  既有 VIQ 锚点去重/避让（`vendor_surgery.py:744-752,1350-1358,2448-2454,3797-3801`）；
  所有生成块带 DO-NOT-EDIT marker。
- **硬门**：default/shadow/p2b/p2c 配置 token 净表逐位一致（P2D 块全在 ifdef 内，legacy
  `else` 行不删改）；`--emit --queue viq0/viq1`、`--check --queue viq0/viq1` 幂等
  byte-identical；`--check --queue all` 组合入口由 GEN 一并规划（缺态见 P2C-B1-REPORT
  §1.2）；LHS driver 审计。
- **pairing 证据格式**：`UISA_P2DPAIR FINAL queue=<viq0|viq1> pipe=<6|7> site=<name>
  count=<n> errors=<n>`（FINAL 按多实例 SUM；站点命名参照 2c：`is_mux`、`bypass_src`、
  `create`、`entry`、`freeze`、`stable`、`issue/pipe6|7`、`bypass/pipe6|7`、
  `replay/pipe6|7`、`q9_corner_obs`、`lch_rdy_hold` 等）。

### 3.3 Q12 断言/计数域（GEN 导出能力）

以下全部纳入 B1 pairing / 静态审计 / 定向计数；**不新增功能 RTL**，Q8 计数器为 ifdef 内
纯观测插桩（需 GEN 支持 counter 导出/额外 port）：
- **双 flush 域**：`rtu_idu_flush_fe/is` 清 entry_vld；`rtu_yy_xx_flush` 清 entry 计数器
  （`viq0.v:514-520`/`viq1.v:508-514`）——flush 组合掩蔽 detector 比对但**不复位**其计数器；
- `ctrl_viq*_stall`（MTVR，`ctrl_rf_pipe0/1_mtvr_vld`，`rf_ctrl.v:1173-1176`）保持/断言；
- `vdiv_busy` 门控（`!(VDIV && vfpu_idu_vdiv_busy)`，`viq0_entry.v:1483`/`viq0.v:587-589`）；
- **DLB 计数更新**（`viq0/1_ctrl_entry_cnt_updt_val/vld`，`viq0.v:532-536`；`ir_ctrl.v`
  改派网）纳入断言/计数与 pairing；
- **Q9/Q8 边角观察计数器**（§3.4）；
- `lch_rdy` 16-bit、VMLA 链/forward、VDIV、MFVR/MTVR 交错路径保持断言；
- 额外断言：bypass 源规则（ungated create0 p2b）、per-pipe bypass issue 读检查、
  bypass 互斥（若同时可 bypass 则断言）、双 create 同拍定向、双 flush 清空/计数。

### 3.4 Q8（`cnt==7` 双 create）`观察-表征` 冻结规范（oracle Q8）

**定性**：结构可达的 C910 实现缺陷（不是“上游不可达”），本 pass **不修 RTL、不加
门控、不掩蔽**；等价定义包含该边角下 legacy 与 switch 行为逐拍相同。（修复若需要另立
vendor-bug-fix 授权 pass。）

1. **可达性**：`ir_ctrl.v:2157-2186` 同拍可给同一 VIQ 两个 create（优先级
   `viq0_c0>viq1_c0>viq0_c1>viq1_c1`；al_2_viq0/al_3_viq01/al_4_viq01 项）；`is_ctrl.v:1485-1515`
   仅按 `!full`（cnt==8）门控，无 1_left 门控；`viq0.v:545-573`（viq1 `:539-570`）
   `full_updt/1_left_updt` 缺 `cnt==7 && create_2` 两项；同 entry 极性与 OR 写
   （`viq0.v:629-691,702-704,764-766`）→ `entry_cnt_create` 加 2 → cnt 7→9，`full=(cnt==8)`
   变 0、预测 full 丢失；高半 create1 / 低半 create0 极性决定该 entry 落盘 payload。
2. **payload sibling 逐拍复制**：必须复刻 legacy create 数据选择条件
   （`viq*_entry_create_sel` 极性分段 mux），不得 OR 合并两路、不得额外抑制；同 entry
   冲突时落盘 payload 与 legacy 所取那一路一致。
3. **B1 观测计数器（ifdef 内纯观测，不改功能；FINAL/日志导出）**——至少两个必需：
   - `q9_trig_cnt`：`!flush(fe/is/yy) && viqX_entry_cnt==4'd7 && ctrl_viqX_create0_en &&
     ctrl_viqX_create1_en` 拍数（触发条件；建议按 `!pop`/`pop` 分层以覆盖两个缺失项）；
   - `q9_conflict_cnt`：上述同拍且 `|(viqX_entry_create0_in[7:0] &
     viqX_entry_create1_in[7:0])`（同 entry 冲突）拍数；
   - 附加观测（可选、纯观测）：`q9_cnt9_cnt`（`viqX_entry_cnt == 4'd9` 拍数，直接表征
     预测 full 丢失态）。
4. **B1 pairing 断言不得假设 `create0_in`/`create1_in` 互斥**；entry create 配对断言按
   `entry_create_en = c0en&in0 | c1en&in1` 与 `create_sel` 条件公式化；禁止把 Q8
   `errors` 当硬失败（若 err 计数用于信息性站点，报告须文档化）。
5. **B3 定向用例**：填 VIQ0 至 7 entry + 同 packet 2 条 PIPE6 或 ≥3 条 PIPE67 FP + 当拍
   无 pop，记录 legacy vs switch 观察一致（同 entry OR 写、cnt→9、full 丢失、落盘 payload
   选择在两边一致）并报告该用例是否命中；若未命中，以 §4.1 结构论证 + ID 类型分布证据
   说明“可达但该 workload 未触发”，**不得**写成“结构不可达”。

## 4. 等价语义

**总原则**：canonical 扩展后默认**全比对**——每个 pipe 的 8 路输出（含 vm_bit）在每个
本 pipe live 行上逐位比对；**无掩蔽字段**（无 2c SC 类掩蔽）；`vsew∈{00,01,10,11}` 穷举
证明等价。`mapper ∘ adapter == legacy decoder` 对 live 行零 mismatch；非法/dead 行按
§2.5 逐行接受分歧表登记。

1. **live 行零 mismatch**：per-pipe live 行集合 = §2.3 表该 pipe 非 `—` 的 58（pipe6）/
   84（pipe7）行；mapper `type_viol` 在该集合上必须为 0。
2. **接受分歧表（§2.5 `P2DDIV`）**：vector 死域、dead scalar 行、非法边界行每行给出
   opcode/上下文/legacy 值/mapper 值/分类；mapper 对一切非 live-FP payload 必须
   `type_viol=1` + 安全零。B2 穷举 harness 生成逐行表作为 FINAL 证据附件。
3. **Q8 边角**：C910 实现行为，本 pass 不修不掩蔽；等价包括该边角下 legacy 与 switch
   逐拍一致（§3.4）。
4. **S5 自包含性（oracle Q5.3）**：switch 构建下 p6map/p7map 输出仅依赖 canonical P2BX
   （+vsew 输入），不读 opcode；pipe6/7 RF 面除 legacy decoder/detector 参照外无 opcode
   直读（vm_bit 已切 canonical）；提供 mapper 级自包含证明 + 集成 tie-off/扰动验证。
5. **读集与扰动**：mapper 非读取位（§2.3）扰动不改变输出；活位（8 路输出对应字段）
   翻转必须被 detector/mutation 捕获。
6. **fp 消费者协调**：p0map/p1map fmv 判别式更新（§2.6）必须作为回归前置；p2b/p2c
   mapper 穷举/fuzz/coverage 重跑零冲突。

## 5. 双 mapper + 双 detector

### 5.1 p6map / p7map 端口冻结

```
module ct_idu_uop_p6map(            // p7map 同构，pipe6/pipe7 各自实例化
  input  [83:0] p2bx,               // P2DX 编码规则（P2BX 84-bit 布局）
  input  [1:0]  vsew,               // 活组合输入（与 legacy decoder 同拍同源 VSEW 切片）
  output [11:0] eu_sel,             // [11:5] 恒 0（活标量 FP eu_sel 5-bit 一热）
  output [19:0] func,
  output [2:0]  imm0,               // = ext_func[2:0]
  output [5:0]  inst_type,          // = {3'b0, scalar_size}
  output [2:0]  oper_size,          // = scalar_size
  output [2:0]  ready_stage,
  output [4:0]  vimm,               // = ext_func[7:3]
  output        vm_bit,             // = ext_func[8]
  output        type_viol           // 非本 pipe live FP 行 → 1 + 全部输出确定性 0
);
```

- 合法类 predicate = `op_class==FP && (function_id, operand_size) ∈ 本 pipe live 表`；
  其它 84-bit payload → `type_viol=1` + 安全零（覆盖 VECTOR/其它 class/未分配 fn/非法
  格式/本 pipe dead 行）。
- `vsew` 为活组合输入（不进载荷）；标量 FP 输出 vsew-invariant；detector 不需要独立
  vsew 端口（与 legacy 同拍同输入网络）。
- 模块级 4 态/X 检查：mapper 必须确定性 default + 无 X/latch。

### 5.2 p6det / p7det 端口冻结

```
module ct_idu_uop_p6det(            // p7det 同构
  input         clk, input cpurst_b,
  input         flush,              // 组合掩蔽（不复位计数器）
  input         issue_vld,          // strobe = ctrl_rf_pipe6/7_inst_vld（含 launch-fail）
  // 8 路输出 × 3 总线 (legacy / uop / final)，字段序 = §1.1 表：
  input [11:0]  legacy_eu_sel,  input [11:0]  uop_eu_sel,  input [11:0]  final_eu_sel,
  input [19:0]  legacy_func,    input [19:0]  uop_func,    input [19:0]  final_func,
  input [2:0]   legacy_imm0,    input [2:0]   uop_imm0,    input [2:0]   final_imm0,
  input [5:0]   legacy_inst_type, input [5:0] uop_inst_type, input [5:0] final_inst_type,
  input [2:0]   legacy_oper_size, input [2:0] uop_oper_size, input [2:0] final_oper_size,
  input [2:0]   legacy_ready_stage, input [2:0] uop_ready_stage, input [2:0] final_ready_stage,
  input [4:0]   legacy_vimm,    input [4:0]   uop_vimm,    input [4:0]   final_vimm,
  input         legacy_vm_bit,  input         uop_vm_bit,  input         final_vm_bit,
  input         type_viol,          // from p6map/p7map
  output [31:0] compare_count, output [31:0] error_count, output [31:0] type_viol_count
);
```

- 端口为示意骨架；逐字段三总线命名 `<legacy|uop|final>_<field>` 机械生成，最终位宽/
  排序以 B2 实现冻结为准（生成器 field-table 驱动）。
- strobe = `ctrl_rf_pipe6_inst_vld`/`ctrl_rf_pipe7_inst_vld`（含 launch-fail 尝试，
  `rf_ctrl.v:974-1016`）；flush 组合掩蔽、不复位计数器；X 检查覆盖全部三总线（含
  legacy/uop/final）；**无 SC 类掩蔽字段**。
- 计数语义冻结：`compare_count` = strobe 有效且未 flush 拍数；`type_viol_count` =
  type_viol 有效且未 flush 消隐拍数；`error_count` = 全部不等比对项累加（`!==`，X 计错）。
- FINAL 行格式：`UISA_P2DDET FINAL pipe=<6|7> compares=<n> errors=<n> type_viol=<n>`
  （多实例聚合 SUM）。
- mux 在 detector 比对点上游、RF decoder 输出边界；switch 构建 mux 切 mapper 路径；
  **`vm_bit` final 源**：parallel = legacy `opcode[25]`，switch = canonical
  `ext_func[8]`；`opcode[25]` 在 switch 译码面被切断，opcode 仅留 detector 参照/残留。
- `legacy_*` 作为被比对参照来自 legacy decoder/opcode[25] 直读；`uop_*` 来自 mapper；
  `final_*` 为 switch mux 终值。

## 6. 证明架构（oracle Q1/Q3/Q5.3/Q12）

**证明目标**：`mapper ∘ adapter == legacy decoder` 在 live 标量 FP 域成立 + mapper-universe
安全 + 死域显式登记。设施：例化 `ct_idu_uop_rv64` 喂 p6map/p7map；opcode（+context）喂
legacy pipe6/pipe7 decoder；比对函数与 p6det/p7det **同源单表**。上下文：
`fs∈{0,1,2,3}`、`frm∈{0..7}`、`vill/cskyee`（FP 输出不依赖 vill/cskyee；fs/frm 只经
合法性门控）；vsew∈{0,1,2,3}。

### 6.1 B2 穷举因式分解（精确计数表由 B2 冻结并在报告中给出，参照 2c §6）

已核验：decoder 标量行选键仅依赖 11 bit（OP-FP）或 4 bit（FMA） + raw 侧带；规范
（`uisa_fp_adapter.py` 自检）显示 **90 个 adapter 合法模式 ↔ 90 个 union live 解码行
双射**（pipe6 58 + pipe7 84，共享 52）。建议因式分解（B2 定稿）：

| 域 | 因子 | 计数（每 pipe，×vsew 4 另乘） |
|---|---|---:|
| FP-ROW 非 FMA 行/raw 全类 | 行类 2^11（`{op[31:25],op[21:20],op[13:12]}`）× raw `op[14]`(2) × `rs1`(2^5) | 131,072 |
| FP-RS2H 合法性边界 | 2048 行类 × rs2 高位 3 bit（8） | 16,384 |
| FP-CTX 合法性边界 | 2048 行类 × fs(4) × frm(8)（rm=7/frm 保留组合定向加测） | 65,536 |
| FMA 行/raw 全类 | opcode(4) × fmt(4，含非法 11 分歧) × funct3(8) × rs1(2^5) | 4,096 |
| FMA 侧带 | rs2/rs3/rd 扰动代表（读数集不变性） | 代表向量 |

合计建议必需比对 ≈ (131,072+16,384+65,536)×4 vsew = 851,968 /pipe + FMA 16,384 /pipe
≈ **1.74M（两 pipe）**；可选完整 2^20 OP-FP raw 闭包（×rs2 高位 3）×4 vsew = 4.19M/pipe。
全部为有限域；B2 在 FINAL 报告冻结精确计数表（2c §6 同格式）。**含 ID splitter 伪重写
形态**：fcvt type0/type1 post-split opcode（`id_split_short.v:656-733`，type1 pipe7 片
`op[19:15]=5'b00001`、低 12 bit 改写；row-select/raw 归类不变，vimm 由 raw ext_func 携带）。

### 6.2 强制专项

- **mapper-universe fuzz**：84-bit 结构扫描（`op_class × fn`）+ 随机 payload × vsew 4：
  无 X/latch、确定性 default、type_viol+安全零、无静默 default、live 行全分类。
- **invariance/读集扰动**（2b §9-4 方法）：`rd`、`rs` 高/低未读位、`ext_func[15:9]`、
  `attributes`、`imm`、`imm_kind`、`pc_src`、`result_mode`；修改非读取位 mapper 输出
  不变（detector 可按需计数）。
- **mutation 矩阵**：8 路输出逐位翻转必报错（含 `eu_sel[11:5]` 高位、`vm_bit`、
  `imm0`/`vimm`）；type_viol/X/flush/strobe 翻转定向失败；ext_func 非读取位翻转不报错
  但计数；vsew 翻转（标量 FP 全输出不变，按分类）；`p6map/p7map` 表项翻转必报错。
- **接受分歧表（`P2DDIV`，§2.5）逐行验证**：mapper type_viol+安全零；legacy x/定义行
  不参与比对；B2 FINAL 附件提交。
- **Q8 可达性/观察计数**：结构论证 + B1 观察计数器导出；B3 定向用例尝试触发（§3.4）。
- **lch_rdy/VMLA/VDIV/MTVR hold**：lch_rdy 16-bit 原样保留（payload sibling 同拍同
  enable）；VMLA 链（含标量 FMA）、VDIV busy、MFVR/MTVR 交错路径保持断言/定向。
- **bypass/dual-create/双 flush 断言**：bypass 源规则（`dp_viqX_bypass_p2d == ungated
  create0`）、per-pipe bypass issue 读检查、bypass 互斥、双 create 同拍定向、双 flush
  域清空/计数（`rtu_idu_flush_fe/is` 与 `rtu_yy_xx_flush`）、DLB 改派/跨队优先级。
- **payload 稳定性断言**：`vld && !x_create_dp_en` 期间 payload 稳定；issue 读 == 选中
  entry payload；create 时 `x_create_dp_en → p2d == (create_sel ? create1 : create0)`。
- **P2B/P2C 回归**：跑 p0map/p1map 穷举证明新 `FN`/`ext_func`/`attributes` 分配不与既有
  分类冲突；含 §2.6 的 p0/p1 `FMV_F_X` 判别式修正验证；p3/p4 的 `LD_FP`/`ST_FP` 不变。
- **S5 自包含**：mapper 级自包含证明（switch mapper 仅读 canonical P2BX + vsew，不读
  opcode）+ 集成 tie-off/扰动验证。
- **穷举可行性评估**：标量 FP 解码空间小且有限（§6.1，必需 ≈1.7M、全闭包可达 4M 级），
  **可做全穷举、无需抽样**；B2 以精确因式分解计数表冻结。

## 7. 矩阵与 trace

### 7.1 构建矩阵（defines：`UISA_P2D` / `UISA_P2D_SWITCH`）

| 构建类型 | defines | 说明 |
|---|---|---|
| default | （无） | 无 canonical P2D；token 净表冻结 baseline |
| shadow | `UISA_SHADOW` | 与前代一致 |
| p2dparallel | `SHADOW + P2 + P2B + P2C + P2D` | P2D 复用 P2BX 84-bit 布局/p2b sibling，**依赖 P2B**（及矩阵层级前置） |
| p2dswitch | 上述 + `P2_SWITCH + P2B_SWITCH + P2C_SWITCH + P2D_SWITCH` | switch mux 切 mapper 路径；`opcode[25]` 切断 |
| p2donly | 不纳入默认矩阵 | P2D 不自包含（依赖 P2B sibling/投影）；若未来要求 only 需自包含并另裁 |

- 组合交互：P2D 块全部在 `UISA_P2D`/`UISA_P2D_SWITCH` 内，不得依赖 P2C 才定义的信号；
  不改变 P2A/P2B/P2C 既有输出/宏；`` `include "uisa_defs.v" `` 沿用既有 guard 模式。
- 强制硬门：default/shadow/p2b/p2c token 净表逐位一致；`--check --queue viq0/viq1` 幂等；
  `--check --queue all` 组合入口规划并验证；P2D 代码不得使 P2C-only/2b 构建行为变化。

### 7.2 定向用例与 tracecmp（B3）

- 新增定向用例（`smart_run/tests/cases/`）：`p2d_fp_matrix`（H/S/D × OP-FP/FMA × rm/fmt
  边界）、`p2d_fp_convert`（fcvt/fmv/fclass/fle/flt/feq × illegal，含 dead fcvt
  divergence 说明）、`p2d_fp_fma_chain`（FMA 链 + vmla forward + fmv/mtvr 交错）、
  `p2d_viq_fill`（>8 同队依赖 FP 触发 freeze/replay、双 create 同拍、bypass 与 entry
  两路）、`p2d_viq_dlb`（VIQ01 混合触发 DLB 双队列均衡）、`p2d_vdiv_busy`
  （fdiv/fsqrt 背靠背 + VDIV busy 阻塞）、`p2d_q9_corner`（§3.4 边角尝试触发）。
- 扩展 `ci/p2a/run_p2a.sh` 支持 `p2dparallel`/`p2dswitch`（+可选 p2donly，若自包含）；
  tracecmp legacy-vs-switch 至少 `ISA_FP` + 新用例；配对站点聚合 count>0、errors=0；
  detector compares>0、errors=0、type_viol=0；shadow 回归 5/5 error=0 violations=0。
- **vector 覆盖缺口**：B3 报告把 vector 列为“当前 RTL 不可达/未覆盖”缺口，引用 tie-off
  证据（§0/§8），不得声称 vector 穷举通过。

## 8. opcode 残留清单（本 pass 显式不切）

- **legacy decoder/detector 参照**：`ct_idu_rf_pipe6/7_decd` 输入 `opcode+vsew` 保留
  （`rf_dp.v:4763-4764,5169-5170`）；VIQ entry OPCODE[31:0] 继续随 legacy 载荷搬运
  （`viq0_entry.v:674-736` 等），本 pass 不删字段。
- **`vm_bit`**：switch 构建 final 源已切 canonical `ext_func[8]`；parallel 保持
  `opcode[25]`（`rf_dp.v:4857,5263`）；`opcode[25]` 在 switch 译码面不再消费。
- **`imm0`/`vimm`**：switch 构建由 canonical `ext_func` 供给；opcode 直读仅作 legacy
  decoder/detector 参照。
- **其余侧带**：No-Canonical-Home 清单（§3.1）全部原样 legacy：VL/VSEW/VLMUL（仅
  `vsew[1:0]` mapper 活输入）、调度 16、LCH_RDY 16、SRCV 45、DST 22、IID 7。
- **vector tie-off 证据与缺口登记**：`id_decd.v:2839,794`；`pipe6_decd.v:478`/
  `pipe7_decd.v:485`；`cp0_regs.v:2589-2591,2614`；`ct_idu_uop_mon.v:28-60`；
  `golden_rv64.py:2179-2255`。死 vector 空间按 §2.5 登记，不做功能等价声明。
- **fmv.f.x 路由注记**：`fmv.{h,w,d}.x` 实际 ID 路由 ALU（`id_decd.v:1807,1963,2116`；
  Q10 属 2b 范围），pipe6/7 decoder 保留非注释 scalar 行（`pipe6_decd.v:820`、
  `pipe7_decd.v:613,763,793`）；2d canonical 表覆盖这些 decoder 行以在 decoder 面穷举
  中零失配，实际 VIQ 活流不含 `fmv.f.x`；pipe0 行为由 §2.6 fn 判别式保持。

## 9. 冻结前置条件（oracle 复审后闭合）

1. ~~R lane recon~~ **✅** `doc/arch/recon/viq-transport-recon.md`（commit `85496d9`）。
2. ~~oracle 裁决 v1.0~~ **✅** `doc/arch/recon/viq-transport-adjudication.md`（Q1–Q12）。
3. ~~2d-G GEN 可行性~~ **✅** `doc/arch/recon/viq-gen-feasibility.md`（条件 GO）。
4. **2d-A（本 lane）**：本契约（§2.3 逐行表 + §2.2 分配）+ `uisa_spec.py` 加法 FP
   `FN`/域表 + `uisa_fp_adapter.py`（adapter draft + mapper 表 + `--selfcheck` 证据）+
   `P2D-A-NOTES.md`。**注**：`uisa_spec.py` 新增 FN 后 `uisa_gen --check` 会显示
   `uisa_defs.v` DRIFT（新增 `UISA_FN_*` 宏）；本 lane 按写入范围约束未改生成文件，
   post-freeze GEN/B1 首件必须重生成并令 `uisa_gen --check` match（无布局变化）。
5. **§2.6 p0/p1 fmv 判别式修正**（消费者侧）：B2/回归前闭合并重跑 p2b 穷举；需
   oracle 复审确认文本。
6. **shadow monitor 回归 5/5 PASS**（error_count=0 violations=0）与 oracle 复审
   verdict 取得后冻结。

## 10. lane 划分与验证所有权

- **2d-A（本 lane，完成）**：canonical 编码层/harness 证据（§2/§9-4）；交付契约、
  `uisa_spec.py` 加法、`uisa_fp_adapter.py`、`P2D-A-NOTES.md`。验证所有权：
  `uisa_fp_adapter.py --selfcheck`（RTL 行全解析对照、fn 无碰撞、≤84 bit 守卫）。
- **GEN lane（冻结后首件）**：生成器 viq0/viq1 QueueSpec（双宽度/单口/双 create/
  跨队/DLB/双 staging）、is_dp/rf_dp/top/pipe_entry p2d 投影与 mux/detector 接线、
  Q8/Q12 观察计数器导出、`--emit/--check --queue viq0/viq1/all`、锚点去重/DONOTEDIT、
  build matrix 钩子。验证所有权：anchors 唯一性、`--check` byte-identical、default/
  shadow/p2b/p2c token 净表一致、LHS driver 审计、P2D 组合构建可编译。
- **B1 结构 lane**：载荷传输应用 + pairing 断言（create/entry/freeze/issue/bypass/
  replay/lch_rdy_hold/q9_corner_obs）、bypass 源规则、双 create、DLB、双 flush 域、
  MTVR/vdiv_busy/VMLA/VDIV 保持、§2.6 p0/p1 判别式修正的回归接线。验证所有权：
  `UISA_P2DPAIR FINAL` 站点 count/errors、静态驱动审计、token 硬门、flush/DLB/corner
  计数。
- **B2 译码面 lane**：p6map/p7map + p6det/p7det、§6.1 穷举（B2 冻结精确计数表）、
  mapper-universe fuzz、invariance/read-set、mutation、`P2DDIV` 接受分歧表、S5 自包含、
  p2b/p2c mapper 回归（含 §2.6）。验证所有权：live 行零 mismatch、`UISA_P2DDET FINAL
  compares/errors/type_viol`、mutation 矩阵、`P2DDIV` 行表、p2b/p2c 回归零冲突。
- **B3 验证 lane**：定向用例（§7.2）+ `run_p2a.sh` 矩阵扩展 + tracecmp（`ISA_FP`+
  新用例）+ shadow 回归 + Q8 定向尝试 + vector 覆盖缺口报告。验证所有权：用例/
  矩阵/trace/shadow 报告、pairing/detector 聚合日志解析、覆盖缺口声明。
- 依赖：R ✅ → oracle v1.0 ✅ → 2d-A ✅ + 2d-G ✅ → oracle 复审 + shadow 回归 →
  freeze → GEN 首件 → B1/B2 并行 → B3 收口。
