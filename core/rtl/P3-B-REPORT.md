# P3-B 报告：真实 IFU splice / tap / BFI / redirect / prediction（Pass 3）

- Lane：**P3-B**（IFU splice / tap / BFI / redirect adapter / prediction adapter）
- 契约基线：`core/rtl/P3-CONTRACT.md` v1.1（commit `1c53293`，
  tag `pass3-contract-frozen`），重点 §8（真实 IFU splice）、§9（预测接口）、
  §2.1（byte PC / halfword 适配）、§11（验证分层）、§12.1（写域）。
- 参考事实：`doc/arch/recon/pass3-recon.md` §2.1.1 / §7.2 / §7.4。
- 约束遵守：未 commit；**未修改 `C910_RTL_FACTORY/`**
  （`git diff -- C910_RTL_FACTORY/gen_rtl/ifu` = 0 行）；未触碰
  `core/generator/nwisa_surgery.py`（P3-C 已创建，本 lane 仅交付 anchor/spec
  与 staged 参考实现）；未触碰 IDU/RTU/IU/ci 等其它 lane 写域。

---

## 1. 交付物状态

| # | 交付物 | 文件 | 状态 |
|---:|---|---|---|
| 1 | Tap 复核（C6/A7 硬门）与 tap 修正 | `core/rtl/ct_nwisa_ifu_tap.v`（修正注释/映射/异常语义）+ 本报告 §2 | **DONE**（假设 1–7 全 VERIFIED；1 项 CORRECTED：补充 IP-stage MMU deny 异常源与 stall 映射） |
| 2 | 真实 splice 接线架构（`NWISA_FRONTEND`）参考实现 + anchor/spec | `core/rtl/p3b_ifu_anchors.spec`（机器可读，18 site）；`core/tb/p3b_staged/ct_ifu_top.v`（staged 参考实现，**pending P3-C 生成**）；`core/tb/p3b_ifu_surgery.py`（可复现 staged 副本 + `--check` + default token identity 自检） | **DONE（staged/spec，pending P3-C）** |
| 3 | Redirect adapter | `core/rtl/ct_nwisa_redirect_adapter.v` | **DONE** |
| 4 | 异常 beat 处理（A8）复核 + 真实 splice TB 证明 | `ct_nwisa_ifu_tap.v`（`wmask=0000` 精确性复核）；`core/tb/tb_p3b_splice.v` 用例 3–7（line offset 0/4/8/12、mid-bundle、跨行、redirect、stale、halt） | **DONE**（见 §4） |
| 5 | 预测 adapter（hint-only） | `core/rtl/ct_nwisa_pred_adapter.v` | **DONE（hint-only stub；`pred_hint_en=0` 默认关闭）** |
| 6 | 真实 vendor 信号驱动 splice TB | `core/tb/tb_p3b_splice.v`、`p3b_splice_gen.py`、`p3b_splice_check.py`、`run_p3b_splice.sh` | **DONE**（partial-chain：C910 IFU model → tap → BFI；55 frames / 59 beats / 1257 checks / 0 violations） |
| 7 | 验证证据（lint / TB / 中性） | 见 §5/§6 | **DONE**（全 vendor top 编译/skip 项见 §8） |
| 8 | 本报告 | `core/rtl/P3-B-REPORT.md` | **DONE** |

说明：`core/rtl/ct_nwisa_bfi_wrap.v` 未修改——D2 wrapper 已有
`cf_redirect_vld/pc`、`flush_in`、`restart_pc`、`boot_pc`、`pred_hint_en` 接缝，
P3-B 的 redirect/alignment 适配在 `ct_nwisa_redirect_adapter.v` + tap 输入映射
完成，无需改 wrapper（`ct_nwisa_bfi_wrap` lint 仍零 warning）。

---

## 2. Tap 复核表（契约 §8.2 / C6 / A7 硬门；file:line 证据）

> 约定：`IFU = C910_RTL_FACTORY/gen_rtl/ifu/rtl/`。所有行号为本冻结 vendor 源。
> 结论列：**VERIFIED** = D2 假设/契约文字与 vendor 源一致；**CORRECTED** =
> 发现 vendor 事实/缺陷并在 P3-B 范围内修正（无需契约级变更，不触发 STOP）。

