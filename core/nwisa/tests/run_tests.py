#!/usr/bin/env python3
"""NWISA T0..T5 toolchain test runner.

  * spec self-check
  * smoke corpus: assemble -> IR JSON -> simulate -> expected.jsonl byte match
    and deterministic re-run
  * negative corpus: exact asserted error code lists
  * directed tests (a)-(m) and checker anchors

Use --freeze to regenerate smoke expected.jsonl files from the simulator.
"""

from __future__ import annotations

import json
import os
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE = os.path.dirname(os.path.dirname(_HERE))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from nwisa.spec import nwisa_spec as SPEC          # noqa: E402
from nwisa.spec.formats.logical import LogicalProvider  # noqa: E402
from nwisa.asm.assembler import assemble_file, assemble_text  # noqa: E402
from nwisa.sim.simulator import Simulator          # noqa: E402
from nwisa.sim.trace import trace_to_jsonl         # noqa: E402
from nwisa.sim.state import ArchState, apply_init  # noqa: E402
from nwisa.tb import compare_trace                 # noqa: E402

SMOKE_DIR = os.path.join(_HERE, "smoke")
NEG_DIR = os.path.join(_HERE, "negative")


def _case_dirs(base):
    if not os.path.isdir(base):
        return []
    return sorted(d for d in os.listdir(base)
                  if os.path.isdir(os.path.join(base, d)))


def _load_init(path):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return None


# ---------------------------------------------------------------------------
# Smoke
# ---------------------------------------------------------------------------
def run_smoke(freeze=False, verbose=True):
    passed = 0
    failures = []
    for name in _case_dirs(SMOKE_DIR):
        cdir = os.path.join(SMOKE_DIR, name)
        src = os.path.join(cdir, "case.nwisa")
        try:
            res = assemble_file(src)
            if not res["ok"]:
                raise AssertionError("assembly failed: %s"
                                     % [str(e) for e in res["errors"]])
            # IR must serialize to valid JSON and be consumable by the simulator.
            ir_obj = json.loads(res["ir_json"])
            if not isinstance(ir_obj.get("bundles"), list):
                raise AssertionError("IR JSON lacks bundles list")
            init = _load_init(os.path.join(cdir, "init.json"))
            sim1 = Simulator(ir_obj, init=init, tag=name)
            recs1 = sim1.run()
            line1 = trace_to_jsonl(recs1)
            sim2 = Simulator(json.loads(res["ir_json"]), init=init, tag=name)
            line2 = trace_to_jsonl(sim2.run())
            if line1 != line2:
                raise AssertionError("non-deterministic re-run")
            exp_path = os.path.join(cdir, "expected.jsonl")
            if freeze:
                with open(exp_path, "w") as f:
                    f.write(line1)
            else:
                if not os.path.exists(exp_path):
                    raise AssertionError("expected.jsonl missing (run --freeze)")
                with open(exp_path, "r") as f:
                    exp_text = f.read()
                if exp_text != line1:
                    raise AssertionError("trace differs from frozen expected.jsonl")
                exp_rev = [json.loads(x) for x in exp_text.splitlines() if x.strip()]
                summary, groups, _wl, _pr = compare_trace.compare(exp_rev, recs1)
                if summary["mismatch_records"] != 0:
                    raise AssertionError("compare_trace found %d mismatches"
                                         % summary["mismatch_records"])
            passed += 1
            if verbose:
                print("  SMOKE PASS %-32s records=%d" % (name, len(recs1)))
        except Exception as e:
            failures.append((name, str(e)))
            print("  SMOKE FAIL %-32s %s" % (name, e))
    return passed, failures


# ---------------------------------------------------------------------------
# Negative
# ---------------------------------------------------------------------------
def run_negative(verbose=True):
    passed = 0
    failures = []
    for name in _case_dirs(NEG_DIR):
        cdir = os.path.join(NEG_DIR, name)
        try:
            with open(os.path.join(cdir, "expect.json"), "r") as f:
                exp = json.load(f)
            prov_cfg = exp.get("provider")
            prov = LogicalProvider(**prov_cfg) if prov_cfg else None
            res = assemble_file(os.path.join(cdir, "case.nwisa"), catalog=prov)
            if res["ok"]:
                raise AssertionError("expected rejection, but assembled OK")
            codes = sorted(e.code for e in res["errors"])
            want = sorted(exp["error_codes"])
            if codes != want:
                raise AssertionError("error codes %s != expected %s"
                                     % (codes, want))
            passed += 1
            if verbose:
                print("  NEG   PASS %-32s %s" % (name, ",".join(codes)))
        except Exception as e:
            failures.append((name, str(e)))
            print("  NEG   FAIL %-32s %s" % (name, e))
    return passed, failures


