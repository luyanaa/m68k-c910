"""Program layout / label resolution and IR round-trip comparison.

Branches encode a signed byte offset relative to the current bundle start
(R-9).  Because a bundle's own format depends on whether a label operand needs
a SIMM signed-6 byte or a width=0 32-bit literal, the layout is solved by a
bounded fixed-point iteration over bundle offsets.  Bundles are never split.

The comparator checks exact IR-level semantics after canonical lowering
(li -> or.d) and compares decoded operands with the encoder's resolved label
offsets.
"""

from __future__ import annotations

import copy

from ..spec import nwisa_spec as SPEC
from ..sim import state as SIMSTATE
from . import opmodel as OM
from . import encoder as ENC

MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1


def _iter_ops(bundle):
    for group in bundle.get("groups", []):
        for op in group.get("ops", []):
            yield op


def _collect_label_refs(program):
    refs = set()
    for bundle in program.get("bundles", []):
        for op in _iter_ops(bundle):
            for opnd in op.get("operands", []):
                if isinstance(opnd, dict) and opnd.get("kind") == SPEC.KIND_LABEL:
                    refs.add(opnd.get("value"))
    return refs


def encode_program(program, max_iters=100):
    """Encode a BundleIR program; returns layout dict with stream bytes."""
    bundles = program.get("bundles", [])
    defined = [b.get("label") for b in bundles if b.get("label") is not None]
    if len(set(defined)) != len(defined):
        raise ENC.EncodeError("UNRESOLVED_LABEL", "duplicate bundle labels")
    refs = _collect_label_refs(program)
    missing = refs - set(defined)
    if missing:
        raise ENC.EncodeError("UNRESOLVED_LABEL",
                              "undefined branch label(s): %s"
                              % ", ".join(sorted(missing)))

    # Absolute-address relocation values for non-branch label operands use
    # the standalone logical base PC/stride (matching the reference SRM);
    # external linkers would apply ABS32/ABS64 relocations out-of-band.
    label_bundle_index = {b.get("label"): i for i, b in enumerate(bundles)
                          if b.get("label") is not None}
    data_label_values = {
        name: (SIMSTATE.DEFAULT_BASE_PC +
               label_bundle_index[name] * SIMSTATE.DEFAULT_BUNDLE_STRIDE)
        & MASK64
        for name in defined}

    abs_labels = {name: 0 for name in defined}
    last_blobs = None
    last_formats = None
    for it in range(max_iters):
        blobs = []
        formats = []
        plans = []
        new_abs = {}
        off = 0
        for b in bundles:
            rel = {name: abs_labels[name] - off for name in abs_labels}
            lowered = ENC.lower_bundle(b)
            plan = ENC._plan(lowered, rel, data_labels=data_label_values)
            blob = ENC._emit_from_plan(plan)
            plans.append(plan)
            blobs.append(blob)
            formats.append(plan["fmt"]["fmt"])
            if b.get("label") is not None:
                new_abs[b["label"]] = off
            off += len(blob)
        done = (new_abs == abs_labels and last_blobs == blobs)
        abs_labels = new_abs
        last_blobs = blobs
        last_formats = formats
        if done:
            break
    else:
        raise ENC.EncodeError("LAYOUT_DIVERGED",
                              "label layout fixed point did not converge "
                              "in %d iterations" % max_iters)

    bundle_offsets = []
    off = 0
    for blob in last_blobs:
        bundle_offsets.append(off)
        off += len(blob)
    stream = b"".join(last_blobs)
    return {
        "stream": stream,
        "bundles": last_blobs,
        "formats": last_formats,
        "bundle_offsets": bundle_offsets,
        "label_addresses": dict(abs_labels),
        "data_label_values": dict(data_label_values),
        "plans": plans,
        "iterations": it + 1,
    }


def canonical_lower_program(program):
    """Lower li pseudo-ops (R-12) exactly like the encoder."""
    validated = False
    for bundle in program.get("bundles", []):
        for group in bundle.get("groups", []):
            group["ops"] = [ENC.lower_op(op) for op in group.get("ops", [])]
        validated = True
    return validated


def _resolve_labels_in_program(program, layout):
    """Replace LABEL operands with the encoder's resolved values."""
    label_addresses = layout["label_addresses"]
    data_values = layout.get("data_label_values", {})
    offsets = layout["bundle_offsets"]
    cf_names = set(SPEC.CONTROL_FLOW_MNEMONICS)
    for b_index, bundle in enumerate(program.get("bundles", [])):
        base = offsets[b_index]
        for op in _iter_ops(bundle):
            is_branch = op.get("mnemonic") in cf_names
            for opnd in op.get("operands", []):
                if isinstance(opnd, dict) and opnd.get("kind") == SPEC.KIND_LABEL:
                    name = opnd.get("value")
                    if is_branch:
                        target = label_addresses.get(name)
                        if target is None:
                            continue
                        val = target - base
                        width = 32
                    else:
                        val = data_values.get(name)
                        if val is None:
                            continue
                        val = int(val)
                        width = (32 if -(1 << 31) <= val <= (1 << 31) - 1
                                 else 64)
                    opnd["kind"] = SPEC.KIND_IMM
                    opnd["value"] = val
                    opnd["width"] = width


