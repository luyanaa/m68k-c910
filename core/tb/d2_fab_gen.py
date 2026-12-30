#!/usr/bin/env python3
"""D2 lane: Python golden framer model + directed/random stimulus generator.

Generates (into --outdir):
  d2_fab_stim.vh   : Verilog task-call sequence embedded in core/tb/tb_d2_fab.v
  d2_fab_expected.json : golden BFI frame stream + counters + scenario stats
  d2_fab_meta.json     : scenario/case-category description

The golden model implements NWISA-DECODER-CONTRACT.md §3.3/§3.4 at cycle level
over the canonical 128-bit fetch beat stream: FAB ring (64 words / 256 B),
header fmt -> length lookup from the frozen golden_decode_tables.json,
line-crossing splicing, fetch-exception markers, DLC-01 special frame + halt,
misaligned redirect, backpressure and flush/redirect.  It is intentionally
written independently from the RTL (Python) and its expected frame stream is
compared against the Verilog simulation output (d2_fab_check.py).

All generation is deterministic (fixed seed, fixed order, LF).
"""
import argparse
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JSON_PATH = os.path.join(ROOT, "core", "nwisa", "dec", "golden_decode_tables.json")
PC_W = 40
PC_MASK = (1 << PC_W) - 1
CAP_WORDS = 64
IDX_MASK = CAP_WORDS - 1
BOOT_PC = 0x80000000

with open(JSON_PATH, "r", encoding="utf-8") as _f:
    _TBL = json.load(_f)

# fmt -> (payload_slots, length_bytes, nwords) from the frozen golden JSON
FMT_INFO = {}
for _e in _TBL["formats"]:
    _s = _e["payload_slots"]
    FMT_INFO[_e["fmt"]] = (_s, 4 + 4 * _s, 1 + _s)
assert sorted(FMT_INFO.keys()) == list(range(16))

HALT_KINDS = {"dlc01", "exc_unknown", "exc_known", "misalign"}


def header_word(fmt, grp_mask=0, reserved=0):
    assert 0 <= fmt <= 63
    return (fmt & 0x3F) | ((grp_mask & 0x7FFF) << 6) | ((reserved & 0x7FF) << 21)


def bundle_bytes(fmt, rng, grp_mask=None, reserved=0):
    """Build one bundle's byte string: header word + random payload bytes."""
    slots, length, _ = FMT_INFO[fmt]
    if grp_mask is None:
        grp_mask = 0
    hdr = header_word(fmt, grp_mask, reserved)
    out = bytearray()
    out += hdr.to_bytes(4, "little")
    out += bytes(rng.randrange(256) for _ in range(length - 4))
    assert len(out) == length
    return bytes(out)


def put_bytes(mem, pc, data):
    for i, b in enumerate(data):
        mem[(pc + i) & PC_MASK] = b


def line_word(mem, line_addr, word_i):
    """Assemble 32-bit little-endian memory word at line_addr + 4*word_i."""
    base = (line_addr + 4 * word_i) & PC_MASK
    val = 0
    for k in range(4):
        val |= mem.get((base + k) & PC_MASK, 0) << (8 * k)
    return val


def line_data(mem, line_addr):
    val = 0
    for w in range(4):
        val |= line_word(mem, line_addr, w) << (32 * w)
    return val


def fmt_slot_len_from_header(hdr):
    fmt = hdr & 0x3F
    if fmt > 15:
        return None, None
    slots, length, nwords = FMT_INFO[fmt]
    return length, nwords


