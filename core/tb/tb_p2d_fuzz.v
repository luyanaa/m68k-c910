// tb_p2d_fuzz.v -- Pass 2d mapper-universe fuzz (INTEGRATION5 §6.2).
// Structured op_class x function_id x operand_size scan + deterministic
// pseudo-random 84-bit payloads, each checked at vsew 0..3 on both mappers:
// no X, classification matches the shared truth table, type_viol rows safe-zero,
// live rows never silently default, vsew-invariant outputs, live-key coverage.
`include "uisa_defs.v"

module tb_p2d_fuzz;
  reg [83:0] p2bx;
  reg [1:0]  vsew;

  wire [11:0] m6_eu, m7_eu;
  wire [19:0] m6_func, m7_func;
  wire [2:0]  m6_imm, m7_imm;
  wire [5:0]  m6_it, m7_it;
  wire [2:0]  m6_osz, m7_osz;
  wire [2:0]  m6_rs, m7_rs;
  wire [4:0]  m6_vimm, m7_vimm;
  wire        m6_vm, m7_vm;
  wire        m6_tv, m7_tv;

  ct_idu_uop_p6map u_m6(.p2bx(p2bx), .vsew(vsew),
    .eu_sel(m6_eu), .func(m6_func), .imm0(m6_imm), .inst_type(m6_it),
    .oper_size(m6_osz), .ready_stage(m6_rs), .vimm(m6_vimm),
    .vm_bit(m6_vm), .type_viol(m6_tv));
  ct_idu_uop_p7map u_m7(.p2bx(p2bx), .vsew(vsew),
    .eu_sel(m7_eu), .func(m7_func), .imm0(m7_imm), .inst_type(m7_it),
    .oper_size(m7_osz), .ready_stage(m7_rs), .vimm(m7_vimm),
    .vm_bit(m7_vm), .type_viol(m7_tv));

  wire [52:0] m6_pack = {m6_vm, m6_vimm, m6_rs, m6_osz, m6_it, m6_imm,
                         m6_func, m6_eu};
  wire [52:0] m7_pack = {m7_vm, m7_vimm, m7_rs, m7_osz, m7_it, m7_imm,
                         m7_func, m7_eu};

`include "p2d_checks.vh"

  integer payloads, checks, x_cnt, tvmis, safe_cnt, silent_cnt, vsew_mis;
  integer row_hits6 [0:4095];
  integer row_hits7 [0:4095];
  integer i, f, o, k, vs;
  reg [63:0] r1, r2;
  reg [52:0] b6_pack, b7_pack;
  reg        b6_tv, b7_tv;
  reg        exp6, exp7;
  reg [11:0] key;

  task check_one;
    begin
      exp6 = exp_tv_p6(p2bx);
      exp7 = exp_tv_p7(p2bx);
      for (vs = 0; vs < 4; vs = vs + 1) begin
        vsew = vs;
        #1;
        checks = checks + 2;
        if (^{m6_pack, m6_tv} === 1'bx) begin
          x_cnt = x_cnt + 1;
          if (x_cnt <= 8)
            $display("P2D_FUZZ X pipe=6 p2bx=%021h vs=%0d", p2bx, vs);
        end
        if (^{m7_pack, m7_tv} === 1'bx) begin
          x_cnt = x_cnt + 1;
          if (x_cnt <= 8)
            $display("P2D_FUZZ X pipe=7 p2bx=%021h vs=%0d", p2bx, vs);
        end
        if (m6_tv !== exp6) begin
          tvmis = tvmis + 1;
          if (tvmis <= 8)
            $display("P2D_FUZZ TVMIS pipe=6 p2bx=%021h exp=%b got=%b",
                     p2bx, exp6, m6_tv);
        end
        if (m7_tv !== exp7) begin
          tvmis = tvmis + 1;
          if (tvmis <= 8)
            $display("P2D_FUZZ TVMIS pipe=7 p2bx=%021h exp=%b got=%b",
                     p2bx, exp7, m7_tv);
        end
        if (exp6 == 1'b1 && (m6_pack !== 53'b0 || m6_tv !== 1'b1)) begin
          safe_cnt = safe_cnt + 1;
        end
        if (exp7 == 1'b1 && (m7_pack !== 53'b0 || m7_tv !== 1'b1)) begin
          safe_cnt = safe_cnt + 1;
        end
        if (exp6 == 1'b0 && m6_pack === 53'b0 && m6_tv === 1'b0) begin
          silent_cnt = silent_cnt + 1;
          if (silent_cnt <= 8)
            $display("P2D_FUZZ SILENT pipe=6 p2bx=%021h", p2bx);
        end
        if (exp7 == 1'b0 && m7_pack === 53'b0 && m7_tv === 1'b0) begin
          silent_cnt = silent_cnt + 1;
          if (silent_cnt <= 8)
            $display("P2D_FUZZ SILENT pipe=7 p2bx=%021h", p2bx);
        end
        if (vs == 0) begin
          b6_pack = m6_pack; b6_tv = m6_tv;
          b7_pack = m7_pack; b7_tv = m7_tv;
        end
        else begin
          if (m6_pack !== b6_pack || m6_tv !== b6_tv) begin
            vsew_mis = vsew_mis + 1;
            if (vsew_mis <= 8)
              $display("P2D_FUZZ VSEW pipe=6 p2bx=%021h vs=%0d", p2bx, vs);
          end
          if (m7_pack !== b7_pack || m7_tv !== b7_tv) begin
            vsew_mis = vsew_mis + 1;
            if (vsew_mis <= 8)
              $display("P2D_FUZZ VSEW pipe=7 p2bx=%021h vs=%0d", p2bx, vs);
          end
        end
      end
      if (exp6 == 1'b0) begin
        key = {p2bx[`UISA_P2B_FUNCTION_ID], p2bx[`UISA_P2B_OPERAND_SIZE]};
        row_hits6[key] = row_hits6[key] + 1;
      end
      if (exp7 == 1'b0) begin
        key = {p2bx[`UISA_P2B_FUNCTION_ID], p2bx[`UISA_P2B_OPERAND_SIZE]};
        row_hits7[key] = row_hits7[key] + 1;
      end
      payloads = payloads + 1;
    end
  endtask

  initial begin
    payloads=0; checks=0; x_cnt=0; tvmis=0; safe_cnt=0; silent_cnt=0;
    vsew_mis=0;
    for (k = 0; k < 4096; k = k + 1) begin
      row_hits6[k] = 0; row_hits7[k] = 0;
    end
    r1 = 64'h9E3779B97F4A7C15;
    r2 = 64'hD1B54A32D192ED03;

    // ---- structured scan: op_class x function_id x operand_size ----
    for (i = 0; i < 32; i = i + 1) begin
      for (f = 0; f < 256; f = f + 1) begin
        for (o = 0; o < 4; o = o + 1) begin
          p2bx = 84'b0;
          p2bx[`UISA_P2B_OP_CLASS] = i;
          p2bx[`UISA_P2B_FUNCTION_ID] = f;
          p2bx[`UISA_P2B_EXT_FUNC] = 16'h0155;
          p2bx[`UISA_P2B_OPERAND_SIZE] = o;
          check_one();
        end
      end
    end

    // ---- deterministic pseudo-random 84-bit payloads ----
    for (k = 0; k < 131072; k = k + 1) begin
      r1 = r1 ^ (r1 << 13); r1 = r1 ^ (r1 >> 7); r1 = r1 ^ (r1 << 17);
      r2 = r2 ^ (r2 << 7); r2 = r2 ^ (r2 >> 9); r2 = r2 ^ (r2 << 13);
      p2bx = {r2[19:0], r1};
      check_one();
    end

    $display("P2D_FUZZ SUMMARY payloads=%0d checks=%0d x=%0d tvmis=%0d safe=%0d silent=%0d vsew_mis=%0d",
             payloads, checks, x_cnt, tvmis, safe_cnt, silent_cnt, vsew_mis);
    for (k = 0; k < 4096; k = k + 1) begin
      if (row_hits6[k] != 0)
        $display("P2D_FUZZ ROWHIT pipe=6 key=%03x hits=%0d", k, row_hits6[k]);
      if (row_hits7[k] != 0)
        $display("P2D_FUZZ ROWHIT pipe=7 key=%03x hits=%0d", k, row_hits7[k]);
    end
    $display("P2D_FUZZ RESULT %s",
             (x_cnt==0 && tvmis==0 && safe_cnt==0 && silent_cnt==0 &&
              vsew_mis==0) ? "PASS" : "FAIL");
    $finish;
  end
endmodule
