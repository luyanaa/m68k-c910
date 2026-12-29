// Smoke testbench for ct_idu_uop_rv64 (directed opcodes, $display only).
`include "uisa_defs.v"
`timescale 1ns/1ps

module tb_adapter_smoke;
  reg  [31:0] slot_opcode;
  reg         slot_length;
  reg  [9:0]  slot_inst_type;
  reg         slot_split;
  reg  [3:0]  slot_role;
  reg  [1:0]  cp0_idu_fs;
  reg  [2:0]  cp0_idu_frm;
  reg         cp0_idu_vill;
  reg         cp0_idu_cskyee;

  wire [161:0] luop;
  wire [3:0]   cf_kind;
  wire [5:0]   exc_class;
  wire         exc_vld;
  wire         privileged;
  wire         serial_before;
  wire         serial_after;
  wire [4:0]   inst_len;
  // G.2 shared normalizer probes (hierarchical calls into adapter function)
  wire [9:0]   g2_src32  = dut.regnorm(luop[`UISA_LUOP_SRC0_CLASS], 6'd32);
  wire [9:0]   g2_dst32  = dut.regnorm(luop[`UISA_LUOP_DST_CLASS], 6'd32);
  wire [9:0]   g2_pred32 = dut.regnorm(luop[`UISA_LUOP_PRED_SRC_CLASS], 6'd32);
  wire [9:0]   g2_idx33  = dut.regnorm(luop[`UISA_LUOP_SRC0_CLASS], 6'd33);

  ct_idu_uop_rv64 dut (
    .slot_opcode(slot_opcode),
    .slot_length(slot_length),
    .slot_inst_type(slot_inst_type),
    .slot_split(slot_split),
    .slot_role(slot_role),
    .cp0_idu_fs(cp0_idu_fs),
    .cp0_idu_frm(cp0_idu_frm),
    .cp0_idu_vill(cp0_idu_vill),
    .cp0_idu_cskyee(cp0_idu_cskyee),
    .luop(luop),
    .cf_kind(cf_kind),
    .exc_class(exc_class),
    .exc_vld(exc_vld),
    .privileged(privileged),
    .serial_before(serial_before),
    .serial_after(serial_after),
    .inst_len(inst_len)
  );

  integer testno;

  task run;
    input [31:0] opc;
    input        len;
    input [9:0]  itype;
    input        split;
    input [3:0]  role;
    input [1:0]  fs;
    input [2:0]  frm;
    input        vill;
    input        cskyee;
    begin
      slot_opcode = opc;
      slot_length = len;
      slot_inst_type = itype;
      slot_split = split;
      slot_role = role;
      cp0_idu_fs = fs;
      cp0_idu_frm = frm;
      cp0_idu_vill = vill;
      cp0_idu_cskyee = cskyee;
      #1;
      $display("T%0d op=%08x len=%0d it=%03x role=%0d | oc=%0d fn=%0d ext=%04x imm=%08x ik=%0d pc=%0d | s0=%b/%0d s1=%b/%0d s2=%b/%0d d=%b/%0d os=%0d rm=%0d at=%03x sb=%b sa=%b cf=%0d ec=%0d ev=%b pv=%b ilen=%0d",
               testno, slot_opcode, slot_length, slot_inst_type, slot_role,
               luop[`UISA_LUOP_OP_CLASS], luop[`UISA_LUOP_FUNCTION_ID],
               luop[`UISA_LUOP_EXT_FUNC], luop[`UISA_LUOP_IMM],
               luop[`UISA_LUOP_IMM_KIND], luop[`UISA_LUOP_PC_SRC],
               luop[`UISA_LUOP_SRC0_VLD], luop[`UISA_LUOP_SRC0_IDX],
               luop[`UISA_LUOP_SRC1_VLD], luop[`UISA_LUOP_SRC1_IDX],
               luop[`UISA_LUOP_SRC2_VLD], luop[`UISA_LUOP_SRC2_IDX],
               luop[`UISA_LUOP_DST_VLD], luop[`UISA_LUOP_DST_IDX],
               luop[`UISA_LUOP_OPERAND_SIZE], luop[`UISA_LUOP_RESULT_MODE],
               luop[`UISA_LUOP_ATTRIBUTES],
               serial_before, serial_after, cf_kind, exc_class, exc_vld, privileged,
               inst_len);
      testno = testno + 1;
    end
  endtask

  // instruction type aliases (TYPE_WIDTH = 10)
  localparam [9:0] T_ALU    = 10'b0000000001;
  localparam [9:0] T_BJU    = 10'b0000000010;
  localparam [9:0] T_MULT   = 10'b0000000100;
  localparam [9:0] T_DIV    = 10'b0000001000;
  localparam [9:0] T_LSU    = 10'b0000010000;
  localparam [9:0] T_LSU_P5 = 10'b0000110000;
  localparam [9:0] T_SPECIAL= 10'b1000000000;

  initial begin
    testno = 0;
    $display("=== ct_idu_uop_rv64 smoke test ===");

    // 64-bit integer ALU
    run(32'h003100b3, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // add x1,x2,x3
    run(32'h403100b3, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // sub x1,x2,x3
    run(32'h123451b7, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // lui x3,0x12345
    run(32'h00010217, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // auipc x4,0x10
    // loads/stores
    run(32'h00812083, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // lw x1,8(x2)
    run(32'h00322823, 1'b1, T_LSU_P5, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // sw x3,16(x4)
    // branch / jump
    run(32'h00208863, 1'b1, T_BJU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // beq x1,x2,+16
    run(32'h020000ef, 1'b1, T_BJU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // jal x1,+32
    // unsigned multiply/divide
    run(32'h023100b3, 1'b1, T_MULT, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // mul x1,x2,x3
    run(32'h023140b3, 1'b1, T_DIV, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0);   // div x1,x2,x3
    // compressed
    run(32'h0000908a, 1'b0, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // c.add x1,x2
    run(32'h000040c0, 1'b0, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // c.lw x8,4(x9)
    run(32'h0000808a, 1'b0, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // c.mv x1,x2
    run(32'h0000c401, 1'b0, T_BJU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // c.beqz x8,+8
    // AMO split pseudo pieces: lr / sc / amoload / amoalu / amostore / fence
    run(32'h100120af, 1'b1, T_LSU, 1'b0, 4'd3, 2'b00, 3'b000, 1'b0, 1'b0);    // lr.w x1,(x2) piece
    run(32'h183120af, 1'b1, T_LSU_P5, 1'b0, 4'd4, 2'b00, 3'b000, 1'b0, 1'b0); // sc.w x1,x3,(x2) piece
    run(32'h003120af, 1'b1, T_LSU, 1'b0, 4'd5, 2'b00, 3'b000, 1'b0, 1'b0);    // amoadd.w load piece
    run(32'h0000003b, 1'b1, T_ALU, 1'b1, 4'd6, 2'b00, 3'b000, 1'b0, 1'b0);    // amoadd.w ALU piece (addw)
    run(32'h003120af, 1'b1, T_LSU_P5, 1'b0, 4'd7, 2'b00, 3'b000, 1'b0, 1'b0); // amoadd.w store piece
    run(32'h0ff0000f, 1'b1, T_LSU, 1'b0, 4'd8, 2'b00, 3'b000, 1'b0, 1'b0);    // fence
    // raw AMO / LR / SC representations (B9)
    run(32'h0c3120af, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // amoswap.w x1,x3,(x2),aq
    run(32'h083130af, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // amoswap.d x1,x3,(x2)
    run(32'h063120af, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // amoadd.w x1,x3,(x2),aq+rl
    run(32'h140120af, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // raw lr.w x1,(x2),aq
    run(32'h1a3130af, 1'b1, T_LSU_P5, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // raw sc.d x1,x3,(x2),rl
    // T-Head custom integer (cskyee=1)
    run(32'h8831108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // tst x1,x2,bitidx
    run(32'h1431208b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // ext x1,x2,m5,l3
    run(32'h1431308b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // extu x1,x2,m5,l3
    run(32'h4031408b, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // lrw x1,(x2),x3
    run(32'h4031108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // mveqz rd=1,rs1=2,rs2=3
    run(32'h14a1108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // srriw bit25=0 legal
    run(32'h16a1108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // srriw bit25=1 illegal
    run(32'h10a1108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // srri shamt=10 ROTR
    run(32'h8401108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // ff0 FN_FF0
    run(32'h2031108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // mula ext_func=1 src2=rd
    run(32'h0020000b, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // dcache.iall cacheop
    run(32'h0260800b, 1'b1, T_LSU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // dcache.iva cacheop
    // T-Head pseudo min/max: raw illegal, role AMO_ALU legal (B14)
    run(32'h403120b3, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // min raw -> illegal
    run(32'h403120b3, 1'b1, T_ALU, 1'b1, 4'd6, 2'b00, 3'b000, 1'b0, 1'b0); // min AMO_ALU
    run(32'h403120bb, 1'b1, T_ALU, 1'b1, 4'd6, 2'b00, 3'b000, 1'b0, 1'b0); // minw AMO_ALU
    run(32'h603130b3, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // maxu raw -> illegal
    // pseudo-auipc: 4-byte and compressed-origin lengths (B11)
    run(32'h0000009f, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // pseudo-auipc len4 imm=4
    run(32'h0000009f, 1'b0, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // pseudo-auipc len2 imm=2
    // SFENCE.VMA (B3)
    run(32'h12000073, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // sfence.vma zero fields
    run(32'h12208073, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // sfence.vma rs1=1,rs2=2
    // CSR register and immediate forms (B1)
    run(32'h305110f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrw x1,mtvec,x2
    run(32'h3002d0f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrwi x1,0x300,5
    // illegal
    run(32'hffffffff, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // illegal
    // FP: fs=0 illegal, fs=1 UNSUPPORTED
    run(32'h003100d3, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // fadd.s, fs=0
    run(32'h003100d3, 1'b1, T_ALU, 1'b0, 4'd0, 2'b01, 3'b000, 1'b0, 1'b0); // fadd.s, fs!=0
    // Vector: vill=1 illegal, vill=0 VECTOR UNSUPPORTED
    run(32'h000070d7, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b1, 1'b0); // vsetvli, vill=1
    run(32'h000070d7, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // vsetvli, vill=0
    // synthetic sync pseudo
    run(32'h01b0000b, 1'b1, T_LSU, 1'b0, 4'd8, 2'b00, 3'b000, 1'b0, 1'b0); // sync.is pseudo

    // Round-4 adjudication §G new cases
    // G.1: CSR immediate forms src0_vld=0 with CSR_IMM attr + zimm imm[16:12]
    run(32'h3002d0f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrwi x1,0x300,5
    run(32'h3002e0f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrsi x1,0x300,5
    run(32'h3002f0f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrci x1,0x300,5
    // CSR register forms unchanged: src0_vld=1, idx=rs1
    run(32'h305110f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrw x1,0x305,x2
    run(32'h305120f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrs x1,0x305,x2
    run(32'h305130f3, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // csrrc x1,0x305,x2
    // G.2: AMO split synthetic addi piece (0x00000013 role=6) and normalizer check
    run(32'h00000013, 1'b1, T_ALU, 1'b1, 4'd6, 2'b00, 3'b000, 1'b0, 1'b0); // AMO_ALU synthetic addi
    $display("T%0d G2_NORM src32=%0d/%0d dst32=%0d/%0d pred32=%0d/%0d idx33=%0d/%0d",
             testno, g2_src32[9:6], g2_src32[5:0], g2_dst32[9:6], g2_dst32[5:0],
             g2_pred32[9:6], g2_pred32[5:0], g2_idx33[9:6], g2_idx33[5:0]);
    testno = testno + 1;
    // normal x0/x31 operands unchanged
    run(32'h01f00fb3, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // add x31,x0,x31

    // Round-3 adjudication §F repro cases
    run(32'h00008082, 1'b0, T_BJU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b0); // c.jr x1: imm=0 INLINE
    run(32'h00009282, 1'b0, T_BJU, 1'b0, 4'd2, 2'b00, 3'b000, 1'b0, 1'b0); // c.jalr x5: INLINE imm0, LINK_JMP
    run(32'h100000ef, 1'b1, T_BJU, 1'b0, 4'd2, 2'b00, 3'b000, 1'b0, 1'b0); // JAL LINK_JMP keeps CALL+cf, dst_vld=0
    run(32'h000280e7, 1'b1, T_BJU, 1'b0, 4'd2, 2'b00, 3'b000, 1'b0, 1'b0); // JALR LINK_JMP keeps CALLR+cf, dst_vld=0
    run(32'h8801108b, 1'b1, T_ALU, 1'b0, 4'd0, 2'b00, 3'b000, 1'b0, 1'b1); // tst result_mode=ZEXT
    run(32'h0020f1d7, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b1, 1'b0); // vsetvli vill=1 legal VECTOR
    run(32'h80007057, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b1, 1'b0); // vsetvl vill=1 legal VECTOR
    run(32'hc0007057, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b1, 1'b0); // vsetivli vill=1 legal VECTOR
    run(32'h003100d7, 1'b1, T_SPECIAL, 1'b0, 4'd0, 2'b00, 3'b000, 1'b1, 1'b0); // vadd.vv vill=1 illegal

    $display("=== smoke test done ===");
    $finish;
  end
endmodule
