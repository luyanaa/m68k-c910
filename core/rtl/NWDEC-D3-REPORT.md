# P2D-D3 报告：NWISA 解码核心 RTL

- Lane：**D3**（解码核心 RTL：冻结契约 §4；BFI 输入接口 §2.5/§2.6；
  DBR 输出与 DBQ 握手边界 §5.1；时序/流水评估 R3/C14）
- 契约基线：`core/rtl/NWISA-DECODER-CONTRACT.md`（tag
  `nwisa-decoder-contract-frozen`）
- 软 golden 权威：`core/nwisa/dec/decoder.py`（只读，未修改）；
  D1 表/矩阵/harness/语料全部未修改
- 约束遵守：未 commit；写域仅 `core/rtl/ct_nwisa_decode*.v`、
  `core/tb/` 新增文件、本报告。未触碰 D1 的 harness / comparator /
  golden / 语料文件；工作树中其它 lane 的既有改动未触碰。

---

## 1 交付物映射（契约 §4 / §2 / §5）

### 1.1 RTL 模块与接口

| 交付物 | 文件 | 状态 |
|---|---|---|
| 解码核心 RTL（3 级弹性流水） | `core/rtl/ct_nwisa_decode_core.v` | DONE |
| 独立 RTL 验证 testbench（JSONL 驱动/输出 + 结构不变量断言） | `core/tb/tb_nwisa_decode_core.v` | DONE |
| 控制路径定向 testbench（fetch-exc / flush / backpressure） | `core/tb/tb_nwisa_decode_ctrl.v` | DONE |
| RTL→JSONL 发射器（D1 §3.2 格式） | `core/tb/nwisa_d3_rtl_emit.py` | DONE |
| 一键门禁脚本（编译/table 驱动/golden/compare） | `core/tb/run_nwisa_d3.sh` | DONE |
| 本报告 | `core/rtl/NWDEC-D3-REPORT.md` | DONE |

`ct_nwisa_decode_core.v` 端口（`PC_W` 参数，默认 40）：

- **BFI 输入（契约 §2）**：`clk`、`cpurst_b`、`bf_valid`/`bf_ready`、
  `bf_data[511:0]`、`bf_len_bytes[6:0]`、`bf_pc[PC_W-1:0]`、
  `bf_fetch_exc_vld`、`bf_fetch_exc_vec[4:0]`、`flush`。`bf_data` 严格按
  §2.2 小端字节流映射（`bf_data[8*k+7:8*k]` = `bf_pc+k` 处字节）；不读取
  `bf_len_bytes` 之外位（fmt 合法时只按表定 slot 读取；DLC-01 / fetch-exc
  不扫描 payload）。`bf_ready` 只由内部流水状态/`dbr_ready`/`flush`
  组合生成，**不组合依赖 `bf_valid`**（§2.3.2）。`flush` 同拍门控
  `bf_ready=0` 与 `dbr_valid=0`，并在时钟沿清除全部流水有效位（§2.3.5/§2.3.6）。
- **DBR 输出（契约 §4.8/§5.1）**：`dbr_valid`/`dbr_ready` 弹性握手 +
  bundle 级字段 `dbr_bundle_pc`、`dbr_len_bytes`、`dbr_fmt`、
  `dbr_illegal`、`dbr_dlc_rule`、`dbr_fetch_exc_vld`、
  `dbr_fetch_exc_class`、`dbr_real_op_count` 与扁平 COR 总线
  `dbr_cor[13*269-1:0]`（record i 位于 `dbr_cor[269*i +: 269]`）。
  Verilog-2001 无 struct 数组，故用无损位打包（§4.8 的 `[D0-FREE]` 位序
  自由）；COR 269-bit 记录位布局在 RTL 文件头逐字段注释（与本报告 §1.3）。
  未用 opnd 槽全 0；`illegal=1` 时 `real_op_count=0` 且 `dbr_cor` 全 0。
- 未内建 DBQ / macro_t / logical µop（分别属 D4/DBQ lane 与 §7 映射）；
  D3 以原子 DBR 为输出边界。

### 1.2 §4 解码流程映射（全 bundle 扫描）

RTL 采用 3 级弹性流水（详见 §3）：

