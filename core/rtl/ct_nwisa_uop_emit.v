// ============================================================================
// ct_nwisa_uop_emit.v -- NWISA DBQ + expansion + 4-slot egress packer (D4)
// ============================================================================
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md section 5 (DBQ + emission,
// C1-C14), section 7 (expansion), decision ADJ 2.1.  All outputs are
// registered; DBQ storage + mapper are a register boundary between the D3
// decoder and egress packet mux (C14 / section 5.5).
//
// Structure
//   * DBQ: FIFO of complete DBRs, dual ledger: 8 record entries and 32
//     canonical op slots (contract R2-S5 lower bounds >=6 records / >=30 op
//     slots; placeholder macro counts 1 record / 0 canonical op slots).
//   * Expansion: the DBQ head DBR is mapped combinationally by
//     ct_nwisa_uop_map and registered into an expansion window (full bundle
//     N, macro_t, uops) only after the isa_meta_ref allocator grants a ref
//     (request/grant seam; Pass 4 owns the allocator/table).  N>64 is
//     rejected with assertion/monitor (impossible by the 7.15 ceiling).
//   * Uop queue: 8-entry program-order queue fed from the expansion window.
//     It lets a 4-slot packet contain tail of bundle A + head of bundle B
//     (and consecutive small bundles), satisfying C3/C4.
//   * Packet builder/egress register: fills slots 0..k-1 contiguously,
//     copies per-slot macro_t (C5), sets dense group_seq/first/last from the
//     mapper, and assigns packet-scoped macro_ref (new bundle where
//     first=1 after slot 0).  Stall holds the registered packet stable (C7);
//     flush gates pkt_valid=0 same cycle and atomically clears all state
//     (C8); flush has priority over stall.
//   * Monitors (C13): occupancy, packets, straddles, uops, flush clears,
//     violations, N>64 count.
// ============================================================================
`ifndef UISA_NWISA_PROFILE
`define UISA_NWISA_PROFILE
`endif
`include "uisa_defs.v"

module ct_nwisa_uop_emit #(
  parameter PC_W = 40
)(
  input                     clk,
  input                     cpurst_b,
  input                     flush,

  // ---- DBR input (from D3 decode core, atomic complete record) ----
  input                     dbr_valid,
  output                    dbr_ready,
  input  [PC_W-1:0]         dbr_bundle_pc,
  input  [6:0]              dbr_len_bytes,
  input  [5:0]              dbr_fmt,
  input                     dbr_illegal,
  input  [4:0]              dbr_dlc_rule,
  input                     dbr_fetch_exc_vld,
  input  [5:0]              dbr_fetch_exc_class,
  input  [3:0]              dbr_real_op_count,
  input  [13*269-1:0]       dbr_cor,

  // ---- isa_meta_ref allocation-request seam (Pass 4 allocator stub) ----
  output                    meta_alloc_req,
  input                     meta_alloc_gnt,
  input  [7:0]              meta_alloc_ref,

  // ---- 4-slot egress packet (registered, C4/C5/C6/C7/C8) ----
  output                    pkt_valid,
  input                     pkt_ready,
  output [3:0]              pkt_slot_vld,
  output [4*202-1:0]        pkt_luop,
  output [4*49-1:0]         pkt_macro_t,
  output [4*4-1:0]          pkt_macro_ref,

  // ---- Pass 3 additive macro meta write tap (contract 4.2) ----
  // Valid the cycle the DBQ head is consumed into expansion (load_cond):
  // meta_wr_en == load_cond (already qualified by meta_alloc_gnt), valid on
  // the same rising edge MMT[meta_wr_ref] is written, before the first uop
  // of this macro can be emitted on the egress packet (next cycle).
  output                    meta_wr_en,
  output [7:0]              meta_wr_ref,
  output [PC_W-1:0]         meta_bundle_pc,
  output [6:0]              meta_bundle_len,
  output [5:0]              meta_fmt,
  output [3:0]              meta_cf_kind,
  output                    meta_trap_present,

  // ---- observability / assertion counters (C13, no DCE) ----
  output reg [3:0]          mon_dbq_records,
  output reg [6:0]          mon_dbq_ops,
  output reg [15:0]         mon_packets,
  output reg [15:0]         mon_straddles,
  output reg [15:0]         mon_uops,
  output reg [15:0]         mon_flush_clears,
  output reg [15:0]         mon_violations,
  output reg [15:0]         mon_n_gt64
);

localparam COR_W = 13*269;
localparam DBR_W = PC_W + 30 + COR_W;
localparam [3:0] REC_CAP = 4'd8;
localparam [6:0] OP_CAP  = 7'd32;
localparam [3:0] Q_DEPTH = 4'd8;

