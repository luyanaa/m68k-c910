// ============================================================================
// tb_nwisa_uop_map.v -- D4 mapper differential testbench (D3 DBR -> mapper)
// ============================================================================
// Additive D4 harness (does not modify D1/D2/D3 files).  Drives BFI frames
// into the frozen D3 decode core, feeds the resulting DBR into the D4
// mapper (ct_nwisa_uop_map), and prints one compact line per accepted frame.
//
// Stimulus line: <idx> <pc_hex> <len_bytes> <bf_data_hex_le>
// Output line:   "R <idx> <macro_t_hex> <n_pieces> <n_scratch> <uop0_hex>..."
// Structural invariants checked per frame:
//   * n_pieces in 1..52 (contract 7.15 ceiling N_max=52 <= 64);
//   * group_seq dense 0..N-1; exactly one first (slot 0) and one last (N-1);
//   * macro_ref/cost fields consistent where mapper-local;
//   * illegal/fetch-exc DBR -> exactly 1 ILLEGAL placeholder uop.

module tb_nwisa_uop_map;

parameter PC_W = 40;

reg clk;
reg cpurst_b;
reg bf_valid;
wire bf_ready;
reg [511:0] bf_data;
reg [6:0] bf_len_bytes;
reg [PC_W-1:0] bf_pc;
reg bf_fetch_exc_vld;
reg [4:0] bf_fetch_exc_vec;
reg flush;
wire dbr_valid;
reg dbr_ready;
wire [PC_W-1:0] dbr_bundle_pc;
wire [6:0] dbr_len_bytes;
wire [5:0] dbr_fmt;
wire dbr_illegal;
wire [4:0] dbr_dlc_rule;
wire dbr_fetch_exc_vld;
wire [5:0] dbr_fetch_exc_class;
wire [3:0] dbr_real_op_count;
wire [13*269-1:0] dbr_cor;

wire [48:0] map_macro_t;
wire [64*202-1:0] map_uops_flat;
wire [6:0] map_n_pieces;
wire [5:0] map_n_scratch;
wire map_n_gt64;

ct_nwisa_decode_core #(.PC_W(PC_W)) u_dut (
  .clk(clk),
  .cpurst_b(cpurst_b),
  .bf_valid(bf_valid),
  .bf_ready(bf_ready),
  .bf_data(bf_data),
  .bf_len_bytes(bf_len_bytes),
  .bf_pc(bf_pc),
  .bf_fetch_exc_vld(bf_fetch_exc_vld),
  .bf_fetch_exc_vec(bf_fetch_exc_vec),
  .flush(flush),
  .dbr_valid(dbr_valid),
  .dbr_ready(dbr_ready),
  .dbr_bundle_pc(dbr_bundle_pc),
  .dbr_len_bytes(dbr_len_bytes),
  .dbr_fmt(dbr_fmt),
  .dbr_illegal(dbr_illegal),
  .dbr_dlc_rule(dbr_dlc_rule),
  .dbr_fetch_exc_vld(dbr_fetch_exc_vld),
  .dbr_fetch_exc_class(dbr_fetch_exc_class),
  .dbr_real_op_count(dbr_real_op_count),
  .dbr_cor(dbr_cor)
);

