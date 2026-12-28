# RTU / LSU / CP0 / MMU ISA 耦合盘点（recon，2026-12-28）

> 来源：explorer lane `rtu-lsu-recon`。路径相对 `C910_RTL_FACTORY/gen_rtl/`。

## 1. ROB 结构

- 64 entries，40-bit entry payload（`ct_rtu_rob_entry.v:168-195`），4 create/cycle，3 retire slots/cycle。
- **Folding**：单 entry 最多折叠 3 条架构指令（`INST_NUM[1:0]`/`CMPLT_CNT[1:0]`）；仅 aiq0/1、viq0/1 类可折叠；排除 special/split/intmask/SRT/rob_fold_disable（`ct_idu_ir_ctrl.v:2396-2540`）。
- entry 字段 ISA 耦合：
  - `PC_OFFSET[2:0]` bits[6:4] —— **halfword 单位的 16/32-bit 编码**（1=16bit, 2=32bit, 0=split/branch），折叠时求和。
  - 向量域：`VL[7:0]`、`VSEW`、`VLMUL`、`VSETVLI`、`VEC_DIRTY`、`VL_PRED`。
  - `FP_DIRTY`、`RAS`、`PCFIFO`、`BJU`、`INTMASK`、`SPLIT`、`LOAD/STORE`、T-HEAD 硬件断点 4 bits、`NO_SPEC_*`。
- PC 重建链：`cur_pc[38:0]` = PC[39:1]；分支取 pcfifo next_pc；`bju_inc_pc = cur_pc + {length,!length}` **只能是 +2/+4**（`ct_rtu_rob_rt.v:2232-2242`）——第二处 16/32-bit 硬编码。
- per-slot PC：slot0=cur_pc；slot1=slot0+pc_offset0；slot2=+pc_offset0+pc_offset1。

## 2. 退休/提交流

- slot0 可带异常/中断；slot1/2 永远 normal，且依赖 slot0/1 complete && !abnormal（`ct_rtu_retire.v:1160-1164`、`ct_rtu_rob_rt.v:2626-2640`）。
- 完成匹配：7 个完成源（iu pipe0/1/2、lsu pipe3/4、vfpu pipe6/7）按 **IID 比较**。
- 三层提交语义：
  1. **物理写回**（PST wb）；
  2. **架构退休**（PST release/free 旧映射，`retire_inst*` valids）；
  3. **commit 脉冲**（`rob_commit0/1/2` + IID，flopped 晚一拍）——LSU SQ/RB 据此释放访存副作用，CP0 IUI 据此序列化 CSR 副作用（`ct_cp0_iui.v:1079-1092`）。
- flush FSM：`FLUSH_IDLE/IS/FE/WF_EMPTY/BE/IS_BE/FE_BE`；mispredict 只 flush IS/BE，异常 flush FE+BE；恢复经 PST recover 总线回 IDU RAT。
- SRT（single-retire）模式：had/cp0 触发，禁 fold、禁 slot1/2。

## 3. 异常模型耦合

- **单一 70-bit 异常槽**（非每 entry）：`EXPT_WIDTH=70`（`ct_rtu_rob_expt.v:313`），含 vstart/efpc/mtval[39:0]/expt_vec[3:0]/iid 等；pipe4/3/2/0 的 abnormal 按 IID 年龄仲裁，最老者占槽。
- 分支 mispredict 也走异常槽字段（jmp/bht_mispred）。
- **expt_vec 只有 4 bit**；bit5 = 中断位。mcause 数值直接硬编码于 RTL：IFU 取指 12/1（`ct_ifu_ibuf.v:7800-7814`）、illegal=2、ecall 8/9/11、ebreak=3、load misaligned 4、store 6、page fault 13/15、access fault 5/7、async 5、中断码 = RISC-V 标准（MSIP=3/MTIP=7/MEIP=11/SSIP=1/STIP=5/SEIP=9…）。
- mtvec/stvec：vectored 模式只对中断加偏移 `base+{vec,1'b0}`（`ct_ifu_vector.v:222-229`）。
- split-spec-fail 专用 FSM（`ct_rtu_rob_expt.v:657-748`）——折叠/拆分与退休的关键微架构交互。

## 4. CP0 / 特权态

- ~226 个 CSR 地址 decode，扁平寄存器堆（非通用 CSR file）。`ct_cp0_regs.v` 4394 行。
- RISC-V 架构组：m/s/u 标准 CSR + FP/V；T-HEAD 扩展组：mxstatus/mhcr/mcor/mhint*/mcins/mcindex/sm* 等。
- CSR 执行：IDU 译码后经 IU pipe0 进 CP0 的 4 状态流水线（IDLE/EX1/EX2/EX3），commit0 IID 匹配才允许副作用（`ct_cp0_iui.v:1096-1160`）。
- **无通用微码 store**；assist 类机制全是硬连序列器：AMO splitter、vector split、misaligned split、CSR 小流水。

