// GENERATED FILE - do not edit.
// Source: core/generator/p2bmap_gen.py (tables shared with proof harness).
// Pass 2b pipe0 canonical payload P2BX -> legacy decoder view.
// Ports frozen in core/rtl/INTEGRATION3-CONTRACT.md §11.
// Pure combinational Verilog-2001, all defaults known 0/1, no x-assignments.
// Legacy line citations: C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe0_decd.v
`include "uisa_defs.v"

module ct_idu_uop_p0map(
  p2bx,
  expt_vld,
  eu_sel,
  func,
  imm,
  sel,
  src1_imm,
  type_viol
);

input  [83:0] p2bx;
input         expt_vld;
output [3:0]  eu_sel;
output [4:0]  func;
output [5:0]  imm;
output [20:0] sel;
output [63:0] src1_imm;
output        type_viol;

reg    [3:0]  eu_sel_r;
reg    [4:0]  func_r;
reg    [5:0]  imm_r;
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

  if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADD && pcsrc == 1'b0) begin
    // addi/add/addw/addiw/c.addi/c.addiw/c.addi4spn/c.addi16sp; pipe0_decd.v:227-236,347-351,392-396,401-405,412-416
    eu_sel_r = 4'b0001;
    func_r   = word ? 5'b00001 : 5'b00000;
    sel_r    = word ? 21'h000002 : 21'h000001;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADD && pcsrc == 1'b1 && immf[11:0] == 12'h000) begin
    // AUIPC (sel0 {44'b0,op[31:12]}); pipe0_decd.v:337-340,108
    eu_sel_r = 4'b0100;
    func_r   = 5'b00100;
    sel_r    = 21'h0;
    src1_r   = {44'b0, immf[31:12]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADD && pcsrc == 1'b1 && (immf[11:0] == 12'h002 || immf[11:0] == 12'h004)) begin
    // pseudo-AUIPC opcode 7'b0011111, sel1 sign-extend op[31:20]=4/2; pipe0_decd.v:342-345,109
    eu_sel_r = 4'b0100;
    func_r   = 5'b00101;
    sel_r    = 21'h0;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADD && pcsrc == 1'b1) begin
    // non-discriminator pc_src ADD: unreachable -> type_viol
    eu_sel_r = 4'b0000;
    func_r   = 5'b0;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b1;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_SUB) begin
    // sub/subw/c.sub/c.subw; pipe0_decd.v:264-268,284-288,442-446,417-421
    eu_sel_r = 4'b0001;
    func_r   = word ? 5'b00011 : 5'b00010;
    sel_r    = word ? 21'h000008 : 21'h000004;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_SLT) begin
    // slti/slt; pipe0_decd.v:352-356,452-456
    eu_sel_r = 4'b0001;
    func_r   = 5'b00110;
    sel_r    = 21'h000010;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_SLTU) begin
    // sltiu/sltu; pipe0_decd.v:357-361,477-481
    eu_sel_r = 4'b0001;
    func_r   = 5'b01110;
    sel_r    = 21'h000010;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_AND) begin
    // andi/and/c.andi/c.and; pipe0_decd.v:259-263,279-283,372-376,522-526
    eu_sel_r = 4'b0001;
    func_r   = 5'b00001;
    sel_r    = 21'h000400;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_OR) begin
    // ori/or/c.or; pipe0_decd.v:274-278,367-371,517-521
    eu_sel_r = 4'b0001;
    func_r   = 5'b00010;
    sel_r    = 21'h000800;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_XOR) begin
    // xori/xor/c.xor; pipe0_decd.v:269-273,362-366,502-506
    eu_sel_r = 4'b0001;
    func_r   = 5'b00100;
    sel_r    = 21'h001000;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MOV) begin
    // c.mv canonical MOV -> legacy MISC_MV func 00000; pipe0_decd.v:299-303
    eu_sel_r = 4'b0001;
    func_r   = 5'b00000;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_LUI) begin
    // lui/c.lui; sel0 {44'b0,imm[31:12]}, live [19:0]; pipe0_decd.v:242-248,332-336,108
    eu_sel_r = 4'b0001;
    func_r   = 5'b01000;
    sel_r    = 21'h002000;
    src1_r   = {44'b0, immf[31:12]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MAX) begin
    // pseudo_max/maxw; pipe0_decd.v:462-476
    eu_sel_r = 4'b0001;
    func_r   = {1'b1,1'b0,1'b0,1'b0,word};
    sel_r    = word ? 21'h000002 : 21'h000001;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MAXU) begin
    // pseudo_maxu/maxuw; pipe0_decd.v:487-501
    eu_sel_r = 4'b0001;
    func_r   = {1'b1,1'b1,1'b0,1'b0,word};
    sel_r    = word ? 21'h000002 : 21'h000001;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MIN) begin
    // pseudo_min/minw; pipe0_decd.v:457-471
    eu_sel_r = 4'b0001;
    func_r   = {1'b1,1'b0,1'b1,1'b0,word};
    sel_r    = word ? 21'h000008 : 21'h000004;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MINU) begin
    // pseudo_minu/minuw; pipe0_decd.v:482-496
    eu_sel_r = 4'b0001;
    func_r   = {1'b1,1'b1,1'b1,1'b0,word};
    sel_r    = word ? 21'h000008 : 21'h000004;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_ADDSL) begin
    // addsl: imm[1:0]=op[26:25]=canonical imm[1:0]; pipe0_decd.v:125-126,637-641
    eu_sel_r = 4'b0001;
    func_r   = 5'b00111;
    sel_r    = 21'h000020;
    src1_r   = 64'b0;
    imm_r    = {4'b0, immf[1:0]};
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_TST) begin
    // tst: live src1_imm [5:0]=bitidx; pipe0_decd.v:672-676
    eu_sel_r = 4'b0001;
    func_r   = 5'b00101;
    sel_r    = 21'h020000;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_TSTNBZ) begin
    // tstnbz; pipe0_decd.v:652-656
    eu_sel_r = 4'b0001;
    func_r   = 5'b00100;
    sel_r    = 21'h010000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_FF1) begin
    // ff1; pipe0_decd.v:667-671
    eu_sel_r = 4'b0001;
    func_r   = 5'b00110;
    sel_r    = 21'h040000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_FF0) begin
    // ff0; pipe0_decd.v:662-666
    eu_sel_r = 4'b0001;
    func_r   = 5'b00111;
    sel_r    = 21'h040000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_REV && (rmode == `UISA_RM_W32)) begin
    // revw (B32/W32); pipe0_decd.v:677-681
    eu_sel_r = 4'b0001;
    func_r   = 5'b01001;
    sel_r    = 21'h100000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_REV) begin
    // rev; pipe0_decd.v:657-661
    eu_sel_r = 4'b0001;
    func_r   = 5'b01000;
    sel_r    = 21'h080000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MVEQZ) begin
    // mveqz; pipe0_decd.v:682-686
    eu_sel_r = 4'b0001;
    func_r   = 5'b00010;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_MVNEZ) begin
    // mvnez; pipe0_decd.v:687-691
    eu_sel_r = 4'b0001;
    func_r   = 5'b00011;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_ALU && fn == `UISA_FN_LI) begin
    // c.li canonical LI -> LOGIC_CLI, live [5:0]; pipe0_decd.v:237-241,703-705
    eu_sel_r = 4'b0001;
    func_r   = 5'b10000;
    sel_r    = 21'h004000;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_LSL) begin
    // sll/slli/sllw/slliw/c.slli; pipe0_decd.v:294-298,377-381,397-401,422-426,447-451
    eu_sel_r = 4'b0001;
    func_r   = word ? 5'b00100 : 5'b00000;
    sel_r    = word ? 21'h000080 : 21'h000020;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_LSR) begin
    // srl/srli/srlw/srliw/c.srli; pipe0_decd.v:249-253,382-386,402-406,427-431,507-511
    eu_sel_r = 4'b0001;
    func_r   = word ? 5'b00101 : 5'b00001;
    sel_r    = word ? 21'h000100 : 21'h000040;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_ASR) begin
    // sra/srai/sraw/sraiw/c.srai; pipe0_decd.v:254-258,387-391,407-411,432-436,512-516
    eu_sel_r = 4'b0001;
    func_r   = word ? 5'b00111 : 5'b00011;
    sel_r    = word ? 21'h000100 : 21'h000040;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_SHIFT && fn == `UISA_FN_ROTR) begin
    // srri/srriw rotate-right-imm; pipe0_decd.v:642-651
    eu_sel_r = 4'b0001;
    func_r   = word ? 5'b10101 : 5'b10001;
    sel_r    = word ? 21'h000100 : 21'h000040;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_BITFIELD && fn == `UISA_FN_EXT) begin
    // ext: imm[5:0]=imm[11:6](width-1), src1_imm[11:0]={m,l}, m=(width-1+l)&0x3f; pipe0_decd.v:123-126,692-696,109
    eu_sel_r = 4'b0001;
    func_r   = 5'b01110;
    sel_r    = 21'h000200;
    src1_r   = ext_src1;
    imm_r    = immf[11:6];
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_BITFIELD && fn == `UISA_FN_EXTU) begin
    // extu; pipe0_decd.v:697-701
    eu_sel_r = 4'b0001;
    func_r   = 5'b01010;
    sel_r    = 21'h000200;
    src1_r   = ext_src1;
    imm_r    = immf[11:6];
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_FP && fn == `UISA_FN_FMV_F_X && opsz == `UISA_OS_B16) begin
    // fmv.h.x; pipe0_decd.v:622-626
    eu_sel_r = 4'b0001;
    func_r   = 5'b10000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_FP && fn == `UISA_FN_FMV_F_X && opsz == `UISA_OS_B32) begin
    // fmv.w.x; pipe0_decd.v:627-631
    eu_sel_r = 4'b0001;
    func_r   = 5'b00001;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_FP && fn == `UISA_FN_FMV_F_X && opsz == `UISA_OS_B64) begin
    // fmv.d.x; pipe0_decd.v:632-636
    eu_sel_r = 4'b0001;
    func_r   = 5'b00010;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_VECTOR && fn == `UISA_FN_VMV_V_X) begin
    // vmv.vx; pipe0_decd.v:702-706
    eu_sel_r = 4'b0001;
    func_r   = 5'b01000;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_VECTOR && fn == `UISA_FN_VMV_S_X) begin
    // vmv.s.x; pipe0_decd.v:707-711
    eu_sel_r = 4'b0001;
    func_r   = 5'b00100;
    sel_r    = 21'h008000;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_DIV && fn == `UISA_FN_DIV) begin
    // div; pipe0_decd.v:527-565
    eu_sel_r = 4'b0010;
    func_r   = {1'b0,1'b0,1'b1,word,1'b1};
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_DIV && fn == `UISA_FN_DIVU) begin
    // divu; pipe0_decd.v:527-565
    eu_sel_r = 4'b0010;
    func_r   = {1'b0,1'b0,1'b1,word,1'b0};
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_DIV && fn == `UISA_FN_REM) begin
    // rem; pipe0_decd.v:527-565
    eu_sel_r = 4'b0010;
    func_r   = {1'b0,1'b1,1'b0,word,1'b1};
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_INT_DIV && fn == `UISA_FN_REMU) begin
    // remu; pipe0_decd.v:527-565
    eu_sel_r = 4'b0010;
    func_r   = {1'b0,1'b1,1'b0,word,1'b0};
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_ECALL) begin
    // ecall; pipe0_decd.v:567-571 (op[20]=0)
    eu_sel_r = 4'b0100;
    func_r   = 5'b00010;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_EBREAK) begin
    // ebreak; pipe0_decd.v:567-571 (op[20]=1), src1_imm sign-ext op[31:20]=1
    eu_sel_r = 4'b0100;
    func_r   = 5'b00011;
    sel_r    = 21'h0;
    src1_r   = 64'd1;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_SRET) begin
    // sret; pipe0_decd.v:573-579 (op[20]=0)
    eu_sel_r = 4'b1000;
    func_r   = 5'b01000;
    sel_r    = 21'h0;
    src1_r   = 64'h102;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_WFI) begin
    // wfi; pipe0_decd.v:573-579 (op[20]=1)
    eu_sel_r = 4'b1000;
    func_r   = 5'b01001;
    sel_r    = 21'h0;
    src1_r   = 64'h105;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_MRET) begin
    // mret; pipe0_decd.v:580-585
    eu_sel_r = 4'b1000;
    func_r   = 5'b01010;
    sel_r    = 21'h0;
    src1_r   = 64'h302;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_CSR_RW && attrs[9] == 1'b0) begin
    // CSR_RW reg form; pipe0_decd.v:586-603
    eu_sel_r = 4'b1000;
    func_r   = 5'b10000;
    sel_r    = 21'h0;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_CSR_RW && attrs[9] == 1'b1) begin
    // CSR_RW imm form; pipe0_decd.v:604-621
    eu_sel_r = 4'b1000;
    func_r   = 5'b10011;
    sel_r    = 21'h0;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_CSR_RS && attrs[9] == 1'b0) begin
    // CSR_RS reg form; pipe0_decd.v:586-603
    eu_sel_r = 4'b1000;
    func_r   = 5'b10001;
    sel_r    = 21'h0;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_CSR_RS && attrs[9] == 1'b1) begin
    // CSR_RS imm form; pipe0_decd.v:604-621
    eu_sel_r = 4'b1000;
    func_r   = 5'b10100;
    sel_r    = 21'h0;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_CSR_RC && attrs[9] == 1'b0) begin
    // CSR_RC reg form; pipe0_decd.v:586-603
    eu_sel_r = 4'b1000;
    func_r   = 5'b10010;
    sel_r    = 21'h0;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_SYSTEM && fn == `UISA_FN_CSR_RC && attrs[9] == 1'b1) begin
    // CSR_RC imm form; pipe0_decd.v:604-621
    eu_sel_r = 4'b1000;
    func_r   = 5'b10101;
    sel_r    = 21'h0;
    src1_r   = {{52{immf[11]}}, immf[11:0]};
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_VECTOR && fn == `UISA_FN_VSETVLI) begin
    // vsetvli; pipe0_decd.v:712-716
    eu_sel_r = 4'b0100;
    func_r   = 5'b00110;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_VECTOR && fn == `UISA_FN_VSETVL) begin
    // vsetvl; pipe0_decd.v:717-721
    eu_sel_r = 4'b0100;
    func_r   = 5'b00111;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_VECTOR && fn == `UISA_FN_VSETIVLI) begin
    // vsetivli: legacy pipe0 has no row -> default SPECIAL/NOP; pipe0_decd.v:722-726
    eu_sel_r = 4'b0100;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
  else if (oc == `UISA_OC_ILLEGAL) begin
    // canonical ILLEGAL -> legacy 32-bit default SPECIAL/NOP; pipe0_decd.v:722-726
    eu_sel_r = 4'b0100;
    func_r   = 5'b00000;
    sel_r    = 21'h0;
    src1_r   = 64'b0;
    imm_r    = 6'd0;
    tviol_r  = 1'b0;
  end
end

// expt_vld override mirrors legacy pipe0_decd.v:194-198 exactly:
// eu_sel=SPECIAL, func=SPECIAL_NOP, sel=NON_ALU; imm/src1_imm unchanged.
assign eu_sel    = expt_vld ? 4'b0100 : eu_sel_r;
assign func      = expt_vld ? 5'b00000 : func_r;
assign sel       = expt_vld ? 21'h0 : sel_r;
assign imm       = imm_r;
assign src1_imm  = src1_r;
assign type_viol = tviol_r;

wire _unused_ok = &{1'b0, immk, attrs, extf};
endmodule
