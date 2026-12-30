# Pass 2c / lane B2 报告：pipe3/pipe4 译码面（mapper/detector/穷举/mutation）

状态：**完成**（2026-12-30）。契约 `core/rtl/INTEGRATION4-CONTRACT.md`
v1.0（tag `pass2c-contract-frozen`）冻结约束下实现，未修改冻结契约、
vendored RTL、generator（GEN lane scope）与 adapter/golden（2c-A scope）。
编码事实源：`core/rtl/P2CX-ENCODING.md`；legacy 语义事实源：
`doc/arch/recon/rf-pipe-decoder-semantics.md` §4/§5 与
`C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe3_decd.v` /
`ct_idu_rf_pipe4_decd.v`。

## 0. 交付物

| 文件 | 说明 |
|---|---|
| `core/rtl/ct_idu_uop_p3map.v` | pipe3 纯组合 mapper（冻结端口；11 输出 + type_viol） |
| `core/rtl/ct_idu_uop_p4map.v` | pipe4 纯组合 mapper（冻结端口；18 输出 + 3 cp0 活输入 + type_viol） |
| `core/rtl/ct_idu_uop_p3det.v` | pipe3 detector（11 字段 ×3 总线；FINAL 行） |
| `core/rtl/ct_idu_uop_p4det.v` | pipe4 detector（18 字段 ×3 总线；SC 掩蔽/守卫；FINAL 行） |
| `core/tb/run_p2c_gen.py` | 因式分解向量生成器（精确 490,168 主体 + 16,384 extra 分歧扫描） |
| `core/tb/tb_p2c_exhaustive.v` | 因式分解穷举比对 testbench（共享 `p2c_checks.vh` 单表） |
| `core/tb/p2c_checks.vh` | proof 比对表/分类表（与 detector 同源语义） |
| `core/tb/run_p2c_exhaustive.sh` | 穷举 + invariance + mapper-universe fuzz + 分歧行表聚合 |
| `core/tb/tb_p2c_invariance.v` | 2b §9-4 读集/非读取位 invariance 扫描 |
| `core/tb/tb_p2c_fuzz.v` | mapper-universe 模糊（139,264 payload / 1,253,376 checks） |
| `core/tb/tb_p2c_det_mutation.v` | detector 直接总线变异矩阵（285 cases） |
| `core/tb/tb_p2c_payload_mutation.v` | adapter→mapper→legacy→detector payload/cp0 变异（22 cases） |
| `core/tb/run_p2c_mutation.sh` | mutation 矩阵入口 |
| `core/rtl/P2C-B2-REPORT.md` | 本报告 |

## 1. Mapper 推导（逐字段）

所有输出在 `always @*` 中先赋确定默认 0、`type_viol=1`；仅匹配目标
`op_class + function_id`（pipe4 BARRIER cache/sync 额外查子操作表）时置
`type_viol=0`。任何跨 pipe/未匹配载荷输出安全全零（含 `offset_plus=0`、
`shift=0`），与 2b `p0map/p1map` 先例一致。`offset_plus` 在 valid 行按
`{offset[11],offset[11:0]}+13'h10` 纯组合生成（常量 FENCE/cache/sync/SC/
AMO 的 offset=0 亦得 `13'h10`）。

### 1.1 pipe3（`ct_idu_uop_p3map.v`）

合法类：`op_class==LOAD` 且 `fn∈{LD,LD_EXCL,LD_FP,LD_AMO}`。

| 输出 | 推导（canonical 输入 → 输出） | 来源 |
|---|---|---|
| `atomic` | `fn==LD_EXCL || fn==LD_AMO` | P2CX §2.1；recon §4.2 |
| `sign_extend` | `result_mode==SEXT` | P2CX §2.1/§1.5；flrw/flurw quirk 由 adapter 置 SEXT |
| `inst_type` | `fn==LD_EXCL ? 2'b01 : 2'b00` | P2CX §2.1；LR=01，普通/AMO load-half=00 |
| `inst_size` | `operand_size[1:0]` | P2CX §1.5（B8/16/32/64 低 2 位即 legacy size） |
| `inst_fls` | `fn==LD_FP` | P2CX §2.1 |
| `lsfifo` | `~(atomic || attrs[11:COMP_SP])` | P2CX §1.2/§2.1；atomic/SP=0，其余=1 |
| `off_0_extend` | `attrs[6:OFF_ZEXT]` | P2CX §1.2/§2.1 |
| `inst_ldr` | `attrs[10:INDEXED]` | P2CX §1.2/§2.1 |
| `offset` | `imm[11:0]` | P2CX §1.4（所有 memory form 最终 decoder offset） |
| `offset_plus` | valid: `{offset[11],offset}+13'h10`；type_viol: `0` | P2CX §1.4；契约 §4 |
| `shift` | `4'b0001 << ext_func[1:0]` | P2CX §1.3/§2.1 |
| `type_viol` | 非上述合法类则 1（安全全零） | 契约 §4/§5 |

