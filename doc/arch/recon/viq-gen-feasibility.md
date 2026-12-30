# VIQ 传输生成器可行性研究（Pass 2d / lane G，2026-12-30）

> 范围：只做可行性评估与锚点/能力盘点，不改 `core/generator/vendor_surgery.py`、
> 不改 vendored RTL、不冻结契约。路径约定：
> `IDU = C910_RTL_FACTORY/gen_rtl/idu/rtl/`，生成器 = `core/generator/vendor_surgery.py`。
> 事实源：`doc/arch/recon/viq-transport-recon.md`（下称 **VIQ-recon**，commit 85496d9）、
> `core/rtl/INTEGRATION4-CONTRACT.md`（2c 先例）、`core/rtl/P2C-B1-REPORT.md` /
> `core/rtl/P2C-B2-REPORT.md`、`doc/arch/recon/lsiq-transport-recon.md` §D（下称
> **LSIQ-recon D**）。本文件对 12 条 oracle 裁决中的每条均以**参数化假设**方式覆盖，
> 不押注单一裁决结果；凡裁决相关项均标注 `[ADJ]` 与对应问题号。

---

## 0. 可行性结论（先行摘要）

**结论：条件 GO（无结构性 blocker；工作量中–大；在 oracle 裁决前不能最终冻结
QueueSpec 宽度/字段表与 Q9 处置，但可以先行实现生成器骨架与 Case-A 默认路径）。**

要点：

1. **生成器机制本身足够**：`QueueSpec` + `Site(anchor/action/new_lines)` 的唯一锚点
   模型（`vendor_surgery.py:79-165,371-462`）、`--check`/`--emit` 从 pristine
   baseline 重放 + 逐字节比对 + 结构不变量校验（`:4376-5064`）可承载两个新队列
   文件（viq0/viq1 + entry）与共享 is_dp/rf_dp/top/pipe_entry 的新增注入。
   无需要在生成器里新增“编译器级”能力。
2. **但 VIQ 不能靠现有 spec 直接“加两个 QueueSpec 就完事”**：现有 2a/2b/2c 建造器
   有三种风格，2c 的 `_lsiq_*` **数据在 QueueSpec、代码仍硬编码 LSIQ 专有名字/
   84-bit 字面量**（`:2745,2952,3536,3782` 的 `assert sp.key == "lsiq"`；
   `83:0`/`{84{...}}`/`lsiq`/`uisa_p2c_lsiq` 遍布 `:3601-3691,2795-2850`）。
   VIQ 需要新增一整套 `_viq_*` 站点族（成对参数化 viq0/viq1）与少量 spec/机制扩展
   （视图宽度/灾难位宽分离、`legacy_width_macro`、mapper 非载荷输入、输出前缀、
   配对断言 token）。
3. **最大结构缺口**（按严重度）：
   - (a) **双队列对（viq0/viq1）与跨队网络**在生成器中没有“group/pair”抽象
     （AIQ0/1 只是两个独立 QueueSpec，跨队 lch_rdy 16-bit / `viq0/1_viq_create*_entry`
     广播 / DLB 均无生成器模型）；但若 sibling 视图是 **canonical-only**（2a/2b/2c
     先例），这些跨队侧带留在 legacy 路径即可，生成器只需保持不动 + 在 is_dp 做
     每队列 4→2 create 投影。
   - (b) **151/150 混合 legacy 宽度 + 每队列位图不同**（VIQ0 `VDIV=135`/`VMUL=137`
     vs VIQ1 `VMUL_UNSPLIT=136`/`VMLA_SHORT=135`）要求 `width`/`legacy_width`/字段表
     **按队列分离**，且共享 `ct_idu_is_pipe_entry` 只有一份 sibling——若 sibling
     带 sideband 且宽度不同，需要“双 sibling 或 151 对齐”的裁决级设计。
   - (c) **is_dp 的 VIQ 投影不是单一 `is_instN_read_p2b` 4→2 mux**：若 sibling
     canonical-only → 可从共享 canonical read bus 4→2 mux（2c 同构）；若 sibling
     包含 `lch_rdy`/SRCV/VMLA/OPCODE 等 sideband → 必须从 legacy 271-bit IS word
     按队列逐字段投影，并处理 `IS_VIQ_SRCV12_SWITCH` 交换与 bypass 特化，工作量显著放大。
   - (d) **RF 侧**：`rf_dp` 目前没有 `ctrl_rf_pipe6_inst_vld`/`ctrl_rf_pipe7_inst_vld`
     输入端口（grep 实测只存在 pipe0..4；2c oracle(c) 同构），需新增端口 + top 接线
     （`idu_vfpu_rf_pipe6/7_gateclk_sel` 已由 `rf_ctrl.v:1460` 驱动）；且 pipe6/7
     mapper 需额外 `vsew[1:0]` 非载荷输入（由 `rf_pipe6_data[VIQ0_VSEW-1:VIQ0_VSEW-2]`
     等给出，`rf_dp.v:4763-4764,5169-5170`），现有 `DecodedFieldSpec` 只描述输出字段。
   - (e) **Q9/Q8 双 create 满-1 边角**（VIQ `cnt==7`）：断言生成可行（现有模板即
     `always` 计数 + `$display` + `final` 汇总）；若 oracle 选择修 RTL，生成器可用
     `Site(action="replace")` + `` `ifdef UISA_P2D / `else legacy `` 包住修复行，
     但必须等待契约给出精确修复表达式与 P2D 下允许的行为差异。
4. **裁决依赖度高的项**：Q1（vector 范围）、Q2/Q3/Q4（ext_func 16→32、P2BX 冻结、
   新视图 P2DX 宽度 84/100/151…）、Q5/Q6/Q7（vsew/微调度/lch_rdy/opcode/vm_bit
   归属 sibling 还是 legacy）、Q8（Q9 边角处置）、Q11（`UISA_P2D` ifdef 与默认净表）、
   Q12（断言域）。详见 §11 假设表。**建议默认设计**：沿用 2a/2b/2c 先例，sibling =
   canonical-only 视图（宽度 `W`，若 Q2/Q4 扩 ext_func 则 `W=100` P2DX，否则复用
   `W=84` P2BX），非 canonical 侧带留 legacy（legacy entry 151/150 不动）；该路径下
   生成器改动最小、最易 byte-identical 验证。
5. **努力量粗估**：参照 2c GEN 实测（`bc21941`: +1843 行 `vendor_surgery.py`，82 个
   新站点、6 文件、单队列双口），VIQ 流水线为双队列（各 8 entry、单口）×2 文件对 +
   共享 4 文件 + 新 P2DX 可能新增 pipe_entry/top 站点；Case-A 估计 +1400~2200 行
   生成器代码，Case-B（sideband 进 sibling / 混合宽度）约 +2000~3000 行；详见 §13。

---

## 1. 研究对象与生成器基线现状

### 1.1 QueueSpec / Site / 生成流程

| 构件 | 事实 | 证据 |
|---|---|---|
| `IssuePortSpec` | 2c 引入，一队列多独立 issue 口（LSIQ pipe3/4） | `vendor_surgery.py:79-94` |
| `StagingPipeSpec` | 2c 引入，一队列多 RF staging（pipe3/4） | `:96-105` |
| `CreatePortSpec` | 2c 引入，每 create 口 4→2 sel 映射（`None`=invalid） | `:108-115` |
| `OverrideRule` / `DecodedFieldSpec` | 2c 字段表驱动 decoded 输出 wrap | `:118-132` |
| `QueueSpec` | 字段：key/prefix/entries/width/width_last/files/markers/implemented/queue_index/legacy_width/legacy_range/freeze_issue_over_clr/issue_ports/flush_extra/staging_pipes/create_ports/decoded_fields/bypass_source | `:134-165` |
| `QUEUE_SPECS` | 仅 `biq`（12×57）、`aiq0`（8×84）、`aiq1`（8×84）、`lsiq`（12×84 sibling/163 legacy）；**无 viq0/viq1** | `:175-345`（VIQ-recon D13 同事实） |
| `ALL_GENERATED_FILES` | 10 个文件：dp、pipe_entry、aiq0、aiq0_entry、aiq1、aiq1_entry、lsiq、lsiq_entry、rf_dp、top；**不含 viq 任一文件** | `:351-368` |
| 锚点语义 | `Site` 支持 before/after/replace；锚点按 `rstrip()` 逐行精确匹配**必须恰好 1 次**，否则 `AnchorError` 带 file:line | `:371-421` |
| ifdef 包装 | `wrap_ifdef` / `wrap_p2b` / `wrap_p2c` / `_ifdef_else_block_p2c`；DO-NOT-EDIT marker 受 `markers` 控制 | `:424-462` |
| 生成/校验驱动 | `generate_file`、`_generate_from_sites`；`--check` 从 `vendor-openc910-baseline` 重放并与目标树逐字节比较；`--emit` 写文件或 diff | `:4579-4621,4953-5061` |
| `--queue` 选择 | `all` + `sorted(QUEUE_SPECS)`；分支仅特判 `lsiq`，`all/aiq0/aiq1` 走 `run_check_all`/`run_emit_all`；其余走单队列 generic（`build_sites` 内 `assert sp.key=="biq"` 会拒） | `:5019-5021,5035-5061,4542-4555` |

### 1.2 三代建造器的“参数化真实程度”（重要）

| 族 | 函数 / 行号 | 参数化程度 | 对 VIQ 的含义 |
|---|---|---|---|
| 2a BIQ | `_pipe_entry_sites` `:469`、`_biq_entry_sites` `:546`、`_dp_sites` `:724`、`_iq_sites` `:975`、`_rf_dp_sites` `:1340` | 全部 `assert sp.key == "biq"`；宽度 57/56 字面量散落 | 不可复用，只能作为站点形状参考 |
| 2b AIQ0/1 | `_aiq_iq_sites` `:1587`、`_aiq_entry_sites` `:1930`、`_pipe_entry_p2b_sites` `:2109`、`_dp_p2b_common_sites` `:2176`、`_dp_aiq_sites` `:2292`、`_rf_dp_aiq_sites` `:2432` | 用 `sp.prefix/queue_index` 参数化成对；但仍大量硬编码 `83:0`/`{84{...}}`（`:2346-2388`）与 `UISA_P2B` | 是“一对同构队列”最接近的模板；VIQ0/1 可学其成对参数化 |
| 2c LSIQ | `_lsiq_entry_sites` `:2742`、`_lsiq_iq_sites` `:2949`、`_lsiq_dp_sites` `:3532`、`_lsiq_rf_dp_sites` `:3778`、`_lsiq_top_sites` `:4021` | **QueueSpec 数据 + `assert sp.key=="lsiq"` 的函数**：`lsiq`/`uisa_p2c_lsiq`/`83:0`/`84`/`LSIQ_WIDTH` 大量硬编码（如 `:3601-3691,3864`） | 不能直接把 `sp=viq0` 传进去；其**能力形状**（create_sel、issue 断言、字段表 wrap、top conns）可照抄后参数化 |

### 1.3 当前基线实测（只读）

```
$ python3 core/generator/vendor_surgery.py --check --queue lsiq
OK ct_idu_is_dp.v: 30 sites, byte-identical
OK ct_idu_is_pipe_entry.v: 10 sites, byte-identical
OK ct_idu_is_lsiq.v: 30 sites, byte-identical
OK ct_idu_is_lsiq_entry.v: 6 sites, byte-identical
OK ct_idu_rf_dp.v: 66 sites, byte-identical
OK ct_idu_top.v: 21 sites, byte-identical       # rc=0
$ python3 core/generator/vendor_surgery.py --check --queue all
...（10 文件含 aiq0/1、lsiq 及共享文件全部 byte-identical）  # rc=0
```

注：`P2C-B1-REPORT.md:73-91` 所述“默认 `--check` exit 1”是提交 `bc21941` 当时状态；
`4bf1735` 已将 `build_all_sites()` 改为 `build_lsiq_final_sites()`（`:4715-4717`），
当前 `--check --queue all` 已通过。**2d 修改生成器时必须保持 `--queue lsiq` 仍为 0 漂移**。

---

## 2. 问题 1：参数化覆盖缺口分析（a–g）

### (a) 双队列对 + 跨队列网络（lch_rdy 16-bit、DLB、cross create broadcast）

