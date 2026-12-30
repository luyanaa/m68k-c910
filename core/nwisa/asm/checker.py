"""NWISA constraint checker (T2, toolchain-design §1.3.2).

Rule-table-driven over the Bundle IR emitted by the parser.  Emits stable error
codes from nwisa_spec.CHECK_RULES.  Also reused by the simulator's runtime
legality check.
"""

from __future__ import annotations

import re

from ..spec import nwisa_spec as SPEC
from ..spec.formats.logical import LogicalProvider
from ..spec.formats.catalog import NO_FIT
from .errors import AsmError

_PRED_RE = re.compile(r"^p(\d+)$")
_GPR_RE = re.compile(r"^r(\d+)$")
_TEMP_RE = re.compile(r"^@(\d+)$")
_LABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _op_key(kind, idx):
    return (kind, idx)


class Checker(object):
    def __init__(self, catalog=None):
        self.catalog = catalog if catalog is not None else LogicalProvider()

    # -- public API --------------------------------------------------------
    def check_program(self, program):
        errs = []
        prev_temps = set()
        for bundle in program.get("bundles", []):
            errs.extend(self._check_bundle_impl(bundle, prev_temps))
            for _gi, _oi, _slot, op in _iter_ops(bundle):
                for operand in op.get("operands", []):
                    if operand.get("kind") == SPEC.KIND_LOCAL_TEMP:
                        # only writes count as definitions for scope history
                        if _is_write_operand(op, operand):
                            n = _temp_index(operand.get("value"))
                            if n is not None:
                                prev_temps.add(n)
        return errs

    def check_bundle(self, bundle, prev_temps=None):
        return self._check_bundle_impl(bundle,
                                       set(prev_temps) if prev_temps else set())

    # -- implementation ----------------------------------------------------
    def _check_bundle_impl(self, bundle, prev_temps):
        errs = []
        bid = bundle.get("bundle_id", 0)

        def err(code, msg, slot=None):
            errs.append(AsmError(code, msg, bundle_id=bid, slot=slot,
                                 stage="checker"))

        groups = bundle.get("groups", [])
        if not isinstance(groups, list) or not groups:
            err("E_STRUCTURE", "bundle has no groups")
            groups = []
        for gi, group in enumerate(groups):
            if not isinstance(group, dict) or not group.get("ops"):
                err("E_STRUCTURE", "empty group at index %d" % gi)

        isa_set = set(bundle.get("isa_set", []))
        for e in sorted(isa_set):
            if e not in SPEC.ALL_KNOWN_EXTENSIONS:
                err("E_ISA_INVALID", "unknown extension %r in isa_set" % e)
            elif e not in SPEC.SUPPORTED_EXTENSIONS:
                err("E_EXT_NOT_ENABLED",
                    "extension %r is outside v1 toolchain scope" % e)

        cap = self.catalog.capability()
        imm_ranges = cap.get("imm_ranges", {})
        mem_lo, mem_hi = imm_ranges.get(
            "mem_offset",
            [SPEC.LEGALITY["imm12_min"], SPEC.LEGALITY["imm12_max"]])
        imm_lo, imm_hi = imm_ranges.get(
            "imm64", [SPEC.LEGALITY["imm64_min"], SPEC.LEGALITY["imm64_max"]])

        infos = []
        flat = list(_iter_ops(bundle))
        for gi, oi, slot, op in flat:
            info = {
                "gi": gi, "oi": oi, "slot": slot, "op": op,
                "entry": None, "cond": None, "size": None,
                "valid": True, "reads": [], "writes": [],
                "temp_reads": [], "temp_writes": [],
                "guard_pred": None,
            }
            infos.append(info)
            local_errs = self._validate_op(
                info, op, isa_set, mem_lo, mem_hi, imm_lo, imm_hi)
            if local_errs:
                for code, msg in local_errs:
                    err(code, msg, slot=slot)
                info["valid"] = False
                continue
            self._collect_accesses(info, op)

        self._check_temp_rules(infos, prev_temps, err)
        self._check_control_flow(infos, groups, err)
        self._check_group_dependencies(infos, groups, err)

        try:
            fit = self.catalog.select_format(bundle)
        except NotImplementedError:
            fit = NO_FIT
        if fit == NO_FIT:
            err("E_FORMAT_NO_FIT",
                "FormatCatalog cannot contain this bundle (catalog=%s)"
                % cap.get("catalog_id", "?"))
        return errs

    def _validate_op(self, info, op, isa_set, mem_lo, mem_hi, imm_lo, imm_hi):
        errors = []
        mnemonic = op.get("mnemonic", "")
        try:
            entry, cond, size = SPEC.resolve_mnemonic(mnemonic)
        except SPEC.SpecError as e:
            return [(e.code, e.message)]
        info["entry"] = entry
        info["cond"] = cond
        info["size"] = size

        # suffixes
        suffixes = op.get("suffixes", {})
        if not isinstance(suffixes, dict):
            errors.append(("E_SUFFIX_INVALID", "suffixes must be an object"))
            suffixes = {}
        for k, v in suffixes.items():
            if k not in entry["modifiers"]:
                errors.append(("E_SUFFIX_INVALID",
                               "modifier .%s not allowed on %s"
                               % (k, entry["mnemonic"])))
            elif v is not True:
                errors.append(("E_SUFFIX_INVALID",
                               "modifier .%s must be boolean true" % k))

        # extension gating (operation + operand classes)
        operands = op.get("operands", [])
        if not isinstance(operands, list):
            errors.append(("E_OPERAND_SIGNATURE", "operands must be a list"))
            operands = []
        ext_reasons = []
        if entry["ext"] not in isa_set:
            ext_reasons.append("operation ext %r" % entry["ext"])
        guard = op.get("guard")
        has_pred_operand = any(
            isinstance(o, dict) and o.get("kind") in
            (SPEC.KIND_PRED_REG, SPEC.KIND_PRED_DST) for o in operands)
        has_temp_operand = any(
            isinstance(o, dict) and o.get("kind") == SPEC.KIND_LOCAL_TEMP
            for o in operands)
        if (guard is not None or has_pred_operand) and "p" not in isa_set:
            ext_reasons.append("predicate operand/guard (P)")
        if has_temp_operand and "d" not in isa_set:
            ext_reasons.append("local temp @n (D)")
        if ext_reasons:
            return [("E_EXT_NOT_ENABLED",
                     "%s requires extension not in .isa set: %s"
                     % (entry["mnemonic"], ", ".join(ext_reasons)))]

        # guard syntax + whitelist
        guard_pred = None
        if guard is not None:
            if not isinstance(guard, str):
                errors.append(("E_OPERAND_SIGNATURE",
                               "guard must be a predicate reference"))
            else:
                gm = _PRED_RE.match(guard)
                if not gm:
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "malformed guard predicate %r" % guard))
                else:
                    gidx = int(gm.group(1), 10)
                    if gidx < 0 or gidx >= SPEC.PRED_COUNT:
                        errors.append(("E_OPERAND_RANGE",
                                       "guard predicate %s out of range"
                                       % guard))
                    else:
                        guard_pred = gidx
                        if not entry["guard_allowed"]:
                            errors.append(("E_GUARD_NOT_ALLOWED",
                                           "guard prefix not allowed on %s"
                                           % entry["mnemonic"]))
        info["guard_pred"] = guard_pred

        # hints
        hints = op.get("hints", {})
        if not isinstance(hints, dict):
            errors.append(("E_HINT_INVALID", "hints must be an object"))
            hints = {}
        if "rc" in hints:
            rc = hints["rc"]
            if isinstance(rc, bool) or not isinstance(rc, int) or rc < 0:
                errors.append(("E_HINT_INVALID",
                               "resource class hint rc must be a nonnegative int"))

        # operand count / signature / range
        specs = entry["operands"]
        if len(operands) != len(specs):
            errors.append(("E_OPERAND_SIGNATURE",
                           "%s expects %d operand(s), got %d"
                           % (entry["mnemonic"], len(specs), len(operands))))
            return errors

        for operand, spec in zip(operands, specs):
            if not isinstance(operand, dict):
                errors.append(("E_OPERAND_SIGNATURE", "operand is not an object"))
                continue
            kind = operand.get("kind")
            value = operand.get("value")
            if kind not in spec["kinds"]:
                if kind == SPEC.KIND_LOCAL_TEMP and (
                        SPEC.KIND_PRED_REG in spec["kinds"] or
                        SPEC.KIND_PRED_DST in spec["kinds"]):
                    errors.append(("E_TEMP_IN_PRED",
                                   "temp @n cannot occupy a predicate operand"))
                else:
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "operand kind %r not allowed for %s.%s"
                                   % (kind, entry["mnemonic"], spec["name"])))
                continue
            if kind == SPEC.KIND_ARCH_REG:
                gm = _GPR_RE.match(value) if isinstance(value, str) else None
                if not gm:
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "malformed GPR operand %r" % (value,)))
                else:
                    idx = int(gm.group(1), 10)
                    if idx < 0 or idx >= SPEC.GPR_COUNT:
                        errors.append(("E_OPERAND_RANGE",
                                       "GPR r%d out of range" % idx))
            elif kind == SPEC.KIND_LOCAL_TEMP:
                tm = _TEMP_RE.match(value) if isinstance(value, str) else None
                if not tm:
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "malformed temp operand %r" % (value,)))
                else:
                    idx = int(tm.group(1), 10)
                    if idx < 0 or idx >= SPEC.TEMP_WINDOW:
                        errors.append(("E_TEMP_INDEX",
                                       "temp @%d outside window 0..%d"
                                       % (idx, SPEC.TEMP_WINDOW - 1)))
            elif kind == SPEC.KIND_PRED_REG:
                pm = _PRED_RE.match(value) if isinstance(value, str) else None
                if not pm:
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "malformed predicate operand %r" % (value,)))
                else:
                    idx = int(pm.group(1), 10)
                    if idx < 0 or idx >= SPEC.PRED_COUNT:
                        errors.append(("E_OPERAND_RANGE",
                                       "predicate p%d out of range" % idx))
            elif kind == SPEC.KIND_PRED_DST:
                pm = _PRED_RE.match(value) if isinstance(value, str) else None
                if not pm:
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "malformed predicate destination %r"
                                   % (value,)))
                else:
                    idx = int(pm.group(1), 10)
                    if idx < 0 or idx >= SPEC.PRED_COUNT:
                        errors.append(("E_OPERAND_RANGE",
                                       "predicate p%d out of range" % idx))
                    else:
                        if spec["pair"]:
                            if (idx % 2 != 0 or
                                    idx < SPEC.CMP_PAIR_DST_EVEN_MIN or
                                    idx > SPEC.CMP_PAIR_DST_EVEN_MAX):
                                errors.append(("E_PRED_ILLEGAL_DEST",
                                               "cmp destination %s is not an "
                                               "even pair base p2..p30" % value))
                        else:
                            if not (1 <= idx <= SPEC.PRED_COUNT - 1):
                                errors.append(("E_PRED_ILLEGAL_DEST",
                                               "predicate destination %s illegal "
                                               "(p1..p31 only)" % value))
            elif kind == SPEC.KIND_IMM:
                if isinstance(value, bool) or not isinstance(value, int):
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "IMM operand value must be an integer"))
                elif value < imm_lo or value > imm_hi:
                    errors.append(("E_IMM_RANGE",
                                   "immediate %d outside architectural range"
                                   % value))
            elif kind == SPEC.KIND_LABEL:
                if not isinstance(value, str) or not _LABEL_RE.match(value):
                    errors.append(("E_OPERAND_SIGNATURE",
                                   "malformed label operand %r" % (value,)))
            elif kind == SPEC.KIND_MEM:
                self._validate_mem(value, spec, mem_lo, mem_hi, errors)
        return errors

    def _validate_mem(self, value, spec, mem_lo, mem_hi, errors):
        if not isinstance(value, dict):
            errors.append(("E_OPERAND_SIGNATURE",
                           "MEM operand value must be an object"))
            return
        mode = value.get("mode")
        if mode not in spec["addr_modes"]:
            errors.append(("E_OPERAND_SIGNATURE",
                           "address mode %r not allowed (allowed: %s)"
                           % (mode, ",".join(spec["addr_modes"]))))
            return
        base = value.get("base")
        bm = _GPR_RE.match(base) if isinstance(base, str) else None
        if not bm:
            errors.append(("E_OPERAND_SIGNATURE",
                           "memory base must be an architectural GPR"))
        else:
            idx = int(bm.group(1), 10)
            if idx < 0 or idx >= SPEC.GPR_COUNT:
                errors.append(("E_OPERAND_RANGE",
                               "memory base GPR r%d out of range" % idx))
        index = value.get("index")
        if mode == "base_idx":
            im = _GPR_RE.match(index) if isinstance(index, str) else None
            if not im:
                errors.append(("E_OPERAND_SIGNATURE",
                               "indexed form requires an architectural GPR index"))
            else:
                idx = int(im.group(1), 10)
                if idx < 0 or idx >= SPEC.GPR_COUNT:
                    errors.append(("E_OPERAND_RANGE",
                                   "memory index GPR r%d out of range" % idx))
            disp = value.get("disp", 0)
            if disp != 0:
                errors.append(("E_OPERAND_SIGNATURE",
                               "indexed form takes no displacement"))
        else:
            if index is not None:
                errors.append(("E_OPERAND_SIGNATURE",
                               "%s address mode takes no index register" % mode))
            disp = value.get("disp", 0)
            if isinstance(disp, bool) or not isinstance(disp, int):
                errors.append(("E_OPERAND_SIGNATURE",
                               "displacement must be an integer"))
            elif mode == "base_imm" and (disp < mem_lo or disp > mem_hi):
                errors.append(("E_IMM_RANGE",
                               "memory offset %d outside imm12 range"
                               % disp))
            elif mode == "base_only" and disp != 0:
                errors.append(("E_OPERAND_SIGNATURE",
                               "address mode takes no displacement"))

    def _collect_accesses(self, info, op):
        entry = info["entry"]
        for operand, spec in zip(op.get("operands", []), entry["operands"]):
            kind = operand.get("kind")
            value = operand.get("value")
            access = spec["access"]
            if kind == SPEC.KIND_ARCH_REG:
                n = _gpr_index(value)
                if n == SPEC.ZERO_REG:
                    continue  # r0 reads/writes are not dependencies (§3.2 c1)
                if access in ("r", "rw"):
                    info["reads"].append(_op_key("gpr", n))
                if access in ("w", "rw"):
                    info["writes"].append(_op_key("gpr", n))
            elif kind == SPEC.KIND_LOCAL_TEMP:
                n = _temp_index(value)
                if access in ("r", "rw"):
                    info["temp_reads"].append(n)
                if access in ("w", "rw"):
                    info["temp_writes"].append(n)
            elif kind == SPEC.KIND_PRED_REG:
                n = _pred_index(value)
                if access in ("r", "rw"):
                    info["reads"].append(_op_key("pred", n))
            elif kind == SPEC.KIND_PRED_DST:
                n = _pred_index(value)
                if access in ("w", "rw"):
                    info["writes"].append(_op_key("pred", n))
                    if spec["pair"]:
                        info["writes"].append(_op_key("pred", n + 1))
            elif kind == SPEC.KIND_MEM:
                base = _gpr_index(value.get("base"))
                if base != SPEC.ZERO_REG:
                    info["reads"].append(_op_key("gpr", base))
                index = value.get("index")
                if index is not None:
                    n = _gpr_index(index)
                    if n != SPEC.ZERO_REG:
                        info["reads"].append(_op_key("gpr", n))
        for kind, value in entry["implicit_reads"]:
            if kind == SPEC.KIND_ARCH_REG:
                n = _gpr_index(value)
                if n != SPEC.ZERO_REG:
                    info["reads"].append(_op_key("gpr", n))
        for kind, value in entry["implicit_writes"]:
            if kind == SPEC.KIND_ARCH_REG:
                n = _gpr_index(value)
                if n != SPEC.ZERO_REG:
                    info["writes"].append(_op_key("gpr", n))
        if info["guard_pred"] is not None:
            info["reads"].append(_op_key("pred", info["guard_pred"]))

    def _check_temp_rules(self, infos, prev_temps, err):
        temp_writes_any = set()
        for info in infos:
            if not info["valid"]:
                continue
            temp_writes_any.update(info["temp_writes"])
        defined = set()
        for info in infos:
            if not info["valid"]:
                continue
            seen_r = set()
            for n in info["temp_reads"]:
                if n in seen_r:
                    continue
                seen_r.add(n)
                if n not in defined:
                    if n in temp_writes_any:
                        err("E_TEMP_UNDEFINED",
                            "temp @%d read before its definition" % n,
                            slot=info["slot"])
                    elif n in prev_temps:
                        err("E_TEMP_OUT_OF_SCOPE",
                            "temp @%d refers to a prior bundle (crosses .end)"
                            % n, slot=info["slot"])
                    else:
                        err("E_TEMP_UNDEFINED",
                            "temp @%d used without definition" % n,
                            slot=info["slot"])
            seen_w = set()
            for n in info["temp_writes"]:
                if n in seen_w:
                    continue
                seen_w.add(n)
                if n in defined:
                    err("E_TEMP_REWRITE",
                        "temp @%d defined more than once in bundle" % n,
                        slot=info["slot"])
                else:
                    defined.add(n)

    def _check_control_flow(self, infos, groups, err):
        valid = [i for i in infos if i["valid"]]
        cf = [i for i in valid if i["entry"]["is_cf"]]
        traps = [i for i in valid if i["entry"]["is_trap"]]
        last_gi = len(groups) - 1
        if len(cf) > 1:
            err("E_CF_PLACEMENT",
                "bundle contains %d control-flow operations (max 1)" % len(cf),
                slot=cf[1]["slot"])
        for info in cf:
            if info["gi"] != last_gi:
                err("E_CF_PLACEMENT",
                    "control-flow operation not in last group (group %d of %d)"
                    % (info["gi"], last_gi + 1), slot=info["slot"])
        if len(traps) > 1:
            err("E_CF_PLACEMENT",
                "bundle contains %d trap-class operations (max 1)" % len(traps),
                slot=traps[1]["slot"])

    def _check_group_dependencies(self, infos, groups, err):
        by_group = {}
        for info in infos:
            by_group.setdefault(info["gi"], []).append(info)
        for gi in sorted(by_group.keys()):
            prior_writes = set()
            for info in by_group[gi]:
                if not info["valid"]:
                    continue
                seen_r = set()
                raw_emitted = False
                for key in info["reads"]:
                    if key in seen_r:
                        continue
                    seen_r.add(key)
                    if key in prior_writes and not raw_emitted:
                        raw_emitted = True
                        err("E_DEP_RAW_SAME_GROUP",
                            "program-order RAW on %s%d within same group"
                            % (key[0], key[1]), slot=info["slot"])
                seen_w = set()
                waw_emitted = False
                for key in info["writes"]:
                    if key in seen_w:
                        continue
                    seen_w.add(key)
                    if key in prior_writes and not waw_emitted:
                        waw_emitted = True
                        err("E_DEP_WAW_SAME_GROUP",
                            "program-order WAW on %s%d within same group"
                            % (key[0], key[1]), slot=info["slot"])
                prior_writes.update(info["writes"])


# -- small helpers --------------------------------------------------------
def _iter_ops(bundle):
    slot = 0
    for gi, group in enumerate(bundle.get("groups", [])):
        if not isinstance(group, dict):
            continue
        for oi, op in enumerate(group.get("ops", [])):
            yield gi, oi, slot, op
            slot += 1


def _gpr_index(value):
    m = _GPR_RE.match(value) if isinstance(value, str) else None
    return int(m.group(1), 10) if m else None


def _pred_index(value):
    m = _PRED_RE.match(value) if isinstance(value, str) else None
    return int(m.group(1), 10) if m else None


def _temp_index(value):
    m = _TEMP_RE.match(value) if isinstance(value, str) else None
    return int(m.group(1), 10) if m else None


def _is_write_operand(op, operand):
    try:
        entry, _cond, _size = SPEC.resolve_mnemonic(op.get("mnemonic", ""))
    except SPEC.SpecError:
        return False
    for o, spec in zip(op.get("operands", []), entry["operands"]):
        if o is operand and spec["access"] in ("w", "rw"):
            return True
    return False
