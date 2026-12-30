#!/usr/bin/env python3
"""Read-set / invariance vector generator for Pass 2d mappers.

For every union live canonical FP row (90 keys), emits base/perturbed P2DX
payload pairs:
  * single-bit flips of all non-read payload bits (INTEGRATION5 §2.3/§6.2):
      ext_func[15:9], result_mode[3:0], imm[31:0], imm_kind[1:0],
      pc_src, attributes[11:0]  (58 bits per row);
  * all-nonread-ones and alternating pattern (deterministic default);
  * vsew invariance (base payload, vsew 0 vs 1/2/3).
Mapper outputs and type_viol must be bit-identical between base and pert.

Line format 176 bits (44 hex digits):
  [83:0]   base payload
  [167:84] perturbed payload
  [169:168] base vsew
  [171:170] pert vsew
  [175:172] zero
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "generator"))
import uisa_spec as S  # noqa: E402
import uisa_fp_adapter as A  # noqa: E402

# Non-read payload bit positions (global P2BX bit indices, uisa_spec layout).
NONREAD_BITS = (
    [13 + b for b in range(9, 16)] +        # ext_func[15:9]
    [33 + b for b in range(4)] +            # result_mode[3:0]
    [37 + b for b in range(32)] +           # imm[31:0]
    [69, 70] +                              # imm_kind[1:0]
    [71] +                                  # pc_src
    [72 + b for b in range(12)]             # attributes[11:0]
)
assert len(NONREAD_BITS) == 58
NONREAD_MASK = 0
for b in NONREAD_BITS:
    NONREAD_MASK |= 1 << b


def pack_inv(base, pert, vsew_b, vsew_p):
    v = base & ((1 << 84) - 1)
    v |= (pert & ((1 << 84) - 1)) << 84
    v |= (vsew_b & 3) << 168
    v |= (vsew_p & 3) << 170
    return v


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/opencode/p2d/inv.hex"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    rows = []
    for fn_name, os_name in sorted(A.FP_LIVE_KEYS):
        op = A.fp_representative_opcode(fn_name, os_name)
        fields = A.fp_canonical_payload_fields(op)
        base = A.pack_p2d(fields)
        rows.append((fn_name, os_name, base))
    lines = 0
    with open(out, "w") as fo:
        for fn_name, os_name, base in rows:
            # single-bit flips of every non-read bit
            for b in NONREAD_BITS:
                pert = base ^ (1 << b)
                fo.write("%044x\n" % pack_inv(base, pert, 0, 0))
                lines += 1
            # field-level patterns on the non-read region
            for pat in (NONREAD_MASK, 0xAAAA_AAAA_AAAA_AAAA_AAAA_AAAA & NONREAD_MASK):
                pert = (base & ~NONREAD_MASK) | pat
                fo.write("%044x\n" % pack_inv(base, pert, 0, 0))
                lines += 1
            # vsew invariance (mapper output must not depend on vsew[1:0])
            for vs in (1, 2, 3):
                fo.write("%044x\n" % pack_inv(base, base, 0, vs))
                lines += 1
    print("P2D_INV_GEN rows=%d lines=%d nonread_bits=%d" %
          (len(rows), lines, len(NONREAD_BITS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
