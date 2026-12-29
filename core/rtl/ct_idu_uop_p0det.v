// ct_idu_uop_p0det.v -- pipe0 cutover divergence detector + coverage counters.
// Ports frozen in core/rtl/INTEGRATION3-CONTRACT.md §11.
// Compares consumer-live mapper/final control+imm+src1_imm vs legacy pipe0
// decoder output on every issue-valid (cmp_en = issue_vld & ~flush) cycle.
// Verification-only module: never in the default (no-define) build.
//
// Live-mask semantics (INTEGRATION3-CONTRACT.md §4, consumer-live):
//   * eu_sel[3:0]/func[4:0]/sel[20:0]: full width, all bits live.
//   * imm[5:0]: live only for EXT/EXTU (all 6 bits) and ADDSL ([1:0]);
//     zero elsewhere (masked count reported).
//   * src1_imm: live only when consumed as an ALU immediate/source operand
//     with src1_vld=0, or on the pipe0 SPECIAL AUIPC/pseudo-AUIPC
//     special_imm[19:0] path (which reads src1_imm unconditionally), AND
//     dst_vld=1 (architecturally relevant result).  dst_vld=0 masks src1_imm
//     for dead/HINT forms such as compressed c.add x0,rs2 (ID routes to ALU
//     with src0_vld=0, src1_vld=0, dst_vld=0, ct_idu_id_decd.v:1131-1138).
//     Live widths: LUI/AUIPC/pseudo-AUIPC [19:0]; CLI/shift-imm [5:0],
//     word-shift [4:0]; TST [5:0]; EXT/EXTU [11:0]; adder/logic full 64.
//     MISC_MV (c.mv/mveqz/mvnez/vmv), unary byte/bit ops, FMV, CP0/CSR and
//     SPECIAL NOP/TRAP/VSET do not consume src1_imm -> masked.
//   * form coverage bitmap (internal form_cov[31:0], LSB-first):
//       [0] ADD64  [1] ADD32  [2] SUB64  [3] SUB32  [4] SLT/SLTU
//       [5] LOGIC AND/OR/XOR  [6] SHIFT64  [7] SHIFT32  [8] ADDSL
//       [9] EXT/EXTU  [10] LUI/CLI  [11] MISC_MV(c.mv/mveqz/mvnez)
//       [12] MISC_TST/TSTNBZ  [13] MISC_FF/REV/REVW  [14] MIN/MAX(long ALU)
//       [15] DIV  [16] MULT(p1)  [17] SPECIAL AUIPC/pseudo-AUIPC
//       [18] SPECIAL VSET  [19] SPECIAL NOP/TRAP  [20] CP0_CSR  [21] CP0_SYS
//       [22] FMV  [23] VMV  [24] EXPT/ILLEGAL(expt_vld)  [25] ROTR
//       [31:26] reserved (0).
//   * masked_count accumulates, per cmp_en cycle, the number of masked
//     comparison categories (0..2 on p0: src1_imm masked, imm masked).
//
// Compare semantics: all live-bit comparisons use case-inequality !== so X
// counts as a violation.  Explicit unknown-payload check flags any X in the
// compared control/data buses.  Flush masks cmp_en combinationally and does
// not clear cumulative counters (counters reset only on cpurst_b).
//
// Final report line frozen in contract §11:
//   UISA_P2BDET FINAL pipe=0 compares=<n> errors=<n> type_viol=<n> masked=<n>

module ct_idu_uop_p0det(
  clk,
  cpurst_b,
  flush,
  issue_vld,
  src1_vld,
  dst_vld,
  expt_vld,
  legacy_eu_sel,
  legacy_func,
  legacy_imm,
  legacy_sel,
  legacy_src1_imm,
  uop_eu_sel,
  uop_func,
  uop_imm,
  uop_sel,
  uop_src1_imm,
  final_eu_sel,
  final_func,
  final_imm,
  final_sel,
  final_src1_imm,
  type_viol,
  error_count,
  compare_count
);