**现有机制**：AIQ0/AIQ1 是两个独立 `QueueSpec`，但共享文件的站点由 `build_legacy_sites`
手工串联（`:4380-4396`），**没有“队列对/group”对象**；每个 builder 只处理单个队列前缀，
无跨队信号声明/连接生成。

**VIQ 缺口与可参数化点**：

- 结构是 **viq0/viq1 两独立队列各 8 entry**（`viq0.v:525,610-617,629-691`；
  `viq1.v:519,625-690`），不是 2c 的“单队列双口”（VIQ-recon §A/§E15）；
  `pages` 双队各有自己的 create0/1、issue 8:1 mux、RF staging pipe6/7。
- **跨队网络**：`viq0/1_viq_create0/1_entry[7:0]`（`viq0.v:696-697`）广播给 entry 内
  `ct_idu_is_aiq_lch_rdy_1` 与 `is_dp` lch_rdy 计算（`ISU/ct_idu_is_viq0_entry.v:1077-1113`；
  `is_dp.v:3995-4105`）；payload 内 `LCH_RDY_VIQ0/VIQ1` 共 16-bit（VIQ0 `[134:119]`，
  VIQ1 `[134:119]`，VIQ-recon A4）；`DLB`（`ir_ctrl.v:1377-1408,2157-2192`）在
  `ir_ctrl` 内改写 `ctrl_dp_is_dis_viq*_create*_sel` 与 dispatch 优先级
  `viq0_c0 > viq1_c0 > viq0_c1 > viq1_c1`（`ir_ctrl.v:2157-2186`）。
- **生成器应做与不应做**：
  - DLB/跨队 create 优先级/广播信号是 legacy 组合网，**生成器只按同网络复制，不重算**
    （VIQ-recon J Q9 建议）；`is_dp` 的 4→2 selector 输入 `ctrl_dp_is_dis_viq0/1_create*_sel`
    已由上游（含 DLB）解析。
  - **若 sibling = canonical-only（Case A，推荐默认）**：跨队 lch_rdy 16-bit、broadcast、
    DLB 都不进 sibling，生成器只需**不触碰**其 legacy 逻辑；新增 sibling 端口在 viq0/viq1
    各自模块内。无需“pair spec”生成跨队投影；只要 `build_viq_final_sites` 能同时输出
    viq0/viq1 文件与共享 is_dp/rf_dp/top（现有手工 union 模式可做）。
  - **若 sibling 包含 sideband（Case B，裁决依赖 Q6/Q7）**：必须在 is_dp（4→2 sel 后）
    与 entry create/issue 路径上复制 16-bit lch_rdy 及 `IS_VIQ_SRCV12_SWITCH` 交换
    （`is_dp.v:6538-6608,6635-6675,6863-6959`），并生成跨队一致性断言；此时需要一个
    pair-aware 投影描述（每队列字段表 + 跨队字段源），属于**重大扩展**。
- **结论**：现有机制**部分覆盖**（成对文件生成有先例：AIQ；pair 级对象缺失）；
  Case A 只需新 builder；Case B 需新增 pair/跨队投影抽象。

### (b) 混合 payload 宽度 151 vs 150

**现有机制**：`QueueSpec` 有 `width/width_last`（**实际语义是 sibling payload 宽度**：
AIQ=84、LSIQ=84）与 `legacy_width/legacy_range`（AIQ 227/214、LSIQ 163）；两者分离
（`:138-149`）。因此**两个独立 QueueSpec 可以各自带 151/150 或 sibling W**。

**VIQ 缺口**：

- VIQ0=151（`viq0_entry.v:163,176,392`；`viq0.v:468`）、VIQ1=150（`viq1_entry.v:161,174,388`；
  `viq1.v:462`）；字段位图不只是差 1 bit：`VMUL=137/VMLA_SHORT=136/VDIV=135`（VIQ0）
  vs `VMUL_UNSPLIT=136/VMLA_SHORT=135`（VIQ1），`LCH_RDY_VIQ1=134` 相同
  （VIQ-recon A4:144-180；`is_dp.v:1817-1913`）。故必须**按队列参数化字段切片/表**，
  不能只共享一个 `width`。
- 现有 2c 生成代码多处硬编码 `83:0`/`84`/`LSIQ_WIDTH`：`:2346-2388`（2b）、
  `:3601-3691`（2c dp）、`:2795-2850`（entry）、`:3864`（staging anchor 写死
  `LSIQ_WIDTH`）。VIQ 新 builder 必须统一用 `w/wl` + `legacy_width_macro`（VIQ0_WIDTH/
  VIQ1_WIDTH），或显式校验视图中不出现硬编码位宽。
- 若 sibling 是 canonical-only（Case A）：sibling 宽度是独立 W（84 或 100），viq0/viq1
  可**共享相同 W**，但 legacy `legacy_width` 仍需 151/150 供 anchor/宏和 legacy 切片；
  `ct_idu_is_pipe_entry` 只需加**一份** W-bit sibling（若 W=84 则直接复用 p2b；若 W=100
  新增 `x_create_p2d/x_read_p2d`）。
- 若 sibling 包含 sideband 且保留 151/150（Case B）：共享 `pipe_entry` 的单一 sibling
  无法同时是 151 和 150——需要 (i) 两个 sibling（`viq0`/`viq1` 各一位宽）或 (ii) 统一
  151 并让 VIQ1 高位对齐/零垫（VIQ-recon A4 末尾已警告）；这是**结构性不匹配**，
  必须在契约中显式裁决，生成器不能默默按单一 W 生成。
- **结论**：`QueueSpec` 数值字段**够用**（双 spec），但现有代码字面量/字段表共享方式
  **不够**；需字段表 per-queue + 清理硬编码 + 若 Case B 加双 sibling/对齐策略。

### (c) 双 create（create0/1）+ 内部 one-hot OR 广播

**现有机制**：2c `lsiq.create_sels` 为每 entry 生成
`if(!entry_create_sel[i]) create0 else create1` 的 sibling 选择（`:3069-3091`），
entry 内按 `x_create_dp_en` 捕获（`:2820-2838`），`site=create` 断言 `x_create_dp_en ->
payload == sel?create1:create0`（`:3157-3167,3301-3330`）。`dp` 侧 4→2 sel 用
`CreatePortSpec.sel_map` 模板（`:3598-3619`）。

**VIQ 事实**：双 create + 内部优先级分配（viq0 create0 0→7、create1 7→0，
`viq0.v:629-691`；create 使能合并 `viq0.v:702-704`；`create_sel` 分段极性
`[7:4]=create1_dp_en & create1_in[7:4]`, `[3:0]=~(create0_dp_en & create0_in[3:0])`，
`viq0.v:764-766`；每 entry 数据 mux `viq0.v:770-980`）。is_dp 的 viq0/viq1 create0/1
4→2 **全部 4 个 sel 值都合法映射 inst0..3**（`is_dp.v:6424-6470,6478-6525`；
viq1 `:6699-6820` 区），与 LSIQ create1 sel0 invalid 不同。

**评估**：
- create 模板**结构覆盖**（`if(!sel)` mux + `CreatePortSpec` 全映射：只需
  `sel_map=((0,0),(1,1),(2,2),(3,3))` for both create0/create1，可表达 VIQ 偏差）；
- 需要新增 8-entry 版本的 anchor（VIQ 的 `//----------------entry0 flop create signals`
  `viq0.v:769`，不是 LSIQ 的 section 头 `:3062-3083`）；
- **one-hot OR 广播**（`entry_create_en = create0_en&in0 | create1_en&in1`）
  与 cross-queue create-entry 输出是 legacy 逻辑，生成器不需要重算；只需保留并
  在 sibling 断言中引用；
- **Q9/Q8 边角**：`create0_in`/`create1_in` 独立找空位（`viq0.v:629-691`），
  `entry_create_en` 可在 1 空位时把两 bit OR 到同 entry（`viq0.v:702-704`），而
  `entry_cnt_create = create0_en+create1_en` 加 2（`viq0.v:502-508`）→ cnt 到 9；
  full 仅 `cnt==8`（`viq0.v:525`），`full_updt/1_left_updt` 缺 `cnt==7 && create_2`
  项（`viq0.v:545-573`；`viq1.v:539-570`）。生成器的每 entry create 选择/断言
  必须处理“同一 entry 两组 create_sel 极性”这一情况（见 §7 与 §13 工作项 G3）。

### (d) bypass / create_sel 极性差异

- **create_sel 极性**：VIQ 与 BIQ/LSIQ 同形（高半 create1、低半默认 create0，
  `viq0.v:764-766`；VIQ-recon A2 明言 “与 BIQ/LSIQ 完全同形”）。生成器模板
  `if(!entry_create_sel[i])` 可直接复用（`:3071-3079` 参数化到 viq 前缀/8 entry）。
- **is_dp sel 合法性**：VIQ create0/1 都无 sel0 invalid（`is_dp.v:6442-6470,6478-6525`；
  recon A2），`CreatePortSpec.sel_map` 已能表达（与 LSIQ 的 `create1.sel0=None`
  `:295-300` 对照）；生成器断言 `exp1` 构造需泛化掉 `None` 分支硬编码（`:3640-3649`）。
- **bypass**：VIQ create0-only（`viq0.v:584-607,619-626,699-718`）；`dp_viq0/1_bypass_data`
  由**未门控** `is_viq0_create0_data` 派生并**字段特化**：`SRCVM/SRCV2 LSU_MATCH=0`、
  `SRCV*_RDY=0`、`SRCV2_DATA 高位=0`、SRCV1/2 按 `IS_VIQ_SRCV12_SWITCH` 交换
  （`is_dp.v:6635-6675`；viq1 `:6907-6964`；create 输出门控在 `:6535,6585` 等）。
  - Case A（sibling=canonical-only）：canonical 译码面不经过 srcv/lch_rdy 特化字段，
    `dp_viqX_bypass_p2d` 可等于 **ungated create0 sibling**（与 LSIQ oracle(b) 同构），
    生成器可直接复用 `bypass_source` 规则与 `site=bypass_src` 断言模板；
  - Case B（sibling 含 srcv/opcode/rdy 等）：bypass sibling 必须来自特化后的
    `dp_viqX_bypass_data`（不是 create0 sibling），需要新增 `bypass_source` 字段之外的
    “特殊投影”规则/断言（等于 legacy bypass 投影，而非等于 create0）→ **需扩展**。
- **结论**：极性本身**已覆盖**；旁路规则取决于 Q5/Q6/Q7 的 sibling 内容，见假设表 A5。

### (e) RF staging 差异：pipe6/7 vs 2c pipe3/4

**可复用**：`StagingPipeSpec`（key/pipe_idx/clk/data_enable/read_src/payload_reg/
inst_vld_strobe，`:96-105`）可表达 pipe6/7 两个独立 staging；`_lsiq_rf_dp_sites`
`:3846-3880` 的 per-pipe staging 循环与 `:3882-3996` 的 mapper/mux/det 循环可直接
参数化改造。

**缺口**：

1. **staging anchor 写死 LSIQ 宏**：`:3864` 用
   `rf_pipe{idx}_data[LSIQ_WIDTH-1:0] <= ...`；VIQ 分别是 `VIQ0_WIDTH`/`VIQ1_WIDTH`
   （`rf_dp.v:4549,4956`），`StagingPipeSpec` 缺 `legacy_width_macro` 字段。
2. **输入/strobe 端口不存在需新增**：`rf_dp` 只有 `ctrl_rf_pipe0..4_inst_vld`
   输入（grep 实测 `rf_dp.v:509-619` 区），**没有 `ctrl_rf_pipe6_inst_vld`/
   `ctrl_rf_pipe7_inst_vld` 端口**。VIQ detector strobe 需接 `ctrl_rf_pipe6/7_inst_vld`
   （`rf_ctrl.v:987,1016`；`rf_ctrl.v:1350-1351` pop），top 已有驱动网
   `idu_vfpu_rf_pipe6/7_gateclk_sel`（`rf_ctrl.v:1460`；`top.v:5903`）。这是 2c
   oracle(c) 同构缺口：需在 rf_dp port list/inputs 站点追加两个 input，并在 top
   rf_dp 实例接线中新增两个 conn——现有 `_lsiq_rf_dp_sites` 把 `inst_vld_strobe`
   当“rf_dp 新端口”处理（`:3792-3794,3804-3815`），参数化即可，但 top 侧也必须生成。
