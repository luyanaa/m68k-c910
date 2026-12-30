#!/usr/bin/env python3
"""Machine-readable proposal for the NWISA v1.0 encoding catalog draft.

Status: DESIGN PROPOSAL for oracle review (not a freeze), amendment round.
Imports nwisa_spec.py read-only (via opcode_budget.py allocation); stdlib only.

Amendment resolutions encoded here:
  * B-1: X auxiliary fields PRIMARY = byte-aligned records (1 byte per
    predicate/guard/modifier field; adc/sbc = 2 bytes), contiguous across X
    syllables (cross-slot allowed-with-rule).  Hybrid lane_split
    (bits[4:0]=predicate, bits[7:5]=modifier fixed byte lane) is documented as
    the evaluated bounded-mux density option.  X demand overflow is a
    format-level ILLEGAL rule.
  * B-2: 16 formats include short X formats 96-OX, 128-O2X, 128-OXL and
    restored 96-OL (replacing four long formats).
  * B-3: CAPACITY exposes max_aux_bits_per_bundle, max_x_syllables, total slot
    budget rule, max ops/groups, with 13 catalog-derived and raiseable.
  * B-4: complete decoder legality rule list (incl. .so/AMO resolution:
    atomics allow .aq/.rl only per nwisa.md v0.4.1 §16.4 atomic row).
  * M-1: D table valid combos 68 (not uses 4 flag states); SIMM unsigned 0..7.
  * M-4: full 256-opcode aux demand/order table, field extraction rules,
    memory-offset category rule, unused-field rules, extended validations.

Run `python3 core/nwisa/analysis/catalog_draft.py` to validate and print JSON.
"""

from __future__ import annotations

