// -----------------------------------------------------------------------------
// ct_idu_uop_pack
// Pass 1 Lane B: shadow uop packer at the openC910 ID->IR boundary.
//
// Instantiates 4x ct_idu_uop_rv64 (one per post-split IR slot), synthesizes
// slot_role per core/rtl/ADAPTER-PORTS.md §3.2, owns the cross-cycle grouping
// FSM (first/last/group_seq/macro_ref/commit_kind), assembles macro_t, and
// registers the shadow IR chain with the same reset/flush/stall qualification
// as the legacy IR boundary (ct_idu_ir_dp.v:1320-1341,
// ct_idu_ir_ctrl.v:899-925).
//
// Verilog-2001.  Adapter is a trusted Lane A component (not modified).
// Integration evidence and decisions: core/rtl/INTEGRATION-MAP.md.
// -----------------------------------------------------------------------------
`include "uisa_defs.v"

module ct_idu_uop_pack (
  input          forever_cpuclk,
  input          cpurst_b,
  input          ctrl_ir_stall,
  input          rtu_idu_flush_fe,
  input          iu_yy_xx_cancel,
  // post-split legacy slot view (ID -> IR)
  input  [3:0]   id_pipedown_vld,
  input  [177:0] id_inst0_data,
  input  [177:0] id_inst1_data,
  input  [177:0] id_inst2_data,
  input  [177:0] id_inst3_data,
  // decode context (available at ct_idu_top)
  input  [1:0]   cp0_idu_fs,
  input  [2:0]   cp0_idu_frm,
  input          cp0_idu_vill,
  input          cp0_idu_cskyee,
  // shadow IR chain outputs (registered, 4 slots)
  output [3:0]   shadow_vld,
  output [161:0] shadow_luop0,
  output [161:0] shadow_luop1,
  output [161:0] shadow_luop2,
  output [161:0] shadow_luop3,
  output [46:0]  shadow_macro0,
  output [46:0]  shadow_macro1,
  output [46:0]  shadow_macro2,
  output [46:0]  shadow_macro3
);

// IR word layout mirrors (ct_idu_id_dp.v:442-496)
localparam IR_OPCODE    = 31;
localparam IR_LENGTH    = 118;
localparam IR_SPLIT     = 116;
localparam IR_INST_TYPE = 115;
localparam IR_PC        = 167;
localparam IR_DST_X0    = 137;
localparam IR_DST_REG   = 53;
localparam IR_DST_VLD   = 47;
localparam IR_SRC2_VLD  = 46;
localparam IR_SRC1_REG  = 45;
localparam IR_SRC1_VLD  = 39;
localparam IR_SRC0_REG  = 38;
localparam IR_SRC0_VLD  = 32;

// slot_role encodings (ADAPTER-PORTS.md §3.2)
localparam [3:0] ROLE_NORMAL      = 4'd0;
localparam [3:0] ROLE_PSEUDO_AUIPC= 4'd1;
localparam [3:0] ROLE_LINK_JMP    = 4'd2;
localparam [3:0] ROLE_AMO_LR      = 4'd3;
localparam [3:0] ROLE_AMO_SC      = 4'd4;
localparam [3:0] ROLE_AMO_LOAD    = 4'd5;
localparam [3:0] ROLE_AMO_ALU     = 4'd6;
localparam [3:0] ROLE_AMO_STORE   = 4'd7;
localparam [3:0] ROLE_FENCE_PIECE = 4'd8;

// IR_INST_TYPE one-hot bits
localparam [9:0] IT_ALU    = 10'b0000000001;
localparam [9:0] IT_BJU    = 10'b0000000010;
localparam [9:0] IT_MULT   = 10'b0000000100;
localparam [9:0] IT_DIV    = 10'b0000001000;
localparam [9:0] IT_LSU    = 10'b0000010000;
localparam [9:0] IT_LSU_P5 = 10'b0000110000;
localparam [9:0] IT_SPECIAL= 10'b1000000000;

// -----------------------------------------------------------------------------
// Role synthesis helpers
// -----------------------------------------------------------------------------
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

function [3:0] synth_role;
  input [31:0] opc;
  input [9:0]  it;
  input        len;
  input        split;
  input        dst_vld;
  input [5:0]  dst_reg;
  begin
    synth_role = ROLE_NORMAL;
    if ((opc == 32'h0ff0000f) || (opc == 32'h01b0000b)) begin
      synth_role = ROLE_FENCE_PIECE;
    end
    else if ((it == (IT_SPECIAL)) && (opc[6:0] == 7'b0011111)) begin
      synth_role = ROLE_PSEUDO_AUIPC;
    end
    else if ((it == IT_BJU) && !dst_vld &&
             (((len && ((opc[6:0] == 7'b1101111) || (opc[6:0] == 7'b1100111))) &&
               (opc[11:7] != 5'd0)) ||
              ((!len) && (opc[15:12] == 4'b1001) && (opc[6:2] == 5'b0) &&
               (opc[1:0] == 2'b10) && (opc[11:7] != 5'd0)))) begin
      synth_role = ROLE_LINK_JMP;
    end
    // AMO_ALU: split-long ALU piece writing TEMP index 32; see INTEGRATION-MAP §3.2
    else if ((it == IT_ALU) && split && (dst_reg == 6'd32)) begin
      synth_role = ROLE_AMO_ALU;
    end
    else if ((it == IT_LSU) && (opc[6:0] == 7'b0101111) &&
             ((opc[14:12] == 3'b010) || (opc[14:12] == 3'b011)) &&
             (opc[31:27] == 5'b00010)) begin
      synth_role = ROLE_AMO_LR;
    end
    else if ((it == IT_LSU_P5) && (opc[6:0] == 7'b0101111) &&
             ((opc[14:12] == 3'b010) || (opc[14:12] == 3'b011)) &&
             (opc[31:27] == 5'b00011)) begin
      synth_role = ROLE_AMO_SC;
    end
    else if ((it == IT_LSU) && (opc[6:0] == 7'b0101111) &&
             ((opc[14:12] == 3'b010) || (opc[14:12] == 3'b011)) &&
             is_amo_f5(opc[31:27])) begin
      synth_role = ROLE_AMO_LOAD;
    end
    else if ((it == IT_LSU_P5) && (opc[6:0] == 7'b0101111) &&
             ((opc[14:12] == 3'b010) || (opc[14:12] == 3'b011)) &&
             is_amo_f5(opc[31:27])) begin
      synth_role = ROLE_AMO_STORE;
    end
  end
endfunction

// TEMP register mapping (adjudication G.2): legacy 6-bit register field
// value 32 (RV has no x32; legal architectural indices are 0..31) is always
// emitted as reg_class=TEMP_INT, idx=0 (Pass 1 temp window = 1).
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

// Overlay legacy IR operands where the adapter cannot recover them.
// AMO_ALU synthetic opcode zeroes register fields (adjudication B18/O2, G.2).
// AMO_LOAD with rd==0 carries its destination in TEMP index 32 in the IR word.
// AMO_STORE/AMO_SC: legacy split rewrites carry the store data in IR_SRC1
//   (temp32 for amostore, ct_idu_id_split_long.v:1347-1348; rs2 for sc,
//   :1295-1296), whereas the adapter/canonical B9 representation carries store
//   data in src2 -> overlay src2 from legacy src1 (G.3).
function [161:0] adj_luop;
  input [161:0] in_luop;
  input [3:0]   role;
  input [177:0] ir;
  reg [161:0] t;
  reg [5:0]   ls0;
  reg [5:0]   ls1;
  reg [5:0]   ld;
  begin
    ls0 = ir[IR_SRC0_REG:IR_SRC0_REG-5];
    ls1 = ir[IR_SRC1_REG:IR_SRC1_REG-5];
    ld  = ir[IR_DST_REG:IR_DST_REG-5];
    t = in_luop;
    if (role == ROLE_AMO_ALU) begin
      t[`UISA_LUOP_SRC0_CLASS] = legacy_reg_class(ls0);
      t[`UISA_LUOP_SRC0_IDX]   = legacy_reg_index(ls0);
      t[`UISA_LUOP_SRC0_VLD]   = ir[IR_SRC0_VLD];
      t[`UISA_LUOP_SRC1_CLASS] = legacy_reg_class(ls1);
      t[`UISA_LUOP_SRC1_IDX]   = legacy_reg_index(ls1);
      t[`UISA_LUOP_SRC1_VLD]   = ir[IR_SRC1_VLD];
      t[`UISA_LUOP_SRC2_CLASS] = `UISA_RC_INT;
      t[`UISA_LUOP_SRC2_IDX]   = 6'd0;
      t[`UISA_LUOP_SRC2_VLD]   = ir[IR_SRC2_VLD];
      t[`UISA_LUOP_DST_CLASS]  = legacy_reg_class(ld);
      t[`UISA_LUOP_DST_IDX]    = legacy_reg_index(ld);
      t[`UISA_LUOP_DST_VLD]    = ir[IR_DST_VLD] && !ir[IR_DST_X0];
    end
    else if (role == ROLE_AMO_LOAD) begin
      t[`UISA_LUOP_DST_CLASS]  = legacy_reg_class(ld);
      t[`UISA_LUOP_DST_IDX]    = legacy_reg_index(ld);
      t[`UISA_LUOP_DST_VLD]    = ir[IR_DST_VLD] && !ir[IR_DST_X0];
    end
    else if ((role == ROLE_AMO_STORE) || (role == ROLE_AMO_SC)) begin
      // store data operand: legacy IR_SRC1 carrier -> shadow src2 (G.3)
      t[`UISA_LUOP_SRC2_CLASS] = legacy_reg_class(ls1);
      t[`UISA_LUOP_SRC2_IDX]   = legacy_reg_index(ls1);
      t[`UISA_LUOP_SRC2_VLD]   = ir[IR_SRC1_VLD];
    end
    // FP/VECTOR are intentionally unsupported stubs in the Pass 1 adapter
    // (no operand/dst decode; attrs[7]=UNSUPPORTED); ILLEGAL is suppressed to
    // zero operands.  Overlay the canonical legacy destination fields so the
    // monitor dst_vld rule and the IR payload mirror stay consistent.
    else if ((in_luop[`UISA_LUOP_OP_CLASS] == `UISA_OC_FP) ||
             (in_luop[`UISA_LUOP_OP_CLASS] == `UISA_OC_VECTOR) ||
             (in_luop[`UISA_LUOP_OP_CLASS] == `UISA_OC_ILLEGAL)) begin
      t[`UISA_LUOP_DST_CLASS]  = legacy_reg_class(ld);
      t[`UISA_LUOP_DST_IDX]    = legacy_reg_index(ld);
      t[`UISA_LUOP_DST_VLD]    = ir[IR_DST_VLD] && !ir[IR_DST_X0];
    end
    adj_luop = t;
  end
endfunction

// -----------------------------------------------------------------------------
// Per-slot adapter + role synthesis
// -----------------------------------------------------------------------------
wire [177:0] id_data [0:3];
assign id_data[0] = id_inst0_data;
assign id_data[1] = id_inst1_data;
assign id_data[2] = id_inst2_data;
assign id_data[3] = id_inst3_data;

wire [161:0] luop_adj [0:3];
wire [14:0]  r_pc     [0:3];
wire [4:0]   r_len    [0:3];
wire [5:0]   r_exc    [0:3];
wire         r_excv   [0:3];
wire         r_serb   [0:3];
wire         r_sera   [0:3];
wire         r_priv   [0:3];
wire [3:0]   r_cf     [0:3];

genvar g;
generate
  for (g = 0; g < 4; g = g + 1) begin : g_slot
    wire [3:0]   role;
    wire [161:0] ad_luop;
    wire [3:0]   ad_cf;
    wire [5:0]   ad_exc;
    wire         ad_excv;
    wire         ad_priv;
    wire         ad_serb;
    wire         ad_sera;
    wire [4:0]   ad_len;

    assign role = synth_role(id_data[g][IR_OPCODE:IR_OPCODE-31],
                             id_data[g][IR_INST_TYPE:IR_INST_TYPE-9],
                             id_data[g][IR_LENGTH],
                             id_data[g][IR_SPLIT],
                             id_data[g][IR_DST_VLD],
                             id_data[g][IR_DST_REG:IR_DST_REG-5]);

    ct_idu_uop_rv64 u_adapter (
      .slot_opcode    (id_data[g][IR_OPCODE:IR_OPCODE-31]),
      .slot_length    (id_data[g][IR_LENGTH]),
      .slot_inst_type (id_data[g][IR_INST_TYPE:IR_INST_TYPE-9]),
      .slot_split     (id_data[g][IR_SPLIT]),
      .slot_role      (role),
      .cp0_idu_fs     (cp0_idu_fs),
      .cp0_idu_frm    (cp0_idu_frm),
      .cp0_idu_vill   (cp0_idu_vill),
      .cp0_idu_cskyee (cp0_idu_cskyee),
      .luop           (ad_luop),
      .cf_kind        (ad_cf),
      .exc_class      (ad_exc),
      .exc_vld        (ad_excv),
      .privileged     (ad_priv),
      .serial_before  (ad_serb),
      .serial_after   (ad_sera),
      .inst_len       (ad_len)
    );

    assign luop_adj[g] = adj_luop(ad_luop, role, id_data[g]);
    assign r_pc[g]     = id_data[g][IR_PC:IR_PC-14];
    assign r_len[g]    = ad_len;
    assign r_exc[g]    = ad_exc;
    assign r_excv[g]   = ad_excv;
    assign r_serb[g]   = ad_serb;
    assign r_sera[g]   = ad_sera;
    assign r_priv[g]   = ad_priv;
    assign r_cf[g]     = ad_cf;
  end
endgenerate

// -----------------------------------------------------------------------------
// Grouping FSM + macro_t assembly (combinational next-state/value)
// -----------------------------------------------------------------------------
reg        st_in_macro;
reg [5:0]  st_seq;
reg [3:0]  st_mref;
reg        st_group;
reg [3:0]  st_next_mref;
reg [46:0] st_macrot;

reg        nd_in_macro;
reg [5:0]  nd_seq;
reg [3:0]  nd_mref;
reg        nd_group;
reg [3:0]  nd_next_mref;
reg [46:0] nd_macrot;

reg [3:0]  t_first;
reg [3:0]  t_last;
reg [5:0]  t_seq   [0:3];
reg [3:0]  t_mref  [0:3];
reg [3:0]  t_group;
reg [3:0]  t_started;
reg [161:0] slot_luop  [0:3];
reg [46:0]  slot_macro [0:3];

reg        w_in_macro;
reg [5:0]  w_seq;
reg [3:0]  w_mref;
reg        w_group;
reg [3:0]  w_next_mref;
reg        w_started;

reg [14:0] tmp_pc;
reg [4:0]  tmp_len;
reg [5:0]  tmp_exc;
reg        tmp_excv;
reg        tmp_serb;
reg        tmp_sera;
reg        tmp_priv;
reg [3:0]  tmp_cf;
reg        tmp_cf_found;
reg [46:0] tmp_mac;
reg [161:0] tmp_luop;

integer i;
integer j;

always @* begin
  // defaults
  w_in_macro  = st_in_macro;
  w_seq       = st_seq;
  w_mref      = st_mref;
  w_group     = st_group;
  w_next_mref = st_next_mref;
  w_started   = 1'b0;

  tmp_pc       = 15'd0;
  tmp_len      = 5'd0;
  tmp_exc      = 6'd0;
  tmp_excv     = 1'b0;
  tmp_serb     = 1'b0;
  tmp_sera     = 1'b0;
  tmp_priv     = 1'b0;
  tmp_cf       = `UISA_CF_SEQ;
  tmp_cf_found = 1'b0;
  tmp_mac      = 47'd0;
  tmp_luop     = 162'd0;

  for (i = 0; i < 4; i = i + 1) begin
    t_first[i]   = 1'b0;
    t_last[i]    = 1'b0;
    t_seq[i]     = 6'd0;
    t_mref[i]    = 4'd0;
    t_group[i]   = 1'b0;
    t_started[i] = 1'b0;
    slot_luop[i] = 162'd0;
    slot_macro[i]= 47'd0;
  end

  // Pass 1: sequential slot scan for grouping metadata
  for (i = 0; i < 4; i = i + 1) begin
    if (id_pipedown_vld[i]) begin
      if (!w_in_macro) begin
        t_first[i]   = 1'b1;
        t_last[i]    = ~id_data[i][IR_SPLIT];
        t_seq[i]     = 6'd0;
        t_mref[i]    = w_next_mref;
        t_group[i]   = id_data[i][IR_SPLIT];
        t_started[i] = 1'b1;
        w_next_mref  = w_next_mref + 4'd1;
        w_mref       = w_next_mref - 4'd1;
        w_group      = id_data[i][IR_SPLIT];
        w_seq        = 6'd1;
        w_in_macro   = id_data[i][IR_SPLIT];
        w_started    = 1'b1;
      end else begin
        t_first[i]   = 1'b0;
        t_last[i]    = ~id_data[i][IR_SPLIT];
        t_seq[i]     = w_seq;
        t_mref[i]    = w_mref;
        t_group[i]   = w_group;
        t_started[i] = w_started;
        w_seq        = w_seq + 6'd1;
        if (!id_data[i][IR_SPLIT]) w_in_macro = 1'b0;
      end
    end
  end

  nd_in_macro  = w_in_macro;
  nd_seq       = w_seq;
  nd_mref      = w_mref;
  nd_group     = w_group;
  nd_next_mref = w_next_mref;

  // Pass 2: macro_t aggregation / replication and luop grouping overwrite
  nd_macrot = st_macrot;
  for (i = 0; i < 4; i = i + 1) begin
    tmp_mac = 47'd0;
    if (id_pipedown_vld[i] && t_started[i]) begin
      tmp_pc       = 15'd0;
      tmp_len      = 5'd0;
      tmp_exc      = 6'd0;
      tmp_excv     = 1'b0;
      tmp_serb     = 1'b0;
      tmp_sera     = 1'b0;
      tmp_priv     = 1'b0;
      tmp_cf       = `UISA_CF_SEQ;
      tmp_cf_found = 1'b0;
      for (j = 0; j < 4; j = j + 1) begin
        if (id_pipedown_vld[j] && (t_mref[j] == t_mref[i])) begin
          if (t_first[j]) begin
            tmp_pc  = r_pc[j];
            tmp_len = r_len[j];
            tmp_cf  = r_cf[j];
          end
          tmp_serb = tmp_serb | r_serb[j];
          tmp_sera = tmp_sera | r_sera[j];
          tmp_priv = tmp_priv | r_priv[j];
          if (r_excv[j] && !tmp_excv) begin
            tmp_excv = 1'b1;
            tmp_exc  = r_exc[j];
          end
          if (!tmp_cf_found && (r_cf[j] != `UISA_CF_SEQ)) begin
            tmp_cf       = r_cf[j];
            tmp_cf_found = 1'b1;
          end
        end
      end
      tmp_mac[`UISA_MACRO_PC_OFF]             = tmp_pc;
      tmp_mac[`UISA_MACRO_INST_LEN]           = tmp_len;
      tmp_mac[`UISA_MACRO_EXCEPTION_CLASS]    = tmp_exc;
      tmp_mac[`UISA_MACRO_EXCEPTION_VALID]    = tmp_excv;
      tmp_mac[`UISA_MACRO_SERIAL_BEFORE]      = tmp_serb;
      tmp_mac[`UISA_MACRO_SERIAL_AFTER]       = tmp_sera;
      tmp_mac[`UISA_MACRO_PRIVILEGED]         = tmp_priv;
      tmp_mac[`UISA_MACRO_ASSIST]             = 1'b0;
      tmp_mac[`UISA_MACRO_RESTARTABLE]        = 1'b0;
      tmp_mac[`UISA_MACRO_COMMIT_KIND]        = t_group[i] ? `UISA_CK_GROUP : `UISA_CK_NORMAL;
      tmp_mac[`UISA_MACRO_CONTROL_FLOW_KIND]  = tmp_cf;
      tmp_mac[`UISA_MACRO_ISA_META_REF]       = 8'd0;
    end
    else if (id_pipedown_vld[i]) begin
      // continuation of a macro started in an earlier cycle: replicate macro_t
      tmp_mac = st_macrot;
    end
    else begin
      tmp_mac = 47'd0;
    end
    slot_macro[i] = tmp_mac;

    tmp_luop = luop_adj[i];
    tmp_luop[`UISA_LUOP_MACRO_REF] = t_mref[i];
    tmp_luop[`UISA_LUOP_GROUP_SEQ] = t_seq[i];
    tmp_luop[`UISA_LUOP_FIRST]     = t_first[i];
    tmp_luop[`UISA_LUOP_LAST]      = t_last[i];
    slot_luop[i] = tmp_luop;
  end

  // If a macro started this cycle is still open at end of cycle, save its
  // aggregated macro_t in state for next-cycle continuation pieces.
  if (nd_in_macro && w_started) begin
    for (i = 0; i < 4; i = i + 1) begin
      if (id_pipedown_vld[i] && t_started[i] && (t_mref[i] == nd_mref)) begin
        nd_macrot = slot_macro[i];
      end
    end
  end
end

// -----------------------------------------------------------------------------
// Shadow IR chain registers (same qualification as legacy IR boundary)
// -----------------------------------------------------------------------------
reg [3:0]   shadow_vld_r;
reg [161:0] shadow_luop0_r, shadow_luop1_r, shadow_luop2_r, shadow_luop3_r;
reg [46:0]  shadow_macro0_r, shadow_macro1_r, shadow_macro2_r, shadow_macro3_r;

// Payload: no reset (per Lane B requirement), load when !ctrl_ir_stall
// (matches ct_idu_ir_dp.v:1329-1340; flush does not clear payload there).
always @(posedge forever_cpuclk) begin
  if (cpurst_b && !ctrl_ir_stall) begin
    shadow_luop0_r  <= slot_luop[0];
    shadow_luop1_r  <= slot_luop[1];
    shadow_luop2_r  <= slot_luop[2];
    shadow_luop3_r  <= slot_luop[3];
    shadow_macro0_r <= slot_macro[0];
    shadow_macro1_r <= slot_macro[1];
    shadow_macro2_r <= slot_macro[2];
    shadow_macro3_r <= slot_macro[3];
  end
end

// Valid + grouping state: reset, flush/kill clear, else load on !stall
// (matches ct_idu_ir_ctrl.v:899-925).
always @(posedge forever_cpuclk or negedge cpurst_b) begin
  if (!cpurst_b) begin
    shadow_vld_r  <= 4'b0;
    st_in_macro   <= 1'b0;
    st_seq        <= 6'd0;
    st_mref       <= 4'd0;
    st_group      <= 1'b0;
    st_next_mref  <= 4'd0;
    st_macrot     <= 47'd0;
  end
  else if (rtu_idu_flush_fe || iu_yy_xx_cancel) begin
    shadow_vld_r  <= 4'b0;
    st_in_macro   <= 1'b0;
    st_seq        <= 6'd0;
    st_mref       <= 4'd0;
    st_group      <= 1'b0;
    st_next_mref  <= 4'd0;
    st_macrot     <= 47'd0;
  end
  else if (!ctrl_ir_stall) begin
    shadow_vld_r  <= id_pipedown_vld;
    st_in_macro   <= nd_in_macro;
    st_seq        <= nd_seq;
    st_mref       <= nd_mref;
    st_group      <= nd_group;
    st_next_mref  <= nd_next_mref;
    st_macrot     <= nd_macrot;
  end
end

assign shadow_vld   = shadow_vld_r;
assign shadow_luop0 = shadow_luop0_r;
assign shadow_luop1 = shadow_luop1_r;
assign shadow_luop2 = shadow_luop2_r;
assign shadow_luop3 = shadow_luop3_r;
assign shadow_macro0 = shadow_macro0_r;
assign shadow_macro1 = shadow_macro1_r;
assign shadow_macro2 = shadow_macro2_r;
assign shadow_macro3 = shadow_macro3_r;

// consume unused IR bits to keep lint clean
wire _unused_ok = &{1'b0, id_inst0_data, id_inst1_data, id_inst2_data, id_inst3_data};

endmodule