3. **输出面/字段表**：pipe6/7 decoder 输出 7 路：`eu_sel[11:0]/func[19:0]/imm0[2:0]/
   vimm[4:0]/ready_stage[2:0]/inst_type[5:0]/oper_size[2:0]`
   （`pipe6_decd.v:32-39`；`rf_dp.v:4844-4859,5250-5265`），无单一收口 assign，
   需逐字段 `ifdef UISA_P2D/else` wrap；`_LSIQ_RF_OUTPUT_LINES`（`:3737-3771`）
   硬编码 `idu_lsu_rf_pipe{3,4}`，需改为 per-queue `output_prefix` + 字段行模板；
   `DecodedFieldSpec` 本身可描述 7 个字段（width 也支持）。
4. **mapper 额外输入**：2c 只在 idx==4 硬编码接了 3 路 cp0（`:3899-3907`）；
   VIQ 两 pipe mapper 都需 `vsew[1:0]`（取自 payload 切片 `rf_dp.v:4764,5170`，Q5）
   作为非载荷输入，现有 spec 无“额外 mapper 输入”抽象，需新增（可在 spec 加
   `extra_mapper_inputs` 列表，按 pipe 索引）。
5. **bypass 到 staging**：RF staging 从 `viq0/1_dp_issue_read_p2d` 捕获（sibling），
   数据使能分别 `viq0_xx_issue_en`/`viq1_xx_issue_en`，时钟 `rf_pipe6_clk`/
   `rf_pipe7_clk`（`rf_dp.v:4478-4549,4886-4963`）；与 LSIQ `lsiq_xx_pipe3/4_issue_en`
   结构同形，staging spec 可参数化。`rf_pipe6_data` / `rf_pipe7_data` 是 legacy 151/150
   寄存器，sibling `rf_pipe6_p2d`/`rf_pipe7_p2d` 用 sibling 宽度 W。
6. **strobe 语义**：`ctrl_rf_pipe6_inst_vld` 由 `rf_ctrl` 在 `viq0_xx_issue_en` 后一拍
   置位（`rf_ctrl.v:974-1016`），含 launch-fail 尝试，flush 清；detector/mapper
   应沿用；`rf_pipe6/lch_fail` 经 `dp_ctrl_rf_pipe6_src_no_rdy` 等已在 legacy，
   sibling 不影响。

### (f) MTVR stall 输入

- `ctrl_viq0_stall = ctrl_rf_pipe0_mtvr_vld`、`ctrl_viq1_stall = ctrl_rf_pipe1_mtvr_vld`
  （`rf_ctrl.v:1173-1176`；VIQ-recon E16-5），是 `viq0/1` 模块 legacy 输入（`viq0.v:89`
  附近端口列表 `ctrl_viq0_stall`；entry `viq0_entry.v` 经 x_rdy/bypass 使用，
  `viq0.v:584-591`）。
- **生成器影响**：stall 不是 payload 字段，也不是 sibling 捕获使能；sibling 捕获仍用
  legacy `x_create_dp_en`/`viqX_xx_issue_en`（已含 stall 门控/因果），故**无需新增
  参数**。仅当 oracle Q12 要求把 MTVR stall 交错纳入断言/覆盖计数时，生成器在
  viq0/1 或 rf_dp 站点里输出观测计数器（引用 `ctrl_viqX_stall`、`ctrl_rf_pipe0/1_mtvr_vld`）
  即可——断言生成机制支持任意布尔表达式，属小工作量 [ADJ: Q12]。

### (g) vdiv_busy

- `vfpu_idu_vdiv_busy` 是 `viq0` legacy 输入（`viq0.v` 端口），VDIV 位仅 VIQ0
  （`[135]`；VIQ1 无该位，改为 `VMUL_UNSPLIT=136`，VIQ-recon A4）；`x_rdy` 与 bypass
  都查 `!(VDIV && vfpu_idu_vdiv_busy)`（`viq0_entry.v:1480-1487`；`viq0.v:584-591`）；
  `is_dp.v` 输出 `dp_viq0_create_vdiv`（`is_dp.v:...`，recon B8）。
- **生成器影响**：
  - transport 上 vdiv_busy 不进入 sibling 捕获使能（legacy enable 已门控）；
  - 若 sibling 包含调度标志（Q6），VIQ0 投影需读 `IS_VDIV` 而不是 `IS_VMUL_UNSPLIT`，
    VIQ1 则不投影 VDIV——按队列字段表不等价处理（`viq0_entry.v:392-405` vs
    `viq1_entry.v:388-401`），正是 §4 宽度/字段表 per-queue 要求的来源；
  - 若 Q12 要求覆盖，生成器可加断言/计数（对照 `dp_viq0_create_vdiv && vfpu_idu_vdiv_busy`
    与 bypass/rdy 门控），技术可行，[ADJ: Q6/Q12]。

### 覆盖缺口汇总

| VIQ 特性 | 2c 机制覆盖度 | 需扩展项 | 证据 |
|---|---|---|---|
| 双队列对/跨队 nets | 部分（AIQ 成对文件，无 pair 对象） | pair 输出 +（Case B）跨队投影；DLB 只复制不改写 | `vendor_surgery.py:4380-4396`；`viq0.v:696-697,629-691`；`ir_ctrl.v:1377-1408` |
| 151/150 混合宽度/字段位图 | 部分（有 width/legacy_width，但代码硬编码 84/83:0、LSIQ_WIDTH） | `legacy_width_macro`、per-queue 字段表、清理硬编码；Case B 双 sibling/对齐 | `vendor_surgery.py:138-149,3601-3691,3864`；`is_dp.v:1817-1913` |
| 双 create + 内部优先级 + 极性分段 | 形状覆盖 | 8-entry 版本 + VIQ anchor；`CreatePortSpec` 全映射 | `viq0.v:629-691,702-738,764-766`；`is_dp.v:6424-6525` |
| bypass 极性/特化 | 部分（LSIQ 规则 ≠ VIQ srcv12 特化） | Case A：ungated create0 规则；Case B：特化投影规则 | `is_dp.v:6535,6635-6675,6807-6959` |
| RF staging pipe6/7 | 形状覆盖（双 staging） | `legacy_width_macro`、rf_dp 新 inst_vld 端口、输出前缀/7 字段表、mapper vsew 输入 | `rf_dp.v:500-501,1169,1190,4549,4763-4764,4956,5169-5225`；`rf_ctrl.v:987,1016,1460` |
| MTVR stall | 不需要（legacy 输入） | 仅 Q12 断言/计数可选 | `rf_ctrl.v:1173-1176` |
| vdiv_busy | 不需要（legacy 输入/门控） | 仅 Q6 字段表不对称 / Q12 断言可选 | `viq0.v:584-591`；`viq0_entry.v:1480-1487` |

---

## 3. 问题 2：锚点盘点（详细草稿表见 §12）

### 3.1 已有 VIQ 锚点意味着什么

VIQ-recon D13 指出生成器已有三处锚点落在 VIQ 端口行：

- `_dp_sites` 的 `dp.port_list`：`["  viq0_viq_create0_entry,", "  viq0_viq_create1_entry,",
  "  viq1_viq_create0_entry,"]`（`vendor_surgery.py:744-752`）；
- `_rf_dp_sites` 的 `rf_dp.port_list`：`["  viq1_xx_gateclk_issue_en,",
  "  viq1_xx_issue_en", ");"]`（`:1350-1358`）；
- 2c 的 `lsiq.dp.port_list` 用 `["  viq1_viq_create0_entry,"]`（`:3547-3553`）、
  `lsiq.rf_dp.port_list` 用 `["  viq1_xx_issue_en", ");"]`（`:3797-3801`）。

**含义**：这些只是 2a/2b/2c 选取的**稳定尾锚点**（在原始 vendor 文件中唯一且靠近
端口列表末尾），**不代表生成器已建模 VIQ**；它们的存在有两个实际后果：

1. 2d 新站点必须**复用同一单行锚点或避开其行**；由于 `Site` 对同一锚点按表顺序
   依次 apply 且每次保留锚点行，新 P2D 站点追加在现有站点之后即可叠放在既有块旁
   （before 是 FIFO、after 是 LIFO：见 §6 排序）。
2. **不得使用会被既有插入打断的多行锚点**。例如 is_dp 的 3 行 `viq0_viq_create0_entry,/
   viq0_viq_create1_entry,/viq1_viq_create0_entry,` 在 P2A 已把 `` `ifdef UISA_P2 ``
   块插在中间后不再连续；2c 才改用单行 `viq1_viq_create0_entry,`（`:3547`）仍然唯一。
   `rf_dp` 的 `viq1_xx_issue_en`+`);` 被 P2A/P2B/P2C 反复 replace 后仍保持相邻
   （每次替换都原样带回这两行），P2D 可以继续使用该双行锚点（当前实测在
   `rf_dp.v:500-501`）。

### 3.2 缺锚点 / 特殊性

- **VIQ 四文件目前无任何 `UISA_*` 块**（grep 为空）：`ct_idu_is_viq0.v`、
  `ct_idu_is_viq1.v`、`ct_idu_is_viq0_entry.v`、`ct_idu_is_viq1_entry.v` 全部需要
  新建站点。
- **entry port_list 锚点不能用 AIQ 模板**：AIQ 模板 `["  x_rdy,", "  x_read_data,",
  "  x_vld,", "  x_vld_with_frz", ");"]`（`:556`）；VIQ entry 在 `x_read_data` 与
  `x_vld` 之间有 `x_vfpu0_vreg_fwd_vld,/x_vfpu1_vreg_fwd_vld,`（`viq0_entry.v:90-96`；
  `viq1_entry.v:89-95`）。需专用锚点如 `["  x_rdy,", "  x_read_data,"]`（replace 后
  追加 sibling 端口，注意逗号），与 LSIQ 先例（`:2755-2764`）同法。
- **RF 侧缺端口**：`rf_dp` 无 `ctrl_rf_pipe6/7_inst_vld`（见 §2(e)），新站点既需
  port list 插入也需 input decl 插入与 top 接线；不能假定已有。
- **Q9 断言/修复锚点**：若走“记录/断言”无需改 legacy 行，只需在 viq0/1 站点内引用
  `viq0_entry_cnt[3:0]`/`ctrl_viq0_create0_en/1_en`/`viq0_entry_create*_in`（`viq0.v:502-573,
  629-691`）；若走 RTL 修复（Q8-c），需锚定 `viq0_ctrl_full_updt`（`:545-553`）与
  `viq0_ctrl_1_left_updt`（`:555-573`）的整段表达式行（viq1 `:539-570`），用
  `` `ifdef UISA_P2D / `else legacy `` 包装。

---

## 4. 问题 3：宽度参数化与流向稳健性

1. **当前宽度流**：`QueueSpec.width/width_last` 是 sibling 宽度；`legacy_width/
   legacy_range` 只用于 legacy 端口声明 anchor 与部分注释（AIQ `:203-204,223-224`；
   LSIQ `:246-247`）。声明用 `_rng(wl)`（`:1561-1564`），但生成正文大量写死位宽：
   - AIQ dp `83:0`/`{84{...}}`（`:2346-2388`）；
   - LSIQ dp 同样写死 83:0/84（`:3601-3691`），`_lsiq_entry_sites` 用 `wl/w` 较规范
     （`:2820-2850`），但 staging anchor 写死 `LSIQ_WIDTH`（`:3864`），输出字段
     wrap 表写死 `idu_lsu_rf_...`（`:3737-3771`），断言/校验里也写死 `p2c[83:0]`
     （`:4756,4785,4798-4855`）。
   - 2c builder 还写死 `lsiq`/`uisa_p2c_lsiq` 名字（`:2720,2961-2967,3018-3053,
     3127-3129`），无法直接用 `sp.prefix` 改掉。
2. **对 151/150 + P2DX ~100 的评估**：
   - `QueueSpec` 需要明确拆成三组：`view_width`（canonical sibling 宽度 W）、
     `view_width_macro`/guard、`legacy_width`/`legacy_width_macro`（151/150，用于
     锚点与 legacy 切片）。当前 `width` 可重命名/补字段，向后兼容 2a/2b/2c（只需
     default 值）。
   - P2DX 宽度候选 100 = 5+8+32+4+4+32+2+1+12（VIQ-recon F1:490-492；`uisa_spec.py:
     247-263,309-319` 当前 LUOP162/P2BX84）。若 Q2/Q4 选择不改 P2BX 84 而新开 P2DX，
     则 W=100；若复用 P2BX，W=84；若沿用“整条 legacy payload 作 sibling”，W=151/150
     per queue。生成器必须把 W 作为参数，不能出现“84”常量。
   - **共享 `pipe_entry` 只有一份 sibling**：若 W 是单一 canonical 视图（84/100），
     两个队列共享 W，无冲突（复用 p2b 或新增一份 p2d sibling）；若是 151/150 双宽度，
     必须两个 sibling 或 151 对齐，`_pipe_entry_p2b_sites`（`:2109-2175`）目前只有
     单宽度单 sibling 结构，**需扩展**。
   - `is_dp` IR→IS shift mux 与 4→2 mux：现有 `_dp_p2b_common_sites`（`:2176-2291`）
     写死 84 与 4 slots；若新 W=100 需新增 P2D shift mux + p2d port/decls + p2d
     read bus；若复用 84 则无新增，仅 VIQ 4→2 投影。
   - `top` 投影：`TOP_P2_PROJ_BLOCK` 用字段宏拼 concat（`:4514-4540`），可参数化；
     但 `TOP_SHADOW_BLOCK` 硬编码 `wire [161:0] uisa_shadow_luop0..3`（`:4411-4414`）
     与 `wire [46:0] macro`；若 Q2 把 LUOP `ext_func` 16→32（162→178），这几行及
     `ct_idu_uop_pack/mon/tb` 宽度都要同步（VIQ-recon R3），生成器至少需更新
     `TOP_SHADOW_BLOCK` 的硬编码宽度（或改用 `\`UISA_LUOP_WIDTH` 宏）。
