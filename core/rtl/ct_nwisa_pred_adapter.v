// ============================================================================
// ct_nwisa_pred_adapter.v -- NWISA prediction hint adapter (hint-only stub)
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md §9 (prediction interface frozen, hint-only,
//           implementation optional; pred_hint_en=0 acceptable exit),
//           §8.3 (prediction hints only take effect through BFI redirect+flush).
//
// This adapter implements the frozen §9 signal list as a deterministic,
// hint-only observation/plumbing stub:
//   * pred_hint_en = 0 disables every output (all zero); decoder correctness
//     never depends on prediction.
//   * BHT: per-bundle guard-result hint for unconditional JMP/CALL/INDIRECT_BR/
//     RET (no predicate value prediction in v1); TRAP/SEQ -> not taken.
//   * RAS: call push = lookup_pc + bundle_len (next bundle entry), ret pop.
//   * BTB: no target table is built here (the frozen §9 port list carries no
//     target input); pred_btb_hit stays 0 and pred_hint_vld stays 0, so the
//     bfi_wrap pred_hint path is inert.  Real BTB/L0-BTB/ind-BTB target arrays
//     remain deferred per §9.
//
// CF_KIND encoding (contract §1.1): SEQ=0, JMP=2, CALL=3, RET=4, TRAP=8,
// INDIRECT_BR=9 (COND_BR=1 unused).
// ============================================================================

module ct_nwisa_pred_adapter #(
  parameter PC_W = 40
)(
  input                     clk,
  input                     cpurst_b,
  input                     pred_hint_en,

  // ---- accepted bundle observation ----
  input  [PC_W-1:0]         pred_lookup_pc,
  input  [6:0]              pred_bundle_len,
  input  [3:0]              pred_cf_kind,
  input                     pred_guard_vld,
  input  [4:0]              pred_guard_pred,

  // ---- hint outputs ----
  output                    pred_btb_hit,
  output [PC_W-1:0]         pred_btb_target_pc,
  output [3:0]              pred_btb_cf_kind,
  output                    pred_bht_taken,
  output                    pred_hint_vld,
  output [PC_W-1:0]         pred_hint_target_pc,
  output                    pred_ras_push,
  output                    pred_ras_pop,
  output [PC_W-1:0]         pred_ras_push_val
);

  localparam [3:0] CF_SEQ         = 4'd0;
  localparam [3:0] CF_JMP         = 4'd2;
  localparam [3:0] CF_CALL        = 4'd3;
  localparam [3:0] CF_RET         = 4'd4;
  localparam [3:0] CF_TRAP        = 4'd8;
  localparam [3:0] CF_INDIRECT_BR = 4'd9;

  wire [PC_W-1:0] len_ext = {{(PC_W-7){1'b0}}, pred_bundle_len};
  wire [PC_W-1:0] pc_plus_len = pred_lookup_pc + len_ext;

  wire is_uncond_taken = (pred_cf_kind == CF_JMP) ||
                         (pred_cf_kind == CF_CALL) ||
                         (pred_cf_kind == CF_RET) ||
                         (pred_cf_kind == CF_INDIRECT_BR);
  wire is_call = (pred_cf_kind == CF_CALL);
  wire is_ret  = (pred_cf_kind == CF_RET);

  // Observation only; deliberately no architectural side effect.
  wire [4:0] guard_summary = pred_guard_vld ? pred_guard_pred : 5'd0;

  assign pred_btb_hit        = 1'b0;
  assign pred_btb_target_pc  = {PC_W{1'b0}};
  assign pred_btb_cf_kind    = pred_hint_en ? pred_cf_kind : 4'd0;
  assign pred_bht_taken      = pred_hint_en & is_uncond_taken;
  assign pred_hint_vld       = 1'b0;
  assign pred_hint_target_pc = {PC_W{1'b0}};
  assign pred_ras_push       = pred_hint_en & is_call;
  assign pred_ras_pop        = pred_hint_en & is_ret;
  assign pred_ras_push_val   = pred_hint_en ? pc_plus_len : {PC_W{1'b0}};

  // Keep clock/reset/guard plumbing visible to lint without side effects.
  // (pred_cf_kind TRAP/SEQ are already covered by is_uncond_taken == 0.)
  wire unused_ok = cpurst_b & ~clk & (^guard_summary) &
                   (pred_cf_kind == CF_TRAP) & (pred_cf_kind == CF_SEQ);

endmodule