1. **Stage 0（输入捕获，s0_*）**：BFI 握手捕获完整 BF（原子输入，§4.1）。
2. **Stage 1（header/slot 提取 + X-aux 前缀/字节选择，m1_* 寄存）**：
   - header：`fmt=bits[5:0]`、`grp_mask=bits[20:6]`、
     `reserved=bits[31:21]`；
   - 16 格式表查询 `payload_slots/nX/nL` 与 `nwisa_fmt_slot_code` 槽序；
   - 提取 O/D 槽 32-bit word、X 槽拼接字节数组（最多 8B）、L 槽字数组
     （最多 8 槽；v1 格式实际 ≤4）；
   - 逐 O 槽查 `nwisa_op_aux_bytes` 得到 aux 需求，使用 **Hillis-Steele
     4 级平衡前缀和**（替代 13 深串行累加）算出每槽 aux 起点、每槽
     aux byte0/byte1（8:1 mux）与 aux 需求溢出标志送入 `m1_*`。
3. **Stage 2（槽序扫描 + DLC + 全局检查 + COR/DBR 组装，组合）**：
   - 按 payload 槽序遍历 O/D 槽；所有表查询均直接调用 D1 生成的
     `core/generated/nwisa_dec_tables.vh`（模块作用域 include 一次，G9）；
   - 每个检查按 `decoder.py` 的首次 raise 顺序求值，使用 `err_vld`
     门控后续步骤，保证 §4.7 多违规优先级精确等于 golden 首条
     `rule_id`；
   - 全程维护全局 aux 前缀/游标状态、literal 角色 claim 表
     (`dec_l_role[0:7]`)、各槽 real-op 标志、候选 COR 记录；扫描完成后
     统一执行尾部未用 X / 未引用 L / 空 bundle / `grp_mask` / group 构建 /
     CF/trap 检查；
   - 任一违规 ⇒ `err_vld`：整条 DBR `illegal=1`、`dlc_rule=首条`、
     `real_op_count=0`、COR 全零；无任何部分合法 op 外泄（§4.1/§4.5/C2）。
4. **Stage 3（DBR 输出寄存，out_*）**：`dbr_valid` 由寄存器驱动；
   `dbr_ready=0` 时整包保持稳定（C7 语义）；`flush` 组合门控 `dbr_valid`
   并在时钟沿清空 s0/m1/out 三级有效位（C8）。

§4.2 关键细节：

- O 槽：`opcode[31:24], opA[23:16], opB[15:8], opC[7:0]`；
  sentinel `0xB1` 字段零检查（DLC-17）后作为 zero-op 跳过（不占
  program order / fault_slot / group）；空闲/保留 opcode（
  `nwisa_op_is_alloc=0` 或 `is_free=1`）→ DLC-18。
- X 槽 aux：按 O 槽 program order 前缀和定位；`nwisa_op_aux_field_id`
  给出字段类别，`nwisa_aux_bits` 给高位零检查位宽；aux 字节高保留位
  非零 → DLC-13；`carry_cout==0` → DLC-09；modifier 表按 mnemonic/
  family（`ld/st/ldx/stx` 全 8 组合；`lr/sc/AMO` 仅 aq/rl；atomic `.so`
  先判 DLC-16 再判 DLC-10）。
- A6 操作数字节：直接用表 `nwisa_a6_cat/index/lit_width/simm_value`；
  CAT 允许集按 `nwisa_op_schema_role/allowed`（bit=类别码）；FPR 在
  v1 永远 DLC-19。
- L 槽 LITREF：width0 需 `idx<nL`（DLC-03），符号扩展为 64-bit；
  width1 需偶 `idx` 且 `idx+1<nL`（DLC-04），`lo=l[idx]`（偶）/`hi=l[idx+1]`
  （奇），值 `(lo | hi<<32)` 完整 64-bit（**DLC-05 强制接受**）；
  角色 claim：32-bit 单槽 / 64-low / 64-high 冲突 → DLC-13；未引用 L
  非零 → DLC-13；offset 角色 width1 或 signed32 越界 `[-2048,2047]`
  → DLC-20；CF target 且 width1 → DLC-23；pd 偶数 p2..p30 → DLC-07；
  pred-logic pd p1..p31 → DLC-08。
