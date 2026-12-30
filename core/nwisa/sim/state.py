"""Architectural state model for the NWISA SRM (toolchain-design §2.2)."""

from __future__ import annotations

from ..spec import nwisa_spec as SPEC
from .memory import SparseMem

MASK64 = (1 << 64) - 1
DEFAULT_BASE_PC = 0x80000000
DEFAULT_BUNDLE_STRIDE = 16  # encoding-independent logical stride (P0 IR)


class ArchState(object):
    def __init__(self, mem=None):
        self.gpr = [0] * SPEC.GPR_COUNT
        self.pr = [0] * SPEC.PRED_COUNT
        self.pr[SPEC.TRUE_PRED] = 1
        self.pc = DEFAULT_BASE_PC
        # LR/SC reservation: architectural-semantics carrier only; not part of
        # exception/save context (§2.2).
        self.reserv = {"valid": False, "block": None}
        self.mem = mem if mem is not None else SparseMem()
        self.enforce_constants()

    def enforce_constants(self):
        self.gpr[SPEC.ZERO_REG] = 0
        self.pr[SPEC.TRUE_PRED] = 1

    def clone(self):
        s = ArchState.__new__(ArchState)
        s.gpr = list(self.gpr)
        s.pr = list(self.pr)
        s.pc = self.pc
        s.reserv = dict(self.reserv)
        s.mem = self.mem  # memory mutated only at commit; shared read view
        return s

    def restore(self, snap):
        self.gpr = list(snap.gpr)
        self.pr = list(snap.pr)
        self.pc = snap.pc
        self.reserv = dict(snap.reserv)
        self.enforce_constants()


def _parse_int(v):
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        return int(v, 0)
    raise ValueError("bad integer value %r" % (v,))


def _reg_key_index(key, prefix):
    s = str(key).strip()
    if s.startswith(prefix):
        s = s[len(prefix):]
    return int(s, 10)


def apply_init(state, init):
    """Initialize architectural state / memory from a JSON object.

    Supported keys:
      gpr: {"r1"|"1": value}
      pr:  {"p2"|"2": 0|1}
      pc:  int/hex string
      mem: [{"addr": int|hex, "bytes": "0011aaff"}]
      fault_ranges: [[lo, hi], ...]  inclusive byte access-fault ranges
      sc_force_fail: bool
      bundle_stride: int
    """
    init = init or {}
    for k, v in (init.get("gpr") or {}).items():
        idx = _reg_key_index(k, "r")
        if idx < SPEC.GPR_COUNT:
            state.gpr[idx] = _parse_int(v) & MASK64
    for k, v in (init.get("pr") or {}).items():
        idx = _reg_key_index(k, "p")
        if idx < SPEC.PRED_COUNT:
            state.pr[idx] = 1 if _parse_int(v) else 0
    if "pc" in init:
        state.pc = _parse_int(init["pc"]) & MASK64
    for entry in (init.get("mem") or []):
        addr = _parse_int(entry["addr"]) & MASK64
        hexs = entry.get("bytes", "")
        if hexs.startswith("0x"):
            hexs = hexs[2:]
        if len(hexs) % 2 != 0:
            raise ValueError("mem hex bytes must have even length")
        data = [int(hexs[i:i + 2], 16) for i in range(0, len(hexs), 2)]
        state.mem.write_bytes(addr, data)
    for rng in (init.get("fault_ranges") or []):
        state.mem.add_fault_range(_parse_int(rng[0]), _parse_int(rng[1]))
    state.enforce_constants()
