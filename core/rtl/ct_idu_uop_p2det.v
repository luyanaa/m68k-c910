// ct_idu_uop_p2det.v — pipe2 cutover divergence detector + coverage counters.
// Ports frozen in core/rtl/INTEGRATION2-CONTRACT.md §4.4.
// Compares mux-final BJU-bound control vs legacy pipe2 decoder output on
// every issue-valid cycle, in both parallel and switch builds.
// Verification-only module: never in the default (no-define) build.
//
// Counter / report semantics:
//   * compare_count increments once per clock where issue_vld=1 and flush=0
//     (cmp_en).  Flush only masks cmp_en combinationally; counters are
//     cumulative evidence and are NOT cleared by flush.
//   * error_count increments once per compared cycle where the mux-final or
//     mapper output differs from the legacy reference (func or offset).
//   * type_violation_count increments per compared cycle with uop_type_viol
//     (canonical payload op_class != BRANCH injected into pipe2).
//   * VIOLATION kinds emitted are the frozen set: func / offset / mux / type
//     (pairing is emitted by B1's inline BIQ/IS sites, not this module).
//
// form_cov bitmap (bit assignment, LSB-first):
//   [0]  beq     [1]  bne     [2]  blt     [3]  bge
//   [4]  bltu    [5]  bgeu    [6]  jal     [7]  jalr
//   [8]  c.j     [9]  c.beqz  [10] c.bnez  [11] c.jr
//   [12] c.jalr  [13] link-piece (jal/jalr/c.jalr opcode shape with
//                                  CALL/CALLR canonical)
//   Classification uses legacy_opcode[1:0]/[15:13]/[6:0]/[11:7] to separate
//   compressed/32-bit shapes and uop_func condition bits per contract §4.4.
//
// path_cov bitmap (bypass / queue-entry / replay): these paths are resolved
// in IS/BIQ, not in the RF pipe2 boundary; the frozen p2det port list carries
// no such signal, so the three path bits are intentionally not classified
// here and path_cov reports 0.  Practical alternative (see
// core/rtl/INTEGRATION2-B2-NOTES.md): B1's inline UISA_P2PAIR sites already
// count bypass/entry/issue/freeze paths; B3 derives path coverage from those
// FINAL site lines (and BIQ-visible replay counters).  No contract port was
// changed.
//
// Final report line format frozen in contract §5:
//   UISA_P2DET FINAL compares=<n> errors=<n> type_viol=<n> form_cov=<hex> path_cov=<hex>

module ct_idu_uop_p2det(
  clk,
  cpurst_b,
  flush,
  issue_vld,
  legacy_func,
  legacy_offset,
  uop_func,
  uop_offset,
  uop_type_viol,
  final_func,
  final_offset,
  legacy_opcode,
  error_count,
  compare_count
);

input         clk;
input         cpurst_b;
input         flush;
input         issue_vld;
input  [7:0]  legacy_func;
input  [20:0] legacy_offset;
input  [7:0]  uop_func;
input  [20:0] uop_offset;
input         uop_type_viol;
input  [7:0]  final_func;
input  [20:0] final_offset;
input  [31:0] legacy_opcode;
output [31:0] error_count;
output [31:0] compare_count;

reg    [31:0] cnt_err;
reg    [31:0] cnt_cmp;
reg    [31:0] cnt_type;
reg    [63:0] cyc;
reg    [31:0] form_cov;
reg    [31:0] path_cov;

wire          cmp_en;
wire          err_func;
wire          err_offset;
wire          err_x;

// ---------------------------------------------------------------------------
// Opcode shape decode for coverage classification (contract §4.4: coarse,
// goal is to demonstrate no coverage dead spots, not exact ISA statistics).
// ---------------------------------------------------------------------------
wire          op_is_32;
wire          shape_b;
wire          shape_jal;
wire          shape_jalr;
wire          shape_cj;
wire          shape_cbeqz;
wire          shape_cbnez;
wire          shape_cjr;
wire          shape_cjalr;
wire          rd_nz;
wire          rs2_is_zero;