### 1.2 pipe4（`ct_idu_uop_p4map.v`）

合法类：`op_class==STORE_ADDR` 且 `fn∈{ST,ST_EXCL,ST_FP,ST_AMO}`；
或 `op_class==BARRIER` 且 `fn∈{FENCE,FENCE_I,SFENCE}`；或
`fn∈{CACHEOP,DRAIN}` 且 `ext_func[10:5]` 命中 25 行 cache/sync 子操作表
（未知子操作 → `type_viol+安全零`）。

| 输出 | 推导（canonical 输入 → 输出） | 来源 |
|---|---|---|
| `atomic` | STORE: `fn∈{ST_EXCL,ST_AMO}`；BARRIER: 0 | P2CX §2.2/§2.3 |
| `st` | STORE 四类=1；BARRIER=0 | 同上 |
| `inst_type` | ST:00, ST_EXCL:01, ST_FP:00, ST_AMO:00；FENCE/FENCE_I:01, SFENCE:00；cache 表派生（dcache=10/icache=01/l2cache=11/sync=00） | P2CX §2.2/§2.3、25 行表 |
| `inst_size` | ST/ST_EXCL/ST_FP/ST_AMO: `operand_size[1:0]`；FENCE/FENCE_I/SFENCE: 00；cache 表派生（**不取** `operand_size`） | P2CX §1.5/§2.6/§2.3 表 |
| `fence_mode` | STORE=0（SC 掩蔽字段恒 0）；FENCE: `({imm[7],imm[5],imm[3],imm[1]} != 0) ? 4'b1111 : 4'b1100`；sync 表行=4'b1111；其余 0 | P2CX §2.3；recon §5.1/§5.3 |
| `icc` | STORE=0（SC 掩蔽字段恒 0）；FENCE=0；FENCE_I/SFENCE=1；cache 表行=1；sync 表行=0 | P2CX §2.3 |
| `inst_flush` | 仅 sync.i/sync.is 表行=1（`attrs[5]` 同事实）；其余 0 | P2CX §2.3 表；adapter cache_attrs |
| `inst_mode` | STORE=0（SC 掩蔽字段恒 0）；SFENCE: `ext_func[1:0]`；cache 表行按 25 行表；FENCE/FENCE_I/DRAIN=00 | P2CX §2.3 表 |
| `inst_share` | FENCE: `~cp0_lsu_fencerw_broad_dis`；FENCE_I: `~cp0_lsu_fencei_broad_dis`；SFENCE: `~cp0_lsu_tlb_broad_dis`；cache 表行按表（attrs[4] 同事实）；STORE/其余 0 | 契约 §1.1-1、§5；P2CX §2.3 |
| `mmu_req` | ST/F_ST/ST_EXCL=1；ST_AMO=0；FENCE/FENCE_I/SFENCE=0；cache 表行按表（VA 类=1） | P2CX §2.2/§2.3 表 |
| `inst_fls` | `fn==ST_FP`；其余 0 | P2CX §2.2 |
| `inst_str` | `attrs[10:INDEXED]`（仅 ST/ST_FP；EXCL/AMO=0） | P2CX §2.2 |
| `lsfifo` | ST/ST_FP: `~attrs[11:COMP_SP]`；ST_EXCL/ST_AMO/BARRIER=0 | P2CX §2.2/§2.1 |
| `off_0_extend` | ST/ST_FP: `attrs[6:OFF_ZEXT]`；EXCL/AMO/BARRIER=0 | P2CX §2.2 |
| `offset` | ST/ST_FP: `imm[11:0]`；ST_EXCL/ST_AMO/BARRIER=0 | P2CX §1.4/§2.2/§2.3 |
| `offset_plus` | valid: `{offset[11],offset}+13'h10`；type_viol: `0` | 契约 §4；P2CX §1.4 |
| `shift` | ST/ST_FP: `4'b0001 << ext_func[1:0]`；ST_EXCL/ST_AMO/BARRIER=4'b0001；type_viol=0 | P2CX §1.3/§2.2/§2.3 |
| `sync_fence` | FENCE=1；sync 表行=1；其余（含 FENCE_I/SFENCE/cache）=0 | P2CX §2.3 表 |
| `type_viol` | 未命中上述合法行则 1（安全全零） | 契约 §4/§5 |

