"""NWISA sequential reference model (SRM, T3; toolchain-design §2).

Consumes Bundle IR JSON directly (no encoding).  Bundle-atomic execution with
group visibility points, fault collection + rollback, trap-after-commit, and
the frozen §16.4 operation semantics from execute.py.
"""

from __future__ import annotations

import re

from ..spec import nwisa_spec as SPEC
from ..asm.checker import Checker
from . import execute as EX
from .state import ArchState, apply_init, DEFAULT_BUNDLE_STRIDE, MASK64
from .memory import SparseMem

_GPR_RE = re.compile(r"^r(\d+)$")
_PRED_RE = re.compile(r"^p(\d+)$")
_TEMP_RE = re.compile(r"^@(\d+)$")


def hexval(v):
    return "0x%x" % (int(v) & MASK64)


def _hex_bytes(data):
    return "0x" + "".join("%02x" % (b & 0xFF) for b in data)


class Simulator(object):
    def __init__(self, program, init=None, tag="", emit_detail=False,
                 catalog=None):
        if isinstance(program, dict):
            bundles = program.get("bundles", [])
        else:
            bundles = program
        self.bundles = list(bundles or [])
        self.init = init or {}
        self.tag = tag or ""
        self.emit_detail = bool(emit_detail)
        self.checker = Checker(catalog)

        self.state = ArchState()
        apply_init(self.state, self.init)
        self.base_pc = self.state.pc
        self.bundle_stride = int(
            self.init.get("bundle_stride", DEFAULT_BUNDLE_STRIDE))
        self.sc_force_fail = bool(self.init.get("sc_force_fail", False))

        self.symbols = {}
        self.pc_to_bundle = {}
        for b in self.bundles:
            bid = int(b.get("bundle_id", 0))
            pc = (self.base_pc + bid * self.bundle_stride) & MASK64
            self.pc_to_bundle[pc] = b
            label = b.get("label")
            if label:
                self.symbols[label] = pc
        self._records = []

    # -- trace helpers -----------------------------------------------------
    def _arch_writes(self, written_gpr, written_pr):
        return {
            "gpr": {str(i): hexval(self.state.gpr[i])
                    for i in sorted(written_gpr)},
            "pr": {str(i): int(self.state.pr[i])
                   for i in sorted(written_pr)},
        }

    def _mem_writes(self, mem_events):
        return [{
            "addr": hexval(ev["addr"]),
            "len": len(ev["bytes"]),
            "data": _hex_bytes(ev["bytes"]),
        } for ev in mem_events]

    def _emit_detail(self, bundle_id, slot, dest, value, entry, size):
        if not self.emit_detail or dest is None:
            return
        width = SPEC.SIZE_BITS.get(size, 64)
        self._records.append({
            "idx": len(self._records),
            "kind": "detail",
            "bundle": bundle_id,
            "op": slot,
            "dest": dest,
            "value": hexval(value),
            "uop_hint": {
                "op_class": entry["op_class"],
                "function_id": entry["function_hint"],
                "size": "B%d" % width,
            },
        })

    def _final_record(self):
        return {
            "idx": len(self._records),
            "kind": "final",
            "pc": hexval(self.state.pc),
            "gpr": {str(i): hexval(self.state.gpr[i])
                    for i in range(SPEC.GPR_COUNT)},
            "pr": {str(i): int(self.state.pr[i])
                   for i in range(SPEC.PRED_COUNT)},
            "mem_hash": self.state.mem.mem_hash(),
        }

    # -- operand / state helpers ------------------------------------------
    def _read_gpr_str(self, s):
        idx = _reg_idx(s, "r")
        return 0 if idx == SPEC.ZERO_REG else (self.state.gpr[idx] & MASK64)

    def _read_pred_str(self, s):
        idx = _pred_idx(s)
        if idx == SPEC.TRUE_PRED:
            return 1
        return 1 if self.state.pr[idx] else 0

    def _read_operand(self, operand, temps):
        kind = operand["kind"]
        value = operand["value"]
        if kind == SPEC.KIND_ARCH_REG:
            return self._read_gpr_str(value)
        if kind == SPEC.KIND_LOCAL_TEMP:
            return temps.get(_temp_idx(value), 0) & MASK64
        if kind == SPEC.KIND_IMM:
            return int(value) & MASK64
        if kind == SPEC.KIND_LABEL:
            if value not in self.symbols:
                raise RuntimeError("unresolved label %r" % value)
            return self.symbols[value] & MASK64
        if kind == SPEC.KIND_PRED_REG:
            return self._read_pred_str(value)
        raise RuntimeError("cannot read operand kind %r" % kind)

    def _write_gpr_operand(self, operand, value, temps, written_gpr):
        kind = operand["kind"]
        value = int(value) & MASK64
        if kind == SPEC.KIND_ARCH_REG:
            idx = _reg_idx(operand["value"], "r")
            if idx != SPEC.ZERO_REG:
                self.state.gpr[idx] = value
                written_gpr.add(idx)
        elif kind == SPEC.KIND_LOCAL_TEMP:
            temps[_temp_idx(operand["value"])] = value
        else:
            raise RuntimeError("cannot write GPR destination kind %r" % kind)

    def _write_pred_single(self, operand, bit, written_pr):
        idx = _pred_idx(operand["value"])
        self.state.pr[idx] = 1 if bit else 0
        written_pr.add(idx)

    def _write_pred_pair(self, operand, bit, written_pr):
        idx = _pred_idx(operand["value"])
        self.state.pr[idx] = 1 if bit else 0
        self.state.pr[idx + 1] = 0 if bit else 1
        written_pr.add(idx)
        written_pr.add(idx + 1)

    def _calc_addr(self, mem_value):
        base = self._read_gpr_str(mem_value["base"])
        mode = mem_value["mode"]
        if mode == "base_idx":
            idx = self._read_gpr_str(mem_value["index"])
            return (base + idx) & MASK64
        disp = int(mem_value.get("disp", 0))
        return (base + disp) & MASK64

    def _mem_read(self, addr, nbytes, staged):
        out = []
        for i in range(nbytes):
            a = (addr + i) & MASK64
            if a in staged:
                out.append(staged[a])
            else:
                out.append(self.state.mem.read_byte(a))
        return out

    def _stage_write(self, addr, data, staged, mem_events):
        for i, b in enumerate(data):
            staged[(addr + i) & MASK64] = b & 0xFF
        mem_events.append({"addr": addr & MASK64, "bytes": list(data)})

    # -- bundle execution --------------------------------------------------
    def _execute_bundle(self, bundle, pc):
        bundle_id = int(bundle.get("bundle_id", 0))
        pc = pc & MASK64

        # Runtime legality check shares the assembler checker rule table.
        runtime_errs = self.checker.check_bundle(bundle, prev_temps=set())
        if runtime_errs:
            chosen = runtime_errs[0]
            for e in runtime_errs:
                if e.slot is not None:
                    chosen = e
                    break
            slot = chosen.slot if chosen.slot is not None else 0
            rec = {
                "idx": len(self._records),
                "kind": "exception",
                "pc": hexval(pc),
                "bundle": bundle_id,
                "tag": self.tag,
                "bundle_pc": hexval(pc),
                "slot": slot,
                "exc_class": "ILLEGAL",
                "arch_writes": {"gpr": {}, "pr": {}},
                "mem_writes": [],
                "exception": {"bundle_pc": hexval(pc), "slot": slot},
            }
            self._records.append(rec)
            return rec

        snap = self.state.clone()
        temps = {}
        staged = {}
        mem_events = []
        faults = []
        traps = []
        written_gpr = set()
        written_pr = set()
        cf_target = None
        slot = 0

        def fault(cls):
            faults.append({"slot": slot, "exc_class": cls})

        for group in bundle.get("groups", []):
            for op in group.get("ops", []):
                entry, cond, size = SPEC.resolve_mnemonic(op["mnemonic"])
                ops = op.get("operands", [])

                guard = op.get("guard")
                if guard is not None:
                    if not self._read_pred_str(guard):
                        slot += 1
                        continue

                sem = entry["semantics"]
                suffixes = op.get("suffixes", {})

                if sem == "li":
                    val = self._read_operand(ops[1], temps)
                    self._write_gpr_operand(ops[0], val, temps, written_gpr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), val, entry, size)

                elif sem in ("add", "sub", "and", "or", "xor", "not",
                             "sll", "srl", "sra"):
                    a = self._read_operand(ops[1], temps)
                    b = self._read_operand(ops[2], temps) if len(ops) > 2 else 0
                    res = EX.eval_alu(sem, size, a, b)
                    self._write_gpr_operand(ops[0], res, temps, written_gpr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), res, entry, size)

                elif sem in ("mul", "mulh", "mulhu", "mulhsu"):
                    a = self._read_operand(ops[1], temps)
                    b = self._read_operand(ops[2], temps)
                    res = EX.eval_mul(sem, size, a, b)
                    self._write_gpr_operand(ops[0], res, temps, written_gpr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), res, entry, size)

                elif sem in ("div", "divu", "rem", "remu"):
                    a = self._read_operand(ops[1], temps)
                    b = self._read_operand(ops[2], temps)
                    res = EX.eval_divrem(sem, size, a, b)
                    self._write_gpr_operand(ops[0], res, temps, written_gpr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), res, entry, size)

                elif sem in ("add_c", "adc", "sub_c", "sbc"):
                    a = self._read_operand(ops[2], temps)
                    b = self._read_operand(ops[3], temps)
                    cin = self._read_operand(ops[4], temps) if len(ops) > 4 \
                        else 0
                    rd, cout = EX.eval_carry(sem, a, b, cin)
                    self._write_gpr_operand(ops[0], rd, temps, written_gpr)
                    self._write_pred_single(ops[1], cout, written_pr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), rd, entry, size)
                    self._emit_detail(bundle_id, slot,
                                      ops[1].get("value"), cout, entry, size)

                elif sem == "cmp":
                    a = self._read_operand(ops[1], temps)
                    b = self._read_operand(ops[2], temps)
                    bit = EX.eval_cmp(cond, size, a, b)
                    self._write_pred_pair(ops[0], bit, written_pr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), bit, entry, size)

                elif sem in ("pand", "por", "pxor", "pnot", "pmov"):
                    pa = self._read_operand(ops[1], temps)
                    if sem == "pnot":
                        bit = 1 - pa
                    elif sem == "pmov":
                        bit = pa
                    else:
                        pb = self._read_operand(ops[2], temps)
                        if sem == "pand":
                            bit = pa & pb
                        elif sem == "por":
                            bit = pa | pb
                        else:
                            bit = pa ^ pb
                    self._write_pred_single(ops[0], bit, written_pr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), bit, entry, size)

                elif sem == "sel":
                    pq = self._read_operand(ops[1], temps)
                    a = self._read_operand(ops[2], temps)
                    b = self._read_operand(ops[3], temps)
                    res = a if pq else b
                    self._write_gpr_operand(ops[0], res, temps, written_gpr)
                    self._emit_detail(bundle_id, slot,
                                      ops[0].get("value"), res, entry, size)

                elif sem in ("ld", "ldx"):
                    dst = ops[0]
                    addr = self._calc_addr(ops[1]["value"])
                    bits = SPEC.SIZE_BITS[size]
                    nbytes = bits // 8
                    be = bool(suffixes.get("be", False))
                    if self.state.mem.is_fault(addr, nbytes):
                        fault("LOAD_ACCESS")
                        self._write_gpr_operand(dst, 0, temps, written_gpr)
                    else:
                        raw_bytes = self._mem_read(addr, nbytes, staged)
                        raw = EX.bytes_to_value(raw_bytes, be)
                        val = EX.load_extend(size, raw)
                        self._write_gpr_operand(dst, val, temps, written_gpr)
                        self._emit_detail(bundle_id, slot,
                                          dst.get("value"), val, entry, size)

                elif sem in ("st", "stx"):
                    rt = ops[0]
                    addr = self._calc_addr(ops[1]["value"])
                    bits = SPEC.SIZE_BITS[size]
                    nbytes = bits // 8
                    be = bool(suffixes.get("be", False))
                    if self.state.mem.is_fault(addr, nbytes):
                        fault("STORE_ACCESS")
                    else:
                        data = EX.value_to_bytes(
                            self._read_operand(rt, temps), nbytes, be)
                        self._stage_write(addr, data, staged, mem_events)

                elif sem == "lr":
                    rd = ops[0]
                    addr = self._calc_addr(ops[1]["value"])
                    nbytes = SPEC.SIZE_BITS[size] // 8
                    if addr % nbytes != 0:
                        fault("LOAD_MISALIGN")
                        self._write_gpr_operand(rd, 0, temps, written_gpr)
                    elif self.state.mem.is_fault(addr, nbytes):
                        fault("LOAD_ACCESS")
                        self._write_gpr_operand(rd, 0, temps, written_gpr)
                    else:
                        raw_bytes = self._mem_read(addr, nbytes, staged)
                        raw = EX.bytes_to_value(raw_bytes, False)
                        val = EX.load_extend(size, raw)
                        self._write_gpr_operand(rd, val, temps, written_gpr)
                        self.state.reserv = {
                            "valid": True,
                            "block": addr & (~63 & MASK64),
                        }
                        self._emit_detail(bundle_id, slot,
                                          rd.get("value"), val, entry, size)

                elif sem == "sc":
                    rd, rt = ops[0], ops[1]
                    addr = self._calc_addr(ops[2]["value"])
                    nbytes = SPEC.SIZE_BITS[size] // 8
                    if addr % nbytes != 0:
                        fault("STORE_MISALIGN")
                        self._write_gpr_operand(rd, 0, temps, written_gpr)
                    else:
                        block = addr & (~63 & MASK64)
                        success = (self.state.reserv.get("valid") and
                                   self.state.reserv.get("block") == block and
                                   not self.sc_force_fail)
                        self.state.reserv["valid"] = False
                        if success:
                            if self.state.mem.is_fault(addr, nbytes):
                                fault("STORE_ACCESS")
                                self._write_gpr_operand(
                                    rd, 0, temps, written_gpr)
                            else:
                                data = EX.value_to_bytes(
                                    self._read_operand(rt, temps),
                                    nbytes, False)
                                self._stage_write(addr, data, staged,
                                                  mem_events)
                                self._write_gpr_operand(
                                    rd, 0, temps, written_gpr)
                        else:
                            self._write_gpr_operand(rd, 1, temps, written_gpr)
                        self._emit_detail(bundle_id, slot, rd.get("value"),
                                          0 if success else 1, entry, size)

                elif sem == "amo":
                    rd, rt = ops[0], ops[1]
                    addr = self._calc_addr(ops[2]["value"])
                    nbytes = SPEC.SIZE_BITS[size] // 8
                    if addr % nbytes != 0:
                        fault("STORE_MISALIGN")
                        self._write_gpr_operand(rd, 0, temps, written_gpr)
                    elif self.state.mem.is_fault(addr, nbytes):
                        fault("STORE_ACCESS")
                        self._write_gpr_operand(rd, 0, temps, written_gpr)
                    else:
                        raw_bytes = self._mem_read(addr, nbytes, staged)
                        old = EX.bytes_to_value(raw_bytes, False)
                        rhs = self._read_operand(rt, temps)
                        new = EX.eval_amo(entry["amo_op"], size, old, rhs)
                        data = EX.value_to_bytes(new, nbytes, False)
                        self._stage_write(addr, data, staged, mem_events)
                        rdval = (EX.load_extend("w", old) if size == "w"
                                 else old & MASK64)
                        self._write_gpr_operand(rd, rdval, temps, written_gpr)
                        self._emit_detail(bundle_id, slot,
                                          rd.get("value"), rdval, entry, size)

                elif sem == "jmp":
                    cf_target = self._direct_target(ops[0], pc, temps)

                elif sem == "call":
                    cf_target = self._direct_target(ops[0], pc, temps)
                    link = (pc + self.bundle_stride) & MASK64
                    self.state.gpr[SPEC.LINK_REG] = link
                    written_gpr.add(SPEC.LINK_REG)
                    self._emit_detail(
                        bundle_id, slot, "r%d" % SPEC.LINK_REG, link,
                        entry, size)

                elif sem == "ret":
                    cf_target = self.state.gpr[SPEC.LINK_REG] & MASK64

                elif sem in ("syscall", "ebreak"):
                    traps.append({"slot": slot, "kind": entry["trap_kind"]})

                elif sem in ("fence", "ifence", "nop"):
                    pass

                else:
                    raise RuntimeError("unimplemented semantics %r" % sem)

                slot += 1

        next_pc = (cf_target if cf_target is not None
                   else (pc + self.bundle_stride) & MASK64)

        if faults:
            earliest = faults[0]
            self.state.restore(snap)
            rec = {
                "idx": len(self._records),
                "kind": "exception",
                "pc": hexval(pc),
                "bundle": bundle_id,
                "tag": self.tag,
                "bundle_pc": hexval(pc),
                "slot": earliest["slot"],
                "exc_class": earliest["exc_class"],
                "arch_writes": {"gpr": {}, "pr": {}},
                "mem_writes": [],
                "exception": {"bundle_pc": hexval(pc),
                              "slot": earliest["slot"]},
            }
            self._records.append(rec)
            return rec

        if traps:
            trap = traps[0]
            for addr, b in staged.items():
                self.state.mem.write_byte(addr, b)
            self.state.pc = next_pc
            rec = {
                "idx": len(self._records),
                "kind": "trap",
                "pc": hexval(pc),
                "bundle": bundle_id,
                "tag": self.tag,
                "bundle_pc": hexval(pc),
                "slot": trap["slot"],
                "trap_kind": trap["kind"],
                "return_pc": hexval(next_pc),
                "arch_writes": self._arch_writes(written_gpr, written_pr),
                "mem_writes": self._mem_writes(mem_events),
                "exception": None,
            }
            self._records.append(rec)
            return rec

        for addr, b in staged.items():
            self.state.mem.write_byte(addr, b)
        self.state.pc = next_pc
        rec = {
            "idx": len(self._records),
            "kind": "commit",
            "pc": hexval(pc),
            "bundle": bundle_id,
            "tag": self.tag,
            "arch_writes": self._arch_writes(written_gpr, written_pr),
            "mem_writes": self._mem_writes(mem_events),
            "exception": None,
        }
        self._records.append(rec)
        return rec

    def _direct_target(self, target_op, pc, temps):
        kind = target_op["kind"]
        if kind == SPEC.KIND_LABEL:
            value = target_op["value"]
            if value not in self.symbols:
                raise RuntimeError("unresolved branch label %r" % value)
            return self.symbols[value] & MASK64
        if kind == SPEC.KIND_IMM:
            return (pc + int(target_op["value"])) & MASK64
        if kind in (SPEC.KIND_ARCH_REG, SPEC.KIND_LOCAL_TEMP):
            return self._read_operand(target_op, temps)
        raise RuntimeError("bad branch target kind %r" % kind)

    # -- driver ------------------------------------------------------------
    def run(self, max_steps=100000):
        self._records = []
        steps = 0
        while self.state.pc in self.pc_to_bundle:
            if steps >= max_steps:
                raise RuntimeError("step limit (%d) exceeded" % max_steps)
            bundle = self.pc_to_bundle[self.state.pc]
            rec = self._execute_bundle(bundle, self.state.pc)
            steps += 1
            if rec["kind"] in ("exception", "trap"):
                break
        self._records.append(self._final_record())
        return list(self._records)


# -- parsing helper -------------------------------------------------------
def _reg_idx(s, prefix):
    if prefix == "r":
        m = _GPR_RE.match(s)
        if not m:
            raise RuntimeError("bad GPR reference %r" % s)
        return int(m.group(1), 10)
    raise RuntimeError("bad register prefix %r" % prefix)


def _pred_idx(s):
    m = _PRED_RE.match(s)
    if not m:
        raise RuntimeError("bad predicate reference %r" % s)
    return int(m.group(1), 10)


def _temp_idx(s):
    m = _TEMP_RE.match(s)
    if not m:
        raise RuntimeError("bad temp reference %r" % s)
    return int(m.group(1), 10)
