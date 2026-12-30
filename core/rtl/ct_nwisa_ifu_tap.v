// ============================================================================
// ct_nwisa_ifu_tap.v -- C910 IFU IF->IP fetch beat tap seam (NWISA frontend)
// ============================================================================
// Contract: core/rtl/NWISA-DECODER-CONTRACT.md §2.7 (implementation
// neutrality), §3.2 (128-bit beat), §3.4 (line/page crossing), §8.1 (PC
// semantics); recon: doc/arch/recon/nwisa-frontend-recon.md §2.1/§2.2/§4.
//
// Chinese documentation: core/rtl/NWDEC-D2-REPORT.md.
//
// ---------------------------------------------------------------------------
// Integration seam (Pass 3 deferral)
// ---------------------------------------------------------------------------
// The C910 IFU is RV64/RVC hard-wired (precode queue, ipdecode, IBUF
// halfword/32_start chain).  Per contract §1.3/§10.2 the real IFU splice
// (control-flow/redirect/pcfifo/PC generalization, replacing RVC predecode with
// the NWISA framer) is gated on Pass 3; D2 therefore delivers the fetch-stream
// tap adapter as a standalone new module (zero vendored edits, so the default
// RV64 netlist is bit-identical by construction) and drives validation through
// the canonical beat interface in the testbench.
//
// Vendor signal correspondence (all in the IF->IP registered stage, i.e. the
// `ifdp_ipdp_*` bus between ct_ifu_ifdp and ct_ifu_ipdp, see
// C910_RTL_FACTORY/gen_rtl/ifu/rtl/ct_ifu_ifdp.v:374-441 and
// ct_ifu_top.v:3071-3157; W0/W1 way select = ipctrl_ipdp_icache_way0_hit):
//   ifu_tap_vld          ~ registered IF beat valid (ifctrl_ifdp_pipedown
//                          registered/qualified at the IF->IP boundary)
//   ifu_tap_vpc_hw       = ifdp_ipdp_vpc[38:0]  (C910 PC is HALFWORD addressed:
//                          pcgen increments bit 3 per 16B line and the IF vpc
//                          onehot selects one of 8 halfwords within the line;
//                          see ct_ifu_pcgen.v:467 and ct_ifu_ifdp.v:1425)
//   ifu_tap_h1..h8       = ifdp_ipdp_h{1..8}_inst_high/low_wayX assembled into
//                          16-bit halfwords h1..h8 (h1 = word at the lowest
//                          address in the 16B line, program order; way muxed by
//                          way0_hit in ct_ifu_ipdp.v:2671-2677)
//   ifu_tap_acc_err      = ifdp_ipdp_acc_err (fetch access error)
//   ifu_tap_mmu_pgflt    = ifdp_ipdp_mmu_pgflt (fetch page fault)
//   ifu_tap_exc_misalign = misaligned fetch indication (pcgen/redirect check)
//
// Canonical output (matches ct_nwisa_fab fetch beat port):
//   fetch_data[8*k+7:8*k]  = byte at fetch_addr + k  (little-endian lane order)
//   fetch_addr             = 16B aligned line base byte address
//   fetch_wmask            = 4'b1111 for a normal line beat; 4'b0000 for an
//                            exception beat (conservative: line unavailable).
//                            Pass 3/7 may refine partial-mask exception beats
//                            when C910 bus-return details are mapped.
//   fetch_exc_vec          = EXC_CLASS (OQ-8): 1=FETCH_ACCESS, 2=FETCH_PAGE,
//                            3=FETCH_MISALIGNED.  Provisional mapping from
//                            C910 flags; final C910-cause <-> EXC_CLASS and
//                            CSR mtval/cause alignment is owned by Pass 3/7.
//
// Handshake: fetch_valid = ifu_tap_vld; the FAB's fetch_ready backpressures
// the vendor side (must hold the beat and stall the IF/IP pipeline while
// fetch_valid && !fetch_ready; fetch_valid must not depend combinationally on
// fetch_ready).  No FIFO is inserted here (trivially wired seam; the FAB
// itself is the buffer).  fetch_ready is not an input of this adapter.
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
  // canonical beat address is the 16B line base: byte PC = {vpc, 1'b0}, line
  // base = byte_pc[PC_W-1:4] << 4 = vpc[PC_W-2:3] << 4.
  assign fetch_addr = {ifu_tap_vpc_hw[PC_W-2:3], 4'b0000};
  assign tap_line_half_offset = ifu_tap_vpc_hw[2:0];

  // h1 = lowest-address halfword (bytes 0..1), h8 = highest (bytes 14..15).
  assign fetch_data = {ifu_tap_h8, ifu_tap_h7, ifu_tap_h6, ifu_tap_h5,
                       ifu_tap_h4, ifu_tap_h3, ifu_tap_h2, ifu_tap_h1};

  wire any_exc = ifu_tap_acc_err | ifu_tap_mmu_pgflt | ifu_tap_exc_misalign;

  assign fetch_valid = ifu_tap_vld;
  assign fetch_wmask = any_exc ? 4'b0000 : 4'b1111;
  assign fetch_exc_vld = ifu_tap_vld & any_exc;
  assign fetch_exc_vec = (ifu_tap_exc_misalign) ? 5'd3 :  // FETCH_MISALIGNED
                         (ifu_tap_mmu_pgflt)    ? 5'd2 :  // FETCH_PAGE
                         (ifu_tap_acc_err)      ? 5'd1 :  // FETCH_ACCESS
                                                  5'd0;

endmodule