3. **稳健性建议**：
   - 新 builder 全部通过 `sp` 的 `view_width/view_width_last/legacy_width_macro/
     out_prefix` 取值；禁止手写字面量；
   - 在 `validate_viq_generated` 中加入“禁止 `83:0`/`84`/`150:0` 出现在 sibling
     声明/赋值（除非来自 legacy anchor）”正则审计；
   - 对 W 与 `legacy_width` 的一致性在 `QueueSpec.__post_init__`/builder assert
     中检查；为 P2DX 增加 `uisa_defs.v` 宽度宏（B 侧/2d-A 产出）并让 top 引用
     `` `UISA_P2DX_WIDTH``。

---

## 5. 问题 4：`--check` 逐字节验证策略

### 5.1 当前 check 做了什么

- `--check --queue lsiq`：`generate_lsiq_all()` 从 `vendor-openc910-baseline` 读 6 文件
  baseline，套 `build_lsiq_final_sites()`（legacy P2A/P2B + P2C），先跑
  `validate_lsiq_generated()` 结构不变量（`:4733-4883`），再与 `--target-dir` 逐字节
  比对；若无 target 文件则打印结构验证 OK；有 `UISA_P2C` 字样时漂移返回 1（`:4913-4950`）。
- `validate_lsiq_generated` 的内容：site marker/one-hot arms/FINAL 行/禁止错误 selector、
  双 issue mux、bypass_mutex/create/replay/stable 断言、`x_create_p2c` 端口连接、
  dp create1 sel0 必须是 default x、create0 全 0..3 臂、字段表 wrap、staging anchor、
  P2C_SWITCH 存在、top 连接等（`:4733-4883`）。
- `--check --queue all`：`build_all_sites()` 当前返回 `build_lsiq_final_sites()`，
  遍历 `ALL_GENERATED_FILES`（10 文件）逐字节比对；不跑 `validate_lsiq_generated`
  （`:4624-4657,4715-4717`）。
- 另有一层**B1/report 侧**的 `verilator -E` token 净表一致硬门（P2C-B1-REPORT §1.3），
  不属于生成器自身 `--check`，但 2d GEN 必须保证新增块全部在 `ifdef UISA_P2D` 内、
  legacy `else` 行不被删改（若 Q8-c 修 RTL，legacy 分支保留原行）。

### 5.2 VIQ `--check` 需要什么

1. **站点表**：`build_viq_final_sites(markers)` = legacy(P2A/P2B) + P2C + P2D；
   VIQ 文件集合 10 个：
   `ct_idu_is_dp.v`、`ct_idu_is_pipe_entry.v`（视 W 决定是否新增站点，仍纳入）、
   `ct_idu_is_viq0.v`、`ct_idu_is_viq0_entry.v`、`ct_idu_is_viq1.v`、
   `ct_idu_is_viq1_entry.v`、`ct_idu_rf_dp.v`、`ct_idu_top.v`（+ 若 `all` 检查则含
   aiq0/1 与 lsiq 两文件，保持它们不被 P2D 触碰）。
2. **调度**：main 增 `--queue viq0/viq1/viq`（可统一按 `viq` pair 处理）分支到
   `run_check_viq`/`run_emit_viq`；`QUEUE_SPECS` 增 viq0/viq1 后 choices 自动包含，
   但**必须显式分支**（否则会落入 generic `build_sites` 的 `assert key=="biq"`，
   `:4542-4555`）。
3. **结构验证器 `validate_viq_generated`**（建议项）：
   - 每队 8 臂 `8'h01/02/.../80` 的 issue mux（且只一个 mux/队，不接受 LSIQ 式双口）；
   - create0/1 4→2 两个 sel 都含 0..3 全部臂（**反向**于 LSIQ validator 的 create1
     sel0 invalid 断言，`:4805-4827`）；
   - 每 entry `create_p2d` 选择与 legacy `viqX_entry_create_sel[i]` 同条件；
   - bypass 源规则按裁决：Case A `dp_viqX_bypass_p2d == is_viqX_create0_p2d`（ungated）；
     Case B 断言等于 legacy bypass 投影；
   - 7 decoded 字段 × pipe6/7 wrap、`idu_vfpu_rf_pipeN_*` 前缀、vsew 输入连接；
   - rf_dp 新增 `ctrl_rf_pipe6/7_inst_vld` 端口、top 对应 conn；
   - Q8/Q9 断言站点的存在性/模式（按裁决）；
   - 所有生成块都带 DO-NOT-EDIT marker 且有 `UISA_P2D`/`UISA_P2D_SWITCH` guard；
   - 强制 `markers=True`，`--markers off` 不用于 VIQ（2a BIQ 的历史例外除外）。
4. **回归与切换**：
   - `--check --queue lsiq` 必须保持 rc=0（P2C 站点表不被改动、P2D sites 不混入
     lsiq-only 表）；
   - `--check --queue all` 在 P2D 尚未 apply 的树上若 `build_all_sites` 切到 P2D
     最终表会漂移（重演 2c 的过渡问题，见 P2C-B1 §1.2）。建议 `run_check_all`
     探测目标文件是否含 `UISA_P2D`，无则用 P2C-final 表、有则用 P2D-final 表
     （参考 `run_check_lsiq` 对 `UISA_P2C` 的探测，`:4937-4949`）；或者明确
     `--queue all` 语义为“最新最终态”，在 B1 apply 后恢复 0 漂移；
   - 独立复算：`--emit --queue viq --out /tmp/...` 再 `--check --queue viq
     --target-dir` 与 vendored 树 `cmp`（P2C-B1 §1.2 同法）。
5. **锚点唯一性预检**：apply 阶段 `_find_anchor` 已在每个 site 强制恰好 1 次
   （`:404-421`）；新增站点后必须对**完整最终表**（含 P2A/B/C 在前的插入效果）
   跑一次，防止 P2A 多行锚点被拆的同类错误。

---

## 6. 问题 5：组合构建矩阵影响（`UISA_P2A/P2B/P2C(+SWITCH)` → `+UISA_P2D`）

### 6.1 现矩阵事实

- `ci/p2a/run_p2a.sh:11-15` 注释、`:155-176`、`:243`、`:866-875`：
  `default p2parallel p2switch p2bparallel p2bswitch p2cparallel p2cswitch`；
  `p2cparallel = SHADOW + P2 + P2B + P2C`；`p2cswitch` 再加
  `P2_SWITCH + P2B_SWITCH + P2C_SWITCH`；另有不进默认矩阵的
  `p2conlyparallel = SHADOW + P2C`、`p2conlyswitch`。
- `2c B1` 已为 `p2c` 添加解析器/门：`build_need_p2c`（`:174-176`）、
  `parse_p2c_det`/`p2c_pair_check`（`:466-538`）、构建分支（`:866-875`）与报告
  中的 13/站点硬门。2d B1/B3 需做 `p2d` 对应物（非 GEN lane 本体，但 GEN 的 ifdef
  命名/站点输出必须与之对齐）。

### 6.2 共享文件的 ifdef 交互与排序

- **新增 guard**：`wrap_p2d` = `wrap_ifdef(..., guard="UISA_P2D")`；switch 用
  `UISA_P2D_SWITCH`（参考 `wrap_p2c` `:444-446`，Lsiq switch `:3919`）。
  **不要复用 `UISA_P2C` guard**，否则 P2C 单独构建也会编到 VIQ 代码。
- **共享文件**：`ct_idu_is_dp.v`、`ct_idu_is_pipe_entry.v`、`ct_idu_rf_dp.v`、
  `ct_idu_top.v`（+ 若 W=100 新 sibling 的投影/端口）。
  P2D 站点追加在 `build_viq_final_sites` 的 site 表**末尾**，锚点使用仍唯一、
  且既有站点保留的原始单行/双行锚点。按 `apply_site` 语义：
  - `action="before"` 的站点（如 dp port_list 在 `viq1_viq_create0_entry,` 前、
    rf_dp port_list 在 `viq1_xx_issue_en/);` 前插入）后插入者在同一锚点前**更靠近
    锚点**（先插 P2A/P2B/P2C，再插 P2D → 最终顺序 P2A块、P2B块、P2C块、P2D块、
    锚点行）；
  - `action="after"` 的站点（如 top `is_dp_conns` 在 4 行 conn 后插入）后插入者
    **更靠近锚点**（LIFO：P2D 在 P2C 前）；只要端口/线网名不冲突、不依赖插入顺序
    的声明次序（Verilog 不要求），语义安全；
  - `action="replace"` 的站点（rf_dp port_list）每次保留锚点行，P2D 追加在末尾后
    其块位于 P2C 块之后，`viq1_xx_issue_en/);` 仍唯一。
- **include 重复**：`top` 的 `// &ModuleBeg; @24` 已有 P2/P2B/P2C 三个无条件
  `` `include "uisa_defs.v" `` 块（`:4143-4154,4256-4264,4027-4034`）；P2D 沿用
  同模式再加一个（需确认 `uisa_defs.v` 有 include guard/多次包含安全——2c 已三份
  共存并通过 p2cparallel 构建，说明可接受；若 `uisa_defs.v` 无 guard，应改用
  `` `ifndef UISA_DEFS_V `` 或只在最外层 include，列为小风险）。
- **默认/既有配置 token 一致**：所有 P2D 新代码须在 `UISA_P2D` 内；若 Q8-c 修改
  legacy 计数器表达式，必须 `` `ifdef UISA_P2D ... `else <原行> `endif ``，保证
  cfg ∈ {none, SHADOW, +P2, +P2B, +P2C} 预处理网表 token 不变（2c-B1 §1.3 先例）。
- **P2C 宏名交叉引用**：P2D 代码不得依赖 P2C 才定义的信号（如 `dp_lsiq_*`），
  也不得让 P2C 代码依赖 P2D；保持两代独立。若 P2D 复用 P2B 的 `is_instN_read_p2b`
  （W=84 Case），则 P2D 构建必须包含 `UISA_P2B`（`p2dparallel` 含 P2B/P2C 即可）；
  **不要照抄 `p2conly` 的“只 SHADOW+P2C”模式去做 `p2donly`**——P2C-only 是否真能
  编译（其引用 `is_instN_read_p2b`）未经本 lane 证实，至少对复用 P2DX/P2BX sibling
  的 P2D 明确依赖 P2/P2B，矩阵应分层定义：
  `p2dparallel = SHADOW + P2 + P2B + P2C + P2D`，
  `p2dswitch = 上述 + P2_SWITCH + P2B_SWITCH + P2C_SWITCH + P2D_SWITCH`；
  若 oracle 要求 `p2donly`（SHADOW+P2D），则 P2D 的投影/sibling 必须自包含在 P2D
  块内（或 2d-A 在 P2D/共享 guard 下提供），需 GEN 额外处理 [ADJ: Q2/Q4/Q11]。
- **LUOP 宽度变更（Q2）**：若 `logical_uop_t` 162→178，`TOP_SHADOW_BLOCK` 硬编码
  `[161:0]`（`:4411-4414`）需改为宏/新宽度；`ct_idu_uop_pack/mon`、`tb_lanea`
  等（VIQ-recon R3）由 2d-A/B1 同步，但生成器里的 shadow 实例端口宽度常量必须同步
  修改，否则 P2D 构建失败。若新 P2DX 仅做 per-consumer 视图而 LUOP 不变，则只影响
  top P2DX 投影宏（`\`UISA_LUOP_EXT_FUNC` 若仍 16 则 2d-A 未改；新视图需要新宏）。
