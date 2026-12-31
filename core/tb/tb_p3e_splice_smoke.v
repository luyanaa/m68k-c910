// ============================================================================
// tb_p3e_splice_smoke.v -- Pass 3 real-splice metadata smoke integration TB
// ============================================================================
// Chain under test (all RTL-real except the documented stimulus/substitution
// points below):
//   C910 IFU-format fetch-beat model (ifdp halfword split/way mux/vpc/exc;
//     same vendor-format model as P3-B tb_p3b_splice.v)
//     -> ct_nwisa_ifu_tap (real)
//     -> ct_nwisa_bfi_wrap (real FAB + framer + BFI)
//     -> ct_nwisa_decode_core (real D3)
//     -> ct_nwisa_uop_emit + ct_nwisa_uop_map (real D4)
//     -> ct_nwisa_mmt (real MMT + centralized allocator)
//     -> ct_nwisa_pcf_create_adapter + ct_nwisa_bju_pcfifo + ct_nwisa_bju_arm
//        (real pcfifo create/id/completion and BJU target metadata)
//     -> ct_nwisa_sb_assemble + ct_nwisa_biq_view (real ID-boundary packers)
//     -> vendor ct_idu_id_dp -> vendor ct_idu_ir_dp -> vendor
//        ct_idu_is_pipe_entry (real sideband transport registers).  The legacy
//        write enables are TB-injected because the ct_core D4->IDU legacy
//        instruction-valid bridge is NOT implemented in RTL (P3-C report
//        section 8.3 item 6).  Vendor ct_idu_is_dp is not instantiated: its
//        generated NWISA block procedurally assigns to output nets, which is a
//        compile error in the generated integration (see P3-E report); the TB
//        substitutes its documented slot mapping and create write enables.
//     -> ct_nwisa_rob_meta (real ROB sideband array module that vendor
//        ct_rtu_rob instantiates in RTL).  The TB substitutes ct_rtu_rob's
//        internal create/retire pointer generation with explicit create/read
//        pointer stimulus; vendor ct_rtu_rob itself is not instantiated here.
//     -> ct_nwisa_rob_pc (real ROB PC recovery / return-point formula)
//
// Observed events are written to +OBS=<file> and verified by
// core/tb/p3e_splice_smoke_check.py against the independent Python golden.
// ============================================================================
`timescale 1ns/1ps

module tb_p3e_splice_smoke;
  localparam PC_W = 40;
  localparam [PC_W-1:0] BOOT_PC = 40'h80000000;
  localparam MAX_PKT = 64;

  reg clk;
  reg cpurst_b;
  initial clk = 1'b0;
  always #5 clk = ~clk;

  integer obs_fd;
  reg [1023:0] obs_path;
  integer seed;

  // ------------------------------------------------------------------------
  // C910 IFU-format fetch-beat model (ifdp -> ipdp bus equivalents)
  // ------------------------------------------------------------------------
  reg                  vif_vld;
  reg  [PC_W-2:0]      vif_vpc_hw;
  reg  [127:0]         vif_way0_data;
  reg  [127:0]         vif_way1_data;
  reg                  vif_way0_hit;
  reg                  vif_acc_err;
  reg                  vif_pgflt;

  // exact ct_ifu_ifdp.v:893-935 halfword bit slices
  wire [15:0] vif_h1_way0 = {vif_way0_data[127:114], vif_way0_data[113:112]};
  wire [15:0] vif_h2_way0 = {vif_way0_data[111: 98], vif_way0_data[ 97: 96]};
  wire [15:0] vif_h3_way0 = {vif_way0_data[ 95: 82], vif_way0_data[ 81: 80]};
  wire [15:0] vif_h4_way0 = {vif_way0_data[ 79: 66], vif_way0_data[ 65: 64]};
  wire [15:0] vif_h5_way0 = {vif_way0_data[ 63: 50], vif_way0_data[ 49: 48]};
  wire [15:0] vif_h6_way0 = {vif_way0_data[ 47: 34], vif_way0_data[ 33: 32]};
  wire [15:0] vif_h7_way0 = {vif_way0_data[ 31: 18], vif_way0_data[ 17: 16]};
  wire [15:0] vif_h8_way0 = {vif_way0_data[ 15:  2], vif_way0_data[  1:  0]};
  wire [15:0] vif_h1_way1 = {vif_way1_data[127:114], vif_way1_data[113:112]};
  wire [15:0] vif_h2_way1 = {vif_way1_data[111: 98], vif_way1_data[ 97: 96]};
  wire [15:0] vif_h3_way1 = {vif_way1_data[ 95: 82], vif_way1_data[ 81: 80]};
  wire [15:0] vif_h4_way1 = {vif_way1_data[ 79: 66], vif_way1_data[ 65: 64]};
  wire [15:0] vif_h5_way1 = {vif_way1_data[ 63: 50], vif_way1_data[ 49: 48]};
  wire [15:0] vif_h6_way1 = {vif_way1_data[ 47: 34], vif_way1_data[ 33: 32]};
  wire [15:0] vif_h7_way1 = {vif_way1_data[ 31: 18], vif_way1_data[ 17: 16]};
  wire [15:0] vif_h8_way1 = {vif_way1_data[ 15:  2], vif_way1_data[  1:  0]};
  // ipdp-style way mux
  wire [15:0] vif_h1 = vif_way0_hit ? vif_h1_way0 : vif_h1_way1;
  wire [15:0] vif_h2 = vif_way0_hit ? vif_h2_way0 : vif_h2_way1;
  wire [15:0] vif_h3 = vif_way0_hit ? vif_h3_way0 : vif_h3_way1;
  wire [15:0] vif_h4 = vif_way0_hit ? vif_h4_way0 : vif_h4_way1;
  wire [15:0] vif_h5 = vif_way0_hit ? vif_h5_way0 : vif_h5_way1;
  wire [15:0] vif_h6 = vif_way0_hit ? vif_h6_way0 : vif_h6_way1;
  wire [15:0] vif_h7 = vif_way0_hit ? vif_h7_way0 : vif_h7_way1;
  wire [15:0] vif_h8 = vif_way0_hit ? vif_h8_way0 : vif_h8_way1;

  // tap outputs
  wire                 tap_fetch_valid;
  wire [127:0]         tap_fetch_data;
  wire [PC_W-1:0]      tap_fetch_addr;
  wire [3:0]           tap_fetch_wmask;
  wire                 tap_fetch_exc_vld;
  wire [4:0]           tap_fetch_exc_vec;
  wire [2:0]           tap_line_off;
  wire                 tap_fetch_ready;

  ct_nwisa_ifu_tap #(.PC_W(PC_W)) u_tap (
    .ifu_tap_vld          (vif_vld),
    .ifu_tap_vpc_hw       (vif_vpc_hw),
    .ifu_tap_h1           (vif_h1),
    .ifu_tap_h2           (vif_h2),
    .ifu_tap_h3           (vif_h3),
    .ifu_tap_h4           (vif_h4),
    .ifu_tap_h5           (vif_h5),
    .ifu_tap_h6           (vif_h6),
    .ifu_tap_h7           (vif_h7),
    .ifu_tap_h8           (vif_h8),
    .ifu_tap_acc_err      (vif_acc_err),
    .ifu_tap_mmu_pgflt    (vif_pgflt),
    .ifu_tap_exc_misalign (vif_vpc_hw[0]),
    .fetch_valid          (tap_fetch_valid),
    .fetch_data           (tap_fetch_data),
    .fetch_addr           (tap_fetch_addr),
    .fetch_wmask          (tap_fetch_wmask),
    .fetch_exc_vld        (tap_fetch_exc_vld),
    .fetch_exc_vec        (tap_fetch_exc_vec),
    .tap_line_half_offset (tap_line_off)
  );

  // ------------------------------------------------------------------------
  // Redirect adapter (all redirect sources tied 0: no architectural redirect
  // is driven by the Pass 3 metadata smoke; fetch stream is sequential)
  // ------------------------------------------------------------------------
  wire                 cf_redirect_vld;
  wire [PC_W-1:0]      cf_redirect_pc;
  wire                 ad_flush_out;
  wire [PC_W-1:0]      ad_restart_pc;
  wire                 vendor_redirect_vld;
  wire [PC_W-2:0]      vendor_redirect_half_pc;
  wire [23:0]          vendor_redirect_hi24;
  wire                 misaligned_redirect;
  wire [PC_W-1:0]      last_redirect_pc;
  wire                 redirect_err;

  ct_nwisa_redirect_adapter #(.PC_W(PC_W)) u_adapter (
    .clk                    (clk),
    .cpurst_b               (cpurst_b),
    .flush_in               (1'b0),
    .restart_pc_in          (BOOT_PC),
    .bju_redirect_vld       (1'b0),
    .bju_redirect_pc        ({PC_W{1'b0}}),
    .rtu_redirect_vld       (1'b0),
    .rtu_redirect_pc        ({PC_W{1'b0}}),
    .exc_redirect_vld       (1'b0),
    .exc_redirect_pc        ({PC_W{1'b0}}),
    .cf_redirect_vld        (cf_redirect_vld),
    .cf_redirect_pc         (cf_redirect_pc),
    .flush_out              (ad_flush_out),
    .restart_pc             (ad_restart_pc),
    .vendor_redirect_vld    (vendor_redirect_vld),
    .vendor_redirect_half_pc(vendor_redirect_half_pc),
    .vendor_redirect_hi24   (vendor_redirect_hi24),
    .misaligned_redirect    (misaligned_redirect),
    .last_redirect_pc       (last_redirect_pc),
    .redirect_err           (redirect_err)
  );

  // ------------------------------------------------------------------------
  // BFI wrapper (D2: FAB + framer + BFI)
  // ------------------------------------------------------------------------
  wire                 bf_valid;
  wire                 bf_ready;
  wire [511:0]         bf_data;
  wire [6:0]           bf_len_bytes;
  wire [PC_W-1:0]      bf_pc;
  wire                 bf_fetch_exc_vld;
  wire [4:0]           bf_fetch_exc_vec;
  wire                 bf_redirect_vld;
  wire [PC_W-1:0]      bf_redirect_pc;
  wire                 bfi_flush;
  wire [PC_W-1:0]      pred_pc;
  wire [6:0]           pred_bundle_len;
  wire                 pred_bundle_vld;
  wire [6:0]           mon_fab_occ_words;
  wire                 mon_halted;
  wire [PC_W-1:0]      mon_next_pc;

  ct_nwisa_bfi_wrap #(.PC_W(PC_W)) u_wrap (
    .clk                 (clk),
    .cpurst_b            (cpurst_b),
    .bf_valid            (bf_valid),
    .bf_ready            (bf_ready),
    .bf_data             (bf_data),
    .bf_len_bytes        (bf_len_bytes),
    .bf_pc               (bf_pc),
    .bf_fetch_exc_vld    (bf_fetch_exc_vld),
    .bf_fetch_exc_vec    (bf_fetch_exc_vec),
    .bf_redirect_vld     (bf_redirect_vld),
    .bf_redirect_pc      (bf_redirect_pc),
    .flush               (bfi_flush),
    .flush_in            (ad_flush_out),
    .cf_redirect_vld     (cf_redirect_vld),
    .cf_redirect_pc      (cf_redirect_pc),
    .restart_pc          (ad_restart_pc),
    .boot_pc             (BOOT_PC),
    .pred_hint_en        (1'b0),
    .pred_hint_vld       (1'b0),
    .pred_hint_target_pc ({PC_W{1'b0}}),
    .pred_pc             (pred_pc),
    .pred_bundle_len     (pred_bundle_len),
    .pred_bundle_vld     (pred_bundle_vld),
    .fetch_valid         (tap_fetch_valid),
    .fetch_ready         (tap_fetch_ready),
    .fetch_data          (tap_fetch_data),
    .fetch_addr          (tap_fetch_addr),
    .fetch_wmask         (tap_fetch_wmask),
    .fetch_exc_vld       (tap_fetch_exc_vld),
    .fetch_exc_vec       (tap_fetch_exc_vec),
    .mon_fab_occ_words   (mon_fab_occ_words),
    .mon_halted          (mon_halted),
    .mon_next_pc         (mon_next_pc)
  );

  // ------------------------------------------------------------------------
  // D3 decode core
  // ------------------------------------------------------------------------
  wire                  dbr_valid;
  wire                  dbr_ready;
  wire [PC_W-1:0]       dbr_bundle_pc;
  wire [6:0]            dbr_len_bytes;
  wire [5:0]            dbr_fmt;
  wire                  dbr_illegal;
  wire [4:0]            dbr_dlc_rule;
  wire                  dbr_fetch_exc_vld;
  wire [5:0]            dbr_fetch_exc_class;
  wire [3:0]            dbr_real_op_count;
  wire [13*269-1:0]     dbr_cor;

  ct_nwisa_decode_core #(.PC_W(PC_W)) u_d3 (
    .clk                (clk),
    .cpurst_b           (cpurst_b),
    .bf_valid           (bf_valid),
    .bf_ready           (bf_ready),
    .bf_data            (bf_data),
    .bf_len_bytes       (bf_len_bytes),
    .bf_pc              (bf_pc),
    .bf_fetch_exc_vld   (bf_fetch_exc_vld),
    .bf_fetch_exc_vec   (bf_fetch_exc_vec),
    .flush              (bfi_flush),
    .dbr_valid          (dbr_valid),
    .dbr_ready          (dbr_ready),
    .dbr_bundle_pc      (dbr_bundle_pc),
    .dbr_len_bytes      (dbr_len_bytes),
    .dbr_fmt            (dbr_fmt),
    .dbr_illegal        (dbr_illegal),
    .dbr_dlc_rule       (dbr_dlc_rule),
    .dbr_fetch_exc_vld  (dbr_fetch_exc_vld),
    .dbr_fetch_exc_class(dbr_fetch_exc_class),
    .dbr_real_op_count  (dbr_real_op_count),
    .dbr_cor            (dbr_cor)
  );

  // ------------------------------------------------------------------------
  // D4 emit + meta tap
  // ------------------------------------------------------------------------
  wire                  meta_alloc_req;
  wire                  meta_alloc_gnt;
  wire [7:0]            meta_alloc_ref;
  wire                  pkt_valid;
  wire                  pkt_ready;
  wire [3:0]            pkt_slot_vld;
  wire [4*202-1:0]      pkt_luop;
  wire [4*49-1:0]       pkt_macro_t;
  wire [4*4-1:0]        pkt_macro_ref;
  wire                  meta_wr_en;
  wire [7:0]            meta_wr_ref;
  wire [PC_W-1:0]       meta_bundle_pc;
  wire [6:0]            meta_bundle_len;
  wire [5:0]            meta_fmt;
  wire [3:0]            meta_cf_kind;
  wire                  meta_trap_present;
  wire [3:0]            mon_dbq_records;
  wire [6:0]            mon_dbq_ops;
  wire [15:0]           mon_packets, mon_straddles, mon_uops;
  wire [15:0]           mon_flush_clears, mon_violations, mon_n_gt64;

  ct_nwisa_uop_emit #(.PC_W(PC_W)) u_emit (
    .clk               (clk),
    .cpurst_b          (cpurst_b),
    .flush             (bfi_flush),
    .dbr_valid         (dbr_valid),
    .dbr_ready         (dbr_ready),
    .dbr_bundle_pc     (dbr_bundle_pc),
    .dbr_len_bytes     (dbr_len_bytes),
    .dbr_fmt           (dbr_fmt),
    .dbr_illegal       (dbr_illegal),
    .dbr_dlc_rule      (dbr_dlc_rule),
    .dbr_fetch_exc_vld (dbr_fetch_exc_vld),
    .dbr_fetch_exc_class(dbr_fetch_exc_class),
    .dbr_real_op_count (dbr_real_op_count),
    .dbr_cor           (dbr_cor),
    .meta_alloc_req    (meta_alloc_req),
    .meta_alloc_gnt    (meta_alloc_gnt),
    .meta_alloc_ref    (meta_alloc_ref),
    .pkt_valid         (pkt_valid),
    .pkt_ready         (pkt_ready),
    .pkt_slot_vld      (pkt_slot_vld),
    .pkt_luop          (pkt_luop),
    .pkt_macro_t       (pkt_macro_t),
    .pkt_macro_ref     (pkt_macro_ref),
    .meta_wr_en        (meta_wr_en),
    .meta_wr_ref       (meta_wr_ref),
    .meta_bundle_pc    (meta_bundle_pc),
    .meta_bundle_len   (meta_bundle_len),
    .meta_fmt          (meta_fmt),
    .meta_cf_kind      (meta_cf_kind),
    .meta_trap_present (meta_trap_present),
    .mon_dbq_records   (mon_dbq_records),
    .mon_dbq_ops       (mon_dbq_ops),
    .mon_packets       (mon_packets),
    .mon_straddles     (mon_straddles),
    .mon_uops          (mon_uops),
    .mon_flush_clears  (mon_flush_clears),
    .mon_violations    (mon_violations),
    .mon_n_gt64        (mon_n_gt64)
  );

  // ------------------------------------------------------------------------
  // MMT + centralized allocator
  // ------------------------------------------------------------------------
  reg  [3:0]            tb_mmt_rd_en;
  reg  [7:0]            tb_mmt_rd_ref0, tb_mmt_rd_ref1;
  reg  [7:0]            tb_mmt_rd_ref2, tb_mmt_rd_ref3;
  wire [99-1:0]         mmt_rd_data0, mmt_rd_data1;
  wire [99-1:0]         mmt_rd_data2, mmt_rd_data3;
  wire [31:0]           mmt_mon_alloc, mmt_mon_rel, mmt_mon_full_bp;
  wire [31:0]           mmt_mon_flush_clears, mmt_mon_err;
  wire [7:0]            mmt_mon_max_occ, mmt_mon_live_count;

  ct_nwisa_mmt #(.PC_W(PC_W), .MMT_DEPTH(64)) u_mmt (
    .clk               (clk),
    .cpurst_b          (cpurst_b),
    .flush             (bfi_flush),
    .alloc_req         (meta_alloc_req),
    .alloc_gnt         (meta_alloc_gnt),
    .alloc_ref         (meta_alloc_ref),
    .meta_wr_en        (meta_wr_en),
    .meta_wr_ref       (meta_wr_ref),
    .meta_bundle_pc    (meta_bundle_pc),
    .meta_bundle_len   (meta_bundle_len),
    .meta_fmt          (meta_fmt),
    .meta_cf_kind      (meta_cf_kind),
    .meta_trap_present (meta_trap_present),
    .rel_en            (3'b000),
    .rel_ref0          (8'd0),
    .rel_ref1          (8'd0),
    .rel_ref2          (8'd0),
    .rd_en             (tb_mmt_rd_en),
    .rd_ref0           (tb_mmt_rd_ref0),
    .rd_ref1           (tb_mmt_rd_ref1),
    .rd_ref2           (tb_mmt_rd_ref2),
    .rd_ref3           (tb_mmt_rd_ref3),
    .rd_data0          (mmt_rd_data0),
    .rd_data1          (mmt_rd_data1),
    .rd_data2          (mmt_rd_data2),
    .rd_data3          (mmt_rd_data3),
    .mon_alloc         (mmt_mon_alloc),
    .mon_rel           (mmt_mon_rel),
    .mon_full_bp       (mmt_mon_full_bp),
    .mon_flush_clears  (mmt_mon_flush_clears),
    .mon_err           (mmt_mon_err),
    .mon_max_occ       (mmt_mon_max_occ),
    .mon_live_count    (mmt_mon_live_count)
  );

  // ------------------------------------------------------------------------
  // pcfifo create adapter + NWISA pcfifo + BJU arm
  // ------------------------------------------------------------------------
  wire [1:0]            pcf_create_vld;
  wire [1:0]            pcf_create_ready;
  wire [181:0]          pcf_create_data;
  wire [9:0]            pcf_create_idx;
  wire [1:0]            pcf_create_idx_vld;
  wire [3:0]            sb_pcfifo_vld;
  wire [19:0]           sb_pcfifo_id;
  reg  [7:0]            tb_bju_ref;
  wire                  ad_bju_vld;
  wire [4:0]            ad_bju_id;

  ct_nwisa_pcf_create_adapter #(.PC_W(PC_W), .REF_W(8), .MMT_DEPTH(64))
    u_pcf_adapter (
    .clk               (clk),
    .cpurst_b          (cpurst_b),
    .flush             (bfi_flush),
    .meta_wr_en        (meta_wr_en),
    .meta_wr_ref       (meta_wr_ref),
    .meta_bundle_pc    (meta_bundle_pc),
    .rel_en            (3'b000),
    .rel_ref0          (8'd0),
    .rel_ref1          (8'd0),
    .rel_ref2          (8'd0),
    .pkt_valid         (pkt_valid),
    .pkt_ready         (pkt_ready),
    .pkt_slot_vld      (pkt_slot_vld),
    .pkt_luop          (pkt_luop),
    .pkt_macro_t       (pkt_macro_t),
    .pcf_create_vld    (pcf_create_vld),
    .pcf_create_ready  (pcf_create_ready),
    .pcf_create_data   (pcf_create_data),
    .pcf_create_idx    (pcf_create_idx),
    .pcf_create_idx_vld(pcf_create_idx_vld),
    .sb_pcfifo_vld     (sb_pcfifo_vld),
    .sb_pcfifo_id      (sb_pcfifo_id),
    .bju_ref           (tb_bju_ref),
    .bju_pcfifo_vld    (ad_bju_vld),
    .bju_pcfifo_id     (ad_bju_id)
  );

  reg                   tb_bju_rd_en;
  reg  [4:0]            tb_bju_rd_idx;
  wire                  pcf_bju_rd_vld;
  wire [90:0]           pcf_bju_rd_data;
  wire                  pcf_bju_rd_cmplt;
  reg                   tb_cmplt_vld;
  reg  [4:0]            tb_cmplt_idx;
  reg  [PC_W-1:0]       tb_cmplt_next_pc;
  reg                   tb_cmplt_taken;
  reg  [2:0]            tb_pop_vld;
  reg  [14:0]           tb_pop_idx;
  wire [2:0]            pcf_pop_pop_vld;
  wire [404:0]          pcf_pop_data;
  wire                  pcf_full;
  wire [PC_W-1:0]       pcf_mon_bundle_pc;
  wire                  pcf_mon_cmplt_guard_pred_vld;

  ct_nwisa_bju_pcfifo #(.PC_W(PC_W), .PCF_DEPTH(32), .CHK_IDX_W(25),
                        .PCF_ID_W(5)) u_pcfifo (
    .clk                (clk),
    .cpurst_b           (cpurst_b),
    .flush              (bfi_flush),
    .create_vld         (pcf_create_vld),
    .create_ready       (pcf_create_ready),
    .create_data        (pcf_create_data),
    .create_idx         (pcf_create_idx),
    .create_idx_vld     (pcf_create_idx_vld),
    .bju_rd_en          (tb_bju_rd_en),
    .bju_rd_idx         (tb_bju_rd_idx),
    .bju_rd_vld         (pcf_bju_rd_vld),
    .bju_rd_data        (pcf_bju_rd_data),
    .bju_rd_cmplt       (pcf_bju_rd_cmplt),
    .special_rd_en      (1'b0),
    .special_rd_idx     (5'd0),
    .special_rd_vld     (),
    .special_rd_data    (),
    .special_rd_cmplt   (),
    .cmplt_vld          (tb_cmplt_vld),
    .cmplt_idx          (tb_cmplt_idx),
    .cmplt_next_pc      (tb_cmplt_next_pc),
    .cmplt_taken        (tb_cmplt_taken),
    .mon_bundle_pc      (pcf_mon_bundle_pc),
    .mon_cmplt_guard_pred_vld(pcf_mon_cmplt_guard_pred_vld),
    .pop_vld            (tb_pop_vld),
    .pop_idx            (tb_pop_idx),
    .pop_pop_vld        (pcf_pop_pop_vld),
    .pop_data           (pcf_pop_data),
    .full               (pcf_full)
  );

  reg  [80:0]           tb_arm_biq;
  reg  [90:0]           tb_arm_pcf_rec;
  reg  [63:0]           tb_arm_src0;
  reg                   tb_arm_trap;
  reg                   tb_arm_valid;
  reg  [4:0]            tb_arm_pcfifo_id;
  wire [PC_W-1:0]       arm_bundle_pc;
  wire [6:0]            arm_bundle_len;
  wire [PC_W-1:0]       arm_next_bundle_pc;
  wire                  arm_taken;
  wire [3:0]            arm_cf_kind;
  wire                  arm_trap_present;
  wire                  arm_link_vld;
  wire [10:0]           arm_link_dst;
  wire [PC_W-1:0]       arm_link_value;
  wire                  arm_link_we;
  wire [63:0]           arm_tgt_raw;
  wire [63:0]           arm_tgt_hi;
  wire                  arm_tgt_ok;
  wire                  arm_tgt_misaligned;
  wire                  arm_tgt_range_viol;
  wire                  arm_tgt_canon_viol;
  wire [5:0]            arm_exc_class_fetch;
  wire                  arm_view_consistent;
  wire                  arm_cmplt_vld;
  wire [4:0]            arm_cmplt_idx;
  wire [PC_W-1:0]       arm_cmplt_next_pc;
  wire                  arm_cmplt_taken;

  ct_nwisa_bju_arm #(.PC_W(PC_W), .CANON_PRED_MODE(0)) u_arm (
    .biq                (tb_arm_biq),
    .pcf_rec            (tb_arm_pcf_rec),
    .src0_value         (tb_arm_src0),
    .mmu_en             (1'b0),
    .guard_taken_i      (1'b1),
    .trap_present_i     (tb_arm_trap),
    .valid_i            (tb_arm_valid),
    .pcfifo_id_i        (tb_arm_pcfifo_id),
    .bundle_pc          (arm_bundle_pc),
    .bundle_len         (arm_bundle_len),
    .next_bundle_pc     (arm_next_bundle_pc),
    .taken              (arm_taken),
    .cf_kind            (arm_cf_kind),
    .trap_present       (arm_trap_present),
    .guard_vld_o        (),
    .guard_pred_o       (),
    .bht_pred_o         (),
    .chk_idx_o          (),
    .macro_ref_o        (),
    .isa_meta_ref_o     (),
    .biq_src0_desc      (),
    .mon_view_consistent(arm_view_consistent),
    .link_vld           (arm_link_vld),
    .link_dst           (arm_link_dst),
    .link_value         (arm_link_value),
    .link_we            (arm_link_we),
    .tgt_raw            (arm_tgt_raw),
    .tgt_impl_width     (),
    .tgt_hi             (arm_tgt_hi),
    .tgt_ok             (arm_tgt_ok),
    .tgt_misaligned     (arm_tgt_misaligned),
    .tgt_range_viol     (arm_tgt_range_viol),
    .tgt_canon_viol     (arm_tgt_canon_viol),
    .mmu_en_o           (),
    .exc_class_fetch    (arm_exc_class_fetch),
    .cmplt_vld          (arm_cmplt_vld),
    .cmplt_idx          (arm_cmplt_idx),
    .cmplt_next_pc      (arm_cmplt_next_pc),
    .cmplt_taken        (arm_cmplt_taken)
  );

  // ------------------------------------------------------------------------
  // ID-boundary metadata packers: 26-bit sideband + 81-bit BIQ views
  // ------------------------------------------------------------------------
  wire [4*26-1:0]       nwisa_sb;
  wire [3:0]            nwisa_sb_vld;
  wire [80:0]           biq0, biq1, biq2, biq3;
  wire [4*81-1:0]       biq_bus = {biq3, biq2, biq1, biq0};

  ct_nwisa_sb_assemble u_sb (
    .pkt_slot_vld (pkt_slot_vld),
    .pkt_luop     (pkt_luop),
    .pkt_macro_t  (pkt_macro_t),
    .pcfifo_vld   (sb_pcfifo_vld),
    .pcfifo_id    (sb_pcfifo_id),
    .nwisa_sb     (nwisa_sb),
    .nwisa_sb_vld (nwisa_sb_vld)
  );

  ct_nwisa_biq_view u_bv0 (
    .luop(pkt_luop[0*202 +: 202]),
    .isa_meta_ref(pkt_macro_t[0*49+41 +: 8]),
    .cf_kind(pkt_macro_t[0*49+37 +: 4]),
    .bundle_len(pkt_macro_t[0*49+15 +: 7]),
    .pred_hint(1'b0), .biq(biq0),
    .guard_pred_oor(), .cf_kind_rsvd(), .guard_norm_bad());
  ct_nwisa_biq_view u_bv1 (
    .luop(pkt_luop[1*202 +: 202]),
    .isa_meta_ref(pkt_macro_t[1*49+41 +: 8]),
    .cf_kind(pkt_macro_t[1*49+37 +: 4]),
    .bundle_len(pkt_macro_t[1*49+15 +: 7]),
    .pred_hint(1'b0), .biq(biq1),
    .guard_pred_oor(), .cf_kind_rsvd(), .guard_norm_bad());
  ct_nwisa_biq_view u_bv2 (
    .luop(pkt_luop[2*202 +: 202]),
    .isa_meta_ref(pkt_macro_t[2*49+41 +: 8]),
    .cf_kind(pkt_macro_t[2*49+37 +: 4]),
    .bundle_len(pkt_macro_t[2*49+15 +: 7]),
    .pred_hint(1'b0), .biq(biq2),
    .guard_pred_oor(), .cf_kind_rsvd(), .guard_norm_bad());
  ct_nwisa_biq_view u_bv3 (
    .luop(pkt_luop[3*202 +: 202]),
    .isa_meta_ref(pkt_macro_t[3*49+41 +: 8]),
    .cf_kind(pkt_macro_t[3*49+37 +: 4]),
    .bundle_len(pkt_macro_t[3*49+15 +: 7]),
    .pred_hint(1'b0), .biq(biq3),
    .guard_pred_oor(), .cf_kind_rsvd(), .guard_norm_bad());

  // ------------------------------------------------------------------------
  // Vendor ID/IR/IS sideband transport (real RTL leaves; legacy write-enable
  // stimulus is TB-injected because the D4->IDU bridge is not in RTL)
  // ------------------------------------------------------------------------
  reg  [103:0]          tb_id_sb_in;
  wire [103:0]          tb_id_sb_out;
  reg                   tb_id_stall;
  reg                   tb_ir_stall;
  wire [103:0]          tb_ir_sb_out;
  reg                   tb_is_dp_en;
  wire [25:0]           pe_rd0, pe_rd1, pe_rd2, pe_rd3;

  ct_idu_id_dp x_vendor_id_dp (
    .cpurst_b             (cpurst_b),
    .forever_cpuclk       (clk),
    .cp0_yy_clk_en        (1'b1),
    .cp0_idu_icg_en       (1'b1),
    .pad_yy_icg_scan_en   (1'b0),
    .ctrl_dp_id_stall     (tb_id_stall),
    .rtu_idu_flush_fe     (bfi_flush),
    .nwisa_sb_id_in       (tb_id_sb_in),
    .nwisa_sb_id_out      (tb_id_sb_out)
  );

  ct_idu_ir_dp x_vendor_ir_dp (
    .cpurst_b             (cpurst_b),
    .forever_cpuclk       (clk),
    .cp0_yy_clk_en        (1'b1),
    .cp0_idu_icg_en       (1'b1),
    .pad_yy_icg_scan_en   (1'b0),
    .ctrl_ir_stall        (tb_ir_stall),
    .ctrl_dp_ir_inst0_vld (1'b1),
    .ctrl_id_pipedown_gateclk(1'b0),
    .nwisa_sb_id_in       (tb_id_sb_out),
    .nwisa_sb_ir_out      (tb_ir_sb_out)
  );

  ct_idu_is_pipe_entry x_vendor_is_pe0 (
    .cpurst_b             (cpurst_b),
    .forever_cpuclk       (clk),
    .cp0_yy_clk_en        (1'b1),
    .cp0_idu_icg_en       (1'b1),
    .pad_yy_icg_scan_en   (1'b0),
    .x_create_data        (271'd0),
    .x_create_nwisa       (tb_ir_sb_out[0*26 +: 26]),
    .x_create_dp_en       (tb_is_dp_en),
    .x_create_gateclk_en  (1'b1),
    .x_entry_vld          (1'b1),
    .x_read_data          (),
    .x_read_nwisa         (pe_rd0)
  );
  ct_idu_is_pipe_entry x_vendor_is_pe1 (
    .cpurst_b             (cpurst_b),
    .forever_cpuclk       (clk),
    .cp0_yy_clk_en        (1'b1),
    .cp0_idu_icg_en       (1'b1),
    .pad_yy_icg_scan_en   (1'b0),
    .x_create_data        (271'd0),
    .x_create_nwisa       (tb_ir_sb_out[1*26 +: 26]),
    .x_create_dp_en       (tb_is_dp_en),
    .x_create_gateclk_en  (1'b1),
    .x_entry_vld          (1'b1),
    .x_read_data          (),
    .x_read_nwisa         (pe_rd1)
  );
  ct_idu_is_pipe_entry x_vendor_is_pe2 (
    .cpurst_b             (cpurst_b),
    .forever_cpuclk       (clk),
    .cp0_yy_clk_en        (1'b1),
    .cp0_idu_icg_en       (1'b1),
    .pad_yy_icg_scan_en   (1'b0),
    .x_create_data        (271'd0),
    .x_create_nwisa       (tb_ir_sb_out[2*26 +: 26]),
    .x_create_dp_en       (tb_is_dp_en),
    .x_create_gateclk_en  (1'b1),
    .x_entry_vld          (1'b1),
    .x_read_data          (),
    .x_read_nwisa         (pe_rd2)
  );
  ct_idu_is_pipe_entry x_vendor_is_pe3 (
    .cpurst_b             (cpurst_b),
    .forever_cpuclk       (clk),
    .cp0_yy_clk_en        (1'b1),
    .cp0_idu_icg_en       (1'b1),
    .pad_yy_icg_scan_en   (1'b0),
    .x_create_data        (271'd0),
    .x_create_nwisa       (tb_ir_sb_out[3*26 +: 26]),
    .x_create_dp_en       (tb_is_dp_en),
    .x_create_gateclk_en  (1'b1),
    .x_entry_vld          (1'b1),
    .x_read_data          (),
    .x_read_nwisa         (pe_rd3)
  );

  // ------------------------------------------------------------------------
  // ROB sideband array + ROB PC recovery
  // ------------------------------------------------------------------------
  reg  [3:0]            tb_rob_create_en;
  reg  [4*64-1:0]       tb_rob_create_ptr;
  reg  [4*26-1:0]       tb_rob_create_sb;
  reg  [6*64-1:0]       tb_rob_read_ptr;
  reg  [2:0]            tb_rob_retire_updt;
  reg  [2:0]            tb_rob_read_vld;
  reg  [2:0]            tb_rob_read_entry_vld;
  wire [3*26-1:0]       tb_retire_sb;

  ct_nwisa_rob_meta #(.ROB_DEPTH(64), .SB_W(26)) u_rob_meta (
    .clk             (clk),
    .cpurst_b        (cpurst_b),
    .flush           (bfi_flush),
    .create_en       (tb_rob_create_en),
    .create_ptr      (tb_rob_create_ptr),
    .create_sb       (tb_rob_create_sb),
    .read_ptr        (tb_rob_read_ptr),
    .retire_updt_vld (tb_rob_retire_updt),
    .rob_read_vld    (tb_rob_read_vld),
    .read_entry_vld  (tb_rob_read_entry_vld),
    .retire_sb       (tb_retire_sb)
  );

  reg  [2:0]            tb_slot_vld;
  wire [3*PC_W-1:0]     tb_cur_pc, tb_next_bundle_pc, tb_fault_pc;
  wire [3*PC_W-1:0]     tb_trap_pc, tb_seq_pc;
  wire [3*4-1:0]        tb_cf_kind;
  wire [2:0]            tb_trap_present, tb_next_vld, tb_last, tb_first;
  wire [2:0]            tb_pcfifo_vld, tb_ref_invalid;
  wire [3*5-1:0]        tb_pcfifo_id;
  wire [3*8-1:0]        tb_isa_meta_ref;
  reg  [3*PC_W-1:0]     tb_pcf_next_pc;
  reg  [2:0]            tb_pcf_cmplt;

  ct_nwisa_rob_pc #(.PC_W(PC_W), .SB_W(26), .MMT_W(99)) u_rob_pc (
    .retire_sb       (tb_retire_sb),
    .slot_vld        (tb_slot_vld),
    .mmt_rd_data     ({mmt_rd_data2, mmt_rd_data1, mmt_rd_data0}),
    .pcfifo_next_pc  (tb_pcf_next_pc),
    .pcfifo_cmplt    (tb_pcf_cmplt),
    .cur_pc          (tb_cur_pc),
    .next_bundle_pc  (tb_next_bundle_pc),
    .fault_pc        (tb_fault_pc),
    .trap_pc         (tb_trap_pc),
    .seq_pc          (tb_seq_pc),
    .cf_kind         (tb_cf_kind),
    .trap_present    (tb_trap_present),
    .next_vld        (tb_next_vld),
    .last            (tb_last),
    .first           (tb_first),
    .pcfifo_vld      (tb_pcfifo_vld),
    .pcfifo_id       (tb_pcfifo_id),
    .isa_meta_ref    (tb_isa_meta_ref),
    .ref_invalid     (tb_ref_invalid)
  );

  // mmt_rd_all = {slot2, slot1, slot0} (slot k at [k*99 +: 99])
  wire [3*99-1:0] mmt_rd_all = {mmt_rd_data2, mmt_rd_data1, mmt_rd_data0};

  // ------------------------------------------------------------------------
  // UB: pack capture arrays
  // ------------------------------------------------------------------------
  reg  [3:0]            cap_slot_vld [0:MAX_PKT-1];
  reg  [4*202-1:0]      cap_luop     [0:MAX_PKT-1];
  reg  [4*49-1:0]       cap_macro    [0:MAX_PKT-1];
  reg  [4*26-1:0]       cap_sb       [0:MAX_PKT-1];
  reg  [4*81-1:0]       cap_biq      [0:MAX_PKT-1];
  integer               cap_npkts, cap_uops;
  integer               bfi_frames, dbr_frames, meta_writes, pcf_creates;
  integer               tap_checks, tap_err;
  integer pi;

  always @* begin
    for (pi = 0; pi < 3; pi = pi + 1) begin
      tb_pcf_next_pc[pi*PC_W +: PC_W] =
        pcf_pop_data[pi*135 + 92 +: PC_W];
      tb_pcf_cmplt[pi] = pcf_pop_pop_vld[pi] &
                         pcf_pop_data[pi*135 + 133] &
                         pcf_pop_data[pi*135 + 132];
    end
  end

  // monitor + capture + raw event log
  integer mi, mj;
  integer slots_this_pkt;
  always @(posedge clk) begin
    if (cpurst_b) begin
      if (bf_valid && bf_ready) bfi_frames <= bfi_frames + 1;
      if (dbr_valid && dbr_ready) dbr_frames <= dbr_frames + 1;
      if (meta_wr_en) begin
        meta_writes <= meta_writes + 1;
        $fwrite(obs_fd, "META %0d %h %0d %0d %0d %0d\n",
                meta_wr_ref, meta_bundle_pc, meta_bundle_len, meta_fmt,
                meta_cf_kind, meta_trap_present);
      end
      if (pcf_create_vld[0] && pcf_create_ready[0])
        $fwrite(obs_fd, "PCREATE 0 %h %0d\n",
                pcf_create_data[0*91 +: 91], pcf_create_idx[4:0]);
      if (pcf_create_vld[1] && pcf_create_ready[1])
        $fwrite(obs_fd, "PCREATE 1 %h %0d\n",
                pcf_create_data[1*91 +: 91], pcf_create_idx[9:5]);
      if (pkt_valid && pkt_ready && cap_npkts < MAX_PKT) begin
        cap_slot_vld[cap_npkts] <= pkt_slot_vld;
        cap_luop[cap_npkts] <= pkt_luop;
        cap_macro[cap_npkts] <= pkt_macro_t;
        cap_sb[cap_npkts] <= nwisa_sb;
        cap_biq[cap_npkts] <= biq_bus;
        for (mi = 0; mi < 4; mi = mi + 1) begin
          if (pkt_slot_vld[mi]) begin
            $fwrite(obs_fd, "PKT %0d %0d %h %h %h %h\n",
                    cap_npkts, mi,
                    pkt_luop[mi*202 +: 202],
                    pkt_macro_t[mi*49 +: 49],
                    nwisa_sb[mi*26 +: 26],
                    biq_bus[mi*81 +: 81]);
          end
        end
        slots_this_pkt = pkt_slot_vld[0] + pkt_slot_vld[1] +
                         pkt_slot_vld[2] + pkt_slot_vld[3];
        cap_uops <= cap_uops + slots_this_pkt;
        cap_npkts <= cap_npkts + 1;
      end
    end
  end

  // ------------------------------------------------------------------------
  // Tasks
  // ------------------------------------------------------------------------
  task tb_step;
    begin
      @(posedge clk);
      #2;
    end
  endtask

  task do_beat;
    input [PC_W-1:0] line_addr;
    input            way_sel;
    input            acc_err_in;
    input            pgflt_in;
    input [127:0]    data_in;
    integer accepted;
    begin
      vif_vpc_hw    = line_addr[PC_W-1:1];
      vif_way0_hit  = way_sel;
      vif_way0_data = way_sel ? data_in : ~data_in;
      vif_way1_data = way_sel ? ~data_in : data_in;
      vif_acc_err   = acc_err_in;
      vif_pgflt     = pgflt_in;
      vif_vld       = 1'b1;
      accepted      = 0;
      while (!accepted) begin
        #1;
        tap_checks = tap_checks + 1;
        if (tap_fetch_valid !== 1'b1) begin
          tap_err = tap_err + 1;
          $display("TAP_ERR valid line=%h t=%0t", line_addr, $time);
        end
        if (tap_fetch_addr !== line_addr) begin
          tap_err = tap_err + 1;
          $display("TAP_ERR addr exp=%h got=%h t=%0t", line_addr,
                   tap_fetch_addr, $time);
        end
        if (tap_fetch_valid && !(acc_err_in || pgflt_in) &&
            (tap_fetch_wmask !== 4'b1111 ||
             tap_fetch_data !== {data_in[15:0], data_in[31:16],
                                 data_in[47:32], data_in[63:48],
                                 data_in[79:64], data_in[95:80],
                                 data_in[111:96], data_in[127:112]})) begin
          tap_err = tap_err + 1;
          $display("TAP_ERR normal wm=%b data_match=%0d t=%0t",
                   tap_fetch_wmask,
                   (tap_fetch_data === {data_in[15:0], data_in[31:16],
                                        data_in[47:32], data_in[63:48],
                                        data_in[79:64], data_in[95:80],
                                        data_in[111:96], data_in[127:112]}),
                   $time);
        end
        if (tap_fetch_valid && (acc_err_in || pgflt_in) &&
            (tap_fetch_wmask !== 4'b0000 || tap_fetch_exc_vld !== 1'b1)) begin
          tap_err = tap_err + 1;
          $display("TAP_ERR exc line=%h wm=%b ev=%b t=%0t", line_addr,
                   tap_fetch_wmask, tap_fetch_exc_vld, $time);
        end
        if (tap_fetch_ready) begin
          tb_step();
          accepted = 1;
        end else begin
          tb_step();
        end
      end
      vif_vld     = 1'b0;
      vif_acc_err = 1'b0;
      vif_pgflt   = 1'b0;
    end
  endtask

  // ------------------------------------------------------------------------
  // Variables for post-processing
  // ------------------------------------------------------------------------
  integer p, s, k, port, base, nslots, rob_total;
  reg [103:0] tmp_id_out, tmp_ir_out, tmp_is_bus;
  reg [7:0]   tmp_ref;
  reg [4:0]   tmp_pcf_id;
  reg         tmp_vld;
  reg [48:0]  tmp_mt;
  reg [201:0] tmp_luop;
  reg [80:0]  tmp_biq;
  reg [63:0]  tmp_src0;

  // ------------------------------------------------------------------------
  // Main
  // ------------------------------------------------------------------------
  initial begin
    if (!$value$plusargs("OBS=%s", obs_path)) begin
      $display("TB ERROR missing +OBS");
      $finish;
    end
    obs_fd = $fopen(obs_path, "w");
    cpurst_b = 1'b0;
    vif_vld = 1'b0;
    vif_vpc_hw = {(PC_W-1){1'b0}};
    vif_way0_data = 128'd0;
    vif_way1_data = 128'd0;
    vif_way0_hit = 1'b0;
    vif_acc_err = 1'b0;
    vif_pgflt = 1'b0;
    tb_mmt_rd_en = 4'b0000;
    tb_mmt_rd_ref0 = 8'd0; tb_mmt_rd_ref1 = 8'd0;
    tb_mmt_rd_ref2 = 8'd0; tb_mmt_rd_ref3 = 8'd0;
    tb_bju_ref = 8'd0;
    tb_bju_rd_en = 1'b0;
    tb_bju_rd_idx = 5'd0;
    tb_cmplt_vld = 1'b0; tb_cmplt_idx = 5'd0;
    tb_cmplt_next_pc = 40'd0; tb_cmplt_taken = 1'b0;
    tb_pop_vld = 3'b000; tb_pop_idx = 15'd0;
    tb_arm_biq = 81'd0; tb_arm_pcf_rec = 91'd0;
    tb_arm_src0 = 64'd0; tb_arm_trap = 1'b0;
    tb_arm_valid = 1'b0; tb_arm_pcfifo_id = 5'd0;
    tb_id_sb_in = 104'd0; tb_id_stall = 1'b1;
    tb_ir_stall = 1'b1; tb_is_dp_en = 1'b0;
    tb_rob_create_en = 4'd0; tb_rob_create_ptr = 256'd0;
    tb_rob_create_sb = 104'd0;
    tb_rob_read_ptr = 384'd0;
    tb_rob_retire_updt = 3'd0;
    tb_rob_read_vld = 3'd0;
    tb_rob_read_entry_vld = 3'd0;
    tb_slot_vld = 3'd0;
    cap_npkts = 0;
    cap_uops = 0;
    bfi_frames = 0; dbr_frames = 0; meta_writes = 0; pcf_creates = 0;
    tap_checks = 0; tap_err = 0;
    rob_total = 0;

    repeat (4) @(posedge clk);
    @(negedge clk);
    cpurst_b = 1'b1;

    // ---- Phase 1: drive vendor-format IFU fetch beats ----
`include "p3e_smoke_stim.vh"

    // drain D3/D4/MMT/pcfifo pipeline
    repeat (300) @(posedge clk);

    // ---- Phase 2: BJU completion for every CF macro (real BJU arm) ----
    for (p = 0; p < cap_npkts; p = p + 1) begin
      for (s = 0; s < 4; s = s + 1) begin
        if (cap_slot_vld[p][s]) begin
          tmp_luop = cap_luop[p][s*202 +: 202];
          tmp_mt   = cap_macro[p][s*49 +: 49];
          if (tmp_luop[180] && (tmp_mt[40:37] != 4'd0)) begin
            tmp_ref = tmp_mt[48:41];
            tmp_biq = cap_biq[p][s*81 +: 81];
            @(negedge clk);
            tb_bju_ref = tmp_ref;
            tb_bju_rd_en = 1'b0;
            tb_mmt_rd_en = 4'b1000;
            tb_mmt_rd_ref3 = tmp_ref;
            #1;
            tmp_pcf_id = ad_bju_id;
            if (!ad_bju_vld) $display("TB_WARN bju pcf lookup invalid ref=%0d", tmp_ref);
            tb_bju_rd_idx = tmp_pcf_id;
            tb_bju_rd_en = 1'b1;
            #1;
            tmp_vld = pcf_bju_rd_vld;
            tb_arm_biq = tmp_biq;
            tb_arm_pcf_rec = pcf_bju_rd_data;
            tb_arm_src0 = 64'h0000000080000100;
            tb_arm_trap = mmt_rd_data3[97];
            tb_arm_valid = 1'b1;
            tb_arm_pcfifo_id = tmp_pcf_id;
            #1;
            $fwrite(obs_fd,
              "BJU %0d %0d %h %h %h %h %h %0d %0d %h %0d %0d %0d\n",
              tmp_ref, tmp_pcf_id, tmp_biq, tb_arm_pcf_rec, tb_arm_src0,
              arm_next_bundle_pc, arm_taken, arm_trap_present,
              arm_link_vld, arm_link_value, arm_link_dst, arm_link_we,
              arm_view_consistent);
            if (tmp_vld !== 1'b1) $display("TB_WARN bju rd invalid");
            tb_cmplt_vld = 1'b1;
            tb_cmplt_idx = arm_cmplt_idx;
            tb_cmplt_next_pc = arm_cmplt_next_pc;
            tb_cmplt_taken = arm_cmplt_taken;
            @(posedge clk);
            #2;
            @(negedge clk);
            tb_cmplt_vld = 1'b0;
            tb_bju_rd_en = 1'b0;
            tb_mmt_rd_en = 4'b0000;
            tb_arm_valid = 1'b0;
          end
        end
      end
    end

    // ---- Phase 3: sideband transport ID -> IR -> IS -> ROB ----
    for (p = 0; p < cap_npkts; p = p + 1) begin
      // ID dp write (TB-injected legacy write enable ctrl_dp_id_stall=0)
      @(negedge clk);
      tb_id_sb_in = cap_sb[p];
      tb_id_stall = 1'b0;
      @(posedge clk);
      #2;
      tmp_id_out = tb_id_sb_out;
      @(negedge clk);
      tb_id_stall = 1'b1;
      // IR dp write (TB-injected ctrl_ir_stall=0)
      tb_ir_stall = 1'b0;
      @(posedge clk);
      #2;
      tmp_ir_out = tb_ir_sb_out;
      @(negedge clk);
      tb_ir_stall = 1'b1;
      // IS pipe entries write (TB-injected x_create_dp_en=1)
      tb_is_dp_en = 1'b1;
      @(posedge clk);
      #2;
      @(negedge clk);
      tb_is_dp_en = 1'b0;
      tmp_is_bus = {pe_rd3, pe_rd2, pe_rd1, pe_rd0};
      $fwrite(obs_fd, "TRANS %0d %h %h %h\n",
              p, tmp_id_out, tmp_ir_out, tmp_is_bus);
      // ROB create (TB-injected create pointers; slots packed to ports 0..)
      tb_rob_create_en = 4'b0000;
      tb_rob_create_ptr = 256'd0;
      tb_rob_create_sb = 104'd0;
      port = 0;
      for (k = 0; k < 4; k = k + 1) begin
        if (cap_slot_vld[p][k]) begin
          tb_rob_create_en[port] = 1'b1;
          tb_rob_create_ptr[port*64 + rob_total] = 1'b1;
          tb_rob_create_sb[port*26 +: 26] = tmp_is_bus[k*26 +: 26];
          rob_total = rob_total + 1;
          port = port + 1;
        end
      end
      @(posedge clk);
      #2;
      @(negedge clk);
      tb_rob_create_en = 4'b0000;
    end

    // ---- Phase 4: ROB retire readout + MMT read + ROB PC check ----
    base = 0;
    while (base < rob_total) begin
      nslots = rob_total - base;
      if (nslots > 3) nslots = 3;
      // capture up to 3 ROB sidebands into retire shadows
      @(negedge clk);
      tb_rob_read_ptr = 384'd0;
      for (k = 0; k < nslots; k = k + 1)
        tb_rob_read_ptr[k*64 + (base + k)] = 1'b1;
      tb_rob_retire_updt = 3'b000;
      tb_rob_read_vld = 3'b111;
      tb_rob_read_entry_vld = 3'b000;
      @(posedge clk);
      #2;
      @(negedge clk);
      tb_rob_read_vld = 3'b000;
      // valid slot mask (slots 0..nslots-1)
      if (nslots == 3) tb_slot_vld = 3'b111;
      else if (nslots == 2) tb_slot_vld = 3'b011;
      else tb_slot_vld = 3'b001;
      // MMT read refs from retire sidebands
      tb_mmt_rd_en = {1'b0, tb_slot_vld[2], tb_slot_vld[1], tb_slot_vld[0]};
      tb_mmt_rd_ref0 = tb_retire_sb[0*26 +: 8];
      tb_mmt_rd_ref1 = tb_retire_sb[1*26 +: 8];
      tb_mmt_rd_ref2 = tb_retire_sb[2*26 +: 8];
      // pcfifo pop for last pieces with pcfifo
      tb_pop_vld = 3'b000;
      tb_pop_idx = 15'd0;
      for (k = 0; k < nslots; k = k + 1) begin
        if (tb_slot_vld[k] && tb_retire_sb[k*26 + 15] &&
            tb_retire_sb[k*26 + 20]) begin
          tb_pop_vld[k] = 1'b1;
          tb_pop_idx[k*5 +: 5] = tb_retire_sb[k*26 + 21 +: 5];
        end
      end
      #1;
      $fwrite(obs_fd,
        "RET %0d %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
        base, tb_slot_vld, tb_retire_sb,
        {mmt_rd_data2, mmt_rd_data1, mmt_rd_data0},
        tb_cur_pc, tb_next_bundle_pc, tb_fault_pc, tb_trap_pc, tb_seq_pc,
        tb_cf_kind, tb_trap_present, tb_next_vld, tb_last, tb_first,
        tb_pcfifo_vld, tb_pcfifo_id, tb_isa_meta_ref, tb_ref_invalid,
        pcf_pop_data);
      $fwrite(obs_fd, "RETP %0d %h %h\n",
              base, pcf_pop_pop_vld, tb_pcf_cmplt);
      // allow pcfifo pop to take effect at the edge
      @(posedge clk);
      #2;
      @(negedge clk);
      tb_pop_vld = 3'b000;
      tb_slot_vld = 3'b000;
      tb_mmt_rd_en = 4'b0000;
      base = base + nslots;
    end

    // ---- final counters ----
    $fwrite(obs_fd,
      "STAT bfi_frames=%0d dbr_frames=%0d pkts=%0d uops=%0d meta_writes=%0d rob_total=%0d tap_checks=%0d tap_err=%0d d4_packets=%0d d4_uops=%0d d4_viol=%0d d4_ngt64=%0d mmt_alloc=%0d mmt_err=%0d mmt_live=%0d pcf_full=%0d\n",
      bfi_frames, dbr_frames, cap_npkts, cap_uops, meta_writes, rob_total,
      tap_checks, tap_err, mon_packets, mon_uops, mon_violations,
      mon_n_gt64, mmt_mon_alloc, mmt_mon_err, mmt_mon_live_count, pcf_full);

    $fclose(obs_fd);
    $display("TB_P3E_SPLICE DONE bfi_frames=%0d dbr_frames=%0d pkts=%0d rob_total=%0d meta_writes=%0d tap_err=%0d d4_viol=%0d mmt_err=%0d",
             bfi_frames, dbr_frames, cap_npkts, rob_total, meta_writes,
             tap_err, mon_violations, mmt_mon_err);
    $finish;
  end

endmodule
