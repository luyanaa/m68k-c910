// ============================================================================
// tb_nwisa_d4_emit.v -- D4 emitter stress/control testbench (D3->DBQ->packets)
// ============================================================================
// Event-driven additive testbench: an event file schedules BFI frames,
// pkt_ready, flush, meta_alloc_gnt and stop per simulation cycle.  Logs every
// cycle control state (C lines) and every valid egress packet (P lines), and
// enforces local temporal invariants (flush valid gate, slot prefix, stall
// hold stable, macro_ref scope, DBQ ledger bounds, no N>64 violation).
//
// Event line format: <cycle> <type> <a1> <a2> <a3> <data_hex>
//   F <len> <exc_vld> <exc_vec> <bf_data_hex_le>
//   P <pkt_ready>
//   X <flush>
//   M <meta_alloc_gnt>
//   S <stop>
// ============================================================================

module tb_nwisa_d4_emit;

parameter PC_W = 40;
localparam EV_MAX = 8192;
localparam FF_DEPTH = 1024;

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
wire dbr_ready;
wire [PC_W-1:0] dbr_bundle_pc;
wire [6:0] dbr_len_bytes;
wire [5:0] dbr_fmt;
wire dbr_illegal;
wire [4:0] dbr_dlc_rule;
wire dbr_fetch_exc_vld;
wire [5:0] dbr_fetch_exc_class;
wire [3:0] dbr_real_op_count;
wire [13*269-1:0] dbr_cor;

wire meta_alloc_req;
reg meta_alloc_gnt;
reg [7:0] meta_alloc_ref;

wire pkt_valid;
reg pkt_ready;
wire [3:0] pkt_slot_vld;
wire [4*202-1:0] pkt_luop;
wire [4*49-1:0] pkt_macro_t;
wire [4*4-1:0] pkt_macro_ref;

wire [3:0] mon_dbq_records;
wire [6:0] mon_dbq_ops;
wire [15:0] mon_packets;
wire [15:0] mon_straddles;
wire [15:0] mon_uops;
wire [15:0] mon_flush_clears;
wire [15:0] mon_violations;
wire [15:0] mon_n_gt64;

ct_nwisa_decode_core #(.PC_W(PC_W)) u_dec (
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

ct_nwisa_uop_emit #(.PC_W(PC_W)) u_emit (
  .clk(clk),
  .cpurst_b(cpurst_b),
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
  .dbr_cor(dbr_cor),
  .meta_alloc_req(meta_alloc_req),
  .meta_alloc_gnt(meta_alloc_gnt),
  .meta_alloc_ref(meta_alloc_ref),
  .pkt_valid(pkt_valid),
  .pkt_ready(pkt_ready),
  .pkt_slot_vld(pkt_slot_vld),
  .pkt_luop(pkt_luop),
  .pkt_macro_t(pkt_macro_t),
  .pkt_macro_ref(pkt_macro_ref),
  .mon_dbq_records(mon_dbq_records),
  .mon_dbq_ops(mon_dbq_ops),
  .mon_packets(mon_packets),
  .mon_straddles(mon_straddles),
  .mon_uops(mon_uops),
  .mon_flush_clears(mon_flush_clears),
  .mon_violations(mon_violations),
  .mon_n_gt64(mon_n_gt64)
);

initial clk = 1'b0;
always #5 clk = ~clk;

// ---- event arrays --------------------------------------------------------
integer ev_cyc [0:EV_MAX-1];
reg [7:0] ev_typ [0:EV_MAX-1];
integer ev_a1 [0:EV_MAX-1];
integer ev_a2 [0:EV_MAX-1];
integer ev_a3 [0:EV_MAX-1];
reg [511:0] ev_data [0:EV_MAX-1];
integer n_ev;

// ---- frame FIFO ----------------------------------------------------------
reg [511:0] ff_data [0:FF_DEPTH-1];
reg [6:0] ff_len [0:FF_DEPTH-1];
reg ff_exv [0:FF_DEPTH-1];
reg [4:0] ff_exc [0:FF_DEPTH-1];
integer ff_head;
integer ff_tail;
integer ff_count;
integer ff_i;

