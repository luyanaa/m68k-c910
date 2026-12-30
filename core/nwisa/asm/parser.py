"""NWISA .nwisa assembler frontend: text -> Bundle IR (toolchain-design §1.1,
§1.3.1).  Encoding-independent; parser emits canonical IR and lowers the
assembler pseudo operations neg/mov to their expansion forms (sub/or with r0).
"""

from __future__ import annotations

import re

from ..spec import nwisa_spec as SPEC
from .errors import AsmError
from . import ir as IR

_LABEL_DECL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*$")
_LABEL_TOKEN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_GUARD_RE = re.compile(r"^\(\s*(!?)\s*p(\d+)\s*\)\s*(.*)$")
_GUARD_TEMP_RE = re.compile(r"^\(\s*!?\s*@\d+\s*\)")
_PRED_TOKEN_RE = re.compile(r"^p(\d+)$")
_GPR_TOKEN_RE = re.compile(r"^r(\d+)$")
_TEMP_TOKEN_RE = re.compile(r"^@(\d+)$")
_INT_TOKEN_RE = re.compile(r"^[+-]?(?:0[xX][0-9a-fA-F]+|\d+)$")
_HINT_RE = re.compile(r"\{([^{}]*)\}\s*$")
_HINT_BODY_RE = re.compile(r"^\s*rc\s*=\s*(-?\d+)\s*$")
_MEM_RE = re.compile(r"^\[\s*(.*?)\s*\]$")
_MEM_INNER_RE = re.compile(r"^r(\d+)\s*(?:([+-])\s*(.+))?$")


def strip_comment(line):
    idxs = []
    i = line.find("#")
    if i >= 0:
        idxs.append(i)
    i = line.find("//")
    if i >= 0:
        idxs.append(i)
    if not idxs:
        return line
    return line[:min(idxs)]


def _to_int(tok):
    try:
        return int(tok, 0)
    except ValueError:
        return int(tok, 10)


def _imm_width(value):
    if SPEC.LEGALITY["signed32_min"] <= value <= SPEC.LEGALITY["signed32_max"]:
        return 32
    return 64


