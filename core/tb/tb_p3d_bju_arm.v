// ============================================================================
// tb_p3d_bju_arm.v -- NWISA BJU arm combinational vector TB (P3-D lane)
// ============================================================================
// Drives one vector per event line (no clock; arm is combinational), waits
// #1, logs all CF-result metadata / token / completion outputs to +OBS.
// Golden comparison is in core/tb/nwisa_p3d_bju_check.py.
// Event line: cyc biq pcf_rec src0 mmu guard trap valid pcfifo_id (hex/dec)
// ============================================================================
`timescale 1ns/1ps

module tb_p3d_bju_arm;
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

  wire [PC_W-1:0] bundle_pc;
  wire [6:0] bundle_len;
  wire [PC_W-1:0] next_bundle_pc;
  wire taken;
  wire [3:0] cf_kind;
  wire trap_present;
  wire guard_vld_o;
  wire [4:0] guard_pred_o;
  wire bht_pred_o;
  wire [24:0] chk_idx_o;
  wire [7:0] macro_ref_o;
  wire [7:0] isa_meta_ref_o;
  wire [10:0] biq_src0_desc;
  wire mon_view_consistent;
  wire link_vld;
  wire [10:0] link_dst;
  wire [PC_W-1:0] link_value;
  wire link_we;
  wire [63:0] tgt_raw;
  wire [7:0] tgt_impl_width;
  wire [63:0] tgt_hi;
  wire tgt_ok;
  wire tgt_misaligned;
  wire tgt_range_viol;
  wire tgt_canon_viol;
  wire mmu_en_o;
  wire [5:0] exc_class_fetch;
  wire cmplt_vld;
  wire [4:0] cmplt_idx;
  wire [PC_W-1:0] cmplt_next_pc;
  wire cmplt_taken;

  ct_nwisa_bju_arm #(
    .PC_W (PC_W),
    .CANON_PRED_MODE (0)
  ) u_dut (
    .biq(biq),
    .pcf_rec(pcf_rec),
    .src0_value(src0_value),
    .mmu_en(mmu_en),
    .guard_taken_i(guard_taken_i),
    .trap_present_i(trap_present_i),
    .valid_i(valid_i),
    .pcfifo_id_i(pcfifo_id_i),
    .bundle_pc(bundle_pc),
    .bundle_len(bundle_len),
    .next_bundle_pc(next_bundle_pc),
    .taken(taken),
    .cf_kind(cf_kind),
    .trap_present(trap_present),
    .guard_vld_o(guard_vld_o),
    .guard_pred_o(guard_pred_o),
    .bht_pred_o(bht_pred_o),
    .chk_idx_o(chk_idx_o),
    .macro_ref_o(macro_ref_o),
    .isa_meta_ref_o(isa_meta_ref_o),
    .biq_src0_desc(biq_src0_desc),
    .mon_view_consistent(mon_view_consistent),
    .link_vld(link_vld),
    .link_dst(link_dst),
    .link_value(link_value),
    .link_we(link_we),
    .tgt_raw(tgt_raw),
    .tgt_impl_width(tgt_impl_width),
    .tgt_hi(tgt_hi),
    .tgt_ok(tgt_ok),
    .tgt_misaligned(tgt_misaligned),
    .tgt_range_viol(tgt_range_viol),
    .tgt_canon_viol(tgt_canon_viol),
    .mmu_en_o(mmu_en_o),
    .exc_class_fetch(exc_class_fetch),
    .cmplt_vld(cmplt_vld),
    .cmplt_idx(cmplt_idx),
    .cmplt_next_pc(cmplt_next_pc),
    .cmplt_taken(cmplt_taken)
  );

  integer fd_ev, fd_obs, r, cyc;
  reg [1023:0] ev_path, obs_path;
  reg [BIQ_W-1:0] f_biq;
  reg [STATIC_W-1:0] f_pcf;
  reg [63:0] f_src0;
  integer f_mmu, f_guard, f_trap, f_valid, f_pid;

  initial begin
    if (!$value$plusargs("EV=%s", ev_path)) begin
      $display("FAIL: missing +EV");
      $finish(1);
    end
    if (!$value$plusargs("OBS=%s", obs_path)) begin
      $display("FAIL: missing +OBS");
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
        $fwrite(fd_obs, "%0d %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                cyc, bundle_pc, bundle_len, next_bundle_pc, taken, cf_kind,
                trap_present, guard_vld_o, guard_pred_o, bht_pred_o,
                chk_idx_o, macro_ref_o, isa_meta_ref_o, biq_src0_desc,
                mon_view_consistent, link_vld, link_dst, link_value, link_we,
                tgt_raw, tgt_impl_width, tgt_hi, tgt_ok, tgt_misaligned,
                tgt_range_viol, tgt_canon_viol, mmu_en_o, exc_class_fetch,
                cmplt_vld, cmplt_idx, cmplt_next_pc, cmplt_taken);
      end
    end
    $fclose(fd_ev);
    $fclose(fd_obs);
    $display("TB_P3D_BJU_ARM done");
    $finish(0);
  end

endmodule