| # | 契约 §8.2 假设 | 结论 | vendor file:line 证据与说明 |
|---:|---|---|---|
| 1 | `ifdp_ipdp_vpc[38:0]` 单位 = halfword 地址；`fetch_addr={vpc[PC_W-2:3],4'b0000}`（16B line base 字节地址） | **VERIFIED** | `IFU/ct_ifu_pcgen.v:370`（`parameter PC_WIDTH=40`）、`:487-493`（`if_pc[38:0]`）；`:466-471`（`inc_pc_hi = {if_pc[38:3]}+1`，每次 +1 于 bit3 = 16B line；normal 时低3位清0）；`IFU/ct_ifu_ifdp.v:1455-1459`（`ifdp_ipdp_vpc <= pcgen_ifdp_pc`）；`IFU/ct_ifu_ifdp.v:1442-1448`（`vpc[2:0]` onehot 每 halfword 一位，证明 low3=halfword offset）；`ct_nwisa_ifu_tap.v:122-123` 公式一致。 |
| 2 | `h1..h8` 拼装 16-bit halfword 位序：`h1` = line 内最低地址、program order | **VERIFIED** | `IFU/ct_ifu_ifdp.v:893-937`：`half1_inst_high_way1 = data1[127:114]`、`half1_inst_low_way1 = data1[113:112]` … `half8 = data[15:2]/[1:0]`（way0 同构 `:921-937`）；`IFU/ct_ifu_ifdp.v:1012-1037` 寄存到 `ifdp_ipdp_h*_way*`；`IFU/ct_ifu_ipdp.v:2068-2075` 重组成 `hN_data={high,low}`；`IFU/ct_ifu_ipdp.v:3675-3682`（`vpc_onehot=8'b10000000` 时 head=`h1_data`，`01000000`→`h2`…）证明 `h1` 是 line offset 0、`h8` 是 offset 7，program order 正确；`:4576-4583` 传递到 IBDP。TB 逐字节与 memory 比对通过（§4）。 |
| 3 | way 选择（`ipctrl_ipdp_icache_way0_hit` / `_short` 与拍对齐） | **VERIFIED** | `IFU/ct_ifu_ipctrl.v:1300-1301`：`ipctrl_ipdp_icache_way0_hit=icache_way0_hit`，`_short=icache_way0_hit_short`；`IFU/ct_ifu_ipdp.v:2478-2479` 定义 `way0_hit`/`way0_hit_short`；`:2671-2678` `h1..h8_data = way0_hit ? way0 : way1`（数据 way mux 只用 `way0_hit`，与 `_short` 无关）；`:2640-2657` precode mux 同样用 `way0_hit`。splice 在 `ct_ifu_top.v` 用**同一个** `ipctrl_ipdp_icache_way0_hit` 做 `ifdp_ipdp_h*_way0/1` mux，天然与 IPDP 同拍对齐。TB 每个 beat 交替 way0/way1（way0/1 互为反码）验证 mux。 |
| 4 | 异常 beat 部分掩码（A8）：复核 vendor 异常 beat/部分 word 有效信息；保守 `wmask=0000` 是否精确 | **VERIFIED + CORRECTED** | **wmask=0000 是精确的**：C910 IF→IP 接口为 **line 粒度**（128-bit/16B），refill 访问错误是**整条返回 beat 一个 transfer-error 标志**（`IFU/ct_ifu_ipb.v:583-584,807`；`IFU/ct_ifu_l1_refill.v:664-670`），page fault / permission deny 不返回 line 数据；该总线**没有任何 per-word partial-valid 掩码**。异常来源：`IFU/ct_ifu_ifdp.v:1743-1745`（`ifdp_expt_vld = l1_refill_ifdp_acc_err \| mmu_ifu_pgflt`）、`:1775-1792`（异常寄存器与 vpc 同拍 pipedown 更新）、`:1798`（`ifdp_ipctrl_expt_vld = ifdp_ipdp_expt_vld`）；另有 IP-stage permission deny `IFU/ct_ifu_ipdp.v:5769-5772`（`ipdp_ipctrl_ip_expt_vld = ip_mmu_acc_deny`）。**CORRECTED**：D2 tap 只有 `ifdp_ipdp_acc_err`，splice 在 top 将 `ipdp_ipctrl_ip_expt_vld` 并入 `ifu_tap_acc_err`（provisional `FETCH_ACCESS=1`），并把 `ifdp_ipdp_vpc[0]`（halfword PC bit0 = byte PC bit1）接到 `ifu_tap_exc_misalign`，使异常覆盖完整。异常归属正确性由 FAB clamp（`ct_nwisa_fab.v:172-181`）+ §4 TB 证明。 |
| 5 | 有效/PC onehot：`ct_ifu_ifdp.v:1425 pc[2:0]` onehot、`ifctrl_ifdp` beat valid 与 `ifdp_ipdp_vpc` 对齐 | **VERIFIED** | 接口本身无独立 valid 位；beat valid = IP 级 `ip_vld`。证据链：ifdp/ifctrl 同拍在 `ifctrl_ifdp_pipedown` 更新：`IFU/ct_ifu_ifctrl.v:623-624`（`ifctrl_ifdp_pipedown = !ipctrl_ifctrl_stall && if_vld`）；`IFU/ct_ifu_ifctrl.v:654-663`（`ifctrl_ipctrl_vld <= if_vld` 在非 stall 时）；`IFU/ct_ifu_ifdp.v:1455-1459`（vpc 在 pipedown 更新）、`:1442-1448`（onehot 同拍更新）、`:1775-1792`（异常/vpc 同拍）；`IFU/ct_ifu_ipctrl.v:1267-1296`（`ip_data_vld` 用 `ifctrl_ipctrl_vld` + 同拍 hit/tsize）、`:1230-1236`（`ip_vld`）、`:1251`（`ip_expt_vld = ifctrl_ipctrl_vld && (ifdp_ipctrl_expt_vld \| ipdp_ipctrl_ip_expt_vld)`）、`:1932`（`ipctrl_ipdp_pipe_vld = ip_vld`）。因此 tap 的 `ifu_tap_vld` 绑定 `ipctrl_ipdp_pipe_vld` 与 ifdp 输出严格对齐（含异常 beat）。 |
| 6 | `fetch_ready` → vendor IF/IP stall 映射（`ifctrl_ifdp_stall`/`ipctrl_ipdp_stall` 或等价；`fetch_valid` 不得组合依赖 `fetch_ready`） | **CORRECTED**（D2 tap 无 ready 输入；splice 增加映射，证据如下） | D2 tap 只有注释“必须 stall vendor”；P3-B 在 staged `ct_ifu_top.v` 中把 `nwisa_if_stall = nwisa_tap_valid & ~nwisa_fetch_ready` 注入 ibctrl 的 `ibuf_ibctrl_stall` 与 `lbuf_ibctrl_stall` 输入（ibctrl 是这两个 stall 的唯一 fanout）。vendor 传导链：`IFU/ct_ifu_ibctrl.v:637-641`（`buf_stall = (ib_data_vld && ibuf_ibctrl_stall) \|\| lbuf_ibctrl_stall`）、`:612-616`（`ibctrl_ipctrl_stall` 含 `buf_stall`）、`:824-826`（`ibctrl_ibdp_self_stall` 含 `buf_stall`）、`:853-855`（`ibuf_create_vld` 被 stall 门控不重复写）→ `IFU/ct_ifu_ipctrl.v:1413-1416`（`ipctrl_ifctrl_stall` 含 `ibctrl_ipctrl_stall`）、`:1938`（`ipctrl_ipdp_pipe_stall = ibctrl_ipctrl_stall`）、`:1330-1341`（`ipctrl_ibctrl_vld` stall 时保持）→ `IFU/ct_ifu_ifctrl.v:552-555`（`ifctrl_pcgen_stall=ifctrl_ifdp_stall=if_stage_stall` 含 stall）、`:623-624`（pipedown=0，ifdp 保持 beat）。IPDP 消费条件 `IFU/ct_ifu_ipdp.v:6185`（`pipe_vld && !pipe_stall`）被冻结。**`fetch_valid` 组合独立性**：tap `fetch_valid = ifu_tap_vld = ip_vld`（`ipctrl.v:1230` 不含 ibctrl stall），FAB `fetch_ready` 只依赖自身 occupancy/flush/align（`ct_nwisa_fab.v:195-206`），无组合环。TB stall 期间检查 `fetch_valid` 保持、addr/data/wmask 稳定（`fetch_stall=8`，violations=0）。 |
| 7 | 预测 / `offset_ind_br[20:0]` 单位语义复核（若实现预测 adapter） | **VERIFIED（文档化不一致；v1 不消费）** | `offset_ind_br` 来自 ipdp 的 precode 偏移选择（`IFU/ct_ifu_ipdp.v:5313-5322`），`hN_offset` 由 ipdecode 产生（`IFU/ct_ifu_ipdecode.v:1164`）；IFU `pcfifo_if` 用**字节域**减法：`pcfifo_ind_target_pc = {ind_target_pc_half,1'b0} - sext(offset[20:0])`（`IFU/ct_ifu_pcfifo_if.v:293-294`），与 legacy BJU 分支路径 `pc[39:1] + offset[20:1]`（recon §2.4，`IU/ct_iu_bju.v:673-675`）单位细节不一致（offset bit0/位域）。P3-B 预测 adapter 严格按契约 §9 冻结端口实现，**不消费** `offset_ind_br`，BTB 无表（`pred_btb_hit=0`），`pred_hint_en=0` 默认；真实 target 只能经执行解析 `bf_redirect_* + flush`。 |

