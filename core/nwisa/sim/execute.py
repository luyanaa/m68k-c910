"""Pure operation semantics for the NWISA SRM (nwisa.md v0.4.1 §16.4, §12,
§16.2-3, §16.3).  All values returned are masked architectural results unless
explicitly documented; helpers are side-effect free so the simulator and tests
share one semantic definition.
"""

from __future__ import annotations

from ..spec import nwisa_spec as SPEC

MASK64 = (1 << 64) - 1
MASK32 = (1 << 32) - 1
MASK16 = (1 << 16) - 1
MASK8 = (1 << 8) - 1
SIGN64 = 1 << 63
SIGN32 = 1 << 31


def u64(x):
    return x & MASK64


def s64(x):
    x &= MASK64
    return x - (1 << 64) if (x & SIGN64) else x


def u32(x):
    return x & MASK32


def s32(x):
    x &= MASK32
    return x - (1 << 32) if (x & SIGN32) else x


def sext32(x):
    x &= MASK32
    return (x | (~MASK32 & MASK64)) if (x & SIGN32) else x


def sext_bits(x, bits):
    x &= (1 << bits) - 1
    if x & (1 << (bits - 1)):
        x -= (1 << bits)
    return x & MASK64


def eval_alu(sem, size, a, b=0):
    if size == "w":
        a32 = a & MASK32
        b32 = b & MASK32
        if sem == "add":
            r = (a32 + b32) & MASK32
        elif sem == "sub":
            r = (a32 - b32) & MASK32
        elif sem == "and":
            r = a32 & b32
        elif sem == "or":
            r = a32 | b32
        elif sem == "xor":
            r = a32 ^ b32
        elif sem == "not":
            r = (~a32) & MASK32
        elif sem == "sll":
            r = (a32 << (b32 & 31)) & MASK32
        elif sem == "srl":
            r = (a32 >> (b32 & 31)) & MASK32
        elif sem == "sra":
            r = (s32(a32) >> (b32 & 31)) & MASK32
        else:
            raise ValueError("bad ALU semantics %r" % sem)
        return sext32(r)
    if size == "d":
        a64 = u64(a)
        b64 = u64(b)
        if sem == "add":
            r = (a64 + b64) & MASK64
        elif sem == "sub":
            r = (a64 - b64) & MASK64
        elif sem == "and":
            r = a64 & b64
        elif sem == "or":
            r = a64 | b64
        elif sem == "xor":
            r = a64 ^ b64
        elif sem == "not":
            r = (~a64) & MASK64
        elif sem == "sll":
            r = (a64 << (b64 & 63)) & MASK64
        elif sem == "srl":
            r = (a64 >> (b64 & 63)) & MASK64
        elif sem == "sra":
            r = (s64(a64) >> (b64 & 63)) & MASK64
        else:
            raise ValueError("bad ALU semantics %r" % sem)
        return r
    raise ValueError("bad ALU size %r" % size)


def eval_mul(sem, size, a, b):
    if sem == "mul":
        if size == "w":
            return sext32(((a & MASK32) * (b & MASK32)) & MASK32)
        if size == "d":
            return (u64(a) * u64(b)) & MASK64
        raise ValueError("bad mul size %r" % size)
    if size != "d":
        raise ValueError("%s is .d only" % sem)
    if sem == "mulh":
        prod = s64(a) * s64(b)
        return (prod >> 64) & MASK64
    if sem == "mulhu":
        prod = u64(a) * u64(b)
        return (prod >> 64) & MASK64
    if sem == "mulhsu":
        prod = s64(a) * u64(b)
        return (prod >> 64) & MASK64
    raise ValueError("bad mul semantics %r" % sem)


def _trunc_div(a, b):
    q = abs(a) // abs(b)
    if (a < 0) ^ (b < 0):
        q = -q
    return q


