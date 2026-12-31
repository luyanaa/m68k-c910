// ============================================================================
// ct_nwisa_uop_map.v -- NWISA canonical COR -> logical uop + macro_t mapper (D4)
// ============================================================================
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md section 7 (mapping spec),
// section 6 (uISA v0.3 fields, NWISA profile 202-bit uop / 49-bit macro_t),
// section 4.5/OQ-12 (illegal placeholder defaults).
// Lane: D4.  Pure combinational mapper: DBR frame-level fields + 13x269-bit
// COR bus in, macro_t + up to 64 logical uops out (ceiling N<=52 per 7.15).
//
// Bit-exact target: core/tb/nwisa_uop_map_golden.py (authoritative).  The
// opcode descriptor function between the GEN_DESC markers is generated from
// core/nwisa/dec/golden_decode_tables.json by core/generator/nwisa_uop_map.py
// (do not edit that block by hand; other sections are hand-written).
//
// Piece construction order (contract 7.1.9 / golden model):
//   canonical ops in fault_slot order; per op: materialization ADD piece
//   immediately before its consumer; AMO fixed 4 pieces load-old -> ALU-new ->
//   store-new -> MOV rd=old (COPY LAST); no decoder-side fence piece.
// SCRATCH_INT indices are allocated dense from 0 in definition order.
// ============================================================================
`ifndef UISA_NWISA_PROFILE
`define UISA_NWISA_PROFILE
`endif
`include "uisa_defs.v"



module ct_nwisa_uop_map (
  input  [6:0]          len_bytes,
  input                 illegal,
  input                 fetch_exc_vld,
  input  [5:0]          fetch_exc_class,
  input  [3:0]          real_op_count,
  input  [13*269-1:0]   dbr_cor,
  input  [7:0]          isa_meta_ref,
  input  [3:0]          macro_ref,
  output reg [48:0]         macro_t,
  output reg [64*202-1:0]   uops_flat,
  output reg [6:0]          n_pieces,
  output reg [5:0]          n_scratch,
  output reg                n_gt64,
  // Pass 3 additive meta tap (contract 4.2): legal non-fetch-exc bundle
  // contains a real COR op (form==0) whose opcode maps to syscall/ebreak
  // (single source: map_desc K_SYSCALL/K_EBREAK); forced 0 for illegal /
  // fetch_exc bundles.
  output reg                trap_present
);

