"""Binary encoder for the frozen NWISA v1.0 encoding.

Implements the real ``FormatCatalog`` provider (toolchain-design T9):
given a logical BundleIR, run li pseudo-lowering (R-12), enforce the CAPACITY
contract, select the cheapest fitting catalog format, pack O/D/X/L slots,
deduplicate literals, fill sentinels (DLC-17 encoder contract), and emit the
little-endian header + payload syllable byte stream.

All format/opcode/aux/capacity/sentinel facts are derived from the frozen
``catalog_draft.py`` (single source of truth).  The encoder NEVER splits a
bundle: an already-formed unencodable ``.bundle`` raises ``EncodeError`` with
code ``E_FORMAT_NO_FIT`` and a precise machine-readable ``reason``.
"""

from __future__ import annotations

import copy
import math

from ..spec import nwisa_spec as SPEC
from ..spec.formats.catalog import FormatCatalog, NO_FIT
from . import opmodel as OM
from .opmodel import CAT

MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1
SIGNED32_MIN = SPEC.LEGALITY["signed32_min"]
SIGNED32_MAX = SPEC.LEGALITY["signed32_max"]
IMM64_MIN = SPEC.LEGALITY["imm64_min"]
IMM64_MAX = SPEC.LEGALITY["imm64_max"]
MEM_OFF_LO = SPEC.LEGALITY["imm12_min"]
MEM_OFF_HI = SPEC.LEGALITY["imm12_max"]
D_IMM_MIN = OM.D_IMM_MIN
D_IMM_MAX = OM.D_IMM_MAX


class EncodeError(Exception):
    """Encoder rejection.  code is always E_FORMAT_NO_FIT (checker contract)."""

    def __init__(self, reason, message, violations=None, cliffs=None,
                 shape=None, code="E_FORMAT_NO_FIT"):
        Exception.__init__(self, "%s: %s: %s" % (code, reason, message))
        self.code = code
        self.reason = reason
        self.message = message
        self.violations = list(violations or [])
        self.cliffs = list(cliffs or [])
        self.shape = dict(shape or {})

    def to_dict(self):
        return {
            "code": self.code,
            "reason": self.reason,
            "message": self.message,
            "violations": list(self.violations),
            "cliffs": list(self.cliffs),
            "shape": dict(self.shape),
        }


# ---------------------------------------------------------------------------
# R-12 li pseudo lowering (li = or.d rd, r0, lit; never encoded)
# ---------------------------------------------------------------------------
def lower_op(op):
    if op.get("mnemonic") != "li":
        return copy.deepcopy(op)
    operands = op.get("operands", [])
    if len(operands) != 2:
        raise EncodeError("UNSUPPORTED_OP", "li requires 2 operands")
    dst = copy.deepcopy(operands[0])
    imm = copy.deepcopy(operands[1])
    r0 = {"kind": SPEC.KIND_ARCH_REG, "value": "r0", "width": 64}
    decisions = dict(op.get("decisions", {}))
    decisions["pseudo_source"] = "li"
    return {
        "mnemonic": "or.d",
        "ext": "base",
        "guard": None,
        "suffixes": {},
        "operands": [dst, r0, imm],
        "hints": dict(op.get("hints", {})),
        "decisions": decisions,
    }


def lower_bundle(bundle_ir):
    b = copy.deepcopy(bundle_ir)
    for group in b.get("groups", []):
        group["ops"] = [lower_op(op) for op in group.get("ops", [])]
    # R-11: {rc=N} resource-class hints are logical-layer annotations only;
    # never encoded.  No IR mutation is required; the encoder simply ignores
    # hints/decisions/isa_set.
    return b