ct_nwisa_uop_map u_map (
  .len_bytes(dbr_len_bytes),
  .illegal(dbr_illegal),
  .fetch_exc_vld(dbr_fetch_exc_vld),
  .fetch_exc_class(dbr_fetch_exc_class),
  .real_op_count(dbr_real_op_count),
  .dbr_cor(dbr_cor),
  .isa_meta_ref(8'd1),
  .macro_ref(4'd0),
  .macro_t(map_macro_t),
  .uops_flat(map_uops_flat),
  .n_pieces(map_n_pieces),
  .n_scratch(map_n_scratch),
  .n_gt64(map_n_gt64)
);

initial clk = 1'b0;
always #5 clk = ~clk;

reg [8*1024-1:0] stim_path;
reg [8*1024-1:0] out_path;
integer fd_in;
integer fd_out;
integer rc;
integer idx_in;
reg [63:0] pc_in;
integer len_in;
reg [511:0] data_in;
integer cases;
integer inv_err;
integer inv_checks;
integer ci;
reg [201:0] uop_v;
reg [48:0] macro_v;

initial begin
  if (!$value$plusargs("IN=%s", stim_path)) begin
    $display("TB ERROR missing +IN=<stim>");
    $finish;
  end
  if (!$value$plusargs("OUT=%s", out_path)) begin
    $display("TB ERROR missing +OUT=<out>");
    $finish;
  end
  fd_in  = $fopen(stim_path, "r");
  fd_out = $fopen(out_path, "w");
  if (fd_in == 0 || fd_out == 0) begin
    $display("TB ERROR cannot open stimulus/output file");
    $finish;
  end

  cpurst_b = 1'b0;
  bf_valid = 1'b0;
  bf_data = 512'd0;
  bf_len_bytes = 7'd0;
  bf_pc = {PC_W{1'b0}};
  bf_fetch_exc_vld = 1'b0;
  bf_fetch_exc_vec = 5'd0;
  flush = 1'b0;
  dbr_ready = 1'b1;
  cases = 0;
  inv_err = 0;
  inv_checks = 0;

  repeat (4) @(posedge clk);
  @(negedge clk);
  cpurst_b = 1'b1;

  while (!$feof(fd_in)) begin
    rc = $fscanf(fd_in, "%d %h %d %h\n", idx_in, pc_in, len_in, data_in);
    if (rc == 4) begin
      @(negedge clk);
      bf_valid = 1'b1;
      bf_data = data_in;
      bf_len_bytes = len_in[6:0];
      bf_pc = pc_in[PC_W-1:0];
      bf_fetch_exc_vld = 1'b0;
      bf_fetch_exc_vec = 5'd0;
      flush = 1'b0;
      dbr_ready = 1'b1;

      @(posedge clk);
      while (!bf_ready) begin
        @(posedge clk);
      end
      @(negedge clk);
      bf_valid = 1'b0;

      @(posedge clk);
      while (!dbr_valid) begin
        @(posedge clk);
      end
      #1;
      macro_v = map_macro_t;
      $fwrite(fd_out, "R %0d %h %0d %0d",
              idx_in, macro_v, map_n_pieces, map_n_scratch);
      for (ci = 0; ci < 64; ci = ci + 1) begin
        if (ci < map_n_pieces) begin
          uop_v = map_uops_flat[ci*202 +: 202];
          $fwrite(fd_out, " %h", uop_v);
        end
      end
      $fwrite(fd_out, "\n");

      // ---- mapping structural invariants ----
      inv_checks = inv_checks + 3;
      if (map_n_gt64) inv_err = inv_err + 1;
      if (map_n_pieces == 0) inv_err = inv_err + 1;
      if (map_n_pieces > 52) inv_err = inv_err + 1;
      for (ci = 0; ci < map_n_pieces; ci = ci + 1) begin
        inv_checks = inv_checks + 4;
        uop_v = map_uops_flat[ci*202 +: 202];
        if (uop_v[179:174] != ci[5:0]) inv_err = inv_err + 1;
        if (uop_v[180] != ((ci == 0) ? 1'b1 : 1'b0)) inv_err = inv_err + 1;
        if (uop_v[181] != ((ci == (map_n_pieces - 1)) ? 1'b1 : 1'b0))
          inv_err = inv_err + 1;
        if (uop_v[173:170] != 4'd0) inv_err = inv_err + 1;
      end
      if (dbr_illegal) begin
        inv_checks = inv_checks + 2;
        if (map_n_pieces != 1) inv_err = inv_err + 1;
        uop_v = map_uops_flat[0 +: 202];
        if ((uop_v[4:0] != 5'd31) || (uop_v[12:5] != 8'hFF))
          inv_err = inv_err + 1;
      end
      cases = cases + 1;
    end
  end

  $fclose(fd_in);
  $fclose(fd_out);
  $display("NWDEC_D4_MAPTB FINAL cases=%0d invariant_errors=%0d invariant_checks=%0d",
           cases, inv_err, inv_checks);
  $finish;
end

endmodule
