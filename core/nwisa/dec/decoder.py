"""Reference decoder for the frozen NWISA v1.0 binary encoding.

Implements the inverse path and enforces DLC-01..23 as format-level legality
checks (the rule id is attached to every rejection).  All layout/opcode/
schema/aux/sentinel/capacity facts are derived from catalog_draft.py through
``nwisa.enc.opmodel``.
"""

from __future__ import annotations

from ..spec import nwisa_spec as SPEC
from ..enc import opmodel as OM
from ..enc.opmodel import CAT, HEADER_FIELDS, O_WORD_FIELDS, D_HALF_FIELDS

MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1
SIGNED32_MIN = SPEC.LEGALITY["signed32_min"]
SIGNED32_MAX = SPEC.LEGALITY["signed32_max"]
MEM_OFF_LO = SPEC.LEGALITY["imm12_min"]
MEM_OFF_HI = SPEC.LEGALITY["imm12_max"]

D_SENTINEL = OM.D_SENTINEL
O_SENTINEL = OM.O_SENTINEL
D_RESERVED = set(OM.D_RESERVED)
D_FUNC_NAME = OM.D_FUNC_NAME_BY_CODE
D_FLAG_SIZE_BIT = OM.D_FLAG_SIZE_BIT
D_FLAG_B_BIT = OM.D_FLAG_B_BIT
D_FLAG_C_BIT = OM.D_FLAG_C_BIT
D_IMM_MIN = OM.D_IMM_MIN
D_IMM_MAX = OM.D_IMM_MAX

# D half placement parsed from D_SYLLABLE_LAYOUT: H0 (first/low) = bits[31:16],
# H1 (second/high) = bits[15:0].
D_H0_SHIFT = 16
D_H1_SHIFT = 0

PRED_LOGIC_MNEMONICS = ("pand", "por", "pxor", "pnot", "pmov")
CF_MNEMONICS = tuple(SPEC.CONTROL_FLOW_MNEMONICS)
TRAP_MNEMONICS = tuple(SPEC.TRAP_MNEMONICS)


class DecodeError(Exception):
    """Binary rejection.  ``rule_id`` is a DLC id or a generic code."""

    def __init__(self, rule_id, message, detail=None):
        Exception.__init__(self, "%s: %s" % (rule_id, message))
        self.rule_id = rule_id
        self.code = rule_id
        self.message = message
        self.detail = dict(detail or {})

    def to_dict(self):
        return {"rule_id": self.rule_id, "message": self.message,
                "detail": dict(self.detail)}


def _get_bits(fields, name, word):
    f = fields[name]
    mask = (1 << f["width"]) - 1
    return (word >> f["lo"]) & mask


def _make_op(mnemonic, ext, guard, suffixes, operands):
    return {
        "mnemonic": mnemonic,
        "ext": ext,
        "guard": guard,
        "suffixes": suffixes,
        "operands": list(operands),
        "hints": {},
        "decisions": {},
    }


def _gpr_operand(n):
    return {"kind": SPEC.KIND_ARCH_REG, "value": "r%d" % n, "width": 64}


def _temp_operand(n):
    return {"kind": SPEC.KIND_LOCAL_TEMP, "value": "@%d" % n, "width": 64}


def _pred_operand(n, kind):
    return {"kind": kind, "value": "p%d" % n, "width": 1}


def _imm_operand(value, width):
    return {"kind": SPEC.KIND_IMM, "value": value, "width": width}


