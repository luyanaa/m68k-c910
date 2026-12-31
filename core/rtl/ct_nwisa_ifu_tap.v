// ============================================================================
// ct_nwisa_ifu_tap.v -- C910 IFU IF->IP fetch beat tap seam (NWISA frontend)
// ============================================================================
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md §2.7/§3.2/§3.4/§8.1;
//           core/rtl/P3-CONTRACT.md §8.2 (tap verification C6/A7/C8).
// Recon: doc/arch/recon/pass3-recon.md §2.1.1/§7.4.
//
// Chinese documentation: core/rtl/P3-B-REPORT.md (and NWDEC-D2-REPORT.md §1).
//
// ---------------------------------------------------------------------------
// Signal correspondence (verified against the vendor sources; see P3-B-REPORT
// tap verification table for exact file:line citations)
// ---------------------------------------------------------------------------
// Tap point = IFDP registered outputs on the ifdp->ipdp bus of ct_ifu_top.v:
//   ifu_tap_vld          : IP-stage beat valid.  Wire in ct_ifu_top.v is
//                          ipctrl_ipdp_pipe_vld (= ipctrl ip_vld).  ifdp
//                          registers its vpc/halfword outputs on
//                          ifctrl_ifdp_pipedown and ipctrl registers
//                          ifctrl_ipctrl_vld (= if_vld delayed) on the same
//                          edge, so ip_vld is aligned with the ifdp outputs.
//   ifu_tap_vpc_hw[..]   : ifdp_ipdp_vpc[PC_W-2:0] = pcgen_ifdp_pc[PC_W-2:0],
//                          a HALFWORD address (PC[PC_W-1:1]): ct_ifu_pcgen.v
//                          parameter PC_WIDTH=40 (:370), if_pc[38:0] (:487),
//                          line increment if_pc[38:3]+1 (:466-471), and
//                          ct_ifu_ifdp.v:1455-1459.
//   ifu_tap_h1..h8       : 16-bit halfwords from ct_ifu_ifdp half/way outputs
//                          selected by the SAME way signal used by ct_ifu_ipdp
//                          (ipctrl_ipdp_icache_way0_hit, ipdp.v:2478,
//                          hN_data mux ipdp.v:2671-2678).  ifdp splits the
//                          128-bit line as half1 = data[127:112] (lowest
//                          address), ..., half8 = data[15:0]
//                          (ct_ifu_ifdp.v:893-935).  ipdp rotates the line by
//                          vpc[2:0] (vpc_onehot, ipdp.v:3675-3679), proving
//                          h1 = line offset 0 (program order).
//   ifu_tap_acc_err      : ifdp_ipdp_acc_err (ct_ifu_ifdp.v:355,504,1785) OR
//                          IP-stage MMU permission deny (ipdp_ipctrl_ip_expt_vld,
//                          ct_ifu_ipdp.v:5772) supplied by the splice.
//   ifu_tap_mmu_pgflt    : ifdp_ipdp_mmu_pgflt (ct_ifu_ifdp.v:437,556,1784).
//   ifu_tap_exc_misalign : splice drives it from ifu_tap_vpc_hw[0] (halfword
//                          PC bit0 = byte PC bit1 -> non-4B bundle source);
//                          kept as a port so the standalone D2 tap checks and
//                          any external alignment detector can drive it.
//
// A8 exception beat finding: the C910 IF->IP interface is LINE-granular
// (128-bit / 16 B).  Refill access error is a single transfer-error flag for
// the whole returned line (ct_ifu_ipb.v:583,584,807; ct_ifu_l1_refill.v:670)
// and page fault / permission deny deliver no line data at all.  There is no
// per-word partial-valid mask on this bus, so conservative fetch_wmask=0000
// is exact for exception beats (not an approximation).  Correct attachment to
// the bundle PC is provided by the FAB's exception-marker clamp (rd_base =
// bundle next_pc; ct_nwisa_fab.v:172-181) and proved by the P3-B splice TB
// for line offsets 0/4/8/12, mid-bundle, line-crossing, redirect and stale
// beats.
//
// Canonical output (to ct_nwisa_fab / ct_nwisa_bfi_wrap):
//   fetch_data[8*k+7:8*k] = byte at fetch_addr + k (little-endian lanes;
//                           h1 (lowest address) occupies bytes 0..1)
//   fetch_addr            = 16B line base byte address
//   fetch_wmask           = 4'b1111 normal line beat; 4'b0000 exception beat
//   fetch_exc_vec         = EXC_CLASS provisional mapping: 3=FETCH_MISALIGNED,
//                           2=FETCH_PAGE, 1=FETCH_ACCESS (OQ-8; final
//                           C910-cause <-> EXC_CLASS alignment is Pass 7).
//
// Handshake: fetch_valid does NOT depend combinationally on fetch_ready (FAB
// fetch_ready only depends on its own occupancy/flush state).  On
// fetch_valid && !fetch_ready the splice stalls the vendor IF/IP pipeline so
// the registered ifdp outputs stay stable (see P3-B-REPORT).
// ============================================================================

