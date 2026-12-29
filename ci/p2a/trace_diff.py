#!/usr/bin/env python3
"""Compare two UISA_TRACE retire/writeback trace files.

Trace line grammar (from `ifdef UISA_TRACE in tb_verilator.v):
  RET <cycle> <slot> <pc_hex>
  WB  <cycle> <pipe> <preg_hex> <data_hex>
  # comment lines ignored

Default comparison is the exact retire stream: sequence of (slot, PC) in order.
Cycle stamp is ignored for stream equality (reported for context only); use
--cycles to require cycle stamps equal too.
WB lines are NOT retire-aligned and carry physical preg (not architectural reg
number). `--wb` additionally requires the WB event sequence (pipe, preg, data)
to match; by default WB divergence is reported as informational only.

Exit: 0 equal, 1 divergent, 2 usage/IO error.
"""
import argparse
import sys


# Post-reset spurious-retire filter: verilator randReset(2) consumes its
# random sequence per variable in elaboration order, so builds with different
# register counts (payload transport volumes) give shared state different
# initial garbage.  During the first few post-reset cycles the RTU retire
# pipeline drains that X-init state and may emit spurious retire/writeback
# valids (observed: exactly 3 records at cycle 1, PCs/WBs random garbage).
# These records are artifact, not architecture: they never recur beyond a
# few cycles and the genuine stream begins ~cycle 2092 in every build.
# Filtering records below WARMUP_CUTOFF removes them; the genuine-program
# margin is >1000 cycles in all current cases.  Filtered counts are reported.
WARMUP_CUTOFF = 1024


def parse_trace(path, cutoff=WARMUP_CUTOFF):
    rets = []   # (cycle, slot, pc)
    wbs = []    # (cycle, pipe, preg, data)
    bad = []
    n_filtered = 0
    with open(path, "r") as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            t = line.split()
            if t[0] == "RET" and len(t) == 4:
                try:
                    rec = (int(t[1]), int(t[2]), int(t[3], 16))
                    if rec[0] < cutoff:
                        n_filtered += 1
                    else:
                        rets.append(rec)
                except ValueError:
                    bad.append((lineno, line))
            elif t[0] == "WB" and len(t) == 5:
                try:
                    rec = (int(t[1]), t[2], int(t[3], 16), int(t[4], 16))
                    if rec[0] < cutoff:
                        n_filtered += 1
                    else:
                        wbs.append(rec)
                except ValueError:
                    bad.append((lineno, line))
            else:
                bad.append((lineno, line))
    return rets, wbs, bad, n_filtered


def fmt_ctx(seq, idx, before=3, after=3):
    lo = max(0, idx - before)
    hi = min(len(seq), idx + after + 1)
    out = []
    for i in range(lo, hi):
        mark = ">>" if i == idx else "  "
        out.append("    %s [%d] %s" % (mark, i, seq[i]))
    return "\n".join(out) if out else "    (empty)"


def first_diff(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    if len(a) != len(b):
        return n
    return -1


def main(argv=None):
    ap = argparse.ArgumentParser(description="diff UISA_TRACE retire streams")
    ap.add_argument("file_a")
    ap.add_argument("file_b")
    ap.add_argument("--cycles", action="store_true",
                    help="also require cycle stamps to match exactly")
    ap.add_argument("--wb", action="store_true",
                    help="also require WB event sequence to match exactly")
    args = ap.parse_args(argv)

    try:
        a_ret, a_wb, a_bad, a_filt = parse_trace(args.file_a)
        b_ret, b_wb, b_bad, b_filt = parse_trace(args.file_b)
    except OSError as e:
        sys.stderr.write("trace_diff: %s\n" % e)
        return 2

    if a_bad or b_bad:
        sys.stderr.write("trace_diff: malformed lines: %s=%d %s=%d\n" %
                         (args.file_a, len(a_bad), args.file_b, len(b_bad)))
        for ln, txt in (a_bad[:5] + b_bad[:5]):
            sys.stderr.write("  %s\n" % txt)
        return 2

    print("trace_diff: A RET=%d WB=%d | B RET=%d WB=%d (warmup-filtered A=%d B=%d)" %
          (len(a_ret), len(a_wb), len(b_ret), len(b_wb), a_filt, b_filt))

    # retire stream compares (slot, pc); optionally cycle too
    if args.cycles:
        ar = [(c, s, p) for (c, s, p) in a_ret]
        br = [(c, s, p) for (c, s, p) in b_ret]
    else:
        ar = [(s, p) for (c, s, p) in a_ret]
        br = [(s, p) for (c, s, p) in b_ret]

    ret_idx = first_diff(ar, br)
    rc = 0
    if ret_idx >= 0:
        rc = 1
        print("RETIRE STREAM DIVERGENCE at record %d" % ret_idx)
        if ret_idx < len(ar):
            c, s, p = a_ret[ret_idx]
            print("  A[%d]: cycle=%d slot=%d pc=0x%010x" % (ret_idx, c, s, p))
        else:
            print("  A[%d]: <end of stream>" % ret_idx)
        if ret_idx < len(br):
            c, s, p = b_ret[ret_idx]
            print("  B[%d]: cycle=%d slot=%d pc=0x%010x" % (ret_idx, c, s, p))
        else:
            print("  B[%d]: <end of stream>" % ret_idx)
        print("  A context:")
        print(fmt_ctx(a_ret, ret_idx))
        print("  B context:")
        print(fmt_ctx(b_ret, ret_idx))
    else:
        print("RETIRE STREAM MATCH: %d records" % len(a_ret))

    # WB stream: informational by default, mandatory with --wb
    aw = [(p, r, d) for (c, p, r, d) in a_wb]
    bw = [(p, r, d) for (c, p, r, d) in b_wb]
    wb_idx = first_diff(aw, bw)
    if wb_idx >= 0:
        if args.wb:
            rc = 1
            print("WB STREAM DIVERGENCE at event %d" % wb_idx)
        else:
            print("WB STREAM DIVERGENCE (informational) at event %d "
                  "(pass --wb to enforce)" % wb_idx)
        if wb_idx < len(a_wb):
            c, p, r, d = a_wb[wb_idx]
            print("  A[%d]: cycle=%d pipe=%s preg=0x%02x data=0x%016x" %
                  (wb_idx, c, p, r, d))
        else:
            print("  A[%d]: <end of stream>" % wb_idx)
        if wb_idx < len(b_wb):
            c, p, r, d = b_wb[wb_idx]
            print("  B[%d]: cycle=%d pipe=%s preg=0x%02x data=0x%016x" %
                  (wb_idx, c, p, r, d))
        else:
            print("  B[%d]: <end of stream>" % wb_idx)
    else:
        print("WB EVENT STREAM MATCH: %d events" % len(a_wb))

    if rc == 0:
        print("trace_diff: CLEAN")
    else:
        print("trace_diff: DIVERGENT")
    return rc


if __name__ == "__main__":
    sys.exit(main())
