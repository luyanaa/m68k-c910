#!/usr/bin/env python3
"""P3-D golden models: pcfifo (§6) and BJU arm (§7.2) / fault tokens.

Pure Python reference models used by the lane TBs.  All arithmetic is exact
Python integers; no RTL constants are imported.  Deterministic.
"""
from __future__ import annotations

import random

PC_W = 40
PCF_DEPTH = 32
PCF_ID_W = 5
CHK_IDX_W = 25
STATIC_W = PC_W + 51
POP_W = 2 * PC_W + 55
MASK_PC = (1 << PC_W) - 1
MASK32 = 0xFFFFFFFF
MASK64 = (1 << 64) - 1

CF_NAMES = {"SEQ": 0, "COND_BR": 1, "JMP": 2, "CALL": 3, "RET": 4,
            "LOOP": 5, "DELAY_SLOT": 6, "ERET": 7, "TRAP": 8,
            "INDIRECT_BR": 9, "INDIRECT_CALL": 10}
CF_SEQ, CF_JMP, CF_CALL, CF_RET, CF_TRAP, CF_INDIRECT_BR = 0, 2, 3, 4, 8, 9
EXC_NONE, EXC_FETCH_ACCESS, EXC_FETCH_PAGE, EXC_FETCH_MISALIGNED = 0, 1, 2, 3


# ---------------------------------------------------------------------------
# pcfifo layout helpers
# ---------------------------------------------------------------------------
def pack_static(pc, blen, cf, gvld, gpred, bht, chk, ref):
    v = pc & MASK_PC
    v |= (blen & 0x7F) << PC_W
    v |= (cf & 0xF) << (PC_W + 7)
    v |= (1 if gvld else 0) << (PC_W + 11)
    v |= (gpred & 0x1F) << (PC_W + 12)
    v |= (1 if bht else 0) << (PC_W + 17)
    v |= (chk & ((1 << CHK_IDX_W) - 1)) << (PC_W + 18)
    v |= (ref & 0xFF) << (PC_W + 43)
    return v


def unpack_static(v):
    return {
        "pc": v & MASK_PC,
        "len": (v >> PC_W) & 0x7F,
        "cf": (v >> (PC_W + 7)) & 0xF,
        "gvld": (v >> (PC_W + 11)) & 1,
        "gpred": (v >> (PC_W + 12)) & 0x1F,
        "bht": (v >> (PC_W + 17)) & 1,
        "chk": (v >> (PC_W + 18)) & ((1 << CHK_IDX_W) - 1),
        "ref": (v >> (PC_W + 43)) & 0xFF,
    }


def pack_pop(rec_flush, rec_cmplt, rec_vld, next_pc, taken, st):
    """Literal §6.2 concatenation: {state 3b, next_pc, taken, static MSB
    first (bundle_pc ... macro_ref)}.  st is an unpack_static dict."""
    v = 0
    v |= (st["ref"] & 0xFF)
    v |= (st["chk"] & ((1 << CHK_IDX_W) - 1)) << 8
    v |= (st["bht"] & 1) << 33
    v |= (st["gpred"] & 0x1F) << 34
    v |= (st["gvld"] & 1) << 39
    v |= (st["cf"] & 0xF) << 40
    v |= (st["len"] & 0x7F) << 44
    v |= (st["pc"] & MASK_PC) << 51
    v |= (taken & 1) << (PC_W + 51)
    v |= (next_pc & MASK_PC) << (PC_W + 52)
    v |= (rec_vld & 1) << (2 * PC_W + 52)
    v |= (rec_cmplt & 1) << (2 * PC_W + 53)
    v |= (rec_flush & 1) << (2 * PC_W + 54)
    return v