// DBR packed offsets (LSB-first)
localparam D_PC_LO  = 0;
localparam D_LEN_LO = PC_W;
localparam D_FMT_LO = PC_W + 7;
localparam D_ILL_LO = PC_W + 13;
localparam D_DLC_LO = PC_W + 14;
localparam D_EXV_LO = PC_W + 19;
localparam D_EXC_LO = PC_W + 20;
localparam D_ROC_LO = PC_W + 26;
localparam D_COR_LO = PC_W + 30;

// ---- DBQ storage ---------------------------------------------------------
reg [DBR_W-1:0] dbq_mem [0:7];
reg [2:0]       dbq_head;
reg [2:0]       dbq_tail;
reg [3:0]       dbq_count;
reg [6:0]       dbq_op_used;

wire [DBR_W-1:0] dbr_in_packed = {
  dbr_cor, dbr_real_op_count, dbr_fetch_exc_class, dbr_fetch_exc_vld,
  dbr_dlc_rule, dbr_illegal, dbr_fmt, dbr_len_bytes, dbr_bundle_pc
};

reg [DBR_W-1:0] head_rec;
reg [PC_W-1:0]  head_pc;
reg [6:0]       head_len;
reg [5:0]       head_fmt;
reg             head_illegal;
reg [4:0]       head_dlc_rule;
reg             head_exv;
reg [5:0]       head_exc;
reg [3:0]       head_roc;
reg [COR_W-1:0] head_cor;

always @* begin
  head_rec = dbq_mem[dbq_head];
  head_pc = head_rec[D_PC_LO +: PC_W];
  head_len = head_rec[D_LEN_LO +: 7];
  head_fmt = head_rec[D_FMT_LO +: 6];
  head_illegal = head_rec[D_ILL_LO];
  head_dlc_rule = head_rec[D_DLC_LO +: 5];
  head_exv = head_rec[D_EXV_LO];
  head_exc = head_rec[D_EXC_LO +: 6];
  head_roc = head_rec[D_ROC_LO +: 4];
  head_cor = head_rec[D_COR_LO +: COR_W];
end

wire [6:0] add_ops = dbr_illegal ? 7'd0 : {3'd0, dbr_real_op_count};
wire [6:0] head_ops = head_illegal ? 7'd0 : {3'd0, head_roc};
wire [7:0] op_ledger_next = {1'b0, dbq_op_used} + {1'b0, add_ops};

