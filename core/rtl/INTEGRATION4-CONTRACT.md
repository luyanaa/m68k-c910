# INTEGRATION4 契约：Pass 2c pipe3/pipe4（LSIQ 双发射口）控制面 cutover

状态：**✅ 冻结 v1.0（2026-12-30）**。冻结路径：草案 v0.1→v0.5 五轮
（R recon 回填→oracle NO-GO→2c-A/2c-G 前置闭合→oracle 复审
FREEZE-WITH-AMENDMENTS→修订全落）→ shadow 回归 5/5 PASS 全零
（hello_world 3992/ISA_IMAC 4387/csr 103/ISA_AMO 23550/ISA_BARRIER 9078
valid，error_count=0 violations=0，adapter FP 访存改类后行为中性证实）。
本契约条款对 GEN/B1/B2/B3 具约束力；变更需 oracle 复审+契约升版。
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
**不做**：`dst_preg` 物理 tag 路径本身（SC 侧信道已 E15 终裁见 §8，本 pass
保留 legacy 路径并掩蔽比对）；SDIQ（27bit 无 opcode 无 decoder）；pipe6/7；
opcode 字段删除；legacy decoder 删除；LSU 内部行为变更；时序签核。

## 1. 切割面（R lane recon 核对完成 ✅）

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
2. **SC dst_preg 元数据**（**E15 已终裁**）：sc.w/sc.d 的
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
   offset_plus 是机械函数（{sign,offset}+13'h10）——mapper 纯组合生成。
   **oracle 裁决（2026-12-30）否决活位掩蔽**：offset/offset_plus 在裂化
   第一半被 LSU 实际消费（`ct_lsu_ld_ag.v:795-798`），所有 canonical-valid
   行一律精确比对，见 §4。
6. **索引访存的动态偏移**：ldr/str=1 时 offset=0 且实际偏移走 src1 数据
   通路。**oracle 裁决同 §4**：无 ldr/str 条件化掩蔽——索引形式的
   offset=0 本身是 canonical 不变量（§2），照常全比对。

## 2. 载荷布局（**P2CX 编码规则冻结候选**，lane 2c-A 证据闭环，2026-12-30）

**P2CX = 既有 P2BX 84-bit 布局上的编码规则，不新开宽度/不新增独立视图**。
字段位图与 INTEGRATION3 §2 完全一致（uisa_spec PIPE2B_EXEC_FIELDS）：
`op_class[4:0] / function_id[7:0] / ext_func[15:0] / operand_size[3:0] /
result_mode[3:0] / imm[31:0] / imm_kind[1:0] / pc_src[1] / attributes[11:0]`。
完整编码表、派生公式与 coverage matrix 见 `core/rtl/P2CX-ENCODING.md`；
事实源 `core/generator/uisa_spec.py`（FN + ATTR_BITS）+
`core/generated/uisa_defs.v`。
**证据**（lane 2c-A，全部 exit 0）：lanea FULL 181,549 向量零失配；
p2b 穷举 PASS；p2map 穷举 1,581,516 向量零失配；p2cx_coverage
127 行/134 向量零失配。

### 2.1 新增分配（全部在既有命名空间内加法；详见 P2CX-ENCODING.md §1）

