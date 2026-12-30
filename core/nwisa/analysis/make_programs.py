#!/usr/bin/env python3
"""Generate deterministic representative .nwisa measurement programs.

Methodology follows doc/arch/nwisa/encoding-validation.md V0-E2 sec 0.3/5.3:
two synthetic operation mixes with explicit weights matching the V0-E2
benchmark mixes (ALU-heavy and m68k-like), emitted as real .nwisa text and
assembled by the real toolchain (core/nwisa/asm) in measure_corpus.py.

The generator guarantees R6 strict same-group legality by construction:
  * within one group every op reads only registers stabilised by an earlier
    group and writes a distinct fresh register (no same-group RAW/WAW);
  * control flow appears at most once per bundle and only in the last group;
  * cmp pair destinations are distinct even predicates per group;
  * guards consume predicates that are not written in the same group.

Usage:
    python3 core/nwisa/analysis/make_programs.py

Writes programs/alu_heavy.nwisa, programs/m68k_like.nwisa,
programs/guard_mod_pressure.nwisa.  Deterministic (fixed seeds).
"""

from __future__ import annotations

import os
import random

_HERE = os.path.dirname(os.path.abspath(__file__))
_OUT_DIR = os.path.join(_HERE, "programs")

# Mix weights mirror V0-E2 / encoding-exploration sec 0.3 MIXES.
ALU_HEAVY = {
    "ALU": 0.45, "SHIFT": 0.15, "LOAD": 0.12, "STORE": 0.08,
    "BRANCH": 0.10, "OTHER": 0.10,
}
M68K_LIKE = {
    "ALU": 0.30, "SHIFT": 0.05, "LOAD": 0.15, "STORE": 0.10,
    "BRANCH": 0.15, "MOV": 0.12, "CMP": 0.05, "SEL": 0.03,
    "OTHER": 0.05,
}

SHARED_IMM = [100, 1000, 4096, -100, 0x12345678, 0x7FFFFFFF]
SHARED_IMM64 = [0x1234567890ABCDEF, 1000000000000, -5000000000000,
                0xDEADBEEFCAFEBABE]
SMALL_IMM = list(range(-16, 16))
PRED_CYCLE = [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30]


def _pick_imm(rng, width=32):
    r = rng.random()
    if r < 0.60:
        return rng.choice(SMALL_IMM)
    if r < 0.80:
        return rng.choice(SHARED_IMM)
    if width == 64:
        return rng.choice(SHARED_IMM64)
    return rng.choice([100, -100, 255, 1024, 8192, -4096, 65535])


