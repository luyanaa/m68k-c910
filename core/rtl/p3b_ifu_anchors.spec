{
 "default_token_identity_ok": 1,
 "define": "NWISA_FRONTEND",
 "files": [
  {
   "anchor_note": "anchors match pristine ct_ifu_top.v exact-once after trailing-space rstrip; all inserted lines are inside `ifdef NWISA_FRONTEND or the legacy line is preserved in the `else branch",
   "define": "NWISA_FRONTEND",
   "path": "C910_RTL_FACTORY/gen_rtl/ifu/rtl/ct_ifu_top.v",
   "reproduce": "python3 core/tb/p3b_ifu_surgery.py --check",
   "sites": [
    {
     "action": "insert_before",
     "anchor": [
      "  biu_ifu_rd_data,"
     ],
     "id": "P3B-IFU-TOP-01",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  nwisa_bf_ready,",
      "  nwisa_bf_valid,",
      "  nwisa_bf_data,",
      "  nwisa_bf_len_bytes,",
      "  nwisa_bf_pc,",
      "  nwisa_bf_fetch_exc_vld,",
      "  nwisa_bf_fetch_exc_vec,",
      "  nwisa_bf_redirect_vld,",
      "  nwisa_bf_redirect_pc,",
      "  nwisa_bf_flush,",
      "  nwisa_redirect_bju_vld,",
      "  nwisa_redirect_bju_pc,",
      "  nwisa_redirect_rtu_vld,",
      "  nwisa_redirect_rtu_pc,",
      "  nwisa_redirect_exc_vld,",
      "  nwisa_redirect_exc_pc,",
      "  nwisa_flush,",
      "  nwisa_restart_pc,",
      "  nwisa_boot_pc,",
      "  nwisa_pred_hint_en,",
      "  nwisa_pred_pc,",
      "  nwisa_pred_bundle_len,",
      "  nwisa_pred_bundle_vld,",
      "  nwisa_redirect_misaligned,",
      "  nwisa_redirect_pc_mon,",
      "  nwisa_redirect_err,",
      "`endif"
     ],
     "note": "P3-B NWISA_FRONTEND additive top-level ports (port list)"
    },
    {
     "action": "insert_before",
     "anchor": [
      "input   [127:0]  biu_ifu_rd_data;                     "
     ],
     "id": "P3B-IFU-TOP-02",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "input            nwisa_bf_ready;",
      "output           nwisa_bf_valid;",
      "output [511:0]   nwisa_bf_data;",
      "output [6:0]     nwisa_bf_len_bytes;",
      "output [39:0]    nwisa_bf_pc;",
      "output           nwisa_bf_fetch_exc_vld;",
      "output [4:0]     nwisa_bf_fetch_exc_vec;",
      "output           nwisa_bf_redirect_vld;",
      "output [39:0]    nwisa_bf_redirect_pc;",
      "output           nwisa_bf_flush;",
      "input            nwisa_redirect_bju_vld;",
      "input  [39:0]    nwisa_redirect_bju_pc;",
      "input            nwisa_redirect_rtu_vld;",
      "input  [39:0]    nwisa_redirect_rtu_pc;",
      "input            nwisa_redirect_exc_vld;",
      "input  [39:0]    nwisa_redirect_exc_pc;",
      "input            nwisa_flush;",
      "input  [39:0]    nwisa_restart_pc;",
      "input  [39:0]    nwisa_boot_pc;",
      "input            nwisa_pred_hint_en;",
      "output [39:0]    nwisa_pred_pc;",
      "output [6:0]     nwisa_pred_bundle_len;",
      "output           nwisa_pred_bundle_vld;",
      "output           nwisa_redirect_misaligned;",
      "output [39:0]    nwisa_redirect_pc_mon;",
      "output           nwisa_redirect_err;",
      "`endif"
     ],
     "note": "P3-B NWISA_FRONTEND additive port direction declarations"
    },
    {
     "action": "insert_before",
     "anchor": [
      "wire             ibctrl_ipctrl_stall;                 "
     ],
     "id": "P3B-IFU-TOP-03",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "// ---- P3-B NWISA IFU splice internal nets (NWISA_FRONTEND only) ----",
      "localparam NWISA_PC_W = 40;",
      "wire             nwisa_if_stall;",
      "wire             nwisa_tap_valid;",
      "wire [127:0]     nwisa_tap_data;",
      "wire [NWISA_PC_W-1:0] nwisa_tap_addr;",
      "wire [3:0]       nwisa_tap_wmask;",
      "wire             nwisa_tap_exc_vld;",
      "wire [4:0]       nwisa_tap_exc_vec;",
      "wire [2:0]       nwisa_tap_line_off;",
      "wire [15:0]      nwisa_h1, nwisa_h2, nwisa_h3, nwisa_h4;",
      "wire [15:0]      nwisa_h5, nwisa_h6, nwisa_h7, nwisa_h8;",
      "wire             nwisa_way0_hit;",
      "wire             nwisa_tap_acc_err;",
      "wire             nwisa_tap_pgflt;",
      "wire             nwisa_tap_misalign;",
      "wire             nwisa_fetch_ready;",
      "wire             nwisa_cf_redirect_vld;",
      "wire [NWISA_PC_W-1:0] nwisa_cf_redirect_pc;",
      "wire             nwisa_ad_flush_out;",
      "wire [NWISA_PC_W-1:0] nwisa_ad_restart_pc;",
      "wire             nwisa_vendor_redirect_vld;",
      "wire [NWISA_PC_W-2:0] nwisa_vendor_redirect_half_pc;",
      "wire [23:0]      nwisa_vendor_redirect_hi24;",
      "wire             nwisa_pcgen_chgflw_vld;",
      "wire [38:0]      nwisa_pcgen_chgflw_pc;",
      "wire             nwisa_legacy_ib_pipedown_gateclk;",
      "wire [72:0]      nwisa_legacy_ib_inst0_data;",
      "wire             nwisa_legacy_ib_inst0_vld;",
      "wire [72:0]      nwisa_legacy_ib_inst1_data;",
      "wire             nwisa_legacy_ib_inst1_vld;",
      "wire [72:0]      nwisa_legacy_ib_inst2_data;",
      "wire             nwisa_legacy_ib_inst2_vld;",
      "wire [6:0]       nwisa_mon_fab_occ;",
      "wire             nwisa_mon_halted;",
      "wire [NWISA_PC_W-1:0] nwisa_mon_next_pc;",
      "wire             nwisa_unused_ok;",
      "`endif"
     ],
     "note": "P3-B NWISA_FRONTEND internal wire declarations"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .icache_if_ifdp_precode0        (icache_if_ifdp_precode0       ),"
     ],
     "id": "P3B-IFU-TOP-04",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .icache_if_ifdp_precode0        (32'b0                         ),",
      "`else",
      "  .icache_if_ifdp_precode0        (icache_if_ifdp_precode0       ),",
      "`endif"
     ],
     "note": "ifdp precode input tied to 0 in NWISA build (no legacy RVC branch precode)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .icache_if_ifdp_precode1        (icache_if_ifdp_precode1       ),"
     ],
     "id": "P3B-IFU-TOP-05",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .icache_if_ifdp_precode1        (32'b0                         ),",
      "`else",
      "  .icache_if_ifdp_precode1        (icache_if_ifdp_precode1       ),",
      "`endif"
     ],
     "note": "ifdp precode input tied to 0 in NWISA build"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .l1_refill_ifdp_precode         (l1_refill_ifdp_precode        ),"
     ],
     "id": "P3B-IFU-TOP-06",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .l1_refill_ifdp_precode         (32'b0                         ),",
      "`else",
      "  .l1_refill_ifdp_precode         (l1_refill_ifdp_precode        ),",
      "`endif"
     ],
     "note": "ifdp refill precode input tied to 0 in NWISA build"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ibuf_ibctrl_stall                  (ibuf_ibctrl_stall                 ),"
     ],
     "id": "P3B-IFU-TOP-07",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ibuf_ibctrl_stall                  (nwisa_if_stall                     ),",
      "`else",
      "  .ibuf_ibctrl_stall                  (ibuf_ibctrl_stall                 ),",
      "`endif"
     ],
     "note": "ibctrl stall input = NWISA fetch backpressure (legacy ibuf full ignored)"
    },
    {
     "action": "wrap_ifdef_block",
     "anchor": [
      "  .lbuf_ibctrl_stall                  (lbuf_ibctrl_stall                 ),",
      "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),"
     ],
     "id": "P3B-IFU-TOP-08",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .lbuf_ibctrl_stall                  (nwisa_if_stall                     ),",
      "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),",
      "`else",
      "  .lbuf_ibctrl_stall                  (lbuf_ibctrl_stall                 ),",
      "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),",
      "`endif"
     ],
     "note": "ibctrl lbuf stall input = NWISA fetch backpressure (same anchor context as ibctrl instance)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ifu_idu_ib_pipedown_gateclk        (ifu_idu_ib_pipedown_gateclk       ),"
     ],
     "id": "P3B-IFU-TOP-09",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ifu_idu_ib_pipedown_gateclk        (nwisa_legacy_ib_pipedown_gateclk  ),",
      "`else",
      "  .ifu_idu_ib_pipedown_gateclk        (ifu_idu_ib_pipedown_gateclk       ),",
      "`endif"
     ],
     "note": "route legacy ibctrl gateclk to internal net, gated at output in NWISA"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ifu_idu_ib_inst0_data            (ifu_idu_ib_inst0_data           ),"
     ],
     "id": "P3B-IFU-TOP-10",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ifu_idu_ib_inst0_data            (nwisa_legacy_ib_inst0_data      ),",
      "`else",
      "  .ifu_idu_ib_inst0_data            (ifu_idu_ib_inst0_data           ),",
      "`endif"
     ],
     "note": "route legacy ibdp inst0 data to internal net (NWISA ties off ID stream)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ifu_idu_ib_inst0_vld             (ifu_idu_ib_inst0_vld            ),"
     ],
     "id": "P3B-IFU-TOP-11",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ifu_idu_ib_inst0_vld             (nwisa_legacy_ib_inst0_vld       ),",
      "`else",
      "  .ifu_idu_ib_inst0_vld             (ifu_idu_ib_inst0_vld            ),",
      "`endif"
     ],
     "note": "route legacy ibdp inst0 vld to internal net (NWISA ties off ID stream)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ifu_idu_ib_inst1_data            (ifu_idu_ib_inst1_data           ),"
     ],
     "id": "P3B-IFU-TOP-12",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ifu_idu_ib_inst1_data            (nwisa_legacy_ib_inst1_data      ),",
      "`else",
      "  .ifu_idu_ib_inst1_data            (ifu_idu_ib_inst1_data           ),",
      "`endif"
     ],
     "note": "route legacy ibdp inst1 data to internal net (NWISA ties off ID stream)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ifu_idu_ib_inst1_vld             (ifu_idu_ib_inst1_vld            ),"
     ],
     "id": "P3B-IFU-TOP-13",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ifu_idu_ib_inst1_vld             (nwisa_legacy_ib_inst1_vld       ),",
      "`else",
      "  .ifu_idu_ib_inst1_vld             (ifu_idu_ib_inst1_vld            ),",
      "`endif"
     ],
     "note": "route legacy ibdp inst1 vld to internal net (NWISA ties off ID stream)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ifu_idu_ib_inst2_data            (ifu_idu_ib_inst2_data           ),"
     ],
     "id": "P3B-IFU-TOP-14",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ifu_idu_ib_inst2_data            (nwisa_legacy_ib_inst2_data      ),",
      "`else",
      "  .ifu_idu_ib_inst2_data            (ifu_idu_ib_inst2_data           ),",
      "`endif"
     ],
     "note": "route legacy ibdp inst2 data to internal net (NWISA ties off ID stream)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ifu_idu_ib_inst2_vld             (ifu_idu_ib_inst2_vld            ),"
     ],
     "id": "P3B-IFU-TOP-15",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ifu_idu_ib_inst2_vld             (nwisa_legacy_ib_inst2_vld       ),",
      "`else",
      "  .ifu_idu_ib_inst2_vld             (ifu_idu_ib_inst2_vld            ),",
      "`endif"
     ],
     "note": "route legacy ibdp inst2 vld to internal net (NWISA ties off ID stream)"
    },
    {
     "action": "wrap_ifdef_line",
     "anchor": [
      "  .ibctrl_ibuf_create_vld           (ibctrl_ibuf_create_vld          ),"
     ],
     "id": "P3B-IFU-TOP-16",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .ibctrl_ibuf_create_vld           (1'b0                            ),",
      "`else",
      "  .ibctrl_ibuf_create_vld           (ibctrl_ibuf_create_vld          ),",
      "`endif"
     ],
     "note": "NWISA: suppress legacy IBUF entry creation (ibuf stays empty; no IF stall)"
    },
    {
     "action": "wrap_ifdef_block",
     "anchor": [
      "  .rtu_ifu_chgflw_pc                    (rtu_ifu_chgflw_pc                   ),",
      "  .rtu_ifu_chgflw_vld                   (rtu_ifu_chgflw_vld                  ),"
     ],
     "id": "P3B-IFU-TOP-17",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "  .rtu_ifu_chgflw_pc                    (nwisa_pcgen_chgflw_pc               ),",
      "  .rtu_ifu_chgflw_vld                   (nwisa_pcgen_chgflw_vld              ),",
      "`else",
      "  .rtu_ifu_chgflw_pc                    (rtu_ifu_chgflw_pc                   ),",
      "  .rtu_ifu_chgflw_vld                   (rtu_ifu_chgflw_vld                  ),",
      "`endif"
     ],
     "note": "pcgen NWISA byte-PC redirect drive via rtu chgflw port (39-bit halfword PC, higher priority than legacy iu)"
    },
    {
     "action": "insert_before",
     "anchor": [
      "// &ModuleEnd; @344"
     ],
     "id": "P3B-IFU-TOP-18",
     "new_lines": [
      "`ifdef NWISA_FRONTEND",
      "// ===== P3-B NWISA IFU splice (spec: core/rtl/p3b_ifu_anchors.spec) =====",
      "// Tap way mux: same way0-hit select used by ct_ifu_ipdp (ipdp.v:2478,",
      "// 2671-2678); ifdp halfword split ct_ifu_ifdp.v:893-935.",
      "assign nwisa_way0_hit = ipctrl_ipdp_icache_way0_hit;",
      "assign nwisa_h1 = nwisa_way0_hit ? {ifdp_ipdp_h1_inst_high_way0, ifdp_ipdp_h1_inst_low_way0} : {ifdp_ipdp_h1_inst_high_way1, ifdp_ipdp_h1_inst_low_way1};",
      "assign nwisa_h2 = nwisa_way0_hit ? {ifdp_ipdp_h2_inst_high_way0, ifdp_ipdp_h2_inst_low_way0} : {ifdp_ipdp_h2_inst_high_way1, ifdp_ipdp_h2_inst_low_way1};",
      "assign nwisa_h3 = nwisa_way0_hit ? {ifdp_ipdp_h3_inst_high_way0, ifdp_ipdp_h3_inst_low_way0} : {ifdp_ipdp_h3_inst_high_way1, ifdp_ipdp_h3_inst_low_way1};",
      "assign nwisa_h4 = nwisa_way0_hit ? {ifdp_ipdp_h4_inst_high_way0, ifdp_ipdp_h4_inst_low_way0} : {ifdp_ipdp_h4_inst_high_way1, ifdp_ipdp_h4_inst_low_way1};",
      "assign nwisa_h5 = nwisa_way0_hit ? {ifdp_ipdp_h5_inst_high_way0, ifdp_ipdp_h5_inst_low_way0} : {ifdp_ipdp_h5_inst_high_way1, ifdp_ipdp_h5_inst_low_way1};",
      "assign nwisa_h6 = nwisa_way0_hit ? {ifdp_ipdp_h6_inst_high_way0, ifdp_ipdp_h6_inst_low_way0} : {ifdp_ipdp_h6_inst_high_way1, ifdp_ipdp_h6_inst_low_way1};",
      "assign nwisa_h7 = nwisa_way0_hit ? {ifdp_ipdp_h7_inst_high_way0, ifdp_ipdp_h7_inst_low_way0} : {ifdp_ipdp_h7_inst_high_way1, ifdp_ipdp_h7_inst_low_way1};",
      "assign nwisa_h8 = nwisa_way0_hit ? {ifdp_ipdp_h8_inst_high_way0, ifdp_ipdp_h8_inst_low_way0} : {ifdp_ipdp_h8_inst_high_way1, ifdp_ipdp_h8_inst_low_way1};",
      "assign nwisa_tap_acc_err  = ifdp_ipdp_acc_err | ipdp_ipctrl_ip_expt_vld;",
      "assign nwisa_tap_pgflt    = ifdp_ipdp_mmu_pgflt;",
      "// halfword PC bit0 = byte PC bit1: non-4B source -> FETCH_MISALIGNED",
      "assign nwisa_tap_misalign = ifdp_ipdp_vpc[0];",
      "",
      "ct_nwisa_ifu_tap #(.PC_W(NWISA_PC_W)) u_nwisa_ifu_tap (",
      "  .ifu_tap_vld          (ipctrl_ipdp_pipe_vld),",
      "  .ifu_tap_vpc_hw       (ifdp_ipdp_vpc[NWISA_PC_W-2:0]),",
      "  .ifu_tap_h1           (nwisa_h1),",
      "  .ifu_tap_h2           (nwisa_h2),",
      "  .ifu_tap_h3           (nwisa_h3),",
      "  .ifu_tap_h4           (nwisa_h4),",
      "  .ifu_tap_h5           (nwisa_h5),",
      "  .ifu_tap_h6           (nwisa_h6),",
      "  .ifu_tap_h7           (nwisa_h7),",
      "  .ifu_tap_h8           (nwisa_h8),",
      "  .ifu_tap_acc_err      (nwisa_tap_acc_err),",
      "  .ifu_tap_mmu_pgflt    (nwisa_tap_pgflt),",
      "  .ifu_tap_exc_misalign (nwisa_tap_misalign),",
      "  .fetch_valid          (nwisa_tap_valid),",
      "  .fetch_data           (nwisa_tap_data),",
      "  .fetch_addr           (nwisa_tap_addr),",
      "  .fetch_wmask          (nwisa_tap_wmask),",
      "  .fetch_exc_vld        (nwisa_tap_exc_vld),",
      "  .fetch_exc_vec        (nwisa_tap_exc_vec),",
      "  .tap_line_half_offset (nwisa_tap_line_off)",
      ");",
      "// Backpressure maps fetch_valid && !fetch_ready into the vendor IB stall",
      "// (ibctrl ibuf_ibctrl_stall / lbuf_ibctrl_stall inputs), which stalls",
      "// ifctrl/pcgen/ipdp/ibdp coherently (see P3-B-REPORT).",
      "assign nwisa_if_stall = nwisa_tap_valid & ~nwisa_fetch_ready;",
      "",
      "ct_nwisa_redirect_adapter #(.PC_W(NWISA_PC_W)) u_nwisa_redirect_adapter (",
      "  .clk                     (forever_cpuclk),",
      "  .cpurst_b                (cpurst_b),",
      "  .flush_in                (nwisa_flush),",
      "  .restart_pc_in           (nwisa_restart_pc),",
      "  .bju_redirect_vld        (nwisa_redirect_bju_vld),",
      "  .bju_redirect_pc         (nwisa_redirect_bju_pc),",
      "  .rtu_redirect_vld        (nwisa_redirect_rtu_vld),",
      "  .rtu_redirect_pc         (nwisa_redirect_rtu_pc),",
      "  .exc_redirect_vld        (nwisa_redirect_exc_vld),",
      "  .exc_redirect_pc         (nwisa_redirect_exc_pc),",
      "  .cf_redirect_vld         (nwisa_cf_redirect_vld),",
      "  .cf_redirect_pc          (nwisa_cf_redirect_pc),",
      "  .flush_out               (nwisa_ad_flush_out),",
      "  .restart_pc              (nwisa_ad_restart_pc),",
      "  .vendor_redirect_vld     (nwisa_vendor_redirect_vld),",
      "  .vendor_redirect_half_pc (nwisa_vendor_redirect_half_pc),",
      "  .vendor_redirect_hi24    (nwisa_vendor_redirect_hi24),",
      "  .misaligned_redirect     (nwisa_redirect_misaligned),",
      "  .last_redirect_pc        (nwisa_redirect_pc_mon),",
      "  .redirect_err            (nwisa_redirect_err)",
      ");",
      "",
      "ct_nwisa_bfi_wrap #(.PC_W(NWISA_PC_W)) u_nwisa_bfi_wrap (",
      "  .clk                 (forever_cpuclk),",
      "  .cpurst_b            (cpurst_b),",
      "  .bf_valid            (nwisa_bf_valid),",
      "  .bf_ready            (nwisa_bf_ready),",
      "  .bf_data             (nwisa_bf_data),",
      "  .bf_len_bytes        (nwisa_bf_len_bytes),",
      "  .bf_pc               (nwisa_bf_pc),",
      "  .bf_fetch_exc_vld    (nwisa_bf_fetch_exc_vld),",
      "  .bf_fetch_exc_vec    (nwisa_bf_fetch_exc_vec),",
      "  .bf_redirect_vld     (nwisa_bf_redirect_vld),",
      "  .bf_redirect_pc      (nwisa_bf_redirect_pc),",
      "  .flush               (nwisa_bf_flush),",
      "  .flush_in            (nwisa_ad_flush_out),",
      "  .cf_redirect_vld     (nwisa_cf_redirect_vld),",
      "  .cf_redirect_pc      (nwisa_cf_redirect_pc),",
      "  .restart_pc          (nwisa_ad_restart_pc),",
      "  .boot_pc             (nwisa_boot_pc),",
      "  .pred_hint_en        (nwisa_pred_hint_en),",
      "  .pred_hint_vld       (1'b0),",
      "  .pred_hint_target_pc ({NWISA_PC_W{1'b0}}),",
      "  .pred_pc             (nwisa_pred_pc),",
      "  .pred_bundle_len     (nwisa_pred_bundle_len),",
      "  .pred_bundle_vld     (nwisa_pred_bundle_vld),",
      "  .fetch_valid         (nwisa_tap_valid),",
      "  .fetch_ready         (nwisa_fetch_ready),",
      "  .fetch_data          (nwisa_tap_data),",
      "  .fetch_addr          (nwisa_tap_addr),",
      "  .fetch_wmask         (nwisa_tap_wmask),",
      "  .fetch_exc_vld       (nwisa_tap_exc_vld),",
      "  .fetch_exc_vec       (nwisa_tap_exc_vec),",
      "  .mon_fab_occ_words   (nwisa_mon_fab_occ),",
      "  .mon_halted          (nwisa_mon_halted),",
      "  .mon_next_pc         (nwisa_mon_next_pc)",
      ");",
      "",
      "// NWISA byte-PC redirect -> vendor pcgen rtu chgflw port (39-bit halfword,",
      "// high PC bits zero via rtu path; misaligned redirects are NOT sent to",
      "// pcgen, they go only to the BFI framer FETCH_MISALIGNED halt frame;",
      "// hi24 is required 0 for v1 PC_W=40).",
      "assign nwisa_pcgen_chgflw_vld = nwisa_vendor_redirect_vld & ~(|nwisa_vendor_redirect_hi24);",
      "assign nwisa_pcgen_chgflw_pc  = nwisa_vendor_redirect_half_pc[38:0];",
      "",
      "// Legacy RVC IBUF/IBDP -> ID instruction stream tie-off: NWISA ID",
      "// boundary is driven by BFI->D2->D3->D4 (P3-C), not this legacy stream.",
      "assign ifu_idu_ib_inst0_data = 73'b0;",
      "assign ifu_idu_ib_inst0_vld  = 1'b0;",
      "assign ifu_idu_ib_inst1_data = 73'b0;",
      "assign ifu_idu_ib_inst1_vld  = 1'b0;",
      "assign ifu_idu_ib_inst2_data = 73'b0;",
      "assign ifu_idu_ib_inst2_vld  = 1'b0;",
      "assign ifu_idu_ib_pipedown_gateclk = 1'b0;",
      "// Lint-only consumption of diagnostic/legacy-isolation nets (no fanout).",
      "assign nwisa_unused_ok = (^nwisa_tap_line_off) ^ (^nwisa_mon_fab_occ) ^",
      "    nwisa_mon_halted ^ (^nwisa_mon_next_pc) ^",
      "    (^nwisa_legacy_ib_inst0_data) ^ nwisa_legacy_ib_inst0_vld ^",
      "    (^nwisa_legacy_ib_inst1_data) ^ nwisa_legacy_ib_inst1_vld ^",
      "    (^nwisa_legacy_ib_inst2_data) ^ nwisa_legacy_ib_inst2_vld ^",
      "    nwisa_legacy_ib_pipedown_gateclk;",
      "`endif"
     ],
     "note": "P3-B splice instances + logic (tap, redirect adapter, bfi_wrap, pcgen redirect mux, legacy ID tie-off)"
    }
   ],
   "staged": "core/tb/p3b_staged/ct_ifu_top.v"
  }
 ],
 "lane": "P3-B",
 "note": "P3-C owns core/generator/nwisa_surgery.py; transcribe these anchored ifdef additions into the deterministic generator. Spec is advisory machine-readable; staged copy is the reference implementation pending P3-C generation.",
 "operations": [
  {
   "anchor": "  biu_ifu_rd_data,",
   "id": "P3B-IFU-TOP-01",
   "inserted": [
    "`ifdef NWISA_FRONTEND",
    "  nwisa_bf_ready,",
    "  nwisa_bf_valid,",
    "  nwisa_bf_data,",
    "  nwisa_bf_len_bytes,",
    "  nwisa_bf_pc,",
    "  nwisa_bf_fetch_exc_vld,",
    "  nwisa_bf_fetch_exc_vec,",
    "  nwisa_bf_redirect_vld,",
    "  nwisa_bf_redirect_pc,",
    "  nwisa_bf_flush,",
    "  nwisa_redirect_bju_vld,",
    "  nwisa_redirect_bju_pc,",
    "  nwisa_redirect_rtu_vld,",
    "  nwisa_redirect_rtu_pc,",
    "  nwisa_redirect_exc_vld,",
    "  nwisa_redirect_exc_pc,",
    "  nwisa_flush,",
    "  nwisa_restart_pc,",
    "  nwisa_boot_pc,",
    "  nwisa_pred_hint_en,",
    "  nwisa_pred_pc,",
    "  nwisa_pred_bundle_len,",
    "  nwisa_pred_bundle_vld,",
    "  nwisa_redirect_misaligned,",
    "  nwisa_redirect_pc_mon,",
    "  nwisa_redirect_err,",
    "`endif"
   ],
   "kind": "insert_before",
   "note": "P3-B NWISA_FRONTEND additive top-level ports (port list)"
  },
  {
   "anchor": "input   [127:0]  biu_ifu_rd_data;                     ",
   "id": "P3B-IFU-TOP-02",
   "inserted": [
    "`ifdef NWISA_FRONTEND",
    "input            nwisa_bf_ready;",
    "output           nwisa_bf_valid;",
    "output [511:0]   nwisa_bf_data;",
    "output [6:0]     nwisa_bf_len_bytes;",
    "output [39:0]    nwisa_bf_pc;",
    "output           nwisa_bf_fetch_exc_vld;",
    "output [4:0]     nwisa_bf_fetch_exc_vec;",
    "output           nwisa_bf_redirect_vld;",
    "output [39:0]    nwisa_bf_redirect_pc;",
    "output           nwisa_bf_flush;",
    "input            nwisa_redirect_bju_vld;",
    "input  [39:0]    nwisa_redirect_bju_pc;",
    "input            nwisa_redirect_rtu_vld;",
    "input  [39:0]    nwisa_redirect_rtu_pc;",
    "input            nwisa_redirect_exc_vld;",
    "input  [39:0]    nwisa_redirect_exc_pc;",
    "input            nwisa_flush;",
    "input  [39:0]    nwisa_restart_pc;",
    "input  [39:0]    nwisa_boot_pc;",
    "input            nwisa_pred_hint_en;",
    "output [39:0]    nwisa_pred_pc;",
    "output [6:0]     nwisa_pred_bundle_len;",
    "output           nwisa_pred_bundle_vld;",
    "output           nwisa_redirect_misaligned;",
    "output [39:0]    nwisa_redirect_pc_mon;",
    "output           nwisa_redirect_err;",
    "`endif"
   ],
   "kind": "insert_before",
   "note": "P3-B NWISA_FRONTEND additive port direction declarations"
  },
  {
   "anchor": "wire             ibctrl_ipctrl_stall;                 ",
   "id": "P3B-IFU-TOP-03",
   "inserted": [
    "`ifdef NWISA_FRONTEND",
    "// ---- P3-B NWISA IFU splice internal nets (NWISA_FRONTEND only) ----",
    "localparam NWISA_PC_W = 40;",
    "wire             nwisa_if_stall;",
    "wire             nwisa_tap_valid;",
    "wire [127:0]     nwisa_tap_data;",
    "wire [NWISA_PC_W-1:0] nwisa_tap_addr;",
    "wire [3:0]       nwisa_tap_wmask;",
    "wire             nwisa_tap_exc_vld;",
    "wire [4:0]       nwisa_tap_exc_vec;",
    "wire [2:0]       nwisa_tap_line_off;",
    "wire [15:0]      nwisa_h1, nwisa_h2, nwisa_h3, nwisa_h4;",
    "wire [15:0]      nwisa_h5, nwisa_h6, nwisa_h7, nwisa_h8;",
    "wire             nwisa_way0_hit;",
    "wire             nwisa_tap_acc_err;",
    "wire             nwisa_tap_pgflt;",
    "wire             nwisa_tap_misalign;",
    "wire             nwisa_fetch_ready;",
    "wire             nwisa_cf_redirect_vld;",
    "wire [NWISA_PC_W-1:0] nwisa_cf_redirect_pc;",
    "wire             nwisa_ad_flush_out;",
    "wire [NWISA_PC_W-1:0] nwisa_ad_restart_pc;",
    "wire             nwisa_vendor_redirect_vld;",
    "wire [NWISA_PC_W-2:0] nwisa_vendor_redirect_half_pc;",
    "wire [23:0]      nwisa_vendor_redirect_hi24;",
    "wire             nwisa_pcgen_chgflw_vld;",
    "wire [38:0]      nwisa_pcgen_chgflw_pc;",
    "wire             nwisa_legacy_ib_pipedown_gateclk;",
    "wire [72:0]      nwisa_legacy_ib_inst0_data;",
    "wire             nwisa_legacy_ib_inst0_vld;",
    "wire [72:0]      nwisa_legacy_ib_inst1_data;",
    "wire             nwisa_legacy_ib_inst1_vld;",
    "wire [72:0]      nwisa_legacy_ib_inst2_data;",
    "wire             nwisa_legacy_ib_inst2_vld;",
    "wire [6:0]       nwisa_mon_fab_occ;",
    "wire             nwisa_mon_halted;",
    "wire [NWISA_PC_W-1:0] nwisa_mon_next_pc;",
    "wire             nwisa_unused_ok;",
    "`endif"
   ],
   "kind": "insert_before",
   "note": "P3-B NWISA_FRONTEND internal wire declarations"
  },
  {
   "anchor": "  .icache_if_ifdp_precode0        (icache_if_ifdp_precode0       ),",
   "id": "P3B-IFU-TOP-04",
   "kind": "wrap_ifdef_line",
   "note": "ifdp precode input tied to 0 in NWISA build (no legacy RVC branch precode)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .icache_if_ifdp_precode0        (32'b0                         ),",
    "`else",
    "  .icache_if_ifdp_precode0        (icache_if_ifdp_precode0       ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .icache_if_ifdp_precode1        (icache_if_ifdp_precode1       ),",
   "id": "P3B-IFU-TOP-05",
   "kind": "wrap_ifdef_line",
   "note": "ifdp precode input tied to 0 in NWISA build",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .icache_if_ifdp_precode1        (32'b0                         ),",
    "`else",
    "  .icache_if_ifdp_precode1        (icache_if_ifdp_precode1       ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .l1_refill_ifdp_precode         (l1_refill_ifdp_precode        ),",
   "id": "P3B-IFU-TOP-06",
   "kind": "wrap_ifdef_line",
   "note": "ifdp refill precode input tied to 0 in NWISA build",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .l1_refill_ifdp_precode         (32'b0                         ),",
    "`else",
    "  .l1_refill_ifdp_precode         (l1_refill_ifdp_precode        ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ibuf_ibctrl_stall                  (ibuf_ibctrl_stall                 ),",
   "id": "P3B-IFU-TOP-07",
   "kind": "wrap_ifdef_line",
   "note": "ibctrl stall input = NWISA fetch backpressure (legacy ibuf full ignored)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ibuf_ibctrl_stall                  (nwisa_if_stall                     ),",
    "`else",
    "  .ibuf_ibctrl_stall                  (ibuf_ibctrl_stall                 ),",
    "`endif"
   ]
  },
  {
   "anchor": [
    "  .lbuf_ibctrl_stall                  (lbuf_ibctrl_stall                 ),",
    "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),"
   ],
   "id": "P3B-IFU-TOP-08",
   "kind": "wrap_ifdef_block",
   "note": "ibctrl lbuf stall input = NWISA fetch backpressure (same anchor context as ibctrl instance)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .lbuf_ibctrl_stall                  (nwisa_if_stall                     ),",
    "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),",
    "`else",
    "  .lbuf_ibctrl_stall                  (lbuf_ibctrl_stall                 ),",
    "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ifu_idu_ib_pipedown_gateclk        (ifu_idu_ib_pipedown_gateclk       ),",
   "id": "P3B-IFU-TOP-09",
   "kind": "wrap_ifdef_line",
   "note": "route legacy ibctrl gateclk to internal net, gated at output in NWISA",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ifu_idu_ib_pipedown_gateclk        (nwisa_legacy_ib_pipedown_gateclk  ),",
    "`else",
    "  .ifu_idu_ib_pipedown_gateclk        (ifu_idu_ib_pipedown_gateclk       ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ifu_idu_ib_inst0_data            (ifu_idu_ib_inst0_data           ),",
   "id": "P3B-IFU-TOP-10",
   "kind": "wrap_ifdef_line",
   "note": "route legacy ibdp inst0 data to internal net (NWISA ties off ID stream)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ifu_idu_ib_inst0_data            (nwisa_legacy_ib_inst0_data      ),",
    "`else",
    "  .ifu_idu_ib_inst0_data            (ifu_idu_ib_inst0_data           ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ifu_idu_ib_inst0_vld             (ifu_idu_ib_inst0_vld            ),",
   "id": "P3B-IFU-TOP-11",
   "kind": "wrap_ifdef_line",
   "note": "route legacy ibdp inst0 vld to internal net (NWISA ties off ID stream)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ifu_idu_ib_inst0_vld             (nwisa_legacy_ib_inst0_vld       ),",
    "`else",
    "  .ifu_idu_ib_inst0_vld             (ifu_idu_ib_inst0_vld            ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ifu_idu_ib_inst1_data            (ifu_idu_ib_inst1_data           ),",
   "id": "P3B-IFU-TOP-12",
   "kind": "wrap_ifdef_line",
   "note": "route legacy ibdp inst1 data to internal net (NWISA ties off ID stream)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ifu_idu_ib_inst1_data            (nwisa_legacy_ib_inst1_data      ),",
    "`else",
    "  .ifu_idu_ib_inst1_data            (ifu_idu_ib_inst1_data           ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ifu_idu_ib_inst1_vld             (ifu_idu_ib_inst1_vld            ),",
   "id": "P3B-IFU-TOP-13",
   "kind": "wrap_ifdef_line",
   "note": "route legacy ibdp inst1 vld to internal net (NWISA ties off ID stream)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ifu_idu_ib_inst1_vld             (nwisa_legacy_ib_inst1_vld       ),",
    "`else",
    "  .ifu_idu_ib_inst1_vld             (ifu_idu_ib_inst1_vld            ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ifu_idu_ib_inst2_data            (ifu_idu_ib_inst2_data           ),",
   "id": "P3B-IFU-TOP-14",
   "kind": "wrap_ifdef_line",
   "note": "route legacy ibdp inst2 data to internal net (NWISA ties off ID stream)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ifu_idu_ib_inst2_data            (nwisa_legacy_ib_inst2_data      ),",
    "`else",
    "  .ifu_idu_ib_inst2_data            (ifu_idu_ib_inst2_data           ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ifu_idu_ib_inst2_vld             (ifu_idu_ib_inst2_vld            ),",
   "id": "P3B-IFU-TOP-15",
   "kind": "wrap_ifdef_line",
   "note": "route legacy ibdp inst2 vld to internal net (NWISA ties off ID stream)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ifu_idu_ib_inst2_vld             (nwisa_legacy_ib_inst2_vld       ),",
    "`else",
    "  .ifu_idu_ib_inst2_vld             (ifu_idu_ib_inst2_vld            ),",
    "`endif"
   ]
  },
  {
   "anchor": "  .ibctrl_ibuf_create_vld           (ibctrl_ibuf_create_vld          ),",
   "id": "P3B-IFU-TOP-16",
   "kind": "wrap_ifdef_line",
   "note": "NWISA: suppress legacy IBUF entry creation (ibuf stays empty; no IF stall)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .ibctrl_ibuf_create_vld           (1'b0                            ),",
    "`else",
    "  .ibctrl_ibuf_create_vld           (ibctrl_ibuf_create_vld          ),",
    "`endif"
   ]
  },
  {
   "anchor": [
    "  .rtu_ifu_chgflw_pc                    (rtu_ifu_chgflw_pc                   ),",
    "  .rtu_ifu_chgflw_vld                   (rtu_ifu_chgflw_vld                  ),"
   ],
   "id": "P3B-IFU-TOP-17",
   "kind": "wrap_ifdef_block",
   "note": "pcgen NWISA byte-PC redirect drive via rtu chgflw port (39-bit halfword PC, higher priority than legacy iu)",
   "replacement": [
    "`ifdef NWISA_FRONTEND",
    "  .rtu_ifu_chgflw_pc                    (nwisa_pcgen_chgflw_pc               ),",
    "  .rtu_ifu_chgflw_vld                   (nwisa_pcgen_chgflw_vld              ),",
    "`else",
    "  .rtu_ifu_chgflw_pc                    (rtu_ifu_chgflw_pc                   ),",
    "  .rtu_ifu_chgflw_vld                   (rtu_ifu_chgflw_vld                  ),",
    "`endif"
   ]
  },
  {
   "anchor": "// &ModuleEnd; @344",
   "id": "P3B-IFU-TOP-18",
   "inserted": [
    "`ifdef NWISA_FRONTEND",
    "// ===== P3-B NWISA IFU splice (spec: core/rtl/p3b_ifu_anchors.spec) =====",
    "// Tap way mux: same way0-hit select used by ct_ifu_ipdp (ipdp.v:2478,",
    "// 2671-2678); ifdp halfword split ct_ifu_ifdp.v:893-935.",
    "assign nwisa_way0_hit = ipctrl_ipdp_icache_way0_hit;",
    "assign nwisa_h1 = nwisa_way0_hit ? {ifdp_ipdp_h1_inst_high_way0, ifdp_ipdp_h1_inst_low_way0} : {ifdp_ipdp_h1_inst_high_way1, ifdp_ipdp_h1_inst_low_way1};",
    "assign nwisa_h2 = nwisa_way0_hit ? {ifdp_ipdp_h2_inst_high_way0, ifdp_ipdp_h2_inst_low_way0} : {ifdp_ipdp_h2_inst_high_way1, ifdp_ipdp_h2_inst_low_way1};",
    "assign nwisa_h3 = nwisa_way0_hit ? {ifdp_ipdp_h3_inst_high_way0, ifdp_ipdp_h3_inst_low_way0} : {ifdp_ipdp_h3_inst_high_way1, ifdp_ipdp_h3_inst_low_way1};",
    "assign nwisa_h4 = nwisa_way0_hit ? {ifdp_ipdp_h4_inst_high_way0, ifdp_ipdp_h4_inst_low_way0} : {ifdp_ipdp_h4_inst_high_way1, ifdp_ipdp_h4_inst_low_way1};",
    "assign nwisa_h5 = nwisa_way0_hit ? {ifdp_ipdp_h5_inst_high_way0, ifdp_ipdp_h5_inst_low_way0} : {ifdp_ipdp_h5_inst_high_way1, ifdp_ipdp_h5_inst_low_way1};",
    "assign nwisa_h6 = nwisa_way0_hit ? {ifdp_ipdp_h6_inst_high_way0, ifdp_ipdp_h6_inst_low_way0} : {ifdp_ipdp_h6_inst_high_way1, ifdp_ipdp_h6_inst_low_way1};",
    "assign nwisa_h7 = nwisa_way0_hit ? {ifdp_ipdp_h7_inst_high_way0, ifdp_ipdp_h7_inst_low_way0} : {ifdp_ipdp_h7_inst_high_way1, ifdp_ipdp_h7_inst_low_way1};",
    "assign nwisa_h8 = nwisa_way0_hit ? {ifdp_ipdp_h8_inst_high_way0, ifdp_ipdp_h8_inst_low_way0} : {ifdp_ipdp_h8_inst_high_way1, ifdp_ipdp_h8_inst_low_way1};",
    "assign nwisa_tap_acc_err  = ifdp_ipdp_acc_err | ipdp_ipctrl_ip_expt_vld;",
    "assign nwisa_tap_pgflt    = ifdp_ipdp_mmu_pgflt;",
    "// halfword PC bit0 = byte PC bit1: non-4B source -> FETCH_MISALIGNED",
    "assign nwisa_tap_misalign = ifdp_ipdp_vpc[0];",
    "",
    "ct_nwisa_ifu_tap #(.PC_W(NWISA_PC_W)) u_nwisa_ifu_tap (",
    "  .ifu_tap_vld          (ipctrl_ipdp_pipe_vld),",
    "  .ifu_tap_vpc_hw       (ifdp_ipdp_vpc[NWISA_PC_W-2:0]),",
    "  .ifu_tap_h1           (nwisa_h1),",
    "  .ifu_tap_h2           (nwisa_h2),",
    "  .ifu_tap_h3           (nwisa_h3),",
    "  .ifu_tap_h4           (nwisa_h4),",
    "  .ifu_tap_h5           (nwisa_h5),",
    "  .ifu_tap_h6           (nwisa_h6),",
    "  .ifu_tap_h7           (nwisa_h7),",
    "  .ifu_tap_h8           (nwisa_h8),",
    "  .ifu_tap_acc_err      (nwisa_tap_acc_err),",
    "  .ifu_tap_mmu_pgflt    (nwisa_tap_pgflt),",
    "  .ifu_tap_exc_misalign (nwisa_tap_misalign),",
    "  .fetch_valid          (nwisa_tap_valid),",
    "  .fetch_data           (nwisa_tap_data),",
    "  .fetch_addr           (nwisa_tap_addr),",
    "  .fetch_wmask          (nwisa_tap_wmask),",
    "  .fetch_exc_vld        (nwisa_tap_exc_vld),",
    "  .fetch_exc_vec        (nwisa_tap_exc_vec),",
    "  .tap_line_half_offset (nwisa_tap_line_off)",
    ");",
    "// Backpressure maps fetch_valid && !fetch_ready into the vendor IB stall",
    "// (ibctrl ibuf_ibctrl_stall / lbuf_ibctrl_stall inputs), which stalls",
    "// ifctrl/pcgen/ipdp/ibdp coherently (see P3-B-REPORT).",
    "assign nwisa_if_stall = nwisa_tap_valid & ~nwisa_fetch_ready;",
    "",
    "ct_nwisa_redirect_adapter #(.PC_W(NWISA_PC_W)) u_nwisa_redirect_adapter (",
    "  .clk                     (forever_cpuclk),",
    "  .cpurst_b                (cpurst_b),",
    "  .flush_in                (nwisa_flush),",
    "  .restart_pc_in           (nwisa_restart_pc),",
    "  .bju_redirect_vld        (nwisa_redirect_bju_vld),",
    "  .bju_redirect_pc         (nwisa_redirect_bju_pc),",
    "  .rtu_redirect_vld        (nwisa_redirect_rtu_vld),",
    "  .rtu_redirect_pc         (nwisa_redirect_rtu_pc),",
    "  .exc_redirect_vld        (nwisa_redirect_exc_vld),",
    "  .exc_redirect_pc         (nwisa_redirect_exc_pc),",
    "  .cf_redirect_vld         (nwisa_cf_redirect_vld),",
    "  .cf_redirect_pc          (nwisa_cf_redirect_pc),",
    "  .flush_out               (nwisa_ad_flush_out),",
    "  .restart_pc              (nwisa_ad_restart_pc),",
    "  .vendor_redirect_vld     (nwisa_vendor_redirect_vld),",
    "  .vendor_redirect_half_pc (nwisa_vendor_redirect_half_pc),",
    "  .vendor_redirect_hi24    (nwisa_vendor_redirect_hi24),",
    "  .misaligned_redirect     (nwisa_redirect_misaligned),",
    "  .last_redirect_pc        (nwisa_redirect_pc_mon),",
    "  .redirect_err            (nwisa_redirect_err)",
    ");",
    "",
    "ct_nwisa_bfi_wrap #(.PC_W(NWISA_PC_W)) u_nwisa_bfi_wrap (",
    "  .clk                 (forever_cpuclk),",
    "  .cpurst_b            (cpurst_b),",
    "  .bf_valid            (nwisa_bf_valid),",
    "  .bf_ready            (nwisa_bf_ready),",
    "  .bf_data             (nwisa_bf_data),",
    "  .bf_len_bytes        (nwisa_bf_len_bytes),",
    "  .bf_pc               (nwisa_bf_pc),",
    "  .bf_fetch_exc_vld    (nwisa_bf_fetch_exc_vld),",
    "  .bf_fetch_exc_vec    (nwisa_bf_fetch_exc_vec),",
    "  .bf_redirect_vld     (nwisa_bf_redirect_vld),",
    "  .bf_redirect_pc      (nwisa_bf_redirect_pc),",
    "  .flush               (nwisa_bf_flush),",
    "  .flush_in            (nwisa_ad_flush_out),",
    "  .cf_redirect_vld     (nwisa_cf_redirect_vld),",
    "  .cf_redirect_pc      (nwisa_cf_redirect_pc),",
    "  .restart_pc          (nwisa_ad_restart_pc),",
    "  .boot_pc             (nwisa_boot_pc),",
    "  .pred_hint_en        (nwisa_pred_hint_en),",
    "  .pred_hint_vld       (1'b0),",
    "  .pred_hint_target_pc ({NWISA_PC_W{1'b0}}),",
    "  .pred_pc             (nwisa_pred_pc),",
    "  .pred_bundle_len     (nwisa_pred_bundle_len),",
    "  .pred_bundle_vld     (nwisa_pred_bundle_vld),",
    "  .fetch_valid         (nwisa_tap_valid),",
    "  .fetch_ready         (nwisa_fetch_ready),",
    "  .fetch_data          (nwisa_tap_data),",
    "  .fetch_addr          (nwisa_tap_addr),",
    "  .fetch_wmask         (nwisa_tap_wmask),",
    "  .fetch_exc_vld       (nwisa_tap_exc_vld),",
    "  .fetch_exc_vec       (nwisa_tap_exc_vec),",
    "  .mon_fab_occ_words   (nwisa_mon_fab_occ),",
    "  .mon_halted          (nwisa_mon_halted),",
    "  .mon_next_pc         (nwisa_mon_next_pc)",
    ");",
    "",
    "// NWISA byte-PC redirect -> vendor pcgen rtu chgflw port (39-bit halfword,",
    "// high PC bits zero via rtu path; misaligned redirects are NOT sent to",
    "// pcgen, they go only to the BFI framer FETCH_MISALIGNED halt frame;",
    "// hi24 is required 0 for v1 PC_W=40).",
    "assign nwisa_pcgen_chgflw_vld = nwisa_vendor_redirect_vld & ~(|nwisa_vendor_redirect_hi24);",
    "assign nwisa_pcgen_chgflw_pc  = nwisa_vendor_redirect_half_pc[38:0];",
    "",
    "// Legacy RVC IBUF/IBDP -> ID instruction stream tie-off: NWISA ID",
    "// boundary is driven by BFI->D2->D3->D4 (P3-C), not this legacy stream.",
    "assign ifu_idu_ib_inst0_data = 73'b0;",
    "assign ifu_idu_ib_inst0_vld  = 1'b0;",
    "assign ifu_idu_ib_inst1_data = 73'b0;",
    "assign ifu_idu_ib_inst1_vld  = 1'b0;",
    "assign ifu_idu_ib_inst2_data = 73'b0;",
    "assign ifu_idu_ib_inst2_vld  = 1'b0;",
    "assign ifu_idu_ib_pipedown_gateclk = 1'b0;",
    "// Lint-only consumption of diagnostic/legacy-isolation nets (no fanout).",
    "assign nwisa_unused_ok = (^nwisa_tap_line_off) ^ (^nwisa_mon_fab_occ) ^",
    "    nwisa_mon_halted ^ (^nwisa_mon_next_pc) ^",
    "    (^nwisa_legacy_ib_inst0_data) ^ nwisa_legacy_ib_inst0_vld ^",
    "    (^nwisa_legacy_ib_inst1_data) ^ nwisa_legacy_ib_inst1_vld ^",
    "    (^nwisa_legacy_ib_inst2_data) ^ nwisa_legacy_ib_inst2_vld ^",
    "    nwisa_legacy_ib_pipedown_gateclk;",
    "`endif"
   ],
   "kind": "insert_before",
   "note": "P3-B splice instances + logic (tap, redirect adapter, bfi_wrap, pcgen redirect mux, legacy ID tie-off)"
  }
 ],
 "schema": "nwisa-surgery-spec-1",
 "source_sha256": "64c04490bff2fb01f8d1fea371ea54c51b997eabddc04a13cfc5bc5c94a3d522",
 "staged_path": "core/tb/p3b_staged/ct_ifu_top.v",
 "staged_sha256": "984c00b8dac476d404cfeb09a8268a411af8421e96af940261f78bb044299757",
 "target": "C910_RTL_FACTORY/gen_rtl/ifu/rtl/ct_ifu_top.v"
}
