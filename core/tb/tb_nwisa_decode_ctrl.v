// tb_nwisa_decode_ctrl.v -- directed control-path tests for D3 decode core.
// Covers fetch-exception placeholder/priority (§2.5/§4.5), flush same-cycle
// valid gating and state clear (§2.3/§4.5/C8), and dbr backpressure stability
// with the elastic input stage.  Prints:
//   NWDEC_D3_CTRL FINAL tests=<n> errors=<n>

module tb_nwisa_decode_ctrl;
parameter PC_W = 40;
reg clk, cpurst_b, bf_valid, flush, dbr_ready;
wire bf_ready, dbr_valid, dbr_illegal, dbr_fetch_exc_vld;
reg [511:0] bf_data;
reg [6:0] bf_len_bytes;
reg [PC_W-1:0] bf_pc;
reg bf_fetch_exc_vld;
reg [4:0] bf_fetch_exc_vec;
wire [PC_W-1:0] dbr_bundle_pc;
wire [6:0] dbr_len_bytes;
wire [5:0] dbr_fmt;
wire [4:0] dbr_dlc_rule;
wire [5:0] dbr_fetch_exc_class;
wire [3:0] dbr_real_op_count;
wire [13*269-1:0] dbr_cor;

ct_nwisa_decode_core #(.PC_W(PC_W)) u_dut (
  .clk(clk), .cpurst_b(cpurst_b),
  .bf_valid(bf_valid), .bf_ready(bf_ready), .bf_data(bf_data),
  .bf_len_bytes(bf_len_bytes), .bf_pc(bf_pc),
  .bf_fetch_exc_vld(bf_fetch_exc_vld), .bf_fetch_exc_vec(bf_fetch_exc_vec),
  .flush(flush), .dbr_valid(dbr_valid), .dbr_ready(dbr_ready),
  .dbr_bundle_pc(dbr_bundle_pc), .dbr_len_bytes(dbr_len_bytes),
  .dbr_fmt(dbr_fmt), .dbr_illegal(dbr_illegal), .dbr_dlc_rule(dbr_dlc_rule),
  .dbr_fetch_exc_vld(dbr_fetch_exc_vld),
  .dbr_fetch_exc_class(dbr_fetch_exc_class),
  .dbr_real_op_count(dbr_real_op_count), .dbr_cor(dbr_cor)
);

initial clk = 1'b0;
always #5 clk = ~clk;

integer errors;
integer tests;
reg [511:0] nop_data;
reg [511:0] saved_data;
reg [6:0] saved_len;
reg [3:0] saved_cnt;

task send_frame;
  input [511:0] d;
  input [6:0] l;
  input exc;
  input [4:0] vec;
  begin
    @(negedge clk);
    bf_valid = 1'b1;
    bf_data = d;
    bf_len_bytes = l;
    bf_pc = 40'h0000008000;
    bf_fetch_exc_vld = exc;
    bf_fetch_exc_vec = vec;
    @(posedge clk);
    while (!bf_ready) @(posedge clk);
    @(negedge clk);
    bf_valid = 1'b0;
  end
endtask

