// ============================================================================
// ct_nwisa_rob_meta.v -- NWISA ROB per-entry 26-bit sideband store (P3-C)
// ============================================================================
// Contract: core/rtl/P3-CONTRACT.md section 3.3 (26-bit sideband layout),
// section 5.1/5.2 (ROB independent 64x26 sideband array, legacy 40-bit entry
// geometry unchanged; sideband read per retire slot aligned to rob_readN_data;
// sideband clear on flush).
//
// Instantiated inside vendor ct_rtu_rob.v under `ifdef NWISA_FRONTEND, sharing
// the vendor create pointers (4 ports) and retire read pointers (rob_read0..5
// pointers) plus the retire-entry shadow update enables, so that retire_sb
// is cycle-aligned with read_entry{0,1,2}_read_data == rob_read{0,1,2}_data
// seen by ct_rtu_rob_rt.
//
// Deterministic policy: create ports are one-hot per ROB entry and mutually
// exclusive in the vendor ROB; priority 0 > 1 > 2 > 3 is defined here for
// completeness.  Flush clears the whole sideband array and the three retire
// shadow slots (sideband valid clearing).
// ============================================================================
module ct_nwisa_rob_meta #(
  parameter ROB_DEPTH = 64,
  parameter SB_W      = 26
)(
  input                          clk,
  input                          cpurst_b,
  input                          flush,

  // ---- ROB create ports: 4 x (en, one-hot ptr, 26-bit sideband) ----
  input  [3:0]                   create_en,
  input  [4*ROB_DEPTH-1:0]       create_ptr,
  input  [4*SB_W-1:0]            create_sb,

  // ---- retire read pointers rob_read0..5_ptr (one-hot) ----
  input  [6*ROB_DEPTH-1:0]       read_ptr,

  // ---- vendor shadow-read update controls ----
  input  [2:0]                   retire_updt_vld, // retire_entry{0,1,2}_updt_vld
  input  [2:0]                   rob_read_vld,    // rob_read{0,1,2}_entry_data[ROB_VLD]
  input  [2:0]                   read_entry_vld,  // read_entry{0,1,2}_read_data[ROB_VLD]

  // ---- retire-slot sidebands aligned to rob_read{0,1,2}_data ----
  output [3*SB_W-1:0]            retire_sb
);

reg [SB_W-1:0] sb_mem [0:ROB_DEPTH-1];
reg [SB_W-1:0] shadow0, shadow1, shadow2;

// ---- 6 read-pointer muxes (one-hot OR-mux) -------------------------------
reg [SB_W-1:0] rsb0, rsb1, rsb2, rsb3, rsb4, rsb5;
integer ri;
always @* begin
  rsb0 = {SB_W{1'b0}};
  rsb1 = {SB_W{1'b0}};
  rsb2 = {SB_W{1'b0}};
  rsb3 = {SB_W{1'b0}};
  rsb4 = {SB_W{1'b0}};
  rsb5 = {SB_W{1'b0}};
  for (ri = 0; ri < ROB_DEPTH; ri = ri + 1) begin
    if (read_ptr[0*ROB_DEPTH + ri]) rsb0 = sb_mem[ri];
    if (read_ptr[1*ROB_DEPTH + ri]) rsb1 = sb_mem[ri];
    if (read_ptr[2*ROB_DEPTH + ri]) rsb2 = sb_mem[ri];
    if (read_ptr[3*ROB_DEPTH + ri]) rsb3 = sb_mem[ri];
    if (read_ptr[4*ROB_DEPTH + ri]) rsb4 = sb_mem[ri];
    if (read_ptr[5*ROB_DEPTH + ri]) rsb5 = sb_mem[ri];
  end
end

// ---- retire shadow update data select (mirrors vendor updt_data mux) ------
reg [SB_W-1:0] updt0, updt1, updt2;
always @* begin
  if (retire_updt_vld[2]) begin
    updt0 = rsb3; updt1 = rsb4; updt2 = rsb5;
  end else if (retire_updt_vld[1]) begin
    updt0 = rsb2; updt1 = rsb3; updt2 = rsb4;
  end else if (retire_updt_vld[0]) begin
    updt0 = rsb1; updt1 = rsb2; updt2 = rsb3;
  end else begin
    updt0 = rsb0; updt1 = rsb1; updt2 = rsb2;
  end
end

// create-to-read shadow capture enables (mirror vendor read_entryN_create_dp_en)
wire [2:0] shadow_cap = {
  retire_updt_vld[0] || (rob_read_vld[2] && (~read_entry_vld[2])),
  retire_updt_vld[0] || (rob_read_vld[1] && (~read_entry_vld[1])),
  retire_updt_vld[0] || (rob_read_vld[0] && (~read_entry_vld[0]))
};

// ---- sequential -----------------------------------------------------------
integer wi;
always @(posedge clk) begin
  if (!cpurst_b) begin
    shadow0 <= {SB_W{1'b0}};
    shadow1 <= {SB_W{1'b0}};
    shadow2 <= {SB_W{1'b0}};
    for (wi = 0; wi < ROB_DEPTH; wi = wi + 1)
      sb_mem[wi] <= {SB_W{1'b0}};
  end else if (flush) begin
    shadow0 <= {SB_W{1'b0}};
    shadow1 <= {SB_W{1'b0}};
    shadow2 <= {SB_W{1'b0}};
    for (wi = 0; wi < ROB_DEPTH; wi = wi + 1)
      sb_mem[wi] <= {SB_W{1'b0}};
  end else begin
    for (wi = 0; wi < ROB_DEPTH; wi = wi + 1) begin
      if (create_en[0] && create_ptr[0*ROB_DEPTH + wi])
        sb_mem[wi] <= create_sb[0*SB_W +: SB_W];
      else if (create_en[1] && create_ptr[1*ROB_DEPTH + wi])
        sb_mem[wi] <= create_sb[1*SB_W +: SB_W];
      else if (create_en[2] && create_ptr[2*ROB_DEPTH + wi])
        sb_mem[wi] <= create_sb[2*SB_W +: SB_W];
      else if (create_en[3] && create_ptr[3*ROB_DEPTH + wi])
        sb_mem[wi] <= create_sb[3*SB_W +: SB_W];
    end
    if (shadow_cap[0]) shadow0 <= updt0;
    if (shadow_cap[1]) shadow1 <= updt1;
    if (shadow_cap[2]) shadow2 <= updt2;
  end
end

assign retire_sb = {shadow2, shadow1, shadow0};

endmodule
