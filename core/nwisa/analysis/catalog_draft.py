#!/usr/bin/env python3
"""Machine-readable proposal for the NWISA v1.0 encoding catalog draft.

Status: DESIGN PROPOSAL for oracle review (not a freeze).  Consumed by
density_v1.py and intended to be consumable by a future FormatCatalog
provider (core/nwisa/spec/formats/catalog.py).  Imports nwisa_spec.py
read-only; stdlib only.

Covers v0.4.1 sec 8 Q1 gates (a)-(g):
  (a)/(b) shared 32-bit auxiliary syllable X with bit-packed fields
          (guard 5b, predicate extras 5b/10b, modifiers 3b), plus opcode
          presence variants for guard/modifiers;
  (c) literal pool: LIT-ref 4-bit payload = width(1)+slot-index(3),
      64-bit literals occupy an even-aligned trailing L slot pair,
      low word first, canonical width/dedup rule;
  (d) D8 half-syllable: 4-bit opcode + 3x3-bit operands + 3-bit flags
      (size, B_imm, C_imm); operand fields are GPR r0-7 or SIMM 0-7;
      grammar: both halves of a D syllable share one group (grp_mask bit
      applies at syllable boundary only);
  (e) 8-bit opcode budget generated in opcode_budget.py
      (114 base + 20 guard-presence + 44 modifier-presence = 178 / 256);
  (f) 16-entry catalog covering no-L and >=2-L formats for 64/128/256/384/512,
      explicit relation: mechanism allows N=1..15; v1.0 legal length set is
      exactly the catalog entry length set;
  (g) architecture capacity limits: max_ops_per_bundle=13,
      max_groups_per_bundle=13, max_ops_per_group=13 (T4 factual cap 13).

Run `python3 core/nwisa/analysis/catalog_draft.py` to validate and print JSON.
"""

from __future__ import annotations

import json
import sys
from collections import OrderedDict

HEADER_BITS = 32
SYLLABLE_BITS = 32
FMT_BITS = 6
GRP_MASK_BITS = 15
HEADER_LAYOUT = OrderedDict([
    ("fmt", {"bits": [5, 0], "width": 6,
             "doc": "format number 0..63; this catalog uses 0..15"}),
    ("grp_mask", {"bits": [20, 6], "width": 15,
                  "doc": "bit j = group boundary after payload slot j; "
                         "X/L slots must be 0; D slot boundary after both halves"}),
    ("reserved", {"bits": [31, 21], "width": 11,
                  "doc": "reserved, must be 0 in v1.0"}),
])

# Architecture capacity freeze proposal (gate g).
CAPACITY = OrderedDict([
    ("max_payload_slots", 15),
    ("max_ops_per_bundle", 13),
    ("max_groups_per_bundle", 13),
    ("max_ops_per_group", 13),
    ("max_literal_slots", 8),
    ("temp_window", 16),
])

# Canonical slot order in a format: O^a D^b X^c L^d.
#   O: 32-bit ordinary operation syllable (8-bit opcode + 3 operand bytes)
#   D: 32-bit duplex syllable (two 16-bit halves = 2 ops)
#   X: 32-bit auxiliary field pool (bit-packed fields, 0 ops, 0 group bits)
#   L: 32-bit trailing literal word (0 ops)
# Entry tuple = (format_id, nO, nD, nX, nL, notes).
FORMAT_SPECS = [
    # 16-entry draft (R4 12-16 layout band; 6-bit fmt uses 16/64 codes).
    # Selected by measured density pressure over the V0-E2 mixes; explicitly
    # covers no-L and >=2-L formats at 64/128/256/384/512 and X+X+L carriers.
    (0, 1, 0, 0, 0, "64b O no-L"),
    (1, 3, 0, 0, 0, "128b O3 no-L"),
    (2, 1, 0, 0, 2, "128b OL2 >=2L"),
    (3, 5, 1, 1, 0, "256b O5DX no-L aux"),
    (4, 4, 0, 1, 2, "256b O4X L2 aux >=2L"),
    (5, 8, 2, 1, 0, "384b O8D2X no-L aux"),
    (6, 6, 2, 1, 2, "384b O6D2X L2 aux >=2L"),
    (7, 10, 0, 1, 3, "480b O10X L3 aux"),
    (8, 9, 2, 1, 2, "480b O9D2X L2 aux >=2L"),
    (9, 13, 0, 2, 0, "512b O13X2 no-L aux"),
    (10, 10, 0, 1, 4, "512b O10X L4 aux >=2L"),
    (11, 10, 1, 1, 3, "512b O10DX L3 aux"),
    (12, 11, 0, 1, 3, "512b O11X L3 aux"),
    (13, 7, 3, 1, 4, "512b O7D3X L4 aux >=2L"),
    (14, 13, 0, 1, 1, "512b O13X L1 aux"),
    (15, 12, 0, 1, 2, "512b O12X L2 aux"),
]

