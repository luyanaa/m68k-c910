// -----------------------------------------------------------------------------
// ct_idu_uop_rv64
// RV64 -> logical_uop combinational decode adapter (post-split slot view).
//
// Pure Verilog-2001, combinational only, no latches.
// Interface contract: doc/arch/pass1-contract.md §2.
// Legacy ground truth: doc/arch/recon/rf-pipe-decoder-semantics.md.
// Ports/role encoding: core/rtl/ADAPTER-PORTS.md.
// -----------------------------------------------------------------------------
`include "uisa_defs.v"

module ct_idu_uop_rv64 (
  // ---- post-split legacy slot view ----
  input  [31:0] slot_opcode,
  input         slot_length,        // IR_LENGTH: 1 = 4-byte, 0 = 2-byte compressed
  input  [9:0]  slot_inst_type,     // IR_INST_TYPE one-hot (TYPE_WIDTH = 10)
  input         slot_split,         // IR_SPLIT
  input  [3:0]  slot_role,          // split / AMO role (see ADAPTER-PORTS.md §3)
  // ---- decode context ----
  input  [1:0]  cp0_idu_fs,
  input  [2:0]  cp0_idu_frm,
  input         cp0_idu_vill,
  input         cp0_idu_cskyee,
  // ---- outputs ----
  output reg [161:0] luop,
  output [3:0]   cf_kind,
  output [5:0]   exc_class,
  output        exc_vld,
  output        privileged,
  output        serial_before,
  output        serial_after,
  output [4:0]   inst_len
);

// -----------------------------------------------------------------------------
// Slot role constants (documented in ADAPTER-PORTS.md §3.2)
// -----------------------------------------------------------------------------
localparam [3:0] ROLE_NORMAL      = 4'd0;
localparam [3:0] ROLE_LINK_JMP    = 4'd2;
localparam [3:0] ROLE_AMO_LR      = 4'd3;
localparam [3:0] ROLE_AMO_SC      = 4'd4;
localparam [3:0] ROLE_AMO_LOAD    = 4'd5;
localparam [3:0] ROLE_AMO_ALU     = 4'd6;
localparam [3:0] ROLE_AMO_STORE   = 4'd7;

// -----------------------------------------------------------------------------
// Precomputed immediate values (contract §2.2 canonicalization)
// -----------------------------------------------------------------------------
wire [15:0] cop = slot_opcode[15:0];

wire [31:0] imm_i32 = {{20{slot_opcode[31]}}, slot_opcode[31:20]};
wire [31:0] imm_s32 = {{20{slot_opcode[31]}}, slot_opcode[31:25], slot_opcode[11:7]};
wire [31:0] imm_b32 = {{19{slot_opcode[31]}}, slot_opcode[31], slot_opcode[7],
                       slot_opcode[30:25], slot_opcode[11:8], 1'b0};
wire [31:0] imm_u32 = {slot_opcode[31:12], 12'b0};
wire [31:0] imm_j32 = {{11{slot_opcode[31]}}, slot_opcode[31],
                       slot_opcode[19:12], slot_opcode[20],
                       slot_opcode[30:21], 1'b0};

// compressed immediates (derived from low 16 bits only)
wire [5:0]  cimm6      = {cop[12], cop[6:2]};
wire [31:0] cimm6_sext = {{26{cimm6[5]}}, cimm6};
wire [31:0] clui_imm   = {{14{cimm6[5]}}, cimm6, 12'b0};

wire [9:0]  c4spn_imm10 = {cop[10:7], cop[12:11], cop[5], cop[6], 2'b0};
wire [31:0] c4spn_imm32 = {22'b0, c4spn_imm10};

wire [9:0]  csp_imm10   = {cop[12], cop[4:3], cop[5], cop[2], cop[6], 4'b0};
wire [31:0] csp_imm32   = {{22{csp_imm10[9]}}, csp_imm10};

wire [11:0] cj_imm12    = {cop[12], cop[8], cop[10:9], cop[6], cop[7],
                           cop[2], cop[11], cop[5:3], 1'b0};
wire [31:0] cj_imm32    = {{20{cj_imm12[11]}}, cj_imm12};

wire [8:0]  cb_imm9     = {cop[12], cop[6:5], cop[2], cop[11:10], cop[4:3], 1'b0};
wire [31:0] cb_imm32    = {{23{cb_imm9[8]}}, cb_imm9};

wire [31:0] clw_off   = {25'b0, cop[5], cop[12:10], cop[6], 2'b0};
wire [31:0] cld_off   = {24'b0, cop[6:5], cop[12:10], 3'b0};
wire [31:0] clwsp_off = {24'b0, cop[3:2], cop[12], cop[6:4], 2'b0};
wire [31:0] cldsp_off = {23'b0, cop[4:2], cop[12], cop[6:5], 3'b0};
wire [31:0] cswsp_off = {24'b0, cop[8:7], cop[12:9], 2'b0};
wire [31:0] csdsp_off = {23'b0, cop[9:7], cop[12:10], 3'b0};

// compressed register fields
wire [4:0] crd5   = cop[11:7];
wire [4:0] crs2_5 = cop[6:2];
wire [4:0] crdp   = {2'b01, cop[4:2]};
wire [4:0] crs1p  = {2'b01, cop[9:7]};

// compressed dispatch view {op[15:10], op[6:5], op[1:0]} (semantics doc §0.1)
wire [9:0] cview = {cop[15:10], cop[6:5], cop[1:0]};

// T-Head ext/extu width-1 field: op[31:26] - op[25:20]
wire [5:0] ext_offset = slot_opcode[31:26] - slot_opcode[25:20];

// AMO / cache / indexed helpers (adjudication B8/B9)
wire [4:0] amo_f5 = slot_opcode[31:27];
wire amo_is_amo = (amo_f5 == 5'b00000) || (amo_f5 == 5'b00001) ||
                  (amo_f5 == 5'b00100) || (amo_f5 == 5'b01000) ||
                  (amo_f5 == 5'b01100) || (amo_f5 == 5'b10000) ||
                  (amo_f5 == 5'b10100) || (amo_f5 == 5'b11000) ||
                  (amo_f5 == 5'b11100);
wire amo_aq = slot_opcode[26];
wire amo_rl = slot_opcode[25];
wire [11:0] amo_attrs = {6'b0, amo_rl, amo_aq, 4'b0};

wire [5:0] cache_subop = slot_opcode[25:20];
wire cache_share = (cache_subop == 6'h11) || (cache_subop == 6'h2A) ||
                   (cache_subop == 6'h29) || (cache_subop == 6'h2B) ||
                   (cache_subop == 6'h38) || (cache_subop == 6'h19) ||
                   (cache_subop == 6'h1B);
wire cache_flush = (cache_subop == 6'h1A) || (cache_subop == 6'h1B);
wire cache_mmu   = (cache_subop == 6'h26) || (cache_subop == 6'h25) ||
                   (cache_subop == 6'h27) || (cache_subop == 6'h24) ||
                   (cache_subop == 6'h30);
wire [11:0] cache_attrs = {3'b0, cache_mmu, 1'b0, 1'b0, cache_flush, cache_share, 4'b0};

// custom indexed load/store size and signs
wire [4:0] idx_top5  = slot_opcode[31:27];
wire       idx_word  = (slot_opcode[30:29] == 2'b10);
wire       idx_byte  = (slot_opcode[30:29] == 2'b00);
wire       idx_half  = (slot_opcode[30:29] == 2'b01);
wire       idx_uns   = slot_opcode[31];

// FP classification / legality wires
wire fp0_sel = (slot_opcode[6:0] == 7'b1010011);
wire fp1_sel = ({slot_opcode[6:4], slot_opcode[1:0]} == 5'b10011);
wire fp_sel  = fp0_sel || fp1_sel;
// vsetvli/vsetivli/vsetvl config encodings (exempt from vill illegalization, F.5)
wire vec_cfg_vsetvli  = (slot_opcode[14:12] == 3'b111) &&
                        (slot_opcode[31] == 1'b0);
wire vec_cfg_vsetivli = (slot_opcode[14:12] == 3'b111) &&
                        (slot_opcode[31:30] == 2'b11);
wire vec_cfg_vsetvl   = (slot_opcode[14:12] == 3'b111) &&
                        (slot_opcode[31:25] == 7'b1000000);
wire is_vec_cfg = vec_cfg_vsetvli || vec_cfg_vsetivli || vec_cfg_vsetvl;

// fmv.f.x (fmv.h.x/fmv.w.x/fmv.d.x) width-carrying FP forms: canonical
// operand_size distinguishes B16/B32/B64 (Pass 2b canonical extension).
wire fp_fmv_fx = fp0_sel && (slot_opcode[31:27] == 5'b11110) &&
                 (slot_opcode[14:12] == 3'b000) &&
                 (slot_opcode[24:20] == 5'd0) &&
                 (slot_opcode[26:25] != 2'b11);

function fp0_legal;
  input [31:0] opc;
  begin
    casez ({opc[31:25], opc[24:20], opc[14:12]})
      15'b0001010????????: fp0_legal = 1'b1;
      15'b0000010????????: fp0_legal = 1'b1;
      15'b0000110????????: fp0_legal = 1'b1;
      15'b0001110????????: fp0_legal = 1'b1;
      15'b010111000000???: fp0_legal = 1'b1;
      15'b0010010?????000: fp0_legal = 1'b1;
      15'b0010010?????001: fp0_legal = 1'b1;
      15'b0010010?????010: fp0_legal = 1'b1;
      15'b0010110?????000: fp0_legal = 1'b1;
      15'b0010110?????001: fp0_legal = 1'b1;
      15'b110001000000???: fp0_legal = 1'b1;
      15'b110001000001???: fp0_legal = 1'b1;
      15'b111001000000000: fp0_legal = 1'b1;
      15'b1010010?????010: fp0_legal = 1'b1;
      15'b1010010?????001: fp0_legal = 1'b1;
      15'b1010010?????000: fp0_legal = 1'b1;
      15'b111001000000001: fp0_legal = 1'b1;
      15'b110101000000???: fp0_legal = 1'b1;
      15'b110101000001???: fp0_legal = 1'b1;
      15'b111101000000000: fp0_legal = 1'b1;
      15'b110001000010???: fp0_legal = 1'b1;
      15'b110001000011???: fp0_legal = 1'b1;
      15'b110101000010???: fp0_legal = 1'b1;
      15'b110101000011???: fp0_legal = 1'b1;
      15'b010000000010???: fp0_legal = 1'b1;
      15'b010001000000???: fp0_legal = 1'b1;
      15'b010000100010???: fp0_legal = 1'b1;
      15'b010001000001???: fp0_legal = 1'b1;
      15'b0000000????????: fp0_legal = 1'b1;
      15'b0000100????????: fp0_legal = 1'b1;
      15'b0001000????????: fp0_legal = 1'b1;
      15'b0001100????????: fp0_legal = 1'b1;
      15'b010110000000???: fp0_legal = 1'b1;
      15'b0010000?????000: fp0_legal = 1'b1;
      15'b0010000?????001: fp0_legal = 1'b1;
      15'b0010000?????010: fp0_legal = 1'b1;
      15'b0010100?????000: fp0_legal = 1'b1;
      15'b0010100?????001: fp0_legal = 1'b1;
      15'b110000000000???: fp0_legal = 1'b1;
      15'b110000000001???: fp0_legal = 1'b1;
      15'b111000000000000: fp0_legal = 1'b1;
      15'b1010000?????010: fp0_legal = 1'b1;
      15'b1010000?????001: fp0_legal = 1'b1;
      15'b1010000?????000: fp0_legal = 1'b1;
      15'b111000000000001: fp0_legal = 1'b1;
      15'b110100000000???: fp0_legal = 1'b1;
      15'b110100000001???: fp0_legal = 1'b1;
      15'b111100000000000: fp0_legal = 1'b1;
      15'b110000000010???: fp0_legal = 1'b1;
      15'b110000000011???: fp0_legal = 1'b1;
      15'b110100000010???: fp0_legal = 1'b1;
      15'b110100000011???: fp0_legal = 1'b1;
      15'b0000001????????: fp0_legal = 1'b1;
      15'b0000101????????: fp0_legal = 1'b1;
      15'b0001001????????: fp0_legal = 1'b1;
      15'b0001101????????: fp0_legal = 1'b1;
      15'b010110100000???: fp0_legal = 1'b1;
      15'b0010001?????000: fp0_legal = 1'b1;
      15'b0010001?????001: fp0_legal = 1'b1;
      15'b0010001?????010: fp0_legal = 1'b1;
      15'b0010101?????000: fp0_legal = 1'b1;
      15'b0010101?????001: fp0_legal = 1'b1;
      15'b010000000001???: fp0_legal = 1'b1;
      15'b010000100000???: fp0_legal = 1'b1;
      15'b1010001?????010: fp0_legal = 1'b1;
      15'b1010001?????001: fp0_legal = 1'b1;
      15'b1010001?????000: fp0_legal = 1'b1;
      15'b111000100000001: fp0_legal = 1'b1;
      15'b110000100000???: fp0_legal = 1'b1;
      15'b110000100001???: fp0_legal = 1'b1;
      15'b110100100000???: fp0_legal = 1'b1;
      15'b110100100001???: fp0_legal = 1'b1;
      15'b110000100010???: fp0_legal = 1'b1;
      15'b110000100011???: fp0_legal = 1'b1;
      15'b111000100000000: fp0_legal = 1'b1;
      15'b110100100010???: fp0_legal = 1'b1;
      15'b110100100011???: fp0_legal = 1'b1;
      15'b111100100000000: fp0_legal = 1'b1;
      default:             fp0_legal = 1'b0;
    endcase
  end
endfunction

function fp1_legal;
  input [31:0] opc;
  begin
    casez ({opc[26:25], opc[4:2]})
      5'b10000: fp1_legal = 1'b1;
      5'b10001: fp1_legal = 1'b1;
      5'b10010: fp1_legal = 1'b1;
      5'b10011: fp1_legal = 1'b1;
      5'b00000: fp1_legal = 1'b1;
      5'b00001: fp1_legal = 1'b1;
      5'b00010: fp1_legal = 1'b1;
      5'b00011: fp1_legal = 1'b1;
      5'b01000: fp1_legal = 1'b1;
      5'b01001: fp1_legal = 1'b1;
      5'b01010: fp1_legal = 1'b1;
      5'b01011: fp1_legal = 1'b1;
      default:  fp1_legal = 1'b0;
    endcase
  end
endfunction

// Adjudication G.2: canonical register-field mapping for 6-bit indices.
// idx=32 is the Pass 1 TEMP_INT window (size 1) -> (TEMP_INT, idx 0);
// idx 33..63 are reserved and preserved as-is (current behavior).
function [9:0] regnorm;
  input [3:0] cls;
  input [5:0] idx;
  begin
    if (idx == 6'd32) begin
      regnorm[9:6] = `UISA_RC_TEMP_INT;
      regnorm[5:0] = 6'd0;
    end else begin
      regnorm[9:6] = cls;
      regnorm[5:0] = idx;
    end
  end
