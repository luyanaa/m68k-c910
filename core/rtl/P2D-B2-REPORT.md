# Pass 2d / lane B2 报告：pipe6/pipe7 译码面（mapper/detector/穷举/mutation）

状态：**完成**（2026-12-30）。契约 `core/rtl/INTEGRATION5-CONTRACT.md`
v1.0（tag `pass2d-contract-frozen` / commit `b5eabab`）冻结约束下实现，未提交
commit；未修改冻结契约、vendored RTL、`vendor_surgery.py`、`uisa_spec.py`、
`core/nwisa/`、B1 构建集成文件。编码事实源：`core/generator/uisa_fp_adapter.py`
（golden adapter/mapper 表，`--selfcheck` 全量解析两 decoder RTL）；legacy 语义
事实源：`C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe6_decd.v` /
`ct_idu_rf_pipe7_decd.v`。

## 0. 交付物

| 文件 | 说明 |
|---|---|
| `core/generator/p2dmap_gen.py` | 表驱动 mapper RTL 生成器（单源消费 `uisa_fp_adapter` 的 `P6/P7_LEGACY_TABLE` 与 `uisa_spec` 常量）；`--check` 漂移检查；同时生成 proof 共享分类表 `core/tb/p2d_checks.vh` |
| `core/rtl/ct_idu_uop_p6map.v` | pipe6 纯组合 mapper（冻结端口：`p2bx[83:0], vsew[1:0]` → 8 路输出 + `type_viol`；58 行 live 表，其余 type_viol+安全零） |
| `core/rtl/ct_idu_uop_p7map.v` | pipe7 纯组合 mapper（同构；84 行 live 表） |
| `core/rtl/ct_idu_uop_p6det.v` | pipe6 detector（8 字段 ×3 总线 + `type_viol`；`compare_count/error_count/type_viol_count`；FINAL 行） |
| `core/rtl/ct_idu_uop_p7det.v` | pipe7 detector（同构；FINAL 行） |
| `core/tb/run_p2d_gen.py` | 因式分解向量生成器（mandatory 868,352 + directed/div 9,788；精确计数断言） |
| `core/tb/tb_p2d_exhaustive.v` | 因式分解穷举比对 testbench（双 pipe mapper↔双 legacy decoder；detector 实跑；P2DDIV 行打印；行覆盖统计） |
| `core/tb/p2d_checks.vh` | 由 `p2dmap_gen.py` 生成的 live 行分类表（`exp_tv_p6/exp_tv_p7`，与 mapper 同源） |
| `core/tb/run_p2d_invariance_gen.py` | 90 live 行 ×非读取位（58 bit）/vsew 的 base/pert 对生成器 |
| `core/tb/tb_p2d_invariance.v` | 读集/非读取位 + vsew 不变性证明（5,670 行 / 11,340 checks） |
| `core/tb/tb_p2d_fuzz.v` | mapper-universe fuzz（163,840 payload / 1,310,720 checks；live 行全分类覆盖） |
| `core/tb/tb_p2d_det_mutation.v` | detector 直接总线变异矩阵（53 bit × uop/final 翻转 + X 注入 + tv/flush/idle/reset） |
| `core/tb/run_p2d_payload_mutation_gen.py` / `tb_p2d_payload_mutation.v` | payload→mapper→legacy→detector 变异（792 cases / 1,584 checks） |
| `core/tb/run_p2d_table_mutation_gen.py` / `tb_p2d_table_mutation.v` | mapper 表项逐项翻转（pipe6 174 + pipe7 252 项）→ detector 必报错 |
| `core/tb/run_p2d_exhaustive.sh` | 穷举 + invariance + fuzz + P2DDIV 表聚合（`P2D_EXHAUSTIVE_RESULT PASS`） |
| `core/tb/run_p2d_mutation.sh` | mutation 矩阵入口（`P2D_MUTATION_RESULT PASS`） |
| `core/tb/p2b_checks.vh` | **修改 2 行**（§2.6 回归期望）：`exp_tv_p0/p1` 的 FP 分支由 `fn==0` 收紧为 `fn==UISA_FN_FMV_F_X`（见 §5.2） |
| `core/rtl/P2D-B2-REPORT.md` | 本报告 |

## 1. Mapper 推导（逐字段）