class _LiteralTracker(object):
    def __init__(self, l_words, nL):
        self.l_words = l_words
        self.nL = nL
        self.roles = {}

    def claim(self, slot, role):
        prev = self.roles.get(slot)
        if prev is not None and prev != role:
            raise DecodeError(
                "DLC-13",
                "L slot %d claimed as both %s and %s" % (slot, prev, role),
                {"slot": slot, "roles": [prev, role]})
        self.roles[slot] = role

    def resolve(self, byte):
        info = OM.a6_decode_byte(byte)
        width = info["width"]
        idx = info["index"]
        if width == 0:
            if idx >= self.nL:
                raise DecodeError(
                    "DLC-03",
                    "LITREF width=0 index %d >= nL %d" % (idx, self.nL),
                    {"index": idx, "nL": self.nL})
            self.claim(idx, "32")
            raw = self.l_words[idx] & MASK32
            val = raw - (1 << 32) if raw & 0x80000000 else raw
            return {"category": "LITREF", "width": 0, "value": val,
                    "ir_width": 32}
        # width == 1: 64-bit aligned pair
        if idx % 2 != 0:
            raise DecodeError(
                "DLC-04",
                "LITREF width=1 index %d is not even" % idx,
                {"index": idx, "nL": self.nL})
        if idx + 1 >= self.nL:
            raise DecodeError(
                "DLC-04",
                "LITREF width=1 pair %d/%d exceeds nL %d"
                % (idx, idx + 1, self.nL),
                {"index": idx, "nL": self.nL})
        self.claim(idx, "64-low")
        self.claim(idx + 1, "64-high")
        raw64 = (self.l_words[idx] | (self.l_words[idx + 1] << 32)) & MASK64
        return {"category": "LITREF", "width": 1, "value": raw64,
                "ir_width": 64}

    def check_unreferenced_zero(self):
        for slot in range(self.nL):
            if slot not in self.roles and (self.l_words[slot] & MASK32) != 0:
                raise DecodeError(
                    "DLC-13",
                    "unreferenced L slot %d is nonzero (0x%08X)"
                    % (slot, self.l_words[slot] & MASK32),
                    {"slot": slot})


def _validate_modifier(entry, modval):
    be = (modval >> 2) & 1
    ordv = modval & 0x3
    mnem = entry["mnemonic"]
    spec_entry = SPEC.OP_BY_MNEMONIC[mnem]
    allowed = set(spec_entry["modifiers"])
    is_atomic_like = (entry["family"] == "ATOMIC" or mnem in ("lr", "sc"))
    ord_name = {0: None, 1: "aq", 2: "rl", 3: "so"}[ordv]
    if ordv == 3:
        # .so is permitted only on plain load/store (incl. ldx/stx).
        if is_atomic_like:
            raise DecodeError(
                "DLC-16", "atomic .so modifier rejected (opcode 0x%02X %s)"
                % (entry["opcode"], mnem),
                {"opcode": entry["opcode"], "modifier": modval})
        if "so" not in allowed:
            raise DecodeError(
                "DLC-10", "modifier .so illegal for %s" % mnem,
                {"opcode": entry["opcode"], "modifier": modval})
    elif ord_name is not None and ord_name not in allowed:
        raise DecodeError(
            "DLC-10", "ordering modifier .%s illegal for %s"
            % (ord_name, mnem),
            {"opcode": entry["opcode"], "modifier": modval})
    if be and "be" not in allowed:
        raise DecodeError(
            "DLC-10", "modifier .be illegal for %s" % mnem,
            {"opcode": entry["opcode"], "modifier": modval})
    # Atomic be=1 with non-.so is DLC-10 (atomic .so is DLC-16 above).
    if is_atomic_like and be and ordv != 3:
        raise DecodeError(
            "DLC-10", "atomic .be modifier rejected (opcode 0x%02X %s)"
            % (entry["opcode"], mnem),
            {"opcode": entry["opcode"], "modifier": modval})
    return {"be": bool(be), "ord": ord_name}


def _modifier_suffixes(modinfo):
    out = {}
    active = []
    if modinfo["be"]:
        active.append(SPEC.SUFFIX_BE)
    if modinfo["ord"] is not None:
        active.append(modinfo["ord"])
    for name in SPEC.SUFFIX_MODIFIERS:
        if name in active:
            out[name] = True
    return out


def _d_operand_from_field(val, is_imm):
    if is_imm:
        if not D_IMM_MIN <= val <= D_IMM_MAX:
            raise DecodeError("DLC-14", "D SIMM %d out of range" % val)
        return _imm_operand(val, 32)
    if not 0 <= val <= OM.D_REG_MAX:
        raise DecodeError("DLC-14", "D GPR r%d out of range" % val)
    return _gpr_operand(val)


