// GENERATED FILE - do not edit.
// Generator: core/tb/d2_gen_fmt_lut.py
// Source:    core/nwisa/dec/golden_decode_tables.json
// Source SHA-256: c9c8c4c39179dea22e2e4a84b7c24783d2b547b017c927694829f880c0243123
// Schema: d2-nwisa-fmt-lut-1
//
// Format-length lookup for the NWISA bundle framer (contract §3.3).
// L = 4 + 4*payload_slots; nwords = L/4 = 1 + payload_slots.
// fmt outside 0..15 (fmt[5:4] != 0 or fmt > 15) is unassigned and
// reports valid=0 (DLC-01, undefinable frame).
// Deterministic, no timestamp/path/random content; byte-identical
// on regeneration.

module ct_nwisa_fmt_lut (
  input  [5:0] fmt,
  output reg      valid,
  output reg [6:0] len_bytes,
  output reg [4:0] nwords
);

  always @(*) begin
    valid     = 1'b0;
    len_bytes = 7'd0;
    nwords    = 5'd0;
    case (fmt)
      6'd0: begin valid = 1'b1; len_bytes = 7'd8; nwords = 5'd2; end
      6'd1: begin valid = 1'b1; len_bytes = 7'd12; nwords = 5'd3; end
      6'd2: begin valid = 1'b1; len_bytes = 7'd12; nwords = 5'd3; end
      6'd3: begin valid = 1'b1; len_bytes = 7'd16; nwords = 5'd4; end
      6'd4: begin valid = 1'b1; len_bytes = 7'd16; nwords = 5'd4; end
      6'd5: begin valid = 1'b1; len_bytes = 7'd16; nwords = 5'd4; end
      6'd6: begin valid = 1'b1; len_bytes = 7'd16; nwords = 5'd4; end
      6'd7: begin valid = 1'b1; len_bytes = 7'd32; nwords = 5'd8; end
      6'd8: begin valid = 1'b1; len_bytes = 7'd32; nwords = 5'd8; end
      6'd9: begin valid = 1'b1; len_bytes = 7'd48; nwords = 5'd12; end
      6'd10: begin valid = 1'b1; len_bytes = 7'd48; nwords = 5'd12; end
      6'd11: begin valid = 1'b1; len_bytes = 7'd60; nwords = 5'd15; end
      6'd12: begin valid = 1'b1; len_bytes = 7'd64; nwords = 5'd16; end
      6'd13: begin valid = 1'b1; len_bytes = 7'd64; nwords = 5'd16; end
      6'd14: begin valid = 1'b1; len_bytes = 7'd64; nwords = 5'd16; end
      6'd15: begin valid = 1'b1; len_bytes = 7'd64; nwords = 5'd16; end
      default: begin valid = 1'b0; len_bytes = 7'd0; nwords = 5'd0; end
    endcase
  end

endmodule
