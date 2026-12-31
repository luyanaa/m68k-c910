#!/usr/bin/env python3
"""P3-B lane: deterministic IFU ct_ifu_top.v NWISA_FRONTEND splice staging.

This is a *reference implementation* and spec emitter for the P3-B vendor
edits.  P3-C owns the real deterministic generator (core/generator/
nwisa_surgery.py); this script emits:
  * core/rtl/p3b_ifu_anchors.spec   : machine-readable anchor/site spec
  * core/tb/p3b_staged/ct_ifu_top.v : staged pristine vendor copy + ifdef edits
                                      (pending P3-C generation transcription)

All edits are pure additions inside `ifdef NWISA_FRONTEND ... `else ...
`endif (every replaced legacy line is preserved verbatim in the `else branch).
Default (no NWISA_FRONTEND) token stream is therefore unchanged by
construction; the script checks this by re-extracting default-branch tokens
and comparing with the pristine token sequence.
"""
import argparse
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VENDOR_REL = "C910_RTL_FACTORY/gen_rtl/ifu/rtl/ct_ifu_top.v"
STAGED_REL = "core/tb/p3b_staged/ct_ifu_top.v"
SPEC_REL = "core/rtl/p3b_ifu_anchors.spec"

DEF_IFDEF = "`ifdef NWISA_FRONTEND"
DEF_ELSE = "`else"
DEF_ENDIF = "`endif"


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


NEW_PORTS = """\
`ifdef NWISA_FRONTEND
  nwisa_bf_ready,
  nwisa_bf_valid,
  nwisa_bf_data,
  nwisa_bf_len_bytes,
  nwisa_bf_pc,
  nwisa_bf_fetch_exc_vld,
  nwisa_bf_fetch_exc_vec,
  nwisa_bf_redirect_vld,
  nwisa_bf_redirect_pc,
  nwisa_bf_flush,
  nwisa_redirect_bju_vld,
  nwisa_redirect_bju_pc,
  nwisa_redirect_rtu_vld,
  nwisa_redirect_rtu_pc,
  nwisa_redirect_exc_vld,
  nwisa_redirect_exc_pc,
  nwisa_flush,
  nwisa_restart_pc,
  nwisa_boot_pc,
  nwisa_pred_hint_en,
  nwisa_pred_pc,
  nwisa_pred_bundle_len,
  nwisa_pred_bundle_vld,
  nwisa_redirect_misaligned,
  nwisa_redirect_pc_mon,
  nwisa_redirect_err,
`endif
""".splitlines(True)

NEW_PORT_DECLS = """\
`ifdef NWISA_FRONTEND
input            nwisa_bf_ready;
output           nwisa_bf_valid;
output [511:0]   nwisa_bf_data;
output [6:0]     nwisa_bf_len_bytes;
output [39:0]    nwisa_bf_pc;
output           nwisa_bf_fetch_exc_vld;
output [4:0]     nwisa_bf_fetch_exc_vec;
output           nwisa_bf_redirect_vld;
output [39:0]    nwisa_bf_redirect_pc;
output           nwisa_bf_flush;
input            nwisa_redirect_bju_vld;
input  [39:0]    nwisa_redirect_bju_pc;
input            nwisa_redirect_rtu_vld;
input  [39:0]    nwisa_redirect_rtu_pc;
input            nwisa_redirect_exc_vld;
input  [39:0]    nwisa_redirect_exc_pc;
input            nwisa_flush;
input  [39:0]    nwisa_restart_pc;
input  [39:0]    nwisa_boot_pc;
input            nwisa_pred_hint_en;
output [39:0]    nwisa_pred_pc;
output [6:0]     nwisa_pred_bundle_len;
output           nwisa_pred_bundle_vld;
output           nwisa_redirect_misaligned;
output [39:0]    nwisa_redirect_pc_mon;
output           nwisa_redirect_err;
`endif
""".splitlines(True)

