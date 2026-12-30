// ============================================================================
// ct_nwisa_bfi_wrap.v -- NWISA BFI producer integration shell (D2)
// ============================================================================
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md §2 (BFI frozen interface),
// §3 (FAB+framer), §8.1/§8.3 (PC/redirect/prediction provisions)
// Lane:     D2 (BFI / FAB / framer RTL)
//
// Chinese documentation: core/rtl/NWDEC-D2-REPORT.md.
//
// ---------------------------------------------------------------------------
// Contents
// ---------------------------------------------------------------------------
//   u_fab    : ct_nwisa_fab            (256 B syllable assembly ring)
//   u_framer : ct_nwisa_bundle_framer  (header/fmt->length, DLC-01/fetch-exc
//                                        halt, BFI valid/ready producer)
//
// BFI boundary (contract §2.1): outputs bf_valid, bf_data[511:0],
// bf_len_bytes[6:0], bf_pc[PC_W-1:0], bf_fetch_exc_vld, bf_fetch_exc_vec[4:0];
// inputs bf_ready; control-flow signals bf_redirect_vld/bf_redirect_pc and
// flush are produced here from the BJU/RTU-side control entries.
//
// Control-flow / redirect / flush seam (Pass 3/5):
//   * flush_in, cf_redirect_vld, cf_redirect_pc are the external BJU/RTU-side
//     entries (Pass 3 generalizes the real C910 control-flow path).
//   * Any redirect is accompanied by flush at the BFI boundary; a redirect
//     always clears the FAB/framer and restarts at cf_redirect_pc.
//   * flush without redirect restarts at restart_pc (wrapper-provided PC,
//     contract §2.4/§3.3 step 6).
//   * boot_pc is the initial fetch PC sampled on the first cycle after reset.
//
// Prediction hint seam (contract §2.8/§8.3; hint-only, Pass 3/5 dependency):
//   * pred_hint_en / pred_hint_vld / pred_hint_target_pc are a strictly
//     optional redirect hint path.  Actual BTB/BHT/RAS/pcfifo prediction is
//     NOT implemented in D2 (Pass 3/5).  Default pred_hint_en=0 disables the
//     stub entirely.
//   * If enabled, a hint is ONLY allowed to steer fetch through the explicit
//     bf_redirect_* + flush path (contract §2.8): the wrapper asserts both
//     bf_redirect_vld/pc and flush to the decoder, and the FAB/framer restart
//     at the hint target.  A misprediction is corrected by the normal
//     execution-side redirect/flush; decoder correctness never depends on the
//     hint.
//   * pred_pc / pred_bundle_len / pred_bundle_vld export the accepted bundle
//     PC/length handshake as observation plumbing for a future predictor.
//
// Tie-offs (contract §1.2/§3.1):
//   * LBUF is not used / tied off;
//   * no RVC halfword, 32_start, RVC precode, ipdecode or vector metadata is
//     carried on any interface;
//   * no bf_data field carries RVC/vector/cskyee/ISA_MODE metadata.
//
// Fetch source: canonical 128-bit beat port (see ct_nwisa_fab header).  The
// vendor IFU tap adapter is ct_nwisa_ifu_tap.v; it is a standalone new module
// (no vendored edit) ready for the Pass-3 splice.  Validation drives this
// canonical port directly from the testbench.
// ============================================================================

