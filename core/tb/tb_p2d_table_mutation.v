// tb_p2d_table_mutation.v -- Pass 2d mapper table-entry mutation testbench.
// Drives each live row's canonical payload through a testbench-only mutated
// mapper copy (one entry field flipped at a time), the actual legacy decoder
// and the detector; baseline must match, every mutated entry must be caught.
`include "uisa_defs.v"

`ifdef TMUT_P7
  `define TMUT_MOD ct_idu_uop_p7map_tmut
  `define TMUT_DET ct_idu_uop_p7det
  `define TMUT_LEG ct_idu_rf_pipe7_decd
  `define TMUT_PIPE 7
  `define TMUT_FILE "/tmp/opencode/p2d/tmut/tmut_p7.hex"
  `define TMUT_N 84
`else
  `define TMUT_MOD ct_idu_uop_p6map_tmut
  `define TMUT_DET ct_idu_uop_p6det
  `define TMUT_LEG ct_idu_rf_pipe6_decd
  `define TMUT_PIPE 6
  `define TMUT_FILE "/tmp/opencode/p2d/tmut/tmut_p6.hex"
  `define TMUT_N 58
`endif

module tb_p2d_table_mutation;
  reg clk;
  always #5 clk = ~clk;
  reg cpurst_b, flush, issue;
  reg [127:0] mem [0:`TMUT_N-1];
  reg [127:0] v;
  reg [31:0] op;
  reg [6:0]  rowidx;
  reg [83:0] p2dx;
  reg [6:0]  mut_idx;
  reg [1:0]  mut_field;

  wire [11:0] m_eu, l_eu;
  wire [19:0] m_func, l_func;
  wire [2:0]  m_imm, l_imm;
  wire [5:0]  m_it, l_it;
  wire [2:0]  m_osz, l_osz;
  wire [2:0]  m_rs, l_rs;
  wire [4:0]  m_vimm, l_vimm;
  wire        m_vm, m_tv;

  `TMUT_MOD u_mut(
    .p2bx(p2dx), .vsew(2'b00),
    .mut_idx(mut_idx), .mut_field(mut_field),
    .eu_sel(m_eu), .func(m_func), .imm0(m_imm), .inst_type(m_it),
    .oper_size(m_osz), .ready_stage(m_rs), .vimm(m_vimm),
    .vm_bit(m_vm), .type_viol(m_tv));

`ifdef TMUT_P7
  `TMUT_LEG u_l(.pipe7_decd_opcode(op), .pipe7_decd_vsew(2'b00),
    .pipe7_decd_eu_sel(l_eu), .pipe7_decd_func(l_func),
    .pipe7_decd_imm0(l_imm), .pipe7_decd_inst_type(l_it),
    .pipe7_decd_oper_size(l_osz), .pipe7_decd_ready_stage(l_rs),
    .pipe7_decd_vimm(l_vimm));
`else
  `TMUT_LEG u_l(.pipe6_decd_opcode(op), .pipe6_decd_vsew(2'b00),
    .pipe6_decd_eu_sel(l_eu), .pipe6_decd_func(l_func),
    .pipe6_decd_imm0(l_imm), .pipe6_decd_inst_type(l_it),
    .pipe6_decd_oper_size(l_osz), .pipe6_decd_ready_stage(l_rs),
    .pipe6_decd_vimm(l_vimm));
`endif

  wire [52:0] m_pack = {m_vm, m_vimm, m_rs, m_osz, m_it, m_imm,
                        m_func, m_eu};
  wire [52:0] l_pack = {op[25], l_vimm, l_rs, l_osz, l_it, l_imm,
                        l_func, l_eu};
  wire [31:0] d_cmp, d_err, d_tv;

  `TMUT_DET u_d(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue),
    .legacy_eu_sel(l_eu), .uop_eu_sel(m_eu), .final_eu_sel(m_eu),
    .legacy_func(l_func), .uop_func(m_func), .final_func(m_func),
    .legacy_imm0(l_imm), .uop_imm0(m_imm), .final_imm0(m_imm),
    .legacy_inst_type(l_it), .uop_inst_type(m_it), .final_inst_type(m_it),
    .legacy_oper_size(l_osz), .uop_oper_size(m_osz), .final_oper_size(m_osz),
    .legacy_ready_stage(l_rs), .uop_ready_stage(m_rs), .final_ready_stage(m_rs),
    .legacy_vimm(l_vimm), .uop_vimm(m_vimm), .final_vimm(m_vimm),
    .legacy_vm_bit(op[25]), .uop_vm_bit(m_vm), .final_vm_bit(m_vm),
    .type_viol(m_tv),
    .compare_count(d_cmp), .error_count(d_err), .type_viol_count(d_tv));

  function [3:0] field_diff;
    input [52:0] m;
    input [52:0] l;
    reg [3:0] d;
    begin
      d = 0;
      if (m[11:0]  !== l[11:0])  d = d + 1;
      if (m[31:12] !== l[31:12]) d = d + 1;
      if (m[34:32] !== l[34:32]) d = d + 1;
      if (m[40:35] !== l[40:35]) d = d + 1;
      if (m[43:41] !== l[43:41]) d = d + 1;
      if (m[46:44] !== l[46:44]) d = d + 1;
      if (m[51:47] !== l[51:47]) d = d + 1;
      if (m[52]    !== l[52])    d = d + 1;
      field_diff = d;
    end
  endfunction

  integer i, fld, rows, baselines_ok, mutants, caught, fail, cases;
  integer de, dc, dt, expd;
  reg [31:0] e0, c0, t0;
  reg [52:0] base_pack;
  reg        base_tv;

  task tick;
    begin
      e0 = d_err; c0 = d_cmp; t0 = d_tv;
      @(posedge clk);
      #1;
      de = d_err - e0; dc = d_cmp - c0; dt = d_tv - t0;
    end
  endtask

  initial begin
    clk = 1'b0; cpurst_b = 1'b0; flush = 1'b0; issue = 1'b0;
    op = 0; p2dx = 0; rowidx = 0; mut_idx = 0; mut_field = 0; v = 0;
    rows=0; baselines_ok=0; mutants=0; caught=0; fail=0; cases=0;
    $readmemh(`TMUT_FILE, mem);
    repeat (3) @(posedge clk);
    @(negedge clk);
    cpurst_b = 1'b1;
    @(posedge clk);
    issue = 1'b1;

    for (i = 0; i < `TMUT_N; i = i + 1) begin
      v = mem[i];
      op = v[31:0];
      rowidx = v[40:34];
      p2dx = v[124:41];
      rows = rows + 1;
      // baseline: no mutation must match legacy decoder
      @(negedge clk);
      mut_idx = 7'h7F; mut_field = 2'd0;
      #1;
      expd = field_diff(m_pack, l_pack);
      base_pack = m_pack; base_tv = m_tv;
      tick();
      cases = cases + 1;
      if (expd != 0 || m_tv !== 1'b0 || base_pack !== l_pack || de != 0 || dc != 1 || dt != 0) begin
        fail = fail + 1;
        $display("P2D_TMUT BASELINE FAIL pipe=%0d row=%0d op=%08x expd=%0d tv=%b err=%0d cmp=%0d",
                 `TMUT_PIPE, i, op, expd, m_tv, de, dc);
      end else begin
        baselines_ok = baselines_ok + 1;
      end
      // mutants: flip each table entry field
      for (fld = 0; fld < 3; fld = fld + 1) begin
        @(negedge clk);
        mut_idx = rowidx; mut_field = fld[1:0];
        #1;
        expd = field_diff(m_pack, l_pack);
        mutants = mutants + 1;
        tick();
        cases = cases + 1;
        if (m_tv !== 1'b0 || expd == 0 || de != expd || dc != 1 || dt != 0) begin
          fail = fail + 1;
          $display("P2D_TMUT MUTANT FAIL pipe=%0d row=%0d fld=%0d op=%08x expd=%0d tv=%b err=%0d cmp=%0d",
                   `TMUT_PIPE, i, fld, op, expd, m_tv, de, dc);
        end else begin
          caught = caught + 1;
        end
      end
    end
    $display("P2D_TMUT SUMMARY pipe=%0d rows=%0d cases=%0d baselines_ok=%0d mutants=%0d caught=%0d fail=%0d",
             `TMUT_PIPE, rows, cases, baselines_ok, mutants, caught, fail);
    $display("P2D_TMUT_RESULT pipe=%0d %s", `TMUT_PIPE,
             (fail == 0 && baselines_ok == `TMUT_N && caught == mutants &&
              mutants == 3*`TMUT_N) ? "PASS" : "FAIL");
    $finish;
  end
endmodule
