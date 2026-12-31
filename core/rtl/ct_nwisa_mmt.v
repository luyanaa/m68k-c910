// ============================================================================
// ct_nwisa_mmt.v -- NWISA Macro Meta Table (MMT) + centralized allocator
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md section 3.2 (MMT frozen schema, alloc/
// release/flush semantics, write/read ports), section 4.2 (D4 meta write tap),
// section 5.2 (normal release = last-piece retire; flush atomically releases
// the full allocated set), section 12.1 (P3-C ownership).
//
// Implementation choice (see P3-C-REPORT.md section "MMT implementation"):
//   * Single shared cold table (MMT_DEPTH x 99 bit) with 1 write port and
//     4 independent combinational logical read ports (3 retire slots + 1
//     BJU/commit).  No per-ROB mirror: the contract requires only logical read
//     ports; the shared table is read on retire/BJU (cold path) and is tiny
//     (64 x 99 = 6,336 flops at default MMT_DEPTH=64).
//   * Free-list policy: lowest free ref first (deterministic, ref 1..DEPTH;
//     ref 0 reserved invalid).  Free mask == ~allocated | same-cycle release.
//   * Entry layout (99 bit, LSB-first) is frozen = ISA_META_CORE_FIELDS:
//        [63:0]   bundle_pc (64; Pass 3 writes zero-extended bundle_pc)
//        [70:64]  bundle_len
//        [76:71]  fmt
//        [80:77]  fault_slot        = 0 (Pass 4 owned)
//        [86:81]  exception_class   = 0 (Pass 4 owned)
//        [87]     exception_valid   = 0 (Pass 4 owned)
//        [92:88]  dlc_rule          = 0 (Pass 4 owned)
//        [96:93]  cf_kind
//        [97]     trap_present
//        [98]     privileged        = 0 (Pass 4/7 owned)
//   * Allocation and the D4 meta write happen on the same rising edge
//     (meta_wr_en == load_cond == alloc_req & alloc_gnt at D4); therefore the
//     write is accepted when it targets the ref being allocated this cycle
//     (or a ref already freed this cycle and immediately reused).  A write to
//     an already-allocated ref that is not being released (rewrite-before-
//     reuse), to ref 0, or to an out-of-range ref is a violation: deterministic
//     no-write + error count.  Reads of ref 0 / unallocated refs return
//     deterministic 0 and count an error only when qualified by rd_en[i].
//   * Flush has priority: alloc_gnt forced 0, writes/releases ignored, and the
//     clock edge atomically clears the whole allocated set (0 live refs),
//     written state, live counter and the monotonic occupancy.  The output
//     mon_live_count is 0 after the flush edge.
// Maintains monotonic counters for the P3 contract FINAL evidence line.
// ============================================================================
`ifndef UISA_NWISA_PROFILE
`define UISA_NWISA_PROFILE
`endif
`include "uisa_defs.v"

module ct_nwisa_mmt #(
  parameter PC_W      = 40,
  parameter MMT_DEPTH = 64,   // 32..255; default 64
  parameter MMT_W     = 99,
  parameter REF_W     = 8
)(
  input                     clk,
  input                     cpurst_b,
  input                     flush,

  // ---- allocator seam with D4 ct_nwisa_uop_emit (R2-S6) ----
  input                     alloc_req,
  output                    alloc_gnt,
  output [REF_W-1:0]        alloc_ref,

  // ---- D4 meta write tap (valid the cycle the DBQ head is consumed) ----
  input                     meta_wr_en,
  input  [REF_W-1:0]        meta_wr_ref,
  input  [PC_W-1:0]         meta_bundle_pc,   // zero-extended into 64 bit
  input  [6:0]              meta_bundle_len,
  input  [5:0]              meta_fmt,
  input  [3:0]              meta_cf_kind,
  input                     meta_trap_present,

  // ---- normal release: ROB last-piece retire (up to 3/cycle) ----
  input  [2:0]              rel_en,
  input  [REF_W-1:0]        rel_ref0,
  input  [REF_W-1:0]        rel_ref1,
  input  [REF_W-1:0]        rel_ref2,

  // ---- logical read ports: 3 retire slots + 1 BJU/commit ----
  input  [3:0]              rd_en,
  input  [REF_W-1:0]        rd_ref0,
  input  [REF_W-1:0]        rd_ref1,
  input  [REF_W-1:0]        rd_ref2,
  input  [REF_W-1:0]        rd_ref3,
  output [MMT_W-1:0]        rd_data0,
  output [MMT_W-1:0]        rd_data1,
  output [MMT_W-1:0]        rd_data2,
  output [MMT_W-1:0]        rd_data3,

  // ---- observability / assertion counters (FINAL evidence) ----
  output reg [31:0]         mon_alloc,
  output reg [31:0]         mon_rel,
  output reg [31:0]         mon_full_bp,
  output reg [31:0]         mon_flush_clears,
  output reg [31:0]         mon_err,
  output reg [7:0]          mon_max_occ,
  output [7:0]              mon_live_count
);

