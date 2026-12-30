# P2D-U0 报告：uISA v0.3 增量实现合并（U0 lane）

日期：2026-12-31
契约：`core/rtl/NWISA-DECODER-CONTRACT.md`（冻结 v1.1，tag
`nwisa-decoder-contract-frozen`，commit `4bdc62d`）§6/§9.6/§10.5
前序条件：2d-A 已 release `uisa_spec.py`（已提交）；D1 golden/harness 已提交
约束：未 commit；未改冻结语义/编码文档、golden decode tables、NWISA
catalog、`decoder.py`、vendored RTL（`C910_RTL_FACTORY/` 本 lane 零改动）、
D1/D3 NWISA harness、2d ci 脚本。

---

## 0. 结论摘要

| 交付项 | 状态 | 关键证据 |
|---|---|---|
| §6 全部增量实现（attributes/inst_len/fault_slot/IMM_W/MERGE64/MERGE_W32/SCRATCH_INT/FN/COND/GROUP 文档/STORE_DATA 无 FN/isa_meta 记录） | ✅ | `uisa_spec.py` import-time `_validate()` 断言；`uisa_spec.py` exit 0 |
| `uisa_defs.v` 重生成 + `--check` 闭合 | ✅ | `uisa_gen.py --check` exit 0；文件 930 行 |
| 冻结 RV64 P2X(57)/P2BX(84) 视图 nil-interaction | ✅ | `PIPE2_EXEC_FIELDS`/`PIPE2B_EXEC_FIELDS` 未改；`vendor_surgery.py --check --queue all` exit 0（14 文件 byte-identical） |
| D1 golden 同步 | ✅ | `nwisa_uop_map_golden.py --selfcheck` exit 0（202/49）；自写逐字段对照 0 差异 |
| `golden_rv64.py --selftest` | ✅ | `205 cases PASS`，exit 0 |
| adapter selfcheck / p2bmap audit / p2b/p2d mapper check | ✅ | 均 exit 0 |
| shadow 重建 + 仿真（hello_world / ISA_IMAC） | ✅ | `REBUILD_SIM=1` shadow build exit 0；total_valid=3992/4387，error_count=0，violations=0 |
| baseline / floor 抽点仿真 | ✅ | baseline hello_world PASS；floor csr PASS（两构建 filelist 不含 uisa_defs/uop，无需重建） |
| p2b/p2c/p2d 穷举 harness 编译级 + 快检 | ✅ | 13 个 testbench iverilog 编译 exit 0；`tb_p2b_synth`/`tb_p2b_invariance` PASS |
| 报告 | ✅ | 本文件 |

---

## 1. 逐项实现映射（契约 §6）

