#!/usr/bin/env python3
"""Lane A three-way differential comparator (Pass 1).

Reads vectors.hex, rtl_out.jsonl (adapter + legacy pipe0..4), golden_out.jsonl.
Produces core/tb/LANEA-REPORT.md and prints a concise summary.

Comparison layers (per design doc D2):
  1. adapter vs golden: semantic correctness gate over all luop fields except
     structural {group_seq, macro_ref, first, last} + macro sidebands.
  2. illegal path: adapter exc_vld/exc_class vs golden -- mandatory exact match.
  3. adapter vs legacy pipe0..4: advisory equivalence over the ALU/branch/
     load-store backbone using the rf-pipe-decoder-semantics mapping tables;
     legacy x outputs are wildcard skips.

Whitelist starts EMPTY; every difference is reported. PROPOSED representation
entries (if present) are marked PROPOSED and reported separately - the
orchestrator adjudicates.
"""

import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
GEN = os.path.join(ROOT, "core", "generator")
if GEN not in sys.path:
    sys.path.insert(0, GEN)
import uisa_spec as US  # noqa: E402

# ---------------------------------------------------------------------------
# Field sets
# ---------------------------------------------------------------------------
STRUCTURAL = {"group_seq", "macro_ref", "first", "last"}
LUOP_FIELDS = list(US.LUOP_LAYOUT.keys())
LUOP_COMPARE = [f for f in LUOP_FIELDS if f not in STRUCTURAL]
SIDEBANDS = ["cf_kind", "exc_class", "exc_vld", "privileged",
             "serial_before", "serial_after", "inst_len"]
ADAPTER_FIELDS = LUOP_COMPARE + SIDEBANDS

OC = US.OP_CLASS
FN = US.FN
OS = US.OPERAND_SIZE
RM = US.RESULT_MODE

# Adjudicated whitelist: EMPTY by design (any difference is reported).
WHITELIST = []

# PROPOSED representation-difference entries (orchestrator adjudicates).
# Each entry: dict(name, justification, match=lambda field, vec, av, gv: bool)
def _is_c_jr_jalr(vec):
    if vec["length4"]:
        return False
    op = vec["op"]
    if (op & 3) != 2 or ((op >> 13) & 7) != 4:
        return False
    if ((op >> 2) & 0x1f) != 0:      # rs2 != 0 -> c.mv/c.add
        return False
    rd = (op >> 7) & 0x1f
    b12 = (op >> 12) & 1
    if rd == 0 and b12 == 1:         # c.ebreak
        return False
    return True


PROPOSED = [
    {
        "name": "imm_kind_none_vs_inline_on_c_jr_c_jalr",
        "justification": (
            "Compressed c.jr/c.jalr have no immediate field. Adapter emits "
            "imm_kind=NONE (imm=0); golden normalizes C.JR/C.JALR to 32-bit "
            "JALR and sets imm_kind=INLINE with imm=0 as a normalization "
            "artifact. Both agree imm=0 and on all semantic fields."
        ),
        "match": lambda field, vec, av, gv: (
            field == "imm_kind" and av == 0 and gv == 1 and _is_c_jr_jalr(vec)
        ),
    },
]


def root_family(vec):
    tag = vec["tag"]
    op = vec["op"]
    if (vec["length4"] and (op & 0x7f) == 0x73) or tag.startswith("csr_"):
        return "SYSTEM_CSR_0x73"
    if tag.startswith("link_jmp"):
        return "LINK_JMP_role2"
    if tag.startswith("c_jr") or tag.startswith("c_jalr"):
        return "c_jr_c_jalr"
    if tag.startswith("th_tst"):
        return "th_tst"
    if tag.startswith("vec_vset"):
        return "vec_vset_vill1"
    if tag.startswith("rnd16"):
        return "rnd16"
    if tag.startswith("rnd32_cs0"):
        return "rnd32_cskyee0"
    if tag.startswith("rnd32"):
        return "rnd32"
    if tag.startswith("rnd_amo"):
        return "rnd_amo"
    return tag