# ---------------------------------------------------------------------------
# pcfifo golden model
# ---------------------------------------------------------------------------
class PcfifoGolden:
    def __init__(self):
        self.reset()

    def reset(self):
        self.valid = [False] * PCF_DEPTH
        self.cmplt = [False] * PCF_DEPTH
        self.st = [None] * PCF_DEPTH       # static dict
        self.next_pc = [0] * PCF_DEPTH
        self.taken = [0] * PCF_DEPTH
        self.mon_bundle_pc = 0
        self.mon_cmplt_gvld = 0
        # counters
        self.creates = 0
        self.pops = 0
        self.reads = 0
        self.max_occ = 0
        self.full_bp = 0
        self.flush_clears = 0
        self.create_gated = 0
        self.special_reads = 0

    def _static_pack_idx(self, i):
        s = self.st[i]
        return pack_static(s["pc"], s["len"], s["cf"], s["gvld"],
                           s["gpred"], s["bht"], s["chk"], s["ref"])

    def step(self, inp):
        """Compute pre-edge combinational outputs, then update state.
        inp keys: flush, create_vld, create_data(list of 2 packed static),
        bju_rd_en, bju_rd_idx, special_rd_en, special_rd_idx, cmplt_vld,
        cmplt_idx, cmplt_next_pc, cmplt_taken, pop_vld, pop_idx(list 3).
        Returns output dict matching TB observation fields."""
        flush = 1 if inp["flush"] else 0
        cv = inp["create_vld"] & 3
        cd = inp["create_data"]
        pop_vld = inp["pop_vld"] & 7
        pop_idx = inp["pop_idx"]
        out = {}

        # ---- pop decode (lowest slot wins duplicates) ----
        show = [False, False, False]
        acc = [False, False, False]
        seen = set()
        for k in range(3):
            idx = pop_idx[k] & ((1 << PCF_ID_W) - 1)
            if ((pop_vld >> k) & 1) and self.valid[idx] and idx not in seen:
                show[k] = True
                seen.add(idx)
                acc[k] = not flush
        pop_pop_vld = sum((1 << k) for k in range(3) if acc[k])
        pop_data = []
        for k in range(3):
            if show[k]:
                idx = pop_idx[k] & ((1 << PCF_ID_W) - 1)
                rec_flush = 1 if flush else 0
                pop_data.append(pack_pop(rec_flush, int(self.cmplt[idx]),
                                         1, self.next_pc[idx],
                                         self.taken[idx], self.st[idx]))
            else:
                pop_data.append(0)

        # ---- create allocation ----
        freed = 0
        for k in range(3):
            if acc[k]:
                freed |= (1 << (pop_idx[k] & ((1 << PCF_ID_W) - 1)))
        avail = 0
        for i in range(PCF_DEPTH):
            if (not self.valid[i]) or ((freed >> i) & 1):
                avail |= (1 << i)

        def lowest(mask):
            if mask == 0:
                return None
            for i in range(PCF_DEPTH):
                if (mask >> i) & 1:
                    return i
            return None

        idx0 = lowest(avail)
        found0 = idx0 is not None
        avail_after0 = avail & ~(1 << idx0) if found0 else avail
        ready0 = int(bool(not flush and found0))
        acc0 = int(bool((cv & 1) and ready0))
        if acc0:
            ready1 = int(bool(not flush and avail_after0 != 0))
        else:
            ready1 = int(bool(not flush and found0))
        acc1 = int(bool(((cv >> 1) & 1) and ready1))
        if acc0:
            idx1 = lowest(avail_after0)
        else:
            idx1 = idx0
        create_ready = ready0 | (ready1 << 1)
        create_idx_vld = acc0 | (acc1 << 1)
        create_idx = 0
        if acc0:
            create_idx |= idx0
        if acc1:
            create_idx |= idx1 << PCF_ID_W

        # ---- reads ----
        bidx = inp["bju_rd_idx"] & ((1 << PCF_ID_W) - 1)
        bju_vld = int(bool(inp["bju_rd_en"] and self.valid[bidx]))
        bju_data = self._static_pack_idx(bidx) if bju_vld else 0
        bju_cmplt = int(bool(bju_vld and self.cmplt[bidx]))
        sidx = inp["special_rd_idx"] & ((1 << PCF_ID_W) - 1)
        sp_vld = int(bool(inp["special_rd_en"] and self.valid[sidx]))
        sp_data = self._static_pack_idx(sidx) if sp_vld else 0
        sp_cmplt = int(bool(sp_vld and self.cmplt[sidx]))

        full = int(all(self.valid))

        out.update({
            "create_ready": create_ready,
            "create_idx": create_idx,
            "create_idx_vld": create_idx_vld,
            "bju_rd_vld": bju_vld,
            "bju_rd_data": bju_data,
            "bju_rd_cmplt": bju_cmplt,
            "special_rd_vld": sp_vld,
            "special_rd_data": sp_data,
            "special_rd_cmplt": sp_cmplt,
            "pop_pop_vld": pop_pop_vld,
            "pop_data": pop_data,
            "full": full,
            "mon_bundle_pc": self.mon_bundle_pc,
            "mon_cmplt_guard_pred_vld": self.mon_cmplt_gvld,
        })

        # ---- counters ----
        self.creates += acc0 + acc1
        self.pops += sum(acc)
        self.reads += bju_vld
        self.special_reads += sp_vld
        occ = sum(self.valid)
        if occ > self.max_occ:
            self.max_occ = occ
        if cv and not create_ready:
            self.full_bp += 1
        if cv & ~create_ready & 3:
            self.create_gated += 1
        if flush and occ > 0:
            self.flush_clears += 1

        # ---- next state ----
        if flush:
            self.valid = [False] * PCF_DEPTH
            self.cmplt = [False] * PCF_DEPTH
            self.st = [None] * PCF_DEPTH
            self.next_pc = [0] * PCF_DEPTH
            self.taken = [0] * PCF_DEPTH
        else:
            popped = set()
            for k in range(3):
                if acc[k]:
                    popped.add(pop_idx[k] & ((1 << PCF_ID_W) - 1))
            created = set()
            if acc0:
                created.add(idx0)
            if acc1:
                created.add(idx1)
            cidx = inp["cmplt_idx"] & ((1 << PCF_ID_W) - 1)
            cmplt_apply = bool(inp["cmplt_vld"] and self.valid[cidx] and
                               cidx not in popped and cidx not in created)
            if cmplt_apply:
                self.next_pc[cidx] = inp["cmplt_next_pc"] & MASK_PC
                self.taken[cidx] = 1 if inp["cmplt_taken"] else 0
                self.cmplt[cidx] = True
            for i in popped:
                self.valid[i] = False
                self.cmplt[i] = False
                self.st[i] = None
                self.next_pc[i] = 0
                self.taken[i] = 0
            if acc0:
                self._write_create(idx0, cd[0])
            if acc1:
                self._write_create(idx1, cd[1])

        # monitor registers update from pre-edge conditions (matches RTL)
        if bju_vld:
            self.mon_bundle_pc = self._pre_pc(bidx, out)
        # Need pre-edge entry pc for monitor; capture before state update.
        # We recompute using output bju_rd_data (static record) which is
        # pre-edge.
        if bju_vld:
            self.mon_bundle_pc = unpack_static(bju_data)["pc"]
        if inp["cmplt_vld"] and not flush:
            cidx = inp["cmplt_idx"] & ((1 << PCF_ID_W) - 1)
            popped = set()
            for k in range(3):
                if acc[k]:
                    popped.add(pop_idx[k] & ((1 << PCF_ID_W) - 1))
            created = set()
            if acc0:
                created.add(idx0)
            if acc1:
                created.add(idx1)
            # guard_vld from pre-edge entry; captured via output? state may
            # already be updated; only cmplt_applied entries unchanged by pop
            # or create, so self.st[cidx] is still the pre-edge static entry
            if (cidx not in popped) and (cidx not in created) and \
               self.st[cidx] is not None:
                self.mon_cmplt_gvld = self.st[cidx]["gvld"]
            else:
                # entry may have been popped/created; pre-edge lookup:
                pass
        return out

    def _pre_pc(self, idx, out):
        return unpack_static(out["bju_rd_data"])["pc"]

    def _write_create(self, idx, rec):
        s = unpack_static(rec)
        self.st[idx] = s
        self.valid[idx] = True
        self.cmplt[idx] = False
        self.next_pc[idx] = 0
        self.taken[idx] = 0