- **测试矩阵/解析器命名**：生成器输出的配对/检测 FINAL token 建议与 2c 对齐
  `UISA_P2DPAIR FINAL [queue=viq0/viq1] site=... count=... errors=...`、
  `UISA_P2DDET FINAL pipe=6|7 compares=... errors=... type_viol=... masked=...`，
  便于 B1 扩展 `run_p2a.sh` 的解析器（2c 用 `UISA_P2CPAIR/P2CDET`，`parse_p2c_det`
  在 `run_p2a.sh:466-538`）；Site token 名由新 builder 参数化，不要复用 `p2c`
  字符串。

---

## 7. 问题 6：Q9 双 create 计数器/断言生成可行性

> 命名说明：任务/提示中的“Q9 counter assertion”在 VIQ-recon §E16.1/§J 中编号为
> **Q8**（“Q9 双 create 边角”是 recon/历史别名）；此处两者视为同一裁决项。

### 7.1 现有断言生成能力

现有生成器已具备：

- `always @(posedge forever_cpuclk or negedge cpurst_b)` + 累计 `err/count` +
  `$display("UISA_... VIOLATION ...")` + `final $display("... FINAL ...")` 模板
  （2a `:645-713`；2b `:1700-1930` 区；2c `:3170-3492`）；
- 每个 entry 的 `entry`/`freeze`/`stable` 生命周期断言（2c `:2850-2948`）；
- create 断言 `x_create_dp_en -> payload == sel?create1:create0`（2c `:3157-3167`）；
- issue/bypass/replay/互斥断言（2c `:3170-3427`）；
- 可对 legacy 信号任意组合（如 `uisa_p2c_lsiq_bypass_mutex_bad` 用 legacy/生成信号
  混合），且 `Site` 可插入多个 always/final 块。

因此“为 VIQ 生成 Q8/Q9 边角计数器/断言”**技术上完全可行**；唯一需要裁决的是
“断言什么/是否修 RTL”，不是生成器能力。

### 7.2 VIQ 边角信号与三种处置

事实（`viq0.v:502-573,629-591,702-704,764-766`；`viq1.v:508-570`；
`is_ctrl.v:1485-1514`；`ir_ctrl.v:2163-2186`）：

- `viq0_entry_cnt_create[3:0] = create0_en + create1_en`（`:502-508`）；
- `viq0_entry_cnt` 在 `rtu_idu_flush_fe/is || rtu_yy_xx_flush` 清 0（`:513-520`）；
- `viq0_ctrl_full = (cnt==8)`（`:525`）；
- `full_updt/1_left_updt` 的项覆盖 `cnt==6,7,8` 各种 create/pop 组合，但**缺
  `cnt==7 && create_2 && ...`**（`:545-573`；recon E16.1）；
- `create0_in`/`create1_in` 独立从 `entry_vld` 找空位（`:629-691`），
  `entry_create_en = create0_en&in0 | create1_en&in1`（`:702-704`）在只剩 1 空位时
  可同拍 OR 到同一 entry；
- `viq0_entry_create_sel[7:4]={4{create1_dp_en}}&in1[7:4]`，
  `[3:0]=~({4{create0_dp_en}}&in0[3:0])`（`:764-766`）：同 entry 被两路占时 sel 只
  给一队（高半 create1 / 低半 default create0），但计数器加 2 → cnt=9，full 丢失。

可行生成策略（按 Q8 裁决参数化）：

| 裁决分支 | 生成器动作 | 可行性 | 备注 |
|---|---|---|---|
| (a) 上游加 `1_left` 门控/断言不可达 | 在 viq0/1 新增 `site=q9_corner` 断言：`!flush && (cnt==7) && create0_en && create1_en && !pop` → err/count；可另断言 `entry_create_en` 单 hot / `cnt_updt_val <= 8`（引用 `viq0_entry_cnt_updt_val[3:0]`、`viq0_entry_create_en`、`viq0_entry_cnt_create_2/1/0`） | ✅ 只需新增 Site + boolean 表达式 | 若上游仍会发双 create（`ir_ctrl.v:2163-2186` 有 `al_2_viq0` 项，`is_ctrl.v:1488,1493,1498,1506,1511,1516` 无 1_left 门控），矩阵中该 err 可能非 0；必须与 B1 门/契约一致性由 oracle 决定 |
| (b) 仅记录结构边角/上游不可达 | 同上表达式改为“观察计数器”（corner_count 自增，不置 errors 或单独 err 字段允许 >0 但报告文档化）；可同时输出 `site=q9_corner count=%0d errors=%0d` | ✅ 同样可生成；需 B1 解析器允许该站点为信息性 | 满足 recon Q8(b) “仅加断言并记录” |
| (c) 修 RTL 计数/full 逻辑 | 用 `Site(action="replace", replace_with=_ifdef_else_block_p2d(fixed_lines, legacy_lines,...))` 替换 `viq0_ctrl_full_updt`/`viq0_ctrl_1_left_updt` 整段表达式（anchor `viq0.v:545-573`；viq1 `:539-570`），必要时也改 `entry_cnt_updt`/create 使能门；新表达式由契约冻结，不在生成器里自行推导 | ⚠️ 技术可行但需契约精确表达式 + 授权触碰 legacy 逻辑；P2D 与 legacy/switch 行为可观测差异需在 B3 接受分歧表登记 | 生成器只需 `FixRule`（lines anchor + fixed expression template）数据；**禁止**生成器自己发明修复语义 |

补充：若 Q12 要求把计数器/DLB/MTVR/vdiv 也纳入断言域，同样可生成观测块：
`viq0/1_ctrl_entry_cnt_updt_val[3:0]`（`viq0.v:532-536`）对照 `ctrl_viq0_create0_en ||
ctrl_viq0_rf_pop_dlb_vld` 即可捕获 DLB 计数更新；`ctrl_viqX_stall`、
`dp_viq0_create_vdiv && vfpu_idu_vdiv_busy` 可做覆盖计数；不构成 blocker。

另建议生成器为 VIQ 自动生成“结构恒等式”断言（不是 Q8 专有，但强烈建议并入
B1 证据）：`viq0_viq_create0_entry[7:0] == viq0_entry_create0_in[7:0]`、
`viq1_viq_create0_entry == ...`、`viqX_entry_create_en == (create0_en&in0)|(create1_en&in1)`、
`viqX_entry_create_sel` 分段极性恒等式（引用 legacy nets，均为纯观测）。

---

## 8. 问题 7：迁移路线（parametric QueueSpec vs 另一硬编码族）

### 8.1 事实与成本对比

| 方案 | 改动范围 | 优点 | 代价/风险 |
|---|---|---|---|
| **A. 现有风格 + 新参数化 `_viq_*` 族**（推荐） | 保留 2a/2b/2c 所有函数与站点不变；新增 viq0/viq1 QueueSpec 与成对参数化 builder（viq0/viq1 共用一套代码，用 `sp` 驱动）；新增 `build_viq_final_sites`/`run_check_viq` | 不影响既有 byte-identical；viq0/1 共用避免双份代码；与 AIQ 成对参数化先例一致 | 仍存在 `_viq_*` 函数族，未彻底消除“每 pass 一族”；需要前向 spec 扩展 |
| **B. 纯硬编码 `_viq0_*`/`_viq1_*` 两份函数** | 复制 LSIQ 风格分别写 viq0/viq1 | 最快起草单队列 | 双份漂移风险高（151/150 字段位图、2 文件×2）、代码量大、日后维护差；`QueueSpec` 形式意义更弱 |
| **C. 全量迁移（把 2a/2b/2c 也统一进参数化引擎）** | 重写 `_dp/_iq/_entry/_rf_dp/_pipe_entry` 所有 builder、重验 2a/2b/2c byte-identical 与所有 pass token 门 | 长期最干净 | 高风险大爆炸半径（touch 已验证 82+ 站点、10 文件）；2a BIQ 历史 marker=False/手工行、LSIQ 专有 SC/多口能力需要通用化，工作量数倍于 2d 本身；与 2d 交付时间线冲突 |

### 8.2 建议

- **选 A**：数据对象用 `QueueSpec` 扩展（加 `peer_key`/`group` 可选、`view_width`/
  `view_width_last`/`view_width_macro`、`legacy_width_macro`、`output_prefix`、
  `extra_mapper_inputs`、`pair_token_prefix` 等），代码用**一套** `_viq_*`
  builder 参数化 viq0/viq1（复用 AIQ 成对思路 + LSIQ 能力点），不复制两份。
- **不迁移 2a/2b/2c 现有函数**：2d 不是清理技术债的时机；生成器的核心安全属性是
  “对既有树 byte-identical 重放”，任何重构都要重跑 2a/2b/2c 全套验证且没有本 pass
  的收益。记录在 generator 文档的 follow-up（可在 2d-G 报告里显式列为遗留技术债）。
- **不要走 B**：viq0/viq1 的对称性（同 8 entry、同单口、双 create、对称 staging）
  决定共用 builder 更省且更少错；两者的不对称已集中在 width/字段表/宏/名称参数。

---

## 9. 问题 8：努力量估算（摘要，详细工作项见 §13）

- 2c GEN 校准：`bc21941` 在 `vendor_surgery.py` +1843/-164 行，产出 82 个 P2C 站点、
  6 文件（其中 pipe_entry 0 新站点），单队列 12 entry×双口。VIQ 结构规模：
  2 队列（8 entry）×2 文件对（iq/entry 共 4 文件）+ 共享 dp/rf_dp/top（+可能
  pipe_entry P2D 新 sibling）；站点数估计：dp ~10–15（含 2 队列 create0/1 4→2、
  bypass、断言），每队列 iq ~20–30（8 entry create_sel + 8×entry conns ×2 +
  issue/断言/Q9），每队列 entry ~4–6，rf_dp ~20–30（双 staging + 7 字段×2 wrap +
  mapper/det + 端口），top ~10–15；合计约 **100–150 sites**（Case A），
  Case B 需 +30–60 sites/更多投影行。
- 生成器代码量粗估：Case A **+1400~2200 行**（含结构验证器）；Case B
  **+2000~3000 行**（双 sibling/特化投影/跨队断言）；另加 2d-A 若改 LUOP 宽度的
  `TOP_SHADOW_BLOCK` 小改（~5 行）与 P2DX 宏衔接。
- 天数/复杂度定性：S=小（<0.5 日），M=中（0.5–1.5 日），L=大（>1.5 日），见 §13。

---

## 10. 可行性结论（正式裁决）

**条件 GO**。生成器框架（锚点注入、ifdef 包装、宽度/字段参数、断言生成、
`--check` 逐字节 + 结构验证）足以支持 VIQ0/VIQ1 2d 传输，**无结构性 blocker**；
但最终实现需要新增参数化 `_viq_*` builder 族与少量 `QueueSpec`/`StagingPipeSpec`/
top/check 扩展，并在以下裁决落定后冻结：Q2/Q3/Q4（视图宽度与 LUOP/P2BX 作用域）、
Q5/Q6/Q7（sibling 是否含 sideband、bypass 规则）、Q8（Q9 边角处置）、Q11
（`UISA_P2D`/markers/默认净表）、Q12（断言域）。推荐默认路径（canonical-only
sibling W=84/100，sideband 留 legacy）可在裁决前先行搭骨架与 PoC，风险最低。