NEW_WIRES = """\
`ifdef NWISA_FRONTEND
// ---- P3-B NWISA IFU splice internal nets (NWISA_FRONTEND only) ----
localparam NWISA_PC_W = 40;
wire             nwisa_if_stall;
wire             nwisa_tap_valid;
wire [127:0]     nwisa_tap_data;
wire [NWISA_PC_W-1:0] nwisa_tap_addr;
wire [3:0]       nwisa_tap_wmask;
wire             nwisa_tap_exc_vld;
wire [4:0]       nwisa_tap_exc_vec;
wire [2:0]       nwisa_tap_line_off;
wire [15:0]      nwisa_h1, nwisa_h2, nwisa_h3, nwisa_h4;
wire [15:0]      nwisa_h5, nwisa_h6, nwisa_h7, nwisa_h8;
wire             nwisa_way0_hit;
wire             nwisa_tap_acc_err;
wire             nwisa_tap_pgflt;
wire             nwisa_tap_misalign;
wire             nwisa_fetch_ready;
wire             nwisa_cf_redirect_vld;
wire [NWISA_PC_W-1:0] nwisa_cf_redirect_pc;
wire             nwisa_ad_flush_out;
wire [NWISA_PC_W-1:0] nwisa_ad_restart_pc;
wire             nwisa_vendor_redirect_vld;
wire [NWISA_PC_W-2:0] nwisa_vendor_redirect_half_pc;
wire [23:0]      nwisa_vendor_redirect_hi24;
wire             nwisa_pcgen_chgflw_vld;
wire [38:0]      nwisa_pcgen_chgflw_pc;
wire             nwisa_legacy_ib_pipedown_gateclk;
wire [72:0]      nwisa_legacy_ib_inst0_data;
wire             nwisa_legacy_ib_inst0_vld;
wire [72:0]      nwisa_legacy_ib_inst1_data;
wire             nwisa_legacy_ib_inst1_vld;
wire [72:0]      nwisa_legacy_ib_inst2_data;
wire             nwisa_legacy_ib_inst2_vld;
wire [6:0]       nwisa_mon_fab_occ;
wire             nwisa_mon_halted;
wire [NWISA_PC_W-1:0] nwisa_mon_next_pc;
wire             nwisa_unused_ok;
`endif
""".splitlines(True)


