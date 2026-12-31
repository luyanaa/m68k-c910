// ============================================================================
// ct_nwisa_pcf_create_adapter.v -- NWISA pcfifo create / ref->pcfifo map
//                                  integration adapter (P3-C top, P3-D pcfifo)
// ============================================================================
// Contract: P3-CONTRACT v1.1 section 6.3-1 (CF macro pcfifo entry creation/id
// allocation at macro formation/egress before first uop emission; pcfifo_id
// final at ID->IR sideband write and == pcfifo create_idx; <=2 creates/cycle;
// create_ready backpressure no drop/duplicate; non-CF macros take no entry),
// section 5.1/5.2 (per-uop sideband pcfifo_vld/id, BJU pcfifo read, pop).
//
// Sits at the D4 egress -> ID boundary/BIQ view integration seam:
//   * observes D4 4-slot egress packet (pkt_valid/slot_vld/luop/macro_t);
//   * identifies CF macro first slots (first==1 && cf_kind!=SEQ) and issues
//     up to 2 pcfifo create requests per cycle; holds packet (pkt_ready=0)
//     until every CF first slot in the packet has been allocated an index;
//   * builds the frozen 91-bit static record (PC_W+51) from macro_t + first
//     uop guard fields + bundle_pc captured from the D4 meta write tap;
//   * outputs per-slot pcfifo_vld/id (aligned to the 4 egress slots; macro
//     continuation slots inherit the active macro id, across packets too);
//   * maintains the isa_meta_ref -> pcfifo_id map used by the BJU read side
//     (nWISA_biq_view.isa_meta_ref lookup) and clears it on flush/release.
//
// Best-reading registration (P3-C report addendum):
//   * "macro formation/egress" is taken at the D4 egress packet boundary;
//     create occurs before the packet is handed to the ID/IR boundary, so the
//     first uop never leaves D4 before its pcfifo entry exists and the pcfifo
//     id in the ID->IR sideband is already the final create_idx value.
//   * pcfifo static record guard_vld/guard_pred are the normalized D4 first
//     uop guard fields (same expression as ct_nwisa_biq_view); bht_pred and
//     chk_idx are 0 in Pass 3 (prediction stub).
// ============================================================================
module ct_nwisa_pcf_create_adapter #(
  parameter PC_W      = 40,
  parameter REF_W     = 8,
  parameter MMT_DEPTH = 64,
  parameter STATIC_W  = PC_W + 51
)(
  input                        clk,
  input                        cpurst_b,
  input                        flush,

  // ---- D4 meta write tap (bundle_pc by isa_meta_ref) ----
  input                        meta_wr_en,
  input  [REF_W-1:0]           meta_wr_ref,
  input  [PC_W-1:0]            meta_bundle_pc,

  // ---- MMT normal release refs (clear ref->pcfifo map) ----
  input  [2:0]                 rel_en,
  input  [REF_W-1:0]           rel_ref0,
  input  [REF_W-1:0]           rel_ref1,
  input  [REF_W-1:0]           rel_ref2,

  // ---- D4 egress packet ----
  input                        pkt_valid,
  output                       pkt_ready,
  input  [3:0]                 pkt_slot_vld,
  input  [4*202-1:0]           pkt_luop,
  input  [4*49-1:0]            pkt_macro_t,

  // ---- pcfifo create ports (frozen module port semantics) ----
  output [1:0]                 pcf_create_vld,
  input  [1:0]                 pcf_create_ready,
  output [2*STATIC_W-1:0]      pcf_create_data,
  input  [9:0]                 pcf_create_idx,
  input  [1:0]                 pcf_create_idx_vld,

  // ---- per-slot sideband pcfifo vld/id (slot s at [s*5 +: 5]) ----
  output [3:0]                 sb_pcfifo_vld,
  output [4*5-1:0]             sb_pcfifo_id,

  // ---- BJU pcfifo id lookup by isa_meta_ref ----
  input  [REF_W-1:0]           bju_ref,
  output                       bju_pcfifo_vld,
  output [4:0]                 bju_pcfifo_id
);

localparam IDX_W = (MMT_DEPTH <= 2) ? 1 : $clog2(MMT_DEPTH);
localparam [IDX_W-1:0] IDX_ONE = 1;
localparam [8:0] DEPTH9 = MMT_DEPTH[8:0];

