#!/usr/bin/env python3
"""P2CX canonical-reconstruction coverage audit (Pass 2c lane 2c-A).

Parses every pipe3/pipe4 operation row from
doc/arch/recon/rf-pipe-decoder-semantics.md sections 4.2/5.2/5.3, synthesizes
one legal opcode per row (plus the SFENCE/FENCE mode matrix), runs the golden
model + Lane A RTL testbench (adapter + legacy pipe3/4 decoders), derives the
expected legacy pipe3/pipe4 outputs from the canonical payload under the
P2CX encoding rules (core/rtl/P2CX-ENCODING.md), and checks exact equality.

This is an audit/evidence tool; it does not modify the Lane A gate.  The
simulation binary core/tb/tb_lanea.vvp must already exist
(run core/tb/run_lanea.sh first).
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RECON = os.path.join(ROOT, "doc", "arch", "recon",
                     "rf-pipe-decoder-semantics.md")

ATTR_AQ = 1 << 4
ATTR_RL = 1 << 5
ATTR_OFF_ZEXT = 1 << 6
ATTR_CACHE_SHARE = 1 << 4
ATTR_CACHE_FLUSH = 1 << 5
ATTR_CACHE_MMU = 1 << 8
ATTR_INDEXED = 1 << 10
ATTR_COMP_SP = 1 << 11

OP_LOAD = 8
OP_STORE_ADDR = 9
OP_BARRIER = 13
OC_INT_ALU = 0
OC_ATOMIC = 11
OC_ILLEGAL = 31

FN_LD = 0x90
FN_LD_EXCL = 0x91
FN_LD_FP = 0x92
FN_LD_AMO = 0x93
FN_ST = 0xA0
FN_ST_EXCL = 0xA1
FN_ST_FP = 0xA2
FN_ST_AMO = 0xA3
FN_FENCE = 0xC0
FN_FENCE_I = 0xC1
FN_SFENCE = 0xC2
FN_DRAIN = 0xC3
FN_CACHEOP = 0xC4

RM_SEXT = 1

# cache/sync subop (opcode[25:20] == ext_func[10:5]) ->
# (family, inst_type, inst_size, inst_mode, share, flush, mmu)
# family: 0 dcache -> type 10, 1 icache -> 01, 2 l2cache -> 11, 3 sync -> 00
CACHE_PIPE4 = {
    0x02: (0, 0b10, 0b10, 0b00, 0, 0, 0),
    0x01: (0, 0b10, 0b01, 0b00, 0, 0, 0),
    0x03: (0, 0b10, 0b11, 0b00, 0, 0, 0),
    0x22: (0, 0b10, 0b10, 0b10, 0, 0, 0),
    0x21: (0, 0b10, 0b01, 0b10, 0, 0, 0),
    0x23: (0, 0b10, 0b11, 0b10, 0, 0, 0),
    0x26: (0, 0b10, 0b10, 0b01, 0, 0, 1),
    0x25: (0, 0b10, 0b01, 0b01, 0, 0, 1),
    0x27: (0, 0b10, 0b11, 0b01, 0, 0, 1),
    0x24: (0, 0b10, 0b00, 0b01, 0, 0, 1),
    0x2A: (0, 0b10, 0b10, 0b11, 1, 0, 0),
    0x29: (0, 0b10, 0b01, 0b11, 1, 0, 0),
    0x28: (0, 0b10, 0b00, 0b11, 0, 0, 0),
    0x2B: (0, 0b10, 0b11, 0b11, 1, 0, 0),
    0x10: (1, 0b01, 0b00, 0b00, 0, 0, 0),
    0x11: (1, 0b01, 0b00, 0b00, 1, 0, 0),
    0x30: (1, 0b01, 0b00, 0b01, 0, 0, 1),
    0x38: (1, 0b01, 0b00, 0b11, 1, 0, 0),
    0x16: (2, 0b11, 0b10, 0b00, 0, 0, 0),
    0x15: (2, 0b11, 0b01, 0b00, 0, 0, 0),
    0x17: (2, 0b11, 0b11, 0b00, 0, 0, 0),
    0x18: (3, 0b00, 0b00, 0b00, 0, 0, 0),
    0x19: (3, 0b00, 0b00, 0b00, 1, 0, 0),
    0x1A: (3, 0b00, 0b00, 0b00, 0, 1, 0),
    0x1B: (3, 0b00, 0b00, 0b00, 1, 1, 0),
}

PIPE3_FIELDS = ("atomic", "sign_extend", "inst_type", "inst_size",
                "inst_fls", "lsfifo", "off_0_extend", "offset",
                "offset_plus", "shift", "inst_ldr")
PIPE4_FIELDS = ("atomic", "st", "inst_type", "inst_size", "fence_mode",
                "icc", "inst_flush", "inst_mode", "inst_share", "mmu_req",
                "inst_fls", "inst_str", "lsfifo", "off_0_extend", "offset",
                "offset_plus", "shift", "sync_fence")


def match_row(lines, prefix):
    pass


def parse_recon_rows():
    txt = open(RECON).read()
    sections = [
        ("4.2", "### 4.2", "## 5."),
        ("5.2", "### 5.2", "### 5.3"),
        ("5.3", "### 5.3", "## 6."),
    ]
    rows = []
    for sec, start, end in sections:
        i = txt.index(start)
        j = txt.index(end, i)
        seg = txt[i:j]
        for line in seg.splitlines():
            if not line.startswith("| `"):
                continue
            cells = [c.strip() for c in line.split("|")]
            if len(cells) < 3:
                continue
            mnem = cells[1].strip("`")
            pat = cells[2].strip("`")
            if not pat.startswith("32'b") or mnem == "default":
                continue
            bits = pat[4:]
            # fill wildcards with 1 so reserved-zero constraints (e.g.
            # c.lwsp/c.ldsp rd!=0) stay legal; compressed upper bits are
            # ignored by the decoder and FIFO pattern bits are fixed.
            op = int(bits.replace("?", "1"), 2)
            length4 = bits.endswith("11")
            rows.append({
                "section": sec,
                "mnemonic": mnem,
                "pattern": pat,
                "op": op,
                "length4": length4,
            })
    return rows


def role_for(row):
    sec = row["section"]
    m = row["mnemonic"]
    if sec == "4.2":
        if m.startswith("lr."):
            return 3
        if m.startswith("amo"):
            return 5
    elif sec in ("5.2",):
        if m.startswith("sc."):
            return 4
        if m.startswith("amo"):
            return 7
    return 0


def make_vectors(rows, path):
    extra = []
    # SFENCE mode matrix (all 4 rs1/rs2 zero-ness combinations)
    for rs1, rs2 in ((0, 0), (1, 0), (0, 2), (3, 4)):
        # f7 = 0001001, funct3 = 000, opcode = 0x73
        op = (0b0001001 << 25) | ((rs2 & 31) << 20) | ((rs1 & 31) << 15) | 0x73
        extra.append({"section": "5.3", "mnemonic": "sfence.vma_r%dr%d" % (rs1, rs2),
                      "op": op, "length4": True, "role": 0})
    # FENCE imm matrix (both fence_mode_sel polarities)
    for fm, pred, succ in ((0, 0xF, 0xF), (1, 0x3, 0x3), (0xF, 0, 0)):
        imm = (fm << 8) | (pred << 4) | succ
        op = (imm << 20) | 0x0F
        extra.append({"section": "5.3", "mnemonic": "fence_m%x" % imm,
                      "op": op, "length4": True, "role": 0})
    allrows = list(rows) + extra
    with open(path, "w") as fo:
        fo.write("# synthetic P2CX coverage vectors\n")
        for idx, r in enumerate(allrows):
            role = r.get("role")
            if role is None:
                role = role_for(r)
            tag = "cov%03d_%s_%s" % (
                idx, r["section"].replace(".", ""),
                re.sub(r"[^A-Za-z0-9_]", "_", r["mnemonic"]))
            # opcode length4 role inst_type split fs frm vill cskyee layer tag
            fo.write("%08x %d %d 000 0 3 0 0 1 1 %s\n" % (
                r["op"], 1 if r["length4"] else 0, role, tag))
            r["tag"] = tag
    return allrows


def parse_jsonl(path):
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def iv(s):
    if s == "x":
        return None
    if isinstance(s, int):
        return s
    return int(s, 16)


def offset_plus(off):
    off &= 0xFFF
    sign = (off >> 11) & 1
    v13 = (sign << 12) | off
    return (v13 + 0x10) & 0x1FFF


def predict_pipe3(d):
    oc = iv(d["op_class"])
    fn = iv(d["function_id"])
    extf = iv(d["ext_func"])
    opsz = iv(d["operand_size"])
    rmode = iv(d["result_mode"])
    imm = iv(d["imm"])
    attrs = iv(d["attributes"])
    assert oc == OP_LOAD, "pipe3 canonical class %d" % oc
    atomic = 1 if fn in (FN_LD_EXCL, FN_LD_AMO) else 0
    inst_type = 1 if fn == FN_LD_EXCL else 0
    inst_fls = 1 if fn == FN_LD_FP else 0
    indexed = 1 if (attrs & ATTR_INDEXED) else 0
    off = imm & 0xFFF
    out = {
        "atomic": atomic,
        "sign_extend": 1 if rmode == RM_SEXT else 0,
        "inst_type": inst_type,
        "inst_size": opsz & 3,
        "inst_fls": inst_fls,
        "lsfifo": 0 if (atomic or (attrs & ATTR_COMP_SP)) else 1,
        "off_0_extend": 1 if (attrs & ATTR_OFF_ZEXT) else 0,
        "offset": off,
        "offset_plus": offset_plus(off),
        "shift": 1 << (extf & 3),
        "inst_ldr": indexed,
    }
    return out


def predict_pipe4(d):
    oc = iv(d["op_class"])
    fn = iv(d["function_id"])
    extf = iv(d["ext_func"])
    opsz = iv(d["operand_size"])
    imm = iv(d["imm"])
    attrs = iv(d["attributes"])
    if oc == OP_STORE_ADDR:
        atomic = 1 if fn in (FN_ST_EXCL, FN_ST_AMO) else 0
        off = imm & 0xFFF
        return {
            "atomic": atomic,
            "st": 1,
            "inst_type": 1 if fn == FN_ST_EXCL else 0,
            "inst_size": opsz & 3,
            "fence_mode": 0,
            "icc": 0,
            "inst_flush": 0,
            "inst_mode": 0,
            "inst_share": 0,
            "mmu_req": 0 if fn == FN_ST_AMO else 1,
            "inst_fls": 1 if fn == FN_ST_FP else 0,
            "inst_str": 1 if (attrs & ATTR_INDEXED) else 0,
            "lsfifo": 0 if (atomic or (attrs & ATTR_COMP_SP)) else 1,
            "off_0_extend": 1 if (attrs & ATTR_OFF_ZEXT) else 0,
            "offset": off,
            "offset_plus": offset_plus(off),
            "shift": 1 << (extf & 3),
            "sync_fence": 0,
        }
    assert oc == OP_BARRIER, "pipe4 canonical class %d" % oc
    out = {
        "atomic": 0, "st": 0, "inst_type": 0, "inst_size": 0,
        "fence_mode": 0, "icc": 0, "inst_flush": 0, "inst_mode": 0,
        "inst_share": 0, "mmu_req": 0, "inst_fls": 0, "inst_str": 0,
        "lsfifo": 0, "off_0_extend": 0, "offset": 0,
        "offset_plus": offset_plus(0), "shift": 1, "sync_fence": 0,
    }
    if fn == FN_FENCE:
        out["inst_type"] = 0b01
        # cp0_lsu_fencerw_broad_dis=0 in the Lane A testbench.
        out["inst_share"] = 1
        out["fence_mode"] = 0b1111 if (
            (imm & 0x80) or (imm & 0x20) or (imm & 0x08) or (imm & 0x02)
        ) else 0b1100
        out["sync_fence"] = 1
    elif fn == FN_FENCE_I:
        out["inst_type"] = 0b01
        out["icc"] = 1
        out["inst_share"] = 1
    elif fn == FN_SFENCE:
        out["inst_type"] = 0b00
        out["icc"] = 1
        out["inst_share"] = 1
        out["inst_mode"] = extf & 3
    elif fn in (FN_CACHEOP, FN_DRAIN):
        subop = (extf >> 5) & 0x3F
        assert subop in CACHE_PIPE4, "unknown subop 0x%02x" % subop
        fam, typ, size, mode, share, flush, mmu = CACHE_PIPE4[subop]
        out["inst_type"] = typ
        out["inst_size"] = size
        out["inst_mode"] = mode
        out["inst_share"] = share
        out["inst_flush"] = flush
        out["mmu_req"] = mmu
        if fam == 3:
            out["fence_mode"] = 0b1111
            out["sync_fence"] = 1
            out["icc"] = 0
        else:
            out["icc"] = 1
    else:
        raise AssertionError("unexpected BARRIER fn 0x%02x" % fn)
    return out


# SC icc/inst_mode/fence_mode are legacy dst_preg side-channel -> masked §8
SC_MASK_FIELDS = {"icc", "inst_mode", "fence_mode"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="/tmp/opencode/p2cx_cov")
    ap.add_argument("--out", default=os.path.join(ROOT, "core", "rtl",
                                                  "P2CX-COVERAGE.md"))
    ap.add_argument("--vvp", default=os.path.join(ROOT, "core", "tb",
                                                  "tb_lanea.vvp"))
    args = ap.parse_args(argv)

    os.makedirs(args.workdir, exist_ok=True)
    rows = parse_recon_rows()
    allrows = make_vectors(rows, os.path.join(args.workdir, "vectors.hex"))
    print("recon rows: %d (pipe3=%d pipe4=%d); extra=%d" % (
        len(rows),
        sum(1 for r in rows if r["section"] == "4.2"),
        sum(1 for r in rows if r["section"] != "4.2"),
        len(allrows) - len(rows)))

    # golden model
    subprocess.check_call([
        sys.executable, os.path.join(ROOT, "core", "tb", "golden_run.py"),
        os.path.join(args.workdir, "vectors.hex"),
        os.path.join(args.workdir, "golden_out.jsonl"),
    ])
    # RTL adapter + legacy decoders (tb_lanea opens vectors.hex in cwd)
    if not os.path.exists(args.vvp):
        sys.stderr.write("missing %s; run core/tb/run_lanea.sh first\n" % args.vvp)
        return 2
    subprocess.check_call(["vvp", args.vvp], cwd=args.workdir)

    gold = parse_jsonl(os.path.join(args.workdir, "golden_out.jsonl"))
    rtl = parse_jsonl(os.path.join(args.workdir, "rtl_out.jsonl"))
    assert len(gold) == len(rtl) == len(allrows)

    total_mismatch = 0
    row_results = []
    for idx, r in enumerate(allrows):
        g = gold[idx]
        ad = rtl[idx]["adapter"]["luop"]
        # adapter vs golden canonical must match too
        for k in ("op_class", "function_id", "ext_func", "operand_size",
                  "result_mode", "imm", "imm_kind", "attributes"):
            if iv(ad[k]) != iv(g[k]):
                total_mismatch += 1
                row_results.append((r, "CANON_MISMATCH", k, iv(ad[k]), iv(g[k])))
        oc = iv(g["op_class"])
        if oc == OC_ILLEGAL:
            total_mismatch += 1
            row_results.append((r, "ILLEGAL_UNEXPECTED", "op_class", oc, None))
            continue
        pipe = "pipe3" if r["section"] == "4.2" else "pipe4"
        actual = rtl[idx]["legacy"][pipe]
        if pipe == "pipe3":
            pred = predict_pipe3(g)
            fields = PIPE3_FIELDS
        else:
            pred = predict_pipe4(g)
            fields = PIPE4_FIELDS
        masked = set()
        if pipe == "pipe4" and iv(g["function_id"]) == FN_ST_EXCL:
            masked = SC_MASK_FIELDS
        mism = []
        for fld in fields:
            if fld in masked:
                continue
            av = iv(actual[fld])
            if av is None or av != pred[fld]:
                mism.append("%s act=%s pred=%s" % (fld, actual[fld], pred[fld]))
        if mism:
            total_mismatch += len(mism)
            row_results.append((r, "FIELD_MISMATCH", mism, None, None))
        r["pipe"] = pipe
        r["canon"] = g
        r["mism"] = mism
        r["masked"] = masked
        r["idx"] = idx

    # write coverage matrix
    L = []
    L.append("# P2CX 覆盖率矩阵：pipe3/pipe4 recon 操作行 → canonical 编码")
    L.append("")
    L.append("由 `core/tb/p2cx_coverage.py` 生成：解析")
    L.append("`doc/arch/recon/rf-pipe-decoder-semantics.md` §4.2/§5.2/§5.3 的")
    L.append("全部操作行，逐行合成合法 opcode 经 golden + legacy RTL"
             "（adapter + pipe3/4 decoder）运行，再从 canonical 载荷按")
    L.append("`core/rtl/P2CX-ENCODING.md` 规则重放 pipe3/pipe4 输出并逐字段比对。")
    L.append("")
    L.append("规范摘要：`oc`=op_class，`fn`=function_id，`ext`=ext_func，"
             "`sz`=operand_size，`rm`=result_mode，`attr`=attributes 十六进制。")
    L.append("")
    L.append("## 汇总结论")
    L.append("")
    p3rows = [x for x in rows if x["section"] == "4.2"]
    p4rows = [x for x in rows if x["section"] != "4.2"]
    L.append("- recon §4.2 pipe3 操作行：**%d** 行" % len(p3rows))
    L.append("- recon §5.2/§5.3 pipe4 操作行：**%d** 行" % len(p4rows))
    L.append("- 每行合成向量 + SFENCE/FENCE 模式矩阵：**%d** 条" % len(allrows))
    L.append("- canonical 重放 vs legacy pipe3/pipe4 逐字段 mismatch 总数：**%d**"
             % total_mismatch)
    if total_mismatch == 0:
        L.append("- 判定：**P2CX CANONICAL COVERAGE PASS**（全部行可重建；"
                 "SC 的 icc/inst_mode/fence_mode 按 §8 E15 掩蔽）")
    else:
        L.append("- 判定：**FAIL**（见下方 mismatch 行）")
    L.append("")
    if total_mismatch:
        L.append("## Mismatch 明细")
        L.append("")
        for item in row_results:
            L.append("- `%s`" % (item,))
        L.append("")

    for sec, title in (("4.2", "pipe3 — recon §4.2 指令行"),
                       ("5.2", "pipe4 — recon §5.2 基础 store/atomic/FP/compressed/indexed 行"),
                       ("5.3", "pipe4 — recon §5.3 fence/sfence/cache/sync 行")):
        L.append("## %s" % title)
        L.append("")
        L.append("| mnemonic | 合成 opcode | length | oc/fn | ext | sz | rm | attr | 重建字段 | 比对 |")
        L.append("|---|---|---:|---|---:|---:|---:|---:|---|---|")
        for r in allrows:
            if r["section"] != sec:
                continue
            g = r["canon"]
            oc = iv(g["op_class"])
            fn = iv(g["function_id"])
            ext = iv(g["ext_func"])
            sz = iv(g["operand_size"])
            rm = iv(g["result_mode"])
            attr = iv(g["attributes"])
            if r["pipe"] == "pipe3":
                nf = len([f for f in PIPE3_FIELDS])
                extra = ""
            else:
                mask = r["masked"]
                nf = len([f for f in PIPE4_FIELDS if f not in mask])
                extra = "（SC 掩蔽 icc/mode/fence）" if mask else ""
            status = "PASS" if not r["mism"] else "FAIL"
            L.append("| `%s` | `0x%08x` | %d | %d/0x%02x | 0x%04x | %d | %d | 0x%03x | %d fields%s | %s |" % (
                r["mnemonic"], r["op"], 4 if r["length4"] else 2,
                oc, fn, ext, sz, rm, attr, nf, extra, status))
        L.append("")

    with open(args.out, "w") as fo:
        fo.write("\n".join(L) + "\n")
    print("coverage result: rows=%d vectors=%d mismatches=%d -> %s" % (
        len(rows), len(allrows), total_mismatch, args.out))
    if total_mismatch:
        for item in row_results[:20]:
            print("  MISMATCH:", item)
    return 0 if total_mismatch == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