- D 槽：H0=`word[31:16]` → H1=`word[15:0]`；每半
  `opcode[15:12], A[11:9], B[8:6], C[5:3], flags[2:0]`；D sentinel
  `opcode=9` 字段全零检查（DLC-17）；`10..15`/未知 function → DLC-14；
  `not` 要求 `C=0 && C_imm=0`（DLC-14）；`d_size=flags[2]`；
  B/C 操作数 GPR r0–7 或 unsigned SIMM 0–7；COR 操作数次序按 D1 G7
  `[dst, B, C]`（`not` 为 `[dst, B]`，第三槽补零）。
- program order / fault_slot：O 槽升序 → D 槽按槽序、每槽 H0→H1；
  real op 紧凑编号 `0..real_op_count-1`，写入 COR `fault_slot`
  且等于 COR 索引。
- sentinel 字段零（O 0xB1 的 A/B/C；D 9 的 A/B/C/flags）→ DLC-17；
  `grp_mask` 在 zero-op/sentinel/X/L 槽必须 0（DLC-12）；这些槽不计
  program order/fault_slot/group。

### 1.3 §4.3 DLC-01..23 硬件检查矩阵映射

| Rule | RTL 实现（stage 2 顺序与 rule_id） | 证据 |
|---|---|---|
| DLC-01 | `fmt >= 16`（6-bit fmt 不在 0..15）⇒ 1；len=0 特例 frame 跳过 payload 扫描 | 矩阵 3 reject + priority |
| DLC-02 | `reserved[31:21] != 0`（fmt 合法之后）⇒ 2 | 矩阵 4 |
| DLC-03 | LITREF width0 `idx >= nL` ⇒ 3 | 矩阵 5 |
| DLC-04 | LITREF width1 `idx` 奇或 `idx+1 >= nL` ⇒ 4 | 矩阵 6 |
| DLC-05 | width1 pair 解出 `{l[idx+1],l[idx]}` 完整 64-bit，不拒绝/不截断 | 矩阵 3 accept；实测 imm=5 / 4294967298 / 18446744073709551615 且 imm_w=2 |
| DLC-06 | schema role==0 的 O operand 字节非零 ⇒ 6 | 矩阵 5 |
| DLC-07 | `cmp` pd `<2`/`>30`/奇数 ⇒ 7 | 矩阵 3 |
| DLC-08 | pand/por/pxor/pnot/pmov pd==p0 ⇒ 8 | 矩阵 5 |
| DLC-09 | aux `carry_cout` 值为 0 ⇒ 9 | 矩阵 4 |
| DLC-10 | modifier 合法性（be/so/ord 允许集）⇒ 10 | 矩阵 2 |
| DLC-11 | stage 1 前缀和预计算 `cur + aux_bytes > 4*nX` ⇒ 11（stage 2 在 DLC-06 后判） | 矩阵 7 |
| DLC-12 | `grp_mask` 位 j 升序检查：越界/非 O-D 槽/zero-op/X/L/`j==last_op_slot`/`j>last_op_slot` ⇒ 12 | 矩阵 7 |
| DLC-13 | aux 高位、尾部未用 X、未引用 L、L 角色冲突（32 / 64-low / 64-high）⇒ 13 | 矩阵 11 |
| DLC-14 | D 保留 opcode 10..15 / 未知 func / `not` 的 C / C_imm 非零 ⇒ 14 | 矩阵 5 |
| DLC-15 | 编译期 catalog 不变量，硬件不运行时重算（仅用格式表） | 矩阵 1 compile 行（`decode:null`） |
| DLC-16 | atomic-like（ATOMIC family 或 lr/sc）modifier `ord=3(.so)` 优先 ⇒ 16 | 矩阵 4 |
| DLC-17 | O sentinel 0xB1 A/B/C 非零；D sentinel 9 A/B/C/flags 非零 ⇒ 17 | 矩阵 11 |
| DLC-18 | 未分配/保留 O opcode（`!is_alloc || is_free`）⇒ 18 | 矩阵 4 |
| DLC-19 | A6 类别 `FPR` 或不在 `schema_allowed` 位图 ⇒ 19 | 矩阵 12 |
| DLC-20 | offset LITREF width1，或 width0 signed32 不在 `[-2048,2047]` ⇒ 20 | 矩阵 3 |
| DLC-21 | real CF 数 >1；CF 不在最后 group（按 `grp_mask` 位计数）；trap 数 >1 ⇒ 21 | 矩阵 3 |
| DLC-22 | 无任何 real op（全 sentinel/X/L）⇒ 22 | 矩阵 3 |
| DLC-23 | CF target（jmp/call/ret）LITREF width1 ⇒ 23 | 矩阵 2 |

