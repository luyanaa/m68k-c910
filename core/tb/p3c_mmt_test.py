#!/usr/bin/env python3
"""P3-C MMT unit RTL-vs-golden test (contract 3.2 / 11.1 item 1).

Compiles core/rtl/ct_nwisa_mmt.v with iverilog and drives directed +
seeded-random allocation/release/flush/write/read sequences against a Python
golden model implementing the frozen MMT schema, allocator policy, write-once
qualification, deterministic reads, flush atomic release and counters.
Prints NWDEC_P3_MMT FINAL.
"""
from __future__ import annotations

import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(os.environ.get("TMPDIR", "/tmp/opencode")) / "p3c_mmt"
MASK = (1 << 99) - 1


def pack_entry(pc, length, fmt, cf, trap):
    return ((trap & 1) << 97) | ((cf & 0xF) << 93) | ((fmt & 0x3F) << 71) \
        | ((length & 0x7F) << 64) | (pc & ((1 << 63) | ((1 << 63) - 1)))


class GoldenMMT:
    def __init__(self, depth=32, pc_w=40):
        self.depth = depth
        self.pc_w = pc_w
        self.allocated = set()
        self.mem = {}
        self.live = 0
        self.max_occ = 0
        self.mon_alloc = 0
        self.mon_rel = 0
        self.mon_full_bp = 0
        self.mon_flush_clears = 0
        self.mon_err = 0
        self.last_live_after_flush = 0

    def comb(self, st):
        """Combinational outputs before the clock edge, using current state."""
        (alloc_req, rel_en, rel_refs, wr_en, wr_ref, pc, mlen, fmt, cf, trap,
         rd_en, rd_refs, flush) = st
        rel_mask = set()
        rel_err = False
        seen = set()
        for i in range(3):
            if (rel_en >> i) & 1:
                r = rel_refs[i]
                if 1 <= r <= self.depth and r in self.allocated and r not in seen:
                    rel_mask.add(r)
                    seen.add(r)
                else:
                    rel_err = True
        free = [r for r in range(1, self.depth + 1)
                if (r not in self.allocated) or (r in rel_mask)]
        alloc_found = bool(free)
        alloc_ref = free[0] if alloc_found else 0
        alloc_gnt = 1 if (alloc_req and alloc_found and not flush) else 0
        alloc_fire = bool(alloc_req and alloc_gnt and not flush)
        wr_ok = bool(wr_en and not flush and 1 <= wr_ref <= self.depth
                     and alloc_fire and wr_ref == alloc_ref
                     and ((wr_ref not in self.allocated) or (wr_ref in rel_mask)))
        wr_fire = bool(wr_en and not flush and wr_ok)
        wr_err = bool(wr_en and not flush and not wr_ok)
        rd_ok = []
        rd_data = []
        for i in range(4):
            r = rd_refs[i]
            if 1 <= r <= self.depth and r in self.allocated:
                rd_ok.append(True)
                rd_data.append(self.mem.get(r, 0))
            else:
                rd_ok.append(False)
                rd_data.append(0)
        rd_err = any(((rd_en >> i) & 1) and not rd_ok[i] for i in range(4))
        return dict(rel_mask=rel_mask, rel_err=rel_err, free=free,
                    alloc_found=alloc_found, alloc_ref=alloc_ref,
                    alloc_gnt=alloc_gnt, alloc_fire=alloc_fire,
                    wr_ok=wr_ok, wr_fire=wr_fire, wr_err=wr_err,
                    rd_ok=rd_ok, rd_data=rd_data, rd_err=rd_err,
                    rel_count=len(rel_mask))

    def step(self, st):
        (alloc_req, rel_en, rel_refs, wr_en, wr_ref, pc, mlen, fmt, cf, trap,
         rd_en, rd_refs, flush) = st
        c = self.comb(st)
        out = (c["alloc_gnt"], c["alloc_ref"], c["rd_data"])
        if flush:
            if self.live != 0:
                self.mon_flush_clears += 1
            self.allocated = set()
            self.live = 0
            # RTL flush branch counts only rd errors
            self.mon_err += 1 if c["rd_err"] else 0
            self.last_live_after_flush = self.live
            post = (self.live, self.mon_err, self.mon_alloc, self.mon_rel,
                    self.mon_full_bp, self.mon_flush_clears, self.max_occ)
            return out, post
        # normal edge
        new_alloc = (self.allocated - c["rel_mask"]) | \
                    ({c["alloc_ref"]} if c["alloc_fire"] else set())
        self.allocated = new_alloc
        if c["wr_fire"]:
            self.mem[wr_ref] = pack_entry(pc, mlen, fmt, cf, trap) & MASK
        # rewrite before reuse for a ref that was released this cycle is ok
        self.live = self.live + (1 if c["alloc_fire"] else 0) - c["rel_count"]
        if c["alloc_fire"]:
            self.mon_alloc += 1
        self.mon_rel += c["rel_count"]
        if alloc_req and not c["alloc_found"]:
            self.mon_full_bp += 1
        if self.live > self.max_occ:
            self.max_occ = self.live
        self.mon_err += (1 if c["wr_err"] else 0) + \
                        (1 if c["rel_err"] else 0) + \
                        (1 if c["rd_err"] else 0)
        post = (self.live, self.mon_err, self.mon_alloc, self.mon_rel,
                self.mon_full_bp, self.mon_flush_clears, self.max_occ)
        return out, post