`p6map/p7map` 采用**表驱动生成**（`p2dmap_gen.py`，先例 `p2bmap_gen.py`），
逐行消费 `uisa_fp_adapter.py` 的 `P6_LEGACY_TABLE` / `P7_LEGACY_TABLE`；表中
`(fn, opsz) → (eu5, func, ready_stage)` 与两 pipe decoder 的活标量 casez 行
一一对应（`uisa_fp_adapter.py --selfcheck` 已全量解析 RTL 验证）。所有输出在
`always @*` 中先赋确定默认 0、`type_viol=1`；仅当 `oc==UISA_OC_FP` 且
`{fn, opsz}` 命中本 pipe live 表时置 `type_viol=0` 并填表值。

| 输出 | 推导（canonical 输入 → 输出） | 来源 |
|---|---|---|
| `eu_sel[11:0]` | `{7'b0, eu5}`（表值，live 标量 FP 一热 5-bit；`[11:5]` 恒 0） | 契约 §1.1/§2.3；`pipe6_decd.v:481-482`/`pipe7:489-490` |
| `func[19:0]` | 表值（如 FADD B32=`20'h29000`，FMA `20'h20001` 等） | 契约 §2.3 逐行表；adapter `P6/P7_LEGACY_TABLE` |
| `imm0[2:0]` | `extf[2:0]`（raw `opcode[14:12]`） | 契约 §1.1/§2.1；`pipe6_decd.v:98` |
| `vimm[4:0]` | `extf[7:3]`（raw `opcode[19:15]`，含 split 后重写 vimm） | 契约 §1.1/§2.1；`pipe6_decd.v:490` |
| `vm_bit` | `extf[8]`（raw `opcode[25]`） | 契约 §1.1/§2.1；`rf_dp.v:4857,5263` 侧带 |
| `inst_type[5:0]` | `{3'b0, scalar_size}`；B16→`100`/B32→`010`/B64→`001` | 契约 §2.2 `FP_OPERAND_SIZE_TO_SCALAR_SIZE`；`pipe6_decd.v:103-106` |
| `oper_size[2:0]` | 同上 `scalar_size`（3-bit 一热） | 契约 §2.2；`pipe6_decd.v:108` |
| `ready_stage[2:0]` | 表值（opsz 相关，如 FADD=`001`、FMUL B32/B64=`010`、FDIV=`000`、FMA S/D=`100`） | 契约 §2.3 逐行表 |
| `type_viol` | 非 `oc==FP` 或 `{fn,opsz}∉本 pipe live 表` → `1` + 8 路安全全零 | 契约 §2.5/§4；覆盖 VECTOR/其它 class/未分配 fn/非法格式/本 pipe dead 行 |

- **读集冻结**：mapper 只读 `op_class[4:0]`、`function_id[7:0]`、
  `operand_size[3:0]`、`ext_func[8:0]`；`ext_func[15:9]`、`result_mode`、`imm`、
  `imm_kind`、`pc_src`、`attributes` 及 `vsew[1:0]` 均非功能读位（写入
  `_unused_ok`；invariance/mutation 覆盖）。`vsew[1:0]` 是冻结活端口，标量 FP
  输出与 vsew 无关（穷举 ×4 + invariance 证明）。
- 两 pipe 表行数：pipe6 = 58（46 非 FMA + 12 FMA），pipe7 = 84（72 + 12）；
  union 90 行；`function_id` 34 操作；与 `uisa_fp_adapter.py --selfcheck`
  （`union_rows=90 ops=34 payload_width=84`）一致。
- 派生流程 `p2dmap_gen.py --check` 对所有生成产物逐字节匹配（`match` ×3）。

## 2. Detector 语义（`ct_idu_uop_p6det.v` / `ct_idu_uop_p7det.v`）

- 端口按契约 §5.2 冻结：`clk/cpurst_b/flush/issue_vld` + 8 字段
  `legacy_*/uop_*/final_*` 三总线（字段序 `eu_sel/func/imm0/inst_type/
  oper_size/ready_stage/vimm/vm_bit`）+ `type_viol` + 三个 32-bit 计数；
  无 SC 类掩蔽字段。
- `cmp_en = issue_vld & ~flush`；flush 仅组合掩蔽比对，不重置累计计数器
  （仅 `cpur'st_b` 异步复位）。
- `compare_count`：`cmp_en` 拍数；`error_count`：逐拍累加每个字段比较项
  `cmp_en & (final!==legacy || uop!==legacy || X)`（8 字段）+ `type_viol` X
  检查项（镜像 p3det）；`type_viol_count`：`cmp_en & (type_viol===1)`。
