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
FMT_BITS = 4                       # 4-bit format number (0..15)
GRP_MASK_BITS = 15                 # up to 15 payload slots (512-bit bundle)
RESERVED_BITS = HEADER_BITS - FMT_BITS - GRP_MASK_BITS   # 13 reserved bits

# Frozen register file counts (nwisa.md v0.3 sec 15):
GPR_COUNT = 64
FPR_COUNT = 64
PRED_COUNT = 32
TEMP_ARCH_CAP = 16                 # A2 freeze: @0..@15 architectural cap
TEMP_COMPILER_TARGET = 8           # v0.3 sec 14: compiler targets <= 8 active
SMALL_IMM_VALUES = 32              # 0..31 free-encoded in operand byte

# Allowed bundle total sizes in bits (frozen constraints).
ALLOWED_BUNDLE_BITS = (64, 128, 256, 384, 512)
ALLOWED_PAYLOAD_SLOTS = tuple(b // SYLLABLE_BITS - 1 for b in ALLOWED_BUNDLE_BITS)
# = (1, 3, 7, 11, 15)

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

    def temps(self) -> int:
        return sum(1 for o in self.operands if o.cls == "TEMP")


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

    def validate(self) -> None:
        assert self.size_bits in ALLOWED_BUNDLE_BITS, (
            f"{self.name}: size {self.size_bits} not in {ALLOWED_BUNDLE_BITS}")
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
                 lit_prob: float, lit_bits: Optional[int] = None):
    """Return (Operand, lit_bits, lit_value)."""
    if kind_cls == "GPR":
        return Operand("GPR", rng.randrange(8 if low else GPR_COUNT)), 0, None
    if kind_cls == "SIMM":
        return Operand("SIMM", rng.randrange(8 if low else SMALL_IMM_VALUES)), 0, None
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
            temp_prob: float, temp2_prob: float, temp_limit: int) -> Op:
    low = (kind in DUP_KINDS) and (rng.random() < p_duplex)
    operands: List[Operand] = []
    lit_bits, lit_value = 0, None

    def reg():
        return make_operand("GPR", rng, low, 0.0)

    def simm():
        return make_operand("SIMM", rng, low, 0.0)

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


def gen_ops(mix_name: str, n: int, seed: int, p_duplex: float,
            temp_limit: int, temp_prob: float = 0.25,
            temp2_prob: float = 0.05) -> List[Op]:
    rng = random.Random(seed)
    weights = MIXES[mix_name]
    kinds = list(weights)
    probs = [weights[k] for k in kinds]
    return [make_op(rng.choices(kinds, probs)[0], rng, p_duplex,
                    temp_prob, temp2_prob, temp_limit)
            for _ in range(n)]


# ---------------------------------------------------------------------------
# Duplex eligibility + literal helpers
# ---------------------------------------------------------------------------
def duplex_eligible(op: Op) -> bool:
    if op.kind not in DUP_KINDS:
        return False
    if op.lit_bits:
        return False
    if len(op.operands) > 3:
        return False
    for o in op.operands:
        if o.cls == "GPR" and o.idx < 8:
            continue
        if o.cls == "SIMM" and o.idx < 8:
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


def _prefix_stats(prefix: List[Op]):
    must_O = 0
    can_D = 0
    temps = 0
    lit: Dict[int, int] = {}
    for op in prefix:
        temps += op.temps()
        if op.lit_bits:
            lit[op.lit_value] = max(lit.get(op.lit_value, 0), op.lit_bits)
        if duplex_eligible(op):
            can_D += 1
        else:
            must_O += 1
    return must_O, can_D, temps, lit


def simulate_prefix(fmt: Format, ops: List[Op], start: int,
                    temp_limit: int) -> SimResult:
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
        must_O, can_D, temps, lit = _prefix_stats(prefix)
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
            if duplex_eligible(op):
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
         window: int = 64, validate: bool = True) -> EncodeResult:
    # `window` is retained for API stability; the prefix packer is local by
    # construction (a bundle only ever consumes a contiguous prefix).
    _ = window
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
            sim = simulate_prefix(fmt, ops, start, temp_limit)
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
            for op in ops[start:start + sim.consumed]:
                for o in op.operands:
                    SchemeA().encode(o.cls, o.idx)
            assert fmt.size_bits in ALLOWED_BUNDLE_BITS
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
                res = pack(fam_name, fmts, ops, mix, p, TEMP_ARCH_CAP, args.window)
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
                res = pack(fam_name, fmts, ops, "ALU-heavy", 0.5, tlim, args.window)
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
        res = pack("F2", make_families()["F2"], ops, mix, 0.5,
                   TEMP_ARCH_CAP, args.window)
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
            res = pack(fam_name, fmts, ops, mix, 0.5, TEMP_ARCH_CAP, args.window)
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


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=4000,
                    help="operations per synthetic mix (default 4000)")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--window", type=int, default=64,
                    help="scheduling window (ops considered per bundle)")
    args = ap.parse_args()

    families = make_families()
    print("NWISA encoding design-space prototype")
    print(f"header={HEADER_BITS}b (fmt={FMT_BITS}b, grp_mask={GRP_MASK_BITS}b, "
          f"reserved={RESERVED_BITS}b); syllable={SYLLABLE_BITS}b")
    print(f"bundle sizes allowed={ALLOWED_BUNDLE_BITS}; "
          f"payload slots allowed={ALLOWED_PAYLOAD_SLOTS}")
    print(f"n={args.n}, seed={args.seed}, scheduling_window={args.window}")

    print_family_catalog(families)
    print_density_matrix(families, args)
    print_temp_sweep(families, args)
    print_b2(args)
    print_b3(families, args)
    print_evolvability(families)


if __name__ == "__main__":
    main()
