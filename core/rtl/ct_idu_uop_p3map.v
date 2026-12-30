// ct_idu_uop_p3map.v -- P2CX canonical payload -> legacy pipe3 decode view.
// Ports frozen in core/rtl/INTEGRATION4-CONTRACT.md §5.
// Pure combinational Verilog-2001, no latches, all outputs known 0/1 for
// known inputs. Canonical encoding rules: core/rtl/P2CX-ENCODING.md §2.1.
// Legacy reference: C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe3_decd.v.
// Cross-pipe / malformed payloads assert type_viol and drive safe all-zero.
`include "uisa_defs.v"

module ct_idu_uop_p3map(
  input  [83:0] p2cx,
  output        atomic,
  output        sign_extend,
  output [1:0]  inst_type,
  output [1:0]  inst_size,
  output        inst_fls,
  output        lsfifo,
  output        off_0_extend,
  output        inst_ldr,
  output [11:0] offset,
  output [12:0] offset_plus,
  output [3:0]  shift,
  output        type_viol
);

wire [4:0]  oc    = p2cx[`UISA_P2B_OP_CLASS];
wire [7:0]  fn    = p2cx[`UISA_P2B_FUNCTION_ID];
wire [15:0] extf  = p2cx[`UISA_P2B_EXT_FUNC];
wire [3:0]  opsz  = p2cx[`UISA_P2B_OPERAND_SIZE];
wire [3:0]  rmode = p2cx[`UISA_P2B_RESULT_MODE];
wire [31:0] immf  = p2cx[`UISA_P2B_IMM];
wire [11:0] attrs = p2cx[`UISA_P2B_ATTRIBUTES];

reg         atomic_r;
reg         sign_extend_r;
reg [1:0]   inst_type_r;
reg [1:0]   inst_size_r;
reg         inst_fls_r;
reg         lsfifo_r;
reg         off_0_extend_r;
reg         inst_ldr_r;
reg [11:0]  offset_r;
reg [3:0]   shift_r;
reg         tviol_r;

always @* begin
  atomic_r       = 1'b0;
  sign_extend_r  = 1'b0;
  inst_type_r    = 2'b00;
  inst_size_r    = 2'b00;
  inst_fls_r     = 1'b0;
  lsfifo_r       = 1'b0;
  off_0_extend_r = 1'b0;
  inst_ldr_r     = 1'b0;
  offset_r       = 12'd0;
  shift_r        = 4'b0000;
  tviol_r        = 1'b1;

  if ((oc == `UISA_OC_LOAD) &&
      ((fn == `UISA_FN_LD)      ||
       (fn == `UISA_FN_LD_EXCL) ||
       (fn == `UISA_FN_LD_FP)   ||
       (fn == `UISA_FN_LD_AMO))) begin
    tviol_r        = 1'b0;
    atomic_r       = (fn == `UISA_FN_LD_EXCL) || (fn == `UISA_FN_LD_AMO);
    sign_extend_r  = (rmode == `UISA_RM_SEXT);
    inst_type_r    = (fn == `UISA_FN_LD_EXCL) ? 2'b01 : 2'b00;
    inst_size_r    = opsz[1:0];
    inst_fls_r     = (fn == `UISA_FN_LD_FP);
    lsfifo_r       = ~(atomic_r || attrs[`UISA_ATTR_BIT_COMP_SP]);
    off_0_extend_r = attrs[`UISA_ATTR_BIT_OFF_ZEXT];
    inst_ldr_r     = attrs[`UISA_ATTR_BIT_INDEXED];
    offset_r       = immf[11:0];
    shift_r        = 4'b0001 << extf[1:0];
  end
end

assign atomic       = atomic_r;
assign sign_extend  = sign_extend_r;
assign inst_type    = inst_type_r;
assign inst_size    = inst_size_r;
assign inst_fls     = inst_fls_r;
assign lsfifo       = lsfifo_r;
assign off_0_extend = off_0_extend_r;
assign inst_ldr     = inst_ldr_r;
assign offset       = offset_r;
// Mechanical second-half offset; safe zero when type_viol.
assign offset_plus  = tviol_r ? 13'd0
                      : ({offset_r[11], offset_r[11:0]} + 13'h10);
assign shift        = shift_r;
assign type_viol    = tviol_r;

wire _unused_ok = &{1'b0, extf[15:2], opsz[3:2], rmode[3:1],
                    immf[31:12], p2cx[`UISA_P2B_IMM_KIND],
                    p2cx[`UISA_P2B_PC_SRC], attrs[9:7], attrs[5:4],
                    attrs[3:0]};

endmodule