| §6 项 | 实现位置/方式 | 状态 |
|---|---|---|
| I attributes 12→16 | `ATTR_BITS` 新增 `PREDICATED=12, BE=13, SO=14, RFU=15` 与 `COND_LSB=0`；`LUOP_FIELDS` attributes=16，原位扩宽（低位 [11:0] 偏移不变，新 4 位追加在 [165:162] / NWISA [197:194]） | ✅ |
| II `macro_t.inst_len` 5→7 | `MACRO_FIELDS` inst_len=7；后续字段原位 +2；`MACRO_WIDTH=49`（详见 §4） | ✅ |
| III `fault_slot[3:0]` | 追加于 `LUOP_FIELDS` 末尾，RV64 [169:166] / NWISA [201:198]；`_validate()` 锚定；RV64 golden 默认 0 | ✅ |
| IV `IMM_W` profile | `luop_fields(imm_w)`；`IMM_W_RV64=32` 默认（170 bit）与 `IMM_W_NWISA=64`（202 bit）；`LUOP_FIELDS`/`LUOP_LAYOUT`/`LUOP_WIDTH` + `LUOP_FIELDS_NWISA`/`LUOP_LAYOUT_NWISA`/`LUOP_WIDTH_NWISA`；P2X/P2BX 显式字段表不参数化 | ✅ |
| V `RESULT_MODE` | `MERGE64=8, MERGE_W32=9`；新增 `MERGE_LEGAL_OPERAND_SIZE` 与 `assert_result_mode_operand_size()`，import 时断言合法/非法组合（`MERGE64` 仅 B64、`MERGE_W32` 仅 B32） | ✅ |
| VI `INT_ALU` FN | `NOP=0x17, NOT=0x18, ADD_C=0x19, ADC=0x1A, SUB_C=0x1B, SBC=0x1C`（原 0x17..0x1C 空闲）；import 断言无冲突 | ✅ |
| VII `CMP_TEST` FN | `CMP=0x60`（cond 走 `attributes[3:0]`）；类内唯一断言；与 FP `FMIN=0x60` 的跨 op_class 值复用见 §6 偏差/登记 | ✅ |
| VIII `PRED_OP` FN | `PAND/POR/PXOR/PNOT/PMOV=0xF0..0xF4`；断言值唯一且避开 `0xFF` | ✅ |
| IX `SEL_CMOV` | 复用 `CSEL=0x70`（无新增表项，仅在注释说明） | ✅ |
| X LOAD/STORE_ADDR/STORE_DATA | `STORE_DATA`（op_class 10）注释明确保留、**不分配 FN**（R2-S4）；既有 LD/ST 值不动 | ✅ |
| XI `commit_kind` GROUP | `COMMIT_KIND` 注释写入 GROUP 原子提交/异常/中断边界语义、NORMAL/SERIAL 不用于 NWISA、serial 位承载、ATOMIC/ASSIST 保留；枚举值不变 | ✅ |
| XII `ATOMIC` op_class | 注释明确 NWISA v1 不使用；值不变 | ✅ |
| XIII BRANCH / BARRIER / SYSTEM | 仅注释对应 NWISA 复用约定，FN 表既有值未改 | ✅（既有值复用，无新表项） |
| XV `isa_meta_ref[7:0]` + 侧表 | `ISA_META_REF_W=8`；`INVALID=0`、`MIN_VALID=1`、`MAX_VALID=255`；`ISA_META_CORE_FIELDS`（10 字段，99 bit，LSB-first `layout()`）及 `ISA_META_CORE_LAYOUT/WIDTH`；sidecar `64 B / 512 bit`；`uisa_gen` 输出 `UISA_ISA_META_*` 宏（默认不改变 legacy 消费） | ✅ |
| XVII `COND` | 新增 `LE=6, GT=7, LEU=8, GTU=9`；0..5/14/15 不变；import 断言精确值 | ✅ |
| XIX `SCRATCH_INT=9` | `REG_CLASS` 新增 `SCRATCH_INT=9`（4-bit 既有字段，不增宽；注释：无架构索引/写一次/bundle-local/仅 src/dst）；P2X/P2BX 不涉及 | ✅ |
| XX `STORE_DATA` 无 FN | 与 X 同项；`FN` 表未添加任何 STORE_DATA FN | ✅ |

`uisa_gen.py` 生成内容：新增/更新上述枚举、attributes bit/mask（旧 bit<12 仍为
`12'hiii` 文本，新 bit≥12 为 `16'hiiii`）、三类 profile 的 LUOP/MACRO 布局
宏、`UISA_ISA_META_*` 宏、冻结 P2X/P2BX 布局宏（数值不变）。

### 1.1 §6.4 精确偏移校验（import-time `_validate()`）

| profile | 字段数 | 宽度 | 锚点 |
|---|---:|---:|---|
| RV64 default（IMM_W=32） | 32 | **170** | 全部 32 字段按 §6.4 RV64 表逐字段断言（attributes [165:150]、fault_slot [169:166]） |
| NWISA（IMM_W=64） | 32 | **202** | 全部 32 字段按 §6.4 NWISA 表逐字段断言（imm [166:103]、attributes [197:182]、fault_slot [201:198]） |
| macro_t 新布局 | 12 | **49** | 全部 12 字段按 §6.3 逐字段断言（inst_len [21:15]、isa_meta_ref [48:41]） |
| 冻结 P2X / P2BX | — | **57 / 84** | `imm=(25,32)/(37,32)`、`attributes=(13,12)/(72,12)` 不变 |

