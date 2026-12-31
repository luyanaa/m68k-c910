// ============================================================================
// ct_nwisa_bju_pcfifo.v -- NWISA branch/control-flow tracking FIFO
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md v1.1 §6 (frozen port list §6.3, entry
// fields §6.2, create/pop/read/writeback/flush semantics), §13.1 edge cases.
//
// Parameters (Pass 3 v1 FIXED):
//   PC_W      = 40      (40..64)
//   PCF_DEPTH = 32      (fixed v1; >32 requires sideband id widening + bump)
//   PCF_ID_W  = 5       (= clog2(32), fixed v1)
//   CHK_IDX_W = 25
//
// Frozen layouts (LSB-first, documented here so P3-C/P3-D consumers agree):
//
// 1) Static record PCF_REC_W = PC_W + 51 (v1 = 91 bit), used by:
//      - create_data port slice i at [i*(PC_W+51) +: (PC_W+51)]
//      - bju_rd_data / special_rd_data
//    Bit positions:
//      [PC_W-1:0]            bundle_pc
//      [PC_W+6 : PC_W]       bundle_len            (7)
//      [PC_W+10: PC_W+7]     cf_kind               (4)
//      [PC_W+11]             guard_vld
//      [PC_W+16: PC_W+12]    guard_pred            (5)
//      [PC_W+17]             bht_pred
//      [PC_W+42: PC_W+18]    chk_idx               (25)
//      [PC_W+50: PC_W+43]    macro_ref             (8, == isa_meta_ref)
//    Static record concatenation: {macro_ref, chk_idx, bht_pred, guard_pred,
//                                  guard_vld, cf_kind, bundle_len, bundle_pc}
//
// 2) Pop record NWISA_PCF_POP_W = 2*PC_W + 55 (v1 = 135 bit), per slot k at
//    pop_data[k*(2*PC_W+55) +: (2*PC_W+55)].  Literal §6.2 concatenation
//    order ({rec_flush, rec_cmplt, rec_vld, next_pc, taken, static_fields}),
//    with static_fields written MSB-first exactly as listed in §6.2:
//      [2*PC_W+54]                 rec_flush
//      [2*PC_W+53]                 rec_cmplt
//      [2*PC_W+52]                 rec_vld
//      [2*PC_W+51: PC_W+52]        next_pc             (PC_W)
//      [PC_W+51]                   taken
//      [PC_W+50: 51]               bundle_pc           (PC_W)
//      [50:44]                     bundle_len          (7)
//      [43:40]                     cf_kind             (4)
//      [39]                        guard_vld
//      [38:34]                     guard_pred          (5)
//      [33]                        bht_pred
//      [32:8]                      chk_idx             (25)
//      [7:0]                       macro_ref           (8)
//    No field is truncated or dropped (width >= 79+PC_W).
//
// Semantics:
//  * Index allocation: built-in free-list, deterministic lowest-idx-first.
//    create_vld[i] && create_ready[i] is accepted at the rising edge.
//    create_idx[i*PCF_ID_W +: PCF_ID_W] is the allocated index when
//    create_idx_vld[i], else 0.  Port 0 gets the lowest available index,
//    port 1 the next lowest.  Available = currently invalid entries plus
//    entries released by an accepted pop in the same cycle (pop-first
//    capacity rule, P3-A-NOTES I-18).
//  * create_ready[0] = capacity >= 1; create_ready[1] = capacity >= 2 when
//    port 0 is requesting, else capacity >= 1.  If capacity is 0 both are
//    0; producer holds create_vld/data stable (no drop, no duplicate).
//  * create + pop same cycle never drops when capacity allows.
//  * flush: combinational gate create_ready=0 and pop_pop_vld=0; at the
//    rising edge all valid/cmplt/flush flags clear atomically; after flush
//    all 32 slots are available on the first following cycle.  Reading
//    during flush still observes pre-clear state; pop_data marks requested
//    valid entries with rec_flush=1 during the flush cycle (visibility of
//    canceled entries).
//  * BJU read (1/cycle) and special read (1/cycle retained) are combinational
//    reads of an entry's static record + cmplt flag; they do NOT allocate or
//    release.  Read + pop same idx in the same cycle returns pre-pop (read
//    priority/pop release before edge) data.
//  * cmplt writeback: cmplt_vld at the edge writes next_pc/taken and sets
//    cmplt=1 on an existing valid entry.  Precedence at the edge:
//    flush > create > pop > cmplt.
//  * pop: up to 3/cycle; each accepted slot returns the full record and
//    releases the entry.  Invalid/already-freed idx or duplicate slot idx
//    (lowest slot wins) returns deterministic 0 with pop_pop_vld=0.
//  * full = all PCF_DEPTH entries currently valid (actual occupancy).
// ============================================================================

module ct_nwisa_bju_pcfifo #(
  parameter PC_W = 40,
  parameter PCF_DEPTH = 32,
  parameter CHK_IDX_W = 25,
  parameter PCF_ID_W = 5
)(
  input                     clk,
  input                     cpurst_b,
  input                     flush,

  // ---- create: up to 2/cycle from macro metadata / prediction adapter ----
  input  [1:0]              create_vld,
  output [1:0]              create_ready,
  input  [2*(PC_W+51)-1:0]  create_data,
  output [2*PCF_ID_W-1:0]   create_idx,
  output [1:0]              create_idx_vld,

  // ---- BJU read port (1/cycle) + special read port retained ----
  input                     bju_rd_en,
  input  [PCF_ID_W-1:0]     bju_rd_idx,
  output                    bju_rd_vld,
  output [PC_W+51-1:0]      bju_rd_data,
  output                    bju_rd_cmplt,
  input                     special_rd_en,
  input  [PCF_ID_W-1:0]     special_rd_idx,
  output                    special_rd_vld,
  output [PC_W+51-1:0]      special_rd_data,
  output                    special_rd_cmplt,

  // ---- BJU completion writeback (EX2 resolve) ----
  input                     cmplt_vld,
  input  [PCF_ID_W-1:0]     cmplt_idx,
  input  [PC_W-1:0]         cmplt_next_pc,
  input                     cmplt_taken,
  output [PC_W-1:0]         mon_bundle_pc,
  output                    mon_cmplt_guard_pred_vld,

  // ---- pop: up to 3/cycle (retire slots) ----
  input  [2:0]              pop_vld,
  input  [3*PCF_ID_W-1:0]   pop_idx,
  output [2:0]              pop_pop_vld,
  output [3*(2*PC_W+55)-1:0] pop_data,
  output                    full
);

  localparam PCF_STATIC_W = PC_W + 51;
  localparam PCF_POP_W    = 2*PC_W + 55;

  // Static record field offsets (LSB-first).
  localparam PC_LO   = 0;
  localparam LEN_LO  = PC_W;
  localparam CF_LO   = PC_W + 7;
  localparam GVLD_LO = PC_W + 11;
  localparam GPRED_LO= PC_W + 12;
  localparam BHT_LO  = PC_W + 17;
  localparam CHK_LO  = PC_W + 18;
  localparam REF_LO  = PC_W + 18 + CHK_IDX_W;

  // ---- entry storage (32 entries v1) ----
  reg [PC_W-1:0]      r_pc      [0:PCF_DEPTH-1];
  reg [6:0]           r_len     [0:PCF_DEPTH-1];
  reg [3:0]           r_cf      [0:PCF_DEPTH-1];
  reg                 r_gvld    [0:PCF_DEPTH-1];
  reg [4:0]           r_gpred   [0:PCF_DEPTH-1];
  reg                 r_bht     [0:PCF_DEPTH-1];
  reg [CHK_IDX_W-1:0] r_chk     [0:PCF_DEPTH-1];
  reg [7:0]           r_ref     [0:PCF_DEPTH-1];
  reg [PC_W-1:0]      r_next    [0:PCF_DEPTH-1];
  reg                 r_taken   [0:PCF_DEPTH-1];

  reg [PCF_DEPTH-1:0] vld_vec;
  reg [PCF_DEPTH-1:0] cmplt_vec;
  reg [PCF_DEPTH-1:0] flush_vec;

  // ---- pop slot decode / release mask ----
  wire [PCF_ID_W-1:0] pop_idx0 = pop_idx[0*PCF_ID_W +: PCF_ID_W];
  wire [PCF_ID_W-1:0] pop_idx1 = pop_idx[1*PCF_ID_W +: PCF_ID_W];
  wire [PCF_ID_W-1:0] pop_idx2 = pop_idx[2*PCF_ID_W +: PCF_ID_W];

  reg [2:0]           pop_show;      // request visible (even during flush)
  reg [2:0]           pop_acc;       // accepted pop (flush-gated)
  reg [PCF_DEPTH-1:0] pop_freed_mask;

  always @(*) begin
    pop_show = 3'b000;
    pop_acc  = 3'b000;
    if (pop_vld[0] && vld_vec[pop_idx0]) begin
      pop_show[0] = 1'b1;
      pop_acc[0]  = ~flush;
    end
    if (pop_vld[1] && vld_vec[pop_idx1] &&
        !(pop_show[0] && (pop_idx1 == pop_idx0))) begin
      pop_show[1] = 1'b1;
      pop_acc[1]  = ~flush;
    end
    if (pop_vld[2] && vld_vec[pop_idx2] &&
        !(pop_show[0] && (pop_idx2 == pop_idx0)) &&
        !(pop_show[1] && (pop_idx2 == pop_idx1))) begin
      pop_show[2] = 1'b1;
      pop_acc[2]  = ~flush;
    end
    pop_freed_mask = {PCF_DEPTH{1'b0}};
    if (pop_acc[0]) pop_freed_mask[pop_idx0] = 1'b1;
    if (pop_acc[1]) pop_freed_mask[pop_idx1] = 1'b1;
    if (pop_acc[2]) pop_freed_mask[pop_idx2] = 1'b1;
  end

  // ---- create allocation (lowest free index first) ----
  reg [PCF_DEPTH-1:0] avail_mask;
  reg [PCF_DEPTH-1:0] avail_after0;
  reg                 found0;
  reg [PCF_ID_W-1:0]  idx0;
  reg [PCF_ID_W-1:0]  idx1;
  reg [1:0]           create_ready_r;
  reg [1:0]           create_acc;
  reg [2*PCF_ID_W-1:0] create_idx_r;
  reg [1:0]           create_idx_vld_r;

  integer ci;
  always @(*) begin
    avail_mask   = (~vld_vec) | pop_freed_mask;
    found0       = 1'b0;
    idx0         = {PCF_ID_W{1'b0}};
    // lowest available index: scan high->low, keep last hit
    for (ci = PCF_DEPTH-1; ci >= 0; ci = ci - 1) begin
      if (avail_mask[ci]) begin
        found0 = 1'b1;
        idx0   = ci[PCF_ID_W-1:0];
      end
    end

    create_ready_r = 2'b00;
    create_acc     = 2'b00;
    avail_after0   = avail_mask;
    if (found0) begin
      avail_after0[idx0] = 1'b0;
    end

    create_ready_r[0] = ~flush & found0;
    create_acc[0]     = create_vld[0] & create_ready_r[0];

    // Port 1 gets the next lowest index after port 0 (if port 0 accepts).
    if (create_acc[0]) begin
      create_ready_r[1] = ~flush & (|avail_after0);
    end else begin
      create_ready_r[1] = ~flush & found0;
    end
    create_acc[1] = create_vld[1] & create_ready_r[1];

    idx1   = {PCF_ID_W{1'b0}};
    if (create_acc[0]) begin
      for (ci = PCF_DEPTH-1; ci >= 0; ci = ci - 1) begin
        if (avail_after0[ci]) begin
          idx1   = ci[PCF_ID_W-1:0];
        end
      end
    end else begin
      idx1 = idx0;
    end

    create_idx_vld_r = create_acc;
    create_idx_r = {2*PCF_ID_W{1'b0}};
    if (create_acc[0]) create_idx_r[0*PCF_ID_W +: PCF_ID_W] = idx0;
    if (create_acc[1]) create_idx_r[1*PCF_ID_W +: PCF_ID_W] = idx1;
  end

  assign create_ready   = create_ready_r;
  assign create_idx     = create_idx_r;
  assign create_idx_vld = create_idx_vld_r;
  assign full           = &vld_vec;

  // ---- static record read helpers ----
  wire [PCF_STATIC_W-1:0] create0_rec = create_data[0*PCF_STATIC_W +: PCF_STATIC_W];
  wire [PCF_STATIC_W-1:0] create1_rec = create_data[1*PCF_STATIC_W +: PCF_STATIC_W];

  wire [PCF_STATIC_W-1:0] bju_static_raw =
      {r_ref[bju_rd_idx], r_chk[bju_rd_idx], r_bht[bju_rd_idx],
       r_gpred[bju_rd_idx], r_gvld[bju_rd_idx], r_cf[bju_rd_idx],
       r_len[bju_rd_idx], r_pc[bju_rd_idx]};
  wire [PCF_STATIC_W-1:0] special_static_raw =
      {r_ref[special_rd_idx], r_chk[special_rd_idx], r_bht[special_rd_idx],
       r_gpred[special_rd_idx], r_gvld[special_rd_idx], r_cf[special_rd_idx],
       r_len[special_rd_idx], r_pc[special_rd_idx]};

  assign bju_rd_vld     = bju_rd_en & vld_vec[bju_rd_idx];
  assign bju_rd_data    = bju_rd_vld ? bju_static_raw : {PCF_STATIC_W{1'b0}};
  assign bju_rd_cmplt   = bju_rd_vld ? cmplt_vec[bju_rd_idx] : 1'b0;

  assign special_rd_vld = special_rd_en & vld_vec[special_rd_idx];
  assign special_rd_data= special_rd_vld ? special_static_raw : {PCF_STATIC_W{1'b0}};
  assign special_rd_cmplt = special_rd_vld ? cmplt_vec[special_rd_idx] : 1'b0;

  // ---- pop record packing (see frozen layout in header) ----
  reg [3*PCF_POP_W-1:0] pop_data_r;
  reg [2:0]             pop_pop_vld_r;
  reg [PCF_ID_W-1:0]    pidx;
  integer pi2;

  always @(*) begin
    pop_data_r     = {(3*PCF_POP_W){1'b0}};
    pop_pop_vld_r  = pop_acc;
    for (pi2 = 0; pi2 < 3; pi2 = pi2 + 1) begin
      pidx = pop_idx[pi2*PCF_ID_W +: PCF_ID_W] ;
      if (pop_show[pi2]) begin
        pop_data_r[pi2*PCF_POP_W +: PCF_POP_W] = {
          (flush | flush_vec[pidx]),
          cmplt_vec[pidx],
          vld_vec[pidx],
          r_next[pidx],
          r_taken[pidx],
          r_pc[pidx],
          r_len[pidx],
          r_cf[pidx],
          r_gvld[pidx],
          r_gpred[pidx],
          r_bht[pidx],
          r_chk[pidx],
          r_ref[pidx]
        };
      end
    end
  end
  assign pop_pop_vld = pop_pop_vld_r;
  assign pop_data    = pop_data_r;

  // ---- entry creation data fields ----
  wire [PC_W-1:0]      c0_pc    = create0_rec[PC_LO   +: PC_W];
  wire [6:0]           c0_len   = create0_rec[LEN_LO  +: 7];
  wire [3:0]           c0_cf    = create0_rec[CF_LO   +: 4];
  wire                 c0_gvld  = create0_rec[GVLD_LO];
  wire [4:0]           c0_gpred = create0_rec[GPRED_LO+: 5];
  wire                 c0_bht   = create0_rec[BHT_LO];
  wire [CHK_IDX_W-1:0] c0_chk   = create0_rec[CHK_LO  +: CHK_IDX_W];
  wire [7:0]           c0_ref   = create0_rec[REF_LO  +: 8];

  wire [PC_W-1:0]      c1_pc    = create1_rec[PC_LO   +: PC_W];
  wire [6:0]           c1_len   = create1_rec[LEN_LO  +: 7];
  wire [3:0]           c1_cf    = create1_rec[CF_LO   +: 4];
  wire                 c1_gvld  = create1_rec[GVLD_LO];
  wire [4:0]           c1_gpred = create1_rec[GPRED_LO+: 5];
  wire                 c1_bht   = create1_rec[BHT_LO];
  wire [CHK_IDX_W-1:0] c1_chk   = create1_rec[CHK_LO  +: CHK_IDX_W];
  wire [7:0]           c1_ref   = create1_rec[REF_LO  +: 8];

  // ---- sequential state ----
  integer si;
  always @(posedge clk or negedge cpurst_b) begin
    if (!cpurst_b) begin
      vld_vec   <= {PCF_DEPTH{1'b0}};
      cmplt_vec <= {PCF_DEPTH{1'b0}};
      flush_vec <= {PCF_DEPTH{1'b0}};
    end else if (flush) begin
      vld_vec   <= {PCF_DEPTH{1'b0}};
      cmplt_vec <= {PCF_DEPTH{1'b0}};
      flush_vec <= {PCF_DEPTH{1'b0}};
    end else begin
      for (si = 0; si < PCF_DEPTH; si = si + 1) begin
        if (create_acc[0] && (idx0 == si[PCF_ID_W-1:0])) begin
          r_pc[si]    <= c0_pc;
          r_len[si]   <= c0_len;
          r_cf[si]    <= c0_cf;
          r_gvld[si]  <= c0_gvld;
          r_gpred[si] <= c0_gpred;
          r_bht[si]   <= c0_bht;
          r_chk[si]   <= c0_chk;
          r_ref[si]   <= c0_ref;
          r_next[si]  <= {PC_W{1'b0}};
          r_taken[si] <= 1'b0;
          vld_vec[si]   <= 1'b1;
          cmplt_vec[si] <= 1'b0;
          flush_vec[si] <= 1'b0;
        end else if (create_acc[1] && (idx1 == si[PCF_ID_W-1:0])) begin
          r_pc[si]    <= c1_pc;
          r_len[si]   <= c1_len;
          r_cf[si]    <= c1_cf;
          r_gvld[si]  <= c1_gvld;
          r_gpred[si] <= c1_gpred;
          r_bht[si]   <= c1_bht;
          r_chk[si]   <= c1_chk;
          r_ref[si]   <= c1_ref;
          r_next[si]  <= {PC_W{1'b0}};
          r_taken[si] <= 1'b0;
          vld_vec[si]   <= 1'b1;
          cmplt_vec[si] <= 1'b0;
          flush_vec[si] <= 1'b0;
        end else if (pop_acc[0] && (pop_idx0 == si[PCF_ID_W-1:0])) begin
          vld_vec[si]   <= 1'b0;
          cmplt_vec[si] <= 1'b0;
          flush_vec[si] <= 1'b0;
        end else if (pop_acc[1] && (pop_idx1 == si[PCF_ID_W-1:0])) begin
          vld_vec[si]   <= 1'b0;
          cmplt_vec[si] <= 1'b0;
          flush_vec[si] <= 1'b0;
        end else if (pop_acc[2] && (pop_idx2 == si[PCF_ID_W-1:0])) begin
          vld_vec[si]   <= 1'b0;
          cmplt_vec[si] <= 1'b0;
          flush_vec[si] <= 1'b0;
        end else if (cmplt_vld && (cmplt_idx == si[PCF_ID_W-1:0]) && vld_vec[si]) begin
          r_next[si]    <= cmplt_next_pc;
          r_taken[si]   <= cmplt_taken;
          cmplt_vec[si] <= 1'b1;
        end
      end
    end
  end

  // ---- observability mon registers ----
  reg [PC_W-1:0] mon_bundle_pc_r;
  reg            mon_cmplt_gvld_r;
  wire cmplt_applied = cmplt_vld && !flush && vld_vec[cmplt_idx] &&
                       !(pop_acc[0] && (pop_idx0 == cmplt_idx)) &&
                       !(pop_acc[1] && (pop_idx1 == cmplt_idx)) &&
                       !(pop_acc[2] && (pop_idx2 == cmplt_idx)) &&
                       !(create_acc[0] && (idx0 == cmplt_idx)) &&
                       !(create_acc[1] && (idx1 == cmplt_idx));

  always @(posedge clk or negedge cpurst_b) begin
    if (!cpurst_b) begin
      mon_bundle_pc_r <= {PC_W{1'b0}};
      mon_cmplt_gvld_r <= 1'b0;
    end else begin
      if (bju_rd_vld)
        mon_bundle_pc_r <= r_pc[bju_rd_idx];
      if (cmplt_applied)
        mon_cmplt_gvld_r <= r_gvld[cmplt_idx];
    end
  end

  assign mon_bundle_pc             = mon_bundle_pc_r;
  assign mon_cmplt_guard_pred_vld  = mon_cmplt_gvld_r;

endmodule
