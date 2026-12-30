#!/usr/bin/env python3
"""NWISA encoding design-space prototype (Pass VLIW-0, Lane V0-E).

Measurement instrument, NOT production code.  Encodes abstract operation
lists into NWISA bundles for the candidate format-catalog families F1/F2/F3
and reports:
  * achieved code density (bits / operation),
  * legality validation (bundle sizes, operand encoding, literal capacity,
    temp window budget, duplex eligibility),
  * decode-complexity proxies (format-number extraction, slot layout mux),
  * operand-byte scheme statistics (B2),
  * literal-syllable cost / placement (B3),
  * format-number space usage / evolvability,
  * opcode-namespace budget.

Every density / cost number quoted in
doc/arch/nwisa/encoding-exploration.md is reproducible by running this file
with its default arguments:

    python3 core/generator/nwisa_enc_proto.py

The script is deterministic (fixed seed defaults).  The synthetic op-mix
generator and the packing heuristic are documented inline; they model a
VLIW compiler that may reorder independent operations within a scheduling
window (nwisa.md sec 3.1: bundle = independence assertion, order irrelevant).
"""

import argparse
import math
import random
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Architecture constants (nwisa.md v0.3 / pass-vliw0-plan.md A-class freezes)
# ---------------------------------------------------------------------------
HEADER_BITS = 32
SYLLABLE_BITS = 32
FMT_BITS = 4                       # legacy V0-E evaluation width (4-bit fmt)
FREE_FMT_BITS = 6                  # R4 freeze direction (6-bit fmt in header)
GRP_MASK_BITS = 15                 # up to 15 payload slots (512-bit bundle)
RESERVED_BITS = HEADER_BITS - FMT_BITS - GRP_MASK_BITS   # 13 reserved bits
RESERVED_BITS_6FMT = HEADER_BITS - FREE_FMT_BITS - GRP_MASK_BITS  # 11 reserved bits

# Frozen register file counts (nwisa.md v0.3 sec 15):
GPR_COUNT = 64
FPR_COUNT = 64
PRED_COUNT = 32
TEMP_ARCH_CAP = 16                 # A2 freeze: @0..@15 architectural cap
TEMP_COMPILER_TARGET = 8           # v0.3 sec 14: compiler targets <= 8 active
SMALL_IMM_VALUES = 32              # legacy C6: 0..31 free-encoded in operand byte
SMALL_IMM_VALUES_6 = 64            # T3 variant: 0..63 free-encoded