- X 检查覆盖全部 3 总线（8 字段 ×3）及 `type_viol`；全部比较使用 `!==` /
  reduction-XOR 4 态安全。
- FINAL 行：`UISA_P2DDET FINAL pipe=<6|7> compares=<n> errors=<n> type_viol=<n>`
  （逐实例输出，多实例聚合 SUM；见 §3）。

## 3. 穷举证明与证据

### 3.1 因式分解精确计数表（B2 冻结）

契约 §6.1 栏目在 B2 冻结如下（每 pipe，`vsew∈{0,1,2,3}` 已另乘 4；每向量同时
比对两个 pipe）：

| dom | 域 | 因子（per pipe） | 向量数/pipe | pipe6 valid/tv | pipe7 valid/tv |
|---:|---|---|---:|---:|---:|
| 0 | FP-ROW | 2048 行类 × op[14](2) × rs1(32) × vsew(4) | 524,288 | 52,352 / 471,936 | 64,128 / 460,160 |
| 1 | FP-RS2H | 2048 行类 × rs2 高位 3 bit(8) × vsew(4) | 65,536 | 9,292 / 56,244 | 8,196 / 57,340 |
| 2 | FP-CTX | 2048 行类 × fs(4) × frm(8) × vsew(4) | 262,144 | 29,472 / 232,672 | 35,424 / 226,720 |
| 3 | FMA-ROW | opcode(4) × fmt(4，含 11) × funct3(8) × rs1(32) × vsew(4) | 16,384 | 9,216 / 7,168 | 9,216 / 7,168 |
| — | **mandatory 合计** | — | **868,352** | **100,332 / 768,020** | **116,964 / 751,388** |

两 pipe mandatory 比较总量 = 2 × 868,352 = **1,736,704**（契约 §6.1 ≈1.74M）。
每 pipe 全部 878,140 向量（含下文 extra 域）聚合：pipe6 valid=100,897 /
tv=777,243；pipe7 valid=117,831 / tv=760,309；所有域逐 pipe
`tvmis=0 / err=0 / xmap=0 / xleg=0 / safe=0`（每个域 `vec=valid+tv` 精确等于
生成器 `P2D_GEN STREAM` 预声明计数，聚合器逐域对账 `AGG OK`）。

补充定向/分歧代表域（不计入 mandatory 1.74M；同样全比对/安全零检查）：

| dom | 域 | 向量数 | pipe6 valid/tv | pipe7 valid/tv | 用途 |
|---:|---|---:|---:|---:|---|
| 4 | FMA-SIDEBAND | 240 | 240 / 0 | 240 / 0 | rs2/rs3/rd 扰动代表性（读数集不变） |
| 5 | DIRECTED | 722 | 307 / 415 | 531 / 191 | funct3=111 全 frm(0..7，覆盖保留 5/6/7)、funct3 101/110、90 行 vill/cskyee 不变性 |
| 6 | DEAD-SCALAR | 114 | 18 / 96 | 96 / 18 | 38 个 dead 行实例 ×3 raw 变体（32 pipe7-only 在 pipe6 dead；6 pipe6-only 在 pipe7 dead） |
| 7 | ILLEGAL-BND | 266 | 0 / 266 | 0 / 266 | fs=0(90)、rs2 高位非零(126)、fmt=11(5)、funct3 MSB 扰动(35)、未匹配 pattern(8)、其它 class(4) 等 |
| 8 | VECTOR-SCAN | 8,192 | 0 / 8192 | 0 / 8192 | 2048 行类 × op[14](2) × vill(0/1)（0x57 死域） |
| 9 | VEC-TABLE | 254 | 0 / 254 | 0 / 254 | 两 decoder 全部非注释 `decd_vec_*` casez 子句代表（pipe6 135 + pipe7 119，行号/注释入表） |

live 行覆盖：两 pipe `ROWHIT` 聚合 key 集合与 `uisa_fp_adapter` live 表**精确
相等**（pipe6 58/58，pipe7 84/84，每 key hits>0；hits 合计分别 100,897 /
117,831）。detector 仅在 live 行拉高 strobe：聚合
`p6det compares=100,897 errors=0 type_viol=0`；
`p7det compares=117,831 errors=0 type_viol=0`（compares 与两 pipe 全域 valid
计数逐位相等）。

