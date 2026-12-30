# P2D-D2 报告：NWISA BFI / FAB / Framer RTL

- Lane：**D2**（BFI / FAB / framer 与取指侧 RTL）
- 契约基线：`core/rtl/NWISA-DECODER-CONTRACT.md`（冻结 tag
  `nwisa-decoder-contract-frozen`，commit `4bdc62d`）。§2 BFI、§3
  FAB+framer、§8.1/§8.3 PC/预测接口、§9.6/§9.7 D2 验证、§10.2 写域。
- 约束遵守：未 commit；未修改任何 vendor 文件（`C910_RTL_FACTORY/` 下由本
  lane 造成的 diff 为 0）；未触碰 D1/D3/D4 文件；新增文件全部位于
  `core/rtl/ct_nwisa_*.v`、`core/tb/d2_*`、`core/tb/tb_d2_fab.v`、
  `core/tb/run_d2_fab.sh`、本报告。

---

## 1. 交付物状态

| # | 交付物 | 文件 | 状态 |
|---:|---|---|---|
| 1 | FAB（Bundle Assembly Buffer，256 B 环） | `core/rtl/ct_nwisa_fab.v` | DONE |
| 2 | Framing 定长 LUT（从冻结 golden JSON 生成） | `core/rtl/ct_nwisa_fmt_lut.v` + `core/tb/d2_gen_fmt_lut.py` | DONE |
| 3 | Framer（header→fmt→length、DLC-01 halt、fetch-exc、BFI 握手/flush/redirect） | `core/rtl/ct_nwisa_bundle_framer.v` | DONE |
| 4 | BFI 集成外壳（FAB+framer+CF/预测接缝+监视端口） | `core/rtl/ct_nwisa_bfi_wrap.v` | DONE |
| 5 | C910 IFU tap 适配接缝（独立新模块，无一 vendor 改动） | `core/rtl/ct_nwisa_ifu_tap.v` | DONE |
| 6 | CF/prediction 接口预留（hint-only 路径默认关闭、PC/length 观测导出） | `core/rtl/ct_nwisa_bfi_wrap.v` | DONE（真实预测/CF 执行留 Pass 3/5） |
| 7 | 定向 + 随机 testbench、Python golden 模型、比较器、运行脚本 | `core/tb/tb_d2_fab.v`、`core/tb/d2_fab_gen.py`、`core/tb/d2_fab_check.py`、`core/tb/run_d2_fab.sh` | DONE |
| 8 | 本报告 | `core/rtl/NWDEC-D2-REPORT.md` | DONE |

### 1.1 模块接口与实现要点

- **`ct_nwisa_fab.v`**：32-bit syllable（word）粒度、按 word 地址低 6 位索引的
  64-word（=256 B）环形缓冲，处于契约 §3.1 推荐范围 192–256 B 上界。每个
  槽保存 `{valid, exc, tag=word_addr[PC_W-1:2], data[31:0], exc_vec[4:0]}`；
  按 128-bit/拍写最多 4 个 syllable。写 beat 支持 4-word 掩码 `fetch_wmask`；
  取指异常 beat 在“第一个未被掩码覆盖的 word”写入带 `EXC_CLASS` 的 exc 标记
  （k=4 表示异常落在下一 beat 首字；若异常 beat 起始于 bundle 起始 word 之前
  但覆盖 `next_pc` 首字，标记钳位到 `next_pc`）。line 对齐 beat 中落在
  `next_pc` 之前的陈旧字被丢弃且不占槽（防止 4B 偏移起始时残留 word 泄漏环
  容量并阻塞回绕后的新 beat）。`fetch_ready` 仅在目标槽全部空闲且非 flush/
  复位时拉高；不在 flush 拍接收写入。FAB 满自然反压上游且不覆盖未消费字。
  Framed 握手同拍 `rel_valid` 释放该 frame 的 word（仅清 tag 匹配的槽）；flush
  同步清全部 valid/exc（优先于写/释放）。提供基于 `rd_base=next_pc` 的 16-word
  组合读窗（每 word 带 tag 匹配、valid/exc/vec）。无 RVC/`32_start`/precode/
  LBUF 语义（tie-off）。