# Legacy strict size set (V0-E reading of C2).  Ruling R3 (2026-12-30)
# replaces this with "any payload slot count N in 1..GRP_MASK_BITS":
# bundle size = 32 * (1 + N) bits is legal; {64,128,256,384,512} are only
# typical/maximum classes.  We keep the strict tuple for before/after tables.
ALLOWED_BUNDLE_BITS = (64, 128, 256, 384, 512)
ALLOWED_PAYLOAD_SLOTS = tuple(b // SYLLABLE_BITS - 1 for b in ALLOWED_BUNDLE_BITS)
# = (1, 3, 7, 11, 15)
MAX_PAYLOAD_SLOTS = GRP_MASK_BITS  # R3: N may be any integer in 1..15
FREE_BUNDLE_BITS = tuple(HEADER_BITS + n * SYLLABLE_BITS
                         for n in range(1, MAX_PAYLOAD_SLOTS + 1))

# Reference points (definitional / parametric, not library APIs).
RISCV_FIXED_BPO = 32.0             # fixed 32-bit instruction = 32 bits/op


def thumb2_bpo(frac_16: float) -> float:
    """Thumb-2 variable 16/32-bit mix: bits/op as a function of 16-bit share."""
    return 16.0 * frac_16 + 32.0 * (1.0 - frac_16)


# ---------------------------------------------------------------------------
# Operand byte schemes (B2 evaluation)
# ---------------------------------------------------------------------------
class OperandScheme:
    name = "base"
    bits = 8

    def encode(self, cls: str, idx: int) -> int:
        raise NotImplementedError

    def code_space(self, temp_cap: int) -> Dict[str, int]:
        raise NotImplementedError


class SchemeA(OperandScheme):
    """2-bit category prefix + 6-bit payload (preferred scheme).

    cat 00 = GPR  (6-bit index, 64 GPR)
    cat 01 = FPR  (6-bit index, 64 FPR)
    cat 10 = temp/pred, sub-bit bit5: 0=temp (5-bit idx), 1=pred (5-bit idx)
    cat 11 = small-imm / literal-ref, sub-bit bit5:
             0=small immediate value[4:0] 0..31, 1=literal-slot ref[4:0]
    """
    name = "A: 2-bit category + 6-bit payload (+1-bit sub-kind in cat10/11)"
    bits = 8

    def encode(self, cls: str, idx: int) -> int:
        if cls == "GPR":
            assert 0 <= idx < GPR_COUNT
            return (0b00 << 6) | idx
        if cls == "FPR":
            assert 0 <= idx < FPR_COUNT
            return (0b01 << 6) | idx
        if cls == "TEMP":
            assert 0 <= idx < TEMP_ARCH_CAP
            return (0b10 << 6) | (0 << 5) | idx
        if cls == "PRED":
            assert 0 <= idx < PRED_COUNT
            return (0b10 << 6) | (1 << 5) | idx
        if cls == "SIMM":
            assert 0 <= idx < SMALL_IMM_VALUES
            return (0b11 << 6) | (0 << 5) | idx
        if cls == "LIT":
            assert 0 <= idx < 32
            return (0b11 << 6) | (1 << 5) | idx
        raise ValueError(cls)

    def code_space(self, temp_cap: int) -> Dict[str, int]:
        # 256 total 8-bit codes
        return {
            "total_codes": 256,
            "GPR": 64, "FPR": 64,
            "TEMP": 32,          # capacity; temp_cap used
            "TEMP_used": temp_cap,
            "PRED": 32,
            "SIMM": 32,
            "LIT": 32,
            "spare_categories": 0,
        }


class SchemeA6(OperandScheme):
    """T3 variant: 6-bit small immediate (0..63) inside the Scheme A byte.

    cat 00 = GPR (6-bit)
    cat 01 = FPR (6-bit)
    cat 10 = split by bit5/bit4:
             bit5=0, bit4=0 -> TEMP   idx[3:0] (0..15)
             bit5=0, bit4=1 -> LITref idx[3:0] (0..15; enough for 15 slots)
             bit5=1          -> PRED  idx[4:0] (0..31)
    cat 11 = SIMM value[5:0] (0..63), consumes all 64 codes.

    Cost vs Scheme A: LIT-ref moves out of cat11 into the 16 unused TEMP16..31
    codes; the future-operand-category reserve (Scheme A: 16 temp-spare + ~24
    unused LIT-ref codes) is consumed.  Decode adds one sub-bit for cat10.
    """
    name = "A6: 2-bit category + 6-bit payload, 6-bit small immediate"
    bits = 8

    def encode(self, cls: str, idx: int) -> int:
        if cls == "GPR":
            assert 0 <= idx < GPR_COUNT
            return (0b00 << 6) | idx
        if cls == "FPR":
            assert 0 <= idx < FPR_COUNT
            return (0b01 << 6) | idx
        if cls == "TEMP":
            assert 0 <= idx < TEMP_ARCH_CAP
            return (0b10 << 6) | (0 << 5) | (0 << 4) | idx
        if cls == "LIT":
            assert 0 <= idx < 16
            return (0b10 << 6) | (0 << 5) | (1 << 4) | idx
        if cls == "PRED":
            assert 0 <= idx < PRED_COUNT
            return (0b10 << 6) | (1 << 5) | idx
        if cls == "SIMM":
            assert 0 <= idx < SMALL_IMM_VALUES_6
            return (0b11 << 6) | idx
        raise ValueError(cls)

    def code_space(self, temp_cap: int) -> Dict[str, int]:
        return {
            "total_codes": 256,
            "GPR": 64, "FPR": 64,
            "TEMP": 16, "TEMP_used": temp_cap,
            "PRED": 32,
            "SIMM": 64,
            "LIT": 16,
            "spare_categories": 0,
        }


class SchemeB(OperandScheme):
    """3-bit category prefix + 5-bit payload (explicit GPR/FPR high/low).

    prefixes: 000 GPR low (r0-31), 001 GPR high (r32-63),
              010 FPR low, 011 FPR high,
              100 TEMP (5-bit, capacity 32), 101 PRED (5-bit, 32),
              110 SIMM (0-31), 111 LIT-ref (5-bit).
    """
    name = "B: 3-bit category + 5-bit payload (GPR/FPR split high/low)"
    bits = 8

    def encode(self, cls: str, idx: int) -> int:
        if cls == "GPR":
            assert 0 <= idx < GPR_COUNT
            return ((0b000 if idx < 32 else 0b001) << 5) | (idx & 31)
        if cls == "FPR":
            assert 0 <= idx < FPR_COUNT
            return ((0b010 if idx < 32 else 0b011) << 5) | (idx & 31)
        if cls == "TEMP":
            assert 0 <= idx < TEMP_ARCH_CAP
            return (0b100 << 5) | idx
        if cls == "PRED":
            assert 0 <= idx < PRED_COUNT
            return (0b101 << 5) | (idx & 31)
        if cls == "SIMM":
            assert 0 <= idx < SMALL_IMM_VALUES
            return (0b110 << 5) | idx
        if cls == "LIT":
            assert 0 <= idx < 32
            return (0b111 << 5) | idx
        raise ValueError(cls)

    def code_space(self, temp_cap: int) -> Dict[str, int]:
        return {
            "total_codes": 256,
            "GPR": 64, "FPR": 64,
            "TEMP": 32, "TEMP_used": temp_cap,
            "PRED": 32, "SIMM": 32, "LIT": 32,
            "spare_categories": 0,
        }


# ---------------------------------------------------------------------------
# Abstract operation model
# ---------------------------------------------------------------------------
@dataclass
class Operand:
    cls: str      # GPR / FPR / TEMP / PRED / SIMM / LIT
    idx: int      # register index, temp index, small-imm value, pred index


@dataclass
class Op:
    kind: str
    operands: List[Operand]
    lit_bits: int = 0            # 0, 32 or 64 (large immediate needs literal)
    lit_value: Optional[int] = None
    dup_ok: bool = True          # T2: False if D opcode/flags table lacks variant

    def temps(self) -> int:
        return sum(1 for o in self.operands if o.cls == "TEMP")


# Duplex half-syllable layouts (T2).  Each half syllable is 16 bits; the
# baseline uses 4-bit opcode + 3x3-bit operand + 3-bit flags.  The 16-register
# window variants spend 4 bits per operand (+3 bits), so the 3 bits must come
# from flags (variant A) or opcode+flags (variant B).
@dataclass(frozen=True)
class DuplexLayout:
    name: str
    window_bits: int            # bits per operand field (3 -> r0-7, 4 -> r0-15)
    opcode_bits: int
    flag_bits: int

    @property
    def window(self) -> int:
        return 1 << self.window_bits

    @property
    def half_bits(self) -> int:
        return self.opcode_bits + 3 * self.window_bits + self.flag_bits

    @property
    def op_variant_codes(self) -> int:
        return (1 << self.opcode_bits) * (1 << self.flag_bits)


DUP8 = DuplexLayout("D8 (op4 + 3x3 + flags3)", 3, 4, 3)
DUP16_FLAGS = DuplexLayout("D16-A (op4 + 3x4 + flags0)", 4, 4, 0)
DUP16_OPCODE = DuplexLayout("D16-B (op3 + 3x4 + flags1)", 4, 3, 1)
DUP_LAYOUTS = (DUP8, DUP16_FLAGS, DUP16_OPCODE)
for _dl in DUP_LAYOUTS:
    assert _dl.half_bits == 16, _dl
# Baseline has 16*8=128 op/variant codes; both 16-reg variants have 16.
assert DUP8.op_variant_codes == 128
assert DUP16_FLAGS.op_variant_codes == DUP16_OPCODE.op_variant_codes == 16


# ---------------------------------------------------------------------------
# Format catalog definitions (B1)
# ---------------------------------------------------------------------------
@dataclass
class Format:
    name: str
    slots: Tuple[str, ...]       # payload slot kinds: 'O','D','L'

    @property
    def payload_slots(self) -> int:
        return len(self.slots)

    @property
    def size_bits(self) -> int:
        return HEADER_BITS + self.payload_slots * SYLLABLE_BITS

    def validate(self, strict: bool = False) -> None:
        if strict:
            assert self.size_bits in ALLOWED_BUNDLE_BITS, (
                f"{self.name}: size {self.size_bits} not in {ALLOWED_BUNDLE_BITS}")
        else:
            # Ruling R3: any syllable-granular length is legal (N in 1..15).
            assert 1 <= self.payload_slots <= MAX_PAYLOAD_SLOTS, self.slots
            assert self.size_bits in FREE_BUNDLE_BITS, self.size_bits
        assert self.payload_slots <= GRP_MASK_BITS, self.slots
        assert all(s in ("O", "D", "L") for s in self.slots), self.slots
        # literal slots must be trailing (fixed position, decode friendly)
        seen_l = False
        for s in self.slots:
            if s == "L":
                seen_l = True
            elif seen_l:
                raise AssertionError(f"{self.name}: L slot must be trailing")


def make_families() -> Dict[str, List[Format]]:
    """Three candidate format-catalog families (B1)."""
    F1 = [
        Format("64-O",       ("O",)),
        Format("64-D",       ("D",)),
        Format("128-OOO",    ("O", "O", "O")),
        Format("256-OOOOOLL", ("O", "O", "O", "O", "O", "L", "L")),
    ]
    F2 = [
        Format("64-O",        ("O",)),
        Format("64-D",        ("D",)),
        Format("128-OOO",     ("O", "O", "O")),
        Format("128-DDD",     ("D", "D", "D")),
        Format("128-OOL",     ("O", "O", "L")),
        Format("128-ODD",     ("O", "D", "D")),
        Format("256-OOOODLL", ("O", "O", "O", "O", "D", "L", "L")),
        Format("256-DDDDDDD", ("D", "D", "D", "D", "D", "D", "D")),
    ]
    F3 = [
        Format("64-O",           ("O",)),
        Format("64-D",           ("D",)),
        Format("128-OOO",        ("O", "O", "O")),
        Format("128-DDD",        ("D", "D", "D")),
        Format("128-OOL",        ("O", "O", "L")),
        Format("128-ODL",        ("O", "D", "L")),
        Format("128-OLL",        ("O", "L", "L")),
        Format("256-OOOOOOO",    ("O", "O", "O", "O", "O", "O", "O")),
        Format("256-OOOODDL",    ("O", "O", "O", "O", "D", "D", "L")),
        Format("256-OOOOLLL",    ("O", "O", "O", "O", "L", "L", "L")),
        Format("256-DDDDDDD",    ("D", "D", "D", "D", "D", "D", "D")),
        Format("256-OOODDDL",    ("O", "O", "O", "D", "D", "D", "L")),
        Format("384-Ox11",       tuple("O" for _ in range(11))),
        Format("384-DDDDOOOLLLL",("D", "D", "D", "D", "O", "O", "O",
                                   "L", "L", "L", "L")),
        Format("512-Ox9D3L3",    ("O", "O", "O", "O", "O", "O", "O", "O", "O",
                                   "D", "D", "D", "L", "L", "L")),
        Format("512-Dx15",       tuple("D" for _ in range(15))),
    ]
    fams = {"F1": F1, "F2": F2, "F3": F3}
    for fam in fams.values():
        for f in fam:
            f.validate()
    return fams


def _rle_slots(slots: Tuple[str, ...]) -> str:
    """Compact slot-run label, e.g. ('O','O','O','D','L') -> 'O3DL'."""
    out = []
    i = 0
    while i < len(slots):
        j = i
        while j < len(slots) and slots[j] == slots[i]:
            j += 1
        n = j - i
        out.append(f"{slots[i]}{n}" if n > 1 else slots[i])
        i = j
    return "".join(out)


def _r3_format(slots: Tuple[str, ...]) -> Format:
    return Format(f"{HEADER_BITS + SYLLABLE_BITS * len(slots)}-{_rle_slots(slots)}",
                  slots)


def make_families_r3() -> Dict[str, List[Format]]:
    """R3 free-length extensions of F1/F2/F3 (deterministic catalogs).

    Each family keeps its original formats (all of which are already multiples
    of 32 bits) and adds exactly ONE format for each payload slot count N that
    R3 newly legalizes, up to that family's original maximum N:
      F1/F2 max N=7  -> new N in {2,4,5,6}       (+4 formats)
      F3     max N=15 -> new N in {2,4,5,6,8,9,10,12,13,14} (+10 formats)
    The composition for each new N is the deterministic argmin of aggregate
    total bits over the calibration set (both mixes, p_dup in {0,0.5,1} at
    n=1000, seed=1234); candidate compositions are O^a D^b L^c with c<=2.
    This isolates the minimum format count needed to *cover* the new lengths;
    exact zero-padding needs many more compositions (see T1 format-space
    pressure analysis).
    """
    base = make_families()
    additions = {
        "F1": [("O", "L"), ("O", "O", "O", "D"), ("O", "O", "O", "D", "L"),
               ("O", "O", "O", "O", "O", "L")],
        "F2": [("O", "L"), ("O", "O", "O", "L"), ("O", "O", "O", "O", "O"),
               ("O", "O", "O", "O", "L", "L")],
        "F3": [("O", "L"), ("O", "O", "O", "L"), ("O", "O", "O", "O", "L"),
               ("O", "O", "O", "O", "L", "L"),
               ("O",) * 7 + ("L",),
               ("O",) * 7 + ("L", "L"),
               ("O",) * 7 + ("D", "L", "L"),
               ("O",) * 8 + ("D", "D", "L", "L"),
               ("O",) * 11 + ("L", "L"),
               ("O",) * 9 + ("D",) * 4 + ("L",)],
    }
    fams = {}
    for fam_name, formats in base.items():
        cat = list(formats)
        for slots in additions[fam_name]:
            cat.append(_r3_format(slots))
        for f in cat:
            f.validate()  # R3 free-length validation
        fams[fam_name] = cat
    return fams


# ---------------------------------------------------------------------------
# Synthetic operation-mix generator
# ---------------------------------------------------------------------------
DUP_KINDS = {"ALU", "SHIFT", "MOV"}   # kinds eligible for 16-bit duplex form
SHARED_CONSTS = [0x1000, 0x12345678, 0x80000000, 0xDEADBEEF, 0x0000_FFF0_0000]

MIXES = {
    "ALU-heavy": {"ALU": 0.45, "SHIFT": 0.15, "LOAD": 0.12, "STORE": 0.08,
                  "BRANCH": 0.10, "OTHER": 0.10},
    # m68k-comparison baseline (ASSUMPTION: more memory/move/branch weight).
    "m68k-like": {"ALU": 0.30, "SHIFT": 0.05, "LOAD": 0.15, "STORE": 0.10,
                  "BRANCH": 0.15, "MOV": 0.12, "CMP": 0.05, "SEL": 0.03,
                  "OTHER": 0.05},
}


def make_operand(kind_cls: str, rng: random.Random, low: bool,
                 lit_prob: float, lit_bits: Optional[int] = None,
                 dup_window: int = 8):
    """Return (Operand, lit_bits, lit_value)."""
    if kind_cls == "GPR":
        return Operand("GPR", rng.randrange(dup_window if low else GPR_COUNT)), 0, None
    if kind_cls == "SIMM":
        return Operand("SIMM", rng.randrange(dup_window if low else SMALL_IMM_VALUES)), 0, None
    if kind_cls == "PRED":
        return Operand("PRED", rng.randrange(PRED_COUNT)), 0, None
    if kind_cls == "LIT":
        if lit_bits is None:
            lit_bits = 64 if rng.random() < 0.25 else 32
        if rng.random() < 0.30:
            val = rng.choice(SHARED_CONSTS) & ((1 << lit_bits) - 1)
            if val <= 31:
                val += 64
        else:
            val = ((1 << min(lit_bits, 20)) + rng.randrange(1 << 16) + 64) \
                & ((1 << lit_bits) - 1)
        return Operand("LIT", 0), lit_bits, val
    raise ValueError(kind_cls)


def make_op(kind: str, rng: random.Random, p_duplex: float,
            temp_prob: float, temp2_prob: float, temp_limit: int,
            dup_window: int = 8) -> Op:
    low = (kind in DUP_KINDS) and (rng.random() < p_duplex)
    operands: List[Operand] = []
    lit_bits, lit_value = 0, None

    def reg():
        return make_operand("GPR", rng, low, 0.0, dup_window=dup_window)

    def simm():
        return make_operand("SIMM", rng, low, 0.0, dup_window=dup_window)

    if kind == "ALU":
        operands = [reg()[0], reg()[0]]
        if rng.random() < 0.30:
            operands.append(simm()[0])
        else:
            operands.append(reg()[0])
    elif kind == "SHIFT":
        operands = [reg()[0], reg()[0], simm()[0]]
    elif kind in ("LOAD", "STORE"):
        operands = [reg()[0], reg()[0]]
        if rng.random() < 0.40:
            o, lb, lv = make_operand("LIT", rng, low, 1.0)
            operands.append(o); lit_bits, lit_value = lb, lv
        else:
            operands.append(simm()[0])
    elif kind == "BRANCH":
        o, lb, lv = make_operand("LIT", rng, False, 1.0, lit_bits=32)
        operands = [o]; lit_bits, lit_value = lb, lv
    elif kind == "MOV":
        operands = [reg()[0]]
        r = rng.random()
        if r < 0.50:
            operands.append(reg()[0])
        elif r < 0.85:
            operands.append(simm()[0])
        else:
            o, lb, lv = make_operand("LIT", rng, low, 1.0, lit_bits=64)
            operands.append(o); lit_bits, lit_value = lb, lv
    elif kind == "CMP":
        operands = [reg()[0], reg()[0],
                    make_operand("PRED", rng, False, 0.0)[0]]
    elif kind == "SEL":
        operands = [reg()[0], reg()[0],
                    make_operand("PRED", rng, False, 0.0)[0]]
    else:  # OTHER
        operands = [reg()[0], reg()[0]]

    # Inject @n temp references into GPR operand positions.
    gpr_pos = [k for k, o in enumerate(operands) if o.cls == "GPR"]
    n_inj = 0
    if temp_prob > 0 and gpr_pos and rng.random() < temp_prob:
        n_inj = 1
    if temp2_prob > 0 and len(gpr_pos) >= 2 and rng.random() < temp2_prob:
        n_inj = 2
    if n_inj:
        for k in rng.sample(gpr_pos, n_inj):
            operands[k] = Operand("TEMP", rng.randrange(temp_limit))

    return Op(kind, operands, lit_bits, lit_value)


def _unit_hash(i: int, seed: int, salt: int = 0) -> float:
    """Deterministic uniform [0,1) hash not consuming the operation RNG."""
    x = (i * 2654435761 + (seed & 0xffffffff) * 40503 + salt) & 0xffffffff
    x ^= (x >> 16)
    x = (x * 2246822519) & 0xffffffff
    x ^= (x >> 13)
    return x / 4294967296.0


def gen_ops(mix_name: str, n: int, seed: int, p_duplex: float,
            temp_limit: int, temp_prob: float = 0.25,
            temp2_prob: float = 0.05, dup_window: int = 8,
            dup_cover: float = 1.0) -> List[Op]:
    rng = random.Random(seed)
    weights = MIXES[mix_name]
    kinds = list(weights)
    probs = [weights[k] for k in kinds]
    ops = [make_op(rng.choices(kinds, probs)[0], rng, p_duplex,
                   temp_prob, temp2_prob, temp_limit, dup_window=dup_window)
           for _ in range(n)]
    # T2 variant coverage: fraction of duplex-capable ops whose opcode/size
    # variant exists in the D syllable table.  Default 1.0 => dup_ok always True
    # and no RNG draw, so legacy numbers are unchanged.
    if dup_cover < 1.0:
        for i, op in enumerate(ops):
            op.dup_ok = _unit_hash(i, seed, salt=91) < dup_cover
    return ops


# ---------------------------------------------------------------------------
# Duplex eligibility + literal helpers
# ---------------------------------------------------------------------------
def duplex_eligible(op: Op, window: int = 8) -> bool:
    if not op.dup_ok:
        return False
    if op.kind not in DUP_KINDS:
        return False
    if op.lit_bits:
        return False
    if len(op.operands) > 3:
        return False
    for o in op.operands:
        if o.cls == "GPR" and o.idx < window:
            continue
        if o.cls == "SIMM" and o.idx < window:
            continue
        return False
    return True


def lit_words(lit: Dict[int, int]) -> int:
    return sum(2 if bits == 64 else 1 for bits in lit.values())


# ---------------------------------------------------------------------------
# Bundle simulation + greedy packer
# ---------------------------------------------------------------------------
@dataclass
class SimResult:
    consumed: int
    used_O: int
    used_D: int
    used_L: int
    dup_ops: int
    n_operands: int
    dup_operands: int
    temps: int
    lit: Dict[int, int]


def _prefix_stats(prefix: List[Op], dup_window: int = 8):
    must_O = 0
    can_D = 0
    temps = 0
    lit: Dict[int, int] = {}
    for op in prefix:
        temps += op.temps()
        if op.lit_bits:
            lit[op.lit_value] = max(lit.get(op.lit_value, 0), op.lit_bits)
        if duplex_eligible(op, dup_window):
            can_D += 1
        else:
            must_O += 1
    return must_O, can_D, temps, lit


def simulate_prefix(fmt: Format, ops: List[Op], start: int,
                    temp_limit: int, dup_window: int = 8) -> SimResult:
    """Max feasible contiguous prefix of ops[start:] encoded in `fmt`.

    Compiler may reorder inside the bundle (assign ops to O vs D slots) but
    bundles keep stream order (no cross-bundle deferral).  Prefix feasibility
    is monotone in prefix length, so we scan downward.
    """
    nO = fmt.slots.count("O")
    nD = fmt.slots.count("D")
    nL = fmt.slots.count("L")
    max_ops = min(nO + 2 * nD, len(ops) - start)
    for m in range(max_ops, 0, -1):
        prefix = ops[start:start + m]
        must_O, can_D, temps, lit = _prefix_stats(prefix, dup_window)
        if temps > temp_limit:
            continue
        if lit_words(lit) > nL:
            continue
        d_used = min(nD, can_D // 2)
        leftover = can_D - 2 * d_used          # can_D ops that must use O slot
        if must_O + leftover > nO:
            continue
        # Assign ops: all must_O + leftover can_D -> O, 2*d_used can_D -> D.
        o_used = must_O + leftover
        dup_ops = 2 * d_used
        n_operands = sum(len(op.operands) for op in prefix)
        dup_operands = 0
        taken_d = 0
        for op in prefix:
            if taken_d >= dup_ops:
                break
            if duplex_eligible(op, dup_window):
                dup_operands += len(op.operands)
                taken_d += 1
        return SimResult(
            consumed=m, used_O=o_used, used_D=d_used, used_L=lit_words(lit),
            dup_ops=dup_ops, n_operands=n_operands,
            dup_operands=dup_operands, temps=temps, lit=lit)
    return SimResult(0, 0, 0, 0, 0, 0, 0, 0, {})


@dataclass
class EncodeResult:
    family: str
    mix: str
    p_duplex: float
    temp_limit: int
    n_ops_in: int
    n_ops_out: int
    bundles: int
    total_bits: int
    padding_bits: int
    duplex_ops: int
    literal_words: int
    n_operands: int
    dup_operands: int
    bundle_sizes: Counter
    format_hist: Counter

    @property
    def bpo(self) -> float:
        return self.total_bits / self.n_ops_out

    @property
    def ops_per_bundle(self) -> float:
        return self.n_ops_out / self.bundles

    @property
    def duplex_fraction(self) -> float:
        return self.duplex_ops / self.n_ops_out

    @property
    def avg_operand_bits_full(self) -> float:
        # All operands carried by full-width (8-bit) operand bytes.
        return 8.0 * self.n_operands / self.n_operands

    @property
    def avg_operand_bits_variable(self) -> float:
        # Per-format operand width: duplex operands are 3 bits, full are 8.
        return (3 * self.dup_operands + 8 * (self.n_operands - self.dup_operands)) \
            / self.n_operands


def pack(family_name: str, formats: List[Format], ops: List[Op],
         mix: str, p_duplex: float, temp_limit: int,
         window: int = 64, validate: bool = True, dup_window: int = 8,
         operand_scheme: Optional[OperandScheme] = None) -> EncodeResult:
    # `window` is retained for API stability; the prefix packer is local by
    # construction (a bundle only ever consumes a contiguous prefix).
    _ = window
    scheme = operand_scheme or SchemeA()
    start = 0
    total_bits = 0
    padding_bits = 0
    bundles = 0
    ops_out = 0
    duplex_ops = 0
    literal_words = 0
    n_operands = 0
    dup_operands = 0
    size_hist: Counter = Counter()
    fmt_hist: Counter = Counter()

    while start < len(ops):
        best = None
        for fmt in formats:
            sim = simulate_prefix(fmt, ops, start, temp_limit, dup_window)
            if sim.consumed == 0:
                continue
            bpo = fmt.size_bits / sim.consumed
            key = (round(bpo, 6), -sim.consumed, fmt.size_bits)
            if best is None or key < best[0]:
                best = (key, fmt, sim)
        if best is None:
            raise RuntimeError(
                f"no format can encode op at index {start} "
                f"(kind={ops[start].kind}, lit={ops[start].lit_bits}, "
                f"temps={ops[start].temps()})")
        _, fmt, sim = best
        if validate:
            fmt.validate()  # R3 free-length validation (any N in 1..15)
            for op in ops[start:start + sim.consumed]:
                for o in op.operands:
                    scheme.encode(o.cls, o.idx)
        start += sim.consumed
        total_bits += fmt.size_bits
        bundles += 1
        ops_out += sim.consumed
        duplex_ops += sim.dup_ops
        literal_words += sim.used_L
        n_operands += sim.n_operands
        dup_operands += sim.dup_operands
        size_hist[fmt.size_bits] += 1
        fmt_hist[fmt.name] += 1
        used_slots = sim.used_O + sim.used_D + sim.used_L
        padding_bits += (fmt.payload_slots - used_slots) * SYLLABLE_BITS
        assert used_slots <= fmt.payload_slots

    assert ops_out == len(ops), (ops_out, len(ops))
    return EncodeResult(
        family=family_name, mix=mix, p_duplex=p_duplex, temp_limit=temp_limit,
        n_ops_in=len(ops), n_ops_out=ops_out, bundles=bundles,
        total_bits=total_bits, padding_bits=padding_bits,
        duplex_ops=duplex_ops, literal_words=literal_words,
        n_operands=n_operands, dup_operands=dup_operands,
        bundle_sizes=size_hist, format_hist=fmt_hist)


def fast_pack(family_name: str, formats: List[Format], ops: List[Op],
              mix: str, p_duplex: float, temp_limit: int,
              dup_window: int = 8,
              operand_scheme: Optional[OperandScheme] = None,
              validate: bool = True) -> EncodeResult:
    """Semantically equivalent faster packer for the new T1/T2/T3/T4 sections.

    Prefix statistics for up to 30 candidate operations are built once per
    bundle start and reused across all formats, instead of recomputing each
    prefix for every format.  Chosen format/prefix key is identical to pack().
    """
    scheme = operand_scheme or SchemeA()
    n_ops = len(ops)
    start = 0
    total_bits = 0
    padding_bits = 0
    bundles = 0
    ops_out = 0
    duplex_ops = 0
    literal_words = 0
    n_operands = 0
    dup_operands = 0
    size_hist: Counter = Counter()
    fmt_hist: Counter = Counter()
    while start < n_ops:
        lim = min(2 * MAX_PAYLOAD_SLOTS, n_ops - start)
        mustO = [0] * (lim + 1)
        canD = [0] * (lim + 1)
        temps = [0] * (lim + 1)
        litdict: List[Dict[int, int]] = [{} for _ in range(lim + 1)]
        cur_lit: Dict[int, int] = {}
        for i in range(1, lim + 1):
            op = ops[start + i - 1]
            mustO[i] = mustO[i - 1]
            canD[i] = canD[i - 1]
            temps[i] = temps[i - 1] + op.temps()
            if op.lit_bits:
                cur_lit = dict(cur_lit)
                cur_lit[op.lit_value] = max(cur_lit.get(op.lit_value, 0),
                                            op.lit_bits)
            if duplex_eligible(op, dup_window):
                canD[i] += 1
            else:
                mustO[i] += 1
            litdict[i] = cur_lit
        best = None
        for fmt in formats:
            nO = fmt.slots.count("O")
            nD = fmt.slots.count("D")
            nL = fmt.slots.count("L")
            max_ops = min(nO + 2 * nD, lim)
            for m in range(max_ops, 0, -1):
                if temps[m] > temp_limit:
                    continue
                lwords = lit_words(litdict[m])
                if lwords > nL:
                    continue
                d_used = min(nD, canD[m] // 2)
                leftover = canD[m] - 2 * d_used
                if mustO[m] + leftover > nO:
                    continue
                key = (round(fmt.size_bits / m, 6), -m, fmt.size_bits)
                if best is None or key < best[0]:
                    best = (key, fmt, m, d_used, mustO[m] + leftover, lwords)
                break
        if best is None:
            raise RuntimeError(
                f"no format can encode op at index {start} "
                f"(kind={ops[start].kind}, lit={ops[start].lit_bits}, "
                f"temps={ops[start].temps()})")
        _, fmt, m, d_used, o_used, l_used = best
        prefix = ops[start:start + m]
        if validate:
            fmt.validate()
            for op in prefix:
                for o in op.operands:
                    scheme.encode(o.cls, o.idx)
        dup_ops = 2 * d_used
        dup_operands_here = 0
        taken_d = 0
        for op in prefix:
            if taken_d >= dup_ops:
                break
            if duplex_eligible(op, dup_window):
                dup_operands_here += len(op.operands)
                taken_d += 1
        start += m
        total_bits += fmt.size_bits
        bundles += 1
        ops_out += m
        duplex_ops += dup_ops
        literal_words += l_used
        n_operands += sum(len(op.operands) for op in prefix)
        dup_operands += dup_operands_here
        size_hist[fmt.size_bits] += 1
        fmt_hist[fmt.name] += 1
        padding_bits += (fmt.payload_slots - (o_used + d_used + l_used)) * SYLLABLE_BITS
    assert ops_out == n_ops, (ops_out, n_ops)
    return EncodeResult(
        family=family_name, mix=mix, p_duplex=p_duplex, temp_limit=temp_limit,
        n_ops_in=n_ops, n_ops_out=ops_out, bundles=bundles,
        total_bits=total_bits, padding_bits=padding_bits,
        duplex_ops=duplex_ops, literal_words=literal_words,
        n_operands=n_operands, dup_operands=dup_operands,
        bundle_sizes=size_hist, format_hist=fmt_hist)


# ---------------------------------------------------------------------------
# Decode-complexity / evolvability metrics
# ---------------------------------------------------------------------------
def decode_metrics(formats: List[Format]) -> Dict[str, object]:
    max_slots = max(len(f.slots) for f in formats)
    layouts_per_slot = []
    for pos in range(max_slots):
        kinds = set()
        for f in formats:
            if pos < len(f.slots):
                kinds.add(f.slots[pos])
        layouts_per_slot.append(sorted(kinds))
    max_kinds = max(len(k) for k in layouts_per_slot)
    return {
        "n_formats": len(formats),
        "fmt_bits": FMT_BITS,
        "format_space_codes": 1 << FMT_BITS,
        "free_format_codes": (1 << FMT_BITS) - len(formats),
        "format_lookup_levels": math.ceil(math.log2(len(formats))) if len(formats) > 1 else 0,
        "max_slot_kinds": max_kinds,
        "slot_field_mux_levels": math.ceil(math.log2(max_kinds)) if max_kinds > 1 else 0,
        "parallel_decode": True,  # slot pos layout depends only on fmt (no drift)
        "layouts_per_slot": layouts_per_slot,
        "has_512": any(f.size_bits == 512 for f in formats),
        "has_384": any(f.size_bits == 384 for f in formats),
    }


def opcode_budget() -> Dict[str, int]:
    """Plausible v1.0 Base+P+D opcode count (ASSUMPTION, explicitly listed).

    Rows enumerate semantic operations; multi-size ops count once per width
    variant (b/w/l/d = 4) because this prototype encodes size in the opcode.
    """
    budget = {
        "INT_ALU basic (add/sub/and/or/xor/not/neg/... x4 sizes)": 8 * 4,
        "INT_SHIFT (shl/shr/sar/rot x4 sizes)": 4 * 4,
        "INT_MUL/DIV (mul/div x4 sizes)": 4 * 4,
        "CMP (eq/ne/lt/ltu/ge/geu/... x4 sizes)": 6 * 4,
        "LOAD/STORE (x4 sizes each)": 8,
        "BRANCH (cond x8 + jmp/call/ret/loop)": 12,
        "MOV/LEA/IMM-materialize": 6,
        "PRED/SEL_CMOV (P extension)": 10,
    }
    budget["TOTAL"] = sum(v for k, v in budget.items())
    budget["opcode_space_8bit"] = 256
    budget["opcode_space_7bit"] = 128
    return budget


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def print_family_catalog(families):
    print("\n" + "=" * 78)
    print("1. FORMAT CATALOGS (B1)")
    print("=" * 78)
    for name, fmts in families.items():
        dm = decode_metrics(fmts)
        print(f"\n{name}: {len(fmts)} formats, fmt field {dm['fmt_bits']}b "
              f"(space {dm['format_space_codes']} codes, "
              f"{dm['free_format_codes']} free)")
        for f in fmts:
            print(f"   {f.name:18s} size={f.size_bits:3d}b "
                  f"payload={f.payload_slots:2d} slots={''.join(f.slots)}")
        print(f"   decode: format_lookup_levels={dm['format_lookup_levels']} "
              f"max_slot_kinds={dm['max_slot_kinds']} "
              f"slot_field_mux_levels={dm['slot_field_mux_levels']} "
              f"parallel_decode={dm['parallel_decode']} "
              f"ext384={dm['has_384']} ext512={dm['has_512']}")


def print_density_floors():
    print("\nClosed-form density floors (derived from the frozen model; "
          "one op per 32-bit syllable + 32-bit header):")
    for n in ALLOWED_PAYLOAD_SLOTS:
        size = HEADER_BITS + n * SYLLABLE_BITS
        print(f"  plain bundle: {n:2d} payload slots -> {size:3d}b / {n:2d} ops "
              f"= {size/n:6.2f} b/op")
    for k in (1, 3, 7, 11, 15):
        size = HEADER_BITS + k * SYLLABLE_BITS
        print(f"  duplex bundle: {k:2d} D slots -> {size:3d}b / {2*k:2d} ops "
              f"= {size/(2*k):6.2f} b/op")


def print_density_matrix(families, args):
    print("\n" + "=" * 78)
    print("2. DENSITY MATRIX (bits/operation; temp_limit=16, window=%d)" % args.window)
    print("=" * 78)
    print_density_floors()
    print("Reference: RISC-V fixed 32-bit = %.1f b/op; Thumb-2 mix "
          "(50%% 16b)=%.1f, (70%% 16b)=%.1f b/op"
          % (RISCV_FIXED_BPO, thumb2_bpo(0.5), thumb2_bpo(0.7)))
    p_values = [0.0, 0.25, 0.5, 0.75, 1.0]
    for mix in MIXES:
        print(f"\n--- mix: {mix} ---")
        header = "family  p_dup   bpo   ops/b  dpx%  pad%  lit_w  64b# 128b# 256b# 384b# 512b#"
        print(header)
        for fam_name, fmts in families.items():
            for p in p_values:
                ops = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP)
                res = fast_pack(fam_name, fmts, ops, mix, p, TEMP_ARCH_CAP)
                tot_b = res.total_bits
                print(f"{fam_name:6s} {p:5.2f} {res.bpo:6.2f} "
                      f"{res.ops_per_bundle:5.2f} "
                      f"{100*res.duplex_fraction:5.1f} "
                      f"{100*res.padding_bits/tot_b:5.1f} "
                      f"{res.literal_words:5d}  "
                      f"{res.bundle_sizes.get(64,0):4d} "
                      f"{res.bundle_sizes.get(128,0):4d} "
                      f"{res.bundle_sizes.get(256,0):4d} "
                      f"{res.bundle_sizes.get(384,0):4d} "
                      f"{res.bundle_sizes.get(512,0):4d}")


def print_temp_sweep(families, args):
    print("\n" + "=" * 78)
    print("3. TEMP-WINDOW SWEEP (8 vs 16 active temps/bundle; ALU-heavy, p_dup=0.5)")
    print("=" * 78)
    dists = [
        ("reference (25% 1-temp, 5% 2-temp)", 0.25, 0.05),
        ("temp-heavy (60% 1-temp, 20% 2-temp)", 0.60, 0.20),
    ]
    for label, tp, tp2 in dists:
        print(f"\n--- {label} ---")
        print("family  temp_limit   bpo    ops/b   bundles  duplex%")
        for fam_name, fmts in families.items():
            for tlim in (TEMP_COMPILER_TARGET, TEMP_ARCH_CAP):
                ops = gen_ops("ALU-heavy", args.n, args.seed, 0.5, tlim,
                              temp_prob=tp, temp2_prob=tp2)
                res = fast_pack(fam_name, fmts, ops, "ALU-heavy", 0.5, tlim)
                print(f"{fam_name:6s} {tlim:6d}      {res.bpo:6.2f}  "
                      f"{res.ops_per_bundle:5.2f}   {res.bundles:5d}   "
                      f"{100*res.duplex_fraction:5.1f}")


def print_b2(args):
    print("\n" + "=" * 78)
    print("4. B2 OPERAND BYTE SCHEMES")
    print("=" * 78)
    # Operand class frequency over the two reference mixes (p_dup=0.5, 16 temps)
    for mix in MIXES:
        ops = gen_ops(mix, args.n, args.seed, 0.5, TEMP_ARCH_CAP)
        cnt = Counter(o.cls for op in ops for o in op.operands)
        tot = sum(cnt.values())
        print(f"\noperand class frequency ({mix}, total {tot} operands):")
        for cls in ("GPR", "SIMM", "TEMP", "PRED", "FPR", "LIT"):
            if cnt[cls]:
                print(f"   {cls:5s}: {cnt[cls]:6d}  ({100*cnt[cls]/tot:5.1f}%)")

        # 7-bit flat + escape feasibility/cost (ASSUMPTION: 7-bit code gives
        # 64 GPR + 32 SIMM + 32 PRED direct = 128 codes, all else escape 14b).
        direct = {"GPR", "SIMM", "PRED"}
        avg7 = sum(cnt[c] / tot * (7 if c in direct else 14)
                   for c in set(cnt) | direct)
        print(f"   7-bit flat+escape avg operand bits (direct=GPR/SIMM/PRED, "
              f"others 2-byte escape): {avg7:.2f}")

    print("\nSchemes (all 8-bit fixed operand field):")
    for scheme in (SchemeA(), SchemeB()):
        cs = scheme.code_space(TEMP_ARCH_CAP)
        used = cs["GPR"] + cs["FPR"] + cs["TEMP_used"] + cs["PRED"] \
            + cs["SIMM"] + cs["LIT"]
        print(f"  {scheme.name}")
        print(f"    codes: total={cs['total_codes']} assigned(useful)={used} "
              f"spare_categories={cs['spare_categories']} "
              f"temp_used={cs['TEMP_used']}/{cs['TEMP']}")
    print("  C: per-format operand-width variation (8b full, 3b duplex):")
    for mix in MIXES:
        ops = gen_ops(mix, args.n, args.seed, 0.5, TEMP_ARCH_CAP)
        res = fast_pack("F2", make_families()["F2"], ops, mix, 0.5,
                   TEMP_ARCH_CAP)
        print(f"    {mix}: avg operand bits = "
              f"{res.avg_operand_bits_variable:.2f} "
              f"(duplex op share {100*res.duplex_fraction:.1f}%)")


def print_b3(families, args):
    print("\n" + "=" * 78)
    print("5. B3 LITERAL SYLLABLE COST (literal words / total bits, sharing)")
    print("=" * 78)
    for mix in MIXES:
        ops = gen_ops(mix, args.n, args.seed, 0.5, TEMP_ARCH_CAP)
        lit_ops = sum(1 for op in ops if op.lit_bits)
        print(f"\nmix {mix}: {lit_ops}/{len(ops)} ops need a literal "
              f"({100*lit_ops/len(ops):.1f}%)")
        for fam_name, fmts in families.items():
            res = fast_pack(fam_name, fmts, ops, mix, 0.5, TEMP_ARCH_CAP)
            lit_bits = res.literal_words * SYLLABLE_BITS
            print(f"  {fam_name}: literal words={res.literal_words:5d} "
                  f"literal bits={lit_bits:7d} "
                  f"lit_share_of_total={100*lit_bits/res.total_bits:5.2f}% "
                  f"bpo={res.bpo:.2f}")


def print_evolvability(families):
    print("\n" + "=" * 78)
    print("6. EVOLVABILITY / FORMAT SPACE")
    print("=" * 78)
    for name, fmts in families.items():
        dm = decode_metrics(fmts)
        print(f"{name}: formats={dm['n_formats']}/{dm['format_space_codes']} used, "
              f"free_codes(4b)={dm['free_format_codes']}, "
              f"free_codes(6b fmt in same header)={64 - dm['n_formats']}, "
              f"ext384={dm['has_384']}, ext512={dm['has_512']}")
    print("\nopcode namespace budget (ASSUMPTION enumeration, see opcode_budget()):")
    b = opcode_budget()
    for k, v in b.items():
        if not k.startswith("opcode_space"):
            print(f"  {k:58s} {v:4d}")
    tot = b["TOTAL"]
    print(f"  -> used ~{tot}; 8-bit opcode headroom = {b['opcode_space_8bit']-tot}; "
          f"7-bit opcode headroom = {b['opcode_space_7bit']-tot}")


# ---------------------------------------------------------------------------
# T1: R3 free-length re-run (any N in 1..15) and format-space pressure
# ---------------------------------------------------------------------------
def make_oracle_pool(max_l: int = 4) -> List[Format]:
    """All canonical O^a D^b L^c compositions (a+b>=1, c<=max_l, N<=15)."""
    pool: List[Format] = []
    seen = set()
    for N in range(1, MAX_PAYLOAD_SLOTS + 1):
        for c in range(0, min(max_l, N) + 1):
            for a in range(0, N - c + 1):
                b = N - c - a
                if a + b == 0:
                    continue
                key = (a, b, c)
                if key in seen:
                    continue
                seen.add(key)
                pool.append(_r3_format(tuple("O" * a + "D" * b + "L" * c)))
    return pool


def print_r3_t1(families_r3, args):
    print("\n" + "=" * 78)
    print("7. T1 R3 FREE-LENGTH RE-RUN (any payload N=1..15 legal)")
    print("=" * 78)
    base = make_families()
    for fam_name, fmts in families_r3.items():
        dm = decode_metrics(fmts)
        added = len(fmts) - len(base[fam_name])
        print(f"\n{fam_name}: {len(fmts)} formats ({added} added for newly-legal N); "
              f"6-bit fmt codes used {len(fmts)}/64, free {64-len(fmts)}")
        for f in fmts:
            print(f"   {f.name:22s} size={f.size_bits:3d}b "
                  f"payload={f.payload_slots:2d} slots={''.join(f.slots)}")
        print(f"   decode: format_lookup_levels={dm['format_lookup_levels']} "
              f"max_slot_kinds={dm['max_slot_kinds']} "
              f"slot_field_mux_levels={dm['slot_field_mux_levels']} "
              f"parallel_decode={dm['parallel_decode']}")

    print("\nR3 density before (strict V0-E catalogs) -> after (R3 extension):")
    p_values = [0.0, 0.25, 0.5, 0.75, 1.0]
    for mix in MIXES:
        print(f"\n--- mix: {mix} ---")
        print("family  p_dup  bpo_before pad_before%  bpo_after pad_after%  dpx_after%  litw_after")
        for fam_name in ("F1", "F2", "F3"):
            for p in p_values:
                ops = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP)
                rb = fast_pack(fam_name, base[fam_name], ops, mix, p, TEMP_ARCH_CAP)
                ra = fast_pack(fam_name, families_r3[fam_name], ops, mix, p, TEMP_ARCH_CAP)
                print(f"{fam_name:6s} {p:5.2f}  {rb.bpo:8.2f} "
                      f"{100*rb.padding_bits/rb.total_bits:8.2f}  "
                      f"{ra.bpo:8.2f} {100*ra.padding_bits/ra.total_bits:8.2f}  "
                      f"{100*ra.duplex_fraction:9.1f}  {ra.literal_words:8d}")


def print_r3_pressure(args):
    print("\n--- T1(b) FORMAT-SPACE PRESSURE ON THE 6-BIT FIELD (64 codes) ---")
    pool = make_oracle_pool(4)
    cal_n = min(args.n, 2000)
    cal = [gen_ops(mix, cal_n, args.seed, p, TEMP_ARCH_CAP)
           for mix in MIXES for p in (0.0, 0.5, 1.0)]
    hist: Counter = Counter()
    for ops in cal:
        res = fast_pack("ORACLE", pool, ops, "cal", 0.5, TEMP_ARCH_CAP)
        hist.update(res.format_hist)
    byname = {f.name: f for f in pool}
    ranked = [byname[n] for n in sorted(hist, key=lambda n: (-hist[n], n))]
    max_l_dist = Counter(f.payload_slots - f.slots.count("L") for f in pool)
    print(f"oracle pool: {len(pool)} canonical compositions (max {max_l_dist}) "
          f"with L<=4 and N<=15")
    print(f"distinct formats actually used across calibration workloads: {len(ranked)}"
          f"  (>{64} = cannot fit even the full 6-bit field)")
    bench = [(mix, p, gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP))
             for mix in MIXES for p in (0.0, 0.25, 0.5, 0.75, 1.0)]
    print("top-K formats ranked by calibration bundle count; evaluated on full grid:")
    print("   K  6b_free  avg_bpo  avg_pad%  max_bpo  min_bpo")
    for K in (16, 32, 48, 64):
        cat = ranked[:K]
        tot_bits = 0
        tot_pad = 0
        bpos = []
        for mix, p, ops in bench:
            r = fast_pack("ORACLE", cat, ops, mix, p, TEMP_ARCH_CAP)
            tot_bits += r.total_bits
            tot_pad += r.padding_bits
            bpos.append(r.bpo)
        print(f"  {K:3d}  {64-K:6d}  {tot_bits/(len(bench)*args.n):8.2f}  "
              f"{100*tot_pad/tot_bits:8.2f}  {max(bpos):7.2f}  {min(bpos):7.2f}")