wire dbq_space = (dbq_count < REC_CAP) &&
                 (op_ledger_next <= {1'b0, OP_CAP});
assign dbr_ready = (~flush) & dbq_space;
wire dbq_push = dbr_valid & dbr_ready;

// ---- mapper instance on DBQ head ----------------------------------------
wire [48:0]       m_macro_t;
wire [64*202-1:0] m_uops_flat;
wire [6:0]        m_n_pieces;
wire [5:0]        m_n_scratch;
wire              m_n_gt64;
wire              m_trap_present;

ct_nwisa_uop_map u_map (
  .len_bytes      (head_len),
  .illegal        (head_illegal),
  .fetch_exc_vld  (head_exv),
  .fetch_exc_class(head_exc),
  .real_op_count  (head_roc),
  .dbr_cor        (head_cor),
  .isa_meta_ref   (meta_alloc_ref),
  .macro_ref      (4'd0),
  .macro_t        (m_macro_t),
  .uops_flat      (m_uops_flat),
  .n_pieces       (m_n_pieces),
  .n_scratch      (m_n_scratch),
  .n_gt64         (m_n_gt64),
  .trap_present   (m_trap_present)
);

wire _unused_map = &{m_n_scratch, head_dlc_rule};

// ---- expansion window ----------------------------------------------------
reg              exp_valid;
reg [6:0]        exp_n;
reg [6:0]        exp_pos;
reg [48:0]       exp_macro;
reg [64*202-1:0] exp_uops;

wire [6:0] exp_rem = exp_valid ? (exp_n - exp_pos) : 7'd0;

// meta allocation request: before first uop emission of the next bundle.
assign meta_alloc_req = (~flush) & (exp_rem == 7'd0) & (dbq_count != 4'd0);
wire load_cond = (~flush) & (exp_rem == 7'd0) & (dbq_count != 4'd0) &
                 meta_alloc_gnt & (~m_n_gt64);

// ---- uop queue (8 entries, program order) --------------------------------
reg [Q_DEPTH*202-1:0] q_uops;
reg [Q_DEPTH*49-1:0]  q_macros;
reg [3:0]             q_count;

// ---- registered egress packet --------------------------------------------
reg                    out_valid;
reg [3:0]              out_slot_vld;
reg [4*202-1:0]        out_luop;
reg [4*49-1:0]         out_macro;
reg [4*4-1:0]          out_mref;

wire out_can_load = (~out_valid) | pkt_ready;

// packet pop / queue push combinational decisions
reg [3:0] pop_n;
always @* begin
  pop_n = 4'd0;
  if (~flush && out_can_load && q_count != 4'd0 &&
      ((q_count >= 4'd4) ||
       ((exp_rem == 7'd0) && (dbq_count == 4'd0)))) begin
    pop_n = (q_count >= 4'd4) ? 4'd4 : q_count;
  end
end

reg [3:0] push_n;
reg [6:0] q_free7;
reg [6:0] push_lim7;
always @* begin
  q_free7 = 7'd8 - {3'd0, q_count} + {3'd0, pop_n};
  push_lim7 = (exp_rem < q_free7) ? exp_rem : q_free7;
  if (push_lim7 > 7'd4) push_lim7 = 7'd4;
  push_n = (flush ? 4'd0 : push_lim7[3:0]);
end

// queue next-state (shift out pop_n, append push_n from expansion window)
reg [Q_DEPTH*202-1:0] q_uops_n;
reg [Q_DEPTH*49-1:0]  q_macros_n;
reg [3:0]             q_count_n;
integer qi;
integer qsrc;
integer expsrc;
always @* begin
  q_uops_n = {Q_DEPTH*202{1'b0}};
  q_macros_n = {Q_DEPTH*49{1'b0}};
  q_count_n = q_count - pop_n + push_n;
  qsrc = 0;
  expsrc = 0;
  for (qi = 0; qi < 8; qi = qi + 1) begin
    qsrc = qi + {28'd0, pop_n};
    if (qsrc < {28'd0, q_count}) begin
      q_uops_n[qi*202 +: 202] = q_uops[qsrc*202 +: 202];
      q_macros_n[qi*49 +: 49] = q_macros[qsrc*49 +: 49];
    end
  end
  for (qi = 0; qi < 4; qi = qi + 1) begin
    if (qi < {28'd0, push_n}) begin
      qsrc = {28'd0, q_count} - {28'd0, pop_n} + qi;
      expsrc = {25'd0, exp_pos} + qi;
      q_uops_n[qsrc*202 +: 202] =
        exp_uops[expsrc*202 +: 202];
      q_macros_n[qsrc*49 +: 49] = exp_macro;
    end
  end
end

// packet build from queue head (packet-scoped macro_ref by bundle boundary)
reg [4*202-1:0] pkt_luop_n;
reg [4*49-1:0]  pkt_macro_n;
reg [4*4-1:0]   pkt_mref_n;
reg [3:0]       pkt_vld_n;
reg             straddle_n;
reg [3:0]       refc;
reg [201:0]     uu;
integer pj;
always @* begin
  pkt_luop_n = {4*202{1'b0}};
  pkt_macro_n = {4*49{1'b0}};
  pkt_mref_n = {4*4{1'b0}};
  pkt_vld_n = 4'd0;
  straddle_n = 1'b0;
  refc = 4'd0;
  uu = 202'd0;
  for (pj = 0; pj < 4; pj = pj + 1) begin
    if (pj < {28'd0, pop_n}) begin
      uu = q_uops[pj*202 +: 202];
      if ((pj > 0) && uu[`UISA_LUOP_FIRST_HI]) begin
        refc = refc + 4'd1;
        straddle_n = 1'b1;
      end
      pkt_vld_n[pj] = 1'b1;
      pkt_mref_n[pj*4 +: 4] = refc;
      uu[`UISA_LUOP_MACRO_REF] = refc;
      pkt_luop_n[pj*202 +: 202] = uu;
      pkt_macro_n[pj*49 +: 49] = q_macros[pj*49 +: 49];
    end
  end
end

// ---- Pass 3 macro meta write tap (contract 4.2) ----
assign meta_wr_en       = load_cond;
assign meta_wr_ref      = meta_alloc_ref;
assign meta_bundle_pc   = head_pc;
assign meta_bundle_len  = head_len;
assign meta_fmt         = head_fmt;
assign meta_cf_kind     = m_macro_t[`UISA_MACRO_CONTROL_FLOW_KIND];
assign meta_trap_present= m_trap_present;

assign pkt_valid    = out_valid & (~flush);
assign pkt_slot_vld = out_slot_vld;
assign pkt_luop     = out_luop;
assign pkt_macro_t  = out_macro;
assign pkt_macro_ref = out_mref;

// ---- sequential state ----------------------------------------------------
integer si;
always @(posedge clk) begin
  if (!cpurst_b) begin
    dbq_head <= 3'd0;
    dbq_tail <= 3'd0;
    dbq_count <= 4'd0;
    dbq_op_used <= 7'd0;
    exp_valid <= 1'b0;
    exp_n <= 7'd0;
    exp_pos <= 7'd0;
    exp_macro <= 49'd0;
    for (si = 0; si < 64; si = si + 1)
      exp_uops[si*202 +: 202] <= 202'd0;
    q_uops <= {Q_DEPTH*202{1'b0}};
    q_macros <= {Q_DEPTH*49{1'b0}};
    q_count <= 4'd0;
    out_valid <= 1'b0;
    out_slot_vld <= 4'd0;
    out_luop <= {4*202{1'b0}};
    out_macro <= {4*49{1'b0}};
    out_mref <= {4*4{1'b0}};
    mon_dbq_records <= 4'd0;
    mon_dbq_ops <= 7'd0;
    mon_packets <= 16'd0;
    mon_straddles <= 16'd0;
    mon_uops <= 16'd0;
    mon_flush_clears <= 16'd0;
    mon_violations <= 16'd0;
    mon_n_gt64 <= 16'd0;
    for (si = 0; si < 8; si = si + 1)
      dbq_mem[si] <= {DBR_W{1'b0}};
  end else if (flush) begin
    dbq_head <= 3'd0;
    dbq_tail <= 3'd0;
    dbq_count <= 4'd0;
    dbq_op_used <= 7'd0;
    exp_valid <= 1'b0;
    exp_n <= 7'd0;
    exp_pos <= 7'd0;
    for (si = 0; si < 64; si = si + 1)
      exp_uops[si*202 +: 202] <= 202'd0;
    q_uops <= {Q_DEPTH*202{1'b0}};
    q_macros <= {Q_DEPTH*49{1'b0}};
    q_count <= 4'd0;
    out_valid <= 1'b0;
    out_slot_vld <= 4'd0;
    out_luop <= {4*202{1'b0}};
    out_macro <= {4*49{1'b0}};
    out_mref <= {4*4{1'b0}};
    if (out_valid || (q_count != 4'd0) || (dbq_count != 4'd0) ||
        (exp_valid && (exp_rem != 7'd0)))
      mon_flush_clears <= mon_flush_clears + 16'd1;
    mon_dbq_records <= 4'd0;
    mon_dbq_ops <= 7'd0;
  end else begin
    // ---- DBQ push / pop ------------------------------------------------
    if (dbq_push) begin
      dbq_mem[dbq_tail] <= dbr_in_packed;
      dbq_tail <= dbq_tail + 3'd1;
    end
    if (load_cond)
      dbq_head <= dbq_head + 3'd1;
    dbq_count <= dbq_count + (dbq_push ? 4'd1 : 4'd0) -
                 (load_cond ? 4'd1 : 4'd0);
    dbq_op_used <= dbq_op_used + (dbq_push ? add_ops : 7'd0) -
                   (load_cond ? head_ops : 7'd0);
    mon_dbq_records <= dbq_count + (dbq_push ? 4'd1 : 4'd0) -
                       (load_cond ? 4'd1 : 4'd0);
    mon_dbq_ops <= dbq_op_used + (dbq_push ? add_ops : 7'd0) -
                   (load_cond ? head_ops : 7'd0);

    // N>64 rejection (assertion counter; must stay zero by 7.15 ceiling)
    if ((~flush) && (exp_rem == 7'd0) && (dbq_count != 4'd0) &&
        meta_alloc_gnt && m_n_gt64) begin
      mon_n_gt64 <= mon_n_gt64 + 16'd1;
      mon_violations <= mon_violations + 16'd1;
    end

    // ---- expansion window ----------------------------------------------
    if (load_cond) begin
      exp_valid <= 1'b1;
      exp_n <= m_n_pieces;
      exp_pos <= 7'd0;
      exp_macro <= m_macro_t;
      exp_uops <= m_uops_flat;
    end else if (exp_valid && (push_n != 4'd0)) begin
      exp_pos <= exp_pos + {3'd0, push_n};
      if ((exp_pos + {3'd0, push_n}) >= exp_n)
        exp_valid <= 1'b0;
    end else if (exp_valid && (exp_pos >= exp_n)) begin
      exp_valid <= 1'b0;
    end

    // ---- queue ---------------------------------------------------------
    q_uops <= q_uops_n;
    q_macros <= q_macros_n;
    q_count <= q_count_n;

    // ---- registered egress packet -------------------------------------
    if (out_can_load) begin
      if (pop_n != 4'd0) begin
        out_valid <= 1'b1;
        out_slot_vld <= pkt_vld_n;
        out_luop <= pkt_luop_n;
        out_macro <= pkt_macro_n;
        out_mref <= pkt_mref_n;
      end else begin
        out_valid <= 1'b0;
        out_slot_vld <= 4'd0;
        out_luop <= {4*202{1'b0}};
        out_macro <= {4*49{1'b0}};
        out_mref <= {4*4{1'b0}};
      end
    end
    if (pop_n != 4'd0) begin
      mon_packets <= mon_packets + 16'd1;
      mon_uops <= mon_uops + {12'd0, pop_n};
      if (straddle_n)
        mon_straddles <= mon_straddles + 16'd1;
    end
  end
end

endmodule