function ref_ok;
  input [REF_W-1:0] r;
  begin
    ref_ok = (({1'b0, r} - 9'd1) < DEPTH9);
  end
endfunction

// ---- state ----
reg [PC_W-1:0] pc_by_ref [0:MMT_DEPTH-1];
reg [MMT_DEPTH-1:0] ref2pcf_vld;
reg [4:0] ref2pcf_id [0:MMT_DEPTH-1];

reg [3:0] done_mask;
reg [4:0] slot_saved_id0, slot_saved_id1, slot_saved_id2, slot_saved_id3;
reg active_vld;
reg [4:0] active_id;

// ---- slot unpack ----
reg [201:0] lu_s [0:3];
reg [48:0]  mt_s [0:3];
integer ui;
always @* begin
  for (ui = 0; ui < 4; ui = ui + 1) begin
    lu_s[ui] = pkt_luop[ui*202 +: 202];
    mt_s[ui] = pkt_macro_t[ui*49 +: 49];
  end
end

wire [3:0] slot_pkt_vld = pkt_valid ? pkt_slot_vld : 4'b0000;

reg [3:0] slot_first;
reg [3:0] slot_cf [0:3];
reg [7:0] slot_ref [0:3];
reg [6:0] slot_len [0:3];
reg [3:0] slot_gvld;
reg [4:0] slot_gpred [0:3];
integer si;
always @* begin
  for (si = 0; si < 4; si = si + 1) begin
    slot_first[si] = lu_s[si][180];
    slot_cf[si]    = mt_s[si][40:37];
    slot_ref[si]   = mt_s[si][48:41];
    slot_len[si]   = mt_s[si][21:15];
    slot_gvld[si]  = lu_s[si][194] & lu_s[si][83];
    slot_gpred[si] = lu_s[si][81:77];
  end
end

// bundle_pc per slot from the meta write tap map
reg [PC_W-1:0] slot_pc_v [0:3];
reg [IDX_W-1:0] ridx;
integer pj;
always @* begin
  for (pj = 0; pj < 4; pj = pj + 1) begin
    ridx = slot_ref[pj][IDX_W-1:0] - IDX_ONE;
    if ((({1'b0, slot_ref[pj]} - 9'd1) < DEPTH9))
      slot_pc_v[pj] = pc_by_ref[ridx];
    else
      slot_pc_v[pj] = {PC_W{1'b0}};
  end
end

// ---- pending create selection (up to 2 per cycle, low slot first) ----
reg [3:0] need_mask;
reg sel0_found, sel1_found;
reg [1:0] sel0, sel1;
integer pi;
always @* begin
  need_mask = 4'b0000;
  for (pi = 0; pi < 4; pi = pi + 1) begin
    need_mask[pi] = slot_pkt_vld[pi] & slot_first[pi] &
                    (slot_cf[pi] != 4'd0) & ~done_mask[pi];
  end
  sel0_found = 1'b0; sel1_found = 1'b0;
  sel0 = 2'd0; sel1 = 2'd0;
  for (pi = 0; pi < 4; pi = pi + 1) begin
    if (need_mask[pi]) begin
      if (!sel0_found) begin
        sel0_found = 1'b1; sel0 = pi[1:0];
      end else if (!sel1_found) begin
        sel1_found = 1'b1; sel1 = pi[1:0];
      end
    end
  end
end

assign pcf_create_vld[0] = pkt_valid && (~flush) && sel0_found;
assign pcf_create_vld[1] = pkt_valid && (~flush) && sel1_found;

// static record: {ref, chk_idx=0, bht=0, gpred, gvld, cf_kind, len, pc}
reg [STATIC_W-1:0] rec0, rec1;
always @* begin
  rec0 = {slot_ref[sel0], 25'd0, 1'b0, slot_gpred[sel0],
          slot_gvld[sel0], slot_cf[sel0], slot_len[sel0], slot_pc_v[sel0]};
  rec1 = {slot_ref[sel1], 25'd0, 1'b0, slot_gpred[sel1],
          slot_gvld[sel1], slot_cf[sel1], slot_len[sel1], slot_pc_v[sel1]};
end
assign pcf_create_data = {rec1, rec0};

wire acc0 = pcf_create_vld[0] & pcf_create_ready[0] & pcf_create_idx_vld[0];
wire acc1 = pcf_create_vld[1] & pcf_create_ready[1] & pcf_create_idx_vld[1];

reg [3:0] done_now_mask;
always @* begin
  done_now_mask = done_mask;
  if (acc0) done_now_mask[sel0] = 1'b1;
  if (acc1) done_now_mask[sel1] = 1'b1;
end
wire all_created = ((need_mask & ~done_now_mask) == 4'b0000);
assign pkt_ready = all_created & (~flush);

// ---- per-slot sideband pcfifo resolution ----
reg [3:0] slot_res_vld;
reg [4:0] slot_res_id [0:3];
reg cur_vld;
reg [4:0] cur_id;
integer qi;
always @* begin
  cur_vld = active_vld;
  cur_id  = active_id;
  slot_res_vld = 4'b0000;
  for (qi = 0; qi < 4; qi = qi + 1) begin
    slot_res_id[qi] = 5'd0;
    if (slot_pkt_vld[qi]) begin
      if (slot_first[qi]) begin
        if (slot_cf[qi] != 4'd0) begin
          if (acc0 && (sel0 == qi[1:0])) begin
            cur_vld = 1'b1;
            cur_id  = pcf_create_idx[4:0];
          end else if (acc1 && (sel1 == qi[1:0])) begin
            cur_vld = 1'b1;
            cur_id  = pcf_create_idx[9:5];
          end else if (done_mask[qi]) begin
            cur_vld = 1'b1;
            case (qi)
              0: cur_id = slot_saved_id0;
              1: cur_id = slot_saved_id1;
              2: cur_id = slot_saved_id2;
              default: cur_id = slot_saved_id3;
            endcase
          end else begin
            cur_vld = 1'b0;
            cur_id  = 5'd0;
          end
        end else begin
          cur_vld = 1'b0;
          cur_id  = 5'd0;
        end
      end
    end
    if (slot_pkt_vld[qi]) begin
      slot_res_vld[qi] = cur_vld;
      slot_res_id[qi]  = cur_id;
    end else begin
      slot_res_vld[qi] = 1'b0;
      slot_res_id[qi]  = 5'd0;
    end
  end
end

assign sb_pcfifo_vld = slot_res_vld;
assign sb_pcfifo_id  = {slot_res_id[3], slot_res_id[2],
                        slot_res_id[1], slot_res_id[0]};

// ---- BJU ref -> pcfifo id lookup (combinational) ----
reg bju_vld_r;
reg [4:0] bju_id_r;
reg [IDX_W-1:0] bju_idx;
always @* begin
  bju_vld_r = 1'b0;
  bju_id_r  = 5'd0;
  bju_idx = {IDX_W{1'b0}};
  if ((({1'b0, bju_ref} - 9'd1) < DEPTH9)) begin
    bju_idx = bju_ref[IDX_W-1:0] - IDX_ONE;
    bju_vld_r = ref2pcf_vld[bju_idx];
    bju_id_r  = ref2pcf_id[bju_idx];
  end
end
assign bju_pcfifo_vld = bju_vld_r;
assign bju_pcfifo_id  = bju_id_r;

// ---- release clear mask + create set mask (for ref2pcf map) ----
reg [MMT_DEPTH-1:0] rel_clear_mask;
reg [IDX_W-1:0] rel_idx;
always @* begin
  rel_clear_mask = {MMT_DEPTH{1'b0}};
  rel_idx = {IDX_W{1'b0}};
  if (rel_en[0] && (({1'b0, rel_ref0} - 9'd1) < DEPTH9)) begin
    rel_idx = rel_ref0[IDX_W-1:0] - IDX_ONE;
    rel_clear_mask[rel_idx] = 1'b1;
  end
  if (rel_en[1] && (({1'b0, rel_ref1} - 9'd1) < DEPTH9)) begin
    rel_idx = rel_ref1[IDX_W-1:0] - IDX_ONE;
    rel_clear_mask[rel_idx] = 1'b1;
  end
  if (rel_en[2] && (({1'b0, rel_ref2} - 9'd1) < DEPTH9)) begin
    rel_idx = rel_ref2[IDX_W-1:0] - IDX_ONE;
    rel_clear_mask[rel_idx] = 1'b1;
  end
end

reg [MMT_DEPTH-1:0] create_set_mask;
reg [IDX_W-1:0] cset_idx0, cset_idx1;
always @* begin
  create_set_mask = {MMT_DEPTH{1'b0}};
  cset_idx0 = {IDX_W{1'b0}};
  cset_idx1 = {IDX_W{1'b0}};
  if (acc0 && (({1'b0, slot_ref[sel0]} - 9'd1) < DEPTH9)) begin
    cset_idx0 = slot_ref[sel0][IDX_W-1:0] - IDX_ONE;
    create_set_mask[cset_idx0] = 1'b1;
  end
  if (acc1 && (({1'b0, slot_ref[sel1]} - 9'd1) < DEPTH9)) begin
    cset_idx1 = slot_ref[sel1][IDX_W-1:0] - IDX_ONE;
    create_set_mask[cset_idx1] = 1'b1;
  end
end

// ---- sequential ----
wire [IDX_W-1:0] meta_wr_idx = meta_wr_ref[IDX_W-1:0] - IDX_ONE;
integer wi;
always @(posedge clk or negedge cpurst_b) begin
  if (!cpurst_b) begin
    done_mask <= 4'b0000;
    slot_saved_id0 <= 5'd0;
    slot_saved_id1 <= 5'd0;
    slot_saved_id2 <= 5'd0;
    slot_saved_id3 <= 5'd0;
    active_vld <= 1'b0;
    active_id  <= 5'd0;
    ref2pcf_vld <= {MMT_DEPTH{1'b0}};
    for (wi = 0; wi < MMT_DEPTH; wi = wi + 1) begin
      pc_by_ref[wi] <= {PC_W{1'b0}};
      ref2pcf_id[wi] <= 5'd0;
    end
  end else if (flush) begin
    done_mask <= 4'b0000;
    slot_saved_id0 <= 5'd0;
    slot_saved_id1 <= 5'd0;
    slot_saved_id2 <= 5'd0;
    slot_saved_id3 <= 5'd0;
    active_vld <= 1'b0;
    active_id  <= 5'd0;
    ref2pcf_vld <= {MMT_DEPTH{1'b0}};
  end else begin
    // capture macro bundle_pc at D4 meta write
    if (meta_wr_en && (({1'b0, meta_wr_ref} - 9'd1) < DEPTH9))
      pc_by_ref[meta_wr_idx] <= meta_bundle_pc;
    // ref -> pcfifo id map update (create wins over same-cycle release)
    ref2pcf_vld <= (ref2pcf_vld & ~rel_clear_mask) | create_set_mask;
    if (acc0) ref2pcf_id[cset_idx0] <= pcf_create_idx[4:0];
    if (acc1) ref2pcf_id[cset_idx1] <= pcf_create_idx[9:5];
    // packet create tracking / active macro continuation state
    if (!pkt_valid) begin
      done_mask <= 4'b0000;
    end else if (pkt_ready) begin
      done_mask <= 4'b0000;
      active_vld <= cur_vld;
      active_id  <= cur_id;
    end else begin
      done_mask <= done_now_mask;
      if (acc0) begin
        if (sel0 == 2'd0) slot_saved_id0 <= pcf_create_idx[4:0];
        if (sel0 == 2'd1) slot_saved_id1 <= pcf_create_idx[4:0];
        if (sel0 == 2'd2) slot_saved_id2 <= pcf_create_idx[4:0];
        if (sel0 == 2'd3) slot_saved_id3 <= pcf_create_idx[4:0];
      end
      if (acc1) begin
        if (sel1 == 2'd0) slot_saved_id0 <= pcf_create_idx[9:5];
        if (sel1 == 2'd1) slot_saved_id1 <= pcf_create_idx[9:5];
        if (sel1 == 2'd2) slot_saved_id2 <= pcf_create_idx[9:5];
        if (sel1 == 2'd3) slot_saved_id3 <= pcf_create_idx[9:5];
      end
    end
  end
end

// consume unused slot_pc array from the earlier unpack pass


endmodule