# ---------------------------------------------------------------------------
# Per-op analysis (format independent)
# ---------------------------------------------------------------------------
def _choose_o_entry(op):
    if op.get("mnemonic") == "li":
        raise EncodeError("UNSUPPORTED_OP", "li was not lowered")
    try:
        spec_entry, cond, size = SPEC.resolve_mnemonic(op["mnemonic"])
    except SPEC.SpecError as e:
        raise EncodeError("UNSUPPORTED_OP", "%s: %s" % (e.code, e.message))
    base = spec_entry["mnemonic"]
    suffixes = {k: v for k, v in (op.get("suffixes") or {}).items() if v}
    has_guard = op.get("guard") is not None
    if has_guard:
        if suffixes:
            raise EncodeError("UNSUPPORTED_OP",
                             "%s cannot combine guard and modifier" % base)
        range_name = OM.RANGE_GUARD
    elif suffixes:
        range_name = OM.RANGE_MODIFIER
    else:
        range_name = OM.RANGE_BASE
    entry = OM.find_opcode(range_name, base, size, cond)
    if entry is None:
        raise EncodeError(
            "UNSUPPORTED_OP",
            "no opcode for mnemonic=%r size=%r cond=%r range=%s"
            % (base, size, cond, range_name))
    return entry


def _modifier_value(op):
    suffixes = {k: v for k, v in (op.get("suffixes") or {}).items() if v}
    allowed = set(SPEC.SUFFIX_MODIFIERS)
    for k in suffixes:
        if k not in allowed:
            raise EncodeError("UNSUPPORTED_OP", "unknown modifier %r" % k)
    be = 1 if SPEC.SUFFIX_BE in suffixes else 0
    ord_mods = [m for m in SPEC.ORDERING_MODIFIERS if m in suffixes]
    if len(ord_mods) > 1:
        raise EncodeError("UNSUPPORTED_OP",
                         "multiple ordering modifiers %r" % ord_mods)
    ord_val = (SPEC.ORDERING_MODIFIERS.index(ord_mods[0]) + 1
               if ord_mods else 0)
    # bits[2:0] = {be, ord[1:0]} per AUX_FIELD_BITS["modifier"]
    return (be << 2) | ord_val


def _aux_byte_values(op, model):
    """Return list of (byte_value) for this op's aux field records."""
    if not model.aux_fields:
        return []
    vals = []
    if model.range == OM.RANGE_GUARD:
        p = OM.pred_index(op.get("guard"))
        if p is None or not 0 <= p < SPEC.PRED_COUNT:
            raise EncodeError("UNSUPPORTED_OP",
                              "malformed guard predicate %r" % op.get("guard"))
        vals.append(p)
        return vals
    # Map aux field name -> excluded operand index.
    name_to_idx = {v: k for k, v in model.aux_for_operand.items()}
    operands = op.get("operands", [])
    for fld in model.aux_fields:
        name = fld["name"]
        if name == "modifier":
            vals.append(_modifier_value(op))
            continue
        idx = name_to_idx.get(name)
        if idx is None or idx >= len(operands):
            raise EncodeError("UNSUPPORTED_OP",
                              "cannot locate aux operand %r for %s"
                              % (name, model.mnemonic))
        p = OM.pred_index(operands[idx].get("value"))
        if p is None or not 0 <= p < SPEC.PRED_COUNT:
            raise EncodeError(
                "UNSUPPORTED_OP",
                "malformed predicate operand %r for aux %s"
                % (operands[idx], name))
        vals.append(p)
    return vals


