// tb_p2c_payload_mutation.v -- Pass 2c payload / cp0 liveness mutation suite.
// Coupled adapter -> mapper -> legacy decoder -> detector chain:
//   * cp0 broadcast flips on FENCE / FENCE.I / SFENCE rows must error
//     (proves mapper replicates live cp0 combinational logic);
//   * payload offset/offset_plus flips must error (pipe3 load, pipe4 store);
//   * indexed shift payload flips must error (pipe3 lrb, pipe4 srb);
//   * compressed stack lsfifo payload flips must error (c.lwsp, c.swsp).
`include "uisa_defs.v"

module tb_p2c_payload_mutation;
  reg clk;
  always #5 clk = ~clk;
  reg cpurst_b, flush;
  reg issue3, issue4;

  reg [31:0] op;
  reg        slot_len;
  reg [3:0]  role;
  reg [1:0]  fs;
  reg        cskyee;
  reg [2:0]  cp0_map, cp0_leg;
  reg [83:0] p2_xor;

  wire [161:0] luop;
  wire [3:0] cf_kind; wire [5:0] exc_class; wire exc_vld;
  wire privileged, serial_before, serial_after; wire [4:0] inst_len;

  ct_idu_uop_rv64 u_adapter(
    .slot_opcode(op), .slot_length(slot_len),
    .slot_inst_type(10'b0), .slot_split(1'b0), .slot_role(role),
    .cp0_idu_fs(fs), .cp0_idu_frm(3'b0), .cp0_idu_vill(1'b0),
    .cp0_idu_cskyee(cskyee),
    .luop(luop), .cf_kind(cf_kind), .exc_class(exc_class),
    .exc_vld(exc_vld), .privileged(privileged),
    .serial_before(serial_before), .serial_after(serial_after),
    .inst_len(inst_len));

  wire [83:0] p2_base = {luop[`UISA_LUOP_ATTRIBUTES],
                         luop[`UISA_LUOP_PC_SRC],
                         luop[`UISA_LUOP_IMM_KIND],
                         luop[`UISA_LUOP_IMM],
                         luop[`UISA_LUOP_RESULT_MODE],
                         luop[`UISA_LUOP_OPERAND_SIZE],
                         luop[`UISA_LUOP_EXT_FUNC],
                         luop[`UISA_LUOP_FUNCTION_ID],
                         luop[`UISA_LUOP_OP_CLASS]};
  wire [83:0] p2_drv = p2_base ^ p2_xor;

  // ---- mappers ----
  wire        m3_atomic, m3_sign_extend, m3_inst_fls, m3_lsfifo;
  wire        m3_off_0_extend, m3_inst_ldr, m3_tv;
  wire [1:0]  m3_inst_type, m3_inst_size;
  wire [11:0] m3_offset;
  wire [12:0] m3_offset_plus;
  wire [3:0]  m3_shift;

  ct_idu_uop_p3map u_m3(
    .p2cx(p2_drv), .atomic(m3_atomic), .sign_extend(m3_sign_extend),
    .inst_type(m3_inst_type), .inst_size(m3_inst_size),
    .inst_fls(m3_inst_fls), .lsfifo(m3_lsfifo),
    .off_0_extend(m3_off_0_extend), .inst_ldr(m3_inst_ldr),
    .offset(m3_offset), .offset_plus(m3_offset_plus),
    .shift(m3_shift), .type_viol(m3_tv));

  wire        m4_atomic, m4_st, m4_icc, m4_inst_flush;
  wire        m4_inst_share, m4_mmu_req, m4_inst_fls, m4_inst_str;
  wire        m4_lsfifo, m4_off_0_extend, m4_sync_fence, m4_tv;
  wire [1:0]  m4_inst_type, m4_inst_size, m4_inst_mode;
  wire [3:0]  m4_fence_mode, m4_shift;
  wire [11:0] m4_offset;
  wire [12:0] m4_offset_plus;

  ct_idu_uop_p4map u_m4(
    .p2cx(p2_drv),
    .cp0_lsu_fencerw_broad_dis(cp0_map[0]),
    .cp0_lsu_fencei_broad_dis(cp0_map[1]),
    .cp0_lsu_tlb_broad_dis(cp0_map[2]),
    .atomic(m4_atomic), .st(m4_st), .inst_type(m4_inst_type),
    .inst_size(m4_inst_size), .fence_mode(m4_fence_mode),
    .icc(m4_icc), .inst_flush(m4_inst_flush), .inst_mode(m4_inst_mode),
    .inst_share(m4_inst_share), .mmu_req(m4_mmu_req),
    .inst_fls(m4_inst_fls), .inst_str(m4_inst_str),
    .lsfifo(m4_lsfifo), .off_0_extend(m4_off_0_extend),
    .offset(m4_offset), .offset_plus(m4_offset_plus),
    .shift(m4_shift), .sync_fence(m4_sync_fence), .type_viol(m4_tv));

  // ---- legacy decoders ----
  wire        l3_atomic, l3_sign_extend, l3_inst_fls, l3_lsfifo;
  wire        l3_off_0_extend, l3_inst_ldr;
  wire [1:0]  l3_inst_type, l3_inst_size;
  wire [11:0] l3_offset;
  wire [12:0] l3_offset_plus;
  wire [3:0]  l3_shift;

  ct_idu_rf_pipe3_decd u_l3(
    .pipe3_decd_opcode(op),
    .pipe3_decd_atomic(l3_atomic),
    .pipe3_decd_sign_extend(l3_sign_extend),
    .pipe3_decd_inst_type(l3_inst_type),
    .pipe3_decd_inst_size(l3_inst_size),
    .pipe3_decd_inst_fls(l3_inst_fls),
    .pipe3_decd_lsfifo(l3_lsfifo),
    .pipe3_decd_off_0_extend(l3_off_0_extend),
    .pipe3_decd_offset(l3_offset),
    .pipe3_decd_offset_plus(l3_offset_plus),
    .pipe3_decd_shift(l3_shift),
    .pipe3_decd_inst_ldr(l3_inst_ldr));

  wire        l4_atomic, l4_st, l4_icc, l4_inst_flush;
  wire        l4_inst_share, l4_mmu_req, l4_inst_fls, l4_inst_str;
  wire        l4_lsfifo, l4_off_0_extend, l4_sync_fence;
  wire [1:0]  l4_inst_type, l4_inst_size, l4_inst_mode;
  wire [3:0]  l4_fence_mode, l4_shift;
  wire [11:0] l4_offset;
  wire [12:0] l4_offset_plus;

  ct_idu_rf_pipe4_decd u_l4(
    .cp0_lsu_fencei_broad_dis(cp0_leg[1]),
    .cp0_lsu_fencerw_broad_dis(cp0_leg[0]),
    .cp0_lsu_tlb_broad_dis(cp0_leg[2]),
    .pipe4_decd_dst_preg(7'd0),
    .pipe4_decd_opcode(op),
    .pipe4_decd_atomic(l4_atomic),
    .pipe4_decd_fence_mode(l4_fence_mode),
    .pipe4_decd_icc(l4_icc),
    .pipe4_decd_inst_fls(l4_inst_fls),
    .pipe4_decd_inst_flush(l4_inst_flush),
    .pipe4_decd_inst_mode(l4_inst_mode),
    .pipe4_decd_inst_share(l4_inst_share),
    .pipe4_decd_inst_size(l4_inst_size),
    .pipe4_decd_inst_str(l4_inst_str),
    .pipe4_decd_inst_type(l4_inst_type),
    .pipe4_decd_lsfifo(l4_lsfifo),
    .pipe4_decd_mmu_req(l4_mmu_req),
    .pipe4_decd_off_0_extend(l4_off_0_extend),
    .pipe4_decd_offset(l4_offset),
    .pipe4_decd_offset_plus(l4_offset_plus),
    .pipe4_decd_shift(l4_shift),
    .pipe4_decd_st(l4_st),
    .pipe4_decd_sync_fence(l4_sync_fence));

  // ---- detectors: final bus held at legacy (parallel / guard-held view) ----
  wire [31:0] d3_cmp, d3_err, d3_tv, d3_mask;
  wire [31:0] d4_cmp, d4_err, d4_tv, d4_mask;

  ct_idu_uop_p3det u_d3(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue3),
    .legacy_atomic(l3_atomic), .uop_atomic(m3_atomic), .final_atomic(l3_atomic),
    .legacy_sign_extend(l3_sign_extend), .uop_sign_extend(m3_sign_extend), .final_sign_extend(l3_sign_extend),
    .legacy_inst_type(l3_inst_type), .uop_inst_type(m3_inst_type), .final_inst_type(l3_inst_type),
    .legacy_inst_size(l3_inst_size), .uop_inst_size(m3_inst_size), .final_inst_size(l3_inst_size),
    .legacy_inst_fls(l3_inst_fls), .uop_inst_fls(m3_inst_fls), .final_inst_fls(l3_inst_fls),
    .legacy_lsfifo(l3_lsfifo), .uop_lsfifo(m3_lsfifo), .final_lsfifo(l3_lsfifo),
    .legacy_off_0_extend(l3_off_0_extend), .uop_off_0_extend(m3_off_0_extend), .final_off_0_extend(l3_off_0_extend),
    .legacy_inst_ldr(l3_inst_ldr), .uop_inst_ldr(m3_inst_ldr), .final_inst_ldr(l3_inst_ldr),
    .legacy_offset(l3_offset), .uop_offset(m3_offset), .final_offset(l3_offset),
    .legacy_offset_plus(l3_offset_plus), .uop_offset_plus(m3_offset_plus), .final_offset_plus(l3_offset_plus),
    .legacy_shift(l3_shift), .uop_shift(m3_shift), .final_shift(l3_shift),
    .type_viol(m3_tv),
    .compare_count(d3_cmp), .error_count(d3_err),
    .type_viol_count(d3_tv), .masked_count(d3_mask));

  ct_idu_uop_p4det u_d4(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue4),
    .legacy_atomic(l4_atomic), .uop_atomic(m4_atomic), .final_atomic(l4_atomic),
    .legacy_st(l4_st), .uop_st(m4_st), .final_st(l4_st),
    .legacy_inst_type(l4_inst_type), .uop_inst_type(m4_inst_type), .final_inst_type(l4_inst_type),
    .legacy_inst_size(l4_inst_size), .uop_inst_size(m4_inst_size), .final_inst_size(l4_inst_size),
    .legacy_fence_mode(l4_fence_mode), .uop_fence_mode(m4_fence_mode), .final_fence_mode(l4_fence_mode),
    .legacy_icc(l4_icc), .uop_icc(m4_icc), .final_icc(l4_icc),
    .legacy_inst_flush(l4_inst_flush), .uop_inst_flush(m4_inst_flush), .final_inst_flush(l4_inst_flush),
    .legacy_inst_mode(l4_inst_mode), .uop_inst_mode(m4_inst_mode), .final_inst_mode(l4_inst_mode),
    .legacy_inst_share(l4_inst_share), .uop_inst_share(m4_inst_share), .final_inst_share(l4_inst_share),
    .legacy_mmu_req(l4_mmu_req), .uop_mmu_req(m4_mmu_req), .final_mmu_req(l4_mmu_req),
    .legacy_inst_fls(l4_inst_fls), .uop_inst_fls(m4_inst_fls), .final_inst_fls(l4_inst_fls),
    .legacy_inst_str(l4_inst_str), .uop_inst_str(m4_inst_str), .final_inst_str(l4_inst_str),
    .legacy_lsfifo(l4_lsfifo), .uop_lsfifo(m4_lsfifo), .final_lsfifo(l4_lsfifo),
    .legacy_off_0_extend(l4_off_0_extend), .uop_off_0_extend(m4_off_0_extend), .final_off_0_extend(l4_off_0_extend),
    .legacy_offset(l4_offset), .uop_offset(m4_offset), .final_offset(l4_offset),
    .legacy_offset_plus(l4_offset_plus), .uop_offset_plus(m4_offset_plus), .final_offset_plus(l4_offset_plus),
    .legacy_shift(l4_shift), .uop_shift(m4_shift), .final_shift(l4_shift),
    .legacy_sync_fence(l4_sync_fence), .uop_sync_fence(m4_sync_fence), .final_sync_fence(l4_sync_fence),
    .type_viol(m4_tv),
    .legacy_atomic_pred(l4_atomic),
    .legacy_inst_type_pred(l4_inst_type),
    .compare_count(d4_cmp), .error_count(d4_err),
    .type_viol_count(d4_tv), .masked_count(d4_mask));

  integer n_total, n_pass, n_fail;

  task do_p3p;
    input [8*32-1:0] label;
    input [31:0] op_i;
    input        len_i;
    input [3:0]  role_i;
    input [83:0] xor_i;
    input [31:0] exp_de;
    reg [31:0] e0, de;
    begin
      op = op_i; slot_len = len_i; role = role_i;
      p2_xor = xor_i; issue3 = 1'b1; issue4 = 1'b0; flush = 1'b0;
      @(negedge clk); #1;
      e0 = d3_err;
      @(posedge clk); #1;
      de = d3_err - e0;
      n_total = n_total + 1;
      if (de != exp_de) begin
        n_fail = n_fail + 1;
        $display("MUTATION CASE label=%0s pipe=3 exp_err=%0d got_err=%0d FAIL",
                 label, exp_de, de);
      end else begin
        n_pass = n_pass + 1;
      end
    end
  endtask

  task do_p4p;
    input [8*32-1:0] label;
    input [31:0] op_i;
    input        len_i;
    input [3:0]  role_i;
    input [2:0]  cp0m_i;
    input [2:0]  cp0l_i;
    input [83:0] xor_i;
    input [31:0] exp_de;
    reg [31:0] e0, de;
    begin
      op = op_i; slot_len = len_i; role = role_i;
      cp0_map = cp0m_i; cp0_leg = cp0l_i; p2_xor = xor_i;
      issue3 = 1'b0; issue4 = 1'b1; flush = 1'b0;
      @(negedge clk); #1;
      e0 = d4_err;
      @(posedge clk); #1;
      de = d4_err - e0;
      n_total = n_total + 1;
      if (de != exp_de) begin
        n_fail = n_fail + 1;
        $display("MUTATION CASE label=%0s pipe=4 exp_err=%0d got_err=%0d FAIL",
                 label, exp_de, de);
      end else begin
        n_pass = n_pass + 1;
      end
    end
  endtask

  reg [31:0] op_sw, op_lw, op_lrb, op_srb, op_clwsp, op_cswsp;
  reg [31:0] op_fence, op_fencei, op_sfence;
  reg [83:0] x_imm0, x_ext0, x_compsp;

  initial begin
    clk = 1'b0; cpurst_b = 1'b0; flush = 1'b0;
    issue3 = 0; issue4 = 0;
    op = 0; slot_len = 1; role = 0; fs = 2'd3; cskyee = 1'b1;
    cp0_map = 0; cp0_leg = 0; p2_xor = 0;
    n_total = 0; n_pass = 0; n_fail = 0;
    repeat (3) @(posedge clk);
    @(negedge clk); cpurst_b = 1'b1;
    @(posedge clk); #1;

    // opcode encodings
    op_lw   = (32'h123 << 20) | (3'd2 << 12) | 32'h03;
    op_sw   = (((32'h123 >> 5) & 32'h7F) << 25) | ((32'h123 & 32'h1F) << 7) |
              (3'd2 << 12) | 32'h23;
    op_lrb  = (32'd1 << 25) | (3'd4 << 12) | 32'h0B;  // shift=1
    op_srb  = (32'd1 << 25) | (3'd5 << 12) | 32'h0B;
    op_clwsp = (3'b010 << 13) | (5'd2 << 7) | 2'b10;   // c.lwsp rd=2
    op_cswsp = (3'b110 << 13) | (5'd1 << 2) | 2'b10;   // c.swsp rs2=1
    op_fence  = 32'h0FF0000F;
    op_fencei = 32'h0000100F;
    op_sfence = (32'b0001001 << 25) | 32'h73;

    x_imm0   = 84'b1 << (`UISA_P2B_IMM_LO + 0);
    x_ext0   = 84'b1 << (`UISA_P2B_EXT_FUNC_LO + 0);
    x_compsp = 84'b1 << (`UISA_P2B_ATTRIBUTES_LO + `UISA_ATTR_BIT_COMP_SP);

    // ---- pipe3 payload liveness ----
    do_p3p("p3_lw_base", op_lw, 1, 0, 84'd0, 0);
    do_p3p("p3_lw_imm_bit0", op_lw, 1, 0, x_imm0, 2); // offset + offset_plus
    do_p3p("p3_lrb_base", op_lrb, 1, 0, 84'd0, 0);
    do_p3p("p3_lrb_shift_exp_flip", op_lrb, 1, 0, x_ext0, 1);
    do_p3p("p3_clwsp_base", op_clwsp, 0, 0, 84'd0, 0);
    do_p3p("p3_clwsp_compsp_flip", op_clwsp, 0, 0, x_compsp, 1);

    // ---- pipe4 cp0 liveness on fence rows ----
    do_p4p("p4_fence_cp0_base", op_fence, 1, 8'd0, 3'b000, 3'b000, 84'd0, 0);
    do_p4p("p4_fence_cp0_ferw_flip", op_fence, 1, 8'd0, 3'b001, 3'b000, 84'd0, 1);
    do_p4p("p4_fence_cp0_both_dis", op_fence, 1, 8'd0, 3'b001, 3'b001, 84'd0, 0);
    do_p4p("p4_fencei_cp0_base", op_fencei, 1, 8'd0, 3'b000, 3'b000, 84'd0, 0);
    do_p4p("p4_fencei_cp0_fi_flip", op_fencei, 1, 8'd0, 3'b010, 3'b000, 84'd0, 1);
    do_p4p("p4_fencei_cp0_both_dis", op_fencei, 1, 8'd0, 3'b010, 3'b010, 84'd0, 0);
    do_p4p("p4_sfence_cp0_base", op_sfence, 1, 8'd0, 3'b000, 3'b000, 84'd0, 0);
    do_p4p("p4_sfence_cp0_tlb_flip", op_sfence, 1, 8'd0, 3'b100, 3'b000, 84'd0, 1);
    do_p4p("p4_sfence_cp0_both_dis", op_sfence, 1, 8'd0, 3'b100, 3'b100, 84'd0, 0);
    do_p4p("p4_fence_cp0_wrongbit_noerr", op_fence, 1, 8'd0, 3'b100, 3'b000, 84'd0, 0);

    // ---- pipe4 payload liveness ----
    do_p4p("p4_sw_base", op_sw, 1, 8'd0, 3'b000, 3'b000, 84'd0, 0);
    do_p4p("p4_sw_imm_bit0", op_sw, 1, 8'd0, 3'b000, 3'b000, x_imm0, 2);
    do_p4p("p4_srb_base", op_srb, 1, 8'd0, 3'b000, 3'b000, 84'd0, 0);
    do_p4p("p4_srb_shift_exp_flip", op_srb, 1, 8'd0, 3'b000, 3'b000, x_ext0, 1);
    do_p4p("p4_cswsp_base", op_cswsp, 0, 8'd0, 3'b000, 3'b000, 84'd0, 0);
    do_p4p("p4_cswsp_compsp_flip", op_cswsp, 0, 8'd0, 3'b000, 3'b000, x_compsp, 1);

    issue3 = 0; issue4 = 0;
    $display("MUTATION SUMMARY total=%0d pass=%0d fail=%0d", n_total, n_pass, n_fail);
    if (n_fail == 0)
      $display("MUTATION RESULT PASS");
    else
      $display("MUTATION RESULT FAIL");
    $finish;
  end
endmodule