# D8 half-syllable (16 bits) layout and tables.
D_HALF_LAYOUT = OrderedDict([
    ("opcode", {"bits": [15, 12], "width": 4}),
    ("A", {"bits": [11, 9], "width": 3, "role": "dst GPR r0-7"}),
    ("B", {"bits": [8, 6], "width": 3, "role": "src1: GPR r0-7 or SIMM0-7"}),
    ("C", {"bits": [5, 3], "width": 3, "role": "src2/shift: GPR r0-7 or SIMM0-7"}),
    ("flags", {"bits": [2, 0], "width": 3,
               "role": "bit2=size(0=.w,1=.d), bit1=B_is_imm, bit0=C_is_imm"}),
])
D_OPCODE_TABLE = OrderedDict([
    (0, "add"), (1, "sub"), (2, "and"), (3, "or"), (4, "xor"),
    (5, "not"), (6, "sll"), (7, "srl"), (8, "sra"),
])
D_RESERVED_OPCODES = list(range(9, 16))
D_FLAGS = "bit2 size (0=.w,1=.d); bit1 B_is_imm; bit0 C_is_imm"
D_IMM_DOMAIN = [0, 7]  # 3-bit unsigned; deliberate D-local rule

# Operand routing for wide / predicate-extra operations (gates a, b).
# O syllable carries opA/opB/opC (8-bit operand bytes); extra fields go to X.
AUX_FIELD_BITS = OrderedDict([
    ("guard_predicate", {"bits": 5, "domain": "p0..p31; p0 = unconditional"}),
    ("sel_pq", {"bits": 5, "domain": "p0..p31"}),
    ("carry_cout", {"bits": 5, "domain": "p1..p31 (p0 illegal, format-illegal)"}),
    ("carry_cin", {"bits": 5, "domain": "p0..p31 (p0 legal = +1)"}),
    ("modifier", {"bits": 3,
                  "domain": "bit2=be, bits[1:0] ord: 0=none,1=aq,2=rl,3=so"}),
])
OPCODE_AUX_DEMAND_BITS = OrderedDict([
    ("guard_variant_alu_or_cf", 5),
    ("sel", 5),
    ("add_c_or_sub_c", 5),
    ("adc_or_sbc", 10),
    ("modifier_variant_mem_or_atomic", 3),
    ("all_other_opcodes", 0),
])
O_OPERAND_MAP = OrderedDict([
    ("default", "opA=operand0, opB=operand1, opC=operand2; memory MEM "
                "expands to base byte + offset/index byte"),
    ("sel", "opA=rd, opB=ra, opC=rb; pq in X (5b)"),
    ("add.c/sub.c", "opA=rd, opB=ra, opC=rb; cout in X (5b)"),
    ("adc/sbc", "opA=rd, opB=ra, opC=rb; cout then cin in X (5b+5b)"),
    ("guarded_op", "opA/B/C as normal; guard predicate in X (5b)"),
    ("modifier_op", "opA/B/C as normal; be+ordering in X (3b)"),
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
     "if index+1 >= nL"),
    ("word_order", "low 32 bits in first (even) slot, high 32 bits in next; "
                   "always little-endian word order independent of .be"),
    ("width_canonical",
     "value in signed32 range [-2^31,2^31-1] must use 32-bit literal "
     "(sign-extended); value outside signed32 range must use 64-bit pair"),
    ("dedup",
     "bundle-scope dedup by canonical 64-bit value+width; a value that fits "
     "signed32 can never occupy a 64-bit pair; 64-bit pairs allocated first "
     "at even indices then 32-bit literals; multiple operand bytes may "
     "reference the same base slot index"),
    ("ref_semantics",
     "index is base L-slot index within the bundle's trailing L region; "
     "32-bit ref points to one slot, 64-bit ref to aligned pair start; "
     "literal slots are not operations and do not count in fault-slot order"),
])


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
            "literal_words_capacity": d,
            "note": note,
        })
    return out