def _encode_imm(value, allowed, shift_amount=False, mem_offset=False,
                branch_target=False):
    """Encode an integer immediate/branch/memory-offset field.

    Returns ('byte', b) or ('lit', key, width_bit).
    """
    if not isinstance(value, int) or isinstance(value, bool):
        raise EncodeError("UNSUPPORTED_OP",
                          "immediate field value %r is not an integer"
                          % (value,))
    if branch_target:
        if not SIGNED32_MIN <= value <= SIGNED32_MAX:
            raise EncodeError("UNSUPPORTED_OP",
                              "branch offset %d outside signed32" % value)
        if -32 <= value <= 31:
            return ("byte", OM.a6_enc_simm_raw(value & 0x3F))
        if "LITREF" not in allowed:
            raise EncodeError("UNSUPPORTED_OP",
                              "branch target requires LITREF")
        return ("lit", (0, value & MASK32), 0)
    if mem_offset:
        if -32 <= value <= 31:
            return ("byte", OM.a6_enc_simm_raw(value & 0x3F))
        if not MEM_OFF_LO <= value <= MEM_OFF_HI:
            raise EncodeError(
                "MEM_OFFSET_RANGE",
                "memory offset %d outside imm12 range [%d,%d]"
                % (value, MEM_OFF_LO, MEM_OFF_HI))
        if "LITREF" not in allowed:
            raise EncodeError("UNSUPPORTED_OP",
                              "memory offset requires LITREF")
        return ("lit", (0, value & MASK32), 0)
    if shift_amount:
        # SIMM_ENCODING_RULES.shift_special: shift amount uses low 6 bits of
        # the raw field; encode any integer as two's-complement 6-bit raw.
        return ("byte", OM.a6_enc_simm_raw(value & 0x3F))
    if -32 <= value <= 31 and "SIMM" in allowed:
        return ("byte", OM.a6_enc_simm_raw(value & 0x3F))
    if "LITREF" not in allowed:
        raise EncodeError("UNSUPPORTED_OP",
                          "immediate %d cannot be encoded (allowed=%r)"
                          % (value, allowed))
    if IMM64_MIN <= value <= IMM64_MAX:
        if SIGNED32_MIN <= value <= SIGNED32_MAX:
            return ("lit", (0, value & MASK32), 0)
        return ("lit", (1, value & MASK64), 1)
    raise EncodeError("UNSUPPORTED_OP", "immediate %d outside imm64" % value)


