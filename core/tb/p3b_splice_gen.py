#!/usr/bin/env python3
"""P3-B lane: C910-IFU-model splice stimulus + expected BFI frame generator.

Generates (into --outdir):
  p3b_splice_mem.hex  : 8 KiB memory image (one hex byte per line, indexed by
                        addr[12:0]; base byte PC 0x80000000)
  p3b_splice_stim.vh  : Verilog task-call script embedded in tb_p3b_splice.v
  p3b_splice_expected.json : expected BFI frame stream + meta counters

The memory program is a set of NWISA bundles (header fmt + payload bytes).  The
expected BFI frames are computed independently in Python directly from the
program/memory and the directed case semantics (normal bundle frames, fetch
exception frames, DLC-01 special frames, misaligned redirect frames).  The
splice testbench drives a C910 IFU model that reproduces the vendor ifdp/ipdp
signal formats (way0/way1 splitting + way mux, halfword vpc, exception flags)
into ct_nwisa_ifu_tap and ct_nwisa_redirect_adapter -> ct_nwisa_bfi_wrap.

All generation is deterministic (no timestamp/random/abs path; LF).
"""
import argparse
import json
import os

PC_W = 40
PC_MASK = (1 << PC_W) - 1
VPC_MASK = (1 << (PC_W - 1)) - 1
MEM_SIZE = 8192
BOOT_PC = 0x80000000

FMT_LEN = {
    0: 8, 1: 12, 2: 12, 3: 16, 4: 16, 5: 16, 6: 16, 7: 32,
    8: 32, 9: 48, 10: 48, 11: 60, 12: 64, 13: 64, 14: 64, 15: 64,
}

EXC_NONE = 0
EXC_ACCESS = 1
EXC_PAGE = 2
EXC_MISALIGN = 3


def m_idx(addr):
    return addr & (MEM_SIZE - 1)


def pattern_byte(addr):
    i = m_idx(addr)
    return ((i & 0xFF) ^ ((i >> 8) & 0xFF) ^ 0x5A) & 0xFF


class Gen:
    def __init__(self):
        self.mem = bytearray(pattern_byte(a) for a in range(MEM_SIZE))
        self.actions = []
        self.frames = []
        self.stats = {
            "beats": 0, "normal_frames": 0, "exc_frames": 0,
            "dlc01_frames": 0, "misalign_frames": 0,
            "min_fetch_stall": 0,
        }

    # ---- memory helpers ----
    def put_header(self, pc, fmt):
        word = fmt & 0x3F
        for k in range(4):
            self.mem[m_idx(pc + k)] = (word >> (8 * k)) & 0xFF

    def place(self, pc, fmt):
        self.put_header(pc, fmt)
        return self.expected_normal(pc) if fmt <= 15 else None

    def read_header_word(self, pc):
        w = 0
        for k in range(4):
            w |= self.mem[m_idx(pc + k)] << (8 * k)
        return w

    def frame_bytes_int(self, pc, length):
        v = 0
        for k in range(length):
            v |= self.mem[m_idx(pc + k)] << (8 * k)
        return v

    def expected_normal(self, pc):
        """Descriptor for a normal (or DLC-01) frame at pc; data finalised later."""
        hdr = self.read_header_word(pc)
        fmt = hdr & 0x3F
        if fmt > 15:
            return {"pc": pc & PC_MASK, "len": 0, "evld": 0, "evec": 0,
                    "kind": "dlc01", "data": None}
        L = FMT_LEN[fmt]
        return {"pc": pc & PC_MASK, "len": L, "evld": 0, "evec": 0,
                "kind": "normal", "data": None}

    def expected_exc(self, pc, length, evec):
        return {"pc": pc & PC_MASK, "len": length, "evld": 1,
                "evec": evec, "kind": "exc", "data": None}

    def expected_misalign(self, pc):
        return {"pc": pc & PC_MASK, "len": 0, "evld": 1, "evec": 3,
                "kind": "misalign", "data": None}

    def emit_frame(self, desc):
        self.frames.append(desc)

    # ---- stimulus actions ----
    def flush(self, restart_pc):
        self.actions.append("    do_flush(40'h%010x);" % (restart_pc & PC_MASK))

    def redirect(self, src, pc):
        # src: 0=BJU, 1=RTU, 2=EXC
        self.actions.append("    do_redirect(%d, 40'h%010x);"
                            % (src, pc & PC_MASK))

    def redirect_multi(self, bv, bpc, rv, rpc, ev, epc):
        self.actions.append(
            "    do_redirect_multi(%d, 40'h%010x, %d, 40'h%010x, %d, 40'h%010x);"
            % (bv, bpc & PC_MASK, rv, rpc & PC_MASK, ev, epc & PC_MASK))

    def set_bfready(self, v):
        self.actions.append("    do_set_bfready(%d);" % v)

    def beat(self, pc, exc=EXC_NONE, way=1, bp=0, vpc=None):
        if vpc is None:
            vpc = (pc >> 1) & VPC_MASK
        self.actions.append("    do_beat(39'h%010x, %d, %d, %d);"
                            % (vpc, way, exc, bp))
        self.stats["beats"] += 1

    def beat_line(self, line_pc, exc=EXC_NONE, way=1, bp=0, vpc=None):
        # Beat for the 16B line containing line_pc; vpc defaults to line base.
        if vpc is None:
            vpc = (line_pc >> 1) & VPC_MASK
        self.beat(line_pc, exc=exc, way=way, bp=bp, vpc=vpc)

    def drain(self, n):
        self.actions.append("    do_drain(%d);" % n)


