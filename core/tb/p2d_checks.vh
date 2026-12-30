// GENERATED FILE - do not edit.
// Source: core/generator/p2dmap_gen.py (tables shared with
//         core/generator/uisa_fp_adapter.py).
// Pass 2d proof checker live-row classification (same truth as p6map/p7map).
// Input: canonical P2DX 84-bit payload. Returns type_viol expectation.

function exp_tv_p6;
  input [83:0] p2;
  reg [4:0] oc;
  reg [7:0] fn;
  reg [3:0] osz;
  begin
    oc  = p2[`UISA_P2B_OP_CLASS];
    fn  = p2[`UISA_P2B_FUNCTION_ID];
    osz = p2[`UISA_P2B_OPERAND_SIZE];
    if (oc == `UISA_OC_FP) begin
      case ({fn, osz})
        12'h581: exp_tv_p6 = 1'b0; // FADD B16
        12'h582: exp_tv_p6 = 1'b0; // FADD B32
        12'h583: exp_tv_p6 = 1'b0; // FADD B64
        12'h591: exp_tv_p6 = 1'b0; // FSUB B16
        12'h592: exp_tv_p6 = 1'b0; // FSUB B32
        12'h593: exp_tv_p6 = 1'b0; // FSUB B64
        12'h5a1: exp_tv_p6 = 1'b0; // FMUL B16
        12'h5a2: exp_tv_p6 = 1'b0; // FMUL B32
        12'h5a3: exp_tv_p6 = 1'b0; // FMUL B64
        12'h5b1: exp_tv_p6 = 1'b0; // FDIV B16
        12'h5b2: exp_tv_p6 = 1'b0; // FDIV B32
        12'h5b3: exp_tv_p6 = 1'b0; // FDIV B64
        12'h5c1: exp_tv_p6 = 1'b0; // FSQRT B16
        12'h5c2: exp_tv_p6 = 1'b0; // FSQRT B32
        12'h5c3: exp_tv_p6 = 1'b0; // FSQRT B64
        12'h5d1: exp_tv_p6 = 1'b0; // FSGNJ B16
        12'h5d2: exp_tv_p6 = 1'b0; // FSGNJ B32
        12'h5d3: exp_tv_p6 = 1'b0; // FSGNJ B64
        12'h5e1: exp_tv_p6 = 1'b0; // FSGNJN B16
        12'h5e2: exp_tv_p6 = 1'b0; // FSGNJN B32
        12'h5e3: exp_tv_p6 = 1'b0; // FSGNJN B64
        12'h5f1: exp_tv_p6 = 1'b0; // FSGNJX B16
        12'h5f2: exp_tv_p6 = 1'b0; // FSGNJX B32
        12'h5f3: exp_tv_p6 = 1'b0; // FSGNJX B64
        12'h601: exp_tv_p6 = 1'b0; // FMIN B16
        12'h602: exp_tv_p6 = 1'b0; // FMIN B32
        12'h603: exp_tv_p6 = 1'b0; // FMIN B64
        12'h611: exp_tv_p6 = 1'b0; // FMAX B16
        12'h612: exp_tv_p6 = 1'b0; // FMAX B32
        12'h613: exp_tv_p6 = 1'b0; // FMAX B64
        12'h621: exp_tv_p6 = 1'b0; // FEQ B16
        12'h622: exp_tv_p6 = 1'b0; // FEQ B32
        12'h623: exp_tv_p6 = 1'b0; // FEQ B64
        12'h631: exp_tv_p6 = 1'b0; // FLT B16
        12'h632: exp_tv_p6 = 1'b0; // FLT B32
        12'h633: exp_tv_p6 = 1'b0; // FLT B64
        12'h641: exp_tv_p6 = 1'b0; // FLE B16
        12'h642: exp_tv_p6 = 1'b0; // FLE B32
        12'h643: exp_tv_p6 = 1'b0; // FLE B64
        12'h651: exp_tv_p6 = 1'b0; // FMV_X_F B16
        12'h652: exp_tv_p6 = 1'b0; // FMV_X_F B32
        12'h653: exp_tv_p6 = 1'b0; // FMV_X_F B64
        12'h661: exp_tv_p6 = 1'b0; // FMV_F_X B16
        12'h671: exp_tv_p6 = 1'b0; // FCLASS B16
        12'h672: exp_tv_p6 = 1'b0; // FCLASS B32
        12'h673: exp_tv_p6 = 1'b0; // FCLASS B64
        12'h681: exp_tv_p6 = 1'b0; // FMADD B16
        12'h682: exp_tv_p6 = 1'b0; // FMADD B32
        12'h683: exp_tv_p6 = 1'b0; // FMADD B64
        12'h691: exp_tv_p6 = 1'b0; // FMSUB B16
        12'h692: exp_tv_p6 = 1'b0; // FMSUB B32
        12'h693: exp_tv_p6 = 1'b0; // FMSUB B64
        12'h6a1: exp_tv_p6 = 1'b0; // FNMSUB B16
        12'h6a2: exp_tv_p6 = 1'b0; // FNMSUB B32
        12'h6a3: exp_tv_p6 = 1'b0; // FNMSUB B64
        12'h6b1: exp_tv_p6 = 1'b0; // FNMADD B16
        12'h6b2: exp_tv_p6 = 1'b0; // FNMADD B32
        12'h6b3: exp_tv_p6 = 1'b0; // FNMADD B64
        default: exp_tv_p6 = 1'b1;
      endcase
    end
    else
      exp_tv_p6 = 1'b1;
  end