---

## 2. 命令与结果（精确命令 + exit 码）

所有命令在 `/home/yanlu/m68k-c910` 执行；日志在 `/tmp/opencode/`（或命令所示）。

### 2.1 生成器 / 规范 / golden

```bash
python3 core/generator/uisa_spec.py                         # exit 0; 打印 RV64 170 / NWISA 202 / MACRO 49 / P2X 57 / P2B 84
python3 core/generator/uisa_gen.py --check                  # exit 0; match: core/generator/../generated/uisa_defs.v
python3 core/generator/uisa_fp_adapter.py --selfcheck       # exit 0; UISA_P2D_SELFCHECK PASS ... luop_width=170 fn_collisions=0
python3 core/tb/nwisa_uop_map_golden.py --selfcheck         # exit 0; nwisa_uop_map_golden OK LUOP_WIDTH=202 MACRO_WIDTH=49
python3 core/generator/golden_rv64.py --selftest            # exit 0; golden_rv64 selftest: 205 cases PASS
python3 core/generator/p2bmap_audit.py                      # exit 0; P2B_AUDIT RESULT PASS
python3 core/generator/p2bmap_gen.py --check                # exit 0; p0map/p1map byte-identical
python3 core/generator/p2dmap_gen.py --check                # exit 0; p6map/p7map/p2d_checks.vh byte-identical
python3 core/generator/vendor_surgery.py --check --queue all # exit 0; 14 文件 byte-identical（日志 /tmp/opencode/vs_final.log）
```

自写 D1 golden 同步对照（确认 `uisa_spec` 与 D1 golden 的 NWISA 布局/枚举
逐项一致）：`GOLDEN_SYNC errors=0`（LUOP_NWISA 32 字段、MACRO_NWISA 12 字段、
REG_CLASS/OP_CLASS/FN(子集)/RESULT_MODE/IMM_KIND/CF_KIND/COMMIT_KIND/COND/
EXC_CLASS/ATTR_BITS 全一致）。

### 2.2 nil-interaction 关键证据

- `vendor_surgery.py --check --queue all`：exit 0，14 个 vendored 文件
  byte-identical（2a/2b/2c/2d 生成 overlay 不因 uisa_defs 改变）。
- 对 `git show HEAD:core/generated/uisa_defs.v` 与当前生成文件在
  `UISA_SHADOW` 分支做预处理宏对比：旧宏集合 missing=0、value diff=0
  （即冻结 shadow / P2X/P2BX 消费的 `UISA_LUOP_*`/`UISA_MACRO_*`/`UISA_ATTR_*`
  数值逐项不变）。
- profile 宏检查：`default -> LUOP 170 / MACRO 49 / attrs 165:150 / imm 134:103`；
  `UISA_SHADOW -> 162/47/attrs 161:150/imm 134:103`；
  `UISA_NWISA_PROFILE -> 202/49/attrs 197:182/imm 166:103`。

### 2.3 构建 / 仿真回归

```bash
REBUILD_SIM=1 THREADS=$(nproc) bash ci/shadow/run_shadow.sh hello_world
# exit 0; shadow 重建成功；hello_world PASS total_valid=3992 error_count=0 violations=0
#   日志：ci/shadow/logs/sim_build_shadow.log, ci/shadow/logs/hello_world.sim.log

bash ci/shadow/run_shadow.sh ISA_IMAC
# exit 0; ISA_IMAC PASS total_valid=4387 error_count=0 violations=0
#   日志：ci/shadow/logs/ISA_IMAC.sim.log

bash ci/baseline/run_baseline.sh hello_world
# exit 0; PASS hello_world (TEST PASS)
#   日志：ci/baseline/logs/hello_world.sim.log

bash ci/floor/run_floor.sh csr
# exit 0; csr PASS run_case.report=TEST PASS
#   日志：ci/floor/logs/csr.sim.log
```