# ---------------------------------------------------------------------------
# Directed tests
# ---------------------------------------------------------------------------
class Directed(object):
    def __init__(self):
        self.passed = []
        self.failures = []

    def run(self, name, fn):
        try:
            fn()
            self.passed.append(name)
            print("  DIRECT PASS %s" % name)
        except Exception as e:
            self.failures.append((name, str(e)))
            print("  DIRECT FAIL %s: %s" % (name, e))
            traceback.print_exc()


def _assemble_ok(src, init=None, catalog=None):
    res = assemble_text(src, catalog=catalog)
    if not res["ok"]:
        raise AssertionError("assembly failed: %s"
                             % [str(e) for e in res["errors"]])
    # Simulate the JSON-roundtripped IR to exercise P0 serialization.
    program = json.loads(res["ir_json"])
    sim = Simulator(program, init=init, tag="directed")
    return program, sim.run()


def _fg(recs, idx):
    return int(recs[-1]["gpr"][str(idx)], 16)


def _fp(recs, idx):
    return recs[-1]["pr"][str(idx)]


def _eq(actual, expected, msg):
    if actual != expected:
        raise AssertionError("%s: got %r, expected %r"
                             % (msg, actual, expected))


def directed_tests():
    d = Directed()

    def t_a():
        src = """
.bundle
    li r5, 10
;;
    add.d r1, r5, r5
    li r5, 99
.end
"""
        _p, recs = _assemble_ok(src)
        _eq(_fg(recs, 1), 20, "(a) WAR read entry value r1")
        _eq(_fg(recs, 5), 99, "(a) later writer wins r5")
    d.run("a_same_group_WAR_reads_entry", t_a)

    def t_b():
        src = """
.bundle
    li r5, 10
;;
    add.d r1, r5, r5
.end
"""
        _p, recs = _assemble_ok(src)
        _eq(_fg(recs, 1), 20, "(b) cross-group RAW sees new value")
    d.run("b_cross_group_RAW_new_value", t_b)

    def t_c():
        src = """
.bundle
    li r1, 8
;;
    add.d r1, r1, 5
.end
"""
        _p, recs = _assemble_ok(src)
        _eq(_fg(recs, 1), 13, "(c) self-RMW correct")
    d.run("c_self_RMW_legal_and_correct", t_c)

    def t_d():
        src = """
.bundle
    (p1) add.d r1, r2, r3
    add.d r4, r0, 7
.end
"""
        init = {"gpr": {"r2": 10, "r3": 20}}
        _p, recs = _assemble_ok(src, init=init)
        _eq(_fg(recs, 1), 0, "(d) guard-false dest unchanged")
        _eq(_fg(recs, 4), 7, "(d) unguarded op ran")
        commit = recs[0]
        _eq(commit["kind"], "commit", "(d) record kind")
        if "1" in commit["arch_writes"]["gpr"]:
            raise AssertionError("(d) guard-false produced trace arch write")
        _eq(commit["arch_writes"]["gpr"].get("4"), "0x7", "(d) trace write r4")
    d.run("d_guard_false_no_trace_write", t_d)

    def t_e():
        src = """
.bundle
    li r1, -5
    li r2, 3
;;
    cmp.lt.d p2, r1, r2
    cmp.eq.d p4, r1, r2
.end
"""
        _p, recs = _assemble_ok(src)
        _eq(_fp(recs, 2), 1, "(e) cmp.lt p2")
        _eq(_fp(recs, 3), 0, "(e) cmp.lt p3 complement")
        _eq(_fp(recs, 4), 0, "(e) cmp.eq p4")
        _eq(_fp(recs, 5), 1, "(e) cmp.eq p5 complement")
        commit = recs[0]
        _eq(commit["arch_writes"]["pr"], {"2": 1, "3": 0, "4": 0, "5": 1},
            "(e) atomic pair write in one commit record")
    d.run("e_cmp_complementary_pair_atomic", t_e)

    def t_f():
        src = """
.bundle
    add.c r10, p2, r1, r2
;;
    adc r11, p3, r3, r3, p2
;;
    adc r12, p4, r1, r3, p2
;;
    sub.c r13, p5, r3, r2
;;
    sbc r14, p6, r3, r2, p5
;;
    sbc r15, p7, r4, r5, p2
;;
    sbc r16, p8, r4, r5, p3
.end
"""
        init = {"gpr": {
            "r1": -1,
            "r2": 1,
            "r3": 0,
            "r4": 5,
            "r5": 5,
        }}
        _p, recs = _assemble_ok(src, init=init)
        _eq(_fg(recs, 10), 0, "f add.c rd")
        _eq(_fp(recs, 2), 1, "f add.c cout")
        _eq(_fg(recs, 11), 1, "f adc r3+r3+cin")
        _eq(_fp(recs, 3), 0, "f adc cout")
        _eq(_fg(recs, 12), 0, "f adc -1+0+1")
        _eq(_fp(recs, 4), 1, "f adc wrap cout")
        _eq(_fg(recs, 13), (1 << 64) - 1, "f sub.c rd")
        _eq(_fp(recs, 5), 1, "f sub.c borrow")
        _eq(_fg(recs, 14), (1 << 64) - 2, "f sbc borrow propagation rd")
        _eq(_fp(recs, 6), 1, "f sbc borrow propagation cout")
        _eq(_fg(recs, 15), (1 << 64) - 1, "f sbc equal ra==rb cin=1 rd")
        _eq(_fp(recs, 7), 1, "f sbc equal ra==rb cin=1 cout")
        _eq(_fg(recs, 16), 0, "f sbc equal ra==rb cin=0 rd")
        _eq(_fp(recs, 8), 0, "f sbc equal ra==rb cin=0 cout")
    d.run("f_carry_chain_exact_equations", t_f)

    def t_g():
        src = """
.bundle
    li r2, 0x1122334455667788
;;
    st.d r2, [r1+1]
    st.h r2, [r1+9]
;;
    ld.d r3, [r1+1]
    ld.h r4, [r1+9]
    ld.d.be r5, [r1+1]
.end
"""
        init = {"gpr": {"r1": "0x6000"}}
        _p, recs = _assemble_ok(src, init=init)
        _eq(_fg(recs, 3), 0x1122334455667788, "(g) misaligned ld.d readback")
        _eq(_fg(recs, 4), 0x7788, "(g) misaligned ld.h readback")
        _eq(_fg(recs, 5), 0x8877665544332211,
            "(g) misaligned ld.d.be byte order")
    d.run("g_misaligned_store_load_readback", t_g)

    def t_h():
        src = """
.bundle
    li r3, 7
;;
    st.d r2, [r1+0]
    st.b r3, [r1+1]
    ld.d r4, [r1+16]
.end
"""
        init = {
            "gpr": {"r1": "0x7000", "r2": "0x42"},
            "mem": [{"addr": "0x7000", "bytes": "aabbccddeeff0011"}],
            "fault_ranges": [["0x7010", "0x701f"]],
        }
        _p, recs = _assemble_ok(src, init=init)
        _eq([r["kind"] for r in recs], ["exception", "final"],
            "(h) fault outcome record sequence")
        exc = recs[0]
        _eq(exc["slot"], 3, "(h) earliest fault slot")
        _eq(exc["exc_class"], "LOAD_ACCESS", "(h) fault class")
        _eq(exc["arch_writes"], {"gpr": {}, "pr": {}},
            "(h) no arch writes on fault")
        _eq(exc["mem_writes"], [], "(h) no mem writes on fault")
        _eq(_fg(recs, 3), 0, "(h) earlier register write rolled back")
        st = ArchState()
        apply_init(st, init)
        _eq(recs[-1]["mem_hash"], st.mem.mem_hash(),
            "(h) earlier store rolled back in memory")
    d.run("h_fault_rolls_back_earlier_store", t_h)

    def t_i():
        src = """
.bundle
    li r1, 5
;;
    add.d r2, r1, r1
    syscall
.end
"""
        _p, recs = _assemble_ok(src)
        _eq([r["kind"] for r in recs], ["trap", "final"],
            "(i1) trap record sequence")
        trap = recs[0]
        _eq(trap["trap_kind"], "SYSCALL", "(i1) trap kind")
        _eq(trap["return_pc"], "0x80000010", "(i1) return = next entry")
        _eq(recs[-1]["pc"], "0x80000010", "(i1) final pc")
        _eq(trap["arch_writes"]["gpr"], {"1": "0x5", "2": "0xa"},
            "(i1) committed effects present in trap record")
        _eq(_fg(recs, 1), 5, "(i1) r1 committed")
        _eq(_fg(recs, 2), 10, "(i1) r2 committed")

        src2 = """
.bundle
    add.d r1, r0, 5
;;
    syscall
    ld.d r3, [r2+8]
.end
"""
        init2 = {
            "gpr": {"r2": "0x4000"},
            "fault_ranges": [["0x4008", "0x400f"]],
        }
        _p2, recs2 = _assemble_ok(src2, init=init2)
        _eq([r["kind"] for r in recs2], ["exception", "final"],
            "(i2) fault wins over syscall, no trap record")
        _eq(recs2[0]["slot"], 2, "(i2) fault slot")
        _eq(recs2[0]["exc_class"], "LOAD_ACCESS", "(i2) fault class")
        _eq(recs2[0]["arch_writes"], {"gpr": {}, "pr": {}},
            "(i2) no commit effects")
        _eq(_fg(recs2, 1), 0, "(i2) earlier write rolled back")
    d.run("i_syscall_trap_and_fault_interaction", t_i)

    def t_j():
        src = """
main:
.bundle
    call func
.end
after:
.bundle
    add.d r1, r0, 3
;;
    syscall
.end
func:
.bundle
    add.d r2, r0, 9
;;
    ret
.end
"""
        _p, recs = _assemble_ok(src)
        commit0 = recs[0]
        _eq(commit0["kind"], "commit", "(j) call bundle commit")
        _eq(commit0["arch_writes"]["gpr"], {"31": "0x80000010"},
            "(j) call writes link = next bundle entry")
        trap = recs[2]
        _eq(trap["kind"], "trap", "(j) after return reaches syscall trap")
        _eq(trap["pc"], "0x80000010", "(j) trap bundle is after")
        _eq(trap["return_pc"], "0x80000020", "(j) trap return next entry")
        _eq(_fg(recs, 1), 3, "(j) after_callback r1")
        _eq(_fg(recs, 2), 9, "(j) func r2")
        _eq(_fg(recs, 31), 0x80000010, "(j) link value in final state")
    d.run("j_call_link_branch_target_return", t_j)

    def t_k():
        src = """
.bundle
    lr.d r1, [r10]
;;
    sc.d r2, r11, [r10]
.end
.bundle
    ld.d r3, [r10+0]
.end
"""
        init = {
            "gpr": {"r10": "0x8000", "r11": "0xdeadbeef"},
            "mem": [{"addr": "0x8000", "bytes": "0100000000000000"}],
        }
        _p, recs = _assemble_ok(src, init=init)
        _eq(_fg(recs, 1), 1, "(k1) lr old value")
        _eq(_fg(recs, 2), 0, "(k1) sc success status")
        _eq(_fg(recs, 3), 0xdeadbeef, "(k1) sc wrote memory")

        init2 = dict(init)
        init2["sc_force_fail"] = True
        _p2, recs2 = _assemble_ok(src, init=init2)
        _eq(_fg(recs2, 1), 1, "(k2) lr old value")
        _eq(_fg(recs2, 2), 1, "(k2) forced sc failure status")
        _eq(_fg(recs2, 3), 1, "(k2) memory unchanged after sc failure")
        _eq(recs2[0]["mem_writes"], [], "(k2) no mem write on failed sc")
    d.run("k_lr_sc_success_and_force_fail", t_k)

    def t_l():
        src = """
.bundle
    ld.d r1, [r20+0]
    ld.d.be r2, [r20+0]
    ld.h r3, [r20+0]
    ld.h.be r4, [r20+0]
    ld.w r5, [r20+0]
    ld.w.be r6, [r20+0]
.end
"""
        init = {
            "gpr": {"r20": "0x9000"},
            "mem": [{"addr": "0x9000", "bytes": "0102030405060708"}],
        }
        _p, recs = _assemble_ok(src, init=init)
        _eq(_fg(recs, 1), 0x0807060504030201, "(l) ld.d LE")
        _eq(_fg(recs, 2), 0x0102030405060708, "(l) ld.d.be BE")
        _eq(_fg(recs, 3), 0x0201, "(l) ld.h LE")
        _eq(_fg(recs, 4), 0x0102, "(l) ld.h.be BE")
        _eq(_fg(recs, 5), 0x04030201, "(l) ld.w LE")
        _eq(_fg(recs, 6), 0x01020304, "(l) ld.w.be BE")
    d.run("l_be_load_byte_order", t_l)

    def t_m():
        src = """
.bundle
    div.d r10, r2, r1
    divu.d r11, r2, r1
    rem.d r12, r2, r1
    remu.d r13, r2, r1
;;
    div.w r14, r2, r1
    divu.w r15, r2, r1
    rem.w r16, r2, r1
    remu.w r17, r2, r1
.end
.bundle
    div.d r20, r3, r4
    rem.d r21, r3, r4
;;
    div.w r22, r6, r4
    rem.w r23, r6, r4
.end
"""
        init = {"gpr": {
            "r1": 0,
            "r2": 42,
            "r3": "0x8000000000000000",
            "r4": -1,
            "r6": "0x80000000",
        }}
        _p, recs = _assemble_ok(src, init=init)
        ALL = (1 << 64) - 1
        _eq(_fg(recs, 10), ALL, "(m) div.d by zero = -1")
        _eq(_fg(recs, 11), ALL, "(m) divu.d by zero = all ones")
        _eq(_fg(recs, 12), 42, "(m) rem.d by zero = dividend")
        _eq(_fg(recs, 13), 42, "(m) remu.d by zero = dividend")
        _eq(_fg(recs, 14), ALL, "(m) div.w by zero = -1 sext")
        _eq(_fg(recs, 15), ALL, "(m) divu.w by zero = all ones sext")
        _eq(_fg(recs, 16), 42, "(m) rem.w by zero = dividend sext")
        _eq(_fg(recs, 17), 42, "(m) remu.w by zero = dividend sext")
        _eq(_fg(recs, 20), 0x8000000000000000, "(m) div.d INT_MIN/-1")
        _eq(_fg(recs, 21), 0, "(m) rem.d INT_MIN/-1")
        _eq(_fg(recs, 22), 0xffffffff80000000, "(m) div.w INT_MIN/-1 sext")
        _eq(_fg(recs, 23), 0, "(m) rem.w INT_MIN/-1")
    d.run("m_div_zero_and_overflow_frozen_results", t_m)

    def t_r0():
        src = """
.bundle
    add.d r0, r1, r2
    add.d r0, r3, r4
    add.d r5, r0, r0
.end
"""
        init = {"gpr": {"r1": 1, "r2": 2, "r3": 3, "r4": 4}}
        _p, recs = _assemble_ok(src, init=init)
        _eq(_fg(recs, 0), 0, "r0 constant zero")
        _eq(_fg(recs, 5), 0, "reads of r0 see zero")
        gpr_w = recs[0]["arch_writes"]["gpr"]
        if "0" in gpr_w:
            raise AssertionError("r0 write recorded as architectural write")
        _eq(gpr_w.get("5"), "0x0", "r5 write recorded")
    d.run("checker_r0_writes_exempt", t_r0)

    def t_guard_war():
        src = """
.bundle
    (p2) add.d r1, r0, 1
    cmp.lt.d p2, r3, r4
.end
"""
        init = {"gpr": {"r3": 1, "r4": 2}}
        _p, recs = _assemble_ok(src, init=init)
        _eq(_fp(recs, 2), 1, "guard-WAR cmp pair p2")
        _eq(_fp(recs, 3), 0, "guard-WAR cmp pair p3")
        _eq(_fg(recs, 1), 0, "guard read entry p2=0 -> skipped")
    d.run("checker_guard_war_order_sensitive_legal", t_guard_war)

    return d


# ---------------------------------------------------------------------------
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    freeze = "--freeze" in argv
    quiet = "--quiet" in argv

    print("== NWISA spec self-check ==")
    if SPEC._self_check() != 0:
        print("FAIL: spec self-check")
        return 1

    print("== Smoke corpus ==")
    sp, sf = run_smoke(freeze=freeze, verbose=not quiet)
    print("== Negative corpus ==")
    np, nf = run_negative(verbose=not quiet)
    print("== Directed tests ==")
    dd = directed_tests()

    print("\n== Summary ==")
    print("smoke:    %d passed, %d failed" % (sp, len(sf)))
    print("negative: %d passed, %d failed" % (np, len(nf)))
    print("directed: %d passed, %d failed" % (len(dd.passed),
                                               len(dd.failures)))
    ok = not sf and not nf and not dd.failures
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
