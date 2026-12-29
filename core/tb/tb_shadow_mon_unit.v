// Focused unit test for ct_idu_uop_mon repair-round checks:
//  1) G.8 vill/exception-path divergence is counted/exported, not an error.
//  2) G.3 AMO_STORE src2 vs legacy IR_SRC1(temp32) mismatch is a hard error.
`timescale 1ns/1ps
module tb_shadow_mon_unit;
  reg clk = 0;
  reg cpurst_b = 0;
  reg ctrl_ir_stall = 0;
  reg flush = 0;
  reg [3:0] shadow_vld = 0, legacy_vld = 0;
  reg [161:0] sl0 = 0, sl1 = 0, sl2 = 0, sl3 = 0;
  reg [46:0] sm0 = 0, sm1 = 0, sm2 = 0, sm3 = 0;
  reg [270:0] is0 = 0, is1 = 0, is2 = 0, is3 = 0;
  reg [12:0] ci0 = 0, ci1 = 0, ci2 = 0, ci3 = 0;
  reg [3:0] dv=0, dx0=0;
  reg [5:0] sr00=0, sr01=0, sr02=0, sr03=0;
  reg [5:0] sr10=0, sr11=0, sr12=0, sr13=0;
  reg [5:0] dr0=0, dr1=0, dr2=0, dr3=0;
  wire [31:0] error_count, total_valid_count, divergence_count;

  ct_idu_uop_mon u_dut (
    .forever_cpuclk(clk), .cpurst_b(cpurst_b), .ctrl_ir_stall(ctrl_ir_stall),
    .flush(flush), .shadow_vld(shadow_vld),
    .shadow_luop0(sl0), .shadow_luop1(sl1), .shadow_luop2(sl2), .shadow_luop3(sl3),
    .shadow_macro0(sm0), .shadow_macro1(sm1), .shadow_macro2(sm2), .shadow_macro3(sm3),
    .legacy_vld(legacy_vld),
    .legacy_is0(is0), .legacy_is1(is1), .legacy_is2(is2), .legacy_is3(is3),
    .legacy_ctrl_info0(ci0), .legacy_ctrl_info1(ci1), .legacy_ctrl_info2(ci2), .legacy_ctrl_info3(ci3),
    .legacy_dst_vld(dv), .legacy_dst_x0(dx0),
    .legacy_src0_reg0(sr00), .legacy_src0_reg1(sr01), .legacy_src0_reg2(sr02), .legacy_src0_reg3(sr03),
    .legacy_src1_reg0(sr10), .legacy_src1_reg1(sr11), .legacy_src1_reg2(sr12), .legacy_src1_reg3(sr13),
    .legacy_dst_reg0(dr0), .legacy_dst_reg1(dr1), .legacy_dst_reg2(dr2), .legacy_dst_reg3(dr3),
    .error_count(error_count), .total_valid_count(total_valid_count),
    .divergence_count(divergence_count)
  );

  always #5 clk = ~clk;

  function [161:0] set_bits;
    input [161:0] base;
    input [4:0] oc;
    input [1:0] s0_v, s1_v, s2_v, d_v;
    input [3:0] s0_c, s1_c, s2_c, d_c;
    input [5:0] s0_i, s1_i, s2_i, d_i;
    reg [161:0] t;
    begin
      t = base;
      t[`UISA_LUOP_OP_CLASS] = oc;
      t[`UISA_LUOP_SRC0_CLASS] = s0_c; t[`UISA_LUOP_SRC0_IDX] = s0_i; t[`UISA_LUOP_SRC0_VLD] = s0_v[0];
      t[`UISA_LUOP_SRC1_CLASS] = s1_c; t[`UISA_LUOP_SRC1_IDX] = s1_i; t[`UISA_LUOP_SRC1_VLD] = s1_v[0];
      t[`UISA_LUOP_SRC2_CLASS] = s2_c; t[`UISA_LUOP_SRC2_IDX] = s2_i; t[`UISA_LUOP_SRC2_VLD] = s2_v[0];
      t[`UISA_LUOP_DST_CLASS]  = d_c;  t[`UISA_LUOP_DST_IDX]  = d_i;  t[`UISA_LUOP_DST_VLD]  = d_v[0];
      t[`UISA_LUOP_FIRST] = 1'b1;
      t[`UISA_LUOP_LAST]  = 1'b1;
      t[`UISA_LUOP_GROUP_SEQ] = 6'd0;
      t[`UISA_LUOP_MACRO_REF] = 4'd0;
      if (oc == 5'd31 || oc == 5'd16) t[`UISA_LUOP_DST_VLD] = 1'b0;
      set_bits = t;
    end
  endfunction

  reg [31:0] err_after_store_bad;
  initial begin
    // reset
    cpurst_b = 0;
    @(posedge clk); @(negedge clk);
    cpurst_b = 1;

    // Cycle A: vector/vset path, shadow VECTOR-legal, legacy illegal (G.8)
    sl0 = set_bits(162'd0, 5'd16, 2'b00, 2'b00, 2'b00, 2'b00, 4'd0,4'd0,4'd0,4'd0, 6'd0,6'd0,6'd0,6'd0);
    sm0 = 47'd0; sm0[`UISA_MACRO_INST_LEN] = 5'd4;
    is0 = 271'd0; is0[31:0] = 32'h00000057; // OP-V
    is0[203] = 1'b1;                         // IR_LENGTH = 4-byte
    is0[217:211] = 7'b0_00010_1;             // expt_vld=1, vec=2 (illegal)
    shadow_vld = 4'b0001; legacy_vld = 4'b0001;
    dv = 4'b0; dx0 = 4'b0001;
    @(posedge clk); @(negedge clk);
    $display("UNIT cycleA error=%0d divergence=%0d", error_count, divergence_count);

    // Cycle B: AMO_STORE with wrong src2 (INT idx5) vs legacy src1=temp32 -> error
    sl0 = set_bits(162'd0, 5'd9, 2'b01, 2'b00, 2'b01, 2'b00, 4'd0,4'd0,4'd0,4'd0, 6'd0,6'd0,6'd5,6'd0);
    sm0 = 47'd0; sm0[`UISA_MACRO_INST_LEN] = 5'd4;
    is0 = 271'd0; is0[31:0] = 32'h0000202f; // amoadd.w
    is0[32] = 1'b1; // src0_vld
    is0[33] = 1'b1; // src1_vld (carrier)
    is0[34] = 1'b0; // src2_vld
    is0[203] = 1'b1;
    ci0 = 13'h090; // LSU(bit4) + STADDR(bit7) => LSU_P5
    sr00 = 6'd0; sr10 = 6'd32; dr0 = 6'd0;
    dv = 4'b0; dx0 = 4'b0001;
    @(posedge clk); @(negedge clk);
    err_after_store_bad = error_count;
    $display("UNIT cycleB error=%0d divergence=%0d", error_count, divergence_count);

    // Cycle C: same but correct shadow src2 = TEMP_INT/idx0/vld1 -> no new error
    sl0 = set_bits(162'd0, 5'd9, 2'b01, 2'b00, 2'b01, 2'b00, 4'd0,4'd0,4'd0,4'd0, 6'd0,6'd0,6'd0,6'd0);
    sl0[`UISA_LUOP_SRC2_CLASS] = `UISA_RC_TEMP_INT;
    sl0[`UISA_LUOP_SRC2_IDX] = 6'd0;
    sm0 = 47'd0; sm0[`UISA_MACRO_INST_LEN] = 5'd4;
    @(posedge clk); @(negedge clk);
    $display("UNIT cycleC error=%0d divergence=%0d", error_count, divergence_count);
    if (divergence_count == 32'd1 && err_after_store_bad == 32'd1 && error_count == 32'd1)
      $display("UNIT PASS");
    else
      $display("UNIT FAIL div=%0d errB=%0d errC=%0d", divergence_count, err_after_store_bad, error_count);
    $finish;
  end
endmodule
