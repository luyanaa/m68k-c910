# Elbrus E2K 研究报告（2026-12-28）

> 来源：explorer lane `elbrus-research`。来源质量分级：[MCST-primary] 官方文档/
> 书籍、 [reverse+probed] OpenE2K relcc2 逆向+真机探测（位级最准）、
> [docs-community] nrdmn/elbrus-docs、[hw] 实测、[vendor-claim] 宣传、[commentary] 第三方。

## 1. 宽指令编码

- 宽指令 8B 对齐、**8–64 字节**变长（1–8 个双字），32-bit 字 + 16-bit 半音节混合。
- 首字永远是 **HS header**，完整描述长度与结构——无需预译码即可进 I-cache。
- HS 位图（v3–v7，逆向+真机确认）：
  - `mdl[3:0]` 中点指针（前半字数-1）；`lng[2:0]` 长度（双字数-1）；
    `nop[2:0]` **编译器请求的停顿周期数**；`lm` loop mode；
    `s`/`c[0]`/`c[1]` SS/CS0/CS1 存在位；`cd[1:0]`/`pl[1:0]` CDS/PLS 数量；
    `ale[5:0]`/`al[5:0]` ALES/ALS 存在位图。
- 音节类型表：

| 音节 | 功能 | 上限/宽指令 | 宽度 |
|---|---|---|---|
| HS | header | 1 | 32 |
| SS | 短控制：ct 条件/ipd 预取深度/loop 控制/AAS 存在位 | 1 | 32 |
| ALS | 算术逻辑操作（channel 0–5 各一） | 6 | 32 |
| ALES | ALS 扩展半音节（opcode2/扩展操作数） | 4–6 | 16 |
| CS0/CS1 | 控制转移准备（disp/call/setwd/wait/MAS…） | 2 | 32 |
| AAS | 数组预取搬运 mova | 6 | 16 |
| LTS | 字面量（32-bit 或半个 64-bit） | 4 字 | 32 |
| PLS | 谓词逻辑操作 | 3 | 32 |
| CDS | 每 channel 守卫谓词项（每项 16bit 可守 3 channel） | 3 字=6 项 | 32 |

- **两端打包**：前段固定顺序（HS→SS→ALS0-5→CS0→ALES2/5 共享字→CS1），
  后段从尾部倒填（CDS→PLS→LTS），中段 16-bit 半音节对，空隙可不用。
  `mdl` 中点指针 O(1) 定位。DeMone 称之为 "VLI-CISC"——字段位置随音节
  存在性变化，译码复杂度的代价。
- 字面量共享池：src1 免费编码 0–31；src2 免费 0–15；16-bit 半个 LTS、
  32-bit 一个、64-bit 两个；**最多 4 个 LTS 字全 bundle 共享**。无负短立即数、
  无 scaled index、无 reg+reg+disp。
- 真实代码极少到 16 字（libc/SQLite 中 0.02–0.13%）→ 64B 上限足够。
- 实际发射宽度 = **6 个 ALU channel**；「25 ops/cycle」是营销计数
  （向量拆分+PLU/QP/AAU 都算）。load→use 3 拍、mul/FP 4 拍、div 11–18 拍。

## 2. 谓词模型

- **32 个谓词寄存器，每个 = 值位 + tag 位**（2 bit）；`%pcnt0-15` 循环序曲
  计数谓词、`%lcntex`、`%spred`、`%MLOCK`、`%dt_alN` 等硬件特殊谓词。
- 守卫不在 ALS opcode 里，而在 CDS 的 16-bit RLP/MRGC 项：3-bit channel 掩码
  + 每 channel 极性位 + 谓词号。**16 bit 守卫最多 3 个 ALU 操作**（比 per-op
  谓词域省 ~10×）。
- 谓词为假时：不写结果、不访存（地址 0 也不 fault）、操作数不检查、
  读者不停顿。诊断谓词下非推测操作 SIGILL。
- 谓词逻辑 PLS：4 ELP + 3 CLP/MLP，2 输入布尔，**级联限 2 级**。
  比较指令直接写谓词，一个宽指令最多 4 个比较。