assign op_is_32     = (legacy_opcode[1:0] == 2'b11);
assign shape_b      = (op_is_32 && (legacy_opcode[6:0] == 7'h63));
assign shape_jal    = (legacy_opcode[6:0] == 7'h6f);
assign shape_jalr   = (op_is_32 && (legacy_opcode[6:0] == 7'h67));
assign shape_cj     = (!op_is_32 && (legacy_opcode[1:0] == 2'b01) &&
                       (legacy_opcode[15:13] == 3'b101));
assign shape_cbeqz  = (!op_is_32 && (legacy_opcode[1:0] == 2'b01) &&
                       (legacy_opcode[15:13] == 3'b110));
assign shape_cbnez  = (!op_is_32 && (legacy_opcode[1:0] == 2'b01) &&
                       (legacy_opcode[15:13] == 3'b111));
assign rs2_is_zero  = (legacy_opcode[6:2] == 5'b00000);
assign shape_cjr    = (!op_is_32 && (legacy_opcode[1:0] == 2'b10) &&
                       (legacy_opcode[15:13] == 3'b100) &&
                       !legacy_opcode[12] && rs2_is_zero);
assign shape_cjalr  = (!op_is_32 && (legacy_opcode[1:0] == 2'b10) &&
                       (legacy_opcode[15:13] == 3'b100) &&
                       legacy_opcode[12] && rs2_is_zero);
assign rd_nz        = (legacy_opcode[11:7] != 5'd0);

// Form hit bitmap (combinational; committed to form_cov only on cmp_en).
// Conditions use the mapper one-hot func bits so the classification tracks
// the canonical uop rather than re-decoding the legacy condition.
wire [31:0] form_hit;
assign form_hit[0]  = shape_b && uop_func[5];                       // beq
assign form_hit[1]  = shape_b && uop_func[4];                       // bne
assign form_hit[2]  = shape_b && uop_func[3];                       // blt
assign form_hit[3]  = shape_b && uop_func[1];                       // bge
assign form_hit[4]  = shape_b && uop_func[2];                       // bltu
assign form_hit[5]  = shape_b && uop_func[0];                       // bgeu
assign form_hit[6]  = shape_jal  && uop_func[6];                    // jal
assign form_hit[7]  = shape_jalr && uop_func[7];                    // jalr
assign form_hit[8]  = shape_cj    && uop_func[6];                   // c.j
assign form_hit[9]  = shape_cbeqz && uop_func[5];                   // c.beqz
assign form_hit[10] = shape_cbnez && uop_func[4];                   // c.bnez
assign form_hit[11] = shape_cjr   && uop_func[7];                   // c.jr
assign form_hit[12] = shape_cjalr && uop_func[7];                   // c.jalr
assign form_hit[13] = (shape_jal    && uop_func[6] && rd_nz) ||
                      (shape_jalr   && uop_func[7] && rd_nz) ||
                      (shape_cjalr  && uop_func[7] && rd_nz);       // link-piece
assign form_hit[31:14] = 18'b0;

assign cmp_en     = issue_vld & ~flush;
// final-vs-legacy is the primary invariant (catches mux+wiring faults);
// in parallel mode final==legacy by construction so the meaningful check
// there is uop-vs-legacy, which shares the same error counter via both.
// case-inequality: X on either side must count as error, never silently pass
// (oracle Pass-2a spot review finding 2). 4-state vendor sims would otherwise
// treat X-propagation from unreset payload as a non-event.
assign err_func   = cmp_en & ((final_func[7:0]     !== legacy_func[7:0])
                           || (uop_func[7:0]       !== legacy_func[7:0]));
assign err_offset = cmp_en & ((final_offset[20:0]  !== legacy_offset[20:0])
                           || (uop_offset[20:0]    !== legacy_offset[20:0]));
// explicit unknown-payload check: issue_vld implies control words fully known
assign err_x = cmp_en & ((^{final_func, final_offset} === 1'bx)
                       || (^{uop_func, uop_offset}   === 1'bx)
                       || (^{legacy_func, legacy_offset} === 1'bx));

always @(posedge clk or negedge cpurst_b)
begin
  if (!cpurst_b) begin
    cnt_err[31:0]  <= 32'b0;
    cnt_cmp[31:0]  <= 32'b0;
    cnt_type[31:0] <= 32'b0;
    cyc[63:0]      <= 64'b0;
    form_cov[31:0] <= 32'b0;
    path_cov[31:0] <= 32'b0;
  end
  else begin
    cyc[63:0] <= cyc[63:0] + 64'b1;
    if (cmp_en) begin
      cnt_cmp[31:0]  <= cnt_cmp[31:0] + 32'b1;
      form_cov[31:0] <= form_cov[31:0] | form_hit[31:0];
      if (err_func || err_offset || err_x) begin
        cnt_err[31:0] <= cnt_err[31:0] + 32'b1;
        if (cnt_err[31:0] < 32'd64) begin
          if (final_func != legacy_func || final_offset != legacy_offset)
            $display("UISA_P2DET VIOLATION kind=mux cycle=%0d legacy(f=%h o=%h) final(f=%h o=%h) uop(f=%h o=%h) op=%h",
                     cyc, legacy_func, legacy_offset, final_func, final_offset,
                     uop_func, uop_offset, legacy_opcode);
          else begin
            if (uop_func != legacy_func)
              $display("UISA_P2DET VIOLATION kind=func cycle=%0d legacy(f=%h o=%h) final(f=%h o=%h) uop(f=%h o=%h) op=%h",
                       cyc, legacy_func, legacy_offset, final_func, final_offset,
                       uop_func, uop_offset, legacy_opcode);
            if (uop_offset != legacy_offset)
              $display("UISA_P2DET VIOLATION kind=offset cycle=%0d legacy(f=%h o=%h) final(f=%h o=%h) uop(f=%h o=%h) op=%h",
                       cyc, legacy_func, legacy_offset, final_func, final_offset,
                       uop_func, uop_offset, legacy_opcode);
          end
        end
      end
      if (uop_type_viol) begin
        cnt_type[31:0] <= cnt_type[31:0] + 32'b1;
        if (cnt_type[31:0] < 32'd16)
          $display("UISA_P2DET VIOLATION kind=type cycle=%0d op=%h uop(f=%h o=%h)",
                   cyc, legacy_opcode, uop_func, uop_offset);
      end
    end
  end
end

assign error_count[31:0]   = cnt_err[31:0];
assign compare_count[31:0] = cnt_cmp[31:0];

// Final report line, format frozen in contract §5:
// UISA_P2DET FINAL compares=<n> errors=<n> type_viol=<n> form_cov=<hex> path_cov=<hex>
final begin
  $display("UISA_P2DET FINAL compares=%0d errors=%0d type_viol=%0d form_cov=%h path_cov=%h",
           cnt_cmp, cnt_err, cnt_type, form_cov, path_cov);
end

endmodule