class GoldenModel:
    """Cycle-level golden model of FAB + framer (contract §3.3/§3.4)."""

    def __init__(self):
        self.vld = [False] * CAP_WORDS
        self.exc = [False] * CAP_WORDS
        self.tag = [0] * CAP_WORDS
        self.wdata = [0] * CAP_WORDS
        self.evec = [0] * CAP_WORDS
        self.next_pc = 0
        self.init_done = False
        self.halted = False
        self.frames = []
        self.fetch_stalls = 0
        self.bfi_stalls = 0

    # ---- FAB helpers ----
    def _slot(self, word_addr):
        return word_addr & IDX_MASK

    def _occ(self, word_addr):
        i = self._slot(word_addr)
        return self.vld[i] or self.exc[i]

    @staticmethod
    def _exc_k(wmask):
        for k in range(4):
            if not (wmask >> k) & 1:
                return k
        return 4

    def beat_params(self, addr, wmask, exc_vld):
        base = (addr >> 2) & (PC_MASK >> 2)
        k = self._exc_k(wmask)
        rd_wbase = self.next_pc >> 2  # stale-word lower bound (pre-edge next_pc)
        used = [base + i for i in range(4)
                if ((wmask >> i) & 1) and (base + i) >= rd_wbase]
        exc_waddr = base + k
        exc_ge = exc_waddr >= rd_wbase
        win_hit = (base <= rd_wbase < base + 4)
        exc_keep = exc_ge or win_hit
        eff = exc_waddr if exc_ge else rd_wbase
        if exc_vld and exc_keep:
            used.append(eff)
        return base, k, used, rd_wbase, exc_keep, eff

    def fetch_ready(self, addr, wmask, exc_vld, clear):
        if clear or (addr & 3) != 0:
            return False
        _, _, used, _, _, _ = self.beat_params(addr, wmask, exc_vld)
        return all(not self._occ(wa) for wa in used)

    # ---- framer combinational frame classification ----
    def _slot_lookup(self, word_addr):
        i = self._slot(word_addr)
        match = self.tag[i] == word_addr
        return (match and self.vld[i]), (match and self.exc[i]), self.evec[i]

    def compute_frame(self):
        if self.halted or not self.init_done:
            return None
        pc = self.next_pc
        if pc & 3:
            return {"kind": "misalign", "pc": pc, "len": 0,
                    "exc_vld": 1, "exc_vec": 3, "data": 0, "rel_words": 0}
        waddr = pc >> 2
        hv, he, hvec = self._slot_lookup(waddr)
        if hv:
            hdr = self.wdata[self._slot(waddr)]
            length, nwords = fmt_slot_len_from_header(hdr)
            if length is None:
                return {"kind": "dlc01", "pc": pc, "len": 0,
                        "exc_vld": 0, "exc_vec": 0,
                        "data": hdr, "rel_words": 1}
            for j in range(1, nwords):
                jv, je, jvec = self._slot_lookup(waddr + j)
                if jv:
                    continue
                if je:
                    return {"kind": "exc_known", "pc": pc, "len": length,
                            "exc_vld": 1, "exc_vec": jvec, "data": 0,
                            "rel_words": nwords}
                return None  # wait for the missing word
            # all words present -> normal frame
            data = 0
            for j in range(nwords):
                data |= self.wdata[self._slot(waddr + j)] << (32 * j)
            return {"kind": "normal", "pc": pc, "len": length,
                    "exc_vld": 0, "exc_vec": 0, "data": data,
                    "rel_words": nwords}
        if he:
            return {"kind": "exc_unknown", "pc": pc, "len": 0,
                    "exc_vld": 1, "exc_vec": hvec, "data": 0,
                    "rel_words": 1}
        return None

    def cycle(self, beat=None, bf_ready=1, flush=0, redirect=0,
              redirect_pc=0, restart_pc=0, boot_pc=BOOT_PC, scenario=""):
        clear = bool(flush or redirect)
        ready = False
        base = 0
        k = 0
        rd_wbase = self.next_pc >> 2
        exc_keep = False
        exc_eff = 0
        if beat is not None:
            ready = self.fetch_ready(beat["addr"], beat["wmask"],
                                     beat["exc_vld"], clear)
            base, k, _, rd_wbase, exc_keep, exc_eff = self.beat_params(
                beat["addr"], beat["wmask"], beat["exc_vld"])
        frame = self.compute_frame()
        bf_valid = (frame is not None) and (not clear)
        fire = bf_valid and bool(bf_ready)
        if bf_valid and not bf_ready:
            self.bfi_stalls += 1

        # --- monitor record (pre-edge handshake) ---
        if fire:
            rec = dict(frame)
            rec["scenario"] = scenario
            self.frames.append(rec)

        # --- FAB edge update ---
        if clear:
            self.vld = [False] * CAP_WORDS
            self.exc = [False] * CAP_WORDS
        else:
            if fire and frame["rel_words"] > 0:
                waddr = frame["pc"] >> 2
                for j in range(frame["rel_words"]):
                    i = self._slot(waddr + j)
                    if self.tag[i] == (waddr + j) & PC_MASK:
                        self.vld[i] = False
                        self.exc[i] = False
            if beat is not None and ready:
                for i in range(4):
                    wa = (base + i) & (PC_MASK >> 2)
                    if ((beat["wmask"] >> i) & 1) and wa >= rd_wbase:
                        s = self._slot(wa)
                        self.wdata[s] = (beat["data"] >> (32 * i)) & 0xFFFFFFFF
                        self.tag[s] = wa
                        self.vld[s] = True
                        self.exc[s] = False
                if beat["exc_vld"] and exc_keep:
                    wa = exc_eff & (PC_MASK >> 2)
                    s = self._slot(wa)
                    self.evec[s] = beat["exc_vec"] & 0x1F
                    self.tag[s] = wa
                    self.exc[s] = True
                    self.vld[s] = False

        # --- framer edge update ---
        if clear:
            self.next_pc = (redirect_pc if redirect else restart_pc) & PC_MASK
            self.init_done = True
            self.halted = False
        elif not self.init_done:
            self.next_pc = boot_pc & PC_MASK
            self.init_done = True
            self.halted = False
        elif fire:
            if frame["kind"] in HALT_KINDS:
                self.halted = True
            else:
                self.next_pc = (self.next_pc + frame["len"]) & PC_MASK
        return {"ready": ready, "fire": fire, "frame": frame}