def build_end_block():
    L = []
    A = L.append
    A(DEF_IFDEF)
    A("// ===== P3-B NWISA IFU splice (spec: core/rtl/p3b_ifu_anchors.spec) =====")
    A("// Tap way mux: same way0-hit select used by ct_ifu_ipdp (ipdp.v:2478,")
    A("// 2671-2678); ifdp halfword split ct_ifu_ifdp.v:893-935.")
    A("assign nwisa_way0_hit = ipctrl_ipdp_icache_way0_hit;")
    for i in range(1, 9):
        hi = "ifdp_ipdp_h%d_inst_high_way0" % i
        lo = "ifdp_ipdp_h%d_inst_low_way0" % i
        hi1 = "ifdp_ipdp_h%d_inst_high_way1" % i
        lo1 = "ifdp_ipdp_h%d_inst_low_way1" % i
        A("assign nwisa_h%d = nwisa_way0_hit ? {%s, %s} : {%s, %s};" %
          (i, hi, lo, hi1, lo1))
    A("assign nwisa_tap_acc_err  = ifdp_ipdp_acc_err | ipdp_ipctrl_ip_expt_vld;")
    A("assign nwisa_tap_pgflt    = ifdp_ipdp_mmu_pgflt;")
    A("// halfword PC bit0 = byte PC bit1: non-4B source -> FETCH_MISALIGNED")
    A("assign nwisa_tap_misalign = ifdp_ipdp_vpc[0];")
    A("")
    A("ct_nwisa_ifu_tap #(.PC_W(NWISA_PC_W)) u_nwisa_ifu_tap (")
    A("  .ifu_tap_vld          (ipctrl_ipdp_pipe_vld),")
    A("  .ifu_tap_vpc_hw       (ifdp_ipdp_vpc[NWISA_PC_W-2:0]),")
    for i in range(1, 9):
        A("  .ifu_tap_h%d           (nwisa_h%d)," % (i, i))
    A("  .ifu_tap_acc_err      (nwisa_tap_acc_err),")
    A("  .ifu_tap_mmu_pgflt    (nwisa_tap_pgflt),")
    A("  .ifu_tap_exc_misalign (nwisa_tap_misalign),")
    A("  .fetch_valid          (nwisa_tap_valid),")
    A("  .fetch_data           (nwisa_tap_data),")
    A("  .fetch_addr           (nwisa_tap_addr),")
    A("  .fetch_wmask          (nwisa_tap_wmask),")
    A("  .fetch_exc_vld        (nwisa_tap_exc_vld),")
    A("  .fetch_exc_vec        (nwisa_tap_exc_vec),")
    A("  .tap_line_half_offset (nwisa_tap_line_off)")
    A(");")
    A("// Backpressure maps fetch_valid && !fetch_ready into the vendor IB stall")
    A("// (ibctrl ibuf_ibctrl_stall / lbuf_ibctrl_stall inputs), which stalls")
    A("// ifctrl/pcgen/ipdp/ibdp coherently (see P3-B-REPORT).")
    A("assign nwisa_if_stall = nwisa_tap_valid & ~nwisa_fetch_ready;")
    A("")
    A("ct_nwisa_redirect_adapter #(.PC_W(NWISA_PC_W)) u_nwisa_redirect_adapter (")
    A("  .clk                     (forever_cpuclk),")
    A("  .cpurst_b                (cpurst_b),")
    A("  .flush_in                (nwisa_flush),")
    A("  .restart_pc_in           (nwisa_restart_pc),")
    A("  .bju_redirect_vld        (nwisa_redirect_bju_vld),")
    A("  .bju_redirect_pc         (nwisa_redirect_bju_pc),")
    A("  .rtu_redirect_vld        (nwisa_redirect_rtu_vld),")
    A("  .rtu_redirect_pc         (nwisa_redirect_rtu_pc),")
    A("  .exc_redirect_vld        (nwisa_redirect_exc_vld),")
    A("  .exc_redirect_pc         (nwisa_redirect_exc_pc),")
    A("  .cf_redirect_vld         (nwisa_cf_redirect_vld),")
    A("  .cf_redirect_pc          (nwisa_cf_redirect_pc),")
    A("  .flush_out               (nwisa_ad_flush_out),")
    A("  .restart_pc              (nwisa_ad_restart_pc),")
    A("  .vendor_redirect_vld     (nwisa_vendor_redirect_vld),")
    A("  .vendor_redirect_half_pc (nwisa_vendor_redirect_half_pc),")
    A("  .vendor_redirect_hi24    (nwisa_vendor_redirect_hi24),")
    A("  .misaligned_redirect     (nwisa_redirect_misaligned),")
    A("  .last_redirect_pc        (nwisa_redirect_pc_mon),")
    A("  .redirect_err            (nwisa_redirect_err)")
    A(");")
    A("")
    A("ct_nwisa_bfi_wrap #(.PC_W(NWISA_PC_W)) u_nwisa_bfi_wrap (")
    A("  .clk                 (forever_cpuclk),")
    A("  .cpurst_b            (cpurst_b),")
    A("  .bf_valid            (nwisa_bf_valid),")
    A("  .bf_ready            (nwisa_bf_ready),")
    A("  .bf_data             (nwisa_bf_data),")
    A("  .bf_len_bytes        (nwisa_bf_len_bytes),")
    A("  .bf_pc               (nwisa_bf_pc),")
    A("  .bf_fetch_exc_vld    (nwisa_bf_fetch_exc_vld),")
    A("  .bf_fetch_exc_vec    (nwisa_bf_fetch_exc_vec),")
    A("  .bf_redirect_vld     (nwisa_bf_redirect_vld),")
    A("  .bf_redirect_pc      (nwisa_bf_redirect_pc),")
    A("  .flush               (nwisa_bf_flush),")
    A("  .flush_in            (nwisa_ad_flush_out),")
    A("  .cf_redirect_vld     (nwisa_cf_redirect_vld),")
    A("  .cf_redirect_pc      (nwisa_cf_redirect_pc),")
    A("  .restart_pc          (nwisa_ad_restart_pc),")
    A("  .boot_pc             (nwisa_boot_pc),")
    A("  .pred_hint_en        (nwisa_pred_hint_en),")
    A("  .pred_hint_vld       (1'b0),")
    A("  .pred_hint_target_pc ({NWISA_PC_W{1'b0}}),")
    A("  .pred_pc             (nwisa_pred_pc),")
    A("  .pred_bundle_len     (nwisa_pred_bundle_len),")
    A("  .pred_bundle_vld     (nwisa_pred_bundle_vld),")
    A("  .fetch_valid         (nwisa_tap_valid),")
    A("  .fetch_ready         (nwisa_fetch_ready),")
    A("  .fetch_data          (nwisa_tap_data),")
    A("  .fetch_addr          (nwisa_tap_addr),")
    A("  .fetch_wmask         (nwisa_tap_wmask),")
    A("  .fetch_exc_vld       (nwisa_tap_exc_vld),")
    A("  .fetch_exc_vec       (nwisa_tap_exc_vec),")
    A("  .mon_fab_occ_words   (nwisa_mon_fab_occ),")
    A("  .mon_halted          (nwisa_mon_halted),")
    A("  .mon_next_pc         (nwisa_mon_next_pc)")
    A(");")
    A("")
    A("// NWISA byte-PC redirect -> vendor pcgen rtu chgflw port (39-bit halfword,")
    A("// high PC bits zero via rtu path; misaligned redirects are NOT sent to")
    A("// pcgen, they go only to the BFI framer FETCH_MISALIGNED halt frame;")
    A("// hi24 is required 0 for v1 PC_W=40).")
    A("assign nwisa_pcgen_chgflw_vld = nwisa_vendor_redirect_vld & ~(|nwisa_vendor_redirect_hi24);")
    A("assign nwisa_pcgen_chgflw_pc  = nwisa_vendor_redirect_half_pc[38:0];")
    A("")
    A("// Legacy RVC IBUF/IBDP -> ID instruction stream tie-off: NWISA ID")
    A("// boundary is driven by BFI->D2->D3->D4 (P3-C), not this legacy stream.")
    A("assign ifu_idu_ib_inst0_data = 73'b0;")
    A("assign ifu_idu_ib_inst0_vld  = 1'b0;")
    A("assign ifu_idu_ib_inst1_data = 73'b0;")
    A("assign ifu_idu_ib_inst1_vld  = 1'b0;")
    A("assign ifu_idu_ib_inst2_data = 73'b0;")
    A("assign ifu_idu_ib_inst2_vld  = 1'b0;")
    A("assign ifu_idu_ib_pipedown_gateclk = 1'b0;")
    A("// Lint-only consumption of diagnostic/legacy-isolation nets (no fanout).")
    A("assign nwisa_unused_ok = (^nwisa_tap_line_off) ^ (^nwisa_mon_fab_occ) ^")
    A("    nwisa_mon_halted ^ (^nwisa_mon_next_pc) ^")
    A("    (^nwisa_legacy_ib_inst0_data) ^ nwisa_legacy_ib_inst0_vld ^")
    A("    (^nwisa_legacy_ib_inst1_data) ^ nwisa_legacy_ib_inst1_vld ^")
    A("    (^nwisa_legacy_ib_inst2_data) ^ nwisa_legacy_ib_inst2_vld ^")
    A("    nwisa_legacy_ib_pipedown_gateclk;")
    A(DEF_ENDIF)
    return [l + "\n" for l in L]


