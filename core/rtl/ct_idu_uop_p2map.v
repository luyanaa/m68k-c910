// ct_idu_uop_p2map.v — canonical pipe2-exec payload -> legacy BJU func/offset
// view generator. TRANSITIONAL: deleted when BJU is recoded to the canonical
// interface (Pass 5 or explicit follow-up). Until then no other consumer may
// consume legacy func/offset. See core/rtl/INTEGRATION2-CONTRACT.md §4.
// Pure combinational, Verilog-2001. Mapping table is frozen in the contract;
// exhaustive equivalence vs ct_idu_rf_pipe2_decd is the acceptance gate.

`include "uisa_defs.v"

module ct_idu_uop_p2map(
  p2x,
  func,
  offset,
  type_viol
);

input  [56:0] p2x;
output [7:0]  func;
output [20:0] offset;
output        type_viol;

reg    [7:0]  func;
wire   [4:0]  op_class;
wire   [7:0]  function_id;
wire   [3:0]  cond;
wire          is_branch;
wire          is_brcc;
wire          is_direct;
wire          is_indirect;

assign op_class    = p2x[`UISA_P2X_OP_CLASS];
assign function_id = p2x[`UISA_P2X_FUNCTION_ID];
assign cond        = p2x[`UISA_P2X_ATTRIBUTES_LO + 3:`UISA_P2X_ATTRIBUTES_LO];

assign is_branch   = (op_class == `UISA_OC_BRANCH);
assign is_brcc     = is_branch && (function_id == `UISA_FN_BRCC);
assign is_direct   = is_branch && ((function_id == `UISA_FN_JMP)
                                || (function_id == `UISA_FN_CALL));
assign is_indirect = is_branch && ((function_id == `UISA_FN_RET)
                                || (function_id == `UISA_FN_JMPR)
                                || (function_id == `UISA_FN_CALLR));

// Non-monotonic cond->bitmap table; frozen in contract §4.1.
// LT(2)->func[3], GE(3)->func[1], LTU(4)->func[2], GEU(5)->func[0].
always @( cond or is_brcc or is_direct or is_indirect )
begin
  if (is_direct)
    func[7:0] = 8'b0100_0000;
  else if (is_indirect)
    func[7:0] = 8'b1000_0000;
  else if (is_brcc) begin
    case (cond)
      `UISA_COND_EQ:  func[7:0] = 8'b0010_0000;
      `UISA_COND_NE:  func[7:0] = 8'b0001_0000;
      `UISA_COND_LT:  func[7:0] = 8'b0000_1000;
      `UISA_COND_GE:  func[7:0] = 8'b0000_0010;
      `UISA_COND_LTU: func[7:0] = 8'b0000_0100;
      `UISA_COND_GEU: func[7:0] = 8'b0000_0001;
      default:        func[7:0] = 8'b0000_0000;
    endcase
  end
  else
    func[7:0] = 8'b0000_0000;
end

// Identity mapping: canonical imm is fully sign-extended; compressed forms
// were expanded to their 32-bit-equivalent semantic value in the adapter.
assign offset[20:0] = p2x[`UISA_P2X_IMM_LO + 20:`UISA_P2X_IMM_LO];

assign type_viol = ~is_branch;

endmodule