// @@BEGIN_GEN_DESC@@
function [13:0] map_desc;
  input [7:0] opcode;
  begin
    case (opcode)
      8'h00: map_desc = 14'h0140; // add/w
      8'h01: map_desc = 14'h01C0; // add/d
      8'h02: map_desc = 14'h0141; // sub/w
      8'h03: map_desc = 14'h01C1; // sub/d
      8'h04: map_desc = 14'h0142; // and/w
      8'h05: map_desc = 14'h01C2; // and/d
      8'h06: map_desc = 14'h0143; // or/w
      8'h07: map_desc = 14'h01C3; // or/d
      8'h08: map_desc = 14'h0144; // xor/w
      8'h09: map_desc = 14'h01C4; // xor/d
      8'h0A: map_desc = 14'h0145; // not/w
      8'h0B: map_desc = 14'h01C5; // not/d
      8'h0C: map_desc = 14'h0146; // sll/w
      8'h0D: map_desc = 14'h01C6; // sll/d
      8'h0E: map_desc = 14'h0147; // srl/w
      8'h0F: map_desc = 14'h01C7; // srl/d
      8'h10: map_desc = 14'h0148; // sra/w
      8'h11: map_desc = 14'h01C8; // sra/d
      8'h12: map_desc = 14'h0149; // mul/w
      8'h13: map_desc = 14'h01C9; // mul/d
      8'h14: map_desc = 14'h01CA; // mulh/d
      8'h15: map_desc = 14'h01CB; // mulhu/d
      8'h16: map_desc = 14'h01CC; // mulhsu/d
      8'h17: map_desc = 14'h014D; // div/w
      8'h18: map_desc = 14'h01CD; // div/d
      8'h19: map_desc = 14'h014E; // divu/w
      8'h1A: map_desc = 14'h01CE; // divu/d
      8'h1B: map_desc = 14'h014F; // rem/w
      8'h1C: map_desc = 14'h01CF; // rem/d
      8'h1D: map_desc = 14'h0150; // remu/w
      8'h1E: map_desc = 14'h01D0; // remu/d
      8'h1F: map_desc = 14'h0011; // add.c
      8'h20: map_desc = 14'h0012; // adc
      8'h21: map_desc = 14'h0013; // sub.c
      8'h22: map_desc = 14'h0014; // sbc
      8'h23: map_desc = 14'h0015; // pand
      8'h24: map_desc = 14'h0016; // por
      8'h25: map_desc = 14'h0017; // pxor
      8'h26: map_desc = 14'h0018; // pnot
      8'h27: map_desc = 14'h0019; // pmov
      8'h28: map_desc = 14'h015A; // cmp/w/eq
      8'h29: map_desc = 14'h01DA; // cmp/d/eq
      8'h2A: map_desc = 14'h035A; // cmp/w/ne
      8'h2B: map_desc = 14'h03DA; // cmp/d/ne
      8'h2C: map_desc = 14'h055A; // cmp/w/lt
      8'h2D: map_desc = 14'h05DA; // cmp/d/lt
      8'h2E: map_desc = 14'h0D5A; // cmp/w/le
      8'h2F: map_desc = 14'h0DDA; // cmp/d/le
      8'h30: map_desc = 14'h0F5A; // cmp/w/gt
      8'h31: map_desc = 14'h0FDA; // cmp/d/gt
      8'h32: map_desc = 14'h075A; // cmp/w/ge
      8'h33: map_desc = 14'h07DA; // cmp/d/ge
      8'h34: map_desc = 14'h095A; // cmp/w/ltu
      8'h35: map_desc = 14'h09DA; // cmp/d/ltu
      8'h36: map_desc = 14'h115A; // cmp/w/leu
      8'h37: map_desc = 14'h11DA; // cmp/d/leu
      8'h38: map_desc = 14'h135A; // cmp/w/gtu
      8'h39: map_desc = 14'h13DA; // cmp/d/gtu
      8'h3A: map_desc = 14'h0B5A; // cmp/w/geu
      8'h3B: map_desc = 14'h0BDA; // cmp/d/geu
      8'h3C: map_desc = 14'h01DB; // sel/d
      8'h3D: map_desc = 14'h005C; // ld/b
      8'h3E: map_desc = 14'h009C; // ld/bu
      8'h3F: map_desc = 14'h00DC; // ld/h
      8'h40: map_desc = 14'h011C; // ld/hu
      8'h41: map_desc = 14'h015C; // ld/w
      8'h42: map_desc = 14'h019C; // ld/wu
      8'h43: map_desc = 14'h01DC; // ld/d
      8'h44: map_desc = 14'h005E; // st/b
      8'h45: map_desc = 14'h00DE; // st/h
      8'h46: map_desc = 14'h015E; // st/w
      8'h47: map_desc = 14'h01DE; // st/d
      8'h48: map_desc = 14'h005D; // ldx/b
      8'h49: map_desc = 14'h009D; // ldx/bu
      8'h4A: map_desc = 14'h00DD; // ldx/h
      8'h4B: map_desc = 14'h011D; // ldx/hu
      8'h4C: map_desc = 14'h015D; // ldx/w
      8'h4D: map_desc = 14'h019D; // ldx/wu
      8'h4E: map_desc = 14'h01DD; // ldx/d
      8'h4F: map_desc = 14'h005F; // stx/b
      8'h50: map_desc = 14'h00DF; // stx/h
      8'h51: map_desc = 14'h015F; // stx/w
      8'h52: map_desc = 14'h01DF; // stx/d
      8'h53: map_desc = 14'h0160; // lr/w
      8'h54: map_desc = 14'h01E0; // lr/d
      8'h55: map_desc = 14'h0161; // sc/w
      8'h56: map_desc = 14'h01E1; // sc/d
      8'h57: map_desc = 14'h0162; // amoswap/w
      8'h58: map_desc = 14'h01E2; // amoswap/d
      8'h59: map_desc = 14'h0163; // amoadd/w
      8'h5A: map_desc = 14'h01E3; // amoadd/d
      8'h5B: map_desc = 14'h0164; // amoand/w
      8'h5C: map_desc = 14'h01E4; // amoand/d
      8'h5D: map_desc = 14'h0165; // amoor/w
      8'h5E: map_desc = 14'h01E5; // amoor/d
      8'h5F: map_desc = 14'h0166; // amoxor/w
      8'h60: map_desc = 14'h01E6; // amoxor/d
      8'h61: map_desc = 14'h0167; // amomin/w
      8'h62: map_desc = 14'h01E7; // amomin/d
      8'h63: map_desc = 14'h0168; // amomax/w
      8'h64: map_desc = 14'h01E8; // amomax/d
      8'h65: map_desc = 14'h0169; // amominu/w
      8'h66: map_desc = 14'h01E9; // amominu/d
      8'h67: map_desc = 14'h016A; // amomaxu/w
      8'h68: map_desc = 14'h01EA; // amomaxu/d
      8'h69: map_desc = 14'h002B; // jmp
      8'h6A: map_desc = 14'h002C; // call
      8'h6B: map_desc = 14'h002D; // ret
      8'h6C: map_desc = 14'h002E; // syscall
      8'h6D: map_desc = 14'h002F; // ebreak
      8'h6E: map_desc = 14'h0030; // fence
      8'h6F: map_desc = 14'h0031; // ifence
      8'h70: map_desc = 14'h0032; // nop
      8'h71: map_desc = 14'h2140; // add/w
      8'h72: map_desc = 14'h21C0; // add/d
      8'h73: map_desc = 14'h2141; // sub/w
      8'h74: map_desc = 14'h21C1; // sub/d
      8'h75: map_desc = 14'h2142; // and/w
      8'h76: map_desc = 14'h21C2; // and/d
      8'h77: map_desc = 14'h2143; // or/w
      8'h78: map_desc = 14'h21C3; // or/d
      8'h79: map_desc = 14'h2144; // xor/w
      8'h7A: map_desc = 14'h21C4; // xor/d
      8'h7B: map_desc = 14'h2145; // not/w
      8'h7C: map_desc = 14'h21C5; // not/d
      8'h7D: map_desc = 14'h2146; // sll/w
      8'h7E: map_desc = 14'h21C6; // sll/d
      8'h7F: map_desc = 14'h2147; // srl/w
      8'h80: map_desc = 14'h21C7; // srl/d
      8'h81: map_desc = 14'h2148; // sra/w
      8'h82: map_desc = 14'h21C8; // sra/d
      8'h83: map_desc = 14'h202B; // jmp
      8'h84: map_desc = 14'h202C; // call
      8'h85: map_desc = 14'h005C; // ld/b
      8'h86: map_desc = 14'h009C; // ld/bu
      8'h87: map_desc = 14'h00DC; // ld/h
      8'h88: map_desc = 14'h011C; // ld/hu
      8'h89: map_desc = 14'h015C; // ld/w
      8'h8A: map_desc = 14'h019C; // ld/wu
      8'h8B: map_desc = 14'h01DC; // ld/d
      8'h8C: map_desc = 14'h005E; // st/b
      8'h8D: map_desc = 14'h00DE; // st/h
      8'h8E: map_desc = 14'h015E; // st/w
      8'h8F: map_desc = 14'h01DE; // st/d
      8'h90: map_desc = 14'h005D; // ldx/b
      8'h91: map_desc = 14'h009D; // ldx/bu
      8'h92: map_desc = 14'h00DD; // ldx/h
      8'h93: map_desc = 14'h011D; // ldx/hu
      8'h94: map_desc = 14'h015D; // ldx/w
      8'h95: map_desc = 14'h019D; // ldx/wu
      8'h96: map_desc = 14'h01DD; // ldx/d
      8'h97: map_desc = 14'h005F; // stx/b
      8'h98: map_desc = 14'h00DF; // stx/h
      8'h99: map_desc = 14'h015F; // stx/w
      8'h9A: map_desc = 14'h01DF; // stx/d
      8'h9B: map_desc = 14'h0160; // lr/w
      8'h9C: map_desc = 14'h01E0; // lr/d
      8'h9D: map_desc = 14'h0161; // sc/w
      8'h9E: map_desc = 14'h01E1; // sc/d
      8'h9F: map_desc = 14'h0162; // amoswap/w
      8'hA0: map_desc = 14'h01E2; // amoswap/d
      8'hA1: map_desc = 14'h0163; // amoadd/w
      8'hA2: map_desc = 14'h01E3; // amoadd/d
      8'hA3: map_desc = 14'h0164; // amoand/w
      8'hA4: map_desc = 14'h01E4; // amoand/d
      8'hA5: map_desc = 14'h0165; // amoor/w
      8'hA6: map_desc = 14'h01E5; // amoor/d
      8'hA7: map_desc = 14'h0166; // amoxor/w
      8'hA8: map_desc = 14'h01E6; // amoxor/d
      8'hA9: map_desc = 14'h0167; // amomin/w
      8'hAA: map_desc = 14'h01E7; // amomin/d
      8'hAB: map_desc = 14'h0168; // amomax/w
      8'hAC: map_desc = 14'h01E8; // amomax/d
      8'hAD: map_desc = 14'h0169; // amominu/w
      8'hAE: map_desc = 14'h01E9; // amominu/d
      8'hAF: map_desc = 14'h016A; // amomaxu/w
      8'hB0: map_desc = 14'h01EA; // amomaxu/d
      default: map_desc = 14'h0000;
    endcase
  end
