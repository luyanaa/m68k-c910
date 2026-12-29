// tb_p2mutation.v -- S3 unit-level mutation evidence for the pipe2 detector.
// Instantiates legacy ct_idu_rf_pipe2_decd, canonical mapper ct_idu_uop_p2map
// and detector ct_idu_uop_p2det.  Baseline cases (golden-derived payload,
// unmodified) must report error_count delta 0.  Each injected payload fault
// (cond flip, direct/indirect confusion, offset high/sign bit, JALR bit0,
// corrupt op_class, function_id corruption) must raise error_count (and
// type_violation_count for op_class faults) by exactly one on the next
// issue-valid clock.
`include "uisa_defs.v"

module tb_p2mutation;

  reg         clk;
  reg         cpurst_b;
  reg         flush;
  reg         issue_vld;
  reg  [31:0] opcode;
  reg  [56:0] p2x;

  wire [7:0]  legacy_func;
  wire [20:0] legacy_offset;
  wire [63:0] legacy_src1_imm;
  wire [7:0]  uop_func;
  wire [20:0] uop_offset;
  wire        uop_type_viol;
  wire [7:0]  final_func;
  wire [20:0] final_offset;
  wire [31:0] error_count;
  wire [31:0] compare_count;

  ct_idu_rf_pipe2_decd u_legacy_decd (
    .pipe2_decd_func     (legacy_func),
    .pipe2_decd_offset   (legacy_offset),
    .pipe2_decd_opcode   (opcode),
    .pipe2_decd_src1_imm (legacy_src1_imm)
  );

  ct_idu_uop_p2map u_p2map (
    .p2x       (p2x),
    .func      (uop_func),
    .offset    (uop_offset),
    .type_viol (uop_type_viol)
  );

  // Switch-mode mux wiring: final = uop (this also makes the final-vs-legacy
  // term fire on every payload fault, exercising that detector input too).
  assign final_func   = uop_func;
  assign final_offset = uop_offset;

  ct_idu_uop_p2det u_det (
    .clk           (clk),
    .cpurst_b      (cpurst_b),
    .flush         (flush),
    .issue_vld     (issue_vld),
    .legacy_func   (legacy_func),
    .legacy_offset (legacy_offset),
    .uop_func      (uop_func),
    .uop_offset    (uop_offset),
    .uop_type_viol (uop_type_viol),
    .final_func    (final_func),
    .final_offset  (final_offset),
    .legacy_opcode (opcode),
    .error_count   (error_count),
    .compare_count (compare_count)
  );

  always #5 clk = ~clk;

  integer n_total;
  integer n_pass;
  integer n_fail;
  integer n_baseline;
  integer n_fault;

  task run_case;
    input [31:0]      op_in;
    input [56:0]      px_in;
    input             exp_err;
    input             exp_type;
    input [8*48-1:0]  label;
    reg   [31:0]      e0;
    reg   [31:0]      c0;
    reg   [31:0]      t0;
    integer           derr;
    integer           dtype;
    integer           dcmp;
    begin
      @(negedge clk);
      opcode    = op_in;
      p2x       = px_in;
      issue_vld = 1'b1;
      flush     = 1'b0;
      #1;
      e0 = error_count;
      c0 = compare_count;
      t0 = u_det.cnt_type;
      @(posedge clk);
      #1;
      derr = error_count - e0;
      dcmp = compare_count - c0;
      dtype = u_det.cnt_type - t0;
      n_total = n_total + 1;
      if (exp_err) n_fault = n_fault + 1;
      else         n_baseline = n_baseline + 1;
      if ((dcmp == 1) &&
          (exp_err ? (derr == 1) : (derr == 0)) &&
          (exp_type ? (dtype == 1) : (dtype == 0))) begin
        n_pass = n_pass + 1;
        $display("MUTATION CASE label=%0s exp_err=%0d got_err=%0d exp_type=%0d got_type=%0d cmp_inc=%0d PASS",
                 label, exp_err, derr, exp_type, dtype, dcmp);
      end else begin
        n_fail = n_fail + 1;
        $display("MUTATION CASE label=%0s exp_err=%0d got_err=%0d exp_type=%0d got_type=%0d cmp_inc=%0d FAIL",
                 label, exp_err, derr, exp_type, dtype, dcmp);
      end
    end
  endtask

  initial begin
    clk = 1'b0;
    cpurst_b = 1'b0;
    flush = 1'b0;
    issue_vld = 1'b0;
    opcode = 32'b0;
    p2x = 57'b0;
    n_total = 0;
    n_pass = 0;
    n_fail = 0;
    n_baseline = 0;
    n_fault = 0;

    repeat (3) @(posedge clk);
    @(negedge clk);
    cpurst_b = 1'b1;
    @(posedge clk);
    #1;

    // Flush gate check: issue_vld=1 with flush=1 must mask compare/error/type.
    begin : flush_gate_check
      reg [31:0] c0;
      reg [31:0] e0;
      reg [31:0] t0;
      @(negedge clk);
      opcode    = 32'h54218563; // beq encoding (legacy func=0x20)
      p2x       = 57'b0;        // corrupt payload (op_class INT_ALU)
      issue_vld = 1'b1;
      flush     = 1'b1;
      #1;
      c0 = compare_count;
      e0 = error_count;
      t0 = u_det.cnt_type;
      @(posedge clk);
      #1;
      if ((compare_count == c0) && (error_count == e0) &&
          (u_det.cnt_type == t0))
        $display("MUTATION FLUSH_GATE PASS compare_delta=0 error_delta=0 type_delta=0");
      else begin
        n_fail = n_fail + 1;
        $display("MUTATION FLUSH_GATE FAIL compare_delta=%0d error_delta=%0d type_delta=%0d",
                 compare_count - c0, error_count - e0, u_det.cnt_type - t0);
      end
      flush     = 1'b0;
      issue_vld = 1'b0;
    end

`include "tb_p2mutation_cases.vh"

    issue_vld = 1'b0;
    #1;
    if (u_det.form_cov !== 32'h0000_3fff) begin
      n_fail = n_fail + 1;
      $display("MUTATION FORM_COV FAIL got=%h expected=00003fff", u_det.form_cov);
    end else begin
      $display("MUTATION FORM_COV PASS form_cov=%h (all 14 form bits hit)",
               u_det.form_cov);
    end
    $display("MUTATION SUMMARY total=%0d baseline=%0d faults=%0d pass=%0d fail=%0d",
             n_total, n_baseline, n_fault, n_pass, n_fail);
    if (n_fail == 0)
      $display("MUTATION RESULT PASS");
    else
      $display("MUTATION RESULT FAIL");
    $finish;
  end

endmodule