优先级（§4.7/OQ-10）：stage 2 严格按 `decoder.py` 顺序：header →
逐 O/D 槽（sentinel/free → schema 未用字节 → aux 溢出 → aux 字段高位/
modifier/cout → 逐操作数字段类别 → LITREF resolve/claim → offset/branch →
pd）→ 尾部未用 X → 未引用 L → 空 bundle → `grp_mask` j 升序 → group/CF/
trap。每条检查仅在 `err_vld==0` 时求值，首条命中即定 `dlc_rule` 并禁止
后续检查。D1 的 34 个多违规 priority 向量全部精确命中。

### 1.4 §4.5 非法占位与 §5.1 DBQ 契约

- D3 输出非法 bundle 的 DBR 占位：`illegal=1`、`dlc_rule=N`、
  `real_op_count=0`、`cor=[]`、`bundle_pc` 直通、`len_bytes`
  （DLC-01 → 0；其余 → `bf_len_bytes`）、`fmt` 保留 header 原始 6-bit。
  逻辑 µop `ILLEGAL`(31)/`ILLEGAL_OP`(0xFF)/macro_t 字段由 D4 的 golden
  映射/占位模型产生（`core/tb/nwisa_uop_map_golden.py`），不在本 D3
  解码核心内重复实现（§4.8 的 DBR 边界）。
- 取指异常（§2.5）优先于格式 DLC：`bf_fetch_exc_vld=1` 时跳过 DLC 扫描，
  输出 `illegal=1`、`dlc_rule=0`、`fetch_exc_vld=1`、
  `fetch_exc_class=vec`（6-bit）、`real_op_count=0`、`cor=[]`、
  `len_bytes=bf_len_bytes`。定向 TB 覆盖 header 已知/未知/非法 fmt 三种
  情形及 vec=1/2/3。
- `flush`：同拍 `dbr_valid=0`；时钟沿原子清 s0/m1/out 有效位，无旧
  bundle 孤儿 continuation（C8）；定向 TB 覆盖。
- `dbr_ready=0`：out 寄存器保持 bundle/COR/valid 稳定；输入/中间级
  弹性填满后 `bf_ready=0` 反压；定向 TB 覆盖两级填满与顺序排空
  （8000→8008→8010）。
- 无超 64 展开/DBQ 容量逻辑（属 D4/DBQ）；D3 每 bundle 单 DBR。

### 1.5 COR 记录位布局（`dbr_cor`，269 bit/record）

与 `ct_nwisa_decode_core.v` 文件头一致（record i = `dbr_cor[269*i +: 269]`）：

| 位段 | 字段 |
|---|---|
| `[1:0]` | `form`（0=O opcode，1=D half） |
| `[9:2]` | `opcode`（O opcode；form=1 → 0） |
| `[13:10]` | `d_func`（D function；form=0 → 0） |
| `[15:14]` | `d_size`（0=.w，1=.d；form=0 → 0） |
| `[19:16]` | `fault_slot` |
| `[20]` | `guard_vld` |
| `[25:21]` | `guard_pred` |
| `[26]` | `be` |
| `[28:27]` | `ord`（0/1/2/3） |
| `[103:29]` / `[178:104]` / `[253:179]` | `opnd0/1/2`：各 75 bit，`[2:0]=cat, [8:3]=idx, [10:9]=imm_w, [74:11]=imm[63:0]` |
| `[258:254]` | `aux_pq` |
| `[263:259]` | `aux_cout` |
| `[268:264]` | `aux_cin` |

D1 gap G1–G3/G7 约定已对齐：SIMM / LITREF-width0 → `imm_w=1`；
LITREF-width1 → `imm_w=2`；立即数/字面量 `idx=0`；guard variant 恒
`guard_vld=1`（含 `guard_pred=0`）；D-half 操作数次序 `[dst,B,C]`
（`not`: `[dst,B]`，槽 2 补零）；未用 opnd 槽全零。