# ---------------------------------------------------------------------------
# T2: duplex capture-rate calibration + 16-register window variants
# ---------------------------------------------------------------------------
# Proxy evidence embedded as calibration constants (extraction method in the
# validation report appendix; these are external proxies, NOT NWISA compiler
# output).  All density numbers below are produced by the prototype itself.
RV_PROXY = {
    "test_elf": {
        "source": "19 compiled smart_run test ELFs (one per basename)",
        "reg_mentions": 104976,
        "shares": {"x0-7": 66.4, "x8-15": 26.8, "x16-23": 5.0, "x24-31": 1.8,
                   "x0-15": 93.2},
        "alu_rtype_all_in": {"x0-7": 46.2, "x8-15": 10.8, "x0-15": 74.1},
        "alu_all_reg_imm_small": {"W8_low": 8.7, "W16_low": 55.6},
    },
    "coremark_gcc": {
        "source": "coremark C compiled gcc -O2 -march=rv64gc (3 objects)",
        "instructions": 1616, "alu_rtype": 79, "reg_mentions": 2358,
        "shares": {"x0-7": 13.4, "x8-15": 61.0, "x0-15": 74.4,
                   "x8-23": 78.8, "x16-23": 17.8, "x24-31": 7.8},
        "alu_rtype_all_in": {"x0-7": 0.0, "x8-15": 17.7, "x0-15": 25.3,
                             "x8-23": 64.6},
        "alu_all_reg_imm_small": {"W8_high": 9.8, "W16_high": 29.4},
    },
    "test_asm": {
        "source": "24 tracked .s test sources under smart_run/tests/cases",
        "reg_mentions": 46569,
        "shares": {"x0-7": 32.9, "x8-15": 44.8, "x16-23": 18.4,
                   "x24-31": 3.9, "x0-15": 77.7},
        "alu_all_reg_in": {"W8_high": 40.4, "W16_high": 75.7},
    },
}


