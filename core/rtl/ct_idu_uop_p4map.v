// ct_idu_uop_p4map.v -- P2CX canonical payload -> legacy pipe4 decode view.
// Ports frozen in core/rtl/INTEGRATION4-CONTRACT.md §5.
// Pure combinational Verilog-2001, no latches, all outputs known 0/1 for
// known inputs. Canonical encoding rules: core/rtl/P2CX-ENCODING.md §2.2/§2.3.
// Legacy reference: C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe4_decd.v.
// SC imode/icc/fence_mode are deterministic zero (legacy dst_preg side-channel
// replaced by detector mask + switch guard, contract §8/§8b).
// Cross-pipe / malformed payloads assert type_viol and drive safe all-zero.
`include "uisa_defs.v"

module ct_idu_uop_p4map(
  input  [83:0] p2cx,
  input         cp0_lsu_fencerw_broad_dis,
  input         cp0_lsu_fencei_broad_dis,
  input         cp0_lsu_tlb_broad_dis,
  output        atomic,
  output        st,
  output [1:0]  inst_type,
  output [1:0]  inst_size,
  output [3:0]  fence_mode,
  output        icc,
  output        inst_flush,
  output [1:0]  inst_mode,
  output        inst_share,
  output        mmu_req,
  output        inst_fls,
  output        inst_str,
  output        lsfifo,
  output        off_0_extend,
  output [11:0] offset,
  output [12:0] offset_plus,
  output [3:0]  shift,
  output        sync_fence,
  output        type_viol
);

wire [4:0]  oc    = p2cx[`UISA_P2B_OP_CLASS];
wire [7:0]  fn    = p2cx[`UISA_P2B_FUNCTION_ID];
wire [15:0] extf  = p2cx[`UISA_P2B_EXT_FUNC];
wire [3:0]  opsz  = p2cx[`UISA_P2B_OPERAND_SIZE];
wire [31:0] immf  = p2cx[`UISA_P2B_IMM];
wire [11:0] attrs = p2cx[`UISA_P2B_ATTRIBUTES];
wire [5:0]  subop = extf[10:5];

reg        atomic_r;
reg        st_r;
reg [1:0]  inst_type_r;
reg [1:0]  inst_size_r;
reg [3:0]  fence_mode_r;
reg        icc_r;
reg        inst_flush_r;
reg [1:0]  inst_mode_r;
reg        inst_share_r;
reg        mmu_req_r;
reg        inst_fls_r;
reg        inst_str_r;
reg        lsfifo_r;
reg        off_0_extend_r;
reg [11:0] offset_r;
reg [3:0]  shift_r;
reg        sync_fence_r;
reg        tviol_r;

always @* begin
  atomic_r      = 1'b0;
  st_r          = 1'b0;
  inst_type_r   = 2'b00;
  inst_size_r   = 2'b00;
  fence_mode_r  = 4'b0000;
  icc_r         = 1'b0;
  inst_flush_r  = 1'b0;
  inst_mode_r   = 2'b00;
  inst_share_r  = 1'b0;
  mmu_req_r     = 1'b0;
  inst_fls_r    = 1'b0;
  inst_str_r    = 1'b0;
  lsfifo_r      = 1'b0;
  off_0_extend_r= 1'b0;
  offset_r      = 12'd0;
  shift_r       = 4'b0000;
  sync_fence_r  = 1'b0;
  tviol_r       = 1'b1;

  if (oc == `UISA_OC_STORE_ADDR) begin
    if (fn == `UISA_FN_ST) begin
      tviol_r        = 1'b0;
      st_r           = 1'b1;
      inst_type_r    = 2'b00;
      inst_size_r    = opsz[1:0];
      mmu_req_r      = 1'b1;
      inst_fls_r     = 1'b0;
      inst_str_r     = attrs[`UISA_ATTR_BIT_INDEXED];
      lsfifo_r       = ~attrs[`UISA_ATTR_BIT_COMP_SP];
      off_0_extend_r = attrs[`UISA_ATTR_BIT_OFF_ZEXT];
      offset_r       = immf[11:0];
      shift_r        = 4'b0001 << extf[1:0];
    end
    else if (fn == `UISA_FN_ST_FP) begin
      tviol_r        = 1'b0;
      st_r           = 1'b1;
      inst_type_r    = 2'b00;
      inst_size_r    = opsz[1:0];
      mmu_req_r      = 1'b1;
      inst_fls_r     = 1'b1;
      inst_str_r     = attrs[`UISA_ATTR_BIT_INDEXED];
      lsfifo_r       = ~attrs[`UISA_ATTR_BIT_COMP_SP];
      off_0_extend_r = attrs[`UISA_ATTR_BIT_OFF_ZEXT];
      offset_r       = immf[11:0];
      shift_r        = 4'b0001 << extf[1:0];
    end
    else if (fn == `UISA_FN_ST_EXCL) begin
      tviol_r        = 1'b0;
      atomic_r       = 1'b1;
      st_r           = 1'b1;
      inst_type_r    = 2'b01;
      inst_size_r    = opsz[1:0];
      mmu_req_r      = 1'b1;
      inst_str_r     = 1'b0;
      lsfifo_r       = 1'b0;
      off_0_extend_r = 1'b0;
      offset_r       = 12'd0;
      shift_r        = 4'b0001;
      // fence_mode/icc/inst_mode stay deterministic zero (SC mask, §8)
    end
    else if (fn == `UISA_FN_ST_AMO) begin
      tviol_r        = 1'b0;
      atomic_r       = 1'b1;
      st_r           = 1'b1;
      inst_type_r    = 2'b00;
      inst_size_r    = opsz[1:0];
      mmu_req_r      = 1'b0;
      inst_str_r     = 1'b0;
      lsfifo_r       = 1'b0;
      off_0_extend_r = 1'b0;
      offset_r       = 12'd0;
      shift_r        = 4'b0001;
    end
  end
  else if (oc == `UISA_OC_BARRIER) begin
    if (fn == `UISA_FN_FENCE) begin
      tviol_r       = 1'b0;
      inst_type_r   = 2'b01;
      fence_mode_r  = (immf[7] || immf[5] || immf[3] || immf[1])
                      ? 4'b1111 : 4'b1100;
      inst_share_r  = ~cp0_lsu_fencerw_broad_dis;
      sync_fence_r  = 1'b1;
      offset_r      = 12'd0;
      shift_r       = 4'b0001;
    end
    else if (fn == `UISA_FN_FENCE_I) begin
      tviol_r       = 1'b0;
      inst_type_r   = 2'b01;
      icc_r         = 1'b1;
      inst_share_r  = ~cp0_lsu_fencei_broad_dis;
      offset_r      = 12'd0;
      shift_r       = 4'b0001;
    end
    else if (fn == `UISA_FN_SFENCE) begin
      tviol_r       = 1'b0;
      inst_type_r   = 2'b00;
      icc_r         = 1'b1;
      inst_mode_r   = extf[1:0];
      inst_share_r  = ~cp0_lsu_tlb_broad_dis;
      offset_r      = 12'd0;
      shift_r       = 4'b0001;
    end
    else if ((fn == `UISA_FN_CACHEOP) || (fn == `UISA_FN_DRAIN)) begin
      // Cache/sync sub-op table: ext_func[10:5] == opcode[25:20].
      case (subop)
        6'h02: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b10; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h01: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b01; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h03: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b11; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h22: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b10; inst_mode_r=2'b10; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h21: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b01; inst_mode_r=2'b10; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h23: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b11; inst_mode_r=2'b10; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h26: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b10; inst_mode_r=2'b01; inst_share_r=0; inst_flush_r=0; mmu_req_r=1; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h25: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b01; inst_mode_r=2'b01; inst_share_r=0; inst_flush_r=0; mmu_req_r=1; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h27: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b11; inst_mode_r=2'b01; inst_share_r=0; inst_flush_r=0; mmu_req_r=1; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h24: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b00; inst_mode_r=2'b01; inst_share_r=0; inst_flush_r=0; mmu_req_r=1; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h2A: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b10; inst_mode_r=2'b11; inst_share_r=1; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h29: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b01; inst_mode_r=2'b11; inst_share_r=1; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h28: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b00; inst_mode_r=2'b11; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h2B: begin tviol_r=0; inst_type_r=2'b10; inst_size_r=2'b11; inst_mode_r=2'b11; inst_share_r=1; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h10: begin tviol_r=0; inst_type_r=2'b01; inst_size_r=2'b00; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h11: begin tviol_r=0; inst_type_r=2'b01; inst_size_r=2'b00; inst_mode_r=2'b00; inst_share_r=1; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h30: begin tviol_r=0; inst_type_r=2'b01; inst_size_r=2'b00; inst_mode_r=2'b01; inst_share_r=0; inst_flush_r=0; mmu_req_r=1; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h38: begin tviol_r=0; inst_type_r=2'b01; inst_size_r=2'b00; inst_mode_r=2'b11; inst_share_r=1; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h16: begin tviol_r=0; inst_type_r=2'b11; inst_size_r=2'b10; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h15: begin tviol_r=0; inst_type_r=2'b11; inst_size_r=2'b01; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h17: begin tviol_r=0; inst_type_r=2'b11; inst_size_r=2'b11; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=1; fence_mode_r=4'b0000; sync_fence_r=0; shift_r=4'b0001; end
        6'h18: begin tviol_r=0; inst_type_r=2'b00; inst_size_r=2'b00; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=0; mmu_req_r=0; icc_r=0; fence_mode_r=4'b1111; sync_fence_r=1; shift_r=4'b0001; end
        6'h19: begin tviol_r=0; inst_type_r=2'b00; inst_size_r=2'b00; inst_mode_r=2'b00; inst_share_r=1; inst_flush_r=0; mmu_req_r=0; icc_r=0; fence_mode_r=4'b1111; sync_fence_r=1; shift_r=4'b0001; end
        6'h1A: begin tviol_r=0; inst_type_r=2'b00; inst_size_r=2'b00; inst_mode_r=2'b00; inst_share_r=0; inst_flush_r=1; mmu_req_r=0; icc_r=0; fence_mode_r=4'b1111; sync_fence_r=1; shift_r=4'b0001; end
        6'h1B: begin tviol_r=0; inst_type_r=2'b00; inst_size_r=2'b00; inst_mode_r=2'b00; inst_share_r=1; inst_flush_r=1; mmu_req_r=0; icc_r=0; fence_mode_r=4'b1111; sync_fence_r=1; shift_r=4'b0001; end
        default: ;
      endcase
    end
  end
