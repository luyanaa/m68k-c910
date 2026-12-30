// ct_idu_uop_p4det.v -- pipe4 cutover divergence detector + counters.
// Ports frozen in core/rtl/INTEGRATION4-CONTRACT.md §5.
// Verification-only module; compares legacy / uop / final buses during
// issue strobe (issue_vld & ~flush) and accumulates per-field mismatch items.
//
// SC mask (contract §4-1/§8): predicate derived internally from dedicated
// legacy-domain inputs:
//   sc_hit = (legacy_atomic_pred === 1'b1) && (legacy_inst_type_pred === 2'b01)
// Masked fields: fence_mode, icc, inst_mode.
//   * On sc_hit cycles, inequality comparison is skipped for the 3 masked
//     fields; X check still covers them; masked_count increments by 3.
//   * SC switch guard is a permanent assertion (independent of cmp_en):
//     on sc_hit cycles final masked fields MUST equal legacy masked fields,
//     any violation counts as error items.
//   * Outside sc_hit all 18 fields are compared in full (near-miss proof).
//
// Counts (contract §5):
//   compare_count   = issue-vld & ~flush cycles
//   error_count     = accumulated unequal/X/guard error items (per field)
//   type_viol_count = issue-vld & ~flush cycles with type_viol == 1
//   masked_count    = 3 per sc_hit compare cycle, else 0
// Flush masks comparison combinationally; counters reset only on cpurst_b.
// FINAL line: UISA_P2CDET FINAL pipe=4 compares=<n> errors=<n> type_viol=<n> masked=<n>

module ct_idu_uop_p4det(
  input         clk,
  input         cpurst_b,
  input         flush,
  input         issue_vld,
  input         legacy_atomic,
  input         uop_atomic,
  input         final_atomic,
  input         legacy_st,
  input         uop_st,
  input         final_st,
  input  [1:0]  legacy_inst_type,
  input  [1:0]  uop_inst_type,
  input  [1:0]  final_inst_type,
  input  [1:0]  legacy_inst_size,
  input  [1:0]  uop_inst_size,
  input  [1:0]  final_inst_size,
  input  [3:0]  legacy_fence_mode,
  input  [3:0]  uop_fence_mode,
  input  [3:0]  final_fence_mode,
  input         legacy_icc,
  input         uop_icc,
  input         final_icc,
  input         legacy_inst_flush,
  input         uop_inst_flush,
  input         final_inst_flush,
  input  [1:0]  legacy_inst_mode,
  input  [1:0]  uop_inst_mode,
  input  [1:0]  final_inst_mode,
  input         legacy_inst_share,
  input         uop_inst_share,
  input         final_inst_share,
  input         legacy_mmu_req,
  input         uop_mmu_req,
  input         final_mmu_req,
  input         legacy_inst_fls,
  input         uop_inst_fls,
  input         final_inst_fls,
  input         legacy_inst_str,
  input         uop_inst_str,
  input         final_inst_str,
  input         legacy_lsfifo,
  input         uop_lsfifo,
  input         final_lsfifo,
  input         legacy_off_0_extend,
  input         uop_off_0_extend,
  input         final_off_0_extend,
  input  [11:0] legacy_offset,
  input  [11:0] uop_offset,
  input  [11:0] final_offset,
  input  [12:0] legacy_offset_plus,
  input  [12:0] uop_offset_plus,
  input  [12:0] final_offset_plus,
  input  [3:0]  legacy_shift,
  input  [3:0]  uop_shift,
  input  [3:0]  final_shift,
  input         legacy_sync_fence,
  input         uop_sync_fence,
  input         final_sync_fence,
  input         type_viol,
  input         legacy_atomic_pred,
  input  [1:0]  legacy_inst_type_pred,
  output [31:0] compare_count,
  output [31:0] error_count,
  output [31:0] type_viol_count,
  output [31:0] masked_count
);

reg [31:0] cnt_cmp;
reg [31:0] cnt_err;
reg [31:0] cnt_type;
reg [31:0] cnt_mask;
reg [63:0] cyc;

