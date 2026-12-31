// ============================================================================
// tb_p3d_pcfifo.v -- NWISA pcfifo event-driven observation TB (P3-D lane)
// ============================================================================
// Drives one event per cycle at negedge; samples all combinational outputs at
// the active posedge before NBA updates (pre-edge view), and logs one line
// per cycle to +OBS=<file>.  Golden model / comparison is in
// core/tb/nwisa_p3d_pcfifo_check.py (verifies every output field, backpressure
// no-drop, flush, completion writeback, wide 135-bit pop record, etc.).
// ============================================================================
`timescale 1ns/1ps

module tb_p3d_pcfifo;
  localparam PC_W = 40;
  localparam PCF_DEPTH = 32;
  localparam PCF_ID_W = 5;
  localparam STATIC_W = PC_W + 51;
  localparam POP_W = 2*PC_W + 55;

  reg clk;
  reg cpurst_b;
  reg flush;
  reg [1:0] create_vld;
  wire [1:0] create_ready;
  reg [2*STATIC_W-1:0] create_data;
  wire [2*PCF_ID_W-1:0] create_idx;
  wire [1:0] create_idx_vld;
  reg bju_rd_en;
  reg [PCF_ID_W-1:0] bju_rd_idx;
  wire bju_rd_vld;
  wire [STATIC_W-1:0] bju_rd_data;
  wire bju_rd_cmplt;
  reg special_rd_en;
  reg [PCF_ID_W-1:0] special_rd_idx;
  wire special_rd_vld;
  wire [STATIC_W-1:0] special_rd_data;
  wire special_rd_cmplt;
  reg cmplt_vld;
  reg [PCF_ID_W-1:0] cmplt_idx;
  reg [PC_W-1:0] cmplt_next_pc;
  reg cmplt_taken;
  wire [PC_W-1:0] mon_bundle_pc;
  wire mon_cmplt_guard_pred_vld;
  reg [2:0] pop_vld;
  reg [3*PCF_ID_W-1:0] pop_idx;
  wire [2:0] pop_pop_vld;
  wire [3*POP_W-1:0] pop_data;
  wire full;

  ct_nwisa_bju_pcfifo #(
    .PC_W (PC_W),
    .PCF_DEPTH (PCF_DEPTH),
    .CHK_IDX_W (25),
    .PCF_ID_W (PCF_ID_W)
  ) u_dut (
    .clk(clk),
    .cpurst_b(cpurst_b),
    .flush(flush),
    .create_vld(create_vld),
    .create_ready(create_ready),
    .create_data(create_data),
    .create_idx(create_idx),
    .create_idx_vld(create_idx_vld),
    .bju_rd_en(bju_rd_en),
    .bju_rd_idx(bju_rd_idx),
    .bju_rd_vld(bju_rd_vld),
    .bju_rd_data(bju_rd_data),
    .bju_rd_cmplt(bju_rd_cmplt),
    .special_rd_en(special_rd_en),
    .special_rd_idx(special_rd_idx),
    .special_rd_vld(special_rd_vld),
    .special_rd_data(special_rd_data),
    .special_rd_cmplt(special_rd_cmplt),
    .cmplt_vld(cmplt_vld),
    .cmplt_idx(cmplt_idx),
    .cmplt_next_pc(cmplt_next_pc),
    .cmplt_taken(cmplt_taken),
    .mon_bundle_pc(mon_bundle_pc),
    .mon_cmplt_guard_pred_vld(mon_cmplt_guard_pred_vld),
    .pop_vld(pop_vld),
    .pop_idx(pop_idx),
    .pop_pop_vld(pop_pop_vld),
    .pop_data(pop_data),
    .full(full)
  );

  initial clk = 1'b0;
  always #5 clk = ~clk;

  integer fd_ev, fd_obs, r, cyc;
  reg [1023:0] ev_path, obs_path;
  integer f_flush, f_cv, f_bjuen, f_spen, f_cmv, f_cmt, f_popv;
  reg [2*STATIC_W-1:0] f_cd;
  reg [PCF_ID_W-1:0] f_bjidx, f_spidx, f_cmi;
  reg [PC_W-1:0] f_cmnpc;
  reg [3*PCF_ID_W-1:0] f_popidx;

  task clear_inputs;
  begin
    flush = 1'b0;
    create_vld = 2'b00;
    create_data = {2*STATIC_W{1'b0}};
    bju_rd_en = 1'b0;
    bju_rd_idx = {PCF_ID_W{1'b0}};
    special_rd_en = 1'b0;
    special_rd_idx = {PCF_ID_W{1'b0}};
    cmplt_vld = 1'b0;
    cmplt_idx = {PCF_ID_W{1'b0}};
    cmplt_next_pc = {PC_W{1'b0}};
    cmplt_taken = 1'b0;
    pop_vld = 3'b000;
    pop_idx = {3*PCF_ID_W{1'b0}};
  end
  endtask

  initial begin
    if (!$value$plusargs("EV=%s", ev_path)) begin
      $display("FAIL: missing +EV=<events>");
      $finish(1);
    end
    if (!$value$plusargs("OBS=%s", obs_path)) begin
      $display("FAIL: missing +OBS=<obs>");
      $finish(1);
    end
    fd_ev = $fopen(ev_path, "r");
    if (fd_ev == 0) begin
      $display("FAIL: cannot open event file");
      $finish(1);
    end
    fd_obs = $fopen(obs_path, "w");
    if (fd_obs == 0) begin
      $display("FAIL: cannot open obs file");
      $finish(1);
    end

    clear_inputs();
    cpurst_b = 1'b1;
    #1 cpurst_b = 1'b0;
    #11 cpurst_b = 1'b1;
    @(negedge clk);

    while (!$feof(fd_ev)) begin
      r = $fscanf(fd_ev, "%d %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                  cyc, f_flush, f_cv, f_cd, f_bjuen, f_bjidx,
                  f_spen, f_spidx, f_cmv, f_cmi, f_cmnpc, f_cmt,
                  f_popv, f_popidx);
      if (r == 14) begin
        clear_inputs();
        flush = f_flush[0];
        create_vld = f_cv[1:0];
        create_data = f_cd;
        bju_rd_en = f_bjuen[0];
        bju_rd_idx = f_bjidx[PCF_ID_W-1:0];
        special_rd_en = f_spen[0];
        special_rd_idx = f_spidx[PCF_ID_W-1:0];
        cmplt_vld = f_cmv[0];
        cmplt_idx = f_cmi[PCF_ID_W-1:0];
        cmplt_next_pc = f_cmnpc[PC_W-1:0];
        cmplt_taken = f_cmt[0];
        pop_vld = f_popv[2:0];
        pop_idx = f_popidx[3*PCF_ID_W-1:0];

        @(posedge clk);
        $fwrite(fd_obs, "%0d %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                cyc, create_ready, create_idx, create_idx_vld,
                bju_rd_vld, bju_rd_data, bju_rd_cmplt,
                special_rd_vld, special_rd_data, special_rd_cmplt,
                pop_pop_vld, pop_data, full,
                mon_bundle_pc, mon_cmplt_guard_pred_vld);
        @(negedge clk);
      end
    end
    $fclose(fd_ev);
    $fclose(fd_obs);
    $display("TB_P3D_PCFIFO done");
    $finish(0);
  end

endmodule