| 字段 | 分配 | 说明 |
|---|---|---|
| function_id/LOAD | `LD=0x90`、`LD_EXCL=0x91`、**`LD_FP=0x92`**、**`LD_AMO=0x93`** | FP 标量 load 形式；AMO load-half piece（atomic-half 标记） |
| function_id/STORE_ADDR | `ST=0xA0`、`ST_EXCL=0xA1`、**`ST_FP=0xA2`**、**`ST_AMO=0xA3`** | FP 标量 store 形式；AMO store-half piece（atomic-half 标记） |
| attributes[10] | **INDEXED** | custom-0 索引 load/store 标记 → pipe3 `inst_ldr` / pipe4 `inst_str` |
| attributes[11] | **COMP_SP** | 压缩栈指针访存标记（c.*sp）→ `lsfifo=0` |
| ext_func[1:0]（LOAD/STORE_ADDR） | **shift 指数** | legacy `shift = 4'b0001 << ext_func[1:0]`；索引形式=`op[26:25]`，其余=0 |
| ext_func[1:0]（BARRIER/SFENCE） | **inst_mode** | rs1/rs2 零检测映射（00/01/10/11） |
| ext_func[10:0]（BARRIER/CACHEOP/DRAIN） | 既有 B8 不变 | `opcode[25:15]` raw；`[10:5]`=cache 子操作、`[4:0]`=rs1 字段 |
| imm[11:0]（全部 LOAD/STORE_ADDR） | **最终 decoder offset** | 索引/atomic 形式为 0；**禁止 offset/shift 域复用**（旧索引 `.imm=shift` 冲突消除） |
| imm（BARRIER/FENCE） | **raw `op[31:20]`** | 冻结约定：`fence_mode_sel` 由 `imm[7,5,3,1]` 重算；decoder offset 固定 0 |
| operand_size（LOAD/STORE_ADDR，含 FP） | **访问宽度 B8/B16/B32/B64** | 低 2 位=legacy `inst_size`；FP memory 不再被强制 B8 |
| result_mode（FP load） | `SEXT` 仅 `flrw/flurw` | 编码 legacy `sign_extend=1` quirk；其它 FP load 为 NONE |
| attributes[4]/[5]/[8] | 既有 AQ/RL、CACHE_SHARE/FLUSH/MMU 不变 | — |

### 2.2 六项 oracle Q1 语义缺口关闭对照

1. **FP memory 非 stub**：flh/flw/fld、fsh/fsw/fsd、c.fld/c.fsd/c.fldsp/
   c.fsdsp、flrw/flrd/flurw/flurd/fsrw/fsrd/fsurw/fsurd 均编码为
   `LOAD/LD_FP` 或 `STORE_ADDR/ST_FP`，宽度入 `operand_size`、offset 入
   `imm[11:0]`、shift 入 `ext_func[1:0]`、ur 入 `attributes[6]`、
   `flrw/flurw` 的 sign_extend=1 quirk 入 `result_mode=SEXT`。
2. **索引 shift 与普通 offset 冲突**：shift 移至 `ext_func[1:0]`；所有
   memory form `imm[11:0]` 均为最终 offset；索引形式 `imm=0` 并由
   `attributes[10]` 标记 `inst_ldr/inst_str`（`attributes[6]` 仍为 ur）。
3. **压缩 SP lsfifo**：c.lwsp/c.ldsp/c.fldsp/c.swsp/c.sdsp/c.fsdsp 置
   `attributes[11]=COMP_SP`，mapper 据此输出 `lsfifo=0`（普通压缩为 1）。
4. **AMO 裂化半片身份**：ROLE_AMO_LOAD→`LD_AMO`、ROLE_AMO_STORE→`ST_AMO`
   （显式 atomic-half 标记；aq=rl=0 仍与普通 LD/ST 可区分，禁止 imm_kind
   代用）；LR/SC 仍 `LD_EXCL`/`ST_EXCL`；fence 片→`BARRIER/FENCE`、
   trailer→`BARRIER/DRAIN`。piece→pipe 表见 P2CX-ENCODING.md §3。
5. **SFENCE.VMA inst_mode**：`ext_func[1:0]` 直接编码 rs1/rs2 零检测结果。
6. **imm 补齐与约定**：FP memory 的 imm 已填；FENCE imm 保持 raw
   `op[31:20]`；cache/sync 由 `ext_func[10:0]` 完备承载，且 **pipe4
   `inst_size`/`inst_mode` 对 cache 行由 ext_func 子操作表派生，不是取自
   `operand_size`（BARRIER 的 operand_size 恒 B8）**。

### 2.3 84-bit 表达式结论