说明：baseline/floor 的 filelist（`smart_run/logical/filelists/`,
`C910_RTL_FACTORY/gen_rtl/filelists/`）不包含 `uisa_defs.v` 或
`core/rtl/ct_idu_uop_*`（仅 `UISA_P2*`/`UISA_SHADOW` 分支才 include，默认构建
无这些 define），因此复用既有 Verilator 模型；唯一消费 uisa_defs 的 shadow
构建已 `REBUILD_SIM=1` 从新头文件重新编译并通过。

### 2.4 p2b / p2c / p2d harness 编译级 + 快检

用新 `uisa_defs.v` 对 13 个既有 testbench 做 iverilog 编译（同各
`run_p2b/p2c/p2d_exhaustive.sh` 的参数与源文件）：

```bash
# p2b: tb_p2b_{compressed,control32,imm32,src1_sel0,src1_sel1,synth,invariance}
# p2c: tb_p2c_{exhaustive,invariance,fuzz}
# p2d: tb_p2d_{exhaustive,invariance,fuzz}
# 13/13 iverilog -g2012 编译 exit 0（产物 /tmp/opencode/u0build/）
vvp /tmp/opencode/u0build/tb_p2b_synth.vvp        # exit 0; P2B_SYNTH RESULT PASS
vvp /tmp/opencode/u0build/tb_p2b_invariance.vvp   # exit 0; P2B_INVARIANCE RESULT PASS (v_samples=2048 cases=14336 leg_viol=0 map_viol=0)
```

Lane A 编译级：`iverilog -g2001` 编译 `core/tb/tb_lanea.v` +
`ct_idu_uop_rv64.v` + pipe0..4 legacy decoder exit 0；
`core/rtl/tb_adapter_smoke.v` 编译并运行 exit 0。

---

## 3. Nil-interaction 证明（逐 §6.13 项）

| 增量 | RV64 冻结视图/构建影响 | 证据 |
|---|---|---|
| attributes 12→16 | P2X 57/P2BX 84 显式字段表仍为 12 bit；RV64 只产生低 12 位，新 [15:12]=0 | `PIPE2_EXEC_FIELDS`/`PIPE2B_EXEC_FIELDS` 未改；`_validate()` 断言；`vendor_surgery --check --queue all` rc 0 |
| fault_slot 追加 | P2X/P2BX 不含；RV64 恒 0；既有逻辑字段偏移不变（追加 [169:166] RV64 / [201:198] NWISA） | `_validate()` 锚定全 32 字段；D1 golden sync 0 差异 |
| inst_len 5→7（原位 resize） | 冻结 IR/P2X/P2BX 不含 macro_t；macro_t 仅 shadow packer/monitor 使用；RV64 length 2/4 值语义不变 | 见 §4；shadow 重建仿真 PASS |
| imm profile | RV64 default IMM_W=32，逻辑宽度 170 仅由 attrs+fault_slot 造成；P2X/P2BX 固定 imm32 | `_validate()`；`golden_rv64 --selftest` 205 PASS |
| MERGE64/MERGE_W32 | RV64 不产生 8/9；既有 0..7 不变；10..15 保留 | 枚举加法；`assert_result_mode_operand_size` 断言 |
| 新 FN（NOP/NOT/carry/CMP/PRED_OP） | RV64 golden/adapter 不产生；RV64 原有 FN 值不变；`CMP=0x60` 与 FP FMIN 跨 op_class 复用见 §6 | FN 断言；adapter selfcheck 0 collision；golden 205 PASS |
| COND 6..9 | 既有 0..5/14/15 不变；RV64 不使用 6..9 | 枚举加法；golden 205 PASS |
| commit_kind GROUP | RV64 值/用法不变；仅 NWISA 语义注释 | 无枚举值变化 |
| isa_meta_ref 侧表 | 字段本身 8-bit 既有；ref=0 无效与 RV64 `isa_meta_ref=0` 兼容；记录格式仅 NWISA 写表 | 新常量/宏不影响 legacy 消费 |
| SCRATCH_INT=9 | 4-bit 既有 class 字段，不增宽；RV64 永不产生 | `_validate()`；LUOP 宽度 170/202 仅由 attrs/fault_slot/imm 解释 |
| STORE_DATA 无 FN | 既有 STORE_DATA 无 FN 不变 | FN 表未新增 |
| ATOMIC / pred 判别 | 既有不变，无新字段 | 无布局变化 |