endfunction

wire fp_pattern_ok = fp0_sel ? fp0_legal(slot_opcode) : fp1_legal(slot_opcode);
wire fp_round_ok   = !((slot_opcode[14:12] == 3'b101) || (slot_opcode[14:12] == 3'b110)) &&
                     !((slot_opcode[14:12] == 3'b111) &&
                       ((cp0_idu_frm == 3'b101) || (cp0_idu_frm == 3'b110) || (cp0_idu_frm == 3'b111)));
wire fp_ctx_ok     = (cp0_idu_fs != 2'b00);
wire fp_legal      = fp_sel && fp_pattern_ok && fp_round_ok && fp_ctx_ok;

// pseudo opcodes (uop-spec §7)
wire is_pseudo_auipc = (slot_opcode[6:0] == 7'b0011111);
wire is_sync_pseudo  = (slot_opcode == 32'h01b0000b);

// -----------------------------------------------------------------------------
// Internal decoded field registers
// -----------------------------------------------------------------------------
reg [4:0]  v_op_class;
reg [7:0]  v_fn;
reg [15:0] v_ext;
reg [3:0]  v_s0_cls, v_s1_cls, v_s2_cls, v_d_cls;
reg [5:0]  v_s0_idx, v_s1_idx, v_s2_idx, v_d_idx;
reg        v_s0_vld, v_s1_vld, v_s2_vld, v_d_vld;
reg [3:0]  v_opsz, v_rmode;
reg [31:0] v_imm;
reg [1:0]  v_immk;
reg        v_pcsrc;
reg [11:0] v_attrs;
reg [3:0]  v_cf;
reg [5:0]  v_exc;
reg        v_excv, v_priv, v_serb, v_sera;
reg        v_illegal;
reg [3:0]  v_role_eff;
reg [3:0]  norm_cls;
reg [5:0]  norm_idx;

// -----------------------------------------------------------------------------
// Main combinational decode
// -----------------------------------------------------------------------------
always @* begin
  v_op_class = `UISA_OC_INT_ALU;
  v_fn       = `UISA_FN_ADD;
  v_ext      = 16'd0;
  v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd0; v_s0_vld = 1'b0;
  v_s1_cls   = `UISA_RC_INT; v_s1_idx = 6'd0; v_s1_vld = 1'b0;
  v_s2_cls   = `UISA_RC_INT; v_s2_idx = 6'd0; v_s2_vld = 1'b0;
  v_d_cls    = `UISA_RC_INT; v_d_idx  = 6'd0; v_d_vld  = 1'b0;
  v_opsz     = `UISA_OS_B64;
  v_rmode    = `UISA_RM_NONE;
  v_imm      = 32'd0;
  v_immk     = `UISA_IK_NONE;
  v_pcsrc    = 1'b0;
  v_attrs    = 12'd0;
  v_cf       = `UISA_CF_SEQ;
  v_exc      = `UISA_XC_NONE;
  v_excv     = 1'b0;
  v_priv     = 1'b0;
  v_serb     = 1'b0;
  v_sera     = 1'b0;
  v_illegal  = 1'b1;
  v_role_eff = slot_role;

  if (is_pseudo_auipc) begin
    // split_short type0 piece-0: pseudo-AUIPC link address write
    v_illegal = 1'b0;
    v_op_class = `UISA_OC_INT_ALU;
    v_fn       = `UISA_FN_ADD;
    v_d_cls    = `UISA_RC_INT;
    v_d_idx    = {1'b0, slot_opcode[11:7]};
    v_d_vld    = (slot_opcode[11:7] != 5'd0);
    v_imm      = slot_length ? 32'd4 : 32'd2; // adjudication B11
    v_immk     = `UISA_IK_INLINE;
    v_pcsrc    = 1'b1;
  end
  else if (is_sync_pseudo) begin
    // uop-spec §7 synthetic sync (fence expander trailer)
    v_illegal = 1'b0;
    v_op_class = `UISA_OC_BARRIER;
    v_fn       = `UISA_FN_DRAIN;
    v_ext      = {5'b0, slot_opcode[25:15]};
    v_attrs    = cache_attrs;
    v_serb     = 1'b1;
    v_sera     = 1'b1;
  end
  else if (!slot_length) begin
    // ======================= compressed (16-bit) =======================
    casez (cview)
      // ---- quadrant 00: loads/stores ----
      10'b000???_??00: begin // c.addi4spn
        if (c4spn_imm10 != 10'd0) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_INT_ALU;
          v_fn       = `UISA_FN_ADD;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
          v_d_cls    = `UISA_RC_INT; v_d_idx = {1'b0, crdp}; v_d_vld = 1'b1;
          v_imm      = c4spn_imm32;
          v_immk     = `UISA_IK_INLINE;
        end
      end
      10'b001???_??00: begin // c.fld
        if (cp0_idu_fs != 2'b00) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_LOAD;
          v_fn       = `UISA_FN_LD_FP;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
          v_opsz     = `UISA_OS_B64;
          v_rmode    = `UISA_RM_NONE;
          v_imm      = cld_off;
          v_immk     = `UISA_IK_INLINE;
        end
      end
      10'b010???_??00: begin // c.lw
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_LOAD;
        v_fn       = `UISA_FN_LD;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crdp};  v_d_vld  = 1'b1;
        v_opsz     = `UISA_OS_B32;
        v_rmode    = `UISA_RM_SEXT;
        v_imm      = clw_off;
        v_immk     = `UISA_IK_INLINE;
      end
      10'b011???_??00: begin // c.ld
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_LOAD;
        v_fn       = `UISA_FN_LD;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crdp};  v_d_vld  = 1'b1;
        v_imm      = cld_off;
        v_immk     = `UISA_IK_INLINE;
      end
      10'b101???_??00: begin // c.fsd
        if (cp0_idu_fs != 2'b00) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_STORE_ADDR;
          v_fn       = `UISA_FN_ST_FP;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
          v_opsz     = `UISA_OS_B64;
          v_rmode    = `UISA_RM_NONE;
          v_imm      = cld_off;
          v_immk     = `UISA_IK_INLINE;
        end
      end
      10'b110???_??00: begin // c.sw
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_STORE_ADDR;
        v_fn       = `UISA_FN_ST;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_opsz     = `UISA_OS_B32;
        v_imm      = clw_off;
        v_immk     = `UISA_IK_INLINE;
      end
      10'b111???_??00: begin // c.sd
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_STORE_ADDR;
        v_fn       = `UISA_FN_ST;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_opsz     = `UISA_OS_B64;
        v_imm      = cld_off;
        v_immk     = `UISA_IK_INLINE;
      end
      // ---- quadrant 01: ALU / branches ----
      10'b000???_??01: begin // c.addi / c.nop
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_ADD;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crd5}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld  = (crd5 != 5'd0);
        v_imm      = cimm6_sext;
        v_immk     = `UISA_IK_INLINE;
      end
      10'b001???_??01: begin // c.addiw
        if (crd5 != 5'd0) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_INT_ALU;
          v_fn       = `UISA_FN_ADD;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crd5}; v_s0_vld = 1'b1;
          v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld  = 1'b1;
          v_opsz     = `UISA_OS_B32;
          v_rmode    = `UISA_RM_W32;
          v_imm      = cimm6_sext;
          v_immk     = `UISA_IK_INLINE;
        end
      end
      10'b010???_??01: begin // c.li
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_LI;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd0; v_s0_vld = 1'b1; // x0 explicit
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld = (crd5 != 5'd0);
        v_imm      = cimm6_sext;
        v_immk     = `UISA_IK_INLINE;
      end
      10'b011???_??01: begin // c.addi16sp / c.lui
        if ({cop[12], cop[6:2]} != 6'b0) begin
          v_illegal = 1'b0;
          if (cop[11:7] == 5'd2) begin
            v_op_class = `UISA_OC_INT_ALU;
            v_fn       = `UISA_FN_ADD;
            v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
            v_d_cls    = `UISA_RC_INT; v_d_idx  = 6'd2; v_d_vld  = 1'b1;
            v_imm      = csp_imm32;
            v_immk     = `UISA_IK_INLINE;
          end else begin
            v_op_class = `UISA_OC_INT_ALU;
            v_fn       = `UISA_FN_LUI;
            v_d_cls    = `UISA_RC_INT; v_d_idx = {1'b0, crd5}; v_d_vld = (crd5 != 5'd0);
            v_imm      = clui_imm;
            v_immk     = `UISA_IK_INLINE;
          end
        end
      end
      10'b100?00_??01: begin // c.srli
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_SHIFT;
        v_fn       = `UISA_FN_LSR;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
        v_imm      = {26'b0, cimm6};
        v_immk     = `UISA_IK_INLINE;
      end
      10'b100?01_??01: begin // c.srai
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_SHIFT;
        v_fn       = `UISA_FN_ASR;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
        v_imm      = {26'b0, cimm6};
        v_immk     = `UISA_IK_INLINE;
      end
      10'b100?10_??01: begin // c.andi
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_AND;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
        v_imm      = cimm6_sext;
        v_immk     = `UISA_IK_INLINE;
      end
      10'b100011_0001: begin // c.sub
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_SUB;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
      end
      10'b100011_0101: begin // c.xor
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_XOR;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
      end
      10'b100011_1001: begin // c.or
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_OR;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
      end
      10'b100011_1101: begin // c.and
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_AND;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
      end
      10'b100111_0001: begin // c.subw
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_SUB;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
        v_opsz     = `UISA_OS_B32;
        v_rmode    = `UISA_RM_W32;
      end
      10'b100111_0101: begin // c.addw
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_ADD;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crdp};  v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crs1p}; v_d_vld  = 1'b1;
        v_opsz     = `UISA_OS_B32;
        v_rmode    = `UISA_RM_W32;
      end
      10'b101???_??01: begin // c.j
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_BRANCH;
        v_fn       = `UISA_FN_JMP;
        v_cf       = `UISA_CF_JMP;
        v_imm      = cj_imm32;
        v_immk     = `UISA_IK_INLINE;
        v_pcsrc    = 1'b1;
      end
      10'b110???_??01: begin // c.beqz
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_BRANCH;
        v_fn       = `UISA_FN_BRCC;
        v_cf       = `UISA_CF_COND_BR;
        v_attrs    = 12'd0;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = 6'd0; v_s1_vld = 1'b1; // compare against x0
        v_imm      = cb_imm32;
        v_immk     = `UISA_IK_INLINE;
        v_pcsrc    = 1'b1;
      end
      10'b111???_??01: begin // c.bnez
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_BRANCH;
        v_fn       = `UISA_FN_BRCC;
        v_cf       = `UISA_CF_COND_BR;
        v_attrs    = 12'd1;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crs1p}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = 6'd0; v_s1_vld = 1'b1;
        v_imm      = cb_imm32;
        v_immk     = `UISA_IK_INLINE;
        v_pcsrc    = 1'b1;
      end
      // ---- quadrant 10 ----
      10'b000???_??10: begin // c.slli
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_SHIFT;
        v_fn       = `UISA_FN_LSL;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crd5}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld  = (crd5 != 5'd0);
        v_imm      = {26'b0, cimm6};
        v_immk     = `UISA_IK_INLINE;
      end
      10'b001???_??10: begin // c.fldsp
        if (cp0_idu_fs != 2'b00) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_LOAD;
          v_fn       = `UISA_FN_LD_FP;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
          v_opsz     = `UISA_OS_B64;
          v_rmode    = `UISA_RM_NONE;
          v_imm      = cldsp_off;
          v_immk     = `UISA_IK_INLINE;
          v_attrs    = `UISA_ATTR_COMP_SP;
        end
      end
      10'b010???_??10: begin // c.lwsp
        if (crd5 != 5'd0) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_LOAD;
          v_fn       = `UISA_FN_LD;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
          v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld = 1'b1;
          v_opsz     = `UISA_OS_B32;
          v_rmode    = `UISA_RM_SEXT;
          v_imm      = clwsp_off;
          v_immk     = `UISA_IK_INLINE;
          v_attrs    = `UISA_ATTR_COMP_SP;
        end
      end
      10'b011???_??10: begin // c.ldsp
        if (crd5 != 5'd0) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_LOAD;
          v_fn       = `UISA_FN_LD;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
          v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld = 1'b1;
          v_imm      = cldsp_off;
          v_immk     = `UISA_IK_INLINE;
          v_attrs    = `UISA_ATTR_COMP_SP;
        end
      end
      10'b1000??_??10: begin // c.jr / c.mv
        if (crs2_5 == 5'b0) begin // c.jr
          if (crd5 != 5'd0) begin
            v_illegal = 1'b0;
            v_op_class = `UISA_OC_BRANCH;
            v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crd5}; v_s0_vld = 1'b1;
            v_imm      = 32'd0;
            v_immk     = `UISA_IK_INLINE;
            v_pcsrc    = 1'b1;
            if ((crd5 == 5'd1) || (crd5 == 5'd5)) begin
              v_fn = `UISA_FN_RET;
              v_cf = `UISA_CF_RET;
            end else begin
              v_fn = `UISA_FN_JMPR;
              v_cf = `UISA_CF_INDIRECT_BR;
            end
          end
        end else begin // c.mv = move rd, rs2 (canonical MOV; x0+rs2 operands)
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_INT_ALU;
          v_fn       = `UISA_FN_MOV;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd0; v_s0_vld = 1'b1;
          v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crs2_5}; v_s1_vld = 1'b1;
          v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld = (crd5 != 5'd0);
        end
      end
      10'b1001??_??10: begin // c.jalr / c.add / c.ebreak
        if (crs2_5 == 5'b0) begin
          if (crd5 == 5'd0) begin // c.ebreak
            v_illegal = 1'b0;
            v_op_class = `UISA_OC_SYSTEM;
            v_fn       = `UISA_FN_EBREAK;
            v_cf       = `UISA_CF_TRAP;
            v_exc      = `UISA_XC_EBREAK;
            v_excv     = 1'b1;
            v_serb     = 1'b1;
            v_sera     = 1'b1;
          end else begin // c.jalr (== jalr x1, 0(rs1))
            v_illegal = 1'b0;
            v_op_class = `UISA_OC_BRANCH;
            v_fn       = `UISA_FN_CALLR;
            v_cf       = `UISA_CF_INDIRECT_CALL;
            v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crd5}; v_s0_vld = 1'b1;
            v_d_cls    = `UISA_RC_INT; v_d_idx  = 6'd1;
            v_d_vld    = (slot_role != ROLE_LINK_JMP);
            v_imm      = 32'd0;
            v_immk     = `UISA_IK_INLINE;
            v_pcsrc    = 1'b1;
          end
        end else begin // c.add rd, rs2
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_INT_ALU;
          v_fn       = `UISA_FN_ADD;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, crd5}; v_s0_vld = 1'b1;
          v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crs2_5}; v_s1_vld = 1'b1;
          v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, crd5}; v_d_vld = (crd5 != 5'd0);
        end
      end
      10'b101???_??10: begin // c.fsdsp
        if (cp0_idu_fs != 2'b00) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_STORE_ADDR;
          v_fn       = `UISA_FN_ST_FP;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
          v_opsz     = `UISA_OS_B64;
          v_rmode    = `UISA_RM_NONE;
          v_imm      = csdsp_off;
          v_immk     = `UISA_IK_INLINE;
          v_attrs    = `UISA_ATTR_COMP_SP;
        end
      end
      10'b110???_??10: begin // c.swsp
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_STORE_ADDR;
        v_fn       = `UISA_FN_ST;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crs2_5}; v_s1_vld = 1'b1;
        v_opsz     = `UISA_OS_B32;
        v_imm      = cswsp_off;
        v_immk     = `UISA_IK_INLINE;
        v_attrs    = `UISA_ATTR_COMP_SP;
      end
      10'b111???_??10: begin // c.sdsp
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_STORE_ADDR;
        v_fn       = `UISA_FN_ST;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = 6'd2; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, crs2_5}; v_s1_vld = 1'b1;
        v_imm      = csdsp_off;
        v_immk     = `UISA_IK_INLINE;
        v_attrs    = `UISA_ATTR_COMP_SP;
      end
      default: begin
        v_illegal = 1'b1;
      end
    endcase
  end
  else if (fp_sel) begin
    // ======================= FP / FMA =======================
    // Pass 2d P2DX canonical payload per INTEGRATION5 §2.2/§2.3:
    // function_id = FP sub-namespace op identity, operand_size = FP format
    // (B16/B32/B64), ext_func[8:0] = raw imm0/vimm/vm_bit sideband.
    if (fp_legal) begin
      v_illegal = 1'b0;
      v_op_class = `UISA_OC_FP;
      v_ext      = {7'b0, slot_opcode[25], slot_opcode[19:15], slot_opcode[14:12]};
      v_attrs    = 12'd0;
      case (slot_opcode[26:25])
        2'b10:   v_opsz = `UISA_OS_B16;
        2'b00:   v_opsz = `UISA_OS_B32;
        2'b01:   v_opsz = `UISA_OS_B64;
        default: v_opsz = `UISA_OS_B64;
      endcase
      if (slot_opcode[6:0] == 7'h53) begin
        case (slot_opcode[31:27])
          5'b00000: v_fn = `UISA_FN_FADD;
          5'b00001: v_fn = `UISA_FN_FSUB;
          5'b00010: v_fn = `UISA_FN_FMUL;
          5'b00011: v_fn = `UISA_FN_FDIV;
          5'b01011: v_fn = `UISA_FN_FSQRT;
          5'b00100: begin
            case (slot_opcode[13:12])
              2'b00: v_fn = `UISA_FN_FSGNJ;
              2'b01: v_fn = `UISA_FN_FSGNJN;
              2'b10: v_fn = `UISA_FN_FSGNJX;
              default: v_fn = 8'd0;
            endcase
          end
          5'b00101: begin
            case (slot_opcode[13:12])
              2'b00: v_fn = `UISA_FN_FMIN;
              2'b01: v_fn = `UISA_FN_FMAX;
              default: v_fn = 8'd0;
            endcase
          end
          5'b10100: begin
            case (slot_opcode[13:12])
              2'b00: v_fn = `UISA_FN_FLE;
              2'b01: v_fn = `UISA_FN_FLT;
              2'b10: v_fn = `UISA_FN_FEQ;
              default: v_fn = 8'd0;
            endcase
          end
          5'b11100: begin
            case (slot_opcode[13:12])
              2'b00: v_fn = `UISA_FN_FMV_X_F;
              2'b01: v_fn = `UISA_FN_FCLASS;
              default: v_fn = 8'd0;
            endcase
          end
          5'b11110: v_fn = `UISA_FN_FMV_F_X;
          5'b11000: begin
            case (slot_opcode[21:20])
              2'b00: v_fn = `UISA_FN_FCVT_W;
              2'b01: v_fn = `UISA_FN_FCVT_WU;
              2'b10: v_fn = `UISA_FN_FCVT_L;
              2'b11: v_fn = `UISA_FN_FCVT_LU;
            endcase
          end
          5'b11010: begin
            case (slot_opcode[21:20])
              2'b00: v_fn = `UISA_FN_FCVT_F_W;
              2'b01: v_fn = `UISA_FN_FCVT_F_WU;
              2'b10: v_fn = `UISA_FN_FCVT_F_L;
              2'b11: v_fn = `UISA_FN_FCVT_F_LU;
            endcase
          end
          5'b01000: begin
            case ({slot_opcode[26:25], slot_opcode[21:20]})
              4'b00_01: v_fn = `UISA_FN_FCVT_S_D;
              4'b01_00: v_fn = `UISA_FN_FCVT_D_S;
              4'b00_10: v_fn = `UISA_FN_FCVT_S_H;
              4'b10_00: v_fn = `UISA_FN_FCVT_H_S;
              4'b01_10: v_fn = `UISA_FN_FCVT_D_H;
              4'b10_01: v_fn = `UISA_FN_FCVT_H_D;
              default:  v_fn = 8'd0;
            endcase
          end
          default: v_fn = 8'd0;
        endcase
      end else begin
        case (slot_opcode[3:2])
          2'b00: v_fn = `UISA_FN_FMADD;
          2'b01: v_fn = `UISA_FN_FMSUB;
          2'b10: v_fn = `UISA_FN_FNMSUB;
          2'b11: v_fn = `UISA_FN_FNMADD;
        endcase
      end
    end
  end
  else begin
    // ======================= 32-bit base ISA =======================
    case (slot_opcode[6:0])
      7'b0110111: begin // LUI
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_LUI;
        v_d_cls    = `UISA_RC_INT; v_d_idx = {1'b0, slot_opcode[11:7]};
        v_d_vld    = (slot_opcode[11:7] != 5'd0);
        v_imm      = imm_u32;
        v_immk     = `UISA_IK_INLINE;
      end
      7'b0010111: begin // AUIPC
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_fn       = `UISA_FN_ADD;
        v_d_cls    = `UISA_RC_INT; v_d_idx = {1'b0, slot_opcode[11:7]};
        v_d_vld    = (slot_opcode[11:7] != 5'd0);
        v_imm      = imm_u32;
        v_immk     = `UISA_IK_INLINE;
        v_pcsrc    = 1'b1;
      end
      7'b1101111: begin // JAL
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_BRANCH;
        v_imm      = imm_j32;
        v_immk     = `UISA_IK_INLINE;
        v_pcsrc    = 1'b1;
        if (slot_opcode[11:7] == 5'd0) begin
          v_fn = `UISA_FN_JMP;
          v_cf = `UISA_CF_JMP;
        end else begin
          v_fn = `UISA_FN_CALL;
          v_cf = `UISA_CF_CALL;
          v_d_cls = `UISA_RC_INT; v_d_idx = {1'b0, slot_opcode[11:7]};
          v_d_vld = (slot_role != ROLE_LINK_JMP);
        end
      end
      7'b1100111: begin // JALR
        if (slot_opcode[14:12] == 3'b000) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_BRANCH;
          v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
          v_imm      = imm_i32;
          v_immk     = `UISA_IK_INLINE;
          v_pcsrc    = 1'b1;
          if (slot_opcode[11:7] == 5'd0) begin
            if ((slot_opcode[19:15] == 5'd1) || (slot_opcode[19:15] == 5'd5)) begin
              v_fn = `UISA_FN_RET;
              v_cf = `UISA_CF_RET;
            end else begin
              v_fn = `UISA_FN_JMPR;
              v_cf = `UISA_CF_INDIRECT_BR;
            end
          end else begin
            v_fn = `UISA_FN_CALLR;
            v_cf = `UISA_CF_INDIRECT_CALL;
            v_d_cls = `UISA_RC_INT; v_d_idx = {1'b0, slot_opcode[11:7]};
            v_d_vld = (slot_role != ROLE_LINK_JMP);
          end
        end
      end
      7'b1100011: begin // branches
        case (slot_opcode[14:12])
          3'b000: begin
            v_illegal = 1'b0; v_fn = `UISA_FN_BRCC; v_cf = `UISA_CF_COND_BR;
            v_attrs = 12'd0;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_imm = imm_b32; v_immk = `UISA_IK_INLINE; v_pcsrc = 1'b1;
            v_op_class = `UISA_OC_BRANCH;
          end
          3'b001: begin
            v_illegal = 1'b0; v_fn = `UISA_FN_BRCC; v_cf = `UISA_CF_COND_BR;
            v_attrs = 12'd1;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_imm = imm_b32; v_immk = `UISA_IK_INLINE; v_pcsrc = 1'b1;
            v_op_class = `UISA_OC_BRANCH;
          end
          3'b100: begin
            v_illegal = 1'b0; v_fn = `UISA_FN_BRCC; v_cf = `UISA_CF_COND_BR;
            v_attrs = 12'd2;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_imm = imm_b32; v_immk = `UISA_IK_INLINE; v_pcsrc = 1'b1;
            v_op_class = `UISA_OC_BRANCH;
          end
          3'b101: begin
            v_illegal = 1'b0; v_fn = `UISA_FN_BRCC; v_cf = `UISA_CF_COND_BR;
            v_attrs = 12'd3;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_imm = imm_b32; v_immk = `UISA_IK_INLINE; v_pcsrc = 1'b1;
            v_op_class = `UISA_OC_BRANCH;
          end
          3'b110: begin
            v_illegal = 1'b0; v_fn = `UISA_FN_BRCC; v_cf = `UISA_CF_COND_BR;
            v_attrs = 12'd4;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_imm = imm_b32; v_immk = `UISA_IK_INLINE; v_pcsrc = 1'b1;
            v_op_class = `UISA_OC_BRANCH;
          end
          3'b111: begin
            v_illegal = 1'b0; v_fn = `UISA_FN_BRCC; v_cf = `UISA_CF_COND_BR;
            v_attrs = 12'd5;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_imm = imm_b32; v_immk = `UISA_IK_INLINE; v_pcsrc = 1'b1;
            v_op_class = `UISA_OC_BRANCH;
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0000011: begin // LOAD
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_LOAD;
        v_fn       = `UISA_FN_LD;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
        v_d_vld    = (slot_opcode[11:7] != 5'd0);
        v_imm      = imm_i32;
        v_immk     = `UISA_IK_INLINE;
        case (slot_opcode[14:12])
          3'b000: begin v_opsz = `UISA_OS_B8;  v_rmode = `UISA_RM_SEXT; end
          3'b001: begin v_opsz = `UISA_OS_B16; v_rmode = `UISA_RM_SEXT; end
          3'b010: begin v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_SEXT; end
          3'b011: begin v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE; end
          3'b100: begin v_opsz = `UISA_OS_B8;  v_rmode = `UISA_RM_ZEXT; end
          3'b101: begin v_opsz = `UISA_OS_B16; v_rmode = `UISA_RM_ZEXT; end
          3'b110: begin v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_ZEXT; end
          default: begin v_illegal = 1'b1; end
        endcase
      end
      7'b0100011: begin // STORE
        case (slot_opcode[14:12])
          3'b000: begin
            v_illegal = 1'b0; v_op_class = `UISA_OC_STORE_ADDR; v_fn = `UISA_FN_ST;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_opsz = `UISA_OS_B8; v_imm = imm_s32; v_immk = `UISA_IK_INLINE;
          end
          3'b001: begin
            v_illegal = 1'b0; v_op_class = `UISA_OC_STORE_ADDR; v_fn = `UISA_FN_ST;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_opsz = `UISA_OS_B16; v_imm = imm_s32; v_immk = `UISA_IK_INLINE;
          end
          3'b010: begin
            v_illegal = 1'b0; v_op_class = `UISA_OC_STORE_ADDR; v_fn = `UISA_FN_ST;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_opsz = `UISA_OS_B32; v_imm = imm_s32; v_immk = `UISA_IK_INLINE;
          end
          3'b011: begin
            v_illegal = 1'b0; v_op_class = `UISA_OC_STORE_ADDR; v_fn = `UISA_FN_ST;
            v_s0_cls = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_s1_cls = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
            v_opsz = `UISA_OS_B64; v_imm = imm_s32; v_immk = `UISA_IK_INLINE;
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0010011: begin // OP-IMM
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
        v_d_vld    = (slot_opcode[11:7] != 5'd0);
        case (slot_opcode[14:12])
          3'b000: begin v_fn = `UISA_FN_ADD; v_imm = imm_i32; v_immk = `UISA_IK_INLINE; end
          3'b010: begin v_fn = `UISA_FN_SLT; v_imm = imm_i32; v_immk = `UISA_IK_INLINE; end
          3'b011: begin v_fn = `UISA_FN_SLTU; v_imm = imm_i32; v_immk = `UISA_IK_INLINE; end
          3'b100: begin v_fn = `UISA_FN_XOR; v_imm = imm_i32; v_immk = `UISA_IK_INLINE; end
          3'b110: begin v_fn = `UISA_FN_OR;  v_imm = imm_i32; v_immk = `UISA_IK_INLINE; end
          3'b111: begin v_fn = `UISA_FN_AND; v_imm = imm_i32; v_immk = `UISA_IK_INLINE; end
          3'b001: begin
            if (slot_opcode[31:26] == 6'b000000) begin
              v_op_class = `UISA_OC_INT_SHIFT;
              v_fn       = `UISA_FN_LSL;
              v_imm      = {26'b0, slot_opcode[25:20]};
              v_immk     = `UISA_IK_INLINE;
            end else v_illegal = 1'b1;
          end
          3'b101: begin
            if (slot_opcode[31:26] == 6'b000000) begin
              v_op_class = `UISA_OC_INT_SHIFT;
              v_fn       = `UISA_FN_LSR;
              v_imm      = {26'b0, slot_opcode[25:20]};
              v_immk     = `UISA_IK_INLINE;
            end else if (slot_opcode[31:26] == 6'b010000) begin
              v_op_class = `UISA_OC_INT_SHIFT;
              v_fn       = `UISA_FN_ASR;
              v_imm      = {26'b0, slot_opcode[25:20]};
              v_immk     = `UISA_IK_INLINE;
            end else v_illegal = 1'b1;
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0011011: begin // OP-IMM-32
        v_illegal = 1'b0;
        v_op_class = `UISA_OC_INT_ALU;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
        v_d_vld    = (slot_opcode[11:7] != 5'd0);
        v_opsz     = `UISA_OS_B32;
        v_rmode    = `UISA_RM_W32;
        case (slot_opcode[14:12])
          3'b000: begin v_fn = `UISA_FN_ADD; v_imm = imm_i32; v_immk = `UISA_IK_INLINE; end
          3'b001: begin
            if (slot_opcode[31:25] == 7'b0000000) begin
              v_op_class = `UISA_OC_INT_SHIFT;
              v_fn       = `UISA_FN_LSL;
              v_imm      = {27'b0, slot_opcode[24:20]};
              v_immk     = `UISA_IK_INLINE;
            end else v_illegal = 1'b1;
          end
          3'b101: begin
            if (slot_opcode[31:25] == 7'b0000000) begin
              v_op_class = `UISA_OC_INT_SHIFT;
              v_fn       = `UISA_FN_LSR;
              v_imm      = {27'b0, slot_opcode[24:20]};
              v_immk     = `UISA_IK_INLINE;
            end else if (slot_opcode[31:25] == 7'b0100000) begin
              v_op_class = `UISA_OC_INT_SHIFT;
              v_fn       = `UISA_FN_ASR;
              v_imm      = {27'b0, slot_opcode[24:20]};
              v_immk     = `UISA_IK_INLINE;
            end else v_illegal = 1'b1;
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0110011: begin // OP (64-bit)
        v_op_class = `UISA_OC_INT_ALU;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
        v_d_vld    = (slot_opcode[11:7] != 5'd0);
        case (slot_opcode[31:25])
          7'b0000000: begin
            case (slot_opcode[14:12])
              3'b000: begin v_illegal = 1'b0; v_fn = `UISA_FN_ADD;  end
              3'b001: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_SHIFT; v_fn = `UISA_FN_LSL; end
              3'b010: begin v_illegal = 1'b0; v_fn = `UISA_FN_SLT;  end
              3'b011: begin v_illegal = 1'b0; v_fn = `UISA_FN_SLTU; end
              3'b100: begin v_illegal = 1'b0; v_fn = `UISA_FN_XOR;  end
              3'b101: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_SHIFT; v_fn = `UISA_FN_LSR; end
              3'b110: begin v_illegal = 1'b0; v_fn = `UISA_FN_OR;   end
              3'b111: begin v_illegal = 1'b0; v_fn = `UISA_FN_AND;  end
            endcase
          end
          7'b0100000: begin
            case (slot_opcode[14:12])
              3'b000: begin v_illegal = 1'b0; v_fn = `UISA_FN_SUB;  end
              3'b010: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MIN; end
                else v_illegal = 1'b1;
              end
              3'b011: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MINU; end
                else v_illegal = 1'b1;
              end
              3'b101: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_SHIFT; v_fn = `UISA_FN_ASR; end
              default: v_illegal = 1'b1;
            endcase
          end
          7'b0110000: begin
            case (slot_opcode[14:12])
              3'b010: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MAX; end
                else v_illegal = 1'b1;
              end
              3'b011: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MAXU; end
                else v_illegal = 1'b1;
              end
              default: v_illegal = 1'b1;
            endcase
          end
          7'b0000001: begin
            case (slot_opcode[14:12])
              3'b000: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_MUL; v_fn = `UISA_FN_MUL;    end
              3'b001: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_MUL; v_fn = `UISA_FN_MULH;   end
              3'b010: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_MUL; v_fn = `UISA_FN_MULHSU; end
              3'b011: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_MUL; v_fn = `UISA_FN_MULHU;  end
              3'b100: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_DIV;    end
              3'b101: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_DIVU;   end
              3'b110: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_REM;    end
              3'b111: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_REMU;   end
            endcase
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0111011: begin // OP-32 (word)
        v_op_class = `UISA_OC_INT_ALU;
        v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
        v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
        v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
        v_d_vld    = (slot_opcode[11:7] != 5'd0);
        v_opsz     = `UISA_OS_B32;
        v_rmode    = `UISA_RM_W32;
        case (slot_opcode[31:25])
          7'b0000000: begin
            case (slot_opcode[14:12])
              3'b000: begin v_illegal = 1'b0; v_fn = `UISA_FN_ADD; end
              3'b001: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_SHIFT; v_fn = `UISA_FN_LSL; end
              3'b101: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_SHIFT; v_fn = `UISA_FN_LSR; end
              default: v_illegal = 1'b1;
            endcase
          end
          7'b0100000: begin
            case (slot_opcode[14:12])
              3'b000: begin v_illegal = 1'b0; v_fn = `UISA_FN_SUB;  end
              3'b010: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MIN; end
                else v_illegal = 1'b1;
              end
              3'b011: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MINU; end
                else v_illegal = 1'b1;
              end
              3'b101: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_SHIFT; v_fn = `UISA_FN_ASR; end
              default: v_illegal = 1'b1;
            endcase
          end
          7'b0110000: begin
            case (slot_opcode[14:12])
              3'b010: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MAX; end
                else v_illegal = 1'b1;
              end
              3'b011: begin
                if (slot_role == ROLE_AMO_ALU) begin v_illegal = 1'b0; v_fn = `UISA_FN_MAXU; end
                else v_illegal = 1'b1;
              end
              default: v_illegal = 1'b1;
            endcase
          end
          7'b0000001: begin
            case (slot_opcode[14:12])
              3'b000: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_MUL; v_fn = `UISA_FN_MUL;   end
              3'b100: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_DIV;   end
              3'b101: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_DIVU;  end
              3'b110: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_REM;   end
              3'b111: begin v_illegal = 1'b0; v_op_class = `UISA_OC_INT_DIV; v_fn = `UISA_FN_REMU;  end
              default: v_illegal = 1'b1;
            endcase
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0001111: begin // FENCE / FENCE.I
        case (slot_opcode[14:12])
          3'b000: begin // FENCE
            v_illegal = 1'b0;
            v_op_class = `UISA_OC_BARRIER;
            v_fn       = `UISA_FN_FENCE;
            v_imm      = {20'b0, slot_opcode[31:20]};
            v_immk     = `UISA_IK_INLINE;
            v_serb     = 1'b1;
            v_sera     = 1'b1;
          end
          3'b001: begin // FENCE.I
            v_illegal = 1'b0;
            v_op_class = `UISA_OC_BARRIER;
            v_fn       = `UISA_FN_FENCE_I;
            v_serb     = 1'b1;
            v_sera     = 1'b1;
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0001011: begin // T-Head custom-0 (cskyee gated)
        if (cp0_idu_cskyee) begin
          if (slot_opcode[14:12] == 3'b000) begin
            // cache / sync ops: require rd=0 and top bits == 0 (decd_sel[3])
            if ((slot_opcode[11:7] == 5'b0) && (slot_opcode[31:26] == 6'b000000)) begin
              casez ({slot_opcode[25], slot_opcode[24:20], slot_opcode[19:15]})
                11'b0_11000_00000,
                11'b0_11001_00000,
                11'b0_11010_00000,
                11'b0_11011_00000: begin
                  v_illegal  = 1'b0;
                  v_op_class = `UISA_OC_BARRIER;
                  v_fn       = `UISA_FN_DRAIN;
                  v_ext      = {5'b0, slot_opcode[25:15]};
                  v_attrs    = cache_attrs;
                  v_serb     = 1'b1;
                  v_sera     = 1'b1;
                end
                11'b0_00010_00000,
                11'b0_00001_00000,
                11'b0_00011_00000,
                11'b1_00010_?????,
                11'b1_00001_?????,
                11'b1_00011_?????,
                11'b1_00110_?????,
                11'b1_00101_?????,
                11'b1_00100_?????,
                11'b1_00111_?????,
                11'b1_01010_?????,
                11'b1_01001_?????,
                11'b1_01000_?????,
                11'b1_01011_?????,
                11'b0_10000_00000,
                11'b0_10001_00000,
                11'b1_10000_?????,
                11'b1_11000_?????,
                11'b0_10110_00000,
                11'b0_10101_00000,
                11'b0_10111_00000: begin
                  v_illegal  = 1'b0;
                  v_op_class = `UISA_OC_BARRIER;
                  v_fn       = `UISA_FN_CACHEOP;
                  v_ext      = {5'b0, slot_opcode[25:15]};
                  v_attrs    = cache_attrs;
                  v_s0_cls   = `UISA_RC_INT;
                  v_s0_idx   = {1'b0, slot_opcode[19:15]};
                  v_s0_vld   = slot_opcode[25];
                  v_serb     = 1'b1;
                  v_sera     = 1'b1;
                end
                default: v_illegal = 1'b1;
              endcase
            end
          end else if (slot_opcode[14:12] == 3'b010) begin // ext
            v_illegal  = 1'b0;
            v_op_class = `UISA_OC_BITFIELD;
            v_fn       = `UISA_FN_EXT;
            v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
            v_d_vld    = (slot_opcode[11:7] != 5'd0);
            v_rmode    = `UISA_RM_SEXT;
            v_imm      = {20'b0, ext_offset, slot_opcode[25:20]};
            v_immk     = `UISA_IK_INLINE;
          end else if (slot_opcode[14:12] == 3'b011) begin // extu
            v_illegal  = 1'b0;
            v_op_class = `UISA_OC_BITFIELD;
            v_fn       = `UISA_FN_EXTU;
            v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
            v_d_vld    = (slot_opcode[11:7] != 5'd0);
            v_rmode    = `UISA_RM_ZEXT;
            v_imm      = {20'b0, ext_offset, slot_opcode[25:20]};
            v_immk     = `UISA_IK_INLINE;
          end else if (slot_opcode[14:12] == 3'b100) begin // indexed loads
            if ((idx_top5 == 5'b00000) || (idx_top5 == 5'b00100) ||
                (idx_top5 == 5'b01000) || (idx_top5 == 5'b01100) ||
                (idx_top5 == 5'b10000) || (idx_top5 == 5'b10100) ||
                (idx_top5 == 5'b11000) || (idx_top5 == 5'b00010) ||
                (idx_top5 == 5'b00110) || (idx_top5 == 5'b01010) ||
                (idx_top5 == 5'b01110) || (idx_top5 == 5'b10010) ||
                (idx_top5 == 5'b10110) || (idx_top5 == 5'b11010)) begin
              v_illegal  = 1'b0;
              v_op_class = `UISA_OC_LOAD;
              v_fn       = `UISA_FN_LD;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
              v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
              v_d_vld    = (slot_opcode[11:7] != 5'd0);
              v_ext      = {14'b0, slot_opcode[26:25]}; // shift exp ext_func[1:0]
              v_imm      = 32'd0; // P2CX: imm[11:0] = final decoder offset
              v_immk     = `UISA_IK_INLINE;
              v_attrs    = `UISA_ATTR_INDEXED |
                           (slot_opcode[28] ? `UISA_ATTR_OFF_ZEXT : 12'd0);
              if (idx_byte) begin
                v_opsz = `UISA_OS_B8;  v_rmode = idx_uns ? `UISA_RM_ZEXT : `UISA_RM_SEXT;
              end else if (idx_half) begin
                v_opsz = `UISA_OS_B16; v_rmode = idx_uns ? `UISA_RM_ZEXT : `UISA_RM_SEXT;
              end else if (idx_word) begin
                v_opsz = `UISA_OS_B32; v_rmode = idx_uns ? `UISA_RM_ZEXT : `UISA_RM_SEXT;
              end else begin
                v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
              end
            end
          end else if (slot_opcode[14:12] == 3'b101) begin // indexed stores
            // valid top5: even values 0x00..0x0E (sel5[4]=0, sel5[0]=0)
            if ((slot_opcode[31] == 1'b0) && (slot_opcode[27] == 1'b0)) begin
              v_illegal  = 1'b0;
              v_op_class = `UISA_OC_STORE_ADDR;
              v_fn       = `UISA_FN_ST;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
              v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
              v_ext      = {14'b0, slot_opcode[26:25]}; // shift exp ext_func[1:0]
              v_imm      = 32'd0; // P2CX: imm[11:0] = final decoder offset
              v_immk     = `UISA_IK_INLINE;
              v_attrs    = `UISA_ATTR_INDEXED |
                           (slot_opcode[28] ? `UISA_ATTR_OFF_ZEXT : 12'd0);
              if (idx_byte)      v_opsz = `UISA_OS_B8;
              else if (idx_half) v_opsz = `UISA_OS_B16;
              else if (idx_word) v_opsz = `UISA_OS_B32;
              else               v_opsz = `UISA_OS_B64;
            end
          end else if (slot_opcode[14:12] == 3'b110) begin // FP indexed loads
            if ((slot_opcode[31] == 1'b0) && (slot_opcode[30] == 1'b1) &&
                (slot_opcode[27] == 1'b0) && (cp0_idu_fs != 2'b00)) begin
              v_illegal  = 1'b0;
              v_op_class = `UISA_OC_LOAD;
              v_fn       = `UISA_FN_LD_FP;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
              v_ext      = {14'b0, slot_opcode[26:25]};
              v_imm      = 32'd0;
              v_immk     = `UISA_IK_INLINE;
              v_attrs    = `UISA_ATTR_INDEXED |
                           (slot_opcode[28] ? `UISA_ATTR_OFF_ZEXT : 12'd0);
              if (slot_opcode[29]) begin // flrd/flurd
                v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
              end else begin // flrw/flurw: legacy sign_extend=1 quirk
                v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_SEXT;
              end
            end
          end else if (slot_opcode[14:12] == 3'b111) begin // FP indexed stores
            if ((slot_opcode[31] == 1'b0) && (slot_opcode[30] == 1'b1) &&
                (slot_opcode[27] == 1'b0) && (cp0_idu_fs != 2'b00)) begin
              v_illegal  = 1'b0;
              v_op_class = `UISA_OC_STORE_ADDR;
              v_fn       = `UISA_FN_ST_FP;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
              v_ext      = {14'b0, slot_opcode[26:25]};
              v_imm      = 32'd0;
              v_immk     = `UISA_IK_INLINE;
              v_attrs    = `UISA_ATTR_INDEXED |
                           (slot_opcode[28] ? `UISA_ATTR_OFF_ZEXT : 12'd0);
              if (slot_opcode[29]) v_opsz = `UISA_OS_B64;
              else                 v_opsz = `UISA_OS_B32;
            end
          end else if (slot_opcode[14:12] == 3'b001) begin // ALU / MISC / MUL custom
            casez ({slot_opcode[31:25], slot_opcode[14:12]})
              10'b00000??001: begin // addsl
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_ALU;
                v_fn       = `UISA_FN_ADDSL;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_imm      = {30'b0, slot_opcode[26:25]};
                v_immk     = `UISA_IK_INLINE;
              end
              10'b000100?001: begin // srri
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_SHIFT;
                v_fn       = `UISA_FN_ROTR;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_imm      = {26'b0, slot_opcode[25:20]};
                v_immk     = `UISA_IK_INLINE;
              end
              10'b0001010001: begin // srriw (ID table: bit25 must be 0)
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_SHIFT;
                v_fn       = `UISA_FN_ROTR;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_opsz     = `UISA_OS_B32;
                v_rmode    = `UISA_RM_W32;
                v_imm      = {27'b0, slot_opcode[24:20]};
                v_immk     = `UISA_IK_INLINE;
              end
              10'b1000000001: begin // tstnbz
                if (slot_opcode[24:20] == 5'b0) begin
                  v_illegal = 1'b0;
                  v_op_class = `UISA_OC_INT_ALU;
                  v_fn       = `UISA_FN_TSTNBZ;
                  v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                  v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                  v_d_vld    = (slot_opcode[11:7] != 5'd0);
                end
              end
              10'b1000001001: begin // rev
                if (slot_opcode[24:20] == 5'b0) begin
                  v_illegal = 1'b0;
                  v_op_class = `UISA_OC_INT_ALU;
                  v_fn       = `UISA_FN_REV;
                  v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                  v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                  v_d_vld    = (slot_opcode[11:7] != 5'd0);
                end
              end
              10'b1000010001: begin // ff0
                if (slot_opcode[24:20] == 5'b0) begin
                  v_illegal = 1'b0;
                  v_op_class = `UISA_OC_INT_ALU;
                  v_fn       = `UISA_FN_FF0;
                  v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                  v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                  v_d_vld    = (slot_opcode[11:7] != 5'd0);
                end
              end
              10'b1000011001: begin // ff1
                if (slot_opcode[24:20] == 5'b0) begin
                  v_illegal = 1'b0;
                  v_op_class = `UISA_OC_INT_ALU;
                  v_fn       = `UISA_FN_FF1;
                  v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                  v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                  v_d_vld    = (slot_opcode[11:7] != 5'd0);
                end
              end
              10'b100010?001: begin // tst (imm6 bit index in op[25:20])
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_ALU;
                v_fn       = `UISA_FN_TST;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_imm      = {26'b0, slot_opcode[25:20]};
                v_immk     = `UISA_IK_INLINE;
                v_rmode    = `UISA_RM_ZEXT;
              end
              10'b1001000001: begin // revw
                if (slot_opcode[24:20] == 5'b0) begin
                  v_illegal = 1'b0;
                  v_op_class = `UISA_OC_INT_ALU;
                  v_fn       = `UISA_FN_REV;
                  v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                  v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                  v_d_vld    = (slot_opcode[11:7] != 5'd0);
                  v_opsz     = `UISA_OS_B32;
                  v_rmode    = `UISA_RM_W32;
                end
              end
              10'b0100000001: begin // mveqz
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_ALU;
                v_fn       = `UISA_FN_MVEQZ;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
              end
              10'b0100001001: begin // mvnez
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_ALU;
                v_fn       = `UISA_FN_MVNEZ;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
              end
              10'b0010000001: begin // mula
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_MUL;
                v_fn       = `UISA_FN_MUL;
                v_ext      = 16'd1;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
              end
              10'b0010001001: begin // muls
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_MUL;
                v_fn       = `UISA_FN_MUL;
                v_ext      = 16'd2;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
              end
              10'b0010010001: begin // mulaw
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_MUL;
                v_fn       = `UISA_FN_MULW;
                v_ext      = 16'd3;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_opsz     = `UISA_OS_B32;
                v_rmode    = `UISA_RM_W32;
              end
              10'b0010011001: begin // mulsw
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_MUL;
                v_fn       = `UISA_FN_MULW;
                v_ext      = 16'd4;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_opsz     = `UISA_OS_B32;
                v_rmode    = `UISA_RM_W32;
              end
              10'b0010100001: begin // mulah
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_MUL;
                v_fn       = `UISA_FN_MULW;
                v_ext      = 16'd5;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_opsz     = `UISA_OS_B32;
                v_rmode    = `UISA_RM_W32;
              end
              10'b0010101001: begin // mulsh
                v_illegal = 1'b0;
                v_op_class = `UISA_OC_INT_MUL;
                v_fn       = `UISA_FN_MULW;
                v_ext      = 16'd6;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[11:7]};  v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                v_opsz     = `UISA_OS_B32;
                v_rmode    = `UISA_RM_W32;
              end
              default: v_illegal = 1'b1;
            endcase
          end
        end
      end
      7'b0101111: begin // AMO / LR / SC
        if (((slot_opcode[14:12] == 3'b010) || (slot_opcode[14:12] == 3'b011)) &&
            ((slot_opcode[31:27] == 5'b00010) || (slot_opcode[31:27] == 5'b00011) ||
             amo_is_amo)) begin
          if ((slot_opcode[31:27] == 5'b00010) && (slot_opcode[24:20] != 5'b0)) begin
            v_illegal = 1'b1; // LR requires rs2 == 0 (decd_i_illegal)
          end else if ((slot_role == ROLE_AMO_LR) || (slot_role == ROLE_AMO_SC) ||
                       (slot_role == ROLE_AMO_LOAD) || (slot_role == ROLE_AMO_STORE)) begin
            // split-role piece representation (adjudication §C)
            if ((slot_role == ROLE_AMO_LR) && (slot_opcode[31:27] != 5'b00010)) begin
              v_illegal = 1'b1;
            end else if ((slot_role == ROLE_AMO_SC) && (slot_opcode[31:27] != 5'b00011)) begin
              v_illegal = 1'b1;
            end else if (((slot_role == ROLE_AMO_LOAD) || (slot_role == ROLE_AMO_STORE)) &&
                         !amo_is_amo) begin
              v_illegal = 1'b1;
            end else begin
              v_illegal = 1'b0;
              v_attrs   = amo_attrs;
              if (slot_opcode[31:27] == 5'b00010) begin // LR piece
                v_op_class = `UISA_OC_LOAD;
                v_fn       = `UISA_FN_LD_EXCL;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                if (slot_opcode[14:12] == 3'b010) begin
                  v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_SEXT;
                end else begin
                  v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
                end
              end else if (slot_opcode[31:27] == 5'b00011) begin // SC piece
                v_op_class = `UISA_OC_STORE_ADDR;
                v_fn       = `UISA_FN_ST_EXCL;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[24:20]}; v_s2_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                if (slot_opcode[14:12] == 3'b010) begin
                  v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_NONE;
                end else begin
                  v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
                end
              end else if (slot_role == ROLE_AMO_LOAD) begin // AMO load half
                v_op_class = `UISA_OC_LOAD;
                v_fn       = `UISA_FN_LD_AMO;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
                v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
                v_d_vld    = (slot_opcode[11:7] != 5'd0);
                if (slot_opcode[14:12] == 3'b010) begin
                  v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_SEXT;
                end else begin
                  v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
                end
              end else begin // ROLE_AMO_STORE (store data in src2 per B9)
                v_op_class = `UISA_OC_STORE_ADDR;
                v_fn       = `UISA_FN_ST_AMO;
                v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
                v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[24:20]}; v_s2_vld = 1'b1;
                if (slot_opcode[14:12] == 3'b010) v_opsz = `UISA_OS_B32;
                else                              v_opsz = `UISA_OS_B64;
              end
            end
          end else begin
            // raw stream representation (adjudication B9/B14)
            if (slot_opcode[31:27] == 5'b00010) begin // raw LR
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_LOAD;
              v_fn       = `UISA_FN_LD_EXCL;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
              v_d_vld    = (slot_opcode[11:7] != 5'd0);
              v_attrs    = amo_attrs;
              if (slot_opcode[14:12] == 3'b010) begin
                v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_SEXT;
              end else begin
                v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
              end
            end else if (slot_opcode[31:27] == 5'b00011) begin // raw SC
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_STORE_ADDR;
              v_fn       = `UISA_FN_ST_EXCL;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_s2_cls   = `UISA_RC_INT; v_s2_idx = {1'b0, slot_opcode[24:20]}; v_s2_vld = 1'b1;
              v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
              v_d_vld    = (slot_opcode[11:7] != 5'd0);
              v_attrs    = amo_attrs;
              if (slot_opcode[14:12] == 3'b010) begin
                v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_NONE;
              end else begin
                v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
              end
            end else begin // raw AMO -> ATOMIC
              v_illegal  = 1'b0;
              v_op_class = `UISA_OC_ATOMIC;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
              v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
              v_d_vld    = (slot_opcode[11:7] != 5'd0);
              v_attrs    = amo_attrs;
              case (amo_f5)
                5'b00000: v_fn = `UISA_FN_ADD;
                5'b00001: v_fn = `UISA_FN_SWAP;
                5'b00100: v_fn = `UISA_FN_XOR;
                5'b01000: v_fn = `UISA_FN_OR;
                5'b01100: v_fn = `UISA_FN_AND;
                5'b10000: v_fn = `UISA_FN_MIN;
                5'b10100: v_fn = `UISA_FN_MAX;
                5'b11000: v_fn = `UISA_FN_MINU;
                5'b11100: v_fn = `UISA_FN_MAXU;
                default:  v_fn = `UISA_FN_ADD;
              endcase
              if (slot_opcode[14:12] == 3'b010) begin
                v_opsz = `UISA_OS_B32; v_rmode = `UISA_RM_SEXT;
              end else begin
                v_opsz = `UISA_OS_B64; v_rmode = `UISA_RM_NONE;
              end
            end
          end
        end
      end
      7'b0000111: begin // LOAD-FP / vector load
        case (slot_opcode[14:12])
          3'b001, 3'b010, 3'b011: begin
            if (cp0_idu_fs != 2'b00) begin
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_LOAD;
              v_fn       = `UISA_FN_LD_FP;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_imm      = imm_i32;
              v_immk     = `UISA_IK_INLINE;
              v_rmode    = `UISA_RM_NONE;
              if (slot_opcode[14:12] == 3'b001)      v_opsz = `UISA_OS_B16;
              else if (slot_opcode[14:12] == 3'b010) v_opsz = `UISA_OS_B32;
              else                                   v_opsz = `UISA_OS_B64;
            end
          end
          3'b000, 3'b101, 3'b110, 3'b111: begin
            if (cp0_idu_vill == 1'b0) begin
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_VECTOR;
              v_fn       = 8'd0;
              v_ext      = 16'd0;
              v_attrs    = 12'h080;
            end
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b0100111: begin // STORE-FP / vector store
        case (slot_opcode[14:12])
          3'b001, 3'b010, 3'b011: begin
            if (cp0_idu_fs != 2'b00) begin
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_STORE_ADDR;
              v_fn       = `UISA_FN_ST_FP;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_imm      = imm_s32;
              v_immk     = `UISA_IK_INLINE;
              v_rmode    = `UISA_RM_NONE;
              if (slot_opcode[14:12] == 3'b001)      v_opsz = `UISA_OS_B16;
              else if (slot_opcode[14:12] == 3'b010) v_opsz = `UISA_OS_B32;
              else                                   v_opsz = `UISA_OS_B64;
            end
          end
          3'b000, 3'b101, 3'b110, 3'b111: begin
            if (cp0_idu_vill == 1'b0) begin
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_VECTOR;
              v_fn       = 8'd0;
              v_ext      = 16'd0;
              v_attrs    = 12'h080;
            end
          end
          default: v_illegal = 1'b1;
        endcase
      end
      7'b1110011: begin // SYSTEM
        case (slot_opcode[14:12])
          3'b000: begin
            if (slot_opcode == 32'h00000073) begin // ECALL
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_SYSTEM;
              v_fn       = `UISA_FN_ECALL;
              v_cf       = `UISA_CF_TRAP;
              v_exc      = `UISA_XC_ECALL;
              v_excv     = 1'b1;
              v_serb     = 1'b1;
              v_sera     = 1'b1;
            end else if (slot_opcode == 32'h00100073) begin // EBREAK
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_SYSTEM;
              v_fn       = `UISA_FN_EBREAK;
              v_cf       = `UISA_CF_TRAP;
              v_exc      = `UISA_XC_EBREAK;
              v_excv     = 1'b1;
              v_serb     = 1'b1;
              v_sera     = 1'b1;
            end else if (slot_opcode == 32'h10200073) begin // SRET
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_SYSTEM;
              v_fn       = `UISA_FN_SRET;
              v_cf       = `UISA_CF_ERET;
              v_priv     = 1'b1;
              v_serb     = 1'b1;
              v_sera     = 1'b1;
            end else if (slot_opcode == 32'h10500073) begin // WFI
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_SYSTEM;
              v_fn       = `UISA_FN_WFI;
              v_priv     = 1'b1;
              v_serb     = 1'b1;
              v_sera     = 1'b1;
            end else if (slot_opcode == 32'h30200073) begin // MRET
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_SYSTEM;
              v_fn       = `UISA_FN_MRET;
              v_cf       = `UISA_CF_ERET;
              v_priv     = 1'b1;
              v_serb     = 1'b1;
              v_sera     = 1'b1;
            end else if ((slot_opcode[31:25] == 7'b0001001) &&
                         (slot_opcode[11:7] == 5'b0)) begin // SFENCE.VMA
              v_illegal = 1'b0;
              v_op_class = `UISA_OC_BARRIER;
              v_fn       = `UISA_FN_SFENCE;
              v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
              v_s1_cls   = `UISA_RC_INT; v_s1_idx = {1'b0, slot_opcode[24:20]}; v_s1_vld = 1'b1;
              v_ext      = {14'b0,
                            ((slot_opcode[19:15] == 5'b0) &&
                             (slot_opcode[24:20] == 5'b0)) ? 2'b00 :
                            (slot_opcode[19:15] == 5'b0)  ? 2'b01 :
                            (slot_opcode[24:20] == 5'b0)  ? 2'b10 : 2'b11};
              v_priv     = 1'b1;
              v_serb     = 1'b1;
              v_sera     = 1'b1;
            end
          end
          3'b001, 3'b010, 3'b011: begin // CSR register variants
            v_illegal = 1'b0;
            v_op_class = `UISA_OC_SYSTEM;
            case (slot_opcode[14:12])
              3'b001: v_fn = `UISA_FN_CSR_RW;
              3'b010: v_fn = `UISA_FN_CSR_RS;
              3'b011: v_fn = `UISA_FN_CSR_RC;
              default: v_fn = `UISA_FN_CSR_RW;
            endcase
            v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b1;
            v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
            v_d_vld    = (slot_opcode[11:7] != 5'd0);
            v_imm      = {20'b0, slot_opcode[31:20]};
            v_immk     = `UISA_IK_INLINE;
            v_priv     = 1'b1;
            v_serb     = 1'b1;
            v_sera     = 1'b1;
          end
          3'b101, 3'b110, 3'b111: begin // CSR immediate variants
            v_illegal = 1'b0;
            v_op_class = `UISA_OC_SYSTEM;
            case (slot_opcode[14:12])
              3'b101: v_fn = `UISA_FN_CSR_RW;
              3'b110: v_fn = `UISA_FN_CSR_RS;
              3'b111: v_fn = `UISA_FN_CSR_RC;
              default: v_fn = `UISA_FN_CSR_RW;
            endcase
            v_d_cls    = `UISA_RC_INT; v_d_idx  = {1'b0, slot_opcode[11:7]};
            v_d_vld    = (slot_opcode[11:7] != 5'd0);
            v_s0_cls   = `UISA_RC_INT; v_s0_idx = {1'b0, slot_opcode[19:15]}; v_s0_vld = 1'b0;
            v_imm      = {15'b0, slot_opcode[19:15], slot_opcode[31:20]};
            v_immk     = `UISA_IK_INLINE;
            v_attrs    = 12'h200; // CSR_IMM (attributes[9])
            v_priv     = 1'b1;
            v_serb     = 1'b1;
            v_sera     = 1'b1;
          end
          default: v_illegal = 1'b1; // funct3 = 100 reserved
        endcase
      end
      7'b1010111: begin // OP-V (vector)
        if ((cp0_idu_vill == 1'b0) || is_vec_cfg) begin
          v_illegal = 1'b0;
          v_op_class = `UISA_OC_VECTOR;
          v_ext      = 16'd0;
          v_attrs    = 12'h080;
          if (vec_cfg_vsetvli)       v_fn = `UISA_FN_VSETVLI;
          else if (vec_cfg_vsetivli) v_fn = `UISA_FN_VSETIVLI;
          else if (vec_cfg_vsetvl)   v_fn = `UISA_FN_VSETVL;
          else if ((slot_opcode[14:12] == 3'b100) &&
                   (slot_opcode[31:25] == 7'b0101111))
            v_fn = `UISA_FN_VMV_V_X;
          else if ((slot_opcode[14:12] == 3'b110) &&
                   (slot_opcode[31:25] == 7'b0011011))
            v_fn = `UISA_FN_VMV_S_X;
          else
            v_fn = 8'd0;
        end
      end
      default: begin
        v_illegal = 1'b1;
      end
    endcase
  end

  // zero-value default for meaningless operand_size (adjudication 2026-12-29):
  // BARRIER / VECTOR-unsupported / SYSTEM non-CSR carry no data-operand
  // width; CSR forms and branches keep machine width B64.  Canonical extension:
  // ALL live scalar-FP rows carry their FP format operand_size (B16/B32/B64),
  // so FP is no longer forced to the B8 zero default (Pass 2d §2.1).
  if ((v_op_class == `UISA_OC_BARRIER) ||
      (v_op_class == `UISA_OC_VECTOR) ||
      ((v_op_class == `UISA_OC_SYSTEM) &&
       (v_fn != `UISA_FN_CSR_RW) && (v_fn != `UISA_FN_CSR_RS) &&
       (v_fn != `UISA_FN_CSR_RC))) begin
    v_opsz = `UISA_OS_B8;
  end

  // final illegal override: deterministic all-zero except class/fn/exception
  if (v_illegal) begin
    v_op_class = `UISA_OC_ILLEGAL;
    v_fn       = `UISA_FN_ILLEGAL_OP;
    v_ext      = 16'd0;
    v_s0_cls = `UISA_RC_INT; v_s0_idx = 6'd0; v_s0_vld = 1'b0;
    v_s1_cls = `UISA_RC_INT; v_s1_idx = 6'd0; v_s1_vld = 1'b0;
    v_s2_cls = `UISA_RC_INT; v_s2_idx = 6'd0; v_s2_vld = 1'b0;
    v_d_cls  = `UISA_RC_INT; v_d_idx  = 6'd0; v_d_vld  = 1'b0;
    v_opsz   = 4'd0;
    v_rmode  = `UISA_RM_NONE;
    v_imm    = 32'd0;
    v_immk   = `UISA_IK_NONE;
    v_pcsrc  = 1'b0;
    v_attrs  = 12'd0;
    v_cf     = `UISA_CF_SEQ;
    v_exc    = `UISA_XC_ILLEGAL;
    v_excv   = 1'b1;
    v_priv   = 1'b0;
    v_serb   = 1'b0;
    v_sera   = 1'b0;
  end
end

// -----------------------------------------------------------------------------
// Output packing (uisa_defs.v bitfield macros)
// -----------------------------------------------------------------------------
always @* begin
  luop = 162'b0;
  norm_cls = 4'd0;
  norm_idx = 6'd0;
  luop[`UISA_LUOP_OP_CLASS]    = v_op_class;
  luop[`UISA_LUOP_FUNCTION_ID] = v_fn;
  luop[`UISA_LUOP_EXT_FUNC]    = v_ext;
  luop[`UISA_LUOP_SRC0_CLASS]  = v_s0_cls;
  luop[`UISA_LUOP_SRC0_IDX]    = v_s0_idx;
  luop[`UISA_LUOP_SRC0_VLD]    = v_s0_vld;
  luop[`UISA_LUOP_SRC1_CLASS]  = v_s1_cls;
  luop[`UISA_LUOP_SRC1_IDX]    = v_s1_idx;
  luop[`UISA_LUOP_SRC1_VLD]    = v_s1_vld;
  luop[`UISA_LUOP_SRC2_CLASS]  = v_s2_cls;
  luop[`UISA_LUOP_SRC2_IDX]    = v_s2_idx;
  luop[`UISA_LUOP_SRC2_VLD]    = v_s2_vld;
  luop[`UISA_LUOP_DST_CLASS]   = v_d_cls;
  luop[`UISA_LUOP_DST_IDX]     = v_d_idx;
  luop[`UISA_LUOP_DST_VLD]     = v_d_vld;
  luop[`UISA_LUOP_OPERAND_SIZE]= v_opsz;
  luop[`UISA_LUOP_RESULT_MODE] = v_rmode;
  luop[`UISA_LUOP_IMM]         = v_imm;
  luop[`UISA_LUOP_IMM_KIND]    = v_immk;
  luop[`UISA_LUOP_PC_SRC]      = v_pcsrc;
  luop[`UISA_LUOP_FIRST]       = 1'b1;
  luop[`UISA_LUOP_LAST]        = ~slot_split;
  luop[`UISA_LUOP_ATTRIBUTES]  = v_attrs;

  // Adjudication G.2: apply TEMP_INT normalization uniformly to every
  // operand class/index pair (src0/src1/src2/dst/pred_src/pred_dst).
  {norm_cls, norm_idx} = regnorm(luop[`UISA_LUOP_SRC0_CLASS], luop[`UISA_LUOP_SRC0_IDX]);
  luop[`UISA_LUOP_SRC0_CLASS] = norm_cls;
  luop[`UISA_LUOP_SRC0_IDX]   = norm_idx;
  {norm_cls, norm_idx} = regnorm(luop[`UISA_LUOP_SRC1_CLASS], luop[`UISA_LUOP_SRC1_IDX]);
  luop[`UISA_LUOP_SRC1_CLASS] = norm_cls;
  luop[`UISA_LUOP_SRC1_IDX]   = norm_idx;
  {norm_cls, norm_idx} = regnorm(luop[`UISA_LUOP_SRC2_CLASS], luop[`UISA_LUOP_SRC2_IDX]);
  luop[`UISA_LUOP_SRC2_CLASS] = norm_cls;
  luop[`UISA_LUOP_SRC2_IDX]   = norm_idx;
  {norm_cls, norm_idx} = regnorm(luop[`UISA_LUOP_DST_CLASS], luop[`UISA_LUOP_DST_IDX]);
  luop[`UISA_LUOP_DST_CLASS]  = norm_cls;
  luop[`UISA_LUOP_DST_IDX]    = norm_idx;
  {norm_cls, norm_idx} = regnorm(luop[`UISA_LUOP_PRED_SRC_CLASS], luop[`UISA_LUOP_PRED_SRC_IDX]);
  luop[`UISA_LUOP_PRED_SRC_CLASS] = norm_cls;
  luop[`UISA_LUOP_PRED_SRC_IDX]   = norm_idx;
  {norm_cls, norm_idx} = regnorm(luop[`UISA_LUOP_PRED_DST_CLASS], luop[`UISA_LUOP_PRED_DST_IDX]);
  luop[`UISA_LUOP_PRED_DST_CLASS] = norm_cls;
  luop[`UISA_LUOP_PRED_DST_IDX]   = norm_idx;
end

assign cf_kind       = v_cf;
assign exc_class     = v_exc;
assign exc_vld       = v_excv;
assign privileged    = v_priv;
assign serial_before = v_serb;
assign serial_after  = v_sera;
assign inst_len      = slot_length ? 5'd4 : 5'd2;

// consume otherwise-unused signal bits to keep lint clean
wire _unused_ok = &{1'b0, slot_opcode, slot_inst_type, slot_role, slot_split, slot_length,
                    cp0_idu_fs, cp0_idu_frm, cp0_idu_vill, cp0_idu_cskyee};

endmodule
