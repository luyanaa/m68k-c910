{
  "_schema": "p3d-iu-anchors-v1",
  "_status": "PENDING P3-C GENERATION: P3-D lane delivers machine-readable anchor/site specs and staged reference blocks only. P3-C owns core/generator/nwisa_surgery.py and transcribes these into deterministic DO-NOT-EDIT generated NWISA_FRONTEND blocks; no vendored file is edited by P3-D.",
  "_notes": [
    "All inserted lines sit strictly inside `ifdef NWISA_FRONTEND (or wrap the legacy instance in `ifndef NWISA_FRONTEND) so default-build preprocessed tokens are unchanged.",
    "Anchor matching convention follows core/generator/vendor_surgery.py: compare after rstrip(), anchor sequence must match exact-once in pristine legacy file.",
    "PC_W v1 = 40 is baked into leaf port widths (static record 91 bits, pop record 135 bits, 3-pop 405 bits, create 2x91=182 bits); future PC_W>40 would parameterize ports via a contract version bump.",
    "ct_iu_special.v, ct_iu_bju_pcfifo.v, ct_iu_bju_pcfifo_entry.v, ct_iu_bju_pcfifo_read_entry.v: NO EDIT in Pass 3. NWISA pcfifo is a new module replacing the ct_iu_bju pcfifo instance; legacy pcfifo leaf files stay pristine for default build. ct_iu_special.v remains 40-bit compatible v1 and legacy split_short link path is unused in NWISA (arm computes link metadata; Pass 5 wires physical link writeback).",
    "Trap metadata leaf input nwisa_bju_trap_present is supplied from MMT/macro_t by P3-C ct_core; tie 0 is legal for Pass 3 metadata smoke when unwired.",
    "guard_taken_i is tied 1'b1 inside the staged ct_iu_bju arm instantiation (Pass 3 guard stub; Pass 5 rewires to predicate read)."
  ],
  "files": [
    {
      "path": "C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_bju.v",
      "sites": [
        {
          "id": "BJU_DECLS_IO",
          "action": "insert_after",
          "anchor": [
            "// &Ports; @32"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_bju.blocks.vh",
          "block_id": "BJU_DECLS_IO",
          "effect": "ifdef NWISA_FRONTEND input/output direction+width declarations for all 35 BJU_PORT_LIST leaf ports (repair: P3-D staged blocks omitted these; widths from frozen leaf_ports)"
        },
        {
          "id": "BJU_PRE_INSTANCE",
          "action": "insert_before",
          "anchor": [
            "// &Instance(\"ct_iu_bju_pcfifo\", \"x_ct_iu_bju_pcfifo\"); @40"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_bju.blocks.vh",
          "block_id": "BJU_PRE_INSTANCE",
          "effect": "NWISA regs/wires declarations inside ifdef NWISA_FRONTEND; open ifndef NWISA_FRONTEND to skip legacy pcfifo instance"
        },
        {
          "id": "BJU_POST_INSTANCE",
          "action": "insert_after",
          "anchor": [
            "  .rtu_iu_rob_read0_pcfifo_vld        (rtu_iu_rob_read0_pcfifo_vld       ),",
            "  .rtu_iu_rob_read1_pcfifo_vld        (rtu_iu_rob_read1_pcfifo_vld       ),",
            "  .rtu_iu_rob_read2_pcfifo_vld        (rtu_iu_rob_read2_pcfifo_vld       ),",
            "  .rtu_iu_rob_read_pcfifo_gateclk_vld (rtu_iu_rob_read_pcfifo_gateclk_vld),",
            "  .rtu_yy_xx_flush                    (rtu_yy_xx_flush                   )",
            ");"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_bju.blocks.vh",
          "block_id": "BJU_POST_INSTANCE",
          "effect": "close ifndef; ifdef NWISA_FRONTEND: instantiate ct_nwisa_bju_pcfifo, ct_nwisa_bju_arm, EX1 capture, EX2 completion writeback, tie-offs and legacy read wires"
        },
        {
          "id": "BJU_PORT_LIST",
          "action": "insert_between",
          "anchor": [
            "  rtu_yy_xx_flush",
            ");"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_bju.blocks.vh",
          "block_id": "BJU_PORT_LIST",
          "effect": "comma-prefixed ifdef NWISA_FRONTEND leaf port list (9 inputs + 26 outputs)"
        }
      ]
    },
    {
      "path": "C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_top.v",
      "sites": [
        {
          "id": "TOP_PORT_LIST",
          "action": "insert_between",
          "anchor": [
            "  vfpu_iu_ex2_pipe7_mfvr_preg",
            ");"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_top.blocks.vh",
          "block_id": "TOP_PORT_LIST",
          "effect": "comma-prefixed ifdef NWISA_FRONTEND leaf port list"
        },
        {
          "id": "TOP_DECLS_IO",
          "action": "insert_after",
          "anchor": [
            "input   [6 :0]  vfpu_iu_ex2_pipe7_mfvr_preg;"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_top.blocks.vh",
          "block_id": "TOP_DECLS_IO",
          "effect": "ifdef input/output port declarations for leaf list"
        },
        {
          "id": "TOP_DECLS_WIRE",
          "action": "insert_after",
          "anchor": [
            "wire    [6 :0]  vfpu_iu_ex2_pipe7_mfvr_preg;"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_top.blocks.vh",
          "block_id": "TOP_DECLS_WIRE",
          "effect": "ifdef wire declarations for leaf list"
        },
        {
          "id": "TOP_BJU_CONNECTIONS",
          "action": "insert_after",
          "anchor": [
            "  .rtu_iu_rob_read_pcfifo_gateclk_vld (rtu_iu_rob_read_pcfifo_gateclk_vld),",
            "  .rtu_yy_xx_flush                    (rtu_yy_xx_flush                   )"
          ],
          "block_file": "core/rtl/p3d_iu_staged/ct_iu_top.blocks.vh",
          "block_id": "TOP_BJU_CONNECTIONS",
          "effect": "comma-prefixed ifdef connections on x_ct_iu_bju instance for all leaf ports"
        }
      ]
    }
  ],
  "no_edit_files": [
    {
      "path": "C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_special.v",
      "reason": "Pass 3 v1 PC_W=40 matches vendor special 40-bit interface; NWISA call link metadata is computed in ct_nwisa_bju_arm and legacy ID split_short pseudo-auipc is unused in NWISA build. Pass 5 physical r31 link writeback / guard gating revisits special only if needed."
    },
    {
      "path": "C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_bju_pcfifo.v",
      "reason": "Legacy pcfifo kept pristine for default build; NWISA build replaces the ct_iu_bju instance with ct_nwisa_bju_pcfifo (BJU_PRE/POST_INSTANCE)."
    },
    {
      "path": "C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_bju_pcfifo_entry.v",
      "reason": "Legacy pcfifo entry module untouched; NWISA entry fields live in new core/rtl/ct_nwisa_bju_pcfifo.v."
    },
    {
      "path": "C910_RTL_FACTORY/gen_rtl/iu/rtl/ct_iu_bju_pcfifo_read_entry.v",
      "reason": "Legacy pcfifo read entry module untouched."
    }
  ],
  "leaf_ports": {
    "inputs": [
      [
        "nwisa_flush",
        1
      ],
      [
        "nwisa_pcf_create_vld",
        2
      ],
      [
        "nwisa_pcf_create_data",
        182
      ],
      [
        "nwisa_bju_pcfifo_id",
        5
      ],
      [
        "nwisa_bju_pcfifo_vld",
        1
      ],
      [
        "nwisa_biq_view",
        81
      ],
      [
        "nwisa_bju_trap_present",
        1
      ],
      [
        "nwisa_pcf_pop_vld",
        3
      ],
      [
        "nwisa_pcf_pop_idx",
        15
      ]
    ],
    "outputs": [
      [
        "nwisa_pcf_create_ready",
        2
      ],
      [
        "nwisa_pcf_create_idx",
        10
      ],
      [
        "nwisa_pcf_create_idx_vld",
        2
      ],
      [
        "nwisa_pcf_pop_pop_vld",
        3
      ],
      [
        "nwisa_pcf_pop_data",
        405
      ],
      [
        "nwisa_pcf_full",
        1
      ],
      [
        "nwisa_cf_valid",
        1
      ],
      [
        "nwisa_cf_bundle_pc",
        40
      ],
      [
        "nwisa_cf_bundle_len",
        7
      ],
      [
        "nwisa_cf_next_bundle_pc",
        40
      ],
      [
        "nwisa_cf_taken",
        1
      ],
      [
        "nwisa_cf_kind",
        4
      ],
      [
        "nwisa_cf_trap_present",
        1
      ],
      [
        "nwisa_cf_link_vld",
        1
      ],
      [
        "nwisa_cf_link_dst",
        11
      ],
      [
        "nwisa_cf_link_value",
        40
      ],
      [
        "nwisa_cf_link_we",
        1
      ],
      [
        "nwisa_cf_tgt_raw",
        64
      ],
      [
        "nwisa_cf_tgt_impl_width",
        8
      ],
      [
        "nwisa_cf_tgt_hi",
        64
      ],
      [
        "nwisa_cf_tgt_ok",
        1
      ],
      [
        "nwisa_cf_tgt_misaligned",
        1
      ],
      [
        "nwisa_cf_tgt_range_viol",
        1
      ],
      [
        "nwisa_cf_tgt_canon_viol",
        1
      ],
      [
        "nwisa_cf_mmu_en",
        1
      ],
      [
        "nwisa_cf_exc_class_fetch",
        6
      ]
    ],
    "handoff_notes": {
      "create_source": "nwisa_pcf_create_vld/data must come from NWISA macro formation/egress (D4 egress / P3-C) before first uop; create_idx[idx_vld] returns allocated pcfifo_id for ID->IR sideband (pcfifo_id[4:0] == create_idx). create_ready backpressures egress packet build/emission.",
      "bju_read": "nwisa_biq_view[80:0] and nwisa_bju_pcfifo_id/vld come from IDU RF pipe2 NWISA sideband (P3-C); src0_value reuses existing idu_iu_rf_pipe2_src0[63:0] captured in ex1_pipe2_src0.",
      "pop": "nwisa_pcf_pop_vld[2:0] / nwisa_pcf_pop_idx[14:0] (3x5 packed) come from RTU/ROB retire sideband; nwisa_pcf_pop_data[404:0] returns 3x135-bit wide records (no truncation).",
      "flush": "nwisa_flush is the canonical NWISA flush/cancel from ct_core; atomically clears pcfifo entries/free-list (flush cycle gates create/pop acceptance).",
      "cf_metadata": "nwisa_cf_* expose full §7.2 CF result metadata at EX1 (combinational arm outputs); completion writeback into pcfifo occurs at EX2 with cmplt_next_pc/taken. ROB/IFU redirect consumers latch/use nwisa_cf_next_bundle_pc, taken, tokens; Pass 3 does not write CSR/GPR.",
      "trap_present": "nwisa_bju_trap_present supplied from MMT/macro_t by P3-C ct_core (constant 0 acceptable for metadata smoke when unwired)."
    }
  },
  "_generator_compat": "core/generator/nwisa_surgery.py (P3-C, appeared during lane execution) reserves empty ct_iu_top.v/ct_iu_bju.v slots and uses vendor_surgery.Site actions before/after/replace; its wrap_nwisa() supplies the `ifdef NWISA_FRONTEND + DO-NOT-EDIT markers, so P3-C should strip the reference guard lines from staged blocks when transcribing or add a stage wrapper. insert_between is equivalent to a replace of the 2-line anchor [lastport, ');'] preserving both lines. Anchors verified exact-once against pristine vendor files; no vendor file touched by P3-D. Also note: P3-C ct_nwisa_biq_view.v independently packs bundle_len into bits [80:74] (bit 73=pred_hint[1]=0), which matches P3-D ct_nwisa_bju_arm's biq[80:74] and resolves the §7.1 [80:73] width-7 typo.",
  "_contract_gaps": [
    "§7.1 prints bundle_len bit range [80:73] while stating width 7 and NWISA_BIQ_W=81 (bit 73 overlaps pred_hint[1]); best/only self-consistent reading is [80:74], also used by P3-C ct_nwisa_biq_view.v and P3-D ct_nwisa_bju_arm.v.",
    "guard_pred[4:0] cannot encode idx>=32; the idx>=32 violation is an environment/BIQ-view assertion (guard_pred_oor in ct_nwisa_biq_view.v), not detectable inside ct_nwisa_bju_pcfifo.",
    "pcfifo pop record §6.2 specifies concatenation order but says concrete positions are frozen in the implementation header; P3-D froze literal MSB-first {rec_flush,rec_cmplt,rec_vld,next_pc,taken,bundle_pc,bundle_len,cf_kind,guard_vld,guard_pred,bht_pred,chk_idx,macro_ref} in ct_nwisa_bju_pcfifo.v header (static entry/create/read record remains LSB-first bundle_pc..macro_ref)."
  ]
}
