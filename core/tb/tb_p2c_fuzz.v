// tb_p2c_fuzz.v -- Pass 2c mapper-universe safety fuzz.
// Structured op_class x function_id sweep + 131,072 deterministic pseudo-random
// 84-bit payloads, each checked once on p3map and across all 8 cp0 broadcast
// combinations on p4map. Verifies: deterministic known outputs (no X),
// expected type_viol classification (same table as p2c_checks.vh), type_viol=1
// => safe all-zero, valid rows fully classified (non-silent), SC masked
// fields deterministic zero, and cp0 does not leak into non-fence rows.
`include "uisa_defs.v"

module tb_p2c_fuzz;
  reg [83:0] p2;
  reg        cp0_fencerw, cp0_fencei, cp0_tlb;

  wire        m3_atomic, m3_sign_extend, m3_inst_fls, m3_lsfifo;
  wire        m3_off_0_extend, m3_inst_ldr, m3_tv;
  wire [1:0]  m3_inst_type, m3_inst_size;
  wire [11:0] m3_offset;
  wire [12:0] m3_offset_plus;
  wire [3:0]  m3_shift;

  ct_idu_uop_p3map u_m3(
    .p2cx(p2), .atomic(m3_atomic), .sign_extend(m3_sign_extend),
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
    .p2cx(p2),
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

  wire [38:0] m3_pack = {m3_shift, m3_offset_plus, m3_offset, m3_inst_ldr,
                         m3_off_0_extend, m3_lsfifo, m3_inst_fls,
                         m3_inst_size, m3_inst_type, m3_sign_extend, m3_atomic};
  wire [49:0] m4_pack = {m4_sync_fence, m4_shift, m4_offset_plus, m4_offset,
                         m4_off_0_extend, m4_lsfifo, m4_inst_str, m4_inst_fls,
                         m4_mmu_req, m4_inst_share, m4_inst_mode, m4_inst_flush,
                         m4_icc, m4_fence_mode, m4_inst_size, m4_inst_type,
                         m4_st, m4_atomic};
  localparam [49:0] P4_SC_MASK = 50'h000000037C0;

  function f_subop_valid;
    input [5:0] s;
    begin
      case (s)
        6'h02, 6'h01, 6'h03, 6'h22, 6'h21, 6'h23,
        6'h26, 6'h25, 6'h27, 6'h24, 6'h2A, 6'h29,
        6'h28, 6'h2B, 6'h10, 6'h11, 6'h30, 6'h38,
        6'h16, 6'h15, 6'h17, 6'h18, 6'h19, 6'h1A,
        6'h1B: f_subop_valid = 1'b1;
        default: f_subop_valid = 1'b0;
      endcase
    end
  endfunction

  function f_tv_p3;
    input [83:0] p;
    reg [4:0] oc; reg [7:0] fn;
    begin
      oc = p[`UISA_P2B_OP_CLASS]; fn = p[`UISA_P2B_FUNCTION_ID];
      f_tv_p3 = ~((oc == `UISA_OC_LOAD) &&
                  ((fn == `UISA_FN_LD) || (fn == `UISA_FN_LD_EXCL) ||
                   (fn == `UISA_FN_LD_FP) || (fn == `UISA_FN_LD_AMO)));
    end
  endfunction

  function f_tv_p4;
    input [83:0] p;
    reg [4:0] oc; reg [7:0] fn; reg [15:0] extf;
    begin
      oc = p[`UISA_P2B_OP_CLASS]; fn = p[`UISA_P2B_FUNCTION_ID];
      extf = p[`UISA_P2B_EXT_FUNC];
      if (oc == `UISA_OC_STORE_ADDR) begin
        f_tv_p4 = ~((fn == `UISA_FN_ST) || (fn == `UISA_FN_ST_EXCL) ||
                    (fn == `UISA_FN_ST_FP) || (fn == `UISA_FN_ST_AMO));
      end else if (oc == `UISA_OC_BARRIER) begin
        if ((fn == `UISA_FN_FENCE) || (fn == `UISA_FN_FENCE_I) ||
            (fn == `UISA_FN_SFENCE)) f_tv_p4 = 1'b0;
        else if ((fn == `UISA_FN_CACHEOP) || (fn == `UISA_FN_DRAIN))
          f_tv_p4 = ~f_subop_valid(extf[10:5]);
        else f_tv_p4 = 1'b1;
      end else f_tv_p4 = 1'b1;
    end
  endfunction

  integer i, oc, fn, c;
  reg [63:0] x;
  integer n_payloads, n_checks, n_x, n_safe, n_tv_mis, n_silent, n_sc_zero;
  integer n_cp0_leak;
  reg exp_tv3, exp_tv4;
  reg [49:0] m4_cp0_0;

  task check_payload;
    begin
      n_payloads = n_payloads + 1;
      #1;
      // ---- p3map ----
      exp_tv3 = f_tv_p3(p2);
      n_checks = n_checks + 1;
      if (^{m3_pack, m3_tv} === 1'bx) begin
        n_x = n_x + 1;
        if (n_x <= 8) $display("P2C FUZZ XMAP pipe=3 p=%h pack=%h tv=%b", p2, m3_pack, m3_tv);
      end
      if (m3_tv !== exp_tv3) begin
        n_tv_mis = n_tv_mis + 1;
        if (n_tv_mis <= 8) $display("P2C FUZZ TVMIS pipe=3 p=%h", p2);
      end
      if (exp_tv3 === 1'b1) begin
        if (m3_pack !== 39'b0 || m3_tv !== 1'b1) begin
          n_safe = n_safe + 1;
          if (n_safe <= 8) $display("P2C FUZZ SAFE pipe=3 p=%h pack=%h tv=%b", p2, m3_pack, m3_tv);
        end
      end else if (m3_pack === 39'b0) begin
        n_silent = n_silent + 1;
        if (n_silent <= 8) $display("P2C FUZZ SILENT pipe=3 p=%h", p2);
      end

      // ---- p4map across cp0 0..7 ----
      exp_tv4 = f_tv_p4(p2);
      for (c = 0; c < 8; c = c + 1) begin
        cp0_fencerw = c[0];
        cp0_fencei  = c[1];
        cp0_tlb     = c[2];
        #1;
        n_checks = n_checks + 1;
        if (^{m4_pack, m4_tv} === 1'bx) begin
          n_x = n_x + 1;
          if (n_x <= 8) $display("P2C FUZZ XMAP pipe=4 cp0=%0d p=%h pack=%h tv=%b",
                                 c, p2, m4_pack, m4_tv);
        end
        if (m4_tv !== exp_tv4) begin
          n_tv_mis = n_tv_mis + 1;
          if (n_tv_mis <= 8) $display("P2C FUZZ TVMIS pipe=4 cp0=%0d p=%h", c, p2);
        end
        if (exp_tv4 === 1'b1) begin
          if (m4_pack !== 50'b0 || m4_tv !== 1'b1) begin
            n_safe = n_safe + 1;
            if (n_safe <= 8) $display("P2C FUZZ SAFE pipe=4 cp0=%0d p=%h pack=%h tv=%b",
                                       c, p2, m4_pack, m4_tv);
          end
        end else begin
          if (m4_pack === 50'b0) begin
            n_silent = n_silent + 1;
            if (n_silent <= 8) $display("P2C FUZZ SILENT pipe=4 cp0=%0d p=%h", c, p2);
          end
          if (m4_pack[0] === 1'b1 && m4_pack[3:2] === 2'b01) begin
            // SC masked fields must be deterministic zero
            if ((m4_pack & P4_SC_MASK) !== 50'b0) begin
              n_sc_zero = n_sc_zero + 1;
              if (n_sc_zero <= 8) $display("P2C FUZZ SCZERO p=%h pack=%h", p2, m4_pack);
            end
          end
          if (c == 0) m4_cp0_0 = m4_pack;
          else if (m4_pack !== m4_cp0_0) begin
            // only FENCE/FENCE_I/SFENCE inst_share may depend on cp0
            if (!((p2[`UISA_P2B_OP_CLASS] == `UISA_OC_BARRIER) &&
                  ((p2[`UISA_P2B_FUNCTION_ID] == `UISA_FN_FENCE) ||
                   (p2[`UISA_P2B_FUNCTION_ID] == `UISA_FN_FENCE_I) ||
                   (p2[`UISA_P2B_FUNCTION_ID] == `UISA_FN_SFENCE)))) begin
              n_cp0_leak = n_cp0_leak + 1;
              if (n_cp0_leak <= 8) $display("P2C FUZZ CP0LEAK cp0=%0d p=%h pack=%h ref=%h",
                                            c, p2, m4_pack, m4_cp0_0);
            end
          end
        end
      end
    end
  endtask

  integer opsz, rmode, imm, extf, attrs, immk, pcsrc;

  initial begin
    n_payloads=0; n_checks=0; n_x=0; n_safe=0; n_tv_mis=0;
    n_silent=0; n_sc_zero=0; n_cp0_leak=0;
    cp0_fencerw=0; cp0_fencei=0; cp0_tlb=0; p2=84'b0;

    // structured op_class x function_id sweep
    for (oc = 0; oc < 32; oc = oc + 1) begin
      for (fn = 0; fn < 256; fn = fn + 1) begin
        opsz  = (fn % 4 == 0) ? `UISA_OS_B64 : (fn % 4 == 1) ? `UISA_OS_B32 :
                (fn % 4 == 2) ? `UISA_OS_B16 : `UISA_OS_B8;
        rmode = fn[0] ? `UISA_RM_W32 : `UISA_RM_NONE;
        imm   = fn[2] ? 32'd4 : (fn[3] ? 32'd2 : (fn[4] ? 32'hffff_f000 : 32'h1234_5678));
        extf  = {5'b0, fn[7:5], 6'b0, fn[1], fn[0]};
        attrs = fn[6] ? 12'h200 : 12'h800;
        immk  = fn[7] ? 2'b01 : 2'b00;
        pcsrc = fn[1];
        p2 = {attrs[11:0], pcsrc, immk[1:0], imm[31:0], rmode[3:0],
              opsz[3:0], extf[15:0], fn[7:0], oc[4:0]};
        check_payload;
      end
    end

    // deterministic pseudo-random 84-bit payloads
    x = 64'h1234_5678_9abc_def0;
    for (i = 0; i < 131072; i = i + 1) begin
      x = x * 64'd6364136223846793005 + 64'd1442695040888963407;
      p2[63:0] = x;
      x = x * 64'd6364136223846793005 + 64'd1442695040888963407;
      p2[83:64] = x[19:0];
      check_payload;
    end

    $display("P2C_FUZZ SUMMARY payloads=%0d checks=%0d x=%0d safe=%0d tvmis=%0d silent=%0d sc_zero=%0d cp0_leak=%0d",
             n_payloads, n_checks, n_x, n_safe, n_tv_mis, n_silent, n_sc_zero, n_cp0_leak);
    if (n_x == 0 && n_safe == 0 && n_tv_mis == 0 && n_silent == 0 &&
        n_sc_zero == 0 && n_cp0_leak == 0)
      $display("P2C_FUZZ RESULT PASS");
    else
      $display("P2C_FUZZ RESULT FAIL");
    $finish;
  end
endmodule
