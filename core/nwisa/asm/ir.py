"""Bundle IR schema helpers and JSON serialization (toolchain-design §1.3.1).

BundleIR = {
  label?, bundle_id,
  groups: [ {ops: [OpIR, ...]}, ... ],
  isa_set: ["base", "p", "d"],
}
OpIR = {
  mnemonic, ext, guard, suffixes, operands, hints, decisions
}
operand = {kind, value, width}

`mnemonic` is the canonical token including size/condition (e.g. "add.d",
"cmp.lt.w", "ld.w.be" modifiers are NOT included; they live in `suffixes`).
"""

from __future__ import annotations

import json

from ..spec import nwisa_spec as SPEC

IR_VERSION = "nwisa-bundle-ir-v0.2"
IR_FORMAT_TAG = "bundle-ir"

_SUFFIX_ORDER = SPEC.SUFFIX_MODIFIERS


def make_operand(kind, value, width=64):
    return {"kind": kind, "value": value, "width": width}


def make_suffixes(suffixes):
    """Normalize a suffix tuple/list into the IR dict (true keys only, fixed order)."""
    s = set(suffixes or ())
    out = {}
    for name in _SUFFIX_ORDER:
        if name in s:
            out[name] = True
    return out


def make_op(mnemonic, ext, guard, suffixes, operands, hints=None, decisions=None):
    return {
        "mnemonic": mnemonic,
        "ext": ext,
        "guard": guard,
        "suffixes": make_suffixes(suffixes) if not isinstance(suffixes, dict)
        else dict(suffixes),
        "operands": list(operands),
        "hints": dict(hints) if hints else {},
        "decisions": dict(decisions) if decisions else {},
    }


def make_group(ops):
    return {"ops": list(ops)}


def make_bundle(bundle_id, label, groups, isa_set):
    out = {}
    if label is not None:
        out["label"] = label
    out["bundle_id"] = int(bundle_id)
    out["groups"] = list(groups)
    out["isa_set"] = sorted(set(isa_set),
                            key=lambda e: SPEC.SUPPORTED_EXTENSIONS.index(e)
                            if e in SPEC.SUPPORTED_EXTENSIONS else 99)
    return out


def make_program(bundles):
    return {
        "ir_version": IR_VERSION,
        "spec_version": SPEC.SPEC_VERSION,
        "bundles": list(bundles),
    }


def iter_ops(bundle):
    """Yield (group_index, op_index_within_group, global_slot, op) in order."""
    slot = 0
    for gi, group in enumerate(bundle.get("groups", [])):
        for oi, op in enumerate(group.get("ops", [])):
            yield gi, oi, slot, op
            slot += 1


def flatten_ops(bundle):
    return [(gi, oi, slot, op)
            for gi, oi, slot, op in iter_ops(bundle)]


def canonical_json(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)


def dump_ir(program, indent=2):
    return json.dumps(program, indent=indent, ensure_ascii=True) + "\n"


def load_ir(path):
    with open(path, "r") as f:
        return json.load(f)


def write_ir(program, path):
    with open(path, "w") as f:
        f.write(dump_ir(program))