未发现 84-bit 无法表达的 LSU 载荷需求；SC 的 `icc/inst_mode/fence_mode`
为物理 `dst_preg` 侧信道，按 §8 E15 保留 legacy、detector 掩蔽，不构成
canonical 编码缺口。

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
      （`lsiq_entry_issue_en[11:0]` 存在但为全类型 ready 别名
      `= lsiq_entry_ready`（`is_lsiq:2327`，声明 `:1004`），**不是**
      issue-mux 选择器——mux 必须用 per-pipe 信号）；
      互斥断言 `pipe3_bypass_en && pipe4_bypass_en == 0`。
- pairing 证据格式沿用 `UISA_P2CPAIR FINAL site=<name> count=<n> errors=<n>`。
- **lsu_frz_clr replay 闭合义务**（oracle 复审，B1 硬约束——与 §6 强制专项
  互引）：entry 导出 `lsu_frz_clr` 或 entry 内直接计算 replay_ev；per-pipe
  replay 计数含 lsu-wakeup/bar 路径；细则冻结于 §6 末两条。

## 4. 等价语义（oracle Q3/Q4/Q7 裁决落文，2026-12-30）

**总原则（oracle 裁决）**：canonical 扩展后默认**全比对**——pipe3 全部 11
路/pipe4 全部 18 路输出在每个 canonical-valid 行上逐位比对；除 §8 SC 三
字段外**不做**额外活位掩蔽。原草案的 offset/offset_plus 死位掩蔽提案**否决**——
oracle Q7-2：offset_plus 在裂化第一半被 LSU 实际消费（`ct_lsu_ld_ag.v:795-798`），
mapper 必须精确复现 offset 与 `offset_plus = {offset[11],offset[11:0]}+13'h10`
（含索引/atomic 的确定值）；除非提供 LSU 消费者行级死位证据，否则一律比对。

1. **SC 掩蔽谓词精确化**（oracle Q3-1）：掩蔽条件 = **legacy 派生**
   `legacy_atomic && (legacy_inst_type == 2'b01)`（SC 行 atomic=1/type=01；
   AMO store-half atomic=1/type=00 不命中；fence.i/sfence atomic=0/type=01
   不命中——谓词不得用 mapper 输出派生，不得只用 atomic，否则掩盖
   AMO 行 mapper 缺陷）。
2. **X 安全不退让**（oracle Q3-2）：p4map 对 SC 掩蔽三字段必须输出**确定性
   已知值**（如 0）；detector unknown-payload/X 检查覆盖全部总线——掩蔽
   仅排除三字段的不等比对项并单独计数。
3. **掩蔽盲区补偿**（oracle Q3-4）——mutation 矩阵强制覆盖：
   (a) SC **未掩蔽**输出（atomic/st/type/size/offset/offset_plus/shift/
       lsfifo/mmu_req/sync_fence/off_0_extend/inst_fls/inst_str）翻转 →
       detector 必须报错；
   (b) SC 掩蔽三字段翻转 → detector 不报错但 masked 计数递增，且 final
       经 switch guard 保持 legacy；
   (c) SC mux guard/谓词翻转 → 定向测试/断言必须失败；
   (d) 近邻行（AMO store atomic=1/type=00、fence.i/sfence atomic=0/type=01）
       三字段翻转 → detector 必须报错（证明掩蔽不过宽）。
4. **cp0 依赖**：FENCE/FENCE_I/SFENCE 行比对隐含 cp0 依赖（legacy 已含）；
   穷举覆盖全部 8 组合（§6）。
5. **接受分歧表**（oracle Q4 增补，2b §12.3 先例的 2c 版）：
   fs=0 FP 访存行、cskyee=0 定制索引/cache/sync 行、VECTOR/UNSUPPORTED
   访存行（ID 禁用 vector decode `ct_idu_id_decd.v:794` 而 adapter 在
   vill=0 时仍分类 legal `ct_idu_uop_rv64.v:1626-1661`）、非法 funct3/top5
   行——canonical-ILLEGAL vs legacy-defined 分歧逐条列表，mapper 必须
   type_viol + 安全零输出。**分歧行表枚举义务**：B2 穷举 harness 必须
   生成逐行分歧表（opcode/上下文/legacy 值/mapper 值）作为 FINAL 证据
   附件，不接受仅类别描述。