endfunction
// @@END_GEN_DESC@@

// ---- typed aliases over the generated NWISA v0.3 macros ------------------
localparam [3:0] RC_INT   = `UISA_RC_INT;
localparam [3:0] RC_TEMP  = `UISA_RC_TEMP_INT;
localparam [3:0] RC_PRED  = `UISA_RC_PRED;
localparam [3:0] RC_SCR   = `UISA_RC_SCRATCH_INT;

localparam [4:0] OC_INT_ALU    = `UISA_OC_INT_ALU;
localparam [4:0] OC_INT_SHIFT  = `UISA_OC_INT_SHIFT;
localparam [4:0] OC_INT_MUL    = `UISA_OC_INT_MUL;
localparam [4:0] OC_INT_DIV    = `UISA_OC_INT_DIV;
localparam [4:0] OC_CMP_TEST   = `UISA_OC_CMP_TEST;
localparam [4:0] OC_SEL_CMOV   = `UISA_OC_SEL_CMOV;
localparam [4:0] OC_LOAD       = `UISA_OC_LOAD;
localparam [4:0] OC_STORE_ADDR = `UISA_OC_STORE_ADDR;
localparam [4:0] OC_BRANCH     = `UISA_OC_BRANCH;
localparam [4:0] OC_BARRIER    = `UISA_OC_BARRIER;
localparam [4:0] OC_SYSTEM     = `UISA_OC_SYSTEM;
localparam [4:0] OC_PRED_OP    = `UISA_OC_PRED_OP;
localparam [4:0] OC_ILLEGAL    = `UISA_OC_ILLEGAL;

localparam [7:0] FN_ADD = `UISA_FN_ADD;
localparam [7:0] FN_SUB = `UISA_FN_SUB;
localparam [7:0] FN_AND = `UISA_FN_AND;
localparam [7:0] FN_OR  = `UISA_FN_OR;
localparam [7:0] FN_XOR = `UISA_FN_XOR;
localparam [7:0] FN_MOV = `UISA_FN_MOV;
localparam [7:0] FN_MAX = `UISA_FN_MAX;
localparam [7:0] FN_MAXU = `UISA_FN_MAXU;
localparam [7:0] FN_MIN = `UISA_FN_MIN;
localparam [7:0] FN_MINU = `UISA_FN_MINU;
localparam [7:0] FN_SWAP = `UISA_FN_SWAP;
localparam [7:0] FN_NOP = `UISA_FN_NOP;
localparam [7:0] FN_NOT = `UISA_FN_NOT;
localparam [7:0] FN_ADD_C = `UISA_FN_ADD_C;
localparam [7:0] FN_ADC = `UISA_FN_ADC;
localparam [7:0] FN_SUB_C = `UISA_FN_SUB_C;
localparam [7:0] FN_SBC = `UISA_FN_SBC;
localparam [7:0] FN_LSL = `UISA_FN_LSL;
localparam [7:0] FN_LSR = `UISA_FN_LSR;
localparam [7:0] FN_ASR = `UISA_FN_ASR;
localparam [7:0] FN_MUL = `UISA_FN_MUL;
localparam [7:0] FN_MULH = `UISA_FN_MULH;
localparam [7:0] FN_MULHU = `UISA_FN_MULHU;
localparam [7:0] FN_MULHSU = `UISA_FN_MULHSU;
localparam [7:0] FN_DIV = `UISA_FN_DIV;
localparam [7:0] FN_DIVU = `UISA_FN_DIVU;
localparam [7:0] FN_REM = `UISA_FN_REM;
localparam [7:0] FN_REMU = `UISA_FN_REMU;
localparam [7:0] FN_CMP = `UISA_FN_CMP;
localparam [7:0] FN_CSEL = `UISA_FN_CSEL;
localparam [7:0] FN_PAND = `UISA_FN_PAND;
localparam [7:0] FN_POR = `UISA_FN_POR;
localparam [7:0] FN_PXOR = `UISA_FN_PXOR;
localparam [7:0] FN_PNOT = `UISA_FN_PNOT;
localparam [7:0] FN_PMOV = `UISA_FN_PMOV;
localparam [7:0] FN_LD = `UISA_FN_LD;
localparam [7:0] FN_LD_EXCL = `UISA_FN_LD_EXCL;
localparam [7:0] FN_LD_AMO = `UISA_FN_LD_AMO;
localparam [7:0] FN_ST = `UISA_FN_ST;
localparam [7:0] FN_ST_EXCL = `UISA_FN_ST_EXCL;
localparam [7:0] FN_ST_AMO = `UISA_FN_ST_AMO;
localparam [7:0] FN_JMP = `UISA_FN_JMP;
localparam [7:0] FN_CALL = `UISA_FN_CALL;
localparam [7:0] FN_RET = `UISA_FN_RET;
localparam [7:0] FN_JMPR = `UISA_FN_JMPR;
localparam [7:0] FN_FENCE = `UISA_FN_FENCE;
localparam [7:0] FN_FENCE_I = `UISA_FN_FENCE_I;
localparam [7:0] FN_ECALL = `UISA_FN_ECALL;
localparam [7:0] FN_EBREAK = `UISA_FN_EBREAK;
localparam [7:0] FN_ILLEGAL_OP = `UISA_FN_ILLEGAL_OP;

localparam [3:0] OS_B8 = `UISA_OS_B8;
localparam [3:0] OS_B16 = `UISA_OS_B16;
localparam [3:0] OS_B32 = `UISA_OS_B32;
localparam [3:0] OS_B64 = `UISA_OS_B64;

localparam [3:0] RM_NONE = `UISA_RM_NONE;
localparam [3:0] RM_SEXT = `UISA_RM_SEXT;
localparam [3:0] RM_ZEXT = `UISA_RM_ZEXT;
localparam [3:0] RM_W32 = `UISA_RM_W32;
localparam [3:0] RM_MERGE64 = `UISA_RM_MERGE64;
localparam [3:0] RM_MERGE_W32 = `UISA_RM_MERGE_W32;

localparam [1:0] IK_NONE = `UISA_IK_NONE;
localparam [1:0] IK_INLINE = `UISA_IK_INLINE;

localparam [15:0] AT_AQ = {4'b0000, `UISA_ATTR_AQ};
localparam [15:0] AT_RL = {4'b0000, `UISA_ATTR_RL};
localparam [15:0] AT_INDEXED = {4'b0000, `UISA_ATTR_INDEXED};
localparam [15:0] AT_PRED = `UISA_ATTR_PREDICATED;
localparam [15:0] AT_BE = `UISA_ATTR_BE;
localparam [15:0] AT_SO = `UISA_ATTR_SO;

localparam [2:0] CK_GROUP = `UISA_CK_GROUP;
localparam [3:0] CF_SEQ = `UISA_CF_SEQ;
localparam [3:0] CF_JMP = `UISA_CF_JMP;
localparam [3:0] CF_CALL = `UISA_CF_CALL;
localparam [3:0] CF_RET = `UISA_CF_RET;
localparam [3:0] CF_TRAP = `UISA_CF_TRAP;
localparam [3:0] CF_INDIRECT_BR = `UISA_CF_INDIRECT_BR;
localparam [5:0] XC_NONE = `UISA_XC_NONE;
localparam [5:0] XC_ILLEGAL = `UISA_XC_ILLEGAL;

// ---- internal operation-kind descriptor (per canonical mnemonic) ---------
localparam [5:0] K_ADD = 6'd0;
localparam [5:0] K_SUB = 6'd1;
localparam [5:0] K_AND = 6'd2;
localparam [5:0] K_OR = 6'd3;
localparam [5:0] K_XOR = 6'd4;
localparam [5:0] K_NOT = 6'd5;
localparam [5:0] K_SLL = 6'd6;
localparam [5:0] K_SRL = 6'd7;
localparam [5:0] K_SRA = 6'd8;
localparam [5:0] K_MUL = 6'd9;
localparam [5:0] K_MULH = 6'd10;
localparam [5:0] K_MULHU = 6'd11;
localparam [5:0] K_MULHSU = 6'd12;
localparam [5:0] K_DIV = 6'd13;
localparam [5:0] K_DIVU = 6'd14;
localparam [5:0] K_REM = 6'd15;
localparam [5:0] K_REMU = 6'd16;
localparam [5:0] K_ADD_C = 6'd17;
localparam [5:0] K_ADC = 6'd18;
localparam [5:0] K_SUB_C = 6'd19;
localparam [5:0] K_SBC = 6'd20;
localparam [5:0] K_PAND = 6'd21;
localparam [5:0] K_POR = 6'd22;
localparam [5:0] K_PXOR = 6'd23;
localparam [5:0] K_PNOT = 6'd24;
localparam [5:0] K_PMOV = 6'd25;
localparam [5:0] K_CMP = 6'd26;
localparam [5:0] K_SEL = 6'd27;
localparam [5:0] K_LD = 6'd28;
localparam [5:0] K_LDX = 6'd29;
localparam [5:0] K_ST = 6'd30;
localparam [5:0] K_STX = 6'd31;
localparam [5:0] K_LR = 6'd32;
localparam [5:0] K_SC = 6'd33;
localparam [5:0] K_AMO_SWAP = 6'd34;
localparam [5:0] K_AMO_ADD = 6'd35;
localparam [5:0] K_AMO_AND = 6'd36;
localparam [5:0] K_AMO_OR = 6'd37;
localparam [5:0] K_AMO_XOR = 6'd38;
localparam [5:0] K_AMO_MIN = 6'd39;
localparam [5:0] K_AMO_MAX = 6'd40;
localparam [5:0] K_AMO_MINU = 6'd41;
localparam [5:0] K_AMO_MAXU = 6'd42;
localparam [5:0] K_JMP = 6'd43;
localparam [5:0] K_CALL = 6'd44;
localparam [5:0] K_RET = 6'd45;
localparam [5:0] K_SYSCALL = 6'd46;
localparam [5:0] K_EBREAK = 6'd47;
localparam [5:0] K_FENCE = 6'd48;
localparam [5:0] K_IFENCE = 6'd49;
localparam [5:0] K_NOP = 6'd50;

// ---- packed field aliases (NWISA profile; LSB-first) ---------------------
`define LUOP_OC   cur[`UISA_LUOP_OP_CLASS]
`define LUOP_FN   cur[`UISA_LUOP_FUNCTION_ID]
`define LUOP_S0   cur[`UISA_LUOP_SRC0_VLD_HI:`UISA_LUOP_SRC0_CLASS_LO]
`define LUOP_S1   cur[`UISA_LUOP_SRC1_VLD_HI:`UISA_LUOP_SRC1_CLASS_LO]
`define LUOP_S2   cur[`UISA_LUOP_SRC2_VLD_HI:`UISA_LUOP_SRC2_CLASS_LO]
`define LUOP_DST  cur[`UISA_LUOP_DST_VLD_HI:`UISA_LUOP_DST_CLASS_LO]
`define LUOP_PS   cur[`UISA_LUOP_PRED_SRC_VLD_HI:`UISA_LUOP_PRED_SRC_CLASS_LO]
`define LUOP_PD   cur[`UISA_LUOP_PRED_DST_VLD_HI:`UISA_LUOP_PRED_DST_CLASS_LO]
`define LUOP_OS   cur[`UISA_LUOP_OPERAND_SIZE]
`define LUOP_RM   cur[`UISA_LUOP_RESULT_MODE]
`define LUOP_IMM  cur[`UISA_LUOP_IMM]
`define LUOP_IK   cur[`UISA_LUOP_IMM_KIND]
`define LUOP_PC   cur[`UISA_LUOP_PC_SRC]
`define LUOP_ATTR cur[`UISA_LUOP_ATTRIBUTES]
`define LUOP_FT   cur[`UISA_LUOP_FAULT_SLOT]

