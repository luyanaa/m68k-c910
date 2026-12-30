// ============================================================================
// ct_nwisa_fab.v -- NWISA Bundle Assembly Buffer (FAB)
// ============================================================================
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md §3 (FAB + framer, D2 input)
// Lane:     D2 (BFI / FAB / framer RTL)
//
// Chinese documentation: see core/rtl/NWDEC-D2-REPORT.md (module comments in
// English per project convention).
//
// ---------------------------------------------------------------------------
// Role
// ---------------------------------------------------------------------------
// The FAB is the raw-byte assembly buffer between the 128-bit fetch stream and
// the bundle framer.  It stores UNDECODED 32-bit syllables (words) in a
// ring indexed by the low word-address bits:
//
//   word index      = byte_addr[IDX_W+1:2]   (64 words = 256 B, IDX_W = 6)
//   per-word state  = {valid, exc, tag=word_addr[PC_W-1:2], data[31:0],
//                      exc_vec[4:0]}
//
// Capacity: CAP_WORDS = 64 words = 256 B.  Contract §3.1 requires >= 128 B
// (32 words) and recommends 192..256 B to absorb 4B alignment offsets,
// line crossing, beat granularity and redirect overlap; 256 B is the top of
// the recommended range and a power of two (simple wrap).  Maximum bundle is
// 64 B = 16 words, so the ring can hold four maximum bundles.
//
// Fetch stream format (canonical fetch-source beat, 128-bit / cycle):
//   fetch_valid / fetch_ready : one beat handshake at posedge clk
//   fetch_data[127:0]         : byte k of the 16B window at fetch_data[8*k+7:8*k],
//                               i.e. word i at fetch_data[32*i+31:32*i]
//                               (little-endian lanes; same byte order as BFI)
//   fetch_addr[PC_W-1:0]      : 4B-aligned beat address (normally 16B line
//                               aligned, fetch_addr[3:0] == 4'b0000).  Four
//                               words are written at fetch_addr + 4*i.
//   fetch_wmask[3:0]          : per-word valid mask, bit i = word at
//                               fetch_addr + 4*i was fetched.  Normally 4'b1111;
//                               a fetch-exception beat may carry a partial mask
//                               (successfully fetched words only).
//   fetch_exc_vld             : this beat encountered a fetch/MMU exception
//   fetch_exc_vec[4:0]        : EXC_CLASS code (1=FETCH_ACCESS, 2=FETCH_PAGE,
//                               3=FETCH_MISALIGNED; contract §2.5/OQ-8)
//
// Exception semantics (contract §3.2/§3.4): an exception beat stores the valid
// prefix words in fetch_wmask and marks the FIRST word not covered by
// fetch_wmask (k = lowest zero bit index, 0..4; k==4 means the fault is at the
// next beat's first word) as an "exc" slot carrying fetch_exc_vec.  The framer
// observes an exc slot in order and emits the appropriate fetch-exc frame.
//
// Stale pre-start words: line-aligned beats may include words with an address
// below the framer's current next_pc (bundle starts at line offset 4/8/12, or
// a redirect lands mid-line).  Such words are dropped on write (and do not
// occupy slots / block fetch_ready), so they cannot leak occupancy in the ring.
// This uses the rd_base input (= framer next_pc) as the lower address bound;
// the framer supplies rd_base every cycle.
//
// Bundle alignment: bundles are 4B aligned but NOT line aligned.  A bundle may
// start at byte offset 0/4/8/12 within a 128-bit line and may cross any number
// of lines/pages; because beats write at their absolute word-address slots and
// the framer reads consecutive word addresses, no line-splice mux is needed.
//
// Backpressure: fetch_ready is deasserted when any retained slot targeted by
// the beat (masked words, or the exception marker word) is currently occupied
// (valid or exc) or when flush/reset is active.  Thus a full ring backpressures
// the fetch source and never overwrites an unconsumed word.  Source protocol:
// fetch_addr / fetch_data / fetch_wmask / fetch_exc_* must be held stable while
// fetch_valid && !fetch_ready, and fetch_valid must not combinationally depend
// on fetch_ready (same discipline as BFI §2.3).
//
// Release/flush:
//   rel_valid / rel_addr / rel_nwords : framer releases the words of a frame
//       at the same edge as the BFI handshake (contract §3.3 step 5: FAB words
//       may not be released/overwritten until the handshake completes).
//   flush : synchronous clear of ALL valid/exc bits; takes priority over write
//       and release.  No write is accepted in a flush cycle (fetch_ready=0).
//
// Read window:
//   rd_base[PC_W-1:0] -> combinational 16-word window at
//   rd_base + 4*j (j = 0..15): rd_data[32*j+31:32*j], rd_vld[j], rd_exc[j],
//   rd_exc_vec[5*j+4:5*j].  A slot only reads as valid/exc when its stored tag
//   matches the requested word address (protects against stale/aliased slots).
//
// Tie-offs (contract §3.1): no RVC halfword / 32_start / precode / branch
// predecode metadata is stored; LBUF is not used (tied off in the wrapper).
// ============================================================================