def _encode_field(field, op, model, labels, info=None,
                  unresolved_label_value=None, data_labels=None):
    """Encode one O operand field.  Returns ('byte', b)/('lit', key, width)."""
    allowed = field["allowed"]
    subrole = field["subrole"]
    operands = op.get("operands", [])
    idx = field["operand_index"]
    if idx >= len(operands):
        raise EncodeError("UNSUPPORTED_OP",
                          "missing operand %d for %s" % (idx, model.mnemonic))
    opnd = operands[idx]

    if subrole is not None:
        mem = opnd.get("value")
        if not isinstance(mem, dict):
            raise EncodeError("UNSUPPORTED_OP", "MEM operand is malformed")
        if subrole in ("base", "index"):
            if "GPR" not in allowed:
                raise EncodeError("OPERAND_CATEGORY",
                                  "MEM %s must be GPR" % subrole)
            v = mem.get(subrole)
            n = OM.reg_index(v)
            if n is None or not 0 <= n < SPEC.GPR_COUNT:
                raise EncodeError("UNSUPPORTED_OP",
                                  "bad MEM %s register %r" % (subrole, v))
            return ("byte", OM.a6_enc_gpr(n))
        if subrole == "offset":
            return _encode_imm(int(mem.get("disp", 0)), allowed,
                               mem_offset=True)
        raise EncodeError("UNSUPPORTED_OP",
                          "unknown MEM subrole %r" % subrole)

    kind = opnd.get("kind")
    if kind == SPEC.KIND_ARCH_REG:
        if "GPR" not in allowed:
            raise EncodeError("OPERAND_CATEGORY",
                              "GPR not allowed in role %s" % field["role"])
        n = OM.reg_index(opnd.get("value"))
        if n is None or not 0 <= n < SPEC.GPR_COUNT:
            raise EncodeError("UNSUPPORTED_OP",
                              "bad GPR %r" % opnd.get("value"))
        return ("byte", OM.a6_enc_gpr(n))
    if kind == SPEC.KIND_LOCAL_TEMP:
        if "TEMP" not in allowed:
            raise EncodeError("OPERAND_CATEGORY",
                              "TEMP not allowed in role %s" % field["role"])
        n = OM.temp_index(opnd.get("value"))
        if n is None or not 0 <= n < SPEC.TEMP_WINDOW:
            raise EncodeError("UNSUPPORTED_OP",
                              "bad temp %r" % opnd.get("value"))
        return ("byte", OM.a6_enc_temp(n))
    if kind in (SPEC.KIND_PRED_REG, SPEC.KIND_PRED_DST):
        if "PRED" not in allowed:
            raise EncodeError("OPERAND_CATEGORY",
                              "PRED not allowed in role %s" % field["role"])
        p = OM.pred_index(opnd.get("value"))
        if p is None or not 0 <= p < SPEC.PRED_COUNT:
            raise EncodeError("UNSUPPORTED_OP",
                              "bad PRED %r" % opnd.get("value"))
        return ("byte", OM.a6_enc_pred(p))
    if kind == SPEC.KIND_IMM:
        role = field["role"]
        shift_amount = (model.family == "INT_SHIFT" and role == "rb")
        branch_target = (role == "target" and
                         model.mnemonic in SPEC.CONTROL_FLOW_MNEMONICS)
        return _encode_imm(opnd.get("value"), allowed,
                           shift_amount=shift_amount,
                           branch_target=branch_target)
    if kind == SPEC.KIND_LABEL:
        role = field["role"]
        label = opnd.get("value")
        if role == "target" and model.mnemonic in SPEC.CONTROL_FLOW_MNEMONICS:
            if label in labels:
                lval = int(labels[label])
            elif unresolved_label_value is not None:
                lval = int(unresolved_label_value)
            else:
                raise EncodeError("UNRESOLVED_LABEL",
                                  "no resolved offset for label %r" % label)
            return _encode_imm(lval, allowed, branch_target=True)
        # Non-branch label operand: absolute-address literal relocation
        # placeholder (spec §7.2 relocation min set: ABS32/ABS64).
        if data_labels is not None and label in data_labels:
            return _encode_imm(int(data_labels[label]), allowed)
        if unresolved_label_value is not None:
            return _encode_imm(int(unresolved_label_value), allowed)
        raise EncodeError("UNRESOLVED_LABEL",
                          "no relocation value for data label %r" % label)
    raise EncodeError("UNSUPPORTED_OP", "unsupported operand kind %r" % kind)


def _analyze_ops(lowered_bundle, labels, unresolved_label_value=None,
                 data_labels=None):
    """Produce per-op analysis records (format-independent)."""
    info = []
    for gi, group in enumerate(lowered_bundle.get("groups", [])):
        for op in group.get("ops", []):
            entry = _choose_o_entry(op)
            model = OM.get_model(entry)
            d_plan = OM.d_plan_for_op(op, entry)
            aux_vals = _aux_byte_values(op, model)
            # aux field byte widths (all 1 in v1 catalog; derive anyway)
            aux_widths = [f.get("byte_width", 1)
                          for f in model.aux_fields]
            fields = []
            lit_keys = []
            for fdesc in model.fields:
                enc = _encode_field(fdesc, op, model, labels, None,
                                    unresolved_label_value, data_labels)
                fields.append(enc)
                if enc[0] == "lit":
                    lit_keys.append(enc[1])
            info.append({
                "op": op,
                "group": gi,
                "entry": entry,
                "model": model,
                "is_d": d_plan is not None,
                "d_plan": d_plan,
                "aux_vals": aux_vals,
                "aux_widths": aux_widths,
                "aux_bytes": model.aux_bytes,
                "fields": fields,
                "lit_keys": lit_keys,
            })
    return info