def _decode_d_half(half):
    f = OM.decode_d_half(half)
    opcode = f["opcode"]
    if opcode == D_SENTINEL:
        if f["A"] or f["B"] or f["C"] or f["flags"]:
            raise DecodeError(
                "DLC-17",
                "D sentinel half has nonzero operand/flags fields",
                {"half": half})
        return None
    if opcode in D_RESERVED:
        raise DecodeError("DLC-14", "reserved D opcode %d" % opcode,
                          {"opcode": opcode})
    name = D_FUNC_NAME.get(opcode)
    if name is None:
        raise DecodeError("DLC-14", "unknown D opcode %d" % opcode,
                          {"opcode": opcode})
    flags = f["flags"]
    size = "d" if (flags & (1 << D_FLAG_SIZE_BIT)) else "w"
    b_imm = bool(flags & (1 << D_FLAG_B_BIT))
    c_imm = bool(flags & (1 << D_FLAG_C_BIT))
    A, B, C = f["A"], f["B"], f["C"]
    dst = _gpr_operand(A)
    if name == "not":
        if C != 0 or c_imm:
            raise DecodeError(
                "DLC-14",
                "D not must have C=0 and C_imm=0 (C=%d C_imm=%d)"
                % (C, int(c_imm)), {"C": C, "C_imm": int(c_imm)})
        operands = [dst, _d_operand_from_field(B, b_imm)]
    else:
        operands = [dst,
                    _d_operand_from_field(B, b_imm),
                    _d_operand_from_field(C, c_imm)]
    return _make_op("%s.%s" % (name, size), "base", None, {}, operands)


def _build_operands(model, field_values, aux_record):
    """Reconstruct the IR operand list in original spec operand order."""
    by_idx = {}
    mem_acc = {}
    for fdesc, val in zip(model.fields, field_values):
        idx = fdesc["operand_index"]
        if fdesc["subrole"] is not None:
            mem_acc.setdefault(idx, {})[fdesc["subrole"]] = val
        else:
            by_idx[idx] = val

    operands = []
    spec_entry = model.spec_entry
    for idx, spec_opnd in enumerate(spec_entry["operands"]):
        if idx in model.excluded:
            aux_name = model.aux_for_operand.get(idx)
            if aux_name is None or aux_name not in aux_record:
                raise AssertionError("missing aux field for excluded operand")
            p = aux_record[aux_name]
            kind = model.operand_kind_for_index(idx)
            if kind is None:
                kind = SPEC.KIND_PRED_REG
            operands.append(_pred_operand(p, kind))
            continue
        if SPEC.KIND_MEM in spec_opnd["kinds"]:
            modes = tuple(spec_opnd.get("addr_modes", ()))
            acc = mem_acc[idx]
            base_val = acc["base"]
            base_idx = (base_val["index"] if isinstance(base_val, dict)
                        else base_val)
            if not isinstance(base_idx, int):
                raise AssertionError("MEM base was not decoded as GPR index")
            if modes == ("base_only",):
                mem = {"mode": "base_only", "base": "r%d" % base_idx,
                       "index": None, "disp": 0}
            elif modes == ("base_idx",):
                index_val = acc["index"]
                index_idx = (index_val["index"] if isinstance(index_val, dict)
                             else index_val)
                mem = {"mode": "base_idx", "base": "r%d" % base_idx,
                       "index": "r%d" % index_idx, "disp": 0}
            else:
                off_val = acc["offset"]
                disp = (off_val["value"] if isinstance(off_val, dict)
                        else off_val)
                mem = {"mode": "base_imm", "base": "r%d" % base_idx,
                       "index": None, "disp": int(disp)}
            bits = SPEC.SIZE_BITS[model.size]
            operands.append({"kind": SPEC.KIND_MEM, "value": mem,
                             "width": bits})
            continue
        val = by_idx[idx]
        cat = val["category"]
        if cat == "GPR":
            operands.append(_gpr_operand(val["index"]))
        elif cat == "TEMP":
            operands.append(_temp_operand(val["index"]))
        elif cat == "PRED":
            kind = model.operand_kind_for_index(idx)
            if kind is None:
                kind = SPEC.KIND_PRED_REG
            operands.append(_pred_operand(val["index"], kind))
        elif cat == "SIMM":
            operands.append(_imm_operand(val["value"], 32))
        elif cat == "LITREF":
            operands.append(_imm_operand(val["value"], val["ir_width"]))
        else:
            raise AssertionError("unexpected decoded category %r" % cat)
    return operands


