#!/usr/bin/env python3
"""Toolchain compatibility preprocessing for staged smart_run/work .s/.S files.

Applied to work copies only; upstream sources stay pristine.
- T-HEAD CSR names -> numeric CSR addresses (assembler lacks T-HEAD CSR names)
- T-HEAD `sync` instruction -> standard `fence` (crt0 exit barrier)
- XTheadMemIdx bare/th.* store mnemonics srb/srh/srw/srd/surb/surh/surw/surd
  -> .word with their architectural encoding (the T-HEAD GNU toolchain
  accepts bare mnemonics; Debian binutils/clang do not). Encoding matches
  C910 RTL decode (feruct3=101, opcode=0001011, bits31:27 variant):
    srb=0 srh=4 srw=8 srd=12 surb=2 surh=6 surw=10 surd=14
  bits26:25=imm, bits24:20=rs2, bits19:15=rs1, bits11:7=rd
- Disable GNU as automatic RVC compression of ordinary instructions while
  still allowing explicit c.* instructions (upstream T-HEAD assembler only
  emits compressed encodings for explicit c.* here; the ISA_IMAC AUIPC test
  depends on the 14-byte layout of auipc/li/c.add).
- `.option nopic` so `la` expands to auipc+addi rather than a GOT load
  (smart linker script/hex extraction does not load .got).
"""
import re
import sys

CSR_MAP = {
    "mxstatus": "0x7c0",
    "mhcr": "0x7c1",
    "mcor": "0x7c2",
    "mccr2": "0x7c3",
    "mcer2": "0x7c4",
    "mhint": "0x7c5",
    "mhint2": "0x7cc",
    "mhint3": "0x7cd",
    "mhint4": "0x7ce",
    "msmpr": "0x7f3",
}
VARIANT = {
    "srb": 0,
    "srh": 4,
    "srw": 8,
    "srd": 12,
    "surb": 2,
    "surh": 6,
    "surw": 10,
    "surd": 14,
}
TH_INS = re.compile(
    r"^\s*(?:th\.)?(srb|srh|srw|srd|surb|surh|surw|surd)\s+"
    r"(x\d+),(x\d+),(x\d+),(\d+)\s*(?:#.*)?$"
)


def xreg(tok):
    n = int(tok[1:])
    assert 0 <= n <= 31, tok
    return n


def transform(text):
    # CSR names, word-boundary
    for name, val in CSR_MAP.items():
        text = re.sub(r"\b%s\b" % name, val, text)
    # T-HEAD sync -> fence (standalone instruction line)
    text = re.sub(r"^\s*sync\s*$", "  fence", text, flags=re.M)

    out = []
    for line in text.splitlines():
        m = TH_INS.match(line)
        if m:
            op, rd, rs1, rs2, imm = m.groups()
            word = (
                (VARIANT[op] << 27)
                | ((int(imm) & 3) << 25)
                | (xreg(rs2) << 20)
                | (xreg(rs1) << 15)
                | (5 << 12)
                | (xreg(rd) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue
        converted = line.replace(".option rvc", ".option norvc")
        if re.match(r"^\s*c\.[a-z0-9.]+\b", converted):
            out.append("  .option rvc")
            out.append(converted)
            out.append("  .option norvc")
        else:
            out.append(converted)
    return ".option nopic\n.option norvc\n" + "\n".join(out) + "\n"


def main():
    import os, sys
    for a in sys.argv[1:]:
        ap = os.path.realpath(a)
        if "/smart_run/tests/" in ap:
            sys.stderr.write(
                "FATAL: refusing to rewrite test SOURCE in place: %s\n"
                "preprocess_asm.py is destructive in-place; only run it on "
                "copies inside run/build directories. (incident 2026-12-29: "
                "ISA_IMAC source corruption broke width-sensitive tests)\n" % ap)
            sys.exit(2)
    for path in sys.argv[1:]:
        with open(path, "r") as f:
            text = f.read()
        with open(path, "w") as f:
            f.write(transform(text))


if __name__ == "__main__":
    main()