# ---------------------------------------------------------------------------
# Literal allocation (canonical width, dedup, pair-first-even)
# ---------------------------------------------------------------------------
def _alloc_literals(info):
    order = []
    seen = set()
    for rec in info:
        for k in rec["lit_keys"]:
            if k not in seen:
                seen.add(k)
                order.append(k)
    pairs = [k for k in order if k[0] == 1]
    n32 = [k for k in order if k[0] == 0]
    alloc = {}
    words = [0] * (2 * len(pairs) + len(n32))
    for i, k in enumerate(pairs):
        v = k[1] & MASK64
        idx = 2 * i
        alloc[k] = {"width": 1, "index": idx}
        words[idx] = v & MASK32
        words[idx + 1] = (v >> 32) & MASK32
    base = 2 * len(pairs)
    for j, k in enumerate(n32):
        idx = base + j
        alloc[k] = {"width": 0, "index": idx}
        words[idx] = k[1] & MASK32
    return alloc, words


# ---------------------------------------------------------------------------
# Slot assignment and fit
# ---------------------------------------------------------------------------
def _assign_d_slots(info, o):
    """Pair D-eligible suffix ops (info[o:]) within their IR groups.

    Returns list of D-slot pairs [first_rec, second_rec_or_None] or None if
    any suffix op is not D-eligible.
    """
    suffix = info[o:]
    for rec in suffix:
        if not rec["is_d"]:
            return None
    slots = []
    i = 0
    n = len(suffix)
    while i < n:
        g = suffix[i]["group"]
        j = i
        while j < n and suffix[j]["group"] == g:
            j += 1
        k = i
        while k < j:
            second = suffix[k + 1] if k + 1 < j else None
            slots.append([suffix[k], second])
            k += 2
        i = j
    return slots


def _try_format(fmt_obj, info, x_needed, lit_words):
    m = len(info)
    if m == 0:
        return None
    if m > fmt_obj["max_ops"]:
        # Prefix O->D assignment can never exceed nO + 2*nD.
        return None
    if x_needed > fmt_obj["nX"]:
        return None
    if lit_words > fmt_obj["nL"]:
        return None
    o = min(fmt_obj["nO"], m)
    d_slots = _assign_d_slots(info, o)
    if d_slots is None:
        return None
    if len(d_slots) > fmt_obj["nD"]:
        return None
    return {"o_used": o, "d_slots": d_slots}


def _min_op_slots(info):
    """Minimum operation-bearing payload slots under O-prefix/D-suffix packing."""
    m = len(info)
    best = m
    for o in range(0, m + 1):
        d_slots = _assign_d_slots(info, o)
        if d_slots is None:
            continue
        slots = o + len(d_slots)
        if slots < best:
            best = slots
    return best


def _matched_cliffs(ops, aux_bytes, lit_words):
    cliffs = []
    if ops >= 13 and lit_words >= 1:
        cliffs.append("CLIFF-1")
    if aux_bytes > 4 and lit_words > 2:
        cliffs.append("CLIFF-2")
    if aux_bytes > 4 and ops >= 12 and lit_words >= 1:
        cliffs.append("CLIFF-3")
    if ops >= 12 and lit_words >= 3:
        cliffs.append("CLIFF-4")
    if ops >= 11 and lit_words >= 4:
        cliffs.append("CLIFF-5")
    if ops >= 11 and lit_words >= 3:
        cliffs.append("CLIFF-6")
    return cliffs


def _capacity_violations(lowered, info, aux_bytes, x_needed, lit_words):
    cap = CAT.CAPACITY
    groups = lowered.get("groups", [])
    op_count = len(info)
    v = []
    if op_count > cap["max_ops_per_bundle"]:
        v.append("CAPACITY:max_ops_per_bundle")
    if len(groups) > cap["max_groups_per_bundle"]:
        v.append("CAPACITY:max_groups_per_bundle")
    for g in groups:
        if len(g.get("ops", [])) > cap["max_ops_per_group"]:
            v.append("CAPACITY:max_ops_per_group")
            break
    if lit_words > cap["max_literal_slots_effective_v1"]:
        v.append("CAPACITY:max_literal_slots_effective_v1")
    if aux_bytes > cap["max_aux_bytes_per_bundle"]:
        v.append("CAPACITY:max_aux_bytes_per_bundle")
    if x_needed > cap["max_x_syllables"]:
        v.append("CAPACITY:max_x_syllables")
    if info:
        min_total = _min_op_slots(info) + x_needed + lit_words
        if min_total > cap["max_payload_slots"]:
            v.append("CAPACITY:payload_slot_budget")
    return v