reg [8*1024-1:0] ev_path;
reg [8*1024-1:0] out_path;
integer fd_in;
integer fd_out;
integer rc;
integer ev_idx;
integer sim_cycle;
integer stop_flag;
integer viol;
integer prev_stall;
reg [3:0] prev_vld;
reg [4*202-1:0] prev_luop;
reg [4*49-1:0] prev_macro;
reg [4*4-1:0] prev_mref;
integer bf_hs_latched;
integer i;
reg [3:0] tmp_vld;
reg [15:0] tmp_mref;
integer slot_i;
integer bp_dbr;
integer bp_bf;
integer max_rec;
integer max_ops;
integer inv_checks;

task apply_events;
  begin
    while ((ev_idx < n_ev) && (ev_cyc[ev_idx] == sim_cycle)) begin
      if (ev_typ[ev_idx] == "F") begin
        if (ff_count >= FF_DEPTH) begin
          viol = viol + 1;
        end else begin
          ff_data[ff_tail] = ev_data[ev_idx];
          ff_len[ff_tail] = ev_a1[ev_idx][6:0];
          ff_exv[ff_tail] = ev_a2[ev_idx][0];
          ff_exc[ff_tail] = ev_a3[ev_idx][4:0];
          ff_tail = (ff_tail == FF_DEPTH - 1) ? 0 : (ff_tail + 1);
          ff_count = ff_count + 1;
        end
      end else if (ev_typ[ev_idx] == "P") begin
        pkt_ready = ev_a1[ev_idx][0];
      end else if (ev_typ[ev_idx] == "X") begin
        flush = ev_a1[ev_idx][0];
      end else if (ev_typ[ev_idx] == "M") begin
        meta_alloc_gnt = ev_a1[ev_idx][0];
      end else if (ev_typ[ev_idx] == "S") begin
        stop_flag = 1;
      end else begin
        viol = viol + 1;
      end
      ev_idx = ev_idx + 1;
    end
  end
endtask

