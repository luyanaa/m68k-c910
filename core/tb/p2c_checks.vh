// p2c_checks.vh -- shared Pass 2c exhaustive proof checker table.
// Included inside the testbench module body. Implements the frozen
// pipe3/pipe4 classification, SC mask predicate, safe-zero and full-compare
// semantics from core/rtl/INTEGRATION4-CONTRACT.md §4/§5/§6. The comparison
// field table and SC predicate are identical to ct_idu_uop_p3det/p4det.

// Packed bus layouts (LSB first):
// P3 (39 bits): atomic[0] sign_extend[1] inst_type[3:2] inst_size[5:4]
//   inst_fls[6] lsfifo[7] off_0_extend[8] inst_ldr[9] offset[21:10]
//   offset_plus[34:22] shift[38:35]
// P4 (50 bits): atomic[0] st[1] inst_type[3:2] inst_size[5:4]
//   fence_mode[9:6] icc[10] inst_flush[11] inst_mode[13:12]
//   inst_share[14] mmu_req[15] inst_fls[16] inst_str[17] lsfifo[18]
//   off_0_extend[19] offset[31:20] offset_plus[44:32] shift[48:45]
//   sync_fence[49]
// SC masked P4 fields: fence_mode[9:6] | icc[10] | inst_mode[13:12]
localparam [49:0] P2C_P4_ALL     = 50'h3FFFFFFFFFFFF;
localparam [49:0] P2C_P4_SC_MASK = 50'h000000037C0;

function p2c_sc_pred;
  input        atomic;
  input [1:0]  inst_type;
  begin
    p2c_sc_pred = (atomic === 1'b1) && (inst_type === 2'b01);
  end
endfunction

function p2c_p4_subop_valid;
  input [5:0] s;
  begin
    case (s)
      6'h02, 6'h01, 6'h03, 6'h22, 6'h21, 6'h23,
      6'h26, 6'h25, 6'h27, 6'h24, 6'h2A, 6'h29,
      6'h28, 6'h2B, 6'h10, 6'h11, 6'h30, 6'h38,
      6'h16, 6'h15, 6'h17, 6'h18, 6'h19, 6'h1A,
      6'h1B: p2c_p4_subop_valid = 1'b1;
      default: p2c_p4_subop_valid = 1'b0;
    endcase
  end
endfunction