---

## 11. 参数化假设表（含 `[ADJ]` 裁决依赖标记）

> 列说明：`[ADJ-?]` 指向 oracle 问题号（VIQ-recon §J）；未标 `[ADJ]` 为 RTL 实测
> 事实/生成器必然约束，可直接冻结。**实现时本表应作为 `QueueSpec`/builder 输入
> 假设；裁决若改变某行，只需改参数表，不重写生成逻辑。**

| ID | 参数/假设 | 默认建议值（生成器友好） | 备选值（裁决可能选择） | 对生成器工作的影响 | 裁决依赖 |
|---|---|---|---|---|---|
| A1 | `view_width` W（sibling 载荷宽度） | 若 Q2 扩 ext_func 则 `W=100`（P2DX：5+8+32+4+4+32+2+1+12）；否则复用 `W=84`（P2BX） | 沿用 legacy 151/150 整 payload；或其它折叠编码宽度 | W 进入所有 decl/mux/staging/断言；`_viq_*` 全部用 `w/wl`；W=84 可复用 p2b sibling 少做 pipe_entry/top 投影 | `[ADJ-Q2/Q4]` |
| A2 | sibling 来源/产生点 | ID→IR `uisa_shadow_luop` projection（top，P2D 新块）→ is_dp IR→IS shift mux（新增 P2D 4 槽 mux）→ pipe_entry p2d sibling → VIQ 4→2 create mux | 复用 2b `p2b` canonical 视图（只需 is_dp VIQ 4→2，无 pipe_entry/top 新站点） | A2a 新模式：新增 pipe_entry/top/is_dp shift mux 站点（+中工作量）；A2b：仅 dp/iQ/rf/top conns | `[ADJ-Q2/Q4]` |
| A3 | sibling 字段内容（是否只 canonical） | **canonical-only**：op_class/function_id/ext_func/operand_size/result_mode/imm/imm_kind/pc_src/attributes；无 vsew/vl/vlmul/lch_rdy/opcode/srcv/dst/iid/split/vmla 等 | 含部分/全部 sideband（Q6/Q7/Q5），成为 VIQ 专用超集视图 | canonical-only：is_dp 投影简单、bypass=ungated create0、跨队/legacy 侧带不动；含 sideband：需 legacy 271-bit 字段投影 + per-queue 位图 + 跨队 lch_rdy/SRCV12 交换 + 断言跨队一致性 | `[ADJ-Q5/Q6/Q7]` |
| A4 | `vsew[1:0]` 流向 | 保留 legacy slice `rf_pipe6/7_data[VIQ0/1_VSEW-1:VIQ0/1_VSEW-2]` 作为 mapper **额外组合输入**（2c cp0 先例扩展） | 编入 canonical 字段（attributes/ext_func 新位）或新视图字段 | 默认：`DecodedFieldSpec`/spec 加 `extra_mapper_inputs=[vsew[1:0]]`（两 pipe），rf_dp 直接接 legacy slice；若编码：需 2d-A 冻结编码并由 mapper 从 payload 取 | `[ADJ-Q5]` |
| A5 | bypass sibling 规则 | Case A：`dp_viqX_bypass_p2d = ungated is_viqX_create0_p2d`；断言 `bypass === ungated create0`（LSIQ oracle(b) 同构） | Case B：来自 legacy `dp_viqX_bypass_data` 的字段特化投影（SRCV/SRCV2 lsu_match/rdy=0、srcv12 switch）；断言等于 legacy bypass 投影 | Case A 复用 LSIQ bypass_source/断言模板；Case B 新增 bypass 投影表 + 断言源改为 legacy bypass | `[ADJ-Q5/Q6/Q7]` |
| A6 | Q9/Q8 边角处置 | (b) 生成观察/断言 site：`cnt==7 && create0_en && create1_en && !pop` + `cnt_updt_val<=8` + create0_in&create1_in collision 计数，记录但不硬 fail（或按 oracle） | (a) 断言上游门控使 corner 永不发生（err 硬门）；(c) 包装替换 `full_updt/1_left_updt` 缺项 RTL | (a)/(b) 仅新 Site 布尔表达式；(c) 需新 `FixRule`（anchor+ifdef/else 替换表达式），需契约冻结精确修复式；不改变其他逻辑 | `[ADJ-Q8(= recon Q9)]` |
| A7 | 断言域是否含 MTVR/vdiv/DLB | 仅 payload 配对断言（create/entry/freeze/issue/bypass/replay）+ Q9 site | 追加 Q12 观测：`ctrl_viq0/1_stall`、`vdiv_busy`、`ctrl_entry_cnt_updt_*`（DLB）计数 | 追加计数器/表达式，工作量小；需更新 B1 解析器站点名/门 | `[ADJ-Q12]` |
| A8 | vector 范围 | Q1 默认：只验证标量 FP 活路径；vector 表不切/不验、legacy sideband 保留 | oracle 若要求覆盖死 vector（需先解锁 RTL/CP0，另 pass） | 对生成器 transport 站点无影响；仅 B2 mapper/detector 字段/分歧表与 B3 用例范围变；GEN 侧无新站点 | `[ADJ-Q1]` |
| A9 | FP load/store / MTVR 路径 | Q10 默认：不触碰 pipe0/1 的 fmv/mtvr 与 2c 已有 LD_FP/ST_FP | 若扩范围另派 | 无生成器改动（仅保留 legacy 门控） | `[ADJ-Q10]` |
| A10 | `UISA_P2D` 宏/ifdef 与 markers | 全部新块 `` `ifdef UISA_P2D ``，switch `UISA_P2D_SWITCH`；VIQ markers=True；DO-NOT-EDIT 站名带 `viq...`；保留 P2C/P2B/P2A 站点表 | oracle 若要不同宏名/默认 markers off | 宏名进入所有 wrap；Q11 若不允许默认净表变，需保证无 P2D 配置 token 一致 | `[ADJ-Q11]` |
| A11 | 两队列 legacy 宽度/宏 | viq0 `legacy_width=151`/`VIQ0_WIDTH`；viq1 `150`/`VIQ1_WIDTH`；字段位图 per-queue（VMUL/VDIV vs VMUL_UNSPLIT/VMLA_SHORT 偏移） | 统一 151 + VIQ1 padding 对齐 | 始终需 per-queue 宏/anchor；若统一宽度则 sibling legacy 锚点切片要改写对齐 | 事实 + `[ADJ 若统一]` |
| A12 | `is_dp` sel_map | create0/create1 都 `(0→0,1→1,2→2,3→3)`；all 4 legal；无 LSIQ 式 sel0 invalid | 无（RTL 实测） | `CreatePortSpec` 两组相同 map；校验器反断言 invalid | 事实（`is_dp.v:6442-6525`） |
| A13 | 队列对/跨队抽象 | 无新 pair 级生成；D/L/B 等跨队逻辑 legacy 原样；`build_viq_final_sites` 手工 union 两个 QueueSpec | 若 A3 含 sideband 则需 pair 级投影/断言 | Case A 只加 viq0/1 两 spec；Case B 增加跨队字段表/校验 | 由 A3 派生 |
| A14 | `DET`/`PAIR` token 命名 | `UISA_P2DPAIR` / `UISA_P2DDET`（与 2c `P2CPAIR/P2CDET` 平行） | 复用 `UISA_P2C*`?（不建议，会混淆 pass 来源） | 影响断言 `$display` 字符串、FINAL 行、B1 解析器；建议独立 token | 约定（无 oracle，建议冻结） |

---

## 12. 草稿锚点表（Draft Anchor Inventory）

> 行号基于当前 vendored 树（P2A/P2B/P2C 已应用，2026-12-30 实测）；锚点字符串
> 为 `rstrip()` 精确匹配（引号内保留缩进）。"现状"列：`existing` = 被 2a/2b/2c
> 站点使用过的锚点（可复用但需验证唯一性/叠放）；`new` = VIQ 新站点所需。

| # | 文件 | 站点（role/site name） | 锚点（vendor 当前行） | action | 现状 | 说明/生成内容 |
|---:|---|---|---|---|---|---|
| 1 | `ct_idu_is_dp.v` | `dp.port_list`（P2D sibling 端口） | `["  viq1_viq_create0_entry,"]`（:387，单行） | before | existing（P2B `:2194-2200`、P2C `:3544-3553` 用同单行） | 加 `dp_viq0/1_bypass_p2d`/`create0_p2d`/`create1_p2d` 端口；**不要**用 3 行旧锚点（P2A 已拆开） |
| 2 | `ct_idu_is_dp.v` | `dp.inputs`（若 A2a 新 P2DX 需 `dp_ir_instN_p2d`） | `["input   [270:0]  dp_ir_inst3_data;"]` | after | existing（P2A `:759`、P2B `:2206-2213` 用同 anchor） | 加 4 个 `dp_ir_inst0..3_p2d` input 声明（W-bit）；若复用 p2b/仅 P2C 则无 |
| 3 | `ct_idu_is_dp.v` | `dp.outputs`（P2D 输出声明） | `["output  [150:0]  dp_viq0_create1_data;"]`（:684）或 `["output  [149:0]  dp_viq1_create1_data;"]`（:692） | after | new | 加 6 个 sibling 输出端口（每队 bypass/create0/create1，共 6 或若单队命名按队区分）；`decl` 用 W |
| 4 | `ct_idu_is_dp.v` | `dp.decls`（P2D 内部 reg/wire） | `["reg     [270:0]  is_viq0_create0_data;"]`（:954）或复用 `["reg     [4  :0]  is_biq_create1_pid;"]` | after | new（后者为 existing 多站点锚点，也可用） | sibling `is_viq0/1_create0/1_p2d`、`is_inst0..3_read_p2d`（若新 P2DX）、断言网 |
| 5 | `ct_idu_is_dp.v` | `dp.p2d.shift_mux`（A2a 新 P2DX） | 复用 `_dp_aiq_sites`/`_dp_p2b_common_sites` 的 `reg [4:0] is_biq_create1_pid`/shift mux 锚点（`:2313,2333`；vendor is_dp 对应 `reg [4:0] is_biq_create1_pid`） | after | existing 锚点可叠放 | 若新视图，复制 4 槽 IR→IS shift mux（W=100）与 `is_instN_create_p2d`/`read_p2d` |
| 6 | `ct_idu_is_dp.v` | `dp.viq0.create_mux` | `["//                  Create Data for VIQ0"]`（:6421） / `["//----------------------------------------------------------","//                  Create Data for VIQ0"]` | before | new | viq0 create0/1 4→2 sibling mux（all sel 0..3 legal，case 模板泛化 `CreatePortSpec`）、gateclk 门控输出、bypass（Case A ungated create0 / Case B 特化）、`site=is_mux`/`bypass_src` 断言与 FINAL |
| 7 | `ct_idu_is_dp.v` | `dp.viq0.bypass_special`（仅 Case B） | `["//                Reorganize for VIQ0 create"]`（:6532） + 邻近 `dp_viq0_bypass_data` 首行（:6635 区） | before/after | new | Case B：从 `is_viq0_create0_data`/`dp_viq0_bypass_data` 逐字段特化投影（srcv12 switch/rdy/lsu_match 清零）；Case A 无此站（或仅断言） |
| 8 | `ct_idu_is_dp.v` | `dp.viq1.create_mux` | `["//                  Create Data for VIQ1"]`（:6696） | before | new | viq1 同 #6（独立 ctrl_viq1 sel；不同宽/字段） |
| 9 | `ct_idu_is_dp.v` | `dp.viq1.bypass_special`（Case B） | `["//                Reorganize for VIQ1 create"]`（:6807） | before | new | viq1 同 #7（`is_viq1_create0_data`；143/150 位图；无 VDIV 字段） |
| 10 | `ct_idu_is_pipe_entry.v` | `pipe_entry.p2d.port_list`（仅 A2a 新 P2DX） | `["  x_read_data", ");"]`（当前 :88-89 区） | replace | existing（P2B `:2114-2124` 用同 anchor，每次保留两行） | 插 `x_create_p2d,x_read_p2d` 端口；W=84 复用 p2b 则无此站 |
| 11 | `ct_idu_is_pipe_entry.v` | `pipe_entry.p2d.ports/reg/staging/read_assign` | ports: `["output  [270:0]  x_read_data;"]`；reg: `["reg     [31 :0]  entry_opcode;"]`；staging: `["//rename for read output"]`；read: `["assign x_read_data[IS_LCH_PREG]                       = entry_lch_preg;"]`（:209-215,841-868,942-948 区） | after/before/after | existing（P2B 同 5 站 `:2125-2174`） | 若 P2DX 新宽度，同形插 sibling `entry_p2d` + `x_read_p2d`；若复用 p2b 则无 |
| 12 | `ct_idu_is_viq0.v`（viq1 对称） | `viq.port_list` | `["  viq0_dp_issue_read_data,"]`（:101）/ viq1 `["  viq1_dp_issue_read_data,"]`（:101） | before/after | new（文件无任何 UISA 块） | 加 `viq0_dp_issue_read_p2d` 输出、`dp_viq0_bypass/create0/1_p2d` 输入端口（viq1 对应） |
| 13 | `ct_idu_is_viq0.v`（viq1） | `viq.inputs` | `["input   [150:0]  dp_viq0_bypass_data;"]`（:138；viq1 `[149:0]` `:138`） | after | new | 加 3 个 sibling 输入声明（W-bit，用 `_rng(wl)`） |
| 14 | `ct_idu_is_viq0.v`（viq1） | `viq.outputs` | `["output  [150:0]  viq0_dp_issue_read_data;"]`（:197；viq1 `[149:0]` `:193`） | after | new | 加 `viq0_dp_issue_read_p2d` 输出（W-bit） |
| 15 | `ct_idu_is_viq0.v`（viq1） | `viq.decls` | `["reg     [150:0]  viq0_entry0_create_data;"]`（:206；viq1 `[149:0]` `:202`） | after | new | 8 entry create/read sibling reg/wire、8-hot 断言计数器、Q9 site 相关阀值/线网 |
| 16 | `ct_idu_is_viq0.v`（viq1） | `viq.create_sels` | `["//----------------entry0 flop create signals----------------"]`（viq0 :769；viq1 :760） | before | new（LSIQ 用 section header `:3062-3083`，VIQ 用此首 entry 注释） | 8 个 per-entry `if(!viqX_entry_create_sel[i]) create0 else create1` sibling 数据选择（同 legacy 数据 mux 条件）；注释头 |
| 17 | `ct_idu_is_viq0.v`（viq1） | `viq.issue_read_and_assert` | `["//-----------------issue data path selection----------------"]`（viq0 :1073 区；viq1 :1064 区） | before | new（LSIQ 用 `//-----------------issue data path selection----------------` `:3496`） | 单口 8:1 one-hot case（`8'h01..80`）sibling issue read、bypass mux、issue/bypass/replay/create/entry/stable 断言 + Q9 site + FINAL |
| 18 | `ct_idu_is_viq0.v`（viq1） | `viq.entry{i}.create_conn`（i=0..7） | `conn("x_create_data", f"viq0_entry{i}_create_data")`（viq0 :1233,1319,…,1835；viq1 对应） | after | new | 每个 entry 加 `.x_create_p2d(viq0_entry{i}_create_p2d)` 连接；共 8×2 站 |
| 19 | `ct_idu_is_viq0.v`（viq1） | `viq.entry{i}.read_conn`（i=0..7） | `conn("x_rdy", f"viq0_entry{i}_rdy")`（viq0 :1243 区；viq1 对应） | after | new | 加 `.x_read_p2d(...)` + 断言计数端口（若按 LSIQ 风格）；共 8×2 站 |
| 20 | `ct_idu_is_viq0.v`（viq1） | `viq.q9.corner`（Q8 分支 a/b） | 在 `viq.create_sels` 或新块内锚定/注入（无 legacy 锚点也可挂在 `viq.q9` 文的同一 before 块）；需要引用 `viq0_entry_cnt[3:0]`、`ctrl_viq0_create0/1_en`、`viq0_entry_create0_in/1_in`、`viq0_entry_create_en`、`viq0_entry_cnt_updt_val[3:0]`（viq0.v:502-573,629-704） | new block | new | Q9 角计数/断言；若 (c) 修复则改锚 `viq0.v:545-553,555-573` / `viq1.v:539-570` replace + ifdef/else |
| 21 | `ct_idu_is_viq0_entry.v`（viq1） | `entry.port_list` | `["  x_rdy,", "  x_read_data,"]`（viq0 :90-92；viq1 :89-91） | replace | new（AIQ 模板不匹配：中间有 x_vfpu0/1） | replace 保留原两行 + `wrap_p2d(["  x_create_p2d,","  x_read_p2d,"])`；注意最后端口逗号 |
| 22 | `ct_idu_is_viq0_entry.v`（viq1） | `entry.inputs` | `["input   [150:0]  x_create_data;"]`（:163；viq1 `[149:0]` `:161`） | after | new | `decl("input", _rng(wl), "x_create_p2d", 57)` |
| 23 | `ct_idu_is_viq0_entry.v`（viq1） | `entry.outputs` | `["output  [150:0]  x_read_data;"]`（:176；viq1 `[149:0]` `:174`） | after | new | `x_read_p2d` + 断言计数输出端口（对照 LSIQ `_LSIQ_ENTRY_CNT_PORTS` `:2728-2731`） |
| 24 | `ct_idu_is_viq0_entry.v`（viq1） | `entry.regs/staging` | `["reg     [31 :0]  opcode;"]`（:195；viq1 :193）；`["//rename for read output"]`（:746；viq1 :738） | after/before | new | `p2d`/prev/err/count 寄存器声明；`create_clk`/`x_create_dp_en` staging sibling（跟随 opcode 同拍，不跟 create_vreg/preg_clk）；`x_read_p2d` assign |
| 25 | `ct_idu_is_viq0_entry.v`（viq1） | `entry.read_and_pair` | `["assign x_read_data[VIQ0_VL:VIQ0_VL-7]               = vl[7:0];"]`（:769；viq1 `[VIQ1_VL...]` :760） | after | new | `entry`/`freeze`/`stable` 配对断言（legacy `frz_clr`；无 lsu 子状态）；可选 `lch_rdy`/Q9 观测 |
| 26 | `ct_idu_rf_dp.v` | `rf_dp.viq.port_list` | `["  viq1_xx_issue_en", ");"]`（:500-501） | replace | existing（P2A `:1350`、P2B `:2448`、P2C `:3797` 同 anchor，每次保留两行） | 加 `viq0/1_dp_issue_read_p2d`（2 输入）；加 `ctrl_rf_pipe6_inst_vld`/`ctrl_rf_pipe7_inst_vld`（rf_dp 目前**无**这两个端口，实测只 pipe0..4） |
| 27 | `ct_idu_rf_dp.v` | `rf_dp.viq.inputs` | `["input   [150:0]  viq0_dp_issue_read_data;"]`（:673）/ `["input   [149:0]  viq1_dp_issue_read_data;"]`（:677） | after | new | 2 个 sibling 输入声明 + 上述 2 个 inst_vld 输入（`decl("input","",...)`） |
| 28 | `ct_idu_rf_dp.v` | `rf_dp.viq.decls` | `["reg     [150:0]  rf_pipe6_data;"]`（:1169）/ `["reg     [149:0]  rf_pipe7_data;"]`（:1190） | after | new | `rf_pipe6_p2d`/`rf_pipe7_p2d` reg、`uisa_p2d_viq0/1_flush`、每个 pipe 7 个 mapper 输出 wire / final wire 及 det count 线网、mapper vsew 接口 |
| 29 | `ct_idu_rf_dp.v` | `rf_dp.pipe6/7.staging` | pipe6：`["    rf_pipe6_data[VIQ0_WIDTH-1:0] <= rf_pipe6_data[VIQ0_WIDTH-1:0];", "  end", "end", "", "//----------------------------------------------------------", "//                Source Pipeline Registers"]`（:4549-4555）；pipe7 类似（:4956-4963，`VIQ1_WIDTH` 宏） | replace | new（2c anchor 用 `LSIQ_WIDTH` `:3864`，必须参数化宏名） | sibling staging（`rf_pipe6_clk`/`viq0_xx_issue_en`；`rf_pipe7_clk`/`viq1_xx_issue_en`）；`StagingPipeSpec` 加 `legacy_width_macro` |
| 30 | `ct_idu_rf_dp.v` | `rf_dp.pipe6.mapper_mux_det` | `["assign pipe6_decd_opcode[31:0]         = rf_pipe6_data[VIQ0_OPCODE:VIQ0_OPCODE-31];"]`（:4763） | after | new | `ct_idu_uop_p6map`/`p6det` 实例化、`UISA_P2D_SWITCH` 逐字段 mux（7 字段）、vsew 输入接 legacy `rf_pipe6_data[VIQ0_VSEW-1:VIQ0_VSEW-2]`、strobe `ctrl_rf_pipe6_inst_vld`、FINAL |
| 31 | `ct_idu_rf_dp.v` | `rf_dp.pipe6.wrap_<7 fields>` | 7 行 `assign idu_vfpu_rf_pipe6_{eu_sel,func,imm0,vimm,ready_stage,inst_type,oper_size}`（:4844-4859，:4848 vimm_vld 不在 wrap 内） | replace | new（2c 类似 `:4007-4017` 用 `_LSIQ_RF_OUTPUT_LINES`；VIQ 需 `output_prefix` 模板） | `_ifdef_else_block_p2d(final, legacy)` 逐字段；`vimm_vld` 仍 legacy（`!rf_pipe6_data[VIQ0_SRCV1_VLD]`）；pipe6 无 SC override |
| 32 | `ct_idu_rf_dp.v` | `rf_dp.pipe7.mapper_mux_det` + `wrap_<7 fields>` | `["assign pipe7_decd_opcode[31:0]         = rf_pipe7_data[VIQ1_OPCODE:VIQ1_OPCODE-31];"]`（:5169）；输出 :5250-5265 | after / replace | new | 同 #30/#31，pipe7 独立 staging/strobe（`ctrl_rf_pipe7_inst_vld`） |
| 33 | `ct_idu_top.v` | `top.p2d.include` | `["// &ModuleBeg; @24"]`（:32） | before | existing（P2/P2B/P2C 同 anchor，`:4146,4259,4030`） | 加 `` `ifdef UISA_P2D ` `` include uisa_defs（或复用已有，需确认重复包含安全） |
| 34 | `ct_idu_top.v` | `top.p2d.wires` | `["wire             dp_biq_create_src0_rdy_for_bypass;"]`（P2/P2B anchor；vendor 位置见 `:?`） | before | existing（P2 `:4158`、P2B `:4278`、P2C `:4046` 同 anchor） | 加 P2D top wires（`uisa_p2d_ir0..3`/viq bypass/create/issue/read 等，`\`UISA_P2DX_WIDTH`） |
| 35 | `ct_idu_top.v` | `top.p2d.is_dp_conns` | 4 行 anchor：`.dp_aiq_sdiq_create1_src_sel...`、`.dp_biq_bypass_data...`、`.dp_biq_create0_data...`、`.dp_biq_create1_data...`（P2/P2B/P2C 同 anchor；`top.v` is_dp 实例区） | after | existing（P2 `:4177`、P2B `:4298`、P2C `:4052`） | 加 `.dp_viq0/1_bypass_p2d`/`create0/1_p2d` 与（若新 P2DX）`.dp_ir_instN_p2d`；注意 after LIFO 顺序 |
| 36 | `ct_idu_top.v` | `top.p2d.is_viq0_conns` / `is_viq1_conns` | `.viq0_dp_issue_read_data (viq0_dp_issue_read_data)`（:5629）/ `.viq1_dp_issue_read_data (viq1_dp_issue_read_data)`（:5725） | after | new | 加 `.dp_viqX_bypass/create0/1_p2d`、`.viqX_dp_issue_read_p2d`；若 Case B 加 lch_rdy 侧带相关端口/连线 |
| 37 | `ct_idu_top.v` | `top.p2d.rf_dp_conns` | 4 行 viq dp conn（:6398-6404 或 rf_dp 实例内连续 `.viq0_dp_issue_entry`/`.viq0_dp_issue_read_data`/`.viq0_xx_gateclk_issue_en`/`.viq0_xx_issue_en`/`.viq1...`） | after | new | 加 `.viq0/1_dp_issue_read_p2d` + `.ctrl_rf_pipe6_inst_vld(idu_vfpu_rf_pipe6_gateclk_sel)`/`.ctrl_rf_pipe7_inst_vld(idu_vfpu_rf_pipe7_gateclk_sel)`（top 已有驱动网 `rf_ctrl.v:1460`；top `:5903,5905`） |
| 38 | `ct_idu_top.v` | `top.p2d.projection` | `["// &ModuleEnd; @269"]`（:6950） | before | existing（shadow/P2/P2B/P2C 同 anchor，`:4243,4250,4365,4129`） | P2DX 投影（从 `uisa_shadow_luopN` 字段宏 concat，若 A2a 新视图）；P2D 的 unused-ok wire；Case B 的 lch_rdy/二手投影 |
| 39 | `ct_idu_top.v` | `top.p2d.wires`（top pipe6/7 inst_vld 源，已存在） | 不需新增线网（`idu_vfpu_rf_pipe6/7_gateclk_sel` 已在 top :2814/2834 声明并由 rf_ctrl 驱动 `:5903-5905`） | — | existing net | 仅 #37 连接即可；需确认该网在 rf_dp 之前/后声明次序无关 |