def parse_vectors(path):
    rows = []
    with open(path, "r") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            t = s.split()
            if len(t) < 11:
                continue
            rows.append({
                "op": int(t[0], 16),
                "length4": int(t[1]),
                "role": int(t[2]),
                "inst_type": int(t[3], 16),
                "split": int(t[4]),
                "fs": int(t[5]),
                "frm": int(t[6]),
                "vill": int(t[7]),
                "cskyee": int(t[8]),
                "layer": int(t[9]),
                "tag": t[10],
            })
    return rows


def load_jsonl(path):
    out = []
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def rv(s):
    if s == "x":
        return None
    if isinstance(s, int):
        return s
    return int(s, 16)


def pattern_of(vec):
    op = vec["op"]
    if vec["length4"]:
        pat = "len4_opc%02x_f3%d" % (op & 0x7f, (op >> 12) & 7)
    else:
        pat = "len2_q%d_f3%d" % (op & 3, (op >> 13) & 7)
    if vec["role"]:
        pat += "_r%d" % vec["role"]
    return pat


def fmt_val(v):
    if v is None:
        return "x"
    if isinstance(v, str):
        return v
    return "0x%x" % v


class Group(object):
    def __init__(self):
        self.count = 0
        self.examples = []

    def add(self, vec, idx, av, gv):
        self.count += 1
        if len(self.examples) < 5:
            self.examples.append({
                "idx": idx,
                "op": vec["op"],
                "length4": vec["length4"],
                "role": vec["role"],
                "ctx": "fs=%d frm=%d vill=%d cskyee=%d" % (
                    vec["fs"], vec["frm"], vec["vill"], vec["cskyee"]),
                "tag": vec["tag"],
                "av": av,
                "gv": gv,
            })


# ---------------------------------------------------------------------------
# Legacy equivalence mapping (advisory, ALU/branch/load-store backbone)
# ---------------------------------------------------------------------------
def is_c_li(op, length4):
    return (not length4) and ((op & 3) == 1) and (((op >> 13) & 7) == 2)


def is_c_mv(op, length4):
    return (not length4) and ((op & 3) == 2) and (((op >> 13) & 7) == 4) and \
        (((op >> 12) & 1) == 0) and (((op >> 2) & 0x1f) != 0)