initial begin
  cpurst_b = 1'b0;
  bf_valid = 1'b0;
  bf_data = 512'd0;
  bf_len_bytes = 7'd0;
  bf_pc = 40'd0;
  bf_fetch_exc_vld = 1'b0;
  bf_fetch_exc_vec = 5'd0;
  flush = 1'b0;
  dbr_ready = 1'b1;
  errors = 0;
  tests = 0;
  // fmt0 nop bundle: header=0, slot word=0x70000000 (opcode 0x70 in bits[63:56])
  nop_data = 512'h70000000_00000000;

  repeat (4) @(posedge clk);
  @(negedge clk);
  cpurst_b = 1'b1;

  // Test 1: fetch-exception placeholder, header known (fmt0, len 8), vec=2.
  tests = tests + 1;
  send_frame(512'h00000000_00000000, 7'd8, 1'b1, 5'd2);
  @(posedge clk);
  while (!dbr_valid) @(posedge clk);
  if (!(dbr_illegal && dbr_dlc_rule == 5'd0 && dbr_len_bytes == 7'd8 &&
        dbr_fmt == 6'd0 && dbr_fetch_exc_vld &&
        dbr_fetch_exc_class == 6'd2 && dbr_real_op_count == 4'd0 &&
        dbr_cor == {13*269{1'b0}})) begin
    errors = errors + 1;
    $display("CTRL test1 fail illegal=%0d rule=%0d len=%0d fmt=%0d ev=%0d ec=%0d rc=%0d",
             dbr_illegal, dbr_dlc_rule, dbr_len_bytes, dbr_fmt,
             dbr_fetch_exc_vld, dbr_fetch_exc_class, dbr_real_op_count);
  end

  // Test 2: fetch-exception with unknown header (len=0), vec=3.
  tests = tests + 1;
  send_frame(512'd0, 7'd0, 1'b1, 5'd3);
  @(posedge clk);
  while (!dbr_valid) @(posedge clk);
  if (!(dbr_illegal && dbr_dlc_rule == 5'd0 && dbr_len_bytes == 7'd0 &&
        dbr_fetch_exc_vld && dbr_fetch_exc_class == 6'd3 &&
        dbr_real_op_count == 4'd0)) begin
    errors = errors + 1;
    $display("CTRL test2 fail");
  end

  // Test 3: fetch-exception priority over an unallocated fmt header word.
  tests = tests + 1;
  send_frame(512'h00000010, 7'd0, 1'b1, 5'd1);
  @(posedge clk);
  while (!dbr_valid) @(posedge clk);
  if (!(dbr_illegal && dbr_dlc_rule == 5'd0 && dbr_fetch_exc_vld &&
        dbr_fetch_exc_class == 6'd1)) begin
    errors = errors + 1;
    $display("CTRL test3 fail rule=%0d", dbr_dlc_rule);
  end

  // Test 4: dbr backpressure hold + elastic input stage stall.
  tests = tests + 1;
  dbr_ready = 1'b0;
  send_frame(nop_data, 7'd8, 1'b0, 5'd0);
  // wait for output valid (held because dbr_ready=0)
  @(posedge clk);
  while (!dbr_valid) @(posedge clk);
  saved_data = dbr_cor;
  saved_len = dbr_len_bytes;
  saved_cnt = dbr_real_op_count;
  // present frames 2 and 3; out=m1=s0 fill the 3-stage pipeline while
  // dbr_ready=0, after which bf_ready must drop and outputs stay stable.
  @(negedge clk);
  bf_valid = 1'b1;
  bf_data = nop_data;
  bf_len_bytes = 7'd8;
  bf_pc = 40'h0000008008;
  bf_fetch_exc_vld = 1'b0;
  bf_fetch_exc_vec = 5'd0;
  @(posedge clk);
  while (!bf_ready) @(posedge clk);
  @(negedge clk);
  bf_valid = 1'b0;
  @(posedge clk); // frame 2 advances s0 -> m1
  @(negedge clk);
  bf_valid = 1'b1;
  bf_data = nop_data;
  bf_len_bytes = 7'd8;
  bf_pc = 40'h0000008010;
  @(posedge clk);
  while (!bf_ready) @(posedge clk);
  @(negedge clk);
  bf_valid = 1'b0;
  // full pipeline (out=8000, m1=8008, s0=8010), stalled -> bf_ready=0
  repeat (2) begin
    @(posedge clk);
    if (bf_ready) begin
      errors = errors + 1;
      $display("CTRL test4 bf_ready not stalled");
    end
    if (!dbr_valid || dbr_cor != saved_data ||
        dbr_len_bytes != saved_len || dbr_real_op_count != saved_cnt) begin
      errors = errors + 1;
      $display("CTRL test4 output not stable under stall");
    end
  end
  // release ready; first output consumed, second arrives next cycle
  @(negedge clk);
  dbr_ready = 1'b1;
  @(posedge clk); // capture first handshake edge (dbr_valid already 1)
  if (!dbr_valid || dbr_bundle_pc != 40'h0000008000) begin
    errors = errors + 1;
    $display("CTRL test4 first output mismatch pc=%0h", dbr_bundle_pc);
  end
  // wait for second output, then third
  @(posedge clk);
  while (!dbr_valid) @(posedge clk);
  if (dbr_bundle_pc != 40'h0000008008) begin
    errors = errors + 1;
    $display("CTRL test4 second output mismatch pc=%0h", dbr_bundle_pc);
  end
  @(posedge clk);
  while (!dbr_valid) @(posedge clk);
  if (dbr_bundle_pc != 40'h0000008010) begin
    errors = errors + 1;
    $display("CTRL test4 third output mismatch pc=%0h", dbr_bundle_pc);
  end

  // Test 5: flush same-cycle valid gate and atomic state clear.
  tests = tests + 1;
  dbr_ready = 1'b0;
  send_frame(nop_data, 7'd8, 1'b0, 5'd0);
  @(posedge clk);
  while (!dbr_valid) @(posedge clk);
  @(negedge clk);
  flush = 1'b1;
  #1;
  if (dbr_valid) begin
    errors = errors + 1;
    $display("CTRL test5 dbr_valid not gated by flush same cycle");
  end
  @(posedge clk);
  @(negedge clk);
  flush = 1'b0;
  dbr_ready = 1'b1;
  @(posedge clk);
  if (dbr_valid) begin
    errors = errors + 1;
    $display("CTRL test5 stale dbr_valid after flush");
  end

  $display("NWDEC_D3_CTRL FINAL tests=%0d errors=%0d", tests, errors);
  $finish;
end
endmodule