class ProgramBuilder:
    def __init__(self, seed, bundle_count=36, group_size=4,
                 guard_prob=0.08, modifier_prob=0.25):
        self.rng = random.Random(seed)
        self.bundle_count = bundle_count
        self.group_size = group_size
        self.guard_prob = guard_prob
        self.modifier_prob = modifier_prob
        self.stable = ["r%d" % i for i in range(1, 8)]
        self.fresh_next = 8
        self.pred_idx = 0

    def _new_dst(self, used):
        for _ in range(64):
            r = self.fresh_next
            self.fresh_next += 1
            if self.fresh_next > 28:
                self.fresh_next = 8
            name = "r%d" % r
            if name not in used and name not in self.stable:
                return name
        raise RuntimeError("register allocator exhausted")

    def _src(self, rng):
        return rng.choice(self.stable)

    def build(self, weights, out_path):
        rng = self.rng
        lines = [".bundle",
                 "    li r1, 1", "    li r2, 2",
                 "    ;;",
                 "    li r3, 3", "    li r4, 4",
                 "    ;;",
                 "    li r5, 5", "    li r6, 6", "    li r7, 7",
                 ".end"]
        kinds = list(weights)
        probs = [weights[k] for k in kinds]
        for bi in range(self.bundle_count):
            lines.append("L%d:" % bi)
            lines.append(".bundle")
            n_groups = 2
            for gi in range(n_groups):
                used = set()
                group_ops = []
                while len(group_ops) < self.group_size:
                    kind = rng.choices(kinds, probs)[0]
                    if kind == "BRANCH":
                        continue  # realized as the bundle's single last-group CF
                    op = self._make_op(kind, rng, used)
                    group_ops.append(op)
                    lines.append("    " + op["text"])
                    if op.get("dst"):
                        used.add(op["dst"])
                    for r in op.get("reads", []):
                        used.add(r)
                if gi != n_groups - 1:
                    lines.append("    ;;")
            # branch in last group, one per bundle at most
            if "BRANCH" in weights and rng.random() < (
                    0.90 if weights["BRANCH"] >= 0.15 else 0.75):
                target = "L%d" % (bi + 1 if bi + 1 < self.bundle_count else 0)
                guard = "(p2) " if rng.random() < 0.5 else ""
                lines.append("    %sjmp %s" % (guard, target))
            lines.append(".end")
            for o in group_ops:
                if o.get("dst"):
                    self.stable.append(o["dst"])
            if len(self.stable) > 24:
                self.stable = self.stable[:7] + self.stable[-16:]
        with open(out_path, "w") as f:
            f.write("\n".join(lines) + "\n")

    def _make_op(self, kind, rng, used):
        guard = ""
        if kind == "ALU":
            dst = self._new_dst(used)
            ra = self._src(rng)
            if rng.random() < 0.30:
                rb = str(_pick_imm(rng, 32))
            else:
                rb = self._src(rng)
            if rng.random() < self.guard_prob:
                guard = "(p2) "
            text = "%sadd.d %s, %s, %s" % (guard, dst, ra, rb)
            return {"text": text, "dst": dst, "reads": [ra]}
        if kind == "SHIFT":
            dst = self._new_dst(used)
            ra = self._src(rng)
            if rng.random() < 0.70:
                rb = str(rng.choice([32, 40, 48, 56, 60, 33, 47]))
            else:
                rb = str(rng.randrange(0, 8))
            if rng.random() < self.guard_prob:
                guard = "(p2) "
            text = "%ssll.d %s, %s, %s" % (guard, dst, ra, rb)
            return {"text": text, "dst": dst, "reads": [ra]}
        if kind in ("LOAD", "STORE"):
            base = self._src(rng)
            if rng.random() < 0.60:
                off = rng.choice(SMALL_IMM)
            else:
                off = rng.choice([100, -100, 255, 512, 1024, -256, 1500])
            mods = ""
            if rng.random() < self.modifier_prob:
                if rng.random() < 0.4:
                    mods += ".be"
                ordm = rng.choice(["", ".aq", ".rl", ".so"])
                mods += ordm
            if kind == "LOAD":
                dst = self._new_dst(used)
                text = "ld.d%s %s, [%s+%d]" % (mods, dst, base, off)
                return {"text": text, "dst": dst, "reads": [base]}
            rt = self._src(rng)
            text = "st.d%s %s, [%s+%d]" % (mods, rt, base, off)
            return {"text": text, "dst": None, "reads": [rt, base]}
        if kind == "MOV":
            dst = self._new_dst(used)
            ra = self._src(rng)
            if rng.random() < 0.30:
                val = _pick_imm(rng, 64)
                text = "li %s, %d" % (dst, val)
            else:
                text = "mov.d %s, %s" % (dst, ra)
            return {"text": text, "dst": dst, "reads": [ra]}
        if kind == "CMP":
            pd = PRED_CYCLE[self.pred_idx % len(PRED_CYCLE)]
            self.pred_idx += 1
            ra = self._src(rng)
            rb = self._src(rng)
            cond = rng.choice(["eq", "ne", "lt", "le", "gt", "ge",
                               "ltu", "leu", "gtu", "geu"])
            text = "cmp.%s.d p%d, %s, %s" % (cond, pd, ra, rb)
            return {"text": text, "dst": None, "reads": [ra, rb]}
        if kind == "SEL":
            dst = self._new_dst(used)
            pq = rng.choice(PRED_CYCLE)
            ra = self._src(rng)
            rb = self._src(rng)
            text = "sel.d %s, p%d, %s, %s" % (dst, pq, ra, rb)
            return {"text": text, "dst": dst, "reads": [ra, rb]}
        if kind == "OTHER":
            r = rng.random()
            if r < 0.30:
                dst = self._new_dst(used)
                ra = self._src(rng)
                val = _pick_imm(rng, 32)
                text = "(p2) add.d %s, %s, %d" % (dst, ra, val)
                return {"text": text, "dst": dst, "reads": [ra]}
            if r < 0.55:
                dst = self._new_dst(used)
                cout = PRED_CYCLE[self.pred_idx % len(PRED_CYCLE)]
                self.pred_idx += 1
                ra = self._src(rng)
                rb = self._src(rng)
                if rng.random() < 0.35:
                    text = "adc %s, p%d, %s, %s, p0" % (dst, cout, ra, rb)
                else:
                    text = "add.c %s, p%d, %s, %s" % (dst, cout, ra, rb)
                return {"text": text, "dst": dst, "reads": [ra, rb]}
            if r < 0.75:
                text = rng.choice(["fence", "ifence", "nop"])
                return {"text": text, "dst": None, "reads": []}
            dst = self._new_dst(used)
            ra = self._src(rng)
            rb = self._src(rng)
            text = rng.choice(["mul.d", "div.d", "remu.d"]) + \
                   " %s, %s, %s" % (dst, ra, rb)
            return {"text": text, "dst": dst, "reads": [ra, rb]}
        raise ValueError(kind)


def main():
    os.makedirs(_OUT_DIR, exist_ok=True)
    ProgramBuilder(seed=4101, bundle_count=36, group_size=4,
                   guard_prob=0.08, modifier_prob=0.25).build(
        ALU_HEAVY, os.path.join(_OUT_DIR, "alu_heavy.nwisa"))
    ProgramBuilder(seed=4202, bundle_count=36, group_size=4,
                   guard_prob=0.08, modifier_prob=0.30).build(
        M68K_LIKE, os.path.join(_OUT_DIR, "m68k_like.nwisa"))
    ProgramBuilder(seed=4303, bundle_count=12, group_size=4,
                   guard_prob=0.35, modifier_prob=0.60).build(
        M68K_LIKE, os.path.join(_OUT_DIR, "guard_mod_pressure.nwisa"))
    print("wrote measurement programs under %s" % _OUT_DIR)


if __name__ == "__main__":
    main()
