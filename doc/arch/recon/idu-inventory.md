# IDU 接口盘点（recon，2026-12-28）

> 来源：explorer lane `idu-recon`。所有路径相对
> `C910_RTL_FACTORY/gen_rtl/idu/rtl/`。file:line 引用为重构设计的锚点证据。

## 1. 流水级地图

`IFU ibuf → ID（译码+split/fence 展开）→ IR（重命名/依赖查询/分配ID）→ IS（dispatch/发射队列与 ROB/PST 建立）→ RF（每 pipe 重译码 + PRF 读/旁路）→ 执行单元`

| 级 | 角色 | 关键数据 |
|---|---|---|
| ID | 3 路 73-bit IFU 字 → 译码/split/fence 组合展开 → 4 路 178-bit IR 字 | `ct_idu_id_dp.v:583-600` 输入寄存器；输出 `dp_id_pipedown_inst0..3_data[177:0]` + 17-bit dep_info |
| IR | ID→IR 边界寄存器；整数/FP/向量重命名；178-bit → 271-bit IS datagram | `ir_inst0..3_data[177:0]` 寄存器 `ct_idu_ir_dp.v:1323-1341`；输出 `dp_ir_inst0..3_data[270:0]` |
| IS | dispatch：锁存 271-bit、计算 ROB/PST 字段、分配 IID/PID、写 AIQ0/1/BIQ/LSIQ/SDIQ/VIQ0/1 | `ct_idu_is_pipe_entry` 存 271-bit；队列载荷宽 AIQ0 227 / AIQ1 214 / BIQ 82 / LSIQ 163 / SDIQ 27 / VIQ0 151 / VIQ1 150 |
| RF | 每 pipe 寄存 + pipe decoder 重译码 + PRF/旁路 | pipe0/1/2/3/4/6/7 有 decoder；pipe5（SDIQ）无 decoder，仅 27-bit 包 |

## 2. ID→IR 边界信号

- 4×178-bit IR 字 + 17-bit dep_info + 4 valid + gateclk，总计约 **734 bits/cycle**。
- IR 字布局定义：`ct_idu_id_dp.v:442-499`（镜像 `ct_idu_ir_dp.v:1089-1140`）。
- 关键分组：
  - **原始 opcode `IR_OPCODE[31:0]` at [31:0]** —— 穿透边界并一路活到执行。
  - PC/长度/元数据：`IR_PC` 14 bit at [167:153]（**只有 14 位 PC 低偏移**，非全 PC）、`IR_LENGTH` bit118、`IR_VL/VSEW/VLMUL/VMB` 向量元数据、`IR_NO_SPEC`、`IR_BKPTA/B`、`IR_INTMASK`。
  - 异常：`IR_EXPT` 向量 + valid、`IR_ILLEGAL`。
  - 指令类别 `IR_INST_TYPE[9:0]` one-hot（ALU/BJU/MULT/DIV/LSU_P5/LSU/PIPE67/PIPE6/PIPE7/SPECIAL）。
  - split 元数据：`IR_SPLIT`、`IR_SPLIT_LAST`、`IR_SPLIT_NUM[6:0]`、`IR_IID_PLUS[3:0]`。
  - 操作数规格：整数 `DST/SRC0/SRC1 REG[5:0]+VLD`、`SRC2_VLD`；FP `DSTF/SRCF0..2`；向量 `DSTV/SRCV0/1/2/VM`。
  - `IR_MLA/MOV/FMLA/FMOV/VMLA` move/merge 消除提示位。

### Opcode 穿透链（核心证据）

`IR_OPCODE` → IR 寄存器 → `ct_idu_ir_decd` 重译码输入 → `IS_OPCODE`（271-bit 字 bit31:0）→ IS pipe entry 存储 → 每个发射队列的 OPCODE 字段 → RF pipe 寄存器 → **RF pipe decoder 重译码输入**（`ct_idu_rf_dp.v:2212/2508/2733/2965/3203/3820/4226`）→ 执行单元/CP0（`idu_iu_rf_pipe0_opcode`、`idu_cp0_rf_opcode`、`idu_lsu_rf_pipe4_inst_code`）。

