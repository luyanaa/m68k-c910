// ---- hardware-accurate ID-level src1_vld / dst_vld model (repair round) ----
// The proof vectors drive the real canonical adapter, but AIQ SRC1_VLD/
// DST_VLD are legacy IR bits from ct_idu_id_decd/split modules, NOT canonical
// adapter source-valid bits.  This model reproduces the legacy ID table
// rules for every pipe0/pipe1-reachable legal form; forms where the mask's
// other terms already exclude src1_imm (MISC_MV/unary/FMV/VMV/CP0/non-AUIPC
// SPECIAL) are don't-care for this mask.
function hw_src1_vld;
  input [31:0] o;
  input        len4;
  reg [5:0] v;
  begin
    if (len4) begin
      if (o[6:0] == 7'h1f)
        hw_src1_vld = 1'b0;                       // pseudo-AUIPC split piece
      else if (o[6:0] == 7'h33 || o[6:0] == 7'h3b)
        hw_src1_vld = 1'b1;                       // OP / OP-32 R-type
      else if (o[6:0] == 7'h0b && o[14:12] == 3'b001) begin
        // T-Head custom-0 perf table (ct_idu_id_decd.v:2450-2566)
        if (o[31:27] == 5'b00000)                 // addsl
          hw_src1_vld = 1'b1;
        else if (o[31:25] == 7'b0100000 || o[31:25] == 7'b0100001)
          hw_src1_vld = 1'b1;                     // mveqz/mvnez
        else if (o[31:25] >= 7'b0010000 && o[31:25] <= 7'b0010101)
          hw_src1_vld = 1'b1;                     // mula..mulsh
        else
          hw_src1_vld = 1'b0;                     // srri/srriw/unary/tst/ext
      end else
        hw_src1_vld = 1'b0;
    end else begin
      // compressed: ct_idu_id_decd.v:976-1155
      if (o[1:0] == 2'b10 && o[15:13] == 3'b100) begin
        if (o[12])                               // c.jalr/c.add/c.ebreak row
          hw_src1_vld = (o[11:7] != 5'b0) && (o[6:2] != 5'b0);
        else
          hw_src1_vld = 1'b0;                     // c.jr/c.mv row (no src1_vld)
      end else if (o[1:0] == 2'b01 &&
                   (o[15:10] == 6'b100011 || o[15:10] == 6'b100111))
        hw_src1_vld = 1'b1;                       // c.sub/xor/or/and/subw/addw
      else
        hw_src1_vld = 1'b0;
    end
  end
endfunction

function hw_dst_vld;
  input [31:0] o;
  input        len4;
  begin
    if (len4) begin
      // legal 32-bit pipe0/1-reachable ALU/shift/bitfield/mul/div/LUI/AUIPC/
      // pseudo/vset/CSR rows all have DST_VLD=1 in ID; classes where hardware
      // DST_VLD is 0 (FMV/VMV/SYSTEM trap) are class-masked for src1_imm.
      hw_dst_vld = 1'b1;
    end else if (o[1:0] == 2'b10 && o[15:13] == 3'b100) begin
      if (o[12])                                 // c.jalr/c.add/c.ebreak
        hw_dst_vld = (o[11:7] != 5'b0) && (o[6:2] != 5'b0);
      else                                       // c.jr/c.mv
        hw_dst_vld = (o[6:2] != 5'b0);
    end else if (o[1:0] == 2'b01 && o[15:13] == 3'b000)
      hw_dst_vld = (o[11:7] != 5'b0);            // c.addi/c.nop row condition
    else
      hw_dst_vld = 1'b1;                         // other compressed ALU rows
  end
endfunction

