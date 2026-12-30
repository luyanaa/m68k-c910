// ct_idu_uop_p3det.v -- pipe3 cutover divergence detector + counters.
// Ports frozen in core/rtl/INTEGRATION4-CONTRACT.md §5.
// Verification-only module; compares legacy / uop / final buses during
// issue strobe (issue_vld & ~flush) and accumulates per-field mismatch items.
// Counts (contract §5):
//   compare_count   = issue-vld & ~flush cycles
//   error_count     = accumulated unequal/X comparison items (per field)
//   type_viol_count = issue-vld & ~flush cycles with type_viol == 1
//   masked_count    = 0 (pipe3 has no SC mask)
// Flush masks comparison combinationally; counters reset only on cpurst_b.
// X check covers all 33 bus inputs using case-inequality/reduction-xor.
// FINAL line: UISA_P2CDET FINAL pipe=3 compares=<n> errors=<n> type_viol=<n> masked=<n>

module ct_idu_uop_p3det(
  input         clk,
  input         cpurst_b,
  input         flush,
  input         issue_vld,
  input         legacy_atomic,
  input         uop_atomic,
  input         final_atomic,
  input         legacy_sign_extend,
  input         uop_sign_extend,
  input         final_sign_extend,
  input  [1:0]  legacy_inst_type,
  input  [1:0]  uop_inst_type,
  input  [1:0]  final_inst_type,
  input  [1:0]  legacy_inst_size,
  input  [1:0]  uop_inst_size,
  input  [1:0]  final_inst_size,
  input         legacy_inst_fls,
  input         uop_inst_fls,
  input         final_inst_fls,
  input         legacy_lsfifo,
  input         uop_lsfifo,
  input         final_lsfifo,
  input         legacy_off_0_extend,
  input         uop_off_0_extend,
  input         final_off_0_extend,
  input         legacy_inst_ldr,
  input         uop_inst_ldr,
  input         final_inst_ldr,
  input  [11:0] legacy_offset,
  input  [11:0] uop_offset,
  input  [11:0] final_offset,
  input  [12:0] legacy_offset_plus,
  input  [12:0] uop_offset_plus,
  input  [12:0] final_offset_plus,
  input  [3:0]  legacy_shift,
  input  [3:0]  uop_shift,
  input  [3:0]  final_shift,
  input         type_viol,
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

wire x_atomic       = (^{final_atomic, uop_atomic, legacy_atomic} === 1'bx);
wire x_sign_extend  = (^{final_sign_extend, uop_sign_extend, legacy_sign_extend} === 1'bx);
wire x_inst_type    = (^{final_inst_type, uop_inst_type, legacy_inst_type} === 1'bx);
wire x_inst_size    = (^{final_inst_size, uop_inst_size, legacy_inst_size} === 1'bx);
wire x_inst_fls     = (^{final_inst_fls, uop_inst_fls, legacy_inst_fls} === 1'bx);
wire x_lsfifo       = (^{final_lsfifo, uop_lsfifo, legacy_lsfifo} === 1'bx);
wire x_off_0_extend = (^{final_off_0_extend, uop_off_0_extend, legacy_off_0_extend} === 1'bx);
wire x_inst_ldr     = (^{final_inst_ldr, uop_inst_ldr, legacy_inst_ldr} === 1'bx);
wire x_offset       = (^{final_offset, uop_offset, legacy_offset} === 1'bx);
wire x_offset_plus  = (^{final_offset_plus, uop_offset_plus, legacy_offset_plus} === 1'bx);
wire x_shift        = (^{final_shift, uop_shift, legacy_shift} === 1'bx);
wire x_type_viol    = (type_viol === 1'bx);

wire err_atomic = cmp_en & ((final_atomic !== legacy_atomic) |
                            (uop_atomic !== legacy_atomic) | x_atomic);
wire err_sign_extend = cmp_en & ((final_sign_extend !== legacy_sign_extend) |
                                 (uop_sign_extend !== legacy_sign_extend) | x_sign_extend);
wire err_inst_type = cmp_en & ((final_inst_type !== legacy_inst_type) |
                               (uop_inst_type !== legacy_inst_type) | x_inst_type);
wire err_inst_size = cmp_en & ((final_inst_size !== legacy_inst_size) |
                               (uop_inst_size !== legacy_inst_size) | x_inst_size);
wire err_inst_fls = cmp_en & ((final_inst_fls !== legacy_inst_fls) |
                              (uop_inst_fls !== legacy_inst_fls) | x_inst_fls);
wire err_lsfifo = cmp_en & ((final_lsfifo !== legacy_lsfifo) |
                            (uop_lsfifo !== legacy_lsfifo) | x_lsfifo);
wire err_off_0_extend = cmp_en & ((final_off_0_extend !== legacy_off_0_extend) |
                                  (uop_off_0_extend !== legacy_off_0_extend) | x_off_0_extend);
wire err_inst_ldr = cmp_en & ((final_inst_ldr !== legacy_inst_ldr) |
                              (uop_inst_ldr !== legacy_inst_ldr) | x_inst_ldr);
wire err_offset = cmp_en & ((final_offset !== legacy_offset) |
                            (uop_offset !== legacy_offset) | x_offset);
wire err_offset_plus = cmp_en & ((final_offset_plus !== legacy_offset_plus) |
                                 (uop_offset_plus !== legacy_offset_plus) | x_offset_plus);
wire err_shift = cmp_en & ((final_shift !== legacy_shift) |
                           (uop_shift !== legacy_shift) | x_shift);
wire err_tv = cmp_en & x_type_viol;

wire [4:0] err_items = {4'b0, err_atomic} + {4'b0, err_sign_extend} +
                       {4'b0, err_inst_type} + {4'b0, err_inst_size} +
                       {4'b0, err_inst_fls} + {4'b0, err_lsfifo} +
                       {4'b0, err_off_0_extend} + {4'b0, err_inst_ldr} +
                       {4'b0, err_offset} + {4'b0, err_offset_plus} +
                       {4'b0, err_shift} + {4'b0, err_tv};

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
      if (type_viol === 1'b1)
        cnt_type <= cnt_type + 32'b1;
      if (err_items != 5'b0 && cnt_err < 32'd64)
        $display("UISA_P2CDET VIOLATION pipe=3 cycle=%0d items=%0d tv=%b", cyc, err_items, type_viol);
    end
  end
end

assign compare_count   = cnt_cmp;
assign error_count     = cnt_err;
assign type_viol_count = cnt_type;
assign masked_count    = cnt_mask;

final begin
  $display("UISA_P2CDET FINAL pipe=3 compares=%0d errors=%0d type_viol=%0d masked=%0d",
           cnt_cmp, cnt_err, cnt_type, cnt_mask);
end

endmodule
