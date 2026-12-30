// p2b_checks.vh -- shared proof harness reference checker (included inside tb
// modules). Implements the frozen reachability predicate and consumer-live
// mask from core/rtl/INTEGRATION3-CONTRACT.md §4 / §6, independently of the
// generated mapper RTL source. Counters are module-level integers declared by
// the including testbench.

function exp_tv_p0;
  input [83:0] p2;
  reg [4:0] oc;
  reg [7:0] fn;
  reg [3:0] opsz;
  reg [3:0] rmode;
  reg [31:0] imm;
  reg pcsrc;
  begin
    oc    = p2[`UISA_P2B_OP_CLASS];
    fn    = p2[`UISA_P2B_FUNCTION_ID];
    opsz  = p2[`UISA_P2B_OPERAND_SIZE];
    rmode = p2[`UISA_P2B_RESULT_MODE];
    imm   = p2[`UISA_P2B_IMM];
    pcsrc = p2[`UISA_P2B_PC_SRC];
    if (oc == `UISA_OC_INT_ALU) begin
      if (fn == `UISA_FN_ADD && pcsrc)
        exp_tv_p0 = !((imm[11:0] == 12'h000) || (imm[11:0] == 12'h002) || (imm[11:0] == 12'h004));
      else if ((fn == `UISA_FN_ADD) || (fn == `UISA_FN_SUB) || (fn == `UISA_FN_SLT) ||
               (fn == `UISA_FN_SLTU) || (fn == `UISA_FN_AND) || (fn == `UISA_FN_OR) ||
               (fn == `UISA_FN_XOR) || (fn == `UISA_FN_MOV) || (fn == `UISA_FN_LUI) ||
               (fn == `UISA_FN_MAX) || (fn == `UISA_FN_MAXU) || (fn == `UISA_FN_MIN) ||
               (fn == `UISA_FN_MINU) || (fn == `UISA_FN_ADDSL) || (fn == `UISA_FN_TST) ||
               (fn == `UISA_FN_TSTNBZ) || (fn == `UISA_FN_FF1) || (fn == `UISA_FN_REV) ||
               (fn == `UISA_FN_MVEQZ) || (fn == `UISA_FN_MVNEZ) || (fn == `UISA_FN_FF0) ||
               (fn == `UISA_FN_LI))
        exp_tv_p0 = 1'b0;
      else exp_tv_p0 = 1'b1;
    end
    else if (oc == `UISA_OC_INT_SHIFT) begin
      exp_tv_p0 = !((fn == `UISA_FN_LSL) || (fn == `UISA_FN_LSR) ||
                    (fn == `UISA_FN_ASR) || (fn == `UISA_FN_ROTR));
    end
    else if (oc == `UISA_OC_INT_MUL) exp_tv_p0 = 1'b1;
    else if (oc == `UISA_OC_INT_DIV) begin
      exp_tv_p0 = !((fn == `UISA_FN_DIV) || (fn == `UISA_FN_DIVU) ||
                    (fn == `UISA_FN_REM) || (fn == `UISA_FN_REMU));
    end
    else if (oc == `UISA_OC_BITFIELD) begin
      exp_tv_p0 = !((fn == `UISA_FN_EXT) || (fn == `UISA_FN_EXTU));
    end
    else if (oc == `UISA_OC_SYSTEM) begin
      exp_tv_p0 = !((fn == `UISA_FN_ECALL) || (fn == `UISA_FN_EBREAK) ||
                    (fn == `UISA_FN_SRET) || (fn == `UISA_FN_WFI) ||
                    (fn == `UISA_FN_MRET) || (fn == `UISA_FN_CSR_RW) ||
                    (fn == `UISA_FN_CSR_RS) || (fn == `UISA_FN_CSR_RC));
    end
    else if (oc == `UISA_OC_FP) begin
      // Pass 2d §2.6: only fmv.*.x (FN=FMV_F_X) is pipe0-valid FP; all other
      // live scalar-FP canonical rows are type_viol + safe zero on pipe0.
      exp_tv_p0 = !((fn == `UISA_FN_FMV_F_X) && ((opsz == `UISA_OS_B16) ||
                                                (opsz == `UISA_OS_B32) ||
                                                (opsz == `UISA_OS_B64)));
    end
    else if (oc == `UISA_OC_VECTOR) begin
      exp_tv_p0 = !((fn == `UISA_FN_VSETVLI) || (fn == `UISA_FN_VSETIVLI) ||
                    (fn == `UISA_FN_VSETVL) || (fn == `UISA_FN_VMV_V_X) ||
                    (fn == `UISA_FN_VMV_S_X));
    end
    else if (oc == `UISA_OC_ILLEGAL) exp_tv_p0 = 1'b0;
    else exp_tv_p0 = 1'b1;
  end
endfunction

function exp_tv_p1;
  input [83:0] p2;
  reg [4:0] oc;
  reg [7:0] fn;
  reg [3:0] opsz;
  reg pcsrc;
  begin
    oc    = p2[`UISA_P2B_OP_CLASS];
    fn    = p2[`UISA_P2B_FUNCTION_ID];
    opsz  = p2[`UISA_P2B_OPERAND_SIZE];
    pcsrc = p2[`UISA_P2B_PC_SRC];
    if (oc == `UISA_OC_INT_ALU) begin
      if (fn == `UISA_FN_ADD && pcsrc) exp_tv_p1 = 1'b1;
      else if ((fn == `UISA_FN_ADD) || (fn == `UISA_FN_SUB) || (fn == `UISA_FN_SLT) ||
               (fn == `UISA_FN_SLTU) || (fn == `UISA_FN_AND) || (fn == `UISA_FN_OR) ||
               (fn == `UISA_FN_XOR) || (fn == `UISA_FN_MOV) || (fn == `UISA_FN_LUI) ||
               (fn == `UISA_FN_MAX) || (fn == `UISA_FN_MAXU) || (fn == `UISA_FN_MIN) ||
               (fn == `UISA_FN_MINU) || (fn == `UISA_FN_ADDSL) || (fn == `UISA_FN_TST) ||
               (fn == `UISA_FN_TSTNBZ) || (fn == `UISA_FN_FF1) || (fn == `UISA_FN_REV) ||
               (fn == `UISA_FN_MVEQZ) || (fn == `UISA_FN_MVNEZ) || (fn == `UISA_FN_FF0) ||
               (fn == `UISA_FN_LI))
        exp_tv_p1 = 1'b0;
      else exp_tv_p1 = 1'b1;
    end
    else if (oc == `UISA_OC_INT_SHIFT) begin
      exp_tv_p1 = !((fn == `UISA_FN_LSL) || (fn == `UISA_FN_LSR) ||
                    (fn == `UISA_FN_ASR) || (fn == `UISA_FN_ROTR));
    end
    else if (oc == `UISA_OC_INT_MUL) begin
      exp_tv_p1 = !((fn == `UISA_FN_MUL) || (fn == `UISA_FN_MULH) ||
                    (fn == `UISA_FN_MULHSU) || (fn == `UISA_FN_MULHU) ||
                    (fn == `UISA_FN_MULW));
    end
    else if (oc == `UISA_OC_BITFIELD) begin
      exp_tv_p1 = !((fn == `UISA_FN_EXT) || (fn == `UISA_FN_EXTU));
    end
    else if (oc == `UISA_OC_FP) begin
      // Pass 2d §2.6: only fmv.*.x (FN=FMV_F_X) is pipe1-valid FP; all other
      // live scalar-FP canonical rows are type_viol + safe zero on pipe1.
      exp_tv_p1 = !((fn == `UISA_FN_FMV_F_X) && ((opsz == `UISA_OS_B16) ||
                                                (opsz == `UISA_OS_B32) ||
                                                (opsz == `UISA_OS_B64)));
    end
    else if (oc == `UISA_OC_VECTOR) begin
      exp_tv_p1 = !((fn == `UISA_FN_VMV_V_X) || (fn == `UISA_FN_VMV_S_X));
    end
    else exp_tv_p1 = 1'b1;
  end
endfunction


`include "p2b_hwvld.vh"

// ---- reference live-mask helpers ----
function is_adder_sel;
  input [20:0] s;
  begin
    is_adder_sel = (s == 21'h000001) || (s == 21'h000002) ||
                   (s == 21'h000004) || (s == 21'h000008) ||
                   (s == 21'h000010);
  end
endfunction

task check_p0;
  input        expt;
  input [83:0] p2;
  input [3:0]  map_eu;
  input [4:0]  map_func;
  input [5:0]  map_imm;
  input [20:0] map_sel;
  input [63:0] map_src1;
  input        map_tv;
  input [3:0]  leg_eu;
  input [4:0]  leg_func;
  input [5:0]  leg_imm;
  input [20:0] leg_sel;
  input [63:0] leg_src1;
  input [31:0] raw_op;
  reg          hw_s1v, hw_dv;
  reg          exp_tv;
  reg          cmp_ctrl;
  reg          is_addr, is_lui, is_cli, is_sh64, is_sh32, is_ext, is_tst;
  reg          is_spec_imm, alu_src1_live, src1_live;
  reg [63:0]   src1_mask;
  reg          imm_ext_live, imm_addsl_live;
  reg [5:0]    imm_mask;
  reg          err;
  begin
    n_chk0 = n_chk0 + 1;
    hw_s1v = hw_src1_vld(raw_op, slot_len);
    hw_dv  = hw_dst_vld(raw_op, slot_len);
    if (^{map_eu, map_func, map_imm, map_sel, map_src1} === 1'bx) begin
      n_x_map0 = n_x_map0 + 1;
      if (n_x_map0 <= 8)
        $display("P2B XMAP pipe=0 p2=%h eu=%b f=%b i=%b s=%h si=%h", p2, map_eu, map_func, map_imm, map_sel, map_src1);
    end
    if (^{leg_eu, leg_func, leg_imm, leg_sel, leg_src1} === 1'bx) begin
      n_x_leg0 = n_x_leg0 + 1;
      if (n_x_leg0 <= 8)
        $display("P2B XLEG pipe=0 expt=%b eu=%b f=%b i=%b s=%h si=%h", expt, leg_eu, leg_func, leg_imm, leg_sel, leg_src1);
    end
    exp_tv = exp_tv_p0(p2);
    if (map_tv !== exp_tv) begin
      n_tv_mis0 = n_tv_mis0 + 1;
      if (n_tv_mis0 <= 16)
        $display("P2B TVIOL pipe=0 exp=%b got=%b oc=%0d fn=%h p2=%h", exp_tv, map_tv,
                 p2[`UISA_P2B_OP_CLASS], p2[`UISA_P2B_FUNCTION_ID], p2);
    end
    if ((expt == 1'b0) && (map_tv === 1'b1)) begin
      if (map_eu !== 4'b0 || map_func !== 5'b0 || map_imm !== 6'b0 ||
          map_sel !== 21'b0 || map_src1 !== 64'b0) begin
        n_safe0 = n_safe0 + 1;
        if (n_safe0 <= 8)
          $display("P2B SAFE pipe=0 nonzero on type_viol p2=%h eu=%h f=%h i=%h s=%h si=%h",
                   p2, map_eu, map_func, map_imm, map_sel, map_src1);
      end
    end
    if ((expt == 1'b1) && (map_tv === 1'b1)) begin
      if (map_imm !== 6'b0 || map_src1 !== 64'b0) begin
        n_safe0 = n_safe0 + 1;
        if (n_safe0 <= 8)
          $display("P2B SAFE pipe=0 expt nonzero imm/src1 on type_viol p2=%h i=%h si=%h",
                   p2, map_imm, map_src1);
      end
    end
    if (expt == 1'b1)
      cmp_ctrl = 1'b1;
    else
      cmp_ctrl = (exp_tv == 1'b0) && (p2[`UISA_P2B_OP_CLASS] != `UISA_OC_ILLEGAL);
    if (cmp_ctrl) begin
      n_cmp0 = n_cmp0 + 1;
      err = 1'b0;
      if (map_eu !== leg_eu || map_func !== leg_func || map_sel !== leg_sel) begin
        n_err_ctrl0 = n_err_ctrl0 + 1; err = 1'b1;
        if (n_err_ctrl0 <= 24)
          $display("P2B MISMATCH pipe=0 kind=ctrl expt=%b p2=%h oc=%0d fn=%h map(eu=%b f=%b s=%h) leg(eu=%b f=%b s=%h)",
                   expt, p2, p2[`UISA_P2B_OP_CLASS], p2[`UISA_P2B_FUNCTION_ID],
                   map_eu, map_func, map_sel, leg_eu, leg_func, leg_sel);
      end
      is_addr = is_adder_sel(leg_sel);
      is_lui  = (leg_sel == 21'h002000);
      is_cli  = (leg_sel == 21'h004000);
      is_sh64 = ((leg_sel == 21'h000020) && (leg_func != 5'b00111)) || (leg_sel == 21'h000040);
      is_sh32 = (leg_sel == 21'h000080) || (leg_sel == 21'h000100);
      is_ext  = (leg_sel == 21'h000200);
      is_tst  = (leg_sel == 21'h020000);
      is_spec_imm = (leg_eu == 4'b0100) && ((leg_func == 5'b00100) || (leg_func == 5'b00101));
      alu_src1_live = (leg_eu == 4'b0001) &&
                      (is_addr || is_lui || is_cli || is_sh64 || is_sh32 || is_ext || is_tst);
      src1_live = hw_dv && (is_spec_imm || (!hw_s1v && alu_src1_live));
      src1_mask = (is_lui || is_spec_imm)       ? 64'h0000_0000_000F_FFFF :
                  (is_cli || is_sh64 || is_tst) ? 64'h0000_0000_0000_003F :
                  is_sh32                       ? 64'h0000_0000_0000_001F :
                  is_ext                        ? 64'h0000_0000_0000_0FFF :
                  is_addr                       ? 64'hFFFF_FFFF_FFFF_FFFF :
                                                  64'h0000_0000_0000_0000;
      imm_ext_live   = (leg_sel == 21'h000200);
      imm_addsl_live = (leg_eu == 4'b0001) && (leg_sel == 21'h000020) &&
                       (leg_func == 5'b00111);
      imm_mask = imm_ext_live ? 6'h3F : (imm_addsl_live ? 6'h03 : 6'h00);
      if (imm_mask != 6'h00) begin
        n_live_imm0 = n_live_imm0 + 1;
        if ((map_imm & imm_mask) !== (leg_imm & imm_mask)) begin
          n_err_imm0 = n_err_imm0 + 1; err = 1'b1;
          if (n_err_imm0 <= 24)
            $display("P2B MISMATCH pipe=0 kind=imm expt=%b p2=%h mask=%h map=%h leg=%h",
                     expt, p2, imm_mask, map_imm, leg_imm);
        end
      end
      if (src1_live && (leg_eu == 4'b0100) && (leg_func == 5'b00101) && (raw_op[31:20] != p2[`UISA_P2B_IMM_LO+11:`UISA_P2B_IMM_LO])) begin
        n_acc_div0 = n_acc_div0 + 1; // malformed pseudo-AUIPC opcode (not split_short-produced); accepted divergence
      end else if (src1_live) begin
        n_live_src0 = n_live_src0 + 1;
        if ((map_src1 & src1_mask) !== (leg_src1 & src1_mask)) begin
          n_err_src0 = n_err_src0 + 1; err = 1'b1;
          if (n_err_src0 <= 24)
            $display("P2B MISMATCH pipe=0 kind=src1 expt=%b p2=%h mask=%h map=%h leg=%h src1v=%b dstv=%b",
                     expt, p2, src1_mask, map_src1, leg_src1, hw_s1v, hw_dv);
        end
      end
      if (err) n_err_any0 = n_err_any0 + 1;
    end
  end
endtask

task check_p1;
  input [83:0] p2;
  input [1:0]  map_eu;
  input [4:0]  map_func;
  input [5:0]  map_imm;
  input [7:0]  map_mult;
  input [20:0] map_sel;
  input [63:0] map_src1;
  input        map_tv;
  input [1:0]  leg_eu;
  input [4:0]  leg_func;
  input [5:0]  leg_imm;
  input [7:0]  leg_mult;
  input [20:0] leg_sel;
  input [63:0] leg_src1;
  input [31:0] raw_op;
  reg          hw_s1v, hw_dv;
  reg          exp_tv;
  reg          is_addr, is_lui, is_cli, is_sh64, is_sh32, is_ext, is_tst;
  reg          alu_src1_live, src1_live, mult_live;
  reg [63:0]   src1_mask;
  reg [7:0]    mult_mask;
  reg          imm_ext_live, imm_addsl_live;
  reg [5:0]    imm_mask;
  reg          err;
  begin
    n_chk1 = n_chk1 + 1;
    hw_s1v = hw_src1_vld(raw_op, slot_len);
    hw_dv  = hw_dst_vld(raw_op, slot_len);
    if (^{map_eu, map_func, map_imm, map_mult, map_sel, map_src1} === 1'bx) begin
      n_x_map1 = n_x_map1 + 1;
      if (n_x_map1 <= 8)
        $display("P2B XMAP pipe=1 p2=%h eu=%b f=%b i=%b mf=%h s=%h si=%h",
                 p2, map_eu, map_func, map_imm, map_mult, map_sel, map_src1);
    end
    if (^{leg_eu, leg_func, leg_imm, leg_mult, leg_sel, leg_src1} === 1'bx) begin
      n_x_leg1 = n_x_leg1 + 1;
      if (n_x_leg1 <= 8)
        $display("P2B XLEG pipe=1 eu=%b f=%b i=%b mf=%h s=%h si=%h",
                 leg_eu, leg_func, leg_imm, leg_mult, leg_sel, leg_src1);
    end
    exp_tv = exp_tv_p1(p2);
    if (map_tv !== exp_tv) begin
      n_tv_mis1 = n_tv_mis1 + 1;
      if (n_tv_mis1 <= 16)
        $display("P2B TVIOL pipe=1 exp=%b got=%b oc=%0d fn=%h p2=%h", exp_tv, map_tv,
                 p2[`UISA_P2B_OP_CLASS], p2[`UISA_P2B_FUNCTION_ID], p2);
    end
    if (map_tv === 1'b1) begin
      if (map_eu !== 2'b0 || map_func !== 5'b0 || map_imm !== 6'b0 ||
          map_mult !== 8'b0 || map_sel !== 21'b0 || map_src1 !== 64'b0) begin
        n_safe1 = n_safe1 + 1;
        if (n_safe1 <= 8)
          $display("P2B SAFE pipe=1 nonzero on type_viol p2=%h eu=%h f=%h i=%h mf=%h s=%h si=%h",
                   p2, map_eu, map_func, map_imm, map_mult, map_sel, map_src1);
      end
    end
    if (exp_tv == 1'b0) begin
      n_cmp1 = n_cmp1 + 1;
      err = 1'b0;
      if (map_eu !== leg_eu || map_func !== leg_func || map_sel !== leg_sel) begin
        n_err_ctrl1 = n_err_ctrl1 + 1; err = 1'b1;
        if (n_err_ctrl1 <= 24)
          $display("P2B MISMATCH pipe=1 kind=ctrl p2=%h oc=%0d fn=%h map(eu=%b f=%b s=%h) leg(eu=%b f=%b s=%h)",
                   p2, p2[`UISA_P2B_OP_CLASS], p2[`UISA_P2B_FUNCTION_ID],
                   map_eu, map_func, map_sel, leg_eu, leg_func, leg_sel);
      end
      is_addr = is_adder_sel(leg_sel);
      is_lui  = (leg_sel == 21'h002000);
      is_cli  = (leg_sel == 21'h004000);
      is_sh64 = ((leg_sel == 21'h000020) && (leg_func != 5'b00111)) || (leg_sel == 21'h000040);
      is_sh32 = (leg_sel == 21'h000080) || (leg_sel == 21'h000100);
      is_ext  = (leg_sel == 21'h000200);
      is_tst  = (leg_sel == 21'h020000);
      alu_src1_live = (leg_eu == 2'b01) &&
                      (is_addr || is_lui || is_cli || is_sh64 || is_sh32 || is_ext || is_tst);
      src1_live = hw_dv && !hw_s1v && alu_src1_live;
      src1_mask = is_lui                        ? 64'h0000_0000_000F_FFFF :
                  (is_cli || is_sh64 || is_tst) ? 64'h0000_0000_0000_003F :
                  is_sh32                       ? 64'h0000_0000_0000_001F :
                  is_ext                        ? 64'h0000_0000_0000_0FFF :
                  is_addr                       ? 64'hFFFF_FFFF_FFFF_FFFF :
                                                  64'h0000_0000_0000_0000;
      imm_ext_live   = (leg_sel == 21'h000200);
      imm_addsl_live = (leg_eu == 2'b01) && (leg_sel == 21'h000020) &&
                       (leg_func == 5'b00111);
      imm_mask = imm_ext_live ? 6'h3F : (imm_addsl_live ? 6'h03 : 6'h00);
      mult_live = (leg_eu == 2'b10);
      mult_mask = mult_live ? 8'hFF : 8'h00;
      if (imm_mask != 6'h00) begin
        n_live_imm1 = n_live_imm1 + 1;
        if ((map_imm & imm_mask) !== (leg_imm & imm_mask)) begin
          n_err_imm1 = n_err_imm1 + 1; err = 1'b1;
          if (n_err_imm1 <= 24)
            $display("P2B MISMATCH pipe=1 kind=imm p2=%h mask=%h map=%h leg=%h",
                     p2, imm_mask, map_imm, leg_imm);
        end
      end
      if (src1_live) begin
        n_live_src1 = n_live_src1 + 1;
        if ((map_src1 & src1_mask) !== (leg_src1 & src1_mask)) begin
          n_err_src1 = n_err_src1 + 1; err = 1'b1;
          if (n_err_src1 <= 24)
            $display("P2B MISMATCH pipe=1 kind=src1 p2=%h mask=%h map=%h leg=%h src1v=%b dstv=%b",
                     p2, src1_mask, map_src1, leg_src1, hw_s1v, hw_dv);
        end
      end
      if (mult_live) begin
        n_live_mult1 = n_live_mult1 + 1;
        if ((map_mult & mult_mask) !== (leg_mult & mult_mask)) begin
          n_err_mult1 = n_err_mult1 + 1; err = 1'b1;
          if (n_err_mult1 <= 24)
            $display("P2B MISMATCH pipe=1 kind=mult p2=%h map=%h leg=%h",
                     p2, map_mult, leg_mult);
        end
      end
      if (err) n_err_any1 = n_err_any1 + 1;
    end
  end
endtask
