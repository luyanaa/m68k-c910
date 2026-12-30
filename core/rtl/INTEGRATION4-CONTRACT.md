# INTEGRATION4 契约：Pass 2c pipe3/pipe4（LSIQ 双发射口）控制面 cutover

状态：**草案 v0.3（2026-12-30）**，未冻结。v0.3：oracle 初审 NO-GO 修订——
§1.1 cp0/SC 文本修正、§1.1-4 piece-role 冻结表、§3 增补四偏差、
§9/§10 前置条件与 lane 重构。§2/§4/§5/§6 修订待 2c-A/2c-G 返回。冻结前置条件见 §9。
本契约格式沿用 INTEGRATION2/3 模板。Pass 2a（pipe2）与 2b（pipe0+1）均已
signoff（tag `pass2a-phase1-signoff`、`pass2b-signoff`），其 oracle 先例
全部适用，不重复抄写，引用 `INTEGRATION2-CONTRACT.md` §7 与
`INTEGRATION3-CONTRACT.md` §12–14。

## 0. 范围声明

**做**：pipe3/pipe4 的 RF 重译码输出面（atomic/st/inst_type/inst_size/offset/
shift/sign_extend/fls/ldr/str/lsfifo/off_0_extend/fence_mode/icc/inst_mode/
inst_flush/inst_share/mmu_req/sync_fence 等 LSU 控制载荷）从 opcode 依赖切换为
canonical 载荷供给；双模式构建；LSIQ 载荷传输 + 双 mapper + 双 detector；
穷举/变异/矩阵/trace 证据链。
**不做**：`dst_preg` 物理 tag 路径本身（SC 元数据歧义见 §8，本 pass 保留
legacy 路径并文档化）；SDIQ（27bit 无 opcode 无 decoder）；pipe6/7；
opcode 字段删除；legacy decoder 删除；LSU 内部行为变更；时序签核。

## 1. 切割面（待 R lane 侦察核对后冻结）

### pipe3（load 地址路径，LSU ld_ag）

| 输出 | 宽度 | 性质 |
|---|---|---|
| atomic | 1 | 控制（LR/AMO load-half 判别） |
| sign_extend | 1 | 控制 |
| inst_type | 2 | 控制（ld/lr/ldamo 三分） |
| inst_size | 2 | 控制（B/H/W/D） |
| inst_fls | 1 | 控制（浮点 load） |
| lsfifo | 1 | 控制（prefetch/fifo 路径使能） |
| off_0_extend | 1 | 控制（lur*/flur* 索引高位清零） |
| inst_ldr | 1 | 控制（索引 load 动态偏移） |
| offset | 12 | **数据**（立即数偏移，非纯控制） |
| offset_plus | 13 | **数据**（offset 加 16 裂化第二半） |
| shift | 4 | 控制（one-hot 偏移移位选择） |

### pipe4（store/atomic/fence/cache 路径，LSU st_ag）

| 输出 | 宽度 | 性质 |
|---|---|---|
| atomic | 1 | 控制（SC/AMO store-half） |
| st | 1 | 控制 |
| inst_type | 2 | 控制（st/sc-fence/dcache/l2cache 四分） |
| inst_size | 2 | 控制/子操作选择复用 |
| fence_mode | 4 | 控制（含 SC dst_preg 重载——§8 歧义） |
| icc | 1 | 控制（cache/TLB 维护类） |
| inst_flush | 1 | 控制（sync.i/sync.is） |
| inst_mode | 2 | 控制（sfence rs1/rs2 零检测/cache 子类） |
| inst_share | 1 | 控制（**cp0 广播禁止输入依赖**——§1.1） |
| mmu_req | 1 | 控制（store 侧翻译请求） |
| inst_fls | 1 | 控制 |
| inst_str | 1 | 控制（索引 store 动态偏移） |
| lsfifo | 1 | 控制 |
| off_0_extend | 1 | 控制 |
| offset | 12 | **数据** |
| offset_plus | 13 | **数据** |
| shift | 4 | 控制 |
| sync_fence | 1 | 控制 |

### 1.1 新增复杂性（相对 2a/2b 的增量挑战，冻结时必须逐条处置）

1. **cp0 广播输入依赖**（oracle Q2 裁决，2026-12-30）：`inst_share` 依赖
   `cp0_lsu_fencerw_broad_dis`/`cp0_lsu_fencei_broad_dis`/`cp0_lsu_tlb_broad_dis`
   运行时配置位。**cp0 位不进载荷、不做打包时快照**——它们是 RF 边界同拍
   组合输入：p4map 接受 3 路活 cp0 输入并复刻组合逻辑
   `inst_share = f(canonical 操作意图, cp0)`。无新竞态：legacy decoder 与
   mapper 同为 RF 边界组合逻辑、同拍见同一组活线网；CP0 写穿越中也不分裂。
   detector 无需独立 cp0 端口（比对的 legacy 本身已含 cp0 依赖）。
   穷举证明必须对受影响行（FENCE/FENCE_I/SFENCE）覆盖**全部 8 种 cp0 组合**。
   ⚠ 修正：cp0 输入是一类**新的** mapper 输入，pipe0 expt_vld 先例不成立
   （pipe3/4 无 expt 等价物——R recon C12 确认）。