SC 三字段（`icc/inst_mode/fence_mode`）在 `ST_EXCL` 行输出确定性 0
（契约 §4-2/§8）；legacy 的 `dst_preg` 侧信道值由 detector 掩蔽、switch
构建由 B1 保持 legacy 通路（本 lane 不实现 B1 mux，但 proof harness 用
switch-guard 保持 legacy 的 final 总线对全部 128 tag 做了验证）。

### 1.3 映射推导缺口（STOP-and-report）

**无 BLOCKER 项。** P2CX-ENCODING.md 的逐行编码公式足以重建全部
pipe3 11 路与 pipe4 18 路输出；unique 例外均被契约显式处置：

- SC `icc/inst_mode/fence_mode` 为物理 `dst_preg` 侧信道，契约 §8 E15
  已终裁为有意的非 canonical 字段，detector 掩蔽 + switch guard；不是
  编码缺口。
- FP 索引 `flrw/flurw` 的 `sign_extend=1` 与 `.d` NONE 由
  `result_mode=SEXT/NONE` 承载，无歧义。
- cache/sync `inst_size/inst_mode/inst_share/flush/mmu` 由
  `ext_func[10:5]` 25 行表唯一确定；`attrs[4]/[5]/[8]` 为冗余同事实编码
  （mapper 使用 25 行表，adapter 输出冗余位亦与表一致，proof 全绿）。
- 一个 implementation convention（非 canonical 行缺口）：mapper-universe
  任意 84-bit 载荷中，若 `fn∈{CACHEOP,DRAIN}` 且子操作表命中，则按表
  分类（不额外检查 `fn` 与子操作 family 的一致性）；canonical-valid 行由
  adapter 保证两者一致，proof 0 mismatch，fuzz 分类函数采用同一约定。

## 2. Detector 语义（`ct_idu_uop_p3det.v` / `ct_idu_uop_p4det.v`）

- 端口按契约 §5 冻结：逐字段 `<legacy|uop|final>` 三总线，字段顺序与 §1
  表一致（p3 11 字段 / p4 18 字段）；p4det 额外
  `legacy_atomic_pred`/`legacy_inst_type_pred`；输出
  `compare_count/error_count/type_viol_count/masked_count`。
- `cmp_en = issue_vld & ~flush`；flush 只组合掩蔽比对，不重置累计计数器
  （仅 `cpurst_b` 复位）。
- `compare_count`：`cmp_en` 拍数；`error_count`：逐拍累加每个字段比较项
  （unmasked：`final!==legacy || uop!==legacy || 任一总线 X`；masked：
  排除不等比对，但 X 检查保留）；`type_viol_count`：`cmp_en` 拍
  `type_viol===1`；`masked_count`：p4 SC 谓词命中拍 +3，p3 恒 0。
- SC 谓词完全由 legacy 域专用输入派生：
  `sc_hit = (legacy_atomic_pred===1 && legacy_inst_type_pred===2'b01)`，
  不依赖 mapper/uop 输出。
- SC guard 永久断言：`sc_hit` 时 `final_{fence_mode,icc,inst_mode}` 必须
  等于 legacy 对应字段，违例计 error（不依赖 `cmp_en`，含 idle/flush 拍）。
- X 检查覆盖全部 3 总线（含 SC 掩蔽字段）；所有比较用 `!==`/reduction-XOR
  4 态安全。FINAL 行格式：
  `UISA_P2CDET FINAL pipe=<3|4> compares=<n> errors=<n> type_viol=<n> masked=<n>`。

## 3. 穷举证明与证据

### 3.1 因式分解计数（精确对齐契约 §6）

命令：`core/tb/run_p2c_exhaustive.sh`（exit 0；
`P2C_EXHAUSTIVE_RESULT PASS`）。生成器 `P2C_GEN` 逐域断言与 §6 表一致，
主体 **490,168** 向量全部通过（valid 行全字段比对，type_viol 行断言
分类+安全零；SC 行 528 条，未掩蔽字段全比对 + 掩蔽字段恒零）。