---

## 2 验证证据（精确命令 + exit 码 + FINAL 行）

工作目录：`/home/yanlu/m68k-c910`；工作/日志：
`TMPDIR=/home/yanlu/gentmp/tmp`（最终 runner 使用
`/home/yanlu/gentmp/tmp/nwisa_d3`）。

### 2.1 Verilator lint（零告警门）

```bash
verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP \
  -Icore/generated --top-module ct_nwisa_decode_core \
  core/rtl/ct_nwisa_decode_core.v
# exit 0; 零 warning（%Error=0；Verilator 5.032）
```

> 项目标准告警集按 P2C/P2D 先例（`-Wall -Wno-DECLFILENAME
> -Wno-MULTITOP`，生成 include 未产生告警）。日志：
> `/home/yanlu/gentmp/tmp/lint_d3.log`（exit 0）。

### 2.2 iverilog 编译（Verilog-2001）

```bash
iverilog -g2001 -Icore/generated -o $TMPDIR/nwd3_tb.vvp \
  core/rtl/ct_nwisa_decode_core.v core/tb/tb_nwisa_decode_core.v
# exit 0
```

### 2.3 门禁：DLC 矩阵 + 语料（`run_nwisa_d3.sh`）

```bash
TMPDIR=/home/yanlu/gentmp/tmp core/tb/run_nwisa_d3.sh
# exit 0
```

脚本逐步输出（全部 rc=0）：

```text
[d3] iverilog build rc=0
wrote /home/yanlu/gentmp/tmp/nwisa_d3/dlc_matrix_golden.jsonl cases=174
[d3] golden_emit matrix rc=0
nwisa_d3_rtl_emit OK cases=174 rtl_cases=173 invariant_errors=0
[d3] rtl_emit matrix rc=0
compare stage=decode cases=174 fields=3112 mismatches=0 schema_errors=0 whitelist_hits=0 dc_hits=0
NWDEC_D1_HARNESS FINAL cases=174 schema_errors=0
[d3] compare matrix rc=0
wrote /home/yanlu/gentmp/tmp/nwisa_d3/corpus_golden.jsonl cases=368
[d3] golden_emit corpus rc=0
nwisa_d3_rtl_emit OK cases=368 rtl_cases=368 invariant_errors=0
[d3] rtl_emit corpus rc=0
compare stage=decode cases=368 fields=44080 mismatches=0 schema_errors=0 whitelist_hits=0 dc_hits=0
NWDEC_D1_HARNESS FINAL cases=368 schema_errors=0
[d3] compare corpus rc=0
NWDEC_D3_RUNNER FINAL matrix_rc=0 corpus_rc=0 PASS
exit 0
```

- **DLC 矩阵（174 golden 用例）**：`fields=3112 mismatches=0
  schema_errors=0 whitelist_hits=0 dc_hits=0`；
  `NWDEC_D1_HARNESS FINAL cases=174 schema_errors=0`；exit 0。
  RTL 实跑 173 条（DLC-15 compile 行按 golden `decode:null` 对齐，不产生
  RTL frame；比较器 cases=174，schema error=0）。
- **语料（368 golden 用例）**：`fields=44080 mismatches=0
  schema_errors=0 whitelist_hits=0 dc_hits=0`；
  `NWDEC_D1_HARNESS FINAL cases=368 schema_errors=0`；exit 0。
- RTL 发射器输出 `invariant_errors=0`（542 个实际 frame 全部通过
  testbench 结构不变量检查）。
- DLC-05 正向向量实测（matrix 3 条 accept）：`imm_w=2` 且完整 64-bit
  `imm` 分别为 `5`、`4294967298`、`18446744073709551615`，与 golden
  精确相等（`mismatches=0`）。DLC-05 未被误判 reject。
- 矩阵中最少覆盖 23 规则精确 `rule_id`（含 34 个 priority 向量）：
  全部 `dlc_rule` 与 golden 首条 rule 数值逐条相等。

### 2.4 结构不变量断言（testbench）

`core/tb/tb_nwisa_decode_core.v` 在每个 DBR 捕获点执行并累计
`invariant_errors`（任一失败驱动 `nwisa_d3_rtl_emit.py` 失败退出）：

