// tb_p2c_exhaustive.v -- Pass 2c factorized exhaustive equivalence proof.
// Reads one packed vector per line (+START/+COUNT shardable), computes the
// canonical P2CX view through ct_idu_uop_rv64, feeds p3map/p4map, compares
// against legacy ct_idu_rf_pipe3_decd / pipe4_decd using the shared checker
// table (p2c_checks.vh), and also exercises p3det/p4det on reachable rows.
`include "uisa_defs.v"

`ifndef VEC_N
`define VEC_N 16
`endif
`ifndef VEC_FILE
`define VEC_FILE "/tmp/opencode/p2c/vectors.hex"
`endif

module tb_p2c_exhaustive;
  reg clk;
  always #5 clk = ~clk;

  reg        cpurst_b, flush;
  reg        issue_vld3, issue_vld4;
  reg [63:0] mem [0:`VEC_N-1];
  reg [63:0] vec;

  wire [31:0] op       = vec[31:0];
  wire        len      = vec[32];
  wire [3:0]  role     = vec[36:33];
  wire [1:0]  fs       = vec[38:37];
  wire        cskyee   = vec[39];
  wire        vill     = vec[40];
  wire [2:0]  cp0      = vec[43:41];
  wire [6:0]  dstpreg  = vec[50:44];
  wire [3:0]  dom      = vec[54:51];

  wire cp0_fencerw = cp0[0];
  wire cp0_fencei  = cp0[1];
  wire cp0_tlb     = cp0[2];

  // ---- adapter -> P2CX payload ----
  wire [161:0] luop;
  wire [3:0] cf_kind; wire [5:0] exc_class; wire exc_vld;
  wire privileged, serial_before, serial_after; wire [4:0] inst_len;

  ct_idu_uop_rv64 u_adapter(
    .slot_opcode(op), .slot_length(len),
    .slot_inst_type(10'b0), .slot_split(1'b0), .slot_role(role),
    .cp0_idu_fs(fs), .cp0_idu_frm(3'b0), .cp0_idu_vill(vill),
    .cp0_idu_cskyee(cskyee),
    .luop(luop), .cf_kind(cf_kind), .exc_class(exc_class),
    .exc_vld(exc_vld), .privileged(privileged),
    .serial_before(serial_before), .serial_after(serial_after),
    .inst_len(inst_len));

  wire [83:0] p2cx = {luop[`UISA_LUOP_ATTRIBUTES],
                      luop[`UISA_LUOP_PC_SRC],
                      luop[`UISA_LUOP_IMM_KIND],
                      luop[`UISA_LUOP_IMM],
                      luop[`UISA_LUOP_RESULT_MODE],
                      luop[`UISA_LUOP_OPERAND_SIZE],
                      luop[`UISA_LUOP_EXT_FUNC],
                      luop[`UISA_LUOP_FUNCTION_ID],
                      luop[`UISA_LUOP_OP_CLASS]};

  // ---- mappers ----
  wire        m3_atomic, m3_sign_extend, m3_inst_fls, m3_lsfifo;
  wire        m3_off_0_extend, m3_inst_ldr, m3_tv;
  wire [1:0]  m3_inst_type, m3_inst_size;
  wire [11:0] m3_offset;
  wire [12:0] m3_offset_plus;
  wire [3:0]  m3_shift;

  ct_idu_uop_p3map u_m3(
    .p2cx(p2cx), .atomic(m3_atomic), .sign_extend(m3_sign_extend),
    .inst_type(m3_inst_type), .inst_size(m3_inst_size),
    .inst_fls(m3_inst_fls), .lsfifo(m3_lsfifo),
    .off_0_extend(m3_off_0_extend), .inst_ldr(m3_inst_ldr),
    .offset(m3_offset), .offset_plus(m3_offset_plus),
    .shift(m3_shift), .type_viol(m3_tv));

  wire        m4_atomic, m4_st, m4_icc, m4_inst_flush;
  wire        m4_inst_share, m4_mmu_req, m4_inst_fls, m4_inst_str;
  wire        m4_lsfifo, m4_off_0_extend, m4_sync_fence, m4_tv;
  wire [1:0]  m4_inst_type, m4_inst_size, m4_inst_mode;
  wire [3:0]  m4_fence_mode, m4_shift;
  wire [11:0] m4_offset;
  wire [12:0] m4_offset_plus;

  ct_idu_uop_p4map u_m4(
    .p2cx(p2cx),
    .cp0_lsu_fencerw_broad_dis(cp0_fencerw),
    .cp0_lsu_fencei_broad_dis(cp0_fencei),
    .cp0_lsu_tlb_broad_dis(cp0_tlb),
    .atomic(m4_atomic), .st(m4_st), .inst_type(m4_inst_type),
    .inst_size(m4_inst_size), .fence_mode(m4_fence_mode),
    .icc(m4_icc), .inst_flush(m4_inst_flush), .inst_mode(m4_inst_mode),
    .inst_share(m4_inst_share), .mmu_req(m4_mmu_req),
    .inst_fls(m4_inst_fls), .inst_str(m4_inst_str),
    .lsfifo(m4_lsfifo), .off_0_extend(m4_off_0_extend),
    .offset(m4_offset), .offset_plus(m4_offset_plus),
    .shift(m4_shift), .sync_fence(m4_sync_fence), .type_viol(m4_tv));

  // ---- legacy decoders ----
  wire        l3_atomic, l3_sign_extend, l3_inst_fls, l3_lsfifo;
  wire        l3_off_0_extend, l3_inst_ldr;
  wire [1:0]  l3_inst_type, l3_inst_size;
  wire [11:0] l3_offset;
  wire [12:0] l3_offset_plus;
  wire [3:0]  l3_shift;

  ct_idu_rf_pipe3_decd u_l3(
    .pipe3_decd_opcode(op),
    .pipe3_decd_atomic(l3_atomic),
    .pipe3_decd_sign_extend(l3_sign_extend),
    .pipe3_decd_inst_type(l3_inst_type),
    .pipe3_decd_inst_size(l3_inst_size),
    .pipe3_decd_inst_fls(l3_inst_fls),
    .pipe3_decd_lsfifo(l3_lsfifo),
    .pipe3_decd_off_0_extend(l3_off_0_extend),
    .pipe3_decd_offset(l3_offset),
    .pipe3_decd_offset_plus(l3_offset_plus),
    .pipe3_decd_shift(l3_shift),
    .pipe3_decd_inst_ldr(l3_inst_ldr));

  wire        l4_atomic, l4_st, l4_icc, l4_inst_flush;
  wire        l4_inst_share, l4_mmu_req, l4_inst_fls, l4_inst_str;
  wire        l4_lsfifo, l4_off_0_extend, l4_sync_fence;
  wire [1:0]  l4_inst_type, l4_inst_size, l4_inst_mode;
  wire [3:0]  l4_fence_mode, l4_shift;
  wire [11:0] l4_offset;
  wire [12:0] l4_offset_plus;

  ct_idu_rf_pipe4_decd u_l4(
    .cp0_lsu_fencei_broad_dis(cp0_fencei),
    .cp0_lsu_fencerw_broad_dis(cp0_fencerw),
    .cp0_lsu_tlb_broad_dis(cp0_tlb),
    .pipe4_decd_dst_preg(dstpreg),
    .pipe4_decd_opcode(op),
    .pipe4_decd_atomic(l4_atomic),
    .pipe4_decd_fence_mode(l4_fence_mode),
    .pipe4_decd_icc(l4_icc),
    .pipe4_decd_inst_fls(l4_inst_fls),
    .pipe4_decd_inst_flush(l4_inst_flush),
    .pipe4_decd_inst_mode(l4_inst_mode),
    .pipe4_decd_inst_share(l4_inst_share),
    .pipe4_decd_inst_size(l4_inst_size),
    .pipe4_decd_inst_str(l4_inst_str),
    .pipe4_decd_inst_type(l4_inst_type),
    .pipe4_decd_lsfifo(l4_lsfifo),
    .pipe4_decd_mmu_req(l4_mmu_req),
    .pipe4_decd_off_0_extend(l4_off_0_extend),
    .pipe4_decd_offset(l4_offset),
    .pipe4_decd_offset_plus(l4_offset_plus),
    .pipe4_decd_shift(l4_shift),
    .pipe4_decd_st(l4_st),
    .pipe4_decd_sync_fence(l4_sync_fence));

  wire [38:0] m3_pack = {m3_shift, m3_offset_plus, m3_offset,
                         m3_inst_ldr, m3_off_0_extend, m3_lsfifo,
                         m3_inst_fls, m3_inst_size, m3_inst_type,
                         m3_sign_extend, m3_atomic};
  wire [38:0] l3_pack = {l3_shift, l3_offset_plus, l3_offset,
                         l3_inst_ldr, l3_off_0_extend, l3_lsfifo,
                         l3_inst_fls, l3_inst_size, l3_inst_type,
                         l3_sign_extend, l3_atomic};
  wire [49:0] m4_pack = {m4_sync_fence, m4_shift, m4_offset_plus,
                         m4_offset, m4_off_0_extend, m4_lsfifo,
                         m4_inst_str, m4_inst_fls, m4_mmu_req,
                         m4_inst_share, m4_inst_mode, m4_inst_flush,
                         m4_icc, m4_fence_mode, m4_inst_size,
                         m4_inst_type, m4_st, m4_atomic};
  wire [49:0] l4_pack = {l4_sync_fence, l4_shift, l4_offset_plus,
                         l4_offset, l4_off_0_extend, l4_lsfifo,
                         l4_inst_str, l4_inst_fls, l4_mmu_req,
                         l4_inst_share, l4_inst_mode, l4_inst_flush,
                         l4_icc, l4_fence_mode, l4_inst_size,
                         l4_inst_type, l4_st, l4_atomic};

  // ---- detectors (switch-mode final bus: SC guard keeps legacy fields) ----
  wire [31:0] d3_cmp, d3_err, d3_tv, d3_mask;
  wire [31:0] d4_cmp, d4_err, d4_tv, d4_mask;

  ct_idu_uop_p3det u_d3(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue_vld3),
    .legacy_atomic(l3_atomic), .uop_atomic(m3_atomic), .final_atomic(m3_atomic),
    .legacy_sign_extend(l3_sign_extend), .uop_sign_extend(m3_sign_extend), .final_sign_extend(m3_sign_extend),
    .legacy_inst_type(l3_inst_type), .uop_inst_type(m3_inst_type), .final_inst_type(m3_inst_type),
    .legacy_inst_size(l3_inst_size), .uop_inst_size(m3_inst_size), .final_inst_size(m3_inst_size),
    .legacy_inst_fls(l3_inst_fls), .uop_inst_fls(m3_inst_fls), .final_inst_fls(m3_inst_fls),
    .legacy_lsfifo(l3_lsfifo), .uop_lsfifo(m3_lsfifo), .final_lsfifo(m3_lsfifo),
    .legacy_off_0_extend(l3_off_0_extend), .uop_off_0_extend(m3_off_0_extend), .final_off_0_extend(m3_off_0_extend),
    .legacy_inst_ldr(l3_inst_ldr), .uop_inst_ldr(m3_inst_ldr), .final_inst_ldr(m3_inst_ldr),
    .legacy_offset(l3_offset), .uop_offset(m3_offset), .final_offset(m3_offset),
    .legacy_offset_plus(l3_offset_plus), .uop_offset_plus(m3_offset_plus), .final_offset_plus(m3_offset_plus),
    .legacy_shift(l3_shift), .uop_shift(m3_shift), .final_shift(m3_shift),
    .type_viol(m3_tv),
    .compare_count(d3_cmp), .error_count(d3_err),
    .type_viol_count(d3_tv), .masked_count(d3_mask));

  wire sc_exh = (l4_atomic === 1'b1) && (l4_inst_type === 2'b01);
  wire [3:0] f4_fence_mode = sc_exh ? l4_fence_mode : m4_fence_mode;
  wire       f4_icc        = sc_exh ? l4_icc        : m4_icc;
  wire [1:0] f4_inst_mode  = sc_exh ? l4_inst_mode  : m4_inst_mode;

  ct_idu_uop_p4det u_d4(
    .clk(clk), .cpurst_b(cpurst_b), .flush(flush), .issue_vld(issue_vld4),
    .legacy_atomic(l4_atomic), .uop_atomic(m4_atomic), .final_atomic(m4_atomic),
    .legacy_st(l4_st), .uop_st(m4_st), .final_st(m4_st),
    .legacy_inst_type(l4_inst_type), .uop_inst_type(m4_inst_type), .final_inst_type(m4_inst_type),
    .legacy_inst_size(l4_inst_size), .uop_inst_size(m4_inst_size), .final_inst_size(m4_inst_size),
    .legacy_fence_mode(l4_fence_mode), .uop_fence_mode(m4_fence_mode), .final_fence_mode(f4_fence_mode),
    .legacy_icc(l4_icc), .uop_icc(m4_icc), .final_icc(f4_icc),
    .legacy_inst_flush(l4_inst_flush), .uop_inst_flush(m4_inst_flush), .final_inst_flush(m4_inst_flush),
    .legacy_inst_mode(l4_inst_mode), .uop_inst_mode(m4_inst_mode), .final_inst_mode(f4_inst_mode),
    .legacy_inst_share(l4_inst_share), .uop_inst_share(m4_inst_share), .final_inst_share(m4_inst_share),
    .legacy_mmu_req(l4_mmu_req), .uop_mmu_req(m4_mmu_req), .final_mmu_req(m4_mmu_req),
    .legacy_inst_fls(l4_inst_fls), .uop_inst_fls(m4_inst_fls), .final_inst_fls(m4_inst_fls),
    .legacy_inst_str(l4_inst_str), .uop_inst_str(m4_inst_str), .final_inst_str(m4_inst_str),
    .legacy_lsfifo(l4_lsfifo), .uop_lsfifo(m4_lsfifo), .final_lsfifo(m4_lsfifo),
    .legacy_off_0_extend(l4_off_0_extend), .uop_off_0_extend(m4_off_0_extend), .final_off_0_extend(m4_off_0_extend),
    .legacy_offset(l4_offset), .uop_offset(m4_offset), .final_offset(m4_offset),
    .legacy_offset_plus(l4_offset_plus), .uop_offset_plus(m4_offset_plus), .final_offset_plus(m4_offset_plus),
    .legacy_shift(l4_shift), .uop_shift(m4_shift), .final_shift(m4_shift),
    .legacy_sync_fence(l4_sync_fence), .uop_sync_fence(m4_sync_fence), .final_sync_fence(m4_sync_fence),
    .type_viol(m4_tv),
    .legacy_atomic_pred(l4_atomic),
    .legacy_inst_type_pred(l4_inst_type),
    .compare_count(d4_cmp), .error_count(d4_err),
    .type_viol_count(d4_tv), .masked_count(d4_mask));

  // ---- checker counters ----
  integer n_vec3, n_valid3, n_tv3, n_tv_mis3, n_safe3, n_err3;
  integer n_xmap3, n_xleg3, n_div3;
  integer n_vec4, n_valid4, n_tv4, n_tv_mis4, n_safe4, n_err4;
  integer n_xmap4, n_xleg4, n_div4, n_sc_zero4, n_sc_rows4;
  integer dom_vec [0:15];
  integer dom_valid [0:15];
  integer dom_tv [0:15];
  integer dom_err [0:15];

`include "p2c_checks.vh"

  integer idx, start, count, i;
  reg exp_tv_cur;

  initial begin
    clk = 1'b0;
    cpurst_b = 1'b0;
    flush = 1'b0;
    issue_vld3 = 1'b0;
    issue_vld4 = 1'b0;
    vec = 64'b0;
    n_vec3=0; n_valid3=0; n_tv3=0; n_tv_mis3=0; n_safe3=0; n_err3=0;
    n_xmap3=0; n_xleg3=0; n_div3=0;
    n_vec4=0; n_valid4=0; n_tv4=0; n_tv_mis4=0; n_safe4=0; n_err4=0;
    n_xmap4=0; n_xleg4=0; n_div4=0; n_sc_zero4=0; n_sc_rows4=0;
    for (i = 0; i < 16; i = i + 1) begin
      dom_vec[i] = 0; dom_valid[i] = 0; dom_tv[i] = 0; dom_err[i] = 0;
    end

    $readmemh(`VEC_FILE, mem);
    start = 0;
    count = `VEC_N;
    if (!$value$plusargs("START=%d", start)) start = 0;
    if (!$value$plusargs("COUNT=%d", count)) count = `VEC_N;
    if (start < 0) start = 0;

    repeat (3) @(posedge clk);
    @(negedge clk);
    cpurst_b = 1'b1;
    @(posedge clk);

    for (idx = start; idx < (start + count) && idx < `VEC_N; idx = idx + 1) begin
      @(negedge clk);
      vec = mem[idx];
      #1;
      // Detector strobe: exercise reachable rows only (canonical target class).
      exp_tv_cur = (dom < 4'd6) ? exp_tv_p3(p2cx) : exp_tv_p4(p2cx);
      issue_vld3 = (dom < 4'd6) && (exp_tv_cur === 1'b0);
      issue_vld4 = (dom >= 4'd6) && (exp_tv_cur === 1'b0);
      #1;
      if (dom < 4'd6)
        check_p3_row(dom, p2cx, op, len, role, fs, cskyee, vill, cp0, dstpreg,
                     m3_pack, l3_pack, m3_tv);
      else
        check_p4_row(dom, p2cx, op, len, role, fs, cskyee, vill, cp0, dstpreg,
                     m4_pack, l4_pack, m4_tv);
      @(posedge clk);
      #1;
    end
    @(negedge clk);
    issue_vld3 = 1'b0;
    issue_vld4 = 1'b0;
    @(posedge clk);

    $display("P2C_EXH SUMMARY pipe=3 vec=%0d valid=%0d tv=%0d tvmis=%0d err=%0d xmap=%0d xleg=%0d safe=%0d div=%0d",
             n_vec3, n_valid3, n_tv3, n_tv_mis3, n_err3, n_xmap3, n_xleg3,
             n_safe3, n_div3);
    $display("P2C_EXH SUMMARY pipe=4 vec=%0d valid=%0d tv=%0d tvmis=%0d err=%0d xmap=%0d xleg=%0d safe=%0d div=%0d sc_rows=%0d sc_zero=%0d",
             n_vec4, n_valid4, n_tv4, n_tv_mis4, n_err4, n_xmap4, n_xleg4,
             n_safe4, n_div4, n_sc_rows4, n_sc_zero4);
    for (i = 0; i < 16; i = i + 1)
      $display("P2C_EXH DOM dom=%0d vec=%0d valid=%0d tv=%0d err=%0d",
               i, dom_vec[i], dom_valid[i], dom_tv[i], dom_err[i]);
    $finish;
  end
endmodule
