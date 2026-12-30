// ============================================================================
// tb_nwisa_chain_smoke.v -- full independent frontend chain smoke (D4)
// ============================================================================
// Chain: canonical fetch beat stream -> D2 ct_nwisa_bfi_wrap (FAB + framer +
// BFI) -> D3 ct_nwisa_decode_core (DBR) -> D4 ct_nwisa_uop_emit (DBQ +
// mapper/expansion + 4-slot packet egress).  Drives fetch beats from a beat
// file, logs packets in the same C/P format as tb_nwisa_d4_emit.v, and checks
// local packet/valid invariants.  Golden comparison is performed by
// core/tb/nwisa_d4_chain_run.py via nwisa_compare.py --stage map semantics.
//
// Beat file line: <addr_hex> <data_128_hex> <wmask_hex> <exc_vld> <exc_vec>
// Plusargs: +BEATS=<path> +OUT=<log> +EXP=<expected_bundles>
// ============================================================================

module tb_nwisa_chain_smoke;

parameter PC_W = 40;
localparam [PC_W-1:0] BOOT_PC = 40'h80000000;
localparam BEAT_MAX = 2048;

reg clk;
reg cpurst_b;

// BFI wrapper fetch port
reg          fetch_valid;
wire         fetch_ready;
reg [127:0]  fetch_data;
reg [PC_W-1:0] fetch_addr;
reg [3:0]    fetch_wmask;
reg          fetch_exc_vld;
reg [4:0]    fetch_exc_vec;

// BFI producer outputs (to D3 decoder)
wire          bf_valid;
wire          bf_ready;
wire [511:0]  bf_data;
wire [6:0]    bf_len_bytes;
wire [PC_W-1:0] bf_pc;
wire          bf_fetch_exc_vld;
wire [4:0]    bf_fetch_exc_vec;
wire          bf_redirect_vld;
wire [PC_W-1:0] bf_redirect_pc;
wire          flush;

// DBR
wire          dbr_valid;
wire          dbr_ready;
wire [PC_W-1:0] dbr_bundle_pc;
wire [6:0]    dbr_len_bytes;
wire [5:0]    dbr_fmt;
wire          dbr_illegal;
wire [4:0]    dbr_dlc_rule;
wire          dbr_fetch_exc_vld;
wire [5:0]    dbr_fetch_exc_class;
wire [3:0]    dbr_real_op_count;
wire [13*269-1:0] dbr_cor;

// emit packet
wire          meta_alloc_req;
reg           meta_alloc_gnt = 1'b1;
reg  [7:0]    meta_alloc_ref = 8'd1;
wire          pkt_valid;
reg           pkt_ready;
wire [3:0]    pkt_slot_vld;
wire [4*202-1:0] pkt_luop;
wire [4*49-1:0] pkt_macro_t;
wire [4*4-1:0] pkt_macro_ref;
wire [3:0]    mon_dbq_records;
wire [6:0]    mon_dbq_ops;
wire [15:0]   mon_packets;
wire [15:0]   mon_straddles;
wire [15:0]   mon_uops;
wire [15:0]   mon_flush_clears;
wire [15:0]   mon_violations;
wire [15:0]   mon_n_gt64;

// monitors from wrapper
wire [6:0]    mon_fab_occ_words;
wire          mon_halted;
wire [PC_W-1:0] mon_next_pc;
wire [PC_W-1:0] pred_pc;
wire [6:0]    pred_bundle_len;
wire          pred_bundle_vld;