| dom | 域 | 向量数 | valid 比对 | type_viol |
|---:|---|---:|---:|---:|
| 0 | P3-C | 98,304 | 20,224 | 78,080 |
| 1 | P3-L | 32,768 | 28,672 | 4,096 |
| 2 | P3-FP | 65,536 | 12,288 | 53,248 |
| 3 | P3-IDX | 1,024 | 128 | 896 |
| 4 | P3-AMO | 2,560 | 160 | 2,400 |
| 5 | P3-OTHER | 128 | 1 | 127 |
| 6 | P4-C | 98,304 | 20,480 | 77,824 |
| 7 | P4-ST | 32,768 | 16,384 | 16,384 |
| 8 | P4-FPST | 65,536 | 12,288 | 53,248 |
| 9 | P4-IDX | 1,024 | 80 | 944 |
| 10 | P4-AMO | 1,280 | 88 | 1,192 |
| 11 | P4-FENCE | 65,648 | 65,552 | 96 |
| 12 | P4-CACHE | 16,448 | 3,424 | 13,024 |
| 13 | P4-SFENCE | 8,200 | 8,192 | 8 |
| 14 | P4-OTHER | 128 | 2 | 126 |
| 15 | P4-SC | 512 | 512 | 0 |
| — | **合计** | **490,168** | **188,475** | **301,693** |

pipe3 合计 vec=200,320（valid=61,473，tv=138,847）；
pipe4 合计 vec=289,848（valid=127,002，tv=162,846）；所有域
`tvmis=0 / err=0 / xmap=0 / xleg=0 / safe=0 / sc_zero=0`。
（各表行 vec 均与 `P2C_GEN ... expected ... OK` 精确相等。）

同一 TB 同时驱动 `p3det/p4det`（仅对可达 valid 行拉 strobe；switch
final 总线对 SC 三字段保持 legacy）：聚合
`p3det compares=61,473 errors=0 type_viol=0 masked=0`；
`p4det compares=127,002 errors=0 type_viol=0 masked=1,584 (=3×528)`，
全部 `UISA_P2CDET FINAL` 行由 32 shard 的 SUM 聚合校验。

### 3.2 Invariance / read-set 与 mapper-universe fuzz

- `P2C_INVARIANCE RESULT PASS`：14 个代表族（pipe3 load/fp/compressed/
  indexed/AMO/fence；pipe4 store/fp/indexed/AMO/fence/cache/sc），对每个
  case 逐位扰动 2b §9-4 非读取位（wildcard rs1/rs2/rd、压缩高位等）共
  166 checks，`leg_viol=0 map_viol=0`。
- `P2C_FUZZ RESULT PASS`：结构扫描 32 op_class×256 fn + 131,072 确定性
  伪随机 84-bit payload，p3 单次 + p4 全 8 种 cp0 组合，合计
  **139,264 payload / 1,253,376 checks**；`x=0 safe=0 tvmis=0 silent=0
  sc_zero=0 cp0_leak=0`（非 fence 行不受 cp0 影响，SC 掩蔽字段恒 0）。

### 3.3 接受分歧逐行表（契约 §4-5 义务）

`run_p2c_exhaustive.sh` 生成逐行枚举表：
`/tmp/opencode/p2c/divergence_rows.txt`（**187,494 行**，含表头 5 行；
sha256 `9c4afc5983c96a48780642db32df019d34bb470bcd60815f4b6673b8c082b86d`）。
每行格式：

```
P2CDIV pipe=<3|4> dom=<id> op=<hex> len=<0|1> role=<n> fs=<n>
       cskyee=<n> vill=<n> cp0=<n> dst=<n> oc=<n> fn=<hex>
       leg_def=<0|1> leg=<packed legacy hex>
       map_tv=<b> map=<packed mapper hex>
```

表头注释给出 p3(39-bit)/p4(50-bit) packed 字段位图；mapper 侧均为全零
（type_viol + 安全零）。逐行覆盖契约 §4-5 全部类别：
- 源码行数分解：主线 171,118 行（pipe3 73,351 + pipe4 97,767）；
  额外 cskyee=0 定制 cache/sync 扫描 16,376 行（dom=12，另 8 行为合法
  sync pseudo O7）；合计 187,494。
