#!/usr/bin/env python3
"""P3-E real-splice metadata smoke generator.

Builds a small sequential NWISA program from frozen directed/corpus vectors
plus one decoder-illegal bundle and one fetch-exception bundle, then emits:
  * p3e_smoke_stim.vh : Verilog task calls driving C910 IFU-format fetch beats
                        (ifdp halfword split/way puck/vpc/exc format; same
                        vendor-format model as P3-B tb_p3b_splice.v)
  * p3e_smoke_expected.json : independent Python golden for MMT entries,
                        sideband, BIQ view, pcfifo create/pop records, BJU
                        target/return metadata and ROB PC recovery.
All expectations are computed by the frozen golden decoder/map modules
(core/tb/nwisa_golden_decode.py, nwisa_uop_map_golden.py), not from RTL.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT / "core" / "tb"),):
    if p not in sys.path:
        sys.path.insert(0, p)

import nwisa_golden_decode as GD     # noqa: E402
import nwisa_uop_map_golden as MG    # noqa: E402

PC_W = 40
PC_MASK = (1 << PC_W) - 1
BOOT_PC = 0x80000000
SRC0_CONST = 0x0000000080000100  # TB-driven rename/RF src0 value for IND/RET

DLC_BYTES = bytes.fromhex("0000200000000070")  # DLC-02.reserved_nonzero.01


def load_row(path: Path, case_id: str) -> dict:
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("case_id") == case_id:
            return r
    raise KeyError(case_id)


def sext32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - (1 << 32) if (v & 0x80000000) else v


def pack_mmt_entry(pc, blen, fmt, cf, trap) -> int:
    # ISA_META_CORE_FIELDS frozen LSB-first; Pass 3 zero-fills the rest
    return ((trap & 1) << 97) | ((cf & 0xF) << 93) | ((fmt & 0x3F) << 71) \
        | ((blen & 0x7F) << 64) | (pc & ((1 << 64) - 1))


def pack_sideband(ref, gseq, first, last, fslot, pv, pid) -> int:
    return ((pid & 0x1F) << 21) | ((pv & 1) << 20) | ((fslot & 0xF) << 16) \
        | ((last & 1) << 15) | ((first & 1) << 14) | ((gseq & 0x3F) << 8) \
        | (ref & 0xFF)


def pack_pcf_rec(pc, blen, cf, gvld, gpred, ref) -> int:
    return (pc & PC_MASK) | ((blen & 0x7F) << 40) | ((cf & 0xF) << 47) \
        | ((gvld & 1) << 51) | ((gpred & 0x1F) << 52) \
        | (0 << 57) | (0 << 58) | ((ref & 0xFF) << 83)


def pack_pop_rec(pc, blen, cf, gvld, gpred, ref, taken, next_pc,
                 rec_vld=1, rec_cmplt=1, rec_flush=0) -> int:
    rec = 0
    rec |= (ref & 0xFF)
    rec |= (0 & 0x1FFFFFF) << 8       # chk_idx
    rec |= (0 & 1) << 33              # bht_pred
    rec |= (gpred & 0x1F) << 34
    rec |= (gvld & 1) << 39
    rec |= (cf & 0xF) << 40
    rec |= (blen & 0x7F) << 44
    rec |= (pc & PC_MASK) << 51
    rec |= (taken & 1) << 91
    rec |= (next_pc & PC_MASK) << 92
    rec |= (rec_vld & 1) << 132
    rec |= (rec_cmplt & 1) << 133
    rec |= (rec_flush & 1) << 134
    return rec


def golden_biq(u: dict, ref: int, cf: int, blen: int) -> int:
    imm = u["imm"] & 0xFFFFFFFF
    is_direct = cf in (2, 3)
    is_ind = cf in (4, 9)
    is_call = cf == 3
    imm_o = imm if is_direct else 0
    if is_ind:
        src0 = ((u["src0_vld"] & 1) << 10) | ((u["src0_idx"] & 0x3F) << 4) \
            | (u["src0_class"] & 0xF)
    else:
        src0 = 0
    if is_call:
        dst = (1 << 10) | (31 << 4) | 0
    else:
        dst = ((u["dst_vld"] & 1) << 10) | ((u["dst_idx"] & 0x3F) << 4) \
            | (u["dst_class"] & 0xF)
    attr_pred = (u["attributes"] >> 12) & 1
    gvld = attr_pred & (u["pred_src_vld"] & 1)
    gpred = u["pred_src_idx"] & 0x1F
    return (ref & 0xFF) | ((cf & 0xF) << 8) | (imm_o << 12) | (src0 << 44) \
        | (dst << 55) | (gvld << 66) | (gpred << 67) | (0 << 72) \
        | ((blen & 0x7F) << 74)


def pack_line(bs: bytes) -> int:
    """Pack 16 line bytes into the vendor ifdp 128-bit line layout used by
    tb_p3b_splice (h1 at bits [127:112], h8 at [15:0])."""
    b = bytes(bs) + bytes(16 - len(bs))
    val = 0
    for k in range(8):
        hv = b[2 * k] | (b[2 * k + 1] << 8)
        val |= hv << (16 * (7 - k))
    return val


def build():
    directed = HERE / "nwisa_d4_directed.jsonl"
    dlc = HERE / "nwisa_dlc_matrix.jsonl"
    rows = []
    order = [
        ("alu.add.w.reg", directed, "S"),
        ("br.jmp.direct", directed, "S"),
        ("br.call.direct", directed, "S"),
        ("br.ret", directed, "S"),
        ("br.jmp.indirect_r1", directed, "S"),
        ("sys.syscall", directed, "S"),
        ("amo.add.d.base", directed, "S"),
        ("sys.nop", directed, "S"),
        ("DLC-02.reserved_nonzero.01", dlc, "S"),  # decoder-illegal
        ("sys.ebreak", directed, "S"),
    ]
    program = []
    cur_pc = BOOT_PC
    for cid, src, _ in order:
        r = load_row(src, cid)
        data = bytes.fromhex(r["bundle_hex"])
        assert len(data) == 8, (cid, len(data))
        assert cur_pc % 4 == 0
        program.append({
            "case_id": cid, "pc": cur_pc, "bytes": data,
            "len_bytes": r.get("len_bytes", len(data)),
            "kind": "reject" if cid.startswith("DLC-") else "accept",
        })
        cur_pc += len(data)
    assert cur_pc == BOOT_PC + 0x50, hex(cur_pc)
    # fetch-exception bundle at line start 0x80000050, header unknown len=0
    program.append({
        "case_id": "fetch_exc_line_start", "pc": cur_pc, "bytes": b"",
        "len_bytes": 0, "kind": "fetch_exc",
        "fetch_exc_class": 1,  # tap acc_err -> EXC_CLASS 1 (FETCH_ACCESS)
    })

    # ---- memory image (0x60 bytes) ----
    mem = bytearray(0x70)
    for b in program:
        if b["bytes"]:
            off = b["pc"] - BOOT_PC
            mem[off:off + len(b["bytes"])] = b["bytes"]

    # ---- fetch beats ----
    beats = []
    # 5 normal 16B lines covering 0x00..0x4f
    line_pcs = [BOOT_PC + 16 * i for i in range(5)]
    for i, lpc in enumerate(line_pcs):
        off = lpc - BOOT_PC
        line = pack_line(mem[off:off + 16])
        beats.append({
            "line_addr": lpc, "data": line,
            "way0_hit": 1 if (i % 2 == 0) else 0,
            "acc_err": 0, "pgflt": 0,
        })
    # exception beat on line 0x80000050 (acc_err, no line data)
    beats.append({
        "line_addr": cur_pc, "data": 0, "way0_hit": 1,
        "acc_err": 1, "pgflt": 0,
    })

    # ---- golden ----
    golden_bundles = []
    golden_uops = []
    next_ref = 1
    next_pcf_id = 0
    for bi, b in enumerate(program):
        ref = next_ref
        next_ref += 1
        data = b["bytes"]
        pc = b["pc"]
        if b["kind"] == "fetch_exc":
            mapping = MG.map_illegal_bundle(
                bundle_len=0, fmt=0, dlc_rule=0, bundle_pc=pc,
                isa_meta_ref=ref, fetch_exc=True,
                fetch_exc_class=b["fetch_exc_class"])
            fmt = 0
            blen = 0
            trap_present = 0
            is_fetch_exc = True
            is_illegal = True
        else:
            gd = GD.golden_decode(data, pc=pc, len_bytes=b["len_bytes"])
            decode = gd["decode"]
            fmt = decode["fmt"]
            blen = decode["len_bytes"]
            if gd["accept"]:
                mapping = MG.map_bundle(
                    gd["bundle_ir"], bundle_len=blen, bundle_pc=pc,
                    fmt=fmt, isa_meta_ref=ref)
                is_fetch_exc = False
                is_illegal = False
                trap_present = int(any(
                    op.get("mnemonic") in ("syscall", "ebreak")
                    for grp in gd["bundle_ir"]["groups"]
                    for op in grp.get("ops", [])))
            else:
                mapping = MG.map_illegal_bundle(
                    bundle_len=blen, fmt=fmt,
                    dlc_rule=decode["dlc_rule"], bundle_pc=pc,
                    isa_meta_ref=ref, fetch_exc=False)
                is_fetch_exc = False
                is_illegal = True
                trap_present = 0
        mt = mapping["macro_t"]
        cf = mt["control_flow_kind"]
        assert mt["isa_meta_ref"] == ref
        macro_packed = MG.pack_macro(mt)
        has_pcf = cf != 0
        pcf_id = None
        if has_pcf:
            pcf_id = next_pcf_id
            next_pcf_id += 1

        uops = mapping["uops"]
        # target / next bundle metadata (BJU arm golden formula)
        if cf in (2, 3):  # direct JMP/CALL
            imm = uops[0]["imm"]
            target = (pc + sext32(imm)) & PC_MASK
            taken = 1
        elif cf in (4, 9):  # RET / INDIRECT_BR
            target = SRC0_CONST & PC_MASK
            taken = 1
        else:
            target = None
            taken = 0
        seq_pc = (pc + blen) & PC_MASK
        macro_next = target if taken else seq_pc
        # pcfifo static record for CF macros
        first = uops[0]
        gvld = ((first["attributes"] >> 12) & 1) & (
            first["pred_src_vld"] & 1)
        gpred = first["pred_src_idx"] & 0x1F
        pcf_rec = pack_pcf_rec(pc, blen, cf, gvld, gpred, ref) if has_pcf else None
        pop_rec = None
        if has_pcf:
            pop_rec = pack_pop_rec(pc, blen, cf, gvld, gpred, ref,
                                   taken, macro_next)

        bundle_entry = {
            "case_id": b["case_id"],
            "bundle_index": bi,
            "pc": pc,
            "len_bytes": blen,
            "fmt": fmt,
            "cf_kind": cf,
            "trap_present": trap_present,
            "exception_class": mt["exception_class"],
            "exception_valid": mt["exception_valid"],
            "is_fetch_exc": is_fetch_exc,
            "is_illegal": is_illegal,
            "ref": ref,
            "macro_t_packed": macro_packed,
            "macro_t": mt,
            "pcfifo_vld": 1 if has_pcf else 0,
            "pcfifo_id": pcf_id if has_pcf else 0,
            "next_bundle_pc": macro_next,
            "seq_pc": seq_pc,
            "taken": taken,
            "link_vld": 1 if cf == 3 else 0,
            "link_value": seq_pc,
            "n_uops": len(uops),
            "mmt_entry": pack_mmt_entry(pc, blen, fmt, cf, trap_present),
            "pcf_rec": pcf_rec,
            "pop_rec": pop_rec,
            "biq_first": golden_biq(uops[0], ref, cf, blen) if uops else 0,
        }
        golden_bundles.append(bundle_entry)

        for ui, u in enumerate(uops):
            pv = 1 if has_pcf else 0
            pid = pcf_id if has_pcf else 0
            sb = pack_sideband(ref, u["group_seq"], u["first"], u["last"],
                               u["fault_slot"], pv, pid)
            next_b = macro_next if u["last"] else pc
            next_vld = 1 if u["last"] else 0
            pop_active = 1 if (has_pcf and u["last"]) else 0
            golden_uops.append({
                "bundle_index": bi,
                "case_id": b["case_id"],
                "uop_in_bundle": ui,
                "isa_meta_ref": ref,
                "group_seq": u["group_seq"],
                "first": u["first"],
                "last": u["last"],
                "fault_slot": u["fault_slot"],
                "pcfifo_vld": pv,
                "pcfifo_id": pid,
                "sideband": sb,
                "biq": golden_biq(u, ref, cf, blen),
                "mmt_entry": bundle_entry["mmt_entry"],
                "cur_pc": pc,
                "next_bundle_pc": next_b,
                "fault_pc": pc,
                "trap_pc": macro_next,
                "seq_pc": seq_pc,
                "cf_kind": cf,
                "trap_present": trap_present,
                "next_vld": next_vld,
                "last": u["last"],
                "first": u["first"],
                "ref_invalid": 0,
                "pop_active": pop_active,
                "pop_rec": pop_rec if pop_active else None,
            })

    return {"program": program, "beats": beats, "memory_hex": mem.hex(),
            "bundles": golden_bundles, "uops": golden_uops,
            "pcfifo_creates": next_pcf_id,
            "src0_const": SRC0_CONST}


def render_stim(data: dict) -> str:
    lines = []
    for b in data["beats"]:
        lines.append(
            "    do_beat(40'h%010x, 1'b%d, 1'b%d, 1'b%d, 128'h%032x);"
            % (b["line_addr"], b["way0_hit"], b["acc_err"], b["pgflt"],
               b["data"]))
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args(argv)
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    data = build()
    (out / "p3e_smoke_stim.vh").write_text(render_stim(data))
    (out / "p3e_smoke_mem.hex").write_text(data["memory_hex"] + "\n")
    exp = {k: v for k, v in data.items() if k not in ("beats", "memory_hex")}
    exp["program"] = [
        {**p, "bytes": p["bytes"].hex()} for p in exp["program"]
    ]
    (out / "p3e_smoke_expected.json").write_text(
        json.dumps(exp, indent=2, sort_keys=True) + "\n")
    print("P3E_SMOKE_GEN bundles=%d uops=%d beats=%d pcf_creates=%d"
          % (len(data["bundles"]), len(data["uops"]), len(data["beats"]),
             data["pcfifo_creates"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