### 3.2 Invariance / read-set 与 mapper-universe fuzz

- `P2D_INVARIANCE RESULT PASS`：90 个 union live 行的 canonical payload，对
  全部 58 个非读取 payload 位逐位翻转 + 全非读位全 1 / 交替模式 + vsew 0→1/2/3，
  共 5,670 行 / 11,340 checks（×2 pipe）：`viol6=viol7=x6=x7=tvmis6=tvmis7=0`。
- `P2D_FUZZ RESULT PASS`：结构扫描 `op_class(32) × function_id(256) ×
  operand_size(4)` = 32,768 + 131,072 确定性伪随机 84-bit payload = 163,840
  payload；每 payload 在 vsew 0..3 ×2 pipe 检查，共 1,310,720 checks：
  `x=0 tvmis=0 safe=0 silent=0 vsew_mis=0`；live key 覆盖集合精确等于两 pipe
  live 表（58/84，每 key 命中 >0）。

### 3.3 接受分歧逐行表（`P2DDIV`，契约 §2.5）

`run_p2d_exhaustive.sh` 生成
`/tmp/opencode/p2d/divergence_rows.txt`：**8,971 行**（8 行表头 + **8,963 行
逐行记录**），sha256
`d084d7199271193de47a724852d2ba5310e5fb7202a2eeeed5bf3fcdffcfb4b2`。
列：`class | opcode/context(fs/frm/vill/cskyee/vsew) | legacy_pipe6 | legacy_pipe7 |
canonical(adapter: oc/fn/osz + p2dx) | mapper_p6 | mapper_p7 | divergence_kind | aux`。
逐行自检：`cls 1`（pipe6 dead）满足 `tv6=1,map6=0,tv7=0,map7=leg7`；`cls 2`
对称；其它类均 `tv6=tv7=1,map6=map7=0`（`bad_rows=0`）。

| class | 分歧类型 | 行数 | 说明/处置 |
|---:|---|---:|---|
| 1 | `dead_scalar_pipe6_dead` | 96 | 32 个 pipe7-only 行实例 ×3 raw 变体；mapper6 tv+安全零，mapper7 活行零失配（对照 legacy7） |
| 2 | `dead_scalar_pipe7_dead` | 18 | 6 个 pipe6-only 行实例（FDIV/FSQRT） ×3；对称 |
| 3 | `illegal_ctx_fs0` | 90 | 90 live 行代表 opcode 置 fs=0 → canonical ILLEGAL，mapper 双 pipe tv+零 |
| 4 | `illegal_rm_funct3` | 35 | 非法 funct3/rm（101/110 及 fixed-funct3 行 op[14] 扰动） |
| 5 | `illegal_rs2_high` | 126 | 90 live 行代表 rs2 高位(22/23/24) 置位后不合法的代表行 |
| 6 | `illegal_fmt11` | 5 | FMA 4 opcode × fmt=11 + OP-FP fmt=11 代表 |
| 7 | `illegal_pattern_unmatched` | 8 | 未匹配任何 `fp0_legal` pattern 的 OP-FP 行类代表 |
| 8 | `illegal_other_class` | 4 | 非 FP/非 VECTOR 非法 opcode 代表（0/全 1/ecall/fence 等） |
| 9 | `vector_dead_domain_vill0` | 4,484 | 0x57 死域 row-class 扫描（vill=0 时 canonical=VECTOR/UNSUPPORTED，RTL ID 侧不可达/非法；mapper tv+零） |
| 10 | `vector_dead_illegal_vill1` | 3,708 | 0x57 扫描中 vill=1 非 cfg → canonical ILLEGAL；mapper tv+零 |
| 11 | `illegal_frm_reserved` | 135 | funct3=111 且 frm∈{5,6,7} 保留组合（45 pattern ×3 frm） |
| 13 | `dead_vector_table_row` | 254 | pipe6 135 + pipe7 119 个非注释 `decd_vec_*` casez 子句代表；aux 附 `pipeN:L<line>:pat=...:comment=...`；tie-off 证据：`pipe6_decd.v:478`/`pipe7_decd.v:485`（`decd_vec_inst=1'b0`），`id_decd.v:2839,794`，`cp0_regs.v:2589-2591,2614`，`ct_idu_uop_mon.v:28-60`，`golden_rv64.py:2179-2255` |