import json
import os
import sys
from collections import OrderedDict

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))          # .../core
_SPEC_DIR = os.path.join(_CORE, "nwisa", "spec")
for _p in (_CORE, _SPEC_DIR, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nwisa_spec as SPEC  # noqa: E402

HEADER_BITS = 32
SYLLABLE_BITS = 32
FMT_BITS = 6
GRP_MASK_BITS = 15
HEADER_LAYOUT = OrderedDict([
    ("fmt", {"bits": [5, 0], "width": 6,
             "doc": "format number 0..63; this catalog uses 0..15"}),
    ("grp_mask", {"bits": [20, 6], "width": 15,
                  "doc": "bit j = group boundary after payload slot j; 0 at "
                         "X/L slots, 0 for slots >= payload_slots and for the "
                         "last payload slot; D slot boundary applies after both "
                         "halves (no half-slot boundary)"}),
    ("reserved", {"bits": [31, 21], "width": 11,
                  "doc": "reserved, must be 0 in v1.0 (format-level ILLEGAL)"}),
])

# Architecture capacity / resource contract (gate g + amendment B-3).
CAPACITY = OrderedDict([
    ("max_payload_slots", 15),
    ("total_slot_budget_rule", "nO + nD + nX + nL <= 15"),
    ("max_ops_per_bundle", 13),
    ("max_groups_per_bundle", 13),
    ("max_ops_per_group", 13),
    ("max_literal_slots", 8),
    ("max_x_syllables", 2),
    ("max_aux_bits_per_bundle", 64),
    ("max_aux_bytes_per_bundle", 8),
    ("aux_x_syllable_bits", 32),
    ("aux_x_syllable_bytes", 4),
    ("temp_window", 16),
    ("capacity_derivation",
     "max_ops_per_bundle=13 is catalog-derived (current max nO+2nD=13 across "
     "formats), raiseable in future v1.x with new formats/capacity version; "
     "13 vs 15 has no hardware width difference (grp_mask already 15 slots; "
     "fault-slot index 0..12 vs 0..14 both fit 4 bits) but freezing 15 now "
     "would advertise capacity with no v1.0 format and create a 14-15-op "
     "checker-legal/unencodable gap. max_x_syllables=2 is catalog-derived "
     "(max nX=2); max_aux_bits_per_bundle=32*2=64, max_aux_bytes=4*2=8; "
     "raiseable only with a future capacity/format version."),
    ("checker_contract",
     "LogicalProvider/checker (later lane) MUST reject/report NO_FIT when a "
     "bundle exceeds max_ops_per_bundle, max_groups_per_bundle, "
     "max_ops_per_group, max_literal_slots, max_x_syllables, "
     "max_aux_bits_per_bundle (or max_aux_bytes_per_bundle in byte-aligned "
     "mode), or total payload slot budget. Capacity bounds are necessary, "
     "not sufficient: format-fit remains a catalog query (E_FORMAT_NO_FIT)."),
])

# Canonical slot order O^a D^b X^c L^d.  Amendment B-2 format list (16 entries):
# short 96/128 formats restored, four long formats dropped (see design doc).
# (fmt_id, nO, nD, nX, nL, note)
FORMAT_SPECS = [
    (0, 1, 0, 0, 0, "64b O no-L"),
    (1, 1, 0, 0, 1, "96b OL restored short"),
    (2, 1, 0, 1, 0, "96b OX short aux"),
    (3, 3, 0, 0, 0, "128b O3 no-L"),
    (4, 1, 0, 0, 2, "128b OL2 >=2L"),
    (5, 2, 0, 1, 0, "128b O2X short aux no-L"),
    (6, 1, 0, 1, 1, "128b OXL short aux+lit"),
    (7, 5, 1, 1, 0, "256b O5DX no-L aux"),
    (8, 4, 0, 1, 2, "256b O4X L2 aux >=2L"),
    (9, 8, 2, 1, 0, "384b O8D2X no-L aux"),
    (10, 6, 2, 1, 2, "384b O6D2X L2 aux >=2L"),
    (11, 10, 0, 1, 3, "480b O10X L3 aux"),
    (12, 13, 0, 2, 0, "512b O13X2 no-L aux"),
    (13, 10, 0, 1, 4, "512b O10X L4 aux >=2L"),
    (14, 13, 0, 1, 1, "512b O13X L1 aux"),
    (15, 12, 0, 1, 2, "512b O12X L2 aux"),
]

# D8 half-syllable (16 bits) layout and tables.
D_HALF_LAYOUT = OrderedDict([
    ("opcode", {"bits": [15, 12], "width": 4}),
    ("A", {"bits": [11, 9], "width": 3,
           "role": "dst GPR r0-7; no TEMP/PRED/SIMM"}),
    ("B", {"bits": [8, 6], "width": 3,
           "role": "src1 GPR r0-7 or SIMM 0-7 by flags.B_imm"}),
    ("C", {"bits": [5, 3], "width": 3,
           "role": "src2/shift GPR r0-7 or SIMM 0-7 by flags.C_imm; must be "
                   "0 and C_imm=0 for not"}),
    ("flags", {"bits": [2, 0], "width": 3,
               "role": "bit2=size(0=.w,1=.d), bit1=B_is_imm, bit0=C_is_imm"}),
])
D_OPCODE_TABLE = OrderedDict([
    (0, "add"), (1, "sub"), (2, "and"), (3, "or"), (4, "xor"),
    (5, "not"), (6, "sll"), (7, "srl"), (8, "sra"),
])
D_RESERVED_OPCODES = list(range(9, 16))
D_FLAGS = "bit2 size (0=.w,1=.d); bit1 B_is_imm; bit0 C_is_imm"
D_IMM_DOMAIN = [0, 7]  # unsigned 3-bit SIMM; R5' signed domain is A6-only
D_VALID_COMBOS = 68    # 8 funcs*8 + not(4 flag states: C_imm must 0)
D_FLAG_STATES = {"normal": 8, "not": 4}

# Auxiliary record fields (bit widths) and byte-aligned layout (B-1 PRIMARY).
AUX_FIELD_BITS = OrderedDict([
    ("guard_predicate", {"bits": 5, "domain": "p0..p31; p0 = unconditional",
                         "byte_width": 1,
                         "byte_layout": "bits[4:0]=p index, bits[7:5]=0"}),
    ("sel_pq", {"bits": 5, "domain": "p0..p31",
                "byte_width": 1,
                "byte_layout": "bits[4:0]=p index, bits[7:5]=0"}),
    ("carry_cout", {"bits": 5, "domain": "p1..p31; p0 -> format ILLEGAL",
                    "byte_width": 1,
                    "byte_layout": "bits[4:0]=p index, bits[7:5]=0"}),
    ("carry_cin", {"bits": 5, "domain": "p0..p31; p0 legal (+1 carry)",
                   "byte_width": 1,
                   "byte_layout": "bits[4:0]=p index, bits[7:5]=0"}),
    ("modifier", {"bits": 3,
                  "domain": "bit2=be, bits[1:0] ord 0=none,1=aq,2=rl,3=so",
                  "byte_width": 1,
                  "byte_layout": "bits[2:0]=modifier, bits[7:3]=0"}),
])

# X field extraction / cross-X-slot / overflow rules (B-1, B-4).
X_FIELD_MODES = OrderedDict([
    ("byte_aligned", OrderedDict([
        ("status", "PRIMARY (oracle B-1 path b)"),
        ("record_widths", "guard/pq/cout/cin/mod = 1 byte; adc/sbc = 2 bytes "
                          "(cout then cin)"),
        ("allocation_order",
         "program order over O slots (D slots aux demand 0); byte offset for "
         "an op = sum of prior ops' aux_bytes; each opcode's aux byte demand "
         "is in OPCODE_TABLE[opcode].aux_bytes"),
        ("cross_x_slot_policy",
         "ALLOWED-WITH-RULE: X syllables in a format are concatenated into a "
         "contiguous byte array of 4*nX bytes (X0 byte0..3, X1 byte0..3...). "
         "A 2-byte adc/sbc record may straddle the X0/X1 boundary; no field "
         "may extend past byte 4*nX-1; single-byte records never straddle."),
        ("overflow_rule",
         "if sum(aux_bytes over ops) > 4*nX => format-level ILLEGAL"),
        ("decode_cost",
         "byte-index prefix sum over <=13 O slots (~4-level adder tree) + "
         "<=8:1 byte-lane mux (3 levels) + fixed bit slices (no variable "
         "bit shift); total ~7 levels, bounded"),
    ])),
    ("lane_split", OrderedDict([
        ("status", "HYBRID evaluated (fixed byte lanes, bit-packed within lane)"),
        ("lane_layout",
         "each X byte lane: bits[4:0] = predicate/guard field (5b), "
         "bits[7:5] = modifier field (3b); one predicate stream and one "
         "modifier stream with independent ordinal indices; lane index = "
         "ordinal // 4; a lane may hold one predicate and one modifier field "
         "simultaneously"),
        ("overflow_rule",
         "n_pred_fields > 4*nX OR n_mod_fields > 4*nX => format-level ILLEGAL"),
        ("decode_cost",
         "two independent prefix counts + <=8:1 byte-lane mux + fixed bit "
         "slices; bounded, same mux depth as byte_aligned"),
    ])),
    ("bitpacked_legacy", OrderedDict([
        ("status", "LEGACY measurement reference only (REJECTED: variable "
                   "field positions ~10-12 mux levels)"),
        ("overflow_rule",
         "sum(aux_bits over ops) > 32*nX => format-level ILLEGAL"),
    ])),
])

# Literal / LIT-ref rules (gate c).
LITERAL_RULES = OrderedDict([
    ("lit_ref_layout",
     "Scheme A6 cat10 bit4=1 (remaining 4 bits): bit3=width(0=32b,1=64b), "
     "bits[2:0]=base slot index 0..7"),
    ("max_literal_slots", 8),
    ("pair_alignment",
     "64-bit literal starts at an even L-slot index 2k and occupies "
     "slots 2k (low word) and 2k+1 (high word); decoder ILLEGAL if odd or "
     "if index+1 >= nL; width=0 requires index < nL"),
    ("word_order", "low 32 bits in first (even) slot, high 32 bits in next; "
                   "always little-endian word order independent of .be"),
    ("width_canonical",
     "encoder rule: value in signed32 range [-2^31,2^31-1] must use 32-bit "
     "literal (sign-extended); value outside signed32 must use 64-bit pair"),
    ("non_canonical_64_decoder_rule",
     "decoder MUST accept and decode any aligned width=1 pair as full 64-bit "
     "value (low/high words), even if value fits signed32; non-canonical "
     "64-bit encoding is legal-to-decode, encoder MUST canonicalize"),
    ("dedup",
     "bundle-scope dedup by canonical 64-bit value+width; a value that fits "
     "signed32 can never occupy a 64-bit pair in canonical output; 64-bit "
     "pairs allocated first at even indices then 32-bit literals; multiple "
     "operand bytes may reference the same base slot index"),
    ("ref_semantics",
     "index is base L-slot index within the bundle's trailing L region; "
     "32-bit ref points to one slot, 64-bit ref to aligned pair start; "
     "literal slots are not operations and do not count in fault-slot order"),
    ("unreferenced_l_slots",
     "L slots not referenced by any LIT-ref in the bundle are unused padding "
     "and MUST be 0x00000000; nonzero => format-level ILLEGAL (DLC-13)"),
    ("w_unsigned32_scope",
     "32-bit literal sign-extends per §16.3; .w operation truncation makes "
     "an unsigned-32 constant low32-equivalent to a signed32 literal; this "
     "assembler normalization is OPTIONAL and does not alter decoder "
     "semantics (decoder always sign-extends 32-bit literals)"),
])

# Memory operand category statement + unused-field rules (M-4).
OPERAND_CATEGORY_RULES = OrderedDict([
    ("mem_offset",
     "memory base+imm12 offset operand byte is SIMM (if value in [-32,31]) or "
     "LIT-ref (32-bit literal for imm12 values outside signed6 domain); it is "
     "NEVER GPR or TEMP; base/index operands are GPR only (never TEMP/SIMM)"),
    ("mem_imm12_out_of_range",
     "offset outside [-2048,2047] is checker/assembly error before encoding; "
     "in-range offset outside [-32,31] uses a 32-bit literal (LIT-ref)"),
    ("unused_o_operand_bytes",
     "O syllable always has opA/opB/opC 8-bit fields; unused operand bytes "
     "for opcodes using <3 bytes MUST be 0x00 or decoder reports format-level "
     "ILLEGAL; OPCODE_TABLE[opcode].o_operand_bytes gives expected count"),
    ("o_operand_bytes_expected",
     "computed from spec operand signatures + MEM expansion (base_imm/base_idx "
     "=2 bytes, base_only=1), excluding aux-moved predicate fields (sel pq, "
     "carry cout/cin)"),
])

D_DECODER_RULES = OrderedDict([
    ("D_opcode_9_15", "reserved D opcode 9..15 => format-level ILLEGAL"),
    ("D_A_always_gpr", "A field always GPR r0-7; no category bits"),
    ("D_B_C_form", "B/C are GPR r0-7 when *_imm=0, SIMM unsigned 0..7 when 1"),
    ("D_not_fields", "not: C field must be 0 AND flags.C_imm must be 0; "
                     "otherwise format-level ILLEGAL (valid combos 4 vs 8)"),
    ("D_group_mask", "D slot two halves share one group; no half-slot "
                     "grp_mask bit; canonical order low half then high half"),
    ("D_fault_slots", "D halves count as two program-order operations and "
                      "each has its own fault-slot index (low before high)"),
])

# Complete decoder-legality rule list (B-4).  Error class "F" = format-level
# ILLEGAL (decoder MUST reject); "C" = canonical/encoder-only (decoder accepts).
DECODER_LEGALITY_RULES = [
    {"id": "DLC-01", "class": "F",
     "rule": "fmt field >= number of allocated catalog formats (16) or "
             "reserved fmt code => ILLEGAL"},
    {"id": "DLC-02", "class": "F",
     "rule": "header reserved bits[31:21] != 0 => ILLEGAL"},
    {"id": "DLC-03", "class": "F",
     "rule": "LIT-ref width=0: base index must be < nL of selected format; "
             "otherwise ILLEGAL"},
    {"id": "DLC-04", "class": "F",
     "rule": "LIT-ref width=1: index must be even, index+1 < nL; otherwise "
             "ILLEGAL (pair alignment/range)"},
    {"id": "DLC-05", "class": "C",
     "rule": "non-canonical 64-bit literal (value fits signed32): decoder "
             "MUST accept/decode full 64-bit pair (lo,hi), not reject; encoder "
             "canonicalizes to 32-bit"},
    {"id": "DLC-06", "class": "F",
     "rule": "unused O operand bytes (opcode uses <3 bytes) must be 0x00; "
             "nonzero => ILLEGAL"},
    {"id": "DLC-07", "class": "F",
     "rule": "cmp pair destination pd must be even in p2..p30 (p0/odd => "
             "ILLEGAL); pair write pd/pd+1 atomic"},
    {"id": "DLC-08", "class": "F",
     "rule": "predicate-logic single destination pd (pand/por/pxor/pnot/pmov) "
             "must be p1..p31; p0 => ILLEGAL"},
    {"id": "DLC-09", "class": "F",
     "rule": "carry cout aux field must be p1..p31 (p0 => ILLEGAL); cin may "
             "be p0 (legal +1); guard/sel pq may be p0 (unconditional/legal)"},
    {"id": "DLC-10", "class": "F",
     "rule": "illegal modifier combos: atomic opcode with modifier record "
             "bit be=1 OR ord=3(.so) => ILLEGAL; atomics allow ord in {none, "
             "aq, rl} only; load/store allow all 8 be x ord combos"},
    {"id": "DLC-11", "class": "F",
     "rule": "X demand overflow: byte_aligned sum aux_bytes > 4*nX; "
             "lane_split nPred>4*nX or nMod>4*nX; legacy bitpacked sum bits > "
             "32*nX => ILLEGAL"},
    {"id": "DLC-12", "class": "F",
     "rule": "grp_mask bits at X or L slot positions must be 0; bits for slot "
             ">= payload_slots must be 0; bit for last payload slot must be 0 "
             "(no trailing empty group); otherwise ILLEGAL"},
    {"id": "DLC-13", "class": "F",
     "rule": "unused/reserved bits must be 0: X field high bits (pred "
             "byte[7:5], modifier byte[7:3]), unused X bytes beyond consumed "
             "demand, unreferenced L slots, D unused C field/flags for not; "
             "nonzero => ILLEGAL"},
    {"id": "DLC-14", "class": "F",
     "rule": "D opcodes 9..15 reserved => ILLEGAL; D operands only GPR r0-7 "
             "or SIMM0-7 per B_imm/C_imm"},
    {"id": "DLC-15", "class": "F",
     "rule": "format capacity invariants (nO+nD+nX+nL <=15, nO+2nD<=13, "
             "nX<=2, nL<=8) verified by catalog validation; decoder uses "
             "format table only"},
    {"id": "DLC-16", "class": "F",
     "rule": ".so-on-atomic resolution: nwisa.md v0.4.1 §16.4 atomic row "
             "permits .aq/.rl only and excludes .be; .so is not listed in the "
             "atomic row, matching nwisa_spec modifiers=(aq,rl); restrictive "
             "reading is authoritative — atomics get aq/rl only, .so only "
             "load/store; .be disallowed on atomics"},
]


def _opcode_table():
    """Full 256-entry per-opcode aux demand/order table (M-4)."""
    import opcode_budget as OB
    entries, used = OB.allocate_opcodes()
    by_code = {e["opcode"]: e for e in entries}
    table = []
    for code in range(256):
        if code >= used:
            table.append({
                "opcode": code,
                "range": "free_reserved",
                "mnemonic": None, "size": None, "cond": None, "family": None,
                "aux_fields": [],
                "aux_bytes": 0,
                "aux_bits_bitpacked": 0,
                "aux_bits_bytealigned": 0,
                "o_operand_bytes": 0,
                "note": "reserved for future V/M/A extensions",
            })
            continue
        e = by_code[code]
        mn = e["mnemonic"]
        rng = e["range"]
        fields = []
        if rng == "guard_variant":
            fields = [("guard_predicate", 5, 1)]
        elif rng == "modifier_variant":
            fields = [("modifier", 3, 1)]
        elif mn == "sel":
            fields = [("sel_pq", 5, 1)]
        elif mn in ("add.c", "sub.c"):
            fields = [("carry_cout", 5, 1)]
        elif mn in ("adc", "sbc"):
            fields = [("carry_cout", 5, 1), ("carry_cin", 5, 1)]
        spec_entry = SPEC.OP_BY_MNEMONIC[mn]
        o_bytes = _o_operand_bytes(spec_entry, mn)
        table.append({
            "opcode": code,
            "range": rng,
            "mnemonic": mn,
            "size": e["size"],
            "cond": e["cond"],
            "family": e["family"],
            "aux_fields": [
                {"order": i, "name": n, "bits": b, "byte_width": bw,
                 "byte_layout": AUX_FIELD_BITS[n]["byte_layout"],
                 "domain": AUX_FIELD_BITS[n]["domain"]}
                for i, (n, b, bw) in enumerate(fields)
            ],
            "aux_bytes": sum(bw for _n, _b, bw in fields),
            "aux_bits_bitpacked": sum(b for _n, b, _bw in fields),
            "aux_bits_bytealigned": 8 * sum(bw for _n, _b, bw in fields),
            "o_operand_bytes": o_bytes,
            "note": "",
        })
    return table


def _o_operand_bytes(entry, mnemonic):
    """Expected O operand-byte count for an opcode (M-4)."""
    n = 0
    for opnd in entry["operands"]:
        kinds = opnd["kinds"]
        if SPEC.KIND_MEM in kinds:
            modes = opnd.get("addr_modes", ())
            n += 1 if modes == ("base_only",) else 2
        else:
            n += 1
    # aux-moved predicate operands are not O bytes
    if mnemonic == "sel":
        n -= 1
    elif mnemonic in ("add.c", "sub.c"):
        n -= 1
    elif mnemonic in ("adc", "sbc"):
        n -= 2
    return n


def make_formats(specs=None):
    specs = specs or FORMAT_SPECS
    out = []
    for fid, a, b, c, d, note in specs:
        slots = ["O"] * a + ["D"] * b + ["X"] * c + ["L"] * d
        payload = len(slots)
        offsets = []
        for i, kind in enumerate(slots):
            lo = HEADER_BITS + SYLLABLE_BITS * i
            offsets.append({"slot": i, "kind": kind,
                            "bit_lo": lo, "bit_hi": lo + SYLLABLE_BITS - 1})
        out.append({
            "fmt": fid,
            "name": "%db-%s" % (HEADER_BITS + SYLLABLE_BITS * payload,
                                "".join(slots)),
            "slots": slots,
            "slot_bit_offsets": offsets,
            "nO": a, "nD": b, "nX": c, "nL": d,
            "payload_slots": payload,
            "bundle_bits": HEADER_BITS + SYLLABLE_BITS * payload,
            "max_ops": a + 2 * b,
            "aux_bits_capacity": 32 * c,
            "aux_bytes_capacity": 4 * c,
            "literal_words_capacity": d,
            "note": note,
        })
    return out


def validate_catalog(specs=None, capacity=None):
    """Return list of error strings (empty = valid). Extended M-4 checks."""
    cap = capacity or CAPACITY
    errs = []
    specs = specs or FORMAT_SPECS
    if len(specs) > 64:
        errs.append("format count %d exceeds 6-bit field (64)" % len(specs))
    ids = [s[0] for s in specs]
    if len(set(ids)) != len(ids):
        errs.append("duplicate format ids")
    if any(i < 0 or i > 63 for i in ids):
        errs.append("format id outside 0..63")
    # CAPACITY self-consistency
    if cap["max_payload_slots"] != 15:
        errs.append("max_payload_slots must equal grp_mask width 15")
    if cap["max_aux_bits_per_bundle"] != \
            cap["aux_x_syllable_bits"] * cap["max_x_syllables"]:
        errs.append("max_aux_bits_per_bundle != 32 * max_x_syllables")
    if cap["max_aux_bytes_per_bundle"] != \
            cap["aux_x_syllable_bytes"] * cap["max_x_syllables"]:
        errs.append("max_aux_bytes_per_bundle != 4 * max_x_syllables")
    if cap["max_ops_per_bundle"] > cap["max_payload_slots"]:
        errs.append("max_ops_per_bundle > max_payload_slots")
    if cap["max_groups_per_bundle"] > cap["max_payload_slots"]:
        errs.append("max_groups_per_bundle > max_payload_slots")
    if cap["max_ops_per_group"] > cap["max_ops_per_bundle"]:
        errs.append("max_ops_per_group > max_ops_per_bundle")
    if cap["max_x_syllables"] > cap["max_payload_slots"]:
        errs.append("max_x_syllables > max_payload_slots")
    if cap["max_literal_slots"] > 8:
        errs.append("max_literal_slots > LIT-ref 3-bit index capacity 8")
    formats = make_formats(specs)
    for f in formats:
        if f["payload_slots"] < 1:
            errs.append("fmt %d: empty payload" % f["fmt"])
        if f["payload_slots"] > cap["max_payload_slots"]:
            errs.append("fmt %d: payload slots %d > %d"
                        % (f["fmt"], f["payload_slots"],
                           cap["max_payload_slots"]))
        if f["nO"] + f["nD"] + f["nX"] + f["nL"] > cap["max_payload_slots"]:
            errs.append("fmt %d: violates total slot budget rule" % f["fmt"])
        if f["max_ops"] > cap["max_ops_per_bundle"]:
            errs.append("fmt %d: max ops %d > architecture cap %d"
                        % (f["fmt"], f["max_ops"], cap["max_ops_per_bundle"]))
        if f["nL"] > cap["max_literal_slots"]:
            errs.append("fmt %d: nL %d > literal index cap %d"
                        % (f["fmt"], f["nL"], cap["max_literal_slots"]))
        if f["nX"] > cap["max_x_syllables"]:
            errs.append("fmt %d: nX %d > max_x_syllables %d"
                        % (f["fmt"], f["nX"], cap["max_x_syllables"]))
        if f["aux_bits_capacity"] > cap["max_aux_bits_per_bundle"]:
            errs.append("fmt %d: aux capacity %d > max_aux_bits_per_bundle "
                        "%d" % (f["fmt"], f["aux_bits_capacity"],
                                cap["max_aux_bits_per_bundle"]))
        if f["aux_bytes_capacity"] > cap["max_aux_bytes_per_bundle"]:
            errs.append("fmt %d: aux byte capacity %d > max_aux_bytes %d"
                        % (f["fmt"], f["aux_bytes_capacity"],
                           cap["max_aux_bytes_per_bundle"]))
        order = {"O": 0, "D": 1, "X": 2, "L": 3}
        seq = [order[s] for s in f["slots"]]
        if seq != sorted(seq):
            errs.append("fmt %d: slots not canonical O^a D^b X^c L^d" % f["fmt"])
    # capacity maxima must match catalog maxima (no phantom advertised cap)
    if formats:
        max_ops = max(f["max_ops"] for f in formats)
        if max_ops != cap["max_ops_per_bundle"]:
            errs.append("capacity max_ops_per_bundle=%d != catalog max %d"
                        % (cap["max_ops_per_bundle"], max_ops))
        max_x = max(f["nX"] for f in formats)
        if max_x != cap["max_x_syllables"]:
            errs.append("capacity max_x_syllables=%d != catalog max %d"
                        % (cap["max_x_syllables"], max_x))
        max_aux_bits = max(f["aux_bits_capacity"] for f in formats)
        if max_aux_bits != cap["max_aux_bits_per_bundle"]:
            errs.append("capacity max_aux_bits_per_bundle=%d != catalog max %d"
                        % (cap["max_aux_bits_per_bundle"], max_aux_bits))
    # Gate (f) coverage: explicit no-L / >=2-L for the five classic classes.
    for size in (64, 128, 256, 384, 512):
        at_size = [f for f in formats if f["bundle_bits"] == size]
        if not at_size:
            errs.append("coverage: no format at %d bits" % size)
            continue
        if not any(f["nL"] == 0 for f in at_size):
            errs.append("coverage: %d bits has no no-L format" % size)
        if size != 64 and not any(f["nL"] >= 2 for f in at_size):
            errs.append("coverage: %d bits has no >=2-L format" % size)
    if not any(f["nX"] > 0 for f in formats):
        errs.append("coverage: no auxiliary X syllable format")
    if not any(f["nX"] > 0 and f["nL"] >= 2 for f in formats):
        errs.append("coverage: no format combining X aux and >=2 L")
    if not any(f["bundle_bits"] <= 128 and f["nX"] > 0 for f in formats):
        errs.append("coverage: no short X format <=128b (B-2)")
    return errs


def legal_length_set(formats=None):
    formats = formats or make_formats()
    mechanism = [HEADER_BITS + SYLLABLE_BITS * n for n in range(1, 16)]
    catalog = sorted({f["bundle_bits"] for f in formats})
    return {"mechanism_lengths": mechanism, "v1_catalog_lengths": catalog}


def catalog_to_dict():
    formats = make_formats()
    optable = _opcode_table()
    return OrderedDict([
        ("status", "DESIGN PROPOSAL - amendment round - not a freeze"),
        ("spec_version_imported", "nwisa-v0.4.1-semantic-freeze"),
        ("header", dict(HEADER_LAYOUT)),
        ("capacity", dict(CAPACITY)),
        ("formats", formats),
        ("d_half_syllable", {"layout": dict(D_HALF_LAYOUT),
                             "opcode_table": dict(D_OPCODE_TABLE),
                             "reserved_opcodes": D_RESERVED_OPCODES,
                             "flags": D_FLAGS,
                             "sim_imm_domain": D_IMM_DOMAIN,
                             "valid_combos": D_VALID_COMBOS,
                             "flag_states": D_FLAG_STATES,
                             "not_rule": D_DECODER_RULES["D_not_fields"],
                             "group_mask": D_DECODER_RULES["D_group_mask"]}),
        ("aux_syllable", {"field_bits": dict(AUX_FIELD_BITS),
                          "x_modes": dict(X_FIELD_MODES),
                          "primary_x_mode": "byte_aligned",
                          "o_operand_map": {
                              "default": "opA=operand0, opB=operand1, "
                                         "opC=operand2",
                              "sel": "opA=rd, opB=ra, opC=rb; pq aux 5b",
                              "add.c/sub.c": "opA=rd, opB=ra, opC=rb; cout "
                                             "aux 5b",
                              "adc/sbc": "opA=rd, opB=ra, opC=rb; cout aux "
                                         "byte0 5b, cin aux byte1 5b",
                              "guarded_op": "opA/B/C normal; guard aux byte "
                                            "5b",
                              "modifier_op": "opA/B/C normal; modifier aux "
                                             "byte 3b",
                          }}),
        ("literal_rules", dict(LITERAL_RULES)),
        ("operand_category_rules", dict(OPERAND_CATEGORY_RULES)),
        ("d_decoder_rules", dict(D_DECODER_RULES)),
        ("decoder_legality_rules", DECODER_LEGALITY_RULES),
        ("opcode_table_256", optable),
        ("length_set", legal_length_set()),
        ("validation_errors", validate_catalog()),
    ])


def main():
    errs = validate_catalog()
    if errs:
        sys.stderr.write("CATALOG DRAFT VALIDATION FAIL:\n  " +
                         "\n  ".join(errs) + "\n")
        return 1
    sys.stdout.write(json.dumps(catalog_to_dict(), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