def decode_bundle(data):
    """Decode one bundle byte string to BundleIR; raise DecodeError on DLC."""
    if not isinstance(data, (bytes, bytearray)):
        raise DecodeError("E_BUNDLE_LENGTH", "data must be bytes")
    data = bytes(data)
    if len(data) < 4:
        raise DecodeError("E_BUNDLE_LENGTH",
                          "bundle shorter than 4-byte header", {"len": len(data)})
    header = int.from_bytes(data[0:4], "little")
    fmt = _get_bits(HEADER_FIELDS, "fmt", header)
    if fmt not in OM.FORMAT_BY_ID:
        raise DecodeError("DLC-01", "format id %d not allocated" % fmt,
                          {"fmt": fmt})
    reserved = _get_bits(HEADER_FIELDS, "reserved", header)
    if reserved != 0:
        raise DecodeError("DLC-02", "header reserved bits nonzero (0x%X)"
                          % reserved, {"reserved": reserved})
    fmt_obj = OM.FORMAT_BY_ID[fmt]
    payload_slots = fmt_obj["payload_slots"]
    expected_len = 4 + 4 * payload_slots
    if len(data) != expected_len:
        raise DecodeError(
            "E_BUNDLE_LENGTH",
            "bundle length %d != fmt%d expected %d"
            % (len(data), fmt, expected_len),
            {"len": len(data), "expected": expected_len, "fmt": fmt})
    grp_mask = _get_bits(HEADER_FIELDS, "grp_mask", header)

    slot_words = []
    off = 4
    for _i in range(payload_slots):
        slot_words.append(int.from_bytes(data[off:off + 4], "little"))
        off += 4

    kinds = fmt_obj["slots"]
    x_bytes = []
    l_words = []
    for kind, word in zip(kinds, slot_words):
        if kind == "X":
            x_bytes.extend(word.to_bytes(4, "little"))
        elif kind == "L":
            l_words.append(word)
    nL = len(l_words)
    tracker = _LiteralTracker(l_words, nL)

    aux_cursor = 0
    slot_ops = [[] for _ in range(payload_slots)]

    for slot_index, (kind, word) in enumerate(zip(kinds, slot_words)):
        if kind == "O":
            opcode = _get_bits(O_WORD_FIELDS, "opcode", word)
            opA = _get_bits(O_WORD_FIELDS, "opA", word)
            opB = _get_bits(O_WORD_FIELDS, "opB", word)
            opC = _get_bits(O_WORD_FIELDS, "opC", word)
            if opcode == O_SENTINEL:
                if opA or opB or opC:
                    raise DecodeError(
                        "DLC-17",
                        "O sentinel 0xB1 slot %d has nonzero operand bytes"
                        % slot_index,
                        {"slot": slot_index})
                continue
            entry = OM.OPCODE_BY_CODE.get(opcode)
            if entry is None or entry["range"] == OM.RANGE_FREE:
                raise DecodeError(
                    "DLC-18",
                    "reserved O opcode 0x%02X at slot %d"
                    % (opcode, slot_index),
                    {"opcode": opcode, "slot": slot_index})
            model = OM.get_model(entry)
            bytes3 = [opA, opB, opC]
            for pos in range(3):
                if model.schema[pos] is None and bytes3[pos] != 0:
                    raise DecodeError(
                        "DLC-06",
                        "unused O operand byte pos %d nonzero (0x%02X) "
                        "for opcode 0x%02X" % (pos, bytes3[pos], opcode),
                        {"opcode": opcode, "pos": pos})

            # Auxiliary field records (byte_aligned, program order over O).
            if aux_cursor + model.aux_bytes > len(x_bytes):
                raise DecodeError(
                    "DLC-11",
                    "aux demand overflow: cursor %d + demand %d > %d X bytes"
                    % (aux_cursor, model.aux_bytes, len(x_bytes)),
                    {"cursor": aux_cursor, "demand": model.aux_bytes,
                     "capacity": len(x_bytes)})
            aux_record = {}
            modinfo = None
            for fld in model.aux_fields:
                name = fld["name"]
                bits = fld["bits"]
                w = fld.get("byte_width", 1)
                if w != 1:
                    raise DecodeError("DLC-11",
                                      "unsupported aux byte width %d" % w)
                byte = x_bytes[aux_cursor]
                aux_cursor += 1
                if byte >> bits != 0:
                    raise DecodeError(
                        "DLC-13",
                        "aux record %s has nonzero reserved high bits "
                        "(byte 0x%02X)" % (name, byte),
                        {"field": name, "byte": byte})
                val = byte & ((1 << bits) - 1)
                if name == "modifier":
                    modinfo = _validate_modifier(entry, val)
                    aux_record[name] = val
                else:
                    if name == "carry_cout" and val == 0:
                        raise DecodeError(
                            "DLC-09",
                            "carry_cout predicate p0 is illegal",
                            {"field": name})
                    aux_record[name] = val

            field_values = []
            for fdesc in model.fields:
                pos = fdesc["pos"]
                byte = bytes3[pos]
                dec = OM.a6_decode_byte(byte)
                cat = dec["category"]
                if cat == "FPR" or cat not in fdesc["allowed"]:
                    raise DecodeError(
                        "DLC-19",
                        "operand category %s not allowed in role %s "
                        "(opcode 0x%02X pos %d)" % (cat, fdesc["role"],
                                                    opcode, pos),
                        {"opcode": opcode, "pos": pos, "category": cat,
                         "role": fdesc["role"]})
                if cat == "LITREF":
                    res = tracker.resolve(byte)
                    val = {"category": "LITREF", "value": res["value"],
                           "ir_width": res["ir_width"]}
                    if fdesc["role"] == "offset":
                        if res["width"] == 1:
                            raise DecodeError(
                                "DLC-20",
                                "memory offset LITREF width=1 is illegal",
                                {"opcode": opcode})
                        if not MEM_OFF_LO <= res["value"] <= MEM_OFF_HI:
                            raise DecodeError(
                                "DLC-20",
                                "memory offset literal %d outside [%d,%d]"
                                % (res["value"], MEM_OFF_LO, MEM_OFF_HI),
                                {"value": res["value"]})
                    if (fdesc["role"] == "target" and
                            model.mnemonic in CF_MNEMONICS and
                            res["width"] == 1):
                        raise DecodeError(
                            "DLC-23",
                            "branch target LITREF width=1 is illegal",
                            {"opcode": opcode})
                elif cat in ("GPR", "TEMP", "PRED"):
                    if cat == "PRED" and fdesc["role"] == "pd":
                        p = dec["index"]
                        if model.mnemonic == "cmp":
                            if p < 2 or p > 30 or p % 2 != 0:
                                raise DecodeError(
                                    "DLC-07",
                                    "cmp pair destination p%d must be even "
                                    "in p2..p30" % p,
                                    {"pred": p})
                        elif model.mnemonic in PRED_LOGIC_MNEMONICS:
                            if not 1 <= p <= 31:
                                raise DecodeError(
                                    "DLC-08",
                                    "predicate-logic destination p%d must be "
                                    "p1..p31" % p, {"pred": p})
                    val = {"category": cat, "index": dec["index"]}
                elif cat == "SIMM":
                    val = {"category": "SIMM", "value": dec["value"]}
                else:
                    raise AssertionError("unexpected category %r" % cat)
                field_values.append(val)

            operands = _build_operands(model, field_values, aux_record)
            guard = None
            if model.range == OM.RANGE_GUARD:
                guard = "p%d" % aux_record["guard_predicate"]
            suffixes = (_modifier_suffixes(modinfo)
                        if model.range == OM.RANGE_MODIFIER and modinfo
                        else {})
            mnemonic = OM.canonical_mnemonic(entry)
            ext = SPEC.OP_BY_MNEMONIC[entry["mnemonic"]]["ext"]
            op = _make_op(mnemonic, ext, guard, suffixes, operands)
            slot_ops[slot_index].append(op)
        elif kind == "D":
            h0 = (word >> D_H0_SHIFT) & 0xFFFF
            h1 = (word >> D_H1_SHIFT) & 0xFFFF
            for half in (h0, h1):
                op = _decode_d_half(half)
                if op is not None:
                    slot_ops[slot_index].append(op)
        # X/L slots carry no operations

    # Trailing unused X bytes must be 0 (DLC-13).
    for i in range(aux_cursor, len(x_bytes)):
        if x_bytes[i] != 0:
            raise DecodeError(
                "DLC-13",
                "unused X byte %d is nonzero (0x%02X)" % (i, x_bytes[i]),
                {"byte_index": i, "byte": x_bytes[i]})
    tracker.check_unreferenced_zero()

    # Nonempty bundle (DLC-22 / R-7) and group mask validation (DLC-12).
    real_slots = [j for j in range(payload_slots) if slot_ops[j]]
    if not real_slots:
        raise DecodeError("DLC-22", "all-sentinel empty bundle")
    last_op_slot = max(real_slots)
    grp_mask_bits = grp_mask
    for j in range(15):
        bit = (grp_mask_bits >> j) & 1
        if not bit:
            continue
        if j >= payload_slots:
            raise DecodeError(
                "DLC-12",
                "grp_mask bit %d set for slot >= payload_slots %d"
                % (j, payload_slots), {"slot": j})
        if kinds[j] not in ("O", "D") or not slot_ops[j]:
            raise DecodeError(
                "DLC-12",
                "grp_mask bit %d set on zero-op/X/L slot" % j,
                {"slot": j, "kind": kinds[j]})
        if j == last_op_slot:
            raise DecodeError(
                "DLC-12",
                "grp_mask bit %d set on last_op_slot (trailing-group hole)"
                % j, {"slot": j})
        if j > last_op_slot:
            raise DecodeError(
                "DLC-12",
                "grp_mask bit %d set after last_op_slot %d"
                % (j, last_op_slot), {"slot": j})

    # Build groups from validated boundaries.
    groups = []
    current = []
    for j in range(payload_slots):
        for op in slot_ops[j]:
            current.append(op)
        if (grp_mask_bits >> j) & 1:
            if not current:
                raise DecodeError("DLC-12",
                                  "group boundary at empty slot %d" % j)
            groups.append({"ops": current})
            current = []
    if current:
        groups.append({"ops": current})

    # DLC-21: at most one real CF in the last nonempty group; at most one trap.
    flat_ops = []
    for gi, g in enumerate(groups):
        for op in g["ops"]:
            flat_ops.append((gi, op))
    cf = [(gi, op) for gi, op in flat_ops
          if op["mnemonic"] in CF_MNEMONICS]
    traps = [(gi, op) for gi, op in flat_ops
             if op["mnemonic"] in TRAP_MNEMONICS]
    if len(cf) > 1:
        raise DecodeError("DLC-21",
                          "more than one control-flow op in bundle (%d)"
                          % len(cf), {"count": len(cf)})
    if len(cf) == 1 and cf[0][0] != len(groups) - 1:
        raise DecodeError(
            "DLC-21",
            "control-flow op in group %d is not in last group %d"
            % (cf[0][0], len(groups) - 1),
            {"group": cf[0][0], "last_group": len(groups) - 1})
    if len(traps) > 1:
        raise DecodeError("DLC-21",
                          "more than one trap op in bundle (%d)" % len(traps),
                          {"count": len(traps)})

    return {
        "bundle_id": 0,
        "groups": groups,
        "isa_set": list(SPEC.SUPPORTED_EXTENSIONS),
    }


