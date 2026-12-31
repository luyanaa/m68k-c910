// ============================================================================
// tb_p3d_fault_token.v -- NWISA BJU fault token / replaceable predicate TB
// ============================================================================
// Instantiates two ct_nwisa_bju_arm copies (CANON_PRED_MODE=0 provisional and
// CANON_PRED_MODE=1 strict-sign alternative) and drives the same token-focused
// vector stream; verifies all token/raw/exc_class_fetch combinations (bare vs
// MMU-on), misalign/range/canon priority, and demonstrates the replaceable
// canonical predicate table via parameter.  Pass 3 writes no CSR/mtval (the
// arm has no CSR outputs; structural check in nwisa_p3d_fault_check.py).
// Event format identical to tb_p3d_bju_arm.v.
// ============================================================================
`timescale 1ns/1ps

module tb_p3d_fault_token;
  localparam PC_W = 40;
  localparam BIQ_W = 81;
  localparam STATIC_W = PC_W + 51;

  reg [BIQ_W-1:0] biq;
  reg [STATIC_W-1:0] pcf_rec;
  reg [63:0] src0_value;
  reg mmu_en;
  reg guard_taken_i;
  reg trap_present_i;
  reg valid_i;
  reg [4:0] pcfifo_id_i;

  wire [63:0] tgt_hi0, tgt_hi1;
  wire [63:0] tgt_raw0, tgt_raw1;
  wire [PC_W-1:0] next_pc0, next_pc1;
  wire [7:0] width0, width1;
  wire ok0, ok1, mis0, mis1, rng0, rng1, can0, can1, mmu0, mmu1, tk0, tk1;
  wire [5:0] exc0, exc1;

  ct_nwisa_bju_arm #(.PC_W(PC_W), .CANON_PRED_MODE(0)) u_arm_mode0 (
    .biq(biq), .pcf_rec(pcf_rec), .src0_value(src0_value),
    .mmu_en(mmu_en), .guard_taken_i(guard_taken_i),
    .trap_present_i(trap_present_i), .valid_i(valid_i),
    .pcfifo_id_i(pcfifo_id_i),
    .bundle_pc(), .bundle_len(), .next_bundle_pc(next_pc0),
    .taken(tk0), .cf_kind(), .trap_present(), .guard_vld_o(),
    .guard_pred_o(), .bht_pred_o(), .chk_idx_o(), .macro_ref_o(),
    .isa_meta_ref_o(), .biq_src0_desc(), .mon_view_consistent(),
    .link_vld(), .link_dst(), .link_value(), .link_we(),
    .tgt_raw(tgt_raw0), .tgt_impl_width(width0), .tgt_hi(tgt_hi0),
    .tgt_ok(ok0), .tgt_misaligned(mis0), .tgt_range_viol(rng0),
    .tgt_canon_viol(can0), .mmu_en_o(mmu0), .exc_class_fetch(exc0),
    .cmplt_vld(), .cmplt_idx(), .cmplt_next_pc(), .cmplt_taken()
  );

  ct_nwisa_bju_arm #(.PC_W(PC_W), .CANON_PRED_MODE(1)) u_arm_mode1 (
    .biq(biq), .pcf_rec(pcf_rec), .src0_value(src0_value),
    .mmu_en(mmu_en), .guard_taken_i(guard_taken_i),
    .trap_present_i(trap_present_i), .valid_i(valid_i),
    .pcfifo_id_i(pcfifo_id_i),
    .bundle_pc(), .bundle_len(), .next_bundle_pc(next_pc1),
    .taken(tk1), .cf_kind(), .trap_present(), .guard_vld_o(),
    .guard_pred_o(), .bht_pred_o(), .chk_idx_o(), .macro_ref_o(),
    .isa_meta_ref_o(), .biq_src0_desc(), .mon_view_consistent(),
    .link_vld(), .link_dst(), .link_value(), .link_we(),
    .tgt_raw(tgt_raw1), .tgt_impl_width(width1), .tgt_hi(tgt_hi1),
    .tgt_ok(ok1), .tgt_misaligned(mis1), .tgt_range_viol(rng1),
    .tgt_canon_viol(can1), .mmu_en_o(mmu1), .exc_class_fetch(exc1),
    .cmplt_vld(), .cmplt_idx(), .cmplt_next_pc(), .cmplt_taken()
  );

  integer fd_ev, fd_obs, r, cyc;
  reg [1023:0] ev_path, obs_path;
  reg [BIQ_W-1:0] f_biq;
  reg [STATIC_W-1:0] f_pcf;
  reg [63:0] f_src0;
  integer f_mmu, f_guard, f_trap, f_valid, f_pid;

  initial begin
    if (!$value$plusargs("EV=%s", ev_path) ||
        !$value$plusargs("OBS=%s", obs_path)) begin
      $display("FAIL: missing +EV/+OBS");
      $finish(1);
    end
    fd_ev = $fopen(ev_path, "r");
    fd_obs = $fopen(obs_path, "w");
    if (fd_ev == 0 || fd_obs == 0) begin
      $display("FAIL: open file");
      $finish(1);
    end
    biq = 0; pcf_rec = 0; src0_value = 0; mmu_en = 0;
    guard_taken_i = 1; trap_present_i = 0; valid_i = 0; pcfifo_id_i = 0;
    while (!$feof(fd_ev)) begin
      r = $fscanf(fd_ev, "%d %h %h %h %d %d %d %d %d\n",
                  cyc, f_biq, f_pcf, f_src0, f_mmu, f_guard,
                  f_trap, f_valid, f_pid);
      if (r == 9) begin
        biq = f_biq;
        pcf_rec = f_pcf;
        src0_value = f_src0;
        mmu_en = f_mmu[0];
        guard_taken_i = f_guard[0];
        trap_present_i = f_trap[0];
        valid_i = f_valid[0];
        pcfifo_id_i = f_pid[4:0];
        #1;
        $fwrite(fd_obs, "%0d %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                cyc,
                tgt_raw0, width0, tgt_hi0, ok0, mis0, rng0, can0, mmu0,
                exc0, next_pc0, tk0,
                tgt_raw1, width1, tgt_hi1, ok1, mis1, rng1, can1, mmu1,
                exc1, next_pc1, tk1);
      end
    end
    $fclose(fd_ev);
    $fclose(fd_obs);
    $display("TB_P3D_FAULT_TOKEN done");
    $finish(0);
  end
endmodule
