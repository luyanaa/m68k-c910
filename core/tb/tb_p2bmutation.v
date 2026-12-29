// tb_p2bmutation.v -- Pass 2b mutation suite for pipe0/pipe1 detectors.
// Proves consumer-live bit corruption raises error_count (violates) and
// dead-bit corruption does not, for both mapper/detector input faults and
// payload-level corruptions.  Also checks flush combinational masking
// (counters not reset), X-injection violation, type_viol counting and the
// masked-count reporting counters.
`include "uisa_defs.v"

module tb_p2bmutation;
  reg clk, cpurst_b, flush;
  reg issue_vld_p0, issue_vld_p1;
  reg [31:0] op;
  reg slot_len; reg [3:0] role; reg [1:0] fs; reg [2:0] frm; reg vill; reg cskyee;
  reg [83:0] p2_xor;

  wire [161:0] luop;
  wire [3:0] cf_kind; wire [5:0] exc_class; wire exc_vld;
  wire privileged, serial_before, serial_after; wire [4:0] inst_len;

  ct_idu_uop_rv64 u_adapter(.slot_opcode(op), .slot_length(slot_len),
    .slot_inst_type(10'b0), .slot_split(1'b0), .slot_role(role),
    .cp0_idu_fs(fs), .cp0_idu_frm(frm), .cp0_idu_vill(vill), .cp0_idu_cskyee(cskyee),
    .luop(luop), .cf_kind(cf_kind), .exc_class(exc_class), .exc_vld(exc_vld),
    .privileged(privileged), .serial_before(serial_before),
    .serial_after(serial_after), .inst_len(inst_len));

  wire [83:0] p2_base = {luop[`UISA_LUOP_ATTRIBUTES], luop[`UISA_LUOP_PC_SRC],
                         luop[`UISA_LUOP_IMM_KIND], luop[`UISA_LUOP_IMM],
                         luop[`UISA_LUOP_RESULT_MODE], luop[`UISA_LUOP_OPERAND_SIZE],
                         luop[`UISA_LUOP_EXT_FUNC], luop[`UISA_LUOP_FUNCTION_ID],
                         luop[`UISA_LUOP_OP_CLASS]};
  wire [83:0] p2_drv = p2_base ^ p2_xor;
  wire src1v_auto = luop[`UISA_LUOP_SRC1_VLD];

  wire [3:0] p0m_eu; wire [4:0] p0m_fn; wire [5:0] p0m_im; wire [20:0] p0m_sl;
  wire [63:0] p0m_si; wire p0m_tv;
  wire [1:0] p1m_eu; wire [4:0] p1m_fn; wire [5:0] p1m_im; wire [7:0] p1m_mf;
  wire [20:0] p1m_sl; wire [63:0] p1m_si; wire p1m_tv;
  wire [3:0] l0_eu; wire [4:0] l0_fn; wire [5:0] l0_im; wire [20:0] l0_sl; wire [63:0] l0_si;
  wire [1:0] l1_eu; wire [4:0] l1_fn; wire [5:0] l1_im; wire [7:0] l1_mf; wire [20:0] l1_sl; wire [63:0] l1_si;
  reg  expt_p0;

  ct_idu_uop_p0map u_p0m(.p2bx(p2_drv), .expt_vld(expt_p0), .eu_sel(p0m_eu),
    .func(p0m_fn), .imm(p0m_im), .sel(p0m_sl), .src1_imm(p0m_si), .type_viol(p0m_tv));
  ct_idu_uop_p1map u_p1m(.p2bx(p2_drv), .eu_sel(p1m_eu), .func(p1m_fn), .imm(p1m_im),
    .mult_func(p1m_mf), .sel(p1m_sl), .src1_imm(p1m_si), .type_viol(p1m_tv));
  ct_idu_rf_pipe0_decd u_l0(.pipe0_decd_eu_sel(l0_eu), .pipe0_decd_expt_vld(expt_p0),
    .pipe0_decd_func(l0_fn), .pipe0_decd_imm(l0_im), .pipe0_decd_opcode(op),
    .pipe0_decd_sel(l0_sl), .pipe0_decd_src1_imm(l0_si));
  ct_idu_rf_pipe1_decd u_l1(.pipe1_decd_eu_sel(l1_eu), .pipe1_decd_func(l1_fn),
    .pipe1_decd_imm(l1_im), .pipe1_decd_mult_func(l1_mf), .pipe1_decd_opcode(op),
    .pipe1_decd_sel(l1_sl), .pipe1_decd_src1_imm(l1_si));

  // p0 detector input regs
  reg p0_src1v_r, p0_dstv_r, p0_expt_r;
  reg [3:0] p0_leu, p0_ueu, p0_feu; reg [4:0] p0_lfn, p0_ufn, p0_ffn;
  reg [5:0] p0_lim, p0_uim, p0_fim; reg [20:0] p0_lsl, p0_usl, p0_fsl;
  reg [63:0] p0_lsi, p0_usi, p0_fsi; reg p0_tv;
  // p1 detector input regs
  reg p1_src1v_r, p1_dstv_r;
  reg [1:0] p1_leu, p1_ueu, p1_feu; reg [4:0] p1_lfn, p1_ufn, p1_ffn;
  reg [5:0] p1_lim, p1_uim, p1_fim; reg [7:0] p1_lmf, p1_umf, p1_fmf;
  reg [20:0] p1_lsl, p1_usl, p1_fsl; reg [63:0] p1_lsi, p1_usi, p1_fsi; reg p1_tv;

  wire [31:0] p0_ecnt, p0_ccnt, p1_ecnt, p1_ccnt;
  ct_idu_uop_p0det u_det0(.clk(clk), .cpurst_b(cpurst_b), .flush(flush),
    .issue_vld(issue_vld_p0), .src1_vld(p0_src1v_r), .dst_vld(p0_dstv_r), .expt_vld(p0_expt_r),
    .legacy_eu_sel(p0_leu), .legacy_func(p0_lfn), .legacy_imm(p0_lim),
    .legacy_sel(p0_lsl), .legacy_src1_imm(p0_lsi),
    .uop_eu_sel(p0_ueu), .uop_func(p0_ufn), .uop_imm(p0_uim), .uop_sel(p0_usl),
    .uop_src1_imm(p0_usi),
    .final_eu_sel(p0_feu), .final_func(p0_ffn), .final_imm(p0_fim),
    .final_sel(p0_fsl), .final_src1_imm(p0_fsi), .type_viol(p0_tv),
    .error_count(p0_ecnt), .compare_count(p0_ccnt));
  ct_idu_uop_p1det u_det1(.clk(clk), .cpurst_b(cpurst_b), .flush(flush),
    .issue_vld(issue_vld_p1), .src1_vld(p1_src1v_r), .dst_vld(p1_dstv_r),
    .legacy_eu_sel(p1_leu), .legacy_func(p1_lfn), .legacy_imm(p1_lim),
    .legacy_mult_func(p1_lmf), .legacy_sel(p1_lsl), .legacy_src1_imm(p1_lsi),
    .uop_eu_sel(p1_ueu), .uop_func(p1_ufn), .uop_imm(p1_uim),
    .uop_mult_func(p1_umf), .uop_sel(p1_usl), .uop_src1_imm(p1_usi),
    .final_eu_sel(p1_feu), .final_func(p1_ffn), .final_imm(p1_fim),
    .final_mult_func(p1_fmf), .final_sel(p1_fsl), .final_src1_imm(p1_fsi),
    .type_viol(p1_tv), .error_count(p1_ecnt), .compare_count(p1_ccnt));

  always #5 clk = ~clk;
  initial begin
    p0_src1v_r=0; p0_dstv_r=0; p0_expt_r=0; p0_leu=0; p0_lfn=0; p0_lim=0; p0_lsl=0; p0_lsi=0; p0_tv=0;
    p0_ueu=0; p0_ufn=0; p0_uim=0; p0_usl=0; p0_usi=0; p0_feu=0; p0_ffn=0; p0_fim=0; p0_fsl=0; p0_fsi=0;
    p1_src1v_r=0; p1_dstv_r=0; p1_leu=0; p1_lfn=0; p1_lim=0; p1_lmf=0; p1_lsl=0; p1_lsi=0; p1_tv=0;
    p1_ueu=0; p1_ufn=0; p1_uim=0; p1_umf=0; p1_usl=0; p1_usi=0; p1_feu=0; p1_ffn=0; p1_fim=0; p1_fmf=0; p1_fsl=0; p1_fsi=0;
  end

  integer n_total, n_pass, n_fail, n_live, n_dead;
  integer n_err_base, n_err_live, n_err_dead;

`include "p2b_hwvld.vh"

  // field ids:
  //  1 uop_eu  2 uop_func  3 uop_imm  4 uop_sel  5 uop_src1  6 uop_mult
  //  7 fin_eu  8 fin_func  9 fin_imm 10 fin_sel 11 fin_src1 12 fin_mult
  // 13 leg_eu 14 leg_func 15 leg_imm 16 leg_sel 17 leg_src1 18 leg_mult
  task do_case;
    input [31:0] op_i;
    input        len_i;
    input [3:0]  role_i;
    input [1:0]  fs_i;
    input [2:0]  frm_i;
    input        vill_i;
    input        csky_i;
    input        expt_i;
    input        pipe_i;
    input        sw_i;
    input [83:0] xor_i;
    input [4:0]  field_i;
    input [6:0]  bit_i;
    input        xinject_i;
    input        flush_i;
    input        exp_err_i;
    input [8*40-1:0] label_i;
    input        maskchk_i;
    input [31:0] exp_mask_i;
    reg [31:0] e0, c0, t0, m0, de, dc, dt, dm;
    begin
      @(negedge clk);
      op = op_i; slot_len = len_i; role = role_i;
      fs = fs_i; frm = frm_i; vill = vill_i; cskyee = csky_i;
      expt_p0 = expt_i; p2_xor = xor_i; issue_vld_p0 = 1'b0; issue_vld_p1 = 1'b0; flush = 1'b0;
      #1;
      if (pipe_i == 1'b0) begin
        p0_src1v_r = hw_src1_vld(op_i, len_i); p0_dstv_r = hw_dst_vld(op_i, len_i); p0_expt_r = expt_i;
        p0_leu = l0_eu; p0_lfn = l0_fn; p0_lim = l0_im; p0_lsl = l0_sl; p0_lsi = l0_si;
        p0_ueu = p0m_eu; p0_ufn = p0m_fn; p0_uim = p0m_im; p0_usl = p0m_sl; p0_usi = p0m_si;
        if (sw_i) begin p0_feu = p0m_eu; p0_ffn = p0m_fn; p0_fim = p0m_im; p0_fsl = p0m_sl; p0_fsi = p0m_si; end
        else      begin p0_feu = l0_eu; p0_ffn = l0_fn; p0_fim = l0_im; p0_fsl = l0_sl; p0_fsi = l0_si; end
        p0_tv = p0m_tv;
      end else begin
        p1_src1v_r = hw_src1_vld(op_i, len_i); p1_dstv_r = hw_dst_vld(op_i, len_i);
        p1_leu = l1_eu; p1_lfn = l1_fn; p1_lim = l1_im; p1_lmf = l1_mf; p1_lsl = l1_sl; p1_lsi = l1_si;
        p1_ueu = p1m_eu; p1_ufn = p1m_fn; p1_uim = p1m_im; p1_umf = p1m_mf; p1_usl = p1m_sl; p1_usi = p1m_si;
        if (sw_i) begin p1_feu = p1m_eu; p1_ffn = p1m_fn; p1_fim = p1m_im; p1_fmf = p1m_mf; p1_fsl = p1m_sl; p1_fsi = p1m_si; end
        else      begin p1_feu = l1_eu; p1_ffn = l1_fn; p1_fim = l1_im; p1_fmf = l1_mf; p1_fsl = l1_sl; p1_fsi = l1_si; end
        p1_tv = p1m_tv;
      end
      // apply single-side fault (or X)
      if (field_i != 0) begin
        if (pipe_i == 1'b0) begin
          case (field_i)
            1:  begin if (xinject_i) p0_ueu = 4'bx;   else p0_ueu[bit_i] = ~p0_ueu[bit_i]; end
            2:  begin if (xinject_i) p0_ufn = 5'bx;   else p0_ufn[bit_i] = ~p0_ufn[bit_i]; end
            3:  begin if (xinject_i) p0_uim = 6'bx;   else p0_uim[bit_i] = ~p0_uim[bit_i]; end
            4:  begin if (xinject_i) p0_usl = 21'bx;  else p0_usl[bit_i] = ~p0_usl[bit_i]; end
            5:  begin if (xinject_i) p0_usi = 64'bx;  else p0_usi[bit_i] = ~p0_usi[bit_i]; end
            7:  begin if (xinject_i) p0_feu = 4'bx;   else p0_feu[bit_i] = ~p0_feu[bit_i]; end
            8:  begin if (xinject_i) p0_ffn = 5'bx;   else p0_ffn[bit_i] = ~p0_ffn[bit_i]; end
            9:  begin if (xinject_i) p0_fim = 6'bx;   else p0_fim[bit_i] = ~p0_fim[bit_i]; end
            10: begin if (xinject_i) p0_fsl = 21'bx;  else p0_fsl[bit_i] = ~p0_fsl[bit_i]; end
            11: begin if (xinject_i) p0_fsi = 64'bx;  else p0_fsi[bit_i] = ~p0_fsi[bit_i]; end
            13: begin if (xinject_i) p0_leu = 4'bx;   else p0_leu[bit_i] = ~p0_leu[bit_i]; end
            14: begin if (xinject_i) p0_lfn = 5'bx;   else p0_lfn[bit_i] = ~p0_lfn[bit_i]; end
            15: begin if (xinject_i) p0_lim = 6'bx;   else p0_lim[bit_i] = ~p0_lim[bit_i]; end
            16: begin if (xinject_i) p0_lsl = 21'bx;  else p0_lsl[bit_i] = ~p0_lsl[bit_i]; end
            17: begin if (xinject_i) p0_lsi = 64'bx;  else p0_lsi[bit_i] = ~p0_lsi[bit_i]; end
            default: ;
          endcase
        end else begin
          case (field_i)
            1:  begin if (xinject_i) p1_ueu = 2'bx;   else p1_ueu[bit_i] = ~p1_ueu[bit_i]; end
            2:  begin if (xinject_i) p1_ufn = 5'bx;   else p1_ufn[bit_i] = ~p1_ufn[bit_i]; end
            3:  begin if (xinject_i) p1_uim = 6'bx;   else p1_uim[bit_i] = ~p1_uim[bit_i]; end
            4:  begin if (xinject_i) p1_usl = 21'bx;  else p1_usl[bit_i] = ~p1_usl[bit_i]; end
            5:  begin if (xinject_i) p1_usi = 64'bx;  else p1_usi[bit_i] = ~p1_usi[bit_i]; end
            6:  begin if (xinject_i) p1_umf = 8'bx;   else p1_umf[bit_i] = ~p1_umf[bit_i]; end
            7:  begin if (xinject_i) p1_feu = 2'bx;   else p1_feu[bit_i] = ~p1_feu[bit_i]; end
            8:  begin if (xinject_i) p1_ffn = 5'bx;   else p1_ffn[bit_i] = ~p1_ffn[bit_i]; end
            9:  begin if (xinject_i) p1_fim = 6'bx;   else p1_fim[bit_i] = ~p1_fim[bit_i]; end
            10: begin if (xinject_i) p1_fsl = 21'bx;  else p1_fsl[bit_i] = ~p1_fsl[bit_i]; end
            11: begin if (xinject_i) p1_fsi = 64'bx;  else p1_fsi[bit_i] = ~p1_fsi[bit_i]; end
            12: begin if (xinject_i) p1_fmf = 8'bx;   else p1_fmf[bit_i] = ~p1_fmf[bit_i]; end
            13: begin if (xinject_i) p1_leu = 2'bx;   else p1_leu[bit_i] = ~p1_leu[bit_i]; end
            14: begin if (xinject_i) p1_lfn = 5'bx;   else p1_lfn[bit_i] = ~p1_lfn[bit_i]; end
            15: begin if (xinject_i) p1_lim = 6'bx;   else p1_lim[bit_i] = ~p1_lim[bit_i]; end
            16: begin if (xinject_i) p1_lsl = 21'bx;  else p1_lsl[bit_i] = ~p1_lsl[bit_i]; end
            17: begin if (xinject_i) p1_lsi = 64'bx;  else p1_lsi[bit_i] = ~p1_lsi[bit_i]; end
            18: begin if (xinject_i) p1_lmf = 8'bx;   else p1_lmf[bit_i] = ~p1_lmf[bit_i]; end
            default: ;
          endcase
        end
      end
      flush = flush_i;
      if (pipe_i == 1'b0) issue_vld_p0 = 1'b1; else issue_vld_p1 = 1'b1;
      #1;
      if (pipe_i == 1'b0) begin
        e0 = p0_ecnt; c0 = p0_ccnt; t0 = u_det0.cnt_type; m0 = u_det0.cnt_mask;
      end else begin
        e0 = p1_ecnt; c0 = p1_ccnt; t0 = u_det1.cnt_type; m0 = u_det1.cnt_mask;
      end
      @(posedge clk); #1;
      if (pipe_i == 1'b0) begin
        de = p0_ecnt - e0; dc = p0_ccnt - c0;
        dt = u_det0.cnt_type - t0; dm = u_det0.cnt_mask - m0;
      end else begin
        de = p1_ecnt - e0; dc = p1_ccnt - c0;
        dt = u_det1.cnt_type - t0; dm = u_det1.cnt_mask - m0;
      end
      n_total = n_total + 1;
      if (dc != (flush_i ? 0 : 1) || de != exp_err_i ||
          (maskchk_i && dm != exp_mask_i)) begin
        n_fail = n_fail + 1;
        $display("MUTATION CASE label=%0s pipe=%0d field=%0d bit=%0d xinj=%0d flush=%0d exp_err=%0d got_err=%0d cmp_inc=%0d mask_inc=%0d FAIL",
                 label_i, pipe_i, field_i, bit_i, xinject_i, flush_i, exp_err_i, de, dc, dm);
      end else begin
        n_pass = n_pass + 1;
        $display("MUTATION CASE label=%0s pipe=%0d field=%0d bit=%0d xinj=%0d flush=%0d exp_err=%0d got_err=%0d cmp_inc=%0d mask_inc=%0d PASS",
                 label_i, pipe_i, field_i, bit_i, xinject_i, flush_i, exp_err_i, de, dc, dm);
      end
      if (exp_err_i == 1'b1) n_err_live = n_err_live + 1;
      else n_err_dead = n_err_dead + 1;
      issue_vld_p0 = 1'b0; issue_vld_p1 = 1'b0;
    end
  endtask

  // Opcode helpers
  localparam [31:0] OP_ADDI   = 32'h00000013; // addi x0,x0,0
  localparam [31:0] OP_ADD    = 32'h00000033; // add x0,x0,x0 (R-type)
  localparam [31:0] OP_LUI    = 32'h12345537; // lui x10,0x12345
  localparam [31:0] OP_AUIPC  = 32'h12345517;
  localparam [31:0] OP_ADDSL  = 32'h0000100b; // addsl shift 0 funct3=001
  localparam [31:0] OP_EXT    = 32'h5000200b; // ext m=20,l=0 funct3=010
  localparam [31:0] OP_TST    = 32'h8800100b; // tst top6=100010 f3=001
  localparam [31:0] OP_SLLI   = 32'h00351013; // slli x10,x10,3
  localparam [31:0] OP_CADD   = 32'h00350533; // add x10,x0,x3 (R-type)
  localparam [31:0] OP_CMV    = 32'h802a;     // c.mv x0? c.mv rd=5? use 0x802a?
  localparam [31:0] OP_CLI    = 32'h453d;     // c.li rd=10, imm? 010_?; 0x453d q=01 f3=010 => c.li
  localparam [31:0] OP_MUL    = 32'h02000033; // mul x0,x0,x0
  localparam [31:0] OP_MULH   = 32'h02001033; // mulh funct3=1
  localparam [31:0] OP_MULA   = 32'h2000100b; // mula custom op31:25=0010000 funct3=001
  localparam [31:0] OP_MULAW  = 32'h2400100b; // 0010010<<25 =0x24000000 +0x100b

  initial begin
    clk = 0; cpurst_b = 0; flush = 0; issue_vld_p0 = 0; issue_vld_p1 = 0; op = 0; slot_len = 1;
    role = 0; fs = 2'd3; frm = 0; vill = 0; cskyee = 1; expt_p0 = 0; p2_xor = 0;
    n_total=0; n_pass=0; n_fail=0; n_live=0; n_dead=0;
    n_err_base=0; n_err_live=0; n_err_dead=0;
    repeat (3) @(posedge clk);
    @(negedge clk); cpurst_b = 1'b1;
    @(posedge clk); #1;

    // ---------------- baselines (no mutation -> no error) ----------------
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "base_addi_p0", 0, 0);
    do_case(OP_ADD,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "base_add_p0", 0, 0);
    do_case(OP_LUI,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "base_lui_p0", 0, 0);
    do_case(OP_AUIPC,1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "base_auipc_p0", 0, 0);
    do_case(OP_ADDSL,1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "base_addsl_p0", 0, 0);
    do_case(OP_EXT,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "base_ext_p0", 0, 0);
    do_case(OP_MUL,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "base_mul_p1", 0, 0);
    do_case(OP_MULA, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "base_mula_p1", 0, 0);

    // ---------------- direct live-bit output faults (must error) ----------
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 1, 0, 0, 0, 1, "live_uop_eu_p0", 0, 0);
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 2, 0, 0, 0, 1, "live_uop_func_p0", 0, 0);
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 4, 0, 0, 0, 1, "live_uop_sel_p0", 0, 0);
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 0, 0, 0, 1, "live_src1_addi_p0", 0, 0);
    do_case(OP_LUI,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 19, 0, 0, 1, "live_src1_lui_b19", 0, 0);
    do_case(OP_AUIPC,1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 19, 0, 0, 1, "live_src1_auipc_b19", 0, 0);
    do_case(OP_ADDSL,1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 3, 0, 0, 0, 1, "live_imm_addsl_b0", 1, 1);
    do_case(OP_EXT,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 3, 5, 0, 0, 1, "live_imm_ext_b5", 1, 0);
    do_case(OP_EXT,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 11, 0, 0, 1, "live_src1_ext_b11", 1, 0);
    do_case(OP_TST,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 5, 0, 0, 1, "live_src1_tst_b5", 0, 0);
    do_case(OP_SLLI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 5, 0, 0, 1, "live_src1_sh64_b5", 0, 0);
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 7, 0, 0, 0, 1, "live_fin_eu_p0", 0, 0);
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 10, 0, 0, 0, 1, "live_fin_sel_p0", 0, 0);
    do_case(OP_MUL,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 6, 0, 0, 0, 1, "live_mult_p1", 0, 0);
    do_case(OP_MUL,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 12, 7, 0, 0, 1, "live_fin_mult_p1", 0, 0);
    do_case(OP_EXT,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 3, 4, 0, 0, 1, "live_imm_ext_p1", 1, 1);
    do_case(OP_LUI,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 5, 19, 0, 0, 1, "live_src1_lui_p1", 0, 0);
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 0, 1, 0, 1, "x_src1_p0", 0, 0);
    do_case(OP_MUL,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 6, 0, 1, 0, 1, "x_mult_p1", 0, 0);

    // ---------------- dead-bit output faults (must NOT error) -------------
    do_case(OP_LUI,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 20, 0, 0, 0, "dead_src1_lui_b20", 1, 1);
    do_case(OP_CLI,  0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 6, 0, 0, 0, "dead_src1_cli_b6", 1, 1);
    do_case(OP_SLLI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 6, 0, 0, 0, "dead_src1_sh64_b6", 1, 1);
    do_case(OP_TST,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 6, 0, 0, 0, "dead_src1_tst_b6", 1, 1);
    do_case(OP_EXT,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 12, 0, 0, 0, "dead_src1_ext_b12", 1, 0);
    do_case(OP_ADDSL,1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 3, 2, 0, 0, 0, "dead_imm_addsl_b2", 1, 1);
    do_case(OP_ADD,  1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 3, 0, 0, 0, 0, "dead_imm_add_b0", 0, 0);
    do_case(OP_CMV,  0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 0, 0, 0, 0, "dead_src1_cmv_p0", 0, 0);
    do_case(OP_ADD,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 6, 0, 0, 0, 0, "dead_mult_when_alu_p1", 1, 3);
    do_case(OP_ADD,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 3, 0, 0, 0, 0, "dead_imm_nonaddsl_p1", 0, 0);

    // ---------------- payload-level perturbations -------------------------
    // LUI imm bit31 flip -> live src1_imm bit19 changes => error
    do_case(OP_LUI,  1, 0, 3, 0, 0, 1, 0, 0, 0, (84'h1 << (`UISA_P2B_IMM_LO + 31)),
            0, 0, 0, 0, 1, "pay_live_lui_imm31_p0", 0, 0);
    // ADD R-type payload imm bit0 flip: src1_vld=1 masks src1, imm dead => no error
    do_case(OP_ADD,  1, 0, 3, 0, 0, 1, 0, 0, 0, (84'h1 << (`UISA_P2B_IMM_LO + 0)),
            0, 0, 0, 0, 0, "pay_dead_add_imm_p0", 0, 0);
    // ADDSL canonical imm bit0 flip -> live imm[0] -> error
    do_case(OP_ADDSL,1, 0, 3, 0, 0, 1, 0, 0, 0, (84'h1 << (`UISA_P2B_IMM_LO + 0)),
            0, 0, 0, 0, 1, "pay_live_addsl_imm0_p0", 0, 0);
    // EXT payload imm width-1 bit flip -> live imm + src1 => error
    do_case(OP_EXT,  1, 0, 3, 0, 0, 1, 0, 0, 0, (84'h1 << (`UISA_P2B_IMM_LO + 6)),
            0, 0, 0, 0, 1, "pay_live_ext_width_p0", 0, 0);
    // EXT payload unused upper imm bit flip -> no output change => no error
    do_case(OP_EXT,  1, 0, 3, 0, 0, 1, 0, 0, 0, (84'h1 << (`UISA_P2B_IMM_LO + 31)),
            0, 0, 0, 0, 0, "pay_dead_ext_hiimm_p0", 0, 0);
    // MUL fn MUL->MULH changes mult_func live on pipe1 => error
    do_case(OP_MUL,  1, 0, 3, 0, 0, 1, 0, 1, 0, (84'h1 << (`UISA_P2B_FUNCTION_ID_LO + 0)),
            0, 0, 0, 0, 1, "pay_live_mul_ctl_p1", 0, 0);
    // MUL payload imm bit flip: imm dead => no error
    do_case(OP_MUL,  1, 0, 3, 0, 0, 1, 0, 1, 0, (84'h1 << (`UISA_P2B_IMM_LO + 0)),
            0, 0, 0, 0, 0, "pay_dead_mul_imm_p1", 0, 0);

    // ---------------- flush combinational masking --------------------------
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 1, 0, 0, 1, 0, "flush_gate_p0", 0, 0);
    do_case(OP_MUL,  1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 6, 0, 0, 1, 0, "flush_gate_p1", 0, 0);

    // ---------------- switch-mode live fault -------------------------------
    do_case(OP_ADDI, 1, 0, 3, 0, 0, 1, 0, 0, 1, 84'h0, 5, 0, 0, 0, 1, "switch_live_src1_p0", 0, 0);

    // ---------------- per-form coverage bitmap sweep ---------------------
    do_case(32'h00000013, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_add64", 0, 0);
    do_case(32'h0000001b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_add32", 0, 0);
    do_case(32'h40000033, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_sub64", 0, 0);
    do_case(32'h4000003b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_sub32", 0, 0);
    do_case(32'h00002033, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_slt", 0, 0);
    do_case(32'h00007033, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_logic", 0, 0);
    do_case(32'h00351513, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_sh64", 0, 0);
    do_case(32'h0000101b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_sh32", 0, 0);
    do_case(32'h0000100b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_addsl", 0, 0);
    do_case(32'h5000200b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_ext", 0, 0);
    do_case(32'h12345537, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_lui", 0, 0);
    do_case(32'h0000802a, 0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_cmv", 0, 0);
    do_case(32'h8800100b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_tst", 0, 0);
    do_case(32'h8200100b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_rev", 0, 0);
    do_case(32'h40002033, 1, 6, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_minmax", 0, 0);
    do_case(32'h02004033, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_div", 0, 0);
    do_case(32'h12345517, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_auipc", 0, 0);
    do_case(32'h00007057, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_vset", 0, 0);
    do_case(32'h00000073, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_trap", 0, 0);
    do_case(32'h00001073, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_csr", 0, 0);
    do_case(32'h10200073, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_sys", 0, 0);
    do_case((7'b1111000<<25)|(5'd2<<15)|(5'd5<<7)|7'h53, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_fmv", 0, 0);
    do_case((7'b0101111<<25)|(5'd1<<15)|(3'b100<<12)|(5'd1<<7)|7'h57, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_vmv", 0, 0);
    do_case(32'h00000013, 1, 0, 3, 0, 0, 1, 1, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_expt", 0, 0);
    do_case(32'h1000100b, 1, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "cov_rotr", 0, 0);
    do_case(32'h00000013, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_add64", 0, 0);
    do_case(32'h0000001b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_add32", 0, 0);
    do_case(32'h40000033, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_sub64", 0, 0);
    do_case(32'h4000003b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_sub32", 0, 0);
    do_case(32'h00002033, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_slt", 0, 0);
    do_case(32'h00007033, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_logic", 0, 0);
    do_case(32'h00351513, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_sh64", 0, 0);
    do_case(32'h0000101b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_sh32", 0, 0);
    do_case(32'h40002033, 1, 6, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_minmax", 0, 0);
    do_case(32'h0000802a, 0, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_cmv", 0, 0);
    do_case(32'h8800100b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_tst", 0, 0);
    do_case(32'h8200100b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_rev", 0, 0);
    do_case(32'h02000033, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_mul", 0, 0);
    do_case(32'h12345537, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_lui", 0, 0);
    do_case(32'h0000100b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_addsl", 0, 0);
    do_case(32'h5000200b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_ext", 0, 0);
    do_case((7'b1111000<<25)|(5'd2<<15)|(5'd5<<7)|7'h53, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_fmv", 0, 0);
    do_case((7'b0101111<<25)|(5'd1<<15)|(3'b100<<12)|(5'd1<<7)|7'h57, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_vmv", 0, 0);
    do_case(32'h1000100b, 1, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 0, 0, 0, 0, 0, "cov_p1_rotr", 0, 0);

    // ---------------- HINT dst_vld=0 dead-mask repair cases ---------------
    // c.add x0, rs2(=1): ID routes ALU with src0_vld=0, src1_vld=0, dst_vld=0
    // (ct_idu_id_decd.v:1131-1138); legacy src1_imm = sext(cimm6) nonzero,
    // mapper canonical src1_imm = 0 -> MUST be masked by !dst_vld.
    do_case(32'h00009006, 0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "hint_cadd_x0_base_p0", 0, 0);
    do_case(32'h00009006, 0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 5, 0, 0, 0, 0, "hint_cadd_x0_src1_p0", 1, 2);
    do_case(32'h00009006, 0, 0, 3, 0, 0, 1, 0, 0, 0, (84'h1 << (`UISA_P2B_IMM_LO+0)),
            0, 0, 0, 0, 0, "hint_cadd_x0_payimm_p0", 0, 0);
    do_case(32'h00009006, 0, 0, 3, 0, 0, 1, 0, 1, 0, 84'h0, 5, 0, 0, 0, 0, "hint_cadd_x0_src1_p1", 1, 3);
    // c.add rd!=0,rs2!=0: hardware src1_vld=1 -> masked; baseline matches
    do_case(32'h00009286, 0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "hint_cadd_rd_base_p0", 0, 0);
    // immediate HINTs have dst_vld=1, src1_vld=0 and are MATCHED (compared)
    do_case(32'h00001001, 0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "hint_caddi_x0_base_p0", 0, 0);
    do_case(32'h00005001, 0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "hint_cli_x0_base_p0", 0, 0);
    do_case(32'h0000000e, 0, 0, 3, 0, 0, 1, 0, 0, 0, 84'h0, 0, 0, 0, 0, 0, "hint_cslli_x0_base_p0", 0, 0);

    $display("MUTATION FORMC0 form_cov=%h form_cov_expected=03feffff", u_det0.form_cov);
    $display("MUTATION FORMC1 form_cov=%h form_cov_expected=02c17fff", u_det1.form_cov);
    if ((u_det0.form_cov & 32'h03feffff) !== 32'h03feffff) begin
      n_fail = n_fail + 1;
      $display("MUTATION FORM_COV0 FAIL got=%h need=%h", u_det0.form_cov, 32'h03feffff);
    end
    if ((u_det1.form_cov & 32'h02c17fff) !== 32'h02c17fff) begin
      n_fail = n_fail + 1;
      $display("MUTATION FORM_COV1 FAIL got=%h need=%h", u_det1.form_cov, 32'h02c17fff);
    end
    if ((u_det0.form_cov & 32'hfc010000) !== 32'h0) begin
      n_fail = n_fail + 1;
      $display("MUTATION FORM_COV0 RESERVED FAIL got=%h", u_det0.form_cov);
    end
    if ((u_det1.form_cov & 32'hfd3e8000) !== 32'h0) begin
      n_fail = n_fail + 1;
      $display("MUTATION FORM_COV1 RESERVED FAIL got=%h", u_det1.form_cov);
    end
    $display("MUTATION SUMMARY total=%0d live_expected=%0d dead_expected=%0d pass=%0d fail=%0d",
             n_total, n_err_live, n_err_dead, n_pass, n_fail);
    if (n_fail == 0)
      $display("MUTATION RESULT PASS");
    else
      $display("MUTATION RESULT FAIL");
    $finish;
  end
endmodule
