"""Operation model derived from the frozen catalog_draft.py (read-only).

Shared by the encoder and the reference decoder.  Everything about formats,
opcodes, operand schemas, D-function names, auxiliary byte widths, sentinel
codes, capacities and DLC rule ids is read from catalog_draft.py; this module
only joins that machine-readable data with nwisa_spec operand metadata
(operand names/kinds/address modes) so both directions agree.

Layout constants (header field positions, O word bit positions, D half field
positions) are parsed from the machine-readable layout descriptions in
catalog_draft.py rather than re-typed.
"""

from __future__ import annotations

import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))          # .../core
_SPEC_DIR = os.path.join(_CORE, "nwisa", "spec")
_ANALYSIS_DIR = os.path.join(_CORE, "nwisa", "analysis")
for _p in (_CORE, _SPEC_DIR, _ANALYSIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nwisa.spec import nwisa_spec as SPEC                   # noqa: E402
import catalog_draft as CAT                                # noqa: E402

# ---------------------------------------------------------------------------
# Frozen catalog tables (read-only imports / derived views)
# ---------------------------------------------------------------------------
CAPACITY = CAT.CAPACITY
FORMAT_SPECS = CAT.FORMAT_SPECS
FORMATS = CAT.make_formats()
FORMAT_BY_ID = {f["fmt"]: f for f in FORMATS}

OPCODE_TABLE = CAT._opcode_table()
OPCODE_BY_CODE = {e["opcode"]: e for e in OPCODE_TABLE}

O_SENTINEL = CAT.SENTINELS["o_slot"]["opcode"]
D_SENTINEL = CAT.D_SENTINEL_OPCODE
D_RESERVED = tuple(CAT.D_RESERVED_OPCODES)

D_FUNC_NAME_BY_CODE = dict(CAT.D_OPCODE_TABLE)
D_CODE_BY_FUNC_NAME = {v: k for k, v in CAT.D_OPCODE_TABLE.items()}

AUX_FIELD_BITS = CAT.AUX_FIELD_BITS
D_HALF_LAYOUT = CAT.D_HALF_LAYOUT
SIMM_ENCODING_RULES = CAT.SIMM_ENCODING_RULES

# D small immediate domain (unsigned 0..7) from catalog: D_IMM_DOMAIN=[0,7]
D_IMM_MIN = CAT.D_IMM_DOMAIN[0]
D_IMM_MAX = CAT.D_IMM_DOMAIN[1]
# D A/B/C register domain is the 3-bit field width from D_HALF_LAYOUT.
D_FIELD_BITS = D_HALF_LAYOUT["A"]["width"]           # 3
D_REG_MAX = (1 << D_FIELD_BITS) - 1                  # 7

# D sizes supported by flags bit2 (0=.w, 1=.d) per D_FLAGS.
D_FLAG_SIZE_BIT = 2
D_FLAG_B_BIT = 1
D_FLAG_C_BIT = 0

# Catalogue opcode-variant ranges.
RANGE_BASE = "base"
RANGE_GUARD = "guard_variant"
RANGE_MODIFIER = "modifier_variant"
RANGE_SENTINEL_O = "sentinel_o"
RANGE_FREE = "free_reserved"

# Index every allocated semantic opcode by (range, base mnemonic, size, cond).
_OPCODE_INDEX = {}
for _e in OPCODE_TABLE:
    if _e["range"] in (RANGE_BASE, RANGE_GUARD, RANGE_MODIFIER):
        _key = (_e["range"], _e["mnemonic"], _e["size"], _e["cond"])
        if _key in _OPCODE_INDEX:
            raise AssertionError("duplicate opcode key %r" % (_key,))
        _OPCODE_INDEX[_key] = _e


def find_opcode(range_name, base_mnemonic, size, cond):
    return _OPCODE_INDEX.get((range_name, base_mnemonic, size, cond))


def canonical_mnemonic(entry):
    """IR canonical mnemonic string for a catalog opcode entry."""
    parts = [entry["mnemonic"]]
    if entry["cond"] is not None:
        parts.append(entry["cond"])
    if entry["size"] is not None:
        parts.append(entry["size"])
    return ".".join(parts)


# ---------------------------------------------------------------------------
# Machine-readable bit layouts parsed from catalog_draft.py
# ---------------------------------------------------------------------------
_BITS_RE = re.compile(r"bits\[(\d+):(\d+)\]")


def _parse_bits(spec):
    if isinstance(spec, (list, tuple)):
        hi, lo = int(spec[0]), int(spec[1])
    else:
        m = _BITS_RE.search(spec)
        if not m:
            raise AssertionError("cannot parse bit range %r" % (spec,))
        hi, lo = int(m.group(1)), int(m.group(2))
    return {"hi": hi, "lo": lo, "width": hi - lo + 1}


HEADER_FIELDS = {}
for _name, _spec in CAT.HEADER_LAYOUT.items():
    HEADER_FIELDS[_name] = _parse_bits(_spec["bits"])

O_WORD_FIELDS = {}
for _name, _spec in CAT.O_SYLLABLE_LAYOUT["word_bit_layout"].items():
    O_WORD_FIELDS[_name] = _parse_bits(_spec)

D_HALF_FIELDS = {}
for _name, _spec in D_HALF_LAYOUT.items():
    _hi, _lo = _spec["bits"]
    D_HALF_FIELDS[_name] = {"hi": int(_hi), "lo": int(_lo),
                            "width": int(_spec["width"])}


def pack_bits(fields, values):
    """Pack field values into a word using parsed {hi,lo,width} descriptors."""
    out = 0
    for name, val in values.items():
        f = fields[name]
        mask = (1 << f["width"]) - 1
        out |= (int(val) & mask) << f["lo"]
    return out


def get_bits(fields, name, word):
    f = fields[name]
    mask = (1 << f["width"]) - 1
    return (word >> f["lo"]) & mask


# ---------------------------------------------------------------------------
# Scheme A6 operand byte (E-3 normative; catalog SCHEME_A6_BYTE_MAP)
# ---------------------------------------------------------------------------
# Prefixes/fields are the frozen E-3 encoding; tests cross-check these against
# catalog_draft.SCHEME_A6_BYTE_MAP/documentation.
A6_GPR_PREFIX = 0b00
A6_FPR_PREFIX = 0b01
A6_CAT10_PREFIX = 0b10
A6_SIMM_PREFIX = 0b11

A6_TEMP_BASE = 0x80        # 10 0 0 nnnn
A6_LITREF_BASE = 0x90      # 10 0 1 w iii
A6_PRED_BASE = 0xA0        # 10 1 00000  (bit5=1)
A6_SIMM_BASE = 0xC0        # 11 rrrrrr
A6_FPR_BASE = 0x40         # 01 nnnnnn


def a6_enc_gpr(index):
    if not 0 <= index < SPEC.GPR_COUNT:
        raise ValueError("GPR index out of range: %d" % index)
    return (A6_GPR_PREFIX << 6) | index


def a6_enc_temp(index):
    if not 0 <= index < SPEC.TEMP_WINDOW:
        raise ValueError("temp index out of range: %d" % index)
    return A6_TEMP_BASE | index


def a6_enc_litref(width_bit, index):
    return A6_LITREF_BASE | ((width_bit & 1) << 3) | (index & 0x7)


def a6_enc_pred(index):
    if not 0 <= index < SPEC.PRED_COUNT:
        raise ValueError("predicate index out of range: %d" % index)
    return A6_PRED_BASE | index


def a6_enc_simm_raw(raw6):
    return A6_SIMM_BASE | (raw6 & 0x3F)


def a6_decode_byte(byte):
    """Decode one Scheme A6 operand byte.

    Returns dict:
      category: GPR/FPR/TEMP/LITREF/PRED/SIMM
      payload: index/width etc.
    """
    prefix = (byte >> 6) & 0b11
    if prefix == A6_GPR_PREFIX:
        return {"category": "GPR", "index": byte & 0x3F}
    if prefix == A6_FPR_PREFIX:
        return {"category": "FPR", "index": byte & 0x3F}
    if prefix == A6_CAT10_PREFIX:
        bit5 = (byte >> 5) & 1
        if bit5 == 1:
            return {"category": "PRED", "index": byte & 0x1F}
        if (byte >> 4) & 1:
            return {"category": "LITREF", "width": (byte >> 3) & 1,
                    "index": byte & 0x7}
        return {"category": "TEMP", "index": byte & 0x0F}
    # 11: signed 6-bit small immediate
    raw = byte & 0x3F
    val = raw - 64 if raw & 0x20 else raw
    return {"category": "SIMM", "value": val, "raw": raw}


def reg_index(value):
    """'rN' -> int N, or None."""
    if not isinstance(value, str) or not value.startswith("r"):
        return None
    try:
        return int(value[1:], 10)
    except ValueError:
        return None


def pred_index(value):
    """'pN' -> int N, or None."""
    if not isinstance(value, str) or not value.startswith("p"):
        return None
    try:
        return int(value[1:], 10)
    except ValueError:
        return None


def temp_index(value):
    """'@n' -> int n, or None."""
    if not isinstance(value, str) or not value.startswith("@"):
        return None
    try:
        return int(value[1:], 10)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Per-opcode operand/auxiliary model
# ---------------------------------------------------------------------------
_MEM_ROLES = {
    ("base_only",): ("base",),
    ("base_idx",): ("base", "index"),
    ("base_imm",): ("base", "offset"),
}


class OpModel(object):
    """How a catalog opcode entry's O fields and aux fields map to IR operands."""

    def __init__(self, entry):
        self.entry = entry
        self.opcode = entry["opcode"]
        self.mnemonic = entry["mnemonic"]
        self.size = entry["size"]
        self.cond = entry["cond"]
        self.family = entry["family"]
        self.range = entry["range"]
        self.spec_entry = SPEC.OP_BY_MNEMONIC[entry["mnemonic"]]
        self.excluded = sorted(CAT._aux_excluded_indices(entry["mnemonic"]))
        self.schema = entry["o_operand_schema"]
        self.aux_fields = entry["aux_fields"]
        self.aux_bytes = entry["aux_bytes"]
        self.o_operand_bytes = entry["o_operand_bytes"]

        # O operand field descriptors ordered exactly as the schema positions.
        self.fields = []
        pos = 0
        for idx, spec_opnd in enumerate(self.spec_entry["operands"]):
            if idx in self.excluded:
                continue
            if SPEC.KIND_MEM in spec_opnd["kinds"]:
                modes = tuple(spec_opnd.get("addr_modes", ()))
                roles = _MEM_ROLES.get(modes)
                if roles is None:
                    raise AssertionError("unknown MEM addr_modes %r" % (modes,))
                for subrole in roles:
                    sch = self.schema[pos]
                    if sch is None or sch["role"] != subrole:
                        raise AssertionError(
                            "schema/MEM role mismatch opcode 0x%02X pos %d"
                            % (self.opcode, pos))
                    self.fields.append({
                        "pos": pos,
                        "role": sch["role"],
                        "allowed": list(sch["allowed_categories"]),
                        "operand_index": idx,
                        "subrole": subrole,
                        "mem_modes": modes,
                        "spec_operand": spec_opnd,
                    })
                    pos += 1
            else:
                sch = self.schema[pos]
                if sch is None:
                    raise AssertionError("missing schema pos %d opcode 0x%02X"
                                         % (pos, self.opcode))
                self.fields.append({
                    "pos": pos,
                    "role": sch["role"],
                    "allowed": list(sch["allowed_categories"]),
                    "operand_index": idx,
                    "subrole": None,
                    "mem_modes": None,
                    "spec_operand": spec_opnd,
                })
                pos += 1
        if pos != self.o_operand_bytes:
            raise AssertionError("field count != o_operand_bytes 0x%02X"
                                 % self.opcode)

        # Map excluded source operand indices to aux field names in order.
        self.aux_for_operand = {}
        if self.range != RANGE_GUARD:
            aux_names = [f["name"] for f in self.aux_fields]
            for i, idx in enumerate(self.excluded):
                if i < len(aux_names):
                    self.aux_for_operand[idx] = aux_names[i]
        self.aux_for_excluded_order = [
            self.aux_for_operand.get(idx) for idx in self.excluded]

    def operand_kind_for_role(self, role, allowed_categories):
        """Best IR operand kind for a decoded PRED byte in this role."""
        # Find the spec operand that owns this role.
        for idx, spec_opnd in enumerate(self.spec_entry["operands"]):
            if spec_opnd["name"] == role:
                kinds = spec_opnd["kinds"]
                if SPEC.KIND_PRED_DST in kinds:
                    return SPEC.KIND_PRED_DST
                if SPEC.KIND_PRED_REG in kinds:
                    return SPEC.KIND_PRED_REG
        return SPEC.KIND_PRED_REG

    def operand_kind_for_index(self, idx):
        spec_opnd = self.spec_entry["operands"][idx]
        kinds = spec_opnd["kinds"]
        if SPEC.KIND_PRED_DST in kinds:
            return SPEC.KIND_PRED_DST
        if SPEC.KIND_PRED_REG in kinds:
            return SPEC.KIND_PRED_REG
        if SPEC.KIND_LOCAL_TEMP in kinds and SPEC.KIND_ARCH_REG not in kinds:
            return SPEC.KIND_LOCAL_TEMP
        if SPEC.KIND_ARCH_REG in kinds and SPEC.KIND_LOCAL_TEMP not in kinds:
            return SPEC.KIND_ARCH_REG
        # Mixed destination/source operand: decoder picks from byte category.
        return None


_MODEL_CACHE = {}


def get_model(entry):
    key = entry["opcode"]
    m = _MODEL_CACHE.get(key)
    if m is None:
        m = OpModel(entry)
        _MODEL_CACHE[key] = m
    return m


# ---------------------------------------------------------------------------
# D-half eligibility and encoding model (derived from catalog D rules)
# ---------------------------------------------------------------------------
def _is_d_operand_ok(value_kind, value):
    if value_kind == SPEC.KIND_ARCH_REG:
        n = reg_index(value)
        return n is not None and 0 <= n <= D_REG_MAX
    if value_kind == SPEC.KIND_IMM:
        return (isinstance(value, int) and not isinstance(value, bool)
                and D_IMM_MIN <= value <= D_IMM_MAX)
    return False


def d_plan_for_op(op, entry):
    """Return a D-half plan dict if this IR op is D-eligible, else None."""
    base = entry["mnemonic"]
    if base not in D_CODE_BY_FUNC_NAME:
        return None
    if entry["size"] not in ("w", "d"):
        return None
    if op.get("guard") is not None:
        return None
    if any(op.get("suffixes", {}).values()):
        return None
    if entry["range"] not in (RANGE_BASE,):
        return None
    operands = op.get("operands", [])
    expected = 2 if base == "not" else 3
    if len(operands) != expected:
        return None

    dst = operands[0]
    if dst.get("kind") != SPEC.KIND_ARCH_REG:
        return None
    d_idx = reg_index(dst.get("value"))
    if d_idx is None or not 0 <= d_idx <= D_REG_MAX:
        return None

    def src_plan(opnd):
        kind = opnd.get("kind")
        if kind == SPEC.KIND_ARCH_REG:
            n = reg_index(opnd.get("value"))
            if n is None or not 0 <= n <= D_REG_MAX:
                return None
            return ("reg", n)
        if _is_d_operand_ok(kind, opnd.get("value")):
            return ("imm", int(opnd.get("value")))
        return None

    sources = []
    for opnd in operands[1:]:
        sp = src_plan(opnd)
        if sp is None:
            return None
        sources.append(sp)

    return {
        "func_code": D_CODE_BY_FUNC_NAME[base],
        "func_name": base,
        "size": entry["size"],
        "A": d_idx,
        "B": sources[0] if len(sources) > 0 else None,
        "C": sources[1] if len(sources) > 1 else None,
    }


def encode_d_half(plan):
    """Pack a D plan dict into the 16-bit half value."""
    flags = 0
    if plan["size"] == "d":
        flags |= 1 << D_FLAG_SIZE_BIT
    b = plan["B"]
    c = plan["C"]
    if b is not None and b[0] == "imm":
        flags |= 1 << D_FLAG_B_BIT
        bval = b[1]
    else:
        bval = b[1] if b is not None else 0
    if c is not None and c[0] == "imm":
        flags |= 1 << D_FLAG_C_BIT
        cval = c[1]
    else:
        cval = c[1] if c is not None else 0
    return pack_bits(D_HALF_FIELDS, {
        "opcode": plan["func_code"],
        "A": plan["A"],
        "B": bval,
        "C": cval,
        "flags": flags,
    })


def encode_d_sentinel_half():
    return pack_bits(D_HALF_FIELDS, {
        "opcode": D_SENTINEL, "A": 0, "B": 0, "C": 0, "flags": 0})


def decode_d_half(half):
    return {
        "opcode": get_bits(D_HALF_FIELDS, "opcode", half),
        "A": get_bits(D_HALF_FIELDS, "A", half),
        "B": get_bits(D_HALF_FIELDS, "B", half),
        "C": get_bits(D_HALF_FIELDS, "C", half),
        "flags": get_bits(D_HALF_FIELDS, "flags", half),
    }
