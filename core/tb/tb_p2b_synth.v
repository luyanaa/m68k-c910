// tb_p2b_synth.v -- factorized proof (5): synthetic/context corpus:
// pseudo-AUIPC (proper split_short rewritten words), AMO-split synthetic
// min/max ALU ops (role=AMO_ALU), fence/sync rewrite forms, fs/frm/vill/
// cskyee context variants, canonical-ILLEGAL-but-legacy-defined rows,
// compressed alias rows, and explicit expt_vld override semantics
// (eu/func/sel forced SPECIAL/NOP/NON_ALU; imm/src1_imm untouched).
`include "uisa_defs.v"

module tb_p2b_synth;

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

  integer n_chk0, n_x_map0, n_x_leg0, n_tv_mis0, n_safe0, n_cmp0;
  integer n_err_ctrl0, n_live_imm0, n_err_imm0, n_live_src0, n_err_src0, n_err_any0;
  integer n_chk1, n_x_map1, n_x_leg1, n_tv_mis1, n_safe1, n_cmp1;
  integer n_err_ctrl1, n_live_imm1, n_err_imm1, n_live_src1, n_err_src1;
  integer n_live_mult1, n_err_mult1, n_err_any1;
  integer n_acc_div0;
  integer n_synth, n_expt_touch, n_expt_ctrl_fail;

`include "p2b_checks.vh"

  task run_vec;
    input [31:0] op_i;
    input        len_i;
    input [3:0]  role_i;
    input [1:0]  fs_i;
    input [2:0]  frm_i;
    input        vill_i;
    input        csky_i;
    begin
      op = op_i; slot_len = len_i; role = role_i;
      fs = fs_i; frm = frm_i; vill = vill_i; cskyee = csky_i;
      #1;
      n_synth = n_synth + 1;
      // expt_vld override must not touch imm/src1_imm
      if (p0_im1 !== p0_im0 || p0_si1 !== p0_si0) begin
        n_expt_touch = n_expt_touch + 1;
        if (n_expt_touch <= 8)
          $display("P2B SYNTH EXPT_TOUCH op=%h im0=%h im1=%h si0=%h si1=%h",
                   op, p0_im0, p0_im1, p0_si0, p0_si1);
      end
      if (p0_eu1 !== 4'b0100 || p0_fn1 !== 5'b00000 || p0_sl1 !== 21'h0) begin
        n_expt_ctrl_fail = n_expt_ctrl_fail + 1;
        if (n_expt_ctrl_fail <= 8)
          $display("P2B SYNTH EXPT_CTRL op=%h eu1=%h fn1=%h sel1=%h",
                   op, p0_eu1, p0_fn1, p0_sl1);
      end
      check_p0(1'b0, p2, p0_eu0, p0_fn0, p0_im0, p0_sl0, p0_si0, p0_tv0,
               l0_eu0, l0_fn0, l0_im0, l0_sl0, l0_si0, src1v, op);
      check_p0(1'b1, p2, p0_eu1, p0_fn1, p0_im1, p0_sl1, p0_si1, p0_tv1,
               l0_eu1, l0_fn1, l0_im1, l0_sl1, l0_si1, src1v, op);
      check_p1(p2, p1_eu, p1_fn, p1_im, p1_mf, p1_sl, p1_si, p1_tv,
               l1_eu, l1_fn, l1_im, l1_mf, l1_sl, l1_si, src1v, op);
    end
  endtask

  integer k, rd, f7, f3, sh;
  integer ok_ctx;

  initial begin
    n_chk0=0; n_x_map0=0; n_x_leg0=0; n_tv_mis0=0; n_safe0=0; n_cmp0=0;
    n_err_ctrl0=0; n_live_imm0=0; n_err_imm0=0; n_live_src0=0; n_err_src0=0; n_err_any0=0;
    n_chk1=0; n_x_map1=0; n_x_leg1=0; n_tv_mis1=0; n_safe1=0; n_cmp1=0;
    n_err_ctrl1=0; n_live_imm1=0; n_err_imm1=0; n_live_src1=0; n_err_src1=0;
    n_live_mult1=0; n_err_mult1=0; n_err_any1=0;
    n_acc_div0=0;
    n_synth=0; n_expt_touch=0; n_expt_ctrl_fail=0;

    // 1. pseudo-AUIPC proper split_short rewritten words (imm=4 32-bit,
    //    imm=2 compressed c.jalr piece), rd variants, roles normal/pseudo.
    for (rd = 0; rd < 32; rd = rd + 7) begin
      run_vec((32'd4 << 20) | (rd[4:0] << 7) | 32'h1f, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
      run_vec((32'd4 << 20) | (rd[4:0] << 7) | 32'h1f, 1'b1, 4'd1, 2'd3, 3'd0, 1'b0, 1'b1);
      run_vec((32'd2 << 20) | (rd[4:0] << 7) | 32'h1f, 1'b0, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
      run_vec((32'd2 << 20) | (rd[4:0] << 7) | 32'h1f, 1'b0, 4'd1, 2'd3, 3'd0, 1'b0, 1'b1);
    end

    // 2. AMO-split synthetic ALU min/max ops (role=AMO_ALU=6).
    for (k = 0; k < 2; k = k + 1) begin // 0: OP 0x33 64-bit, 1: OP-32 0x3B
      for (f7 = 0; f7 < 2; f7 = f7 + 1) begin // 0100000 min, 0110000 max
        for (f3 = 2; f3 < 4; f3 = f3 + 1) begin
          for (rd = 0; rd < 32; rd = rd + 15) begin
            op = 0;
            op[31:25] = (f7 == 0) ? 7'b0100000 : 7'b0110000;
            op[19:15] = rd[4:0];
            op[14:12] = f3[2:0];
            op[11:7]  = rd[4:0];
            op[6:0]   = (k == 0) ? 7'h33 : 7'h3b;
            run_vec(op, 1'b1, 4'd6, 2'd3, 3'd0, 1'b0, 1'b1);
          end
        end
      end
    end

    // 2b. multiply forms: standard MUL/MULH/MULHSU/MULHU/MULW and T-Head
    //     mula/muls/mulaw/mulsw/mulah/mulsh (all 11 mult_func encodings).
    for (k = 0; k < 4; k = k + 1) begin // OP 0x33 funct3 0..3
      op = 0;
      op[31:25] = 7'b0000001;
      op[24:20] = 5'(k + 1);
      op[19:15] = 5'(31 - k);
      op[14:12] = k[2:0];
      op[11:7]  = 5'(k + 2);
      op[6:0]   = 7'h33;
      run_vec(op, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    end
    op = 0; op[31:25]=7'b0000001; op[14:12]=3'b000; op[11:7]=5'd5; op[6:0]=7'h3b;
    run_vec(op, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1); // mulw
    for (k = 0; k < 6; k = k + 1) begin // custom mula..mulsh
      op = 0;
      case (k)
        0: op[31:25] = 7'b0010000;
        1: op[31:25] = 7'b0010001;
        2: op[31:25] = 7'b0010010;
        3: op[31:25] = 7'b0010011;
        4: op[31:25] = 7'b0010100;
        default: op[31:25] = 7'b0010101;
      endcase
      op[24:20] = 5'(k + 3);
      op[19:15] = 5'(k + 7);
      op[14:12] = 3'b001;
      op[11:7]  = 5'(k + 1);
      op[6:0]   = 7'h0b; // custom-0
      run_vec(op, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    end

    // 3. fence / sync rewrite forms (pipe0/1 unreachable BARRIER).
    run_vec(32'h0000000f, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec(32'h0000100f, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec(32'h0ff0000f, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec(32'h01b0000b, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b0);
    run_vec(32'h01b0000b, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);

    // 4. fs/frm/vill context variants: fmv widths with fs=3 vs fs=0
    run_vec((7'b1111010<<25)|(5'd2<<15)|(5'd5<<7)|7'h53, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec((7'b1111000<<25)|(5'd2<<15)|(5'd5<<7)|7'h53, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec((7'b1111001<<25)|(5'd5<<15)|(5'd7<<7)|7'h53, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec((7'b1111001<<25)|(5'd5<<15)|(5'd7<<7)|7'h53, 1'b1, 4'd0, 2'd0, 3'd0, 1'b0, 1'b1);
    // frm variants on an FP form requiring rm=frm
    run_vec((7'b0000000<<25)|(5'd0<<15)|(3'b000<<12)|(5'd1<<7)|7'h53, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    // vsetvli/vsetvl/vsetivli/vmv under vill=0 and vill=1
    run_vec((1<<20)|(3'b111<<12)|(1<<7)|7'h57, 1'b1, 4'd0, 2'd3, 3'd0, 1'b1, 1'b1);
    run_vec(32'hc0007057, 1'b1, 4'd0, 2'd3, 3'd0, 1'b1, 1'b1);
    run_vec(32'h80007057, 1'b1, 4'd0, 2'd3, 3'd0, 1'b1, 1'b1);
    run_vec((7'b0101111<<25)|(5'd1<<15)|(3'b100<<12)|(5'd1<<7)|7'h57, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec((7'b0101111<<25)|(5'd1<<15)|(3'b100<<12)|(5'd1<<7)|7'h57, 1'b1, 4'd0, 2'd3, 3'd0, 1'b1, 1'b1);
    run_vec((7'b0011011<<25)|(5'd2<<20)|(3'b110<<12)|(5'd1<<7)|7'h57, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);

    // 5. cskyee context variants: addsl / ext legal cskyee=1 vs cskyee=0
    for (sh = 0; sh < 4; sh = sh + 1) begin
      op = 0;
      op[26:25] = sh[1:0];
      op[24:20] = 5'd0;
      op[14:12] = 3'b001;
      op[6:0]   = 7'h0b;
      run_vec(op, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
      run_vec(op, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b0);
    end
    run_vec((6'd20<<26)|(6'd4<<20)|(3'b010<<12)|7'h0b, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec((6'd20<<26)|(6'd4<<20)|(3'b011<<12)|7'h0b, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);

    // 6. canonical-ILLEGAL-but-legacy-defined rows and compressed aliases
    run_vec(32'h00000073, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1); // ecall
    run_vec(32'h00100073, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1); // ebreak
    run_vec(32'h10200073, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1); // sret
    run_vec(32'h10500073, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1); // wfi
    run_vec(32'h30200073, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1); // mret
    run_vec(32'h9002, 1'b0, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);     // c.ebreak
    run_vec(32'h8002, 1'b0, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);     // c.jr x0 reserved
    run_vec(32'h9002, 1'b0, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);     // c.ebreak expt
    run_vec(32'h0000001f, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1); // malformed pseudo (accepted)

    // 7. src1_imm reconstruction boundary/wrap cases for ext (m<l wrap)
    run_vec((6'd5<<26)|(6'd20<<20)|(3'b010<<12)|7'h0b, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);
    run_vec((6'd63<<26)|(6'd0<<20)|(3'b011<<12)|7'h0b, 1'b1, 4'd0, 2'd3, 3'd0, 1'b0, 1'b1);

    $display("P2B_SYNTH SUMMARY synth=%0d expt_touch=%0d expt_ctrl_fail=%0d acc_div0=%0d p0_chk=%0d p0_cmp=%0d p0_live_imm=%0d p0_live_src=%0d p0_err_ctrl=%0d p0_err_imm=%0d p0_err_src=%0d p0_err_any=%0d p0_tv_mis=%0d p0_safe=%0d p0_x_map=%0d p0_x_leg=%0d | p1_chk=%0d p1_cmp=%0d p1_live_imm=%0d p1_live_src=%0d p1_live_mult=%0d p1_err_ctrl=%0d p1_err_imm=%0d p1_err_src=%0d p1_err_mult=%0d p1_err_any=%0d p1_tv_mis=%0d p1_safe=%0d p1_x_map=%0d p1_x_leg=%0d",
      n_synth, n_expt_touch, n_expt_ctrl_fail, n_acc_div0,
      n_chk0, n_cmp0, n_live_imm0, n_live_src0, n_err_ctrl0, n_err_imm0, n_err_src0, n_err_any0, n_tv_mis0, n_safe0, n_x_map0, n_x_leg0,
      n_chk1, n_cmp1, n_live_imm1, n_live_src1, n_live_mult1, n_err_ctrl1, n_err_imm1, n_err_src1, n_err_mult1, n_err_any1, n_tv_mis1, n_safe1, n_x_map1, n_x_leg1);
    if (n_expt_touch == 0 && n_expt_ctrl_fail == 0 &&
        (n_err_any0 + n_err_any1 + n_tv_mis0 + n_tv_mis1 + n_safe0 + n_safe1 +
         n_x_map0 + n_x_map1 + n_x_leg0 + n_x_leg1) == 0)
      $display("P2B_SYNTH RESULT PASS");
    else
      $display("P2B_SYNTH RESULT FAIL");
    $finish;
  end
endmodule
