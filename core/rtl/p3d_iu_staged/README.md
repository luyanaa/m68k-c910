# P3-D staged IU integration blocks — PENDING P3-C GENERATION

本目录内容属于 **P3-D lane** 交付的 vendor IU anchor/site spec 与 staged
reference blocks，**不是受管 vendor 文件的最终生成物**。按契约 §10.2 / §12.1：

- 禁止 P3-D 手改 `C910_RTL_FACTORY/gen_rtl/iu/rtl/*`；所有 vendor
  `ifdef NWISA_FRONTEND` 插入必须由 **P3-C 单 owner** 的确定性 generator
  `core/generator/nwisa_surgery.py` 从 pristine legacy 行生成，并带
  DO-NOT-EDIT markers；默认构建展开 token 必须与基线一致。
- 本目录 `.vh` 文件是供 P3-C 转录 / 对照的参考块，块边界以
  `// @BLOCK <ID>_BEGIN` / `// @BLOCK <ID>_END` 标记；对应 anchor/动作在
  `core/rtl/p3d_iu_anchors.spec`（JSON）。
- P3-D 已用 `core/tb/nwisa_p3d_anchor_check.py` 验证全部 anchor 在 pristine
  vendor 文件中 exact-once 匹配、块标记存在；未修改任何 vendor 文件。
- 新 RTL 模块本 lane 直接交付：`core/rtl/ct_nwisa_bju_pcfifo.v`、
  `core/rtl/ct_nwisa_bju_arm.v`、`core/rtl/ct_nwisa_bju_tgt_pred.v`。
- 跨 top（`cpu/rtl/ct_core.v`）连线、`ct_iu_top` 叶端口到 IDU/RTU/IFU 的
  cross-top nets 由 P3-C 单 owner 合入；叶端口清单见 spec 的 `leaf_ports`
  与 `P3-D-REPORT.md` handoff 节。
