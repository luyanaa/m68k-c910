// tb_p2b_fuzz.v -- factorized proof (6): mapper universe fuzz / default
// classification. Sweeps canonical payload key vectors (op_class x
// function_id with field variants) plus 65,536 deterministic random 84-bit
// payloads through both mappers and checks:
//   * all outputs known (no X) on expt_vld=0/1 and pipe1;
//   * type_viol==1 => safe all-zero outputs (expt_vld=0; expt_vld=1 forces
//     control override but imm/src1 remain zero on unreachable payloads);
//   * type_viol==0 => eu_sel!=0 (no silent default classification);
//   * expt_vld=1 override exact (eu=SPECIAL, func=0, sel=0), does not touch
//     imm/src1_imm nor type_viol.
`include "uisa_defs.v"

module tb_p2b_fuzz;
  reg  [83:0] p2;
  wire [3:0]  p0_eu0; wire [4:0] p0_fn0; wire [5:0] p0_im0;
  wire [20:0] p0_sl0; wire [63:0] p0_si0; wire p0_tv0;
  wire [3:0]  p0_eu1; wire [4:0] p0_fn1; wire [5:0] p0_im1;
  wire [20:0] p0_sl1; wire [63:0] p0_si1; wire p0_tv1;
  wire [1:0]  p1_eu;  wire [4:0] p1_fn;  wire [5:0] p1_im;
  wire [7:0]  p1_mf;  wire [20:0] p1_sl; wire [63:0] p1_si; wire p1_tv;

  ct_idu_uop_p0map u_m0_0(.p2bx(p2), .expt_vld(1'b0), .eu_sel(p0_eu0),
    .func(p0_fn0), .imm(p0_im0), .sel(p0_sl0), .src1_imm(p0_si0), .type_viol(p0_tv0));
  ct_idu_uop_p0map u_m0_1(.p2bx(p2), .expt_vld(1'b1), .eu_sel(p0_eu1),
    .func(p0_fn1), .imm(p0_im1), .sel(p0_sl1), .src1_imm(p0_si1), .type_viol(p0_tv1));
  ct_idu_uop_p1map u_m1(.p2bx(p2), .eu_sel(p1_eu), .func(p1_fn),
    .imm(p1_im), .mult_func(p1_mf), .sel(p1_sl), .src1_imm(p1_si), .type_viol(p1_tv));

  integer i, oc, fn, g;
  reg [63:0] x;
  integer n_vec, n_x, n_safe0, n_safe1p, n_nosilent0, n_nosilent1, n_expt_imm, n_expt_ctl, n_expt_tv;
  reg [3:0] opsz; reg [3:0] rmode; reg [31:0] imm; reg pcsrc; reg [15:0] extf; reg [11:0] attrs;
  reg [1:0] immk;

  task check_payload;
    begin
      #1; n_vec = n_vec + 1;
      if (^{p0_eu0,p0_fn0,p0_im0,p0_sl0,p0_si0,p0_tv0} === 1'bx ||
          ^{p0_eu1,p0_fn1,p0_im1,p0_sl1,p0_si1,p0_tv1} === 1'bx ||
          ^{p1_eu,p1_fn,p1_im,p1_mf,p1_sl,p1_si,p1_tv} === 1'bx) begin
        n_x = n_x + 1;
        if (n_x <= 8) $display("P2B FUZZ X p2=%h", p2);
      end
      if (p0_tv0 !== p0_tv1) begin n_expt_tv = n_expt_tv + 1; end
      if (p0_eu1 !== 4'b0100 || p0_fn1 !== 5'b00000 || p0_sl1 !== 21'h0)
        n_expt_ctl = n_expt_ctl + 1;
      if (p0_im1 !== p0_im0 || p0_si1 !== p0_si0) n_expt_imm = n_expt_imm + 1;
      if (p0_tv0 === 1'b1) begin
        if (p0_eu0 !== 4'b0 || p0_fn0 !== 5'b0 || p0_im0 !== 6'b0 ||
            p0_sl0 !== 21'b0 || p0_si0 !== 64'b0) n_safe0 = n_safe0 + 1;
        if (p0_im1 !== 6'b0 || p0_si1 !== 64'b0) n_safe0 = n_safe0 + 1;
      end else if (p0_eu0 === 4'b0) n_nosilent0 = n_nosilent0 + 1;
      if (p1_tv === 1'b1) begin
        if (p1_eu !== 2'b0 || p1_fn !== 5'b0 || p1_im !== 6'b0 ||
            p1_mf !== 8'b0 || p1_sl !== 21'b0 || p1_si !== 64'b0) n_safe1p = n_safe1p + 1;
      end else if (p1_eu === 2'b0) n_nosilent1 = n_nosilent1 + 1;
    end
  endtask

  initial begin
    n_vec=0; n_x=0; n_safe0=0; n_safe1p=0; n_nosilent0=0; n_nosilent1=0;
    n_expt_imm=0; n_expt_ctl=0; n_expt_tv=0;

    // structured key sweep: all op_class x all function_id with field variants
    for (oc = 0; oc < 32; oc = oc + 1) begin
      for (fn = 0; fn < 256; fn = fn + 1) begin
        opsz  = (fn % 4 == 0) ? `UISA_OS_B64 : (fn % 4 == 1) ? `UISA_OS_B32 :
                (fn % 4 == 2) ? `UISA_OS_B16 : `UISA_OS_B8;
        rmode = fn[0] ? `UISA_RM_W32 : `UISA_RM_NONE;
        pcsrc = fn[1];
        imm   = fn[2] ? 32'd4 : (fn[3] ? 32'd2 :
                (fn[4] ? 32'hffff_f000 : (fn[5] ? 32'h1234_5678 : 32'd0)));
        extf  = {13'b0, fn[2:0]};
        attrs = fn[6] ? 12'h200 : 12'h000;
        immk  = fn[7] ? 2'b01 : 2'b00;
        p2 = {attrs, pcsrc, immk, imm, rmode, opsz, extf, fn[7:0], oc[4:0]};
        check_payload;
      end
    end

    // deterministic pseudo-random 84-bit payloads
    x = 64'h1234_5678_9abc_def0;
    for (i = 0; i < 65536; i = i + 1) begin
      x = x * 64'd6364136223846793005 + 64'd1442695040888963407;
      p2[63:0] = x;
      x = x * 64'd6364136223846793005 + 64'd1442695040888963407;
      p2[83:64] = x[19:0];
      check_payload;
    end
    $display("P2B_FUZZ SUMMARY vectors=%0d x=%0d safe0=%0d safe1=%0d nosilent0=%0d nosilent1=%0d expt_imm=%0d expt_ctl=%0d expt_tv=%0d",
             n_vec, n_x, n_safe0, n_safe1p, n_nosilent0, n_nosilent1,
             n_expt_imm, n_expt_ctl, n_expt_tv);
    if (n_x == 0 && n_safe0 == 0 && n_safe1p == 0 && n_nosilent0 == 0 &&
        n_nosilent1 == 0 && n_expt_imm == 0 && n_expt_ctl == 0 && n_expt_tv == 0)
      $display("P2B_FUZZ RESULT PASS");
    else
      $display("P2B_FUZZ RESULT FAIL");
    $finish;
  end
endmodule