def validate_catalog(specs=None, capacity=None):
    """Return list of error strings (empty = valid)."""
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
    formats = make_formats(specs)
    for f in formats:
        if f["payload_slots"] < 1:
            errs.append("fmt %d: empty payload" % f["fmt"])
        if f["payload_slots"] > cap["max_payload_slots"]:
            errs.append("fmt %d: payload slots %d > %d"
                        % (f["fmt"], f["payload_slots"],
                           cap["max_payload_slots"]))
        if f["max_ops"] > cap["max_ops_per_bundle"]:
            errs.append("fmt %d: max ops %d > architecture cap %d"
                        % (f["fmt"], f["max_ops"], cap["max_ops_per_bundle"]))
        if f["nL"] > cap["max_literal_slots"]:
            errs.append("fmt %d: nL %d > literal index cap %d"
                        % (f["fmt"], f["nL"], cap["max_literal_slots"]))
        # canonical slot order check
        order = {"O": 0, "D": 1, "X": 2, "L": 3}
        seq = [order[s] for s in f["slots"]]
        if seq != sorted(seq):
            errs.append("fmt %d: slots not canonical O^a D^b X^c L^d" % f["fmt"])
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
    # Also require at least one X format in mid and long classes and X+L.
    if not any(f["nX"] > 0 for f in formats):
        errs.append("coverage: no auxiliary X syllable format")
    if not any(f["nX"] > 0 and f["nL"] >= 2 for f in formats):
        errs.append("coverage: no format combining X aux and >=2 L")
    return errs


def legal_length_set(formats=None):
    formats = formats or make_formats()
    # Mechanism allows header + 1..15 payload syllables; v1.0 frozen legal
    # length set = catalog entry lengths (explicit gate f relationship).
    mechanism = [HEADER_BITS + SYLLABLE_BITS * n for n in range(1, 16)]
    catalog = sorted({f["bundle_bits"] for f in formats})
    return {"mechanism_lengths": mechanism, "v1_catalog_lengths": catalog}


def catalog_to_dict():
    formats = make_formats()
    return OrderedDict([
        ("status", "DESIGN PROPOSAL - not a freeze"),
        ("spec_version_imported", "nwisa-v0.4.1-semantic-freeze"),
        ("header", dict(HEADER_LAYOUT)),
        ("capacity", dict(CAPACITY)),
        ("formats", formats),
        ("d_half_syllable", {"layout": dict(D_HALF_LAYOUT),
                             "opcode_table": dict(D_OPCODE_TABLE),
                             "reserved_opcodes": D_RESERVED_OPCODES,
                             "flags": D_FLAGS,
                             "sim_imm_domain": D_IMM_DOMAIN}),
        ("aux_syllable", {"field_bits": dict(AUX_FIELD_BITS),
                          "opcode_aux_demand_bits": dict(
                              OPCODE_AUX_DEMAND_BITS),
                          "o_operand_map": dict(O_OPERAND_MAP)}),
        ("literal_rules", dict(LITERAL_RULES)),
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
