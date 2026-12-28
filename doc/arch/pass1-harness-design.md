# Lane A 差分 harness 设计（Pass 1 验证硬门）

> 2026-12-29。为 lane A3 实施准备的架构决策。契约：`doc/arch/pass1-contract.md` §4。

## 1. 已验证的可行性事实

legacy RF pipe decoder 是**纯组合、输入极简**的模块，可独立实例化：
- `ct_idu_rf_pipe0_decd`：input = opcode[31:0] + expt_vld；output = eu_sel/func/imm/sel/src1_imm。
- `ct_idu_rf_pipe2_decd`：input = opcode；output = func/offset/src1_imm。
- pipe1/3/4 同构（端口表见 rf-pipe-decoder-semantics.md）。
因此三方差分（adapter / legacy pipes / golden）可用纯组合 testbench 无时钟驱动。

## 2. 架构决策

**D1 — Verilog 激励生成 + 文本记录，Python 集中比对。**
不选 Verilog 内嵌 golden 引用（C 桥/DPI 对 iverilog 是负担），不选纯 Python
驱动（无法实例化 RTL）。流程：

```
stimulus_gen.py ──→ vectors.hex (opcode,length,ctx,role 编码)
tb_lanea.v ──读取──→ 驱动 adapter + pipe0/1/2/3/4 ──$display──→ rtl_out.jsonl
golden_rv64.py ──读取 vectors.hex──→ golden_out.jsonl
compare_lanea.py ──三方比对──→ 报告（分类计数 + mismatch 明细）
```

**D2 — 比对语义分三层，不混为一谈：**
1. adapter vs golden：**语义正确性**（权威）。除结构字段（group_seq/macro_ref/
   first/last）外逐字段相等。
2. adapter vs legacy pipe：**等价性参考**，经映射表（legacy sel/func → canonical
   function_id 的映射，写在 compare 脚本内，初版只覆盖 ALU/branch/load-store
   主干）。mismatch 分类：(a) 表示法差异白名单、(b) adapter bug、(c) legacy
   bug/lossy。白名单逐条命名并计数。
3. 非法编码：golden 判定为权威；legacy pipe 输出 `{N{1'bx}}` 在 iverilog
   4-state 下可辨识，作 wildcard 处理，不视为 mismatch。

**D3 — 激励集分层：**
- L1 directed：每个指令形式至少 3 个寄存器/立即数变体（rf-pipe-decoder-semantics
  覆盖清单全量）；伪指令流（pseudo-auipc、合成 fence/sync、AMO 五角色）；
  压缩形式高 16 位随机扰动；decode_ctx 变体矩阵（fs/frm/cskyee/vill 关键组合）。
- L2 bit-scramble：每种立即数格式（I/S/B/U/J + 压缩各型）符号位/边界位翻转。
- L3 约束随机：随机 32-bit / 16-bit 模式 ≥100k 条（非法编码为主，考察
  illegal 判定一致性）；种子固定可复现。

**D4 — 工具链：** iverilog 为主比对运行器（x-aware）；verilator lint/elaborate
作为结构检查。compare 是纯 Python stdlib。

**D5 — 通过门：** 零未解释 mismatch；白名单命中率 100% 分类；报告落盘
`core/tb/LANEA-REPORT.md` 含分类计数表与全部白名单条目。

## 3. lane A3 的依赖与边界

- 依赖 lane A1（`core/rtl/ct_idu_uop_rv64.v` + ADAPTER-PORTS.md）与 lane A2
  （`golden_rv64.py`）就位；`role` 编码以 ADAPTER-PORTS.md 定稿为准。
- 写范围 `core/tb/`；不改 adapter/golden/legacy 任何文件——发现 bug 报告给
  orchestrator 由原 lane 修复（repair through same child）。