def make_random_static(rng, pc=None, cf=None):
    if pc is None:
        pc = (rng.getrandbits(PC_W) & ~0x3) & MASK_PC
    if cf is None:
        cf = rng.choice([CF_SEQ, CF_JMP, CF_CALL, CF_RET, CF_TRAP,
                         CF_INDIRECT_BR])
    return pack_static(
        pc=pc,
        blen=rng.randint(8, 64),
        cf=cf,
        gvld=rng.randint(0, 1),
        gpred=rng.randint(1, 31) if rng.randint(0, 1) else 0,
        bht=rng.randint(0, 1),
        chk=rng.getrandbits(CHK_IDX_W),
        ref=rng.randint(1, 255))


# ---------------------------------------------------------------------------
# BJU arm / fault token golden model
# ---------------------------------------------------------------------------
def sext(val, bits):
    sign = 1 << (bits - 1)
    return (val & (sign - 1)) - (val & sign)


def pack_biq(ref=1, cf=0, imm=0, src0_vld=0, src0_idx=0, src0_class=0,
             dst_vld=0, dst_idx=0, dst_class=0, gvld=0, gpred=0,
             pred_hint=0, blen=8):
    v = 0
    v |= (ref & 0xFF)
    v |= (cf & 0xF) << 8
    v |= (imm & MASK32) << 12
    v |= ((src0_vld & 1) << 10 | (src0_idx & 0x3F) << 4 | (src0_class & 0xF)) << 44
    v |= ((dst_vld & 1) << 10 | (dst_idx & 0x3F) << 4 | (dst_class & 0xF)) << 55
    v |= (gvld & 1) << 66
    v |= (gpred & 0x1F) << 67
    v |= (pred_hint & 0x3) << 72
    # §7.1 typo note: 7-bit bundle_len fits [80:74] (bit 73=pred_hint[1])
    v |= (blen & 0x7F) << 74
    return v