2. **SC dst_preg 元数据**（recon §8.3c-1，**E15 已终裁**）：sc.w/sc.d 的
   icc/inst_mode/fence_mode 取自物理分配 tag 位——**有意的物理 tag 侧信道
   传输**（非陈迹非误用；LSU/wmb 重拼用于 SC 写回，详见 §8）。处置见 §8/§8b。
3. **fence/cache/sync 复合子操作编码**：pipe4 无单一 op 选择器，操作语义
   分布在 icc+type+size+mode+share+fence_mode+sync_fence 七字段联合编码。
   mapper 表必须按操作逐行穷举（recon §5.2/5.3 已是逐行表格——直接作为
   mapper 表事实源）。
4. **AMO 双半裂化与 piece-role 映射表**（oracle Q7-1 裁决，冻结）：

   | piece 角色 | 目标 pipe | canonical 标记需求 |
   |---|---|---|
   | LR piece | pipe3 | LD_EXCL function_id（已有） |
   | AMO load-half | pipe3 | **新增 atomic-half 标记**（lane A 分配） |
   | AMO store-half | pipe4 | **新增 atomic-half 标记**（同上） |
   | SC piece | pipe4 | ST_EXCL function_id（已有） |
   | AMO ALU piece | pipe0/1 | 2c 范围外（2b 已覆盖） |
   | fence pieces（`32'h0ff0000f`） | pipe4 | bar 路径（`ct_idu_ir_decd.v:494` decd_bar 匹配 fence 行） |
   | fence-expander trailer（`01b0000b`） | pipe4 | DRAIN |

   aq=rl=0 时 AMO store-half 与普通 store 不可分（oracle Q1-4）——**canonical
   atomic-half 标记是冻结前置**（lane A）；不允许用 imm_kind 作代理。
5. **offset/offset_plus 是数据不是控制**：canonical imm 承载 offset；
   offset_plus 是机械函数（{sign,offset}+13'h10）——mapper 可纯组合生成，
   但 detector 活位判定需 LSU 消费者语义（哪些操作消费 offset）。
6. **索引访存的动态偏移**：ldr/str=1 时 offset=0 且实际偏移走 src1 数据
   通路——offset 活位掩蔽必须条件化于 ldr/str。

## 2. 载荷布局（待冻结）

候选：复用 P2BX 84-bit superset（op_class/function_id/ext_func/operand_size/
result_mode/imm/imm_kind/pc_src/attributes）——2b 裁决的「单共享 superset」
先例直接适用；LOAD/STORE_ADDR/STORE_DATA/ATOMIC/BARRIER op_class 与
function_id 命名空间已定义（uisa_spec）。**冻结前需核对**：
LSU 侧是否有 P2BX 84bit 表达不了的载荷需求（候选缺口：T-Head 索引访存
shift 编码、cache 子操作分类——预计落入 attributes/ext_func，待 GEN lane
核对后冻结宽度，不排除 P2CX 独立视图）。

## 3. 传输契约（R lane recon 回填，2026-12-30；事实源 `doc/arch/recon/lsiq-transport-recon.md`）

- 沿用 Pass 2a/2b 先例全部条款（sibling 载荷、生命周期同构、DO-NOT-EDIT、
  幂等 --check、default 净表逐位一致硬门）。