汇总：dead scalar 行 114（cls1+2，覆盖全部 38 个 pipe dead 行实例；§2.3 表中
两 pipe `—` 的 38 行）；非法/边界代表 403（cls3..8 合计 268 + cls11 135；
按域：dom7=266、dom5=137）；vector 死域扫描 8,192（cls9+10，未做功能等价
声明、未解除 tie-off）；vector 死表逐行 254（cls13）。合计 8,963 行。
`P2DDIV` 行表仅作显式登记，不作为等价声明（vector 覆盖缺口按契约 §2.5/§7.2 引用
tie-off 证据）。

### 3.4 验证命令与退出码（穷举）

| 命令 | 退出码 | 结果 |
|---|---:|---|
| `python3 core/generator/p2dmap_gen.py --check` | 0 | 3 文件 `match`（p6map/p7map/p2d_checks） |
| `python3 core/generator/uisa_fp_adapter.py --selfcheck` | 0 | `UISA_P2D_SELFCHECK PASS pipe6_rows=58 pipe7_rows=84 ... union_rows=90 ops=34 payload_width=84 ...` |
| `core/tb/run_p2d_exhaustive.sh` | 0 | `P2D_EXHAUSTIVE_RESULT PASS`；mandatory 868,352/pipe ×2 = 1,736,704；逐域 `err=0 tvmis=0 xmap=0 xleg=0 safe=0`；`p6det compares=100,897 errors=0 type_viol=0`；`p7det compares=117,831 errors=0 type_viol=0`；invariance 11,340 checks 全 0；fuzz 1,310,720 checks 全 0；`divergence_rows.txt` 8,963 行 |
| `core/tb/run_p2d_mutation.sh` | 0 | `P2D_MUTATION_RESULT PASS`（细节见 §4） |
| `verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP -Icore/generated --top-module ct_idu_uop_{p6map,p7map,p6det,p7det} ...` | 0 (×4) | 四模块 lint clean（无 latch/未驱动/未用信号告警） |

## 4. Mutation 矩阵（契约 §6.2）

命令：`core/tb/run_p2d_mutation.sh`（exit 0，`P2D_MUTATION_RESULT PASS`）。

- `tb_p2d_det_mutation.v`：**442 cases / 442 pass / 0 fail**（每 case 同时覆盖
  p6det 与 p7det，共 2 个 pipe 检查点）：
  - 全部 53 个字段位（8 字段：含 `eu_sel[11:5]` 高位、`vm_bit`、`imm0`、
    `vimm`）× uop 翻转 + final 翻转（106×2=212 case per pipe）→ `error+1`；
  - X 注入：uop/final 逐位 53×2、legacy 全 X（error+8）、legacy `vm_bit` X、
    `type_viol` X（err_tv+1）；全 `!==` 检出；
  - `type_viol=1` 干净数据 → `type_viol_count+1`、error+0；flush 组合掩蔽
    （uop 失配 + tv=1 → 三计数器均不增，不复位）；idle（issue_vld=0）掩蔽；
    legacy 与相等 uop/final 不等 → error+1；`cpur'st_b=0` 清三个计数器。
- `tb_p2d_payload_mutation.v`：**792 cases / 1,584 checks**（9 个双 pipe
  shared live 行代表：FADD B16/B32/B64、FMADD B16/B32/B64、FCLASS B16、
  FMV_F_X B16、FSGNJ B32）：
  - 58 个非读取位逐位翻转、vsew 1..3 → `nochange`：mapper 与 legacy 精确相等、
    tv=0（`nochange=0`）；
  - `ext_func[8:0]` 9 位逐位翻转与读分类位（`op_class` 5 + `function_id` 8 +
    `operand_size` 4=17 位）逐位翻转 → `must_detect`：每次与 legacy 不等且
    detector `error_count` 累加量精确等于逐字段不等项数（`derr=0`）、
    `compare_count+1`、`type_viol_count` 增量等于 mapper `type_viol`
    （`dcomp=0 dtv=0`）、`type_viol=1` 时 mapper 安全全零（`safe=0`）。
- `tb_p2d_table_mutation.v`（runtime mutated mapper copy，`mut_idx/mut_field`
  选择表项；baseline 与真实 legacy 全等验证）：pipe6 **58 行 ×3 字段
  (eu_sel/func/ready_stage) = 174 项**、pipe7 **84×3 = 252 项**，全部
  baseline 匹配（58/84）且每个表项翻转都被 detector 捕获（`caught=174/252`，
  `fail=0`）；mutant 表项值与 legacy 必不同，`error_count` 增量 == 字段不等数。
  （详表行 `P2D_TMUT SUMMARY pipe=6 ... pipe=7 ...`。）