合成 split/fence 字也把重写的 32-bit opcode 放进同一字段。

## 3. 重复译码地图

同一 32-bit opcode 被重复译码 **5 次**：

1. **ID decoder**（`ct_idu_id_decd.v` ×3）：长度、寄存器索引/valid、`inst_type[9:0]`、split/fence 分类。**不输出立即数/funct 功能选择**。
2. **split/fence 展开器**（`ct_idu_id_split_long/short.v`、`ct_idu_id_fence.v`）：为重写指令重解析 opcode。
3. **IR decoder**（`ct_idu_ir_decd.v` ×4，`ct_idu_ir_dp.v:1892-2003`）：从 `x_opcode` 解析 load/store/rts/pcall/bar/csr/ecall/fp/vec 等 dispatch/ROB 分类。
4. **RF pipe decoder** ×7：重新提取立即数（U/I/S/B/J/C 格式）、funct 功能、LSU size/type/offset/atomic、RVV/FPU func/eu_sel。
5. 执行单元/CP0 仍收到原始 opcode。

### RF pipe decoder 一览

| decoder | pipe/queue | 输出 |
|---|---|---|
| pipe0 | AIQ0→IU ALU/DIV/SPECIAL/CP0 | eu_sel[3:0], func[4:0], imm[5:0], sel[20:0], src1_imm[63:0] |
| pipe1 | AIQ1→IU ALU/MULT | eu_sel[1:0], func, mult_func[7:0], imm, sel, src1_imm |
| pipe2 | BIQ→BJU | func[7:0], offset[20:0]（B/J/C 立即数） |
| pipe3 | LSIQ load | atomic/fls/ldr/size/type/offset[11:0]/shift/sign_extend |
| pipe4 | LSIQ store/atomic/fence/MMU | fence_mode/icc/flush/mmu_req/size/type/sync_fence… |
| pipe6/7 | VIQ0/1→VFPU | eu_sel[11:0], func[19:0], vimm, oper_size, ready_stage |

## 4. LENGTH → PC offset 链（重构要点）

- `decd_length = (x_inst[1:0]==2'b11)` —— 唯一定义点 `ct_idu_id_decd.v:400-401`。
- IS 换算：`IS_SPLIT||IS_BJU → 0; LENGTH ? 2 : 1`（`ct_idu_is_dp.v:2359-2373`），**单位是 halfword**。
- ROB folding：多条指令共 entry 时 offset 求和（`ct_idu_is_dp.v:2426-2430` 等）；`ROB_PC_OFFSET[2:0]` at `ROB_WIDTH` bits [6:4]。
- RTU：`ct_rtu_rob_entry.v:451,471,513` 存 `pc_offset[2:0]`，退休时 `retire_inst*_create_data[22:20]`。
- BIQ 另拷一份 `BIQ_LENGTH` 给 BJU（`ct_iu_bju.v:577`）。
- **结论：16/32-bit 假设以「halfword 单位的 3-bit 偏移」编码进 ROB，整个 PC 恢复体系依赖它。变长 ISA（m68k 2–22 字节）必须改为按 macro 元数据存 sequential PC 或字节长度。**

## 5. 寄存器/重命名/依赖模型

- 整数 RAT：33 entries（reg0=x0 硬wired `13'b0111000000011` `ct_idu_ir_rt.v:827-835` + reg1..32）；**reg32 是 split 用的合成临时寄存器**。
- x0 假设：ID 检测 `dst==0` → `IR_DST_X0`；IR 抑制物理分配 `& rtu_idu_alloc_preg`（`ct_idu_ir_dp.v:1484-1487`）。**这是强 RISC-V 耦合，µISA 化时需由 RegisterModel 插件决定 zero-register 语义。**
- 物理寄存器：整数 PRF 96 entries（7-bit tag）；FP/vector 物理 64 entries（6-bit）。分配 4-wide/class。checkpoint 恢复总线 int 224/FP 192/VREG 192/EREG 5 bit。
- FRT：无 f0 特判；vrt 全部 stub（ties off），向量重命名实际未启用。
- 依赖矩阵：17-bit dep_info（slot pair masks），entry 级 wakeup 比较而非全 CAM。