6. dst_vld 掩蔽语义（2b §14 先例）不适用本 pass 形态——pipe3/4 无 ALU 式
   条件写回；对应消隐需求由 SC 谓词与接受分歧表覆盖。

## 5. 双 mapper + 双 detector（oracle Q2/Q3 裁决落文）

### p3map / p4map 端口冻结

```
module ct_idu_uop_p3map(
  input  [83:0] p2cx,          // canonical payload view (§2)
  output        atomic,        output        sign_extend,
  output [1:0]  inst_type,     output [1:0]  inst_size,
  output        inst_fls,      output        lsfifo,
  output        off_0_extend,  output        inst_ldr,
  output [11:0] offset,        output [12:0] offset_plus,
  output [3:0]  shift,
  output        type_viol
);
module ct_idu_uop_p4map(
  input  [83:0] p2cx,
  input         cp0_lsu_fencerw_broad_dis,   // live combinational inputs (oracle Q2)
  input         cp0_lsu_fencei_broad_dis,
  input         cp0_lsu_tlb_broad_dis,
  output        atomic,        output        st,
  output [1:0]  inst_type,     output [1:0]  inst_size,
  output [3:0]  fence_mode,    output        icc,
  output        inst_flush,    output [1:0]  inst_mode,
  output        inst_share,    output        mmu_req,
  output        inst_fls,      output        inst_str,
  output        lsfifo,        output        off_0_extend,
  output [11:0] offset,        output [12:0] offset_plus,
  output [3:0]  shift,         output        sync_fence,
  output        type_viol
);
```

- cp0 输入为**活组合输入**（oracle Q2：禁快照；同拍同线网无竞态）；
  p3map 无 cp0/无 expt 类输入。
- SC 掩蔽三字段（icc/inst_mode/fence_mode）在 `atomic && type==01` 时
  输出**确定性 0**（oracle Q3-2）。
- 跨 pipe 不可达类 → type_viol + 安全零输出（2b 先例）。
- 模块级 4 态检查（iverilog X 检查）+ detector unknown-payload 检查沿用。

### p3det / p4det 端口冻结（oracle 复审修订：显式端口声明）

```
module ct_idu_uop_p3det(
  input         clk,           input         cpurst_b,
  input         flush,         input         issue_vld,
  // 11 output fields x 3 buses (legacy / uop / final), field order = §1 pipe3 table
  input  legacy_atomic,   input  uop_atomic,   input  final_atomic,
  input  legacy_sign_extend, input uop_sign_extend, input final_sign_extend,
  input [1:0] legacy_inst_type, input [1:0] uop_inst_type, input [1:0] final_inst_type,
  input [1:0] legacy_inst_size, input [1:0] uop_inst_size, input [1:0] final_inst_size,
  input  legacy_inst_fls,  input  uop_inst_fls,  input  final_inst_fls,
  input  legacy_lsfifo,    input  uop_lsfifo,    input  final_lsfifo,
  input  legacy_off_0_extend, input uop_off_0_extend, input final_off_0_extend,
  input  legacy_inst_ldr,  input  uop_inst_ldr,  input  final_inst_ldr,
  input [11:0] legacy_offset, input [11:0] uop_offset, input [11:0] final_offset,
  input [12:0] legacy_offset_plus, input [12:0] uop_offset_plus, input [12:0] final_offset_plus,
  input [3:0] legacy_shift,  input [3:0] uop_shift,  input [3:0] final_shift,
  input         type_viol,      // from p3map
  output [31:0] compare_count,  output [31:0] error_count,
  output [31:0] type_viol_count, output [31:0] masked_count
);
module ct_idu_uop_p4det(
  // same skeleton, 18 fields per §1 pipe4 table;
  // PLUS predicate derivation inputs (legacy domain):
  input         legacy_atomic_pred,    // duplicate of legacy_atomic, dedicated predicate feed
  input  [1:0]  legacy_inst_type_pred  // SC mask/guard predicate source
);
```
端口声明为示意骨架——逐字段三总线命名 `<legacy|uop|final>_<field>` 机械
生成，字段序与 §1 表一致；最终位宽/排序以 B2 实现冻结为准，生成器
field-table 驱动。

