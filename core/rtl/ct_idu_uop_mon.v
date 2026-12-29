// -----------------------------------------------------------------------------
// ct_idu_uop_mon
// Pass 1 Lane B structural assertion monitor for the shadow uop chain.
//
// Compares the registered shadow IR chain (ct_idu_uop_pack) against the
// legacy IR boundary signals exposed by ct_idu_top (ct_idu_ir_dp /
// ct_idu_ir_ctrl).  Structural proof only: valid/stall/flush alignment,
// operand fields (class/index/vld), op_class<->IR_INST_TYPE whitelist,
// grouping / macro_t invariants, inst_len and counters.
//
// `op_class` <-> `IR_INST_TYPE` whitelist table (one-hot INST_TYPE bits):
//   ALU(0)  : INT_ALU, INT_SHIFT, BITFIELD, CMP_TEST, SEL_CMOV, LEA_AGU,
//             INT_MUL, INT_DIV, FP            (pipe0 integer ALU; FP split
//                                              piece-0 cvt/mv uses ALU type)
//   BJU(1)  : BRANCH                                 (branch/jump unit)
//   MULT(2) : INT_MUL                                (multiply pipe)
//   DIV(3)  : INT_DIV                                (divide pipe)
//   LSU(4)  : LOAD, STORE_ADDR, STORE_DATA, BARRIER, ATOMIC, FP
//                                                     (LSU pipe; FP load/store
//                                                      share legacy LSU type)
//   LSU_P5(5): STORE_ADDR, LOAD, BARRIER, ATOMIC      (LSU_P5 / STADDR pieces)
//   PIPE67/6/7 (6/7/8): FP, VECTOR                    (FPU / vector pipes)
//   SPECIAL(9): SYSTEM, INT_ALU, BRANCH, BARRIER      (special unit; pseudo-
//                                                      auipc/auipc, CSR, traps)
//
// Individually counted non-strict exemptions / equivalences (all reported in
// the final summary; none are silent):
//   * exc_class_vector  : VECTOR op_class skips INST_TYPE whitelist (B15).
//   * exc_class_illegal : ILLEGAL op_class allowed for any INST_TYPE.
//   * exc_fp_src        : FP op_class src0/src1/src2 skipped (adapter FP is
//                         an UNSUPPORTED stub; FP semantics out of Pass 1).
//   * exc_vec_src       : VECTOR op_class src0/src1/src2 skipped (B15).
//   * map_idx32         : legacy 6-bit register field == 32 mapped to
//                         reg_class=TEMP_INT, idx=0 (G.2); counted per field.
//   * map_amo_sc_src1   : AMO_SC legacy IR_SRC1 carrier (rs2) compared to
//                         shadow src2; shadow src1 expected invalid (B9).
//   * map_amo_store_src1: AMO_STORE legacy IR_SRC1 carrier (temp32) compared
//                         to shadow src2; shadow src1 expected invalid (G.3).
//   * map_perf_src2_rd  : legacy IR has only SRC2_VLD (no src2 reg field);
//                         for src2_vld=1 (mveqz/mvnez/mul-acc) legacy old-dest
//                         operand is the legacy dst register (rd field).
//   * map_x0_explicit   : uop-spec §8 canonical explicit x0 source on
//                         COMPRESSED instructions: shadow emits srcN_vld=1
//                         INT/idx0 while legacy positional decode left that
//                         source invalid (c.li, c.nop, c.beqz/c.bnez src1).
//                         Counted per operand field; 32-bit forms are exact.
//                         Pass 2b c.li->LI/c.mv->MOV fn extensions leave this
//                         operand canonicalization unchanged.
//   * map_cmv           : compressed c.mv canonicalized to MOV with the
//                         add-rd,x0,rs2 operand view: legacy positional
//                         src0=rs2/src1 invalid maps to shadow src1=rs2 plus
//                         explicit src0=x0 (uop-spec §8).  The canonical MOV
//                         function_id distinguishes c.mv from real ADD, but
//                         legacy operand routing is still positional, so this
//                         operand equivalence is unchanged (not removable).
//   * div_vill          : G.8 vill/exception-path divergence: vector-path
//                         slot where shadow VECTOR-legal differs from legacy
//                         IR_ILLEGAL.  Counted/exported/printed, NOT an error.
//
// Standard invalid-operand rule: when both sides have vld=0, class/index are
// don't-care (e.g. CSR imm forms carry the zimm bits in legacy src0_reg with
// IR_SRC0_VLD=0, ct_idu_id_fence.v:398-399; adapter G.1 emits src0_vld=0).
//
// Payload/state semantics and integration: core/rtl/INTEGRATION-MAP.md.
// -----------------------------------------------------------------------------
`include "uisa_defs.v"

module ct_idu_uop_mon (
  input          forever_cpuclk,
  input          cpurst_b,
  input          ctrl_ir_stall,
  input          flush,              // rtu_idu_flush_fe || iu_yy_xx_cancel
  // shadow IR chain (from ct_idu_uop_pack)
  input  [3:0]   shadow_vld,
  input  [161:0] shadow_luop0,
  input  [161:0] shadow_luop1,
  input  [161:0] shadow_luop2,
  input  [161:0] shadow_luop3,
  input  [46:0]  shadow_macro0,
  input  [46:0]  shadow_macro1,
  input  [46:0]  shadow_macro2,
  input  [46:0]  shadow_macro3,
  // legacy IR stage view (from ct_idu_ir_ctrl / ct_idu_ir_dp via ct_idu_top)
  input  [3:0]   legacy_vld,
  input  [270:0] legacy_is0,
  input  [270:0] legacy_is1,
  input  [270:0] legacy_is2,
  input  [270:0] legacy_is3,
  input  [12:0]  legacy_ctrl_info0,
  input  [12:0]  legacy_ctrl_info1,
  input  [12:0]  legacy_ctrl_info2,
  input  [12:0]  legacy_ctrl_info3,
  input  [3:0]   legacy_dst_vld,
  input  [3:0]   legacy_dst_x0,
  // legacy IR word operand register fields (dp_rt_instN_*_reg[5:0])
  input  [5:0]   legacy_src0_reg0,
  input  [5:0]   legacy_src0_reg1,
  input  [5:0]   legacy_src0_reg2,
  input  [5:0]   legacy_src0_reg3,
  input  [5:0]   legacy_src1_reg0,
  input  [5:0]   legacy_src1_reg1,
  input  [5:0]   legacy_src1_reg2,
  input  [5:0]   legacy_src1_reg3,
  input  [5:0]   legacy_dst_reg0,
  input  [5:0]   legacy_dst_reg1,
  input  [5:0]   legacy_dst_reg2,
  input  [5:0]   legacy_dst_reg3,
  // live outputs (wired in ct_idu_top; also used by $display/final report)
  output [31:0]  error_count,
  output [31:0]  total_valid_count,
  output [31:0]  divergence_count
);

// IS-stage word layout (ct_idu_ir_dp.v:1200-1240 region)
localparam IS_OPCODE    = 31;
localparam IS_SRC0_VLD  = 32;
localparam IS_SRC1_VLD  = 33;
localparam IS_SRC2_VLD  = 34;
localparam IS_DST_VLD   = 35;
localparam IS_LSU_PC    = 199;
localparam IS_LENGTH    = 203;
localparam IS_SPLIT     = 204;
localparam IS_EXPT      = 217;

localparam [9:0] IT_LSU_P5 = 10'b0000110000;
localparam [9:0] IT_SPECIAL= 10'b1000000000;

wire [161:0] sluop  [0:3];
wire [46:0]  smacro [0:3];
wire [270:0] isdata [0:3];
wire [12:0]  cinfo  [0:3];
wire [5:0]   lsrc0r [0:3];
wire [5:0]   lsrc1r [0:3];
wire [5:0]   ldstr  [0:3];

assign sluop[0]  = shadow_luop0;
assign sluop[1]  = shadow_luop1;
assign sluop[2]  = shadow_luop2;
assign sluop[3]  = shadow_luop3;
assign smacro[0] = shadow_macro0;
assign smacro[1] = shadow_macro1;
assign smacro[2] = shadow_macro2;
assign smacro[3] = shadow_macro3;
assign isdata[0] = legacy_is0;
assign isdata[1] = legacy_is1;
assign isdata[2] = legacy_is2;
assign isdata[3] = legacy_is3;
assign cinfo[0]  = legacy_ctrl_info0;
assign cinfo[1]  = legacy_ctrl_info1;
assign cinfo[2]  = legacy_ctrl_info2;
assign cinfo[3]  = legacy_ctrl_info3;
assign lsrc0r[0] = legacy_src0_reg0;
assign lsrc0r[1] = legacy_src0_reg1;
assign lsrc0r[2] = legacy_src0_reg2;
assign lsrc0r[3] = legacy_src0_reg3;
assign lsrc1r[0] = legacy_src1_reg0;
assign lsrc1r[1] = legacy_src1_reg1;
assign lsrc1r[2] = legacy_src1_reg2;
assign lsrc1r[3] = legacy_src1_reg3;
assign ldstr[0]  = legacy_dst_reg0;
assign ldstr[1]  = legacy_dst_reg1;
assign ldstr[2]  = legacy_dst_reg2;
assign ldstr[3]  = legacy_dst_reg3;

// Reconstruct legacy IR_INST_TYPE one-hot from ctrl_info.
// ctrl_info bit order (ct_idu_ir_dp.v:1100-1120):
//   [0]=ALU [1]=MULT [2]=DIV [3]=BJU [4]=LSU [5]=SPLIT [6]=INTMASK
//   [7]=STADDR(inst_type bit5) [8]=SPECIAL [9]=PIPE67 [10]=PIPE6
//   [11]=PIPE7 [12]=VMB
function [9:0] is_inst_type;
  input [12:0] ci;
  begin
    is_inst_type = {ci[8], ci[11], ci[10], ci[9], ci[7],
                    ci[4], ci[2], ci[1], ci[3], ci[0]};
  end
endfunction

function is_amo_f5;
  input [4:0] f5;
  begin
    is_amo_f5 = (f5 == 5'b00000) || (f5 == 5'b00001) ||
                (f5 == 5'b00100) || (f5 == 5'b01000) ||
                (f5 == 5'b01100) || (f5 == 5'b10000) ||
                (f5 == 5'b10100) || (f5 == 5'b11000) ||
                (f5 == 5'b11100);
  end
endfunction

// AMO_SC / AMO_STORE split pieces: legacy IR_SRC1 is the store-data carrier.
function is_amo_store_sc_piece;
  input [9:0]  it;
  input [31:0] opc;
  begin
    is_amo_store_sc_piece = (it == IT_LSU_P5) && (opc[6:0] == 7'b0101111) &&
                            ((opc[14:12] == 3'b010) || (opc[14:12] == 3'b011)) &&
                            ((opc[31:27] == 5'b00011) || is_amo_f5(opc[31:27]));
  end
endfunction

function is_vec_opcode;
  input [31:0] opc;
  begin
    is_vec_opcode = (opc[6:0] == 7'b1010111) ||
                    (((opc[6:0] == 7'b0000111) || (opc[6:0] == 7'b0100111)) &&
                     ((opc[14:12] == 3'b000) || (opc[14:12] == 3'b101) ||
                      (opc[14:12] == 3'b110) || (opc[14:12] == 3'b111)));
  end
endfunction

function is_cmv_opcode;
  input len;
  input [31:0] opc;
  begin
    is_cmv_opcode = (!len) && (opc[1:0] == 2'b10) &&
                    (opc[15:12] == 4'b1000) && (opc[6:2] != 5'd0);
  end
endfunction

function [3:0] legacy_reg_class;
  input [5:0] raw;
  begin
    legacy_reg_class = (raw == 6'd32) ? `UISA_RC_TEMP_INT : `UISA_RC_INT;
  end
endfunction

function [5:0] legacy_reg_index;
  input [5:0] raw;
  begin
    legacy_reg_index = (raw == 6'd32) ? 6'd0 : raw;
  end
endfunction

function op_mismatch;
  input [3:0] sh_cls;
  input [5:0] sh_idx;
  input       sh_vld;
  input [3:0] ex_cls;
  input [5:0] ex_idx;
  input       ex_vld;
  begin
    if (sh_vld != ex_vld)
      op_mismatch = 1'b1;
    else if (ex_vld && ((sh_cls != ex_cls) || (sh_idx != ex_idx)))
      op_mismatch = 1'b1;
    else
      op_mismatch = 1'b0;
  end
endfunction

// Source compare with the counted explicit-x0 canonicalization of uop-spec §8.
function src_mismatch;
  input [3:0] sh_cls;
  input [5:0] sh_idx;
  input       sh_vld;
  input [3:0] ex_cls;
  input [5:0] ex_idx;
  input       ex_vld;
  input       allow_x0;
  begin
    if (sh_vld != ex_vld) begin
      if (allow_x0 && !ex_vld && sh_vld &&
          (sh_cls == `UISA_RC_INT) && (sh_idx == 6'd0))
        src_mismatch = 1'b0; // compressed explicit x0 source (uop-spec §8)
      else
        src_mismatch = 1'b1;
    end
    else if (ex_vld && ((sh_cls != ex_cls) || (sh_idx != ex_idx)))
      src_mismatch = 1'b1;
    else
      src_mismatch = 1'b0;
  end
endfunction

function class_ok;
  input [4:0] oc;
  input [9:0] it;
  reg ok;
  begin
    ok = 1'b0;
    if (it[0] &&
        ((oc == `UISA_OC_INT_ALU)   || (oc == `UISA_OC_INT_SHIFT) ||
         (oc == `UISA_OC_BITFIELD)  || (oc == `UISA_OC_CMP_TEST)  ||
         (oc == `UISA_OC_SEL_CMOV)  || (oc == `UISA_OC_LEA_AGU)   ||
         (oc == `UISA_OC_INT_MUL)   || (oc == `UISA_OC_INT_DIV)   ||
         (oc == `UISA_OC_FP)))
      ok = 1'b1;
    else if (it[1] && (oc == `UISA_OC_BRANCH))
      ok = 1'b1;
    else if (it[2] && (oc == `UISA_OC_INT_MUL))
      ok = 1'b1;
    else if (it[3] && (oc == `UISA_OC_INT_DIV))
      ok = 1'b1;
    else if (it[4] &&
             ((oc == `UISA_OC_LOAD)      || (oc == `UISA_OC_STORE_ADDR) ||
              (oc == `UISA_OC_STORE_DATA)|| (oc == `UISA_OC_BARRIER)    ||
              (oc == `UISA_OC_ATOMIC)    || (oc == `UISA_OC_FP)))
      ok = 1'b1;
    else if (it[5] &&
             ((oc == `UISA_OC_STORE_ADDR) || (oc == `UISA_OC_LOAD) ||
              (oc == `UISA_OC_BARRIER)    || (oc == `UISA_OC_ATOMIC)))
      ok = 1'b1;
    else if ((it[6] || it[7] || it[8]) &&
             ((oc == `UISA_OC_FP) || (oc == `UISA_OC_VECTOR)))
      ok = 1'b1;
    else if (it[9] &&
             ((oc == `UISA_OC_SYSTEM) || (oc == `UISA_OC_INT_ALU) ||
              (oc == `UISA_OC_BRANCH) || (oc == `UISA_OC_BARRIER)))
      ok = 1'b1;
    class_ok = ok;
  end
endfunction

// -----------------------------------------------------------------------------
// Combinational per-cycle checks and next macro-tracking state
// -----------------------------------------------------------------------------
reg [3:0] vld_bad;
reg [3:0] dst_bad;
reg [3:0] src0_bad;
reg [3:0] src1_bad;
reg [3:0] src2_bad;
reg [3:0] cls_bad;
reg [3:0] len_bad;
reg [3:0] bnd_bad;
reg [3:0] seq_bad;
reg [3:0] rep_bad;
reg [3:0] orp_bad;
reg [3:0] div_bad;

reg [31:0] inc_valid;
reg [31:0] inc_vld_viol;
reg [31:0] inc_dst_viol;
reg [31:0] inc_src0_viol;
reg [31:0] inc_src1_viol;
reg [31:0] inc_src2_viol;
reg [31:0] inc_cls_viol;
reg [31:0] inc_len_viol;
reg [31:0] inc_bnd_viol;
reg [31:0] inc_seq_viol;
reg [31:0] inc_rep_viol;
reg [31:0] inc_orp_viol;
reg [31:0] inc_exc_class_vec;
reg [31:0] inc_exc_class_ill;
reg [31:0] inc_exc_fp_src;
reg [31:0] inc_exc_vec_src;
reg [31:0] inc_map_idx32;
reg [31:0] inc_map_amo_sc;
reg [31:0] inc_map_amo_store;
reg [31:0] inc_map_perf_src2;
reg [31:0] inc_map_x0_explicit;
reg [31:0] inc_map_cmv;
reg [31:0] inc_div_vill;
reg [31:0] cls_inc [0:31];

reg        mon_in_macro;
reg [5:0]  mon_exp_seq;
reg [3:0]  mon_mref;
reg [46:0] mon_macrot;

reg        n_in_macro;
reg [5:0]  n_exp_seq;
reg [3:0]  n_mref;
reg [46:0] n_macrot;

reg        w_open;
reg [5:0]  w_seqexp;
reg [3:0]  w_mref;
reg [46:0] w_macrot;
reg        w_first;
reg        w_last;
reg [5:0]  w_seq;
reg [3:0]  w_mr;
reg [46:0] w_mac;
reg [4:0]  w_oc;

reg [9:0]  leg_it;
reg [31:0] leg_opc;
reg        leg_amo_piece;
reg        leg_vec_path;
reg        leg_illegal;
reg        leg_vec_legal;
reg        sh_vec_legal;
reg [5:0]  raw0;
reg [5:0]  raw1;
reg [5:0]  rawd;
reg [5:0]  raw_s2;
reg        e_s0_vld;
reg        e_s1_vld;
reg        e_s2_vld;
reg        e_d_vld;
reg [3:0]  e_s0_cls;
reg [3:0]  e_s1_cls;
reg [3:0]  e_s2_cls;
reg [3:0]  e_d_cls;
reg [5:0]  e_s0_idx;
reg [5:0]  e_s1_idx;
reg [5:0]  e_s2_idx;
reg [5:0]  e_d_idx;
reg        leg_len;
reg        is_cmv;

integer i;
integer k;

always @* begin
  vld_bad = 4'b0;
  dst_bad = 4'b0;
  src0_bad = 4'b0;
  src1_bad = 4'b0;
  src2_bad = 4'b0;
  cls_bad = 4'b0;
  len_bad = 4'b0;
  bnd_bad = 4'b0;
  seq_bad = 4'b0;
  rep_bad = 4'b0;
  orp_bad = 4'b0;
  div_bad = 4'b0;

  inc_valid         = 32'd0;
  inc_vld_viol      = 32'd0;
  inc_dst_viol      = 32'd0;
  inc_src0_viol     = 32'd0;
  inc_src1_viol     = 32'd0;
  inc_src2_viol     = 32'd0;
  inc_cls_viol      = 32'd0;
  inc_len_viol      = 32'd0;
  inc_bnd_viol      = 32'd0;
  inc_seq_viol      = 32'd0;
  inc_rep_viol      = 32'd0;
  inc_orp_viol      = 32'd0;
  inc_exc_class_vec = 32'd0;
  inc_exc_class_ill = 32'd0;
  inc_exc_fp_src    = 32'd0;
  inc_exc_vec_src   = 32'd0;
  inc_map_idx32     = 32'd0;
  inc_map_amo_sc    = 32'd0;
  inc_map_amo_store = 32'd0;
  inc_map_perf_src2 = 32'd0;
  inc_map_x0_explicit = 32'd0;
  inc_map_cmv       = 32'd0;
  inc_div_vill      = 32'd0;
  for (k = 0; k < 32; k = k + 1) cls_inc[k] = 32'd0;

  w_open   = mon_in_macro;
  w_seqexp = mon_exp_seq;
  w_mref   = mon_mref;
  w_macrot = mon_macrot;

  w_first = 1'b0;
  w_last  = 1'b0;
  w_seq   = 6'd0;
  w_mr    = 4'd0;
  w_mac   = 47'd0;
  w_oc    = 5'd0;
  n_in_macro = mon_in_macro;
  n_exp_seq  = mon_exp_seq;
  n_mref     = mon_mref;
  n_macrot   = mon_macrot;

  leg_it = 10'd0;
  leg_opc = 32'd0;
  leg_amo_piece = 1'b0;
  leg_vec_path = 1'b0;
  leg_illegal = 1'b0;
  leg_vec_legal = 1'b0;
  sh_vec_legal = 1'b0;
  raw0 = 6'd0;
  raw1 = 6'd0;
  rawd = 6'd0;
  raw_s2 = 6'd0;
  e_s0_vld = 1'b0;
  e_s1_vld = 1'b0;
  e_s2_vld = 1'b0;
  e_d_vld = 1'b0;
  e_s0_cls = 4'd0;
  e_s1_cls = 4'd0;
  e_s2_cls = 4'd0;
  e_d_cls = 4'd0;
  e_s0_idx = 6'd0;
  e_s1_idx = 6'd0;
  e_s2_idx = 6'd0;
  e_d_idx = 6'd0;
  leg_len = 1'b0;
  is_cmv = 1'b0;

  // valid equality is checked every cycle (including stall)
  for (i = 0; i < 4; i = i + 1) begin
    if (shadow_vld[i] != legacy_vld[i]) begin
      vld_bad[i]   = 1'b1;
      inc_vld_viol = inc_vld_viol + 32'd1;
    end
  end

  for (i = 0; i < 4; i = i + 1) begin
    if (!ctrl_ir_stall && shadow_vld[i]) begin
      inc_valid = inc_valid + 32'd1;
      w_oc      = sluop[i][`UISA_LUOP_OP_CLASS];
      cls_inc[w_oc] = cls_inc[w_oc] + 32'd1;

      leg_it   = is_inst_type(cinfo[i]);
      leg_opc  = isdata[i][IS_OPCODE:IS_OPCODE-31];
      leg_len  = isdata[i][IS_LENGTH];
      is_cmv   = is_cmv_opcode(leg_len, leg_opc);
      // legacy IR_ILLEGAL reconstruction from IS_EXPT (id_dp illegal path
      // sets expt_vld and exception vector 2; ct_idu_id_dp.v:1196-1198)
      leg_illegal = isdata[i][IS_EXPT-6] &&
                    (isdata[i][IS_EXPT-1:IS_EXPT-5] == 5'd2);
      leg_vec_path = (w_oc == `UISA_OC_VECTOR) || is_vec_opcode(leg_opc);
      sh_vec_legal = (w_oc == `UISA_OC_VECTOR);
      leg_vec_legal = !leg_illegal;

      // G.8 vill / exception-path divergence: counted, not a hard error
      if (leg_vec_path && (sh_vec_legal != leg_vec_legal)) begin
        div_bad[i]     = 1'b1;
        inc_div_vill   = inc_div_vill + 32'd1;
      end

      // op_class <-> IR_INST_TYPE whitelist with explicit counted exemptions
      if (w_oc == `UISA_OC_VECTOR) begin
        inc_exc_class_vec = inc_exc_class_vec + 32'd1;
      end
      else if (w_oc == `UISA_OC_ILLEGAL) begin
        inc_exc_class_ill = inc_exc_class_ill + 32'd1;
      end
      else if (!class_ok(w_oc, leg_it)) begin
        cls_bad[i]    = 1'b1;
        inc_cls_viol  = inc_cls_viol + 32'd1;
      end

      // ---------------- operand field comparison ----------------
      raw0 = lsrc0r[i];
      raw1 = lsrc1r[i];
      rawd = ldstr[i];
      leg_amo_piece = is_amo_store_sc_piece(leg_it, leg_opc);

      // dst: canonical vld = IR_DST_VLD && !IR_DST_X0, index/class mapped
      e_d_vld = legacy_dst_vld[i] && !legacy_dst_x0[i];
      e_d_cls = legacy_reg_class(rawd);
      e_d_idx = legacy_reg_index(rawd);
      if (e_d_vld && (rawd == 6'd32))
        inc_map_idx32 = inc_map_idx32 + 32'd1;
      if (op_mismatch(sluop[i][`UISA_LUOP_DST_CLASS],
                      sluop[i][`UISA_LUOP_DST_IDX],
                      sluop[i][`UISA_LUOP_DST_VLD],
                      e_d_cls, e_d_idx, e_d_vld)) begin
        dst_bad[i]   = 1'b1;
        inc_dst_viol = inc_dst_viol + 32'd1;
      end

      // legacy src0 / src1 normal expectations
      e_s0_vld = isdata[i][IS_SRC0_VLD];
      e_s0_cls = legacy_reg_class(raw0);
      e_s0_idx = legacy_reg_index(raw0);
      e_s1_vld = isdata[i][IS_SRC1_VLD];
      e_s1_cls = legacy_reg_class(raw1);
      e_s1_idx = legacy_reg_index(raw1);

      // src2 expectation:
      //  * AMO_SC/AMO_STORE: legacy src1 carrier -> shadow src2; shadow src1
      //    must be invalid.
      //  * legacy SRC2_VLD=1 (perf mveqz/mvnez/mul-acc): src2 old-dest = rd
      //    (legacy dst reg field).
      //  * otherwise shadow src2_must be invalid.
      raw_s2 = raw1;
      if (is_cmv) begin
        // c.mv canonical: shadow src0 = explicit x0, shadow src1 = legacy src0(rs2)
        e_s0_vld = 1'b1;
        e_s0_cls = `UISA_RC_INT;
        e_s0_idx = 6'd0;
        e_s1_vld = isdata[i][IS_SRC0_VLD];
        e_s1_cls = legacy_reg_class(raw0);
        e_s1_idx = legacy_reg_index(raw0);
        raw_s2   = 6'd0;
        e_s2_vld = 1'b0;
        e_s2_cls = `UISA_RC_INT;
        e_s2_idx = 6'd0;
      end
      else if (leg_amo_piece) begin
        e_s1_vld = 1'b0;
        e_s1_cls = 4'd0;
        e_s1_idx = 6'd0;
        e_s2_vld = isdata[i][IS_SRC1_VLD];
        e_s2_cls = legacy_reg_class(raw1);
        e_s2_idx = legacy_reg_index(raw1);
      end
      else if (isdata[i][IS_SRC2_VLD]) begin
        raw_s2   = rawd;
        e_s2_vld = 1'b1;
        e_s2_cls = legacy_reg_class(rawd);
        e_s2_idx = legacy_reg_index(rawd);
      end
      else begin
        raw_s2   = 6'd0;
        e_s2_vld = 1'b0;
        e_s2_cls = `UISA_RC_INT;
        e_s2_idx = 6'd0;
      end

      if (w_oc == `UISA_OC_FP) begin
        // adapter FP path is UNSUPPORTED stub (no src decode); counted skip
        inc_exc_fp_src = inc_exc_fp_src + 32'd1;
      end
      else if (w_oc == `UISA_OC_VECTOR) begin
        // B15 vector contract-deviation; counted skip
        inc_exc_vec_src = inc_exc_vec_src + 32'd1;
      end
      else begin
        if (src_mismatch(sluop[i][`UISA_LUOP_SRC0_CLASS],
                         sluop[i][`UISA_LUOP_SRC0_IDX],
                         sluop[i][`UISA_LUOP_SRC0_VLD],
                         e_s0_cls, e_s0_idx, e_s0_vld, !leg_len)) begin
          src0_bad[i]    = 1'b1;
          inc_src0_viol  = inc_src0_viol + 32'd1;
        end
        else if (!leg_len && !e_s0_vld && sluop[i][`UISA_LUOP_SRC0_VLD] &&
                 (sluop[i][`UISA_LUOP_SRC0_CLASS] == `UISA_RC_INT) &&
                 (sluop[i][`UISA_LUOP_SRC0_IDX] == 6'd0)) begin
          inc_map_x0_explicit = inc_map_x0_explicit + 32'd1;
        end
        if (src_mismatch(sluop[i][`UISA_LUOP_SRC1_CLASS],
                         sluop[i][`UISA_LUOP_SRC1_IDX],
                         sluop[i][`UISA_LUOP_SRC1_VLD],
                         e_s1_cls, e_s1_idx, e_s1_vld, !leg_len)) begin
          src1_bad[i]    = 1'b1;
          inc_src1_viol  = inc_src1_viol + 32'd1;
        end
        else if (!leg_len && !e_s1_vld && sluop[i][`UISA_LUOP_SRC1_VLD] &&
                 (sluop[i][`UISA_LUOP_SRC1_CLASS] == `UISA_RC_INT) &&
                 (sluop[i][`UISA_LUOP_SRC1_IDX] == 6'd0)) begin
          inc_map_x0_explicit = inc_map_x0_explicit + 32'd1;
        end
        if (src_mismatch(sluop[i][`UISA_LUOP_SRC2_CLASS],
                         sluop[i][`UISA_LUOP_SRC2_IDX],
                         sluop[i][`UISA_LUOP_SRC2_VLD],
                         e_s2_cls, e_s2_idx, e_s2_vld, !leg_len)) begin
          src2_bad[i]    = 1'b1;
          inc_src2_viol  = inc_src2_viol + 32'd1;
        end
        else if (!leg_len && !e_s2_vld && sluop[i][`UISA_LUOP_SRC2_VLD] &&
                 (sluop[i][`UISA_LUOP_SRC2_CLASS] == `UISA_RC_INT) &&
                 (sluop[i][`UISA_LUOP_SRC2_IDX] == 6'd0)) begin
          inc_map_x0_explicit = inc_map_x0_explicit + 32'd1;
        end
        if (is_cmv)
          inc_map_cmv = inc_map_cmv + 32'd1;
        if (e_s0_vld && (raw0 == 6'd32))
          inc_map_idx32 = inc_map_idx32 + 32'd1;
        if (e_s1_vld && (raw1 == 6'd32))
          inc_map_idx32 = inc_map_idx32 + 32'd1;
        if (e_s2_vld && (raw_s2 == 6'd32))
          inc_map_idx32 = inc_map_idx32 + 32'd1;
        if (leg_amo_piece && isdata[i][IS_SRC1_VLD]) begin
          if (leg_opc[31:27] == 5'b00011)
            inc_map_amo_sc = inc_map_amo_sc + 32'd1;
          else
            inc_map_amo_store = inc_map_amo_store + 32'd1;
        end
        if (!leg_amo_piece && isdata[i][IS_SRC2_VLD])
          inc_map_perf_src2 = inc_map_perf_src2 + 32'd1;
      end

      w_first = sluop[i][`UISA_LUOP_FIRST];
      w_last  = sluop[i][`UISA_LUOP_LAST];
      w_seq   = sluop[i][`UISA_LUOP_GROUP_SEQ];
      w_mr    = sluop[i][`UISA_LUOP_MACRO_REF];
      w_mac   = smacro[i];

      // inst_len on first piece of each macro
      if (w_first) begin
        if (smacro[i][`UISA_MACRO_INST_LEN] != (isdata[i][IS_LENGTH] ? 5'd4 : 5'd2)) begin
          len_bad[i]   = 1'b1;
          inc_len_viol = inc_len_viol + 32'd1;
        end
      end

      // grouping FSM invariants
      if (!w_open) begin
        if (w_first) begin
          if (w_seq != 6'd0) begin
            seq_bad[i]   = 1'b1;
            inc_seq_viol = inc_seq_viol + 32'd1;
          end
          w_open   = 1'b1;
          w_seqexp = 6'd1;
          w_mref   = w_mr;
          w_macrot = w_mac;
        end
        else begin
          // continuation without an open macro: orphan (incl. after flush)
          orp_bad[i]   = 1'b1;
          inc_orp_viol = inc_orp_viol + 32'd1;
          w_open   = 1'b1;
          w_seqexp = w_seq + 6'd1;
          w_mref   = w_mr;
          w_macrot = w_mac;
        end
      end
      else begin
        if (w_first) begin
          // second first before last
          bnd_bad[i]   = 1'b1;
          inc_bnd_viol = inc_bnd_viol + 32'd1;
          if (w_seq != 6'd0) begin
            seq_bad[i]   = 1'b1;
            inc_seq_viol = inc_seq_viol + 32'd1;
          end
          w_open   = 1'b1;
          w_seqexp = 6'd1;
          w_mref   = w_mr;
          w_macrot = w_mac;
        end
        else begin
          if (w_seq != w_seqexp) begin
            seq_bad[i]   = 1'b1;
            inc_seq_viol = inc_seq_viol + 32'd1;
          end
          if ((w_mr != w_mref) || (w_mac != w_macrot)) begin
            rep_bad[i]   = 1'b1;
            inc_rep_viol = inc_rep_viol + 32'd1;
          end
          w_seqexp = w_seqexp + 6'd1;
        end
      end

      if (w_last) begin
        w_open = 1'b0;
      end
    end
  end

  // flush/kill abandons any open macro; next non-flush continuation is orphan
  if (flush) begin
    w_open   = 1'b0;
    w_seqexp = 6'd0;
    w_mref   = 4'd0;
    w_macrot = 47'd0;
  end

  n_in_macro = w_open;
  n_exp_seq  = w_seqexp;
  n_mref     = w_mref;
  n_macrot   = w_macrot;
end

// -----------------------------------------------------------------------------
// Sequential counters, report state, display
// -----------------------------------------------------------------------------
reg [31:0] cycle_cnt;
reg [31:0] tot_valid;
reg [31:0] class_count [0:31];
reg [31:0] cnt_vld;
reg [31:0] cnt_dst;
reg [31:0] cnt_src0;
reg [31:0] cnt_src1;
reg [31:0] cnt_src2;
reg [31:0] cnt_cls;
reg [31:0] cnt_len;
reg [31:0] cnt_bnd;
reg [31:0] cnt_seq;
reg [31:0] cnt_rep;
reg [31:0] cnt_orp;
reg [31:0] cnt_exc_class_vec;
reg [31:0] cnt_exc_class_ill;
reg [31:0] cnt_exc_fp_src;
reg [31:0] cnt_exc_vec_src;
reg [31:0] cnt_map_idx32;
reg [31:0] cnt_map_amo_sc;
reg [31:0] cnt_map_amo_store;
reg [31:0] cnt_map_perf_src2;
reg [31:0] cnt_map_x0_explicit;
reg [31:0] cnt_map_cmv;
reg [31:0] cnt_div_vill;
reg        reset_seen;

initial reset_seen = 1'b0;

assign error_count = cnt_vld + cnt_dst + cnt_src0 + cnt_src1 + cnt_src2 +
                     cnt_cls + cnt_len + cnt_bnd + cnt_seq + cnt_rep + cnt_orp;
assign total_valid_count = tot_valid;
assign divergence_count = cnt_div_vill;

integer c;
integer q;

always @(posedge forever_cpuclk or negedge cpurst_b) begin
  if (!cpurst_b) begin
    reset_seen   <= 1'b1;
    cycle_cnt    <= 32'd0;
    tot_valid    <= 32'd0;
    cnt_vld      <= 32'd0;
    cnt_dst      <= 32'd0;
    cnt_src0     <= 32'd0;
    cnt_src1     <= 32'd0;
    cnt_src2     <= 32'd0;
    cnt_cls      <= 32'd0;
    cnt_len      <= 32'd0;
    cnt_bnd      <= 32'd0;
    cnt_seq      <= 32'd0;
    cnt_rep      <= 32'd0;
    cnt_orp      <= 32'd0;
    cnt_exc_class_vec <= 32'd0;
    cnt_exc_class_ill <= 32'd0;
    cnt_exc_fp_src    <= 32'd0;
    cnt_exc_vec_src   <= 32'd0;
    cnt_map_idx32     <= 32'd0;
    cnt_map_amo_sc    <= 32'd0;
    cnt_map_amo_store <= 32'd0;
    cnt_map_perf_src2 <= 32'd0;
    cnt_map_x0_explicit <= 32'd0;
    cnt_map_cmv       <= 32'd0;
    cnt_div_vill      <= 32'd0;
    for (c = 0; c < 32; c = c + 1) class_count[c] <= 32'd0;
    mon_in_macro <= 1'b0;
    mon_exp_seq  <= 6'd0;
    mon_mref     <= 4'd0;
    mon_macrot   <= 47'd0;
  end
  else if (reset_seen) begin
    cycle_cnt <= cycle_cnt + 32'd1;
    tot_valid <= tot_valid + inc_valid;
    for (c = 0; c < 32; c = c + 1) class_count[c] <= class_count[c] + cls_inc[c];

    cnt_vld   <= cnt_vld + inc_vld_viol;
    cnt_dst   <= cnt_dst + inc_dst_viol;
    cnt_src0  <= cnt_src0 + inc_src0_viol;
    cnt_src1  <= cnt_src1 + inc_src1_viol;
    cnt_src2  <= cnt_src2 + inc_src2_viol;
    cnt_cls   <= cnt_cls + inc_cls_viol;
    cnt_len   <= cnt_len + inc_len_viol;
    cnt_bnd   <= cnt_bnd + inc_bnd_viol;
    cnt_seq   <= cnt_seq + inc_seq_viol;
    cnt_rep   <= cnt_rep + inc_rep_viol;
    cnt_orp   <= cnt_orp + inc_orp_viol;
    cnt_exc_class_vec <= cnt_exc_class_vec + inc_exc_class_vec;
    cnt_exc_class_ill <= cnt_exc_class_ill + inc_exc_class_ill;
    cnt_exc_fp_src    <= cnt_exc_fp_src + inc_exc_fp_src;
    cnt_exc_vec_src   <= cnt_exc_vec_src + inc_exc_vec_src;
    cnt_map_idx32     <= cnt_map_idx32 + inc_map_idx32;
    cnt_map_amo_sc    <= cnt_map_amo_sc + inc_map_amo_sc;
    cnt_map_amo_store <= cnt_map_amo_store + inc_map_amo_store;
    cnt_map_perf_src2 <= cnt_map_perf_src2 + inc_map_perf_src2;
    cnt_map_x0_explicit <= cnt_map_x0_explicit + inc_map_x0_explicit;
    cnt_map_cmv       <= cnt_map_cmv + inc_map_cmv;
    cnt_div_vill      <= cnt_div_vill + inc_div_vill;

    if ((tot_valid == 32'd0) && (inc_valid != 32'd0)) begin
      $display("UISA_MON first valid observed cycle=%0d slot_count=%0d",
               cycle_cnt, inc_valid);
    end

    for (q = 0; q < 4; q = q + 1) begin
      if (vld_bad[q])
        $display("UISA_MON VIOLATION kind=valid_mismatch cycle=%0d slot=%0d shadow=%b legacy=%b",
                 cycle_cnt, q, shadow_vld[q], legacy_vld[q]);
      if (dst_bad[q])
        $display("UISA_MON VIOLATION kind=operand_dst cycle=%0d slot=%0d pc=%h sh(cl=%0d idx=%0d vld=%b) leg(vld=%b x0=%b raw=%0d)",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_DST_CLASS], sluop[q][`UISA_LUOP_DST_IDX],
                 sluop[q][`UISA_LUOP_DST_VLD],
                 legacy_dst_vld[q], legacy_dst_x0[q], ldstr[q]);
      if (src0_bad[q])
        $display("UISA_MON VIOLATION kind=operand_src0 cycle=%0d slot=%0d pc=%h sh(cl=%0d idx=%0d vld=%b) leg(vld=%b raw=%0d opcode=%h)",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_SRC0_CLASS], sluop[q][`UISA_LUOP_SRC0_IDX],
                 sluop[q][`UISA_LUOP_SRC0_VLD],
                 isdata[q][IS_SRC0_VLD], lsrc0r[q],
                 isdata[q][IS_OPCODE:IS_OPCODE-31]);
      if (src1_bad[q])
        $display("UISA_MON VIOLATION kind=operand_src1 cycle=%0d slot=%0d pc=%h sh(cl=%0d idx=%0d vld=%b) leg(vld=%b raw=%0d opcode=%h)",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_SRC1_CLASS], sluop[q][`UISA_LUOP_SRC1_IDX],
                 sluop[q][`UISA_LUOP_SRC1_VLD],
                 isdata[q][IS_SRC1_VLD], lsrc1r[q],
                 isdata[q][IS_OPCODE:IS_OPCODE-31]);
      if (src2_bad[q])
        $display("UISA_MON VIOLATION kind=operand_src2 cycle=%0d slot=%0d pc=%h sh(cl=%0d idx=%0d vld=%b) leg(src1_vld=%b src1_raw=%0d src2_vld=%b dst_raw=%0d opcode=%h)",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_SRC2_CLASS], sluop[q][`UISA_LUOP_SRC2_IDX],
                 sluop[q][`UISA_LUOP_SRC2_VLD],
                 isdata[q][IS_SRC1_VLD], lsrc1r[q],
                 isdata[q][IS_SRC2_VLD], ldstr[q],
                 isdata[q][IS_OPCODE:IS_OPCODE-31]);
      if (cls_bad[q])
        $display("UISA_MON VIOLATION kind=class_map cycle=%0d slot=%0d pc=%h op_class=%0d inst_type=%b opcode=%h",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_OP_CLASS], is_inst_type(cinfo[q]),
                 isdata[q][IS_OPCODE:IS_OPCODE-31]);
      if (len_bad[q])
        $display("UISA_MON VIOLATION kind=inst_len cycle=%0d slot=%0d pc=%h macro_len=%0d ir_len=%b",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 smacro[q][`UISA_MACRO_INST_LEN], isdata[q][IS_LENGTH]);
      if (bnd_bad[q])
        $display("UISA_MON VIOLATION kind=group_boundary cycle=%0d slot=%0d pc=%h first=%b last=%b seq=%0d",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_FIRST], sluop[q][`UISA_LUOP_LAST],
                 sluop[q][`UISA_LUOP_GROUP_SEQ]);
      if (seq_bad[q])
        $display("UISA_MON VIOLATION kind=group_seq cycle=%0d slot=%0d pc=%h seq=%0d first=%b",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_GROUP_SEQ], sluop[q][`UISA_LUOP_FIRST]);
      if (rep_bad[q])
        $display("UISA_MON VIOLATION kind=macro_replication cycle=%0d slot=%0d pc=%h mref=%0d macro=%h",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_MACRO_REF], smacro[q]);
      if (orp_bad[q])
        $display("UISA_MON VIOLATION kind=orphan_continuation cycle=%0d slot=%0d pc=%h first=%b last=%b seq=%0d",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_FIRST], sluop[q][`UISA_LUOP_LAST],
                 sluop[q][`UISA_LUOP_GROUP_SEQ]);
      if (div_bad[q])
        $display("UISA_MON DIVERGENCE kind=vill_exception cycle=%0d slot=%0d pc=%h opcode=%h shadow_oc=%0d legacy_illegal=%b",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 isdata[q][IS_OPCODE:IS_OPCODE-31],
                 sluop[q][`UISA_LUOP_OP_CLASS],
                 (isdata[q][IS_EXPT-6] &&
                  (isdata[q][IS_EXPT-1:IS_EXPT-5] == 5'd2)));
    end

    mon_in_macro <= n_in_macro;
    mon_exp_seq  <= n_exp_seq;
    mon_mref     <= n_mref;
    mon_macrot   <= n_macrot;
  end
end

// End-of-simulation summary (also keeps counters/outputs live under DCE).
final begin
  // guard against a second final invocation with cleared state
  if (tot_valid != 32'd0) begin
    $display("UISA_MON FINAL total_valid=%0d error_count=%0d divergence=%0d",
             tot_valid, error_count, divergence_count);
    $display("UISA_MON FINAL violations vld=%0d dst=%0d src0=%0d src1=%0d src2=%0d class=%0d len=%0d boundary=%0d seq=%0d macro_rep=%0d orphan=%0d",
             cnt_vld, cnt_dst, cnt_src0, cnt_src1, cnt_src2,
             cnt_cls, cnt_len, cnt_bnd, cnt_seq, cnt_rep, cnt_orp);
    $display("UISA_MON FINAL exemptions exc_class_vec=%0d exc_class_ill=%0d exc_fp_src=%0d exc_vec_src=%0d map_idx32=%0d map_amo_sc_src1=%0d map_amo_store_src1=%0d map_perf_src2=%0d map_x0_explicit=%0d map_cmv=%0d",
             cnt_exc_class_vec, cnt_exc_class_ill,
             cnt_exc_fp_src, cnt_exc_vec_src,
             cnt_map_idx32, cnt_map_amo_sc, cnt_map_amo_store,
             cnt_map_perf_src2, cnt_map_x0_explicit, cnt_map_cmv);
    for (q = 0; q < 32; q = q + 1) begin
      if (class_count[q] != 32'd0) begin
        $display("UISA_MON FINAL class[%0d]=%0d", q, class_count[q]);
      end
    end
  end
end

// consume all legacy IS bits/ctrl info/operand regs to keep lint clean
wire _unused_ok = &{1'b0, legacy_is0, legacy_is1, legacy_is2, legacy_is3,
                    legacy_ctrl_info0, legacy_ctrl_info1,
                    legacy_ctrl_info2, legacy_ctrl_info3,
                    legacy_dst_vld, legacy_dst_x0, legacy_vld, shadow_vld,
                    legacy_src0_reg0, legacy_src0_reg1, legacy_src0_reg2, legacy_src0_reg3,
                    legacy_src1_reg0, legacy_src1_reg1, legacy_src1_reg2, legacy_src1_reg3,
                    legacy_dst_reg0, legacy_dst_reg1, legacy_dst_reg2, legacy_dst_reg3};

endmodule