def build():
    g = Gen()
    # ---------------------------------------------------------------------
    # Program placement (headers). Payload bytes are the deterministic pattern.
    # ---------------------------------------------------------------------
    # Region 0: sequential program (line offsets 0/4/8/12 covered in sequence)
    seq_bundles = [
        (0x80000000, 0), (0x80000008, 0), (0x80000010, 1), (0x8000001C, 2),
        (0x80000028, 3), (0x80000038, 7), (0x80000058, 9), (0x80000088, 12),
        (0x800000C8, 0), (0x800000D0, 1), (0x800000DC, 3), (0x800000EC, 5),
        (0x800000FC, 0), (0x80000104, 1),
    ]
    for pc, fmt in seq_bundles:
        g.place(pc, fmt)

    # Region 1: redirect mid-line at 0x304 (offset 4), then 0x30C (12), 0x318 (8)
    g.place(0x80000304, 0)
    g.place(0x8000030C, 1)
    g.place(0x80000318, 0)

    # Region 2: exception-at-bundle-start line offsets 0/4/8/12 (line 0x600)
    g.place(0x80000600, 0)
    g.place(0x80000604, 0)
    g.place(0x80000608, 0)
    g.place(0x8000060C, 0)
    # mid-bundle faults: fmt7 (32B) spanning lines 0x700/0x710 and 0x740/0x750
    g.place(0x80000700, 7)
    g.place(0x80000740, 7)
    # cross-line offset12 bundle at 0x78C (header line 0x780, payload line 0x790)
    g.place(0x8000078C, 1)
    # DLC-01 header at 0xB00 (fmt 20 unassigned)
    g.put_header(0x80000B00, 20)

    # Region 3: redirect target offsets (RTU at 0x904 offset 4); explicit
    # trailing header at 0x90C makes the framer wait for the next line
    # instead of framing random payload bytes as DLC-01.
    g.place(0x80000904, 0)
    g.place(0x8000090C, 0)

    # Region 4: flush-only restart region 0xA80 (fmt0 len8 then fmt3 len16)
    g.place(0x80000A80, 0)
    g.place(0x80000A88, 3)
    g.place(0x80000A98, 12)

    # Region 5: stale-data region 0xC00 / 0xD00
    g.place(0x80000C00, 0)
    g.place(0x80000C08, 0)
    g.place(0x80000D00, 0)
    g.place(0x80000D08, 0)

    # Region 6: page-crossing region 0xFF0..0x1013 (cross 4KiB page at 0x1000)
    g.place(0x80000FF0, 0)
    g.place(0x80000FF8, 1)
    g.place(0x80001004, 3)
    g.place(0x80001014, 0)
    g.place(0x8000101C, 0)

    # ---------------------------------------------------------------------
    # Case 1: sequential stream from boot (line offsets 0/4/8/12, cross-line,
    # max 64B bundle, 60B fmt).  First beat carries the boot vpc (offset 0).
    # ---------------------------------------------------------------------
    line = 0x80000000
    while line <= 0x80000100:
        # alternate way select to exercise the ipdp way0_hit mux on every beat
        way = 1 if ((line >> 4) & 1) == 0 else 0
        g.beat_line(line, way=way)
        line += 0x10
    g.drain(4)
    for pc, _fmt in seq_bundles:
        g.emit_frame(g.expected_normal(pc))
        g.stats["normal_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 2: redirect (BJU) to mid-line 0x304 (offset4), then sequential
    # 0x30C (offset12, cross line), 0x318 (offset8).  way1 exercised.
    # ---------------------------------------------------------------------
    g.redirect(0, 0x80000304)
    g.beat_line(0x80000300, way=0, vpc=(0x80000304 >> 1))
    g.beat_line(0x80000310, way=1)
    g.drain(4)
    for pc in (0x80000304, 0x8000030C, 0x80000318):
        g.emit_frame(g.expected_normal(pc))
        g.stats["normal_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 3: exception beat at bundle start for line offsets 0/4/8/12.
    # Alternate access/page faults; verify clamp attaches to the exact bundle
    # PC (len=0) and the framer halts.
    # ---------------------------------------------------------------------
    exc_cases = [
        (0x80000600, EXC_ACCESS, 1, 1),
        (0x80000604, EXC_PAGE, 2, 0),
        (0x80000608, EXC_ACCESS, 1, 1),
        (0x8000060C, EXC_PAGE, 2, 0),
    ]
    for pc, exc, evec, way in exc_cases:
        g.redirect(0, pc)
        # one exception beat for the 16B line containing the bundle start
        g.beat_line(pc & ~0xF, exc=exc, way=way, vpc=(pc >> 1))
        g.drain(3)
        g.emit_frame(g.expected_exc(pc, 0, evec))
        g.stats["exc_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 4: mid-bundle exception (header known, payload line faults).
    # fmt7=32B at 0x700 (header line 0x700 valid, line 0x710 access fault)
    # and at 0x740 (line 0x750 page fault).
    # ---------------------------------------------------------------------
    for pc, fav, fexc, fevec in (
        (0x80000700, 0x80000710, EXC_ACCESS, 1),
        (0x80000740, 0x80000750, EXC_PAGE, 2),
    ):
        g.redirect(0, pc)
        g.beat_line(pc, way=1)
        g.beat_line(fav, exc=fexc, way=1)
        g.drain(3)
        g.emit_frame(g.expected_exc(pc, 32, fevec))
        g.stats["exc_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 5: cross-line bundle at offset 12 (0x78C, fmt1=12B): header in line
    # 0x780 word3, payload spills into line 0x790 which page-faults.
    # ---------------------------------------------------------------------
    g.redirect(0, 0x8000078C)
    g.beat_line(0x80000780, way=0, vpc=(0x8000078C >> 1))
    g.beat_line(0x80000790, exc=EXC_PAGE, way=1)
    g.drain(3)
    g.emit_frame(g.expected_exc(0x8000078C, 12, 2))
    g.stats["exc_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 6: redirect + stale exception beat behind next_pc -> dropped;
    # then normal line beat -> normal frame only (no stale leakage).
    # ---------------------------------------------------------------------
    g.redirect(0, 0x80000C00)
    # stale exception beat for the old line 0x700 (address below next_pc)
    g.beat_line(0x80000700, exc=EXC_ACCESS, way=1, vpc=(0x80000700 >> 1))
    g.drain(3)
    g.beat_line(0x80000C00, way=1, vpc=(0x80000C00 >> 1))
    g.drain(4)
    g.emit_frame(g.expected_normal(0x80000C00))
    g.emit_frame(g.expected_normal(0x80000C08))
    g.stats["normal_frames"] += 2

    # ---------------------------------------------------------------------
    # Case 7: stale normal beat behind next_pc dropped (no occupancy leak),
    # then normal beat at 0xD00 -> normal frame at 0xD00 only.
    # (0x100 aliases the 0xD00 ring index, so this also proves tag protection.)
    # ---------------------------------------------------------------------
    g.redirect(0, 0x80000D00)
    g.beat_line(0x80000100, way=1, vpc=(0x80000100 >> 1))
    g.drain(3)
    g.beat_line(0x80000D00, way=0, vpc=(0x80000D00 >> 1))
    g.drain(4)
    g.emit_frame(g.expected_normal(0x80000D00))
    g.emit_frame(g.expected_normal(0x80000D08))
    g.stats["normal_frames"] += 2

    # ---------------------------------------------------------------------
    # Case 8: page-crossing sequential bundles (0xFF0 len8, 0xFF8 len12 crosses
    # 4KiB page at 0x1000, 0x1004 len16).
    # ---------------------------------------------------------------------
    g.redirect(0, 0x80000FF0)
    g.beat_line(0x80000FF0, way=1, vpc=(0x80000FF0 >> 1))
    g.beat_line(0x80001000, way=0)
    g.beat_line(0x80001010, way=1)
    g.drain(4)
    for pc in (0x80000FF0, 0x80000FF8, 0x80001004, 0x80001014):
        g.emit_frame(g.expected_normal(pc))
        g.stats["normal_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 9: DLC-01 (header fmt unassigned) -> special frame len=0/evld=0,
    # data[31:0]=header, halt; then legal redirect recovers.
    # ---------------------------------------------------------------------
    g.redirect(0, 0x80000B00)
    g.beat_line(0x80000B00, way=1, vpc=(0x80000B00 >> 1))
    g.drain(3)
    g.emit_frame(g.expected_normal(0x80000B00))  # kind dlc01, len 0
    g.stats["dlc01_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 10: RTU legal redirect to offset 4 (0x904), normal frame.
    # Also BJU/RTU/EXC source priority: BJU wins over RTU and EXC; RTU wins
    # over EXC.
    # ---------------------------------------------------------------------
    g.redirect(1, 0x80000904)
    g.beat_line(0x80000900, way=1, vpc=(0x80000904 >> 1))
    g.drain(4)
    g.emit_frame(g.expected_normal(0x80000904))
    g.stats["normal_frames"] += 1

    # BJU priority: bju legal 0xA80 (fmt0 len8) vs rtu misaligned 0x902 vs
    # exc legal 0x904 -> BJU chosen, normal frame at 0xA80.
    g.redirect_multi(1, 0x80000A80, 1, 0x80000902, 1, 0x80000904)
    g.beat_line(0x80000A80, way=1, vpc=(0x80000A80 >> 1))
    g.drain(4)
    g.emit_frame(g.expected_normal(0x80000A80))
    g.stats["normal_frames"] += 1

    # RTU priority over EXC: rtu legal 0x904 vs exc misaligned 0x902 -> rtu.
    g.redirect_multi(0, 0x80000A80, 1, 0x80000904, 1, 0x80000902)
    g.beat_line(0x80000900, way=1, vpc=(0x80000904 >> 1))
    g.drain(4)
    g.emit_frame(g.expected_normal(0x80000904))
    g.stats["normal_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 11: misaligned redirects (pc[1:0] = 1, 2, 3) -> len=0
    # FETCH_MISALIGNED(3) frame at the redirect PC + halt.  vendor_redirect_vld
    # must be 0 for these (no odd halfword into vendor pcgen).
    # ---------------------------------------------------------------------
    for badpc in (0x80000901, 0x80000902, 0x80000903):
        g.redirect(0, badpc)
        g.drain(3)
        g.emit_frame(g.expected_misalign(badpc))
        g.stats["misalign_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 12: flush-only (no redirect) restart at 0xA80: fmt0 len8 at 0xA80
    # and fmt3 len16 at 0xA88; lines 0xA80 (words 0xA80..0xA8C) and 0xA90.
    # ---------------------------------------------------------------------
    g.flush(0x80000A80)
    g.beat_line(0x80000A80, way=1, vpc=(0x80000A80 >> 1))
    g.beat_line(0x80000A90, way=0)
    g.drain(4)
    for pc in (0x80000A80, 0x80000A88):
        g.emit_frame(g.expected_normal(pc))
        g.stats["normal_frames"] += 1

    # ---------------------------------------------------------------------
    # Case 13: backpressure stress on the full sequential program.
    # bf_ready=0 fills the 256B FAB (16 line beats), the 17th beat stalls
    # (fetch_ready=0) while fetch_valid stays high; auto-release after 3 stall
    # cycles drains frames and accepts the last beat.  BFI payload stability is
    # checked while bf_valid && !bf_ready.
    # ---------------------------------------------------------------------
    g.flush(0x80000000)
    g.set_bfready(0)
    line = 0x80000000
    for i in range(16):
        g.beat_line(line, way=(1 if i % 2 == 0 else 0))
        line += 0x10
    # 17th beat (line 0x100): expected to hit fetch_ready=0; bp=1 auto-releases
    g.beat_line(line, way=1, bp=1)
    g.set_bfready(1)
    g.drain(40)
    for pc, _fmt in seq_bundles:
        g.emit_frame(g.expected_normal(pc))
        g.stats["normal_frames"] += 1
    g.stats["min_fetch_stall"] = 1

    # ---------------------------------------------------------------------
    # Finalise expected frame data from the final memory image
    # ---------------------------------------------------------------------
    for fr in g.frames:
        if fr["kind"] == "normal":
            fr["data"] = "%0128x" % g.frame_bytes_int(fr["pc"], fr["len"])
        elif fr["kind"] == "dlc01":
            hdr = g.read_header_word(fr["pc"])
            fr["data"] = "%0128x" % hdr
        else:
            fr["data"] = None

    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    g = build()

    with open(os.path.join(args.outdir, "p3b_splice_mem.hex"), "w", newline="\n") as f:
        for b in g.mem:
            f.write("%02x\n" % b)

    with open(os.path.join(args.outdir, "p3b_splice_stim.vh"), "w", newline="\n") as f:
        f.write("// GENERATED FILE - do not edit. Generator: core/tb/p3b_splice_gen.py\n")
        f.write("// Deterministic directed stimulus for tb_p3b_splice.v.\n")
        f.write("task run_stimulus;\nbegin\n")
        for a in g.actions:
            f.write(a + "\n")
        f.write("end\nendtask\n")

    expected = {"schema": "p3b-splice-1", "pc_w": PC_W,
                "frames": g.frames, "stats": g.stats}
    with open(os.path.join(args.outdir, "p3b_splice_expected.json"), "w",
              newline="\n") as f:
        json.dump(expected, f, indent=1, sort_keys=True)
        f.write("\n")

    print("p3b_splice_gen: actions=%d frames=%d beats=%d" %
          (len(g.actions), len(g.frames), g.stats["beats"]))


if __name__ == "__main__":
    main()