净结论：RV64 冻结视图 P2X 57 / P2BX 84 与既有 golden 输出语义/字节不变；
默认（无 UISA_P2/SHADOW define）构建不 include `uisa_defs.v`；shadow 构建在
`UISA_SHADOW` 下获得与 v0.2 完全相同的布局宏；NWISA 新消费者使用独立
profile/默认新布局宏。

---

## 4. `inst_len` 扩宽与旧消费方兼容（精确说明）

- 契约称本项为“全部加法”，但 `macro_t.inst_len` 是**原位扩宽 5→7 bit（resize）**，
  并非纯尾部追加：`pc_off[14:0]` 不变，`inst_len[21:15]`，其后所有字段
  （exception_class..isa_meta_ref）相对 v0.2 偏移 **+2**，总宽度 47→49。
  本实现按契约 §6.3 精确布局实现，不将其伪装为 append-only。
- 现有冻结 shadow packer/monitor/tb 硬编码 162-bit `luop` / 47-bit `macro_t`，
  且用 `UISA_LUOP_ATTRIBUTES`/`UISA_MACRO_*` 宏读写固定宽度向量。若默认生成
  直接改变这些宏的位段，会触发越界选择/写回。按契约 §6.14 #4 的
  “profile-gate 或 shadow-only 承载”允许项，`uisa_gen.py` 在生成头文件中按
  Verilog define 分三支：
  - `UISA_SHADOW`：冻结 v0.2 兼容布局（LUOP 162、MACRO 47、attrs 12-bit）；
    2a/2b/2c/2d 所有既有并行/切换构建均定义 `UISA_SHADOW`，因此网表/视图不变。
  - `UISA_NWISA_PROFILE`：NWISA v0.3 profile（LUOP 202、MACRO 49、IMM_W=64）。
  - 默认（无上述 define）：RV64 v0.3 profile（LUOP 170、MACRO 49、IMM_W=32）。
- 这样同时满足：契约 §6.3/§6.4 新布局宏存在且偏移精确；shadow/2d 冻结视图
  不变（旧宏文本数值 diff=0）；`uisa_defs` 仍由 `uisa_gen.py --check`
  字节一致闭合。`UISA_SHADOW` 与 `UISA_NWISA_PROFILE` 不应同时定义
  （若同时定义，当前实现优先 legacy 冻结视图）。

---

## 5. 消费方最小同步（相关偏移/回归脚本）

为保持既有回归命令可运行，做了两处**非行为语义**最小同步（不改变任何冻结
golden/encoding）：

1. `core/generator/uisa_fp_adapter.py`（selfcheck 消费 `LUOP_WIDTH` 与 FN 表）：
   - 宽度守卫由 `162` 更新为 RV64 v0.3 `170`（契约 §6.4）；
   - FP 与“其他 FN 值”碰撞检查排除 `CMP`：契约 §6.7 将 CMP 唯一性限定在
     `CMP_TEST` op_class，`CMP=0x60` 与 FP `FMIN=0x60` 由 op_class 区分
     （见 §6 登记）；FP 内部唯一性与 FP vs 其他非 CMP 的检查保持不变。
2. `core/tb/compare_lanea.py`（Pass1 Lane A 回归脚本）：当 RTL JSON 无
   `fault_slot` 键时按 RV64 不变量 0 处理（冻结 162-bit shadow RTL 不输出该新增
   字段）。其余字段比较逻辑未动。

未改 `core/tb/nwisa_*`（D1/D3 写域）、未改 `ci/p2a/run_p2a.sh` 等 2d 脚本、
未改 `golden_decode_tables.json`/`decoder.py`/catalog/`C910_RTL_FACTORY/`。