endfunction

function exp_tv_p7;
  input [83:0] p2;
  reg [4:0] oc;
  reg [7:0] fn;
  reg [3:0] osz;
  begin
    oc  = p2[`UISA_P2B_OP_CLASS];
    fn  = p2[`UISA_P2B_FUNCTION_ID];
    osz = p2[`UISA_P2B_OPERAND_SIZE];
    if (oc == `UISA_OC_FP) begin
      case ({fn, osz})
        12'h581: exp_tv_p7 = 1'b0; // FADD B16
        12'h582: exp_tv_p7 = 1'b0; // FADD B32
        12'h583: exp_tv_p7 = 1'b0; // FADD B64
        12'h591: exp_tv_p7 = 1'b0; // FSUB B16
        12'h592: exp_tv_p7 = 1'b0; // FSUB B32
        12'h593: exp_tv_p7 = 1'b0; // FSUB B64
        12'h5a1: exp_tv_p7 = 1'b0; // FMUL B16
        12'h5a2: exp_tv_p7 = 1'b0; // FMUL B32
        12'h5a3: exp_tv_p7 = 1'b0; // FMUL B64
        12'h5d1: exp_tv_p7 = 1'b0; // FSGNJ B16
        12'h5d2: exp_tv_p7 = 1'b0; // FSGNJ B32
        12'h5d3: exp_tv_p7 = 1'b0; // FSGNJ B64
        12'h5e1: exp_tv_p7 = 1'b0; // FSGNJN B16
        12'h5e2: exp_tv_p7 = 1'b0; // FSGNJN B32
        12'h5e3: exp_tv_p7 = 1'b0; // FSGNJN B64
        12'h5f1: exp_tv_p7 = 1'b0; // FSGNJX B16
        12'h5f2: exp_tv_p7 = 1'b0; // FSGNJX B32
        12'h5f3: exp_tv_p7 = 1'b0; // FSGNJX B64
        12'h601: exp_tv_p7 = 1'b0; // FMIN B16
        12'h602: exp_tv_p7 = 1'b0; // FMIN B32
        12'h603: exp_tv_p7 = 1'b0; // FMIN B64
        12'h611: exp_tv_p7 = 1'b0; // FMAX B16
        12'h612: exp_tv_p7 = 1'b0; // FMAX B32
        12'h613: exp_tv_p7 = 1'b0; // FMAX B64
        12'h621: exp_tv_p7 = 1'b0; // FEQ B16
        12'h622: exp_tv_p7 = 1'b0; // FEQ B32
        12'h623: exp_tv_p7 = 1'b0; // FEQ B64
        12'h631: exp_tv_p7 = 1'b0; // FLT B16
        12'h632: exp_tv_p7 = 1'b0; // FLT B32
        12'h633: exp_tv_p7 = 1'b0; // FLT B64
        12'h641: exp_tv_p7 = 1'b0; // FLE B16
        12'h642: exp_tv_p7 = 1'b0; // FLE B32
        12'h643: exp_tv_p7 = 1'b0; // FLE B64
        12'h651: exp_tv_p7 = 1'b0; // FMV_X_F B16
        12'h652: exp_tv_p7 = 1'b0; // FMV_X_F B32
        12'h653: exp_tv_p7 = 1'b0; // FMV_X_F B64
        12'h661: exp_tv_p7 = 1'b0; // FMV_F_X B16
        12'h662: exp_tv_p7 = 1'b0; // FMV_F_X B32
        12'h663: exp_tv_p7 = 1'b0; // FMV_F_X B64
        12'h671: exp_tv_p7 = 1'b0; // FCLASS B16
        12'h672: exp_tv_p7 = 1'b0; // FCLASS B32
        12'h673: exp_tv_p7 = 1'b0; // FCLASS B64
        12'h681: exp_tv_p7 = 1'b0; // FMADD B16
        12'h682: exp_tv_p7 = 1'b0; // FMADD B32
        12'h683: exp_tv_p7 = 1'b0; // FMADD B64
        12'h691: exp_tv_p7 = 1'b0; // FMSUB B16
        12'h692: exp_tv_p7 = 1'b0; // FMSUB B32
        12'h693: exp_tv_p7 = 1'b0; // FMSUB B64
        12'h6a1: exp_tv_p7 = 1'b0; // FNMSUB B16
        12'h6a2: exp_tv_p7 = 1'b0; // FNMSUB B32
        12'h6a3: exp_tv_p7 = 1'b0; // FNMSUB B64
        12'h6b1: exp_tv_p7 = 1'b0; // FNMADD B16
        12'h6b2: exp_tv_p7 = 1'b0; // FNMADD B32
        12'h6b3: exp_tv_p7 = 1'b0; // FNMADD B64
        12'h6c1: exp_tv_p7 = 1'b0; // FCVT_W B16
        12'h6c2: exp_tv_p7 = 1'b0; // FCVT_W B32
        12'h6c3: exp_tv_p7 = 1'b0; // FCVT_W B64
        12'h6d1: exp_tv_p7 = 1'b0; // FCVT_WU B16
        12'h6d2: exp_tv_p7 = 1'b0; // FCVT_WU B32
        12'h6d3: exp_tv_p7 = 1'b0; // FCVT_WU B64
        12'h6e1: exp_tv_p7 = 1'b0; // FCVT_L B16
        12'h6e2: exp_tv_p7 = 1'b0; // FCVT_L B32
        12'h6e3: exp_tv_p7 = 1'b0; // FCVT_L B64
        12'h6f1: exp_tv_p7 = 1'b0; // FCVT_LU B16
        12'h6f2: exp_tv_p7 = 1'b0; // FCVT_LU B32
        12'h6f3: exp_tv_p7 = 1'b0; // FCVT_LU B64
        12'h711: exp_tv_p7 = 1'b0; // FCVT_F_W B16
        12'h712: exp_tv_p7 = 1'b0; // FCVT_F_W B32
        12'h713: exp_tv_p7 = 1'b0; // FCVT_F_W B64
        12'h721: exp_tv_p7 = 1'b0; // FCVT_F_WU B16
        12'h722: exp_tv_p7 = 1'b0; // FCVT_F_WU B32
        12'h723: exp_tv_p7 = 1'b0; // FCVT_F_WU B64
        12'h731: exp_tv_p7 = 1'b0; // FCVT_F_L B16
        12'h732: exp_tv_p7 = 1'b0; // FCVT_F_L B32
        12'h733: exp_tv_p7 = 1'b0; // FCVT_F_L B64
        12'h741: exp_tv_p7 = 1'b0; // FCVT_F_LU B16
        12'h742: exp_tv_p7 = 1'b0; // FCVT_F_LU B32
        12'h743: exp_tv_p7 = 1'b0; // FCVT_F_LU B64
        12'h752: exp_tv_p7 = 1'b0; // FCVT_S_D B32
        12'h763: exp_tv_p7 = 1'b0; // FCVT_D_S B64
        12'h772: exp_tv_p7 = 1'b0; // FCVT_S_H B32
        12'h781: exp_tv_p7 = 1'b0; // FCVT_H_S B16
        12'h793: exp_tv_p7 = 1'b0; // FCVT_D_H B64
        12'h7a1: exp_tv_p7 = 1'b0; // FCVT_H_D B16
        default: exp_tv_p7 = 1'b1;
      endcase
    end
    else
      exp_tv_p7 = 1'b1;
  end
endfunction