def print_duplex_layouts():
    print("\n" + "=" * 78)
    print("8. T2 DUPLEX CAPTURE-RATE CALIBRATION + 16-REGISTER WINDOW")
    print("=" * 78)
    print("Duplex half-syllable (16 bits) layout variants:")
    print("variant                              window  op_bits operand_bits flags "
          "op/variant_codes")
    for dl in DUP_LAYOUTS:
        print(f"  {dl.name:34s}  r0-{(1<<dl.window_bits)-1:<2d}   "
              f"{dl.opcode_bits:2d}      {dl.window_bits:2d}          "
              f"{dl.flag_bits:2d}     {dl.op_variant_codes:3d}")
    print("\nRV64 proxy evidence (NOT an NWISA compiler; approximation only):")
    for key, p in RV_PROXY.items():
        print(f"  [{key}] {p['source']}")
        if "shares" in p:
            print("    reg-mention shares: " +
                  ", ".join(f"{k}={v:.1f}%" for k, v in p["shares"].items()))
        for fld in ("alu_rtype_all_in", "alu_all_reg_imm_small", "alu_all_reg_in"):
            if fld in p:
                print(f"    {fld}: " +
                      ", ".join(f"{k}={v:.1f}%" for k, v in p[fld].items()))
    print("  interpretation: proxies are hand-written tests / RV64 ABI code, not")
    print("  an NWISA retargeted allocator.  They bound plausible p, they do not")
    print("  measure it; use the p-sensitivity table below as the deliverable.")


