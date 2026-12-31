// ============================================================================
// PENDING P3-C GENERATION -- reference/staged NWISA_FRONTEND ifdef blocks
// P3-D lane delivers these blocks as anchors/spec only.  P3-C owns the
// deterministic generator (core/generator/nwisa_surgery.py) and must
// transcribe these blocks into DO-NOT-EDIT generated markers.
// ============================================================================
// @BLOCK TOP_PORT_LIST_BEGIN
`ifdef NWISA_FRONTEND
  , nwisa_flush
  , nwisa_pcf_create_vld
  , nwisa_pcf_create_data
  , nwisa_bju_pcfifo_id
  , nwisa_bju_pcfifo_vld
  , nwisa_biq_view
  , nwisa_bju_trap_present
  , nwisa_pcf_pop_vld
  , nwisa_pcf_pop_idx
  , nwisa_pcf_create_ready
  , nwisa_pcf_create_idx
  , nwisa_pcf_create_idx_vld
  , nwisa_pcf_pop_pop_vld
  , nwisa_pcf_pop_data
  , nwisa_pcf_full
  , nwisa_cf_valid
  , nwisa_cf_bundle_pc
  , nwisa_cf_bundle_len
  , nwisa_cf_next_bundle_pc
  , nwisa_cf_taken
  , nwisa_cf_kind
  , nwisa_cf_trap_present
  , nwisa_cf_link_vld
  , nwisa_cf_link_dst
  , nwisa_cf_link_value
  , nwisa_cf_link_we
  , nwisa_cf_tgt_raw
  , nwisa_cf_tgt_impl_width
  , nwisa_cf_tgt_hi
  , nwisa_cf_tgt_ok
  , nwisa_cf_tgt_misaligned
  , nwisa_cf_tgt_range_viol
  , nwisa_cf_tgt_canon_viol
  , nwisa_cf_mmu_en
  , nwisa_cf_exc_class_fetch
`endif
// @BLOCK TOP_PORT_LIST_END

// @BLOCK TOP_DECLS_IO_BEGIN
`ifdef NWISA_FRONTEND
input           nwisa_flush;
input   [1:0]    nwisa_pcf_create_vld;
input   [181:0]  nwisa_pcf_create_data;
input   [4:0]    nwisa_bju_pcfifo_id;
input           nwisa_bju_pcfifo_vld;
input   [80:0]   nwisa_biq_view;
input           nwisa_bju_trap_present;
input   [2:0]    nwisa_pcf_pop_vld;
input   [14:0]   nwisa_pcf_pop_idx;
output  [1:0]    nwisa_pcf_create_ready;
output  [9:0]    nwisa_pcf_create_idx;
output  [1:0]    nwisa_pcf_create_idx_vld;
output  [2:0]    nwisa_pcf_pop_pop_vld;
output  [404:0]  nwisa_pcf_pop_data;
output          nwisa_pcf_full;
output          nwisa_cf_valid;
output  [39:0]   nwisa_cf_bundle_pc;
output  [6:0]    nwisa_cf_bundle_len;
output  [39:0]   nwisa_cf_next_bundle_pc;
output          nwisa_cf_taken;
output  [3:0]    nwisa_cf_kind;
output          nwisa_cf_trap_present;
output          nwisa_cf_link_vld;
output  [10:0]   nwisa_cf_link_dst;
output  [39:0]   nwisa_cf_link_value;
output          nwisa_cf_link_we;
output  [63:0]   nwisa_cf_tgt_raw;
output  [7:0]    nwisa_cf_tgt_impl_width;
output  [63:0]   nwisa_cf_tgt_hi;
output          nwisa_cf_tgt_ok;
output          nwisa_cf_tgt_misaligned;
output          nwisa_cf_tgt_range_viol;
output          nwisa_cf_tgt_canon_viol;
output          nwisa_cf_mmu_en;
output  [5:0]    nwisa_cf_exc_class_fetch;
`endif
// @BLOCK TOP_DECLS_IO_END