- **`ct_nwisa_bundle_framer.v`**：按契约 §3.3 精确流程逐 bundle：
  等待起始 word→读 header `fmt=bits[5:0]`→查 `ct_nwisa_fmt_lut`（从
  `golden_decode_tables.json` 生成，`L=4+4*payload_slots`，合法 8/12/16/
  32/48/60/64 B）→等待 L/4 个连续 word valid→组帧（word j 在
  `bf_data[32*j+31:32*j]`，bits ≥ 8L 置 0）→`bf_valid/bf_ready` 握手→握手同拍
  释放 FAB word 并推进 `next_pc += L`。`fmt≥16` 发恰好一个 DLC-01 特例 frame
  （`bf_len_bytes=0, bf_fetch_exc_vld=0, bf_data[31:0]=header`）并 halt；header
  未知异常发 `len=0, exc_vld=1`；header 已知后 mid-bundle 异常发 `len=L,
  exc_vld=1, data=0` 并 halt；二者及 redirect 非 4B 对齐（`len=0, vec=3`）
  均 halt 至 flush/redirect 恢复。flush 拍门控 `bf_valid=0`（flush 优先）。
  flush/redirect 清状态并从 `redirect_pc`（或 flush-only 时 `restart_pc`）
  重启；复位后首拍采样 `boot_pc`（由 wrapper 提供）。组合成帧使连续 bundle
  可达 1 frame/cycle 吞吐；stall 时 FAB word 不释放不覆盖，payload 稳定。

- **`ct_nwisa_bfi_wrap.v`**：连接 FAB+framer；BFI 端口字段与契约 §2.1 冻结表
  一致（含 `bf_redirect_vld/pc`、`flush` 输出）。CF/重定向入口：`flush_in`、
  `cf_redirect_vld/pc`；flush-only 时用 `restart_pc`；复位初值 `boot_pc`。
  预测接缝：`pred_hint_en/vld/target_pc` 为 hint-only（默认
  `pred_hint_en=0` 完全关闭）；使能时强行走显式 `bf_redirect_* + flush` 路径
  （契约 §2.8），不改变解码器正确性；`pred_pc/pred_bundle_len/
  pred_bundle_vld` 导出已接受 bundle 的 PC/长度观测，供 Pass 3/5 预测器使用。
  导出 monitor：`mon_fab_occ_words/mon_halted/mon_next_pc`（C13 可观测性）。

- **`ct_nwisa_ifu_tap.v`**：独立新模块，把 vendor IFU IF→IP 采样（注释逐项列出
  `ifdp_ipdp_vpc`、`ifdp_ipdp_h1..h8`、`ifdp_ipdp_acc_err`、
  `ifdp_ipdp_mmu_pgflt` 等信号对应）转换为规范 fetch beat：C910 内部 PC 为
  halfword 地址（`ct_ifu_pcgen.v:467` 每次 +1 于 bit3 = 16B line；
  `ct_ifu_ifdp.v:1425` onehot 8 halfword；BJU `pc[39:1]` halfword 运算），
  `fetch_addr={vpc[PC_W-2:3],4'b0000}`；`h1` 为 line 内最低地址 halfword，
  `fetch_data={h8..h1}`；异常映射 `acc_err→FETCH_ACCESS(1)`、
  `pgflt→FETCH_PAGE(2)`、`misalign→FETCH_MISALIGNED(3)`，异常 beat 保守
  `wmask=0`。该接缝**未插入 vendor 树**（零 vendor 编辑）；Pass 3 负责真实
  IFU splice 并把 `fetch_ready` 接入 IF/IP stall。