ct_nwisa_bfi_wrap #(.PC_W(PC_W)) u_wrap (
  .clk                 (clk),
  .cpurst_b            (cpurst_b),
  .bf_valid            (bf_valid),
  .bf_ready            (bf_ready),
  .bf_data             (bf_data),
  .bf_len_bytes        (bf_len_bytes),
  .bf_pc               (bf_pc),
  .bf_fetch_exc_vld    (bf_fetch_exc_vld),
  .bf_fetch_exc_vec    (bf_fetch_exc_vec),
  .bf_redirect_vld     (bf_redirect_vld),
  .bf_redirect_pc      (bf_redirect_pc),
  .flush               (flush),
  .flush_in            (1'b0),
  .cf_redirect_vld     (1'b0),
  .cf_redirect_pc      ({PC_W{1'b0}}),
  .restart_pc          (BOOT_PC),
  .boot_pc             (BOOT_PC),
  .pred_hint_en        (1'b0),
  .pred_hint_vld       (1'b0),
  .pred_hint_target_pc ({PC_W{1'b0}}),
  .pred_pc             (pred_pc),
  .pred_bundle_len     (pred_bundle_len),
  .pred_bundle_vld     (pred_bundle_vld),
  .fetch_valid         (fetch_valid),
  .fetch_ready         (fetch_ready),
  .fetch_data          (fetch_data),
  .fetch_addr          (fetch_addr),
  .fetch_wmask         (fetch_wmask),
  .fetch_exc_vld       (fetch_exc_vld),
  .fetch_exc_vec       (fetch_exc_vec),
  .mon_fab_occ_words   (mon_fab_occ_words),
  .mon_halted          (mon_halted),
  .mon_next_pc         (mon_next_pc)
);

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

wire _unused_chain = &{mon_fab_occ_words, mon_halted, mon_next_pc,
                       pred_pc, pred_bundle_len, pred_bundle_vld,
                       bf_redirect_vld, bf_redirect_pc, meta_alloc_req,
                       mon_flush_clears};

initial clk = 1'b0;
always #5 clk = ~clk;

integer cyc_count;
integer bundles_done;
integer packets_cnt;
integer uops_cnt;
integer viol;
integer inv_checks;
reg log_en;
integer pkt_ready_phase;
reg [3:0] tmp_vld;
integer i;

always @(posedge clk) begin
  if (!cpurst_b) cyc_count <= 0;
  else cyc_count <= cyc_count + 1;
end

always @(negedge clk) begin
  // periodic downstream backpressure (does not affect correctness)
  pkt_ready <= ((cyc_count % 13) != 5) && ((cyc_count % 13) != 6);
end

// ---- packet log + local invariants --------------------------------------
integer fd_out;
integer slot_j;
always @(posedge clk) begin
  if (log_en) begin
    $fwrite(fd_out, "C %0d %0d %0d %0d %h\n",
            cyc_count, flush, pkt_ready, pkt_valid, pkt_slot_vld);
    if (pkt_valid) begin
      $fwrite(fd_out, "P %0d %0d %h %h %h %h\n",
              cyc_count, pkt_ready, pkt_slot_vld, pkt_macro_ref,
              pkt_luop, pkt_macro_t);
    end
    inv_checks = inv_checks + 1;
    if (pkt_slot_vld == 4'd0 && pkt_valid) viol = viol + 1;
    for (i = 1; i < 4; i = i + 1) begin
      inv_checks = inv_checks + 1;
      if (pkt_slot_vld[i] && !pkt_slot_vld[i-1]) viol = viol + 1;
    end
    inv_checks = inv_checks + 1;
    if (pkt_valid && (pkt_macro_ref[3:0] != 4'd0)) viol = viol + 1;
    if (pkt_valid && pkt_ready) begin
      packets_cnt = packets_cnt + 1;
      inv_checks = inv_checks + 1;
      for (slot_j = 0; slot_j < 4; slot_j = slot_j + 1) begin
        inv_checks = inv_checks + 1;
        if (pkt_slot_vld[slot_j]) begin
          uops_cnt = uops_cnt + 1;
          if (pkt_luop[slot_j*202 + 181])
            bundles_done = bundles_done + 1;
        end
      end
    end
    if (mon_dbq_records > 4'd8) viol = viol + 1;
    if (mon_dbq_ops > 7'd32) viol = viol + 1;
    if (mon_violations != 16'd0) viol = viol + 1;
    if (mon_n_gt64 != 16'd0) viol = viol + 1;
  end
end

// ---- beat file storage / stimulus ---------------------------------------
reg [8*1024-1:0] beats_path;
reg [8*1024-1:0] out_path;
integer fd_in;
integer rc;
integer n_beats;
reg [PC_W-1:0] bt_addr [0:BEAT_MAX-1];
reg [127:0] bt_data [0:BEAT_MAX-1];
reg [3:0] bt_mask [0:BEAT_MAX-1];
integer bt_exv [0:BEAT_MAX-1];
integer bt_exc [0:BEAT_MAX-1];
integer exp_bundles;
integer bi;
integer wait_cycles;

initial begin
  if (!$value$plusargs("BEATS=%s", beats_path)) begin
    $display("TB ERROR missing +BEATS");
    $finish;
  end
  if (!$value$plusargs("OUT=%s", out_path)) begin
    $display("TB ERROR missing +OUT");
    $finish;
  end
  if (!$value$plusargs("EXP=%d", exp_bundles)) begin
    $display("TB ERROR missing +EXP");
    $finish;
  end
  fd_in = $fopen(beats_path, "r");
  fd_out = $fopen(out_path, "w");
  if (fd_in == 0 || fd_out == 0) begin
    $display("TB ERROR cannot open files");
    $finish;
  end
  n_beats = 0;
  while (!$feof(fd_in)) begin
    rc = $fscanf(fd_in, "%h %h %h %d %d\n",
                 bt_addr[n_beats], bt_data[n_beats], bt_mask[n_beats],
                 bt_exv[n_beats], bt_exc[n_beats]);
    if (rc == 5) begin
      if (n_beats < BEAT_MAX) n_beats = n_beats + 1;
    end
  end
  $fclose(fd_in);

  cpurst_b = 1'b0;
  fetch_valid = 1'b0;
  fetch_data = 128'd0;
  fetch_addr = {PC_W{1'b0}};
  fetch_wmask = 4'd0;
  fetch_exc_vld = 1'b0;
  fetch_exc_vec = 5'd0;
  pkt_ready = 1'b1;
  log_en = 1'b0;
  cyc_count = 0;
  bundles_done = 0;
  packets_cnt = 0;
  uops_cnt = 0;
  viol = 0;
  inv_checks = 0;
  repeat (4) @(posedge clk);
  @(negedge clk);
  cpurst_b = 1'b1;
  log_en = 1'b1;

  for (bi = 0; bi < n_beats; bi = bi + 1) begin
    @(negedge clk);
    fetch_valid = 1'b1;
    fetch_addr = bt_addr[bi];
    fetch_data = bt_data[bi];
    fetch_wmask = bt_mask[bi];
    fetch_exc_vld = (bt_exv[bi] != 0);
    fetch_exc_vec = bt_exc[bi][4:0];
    @(posedge clk);
    while (!fetch_ready) begin
      @(posedge clk);
    end
    @(negedge clk);
    fetch_valid = 1'b0;
  end

  wait_cycles = 0;
  while ((bundles_done < exp_bundles) && (wait_cycles < 5000)) begin
    @(posedge clk);
    wait_cycles = wait_cycles + 1;
  end
  repeat (10) @(posedge clk);
  log_en = 1'b0;
  $fwrite(fd_out,
          "FINAL cycles=%0d bundles=%0d packets=%0d uops=%0d straddles=%0d violations=%0d n_gt64=%0d tb_viol=%0d inv_checks=%0d\n",
          cyc_count, bundles_done, packets_cnt, uops_cnt, mon_straddles,
          mon_violations, mon_n_gt64, viol, inv_checks);
  $fclose(fd_out);
  $display("NWDEC_D4_CHAIN FINAL bundles=%0d packets=%0d uops=%0d cycles=%0d straddles=%0d violations=%0d n_gt64=%0d tb_viol=%0d inv_checks=%0d",
           bundles_done, packets_cnt, uops_cnt, cyc_count, mon_straddles,
           mon_violations, mon_n_gt64, viol, inv_checks);
  $finish;
end

endmodule
