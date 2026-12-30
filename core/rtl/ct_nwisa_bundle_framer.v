// ============================================================================
// ct_nwisa_bundle_framer.v -- NWISA Bundle Framer (header -> boundary -> BFI)
// ============================================================================
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md §2 (BFI) and §3.3/§3.4
// Lane:     D2 (BFI / FAB / framer RTL)
//
// Chinese documentation: core/rtl/NWDEC-D2-REPORT.md.
//
// ---------------------------------------------------------------------------
// Function (contract §3.3 exact algorithm)
// ---------------------------------------------------------------------------
// The framer consumes the FAB 16-word read window based at next_pc and emits
// exactly one BFI frame per bundle through a valid/ready handshake:
//
//   1. Wait for the bundle start word at next_pc (4B aligned).  Read the
//      32-bit header: fmt = bits[5:0] (format layout: fmt[5:0], grp_mask
//      bits[20:6], reserved bits[31:21]).
//   2. Look up the generated format table (ct_nwisa_fmt_lut, built from
//      golden_decode_tables.json):
//        fmt in 0..15  -> L = 4 + 4*payload_slots (8,12,16,32,48,60,64 B)
//        fmt >= 16     -> DLC-01 undefinable: emit exactly one special frame
//                         (bf_len_bytes=0, bf_fetch_exc_vld=0,
//                          bf_data[31:0] = header word), then halt framing
//                         until flush/redirect (contract §2.6).
//   3. Wait until all L/4 consecutive words at next_pc + 4*j (j=0..L/4-1)
//      are present in the FAB.  Line/page crossing is handled by the FAB's
//      address-indexed slots: the framer only reads consecutive word
//      addresses (contract §3.4).
//      * If the start word is missing but marked as a fetch exception:
//        emit a fetch-exc frame with len=0, vec=EXC_CLASS, halt.
//      * If the header is valid but a later word in the bundle is marked as a
//        fetch exception: emit a fetch-exc frame with bf_len_bytes=L,
//        bf_fetch_exc_vld=1, vec=EXC_CLASS, data=0, halt.
//        A partially fetched bundle is never delivered as a normal frame.
//   4. Assemble bf_data as the little-endian byte stream of the words
//      (word j at bf_data[32*j+31:32*j]); bf_len_bytes=L; bf_pc=next_pc;
//      bf_fetch_exc_vld=0; bits >= 8*L are driven 0.
//   5. Hold the frame until bf_ready handshake.  The framer asserts rel_valid
//      (to the FAB) on the handshake edge so frame words are released only
//      after the handshake completes; next_pc advances by L.  The payload is
//      stable while bf_valid && !bf_ready because the FAB cannot overwrite or
//      release valid slots.
//   6. flush (or a control-flow redirect) clears framing state and halt;
//      next_pc restarts from redirect_pc if redirect_vld else restart_pc.
//      No BFI transfer occurs in the clear cycle (bf_valid is gated).
//
// Redirect PC misalignment (contract §2.4 / OQ-11): if next_pc[1:0] != 2'b00
// the framer emits a len=0 fetch-exc frame with bf_pc=next_pc,
// vec=FETCH_MISALIGNED(3), then halts until the next flush/redirect.
//
// BFI special cases (contract §2.5/§2.6 / OQ-11): bf_len_bytes==0 occurs only
// for (a) DLC-01 special frame (bf_fetch_exc_vld=0, bf_data[31:0]=header) and
// (b) fetch-exc frame with header unknown (bf_fetch_exc_vld=1, data=0).
//
// Reset: cpurst_b clears FAB/framer state.  boot_pc is sampled on the first
// cycle after reset release; the wrapper supplies it (BFI does not define the
// reset PC source, contract §3.4).
//
// CF/prediction (Pass 3/5 dependency): no branch prediction or CF execution
// lives here.  redirect_vld/redirect_pc/flush/restart_pc are the clean
// interface provisions; actual CF semantics are outside D2.
// ============================================================================

