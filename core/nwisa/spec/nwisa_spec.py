#!/usr/bin/env python3
"""Machine-readable NWISA specification table (T0, single fact source).

Derived from doc/arch/nwisa.md v0.4.1 (semantic freeze):
  * §16.4 normative operation semantics table
  * §12.1 predicate model, §12.2 explicit carry equations
  * §14 temp window, §15 register counts
  * §16.1 control flow, §16.2/§16.3 operand/size conventions
  * §11.2 atomic operations, §13 exception/trap model

The assembler frontend/checker and the sequential reference simulator consume
this table; no tool hard-codes an independent copy of the operation set.

Python 3 standard library only.  Running this file executes a self-check that
verifies internal consistency of the table and exits 0 on success.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Frozen version / architecture-wide constants (§14, §15, §12)
# ---------------------------------------------------------------------------
SPEC_VERSION = "nwisa-v0.4.3-semantic-freeze"
SPEC_DOC = "doc/arch/nwisa.md"
DESIGN_DOC = "doc/arch/nwisa/toolchain-design.md"

GPR_COUNT = 64
PRED_COUNT = 32
TEMP_WINDOW = 16          # W = 16 (@0..@15), §14 / §3.2 A2
FPR_COUNT = 64            # numbering space reserved (§15), not used by v1 tools

ZERO_REG = 0              # r0 hard-wired zero (§15, §16.4 note)
TRUE_PRED = 0             # p0 hard-wired true, read-only (§12.1)
LINK_REG = 31             # call/ret link anchor (candidate per §16.1 / toolchain §1.2)

CMP_PAIR_DST_EVEN_MIN = 2
CMP_PAIR_DST_EVEN_MAX = 30
CMP_PAIR_COUNT = 15       # p2/p3 .. p30/p31 (§15)

# Size suffixes and their bit widths.  `u` variants are zero-extending loads.
SIZE_BITS = {
    "b": 8, "bu": 8,
    "h": 16, "hu": 16,
    "w": 32, "wu": 32,
    "d": 64,
}
# Result/data width of register ALU ops for a size suffix.
REG_SIZE_BITS = {"w": 32, "d": 64}

# ---------------------------------------------------------------------------
# Operand kinds (Bundle IR concrete kinds; §1.3.1 + PRED_DST from v0.2)
# ---------------------------------------------------------------------------
KIND_ARCH_REG = "ARCH_REG"
KIND_PRED_REG = "PRED_REG"
KIND_PRED_DST = "PRED_DST"
KIND_LOCAL_TEMP = "LOCAL_TEMP"
KIND_IMM = "IMM"
KIND_LABEL = "LABEL"
KIND_MEM = "MEM"

OPERAND_KINDS = (
    KIND_ARCH_REG,
    KIND_PRED_REG,
    KIND_PRED_DST,
    KIND_LOCAL_TEMP,
    KIND_IMM,
    KIND_LABEL,
    KIND_MEM,
)

# Access values in operand signatures.
ACCESS_R = "r"
ACCESS_W = "w"
ACCESS_RW = "rw"

# ---------------------------------------------------------------------------
# Extensions (v1 scope: Base + P + basic D; §5, toolchain scope constraint)
# ---------------------------------------------------------------------------
SUPPORTED_EXTENSIONS = ("base", "p", "d")
ALL_KNOWN_EXTENSIONS = ("base", "p", "f", "l", "d", "s", "v", "m", "a", "h")

# Guard whitepaper (§12.1): integer ALU + move, with pseudo neg inheriting its
# expansion (sub) per toolchain §1.2.  sel/memory/atomic/system/cmp/carry are
# excluded; control flow guard is a separate mechanism (jmp/call).
GUARD_WHITELIST = (
    "add", "sub", "and", "or", "xor", "not", "sll", "srl", "sra",
    "mov", "neg",
)

# Suffix modifiers (§11.1, §11.2, §11.3, §16.4).
SUFFIX_BE = "be"
SUFFIX_AQ = "aq"
SUFFIX_RL = "rl"
SUFFIX_SO = "so"
SUFFIX_MODIFIERS = (SUFFIX_BE, SUFFIX_AQ, SUFFIX_RL, SUFFIX_SO)
ORDERING_MODIFIERS = (SUFFIX_AQ, SUFFIX_RL, SUFFIX_SO)

# Comparison conditions (§12.1, §16.4 M-3).
CMP_CONDS = (
    "eq", "ne",
    "lt", "le", "gt", "ge",
    "ltu", "leu", "gtu", "geu",
)

# AMO sub-operations (§11.2, §16.4).
AMO_OPS = (
    "swap", "add", "and", "or", "xor",
    "min", "max", "minu", "maxu",
)

# Semantics keys recognized by the simulator execute.py dispatch table.
SEMANTICS_KEYS = (
    "add", "sub", "and", "or", "xor", "not",
    "sll", "srl", "sra",
    "mul", "mulh", "mulhu", "mulhsu",
    "div", "divu", "rem", "remu",
    "add_c", "adc", "sub_c", "sbc",
    "cmp", "pand", "por", "pxor", "pnot", "pmov", "sel",
    "ld", "st", "ldx", "stx",
    "lr", "sc", "amo",
    "jmp", "call", "ret",
    "syscall", "ebreak", "fence", "ifence", "nop", "li",
)

# micro-ISA op_class hints: names mirror core/generator/uisa_spec.py OP_CLASS.
OP_CLASS_HINTS = (
    "INT_ALU", "INT_SHIFT", "INT_MUL", "INT_DIV", "BITFIELD", "CMP_TEST",
    "SEL_CMOV", "LEA_AGU", "LOAD", "STORE_ADDR", "STORE_DATA", "ATOMIC",
    "BRANCH", "BARRIER", "SYSTEM", "FP", "VECTOR", "PRED_OP", "ILLEGAL",
)

# ---------------------------------------------------------------------------
# Legality rule parameters / whitelists (shared by checker + runtime legality)
# ---------------------------------------------------------------------------
CONTROL_FLOW_MNEMONICS = ("jmp", "call", "ret")
TRAP_MNEMONICS = ("syscall", "ebreak")

LEGALITY = {
    "zero_reg": ZERO_REG,
    "true_pred": TRUE_PRED,
    "temp_window": TEMP_WINDOW,
    "link_reg": LINK_REG,
    "gpr_count": GPR_COUNT,
    "pred_count": PRED_COUNT,
    "cmp_pair_dst_even_min": CMP_PAIR_DST_EVEN_MIN,
    "cmp_pair_dst_even_max": CMP_PAIR_DST_EVEN_MAX,
    "cmp_pair_is_even": True,
    "pred_dst_single_min": 1,
    "pred_dst_single_max": PRED_COUNT - 1,
    "guard_whitelist": GUARD_WHITELIST,
    "control_flow_mnemonics": CONTROL_FLOW_MNEMONICS,
    "trap_mnemonics": TRAP_MNEMONICS,
    "suffix_modifiers": SUFFIX_MODIFIERS,
    "ordering_modifiers": ORDERING_MODIFIERS,
    "imm12_min": -2048,
    "imm12_max": 2047,
    "signed32_min": -(1 << 31),
    "signed32_max": (1 << 31) - 1,
    "imm64_min": -(1 << 63),
    "imm64_max": (1 << 64) - 1,
}

# ---------------------------------------------------------------------------
# Error code registry (stable codes, §1.3.2)
# ---------------------------------------------------------------------------
ERROR_CODES = {
    # parser / syntax / structure
    "E_SYNTAX": "Malformed source syntax (token/operand layout).",
    "E_MNEMONIC": "Unknown mnemonic, condition code or operation token.",
    "E_SUFFIX_INVALID": "Size suffix missing/forbidden or modifier suffix illegal.",
    "E_STRUCTURE": "Bundle/group/label/directive structural violation.",
    "E_ISA_INVALID": "Malformed or unsupported .isa extension declaration.",
    "E_LABEL_DUPLICATE": "Duplicate top-level label.",
    "E_HINT_INVALID": "Malformed or out-of-range resource class hint.",
    # operand / extension checks
    "E_EXT_NOT_ENABLED": "Operation or operand class not enabled by .isa set.",
    "E_OPERAND_SIGNATURE": "Wrong operand count/kind/addressing form.",
    "E_OPERAND_RANGE": "Register/temp index outside architectural range.",
    "E_IMM_RANGE": "Immediate outside architectural width/range.",
    # frozen predicate / guard rules
    "E_PRED_ILLEGAL_DEST": "Illegal predicate destination (p0, odd cmp pair, etc.).",
    "E_GUARD_NOT_ALLOWED": "Guard prefix on an operation outside the whitelist.",
    # R6 strict same-group dependency legality
    "E_DEP_RAW_SAME_GROUP": "Program-order write-before-read of same reg in group.",
    "E_DEP_WAW_SAME_GROUP": "Two writes to same architectural reg in same group.",
    # temp window rules (§14)
    "E_TEMP_OUT_OF_SCOPE": "Temp @n referenced across .end or from prior bundle.",
    "E_TEMP_UNDEFINED": "Temp @n read before its definition.",
    "E_TEMP_REWRITE": "Temp @n defined more than once in a bundle.",
    "E_TEMP_INDEX": "Temp @n index outside 0..W-1.",
    "E_TEMP_IN_PRED": "Temp @n used where a predicate is required.",
    # control flow / trap placement (§16.1, §13.7)
    "E_CF_PLACEMENT": "Control-flow/trap placement or multiplicity violation.",
    # format catalog capacity
    "E_FORMAT_NO_FIT": "No FormatCatalog format can contain this bundle.",
}

# Rule table metadata (rule id -> stable error code).  The checker dispatches
# by rule id; the simulator's runtime legality check reuses the same rules.
CHECK_RULES = (
    ("structure", "E_STRUCTURE"),
    ("extension_gating", "E_EXT_NOT_ENABLED"),
    ("operand_signature", "E_OPERAND_SIGNATURE"),
    ("operand_range", "E_OPERAND_RANGE"),
    ("immediate_range", "E_IMM_RANGE"),
    ("predicate_dest", "E_PRED_ILLEGAL_DEST"),
    ("guard_whitelist", "E_GUARD_NOT_ALLOWED"),
    ("dep_raw_same_group", "E_DEP_RAW_SAME_GROUP"),
    ("dep_waw_same_group", "E_DEP_WAW_SAME_GROUP"),
    ("temp_scope", "E_TEMP_OUT_OF_SCOPE"),
    ("temp_define_use", "E_TEMP_UNDEFINED"),
    ("temp_write_once", "E_TEMP_REWRITE"),
    ("temp_index", "E_TEMP_INDEX"),
    ("temp_in_pred", "E_TEMP_IN_PRED"),
    ("control_flow_placement", "E_CF_PLACEMENT"),
    ("format_fit", "E_FORMAT_NO_FIT"),
    ("hint_range", "E_HINT_INVALID"),
)

# ---------------------------------------------------------------------------
# Operand signature helpers
# ---------------------------------------------------------------------------
KINDS_DST = (KIND_ARCH_REG, KIND_LOCAL_TEMP)
KINDS_SRC = (KIND_ARCH_REG, KIND_LOCAL_TEMP, KIND_IMM, KIND_LABEL)
KINDS_DATA = (KIND_ARCH_REG, KIND_LOCAL_TEMP)      # AMO/SC store data: reg only
KINDS_PRED_SRC = (KIND_PRED_REG,)
KINDS_PRED_DST = (KIND_PRED_DST,)
KINDS_MEM = (KIND_MEM,)
KINDS_IMM = (KIND_IMM, KIND_LABEL)


def _opnd(name, kinds, access, pair=False, addr_modes=(), imm_bits=None):
    return {
        "name": name,
        "kinds": tuple(kinds),
        "access": access,
        "pair": bool(pair),
        "addr_modes": tuple(addr_modes),
        "imm_bits": imm_bits,
    }


def _gpr_dst(name="rd"):
    return _opnd(name, KINDS_DST, ACCESS_W)


def _gpr_src(name):
    return _opnd(name, KINDS_SRC, ACCESS_R)


def _pred_src(name):
    return _opnd(name, KINDS_PRED_SRC, ACCESS_R)


def _pred_dst_single(name="pd"):
    return _opnd(name, KINDS_PRED_DST, ACCESS_W)


def _pred_dst_pair(name="pd"):
    return _opnd(name, KINDS_PRED_DST, ACCESS_W, pair=True)


def _mem(name, modes, access, bits):
    return _opnd(name, KINDS_MEM, access, addr_modes=modes, imm_bits=12)


def _op(mnemonic, ext, operands, semantics, op_class, *,
        sizes=(), default_size=None, conds=(), guard_allowed=False,
        modifiers=(), is_cf=False, is_trap=False, trap_kind=None,
        align_required=False, implicit_reads=(), implicit_writes=(),
        pseudo=None, amo_op=None, function_hint=None):
    return {
        "mnemonic": mnemonic,
        "ext": ext,
        "operands": tuple(operands),
        "sizes": tuple(sizes),
        "default_size": default_size,
        "conds": tuple(conds),
        "guard_allowed": bool(guard_allowed),
        "modifiers": tuple(modifiers),
        "semantics": semantics,
        "op_class": op_class,
        "function_hint": function_hint,
        "is_cf": bool(is_cf),
        "is_trap": bool(is_trap),
        "trap_kind": trap_kind,
        "align_required": bool(align_required),
        "implicit_reads": tuple(implicit_reads),
        "implicit_writes": tuple(implicit_writes),
        "pseudo": pseudo,
        "amo_op": amo_op,
    }


# ---------------------------------------------------------------------------
# Operation table — mirror of nwisa.md v0.4.1 §16.4 + §12 + §14
# ---------------------------------------------------------------------------
OPS = []


def _add(*args, **kwargs):
    OPS.append(_op(*args, **kwargs))


# --- Base integer ALU / shifts (guardable, §16.4, §12.1) ---
_ALU = dict(sizes=("w", "d"), default_size="d", guard_allowed=True)
for _m, _sem in (("add", "add"), ("sub", "sub"),
                 ("and", "and"), ("or", "or"), ("xor", "xor")):
    _add(_m, "base",
         [_gpr_dst(), _gpr_src("ra"), _gpr_src("rb")],
         _sem, "INT_ALU", **_ALU)

_add("not", "base", [_gpr_dst(), _gpr_src("ra")],
     "not", "INT_ALU", **_ALU)

for _m, _sem in (("sll", "sll"), ("srl", "srl"), ("sra", "sra")):
    _add(_m, "base",
         [_gpr_dst(), _gpr_src("ra"), _gpr_src("rb")],
         _sem, "INT_SHIFT", **_ALU)

# Pseudo ops (§16.4): parser expands neg->sub, mov->or; not independent opcode.
_add("neg", "base", [_gpr_dst(), _gpr_src("ra")],
     "sub", "INT_ALU", sizes=("w", "d"), default_size="d",
     guard_allowed=True, pseudo="neg_to_sub")
_add("mov", "base", [_gpr_dst(), _gpr_src("ra")],
     "or", "INT_ALU", sizes=("w", "d"), default_size="d",
     guard_allowed=True, pseudo="mov_to_or")

# --- Multiply / divide (§16.4, §16.2-3..5) ---
_add("mul", "base",
     [_gpr_dst(), _gpr_src("ra"), _gpr_src("rb")],
     "mul", "INT_MUL", sizes=("w", "d"), default_size="d")
for _m in ("mulh", "mulhu", "mulhsu"):
    _add(_m, "base",
         [_gpr_dst(), _gpr_src("ra"), _gpr_src("rb")],
         _m, "INT_MUL", sizes=("d",), default_size="d")
for _m in ("div", "divu", "rem", "remu"):
    _add(_m, "base",
         [_gpr_dst(), _gpr_src("ra"), _gpr_src("rb")],
         _m, "INT_DIV", sizes=("w", "d"), default_size="d")

# --- Explicit carry chain (§12.2, 64-bit only, cout p1-p31, cin p0 legal) ---
_add("add.c", "base",
     [_gpr_dst(), _pred_dst_single("cout"), _gpr_src("ra"), _gpr_src("rb")],
     "add_c", "INT_ALU")
_add("adc", "base",
     [_gpr_dst(), _pred_dst_single("cout"), _gpr_src("ra"), _gpr_src("rb"),
      _pred_src("cin")],
     "adc", "INT_ALU")
_add("sub.c", "base",
     [_gpr_dst(), _pred_dst_single("cout"), _gpr_src("ra"), _gpr_src("rb")],
     "sub_c", "INT_ALU")
_add("sbc", "base",
     [_gpr_dst(), _pred_dst_single("cout"), _gpr_src("ra"), _gpr_src("rb"),
      _pred_src("cin")],
     "sbc", "INT_ALU")

# --- Predicate logic (§12.1 P extension; single target) ---
_add("pand", "p", [_pred_dst_single(), _pred_src("pa"), _pred_src("pb")],
     "pand", "PRED_OP", function_hint="PRED_OP")
_add("por", "p", [_pred_dst_single(), _pred_src("pa"), _pred_src("pb")],
     "por", "PRED_OP", function_hint="PRED_OP")
_add("pxor", "p", [_pred_dst_single(), _pred_src("pa"), _pred_src("pb")],
     "pxor", "PRED_OP", function_hint="PRED_OP")
_add("pnot", "p", [_pred_dst_single(), _pred_src("pa")],
     "pnot", "PRED_OP", function_hint="PRED_OP")
_add("pmov", "p", [_pred_dst_single(), _pred_src("pa")],
     "pmov", "PRED_OP", function_hint="PRED_OP")

# --- Compare writing complementary predicate pair (§12.1, §16.4 M-3) ---
_add("cmp", "p",
     [_pred_dst_pair("pd"), _gpr_src("ra"), _gpr_src("rb")],
     "cmp", "CMP_TEST", sizes=("w", "d"), default_size="d",
     conds=CMP_CONDS)

# --- Select (§12.1, §16.4; .d only, four operands, no guard) ---
_add("sel", "p",
     [_gpr_dst(), _pred_src("pq"), _gpr_src("ra"), _gpr_src("rb")],
     "sel", "SEL_CMOV", sizes=("d",), default_size="d",
     function_hint="CSEL")

# --- Loads / stores (§16.4 memory table, §16.2, §16.3) ---
_LD_SIZES = ("b", "bu", "h", "hu", "w", "wu", "d")
_ST_SIZES = ("b", "h", "w", "d")
_MEM_MODS = (SUFFIX_BE, SUFFIX_AQ, SUFFIX_RL, SUFFIX_SO)

_add("ld", "base",
     [_gpr_dst(), _mem("addr", ("base_imm",), ACCESS_R, None)],
     "ld", "LOAD", sizes=_LD_SIZES, modifiers=_MEM_MODS,
     function_hint="LD")
_add("st", "base",
     [_gpr_src("rt"), _mem("addr", ("base_imm",), ACCESS_W, None)],
     "st", "STORE_ADDR", sizes=_ST_SIZES, modifiers=_MEM_MODS,
     function_hint="ST")
_add("ldx", "base",
     [_gpr_dst(), _mem("addr", ("base_idx",), ACCESS_R, None)],
     "ldx", "LOAD", sizes=_LD_SIZES, modifiers=_MEM_MODS,
     function_hint="LD")
_add("stx", "base",
     [_gpr_src("rt"), _mem("addr", ("base_idx",), ACCESS_W, None)],
     "stx", "STORE_ADDR", sizes=_ST_SIZES, modifiers=_MEM_MODS,
     function_hint="ST")

# --- Atomics (§11.2, §16.4; must be aligned; .aq/.rl only, no .be) ---
_ATOM_SIZES = ("w", "d")
_ATOM_MODS = (SUFFIX_AQ, SUFFIX_RL)
_add("lr", "base",
     [_gpr_dst(), _mem("addr", ("base_only",), ACCESS_R, None)],
     "lr", "LOAD", sizes=_ATOM_SIZES, modifiers=_ATOM_MODS,
     align_required=True, function_hint="LD_EXCL")
_add("sc", "base",
     [_gpr_dst(), _opnd("rt", KINDS_DATA, ACCESS_R),
      _mem("addr", ("base_only",), ACCESS_RW, None)],
     "sc", "STORE_ADDR", sizes=_ATOM_SIZES, modifiers=_ATOM_MODS,
     align_required=True, function_hint="ST_EXCL")
for _aop in AMO_OPS:
    _add("amo" + _aop, "base",
         [_gpr_dst(), _opnd("rt", KINDS_DATA, ACCESS_R),
          _mem("addr", ("base_only",), ACCESS_RW, None)],
         "amo", "ATOMIC", sizes=_ATOM_SIZES, modifiers=_ATOM_MODS,
         align_required=True, amo_op=_aop, function_hint="AMO")

# --- Control flow (§16.1; at most one per bundle, last group) ---
_add("jmp", "base",
     [_opnd("target", (KIND_LABEL, KIND_IMM, KIND_ARCH_REG, KIND_LOCAL_TEMP),
            ACCESS_R)],
     "jmp", "BRANCH", guard_allowed=True, is_cf=True, function_hint="JMP")
_add("call", "base",
     [_opnd("target", (KIND_LABEL, KIND_IMM), ACCESS_R)],
     "call", "BRANCH", guard_allowed=True, is_cf=True,
     implicit_writes=((KIND_ARCH_REG, "r%d" % LINK_REG),),
     function_hint="CALL")
_add("ret", "base", [],
     "ret", "BRANCH", is_cf=True,
     implicit_reads=((KIND_ARCH_REG, "r%d" % LINK_REG),),
     function_hint="RET")

# --- System (§16.4, §11.1, §13.7) ---
_add("syscall", "base", [], "syscall", "SYSTEM",
     is_trap=True, trap_kind="SYSCALL", function_hint="ECALL")
_add("ebreak", "base", [], "ebreak", "SYSTEM",
     is_trap=True, trap_kind="EBREAK", function_hint="EBREAK")
_add("fence", "base", [], "fence", "BARRIER", function_hint="FENCE")
_add("ifence", "base", [], "ifence", "BARRIER", function_hint="FENCE_I")
_add("nop", "base", [], "nop", "INT_ALU", function_hint="ADD")

# --- Literal materialization pseudo (§16.3c, SG-15) ---
_add("li", "base",
     [_gpr_dst(), _opnd("imm", KINDS_IMM, ACCESS_R)],
     "li", "INT_ALU", function_hint="LI")

OP_BY_MNEMONIC = {}
for _e in OPS:
    if _e["mnemonic"] in OP_BY_MNEMONIC:
        raise AssertionError("duplicate mnemonic %r" % _e["mnemonic"])
    OP_BY_MNEMONIC[_e["mnemonic"]] = _e


# ---------------------------------------------------------------------------
# Mnemonic token splitting / resolution
# ---------------------------------------------------------------------------
class SpecError(Exception):
    def __init__(self, code, message):
        Exception.__init__(self, "%s: %s" % (code, message))
        self.code = code
        self.message = message


def canonical_mnemonic(entry, cond=None, size=None):
    parts = [entry["mnemonic"]]
    if cond:
        parts.append(cond)
    if size:
        parts.append(size)
    return ".".join(parts)


def split_token(token):
    """Parse an operation token like 'ld.w.be' or 'cmp.lt.d' into
    (entry, cond, size, suffixes_tuple).

    Raises SpecError with E_MNEMONIC / E_SUFFIX_INVALID / E_SYNTAX.
    """
    if not token:
        raise SpecError("E_MNEMONIC", "empty operation token")
    if token in OP_BY_MNEMONIC:
        entry = OP_BY_MNEMONIC[token]
        if entry["mnemonic"] == "cmp":
            raise SpecError("E_SYNTAX", "cmp requires condition suffix")
        if entry["sizes"] and entry["default_size"] is None:
            # e.g. bare 'ld'/'st'/'lr' without required size.
            raise SpecError("E_SUFFIX_INVALID",
                            "operation %r requires a size suffix" % token)
        return entry, None, entry["default_size"], ()

    segs = token.split(".")
    if len(segs) < 2:
        raise SpecError("E_MNEMONIC", "unknown operation %r" % token)
    base = segs[0]
    if base not in OP_BY_MNEMONIC:
        raise SpecError("E_MNEMONIC", "unknown operation %r" % token)
    entry = OP_BY_MNEMONIC[base]
    rest = list(segs[1:])

    if entry["mnemonic"] == "cmp":
        if not rest or rest[0] not in entry["conds"]:
            raise SpecError("E_MNEMONIC",
                            "unknown or missing comparison condition in %r" % token)
        cond = rest.pop(0)
        if rest:
            if rest[0] not in entry["sizes"]:
                raise SpecError("E_SUFFIX_INVALID",
                                "illegal cmp suffix in %r" % token)
            size = rest.pop(0)
        else:
            size = entry["default_size"]
        if rest:
            raise SpecError("E_SUFFIX_INVALID",
                            "unexpected suffix in %r" % token)
        return entry, cond, size, ()

    size = None
    seen_size = False
    seen_modifier = False
    suffixes = []
    seen_ordering = False
    for seg in rest:
        if seg in entry["sizes"] and not seen_size and not seen_modifier:
            size = seg
            seen_size = True
            continue
        if seg in entry["modifiers"]:
            if seg in suffixes:
                raise SpecError("E_SUFFIX_INVALID",
                                "duplicate modifier .%s" % seg)
            if seg in ORDERING_MODIFIERS:
                if seen_ordering:
                    raise SpecError("E_SUFFIX_INVALID",
                                    "multiple ordering modifiers in %r" % token)
                seen_ordering = True
            suffixes.append(seg)
            seen_modifier = True
            continue
        raise SpecError("E_SUFFIX_INVALID",
                        "illegal suffix .%s in %r" % (seg, token))

    if entry["sizes"] and size is None:
        if entry["default_size"] is not None and not modifiers_given(suffixes):
            size = entry["default_size"]
        elif entry["default_size"] is not None:
            size = entry["default_size"]
        else:
            raise SpecError("E_SUFFIX_INVALID",
                            "operation %r requires a size suffix" % token)

    if entry["sizes"] and size not in entry["sizes"]:
        raise SpecError("E_SUFFIX_INVALID", "size .%s not allowed" % size)
    if not entry["sizes"] and size is not None:
        raise SpecError("E_SUFFIX_INVALID",
                        "operation %r takes no size suffix" % token)
    return entry, None, size, tuple(suffixes)


def modifiers_given(suffixes):
    return bool(suffixes)


def resolve_mnemonic(canonical_token):
    """Resolve a canonical IR mnemonic (no modifier suffixes) to
    (entry, cond, size).  Raises SpecError on malformed token.
    """
    entry, cond, size, suffixes = split_token(canonical_token)
    if suffixes:
        raise SpecError("E_SYNTAX",
                        "canonical mnemonic %r must not carry modifiers"
                        % canonical_token)
    return entry, cond, size


def get_op(mnemonic):
    return OP_BY_MNEMONIC[mnemonic]


# ---------------------------------------------------------------------------
# Self-check
# ---------------------------------------------------------------------------
def _self_check():
    errs = []

    def chk(cond_, msg):
        if not cond_:
            errs.append(msg)

    # Every mnemonic unique (checked at import too); every operand kind known.
    for entry in OPS:
        mn = entry["mnemonic"]
        chk(mn in OP_BY_MNEMONIC, "mnemonic %s missing lookup" % mn)
        chk(entry["ext"] in SUPPORTED_EXTENSIONS,
            "%s: ext %r not in supported set" % (mn, entry["ext"]))
        chk(entry["semantics"] in SEMANTICS_KEYS,
            "%s: unknown semantics %r" % (mn, entry["semantics"]))
        chk(entry["op_class"] in OP_CLASS_HINTS,
            "%s: unknown op_class %r" % (mn, entry["op_class"]))
        for seg in entry["modifiers"]:
            chk(seg in SUFFIX_MODIFIERS,
                "%s: unknown modifier %r" % (mn, seg))
        chk(all(s in SIZE_BITS for s in entry["sizes"]),
            "%s: unknown size suffix" % mn)
        if entry["default_size"] is not None:
            chk(entry["default_size"] in entry["sizes"],
                "%s: default size not in sizes" % mn)
        if entry["sizes"] and entry["default_size"] is None:
            pass  # size explicitly required (memory/atomics)
        for cond in entry["conds"]:
            chk(cond in CMP_CONDS, "%s: unknown cond %r" % (mn, cond))
        if entry["mnemonic"] == "cmp":
            chk(tuple(entry["conds"]) == CMP_CONDS,
                "cmp conditions must equal frozen set")
        # guard whitelist consistency
        if entry["guard_allowed"]:
            chk(mn in GUARD_WHITELIST or entry["is_cf"],
                "%s: guard_allowed outside whitelist/CF" % mn)
        if mn in GUARD_WHITELIST and not entry["is_cf"]:
            chk(entry["guard_allowed"], "%s: whitelisted but not guardable" % mn)
        # operand kinds
        n_prdst = 0
        n_mem = 0
        for opnd in entry["operands"]:
            for k in opnd["kinds"]:
                chk(k in OPERAND_KINDS,
                    "%s.%s: kind %r not in enum" % (mn, opnd["name"], k))
            chk(opnd["access"] in (ACCESS_R, ACCESS_W, ACCESS_RW),
                "%s.%s: bad access" % (mn, opnd["name"]))
            if KIND_PRED_DST in opnd["kinds"]:
                n_prdst += 1
            if KIND_MEM in opnd["kinds"]:
                n_mem += 1
                chk(bool(opnd["addr_modes"]),
                    "%s: MEM operand lacks addr_modes" % mn)
                chk(opnd["imm_bits"] == 12,
                    "%s: MEM offset must be imm12" % mn)
        if entry["semantics"] == "cmp":
            chk(n_prdst == 1 and entry["operands"][0]["pair"],
                "cmp must write a complementary PRED_DST pair")
        elif n_prdst:
            chk(n_prdst == 1 and not entry["operands"][0]["pair"],
                "%s: PRED_DST must be single (not pair)" % mn)
        if entry["semantics"] in ("ld", "st", "ldx", "stx", "lr", "sc", "amo"):
            chk(n_mem == 1, "%s: memory op must have one MEM operand" % mn)
        if entry["semantics"] == "amo":
            chk(entry["amo_op"] in AMO_OPS, "%s: bad amo_op" % mn)
        if entry["semantics"] in ("lr", "sc", "amo"):
            chk(SUFFIX_BE not in entry["modifiers"],
                "%s: .be must not apply to atomics" % mn)
            chk(entry["align_required"], "%s: atomics must require alignment" % mn)
        if entry["is_cf"]:
            chk(entry["op_class"] == "BRANCH", "%s: CF must map BRANCH" % mn)
            chk(not entry["is_trap"], "%s: CF and trap mutually exclusive flag" % mn)
        if entry["is_trap"]:
            chk(entry["trap_kind"] in ("SYSCALL", "EBREAK"),
                "%s: bad trap_kind" % mn)
        chk(mn not in CONTROL_FLOW_MNEMONICS or entry["is_cf"],
            "%s: listed CF but not flagged" % mn)
        for k, v in entry["implicit_reads"] + entry["implicit_writes"]:
            chk(k in OPERAND_KINDS,
                "%s: implicit operand kind %r" % (mn, k))

    # Global frozen counts / parameters.
    chk(GPR_COUNT == 64, "GPR count must be 64")
    chk(PRED_COUNT == 32, "PRED count must be 32")
    chk(TEMP_WINDOW == 16, "temp window must be 16")
    chk(ZERO_REG == 0, "r0 constant must be 0")
    chk(TRUE_PRED == 0, "p0 constant must be 0")
    chk(LINK_REG == 31, "link register anchor must be r31")
    chk(CMP_PAIR_DST_EVEN_MIN == 2 and CMP_PAIR_DST_EVEN_MAX == 30,
        "cmp pair destination domain must be p2..p30")
    chk(CMP_PAIR_COUNT == CMP_PAIR_DST_EVEN_MAX // 2,
        "cmp pair count must be 15")
    chk(len(CMP_CONDS) == 10, "cmp must have 10 conditions")
    chk(len(AMO_OPS) == 9, "AMO family must have 9 operations")
    chk(len(set(OPS_i["mnemonic"] for OPS_i in OPS)) == len(OPS),
        "mnemonics not unique")
    for code, _desc in CHECK_RULES:
        pass
    for _rid, code in CHECK_RULES:
        chk(code in ERROR_CODES, "rule code %s missing from registry" % code)
    # Every operation that is guardable by whitelist is covered.
    for m in GUARD_WHITELIST:
        chk(m in OP_BY_MNEMONIC,
            "guard whitelist mnemonic %r missing from table" % m)

    # Token parsing smoke: canonical tokens must round-trip.
    for entry in OPS:
        if entry["mnemonic"] == "cmp":
            for cond in CMP_CONDS:
                for sz in entry["sizes"]:
                    tok = canonical_mnemonic(entry, cond, sz)
                    e2, c2, s2 = resolve_mnemonic(tok)
                    chk(e2 is entry and c2 == cond and s2 == sz,
                        "cmp token round-trip failed for %s" % tok)
        elif entry["sizes"]:
            for sz in entry["sizes"]:
                tok = canonical_mnemonic(entry, None, sz)
                e2, c2, s2 = resolve_mnemonic(tok)
                chk(e2 is entry and c2 is None and s2 == sz,
                    "token round-trip failed for %s" % tok)
            if entry["default_size"] is not None:
                tok = canonical_mnemonic(entry, None, entry["default_size"])
                e2, c2, s2 = resolve_mnemonic(tok)
                chk(e2 is entry, "default token round-trip failed %s" % tok)
        else:
            tok = entry["mnemonic"]
            e2, c2, s2 = resolve_mnemonic(tok)
            chk(e2 is entry and c2 is None and s2 is None,
                "token round-trip failed for %s" % tok)
            chk(tok != "cmp" or False, "cmp cannot be size-less")

    if errs:
        for e in errs:
            print("SPEC SELF-CHECK FAIL: %s" % e)
        return 1
    print("NWISA spec self-check PASS: %d operations, %d error codes, v%s"
          % (len(OPS), len(ERROR_CODES), SPEC_VERSION))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(_self_check())
