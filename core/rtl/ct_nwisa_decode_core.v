// ct_nwisa_decode_core.v -- NWISA v1 decode core (D3 lane).
//
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md (frozen, tag
// nwisa-decoder-contract-frozen), section 4 (decode core contract) and
// section 2 (BFI).  Legal/illegal decision order mirrors the immutable
// golden authority core/nwisa/dec/decoder.py first-raise order (OQ-10).
//
// Standalone module: consumes BFI frames (contract section 2 semantics:
// bf_valid/bf_ready handshake, bf_data little-endian byte stream, bf_pc,
// bf_len_bytes, fetch exception sideband, flush) and produces one atomic DBR
// (Decoded Bundle Record, section 4.8) per frame.  No framer/DBQ is contained
// here; D2 supplies BFI frames and D4/DBQ consumes dbr_valid/dbr_ready.
//
// Frame input mapping (contract section 2.2):
//   bf_data[8*k+7:8*k] = memory byte at (bf_pc + k), k = 0..bf_len_bytes-1.
//   Bits at/above 8*bf_len_bytes are don't-care and are never used (only
//   fmt-table-defined slots are read; DLC-01/fetch-exc frames do not scan).
//
// Pipeline staging (contract C14/R3):
//   Stage 0: BFI input capture register (s0_*).
//   Stage 1: header/slot extraction + balanced X-aux prefix-sum / 8:1 aux
//            byte mux, registered into m1_*.
//   Stage 2: slot-order O/D scan, DLC-01..23 first-raise scan, COR assembly,
//            global group/CF checks (combinational m1_* -> out_*).
//   Stage 3: DBR output register (out_*) with dbr_valid/dbr_ready elastic
//            hold; flush gates dbr_valid same-cycle (C8).
//   Throughput = 1 bundle/cycle, latency = 3 cycles, when dbr_ready=1.
//   See NWDEC-D3-REPORT.md for the logic-depth / staging / area study.
//
// COR record layout in dbr_cor (269 bits per record, 13 records = 3497 bits).
// Record i occupies dbr_cor[269*i +: 269] (record 0 = fault_slot 0):
//   [1:0]    form            (0 = O opcode, 1 = D half)
//   [9:2]    opcode          (8-bit O opcode; form=1 -> 0)
//   [13:10]  d_func          (D function code; form=0 -> 0)
//   [15:14]  d_size          (0=.w, 1=.d; form=0 -> 0)
//   [19:16]  fault_slot      (program-order compact index 0..12)
//   [20]     guard_vld
//   [25:21]  guard_pred
//   [26]     be
//   [28:27]  ord             (0=none,1=aq,2=rl,3=so)
//   [103:29]   opnd0: [2:0]=cat, [8:3]=idx, [10:9]=imm_w, [74:11]=imm[63:0]
//   [178:104]  opnd1 (same 75-bit layout)
//   [253:179]  opnd2 (same 75-bit layout)
//   [258:254]  aux_pq
//   [263:259]  aux_cout
//   [268:264]  aux_cin
// Unused opnd slots are all zero.  Illegal/fetch-exc DBRs have
// real_op_count=0 and dbr_cor=0 (no partial COR leakage, C2).

module ct_nwisa_decode_core (
  clk,
  cpurst_b,
  bf_valid,
  bf_ready,
  bf_data,
  bf_len_bytes,
  bf_pc,
  bf_fetch_exc_vld,
  bf_fetch_exc_vec,
  flush,
  dbr_valid,
  dbr_ready,
  dbr_bundle_pc,
  dbr_len_bytes,
  dbr_fmt,
  dbr_illegal,
  dbr_dlc_rule,
  dbr_fetch_exc_vld,
  dbr_fetch_exc_class,
  dbr_real_op_count,
  dbr_cor
);

parameter PC_W = 40;

input              clk;
input              cpurst_b;
input              bf_valid;
output             bf_ready;
input      [511:0] bf_data;
input      [6:0]   bf_len_bytes;
input      [PC_W-1:0] bf_pc;
input              bf_fetch_exc_vld;
input      [4:0]   bf_fetch_exc_vec;
input              flush;
output             dbr_valid;
input              dbr_ready;
output     [PC_W-1:0] dbr_bundle_pc;
output     [6:0]   dbr_len_bytes;
output     [5:0]   dbr_fmt;
output             dbr_illegal;
output     [4:0]   dbr_dlc_rule;
output             dbr_fetch_exc_vld;
output     [5:0]   dbr_fetch_exc_class;
output     [3:0]   dbr_real_op_count;
output     [13*269-1:0] dbr_cor;

`include "nwisa_dec_tables.vh"

// ---- local symbolic constants (thin aliases over generated macros) ----
localparam [3:0] ROLE_NONE   = 4'd0;
localparam [3:0] ROLE_OFFSET = 4'd7;
localparam [3:0] ROLE_TARGET = 4'd8;
localparam [3:0] ROLE_PD     = 4'd9;

localparam [2:0] CAT_GPR    = 3'd0;
localparam [2:0] CAT_TEMP   = 3'd1;
localparam [2:0] CAT_PRED   = 3'd2;
localparam [2:0] CAT_SIMM   = 3'd3;
localparam [2:0] CAT_LITREF = 3'd4;
localparam [2:0] CAT_FPR    = 3'd5;

localparam [2:0] RANGE_GUARD    = 3'd1;

localparam [2:0] AUX_CARRY_CIN  = 3'd1;
localparam [2:0] AUX_CARRY_COUT = 3'd2;
localparam [2:0] AUX_GUARD_PRED = 3'd3;
localparam [2:0] AUX_MODIFIER   = 3'd4;
localparam [2:0] AUX_SEL_PQ     = 3'd5;

localparam [2:0] SLOT_O = 3'd1;
localparam [2:0] SLOT_D = 3'd2;
localparam [2:0] SLOT_X = 3'd3;
localparam [2:0] SLOT_L = 3'd4;

localparam [4:0] FAM_ATOMIC = 5'd1;

localparam [6:0] MN_CALL    = 7'd15;
localparam [6:0] MN_CMP     = 7'd16;
localparam [6:0] MN_EBREAK  = 7'd19;
localparam [6:0] MN_JMP     = 7'd22;
localparam [6:0] MN_LD      = 7'd23;
localparam [6:0] MN_LDX     = 7'd24;
localparam [6:0] MN_LR      = 7'd25;
localparam [6:0] MN_PAND    = 7'd33;
localparam [6:0] MN_PMOV    = 7'd34;
localparam [6:0] MN_PNOT    = 7'd35;
localparam [6:0] MN_POR     = 7'd36;
localparam [6:0] MN_PXOR    = 7'd37;
localparam [6:0] MN_RET     = 7'd40;
localparam [6:0] MN_SC      = 7'd42;
localparam [6:0] MN_ST      = 7'd47;
localparam [6:0] MN_STX     = 7'd48;
localparam [6:0] MN_SYSCALL = 7'd51;

localparam [3:0] DFUNC_NOT = 4'd5;

localparam [4:0] DLC01 = 5'd1;
localparam [4:0] DLC02 = 5'd2;
localparam [4:0] DLC03 = 5'd3;
localparam [4:0] DLC04 = 5'd4;
localparam [4:0] DLC06 = 5'd6;
localparam [4:0] DLC07 = 5'd7;
localparam [4:0] DLC08 = 5'd8;
localparam [4:0] DLC09 = 5'd9;
localparam [4:0] DLC10 = 5'd10;
localparam [4:0] DLC11 = 5'd11;
localparam [4:0] DLC12 = 5'd12;
localparam [4:0] DLC13 = 5'd13;
localparam [4:0] DLC14 = 5'd14;
localparam [4:0] DLC16 = 5'd16;
localparam [4:0] DLC17 = 5'd17;
localparam [4:0] DLC18 = 5'd18;
localparam [4:0] DLC19 = 5'd19;
localparam [4:0] DLC20 = 5'd20;
localparam [4:0] DLC21 = 5'd21;
localparam [4:0] DLC22 = 5'd22;
localparam [4:0] DLC23 = 5'd23;

// ---- Stage 0: BFI frame input capture ----
reg                s0_valid;
reg [511:0]        s0_data_r;
reg [6:0]          s0_len_r;
reg [PC_W-1:0]     s0_pc_r;
reg                s0_exc_vld_r;
reg [4:0]          s0_exc_vec_r;

// ---- Stage 1 register: extracted bundle + X-aux prefix/mux ----
reg                m1_valid;
reg [PC_W-1:0]     m1_pc;
reg [6:0]          m1_len;
reg                m1_exc_vld;
reg [4:0]          m1_exc_vec;
reg [5:0]          m1_fmt;
reg [14:0]         m1_grp_mask;
reg [10:0]         m1_reserved;
reg [3:0]          m1_payload_slots;
reg [3:0]          m1_nL;
reg [5:0]          m1_xcap;
reg [4:0]          m1_total_aux;
reg [31:0]         m1_word [0:14];
reg [2:0]          m1_kind [0:14];
reg [7:0]          m1_x [0:7];
reg [31:0]         m1_l [0:7];
reg [7:0]          m1_aux_b0 [0:14];
reg [7:0]          m1_aux_b1 [0:14];
reg                m1_aux_ovf [0:14];

// ---- stage 1 extract combinational scratch ----
integer esi;
integer eli;
integer eri;
integer e_xb_i;
integer e_lw_i;
reg [31:0]         e_header;
reg [5:0]          e_fmt;
reg [14:0]         e_grp_mask;
reg [10:0]         e_reserved;
reg [3:0]          e_payload;
reg [3:0]          e_nx;
reg [3:0]          e_nl;
reg [5:0]          e_xcap;
reg [4:0]          e_total_aux;
reg [4:0]          e_cur;
reg [31:0]         e_word [0:14];
reg [2:0]          e_kind [0:14];
reg [7:0]          e_x [0:7];
reg [31:0]         e_l [0:7];
reg [3:0]          e_c [0:14];
reg [4:0]          e_pf [0:14];
reg [7:0]          e_aux_b0 [0:14];
reg [7:0]          e_aux_b1 [0:14];
reg                e_aux_ovf [0:14];
reg [2:0]          e_code;
reg [7:0]          e_opc;
reg [2:0]          e_idxm;
reg [2:0]          e_idxp1;

// ---- Stage 3: DBR output register ----
reg                out_valid;
reg [PC_W-1:0]     out_pc;
reg [6:0]          out_len;
reg [5:0]          out_fmt;
reg                out_illegal;
reg [4:0]          out_dlc_rule;
reg                out_exc_vld;
reg [5:0]          out_exc_class;
reg [3:0]          out_real_op_count;
reg [13*269-1:0]   out_cor;

// ---- decode combinational result (stage 1) ----
reg [PC_W-1:0]     r_bundle_pc;
reg [6:0]          r_len_bytes;
reg [5:0]          r_fmt;
reg                r_illegal;
reg [4:0]          r_dlc_rule;
reg                r_fetch_exc_vld;
reg [5:0]          r_fetch_exc_class;
reg [3:0]          r_real_op_count;
reg [13*269-1:0]   r_cor;

// ---- elastic pipeline control ----
wire out_can_load;
wire m1_can_load;
wire in_accept;
assign out_can_load = (~out_valid) | dbr_ready;
assign m1_can_load  = (~m1_valid) | out_can_load;
assign bf_ready     = (~flush) & ((~s0_valid) | m1_can_load);
assign in_accept    = bf_valid & bf_ready;
assign dbr_valid    = out_valid & (~flush);
assign dbr_bundle_pc   = out_pc;
assign dbr_len_bytes   = out_len;
assign dbr_fmt         = out_fmt;
assign dbr_illegal     = out_illegal;
assign dbr_dlc_rule    = out_dlc_rule;
assign dbr_fetch_exc_vld   = out_exc_vld;
assign dbr_fetch_exc_class = out_exc_class;
assign dbr_real_op_count   = out_real_op_count;
assign dbr_cor         = out_cor;

// ---- combinational decoder scratch state ----
integer si;
integer li;
integer pos_i;
integer ai;
integer hi_i;
integer gi;
integer oi;
integer wi;
integer xi;

reg [5:0]   fmt_w;
reg [14:0]  grp_mask_w;
reg [10:0]  reserved_w;
reg         err_vld;
reg [4:0]   err_rule;
reg [3:0]   op_cnt;
reg [3:0]   payload_slots_w;
reg [3:0]   nL_w;
reg [5:0]   x_cap_w;
reg [7:0]   opcode_w;
reg [7:0]   opA_w;
reg [7:0]   opB_w;
reg [7:0]   opC_w;
reg [7:0]   byte_w;
reg [2:0]   cat_w;
reg [5:0]   idx_w;
reg [7:0]   allowed_w;
reg [3:0]   role_w;
reg [6:0]   mn_w;
reg [4:0]   fam_w;
reg [2:0]   rng_w;
reg [3:0]   aux_bits_w;
reg [7:0]   aux_mask_w;
reg [2:0]   aux_fid_w;
reg [4:0]   aux_val_w;
reg [7:0]   aux_byte_w;
reg [1:0]   aux_index_w;
reg [7:0]   lidx8_w;
reg [7:0]   nl8_w;
reg [7:0]   lidxp1_w;
reg [31:0]  raw32_w;
reg [63:0]  imm64_w;
reg [5:0]   simm6_w;
reg         litw_w;

reg [2:0]   op_cat [0:2];
reg [5:0]   op_idx [0:2];
reg [63:0]  op_imm [0:2];
reg [1:0]   op_immw [0:2];
integer     opnd_n;
reg         guard_vld_q;
reg [4:0]   guard_pred_q;
reg         be_q;
reg [1:0]   ord_q;
reg [4:0]   aux_cout_q;
reg [4:0]   aux_cin_q;
reg [4:0]   aux_pq_q;
reg         is_allmem_w;
reg         is_atomic_w;
reg         allow_be_w;
reg         allow_so_w;
reg         allow_ord_w;
reg [1:0]   ordv_w;
reg         bev_w;
reg [268:0] cur_rec;

reg [15:0]  half_w;
reg [3:0]   dop_w;
reg [2:0]   dA_w;
reg [2:0]   dB_w;
reg [2:0]   dC_w;
reg [2:0]   dflags_w;
reg         bimm_w;
reg         cimm_w;
reg         dsize_w;

reg         any_real_w;
reg [3:0]   last_slot_w;
reg [3:0]   cf_count_w;
reg [3:0]   trap_count_w;
reg [3:0]   cf_slot_w;
reg [4:0]   total_bits_w;
reg [4:0]   cf_group_w;

// decoded intermediate arrays
reg         dec_slot_real [0:14];
reg [2:0]   dec_l_role [0:7];
reg [268:0] dec_cor    [0:12];
reg [3:0]   dec_cor_slot [0:12];
reg         dec_cor_cf   [0:12];
reg         dec_cor_trap [0:12];

// ---- Stage 1: header/slot extraction + balanced X-aux prefix/byte mux ----
// This registered boundary removes the X-aux prefix-sum / 8:1 byte mux path
// (and slot extraction) from the slot-scan/global-DLC stage (contract C14).
always @* begin
  e_header   = s0_data_r[31:0];
  e_fmt      = e_header[5:0];
  e_grp_mask = e_header[20:6];
  e_reserved = e_header[31:21];
  e_payload  = nwisa_fmt_payload_slots(e_fmt[3:0]);
  e_nx       = nwisa_fmt_nX(e_fmt[3:0]);
  e_nl       = nwisa_fmt_nL(e_fmt[3:0]);
  e_xcap     = {e_nx, 2'b00};
  e_xb_i     = 0;
  e_lw_i     = 0;
  e_total_aux= 5'd0;
  e_cur      = 5'd0;
  e_code     = 3'd0;
  e_opc      = 8'd0;
  e_idxm     = 3'd0;
  e_idxp1    = 3'd0;

  for (eli = 0; eli < 8; eli = eli + 1) begin
    e_x[eli] = 8'h00;
    e_l[eli] = 32'h0000_0000;
  end
  for (esi = 0; esi < 15; esi = esi + 1) begin
    e_word[esi]   = s0_data_r[(esi+1)*32 +: 32];
    e_kind[esi]   = 3'd0;
    e_c[esi]      = 4'd0;
    e_pf[esi]     = 5'd0;
    e_aux_b0[esi] = 8'h00;
    e_aux_b1[esi] = 8'h00;
    e_aux_ovf[esi]= 1'b0;
  end

  for (esi = 0; esi < 15; esi = esi + 1) begin
    if (esi < {28'd0, e_payload}) begin
      e_code     = nwisa_fmt_slot_code(e_fmt[3:0], esi[3:0]);
      e_kind[esi]= e_code;
      if (e_code == SLOT_X) begin
        if (e_xb_i < 8) begin
          e_x[e_xb_i] = e_word[esi][7:0];
        end
        if ((e_xb_i + 1) < 8) begin
          e_x[e_xb_i + 1] = e_word[esi][15:8];
        end
        if ((e_xb_i + 2) < 8) begin
          e_x[e_xb_i + 2] = e_word[esi][23:16];
        end
        if ((e_xb_i + 3) < 8) begin
          e_x[e_xb_i + 3] = e_word[esi][31:24];
        end
        e_xb_i = e_xb_i + 4;
      end else if (e_code == SLOT_L) begin
        if (e_lw_i < 8) begin
          e_l[e_lw_i] = e_word[esi];
        end
        e_lw_i = e_lw_i + 1;
      end else if (e_code == SLOT_O) begin
        e_opc = e_word[esi][31:24];
        if ((e_opc == `NWISA_O_SENTINEL_OPCODE) ||
            (!nwisa_op_is_alloc(e_opc)) ||
            nwisa_op_is_free(e_opc)) begin
          e_c[esi] = 4'd0;
        end else begin
          e_c[esi] = nwisa_op_aux_bytes(e_opc);
        end
      end
    end
  end

  // Inclusive prefix sum of aux demands over all 15 slots (Hillis-Steele,
  // 4 adder levels instead of a 13-deep serial chain).
  for (esi = 0; esi < 15; esi = esi + 1) begin
    e_pf[esi] = {1'b0, e_c[esi]};
  end
  for (esi = 14; esi >= 1; esi = esi - 1) begin
    e_pf[esi] = e_pf[esi] + e_pf[esi-1];
  end
  for (esi = 14; esi >= 2; esi = esi - 1) begin
    e_pf[esi] = e_pf[esi] + e_pf[esi-2];
  end
  for (esi = 14; esi >= 4; esi = esi - 1) begin
    e_pf[esi] = e_pf[esi] + e_pf[esi-4];
  end
  for (esi = 14; esi >= 8; esi = esi - 1) begin
    e_pf[esi] = e_pf[esi] + e_pf[esi-8];
  end
  e_total_aux = e_pf[14];

  for (esi = 0; esi < 15; esi = esi + 1) begin
    if (esi == 0) begin
      e_cur = 5'd0;
    end else begin
      e_cur = e_pf[esi-1];
    end
    e_idxm  = e_cur[2:0];
    e_idxp1 = e_cur[2:0] + 3'd1;
    e_aux_b0[esi] = e_x[e_idxm];
    e_aux_b1[esi] = e_x[e_idxp1];
    e_aux_ovf[esi] = ((e_cur + {1'b0, e_c[esi]}) > e_xcap);
  end
end

// ---- Stage 2: decode + DLC scan (exact decoder.py first-raise order) ----
always @* begin
  // bundle-level defaults
  r_bundle_pc        = m1_pc;
  r_len_bytes        = 7'd0;
  r_fmt              = 6'd0;
  r_illegal          = 1'b0;
  r_dlc_rule         = 5'd0;
  r_fetch_exc_vld    = 1'b0;
  r_fetch_exc_class  = 6'd0;
  r_real_op_count    = 4'd0;
  r_cor              = {13*269{1'b0}};

  // scratch init
  err_vld     = 1'b0;
  err_rule    = 5'd0;
  op_cnt      = 4'd0;
  fmt_w       = m1_fmt;
  grp_mask_w  = m1_grp_mask;
  reserved_w  = m1_reserved;
  payload_slots_w = m1_payload_slots;
  nL_w        = m1_nL;
  x_cap_w     = m1_xcap;
  opcode_w    = 8'd0;
  opA_w       = 8'd0;
  opB_w       = 8'd0;
  opC_w       = 8'd0;
  byte_w      = 8'd0;
  cat_w       = 3'd0;
  idx_w       = 6'd0;
  allowed_w   = 8'd0;
  role_w      = 4'd0;
  mn_w        = 7'd0;
  fam_w       = 5'd0;
  rng_w       = 3'd0;
  aux_bits_w  = 4'd0;
  aux_mask_w  = 8'd0;
  aux_fid_w   = 3'd0;
  aux_val_w   = 5'd0;
  aux_byte_w  = 8'd0;
  aux_index_w = 2'd0;
  lidx8_w     = 8'd0;
  nl8_w       = 8'd0;
  lidxp1_w    = 8'd0;
  raw32_w     = 32'd0;
  imm64_w     = 64'd0;
  simm6_w     = 6'd0;
  litw_w      = 1'b0;
  opnd_n      = 0;
  guard_vld_q = 1'b0;
  guard_pred_q= 5'd0;
  be_q        = 1'b0;
  ord_q       = 2'd0;
  aux_cout_q  = 5'd0;
  aux_cin_q   = 5'd0;
  aux_pq_q    = 5'd0;
  is_allmem_w = 1'b0;
  is_atomic_w = 1'b0;
  allow_be_w  = 1'b0;
  allow_so_w  = 1'b0;
  allow_ord_w = 1'b0;
  ordv_w      = 2'd0;
  bev_w       = 1'b0;
  cur_rec     = 269'd0;
  half_w      = 16'd0;
  dop_w       = 4'd0;
  dA_w        = 3'd0;
  dB_w        = 3'd0;
  dC_w        = 3'd0;
  dflags_w    = 3'd0;
  bimm_w      = 1'b0;
  cimm_w      = 1'b0;
  dsize_w     = 1'b0;
  any_real_w  = 1'b0;
  last_slot_w = 4'd0;
  cf_count_w  = 4'd0;
  trap_count_w= 4'd0;
  cf_slot_w   = 4'd0;
  total_bits_w= 5'd0;
  cf_group_w  = 5'd0;

  for (li = 0; li < 8; li = li + 1) begin
    dec_l_role[li] = 3'd0;
  end
  for (li = 0; li < 15; li = li + 1) begin
    dec_slot_real[li] = 1'b0;
  end
  for (li = 0; li < 13; li = li + 1) begin
    dec_cor[li]       = 269'd0;
    dec_cor_slot[li]  = 4'd0;
    dec_cor_cf[li]    = 1'b0;
    dec_cor_trap[li]  = 1'b0;
  end
  for (li = 0; li < 3; li = li + 1) begin
    op_cat[li]  = 3'd0;
    op_idx[li]  = 6'd0;
    op_imm[li]  = 64'h0;
    op_immw[li] = 2'd0;
  end

  if (m1_exc_vld) begin
    // Fetch exception takes priority over format DLC scan (contract 2.5/C2).
    r_illegal         = 1'b1;
    r_dlc_rule        = 5'd0;
    r_len_bytes       = m1_len;
    r_fmt             = (m1_len >= 7'd4) ? m1_fmt : 6'd0;
    r_fetch_exc_vld   = 1'b1;
    r_fetch_exc_class = {1'b0, m1_exc_vec};
    r_real_op_count   = 4'd0;
    r_cor             = {13*269{1'b0}};
  end else begin
    r_fmt = fmt_w;

    // 1. DLC-01 fmt not in allocated 0..15
    if (fmt_w >= 6'd16) begin
      err_vld  = 1'b1;
      err_rule = DLC01;
    end
    // 2. DLC-02 header reserved bits
    if (!err_vld && (reserved_w != 11'd0)) begin
      err_vld  = 1'b1;
      err_rule = DLC02;
    end

    if (!err_vld) begin
      // Slot-order scan: O slots and D slots in payload slot order.
      for (si = 0; si < 15; si = si + 1) begin
        if (!err_vld && (si < payload_slots_w)) begin
          if (m1_kind[si] == SLOT_O) begin
            opcode_w = m1_word[si][31:24];
            opA_w    = m1_word[si][23:16];
            opB_w    = m1_word[si][15:8];
            opC_w    = m1_word[si][7:0];

            if (opcode_w == `NWISA_O_SENTINEL_OPCODE) begin
              // DLC-17 O sentinel fields must be zero; zero op (no rank).
              if ((opA_w != 8'h00) || (opB_w != 8'h00) ||
                  (opC_w != 8'h00)) begin
                err_vld  = 1'b1;
                err_rule = DLC17;
              end
            end else if (!nwisa_op_is_alloc(opcode_w) ||
                         nwisa_op_is_free(opcode_w)) begin
              // DLC-18 reserved/free O opcode.
              err_vld  = 1'b1;
              err_rule = DLC18;
            end else begin
              rng_w = nwisa_op_range(opcode_w);

              // DLC-06 unused O operand byte positions must be 0.
              for (pos_i = 0; pos_i < 3; pos_i = pos_i + 1) begin
                if (!err_vld) begin
                  if (nwisa_op_schema_role(opcode_w, pos_i[1:0]) == ROLE_NONE) begin
                    case (pos_i)
                      0: byte_w = opA_w;
                      1: byte_w = opB_w;
                      default: byte_w = opC_w;
                    endcase
                    if (byte_w != 8'h00) begin
                      err_vld  = 1'b1;
                      err_rule = DLC06;
                    end
                  end
                end
              end

              // DLC-11 aux demand overflow (prefixed in stage 1).
              if (!err_vld) begin
                if (m1_aux_ovf[si]) begin
                  err_vld  = 1'b1;
                  err_rule = DLC11;
                end
              end

              // per-slot op scratch init
              guard_vld_q  = (rng_w == RANGE_GUARD);
              guard_pred_q = 5'd0;
              be_q         = 1'b0;
              ord_q        = 2'd0;
              aux_cout_q   = 5'd0;
              aux_cin_q    = 5'd0;
              aux_pq_q     = 5'd0;
              opnd_n       = 0;
              for (wi = 0; wi < 3; wi = wi + 1) begin
                op_cat[wi]  = 3'd0;
                op_idx[wi]  = 6'd0;
                op_imm[wi]  = 64'h0;
                op_immw[wi] = 2'd0;
              end

              // Auxiliary field records (byte aligned, program order over O).
              for (ai = 0; ai < 2; ai = ai + 1) begin
                if (!err_vld) begin
                  if (ai < nwisa_op_aux_count(opcode_w)) begin
                    aux_index_w = ai[1:0];
                    aux_fid_w   = nwisa_op_aux_field_id(opcode_w, aux_index_w);
                    aux_bits_w  = nwisa_aux_bits(aux_fid_w);
                    aux_mask_w  = (8'h01 << aux_bits_w) - 8'h01;
                    if (ai == 0) begin
                      aux_byte_w = m1_aux_b0[si];
                    end else begin
                      aux_byte_w = m1_aux_b1[si];
                    end

                    // DLC-13 aux reserved high bits must be zero.
                    if ((aux_byte_w & (~aux_mask_w)) != 8'h00) begin
                      err_vld  = 1'b1;
                      err_rule = DLC13;
                    end else begin
                      aux_val_w = aux_byte_w[4:0];
                      if (aux_fid_w == AUX_GUARD_PRED) begin
                        guard_pred_q = aux_val_w[4:0];
                      end else if (aux_fid_w == AUX_MODIFIER) begin
                        be_q  = aux_val_w[2];
                        ord_q = aux_val_w[1:0];
                        // DLC-16 / DLC-10 modifier legality
                        mn_w        = nwisa_op_mnemonic_id(opcode_w);
                        fam_w       = nwisa_op_family_id(opcode_w);
                        is_allmem_w = (mn_w == MN_LD) || (mn_w == MN_ST) ||
                                      (mn_w == MN_LDX) || (mn_w == MN_STX);
                        is_atomic_w = (fam_w == FAM_ATOMIC) ||
                                      (mn_w == MN_LR) || (mn_w == MN_SC);
                        allow_be_w  = is_allmem_w;
                        allow_so_w  = is_allmem_w;
                        allow_ord_w = is_allmem_w || is_atomic_w;
                        ordv_w      = aux_val_w[1:0];
                        bev_w       = aux_val_w[2];
                        if (ordv_w == 2'd3) begin
                          if (is_atomic_w) begin
                            err_vld  = 1'b1;
                            err_rule = DLC16;
                          end else if (!allow_so_w) begin
                            err_vld  = 1'b1;
                            err_rule = DLC10;
                          end
                        end else if (ordv_w != 2'd0) begin
                          if (!allow_ord_w) begin
                            err_vld  = 1'b1;
                            err_rule = DLC10;
                          end
                        end
                        if (!err_vld && bev_w && !allow_be_w) begin
                          err_vld  = 1'b1;
                          err_rule = DLC10;
                        end
                        if (!err_vld && is_atomic_w && bev_w && (ordv_w != 2'd3)) begin
                          err_vld  = 1'b1;
                          err_rule = DLC10;
                        end
                      end else if (aux_fid_w == AUX_CARRY_COUT) begin
                        if (aux_val_w[4:0] == 5'd0) begin
                          err_vld  = 1'b1;
                          err_rule = DLC09;
                        end else begin
                          aux_cout_q = aux_val_w[4:0];
                        end
                      end else if (aux_fid_w == AUX_CARRY_CIN) begin
                        aux_cin_q = aux_val_w[4:0];
                      end else if (aux_fid_w == AUX_SEL_PQ) begin
                        aux_pq_q = aux_val_w[4:0];
                      end
                    end
                  end
                end
              end

              // Operand fields in schema position order.
              for (pos_i = 0; pos_i < 3; pos_i = pos_i + 1) begin
                if (!err_vld) begin
                  role_w = nwisa_op_schema_role(opcode_w, pos_i[1:0]);
                  if (role_w != ROLE_NONE) begin
                    case (pos_i)
                      0: byte_w = opA_w;
                      1: byte_w = opB_w;
                      default: byte_w = opC_w;
                    endcase
                    cat_w     = nwisa_a6_cat(byte_w);
                    idx_w     = nwisa_a6_index(byte_w);
                    allowed_w = {2'b00, nwisa_op_schema_allowed(opcode_w, pos_i[1:0])};
                    lidx8_w   = {2'b00, idx_w};
                    nl8_w     = {4'b0000, nL_w};

                    // DLC-19 operand category allowed for this schema role.
                    if ((cat_w == CAT_FPR) ||
                        ((allowed_w & (8'h01 << cat_w)) == 8'h00)) begin
                      err_vld  = 1'b1;
                      err_rule = DLC19;
                    end else if (cat_w == CAT_LITREF) begin
                      litw_w = nwisa_a6_lit_width(byte_w);
                      if (litw_w == 1'b0) begin
                        // DLC-03 width=0 index >= nL
                        if (lidx8_w >= nl8_w) begin
                          err_vld  = 1'b1;
                          err_rule = DLC03;
                        end else begin
                          // L role claim: 32-bit single slot
                          if (dec_l_role[idx_w[2:0]] == 3'd0) begin
                            dec_l_role[idx_w[2:0]] = 3'd1;
                          end else if (dec_l_role[idx_w[2:0]] != 3'd1) begin
                            err_vld  = 1'b1;
                            err_rule = DLC13;
                          end
                        end
                        if (!err_vld) begin
                          raw32_w = m1_l[idx_w[2:0]];
                          // DLC-20 memory offset signed32 range
                          if (role_w == ROLE_OFFSET) begin
                            if (!((raw32_w <= 32'h0000_07FF) ||
                                  (raw32_w >= 32'hFFFF_F800))) begin
                              err_vld  = 1'b1;
                              err_rule = DLC20;
                            end
                          end
                        end
                        if (!err_vld) begin
                          op_cat[opnd_n]  = CAT_LITREF;
                          op_idx[opnd_n]  = 6'd0;
                          op_imm[opnd_n]  = {{32{raw32_w[31]}}, raw32_w};
                          op_immw[opnd_n] = 2'd1;
                          opnd_n = opnd_n + 1;
                        end
                      end else begin
                        // DLC-04 width=1: even index and pair in range
                        if (idx_w[0] == 1'b1) begin
                          err_vld  = 1'b1;
                          err_rule = DLC04;
                        end else begin
                          lidxp1_w = lidx8_w + 8'd1;
                          if (lidxp1_w >= nl8_w) begin
                            err_vld  = 1'b1;
                            err_rule = DLC04;
                          end
                        end
                        // L pair role claims: 64-low, then 64-high
                        if (!err_vld) begin
                          if (dec_l_role[idx_w[2:0]] == 3'd0) begin
                            dec_l_role[idx_w[2:0]] = 3'd2;
                          end else if (dec_l_role[idx_w[2:0]] != 3'd2) begin
                            err_vld  = 1'b1;
                            err_rule = DLC13;
                          end
                        end
                        if (!err_vld) begin
                          if (dec_l_role[idx_w[2:0] + 3'd1] == 3'd0) begin
                            dec_l_role[idx_w[2:0] + 3'd1] = 3'd3;
                          end else if (dec_l_role[idx_w[2:0] + 3'd1] != 3'd3) begin
                            err_vld  = 1'b1;
                            err_rule = DLC13;
                          end
                        end
                        if (!err_vld) begin
                          if (role_w == ROLE_OFFSET) begin
                            // DLC-20 width=1 memory offset illegal
                            err_vld  = 1'b1;
                            err_rule = DLC20;
                          end else begin
                            mn_w = nwisa_op_mnemonic_id(opcode_w);
                            if ((role_w == ROLE_TARGET) &&
                                ((mn_w == MN_JMP) || (mn_w == MN_CALL) ||
                                 (mn_w == MN_RET))) begin
                              // DLC-23 branch target width=1 illegal
                              err_vld  = 1'b1;
                              err_rule = DLC23;
                            end
                          end
                        end
                        if (!err_vld) begin
                          imm64_w = {m1_l[idx_w[2:0] + 3'd1], m1_l[idx_w[2:0]]};
                          op_cat[opnd_n]  = CAT_LITREF;
                          op_idx[opnd_n]  = 6'd0;
                          op_imm[opnd_n]  = imm64_w;
                          op_immw[opnd_n] = 2'd2;
                          opnd_n = opnd_n + 1;
                        end
                      end
                    end else if (cat_w == CAT_SIMM) begin
                      simm6_w = nwisa_a6_simm_value(byte_w);
                      op_cat[opnd_n]  = CAT_SIMM;
                      op_idx[opnd_n]  = 6'd0;
                      op_imm[opnd_n]  = {{58{simm6_w[5]}}, simm6_w};
                      op_immw[opnd_n] = 2'd1;
                      opnd_n = opnd_n + 1;
                    end else if (cat_w == CAT_PRED) begin
                      if (role_w == ROLE_PD) begin
                        mn_w = nwisa_op_mnemonic_id(opcode_w);
                        if (mn_w == MN_CMP) begin
                          // DLC-07 cmp pair dst even p2..p30
                          if ((idx_w < 6'd2) || (idx_w > 6'd30) ||
                              (idx_w[0] == 1'b1)) begin
                            err_vld  = 1'b1;
                            err_rule = DLC07;
                          end
                        end else if ((mn_w == MN_PAND) || (mn_w == MN_POR) ||
                                     (mn_w == MN_PXOR) || (mn_w == MN_PNOT) ||
                                     (mn_w == MN_PMOV)) begin
                          // DLC-08 predicate-logic destination p1..p31
                          if (idx_w == 6'd0) begin
                            err_vld  = 1'b1;
                            err_rule = DLC08;
                          end
                        end
                      end
                      if (!err_vld) begin
                        op_cat[opnd_n]  = CAT_PRED;
                        op_idx[opnd_n]  = idx_w;
                        op_imm[opnd_n]  = 64'h0;
                        op_immw[opnd_n] = 2'd0;
                        opnd_n = opnd_n + 1;
                      end
                    end else if (cat_w == CAT_GPR) begin
                      op_cat[opnd_n]  = CAT_GPR;
                      op_idx[opnd_n]  = idx_w;
                      op_imm[opnd_n]  = 64'h0;
                      op_immw[opnd_n] = 2'd0;
                      opnd_n = opnd_n + 1;
                    end else begin
                      // CAT_TEMP (only remaining legal category)
                      op_cat[opnd_n]  = CAT_TEMP;
                      op_idx[opnd_n]  = idx_w;
                      op_imm[opnd_n]  = 64'h0;
                      op_immw[opnd_n] = 2'd0;
                      opnd_n = opnd_n + 1;
                    end
                  end
                end
              end

              // Emit candidate COR for this real O op (dropped if any error).
              if (!err_vld) begin
                cur_rec          = 269'd0;
                cur_rec[1:0]     = 2'b00;
                cur_rec[9:2]     = opcode_w;
                cur_rec[13:10]   = 4'd0;
                cur_rec[15:14]   = 2'd0;
                cur_rec[19:16]   = op_cnt;
                cur_rec[20]      = guard_vld_q;
                cur_rec[25:21]   = guard_pred_q;
                cur_rec[26]      = be_q;
                cur_rec[28:27]   = ord_q;
                cur_rec[103:29]  = {op_imm[0], op_immw[0], op_idx[0], op_cat[0]};
                cur_rec[178:104] = {op_imm[1], op_immw[1], op_idx[1], op_cat[1]};
                cur_rec[253:179] = {op_imm[2], op_immw[2], op_idx[2], op_cat[2]};
                cur_rec[258:254] = aux_pq_q;
                cur_rec[263:259] = aux_cout_q;
                cur_rec[268:264] = aux_cin_q;
                dec_cor[op_cnt]  = cur_rec;
                dec_cor_slot[op_cnt] = si[3:0];
                mn_w = nwisa_op_mnemonic_id(opcode_w);
                dec_cor_cf[op_cnt]   = (mn_w == MN_JMP) ||
                                       (mn_w == MN_CALL) ||
                                       (mn_w == MN_RET);
                dec_cor_trap[op_cnt] = (mn_w == MN_SYSCALL) ||
                                       (mn_w == MN_EBREAK);
                dec_slot_real[si] = 1'b1;
                op_cnt = op_cnt + 4'd1;
              end
            end
          end else if (m1_kind[si] == SLOT_D) begin
            // D slot: H0 (bits[31:16]) then H1 (bits[15:0]).
            for (hi_i = 0; hi_i < 2; hi_i = hi_i + 1) begin
              if (!err_vld) begin
                if (hi_i == 0) begin
                  half_w = m1_word[si][31:16];
                end else begin
                  half_w = m1_word[si][15:0];
                end
                dop_w    = half_w[15:12];
                dA_w     = half_w[11:9];
                dB_w     = half_w[8:6];
                dC_w     = half_w[5:3];
                dflags_w = half_w[2:0];

                if (dop_w == `NWISA_D_SENTINEL_OPCODE) begin
                  // DLC-17 D sentinel fields must be zero.
                  if ((dA_w != 3'd0) || (dB_w != 3'd0) ||
                      (dC_w != 3'd0) || (dflags_w != 3'd0)) begin
                    err_vld  = 1'b1;
                    err_rule = DLC17;
                  end
                end else if (dop_w >= 4'd10) begin
                  // DLC-14 reserved D opcode 10..15.
                  err_vld  = 1'b1;
                  err_rule = DLC14;
                end else begin
                  bimm_w  = dflags_w[1];
                  cimm_w  = dflags_w[0];
                  dsize_w = dflags_w[2];
                  // D operand field range checks are tautological for the
                  // 3-bit A/B/C fields (0..7 within r0..7 / imm 0..7); kept
                  // structurally equivalent to decoder.py.
                  if (dop_w == DFUNC_NOT) begin
                    // DLC-14 D not must have C=0 and C_imm=0.
                    if ((dC_w != 3'd0) || (cimm_w != 1'b0)) begin
                      err_vld  = 1'b1;
                      err_rule = DLC14;
                    end
                  end
                  if (!err_vld) begin
                    cur_rec        = 269'd0;
                    cur_rec[1:0]   = 2'b01;
                    cur_rec[9:2]   = 8'd0;
                    cur_rec[13:10] = dop_w;
                    cur_rec[15:14] = {1'b0, dsize_w};
                    cur_rec[19:16] = op_cnt;
                    // opnd0: dst GPR A
                    cur_rec[103:29] = {64'h0, 2'd0, {3'b000, dA_w}, 3'd0};
                    // opnd1: B GPR or unsigned SIMM 0..7
                    if (bimm_w) begin
                      cur_rec[178:104] = {{61{1'b0}}, dB_w, 2'd1, 6'd0, 3'd3};
                    end else begin
                      cur_rec[178:104] = {64'h0, 2'd0, {3'b000, dB_w}, 3'd0};
                    end
                    // opnd2: absent for `not`, else C GPR / SIMM
                    if (dop_w == DFUNC_NOT) begin
                      cur_rec[253:179] = 75'd0;
                    end else if (cimm_w) begin
                      cur_rec[253:179] = {{61{1'b0}}, dC_w, 2'd1, 6'd0, 3'd3};
                    end else begin
                      cur_rec[253:179] = {64'h0, 2'd0, {3'b000, dC_w}, 3'd0};
                    end
                    dec_cor[op_cnt]      = cur_rec;
                    dec_cor_slot[op_cnt] = si[3:0];
                    dec_cor_cf[op_cnt]   = 1'b0;
                    dec_cor_trap[op_cnt] = 1'b0;
                    dec_slot_real[si]    = 1'b1;
                    op_cnt = op_cnt + 4'd1;
                  end
                end
              end
            end
          end
        end
      end

      // ---- Post-scan global checks (decoder.py order) ----
      // Trailing unused X bytes must be zero (DLC-13).
      for (xi = 0; xi < 8; xi = xi + 1) begin
        if (!err_vld) begin
          if ((xi >= {27'd0, m1_total_aux}) && (xi < {26'd0, x_cap_w}) && (m1_x[xi] != 8'h00)) begin
            err_vld  = 1'b1;
            err_rule = DLC13;
          end
        end
      end
      // Unreferenced L slots must be zero (DLC-13).
      for (li = 0; li < 8; li = li + 1) begin
        if (!err_vld) begin
          if ((li < nL_w) && (dec_l_role[li] == 3'd0) &&
              (m1_l[li] != 32'h0000_0000)) begin
            err_vld  = 1'b1;
            err_rule = DLC13;
          end
        end
      end

      // DLC-22 nonempty real-op bundle; compute last_op_slot.
      if (!err_vld) begin
        any_real_w  = 1'b0;
        last_slot_w = 4'd0;
        for (si = 0; si < 15; si = si + 1) begin
          if (si < payload_slots_w) begin
            if (dec_slot_real[si]) begin
              any_real_w  = 1'b1;
              last_slot_w = si[3:0];
            end
          end
        end
        if (!any_real_w) begin
          err_vld  = 1'b1;
          err_rule = DLC22;
        end
      end

      // DLC-12 grp_mask validation (ascending j = 0..14).
      if (!err_vld) begin
        for (gi = 0; gi < 15; gi = gi + 1) begin
          if (!err_vld && grp_mask_w[gi]) begin
            if (gi >= {28'd0, payload_slots_w}) begin
              err_vld  = 1'b1;
              err_rule = DLC12;
            end else if (!(((m1_kind[gi] == SLOT_O) ||
                            (m1_kind[gi] == SLOT_D)) && dec_slot_real[gi])) begin
              err_vld  = 1'b1;
              err_rule = DLC12;
            end else if (gi == {28'd0, last_slot_w}) begin
              err_vld  = 1'b1;
              err_rule = DLC12;
            end else if (gi > {28'd0, last_slot_w}) begin
              err_vld  = 1'b1;
              err_rule = DLC12;
            end
          end
        end
      end

      // DLC-21 CF/trap placement over real ops and groups.
      if (!err_vld) begin
        cf_count_w   = 4'd0;
        trap_count_w = 4'd0;
        cf_slot_w    = 4'd0;
        total_bits_w = 5'd0;
        for (gi = 0; gi < 15; gi = gi + 1) begin
          if (grp_mask_w[gi]) begin
            total_bits_w = total_bits_w + 5'd1;
          end
        end
        for (oi = 0; oi < 13; oi = oi + 1) begin
          if (oi < {28'd0, op_cnt}) begin
            if (dec_cor_cf[oi]) begin
              cf_count_w = cf_count_w + 4'd1;
              cf_slot_w  = dec_cor_slot[oi];
            end
            if (dec_cor_trap[oi]) begin
              trap_count_w = trap_count_w + 4'd1;
            end
          end
        end
        if (cf_count_w > 4'd1) begin
          err_vld  = 1'b1;
          err_rule = DLC21;
        end else if (!err_vld && (cf_count_w == 4'd1)) begin
          cf_group_w = 5'd0;
          for (gi = 0; gi < 15; gi = gi + 1) begin
            if ((gi < {28'd0, cf_slot_w}) && grp_mask_w[gi]) begin
              cf_group_w = cf_group_w + 5'd1;
            end
          end
          if (cf_group_w != total_bits_w) begin
            err_vld  = 1'b1;
            err_rule = DLC21;
          end
        end
        if (!err_vld && (trap_count_w > 4'd1)) begin
          err_vld  = 1'b1;
          err_rule = DLC21;
        end
      end
    end

    // DBR assembly: illegal placeholder vs accepted record.
    if (err_vld) begin
      r_illegal        = 1'b1;
      r_dlc_rule       = err_rule;
      r_len_bytes      = (err_rule == DLC01) ? 7'd0 : m1_len;
      r_real_op_count  = 4'd0;
      r_cor            = {13*269{1'b0}};
    end else begin
      r_illegal        = 1'b0;
      r_dlc_rule       = 5'd0;
      r_len_bytes      = m1_len;
      r_real_op_count  = op_cnt;
      r_cor            = {13*269{1'b0}};
      for (oi = 0; oi < 13; oi = oi + 1) begin
        if (oi < {28'd0, op_cnt}) begin
          r_cor[oi*269 +: 269] = dec_cor[oi];
        end
      end
    end
  end
end

// ---- pipeline registers (3-stage elastic: s0 -> m1 -> out) ----
always @(posedge clk or negedge cpurst_b) begin
  if (!cpurst_b) begin
    s0_valid      <= 1'b0;
    s0_data_r     <= 512'd0;
    s0_len_r      <= 7'd0;
    s0_pc_r       <= {PC_W{1'b0}};
    s0_exc_vld_r  <= 1'b0;
    s0_exc_vec_r  <= 5'd0;
    m1_valid      <= 1'b0;
    m1_pc         <= {PC_W{1'b0}};
    m1_len        <= 7'd0;
    m1_exc_vld    <= 1'b0;
    m1_exc_vec    <= 5'd0;
    m1_fmt        <= 6'd0;
    m1_grp_mask   <= 15'd0;
    m1_reserved   <= 11'd0;
    m1_payload_slots <= 4'd0;
    m1_nL         <= 4'd0;
    m1_xcap       <= 6'd0;
    m1_total_aux  <= 5'd0;
    out_valid     <= 1'b0;
    out_pc        <= {PC_W{1'b0}};
    out_len       <= 7'd0;
    out_fmt       <= 6'd0;
    out_illegal   <= 1'b0;
    out_dlc_rule  <= 5'd0;
    out_exc_vld   <= 1'b0;
    out_exc_class <= 6'd0;
    out_real_op_count <= 4'd0;
    out_cor       <= {13*269{1'b0}};
  end else if (flush) begin
    // C8: atomic clear of all pipeline stage valids and output valid.
    s0_valid  <= 1'b0;
    m1_valid  <= 1'b0;
    out_valid <= 1'b0;
  end else begin
    // Stage 2 -> output: m1 decoded result to DBR output register.
    if (out_can_load) begin
      if (m1_valid) begin
        out_valid        <= 1'b1;
        out_pc           <= r_bundle_pc;
        out_len          <= r_len_bytes;
        out_fmt          <= r_fmt;
        out_illegal      <= r_illegal;
        out_dlc_rule     <= r_dlc_rule;
        out_exc_vld      <= r_fetch_exc_vld;
        out_exc_class    <= r_fetch_exc_class;
        out_real_op_count<= r_real_op_count;
        out_cor          <= r_cor;
      end else begin
        out_valid <= 1'b0;
      end
    end
    // Stage 1 -> m1: extracted bundle + X-aux prefix/mux to pipeline reg.
    if (m1_can_load) begin
      if (s0_valid) begin
        m1_valid         <= 1'b1;
        m1_pc            <= s0_pc_r;
        m1_len           <= s0_len_r;
        m1_exc_vld       <= s0_exc_vld_r;
        m1_exc_vec       <= s0_exc_vec_r;
        m1_fmt           <= e_fmt;
        m1_grp_mask      <= e_grp_mask;
        m1_reserved      <= e_reserved;
        m1_payload_slots <= e_payload;
        m1_nL            <= e_nl;
        m1_xcap          <= e_xcap;
        m1_total_aux     <= e_total_aux;
        for (eri = 0; eri < 15; eri = eri + 1) begin
          m1_word[eri]   <= e_word[eri];
          m1_kind[eri]   <= e_kind[eri];
          m1_aux_b0[eri] <= e_aux_b0[eri];
          m1_aux_b1[eri] <= e_aux_b1[eri];
          m1_aux_ovf[eri]<= e_aux_ovf[eri];
        end
        for (eri = 0; eri < 8; eri = eri + 1) begin
          m1_x[eri] <= e_x[eri];
          m1_l[eri] <= e_l[eri];
        end
      end else begin
        m1_valid <= 1'b0;
      end
    end
    // Stage 0: BFI frame input capture.
    if (in_accept) begin
      s0_valid     <= 1'b1;
      s0_data_r    <= bf_data;
      s0_len_r     <= bf_len_bytes;
      s0_pc_r      <= bf_pc;
      s0_exc_vld_r <= bf_fetch_exc_vld;
      s0_exc_vec_r <= bf_fetch_exc_vec;
    end else if (m1_can_load && s0_valid) begin
      s0_valid <= 1'b0;
    end
  end
end

endmodule