1. `illegal=1` ⇒ `real_op_count==0` 且 `dbr_cor` 全 0（无部分 COR 泄漏）；
2. 合法 bundle：COR 数量 == `real_op_count`（≤13），逐条
   `fault_slot == COR 索引`（0..count-1 稠密无跳号），count 之外 COR 全 0；
3. sentinel 不计入 real op：COR 中不存在 O sentinel opcode `0xB1` 或
   D sentinel func `9`；合法 `form ∈ {0,1}`，form=0 时 `d_func/d_size=0`，
   form=1 时 `opcode=0`；
4. group 一致性：合法 `fmt<=15`、`len_bytes>=8`；`grp_mask` 置位槽号
   严格小于 payload_slots；置位边界数 ≤ `real_op_count-1`；
5. 合法 bundle `real_op_count<=13`。

结果：matrix/corpus 共 542 个实际 frame，`invariant_errors=0`。

### 2.5 控制路径定向测试（fetch-exc / flush / backpressure）

```bash
iverilog -g2001 -Icore/generated -o $TMPDIR/nwd3_ctrl.vvp \
  core/rtl/ct_nwisa_decode_core.v core/tb/tb_nwisa_decode_ctrl.v
vvp $TMPDIR/nwd3_ctrl.vvp
# exit 0
# NWDEC_D3_CTRL FINAL tests=5 errors=0
```

覆盖：fetch-exc header 已知（vec=2）、header 未知 len=0（vec=3）、
fetch-exc 优先于非法 fmt（vec=1）；`dbr_ready=0` 时输出稳定 + 三级流水
填满后 `bf_ready=0` 反压 + 释放后按序排空（pc 8000→8008→8010）；
`flush` 同拍 `dbr_valid` 门控为 0 且清空无旧输出残留。

---

## 3 时序 / 面积分析（契约 R3/C14）

### 3.1 已实现的流水方案

`ct_nwisa_decode_core.v` 为 **3 级弹性流水**（非单拍大组合）：

| 级 | 寄存内容 | 估算寄存器位 |
|---|---|---:|
| Stage 0 `s0_*` | BF 原始 512b + len 7 + pc 40 + exc 6 + valid | 566 |
| Stage 1 `m1_*` | slot word 15×32 + kind 15×3 + X 8×8 + L 8×32 + aux_b0/b1 15×8×2 + aux_ovf 15 + header/格式/长度标量 | ~1205 |
| Stage 3 `out_*` | DBR：pc+len+fmt+flags+real_count + 13×269 COR | 3567 |

- 阶段划分：**Stage 1 承接 header/格式查表、槽提取、X-aux 前缀和与
  8:1 aux 字节 mux**（原契约预测的最差 X-aux 路径）并寄存到 `m1_*`；
  **Stage 2** 组合完成槽序 O/D 解码、DLC-01..23 首错扫描、全局
  group/CF 检查与 COR 打包，结果进入 `out_*`。`out_*` 寄存器直接驱动
  `dbr_*`（§5.5/C14 的“DBR 与 egress 寄存器边界”在 D3 侧成立）。
- 握手：`out_can_load = !out_valid || dbr_ready`；
  `m1_can_load = !m1_valid || out_can_load`；
  `bf_ready = !flush && (!s0_valid || m1_can_load)`。空载时
  吞吐 **1 bundle/cycle**，延迟 **3 cycle**；反压时逐级保持。
- `flush` 同拍 `dbr_valid=0`，时钟沿清空三级有效位（无孤儿）。

### 3.2 X-aux 关键路径估算

- 契约 R3 预测 X 前缀和 + 8:1 byte mux 约 7 级；但真实解码需要按
  program order 对每个 O 槽查 `aux_bytes` 并累加。若用朴素串行累加
  （13 槽、每槽 4-bit 加法串行 + 表查找 + 8:1 mux），代表模型
  （`/tmp/opencode/xaux_est.v`，同表函数、13 O 槽 + 2 X 槽）经
  `yosys` 映射（`proc; opt; techmap; opt; abc -g AND,OR,XOR; ltp`）实测：
  - 单元数 **2167**（AND 978 / OR 879 / NOT 134 / XOR 124 + 26 mem 单元）；
  - 最长拓扑路径 **length=36 gate 单元**（从 `aux_bytes` 表查找到末端
    reserved-high-bit 检查），明显超出 7 级“算术级”的乐观预测，原因是
    串行前缀累加形成 12 层加法链 + 表/多路选择。