**无法/无需锚点的项**：`ir_ctrl.v` 的 DLB/跨队 create 优先级、`is_ctrl.v` full 门控、
`ct_idu_is_viq0_entry.v` 内 `ct_idu_is_aiq_lch_rdy_1` 实例（全部 legacy，生成器不生成、
不修改，除非 Q8-c 修 RTL/Q12 加断言）。

---

## 13. 未来 GEN 实现工作项分解（Work-Item Breakdown）

> 复杂度：S=小（<0.5 日）、M=中（0.5–1.5 日）、L=大（>1.5 日），基于 2c GEN 经验
> （`bc21941` +1843 行/82 sites）校准；实际受 `[ADJ]` 影响。所有项都要求：
> 既有 `--check --queue lsiq` 保持 rc=0、新增 `--check --queue viq/all` 逐字节+
> 结构验证通过、锚点全唯一。

| ID | 工作项 | 交付 | 复杂度 | 前置/依赖 | 验收（GEN 自身） |
|---|---|---|---|---|---|
| G0 | 冻结参数表（§11）与 Q8/Q11/Q12 假设 | `doc/arch/recon/viq-gen-feasibility.md` 参数表经 oracle 确认；`QueueSpec` 字段设计评审 | S | oracle Q1–Q12 | 参数表逐行有裁决/事实来源；无默认押注 |
| G1 | `QueueSpec`/spec 对象扩展 | viq0/viq1 两个 spec（entries=8、files=4 VIQ 文件、legacy_width=151/150、`legacy_width_macro`、`view_width`/W、`output_prefix`、`extra_mapper_inputs`、`pair_token_prefix`）；兼容旧 spec 默认值 | M | §11 A1–A2/A11 | 旧 4 个 spec 行为不变；新字段仅 viq 使用；构造期 assert W/宽一致 |
| G2 | `_viq_dp_sites`（含 A2a/A2b、A5） | is_dp：VIQ0/1 4→2 create mux×4 口（sel_map 0..3 全合法，门控输出）、bypass（Case A/B）、lch_rdy/SRCV12 switch（Case B 时投影；Case A 保留 legacy）、`dp.decls`/ports、断言 `is_mux`/`bypass_src`；若 A2a 另加 `dp_ir_instN_p2d` shift mux | L | G1；§11 A1/A2/A3/A5 | `--check --queue viq` 生成成功；one-hot/case 臂审计；断言表达式覆盖 |
| G3 | `_viq_iq_sites`（viq0/1 共用，8 entry） | 每队列 port/input/output/decls、8 entry create_sel 选择 mux（复用 `viqX_entry_create_sel[i]`）、单口 8:1 issue read mux + bypass mux、create/entry/freeze/issue/bypass/replay 断言、Q8/Q9 site（a/b/c 参数化）、FINAL；8×2 entry 连接 | L | G1；§11 A6/A12/A14 | one-hot arms `8'h01..80`；单口（无 LSIQ 双口）；case sel 0..3 全合法；断言 errors=0 结构 |
| G4 | `_viq_entry_sites`（viq0/1 两文件） | entry port（专用 anchor）、input/output decl、`p2d` staging（create_clk/x_create_dp_en，不碰 create_vreg/preg_clk）、read assign、entry/freeze/stable 断言及计数端口 | M | G1 | staging 时钟/使能审计；`x_read_p2d` 连接；无 lsu 子状态断言误用 |
| G5 | `_viq_rf_dp_sites`（pipe6/7） | 两 pipe staging sibling（legacy macro/时钟/strobe 参数化）、7 字段 mapper 输出 + `vsew[1:0]` 额外输入、switch mux 逐字段 wrap、detector 实例（strobe `ctrl_rf_pipe6/7_inst_vld`）、新增 rf_dp 两 input 端口与 decl | L | G1；§11 A4 | p6map/p7det 连接；7×2 wrap 行；两新端口声明；FINAL token |
| G6 | `_viq_top_sites` | top include/wires、is_dp conns、is_viq0/1 conns（sibling create/bypass/read）、rf_dp conns（p2d read + `ctrl_rf_pipe6/7_inst_vld ← idu_vfpu_rf_pipe6/7_gateclk_sel`）、P2DX 投影（A2a）、`uisa_defs.v` include；若 top 已有 viq create-entry 广播等保持不动 | M | G1/G2/G5；§11 A2/A10 | conn 对齐、无悬空网；top 投影总线宽度（若 LUOP 变宽同步 `TOP_SHADOW_BLOCK`） |
| G7 | `--check`/`--emit` 入口与验证器 | `main` 新增 `--queue viq0/viq1/viq` 分支；`build_viq_final_sites`；`run_check_viq`/`run_emit_viq`；`validate_viq_generated`（含反向 LSIQ sel0 检查、Case A/B bypass 规则、Q9 站点、7×2 字段、两端口、guard/marker）；`all` 探测过渡策略 | M | G2–G6；§11 A10/A14 | `--check --queue lsiq` 仍 0；`--check --queue viq` 对应用树 0；emit 复算 cmp 一致；无锚点多重匹配 |
| G8 | PoC/接口自测（可选但建议前置） | 用最小台账验证双 QueueSpec 生成一次 `--emit` 到 `/tmp`，检查 anchor 唯一、单口 one-hot、宽度无硬编码 lsiq 字面量、旧 `--check` 无回归；可作为 oracle 前先导 | S | G1 或更早 | 生成文本静态 grep/结构检查；不提交 vendored 树 |