**补充：flush 行为**（契约 §8.3 / A2）
- vendor redirect/flush 在 pcgen 以组合 cancel 清 IF/IP/IB 流水：
  `IFU/ct_ifu_pcgen.v:769`（`pcgen_ifctrl_cancel`）、`:779-780`
  （`pcgen_ifctrl_pipe_cancel`）、`:796-803`（`pcgen_ipctrl_cancel`）、
  `:805-815`（`pcgen_ipctrl_pipe_cancel`）、`:817`（`pcgen_ibctrl_cancel`）。
- P3-B：`ct_nwisa_redirect_adapter` 的 `flush_out = flush_in | any_redirect`
  驱动 `bfi_wrap.flush_in` 与 framer clear；misaligned redirect 发
  `len=0 vec=3` frame 后 halt。TB 覆盖 redirect 优先/恢复/flush-only restart。
- vendor `ct_ifu_ifdp` 的 `ifctrl_ifdp_cancel`/`rtu_ifu_flush` 仅用于
  pcgen/ifctrl/BHT 的 legacy 状态；NWISA build 由 adapter/framer 自己的
  flush/redirect 语义主导，legacy 预测 precode 已置 0，见 §3。

---

## 3. 真实 splice 架构（`NWISA_FRONTEND`）与 staged 参考实现

契约 §8.1/§8.4 要求全部 vendor 修改经 P3-C 的确定性生成器生成；P3-B 只交
anchor/spec + 可复现参考副本。本 lane 交付：

- `core/rtl/p3b_ifu_anchors.spec`：机器可读 JSON（schema
  `nwisa-surgery-spec-1`），`files[0].sites` 列出 **18 个 site**：anchor
  （pristine 行，rstrip 精确一次匹配）+ `new_lines`（完整插入/替换块）+
  note；所有插入均位于 `` `ifdef NWISA_FRONTEND `` 或把 legacy 行原样保留在
  `` `else `` 分支。
- `core/tb/p3b_staged/ct_ifu_top.v`：staged 参考副本（**不覆盖
  `C910_RTL_FACTORY/`，pending P3-C 用 `nwisa_surgery.py` 转录生成**）。
  sha256 = `984c00b8dac476d404cfeb09a8268a411af8421e96af940261f78bb044299757`。