def unpack_biq(v):
    src0 = (v >> 44) & 0x7FF
    dst = (v >> 55) & 0x7FF
    phint = (v >> 72) & 0x3
    return {
        "ref": v & 0xFF,
        "cf": (v >> 8) & 0xF,
        "imm": (v >> 12) & MASK32,
        "src0_vld": (src0 >> 10) & 1,
        "src0_idx": (src0 >> 4) & 0x3F,
        "src0_class": src0 & 0xF,
        "dst_vld": (dst >> 10) & 1,
        "dst_idx": (dst >> 4) & 0x3F,
        "dst_class": dst & 0xF,
        "dst_desc": dst,
        "gvld": (v >> 66) & 1,
        "gpred": (v >> 67) & 0x1F,
        "pred_hint": phint,
        "blen": (v >> 74) & 0x7F,
    }


def canon_legal_indirect(src0, target_pc, mode=0):
    if PC_W >= 64:
        return True
    hi = src0 >> PC_W
    hi_bits = 64 - PC_W
    hi_all_zero = (hi == 0)
    hi_all_one = (hi == ((1 << hi_bits) - 1))
    top = (target_pc >> (PC_W - 1)) & 1
    if mode == 0:
        return hi_all_zero or (hi_all_one and top == 1)
    return (hi_all_one and top == 1) or (hi_all_zero and top == 0)