def expected_alu(op, length4, op_class, fn, opsz, rmode):
    """Return (pipe0/1 sel, func) for the ALU backbone; None if not mapped.

    AUIPC and legacy pseudo-AUIPC are excluded: canonical adapter maps them to
    INT_ALU/ADD+pc_src, but legacy routes them to SPECIAL/AUIPC (pipe0) and
    pipe1 has no row, so they are not an ALU sel/func equivalence case.
    """
    if (op & 0x7f) == 0x1f:
        return None  # pseudo-auipc (recognized regardless of length)
    if length4 and (op & 0x7f) == 0x17:
        return None  # AUIPC
    if op_class == OC["INT_ALU"]:
        if fn == FN["LI"]:
            if is_c_li(op, length4):
                return (0x004000, 0x10)   # LOGIC_CLI
            return None
        if fn == FN["MOV"]:
            if is_c_mv(op, length4):
                return (0x008000, 0x00)   # MISC_MV
            return None
        if fn == FN["ADD"]:
            if is_c_li(op, length4):
                return (0x004000, 0x10)   # LOGIC_CLI
            if is_c_mv(op, length4):
                return (0x008000, 0x00)   # MISC_MV
            if opsz == OS["B32"] and rmode == RM["W32"]:
                return (0x000002, 0x01)   # ADDER_ADDW
            return (0x000001, 0x00)       # ADDER_ADD
        if fn == FN["SUB"]:
            if opsz == OS["B32"] and rmode == RM["W32"]:
                return (0x000008, 0x03)   # ADDER_SUBW
            return (0x000004, 0x02)       # ADDER_SUB
        if fn == FN["SLT"]:
            return (0x000010, 0x06)       # ADDER_SLT signed
        if fn == FN["SLTU"]:
            return (0x000010, 0x0e)       # ADDER_SLT unsigned
        if fn == FN["AND"]:
            return (0x000400, 0x01)       # LOGIC_AND
        if fn == FN["OR"]:
            return (0x000800, 0x02)       # LOGIC_OR
        if fn == FN["XOR"]:
            return (0x001000, 0x04)       # LOGIC_XOR
        if fn == FN["LUI"]:
            return (0x002000, 0x08)       # LOGIC_LUI
        if fn == FN["ADDSL"]:
            return (0x000020, 0x07)       # ADDER_ADDSL (sel aliases SHIFTER_SL)
        if fn == FN["TST"]:
            return (0x020000, 0x05)       # MISC_TST
        if fn == FN["TSTNBZ"]:
            return (0x010000, 0x04)       # MISC_TSTNBZ
        if fn == FN["FF1"]:
            return (0x040000, 0x06)       # MISC_FF1 func[0]=0
        if fn == FN["FF0"]:
            return (0x040000, 0x07)       # MISC_FF1 func[0]=1
        if fn == FN["REV"]:
            if opsz == OS["B32"] or rmode == RM["W32"]:
                return (0x100000, 0x09)   # MISC_REVW
            return (0x080000, 0x08)       # MISC_REV
        if fn == FN["MVEQZ"]:
            return (0x008000, 0x02)       # MISC_MV
        if fn == FN["MVNEZ"]:
            return (0x008000, 0x03)       # MISC_MV
        if fn in (FN["MIN"], FN["MINU"], FN["MAX"], FN["MAXU"]):
            word = (opsz == OS["B32"]) or (rmode == RM["W32"])
            if fn == FN["MAX"]:
                return (0x000002, 0x11) if word else (0x000001, 0x10)
            if fn == FN["MAXU"]:
                return (0x000002, 0x19) if word else (0x000001, 0x18)
            if fn == FN["MIN"]:
                return (0x000008, 0x15) if word else (0x000004, 0x14)
            if fn == FN["MINU"]:
                return (0x000008, 0x1d) if word else (0x000004, 0x1c)
        return None
    if op_class == OC["INT_SHIFT"]:
        word = (opsz == OS["B32"]) or (rmode == RM["W32"])
        if fn == FN["LSL"]:
            return (0x000080, 0x04) if word else (0x000020, 0x00)
        if fn == FN["LSR"]:
            return (0x000100, 0x05) if word else (0x000040, 0x01)
        if fn == FN["ASR"]:
            return (0x000100, 0x07) if word else (0x000040, 0x03)
        if fn == FN["ROTR"]:
            return (0x000100, 0x15) if word else (0x000040, 0x11)
        return None
    if op_class == OC["BITFIELD"]:
        if fn == FN["EXT"]:
            return (0x000200, 0x0e)       # SHIFTER_EXT signed
        if fn == FN["EXTU"]:
            return (0x000200, 0x0a)       # SHIFTER_EXT unsigned
        return None
    return None


def expected_branch(op, length4, fn, attrs):
    """Return (expected pipe2 func, expected offset flag) or None."""
    if fn == FN["BRCC"]:
        cond = attrs & 0xf
        m = {0: 0x20, 1: 0x10, 2: 0x08, 3: 0x02, 4: 0x04, 5: 0x01}
        if cond not in m:
            return None
        return (m[cond], None)
    if fn in (FN["JMP"], FN["CALL"], FN["RET"], FN["JMPR"], FN["CALLR"]):
        direct = False
        indirect = False
        if length4:
            opc = op & 0x7f
            if opc == 0x6f:
                direct = True
            elif opc == 0x67:
                indirect = True
        else:
            if ((op & 3) == 1) and (((op >> 13) & 7) == 5):
                direct = True
            elif ((op & 3) == 2) and (((op >> 13) & 7) == 4) and \
                    (((op >> 2) & 0x1f) == 0):
                indirect = True
        if direct:
            return (0x40, None)
        if indirect:
            return (0x80, None)
    return None


def legacy_load_expect(op, length4, role, fn, opsz, rmode, imm):
    is_indexed = length4 and (op & 0x7f) == 0x0b and (((op >> 12) & 7) == 4)
    is_stack = (not length4) and ((op & 3) == 2) and (((op >> 13) & 7) in (2, 3))
    is_lr = (fn == FN["LD_EXCL"])
    is_amo_load = (fn == FN["LD_AMO"])
    exp = {}
    exp["atomic"] = 1 if (is_lr or is_amo_load) else 0
    exp["inst_type"] = 0x01 if is_lr else 0x00
    exp["inst_size"] = opsz & 3
    exp["sign_extend"] = 1 if rmode == RM["SEXT"] else 0
    exp["inst_fls"] = 0
    exp["inst_ldr"] = 1 if is_indexed else 0
    exp["lsfifo"] = 0 if (is_lr or is_amo_load or is_stack) else 1
    exp["off_0_extend"] = 1 if (is_indexed and ((op >> 28) & 1)) else 0
    if is_indexed or is_lr or is_amo_load:
        exp["offset"] = 0
    else:
        exp["offset"] = imm & 0xfff
    exp["shift"] = (1 << ((op >> 25) & 3)) if is_indexed else 1
    return exp