// @BLOCK TOP_DECLS_WIRE_BEGIN
`ifdef NWISA_FRONTEND
wire            nwisa_flush;
wire    [1:0]  nwisa_pcf_create_vld;
wire    [181:0]  nwisa_pcf_create_data;
wire    [4:0]  nwisa_bju_pcfifo_id;
wire            nwisa_bju_pcfifo_vld;
wire    [80:0]  nwisa_biq_view;
wire            nwisa_bju_trap_present;
wire    [2:0]  nwisa_pcf_pop_vld;
wire    [14:0]  nwisa_pcf_pop_idx;
wire    [1:0]  nwisa_pcf_create_ready;
wire    [9:0]  nwisa_pcf_create_idx;
wire    [1:0]  nwisa_pcf_create_idx_vld;
wire    [2:0]  nwisa_pcf_pop_pop_vld;
wire    [404:0]  nwisa_pcf_pop_data;
wire            nwisa_pcf_full;
wire            nwisa_cf_valid;
wire    [39:0]  nwisa_cf_bundle_pc;
wire    [6:0]  nwisa_cf_bundle_len;
wire    [39:0]  nwisa_cf_next_bundle_pc;
wire            nwisa_cf_taken;
wire    [3:0]  nwisa_cf_kind;
wire            nwisa_cf_trap_present;
wire            nwisa_cf_link_vld;
wire    [10:0]  nwisa_cf_link_dst;
wire    [39:0]  nwisa_cf_link_value;
wire            nwisa_cf_link_we;
wire    [63:0]  nwisa_cf_tgt_raw;
wire    [7:0]  nwisa_cf_tgt_impl_width;
wire    [63:0]  nwisa_cf_tgt_hi;
wire            nwisa_cf_tgt_ok;
wire            nwisa_cf_tgt_misaligned;
wire            nwisa_cf_tgt_range_viol;
wire            nwisa_cf_tgt_canon_viol;
wire            nwisa_cf_mmu_en;
wire    [5:0]  nwisa_cf_exc_class_fetch;
`endif
// @BLOCK TOP_DECLS_WIRE_END

// @BLOCK TOP_BJU_CONNECTIONS_BEGIN
`ifdef NWISA_FRONTEND
  , .nwisa_flush                        (nwisa_flush)
  , .nwisa_pcf_create_vld               (nwisa_pcf_create_vld)
  , .nwisa_pcf_create_data              (nwisa_pcf_create_data)
  , .nwisa_bju_pcfifo_id                (nwisa_bju_pcfifo_id)
  , .nwisa_bju_pcfifo_vld               (nwisa_bju_pcfifo_vld)
  , .nwisa_biq_view                     (nwisa_biq_view)
  , .nwisa_bju_trap_present             (nwisa_bju_trap_present)
  , .nwisa_pcf_pop_vld                  (nwisa_pcf_pop_vld)
  , .nwisa_pcf_pop_idx                  (nwisa_pcf_pop_idx)
  , .nwisa_pcf_create_ready             (nwisa_pcf_create_ready)
  , .nwisa_pcf_create_idx               (nwisa_pcf_create_idx)
  , .nwisa_pcf_create_idx_vld           (nwisa_pcf_create_idx_vld)
  , .nwisa_pcf_pop_pop_vld              (nwisa_pcf_pop_pop_vld)
  , .nwisa_pcf_pop_data                 (nwisa_pcf_pop_data)
  , .nwisa_pcf_full                     (nwisa_pcf_full)
  , .nwisa_cf_valid                     (nwisa_cf_valid)
  , .nwisa_cf_bundle_pc                 (nwisa_cf_bundle_pc)
  , .nwisa_cf_bundle_len                (nwisa_cf_bundle_len)
  , .nwisa_cf_next_bundle_pc            (nwisa_cf_next_bundle_pc)
  , .nwisa_cf_taken                     (nwisa_cf_taken)
  , .nwisa_cf_kind                      (nwisa_cf_kind)
  , .nwisa_cf_trap_present              (nwisa_cf_trap_present)
  , .nwisa_cf_link_vld                  (nwisa_cf_link_vld)
  , .nwisa_cf_link_dst                  (nwisa_cf_link_dst)
  , .nwisa_cf_link_value                (nwisa_cf_link_value)
  , .nwisa_cf_link_we                   (nwisa_cf_link_we)
  , .nwisa_cf_tgt_raw                   (nwisa_cf_tgt_raw)
  , .nwisa_cf_tgt_impl_width            (nwisa_cf_tgt_impl_width)
  , .nwisa_cf_tgt_hi                    (nwisa_cf_tgt_hi)
  , .nwisa_cf_tgt_ok                    (nwisa_cf_tgt_ok)
  , .nwisa_cf_tgt_misaligned            (nwisa_cf_tgt_misaligned)
  , .nwisa_cf_tgt_range_viol            (nwisa_cf_tgt_range_viol)
  , .nwisa_cf_tgt_canon_viol            (nwisa_cf_tgt_canon_viol)
  , .nwisa_cf_mmu_en                    (nwisa_cf_mmu_en)
  , .nwisa_cf_exc_class_fetch           (nwisa_cf_exc_class_fetch)
`endif
// @BLOCK TOP_BJU_CONNECTIONS_END