def bju_golden(biq_v, pcf_static_v, src0_value, mmu_en, guard_taken_i,
               trap_present_i, valid_i, pcfifo_id_i, canon_mode=0):
    """Golden for ct_nwisa_bju_arm.  Returns dict of all outputs."""
    b = unpack_biq(biq_v)
    p = unpack_static(pcf_static_v)
    pc = p["pc"]
    blen = p["len"]
    cf = p["cf"]
    src0 = src0_value & MASK64

    jmp_call = b["cf"] in (CF_JMP, CF_CALL)
    ret_ind = b["cf"] in (CF_RET, CF_INDIRECT_BR)
    is_direct = jmp_call and not b["src0_vld"]
    is_indirect = ret_ind or (jmp_call and bool(b["src0_vld"]))
    is_cf = is_direct or is_indirect

    # direct
    offset = sext(b["imm"] & MASK32, 32)
    direct_full = pc + offset  # exact integer
    direct_target = direct_full & MASK_PC
    direct_ovf = not (0 <= direct_full <= MASK_PC)
    direct_raw64 = (pc + offset) & MASK64
    # indirect
    indirect_target = src0 & MASK_PC
    # fallthrough
    fallthrough = (pc + blen) & MASK_PC

    if is_direct:
        target = direct_target
        tgt_raw = direct_raw64
        range_viol = 1 if direct_ovf else 0
        canon_viol = 0
    elif is_indirect:
        target = indirect_target
        tgt_raw = src0
        hi = (src0 >> PC_W) if PC_W < 64 else 0
        range_viol = 1 if hi != 0 else 0
        canon_viol = 0 if canon_legal_indirect(src0, indirect_target,
                                               canon_mode) else 1
    else:
        target = fallthrough
        tgt_raw = fallthrough
        range_viol = 0
        canon_viol = 0

    # tgt_hi: high bits [63:PC_W] in place, low bits zero
    tgt_hi = (tgt_raw & MASK64) & ~((1 << PC_W) - 1) if PC_W < 64 else 0

    taken = (1 if guard_taken_i else 0) if is_cf else 0
    next_pc = target if taken else fallthrough
    misaligned = 1 if (target & 0x3) != 0 else 0
    ok = 0 if (misaligned or range_viol or canon_viol) else 1
    if misaligned:
        exc = EXC_FETCH_MISALIGNED
    elif range_viol or canon_viol:
        exc = EXC_FETCH_PAGE if mmu_en else EXC_FETCH_ACCESS
    else:
        exc = EXC_NONE

    link_vld = 1 if cf == CF_CALL else 0
    link_value = fallthrough
    link_dst = 0
    if link_vld:
        if b["dst_vld"]:
            link_dst = b["dst_desc"]
        else:
            link_dst = (1 << 10) | (31 << 4) | 0
    link_we = 1 if (link_vld and guard_taken_i) else 0

    return {
        "bundle_pc": pc,
        "bundle_len": blen,
        "next_bundle_pc": next_pc,
        "taken": taken,
        "cf_kind": cf,
        "trap_present": 1 if trap_present_i else 0,
        "guard_vld": p["gvld"],
        "guard_pred": p["gpred"],
        "bht_pred": p["bht"],
        "chk_idx": p["chk"],
        "macro_ref": p["ref"],
        "isa_meta_ref": b["ref"],
        "biq_src0_desc": ((b["src0_vld"] << 10) |
                          (b["src0_idx"] << 4) | b["src0_class"]),
        "mon_view_consistent": 1 if (
            b["blen"] == blen and b["cf"] == cf and b["gvld"] == p["gvld"] and
            b["gpred"] == p["gpred"] and b["pred_hint"] == p["bht"] and
            b["ref"] == p["ref"]) else 0,
        "link_vld": link_vld,
        "link_dst": link_dst,
        "link_value": link_value,
        "link_we": link_we,
        "tgt_raw": tgt_raw,
        "tgt_impl_width": PC_W,
        "tgt_hi": tgt_hi,
        "tgt_ok": ok,
        "tgt_misaligned": misaligned,
        "tgt_range_viol": range_viol,
        "tgt_canon_viol": canon_viol,
        "mmu_en": 1 if mmu_en else 0,
        "exc_class_fetch": exc,
        "cmplt_vld": 1 if valid_i else 0,
        "cmplt_idx": pcfifo_id_i & 0x1F,
        "cmplt_next_pc": next_pc,
        "cmplt_taken": taken,
    }