def legacy_store_expect(op, length4, role, fn, opsz, rmode, imm):
    is_indexed = length4 and (op & 0x7f) == 0x0b and (((op >> 12) & 7) == 5)
    is_stack = (not length4) and ((op & 3) == 2) and (((op >> 13) & 7) in (6, 7))
    is_sc = (fn == FN["ST_EXCL"])
    is_amo_store = (fn == FN["ST_AMO"])
    exp = {}
    exp["st"] = 1
    exp["atomic"] = 1 if (is_sc or is_amo_store) else 0
    exp["inst_type"] = 0x01 if is_sc else 0x00
    exp["inst_size"] = opsz & 3
    exp["mmu_req"] = 0 if is_amo_store else 1
    exp["lsfifo"] = 0 if (is_sc or is_amo_store or is_stack) else 1
    exp["inst_fls"] = 0
    exp["inst_str"] = 1 if is_indexed else 0
    exp["off_0_extend"] = 1 if (is_indexed and ((op >> 28) & 1)) else 0
    if is_indexed or is_sc or is_amo_store:
        exp["offset"] = 0
    else:
        exp["offset"] = imm & 0xfff
    exp["shift"] = (1 << ((op >> 25) & 3)) if is_indexed else 1
    exp["sync_fence"] = 0
    exp["icc"] = 0
    exp["inst_flush"] = 0
    exp["inst_share"] = 0
    exp["inst_mode"] = 0
    exp["fence_mode"] = 0
    return exp


def legacy_checks_for(vec, ad_luop):
    """Return list of (pipe, expected_dict) for the backbone, or []."""
    av_opsz = rv(ad_luop["operand_size"])
    av_rmode = rv(ad_luop["result_mode"])
    av_imm = rv(ad_luop["imm"])
    av_attrs = rv(ad_luop["attributes"])
    av_oc = rv(ad_luop["op_class"])
    av_fn = rv(ad_luop["function_id"])
    checks = []
    if av_oc in (OC["INT_ALU"], OC["INT_SHIFT"], OC["BITFIELD"]):
        exp = expected_alu(vec["op"], bool(vec["length4"]), av_oc, av_fn,
                           av_opsz, av_rmode)
        if exp is not None:
            e = {"eu_sel": 0x1, "sel": exp[0], "func": exp[1]}
            checks.append(("pipe0", e))
            checks.append(("pipe1", e))
    elif av_oc == OC["BRANCH"]:
        exp = expected_branch(vec["op"], bool(vec["length4"]), av_fn, av_attrs)
        if exp is not None:
            e = {"func": exp[0], "src1_imm": 0}
            if av_imm is not None:
                e["offset"] = av_imm & 0x1fffff
            checks.append(("pipe2", e))
    elif av_oc == OC["LOAD"] and av_fn in (FN["LD"], FN["LD_EXCL"], FN["LD_AMO"]):
        checks.append(("pipe3", legacy_load_expect(
            vec["op"], bool(vec["length4"]), vec["role"], av_fn,
            av_opsz, av_rmode, av_imm or 0)))
    elif av_oc == OC["STORE_ADDR"] and av_fn in (FN["ST"], FN["ST_EXCL"], FN["ST_AMO"]):
        checks.append(("pipe4", legacy_store_expect(
            vec["op"], bool(vec["length4"]), vec["role"], av_fn,
            av_opsz, av_rmode, av_imm or 0)))
    return checks