- **`ct_nwisa_fmt_lut.v`**：由 `core/tb/d2_gen_fmt_lut.py` 读取
  `core/nwisa/dec/golden_decode_tables.json` 生成（源头 SHA-256
  `c9c8c4c39179dea22e2e4a84b7c24783d2b547b017c927694829f880c0243123`），
  `--check` 字节一致；输出 SHA-256
  `0a472577a0f33d9e5b82f238b39644faa5591882182fef4e840e5c3a8a888943`。
  采用独立小模块而非 `include nwisa_dec_tables.vh` 的原因见 §5 歧义/偏差 #13。

---

## 2. 验证证据（精确命令 + exit 码）

所有命令在 `/home/yanlu/m68k-c910` 执行；工作目录/日志
`/tmp/opencode/d2/`，`TMPDIR=/home/yanlu/gentmp/tmp`。

### 2.1 定长表同源确定性

```bash
python3 core/tb/d2_gen_fmt_lut.py --check
# exit 0
# nwisa_fmt_lut OK (d2-nwisa-fmt-lut-1)
# json_sha256=c9c8c4c39179dea22e2e4a84b7c24783d2b547b017c927694829f880c0243123
# file_sha256=0a472577a0f33d9e5b82f238b39644faa5591882182fef4e840e5c3a8a888943
```

### 2.2 一键验证流（golden 生成 → lint → 仿真 → 比较）

```bash
bash core/tb/run_d2_fab.sh /tmp/opencode/d2
# exit 0（日志：/tmp/opencode/d2/run.log）
```

脚本内各步与 exit 码（`run.log` 逐行可查）：

| 步 | 命令 | exit | 日志 |
|---|---|---:|---|
| 1 | `python3 core/tb/d2_gen_fmt_lut.py --check` | 0 | `run.log` |
| 2 | `python3 core/tb/d2_fab_gen.py --outdir /tmp/opencode/d2` | 0 | `gen.log`（`actions=1201 frames=271 fetch_stalls=3 bfi_stalls=39`） |
| 3a | `verilator --lint-only -Wall --top-module ct_nwisa_bfi_wrap core/rtl/ct_nwisa_fmt_lut.v core/rtl/ct_nwisa_fab.v core/rtl/ct_nwisa_bundle_framer.v core/rtl/ct_nwisa_bfi_wrap.v` | 0（零 warning） | `lint_wrap.log` |
| 3b | `verilator --lint-only -Wall --top-module ct_nwisa_ifu_tap core/rtl/ct_nwisa_ifu_tap.v` | 0（零 warning） | `lint_tap.log` |
| 4a | `iverilog -g2001 -I/tmp/opencode/d2 -Icore/tb -o /tmp/opencode/d2/tb_d2_fab.vvp <5 RTL + tb_d2_fab.v>` | 0 | `iverilog.log` |
| 4b | `vvp /tmp/opencode/d2/tb_d2_fab.vvp +OBS=/tmp/opencode/d2/obs.log` | 0 | `sim.log` |
| 5 | `python3 core/tb/d2_fab_check.py --expected /tmp/opencode/d2/d2_fab_expected.json --observed /tmp/opencode/d2/obs.log --tb-log /tmp/opencode/d2/sim.log` | 0 | `check.log` |

Python golden 模型（`d2_fab_gen.py` 内 `GoldenModel`）独立于 RTL 实现，逐周期
模拟 256 B FAB + framer（fmt 表直接读冻结 `golden_decode_tables.json`），覆盖
header→length、逐 word 顺序扫描、line/page 跨接、异常标记、DLC-01、misaligned
redirect、flush/redirect、反压；生成 271 个期望 frame 与逐拍期望 stall 计数。
RTL 观测 frame 流由 `tb_d2_fab.v` 写入 `obs.log`，比较器逐 frame 精确比较
`bf_pc/bf_len_bytes/bf_fetch_exc_vld/bf_fetch_exc_vec` 与（normal frame 全
512-bit、DLC-01 低 32-bit、fetch-exc data 按契约 don't-care），并交叉核对
TB 监视的 frame 数、stall 数、redirect/flush 数、异常计数与不变量计数。

