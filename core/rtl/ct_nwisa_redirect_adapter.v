// ============================================================================
// ct_nwisa_redirect_adapter.v -- NWISA byte-PC redirect aggregation adapter
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md §8.3 (alignment / redirect / exception),
//           §2.1 (byte PC model), §12.1 (P3-B write scope).
//
// Aggregates the NWISA byte-PC redirect sources (BJU NWISA arm taken target,
// RTU NWISA return point / retire redirect, fetch-exception redirect) into:
//   1) the ct_nwisa_bfi_wrap control-flow entry (cf_redirect_vld/pc + flush),
//   2) the vendor ct_ifu_pcgen byte-PC -> halfword-PC input adapter
//      (half_pc = byte_pc[PC_W-1:1], hi24 = 0 for v1 PC_W=40).
//
// Non-4B alignment enforcement (OQ-11 / D2 framer semantics):
//   * A redirect whose byte PC has pc[1:0] != 2'b00 is forwarded to the BFI
//     wrapper WITH its low bits intact and accompanied by flush; the D2 framer
//     emits the OQ-11 frame bf_pc=redirect_pc, bf_len_bytes=0,
//     bf_fetch_exc_vld=1, bf_fetch_exc_vec=3 (FETCH_MISALIGNED) and halts.
//   * The same redirect is NOT sent to vendor pcgen (vendor_redirect_vld=0),
//     so an odd halfword PC never enters the legacy IF fetch pipeline and the
//     2B halfword source is never silently truncated.
//
// Priority (highest first): BJU taken redirect > RTU return-point redirect >
// fetch-exception redirect.  A redirect is always accompanied by flush_out so
// the FAB/framer restart at the redirect PC.  flush_in without any redirect
// clears FAB/framer and restarts at restart_pc_in (flush-only path).
// ============================================================================

module ct_nwisa_redirect_adapter #(
  parameter PC_W = 40
)(
  input                     clk,
  input                     cpurst_b,

  // ---- canonical control entries ----
  input                     flush_in,
  input  [PC_W-1:0]         restart_pc_in,

  // ---- NWISA byte-PC redirect sources ----
  input                     bju_redirect_vld,   // NWISA BJU arm taken target
  input  [PC_W-1:0]         bju_redirect_pc,
  input                     rtu_redirect_vld,   // NWISA RTU return point / retire
  input  [PC_W-1:0]         rtu_redirect_pc,
  input                     exc_redirect_vld,   // fetch-exception redirect
  input  [PC_W-1:0]         exc_redirect_pc,

  // ---- to ct_nwisa_bfi_wrap ----
  output                    cf_redirect_vld,
  output [PC_W-1:0]         cf_redirect_pc,
  output                    flush_out,
  output [PC_W-1:0]         restart_pc,

  // ---- to vendor ct_ifu_pcgen (only 4B-aligned redirects) ----
  output                    vendor_redirect_vld,
  output [PC_W-2:0]         vendor_redirect_half_pc,
  output [23:0]             vendor_redirect_hi24,

  // ---- observation / debugging ----
  output                    misaligned_redirect,
  output [PC_W-1:0]         last_redirect_pc,
  output                    redirect_err
);

  // -------------------------------------------------------------------------
  // Source arbitration
  // -------------------------------------------------------------------------
  wire any_redirect = bju_redirect_vld | rtu_redirect_vld | exc_redirect_vld;

  wire [PC_W-1:0] sel_pc = bju_redirect_vld ? bju_redirect_pc :
                           rtu_redirect_vld ? rtu_redirect_pc :
                                              exc_redirect_pc;

  wire misaligned = (sel_pc[1:0] != 2'b00);

  assign cf_redirect_vld = any_redirect;
  assign cf_redirect_pc  = sel_pc;
  assign flush_out       = flush_in | any_redirect;
  assign restart_pc      = restart_pc_in;

  // Only legal 4B-aligned redirects reach the vendor pcgen.  v1 PC_W=40:
  // vendor iu_ifu_chgflw_pc = {hi24, halfword_pc[38:0]} (ct_ifu_pcgen.v:175-178).
  assign misaligned_redirect    = any_redirect & misaligned;
  assign vendor_redirect_vld    = any_redirect & ~misaligned;
  assign vendor_redirect_half_pc = sel_pc[PC_W-1:1];
  assign vendor_redirect_hi24   = 24'b0;

  // Protocol violation flag: a misaligned redirect was presented.  It is
  // handled by the FETCH_MISALIGNED halt frame (not silently dropped).
  assign redirect_err = misaligned_redirect;

  // -------------------------------------------------------------------------
  // Observation register (last redirect / restart PC)
  // -------------------------------------------------------------------------
  reg [PC_W-1:0] last_pc_r;
  always @(posedge clk or negedge cpurst_b) begin
    if (!cpurst_b)
      last_pc_r <= {PC_W{1'b0}};
    else if (any_redirect)
      last_pc_r <= sel_pc;
    else if (flush_in)
      last_pc_r <= restart_pc_in;
    else
      last_pc_r <= last_pc_r;
  end
  assign last_redirect_pc = last_pc_r;

endmodule