- `core/tb/p3b_ifu_surgery.py`：把上述 anchor 编辑应用到 pristine
  `ct_ifu_top.v` 并生成 staged/spec；`--check` 可重复验证（exit 0）；
  内置 default 展开 token 自检（`default_token_identity_ok=1`）。

splice 架构（仅 `ct_ifu_top.v` 顶层，**不触碰 ifdp/ipdp/pcgen 叶文件**）：

1. **tap 点**：`ifdp→ipdp` 已寄存总线（`ifdp_ipdp_vpc`、
   `ifdp_ipdp_h*_inst_{high,low}_way{0,1}`、`ifdp_ipdp_acc_err`、
   `ifdp_ipdp_mmu_pgflt`）。顶层按 `ipctrl_ipdp_icache_way0_hit` 做 way mux
   后接 `u_nwisa_ifu_tap`；`ifu_tap_vld = ipctrl_ipdp_pipe_vld`；
   `ifu_tap_exc_misalign = ifdp_ipdp_vpc[0]`；
   `ifu_tap_acc_err = ifdp_ipdp_acc_err | ipdp_ipctrl_ip_expt_vld`。
2. **BFI**：`u_nwisa_bfi_wrap`（FAB+framer）接收 tap 的 canonical
   `fetch_valid/data/addr/wmask/exc_vld/exc_vec`；BFI 输出（`bf_valid/data/
   len/pc/exc/redirect/flush`）作为 `ct_ifu_top` `NWISA_FRONTEND` 新增端口
   导出，由 P3-C 在 `ct_core.v` 接 D3/D4（本 lane 不编辑 `ct_core.v`）。
3. **legacy 指令流隔离（NWISA build）**：
   - vendor RVC precode 置 0：`x_ct_ifu_ifdp` 的
     `.icache_if_ifdp_precode0/1` 与 `.l1_refill_ifdp_precode` 在 ifdef 下接
     `32'b0`；由此 ipdp/ipdecode 不再产生 legacy 分支/预测 redirect。
   - IBUF 不再承载 legacy 指令：`x_ct_ifu_ibuf` 的
     `.ibctrl_ibuf_create_vld` 在 ifdef 下接 `1'b0`（ibuf 保持空，不因不
     消费而反压 FS 流水）。
   - 顶层 `ifu_idu_ib_inst{0,1,2}_data/vld` 与
     `ifu_idu_ib_pipedown_gateclk` 在 ifdef 下赋 0（ibdp/ibctrl 输出改接
     内部 legacy 线）；NWISA ID 边界由 BFI→D2→D3→D4 驱动。
   - 默认分支完整保留原连线/逻辑（token identity 验证）。
4. **backpressure**：`nwisa_if_stall = nwisa_tap_valid & ~nwisa_fetch_ready`
   注入 ibctrl 的 `ibuf_ibctrl_stall`/`lbuf_ibctrl_stall` 端口（覆盖 legacy
   ibuf full stall 的同时作为 NWISA 反压），按 §2 行 6 的 vendor 链冻结
   IF/PCgen/IPDP/IBDP；FAB 的 `fetch_ready` 不依赖 `fetch_valid`。
5. **`bf_redirect_pc` 全宽 byte PC 适配**：
   - `ct_nwisa_redirect_adapter` 汇总 NWISA redirect 源（BJU 臂 taken 目标、
     RTU 返回点/retire、fetch-exception），输出 `cf_redirect_vld/cf_redirect_pc`
     + `flush_out` 给 `bfi_wrap`；优先级 BJU > RTU > EXC。
   - `cf_redirect_pc[1:0]!=0`（非 4B）：带原 low2 送 framer 产生
     OQ-11/D2 语义 `bf_len_bytes=0, exc_vld=1, vec=3(FETCH_MISALIGNED)` 并
     halt；同时 `vendor_redirect_vld=0`、`misaligned_redirect=1`，**不送
     vendor pcgen**（不进入奇 halfword、不截断 bit1）。
   - 合法 4B redirect 映射到 vendor pcgen 的 `rtu_ifu_chgflw` 端口
     （39-bit halfword PC = `byte_pc[39:1]`，高位 `hi24=0`；staged top 中在
     顶层替换该端口连线，利用 vendor pcgen `rtu > iu` 优先级，见
     `IFU/ct_ifu_pcgen.v:408-416`；legacy `iu_ifu_chgflw_*` 默认连接保留）。
6. **prediction**：staged top 不例化预测器——`ct_nwisa_bfi_wrap.pred_hint_en`
   由 `nwisa_pred_hint_en` 端口控制，默认/测试置 0；`pred_hint_vld=0`、
   `target=0`。`ct_nwisa_pred_adapter` 为独立 hint-only 观察 stub（§9 冻结
   端口；TB 独立检查 30 项），未接入真实 pcfifo/BTB（`pred_hint_en=0`
   可接受退出，见 §9/§8.3）。

> 注：`ct_nwisa_redirect_adapter` 的 `last_redirect_pc/redirect_err` 已导出给
> 顶层观测端口 `nwisa_redirect_pc_mon/err`；`nwisa_redirect_misaligned` 可
> 供 P3-C/Pass 7 观察。

---

## 4. Splice TB 证据与异常 PC 证明（A8 硬门）

