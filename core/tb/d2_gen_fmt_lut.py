#!/usr/bin/env python3
"""D2 lane: generate core/rtl/ct_nwisa_fmt_lut.v from the frozen golden JSON.

The framer needs exactly one table from the frozen decoder ground:
fmt[3:0] -> payload_slots, hence bundle length L = 4 + 4*payload_slots.
Contract §3.3 requires this table be generated from
core/nwisa/dec/golden_decode_tables.json (never hand-written).  D1's
nwisa_dec_tables.vh wraps its tables in a compilation-unit-wide include
guard, so two modules in one compilation unit cannot both include it; D2
therefore emits a tiny standalone combinational module (pure addition,
within the ct_nwisa_* write scope) with the same source JSON.

Usage:
  python3 core/tb/d2_gen_fmt_lut.py            # (re)generate
  python3 core/tb/d2_gen_fmt_lut.py --check    # byte-identity check
"""
import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JSON_PATH = os.path.join(ROOT, "core", "nwisa", "dec", "golden_decode_tables.json")
OUT_PATH = os.path.join(ROOT, "core", "rtl", "ct_nwisa_fmt_lut.v")


def render(src_bytes, json_obj):
    formats = sorted(json_obj["formats"], key=lambda f: f["fmt"])
    assert len(formats) == 16 and [f["fmt"] for f in formats] == list(range(16))
    sha = hashlib.sha256(src_bytes).hexdigest()
    lines = []
    lines.append("// GENERATED FILE - do not edit.")
    lines.append("// Generator: core/tb/d2_gen_fmt_lut.py")
    lines.append("// Source:    core/nwisa/dec/golden_decode_tables.json")
    lines.append("// Source SHA-256: %s" % sha)
    lines.append("// Schema: d2-nwisa-fmt-lut-1")
    lines.append("//")
    lines.append("// Format-length lookup for the NWISA bundle framer (contract §3.3).")
    lines.append("// L = 4 + 4*payload_slots; nwords = L/4 = 1 + payload_slots.")
    lines.append("// fmt outside 0..15 (fmt[5:4] != 0 or fmt > 15) is unassigned and")
    lines.append("// reports valid=0 (DLC-01, undefinable frame).")
    lines.append("// Deterministic, no timestamp/path/random content; byte-identical")
    lines.append("// on regeneration.")
    lines.append("")
    lines.append("module ct_nwisa_fmt_lut (")
    lines.append("  input  [5:0] fmt,")
    lines.append("  output reg      valid,")
    lines.append("  output reg [6:0] len_bytes,")
    lines.append("  output reg [4:0] nwords")
    lines.append(");")
    lines.append("")
    lines.append("  always @(*) begin")
    lines.append("    valid     = 1'b0;")
    lines.append("    len_bytes = 7'd0;")
    lines.append("    nwords    = 5'd0;")
    lines.append("    case (fmt)")
    for f in formats:
        fid = f["fmt"]
        slots = f["payload_slots"]
        length = 4 + 4 * slots
        nw = 1 + slots
        assert length == f["bundle_bits"] // 8, (fid, length, f["bundle_bits"])
        assert 8 <= length <= 64 and length % 4 == 0
        lines.append("      6'd%d: begin valid = 1'b1; len_bytes = 7'd%d; nwords = 5'd%d; end"
                     % (fid, length, nw))
    lines.append("      default: begin valid = 1'b0; len_bytes = 7'd0; nwords = 5'd0; end")
    lines.append("    endcase")
    lines.append("  end")
    lines.append("")
    lines.append("endmodule")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    with open(JSON_PATH, "rb") as f:
        src_bytes = f.read()
    json_obj = json.loads(src_bytes.decode("utf-8"))
    text = render(src_bytes, json_obj)
    out_bytes = text.encode("utf-8")
    if args.check:
        try:
            with open(OUT_PATH, "rb") as f:
                cur = f.read()
        except FileNotFoundError:
            print("MISSING %s" % OUT_PATH)
            return 1
        if cur != out_bytes:
            print("MISMATCH %s" % OUT_PATH)
            return 1
        sha = hashlib.sha256(out_bytes).hexdigest()
        print("nwisa_fmt_lut OK (d2-nwisa-fmt-lut-1)")
        print("json_sha256=%s" % hashlib.sha256(src_bytes).hexdigest())
        print("file_sha256=%s" % sha)
        return 0
    with open(OUT_PATH, "wb") as f:
        f.write(out_bytes)
    print("wrote %s (%d bytes) json_sha256=%s" %
          (OUT_PATH, len(out_bytes), hashlib.sha256(src_bytes).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