module ct_nwisa_bfi_wrap #(
  parameter PC_W = 40
)(
  input                     clk,
  input                     cpurst_b,

  // ---- BFI producer boundary (contract §2.1, frozen fields) ----
  output                    bf_valid,
  input                     bf_ready,
  output [511:0]            bf_data,
  output [6:0]              bf_len_bytes,
  output [PC_W-1:0]         bf_pc,
  output                    bf_fetch_exc_vld,
  output [4:0]              bf_fetch_exc_vec,
  output                    bf_redirect_vld,
  output [PC_W-1:0]         bf_redirect_pc,
  output                    flush,

  // ---- external control-flow / flush entries (BJU/RTU, Pass 3/5) ----
  input                     flush_in,
  input                     cf_redirect_vld,
  input  [PC_W-1:0]         cf_redirect_pc,
  input  [PC_W-1:0]         restart_pc,
  input  [PC_W-1:0]         boot_pc,

  // ---- prediction hint seam (Pass 3/5 stub; hint-only, default disabled) ----
  input                     pred_hint_en,
  input                     pred_hint_vld,
  input  [PC_W-1:0]         pred_hint_target_pc,
  output [PC_W-1:0]         pred_pc,
  output [6:0]              pred_bundle_len,
  output                    pred_bundle_vld,

  // ---- canonical 128-bit fetch beat source (testbench / IFU tap) ----
  input                     fetch_valid,
  output                    fetch_ready,
  input  [127:0]            fetch_data,
  input  [PC_W-1:0]         fetch_addr,
  input  [3:0]              fetch_wmask,
  input                     fetch_exc_vld,
  input  [4:0]              fetch_exc_vec,

  // ---- monitors (observability, kept visible for lint/sim) ----
  output [6:0]              mon_fab_occ_words,
  output                    mon_halted,
  output [PC_W-1:0]         mon_next_pc
);

  // -------------------------------------------------------------------------
  // Redirect / flush combination (control-flow + prediction hint seam)
  // -------------------------------------------------------------------------
  wire pred_take = pred_hint_en & pred_hint_vld;
  wire sel_redirect_vld = cf_redirect_vld | pred_take;
  wire [PC_W-1:0] sel_redirect_pc = cf_redirect_vld ? cf_redirect_pc
                                                   : pred_hint_target_pc;
  wire bfi_flush = flush_in | pred_take;
  // FAB clears on both flush and redirect (redirect is always accompanied by
  // flush at the BFI boundary; defensive clear if a redirect arrives alone).
  wire fab_flush = bfi_flush | sel_redirect_vld;

  assign bf_redirect_vld = sel_redirect_vld;
  assign bf_redirect_pc  = sel_redirect_pc;
  assign flush           = bfi_flush;

  // -------------------------------------------------------------------------
  // FAB <-> framer interconnect
  // -------------------------------------------------------------------------
  wire [PC_W-1:0] fab_rd_base;
  wire [511:0]    fab_rd_data;
  wire [15:0]     fab_rd_vld;
  wire [15:0]     fab_rd_exc;
  wire [79:0]     fab_rd_exc_vec;

  wire            rel_valid;
  wire [PC_W-1:0] rel_addr;
  wire [4:0]      rel_nwords;

  ct_nwisa_fab #(
    .PC_W      (PC_W),
    .IDX_W     (6),
    .CAP_WORDS (64)
  ) u_fab (
    .clk           (clk),
    .cpurst_b      (cpurst_b),
    .flush         (fab_flush),
    .fetch_valid   (fetch_valid),
    .fetch_ready   (fetch_ready),
    .fetch_data    (fetch_data),
    .fetch_addr    (fetch_addr),
    .fetch_wmask   (fetch_wmask),
    .fetch_exc_vld (fetch_exc_vld),
    .fetch_exc_vec (fetch_exc_vec),
    .rel_valid     (rel_valid),
    .rel_addr      (rel_addr),
    .rel_nwords    (rel_nwords),
    .rd_base       (fab_rd_base),
    .rd_data       (fab_rd_data),
    .rd_vld        (fab_rd_vld),
    .rd_exc        (fab_rd_exc),
    .rd_exc_vec    (fab_rd_exc_vec),
    .mon_occ_words (mon_fab_occ_words)
  );

  ct_nwisa_bundle_framer #(
    .PC_W (PC_W)
  ) u_framer (
    .clk               (clk),
    .cpurst_b          (cpurst_b),
    .flush             (bfi_flush),
    .redirect_vld      (sel_redirect_vld),
    .redirect_pc       (sel_redirect_pc),
    .restart_pc        (restart_pc),
    .boot_pc           (boot_pc),
    .fab_rd_base       (fab_rd_base),
    .fab_rd_data       (fab_rd_data),
    .fab_rd_vld        (fab_rd_vld),
    .fab_rd_exc        (fab_rd_exc),
    .fab_rd_exc_vec    (fab_rd_exc_vec),
    .rel_valid         (rel_valid),
    .rel_addr          (rel_addr),
    .rel_nwords        (rel_nwords),
    .bf_valid          (bf_valid),
    .bf_ready          (bf_ready),
    .bf_data           (bf_data),
    .bf_len_bytes      (bf_len_bytes),
    .bf_pc             (bf_pc),
    .bf_fetch_exc_vld  (bf_fetch_exc_vld),
    .bf_fetch_exc_vec  (bf_fetch_exc_vec),
    .mon_halted        (mon_halted),
    .mon_next_pc       (mon_next_pc)
  );

  // Prediction observation plumbing (future predictor consumes accepted
  // bundle PC/length; PC_W wiring provision per §8.1).
  assign pred_pc         = bf_pc;
  assign pred_bundle_len = bf_len_bytes;
  assign pred_bundle_vld = bf_valid & bf_ready;

endmodule