- **LSIQ 结构事实（R recon 终稿）**：
  - 单队列 **12 entry × 163 bit**（`ct_idu_is_lsiq.v:1386,1092`；
    `ct_idu_is_lsiq_entry.v:435,187,225`）；单 OPCODE 字段 [31:0]，无 per-pipe opcode。
  - **双 create 口**：create0 低址向高分配、create1 高址向低分配，同拍可双创建
    （`is_lsiq.v:1488-1568`）；dispatch 4→2 mux 选择信号
    `ctrl_dp_is_dis_lsiq_create0/1_sel`（`is_dp.v:5913-5977`）；
    **create1 sel==0 为 invalid x**（与 AIQ 模板不同——生成器必须按 LSIQ 实况）。
  - **双独立 issue 口**：pipe3 仅发 load（`ready & load`），pipe4 仅发 store/bar
    （`ready & (store|bar)`），同拍可发**不同** entry；同类型内 agevec 最老优先
    （`entry:1309-1320`）；同一 entry 不可双发（上游 load/store/bar 互斥）。
    两套独立 **12:1 one-hot read mux**（`is_lsiq.v:2393-2492`）。
  - **无 `lsiq_xx_issue_en`**：RF valid strobe = `ctrl_rf_pipe3_inst_vld`/
    `ctrl_rf_pipe4_inst_vld`（`rf_ctrl:917-927,934-942`，含 launch-fail 尝试，
    flush 清）——detector strobe 沿用 2a/2b 先例接此二信号。
  - **双 RF staging**：163-bit 整字经 `rf_pipe3_data`/`rf_pipe4_data` 分别寄存
    （`rf_dp:1057,1063,3237-3253,3466-3479`）；decoder 组合输出**无独立输出
    寄存器**——mux/detector 插入点 = decoder 输出至 LSU 的组合边界（同 2b）。
  - **无 expt_vld 等价物**：pipe3 输入仅 opcode；pipe4 输入 = opcode +
    `dst_preg[6:0]` + 3 路 cp0 广播位。pipe3/4 default 输出 x。
  - **dst_preg 路径**：`rtu_idu_alloc_preg`（`ir_dp:1484-1488`）→ IS_DST_PREG=84
    → LSIQ_DST_PREG=50 → entry[50:44]（独立 create_preg_clk）→
    `pipe4_decd_dst_preg`（`rf_dp:3598`）。
  - pop 来自 LSU（pop0/pop1 可双弹）；frz_clr = pipe3/4 lch_fail +
    `lsu_idu_wakeup`；entry 另有 LSU 子状态机 `lsu_frz_clr`、spec_fail/bkpt/
    unalign/already_da 等——**replay proxy 仅覆盖 frz_clr/(vld&!vld_with_frz)，
    未含 lsu_frz_clr**（pairing 断言覆盖缺口，B1 设计时处置）。
  - bypass：两 pipe 共享 `dp_lsiq_bypass_data`、按 create0 load/store 分派，
    **仅 create0 可 bypass**。
- **与 AIQ/BIQ 模板的偏差清单**（R recon + oracle Q5/Q7 增补，GEN/B1 必处）：
  双 issue 口+双 12:1 mux；双 RF staging sibling；create 双有效+极性分段+
  create1 sel0 invalid；entry port-list 锚点不同（x_rdy 后是 x_rdy_clr；
  x_vld 后仍有 x_wait_*）；p4map 需 3 路 cp0 输入（p3map 无）；decoded 输出
  11/18 路逐字段 mux 无单一收口；**SC 三字段特殊 mux 约束（§8b）**；
  共享 bypass 按 create0 分派；replay proxy 覆盖缺口。
  **oracle 增补四条**：
  (a) **第二 flush 域** `rtu_yy_xx_flush` 清 LSIQ entry 计数器
      （`is_lsiq:1372-1380`）——生成器 flush 线网/断言必须纳入；
  (b) **bypass 源规则**：`dp_lsiq_bypass_p2c` 必须等于**ungated** create0
      sibling 投影（create0/1 数据输出有 gateclk 门控，bypass 无——
      `is_dp:6006-6007,6060-6061` vs `6115-6170`）；
  (c) **rf_dp 需新增 `ctrl_rf_pipe3/4_inst_vld` 输入端口**（当前不存在）
      + ct_idu_top 从 `idu_lsu_rf_pipe3/4_gateclk_sel` 接线
      （`rf_ctrl:1443-1450`）；
  (d) **配对断言用 per-pipe issue 选择器** `lsiq_pipe3/4_entry_issue_en`
      （不是 `lsiq_entry_issue_en`——该信号不存在）；
      互斥断言 `pipe3_bypass_en && pipe4_bypass_en == 0`。
- pairing 证据格式沿用 `UISA_P2CPAIR FINAL site=<name> count=<n> errors=<n>`。

## 4. 等价语义（consumer-live 掩蔽，沿用 2b §4 先例+增量）

增量待定项（冻结前逐条定义）：
1. offset/offset_plus 活位条件（ldr/str/atomic/索引=0 情形）。
2. fence_mode/icc/inst_mode 在 SC 情形（dst_preg 重载）的比对策略。
3. inst_share 的 cp0 输入依赖性在穷举中的处置（cp0 位作为穷举维度
   或固定典型值+定向变异）。
4. 压缩别名分歧接受表的 2c 版（recon §4.2/5.2 逐行核对后列表）。

## 5. 双 mapper + 双 detector

- p3map/p4map 同源于一张表/spec；p4map 接受 cp0 广播输入（§1.1-1）。
- detector 位置/mux/strobe/flush 语义沿用 2a/2b 先例。
- FINAL 行格式 `UISA_P2CDET FINAL pipe=<3|4> compares=<n> errors=<n>
  type_viol=<n> masked=<n>`。

