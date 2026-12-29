// tb_p2b_src1_sel1.v -- factorized exhaustive proof (4b): src1_imm sel1
// per-form domains: every immediate-taking pipe0/pipe1 legacy form x full
// 2^12 op[31:20] field.  Forms cover OP-IMM, OP-IMM-32, T-Head custom
// (ext/extu and funct3=1 ALU/shift/unary/mul-acc), CSR reg/imm, SYSTEM.
// Non-legal op[31:20] values are checked for canonical ILLEGAL handling and
// accepted-divergence bookkeeping; legal reachable forms are live-compared.
// Supports +START=<n> +COUNT=<n> for parallel shards.
`include "uisa_defs.v"

module tb_p2b_src1_sel1;

  reg  [31:0] op;
  reg         slot_len;
  reg  [3:0]  role;
  reg  [1:0]  fs;
  reg  [2:0]  frm;
  reg         vill;
  reg         cskyee;

  wire [161:0] luop;
  wire [3:0]   cf_kind;
  wire [5:0]   exc_class;
  wire         exc_vld, privileged, serial_before, serial_after;
  wire [4:0]   inst_len;

  ct_idu_uop_rv64 u_adapter(
    .slot_opcode(op), .slot_length(slot_len), .slot_inst_type(10'b0),
    .slot_split(1'b0), .slot_role(role),
    .cp0_idu_fs(fs), .cp0_idu_frm(frm), .cp0_idu_vill(vill),
    .cp0_idu_cskyee(cskyee),
    .luop(luop), .cf_kind(cf_kind), .exc_class(exc_class), .exc_vld(exc_vld),
    .privileged(privileged), .serial_before(serial_before),
    .serial_after(serial_after), .inst_len(inst_len)
  );

  wire [83:0] p2 = {luop[`UISA_LUOP_ATTRIBUTES], luop[`UISA_LUOP_PC_SRC],
                    luop[`UISA_LUOP_IMM_KIND], luop[`UISA_LUOP_IMM],
                    luop[`UISA_LUOP_RESULT_MODE], luop[`UISA_LUOP_OPERAND_SIZE],
                    luop[`UISA_LUOP_EXT_FUNC], luop[`UISA_LUOP_FUNCTION_ID],
                    luop[`UISA_LUOP_OP_CLASS]};
  wire src1v = luop[`UISA_LUOP_SRC1_VLD];

  wire [3:0]  p0_eu;  wire [4:0] p0_fn;  wire [5:0] p0_im;
  wire [20:0] p0_sl;  wire [63:0] p0_si; wire p0_tv;
  wire [1:0]  p1_eu;  wire [4:0] p1_fn;  wire [5:0] p1_im;
  wire [7:0]  p1_mf;  wire [20:0] p1_sl; wire [63:0] p1_si; wire p1_tv;
  wire [3:0]  l0_eu;  wire [4:0] l0_fn;  wire [5:0] l0_im;
  wire [20:0] l0_sl;  wire [63:0] l0_si;
  wire [1:0]  l1_eu;  wire [4:0] l1_fn;  wire [5:0] l1_im;
  wire [7:0]  l1_mf;  wire [20:0] l1_sl; wire [63:0] l1_si;

  ct_idu_uop_p0map u_p0m(.p2bx(p2), .expt_vld(1'b0), .eu_sel(p0_eu),
    .func(p0_fn), .imm(p0_im), .sel(p0_sl), .src1_imm(p0_si), .type_viol(p0_tv));
  ct_idu_uop_p1map u_p1m(.p2bx(p2), .eu_sel(p1_eu), .func(p1_fn),
    .imm(p1_im), .mult_func(p1_mf), .sel(p1_sl), .src1_imm(p1_si), .type_viol(p1_tv));
  ct_idu_rf_pipe0_decd u_l0(.pipe0_decd_eu_sel(l0_eu), .pipe0_decd_expt_vld(1'b0),
    .pipe0_decd_func(l0_fn), .pipe0_decd_imm(l0_im), .pipe0_decd_opcode(op),
    .pipe0_decd_sel(l0_sl), .pipe0_decd_src1_imm(l0_si));
  ct_idu_rf_pipe1_decd u_l1(.pipe1_decd_eu_sel(l1_eu), .pipe1_decd_func(l1_fn),
    .pipe1_decd_imm(l1_im), .pipe1_decd_mult_func(l1_mf), .pipe1_decd_opcode(op),
    .pipe1_decd_sel(l1_sl), .pipe1_decd_src1_imm(l1_si));

  function [19:0] form_low20;
    input integer f;
    reg [2:0] f3;
    reg [6:0] opc;
    begin
      case (f)
        0:  begin f3=3'd0; opc=7'h13; end // addi
        1:  begin f3=3'd2; opc=7'h13; end // slti
        2:  begin f3=3'd3; opc=7'h13; end // sltiu
        3:  begin f3=3'd4; opc=7'h13; end // xori
        4:  begin f3=3'd6; opc=7'h13; end // ori
        5:  begin f3=3'd7; opc=7'h13; end // andi
        6:  begin f3=3'd1; opc=7'h13; end // slli
        7:  begin f3=3'd5; opc=7'h13; end // srli/srai
        8:  begin f3=3'd0; opc=7'h1b; end // addiw
        9:  begin f3=3'd1; opc=7'h1b; end // slliw
        10: begin f3=3'd5; opc=7'h1b; end // srliw/sraiw
        11: begin f3=3'd2; opc=7'h0b; end // ext
        12: begin f3=3'd3; opc=7'h0b; end // extu
        13: begin f3=3'd1; opc=7'h0b; end // custom ALU/shift/unary/mulacc
        14: begin f3=3'd1; opc=7'h73; end // csrrw
        15: begin f3=3'd2; opc=7'h73; end // csrrs
        16: begin f3=3'd3; opc=7'h73; end // csrrc
        17: begin f3=3'd5; opc=7'h73; end // csrwi
        18: begin f3=3'd6; opc=7'h73; end // csrsi
        19: begin f3=3'd7; opc=7'h73; end // csrci
        20: begin f3=3'd0; opc=7'h73; end // ecall/ebreak/sret/wfi/mret/sfence
        default: begin f3=3'd0; opc=7'h13; end
      endcase
      form_low20 = {5'b00000, f3, 5'b00000, opc};
    end
  endfunction

  integer start, count, idx, lim, nforms;
  integer f;
  reg [11:0] imm12;
  reg [19:0] low20;
  integer n_chk0, n_x_map0, n_x_leg0, n_tv_mis0, n_safe0, n_cmp0;
  integer n_err_ctrl0, n_live_imm0, n_err_imm0, n_live_src0, n_err_src0, n_err_any0;
  integer n_chk1, n_x_map1, n_x_leg1, n_tv_mis1, n_safe1, n_cmp1;
  integer n_err_ctrl1, n_live_imm1, n_err_imm1, n_live_src1, n_err_src1;
  integer n_live_mult1, n_err_mult1, n_err_any1;
  integer n_acc_div0;

`include "p2b_checks.vh"

  initial begin
    nforms = 21;
    if (!$value$plusargs("START=%d", start)) start = 0;
    if (!$value$plusargs("COUNT=%d", count)) count = 21*4096;
    lim = start + count;
    slot_len = 1'b1; role = 0;
    fs = 2'd3; frm = 3'd0; vill = 1'b0; cskyee = 1'b1;
    n_chk0=0; n_x_map0=0; n_x_leg0=0; n_tv_mis0=0; n_safe0=0; n_cmp0=0;
    n_err_ctrl0=0; n_live_imm0=0; n_err_imm0=0; n_live_src0=0; n_err_src0=0; n_err_any0=0;
    n_chk1=0; n_x_map1=0; n_x_leg1=0; n_tv_mis1=0; n_safe1=0; n_cmp1=0;
    n_err_ctrl1=0; n_live_imm1=0; n_err_imm1=0; n_live_src1=0; n_err_src1=0;
    n_live_mult1=0; n_err_mult1=0; n_err_any1=0;
    n_acc_div0=0;

    for (idx = start; idx < lim; idx = idx + 1) begin
      f = idx / 4096;
      imm12 = idx[11:0];
      low20 = form_low20(f);
      op = {imm12, low20};
      #1;
      check_p0(1'b0, p2, p0_eu, p0_fn, p0_im, p0_sl, p0_si, p0_tv,
               l0_eu, l0_fn, l0_im, l0_sl, l0_si, src1v, op);
      check_p1(p2, p1_eu, p1_fn, p1_im, p1_mf, p1_sl, p1_si, p1_tv,
               l1_eu, l1_fn, l1_im, l1_mf, l1_sl, l1_si, src1v, op);
    end
    $display("P2B_SRC1_SEL1 SUMMARY start=%0d count=%0d acc_div0=%0d p0_chk=%0d p0_cmp=%0d p0_live_imm=%0d p0_live_src=%0d p0_err_ctrl=%0d p0_err_imm=%0d p0_err_src=%0d p0_err_any=%0d p0_tv_mis=%0d p0_safe=%0d p0_x_map=%0d p0_x_leg=%0d | p1_chk=%0d p1_cmp=%0d p1_live_imm=%0d p1_live_src=%0d p1_live_mult=%0d p1_err_ctrl=%0d p1_err_imm=%0d p1_err_src=%0d p1_err_mult=%0d p1_err_any=%0d p1_tv_mis=%0d p1_safe=%0d p1_x_map=%0d p1_x_leg=%0d",
      start, count, n_acc_div0, n_chk0, n_cmp0, n_live_imm0, n_live_src0, n_err_ctrl0, n_err_imm0, n_err_src0, n_err_any0, n_tv_mis0, n_safe0, n_x_map0, n_x_leg0,
      n_chk1, n_cmp1, n_live_imm1, n_live_src1, n_live_mult1, n_err_ctrl1, n_err_imm1, n_err_src1, n_err_mult1, n_err_any1, n_tv_mis1, n_safe1, n_x_map1, n_x_leg1);
    if (n_chk0 == count && n_chk1 == count &&
        (n_err_any0 + n_err_any1 + n_tv_mis0 + n_tv_mis1 + n_safe0 + n_safe1 +
         n_x_map0 + n_x_map1 + n_x_leg0 + n_x_leg1) == 0)
      $display("P2B_SRC1_SEL1 RESULT PASS");
    else
      $display("P2B_SRC1_SEL1 RESULT FAIL");
    $finish;
  end
endmodule