input         clk;
input         cpurst_b;
input         flush;
input         issue_vld;
input         src1_vld;
input         dst_vld;
input         expt_vld;
input  [3:0]  legacy_eu_sel;
input  [4:0]  legacy_func;
input  [5:0]  legacy_imm;
input  [20:0] legacy_sel;
input  [63:0] legacy_src1_imm;
input  [3:0]  uop_eu_sel;
input  [4:0]  uop_func;
input  [5:0]  uop_imm;
input  [20:0] uop_sel;
input  [63:0] uop_src1_imm;
input  [3:0]  final_eu_sel;
input  [4:0]  final_func;
input  [5:0]  final_imm;
input  [20:0] final_sel;
input  [63:0] final_src1_imm;
input         type_viol;
output [31:0] error_count;
output [31:0] compare_count;

reg    [31:0] cnt_err;
reg    [31:0] cnt_cmp;
reg    [31:0] cnt_type;
reg    [31:0] cnt_mask;
reg    [63:0] cyc;
reg    [31:0] form_cov;

wire          cmp_en;
wire          err_any;
wire          err_x;

// ---- legacy output category decode (post-expt legacy decoder outputs) ----
localparam [3:0]  EU_ALU     = 4'b0001;
localparam [3:0]  EU_SPECIAL = 4'b0100;
localparam [20:0] SEL_ADD    = 21'h000001;
localparam [20:0] SEL_ADDW   = 21'h000002;
localparam [20:0] SEL_SUB    = 21'h000004;
localparam [20:0] SEL_SUBW   = 21'h000008;
localparam [20:0] SEL_SLT    = 21'h000010;
localparam [20:0] SEL_SL     = 21'h000020;
localparam [20:0] SEL_SR     = 21'h000040;
localparam [20:0] SEL_SLW    = 21'h000080;
localparam [20:0] SEL_SRW    = 21'h000100;
localparam [20:0] SEL_EXT    = 21'h000200;
localparam [20:0] SEL_AND    = 21'h000400;
localparam [20:0] SEL_OR     = 21'h000800;
localparam [20:0] SEL_XOR    = 21'h001000;
localparam [20:0] SEL_LUI    = 21'h002000;
localparam [20:0] SEL_CLI    = 21'h004000;
localparam [20:0] SEL_MV     = 21'h008000;
localparam [20:0] SEL_TSTNBZ = 21'h010000;
localparam [20:0] SEL_TST    = 21'h020000;
localparam [20:0] SEL_FF1    = 21'h040000;
localparam [20:0] SEL_REV    = 21'h080000;
localparam [20:0] SEL_REVW   = 21'h100000;

wire is_addr_like = (legacy_sel == SEL_ADD)  || (legacy_sel == SEL_ADDW) ||
                    (legacy_sel == SEL_SUB)  || (legacy_sel == SEL_SUBW) ||
                    (legacy_sel == SEL_SLT);