module ct_nwisa_ifu_tap #(
  parameter PC_W = 40
)(
  // ---- vendor IFU IF->IP tap samples ----
  input                     ifu_tap_vld,
  input  [PC_W-2:0]         ifu_tap_vpc_hw,  // ifdp_ipdp_vpc: halfword PC (PC[PC_W-1:1])
  input  [15:0]             ifu_tap_h1,
  input  [15:0]             ifu_tap_h2,
  input  [15:0]             ifu_tap_h3,
  input  [15:0]             ifu_tap_h4,
  input  [15:0]             ifu_tap_h5,
  input  [15:0]             ifu_tap_h6,
  input  [15:0]             ifu_tap_h7,
  input  [15:0]             ifu_tap_h8,
  input                     ifu_tap_acc_err,
  input                     ifu_tap_mmu_pgflt,
  input                     ifu_tap_exc_misalign,

  // ---- canonical fetch beat (to FAB; fetch_ready is owned by the FAB) ----
  output                    fetch_valid,
  output [127:0]            fetch_data,
  output [PC_W-1:0]         fetch_addr,
  output [3:0]              fetch_wmask,
  output                    fetch_exc_vld,
  output [4:0]              fetch_exc_vec,
  // halfword offset of the fetch PC within the 16B line (diagnostic / Pass 3)
  output [2:0]              tap_line_half_offset
);

  // C910 internal PC is halfword-addressed (PC[PC_W-1:1]); the NWISA
  // canonical beat address is the 16B line base: byte PC = {vpc, 1'b0},
  // line base = byte_pc[PC_W-1:4] << 4 = vpc[PC_W-2:3] << 4.
  // (ct_ifu_pcgen.v:466-471 increments vpc[PC_W-2:3] per 16B line.)
  assign fetch_addr = {ifu_tap_vpc_hw[PC_W-2:3], 4'b0000};
  assign tap_line_half_offset = ifu_tap_vpc_hw[2:0];

  // h1 = lowest-address halfword (bytes 0..1), h8 = highest (bytes 14..15).
  // Each hN is already the 16-bit little-endian halfword value (ifdp splits
  // half1 = data[127:112] ... half8 = data[15:0], so byte 0 of the halfword
  // is bits[7:0] of the value).
  assign fetch_data = {ifu_tap_h8, ifu_tap_h7, ifu_tap_h6, ifu_tap_h5,
                       ifu_tap_h4, ifu_tap_h3, ifu_tap_h2, ifu_tap_h1};

  wire any_exc = ifu_tap_acc_err | ifu_tap_mmu_pgflt | ifu_tap_exc_misalign;

  assign fetch_valid   = ifu_tap_vld;
  // C910 exception beats carry no partial line data (line-granular error);
  // 4'b0000 is exact.  Normal beats always deliver a complete 16B line.
  assign fetch_wmask   = any_exc ? 4'b0000 : 4'b1111;
  assign fetch_exc_vld = ifu_tap_vld & any_exc;
  // Alignment check precedes translation: misaligned > page fault > access.
  assign fetch_exc_vec = (ifu_tap_exc_misalign) ? 5'd3 :  // FETCH_MISALIGNED
                         (ifu_tap_mmu_pgflt)    ? 5'd2 :  // FETCH_PAGE
                         (ifu_tap_acc_err)      ? 5'd1 :  // FETCH_ACCESS
                                                  5'd0;

endmodule
