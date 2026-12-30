// tb_p2d_invariance.v -- Pass 2d read-set / non-read-bit invariance proof.
// Reads base/perturbed canonical P2DX payload pairs (+START/+COUNT shardable)
// and checks that p6map/p7map outputs and type_viol are bit-identical (no X).
`include "uisa_defs.v"

`ifndef INV_N
`define INV_N 16
`endif
`ifndef INV_FILE
`define INV_FILE "/tmp/opencode/p2d/inv.hex"
`endif

module tb_p2d_invariance;
  reg [175:0] mem [0:`INV_N-1];
  reg [175:0] v;

  wire [83:0] base = v[83:0];
  wire [83:0] pert = v[167:84];
  wire [1:0]  vsew_b = v[169:168];
  wire [1:0]  vsew_p = v[171:170];

  wire [11:0] b6_eu, p6_eu, b7_eu, p7_eu;
  wire [19:0] b6_func, p6_func, b7_func, p7_func;
  wire [2:0]  b6_imm, p6_imm, b7_imm, p7_imm;
  wire [5:0]  b6_it, p6_it, b7_it, p7_it;
  wire [2:0]  b6_osz, p6_osz, b7_osz, p7_osz;
  wire [2:0]  b6_rs, p6_rs, b7_rs, p7_rs;
  wire [4:0]  b6_vimm, p6_vimm, b7_vimm, p7_vimm;
  wire        b6_vm, p6_vm, b7_vm, p7_vm;
  wire        b6_tv, p6_tv, b7_tv, p7_tv;

  ct_idu_uop_p6map u_b6(.p2bx(base), .vsew(vsew_b),
    .eu_sel(b6_eu), .func(b6_func), .imm0(b6_imm), .inst_type(b6_it),
    .oper_size(b6_osz), .ready_stage(b6_rs), .vimm(b6_vimm),
    .vm_bit(b6_vm), .type_viol(b6_tv));
  ct_idu_uop_p6map u_p6(.p2bx(pert), .vsew(vsew_p),
    .eu_sel(p6_eu), .func(p6_func), .imm0(p6_imm), .inst_type(p6_it),
    .oper_size(p6_osz), .ready_stage(p6_rs), .vimm(p6_vimm),
    .vm_bit(p6_vm), .type_viol(p6_tv));
  ct_idu_uop_p7map u_b7(.p2bx(base), .vsew(vsew_b),
    .eu_sel(b7_eu), .func(b7_func), .imm0(b7_imm), .inst_type(b7_it),
    .oper_size(b7_osz), .ready_stage(b7_rs), .vimm(b7_vimm),
    .vm_bit(b7_vm), .type_viol(b7_tv));
  ct_idu_uop_p7map u_p7(.p2bx(pert), .vsew(vsew_p),
    .eu_sel(p7_eu), .func(p7_func), .imm0(p7_imm), .inst_type(p7_it),
    .oper_size(p7_osz), .ready_stage(p7_rs), .vimm(p7_vimm),
    .vm_bit(p7_vm), .type_viol(p7_tv));

  wire [53:0] b6_pack = {b6_tv, b6_vm, b6_vimm, b6_rs, b6_osz, b6_it,
                         b6_imm, b6_func, b6_eu};
  wire [53:0] p6_pack = {p6_tv, p6_vm, p6_vimm, p6_rs, p6_osz, p6_it,
                         p6_imm, p6_func, p6_eu};
  wire [53:0] b7_pack = {b7_tv, b7_vm, b7_vimm, b7_rs, b7_osz, b7_it,
                         b7_imm, b7_func, b7_eu};
  wire [53:0] p7_pack = {p7_tv, p7_vm, p7_vimm, p7_rs, p7_osz, p7_it,
                         p7_imm, p7_func, p7_eu};

`include "p2d_checks.vh"

  integer lines, checks, viol6, viol7, x6, x7, tvmis6, tvmis7;
  integer idx, start, count;

  initial begin
    lines=0; checks=0; viol6=0; viol7=0; x6=0; x7=0; tvmis6=0; tvmis7=0;
    $readmemh(`INV_FILE, mem);
    start = 0; count = `INV_N;
    if (!$value$plusargs("START=%d", start)) start = 0;
    if (!$value$plusargs("COUNT=%d", count)) count = `INV_N;
    for (idx = start; idx < (start + count) && idx < `INV_N; idx = idx + 1) begin
      v = mem[idx];
      #1;
      lines = lines + 1;
      checks = checks + 2;
      if ((^{b6_pack, p6_pack} === 1'bx)) begin
        x6 = x6 + 1;
        if (x6 <= 8)
          $display("P2D_INV X pipe=6 base=%021h pert=%021h", base, pert);
      end
      if ((^{b7_pack, p7_pack} === 1'bx)) begin
        x7 = x7 + 1;
        if (x7 <= 8)
          $display("P2D_INV X pipe=7 base=%021h pert=%021h", base, pert);
      end
      if (b6_tv !== exp_tv_p6(base)) begin
        tvmis6 = tvmis6 + 1;
        if (tvmis6 <= 8)
          $display("P2D_INV TVMIS pipe=6 base=%021h exp=%b got=%b",
                   base, exp_tv_p6(base), b6_tv);
      end
      if (b7_tv !== exp_tv_p7(base)) begin
        tvmis7 = tvmis7 + 1;
        if (tvmis7 <= 8)
          $display("P2D_INV TVMIS pipe=7 base=%021h exp=%b got=%b",
                   base, exp_tv_p7(base), b7_tv);
      end
      if (b6_pack !== p6_pack) begin
        viol6 = viol6 + 1;
        if (viol6 <= 8)
          $display("P2D_INV VIOL pipe=6 base=%021h pert=%021h b=%014h p=%014h",
                   base, pert, b6_pack, p6_pack);
      end
      if (b7_pack !== p7_pack) begin
        viol7 = viol7 + 1;
        if (viol7 <= 8)
          $display("P2D_INV VIOL pipe=7 base=%021h pert=%021h b=%014h p=%014h",
                   base, pert, b7_pack, p7_pack);
      end
    end
    $display("P2D_INV SUMMARY lines=%0d checks=%0d viol6=%0d viol7=%0d x6=%0d x7=%0d tvmis6=%0d tvmis7=%0d",
             lines, checks, viol6, viol7, x6, x7, tvmis6, tvmis7);
    $display("P2D_INVARIANCE RESULT %s",
             (viol6==0 && viol7==0 && x6==0 && x7==0 && tvmis6==0 && tvmis7==0) ? "PASS" : "FAIL");
    $finish;
  end
endmodule