关键输出（`check.log` / `sim.log`）：

```
TB_SUMMARY frames=271 fetch_stall=3 bfi_stall=39 dlc01_halt=2 fetch_exc=6 protocol_viol=0 redirects=4 flushes=98 crossline=162 crosspage=4 checks=7606 violations=0
NWDEC_D2_FAB FINAL frames=271 crossline=162 crosspage=4 redirects=4 flushes=98 stalled=42 errors=0
NWDEC_D2_BFI FINAL frames=271 dlc01_halt=2 fetch_exc=6 protocol_viol=0 errors=0
NWDEC_D2_INV FINAL checks=7606 violations=0
D2_CHECK RESULT errors=0 mismatches=0
```

`stalled=42` = `fetch_stall 3`（FAB 满反压上游）+ `bfi_stall 39`（下游
`bf_ready=0` 反压）；`D2_STALL_DETAIL fetch_stall=3 bfi_stall=39`。

### 2.3 逐用例类别证据（RTL vs golden，全部零 mismatch）

| 场景（类别） | frames | crossline | crosspage | dlc01_halt | fetch_exc | mismatches | 覆盖内容 |
|---|---:|---:|---:|---:|---:|---:|---|
| `boot_reset`（boot_back_to_back_small） | 3 | 0 | 0 | 0 | 0 | 0 | 复位后首拍 `boot_pc` 采样；fmt0/fmt0/fmt1 紧邻小 bundle |
| `fmt_all`（fmt_all_lengths） | 16 | 10 | 0 | 0 | 0 | 0 | fmt 0..15 全长度类（8..64B）连续流 |
| `small_back_to_back` | 24 | 12 | 0 | 0 | 0 | 0 | 24×fmt0(8B) 从 line offset 4 连续，多 bundle/line + 跨行 |
| `max_size`（max_size_64B） | 5 | 5 | 0 | 0 | 0 | 0 | 64B 最大 bundle (fmt12..15) @ offset 4，跨 4–5 line |
| `align_offsets` | 64 | 53 | 0 | 0 | 0 | 0 | **16 fmt × 4 line offset (0/4/8/12) 全组合** |
| `cross_page` | 4 | 4 | 4 | 0 | 0 | 0 | bundle 跨 4 KiB 页边界（含 beat 跨页拼接） |
| `partial_mask` | 2 | 1 | 0 | 0 | 0 | 0 | 稀疏 `wmask`（1100/0001/0110）与跨行组合 |
| `flush_mid_assembly` | 2 | 1 | 0 | 0 | 0 | 0 | 已取 header+部分 payload 后 flush，无孤儿/残帧；新流恢复 |
| `flush_pending_frame` | 2 | 0 | 0 | 0 | 0 | 0 | 待发帧期间 flush（`bf_ready=0`）被 flush 抑制；BFI stall 3 拍后正常握手 |
| `backpressure_fab_full` | 36 | 0 | 0 | 0 | 0 | 0 | `bf_ready=0` 填满 64-word 环，第 17 beat `fetch_ready=0` 反压（fetch_stall=3），解除后零丢零重按序吐出 36 帧 |
| `dlc01_halt` | 4 | 0 | 0 | 2 | 0 | 0 | fmt=16 与 fmt=63 不可定界：各发 1 个 len=0/vld=0/header@data[31:0] 特例帧，halt 期间额外 beat 不出帧；flush 后恢复 2 个正常帧 |
| `fetch_exc`（fetch_exc_injection） | 12 | 2 | 0 | 0 | 6 | 0 | header 未知 (vec1/vec2, len0)、mid-bundle 行边界 (len32)、header 行部分掩码 (wmask=0001, len16)、下一行首字 k=4 异常标记 (len64)、redirect 非 4B 对齐 (len0 vec3)；各含 halt + flush 恢复 |
| `redirect_mid_assembly` | 2 | 0 | 0 | 0 | 0 | 0 | 部分 bundle 后 redirect 到 offset 8 / offset 4；旧帧丢弃，重定向后首帧 pc=redirect_pc |
| `random_stream` | 95 | 74 | 0 | 0 | 0 | 0 | 固定种子随机 60+35 bundle 程序（随机 fmt/起始偏移/负载）、随机 `bf_ready=0` 反压、中段 redirect |
| **合计** | **271** | **162** | **4** | **2** | **6** | **0** | 另：tap 接缝 12 项映射检查（PASS，计入 7606 checks） |

