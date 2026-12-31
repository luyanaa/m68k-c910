# Pass 3 关闭摘要（PC/长度/控制流元数据泛化）

> 状态：**CLOSED**（2026-12-31，HEAD `7e13131`）。
> 最终门禁：`NWDEC_P3_GATE FINAL errors=0 failures=none`（全量收口 runner
> `ci/nwisa/run_p3_closure.sh` rc=0，所有证据行来自真实执行日志）。

## 1. 交付链

| 阶段 | commit | 内容 |
|---|---|---|
| 裁决 | `cf24414` / `69b6bcf` | 13+11 裁决：byte-PC canonical `PC_W=40`（参数 40..64）、MMT 旁表、真实 IFU splice、A+C 混合中性 |
| 契约冻结 | `1c53293`（tag `pass3-contract-frozen`） | `core/rtl/P3-CONTRACT.md` v1.1a，1339 行信号级规格，零开放 STOP |
| P3-D | `40774a2` | `ct_nwisa_bju_pcfifo`（32 深/5-bit id/宽 pop 无截断）+ `ct_nwisa_bju_arm`（字节域目标数学、fault token、link=pc+len） |
| P3-B | `8593786` | 真实 IFU splice（18 site anchor spec）、tap 七假设取证（2 CORRECTED）、异常 PC 边界证明、redirect/pred adapter |
| P3-C | `df6094c` | MMT 99-bit 冷表 + 集中式分配器、26-bit sideband ID→IR→IS→ROB、`ct_nwisa_rob_pc`、`ct_nwisa_biq_view`、D4 meta tap、`nwisa_surgery.py` |
| 集成 | `74aadfc` | ct_core 全链接线、`ct_nwisa_pcf_create_adapter`（egress 创建 ≤2/拍） |
| P3-E | `37d0726` | `ci/nwisa/` 收口基础设施、真实 splice 元数据冒烟、gate 聚合器 |
| 修复关闭 | `7e13131` | 4 处生成内容编译缺陷 generator 层修复、mutex guard、build matrix 22/22 |

## 2. 最终门禁证据（独立复跑于修复后状态）

```
NWDEC_P3_TOKEN_IDENTITY cfg=none/SHADOW/SHADOW_P2/.../P2D ok=1   # 6/6，14 vendored 文件 × 6 配置 = 84 比较全等
NWDEC_P3_NWISA_SURGERY check=1 audit_errors=0                    # 生成确定性 + block audit 净
NWDEC_P3_BUILD_MATRIX FINAL checks=22 passed=22 failed=0         # 含 NWISA_C910 全芯片编译
NWDEC_P3_MMT FINAL ops=1854 alloc=1014 rel=640 max_occ=32 flush_clears=17 live_after_flush=0 errors=0
NWDEC_P3_PCFIFO FINAL depth=32 creates=2494 pops=1850 create_gated=502 errors=0
NWDEC_P3_BJU FINAL cases=5142 direct=1778 indirect=1651 misalign=1855 range_canon=782 link=874 errors=0
NWDEC_P3_FAULT FINAL cases=2028 csr_writes=0 errors=0            # Pass 7 边界无渗透
NWDEC_P3_BIQ FINAL vectors=412 fields=34608 mismatches=0 errors=0
NWDEC_P3_ROBPC FINAL cases=413 retires=413 mismatches=0 errors=0
NWDEC_P3_SIDEBAND FINAL uops=1200 checks=2745 violations=0
NWDEC_P3_TAP FINAL checks=1257 beats=59 errors=0
NWDEC_P3_SPLICE FINAL frames=11 bundles=11 uops=14 meta_matched=14 errors=0   # 真实 splice 元数据冒烟
NWDEC_P3_MUTEX matrix_combines=0 code_guard=1 errors=0           # 编译期互斥守卫生效
NWDEC_P3_GATE FINAL errors=0 failures=none
baseline 2/2 + floor 7/7 + shadow 5/5 rc=0；D1–D4 回归零失配（D4 GATE errors=0）。
```

## 3. Pass 3 实现的确切语义（防误读）

- **元数据面完整生效**：全宽 bundle PC（MMT 64-bit 存储/40-bit 有效）、7-bit len、
  CF kind、fault/trap 返回点公式、guard hint——产出/传输/可见/可断言，端到端
  冒烟一致。
- **冒烟构成**（诚实边界）：IFU 取指节拍为 P3-B C910 格式精确模型（非全 `ct_ifu_top`
  RTL，后者由生成确定性 + 编译矩阵静态覆盖）；vendor ID/IR/IS sideband 寄存器为
  RTL-real，写使能在文档化边界 TB 注入——**D4→IDU legacy 3-slot 指令/valid 桥
  未实现**，Pass 4 架构退休前必须补上。
- **不声称**：NWISA 架构执行/switch 完成（留 Pass 4/5/6/7）；guard 执行、物理
  写回、原子提交、异常交付均未做亦不伪称。

## 4. Pass 4/5/7 交接（刷新自 P3-E 报告）

- **Pass 4**：MMT 原地补全 + raw sidecar；Macro ROB 替换 normal-release；GROUP 原子
  提交 gating；中断 bundle 边界采样；fault_slot 仲裁；trap/fault 执行二分；
  **D4→IDU 写使能桥**（最高优先——冒烟去注入的前提）。
- **Pass 5**：BIQ src0/dst 物理 tag、`guard_pred` 谓词读、`link_we &= guard_true`、
  r31 物理写回、64 GPR/TEMP/SCRATCH/MERGE、真实 BTB/BHT/RAS。
- **Pass 7**：canonical 位级规则 + cause/mtval/CSR 终表（替换
  `ct_nwisa_bju_tgt_pred` provisional）、`rtu_cp0_epc/mtval` 映射、`nwisa_redirect_rtu/
  exc`/`boot_pc`/`restart_pc` tie 解除、特权上下文。

## 5. 过程记录

- P3-E 曾诚实红（`errors=1`）暴露 4 处编译缺陷——验证体系按设计工作；
  修复经原 lane（P3-C）generator 层完成，无手改生成物。
- 契约 typo `[80:73]→[80:74]`（v1.1a）由 RTL 差分显影，两 lane 实现本已一致。