def print_t2_p_sensitivity(freeze_fmts, families_r3, args):
    p_values = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    for mix in MIXES:
        print(f"\n--- T2(c) p-sensitivity, mix={mix}, catalog=freeze candidate "
              f"({len(freeze_fmts)} formats) ---")
        print(" p    D8_bpo D8_dpx%  D16A_c1_bpo D16B_c1_bpo  D16A_c0.5_bpo "
              "D16A_c0.3_bpo")
        for p in p_values:
            ops8 = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP,
                           dup_window=8, dup_cover=1.0)
            r8 = fast_pack("D8", freeze_fmts, ops8, mix, p, TEMP_ARCH_CAP,
                           dup_window=8)
            ops16 = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP,
                            dup_window=16, dup_cover=1.0)
            r16 = fast_pack("D16", freeze_fmts, ops16, mix, p, TEMP_ARCH_CAP,
                            dup_window=16)
            ops16h = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP,
                             dup_window=16, dup_cover=0.5)
            r16h = fast_pack("D16h", freeze_fmts, ops16h, mix, p, TEMP_ARCH_CAP,
                             dup_window=16)
            ops16q = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP,
                             dup_window=16, dup_cover=0.3)
            r16q = fast_pack("D16q", freeze_fmts, ops16q, mix, p, TEMP_ARCH_CAP,
                             dup_window=16)
            print(f"{p:4.1f}  {r8.bpo:6.2f} {100*r8.duplex_fraction:6.1f}   "
                  f"{r16.bpo:10.2f} {r16.bpo:10.2f}  "
                  f"{r16h.bpo:11.2f} {r16q.bpo:12.2f}")
        print("  D16A and D16B have identical capacity (16 op/variant codes) and")
        print("  therefore identical density under this model; the split differs:")
        print("  D16A = 16 opcodes/no flags, D16B = 8 opcodes/1 flag bit.")
    # Compact F3-R3 reference curve (continuity with V0-E §7.3 p sensitivity)
    f3r3 = families_r3["F3"]
    for mix in MIXES:
        print(f"\n--- T2(c) reference p-sensitivity, mix={mix}, catalog=F3-R3 "
              f"({len(f3r3)} formats) ---")
        print(" p    D8_bpo D8_dpx%  D16_bpo D16_dpx%")
        for p in p_values:
            ops8 = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP,
                           dup_window=8, dup_cover=1.0)
            r8 = fast_pack("D8", f3r3, ops8, mix, p, TEMP_ARCH_CAP, dup_window=8)
            ops16 = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP,
                            dup_window=16, dup_cover=1.0)
            r16 = fast_pack("D16", f3r3, ops16, mix, p, TEMP_ARCH_CAP,
                            dup_window=16)
            print(f"{p:4.1f}  {r8.bpo:6.2f} {100*r8.duplex_fraction:6.1f}   "
                  f"{r16.bpo:6.2f} {100*r16.duplex_fraction:6.1f}")