- strobe = `ctrl_rf_pipe3_inst_vld`/`ctrl_rf_pipe4_inst_vld`（含 launch-fail
  尝试，不得收紧为 pipedown）；flush 组合掩蔽**不复位计数器**；
- **掩蔽谓词输入为 p4det 专属**（p3 无 SC 掩蔽）；谓词在 detector 内部
  计算 `legacy_atomic_pred && legacy_inst_type_pred==2'b01`，不依赖
  mapper/uop 总线；
- **计数语义冻结**：`compare_count` = strobe 有效拍数；`masked_count` =
  掩蔽生效拍内被掩蔽的字段比对项数（SC 拍 = 3，否则 0，逐拍累加）；
  `type_viol_count` = type_viol 有效且未因掩蔽/flush 消隐的拍数；
  `error_count` = 全部不等比对项数累加；
- FINAL 行格式 `UISA_P2CDET FINAL pipe=<3|4> compares=<n> errors=<n>
  type_viol=<n> masked=<n>`；多实例聚合 SUM（2a 先例）；
- SC guard 断言（oracle Q3-3）：switch 模式下掩蔽谓词命中时 final 三字段
  必须等于 legacy——detector 内永久断言，违例计 error（不依赖 cmp_en）；
- X 检查覆盖全部总线（含掩蔽字段——掩蔽仅豁免不等比对，不豁免 X 检查）。
mux 在 detector 比对点上游、RF decoder 输出边界；switch 构建 mux 切 µop
路径；**SC 情形 mux 保持 legacy（§8b 硬约束）**。

## 6. 证明架构（oracle Q4 裁决：因式分解穷举 0.49M 计数表冻结）

**证明目标**：`mapper ∘ adapter == legacy decoder` 在因式分解 opcode/
canonical 域上成立 + mapper-universe 安全。设施：例化 `ct_idu_uop_rv64`
（slot_role/slot_length/fs/cskyee）喂 p3map/p4map；opcode（+dst_preg/cp0）
喂 legacy decoder；比对函数与 p3det/p4det **同源单表**。
上下文：`fs∈{0,3}`、`cskyee∈{0,1}`、slot_length 由 opcode low2 派生；
非读取位经 2b §9-4 读集/invariance 方法覆盖。另跑 mapper-universe fuzz
（任意 84-bit payload × cp0 8 组合）：确定性已知输出、无 X/latch、
valid 行全分类、default type_viol+安全零。

### pipe3 因式分解（≈200k 比对）

| 域 | 因子 | 计数 |
|---|---|---:|
| P3-C 压缩 | low16 全三象限（low2≠11）49,152 × fs 2 | 98,304 |
| P3-L 基本 load(0000011) | funct3 8 × imm12 4096 | 32,768 |
| P3-FP(0000111) | funct3 8 × imm12 4096 × fs 2 | 65,536 |
| P3-IDX(0001011) | funct3{100,110} 2 × top5 32 × shift 4 × cskyee 2 × fs 2 | 1,024 |
| P3-AMO(0101111) | funct3 2 × funct5 32 × aq/rl 4 × rs2 零/非零 2 × roles 5 | 2,560 |
| P3-OTHER | opcode low7 代表扫描 | 128 |

### pipe4 因式分解（≈289k 比对）