## 5. LSU ISA 耦合

- **小端硬连，无任何 endianness 参数**：byte-lane 逻辑 `le_bytes_vld`、rot_data 右旋（`ct_lsu_ld_ag.v:911-958`、`ct_lsu_rot_data.v:48-68`）；cp0 里 endian 逻辑被注释掉（`ct_cp0_regs.v:4084-4088`）。**m68k BE 支持是必须新建的机制，不是配置。**
- 对齐：AG 检查 size/低位；misaligned 在 `cp0_lsu_mm=1`（默认）时硬件拆两次访问（`unalign_2nd` LSIQ entry + `secd`），否则异常 4/6；atomic/vector misaligned 永远异常。
- AMO：**LSU 内无原子执行**，全靠 IDU split 成 LR+ALU+SC+fence µop 序列；LSU 侧 `inst_type[1:0]` 区分 load/LR/SC。
- LR/SC reservation：单一全局 lock monitor `ct_lsu_lm.v`，靠 snoop/victim/flush 清。
- fence：译码把 pred/succ 粗化为 `fence_mode` 1111/1100 两类；WMB/BIU 屏障有序释放。fence.i/sfence.vma 走 ICC 失效路径而非 ordering。
- commit-release：SQ entry 须 `cmit`（rtu commitN IID 匹配）+ data_vld 才 pop 进 WMB；`all_commit_data_vld` 反压 RTU flush 排空。
- D-cache 64KB 2-way 在 LSU 流水控制之外（`ct_lsu_dcache_top`），LFB 8/RB 8/WMB 8/SQ 12/LQ 16。

## 6. MMU

- **Sv39 硬连**：VADDR 39/PADDR 40/PTE_LEVEL 3，无 sv48/57；satp 只接受 mode 8。
- PTE 检查含 T-HEAD 属性位（So/C/B/Sh/Sec/RSW）；**无硬件 A/D 更新**，A=0 或 store&&D=0 直接 fault。
- PTW 借用 LSU 访存通路（mcic）——MMU↔LSU 紧耦合。
- TLB：IUTLB 32 + DUTLB 16+1 + JTLB 1024（4-way×256）。
- **MMU 在 ct_core 之外**（ct_top 层），与 core 间大量信号跨核边界。

## 7. 退休宽度事实表

| 事实 | 证据 |
|---|---|
| 64 ROB entries | `ct_rtu_rob.v:1644-3849` |
| 4 create / 3 retire slots per cycle | `ct_rtu_rob.v:4412-4474`、`rob_rt.v:2623-2744` |
| fold ≤3 instr/entry，仅 aiq/viq 类 | `ct_idu_ir_ctrl.v:2396-2540` |
| 理论峰值 9 架构指令/cycle 计数，dispatch 4 宽是瓶颈 | `rob_rt.v:1921-1935` |
| Macro-ROB entry ≠ 1 架构指令（今天） | entry layout + retire 决策粒度 |

## 8. 顶层连接

`ct_core` 内：ifu/idu/iu/vfpu/lsu/cp0/rtu；`ct_top` 层：mmu/pmp/biu/had/hpcp/rst/clk。
插件边界切口必须覆盖：(a) rtu↔cp0 异常/EPC/mtval/int 接口；(b) rtu→ifu/idu/iu/lsu flush/retire/PC 与 idu→rtu dispatch/alloc/PST；(c) cp0→mmu/lsu/ifu/idu/iu 配置输出；(d) mmu 在 core 外、`rtu_mmu_*`/`mmu_xx_mmu_en` 跨核边界。

## 锚点引用 top-10

1. `ct_rtu_rob_entry.v:168-195,307-388` — 40-bit entry 布局 + fold 完成逻辑
2. `ct_rtu_rob.v:4412-4474,5852-5919` — 占有率/IID staging
3. `ct_rtu_retire.v:1160-1207,1874-1988,2075-2167` — retire 资格/flush FSM/async expt
4. `ct_rtu_rob_rt.v:2340-2392,2623-2744` — PC 重建/commit 输出
5. `ct_rtu_rob_expt.v:313,447-475,657-748` — 70-bit 异常槽/年龄仲裁/SSF FSM
6. `ct_idu_ir_ctrl.v:2396-2540` + `ct_idu_is_dp.v:2359-2374` — fold 契约 + PC_OFFSET 编码
7. `ct_cp0_regs.v:1145-1361,1982-2052,4094-4261` — CSR 图/trap 更新/输出面
8. `ct_cp0_iui.v:805-1076,1079-1160,1577-1626` — CSR decode/commit 门控/中断优先级
9. `ct_lsu_ld_ag.v:874-958,1203-1216` + `ct_lsu_sq_entry.v:1003-1095` — 对齐/LE/commit-release
10. `ct_mmu_ptw.v:250-264,665-764` + `ct_mmu_regs.v:631-706` — sv39 PTW/satp
