// tb_p2b_control32.v -- factorized exhaustive proof (2): 32-bit control.
// Enumerates W = {op[31:25], op[14:12], op[6:2], op[20]} = 2^16 (2^15 V plus
// op[20] extension required by pipe0_decd.v:567-579 ecall/ebreak and sret/wfi
// rows) with op[1:0]=11, checking pipe0 expt_vld in {0,1}; pipe1 is checked
// on every W too (superset of its 2^15 V domain; pipe1 has no op[20] row).
// eu_sel/func/sel (+mult_func on pipe1) live bits are compared against the
// legacy decoders; reachability/type_viol/safe-zero/X-safety are also checked.
// Supports +START=<n> +COUNT=<n> for parallel shards.
`include "uisa_defs.v"

module tb_p2b_control32;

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

  wire [3:0]  p0_eu0;  wire [4:0] p0_fn0;  wire [5:0] p0_im0;
  wire [20:0] p0_sl0;  wire [63:0] p0_si0; wire p0_tv0;
  wire [3:0]  p0_eu1;  wire [4:0] p0_fn1;  wire [5:0] p0_im1;
  wire [20:0] p0_sl1;  wire [63:0] p0_si1; wire p0_tv1;
  wire [1:0]  p1_eu;   wire [4:0] p1_fn;   wire [5:0] p1_im;
  wire [7:0]  p1_mf;   wire [20:0] p1_sl;  wire [63:0] p1_si; wire p1_tv;

  wire [3:0]  l0_eu0; wire [4:0] l0_fn0; wire [5:0] l0_im0;
  wire [20:0] l0_sl0; wire [63:0] l0_si0;
  wire [3:0]  l0_eu1; wire [4:0] l0_fn1; wire [5:0] l0_im1;
  wire [20:0] l0_sl1; wire [63:0] l0_si1;
  wire [1:0]  l1_eu;  wire [4:0] l1_fn;  wire [5:0] l1_im;
  wire [7:0]  l1_mf;  wire [20:0] l1_sl; wire [63:0] l1_si;

  ct_idu_uop_p0map u_p0m0(.p2bx(p2), .expt_vld(1'b0), .eu_sel(p0_eu0),
    .func(p0_fn0), .imm(p0_im0), .sel(p0_sl0), .src1_imm(p0_si0), .type_viol(p0_tv0));
  ct_idu_uop_p0map u_p0m1(.p2bx(p2), .expt_vld(1'b1), .eu_sel(p0_eu1),
    .func(p0_fn1), .imm(p0_im1), .sel(p0_sl1), .src1_imm(p0_si1), .type_viol(p0_tv1));
  ct_idu_uop_p1map u_p1m(.p2bx(p2), .eu_sel(p1_eu), .func(p1_fn),
    .imm(p1_im), .mult_func(p1_mf), .sel(p1_sl), .src1_imm(p1_si), .type_viol(p1_tv));

  ct_idu_rf_pipe0_decd u_l0m0(.pipe0_decd_eu_sel(l0_eu0), .pipe0_decd_expt_vld(1'b0),
    .pipe0_decd_func(l0_fn0), .pipe0_decd_imm(l0_im0), .pipe0_decd_opcode(op),
    .pipe0_decd_sel(l0_sl0), .pipe0_decd_src1_imm(l0_si0));
  ct_idu_rf_pipe0_decd u_l0m1(.pipe0_decd_eu_sel(l0_eu1), .pipe0_decd_expt_vld(1'b1),
    .pipe0_decd_func(l0_fn1), .pipe0_decd_imm(l0_im1), .pipe0_decd_opcode(op),
    .pipe0_decd_sel(l0_sl1), .pipe0_decd_src1_imm(l0_si1));
  ct_idu_rf_pipe1_decd u_l1m(.pipe1_decd_eu_sel(l1_eu), .pipe1_decd_func(l1_fn),
    .pipe1_decd_imm(l1_im), .pipe1_decd_mult_func(l1_mf), .pipe1_decd_opcode(op),
    .pipe1_decd_sel(l1_sl), .pipe1_decd_src1_imm(l1_si));

  integer start, count, idx, lim;
  reg [14:0] v15;
  reg op20b;
  integer n_chk0, n_x_map0, n_x_leg0, n_tv_mis0, n_safe0, n_cmp0;
  integer n_err_ctrl0, n_live_imm0, n_err_imm0, n_live_src0, n_err_src0, n_err_any0;
  integer n_chk1, n_x_map1, n_x_leg1, n_tv_mis1, n_safe1, n_cmp1;
  integer n_err_ctrl1, n_live_imm1, n_err_imm1, n_live_src1, n_err_src1;
  integer n_live_mult1, n_err_mult1, n_err_any1;
  integer n_acc_div0;

`include "p2b_checks.vh"

  initial begin
    if (!$value$plusargs("START=%d", start)) start = 0;
    if (!$value$plusargs("COUNT=%d", count)) count = 65536;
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
      v15 = idx[15:1];
      op20b = idx[0];
      op = {v15[14:8], 4'b0000, op20b, 5'b00000, v15[7:5],
            5'b00000, v15[4:0], 2'b11};
      #1;
      check_p0(1'b0, p2, p0_eu0, p0_fn0, p0_im0, p0_sl0, p0_si0, p0_tv0,
               l0_eu0, l0_fn0, l0_im0, l0_sl0, l0_si0, src1v, op);
      check_p0(1'b1, p2, p0_eu1, p0_fn1, p0_im1, p0_sl1, p0_si1, p0_tv1,
               l0_eu1, l0_fn1, l0_im1, l0_sl1, l0_si1, src1v, op);
      check_p1(p2, p1_eu, p1_fn, p1_im, p1_mf, p1_sl, p1_si, p1_tv,
               l1_eu, l1_fn, l1_im, l1_mf, l1_sl, l1_si, src1v, op);
    end
    $display("P2B_CONTROL32 SUMMARY start=%0d count=%0d acc_div0=%0d p0_chk=%0d p0_cmp=%0d p0_live_imm=%0d p0_live_src=%0d p0_err_ctrl=%0d p0_err_imm=%0d p0_err_src=%0d p0_err_any=%0d p0_tv_mis=%0d p0_safe=%0d p0_x_map=%0d p0_x_leg=%0d | p1_chk=%0d p1_cmp=%0d p1_live_imm=%0d p1_live_src=%0d p1_live_mult=%0d p1_err_ctrl=%0d p1_err_imm=%0d p1_err_src=%0d p1_err_mult=%0d p1_err_any=%0d p1_tv_mis=%0d p1_safe=%0d p1_x_map=%0d p1_x_leg=%0d",
      start, count, n_acc_div0, n_chk0, n_cmp0, n_live_imm0, n_live_src0, n_err_ctrl0, n_err_imm0, n_err_src0, n_err_any0, n_tv_mis0, n_safe0, n_x_map0, n_x_leg0,
      n_chk1, n_cmp1, n_live_imm1, n_live_src1, n_live_mult1, n_err_ctrl1, n_err_imm1, n_err_src1, n_err_mult1, n_err_any1, n_tv_mis1, n_safe1, n_x_map1, n_x_leg1);
    if (n_chk0 == 2*count && n_chk1 == count &&
        (n_err_any0 + n_err_any1 + n_tv_mis0 + n_tv_mis1 + n_safe0 + n_safe1 +
         n_x_map0 + n_x_map1 + n_x_leg0 + n_x_leg1) == 0)
      $display("P2B_CONTROL32 RESULT PASS");
    else
      $display("P2B_CONTROL32 RESULT FAIL");
    $finish;
  end
endmodule