# ---------------------------------------------------------------------------
# T3: small-immediate width 5-bit (0..31) vs 6-bit (0..63)
# ---------------------------------------------------------------------------
# Calibrated immediate-value profile (proxy, see validation report appendix).
# Among coremark numeric immediates: SHIFT 32..63 = 70.1%, general OTHER
# nonnegative 32..63 ~10%, MEM offset 32..63 ~0-5%.  Values are explicit
# assumptions used to transform synthetic ops; sensitivity is printed.
T3_PROFILE = {
    "shift_mid": 0.701,
    "other_mid": 0.10,
    "mem_mid": 0.05,
    "lit_mid": 0.05,
}


def _mid_value(i: int, j: int, seed: int) -> int:
    return 32 + ((i * 37 + j * 11 + seed * 13) % 32)


def make_t3_ops(mix: str, n: int, seed: int, p_duplex: float,
                shift_mid: float, other_mid: float, mem_mid: float,
                lit_mid: float, width6: bool) -> List[Op]:
    """Transform base synthetic ops: operands whose actual value is in 32..63
    stay SIMM under 6-bit, become 32-bit LIT under 5-bit (and vice versa for
    32-bit literals that actually hold a 32..63 value)."""
    base = gen_ops(mix, n, seed, p_duplex, TEMP_ARCH_CAP)
    out: List[Op] = []
    for i, op in enumerate(base):
        operands = [Operand(o.cls, o.idx) for o in op.operands]
        lit_bits, lit_value = op.lit_bits, op.lit_value
        for j, o in enumerate(operands):
            prob = 0.0
            if op.kind == "SHIFT" and o.cls == "SIMM":
                prob = shift_mid
            elif op.kind in ("ALU", "MOV") and o.cls == "SIMM":
                prob = other_mid
            elif op.kind in ("LOAD", "STORE") and o.cls == "SIMM":
                prob = mem_mid
            elif op.kind in ("LOAD", "STORE") and o.cls == "LIT" and lit_bits == 32:
                # existing 32-bit literal might actually be a 32..63 constant
                prob = lit_mid
            if prob <= 0.0:
                continue
            if _unit_hash(i, seed, salt=17 * j + 3) >= prob:
                continue
            mv = _mid_value(i, j, seed)
            if o.cls == "SIMM":
                if width6:
                    # 6-bit small immediate can carry the value inline
                    operands[j] = Operand("SIMM", mv)
                else:
                    # 5-bit cannot: needs a literal word, and the op is no
                    # longer duplex-capable
                    operands[j] = Operand("LIT", 0)
                    lit_bits = max(lit_bits, 32)
                    lit_value = mv
            elif o.cls == "LIT" and lit_bits == 32:
                if width6:
                    operands[j] = Operand("SIMM", mv)
                    lit_bits = 0
                    lit_value = None
        out.append(Op(op.kind, operands, lit_bits, lit_value))
    return out