wire is_lui   = (legacy_sel == SEL_LUI);
wire is_cli   = (legacy_sel == SEL_CLI);
wire is_sh64  = ((legacy_sel == SEL_SL) && (legacy_func != 5'b00111)) ||
                (legacy_sel == SEL_SR);
wire is_sh32  = (legacy_sel == SEL_SLW) || (legacy_sel == SEL_SRW);
wire is_ext   = (legacy_sel == SEL_EXT);
wire is_tst   = (legacy_sel == SEL_TST);
wire is_spec_imm = (legacy_eu_sel == EU_SPECIAL) &&
                   ((legacy_func == 5'b00100) || (legacy_func == 5'b00101));

wire alu_src1_live = (legacy_eu_sel == EU_ALU) &&
                     (is_addr_like || is_lui || is_cli || is_sh64 ||
                      is_sh32 || is_ext || is_tst);
wire src1_live = dst_vld && (is_spec_imm || (!src1_vld && alu_src1_live));

wire [63:0] src1_mask = is_lui || is_spec_imm        ? 64'h0000_0000_000F_FFFF :
                        is_cli || is_sh64 || is_tst  ? 64'h0000_0000_0000_003F :
                        is_sh32                      ? 64'h0000_0000_0000_001F :
                        is_ext                       ? 64'h0000_0000_0000_0FFF :
                        is_addr_like                 ? 64'hFFFF_FFFF_FFFF_FFFF :
                                                       64'h0000_0000_0000_0000;

wire imm_ext_live   = (legacy_sel == SEL_EXT);
wire imm_addsl_live = (legacy_eu_sel == EU_ALU) && (legacy_sel == SEL_SL) &&
                      (legacy_func == 5'b00111);
wire [5:0] imm_mask = imm_ext_live   ? 6'h3F :
                      imm_addsl_live ? 6'h03 : 6'h00;

// ---- comparison terms (consumer-live, case-inequality) ----
wire err_ctrl = cmp_en &&
    (((final_eu_sel !== legacy_eu_sel) || (uop_eu_sel !== legacy_eu_sel)) ||
     ((final_func   !== legacy_func)   || (uop_func   !== legacy_func))   ||
     ((final_sel    !== legacy_sel)    || (uop_sel    !== legacy_sel)));
wire err_imm = cmp_en && (imm_mask != 6'h00) &&
    (((final_imm & imm_mask) !== (legacy_imm & imm_mask)) ||
     ((uop_imm   & imm_mask) !== (legacy_imm & imm_mask)));
wire err_src1 = cmp_en && src1_live &&
    (((final_src1_imm & src1_mask) !== (legacy_src1_imm & src1_mask)) ||
     ((uop_src1_imm   & src1_mask) !== (legacy_src1_imm & src1_mask)));
assign err_x = cmp_en &&
    ((^{final_eu_sel, final_func, final_imm, final_sel, final_src1_imm} === 1'bx) ||
     (^{uop_eu_sel, uop_func, uop_imm, uop_sel, uop_src1_imm} === 1'bx) ||
     (^{legacy_eu_sel, legacy_func, legacy_imm, legacy_sel, legacy_src1_imm} === 1'bx));
assign err_any = err_ctrl || err_imm || err_src1 || err_x;
assign cmp_en  = issue_vld & ~flush;

// ---- form coverage (classify on mapper raw control outputs) ----
wire [31:0] form_hit;
assign form_hit[0]  = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_ADD)  && (uop_func == 5'b00000);
assign form_hit[1]  = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_ADDW) && (uop_func == 5'b00001);
assign form_hit[2]  = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_SUB)  && (uop_func == 5'b00010);
assign form_hit[3]  = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_SUBW) && (uop_func == 5'b00011);
assign form_hit[4]  = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_SLT);
assign form_hit[5]  = (uop_eu_sel == 4'b0001) &&
                      ((uop_sel == SEL_AND) || (uop_sel == SEL_OR) || (uop_sel == SEL_XOR));
assign form_hit[6]  = (uop_eu_sel == 4'b0001) &&
                      (((uop_sel == SEL_SL) && (uop_func != 5'b00111) && (uop_func[4] == 1'b0)) ||
                       ((uop_sel == SEL_SR) && (uop_func[4] == 1'b0)));
assign form_hit[7]  = (uop_eu_sel == 4'b0001) && ((uop_sel == SEL_SLW) || (uop_sel == SEL_SRW)) &&
                      (uop_func[4] == 1'b0);
assign form_hit[8]  = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_SL) && (uop_func == 5'b00111);
assign form_hit[9]  = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_EXT);
assign form_hit[10] = (uop_eu_sel == 4'b0001) && ((uop_sel == SEL_LUI) || (uop_sel == SEL_CLI));
assign form_hit[11] = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_MV) &&
                      !((uop_func == 5'b01000) || (uop_func == 5'b00100));
assign form_hit[12] = (uop_eu_sel == 4'b0001) &&
                      ((uop_sel == SEL_TST) || (uop_sel == SEL_TSTNBZ));
assign form_hit[13] = (uop_eu_sel == 4'b0001) &&
                      ((uop_sel == SEL_FF1) || (uop_sel == SEL_REV) || (uop_sel == SEL_REVW));
assign form_hit[14] = (uop_eu_sel == 4'b0001) && (uop_func[4] == 1'b1) &&
                      ((uop_sel == SEL_ADD) || (uop_sel == SEL_ADDW) ||
                       (uop_sel == SEL_SUB) || (uop_sel == SEL_SUBW));
assign form_hit[15] = (uop_eu_sel == 4'b0010);
assign form_hit[16] = 1'b0; // MULT is pipe1-only
assign form_hit[17] = (uop_eu_sel == 4'b0100) &&
                      ((uop_func == 5'b00100) || (uop_func == 5'b00101));
assign form_hit[18] = (uop_eu_sel == 4'b0100) &&
                      ((uop_func == 5'b00110) || (uop_func == 5'b00111));
assign form_hit[19] = (uop_eu_sel == 4'b0100) &&
                      ((uop_func == 5'b00000) || (uop_func == 5'b00010) || (uop_func == 5'b00011));
assign form_hit[20] = (uop_eu_sel == 4'b1000) && (uop_func[4] == 1'b1);
assign form_hit[21] = (uop_eu_sel == 4'b1000) && (uop_func[4] == 1'b0);
assign form_hit[22] = (uop_eu_sel == 4'b0001) && (uop_sel == 21'h0) &&
                      ((uop_func == 5'b10000) || (uop_func == 5'b00001) || (uop_func == 5'b00010));
assign form_hit[23] = (uop_eu_sel == 4'b0001) && (uop_sel == SEL_MV) &&
                      ((uop_func == 5'b01000) || (uop_func == 5'b00100));
assign form_hit[24] = (expt_vld == 1'b1) && (uop_eu_sel == 4'b0100) &&
                      (uop_func == 5'b00000) && (uop_sel == 21'h0);
assign form_hit[25] = (uop_eu_sel == 4'b0001) && (uop_func[4] == 1'b1) &&
                      ((uop_sel == SEL_SR) || (uop_sel == SEL_SRW));
assign form_hit[31:26] = 6'b0;

always @(posedge clk or negedge cpurst_b)
begin
  if (!cpurst_b) begin
    cnt_err[31:0]  <= 32'b0;
    cnt_cmp[31:0]  <= 32'b0;
    cnt_type[31:0] <= 32'b0;
    cnt_mask[31:0] <= 32'b0;
    cyc[63:0]      <= 64'b0;
    form_cov[31:0] <= 32'b0;
  end
  else begin
    cyc[63:0] <= cyc[63:0] + 64'b1;
    if (cmp_en) begin
      cnt_cmp[31:0]  <= cnt_cmp[31:0] + 32'b1;
      form_cov[31:0] <= form_cov[31:0] | form_hit[31:0];
      cnt_mask[31:0] <= cnt_mask[31:0] +
                        (src1_live ? 32'd0 : 32'd1) +
                        ((imm_mask != 6'h00) ? 32'd0 : 32'd1);
      if (err_any) begin
        cnt_err[31:0] <= cnt_err[31:0] + 32'b1;
        if (cnt_err[31:0] < 32'd64) begin
          if (final_eu_sel !== legacy_eu_sel || final_func !== legacy_func ||
              final_sel !== legacy_sel)
            $display("UISA_P2BDET VIOLATION kind=ctrl_mux pipe=0 cycle=%0d legacy(eu=%h f=%h s=%h i=%h si=%h) final(eu=%h f=%h s=%h i=%h si=%h) uop(eu=%h f=%h s=%h i=%h si=%h)",
                     cyc, legacy_eu_sel, legacy_func, legacy_sel, legacy_imm, legacy_src1_imm,
                     final_eu_sel, final_func, final_sel, final_imm, final_src1_imm,
                     uop_eu_sel, uop_func, uop_sel, uop_imm, uop_src1_imm);
          else
            $display("UISA_P2BDET VIOLATION kind=uop pipe=0 cycle=%0d legacy(eu=%h f=%h s=%h i=%h si=%h) uop(eu=%h f=%h s=%h i=%h si=%h) mask(src1=%h imm=%h)",
                     cyc, legacy_eu_sel, legacy_func, legacy_sel, legacy_imm, legacy_src1_imm,
                     uop_eu_sel, uop_func, uop_sel, uop_imm, uop_src1_imm, src1_mask, imm_mask);
        end
      end
      if (type_viol === 1'b1) begin
        cnt_type[31:0] <= cnt_type[31:0] + 32'b1;
        if (cnt_type[31:0] < 32'd16)
          $display("UISA_P2BDET VIOLATION kind=type pipe=0 cycle=%0d uop(eu=%h f=%h s=%h)",
                   cyc, uop_eu_sel, uop_func, uop_sel);
      end
    end
  end
end

assign error_count[31:0]   = cnt_err[31:0];
assign compare_count[31:0] = cnt_cmp[31:0];

final begin
  $display("UISA_P2BDET FINAL pipe=0 compares=%0d errors=%0d type_viol=%0d masked=%0d",
           cnt_cmp, cnt_err, cnt_type, cnt_mask);
end

endmodule