TB 不变量检查（`NWDEC_D2_INV FINAL checks=7606 violations=0`，每周期执行）：
FAB occupancy ≤ 64；flush 后一拍 occupancy=0；clear 拍 `fetch_ready=0`；fetch
beat 4B 对齐；`flush` 拍 `bf_valid=0`；stall 时 BFI payload 逐字段稳定；halt
后无帧；redirect 后首帧 `bf_pc=redirect_pc`；BFI 字段协议（EXC_CLASS
1..3、非异常帧 PC 4B 对齐、DLC-01 头 fmt≥16、正常帧 len ∈ 表定集合）；
bf_ready 反压计数；另加 tap 映射/异常向量检查。

---

## 3. Vendored IFU tap 接线枚举

**本 lane 对 vendor 文件的编辑数 = 0**（`C910_RTL_FACTORY/` 下无本 lane 改动；
`git diff --stat -- C910_RTL_FACTORY/gen_rtl/ifu/` 为空，exit 0）。

选择说明（契约 §2.7 / §10.2 与任务书允许的两条路径之一）：recon 证据
（`nwisa-frontend-recon.md` §2/§4/§12）表明 C910 IFU 是 RV64/RVC 硬连线，
IFDP→IPDP 为 halfword+precode 流，真实 splice 需要 Pass 3 的 PC/长度/
重定向/pcfifo 泛化并替换 RVC predecode/IBUF 语义。因此本 lane 采用**独立
新模块接缝 + testbench 驱动验证**：
- `ct_nwisa_ifu_tap.v` 提供完整、可审查的 vendor 信号→规范 beat 转换逻辑与
  文档化映射表（现有文件即“tap logic present”，但不修改 vendor 树，也不在
  C910 top 实例化，视为 trivially wired seam）；
- 验证通过 `ct_nwisa_bfi_wrap.v` 的规范 fetch beat 端口直接驱动，另对
  `ct_nwisa_ifu_tap.v` 做定向映射检查；
- 默认 RV64 构建因此**构造上逐位不变**（无任何 vendor ifdef/端口改动）。
- Pass 3 待办：在 IFU 内以 `ifdef NWISA_FRONTEND`（或生成式单路径）接入
  tap，绑定 `ifdp_ipdp_*`/way select/异常标志，将 `fetch_ready` 映射到
  IF/IP stall；确认 vendor halfword 位序与 cause→EXC_CLASS 映射。

---

## 4. 时序与面积注记（非签核，供 Pass 3/synthesis）

- FAB：64×32 data + 64×38 tag + 64×5 exc_vec + 64 valid + 64 exc 触发器等
  约 5.0 Kbit 存储；组合读窗为 16 路并行的 64:1 32-bit mux 与 16 个 38-bit
  tag 比较器（读路径较宽），写路径 4 路独立槽写 + 5-bit 例外槽。
- Framer：header→fmt LUT（16 项 case）→15 项顺序扫描（组合 for 循环）→
  `bf_data` 16×32-bit 组合装配；单周期内从 FAB 读窗组合出 frame 并握手，
  连续 bundle 可达 1 frame/cycle；含 `bf_valid`→FAB `rel`→下拍槽释放的
  组合-寄存器路径。
