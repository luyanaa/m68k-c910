// ============================================================================
// ct_nwisa_sideband.v -- NWISA per-uop sideband assembly at the ID boundary
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md section 3.3 (frozen 26-bit per-uop
// sideband layout and source fields), section 5.1 (ID->IR 4-slot sideband,
// D4 egress packet -> ID boundary assembly), section 7.1 (pcfifo_vld/id
// final value at ID->IR write).
//
// Combines the D4 egress packet (pkt_luop 4x202, pkt_macro_t 4x49,
// pkt_slot_vld) with the CF pcfifo create result (pcfifo_vld/pcfifo_id, final
// at macro formation before the first uop is emitted, per ADJ 6.3-1) into the
// frozen 26-bit sideband (LSB-first):
//   [7:0]   isa_meta_ref   <- macro_t.isa_meta_ref
//   [13:8]  group_seq      <- luop.group_seq
//   [14]    first          <- luop.first
//   [15]    last           <- luop.last
//   [19:16] fault_slot     <- luop.fault_slot
//   [20]    pcfifo_vld     <- pcfifo create (this macro has a CF entry)
//   [25:21] pcfifo_id      <- pcfifo create_idx[4:0] (final, never rewritten)
// ============================================================================
`ifndef UISA_NWISA_PROFILE
`define UISA_NWISA_PROFILE
`endif
`include "uisa_defs.v"

module ct_nwisa_sb_assemble (
  input  [3:0]          pkt_slot_vld,
  input  [4*202-1:0]    pkt_luop,
  input  [4*49-1:0]     pkt_macro_t,
  input  [3:0]          pcfifo_vld,
  input  [4*5-1:0]      pcfifo_id,
  output [4*26-1:0]     nwisa_sb,
  output [3:0]          nwisa_sb_vld
);

genvar gi;
generate
  for (gi = 0; gi < 4; gi = gi + 1) begin : g_sb
    wire [201:0] lu  = pkt_luop[gi*202 +: 202];
    wire [48:0]  mt  = pkt_macro_t[gi*49 +: 49];
    wire [7:0]   sb_ref = mt[`UISA_MACRO_ISA_META_REF];
    wire [5:0]   gsq = lu[`UISA_LUOP_GROUP_SEQ_HI:`UISA_LUOP_GROUP_SEQ_LO];
    wire         fst = lu[`UISA_LUOP_FIRST_HI];
    wire         lst = lu[`UISA_LUOP_LAST_HI];
    wire [3:0]   fsl = lu[`UISA_LUOP_FAULT_SLOT_HI:`UISA_LUOP_FAULT_SLOT_LO];
    wire         pv  = pcfifo_vld[gi];
    wire [4:0]   pid = pcfifo_id[gi*5 +: 5];
    assign nwisa_sb[gi*26 +: 26] = {pid, pv, fsl, lst, fst, gsq, sb_ref};
    // consume remaining fields (not part of the frozen 26-bit sideband)
    wire _unused_lu = &{1'b0, lu};
    wire _unused_mt = &{1'b0, mt};
  end
endgenerate

assign nwisa_sb_vld = pkt_slot_vld;

endmodule
