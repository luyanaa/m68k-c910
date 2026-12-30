// tb_p2c_det_mutation.v -- Pass 2c detector mutation matrix (INTEGRATION4 §4-3).
// Direct detector-bus fault injection:
//   * every live pipe3/pipe4 field bit flip (uop and final sides) errors;
//   * SC masked field (fence_mode/icc/inst_mode) uop flips do NOT error but
//     increment masked by 3; SC final flips violate the permanent switch guard
//     (even when cmp_en=0 / flush=1);
//   * SC predicate flip (dedicated legacy-domain inputs) stops masking and
//     exposes the 3 masked fields;
//   * near-miss rows (AMO atomic=1/type=00, fence.i/sfence atomic=0/type=01)
//     have predicate false: masked field flips MUST error;
//   * X injection on any bus including masked fields errors;
//   * flush masks compare (counters not reset), type_viol counting semantics.
`include "uisa_defs.v"

module tb_p2c_det_mutation;
  reg clk;
  always #5 clk = ~clk;
  reg cpurst_b;

  // ---- packed detector buses ----
  reg [38:0] p3_l, p3_u, p3_f;
  reg        p3_issue, p3_flush, p3_tv;
  reg [49:0] p4_l, p4_u, p4_f;
  reg        p4_issue, p4_flush, p4_tv;
  reg        p4_pred_atomic;
  reg [1:0]  p4_pred_type;

  reg [49:0] sc_mask;
  localparam [49:0] P4_SC_MASK = 50'h000000037C0;

  wire [31:0] d3_cmp, d3_err, d3_tv, d3_mask;
  wire [31:0] d4_cmp, d4_err, d4_tv, d4_mask;

  // p3 packed layout: atomic[0] sx[1] type[3:2] size[5:4] fls[6]
  // lsfifo[7] o0[8] ldr[9] offset[21:10] offplus[34:22] shift[38:35]
  ct_idu_uop_p3det u_d3(
    .clk(clk), .cpurst_b(cpurst_b), .flush(p3_flush), .issue_vld(p3_issue),
    .legacy_atomic(p3_l[0]), .uop_atomic(p3_u[0]), .final_atomic(p3_f[0]),
    .legacy_sign_extend(p3_l[1]), .uop_sign_extend(p3_u[1]), .final_sign_extend(p3_f[1]),
    .legacy_inst_type(p3_l[3:2]), .uop_inst_type(p3_u[3:2]), .final_inst_type(p3_f[3:2]),
    .legacy_inst_size(p3_l[5:4]), .uop_inst_size(p3_u[5:4]), .final_inst_size(p3_f[5:4]),
    .legacy_inst_fls(p3_l[6]), .uop_inst_fls(p3_u[6]), .final_inst_fls(p3_f[6]),
    .legacy_lsfifo(p3_l[7]), .uop_lsfifo(p3_u[7]), .final_lsfifo(p3_f[7]),
    .legacy_off_0_extend(p3_l[8]), .uop_off_0_extend(p3_u[8]), .final_off_0_extend(p3_f[8]),
    .legacy_inst_ldr(p3_l[9]), .uop_inst_ldr(p3_u[9]), .final_inst_ldr(p3_f[9]),
    .legacy_offset(p3_l[21:10]), .uop_offset(p3_u[21:10]), .final_offset(p3_f[21:10]),
    .legacy_offset_plus(p3_l[34:22]), .uop_offset_plus(p3_u[34:22]), .final_offset_plus(p3_f[34:22]),
    .legacy_shift(p3_l[38:35]), .uop_shift(p3_u[38:35]), .final_shift(p3_f[38:35]),
    .type_viol(p3_tv),
    .compare_count(d3_cmp), .error_count(d3_err),
    .type_viol_count(d3_tv), .masked_count(d3_mask));

  // p4 packed layout: atomic[0] st[1] type[3:2] size[5:4] fence_mode[9:6]
  // icc[10] inst_flush[11] inst_mode[13:12] inst_share[14] mmu_req[15]
  // inst_fls[16] inst_str[17] lsfifo[18] off_0_extend[19] offset[31:20]
  // offset_plus[44:32] shift[48:45] sync_fence[49]
  ct_idu_uop_p4det u_d4(
    .clk(clk), .cpurst_b(cpurst_b), .flush(p4_flush), .issue_vld(p4_issue),
    .legacy_atomic(p4_l[0]), .uop_atomic(p4_u[0]), .final_atomic(p4_f[0]),
    .legacy_st(p4_l[1]), .uop_st(p4_u[1]), .final_st(p4_f[1]),
    .legacy_inst_type(p4_l[3:2]), .uop_inst_type(p4_u[3:2]), .final_inst_type(p4_f[3:2]),
    .legacy_inst_size(p4_l[5:4]), .uop_inst_size(p4_u[5:4]), .final_inst_size(p4_f[5:4]),
    .legacy_fence_mode(p4_l[9:6]), .uop_fence_mode(p4_u[9:6]), .final_fence_mode(p4_f[9:6]),
    .legacy_icc(p4_l[10]), .uop_icc(p4_u[10]), .final_icc(p4_f[10]),
    .legacy_inst_flush(p4_l[11]), .uop_inst_flush(p4_u[11]), .final_inst_flush(p4_f[11]),
    .legacy_inst_mode(p4_l[13:12]), .uop_inst_mode(p4_u[13:12]), .final_inst_mode(p4_f[13:12]),
    .legacy_inst_share(p4_l[14]), .uop_inst_share(p4_u[14]), .final_inst_share(p4_f[14]),
    .legacy_mmu_req(p4_l[15]), .uop_mmu_req(p4_u[15]), .final_mmu_req(p4_f[15]),
    .legacy_inst_fls(p4_l[16]), .uop_inst_fls(p4_u[16]), .final_inst_fls(p4_f[16]),
    .legacy_inst_str(p4_l[17]), .uop_inst_str(p4_u[17]), .final_inst_str(p4_f[17]),
    .legacy_lsfifo(p4_l[18]), .uop_lsfifo(p4_u[18]), .final_lsfifo(p4_f[18]),
    .legacy_off_0_extend(p4_l[19]), .uop_off_0_extend(p4_u[19]), .final_off_0_extend(p4_f[19]),
    .legacy_offset(p4_l[31:20]), .uop_offset(p4_u[31:20]), .final_offset(p4_f[31:20]),
    .legacy_offset_plus(p4_l[44:32]), .uop_offset_plus(p4_u[44:32]), .final_offset_plus(p4_f[44:32]),
    .legacy_shift(p4_l[48:45]), .uop_shift(p4_u[48:45]), .final_shift(p4_f[48:45]),
    .legacy_sync_fence(p4_l[49]), .uop_sync_fence(p4_u[49]), .final_sync_fence(p4_f[49]),
    .type_viol(p4_tv),
    .legacy_atomic_pred(p4_pred_atomic),
    .legacy_inst_type_pred(p4_pred_type),
    .compare_count(d4_cmp), .error_count(d4_err),
    .type_viol_count(d4_tv), .masked_count(d4_mask));

  function [38:0] mk3;
    input atomic, sext, fls, lsf, o0, ldr;
    input [1:0] itype, isize;
    input [11:0] off;
    input [12:0] offp;
    input [3:0] sh;
    begin
      mk3 = {sh, offp, off, ldr, o0, lsf, fls, isize, itype, sext, atomic};
    end
  endfunction

  function [49:0] mk4;
    input atomic, st, icc, flush, share, mmu, fls, str, lsf, o0, sync;
    input [1:0] itype, isize, mode;
    input [3:0] fmode, sh;
    input [11:0] off;
    input [12:0] offp;
    begin
      mk4 = {sync, sh, offp, off, o0, lsf, str, fls, mmu, share, mode, flush,
             icc, fmode, isize, itype, st, atomic};
    end
  endfunction

  task tick_p3;
    input [8*32-1:0] label;
    input [31:0] exp_de, exp_dc, exp_dt, exp_dm;
    reg [31:0] e0, c0, t0, m0, de, dc, dt, dm;
    begin
      @(negedge clk);
      #1;
      e0 = d3_err; c0 = d3_cmp; t0 = d3_tv; m0 = d3_mask;
      @(posedge clk);
      #1;
      de = d3_err - e0; dc = d3_cmp - c0; dt = d3_tv - t0; dm = d3_mask - m0;
      n_total = n_total + 1;
      if (de != exp_de || dc != exp_dc || dt != exp_dt || dm != exp_dm) begin
        n_fail = n_fail + 1;
        $display("MUTATION CASE label=%0s pipe=3 exp(err=%0d cmp=%0d tv=%0d mask=%0d) got(err=%0d cmp=%0d tv=%0d mask=%0d) FAIL",
                 label, exp_de, exp_dc, exp_dt, exp_dm, de, dc, dt, dm);
      end else begin
        n_pass = n_pass + 1;
      end
    end
  endtask

  task tick_p4;
    input [8*32-1:0] label;
    input [31:0] exp_de, exp_dc, exp_dt, exp_dm;
    reg [31:0] e0, c0, t0, m0, de, dc, dt, dm;
    begin
      @(negedge clk);
      #1;
      e0 = d4_err; c0 = d4_cmp; t0 = d4_tv; m0 = d4_mask;
      @(posedge clk);
      #1;
      de = d4_err - e0; dc = d4_cmp - c0; dt = d4_tv - t0; dm = d4_mask - m0;
      n_total = n_total + 1;
      if (de != exp_de || dc != exp_dc || dt != exp_dt || dm != exp_dm) begin
        n_fail = n_fail + 1;
        $display("MUTATION CASE label=%0s pipe=4 exp(err=%0d cmp=%0d tv=%0d mask=%0d) got(err=%0d cmp=%0d tv=%0d mask=%0d) FAIL",
                 label, exp_de, exp_dc, exp_dt, exp_dm, de, dc, dt, dm);
      end else begin
        n_pass = n_pass + 1;
      end
    end
  endtask

  integer n_total, n_pass, n_fail, b;
  reg [38:0] p3_base, p3_sc0;
  reg [49:0] p4_base, p4_sc, p4_sc_u, p4_amo, p4_fi;

  initial begin
    clk = 1'b0; cpurst_b = 1'b0;
    p3_l=0; p3_u=0; p3_f=0; p3_issue=0; p3_flush=0; p3_tv=0;
    p4_l=0; p4_u=0; p4_f=0; p4_issue=0; p4_flush=0; p4_tv=0;
    p4_pred_atomic=0; p4_pred_type=2'b00;
    sc_mask = P4_SC_MASK;
    n_total=0; n_pass=0; n_fail=0;
    repeat (3) @(posedge clk);
    @(negedge clk); cpurst_b = 1'b1;
    @(posedge clk); #1;

    // =============== pipe3 direct detector matrix ===============
    p3_base = mk3(0, 1, 0, 1, 0, 0, 2'b00, 2'b10, 12'hABC, 13'h1ACC, 4'b0100);
    p3_sc0  = mk3(1, 1, 0, 0, 0, 0, 2'b01, 2'b10, 12'h000, 13'h0010, 4'b0001);
    p3_l = p3_base; p3_u = p3_base; p3_f = p3_base;
    p3_issue = 1; p3_flush = 0; p3_tv = 0;
    tick_p3("p3_base", 0, 1, 0, 0);
    // p3 has no SC mask even on atomic=1/type=01
    p3_l = p3_sc0; p3_u = p3_sc0; p3_f = p3_sc0;
    tick_p3("p3_sc_row_nomask", 0, 1, 0, 0);

    p3_l = p3_base; p3_u = p3_base; p3_f = p3_base;
    for (b = 0; b < 39; b = b + 1) begin
      p3_u = p3_base ^ (39'b1 << b);
      p3_f = p3_base;
      tick_p3("p3_live_uop_flip", 1, 1, 0, 0);
    end
    p3_u = p3_base;
    for (b = 0; b < 39; b = b + 1) begin
      p3_f = p3_base ^ (39'b1 << b);
      tick_p3("p3_live_final_flip", 1, 1, 0, 0);
    end
    p3_f = p3_base;

    // p3 X injection on uop / final / legacy
    p3_u = p3_base; p3_u[21:10] = 12'bx;
    tick_p3("p3_x_uop_offset", 1, 1, 0, 0);
    p3_u = p3_base; p3_f = p3_base; p3_f[38:35] = 4'bx;
    tick_p3("p3_x_final_shift", 1, 1, 0, 0);
    p3_u = p3_base; p3_f = p3_base; p3_l = p3_base; p3_l[0] = 1'bx;
    tick_p3("p3_x_legacy_atomic", 1, 1, 0, 0);
    p3_l = p3_base;

    // p3 flush / type_viol / X type_viol
    p3_tv = 1;
    tick_p3("p3_type_viol", 0, 1, 1, 0);
    p3_flush = 1;
    tick_p3("p3_flush_type_viol", 0, 0, 0, 0);
    p3_flush = 0; p3_issue = 0;
    tick_p3("p3_idle_type_viol", 0, 0, 0, 0);
    p3_issue = 1; p3_tv = 1'bx;
    tick_p3("p3_x_type_viol", 1, 1, 0, 0);
    p3_tv = 0;

    // p3 flush gates live fault
    p3_u = p3_base ^ (39'b1 << 10); p3_flush = 1;
    tick_p3("p3_flush_gate_live", 0, 0, 0, 0);
    p3_flush = 0; p3_u = p3_base; p3_issue = 0;

    // =============== pipe4 direct detector matrix ===============
    p4_base = mk4(0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
                  2'b00, 2'b10, 2'b11, 4'h5, 4'b0100, 12'hABC, 13'h1ACC);
    p4_l = p4_base; p4_u = p4_base; p4_f = p4_base;
    p4_issue = 1; p4_flush = 0; p4_tv = 0;
    p4_pred_atomic = 0; p4_pred_type = 2'b00;
    tick_p4("p4_base", 0, 1, 0, 0);

    // non-SC live uop/final flips all 50 bits
    for (b = 0; b < 50; b = b + 1) begin
      p4_u = p4_base ^ (50'b1 << b);
      p4_f = p4_base;
      tick_p4("p4_live_uop_flip", 1, 1, 0, 0);
    end
    p4_u = p4_base;
    for (b = 0; b < 50; b = b + 1) begin
      p4_f = p4_base ^ (50'b1 << b);
      tick_p4("p4_live_final_flip", 1, 1, 0, 0);
    end
    p4_f = p4_base;

    // ---------- SC row: atomic=1, type=01, legacy masked nonzero ----------
    p4_sc = mk4(1, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0,
                2'b01, 2'b10, 2'b10, 4'hA, 4'b0001, 12'h000, 13'h0010);
    p4_sc_u = p4_sc;
    p4_sc_u[9:6] = 4'b0000;
    p4_sc_u[10] = 1'b0;
    p4_sc_u[13:12] = 2'b00;
    p4_l = p4_sc; p4_u = p4_sc_u; p4_f = p4_sc;
    p4_pred_atomic = 1; p4_pred_type = 2'b01;
    tick_p4("p4_sc_base", 0, 1, 0, 3);

    // SC unmasked bit flips on uop -> must error, mask=3
    for (b = 0; b < 50; b = b + 1) begin
      if (!sc_mask[b]) begin
        p4_u = p4_sc_u ^ (50'b1 << b);
        p4_f = p4_sc;
        tick_p4("p4_sc_unmasked_uop_flip", 1, 1, 0, 3);
      end
    end
    // SC masked bit flips on uop -> no error, mask=3
    for (b = 0; b < 50; b = b + 1) begin
      if (sc_mask[b]) begin
        p4_u = p4_sc_u ^ (50'b1 << b);
        p4_f = p4_sc;
        tick_p4("p4_sc_masked_uop_flip", 0, 1, 0, 3);
      end
    end
    // SC masked bit flips on final -> switch guard error (cmp_en=1), mask=3
    p4_u = p4_sc_u;
    for (b = 0; b < 50; b = b + 1) begin
      if (sc_mask[b]) begin
        p4_f = p4_sc ^ (50'b1 << b);
        tick_p4("p4_sc_guard_final_flip", 1, 1, 0, 3);
      end
    end
    // guard independent of cmp_en: final flip with issue_vld=0 / flush=1
    p4_issue = 0; p4_flush = 0;
    for (b = 0; b < 50; b = b + 1) begin
      if (sc_mask[b]) begin
        p4_f = p4_sc ^ (50'b1 << b);
        tick_p4("p4_sc_guard_idle", 1, 0, 0, 0);
      end
    end
    p4_issue = 1; p4_flush = 1; p4_f = p4_sc ^ (50'b1 << 6);
    tick_p4("p4_sc_guard_flush", 1, 0, 0, 0);
    p4_flush = 0; p4_f = p4_sc;

    // SC predicate flips: dedicated legacy-domain predicate input wrong
    p4_pred_atomic = 0; p4_pred_type = 2'b01; // actual legacy still atomic=1,type=01
    p4_u = p4_sc_u;
    tick_p4("p4_sc_pred_atomic_flip", 3, 1, 0, 0);
    p4_pred_atomic = 1; p4_pred_type = 2'b00;
    tick_p4("p4_sc_pred_type00_flip", 3, 1, 0, 0);
    p4_pred_type = 2'b11;
    tick_p4("p4_sc_pred_type11_flip", 3, 1, 0, 0);
    p4_pred_atomic = 1; p4_pred_type = 2'b01;

    // SC masked X checks (X check not exempted by mask)
    p4_u = p4_sc_u; p4_u[9:6] = 4'bx;
    tick_p4("p4_sc_x_uop_masked", 1, 1, 0, 3);
    p4_u = p4_sc_u; p4_l = p4_sc; p4_l[10] = 1'bx;
    tick_p4("p4_sc_x_legacy_masked", 1, 1, 0, 3);
    p4_l = p4_sc; p4_f = p4_sc; p4_f[13:12] = 2'bx;
    tick_p4("p4_sc_x_final_masked", 1, 1, 0, 3);
    p4_f = p4_sc; p4_l = p4_sc;

    // ---------- near-miss rows: predicate must be false ----------
    // AMO store: atomic=1, type=00, masked legacy nonzero.
    p4_amo = mk4(1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0,
                 2'b00, 2'b10, 2'b10, 4'hA, 4'b0001, 12'h000, 13'h0010);
    p4_l = p4_amo; p4_u = p4_amo; p4_f = p4_amo;
    p4_pred_atomic = 1; p4_pred_type = 2'b00;
    tick_p4("p4_amo_nearmiss_base", 0, 1, 0, 0);
    for (b = 0; b < 50; b = b + 1) begin
      if (sc_mask[b]) begin
        p4_u = p4_amo ^ (50'b1 << b);
        tick_p4("p4_amo_nearmiss_masked_flip", 1, 1, 0, 0);
      end
    end
    p4_u = p4_amo;
    // predicate false-positive flip on AMO row -> masks 3 fields (caught by directed test)
    p4_pred_type = 2'b01;
    tick_p4("p4_amo_pred_falsepos", 0, 1, 0, 3);
    p4_pred_atomic = 1; p4_pred_type = 2'b00;

    // fence.i near miss: atomic=0, type=01, masked legacy nonzero.
    p4_fi = mk4(0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0,
                2'b01, 2'b00, 2'b10, 4'hA, 4'b0001, 12'h000, 13'h0010);
    p4_l = p4_fi; p4_u = p4_fi; p4_f = p4_fi;
    p4_pred_atomic = 0; p4_pred_type = 2'b01;
    tick_p4("p4_fence_i_nearmiss_base", 0, 1, 0, 0);
    for (b = 0; b < 50; b = b + 1) begin
      if (sc_mask[b]) begin
        p4_u = p4_fi ^ (50'b1 << b);
        tick_p4("p4_fence_i_nearmiss_mask_flip", 1, 1, 0, 0);
      end
    end
    p4_u = p4_fi;
    // sfence near miss: same atomic=0,type=01 predicate structure
    p4_l = p4_fi; p4_u = p4_fi; p4_f = p4_fi;
    p4_pred_atomic = 0; p4_pred_type = 2'b01;
    tick_p4("p4_sfence_nearmiss_base", 0, 1, 0, 0);
    p4_u = p4_fi ^ (50'b1 << 10); // icc bit flip
    tick_p4("p4_sfence_nearmiss_mask_flip", 1, 1, 0, 0);
    p4_pred_atomic = 0; p4_pred_type = 2'b01;

    // p4 type_viol / flush / idle / X type_viol
    p4_l = p4_base; p4_u = p4_base; p4_f = p4_base;
    p4_pred_atomic = 0; p4_pred_type = 2'b00;
    p4_issue = 1; p4_flush = 0; p4_tv = 1;
    tick_p4("p4_type_viol", 0, 1, 1, 0);
    p4_flush = 1;
    tick_p4("p4_flush_type_viol", 0, 0, 0, 0);
    p4_flush = 0; p4_issue = 0;
    tick_p4("p4_idle_type_viol", 0, 0, 0, 0);
    p4_issue = 1; p4_tv = 1'bx;
    tick_p4("p4_x_type_viol", 1, 1, 0, 0);
    p4_tv = 0;
    p4_u = p4_base ^ (50'b1 << 20); p4_flush = 1;
    tick_p4("p4_flush_gate_live", 0, 0, 0, 0);
    p4_flush = 0; p4_u = p4_base;

    $display("MUTATION SUMMARY total=%0d pass=%0d fail=%0d", n_total, n_pass, n_fail);
    if (n_fail == 0)
      $display("MUTATION RESULT PASS");
    else
      $display("MUTATION RESULT FAIL");
    $finish;
  end
endmodule
