// ============================================================================
// ct_nwisa_rob_pc.v -- NWISA ROB retire-slot PC recovery (P3-C, combinational)
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md section 3.4 (ROB PC recovery / return
// points), section 5.2 (retire PC formula, 3 parallel slots, no IR_LENGTH /
// pc_offset dependency).
//
// Formulas (byte PC domain, PC_W bits):
//   cur_pc_i       = MMT[ref_i].bundle_pc[PC_W-1:0]   (every piece, no increment)
//   seq_pc_i       = bundle_pc + bundle_len (mod 2^PC_W)
//   cf_kind_i      = MMT[ref_i].cf_kind
//   trap_present_i = MMT[ref_i].trap_present
//   macro_next_i   = (sideband_i.last && sideband_i.pcfifo_vld &&
//                     cf_kind_i != SEQ && pcfifo_cmplt_i)
//                    ? pcfifo_next_pc_i : seq_pc_i
//   next_bundle_i  = sideband_i.last ? macro_next_i : bundle_pc (non-last
//                    "next" is not architectural; next_vld_i = last)
//   trap_pc_i      = macro_next_i      (when trap_present_i)
//   fault_pc_i     = bundle_pc_i       (re-execute bundle entry)
//
// Sideband field slices (frozen 26-bit layout, LSB-first):
//   [7:0]   isa_meta_ref
//   [13:8]  group_seq
//   [14]    first
//   [15]    last
//   [19:16] fault_slot
//   [20]    pcfifo_vld
//   [25:21] pcfifo_id
// MMT 99-bit entry slices (frozen ISA_META_CORE_FIELDS):
//   [63:0] bundle_pc, [70:64] bundle_len, [96:93] cf_kind, [97] trap_present.
//
// No legacy IR_LENGTH / pc_offset / halfword addend appears here.
// ============================================================================
module ct_nwisa_rob_pc #(
  parameter PC_W  = 40,
  parameter SB_W  = 26,
  parameter MMT_W = 99
)(
  input  [3*SB_W-1:0]     retire_sb,       // slot 0..2 sideband
  input  [2:0]            slot_vld,
  input  [3*MMT_W-1:0]    mmt_rd_data,     // MMT[ref_i] (0 when unallocated)
  input  [3*PC_W-1:0]     pcfifo_next_pc,  // resolved next_bundle_pc per slot
  input  [2:0]            pcfifo_cmplt,    // completion valid per slot
  output [3*PC_W-1:0]     cur_pc,
  output [3*PC_W-1:0]     next_bundle_pc,
  output [3*PC_W-1:0]     fault_pc,
  output [3*PC_W-1:0]     trap_pc,
  output [3*PC_W-1:0]     seq_pc,
  output [3*4-1:0]        cf_kind,
  output [2:0]            trap_present,
  output [2:0]            next_vld,
  output [2:0]            last,
  output [2:0]            first,
  output [2:0]            pcfifo_vld,
  output [3*5-1:0]        pcfifo_id,
  output [3*8-1:0]        isa_meta_ref,
  output [2:0]            ref_invalid
);

localparam [3:0] CF_SEQ = 0;
localparam LEN_LO = 64;
localparam LEN_W = 7;
localparam CF_LO = 93;
localparam CF_W  = 4;
localparam TRAP_BIT = 97;

genvar gi;
generate
  for (gi = 0; gi < 3; gi = gi + 1) begin : g_slot
    wire [SB_W-1:0]  sb   = retire_sb[gi*SB_W +: SB_W];
    wire [MMT_W-1:0] mmt  = mmt_rd_data[gi*MMT_W +: MMT_W];
    wire [PC_W-1:0]  pc   = mmt[PC_W-1:0];
    wire [6:0]       blen = mmt[LEN_LO +: LEN_W];
    wire [3:0]       cfk  = mmt[CF_LO +: CF_W];
    wire             trp  = mmt[TRAP_BIT];
    wire             last_i = sb[15];
    wire             pcfv = sb[20];
    wire [7:0]       ref_i  = sb[7:0];

    // zero-extend 7-bit bundle_len into PC_W bits (PC_W >= 40 >= 7)
    wire [PC_W-1:0] blen_ext = {{(PC_W-LEN_W){1'b0}}, blen};
    wire [PC_W-1:0] seq = pc + blen_ext;

    wire use_pcf = last_i && pcfv && (cfk != CF_SEQ) && pcfifo_cmplt[gi];
    wire [PC_W-1:0] pcf_next = pcfifo_next_pc[gi*PC_W +: PC_W];
    wire [PC_W-1:0] macro_next = use_pcf ? pcf_next : seq;
    wire [PC_W-1:0] nxt = last_i ? macro_next : pc;

    assign cur_pc[gi*PC_W +: PC_W]          = pc;
    assign next_bundle_pc[gi*PC_W +: PC_W]  = nxt;
    assign fault_pc[gi*PC_W +: PC_W]        = pc;
    assign trap_pc[gi*PC_W +: PC_W]         = macro_next;
    assign seq_pc[gi*PC_W +: PC_W]          = seq;
    assign cf_kind[gi*4 +: 4]               = cfk;
    assign trap_present[gi]                 = trp;
    assign next_vld[gi]                     = last_i;
    assign last[gi]                         = last_i;
    assign first[gi]                        = sb[14];
    assign pcfifo_vld[gi]                   = pcfv;
    assign pcfifo_id[gi*5 +: 5]             = sb[25:21];
    assign isa_meta_ref[gi*8 +: 8]          = ref_i;
    assign ref_invalid[gi]                  = slot_vld[gi] && (ref_i == 8'd0);
    wire _unused_sb = &{1'b0, sb[19:16], sb[13:8]};
  end
endgenerate


endmodule
