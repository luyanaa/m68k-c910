// tb_p2d_det_mutation.v -- Pass 2d detector mutation matrix (INTEGRATION5 §6.2).
// Direct detector-bus fault injection for p6det/p7det (both driven identically):
//   * every one of the 53 field bits (8 fields; includes eu_sel[11:5] high bits,
//     vm_bit, imm0, vimm) flipped on uop and on final -> error;
//   * X injection on every bit of uop/final; whole-legacy X; type_viol X;
//   * type_viol counting semantics; flush masking (no compare, no reset);
//   * idle (issue_vld=0) masking; cpurst_b counter reset.
`include "uisa_defs.v"

module tb_p2d_det_mutation;
  reg clk;
  always #5 clk = ~clk;
  reg cpurst_b;

  reg [52:0] l_pack, u_pack, f_pack;
  reg        issue, flush, tv;

  // Pack layout (LSB first): eu_sel[11:0] func[31:12] imm0[34:32]
  // inst_type[40:35] oper_size[43:41] ready_stage[46:44] vimm[51:47] vm[52]
  wire [31:0] d6_cmp, d6_err, d6_tv;
  wire [31:0] d7_cmp, d7_err, d7_tv;

  ct_idu_uop_p6det u_d6(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue),
    .legacy_eu_sel(l_pack[11:0]), .uop_eu_sel(u_pack[11:0]), .final_eu_sel(f_pack[11:0]),
    .legacy_func(l_pack[31:12]), .uop_func(u_pack[31:12]), .final_func(f_pack[31:12]),
    .legacy_imm0(l_pack[34:32]), .uop_imm0(u_pack[34:32]), .final_imm0(f_pack[34:32]),
    .legacy_inst_type(l_pack[40:35]), .uop_inst_type(u_pack[40:35]), .final_inst_type(f_pack[40:35]),
    .legacy_oper_size(l_pack[43:41]), .uop_oper_size(u_pack[43:41]), .final_oper_size(f_pack[43:41]),
    .legacy_ready_stage(l_pack[46:44]), .uop_ready_stage(u_pack[46:44]), .final_ready_stage(f_pack[46:44]),
    .legacy_vimm(l_pack[51:47]), .uop_vimm(u_pack[51:47]), .final_vimm(f_pack[51:47]),
    .legacy_vm_bit(l_pack[52]), .uop_vm_bit(u_pack[52]), .final_vm_bit(f_pack[52]),
    .type_viol(tv),
    .compare_count(d6_cmp), .error_count(d6_err), .type_viol_count(d6_tv));

  ct_idu_uop_p7det u_d7(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue),
    .legacy_eu_sel(l_pack[11:0]), .uop_eu_sel(u_pack[11:0]), .final_eu_sel(f_pack[11:0]),
    .legacy_func(l_pack[31:12]), .uop_func(u_pack[31:12]), .final_func(f_pack[31:12]),
    .legacy_imm0(l_pack[34:32]), .uop_imm0(u_pack[34:32]), .final_imm0(f_pack[34:32]),
    .legacy_inst_type(l_pack[40:35]), .uop_inst_type(u_pack[40:35]), .final_inst_type(f_pack[40:35]),
    .legacy_oper_size(l_pack[43:41]), .uop_oper_size(u_pack[43:41]), .final_oper_size(f_pack[43:41]),
    .legacy_ready_stage(l_pack[46:44]), .uop_ready_stage(u_pack[46:44]), .final_ready_stage(f_pack[46:44]),
    .legacy_vimm(l_pack[51:47]), .uop_vimm(u_pack[51:47]), .final_vimm(f_pack[51:47]),
    .legacy_vm_bit(l_pack[52]), .uop_vm_bit(u_pack[52]), .final_vm_bit(f_pack[52]),
    .type_viol(tv),
    .compare_count(d7_cmp), .error_count(d7_err), .type_viol_count(d7_tv));

  integer n_total, n_pass, n_fail, b;
  reg [52:0] base;

  task tick;
    input [8*40-1:0] label;
    input [31:0] exp_de, exp_dc, exp_dt;
    reg [31:0] e60, c60, t60, e70, c70, t70, de6, dc6, dt6, de7, dc7, dt7;
    begin
      @(negedge clk);
      #1;
      e60=d6_err; c60=d6_cmp; t60=d6_tv;
      e70=d7_err; c70=d7_cmp; t70=d7_tv;
      @(posedge clk);
      #1;
      de6=d6_err-e60; dc6=d6_cmp-c60; dt6=d6_tv-t60;
      de7=d7_err-e70; dc7=d7_cmp-c70; dt7=d7_tv-t70;
      if (de6 != exp_de || dc6 != exp_dc || dt6 != exp_dt) begin
        n_fail = n_fail + 1;
        $display("P2D_MUT CASE label=%0s pipe=6 exp(err=%0d cmp=%0d tv=%0d) got(err=%0d cmp=%0d tv=%0d) FAIL",
                 label, exp_de, exp_dc, exp_dt, de6, dc6, dt6);
      end else n_pass = n_pass + 1;
      if (de7 != exp_de || dc7 != exp_dc || dt7 != exp_dt) begin
        n_fail = n_fail + 1;
        $display("P2D_MUT CASE label=%0s pipe=7 exp(err=%0d cmp=%0d tv=%0d) got(err=%0d cmp=%0d tv=%0d) FAIL",
                 label, exp_de, exp_dc, exp_dt, de7, dc7, dt7);
      end else n_pass = n_pass + 1;
      n_total = n_total + 2;
    end
  endtask

  initial begin
    clk = 1'b0;
    cpurst_b = 1'b0;
    l_pack = 53'b0; u_pack = 53'b0; f_pack = 53'b0;
    issue = 1'b0; flush = 1'b0; tv = 1'b0;
    n_total=0; n_pass=0; n_fail=0;
    base = {1'b1, 5'h1A, 3'b101, 3'b010, 6'h24, 3'b101, 20'h54321, 12'h010};
    repeat (3) @(posedge clk);
    @(negedge clk);
    cpurst_b = 1'b1;
    @(posedge clk);

    // baseline clean compare
    l_pack=base; u_pack=base; f_pack=base; issue=1; flush=0; tv=0;
    tick("clean_compare", 0, 1, 0);

    // every bit flipped on uop
    for (b = 0; b < 53; b = b + 1) begin
      l_pack=base; f_pack=base; u_pack = base ^ (53'b1 << b);
      issue=1; flush=0; tv=0;
      tick("uop_bit_flip", 1, 1, 0);
    end
    // every bit flipped on final
    for (b = 0; b < 53; b = b + 1) begin
      l_pack=base; u_pack=base; f_pack = base ^ (53'b1 << b);
      issue=1; flush=0; tv=0;
      tick("final_bit_flip", 1, 1, 0);
    end
    // X injection per bit on uop
    for (b = 0; b < 53; b = b + 1) begin
      l_pack=base; f_pack=base; u_pack = base; u_pack[b] = 1'bx;
      issue=1; flush=0; tv=0;
      tick("uop_bit_x", 1, 1, 0);
    end
    // X injection per bit on final
    for (b = 0; b < 53; b = b + 1) begin
      l_pack=base; u_pack=base; f_pack = base; f_pack[b] = 1'bx;
      issue=1; flush=0; tv=0;
      tick("final_bit_x", 1, 1, 0);
    end
    // whole legacy X -> all 8 field errors
    l_pack={53{1'bx}}; u_pack=base; f_pack=base; issue=1; flush=0; tv=0;
    tick("legacy_all_x", 8, 1, 0);
    // legacy single-bit X (representative on vm_bit=52)
    l_pack=base; l_pack[52]=1'bx; u_pack=base; f_pack=base;
    tick("legacy_vm_x", 1, 1, 0);
    // type_viol X -> err_tv item
    l_pack=base; u_pack=base; f_pack=base; tv=1'bx; issue=1; flush=0;
    tick("tv_x", 1, 1, 0);
    // type_viol=1 clean data -> type_viol_count, no field error
    l_pack=base; u_pack=base; f_pack=base; tv=1; issue=1; flush=0;
    tick("tv_count", 0, 1, 1);
    // flush masks compare and type_viol count (counters not reset)
    l_pack=base; u_pack=base ^ 53'b1; f_pack=base; tv=1; issue=1; flush=1;
    tick("flush_mask", 0, 0, 0);
    // idle masks compare
    l_pack=base; u_pack=base ^ 53'b1; f_pack=base; tv=1; issue=0; flush=0;
    tick("idle_mask", 0, 0, 0);
    // near-miss: legacy differs from equal uop/final -> error
    l_pack=base ^ (53'b1 << 52); u_pack=base; f_pack=base; tv=0; issue=1; flush=0;
    tick("legacy_vm_flip", 1, 1, 0);

    // reset clears counters
    @(negedge clk);
    cpurst_b = 1'b0;
    @(posedge clk);
    #1;
    if (d6_cmp !== 32'b0 || d6_err !== 32'b0 || d6_tv !== 32'b0 ||
        d7_cmp !== 32'b0 || d7_err !== 32'b0 || d7_tv !== 32'b0) begin
      n_fail = n_fail + 1;
      $display("P2D_MUT CASE label=reset FAIL d6=(%0d,%0d,%0d) d7=(%0d,%0d,%0d)",
               d6_cmp, d6_err, d6_tv, d7_cmp, d7_err, d7_tv);
    end else begin
      n_pass = n_pass + 2;
      n_total = n_total + 2;
    end

    $display("P2D_DET_MUTATION SUMMARY total=%0d pass=%0d fail=%0d",
             n_total, n_pass, n_fail);
    $display("MUTATION RESULT %s", (n_fail == 0) ? "PASS" : "FAIL");
    $finish;
  end
endmodule