def decode_program(data):
    """Decode a concatenated stream of bundles into a list of BundleIR."""
    data = bytes(data)
    bundles = []
    off = 0
    while off < len(data):
        if off + 4 > len(data):
            raise DecodeError("E_BUNDLE_LENGTH", "truncated header at end")
        header = int.from_bytes(data[off:off + 4], "little")
        fmt = _get_bits(HEADER_FIELDS, "fmt", header)
        if fmt not in OM.FORMAT_BY_ID:
            raise DecodeError("DLC-01", "format id %d not allocated" % fmt,
                              {"fmt": fmt, "offset": off})
        fmt_obj = OM.FORMAT_BY_ID[fmt]
        blen = 4 + 4 * fmt_obj["payload_slots"]
        if off + blen > len(data):
            raise DecodeError("E_BUNDLE_LENGTH",
                              "truncated bundle at offset %d" % off,
                              {"offset": off})
        b = decode_bundle(data[off:off + blen])
        b["bundle_id"] = len(bundles)
        bundles.append(b)
        off += blen
    return bundles


def disassemble_bundle(data):
    """Hex + decoded-operation dump (optional annotate format)."""
    data = bytes(data)
    b = decode_bundle(data)
    header = int.from_bytes(data[0:4], "little")
    fmt = _get_bits(HEADER_FIELDS, "fmt", header)
    grp_mask = _get_bits(HEADER_FIELDS, "grp_mask", header)
    lines = []
    lines.append("fmt=%d (%s) grp_mask=0x%04X bytes=%d"
                 % (fmt, OM.FORMAT_BY_ID[fmt]["name"], grp_mask, len(data)))
    lines.append("hex: " + data.hex())
    for gi, g in enumerate(b["groups"]):
        lines.append("group %d:" % gi)
        for op in g["ops"]:
            ops = ", ".join("%s=%r" % (o["kind"], o["value"])
                            for o in op["operands"])
            guard = "(%s) " % op["guard"] if op["guard"] else ""
            mods = "".join("." + k for k in op["suffixes"])
            lines.append("  %s%s%s %s" % (guard, op["mnemonic"], mods, ops))
    return "\n".join(lines)