- 附带 payload/table 变异覆盖：`P2D-TMUT_GEN` 生成的 mutated mapper 仅存在于
  `/tmp/opencode/p2d/tmut`，未入仓库。

## 5. 回归状态（非回归，§2.6 后重跑）

### 5.1 命令汇总

| 命令 | 退出码 | 结果 |
|---|---:|---|
| `python3 core/generator/p2bmap_gen.py --check` | 0 | p0map/p1map `match` |
| `python3 core/generator/p2bmap_audit.py` | 0 | `P2B_AUDIT RESULT PASS` |
| `core/tb/run_p2map_exhaustive.sh` | 0 | `P2MAP_EXHAUSTIVE RESULT PASS`；vectors=1,581,516，func/offset/type_viol mismatch=0 |
| `core/tb/run_p2b_exhaustive.sh` | 0 | `P2B_EXHAUSTIVE_RESULT PASS`；compressed/control32/imm32/sel0/sel1/synth/invariance/fuzz 全 PASS，`p0_tv_mis=p1_tv_mis=0` |
| `core/tb/run_p2c_exhaustive.sh` | 0 | `P2C_EXHAUSTIVE_RESULT PASS`；490,168 向量；det3 compares=61,473 errors=0；det4 compares=127,002 errors=0 masked=1,584；p3/p4 `LD_FP/ST_FP` 无变化冲突 |
| `python3 core/generator/p2dmap_gen.py --check` | 0 | p6map/p7map/p2d_checks 匹配 |
| `verilator --lint-only ...`（单模块 p6map/p7map/p6det/p7det） | 0 (×4) | clean，无 latch/未驱动/未用信号告警 |
| GEN 模拟树 `top` 集成 lint（parallel：`SHADOW+P2+P2B+P2C+P2D`） | 0 | `%Error=0`（真实 p6map/p7map/p6det/p7det 替换临时 stub） |
| GEN 模拟树 `top` 集成 lint（switch：再 `+P2_SWITCH/P2B_SWITCH/P2C_SWITCH/P2D_SWITCH`） | 0 | `%Error=0` |

### 5.2 p2b 回归的 §2.6 期望同步（唯一既有 harness 修改）

`core/tb/p2b_checks.vh` 的 `exp_tv_p0` / `exp_tv_p1` 原按 2b 时代仅
`fn==8'd0 && opsz∈{B16,B32,B64}` 视为 pipe0/1 可译 FP；Pass 2d §2.6 冻结后
canonical FP 的 fmv 行携带 `fn==UISA_FN_FMV_F_X (0x66)`，其它 live FP 行是
`type_viol+安全零`。在未修改该期望前重跑 `run_p2b_exhaustive.sh` 得到
`p0_tv_mis=3/p1_tv_mis=3`（imm32 shard 30，op 为 fmv 三宽度）与 synth
`p0_tv_mis=6/p1_tv_mis=3`（全部 fn=0x66）；这是 §2.6 有意的判别式变更，非
mapper 冲突（p0map/p1map 与 `p2bmap_gen.py --check` 一致，且日志中其它
live/ctl/imm/src/mult 比较 0 失配）。故按契约 §2.6 将两处期望收紧为
`fn == \`UISA_FN_FMV_F_X && opsz ∈ {B16,B32,B64}`（仅 2 个分支块，加注释），
重跑 `run_p2b_exhaustive.sh` 全 PASS（`P2B_EXHAUSTIVE_RESULT PASS`），并证明
新 `FN`/`ext_func`/`attributes` 分配与 p0/p1 分类无冲突；p2c 的
`LD_FP/ST_FP` 亦无冲突（`run_p2c_exhaustive.sh` PASS）。

### 5.3 说明：工作树并发修改

工作区中 `C910_RTL_FACTORY/...`（7 文件）、`ci/p2a/run_p2a.sh`、
`core/rtl/ct_idu_uop_rv64.v` 等改动来自并行 GEN/B1/B3 lane，**非本 lane 改动**；
本 lane 未触碰 vendored RTL、`vendor_surgery.py`、`uisa_spec.py`、`core/nwisa/`
与 B1 构建脚本。本 lane 的新增/修改文件仅：上表 §0 所列 `core/generator`、
`core/rtl/ct_idu_uop_p{6,7}{map,det}.v`、`core/tb` 下 p2d 新文件、2 行
`core/tb/p2b_checks.vh`、本报告。

