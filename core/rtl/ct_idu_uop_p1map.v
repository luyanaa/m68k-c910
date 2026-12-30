// GENERATED FILE - do not edit.
// Source: core/generator/p2bmap_gen.py (tables shared with proof harness).
// Pass 2b pipe1 canonical payload P2BX -> legacy decoder view.
// Ports frozen in core/rtl/INTEGRATION3-CONTRACT.md §11.
// Pure combinational Verilog-2001, all defaults known 0/1, no x-assignments.
// Legacy line citations: C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe1_decd.v
`include "uisa_defs.v"

module ct_idu_uop_p1map(
  p2bx,
  eu_sel,
  func,
  imm,
  mult_func,
  sel,
  src1_imm,
  type_viol
);

input  [83:0] p2bx;
output [1:0]  eu_sel;
output [4:0]  func;
output [5:0]  imm;
output [7:0]  mult_func;
output [20:0] sel;
output [63:0] src1_imm;
output        type_viol;

reg    [1:0]  eu_sel_r;
reg    [4:0]  func_r;
reg    [5:0]  imm_r;
reg    [7:0]  mult_r;
reg    [20:0] sel_r;
reg    [63:0] src1_r;
reg           tviol_r;

wire [4:0]  oc     = p2bx[`UISA_P2B_OP_CLASS];
wire [7:0]  fn     = p2bx[`UISA_P2B_FUNCTION_ID];
wire [15:0] extf   = p2bx[`UISA_P2B_EXT_FUNC];
wire [3:0]  opsz   = p2bx[`UISA_P2B_OPERAND_SIZE];
wire [3:0]  rmode  = p2bx[`UISA_P2B_RESULT_MODE];
wire [31:0] immf   = p2bx[`UISA_P2B_IMM];
wire [1:0]  immk   = p2bx[`UISA_P2B_IMM_KIND];
wire        pcsrc  = p2bx[`UISA_P2B_PC_SRC];
wire [11:0] attrs  = p2bx[`UISA_P2B_ATTRIBUTES];
wire        word   = (rmode == `UISA_RM_W32);
wire [5:0]  ext_l  = immf[5:0];
wire [5:0]  ext_wm1= immf[11:6];
wire [5:0]  ext_m  = ext_wm1 + ext_l;
wire [11:0] ext_ml = {ext_m, ext_l};
wire [63:0] ext_src1 = {{52{ext_ml[11]}}, ext_ml};

always @* begin
  eu_sel_r = 0;
  func_r   = 5'b0;
  imm_r    = 6'b0;
  sel_r    = 21'b0;
  src1_r   = 64'b0;
  tviol_r  = 1'b1;
  mult_r   = 8'b0;

  if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADD && pcsrc == 1'b0) begin
    // addi/add/addw/addiw/c.addi/c.addiw/c.addi4spn/c.addi16sp; pipe0_decd.v:227-236,347-351,392-396,401-405,412-416
    eu_sel_r = 2'b01;
    func_r   = word ? 5'b00001 : 5'b00000;
    sel_r    = word ? 21'h000002 : 21'h000001;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADD && pcsrc == 1'b1) begin
    // pc_src ADD unreachable on pipe1 -> type_viol safe zero
    eu_sel_r = 2'b00;
    func_r   = 5'b0;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b1;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_SUB) begin
    // sub/subw/c.sub/c.subw; pipe0_decd.v:264-268,284-288,442-446,417-421
    eu_sel_r = 2'b01;
    func_r   = word ? 5'b00011 : 5'b00010;
    sel_r    = word ? 21'h000008 : 21'h000004;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_SLT) begin
    // slti/slt; pipe0_decd.v:352-356,452-456
    eu_sel_r = 2'b01;
    func_r   = 5'b00110;
    sel_r    = 21'h000010;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_SLTU) begin
    // sltiu/sltu; pipe0_decd.v:357-361,477-481
    eu_sel_r = 2'b01;
    func_r   = 5'b01110;
    sel_r    = 21'h000010;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_AND) begin
    // andi/and/c.andi/c.and; pipe0_decd.v:259-263,279-283,372-376,522-526
    eu_sel_r = 2'b01;
    func_r   = 5'b00001;
    sel_r    = 21'h000400;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_OR) begin
    // ori/or/c.or; pipe0_decd.v:274-278,367-371,517-521
    eu_sel_r = 2'b01;
    func_r   = 5'b00010;
    sel_r    = 21'h000800;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_XOR) begin
    // xori/xor/c.xor; pipe0_decd.v:269-273,362-366,502-506
    eu_sel_r = 2'b01;
    func_r   = 5'b00100;
    sel_r    = 21'h001000;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MOV) begin
    // c.mv canonical MOV -> legacy MISC_MV func 00000; pipe0_decd.v:299-303
    eu_sel_r = 2'b01;
    func_r   = 5'b00000;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_LUI) begin
    // lui/c.lui; sel0 {44'b0,imm[31:12]}, live [19:0]; pipe0_decd.v:242-248,332-336,108
    eu_sel_r = 2'b01;
    func_r   = 5'b01000;
    sel_r    = 21'h002000;
    src1_r   = {44'b0, immf[31:12]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MAX) begin
    // pseudo_max/maxw; pipe0_decd.v:462-476
    eu_sel_r = 2'b01;
    func_r   = {1'b1,1'b0,1'b0,1'b0,word};
    sel_r    = word ? 21'h000002 : 21'h000001;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MAXU) begin
    // pseudo_maxu/maxuw; pipe0_decd.v:487-501
    eu_sel_r = 2'b01;
    func_r   = {1'b1,1'b1,1'b0,1'b0,word};
    sel_r    = word ? 21'h000002 : 21'h000001;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MIN) begin
    // pseudo_min/minw; pipe0_decd.v:457-471
    eu_sel_r = 2'b01;
    func_r   = {1'b1,1'b0,1'b1,1'b0,word};
    sel_r    = word ? 21'h000008 : 21'h000004;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MINU) begin
    // pseudo_minu/minuw; pipe0_decd.v:482-496
    eu_sel_r = 2'b01;
    func_r   = {1'b1,1'b1,1'b1,1'b0,word};
    sel_r    = word ? 21'h000008 : 21'h000004;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADDSL) begin
    // addsl: imm[1:0]=op[26:25]=canonical imm[1:0]; pipe0_decd.v:125-126,637-641
    eu_sel_r = 2'b01;
    func_r   = 5'b00111;
    sel_r    = 21'h000020;
    src1_r   = 64'b0;
    imm_r    = {4'b0, immf[1:0]};
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_TST) begin
    // tst: live src1_imm [5:0]=bitidx; pipe0_decd.v:672-676
    eu_sel_r = 2'b01;
    func_r   = 5'b00101;
    sel_r    = 21'h020000;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_TSTNBZ) begin
    // tstnbz; pipe0_decd.v:652-656
    eu_sel_r = 2'b01;
    func_r   = 5'b00100;
    sel_r    = 21'h010000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_FF1) begin
    // ff1; pipe0_decd.v:667-671
    eu_sel_r = 2'b01;
    func_r   = 5'b00110;
    sel_r    = 21'h040000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_FF0) begin
    // ff0; pipe0_decd.v:662-666
    eu_sel_r = 2'b01;
    func_r   = 5'b00111;
    sel_r    = 21'h040000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_REV && (rmode == `UISA_RM_W32)) begin
    // revw (B32/W32); pipe0_decd.v:677-681
    eu_sel_r = 2'b01;
    func_r   = 5'b01001;
    sel_r    = 21'h100000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_REV) begin
    // rev; pipe0_decd.v:657-661
    eu_sel_r = 2'b01;
    func_r   = 5'b01000;
    sel_r    = 21'h080000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MVEQZ) begin
    // mveqz; pipe0_decd.v:682-686
    eu_sel_r = 2'b01;
    func_r   = 5'b00010;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MVNEZ) begin
    // mvnez; pipe0_decd.v:687-691
    eu_sel_r = 2'b01;
    func_r   = 5'b00011;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_LI) begin
    // c.li canonical LI -> LOGIC_CLI, live [5:0]; pipe0_decd.v:237-241,703-705
    eu_sel_r = 2'b01;
    func_r   = 5'b10000;
    sel_r    = 21'h004000;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_LSL) begin
    // sll/slli/sllw/slliw/c.slli; pipe0_decd.v:294-298,377-381,397-401,422-426,447-451
    eu_sel_r = 2'b01;
    func_r   = word ? 5'b00100 : 5'b00000;
    sel_r    = word ? 21'h000080 : 21'h000020;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_LSR) begin
    // srl/srli/srlw/srliw/c.srli; pipe0_decd.v:249-253,382-386,402-406,427-431,507-511
    eu_sel_r = 2'b01;
    func_r   = word ? 5'b00101 : 5'b00001;
    sel_r    = word ? 21'h000100 : 21'h000040;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_ASR) begin
    // sra/srai/sraw/sraiw/c.srai; pipe0_decd.v:254-258,387-391,407-411,432-436,512-516
    eu_sel_r = 2'b01;
    func_r   = word ? 5'b00111 : 5'b00011;
    sel_r    = word ? 21'h000100 : 21'h000040;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_ROTR) begin
    // srri/srriw rotate-right-imm; pipe0_decd.v:642-651
    eu_sel_r = 2'b01;
    func_r   = word ? 5'b10101 : 5'b10001;
    sel_r    = word ? 21'h000100 : 21'h000040;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_BITFIELD && fn == `UISA_FN_EXT) begin
    // ext: imm[5:0]=imm[11:6](width-1), src1_imm[11:0]={m,l}, m=(width-1+l)&0x3f; pipe0_decd.v:123-126,692-696,109
    eu_sel_r = 2'b01;
    func_r   = 5'b01110;
    sel_r    = 21'h000200;
    src1_r   = ext_src1;
    imm_r    = immf[11:6];
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_BITFIELD && fn == `UISA_FN_EXTU) begin
    // extu; pipe0_decd.v:697-701
    eu_sel_r = 2'b01;
    func_r   = 5'b01010;
    sel_r    = 21'h000200;
    src1_r   = ext_src1;
    imm_r    = immf[11:6];
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_FP && fn == `UISA_FN_FMV_F_X && opsz == `UISA_OS_B16) begin
    // fmv.h.x; pipe0_decd.v:622-626
    eu_sel_r = 2'b01;
    func_r   = 5'b10000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_FP && fn == `UISA_FN_FMV_F_X && opsz == `UISA_OS_B32) begin
    // fmv.w.x; pipe0_decd.v:627-631
    eu_sel_r = 2'b01;
    func_r   = 5'b00001;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_FP && fn == `UISA_FN_FMV_F_X && opsz == `UISA_OS_B64) begin
    // fmv.d.x; pipe0_decd.v:632-636
    eu_sel_r = 2'b01;
    func_r   = 5'b00010;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_VECTOR && fn == `UISA_FN_VMV_V_X) begin
    // vmv.vx; pipe0_decd.v:702-706
    eu_sel_r = 2'b01;
    func_r   = 5'b01000;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_VECTOR && fn == `UISA_FN_VMV_S_X) begin
    // vmv.s.x; pipe0_decd.v:707-711
    eu_sel_r = 2'b01;
    func_r   = 5'b00100;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MUL && extf == 16'd0 && (rmode == `UISA_RM_W32) == 1'b0) begin
    // mul; mult_func 0x00; pipe1_decd.v:516-520,144-155
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h00;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MUL && extf == 16'd0 && (rmode == `UISA_RM_W32) == 1'b1) begin
    // mulw; mult_func 0x0E; pipe1_decd.v:536-540
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h0E;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MULH && extf == 16'd0) begin
    // mulh; mult_func 0x01; pipe1_decd.v:521-525
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h01;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MULHSU) begin
    // mulhsu; mult_func 0x09; pipe1_decd.v:526-530
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h09;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MULHU) begin
    // mulhu; mult_func 0x0D; pipe1_decd.v:531-535
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h0D;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MUL && extf == 16'd1) begin
    // mula; mult_func 0x60; pipe1_decd.v:611-620
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h60;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MUL && extf == 16'd2) begin
    // muls; mult_func 0xE0; pipe1_decd.v:611-620
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'hE0;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MULW && extf == 16'd3) begin
    // mulaw; mult_func 0x2E; pipe1_decd.v:621-640
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h2E;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MULW && extf == 16'd4) begin
    // mulsw; mult_func 0xAE; pipe1_decd.v:621-640
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'hAE;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MULW && extf == 16'd5) begin
    // mulah; mult_func 0x3E; pipe1_decd.v:621-640
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'h3E;
  end
  else if (oc == `UISA_OC_INT_MUL && fn == `UISA_FN_MULW && extf == 16'd6) begin
    // mulsh; mult_func 0xBE; pipe1_decd.v:621-640
    eu_sel_r = 2'b10;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
    mult_r   = 8'hBE;
  end
end

assign eu_sel    = eu_sel_r;
assign func      = func_r;
assign imm       = imm_r;
assign mult_func = mult_r;
assign sel       = sel_r;
assign src1_imm  = src1_r;
assign type_viol = tviol_r;

wire _unused_ok = &{1'b0, immk, attrs, extf};
endmodule