end

assign atomic       = atomic_r;
assign st           = st_r;
assign inst_type    = inst_type_r;
assign inst_size    = inst_size_r;
assign fence_mode   = fence_mode_r;
assign icc          = icc_r;
assign inst_flush   = inst_flush_r;
assign inst_mode    = inst_mode_r;
assign inst_share   = inst_share_r;
assign mmu_req      = mmu_req_r;
assign inst_fls     = inst_fls_r;
assign inst_str     = inst_str_r;
assign lsfifo       = lsfifo_r;
assign off_0_extend = off_0_extend_r;
assign offset       = offset_r;
// Mechanical second-half offset; safe zero when type_viol.
assign offset_plus  = tviol_r ? 13'd0
                      : ({offset_r[11], offset_r[11:0]} + 13'h10);
assign shift        = shift_r;
assign sync_fence   = sync_fence_r;
assign type_viol    = tviol_r;

wire _unused_ok = &{1'b0, extf[15:11], extf[4:2], opsz[3:2],
                    p2cx[`UISA_P2B_RESULT_MODE], immf[31:12],
                    p2cx[`UISA_P2B_IMM_KIND], p2cx[`UISA_P2B_PC_SRC],
                    attrs[11:9], attrs[8], attrs[7], attrs[5:4], attrs[3:0]};

endmodule
