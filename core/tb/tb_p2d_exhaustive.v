// tb_p2d_exhaustive.v -- Pass 2d factorized exhaustive equivalence proof.
// Reads one 160-bit packed vector per line (+START/+COUNT shardable), drives
// both p6map/p7map with the canonical P2DX payload, compares both against the
// actual legacy ct_idu_rf_pipe6_decd / pipe7_decd outputs using the shared
// truth table (p2d_checks.vh), and exercises p6det/p7det on live rows.
`include "uisa_defs.v"

`ifndef VEC_N
`define VEC_N 16
`endif
`ifndef VEC_FILE
`define VEC_FILE "/tmp/opencode/p2d/vectors.hex"
`endif

module tb_p2d_exhaustive;
  reg clk;
  always #5 clk = ~clk;

  reg        cpurst_b, flush;
  reg        issue_vld6, issue_vld7;
  reg [159:0] mem [0:`VEC_N-1];
  reg [159:0] vec;

  wire [31:0] op     = vec[31:0];
  wire [1:0]  vsew   = vec[33:32];
  wire [3:0]  dom    = vec[37:34];
  wire [1:0]  vfs    = vec[39:38];
  wire [2:0]  vfrm   = vec[42:40];
  wire        vvill  = vec[43];
  wire        vcsk   = vec[44];
  wire [3:0]  vcls   = vec[48:45];
  wire        vemit  = vec[49];
  wire [83:0] p2dx   = vec[133:50];
  wire [15:0] vaux   = vec[149:134];

  wire [4:0]  p2_oc  = p2dx[`UISA_P2B_OP_CLASS];
  wire [7:0]  p2_fn  = p2dx[`UISA_P2B_FUNCTION_ID];
  wire [3:0]  p2_osz = p2dx[`UISA_P2B_OPERAND_SIZE];

  // ---- mappers ----
  wire [11:0] m6_eu, m7_eu;
  wire [19:0] m6_func, m7_func;
  wire [2:0]  m6_imm, m7_imm;
  wire [5:0]  m6_it, m7_it;
  wire [2:0]  m6_osz, m7_osz;
  wire [2:0]  m6_rs, m7_rs;
  wire [4:0]  m6_vimm, m7_vimm;
  wire        m6_vm, m7_vm;
  wire        m6_tv, m7_tv;

  ct_idu_uop_p6map u_m6(
    .p2bx(p2dx), .vsew(vsew),
    .eu_sel(m6_eu), .func(m6_func), .imm0(m6_imm),
    .inst_type(m6_it), .oper_size(m6_osz), .ready_stage(m6_rs),
    .vimm(m6_vimm), .vm_bit(m6_vm), .type_viol(m6_tv));

  ct_idu_uop_p7map u_m7(
    .p2bx(p2dx), .vsew(vsew),
    .eu_sel(m7_eu), .func(m7_func), .imm0(m7_imm),
    .inst_type(m7_it), .oper_size(m7_osz), .ready_stage(m7_rs),
    .vimm(m7_vimm), .vm_bit(m7_vm), .type_viol(m7_tv));

  // ---- legacy decoders ----
  wire [11:0] l6_eu, l7_eu;
  wire [19:0] l6_func, l7_func;
  wire [2:0]  l6_imm, l7_imm;
  wire [5:0]  l6_it, l7_it;
  wire [2:0]  l6_osz, l7_osz;
  wire [2:0]  l6_rs, l7_rs;
  wire [4:0]  l6_vimm, l7_vimm;

  ct_idu_rf_pipe6_decd u_l6(
    .pipe6_decd_opcode(op), .pipe6_decd_vsew(vsew),
    .pipe6_decd_eu_sel(l6_eu), .pipe6_decd_func(l6_func),
    .pipe6_decd_imm0(l6_imm), .pipe6_decd_inst_type(l6_it),
    .pipe6_decd_oper_size(l6_osz), .pipe6_decd_ready_stage(l6_rs),
    .pipe6_decd_vimm(l6_vimm));

  ct_idu_rf_pipe7_decd u_l7(
    .pipe7_decd_opcode(op), .pipe7_decd_vsew(vsew),
    .pipe7_decd_eu_sel(l7_eu), .pipe7_decd_func(l7_func),
    .pipe7_decd_imm0(l7_imm), .pipe7_decd_inst_type(l7_it),
    .pipe7_decd_oper_size(l7_osz), .pipe7_decd_ready_stage(l7_rs),
    .pipe7_decd_vimm(l7_vimm));

  wire l6_vm = op[25];
  wire l7_vm = op[25];

  // Packed 8-field comparison bus (LSB first):
  // eu_sel[11:0] func[19:0] imm0[2:0] inst_type[5:0] oper_size[2:0]
  // ready_stage[2:0] vimm[4:0] vm_bit[0]  => 53 bits
  wire [52:0] m6_pack = {m6_vm, m6_vimm, m6_rs, m6_osz, m6_it, m6_imm,
                         m6_func, m6_eu};
  wire [52:0] l6_pack = {l6_vm, l6_vimm, l6_rs, l6_osz, l6_it, l6_imm,
                         l6_func, l6_eu};
  wire [52:0] m7_pack = {m7_vm, m7_vimm, m7_rs, m7_osz, m7_it, m7_imm,
                         m7_func, m7_eu};
  wire [52:0] l7_pack = {l7_vm, l7_vimm, l7_rs, l7_osz, l7_it, l7_imm,
                         l7_func, l7_eu};

  // ---- shared truth table functions ----
`include "p2d_checks.vh"

  wire exp_tv6 = exp_tv_p6(p2dx);
  wire exp_tv7 = exp_tv_p7(p2dx);

  // ---- detectors (switch-mode final bus == mapper) ----
  wire [31:0] d6_cmp, d6_err, d6_tv;
  wire [31:0] d7_cmp, d7_err, d7_tv;

  ct_idu_uop_p6det u_d6(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue_vld6),
    .legacy_eu_sel(l6_eu), .uop_eu_sel(m6_eu), .final_eu_sel(m6_eu),
    .legacy_func(l6_func), .uop_func(m6_func), .final_func(m6_func),
    .legacy_imm0(l6_imm), .uop_imm0(m6_imm), .final_imm0(m6_imm),
    .legacy_inst_type(l6_it), .uop_inst_type(m6_it), .final_inst_type(m6_it),
    .legacy_oper_size(l6_osz), .uop_oper_size(m6_osz), .final_oper_size(m6_osz),
    .legacy_ready_stage(l6_rs), .uop_ready_stage(m6_rs), .final_ready_stage(m6_rs),
    .legacy_vimm(l6_vimm), .uop_vimm(m6_vimm), .final_vimm(m6_vimm),
    .legacy_vm_bit(l6_vm), .uop_vm_bit(m6_vm), .final_vm_bit(m6_vm),
    .type_viol(m6_tv),
    .compare_count(d6_cmp), .error_count(d6_err), .type_viol_count(d6_tv));

  ct_idu_uop_p7det u_d7(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue_vld7),
    .legacy_eu_sel(l7_eu), .uop_eu_sel(m7_eu), .final_eu_sel(m7_eu),
    .legacy_func(l7_func), .uop_func(m7_func), .final_func(m7_func),
    .legacy_imm0(l7_imm), .uop_imm0(m7_imm), .final_imm0(m7_imm),
    .legacy_inst_type(l7_it), .uop_inst_type(m7_it), .final_inst_type(m7_it),
    .legacy_oper_size(l7_osz), .uop_oper_size(m7_osz), .final_oper_size(m7_osz),
    .legacy_ready_stage(l7_rs), .uop_ready_stage(m7_rs), .final_ready_stage(m7_rs),
    .legacy_vimm(l7_vimm), .uop_vimm(m7_vimm), .final_vimm(m7_vimm),
    .legacy_vm_bit(l7_vm), .uop_vm_bit(m7_vm), .final_vm_bit(m7_vm),
    .type_viol(m7_tv),
    .compare_count(d7_cmp), .error_count(d7_err), .type_viol_count(d7_tv));

  // ---- checker counters ----
  integer c_vec[0:1], c_valid[0:1], c_tv[0:1], c_tvmis[0:1];
  integer c_err[0:1], c_xmap[0:1], c_xleg[0:1], c_safe[0:1];
  integer d_vec[0:31], d_valid[0:31], d_tv[0:31], d_err[0:31];
  integer d_tvmis[0:31], d_safe[0:31];
  integer row_hits6 [0:4095];
  integer row_hits7 [0:4095];

  task check_row;
    input integer pi;
    input [3:0]   dom_i;
    input [83:0]  p2;
    input [31:0]  op_i;
    input [1:0]   vsew_i;
    input [52:0]  m;
    input [52:0]  l;
    input         m_tv;
    input         exp_tv;
    reg   [11:0]  key;
    begin
      c_vec[pi] = c_vec[pi] + 1;
      d_vec[pi*16 + dom_i] = d_vec[pi*16 + dom_i] + 1;
      if (^{m, m_tv} === 1'bx) begin
        c_xmap[pi] = c_xmap[pi] + 1;
        if (c_xmap[pi] <= 8)
          $display("P2D XMAP pipe=%0d dom=%0d op=%08x m=%014h tv=%b",
                   pi==0?6:7, dom_i, op_i, m, m_tv);
      end
      if (^{l} === 1'bx) begin
        c_xleg[pi] = c_xleg[pi] + 1;
        if (c_xleg[pi] <= 8)
          $display("P2D XLEG pipe=%0d dom=%0d op=%08x l=%014h",
                   pi==0?6:7, dom_i, op_i, l);
      end
      if (m_tv !== exp_tv) begin
        c_tvmis[pi] = c_tvmis[pi] + 1;
        d_tvmis[pi*16 + dom_i] = d_tvmis[pi*16 + dom_i] + 1;
        if (c_tvmis[pi] <= 8)
          $display("P2D TVMIS pipe=%0d dom=%0d op=%08x vsew=%0d exp=%b got=%b oc=%0d fn=%02x osz=%0d",
                   pi==0?6:7, dom_i, op_i, vsew_i, exp_tv, m_tv,
                   p2[`UISA_P2B_OP_CLASS], p2[`UISA_P2B_FUNCTION_ID],
                   p2[`UISA_P2B_OPERAND_SIZE]);
      end
      if (exp_tv === 1'b1) begin
        c_tv[pi] = c_tv[pi] + 1;
        d_tv[pi*16 + dom_i] = d_tv[pi*16 + dom_i] + 1;
        if (m !== 53'b0 || m_tv !== 1'b1) begin
          c_safe[pi] = c_safe[pi] + 1;
          d_safe[pi*16 + dom_i] = d_safe[pi*16 + dom_i] + 1;
          if (c_safe[pi] <= 8)
            $display("P2D SAFE pipe=%0d dom=%0d op=%08x m=%014h tv=%b",
                     pi==0?6:7, dom_i, op_i, m, m_tv);
        end
      end
      else if (m_tv === 1'b0) begin
        c_valid[pi] = c_valid[pi] + 1;
        d_valid[pi*16 + dom_i] = d_valid[pi*16 + dom_i] + 1;
        key = {p2[`UISA_P2B_FUNCTION_ID], p2[`UISA_P2B_OPERAND_SIZE]};
        if (pi == 0)
          row_hits6[key] = row_hits6[key] + 1;
        else
          row_hits7[key] = row_hits7[key] + 1;
        if (m !== l) begin
          c_err[pi] = c_err[pi] + 1;
          d_err[pi*16 + dom_i] = d_err[pi*16 + dom_i] + 1;
          if (c_err[pi] <= 8)
            $display("P2D MISMATCH pipe=%0d dom=%0d op=%08x vsew=%0d m=%014h l=%014h",
                     pi==0?6:7, dom_i, op_i, vsew_i, m, l);
        end
      end
    end
  endtask

  integer idx, start, count, i;
  reg exp_tv6_cur, exp_tv7_cur;

  initial begin
    clk = 1'b0;
    cpurst_b = 1'b0;
    flush = 1'b0;
    issue_vld6 = 1'b0;
    issue_vld7 = 1'b0;
    vec = 160'b0;
    for (i = 0; i < 2; i = i + 1) begin
      c_vec[i]=0; c_valid[i]=0; c_tv[i]=0; c_tvmis[i]=0;
      c_err[i]=0; c_xmap[i]=0; c_xleg[i]=0; c_safe[i]=0;
    end
    for (i = 0; i < 32; i = i + 1) begin
      d_vec[i]=0; d_valid[i]=0; d_tv[i]=0; d_err[i]=0;
      d_tvmis[i]=0; d_safe[i]=0;
    end
    for (i = 0; i < 4096; i = i + 1) begin
      row_hits6[i]=0; row_hits7[i]=0;
    end

    $readmemh(`VEC_FILE, mem);
    start = 0;
    count = `VEC_N;
    if (!$value$plusargs("START=%d", start)) start = 0;
    if (!$value$plusargs("COUNT=%d", count)) count = `VEC_N;
    if (start < 0) start = 0;

    repeat (3) @(posedge clk);
    @(negedge clk);
    cpurst_b = 1'b1;
    @(posedge clk);

    for (idx = start; idx < (start + count) && idx < `VEC_N; idx = idx + 1) begin
      @(negedge clk);
      vec = mem[idx];
      #1;
      exp_tv6_cur = exp_tv_p6(p2dx);
      exp_tv7_cur = exp_tv_p7(p2dx);
      issue_vld6 = (exp_tv6_cur === 1'b0);
      issue_vld7 = (exp_tv7_cur === 1'b0);
      #1;
      check_row(0, dom, p2dx, op, vsew, m6_pack, l6_pack, m6_tv, exp_tv6_cur);
      check_row(1, dom, p2dx, op, vsew, m7_pack, l7_pack, m7_tv, exp_tv7_cur);
      if (vemit && (exp_tv6_cur || exp_tv7_cur)) begin
        $display("P2DDIV dom=%0d cls=%0d op=%08x vsew=%0d fs=%0d frm=%0d vill=%0d cskyee=%0d oc=%0d fn=%02x osz=%0d p2dx=%021h leg6=%014h map6=%014h tv6=%b leg7=%014h map7=%014h tv7=%b aux=%04x",
                 dom, vcls, op, vsew, vfs, vfrm, vvill, vcsk,
                 p2_oc, p2_fn, p2_osz, p2dx,
                 l6_pack, m6_pack, m6_tv,
                 l7_pack, m7_pack, m7_tv, vaux);
      end
      @(posedge clk);
      #1;
    end
    @(negedge clk);
    issue_vld6 = 1'b0;
    issue_vld7 = 1'b0;
    @(posedge clk);

    $display("P2D_EXH SUMMARY pipe=6 vec=%0d valid=%0d tv=%0d tvmis=%0d err=%0d xmap=%0d xleg=%0d safe=%0d",
             c_vec[0], c_valid[0], c_tv[0], c_tvmis[0], c_err[0],
             c_xmap[0], c_xleg[0], c_safe[0]);
    $display("P2D_EXH SUMMARY pipe=7 vec=%0d valid=%0d tv=%0d tvmis=%0d err=%0d xmap=%0d xleg=%0d safe=%0d",
             c_vec[1], c_valid[1], c_tv[1], c_tvmis[1], c_err[1],
             c_xmap[1], c_xleg[1], c_safe[1]);
    for (i = 0; i < 16; i = i + 1) begin
      $display("P2D_EXH DOM dom=%0d pipe=6 vec=%0d valid=%0d tv=%0d err=%0d tvmis=%0d safe=%0d",
               i, d_vec[i], d_valid[i], d_tv[i], d_err[i], d_tvmis[i], d_safe[i]);
      $display("P2D_EXH DOM dom=%0d pipe=7 vec=%0d valid=%0d tv=%0d err=%0d tvmis=%0d safe=%0d",
               i, d_vec[16+i], d_valid[16+i], d_tv[16+i], d_err[16+i],
               d_tvmis[16+i], d_safe[16+i]);
    end
    for (i = 0; i < 4096; i = i + 1) begin
      if (row_hits6[i] != 0)
        $display("P2D_EXH ROWHIT pipe=6 key=%03x hits=%0d", i, row_hits6[i]);
      if (row_hits7[i] != 0)
        $display("P2D_EXH ROWHIT pipe=7 key=%03x hits=%0d", i, row_hits7[i]);
    end
    $finish;
  end
endmodule