# ---------------------------------------------------------------------------
# Planning (capacity check + format selection)
# ---------------------------------------------------------------------------
def _plan(lowered, labels, forced_fmt=None, unresolved_label_value=None,
          data_labels=None):
    if not lowered.get("groups"):
        raise EncodeError("CAPACITY:empty_bundle",
                          "bundle has no groups (DLC-22)")
    info = _analyze_ops(lowered, labels, unresolved_label_value, data_labels)
    if not info:
        raise EncodeError("CAPACITY:empty_bundle",
                          "bundle has no real operations (DLC-22)")
    aux_bytes = sum(r["aux_bytes"] for r in info)
    x_needed = math.ceil(aux_bytes / 4) if aux_bytes else 0
    lit_alloc, lit_words_list = _alloc_literals(info)
    lit_words = len(lit_words_list)
    lit_count = sum(1 for k in lit_alloc if k[0] == 1) * 2 + \
        sum(1 for k in lit_alloc if k[0] == 0)

    operations = len(info)
    shape = {
        "ops": operations,
        "groups": len(lowered.get("groups", [])),
        "aux_bytes": aux_bytes,
        "x_needed": x_needed,
        "lit_words": lit_count,
        "min_op_slots": _min_op_slots(info),
    }
    cliffs = _matched_cliffs(operations, aux_bytes, lit_count)
    violations = _capacity_violations(lowered, info, aux_bytes, x_needed,
                                      lit_count)
    if violations:
        raise EncodeError(
            "CAPACITY",
            "bundle exceeds CAPACITY contract: %s (ops=%d aux=%dB x=%d "
            "lit=%d slots=%d)"
            % (", ".join(violations), operations, aux_bytes, x_needed,
               lit_count, shape["min_op_slots"] + x_needed + lit_count),
            violations=violations, cliffs=cliffs, shape=shape)

    if forced_fmt is not None:
        fmt_obj = OM.FORMAT_BY_ID.get(int(forced_fmt))
        if fmt_obj is None:
            raise EncodeError("DLC-01",
                              "format id %r is not in the v1 catalog"
                              % (forced_fmt,))
        assignment = _try_format(fmt_obj, info, x_needed, lit_count)
        if assignment is None:
            raise EncodeError(
                "FORMAT_DOES_NOT_FIT",
                "bundle does not fit requested format fmt%d (%s)"
                % (fmt_obj["fmt"], fmt_obj["name"]),
                cliffs=cliffs, shape=shape)
        chosen = fmt_obj
    else:
        chosen = None
        assignment = None
        for fmt_obj in sorted(OM.FORMATS,
                              key=lambda f: (f["bundle_bits"], f["fmt"])):
            a = _try_format(fmt_obj, info, x_needed, lit_count)
            if a is not None:
                chosen = fmt_obj
                assignment = a
                break
        if chosen is None:
            raise EncodeError(
                "NO_CATALOG_FORMAT",
                "no v1 catalog format can contain this bundle: ops=%d aux=%dB "
                "(x=%d) lit=%d groups=%d"
                % (operations, aux_bytes, x_needed, lit_count,
                   len(lowered.get("groups", []))),
                cliffs=cliffs, shape=shape)

    return {
        "lowered": lowered,
        "info": info,
        "fmt": chosen,
        "assignment": assignment,
        "lit_alloc": lit_alloc,
        "lit_words": lit_words_list,
        "aux_bytes": aux_bytes,
        "x_needed": x_needed,
        "lit_count": lit_count,
        "shape": shape,
    }


