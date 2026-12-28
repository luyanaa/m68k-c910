// -----------------------------------------------------------------------------
// Lane A three-way differential testbench (Pass 1, core/tb/)
// Instantiates the RV64 post-split adapter ct_idu_uop_rv64 AND the five legacy
// RF pipe decoders ct_idu_rf_pipe0..4_decd straight from C910_RTL_FACTORY.
// Pure combinational drive with #1 settle; reads vectors.hex, writes
// rtl_out.jsonl (one machine-parseable JSON object per vector, fixed hex).
// 4-state aware: any field containing x/z is emitted as the string "x".
// -----------------------------------------------------------------------------
`timescale 1ns/1ps
`include "uisa_defs.v"

module tb_lanea;

  // ---------------- vector input registers ----------------
  reg  [31:0] slot_opcode;
  reg         slot_length;
  reg  [9:0]  slot_inst_type;
  reg         slot_split;
  reg  [3:0]  slot_role;
  reg  [1:0]  cp0_idu_fs;
  reg  [2:0]  cp0_idu_frm;
  reg         cp0_idu_vill;
  reg         cp0_idu_cskyee;

  // ---------------- adapter outputs ----------------
  wire [161:0] luop;
  wire [3:0]   cf_kind;
  wire [5:0]   exc_class;
  wire         exc_vld;
  wire         privileged;
  wire         serial_before;
  wire         serial_after;
  wire [4:0]   inst_len;

  // ---------------- legacy pipe0 outputs ----------------
  wire [3:0]   p0_eu_sel;
  wire [4:0]   p0_func;
  wire [5:0]   p0_imm;
  wire [20:0]  p0_sel;
  wire [63:0]  p0_src1_imm;

  // ---------------- legacy pipe1 outputs ----------------
  wire [1:0]   p1_eu_sel;
  wire [4:0]   p1_func;
  wire [5:0]   p1_imm;
  wire [7:0]   p1_mult_func;
  wire [20:0]  p1_sel;
  wire [63:0]  p1_src1_imm;

  // ---------------- legacy pipe2 outputs ----------------
  wire [7:0]   p2_func;
  wire [20:0]  p2_offset;
  wire [63:0]  p2_src1_imm;

  // ---------------- legacy pipe3 outputs ----------------
  wire         p3_atomic;
  wire         p3_inst_fls;
  wire         p3_inst_ldr;
  wire [1:0]   p3_inst_size;
  wire [1:0]   p3_inst_type;
  wire         p3_lsfifo;
  wire         p3_off_0_extend;
  wire [11:0]  p3_offset;
  wire [12:0]  p3_offset_plus;
  wire [3:0]   p3_shift;
  wire         p3_sign_extend;

  // ---------------- legacy pipe4 outputs ----------------
  wire         p4_atomic;
  wire [3:0]   p4_fence_mode;
  wire         p4_icc;
  wire         p4_inst_fls;
  wire         p4_inst_flush;
  wire [1:0]   p4_inst_mode;
  wire         p4_inst_share;
  wire [1:0]   p4_inst_size;
  wire         p4_inst_str;
  wire [1:0]   p4_inst_type;
  wire         p4_lsfifo;
  wire         p4_mmu_req;
  wire         p4_off_0_extend;
  wire [11:0]  p4_offset;
  wire [12:0]  p4_offset_plus;
  wire [3:0]   p4_shift;
  wire         p4_st;
  wire         p4_sync_fence;

  // ---------------- adapter DUT ----------------
  ct_idu_uop_rv64 u_adapter (
    .slot_opcode(slot_opcode),
    .slot_length(slot_length),
    .slot_inst_type(slot_inst_type),
    .slot_split(slot_split),
    .slot_role(slot_role),
    .cp0_idu_fs(cp0_idu_fs),
    .cp0_idu_frm(cp0_idu_frm),
    .cp0_idu_vill(cp0_idu_vill),
    .cp0_idu_cskyee(cp0_idu_cskyee),
    .luop(luop),
    .cf_kind(cf_kind),
    .exc_class(exc_class),
    .exc_vld(exc_vld),
    .privileged(privileged),
    .serial_before(serial_before),
    .serial_after(serial_after),
    .inst_len(inst_len)
  );

  // ---------------- legacy RF decoders ----------------
  ct_idu_rf_pipe0_decd u_pipe0 (
    .pipe0_decd_opcode(slot_opcode),
    .pipe0_decd_expt_vld(1'b0),
    .pipe0_decd_eu_sel(p0_eu_sel),
    .pipe0_decd_func(p0_func),
    .pipe0_decd_imm(p0_imm),
    .pipe0_decd_sel(p0_sel),
    .pipe0_decd_src1_imm(p0_src1_imm)
  );

  ct_idu_rf_pipe1_decd u_pipe1 (
    .pipe1_decd_opcode(slot_opcode),
    .pipe1_decd_eu_sel(p1_eu_sel),
    .pipe1_decd_func(p1_func),
    .pipe1_decd_imm(p1_imm),
    .pipe1_decd_mult_func(p1_mult_func),
    .pipe1_decd_sel(p1_sel),
    .pipe1_decd_src1_imm(p1_src1_imm)
  );

  ct_idu_rf_pipe2_decd u_pipe2 (
    .pipe2_decd_opcode(slot_opcode),
    .pipe2_decd_func(p2_func),
    .pipe2_decd_offset(p2_offset),
    .pipe2_decd_src1_imm(p2_src1_imm)
  );

  ct_idu_rf_pipe3_decd u_pipe3 (
    .pipe3_decd_opcode(slot_opcode),
    .pipe3_decd_atomic(p3_atomic),
    .pipe3_decd_inst_fls(p3_inst_fls),
    .pipe3_decd_inst_ldr(p3_inst_ldr),
    .pipe3_decd_inst_size(p3_inst_size),
    .pipe3_decd_inst_type(p3_inst_type),
    .pipe3_decd_lsfifo(p3_lsfifo),
    .pipe3_decd_off_0_extend(p3_off_0_extend),
    .pipe3_decd_offset(p3_offset),
    .pipe3_decd_offset_plus(p3_offset_plus),
    .pipe3_decd_shift(p3_shift),
    .pipe3_decd_sign_extend(p3_sign_extend)
  );

  ct_idu_rf_pipe4_decd u_pipe4 (
    .cp0_lsu_fencei_broad_dis(1'b0),
    .cp0_lsu_fencerw_broad_dis(1'b0),
    .cp0_lsu_tlb_broad_dis(1'b0),
    .pipe4_decd_dst_preg(7'b0),
    .pipe4_decd_opcode(slot_opcode),
    .pipe4_decd_atomic(p4_atomic),
    .pipe4_decd_fence_mode(p4_fence_mode),
    .pipe4_decd_icc(p4_icc),
    .pipe4_decd_inst_fls(p4_inst_fls),
    .pipe4_decd_inst_flush(p4_inst_flush),
    .pipe4_decd_inst_mode(p4_inst_mode),
    .pipe4_decd_inst_share(p4_inst_share),
    .pipe4_decd_inst_size(p4_inst_size),
    .pipe4_decd_inst_str(p4_inst_str),
    .pipe4_decd_inst_type(p4_inst_type),
    .pipe4_decd_lsfifo(p4_lsfifo),
    .pipe4_decd_mmu_req(p4_mmu_req),
    .pipe4_decd_off_0_extend(p4_off_0_extend),
    .pipe4_decd_offset(p4_offset),
    .pipe4_decd_offset_plus(p4_offset_plus),
    .pipe4_decd_shift(p4_shift),
    .pipe4_decd_st(p4_st),
    .pipe4_decd_sync_fence(p4_sync_fence)
  );

  // ---------------- 4-state aware fixed-width hex writers ----------------
  function has_xz64;
    input [63:0] v;
    begin
      has_xz64 = ((^v) === 1'bx);
    end
  endfunction

  task wr1;   input integer fd; input        v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%x\"",v);   end endtask
  task wr2;   input integer fd; input [1:0]  v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%x\"",v);   end endtask
  task wr3;   input integer fd; input [2:0]  v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%x\"",v);   end endtask
  task wr4;   input integer fd; input [3:0]  v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%x\"",v);   end endtask
  task wr5;   input integer fd; input [4:0]  v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%02x\"",v); end endtask
  task wr6;   input integer fd; input [5:0]  v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%02x\"",v); end endtask
  task wr8;   input integer fd; input [7:0]  v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%02x\"",v); end endtask
  task wr10;  input integer fd; input [9:0]  v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%03x\"",v); end endtask
  task wr12;  input integer fd; input [11:0] v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%03x\"",v); end endtask
  task wr13;  input integer fd; input [12:0] v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%04x\"",v); end endtask
  task wr16;  input integer fd; input [15:0] v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%04x\"",v); end endtask
  task wr21;  input integer fd; input [20:0] v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%06x\"",v); end endtask
  task wr32;  input integer fd; input [31:0] v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%08x\"",v); end endtask
  task wr64;  input integer fd; input [63:0] v; begin if (has_xz64(v)) $fwrite(fd,"\"x\""); else $fwrite(fd,"\"0x%016x\"",v); end endtask

  integer fd_out;

  // ---------------- JSONL dump helpers ----------------
  task dump_luop;
    begin
      $fwrite(fd_out, "\"op_class\":");     wr5(fd_out, luop[`UISA_LUOP_OP_CLASS]);
      $fwrite(fd_out, ",\"function_id\":"); wr8(fd_out, luop[`UISA_LUOP_FUNCTION_ID]);
      $fwrite(fd_out, ",\"ext_func\":");    wr16(fd_out, luop[`UISA_LUOP_EXT_FUNC]);
      $fwrite(fd_out, ",\"src0_class\":");  wr4(fd_out, luop[`UISA_LUOP_SRC0_CLASS]);
      $fwrite(fd_out, ",\"src0_idx\":");    wr6(fd_out, luop[`UISA_LUOP_SRC0_IDX]);
      $fwrite(fd_out, ",\"src0_vld\":");    wr1(fd_out, luop[`UISA_LUOP_SRC0_VLD]);
      $fwrite(fd_out, ",\"src1_class\":");  wr4(fd_out, luop[`UISA_LUOP_SRC1_CLASS]);
      $fwrite(fd_out, ",\"src1_idx\":");    wr6(fd_out, luop[`UISA_LUOP_SRC1_IDX]);
      $fwrite(fd_out, ",\"src1_vld\":");    wr1(fd_out, luop[`UISA_LUOP_SRC1_VLD]);
      $fwrite(fd_out, ",\"src2_class\":");  wr4(fd_out, luop[`UISA_LUOP_SRC2_CLASS]);
      $fwrite(fd_out, ",\"src2_idx\":");    wr6(fd_out, luop[`UISA_LUOP_SRC2_IDX]);
      $fwrite(fd_out, ",\"src2_vld\":");    wr1(fd_out, luop[`UISA_LUOP_SRC2_VLD]);
      $fwrite(fd_out, ",\"dst_class\":");   wr4(fd_out, luop[`UISA_LUOP_DST_CLASS]);
      $fwrite(fd_out, ",\"dst_idx\":");     wr6(fd_out, luop[`UISA_LUOP_DST_IDX]);
      $fwrite(fd_out, ",\"dst_vld\":");     wr1(fd_out, luop[`UISA_LUOP_DST_VLD]);
      $fwrite(fd_out, ",\"pred_src_class\":"); wr4(fd_out, luop[`UISA_LUOP_PRED_SRC_CLASS]);
      $fwrite(fd_out, ",\"pred_src_idx\":");   wr6(fd_out, luop[`UISA_LUOP_PRED_SRC_IDX]);
      $fwrite(fd_out, ",\"pred_src_vld\":");   wr1(fd_out, luop[`UISA_LUOP_PRED_SRC_VLD]);
      $fwrite(fd_out, ",\"pred_dst_class\":"); wr4(fd_out, luop[`UISA_LUOP_PRED_DST_CLASS]);
      $fwrite(fd_out, ",\"pred_dst_idx\":");   wr6(fd_out, luop[`UISA_LUOP_PRED_DST_IDX]);
      $fwrite(fd_out, ",\"pred_dst_vld\":");   wr1(fd_out, luop[`UISA_LUOP_PRED_DST_VLD]);
      $fwrite(fd_out, ",\"operand_size\":");   wr4(fd_out, luop[`UISA_LUOP_OPERAND_SIZE]);
      $fwrite(fd_out, ",\"result_mode\":");    wr4(fd_out, luop[`UISA_LUOP_RESULT_MODE]);
      $fwrite(fd_out, ",\"imm\":");            wr32(fd_out, luop[`UISA_LUOP_IMM]);
      $fwrite(fd_out, ",\"imm_kind\":");       wr2(fd_out, luop[`UISA_LUOP_IMM_KIND]);
      $fwrite(fd_out, ",\"pc_src\":");         wr1(fd_out, luop[`UISA_LUOP_PC_SRC]);
      $fwrite(fd_out, ",\"macro_ref\":");      wr4(fd_out, luop[`UISA_LUOP_MACRO_REF]);
      $fwrite(fd_out, ",\"group_seq\":");      wr6(fd_out, luop[`UISA_LUOP_GROUP_SEQ]);
      $fwrite(fd_out, ",\"first\":");          wr1(fd_out, luop[`UISA_LUOP_FIRST]);
      $fwrite(fd_out, ",\"last\":");           wr1(fd_out, luop[`UISA_LUOP_LAST]);
      $fwrite(fd_out, ",\"attributes\":");     wr12(fd_out, luop[`UISA_LUOP_ATTRIBUTES]);
    end
  endtask

  task dump_pipe0;
    begin
      $fwrite(fd_out, "\"pipe0\":{\"eu_sel\":"); wr4(fd_out, p0_eu_sel);
      $fwrite(fd_out, ",\"func\":");             wr5(fd_out, p0_func);
      $fwrite(fd_out, ",\"imm\":");              wr6(fd_out, p0_imm);
      $fwrite(fd_out, ",\"sel\":");              wr21(fd_out, p0_sel);
      $fwrite(fd_out, ",\"src1_imm\":");         wr64(fd_out, p0_src1_imm);
      $fwrite(fd_out, "}");
    end
  endtask

  task dump_pipe1;
    begin
      $fwrite(fd_out, "\"pipe1\":{\"eu_sel\":"); wr2(fd_out, p1_eu_sel);
      $fwrite(fd_out, ",\"func\":");             wr5(fd_out, p1_func);
      $fwrite(fd_out, ",\"imm\":");              wr6(fd_out, p1_imm);
      $fwrite(fd_out, ",\"mult_func\":");        wr8(fd_out, p1_mult_func);
      $fwrite(fd_out, ",\"sel\":");              wr21(fd_out, p1_sel);
      $fwrite(fd_out, ",\"src1_imm\":");         wr64(fd_out, p1_src1_imm);
      $fwrite(fd_out, "}");
    end
  endtask

  task dump_pipe2;
    begin
      $fwrite(fd_out, "\"pipe2\":{\"func\":");   wr8(fd_out, p2_func);
      $fwrite(fd_out, ",\"offset\":");           wr21(fd_out, p2_offset);
      $fwrite(fd_out, ",\"src1_imm\":");         wr64(fd_out, p2_src1_imm);
      $fwrite(fd_out, "}");
    end
  endtask

  task dump_pipe3;
    begin
      $fwrite(fd_out, "\"pipe3\":{\"atomic\":"); wr1(fd_out, p3_atomic);
      $fwrite(fd_out, ",\"inst_fls\":");          wr1(fd_out, p3_inst_fls);
      $fwrite(fd_out, ",\"inst_ldr\":");          wr1(fd_out, p3_inst_ldr);
      $fwrite(fd_out, ",\"inst_size\":");         wr2(fd_out, p3_inst_size);
      $fwrite(fd_out, ",\"inst_type\":");         wr2(fd_out, p3_inst_type);
      $fwrite(fd_out, ",\"lsfifo\":");            wr1(fd_out, p3_lsfifo);
      $fwrite(fd_out, ",\"off_0_extend\":");      wr1(fd_out, p3_off_0_extend);
      $fwrite(fd_out, ",\"offset\":");            wr12(fd_out, p3_offset);
      $fwrite(fd_out, ",\"offset_plus\":");       wr13(fd_out, p3_offset_plus);
      $fwrite(fd_out, ",\"shift\":");             wr4(fd_out, p3_shift);
      $fwrite(fd_out, ",\"sign_extend\":");       wr1(fd_out, p3_sign_extend);
      $fwrite(fd_out, "}");
    end
  endtask

  task dump_pipe4;
    begin
      $fwrite(fd_out, "\"pipe4\":{\"atomic\":"); wr1(fd_out, p4_atomic);
      $fwrite(fd_out, ",\"fence_mode\":");        wr4(fd_out, p4_fence_mode);
      $fwrite(fd_out, ",\"icc\":");               wr1(fd_out, p4_icc);
      $fwrite(fd_out, ",\"inst_fls\":");          wr1(fd_out, p4_inst_fls);
      $fwrite(fd_out, ",\"inst_flush\":");        wr1(fd_out, p4_inst_flush);
      $fwrite(fd_out, ",\"inst_mode\":");         wr2(fd_out, p4_inst_mode);
      $fwrite(fd_out, ",\"inst_share\":");        wr1(fd_out, p4_inst_share);
      $fwrite(fd_out, ",\"inst_size\":");         wr2(fd_out, p4_inst_size);
      $fwrite(fd_out, ",\"inst_str\":");          wr1(fd_out, p4_inst_str);
      $fwrite(fd_out, ",\"inst_type\":");         wr2(fd_out, p4_inst_type);
      $fwrite(fd_out, ",\"lsfifo\":");            wr1(fd_out, p4_lsfifo);
      $fwrite(fd_out, ",\"mmu_req\":");           wr1(fd_out, p4_mmu_req);
      $fwrite(fd_out, ",\"off_0_extend\":");      wr1(fd_out, p4_off_0_extend);
      $fwrite(fd_out, ",\"offset\":");            wr12(fd_out, p4_offset);
      $fwrite(fd_out, ",\"offset_plus\":");       wr13(fd_out, p4_offset_plus);
      $fwrite(fd_out, ",\"shift\":");             wr4(fd_out, p4_shift);
      $fwrite(fd_out, ",\"st\":");                wr1(fd_out, p4_st);
      $fwrite(fd_out, ",\"sync_fence\":");        wr1(fd_out, p4_sync_fence);
      $fwrite(fd_out, "}");
    end
  endtask

  // ---------------- main ----------------
  integer fd;
  integer rc;
  integer idx;
  integer i_length, i_role, i_inst_type, i_split;
  integer i_fs, i_frm, i_vill, i_cskyee, i_layer;
  reg [31:0] v_opcode;
  reg [9:0]  v_inst_type;
  reg [8*256-1:0] line;
  reg [8*32-1:0]  v_tag;

  initial begin
    fd = $fopen("vectors.hex", "r");
    if (fd == 0) begin
      $display("ERROR: cannot open vectors.hex");
      $finish;
    end
    fd_out = $fopen("rtl_out.jsonl", "w");
    if (fd_out == 0) begin
      $display("ERROR: cannot open rtl_out.jsonl");
      $finish;
    end

    slot_opcode = 32'b0;
    slot_length = 1'b1;
    slot_inst_type = 10'b0;
    slot_split = 1'b0;
    slot_role = 4'b0;
    cp0_idu_fs = 2'b0;
    cp0_idu_frm = 3'b0;
    cp0_idu_vill = 1'b0;
    cp0_idu_cskyee = 1'b0;
    idx = 0;

    while (!$feof(fd)) begin
      rc = $fgets(line, fd);
      if (rc > 0) begin
        if (line[8*rc-1 -: 8] != 8'h23 &&
            line[8*rc-1 -: 8] != 8'h0a &&
            line[8*rc-1 -: 8] != 8'h0d &&
            line[8*rc-1 -: 8] != 8'h00) begin
          rc = $sscanf(line, "%h %d %d %h %d %d %d %d %d %d %s",
                       v_opcode, i_length, i_role, v_inst_type, i_split,
                       i_fs, i_frm, i_vill, i_cskyee, i_layer, v_tag);
          if (rc == 11) begin
            slot_opcode    = v_opcode;
            slot_length    = i_length[0] ? 1'b1 : 1'b0;
            slot_inst_type = v_inst_type;
            slot_split     = i_split[0] ? 1'b1 : 1'b0;
            slot_role      = i_role[3:0];
            cp0_idu_fs     = i_fs[1:0];
            cp0_idu_frm    = i_frm[2:0];
            cp0_idu_vill   = i_vill[0] ? 1'b1 : 1'b0;
            cp0_idu_cskyee = i_cskyee[0] ? 1'b1 : 1'b0;

            #1;

            $fwrite(fd_out, "{\"idx\":%0d,\"vec\":\"0x%08x\",\"length\":%0d,\"role\":%0d,\"inst_type\":\"0x%03x\",\"split\":%0d,\"fs\":%0d,\"frm\":%0d,\"vill\":%0d,\"cskyee\":%0d,\"layer\":%0d,\"tag\":\"%0s\",",
                    idx, v_opcode, i_length, i_role, v_inst_type, i_split,
                    i_fs, i_frm, i_vill, i_cskyee, i_layer, v_tag);
            $fwrite(fd_out, "\"adapter\":{\"luop\":{");
            dump_luop;
            $fwrite(fd_out, "},\"cf_kind\":");     wr4(fd_out, cf_kind);
            $fwrite(fd_out, ",\"exc_class\":");    wr6(fd_out, exc_class);
            $fwrite(fd_out, ",\"exc_vld\":");      wr1(fd_out, exc_vld);
            $fwrite(fd_out, ",\"privileged\":");   wr1(fd_out, privileged);
            $fwrite(fd_out, ",\"serial_before\":"); wr1(fd_out, serial_before);
            $fwrite(fd_out, ",\"serial_after\":"); wr1(fd_out, serial_after);
            $fwrite(fd_out, ",\"inst_len\":");     wr5(fd_out, inst_len);
            $fwrite(fd_out, "},\"legacy\":{");
            dump_pipe0; $fwrite(fd_out, ",");
            dump_pipe1; $fwrite(fd_out, ",");
            dump_pipe2; $fwrite(fd_out, ",");
            dump_pipe3; $fwrite(fd_out, ",");
            dump_pipe4;
            $fwrite(fd_out, "}}\n");
            idx = idx + 1;
          end else begin
            $display("WARN: skipping malformed line rc=%0d", rc);
          end
        end
      end
    end
    $fclose(fd);
    $fclose(fd_out);
    $display("tb_lanea: drove %0d vectors -> rtl_out.jsonl", idx);
    $finish;
  end

endmodule