// ---- helper functions ----------------------------------------------------
function [10:0] mkref;
  input [3:0] cls;
  input [5:0] idx;
  input       vld;
  begin
    mkref = {vld, idx, cls};
  end
endfunction

function [10:0] oref;
  input [2:0] cat;
  input [5:0] idx;
  input       isdst;
  begin
    if (cat == 3'd0) begin
      if (isdst && (idx == 6'd0))
        oref = 11'd0;
      else
        oref = {1'b1, idx, RC_INT};
    end else if (cat == 3'd1) begin
      oref = {1'b1, idx, RC_TEMP};
    end else begin
      oref = 11'd0;
    end
  end
endfunction

function isimm;
  input [2:0] cat;
  begin
    isimm = (cat == 3'd3) || (cat == 3'd4);
  end
endfunction

function [3:0] mem_os;
  input [2:0] sz;
  begin
    case (sz)
      3'd1, 3'd2: mem_os = OS_B8;
      3'd3, 3'd4: mem_os = OS_B16;
      3'd5, 3'd6: mem_os = OS_B32;
      3'd7:       mem_os = OS_B64;
      default:    mem_os = OS_B8;
    endcase
  end
endfunction

function [3:0] load_rm;
  input [2:0] sz;
  begin
    case (sz)
      3'd1, 3'd3, 3'd5: load_rm = RM_SEXT;
      3'd2, 3'd4, 3'd6: load_rm = RM_ZEXT;
      default:          load_rm = RM_NONE;
    endcase
  end
endfunction

// ---- combinational mapping state ----------------------------------------
reg [201:0]        cur;
reg [201:0]        mat;
reg [48:0]         macro_r;
integer            p;
integer            scr_next;
integer            i;
reg [268:0]        rec;
reg [1:0]          form;
reg [7:0]          opc;
reg [3:0]          dfunc;
reg                dsz;
reg [13:0]         desc;
reg [5:0]          kind;
reg [2:0]          sz;
reg [3:0]          cnd;
reg                gable;
reg [3:0]          ft;
reg [4:0]          gpred;
reg                be_q;
reg [1:0]          ordv;
reg [2:0]          cat0, cat1, cat2;
reg [5:0]          idx0, idx1, idx2;
reg [63:0]         imm0, imm1, imm2;
reg [4:0]          pq_q, cout_q, cin_q;
reg [4:0]          oc_r;
reg [7:0]          fn_r;
reg [3:0]          os_r, rm_r;
reg [15:0]         attr_v;
reg                guarded;
reg                serial;
reg                cf_set;
reg                trap_seen;
reg [3:0]          cf_val;
reg [5:0]          kk;
reg [4:0]          kold, knew;
integer            j;

task push_cur;
  begin
    uops_flat[p*202 +: 202] = cur;
    p = p + 1;
    cur = 202'd0;
  end
endtask

task emit_mat;
  input [63:0] val;
  begin
    mat = 202'd0;
    mat[`UISA_LUOP_OP_CLASS]    = OC_INT_ALU;
    mat[`UISA_LUOP_FUNCTION_ID] = FN_ADD;
    mat[`UISA_LUOP_DST_VLD_HI:`UISA_LUOP_DST_CLASS_LO] = {1'b1, scr_next[5:0], RC_SCR};
    mat[`UISA_LUOP_SRC0_VLD_HI:`UISA_LUOP_SRC0_CLASS_LO] = {1'b1, 6'd0, RC_INT};
    mat[`UISA_LUOP_IMM]         = val;
    mat[`UISA_LUOP_IMM_KIND]    = IK_INLINE;
    mat[`UISA_LUOP_OPERAND_SIZE] = OS_B64;
    mat[`UISA_LUOP_RESULT_MODE] = RM_NONE;
    mat[`UISA_LUOP_FAULT_SLOT]  = ft;
    uops_flat[p*202 +: 202] = mat;
    p = p + 1;
    scr_next = scr_next + 1;
  end
endtask

task map_bin_srcs;
  begin
    if (isimm(cat1) && isimm(cat2)) begin
      kk = scr_next[5:0];
      emit_mat(imm2);
      cur[`UISA_LUOP_SRC0_VLD_HI:`UISA_LUOP_SRC0_CLASS_LO] = 11'd0;
      cur[`UISA_LUOP_SRC1_VLD_HI:`UISA_LUOP_SRC1_CLASS_LO] = {1'b1, kk, RC_SCR};
      cur[`UISA_LUOP_IMM]      = imm1;
      cur[`UISA_LUOP_IMM_KIND] = IK_INLINE;
    end else if (isimm(cat1)) begin
      cur[`UISA_LUOP_SRC0_VLD_HI:`UISA_LUOP_SRC0_CLASS_LO] = 11'd0;
      cur[`UISA_LUOP_SRC1_VLD_HI:`UISA_LUOP_SRC1_CLASS_LO] = oref(cat2, idx2, 1'b0);
      cur[`UISA_LUOP_IMM]      = imm1;
      cur[`UISA_LUOP_IMM_KIND] = IK_INLINE;
    end else if (isimm(cat2)) begin
      cur[`UISA_LUOP_SRC0_VLD_HI:`UISA_LUOP_SRC0_CLASS_LO] = oref(cat1, idx1, 1'b0);
      cur[`UISA_LUOP_SRC1_VLD_HI:`UISA_LUOP_SRC1_CLASS_LO] = 11'd0;
      cur[`UISA_LUOP_IMM]      = imm2;
      cur[`UISA_LUOP_IMM_KIND] = IK_INLINE;
    end else begin
      cur[`UISA_LUOP_SRC0_VLD_HI:`UISA_LUOP_SRC0_CLASS_LO] = oref(cat1, idx1, 1'b0);
      cur[`UISA_LUOP_SRC1_VLD_HI:`UISA_LUOP_SRC1_CLASS_LO] = oref(cat2, idx2, 1'b0);
      cur[`UISA_LUOP_IMM]      = 64'd0;
      cur[`UISA_LUOP_IMM_KIND] = IK_NONE;
    end
  end
endtask

wire _unused = &{rec[20], rec[38], rec[39], rec[15], rec[113], rec[114],
                  rec[188], rec[189]};

// ---- main combinational mapper ------------------------------------------
always @* begin
  macro_t    = 49'd0;
  macro_r    = 49'd0;
  n_pieces   = 7'd0;
  n_scratch  = 6'd0;
  n_gt64     = 1'b0;
  trap_present = 1'b0;
  for (j = 0; j < 64; j = j + 1)
    uops_flat[j*202 +: 202] = 202'd0;
  p          = 0;
  scr_next   = 0;
  serial     = 1'b0;
  cf_set     = 1'b0;
  trap_seen  = 1'b0;
  cf_val     = CF_SEQ;
  cur        = 202'd0;
  mat        = 202'd0;
  rec        = 269'd0;
  form       = 2'd0;
  opc        = 8'd0;
  dfunc      = 4'd0;
  dsz        = 1'b0;
  desc       = 14'd0;
  kind       = K_NOP;
  sz         = 3'd0;
  cnd        = 4'd0;
  gable      = 1'b0;
  ft         = 4'd0;
  gpred      = 5'd0;
  be_q       = 1'b0;
  ordv       = 2'd0;
  cat0       = 3'd0; cat1 = 3'd0; cat2 = 3'd0;
  idx0       = 6'd0; idx1 = 6'd0; idx2 = 6'd0;
  imm0       = 64'd0; imm1 = 64'd0; imm2 = 64'd0;
  pq_q       = 5'd0; cout_q = 5'd0; cin_q = 5'd0;
  oc_r       = 5'd0; fn_r = 8'd0; os_r = 4'd0; rm_r = 4'd0;
  attr_v     = 16'd0; guarded = 1'b0; kk = 6'd0;
  kold       = 5'd0; knew = 5'd0;

  if (illegal) begin
    // Single illegal/fetch-exception placeholder uop (contract 4.5 / OQ-12).
    cur = 202'd0;
    cur[`UISA_LUOP_OP_CLASS]     = OC_ILLEGAL;
    cur[`UISA_LUOP_FUNCTION_ID]  = FN_ILLEGAL_OP;
    cur[`UISA_LUOP_OPERAND_SIZE] = OS_B8;
    cur[`UISA_LUOP_RESULT_MODE]  = RM_NONE;
    uops_flat[0 +: 202] = cur;
    p = 1;
  end else begin
    for (i = 0; i < 13; i = i + 1) begin
      if (i < real_op_count) begin
        rec   = dbr_cor[i*269 +: 269];
        form  = rec[1:0];
        opc   = rec[9:2];
        dfunc = rec[13:10];
        dsz   = rec[14];
        ft    = rec[19:16];
        gpred = rec[25:21];
        be_q  = rec[26];
        ordv  = rec[28:27];

        cat0 = rec[31:29];  idx0 = rec[37:32];  imm0 = rec[103:40];
        cat1 = rec[106:104]; idx1 = rec[112:107]; imm1 = rec[178:115];
        cat2 = rec[181:179]; idx2 = rec[187:182]; imm2 = rec[253:190];
        pq_q   = rec[258:254];
        cout_q = rec[263:259];
        cin_q  = rec[268:264];

        if (form == 2'd0) begin
          desc  = map_desc(opc);
          kind  = desc[5:0];
          sz    = desc[8:6];
          cnd   = desc[12:9];
          gable = desc[13];
        end else begin
          kind  = {2'b00, dfunc};
          sz    = dsz ? 3'd7 : 3'd5;
          cnd   = 4'd0;
          gable = 1'b0;
        end

        begin
          attr_v = 16'd0;
          if (be_q) attr_v = attr_v | AT_BE;
          if (ordv == 2'd1) attr_v = attr_v | AT_AQ;
          else if (ordv == 2'd2) attr_v = attr_v | AT_RL;
          else if (ordv == 2'd3) attr_v = attr_v | AT_SO;
        end

        cur = 202'd0;
        oc_r = OC_INT_ALU;
        fn_r = FN_NOP;
        os_r = OS_B8;
        rm_r = RM_NONE;
        guarded = gable && (gpred != 5'd0);

        // ---- integer ALU / shift / mul / div (O and D-half) ----
        if (kind <= K_XOR) begin
          case (kind)
            K_ADD: begin oc_r = OC_INT_ALU;   fn_r = FN_ADD; end
            K_SUB: begin oc_r = OC_INT_ALU;   fn_r = FN_SUB; end
            K_AND: begin oc_r = OC_INT_ALU;   fn_r = FN_AND; end
            K_OR:  begin oc_r = OC_INT_ALU;   fn_r = FN_OR;  end
            default: begin oc_r = OC_INT_ALU; fn_r = FN_XOR; end
          endcase
          if (sz == 3'd5) begin
            os_r = OS_B32;
            rm_r = guarded ? RM_MERGE_W32 : RM_W32;
          end else begin
            os_r = OS_B64;
            rm_r = guarded ? RM_MERGE64 : RM_NONE;
          end
          `LUOP_OC = oc_r;
          `LUOP_FN = fn_r;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_OS = os_r;
          `LUOP_RM = rm_r;
          `LUOP_FT = ft;
          if (guarded) begin
            `LUOP_ATTR = AT_PRED;
            `LUOP_PS = {1'b1, 1'b0, gpred, RC_PRED};
          end
          map_bin_srcs;
          push_cur;
        end else if (kind == K_NOT) begin
          if (sz == 3'd5) begin
            os_r = OS_B32;
            rm_r = guarded ? RM_MERGE_W32 : RM_W32;
          end else begin
            os_r = OS_B64;
            rm_r = guarded ? RM_MERGE64 : RM_NONE;
          end
          `LUOP_OC = OC_INT_ALU;
          `LUOP_FN = FN_NOT;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_OS = os_r;
          `LUOP_RM = rm_r;
          `LUOP_FT = ft;
          if (guarded) begin
            `LUOP_ATTR = AT_PRED;
            `LUOP_PS = {1'b1, 1'b0, gpred, RC_PRED};
          end
          if (isimm(cat1)) begin
            `LUOP_S0 = 11'd0;
            `LUOP_IMM = imm1;
            `LUOP_IK = IK_INLINE;
          end else begin
            `LUOP_S0 = oref(cat1, idx1, 1'b0);
            `LUOP_IMM = 64'd0;
            `LUOP_IK = IK_NONE;
          end
          push_cur;
        end else if (kind <= K_REMU) begin
          case (kind)
            K_SLL:   begin oc_r = OC_INT_SHIFT; fn_r = FN_LSL; end
            K_SRL:   begin oc_r = OC_INT_SHIFT; fn_r = FN_LSR; end
            K_SRA:   begin oc_r = OC_INT_SHIFT; fn_r = FN_ASR; end
            K_MUL:   begin oc_r = OC_INT_MUL;   fn_r = FN_MUL; end
            K_MULH:  begin oc_r = OC_INT_MUL;   fn_r = FN_MULH; end
            K_MULHU: begin oc_r = OC_INT_MUL;   fn_r = FN_MULHU; end
            K_MULHSU: begin oc_r = OC_INT_MUL;  fn_r = FN_MULHSU; end
            K_DIV:   begin oc_r = OC_INT_DIV;   fn_r = FN_DIV; end
            K_DIVU:  begin oc_r = OC_INT_DIV;   fn_r = FN_DIVU; end
            K_REM:   begin oc_r = OC_INT_DIV;   fn_r = FN_REM; end
            default: begin oc_r = OC_INT_DIV;   fn_r = FN_REMU; end
          endcase
          if ((kind == K_MULH) || (kind == K_MULHU) || (kind == K_MULHSU)) begin
            os_r = OS_B64;
            rm_r = RM_NONE;
          end else if (sz == 3'd5) begin
            os_r = OS_B32;
            rm_r = guarded ? RM_MERGE_W32 : RM_W32;
          end else begin
            os_r = OS_B64;
            rm_r = guarded ? RM_MERGE64 : RM_NONE;
          end
          `LUOP_OC = oc_r;
          `LUOP_FN = fn_r;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_OS = os_r;
          `LUOP_RM = rm_r;
          `LUOP_FT = ft;
          if (guarded) begin
            `LUOP_ATTR = AT_PRED;
            `LUOP_PS = {1'b1, 1'b0, gpred, RC_PRED};
          end
          map_bin_srcs;
          push_cur;
        end else if (kind <= K_SBC) begin
          // carry ops add.c / adc / sub.c / sbc
          case (kind)
            K_ADD_C: fn_r = FN_ADD_C;
            K_ADC:   fn_r = FN_ADC;
            K_SUB_C: fn_r = FN_SUB_C;
            default: fn_r = FN_SBC;
          endcase
          `LUOP_OC = OC_INT_ALU;
          `LUOP_FN = fn_r;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_PD = {1'b1, 1'b0, cout_q, RC_PRED};
          if ((kind == K_ADC) || (kind == K_SBC))
            `LUOP_PS = {1'b1, 1'b0, cin_q, RC_PRED};
          `LUOP_OS = OS_B64;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          map_bin_srcs;
          push_cur;
        end else if (kind <= K_PXOR) begin
          // predicate logic pand/por/pxor
          case (kind)
            K_PAND: fn_r = FN_PAND;
            K_POR:  fn_r = FN_POR;
            default: fn_r = FN_PXOR;
          endcase
          `LUOP_OC = OC_PRED_OP;
          `LUOP_FN = fn_r;
          `LUOP_PD = {1'b1, idx0, RC_PRED};
          `LUOP_S0 = {1'b1, idx1, RC_PRED};
          `LUOP_S1 = {1'b1, idx2, RC_PRED};
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          push_cur;
        end else if (kind <= K_PMOV) begin
          // predicate logic pnot/pmov (single source)
          if (kind == K_PNOT) fn_r = FN_PNOT;
          else fn_r = FN_PMOV;
          `LUOP_OC = OC_PRED_OP;
          `LUOP_FN = fn_r;
          `LUOP_PD = {1'b1, idx0, RC_PRED};
          `LUOP_S0 = {1'b1, idx1, RC_PRED};
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          push_cur;
        end else if (kind == K_CMP) begin
          `LUOP_OC = OC_CMP_TEST;
          `LUOP_FN = FN_CMP;
          `LUOP_PD = {1'b1, idx0, RC_PRED};
          `LUOP_ATTR = {12'd0, cnd};
          `LUOP_OS = (sz == 3'd5) ? OS_B32 : OS_B64;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          map_bin_srcs;
          push_cur;
        end else if (kind == K_SEL) begin
          `LUOP_OC = OC_SEL_CMOV;
          `LUOP_FN = FN_CSEL;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_PS = {1'b1, 1'b0, pq_q, RC_PRED};
          `LUOP_OS = OS_B64;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          map_bin_srcs;
          push_cur;
        end else if (kind == K_LD) begin
          `LUOP_OC = OC_LOAD;
          `LUOP_FN = FN_LD;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_S0 = oref(cat1, idx1, 1'b0);
          `LUOP_OS = mem_os(sz);
          `LUOP_RM = load_rm(sz);
          `LUOP_IMM = imm2;
          `LUOP_IK = IK_INLINE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          push_cur;
        end else if (kind == K_LDX) begin
          `LUOP_OC = OC_LOAD;
          `LUOP_FN = FN_LD;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_S0 = oref(cat1, idx1, 1'b0);
          `LUOP_S1 = oref(cat2, idx2, 1'b0);
          `LUOP_OS = mem_os(sz);
          `LUOP_RM = load_rm(sz);
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v | AT_INDEXED;
          `LUOP_FT = ft;
          push_cur;
        end else if (kind == K_ST) begin
          `LUOP_OC = OC_STORE_ADDR;
          `LUOP_FN = FN_ST;
          `LUOP_S0 = oref(cat1, idx1, 1'b0);
          `LUOP_OS = mem_os(sz);
          `LUOP_RM = RM_NONE;
          `LUOP_IMM = imm2;
          `LUOP_IK = IK_INLINE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          if (isimm(cat0)) begin
            kk = scr_next[5:0];
            `LUOP_S2 = {1'b1, kk, RC_SCR};
            emit_mat(imm0);
          end else begin
            `LUOP_S2 = oref(cat0, idx0, 1'b0);
          end
          push_cur;
        end else if (kind == K_STX) begin
          `LUOP_OC = OC_STORE_ADDR;
          `LUOP_FN = FN_ST;
          `LUOP_S0 = oref(cat1, idx1, 1'b0);
          `LUOP_S1 = oref(cat2, idx2, 1'b0);
          `LUOP_OS = mem_os(sz);
          `LUOP_RM = RM_NONE;
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v | AT_INDEXED;
          `LUOP_FT = ft;
          if (isimm(cat0)) begin
            kk = scr_next[5:0];
            `LUOP_S2 = {1'b1, kk, RC_SCR};
            emit_mat(imm0);
          end else begin
            `LUOP_S2 = oref(cat0, idx0, 1'b0);
          end
          push_cur;
        end else if (kind == K_LR) begin
          `LUOP_OC = OC_LOAD;
          `LUOP_FN = FN_LD_EXCL;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_S0 = oref(cat1, idx1, 1'b0);
          `LUOP_OS = mem_os(sz);
          `LUOP_RM = (sz == 3'd5) ? RM_W32 : RM_NONE;
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          push_cur;
        end else if (kind == K_SC) begin
          `LUOP_OC = OC_STORE_ADDR;
          `LUOP_FN = FN_ST_EXCL;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_S0 = oref(cat2, idx2, 1'b0);
          `LUOP_S2 = oref(cat1, idx1, 1'b0);
          `LUOP_OS = mem_os(sz);
          `LUOP_RM = RM_NONE;
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          push_cur;
        end else if (kind <= K_AMO_MAXU) begin
          // AMO fixed 4-piece expansion (7.7): load-old -> ALU-new ->
          // store-new -> MOV rd=old (COPY LAST).
          case (kind)
            K_AMO_SWAP: fn_r = FN_SWAP;
            K_AMO_ADD:  fn_r = FN_ADD;
            K_AMO_AND:  fn_r = FN_AND;
            K_AMO_OR:   fn_r = FN_OR;
            K_AMO_XOR:  fn_r = FN_XOR;
            K_AMO_MIN:  fn_r = FN_MIN;
            K_AMO_MAX:  fn_r = FN_MAX;
            K_AMO_MINU: fn_r = FN_MINU;
            default:    fn_r = FN_MAXU;
          endcase
          if (sz == 3'd5) begin
            os_r = OS_B32;
            rm_r = RM_W32;
          end else begin
            os_r = OS_B64;
            rm_r = RM_NONE;
          end
          kold = scr_next[4:0];
          knew = scr_next[4:0] + 5'd1;
          scr_next = scr_next + 2;
          // piece 1: load-old
          cur = 202'd0;
          `LUOP_OC = OC_LOAD;
          `LUOP_FN = FN_LD_AMO;
          `LUOP_DST = {1'b1, 1'b0, kold, RC_SCR};
          `LUOP_S0 = oref(cat2, idx2, 1'b0);
          `LUOP_OS = os_r;
          `LUOP_RM = rm_r;
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          push_cur;
          // piece 2: ALU-new
          `LUOP_OC = OC_INT_ALU;
          `LUOP_FN = fn_r;
          `LUOP_DST = {1'b1, 1'b0, knew, RC_SCR};
          `LUOP_S0 = {1'b1, 1'b0, kold, RC_SCR};
          `LUOP_S1 = oref(cat1, idx1, 1'b0);
          `LUOP_OS = os_r;
          `LUOP_RM = rm_r;
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          push_cur;
          // piece 3: store-new
          `LUOP_OC = OC_STORE_ADDR;
          `LUOP_FN = FN_ST_AMO;
          `LUOP_S0 = oref(cat2, idx2, 1'b0);
          `LUOP_S2 = {1'b1, 1'b0, knew, RC_SCR};
          `LUOP_OS = os_r;
          `LUOP_RM = RM_NONE;
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          push_cur;
          // piece 4: MOV rd = old
          `LUOP_OC = OC_INT_ALU;
          `LUOP_FN = FN_MOV;
          `LUOP_DST = oref(cat0, idx0, 1'b1);
          `LUOP_S0 = {1'b1, 1'b0, kold, RC_SCR};
          `LUOP_OS = OS_B64;
          `LUOP_RM = RM_NONE;
          `LUOP_IMM = 64'd0;
          `LUOP_IK = IK_NONE;
          `LUOP_ATTR = attr_v;
          `LUOP_FT = ft;
          push_cur;
        end else if (kind == K_JMP) begin
          `LUOP_OC = OC_BRANCH;
          `LUOP_PC = 1'b1;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          if ((cat0 == 3'd0) || (cat0 == 3'd1)) begin
            `LUOP_FN = FN_JMPR;
            `LUOP_S0 = oref(cat0, idx0, 1'b0);
            `LUOP_IMM = 64'd0;
            `LUOP_IK = IK_NONE;
            cf_val = CF_INDIRECT_BR;
          end else begin
            `LUOP_FN = FN_JMP;
            `LUOP_IMM = imm0;
            `LUOP_IK = IK_INLINE;
            cf_val = CF_JMP;
          end
          cf_set = 1'b1;
          if (guarded) begin
            `LUOP_ATTR = AT_PRED;
            `LUOP_PS = {1'b1, 1'b0, gpred, RC_PRED};
          end
          push_cur;
        end else if (kind == K_CALL) begin
          `LUOP_OC = OC_BRANCH;
          `LUOP_FN = FN_CALL;
          `LUOP_DST = {1'b1, 6'd31, RC_INT};
          `LUOP_IMM = imm0;
          `LUOP_IK = IK_INLINE;
          `LUOP_PC = 1'b1;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          cf_val = CF_CALL;
          cf_set = 1'b1;
          if (guarded) begin
            `LUOP_ATTR = AT_PRED;
            `LUOP_PS = {1'b1, 1'b0, gpred, RC_PRED};
          end
          push_cur;
        end else if (kind == K_RET) begin
          `LUOP_OC = OC_BRANCH;
          `LUOP_FN = FN_RET;
          `LUOP_S0 = {1'b1, 6'd31, RC_INT};
          `LUOP_PC = 1'b1;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          cf_val = CF_RET;
          cf_set = 1'b1;
          push_cur;
        end else if (kind == K_SYSCALL) begin
          `LUOP_OC = OC_SYSTEM;
          `LUOP_FN = FN_ECALL;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          serial = 1'b1;
          trap_seen = 1'b1;
          push_cur;
        end else if (kind == K_EBREAK) begin
          `LUOP_OC = OC_SYSTEM;
          `LUOP_FN = FN_EBREAK;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          serial = 1'b1;
          trap_seen = 1'b1;
          push_cur;
        end else if (kind == K_FENCE) begin
          `LUOP_OC = OC_BARRIER;
          `LUOP_FN = FN_FENCE;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          serial = 1'b1;
          push_cur;
        end else if (kind == K_IFENCE) begin
          `LUOP_OC = OC_BARRIER;
          `LUOP_FN = FN_FENCE_I;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          serial = 1'b1;
          push_cur;
        end else begin
          // K_NOP (and default)
          `LUOP_OC = OC_INT_ALU;
          `LUOP_FN = FN_NOP;
          `LUOP_OS = OS_B8;
          `LUOP_RM = RM_NONE;
          `LUOP_FT = ft;
          push_cur;
        end
      end
    end
  end

  // ---- global post-processing: macro_ref / group_seq / first / last ----
  if (p > 64) n_gt64 = 1'b1;
  for (j = 0; j < 64; j = j + 1) begin
    if (j < p) begin
      uops_flat[j*202 + `UISA_LUOP_MACRO_REF_LO +: 4] = macro_ref;
      uops_flat[j*202 + `UISA_LUOP_GROUP_SEQ_LO +: 6] = j[5:0];
      if (j == 0) uops_flat[j*202 + `UISA_LUOP_FIRST_HI] = 1'b1;
      if (j == (p - 1)) uops_flat[j*202 + `UISA_LUOP_LAST_HI] = 1'b1;
    end
  end
  n_pieces  = p[6:0];
  n_scratch = scr_next[5:0];

  // ---- macro_t assembly (7.1.7 / 6.3) ----
  macro_r = 49'd0;
  macro_r[`UISA_MACRO_PC_OFF] = 15'd0;
  macro_r[`UISA_MACRO_INST_LEN] = len_bytes;
  macro_r[`UISA_MACRO_SERIAL_BEFORE] = 1'b0;
  macro_r[`UISA_MACRO_SERIAL_AFTER] = 1'b0;
  macro_r[`UISA_MACRO_PRIVILEGED] = 1'b0;
  macro_r[`UISA_MACRO_ASSIST] = 1'b0;
  macro_r[`UISA_MACRO_RESTARTABLE] = 1'b0;
  macro_r[`UISA_MACRO_COMMIT_KIND] = CK_GROUP;
  macro_r[`UISA_MACRO_CONTROL_FLOW_KIND] = CF_SEQ;
  macro_r[`UISA_MACRO_ISA_META_REF] = isa_meta_ref;
  if (illegal) begin
    if (fetch_exc_vld) begin
      macro_r[`UISA_MACRO_EXCEPTION_CLASS] = fetch_exc_class;
    end else begin
      macro_r[`UISA_MACRO_EXCEPTION_CLASS] = XC_ILLEGAL;
    end
    macro_r[`UISA_MACRO_EXCEPTION_VALID] = 1'b1;
  end else begin
    macro_r[`UISA_MACRO_EXCEPTION_CLASS] = XC_NONE;
    macro_r[`UISA_MACRO_EXCEPTION_VALID] = 1'b0;
    macro_r[`UISA_MACRO_SERIAL_BEFORE] = serial;
    macro_r[`UISA_MACRO_SERIAL_AFTER] = serial;
    macro_r[`UISA_MACRO_CONTROL_FLOW_KIND] =
      cf_set ? cf_val : (trap_seen ? CF_TRAP : CF_SEQ);
  end
  macro_t = macro_r;
  trap_present = trap_seen & (~illegal) & (~fetch_exc_vld);
end

endmodule
