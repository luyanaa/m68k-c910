// ============================================================================
// tb_p3d_biq_consume.v -- P3-D BIQ-view consumption integration TB
// ============================================================================
// Instantiates ct_nwisa_bju_pcfifo + ct_nwisa_bju_arm and drives the frozen
// 81-bit NWISA BIQ view (§7.1) through a small behavioural BIQ-view driver
// (pack_biq function).  Verifies the end-to-end IU flow:
//   macro metadata -> pcfifo create (pre-uop, pcfifo_id == create_idx)
//   -> BJU read by pcfifo_id -> arm consumes BIQ view + pcfifo record
//   -> arm CF metadata / link / tokens -> cmplt writeback into pcfifo
//   -> retire pop returns wide record with rec_cmplt/next_pc/taken and all
//      static fields intact (no 48-bit truncation).
// Also: non-CF macro creates zero pcfifo entry; guard fields equality between
// pcfifo record and BIQ view; flush atomic clear + low-idx reuse.
// ============================================================================
`timescale 1ns/1ps

module tb_p3d_biq_consume;
  localparam PC_W = 40;
  localparam PCF_DEPTH = 32;
  localparam PCF_ID_W = 5;
  localparam STATIC_W = PC_W + 51;
  localparam POP_W = 2*PC_W + 55;

  // pop record bit positions (frozen header of ct_nwisa_bju_pcfifo.v)
  localparam POP_REC_FLUSH = 2*PC_W + 54;
  localparam POP_REC_CMPLT = 2*PC_W + 53;
  localparam POP_REC_VLD   = 2*PC_W + 52;
  localparam POP_NEXT_LO   = PC_W + 52;
  localparam POP_TAKEN     = PC_W + 51;
  localparam POP_PC_LO     = 51;
  localparam POP_LEN_LO    = 44;
  localparam POP_CF_LO     = 40;
  localparam POP_GVLD      = 39;
  localparam POP_GPRED_LO  = 34;
  localparam POP_BHT       = 33;
  localparam POP_CHK_LO    = 8;
  localparam POP_REF_LO    = 0;

  reg clk;
  reg cpurst_b;

  // ---- pcfifo interface ----
  reg flush;
  reg [1:0] create_vld;
  wire [1:0] create_ready;
  reg [2*STATIC_W-1:0] create_data;
  wire [2*PCF_ID_W-1:0] create_idx;
  wire [1:0] create_idx_vld;
  reg bju_rd_en;
  reg [PCF_ID_W-1:0] bju_rd_idx;
  wire bju_rd_vld;
  wire [STATIC_W-1:0] bju_rd_data;
  wire bju_rd_cmplt;
  reg special_rd_en;
  reg [PCF_ID_W-1:0] special_rd_idx;
  wire special_rd_vld;
  wire [STATIC_W-1:0] special_rd_data;
  wire special_rd_cmplt;
  wire [PC_W-1:0] mon_bundle_pc;
  wire mon_cmplt_guard_pred_vld;
  reg [2:0] pop_vld;
  reg [3*PCF_ID_W-1:0] pop_idx;
  wire [2:0] pop_pop_vld;
  wire [3*POP_W-1:0] pop_data;
  wire full;

  // ---- arm interface ----
  reg [80:0] biq;
  reg use_direct_pcf;
  reg [STATIC_W-1:0] direct_pcf;
  wire [STATIC_W-1:0] arm_pcf_rec =
      use_direct_pcf ? direct_pcf : bju_rd_data;
  reg [63:0] src0_value;
  reg mmu_en;
  reg guard_taken_i;
  reg trap_present_i;
  reg valid_i;
  reg [4:0] pcfifo_id_i;
  wire [PC_W-1:0] bundle_pc;
  wire [6:0] bundle_len;
  wire [PC_W-1:0] next_bundle_pc;
  wire taken;
  wire [3:0] cf_kind;
  wire trap_present;
  wire guard_vld_o;
  wire [4:0] guard_pred_o;
  wire bht_pred_o;
  wire [24:0] chk_idx_o;
  wire [7:0] macro_ref_o;
  wire [7:0] isa_meta_ref_o;
  wire [10:0] biq_src0_desc;
  wire mon_view_consistent;
  wire link_vld;
  wire [10:0] link_dst;
  wire [PC_W-1:0] link_value;
  wire link_we;
  wire [63:0] tgt_raw;
  wire [7:0] tgt_impl_width;
  wire [63:0] tgt_hi;
  wire tgt_ok;
  wire tgt_misaligned;
  wire tgt_range_viol;
  wire tgt_canon_viol;
  wire mmu_en_o;
  wire [5:0] exc_class_fetch;
  wire arm_cmplt_vld;
  wire [4:0] arm_cmplt_idx;
  wire [PC_W-1:0] arm_cmplt_next_pc;
  wire arm_cmplt_taken;

  ct_nwisa_bju_pcfifo #(
    .PC_W(PC_W), .PCF_DEPTH(PCF_DEPTH), .CHK_IDX_W(25),
    .PCF_ID_W(PCF_ID_W)
  ) u_pcf (
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush),
    .create_vld(create_vld), .create_ready(create_ready),
    .create_data(create_data), .create_idx(create_idx),
    .create_idx_vld(create_idx_vld),
    .bju_rd_en(bju_rd_en), .bju_rd_idx(bju_rd_idx),
    .bju_rd_vld(bju_rd_vld), .bju_rd_data(bju_rd_data),
    .bju_rd_cmplt(bju_rd_cmplt),
    .special_rd_en(special_rd_en), .special_rd_idx(special_rd_idx),
    .special_rd_vld(special_rd_vld), .special_rd_data(special_rd_data),
    .special_rd_cmplt(special_rd_cmplt),
    .cmplt_vld(arm_cmplt_vld), .cmplt_idx(arm_cmplt_idx),
    .cmplt_next_pc(arm_cmplt_next_pc), .cmplt_taken(arm_cmplt_taken),
    .mon_bundle_pc(mon_bundle_pc),
    .mon_cmplt_guard_pred_vld(mon_cmplt_guard_pred_vld),
    .pop_vld(pop_vld), .pop_idx(pop_idx),
    .pop_pop_vld(pop_pop_vld), .pop_data(pop_data), .full(full)
  );

  ct_nwisa_bju_arm #(
    .PC_W(PC_W), .CANON_PRED_MODE(0)
  ) u_arm (
    .biq(biq), .pcf_rec(arm_pcf_rec), .src0_value(src0_value),
    .mmu_en(mmu_en), .guard_taken_i(guard_taken_i),
    .trap_present_i(trap_present_i), .valid_i(valid_i),
    .pcfifo_id_i(pcfifo_id_i),
    .bundle_pc(bundle_pc), .bundle_len(bundle_len),
    .next_bundle_pc(next_bundle_pc), .taken(taken),
    .cf_kind(cf_kind), .trap_present(trap_present),
    .guard_vld_o(guard_vld_o), .guard_pred_o(guard_pred_o),
    .bht_pred_o(bht_pred_o), .chk_idx_o(chk_idx_o),
    .macro_ref_o(macro_ref_o), .isa_meta_ref_o(isa_meta_ref_o),
    .biq_src0_desc(biq_src0_desc),
    .mon_view_consistent(mon_view_consistent),
    .link_vld(link_vld), .link_dst(link_dst),
    .link_value(link_value), .link_we(link_we),
    .tgt_raw(tgt_raw), .tgt_impl_width(tgt_impl_width), .tgt_hi(tgt_hi),
    .tgt_ok(tgt_ok), .tgt_misaligned(tgt_misaligned),
    .tgt_range_viol(tgt_range_viol), .tgt_canon_viol(tgt_canon_viol),
    .mmu_en_o(mmu_en_o), .exc_class_fetch(exc_class_fetch),
    .cmplt_vld(arm_cmplt_vld), .cmplt_idx(arm_cmplt_idx),
    .cmplt_next_pc(arm_cmplt_next_pc), .cmplt_taken(arm_cmplt_taken)
  );

  initial clk = 1'b0;
  always #5 clk = ~clk;

  // ---- behavioural BIQ-view driver (frozen §7.1 layout) ----
  // Note §7.1 prints bundle_len [80:73] with width 7 and NWISA_BIQ_W=81;
  // bit 73 is pred_hint[1], so the self-consistent 7-bit slice is [80:74].
  function [80:0] make_biq;
    input [7:0] ref;
    input [3:0] cf;
    input [31:0] imm;
    input src0_vld;
    input [5:0] src0_idx;
    input [3:0] src0_cls;
    input dst_vld;
    input [5:0] dst_idx;
    input [3:0] dst_cls;
    input gvld;
    input [4:0] gpred;
    input [1:0] phint;
    input [6:0] blen;
    begin
      make_biq = {blen, phint, gpred, gvld,
                  {dst_vld, dst_idx, dst_cls},
                  {src0_vld, src0_idx, src0_cls},
                  imm, cf, ref};
    end
  endfunction

  // static record LSB-first (§6.2)
  function [STATIC_W-1:0] make_static;
    input [PC_W-1:0] pc;
    input [6:0] len;
    input [3:0] cf;
    input gvld;
    input [4:0] gpred;
    input bht;
    input [24:0] chk;
    input [7:0] ref;
    begin
      make_static = {ref, chk, bht, gpred, gvld, cf, len, pc};
    end
  endfunction

  integer checks, errors;
  task chk64;
    input [63:0] got;
    input [63:0] exp;
    input [255:0] label;
    begin
      checks = checks + 1;
      if (got !== exp) begin
        errors = errors + 1;
        $display("MISMATCH %0s got=%h exp=%h t=%0t", label, got, exp, $time);
      end
    end
  endtask

  task idle;
    begin
      flush = 1'b0;
      create_vld = 2'b00;
      create_data = {2*STATIC_W{1'b0}};
      bju_rd_en = 1'b0;
      bju_rd_idx = {PCF_ID_W{1'b0}};
      special_rd_en = 1'b0;
      special_rd_idx = {PCF_ID_W{1'b0}};
      pop_vld = 3'b000;
      pop_idx = {3*PCF_ID_W{1'b0}};
      biq = 81'b0;
      use_direct_pcf = 1'b0;
      direct_pcf = {STATIC_W{1'b0}};
      src0_value = 64'b0;
      mmu_en = 1'b0;
      guard_taken_i = 1'b1;
      trap_present_i = 1'b0;
      valid_i = 1'b0;
      pcfifo_id_i = 5'b0;
    end
  endtask

  // create one entry and return idx (expect 0 or given) on current cycle
  task create_entry;
    input [STATIC_W-1:0] rec;
    output [4:0] idx_out;
    begin
      @(negedge clk);
      idle();
      create_vld = 2'b01;
      create_data = rec;
      #1;
      chk64(create_ready, 3, "create_ready");
      chk64(create_idx_vld, 1, "create_idx_vld");
      idx_out = create_idx[4:0];
      @(posedge clk);
      #1;
    end
  endtask

  // pop single slot 0 and extract rec (idle applied after)
  reg [4:0] id0, id1;
  reg [2:0] got_popv;
  reg [POP_W-1:0] prec;
  reg [PC_W-1:0] exp_pc, exp_next, exp_link;
  reg [6:0] exp_len;
  reg [3:0] exp_cf;
  integer k;
  reg [STATIC_W-1:0] st_a, st_b;
  reg [80:0] bq;
  reg [4:0] wrong_idx;

  initial begin
    checks = 0;
    errors = 0;
    idle();
    cpurst_b = 1'b1;
    #1 cpurst_b = 1'b0;
    #11 cpurst_b = 1'b1;
    @(negedge clk);

    // ======================================================================
    // Case 1: direct JMP, guard metadata + completion writeback + pop record
    // ======================================================================
    exp_pc = 40'h80000000;
    exp_len = 7'd16;
    exp_cf = 4'd2;
    st_a = make_static(exp_pc, exp_len, exp_cf, 1'b1, 5'd5, 1'b1,
                       25'h0ABCDE, 8'h11);
    create_entry(st_a, id0);
    chk64(id0, 0, "case1 create_idx0");
    // BJU read + arm + completion writeback on same cycle (combinational
    // read feeds arm; arm cmplt feeds pcfifo input at the edge)
    @(negedge clk);
    idle();
    bju_rd_en = 1'b1;
    bju_rd_idx = id0;
    pcfifo_id_i = id0;
    valid_i = 1'b1;
    trap_present_i = 1'b1;
    biq = make_biq(8'h11, 4'd2, 32'h00000020, 1'b0, 6'd0, 4'd0,
                   1'b0, 6'd0, 4'd0, 1'b1, 5'd5, 2'b01, exp_len);
    #1;
    chk64(bju_rd_vld, 1, "case1 bju_rd_vld");
    chk64(bju_rd_cmplt, 0, "case1 pre-cmplt=0");
    chk64(bju_rd_data, st_a, "case1 static read exact");
    chk64(mon_view_consistent, 1, "case1 view consistent");
    chk64(bundle_pc, exp_pc, "case1 arm bundle_pc");
    chk64(bundle_len, exp_len, "case1 arm bundle_len");
    chk64(cf_kind, exp_cf, "case1 arm cf_kind");
    chk64(guard_vld_o, 1, "case1 guard_vld");
    chk64(guard_pred_o, 5, "case1 guard_pred");
    chk64(bht_pred_o, 1, "case1 bht_pred");
    chk64(macro_ref_o, 8'h11, "case1 macro_ref");
    chk64(next_bundle_pc, 40'h80000020, "case1 next_pc");
    chk64(taken, 1, "case1 taken");
    chk64(tgt_raw, 64'h0000000080000020, "case1 tgt_raw");
    chk64(tgt_misaligned, 0, "case1 misalign");
    chk64(tgt_ok, 1, "case1 ok");
    chk64(exc_class_fetch, 0, "case1 exc=0");
    chk64(link_vld, 0, "case1 link_vld=0");
    chk64(link_value, 40'h80000010, "case1 link_value");
    chk64(trap_present, 1, "case1 trap_present");
    chk64(arm_cmplt_vld, 1, "case1 cmplt_vld");
    chk64(arm_cmplt_idx, 0, "case1 cmplt_idx");
    chk64(arm_cmplt_next_pc, 40'h80000020, "case1 cmplt_next");
    chk64(arm_cmplt_taken, 1, "case1 cmplt_taken");
    @(posedge clk);
    #1;
    // pop entry, check completed wide record
    @(negedge clk);
    idle();
    pop_vld = 3'b001;
    pop_idx[4:0] = id0;
    #1;
    chk64(pop_pop_vld, 3'b001, "case1 pop_vld");
    prec = pop_data[0 +: POP_W];
    chk64(prec[POP_REC_VLD], 1, "case1 pop rec_vld");
    chk64(prec[POP_REC_CMPLT], 1, "case1 pop rec_cmplt");
    chk64(prec[POP_REC_FLUSH], 0, "case1 pop rec_flush");
    chk64(prec[POP_NEXT_LO +: PC_W], 40'h80000020, "case1 pop next_pc");
    chk64(prec[POP_TAKEN], 1, "case1 pop taken");
    chk64(prec[POP_PC_LO +: PC_W], exp_pc, "case1 pop bundle_pc");
    chk64(prec[POP_LEN_LO +: 7], exp_len, "case1 pop bundle_len");
    chk64(prec[POP_CF_LO +: 4], exp_cf, "case1 pop cf_kind");
    chk64(prec[POP_GVLD], 1, "case1 pop guard_vld");
    chk64(prec[POP_GPRED_LO +: 5], 5'd5, "case1 pop guard_pred");
    chk64(prec[POP_BHT], 1, "case1 pop bht_pred");
    chk64(prec[POP_CHK_LO +: 25], 25'h0ABCDE, "case1 pop chk_idx");
    chk64(prec[POP_REF_LO +: 8], 8'h11, "case1 pop macro_ref");
    chk64(mon_cmplt_guard_pred_vld, 1, "case1 mon cmplt guard vld");
    @(posedge clk);
    #1;

    // ======================================================================
    // Case 2: direct CALL link value / link_dst from BIQ dst / guard stub
    // ======================================================================
    exp_pc = 40'hFFFFFFFFF0;
    exp_len = 7'd16;
    exp_cf = 4'd3; // CALL
    st_b = make_static(exp_pc, exp_len, exp_cf, 1'b0, 5'd0, 1'b0,
                       25'h155555, 8'h22);
    create_entry(st_b, id1);
    chk64(id1, 0, "case2 create_idx reuse0");
    @(negedge clk);
    idle();
    bju_rd_en = 1'b1;
    bju_rd_idx = id1;
    pcfifo_id_i = id1;
    valid_i = 1'b1;
    guard_taken_i = 1'b1;
    // call direct offset 0x10; dst=r31 INT (vld=1 idx=31 class=0)
    biq = make_biq(8'h22, 4'd3, 32'h00000010, 1'b0, 6'd0, 4'd0,
                   1'b1, 6'd31, 4'd0, 1'b0, 5'd0, 2'b00, exp_len);
    #1;
    chk64(mon_view_consistent, 1, "case2 view consistent");
    chk64(next_bundle_pc, 40'h0000_0000, "case2 wrap next_pc");
    chk64(taken, 1, "case2 taken");
    chk64(link_vld, 1, "case2 link_vld");
    chk64(link_dst, {1'b1, 6'd31, 4'd0}, "case2 link_dst r31");
    chk64(link_value, 40'h0000_0000, "case2 link_value wrap pc+len");
    chk64(link_we, 1, "case2 link_we");
    chk64(tgt_raw[PC_W-1:0], 40'h0000_0000, "case2 target wrap");
    chk64(arm_cmplt_next_pc, 40'h0000_0000, "case2 cmplt next");
    chk64(arm_cmplt_taken, 1, "case2 cmplt taken");
    @(posedge clk);
    #1;
    @(negedge clk);
    idle();
    pop_vld = 3'b001;
    pop_idx[4:0] = id1;
    #1;
    prec = pop_data[0 +: POP_W];
    chk64(pop_pop_vld, 1, "case2 pop");
    chk64(prec[POP_REC_CMPLT], 1, "case2 pop cmplt");
    chk64(prec[POP_NEXT_LO +: PC_W], 40'h0000_0000, "case2 pop next_pc");
    chk64(prec[POP_TAKEN], 1, "case2 pop taken");
    chk64(prec[POP_REF_LO +: 8], 8'h22, "case2 pop ref");
    chk64(mon_cmplt_guard_pred_vld, 0, "case2 mon guard_vld=0");
    @(posedge clk);
    #1;

    // ======================================================================
    // Case 3: INDIRECT_BR full 64-bit src0 (within 40-bit) + misalign token
    // ======================================================================
    exp_pc = 40'h80000100;
    exp_len = 7'd12;
    exp_cf = 4'd9; // INDIRECT_BR
    st_a = make_static(exp_pc, exp_len, exp_cf, 1'b1, 5'd7, 1'b0,
                       25'h001234, 8'h33);
    create_entry(st_a, id0);
    @(negedge clk);
    idle();
    bju_rd_en = 1'b1;
    bju_rd_idx = id0;
    pcfifo_id_i = id0;
    valid_i = 1'b1;
    src0_value = 64'h0000_0000_8000_0204; // aligned 40-bit target
    biq = make_biq(8'h33, 4'd9, 32'h0, 1'b1, 6'd1, 4'd0,
                   1'b0, 6'd0, 4'd0, 1'b1, 5'd7, 2'b00, exp_len);
    #1;
    chk64(next_bundle_pc, 40'h8000_0204, "case3 indirect next");
    chk64(tgt_raw, 64'h0000_0000_8000_0204, "case3 tgt_raw");
    chk64(tgt_ok, 1, "case3 ok");
    chk64(tgt_misaligned, 0, "case3 misalign0");
    chk64(taken, 1, "case3 taken");
    chk64(link_vld, 0, "case3 link_vld0");
    chk64(exc_class_fetch, 0, "case3 exc0");
    @(posedge clk);
    #1;
    @(negedge clk);
    idle();
    pop_vld = 3'b001;
    pop_idx[4:0] = id0;
    #1;
    prec = pop_data[0 +: POP_W];
    chk64(prec[POP_NEXT_LO +: PC_W], 40'h8000_0204, "case3 pop next");
    @(posedge clk);
    #1;

    // case 4: RET misaligned low2=1 -> TGT_MISALIGNED -> exc 3
    exp_pc = 40'h80000200;
    exp_len = 7'd16;
    exp_cf = 4'd4;
    st_b = make_static(exp_pc, exp_len, exp_cf, 1'b0, 5'd0, 1'b0,
                       25'h0, 8'h44);
    create_entry(st_b, id1);
    @(negedge clk);
    idle();
    bju_rd_en = 1'b1;
    bju_rd_idx = id1;
    pcfifo_id_i = id1;
    valid_i = 1'b1;
    src0_value = 64'h0000_0000_0000_0001;
    biq = make_biq(8'h44, 4'd4, 32'h0, 1'b1, 6'd31, 4'd0,
                   1'b0, 6'd0, 4'd0, 1'b0, 5'd0, 2'b00, exp_len);
    #1;
    chk64(next_bundle_pc, 40'h0000_0001, "case4 misaligned next");
    chk64(tgt_misaligned, 1, "case4 misaligned");
    chk64(tgt_ok, 0, "case4 not ok");
    chk64(exc_class_fetch, 3, "case4 exc=3");
    chk64(link_vld, 0, "case4 link0");
    @(posedge clk);
    #1;
    @(negedge clk);
    idle();
    pop_vld = 3'b001;
    pop_idx[4:0] = id1;
    #1;
    prec = pop_data[0 +: POP_W];
    chk64(prec[POP_REC_CMPLT], 1, "case4 pop cmplt");
    chk64(prec[POP_NEXT_LO +: PC_W], 40'h0000_0001, "case4 pop next");
    @(posedge clk);
    #1;

    // ======================================================================
    // Case 5: non-CF macro creates zero pcfifo entry; next create still idx0;
    //         direct arm fallthrough check via synthetic pcf record
    // ======================================================================
    exp_pc = 40'h80000300;
    exp_len = 7'd32;
    @(negedge clk);
    idle();
    // SEQ macro: no create request; BJU not invoked for CF; verify arm
    // fallthrough formula using direct pcf record + BIQ cf_kind=SEQ.
    use_direct_pcf = 1'b1;
    direct_pcf = make_static(exp_pc, exp_len, 4'd0, 1'b0, 5'd0, 1'b0,
                             25'h0, 8'h55);
    valid_i = 1'b0;
    biq = make_biq(8'h55, 4'd0, 32'h0, 1'b0, 6'd0, 4'd0,
                   1'b0, 6'd0, 4'd0, 1'b0, 5'd0, 2'b00, exp_len);
    #1;
    chk64(create_ready, 3, "case5 no create, free");
    chk64(next_bundle_pc, 40'h80000320, "case5 fallthrough");
    chk64(taken, 0, "case5 seq taken0");
    chk64(cf_kind, 0, "case5 seq kind");
    chk64(arm_cmplt_vld, 0, "case5 no cmplt");
    chk64(tgt_ok, 1, "case5 seq ok");
    chk64(exc_class_fetch, 0, "case5 exc0");
    @(posedge clk);
    #1;
    // still all free: create next CF entry gets idx0 (non-CF occupied none)
    exp_pc = 40'h80000400;
    exp_len = 7'd8;
    exp_cf = 4'd2;
    st_a = make_static(exp_pc, exp_len, exp_cf, 1'b0, 5'd0, 1'b0,
                       25'h1, 8'h66);
    create_entry(st_a, id0);
    chk64(id0, 0, "case5 non-CF zero entry idx0");
    @(posedge clk);
    #1;

    // ======================================================================
    // Case 6: flush atomic clear + low idx reuse + create gated on flush
    // ======================================================================
    @(negedge clk);
    idle();
    flush = 1'b1;
    create_vld = 2'b01;
    create_data = st_a;
    #1;
    chk64(create_ready, 0, "case6 flush gates create_ready");
    @(posedge clk);
    #1;
    @(negedge clk);
    idle();
    create_vld = 2'b01;
    create_data = st_a;
    #1;
    chk64(create_ready, 3, "case6 post-flush ready");
    chk64(create_idx_vld, 1, "case6 post-flush idx_vld");
    id0 = create_idx[4:0];
    chk64(id0, 0, "case6 post-flush idx0");
    @(posedge clk);
    #1;
    @(negedge clk);
    idle();
    pop_vld = 3'b001;
    pop_idx[4:0] = id0;
    #1;
    chk64(pop_pop_vld, 1, "case6 pop flushed-reused entry");
    @(posedge clk);
    #1;

    // ======================================================================
    // Case 7: two create ports same cycle (integration of 2/cycle create)
    // ======================================================================
    @(negedge clk);
    idle();
    st_a = make_static(40'h80000500, 7'd16, 4'd2, 1'b0, 5'd0, 1'b0,
                       25'h2, 8'h71);
    st_b = make_static(40'h80000510, 7'd16, 4'd3, 1'b0, 5'd0, 1'b0,
                       25'h3, 8'h72);
    create_vld = 2'b11;
    create_data = {st_b, st_a};
    #1;
    chk64(create_ready, 2'b11, "case7 ready11");
    chk64(create_idx_vld, 2'b11, "case7 idx_vld11");
    chk64(create_idx[4:0], 0, "case7 idx0");
    chk64(create_idx[9:5], 1, "case7 idx1");
    @(posedge clk);
    #1;

    if (errors == 0)
      $display("NWDEC_P3D_BIQCONSUME FINAL vectors=7 fields=%0d mismatches=0 errors=0", checks);
    else
      $display("NWDEC_P3D_BIQCONSUME FINAL vectors=7 fields=%0d mismatches=%0d errors=%0d", checks, errors, errors);
    $display("TB_P3D_BIQ_CONSUME done checks=%0d errors=%0d", checks, errors);
    $finish(0);
  end

endmodule
