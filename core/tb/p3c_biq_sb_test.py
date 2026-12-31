#!/usr/bin/env python3
"""P3-C BIQ 81-bit view + per-uop sideband assembly golden test (contract 7.1/3.3).

1) ct_nwisa_biq_view vs golden 81-bit layout (cf_kind/imm/src0/dst/guard/
   pred_hint/bundle_len; guard/pred canonicalization flags).
2) ct_nwisa_sb_assemble vs frozen 26-bit sideband layout from D4 packet +
   pcfifo final vld/id.
3) Structural transport checks on generated vendor IDU/ROB ifdef blocks
   (same-write-enable register gating + NWISA_FRONTEND guards/markers).
Prints NWDEC_P3_BIQ FINAL and NWDEC_P3_SIDEBAND FINAL.
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(os.environ.get("TMPDIR", "/tmp/opencode")) / "p3c_biq"
sys.path.insert(0, str(ROOT / "core" / "generator"))
import uisa_spec as U  # noqa: E402

LL = U.LUOP_LAYOUT_NWISA
ML = U.MACRO_LAYOUT
VALID_CF = {0, 2, 3, 4, 8, 9}


def pack_luop(vals):
    x = 0
    for k, v in vals.items():
        lo, w = LL[k]
        x |= (v & ((1 << w) - 1)) << lo
    return x


def fld(x, name):
    lo, w = LL[name]
    return (x >> lo) & ((1 << w) - 1)


def pack_macro(vals):
    x = 0
    for k, v in vals.items():
        lo, w = ML[k]
        x |= (v & ((1 << w) - 1)) << lo
    return x


def mfld(x, name):
    lo, w = ML[name]
    return (x >> lo) & ((1 << w) - 1)


def golden_biq(luop, ref, cf, blen, phint):
    imm = fld(luop, "imm") & 0xFFFFFFFF
    cf_ok = cf in VALID_CF
    is_direct = cf in (2, 3)
    is_ind = cf in (9, 4)
    is_call = cf == 3
    imm_o = imm if is_direct else 0
    if is_ind:
        src0_o = ((fld(luop, "src0_vld") & 1) << 10) | \
                 ((fld(luop, "src0_idx") & 0x3F) << 4) | \
                 (fld(luop, "src0_class") & 0xF)
    else:
        src0_o = 0
    if is_call:
        dst_o = (1 << 10) | (31 << 4) | 0
    else:
        dst_o = ((fld(luop, "dst_vld") & 1) << 10) | \
                ((fld(luop, "dst_idx") & 0x3F) << 4) | \
                (fld(luop, "dst_class") & 0xF)
    attr = fld(luop, "attributes")
    attr_pred = (attr >> 12) & 1
    pidx = fld(luop, "pred_src_idx") & 0x3F
    pvld = fld(luop, "pred_src_vld") & 1
    gvld = attr_pred & pvld
    oor = gvld & ((pidx >> 5) & 1)
    norm_bad = attr_pred & (pvld ^ 1)
    biq = (ref & 0xFF) | ((cf & 0xF) << 8) | (imm_o << 12) | \
          (src0_o << 44) | (dst_o << 55) | (gvld << 66) | \
          ((pidx & 0x1F) << 67) | ((0 << 1 | (phint & 1)) << 72) | \
          ((blen & 0x7F) << 74)
    return biq, oor, (0 if cf_ok else 1), norm_bad


TB_BIQ = r'''
module tb_p3c_biq;
reg [201:0] luop;
reg [7:0] isa_meta_ref;
reg [3:0] cf_kind;
reg [6:0] bundle_len;
reg pred_hint;
wire [80:0] biq;
wire guard_pred_oor, cf_kind_rsvd, guard_norm_bad;
reg [8*2048-1:0] stim_path, out_path;
integer fd, fdo, rc, idx;
reg [201:0] v_luop;
integer v_ref, v_cf, v_len, v_ph;
ct_nwisa_biq_view u_dut (
  .luop(luop), .isa_meta_ref(isa_meta_ref), .cf_kind(cf_kind),
  .bundle_len(bundle_len), .pred_hint(pred_hint), .biq(biq),
  .guard_pred_oor(guard_pred_oor), .cf_kind_rsvd(cf_kind_rsvd),
  .guard_norm_bad(guard_norm_bad)
);
initial begin
  if (!$value$plusargs("IN=%s", stim_path)) begin $display("TB ERROR IN"); $finish; end
  if (!$value$plusargs("OUT=%s", out_path)) begin $display("TB ERROR OUT"); $finish; end
  fd = $fopen(stim_path, "r"); fdo = $fopen(out_path, "w");
  idx = 0;
  while (!$feof(fd)) begin
    rc = $fscanf(fd, "%h %h %h %h %h\n", v_luop, v_ref, v_cf, v_len, v_ph);
    if (rc == 5) begin
      luop = v_luop;
      isa_meta_ref = v_ref[7:0];
      cf_kind = v_cf[3:0];
      bundle_len = v_len[6:0];
      pred_hint = v_ph[0];
      #1;
      $fwrite(fdo, "B %0d %h %0d %0d %0d\n", idx, biq,
              guard_pred_oor, cf_kind_rsvd, guard_norm_bad);
      idx = idx + 1;
    end
  end
  $fclose(fd); $fclose(fdo); $finish;
end
endmodule
'''

TB_SB = r'''
module tb_p3c_sb;
reg [3:0] pkt_slot_vld;
reg [4*202-1:0] pkt_luop;
reg [4*49-1:0] pkt_macro_t;
reg [3:0] pcfifo_vld;
reg [4*5-1:0] pcfifo_id;
wire [4*26-1:0] nwisa_sb;
wire [3:0] nwisa_sb_vld;
reg [8*4096-1:0] stim_path, out_path;
integer fd, fdo, rc, idx, i;
reg [201:0] v_l0, v_l1, v_l2, v_l3;
reg [48:0] v_m0, v_m1, v_m2, v_m3;
integer v_sv, v_pv, v_pi;
reg [201:0] lus [0:3];
reg [48:0] mts [0:3];
ct_nwisa_sb_assemble u_dut (
  .pkt_slot_vld(pkt_slot_vld), .pkt_luop(pkt_luop),
  .pkt_macro_t(pkt_macro_t), .pcfifo_vld(pcfifo_vld),
  .pcfifo_id(pcfifo_id), .nwisa_sb(nwisa_sb), .nwisa_sb_vld(nwisa_sb_vld)
);
initial begin
  if (!$value$plusargs("IN=%s", stim_path)) begin $display("TB ERROR IN"); $finish; end
  if (!$value$plusargs("OUT=%s", out_path)) begin $display("TB ERROR OUT"); $finish; end
  fd = $fopen(stim_path, "r"); fdo = $fopen(out_path, "w");
  idx = 0;
  lus[0]=0; lus[1]=0; lus[2]=0; lus[3]=0;
  mts[0]=0; mts[1]=0; mts[2]=0; mts[3]=0;
  while (!$feof(fd)) begin
    rc = $fscanf(fd, "%h %h %h %h %h %h %h %h %h %h %h\n",
                 v_sv, v_pv, v_pi, v_l0, v_l1, v_l2, v_l3,
                 v_m0, v_m1, v_m2, v_m3);
    if (rc == 11) begin
      pkt_slot_vld = v_sv[3:0];
      pcfifo_vld = v_pv[3:0];
      pcfifo_id = v_pi[19:0];
      lus[0] = v_l0; lus[1] = v_l1; lus[2] = v_l2; lus[3] = v_l3;
      mts[0] = v_m0; mts[1] = v_m1; mts[2] = v_m2; mts[3] = v_m3;
      for (i = 0; i < 4; i = i + 1) begin
        pkt_luop[i*202 +: 202] = lus[i];
        pkt_macro_t[i*49 +: 49] = mts[i];
      end
      #1;
      $fwrite(fdo, "S %0d %h %0d\n", idx, nwisa_sb, nwisa_sb_vld);
      idx = idx + 1;
    end
  end
  $fclose(fd); $fclose(fdo); $finish;
end
endmodule
'''


def golden_sb(luop, macro, pcfv, pcfid):
    ref = mfld(macro, "isa_meta_ref")
    gseq = fld(luop, "group_seq")
    first = fld(luop, "first")
    last = fld(luop, "last")
    fslot = fld(luop, "fault_slot")
    return (ref | (gseq << 8) | (first << 14) | (last << 15) |
            (fslot << 16) | ((pcfv & 1) << 20) | ((pcfid & 0x1F) << 21))


def rand_luop(rng, guard=None):
    vals = {
        "op_class": rng.randrange(32), "function_id": rng.randrange(256),
        "ext_func": rng.randrange(1 << 16),
        "src0_class": rng.randrange(16), "src0_idx": rng.randrange(64),
        "src0_vld": rng.randrange(2), "src1_class": rng.randrange(16),
        "src1_idx": rng.randrange(64), "src1_vld": rng.randrange(2),
        "src2_class": rng.randrange(16), "src2_idx": rng.randrange(64),
        "src2_vld": rng.randrange(2), "dst_class": rng.randrange(16),
        "dst_idx": rng.randrange(64), "dst_vld": rng.randrange(2),
        "pred_src_class": rng.randrange(16),
        "pred_src_idx": rng.randrange(64), "pred_src_vld": rng.randrange(2),
        "pred_dst_class": rng.randrange(16),
        "pred_dst_idx": rng.randrange(64), "pred_dst_vld": rng.randrange(2),
        "operand_size": rng.randrange(16), "result_mode": rng.randrange(16),
        "imm": rng.randrange(1 << 64), "imm_kind": rng.randrange(4),
        "pc_src": rng.randrange(2), "macro_ref": rng.randrange(16),
        "group_seq": rng.randrange(64), "first": rng.randrange(2),
        "last": rng.randrange(2), "attributes": rng.randrange(1 << 16),
        "fault_slot": rng.randrange(16),
    }
    if guard is not None:
        vals["attributes"] = (vals["attributes"] & ~(1 << 12)) | ((guard >> 0) << 12)
    return pack_luop(vals)


def structural_checks():
    """Same-write-enable / NWISA guard / marker audit on generated IDU.blocks."""
    checks = 0
    viol = 0
    idu = ROOT / "C910_RTL_FACTORY/gen_rtl/idu/rtl"
    rtu = ROOT / "C910_RTL_FACTORY/gen_rtl/rtu/rtl"
    req = {
        idu / "ct_idu_id_dp.v": [
            "ifdef NWISA_FRONTEND", "nwisa_sb_id_r[103:0] <= nwisa_sb_id_in",
            "else if(!ctrl_dp_id_stall)", "assign nwisa_sb_id_out"],
        idu / "ct_idu_ir_dp.v": [
            "ifdef NWISA_FRONTEND", "else if(!ctrl_ir_stall)",
            "nwisa_sb_ir_r[103:0] <= nwisa_sb_id_in",
            "assign nwisa_sb_ir_out"],
        idu / "ct_idu_is_pipe_entry.v": [
            "ifdef NWISA_FRONTEND", "entry_nwisa_sb[25:0] <= x_create_nwisa",
            "else if(x_create_dp_en)", "assign x_read_nwisa[25:0]"],
        idu / "ct_idu_is_dp.v": [
            "ifdef NWISA_FRONTEND", "is_inst0_create_nwisa_sb[25:0]",
            "ctrl_xx_is_inst_sel[2:0]", "nwisa_biq_create0[80:0]",
            "idu_rtu_rob_create3_nwisa_sb[25:0]"],
        idu / "ct_idu_is_biq_entry.v": [
            "ifdef NWISA_FRONTEND", "nwisa_biq_r[80:0] <= x_create_nwisa",
            "else if(x_create_dp_en)", "assign x_read_nwisa[80:0]"],
        idu / "ct_idu_is_biq.v": [
            "ifdef NWISA_FRONTEND", "biq_entry0_create_nwisa[80:0]",
            "biq_entry11_read_nwisa[80:0]", "biq_dp_issue_read_nwisa[80:0]"],
        idu / "ct_idu_rf_dp.v": [
            "ifdef NWISA_FRONTEND", "else if(biq_xx_issue_en)",
            "rf_pipe2_nwisa_biq[80:0] <= biq_dp_issue_read_nwisa",
            "assign idu_iu_rf_pipe2_nwisa_biq"],
        idu / "ct_idu_top.v": [
            "ifdef NWISA_FRONTEND", "nwisa_sb_id_in",
            "nwisa_biq_slot0", "idu_iu_rf_pipe2_nwisa_biq"],
        rtu / "ct_rtu_rob.v": [
            "ifdef NWISA_FRONTEND", "ct_nwisa_rob_meta",
            "rob_read0_entry_data[ROB_VLD]", "retire_rob_flush"],
        rtu / "ct_rtu_top.v": [
            "ifdef NWISA_FRONTEND", "nwisa_retire_vld", "rob_nwisa_sb0"],
        ROOT / "C910_RTL_FACTORY/gen_rtl/cpu/rtl/ct_core.v": [
            "ifdef NWISA_FRONTEND", "ct_nwisa_uop_emit",
            "ct_nwisa_mmt", "ct_nwisa_rob_pc", "nwisa_fault_pc"],
    }
    for path, needles in req.items():
        txt = path.read_text()
        if "DO-NOT-EDIT" not in txt:
            viol += 1
        for n in needles:
            checks += 1
            if n not in txt:
                viol += 1
                print("structural missing", path.name, n)
    return checks, viol


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    rng = random.Random(0xB1A5)
    # ---- BIQ view ----
    tb = WORK / "tb_p3c_biq.v"
    tb.write_text(TB_BIQ)
    vvp = WORK / "biq.vvp"
    subprocess.run(["iverilog", "-g2001", "-Icore/generated", "-o", str(vvp),
                    "core/rtl/ct_nwisa_biq_view.v", str(tb)], cwd=ROOT,
                   check=True)
    vecs = []
    def addlu(lu, ref, cf, blen, ph):
        vecs.append((lu, ref, cf, blen, ph))
    def mk(**kw):
        d = {"attributes": 0, "pred_src_vld": 0, "pred_src_idx": 0,
             "imm": 0, "src0_vld": 0, "src0_idx": 0, "src0_class": 0,
             "dst_vld": 0, "dst_idx": 0, "dst_class": 0}
        d.update(kw)
        return pack_luop(d)
    # directed: seq, direct jmp/call, indirect, ret, trap, guards
    addlu(mk(), 1, 0, 8, 0)
    addlu(mk(imm=0xFFFFFFF0, src0_vld=1, src0_idx=5, src0_class=0), 2, 2, 16, 1)
    addlu(mk(imm=0x7FFFFFF0, dst_vld=1, dst_idx=7, dst_class=0), 3, 3, 12, 0)
    addlu(mk(src0_vld=1, src0_idx=31, src0_class=0, imm=0x12345678), 4, 9, 8, 1)
    addlu(mk(src0_vld=1, src0_idx=31, src0_class=0), 5, 4, 8, 0)
    addlu(mk(imm=0xDEADBEEF), 6, 8, 8, 0)
    addlu(mk(attributes=(1 << 12), pred_src_vld=1, pred_src_idx=5), 7, 2, 8, 1)
    addlu(mk(attributes=(1 << 12), pred_src_vld=1, pred_src_idx=0), 8, 2, 8, 0)
    addlu(mk(attributes=(1 << 12), pred_src_vld=1, pred_src_idx=40), 9, 2, 8, 1)
    addlu(mk(attributes=(1 << 12), pred_src_vld=0, pred_src_idx=5), 10, 2, 8, 0)
    addlu(mk(imm=0x12345678), 11, 1, 8, 0)  # reserved cf
    addlu(mk(imm=0xCAFEBABE, src0_vld=1, src0_idx=9, src0_class=3),
          12, 6, 8, 0)  # reserved cf indirect-like
    for _ in range(400):
        cf = rng.randrange(16)
        lu = rand_luop(rng)
        # bias guard configurations
        vals_attr = (lu >> LL["attributes"][0]) & ((1 << LL["attributes"][1]) - 1)
        if rng.random() < 0.5:
            vals_attr = (vals_attr & ~(1 << 12)) if rng.random() < 0.3 \
                else (vals_attr | (1 << 12))
        lu = (lu & ~(((1 << LL["attributes"][1]) - 1) << LL["attributes"][0])) | \
             (vals_attr << LL["attributes"][0])
        addlu(lu, rng.randrange(256), cf, rng.randrange(128), rng.randrange(2))
    stim_path = WORK / "biq_stim.txt"
    with open(stim_path, "w") as f:
        for (lu, ref, cf, blen, ph) in vecs:
            f.write("%x %x %x %x %x\n" % (lu, ref, cf, blen, ph))
    out_path = WORK / "biq_out.txt"
    subprocess.run(["vvp", str(vvp), f"+IN={stim_path}", f"+OUT={out_path}"],
                   cwd=ROOT, check=True, capture_output=True)
    mismatches = 0
    fields = 0
    lines = out_path.read_text().splitlines()
    for (lu, ref, cf, blen, ph), ln in zip(vecs, lines):
        t = ln.split()
        got_biq = int(t[2], 16)
        got_flags = (int(t[3]), int(t[4]), int(t[5]))
        exp, eo, er, en = golden_biq(lu, ref, cf, blen, ph)
        fields += 81 + 3
        if got_biq != exp or got_flags != (eo, er, en):
            mismatches += 1
            if mismatches <= 5:
                print("BIQ mismatch", hex(exp), hex(got_biq), (eo, er, en),
                      got_flags)
    if len(lines) != len(vecs):
        mismatches += 1
        print("BIQ line count", len(lines), len(vecs))

    # ---- sideband assembly ----
    tbs = WORK / "tb_p3c_sb.v"
    tbs.write_text(TB_SB)
    vvps = WORK / "sb.vvp"
    subprocess.run(["iverilog", "-g2001", "-Icore/generated", "-o", str(vvps),
                    "core/rtl/ct_nwisa_sideband.v", str(tbs)], cwd=ROOT,
                   check=True)
    svecs = []
    for k in range(300):
        sv = rng.randrange(16)
        pv = rng.randrange(16)
        pi = rng.randrange(1 << 20)
        lus = []
        mts = []
        for s in range(4):
            vals = {
                "group_seq": rng.randrange(64), "first": rng.randrange(2),
                "last": rng.randrange(2), "fault_slot": rng.randrange(16),
            }
            lus.append(pack_luop(vals))
            mts.append(pack_macro({"isa_meta_ref": rng.randrange(256),
                                   "inst_len": rng.randrange(128),
                                   "control_flow_kind": rng.randrange(16)}))
        svecs.append((sv, pv, pi, lus, mts))
    sstim = WORK / "sb_stim.txt"
    with open(sstim, "w") as f:
        for (sv, pv, pi, lus, mts) in svecs:
            f.write("%x %x %x %x %x %x %x %x %x %x %x\n" %
                    (sv, pv, pi, lus[0], lus[1], lus[2], lus[3],
                     mts[0], mts[1], mts[2], mts[3]))
    sout = WORK / "sb_out.txt"
    subprocess.run(["vvp", str(vvps), f"+IN={sstim}", f"+OUT={sout}"],
                   cwd=ROOT, check=True, capture_output=True)
    sbviol = 0
    sbchecks = 0
    slines = sout.read_text().splitlines()
    for (sv, pv, pi, lus, mts), ln in zip(svecs, slines):
        t = ln.split()
        got = int(t[2], 16)
        got_vld = int(t[3], 10)
        sbchecks += 5
        if got_vld != sv:
            sbviol += 1
        for s in range(4):
            exp = golden_sb(lus[s], mts[s], (pv >> s) & 1,
                            (pi >> (5 * s)) & 0x1F)
            got_s = (got >> (26 * s)) & ((1 << 26) - 1)
            sbchecks += 1
            if got_s != exp:
                sbviol += 1
                if sbviol <= 5:
                    print("SB mismatch slot", s, hex(exp), hex(got_s))
    if len(slines) != len(svecs):
        sbviol += 1
    s_checks, s_struct_viol = structural_checks()
    s_checks += sbchecks
    s_viol = sbviol + s_struct_viol

    print("NWDEC_P3_BIQ FINAL vectors=%d fields=%d mismatches=%d errors=%d"
          % (len(vecs), fields, mismatches, mismatches))
    print("NWDEC_P3_SIDEBAND FINAL uops=%d checks=%d violations=%d"
          % (len(svecs) * 4, s_checks, s_viol))
    return 0 if (mismatches == 0 and s_viol == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