真实 vendor 格式驱动模型（`core/tb/tb_p3b_splice.v`）：
- 8 KiB memory（`p3b_splice_mem.hex`，按 `addr[12:0]` 索引，基准
  `0x80000000`）；ifdp-style 128-bit way0/way1 + 精确 halfword 位切片
  （`ct_ifu_ifdp.v:893-935`）+ ipdp-style way0_hit mux
  （`ct_ifu_ipdp.v:2478,2671-2678`）+ halfword vpc + line 粒度异常标志；
- DUT：`ct_nwisa_ifu_tap` → `ct_nwisa_bfi_wrap`；控制/redirect/flush 由
  `ct_nwisa_redirect_adapter` 提供；`ct_nwisa_pred_adapter` 独立检查；
- 生成器 `p3b_splice_gen.py`（定向脚本 + 独立 Python 期望 frame）；
  比较器 `p3b_splice_check.py` 逐 frame 比对
  `pc/len/evld/evec`（normal 全 512-bit data；exc/misalign data don't-care；
  DLC-01 比 header lower32）。

### 4.1 逐用例覆盖（期望 = 观测，0 mismatch）

| 用例 | 覆盖点 | 观测结果 |
|---|---|---|
| main sequential (0x80000000) | line offset 0/4/8/12；back-to-back；跨 16B line；fmt0..15 长度含 8/12/16/32/48/60/64B；way0/1 交替 | 14 normal frames，PC/len/data 全匹配 |
| redirect midline (BJU→0x304) | 中线 redirect 到 offset4、后续 offset12 跨行、offset8；way1 | 3 normal frames (0x304/0x30C/0x318) |
| exc at start (0x600/604/608/60C) | **line offset 0/4/8/12** 异常 beat（acc_err/page 交替），FAB clamp 到 bundle 起始字 | 4 frames `len=0, evld=1` PC 精确等于 bundle PC，vec=1/2/1/2，halt |
| mid-bundle exc (0x700/0x740) | header 已知（fmt7=32B），payload 行异常（0x710 acc / 0x750 page） | 2 frames `len=32,evld=1` PC=bundle PC，vec=1/2 |
| cross-line offset12 (0x78C) | header 在行0x780 word3，len12 跨到行0x790（page fault） | 1 frame `pc=0x78C,len=12,evld=1,vec=2` |
| stale exc behind (0xC00) | redirect 后发旧 line 0x700 异常 beat（低于 next_pc） | 异常被丢弃；后续 normal 帧 0xC00/0xC08 无 stale 污染 |
| stale normal behind (0xD00) | redirect 后发旧 line 0x100 normal beat（低于 next_pc，且与 0xD00 环 index 别名） | 被丢弃（tag/keep 保护）；仅 0xD00/0xD08 normal frames |
| page crossing (0xFF0) | 0xFF0 len8 → 0xFF8 len12 跨 4KiB 页 → 0x1004 len16 → 0x1014 len8 | 4 normal frames，全匹配 |
| DLC-01 (0xB00) | header fmt=20（≥16） | 1 special frame `len=0,vld=0,data[31:0]=0x14` + halt；后续 redirect 恢复 |
| redirect sources/priority | RTU legal 0x904；BJU/RTU/EXC 同拍（BJU 胜）；RTU/EXC 同拍（RTU 胜）；adapter 输出核对 | 3 normal frames + adapter_check 全通过（`vendor_redirect_vld`/`misaligned_redirect`/`redirect_err`/`half_pc`/`hi24`） |
| misaligned redirect (0x901/0x902/0x903) | pc[1:0]=1/2/3 → `len=0,vec=3` halt；不送 pcgen | 3 misalign frames，PC=redirect PC；adapter `vendor_redirect_vld=0` |
| flush-only restart (0xA80→0xA88) | 无 redirect 的 flush 重启 restart_pc；跨行 len16 | 2 normal frames |
| backpressure | bf_ready=0 填满 256B FAB（16 beats），第17 beat `fetch_ready=0` 保持 `fetch_valid=1`；auto-release 后按序吐 frame；BFI stall payload 稳定 | 14 normal frames；`fetch_stall=8, bfi_stall=17`；stall 稳定性检查 0 viol |
| pred adapter standalone | `pred_hint_en=0` 全零；en=1 CALL push=pc+len、RET pop、JMP/RET/INDIRECT taken、SEQ/TRAP not-taken、BTB hit/hint_vld=0、guard hint 不改 stub | 30 checks / 0 errors |
| tap 协议检查 | 每个 beat：addr 16B 对齐、line offset、normal `wmask=1111`/data 逐字节、exc `wmask=0000`/vec 1..3 | 1257 checks / 0 violations |

### 4.2 异常 PC 边界证明摘录（obs.log）

`/tmp/opencode/p3b_final2/obs.log` 中：
```
FRAME 0080000600 0 1 1 ...   offset0  acc_err  -> len0 pc=0x600 vec1
FRAME 0080000604 0 1 2 ...   offset4  pgflt    -> len0 pc=0x604 vec2
FRAME 0080000608 0 1 1 ...   offset8  acc_err  -> len0 pc=0x608 vec1
FRAME 008000060c 0 1 2 ...   offset12 pgflt    -> len0 pc=0x60c vec2
FRAME 0080000700 32 1 1 ...  mid-bundle       -> len32 pc=0x700 vec1
FRAME 0080000740 32 1 2 ...  mid-bundle       -> len32 pc=0x740 vec2
FRAME 008000078c 12 1 2 ...  cross-line off12 -> len12 pc=0x78c vec2
```
证明结论（A8 签核）：在真实 vendor 信号语义（line 粒度异常、`wmask=0000`）
下，异常 frame 附着到**正确的 bundle PC / 边界**（起始 offset 0/4/8/12、
mid-bundle len=L、跨行、redirect 后起始、stale beat 不泄漏），且 D2 BFI
halt/恢复语义未破坏。`wmask=0000` 为精确映射而非近似（§2 行 4 证据）。

