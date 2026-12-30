// tb_p2d_payload_mutation.v -- Pass 2d payload -> mapper -> legacy -> detector
// mutation matrix. Each case drives the original opcode to both legacy
// decoders and a mutated canonical P2DX payload to both mappers; the
// detectors run in switch mode (final=uop=mapper) and must accumulate exactly
// the per-field mismatch count, with type_viol counted and safe-zero enforced.
//   flags[0]=nochange : mapper must equal legacy with type_viol=0 (non-read
//                       bit / vsew invariance)
//   flags[1]=must_detect : mutation must differ from legacy and yield >0
//                       detected error items (live bits / classification)
`include "uisa_defs.v"

`ifndef PMUT_N
`define PMUT_N 16
`endif
`ifndef PMUT_FILE
`define PMUT_FILE "/tmp/opencode/p2d/pmut.hex"
`endif

module tb_p2d_payload_mutation;
  reg clk;
  always #5 clk = ~clk;
  reg cpurst_b, flush, issue;
  reg [127:0] mem [0:`PMUT_N-1];
  reg [127:0] v;
  reg [31:0] op;
  reg [1:0]  vsew;
  reg [3:0]  flags;
  reg [83:0] p2dx;

  wire [11:0] m6_eu, m7_eu, l6_eu, l7_eu;
  wire [19:0] m6_func, m7_func, l6_func, l7_func;
  wire [2:0]  m6_imm, m7_imm, l6_imm, l7_imm;
  wire [5:0]  m6_it, m7_it, l6_it, l7_it;
  wire [2:0]  m6_osz, m7_osz, l6_osz, l7_osz;
  wire [2:0]  m6_rs, m7_rs, l6_rs, l7_rs;
  wire [4:0]  m6_vimm, m7_vimm, l6_vimm, l7_vimm;
  wire        m6_vm, m7_vm;
  wire        m6_tv, m7_tv;

  ct_idu_uop_p6map u_m6(.p2bx(p2dx), .vsew(vsew),
    .eu_sel(m6_eu), .func(m6_func), .imm0(m6_imm), .inst_type(m6_it),
    .oper_size(m6_osz), .ready_stage(m6_rs), .vimm(m6_vimm),
    .vm_bit(m6_vm), .type_viol(m6_tv));
  ct_idu_uop_p7map u_m7(.p2bx(p2dx), .vsew(vsew),
    .eu_sel(m7_eu), .func(m7_func), .imm0(m7_imm), .inst_type(m7_it),
    .oper_size(m7_osz), .ready_stage(m7_rs), .vimm(m7_vimm),
    .vm_bit(m7_vm), .type_viol(m7_tv));

  ct_idu_rf_pipe6_decd u_l6(.pipe6_decd_opcode(op), .pipe6_decd_vsew(vsew),
    .pipe6_decd_eu_sel(l6_eu), .pipe6_decd_func(l6_func),
    .pipe6_decd_imm0(l6_imm), .pipe6_decd_inst_type(l6_it),
    .pipe6_decd_oper_size(l6_osz), .pipe6_decd_ready_stage(l6_rs),
    .pipe6_decd_vimm(l6_vimm));
  ct_idu_rf_pipe7_decd u_l7(.pipe7_decd_opcode(op), .pipe7_decd_vsew(vsew),
    .pipe7_decd_eu_sel(l7_eu), .pipe7_decd_func(l7_func),
    .pipe7_decd_imm0(l7_imm), .pipe7_decd_inst_type(l7_it),
    .pipe7_decd_oper_size(l7_osz), .pipe7_decd_ready_stage(l7_rs),
    .pipe7_decd_vimm(l7_vimm));

  wire [52:0] m6_pack = {m6_vm, m6_vimm, m6_rs, m6_osz, m6_it, m6_imm,
                         m6_func, m6_eu};
  wire [52:0] l6_pack = {op[25], l6_vimm, l6_rs, l6_osz, l6_it, l6_imm,
                         l6_func, l6_eu};
  wire [52:0] m7_pack = {m7_vm, m7_vimm, m7_rs, m7_osz, m7_it, m7_imm,
                         m7_func, m7_eu};
  wire [52:0] l7_pack = {op[25], l7_vimm, l7_rs, l7_osz, l7_it, l7_imm,
                         l7_func, l7_eu};

  wire [31:0] d6_cmp, d6_err, d6_tv, d7_cmp, d7_err, d7_tv;

  ct_idu_uop_p6det u_d6(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue),
    .legacy_eu_sel(l6_eu), .uop_eu_sel(m6_eu), .final_eu_sel(m6_eu),
    .legacy_func(l6_func), .uop_func(m6_func), .final_func(m6_func),
    .legacy_imm0(l6_imm), .uop_imm0(m6_imm), .final_imm0(m6_imm),
    .legacy_inst_type(l6_it), .uop_inst_type(m6_it), .final_inst_type(m6_it),
    .legacy_oper_size(l6_osz), .uop_oper_size(m6_osz), .final_oper_size(m6_osz),
    .legacy_ready_stage(l6_rs), .uop_ready_stage(m6_rs), .final_ready_stage(m6_rs),
    .legacy_vimm(l6_vimm), .uop_vimm(m6_vimm), .final_vimm(m6_vimm),
    .legacy_vm_bit(op[25]), .uop_vm_bit(m6_vm), .final_vm_bit(m6_vm),
    .type_viol(m6_tv),
    .compare_count(d6_cmp), .error_count(d6_err), .type_viol_count(d6_tv));
  ct_idu_uop_p7det u_d7(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue),
    .legacy_eu_sel(l7_eu), .uop_eu_sel(m7_eu), .final_eu_sel(m7_eu),
    .legacy_func(l7_func), .uop_func(m7_func), .final_func(m7_func),
    .legacy_imm0(l7_imm), .uop_imm0(m7_imm), .final_imm0(m7_imm),
    .legacy_inst_type(l7_it), .uop_inst_type(m7_it), .final_inst_type(m7_it),
    .legacy_oper_size(l7_osz), .uop_oper_size(m7_osz), .final_oper_size(m7_osz),
    .legacy_ready_stage(l7_rs), .uop_ready_stage(m7_rs), .final_ready_stage(m7_rs),
    .legacy_vimm(l7_vimm), .uop_vimm(m7_vimm), .final_vimm(m7_vimm),
    .legacy_vm_bit(op[25]), .uop_vm_bit(m7_vm), .final_vm_bit(m7_vm),
    .type_viol(m7_tv),
    .compare_count(d7_cmp), .error_count(d7_err), .type_viol_count(d7_tv));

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

  integer cases, checks, idx, start, count;
  integer x_cnt, safe_viol, noch_viol, det_viol, derr_viol, dcomp_viol, dtv_viol;
  integer de6, dc6, dt6, de7, dc7, dt7, exp6, exp7, expd6, expd7;
  reg [31:0] e60, c60, t60, e70, c70, t70;
  reg [52:0] m6p, l6p, m7p, l7p;
  reg        tv6, tv7, fnoch, fdet;

  initial begin
    clk = 1'b0; cpurst_b = 1'b0; flush = 1'b0; issue = 1'b0;
    op = 0; vsew = 0; p2dx = 0; flags = 0; v = 0;
    cases=0; checks=0; x_cnt=0; safe_viol=0; noch_viol=0;
    det_viol=0; derr_viol=0; dcomp_viol=0; dtv_viol=0;
    $readmemh(`PMUT_FILE, mem);
    start = 0; count = `PMUT_N;
    if (!$value$plusargs("START=%d", start)) start = 0;
    if (!$value$plusargs("COUNT=%d", count)) count = `PMUT_N;
    repeat (3) @(posedge clk);
    @(negedge clk);
    cpurst_b = 1'b1;
    @(posedge clk);
    issue = 1'b1;

    for (idx = start; idx < (start + count) && idx < `PMUT_N; idx = idx + 1) begin
      @(negedge clk);
      v = mem[idx];
      op = v[31:0];
      vsew = v[33:32];
      flags = v[37:34];
      p2dx = v[121:38];
      #1;
      m6p = m6_pack; l6p = l6_pack; m7p = m7_pack; l7p = l7_pack;
      tv6 = m6_tv; tv7 = m7_tv;
      expd6 = field_diff(m6p, l6p);
      expd7 = field_diff(m7p, l7p);
      exp6 = (tv6 === 1'b1) ? 1 : 0;
      exp7 = (tv7 === 1'b1) ? 1 : 0;
      fnoch = flags[0];
      fdet  = flags[1];
      e60=d6_err; c60=d6_cmp; t60=d6_tv;
      e70=d7_err; c70=d7_cmp; t70=d7_tv;
      @(posedge clk);
      #1;
      de6=d6_err-e60; dc6=d6_cmp-c60; dt6=d6_tv-t60;
      de7=d7_err-e70; dc7=d7_cmp-c70; dt7=d7_tv-t70;
      cases = cases + 1;
      checks = checks + 2;

      // no-X check on all buses
      if (^{m6p, l6p, tv6, m7p, l7p, tv7} === 1'bx) begin
        x_cnt = x_cnt + 1;
        if (x_cnt <= 8)
          $display("P2D_PMUT X op=%08x p2=%021h", op, p2dx);
      end
      // safe-zero policy for type_viol rows
      if (tv6 === 1'b1 && m6p !== 53'b0) begin
        safe_viol = safe_viol + 1;
        if (safe_viol <= 8)
          $display("P2D_PMUT SAFE pipe=6 op=%08x m=%014h", op, m6p);
      end
      if (tv7 === 1'b1 && m7p !== 53'b0) begin
        safe_viol = safe_viol + 1;
        if (safe_viol <= 8)
          $display("P2D_PMUT SAFE pipe=7 op=%08x m=%014h", op, m7p);
      end
      // nochange expectation (non-read bits / vsew): exact match, tv=0
      if (fnoch) begin
        if (m6p !== l6p || tv6 !== 1'b0) begin
          noch_viol = noch_viol + 1;
          if (noch_viol <= 8)
            $display("P2D_PMUT NOCHANGE pipe=6 op=%08x p2=%021h m=%014h l=%014h tv=%b",
                     op, p2dx, m6p, l6p, tv6);
        end
        if (m7p !== l7p || tv7 !== 1'b0) begin
          noch_viol = noch_viol + 1;
          if (noch_viol <= 8)
            $display("P2D_PMUT NOCHANGE pipe=7 op=%08x p2=%021h m=%014h l=%014h tv=%b",
                     op, p2dx, m7p, l7p, tv7);
        end
      end
      // must-detect expectation: differs from legacy and has >0 error items
      if (fdet) begin
        if ((tv6 !== 1'b1 && m6p === l6p) || expd6 == 0) begin
          det_viol = det_viol + 1;
          if (det_viol <= 8)
            $display("P2D_PMUT NODETECT pipe=6 op=%08x p2=%021h m=%014h l=%014h tv=%b d=%0d",
                     op, p2dx, m6p, l6p, tv6, expd6);
        end
        if ((tv7 !== 1'b1 && m7p === l7p) || expd7 == 0) begin
          det_viol = det_viol + 1;
          if (det_viol <= 8)
            $display("P2D_PMUT NODETECT pipe=7 op=%08x p2=%021h m=%014h l=%014h tv=%b d=%0d",
                     op, p2dx, m7p, l7p, tv7, expd7);
        end
      end
      // detector accumulation exactness
      if (de6 !== expd6) begin
        derr_viol = derr_viol + 1;
        if (derr_viol <= 8)
          $display("P2D_PMUT DERR pipe=6 op=%08x exp=%0d got=%0d", op, expd6, de6);
      end
      if (de7 !== expd7) begin
        derr_viol = derr_viol + 1;
        if (derr_viol <= 8)
          $display("P2D_PMUT DERR pipe=7 op=%08x exp=%0d got=%0d", op, expd7, de7);
      end
      if (dc6 !== 1 || dc7 !== 1) begin
        dcomp_viol = dcomp_viol + 1;
      end
      if (dt6 !== exp6 || dt7 !== exp7) begin
        dtv_viol = dtv_viol + 1;
      end
    end
    $display("P2D_PMUT SUMMARY cases=%0d checks=%0d x=%0d safe=%0d nochange=%0d nodetect=%0d derr=%0d dcomp=%0d dtv=%0d",
             cases, checks, x_cnt, safe_viol, noch_viol, det_viol,
             derr_viol, dcomp_viol, dtv_viol);
    $display("MUTATION RESULT %s",
             (x_cnt==0 && safe_viol==0 && noch_viol==0 && det_viol==0 &&
              derr_viol==0 && dcomp_viol==0 && dtv_viol==0) ? "PASS" : "FAIL");
    $finish;
  end
endmodule