- 因此实际 RTL 在 Stage 1 采用 **Hillis-Steele 包含式前缀和**：4 个
  加法级（d=1/2/4/8）代替 13 槽串行累加，且每槽 aux 字节选择并行化，
  将该前缀/多路选择路径从 stage 2 移出并由 `m1_*` 寄存器截断。
  由此 Stage 1 中 X-aux 路径的结构化估算约为：opcode→`aux_bytes` 表
  查表（多级 mux）+ 4 级 5-bit 加法 + 8:1 字节 mux + 保留位检查，
  约 **16–20 个原语级**（而非朴素模型的 ~36 级）；较朴素串行链显著
  缩短。（平衡前缀代表模型的 yosys 综合在 120s 内未完成，未作为门禁
  证据；此处为保守结构化估算，朴素模型实测为上界参考。）
- 结论：单拍组合解码（尤其带串行前缀）不满足典型高频时序；本实现
  已实际拆分出 X-aux 前缀/字节选择流水级（Stage 1）并保留 DBR 输出
  寄存器边界。Stage 2 仍含 13 槽行为展开与全局规则扫描，是剩余最深
  路径；若目标频率要求更高，建议的下一刀（不改编码）：
  1. 将 13 槽 O/D 局部解码与局部规则检查并行后寄存“每槽候选 op +
     局部首错 + L claim 事件”，再进入全局优先级/claim 冲突/group/
     COR 紧凑化级（可在 Stage 2/3 间插入一级）；或
  2. 用共享 ROM 查表 + 分槽时分复用（DBQ 双缓冲吸收多拍延迟），
     以吞吐换面积；契约允许流水化/多拍与 µop cache，禁止改编码。
  两者均不改变已冻结的 DLC/DBR/COR 语义，且已验证的 RTL 行为可逐位
  保持。

### 3.3 面积估算与综合局限

- 完整 `ct_nwisa_decode_core.v` 的行为级展开（13 O 槽 + D 槽，循环
  展开为 73k+ 个 case 分支，含 256-entry opcode/A6/schema 表函数）
  在 `yosys` 的 `proc` 阶段超过 300s 超时（未得到完整统计）；本 lane
  无标准单元库/STA 约束，故面积/时序以“代表子模块综合 + 结构估算”
  给出，属诚实估算而非 signoff 数据。
- 面积量级估算：表函数为纯组合 case 查找并在展开槽中按实例复制
  （每 O 槽约 10+ 个查表/解码函数 + 每 D 半槽解码）；按代表模型
  （X-aux 13 槽 2167 等效门）与每槽 O 解码/A6/schema/COR 逻辑估算，
  当前未做资源共享的全并行解码核心约 **数万等效门（~10^4–10^5 GE 量级）**，
  以表查表和 13 槽并行展开为主。该实现优先保证逐位语义与验收门；
  生产化建议：把生成表集中为共享 ROM/多端口查表，或槽级时分复用
  （配合 DBQ/µop cache），可显著降低面积与组合深度而不改编码。

---

## 4 偏差 / 限制登记（Deviation / Gap Register）

