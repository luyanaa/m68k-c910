#!/usr/bin/env python3
"""Payload mutation vector generator for Pass 2d mappers/detectors.

For a representative set of live-on-both-pipes rows, emits payload/opcode
mutation cases:
  * non-read payload bit flips (ext_func[15:9], result_mode, imm, imm_kind,
    pc_src, attributes) -> flag nochange (mapper must match legacy);
  * vsew 1..3 variations -> flag nochange;
  * live ext_func[8:0] bit flips (imm0/vimm/vm_bit) -> flag must_detect;
  * read classification bit flips (op_class[4:0], function_id[7:0],
    operand_size[3:0]) -> flag must_detect.
Abstract-update payload table mutation is covered by the companion table
mutation testbench (run_p2d_mutation.sh).

Line format 128 bits (32 hex digits):
  [31:0]   original opcode (legacy decoder reference)
  [33:32]  vsew
  [37:34]  flags: bit0=nochange, bit1=must_detect
  [121:38] mutated canonical P2DX payload (84 bits)
  [127:122] zero
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "generator"))
import uisa_spec as S  # noqa: E402
import uisa_fp_adapter as A  # noqa: E402

NONREAD_BITS = (
    [13 + b for b in range(9, 16)] +
    [33 + b for b in range(4)] +
    [37 + b for b in range(32)] +
    [69, 70, 71] +
    [72 + b for b in range(12)]
)

# Representative rows live on BOTH pipes.
RR = [
    ("FADD", "B16"), ("FADD", "B32"), ("FADD", "B64"),
    ("FMADD", "B16"), ("FMADD", "B32"), ("FMADD", "B64"),
    ("FCLASS", "B16"), ("FMV_F_X", "B16"), ("FSGNJ", "B32"),
]
for _k in RR:
    assert _k in A.P6_LIVE_KEYS and _k in A.P7_LIVE_KEYS


def pack_case(op, vsew, flags, p2d):
    v = op & 0xFFFFFFFF
    v |= (vsew & 3) << 32
    v |= (flags & 0xF) << 34
    v |= (p2d & ((1 << 84) - 1)) << 38
    return v


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/opencode/p2d/pmut.hex"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    cases = []
    for fn_name, os_name in RR:
        op = A.fp_representative_opcode(fn_name, os_name)
        base = A.pack_p2d(A.fp_canonical_payload_fields(op))
        # base clean
        cases.append((op, 0, 0, base))
        # non-read bit flips -> nochange
        for b in NONREAD_BITS:
            cases.append((op, 0, 1, base ^ (1 << b)))
        # vsew variations -> nochange
        for vs in (1, 2, 3):
            cases.append((op, vs, 1, base))
        # live ext_func[8:0] bit flips -> must_detect
        for b in range(13, 22):
            cases.append((op, 0, 2, base ^ (1 << b)))
        # read classification bits: op_class[4:0], function_id[7:0],
        # operand_size[3:0]
        for b in list(range(0, 5)) + list(range(5, 13)) + list(range(29, 33)):
            cases.append((op, 0, 2, base ^ (1 << b)))
    with open(out, "w") as fo:
        for op, vsew, flags, p2d in cases:
            fo.write("%032x\n" % pack_case(op, vsew, flags, p2d))
    print("P2D_PMUT_GEN rows=%d cases=%d nonread_bits=%d" %
          (len(RR), len(cases), len(NONREAD_BITS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
