// tb_p2b_invariance.v -- factorized proof (2b): empirical read-set
// invariance fuzz. For a deterministic sample of V={op31:25,op14:12,op6:2}
// values, perturb non-V opcode bits (op[24:21], op[19:15], op[11:7]; op[20]
// held fixed because pipe0_decd.v:569,576 uses it) and require the legacy
// pipe0/pipe1 control outputs (eu_sel/func/sel/mult_func) unchanged. Also
// require mapper control outputs unchanged whenever the canonical payload's
// control-class fields (op_class/function_id/operand_size/result_mode/
// pc_src/attributes/ext_func) are unchanged (documented canonical-legality
// exceptions where non-V rs fields make a legal word canonical-ILLEGAL are
// counted separately as accepted divergences).
`include "uisa_defs.v"

module tb_p2b_invariance;
  reg  [31:0] op;
  reg         slot_len;
  reg  [3:0]  role;
  reg  [1:0]  fs;
  reg  [2:0]  frm;
  reg         vill;
  reg         cskyee;
  wire [161:0] luop;
  wire [3:0] cf_kind; wire [5:0] exc_class; wire exc_vld;
  wire privileged, serial_before, serial_after; wire [4:0] inst_len;

  ct_idu_uop_rv64 u_adapter(.slot_opcode(op), .slot_length(slot_len),
    .slot_inst_type(10'b0), .slot_split(1'b0), .slot_role(role),
    .cp0_idu_fs(fs), .cp0_idu_frm(frm), .cp0_idu_vill(vill), .cp0_idu_cskyee(cskyee),
    .luop(luop), .cf_kind(cf_kind), .exc_class(exc_class), .exc_vld(exc_vld),
    .privileged(privileged), .serial_before(serial_before),
    .serial_after(serial_after), .inst_len(inst_len));

  wire [83:0] p2 = {luop[`UISA_LUOP_ATTRIBUTES], luop[`UISA_LUOP_PC_SRC],
                    luop[`UISA_LUOP_IMM_KIND], luop[`UISA_LUOP_IMM],
                    luop[`UISA_LUOP_RESULT_MODE], luop[`UISA_LUOP_OPERAND_SIZE],
                    luop[`UISA_LUOP_EXT_FUNC], luop[`UISA_LUOP_FUNCTION_ID],
                    luop[`UISA_LUOP_OP_CLASS]};

  wire [3:0] p0_eu; wire [4:0] p0_fn; wire [5:0] p0_im; wire [20:0] p0_sl; wire [63:0] p0_si; wire p0_tv;
  wire [1:0] p1_eu; wire [4:0] p1_fn; wire [5:0] p1_im; wire [7:0] p1_mf; wire [20:0] p1_sl; wire [63:0] p1_si; wire p1_tv;
  wire [3:0] l0_eu; wire [4:0] l0_fn; wire [5:0] l0_im; wire [20:0] l0_sl; wire [63:0] l0_si;
  wire [1:0] l1_eu; wire [4:0] l1_fn; wire [5:0] l1_im; wire [7:0] l1_mf; wire [20:0] l1_sl; wire [63:0] l1_si;

  ct_idu_uop_p0map u_m0(.p2bx(p2), .expt_vld(1'b0), .eu_sel(p0_eu), .func(p0_fn),
    .imm(p0_im), .sel(p0_sl), .src1_imm(p0_si), .type_viol(p0_tv));
  ct_idu_uop_p1map u_m1(.p2bx(p2), .eu_sel(p1_eu), .func(p1_fn), .imm(p1_im),
    .mult_func(p1_mf), .sel(p1_sl), .src1_imm(p1_si), .type_viol(p1_tv));
  ct_idu_rf_pipe0_decd u_l0(.pipe0_decd_eu_sel(l0_eu), .pipe0_decd_expt_vld(1'b0),
    .pipe0_decd_func(l0_fn), .pipe0_decd_imm(l0_im), .pipe0_decd_opcode(op),
    .pipe0_decd_sel(l0_sl), .pipe0_decd_src1_imm(l0_si));
  ct_idu_rf_pipe1_decd u_l1(.pipe1_decd_eu_sel(l1_eu), .pipe1_decd_func(l1_fn),
    .pipe1_decd_imm(l1_im), .pipe1_decd_mult_func(l1_mf), .pipe1_decd_opcode(op),
    .pipe1_decd_sel(l1_sl), .pipe1_decd_src1_imm(l1_si));

  // canonical control-class fingerprint (mapper read-set invariant)
  wire [49:0] p2_key = {p2[`UISA_P2B_ATTRIBUTES], p2[`UISA_P2B_PC_SRC],
                        p2[`UISA_P2B_RESULT_MODE], p2[`UISA_P2B_OPERAND_SIZE],
                        p2[`UISA_P2B_EXT_FUNC], p2[`UISA_P2B_FUNCTION_ID],
                        p2[`UISA_P2B_OP_CLASS]};

  integer k, j, v, idx;
  reg [14:0] v15;
  reg [9:0]  op20b;
  reg [31:0] base_op, pert_op;
  reg [3:0]  pa, pb;
  reg [4:0]  p1b, p2b;
  reg [3:0]  l0_eu0_r, l1_eu0_r;
  reg [4:0]  l0_fn0_r, l1_fn0_r;
  reg [20:0] l0_sl0_r, l1_sl0_r;
  reg [7:0]  l1_mf0_r;
  reg [3:0]  m0_eu0_r;
  reg [1:0]  m1_eu0_r;
  reg [4:0]  m0_fn0_r, m1_fn0_r;
  reg [20:0] m0_sl0_r, m1_sl0_r;
  reg [7:0]  m1_mf0_r;
  reg [49:0] key0_r;
  integer n_checks, n_viol_leg, n_viol_map, n_key_chg, n_cases;

  initial begin
    slot_len = 1'b1; role = 0; fs = 2'd3; frm = 3'd0; vill = 1'b0; cskyee = 1'b1;
    n_checks = 0; n_viol_leg = 0; n_viol_map = 0; n_key_chg = 0; n_cases = 0;
    for (k = 0; k < 2048; k = k + 1) begin
      v = (k * 257 + (k >> 3) * 19) & 15'h7fff;
      v15 = v[14:0];
      base_op = {v15[14:8], 4'b0000, 1'b0, 5'b00000, v15[7:5],
                 5'b00000, v15[4:0], 2'b11};
      // Base state capture
      op = base_op; #1;
      l0_eu0_r = l0_eu; l0_fn0_r = l0_fn; l0_sl0_r = l0_sl;
      l1_eu0_r = l1_eu; l1_fn0_r = l1_fn; l1_sl0_r = l1_sl; l1_mf0_r = l1_mf;
      m0_eu0_r = p0_eu; m0_fn0_r = p0_fn; m0_sl0_r = p0_sl;
      m1_eu0_r = p1_eu; m1_fn0_r = p1_fn; m1_sl0_r = p1_sl; m1_mf0_r = p1_mf;
      key0_r = p2_key;
      for (j = 1; j < 8; j = j + 1) begin
        pa = (j * 3) & 4'hf; pb = (j * 5 + 1) & 4'hf;
        p1b = (j * 7 + 3) & 5'h1f; p2b = (j * 11 + 9) & 5'h1f;
        pert_op = base_op;
        pert_op[24:21] = pa[3:0];
        pert_op[19:15] = p1b[4:0];
        pert_op[11:7]  = p2b[4:0];
        // op[20] / op[1:0] / V bits unchanged
        op = pert_op; #1; n_cases = n_cases + 1; n_checks = n_checks + 1;
        if (l0_eu !== l0_eu0_r || l0_fn !== l0_fn0_r || l0_sl !== l0_sl0_r ||
            l1_eu !== l1_eu0_r || l1_fn !== l1_fn0_r || l1_sl !== l1_sl0_r ||
            l1_mf !== l1_mf0_r) begin
          n_viol_leg = n_viol_leg + 1;
          if (n_viol_leg <= 8)
            $display("P2B INVARIANCE LEG_FAIL k=%0d j=%0d v=%h op=%h", k, j, v, pert_op);
        end
        if (p2_key !== key0_r) begin
          n_key_chg = n_key_chg + 1;
        end else begin
          if (p0_eu !== m0_eu0_r || p0_fn !== m0_fn0_r || p0_sl !== m0_sl0_r ||
              p1_eu !== m1_eu0_r || p1_fn !== m1_fn0_r || p1_sl !== m1_sl0_r ||
              p1_mf !== m1_mf0_r) begin
            n_viol_map = n_viol_map + 1;
            if (n_viol_map <= 8)
              $display("P2B INVARIANCE MAP_FAIL k=%0d j=%0d v=%h op=%h", k, j, v, pert_op);
          end
        end
      end
    end
    $display("P2B_INVARIANCE SUMMARY v_samples=2048 cases=%0d checks=%0d leg_viol=%0d map_viol=%0d canon_key_changes=%0d",
             n_cases, n_checks, n_viol_leg, n_viol_map, n_key_chg);
    if (n_viol_leg == 0 && n_viol_map == 0)
      $display("P2B_INVARIANCE RESULT PASS");
    else
      $display("P2B_INVARIANCE RESULT FAIL");
    $finish;
  end
endmodule