def _finalize_field(enc, lit_alloc):
    if enc[0] == "byte":
        return enc[1]
    _, key, width_bit = enc
    a = lit_alloc.get(key)
    if a is None:  # pragma: no cover - internal invariant
        raise AssertionError("literal %r not allocated" % (key,))
    return OM.a6_enc_litref(a["width"], a["index"])


def _encode_o_word(rec, lit_alloc):
    model = rec["model"]
    fields = [_finalize_field(e, lit_alloc) for e in rec["fields"]]
    while len(fields) < 3:
        fields.append(0)
    vals = {
        "opcode": model.opcode,
        "opA": fields[0],
        "opB": fields[1],
        "opC": fields[2],
    }
    # Only used operand bytes are non-zero; unused are forced to 0x00.
    word = 0
    for pos, name in enumerate(("opA", "opB", "opC")):
        if pos < model.o_operand_bytes:
            word |= (vals[name] & 0xFF) << OM.O_WORD_FIELDS[name]["lo"]
    word |= (model.opcode & 0xFF) << OM.O_WORD_FIELDS["opcode"]["lo"]
    return word


def _emit_from_plan(plan):
    fmt = plan["fmt"]
    fid = fmt["fmt"]
    nO, nD, nX, nL = fmt["nO"], fmt["nD"], fmt["nX"], fmt["nL"]
    info = plan["info"]
    assignment = plan["assignment"]
    o_used = assignment["o_used"]
    d_slots = assignment["d_slots"]
    lit_alloc = plan["lit_alloc"]
    lit_words = plan["lit_words"]

    # Slot indices for each real op (for group mask).
    for i in range(o_used):
        info[i]["slot"] = i
    for s, pair in enumerate(d_slots):
        for rec in pair:
            if rec is not None:
                rec["slot"] = nO + s

    last_op_slot = (nO + len(d_slots) - 1) if d_slots else (o_used - 1)
    if last_op_slot < 0:
        raise EncodeError("CAPACITY:empty_bundle",
                          "bundle has no operation-bearing slot (DLC-22)")

    groups = plan["lowered"]["groups"]
    grp_mask = 0
    # Boundary after every group except the last (real op-bearing slot).
    last_group_index = len(groups) - 1
    for gi, group in enumerate(groups):
        if gi == last_group_index:
            continue
        recs = [r for r in info if r["group"] == gi]
        if not recs:
            continue
        boundary_slot = recs[-1]["slot"]
        if not (0 <= boundary_slot < last_op_slot):
            raise AssertionError("illegal group boundary slot %d (last=%d)"
                                 % (boundary_slot, last_op_slot))
        grp_mask |= 1 << boundary_slot

    header_word = OM.pack_bits(OM.HEADER_FIELDS, {
        "fmt": fid, "grp_mask": grp_mask, "reserved": 0})
    words = [header_word]

    # O slots
    for i in range(nO):
        if i < o_used:
            words.append(_encode_o_word(info[i], lit_alloc))
        else:
            words.append((OM.O_SENTINEL & 0xFF)
                         << OM.O_WORD_FIELDS["opcode"]["lo"])

    # D slots
    sent_half = OM.encode_d_sentinel_half()
    for s in range(nD):
        if s < len(d_slots):
            pair = d_slots[s]
            first, second = pair[0], pair[1]
            h0 = OM.encode_d_half(first["d_plan"])
            h1 = (OM.encode_d_half(second["d_plan"])
                  if second is not None else sent_half)
        else:
            h0 = sent_half
            h1 = sent_half
        # D_SYLLABLE_LAYOUT: H0 (program-order first/low) = bits[31:16],
        # H1 = bits[15:0].
        words.append(((h0 & 0xFFFF) << 16) | (h1 & 0xFFFF))

    # X slots (byte_aligned; concatenated 4*nX byte array)
    x_bytes = [0] * (4 * nX)
    cursor = 0
    for rec in info:
        vals = rec["aux_vals"]
        widths = rec["aux_widths"]
        for val, w in zip(vals, widths):
            if w != 1:
                raise EncodeError(
                    "UNSUPPORTED_OP",
                    "aux field byte_width %d not supported" % w)
            if cursor >= len(x_bytes):
                # chosen format fit-checked so this should not happen
                raise EncodeError("FORMAT_DOES_NOT_FIT",
                                  "aux demand exceeds X capacity")
            x_bytes[cursor] = val & 0xFF
            cursor += 1
    for s in range(nX):
        chunk = x_bytes[4 * s:4 * s + 4]
        w = chunk[0] | (chunk[1] << 8) | (chunk[2] << 16) | (chunk[3] << 24)
        words.append(w)

    # L slots (unused -> 0x00000000)
    for i in range(nL):
        words.append(lit_words[i] if i < len(lit_words) else 0)

    out = bytearray()
    for w in words:
        out.extend(int(w & MASK32).to_bytes(4, "little"))
    return bytes(out)