### 4.3 运行命令与 exit code

```
bash core/tb/run_p3b_splice.sh /tmp/opencode/p3b_final2   # overall exit=0
```
脚本内各步（日志 `/tmp/opencode/p3b_final2/*.log`）：

| 步 | 命令 | exit | 关键输出 |
|---|---|---:|---|
| gen | `python3 core/tb/p3b_splice_gen.py --outdir ...` | 0 | `actions=104 frames=55 beats=59` |
| lint_tap | `verilator --lint-only -Wall --top-module ct_nwisa_ifu_tap core/rtl/ct_nwisa_ifu_tap.v` | 0 | 零 warning |
| lint_redirect | `verilator --lint-only -Wall --top-module ct_nwisa_redirect_adapter ...` | 0 | 零 warning |
| lint_pred | `verilator --lint-only -Wall --top-module ct_nwisa_pred_adapter ...` | 0 | 零 warning |
| lint_wrap | `verilator --lint-only -Wall --top-module ct_nwisa_bfi_wrap ...` | 0 | 零 warning（未改动，复核） |
| surgery_check | `python3 core/tb/p3b_ifu_surgery.py --check` | 0 | `check OK operations=18 default_tokens=21230` |
| iverilog | `iverilog -g2001 ... tb_p3b_splice.v` | 0 | 无错 |
| sim | `vvp tb_p3b_splice.vvp +OBS=... +MEM=...` | 0 | `P3B_SPLICE FINAL frames=55 beats=59 exc=10 dlc01=1 misalign=3 fetch_stall=8 bfi_stall=17 errors=0`；`P3B_PRED FINAL checks=30 errors=0 pred_en=1`；`TB_P3B_SPLICE PASS` |
| check | `python3 core/tb/p3b_splice_check.py ...` | 0 | `P3B_SPLICE_CHECK frames=55 errors=0` |

D2 回归（tap 文件修改后，契约 §11.2）：
```
bash core/tb/run_d2_fab.sh /tmp/opencode/p3b_d2            # exit=0
```
输出 `NWDEC_D2_FAB FINAL frames=271 ... errors=0`、
`NWDEC_D2_BFI FINAL frames=271 ... errors=0`、
`NWDEC_D2_INV FINAL checks=7606 violations=0`、
`D2_CHECK RESULT errors=0 mismatches=0`。D2 tap static checks 仍通过
（tap 端口/行为保持兼容；`ifu_tap_exc_misalign` 仍由外部驱动，splice 用它
接 `vpc[0]`）。**未伪造** `NWDEC_P3_SPLICE` 全链 FINAL（该行需 P3-C/D/E
真实 D3/D4/MMT/ROB 元数据链，P3-E 收口；本 lane 的 partial-chain 证据为
`P3B_*` 行）。

---

## 5. 默认构建中性（一票否决项）证据

1. **P3-B 未编辑任何 vendor 文件**：
   `git diff -- C910_RTL_FACTORY/gen_rtl/ifu | wc -l` = `0`（IFU 写域）；
   `core/rtl/ct_nwisa_ifu_tap.v` 为 D2 新增模块、默认构建不实例化；新模块
   `ct_nwisa_redirect_adapter.v`/`ct_nwisa_pred_adapter.v` 不在默认构建文件
   列表；`ct_nwisa_bfi_wrap.v` 未改动。
