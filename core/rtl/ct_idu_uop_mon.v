// -----------------------------------------------------------------------------
// ct_idu_uop_mon
// Pass 1 Lane B structural assertion monitor for the shadow uop chain.
//
// Compares the registered shadow IR chain (ct_idu_uop_pack) against the
// legacy IR boundary signals exposed by ct_idu_top (ct_idu_ir_dp /
// ct_idu_ir_ctrl).  Structural proof only: valid/stall/flush alignment,
// canonical dst.vld, op_class<->IR_INST_TYPE whitelist, grouping / macro_t
// invariants, inst_len and counters.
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
// Global exemptions:
//   * ILLEGAL op_class is legal for any INST_TYPE (illegal/statically marked
//     encodings; uop-spec §4: exception class only in macro_t).
//   * VECTOR is exempt from the INST_TYPE mapping per adjudication B15
//     (contract deviation: vendor snapshot has x_vec_inst=0).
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
  // live outputs (wired in ct_idu_top; also used by $display/final report)
  output [31:0]  error_count,
  output [31:0]  total_valid_count
);

// IS-stage word layout (ct_idu_ir_dp.v:1110-1240 region)
localparam IS_OPCODE  = 31;
localparam IS_LSU_PC  = 199;
localparam IS_LENGTH  = 203;
localparam IS_SPLIT   = 204;

wire [161:0] sluop  [0:3];
wire [46:0]  smacro [0:3];
wire [270:0] isdata [0:3];
wire [12:0]  cinfo  [0:3];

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

