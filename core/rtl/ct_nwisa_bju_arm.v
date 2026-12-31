// ============================================================================
// ct_nwisa_bju_arm.v -- NWISA BJU target arithmetic + token + CF metadata arm
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md v1.1 §7.2 (frozen byte-domain formulas,
// raw/token exposure, provisional exc_class_fetch, call link metadata,
// guard stub, pcfifo completion writeback), §2.2 (byte PC semantics).
//
// Inputs:
//   biq[80:0]         NWISA BIQ view (§7.1 frozen layout)
//   pcf_rec[]         pcfifo static entry record (§6.2 frozen layout)
//   src0_value[63:0]  full 64-bit rename->RF source value (no truncation)
//   mmu_en            C910 mmu_en (provisional exc class bare vs MMU-on)
//   guard_taken_i     Pass 3 guard stub (integration ties 1'b1; TB override;
//                     Pass 5 replaces with predicate read)
//   trap_present_i    trap_present metadata (from MMT/macro_t; Pass 3 handoff)
//   valid_i           BJU EX2 instruction valid for completion writeback
//   pcfifo_id_i[4:0]  sideband pcfifo_id for cmplt_idx
//
// Pure combinational datapath (no halfword truncation anywhere):
//   direct (JMP/CALL, src0 desc vld=0):
//       target = bundle_pc + sext32(imm[31:0])         (PC_W-bit byte add)
//       range  = carry/borrow out of PC_W bits
//       tgt_raw[63:0] = zero_ext(bundle_pc) + sext32->64(imm)  (full preview)
//   indirect/ret (INDIRECT_BR/RET; JMP/CALL with src0_vld fallback):
//       target = src0_value[PC_W-1:0]; tgt_raw = src0_value[63:0]
//       range/canon evaluated on full 64-bit value by replaceable predicate
//   fallthrough/untaken/SEQ: next_pc = bundle_pc + bundle_len
//   call link: link_vld=(cf_kind==CALL), link_value = bundle_pc+bundle_len
//   taken = (cf_kind in {JMP,CALL,INDIRECT_BR,RET}) ? guard_taken_i : 0
//   next_bundle_pc = taken ? branch_target : fallthrough
//   token: TGT_MISALIGNED (target low2!=0) -> exc_class_fetch=3;
//          TGT_RANGE_CANON -> bare 1 / MMU-on 2 (provisional; Pass 7 final)
//   link_dst: BIQ dst descriptor if vld else constant r31 INT descriptor
//             {vld=1, idx=31, class=INT(0)} = 11'h5F0
//   link_we: reserved = link_vld & guard_taken_i (Pass 5 &= guard_true)
//
// Replaceable predicate: ct_nwisa_bju_tgt_pred (CANON_PRED_MODE).
// Timing note: 40-bit add + compare/predicate in one combinational stage;
// integration registers the pcfifo/BIOQ/src0 inputs at EX1 and the outputs at
// EX2.  Pipelining/registering is allowed by contract §7.2 without semantic
// change.
// ============================================================================

module ct_nwisa_bju_arm #(
  parameter PC_W = 40,
  parameter CANON_PRED_MODE = 0
)(
  // ---- inputs ----
  input  [80:0]              biq,
  input  [PC_W+51-1:0]       pcf_rec,
  input  [63:0]              src0_value,
  input                      mmu_en,
  input                      guard_taken_i,
  input                      trap_present_i,
  input                      valid_i,
  input  [4:0]               pcfifo_id_i,

  // ---- CF result metadata (frozen fields §7.2) ----
  output [PC_W-1:0]          bundle_pc,
  output [6:0]               bundle_len,
  output [PC_W-1:0]          next_bundle_pc,
  output                     taken,
  output [3:0]               cf_kind,
  output                     trap_present,
  output                     guard_vld_o,
  output [4:0]               guard_pred_o,
  output                     bht_pred_o,
  output [24:0]              chk_idx_o,
  output [7:0]               macro_ref_o,
  output [7:0]               isa_meta_ref_o,
  output [10:0]              biq_src0_desc,
  output                     mon_view_consistent,
  output                     link_vld,
  output [10:0]              link_dst,
  output [PC_W-1:0]          link_value,
  output                     link_we,
  output [63:0]              tgt_raw,
  output [7:0]               tgt_impl_width,
  output [63:0]              tgt_hi,
  output                     tgt_ok,
  output                     tgt_misaligned,
  output                     tgt_range_viol,
  output                     tgt_canon_viol,
  output                     mmu_en_o,
  output [5:0]               exc_class_fetch,

  // ---- pcfifo completion writeback hook ----
  output                     cmplt_vld,
  output [4:0]               cmplt_idx,
  output [PC_W-1:0]          cmplt_next_pc,
  output                     cmplt_taken
);

  // ---- CF_KIND encodings (frozen NWISA values) ----
  localparam [3:0] CF_JMP         = 4'd2;
  localparam [3:0] CF_CALL        = 4'd3;
  localparam [3:0] CF_RET         = 4'd4;
  localparam [3:0] CF_INDIRECT_BR = 4'd9;

  localparam [10:0] LINK_DST_R31 = {1'b1, 6'd31, 4'd0};

  // ---- BIQ view fields (§7.1) ----
  wire [3:0]  biq_cf_kind   = biq[11:8];
  wire [31:0] biq_imm       = biq[43:12];
  wire        biq_src0_vld  = biq[54];
  wire [10:0] biq_dst       = biq[65:55];
  wire        biq_dst_vld   = biq[65];
  wire [7:0]  biq_ref        = biq[7:0];
  wire        biq_gvld       = biq[66];
  wire [4:0]  biq_gpred      = biq[71:67];
  wire [1:0]  biq_phint      = biq[73:72];
  // NOTE: §7.1 table prints [80:73] with width 7 and NWISA_BIQ_W=81;
  // bit 73 is pred_hint[1], so the only self-consistent 7-bit slice is
  // [80:74] (contract typo recorded in P3-D-REPORT).
  wire [6:0]  biq_len        = biq[80:74];

  // ---- pcfifo static record fields (§6.2 LSB-first) ----
  wire [PC_W-1:0] pcf_pc  = pcf_rec[PC_W-1:0];
  wire [6:0]      pcf_len = pcf_rec[PC_W+6:PC_W];
  wire [3:0]      pcf_cfk = pcf_rec[PC_W+10:PC_W+7];
  wire            pcf_gvld  = pcf_rec[PC_W+11];
  wire [4:0]      pcf_gpred = pcf_rec[PC_W+16:PC_W+12];
  wire            pcf_bht   = pcf_rec[PC_W+17];
  wire [24:0]     pcf_chk   = pcf_rec[PC_W+42:PC_W+18];
  wire [7:0]      pcf_ref   = pcf_rec[PC_W+50:PC_W+43];

  // ---- CF classification ----
  wire is_jmp_call = (biq_cf_kind == CF_JMP) || (biq_cf_kind == CF_CALL);
  wire is_ret_ind  = (biq_cf_kind == CF_RET) || (biq_cf_kind == CF_INDIRECT_BR);
  wire is_direct   = is_jmp_call && !biq_src0_vld;
  wire is_indirect = is_ret_ind || (is_jmp_call && biq_src0_vld);
  wire is_cf       = is_direct || is_indirect;

  // ---- byte-domain target math (no halfword truncation) ----
  // Direct: bundle_pc + sext32(imm), full PC_W-bit byte add.
  wire [PC_W:0] direct_sum_pw1 =
      {1'b0, pcf_pc} + {{(PC_W+1-32){biq_imm[31]}}, biq_imm};
  wire [PC_W-1:0] direct_target = direct_sum_pw1[PC_W-1:0];
  wire            direct_overflow = direct_sum_pw1[PC_W];

  // Indirect/ret: full 64-bit src0 captured.
  wire [PC_W-1:0] indirect_target = src0_value[PC_W-1:0];

  // Fallthrough / untaken / SEQ: bundle_pc + bundle_len (byte add, PC_W bits).
  wire [PC_W-1:0] fallthrough_pc =
      pcf_pc + {{(PC_W-7){1'b0}}, pcf_len};

  // Target candidate selected by CF class (fallthrough for no-CF).
  wire [PC_W-1:0] target_pc = is_direct   ? direct_target
                            : is_indirect ? indirect_target
                            : fallthrough_pc;

  // Wide raw preview (§7.2): direct = zero_ext(pc)+sext32->64(imm);
  // indirect = src0[63:0]; no-CF = zero-extended fallthrough.
  wire [63:0] direct_raw64 =
      {{(64-PC_W){1'b0}}, pcf_pc} + {{32{biq_imm[31]}}, biq_imm};
  wire [63:0] no_cf_raw64 = {{(64-PC_W){1'b0}}, fallthrough_pc};
  wire [63:0] tgt_raw_w = is_direct   ? direct_raw64
                        : is_indirect ? src0_value
                        : no_cf_raw64;

  // High-part mask [63:PC_W] (zero-padded in the low positions).
  reg [63:0] tgt_hi_w;
  integer hb;
  always @(*) begin
    tgt_hi_w = 64'b0;
    for (hb = PC_W; hb < 64; hb = hb + 1) begin
      tgt_hi_w[hb] = tgt_raw_w[hb];
    end
  end

  // Replaceable range/canonical predicate.
  wire pred_range_viol;
  wire pred_canon_viol;
  ct_nwisa_bju_tgt_pred #(
    .PC_W       (PC_W),
    .CANON_MODE (CANON_PRED_MODE)
  ) u_tgt_pred (
    .is_direct       (is_direct),
    .is_indirect     (is_indirect),
    .tgt_raw         (tgt_raw_w),
    .direct_overflow (direct_overflow),
    .target_pc       (target_pc),
    .tgt_range_viol  (pred_range_viol),
    .tgt_canon_viol  (pred_canon_viol)
  );

  // ---- taken / next_bundle_pc / tokens ----
  wire taken_w = is_cf ? guard_taken_i : 1'b0;
  wire [PC_W-1:0] next_pc_w = taken_w ? target_pc : fallthrough_pc;
  wire misaligned_w = (target_pc[1:0] != 2'b00);
  wire token_range_canon = pred_range_viol | pred_canon_viol;
  wire ok_w = ~(misaligned_w | pred_range_viol | pred_canon_viol);

  wire [5:0] exc_class_w = misaligned_w ? 6'd3
                         : token_range_canon
                           ? (mmu_en ? 6'd2 : 6'd1)
                           : 6'd0;

  // ---- call link metadata ----
  wire link_vld_w  = (biq_cf_kind == CF_CALL);
  wire [PC_W-1:0] link_value_w = fallthrough_pc;
  wire [10:0] link_dst_w = link_vld_w
                         ? (biq_dst_vld ? biq_dst : LINK_DST_R31)
                         : 11'b0;
  wire link_we_w = link_vld_w & guard_taken_i;

  // ---- outputs ----
  assign bundle_pc        = pcf_pc;
  assign bundle_len       = pcf_len;
  assign next_bundle_pc   = next_pc_w;
  assign taken            = taken_w;
  assign cf_kind          = pcf_cfk;
  assign trap_present     = trap_present_i;
  assign guard_vld_o      = pcf_gvld;
  assign guard_pred_o     = pcf_gpred;
  assign bht_pred_o       = pcf_bht;
  assign chk_idx_o        = pcf_chk;
  assign macro_ref_o      = pcf_ref;
  assign isa_meta_ref_o   = biq_ref;
  assign biq_src0_desc    = biq[54:44];
  assign mon_view_consistent = (biq_len == pcf_len) &&
                               (biq_cf_kind == pcf_cfk) &&
                               (biq_gvld == pcf_gvld) &&
                               (biq_gpred == pcf_gpred) &&
                               (biq_phint[0] == pcf_bht) &&
                               (biq_phint[1] == 1'b0) &&
                               (biq_ref == pcf_ref);
  assign link_vld         = link_vld_w;
  assign link_dst         = link_dst_w;
  assign link_value       = link_value_w;
  assign link_we          = link_we_w;
  assign tgt_raw          = tgt_raw_w;
  assign tgt_impl_width   = PC_W[7:0];
  assign tgt_hi           = tgt_hi_w;
  assign tgt_ok           = ok_w;
  assign tgt_misaligned   = misaligned_w;
  assign tgt_range_viol   = pred_range_viol;
  assign tgt_canon_viol   = pred_canon_viol;
  assign mmu_en_o         = mmu_en;
  assign exc_class_fetch  = exc_class_w;

  assign cmplt_vld        = valid_i;
  assign cmplt_idx        = pcfifo_id_i;
  assign cmplt_next_pc    = next_pc_w;
  assign cmplt_taken      = taken_w;

  // unused BIQ/pcfifo bits are intentionally not consumed in Pass 3:
  // guard_vld/guard_pred/pred_hint/bht_pred/chk_idx/macro_ref/isa_meta_ref/
  // biq bundle_len are verified by the environment bound assertions (TB and
  // integration).  cf_kind output comes from pcfifo; classification uses BIQ.
  // biq_cf_kind and pcf_cfk are asserted equal by the environment.

endmodule