---

## 6. 偏差 / 契约冲突登记 / 未跑项

### 6.1 登记：`CMP=0x60` 与 FP `FMIN=0x60` 同值（非 improvised）

- 契约 §6.7 指定 `CMP_TEST/CMP=0x60`；现有 `uisa_spec.FN` 已有
  `FP/FMIN=0x60`（2d-A 分配）。8-bit function_id 值空间全局唯一性在既有
  `uisa_fp_adapter` 碰撞检查中曾被要求。
- 处理：**不修改契约指定值、不修改既有 FP 值**；按契约 §6.7
  “CMP 类内唯一”采用 op_class 作为命名空间判别（logical_uop 同时携带
  `op_class=5` 与 `function_id=0x60`）。`_validate()` 显式断言 0x60  owners
  恰为 `["CMP","FMIN"]` 并断言 CMP 在 CMP_TEST 侧唯一。adapter 碰撞检查相应
  豁免跨 op_class 的 CMP（§5）。
- 追溯：`NWISA-DECODER-CONTRACT.md` §6.7（CMP_TEST 0x60 类内唯一）与
  §6.13（FN 断言）；D1 golden FN 子集仅含 CMP=0x60 不含 FP 函数，与实现不冲突。
  若后续 oracle 要求 8-bit 复合键绝对全局唯一，需另开版本分配 CMP 新值
  （本 lane 不擅自改值）。

### 6.2 契约 §6.1 表格“全部加法”与 `macro_t.inst_len` 原位扩宽的措辞调和

如 §4 所述：`inst_len` 为原位 resize，导致后续字段 +2；这是契约 §6.3 明确
指定的布局（[21:15] 及 +2 偏移）。本实现以 §6.3 精确偏移为准，并将旧
consumer 通过 `UISA_SHADOW` profile-gate 保持逐位不变（契约 §6.14 #4 允许）。

### 6.3 未跑 / 跳过（如实列明）

- 未重跑完整 p2b/p2c/p2d 穷举矩阵（只做 13 TB 编译级 + p2b synth/invariance
  实跑；全量 exhaustive 未跑）；未重跑 `run_p2a.sh` 全矩阵；未跑完整 Lane A
  quick/full 向量；未重跑 baseline/floor 重编译（只复用既有 Vtop 抽点
  hello_world/csr；因两 filelist 不引用 uisa_defs/uop，且唯一消费者 shadow
  已重建验证）。
- 这些属于“未跑=未跑”，不作为已跑声明；零 RV64 影响由
  `vendor_surgery --check --queue all`、`UISA_SHADOW` 旧宏 diff=0、
  shadow 重建 hello/ISA_IMAC、golden 205 PASS 与视图布局断言共同支撑。

### 6.4 修改文件清单（未 commit，`git diff --stat`）

```
 core/generated/uisa_defs.v        | 552 +++++++++++++++++++++-----
 core/generator/uisa_spec.py       | 330 +++++++++++++++++++++++-
 core/generator/uisa_gen.py        |  79 +++-
 core/generator/uisa_fp_adapter.py |  16 +-
 core/tb/compare_lanea.py          |   5 +-
 core/rtl/P2D-UISA030-REPORT.md    | 新增（本文件）
```

工作树中另有既有并行 lane 的 vendored RTL 修改（非本 lane 引入；本 lane
`vendor_surgery --check --queue all` exit 0 证明生成 overlay 未变）；本 lane
运行回归刷新了 `ci/baseline/logs/hello_world.sim.log` 与
`ci/floor/logs/csr.sim.log`（证据日志，未提交）。

---

## 7. §9.6 FINAL 行

```
NWDEC_U0_DIFF FINAL fields=32 width_old=162 width_new=202 offset_mismatch=0 errors=0
NWISA_UISA030 FINAL --check=0 baseline=1 floor=1 errors=0
```

（注：`width_new=202` 为 NWISA profile 目标宽度；RV64 default profile 宽度为
`162→170`，macro_t `47→49`，均在 `_validate()` 中同样断言零偏移错误。）