wire cmp_en = issue_vld & ~flush;
wire sc_hit = (legacy_atomic_pred === 1'b1) &&
              (legacy_inst_type_pred === 2'b01);

// ---- X checks cover ALL bus entries including masked fields ----
wire x_atomic       = (^{final_atomic, uop_atomic, legacy_atomic} === 1'bx);
wire x_st           = (^{final_st, uop_st, legacy_st} === 1'bx);
wire x_inst_type    = (^{final_inst_type, uop_inst_type, legacy_inst_type} === 1'bx);
wire x_inst_size    = (^{final_inst_size, uop_inst_size, legacy_inst_size} === 1'bx);
wire x_fence_mode   = (^{final_fence_mode, uop_fence_mode, legacy_fence_mode} === 1'bx);
wire x_icc          = (^{final_icc, uop_icc, legacy_icc} === 1'bx);
wire x_inst_flush   = (^{final_inst_flush, uop_inst_flush, legacy_inst_flush} === 1'bx);
wire x_inst_mode    = (^{final_inst_mode, uop_inst_mode, legacy_inst_mode} === 1'bx);
wire x_inst_share   = (^{final_inst_share, uop_inst_share, legacy_inst_share} === 1'bx);
wire x_mmu_req      = (^{final_mmu_req, uop_mmu_req, legacy_mmu_req} === 1'bx);
wire x_inst_fls     = (^{final_inst_fls, uop_inst_fls, legacy_inst_fls} === 1'bx);
wire x_inst_str     = (^{final_inst_str, uop_inst_str, legacy_inst_str} === 1'bx);
wire x_lsfifo       = (^{final_lsfifo, uop_lsfifo, legacy_lsfifo} === 1'bx);
wire x_off_0_extend = (^{final_off_0_extend, uop_off_0_extend, legacy_off_0_extend} === 1'bx);
wire x_offset       = (^{final_offset, uop_offset, legacy_offset} === 1'bx);
wire x_offset_plus  = (^{final_offset_plus, uop_offset_plus, legacy_offset_plus} === 1'bx);
wire x_shift        = (^{final_shift, uop_shift, legacy_shift} === 1'bx);
wire x_sync_fence   = (^{final_sync_fence, uop_sync_fence, legacy_sync_fence} === 1'bx);
wire x_type_viol    = (type_viol === 1'bx);

// ---- unmasked field comparison items ----
wire err_atomic = cmp_en & ((final_atomic !== legacy_atomic) |
                            (uop_atomic !== legacy_atomic) | x_atomic);
wire err_st = cmp_en & ((final_st !== legacy_st) |
                        (uop_st !== legacy_st) | x_st);
wire err_inst_type = cmp_en & ((final_inst_type !== legacy_inst_type) |
                               (uop_inst_type !== legacy_inst_type) | x_inst_type);
wire err_inst_size = cmp_en & ((final_inst_size !== legacy_inst_size) |
                               (uop_inst_size !== legacy_inst_size) | x_inst_size);
wire err_inst_flush = cmp_en & ((final_inst_flush !== legacy_inst_flush) |
                                (uop_inst_flush !== legacy_inst_flush) | x_inst_flush);
wire err_inst_share = cmp_en & ((final_inst_share !== legacy_inst_share) |
                                (uop_inst_share !== legacy_inst_share) | x_inst_share);
wire err_mmu_req = cmp_en & ((final_mmu_req !== legacy_mmu_req) |
                             (uop_mmu_req !== legacy_mmu_req) | x_mmu_req);
wire err_inst_fls = cmp_en & ((final_inst_fls !== legacy_inst_fls) |
                              (uop_inst_fls !== legacy_inst_fls) | x_inst_fls);
wire err_inst_str = cmp_en & ((final_inst_str !== legacy_inst_str) |
                              (uop_inst_str !== legacy_inst_str) | x_inst_str);
wire err_lsfifo = cmp_en & ((final_lsfifo !== legacy_lsfifo) |
                            (uop_lsfifo !== legacy_lsfifo) | x_lsfifo);
wire err_off_0_extend = cmp_en & ((final_off_0_extend !== legacy_off_0_extend) |
                                  (uop_off_0_extend !== legacy_off_0_extend) | x_off_0_extend);
wire err_offset = cmp_en & ((final_offset !== legacy_offset) |
                            (uop_offset !== legacy_offset) | x_offset);
wire err_offset_plus = cmp_en & ((final_offset_plus !== legacy_offset_plus) |
                                 (uop_offset_plus !== legacy_offset_plus) | x_offset_plus);
wire err_shift = cmp_en & ((final_shift !== legacy_shift) |
                           (uop_shift !== legacy_shift) | x_shift);
wire err_sync_fence = cmp_en & ((final_sync_fence !== legacy_sync_fence) |
                                (uop_sync_fence !== legacy_sync_fence) | x_sync_fence);

// ---- SC masked fields: fence_mode / icc / inst_mode ----
// Masked compare excludes uop/final inequality only; X and the permanent
// final==legacy switch guard still flag error items.
wire guard_fence_mode = sc_hit & (final_fence_mode !== legacy_fence_mode) &
                        ~(cmp_en & x_fence_mode);
wire err_fence_mode = sc_hit ? ((cmp_en & x_fence_mode) | guard_fence_mode)
                             : (cmp_en & ((final_fence_mode !== legacy_fence_mode) |
                                          (uop_fence_mode !== legacy_fence_mode) | x_fence_mode));

wire guard_icc = sc_hit & (final_icc !== legacy_icc) & ~(cmp_en & x_icc);
wire err_icc = sc_hit ? ((cmp_en & x_icc) | guard_icc)
                      : (cmp_en & ((final_icc !== legacy_icc) |
                                   (uop_icc !== legacy_icc) | x_icc));

wire guard_inst_mode = sc_hit & (final_inst_mode !== legacy_inst_mode) &
                       ~(cmp_en & x_inst_mode);
wire err_inst_mode = sc_hit ? ((cmp_en & x_inst_mode) | guard_inst_mode)
                            : (cmp_en & ((final_inst_mode !== legacy_inst_mode) |
                                         (uop_inst_mode !== legacy_inst_mode) | x_inst_mode));

wire err_tv = cmp_en & x_type_viol;

wire [4:0] err_items = {4'b0, err_atomic} + {4'b0, err_st} +
                       {4'b0, err_inst_type} + {4'b0, err_inst_size} +
                       {4'b0, err_fence_mode} + {4'b0, err_icc} +
                       {4'b0, err_inst_flush} + {4'b0, err_inst_mode} +
                       {4'b0, err_inst_share} + {4'b0, err_mmu_req} +
                       {4'b0, err_inst_fls} + {4'b0, err_inst_str} +
                       {4'b0, err_lsfifo} + {4'b0, err_off_0_extend} +
                       {4'b0, err_offset} + {4'b0, err_offset_plus} +
                       {4'b0, err_shift} + {4'b0, err_sync_fence} +
                       {4'b0, err_tv};

wire [1:0] mask_items = (cmp_en && sc_hit) ? 2'd3 : 2'd0;

always @(posedge clk or negedge cpurst_b) begin
  if (!cpurst_b) begin
    cnt_cmp  <= 32'b0;
    cnt_err  <= 32'b0;
    cnt_type <= 32'b0;
    cnt_mask <= 32'b0;
    cyc      <= 64'b0;
  end
  else begin
    cyc <= cyc + 64'b1;
    cnt_err <= cnt_err + {27'b0, err_items};
    if (cmp_en) begin
      cnt_cmp <= cnt_cmp + 32'b1;
      cnt_mask <= cnt_mask + {30'b0, mask_items};
      if (type_viol === 1'b1)
        cnt_type <= cnt_type + 32'b1;
      if (err_items != 5'b0 && cnt_err < 32'd64)
        $display("UISA_P2CDET VIOLATION pipe=4 cycle=%0d items=%0d sc=%b tv=%b",
                 cyc, err_items, sc_hit, type_viol);
    end
    else if (err_items != 5'b0 && cnt_err < 32'd64) begin
      $display("UISA_P2CDET VIOLATION pipe=4 cycle=%0d items=%0d sc_guard=%b",
               cyc, err_items, sc_hit);
    end
  end
end

assign compare_count   = cnt_cmp;
assign error_count     = cnt_err;
assign type_viol_count = cnt_type;
assign masked_count    = cnt_mask;

final begin
  $display("UISA_P2CDET FINAL pipe=4 compares=%0d errors=%0d type_viol=%0d masked=%0d",
           cnt_cmp, cnt_err, cnt_type, cnt_mask);
end

endmodule