# ---------------------------------------------------------------------------
# Scenario building helpers (actions are dicts; one dict per cycle/operation)
# ---------------------------------------------------------------------------
def act_beat(scenario, addr, data, wmask=0xF, exc_vld=0, exc_vec=0, ready=1):
    return {"op": "BEAT", "scenario": scenario, "addr": addr & PC_MASK,
            "data": data, "wmask": wmask & 0xF, "exc_vld": exc_vld,
            "exc_vec": exc_vec, "ready": ready}


def act_idle(scenario, n, ready=1):
    return [{"op": "IDLE", "scenario": scenario, "ready": ready}
            for _ in range(n)]


def act_flush(scenario, restart_pc, ready=1):
    return {"op": "FLUSH", "scenario": scenario,
            "restart_pc": restart_pc & PC_MASK, "ready": ready}


def act_redirect(scenario, pc, ready=1):
    return {"op": "REDIRECT", "scenario": scenario,
            "redirect_pc": pc & PC_MASK, "ready": ready}


def beats_for_range(mem, scenario, start_pc, end_pc, ready=1):
    """Line-oriented beats covering exactly the word range [start_pc, end_pc).

    The last line beat carries a partial word mask so no zero-padding word
    beyond the program is ever framed as a spurious fmt0 bundle.
    """
    actions = []
    line = start_pc & ~0xF
    while line < end_pc:
        wmask = 0
        for i in range(4):
            wa = line + 4 * i
            if wa >= (start_pc & ~3) and wa < end_pc:
                wmask |= 1 << i
        actions.append(act_beat(scenario, line, line_data(mem, line),
                                wmask, 0, 0, ready))
        line += 16
    return actions