- `oc=31 (ILLEGAL)` 121,952 行；`oc=16 (VECTOR)` 65,542 行；
  `leg_def=1`（legacy 有定义值、与 canonical-ILLEGAL 分歧）37,192 行，
  `leg_def=0`（legacy 默认 x）150,302 行。
- 覆盖并逐行区分：fs=0 FP 访存（P3-C/P4-C c.fld/c.fldsp/c.fsd/c.fsdsp
  及 P3-FP/P4-FPST funct3 1/2/3）、cskyee=0 索引/ cache / sync
  （P3/P4-IDX 与 extra）、VECTOR/UNSUPPORTED 访存（funct3 0/5/6/7）、
  非法 funct3/top5/role/边界代表（P3/P4-L/ST/IDX/AMO、P4-FENCE 非法
  funct3、P4-CACHE top/rd 边界、P4-SFENCE rd/非法代表）。

### 3.4 Mutation 矩阵（契约 §4-3）

命令：`core/tb/run_p2c_mutation.sh`（exit 0）。两个 testbench 均
`MUTATION RESULT PASS`：

- `tb_p2c_det_mutation.v`：**285 cases，285 pass，0 fail**
  - pipe3 全 11 字段 uop/final 逐位翻转（39×2 bit）→ error；无 SC 掩蔽；
    X 注入（uop/final/legacy/type_viol）、flush/idle、type_viol 计数。
  - pipe4 非 SC 全 18 字段 uop/final 逐位翻转（50×2 bit）→ error。
  - **SC 行**：43 个未掩蔽位 uop 翻转 → error+masked=3；7 个掩蔽位
    uop 翻转 → **不报错**但 masked=3；7 个掩蔽位 final 翻转 → SC guard
    报错（含 `issue_vld=0` 与 `flush=1` 不依赖 `cmp_en`）；谓词专用输入
    翻转 → 掩蔽消失/3 字段报错或误掩蔽（指向定向失败）；SC 掩蔽字段 X
    注入 3 总线全计 error。
  - **近邻行** AMO store（atomic=1/type=00）与 fence.i/sfence
    （atomic=0/type=01）：谓词为假，7 个掩蔽位 uop 翻转**全部 error**
    （证明掩蔽不过宽）；谓词假阳性翻转产生误 masked=3（定向失败判据）。
  - flush 组合掩蔽（计数不增）、type_viol/type_viol-X 计数。
- `tb_p2c_payload_mutation.v`：**22 cases，22 pass，0 fail**
  - cp0 翻转在 FENCE/FENCE_I/SFENCE 行必须 error（分别翻
    fencerw/fencei/tlb；双方同翻无错；错位 cp0 位无错）。
  - payload `imm` 翻转（pipe3 普通 load / pipe4 普通 store）→ offset 与
    offset_plus 均报错；payload `ext_func` 翻转（lrb/srb）→ shift 报错；
    payload `attrs[11]=COMP_SP` 翻转（c.lwsp/c.swsp）→ lsfifo 报错。
    （offset_plus 自身字段逐位翻转另由 detector 285-case 矩阵直接覆盖。）

## 4. 回归状态

| 命令 | 退出码 | 结果 |
|---|---:|---|
| `core/tb/run_p2c_exhaustive.sh` | 0 | `P2C_EXHAUSTIVE_RESULT PASS`；490,168/490,168 精确计数；detectors clean FINAL 零错误 |
| `core/tb/run_p2c_mutation.sh` | 0 | `MUTATION RESULT PASS`；285/285 + 22/22 |
| `core/tb/run_p2b_exhaustive.sh` | 0 | `P2B_EXHAUSTIVE_RESULT PASS`（未共享文件被改动） |
| `core/tb/run_p2map_exhaustive.sh` | 0 | `P2MAP_EXHAUSTIVE_RESULT PASS`；vectors=1,581,516，mismatch=0 |
| `verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-MULTITOP -Icore/generated --top-module ct_idu_uop_{p3map,p4map,p3det,p4det} ...` | 0 (×4) | 各模块 lint clean，无 latch/未驱动/未用信号警告 |
| `sha256sum /tmp/opencode/p2c/divergence_rows.txt` | 0 | `9c4afc59...82b86d`；187,494 行 |

（说明：工作区中 `C910_RTL_FACTORY/...` 与 `ci/p2a/...` 的已修改文件来自
并行 GEN/B1 lane，本 lane 未触碰；本 lane 仅新增上表所列 `core/rtl` 与
`core/tb` 文件。）