2. **staged ifdef 编辑的 default token identity**（P3-E 全 5 配置前的本 lane
   自检；等价方法）：对 pristine 与 staged `ct_ifu_top.v` 做 `verilator -E`
   展开（去掉 `line 指令/注释后）逐 token 比较：
   ```
   verilator -E C910_RTL_FACTORY/gen_rtl/ifu/rtl/ct_ifu_top.v > pristine_E.v
   verilator -E core/tb/p3b_staged/ct_ifu_top.v > staged_E.v
   # python token compare (strip // /* */ and `line directives)
   DEFAULT_TOKEN_IDENTITY ok=1 pristine_tokens=21125 staged_tokens=21125
   ```
   即默认（无 `NWISA_FRONTEND`）展开 token 序列与 pristine 完全相同。
   `p3b_ifu_surgery.py --check` 另以自身规则检查 default 展开
   `default_tokens=21230` 一致。
3. **NWISA define 预处理通过**：
   `verilator -E -DNWISA_FRONTEND core/tb/p3b_staged/ct_ifu_top.v` exit 0
   （语法预处理可展开；新增逻辑块可见）。
   `iverilog -g2001 -t null -DNWISA_FRONTEND core/tb/p3b_staged/ct_ifu_top.v`
   仅报 vendor 模块未提供（Unknown module type），无语法错误；完整 vendor
   C910 top 编译/仿真需 C910 SRAM/环境，属 P3-C/P3-E 集成阶段（见 §8 skip）。
4. **D2 回归**仍全绿（§4.3）。

---

## 6. 预测 adapter（契约 §9）

`core/rtl/ct_nwisa_pred_adapter.v` 实现 §9 冻结端口（`PC_W` 参数）：
- `pred_hint_en=0`：所有输出 0（TB 9 项检查）；
- en=1：BHT per-bundle guard 结果 hint（unconditional JMP/CALL/RET/INDIRECT
  =1，TRAP/SEQ=0，v1 不预测谓词值）；RAS `push=lookup_pc+bundle_len`
  （`PC_W` 位模加），`pop` on RET；`pred_btb_hit=0`/`pred_hint_vld=0`（无
  BTB 目标表；§9 冻结端口无 target 输入），`pred_btb_cf_kind=cf_kind`；
- hint-only，不改变 decoder 正确性；staged top 中 `pred_hint_en` 接顶层
  `nwisa_pred_hint_en` 且 `pred_hint_vld/target` 固定 0，默认关闭；
  `pred_pc/pred_bundle_len/pred_bundle_vld` 由 bfi_wrap 导出供 P3-C/预测器
  观测。TB `P3B_PRED FINAL checks=30 errors=0 pred_en=1`。

---

## 7. 偏差 / 注册项（非 STOP）

1. **`bf_pc/bf_redirect_pc[1:0]=0` 与 misaligned redirect frame 的读法**：
   契约 §8.3 同时要求“非 4B redirect → len=0 + FETCH_MISALIGNED + halt
   (OQ-11/D2 语义)”与“bf_redirect_pc[1:0]=0 强制”。本 lane 按 D2 既有
   语义（`NWDEC-D2-REPORT §5.6`、`ct_nwisa_bundle_framer.v:170,185,205-208`）：
   adapter 保留 misaligned redirect 的 low2 给 framer，使 `bf_pc` 报出真实
   违规 PC（`len=0,vec=3`）后 halt；**正常 4B frame 与合法重定向**仍满足
   `[1:0]=0`；adapter 对非 4B redirect 不向 vendor pcgen 发出
   `vendor_redirect_vld`。注册为 best-reading（D2 拥有 BFI 语义；若 P3-A
   认为 BFI 端口本身必须钳位 low2，需要契约升版）。
2. **异常源补充**：`ipdp_ipctrl_ip_expt_vld`（IP-stage MMU permission deny）
   并入 `ifu_tap_acc_err` → 临时 `FETCH_ACCESS(1)`；最终 C910 cause ↔
   EXC_CLASS 映射归 Pass 7（契约 A8/§8.3 允许）。`acc_err`/`pgflt`/`misalign`
   优先级：misaligned > page > access。
3. **tap 对齐检查位置**：为保持 D2 静态 tap 测试兼容（其 vpc 结尾 3 用于
   测试 line offset），tap 内部不直接从 `vpc[0]` 产生 misalign；splice 在
   top 把 `ifdp_ipdp_vpc[0]` 接 `ifu_tap_exc_misalign`，因此真实 splice 下
   非 4B halfword 源必报 `FETCH_MISALIGNED`，且不截断 bit1。
4. **NWISA build 的 legacy precode/IBUF 隔离**：staged 参考实现选择
   precode 置 0 + ibuf `create_vld=0` + `ifu_idu_ib_inst*` 输出清零。理由：
   若保留 legacy IBUF 且不向 ID 输出，IBUF 会填满并反压 FS 流水，导致 tap
   饿死；置 0 后 IBUF 保持空，IF/IP 流水可自由喂 BFI。P3-C 接入真实
   `ct_core` 时需确认其 IDU/RTU legacy 信号（尤其 `rtu_ifu_chgflw_vld`
   还连到 l0_btb/ipdp；`iu_ifu_chgflw_vld` 也连到 pcgen 的 iu 端口）在
   NWISA build 下不影响 IFU；建议 P3-C 在 `ct_core`/NWISA top 将 legacy
   `rtu_ifu_chgflw_vld` 等接 0（或全部改走 adapter）。本 lane 只把 pcgen 的
   `rtu_ifu_chgflw` 端口替换为 adapter 以便其优先于 legacy `iu`。
5. **未接入真实 pcfifo/BTB**：预测 adapter 仅 stub；`offset_ind_br` 单位不一致
   已记录（§2 行 7），v1 不消费。
6. **`ct_ifu_top` 顶层端口宽度**：v1 固定 `PC_W=40`（staged top 端口用
   `[39:0]`；adapter/tap/bfi_wrap 内部参数化 `PC_W`，支持 40..64 接口；
   PC_W>40 的 vendor pcgen 宽化留终局）。
7. **无 STOP 项**：未发现契约级语义矛盾需要 oracle 裁决；上述均为实现级
   best-reading/注册项。

---

## 8. 未执行 / skip（如实）

- 未运行全 C910 vendor top 的 `NWISA_FRONTEND + UISA_NWISA_PROFILE` 完整
  编译/联合仿真（vendor SRAM/环境 + P3-C/D 跨 lane 接线尚在并行）；
  staged top 仅做预处理展开与语法/锚点检查（§5.3）。属 P3-C 单 owner
  `ct_core` 集成与 P3-E 硬门。
- 未运行 `ci/baseline`/`ci/floor`/`ci/shadow` 与 5 配置 token identity 全矩阵
  （P3-E 写域/收口；本 lane 未编辑 vendor，staged 编辑已做 default token
  identity 自证，P3-E 需将 `ct_ifu_top.v` 纳入其 5 配置 + block audit）。
- 未运行完整 D2+D3+D4+MMT/ROB 真实 splice 元数据冒烟（P3-E/§11.1 item7，
  需 P3-C/D 落地）；本 lane TB 是契约要求的 partial-chain tap/BFI 定向。
- 未实现真实 BTB/BHT/RAS/pcfifo 预测（仅在 §9 stub 范围；`pred_hint_en=0`
  可接受退出）；未做综合/时序签核。
- 未 commit（用户约束）。

---

## 9. 给 P3-C 的交接（生成转录 + top 集成）

1. **生成转录**：
   - 输入文件：`core/rtl/p3b_ifu_anchors.spec`（18 site，anchor 精确一次
     匹配 pristine `ct_ifu_top.v`，rstrip 约定） +
     `core/tb/p3b_staged/ct_ifu_top.v`（参考副本，sha256
     `984c00b8...99757`） + `core/tb/p3b_ifu_surgery.py --check`（可复现）。
   - 建议把本 lane 的 `ct_ifu_top.v` site 加入 `core/generator/nwisa_surgery.py`
     的 `FILES["ct_ifu_top.v"]` Site 列表；仅 `ct_ifu_top.v`，无需编辑
     `ct_ifu_ifdp.v`/`ct_ifu_ipdp.v`/`ct_ifu_pcgen.v`。
   - 注意：本 lane staged 采用 `ifdef ... else(原行) ... endif` 形式包裹被
     替换端口连接；转录为 `wrap_nwisa` 时请保持 default 展开 token 与 pristine
     完全相同，并按 P3-C 的 `DO-NOT-EDIT` marker 约定生成（`p3b_ifu_surgery.py`
     的 spec 提供 `new_lines` 可直接嵌入）。
2. **`ct_core.v` 顶层接线（P3-C 单 owner）**：
   - `ct_ifu_top` `NWISA_FRONTEND` 新增端口（v1 `[39:0]`）：
     - 输入：`nwisa_bf_ready`、`nwisa_redirect_bju_vld/pc`、
       `nwisa_redirect_rtu_vld/pc`、`nwisa_redirect_exc_vld/pc`、
       `nwisa_flush`、`nwisa_restart_pc`、`nwisa_boot_pc`、`nwisa_pred_hint_en`；
     - 输出：`nwisa_bf_valid`、`nwisa_bf_data[511:0]`、
       `nwisa_bf_len_bytes[6:0]`、`nwisa_bf_pc`、`nwisa_bf_fetch_exc_vld/vec`、
       `nwisa_bf_redirect_vld/pc`、`nwisa_bf_flush`、`nwisa_pred_pc`、
       `nwisa_pred_bundle_len`、`nwisa_pred_bundle_vld`、
       `nwisa_redirect_misaligned`、`nwisa_redirect_pc_mon`、`nwisa_redirect_err`。
   - BJU NWISA 臂 `next_bundle_pc/taken`、RTU NWISA 返回点/trap/fault/retire
     → adapter 三个 source；`bf_*` 输出接 D2→D3→D4→ID/IR/IS/ROB 链。
   - 确保 NWISA build 下 legacy `iu_ifu_chgflw_vld`/`rtu_ifu_chgflw_vld` 不再
     干扰 pcgen/l0_btb/ipdp（建议在 `ct_core` 或 vendor 叶按 ifdef 接 0；
     本 lane 已把 pcgen `rtu_ifu_chgflw` 端口替换为 adapter）。
3. **P3-C 需复核的交互点**：
   - `ct_ifu_top` staged 中 `nwisa_pcgen_chgflw_vld` 还依赖
     `nwisa_vendor_redirect_hi24==0`（v1 invariant），未来 PC_W>40 需按契约
     扩展。
   - `misaligned redirect` 的 BFI 端口 low2 语义见 §7.1。
   - legacy IBUF/IBDP 被隔离后，P3-C 的 IDU 不应再依赖 IFU legacy
     `ifu_idu_ib_*`；IBUF 空状态由 `ibctrl_ibuf_create_vld=0` 保持。
   - Pass 7 最终 cause↔EXC_CLASS 映射/返回点仍按契约不在本 lane。

---

## 10. 文件清单（本 lane 新增/修改；无 commit）

```
 M core/rtl/ct_nwisa_ifu_tap.v            (修正：复核注释/异常映射/对齐说明)
?? core/rtl/ct_nwisa_redirect_adapter.v   (新)
?? core/rtl/ct_nwisa_pred_adapter.v       (新)
?? core/rtl/p3b_ifu_anchors.spec          (新，anchor/spec 输入)
?? core/rtl/P3-B-REPORT.md                (新，本报告)
?? core/tb/p3b_ifu_surgery.py             (新，staged 参考实现生成/check)
?? core/tb/p3b_staged/ct_ifu_top.v        (新，staged vendor 参考副本)
?? core/tb/p3b_splice_gen.py              (新，TB 生成器/期望模型)
?? core/tb/p3b_splice_check.py            (新，frame 比较器)
?? core/tb/tb_p3b_splice.v                (新，splice 定向 TB)
?? core/tb/run_p3b_splice.sh              (新，一键验证脚本)
```
（`C910_RTL_FACTORY/` 本 lane 零改动；`core/rtl/ct_nwisa_bfi_wrap.v` 未改。
工作树中其它 M/?? 文件属并行 P3-C/P3-D lane，不属本 lane。）

---

*P3-B lane 报告结束（无 commit；待 P3-C 生成转录与 P3-E 收口）。*