def wrap_port(old_line, new_line, note):
    """Wrap a single legacy port connection line in ifdef/else/endif."""
    return {
        "kind": "wrap_port_line",
        "anchor": old_line,
        "new": [
            DEF_IFDEF + "\n",
            new_line,
            DEF_ELSE + "\n",
            old_line,
            DEF_ENDIF + "\n",
        ],
        "note": note,
    }


def edit_list():
    edits = []
    edits.append({
        "kind": "insert_before",
        "anchor": "  biu_ifu_rd_data,\n",
        "new": NEW_PORTS,
        "note": "P3-B NWISA_FRONTEND additive top-level ports (port list)",
    })
    edits.append({
        "kind": "insert_before",
        "anchor": "input   [127:0]  biu_ifu_rd_data;                     \n",
        "new": NEW_PORT_DECLS,
        "note": "P3-B NWISA_FRONTEND additive port direction declarations",
    })
    edits.append({
        "kind": "insert_before",
        "anchor": "wire             ibctrl_ipctrl_stall;                 \n",
        "new": NEW_WIRES,
        "note": "P3-B NWISA_FRONTEND internal wire declarations",
    })
    # --- ifdp precode tie-off (zero legacy RVC precode in NWISA build) ---
    edits.append(wrap_port(
        "  .icache_if_ifdp_precode0        (icache_if_ifdp_precode0       ),\n",
        "  .icache_if_ifdp_precode0        (32'b0                         ),\n",
        "ifdp precode input tied to 0 in NWISA build (no legacy RVC branch precode)"))
    edits.append(wrap_port(
        "  .icache_if_ifdp_precode1        (icache_if_ifdp_precode1       ),\n",
        "  .icache_if_ifdp_precode1        (32'b0                         ),\n",
        "ifdp precode input tied to 0 in NWISA build"))
    edits.append(wrap_port(
        "  .l1_refill_ifdp_precode         (l1_refill_ifdp_precode        ),\n",
        "  .l1_refill_ifdp_precode         (32'b0                         ),\n",
        "ifdp refill precode input tied to 0 in NWISA build"))
    # --- ibctrl stall inputs: inject NWISA backpressure, ignore legacy ibuf full ---
    edits.append(wrap_port(
        "  .ibuf_ibctrl_stall                  (ibuf_ibctrl_stall                 ),\n",
        "  .ibuf_ibctrl_stall                  (nwisa_if_stall                     ),\n",
        "ibctrl stall input = NWISA fetch backpressure (legacy ibuf full ignored)"))
    edits.append({
        "kind": "wrap_block",
        "anchor": [
            "  .lbuf_ibctrl_stall                  (lbuf_ibctrl_stall                 ),\n",
            "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),\n",
        ],
        "new": [
            DEF_IFDEF + "\n",
            "  .lbuf_ibctrl_stall                  (nwisa_if_stall                     ),\n",
            "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),\n",
            DEF_ELSE + "\n",
            "  .lbuf_ibctrl_stall                  (lbuf_ibctrl_stall                 ),\n",
            "  .pad_yy_icg_scan_en                 (pad_yy_icg_scan_en                ),\n",
            DEF_ENDIF + "\n",
        ],
        "note": "ibctrl lbuf stall input = NWISA fetch backpressure (same anchor context as ibctrl instance)",
    })
    edits.append(wrap_port(
        "  .ifu_idu_ib_pipedown_gateclk        (ifu_idu_ib_pipedown_gateclk       ),\n",
        "  .ifu_idu_ib_pipedown_gateclk        (nwisa_legacy_ib_pipedown_gateclk  ),\n",
        "route legacy ibctrl gateclk to internal net, gated at output in NWISA"))
    # --- ibdp -> ID stream route to internal, gated at top output ---
    for i in (0, 1, 2):
        edits.append(wrap_port(
            "  .ifu_idu_ib_inst%d_data            (ifu_idu_ib_inst%d_data           ),\n" % (i, i),
            "  .ifu_idu_ib_inst%d_data            (nwisa_legacy_ib_inst%d_data      ),\n" % (i, i),
            "route legacy ibdp inst%d data to internal net (NWISA ties off ID stream)" % i))
        edits.append(wrap_port(
            "  .ifu_idu_ib_inst%d_vld             (ifu_idu_ib_inst%d_vld            ),\n" % (i, i),
            "  .ifu_idu_ib_inst%d_vld             (nwisa_legacy_ib_inst%d_vld       ),\n" % (i, i),
            "route legacy ibdp inst%d vld to internal net (NWISA ties off ID stream)" % i))
    # --- ibuf: suppress legacy create in NWISA build so ibuf stays empty ---
    edits.append(wrap_port(
        "  .ibctrl_ibuf_create_vld           (ibctrl_ibuf_create_vld          ),\n",
        "  .ibctrl_ibuf_create_vld           (1'b0                            ),\n",
        "NWISA: suppress legacy IBUF entry creation (ibuf stays empty; no IF stall)"))
    # --- pcgen redirect inputs: NWISA adapter drives the vendor rtu chgflw
    # port (higher priority than legacy iu in pcgen.v:407-416; 39-bit halfword
    # PC, high bits zero by rtu path).  Legacy rtu_ifu_chgflw is replaced
    # (NWISA RTU/BJU/exception redirects enter adapter via nwisa_redirect_*).
    edits.append({
        "kind": "wrap_block",
        "anchor": [
            "  .rtu_ifu_chgflw_pc                    (rtu_ifu_chgflw_pc                   ),\n",
            "  .rtu_ifu_chgflw_vld                   (rtu_ifu_chgflw_vld                  ),\n",
        ],
        "new": [
            DEF_IFDEF + "\n",
            "  .rtu_ifu_chgflw_pc                    (nwisa_pcgen_chgflw_pc               ),\n",
            "  .rtu_ifu_chgflw_vld                   (nwisa_pcgen_chgflw_vld              ),\n",
            DEF_ELSE + "\n",
            "  .rtu_ifu_chgflw_pc                    (rtu_ifu_chgflw_pc                   ),\n",
            "  .rtu_ifu_chgflw_vld                   (rtu_ifu_chgflw_vld                  ),\n",
            DEF_ENDIF + "\n",
        ],
        "note": "pcgen NWISA byte-PC redirect drive via rtu chgflw port "
                "(39-bit halfword PC, higher priority than legacy iu)",
    })
    # --- instantiate splice modules at end of module ---
    edits.append({
        "kind": "insert_before",
        "anchor": "// &ModuleEnd; @344\n",
        "new": build_end_block(),
        "note": "P3-B splice instances + logic (tap, redirect adapter, bfi_wrap, pcgen redirect mux, legacy ID tie-off)",
    })
    return edits