class Parser(object):
    def __init__(self, text, source_name="<input>"):
        self.text = text
        self.source_name = source_name
        self.bundles = []
        self._isa_set = list(SPEC.SUPPORTED_EXTENSIONS)
        self._pending_label = None
        self._labels_seen = set()
        self._cur = None

    # -- diagnostics -------------------------------------------------------
    def _err(self, code, msg, line=None):
        return AsmError(code, msg, line=line, stage="parser")

    # -- directive / line handling ----------------------------------------
    def parse(self):
        for lineno, raw in enumerate(self.text.splitlines(), start=1):
            line = strip_comment(raw).strip()
            if not line:
                continue
            self._parse_line(line, lineno)
        if self._cur is not None:
            raise self._err("E_STRUCTURE", "unterminated .bundle (missing .end)")
        if self._pending_label is not None:
            raise self._err("E_STRUCTURE",
                            "label %r is not attached to a .bundle"
                            % self._pending_label)
        return IR.make_program(self.bundles)

    def _parse_line(self, line, lineno):
        # trailing standalone/trailing group separator
        group_end = False
        if line == ";;":
            group_end = True
            line = ""
        else:
            m = re.match(r"^(.*?)\s+;;\s*$", line)
            if m:
                group_end = True
                line = m.group(1).strip()
            elif ";;" in line:
                raise self._err("E_SYNTAX",
                                "';;' must be a standalone group boundary",
                                lineno)

        if line == "":
            if group_end:
                self._group_boundary(lineno)
            return

        if line.startswith("."):
            if group_end:
                raise self._err("E_SYNTAX", "directive followed by ';;'", lineno)
            self._parse_directive(line, lineno)
            return

        m = _LABEL_DECL_RE.match(line)
        if m:
            if group_end:
                raise self._err("E_SYNTAX", "label followed by ';;'", lineno)
            self._declare_label(m.group(1), lineno)
            return
        if ":" in line:
            raise self._err("E_SYNTAX", "malformed label/colon use", lineno)

        self._parse_operation_line(line, lineno, group_end)

    def _group_boundary(self, lineno):
        if self._cur is None:
            raise self._err("E_STRUCTURE",
                            "group boundary ';;' outside .bundle", lineno)
        if not self._cur["ops"]:
            raise self._err("E_STRUCTURE", "empty group before ';;'", lineno)
        self._cur["groups"].append(IR.make_group(self._cur["ops"]))
        self._cur["ops"] = []

    def _declare_label(self, name, lineno):
        if self._cur is not None:
            raise self._err("E_STRUCTURE",
                            "label %r inside .bundle (labels must be top-level)"
                            % name, lineno)
        if self._pending_label is not None:
            raise self._err("E_STRUCTURE",
                            "multiple labels attached to one bundle", lineno)
        if name in self._labels_seen:
            raise self._err("E_LABEL_DUPLICATE",
                            "duplicate label %r" % name, lineno)
        self._labels_seen.add(name)
        self._pending_label = name

    def _parse_directive(self, line, lineno):
        parts = line.split(None, 1)
        d = parts[0]
        arg = parts[1].strip() if len(parts) > 1 else ""
        if d == ".bundle":
            if arg:
                raise self._err("E_SYNTAX", "unexpected tokens after .bundle",
                                lineno)
            if self._cur is not None:
                raise self._err("E_STRUCTURE", "nested .bundle", lineno)
            self._cur = {
                "bundle_id": len(self.bundles),
                "label": self._pending_label,
                "groups": [],
                "ops": [],
                "isa_set": list(self._isa_set),
            }
            self._pending_label = None
            return
        if d == ".end":
            if arg:
                raise self._err("E_SYNTAX", "unexpected tokens after .end",
                                lineno)
            if self._cur is None:
                raise self._err("E_STRUCTURE", ".end without .bundle", lineno)
            if not self._cur["ops"]:
                raise self._err("E_STRUCTURE", "empty bundle/group before .end",
                                lineno)
            self._cur["groups"].append(IR.make_group(self._cur["ops"]))
            bundle = IR.make_bundle(
                self._cur["bundle_id"], self._cur["label"],
                self._cur["groups"], self._cur["isa_set"])
            self.bundles.append(bundle)
            self._cur = None
            return
        if d == ".isa":
            if self._cur is not None:
                raise self._err("E_STRUCTURE", ".isa must be top-level", lineno)
            if not arg:
                raise self._err("E_ISA_INVALID", "empty .isa declaration",
                                lineno)
            exts = [t.strip() for t in re.split(r"[,\s]+", arg) if t.strip()]
            if not exts:
                raise self._err("E_ISA_INVALID", "empty .isa declaration",
                                lineno)
            for e in exts:
                if e not in SPEC.ALL_KNOWN_EXTENSIONS:
                    raise self._err("E_ISA_INVALID",
                                    "unknown extension %r in .isa" % e, lineno)
                if e not in SPEC.SUPPORTED_EXTENSIONS:
                    raise self._err("E_EXT_NOT_ENABLED",
                                    "extension %r is outside v1 toolchain scope"
                                    % e, lineno)
            self._isa_set = [e for e in SPEC.SUPPORTED_EXTENSIONS if e in exts]
            return
        if d in (".text", ".globl", ".align"):
            # Accepted top-level layout/symbol directives; inert in P0 IR.
            if self._cur is not None:
                raise self._err("E_STRUCTURE",
                                "%s must be top-level" % d, lineno)
            if d in (".globl", ".align") and not arg:
                raise self._err("E_SYNTAX", "%s requires an argument" % d,
                                lineno)
            return
        raise self._err("E_SYNTAX", "unknown directive %r" % d, lineno)

    # -- operation line ----------------------------------------------------
    def _parse_operation_line(self, line, lineno, group_end):
        if self._cur is None:
            raise self._err("E_STRUCTURE",
                            "operation outside .bundle", lineno)
        guard = None
        rest = line
        if rest.startswith("("):
            m = _GUARD_RE.match(rest)
            if not m:
                if _GUARD_TEMP_RE.match(rest):
                    raise self._err("E_TEMP_IN_PRED",
                                    "temp @n cannot be a guard predicate", lineno)
                raise self._err("E_SYNTAX", "malformed guard prefix", lineno)
            neg, idx_s, rest = m.group(1), m.group(2), m.group(3).strip()
            idx = int(idx_s, 10)
            if idx < 0 or idx >= SPEC.PRED_COUNT:
                raise self._err("E_OPERAND_RANGE",
                                "guard predicate p%d out of range" % idx, lineno)
            if neg:
                idx = idx ^ 1
            guard = "p%d" % idx
            if not rest:
                raise self._err("E_SYNTAX", "guard without operation", lineno)

        parts = rest.split(None, 1)
        if not parts:
            raise self._err("E_SYNTAX", "missing operation", lineno)
        token = parts[0]
        opnd_str = parts[1] if len(parts) > 1 else ""

        opnd_str, hints = self._extract_hint(opnd_str, lineno)

        try:
            entry, cond, size, suffixes = SPEC.split_token(token)
        except SPEC.SpecError as e:
            raise self._err(e.code, e.message, lineno)

        operands = self._parse_operands(entry, size, opnd_str, lineno)

        decisions = {}
        if entry["pseudo"] == "neg_to_sub":
            src_entry = SPEC.OP_BY_MNEMONIC["sub"]
            dst = operands[0]
            ra = operands[1]
            operands = [dst,
                        IR.make_operand(SPEC.KIND_ARCH_REG, "r0", 64),
                        ra]
            decisions["pseudo_source"] = "neg"
            entry = src_entry
        elif entry["pseudo"] == "mov_to_or":
            src_entry = SPEC.OP_BY_MNEMONIC["or"]
            dst = operands[0]
            ra = operands[1]
            operands = [dst, ra,
                        IR.make_operand(SPEC.KIND_ARCH_REG, "r0", 64)]
            decisions["pseudo_source"] = "mov"
            entry = src_entry

        mnemonic = SPEC.canonical_mnemonic(entry, cond, size)
        op_ir = IR.make_op(mnemonic, entry["ext"], guard, suffixes,
                           operands, hints=hints, decisions=decisions)
        self._cur["ops"].append(op_ir)

        if group_end:
            self._group_boundary(lineno)

    def _extract_hint(self, opnd_str, lineno):
        s = opnd_str.strip()
        if "{" not in s and "}" not in s:
            return s, {}
        m = _HINT_RE.search(s)
        if not m:
            raise self._err("E_HINT_INVALID", "malformed hint annotation",
                            lineno)
        prefix = s[:m.start()]
        if "{" in prefix or "}" in prefix:
            raise self._err("E_HINT_INVALID", "multiple/misplaced hints",
                            lineno)
        body = m.group(1)
        bm = _HINT_BODY_RE.match(body)
        if not bm:
            raise self._err("E_HINT_INVALID",
                            "only {rc=<nonnegative int>} is supported",
                            lineno)
        n = int(bm.group(1), 10)
        if n < 0:
            raise self._err("E_HINT_INVALID", "rc must be nonnegative", lineno)
        return prefix.strip(), {"rc": n}

    # -- operands ----------------------------------------------------------
    def _split_operand_text(self, s, lineno):
        if not s.strip():
            return []
        out = []
        cur = []
        depth = 0
        for ch in s:
            if ch == "[":
                depth += 1
                cur.append(ch)
            elif ch == "]":
                depth -= 1
                if depth < 0:
                    raise self._err("E_SYNTAX", "unbalanced ']'", lineno)
                cur.append(ch)
            elif ch == "," and depth == 0:
                piece = "".join(cur).strip()
                if not piece:
                    raise self._err("E_SYNTAX", "empty operand", lineno)
                out.append(piece)
                cur = []
            else:
                cur.append(ch)
        if depth != 0:
            raise self._err("E_SYNTAX", "unbalanced '['", lineno)
        piece = "".join(cur).strip()
        if not piece:
            raise self._err("E_SYNTAX", "empty operand", lineno)
        out.append(piece)
        return out

    def _parse_operands(self, entry, size, opnd_str, lineno):
        specs = entry["operands"]
        pieces = self._split_operand_text(opnd_str, lineno)
        if len(pieces) != len(specs):
            raise self._err(
                "E_OPERAND_SIGNATURE",
                "operation %r expects %d operand(s), got %d"
                % (SPEC.canonical_mnemonic(entry, None, size),
                   len(specs), len(pieces)), lineno)
        out = []
        for piece, spec in zip(pieces, specs):
            out.append(self._parse_one_operand(piece, spec, entry, size, lineno))
        return out

    def _parse_one_operand(self, text, spec, entry, size, lineno):
        kinds = spec["kinds"]
        # MEM operand
        if SPEC.KIND_MEM in kinds:
            if not (text.startswith("[") and text.endswith("]")):
                raise self._err("E_OPERAND_SIGNATURE",
                                "expected memory operand [..]", lineno)
            bits = SPEC.SIZE_BITS.get(size)
            if bits is None:
                raise self._err("E_SUFFIX_INVALID",
                                "memory operation has no valid size", lineno)
            out = self._parse_mem(text, spec, bits, lineno)
            return IR.make_operand(SPEC.KIND_MEM, out, bits)

        # local temp
        m = _TEMP_TOKEN_RE.match(text)
        if m:
            if SPEC.KIND_LOCAL_TEMP in kinds:
                return IR.make_operand(SPEC.KIND_LOCAL_TEMP, text, 64)
            if (SPEC.KIND_PRED_REG in kinds or SPEC.KIND_PRED_DST in kinds):
                raise self._err("E_TEMP_IN_PRED",
                                "temp %s cannot be used as a predicate" % text,
                                lineno)
            raise self._err("E_OPERAND_SIGNATURE",
                            "temp operand not allowed here", lineno)

        # predicate
        m = _PRED_TOKEN_RE.match(text)
        if m:
            if SPEC.KIND_PRED_REG in kinds:
                return IR.make_operand(SPEC.KIND_PRED_REG, text, 1)
            if SPEC.KIND_PRED_DST in kinds:
                return IR.make_operand(SPEC.KIND_PRED_DST, text, 1)
            raise self._err("E_OPERAND_SIGNATURE",
                            "predicate operand not allowed here", lineno)

        # architectural GPR
        m = _GPR_TOKEN_RE.match(text)
        if m:
            if SPEC.KIND_ARCH_REG in kinds:
                return IR.make_operand(SPEC.KIND_ARCH_REG, text, 64)
            raise self._err("E_OPERAND_SIGNATURE",
                            "register operand not allowed here", lineno)

        # immediate / label
        if _INT_TOKEN_RE.match(text):
            if SPEC.KIND_IMM not in kinds:
                raise self._err("E_OPERAND_SIGNATURE",
                                "immediate operand not allowed here", lineno)
            val = _to_int(text)
            return IR.make_operand(SPEC.KIND_IMM, val, _imm_width(val))
        if _LABEL_TOKEN_RE.match(text):
            if SPEC.KIND_LABEL in kinds:
                return IR.make_operand(SPEC.KIND_LABEL, text, 64)
            if SPEC.KIND_IMM in kinds:
                # identifier in an immediate position: treat as relocation label
                return IR.make_operand(SPEC.KIND_LABEL, text, 64)
            raise self._err("E_OPERAND_SIGNATURE",
                            "label operand not allowed here", lineno)
        raise self._err("E_SYNTAX", "unrecognized operand %r" % text, lineno)

    def _parse_mem(self, text, spec, bits, lineno):
        m = _MEM_RE.match(text)
        if not m:
            raise self._err("E_SYNTAX", "malformed memory operand %r" % text,
                            lineno)
        inner = m.group(1).strip()
        im = _MEM_INNER_RE.match(inner)
        if not im:
            if inner.startswith("@"):
                raise self._err("E_OPERAND_SIGNATURE",
                                "temp @n cannot be an address register/operand",
                                lineno)
            raise self._err("E_OPERAND_SIGNATURE",
                            "malformed memory address %r" % inner, lineno)
        base = "r%s" % im.group(1)
        sign = im.group(2)
        expr = im.group(3)
        allowed = spec["addr_modes"]

        if expr is None:
            if "base_only" in allowed:
                mode = "base_only"
            elif "base_imm" in allowed:
                mode = "base_imm"
            else:
                raise self._err("E_OPERAND_SIGNATURE",
                                "addressing mode requires an index register",
                                lineno)
            return {"mode": mode, "base": base, "index": None, "disp": 0}

        expr = expr.strip()
        if sign == "-":
            expr = "-" + expr
        gm = _GPR_TOKEN_RE.match(expr)
        if gm:
            if "base_idx" not in allowed:
                raise self._err("E_OPERAND_SIGNATURE",
                                "indexed address form requires ldx/stx", lineno)
            return {"mode": "base_idx", "base": base,
                    "index": "r%s" % gm.group(1), "disp": 0}
        if _INT_TOKEN_RE.match(expr):
            if "base_imm" not in allowed:
                raise self._err("E_OPERAND_SIGNATURE",
                                "immediate offset not allowed for this operation",
                                lineno)
            val = _to_int(expr)
            return {"mode": "base_imm", "base": base, "index": None,
                    "disp": val}
        if expr.startswith("@"):
            raise self._err("E_OPERAND_SIGNATURE",
                            "temp @n cannot be an index register", lineno)
        raise self._err("E_SYNTAX", "malformed address expression %r" % expr,
                        lineno)


def parse_text(text, source_name="<input>"):
    return Parser(text, source_name).parse()


def parse_file(path):
    with open(path, "r") as f:
        return Parser(f.read(), path).parse()
