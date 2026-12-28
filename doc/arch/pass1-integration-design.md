# Pass 1 Lane B 集成设计 — shadow 链 ID→IR

> 2026-12-29。依赖 lane A1 产出（adapter + ADAPTER-PORTS.md）后 dispatch。
> 上位约束：README §5（vendor 快照+可重复 patch、shadow 并行迁移）。

## 1. vendor 修改纪律（把 README §5.1 落为可执行规则）

- 基线 tag `vendor-openc910-baseline`（= b91c909）已冻结 pristine 状态；
  **git 本身即 patch 机制**：`git diff vendor-openc910-baseline -- C910_RTL_FACTORY`
  永远可得全部 vendor 改动，`git checkout vendor-openc910-baseline -- <path>`
  可逐文件还原。不另建 patch 管道。
- vendor 内全部改动必须：(a) 纯 additive，`` `ifdef UISA_SHADOW`` 包裹；
  (b) 独立 commit（commit message 前缀 `vendor-shadow:`），不与 core/ 工作混合；
  (c) 默认编译（无 define）netlist 与基线完全一致。
- 验证一致性方法：不带 define 的 verilator 展开后，除行号/文件名元数据外
  无逻辑差异（用 baseline 回归 + lint 日志比对近似确认；精确 netlist 对比
  成本高，Pass 1 接受近似）。

## 2. 结构

```
ct_idu_id_dp (vendor, additive taps)
   │  post-split slot view ×4（opcode/length/inst_type/split/role/ctx）
   ▼
ct_idu_uop_pack (core/rtl, 新)                ← 实例化 4× ct_idu_uop_rv64
   │  ×4 slot: luop[157:0] + macro_t[46:0]（含 grouping：first/last/group_seq）
   ▼  与 legacy 178bit IR 字同拍钟控（同 clock-enable/flush/kill 条件）
shadow IR 寄存器链 ×4 slot（additive，在 ir 边界）
   ▼
ct_idu_uop_mon (core/rtl, 新)                 ← 结构断言 + 计数器 + $display
   │  error_count/valid_count → 测试台可观测（防 Verilator DCE）
```

## 3. packer 职责（ct_idu_uop_pack.v）

- 实例化 4 个 `ct_idu_uop_rv64` adapter（每 slot 一）。
- **grouping 逻辑**（adapter 职责外）：按 legacy split 信号状态机生成
  first/last/group_seq/macro_ref；规则按 uop-spec §6 映射表：
  - 普通指令：单 µop macro，first=last=1，group_seq=0。
  - split 流：首 piece（split=1 且非 continuation）first=1；末 piece
    （split=0 的 continuation）last=1；group_seq 跨周期递增连续。
  - continuation 判定需跨周期状态——packer 是 Pass 1 唯一含时序逻辑的新模块。
- macro_t 组装：pc_off/inst_len 来自 legacy IR 字段镜像；exception/cf_kind/
  serial/privileged 来自 adapter 旁带输出；commit_kind Pass 1 恒 NORMAL
  （split macro = GROUP）；isa_meta_ref/restartable 恒 0。
- flush/kill/stall 时 shadow valid 与 legacy valid 严格一致；payload 寄存器
  不复位（仅 valid 复位），沿 legacy ICG 风格。

## 4. monitor 职责（ct_idu_uop_mon.v）

结构断言（uop-spec §10 Lane B 清单）：
- shadow_valid == legacy_valid（逐 slot 逐拍）。
- dst_vld 一致性：`luop.dst_vld == (IR_DST_VLD && !IR_DST_X0)`（x0 canonical 规则）。
- op_class ↔ IR_INST_TYPE 映射表（白名单化的伪类型豁免）。
- 每 macro 恰一 first 一 last；group_seq 从 0 单调连续；macro_t 跨 piece 复制一致；
  flush 后无孤儿 continuation。
- inst_len == (IR_LENGTH ? 4 : 2)（首 piece）。
- 计数器：valid 总数、各 op_class 分布、违例计数（分类）。违例 $display +
  error_count 非零；测试台末尾报告。
- 全部 `ifdef UISA_SHADOW` 包裹。

## 5. 验收门

1. 默认构建（无 define）：`ci/baseline/run_baseline.sh` PASS，与基线一致。
2. shadow 构建（`+define+UISA_SHADOW`）：baseline 两用例 PASS +
   monitor error_count=0（hello_world 与 ISA_IMAC 均含 AUIPC/indexed-split 覆盖）。
3. floor suite（CI lane 产出）在 shadow 构建下不回归。
4. verilator lint 零新增 warning；iverilog 编译通过。

## 6. lane B 第一交付物

`core/rtl/INTEGRATION-MAP.md`：tap 点的精确 file:line（ct_idu_id_dp 输出端
slot 信号名、IR 边界寄存器位置、clock-enable/flush 信号名），4 slot 与
legacy 的对应关系，以及 vendor 改动清单预估（哪些文件加哪些 tap）。
写代码前由我过目。

## 7. 已核验事实（orchestrator 预查，2026-12-29）

- **post-split IR 字是 ID 模块的输出端口**：`dp_id_pipedown_inst0..3_data[177:0]`
  （`ct_idu_id_dp.v:138-141`）。这意味着 shadow 逻辑可以**在 IDU 顶层
  （id/ir 互连层）实例化为全新模块**，vendor 侵入最小化 = 一处 `` `ifdef``
  实例化 + 连线，不需要在 id_dp 内部做手术。lane B 应优先评估此方案。
- decode context（cp0_idu_fs/frm/vill/cskyee）为 IDU 输入端口
  （`ct_idu_id_dp.v:84-88` 经 id_dp 内部消耗），顶层应同样可得——lane B 核实。
- IR 边界寄存器的确切位置（pipedown 在 id 内打拍还是 ir 输入打拍）与
  clock-enable/flush 信号名待 lane B 定稿。