- 谓词旋转：`setbp psz=P` 使 `%pred0..P` 成环，`abp` 每迭代推进——
  软件流水每次迭代得到新谓词。
- 调用时谓词文件由硬件 chain stack 免费保存/恢复（callee 继承副本）。
- **无延迟槽**；转移与准备分离：`disp/movtd` 写 CTPR1-3（64-bit 目标寄存器），
  `ct/call` 条件转移，两者可相距任意远；`ipd` 预取深度替代分支预测器
  （v7 之前**无硬件分支预测**）。

## 3. 寄存器模型

- **256 × 64-bit 统一整数/FP 寄存器** = 32 global + 224 过程栈滑动窗口。
- 窗口：`setwd wsz=N`（对为单位，最大 112 对）；`call wbs=W` 移交；
  **溢出/下溢由硬件自动 spill/fill 到内存**。空调用+返回 ~14 拍。
- 旋转基址：`setbn rsz/rbs/rcur` 定义 `%b[]` 环；`abn` 每迭代推进一对——
  同名 `%b[k]` 每次迭代指向新物理寄存器，**免硬件 rename 的软件流水**。
  lcc NPB kernel 用到 `%b[127]`/64 对环；单指令循环达 1 迭代/拍零成本回边。
- 操作数字节高 2–3 bit 是寄存器类别选择（%b/%r/小立即数/%g）——
  8-bit 操作数域支持 256+ 寄存器 + 立即数复用。
- 三个硬件栈：用户栈/过程窗口栈/chain 返回栈（安全特性 + 移植复杂度）。
- 循环：`%lsr`（lcnt/ecnt/pcnt/strmd/semc）+ `%ilcr`；loop_mode 单宽指令循环
  每拍一迭代；store 有 strmd/semc 窗口抑制防止越界写。
- AAU 数组预取：异步单元，L2 供数 9–13 拍，仅 loop_mode 规则循环有效。

## 4. 推测、内存模型、顺序执行

- **无 OoO、无硬件 rename、无动态调度**——全部静态。但有硬件 interlock/
  scoreboard 保底正确性（编译器只优化距离）。
- 控制推测：ALS bit31 `,sm`；失败产生**诊断值**（每 32-bit 半字 2-bit tag +
  bit30 标记）；非推测消费者 trap，推测消费者传播；`%dt_alN` + `rbranch`
  跳补偿代码。
- 数据推测：lock load 在 DAM 表记录地址，store overlap 清除；check load
  验证，`%MLOCK` 置位则 `rbranch` 补偿重载。
- 内存模型**弱序**：store→load 重排可见（litmus 实测）；同 bundle 内访存
  按 channel 排序（ALC2 先于 ALC5）而非程序序；seq_cst 必须显式 `wait`。
- 原子 = lock-load/unlock-store + `%MLOCK` 重试循环（非 LL/SC），
  无竞争 RMW ~18–22 拍。

## 5. 二进制翻译 Lintel / RTC

- Lintel = 系统级（整 OS guest）；RTC = 应用级（x86 Linux 二进制，宿主内核
  处理 syscall，开销更低）。
- **自适应多级翻译**：解释器（100 周期/指令）→ 模板 trace 翻译
  （~1200 周期，质量 0.18）→ O0 region（~15k 周期，质量 0.58）→
  O1 region（~500k 周期，质量 1.0，后台线程软件流水/全局调度/if-conversion）。
  翻译缓存复用，热度计数晋升。
- **硬件为翻译而生**：双地址空间、x86 段寄存器加载（60 个专用操作）、
  ALU 直接产 x86 flags、flags→谓词 cctop、x87 80-bit + 旋转 %bgr 栈、
  LOCK 处理、自修改代码/双空间 TLB、`el_binary` syscall。
- 性能宣传 ~80% native [vendor-claim]；独立测试 dav1d/GTA 平均 ~87%（RTC）、
  Lintel 约一半。
- 三种进程模式互斥：普通 64-bit / 保护模式（128-bit 描述符指针+硬件 tag，
  独立 libc /lib128，不能 int↔pointer cast）/ 翻译模式（binco）。

