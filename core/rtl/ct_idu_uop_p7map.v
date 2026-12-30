// GENERATED FILE - do not edit.
// Source: core/generator/p2dmap_gen.py (tables shared with
//         core/generator/uisa_fp_adapter.py and proof harness).
// Pass 2d pipe7 canonical P2DX payload -> legacy decoder view.
// Ports frozen in core/rtl/INTEGRATION5-CONTRACT.md §5.1.
// Pure combinational Verilog-2001, all defaults known 0/1, no X/latch.
// Read set: op_class[4:0], function_id[7:0], operand_size[3:0],
//           ext_func[8:0]. vsew[1:0] is a live input but scalar FP is
//           vsew-invariant. All other payload bits are non-read.
// Non-live / cross-pipe / malformed payloads -> type_viol=1 + safe zeros.
// Legacy line citations: C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_rf_pipe7_decd.v
`include "uisa_defs.v"

module ct_idu_uop_p7map(
  input  [83:0] p2bx,
  input  [1:0]  vsew,
  output [11:0] eu_sel,
  output [19:0] func,
  output [2:0]  imm0,
  output [5:0]  inst_type,
  output [2:0]  oper_size,
  output [2:0]  ready_stage,
  output [4:0]  vimm,
  output        vm_bit,
  output        type_viol
);

wire [4:0]  oc    = p2bx[`UISA_P2B_OP_CLASS];
wire [7:0]  fn    = p2bx[`UISA_P2B_FUNCTION_ID];
wire [15:0] extf  = p2bx[`UISA_P2B_EXT_FUNC];
wire [3:0]  opsz  = p2bx[`UISA_P2B_OPERAND_SIZE];

reg [11:0] eu_sel_r;
reg [19:0] func_r;
reg [2:0]  imm0_r;
reg [5:0]  inst_type_r;
reg [2:0]  oper_size_r;
reg [2:0]  ready_stage_r;
reg [4:0]  vimm_r;
reg        vm_bit_r;
reg        tviol_r;

always @* begin
  eu_sel_r      = 12'b0;
  func_r        = 20'b0;
  imm0_r        = 3'b0;
  inst_type_r   = 6'b0;
  oper_size_r   = 3'b0;
  ready_stage_r = 3'b0;
  vimm_r        = 5'b0;
  vm_bit_r      = 1'b0;
  tviol_r       = 1'b1;

  if (oc == `UISA_OC_FP) begin
    case ({fn, opsz})
      12'h581: begin // FADD B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h21000;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h582: begin // FADD B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h29000;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h583: begin // FADD B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h31000;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h591: begin // FSUB B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h20800;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h592: begin // FSUB B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h28800;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h593: begin // FSUB B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h30800;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h5a1: begin // FMUL B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h40000;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h5a2: begin // FMUL B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h20000;
        ready_stage_r = 3'b010;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h5a3: begin // FMUL B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h10000;
        ready_stage_r = 3'b010;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h5d1: begin // FSGNJ B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h20041;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h5d2: begin // FSGNJ B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h28041;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h5d3: begin // FSGNJ B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h30041;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h5e1: begin // FSGNJN B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h20042;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h5e2: begin // FSGNJN B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h28042;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h5e3: begin // FSGNJN B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h30042;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h5f1: begin // FSGNJX B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h20044;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h5f2: begin // FSGNJX B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h28044;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h5f3: begin // FSGNJX B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h30044;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h601: begin // FMIN B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h20100;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h602: begin // FMIN B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h28100;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h603: begin // FMIN B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h30100;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h611: begin // FMAX B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h20200;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h612: begin // FMAX B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h28200;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h613: begin // FMAX B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h30200;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h621: begin // FEQ B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h20401;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h622: begin // FEQ B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h28401;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h623: begin // FEQ B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h30401;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h631: begin // FLT B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h20402;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h632: begin // FLT B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h28402;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h633: begin // FLT B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h30402;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h641: begin // FLE B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h20404;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h642: begin // FLE B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h28404;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h643: begin // FLE B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h002;
        func_r        = 20'h30404;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h651: begin // FMV_X_F B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h20024;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h652: begin // FMV_X_F B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h28024;
        ready_stage_r = 3'b000;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h653: begin // FMV_X_F B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h30024;
        ready_stage_r = 3'b000;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h661: begin // FMV_F_X B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h20021;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h662: begin // FMV_F_X B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h28021;
        ready_stage_r = 3'b000;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h663: begin // FMV_F_X B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h30021;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h671: begin // FCLASS B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h60000;
        ready_stage_r = 3'b000;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h672: begin // FCLASS B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h68000;
        ready_stage_r = 3'b000;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h673: begin // FCLASS B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h001;
        func_r        = 20'h70000;
        ready_stage_r = 3'b000;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h681: begin // FMADD B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h40001;
        ready_stage_r = 3'b010;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h682: begin // FMADD B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h20001;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h683: begin // FMADD B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h10001;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h691: begin // FMSUB B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h40003;
        ready_stage_r = 3'b010;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h692: begin // FMSUB B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h20003;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h693: begin // FMSUB B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h10003;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h6a1: begin // FNMSUB B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h40007;
        ready_stage_r = 3'b010;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h6a2: begin // FNMSUB B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h20007;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h6a3: begin // FNMSUB B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h10007;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h6b1: begin // FNMADD B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h40005;
        ready_stage_r = 3'b010;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h6b2: begin // FNMADD B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h20005;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h6b3: begin // FNMADD B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h010;
        func_r        = 20'h10005;
        ready_stage_r = 3'b100;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h6c1: begin // FCVT_W B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2408a;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h6c2: begin // FCVT_W B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2808a;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h6c3: begin // FCVT_W B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2a08a;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h6d1: begin // FCVT_WU B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h24082;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h6d2: begin // FCVT_WU B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h28082;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h6d3: begin // FCVT_WU B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2a082;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h6e1: begin // FCVT_L B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2608a;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h6e2: begin // FCVT_L B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2c08a;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h6e3: begin // FCVT_L B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h3008a;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h6f1: begin // FCVT_LU B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h26082;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h6f2: begin // FCVT_LU B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2c082;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h6f3: begin // FCVT_LU B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h30082;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h711: begin // FCVT_F_W B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h22285;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h712: begin // FCVT_F_W B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h28285;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h713: begin // FCVT_F_W B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2c285;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h721: begin // FCVT_F_WU B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h22284;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h722: begin // FCVT_F_WU B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h28284;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h723: begin // FCVT_F_WU B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2c284;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h731: begin // FCVT_F_L B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h36085;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h732: begin // FCVT_F_L B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2a285;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h733: begin // FCVT_F_L B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h30285;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h741: begin // FCVT_F_LU B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h36084;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h742: begin // FCVT_F_LU B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2a284;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h743: begin // FCVT_F_LU B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h30284;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h752: begin // FCVT_S_D B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2a086;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h763: begin // FCVT_D_S B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h2c086;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h772: begin // FCVT_S_H B32
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h24086;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000010;
        oper_size_r   = 3'b010;
      end
      12'h781: begin // FCVT_H_S B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h22086;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      12'h793: begin // FCVT_D_H B64
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h26086;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000001;
        oper_size_r   = 3'b001;
      end
      12'h7a1: begin // FCVT_H_D B16
        tviol_r       = 1'b0;
        eu_sel_r      = 12'h004;
        func_r        = 20'h36086;
        ready_stage_r = 3'b001;
        imm0_r        = extf[2:0];
        vimm_r        = extf[7:3];
        vm_bit_r      = extf[8];
        inst_type_r   = 6'b000100;
        oper_size_r   = 3'b100;
      end
      default: ;
    endcase
  end
end

assign eu_sel      = eu_sel_r;
assign func        = func_r;
assign imm0        = imm0_r;
assign inst_type   = inst_type_r;
assign oper_size   = oper_size_r;
assign ready_stage = ready_stage_r;
assign vimm        = vimm_r;
assign vm_bit      = vm_bit_r;
assign type_viol   = tviol_r;

wire _unused_ok = &{1'b0, vsew, extf[15:9],
                    p2bx[`UISA_P2B_RESULT_MODE],
                    p2bx[`UISA_P2B_IMM],
                    p2bx[`UISA_P2B_IMM_KIND],
                    p2bx[`UISA_P2B_PC_SRC],
                    p2bx[`UISA_P2B_ATTRIBUTES]};

endmodule