---

## 14. 风险登记表

| ID | 风险 | 触发条件/证据 | 严重度 | 处置（GEN lane） |
|---|---|---|---|---|
| G-R1 | 视图宽度/身份（84 复用 vs 新 P2DX 100 vs legacy 151/150）未裁决 | `[ADJ-Q2/Q4]`；VIQ-recon F1/F3 | 高 | 等待 G0；参数化 `view_width`；默认 canonical-only W；不要先按 100 写死 |
| G-R2 | sibling 含 sideband（vsew/lch_rdy/split/vmla/opcode/srcv）导致 is_dp 投影/bypass 结构变化 | `[ADJ-Q5/Q6/Q7]`；`is_dp.v:6538-6608,6635-6675`；VIQ-recon F4 No-Canonical-Home 8 项 | 高 | 先实现 Case A；预留 `extra_fields`/`bypass_source` 参数；若选 Case B 补 `_viq_dp_sites` 字段表与跨队断言 |
| G-R3 | 151/150 双宽度与共享 pipe_entry 单 sibling 冲突 | `viq0_entry.v:163` vs `viq1_entry.v:161`；`is_pipe_entry.v` 只有一份 p2b 模版；`_pipe_entry_p2b_sites:2109` | 中高 | 默认视图宽度统一 W；若 oracle 要求整 payload sibling，需 spec 支持双 sibling/151 对齐并在验证器断言 |
| G-R4 | 2c 代码硬编码污染新 builder（`83:0`/`84`/`lsiq`/`uisa_p2c_lsiq`/`LSIQ_WIDTH`） | `vendor_surgery.py:3601-3691,3864,2795-2850` | 中高 | 新 `_viq_*` 全用 `w/wl`/`sp` 参数；新增 validator 禁止字面量；code review 清单 |
| G-R5 | 锚点被既有 P2A/P2B/P2C 站点打断或重复匹配 | `vendor_surgery.py:744-752,3547,3797`；is_dp 3 行旧锚点已失效 | 中 | 只用单行/双行保活锚点；`_find_anchor` + 构建期断言；G7 全表重建验证 |
| G-R6 | P2D 站点与 `--check all`/P2C 回归冲突 | 当前 `build_all_sites()==build_lsiq_final_sites()` `:4715`；P2C-B1 §1.2 历史 | 中 | 保留 lsiq 表不变；新增 viq 表；`all` 探测 `UISA_P2D` 或明确 apply 后语义；新旧 check 都纳入 CI |
| G-R7 | Q9/Q8 修复方案若触 legacy 行导致默认净表/行为差异 | `[ADJ-Q8]`；`viq0.v:545-573`；2c `INTEGRATION4 §4` 等价硬门 | 高 | 默认只做 a/b 观测断言；c 方案须契约冻结表达式 + `ifdef UISA_P2D/else` 包裹 + token 门/B3 接受分歧记录；生成器不发明修复 |
| G-R8 | 遗漏 rf_dp 新增 `ctrl_rf_pipe6/7_inst_vld` 端口或 top 接线 | 实测 `rf_dp.v:509-619` 只有 pipe0..4；`rf_ctrl.v:1460`/top `:5903` 提供源 | 中高 | G5/G6 显式列为验收项；validator 检查端口+top conn |
| G-R9 | mapper `vsew[1:0]` 非载荷输入未建模（现有 `DecodedFieldSpec` 只能输出字段） | `rf_dp.v:4764,5170`；2c 只在 idx4 硬编码 cp0 `:3899-3907` | 中 | G1 加 `extra_mapper_inputs`；G5 两 pipe 均接；若 Q5 选择编码进 payload 则改为字段 |
| G-R10 | LUOP 162→178 宽度连锁（Q2）影响生成器 shadow 常量/宏 | `vendor_surgery.py:4411-4414` 硬编码 `[161:0]`；VIQ-recon R3 | 中高 | G0/Q2 冻结后同步 `TOP_SHADOW_BLOCK`/top wires/P2DX 宏；与 2d-A 的 `uisa_defs.v` 同版生成；B1 跑 token 门 |
| G-R11 | `UISA_P2D` 与既有 ifdef 交叉配置（p2donly 未定义 P2B 信号 / include 重复） | `run_p2a.sh:866-875` p2conly 先例；top 3 个 include 块 `:4143/4256/4030` | 中 | 矩阵限定分层 `p2dparallel/switch`（含 P2/P2B/P2C）；若需 p2donly 由 G0 决定并让 P2D 投影自包含；`uisa_defs.v` 加 guard |
| G-R12 | 断言 token/站点命名与 B1 解析器不一致 | 2c 用 `UISA_P2CPAIR/P2CDET`；`run_p2a.sh:466-538` | 中 | §11 A14 先冻结 `UISA_P2DPAIR/P2DDET` 与站点/pipe 字段；G7 validator 校验 FINAL 行 |
| G-R13 | 校验器把 VIQ 当 LSIQ 遗留（create1 sel0 invalid、双口、lsu_frz_clr）而误报/漏报 | `validate_lsiq_generated:4764-4876` 是 LSIQ 专有反向断言 | 中 | 新建独立 `validate_viq_generated`，不要复用 LSIQ 检查；基线值按 VIQ 事实重写 |
| G-R14 | `--queue all` 过渡期漂移或 emit 覆盖非 VIQ 文件 | main 分支 `:5035-5061`；`ALL_GENERATED_FILES` 不含 viq | 低中 | G7 设计文件集合/探测策略；`--emit` 默认只写 VIQ + 共享 6 文件（含 pipe_entry/top），不写 aiq0/1/lsiq（保持沉默/不变） |