| 域 | 因子 | 计数 |
|---|---|---:|
| P4-C 压缩 | low16 49,152 × fs 2 | 98,304 |
| P4-ST(0100011) | funct3 8 × imm12 4096 | 32,768 |
| P4-FPST(0100111) | funct3 8 × imm12 4096 × fs 2 | 65,536 |
| P4-IDX(0001011) | funct3{101,111} 2 × top5 32 × shift 4 × cskyee 2 × fs 2 | 1,024 |
| P4-AMO(0101111) | funct3 2 × funct5 32 × aq/rl 4 × roles 5 | 1,280 |
| P4-FENCE(0001111) | fence: imm12 4096 × cp0 8 × roles 2 =65,536 + fence.i: cp0 8 × roles 2 =16 + 非法 funct3 代表 6 × cp0 8 × roles 2 =96 | 65,648 |
| P4-CACHE/SYNC(0001011 f3=000) | ext_func/op[25:15] 2^11 × cp0 8 =16,384 + top/rd 非法边界代表 64 | ≈16,448 |
| P4-SFENCE.VMA | rs1/rs2 域 2^10 × cp0 8 =8,192 + rd/非法代表 8 | ≈8,200 |
| P4-OTHER | opcode low7 代表扫描 | 128 |
| P4-SC dst_preg | {sc.w,sc.d} 2 × 2^7 dst_preg × roles 2 | 512 |

合计（边界代表显式化后精确值）：pipe3 ≈200,320 + pipe4 ≈289,848
= **490,168 ≈0.49M** adapter→mapper↔legacy 比对 + 1–2M mapper-universe fuzz
+ invariance/perturbation 扫描。

### 强制专项（oracle Q4 裁决）

- **接受分歧表**（§4-5）逐行验证：mapper type_viol+安全零；legacy x/定义行
  不参与比对。
- **SC/dst_preg**：2^7 扫描两种 SC 形式；未掩蔽输出相等断言；掩蔽谓词
  断言；switch guard 对全部 128 tag 保持 legacy。
- **mutation 矩阵**：活位翻转报错；文档化死/掩蔽位翻转不报错；cp0 翻转
  在 fence 行报错（证 mapper 未忽略 cp0）；SC mux guard 翻转 → 定向失败；
  offset_plus/索引 shift/压缩栈 lsfifo 翻转必须报错。
- **P2B 回归**：跑 p0map/p1map 穷举证明 P2CX 新编码不与既有分类冲突
  （lane 2c-A 已一次性执行，B2 每轮重跑）。
- **payload 稳定性断言**（oracle Q6-2）：`vld && !x_create_dp_en` 期间
  payload 稳定；issue 读出 payload == 选中 entry payload（per-pipe 选择器）；
  create 时 `x_create_dp_en → p2c == (create_sel ? create1 : create0)`。
- **bypass 配对断言**（oracle 复审增补，B1 硬约束）：
  (i) `dp_lsiq_bypass_p2c == ungated create0 sibling 投影`（同源同拍比对）；
  (ii) per-pipe bypass issue 读检查：`bypass_empty && pipeN_bypass_en →
      issue 载荷 == bypass 载荷`；
  (iii) 互斥 `pipe3_bypass_en && pipe4_bypass_en == 0`；
  (iv) 双 create 同拍 + 双 issue 同拍定向场景计入 B3 覆盖。
- **lsu_frz_clr replay 证据闭合**（oracle Q6/复审修订，B1 硬约束）：
  entry 内导出 `lsu_frz_clr`（或在 entry 内直接计算 `replay_ev`），
  纳入 replay_ev 与 hold 条件；replay 计数按 pipe3/pipe4 分站
  （含 lsu-wakeup/bar 路径独立计数）；B3 定向强制各 LSU 子状态
  （bar_check/no_spec_check/lq_full/sq_full/rb_full/wait_old/wait_fence/
  tlb_busy）冻结后再发射场景——含 bar entry；全部新计数器 >0
  或逐条文档化不可达理由。

## 7. 矩阵与 trace（沿用设施）

- run_p2a 矩阵扩展 p2c 构建类型（`UISA_P2C(+SWITCH)`），沿用三向 tracecmp、
  workload parity、driver_audit 全部已固化防线。
- **定向压力用例清单（与 §10 B3 合一冻结）**：load/store 密集混合、
  AMO 全族、fence/cache 操作、**SC 成败写回（含 tag 路径）**、
  **非对齐裂化两半**、**LSU 子状态 replay 含 bar entry**、
  **双 create 同拍 + 双 issue 同拍**、**AMO/fence/cache/store 混合排序**
  （floor suite 已有 cache_op/ISA_AMO/ISA_BARRIER——评估覆盖缺口后补建）。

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
  icc/inst_mode/fence_mode 三路 mux 的选择条件必须排除 SC 情形保持 legacy
  通路，**排除谓词为 legacy 域派生** `legacy_atomic &&
  legacy_inst_type == 2'b01`（§4-1 同谓词——禁止用 mux 后/mapper 输出
  派生，否则互为循环依赖）。此约束列入 B1 验收与 mutation 测试面。
