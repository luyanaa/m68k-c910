#!/usr/bin/env python3
"""Machine-readable FREEZE-CANDIDATE catalog draft for NWISA v1.0 encoding.

Status: oracle FREEZE APPROVED; non-blocking errata E-1..E-3 applied (last
pre-freeze revision; no format/opcode/DLC semantics changed).
Imports nwisa_spec.py v0.4.3 read-only; stdlib only.

Round-3 (final) resolutions encoded here:
  * R-6/R-7: control-flow/trap placement DLC (one real CF in last nonempty
    group; one real trap; sentinels ignored; trap+CF legal) and nonempty
    real-op bundle DLC (all-sentinel ILLEGAL).
  * R-8: D sentinel half excluded from fault/group counting; real halves
    H0(bits[31:16], program-order first/low)->H1(bits[15:0], second/high)
    compact fault indices; mixed real+sentinel slot rules.
  * R-9: branch target SIMM signed-6 or width=0 LITREF only (32-bit PC-rel
    signed byte offset, base current bundle start, reloc PC-rel32); width=1
    branch LITREF ILLEGAL; memory offset LITREF width=0 only; alignment is
    runtime fetch exception not decoder ILLEGAL.
  * R-10: 16-format budget final; cliff shapes documented (no new formats);
    checker contract references effective literal limit 4.
  * R-11: no resource-class hint encoding field in v1.0.
  * R-12: li is assembler pseudo only, never encoded; semantic opcodes 177 +
    O sentinel 1 = 178/256, free 78 (0xB2-0xFF); spec refs v0.4.3.
  * R-13: DLC-11 byte_aligned only; DLC-17 encoder fill is encoder contract
    (not decoder-detectable); .so load/store includes ldx/stx; D sentinel
    half optional canonical placement note.
  * Round-2 R-1..R-5 and B/M amendments remain encoded.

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
                  "doc": "bit j = group boundary after payload slot j; must "
                         "be 0 at X/L slots, at zero-op/sentinel slots, at the "
                         "last operation-bearing slot (R-2 trailing-group "
                         "hole), and for slots >= payload_slots; D boundary "
                         "applies after both halves (no half-slot boundary)"}),
    ("reserved", {"bits": [31, 21], "width": 11,
                  "doc": "reserved, must be 0 in v1.0 (format-level ILLEGAL)"}),
])

# E-3 normative bit-level layout definitions.
O_SYLLABLE_LAYOUT = OrderedDict([
    ("word_bit_layout", OrderedDict([
        ("opcode", "bits[31:24]"),
        ("opA", "bits[23:16]"),
        ("opB", "bits[15:8]"),
        ("opC", "bits[7:0]"),
    ])),
    ("little_endian_byte_offsets_from_syllable_start", OrderedDict([
        ("byte0", "opC (bits[7:0], least significant byte)"),
        ("byte1", "opB (bits[15:8])"),
        ("byte2", "opA (bits[23:16])"),
        ("byte3", "opcode (bits[31:24], most significant byte)"),
    ])),
    ("note",
     "Field sequence follows the frozen V0-E/T4 O layout: bit31 is MSB of the "
     "32-bit O syllable word; in little-endian memory the lowest-address byte "
     "byte0 holds opC and byte3 holds opcode."),
])

SCHEME_A6_BYTE_MAP = OrderedDict([
    ("bits[7:6]=00", OrderedDict([
        ("category", "GPR"),
        ("payload", "bits[5:0] = GPR index r0..r63"),
    ])),
    ("bits[7:6]=01", OrderedDict([
        ("category", "FPR"),
        ("payload", "bits[5:0] = FPR index f0..f63 (v1 reserved/no F ops)"),
    ])),
    ("bits[7:6]=10, bit5=0, bit4=0", OrderedDict([
        ("category", "TEMP"),
        ("payload", "bits[3:0] = @n temp index 0..15 (bit5=0, bit4=0)"),
    ])),
    ("bits[7:6]=10, bit5=0, bit4=1", OrderedDict([
        ("category", "LITREF"),
        ("payload", "LITREF exact byte prefix: bits[7:6]=10, bit5=0, bit4=1; "
                    "bit3=width (0=32-bit, 1=64-bit); bits[2:0]=base L-slot "
                    "index 0..7"),
    ])),
    ("bits[7:6]=10, bit5=1", OrderedDict([
        ("category", "PRED"),
        ("payload", "bits[4:0] = predicate index p0..p31; bit5=1 "
                    "disambiguates PRED from TEMP/LITREF"),
    ])),
    ("bits[7:6]=11", OrderedDict([
        ("category", "SIMM"),
        ("payload", "bits[5:0] = two's-complement raw small immediate "
                    "-32..+31"),
    ])),
    ("note",
     "cat10 truth table: bit5=0 splits bit4=0 TEMP vs bit4=1 LITREF; bit5=1 "
     "is PRED. LITREF encoding is unambiguously bits[7:6]=10, bit5=0, bit4=1."),
])

# Architecture capacity / resource contract (gate g + amendment B-3).
CAPACITY = OrderedDict([
    ("max_payload_slots", 15),
    ("total_slot_budget_rule", "nO + nD + nX + nL <= 15"),
    ("max_ops_per_bundle", 13),
    ("max_groups_per_bundle", 13),
    ("max_ops_per_group", 13),
    ("max_literal_slots", 8),
    ("max_literal_slots_effective_v1", 4),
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
     "max_ops_per_group, max_literal_slots_effective_v1=4 (v1 effective "
     "literal limit; architectural max_literal_slots=8 is future), "
     "max_x_syllables, max_aux_bits_per_bundle (or max_aux_bytes_per_bundle "
     "in byte-aligned mode), or total payload slot budget. Capacity bounds "
     "are necessary, not sufficient: format-fit remains a catalog query "
     "(E_FORMAT_NO_FIT); the R-10 cliff shapes below have no v1.0 format: "
     "compiler/bundler must avoid/split them during bundle construction; an "
     "already-formed explicit unencodable .bundle must produce E_FORMAT_NO_FIT "
     "error and encoder must NEVER transparently split it (exception "
     "granularity/fault-slot PC/@n scope)."),
    ("effective_literal_limit_note",
     "catalog max nL = 4 is the EFFECTIVE literal limit for v1.0; the "
     "architecture cap max_literal_slots=8 is reserved for future formats. "
     "Any bundle needing >4 literal words (or >4 64-bit pair slots) is "
     "E_FORMAT_NO_FIT despite satisfying architecture max_literal_slots."),
    ("cliff_shapes_final_16_format_budget", [
        "CLIFF-1: 13 ops + >=1 literal word (needs max_ops>=13 and nL>=1; no "
        "format) => E_FORMAT_NO_FIT (formed bundle; compiler/bundler must "
        "avoid/split during bundle construction)",
        "CLIFF-2: aux_bytes > 4 + literal words > 2 (needs nX>=2 and nL>=3; "
        "no format) => E_FORMAT_NO_FIT",
        "CLIFF-3: aux_bytes > 4 + ops 12-13 + >=1 literal (needs nX>=2, "
        "max_ops>=12, nL>=1; none) => E_FORMAT_NO_FIT",
        "CLIFF-4: 12 ops + >=3 literal words (needs max_ops>=12 and nL>=3; "
        "none) => E_FORMAT_NO_FIT",
        "CLIFF-5: 11 ops + >=4 literal words (needs max_ops>=11 and nL>=4; "
        "none) => E_FORMAT_NO_FIT",
        "CLIFF-6: 11 ops + 3 literal words (X0 or X1; 14-15 payload slots, "
        "within capacity; needs max_ops>=11 and nL>=3; no format) => "
        "E_FORMAT_NO_FIT",
    ]),
    ("cliff_examples", [
        "CAPACITY REJECT: 13 guarded ALU => byte_aligned 13 aux bytes=104 bit "
        "> max_aux_bytes=8 (max_aux_bits=64); DECODER/checker capacity reject",
        "CAPACITY REJECT: 13 adc/sbc => 26 aux bytes=208 bit >8 bytes; also "
        "exceeds slot budget",
        "CAPACITY REJECT: 9 guarded ALU => 9 aux bytes > max_aux_bytes=8",
        "E_FORMAT_NO_FIT (R-10 cliffs, 16 budget FINAL): CLIFF-1..CLIFF-6 "
        "above; >4 literal words (effective v1 4, arch 8 future); 13 O ops + "
        "2 literal words (O13L2 within capacity bounds but no catalog entry). "
        "Declared explicit unencodable .bundle => E_FORMAT_NO_FIT error; "
        "NEVER transparently split by encoder (would change exception "
        "granularity/fault-slot PC/@n scope); split belongs to compiler/"
        "bundler during bundle construction",
        "KNOWN UNENCODABLE SMOKE: s03_mul_div bundle0 = 10 ops / 5 dedup "
        "literal words (>= effective4 literal limit) => capacity/effective-"
        "literal reject",
        "KNOWN UNENCODABLE SMOKE: s05_pred_cmp_sel bundle1 = 16 payload slots "
        "> 15 capacity (13 non-D-eligible ops + 2 X for aux8 bytes + 1 L) => "
        "CAPACITY-overloaded, not merely catalog gap: no format within 15-slot "
        "header capacity could ever encode it regardless of catalog additions",
        "FIXED (R-4): 5 guarded ALU + 1 literal fits fmt14 512-O11 X2 L2 "
        "(O6<=11, 5 aux bytes<=8, 1 L<=2)",
    ]),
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
    (14, 11, 0, 2, 2, "512b O11 X2 L2 aux+L (R-4 nX2+L fix)"),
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
D_SYLLABLE_LAYOUT = OrderedDict([
    ("half0_H0_program_order_first_low", OrderedDict([
        ("bit_range", "bits[31:16]"),
        ("role", "program-order first / 'low' half (earlier op; earlier fault "
                 "slot if real)"),
    ])),
    ("half1_H1_program_order_second_high", OrderedDict([
        ("bit_range", "bits[15:0]"),
        ("role", "program-order second / 'high' half (later op; later fault "
                 "slot if real)"),
    ])),
    ("within_each_half", dict(D_HALF_LAYOUT)),
    ("note",
     "Program-order low/first = H0 = bits[31:16]; high/second = H1 = "
     "bits[15:0].  These are program-order labels, not bit-position labels: "
     "H0 always occupies bits[31:16] and H1 always bits[15:0]. D sentinel "
     "half excluded from program order/fault/group; optional canonical "
     "placement puts real op in H0 and sentinel in H1."),
])

D_OPCODE_TABLE = OrderedDict([
    (0, "add"), (1, "sub"), (2, "and"), (3, "or"), (4, "xor"),
    (5, "not"), (6, "sll"), (7, "srl"), (8, "sra"),
])
D_SENTINEL_OPCODE = 9          # R-1 D-half EMPTY sentinel
D_RESERVED_OPCODES = list(range(10, 16))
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
        ("status", "CONSCIOUSLY REJECTED alternative for v1.0 (rule-12: not "
                   "binary-compatible post-freeze; density-only recovery "
                   "+0.2-0.54 b/op at same bounded mux; byte_aligned is FINAL)"),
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

# R-1 sentinel definitions and R-2 minor SIMM raw-bit rules.
SENTINELS = OrderedDict([
    ("o_slot", OrderedDict([
        ("opcode", 0xB1),
        ("mnemonic", "EMPTY"),
        ("semantics",
         "O-slot EMPTY sentinel decodes to ZERO operations; not counted in "
         "program order, fault-slot index, R6 dependency analysis, or group "
         "membership; opA/opB/opC must all be 0x00; no literals/aux refs; "
         "grp_mask bit on a zero-op/sentinel slot must be 0"),
    ])),
    ("d_half", OrderedDict([
        ("opcode", 9),
        ("semantics",
         "D-half EMPTY sentinel decodes to ZERO operations with same zero-op "
         "rules; A/B/C fields and flags must all be 0; one real op + one "
         "sentinel may share a D syllable (sentinel half excluded from "
         "program-order/fault/group counting; group boundary after syllable "
         "allowed because slot bears one real op; both-sentinel slot is a "
         "zero-op slot with grp_mask bit 0)"),
        ("canonical_placement_note_optional",
         "encoder SHOULD place the real op in the first/program-order-low half "
         "(H0 = bits[31:16]) and sentinel in the second/high half (H1 = "
         "bits[15:0]) when a D syllable has one real half; decoder accepts "
         "either half as sentinel (zero-op semantics symmetric)"),
    ])),
    ("encoder_rule",
     "encoder MUST fill ALL unused O slots with O sentinel 0xB1 and ALL "
     "unused D halves (including the unused half of a single-op D syllable) "
     "with D sentinel opcode 9; sentinel slots occupy the payload slot "
     "(padding/bit cost unchanged) and may not carry literals/aux references. "
     "This fill rule is an ENCODER CONTRACT (not decoder-detectable: decoder "
     "decodes whatever opcodes are present)"),
    ("why_not_header_op_count",
     "header op-count would need duplex-aware counting rules (D halves), "
     "consistency checks between count and per-slot sentinel pattern, and "
     "would couple op count to group/fault-slot legality; sentinel is "
     "self-describing per slot, cheaper to decode/validate, no extra header "
     "bits"),
])

SIMM_ENCODING_RULES = OrderedDict([
    ("a6_small_imm", OrderedDict([
        ("bits", 6),
        ("domain", "signed -32..+31"),
        ("raw_bits",
         "two's-complement raw 6-bit field; encoder emits value & 0x3F, e.g. "
         "-1 = 0x3F; decoder sign-extends bit5 to 64-bit"),
        ("shift_special",
         "shift operations use low 6 bits of the sign-extended field; raw "
         "bits 32..63 encode shift amounts 32..63 even though arithmetic "
         "value is -32..-1 (low6 equal raw bits)"),
    ])),
    ("d_small_imm", OrderedDict([
        ("bits", 3),
        ("domain", "unsigned 0..7 (D-local rule; R5' signed domain is A6-only)"),
        ("raw_bits", "unsigned raw 3 bits; decoder zero-extends to 64-bit"),
    ])),
    ("mem_offset_simm",
     "use the A6 signed -32..+31 byte when offset fits; negative offsets are "
     "two's-complement raw bits sign-extended (e.g. -1 = 0x3F); literal-carried "
     "offsets are sign-extended 32-bit literals then range-checked [-2048,2047]"),
])

# Memory operand category statement + unused-field rules (M-4, R-2).
OPERAND_CATEGORY_RULES = OrderedDict([
    ("mem_offset",
     "memory base+imm12 offset operand byte is SIMM (if value in [-32,31]) or "
     "LIT-ref (width=0 32-bit literal only, for imm12 values outside signed6 "
     "domain); width=1 offset => ILLEGAL (R-9); it is NEVER GPR or TEMP; "
     "base/index operands are GPR only (never TEMP/SIMM)"),
    ("mem_imm12_out_of_range",
     "offset outside [-2048,2047] is checker/assembly error before encoding; "
     "in-range offset outside [-32,31] uses a 32-bit literal (LIT-ref)"),
    ("unused_o_operand_bytes",
     "O syllable always has opA/opB/opC 8-bit fields; unused operand bytes "
     "for opcodes using <3 bytes MUST be 0x00 or decoder reports format-level "
     "ILLEGAL; opcode_table_256[opcode].o_operand_bytes / o_operand_schema "
     "give expected count/categories"),
    ("mem_base_index_gpr_only",
     "nwisa.md v0.4.3 §16.3 (erratum R-14) excludes memory-address "
     "composition from general source freedom and requires base/index be "
     "architectural GPR only (访存基址/索引必须为寄存器); parser rejects @n "
     "as address register; MEM base/index operand bytes allow category GPR "
     "only (never TEMP/SIMM/LITREF/PRED/FPR). AMO/SC data rt uses KINDS_DATA="
     "(ARCH_REG,LOCAL_TEMP) so GPR or @n TEMP allowed (no imm/literal); "
     "st data rt uses KINDS_SRC so GPR/TEMP/SIMM/LITREF allowed per §16.3 "
     "(unrestricted source data); schema is SPEC-CONFORMANT with v0.4.3 R-14"),
    ("operand_category_schema",
     "per-opcode opA/opB/opC allowed categories are in "
     "opcode_table_256[opcode].o_operand_schema; category mismatch is "
     "format-level ILLEGAL (DLC-19); unused positions must be 0x00; "
     "FPR category is not allowed for any v1 Base/P opcode"),
    ("memory_literal_offset_range",
     "when memory offset byte is LITREF, width must be 0 (width=1 => ILLEGAL) "
     "and decoder resolves sign-extended 32-bit literal requiring value in "
     "imm12 range [-2048,2047]; outside => format-level ILLEGAL (DLC-20); "
     "larger offsets are expressed by explicit add + indexed addressing"),
    ("operand_byte_max3_assumption",
     "all 54 nwisa_spec operations expand to <=3 O operand bytes after "
     "moving sel pq/carry cout/cin to X aux; opcode_table_256 validates "
     "o_operand_bytes<=3 and len(o_operand_schema)==3"),
    ("o_operand_bytes_expected",
     "computed from spec operand signatures + MEM expansion (base_imm/base_idx "
     "=2 bytes, base_only=1), excluding aux-moved predicate fields (sel pq, "
     "carry cout/cin)"),
])

D_DECODER_RULES = OrderedDict([
    ("D_sentinel_opcode_9", "D opcode 9 = EMPTY half sentinel: zero ops; "
                            "excluded from program order, fault-slot counting, "
                            "R6 dependency analysis, and group membership; "
                            "A/B/C fields and flags must all be 0 (else "
                            "ILLEGAL); encoder contract fills unused D halves "
                            "(not decoder-detectable); optional canonical "
                            "placement: real op H0 (bits[31:16]) / sentinel "
                            "H1 (bits[15:0]); decoder symmetric"),
    ("D_opcode_10_15", "reserved D opcode 10..15 => format-level ILLEGAL"),
    ("D_A_always_gpr", "A field always GPR r0-7; no category bits"),
    ("D_B_C_form", "B/C are GPR r0-7 when *_imm=0, SIMM unsigned 0..7 when 1"),
    ("D_not_fields", "not: C field must be 0 AND flags.C_imm must be 0; "
                     "otherwise format-level ILLEGAL (valid combos 4 vs 8)"),
    ("D_group_mask", "D slot two real halves share one group (no half-slot "
                     "grp_mask bit; boundary applies after both); real halves "
                     "canonical order H0(bits[31:16], program-order first/low)"
                     "->H1(bits[15:0], program-order second/high); sentinel "
                     "half is NOT a group "
                     "member; mixed real+sentinel slot carries one real op and "
                     "may carry grp_mask boundary after syllable; both-sentinel "
                     "slot = zero-op slot with grp_mask bit 0 (R-8)"),
    ("D_fault_slots", "real D halves ordered H0(bits[31:16], first/low)->"
                      "H1(bits[15:0], second/high); each real half "
                      "has its own fault-slot index compacted among REAL "
                      "non-sentinel ops (sentinel halves excluded from "
                      "program-order/fault-slot counting, R-8)"),
])

# R-9 branch offset/relocation rules; R-11 resource-class hint rule.
BRANCH_OFFSET_RULES = OrderedDict([
    ("direct_target_encoding",
     "direct jmp/call target operand is SIMM signed-6 (small byte offset) or "
     "LITREF width=0 ONLY: 32-bit signed byte offset, range +/-2GB, "
     "PC-relative base = current bundle start"),
    ("width1_forbidden",
     "LITREF width=1 (64-bit) branch target => format-level ILLEGAL (DLC-23)"),
    ("relocation",
     "branch target relocation type is PC-rel32 per spec §7.2; the field "
     "stored is a signed 32-bit byte offset relative to current bundle start"),
    ("alignment",
     "branch target 32-bit syllable alignment remains a runtime fetch-"
     "alignment exception (§16.1-3); NOT decoder ILLEGAL"),
    ("memory_offset_parity",
     "memory offset LITREF must also be width=0 (width=1 => ILLEGAL) and "
     "value in imm12 [-2048,2047] (DLC-20)"),
])

RESOURCE_CLASS_HINT = OrderedDict([
    ("encoded_in_v1_binary", False),
    ("rule",
     "v1.0 encoding carries NO resource-class hint field; {rc=N} is a "
     "logical-layer annotation consumed by checker/allocation analysis and is "
     "never encoded into binary; encoder discards it; decoder has no field; "
     "hint acceptance is assembler-frontend behavior, not an encoding feature "
     "(no parser asymmetry)"),
])

CONTROL_FLOW_TRAP_RULES = OrderedDict([
    ("max_real_cf_per_bundle", 1),
    ("cf_must_be_in_last_nonempty_group", True),
    ("last_nonempty_group",
     "group containing last_op_slot (highest real non-sentinel op slot); "
     "group membership from grp_mask between real op slots; trailing "
     "sentinel/X/L slots carry no ops and create no later group"),
    ("max_real_trap_per_bundle", 1),
    ("trap_mnemonics", ["syscall", "ebreak"]),
    ("cf_mnemonics", ["jmp", "call", "ret"]),
    ("sentinels_ignored_for_count", True),
    ("trap_plus_cf_coexistence_legal", True),
    ("empty_bundle_forbidden", True),
    ("empty_bundle_rule",
     "bundle must contain >=1 real non-sentinel op; all-sentinel bundle is "
     "format-level ILLEGAL; last_op_slot defined only for nonempty real set"),
    ("dlc_refs", ["DLC-21", "DLC-22"]),
])

# Complete decoder-legality rule list (B-4/R-2..R-9/R-13).  Error class "F" =
# format-level ILLEGAL (decoder MUST reject); "C" = canonical/encoder-only.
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
     "rule": "unused O operand bytes (positions beyond o_operand_bytes in "
             "o_operand_schema) must be 0x00; nonzero => ILLEGAL"},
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
             "be=1 OR ord=3(.so) => ILLEGAL; atomics allow ord in {none, aq, "
             "rl} only; load/store (incl. indexed ldx/stx per nwisa_spec) "
             "allow all 8 be x ord combos"},
    {"id": "DLC-11", "class": "F",
     "rule": "X demand overflow (v1 decoder is byte_aligned only): "
             "sum aux_bytes > 4*nX => format-level ILLEGAL"},
    {"id": "DLC-12", "class": "F",
     "rule": "grp_mask: let last_op_slot = highest payload slot index holding "
             ">=1 real (non-sentinel) op. bit j must be 0 when slot j is X/L, "
             "when slot j has zero real ops (O sentinel or both-halves-sentinel "
             "D), when j == last_op_slot (R-2 trailing-group hole: no "
             "boundary after final operation-bearing slot), or when j >= "
             "payload_slots; bit j may be 1 only at an O/D slot containing "
             ">=1 real op with j < last_op_slot; otherwise ILLEGAL"},
    {"id": "DLC-13", "class": "F",
     "rule": "unused/reserved bits must be 0: X record high bits -- ALL "
             "predicate/guard/carry predicate byte bits[7:5] must be 0 "
             "(including carry_cout and carry_cin 5-bit fields) and modifier "
             "bits[7:3] must be 0; unused X bytes, unreferenced L slots, "
             "O/D sentinel "
             "operand/flags fields; D `not` must have C field=0 AND "
             "flags.C_imm=0 (explicit); L pair-half reference accounting: "
             "width=1 claims even base (64-low) + base+1 (64-high), width=0 "
             "claims single slot (32); every L slot may hold only one "
             "consistent role (duplicate same-role refs allowed for dedup; "
             "overlapping/conflicting 32-vs-64 or pair-overlap claims => "
             "ILLEGAL); literal tracking ignores sentinel O/D slots (sentinels "
             "are not operations/literals/LIT-ref targets); nonzero/reserved "
             "or conflicting roles => ILLEGAL"},
    {"id": "DLC-14", "class": "F",
     "rule": "D opcodes 10..15 reserved => ILLEGAL; D opcode 9 is sentinel "
             "(DLC-17), not a function; D operands only GPR r0-7 or SIMM0-7 "
             "per B_imm/C_imm; `not` C field/C_imm must be 0"},
    {"id": "DLC-15", "class": "F",
     "rule": "format capacity invariants (nO+nD+nX+nL <=15, nO+2nD<=13, "
             "nX<=2, nL<=8, nL effective 4) verified by catalog validation; "
             "decoder uses format table only"},
    {"id": "DLC-16", "class": "F",
     "rule": ".so-on-atomic resolution (spec erratum v0.4.2 carried in "
             "v0.4.3): nwisa.md §16.4 memory row restricts .so to plain "
             "load/store INCLUDING indexed ldx/stx (nwisa_spec allows all four "
             "modifiers on ld/st/ldx/stx), while atomics get .aq/.rl only "
             "(modifiers=(aq,rl); .be excluded); rejecting atomic .so and .be "
             "is authoritative"},
    {"id": "DLC-17", "class": "F",
     "rule": "O-slot EMPTY sentinel opcode 0xB1 and D-half EMPTY sentinel D "
             "opcode 9 decode to ZERO operations: not counted in program "
             "order, fault-slot index, R6 dependency analysis, or group "
             "membership. Sentinel fields must be 0 (O opA/B/C=0x00; D "
             "A/B/C=0 and flags=0). grp_mask bit on a zero-op/sentinel slot "
             "must be 0 (DLC-12). Sentinel slots may not carry literal or aux "
             "references. ENCODER CONTRACT: encoder MUST fill all unused O "
             "slots / unused D halves with sentinels; this fill obligation is "
             "not decoder-detectable (decoder decodes whatever opcodes are "
             "present) and is not itself a decoder ILLEGAL condition beyond "
             "the rules above"},
    {"id": "DLC-18", "class": "F",
     "rule": "reserved/not-yet-allocated O opcodes 0xB2..0xFF are format-level "
             "ILLEGAL in v1.0 (78 codes reserved for future V/M/A; future "
             "versions may allocate only with an architecture version bump; "
             "v1.0 decoder rejects)"},
    {"id": "DLC-19", "class": "F",
     "rule": "operand-category mismatch: each O operand byte category "
             "(GPR/TEMP/PRED/SIMM/LITREF; FPR not allowed v1) must be in "
             "opcode_table_256[opcode].o_operand_schema[pos].allowed_categories "
             "(roles dst/src/base/offset/pred); mismatch => ILLEGAL; memory "
             "base/index allow GPR only; memory offset allows SIMM or LITREF "
             "only (never GPR/TEMP); AMO/SC data rt allows GPR/TEMP; st data "
             "rt allows GPR/TEMP/SIMM/LITREF; unused positions must be 0x00"},
    {"id": "DLC-20", "class": "F",
     "rule": "memory offset: if offset byte is LITREF, width must be 0 "
             "(width=1 64-bit offset => ILLEGAL) and resolved sign-extended "
             "32-bit literal value must lie in imm12 range [-2048,2047], "
             "otherwise ILLEGAL (larger offsets use explicit add + indexed "
             "addressing); SIMM signed -32..31 always in range"},
    {"id": "DLC-21", "class": "F",
     "rule": "control-flow/trap placement (nwisa.md v0.4.3 §16.1-1 + "
             "§13.7(iii) + §13.8(a)): counting ignores sentinel zero-op "
             "slots/fields. At most one REAL non-sentinel control-flow op "
             "(jmp/call/ret) per bundle; it must belong to the last nonempty "
             "group. Group membership derived from grp_mask boundaries between "
             "real op-bearing slots; last nonempty group is the group "
             "containing last_op_slot (highest real op slot); trailing "
             "sentinel slots/X/L carry no operations and create no later "
             "group. At most one REAL trap-class op (syscall/ebreak) per "
             "bundle; sentinels ignored. Violations => format-level ILLEGAL. "
             "Trap + CF coexistence in the same bundle is LEGAL (subject to "
             "separate one-CF and one-trap limits)"},
    {"id": "DLC-22", "class": "F",
     "rule": "empty-bundle rule: bundle must contain >=1 real non-sentinel "
             "operation; an all-sentinel bundle => format-level ILLEGAL "
             "(mirrors parser rejecting empty .bundle); last_op_slot is "
             "defined only for a nonempty real-op set (all DLC rules that use "
             "last_op_slot apply only to nonempty bundles)"},
    {"id": "DLC-23", "class": "F",
     "rule": "branch-offset width freeze (v1.0): direct jmp/call target "
             "encoding is SIMM signed-6 (small byte offset) or LITREF "
             "width=0 ONLY (32-bit signed byte offset, range +/-2GB, "
             "PC-relative base = current bundle start; relocation PC-rel32 per "
             "spec §7.2). LITREF width=1 (64-bit branch target) => "
             "format-level ILLEGAL. Indirect jmp register/TEMP target has no "
             "literal width rule. Branch target alignment remains runtime "
             "fetch-alignment exception (§16.1-3), NOT decoder ILLEGAL"},
]


CATEGORY_ORDER = ("GPR", "TEMP", "SIMM", "LITREF", "PRED")


def _aux_excluded_indices(mnemonic):
    """Spec operand indices moved into X aux (not O operand bytes)."""
    if mnemonic == "sel":
        return {1}
    if mnemonic in ("add.c", "sub.c"):
        return {1}
    if mnemonic in ("adc", "sbc"):
        return {1, 4}
    return set()


def _categories_for_operand(opnd):
    kinds = set(opnd["kinds"])
    cats = set()
    if SPEC.KIND_ARCH_REG in kinds:
        cats.add("GPR")
    if SPEC.KIND_LOCAL_TEMP in kinds:
        cats.add("TEMP")
    if SPEC.KIND_IMM in kinds or SPEC.KIND_LABEL in kinds:
        cats.update(["SIMM", "LITREF"])
    if SPEC.KIND_PRED_REG in kinds or SPEC.KIND_PRED_DST in kinds:
        cats.add("PRED")
    return [c for c in CATEGORY_ORDER if c in cats]


def _o_operand_schema(entry, mnemonic):
    """R-2(2): 3-position opA/opB/opC allowed-category schema."""
    excluded = _aux_excluded_indices(mnemonic)
    items = []
    for idx, opnd in enumerate(entry["operands"]):
        if idx in excluded:
            continue
        if SPEC.KIND_MEM in opnd["kinds"]:
            modes = tuple(opnd.get("addr_modes", ()))
            if modes == ("base_only",):
                roles = [("base", ["GPR"])]
            elif modes == ("base_idx",):
                roles = [("base", ["GPR"]), ("index", ["GPR"])]
            else:  # base_imm
                roles = [("base", ["GPR"]),
                         ("offset", ["SIMM", "LITREF"])]
            for role, cats in roles:
                items.append({"role": role, "allowed_categories": cats})
        else:
            items.append({"role": opnd["name"],
                          "allowed_categories": _categories_for_operand(opnd)})
    if len(items) > 3:
        raise AssertionError("opcode %s needs %d O operand bytes >3"
                             % (mnemonic, len(items)))
    return items + [None] * (3 - len(items))


def _o_operand_bytes(entry, mnemonic):
    """Expected O operand-byte count = non-null schema positions (<=3)."""
    return sum(1 for x in _o_operand_schema(entry, mnemonic) if x is not None)


def _opcode_table():
    """Full 256-entry per-opcode aux + operand-category table (M-4, R-1, R-2)."""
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
                "sentinel": False,
                "aux_fields": [],
                "aux_bytes": 0,
                "aux_bits_bitpacked": 0,
                "aux_bits_bytealigned": 0,
                "o_operand_bytes": 0,
                "o_operand_schema": [None, None, None],
                "note": "reserved free O opcode 0xB2-0xFF: format-level "
                        "ILLEGAL in v1.0 (DLC-18); reserved for future V/M/A "
                        "extensions (version-gated reallocation)",
            })
            continue
        e = by_code[code]
        rng = e["range"]
        mn = e["mnemonic"]
        if rng == "sentinel_o":
            table.append({
                "opcode": code,
                "range": "sentinel_o",
                "mnemonic": "EMPTY",
                "size": None, "cond": None, "family": None,
                "sentinel": True,
                "aux_fields": [],
                "aux_bytes": 0,
                "aux_bits_bitpacked": 0,
                "aux_bits_bytealigned": 0,
                "o_operand_bytes": 0,
                "o_operand_schema": [None, None, None],
                "note": "O-slot EMPTY sentinel (R-1): zero ops; opA/opB/opC "
                        "must be 0x00; not counted in program order/fault/"
                        "R6/group; no literal/aux refs; grp_mask bit must 0",
            })
            continue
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
        schema = _o_operand_schema(spec_entry, mn)
        table.append({
            "opcode": code,
            "range": rng,
            "mnemonic": mn,
            "size": e["size"],
            "cond": e["cond"],
            "family": e["family"],
            "sentinel": False,
            "aux_fields": [
                {"order": i, "name": n, "bits": b, "byte_width": bw,
                 "byte_layout": AUX_FIELD_BITS[n]["byte_layout"],
                 "domain": AUX_FIELD_BITS[n]["domain"]}
                for i, (n, b, bw) in enumerate(fields)
            ],
            "aux_bytes": sum(bw for _n, _b, bw in fields),
            "aux_bits_bitpacked": sum(b for _n, b, _bw in fields),
            "aux_bits_bytealigned": 8 * sum(bw for _n, _b, bw in fields),
            "o_operand_bytes": sum(1 for x in schema if x is not None),
            "o_operand_schema": schema,
            "note": "",
        })
    return table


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
    if cap["max_literal_slots_effective_v1"] > cap["max_literal_slots"]:
        errs.append("effective v1 literal limit > architecture max_literal_slots")
    if SENTINELS["o_slot"]["opcode"] != 0xB1:
        errs.append("O sentinel opcode must be 0xB1")
    if SENTINELS["d_half"]["opcode"] != D_SENTINEL_OPCODE:
        errs.append("D sentinel opcode mismatch")
    if D_SENTINEL_OPCODE in D_OPCODE_TABLE:
        errs.append("D sentinel opcode 9 must not be a function opcode")
    if D_SENTINEL_OPCODE in D_RESERVED_OPCODES:
        errs.append("D sentinel opcode 9 must not be listed reserved")
    if sorted(list(D_OPCODE_TABLE.keys()) + [D_SENTINEL_OPCODE] +
              list(D_RESERVED_OPCODES)) != list(range(16)):
        errs.append("D opcode space does not partition into functions+sentinel+"
                    "reserved exactly 0..15")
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
    if not any(f["nX"] >= 2 and f["nL"] >= 1 for f in formats):
        errs.append("coverage: no format with nX>=2 and nL>=1 (R-4 nX2+L)")
    if not any(f["nO"] >= 6 and f["nX"] >= 2 and f["nL"] >= 1
               for f in formats):
        errs.append("coverage: no format hosting 5 guarded ALU + 1 literal "
                    "(nO>=6, nX>=2, nL>=1)")
    if formats:
        max_nl = max(f["nL"] for f in formats)
        if max_nl != cap["max_literal_slots_effective_v1"]:
            errs.append("effective_literal_slots_v1=%d != catalog max nL=%d"
                        % (cap["max_literal_slots_effective_v1"], max_nl))
        # R-10 cliff shapes must NOT have a catalog format under final 16 budget
        if any(f["max_ops"] >= 13 and f["nL"] >= 1 for f in formats):
            errs.append("cliff invariant broken: format with max_ops>=13 and nL>=1")
        if any(f["nX"] >= 2 and f["nL"] >= 3 for f in formats):
            errs.append("cliff invariant broken: format with nX>=2 and nL>=3")
        if any(f["nX"] >= 2 and f["max_ops"] >= 12 and f["nL"] >= 1
               for f in formats):
            errs.append("cliff invariant broken: nX>=2, max_ops>=12, nL>=1")
        if any(f["max_ops"] >= 12 and f["nL"] >= 3 for f in formats):
            errs.append("cliff invariant broken: max_ops>=12 and nL>=3")
        if any(f["max_ops"] >= 11 and f["nL"] >= 3 for f in formats):
            errs.append("cliff invariant broken: max_ops>=11 and nL>=3")
    # R-1/R-2: 256-opcode table & sentinel consistency, operand-category schema.
    optable = _opcode_table()
    if len(optable) != 256:
        errs.append("opcode table length !=256")
        return errs
    sent = [e for e in optable if e["range"] == "sentinel_o"]
    if len(sent) != 1 or sent[0]["opcode"] != 0xB1 or not sent[0]["sentinel"]:
        errs.append("opcode table missing single O sentinel at 0xB1")
    free = [e for e in optable if e["range"] == "free_reserved"]
    if len(free) != 78 or min(e["opcode"] for e in free) != 0xB2:
        errs.append("free reserved O opcode count/range != 78 / 0xB2-0xFF")
    ranges = [e["range"] for e in optable]
    if (ranges.count("base") != 113 or ranges.count("guard_variant") != 20 or
            ranges.count("modifier_variant") != 44 or
            ranges.count("sentinel_o") != 1 or
            ranges.count("free_reserved") != 78):
        errs.append("opcode table range partition != 113+20+44+1+78=256")
    for e in optable:
        sch = e.get("o_operand_schema")
        if not isinstance(sch, list) or len(sch) != 3:
            errs.append("opcode 0x%02X o_operand_schema must have 3 positions"
                        % e["opcode"])
            continue
        n_used = sum(1 for x in sch if x is not None)
        if n_used != e.get("o_operand_bytes", -1) or n_used > 3:
            errs.append("opcode 0x%02X o_operand_bytes/schema mismatch or >3"
                        % e["opcode"])
        for pos in sch:
            if pos is None:
                continue
            if pos["role"] in ("base", "index"):
                if pos["allowed_categories"] != ["GPR"]:
                    errs.append("opcode 0x%02X %s must be GPR-only"
                                % (e["opcode"], pos["role"]))
            if pos["role"] == "offset":
                if pos["allowed_categories"] != ["SIMM", "LITREF"]:
                    errs.append("opcode 0x%02X offset must be SIMM/LITREF"
                                % e["opcode"])
        if e["range"] == "sentinel_o":
            if e["aux_bytes"] or e["o_operand_bytes"] or e["o_operand_schema"] != [None, None, None]:
                errs.append("sentinel opcode 0xB1 must have zero aux/operand bytes")
    # Every format's unused O/D slots are encodable by sentinels (existence).
    if any(f["nO"] > 0 for f in formats) and not sent:
        errs.append("formats have O slots but no O sentinel")
    if any(f["nD"] > 0 for f in formats) and D_SENTINEL_OPCODE not in (9,):
        errs.append("formats have D slots but no D sentinel")
    # R-6..R-9/R-11/R-12/R-13 DLC consistency checks
    ids = [r["id"] for r in DECODER_LEGALITY_RULES]
    if ids != ["DLC-%02d" % i for i in range(1, len(ids) + 1)]:
        errs.append("DLC ids are not contiguous DLC-01..%02d" % len(ids))
    by_id = {r["id"]: r["rule"] for r in DECODER_LEGALITY_RULES}
    if "lane_split" in by_id["DLC-11"] or "bitpacked" in by_id["DLC-11"] \
            or "legacy" in by_id["DLC-11"]:
        errs.append("DLC-11 must reference byte_aligned only (R-13)")
    if "0xB1" not in by_id["DLC-17"] or "encoder contract" not in \
            by_id["DLC-17"].lower():
        errs.append("DLC-17 must state sentinel 0xB1 and encoder contract")
    if "ldx/stx" not in by_id["DLC-16"] or "v0.4.3" not in by_id["DLC-16"]:
        errs.append("DLC-16 must mention ldx/stx and v0.4.3 erratum")
    if "control-flow" not in by_id["DLC-21"] or "trap" not in by_id["DLC-21"]:
        errs.append("DLC-21 CF/trap placement missing")
    if "all-sentinel" not in by_id["DLC-22"] or "empty-bundle" not in by_id["DLC-22"]:
        errs.append("DLC-22 empty-bundle rule missing")
    if "width=0" not in by_id["DLC-23"] or "width=1" not in by_id["DLC-23"]:
        errs.append("DLC-23 branch offset width freeze missing")
    if "carry_cout" not in by_id["DLC-13"] or "carry_cin" not in by_id["DLC-13"] \
            or "bits[7:5]" not in by_id["DLC-13"]:
        errs.append("E-3: DLC-13 must cover carry_cout/carry_cin bits[7:5]")
    if any(e["mnemonic"] == "li" for e in optable):
        errs.append("R-12: li must not have an allocated opcode")
    if RESOURCE_CLASS_HINT["encoded_in_v1_binary"] is not False:
        errs.append("R-11: resource-class hint must not be encoded")
    if any("CLIFF-%d" % i not in " ".join(
            CAPACITY.get("cliff_shapes_final_16_format_budget", []))
           for i in range(1, 7)):
        errs.append("R-10/E-1: cliff shapes CLIFF-1..6 not fully documented")
    if "max_literal_slots_effective_v1=4" not in \
            CAPACITY["checker_contract"]:
        errs.append("R-10: checker_contract must reference effective literal 4")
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
        ("spec_version_imported", "nwisa-v0.4.3-semantic-freeze"),
        ("header", dict(HEADER_LAYOUT)),
        ("o_syllable_layout", dict(O_SYLLABLE_LAYOUT)),
        ("d_syllable_layout", dict(D_SYLLABLE_LAYOUT)),
        ("scheme_a6_byte_map", dict(SCHEME_A6_BYTE_MAP)),
        ("capacity", dict(CAPACITY)),
        ("formats", formats),
        ("d_half_syllable", {"layout": dict(D_HALF_LAYOUT),
                             "opcode_table": dict(D_OPCODE_TABLE),
                             "sentinel_opcode": D_SENTINEL_OPCODE,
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
        ("sentinels", dict(SENTINELS)),
        ("simm_encoding_rules", dict(SIMM_ENCODING_RULES)),
        ("operand_category_rules", dict(OPERAND_CATEGORY_RULES)),
        ("branch_offset_rules", dict(BRANCH_OFFSET_RULES)),
        ("resource_class_hint", dict(RESOURCE_CLASS_HINT)),
        ("control_flow_trap_rules", dict(CONTROL_FLOW_TRAP_RULES)),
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