def print_t3(freeze_fmts, args):
    print("\n" + "=" * 78)
    print("9. T3 SMALL-IMMEDIATE WIDTH: 5-BIT (0-31) vs 6-BIT (0-63)")
    print("=" * 78)
    print("Scheme A code-space comparison:")
    for scheme in (SchemeA(), SchemeA6()):
        cs = scheme.code_space(TEMP_ARCH_CAP)
        used = cs["GPR"] + cs["FPR"] + cs["TEMP_used"] + cs["PRED"] \
            + cs["SIMM"] + cs["LIT"]
        print(f"  {scheme.name}")
        print(f"    GPR={cs['GPR']} FPR={cs['FPR']} TEMP={cs['TEMP']} "
              f"PRED={cs['PRED']} SIMM={cs['SIMM']} LIT={cs['LIT']} "
              f"total_assigned={used}/256 spare={256-used}")
    print("  cost of 6-bit SIMM: LIT-ref relocated to 16 spare cat10 codes")
    print("  (0..15 index covers architectural max 15 payload slots); loses the")
    print("  ~40-code future operand-category reserve; cat10 decode gains 1 sub-bit.")
    print(f"\nproxy immediate profile (assumption): {T3_PROFILE}")
    grid = [(0.0, 0.0, 0.0, 0.0), (0.5, 0.0, 0.0, 0.0),
            (T3_PROFILE["shift_mid"], 0.0, 0.0, 0.0),
            (T3_PROFILE["shift_mid"], T3_PROFILE["other_mid"],
             T3_PROFILE["mem_mid"], T3_PROFILE["lit_mid"])]
    labels = ["no mid values", "shift=50%", "shift=proxy70%",
              "full proxy profile"]
    for mix in MIXES:
        print(f"\n--- mix: {mix} (p_dup=0.5, temp=16, freeze catalog) ---")
        print("scenario                 bpo5   bpo6   delta   litw5  litw6 "
              "lit_share5% lit_share6% dpx5% dpx6%")
        for (fs, fo, fm, fl), label in zip(grid, labels):
            o5 = make_t3_ops(mix, args.n, args.seed, 0.5, fs, fo, fm, fl, False)
            o6 = make_t3_ops(mix, args.n, args.seed, 0.5, fs, fo, fm, fl, True)
            r5 = fast_pack("A5", freeze_fmts, o5, mix, 0.5, TEMP_ARCH_CAP,
                           operand_scheme=SchemeA())
            r6 = fast_pack("A6", freeze_fmts, o6, mix, 0.5, TEMP_ARCH_CAP,
                           operand_scheme=SchemeA6())
            ls5 = 100 * r5.literal_words * SYLLABLE_BITS / r5.total_bits
            ls6 = 100 * r6.literal_words * SYLLABLE_BITS / r6.total_bits
            print(f"{label:24s} {r5.bpo:6.2f} {r6.bpo:6.2f} {r5.bpo-r6.bpo:+6.2f}  "
                  f"{r5.literal_words:5d}  {r6.literal_words:5d} "
                  f"{ls5:10.2f} {ls6:10.2f} "
                  f"{100*r5.duplex_fraction:4.1f} {100*r6.duplex_fraction:4.1f}")