- pipe3 `inst_code` 无 opcode 出口；pipe4 `inst_code` 仍被 `ct_lsu_st_ag`
  用于 `st_ag_mt_value`（mtval，`st_ag.v:1197-1201`）——沿用 2b §8 的
  mtval 冻结残留先例（opcode 直喂保留）。
- 其他 pipe 的 opcode 残留沿用 2b §8。

## 9. 冻结前置条件（oracle 复审后终版，2026-12-30）

1. ~~R lane LSIQ 传输结构 recon~~ **✅ 完成**
   （`doc/arch/recon/lsiq-transport-recon.md`；§3/§8 回填）。
2. ~~canonical 扩展 lane（2c-A）~~ **✅ 完成**：P2CX 编码规则（同 84-bit
   布局）落 uisa_spec + adapter + golden；证据 lanea FULL 181,549 零失配、
   p2b/p2map 穷举双 PASS、p2cx_coverage 127 行/134 向量零失配。
   交付：`core/rtl/P2CX-ENCODING.md`、`core/rtl/P2CX-COVERAGE.md`、
   `core/rtl/P2CX-REPORT.md`。
3. ~~GEN 可行性 lane（2c-G）~~ **✅ 完成**：115/115 锚点核验零缺失、
   九项新能力全部 feasible、dual 12:1 mux PoC iverilog 仿真通过、
   --check 8 文件 byte-identical；同布局下 is_pipe_entry 无第三 sibling
   确认。交付：`core/generator/LSIQ-GEN-FEASIBILITY.md`。
4. ~~本契约 §2/§4/§5/§6 修订落文~~ **✅ 完成**（v0.4/v0.5 两轮）。
5. ~~shadow monitor 回归~~ **✅ 完成（2026-12-30）**：5/5 PASS，
   error_count=0 violations=0 全例（hello_world total_valid=3992 /
   ISA_IMAC 4387 / csr 103 / ISA_AMO 23550 / ISA_BARRIER 9078；
   日志 `ci/shadow/logs/*.sim.log`）。adapter FP 访存改类后监视器行为
   中性证实，无需豁免映射表。
6. oracle 复审 verdict FREEZE-WITH-AMENDMENTS 已取得（2026-12-30）；
   第 5 项闭合即冻结，无需第三轮评审（修订全部为文本精确化，
   oracle 复审原文明示 "no further recon or architecture change needed"）。

## 10. lane 划分（oracle 裁决后修订）

- ~~**R lane**~~ ✅ 完成（`doc/arch/recon/lsiq-transport-recon.md`）。
- ~~**2c-A canonical 扩展 lane**~~ ✅ 完成（`core/rtl/P2CX-ENCODING.md`）。
- ~~**2c-G GEN 可行性 lane**~~ ✅ 完成（`core/generator/LSIQ-GEN-FEASIBILITY.md`）。
- **GEN lane**（冻结后）：生成器 LSIQ 扩展实施（九项新能力）。
- **B1 结构 lane**：LSIQ 载荷传输（生成器应用 + pairing 证据）+
  SC override 实施（§8b，与 B2 共担）。
- **B2 译码面 lane**：p3map/p4map + p3det/p4det + 0.49M 因式分解穷举 +
  mutation + SC guard 断言。
- **B3 验证 lane**：定向覆盖（SC/裂化两半/LSU 子状态 replay 含 bar/
  双 create 双 issue/AMO-fence-cache-store 序）+ 矩阵扩展 + trace 比对。
依赖：R ✅ → 2c-A ✅ + 2c-G ✅ → oracle 复审 ✅ → shadow 回归（§9-5）→ 冻结 → GEN 首件 → B1/B2 并行 → B3 收口。