def eval_divrem(sem, size, a, b):
    signed = sem in ("div", "rem")
    is_quot = sem in ("div", "divu")
    if size == "w":
        if signed:
            A = s32(a)
            B = s32(b)
        else:
            A = a & MASK32
            B = b & MASK32
        if is_quot:
            if B == 0:
                res = -1 if signed else MASK32
            elif signed and A == -(1 << 31) and B == -1:
                res = -(1 << 31)
            else:
                res = _trunc_div(A, B)
        else:
            if B == 0:
                res = A & MASK32
            elif signed and A == -(1 << 31) and B == -1:
                res = 0
            else:
                q = _trunc_div(A, B)
                res = A - q * B
        return sext32(res & MASK32)
    if size == "d":
        if signed:
            A = s64(a)
            B = s64(b)
        else:
            A = u64(a)
            B = u64(b)
        if is_quot:
            if B == 0:
                res = -1 if signed else MASK64
            elif signed and A == -(1 << 63) and B == -1:
                res = -(1 << 63)
            else:
                res = _trunc_div(A, B)
        else:
            if B == 0:
                res = A
            elif signed and A == -(1 << 63) and B == -1:
                res = 0
            else:
                q = _trunc_div(A, B)
                res = A - q * B
        return res & MASK64
    raise ValueError("bad div size %r" % size)


def eval_cmp(cond, size, a, b):
    if size == "w":
        A = a & MASK32
        B = b & MASK32
        sa, sb = s32(A), s32(B)
        ua, ub = A, B
    elif size == "d":
        A = u64(a)
        B = u64(b)
        sa, sb = s64(A), s64(B)
        ua, ub = A, B
    else:
        raise ValueError("bad cmp size %r" % size)
    if cond == "eq":
        return int(A == B)
    if cond == "ne":
        return int(A != B)
    if cond == "lt":
        return int(sa < sb)
    if cond == "le":
        return int(sa <= sb)
    if cond == "gt":
        return int(sa > sb)
    if cond == "ge":
        return int(sa >= sb)
    if cond == "ltu":
        return int(ua < ub)
    if cond == "leu":
        return int(ua <= ub)
    if cond == "gtu":
        return int(ua > ub)
    if cond == "geu":
        return int(ua >= ub)
    raise ValueError("bad cond %r" % cond)


def eval_carry(sem, a, b, cin):
    ra = u64(a)
    rb = u64(b)
    c = 1 if cin else 0
    if sem == "add_c":
        t = ra + rb
        return t & MASK64, 1 if t >= (1 << 64) else 0
    if sem == "adc":
        t = ra + rb + c
        return t & MASK64, 1 if t >= (1 << 64) else 0
    if sem == "sub_c":
        rd = (ra - rb) & MASK64
        return rd, 1 if ra < rb else 0
    if sem == "sbc":
        rd = (ra - rb - c) & MASK64
        return rd, 1 if ra < (rb + c) else 0
    raise ValueError("bad carry semantics %r" % sem)


def eval_amo(amo_op, size, old, rhs):
    if size == "w":
        width = 32
        mask = MASK32
        A = old & MASK32
        B = rhs & MASK32
        sa, sb = s32(A), s32(B)
    elif size == "d":
        width = 64
        mask = MASK64
        A = u64(old)
        B = u64(rhs)
        sa, sb = s64(A), s64(B)
    else:
        raise ValueError("bad AMO size %r" % size)
    if amo_op == "swap":
        new = B
    elif amo_op == "add":
        new = (A + B) & mask
    elif amo_op == "and":
        new = A & B
    elif amo_op == "or":
        new = A | B
    elif amo_op == "xor":
        new = A ^ B
    elif amo_op == "min":
        new = min(sa, sb)
    elif amo_op == "max":
        new = max(sa, sb)
    elif amo_op == "minu":
        new = min(A, B)
    elif amo_op == "maxu":
        new = max(A, B)
    else:
        raise ValueError("bad amo op %r" % amo_op)
    return new & mask


def value_to_bytes(value, nbytes, be):
    mask = (1 << (8 * nbytes)) - 1
    v = value & mask
    if be:
        return [(v >> (8 * (nbytes - 1 - i))) & 0xFF for i in range(nbytes)]
    return [(v >> (8 * i)) & 0xFF for i in range(nbytes)]


def bytes_to_value(data, be):
    v = 0
    if be:
        for b in data:
            v = (v << 8) | (b & 0xFF)
    else:
        for i, b in enumerate(data):
            v |= (b & 0xFF) << (8 * i)
    return v & MASK64


def load_extend(suffix, raw):
    bits = SPEC.SIZE_BITS[suffix]
    mask = (1 << bits) - 1
    x = raw & mask
    if suffix in ("bu", "hu", "wu"):
        return x & MASK64
    # signed variants (including d)
    if bits < 64 and (x & (1 << (bits - 1))):
        return (x | (~mask & MASK64)) & MASK64
    return x & MASK64