# ---------------------------------------------------------------------------
# T4: freeze-candidate catalog + header/opcode assignment
# ---------------------------------------------------------------------------
# The freeze catalog is a density/coverage curated 16-layout catalog (see the
# validation report T4 for selection rationale).  Each entry is (nO, nD, nL)
# in canonical O^a D^b L^c order; L slots are always trailing.
FREEZE_SPEC: List[Tuple[int, int, int]] = [
    (1, 0, 0),    # fmt 0: 64b  O
    (0, 1, 0),    # fmt 1: 64b  D
    (1, 0, 1),    # fmt 2: 96b  OL (R3 free length)
    (3, 0, 0),    # fmt 3: 128b OOO
    (0, 3, 0),    # fmt 4: 128b DDD
    (1, 1, 1),    # fmt 5: 128b ODL
    (1, 0, 2),    # fmt 6: 128b OLL (64-bit literal)
    (4, 0, 3),    # fmt 7: 256b O4L3
    (10, 1, 4),   # fmt 8: 512b O10 D1 L4
    (10, 0, 4),   # fmt 9: 480b O10 L4
    (7, 3, 2),    # fmt 10: 416b O7 D3 L2
    (10, 0, 3),   # fmt 11: 448b O10 L3
    (13, 0, 1),   # fmt 12: 480b O13 L1
    (7, 3, 1),    # fmt 13: 384b O7 D3 L (typical 384 class)
    (12, 0, 3),   # fmt 14: 512b O12 L3
    (13, 0, 0),   # fmt 15: 448b O13 (no-L pure O)
]
FREEZE_SLOTS: List[Tuple[str, ...]] = [
    tuple("O" * a + "D" * b + "L" * c) for (a, b, c) in FREEZE_SPEC
]


def make_freeze_catalog() -> List[Format]:
    formats = [_r3_format(s) for s in FREEZE_SLOTS]
    for f in formats:
        f.validate()
    return formats


def print_t4(freeze_fmts, families_r3, args):
    print("\n" + "=" * 78)
    print("10. T4 v1.0 FREEZE-CANDIDATE CATALOG (6-bit fmt, free N)")
    print("=" * 78)
    dm = decode_metrics(freeze_fmts)
    print(f"formats={len(freeze_fmts)}/64 (6-bit fmt), free codes={64-len(freeze_fmts)}; "
          f"lookup_levels={dm['format_lookup_levels']} "
          f"max_slot_kinds={dm['max_slot_kinds']} "
          f"slot_mux_levels={dm['slot_field_mux_levels']} "
          f"parallel_decode={dm['parallel_decode']}")
    print("fmt  name                   size  payload slot sequence (bit offsets "
          "from 32b header)")
    for idx, f in enumerate(freeze_fmts):
        positions = " ".join(f"{s}{32+32*i}" for i, s in enumerate(f.slots))
        print(f"{idx:2d}   {f.name:22s} {f.size_bits:4d}b {f.payload_slots:2d}   "
              f"{positions}")
    print("\nheader bit assignment (32b): ")
    print("  [5:0] fmt (6b, 64 codes) | [20:6] grp_mask (15b) | [31:21] reserved (11b)")
    print("D syllable (D8 baseline): 2 x 16b = each [opcode4|A3|B3|C3|flags3]")
    print("O syllable : [31:24] opcode8 [23:16] opA8 [15:8] opB8 [7:0] opC8")
    print("L syllable : [31:0] literal word (32-bit=1 slot, 64-bit=2 trailing slots)")
    b = opcode_budget()
    print(f"\nopcode space sketch: used ~{b['TOTAL']}/256, free "
          f"{256-b['TOTAL']} codes (ranges in validation report sec T4)")
    print("density of freeze catalog across mixes/p:")
    print("mix        p    bpo   pad%   dpx%   litw")
    for mix in MIXES:
        for p in (0.0, 0.25, 0.5, 0.75, 1.0):
            ops = gen_ops(mix, args.n, args.seed, p, TEMP_ARCH_CAP)
            r = fast_pack("FREEZE", freeze_fmts, ops, mix, p, TEMP_ARCH_CAP)
            print(f"{mix:10s} {p:4.2f} {r.bpo:6.2f} "
                  f"{100*r.padding_bits/r.total_bits:5.1f} "
                  f"{100*r.duplex_fraction:5.1f} {r.literal_words:6d}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=4000,
                    help="operations per synthetic mix (default 4000)")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--window", type=int, default=64,
                    help="scheduling window (ops considered per bundle)")
    args = ap.parse_args()

    families = make_families()
    families_r3 = make_families_r3()
    freeze_fmts = make_freeze_catalog()
    print("NWISA encoding design-space prototype")
    print(f"header={HEADER_BITS}b (legacy fmt={FMT_BITS}b, grp_mask={GRP_MASK_BITS}b, "
          f"reserved={RESERVED_BITS}b); 6-bit fmt reserved={RESERVED_BITS_6FMT}b; "
          f"syllable={SYLLABLE_BITS}b")
    print(f"legacy strict bundle sizes={ALLOWED_BUNDLE_BITS}; "
          f"legacy payload slots={ALLOWED_PAYLOAD_SLOTS}; "
          f"R3 free payload slots=1..{MAX_PAYLOAD_SLOTS}")
    print(f"n={args.n}, seed={args.seed}, scheduling_window={args.window}")

    print_family_catalog(families)
    print_density_matrix(families, args)
    print_temp_sweep(families, args)
    print_b2(args)
    print_b3(families, args)
    print_evolvability(families)
    print_r3_t1(families_r3, args)
    print_r3_pressure(args)
    print_duplex_layouts()
    print_t2_p_sensitivity(freeze_fmts, families_r3, args)
    print_t3(freeze_fmts, args)
    print_t4(freeze_fmts, families_r3, args)


if __name__ == "__main__":
    main()