- FAB 满反压与 `flush` 同步清全 valid 位（64 位 clear 为同步优先级 mux）。
- 无流水化、无 µop/bundle cache（v1 允许但非必需）；未做综合/timing
  signoff；若后续与 D3/ID 集成时序紧张，FAB 读窗/扫描可加一级寄存或缩为
  按需读（契约 §3.1 允许实现侧缓解，不改 BFI 语义）。

---

## 5. 偏差 / 歧义登记

1. **FAB 容量选择**：取 64 words = 256 B（推荐范围 192–256 B 上界，2 的幂，
   便于环形索引/模加）。
2. **D2 定义规范 fetch-source beat 接口**（契约只约束 IFU→FAB 为
   128-bit/拍、最多 4 syllable、支持跨行/异常部分掩码，未冻结具体端口名）：
   定义 `fetch_valid/ready, fetch_data[127:0], fetch_addr(4B 对齐),
   fetch_wmask[3:0], fetch_exc_vld, fetch_exc_vec[4:0]`；word i 在
   `fetch_data[32*i+31:32*i]`，与 BFI 字节序一致。异常语义：exc 标记落在
   “首个 wmask 未覆盖 word”（k=4 表示落下一 beat 首字）。
3. **异常 beat 钳位**：line 对齐异常 beat 起始地址早于 `next_pc` 但覆盖其
   首字时（bundle 位于 line offset 4/8/12），异常标记钳位到 `next_pc`；完全
   早于 `next_pc` 的异常 beat 被忽略。该行为解决 4B 偏移 PC 与 128-b beat
   地址的交互，已在 `fetch_exc` 用例覆盖。
4. **陈旧起始字丢弃**：line beat 中地址 < `next_pc` 的 word 不写入/不占槽；
   `rd_base=next_pc` 作为写侧下界。解决起始偏移 4/8/12 时残留未消费 word
   阻塞环回绕的问题（否则 256 B 后必现假满）。
5. **`bf_data` 在 fetch-exc frame 驱动 0**（契约称“可用部分无关”）；
   DLC-01 frame 仅 `bf_data[31:0]=header`，高位 0；正常 frame bits ≥8L 置 0
   （比契约“可置 0”更严格，便于验证）。
6. **halt 语义**：DLC-01、header 未知异常、mid-bundle 异常、重定向 PC 非
   4B 对齐四类 frame 握手后均 halt 至下一次 flush/redirect（契约 §2.4/§2.6/
   §3.4/OQ-11）；halt 期间 FAB 仍可按空闲槽接收 fetch beat 但不产生帧，flush
   清空。`redirect_pc[1:0]!=0` 的 frame 在 flush 后的下一拍发出（flush 当拍
   不传输）。
7. **redirect 必须伴随 flush**：wrapper 中 `cf_redirect_vld` 与 `flush_in` 由
   外部同拍给出（测试也如此）；若仅 redirect 无 flush，wrapper 仍防御性清空
   FAB/framer 并以 redirect_pc 重启（不产生孤儿帧），BFI `flush` 输出不额外
   伪造。
8. **预测接缝为 stub**：`pred_hint_en=0`（默认/测试）完全关闭；使能时 hint
   只走显式 `bf_redirect_* + flush`（契约 §2.8/§8.3）。真实 BTB/BHT/RAS/
   pcfifo 预测器重定义与执行侧 CF 语义留 Pass 3/5；`pred_pc/
   pred_bundle_len/pred_bundle_vld` 仅为观测/PC 管线预留。
9. **C910 cause→EXC_CLASS 映射为临时方案**（tap 内 acc_err→1、pgflt→2、
   misalign→3、异常 beat wmask=0 保守）；OQ-8 已冻结枚举，最终 C910
   cause/CSR `mtval`/cause 对齐由 Pass 3/7 负责（契约 §2.5）。