## 6. 证明架构（因式分解穷举，沿用 2b §6 先例）

- pipe3/4 操作覆盖集远小于 ALU 对（load ~40 类/store ~50 类含 fence/cache），
  但 cp0 输入与 SC 元数据引入新维度——穷举分解方案待 B2 lane 设计、
  冻结时写入本节。

## 7. 矩阵与 trace（沿用设施）

- run_p2a 矩阵扩展 p2c 构建类型（`UISA_P2C(+SWITCH)`），沿用三向 tracecmp、
  workload parity、driver_audit 全部已固化防线。
- 新增定向压力用例：load/store 密集混合、AMO 全族、fence/cache 操作
  （floor suite 已有 cache_op/ISA_AMO/ISA_BARRIER——评估覆盖缺口）。

## 8. opcode 残留清单（本 pass 显式不切）

- `dst_preg` 物理 tag → pipe4 SC 元数据路径：**保留 legacy**（R recon E15
  终裁，2026-12-30）：**这不是陈迹也不是语义重载，而是有意的物理 tag
  侧信道传输**——SC 的 icc/inst_mode/fence_mode 三字段在 LSU 消费端被
  `atomic` 门控屏蔽（语义 dead），但 7-bit tag 位型经 `st_da:951-958` →
  `wmb_entry:994-995` 透传并在 `wmb_entry.v:2087-2089` **重拼**为
  `wmb_entry_preg`，用于 SC 成败结果写回（`wmb.v:4527-4534`/
  `ld_wb.v:579,610-611`）。**detector 在 SC 情形掩蔽三字段并单独计数**
  （语义级不可 canonical 化——物理 tag 是 rename 产物，不属译码面）。
- **§8b switch mux SC 约束（E15 关键推论，B1 硬约束）**：switch 构建的
  mux 在 SC 情形下**不得**替换 legacy dst_preg 派生值——因为该位型是
  写回通路的 live 载体，替换将损坏 SC 写回目标。实现要求：pipe4 的
  icc/inst_mode/fence_mode 三路 mux 的选择条件必须排除 `atomic && type==01`
  （SC）情形保持 legacy 通路。此约束列入 B1 验收与 mutation 测试面。
- pipe3 `inst_code` 无 opcode 出口；pipe4 `inst_code` 仍被 `ct_lsu_st_ag`
  用于 `st_ag_mt_value`（mtval，`st_ag.v:1197-1201`）——沿用 2b §8 的
  mtval 冻结残留先例（opcode 直喂保留）。
- 其他 pipe 的 opcode 残留沿用 2b §8。

## 9. 冻结前置条件（oracle NO-GO 裁定后重构，2026-12-30）

1. ~~R lane LSIQ 传输结构 recon~~ **✅ 已完成**（§3/§8 回填）。
2. **canonical 扩展 lane（2c-A）完成**：pipe3/4 全覆盖的 P2CX 编码规则
   （同 84-bit 布局）落 uisa_spec + adapter + golden；lanea FULL 零失配 +
   p2b mapper 回归证据。oracle Q1 六处语义缺口全部关闭。
3. **GEN 可行性 lane（2c-G）完成**：LSIQ 锚点核对表 + 九项新能力可行性
   裁决 + PoC；同布局前提下 is_pipe_entry 无第三 sibling 的确认。
4. 本契约 §2/§4/§5/§6 修订落文（oracle 修订清单：P2CX 编码表、活位掩蔽表、
   端口冻结、0.49M 因式分解穷举架构）。
5. oracle 复审解除 NO-GO。

## 10. lane 划分（oracle 裁决后修订）

- ~~**R lane**~~ ✅ 完成（`doc/arch/recon/lsiq-transport-recon.md`）。
- **2c-A canonical 扩展 lane**（冻结前置，在飞）：P2CX 编码规则 +
  adapter/golden + 回归证据。
- **2c-G GEN 可行性 lane**（冻结前置，在飞）：锚点核对 + 能力裁决 + PoC。
- **GEN lane**（冻结后）：生成器 LSIQ 扩展实施（九项新能力）。
- **B1 结构 lane**：LSIQ 载荷传输（生成器应用 + pairing 证据）+
  SC override 实施（§8b，与 B2 共担）。
- **B2 译码面 lane**：p3map/p4map + p3det/p4det + 0.49M 因式分解穷举 +
  mutation + SC guard 断言。
- **B3 验证 lane**：定向覆盖（SC/裂化两半/LSU 子状态 replay 含 bar/
  双 create 双 issue/AMO-fence-cache-store 序）+ 矩阵扩展 + trace 比对。
依赖：R ✅ → 2c-A + 2c-G → oracle 复审冻结 → GEN 首件 → B1/B2 并行 → B3 收口。