## 6. 成败评价（公开评论）

成功：显式并行+宽寄存器文件（每晶体管峰值高、低功耗）；谓词规模化
（lcc 47% 宽指令用谓词）；旋转窗口+loop mode（E2K 最强架构思想）；
为翻译而生的硬件；保护模式内存安全；显式推测+硬件止损；跨代架构稳定。

失败/批评：**编译器复杂度是主导成本**（音节位置数据相关="VLI-CISC"，关键
路径 mux；lcc 闭源唯一生产编译器）；暴露延迟无 OoO（分支密集代码远低于
峰值）；代码膨胀；内存模型过松的移植风险；bundle 约束清单长；历史超标
宣传（2000 年声称 1.2GHz/35W/135 SPECint95 从未实现——实际 2010 年
~500MHz）。**v7 才加分支预测器**。

## 7. 给新 VLIW ISA 设计者的可操作编码事实（17 条，原文摘录要点）

1. header-first 自描述可行；presence bitmap+count 比 IA-64 模板表便宜。
2. 两端打包 vs 固定偏移：若在意译码关键路径，优先固定槽位。
3. bundle 上限 64B（16 字）足够；长度单位 8B，3-bit 长度域。
4. **守卫面与 opcode 面分离**：16-bit 项守 3 channel，谓词逻辑独立音节
   （4 ELP+3 CLP 是验证过的预算）。
5. 每 header 3-bit nop/stall 域 + **必须有硬件 interlock**（纯编译器责任制
   是移植噩梦）。
6. 发射槽少而对称；E2K 的非对称 channel（load 仅 0/2/3/5、store 仅 2/5、
   div 仅 5）制造了长串 bundling 限制。
7. 免费小立即数 + 共享字面量池（上限 4 字）模式可抄，但要修掉负立即数/
   scaled index 缺失。
8. 谓词 32×2bit；跨调用免费保存恢复使 if-conversion 跨函数可行。
9. 操作数字节带 2–3 bit 类别前缀（窗口/全局/小立即数），不要平坦 8-bit 寄存器号。
10. **旋转寄存器是软件流水的关键**：环基址+每迭代推进+循环计数器+
    loop_mode+零成本回边 = 单指令循环 1 迭代/拍。架构状态开销很小。
11. 调用/窗口机制放进 ISA 而非 ABI；但别让硬件为窗口尺寸细节 mismatch
    乱 trap——或者干脆只要旋转不要硬件窗口。
12. 推测 = 每操作 1 bit + tag poison + check/恢复指令；poison 用独立 tag 面，
    不要只放数据值位。
13. 不要依赖隐式 ordering；定义明确默认模型 + 单一 fence。
14. lock/unlock 原子可行但 LL/SC 更干净。
15. **分支 prepare/transfer 分离，不要延迟槽**；CTPR 带 prefetch-depth 提示
    替代预测器（对我们的 OoO 后端：后端已有预测器，此机制降级为 hint）。
16. ISA 显式版本化；新特性用不复用旧域的宽度。
17. 从第一天公布机器可读的 reservation 表（哪些操作占用哪些槽/域），
    保持约束集小而规整。

## 对 NWISA 的直接启示（我方分析）

- E2K 的 `%b[]` 旋转环 + `@n` 式局部引用思想高度互补：旋转解决**跨迭代**
  重命名，局部引用解决**迭代内**数据流。NWISA 在 OoO 后端上两者都可以
  退化为 rename 提示——硬件已有真 rename，旋转环的价值主要是编译器
  抽象而非硬件必需（待与 Itanium rrb 研究对比后定）。
- E2K 无分支预测在分支密集代码上的失败，恰好证明我们「OoO 后端 +
  显式并行前端」路线的合理性：硬件预测/调度兜底，编译器提示增益。
- 两端打包的 "VLI-CISC" 批评直接指导 Q1：**倾向固定槽位 + header presence，
  字段位置不随存在性漂移**（译码关键路径优先，牺牲一点密度）。
- 守卫面/CDS 分离设计可抄，但映射到后端是 SEL_CMOV µop，无需 per-op
  谓词硬件执行。
