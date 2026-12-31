// ============================================================================
// ct_nwisa_biq_view.v -- NWISA 81-bit BIQ view packer (P3-C)
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md section 7.1 (frozen 81-bit field/bit
// layout, guard/pred canonicalization A10/OQ-P3-8, cf_kind values).
//
// Packs one canonical NWISA 202-bit logical uop (D4 pkt_luop slot) plus the
// macro-level metadata (isa_meta_ref / cf_kind / bundle_len) and the guard
// prediction hint into the frozen 81-bit NWISA BIQ view.  Does NOT go through
// ct_idu_uop_p2map.v (P2X/P2BX 57/84-bit views remain default-build frozen).
//
// Frozen bit layout (LSB-first):
//   [7:0]   isa_meta_ref
//   [11:8]  cf_kind
//   [43:12] imm            direct signed byte offset (JMP/CALL); 0 otherwise
//   [54:44] src0 desc      {vld[10], idx[9:4], class[3:0]} (indirect/ret)
//   [65:55] dst desc       {vld[10], idx[9:4], class[3:0]} (call r31 intent)
//   [66]    guard_vld      normalized 0 for no-guard/p0
//   [71:67] guard_pred     logical predicate p0..p31 (pred_src.idx low 5)
//   [73:72] pred_hint      bit0 = guard result hint; bit1 = 0 (asserted)
//   [80:73] bundle_len     == MMT/macro_t.inst_len
//
// Observable assertion flags (not part of the 81-bit view):
//   * guard_pred_oor : PREDICATED attr with valid pred_src and idx >= 32
//   * cf_kind_rsvd   : cf_kind outside the frozen NWISA producer set
//   * guard_norm_bad : attrs[PREDICATED]=1 while pred_src_vld=0 (inconsistent)
// ============================================================================
`ifndef UISA_NWISA_PROFILE
`define UISA_NWISA_PROFILE
`endif
`include "uisa_defs.v"

module ct_nwisa_biq_view (
  input  [201:0]     luop,
  input  [7:0]       isa_meta_ref,
  input  [3:0]       cf_kind,
  input  [6:0]       bundle_len,
  input              pred_hint,
  output [80:0]      biq,
  output             guard_pred_oor,
  output             cf_kind_rsvd,
  output             guard_norm_bad
);

localparam [3:0] CF_SEQ         = `UISA_CF_SEQ;
localparam [3:0] CF_JMP         = `UISA_CF_JMP;
localparam [3:0] CF_CALL        = `UISA_CF_CALL;
localparam [3:0] CF_RET         = `UISA_CF_RET;
localparam [3:0] CF_TRAP        = `UISA_CF_TRAP;
localparam [3:0] CF_INDIRECT_BR = `UISA_CF_INDIRECT_BR;

// canonical luop slices
wire [31:0] imm32        = luop[`UISA_LUOP_IMM_LO +: 32];
wire [3:0]  src0_class   = luop[`UISA_LUOP_SRC0_CLASS_HI:`UISA_LUOP_SRC0_CLASS_LO];
wire [5:0]  src0_idx     = luop[`UISA_LUOP_SRC0_IDX_HI:`UISA_LUOP_SRC0_IDX_LO];
wire        src0_vld     = luop[`UISA_LUOP_SRC0_VLD_HI];
wire [3:0]  dst_class    = luop[`UISA_LUOP_DST_CLASS_HI:`UISA_LUOP_DST_CLASS_LO];
wire [5:0]  dst_idx      = luop[`UISA_LUOP_DST_IDX_HI:`UISA_LUOP_DST_IDX_LO];
wire        dst_vld      = luop[`UISA_LUOP_DST_VLD_HI];
wire [3:0]  pred_class   = luop[`UISA_LUOP_PRED_SRC_CLASS_HI:`UISA_LUOP_PRED_SRC_CLASS_LO];
wire [5:0]  pred_idx     = luop[`UISA_LUOP_PRED_SRC_IDX_HI:`UISA_LUOP_PRED_SRC_IDX_LO];
wire        pred_vld     = luop[`UISA_LUOP_PRED_SRC_VLD_HI];
wire        attr_pred    = luop[`UISA_LUOP_ATTRIBUTES_LO + 12];

wire is_direct   = (cf_kind == CF_JMP) || (cf_kind == CF_CALL);
wire is_indirect = (cf_kind == CF_INDIRECT_BR) || (cf_kind == CF_RET);
wire is_call     = (cf_kind == CF_CALL);

wire cf_kind_valid = (cf_kind == CF_SEQ) || (cf_kind == CF_JMP) ||
                     (cf_kind == CF_CALL) || (cf_kind == CF_RET) ||
                     (cf_kind == CF_TRAP) || (cf_kind == CF_INDIRECT_BR);
assign cf_kind_rsvd = ~cf_kind_valid;

wire gvld = attr_pred & pred_vld;
assign guard_pred_oor  = gvld & pred_idx[5];
assign guard_norm_bad  = attr_pred & (~pred_vld);

wire [31:0] imm_o = is_direct ? imm32 : 32'd0;

wire [10:0] src0_o = is_indirect ? {src0_vld, src0_idx, src0_class} : 11'd0;
// call: architectural link intent is INT r31 (INT = RC 0)
wire [10:0] dst_o  = is_call ? {1'b1, 6'd31, 4'd0}
                             : {dst_vld, dst_idx, dst_class};

assign biq = {
  bundle_len,            // [80:73]
  1'b0, pred_hint,       // [73:72] pred_hint[1]=0 (Pass 3 assert)
  pred_idx[4:0],         // [71:67] guard_pred
  gvld,                  // [66]    guard_vld
  dst_o,                 // [65:55] dst desc
  src0_o,                // [54:44] src0 desc
  imm_o,                 // [43:12] imm
  cf_kind,               // [11:8]
  isa_meta_ref           // [7:0]
};

// unused canonical slice: pred_class is not part of the frozen BIQ view
wire _unused = &{1'b0, luop, pred_class};

endmodule