# ---------------------------------------------------------------------------
# FormatCatalog provider
# ---------------------------------------------------------------------------
_DEVICE_FORMAT_ID_RE = None


def _fmt_id_string(fid):
    return "fmt%d" % int(fid)


def _parse_format_id(format_id):
    if isinstance(format_id, int):
        return format_id
    if isinstance(format_id, str) and format_id.startswith("fmt"):
        try:
            return int(format_id[3:], 10)
        except ValueError:
            return None
    return None


class BinaryFormatProvider(FormatCatalog):
    """Real v1.0 FormatCatalog provider + encoder entry points."""

    catalog_id = "nwisa-v1.0-binary"

    def capability(self):
        cap = CAT.CAPACITY
        return {
            "catalog_id": self.catalog_id,
            "max_ops_per_group": cap["max_ops_per_group"],
            "max_ops_per_bundle": cap["max_ops_per_bundle"],
            "imm_ranges": {
                "mem_offset": [MEM_OFF_LO, MEM_OFF_HI],
                "small_imm": [-32, 31],
                "imm64": [IMM64_MIN, IMM64_MAX],
            },
            "temp_index_max": SPEC.TEMP_WINDOW - 1,
            "operand_classes_supported": sorted(SPEC.OPERAND_KINDS),
            "max_groups_per_bundle": cap["max_groups_per_bundle"],
            "max_literal_slots_effective_v1":
                cap["max_literal_slots_effective_v1"],
            "max_x_syllables": cap["max_x_syllables"],
            "max_aux_bytes_per_bundle": cap["max_aux_bytes_per_bundle"],
            "max_payload_slots": cap["max_payload_slots"],
        }

    def select_format(self, bundle_ir):
        try:
            lowered = lower_bundle(bundle_ir)
            # Checker-time capability query only needs existence of some fit;
            # branch labels are resolved later by the program layout pass.
            plan = _plan(lowered, labels={}, unresolved_label_value=0)
        except EncodeError:
            return NO_FIT
        return _fmt_id_string(plan["fmt"]["fmt"])

    def encode(self, bundle_ir, format_id=None, resolved_labels=None,
               data_labels=None):
        lowered = lower_bundle(bundle_ir)
        labels = resolved_labels or {}
        fid = None
        if format_id is not None and format_id != NO_FIT:
            fid = _parse_format_id(format_id)
            if fid is None:
                raise EncodeError("DLC-01",
                                  "invalid format id %r" % (format_id,))
        plan = _plan(lowered, labels, forced_fmt=fid, data_labels=data_labels)
        return _emit_from_plan(plan)

    def decode(self, data):
        from ..dec.decoder import decode_bundle
        return decode_bundle(data)

    # convenience for diagnostics/reporting
    def plan(self, bundle_ir, resolved_labels=None):
        lowered = lower_bundle(bundle_ir)
        return _plan(lowered, resolved_labels or {})