initial begin
  if (!$value$plusargs("EV=%s", ev_path)) begin
    $display("TB ERROR missing +EV=<events>");
    $finish;
  end
  if (!$value$plusargs("OUT=%s", out_path)) begin
    $display("TB ERROR missing +OUT=<log>");
    $finish;
  end
  fd_in = $fopen(ev_path, "r");
  fd_out = $fopen(out_path, "w");
  if (fd_in == 0 || fd_out == 0) begin
    $display("TB ERROR cannot open input/output");
    $finish;
  end

  n_ev = 0;
  while (!$feof(fd_in)) begin
    rc = $fscanf(fd_in, "%d %c %d %d %d %h\n",
                 ev_cyc[n_ev], ev_typ[n_ev], ev_a1[n_ev], ev_a2[n_ev],
                 ev_a3[n_ev], ev_data[n_ev]);
    if (rc == 6) begin
      if (n_ev < EV_MAX) n_ev = n_ev + 1;
    end
  end
  $fclose(fd_in);

  cpurst_b = 1'b0;
  bf_valid = 1'b0;
  bf_data = 512'd0;
  bf_len_bytes = 7'd0;
  bf_pc = {PC_W{1'b0}};
  bf_fetch_exc_vld = 1'b0;
  bf_fetch_exc_vec = 5'd0;
  flush = 1'b0;
  pkt_ready = 1'b1;
  meta_alloc_gnt = 1'b1;
  meta_alloc_ref = 8'd1;
  ff_head = 0;
  ff_tail = 0;
  ff_count = 0;
  ev_idx = 0;
  sim_cycle = 0;
  stop_flag = 0;
  viol = 0;
  prev_stall = 0;
  prev_vld = 4'd0;
  prev_luop = {4*202{1'b0}};
  prev_macro = {4*49{1'b0}};
  prev_mref = {4*4{1'b0}};
  bf_hs_latched = 0;
  bp_dbr = 0;
  bp_bf = 0;
  max_rec = 0;
  max_ops = 0;
  inv_checks = 0;

  repeat (4) @(posedge clk);
  @(negedge clk);
  cpurst_b = 1'b1;

  while (!stop_flag && sim_cycle < 200000) begin
    @(negedge clk);
    apply_events;

    // bfi driver from frame FIFO
    if (bf_hs_latched != 0) begin
      bf_valid = 1'b0;
      bf_hs_latched = 0;
    end
    if (!bf_valid && (ff_count > 0)) begin
      bf_valid = 1'b1;
      bf_data = ff_data[ff_head];
      bf_len_bytes = ff_len[ff_head];
      bf_fetch_exc_vld = ff_exv[ff_head];
      bf_fetch_exc_vec = ff_exc[ff_head];
      bf_pc = 40'h80000000;
      bf_hs_latched = 0;
      ff_head = (ff_head == FF_DEPTH - 1) ? 0 : (ff_head + 1);
      ff_count = ff_count - 1;
    end

    @(posedge clk);
    // monitor samples pre-edge values (handshake values)
    $fwrite(fd_out, "C %0d %0d %0d %0d %h\n",
            sim_cycle, flush, pkt_ready, pkt_valid, pkt_slot_vld);
    if (pkt_valid) begin
      $fwrite(fd_out, "P %0d %0d %h %h %h %h\n",
              sim_cycle, pkt_ready, pkt_slot_vld, pkt_macro_ref,
              pkt_luop, pkt_macro_t);
    end
    if (bf_valid && bf_ready)
      bf_hs_latched = 1;

    // ---- local temporal/structural invariants ----
    inv_checks = inv_checks + 1;
    if (flush && pkt_valid) viol = viol + 1;
    if (pkt_valid) begin
      inv_checks = inv_checks + 2;
      if (pkt_slot_vld == 4'd0) viol = viol + 1;
      for (i = 1; i < 4; i = i + 1) begin
        inv_checks = inv_checks + 1;
        if (pkt_slot_vld[i] && !pkt_slot_vld[i-1])
          viol = viol + 1;
      end
      inv_checks = inv_checks + 1;
      if (pkt_macro_ref[3:0] != 4'd0)
        viol = viol + 1;
      for (i = 0; i < 4; i = i + 1) begin
        inv_checks = inv_checks + 1;
        if (pkt_slot_vld[i] && (pkt_macro_ref[i*4 +: 4] > 4'd3))
          viol = viol + 1;
      end
      if (prev_stall && !flush) begin
        inv_checks = inv_checks + 4;
        if (pkt_slot_vld != prev_vld) viol = viol + 1;
        if (pkt_luop != prev_luop) viol = viol + 1;
        if (pkt_macro_t != prev_macro) viol = viol + 1;
        if (pkt_macro_ref != prev_mref) viol = viol + 1;
      end
    end else if (prev_stall && !flush) begin
      inv_checks = inv_checks + 1;
      viol = viol + 1;
    end
    inv_checks = inv_checks + 2;
    if (mon_dbq_records > 4'd8) viol = viol + 1;
    if (mon_dbq_ops > 7'd32) viol = viol + 1;
    inv_checks = inv_checks + 2;
    if (mon_violations != 16'd0) viol = viol + 1;
    if (mon_n_gt64 != 16'd0) viol = viol + 1;

    if (dbr_valid && !dbr_ready) bp_dbr = bp_dbr + 1;
    if (bf_valid && !bf_ready) bp_bf = bp_bf + 1;
    if ({28'd0, mon_dbq_records} > max_rec)
      max_rec = {28'd0, mon_dbq_records};
    if ({25'd0, mon_dbq_ops} > max_ops)
      max_ops = {25'd0, mon_dbq_ops};
    prev_stall = (pkt_valid && !pkt_ready) ? 1 : 0;
    if (pkt_valid) begin
      prev_vld = pkt_slot_vld;
      prev_luop = pkt_luop;
      prev_macro = pkt_macro_t;
      prev_mref = pkt_macro_ref;
    end
    sim_cycle = sim_cycle + 1;
  end

  $fwrite(fd_out,
          "FINAL cycles=%0d packets=%0d straddles=%0d uops=%0d flush_clears=%0d violations=%0d n_gt64=%0d tb_viol=%0d bp_dbr=%0d bp_bf=%0d max_rec=%0d max_ops=%0d inv_checks=%0d\n",
          sim_cycle, mon_packets, mon_straddles, mon_uops,
          mon_flush_clears, mon_violations, mon_n_gt64, viol,
          bp_dbr, bp_bf, max_rec, max_ops, inv_checks);
  $fclose(fd_out);
  $display("NWDEC_D4_EMITTB FINAL cycles=%0d packets=%0d straddles=%0d uops=%0d flush_clears=%0d violations=%0d n_gt64=%0d tb_viol=%0d bp_dbr=%0d bp_bf=%0d max_rec=%0d max_ops=%0d inv_checks=%0d",
           sim_cycle, mon_packets, mon_straddles, mon_uops,
           mon_flush_clears, mon_violations, mon_n_gt64, viol,
           bp_dbr, bp_bf, max_rec, max_ops, inv_checks);
  $finish;
end

endmodule