function class_ok;
  input [4:0] oc;
  input [9:0] it;
  reg ok;
  begin
    ok = 1'b0;
    if ((oc == `UISA_OC_ILLEGAL) || (oc == `UISA_OC_VECTOR)) begin
      ok = 1'b1;
    end
    else if (it[0] &&
             ((oc == `UISA_OC_INT_ALU)   || (oc == `UISA_OC_INT_SHIFT) ||
              (oc == `UISA_OC_BITFIELD)  || (oc == `UISA_OC_CMP_TEST)  ||
              (oc == `UISA_OC_SEL_CMOV)  || (oc == `UISA_OC_LEA_AGU)   ||
              (oc == `UISA_OC_INT_MUL)   || (oc == `UISA_OC_INT_DIV)   ||
              (oc == `UISA_OC_FP))) begin
      ok = 1'b1;
    end
    else if (it[1] && (oc == `UISA_OC_BRANCH)) begin
      ok = 1'b1;
    end
    else if (it[2] && (oc == `UISA_OC_INT_MUL)) begin
      ok = 1'b1;
    end
    else if (it[3] && (oc == `UISA_OC_INT_DIV)) begin
      ok = 1'b1;
    end
    else if (it[4] &&
             ((oc == `UISA_OC_LOAD)      || (oc == `UISA_OC_STORE_ADDR) ||
              (oc == `UISA_OC_STORE_DATA)|| (oc == `UISA_OC_BARRIER)    ||
              (oc == `UISA_OC_ATOMIC)    || (oc == `UISA_OC_FP))) begin
      ok = 1'b1;
    end
    else if (it[5] &&
             ((oc == `UISA_OC_STORE_ADDR) || (oc == `UISA_OC_LOAD) ||
              (oc == `UISA_OC_BARRIER)    || (oc == `UISA_OC_ATOMIC))) begin
      ok = 1'b1;
    end
    else if ((it[6] || it[7] || it[8]) &&
             ((oc == `UISA_OC_FP) || (oc == `UISA_OC_VECTOR))) begin
      ok = 1'b1;
    end
    else if (it[9] &&
             ((oc == `UISA_OC_SYSTEM) || (oc == `UISA_OC_INT_ALU) ||
              (oc == `UISA_OC_BRANCH) || (oc == `UISA_OC_BARRIER))) begin
      ok = 1'b1;
    end
    class_ok = ok;
  end
endfunction

// -----------------------------------------------------------------------------
// Combinational per-cycle checks and next macro-tracking state
// -----------------------------------------------------------------------------
reg [3:0] vld_bad;
reg [3:0] dst_bad;
reg [3:0] cls_bad;
reg [3:0] len_bad;
reg [3:0] bnd_bad;
reg [3:0] seq_bad;
reg [3:0] rep_bad;
reg [3:0] orp_bad;

reg [31:0] inc_valid;
reg [31:0] inc_vld_viol;
reg [31:0] inc_dst_viol;
reg [31:0] inc_cls_viol;
reg [31:0] inc_len_viol;
reg [31:0] inc_bnd_viol;
reg [31:0] inc_seq_viol;
reg [31:0] inc_rep_viol;
reg [31:0] inc_orp_viol;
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

integer i;
integer k;

always @* begin
  vld_bad = 4'b0;
  dst_bad = 4'b0;
  cls_bad = 4'b0;
  len_bad = 4'b0;
  bnd_bad = 4'b0;
  seq_bad = 4'b0;
  rep_bad = 4'b0;
  orp_bad = 4'b0;

  inc_valid     = 32'd0;
  inc_vld_viol  = 32'd0;
  inc_dst_viol  = 32'd0;
  inc_cls_viol  = 32'd0;
  inc_len_viol  = 32'd0;
  inc_bnd_viol  = 32'd0;
  inc_seq_viol  = 32'd0;
  inc_rep_viol  = 32'd0;
  inc_orp_viol  = 32'd0;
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

      // dst_vld canonical rule: IR_DST_VLD && !IR_DST_X0
      if (sluop[i][`UISA_LUOP_DST_VLD] != (legacy_dst_vld[i] && !legacy_dst_x0[i])) begin
        dst_bad[i]    = 1'b1;
        inc_dst_viol  = inc_dst_viol + 32'd1;
      end

      // op_class <-> IR_INST_TYPE whitelist
      if (!class_ok(w_oc, is_inst_type(cinfo[i]))) begin
        cls_bad[i]    = 1'b1;
        inc_cls_viol  = inc_cls_viol + 32'd1;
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
reg [31:0] cnt_cls;
reg [31:0] cnt_len;
reg [31:0] cnt_bnd;
reg [31:0] cnt_seq;
reg [31:0] cnt_rep;
reg [31:0] cnt_orp;

assign error_count = cnt_vld + cnt_dst + cnt_cls + cnt_len +
                     cnt_bnd + cnt_seq + cnt_rep + cnt_orp;
assign total_valid_count = tot_valid;

integer c;
integer q;

always @(posedge forever_cpuclk or negedge cpurst_b) begin
  if (!cpurst_b) begin
    cycle_cnt    <= 32'd0;
    tot_valid    <= 32'd0;
    cnt_vld      <= 32'd0;
    cnt_dst      <= 32'd0;
    cnt_cls      <= 32'd0;
    cnt_len      <= 32'd0;
    cnt_bnd      <= 32'd0;
    cnt_seq      <= 32'd0;
    cnt_rep      <= 32'd0;
    cnt_orp      <= 32'd0;
    for (c = 0; c < 32; c = c + 1) class_count[c] <= 32'd0;
    mon_in_macro <= 1'b0;
    mon_exp_seq  <= 6'd0;
    mon_mref     <= 4'd0;
    mon_macrot   <= 47'd0;
  end
  else begin
    cycle_cnt <= cycle_cnt + 32'd1;
    tot_valid <= tot_valid + inc_valid;
    for (c = 0; c < 32; c = c + 1) class_count[c] <= class_count[c] + cls_inc[c];

    cnt_vld <= cnt_vld + inc_vld_viol;
    cnt_dst <= cnt_dst + inc_dst_viol;
    cnt_cls <= cnt_cls + inc_cls_viol;
    cnt_len <= cnt_len + inc_len_viol;
    cnt_bnd <= cnt_bnd + inc_bnd_viol;
    cnt_seq <= cnt_seq + inc_seq_viol;
    cnt_rep <= cnt_rep + inc_rep_viol;
    cnt_orp <= cnt_orp + inc_orp_viol;

    if ((tot_valid == 32'd0) && (inc_valid != 32'd0)) begin
      $display("UISA_MON first valid observed cycle=%0d slot_count=%0d",
               cycle_cnt, inc_valid);
    end

    for (q = 0; q < 4; q = q + 1) begin
      if (vld_bad[q])
        $display("UISA_MON VIOLATION kind=valid_mismatch cycle=%0d slot=%0d shadow=%b legacy=%b",
                 cycle_cnt, q, shadow_vld[q], legacy_vld[q]);
      if (dst_bad[q])
        $display("UISA_MON VIOLATION kind=dst_vld cycle=%0d slot=%0d pc=%h sh_vld=%b ir_dst_vld=%b ir_dst_x0=%b",
                 cycle_cnt, q, isdata[q][IS_LSU_PC:IS_LSU_PC-14],
                 sluop[q][`UISA_LUOP_DST_VLD], legacy_dst_vld[q], legacy_dst_x0[q]);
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
    $display("UISA_MON FINAL total_valid=%0d error_count=%0d",
             tot_valid, error_count);
    $display("UISA_MON FINAL violations vld=%0d dst=%0d class=%0d len=%0d boundary=%0d seq=%0d macro_rep=%0d orphan=%0d",
             cnt_vld, cnt_dst, cnt_cls, cnt_len,
             cnt_bnd, cnt_seq, cnt_rep, cnt_orp);
    for (q = 0; q < 32; q = q + 1) begin
      if (class_count[q] != 32'd0) begin
        $display("UISA_MON FINAL class[%0d]=%0d", q, class_count[q]);
      end
    end
  end
end

// consume all legacy IS bits/ctrl info to keep lint clean
wire _unused_ok = &{1'b0, legacy_is0, legacy_is1, legacy_is2, legacy_is3,
                    legacy_ctrl_info0, legacy_ctrl_info1,
                    legacy_ctrl_info2, legacy_ctrl_info3,
                    legacy_dst_vld, legacy_dst_x0, legacy_vld, shadow_vld};

endmodule