function exp_tv_p3;
  input [83:0] p2;
  reg [4:0] oc;
  reg [7:0] fn;
  begin
    oc = p2[`UISA_P2B_OP_CLASS];
    fn = p2[`UISA_P2B_FUNCTION_ID];
    exp_tv_p3 = ~((oc == `UISA_OC_LOAD) &&
                  ((fn == `UISA_FN_LD) || (fn == `UISA_FN_LD_EXCL) ||
                   (fn == `UISA_FN_LD_FP) || (fn == `UISA_FN_LD_AMO)));
  end
endfunction

function exp_tv_p4;
  input [83:0] p2;
  reg [4:0]  oc;
  reg [7:0]  fn;
  reg [15:0] extf;
  begin
    oc   = p2[`UISA_P2B_OP_CLASS];
    fn   = p2[`UISA_P2B_FUNCTION_ID];
    extf = p2[`UISA_P2B_EXT_FUNC];
    if (oc == `UISA_OC_STORE_ADDR) begin
      exp_tv_p4 = ~((fn == `UISA_FN_ST) || (fn == `UISA_FN_ST_EXCL) ||
                    (fn == `UISA_FN_ST_FP) || (fn == `UISA_FN_ST_AMO));
    end
    else if (oc == `UISA_OC_BARRIER) begin
      if ((fn == `UISA_FN_FENCE) || (fn == `UISA_FN_FENCE_I) ||
          (fn == `UISA_FN_SFENCE))
        exp_tv_p4 = 1'b0;
      else if ((fn == `UISA_FN_CACHEOP) || (fn == `UISA_FN_DRAIN))
        exp_tv_p4 = ~p2c_p4_subop_valid(extf[10:5]);
      else
        exp_tv_p4 = 1'b1;
    end
    else
      exp_tv_p4 = 1'b1;
  end
endfunction

task check_p3_row;
  input [3:0]  dom;
  input [83:0] p2cx;
  input [31:0] op;
  input        len;
  input [3:0]  role;
  input [1:0]  fs;
  input        cskyee;
  input        vill;
  input [2:0]  cp0;
  input [6:0]  dst;
  input [38:0] m;
  input [38:0] l;
  input        m_tv;
  reg          exp_tv;
  reg [4:0]    oc;
  reg [7:0]    fn;
  reg          leg_def;
  begin
    n_vec3 = n_vec3 + 1;
    dom_vec[dom] = dom_vec[dom] + 1;
    oc = p2cx[`UISA_P2B_OP_CLASS];
    fn = p2cx[`UISA_P2B_FUNCTION_ID];
    if (^{m, m_tv} === 1'bx) begin
      n_xmap3 = n_xmap3 + 1;
      if (n_xmap3 <= 8) $display("P2C XMAP pipe=3 op=%08x m=%h tv=%b", op, m, m_tv);
    end
    exp_tv = exp_tv_p3(p2cx);
    if (m_tv !== exp_tv) begin
      n_tv_mis3 = n_tv_mis3 + 1;
      if (n_tv_mis3 <= 8)
        $display("P2C TVMIS pipe=3 dom=%0d op=%08x exp=%b got=%b oc=%0d fn=%02x",
                 dom, op, exp_tv, m_tv, oc, fn);
    end
    if (exp_tv === 1'b1) begin
      n_tv3 = n_tv3 + 1;
      dom_tv[dom] = dom_tv[dom] + 1;
      if (m !== 39'b0 || m_tv !== 1'b1) begin
        n_safe3 = n_safe3 + 1;
        if (n_safe3 <= 8)
          $display("P2C SAFE pipe=3 dom=%0d op=%08x m=%h tv=%b", dom, op, m, m_tv);
      end
      if ((oc == `UISA_OC_ILLEGAL) || (oc == `UISA_OC_VECTOR)) begin
        n_div3 = n_div3 + 1;
        leg_def = (^{l} === 1'bx) ? 1'b0 : 1'b1;
        $display("P2CDIV pipe=3 dom=%0d op=%08x len=%0d role=%0d fs=%0d cskyee=%0d vill=%0d cp0=%0d dst=%0d oc=%0d fn=%02x leg_def=%0d leg=%010h map_tv=%b map=%010h",
                 dom, op, len, role, fs, cskyee, vill, cp0, dst, oc, fn,
                 leg_def, l, m_tv, m);
      end
    end
    else if (m_tv === 1'b0) begin
      n_valid3 = n_valid3 + 1;
      dom_valid[dom] = dom_valid[dom] + 1;
      if (^{l} === 1'bx) begin
        n_xleg3 = n_xleg3 + 1;
        if (n_xleg3 <= 8) $display("P2C XLEG pipe=3 op=%08x l=%h", op, l);
      end
      if (m !== l) begin
        n_err3 = n_err3 + 1;
        dom_err[dom] = dom_err[dom] + 1;
        if (n_err3 <= 8)
          $display("P2C MISMATCH pipe=3 dom=%0d op=%08x m=%h l=%h", dom, op, m, l);
      end
    end
  end
endtask

task check_p4_row;
  input [3:0]  dom;
  input [83:0] p2cx;
  input [31:0] op;
  input        len;
  input [3:0]  role;
  input [1:0]  fs;
  input        cskyee;
  input        vill;
  input [2:0]  cp0;
  input [6:0]  dst;
  input [49:0] m;
  input [49:0] l;
  input        m_tv;
  reg          exp_tv;
  reg [4:0]    oc;
  reg [7:0]    fn;
  reg          leg_def;
  reg          sc;
  reg [49:0]   cmask;
  begin
    n_vec4 = n_vec4 + 1;
    dom_vec[dom] = dom_vec[dom] + 1;
    oc = p2cx[`UISA_P2B_OP_CLASS];
    fn = p2cx[`UISA_P2B_FUNCTION_ID];
    if (^{m, m_tv} === 1'bx) begin
      n_xmap4 = n_xmap4 + 1;
      if (n_xmap4 <= 8) $display("P2C XMAP pipe=4 op=%08x m=%h tv=%b", op, m, m_tv);
    end
    exp_tv = exp_tv_p4(p2cx);
    if (m_tv !== exp_tv) begin
      n_tv_mis4 = n_tv_mis4 + 1;
      if (n_tv_mis4 <= 8)
        $display("P2C TVMIS pipe=4 dom=%0d op=%08x exp=%b got=%b oc=%0d fn=%02x",
                 dom, op, exp_tv, m_tv, oc, fn);
    end
    if (exp_tv === 1'b1) begin
      n_tv4 = n_tv4 + 1;
      dom_tv[dom] = dom_tv[dom] + 1;
      if (m !== 50'b0 || m_tv !== 1'b1) begin
        n_safe4 = n_safe4 + 1;
        if (n_safe4 <= 8)
          $display("P2C SAFE pipe=4 dom=%0d op=%08x m=%h tv=%b", dom, op, m, m_tv);
      end
      if ((oc == `UISA_OC_ILLEGAL) || (oc == `UISA_OC_VECTOR)) begin
        n_div4 = n_div4 + 1;
        leg_def = (^{l} === 1'bx) ? 1'b0 : 1'b1;
        $display("P2CDIV pipe=4 dom=%0d op=%08x len=%0d role=%0d fs=%0d cskyee=%0d vill=%0d cp0=%0d dst=%0d oc=%0d fn=%02x leg_def=%0d leg=%013h map_tv=%b map=%013h",
                 dom, op, len, role, fs, cskyee, vill, cp0, dst, oc, fn,
                 leg_def, l, m_tv, m);
      end
    end
    else if (m_tv === 1'b0) begin
      n_valid4 = n_valid4 + 1;
      dom_valid[dom] = dom_valid[dom] + 1;
      if (^{l} === 1'bx) begin
        n_xleg4 = n_xleg4 + 1;
        if (n_xleg4 <= 8) $display("P2C XLEG pipe=4 op=%08x l=%h", op, l);
      end
      sc = p2c_sc_pred(l[0], l[3:2]);
      if (sc) begin
        n_sc_rows4 = n_sc_rows4 + 1;
        if ((m & P2C_P4_SC_MASK) !== 50'b0) begin
          n_sc_zero4 = n_sc_zero4 + 1;
          if (n_sc_zero4 <= 8)
            $display("P2C SCZERO pipe=4 op=%08x m=%h", op, m);
        end
        cmask = ~P2C_P4_SC_MASK;
      end
      else
        cmask = P2C_P4_ALL;
      if ((m & cmask) !== (l & cmask)) begin
        n_err4 = n_err4 + 1;
        dom_err[dom] = dom_err[dom] + 1;
        if (n_err4 <= 8)
          $display("P2C MISMATCH pipe=4 dom=%0d op=%08x sc=%b cmask=%h m=%h l=%h",
                   dom, op, sc, cmask, m, l);
      end
    end
  end
endtask