def tokenize(text):
    # Remove comments and whitespace; keep all other tokens (preproc directives
    # are stripped by default-expansion extraction separately).
    text = re.sub(r"//[^\n]*", "", text)
    return re.findall(r"[A-Za-z0-9_.$]+|[^\sA-Za-z0-9_.$]", text)


def default_expand(staged_text):
    """Resolve our own ifdef/else blocks for default build (NWISA undefined)."""
    out = []
    stack = []  # list of (active_if_branch_taken, in_else)
    for line in staged_text.splitlines(True):
        s = line.strip()
        if s.startswith("`ifdef NWISA_FRONTEND"):
            stack.append("then")
            continue
        if s == "`else" and stack:
            stack[-1] = "else"
            continue
        if s == "`endif" and stack:
            stack.pop()
            continue
        # active if stack all in else or no conditional
        active = True
        for st in stack:
            if st == "then":
                active = False
        if active:
            out.append(line)
    return "".join(out)


def apply_edits(src_text, edits, report):
    text = src_text
    for idx, e in enumerate(edits):
        if e["kind"] == "insert_before":
            anchor = e["anchor"]
            cnt = text.count(anchor)
            if cnt != 1:
                raise RuntimeError("edit %d anchor count=%d: %r" % (idx, cnt, anchor))
            pos = text.index(anchor)
            text = text[:pos] + "".join(e["new"]) + text[pos:]
            report.append({
                "id": "P3B-IFU-TOP-%02d" % (idx + 1),
                "kind": "insert_before",
                "anchor": anchor.rstrip("\n"),
                "inserted": [l.rstrip("\n") for l in e["new"]],
                "note": e["note"],
            })
        elif e["kind"] == "wrap_port_line":
            anchor = e["anchor"]
            cnt = text.count(anchor)
            if cnt != 1:
                raise RuntimeError("edit %d anchor count=%d: %r" % (idx, cnt, anchor))
            pos = text.index(anchor)
            text = text[:pos] + "".join(e["new"]) + text[pos + len(anchor):]
            report.append({
                "id": "P3B-IFU-TOP-%02d" % (idx + 1),
                "kind": "wrap_ifdef_line",
                "anchor": anchor.rstrip("\n"),
                "replacement": [l.rstrip("\n") for l in e["new"]],
                "note": e["note"],
            })
        elif e["kind"] == "wrap_block":
            anchor = "".join(e["anchor"])
            cnt = text.count(anchor)
            if cnt != 1:
                raise RuntimeError("edit %d block anchor count=%d" % (idx, cnt))
            pos = text.index(anchor)
            text = text[:pos] + "".join(e["new"]) + text[pos + len(anchor):]
            report.append({
                "id": "P3B-IFU-TOP-%02d" % (idx + 1),
                "kind": "wrap_ifdef_block",
                "anchor": [l.rstrip("\n") for l in e["anchor"]],
                "replacement": [l.rstrip("\n") for l in e["new"]],
                "note": e["note"],
            })
        else:
            raise RuntimeError("unknown edit kind %r" % e["kind"])
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    vendor_path = os.path.join(ROOT, VENDOR_REL)
    staged_path = os.path.join(ROOT, STAGED_REL)
    spec_path = os.path.join(ROOT, SPEC_REL)

    # P3-C generation transcription: once the vendored tree carries the
    # generated `ifdef NWISA_FRONTEND blocks, the P3-B reference edits are
    # reproduced from the frozen pristine vendor baseline (same source the
    # deterministic generator anchors on).  Fall back to the working tree
    # before transcription.
    import subprocess
    rel = VENDOR_REL.replace(os.sep, "/")
    res = subprocess.run(
        ["git", "show", "vendor-openc910-baseline:" + rel],
        cwd=ROOT, capture_output=True)
    if res.returncode == 0:
        src_bytes = res.stdout
    else:
        src_bytes = open(vendor_path, "rb").read()
    src_text = src_bytes.decode("utf-8")
    report = []
    staged_text = apply_edits(src_text, edit_list(), report)
    staged_bytes = staged_text.encode("utf-8")

    # default-build token identity self-check (our ifdef blocks resolve out)
    exp_text = default_expand(staged_text)
    tok_src = tokenize(src_text)
    tok_def = tokenize(exp_text)
    if tok_src != tok_def:
        print("P3B_IFU_SURGERY default token identity FAIL src=%d def=%d" %
              (len(tok_src), len(tok_def)))
        sys.exit(1)

    sites = []
    for op in report:
        sites.append({
            "id": op["id"],
            "action": op["kind"],
            "anchor": op["anchor"] if isinstance(op["anchor"], list) else [op["anchor"]],
            "new_lines": op.get("inserted", op.get("replacement", [])),
            "note": op["note"],
        })
    spec = {
        "schema": "nwisa-surgery-spec-1",
        "lane": "P3-B",
        "target": VENDOR_REL,
        "define": "NWISA_FRONTEND",
        "source_sha256": sha256_bytes(src_bytes),
        "staged_path": STAGED_REL,
        "staged_sha256": sha256_bytes(staged_bytes),
        "default_token_identity_ok": 1,
        "note": "P3-C owns core/generator/nwisa_surgery.py; transcribe these "
                "anchored ifdef additions into the deterministic generator. "
                "Spec is advisory machine-readable; staged copy is the "
                "reference implementation pending P3-C generation.",
        "operations": report,
        "files": [{
            "path": VENDOR_REL,
            "staged": STAGED_REL,
            "reproduce": "python3 core/tb/p3b_ifu_surgery.py --check",
            "define": "NWISA_FRONTEND",
            "anchor_note": "anchors match pristine ct_ifu_top.v exact-once "
                           "after trailing-space rstrip; all inserted lines "
                           "are inside `ifdef NWISA_FRONTEND or the legacy "
                           "line is preserved in the `else branch",
            "sites": sites,
        }],
    }
    spec_text = json.dumps(spec, indent=1, sort_keys=True) + "\n"

    if args.check:
        ok = True
        if not os.path.exists(staged_path) or open(staged_path, "rb").read() != staged_bytes:
            print("P3B_IFU_SURGERY check FAIL staged mismatch")
            ok = False
        if not os.path.exists(spec_path) or open(spec_path, "r", encoding="utf-8").read() != spec_text:
            print("P3B_IFU_SURGERY check FAIL spec mismatch")
            ok = False
        if not ok:
            sys.exit(1)
        print("P3B_IFU_SURGERY check OK operations=%d default_tokens=%d staged_sha256=%s" %
              (len(report), len(tok_src), spec["staged_sha256"]))
        return

    os.makedirs(os.path.dirname(staged_path), exist_ok=True)
    with open(staged_path, "wb") as f:
        f.write(staged_bytes)
    os.makedirs(os.path.dirname(spec_path), exist_ok=True)
    with open(spec_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(spec_text)
    print("P3B_IFU_SURGERY wrote %s (%d operations) and %s" %
          (STAGED_REL, len(report), SPEC_REL))
    print("P3B_IFU_SURGERY default_token_identity_ok=1 tokens=%d staged_sha256=%s" %
          (len(tok_src), spec["staged_sha256"]))


if __name__ == "__main__":
    main()