## 6. 偏离/缺口/交接说明

1. **adapter 来源（契约 §6 设施说明）**：契约 §6 文字写“例化 `ct_idu_uop_rv64`
   喂 p6map/p7map”，但当前树 `ct_idu_uop_rv64.v` 的 FP 分支为并行 B1 lane 的
   临时 sim stub（非本 lane 写入范围），不是冻结编码事实源；本 lane 以冻结
   单源 **`uisa_fp_adapter.py` 的 golden adapter 模型**生成每个向量的
   canonical P2DX payload（与 §2.3 逐行表/`P6/P7_LEGACY_TABLE` 同源，并通过
   `uisa_fp_adapter.py --selfcheck` 全量解析两 decoder RTL 交叉验证），RTL 侧
   实例化真实 `p6map/p7map` 与真实 legacy decoder 比对。`mapper∘adapter==legacy`
   的 adapter 侧为 golden 模型；若后续要求以 RTL adapter 为输入重跑，可在
   `ct_idu_uop_rv64.v` 正式切换后重用同一 harness（向量生成器只需改 payload
   来源）。非 blocker，已按本轮写入范围与 A-lane 交接记录。
2. **harness 位置**：p2d 新增 harness 置于 `core/tb/`（沿用 2c-B2 模板与既有
   p2b/p2c harness 位置），生成器 `p2dmap_gen.py` 在 `core/generator/`；
   未修改任何既有 p2b/p2c testbench（除 §5.2 的 `p2b_checks.vh` 期望 2 处）。
3. **P2DDIV 表**：由仿真 `P2DDIV` 行（dom5..9 代表性 + vector 死表）聚合，
   未把全部 878,140 个 non-live/illegal 向量逐条列出（否则表量级 >50 万行）；
   每类分歧按“逐 decode 行/边界代表”覆盖：38 个 dead 行实例、全部
   `fp0_legal` pattern 的 fs=0 代表、全部 45 个 funct3 可 111 pattern ×3 保留
   frm、全部 254 个 `decd_vec_*` casez 子句逐行登记、vector 死域 2048 行类 ×
   vill/op14。满足“不接受仅类别描述”的逐行登记要求；非 live 全枚举向量由
   穷举域本身遍历（所有域 `safe=0 tvmis=0 x=0`）。
4. **未运行项**：B3 范围（定向用例、tracecmp、shadow 回归、`run_p2a.sh` 矩阵、
   Q8 定向触发）不在本 lane；整芯片集成 lint 依赖并行 B1 工作树状态（本 lane
   仅验证单模块 lint 与端口逐一对照契约 §5；见 §7）。
5. **无 STOP/宽度项**：全部 90 行/142 pipe 行实例在 84-bit P2DX 布局内表达，
   未新增字段/未改布局；未发现需要向 oracle 上报的编码缺口。

## 7. 端口契约对照（供 B1 接线）

B1 `rf_dp` 生成的实例端口名/位宽与本 lane 模块逐项一致（GEN report §5.1/§5.2
及 `C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_dp.v:4864,4898,5416,5450`
消费）：

- mapper：`p2bx[83:0]`、`vsew[1:0]`、`eu_sel[11:0]`、`func[19:0]`、
  `imm0[2:0]`、`inst_type[5:0]`、`oper_size[2:0]`、`ready_stage[2:0]`、
  `vimm[4:0]`、`vm_bit`、`type_viol`。
- detector：`clk/cpurst_b/flush/issue_vld`，8 字段
  `legacy_/uop_/final_` 三总线（`eu_sel[11:0]`、`func[19:0]`、`imm0[2:0]`、
  `inst_type[5:0]`、`oper_size[2:0]`、`ready_stage[2:0]`、`vimm[4:0]`、
  `vm_bit`），`type_viol`，`compare_count[31:0]`、`error_count[31:0]`、
  `type_viol_count[31:0]`。
- FINAL/trace 格式：`UISA_P2DDET FINAL pipe=<6|7> compares=<n> errors=<n>
  type_viol=<n>`（无 masked 字段）。

本 lane 未提交 commit。
