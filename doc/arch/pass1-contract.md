# Pass 1 实施契约 — shadow µop 容器 + RV64 适配器

> 状态：v1.0，2026-12-29。本文件是 Pass 1 所有实施/验证 lane 的**接口契约与
> 分工边界**。上位文档：`doc/arch/uop-spec.md` v0.2（语义决策）、
> `doc/arch/recon/rf-pipe-decoder-semantics.md`（legacy 译码 ground truth）、
> `doc/arch/recon/idu-inventory.md`（IDU 结构事实）。
> oracle 评审结论已并入 uop-spec v0.2，不重复。

## 1. 目录与文件归属（写范围边界）

| 路径 | 内容 | owner |
|---|---|---|
| `core/generator/uisa_spec.py` | 枚举/布局单一事实源 | orchestrator（已存在，158bit luop / 47bit macro） |
| `core/generator/uisa_gen.py` → `core/generated/uisa_defs.v` | Verilog-2001 位域宏 include | orchestrator（已存在，**生成物禁止手改**） |
| `core/rtl/ct_idu_uop_rv64.v` | RV64 post-split slot 适配器（纯组合） | lane A1 |
| `core/generator/golden_rv64.py` | Python golden 译码模型（含 RVC） | lane A2 |
| `core/tb/` | Lane A 差分单元测试 harness | lane A3（A1+A2 就位后） |
| `core/rtl/ct_idu_uop_pack.v` + ID 集成 + shadow 链 | Lane B 集成（Pass 1 后半） | lane B（后续 dispatch） |
| `ci/floor/` | floor suite 扩充（additive only，不改 run_baseline.sh） | lane CI |

## 2. 适配器契约（lane A1）

### 2.1 模块形状

```
module ct_idu_uop_rv64 (
  // ---- post-split legacy slot view ----
  slot_opcode[31:0],     // 重写后的 opcode（压缩指令低 16 位有效，高 16 位按 don't-care 处理）
  slot_length,           // 1 = 4-byte, 0 = 2-byte（压缩）
  slot_inst_type[8:0],   // legacy IR_INST_TYPE one-hot（精确宽度以 ct_idu_ir_dp.v 参数为准）
  slot_split,            // IR_SPLIT（还有后续 piece）
  slot_role[??:0],       // AMO/分裂角色消歧——宽度与编码由 lane A1 分析 split_long 后定稿
  // ---- decode context ----
  cp0_idu_fs[1:0], cp0_idu_frm[2:0], cp0_idu_vill, cp0_idu_cskyee,
  // ---- outputs ----
  luop[161:0],           // uisa_defs.v 位域布局，纯组合
  cf_kind[3:0], exc_class[5:0], exc_vld, privileged,
  serial_before, serial_after, inst_len[4:0]  // macro 语义旁带（packer 用）
);
```

- **纯组合 Verilog-2001**，无时钟无状态；`` `include "uisa_defs.v"``（include 路径
  由 filelist/编译选项提供，不写死相对路径）。
- lane A1 **第一交付物**（写代码前）：`core/rtl/ADAPTER-PORTS.md`——精确端口表
  + 每端口来源（ct_idu_id_dp.v / ct_idu_ir_dp.v file:line 锚点）+ `slot_role`
  编码定义。关键分析任务：AMO 分裂 piece（lr/sc/amoload/amoalu/amostore）在 ID
  输出端**靠什么信号互区分**（`ct_idu_id_split_long.v` 的 INST_TYPE 重写、
  pipe 路由、split_num 复用）；若无充分信号，提出最小补充方案并标注为开放问题
  而非擅自发明。
- 伪指令映射按 uop-spec §7 表；压缩指令规范化到 32-bit 等价语义
  （`inst_len=2` 保留）；x0 规则、立即数 canonical 规范化按 uop-spec §8/§3。
- FP/向量指令：合法（按 fs/vill context）时输出 `op_class=FP/VECTOR`、
  `function_id=0`、`ext_func=0`、其余字段尽力而为 + `attributes[0]=1`
  （UNSUPPORTED 标记，Pass 1 不验证其语义）；非法时按 illegal 路径。
- illegal 判定：覆盖 RV64IMAC + T-Head 自定义 + 压缩的非法/HINT 编码空间，
  受 decode context 门控（`ct_idu_id_decd.v`/`ct_idu_id_decd_special.v` 为参照）。
- 不使用 latch；default 分支必须给出确定值（不用 x 填充——x 语义归 golden
  比对层处理）。

### 2.2 立即数 canonical 规则（务必精确）

`imm[31:0]` = 语义值的低 32 位；执行侧按 `operand_size` 符号扩展到 64。
- I/S/B 型：符号扩展后取低 32。
- U 型（lui/auipc）：`imm20 << 12` 的值（**移位在译码完成**，与 legacy pipe0
  的 raw 未移位表示不同——这是刻意的 canonical 化）。
- J 型：符号扩展的 21-bit 偏移低 32 位。
- shift 类：shamt 零扩展。
- addsl/ext/extu：T-Head 特殊语义按 rf-pipe-decoder-semantics.md §pipe0 imm
  小节（ext 的 width 字段、`op[31:26]-op[25:20]` 计算）。
- csr 的 zimm：零扩展；csr 地址进 `imm[11:0]` 高位零。
- 无立即数时 `imm_kind=NONE`、`imm=0`。

## 3. golden 模型契约（lane A2）

`core/generator/golden_rv64.py`：
- 输入：32-bit opcode（或 16-bit 压缩）+ length + decode context；输出：
  与 luop 布局一致的 Python dict（用 `uisa_spec.py` 的 LUOP_LAYOUT 键名）。
- **独立实现**：从 RISC-V 规范语义出发（不是 RTL 的 Python 翻译），覆盖
  RV64I/M/A/C 全部指令 + T-Head 自定义子集（与适配器同一集合：
  rf-pipe-decoder-semantics.md 列出的 xtheadbt/indexed/fma 无——仅整数/访存/
  分支/系统/屏障）。
- 同样实现 x0 规则、canonical 立即数、压缩规范化、context 门控 illegal。
- 提供 `decode(opcode, length, ctx) -> dict` 与 CLI（批量 hex 输入 → json 行输出），
  供 harness 桥接。
- 不做：split 展开（golden 以 post-split 单片为输入，与适配器同边界）；
  FP/向量只判合法性 + UNSUPPORTED 标记，不译语义。

## 4. 验证门（复述 uop-spec §10，作为验收标准）

- **Lane A 硬门**：adapter vs golden vs legacy pipe0/1/2/3/4 三方差分，
  零未解释 mismatch。激励集含伪指令流、context 变体、压缩高 16 位扰动、
  约束随机非法编码。
- 白名单三分类计数（表示法差异/adapter bug/legacy bug）。
- iverilog 为 x-aware 比对工具；Verilator 用于 lint/elaboration 检查。
- 适配器必须通过 `verilator --lint-only` 与 iverilog 编译，零 warning
  （width/latch/caseincomplete）。

## 5. 非目标（Pass 1 不做）

- 不做 split/microcode 展开逻辑迁移（消费 post-split 视图）。
- 不做 FP/向量语义译码。
- 不改任何 `C910_RTL_FACTORY/` 文件；不接线进 legacy 流水线（Lane B 的事）。
- 不做物理时序/面积优化。