// ---- frozen core layout offsets (match ISA_META_CORE_FIELDS) ----
// [63:0] bundle_pc, [70:64] bundle_len, [76:71] fmt, [80:77] fault_slot=0,
// [86:81] exception_class=0, [87] exception_valid=0, [92:88] dlc_rule=0,
// [96:93] cf_kind, [97] trap_present, [98] privileged=0.
localparam IDX_W = (MMT_DEPTH <= 2) ? 1 : $clog2(MMT_DEPTH);
localparam [IDX_W-1:0] IDX_ONE = 1;
localparam [8:0] DEPTH9 = MMT_DEPTH[8:0];

// ref-1 index wires (8-bit domain checked, narrowed to table index width)
wire [IDX_W-1:0] rel_ref0_m1 = rel_ref0[IDX_W-1:0] - IDX_ONE;
wire [IDX_W-1:0] rel_ref1_m1 = rel_ref1[IDX_W-1:0] - IDX_ONE;
wire [IDX_W-1:0] rel_ref2_m1 = rel_ref2[IDX_W-1:0] - IDX_ONE;
wire [IDX_W-1:0] wr_ref_m1   = meta_wr_ref[IDX_W-1:0] - IDX_ONE;
wire [IDX_W-1:0] rd_ref0_m1  = rd_ref0[IDX_W-1:0] - IDX_ONE;
wire [IDX_W-1:0] rd_ref1_m1  = rd_ref1[IDX_W-1:0] - IDX_ONE;
wire [IDX_W-1:0] rd_ref2_m1  = rd_ref2[IDX_W-1:0] - IDX_ONE;
wire [IDX_W-1:0] rd_ref3_m1  = rd_ref3[IDX_W-1:0] - IDX_ONE;

// ---- storage + allocator state -------------------------------------------
reg [MMT_W-1:0]    entry_mem [0:MMT_DEPTH-1];
reg [MMT_DEPTH-1:0] allocated;
reg [8:0]           live_cnt;

// ---- release qualification (no double free / no unallocated free) --------
reg [MMT_DEPTH-1:0] rel_mask_c;
reg [8:0]           rel_count_c;
reg                 rel_err_c;
integer             ri;

