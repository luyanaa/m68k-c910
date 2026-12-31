// ============================================================================
// ct_nwisa_bju_tgt_pred.v -- replaceable NWISA BJU target range/canonical
//                             predicate (Pass 3 provisional table)
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md v1.1 §7.2 + P3-A-NOTES I-10/I-23.
// Pass 3 freezes the raw exposure and token classification; it must NOT
// hard-code the final Pass-7 canonical bit rules / cause / CSR mapping.
// This module is the single replaceable predicate point:
//   * CANON_MODE = 0 (v1 provisional): for indirect/ret, high bits
//     [63:PC_W] must be a legal zero-extension (all 0) or sign-extension
//     (all equal to target_pc[PC_W-1]).
//   * CANON_MODE = 1 (strict sign-extension alternative, used by the
//     fault-token TB to demonstrate table replacement): high bits must be
//     all equal to target_pc[PC_W-1].
// Pass 7 replaces this table/module (same interface) with the jointly frozen
// Sv39/Sv48 rule; ct_nwisa_bju_arm and its ports stay unchanged.
//
// Direct targets: range_viol = carry/borrow out of PC_W-bit width
// (passed in as direct_overflow by the arm); canon_viol = 0.
// Indirect/ret targets: range_viol = any high bit [63:PC_W] nonzero
// ("exceeds implementation width"); canon_viol = !legal extension.
// ============================================================================

module ct_nwisa_bju_tgt_pred #(
  parameter PC_W = 40,
  parameter CANON_MODE = 0
)(
  input              is_direct,
  input              is_indirect,
  input  [63:0]      tgt_raw,
  input              direct_overflow,
  input  [PC_W-1:0]  target_pc,
  output             tgt_range_viol,
  output             tgt_canon_viol
);

  reg hi_nonzero;
  reg hi_all_one;
  reg canon_legal;
  integer k;

  always @(*) begin
    hi_nonzero = 1'b0;
    hi_all_one = 1'b1;
    for (k = PC_W; k < 64; k = k + 1) begin
      if (tgt_raw[k])
        hi_nonzero = 1'b1;
      else
        hi_all_one = 1'b0;
    end
    if (PC_W >= 64) begin
      // no high bits exist: canonical is vacuously legal
      canon_legal = 1'b1;
    end else if (CANON_MODE == 0) begin
      // zero-extension always legal; sign-extension legal only when the
      // signal top bit is 1 (all-ones extension).
      canon_legal = (~hi_nonzero) | (hi_all_one & target_pc[PC_W-1]);
    end else begin
      // strict sign-extension: every high bit equals target top bit
      canon_legal = hi_all_one ? target_pc[PC_W-1]
                               : ((~hi_nonzero) & ~target_pc[PC_W-1]);
    end
  end

  assign tgt_range_viol = is_direct ? direct_overflow
                       : is_indirect ? hi_nonzero
                       : 1'b0;
  assign tgt_canon_viol = is_indirect ? ~canon_legal : 1'b0;

endmodule