def build_program(mem, scenario, start_pc, fmt_list, rng, grp_mask=0):
    """Write a sequential bundle program and return (end_pc, actions)."""
    pc = start_pc
    for fmt in fmt_list:
        b = bundle_bytes(fmt, rng, grp_mask=grp_mask)
        put_bytes(mem, pc, b)
        _, length, _ = FMT_INFO[fmt]
        pc += length
    beats = beats_for_range(mem, scenario, start_pc, pc)
    actions = list(beats)
    # one frame per cycle at most; drain all frames produced by these beats
    actions += act_idle(scenario, len(beats) + 4, 1)
    return pc, actions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)

    rng = random.Random(0xD2FAB2026)
    actions = []
    categories = {}  # scenario -> category label

    def add(scenario, category, acts):
        categories.setdefault(scenario, category)
        actions.extend(acts)

    # -----------------------------------------------------------------------
    # 1. boot_reset: first scenario runs straight from reset BOOT_PC (no flush)
    #    fmt0 + fmt0 + fmt1 back-to-back at line offset 0.
    # -----------------------------------------------------------------------
    sc = "boot_reset"
    mem = {}
    _, acts = build_program(mem, sc, BOOT_PC, [0, 0, 1], rng)
    add(sc, "boot_back_to_back_small", acts)

    # -----------------------------------------------------------------------
    # 2. fmt_all: every format 0..15 back-to-back (all length classes)
    # -----------------------------------------------------------------------
    sc = "fmt_all"
    base = 0x80001000
    mem = {}
    acts = [act_flush(sc, base)]
    _, acts2 = build_program(mem, sc, base, list(range(16)), rng)
    add(sc, "fmt_all_lengths", acts + acts2)

    # -----------------------------------------------------------------------
    # 3. small_back_to_back: 24 x fmt0 (8B) starting at line offset 4
    # -----------------------------------------------------------------------
    sc = "small_back_to_back"
    base = 0x80002004
    mem = {}
    acts = [act_flush(sc, base)]
    _, acts2 = build_program(mem, sc, base, [0] * 24, rng)
    add(sc, "small_back_to_back", acts + acts2)

    # -----------------------------------------------------------------------
    # 4. max_size: 64B bundles at various offsets
    # -----------------------------------------------------------------------
    sc = "max_size"
    base = 0x80003004
    mem = {}
    acts = [act_flush(sc, base)]
    acts2 = []
    pc = base
    for fmt in [12, 13, 14, 15, 12]:
        b = bundle_bytes(fmt, rng, grp_mask=rng.randrange(0x8000))
        put_bytes(mem, pc, b)
        _, length, _ = FMT_INFO[fmt]
        pc += length
    acts2 = beats_for_range(mem, sc, base, pc)
    acts2 += act_idle(sc, 4, 1)
    add(sc, "max_size_64B", acts + acts2)

    # -----------------------------------------------------------------------
    # 5. align_offsets: every fmt 0..15 at every line offset 0/4/8/12
    #    (one bundle per (fmt, offset); flush between cases)
    # -----------------------------------------------------------------------
    sc = "align_offsets"
    idx = 0
    acts_all = []
    for fmt in range(16):
        for off in (0, 4, 8, 12):
            case = "align_offsets.fmt%d.off%d" % (fmt, off)
            # keep distinct 128B-aligned regions so mem never overlaps
            base_pc = 0x80004000 + idx * 0x80 + off
            idx += 1
            mem = {}
            b = bundle_bytes(fmt, rng, grp_mask=rng.randrange(0x8000))
            put_bytes(mem, base_pc, b)
            _, length, _ = FMT_INFO[fmt]
            case_acts = [act_flush(sc, base_pc)]
            case_acts += beats_for_range(mem, sc, base_pc, base_pc + length)
            case_acts += act_idle(sc, 2, 1)
            add(sc, "align_offsets", case_acts)

    # -----------------------------------------------------------------------
    # 6. cross_page: bundles crossing a 4 KiB page boundary
    # -----------------------------------------------------------------------
    sc = "cross_page"
    cases = [
        (0x80004FF8, 3),   # 16B: offset 8 in line, crosses 0x80005000
        (0x80006FF4, 7),   # 32B: offset 4, crosses 0x80007000
        (0x80007FF0, 12),  # 64B: offset 0, crosses 0x80008000
        (0x80008FFC, 1),   # 12B: offset 12, crosses 0x80009000
    ]
    acts_cp = []
    for k, (pc0, fmt) in enumerate(cases):
        mem = {}
        b = bundle_bytes(fmt, rng, grp_mask=rng.randrange(0x8000))
        put_bytes(mem, pc0, b)
        _, length, _ = FMT_INFO[fmt]
        case_acts = [act_flush(sc, pc0)]
        case_acts += beats_for_range(mem, sc, pc0, pc0 + length)
        case_acts += act_idle(sc, 2, 1)
        acts_cp += case_acts
    add(sc, "cross_page", acts_cp)

    # -----------------------------------------------------------------------
    # 7. partial_mask: partial word masks and line-crossing with sparse masks
    # -----------------------------------------------------------------------
    sc = "partial_mask"
    acts_pm = []
    # 7a: fmt1 (12B) at offset 8: line0 words2,3 (wmask 1100) + line1 word0
    pc0 = 0x8000A008
    mem = {}
    b = bundle_bytes(1, rng, grp_mask=rng.randrange(0x8000))
    put_bytes(mem, pc0, b)
    acts_pm.append(act_flush(sc, pc0))
    acts_pm.append(act_beat(sc, 0x8000A000, line_data(mem, 0x8000A000),
                            0b1100, 0, 0, 1))
    acts_pm.append(act_beat(sc, 0x8000A010, line_data(mem, 0x8000A010),
                            0b0001, 0, 0, 1))
    acts_pm += act_idle(sc, 2, 1)
    # 7b: fmt0 (8B) at offset 4: words1,2 (wmask 0110) only
    pc0 = 0x8000A104
    mem = {}
    b = bundle_bytes(0, rng, grp_mask=rng.randrange(0x8000))
    put_bytes(mem, pc0, b)
    acts_pm.append(act_flush(sc, pc0))
    acts_pm.append(act_beat(sc, 0x8000A100, line_data(mem, 0x8000A100),
                            0b0110, 0, 0, 1))
    acts_pm += act_idle(sc, 2, 1)
    add(sc, "partial_mask", acts_pm)

    # -----------------------------------------------------------------------
    # 8. flush_mid_assembly: partial bundle flushed before completion
    # -----------------------------------------------------------------------
    sc = "flush_mid_assembly"
    mem = {}
    pc0 = 0x80010000
    b = bundle_bytes(7, rng)  # fmt7 32B, 2 lines
    put_bytes(mem, pc0, b)
    acts_fm = [act_flush(sc, pc0)]
    # fetch only first line (header + 3 payload words, bundle incomplete)
    acts_fm.append(act_beat(sc, 0x80010000, line_data(mem, 0x80010000),
                            0xF, 0, 0, 1))
    # flush mid-assembly to a new region with two small bundles
    new_base = 0x80010100
    mem2 = {}
    pc_end, acts2 = build_program(mem2, sc, new_base, [0, 1], rng)
    acts_fm.append(act_flush(sc, new_base))
    acts_fm += acts2
    add(sc, "flush_mid_assembly", acts_fm)

    # -----------------------------------------------------------------------
    # 9. flush_pending_frame: complete frame pending; BFI stall and flush
    #    while a frame is pending (flush priority over valid/ready)
    # -----------------------------------------------------------------------
    sc = "flush_pending_frame"
    acts_fp = []
    # 9a: complete fmt7 32B; last beat with bf_ready=0 so frame is pending at
    #     next cycle; then FLUSH with bf_ready=0 (flush must suppress frame).
    pc0 = 0x80011000
    mem = {}
    b = bundle_bytes(7, rng, grp_mask=rng.randrange(0x8000))
    put_bytes(mem, pc0, b)
    acts_fp.append(act_flush(sc, pc0))
    acts_fp.append(act_beat(sc, pc0, line_data(mem, pc0), 0xF, 0, 0, 1))
    acts_fp.append(act_beat(sc, pc0 + 16, line_data(mem, pc0 + 16),
                            0xF, 0, 0, 0))
    acts_fp.append(act_flush(sc, 0x80011100, ready=0))
    # fetch a small bundle at new region
    mem2 = {}
    _, acts2 = build_program(mem2, sc, 0x80011100, [0], rng)
    acts_fp += acts2
    # 9b: BFI backpressure stall: complete frame held for 3 cycles then taken
    pc0 = 0x80011200
    mem = {}
    b = bundle_bytes(5, rng, grp_mask=rng.randrange(0x8000))
    put_bytes(mem, pc0, b)
    acts_fp.append(act_flush(sc, pc0))
    acts_fp.append(act_beat(sc, pc0, line_data(mem, pc0), 0xF, 0, 0, 1))
    acts_fp += act_idle(sc, 3, 0)   # bf_ready=0: frame pending / stall
    acts_fp += act_idle(sc, 1, 1)   # accept frame
    acts_fp += act_idle(sc, 1, 1)
    add(sc, "flush_pending_frame_bfi_stall", acts_fp)

    # -----------------------------------------------------------------------
    # 10. backpressure_fab_full: fill 256B FAB with bf_ready=0; next beat
    #     must see fetch_ready=0 (stall) until ready releases frames.
    # -----------------------------------------------------------------------
    sc = "backpressure_fab_full"
    base = 0x80012000
    n_small = 36  # 36 x 8B = 288B = 18 lines -> > 64 words
    mem = {}
    acts_bp = [act_flush(sc, base)]
    pc = base
    for _ in range(n_small):
        b = bundle_bytes(0, rng, grp_mask=rng.randrange(0x8000))
        put_bytes(mem, pc, b)
        pc += 8
    lines = [base + 16 * i for i in range((pc - base + 15) // 16)]
    # first 16 beats with bf_ready=0 fill the 64-word ring exactly
    for i, la in enumerate(lines):
        rdy = 0 if i < 16 else 1
        acts_bp.append(act_beat(sc, la, line_data(mem, la),
                                0xF, 0, 0, rdy))
        if i == 15:
            # 17th beat was accepted with rdy=1 after stalling/releasing
            pass
    acts_bp += act_idle(sc, 80, 1)  # drain all frames
    add(sc, "backpressure_fab_full", acts_bp)

    # -----------------------------------------------------------------------
    # 11. dlc01_halt: fmt=16 and fmt=63 unassigned headers; halt + recovery
    # -----------------------------------------------------------------------
    sc = "dlc01_halt"
    acts_dl = []
    for k, (pc0, fmt_bad) in enumerate([(0x80020000, 16), (0x80020108, 63)]):
        mem = {}
        line = pc0 & ~0xF
        # fill the line with random bytes first, then place the bad header
        for i in range(16):
            mem[(line + i) & PC_MASK] = rng.randrange(256)
        hdr = header_word(fmt_bad, grp_mask=rng.randrange(0x8000),
                          reserved=rng.randrange(0x800))
        put_bytes(mem, pc0, hdr.to_bytes(4, "little"))
        acts_dl.append(act_flush(sc, pc0))
        line = pc0 & ~0xF
        acts_dl.append(act_beat(sc, line, line_data(mem, line), 0xF, 0, 0, 1))
        # extra beats after DLC-01 frame: producer halted -> no more frames
        acts_dl.append(act_beat(sc, line + 16, line_data(mem, line + 16),
                                0xF, 0, 0, 1))
        acts_dl += act_idle(sc, 2, 1)
        # recovery via flush to a valid fmt0 bundle
        rec_pc = 0x80020200 + k * 0x80
        mem2 = {}
        _, acts2 = build_program(mem2, sc, rec_pc, [0], rng)
        acts_dl.append(act_flush(sc, rec_pc))
        acts_dl += acts2
    add(sc, "dlc01_halt", acts_dl)

    # -----------------------------------------------------------------------
    # 12. fetch_exc: header-unknown, mid-bundle line-boundary, partial-mask
    #     mid-line, next-line k=4 marker, misaligned redirect; with recovery
    # -----------------------------------------------------------------------
    sc = "fetch_exc"
    acts_ex = []

    def recovery_block(sc, pc, fmt=0):
        memr = {}
        _, a = build_program(memr, sc, pc, [fmt], rng)
        return a

    # 12a: header unknown exc beat (wmask=0), vec 1 and vec 2
    for k, vec in enumerate([1, 2]):
        pc0 = 0x80021000 + k * 0x80 + 4
        line = pc0 & ~0xF
        acts_ex.append(act_flush(sc, pc0))
        acts_ex.append(act_beat(sc, line, 0, 0b0000, 1, vec, 1))
        acts_ex += act_idle(sc, 2, 1)
        rec = 0x80021100 + k * 0x80
        acts_ex.append(act_flush(sc, rec))
        acts_ex += recovery_block(sc, rec, 0)

    # 12b: header known, fault at next line boundary (fmt7 32B)
    pc0 = 0x80022000
    mem = {}
    put_bytes(mem, pc0, bundle_bytes(7, rng, grp_mask=rng.randrange(0x8000)))
    acts_ex.append(act_flush(sc, pc0))
    acts_ex.append(act_beat(sc, pc0, line_data(mem, pc0), 0xF, 0, 0, 1))
    acts_ex.append(act_beat(sc, pc0 + 16, 0, 0b0000, 1, 2, 1))
    acts_ex += act_idle(sc, 2, 1)
    acts_ex.append(act_flush(sc, 0x80022100))
    acts_ex += recovery_block(sc, 0x80022100, 0)

    # 12c: partial mask on header line: word0 valid, fault at word1 (fmt3 16B)
    pc0 = 0x80023000
    mem = {}
    put_bytes(mem, pc0, bundle_bytes(3, rng, grp_mask=rng.randrange(0x8000)))
    acts_ex.append(act_flush(sc, pc0))
    acts_ex.append(act_beat(sc, pc0, line_data(mem, pc0),
                            0b0001, 1, 1, 1))
    acts_ex += act_idle(sc, 2, 1)
    acts_ex.append(act_flush(sc, 0x80023100))
    acts_ex += recovery_block(sc, 0x80023100, 0)

    # 12d: k=4 exception marker at next line start inside a 64B bundle
    pc0 = 0x80024000
    mem = {}
    put_bytes(mem, pc0, bundle_bytes(12, rng, grp_mask=rng.randrange(0x8000)))
    acts_ex.append(act_flush(sc, pc0))
    acts_ex.append(act_beat(sc, pc0, line_data(mem, pc0), 0xF, 0, 0, 1))
    acts_ex.append(act_beat(sc, pc0 + 16, line_data(mem, pc0 + 16),
                            0xF, 0, 0, 1))
    # line2: wmask full but exc_vld=1 -> marker at word12 (next line word0)
    acts_ex.append(act_beat(sc, pc0 + 32, line_data(mem, pc0 + 32),
                            0xF, 1, 2, 1))
    acts_ex += act_idle(sc, 2, 1)
    acts_ex.append(act_flush(sc, 0x80024100))
    acts_ex += recovery_block(sc, 0x80024100, 0)

    # 12e: misaligned redirect -> len=0 FETCH_MISALIGNED halt, recover
    acts_ex.append(act_flush(sc, 0x80025000))
    acts_ex.append(act_redirect(sc, 0x80025002))
    acts_ex += act_idle(sc, 2, 1)
    acts_ex.append(act_flush(sc, 0x80025100))
    acts_ex += recovery_block(sc, 0x80025100, 0)
    add(sc, "fetch_exc_injection", acts_ex)

    # -----------------------------------------------------------------------
    # 13. redirect_mid_assembly: discard partial bundle, restart at new PC
    #     including redirect to line offset 8 and offset 4 (overlap reuse)
    # -----------------------------------------------------------------------
    sc = "redirect_mid_assembly"
    acts_rm = []
    # 13a: partial 64B fetched (2 lines), redirect to offset 8 elsewhere
    pc0 = 0x80030000
    mem = {}
    put_bytes(mem, pc0, bundle_bytes(12, rng))
    acts_rm.append(act_flush(sc, pc0))
    acts_rm.append(act_beat(sc, pc0, line_data(mem, pc0), 0xF, 0, 0, 1))
    acts_rm.append(act_beat(sc, pc0 + 16, line_data(mem, pc0 + 16),
                            0xF, 0, 0, 1))
    tgt = 0x80030108
    mem2 = {}
    put_bytes(mem2, tgt, bundle_bytes(0, rng, grp_mask=rng.randrange(0x8000)))
    acts_rm.append(act_redirect(sc, tgt))
    acts_rm.append(act_beat(sc, tgt & ~0xF, line_data(mem2, tgt & ~0xF),
                            0xF, 0, 0, 1))
    acts_rm += act_idle(sc, 2, 1)
    # 13b: redirect to offset 4 re-using an address region already fetched
    pc0 = 0x80031000
    mem = {}
    put_bytes(mem, pc0, bundle_bytes(7, rng))
    acts_rm.append(act_flush(sc, pc0))
    acts_rm.append(act_beat(sc, pc0, line_data(mem, pc0), 0xF, 0, 0, 1))
    tgt = 0x80031004
    mem2 = dict(mem)
    put_bytes(mem2, tgt, bundle_bytes(0, rng, grp_mask=rng.randrange(0x8000)))
    acts_rm.append(act_redirect(sc, tgt))
    # fmt0 at offset 4 occupies words 1..2 of the line only (mask 0110)
    acts_rm.append(act_beat(sc, tgt & ~0xF, line_data(mem2, tgt & ~0xF),
                            0b0110, 0, 0, 1))
    acts_rm += act_idle(sc, 2, 1)
    add(sc, "redirect_mid_assembly", acts_rm)

    # -----------------------------------------------------------------------
    # 14. random_stream: deterministic random program + random backpressure +
    #     mid-stream redirect + second random program.
    # -----------------------------------------------------------------------
    sc = "random_stream"
    acts_rs = []
    for seg in range(2):
        base = 0x80040000 + seg * 0x10000 + rng.randrange(0, 0x100) * 4
        n_bundles = 60 if seg == 0 else 35
        mem = {}
        pc = base
        for _ in range(n_bundles):
            fmt = rng.randrange(16)
            b = bundle_bytes(fmt, rng, grp_mask=rng.randrange(0x8000))
            put_bytes(mem, pc, b)
            pc += FMT_INFO[fmt][1]
        if seg == 0:
            acts_rs.append(act_flush(sc, base))
        else:
            acts_rs.append(act_redirect(sc, base))
        line = base & ~0xF
        while line < pc:
            rdy = 0 if rng.randrange(5) == 0 else 1
            wmask = 0
            for iw in range(4):
                wa = line + 4 * iw
                if wa >= (base & ~3) and wa < pc:
                    wmask |= 1 << iw
            acts_rs.append(act_beat(sc, line, line_data(mem, line),
                                    wmask, 0, 0, rdy))
            if rng.randrange(6) == 0:
                acts_rs += act_idle(sc, 1, 1)
            line += 16
        acts_rs += act_idle(sc, 80, 1)
    add(sc, "random_stream", acts_rs)

    # -----------------------------------------------------------------------
    # Golden model execution over the full action stream
    # -----------------------------------------------------------------------
    model = GoldenModel()
    # TB reset sequence: after cpurst_b deassert, one idle cycle initialises
    # next_pc from boot_pc (no frame).
    model.cycle(beat=None, bf_ready=1, flush=0, redirect=0,
                redirect_pc=0, restart_pc=BOOT_PC, boot_pc=BOOT_PC,
                scenario="reset_init")

    action_counts = {"redirects": 0, "flushes": 0}
    for a in actions:
        sc = a["scenario"]
        if a["op"] == "BEAT":
            guard = 0
            while True:
                guard += 1
                if guard > 1000:
                    raise RuntimeError("deadlock at beat %s scenario=%s" %
                                       (hex(a["addr"]), sc))
                info = model.cycle(
                    beat={"addr": a["addr"], "data": a["data"],
                          "wmask": a["wmask"], "exc_vld": a["exc_vld"],
                          "exc_vec": a["exc_vec"]},
                    bf_ready=a["ready"], flush=0, redirect=0,
                    redirect_pc=0, restart_pc=BOOT_PC, boot_pc=BOOT_PC,
                    scenario=sc)
                if info["ready"]:
                    break
                model.fetch_stalls += 1
        elif a["op"] == "IDLE":
            model.cycle(beat=None, bf_ready=a["ready"], flush=0, redirect=0,
                        redirect_pc=0, restart_pc=BOOT_PC, boot_pc=BOOT_PC,
                        scenario=sc)
        elif a["op"] == "FLUSH":
            action_counts["flushes"] += 1
            model.cycle(beat=None, bf_ready=a["ready"], flush=1, redirect=0,
                        redirect_pc=0, restart_pc=a["restart_pc"],
                        boot_pc=BOOT_PC, scenario=sc)
        elif a["op"] == "REDIRECT":
            action_counts["redirects"] += 1
            model.cycle(beat=None, bf_ready=a["ready"], flush=1, redirect=1,
                        redirect_pc=a["redirect_pc"],
                        restart_pc=BOOT_PC, boot_pc=BOOT_PC, scenario=sc)
        else:
            raise ValueError(a["op"])

    # -----------------------------------------------------------------------
    # Emit stimulus include
    # -----------------------------------------------------------------------
    stim = []
    stim.append("// GENERATED FILE - do not edit.  Generator: core/tb/d2_fab_gen.py")
    stim.append("// Deterministic directed + random stimulus for tb_d2_fab.v.")
    stim.append("task run_stimulus;")
    stim.append("begin")
    for a in actions:
        if a["op"] == "BEAT":
            stim.append("  do_beat(40'h%010x, 128'h%032x, 4'b%s, 1'b%d, 5'd%d, 1'b%d);" % (
                a["addr"], a["data"], format(a["wmask"], "04b"),
                a["exc_vld"], a["exc_vec"], a["ready"]))
        elif a["op"] == "IDLE":
            stim.append("  do_idle(1, 1'b%d);" % a["ready"])
        elif a["op"] == "FLUSH":
            stim.append("  do_flush(40'h%010x, 1'b%d);" % (
                a["restart_pc"], a["ready"]))
        elif a["op"] == "REDIRECT":
            stim.append("  do_redirect(40'h%010x, 1'b%d);" % (
                a["redirect_pc"], a["ready"]))
    stim.append("end")
    stim.append("endtask")
    stim.append("")
    with open(os.path.join(args.outdir, "d2_fab_stim.vh"), "w",
              encoding="utf-8", newline="\n") as f:
        f.write("\n".join(stim))

    # collapse consecutive IDLE actions only for display? keep as emitted.

    # -----------------------------------------------------------------------
    # Expected JSON + counters
    # -----------------------------------------------------------------------
    frames = []
    for fr in model.frames:
        frames.append({
            "scenario": fr["scenario"],
            "kind": fr["kind"],
            "pc": "%010x" % fr["pc"],
            "len": fr["len"],
            "exc_vld": fr["exc_vld"],
            "exc_vec": fr["exc_vec"],
            "data": "%0128x" % fr["data"],
        })

    def frame_crossline(fr):
        return fr["len"] > 0 and ((fr["pc"] & 0xF) + fr["len"] > 16)

    def frame_crosspage(fr):
        return fr["len"] > 0 and ((fr["pc"] & 0xFFF) + fr["len"] > 0x1000)

    crossline = sum(1 for f in model.frames if frame_crossline(f))
    crosspage = sum(1 for f in model.frames if frame_crosspage(f))
    dlc01 = sum(1 for f in model.frames if f["kind"] == "dlc01")
    fetch_exc = sum(1 for f in model.frames if f["exc_vld"])

    scenario_stats = {}
    for name in categories:
        fsc = [f for f in model.frames if f["scenario"] == name]
        scenario_stats[name] = {
            "category": categories[name],
            "frames": len(fsc),
            "crossline": sum(1 for f in fsc if frame_crossline(f)),
            "crosspage": sum(1 for f in fsc if frame_crosspage(f)),
            "dlc01_halt": sum(1 for f in fsc if f["kind"] == "dlc01"),
            "fetch_exc": sum(1 for f in fsc if f["exc_vld"]),
            "kinds": sorted(set(f["kind"] for f in fsc)),
        }

    expected = {
        "schema": "d2-fab-expected-1",
        "pc_w": PC_W,
        "boot_pc": "%010x" % BOOT_PC,
        "frames": frames,
        "counters": {
            "frames": len(frames),
            "crossline": crossline,
            "crosspage": crosspage,
            "redirects": action_counts["redirects"],
            "flushes": action_counts["flushes"],
            "fetch_stalls": model.fetch_stalls,
            "bfi_stalls": model.bfi_stalls,
            "stalled": model.fetch_stalls + model.bfi_stalls,
            "dlc01_halt": dlc01,
            "fetch_exc": fetch_exc,
        },
        "scenario_stats": scenario_stats,
        "action_counts": action_counts,
        "num_actions": len(actions),
    }
    with open(os.path.join(args.outdir, "d2_fab_expected.json"), "w",
              encoding="utf-8", newline="\n") as f:
        json.dump(expected, f, indent=1, sort_keys=True)
        f.write("\n")

    meta = {
        "schema": "d2-fab-meta-1",
        "seed": "0xD2FAB2026",
        "categories": categories,
        "scenarios": sorted(categories.keys()),
        "frame_kinds": sorted(set(f["kind"] for f in model.frames)),
        "num_actions": len(actions),
    }
    with open(os.path.join(args.outdir, "d2_fab_meta.json"), "w",
              encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, indent=1, sort_keys=True)
        f.write("\n")

    print("d2_fab_gen OK actions=%d frames=%d fetch_stalls=%d bfi_stalls=%d" %
          (len(actions), len(frames), model.fetch_stalls, model.bfi_stalls))
    return 0


if __name__ == "__main__":
    sys.exit(main())
