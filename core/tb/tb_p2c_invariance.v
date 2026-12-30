// tb_p2c_invariance.v -- Pass 2c read-set / invariance proof (2b §9-4 method).
// Perturbs opcode bits that are non-read for a representative family
// (wildcarded rs/rd/upper-compressed bits) and requires both the legacy
// pipe3/pipe4 decoder outputs and the mapper (via adapter->P2CX) outputs to
// stay unchanged. Covers every pipe3/pipe4 family class.
`include "uisa_defs.v"

module tb_p2c_invariance;
  reg [31:0] op;
  reg        slot_len;
  reg [3:0]  role;
  reg [1:0]  fs;
  reg        cskyee;
  reg [6:0]  dst_preg;

  wire [161:0] luop;
  wire [3:0] cf_kind; wire [5:0] exc_class; wire exc_vld;
  wire privileged, serial_before, serial_after; wire [4:0] inst_len;

  ct_idu_uop_rv64 u_adapter(
    .slot_opcode(op), .slot_length(slot_len),
    .slot_inst_type(10'b0), .slot_split(1'b0), .slot_role(role),
    .cp0_idu_fs(fs), .cp0_idu_frm(3'b0), .cp0_idu_vill(1'b0),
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
    .cp0_lsu_fencerw_broad_dis(1'b0),
    .cp0_lsu_fencei_broad_dis(1'b0),
    .cp0_lsu_tlb_broad_dis(1'b0),
    .atomic(m4_atomic), .st(m4_st), .inst_type(m4_inst_type),
    .inst_size(m4_inst_size), .fence_mode(m4_fence_mode),
    .icc(m4_icc), .inst_flush(m4_inst_flush), .inst_mode(m4_inst_mode),
    .inst_share(m4_inst_share), .mmu_req(m4_mmu_req),
    .inst_fls(m4_inst_fls), .inst_str(m4_inst_str),
    .lsfifo(m4_lsfifo), .off_0_extend(m4_off_0_extend),
    .offset(m4_offset), .offset_plus(m4_offset_plus),
    .shift(m4_shift), .sync_fence(m4_sync_fence), .type_viol(m4_tv));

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
    .cp0_lsu_fencei_broad_dis(1'b0),
    .cp0_lsu_fencerw_broad_dis(1'b0),
    .cp0_lsu_tlb_broad_dis(1'b0),
    .pipe4_decd_dst_preg(dst_preg),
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

  wire [38:0] m3_pack = {m3_shift, m3_offset_plus, m3_offset, m3_inst_ldr,
                         m3_off_0_extend, m3_lsfifo, m3_inst_fls,
                         m3_inst_size, m3_inst_type, m3_sign_extend, m3_atomic};
  wire [38:0] l3_pack = {l3_shift, l3_offset_plus, l3_offset, l3_inst_ldr,
                         l3_off_0_extend, l3_lsfifo, l3_inst_fls,
                         l3_inst_size, l3_inst_type, l3_sign_extend, l3_atomic};
  wire [49:0] m4_pack = {m4_sync_fence, m4_shift, m4_offset_plus, m4_offset,
                         m4_off_0_extend, m4_lsfifo, m4_inst_str, m4_inst_fls,
                         m4_mmu_req, m4_inst_share, m4_inst_mode, m4_inst_flush,
                         m4_icc, m4_fence_mode, m4_inst_size, m4_inst_type,
                         m4_st, m4_atomic};
  wire [49:0] l4_pack = {l4_sync_fence, l4_shift, l4_offset_plus, l4_offset,
                         l4_off_0_extend, l4_lsfifo, l4_inst_str, l4_inst_fls,
                         l4_mmu_req, l4_inst_share, l4_inst_mode, l4_inst_flush,
                         l4_icc, l4_fence_mode, l4_inst_size, l4_inst_type,
                         l4_st, l4_atomic};

  integer n_cases, n_checks, n_leg_viol, n_map_viol, b;
  reg [38:0] m3_0, l3_0;
  reg [49:0] m4_0, l4_0;
  reg [31:0] base_op;

  task inv_case;
    input [8*28-1:0] label;
    input [31:0]     op_i;
    input            len_i;
    input [3:0]      role_i;
    input [1:0]      fs_i;
    input            cskyee_i;
    input            pipe_i;
    input [31:0]     pmask_i;
    begin
      slot_len = len_i; role = role_i; fs = fs_i; cskyee = cskyee_i;
      dst_preg = 7'h55;
      op = op_i;
      #1;
      m3_0 = m3_pack; l3_0 = l3_pack;
      m4_0 = m4_pack; l4_0 = l4_pack;
      n_cases = n_cases + 1;
      for (b = 0; b < 32; b = b + 1) begin
        if (pmask_i[b]) begin
          op = op_i ^ (32'h1 << b);
          #1;
          n_checks = n_checks + 1;
          if (pipe_i == 1'b0) begin
            if (l3_pack !== l3_0) begin
              n_leg_viol = n_leg_viol + 1;
              if (n_leg_viol <= 8)
                $display("P2C INVARIANCE LEG_FAIL label=%0s bit=%0d op=%08x", label, b, op);
            end
            if (m3_pack !== m3_0) begin
              n_map_viol = n_map_viol + 1;
              if (n_map_viol <= 8)
                $display("P2C INVARIANCE MAP_FAIL label=%0s bit=%0d op=%08x", label, b, op);
            end
          end else begin
            if (l4_pack !== l4_0) begin
              n_leg_viol = n_leg_viol + 1;
              if (n_leg_viol <= 8)
                $display("P2C INVARIANCE LEG_FAIL label=%0s bit=%0d op=%08x", label, b, op);
            end
            if (m4_pack !== m4_0) begin
              n_map_viol = n_map_viol + 1;
              if (n_map_viol <= 8)
                $display("P2C INVARIANCE MAP_FAIL label=%0s bit=%0d op=%08x", label, b, op);
            end
          end
        end
      end
      op = op_i;
    end
  endtask

  reg [31:0] mask_rs1_rd, mask_rs12, mask_amo_wild, mask_upper16, mask_idx;
  reg [31:0] base_i, base_s, base_amo, base_idx;
  reg [31:0] base_op_inv;

  initial begin
    n_cases = 0; n_checks = 0; n_leg_viol = 0; n_map_viol = 0;
    slot_len = 1'b1; role = 0; fs = 2'd3; cskyee = 1'b1; op = 32'd0; dst_preg = 0;
    mask_rs1_rd   = (32'h1F << 15) | (32'h1F << 7);
    mask_rs12     = (32'h1F << 20) | (32'h1F << 15);
    mask_amo_wild = (32'h1F << 20) | (32'h1F << 15) | (32'h1F << 7);
    mask_upper16  = 32'hFFFF0000;
    mask_idx      = (32'h1F << 20) | (32'h1F << 15) | (32'h1F << 7);

    // ---- pipe3 families ----
    base_i = (32'h5A5 << 20) | (32'h0A << 15) | (3'd2 << 12) | (32'h15 << 7) | 32'h03;
    inv_case("p3_load_i", base_i, 1, 0, 3, 1, 0, mask_rs1_rd);

    base_i = (32'h5A5 << 20) | (32'h0A << 15) | (3'd2 << 12) | (32'h15 << 7) | 32'h07;
    inv_case("p3_load_fp", base_i, 1, 0, 3, 1, 0, mask_rs1_rd);

    base_s = ((32'h5A5 >> 5) << 25) | (32'h0C << 20) | (32'h0A << 15) |
             (3'd2 << 12) | ((32'h5A5 & 32'h1F) << 7) | 32'h23;
    inv_case("p3_store", base_s, 1, 0, 3, 1, 1, mask_rs12);

    inv_case("p3_c_lw", 32'h00004000, 0, 0, 3, 1, 0, mask_upper16);

    base_idx = (32'd2 << 25) | (32'h11 << 20) | (32'h12 << 15) |
               (3'd4 << 12) | (32'h13 << 7) | 32'h0B;
    inv_case("p3_idx_load", base_idx, 1, 0, 3, 1, 0, mask_idx);

    base_amo = (32'h00 << 27) | (32'h11 << 20) | (32'h12 << 15) |
               (3'd2 << 12) | (32'h13 << 7) | 32'h2F;
    inv_case("p3_amo_load", base_amo, 1, 4'd5, 3, 1, 0, mask_amo_wild);

    base_op_inv = (32'h0FF << 20) | 32'h000 << 12 | 32'h0F;
    inv_case("p3_fence", base_op_inv, 1, 0, 3, 1, 1, mask_rs1_rd);

    // ---- pipe4 families ----
    inv_case("p4_store", base_s, 1, 0, 3, 1, 1, mask_rs12);

    base_s = ((32'h5A5 >> 5) << 25) | (32'h0C << 20) | (32'h0A << 15) |
             (3'd2 << 12) | ((32'h5A5 & 32'h1F) << 7) | 32'h27;
    inv_case("p4_store_fp", base_s, 1, 0, 3, 1, 1, mask_rs12);

    base_idx = (32'd2 << 25) | (32'h11 << 20) | (32'h12 << 15) |
               (3'd5 << 12) | (32'h13 << 7) | 32'h0B;
    inv_case("p4_idx_store", base_idx, 1, 0, 3, 1, 1, mask_idx);

    base_amo = (32'h00 << 27) | (32'h11 << 20) | (32'h12 << 15) |
               (3'd2 << 12) | (32'h13 << 7) | 32'h2F;
    inv_case("p4_amo_store", base_amo, 1, 4'd7, 3, 1, 1, mask_amo_wild);

    base_op_inv = (32'h0FF << 20) | (32'h000 << 12) | 32'h0F;
    inv_case("p4_fence", base_op_inv, 1, 0, 3, 1, 1, mask_rs1_rd);

    base_op_inv = (32'h022 << 20) | (32'h0A << 15) | 32'h0B;
    inv_case("p4_cache_isw", base_op_inv, 1, 0, 3, 1, 1, (32'h1F << 15));

    base_op_inv = (32'b00011 << 27) | (32'h0A << 15) | (3'd2 << 12) | 32'h2F;
    inv_case("p4_sc", base_op_inv, 1, 4'd4, 3, 1, 1, mask_amo_wild);

    $display("P2C_INVARIANCE SUMMARY cases=%0d checks=%0d leg_viol=%0d map_viol=%0d",
             n_cases, n_checks, n_leg_viol, n_map_viol);
    if (n_leg_viol == 0 && n_map_viol == 0)
      $display("P2C_INVARIANCE RESULT PASS");
    else
      $display("P2C_INVARIANCE RESULT FAIL");
    $finish;
  end
endmodule