## 6. Split 机制（最贴近 macro→µop 的现存机制）

### short splitter（2 pieces，`ct_idu_id_split_short.v`）

- type0 JAL/JALR rd≠0 → auipc-like link + branch。
- type1 FP compare/convert → fp op 写 f32 + cvt/mv 读 f32。
- type2 C910 indexed load/store（cskyee）→ 地址更新 + load/store。
- type3 C910 双载 load/store → 两次访问。
- type[6:4] tie-off，vector 2-piece 路径 dormant。

### long splitter（≤4 pieces/周期，aq+rl AMO 跨 2 周期 5 pieces，`ct_idu_id_split_long.v`）

- 唯一激活 type0 = AMO/LR/SC。pieces：`fence_rl / amoload / amoalu / amostore / fence_aq`。
- 组合：LR/SC 1–3 pieces；AMO split 3–5 pieces；FSM `AMO_IDLE/AMO_SPLIT` + stall。
- piece 间依赖用 `amo_dep_info` 显式链；`IR_IID_PLUS` 决定 ROB IID 偏移；`IS_SPLIT → PC_OFFSET=0` 使 pieces 共享父 PC。
- **大量 vector/Zvlsseg split 逻辑 dormant 但存在（`ct_idu_id_split_long.v:1600-7370`）。**

**设计启示**：现有 split 通过「重写为合法 RISC-V 指令位流」实现， µop 化后 pieces 应直接生成为 logical µop 序列，无需再伪造 opcode —— 这正是用户所说「不建议把 RISC-V 当内部 µISA」的现地证据之一。

## 7. 位宽清单（每槽位）

| 边界 | 宽度 |
|---|---|
| IFU→ID | 3×73 = 219 bit |
| ID→IR | 4×178 + 17 dep + 5 ctl ≈ 734 bit/cycle |
| IR→IS | 4×271 + 24 match + 52 ctrl-bundle + 5 ≈ 1165 bit/cycle |
| IS→queues | AIQ0 227 / AIQ1 214 / BIQ 82 / LSIQ 163 / SDIQ 27 / VIQ0 151 / VIQ1 150（均含 OPCODE[31:0]） |
| IS→ROB create | 4×40 bit |

## 8. 其余 RISC-V 耦合点

- CSR/fence/系统指令识别：`ct_idu_id_decd_special.v:188-223`、`ct_idu_id_fence.v:375-429`（合成固定 opcode `0x0ff0000f`/`0x01b0000b`）。
- T-HEAD 扩展：`cp0_idu_cskyee` indexed load/store、custom sync/dcache；`cp0_yy_hyper`。
- 向量元数据 VL/VSEW/VLMUL 全线穿透；`ct_idu_ir_decd.v:517-658` RVV 译码。
- `IR_PC` 只有 14 bit（相对偏移），PC 高位由别处重建 —— Pass 3 需查明全链。

## 锚点引用 top-10

1. `ct_idu_id_dp.v:421-520` — ID/IR/dep 位域常量总表
2. `ct_idu_id_dp.v:955-1169,1582-1678` — ID 打包与 split/fence mux
3. `ct_idu_ir_dp.v:1089-1140,1859-1914,2074-2164` — IR 布局/重译码/271-bit 展开
4. `ct_idu_id_decd.v:380-401,476-543` — 长度与寄存器域译码
5. `ct_idu_id_decd_special.v:73-223` — split/fence/AMO/系统指令分类
6. `ct_idu_id_split_long.v:1115-1160,1493-1580,7384-7420` — AMO pieces 与 FSM
7. `ct_idu_id_split_short.v:285-355,1206-1274` — short pieces
8. `ct_idu_is_dp.v:2359-2373,2492-2560,2974-3023` — PC offset/ROB create/IID_PLUS
9. `ct_idu_rf_dp.v:2200-4227` — 7 路 RF 重译码
10. `ct_idu_ir_rt.v:827-844,2436-2442` / `ct_idu_ir_frt.v:2946-2957` / `ct_idu_ir_vrt.v:487-512` — x0 硬wire、RAT 结构、向量 RAT stub