# ---------------------------------------------------------------------------
# Main compare
# ---------------------------------------------------------------------------
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    vec_path = argv[0] if len(argv) > 0 else "vectors.hex"
    rtl_path = argv[1] if len(argv) > 1 else "rtl_out.jsonl"
    gold_path = argv[2] if len(argv) > 2 else "golden_out.jsonl"
    rep_path = argv[3] if len(argv) > 3 else "LANEA-REPORT.md"

    vectors = parse_vectors(vec_path)
    rtl_rows = load_jsonl(rtl_path)
    gold_rows = load_jsonl(gold_path)
    if not (len(vectors) == len(rtl_rows) == len(gold_rows)):
        sys.stderr.write("HARNESS ERROR: vector/rtl/golden count mismatch %d/%d/%d\n" %
                         (len(vectors), len(rtl_rows), len(gold_rows)))
        return 2
    for i in range(len(vectors)):
        if rtl_rows[i].get("idx") != i or gold_rows[i].get("idx") != i:
            sys.stderr.write("HARNESS ERROR: idx mismatch at %d\n" % i)
            return 2

    layer_total = defaultdict(int)
    layer_ok = defaultdict(int)
    layer_illegal_ok = defaultdict(int)
    field_counts = defaultdict(int)
    illegal_groups = defaultdict(Group)
    ag_groups = defaultdict(Group)
    proposal_counts = defaultdict(int)
    whitelist_counts = defaultdict(int)
    cluster_counts = defaultdict(int)
    total_ag_mismatch_vecs = 0
    total_illegal_mismatch_vecs = 0

    leg_pipes = ["pipe0", "pipe1", "pipe2", "pipe3", "pipe4"]
    leg_stats = {p: {"mapped": 0, "mism": 0, "xskip": 0} for p in leg_pipes}
    leg_bad_idx = {p: set() for p in leg_pipes}
    leg_cat = defaultdict(int)
    leg_groups = defaultdict(Group)
    leg_mapped_any = 0
    leg_mismatch_vecs = 0
    legal_vecs = 0

    for idx, v in enumerate(vectors):
        layer_total[v["layer"]] += 1
        r = rtl_rows[idx]
        g = gold_rows[idx]
        ad = r["adapter"]
        ad_luop = ad["luop"]

        # ---------------- 1) adapter vs golden ----------------
        vec_bad = False
        bad_fields = []
        for field in ADAPTER_FIELDS:
            if field in LUOP_COMPARE:
                # uISA v0.3 appends fault_slot to logical_uop_t; the frozen
                # RV64 shadow RTL/JSON (162-bit view) does not emit it and
                # RV64 invariant fault_slot=0, so absent RTL field == 0.
                av = rv(ad_luop[field]) if field in ad_luop else 0
            else:
                av = rv(ad[field])
            gv = rv(g[field]) if isinstance(g[field], str) else g[field]
            if av is None or gv is None:
                field_counts[field] += 1
                vec_bad = True
                bad_fields.append(field)
                ag_groups[(field, v["tag"], pattern_of(v))].add(
                    v, idx, fmt_val(av), fmt_val(gv))
                continue
            if av != gv:
                hit = None
                for wl in WHITELIST:
                    if wl["match"](field, v, av, gv):
                        hit = wl["name"]
                        break
                if hit:
                    whitelist_counts[hit] += 1
                    continue
                field_counts[field] += 1
                vec_bad = True
                bad_fields.append(field)
                for pr in PROPOSED:
                    if pr["match"](field, v, av, gv):
                        proposal_counts[pr["name"]] += 1
                        break
                ag_groups[(field, v["tag"], pattern_of(v))].add(
                    v, idx, fmt_val(av), fmt_val(gv))
        if not vec_bad:
            layer_ok[v["layer"]] += 1
        else:
            total_ag_mismatch_vecs += 1
            cluster_counts[(tuple(sorted(set(bad_fields))), root_family(v))] += 1

        # ---------------- 2) illegal-path exact agreement ----------------
        av_ev = rv(ad["exc_vld"])
        gv_ev = rv(g["exc_vld"])
        av_ec = rv(ad["exc_class"])
        gv_ec = rv(g["exc_class"])
        ill_bad = False
        if av_ev != gv_ev:
            ill_bad = True
            illegal_groups[("exc_vld", v["tag"], pattern_of(v))].add(
                v, idx, fmt_val(av_ev), fmt_val(gv_ev))
        if av_ec != gv_ec:
            ill_bad = True
            illegal_groups[("exc_class", v["tag"], pattern_of(v))].add(
                v, idx, fmt_val(av_ec), fmt_val(gv_ec))
        if not ill_bad:
            layer_illegal_ok[v["layer"]] += 1
        else:
            total_illegal_mismatch_vecs += 1

        # ---------------- 3) legacy advisory (backbone only) ----------------
        if av_ev != 0 or gv_ev != 0 or av_ev is None or gv_ev is None:
            continue
        legal_vecs += 1
        checks = legacy_checks_for(v, ad_luop)
        any_map = False
        any_bad = False
        for pipe, expected in checks:
            st = leg_stats[pipe]
            actual = r["legacy"][pipe]
            mapped = False
            this_bad = False
            for fld, expv in expected.items():
                if fld not in actual:
                    continue
                act = rv(actual[fld])
                if act is None:
                    st["xskip"] += 1
                    continue
                mapped = True
                if expv is not None and act != expv:
                    st["mism"] += 1
                    this_bad = True
                    leg_groups[(pipe, fld, v["tag"], pattern_of(v))].add(
                        v, idx, "exp=%s" % fmt_val(expv),
                        "act=%s" % fmt_val(act))
            if mapped:
                st["mapped"] += 1
                any_map = True
                if this_bad:
                    leg_bad_idx[pipe].add(idx)
                    any_bad = True
        if any_map:
            leg_mapped_any += 1
            av_oc = rv(ad_luop["op_class"])
            if av_oc in (OC["INT_ALU"], OC["INT_SHIFT"], OC["BITFIELD"]):
                leg_cat["alu"] += 1
            elif av_oc == OC["BRANCH"]:
                leg_cat["branch"] += 1
            elif av_oc == OC["LOAD"]:
                leg_cat["load"] += 1
            elif av_oc == OC["STORE_ADDR"]:
                leg_cat["store"] += 1
            if any_bad:
                leg_mismatch_vecs += 1

    for p in leg_pipes:
        leg_stats[p]["matched"] = (leg_stats[p]["mapped"] - len(leg_bad_idx[p]))

    # ---------------- report ----------------
    total_vecs = len(vectors)
    layers_present = sorted(layer_total.keys())
    mismatch_rate = (float(total_ag_mismatch_vecs) / total_vecs) if total_vecs else 0.0

    lines = []
    lines.append("# Lane A Three-Way Differential Report")
    lines.append("")
    lines.append("Generated by `core/tb/compare_lanea.py` from `vectors.hex`, "
                 "`rtl_out.jsonl`, `golden_out.jsonl`.")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("- Total vectors: **%d**" % total_vecs)
    lines.append("- Adapter-vs-golden mismatch vectors: **%d** (%.2f%%)" %
                 (total_ag_mismatch_vecs, 100.0 * mismatch_rate))
    lines.append("- Illegal-path (exc_vld/exc_class) exact-match mismatch vectors: "
                 "**%d** (%.2f%%)" %
                 (total_illegal_mismatch_vecs,
                  100.0 * (total_illegal_mismatch_vecs / float(total_vecs) if total_vecs else 0)))
    lines.append("- Whitelist entries (adjudicated): **%d** (starts empty)" %
                 len(WHITELIST))
    lines.append("- Legacy advisory backbone mapped vectors: **%d**; with >=1 "
                 "advisory mismatch: **%d**" %
                 (leg_mapped_any, leg_mismatch_vecs))
    lines.append("")
    lines.append("### Per-layer pass rates (adapter vs golden)")
    lines.append("")
    lines.append("| layer | total | adapter-vs-golden pass | rate | illegal-path pass | rate |")
    lines.append("|---:|---:|---:|---:|---:|---:|")
    for ly in layers_present:
        tot = layer_total[ly]
        ok = layer_ok[ly]
        iok = layer_illegal_ok[ly]
        lines.append("| L%d | %d | %d | %.2f%% | %d | %.2f%% |" % (
            ly, tot, ok, 100.0 * ok / tot if tot else 0.0,
            iok, 100.0 * iok / tot if tot else 0.0))
    lines.append("")

    lines.append("## Adapter vs Golden Mismatch Groups")
    lines.append("")
    lines.append("Grouped by `(field, opcode-family/tag, pattern)`; up to 5 examples each.")
    lines.append("Whitelist is EMPTY: every difference below is reported for adjudication.")
    lines.append("")
    if field_counts:
        lines.append("### Per-field mismatch counts")
        lines.append("")
        lines.append("| field | mismatch count |")
        lines.append("|---|---:|")
        for fld, cnt in sorted(field_counts.items(), key=lambda x: (-x[1], x[0])):
            lines.append("| %s | %d |" % (fld, cnt))
        lines.append("")
    else:
        lines.append("_No adapter-vs-golden field mismatches._")
        lines.append("")

    if cluster_counts:
        lines.append("### Root-cause clusters (vectors grouped by mismatching field set + family)")
        lines.append("")
        lines.append("| mismatching fields | family | vectors |")
        lines.append("|---|---|---:|")
        for (fset, fam), cnt in sorted(cluster_counts.items(),
                                       key=lambda kv: (-kv[1], kv[0][1], kv[0][0])):
            lines.append("| %s | %s | %d |" %
                         (", ".join(fset), fam, cnt))
        lines.append("")

    ag_sorted = sorted(ag_groups.items(),
                       key=lambda kv: (-kv[1].count, kv[0][0], kv[0][1], kv[0][2]))
    if mismatch_rate > 0.20 and ag_sorted:
        lines.append("### BUDGET STOP: >20% systematic mismatch")
        lines.append("")
        lines.append("Mismatch rate %.2f%% exceeds 20%%; reporting top-3 systematic "
                     "groups for adjudication instead of the full dump." %
                     (100.0 * mismatch_rate))
        lines.append("")
        show_groups = ag_sorted[:3]
    else:
        show_groups = ag_sorted

    for (fld, tag, pat), grp in show_groups:
        lines.append("### `%s` / `%s` / `%s` — count %d" %
                     (fld, tag, pat, grp.count))
        lines.append("")
        lines.append("- classification: needs adjudication (adapter-bug candidate / "
                     "golden-question; not whitelisted)")
        lines.append("- examples:")
        for ex in grp.examples:
            lines.append("  - idx=%d op=0x%08x len=%d role=%d ctx=[%s] tag=%s "
                         "adapter=%s golden=%s" %
                         (ex["idx"], ex["op"], ex["length4"], ex["role"],
                          ex["ctx"], ex["tag"], ex["av"], ex["gv"]))
        lines.append("")
    if mismatch_rate > 0.20 and len(ag_sorted) > 3:
        lines.append("_(%d other groups suppressed by budget; inspect JSONL for details.)_" %
                     (len(ag_sorted) - 3))
        lines.append("")

    lines.append("## Illegal-Path Agreement (mandatory exact match)")
    lines.append("")
    if illegal_groups:
        ill_sorted = sorted(illegal_groups.items(),
                            key=lambda kv: (-kv[1].count, kv[0][0], kv[0][1], kv[0][2]))
        lines.append("| field | tag | pattern | count | example idx / op | adapter | golden |")
        lines.append("|---|---|---|---:|---|---|---|")
        for (fld, tag, pat), grp in ill_sorted:
            ex = grp.examples[0]
            lines.append("| %s | %s | %s | %d | %d / 0x%08x | %s | %s |" %
                         (fld, tag, pat, grp.count, ex["idx"], ex["op"],
                          ex["av"], ex["gv"]))
        lines.append("")
        lines.append("Illegal-path mismatches are also included in the adapter-vs-golden "
                     "field counts above (exc_vld / exc_class).")
        lines.append("")
    else:
        lines.append("_Exact agreement on all vectors._")
        lines.append("")

    lines.append("## Whitelist and PROPOSED Representation Entries")
    lines.append("")
    lines.append("Adjudicated whitelist entries (currently **empty**):")
    if WHITELIST:
        for w in WHITELIST:
            lines.append("- `%s` — hits=%d — %s" %
                         (w["name"], whitelist_counts.get(w["name"], 0),
                          w["justification"]))
    else:
        lines.append("- _(none)_")
    lines.append("")
    lines.append("PROPOSED representation differences (orchestrator adjudicates; "
                 "not applied to pass/fail):")
    if PROPOSED:
        for pr in PROPOSED:
            lines.append("- **PROPOSED** `%s` — would cover %d field mismatches — %s" %
                         (pr["name"], proposal_counts.get(pr["name"], 0),
                          pr["justification"]))
    else:
        lines.append("- _(none proposed)_")
    lines.append("")

    lines.append("## Adapter vs Legacy Pipe0..4 (ADVISORY equivalence, backbone only)")
    lines.append("")
    lines.append("Mapping: rf-pipe-decoder-semantics.md tables for ALU, branch, "
                 "load-store backbone. AUIPC/pseudo-AUIPC excluded (legacy SPECIAL, "
                 "not ALU). Legacy x outputs are wildcard skips. This section is "
                 "informational only and does NOT gate Pass 1.")
    lines.append("")
    lines.append("- Legal vectors considered: %d" % legal_vecs)
    lines.append("- Mapped to backbone: %d (alu=%d, branch=%d, load=%d, store=%d)" %
                 (leg_mapped_any, leg_cat["alu"], leg_cat["branch"],
                  leg_cat["load"], leg_cat["store"]))
    lines.append("- Vectors with >=1 legacy advisory mismatch: %d" % leg_mismatch_vecs)
    lines.append("")
    lines.append("| pipe | mapped | matched | field mismatches | x-wildcard skips |")
    lines.append("|---|---:|---:|---:|---:|")
    for p in leg_pipes:
        s = leg_stats[p]
        lines.append("| %s | %d | %d | %d | %d |" %
                     (p, s["mapped"], s["matched"], s["mism"], s["xskip"]))
    lines.append("")
    if leg_groups:
        lines.append("### Legacy advisory mismatch groups")
        lines.append("")
        lg_sorted = sorted(leg_groups.items(),
                           key=lambda kv: (-kv[1].count, kv[0][0], kv[0][1],
                                           kv[0][2], kv[0][3]))
        cap = 80 if len(lg_sorted) > 80 else len(lg_sorted)
        for (pipe, fld, tag, pat), grp in lg_sorted[:cap]:
            lines.append("- `%s.%s` / %s / %s — count %d" %
                         (pipe, fld, tag, pat, grp.count))
            for ex in grp.examples[:2]:
                lines.append("  - idx=%d op=0x%08x len=%d role=%d %s %s" %
                             (ex["idx"], ex["op"], ex["length4"], ex["role"],
                              ex["av"], ex["gv"]))
        if len(lg_sorted) > cap:
            lines.append("- _(%d more legacy advisory groups omitted; inspect JSONL)_" %
                         (len(lg_sorted) - cap))
        lines.append("")
    else:
        lines.append("_No legacy advisory mismatches._")
        lines.append("")

    lines.append("## Verdict")
    lines.append("")
    verdict = []
    if total_ag_mismatch_vecs == 0 and total_illegal_mismatch_vecs == 0:
        verdict.append("PASS — zero adapter-vs-golden and illegal-path mismatch vectors")
    else:
        verdict.append("FAIL — %d adapter-vs-golden mismatch vectors (%d groups); "
                       "%d illegal-path mismatch vectors" %
                       (total_ag_mismatch_vecs, len(ag_groups),
                        total_illegal_mismatch_vecs))
        if mismatch_rate > 0.20:
            verdict.append("BUDGET STOP — mismatch rate %.2f%% > 20%%; see top-3 "
                           "systematic groups above for adjudication" %
                           (100.0 * mismatch_rate))
    lines.append("**VERDICT: " + "; ".join(verdict) + "**")
    lines.append("")

    with open(rep_path, "w") as f:
        f.write("\n".join(lines) + "\n")

    print("compare: total=%d ag_mismatch_vecs=%d (%.2f%%) groups=%d "
          "illegal_mismatch_vecs=%d legacy_mismatch_vecs=%d" %
          (total_vecs, total_ag_mismatch_vecs, 100.0 * mismatch_rate,
           len(ag_groups), total_illegal_mismatch_vecs, leg_mismatch_vecs))
    for (fld, tag, pat), grp in ag_sorted[:15]:
        print("  AG group [%s | %s | %s] count=%d" % (fld, tag, pat, grp.count))
    if leg_groups:
        lgs = sorted(leg_groups.items(), key=lambda kv: (-kv[1].count, kv[0]))
        for (pipe, fld, tag, pat), grp in lgs[:10]:
            print("  LEGACY group [%s.%s | %s | %s] count=%d" %
                  (pipe, fld, tag, pat, grp.count))
    print("report -> %s" % rep_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
