#!/usr/bin/env python3
"""Assembler frontend + checker driver: .nwisa -> legal Bundle IR JSON (P0)."""

from __future__ import annotations

import os
import sys

if __package__ in (None, ""):
    _core = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    if _core not in sys.path:
        sys.path.insert(0, _core)
    __package__ = "nwisa.asm"

from .errors import AsmError          # noqa: E402
from .parser import Parser            # noqa: E402
from .checker import Checker          # noqa: E402
from . import ir as IR                # noqa: E402


def assemble_text(text, source_name="<input>", catalog=None):
    """Parse + check source.  Returns dict:
       {ok, program, errors, ir_json}.  On parser error program is None.
    """
    try:
        program = Parser(text, source_name).parse()
    except AsmError as e:
        return {"ok": False, "program": None, "errors": [e], "ir_json": None}
    checker = Checker(catalog)
    errors = checker.check_program(program)
    ir_json = IR.dump_ir(program)
    return {"ok": not errors, "program": program, "errors": errors,
            "ir_json": ir_json}


def assemble_file(path, catalog=None):
    with open(path, "r") as f:
        return assemble_text(f.read(), path, catalog=catalog)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="NWISA assembler (P0 Bundle IR)")
    ap.add_argument("source")
    ap.add_argument("-o", "--output", default=None)
    args = ap.parse_args(argv)
    res = assemble_file(args.source)
    if not res["ok"]:
        for e in res["errors"]:
            sys.stderr.write("%s\n" % e)
        return 1
    if args.output:
        with open(args.output, "w") as f:
            f.write(res["ir_json"])
    else:
        sys.stdout.write(res["ir_json"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
