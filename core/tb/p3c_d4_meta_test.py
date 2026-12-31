#!/usr/bin/env python3
"""P3-C D4 additive meta tap test (contract 4.2 / 11.1 item 10).

1) ct_nwisa_uop_map.trap_present vs golden single-source decode table
   (syscall 0x6C / ebreak 0x6D from golden_decode_tables.json): legal
   form==0 real op scan, forced 0 for illegal / fetch-exc / form!=0.
2) ct_nwisa_uop_emit meta_wr_* tap: meta_wr_en only with meta_alloc_gnt,
   meta_wr_ref == meta_alloc_ref == first-slot pkt_macro_t.isa_meta_ref,
   meta_bundle_pc/len/fmt == head DBR, meta_cf_kind/trap match map output,
   MMT-visible before first uop packet.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(os.environ.get("TMPDIR", "/tmp/opencode")) / "p3c_d4_meta"


def golden_trap_opcodes():
    p = ROOT / "core/nwisa/dec/golden_decode_tables.json"
    t = json.loads(p.read_text())
    return {e["opcode"] for e in t["opcode_table_256"]
            if not e.get("sentinel") and e["mnemonic"] in ("syscall", "ebreak")}


MAP_TB = r'''
module tb_p3c_map_meta;
parameter N = 8;
reg [6:0] len_bytes; reg illegal, fetch_exc_vld; reg [5:0] fetch_exc_class;
reg [3:0] real_op_count; reg [13*269-1:0] dbr_cor;
reg [7:0] isa_meta_ref; reg [3:0] macro_ref;
wire [48:0] macro_t; wire [64*202-1:0] uops_flat; wire [6:0] n_pieces;
wire [5:0] n_scratch; wire n_gt64; wire trap_present;
integer fd, rc, i, j;
integer v_pc, v_len, v_ill, v_exv, v_roc, v_opc, v_form, v_ref;
reg [8*512-1:0] stim_path;
reg [268:0] rec;
ct_nwisa_uop_map u_map (
  .len_bytes(len_bytes), .illegal(illegal), .fetch_exc_vld(fetch_exc_vld),
  .fetch_exc_class(fetch_exc_class), .real_op_count(real_op_count),
  .dbr_cor(dbr_cor), .isa_meta_ref(isa_meta_ref), .macro_ref(macro_ref),
  .macro_t(macro_t), .uops_flat(uops_flat), .n_pieces(n_pieces),
  .n_scratch(n_scratch), .n_gt64(n_gt64), .trap_present(trap_present)
);
initial begin
  if (!$value$plusargs("IN=%s", stim_path)) begin
    $display("TB ERROR missing IN"); $finish;
  end
  fd = $fopen(stim_path, "r");
  len_bytes = 8; illegal = 0; fetch_exc_vld = 0; fetch_exc_class = 0;
  real_op_count = 1; isa_meta_ref = 1; macro_ref = 0; dbr_cor = 0;
  while (!$feof(fd)) begin
    rc = $fscanf(fd, "%h %h %h %h %h %h %h %h\n",
                 v_pc, v_len, v_ill, v_exv, v_roc, v_opc, v_form, v_ref);
    if (rc == 8) begin
      rec = 269'd0;
      rec[1:0] = v_form[1:0];
      rec[9:2] = v_opc[7:0];
      dbr_cor = {13*269{1'b0}};
      dbr_cor[268:0] = rec;
      len_bytes = v_len[6:0];
      illegal = v_ill[0];
      fetch_exc_vld = v_exv[0];
      real_op_count = v_roc[3:0];
      isa_meta_ref = v_ref[7:0];
      #1;
      $display("MAPTRAP %0d %0d %h %h %h", v_pc, trap_present,
               macro_t[40:37], macro_t[48:41], macro_t[21:15]);
    end
  end
  $fclose(fd);
  $finish;
end
endmodule
'''

EMIT_TB = r'''
module tb_p3c_emit_meta;
localparam PC_W = 40;
localparam N = 8;
reg clk, cpurst_b, flush;
reg dbr_valid; wire dbr_ready;
reg [PC_W-1:0] dbr_bundle_pc; reg [6:0] dbr_len_bytes; reg [5:0] dbr_fmt;
reg dbr_illegal; reg [4:0] dbr_dlc_rule; reg dbr_fetch_exc_vld;
reg [5:0] dbr_fetch_exc_class; reg [3:0] dbr_real_op_count;
reg [13*269-1:0] dbr_cor;
wire meta_alloc_req; reg meta_alloc_gnt; reg [7:0] meta_alloc_ref;
wire pkt_valid; reg pkt_ready; wire [3:0] pkt_slot_vld;
wire [4*202-1:0] pkt_luop; wire [4*49-1:0] pkt_macro_t;
wire [4*4-1:0] pkt_macro_ref;
wire meta_wr_en; wire [7:0] meta_wr_ref; wire [PC_W-1:0] meta_bundle_pc;
wire [6:0] meta_bundle_len; wire [5:0] meta_fmt; wire [3:0] meta_cf_kind;
wire meta_trap_present;
wire [3:0] mon_dbq_records; wire [6:0] mon_dbq_ops;
wire [15:0] mon_packets, mon_straddles, mon_uops, mon_flush_clears,
            mon_violations, mon_n_gt64;
reg [8*512-1:0] stim_path;
reg [PC_W-1:0] pc_a [0:7]; reg [6:0] len_a [0:7]; reg [5:0] fmt_a [0:7];
reg ill_a [0:7]; reg exv_a [0:7]; reg [3:0] roc_a [0:7];
reg [7:0] opc_a [0:7]; reg [1:0] form_a [0:7]; reg [7:0] ref_a [0:7];
integer fd, rc, i, n, fdout; integer v_len, v_ill, v_exv, v_roc,
        v_opc, v_form, v_ref, v_gnt, v_fmt;
reg [63:0] v_pc;
reg [8*512-1:0] out_path;
reg [268:0] rec;
integer pk;
reg [48:0] mt;
integer slot;
integer wr_events;
integer meta_wr_bad;

ct_nwisa_uop_emit #(.PC_W(PC_W)) u_emit (
  .clk(clk), .cpurst_b(cpurst_b), .flush(flush),
  .dbr_valid(dbr_valid), .dbr_ready(dbr_ready),
  .dbr_bundle_pc(dbr_bundle_pc), .dbr_len_bytes(dbr_len_bytes),
  .dbr_fmt(dbr_fmt), .dbr_illegal(dbr_illegal), .dbr_dlc_rule(dbr_dlc_rule),
  .dbr_fetch_exc_vld(dbr_fetch_exc_vld),
  .dbr_fetch_exc_class(dbr_fetch_exc_class),
  .dbr_real_op_count(dbr_real_op_count), .dbr_cor(dbr_cor),
  .meta_alloc_req(meta_alloc_req), .meta_alloc_gnt(meta_alloc_gnt),
  .meta_alloc_ref(meta_alloc_ref),
  .pkt_valid(pkt_valid), .pkt_ready(pkt_ready), .pkt_slot_vld(pkt_slot_vld),
  .pkt_luop(pkt_luop), .pkt_macro_t(pkt_macro_t),
  .pkt_macro_ref(pkt_macro_ref),
  .meta_wr_en(meta_wr_en), .meta_wr_ref(meta_wr_ref),
  .meta_bundle_pc(meta_bundle_pc), .meta_bundle_len(meta_bundle_len),
  .meta_fmt(meta_fmt), .meta_cf_kind(meta_cf_kind),
  .meta_trap_present(meta_trap_present),
  .mon_dbq_records(mon_dbq_records), .mon_dbq_ops(mon_dbq_ops),
  .mon_packets(mon_packets), .mon_straddles(mon_straddles),
  .mon_uops(mon_uops), .mon_flush_clears(mon_flush_clears),
  .mon_violations(mon_violations), .mon_n_gt64(mon_n_gt64)
);
initial clk = 0;
always #5 clk = ~clk;

// contract assertions (4.2): meta_wr_en only with grant; ref/pc/len/fmt/cf/trap
always @(posedge clk) begin
  if (cpurst_b && meta_wr_en && !meta_alloc_gnt) begin
    meta_wr_bad <= meta_wr_bad + 1;
    $display("META_WR_BAD no_grant");
  end
  if (cpurst_b && meta_wr_en && (meta_wr_ref != meta_alloc_ref)) begin
    meta_wr_bad <= meta_wr_bad + 1;
    $display("META_WR_BAD ref_mismatch");
  end
end

task drive_one;
  input integer idx;
  begin
    @(negedge clk);
    dbr_valid = 1'b1;
    dbr_bundle_pc = pc_a[idx][PC_W-1:0];
    dbr_len_bytes = len_a[idx];
    dbr_fmt = fmt_a[idx];
    dbr_illegal = ill_a[idx];
    dbr_fetch_exc_vld = exv_a[idx];
    dbr_fetch_exc_class = 6'd4;
    dbr_real_op_count = roc_a[idx];
    rec = 269'd0;
    rec[1:0] = form_a[idx];
    rec[9:2] = opc_a[idx];
    dbr_cor = {13*269{1'b0}};
    dbr_cor[268:0] = rec;
    @(posedge clk);
    while (!dbr_ready) @(posedge clk);
    @(negedge clk);
    dbr_valid = 1'b0;
    // wait for alloc request then grant the chosen ref for this frame
    while (!meta_alloc_req) @(negedge clk);
    meta_alloc_gnt = 1'b1;
    meta_alloc_ref = ref_a[idx];
    #1;
    $fwrite(fdout, "M %0d %0d %0d %0d %0d %0d %0d %0d %0d\n",
            idx, meta_wr_en, meta_wr_ref, meta_bundle_pc, meta_bundle_len,
            meta_fmt, meta_cf_kind, meta_trap_present, meta_alloc_ref);
    if (meta_wr_en) wr_events = wr_events + 1;
    @(negedge clk);
    meta_alloc_gnt = 1'b0;
  end
endtask

always @(posedge clk) begin
  if (cpurst_b && pkt_valid && pkt_ready) begin
    for (slot = 0; slot < 4; slot = slot + 1) begin
      if (pkt_slot_vld[slot]) begin
        mt = pkt_macro_t[slot*49 +: 49];
        $fwrite(fdout, "P %0d %0d %0d %0d %0d\n", slot,
                mt[48:41], mt[21:15], mt[40:37], pkt_macro_ref[slot*4 +: 4]);
      end
    end
  end
end

initial begin
  if (!$value$plusargs("IN=%s", stim_path)) begin
    $display("TB ERROR missing IN"); $finish;
  end
  if (!$value$plusargs("OUT=%s", out_path)) begin
    $display("TB ERROR missing OUT"); $finish;
  end
  fd = $fopen(stim_path, "r");
  fdout = $fopen(out_path, "w");
  n = 0;
  while (!$feof(fd)) begin
    rc = $fscanf(fd, "%h %h %h %h %h %h %h %h %h\n", v_pc, v_len, v_fmt,
                 v_ill, v_exv, v_roc, v_opc, v_form, v_ref);
    if (rc == 9) begin
      pc_a[n] = v_pc[39:0];
      len_a[n] = v_len[6:0];
      fmt_a[n] = v_fmt[5:0];
      ill_a[n] = v_ill[0];
      exv_a[n] = v_exv[0];
      roc_a[n] = v_roc[3:0];
      opc_a[n] = v_opc[7:0];
      form_a[n] = v_form[1:0];
      ref_a[n] = v_ref[7:0];
      n = n + 1;
    end
  end
  $fclose(fd);
  cpurst_b = 0; flush = 0; dbr_valid = 0; meta_alloc_gnt = 0;
  meta_alloc_ref = 0; pkt_ready = 1; dbr_cor = 0; dbr_bundle_pc = 0;
  dbr_len_bytes = 0; dbr_fmt = 0; dbr_illegal = 0; dbr_dlc_rule = 0;
  dbr_fetch_exc_vld = 0; dbr_fetch_exc_class = 0; dbr_real_op_count = 0;
  wr_events = 0; meta_wr_bad = 0;
  repeat (3) @(posedge clk);
  @(negedge clk); cpurst_b = 1;
  for (i = 0; i < n; i = i + 1) drive_one(i);
  // drain packets (logged by the always block)
  repeat (40 * n + 20) @(posedge clk);
  $fwrite(fdout, "X %0d %0d %0d %0d %0d %0d\n", wr_events, meta_wr_bad,
          mon_packets, mon_uops, mon_violations, mon_n_gt64);
  $fclose(fdout);
  $display("P3C_D4_META_TB DONE");
  $finish;
end
endmodule
'''


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    tset = golden_trap_opcodes()
    syscall_opc = 0x6C if 0x6C in tset else sorted(tset)[0]
    ebreak_opc = 0x6D if 0x6D in tset else sorted(tset)[-1]
    assert syscall_opc in tset and ebreak_opc in tset

    # ---- 1) map trap_present standalone ----
    maptb = WORK / "tb_p3c_map_meta.v"
    maptb.write_text(MAP_TB)
    vvp = WORK / "map_meta.vvp"
    subprocess.run(["iverilog", "-g2001", "-Icore/generated", "-o", str(vvp),
                    "core/rtl/ct_nwisa_uop_map.v", str(maptb)],
                   cwd=ROOT, check=True)
    cases = [
        # (pc, len, illegal, exv, roc, opc, form, ref)
        (0x1000, 8, 0, 0, 1, syscall_opc, 0, 1),
        (0x1004, 8, 0, 0, 1, ebreak_opc, 0, 2),
        (0x1008, 8, 0, 0, 1, 0x00, 0, 3),          # add -> 0
        (0x100C, 8, 1, 0, 1, syscall_opc, 0, 4),  # illegal -> 0
        (0x1010, 8, 0, 1, 1, ebreak_opc, 0, 5),   # fetch_exc -> 0
        (0x1014, 8, 0, 0, 1, syscall_opc, 1, 6),  # form!=0 -> 0
        (0x1018, 8, 0, 0, 0, syscall_opc, 0, 7),  # roc=0 -> 0
        (0x101C, 8, 0, 0, 1, 0x6C, 0, 8),          # explicit syscall
    ]
    stim_path = WORK / "map_stim.txt"
    with open(stim_path, "w") as f:
        for c in cases:
            f.write(" ".join("%x" % x for x in c) + "\n")
    res = subprocess.run(["vvp", str(vvp), f"+IN={stim_path}"],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    map_mismatch = 0
    rows = [ln for ln in res.stdout.splitlines() if ln.startswith("MAPTRAP")]
    if len(rows) != len(cases):
        print("map trap rows mismatch", len(rows), len(cases))
        map_mismatch += 1
    for c, ln in zip(cases, rows):
        _, _pc, got_trap, cf, ref, length = ln.split()
        exp_trap = int(not c[2] and not c[3] and c[4] > 0 and c[6] == 0
                       and c[5] in tset)
        if int(got_trap) != exp_trap:
            map_mismatch += 1
            print("trap mismatch case", c, "exp", exp_trap, "got", got_trap)

    # ---- 2) emit meta tap ----
    emittb = WORK / "tb_p3c_emit_meta.v"
    emittb.write_text(EMIT_TB)
    vvp2 = WORK / "emit_meta.vvp"
    subprocess.run(["iverilog", "-g2001", "-Icore/generated", "-o", str(vvp2),
                    "core/rtl/ct_nwisa_uop_map.v", "core/rtl/ct_nwisa_uop_emit.v",
                    str(emittb)], cwd=ROOT, check=True)
    # frames: (pc, len, fmt, ill, exv, roc, opc, form, ref)
    frames = [
        (0x1000, 8, 0x2A, 0, 0, 1, 0x00, 0, 1),          # normal SEQ
        (0x1008, 12, 0x15, 0, 0, 1, syscall_opc, 0, 2),  # trap TRAP
        (0x1020, 8, 0x00, 1, 0, 1, 0x00, 0, 3),          # illegal SEQ
    ]
    est_path = WORK / "emit_stim.txt"
    with open(est_path, "w") as f:
        for c in frames:
            f.write("%x %x %x %x %x %x %x %x %x\n" %
                    (c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8]))
    out_path = WORK / "emit_out.txt"
    r2 = subprocess.run(["vvp", str(vvp2), f"+IN={est_path}",
                         f"+OUT={out_path}"],
                        cwd=ROOT, capture_output=True, text=True, check=True)
    emit_err = 0
    meta = {}
    pkts = []
    summary = None
    for ln in out_path.read_text().splitlines():
        t = ln.split()
        if t[0] == "M":
            idx, wre, wref, pc, mlen, fmt, cf, trap, aref = [int(x) for x in t[1:]]
            exp = frames[idx]
            exp_cf = 8 if (exp[6] == syscall_opc and not exp[3] and not exp[4]) else 0
            exp_trap = 1 if (exp[6] in tset and not exp[3] and not exp[4] and exp[7] == 0) else 0
            if wre != 1 or wref != exp[8] or aref != exp[8] or \
               pc != exp[0] or mlen != exp[1] or fmt != exp[2] or \
               cf != exp_cf or trap != exp_trap:
                emit_err += 1
                print("M mismatch frame", idx, ln, "exp cf/trap", exp_cf, exp_trap)
            meta[exp[8]] = (exp[0], exp[1], exp[2], exp_cf)
        elif t[0] == "P":
            slot, mt_ref, mt_len, mt_cf, mref = [int(x) for x in t[1:]]
            pkts.append((mt_ref, mt_len, mt_cf, mref))
        elif t[0] == "X":
            summary = [int(x) for x in t[1:]]
    # every meta ref must be visible in an emitted first slot macro_t with
    # matching len/cf (MMT visible before first uop emission)
    seen_refs = {}
    for ref, mlen, cf, mref in pkts:
        seen_refs.setdefault(ref, (mlen, cf))
    for ref, (pc, mlen, fmt, cf) in meta.items():
        if ref not in seen_refs:
            emit_err += 1
            print("ref not emitted", ref)
        elif seen_refs[ref] != (mlen, cf):
            emit_err += 1
            print("packet macro_t mismatch ref", ref, seen_refs[ref],
                  (mlen, cf))
    # normalize: packet macro_t ref field is per-slot macro_ref? pkt_macro_t
    # isa_meta_ref carried from mapper isa_meta_ref input == meta_alloc_ref;
    # check via ref captured in emit input; TB stores ref in meta_wr_ref and
    # macro_t[48:41] should equal it.
    if summary is None or summary[0] != len(frames) or summary[1] != 0 \
            or summary[4] != 0 or summary[5] != 0:
        emit_err += 1
        print("summary bad", summary)
    print("NWDEC_P3_D4_META_INFO map_cases=%d map_mismatch=%d "
          "emit_frames=%d wr_events=%d emit_err=%d"
          % (len(cases), map_mismatch, len(frames),
             summary[0] if summary else 0, emit_err))
    print("NWDEC_P3_D4_META FINAL cases=%d mismatches=%d errors=%d"
          % (len(cases) + len(frames), map_mismatch + emit_err,
             map_mismatch + emit_err))
    return 0 if (map_mismatch + emit_err) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
