#!/usr/bin/env python3
"""P3-C pcfifo create-adapter + pcfifo handshake directed integration test."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(os.environ.get("TMPDIR", "/tmp/opencode")) / "p3c_pcf_adapter"

TB = r'''
module tb_p3c_pcf_adapter;
localparam PC_W = 40;
reg clk, cpurst_b, flush;
reg meta_wr_en; reg [7:0] meta_wr_ref; reg [39:0] meta_bundle_pc;
reg [2:0] rel_en; reg [7:0] rel_ref0, rel_ref1, rel_ref2;
reg pkt_valid; wire pkt_ready;
reg [3:0] pkt_slot_vld;
reg [4*202-1:0] pkt_luop;
reg [4*49-1:0] pkt_macro_t;
wire [1:0] pcf_create_vld; wire [1:0] pcf_create_ready;
wire [181:0] pcf_create_data;
wire [1:0] pcf_create_idx_vld;
wire [3:0] sb_pcfifo_vld; wire [19:0] sb_pcfifo_id;
reg [7:0] bju_ref; wire bju_pcfifo_vld; wire [4:0] bju_pcfifo_id;
wire [9:0] create_idx; wire [1:0] create_idx_vld;
wire [2:0] pop_pop_vld; wire [404:0] pop_data; wire full;
wire bju_rd_vld; wire [90:0] bju_rd_data; wire bju_rd_cmplt;
wire [39:0] mon_bundle_pc; wire mon_cmplt_guard_pred_vld;
integer errors;
integer checks;
reg [201:0] l0, l1, l2, l3;
reg [48:0] m0, m1, m2, m3;
reg [48:0] mt_tmp;

ct_nwisa_pcf_create_adapter #(.PC_W(PC_W), .REF_W(8), .MMT_DEPTH(64))
  x_adapter (
  .clk(clk), .cpurst_b(cpurst_b), .flush(flush),
  .meta_wr_en(meta_wr_en), .meta_wr_ref(meta_wr_ref),
  .meta_bundle_pc(meta_bundle_pc),
  .rel_en(rel_en), .rel_ref0(rel_ref0), .rel_ref1(rel_ref1),
  .rel_ref2(rel_ref2),
  .pkt_valid(pkt_valid), .pkt_ready(pkt_ready),
  .pkt_slot_vld(pkt_slot_vld), .pkt_luop(pkt_luop), .pkt_macro_t(pkt_macro_t),
  .pcf_create_vld(pcf_create_vld), .pcf_create_ready(pcf_create_ready),
  .pcf_create_data(pcf_create_data), .pcf_create_idx(create_idx),
  .pcf_create_idx_vld(create_idx_vld),
  .sb_pcfifo_vld(sb_pcfifo_vld), .sb_pcfifo_id(sb_pcfifo_id),
  .bju_ref(bju_ref), .bju_pcfifo_vld(bju_pcfifo_vld),
  .bju_pcfifo_id(bju_pcfifo_id)
);

ct_nwisa_bju_pcfifo #(.PC_W(PC_W), .PCF_DEPTH(32), .CHK_IDX_W(25),
                      .PCF_ID_W(5)) x_pcfifo (
  .clk(clk), .cpurst_b(cpurst_b), .flush(flush),
  .create_vld(pcf_create_vld), .create_ready(pcf_create_ready),
  .create_data(pcf_create_data), .create_idx(create_idx),
  .create_idx_vld(create_idx_vld),
  .bju_rd_en(1'b1), .bju_rd_idx(bju_pcfifo_id),
  .bju_rd_vld(bju_rd_vld), .bju_rd_data(bju_rd_data),
  .bju_rd_cmplt(bju_rd_cmplt),
  .special_rd_en(1'b0), .special_rd_idx(5'd0),
  .special_rd_vld(), .special_rd_data(), .special_rd_cmplt(),
  .cmplt_vld(1'b0), .cmplt_idx(5'd0), .cmplt_next_pc(40'd0),
  .cmplt_taken(1'b0), .mon_bundle_pc(mon_bundle_pc),
  .mon_cmplt_guard_pred_vld(mon_cmplt_guard_pred_vld),
  .pop_vld(3'b000), .pop_idx(15'd0), .pop_pop_vld(pop_pop_vld),
  .pop_data(pop_data), .full(full)
);

initial clk = 0;
always #5 clk = ~clk;

task set_luop;
  input integer slot;
  input first; input last; input [3:0] cf; input [7:0] ref;
  input [6:0] len; input gvld; input [4:0] gpred;
  reg [201:0] lu;
  reg [48:0] mt;
  begin
    lu = 202'd0;
    lu[180] = first;
    lu[181] = last;
    lu[194] = gvld;
    lu[83]  = gvld;
    lu[81:77] = gpred;
    mt = 49'd0;
    mt[48:41] = ref;
    mt[40:37] = cf;
    mt[21:15] = len;
    pkt_luop[slot*202 +: 202] = lu;
    pkt_macro_t[slot*49 +: 49] = mt;
  end
endtask

task pulse_meta;
  input [7:0] ref; input [39:0] pc;
  begin
    @(negedge clk);
    meta_wr_en = 1'b1; meta_wr_ref = ref; meta_bundle_pc = pc;
    @(posedge clk);
    @(negedge clk);
    meta_wr_en = 1'b0;
  end
endtask

task check;
  input cond; input [8*64-1:0] msg;
  begin
    checks = checks + 1;
    if (!cond) begin
      errors = errors + 1;
      $display("ERROR %0s", msg);
    end
  end
endtask

initial begin
  errors = 0; checks = 0;
  cpurst_b = 0; flush = 0; meta_wr_en = 0; meta_wr_ref = 0;
  meta_bundle_pc = 0; rel_en = 0; rel_ref0 = 0; rel_ref1 = 0; rel_ref2 = 0;
  pkt_valid = 0; pkt_slot_vld = 0; pkt_luop = 0; pkt_macro_t = 0;
  bju_ref = 0;
  repeat (3) @(posedge clk);
  @(negedge clk); cpurst_b = 1;

  pulse_meta(8'd1, 40'h0000001000);

  // ---- packet 1: slot0 JMP ref1, slot1/2 CALL ref2 (continuation) ----
  @(negedge clk);
  pkt_slot_vld = 4'b0111;
  set_luop(0, 1'b1, 1'b1, 4'd2, 8'd1, 7'd8,  1'b1, 5'd5);
  set_luop(1, 1'b1, 1'b0, 4'd3, 8'd2, 7'd12, 1'b0, 5'd0);
  set_luop(2, 1'b0, 1'b1, 4'd3, 8'd2, 7'd12, 1'b0, 5'd0);
  set_luop(3, 1'b0, 1'b0, 4'd0, 8'd0, 7'd0,  1'b0, 5'd0);
  pkt_valid = 1'b1;
  #1;
  check(pkt_ready === 1'b1, "pkt1 ready same cycle");
  check(pcf_create_vld === 2'b11, "pkt1 2 create requests");
  check(create_idx === {5'd1, 5'd0}, "pkt1 create idx 0,1");
  check(sb_pcfifo_vld === 4'b0111, "pkt1 sb vld");
  check(sb_pcfifo_id[0*5 +: 5] === 5'd0, "pkt1 slot0 id0");
  check(sb_pcfifo_id[1*5 +: 5] === 5'd1, "pkt1 slot1 id1");
  check(sb_pcfifo_id[2*5 +: 5] === 5'd1, "pkt1 slot2 inherits id1");
  @(posedge clk);
  @(negedge clk);
  pkt_valid = 1'b0; pkt_slot_vld = 0;
  // BJU ref lookup + pcfifo read static record (post-create edge)
  bju_ref = 8'd1; #1;
  check(bju_pcfifo_vld === 1'b1 && bju_pcfifo_id === 5'd0, "bju ref1 map");
  check(bju_rd_vld === 1'b1 && bju_rd_data[39:0] === 40'h0000001000,
        "pcf rec bundle_pc");
  check(bju_rd_data[46:40] === 7'd8 && bju_rd_data[50:47] === 4'd2,
        "pcf rec len/cf");
  check(bju_rd_data[51] === 1'b1 && bju_rd_data[56:52] === 5'd5,
        "pcf rec guard");
  check(bju_rd_data[90:83] === 8'd1, "pcf rec macro_ref");
  bju_ref = 8'd2; #1;
  check(bju_pcfifo_vld === 1'b1 && bju_pcfifo_id === 5'd1, "bju ref2 map");

  // ---- packet 2: continuation slot0 first=0 inherits active id1 ----
  set_luop(0, 1'b0, 1'b1, 4'd3, 8'd2, 7'd12, 1'b0, 5'd0);
  set_luop(1, 1'b0, 1'b0, 4'd0, 8'd0, 7'd0,  1'b0, 5'd0);
  set_luop(2, 1'b0, 1'b0, 4'd0, 8'd0, 7'd0,  1'b0, 5'd0);
  set_luop(3, 1'b0, 1'b0, 4'd0, 8'd0, 7'd0,  1'b0, 5'd0);
  pkt_slot_vld = 4'b0001; pkt_valid = 1'b1;
  #1;
  check(pkt_ready === 1'b1, "pkt2 ready no create");
  check(pcf_create_vld === 2'b00, "pkt2 no create");
  check(sb_pcfifo_vld === 4'b0001 && sb_pcfifo_id[4:0] === 5'd1,
        "pkt2 continuation id1");
  @(posedge clk); @(negedge clk);
  pkt_valid = 0; pkt_slot_vld = 0;

  // ---- packet 3: four CF macros -> 2 cycles create, pkt_ready gated ----
  pulse_meta(8'd3, 40'h0000003000);
  pulse_meta(8'd4, 40'h0000004000);
  pulse_meta(8'd5, 40'h0000005000);
  pulse_meta(8'd6, 40'h0000006000);
  @(negedge clk);
  pkt_slot_vld = 4'b1111;
  set_luop(0, 1'b1, 1'b1, 4'd2, 8'd3, 7'd8, 1'b0, 5'd0);
  set_luop(1, 1'b1, 1'b1, 4'd2, 8'd4, 7'd8, 1'b0, 5'd0);
  set_luop(2, 1'b1, 1'b1, 4'd2, 8'd5, 7'd8, 1'b0, 5'd0);
  set_luop(3, 1'b1, 1'b1, 4'd2, 8'd6, 7'd8, 1'b0, 5'd0);
  pkt_valid = 1'b1;
  #1;
  check(pkt_ready === 1'b0, "pkt3 first cycle gated");
  check(pcf_create_vld === 2'b11, "pkt3 cycle1 2 creates");
  check(create_idx === {5'd3, 5'd2}, "pkt3 cycle1 idx 2,3");
  @(posedge clk); @(negedge clk);
  #1;
  check(pkt_ready === 1'b1, "pkt3 second cycle ready");
  check(pcf_create_vld === 2'b11, "pkt3 cycle2 2 creates");
  check(create_idx === {5'd5, 5'd4}, "pkt3 cycle2 idx 4,5");
  check(sb_pcfifo_vld === 4'b1111, "pkt3 sb vld all");
  check(sb_pcfifo_id[0*5 +: 5] === 5'd2, "pkt3 id2");
  check(sb_pcfifo_id[1*5 +: 5] === 5'd3, "pkt3 id3");
  check(sb_pcfifo_id[2*5 +: 5] === 5'd4, "pkt3 id4");
  check(sb_pcfifo_id[3*5 +: 5] === 5'd5, "pkt3 id5");
  @(posedge clk); @(negedge clk);
  pkt_valid = 0; pkt_slot_vld = 0;

  // ---- release map clear + flush clears pcfifo/map and gates pkt_ready ----
  @(negedge clk); rel_en = 3'b001; rel_ref0 = 8'd1;
  @(posedge clk); @(negedge clk); rel_en = 0;
  bju_ref = 8'd1; #1;
  check(bju_pcfifo_vld === 1'b0, "rel clears bju map");
  // flush with pending packet gate
  pkt_valid = 1'b1; pkt_slot_vld = 4'b0001;
  set_luop(0, 1'b1, 1'b1, 4'd2, 8'd3, 7'd8, 1'b0, 5'd0);
  flush = 1'b1; #1;
  check(pkt_ready === 1'b0 && pcf_create_vld === 2'b00,
        "flush gates pkt_ready/create");
  @(posedge clk); @(negedge clk);
  flush = 1'b0; pkt_valid = 0; pkt_slot_vld = 0;
  #1;
  bju_ref = 8'd3; #1;
  check(bju_pcfifo_vld === 1'b0, "flush clears bju map");

  $display("NWDEC_P3_PCF_ADAPTER FINAL checks=%0d errors=%0d", checks, errors);
  $finish;
end
endmodule
'''


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    tb = WORK / "tb_p3c_pcf_adapter.v"
    tb.write_text(TB)
    vvp = WORK / "tb_p3c_pcf_adapter.vvp"
    subprocess.run(["iverilog", "-g2001", "-Icore/generated", "-o", str(vvp),
                    "core/rtl/ct_nwisa_pcf_create_adapter.v",
                    "core/rtl/ct_nwisa_bju_pcfifo.v", str(tb)],
                   cwd=ROOT, check=True)
    res = subprocess.run(["vvp", str(vvp)], cwd=ROOT, capture_output=True,
                         text=True, check=True)
    print(res.stdout[-2000:])
    ok = "NWDEC_P3_PCF_ADAPTER FINAL" in res.stdout and "errors=0" in res.stdout
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