always @* begin
  rel_mask_c  = {MMT_DEPTH{1'b0}};
  rel_count_c = 9'd0;
  rel_err_c   = 1'b0;

  if (rel_en[0]) begin
    if (({1'b0, rel_ref0} - 9'd1) < DEPTH9) begin
      if (allocated[rel_ref0_m1]) begin
        rel_mask_c[rel_ref0_m1] = 1'b1;
      end else
        rel_err_c = 1'b1;
    end else
      rel_err_c = 1'b1;
  end

  if (rel_en[1]) begin
    if (({1'b0, rel_ref1} - 9'd1) < DEPTH9) begin
      if (allocated[rel_ref1_m1] &&
          !(rel_en[0] && (rel_ref0 == rel_ref1))) begin
        rel_mask_c[rel_ref1_m1] = 1'b1;
      end else
        rel_err_c = 1'b1;
    end else
      rel_err_c = 1'b1;
  end

  if (rel_en[2]) begin
    if (({1'b0, rel_ref2} - 9'd1) < DEPTH9) begin
      if (allocated[rel_ref2_m1] &&
          !(rel_en[0] && (rel_ref0 == rel_ref2)) &&
          !(rel_en[1] && (rel_ref1 == rel_ref2))) begin
        rel_mask_c[rel_ref2_m1] = 1'b1;
      end else
        rel_err_c = 1'b1;
    end else
      rel_err_c = 1'b1;
  end

  for (ri = 0; ri < MMT_DEPTH; ri = ri + 1)
    if (rel_mask_c[ri])
      rel_count_c = rel_count_c + 9'd1;
end

// ---- free mask / lowest-free allocation ----------------------------------
wire [MMT_DEPTH-1:0] free_mask = (~allocated) | rel_mask_c;

reg                 alloc_found_c;
reg [REF_W-1:0]     alloc_ref_c;
integer             ai;

always @* begin
  alloc_found_c = 1'b0;
  alloc_ref_c   = {REF_W{1'b0}};
  for (ai = 0; ai < MMT_DEPTH; ai = ai + 1) begin
    if (!alloc_found_c && free_mask[ai]) begin
      alloc_found_c = 1'b1;
      alloc_ref_c   = ai[REF_W-1:0] + 8'd1;
    end
  end
end

// flush has priority: no grant, no write, no alloc in a flush cycle
assign alloc_gnt = alloc_req && alloc_found_c && (~flush);
assign alloc_ref = alloc_ref_c;
wire   alloc_fire = alloc_req && alloc_gnt && (~flush);

wire [MMT_DEPTH-1:0] alloc_set_mask =
  alloc_fire ? ({{(MMT_DEPTH-1){1'b0}}, 1'b1} << (alloc_ref_c - 8'd1))
             : {MMT_DEPTH{1'b0}};

wire [MMT_DEPTH-1:0] allocated_n =
  (allocated & ~rel_mask_c) | alloc_set_mask;

// ---- D4 write qualification (write-once per allocated lifetime) ----------
reg wr_ok_c;
always @* begin
  wr_ok_c = 1'b0;
  if ((({1'b0, meta_wr_ref} - 9'd1) < DEPTH9) &&
      alloc_fire && (meta_wr_ref == alloc_ref_c)) begin
    if (!allocated[wr_ref_m1] ||
        rel_mask_c[wr_ref_m1])
      wr_ok_c = 1'b1;
  end
end

wire wr_fire = (~flush) && meta_wr_en && wr_ok_c;
wire wr_err  = (~flush) && (meta_wr_en && (~wr_ok_c));

wire [63:0] meta_bundle_pc64;
generate
  if (PC_W < 64) begin : g_pc_ext
    assign meta_bundle_pc64 = {{(64-PC_W){1'b0}}, meta_bundle_pc};
  end else begin : g_pc_full
    assign meta_bundle_pc64 = meta_bundle_pc;
  end
endgenerate
wire [MMT_W-1:0] wr_entry = {
  1'b0,                                   // [98]    privileged (Pass 4/7)
  meta_trap_present,                      // [97]    trap_present
  meta_cf_kind,                           // [96:93] cf_kind
  5'b0,                                   // [92:88] dlc_rule    (Pass 4)
  1'b0,                                   // [87]    exception_valid
  6'b0,                                   // [86:81] exception_class
  4'b0,                                   // [80:77] fault_slot
  meta_fmt,                               // [76:71] fmt
  meta_bundle_len,                        // [70:64] bundle_len
  meta_bundle_pc64                        // [63:0]  bundle_pc (zero-ext)
};

// ---- logical read ports (4 independent cold reads) -----------------------
// out of range / unallocated / ref=0 -> deterministic 0
reg [MMT_W-1:0] rd_data0_r, rd_data1_r, rd_data2_r, rd_data3_r;
reg             rd_ok0_c, rd_ok1_c, rd_ok2_c, rd_ok3_c;
reg             rd_hi_err_c;

always @* begin
  rd_ok0_c = 1'b0; rd_ok1_c = 1'b0; rd_ok2_c = 1'b0; rd_ok3_c = 1'b0;
  rd_data0_r = {MMT_W{1'b0}};
  rd_data1_r = {MMT_W{1'b0}};
  rd_data2_r = {MMT_W{1'b0}};
  rd_data3_r = {MMT_W{1'b0}};
  if (({1'b0, rd_ref0} - 9'd1) < DEPTH9) begin
    if (allocated[rd_ref0_m1]) begin
      rd_ok0_c   = 1'b1;
      rd_data0_r = entry_mem[rd_ref0_m1];
    end
  end
  if (({1'b0, rd_ref1} - 9'd1) < DEPTH9) begin
    if (allocated[rd_ref1_m1]) begin
      rd_ok1_c   = 1'b1;
      rd_data1_r = entry_mem[rd_ref1_m1];
    end
  end
  if (({1'b0, rd_ref2} - 9'd1) < DEPTH9) begin
    if (allocated[rd_ref2_m1]) begin
      rd_ok2_c   = 1'b1;
      rd_data2_r = entry_mem[rd_ref2_m1];
    end
  end
  if (({1'b0, rd_ref3} - 9'd1) < DEPTH9) begin
    if (allocated[rd_ref3_m1]) begin
      rd_ok3_c   = 1'b1;
      rd_data3_r = entry_mem[rd_ref3_m1];
    end
  end
  // v1 zero-extension invariant: bundle_pc[63:PC_W] must be 0
  rd_hi_err_c = 1'b0;
  if (rd_ok0_c && ((rd_data0_r[63:0] >> PC_W) != 64'd0)) rd_hi_err_c = 1'b1;
  if (rd_ok1_c && ((rd_data1_r[63:0] >> PC_W) != 64'd0)) rd_hi_err_c = 1'b1;
  if (rd_ok2_c && ((rd_data2_r[63:0] >> PC_W) != 64'd0)) rd_hi_err_c = 1'b1;
  if (rd_ok3_c && ((rd_data3_r[63:0] >> PC_W) != 64'd0)) rd_hi_err_c = 1'b1;
end

assign rd_data0 = rd_data0_r;
assign rd_data1 = rd_data1_r;
assign rd_data2 = rd_data2_r;
assign rd_data3 = rd_data3_r;

wire rd_err_c = (rd_en[0] && (~rd_ok0_c)) ||
                (rd_en[1] && (~rd_ok1_c)) ||
                (rd_en[2] && (~rd_ok2_c)) ||
                (rd_en[3] && (~rd_ok3_c));

// ---- sequential state ----------------------------------------------------
wire [8:0] live_next = flush ? 9'd0
                              : (live_cnt + (alloc_fire ? 9'd1 : 9'd0)
                                          - rel_count_c);

integer mi;
always @(posedge clk) begin
  if (!cpurst_b) begin
    allocated        <= {MMT_DEPTH{1'b0}};
    live_cnt         <= 9'd0;
    mon_alloc        <= 32'd0;
    mon_rel          <= 32'd0;
    mon_full_bp      <= 32'd0;
    mon_flush_clears <= 32'd0;
    mon_err          <= 32'd0;
    mon_max_occ      <= 8'd0;
    for (mi = 0; mi < MMT_DEPTH; mi = mi + 1)
      entry_mem[mi] <= {MMT_W{1'b0}};
  end else if (flush) begin
    allocated <= {MMT_DEPTH{1'b0}};
    live_cnt  <= 9'd0;
    if (live_cnt != 9'd0)
      mon_flush_clears <= mon_flush_clears + 32'd1;
    mon_err <= mon_err + (rd_err_c ? 32'd1 : 32'd0)
                       + (rd_hi_err_c ? 32'd1 : 32'd0);
  end else begin
    allocated <= allocated_n;
    live_cnt  <= live_next;
    if (wr_fire)
      entry_mem[wr_ref_m1] <= wr_entry;
    if (alloc_fire)
      mon_alloc <= mon_alloc + 32'd1;
    if (rel_count_c != 9'd0)
      mon_rel <= mon_rel + {23'd0, rel_count_c};
    if (alloc_req && (~alloc_found_c))
      mon_full_bp <= mon_full_bp + 32'd1;
    if (live_next > {1'b0, mon_max_occ})
      mon_max_occ <= live_next[7:0];
    mon_err <= mon_err
             + (wr_err ? 32'd1 : 32'd0)
             + (rel_err_c ? 32'd1 : 32'd0)
             + (rd_err_c ? 32'd1 : 32'd0)
             + (rd_hi_err_c ? 32'd1 : 32'd0);
  end
end

assign mon_live_count = live_cnt[7:0];

endmodule