module ct_nwisa_bundle_framer #(
  parameter PC_W = 40
)(
  input                     clk,
  input                     cpurst_b,

  // ---- restart / clear controls ----
  input                     flush,             // clear from wrapper (suppresses BFI valid)
  input                     redirect_vld,      // redirect entry (already accompanied by flush)
  input  [PC_W-1:0]         redirect_pc,
  input  [PC_W-1:0]         restart_pc,        // restart PC for flush without redirect
  input  [PC_W-1:0]         boot_pc,           // initial PC sampled first cycle after reset

  // ---- FAB 16-word read window (rd_base = next_pc) ----
  output [PC_W-1:0]         fab_rd_base,
  input  [511:0]            fab_rd_data,
  input  [15:0]             fab_rd_vld,
  input  [15:0]             fab_rd_exc,
  input  [79:0]             fab_rd_exc_vec,

  // ---- FAB release (same edge as BFI handshake) ----
  output                    rel_valid,
  output [PC_W-1:0]         rel_addr,
  output [4:0]              rel_nwords,

  // ---- BFI producer signals (contract §2.1) ----
  output                    bf_valid,
  input                     bf_ready,
  output [511:0]            bf_data,
  output [6:0]              bf_len_bytes,
  output [PC_W-1:0]         bf_pc,
  output                    bf_fetch_exc_vld,
  output [4:0]              bf_fetch_exc_vec,

  // ---- monitor / observability ----
  output                    mon_halted,
  output [PC_W-1:0]         mon_next_pc
);

  // -------------------------------------------------------------------------
  // Format length lookup (generated from frozen golden JSON)
  // -------------------------------------------------------------------------
  wire [5:0] hdr_fmt = fab_rd_data[5:0];
  wire       lut_valid;
  wire [6:0] lut_len;
  wire [4:0] lut_nwords;

  ct_nwisa_fmt_lut u_fmt_lut (
    .fmt       (hdr_fmt),
    .valid     (lut_valid),
    .len_bytes (lut_len),
    .nwords    (lut_nwords)
  );

  // -------------------------------------------------------------------------
  // Framer state
  // -------------------------------------------------------------------------
  reg [PC_W-1:0] next_pc;
  reg            init_done;
  reg            halted;

  wire clear = flush | redirect_vld;

  assign fab_rd_base = next_pc;
  assign mon_halted  = halted;
  assign mon_next_pc = next_pc;

  // -------------------------------------------------------------------------
  // Ordered scan of the payload words for the current header
  // -------------------------------------------------------------------------
  // L/4 words in total including the header at word 0.  We look for the FIRST
  // word j in 1..nwords-1 that is neither valid nor exc: that is the first
  // incomplete position.  If it is an exc marker -> mid-bundle exception; if
  // neither valid nor exc -> wait for more fetch beats.
  wire [4:0] cur_nwords = lut_nwords;

  integer sj;
  reg        scan_found;
  reg        scan_is_exc;
  reg [4:0]  scan_vec;

  always @(*) begin
    scan_found  = 1'b0;
    scan_is_exc = 1'b0;
    scan_vec    = 5'd0;
    for (sj = 1; sj < 16; sj = sj + 1) begin
      if ((sj < cur_nwords) && !scan_found) begin
        if (!fab_rd_vld[sj]) begin
          scan_found  = 1'b1;
          scan_is_exc = fab_rd_exc[sj];
          scan_vec    = fab_rd_exc_vec[5*sj +: 5];
        end
      end
    end
  end

  // -------------------------------------------------------------------------
  // Frame classification (combinational, one frame per bundle)
  // -------------------------------------------------------------------------
  // Priority:
  //  1. misaligned next_pc                 -> misaligned fetch-exc, len=0
  //  2. header valid & fmt unassigned      -> DLC-01, len=0, data[31:0]=header
  //  3. header valid & mid-bundle exc      -> fetch-exc, len=L
  //  4. header valid & all words valid     -> normal frame, len=L
  //  5. header missing & exc at start word -> fetch-exc, len=0
  //  6. otherwise                          -> wait
  wire misaligned   = (next_pc[1:0] != 2'b00);
  wire hdr_valid    = fab_rd_vld[0];
  wire hdr_exc      = fab_rd_exc[0];
  wire fmt_ok       = lut_valid;                  // lut is valid only for fmt 0..15
  wire payload_ok   = ~scan_found;
  wire payload_exc  = scan_found & scan_is_exc;

  wire f_normal     = ~halted & init_done & ~misaligned & ~clear &
                      hdr_valid & fmt_ok & payload_ok;
  wire f_dlc01      = ~halted & init_done & ~misaligned & ~clear &
                      hdr_valid & ~fmt_ok;
  wire f_exc_known  = ~halted & init_done & ~misaligned & ~clear &
                      hdr_valid & fmt_ok & payload_exc;
  wire f_exc_unknown= ~halted & init_done & ~misaligned & ~clear &
                      ~hdr_valid & hdr_exc;
  wire f_misalign   = ~halted & init_done & misaligned & ~clear;

  wire frame_any = f_normal | f_dlc01 | f_exc_known | f_exc_unknown | f_misalign;

  // halt-after-handshake kinds (framing stops on these frames)
  wire frame_halt = f_dlc01 | f_exc_known | f_exc_unknown | f_misalign;

  // frame length: normal / mid-bundle-exc use the fmt table length; others 0
  wire [6:0] frame_len = (f_normal | f_exc_known) ? lut_len : 7'd0;

  // words to release on handshake
  wire [4:0] frame_rel_words = f_normal ? cur_nwords :
                               f_exc_known ? cur_nwords :
                               (f_dlc01 | f_exc_unknown) ? 5'd1 :
                               5'd0; // misaligned frame consumes no FAB word

  assign bf_valid      = frame_any;
  assign bf_pc         = next_pc;
  assign bf_len_bytes  = frame_len;
  assign bf_fetch_exc_vld = f_misalign | f_exc_known | f_exc_unknown;
  assign bf_fetch_exc_vec = f_misalign     ? 5'd3 :          // FETCH_MISALIGNED
                            f_exc_known    ? scan_vec :
                            f_exc_unknown  ? fab_rd_exc_vec[4:0] :
                                             5'd0;

  // -------------------------------------------------------------------------
  // bf_data assembly (little-endian byte stream, word j at bits[32*j +: 32])
  // -------------------------------------------------------------------------
  integer wj;
  reg [511:0] data_r;
  always @(*) begin
    data_r = 512'd0;
    if (f_normal) begin
      for (wj = 0; wj < 16; wj = wj + 1) begin
        if (wj < cur_nwords)
          data_r[32*wj +: 32] = fab_rd_data[32*wj +: 32];
      end
    end else if (f_dlc01) begin
      // DLC-01 special frame carries the offending header word at [31:0]
      data_r[31:0] = fab_rd_data[31:0];
    end
    // fetch-exc frames: data is don't-care; drive 0 for determinism
  end
  assign bf_data = data_r;

  // -------------------------------------------------------------------------
  // Handshake / release / sequential update
  // -------------------------------------------------------------------------
  wire bf_fire = bf_valid & bf_ready;

  assign rel_valid  = bf_fire & (frame_rel_words != 5'd0);
  assign rel_addr   = next_pc;
  assign rel_nwords = frame_rel_words;

  // advance length zero-extended to PC_W
  wire [PC_W-1:0] len_ext = {{(PC_W-7){1'b0}}, frame_len};
  wire [PC_W-1:0] next_pc_plus_len = next_pc + len_ext;

  always @(posedge clk or negedge cpurst_b) begin
    if (!cpurst_b) begin
      next_pc   <= {PC_W{1'b0}};
      init_done <= 1'b0;
      halted    <= 1'b0;
    end else if (clear) begin
      next_pc   <= redirect_vld ? redirect_pc : restart_pc;
      init_done <= 1'b1;
      halted    <= 1'b0;
    end else if (!init_done) begin
      next_pc   <= boot_pc;
      init_done <= 1'b1;
      halted    <= 1'b0;
    end else if (bf_fire) begin
      if (frame_halt)
        halted <= 1'b1;
      else
        next_pc <= next_pc_plus_len;
    end
  end

endmodule