| ID | 项目 | 说明 / 处理 | 影响 |
|---|---|---|---|
| D3-1 | COR 输出为扁平打包总线 | Verilog-2001 无 struct 数组；`dbr_cor[13*269-1:0]` 位布局在文件头与本报告 §1.5 冻结定义，无损对应 §4.8 字段 | 集成方按文档解包；不改变字段语义 |
| D3-2 | fetch-exc 的 `fmt`（len<4） | header 未知（len=0）时 `dbr_fmt=0`；len≥4 时取 header[5:0]；D1 矩阵/语料不含 fetch-exc 向量 | 定向 TB 覆盖 vec=1/2/3；无 golden 对照，语义按 §4.8/§2.5 合理落定 |
| D3-3 | fetch-exc `vec` 违例值 | `bf_fetch_exc_class` 为 `vec` 零扩展 5→6 bit；不把 vec=0/4..31 运行时改写（§2.5 称协议违例，非 DLC） | 集成时由 producer wrapper 保证合法枚举 |
| D3-4 | BFI 协议违例断言 | `bf_pc[1:0]!=0`（非 fetch-exc）、`bf_len_bytes` 与 fmt 表定长度不匹配、fetch vec 非法域：按契约 §2.3.4/§4.7 属协议违例，不是 DLC ILLEGAL；RTL 未将其转为 `dlc_rule`，也未内建 runtime assertion | 独立 TB 只驱动合法 frame；集成时可加 environ assertion/协议监视器 |
| D3-5 | DLC-14 D operand 域检查 | 3-bit A/B/C 域恒在 GPR r0..r7 / SIMM 0..7 内，与 decoder.py 一样是不可触发检查；RTL 保留结构语义（`not` C/C_imm 为可触发 DLC-14） | 无行为差异 |
| D3-6 | DLC-15 | 编译期 catalog 不变量，按契约硬件仅信任格式表，不建 RTL 负向门 | D1 矩阵 compile 行 decode=null |
| D3-7 | §4.5 逻辑 µop / macro_t 占位 | D3 只输出 DBR 占位字段（`illegal/rule/real_count/cor/len/fmt`）；ILLEGAL uop / macro_t 字段由 D4 golden 映射占位模型实现，不在 D3 core 内 | 符合 lane 边界；D3→DBQ 仅 DBR |
| D3-8 | 矩阵 RTL 行数 | 174 golden cases vs 173 RTL cases：DLC-15 compile 行无 bundle，emitter 输出 `decode:null` 与 golden 一致，比较器 `cases=174 schema_errors=0` | 非缺失；门禁通过 |
| D3-9 | 综合/STA 局限 | 未完成完整核心 yosys 综合（300s 超时）；无 PDK/约束；提供 X-aux 代表模型综合（2167 cells / LTP 36 gates）+ 平衡前缀结构化估算 + 面积量级估算 | 非 signoff 时序/面积；流水切分已按 C14 落 RTL |
| D3-10 | 吞吐验证粒度 | 功能门禁用逐 frame 握手驱动；弹性吞吐/反压/顺序在定向 TB 中覆盖填满+排空，未做随机满吞吐 cycle 级压力测试 | 握手逻辑支持空载 1 bundle/cycle；集成 DBQ 时按 ready/valid 语义等价 |
| D3-11 | 未修改冻结件 / 未 commit | 未改 D1 的 harness/comparator/golden/表/语料；未 commit（按要求） | 交付物均为新增文件 |
| D3-12 | G1–G3/G7 | COR 字段/立即数规范按 D1 golden 约定实现并门禁精确匹配 | 与 D1 一致 |

---

## 5 文件清单

新增（全部在工作树，未 commit）：

| 文件 | 说明 |
|---|---|
| `core/rtl/ct_nwisa_decode_core.v` | D3 解码核心 RTL（BFI 输入、3 级流水、完整 §4 解码/DLC-01..23、DBR/COR 输出、flush/fetch-exc/elastic 握手） |
| `core/tb/tb_nwisa_decode_core.v` | 独立 testbench：刺激文件驱动、DBR 结果输出、542 case 结构不变量断言 |
| `core/tb/tb_nwisa_decode_ctrl.v` | 定向控制路径 TB：fetch-exc（3 情形）/flush/反压与顺序排空 |
| `core/tb/nwisa_d3_rtl_emit.py` | 运行 vvp、解析 TB 输出、按 D1 §3.2 schema 输出 RTL JSONL（含 COR 解包） |
| `core/tb/run_nwisa_d3.sh` | 一键门禁：iverilog 编译 + golden emit + RTL emit + `nwisa_compare.py --stage decode`（matrix + corpus） |
| `core/rtl/NWDEC-D3-REPORT.md` | 本报告 |

只读使用/未修改：`core/generated/nwisa_dec_tables.vh`、
`core/nwisa/dec/decoder.py`、`core/tb/nwisa_*`（D1 全部文件）、
`core/rtl/NWISA-DECODER-CONTRACT.md`。临时验证产物位于
`/home/yanlu/gentmp/tmp`（不在仓库内）。