10. **C910 内部 PC 为 halfword 地址的推断**：依据 `ct_ifu_pcgen.v:467`
    （bit3 每次 +1 = 16B line）、`ct_ifu_ifdp.v:1425`（`pc[2:0]` 8 位 onehot）
    与 `ct_iu_bju.v:673-681`（`pc[39:1]` halfword 运算）；tap 用
    `fetch_addr={vpc[PC_W-2:3],4'b0000}`、byte PC 隐含 `{vpc,1'b0}`。Pass 3
    接线需在真实 IFU 上复核 halfword 位序（h1 最低地址假设）与 way 选择时序。
11. **FAB word 释放条件**：同拍握手驱动 `rel_valid`，按 frame 范围清 tag 匹配
    的槽；`rel_nwords` 为 normal/mid-bundle-exc 的 L/4，DLC-01/header-unknown
    为 1，misaligned 为 0。BFI 握手完成前 word 保持有效且不可覆盖。
12. **单帧/单 bundle 顺序**：Framer 不重排；`flush`/redirect 清所有状态；无
    并发 framing。FAB 读窗只对 tag 匹配槽报 valid/exc，防别名 stale 数据。
13. **表 include 冲突规避（集成注记）**：D1 生成的
    `core/generated/nwisa_dec_tables.vh` 把函数包在 compilation-unit 级
    `ifndef NWISA_DEC_TABLES_VH` 内，同一编译单元中第二个 module 再
    `include` 会因 guard 跳过函数定义（已在临时测试复现：iverilog/verilator
    第二个 module 找不到 `nwisa_fmt_*`）。因此 D2 用 `d2_gen_fmt_lut.py` 从
    同一冻结 JSON 生成独立模块 `ct_nwisa_fmt_lut.v`（`--check` 字节一致），
    不再 `include` D1 vh；建议 D3/D4 集成时确认只由一个 module（或各模块
    独立编译单元/生成各自薄 LUT）include 该 vh。
14. **未覆盖/跳过项（如实）**：
    - 未运行 `ci/baseline` / `ci/floor`（orchestrator 未指派；且本 lane 零
      vendor 编辑，默认 RV64 构建/净表不变为构造性结论）；
    - 未做全 C910 top 仿真与真实 IFU splice（Pass 3 依赖）；
    - 未实现真实 BTB/BHT/RAS/pcfifo/BJU/guard CF 预测执行（Pass 3/5）；
    - 未做综合/timing signoff（仅结构时序注记 §4）；
    - 未 commit（用户约束）。

---

## 6. 文件清单（`git status` 本 lane 新增；无 commit）

```
 new file: core/rtl/ct_nwisa_fab.v
 new file: core/rtl/ct_nwisa_fmt_lut.v
 new file: core/rtl/ct_nwisa_bundle_framer.v
 new file: core/rtl/ct_nwisa_bfi_wrap.v
 new file: core/rtl/ct_nwisa_ifu_tap.v
 new file: core/tb/d2_gen_fmt_lut.py
 new file: core/tb/d2_fab_gen.py
 new file: core/tb/d2_fab_check.py
 new file: core/tb/tb_d2_fab.v
 new file: core/tb/run_d2_fab.sh
 new file: core/rtl/NWDEC-D2-REPORT.md
```

（工作树中另有 D1/D3/D4 等并行 lane 的文件，不属于本 lane；C910 vendor
文件本 lane 未触碰；`ct_nwisa_decode_core.v` 为 D3 并行产物，非本 lane 修改。）

## 7. FINAL 行汇总

```
NWDEC_D2_FAB FINAL frames=271 crossline=162 crosspage=4 redirects=4 flushes=98 stalled=42 errors=0
NWDEC_D2_BFI FINAL frames=271 dlc01_halt=2 fetch_exc=6 protocol_viol=0 errors=0
NWDEC_D2_INV FINAL checks=7606 violations=0
```