module ct_nwisa_fab #(
  parameter PC_W       = 40,   // byte PC width (v1 default 40)
  parameter IDX_W      = 6,    // log2(CAP_WORDS) ring word-index width
  parameter CAP_WORDS  = 64    // 256 B; must equal (1 << IDX_W)
)(
  input                     clk,
  input                     cpurst_b,          // active-low reset
  input                     flush,             // synchronous clear-all (from wrapper)

  // ---- fetch beat write port (128-bit / beat, max 4 syllables) ----
  input                     fetch_valid,
  output                    fetch_ready,
  input  [127:0]            fetch_data,
  input  [PC_W-1:0]         fetch_addr,
  input  [3:0]              fetch_wmask,
  input                     fetch_exc_vld,
  input  [4:0]              fetch_exc_vec,

  // ---- frame release (from framer, same edge as BFI handshake) ----
  input                     rel_valid,
  input  [PC_W-1:0]         rel_addr,
  input  [4:0]              rel_nwords,

  // ---- combinational 16-word read window (framer next_pc base) ----
  input  [PC_W-1:0]         rd_base,
  output [511:0]            rd_data,
  output [15:0]             rd_vld,
  output [15:0]             rd_exc,
  output [79:0]             rd_exc_vec,

  // ---- monitor / observability (C13: keep counters visible) ----
  output [6:0]              mon_occ_words
);

  // -------------------------------------------------------------------------
  // Storage
  // -------------------------------------------------------------------------
  // word arrays (no reset needed for data/tag: valid/exc qualify them)
  reg [31:0]      mem       [0:CAP_WORDS-1];
  reg [PC_W-3:0]  tag       [0:CAP_WORDS-1]; // word address = byte_addr[PC_W-1:2]
  reg [4:0]       exc_vec_m [0:CAP_WORDS-1];
  reg [CAP_WORDS-1:0] vld_bits;
  reg [CAP_WORDS-1:0] exc_bits;

  // -------------------------------------------------------------------------
  // Read-window base (also the stale-word lower bound on writes)
  // -------------------------------------------------------------------------
  wire [PC_W-3:0] rd_wbase = rd_base[PC_W-1:2];
  wire [IDX_W-1:0] rd_bidx = rd_wbase[IDX_W-1:0];
  wire rd_align = (rd_base[1:0] == 2'b00);

  // -------------------------------------------------------------------------
  // Write-port address / target slots
  // -------------------------------------------------------------------------
  wire [PC_W-3:0] beat_waddr = fetch_addr[PC_W-1:2]; // word address of word 0
  wire [IDX_W-1:0] base_idx  = beat_waddr[IDX_W-1:0];

  wire [IDX_W-1:0] widx0 = base_idx;
  wire [IDX_W-1:0] widx1 = base_idx + {{(IDX_W-1){1'b0}}, 1'b1};
  wire [IDX_W-1:0] widx2 = base_idx + {{(IDX_W-2){1'b0}}, 2'd2};
  wire [IDX_W-1:0] widx3 = base_idx + {{(IDX_W-2){1'b0}}, 2'd3};

  wire [PC_W-3:0] bwa0 = beat_waddr;
  wire [PC_W-3:0] bwa1 = beat_waddr + {{(PC_W-3){1'b0}}, 1'b1};
  wire [PC_W-3:0] bwa2 = beat_waddr + {{(PC_W-4){1'b0}}, 2'd2};
  wire [PC_W-3:0] bwa3 = beat_waddr + {{(PC_W-4){1'b0}}, 2'd3};

  // first word not covered by fetch_wmask (0..4; 4 => next beat word 0)
  reg [2:0] exc_k;
  always @(*) begin
    if      (!fetch_wmask[0]) exc_k = 3'd0;
    else if (!fetch_wmask[1]) exc_k = 3'd1;
    else if (!fetch_wmask[2]) exc_k = 3'd2;
    else if (!fetch_wmask[3]) exc_k = 3'd3;
    else                      exc_k = 3'd4;
  end

  wire [PC_W-3:0] exc_waddr = beat_waddr + {{(PC_W-5){1'b0}}, exc_k};

  // Keep only words at or after the framer's current next_pc (drop stale
  // pre-start words included by a line-aligned beat).
  wire keep0 = (bwa0 >= rd_wbase);
  wire keep1 = (bwa1 >= rd_wbase);
  wire keep2 = (bwa2 >= rd_wbase);
  wire keep3 = (bwa3 >= rd_wbase);

  // Exception marker address: the first word not covered by fetch_wmask, or
  // clamped to next_pc when a line-aligned exception beat starts before the
  // bundle but covers its first word (e.g. bundle at line offset 4/8/12 with a
  // fault on that line).  Exceptions on beats wholly below next_pc are dropped.
  wire [PC_W-3:0] beat_waddr_p4 = beat_waddr + {{(PC_W-6){1'b0}}, 3'd4};
  wire exc_window_hit = (rd_wbase >= beat_waddr) & (rd_wbase < beat_waddr_p4);
  wire exc_ge = (exc_waddr >= rd_wbase);
  wire exc_keep = exc_ge | exc_window_hit;
  wire [PC_W-3:0] exc_eff_addr = exc_ge ? exc_waddr : rd_wbase;
  wire [IDX_W-1:0] exc_eff_idx = exc_eff_addr[IDX_W-1:0];

  // slots that must be free before the beat can be accepted
  wire use0 = fetch_wmask[0] & keep0;
  wire use1 = fetch_wmask[1] & keep1;
  wire use2 = fetch_wmask[2] & keep2;
  wire use3 = fetch_wmask[3] & keep3;

  wire occ0 = vld_bits[widx0] | exc_bits[widx0];
  wire occ1 = vld_bits[widx1] | exc_bits[widx1];
  wire occ2 = vld_bits[widx2] | exc_bits[widx2];
  wire occ3 = vld_bits[widx3] | exc_bits[widx3];
  wire occ_e = vld_bits[exc_eff_idx] | exc_bits[exc_eff_idx];

  wire slots_free = (!use0 | ~occ0) &
                    (!use1 | ~occ1) &
                    (!use2 | ~occ2) &
                    (!use3 | ~occ3) &
                    (~(fetch_exc_vld & exc_keep) | ~occ_e);

  // Beat address must be 4B aligned (word-aligned fetch beat).
  wire fetch_align = (fetch_addr[1:0] == 2'b00);

  // A beat is accepted only when not clearing and all retained target slots
  // are free.  (fetch_ready is independent of fetch_valid; source holds addr.)
  assign fetch_ready = cpurst_b & ~flush & slots_free & fetch_align;

  // -------------------------------------------------------------------------
  // Release address decode
  // -------------------------------------------------------------------------
  wire [PC_W-3:0] rel_waddr = rel_addr[PC_W-1:2];
  wire [IDX_W-1:0] rel_base_idx = rel_waddr[IDX_W-1:0];
  wire rel_align = (rel_addr[1:0] == 2'b00);

  // -------------------------------------------------------------------------
  // Sequential state update
  // -------------------------------------------------------------------------
  integer ri;

  always @(posedge clk or negedge cpurst_b) begin
    if (!cpurst_b) begin
      vld_bits <= {CAP_WORDS{1'b0}};
      exc_bits <= {CAP_WORDS{1'b0}};
    end else if (flush) begin
      vld_bits <= {CAP_WORDS{1'b0}};
      exc_bits <= {CAP_WORDS{1'b0}};
    end else begin
      // ---- release frame words (combinational handshake side effect) ----
      // Only clear a slot whose tag matches the released address (immune to
      // any stale/aliased slot); indices wrap modulo CAP_WORDS naturally.
      if (rel_valid && rel_align) begin
        for (ri = 0; ri < 16; ri = ri + 1) begin
          if (ri < rel_nwords) begin
            if (tag[rel_base_idx + ri[IDX_W-1:0]] ==
                (rel_waddr + {{(PC_W-6){1'b0}}, ri[3:0]})) begin
              vld_bits[rel_base_idx + ri[IDX_W-1:0]] <= 1'b0;
              exc_bits[rel_base_idx + ri[IDX_W-1:0]] <= 1'b0;
            end
          end
        end
      end

      // ---- accept fetch beat ----
      if (fetch_valid && fetch_ready) begin
        if (use0) begin
          mem[widx0]       <= fetch_data[31:0];
          tag[widx0]       <= bwa0;
          vld_bits[widx0]  <= 1'b1;
          exc_bits[widx0]  <= 1'b0;
        end
        if (use1) begin
          mem[widx1]       <= fetch_data[63:32];
          tag[widx1]       <= bwa1;
          vld_bits[widx1]  <= 1'b1;
          exc_bits[widx1]  <= 1'b0;
        end
        if (use2) begin
          mem[widx2]       <= fetch_data[95:64];
          tag[widx2]       <= bwa2;
          vld_bits[widx2]  <= 1'b1;
          exc_bits[widx2]  <= 1'b0;
        end
        if (use3) begin
          mem[widx3]       <= fetch_data[127:96];
          tag[widx3]       <= bwa3;
          vld_bits[widx3]  <= 1'b1;
          exc_bits[widx3]  <= 1'b0;
        end
        if (fetch_exc_vld && exc_keep) begin
          // exception marker at first missing word (clamped to next_pc when
          // the line beat begins before the bundle start word)
          exc_bits[exc_eff_idx]      <= 1'b1;
          vld_bits[exc_eff_idx]      <= 1'b0;
          tag[exc_eff_idx]           <= exc_eff_addr;
          exc_vec_m[exc_eff_idx]     <= fetch_exc_vec;
        end
      end
    end
  end

  // -------------------------------------------------------------------------
  // Combinational 16-word read window
  // -------------------------------------------------------------------------
  genvar gj;
  generate
    for (gj = 0; gj < 16; gj = gj + 1) begin : g_win
      localparam [IDX_W-1:0] JADD_IDX = gj;
      localparam [PC_W-3:0]  JADD_PC  = gj;
      wire [IDX_W-1:0] j_idx = rd_bidx + JADD_IDX;
      wire [PC_W-3:0]  j_waddr = rd_wbase + JADD_PC;
      wire j_tag_match = (tag[j_idx] == j_waddr);
      assign rd_data[32*gj +: 32]    = mem[j_idx];
      assign rd_vld[gj]              = rd_align & vld_bits[j_idx] & j_tag_match;
      assign rd_exc[gj]              = rd_align & exc_bits[j_idx] & j_tag_match;
      assign rd_exc_vec[5*gj +: 5]   = exc_vec_m[j_idx];
    end
  endgenerate

  // -------------------------------------------------------------------------
  // Occupancy monitor
  // -------------------------------------------------------------------------
  integer oi;
  reg [6:0] occ_r;
  always @(*) begin
    occ_r = 7'd0;
    for (oi = 0; oi < CAP_WORDS; oi = oi + 1)
      occ_r = occ_r + {6'd0, (vld_bits[oi] | exc_bits[oi])};
  end
  assign mon_occ_words = occ_r;

endmodule
