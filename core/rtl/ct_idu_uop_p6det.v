// ct_idu_uop_p6det.v -- pipe6 cutover divergence detector + counters.
// Ports frozen in core/rtl/INTEGRATION5-CONTRACT.md §5.2.
// Verification-only module; compares legacy / uop / final buses during
// issue strobe (issue_vld & ~flush) and accumulates per-field mismatch items.
// 8 compared fields (INTEGRATION5 §1.1): eu_sel, func, imm0, inst_type,
// oper_size, ready_stage, vimm, vm_bit. No masked fields.
//
// Counts (contract §5.2):
//   compare_count   = issue-vld & ~flush cycles
//   error_count     = accumulated unequal/X comparison items (per field + tv X)
//   type_viol_count = issue-vld & ~flush cycles with type_viol == 1
// Flush masks comparison combinationally; counters reset only on cpurst_b.
// X check covers all 3 buses (including legacy/uop/final) and type_viol.
// FINAL line: UISA_P2DDET FINAL pipe=6 compares=<n> errors=<n> type_viol=<n>

module ct_idu_uop_p6det(
  input         clk,
  input         cpurst_b,
  input         flush,
  input         issue_vld,
  input  [11:0] legacy_eu_sel,
  input  [11:0] uop_eu_sel,
  input  [11:0] final_eu_sel,
  input  [19:0] legacy_func,
  input  [19:0] uop_func,
  input  [19:0] final_func,
  input  [2:0]  legacy_imm0,
  input  [2:0]  uop_imm0,
  input  [2:0]  final_imm0,
  input  [5:0]  legacy_inst_type,
  input  [5:0]  uop_inst_type,
  input  [5:0]  final_inst_type,
  input  [2:0]  legacy_oper_size,
  input  [2:0]  uop_oper_size,
  input  [2:0]  final_oper_size,
  input  [2:0]  legacy_ready_stage,
  input  [2:0]  uop_ready_stage,
  input  [2:0]  final_ready_stage,
  input  [4:0]  legacy_vimm,
  input  [4:0]  uop_vimm,
  input  [4:0]  final_vimm,
  input         legacy_vm_bit,
  input         uop_vm_bit,
  input         final_vm_bit,
  input         type_viol,
  output [31:0] compare_count,
  output [31:0] error_count,
  output [31:0] type_viol_count
);

reg [31:0] cnt_cmp;
reg [31:0] cnt_err;
reg [31:0] cnt_type;
reg [63:0] cyc;

wire cmp_en = issue_vld & ~flush;

wire x_eu_sel      = (^{final_eu_sel, uop_eu_sel, legacy_eu_sel} === 1'bx);
wire x_func        = (^{final_func, uop_func, legacy_func} === 1'bx);
wire x_imm0        = (^{final_imm0, uop_imm0, legacy_imm0} === 1'bx);
wire x_inst_type   = (^{final_inst_type, uop_inst_type, legacy_inst_type} === 1'bx);
wire x_oper_size   = (^{final_oper_size, uop_oper_size, legacy_oper_size} === 1'bx);
wire x_ready_stage = (^{final_ready_stage, uop_ready_stage, legacy_ready_stage} === 1'bx);
wire x_vimm        = (^{final_vimm, uop_vimm, legacy_vimm} === 1'bx);
wire x_vm_bit      = (^{final_vm_bit, uop_vm_bit, legacy_vm_bit} === 1'bx);
wire x_type_viol   = (type_viol === 1'bx);

wire err_eu_sel = cmp_en & ((final_eu_sel !== legacy_eu_sel) |
                            (uop_eu_sel !== legacy_eu_sel) | x_eu_sel);
wire err_func = cmp_en & ((final_func !== legacy_func) |
                          (uop_func !== legacy_func) | x_func);
wire err_imm0 = cmp_en & ((final_imm0 !== legacy_imm0) |
                          (uop_imm0 !== legacy_imm0) | x_imm0);
wire err_inst_type = cmp_en & ((final_inst_type !== legacy_inst_type) |
                               (uop_inst_type !== legacy_inst_type) | x_inst_type);
wire err_oper_size = cmp_en & ((final_oper_size !== legacy_oper_size) |
                               (uop_oper_size !== legacy_oper_size) | x_oper_size);
wire err_ready_stage = cmp_en & ((final_ready_stage !== legacy_ready_stage) |
                                 (uop_ready_stage !== legacy_ready_stage) | x_ready_stage);
wire err_vimm = cmp_en & ((final_vimm !== legacy_vimm) |
                          (uop_vimm !== legacy_vimm) | x_vimm);
wire err_vm_bit = cmp_en & ((final_vm_bit !== legacy_vm_bit) |
                            (uop_vm_bit !== legacy_vm_bit) | x_vm_bit);
wire err_tv = cmp_en & x_type_viol;

wire [3:0] err_items = {3'b0, err_eu_sel} + {3'b0, err_func} +
                       {3'b0, err_imm0} + {3'b0, err_inst_type} +
                       {3'b0, err_oper_size} + {3'b0, err_ready_stage} +
                       {3'b0, err_vimm} + {3'b0, err_vm_bit} + {3'b0, err_tv};

always @(posedge clk or negedge cpurst_b) begin
  if (!cpurst_b) begin
    cnt_cmp  <= 32'b0;
    cnt_err  <= 32'b0;
    cnt_type <= 32'b0;
    cyc      <= 64'b0;
  end
  else begin
    cyc <= cyc + 64'b1;
    cnt_err <= cnt_err + {28'b0, err_items};
    if (cmp_en) begin
      cnt_cmp <= cnt_cmp + 32'b1;
      if (type_viol === 1'b1)
        cnt_type <= cnt_type + 32'b1;
      if (err_items != 4'b0 && cnt_err < 32'd64)
        $display("UISA_P2DDET VIOLATION pipe=6 cycle=%0d items=%0d tv=%b",
                 cyc, err_items, type_viol);
    end
  end
end

assign compare_count   = cnt_cmp;
assign error_count     = cnt_err;
assign type_viol_count = cnt_type;

final begin
  $display("UISA_P2DDET FINAL pipe=6 compares=%0d errors=%0d type_viol=%0d",
           cnt_cmp, cnt_err, cnt_type);
end

endmodule