def build_stim(depth=32, pc_w=40):
    """Return list of state tuples."""
    rng = random.Random(20261231)
    S = []
    def mk(**kw):
        d = dict(alloc_req=0, rel_en=0, rel_refs=(0, 0, 0), wr_en=0,
                 wr_ref=0, pc=0, mlen=8, fmt=0, cf=0, trap=0, rd_en=0,
                 rd_refs=(0, 0, 0, 0), flush=0)
        d.update(kw)
        return (d["alloc_req"], d["rel_en"], d["rel_refs"], d["wr_en"],
                d["wr_ref"], d["pc"], d["mlen"], d["fmt"], d["cf"], d["trap"],
                d["rd_en"], d["rd_refs"], d["flush"])
    # directed: allocate+write, read back, release
    S.append(mk())
    S.append(mk(alloc_req=1, wr_en=1, wr_ref=1, pc=0x1_0000_0004,
                mlen=16, fmt=0x2A, cf=2, trap=1,
                rd_en=0))
    S.append(mk(rd_en=0xF, rd_refs=(1, 0, 2, 1)))
    S.append(mk(rel_en=1, rel_refs=(1, 0, 0), rd_en=1, rd_refs=(1, 0, 0, 0)))
    S.append(mk(rd_en=1, rd_refs=(1, 0, 0, 0)))
    # unallocated release + double free + write without alloc
    S.append(mk(rel_en=7, rel_refs=(1, 1, 255)))
    S.append(mk(wr_en=1, wr_ref=2, pc=0xFFFF0000))
    # write to allocated ref (rewrite) error: alloc 2+write, then write 2 again
    S.append(mk(alloc_req=1, wr_en=1, wr_ref=2, pc=0x12345, cf=3))
    S.append(mk(wr_en=1, wr_ref=2, pc=0x54321, cf=4))
    # flush with live refs (also alloc/write same cycle must be ignored)
    S.append(mk(flush=1, alloc_req=1, wr_en=1, wr_ref=3, pc=0x99,
                rd_en=1, rd_refs=(2, 0, 0, 0)))
    S.append(mk(rd_en=3, rd_refs=(2, 1, 0, 0)))
    # fill table to full (depth), then backpressure
    for r in range(1, depth + 1):
        S.append(mk(alloc_req=1, wr_en=1, wr_ref=r,
                    pc=(0x1000 + r * 4), mlen=8 + (r % 33), fmt=r & 0x3F,
                    cf=(r % 4), trap=(r & 1)))
    S.append(mk(alloc_req=1, wr_en=1, wr_ref=1, pc=0xDEAD))  # full bp
    S.append(mk(rd_en=0xF, rd_refs=(1, depth, 0, depth // 2)))
    # release 2 at once, same-cycle alloc reuse, release+alloc same ref
    S.append(mk(rel_en=3, rel_refs=(1, 2, 0), alloc_req=1, wr_en=1, wr_ref=1,
                pc=0x2000, cf=1, trap=0))
    S.append(mk(rel_en=1, rel_refs=(3, 0, 0), alloc_req=1, wr_en=1, wr_ref=3,
                pc=0x2004, cf=2, trap=0))
    # release invalid duplicate same cycle
    S.append(mk(rel_en=3, rel_refs=(4, 4, 0)))
    # ref 0 writes/reads/releases
    S.append(mk(alloc_req=1, wr_en=1, wr_ref=0, pc=0x1))
    S.append(mk(rel_en=1, rel_refs=(0, 0, 0), rd_en=0xF,
                rd_refs=(0, 0, 0, 0)))
    # flush clears full table
    S.append(mk(flush=1))
    S.append(mk(alloc_req=1, wr_en=1, wr_ref=depth, pc=0x3000, cf=5, trap=1))
    # P=40 high zero check & PC_W=64-ish values
    S.append(mk(alloc_req=1, wr_en=1, wr_ref=1,
                pc=(1 << pc_w) - 4, mlen=7, fmt=0x15, cf=9, trap=0))
    S.append(mk(rd_en=1, rd_refs=(1, 0, 0, 0)))
    # random stress
    for _ in range(1800):
        alloc_req = 1 if rng.random() < 0.55 else 0
        rel_en = 0
        rel_refs = [0, 0, 0]
        if rng.random() < 0.45:
            for i in range(3):
                if rng.random() < 0.5:
                    rel_en |= (1 << i)
                    rel_refs[i] = rng.randint(0, depth if rng.random() < 0.95
                                              else 255)
        wr_en = 1 if rng.random() < 0.5 else 0
        wr_ref = rng.choice([0, 1, 2, depth, rng.randint(1, depth),
                             rng.randint(1, depth)])
        pc = rng.randrange(0, 1 << pc_w) & ~3
        rd_en = rng.randint(0, 15) if rng.random() < 0.5 else 0
        rd_refs = [rng.choice([0, 1, depth, rng.randint(1, depth)])
                   for _ in range(4)]
        flush = 1 if rng.random() < 0.01 else 0
        if wr_en and alloc_req and rng.random() < 0.7:
            pass  # ref mismatch exercised randomly too
        S.append(mk(alloc_req=alloc_req, rel_en=rel_en,
                    rel_refs=tuple(rel_refs), wr_en=wr_en, wr_ref=wr_ref,
                    pc=pc, mlen=rng.randint(0, 127), fmt=rng.randrange(64),
                    cf=rng.randrange(10), trap=rng.randrange(2),
                    rd_en=rd_en, rd_refs=tuple(rd_refs), flush=flush))
    return S


TB = r'''
module tb_p3c_mmt;
parameter DEPTH = 32;
parameter PC_W = 40;
localparam N = 32;
reg clk, cpurst_b, flush;
reg alloc_req; wire alloc_gnt; wire [7:0] alloc_ref;
reg meta_wr_en; reg [7:0] meta_wr_ref; reg [PC_W-1:0] meta_bundle_pc;
reg [6:0] meta_bundle_len; reg [5:0] meta_fmt; reg [3:0] meta_cf_kind;
reg meta_trap_present;
reg [2:0] rel_en; reg [7:0] rel_ref0, rel_ref1, rel_ref2;
reg [3:0] rd_en; reg [7:0] rd_ref0, rd_ref1, rd_ref2, rd_ref3;
wire [98:0] rd_data0, rd_data1, rd_data2, rd_data3;
wire [31:0] mon_alloc, mon_rel, mon_full_bp, mon_flush_clears, mon_err;
wire [7:0] mon_max_occ, mon_live_count;
integer fd_in, fd_out, rc;
reg [8*512-1:0] stim_path, out_path;
reg [7:0] a_rr0, a_rr1, a_rr2;
reg [7:0] a_r0, a_r1, a_r2, a_r3;
integer v_alloc_req, v_rel_en, v_wr_en, v_wr_ref, v_len, v_fmt, v_cf;
integer v_trap, v_rd_en, v_flush;
reg [63:0] v_pc;

ct_nwisa_mmt #(.PC_W(PC_W), .MMT_DEPTH(DEPTH)) u_dut (
  .clk(clk), .cpurst_b(cpurst_b), .flush(flush),
  .alloc_req(alloc_req), .alloc_gnt(alloc_gnt), .alloc_ref(alloc_ref),
  .meta_wr_en(meta_wr_en), .meta_wr_ref(meta_wr_ref),
  .meta_bundle_pc(meta_bundle_pc), .meta_bundle_len(meta_bundle_len),
  .meta_fmt(meta_fmt), .meta_cf_kind(meta_cf_kind),
  .meta_trap_present(meta_trap_present),
  .rel_en(rel_en), .rel_ref0(rel_ref0), .rel_ref1(rel_ref1),
  .rel_ref2(rel_ref2),
  .rd_en(rd_en), .rd_ref0(rd_ref0), .rd_ref1(rd_ref1), .rd_ref2(rd_ref2),
  .rd_ref3(rd_ref3), .rd_data0(rd_data0), .rd_data1(rd_data1),
  .rd_data2(rd_data2), .rd_data3(rd_data3),
  .mon_alloc(mon_alloc), .mon_rel(mon_rel), .mon_full_bp(mon_full_bp),
  .mon_flush_clears(mon_flush_clears), .mon_err(mon_err),
  .mon_max_occ(mon_max_occ), .mon_live_count(mon_live_count)
);

initial clk = 0;
always #5 clk = ~clk;

initial begin
  if (!$value$plusargs("IN=%s", stim_path)) begin
    $display("TB ERROR missing IN"); $finish;
  end
  if (!$value$plusargs("OUT=%s", out_path)) begin
    $display("TB ERROR missing OUT"); $finish;
  end
  fd_in = $fopen(stim_path, "r");
  fd_out = $fopen(out_path, "w");
  cpurst_b = 0; flush = 0; alloc_req = 0; meta_wr_en = 0;
  meta_wr_ref = 0; meta_bundle_pc = 0; meta_bundle_len = 0; meta_fmt = 0;
  meta_cf_kind = 0; meta_trap_present = 0;
  rel_en = 0; rel_ref0 = 0; rel_ref1 = 0; rel_ref2 = 0;
  rd_en = 0; rd_ref0 = 0; rd_ref1 = 0; rd_ref2 = 0; rd_ref3 = 0;
  repeat (3) @(posedge clk);
  @(negedge clk); cpurst_b = 1;

  while (!$feof(fd_in)) begin
    rc = $fscanf(fd_in, "%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                 v_alloc_req, v_rel_en, a_rr0, a_rr1, a_rr2, v_wr_en,
                 v_wr_ref, v_pc, v_len, v_fmt, v_cf, v_trap, v_rd_en,
                 a_r0, a_r1, a_r2, a_r3, v_flush);
    if (rc == 18) begin
      alloc_req = v_alloc_req[0];
      rel_en = v_rel_en[2:0];
      rel_ref0 = a_rr0; rel_ref1 = a_rr1; rel_ref2 = a_rr2;
      meta_wr_en = v_wr_en[0];
      meta_wr_ref = v_wr_ref[7:0];
      meta_bundle_pc = v_pc[PC_W-1:0];
      meta_bundle_len = v_len[6:0];
      meta_fmt = v_fmt[5:0];
      meta_cf_kind = v_cf[3:0];
      meta_trap_present = v_trap[0];
      rd_en = v_rd_en[3:0];
      rd_ref0 = a_r0; rd_ref1 = a_r1; rd_ref2 = a_r2; rd_ref3 = a_r3;
      flush = v_flush[0];
      #1;
      $fwrite(fd_out, "C %0d %0d %h %h %h %h\n",
              alloc_gnt, alloc_ref, rd_data0, rd_data1, rd_data2, rd_data3);
      @(posedge clk); #1;
      $fwrite(fd_out, "R %0d %0d %0d %0d %0d %0d %0d %0d\n",
              mon_live_count, mon_err, mon_alloc, mon_rel, mon_full_bp,
              mon_flush_clears, mon_max_occ, 0);
      @(negedge clk);
    end
  end
  $fclose(fd_in); $fclose(fd_out);
  $display("P3C_MMT_TB DONE");
  $finish;
end
endmodule
'''


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    tb = WORK / "tb_p3c_mmt.v"
    tb.write_text(TB)
    vvp = WORK / "tb_p3c_mmt.vvp"
    subprocess.run(["iverilog", "-g2001", "-Icore/generated", "-o", str(vvp),
                    "core/rtl/ct_nwisa_mmt.v", str(tb)], cwd=ROOT, check=True)
    depth = 32
    pc_w = 40
    stim = build_stim(depth, pc_w)
    stim_path = WORK / "stim.txt"
    with open(stim_path, "w") as f:
        for st in stim:
            (alloc_req, rel_en, rel_refs, wr_en, wr_ref, pc, mlen, fmt, cf,
             trap, rd_en, rd_refs, flush) = st
            f.write("%x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x\n"
                    % (alloc_req, rel_en, rel_refs[0], rel_refs[1],
                       rel_refs[2], wr_en, wr_ref, pc, mlen, fmt, cf, trap,
                       rd_en, rd_refs[0], rd_refs[1], rd_refs[2], rd_refs[3],
                       flush))
    out_path = WORK / "rtl_out.txt"
    subprocess.run(["vvp", str(vvp), f"+IN={stim_path}", f"+OUT={out_path}"],
                   cwd=ROOT, check=True, capture_output=True)
    # golden compare
    g = GoldenMMT(depth, pc_w)
    mismatches = 0
    lines = out_path.read_text().splitlines()
    li = 0
    live_after_flush_max = 0
    for st in stim:
        comb_exp, post_exp = g.step(st)
        cline = lines[li].split(); li += 1
        rline = lines[li].split(); li += 1
        got_c = (int(cline[1], 10), int(cline[2], 10),
                 [int(x, 16) for x in cline[3:7]])
        exp_c = (comb_exp[0], comb_exp[1], comb_exp[2])
        if got_c != exp_c:
            mismatches += 1
            if mismatches <= 5:
                print("C mismatch", len([1 for _ in ()]),
                      "exp", exp_c[0], exp_c[1], [hex(x) for x in exp_c[2]],
                      "got", got_c[0], got_c[1], [hex(x) for x in got_c[2]])
        got_r = tuple(int(x, 10) for x in rline[1:9])
        exp_r = post_exp + (0,)
        if got_r != exp_r:
            mismatches += 1
            if mismatches <= 5:
                print("R mismatch exp", exp_r, "got", got_r)
        if st[12]:
            live_after_flush_max = max(live_after_flush_max, int(rline[1], 16))
    # extra lint parameterization check (32..255) only if verilator present
    lint = subprocess.run(
        ["verilator", "--lint-only", "-Wall", "-Wno-DECLFILENAME",
         "-Wno-MULTITOP", "-Icore/generated", "-GMMT_DEPTH=255", "-GPC_W=64",
         "--top-module", "ct_nwisa_mmt", "core/rtl/ct_nwisa_mmt.v"],
        cwd=ROOT, capture_output=True, text=True)
    if lint.returncode != 0:
        print(lint.stderr[-800:])
        mismatches += 1
    print("NK_D3" if False else
          "NWDEC_P3_MMT_INFO cycles=%d alloc=%d rel=%d full_bp=%d "
          "flush_clears=%d mon_err=%d live_after_flush=%d"
          % (len(stim), g.mon_alloc, g.mon_rel, g.mon_full_bp,
             g.mon_flush_clears, g.mon_err, live_after_flush_max))
    print("NWDEC_P3_MMT FINAL ops=%d alloc=%d rel=%d max_occ=%d full_bp=%d "
          "flush_clears=%d live_after_flush=%d errors=%d"
          % (len(stim), g.mon_alloc, g.mon_rel, g.max_occ, g.mon_full_bp,
             g.mon_flush_clears, live_after_flush_max, mismatches))
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