def _is_shift_amount(mnemonic, op_index):
    parts = mnemonic.split(".")
    base = parts[0]
    if base not in ("sll", "srl", "sra"):
        return False
    try:
        spec_entry, _cond, _size = SPEC.resolve_mnemonic(mnemonic)
    except SPEC.SpecError:
        return False
    operands = spec_entry["operands"]
    if op_index >= len(operands):
        return False
    return operands[op_index]["name"] == "rb"


def _cmp_int_values(v1, v2, width, shift_amt):
    if shift_amt:
        return (int(v1) & 0x3F) == (int(v2) & 0x3F)
    if width == 64:
        return (int(v1) & MASK64) == (int(v2) & MASK64)
    if width == 32:
        return (int(v1) & MASK32) == (int(v2) & MASK32)
    return v1 == v2


def _cmp_operand(mnemonic, op_index, a, b):
    ka, kb = a.get("kind"), b.get("kind")
    if ka != kb:
        return "kind %r != %r" % (ka, kb)
    if ka == SPEC.KIND_MEM:
        va, vb = a.get("value"), b.get("value")
        if not isinstance(va, dict) or not isinstance(vb, dict):
            return "malformed MEM operand"
        if va != vb:
            return "MEM %r != %r" % (va, vb)
        if a.get("width") != b.get("width"):
            return "MEM width %r != %r" % (a.get("width"), b.get("width"))
        return None
    if ka == SPEC.KIND_IMM:
        shift_amt = _is_shift_amount(mnemonic, op_index)
        # Decoder canonical width may differ ONLY in shift-amount raw encoding;
        # for generic immediates require width match (canonical encoder).
        if not shift_amt and a.get("width") != b.get("width"):
            return "IMM width %r != %r" % (a.get("width"), b.get("width"))
        width = a.get("width") if a.get("width") is not None else b.get("width")
        if not _cmp_int_values(a.get("value"), b.get("value"), width,
                               shift_amt):
            return "IMM value %r != %r" % (a.get("value"), b.get("value"))
        return None
    if a.get("value") != b.get("value"):
        return "%s value %r != %r" % (ka, a.get("value"), b.get("value"))
    if a.get("width") != b.get("width"):
        return "%s width %r != %r" % (ka, a.get("width"), b.get("width"))
    return None


def compare_ir_programs(orig_program, decoded_program, layout=None):
    """Return list of semantic mismatch strings (empty == exact match)."""
    orig = copy.deepcopy(orig_program)
    canonical_lower_program(orig)
    if layout is not None:
        _resolve_labels_in_program(orig, layout)
    mismatches = []
    obundles = orig.get("bundles", [])
    dbundles = decoded_program.get("bundles", [])
    if len(obundles) != len(dbundles):
        return ["bundle count %d != %d" % (len(obundles), len(dbundles))]
    for bi, (ob, db) in enumerate(zip(obundles, dbundles)):
        ogroups = ob.get("groups", [])
        dgroups = db.get("groups", [])
        if len(ogroups) != len(dgroups):
            mismatches.append("bundle %d group count %d != %d"
                              % (bi, len(ogroups), len(dgroups)))
            continue
        for gi, (og, dg) in enumerate(zip(ogroups, dgroups)):
            oops = og.get("ops", [])
            dops = dg.get("ops", [])
            if len(oops) != len(dops):
                mismatches.append("bundle %d group %d op count %d != %d"
                                  % (bi, gi, len(oops), len(dops)))
                continue
            for oi, (oo, do) in enumerate(zip(oops, dops)):
                loc = "bundle %d group %d op %d" % (bi, gi, oi)
                if oo.get("mnemonic") != do.get("mnemonic"):
                    mismatches.append("%s mnemonic %r != %r"
                                      % (loc, oo.get("mnemonic"),
                                         do.get("mnemonic")))
                    continue
                if oo.get("ext") != do.get("ext"):
                    mismatches.append("%s ext %r != %r"
                                      % (loc, oo.get("ext"), do.get("ext")))
                if (oo.get("guard") or None) != (do.get("guard") or None):
                    mismatches.append("%s guard %r != %r"
                                      % (loc, oo.get("guard"),
                                         do.get("guard")))
                osuf = {k: True for k, v in (oo.get("suffixes") or {}).items()
                        if v}
                dsuf = {k: True for k, v in (do.get("suffixes") or {}).items()
                        if v}
                if osuf != dsuf:
                    mismatches.append("%s suffixes %r != %r"
                                      % (loc, osuf, dsuf))
                oops_nd = oo.get("operands", [])
                dops_nd = do.get("operands", [])
                if len(oops_nd) != len(dops_nd):
                    mismatches.append("%s operand count %d != %d"
                                      % (loc, len(oops_nd), len(dops_nd)))
                    continue
                for opi, (a, b) in enumerate(zip(oops_nd, dops_nd)):
                    err = _cmp_operand(oo.get("mnemonic"), opi, a, b)
                    if err:
                        mismatches.append("%s operand %d: %s"
                                          % (loc, opi, err))
    return mismatches
