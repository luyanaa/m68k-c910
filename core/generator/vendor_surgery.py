#!/usr/bin/env python3
"""Vendor surgery generator for the C910 uISA pipeline payload transport.

Pass 2a (BIQ pipe2 payload) was hand-written (64 hunks / 1,177 lines).  This
script replaces that hand work with a deterministic, anchor-based generator so
that Pass 2b (AIQ0/AIQ1 + RF pipe0/pipe1) is produced mechanically from the
same pattern library.

Design
------
* A *queue spec* (QueueSpec) describes one issue-queue family (prefix, entry
  count, payload width, vendor filenames).
* A table of *surgery sites* per (queue, file role) is produced from that
  spec.  Each site has an anchor (one or more whole vendor lines), an
  insertion action (before / after / replace), and a generated block.
* Anchors are matched after rstrip(), must match EXACTLY once; a missing or
  multiply-matching anchor is a hard error with file:line.
* Generated blocks are bracketed by DO-NOT-EDIT comments inside the
  ``ifdef UISA_P2`` by default.  The committed Pass-2a BIQ tree predates that
  requirement and is reproduced byte-exactly, so the BIQ reproduction spec
  sets markers=False (see --markers to override for review).

Modes
-----
--check : regenerate from the pristine vendor baseline and compare against
          the working tree (or --target-dir).  Byte-exact comparison; exits
          nonzero on drift or anchor errors.
--emit  : produce patched files (with --out DIR) or a unified diff on stdout.

Only the Python standard library is used.  Output is deterministic.
"""

from __future__ import annotations

import argparse
import difflib
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR_REL_DIR = Path("C910_RTL_FACTORY/gen_rtl/idu/rtl")
DEFAULT_BASELINE_REF = "vendor-openc910-baseline"


# ---------------------------------------------------------------------------
# Formatting helpers matching the vendor (T-HEAD) generated Verilog style
# ---------------------------------------------------------------------------

def decl(kind: str, rng: str, name: str, pad: int | None = None,
         rng_width: int = 9, trail: int | None = None) -> str:
    """Render a vendor-style declaration line.

    Vendor style puts the signal name at column 17 (rng_width=9 after the
    8-column kind field) and pads the whole line with trailing spaces to a
    fixed visual column.  A few legacy hand-inserted lines deviate; they are
    encoded with explicit pad/trail/rng_width arguments so reproduction stays
    byte-exact.
    """
    s = f"{kind:<8}{rng:<{rng_width}}{name};"
    if trail is not None:
        return s + (" " * trail)
    if pad is not None:
        return s.ljust(pad)
    return s


def conn(port: str, sig: str, port_w: int = 40, sig_w: int = 39) -> str:
    """Render a vendor-style instance port connection line."""
    return f"  .{port:<{port_w}}({sig:<{sig_w}}),"


# ---------------------------------------------------------------------------
# Queue specifications and surgery sites
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IssuePortSpec:
    """One independent issue port of a queue (Pass 2c: LSIQ pipe3/pipe4).

    A queue may have several issue ports that read the same entry array through
    independent one-hot read muxes (LSIQ has two: pipe3 for loads, pipe4 for
    store/bar).  Names capture the vendor selectors and sibling payload signals so
    the generator can emit N sibling read muxes + per-port pairing assertions.
    """
    key: str                 # "pipe3" / "pipe4"
    entry_issue_en: str      # e.g. lsiq_pipe3_entry_issue_en
    xx_issue_en: str         # e.g. lsiq_xx_pipe3_issue_en
    entry_read_p2c: str      # mux output reg      e.g. lsiq_pipe3_entry_read_p2c
    dp_read_p2c: str         # dp issue read bus   e.g. lsiq_dp_pipe3_issue_read_p2c
    bypass_data_p2c: str     # shared bypass bus   e.g. dp_lsiq_bypass_p2c


@dataclass(frozen=True)
class StagingPipeSpec:
    """One RF staging pipe fed by an LSIQ issue port (Pass 2c)."""
    key: str                    # "pipe3" / "pipe4"
    pipe_idx: int               # 3 / 4
    clk: str                    # rf_pipe3_clk / rf_pipe4_clk
    data_enable: str            # lsiq_xx_pipe3_issue_en / pipe4
    read_src: str               # lsiq_dp_pipe3_issue_read_p2c / pipe4
    payload_reg: str            # rf_pipe3_p2c / rf_pipe4_p2c
    inst_vld_strobe: str        # ctrl_rf_pipe3_inst_vld / pipe4


@dataclass(frozen=True)
class CreatePortSpec:
    """One LSIQ create port 4->2 selector with an explicit slot map."""
    key: str                    # "create0" / "create1"
    sel_signal: str             # ctrl_dp_is_dis_lsiq_create0_sel
    gateclk_en: str             # ctrl_lsiq_create0_gateclk_en
    # Map selector value -> source inst slot; None means invalid (default x).
    sel_map: tuple[tuple[int, int | None], ...]


@dataclass(frozen=True)
class OverrideRule:
    """Switch mux conditional override rule (Pass 2c §8b SC fields)."""
    predicate: str              # legacy-domain predicate expression
    legacy_when_true: bool = True


@dataclass(frozen=True)
class DecodedFieldSpec:
    """One decoded output field of an LSIQ RF pipe (Pass 2c field table)."""
    field: str
    width: int
    legacy_expr: str            # legacy decoder wire base name
    override: OverrideRule | None = None


@dataclass(frozen=True)
class QueueSpec:
    key: str
    prefix: str
    entries: int
    width: int
    width_last: int
    files: dict[str, str]
    markers: bool = True
    implemented: bool = True
    # Pass-2a BIQ-specific labels (generic shapes use these in comments too).
    pass_label: str = "Pass 2a B1"
    # Pass 2b queue parameters.
    queue_index: int = -1
    legacy_width: int = 0
    legacy_range: str = ""
    freeze_issue_over_clr: bool = False
    # Pass 2c: independent issue ports sharing one entry array (LSIQ pipe3/4).
    issue_ports: tuple[IssuePortSpec, ...] = ()
    # Pass 2c: extra flush terms (e.g. rtu_yy_xx_flush) for generated clears.
    flush_extra: tuple[str, ...] = ()
    # Pass 2c: dual RF staging pipes fed by the issue ports.
    staging_pipes: tuple[StagingPipeSpec, ...] = ()
    # Pass 2c: per-create-port selector mapping (create1 sel0 invalid).
    create_ports: tuple[CreatePortSpec, ...] = ()
    # Pass 2c: field-table driven decoded output wraps (pipe index -> fields).
    decoded_fields: dict[int, tuple[DecodedFieldSpec, ...]] = field(
        default_factory=dict
    )
    # Pass 2c: source signal for the shared create0-only bypass payload.
    bypass_source: str | None = None
    # Pass 2d: queue-specific legacy width macro (e.g. VIQ0_WIDTH) and the
    # associated RF staging pipe index (6/7).  Decoupled from `width` (the
    # canonical sibling payload width) because VIQ0=151 / VIQ1=150.
    legacy_width_macro: str = ""
    pipe_idx: int = -1


BIQ_FILES = {
    "dp": "ct_idu_is_dp.v",
    "pipe_entry": "ct_idu_is_pipe_entry.v",
    "iq": "ct_idu_is_biq.v",
    "entry": "ct_idu_is_biq_entry.v",
    "rf_dp": "ct_idu_rf_dp.v",
}

QUEUE_SPECS: dict[str, QueueSpec] = {
    "biq": QueueSpec(
        key="biq",
        prefix="biq",
        entries=12,
        width=57,
        width_last=56,
        files=BIQ_FILES,
        markers=False,  # committed Pass-2a tree predates DO-NOT-EDIT markers
        implemented=True,
    ),
    # Pass 2b AIQ0/AIQ1: canonical P2BX 84-bit shared superset payload.
    "aiq0": QueueSpec(
        key="aiq0",
        prefix="aiq0",
        entries=8,
        width=84,
        width_last=83,
        files={
            "dp": "ct_idu_is_dp.v",
            "iq": "ct_idu_is_aiq0.v",
            "entry": "ct_idu_is_aiq0_entry.v",
            "rf_dp": "ct_idu_rf_dp.v",
        },
        markers=True,
        implemented=True,
        pass_label="Pass 2b B1",
        queue_index=0,
        legacy_width=227,
        legacy_range="[226:0]",
        freeze_issue_over_clr=True,
    ),
    "aiq1": QueueSpec(
        key="aiq1",
        prefix="aiq1",
        entries=8,
        width=84,
        width_last=83,
        files={
            "dp": "ct_idu_is_dp.v",
            "iq": "ct_idu_is_aiq1.v",
            "entry": "ct_idu_is_aiq1_entry.v",
            "rf_dp": "ct_idu_rf_dp.v",
        },
        markers=True,
        implemented=True,
        pass_label="Pass 2b B1",
        queue_index=1,
        legacy_width=214,
        legacy_range="[213:0]",
        freeze_issue_over_clr=False,
    ),
    # Pass 2c LSIQ: single 12-entry 163-bit queue with two independent issue
    # ports (pipe3 load / pipe4 store+bar) and two RF staging pipes.  The
    # sibling payload reuses the 84-bit P2BX layout (width=84, width_last=83).
    "lsiq": QueueSpec(
        key="lsiq",
        prefix="lsiq",
        entries=12,
        width=84,
        width_last=83,
        files={
            "dp": "ct_idu_is_dp.v",
            "iq": "ct_idu_is_lsiq.v",
            "entry": "ct_idu_is_lsiq_entry.v",
            "rf_dp": "ct_idu_rf_dp.v",
        },
        markers=True,
        implemented=True,
        pass_label="Pass 2c B1",
        queue_index=-1,
        legacy_width=163,
        legacy_range="[162:0]",
        freeze_issue_over_clr=False,
        issue_ports=(
            IssuePortSpec(
                key="pipe3",
                entry_issue_en="lsiq_pipe3_entry_issue_en",
                xx_issue_en="lsiq_xx_pipe3_issue_en",
                entry_read_p2c="lsiq_pipe3_entry_read_p2c",
                dp_read_p2c="lsiq_dp_pipe3_issue_read_p2c",
                bypass_data_p2c="dp_lsiq_bypass_p2c",
            ),
            IssuePortSpec(
                key="pipe4",
                entry_issue_en="lsiq_pipe4_entry_issue_en",
                xx_issue_en="lsiq_xx_pipe4_issue_en",
                entry_read_p2c="lsiq_pipe4_entry_read_p2c",
                dp_read_p2c="lsiq_dp_pipe4_issue_read_p2c",
                bypass_data_p2c="dp_lsiq_bypass_p2c",
            ),
        ),
        flush_extra=("rtu_yy_xx_flush",),
        staging_pipes=(
            StagingPipeSpec(
                key="pipe3",
                pipe_idx=3,
                clk="rf_pipe3_clk",
                data_enable="lsiq_xx_pipe3_issue_en",
                read_src="lsiq_dp_pipe3_issue_read_p2c",
                payload_reg="rf_pipe3_p2c",
                inst_vld_strobe="ctrl_rf_pipe3_inst_vld",
            ),
            StagingPipeSpec(
                key="pipe4",
                pipe_idx=4,
                clk="rf_pipe4_clk",
                data_enable="lsiq_xx_pipe4_issue_en",
                read_src="lsiq_dp_pipe4_issue_read_p2c",
                payload_reg="rf_pipe4_p2c",
                inst_vld_strobe="ctrl_rf_pipe4_inst_vld",
            ),
        ),
        create_ports=(
            CreatePortSpec(
                key="create0",
                sel_signal="ctrl_dp_is_dis_lsiq_create0_sel",
                gateclk_en="ctrl_lsiq_create0_gateclk_en",
                sel_map=((0, 0), (1, 1), (2, 2), (3, 3)),
            ),
            CreatePortSpec(
                key="create1",
                sel_signal="ctrl_dp_is_dis_lsiq_create1_sel",
                gateclk_en="ctrl_lsiq_create1_gateclk_en",
                sel_map=((0, None), (1, 1), (2, 2), (3, 3)),
            ),
        ),
        decoded_fields={
            3: (
                DecodedFieldSpec("atomic", 1, "pipe3_decd_atomic"),
                DecodedFieldSpec("sign_extend", 1, "pipe3_decd_sign_extend"),
                DecodedFieldSpec("inst_type", 2, "pipe3_decd_inst_type"),
                DecodedFieldSpec("inst_size", 2, "pipe3_decd_inst_size"),
                DecodedFieldSpec("inst_fls", 1, "pipe3_decd_inst_fls"),
                DecodedFieldSpec("lsfifo", 1, "pipe3_decd_lsfifo"),
                DecodedFieldSpec("off_0_extend", 1, "pipe3_decd_off_0_extend"),
                DecodedFieldSpec("inst_ldr", 1, "pipe3_decd_inst_ldr"),
                DecodedFieldSpec("offset", 12, "pipe3_decd_offset"),
                DecodedFieldSpec("offset_plus", 13, "pipe3_decd_offset_plus"),
                DecodedFieldSpec("shift", 4, "pipe3_decd_shift"),
            ),
            4: (
                DecodedFieldSpec("atomic", 1, "pipe4_decd_atomic"),
                DecodedFieldSpec("st", 1, "pipe4_decd_st"),
                DecodedFieldSpec("inst_type", 2, "pipe4_decd_inst_type"),
                DecodedFieldSpec("inst_size", 2, "pipe4_decd_inst_size"),
                DecodedFieldSpec("fence_mode", 4, "pipe4_decd_fence_mode",
                                 OverrideRule("pipe4_decd_atomic && "
                                              "(pipe4_decd_inst_type == 2'b01)")),
                DecodedFieldSpec("icc", 1, "pipe4_decd_icc",
                                 OverrideRule("pipe4_decd_atomic && "
                                              "(pipe4_decd_inst_type == 2'b01)")),
                DecodedFieldSpec("inst_flush", 1, "pipe4_decd_inst_flush"),
                DecodedFieldSpec("inst_mode", 2, "pipe4_decd_inst_mode",
                                 OverrideRule("pipe4_decd_atomic && "
                                              "(pipe4_decd_inst_type == 2'b01)")),
                DecodedFieldSpec("inst_share", 1, "pipe4_decd_inst_share"),
                DecodedFieldSpec("mmu_req", 1, "pipe4_decd_mmu_req"),
                DecodedFieldSpec("inst_fls", 1, "pipe4_decd_inst_fls"),
                DecodedFieldSpec("inst_str", 1, "pipe4_decd_inst_str"),
                DecodedFieldSpec("lsfifo", 1, "pipe4_decd_lsfifo"),
                DecodedFieldSpec("off_0_extend", 1, "pipe4_decd_off_0_extend"),
                DecodedFieldSpec("offset", 12, "pipe4_decd_offset"),
                DecodedFieldSpec("offset_plus", 13, "pipe4_decd_offset_plus"),
                DecodedFieldSpec("shift", 4, "pipe4_decd_shift"),
                DecodedFieldSpec("sync_fence", 1, "pipe4_decd_sync_fence"),
            ),
        },
        bypass_source="is_lsiq_create0_p2c",
    ),
    # Pass 2d VIQ0/VIQ1: dual 8-entry FP issue queues fed by RF pipe6/pipe7.
    # The sibling payload is canonical P2DX over the frozen 84-bit P2BX layout
    # (width=84, width_last=83); legacy payload widths differ (VIQ0=151,
    # VIQ1=150) and are tracked separately via legacy_width/_macro.
    "viq0": QueueSpec(
        key="viq0",
        prefix="viq0",
        entries=8,
        width=84,
        width_last=83,
        files={
            "dp": "ct_idu_is_dp.v",
            "iq": "ct_idu_is_viq0.v",
            "entry": "ct_idu_is_viq0_entry.v",
            "rf_dp": "ct_idu_rf_dp.v",
        },
        markers=True,
        implemented=True,
        pass_label="Pass 2d B1",
        queue_index=0,
        legacy_width=151,
        legacy_range="[150:0]",
        legacy_width_macro="VIQ0_WIDTH",
        pipe_idx=6,
        flush_extra=("rtu_yy_xx_flush",),
        decoded_fields={
            6: (
                DecodedFieldSpec("eu_sel", 12, "pipe6_decd_eu_sel"),
                DecodedFieldSpec("func", 20, "pipe6_decd_func"),
                DecodedFieldSpec("imm0", 3, "pipe6_decd_imm0"),
                DecodedFieldSpec("inst_type", 6, "pipe6_decd_inst_type"),
                DecodedFieldSpec("oper_size", 3, "pipe6_decd_oper_size"),
                DecodedFieldSpec("ready_stage", 3, "pipe6_decd_ready_stage"),
                DecodedFieldSpec("vimm", 5, "pipe6_decd_vimm"),
                DecodedFieldSpec("vm_bit", 1,
                                 "rf_pipe6_data[VIQ0_OPCODE-6]"),
            ),
        },
    ),
    "viq1": QueueSpec(
        key="viq1",
        prefix="viq1",
        entries=8,
        width=84,
        width_last=83,
        files={
            "dp": "ct_idu_is_dp.v",
            "iq": "ct_idu_is_viq1.v",
            "entry": "ct_idu_is_viq1_entry.v",
            "rf_dp": "ct_idu_rf_dp.v",
        },
        markers=True,
        implemented=True,
        pass_label="Pass 2d B1",
        queue_index=1,
        legacy_width=150,
        legacy_range="[149:0]",
        legacy_width_macro="VIQ1_WIDTH",
        pipe_idx=7,
        flush_extra=("rtu_yy_xx_flush",),
        decoded_fields={
            7: (
                DecodedFieldSpec("eu_sel", 12, "pipe7_decd_eu_sel"),
                DecodedFieldSpec("func", 20, "pipe7_decd_func"),
                DecodedFieldSpec("imm0", 3, "pipe7_decd_imm0"),
                DecodedFieldSpec("inst_type", 6, "pipe7_decd_inst_type"),
                DecodedFieldSpec("oper_size", 3, "pipe7_decd_oper_size"),
                DecodedFieldSpec("ready_stage", 3, "pipe7_decd_ready_stage"),
                DecodedFieldSpec("vimm", 5, "pipe7_decd_vimm"),
                DecodedFieldSpec("vm_bit", 1,
                                 "rf_pipe7_data[VIQ1_OPCODE-6]"),
            ),
        },
    ),
}


BIQ_SPEC = QUEUE_SPECS["biq"]
AIQ_SPECS = (QUEUE_SPECS["aiq0"], QUEUE_SPECS["aiq1"])
VIQ_SPECS = (QUEUE_SPECS["viq0"], QUEUE_SPECS["viq1"])

ALL_VENDOR_FILES = [
    "ct_idu_is_dp.v",
    "ct_idu_is_pipe_entry.v",
    "ct_idu_is_aiq0.v",
    "ct_idu_is_aiq0_entry.v",
    "ct_idu_is_aiq1.v",
    "ct_idu_is_aiq1_entry.v",
    "ct_idu_rf_dp.v",
    "ct_idu_top.v",
]

# Union of every file that carries any generated block family (Pass 2a BIQ +
# Pass 2b AIQ0/AIQ1 + Pass 2c LSIQ).  `--check`/`--emit` queue=all uses this
# final post-P2C application state.
ALL_GENERATED_FILES = ALL_VENDOR_FILES + [
    "ct_idu_id_dp.v",
    "ct_idu_ir_dp.v",
    "ct_idu_is_biq.v",
    "ct_idu_is_biq_entry.v",
    "ct_idu_is_lsiq.v",
    "ct_idu_is_lsiq_entry.v",
    "ct_idu_is_viq0.v",
    "ct_idu_is_viq0_entry.v",
    "ct_idu_is_viq1.v",
    "ct_idu_is_viq1_entry.v",
]


@dataclass
class Site:
    name: str
    role: str
    anchor: list[str]
    action: str  # "before" | "after" | "replace"
    new_lines: list[str]
    replace_with: list[str] | None = None


class AnchorError(RuntimeError):
    pass


def _rstrip_lines(lines: Iterable[str]) -> list[str]:
    return [ln.rstrip() for ln in lines]


def _find_anchor(lines: list[str], anchor: list[str]) -> list[int]:
    """Return 0-based start indices of every exact (rstrip) anchor match."""
    a = _rstrip_lines(anchor)
    n = len(lines)
    m = len(a)
    if m == 0:
        return []
    lns = [ln.rstrip() for ln in lines]
    hits: list[int] = []
    for i in range(0, n - m + 1):
        if lns[i:i + m] == a:
            hits.append(i)
    return hits


def apply_site(lines: list[str], site: Site, filename: str) -> list[str]:
    hits = _find_anchor(lines, site.anchor)
    if len(hits) != 1:
        locs = ", ".join(str(h + 1) for h in hits) if hits else "none"
        raise AnchorError(
            f"{filename}: site '{site.name}' anchor matched {len(hits)} "
            f"time(s) (expected 1); line(s): {locs}\n"
            f"anchor: {site.anchor!r}"
        )
    i = hits[0]
    m = len(site.anchor)
    if site.action == "before":
        return lines[:i] + site.new_lines + lines[i:]
    if site.action == "after":
        return lines[:i + m] + site.new_lines + lines[i + m:]
    if site.action == "replace":
        return lines[:i] + (site.replace_with or []) + lines[i + m:]
    raise ValueError(f"unknown action {site.action!r}")


def wrap_ifdef(body: Sequence[str], markers: bool, site_name: str,
               guard: str = "UISA_P2") -> list[str]:
    """Wrap a body in an `ifdef guard with optional DO-NOT-EDIT markers."""
    out = [f"`ifdef {guard}"]
    if markers:
        out.append(
            "// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
            f"site={site_name}"
        )
    out.extend(body)
    if markers:
        out.append(f"// END-DO-NOT-EDIT site={site_name}")
    out.append("`endif")
    return out


def wrap_p2b(body: Sequence[str], markers: bool, site_name: str) -> list[str]:
    return wrap_ifdef(body, markers, site_name, guard="UISA_P2B")


def wrap_p2c(body: Sequence[str], markers: bool, site_name: str) -> list[str]:
    return wrap_ifdef(body, markers, site_name, guard="UISA_P2C")


def _ifdef_else_block_p2c(new_body: Sequence[str], legacy_lines: Sequence[str],
                          markers: bool, site_name: str) -> list[str]:
    out = ["`ifdef UISA_P2C"]
    if markers:
        out.append(
            "// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
            f"site={site_name}"
        )
    out.extend(new_body)
    if markers:
        out.append(f"// END-DO-NOT-EDIT site={site_name}")
    out.append("`else")
    out.extend(legacy_lines)
    out.append("`endif")
    return out


# ---------------------------------------------------------------------------
# File-role site generators (parameterized by QueueSpec)
# ---------------------------------------------------------------------------

def _pipe_entry_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    assert sp.key == "biq", "pipe_entry surgery only parameterized for BIQ"
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []

    # 1. module port-list entries
    sites.append(Site(
        name="pipe_entry.port_list",
        role="pipe_entry",
        anchor=["  x_entry_vld,", "  x_read_data", ");"],
        action="replace",
        new_lines=[],
        replace_with=["  x_entry_vld,"]
        + wrap_ifdef(["  x_create_p2x,", "  x_read_p2x,"], markers,
                     "pipe_entry.port_list")
        + ["  x_read_data", ");"],
    ))

    # 2. port declarations
    sites.append(Site(
        name="pipe_entry.ports",
        role="pipe_entry",
        anchor=["output  [270:0]  x_read_data;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("input", "[56 :0]", "x_create_p2x", 57),
            decl("output", "[56 :0]", "x_read_p2x", 57),
        ], markers, "pipe_entry.ports"),
    ))

    # 3. sibling register declaration
    sites.append(Site(
        name="pipe_entry.reg",
        role="pipe_entry",
        anchor=["reg     [31 :0]  entry_opcode;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("reg", "[56 :0]", "entry_p2x", 57),
        ], markers, "pipe_entry.reg"),
    ))

    # 4. staging register always block
    staging_body = [
        f"// {sp.pass_label}: sibling pipe2 payload staging with identical create_clk /",
        "// x_create_dp_en qualification as entry_opcode; flush clears valid only.",
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    entry_p2x[{wl}:0]              <= {w}'b0;",
        "  else if(x_create_dp_en)",
        f"    entry_p2x[{wl}:0]              <= x_create_p2x[{wl}:0];",
        "  else",
        f"    entry_p2x[{wl}:0]              <= entry_p2x[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name="pipe_entry.staging",
        role="pipe_entry",
        anchor=["//rename for read output"],
        action="before",
        new_lines=wrap_ifdef(staging_body, markers, "pipe_entry.staging") + [""],
    ))

    # 5. read output assign
    sites.append(Site(
        name="pipe_entry.read_assign",
        role="pipe_entry",
        anchor=["assign x_read_data[IS_LCH_PREG]                       = entry_lch_preg;"],
        action="after",
        new_lines=wrap_ifdef([
            f"assign x_read_p2x[{wl}:0]                               = entry_p2x[{wl}:0];",
        ], markers, "pipe_entry.read_assign"),
    ))
    return sites


def _biq_entry_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    assert sp.key == "biq", "biq_entry surgery only parameterized for BIQ"
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []

    # 1. module port list
    sites.append(Site(
        name="entry.port_list",
        role="entry",
        anchor=["  x_rdy,", "  x_read_data,", "  x_vld,", "  x_vld_with_frz", ");"],
        action="replace",
        new_lines=[],
        replace_with=["  x_rdy,", "  x_read_data,"]
        + wrap_ifdef([
            "  x_create_p2x,", "  x_read_p2x,",
            "  uisa_p2pair_entry_cnt_o,",
            "  uisa_p2pair_entry_err_o,",
            "  uisa_p2pair_freeze_cnt_o,",
            "  uisa_p2pair_freeze_err_o,",
        ], markers, "entry.port_list")
        + ["  x_vld,", "  x_vld_with_frz", ");"],
    ))

    # 2. input port declaration
    sites.append(Site(
        name="entry.inputs",
        role="entry",
        anchor=["input   [81:0]  x_create_data;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("input", "[56 :0]", "x_create_p2x", 57),
        ], markers, "entry.inputs"),
    ))

    # 3. output port declarations
    sites.append(Site(
        name="entry.outputs",
        role="entry",
        anchor=["output  [81:0]  x_read_data;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("output", "[56 :0]", "x_read_p2x", 57),
            decl("output", "[31:0]", "uisa_p2pair_entry_cnt_o", 57),
            decl("output", "[31:0]", "uisa_p2pair_entry_err_o", 57),
            decl("output", "[31:0]", "uisa_p2pair_freeze_cnt_o", 57),
            decl("output", "[31:0]", "uisa_p2pair_freeze_err_o", 57),
        ], markers, "entry.outputs"),
    ))

    # 4. register declarations
    reg_body = [
        decl("reg", "[56:0]", "p2x", 56, rng_width=8),
        decl("reg", "[56:0]", "uisa_p2pair_entry_prev_p2x", 56, rng_width=8),
        decl("reg", "", "uisa_p2pair_entry_prev_en", 56, rng_width=8),
        decl("reg", "[31:0]", "uisa_p2pair_entry_err", 56, rng_width=8),
        decl("reg", "[31:0]", "uisa_p2pair_entry_count", 56, rng_width=8),
        decl("reg", "[56:0]", "uisa_p2pair_freeze_prev_p2x", 56, rng_width=8),
        decl("reg", "", "uisa_p2pair_freeze_prev_hold", 56, rng_width=8),
        decl("reg", "[31:0]", "uisa_p2pair_freeze_err", 56, rng_width=8),
        decl("reg", "[31:0]", "uisa_p2pair_freeze_count", 56, rng_width=8),
    ]
    sites.append(Site(
        name="entry.regs",
        role="entry",
        anchor=["reg     [31:0]  opcode;"],
        action="after",
        new_lines=wrap_ifdef(reg_body, markers, "entry.regs"),
    ))

    # 5. staging register always block
    staging_body = [
        f"// {sp.pass_label}: sibling {w}-bit payload register with identical create_clk /",
        "// x_create_dp_en qualification as opcode; flush clears valid only (data holds).",
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    p2x[{wl}:0]       <= {w}'b0;",
        "  else if(x_create_dp_en)",
        f"    p2x[{wl}:0]       <= x_create_p2x[{wl}:0];",
        "  else",
        f"    p2x[{wl}:0]       <= p2x[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name="entry.staging",
        role="entry",
        anchor=["//rename for read output"],
        action="before",
        new_lines=wrap_ifdef(staging_body, markers, "entry.staging") + [""],
    ))

    # 6. read assign + pairing assertion blocks
    body = [
        f"assign x_read_p2x[{wl}:0]                      = p2x[{wl}:0];",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: site=entry",
        "//  payload captured on exactly the opcode x_create_dp_en enable",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2pair_entry_prev_en     <= 1'b0;",
        f"    uisa_p2pair_entry_prev_p2x    <= {w}'b0;",
        "    uisa_p2pair_entry_err[31:0]   <= 32'b0;",
        "    uisa_p2pair_entry_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2pair_entry_prev_en",
        f"       && (p2x[{wl}:0] !== uisa_p2pair_entry_prev_p2x[{wl}:0])) begin",
        "      uisa_p2pair_entry_err[31:0] <= uisa_p2pair_entry_err[31:0] + 32'b1;",
        "      if(uisa_p2pair_entry_err[31:0] < 32'd64)",
        '        $display("UISA_P2PAIR VIOLATION site=entry errors=%0d got=%h exp=%h",',
        f"                 uisa_p2pair_entry_err[31:0], p2x[{wl}:0],",
        f"                 uisa_p2pair_entry_prev_p2x[{wl}:0]);",
        "    end",
        "    else",
        "      uisa_p2pair_entry_err[31:0] <= uisa_p2pair_entry_err[31:0];",
        "    uisa_p2pair_entry_prev_en  <= x_create_dp_en;",
        f"    uisa_p2pair_entry_prev_p2x <= x_create_p2x[{wl}:0];",
        "    if(x_create_dp_en)",
        "      uisa_p2pair_entry_count[31:0] <= uisa_p2pair_entry_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2pair_entry_count[31:0] <= uisa_p2pair_entry_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: site=freeze",
        "//  read payload stable while frozen (no create / frz_clr)",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2pair_freeze_prev_hold <= 1'b0;",
        f"    uisa_p2pair_freeze_prev_p2x  <= {w}'b0;",
        "    uisa_p2pair_freeze_err[31:0] <= 32'b0;",
        "    uisa_p2pair_freeze_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2pair_freeze_prev_hold",
        f"       && (p2x[{wl}:0] !== uisa_p2pair_freeze_prev_p2x[{wl}:0])) begin",
        "      uisa_p2pair_freeze_err[31:0] <= uisa_p2pair_freeze_err[31:0] + 32'b1;",
        "      if(uisa_p2pair_freeze_err[31:0] < 32'd64)",
        '        $display("UISA_P2PAIR VIOLATION site=freeze errors=%0d got=%h exp=%h",',
        f"                 uisa_p2pair_freeze_err[31:0], p2x[{wl}:0],",
        f"                 uisa_p2pair_freeze_prev_p2x[{wl}:0]);",
        "    end",
        "    else",
        "      uisa_p2pair_freeze_err[31:0] <= uisa_p2pair_freeze_err[31:0];",
        "    uisa_p2pair_freeze_prev_hold <= frz && !x_create_en && !x_frz_clr",
        "                                    && !x_create_dp_en;",
        f"    uisa_p2pair_freeze_prev_p2x  <= x_read_p2x[{wl}:0];",
        "    if(frz && !x_create_en && !x_create_dp_en)",
        "      uisa_p2pair_freeze_count[31:0] <= uisa_p2pair_freeze_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2pair_freeze_count[31:0] <= uisa_p2pair_freeze_count[31:0];",
        "  end",
        "end",
        "",
        "// oracle spot-review finding 4: no per-instance FINAL lines; counts/errors are",
        "// exported and aggregated once in ct_idu_is_biq.v (scales to AIQ in Pass 2b).",
        "assign uisa_p2pair_entry_cnt_o[31:0]  = uisa_p2pair_entry_count[31:0];",
        "assign uisa_p2pair_entry_err_o[31:0]  = uisa_p2pair_entry_err[31:0];",
        "assign uisa_p2pair_freeze_cnt_o[31:0] = uisa_p2pair_freeze_count[31:0];",
        "assign uisa_p2pair_freeze_err_o[31:0] = uisa_p2pair_freeze_err[31:0];",
    ]
    sites.append(Site(
        name="entry.read_and_pair",
        role="entry",
        anchor=["assign x_read_data[BIQ_VL:BIQ_VL-7]          = vl[7:0];"],
        action="after",
        new_lines=wrap_ifdef(body, markers, "entry.read_and_pair"),
    ))
    return sites


def _dp_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    assert sp.key == "biq", "dp surgery only parameterized for BIQ"
    p = sp.prefix
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []

    # 1. module port list
    port_names = [
        "dp_ir_inst0_p2x",
        "dp_ir_inst1_p2x",
        "dp_ir_inst2_p2x",
        "dp_ir_inst3_p2x",
        "dp_biq_bypass_p2x",
        "dp_biq_create0_p2x",
        "dp_biq_create1_p2x",
    ]
    sites.append(Site(
        name="dp.port_list",
        role="dp",
        anchor=["  viq0_viq_create0_entry,", "  viq0_viq_create1_entry,",
                "  viq1_viq_create0_entry,"],
        action="replace",
        new_lines=[],
        replace_with=[
            "  viq0_viq_create0_entry,",
            "  viq0_viq_create1_entry,",
        ] + wrap_ifdef([f"  {n}," for n in port_names], markers, "dp.port_list")
        + ["  viq1_viq_create0_entry,"],
    ))

    # 2. input declarations
    sites.append(Site(
        name="dp.inputs",
        role="dp",
        anchor=["input   [270:0]  dp_ir_inst3_data;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("input", "[56 :0]", f"dp_ir_inst{i}_p2x", 57)
            for i in range(4)
        ], markers, "dp.inputs"),
    ))

    # 3. output declarations
    sites.append(Site(
        name="dp.outputs",
        role="dp",
        anchor=["output  [81 :0]  dp_biq_create1_data;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("output", "[56 :0]", "dp_biq_bypass_p2x", 57),
            decl("output", "[56 :0]", "dp_biq_create0_p2x", 57),
            decl("output", "[56 :0]", "dp_biq_create1_p2x", 57),
        ], markers, "dp.outputs"),
    ))

    # 4. internal reg/wire declarations
    decl_body = [
        decl("reg", "[56 :0]", "is_biq_create0_p2x", 57),
        decl("reg", "[56 :0]", "is_biq_create1_p2x", 57),
    ]
    decl_body += [
        decl("reg", "[56 :0]", f"is_inst{i}_create_p2x", 57) for i in range(4)
    ]
    decl_body += [
        decl("wire", "[56 :0]", f"is_inst{i}_read_p2x", 57) for i in range(4)
    ]
    decl_body += [
        decl("wire", "[56 :0]", "uisa_p2_ismux_exp0", 58),
        decl("wire", "[56 :0]", "uisa_p2_ismux_exp1", 58),
        decl("wire", "", "uisa_p2_ismux_clr", 58),
        decl("wire", "", "uisa_p2_ismux_bad", 58),
        decl("reg", "[31 :0]", "uisa_p2pair_ismux_err", 58),
    ]
    sites.append(Site(
        name="dp.decls",
        role="dp",
        anchor=["reg     [4  :0]  is_biq_create1_pid;"],
        action="after",
        new_lines=wrap_ifdef(decl_body, markers, "dp.decls"),
    ))

    # 5. IR->IS shift muxes
    shift_body: list[str] = [
        f"// {sp.pass_label}: sibling {w}-bit payload shift muxes, identical sel to legacy",
        "always @( dp_ir_inst0_p2x[56:0]",
        "       or is_inst2_read_p2x[56:0]",
        "       or ctrl_xx_is_inst0_sel[1:0])",
        "begin",
        "  case(ctrl_xx_is_inst0_sel[1:0])",
        "    2'b01  : is_inst0_create_p2x[56:0] = is_inst2_read_p2x[56:0];",
        "    2'b10  : is_inst0_create_p2x[56:0] = dp_ir_inst0_p2x[56:0];",
        "    default: is_inst0_create_p2x[56:0] = {57{1'bx}};",
        "  endcase",
        "end",
        "always @( dp_ir_inst0_p2x[56:0]",
        "       or ctrl_xx_is_inst_sel[2:0]",
        "       or dp_ir_inst1_p2x[56:0]",
        "       or is_inst3_read_p2x[56:0])",
        "begin",
        "  case(ctrl_xx_is_inst_sel[2:0])",
        "    3'b001 : is_inst1_create_p2x[56:0] = is_inst3_read_p2x[56:0];",
        "    3'b010 : is_inst1_create_p2x[56:0] = dp_ir_inst0_p2x[56:0];",
        "    3'b100 : is_inst1_create_p2x[56:0] = dp_ir_inst1_p2x[56:0];",
        "    default: is_inst1_create_p2x[56:0] = {57{1'bx}};",
        "  endcase",
        "end",
        "always @( dp_ir_inst0_p2x[56:0]",
        "       or ctrl_xx_is_inst_sel[2:0]",
        "       or dp_ir_inst1_p2x[56:0]",
        "       or dp_ir_inst2_p2x[56:0])",
        "begin",
        "  case(ctrl_xx_is_inst_sel[2:0])",
        "    3'b001 : is_inst2_create_p2x[56:0] = dp_ir_inst0_p2x[56:0];",
        "    3'b010 : is_inst2_create_p2x[56:0] = dp_ir_inst1_p2x[56:0];",
        "    3'b100 : is_inst2_create_p2x[56:0] = dp_ir_inst2_p2x[56:0];",
        "    default: is_inst2_create_p2x[56:0] = {57{1'bx}};",
        "  endcase",
        "end",
        "always @( ctrl_xx_is_inst_sel[2:0]",
        "       or dp_ir_inst1_p2x[56:0]",
        "       or dp_ir_inst2_p2x[56:0]",
        "       or dp_ir_inst3_p2x[56:0])",
        "begin",
        "  case(ctrl_xx_is_inst_sel[2:0])",
        "    3'b001 : is_inst3_create_p2x[56:0] = dp_ir_inst1_p2x[56:0];",
        "    3'b010 : is_inst3_create_p2x[56:0] = dp_ir_inst2_p2x[56:0];",
        "    3'b100 : is_inst3_create_p2x[56:0] = dp_ir_inst3_p2x[56:0];",
        "    default: is_inst3_create_p2x[56:0] = {57{1'bx}};",
        "  endcase",
        "end",
    ]
    sites.append(Site(
        name="dp.shift_muxes",
        role="dp",
        anchor=[
            "//----------------------------------------------------------",
            "//            pipeline entry registers instance",
        ],
        action="before",
        new_lines=wrap_ifdef(shift_body, markers, "dp.shift_muxes") + [""],
    ))

    # 6. pipe_entry instance connections (4 instances)
    for i in range(4):
        sites.append(Site(
            name=f"dp.pipe_entry{i}.conns",
            role="dp",
            anchor=[conn("x_entry_vld", f"is_inst{i}_entry_vld")],
            action="after",
            new_lines=wrap_ifdef([
                conn("x_create_p2x", f"is_inst{i}_create_p2x"),
                conn("x_read_p2x", f"is_inst{i}_read_p2x"),
            ], markers, f"dp.pipe_entry{i}.conns"),
        ))

    # 7. 4->2 BIQ create selection mux + gated outputs + is_mux assertion
    body: list[str] = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: sibling {w}-bit payload through the 4->2 BIQ",
        "//  create selection mux (same ctrl_dp_is_dis_biq_create0/1_sel),",
        "//  plus create0/create1 gated outputs and bypass payload.",
        "//----------------------------------------------------------",
    ]
    for sel, target in (("create0", "is_biq_create0_p2x"),
                        ("create1", "is_biq_create1_p2x")):
        body += [
            "always @( is_inst0_read_p2x[56:0]",
            "       or is_inst1_read_p2x[56:0]",
            "       or is_inst2_read_p2x[56:0]",
            "       or is_inst3_read_p2x[56:0]",
            f"       or ctrl_dp_is_dis_biq_{sel}_sel[1:0])",
            "begin",
            f"  case(ctrl_dp_is_dis_biq_{sel}_sel[1:0])",
        ]
        for i in range(4):
            body.append(
                f"    2'd{i}: {target}[56:0] = is_inst{i}_read_p2x[56:0];"
            )
        body += [
            f"    default: {target}[56:0] = {{57{{1'bx}}}};",
            "  endcase",
            "end",
        ]
    body += [
        "",
        "assign dp_biq_create0_p2x[56:0] = {57{ctrl_biq_create0_gateclk_en}}",
        "                                   & is_biq_create0_p2x[56:0];",
        "assign dp_biq_create1_p2x[56:0] = {57{ctrl_biq_create1_gateclk_en}}",
        "                                   & is_biq_create1_p2x[56:0];",
        "assign dp_biq_bypass_p2x[56:0]  = is_biq_create0_p2x[56:0];",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: site=is_mux",
        "//  payload source slot == legacy create0/1 selection slot",
        "//----------------------------------------------------------",
        "assign uisa_p2_ismux_exp0[56:0] =",
        "        (ctrl_dp_is_dis_biq_create0_sel[1:0] == 2'd0) ? is_inst0_read_p2x[56:0] :",
        "        (ctrl_dp_is_dis_biq_create0_sel[1:0] == 2'd1) ? is_inst1_read_p2x[56:0] :",
        "        (ctrl_dp_is_dis_biq_create0_sel[1:0] == 2'd2) ? is_inst2_read_p2x[56:0] :",
        "                                                        is_inst3_read_p2x[56:0];",
        "assign uisa_p2_ismux_exp1[56:0] =",
        "        (ctrl_dp_is_dis_biq_create1_sel[1:0] == 2'd0) ? is_inst0_read_p2x[56:0] :",
        "        (ctrl_dp_is_dis_biq_create1_sel[1:0] == 2'd1) ? is_inst1_read_p2x[56:0] :",
        "        (ctrl_dp_is_dis_biq_create1_sel[1:0] == 2'd2) ? is_inst2_read_p2x[56:0] :",
        "                                                        is_inst3_read_p2x[56:0];",
        "assign uisa_p2_ismux_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "assign uisa_p2_ismux_bad = !uisa_p2_ismux_clr && (",
        "        (ctrl_biq_create0_dp_en && (is_biq_create0_p2x[56:0] !== uisa_p2_ismux_exp0[56:0]))",
        "     || (ctrl_biq_create1_dp_en && (is_biq_create1_p2x[56:0] !== uisa_p2_ismux_exp1[56:0])));",
        "",
        "reg [31:0] uisa_p2pair_ismux_count;",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2pair_ismux_err[31:0]   <= 32'b0;",
        "    uisa_p2pair_ismux_count[31:0] <= 32'b0;",
        "  end",
        "  else if(uisa_p2_ismux_bad) begin",
        "    uisa_p2pair_ismux_err[31:0] <= uisa_p2pair_ismux_err[31:0] + 32'b1;",
        "    if(uisa_p2pair_ismux_err[31:0] < 32'd64)",
        '      $display("UISA_P2PAIR VIOLATION site=is_mux errors=%0d sel0=%0d sel1=%0d",',
        "               uisa_p2pair_ismux_err[31:0],",
        "               ctrl_dp_is_dis_biq_create0_sel[1:0],",
        "               ctrl_dp_is_dis_biq_create1_sel[1:0]);",
        "  end",
        "  else",
        "    uisa_p2pair_ismux_err[31:0] <= uisa_p2pair_ismux_err[31:0];",
        "  if(!uisa_p2_ismux_clr && (ctrl_biq_create0_dp_en || ctrl_biq_create1_dp_en))",
        "    uisa_p2pair_ismux_count[31:0] <= uisa_p2pair_ismux_count[31:0] + 32'b1;",
        "end",
        "",
        "final begin",
        '  $display("UISA_P2PAIR FINAL site=is_mux count=%0d errors=%0d",',
        "           uisa_p2pair_ismux_count[31:0], uisa_p2pair_ismux_err[31:0]);",
        "end",
    ]
    sites.append(Site(
        name="dp.biq_create_mux",
        role="dp",
        anchor=[
            "//----------------------------------------------------------",
            "//                Reorganize for BIQ create",
        ],
        action="before",
        new_lines=wrap_ifdef(body, markers, "dp.biq_create_mux") + [""],
    ))

    return sites


def _iq_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    assert sp.key == "biq", "IQ surgery only parameterized for BIQ"
    p = sp.prefix
    w = sp.width
    wl = sp.width_last
    n = sp.entries
    sites: list[Site] = []

    # 1. module port list
    sites.append(Site(
        name="iq.port_list",
        role="iq",
        anchor=[
            "  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,",
            "  vfpu_idu_ex1_pipe7_preg_dupx",
        ],
        action="replace",
        new_lines=[],
        replace_with=["  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,"]
        + wrap_ifdef([
            "  dp_biq_bypass_p2x,",
            "  dp_biq_create0_p2x,",
            "  dp_biq_create1_p2x,",
            "  biq_dp_issue_read_p2x,",
        ], markers, "iq.port_list")
        + ["  vfpu_idu_ex1_pipe7_preg_dupx"],
    ))

    # 2. input declarations
    sites.append(Site(
        name="iq.inputs",
        role="iq",
        anchor=["input   [81:0]  dp_biq_create1_data;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("input", "[56 :0]", "dp_biq_bypass_p2x", 57),
            decl("input", "[56 :0]", "dp_biq_create0_p2x", 57),
            decl("input", "[56 :0]", "dp_biq_create1_p2x", 57),
        ], markers, "iq.inputs"),
    ))

    # 3. output declaration
    sites.append(Site(
        name="iq.outputs",
        role="iq",
        anchor=["output  [81:0]  biq_dp_issue_read_data;"],
        action="after",
        new_lines=wrap_ifdef([
            decl("output", "[56 :0]", "biq_dp_issue_read_p2x", 57),
        ], markers, "iq.outputs"),
    ))

    # 4. internal reg/wire declarations
    body: list[str] = []
    for i in range(n):
        body.append(decl("reg", "[56 :0]", f"biq_entry{i}_create_p2x", 56))
    body.append(decl("reg", "[56 :0]", "biq_entry_read_p2x", 56))
    # hand-layout quirk in committed tree: entry0 read wire unpadded
    body.append(decl("wire", "[56 :0]", "biq_entry0_read_p2x", None))
    for i in range(n):
        for tail in ("entry_cnt", "entry_err", "freeze_cnt", "freeze_err"):
            name = f"biq_entry{i}_uisa_{tail}"
            # committed tree pads these wires to fixed visual columns 59/60
            body.append(decl("wire", "[31:0]", name, 59 if i < 10 else 60))
    body.append(" " * 19)  # hand-layout padded blank line in committed tree
    for i in range(1, n):
        body.append(decl("wire", "[56 :0]", f"biq_entry{i}_read_p2x", 56))
    body += [
        decl("reg", "[56 :0]", "uisa_p2_issue_exp", 56),
        decl("wire", "", "uisa_p2pair_issue_clr", 56),
        decl("wire", "", "uisa_p2pair_issue_bad", 56),
        decl("reg", "[31 :0]", "uisa_p2pair_issue_err", 56),
        decl("wire", "", "uisa_p2pair_bypass_clr", 56),
        decl("wire", "", "uisa_p2pair_bypass_bad", 56),
        decl("reg", "[31 :0]", "uisa_p2pair_bypass_err", 56),
        decl("reg", "[11 :0]", "uisa_p2_entry_replay_seen", 56),
        decl("wire", "[11 :0]", "uisa_p2_replay_ev", 56),
        decl("wire", "", "uisa_p2pair_replay_clr", 56),
        decl("wire", "", "uisa_p2pair_replay_hit", 56),
        decl("reg", "[31 :0]", "uisa_p2pair_replay_count", 56),
        decl("reg", "[31 :0]", "uisa_p2pair_replay_err", 56),
    ]
    sites.append(Site(
        name="iq.decls",
        role="iq",
        anchor=["reg     [81:0]  biq_entry_read_data;"],
        action="after",
        new_lines=wrap_ifdef(body, markers, "iq.decls"),
    ))

    # 5. per-entry create payload selectors
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: {n} entry create payload selectors mirroring the",
        "//  legacy create_data mux (same biq_entry_create_sel per entry)",
        "//----------------------------------------------------------",
    ]
    for i in range(n):
        body += [
            f"always @( biq_entry_create_sel[{i}]",
            "       or dp_biq_create1_p2x[56:0]",
            "       or dp_biq_create0_p2x[56:0])",
            "begin",
            f"  if(!biq_entry_create_sel[{i}])",
            f"    biq_entry{i}_create_p2x[56:0] = dp_biq_create0_p2x[56:0];",
            "  else",
            f"    biq_entry{i}_create_p2x[56:0] = dp_biq_create1_p2x[56:0];",
            "end",
        ]
    sites.append(Site(
        name="iq.create_sels",
        role="iq",
        anchor=[
            "//==========================================================",
            "//             Branch Issue Queue Issue Control",
            "//==========================================================",
        ],
        action="before",
        new_lines=wrap_ifdef(body, markers, "iq.create_sels") + [""],
    ))

    # 6. issue read mux + bypass/issue/replay assertions + aggregated FINALs
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: sibling {w}-bit issue read mux + empty-queue",
        "//  create->issue bypass payload (same biq_entry_issue_en /",
        "//  biq_create_bypass_empty select as legacy)",
        "//----------------------------------------------------------",
    ]
    sens = [f"       or biq_entry{i}_read_p2x[56:0]" for i in range(n)]
    sel = "       or biq_entry_issue_en[11:0])"
    body.append("always @( biq_entry0_read_p2x[56:0]")
    body += sens[1:] + [sel, "begin", "  case (biq_entry_issue_en[11:0])"]
    for i in range(n):
        body.append(
            f"    12'h{1 << i:03x}: biq_entry_read_p2x[56:0] = "
            f"biq_entry{i}_read_p2x[56:0];"
        )
    body += [
        "    default: biq_entry_read_p2x[56:0] = {57{1'bx}};",
        "  endcase",
        "end",
        "",
        "assign biq_dp_issue_read_p2x[56:0] =",
        "         (biq_create_bypass_empty)",
        "         ? dp_biq_bypass_p2x[56:0]",
        "         : biq_entry_read_p2x[56:0];",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: site=issue",
        "//  issue payload == entry selected by biq_entry_issue_en",
        "//  (or bypass payload when biq_create_bypass_empty)",
        "//----------------------------------------------------------",
        "always @( biq_entry0_read_p2x[56:0]",
    ]
    body += sens[1:] + [sel, "begin", "  case (biq_entry_issue_en[11:0])"]
    for i in range(n):
        body.append(
            f"    12'h{1 << i:03x}: uisa_p2_issue_exp[56:0] = "
            f"biq_entry{i}_read_p2x[56:0];"
        )
    body += [
        "    default: uisa_p2_issue_exp[56:0] = {57{1'bx}};",
        "  endcase",
        "end",
        "",
        "assign uisa_p2pair_issue_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "assign uisa_p2pair_issue_bad = !uisa_p2pair_issue_clr && biq_xx_issue_en",
        "        && (biq_dp_issue_read_p2x[56:0] !==",
        "            (biq_create_bypass_empty ? dp_biq_bypass_p2x[56:0]",
        "                                     : uisa_p2_issue_exp[56:0]));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        "    uisa_p2pair_issue_err[31:0] <= 32'b0;",
        "  else if(uisa_p2pair_issue_bad) begin",
        "    uisa_p2pair_issue_err[31:0] <= uisa_p2pair_issue_err[31:0] + 32'b1;",
        "    if(uisa_p2pair_issue_err[31:0] < 32'd64)",
        '      $display("UISA_P2PAIR VIOLATION site=issue errors=%0d sel=%h",',
        "               uisa_p2pair_issue_err[31:0], biq_entry_issue_en[11:0]);",
        "  end",
        "  else",
        "    uisa_p2pair_issue_err[31:0] <= uisa_p2pair_issue_err[31:0];",
        "end",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: site=bypass",
        "//  bypass payload == create0 payload when bypass is active",
        "//----------------------------------------------------------",
        "assign uisa_p2pair_bypass_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "assign uisa_p2pair_bypass_bad = !uisa_p2pair_bypass_clr && biq_bypass_en",
        "        && (dp_biq_bypass_p2x[56:0] !== dp_biq_create0_p2x[56:0]);",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        "    uisa_p2pair_bypass_err[31:0] <= 32'b0;",
        "  else if(uisa_p2pair_bypass_bad) begin",
        "    uisa_p2pair_bypass_err[31:0] <= uisa_p2pair_bypass_err[31:0] + 32'b1;",
        "    if(uisa_p2pair_bypass_err[31:0] < 32'd64)",
        '      $display("UISA_P2PAIR VIOLATION site=bypass errors=%0d bypass=%h create0=%h",',
        "               uisa_p2pair_bypass_err[31:0], dp_biq_bypass_p2x[56:0],",
        "               dp_biq_create0_p2x[56:0]);",
        "  end",
        "  else",
        "    uisa_p2pair_bypass_err[31:0] <= uisa_p2pair_bypass_err[31:0];",
        "end",
        "",
        "//----------------------------------------------------------",
        "//  U2 replay evidence: site=replay",
        "//  Proxy: per-entry sticky bit set when the entry is observed",
        "//  frozen (vld && !vld_with_frz) or launch-fail-cleared",
        "//  (frz_clr), cleared on create/flush or when counted at issue.",
        "//  count increments on each pipe2 entry issue whose entry had",
        "//  previously been frozen/failed.  No independent protocol",
        "//  violation is derivable from this proxy alone -> errors=0.",
        "//----------------------------------------------------------",
        "assign uisa_p2_replay_ev[11:0] = {",
    ]
    # entry 11 and 10 use compact spacing; entries 9..0 are aligned with
    # extra spaces before ||/&& and a trailing space inside the inner parens.
    for i in range(n - 1, -1, -1):
        suffix = "," if i != 0 else ""
        if i in (n - 1, n - 2):
            line = (f"  (biq_entry{i}_frz_clr || (biq_entry{i}_vld && "
                    f"!biq_entry{i}_vld_with_frz)){suffix}")
        else:
            line = (f"  (biq_entry{i}_frz_clr  || (biq_entry{i}_vld  && "
                    f"!biq_entry{i}_vld_with_frz )){suffix}")
        body.append(line)
    body += [
        "};",
        "assign uisa_p2pair_replay_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "assign uisa_p2pair_replay_hit = !uisa_p2pair_replay_clr && biq_xx_issue_en",
        "        && (|(biq_entry_issue_en[11:0] & uisa_p2_entry_replay_seen[11:0]));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2_entry_replay_seen[11:0] <= 12'b0;",
        "    uisa_p2pair_replay_count[31:0]  <= 32'b0;",
        "    uisa_p2pair_replay_err[31:0]    <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2pair_replay_clr)",
        "      uisa_p2_entry_replay_seen[11:0] <= 12'b0;",
        "    else",
        "      uisa_p2_entry_replay_seen[11:0] <=",
        "        ( (uisa_p2_entry_replay_seen[11:0]",
        "           & ~biq_entry_create_en[11:0]",
        "           & ~(biq_entry_issue_en[11:0] & uisa_p2_entry_replay_seen[11:0]))",
        "        | (uisa_p2_replay_ev[11:0]",
        "           & ~biq_entry_create_en[11:0]",
        "           & ~biq_entry_issue_en[11:0]) );",
        "    if(uisa_p2pair_replay_hit)",
        "      uisa_p2pair_replay_count[31:0] <= uisa_p2pair_replay_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2pair_replay_count[31:0] <= uisa_p2pair_replay_count[31:0];",
        "    uisa_p2pair_replay_err[31:0] <= uisa_p2pair_replay_err[31:0];",
        "  end",
        "end",
        "",
        "// event counters (oracle spot-review finding 3: path coverage must be",
        "// quantified, not just line presence). issue counts split by path.",
        "reg [31:0] uisa_p2pair_issue_count;",
        "reg [31:0] uisa_p2pair_issue_via_bypass;",
        "reg [31:0] uisa_p2pair_issue_via_entry;",
        "reg [31:0] uisa_p2pair_bypass_count;",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2pair_issue_count[31:0]     <= 32'b0;",
        "    uisa_p2pair_issue_via_bypass[31:0]<= 32'b0;",
        "    uisa_p2pair_issue_via_entry[31:0] <= 32'b0;",
        "    uisa_p2pair_bypass_count[31:0]    <= 32'b0;",
        "  end",
        "  else begin",
        "    if(!uisa_p2pair_issue_clr && biq_xx_issue_en) begin",
        "      uisa_p2pair_issue_count[31:0] <= uisa_p2pair_issue_count[31:0] + 32'b1;",
        "      if(biq_create_bypass_empty)",
        "        uisa_p2pair_issue_via_bypass[31:0] <= uisa_p2pair_issue_via_bypass[31:0] + 32'b1;",
        "      else",
        "        uisa_p2pair_issue_via_entry[31:0] <= uisa_p2pair_issue_via_entry[31:0] + 32'b1;",
        "    end",
        "    if(!uisa_p2pair_bypass_clr && biq_bypass_en)",
        "      uisa_p2pair_bypass_count[31:0] <= uisa_p2pair_bypass_count[31:0] + 32'b1;",
        "  end",
        "end",
        "",
        "// aggregated per-entry evidence (oracle finding 4: no per-instance FINALs)",
    ]
    # aggregation wires: two entries per line; entries 10/11 end the line
    # with a single space before '+', entries 0..9 with two.
    for metric in ("entry_cnt", "entry_err", "freeze_cnt", "freeze_err"):
        body.append(f"wire [31:0] uisa_p2pair_{metric}_sum =")
        for pair in range(n // 2):
            i = pair * 2
            name_lo = f"biq_entry{i}_uisa_{metric}"
            name_hi = f"biq_entry{i + 1}_uisa_{metric}"
            sep = " " if i >= 10 else "  "
            prefix = "    " if i == 0 else "  + "
            suffix = ";" if i == n - 2 else ""
            body.append(f"{prefix}{name_lo}{sep}+ {name_hi}{suffix}")
    body += [
        "",
        "final begin",
        '  $display("UISA_P2PAIR FINAL site=issue count=%0d errors=%0d via_bypass=%0d via_entry=%0d",',
        "           uisa_p2pair_issue_count[31:0], uisa_p2pair_issue_err[31:0],",
        "           uisa_p2pair_issue_via_bypass[31:0], uisa_p2pair_issue_via_entry[31:0]);",
        '  $display("UISA_P2PAIR FINAL site=bypass count=%0d errors=%0d",',
        "           uisa_p2pair_bypass_count[31:0], uisa_p2pair_bypass_err[31:0]);",
        '  $display("UISA_P2PAIR FINAL site=entry count=%0d errors=%0d",',
        "           uisa_p2pair_entry_cnt_sum, uisa_p2pair_entry_err_sum);",
        '  $display("UISA_P2PAIR FINAL site=freeze count=%0d errors=%0d",',
        "           uisa_p2pair_freeze_cnt_sum, uisa_p2pair_freeze_err_sum);",
        '  $display("UISA_P2PAIR FINAL site=replay count=%0d errors=%0d",',
        "           uisa_p2pair_replay_count[31:0], uisa_p2pair_replay_err[31:0]);",
        "end",
    ]

    sites.append(Site(
        name="iq.issue_read_and_assert",
        role="iq",
        anchor=[
            "//==========================================================",
            "//            Branch Issue Queue Launch Control",
            "//==========================================================",
        ],
        action="before",
        new_lines=wrap_ifdef(body, markers, "iq.issue_read_and_assert") + [""],
    ))

    # 7. entry instance port connections (12 instances)
    for i in range(n):
        inst = f"biq_entry{i}"
        sites.append(Site(
            name=f"iq.entry{i}.create_conn",
            role="iq",
            anchor=[conn("x_create_data", f"{inst}_create_data")],
            action="after",
            new_lines=wrap_ifdef([
                conn("x_create_p2x", f"{inst}_create_p2x"),
            ], markers, f"iq.entry{i}.create_conn"),
        ))
        sites.append(Site(
            name=f"iq.entry{i}.read_conn",
            role="iq",
            anchor=[conn("x_rdy", f"{inst}_rdy")],
            action="after",
            new_lines=wrap_ifdef([
                conn("x_read_p2x", f"{inst}_read_p2x"),
                conn("uisa_p2pair_entry_cnt_o", f"{inst}_uisa_entry_cnt",
                     port_w=38, sig_w=38 if i < 10 else 39),
                conn("uisa_p2pair_entry_err_o", f"{inst}_uisa_entry_err",
                     port_w=38, sig_w=38 if i < 10 else 39),
                conn("uisa_p2pair_freeze_cnt_o", f"{inst}_uisa_freeze_cnt",
                     port_w=38, sig_w=38 if i < 10 else 39),
                conn("uisa_p2pair_freeze_err_o", f"{inst}_uisa_freeze_err",
                     port_w=38, sig_w=38 if i < 10 else 39),
            ], markers, f"iq.entry{i}.read_conn"),
        ))
    return sites


def _rf_dp_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    assert sp.key == "biq", "rf_dp surgery only parameterized for BIQ"
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []

    # 1. module port list
    sites.append(Site(
        name="rf_dp.port_list",
        role="rf_dp",
        anchor=["  viq1_xx_gateclk_issue_en,", "  viq1_xx_issue_en", ");"],
        action="replace",
        new_lines=[],
        replace_with=["  viq1_xx_gateclk_issue_en,"]
        + wrap_ifdef([
            "  biq_dp_issue_read_p2x,",
            "  ctrl_rf_pipe2_inst_vld,",
        ], markers, "rf_dp.port_list")
        + ["  viq1_xx_issue_en", ");"],
    ))

    # 2. input declarations
    rf_inputs_block = wrap_ifdef([
        # hand-layout quirk: committed line padded to 55 rather than 56
        decl("input", "[56 :0]", "biq_dp_issue_read_p2x", 55),
        decl("input", "", "ctrl_rf_pipe2_inst_vld", 56),
    ], markers, "rf_dp.inputs")
    if not markers:
        # hand-layout quirk: committed `endif carries one trailing space
        rf_inputs_block[-1] = "`endif "
    sites.append(Site(
        name="rf_dp.inputs",
        role="rf_dp",
        anchor=["input   [81 :0]  biq_dp_issue_read_data;"],
        action="after",
        new_lines=rf_inputs_block,
    ))

    # 3. reg/wire declarations
    body = [
        decl("reg", "[56 :0]", "rf_pipe2_p2x", 56),
        decl("wire", "", "uisa_p2_flush_p2x", 56),
        decl("wire", "[7  :0]", "uisa_p2_uop_func", 56),
        decl("wire", "[20 :0]", "uisa_p2_uop_offset", 56),
        decl("wire", "", "uisa_p2_type_viol", 56),
        decl("wire", "[7  :0]", "uisa_p2_final_func", 56),
        decl("wire", "[20 :0]", "uisa_p2_final_offset", 56),
        decl("wire", "[31 :0]", "uisa_p2_det_error_count", 56),
        decl("wire", "[31 :0]", "uisa_p2_det_compare_count", 56),
    ]
    sites.append(Site(
        name="rf_dp.decls",
        role="rf_dp",
        anchor=["reg     [81 :0]  rf_pipe2_data;"],
        action="after",
        new_lines=wrap_ifdef(body, markers, "rf_dp.decls"),
    ))

    # 4. staging register always block
    staging_body = [
        f"// {sp.pass_label}: sibling {w}-bit payload register with identical rf_pipe2_clk /",
        "// biq_xx_issue_en qualification as rf_pipe2_data; flush clears valid only.",
        "always @(posedge rf_pipe2_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    rf_pipe2_p2x[{wl}:0]            <= {w}'b0;",
        "  else if(biq_xx_issue_en)",
        f"    rf_pipe2_p2x[{wl}:0]            <= biq_dp_issue_read_p2x[{wl}:0];",
        "  else",
        f"    rf_pipe2_p2x[{wl}:0]            <= rf_pipe2_p2x[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name="rf_dp.staging",
        role="rf_dp",
        anchor=[
            "    rf_pipe2_data[BIQ_WIDTH-1:0]  <= rf_pipe2_data[BIQ_WIDTH-1:0];",
            "  end",
            "end",
            "",
            "//----------------------------------------------------------",
            "//                Source Pipeline Registers",
        ],
        action="replace",
        new_lines=[],
        replace_with=[
            "    rf_pipe2_data[BIQ_WIDTH-1:0]  <= rf_pipe2_data[BIQ_WIDTH-1:0];",
            "  end",
            "end",
            "",
        ] + wrap_ifdef(staging_body, markers, "rf_dp.staging") + [
            "",
            "//----------------------------------------------------------",
            "//                Source Pipeline Registers",
        ],
    ))

    # 5. pipe2 mapper / switch mux / detector block
    body = [
        "//==========================================================",
        f"//  {sp.pass_label}: pipe2 payload mapper / mux / detector",
        "//  (contract §4.4/§5; mapper transitional until BJU canonical)",
        "//==========================================================",
        "assign uisa_p2_flush_p2x = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "",
        "ct_idu_uop_p2map  x_ct_idu_uop_p2map (",
        "  .p2x            (rf_pipe2_p2x[56:0]           ),",
        "  .func           (uisa_p2_uop_func[7:0]        ),",
        "  .offset         (uisa_p2_uop_offset[20:0]     ),",
        "  .type_viol      (uisa_p2_type_viol            )",
        ");",
        "",
        "`ifdef UISA_P2_SWITCH",
        "assign uisa_p2_final_func[7:0]      = uisa_p2_uop_func[7:0];",
        "assign uisa_p2_final_offset[20:0]   = uisa_p2_uop_offset[20:0];",
        "`else",
        "assign uisa_p2_final_func[7:0]      = pipe2_decd_func[7:0];",
        "assign uisa_p2_final_offset[20:0]   = pipe2_decd_offset[20:0];",
        "`endif",
        "",
        "ct_idu_uop_p2det  x_ct_idu_uop_p2det (",
        "  .clk            (forever_cpuclk                       ),",
        "  .cpurst_b       (cpurst_b                             ),",
        "  .flush          (uisa_p2_flush_p2x                    ),",
        "  .issue_vld      (ctrl_rf_pipe2_inst_vld               ),",
        "  .legacy_func    (pipe2_decd_func[7:0]                 ),",
        "  .legacy_offset  (pipe2_decd_offset[20:0]              ),",
        "  .uop_func       (uisa_p2_uop_func[7:0]                ),",
        "  .uop_offset     (uisa_p2_uop_offset[20:0]             ),",
        "  .uop_type_viol  (uisa_p2_type_viol                    ),",
        "  .final_func     (uisa_p2_final_func[7:0]              ),",
        "  .final_offset   (uisa_p2_final_offset[20:0]           ),",
        "  .legacy_opcode  (rf_pipe2_data[BIQ_OPCODE:BIQ_OPCODE-31]),",
        "  .error_count    (uisa_p2_det_error_count[31:0]        ),",
        "  .compare_count  (uisa_p2_det_compare_count[31:0]      )",
        ");",
        "",
        "wire _uisa_p2_rf_unused_ok = &{1'b0, uisa_p2_det_error_count,",
        "                                uisa_p2_det_compare_count};",
    ]
    sites.append(Site(
        name="rf_dp.p2map_mux_det",
        role="rf_dp",
        anchor=[
            "assign pipe2_decd_opcode[31:0]      = rf_pipe2_data[BIQ_OPCODE:BIQ_OPCODE-31];",
            "",
            "//----------------------------------------------------------",
            "//                    Source Operand 0",
        ],
        action="replace",
        new_lines=[],
        replace_with=[
            "assign pipe2_decd_opcode[31:0]      = rf_pipe2_data[BIQ_OPCODE:BIQ_OPCODE-31];",
            "",
        ] + wrap_ifdef(body, markers, "rf_dp.p2map_mux_det") + [
            "",
            "//----------------------------------------------------------",
            "//                    Source Operand 0",
        ],
    ))

    # 6. wrap final pipe2 func output assign
    if markers:
        func_block = [
            "`ifdef UISA_P2",
            "// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
            "site=rf_dp.func_mux",
            "assign idu_iu_rf_pipe2_func[7:0]    = uisa_p2_final_func[7:0];",
            "`else",
            "assign idu_iu_rf_pipe2_func[7:0]    = pipe2_decd_func[7:0];",
            "// END-DO-NOT-EDIT site=rf_dp.func_mux",
            "`endif",
        ]
        offset_block = [
            "`ifdef UISA_P2",
            "// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
            "site=rf_dp.offset_mux",
            "assign idu_iu_rf_pipe2_offset[20:0] = uisa_p2_final_offset[20:0];",
            "`else",
            "assign idu_iu_rf_pipe2_offset[20:0] = pipe2_decd_offset[20:0];",
            "// END-DO-NOT-EDIT site=rf_dp.offset_mux",
            "`endif",
        ]
    else:
        func_block = [
            "`ifdef UISA_P2",
            "assign idu_iu_rf_pipe2_func[7:0]    = uisa_p2_final_func[7:0];",
            "`else",
            "assign idu_iu_rf_pipe2_func[7:0]    = pipe2_decd_func[7:0];",
            "`endif",
        ]
        offset_block = [
            "`ifdef UISA_P2",
            "assign idu_iu_rf_pipe2_offset[20:0] = uisa_p2_final_offset[20:0];",
            "`else",
            "assign idu_iu_rf_pipe2_offset[20:0] = pipe2_decd_offset[20:0];",
            "`endif",
        ]
    sites.append(Site(
        name="rf_dp.func_mux",
        role="rf_dp",
        anchor=["assign idu_iu_rf_pipe2_func[7:0]    = pipe2_decd_func[7:0];"],
        action="replace",
        new_lines=[],
        replace_with=func_block,
    ))
    sites.append(Site(
        name="rf_dp.offset_mux",
        role="rf_dp",
        anchor=["assign idu_iu_rf_pipe2_offset[20:0] = pipe2_decd_offset[20:0];"],
        action="replace",
        new_lines=[],
        replace_with=offset_block,
    ))
    return sites


# ---------------------------------------------------------------------------
# Pass 2b AIQ0/AIQ1 transport builders (P2BX 84-bit canonical payload)
# ---------------------------------------------------------------------------

def _rng(hi: int) -> str:
    """Vendor-style declaration range string, e.g. [83 :0], [31 :0]."""
    return f"[{str(hi):<3}:0]"


def _ifdef_else_block(new_body: Sequence[str], legacy_lines: Sequence[str],
                      markers: bool, site_name: str) -> list[str]:
    out = ["`ifdef UISA_P2B"]
    if markers:
        out.append(
            "// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
            f"site={site_name}"
        )
    out.extend(new_body)
    if markers:
        out.append(f"// END-DO-NOT-EDIT site={site_name}")
    out.append("`else")
    out.extend(legacy_lines)
    out.append("`endif")
    return out


def _p2b_input_decls(sp: QueueSpec, pref: str, names: Sequence[str]) -> list[str]:
    return [decl("input", _rng(sp.width_last), n, 57) for n in names]


def _aiq_iq_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    p = sp.prefix
    idx = sp.queue_index
    w = sp.width
    wl = sp.width_last
    n = sp.entries
    wmacro = f"AIQ{idx}_WIDTH"
    sites: list[Site] = []

    # 1. module port list
    sites.append(Site(
        name=f"{p}.port_list",
        role="iq",
        anchor=[
            "  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,",
            "  vfpu_idu_ex1_pipe7_preg_dupx",
        ],
        action="replace",
        new_lines=[],
        replace_with=["  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,"]
        + wrap_p2b([
            f"  dp_{p}_bypass_p2b,",
            f"  dp_{p}_create0_p2b,",
            f"  dp_{p}_create1_p2b,",
            f"  {p}_dp_issue_read_p2b,",
        ], markers, f"{p}.port_list")
        + ["  vfpu_idu_ex1_pipe7_preg_dupx"],
    ))

    # 2. input declarations
    sites.append(Site(
        name=f"{p}.inputs",
        role="iq",
        anchor=[f"input   {sp.legacy_range}  dp_{p}_create1_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("input", _rng(wl), f"dp_{p}_bypass_p2b", 57),
            decl("input", _rng(wl), f"dp_{p}_create0_p2b", 57),
            decl("input", _rng(wl), f"dp_{p}_create1_p2b", 57),
        ], markers, f"{p}.inputs"),
    ))

    # 3. output declaration
    sites.append(Site(
        name=f"{p}.outputs",
        role="iq",
        anchor=[f"output  {sp.legacy_range}  {p}_dp_issue_read_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("output", _rng(wl), f"{p}_dp_issue_read_p2b", 57),
        ], markers, f"{p}.outputs"),
    ))

    # 4. reg/wire declarations
    body: list[str] = []
    for i in range(n):
        body.append(decl("reg", _rng(wl), f"{p}_entry{i}_create_p2b", 57))
    body.append(decl("reg", _rng(wl), f"{p}_entry_read_p2b", 57))
    for i in range(n):
        body.append(decl("wire", _rng(wl), f"{p}_entry{i}_read_p2b", 57))
    for i in range(n):
        for tail in ("entry_cnt", "entry_err", "freeze_cnt", "freeze_err"):
            body.append(decl("wire", "[31 :0]", f"{p}_entry{i}_uisa_{tail}", 57))
    body += [
        decl("reg", _rng(wl), f"uisa_p2b_{p}_issue_exp", 57),
        decl("wire", "", f"uisa_p2b_{p}_pair_issue_clr", 57),
        decl("wire", "", f"uisa_p2b_{p}_pair_issue_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_issue_err", 57),
        decl("wire", "", f"uisa_p2b_{p}_pair_bypass_clr", 57),
        decl("wire", "", f"uisa_p2b_{p}_pair_bypass_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_bypass_err", 57),
        decl("reg", "[7  :0]", f"uisa_p2b_{p}_replay_seen", 57),
        decl("wire", "[7  :0]", f"uisa_p2b_{p}_replay_ev", 57),
        decl("wire", "", f"uisa_p2b_{p}_pair_replay_clr", 57),
        decl("wire", "", f"uisa_p2b_{p}_pair_replay_hit", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_replay_count", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_replay_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_issue_count", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_issue_via_bypass", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_issue_via_entry", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_bypass_count", 57),
    ]
    sites.append(Site(
        name=f"{p}.decls",
        role="iq",
        anchor=[f"reg     {sp.legacy_range}  {p}_entry_read_data;"],
        action="after",
        new_lines=wrap_p2b(body, markers, f"{p}.decls"),
    ))

    # 5. entry create payload selectors
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: {n} entry create payload selectors mirroring the",
        "//  legacy create_data mux (same entry_create_sel per entry)",
        "//----------------------------------------------------------",
    ]
    for i in range(n):
        body += [
            f"always @( {p}_entry_create_sel[{i}]",
            f"       or dp_{p}_create1_p2b[{wl}:0]",
            f"       or dp_{p}_create0_p2b[{wl}:0])",
            "begin",
            f"  if(!{p}_entry_create_sel[{i}])",
            f"    {p}_entry{i}_create_p2b[{wl}:0] = dp_{p}_create0_p2b[{wl}:0];",
            "  else",
            f"    {p}_entry{i}_create_p2b[{wl}:0] = dp_{p}_create1_p2b[{wl}:0];",
            "end",
        ]
    sites.append(Site(
        name=f"{p}.create_sels",
        role="iq",
        anchor=[
            "//==========================================================",
            f"//             ALU Issue Queue {idx} Issue Control",
            "//==========================================================",
        ],
        action="before",
        new_lines=wrap_p2b(body, markers, f"{p}.create_sels") + [""],
    ))

    # 6. issue read mux + bypass/issue/replay assertions + FINALs
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: sibling {w}-bit issue read mux + empty-queue",
        "//  create->issue bypass payload (same entry_issue_en /",
        "//  create_bypass_empty select as legacy)",
        "//----------------------------------------------------------",
    ]
    sens = [f"       or {p}_entry{i}_read_p2b[{wl}:0]" for i in range(n)]
    sel = f"       or {p}_entry_issue_en[7:0])"
    body.append(f"always @( {p}_entry0_read_p2b[{wl}:0]")
    body += sens[1:] + [sel, "begin", f"  case ({p}_entry_issue_en[7:0])"]
    for i in range(n):
        body.append(
            f"    8'h{1 << i:02x}: {p}_entry_read_p2b[{wl}:0] = "
            f"{p}_entry{i}_read_p2b[{wl}:0];"
        )
    body += [
        f"    default: {p}_entry_read_p2b[{wl}:0] = {{{w}{{1'bx}}}};",
        "  endcase",
        "end",
        "",
        f"assign {p}_dp_issue_read_p2b[{wl}:0] =",
        f"         ({p}_create_bypass_empty)",
        f"         ? dp_{p}_bypass_p2b[{wl}:0]",
        f"         : {p}_entry_read_p2b[{wl}:0];",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} site=issue",
        f"//  issue payload == entry selected by {p}_entry_issue_en",
        "//  (or bypass payload when create_bypass_empty)",
        "//----------------------------------------------------------",
        f"always @( {p}_entry0_read_p2b[{wl}:0]",
    ]
    body += sens[1:] + [sel, "begin", f"  case ({p}_entry_issue_en[7:0])"]
    for i in range(n):
        body.append(
            f"    8'h{1 << i:02x}: uisa_p2b_{p}_issue_exp[{wl}:0] = "
            f"{p}_entry{i}_read_p2b[{wl}:0];"
        )
    body += [
        f"    default: uisa_p2b_{p}_issue_exp[{wl}:0] = {{{w}{{1'bx}}}};",
        "  endcase",
        "end",
        "",
        f"assign uisa_p2b_{p}_pair_issue_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        f"assign uisa_p2b_{p}_pair_issue_bad = !uisa_p2b_{p}_pair_issue_clr && {p}_xx_issue_en",
        f"        && ({p}_dp_issue_read_p2b[{wl}:0] !==",
        f"            ({p}_create_bypass_empty ? dp_{p}_bypass_p2b[{wl}:0]",
        f"                                     : uisa_p2b_{p}_issue_exp[{wl}:0]));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    uisa_p2b_{p}_pair_issue_err[31:0] <= 32'b0;",
        f"  else if(uisa_p2b_{p}_pair_issue_bad) begin",
        f"    uisa_p2b_{p}_pair_issue_err[31:0] <= uisa_p2b_{p}_pair_issue_err[31:0] + 32'b1;",
        f"    if(uisa_p2b_{p}_pair_issue_err[31:0] < 32'd64)",
        f'      $display("UISA_P2PAIR VIOLATION queue={p} site=issue errors=%0d sel=%h",',
        f"               uisa_p2b_{p}_pair_issue_err[31:0], {p}_entry_issue_en[7:0]);",
        "  end",
        "  else",
        f"    uisa_p2b_{p}_pair_issue_err[31:0] <= uisa_p2b_{p}_pair_issue_err[31:0];",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} site=bypass",
        "//  bypass payload == create0 payload when bypass is active",
        "//----------------------------------------------------------",
        f"assign uisa_p2b_{p}_pair_bypass_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        f"assign uisa_p2b_{p}_pair_bypass_bad = !uisa_p2b_{p}_pair_bypass_clr && {p}_bypass_en",
        f"        && (dp_{p}_bypass_p2b[{wl}:0] !== dp_{p}_create0_p2b[{wl}:0]);",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    uisa_p2b_{p}_pair_bypass_err[31:0] <= 32'b0;",
        f"  else if(uisa_p2b_{p}_pair_bypass_bad) begin",
        f"    uisa_p2b_{p}_pair_bypass_err[31:0] <= uisa_p2b_{p}_pair_bypass_err[31:0] + 32'b1;",
        f"    if(uisa_p2b_{p}_pair_bypass_err[31:0] < 32'd64)",
        f'      $display("UISA_P2PAIR VIOLATION queue={p} site=bypass errors=%0d bypass=%h create0=%h",',
        f"               uisa_p2b_{p}_pair_bypass_err[31:0], dp_{p}_bypass_p2b[{wl}:0],",
        f"               dp_{p}_create0_p2b[{wl}:0]);",
        "  end",
        "  else",
        f"    uisa_p2b_{p}_pair_bypass_err[31:0] <= uisa_p2b_{p}_pair_bypass_err[31:0];",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 replay evidence: queue={p} site=replay",
        "//  Proxy: per-entry sticky bit set on frozen observation or",
        "//  launch-fail clear, cleared on create/flush/counted issue.",
        "//----------------------------------------------------------",
        f"assign uisa_p2b_{p}_replay_ev[7:0] = {{",
    ]
    for i in range(n - 1, -1, -1):
        suffix = "," if i != 0 else ""
        body.append(
            f"  ({p}_entry{i}_frz_clr || ({p}_entry{i}_vld && "
            f"!{p}_entry{i}_vld_with_frz)){suffix}"
        )
    body += [
        "};",
        f"assign uisa_p2b_{p}_pair_replay_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        f"assign uisa_p2b_{p}_pair_replay_hit = !uisa_p2b_{p}_pair_replay_clr && {p}_xx_issue_en",
        f"        && (|({p}_entry_issue_en[7:0] & uisa_p2b_{p}_replay_seen[7:0]));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2b_{p}_replay_seen[7:0] <= 8'b0;",
        f"    uisa_p2b_{p}_pair_replay_count[31:0]  <= 32'b0;",
        f"    uisa_p2b_{p}_pair_replay_err[31:0]    <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2b_{p}_pair_replay_clr)",
        f"      uisa_p2b_{p}_replay_seen[7:0] <= 8'b0;",
        "    else",
        f"      uisa_p2b_{p}_replay_seen[7:0] <=",
        f"        ( (uisa_p2b_{p}_replay_seen[7:0]",
        f"           & ~{p}_entry_create_en[7:0]",
        f"           & ~({p}_entry_issue_en[7:0] & uisa_p2b_{p}_replay_seen[7:0]))",
        f"        | (uisa_p2b_{p}_replay_ev[7:0]",
        f"           & ~{p}_entry_create_en[7:0]",
        f"           & ~{p}_entry_issue_en[7:0]) );",
        f"    if(uisa_p2b_{p}_pair_replay_hit)",
        f"      uisa_p2b_{p}_pair_replay_count[31:0] <= uisa_p2b_{p}_pair_replay_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2b_{p}_pair_replay_count[31:0] <= uisa_p2b_{p}_pair_replay_count[31:0];",
        f"    uisa_p2b_{p}_pair_replay_err[31:0] <= uisa_p2b_{p}_pair_replay_err[31:0];",
        "  end",
        "end",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2b_{p}_pair_issue_count[31:0]     <= 32'b0;",
        f"    uisa_p2b_{p}_pair_issue_via_bypass[31:0]<= 32'b0;",
        f"    uisa_p2b_{p}_pair_issue_via_entry[31:0] <= 32'b0;",
        f"    uisa_p2b_{p}_pair_bypass_count[31:0]    <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(!uisa_p2b_{p}_pair_issue_clr && {p}_xx_issue_en) begin",
        f"      uisa_p2b_{p}_pair_issue_count[31:0] <= uisa_p2b_{p}_pair_issue_count[31:0] + 32'b1;",
        f"      if({p}_create_bypass_empty)",
        f"        uisa_p2b_{p}_pair_issue_via_bypass[31:0] <= uisa_p2b_{p}_pair_issue_via_bypass[31:0] + 32'b1;",
        "      else",
        f"        uisa_p2b_{p}_pair_issue_via_entry[31:0] <= uisa_p2b_{p}_pair_issue_via_entry[31:0] + 32'b1;",
        "    end",
        f"    if(!uisa_p2b_{p}_pair_bypass_clr && {p}_bypass_en)",
        f"      uisa_p2b_{p}_pair_bypass_count[31:0] <= uisa_p2b_{p}_pair_bypass_count[31:0] + 32'b1;",
        "  end",
        "end",
        "",
        f"// aggregated per-entry evidence for queue={p}",
    ]
    for metric in ("entry_cnt", "entry_err", "freeze_cnt", "freeze_err"):
        body.append(f"wire [31:0] uisa_p2b_{p}_pair_{metric}_sum =")
        for i in range(n):
            prefix = "    " if i == 0 else "  + "
            suffix = ";" if i == n - 1 else ""
            body.append(f"{prefix}{p}_entry{i}_uisa_{metric}{suffix}")
    body += [
        "",
        "final begin",
        f'  $display("UISA_P2PAIR FINAL queue={p} site=issue count=%0d errors=%0d via_bypass=%0d via_entry=%0d",',
        f"           uisa_p2b_{p}_pair_issue_count[31:0], uisa_p2b_{p}_pair_issue_err[31:0],",
        f"           uisa_p2b_{p}_pair_issue_via_bypass[31:0], uisa_p2b_{p}_pair_issue_via_entry[31:0]);",
        f'  $display("UISA_P2PAIR FINAL queue={p} site=bypass count=%0d errors=%0d",',
        f"           uisa_p2b_{p}_pair_bypass_count[31:0], uisa_p2b_{p}_pair_bypass_err[31:0]);",
        f'  $display("UISA_P2PAIR FINAL queue={p} site=entry count=%0d errors=%0d",',
        f"           uisa_p2b_{p}_pair_entry_cnt_sum, uisa_p2b_{p}_pair_entry_err_sum);",
        f'  $display("UISA_P2PAIR FINAL queue={p} site=freeze count=%0d errors=%0d",',
        f"           uisa_p2b_{p}_pair_freeze_cnt_sum, uisa_p2b_{p}_pair_freeze_err_sum);",
        f'  $display("UISA_P2PAIR FINAL queue={p} site=replay count=%0d errors=%0d",',
        f"           uisa_p2b_{p}_pair_replay_count[31:0], uisa_p2b_{p}_pair_replay_err[31:0]);",
        "end",
    ]
    sites.append(Site(
        name=f"{p}.issue_read_and_assert",
        role="iq",
        anchor=[
            "//==========================================================",
            f"//            ALU Issue Queue {idx} Launch Control",
            "//==========================================================",
        ],
        action="before",
        new_lines=wrap_p2b(body, markers, f"{p}.issue_read_and_assert") + [""],
    ))

    # 7. entry instance port connections
    for i in range(n):
        inst = f"{p}_entry{i}"
        sites.append(Site(
            name=f"{p}.entry{i}.create_conn",
            role="iq",
            anchor=[conn("x_create_data", f"{inst}_create_data")],
            action="after",
            new_lines=wrap_p2b([
                conn("x_create_p2b", f"{inst}_create_p2b"),
            ], markers, f"{p}.entry{i}.create_conn"),
        ))
        sites.append(Site(
            name=f"{p}.entry{i}.read_conn",
            role="iq",
            anchor=[conn("x_rdy", f"{inst}_rdy")],
            action="after",
            new_lines=wrap_p2b([
                conn("x_read_p2b", f"{inst}_read_p2b"),
                conn("uisa_p2pair_entry_cnt_o", f"{inst}_uisa_entry_cnt",
                     port_w=38, sig_w=38),
                conn("uisa_p2pair_entry_err_o", f"{inst}_uisa_entry_err",
                     port_w=38, sig_w=38),
                conn("uisa_p2pair_freeze_cnt_o", f"{inst}_uisa_freeze_cnt",
                     port_w=38, sig_w=38),
                conn("uisa_p2pair_freeze_err_o", f"{inst}_uisa_freeze_err",
                     port_w=38, sig_w=38),
            ], markers, f"{p}.entry{i}.read_conn"),
        ))
    return sites


def _aiq_entry_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    p = sp.prefix
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []

    # 1. module port list
    sites.append(Site(
        name=f"{p}.entry.port_list",
        role="entry",
        anchor=["  x_rdy,", "  x_read_data,", "  x_vld,", "  x_vld_with_frz", ");"],
        action="replace",
        new_lines=[],
        replace_with=["  x_rdy,", "  x_read_data,"]
        + wrap_p2b([
            "  x_create_p2b,", "  x_read_p2b,",
            "  uisa_p2pair_entry_cnt_o,",
            "  uisa_p2pair_entry_err_o,",
            "  uisa_p2pair_freeze_cnt_o,",
            "  uisa_p2pair_freeze_err_o,",
        ], markers, f"{p}.entry.port_list")
        + ["  x_vld,", "  x_vld_with_frz", ");"],
    ))

    # 2. input declaration
    sites.append(Site(
        name=f"{p}.entry.inputs",
        role="entry",
        anchor=[f"input   {sp.legacy_range}  x_create_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("input", _rng(wl), "x_create_p2b", 57),
        ], markers, f"{p}.entry.inputs"),
    ))

    # 3. output declarations
    sites.append(Site(
        name=f"{p}.entry.outputs",
        role="entry",
        anchor=[f"output  {sp.legacy_range}  x_read_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("output", _rng(wl), "x_read_p2b", 57),
            decl("output", "[31 :0]", "uisa_p2pair_entry_cnt_o", 57),
            decl("output", "[31 :0]", "uisa_p2pair_entry_err_o", 57),
            decl("output", "[31 :0]", "uisa_p2pair_freeze_cnt_o", 57),
            decl("output", "[31 :0]", "uisa_p2pair_freeze_err_o", 57),
        ], markers, f"{p}.entry.outputs"),
    ))

    # 4. register declarations
    sites.append(Site(
        name=f"{p}.entry.regs",
        role="entry",
        anchor=["reg     [31 :0]  opcode;"],
        action="after",
        new_lines=wrap_p2b([
            decl("reg", _rng(wl), "p2b", 57),
            decl("reg", _rng(wl), f"uisa_p2b_{p}_entry_prev_p2b", 57),
            decl("reg", "", f"uisa_p2b_{p}_entry_prev_en", 57),
            decl("reg", "[31 :0]", f"uisa_p2b_{p}_entry_err", 57),
            decl("reg", "[31 :0]", f"uisa_p2b_{p}_entry_count", 57),
            decl("reg", _rng(wl), f"uisa_p2b_{p}_freeze_prev_p2b", 57),
            decl("reg", "", f"uisa_p2b_{p}_freeze_prev_hold", 57),
            decl("reg", "[31 :0]", f"uisa_p2b_{p}_freeze_err", 57),
            decl("reg", "[31 :0]", f"uisa_p2b_{p}_freeze_count", 57),
        ], markers, f"{p}.entry.regs"),
    ))

    # 5. staging register always block
    staging_body = [
        f"// {sp.pass_label}: sibling {w}-bit payload register with identical create_clk /",
        "// x_create_dp_en qualification as opcode; flush clears valid only (data holds).",
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    p2b[{wl}:0]       <= {w}'b0;",
        "  else if(x_create_dp_en)",
        f"    p2b[{wl}:0]       <= x_create_p2b[{wl}:0];",
        "  else",
        f"    p2b[{wl}:0]       <= p2b[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name=f"{p}.entry.staging",
        role="entry",
        anchor=["//rename for read output"],
        action="before",
        new_lines=wrap_p2b(staging_body, markers, f"{p}.entry.staging") + [""],
    ))

    # 6. read assign + pairing assertions
    hold_cond = (
        "frz && !x_create_en && !x_create_dp_en && (!x_frz_clr || x_issue_en)"
        if sp.freeze_issue_over_clr else
        "frz && !x_create_en && !x_create_dp_en && !x_frz_clr"
    )
    body = [
        f"assign x_read_p2b[{wl}:0] = p2b[{wl}:0];",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} site=entry",
        "//  payload captured on exactly the opcode x_create_dp_en enable",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2b_{p}_entry_prev_en     <= 1'b0;",
        f"    uisa_p2b_{p}_entry_prev_p2b    <= {w}'b0;",
        f"    uisa_p2b_{p}_entry_err[31:0]   <= 32'b0;",
        f"    uisa_p2b_{p}_entry_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2b_{p}_entry_prev_en",
        f"       && (p2b[{wl}:0] !== uisa_p2b_{p}_entry_prev_p2b[{wl}:0])) begin",
        f"      uisa_p2b_{p}_entry_err[31:0] <= uisa_p2b_{p}_entry_err[31:0] + 32'b1;",
        f"      if(uisa_p2b_{p}_entry_err[31:0] < 32'd64)",
        f'        $display("UISA_P2PAIR VIOLATION queue={p} site=entry errors=%0d got=%h exp=%h",',
        f"                 uisa_p2b_{p}_entry_err[31:0], p2b[{wl}:0],",
        f"                 uisa_p2b_{p}_entry_prev_p2b[{wl}:0]);",
        "    end",
        "    else",
        f"      uisa_p2b_{p}_entry_err[31:0] <= uisa_p2b_{p}_entry_err[31:0];",
        f"    uisa_p2b_{p}_entry_prev_en  <= x_create_dp_en;",
        f"    uisa_p2b_{p}_entry_prev_p2b <= x_create_p2b[{wl}:0];",
        "    if(x_create_dp_en)",
        f"      uisa_p2b_{p}_entry_count[31:0] <= uisa_p2b_{p}_entry_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2b_{p}_entry_count[31:0] <= uisa_p2b_{p}_entry_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} site=freeze",
        "//  read payload stable while frozen (no create / frz_clr)",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2b_{p}_freeze_prev_hold <= 1'b0;",
        f"    uisa_p2b_{p}_freeze_prev_p2b  <= {w}'b0;",
        f"    uisa_p2b_{p}_freeze_err[31:0] <= 32'b0;",
        f"    uisa_p2b_{p}_freeze_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2b_{p}_freeze_prev_hold",
        f"       && (p2b[{wl}:0] !== uisa_p2b_{p}_freeze_prev_p2b[{wl}:0])) begin",
        f"      uisa_p2b_{p}_freeze_err[31:0] <= uisa_p2b_{p}_freeze_err[31:0] + 32'b1;",
        f"      if(uisa_p2b_{p}_freeze_err[31:0] < 32'd64)",
        f'        $display("UISA_P2PAIR VIOLATION queue={p} site=freeze errors=%0d got=%h exp=%h",',
        f"                 uisa_p2b_{p}_freeze_err[31:0], p2b[{wl}:0],",
        f"                 uisa_p2b_{p}_freeze_prev_p2b[{wl}:0]);",
        "    end",
        "    else",
        f"      uisa_p2b_{p}_freeze_err[31:0] <= uisa_p2b_{p}_freeze_err[31:0];",
        f"    uisa_p2b_{p}_freeze_prev_hold <= {hold_cond};",
        f"    uisa_p2b_{p}_freeze_prev_p2b  <= x_read_p2b[{wl}:0];",
        "    if(frz && !x_create_en && !x_create_dp_en)",
        f"      uisa_p2b_{p}_freeze_count[31:0] <= uisa_p2b_{p}_freeze_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2b_{p}_freeze_count[31:0] <= uisa_p2b_{p}_freeze_count[31:0];",
        "  end",
        "end",
        "",
        f"assign uisa_p2pair_entry_cnt_o[31:0]  = uisa_p2b_{p}_entry_count[31:0];",
        f"assign uisa_p2pair_entry_err_o[31:0]  = uisa_p2b_{p}_entry_err[31:0];",
        f"assign uisa_p2pair_freeze_cnt_o[31:0] = uisa_p2b_{p}_freeze_count[31:0];",
        f"assign uisa_p2pair_freeze_err_o[31:0] = uisa_p2b_{p}_freeze_err[31:0];",
    ]
    sites.append(Site(
        name=f"{p}.entry.read_and_pair",
        role="entry",
        anchor=[f"assign x_read_data[AIQ{sp.queue_index}_LCH_PREG]                 = lch_preg;"],
        action="after",
        new_lines=wrap_p2b(body, markers, f"{p}.entry.read_and_pair"),
    ))
    return sites


def _pipe_entry_p2b_sites(markers: bool = True) -> list[Site]:
    w = 84
    wl = 83
    sites: list[Site] = []
    sites.append(Site(
        name="pipe_entry.p2b.port_list",
        role="pipe_entry",
        anchor=["  x_read_data", ");"],
        action="replace",
        new_lines=[],
        replace_with=wrap_p2b([
            "  x_create_p2b,",
            "  x_read_p2b,",
        ], markers, "pipe_entry.p2b.port_list")
        + ["  x_read_data", ");"],
    ))
    sites.append(Site(
        name="pipe_entry.p2b.ports",
        role="pipe_entry",
        anchor=["output  [270:0]  x_read_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("input", _rng(wl), "x_create_p2b", 57),
            decl("output", _rng(wl), "x_read_p2b", 57),
        ], markers, "pipe_entry.p2b.ports"),
    ))
    sites.append(Site(
        name="pipe_entry.p2b.reg",
        role="pipe_entry",
        anchor=["reg     [31 :0]  entry_opcode;"],
        action="after",
        new_lines=wrap_p2b([
            decl("reg", _rng(wl), "entry_p2b", 57),
        ], markers, "pipe_entry.p2b.reg"),
    ))
    staging = [
        "// Pass 2b B1: shared 84-bit P2BX payload staging sibling (identical",
        "// create_clk / x_create_dp_en qualification as entry_opcode).",
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    entry_p2b[{wl}:0]              <= {w}'b0;",
        "  else if(x_create_dp_en)",
        f"    entry_p2b[{wl}:0]              <= x_create_p2b[{wl}:0];",
        "  else",
        f"    entry_p2b[{wl}:0]              <= entry_p2b[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name="pipe_entry.p2b.staging",
        role="pipe_entry",
        anchor=["//rename for read output"],
        action="before",
        new_lines=wrap_p2b(staging, markers, "pipe_entry.p2b.staging") + [""],
    ))
    sites.append(Site(
        name="pipe_entry.p2b.read_assign",
        role="pipe_entry",
        anchor=["assign x_read_data[IS_LCH_PREG]                       = entry_lch_preg;"],
        action="after",
        new_lines=wrap_p2b([
            f"assign x_read_p2b[{wl}:0]                               = entry_p2b[{wl}:0];",
        ], markers, "pipe_entry.p2b.read_assign"),
    ))
    return sites


def _dp_p2b_common_sites(markers: bool = True) -> list[Site]:
    w = 84
    wl = 83
    sites: list[Site] = []
    sites.append(Site(
        name="dp.p2b.port_list",
        role="dp",
        anchor=["  viq1_viq_create0_entry,"],
        action="before",
        new_lines=wrap_p2b([
            f"  dp_ir_inst{i}_p2b," for i in range(4)
        ], markers, "dp.p2b.port_list"),
    ))
    sites.append(Site(
        name="dp.p2b.inputs",
        role="dp",
        anchor=["input   [270:0]  dp_ir_inst3_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("input", _rng(wl), f"dp_ir_inst{i}_p2b", 57) for i in range(4)
        ], markers, "dp.p2b.inputs"),
    ))
    body: list[str] = []
    for i in range(4):
        body.append(decl("reg", _rng(wl), f"is_inst{i}_create_p2b", 57))
    for i in range(4):
        body.append(decl("wire", _rng(wl), f"is_inst{i}_read_p2b", 57))
    sites.append(Site(
        name="dp.p2b.decls",
        role="dp",
        anchor=["reg     [4  :0]  is_biq_create1_pid;"],
        action="after",
        new_lines=wrap_p2b(body, markers, "dp.p2b.decls"),
    ))
    shift_body = [
        "// Pass 2b B1: shared 84-bit P2BX payload shift muxes (identical sel to legacy)",
    ]
    # inst0
    shift_body += [
        f"always @( dp_ir_inst0_p2b[{wl}:0]",
        f"       or is_inst2_read_p2b[{wl}:0]",
        "       or ctrl_xx_is_inst0_sel[1:0])",
        "begin",
        "  case(ctrl_xx_is_inst0_sel[1:0])",
        f"    2'b01  : is_inst0_create_p2b[{wl}:0] = is_inst2_read_p2b[{wl}:0];",
        f"    2'b10  : is_inst0_create_p2b[{wl}:0] = dp_ir_inst0_p2b[{wl}:0];",
        f"    default: is_inst0_create_p2b[{wl}:0] = {{{w}{{1'bx}}}};",
        "  endcase",
        "end",
    ]
    for inst in (1, 2, 3):
        if inst == 1:
            dip = (0, 1)
            src_inst3 = True
        elif inst == 2:
            dip = (0, 1, 2)
            src_inst3 = False
        else:
            dip = (1, 2, 3)
            src_inst3 = False
        sens = [f"       or dp_ir_inst{i}_p2b[{wl}:0]" for i in dip]
        if src_inst3:
            sens.append(f"       or is_inst3_read_p2b[{wl}:0]")
        sens.append("       or ctrl_xx_is_inst_sel[2:0])")
        shift_body.append(f"always @( dp_ir_inst{dip[0]}_p2b[{wl}:0]")
        shift_body += sens[1:] + [
            "begin",
            "  case(ctrl_xx_is_inst_sel[2:0])",
        ]
        if inst == 1:
            shift_body += [
                f"    3'b001 : is_inst1_create_p2b[{wl}:0] = is_inst3_read_p2b[{wl}:0];",
                f"    3'b010 : is_inst1_create_p2b[{wl}:0] = dp_ir_inst0_p2b[{wl}:0];",
                f"    3'b100 : is_inst1_create_p2b[{wl}:0] = dp_ir_inst1_p2b[{wl}:0];",
            ]
        elif inst == 2:
            shift_body += [
                f"    3'b001 : is_inst2_create_p2b[{wl}:0] = dp_ir_inst0_p2b[{wl}:0];",
                f"    3'b010 : is_inst2_create_p2b[{wl}:0] = dp_ir_inst1_p2b[{wl}:0];",
                f"    3'b100 : is_inst2_create_p2b[{wl}:0] = dp_ir_inst2_p2b[{wl}:0];",
            ]
        else:
            shift_body += [
                f"    3'b001 : is_inst3_create_p2b[{wl}:0] = dp_ir_inst1_p2b[{wl}:0];",
                f"    3'b010 : is_inst3_create_p2b[{wl}:0] = dp_ir_inst2_p2b[{wl}:0];",
                f"    3'b100 : is_inst3_create_p2b[{wl}:0] = dp_ir_inst3_p2b[{wl}:0];",
            ]
        shift_body += [
            f"    default: is_inst{inst}_create_p2b[{wl}:0] = {{{w}{{1'bx}}}};",
            "  endcase",
            "end",
        ]
    sites.append(Site(
        name="dp.p2b.shift_muxes",
        role="dp",
        anchor=[
            "//----------------------------------------------------------",
            "//            pipeline entry registers instance",
        ],
        action="before",
        new_lines=wrap_p2b(shift_body, markers, "dp.p2b.shift_muxes") + [""],
    ))
    for i in range(4):
        sites.append(Site(
            name=f"dp.p2b.pipe_entry{i}.conns",
            role="dp",
            anchor=[conn("x_entry_vld", f"is_inst{i}_entry_vld")],
            action="after",
            new_lines=wrap_p2b([
                conn("x_create_p2b", f"is_inst{i}_create_p2b"),
                conn("x_read_p2b", f"is_inst{i}_read_p2b"),
            ], markers, f"dp.p2b.pipe_entry{i}.conns"),
        ))
    return sites


def _dp_aiq_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    p = sp.prefix
    idx = sp.queue_index
    w = sp.width
    wl = sp.width_last
    wmacro = f"AIQ{idx}_WIDTH"
    sites: list[Site] = []
    sites.append(Site(
        name=f"dp.{p}.port_list",
        role="dp",
        anchor=["  viq1_viq_create0_entry,"],
        action="before",
        new_lines=wrap_p2b([
            f"  dp_{p}_bypass_p2b,",
            f"  dp_{p}_create0_p2b,",
            f"  dp_{p}_create1_p2b,",
        ], markers, f"dp.{p}.port_list"),
    ))
    sites.append(Site(
        name=f"dp.{p}.outputs",
        role="dp",
        anchor=["output  [81 :0]  dp_biq_create1_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("output", _rng(wl), f"dp_{p}_bypass_p2b", 57),
            decl("output", _rng(wl), f"dp_{p}_create0_p2b", 57),
            decl("output", _rng(wl), f"dp_{p}_create1_p2b", 57),
        ], markers, f"dp.{p}.outputs"),
    ))
    decl_body = [
        decl("reg", _rng(wl), f"is_{p}_create0_p2b", 57),
        decl("reg", _rng(wl), f"is_{p}_create1_p2b", 57),
        decl("wire", _rng(wl), f"uisa_p2b_{p}_ismux_exp0", 57),
        decl("wire", _rng(wl), f"uisa_p2b_{p}_ismux_exp1", 57),
        decl("wire", "", f"uisa_p2b_{p}_ismux_clr", 57),
        decl("wire", "", f"uisa_p2b_{p}_ismux_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2b_{p}_pair_ismux_err", 57),
    ]
    sites.append(Site(
        name=f"dp.{p}.decls",
        role="dp",
        anchor=["reg     [4  :0]  is_biq_create1_pid;"],
        action="after",
        new_lines=wrap_p2b(decl_body, markers, f"dp.{p}.decls"),
    ))
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: sibling {w}-bit payload through the 4->2 {p.upper()}",
        "//  create selection mux (same ctrl_dp_is_dis_aiq create sel),",
        "//  plus create0/create1 gated outputs and bypass payload.",
        "//----------------------------------------------------------",
    ]
    for sel_idx, target in ((0, f"is_{p}_create0_p2b"), (1, f"is_{p}_create1_p2b")):
        body += [
            "always @( is_inst0_read_p2b[83:0]",
            "       or is_inst1_read_p2b[83:0]",
            "       or is_inst2_read_p2b[83:0]",
            "       or is_inst3_read_p2b[83:0]",
            f"       or ctrl_dp_is_dis_{p}_create{sel_idx}_sel[1:0])",
            "begin",
            f"  case(ctrl_dp_is_dis_{p}_create{sel_idx}_sel[1:0])",
        ]
        for i in range(4):
            body.append(
                f"    2'd{i}: {target}[83:0] = is_inst{i}_read_p2b[83:0];"
            )
        body += [
            f"    default: {target}[83:0] = {{84{{1'bx}}}};",
            "  endcase",
            "end",
        ]
    body += [
        "",
        f"assign dp_{p}_create0_p2b[83:0] = {{84{{ctrl_{p}_create0_gateclk_en}}}}",
        f"                                   & is_{p}_create0_p2b[83:0];",
        f"assign dp_{p}_create1_p2b[83:0] = {{84{{ctrl_{p}_create1_gateclk_en}}}}",
        f"                                   & is_{p}_create1_p2b[83:0];",
        f"assign dp_{p}_bypass_p2b[83:0]  = is_{p}_create0_p2b[83:0];",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} site=is_mux",
        "//  payload source slot == legacy create0/1 selection slot",
        "//----------------------------------------------------------",
        f"assign uisa_p2b_{p}_ismux_exp0[83:0] =",
        f"        (ctrl_dp_is_dis_{p}_create0_sel[1:0] == 2'd0) ? is_inst0_read_p2b[83:0] :",
        f"        (ctrl_dp_is_dis_{p}_create0_sel[1:0] == 2'd1) ? is_inst1_read_p2b[83:0] :",
        f"        (ctrl_dp_is_dis_{p}_create0_sel[1:0] == 2'd2) ? is_inst2_read_p2b[83:0] :",
        "                                                        is_inst3_read_p2b[83:0];",
        f"assign uisa_p2b_{p}_ismux_exp1[83:0] =",
        f"        (ctrl_dp_is_dis_{p}_create1_sel[1:0] == 2'd0) ? is_inst0_read_p2b[83:0] :",
        f"        (ctrl_dp_is_dis_{p}_create1_sel[1:0] == 2'd1) ? is_inst1_read_p2b[83:0] :",
        f"        (ctrl_dp_is_dis_{p}_create1_sel[1:0] == 2'd2) ? is_inst2_read_p2b[83:0] :",
        "                                                        is_inst3_read_p2b[83:0];",
        f"assign uisa_p2b_{p}_ismux_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        f"assign uisa_p2b_{p}_ismux_bad = !uisa_p2b_{p}_ismux_clr && (",
        f"        (ctrl_{p}_create0_dp_en && (is_{p}_create0_p2b[83:0] !== uisa_p2b_{p}_ismux_exp0[83:0]))",
        f"     || (ctrl_{p}_create1_dp_en && (is_{p}_create1_p2b[83:0] !== uisa_p2b_{p}_ismux_exp1[83:0])));",
        "",
        f"reg [31:0] uisa_p2b_{p}_pair_ismux_count;",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2b_{p}_pair_ismux_err[31:0]   <= 32'b0;",
        f"    uisa_p2b_{p}_pair_ismux_count[31:0] <= 32'b0;",
        "  end",
        f"  else if(uisa_p2b_{p}_ismux_bad) begin",
        f"    uisa_p2b_{p}_pair_ismux_err[31:0] <= uisa_p2b_{p}_pair_ismux_err[31:0] + 32'b1;",
        f"    if(uisa_p2b_{p}_pair_ismux_err[31:0] < 32'd64)",
        f'      $display("UISA_P2PAIR VIOLATION queue={p} site=is_mux errors=%0d sel0=%0d sel1=%0d",',
        f"               uisa_p2b_{p}_pair_ismux_err[31:0],",
        f"               ctrl_dp_is_dis_{p}_create0_sel[1:0],",
        f"               ctrl_dp_is_dis_{p}_create1_sel[1:0]);",
        "  end",
        "  else",
        f"    uisa_p2b_{p}_pair_ismux_err[31:0] <= uisa_p2b_{p}_pair_ismux_err[31:0];",
        f"  if(!uisa_p2b_{p}_ismux_clr && (ctrl_{p}_create0_dp_en || ctrl_{p}_create1_dp_en))",
        f"    uisa_p2b_{p}_pair_ismux_count[31:0] <= uisa_p2b_{p}_pair_ismux_count[31:0] + 32'b1;",
        "end",
        "",
        "final begin",
        f'  $display("UISA_P2PAIR FINAL queue={p} site=is_mux count=%0d errors=%0d",',
        f"           uisa_p2b_{p}_pair_ismux_count[31:0], uisa_p2b_{p}_pair_ismux_err[31:0]);",
        "end",
    ]
    sites.append(Site(
        name=f"dp.{p}.create_mux",
        role="dp",
        anchor=[
            "//----------------------------------------------------------",
            f"//                Reorganize for AIQ{idx} create",
            "//----------------------------------------------------------",
            "//operand mux for iq create",
            f"assign dp_{p}_create0_data[{wmacro}-1:0] = {{{wmacro}{{ctrl_{p}_create0_gateclk_en}}}}",
        ],
        action="before",
        new_lines=wrap_p2b(body, markers, f"dp.{p}.create_mux") + [""],
    ))
    return sites


def _rf_dp_aiq_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    p = sp.prefix
    idx = sp.queue_index
    w = sp.width
    wl = sp.width_last
    wmacro = f"AIQ{idx}_WIDTH"
    leg = sp.legacy_range
    map_mod = f"ct_idu_uop_p{idx}map"
    det_mod = f"ct_idu_uop_p{idx}det"
    map_inst = f"x_ct_idu_uop_p{idx}map"
    det_inst = f"x_ct_idu_uop_p{idx}det"
    sites: list[Site] = []
    # 1. module port list
    sites.append(Site(
        name=f"rf_dp.{p}.port_list",
        role="rf_dp",
        anchor=["  viq1_xx_issue_en", ");"],
        action="replace",
        new_lines=[],
        replace_with=wrap_p2b([
            f"  {p}_dp_issue_read_p2b,",
            f"  ctrl_rf_pipe{idx}_inst_vld,",
        ], markers, f"rf_dp.{p}.port_list") + ["  viq1_xx_issue_en", ");"],
    ))
    # 2. input declarations
    sites.append(Site(
        name=f"rf_dp.{p}.inputs",
        role="rf_dp",
        anchor=[f"input   {leg}  {p}_dp_issue_read_data;"],
        action="after",
        new_lines=wrap_p2b([
            decl("input", _rng(wl), f"{p}_dp_issue_read_p2b", 56),
            decl("input", "", f"ctrl_rf_pipe{idx}_inst_vld", 56),
        ], markers, f"rf_dp.{p}.inputs"),
    ))
    # 3. reg/wire declarations
    eu_w = "[3 :0]" if idx == 0 else "[1 :0]"
    eu_e = "[3:0]" if idx == 0 else "[1:0]"
    decl_body = [
        decl("reg", _rng(wl), f"rf_pipe{idx}_p2b", 56),
        decl("wire", "", f"uisa_p2b_{p}_flush", 56),
        decl("wire", eu_w, f"uisa_p2b_{p}_uop_eu_sel", 56),
        decl("wire", "[4 :0]", f"uisa_p2b_{p}_uop_func", 56),
        decl("wire", "[5 :0]", f"uisa_p2b_{p}_uop_imm", 56),
    ]
    if idx == 1:
        decl_body.append(decl("wire", "[7 :0]", f"uisa_p2b_{p}_uop_mult_func", 56))
    decl_body += [
        decl("wire", "[20 :0]", f"uisa_p2b_{p}_uop_sel", 56),
        decl("wire", "[63 :0]", f"uisa_p2b_{p}_uop_src1_imm", 56),
        decl("wire", "", f"uisa_p2b_{p}_type_viol", 56),
        decl("wire", eu_w, f"uisa_p2b_{p}_final_eu_sel", 56),
        decl("wire", "[4 :0]", f"uisa_p2b_{p}_final_func", 56),
        decl("wire", "[5 :0]", f"uisa_p2b_{p}_final_imm", 56),
    ]
    if idx == 1:
        decl_body.append(decl("wire", "[7 :0]", f"uisa_p2b_{p}_final_mult_func", 56))
    decl_body += [
        decl("wire", "[20 :0]", f"uisa_p2b_{p}_final_sel", 56),
        decl("wire", "[63 :0]", f"uisa_p2b_{p}_final_src1_imm", 56),
        decl("wire", "[31 :0]", f"uisa_p2b_{p}_det_error_count", 56),
        decl("wire", "[31 :0]", f"uisa_p2b_{p}_det_compare_count", 56),
    ]
    sites.append(Site(
        name=f"rf_dp.{p}.decls",
        role="rf_dp",
        anchor=[f"reg     {leg}  rf_pipe{idx}_data;"],
        action="after",
        new_lines=wrap_p2b(decl_body, markers, f"rf_dp.{p}.decls"),
    ))
    # 4. staging register always block
    staging = [
        f"// {sp.pass_label}: sibling {w}-bit payload register with identical rf_pipe{idx}_clk /",
        f"// {p}_xx_issue_en qualification as rf_pipe{idx}_data; flush clears valid only.",
        f"always @(posedge rf_pipe{idx}_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    rf_pipe{idx}_p2b[{wl}:0]            <= {w}'b0;",
        f"  else if({p}_xx_issue_en)",
        f"    rf_pipe{idx}_p2b[{wl}:0]            <= {p}_dp_issue_read_p2b[{wl}:0];",
        "  else",
        f"    rf_pipe{idx}_p2b[{wl}:0]            <= rf_pipe{idx}_p2b[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name=f"rf_dp.{p}.staging",
        role="rf_dp",
        anchor=[
            f"    rf_pipe{idx}_dst_preg_dup4[6:0]   <= rf_pipe{idx}_dst_preg_dup4[6:0];",
            "  end",
            "end",
            "",
            "//----------------------------------------------------------",
            "//                Source Pipeline Registers",
        ],
        action="replace",
        new_lines=[],
        replace_with=[
            f"    rf_pipe{idx}_dst_preg_dup4[6:0]   <= rf_pipe{idx}_dst_preg_dup4[6:0];",
            "  end",
            "end",
            "",
        ] + wrap_p2b(staging, markers, f"rf_dp.{p}.staging") + [
            "",
            "//----------------------------------------------------------",
            "//                Source Pipeline Registers",
        ],
    ))
    # 5. RF boundary mapper/mux/detector + eu_sel wrap
    legacy_eu = f"assign dp_ctrl_rf_pipe{idx}_eu_sel{eu_e} = pipe{idx}_decd_eu_sel{eu_e};"
    body: list[str] = [
        "//==========================================================",
        f"//  {sp.pass_label}: pipe{idx} P2BX payload mapper / mux / detector",
        "//==========================================================",
        f"assign uisa_p2b_{p}_flush = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "",
        f"{map_mod}  {map_inst} (",
        f"  .p2bx            (rf_pipe{idx}_p2b[{wl}:0]           ),",
    ]
    if idx == 0:
        body.append(f"  .expt_vld        (pipe0_decd_expt_vld                ),")
    body += [
        f"  .eu_sel          (uisa_p2b_{p}_uop_eu_sel{eu_e}         ),",
        f"  .func            (uisa_p2b_{p}_uop_func[4:0]          ),",
        f"  .imm             (uisa_p2b_{p}_uop_imm[5:0]           ),",
    ]
    if idx == 1:
        body.append(f"  .mult_func       (uisa_p2b_{p}_uop_mult_func[7:0]    ),")
    body += [
        f"  .sel             (uisa_p2b_{p}_uop_sel[20:0]          ),",
        f"  .src1_imm        (uisa_p2b_{p}_uop_src1_imm[63:0]     ),",
        f"  .type_viol       (uisa_p2b_{p}_type_viol              )",
        ");",
        "",
        "`ifdef UISA_P2B_SWITCH",
        f"assign uisa_p2b_{p}_final_eu_sel{eu_e} = uisa_p2b_{p}_uop_eu_sel{eu_e};",
        f"assign uisa_p2b_{p}_final_func[4:0]      = uisa_p2b_{p}_uop_func[4:0];",
        f"assign uisa_p2b_{p}_final_imm[5:0]       = uisa_p2b_{p}_uop_imm[5:0];",
    ]
    if idx == 1:
        body.append(f"assign uisa_p2b_{p}_final_mult_func[7:0] = uisa_p2b_{p}_uop_mult_func[7:0];")
    body += [
        f"assign uisa_p2b_{p}_final_sel[20:0]      = uisa_p2b_{p}_uop_sel[20:0];",
        f"assign uisa_p2b_{p}_final_src1_imm[63:0] = uisa_p2b_{p}_uop_src1_imm[63:0];",
        "`else",
        f"assign uisa_p2b_{p}_final_eu_sel{eu_e} = pipe{idx}_decd_eu_sel{eu_e};",
        f"assign uisa_p2b_{p}_final_func[4:0]      = pipe{idx}_decd_func[4:0];",
        f"assign uisa_p2b_{p}_final_imm[5:0]       = pipe{idx}_decd_imm[5:0];",
    ]
    if idx == 1:
        body.append(f"assign uisa_p2b_{p}_final_mult_func[7:0] = pipe{idx}_decd_mult_func[7:0];")
    body += [
        f"assign uisa_p2b_{p}_final_sel[20:0]      = pipe{idx}_decd_sel[20:0];",
        f"assign uisa_p2b_{p}_final_src1_imm[63:0] = pipe{idx}_decd_src1_imm[63:0];",
        "`endif",
        "",
        f"{det_mod}  {det_inst} (",
        "  .clk            (forever_cpuclk                       ),",
        "  .cpurst_b       (cpurst_b                             ),",
        f"  .flush          (uisa_p2b_{p}_flush                   ),",
        f"  .issue_vld      (ctrl_rf_pipe{idx}_inst_vld           ),",
        f"  .src1_vld       (rf_pipe{idx}_data[AIQ{idx}_SRC1_VLD]          ),",
        f"  .dst_vld        (rf_pipe{idx}_data[AIQ{idx}_DST_VLD]           ),",
    ]
    if idx == 0:
        body.append("  .expt_vld       (pipe0_decd_expt_vld                  ),")
    body += [
        f"  .legacy_eu_sel  (pipe{idx}_decd_eu_sel{eu_e}          ),",
        f"  .legacy_func    (pipe{idx}_decd_func[4:0]             ),",
        f"  .legacy_imm     (pipe{idx}_decd_imm[5:0]              ),",
    ]
    if idx == 1:
        body.append(f"  .legacy_mult_func(pipe1_decd_mult_func[7:0]          ),")
    body += [
        f"  .legacy_sel     (pipe{idx}_decd_sel[20:0]             ),",
        f"  .legacy_src1_imm(pipe{idx}_decd_src1_imm[63:0]        ),",
        f"  .uop_eu_sel     (uisa_p2b_{p}_uop_eu_sel{eu_e}         ),",
        f"  .uop_func       (uisa_p2b_{p}_uop_func[4:0]           ),",
        f"  .uop_imm        (uisa_p2b_{p}_uop_imm[5:0]            ),",
    ]
    if idx == 1:
        body.append(f"  .uop_mult_func  (uisa_p2b_{p}_uop_mult_func[7:0]     ),")
    body += [
        f"  .uop_sel        (uisa_p2b_{p}_uop_sel[20:0]           ),",
        f"  .uop_src1_imm   (uisa_p2b_{p}_uop_src1_imm[63:0]      ),",
        f"  .final_eu_sel   (uisa_p2b_{p}_final_eu_sel{eu_e}       ),",
        f"  .final_func     (uisa_p2b_{p}_final_func[4:0]         ),",
        f"  .final_imm      (uisa_p2b_{p}_final_imm[5:0]          ),",
    ]
    if idx == 1:
        body.append(f"  .final_mult_func(uisa_p2b_{p}_final_mult_func[7:0]   ),")
    body += [
        f"  .final_sel      (uisa_p2b_{p}_final_sel[20:0]         ),",
        f"  .final_src1_imm (uisa_p2b_{p}_final_src1_imm[63:0]    ),",
        f"  .type_viol      (uisa_p2b_{p}_type_viol               ),",
        f"  .error_count    (uisa_p2b_{p}_det_error_count[31:0]   ),",
        f"  .compare_count  (uisa_p2b_{p}_det_compare_count[31:0] )",
        ");",
        "",
        f"wire _uisa_p2b_rf_{p}_unused_ok = &{{1'b0, uisa_p2b_{p}_det_error_count,",
        f"                                  uisa_p2b_{p}_det_compare_count}};",
        "",
        f"assign dp_ctrl_rf_pipe{idx}_eu_sel{eu_e} = uisa_p2b_{p}_final_eu_sel{eu_e};",
    ]
    sites.append(Site(
        name=f"rf_dp.{p}.boundary",
        role="rf_dp",
        anchor=[legacy_eu],
        action="replace",
        new_lines=[],
        replace_with=_ifdef_else_block(
            body,
            [legacy_eu],
            markers,
            f"rf_dp.{p}.boundary",
        ),
    ))
    # 6. source operand 1 legacy decoder dependency wrap + sensitivity
    src1_line = f"    rf_pipe{idx}_src1_data[63:0] = pipe{idx}_decd_src1_imm[63:0];"
    new_src1 = f"    rf_pipe{idx}_src1_data[63:0] = uisa_p2b_{p}_final_src1_imm[63:0];"
    sites.append(Site(
        name=f"rf_dp.{p}.src1_mux",
        role="rf_dp",
        anchor=[src1_line],
        action="replace",
        new_lines=[],
        replace_with=_ifdef_else_block([new_src1], [src1_line], markers,
                                       f"rf_dp.{p}.src1_mux"),
    ))
    sens_anchor = f"       or pipe{idx}_decd_src1_imm[63:0]"
    if markers:
        sens_block = [
            "`ifdef UISA_P2B",
            "// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
            f"site=rf_dp.{p}.src1_sens",
            f"       or uisa_p2b_{p}_final_src1_imm[63:0]",
            f"// END-DO-NOT-EDIT site=rf_dp.{p}.src1_sens",
            "`endif",
        ]
    else:
        sens_block = ["`ifdef UISA_P2B", f"       or uisa_p2b_{p}_final_src1_imm[63:0]", "`endif"]
    sites.append(Site(
        name=f"rf_dp.{p}.src1_sens",
        role="rf_dp",
        anchor=[sens_anchor],
        action="after",
        new_lines=sens_block,
    ))
    # 7. wrap downstream output assigns
    def wrap_assign(site_suffix: str, legacy_line: str, new_line: str):
        sites.append(Site(
            name=f"rf_dp.{p}.{site_suffix}",
            role="rf_dp",
            anchor=[legacy_line],
            action="replace",
            new_lines=[],
            replace_with=_ifdef_else_block([new_line], [legacy_line], markers,
                                           f"rf_dp.{p}.{site_suffix}"),
        ))

    wrap_assign("func",
                 f"assign idu_iu_rf_pipe{idx}_func[4:0]             = pipe{idx}_decd_func[4:0];",
                 f"assign idu_iu_rf_pipe{idx}_func[4:0]             = uisa_p2b_{p}_final_func[4:0];")
    wrap_assign("imm",
                 f"assign idu_iu_rf_pipe{idx}_imm[5:0]              = pipe{idx}_decd_imm[5:0];",
                 f"assign idu_iu_rf_pipe{idx}_imm[5:0]              = uisa_p2b_{p}_final_imm[5:0];")
    wrap_assign("rslt_sel",
                 f"assign idu_iu_rf_pipe{idx}_rslt_sel[ALU_SEL-1:0] = pipe{idx}_decd_sel[ALU_SEL-1:0];",
                 f"assign idu_iu_rf_pipe{idx}_rslt_sel[ALU_SEL-1:0] = uisa_p2b_{p}_final_sel[ALU_SEL-1:0];")
    if idx == 1:
        wrap_assign("mult_func",
                     f"assign idu_iu_rf_pipe1_mult_func[7:0]        = pipe1_decd_mult_func[7:0];",
                     f"assign idu_iu_rf_pipe1_mult_func[7:0]        = uisa_p2b_{p}_final_mult_func[7:0];")
    else:
        wrap_assign("special_imm",
                     f"assign idu_iu_rf_pipe0_special_imm[19:0]     = pipe0_decd_src1_imm[19:0];",
                     f"assign idu_iu_rf_pipe0_special_imm[19:0]     = uisa_p2b_{p}_final_src1_imm[19:0];")
        wrap_assign("cp0_func",
                     f"assign idu_cp0_rf_func[4:0]                  = pipe0_decd_func[4:0];",
                     f"assign idu_cp0_rf_func[4:0]                  = uisa_p2b_{p}_final_func[4:0];")
    return sites



# ---------------------------------------------------------------------------
# Pass 2c LSIQ full transport generation (all nine capabilities)
# ---------------------------------------------------------------------------

def _lsiq_scoped(port: IssuePortSpec, suffix: str) -> str:
    return f"uisa_p2c_lsiq_{suffix}_{port.key}"


def _frange(width: int) -> str:
    return "" if width == 1 else f"[{width - 1}:0]"


def _with_range(name: str, width: int) -> str:
    return f"{name}{_frange(width)}"


_LSIQ_ENTRY_CNT_PORTS = (
    "uisa_p2c_lsiq_entry_cnt_o",
    "uisa_p2c_lsiq_entry_err_o",
    "uisa_p2c_lsiq_freeze_cnt_o",
    "uisa_p2c_lsiq_freeze_err_o",
    "uisa_p2c_lsiq_stable_cnt_o",
    "uisa_p2c_lsiq_stable_err_o",
)


def _lsiq_entry_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_is_lsiq_entry.v: 84-bit sibling payload write/read, lsu_frz_clr
    export, create/stability/freeze pairing assertions."""
    assert sp.key == "lsiq"
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []

    ports_block = ["  x_create_p2c,", "  x_read_p2c,", "  x_lsu_frz_clr,"]
    ports_block += [f"  {n}," for n in _LSIQ_ENTRY_CNT_PORTS]
    sites.append(Site(
        name="lsiq.entry.port_list",
        role="entry",
        anchor=["  x_rdy,", "  x_rdy_clr,", "  x_read_data,"],
        action="replace",
        new_lines=[],
        replace_with=["  x_rdy,", "  x_rdy_clr,", "  x_read_data,"]
        + wrap_p2c(ports_block, markers, "lsiq.entry.port_list"),
    ))

    sites.append(Site(
        name="lsiq.entry.inputs",
        role="entry",
        anchor=["input   [162:0]  x_create_data;"],
        action="after",
        new_lines=wrap_p2c([
            decl("input", _rng(wl), "x_create_p2c", 57),
        ], markers, "lsiq.entry.inputs"),
    ))

    out_body = [
        decl("output", _rng(wl), "x_read_p2c", 57),
        decl("output", "", "x_lsu_frz_clr", 57),
    ]
    out_body += [decl("output", "[31 :0]", n, 57)
                 for n in _LSIQ_ENTRY_CNT_PORTS]
    sites.append(Site(
        name="lsiq.entry.outputs",
        role="entry",
        anchor=["output  [162:0]  x_read_data;"],
        action="after",
        new_lines=wrap_p2c(out_body, markers, "lsiq.entry.outputs"),
    ))

    reg_body = [
        decl("reg", _rng(wl), "p2c", 57),
        decl("reg", _rng(wl), "uisa_p2c_lsiq_entry_prev_p2c", 57),
        decl("reg", "", "uisa_p2c_lsiq_entry_prev_en", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_entry_err", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_entry_count", 57),
        decl("reg", _rng(wl), "uisa_p2c_lsiq_stable_prev_p2c", 57),
        decl("reg", "", "uisa_p2c_lsiq_stable_prev_hold", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_stable_err", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_stable_count", 57),
        decl("reg", _rng(wl), "uisa_p2c_lsiq_freeze_prev_p2c", 57),
        decl("reg", "", "uisa_p2c_lsiq_freeze_prev_hold", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_freeze_err", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_freeze_count", 57),
    ]
    sites.append(Site(
        name="lsiq.entry.regs",
        role="entry",
        anchor=["reg     [31 :0]  opcode;"],
        action="after",
        new_lines=wrap_p2c(reg_body, markers, "lsiq.entry.regs"),
    ))

    staging_body = [
        "// Pass 2c B1: sibling 84-bit canonical payload register with identical",
        "// create_clk / x_create_dp_en qualification as opcode; flush clears",
        "// valid only (data holds).",
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    p2c[{wl}:0]       <= {w}'b0;",
        "  else if(x_create_dp_en)",
        f"    p2c[{wl}:0]       <= x_create_p2c[{wl}:0];",
        "  else",
        f"    p2c[{wl}:0]       <= p2c[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name="lsiq.entry.staging",
        role="entry",
        anchor=["//rename for read output"],
        action="before",
        new_lines=wrap_p2c(staging_body, markers, "lsiq.entry.staging") + [""],
    ))

    body = [
        f"assign x_read_p2c[{wl}:0] = p2c[{wl}:0];",
        "assign x_lsu_frz_clr = lsu_frz_clr;",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: queue=lsiq site=entry",
        "//  payload captured on exactly the opcode x_create_dp_en enable",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_entry_prev_en     <= 1'b0;",
        f"    uisa_p2c_lsiq_entry_prev_p2c    <= {w}'b0;",
        "    uisa_p2c_lsiq_entry_err[31:0]   <= 32'b0;",
        "    uisa_p2c_lsiq_entry_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2c_lsiq_entry_prev_en",
        f"       && (p2c[{wl}:0] !== uisa_p2c_lsiq_entry_prev_p2c[{wl}:0])) begin",
        "      uisa_p2c_lsiq_entry_err[31:0] <= uisa_p2c_lsiq_entry_err[31:0] + 32'b1;",
        "      if(uisa_p2c_lsiq_entry_err[31:0] < 32'd64)",
        '        $display("UISA_P2CPAIR VIOLATION queue=lsiq site=entry errors=%0d got=%h exp=%h",',
        f"                 uisa_p2c_lsiq_entry_err[31:0], p2c[{wl}:0],",
        f"                 uisa_p2c_lsiq_entry_prev_p2c[{wl}:0]);",
        "    end",
        "    else",
        "      uisa_p2c_lsiq_entry_err[31:0] <= uisa_p2c_lsiq_entry_err[31:0];",
        "    uisa_p2c_lsiq_entry_prev_en  <= x_create_dp_en;",
        f"    uisa_p2c_lsiq_entry_prev_p2c <= x_create_p2c[{wl}:0];",
        "    if(x_create_dp_en)",
        "      uisa_p2c_lsiq_entry_count[31:0] <= uisa_p2c_lsiq_entry_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_entry_count[31:0] <= uisa_p2c_lsiq_entry_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: queue=lsiq site=stable",
        "//  payload stable while vld && !x_create_dp_en",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_stable_prev_hold <= 1'b0;",
        f"    uisa_p2c_lsiq_stable_prev_p2c  <= {w}'b0;",
        "    uisa_p2c_lsiq_stable_err[31:0] <= 32'b0;",
        "    uisa_p2c_lsiq_stable_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2c_lsiq_stable_prev_hold",
        f"       && (p2c[{wl}:0] !== uisa_p2c_lsiq_stable_prev_p2c[{wl}:0])) begin",
        "      uisa_p2c_lsiq_stable_err[31:0] <= uisa_p2c_lsiq_stable_err[31:0] + 32'b1;",
        "      if(uisa_p2c_lsiq_stable_err[31:0] < 32'd64)",
        '        $display("UISA_P2CPAIR VIOLATION queue=lsiq site=stable errors=%0d got=%h exp=%h",',
        f"                 uisa_p2c_lsiq_stable_err[31:0], p2c[{wl}:0],",
        f"                 uisa_p2c_lsiq_stable_prev_p2c[{wl}:0]);",
        "    end",
        "    else",
        "      uisa_p2c_lsiq_stable_err[31:0] <= uisa_p2c_lsiq_stable_err[31:0];",
        "    uisa_p2c_lsiq_stable_prev_hold <= vld && !x_create_dp_en;",
        f"    uisa_p2c_lsiq_stable_prev_p2c  <= p2c[{wl}:0];",
        "    if(vld && !x_create_dp_en)",
        "      uisa_p2c_lsiq_stable_count[31:0] <= uisa_p2c_lsiq_stable_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_stable_count[31:0] <= uisa_p2c_lsiq_stable_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: queue=lsiq site=freeze",
        "//  read payload stable while frozen (no create / frz_clr / lsu_frz_clr)",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_freeze_prev_hold <= 1'b0;",
        f"    uisa_p2c_lsiq_freeze_prev_p2c  <= {w}'b0;",
        "    uisa_p2c_lsiq_freeze_err[31:0] <= 32'b0;",
        "    uisa_p2c_lsiq_freeze_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2c_lsiq_freeze_prev_hold",
        f"       && (p2c[{wl}:0] !== uisa_p2c_lsiq_freeze_prev_p2c[{wl}:0])) begin",
        "      uisa_p2c_lsiq_freeze_err[31:0] <= uisa_p2c_lsiq_freeze_err[31:0] + 32'b1;",
        "      if(uisa_p2c_lsiq_freeze_err[31:0] < 32'd64)",
        '        $display("UISA_P2CPAIR VIOLATION queue=lsiq site=freeze errors=%0d got=%h exp=%h",',
        f"                 uisa_p2c_lsiq_freeze_err[31:0], p2c[{wl}:0],",
        f"                 uisa_p2c_lsiq_freeze_prev_p2c[{wl}:0]);",
        "    end",
        "    else",
        "      uisa_p2c_lsiq_freeze_err[31:0] <= uisa_p2c_lsiq_freeze_err[31:0];",
        "    uisa_p2c_lsiq_freeze_prev_hold <= frz && !x_create_en && !x_create_dp_en",
        "                                    && !x_frz_clr && !lsu_frz_clr;",
        f"    uisa_p2c_lsiq_freeze_prev_p2c  <= p2c[{wl}:0];",
        "    if(frz && !x_create_en && !x_create_dp_en)",
        "      uisa_p2c_lsiq_freeze_count[31:0] <= uisa_p2c_lsiq_freeze_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_freeze_count[31:0] <= uisa_p2c_lsiq_freeze_count[31:0];",
        "  end",
        "end",
        "",
        "assign uisa_p2c_lsiq_entry_cnt_o[31:0]  = uisa_p2c_lsiq_entry_count[31:0];",
        "assign uisa_p2c_lsiq_entry_err_o[31:0]  = uisa_p2c_lsiq_entry_err[31:0];",
        "assign uisa_p2c_lsiq_freeze_cnt_o[31:0] = uisa_p2c_lsiq_freeze_count[31:0];",
        "assign uisa_p2c_lsiq_freeze_err_o[31:0] = uisa_p2c_lsiq_freeze_err[31:0];",
        "assign uisa_p2c_lsiq_stable_cnt_o[31:0] = uisa_p2c_lsiq_stable_count[31:0];",
        "assign uisa_p2c_lsiq_stable_err_o[31:0] = uisa_p2c_lsiq_stable_err[31:0];",
    ]
    sites.append(Site(
        name="lsiq.entry.read_and_pair",
        role="entry",
        anchor=["assign x_read_data[LSIQ_OPCODE:LSIQ_OPCODE-31]         = opcode[31:0];"],
        action="after",
        new_lines=wrap_p2c(body, markers, "lsiq.entry.read_and_pair"),
    ))
    return sites


def _lsiq_iq_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_is_lsiq.v: dual entry create selection, dual 12:1 read muxes,
    per-port bypass dispatch/assertions, create/replay assertions, FINAL lines."""
    assert sp.key == "lsiq"
    p = sp.prefix
    w = sp.width
    wl = sp.width_last
    n = sp.entries
    ports = sp.issue_ports
    assert len(ports) == 2, "LSIQ expects dual issue ports (pipe3/pipe4)"
    sites: list[Site] = []

    ports_block = [
        "  dp_lsiq_bypass_p2c,",
        "  dp_lsiq_create0_p2c,",
        "  dp_lsiq_create1_p2c,",
    ]
    for port in ports:
        ports_block.append(f"  {port.dp_read_p2c},")
    sites.append(Site(
        name="lsiq.port_list",
        role="iq",
        anchor=[
            "  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,",
            "  vfpu_idu_ex1_pipe7_preg_dupx,",
        ],
        action="replace",
        new_lines=[],
        replace_with=[
            "  vfpu_idu_ex1_pipe7_mfvr_inst_vld_dupx,",
            "  vfpu_idu_ex1_pipe7_preg_dupx,",
        ] + wrap_p2c(ports_block, markers, "lsiq.port_list"),
    ))

    sites.append(Site(
        name="lsiq.inputs",
        role="iq",
        anchor=["input   [162:0]  dp_lsiq_create1_data;"],
        action="after",
        new_lines=wrap_p2c([
            decl("input", _rng(wl), "dp_lsiq_bypass_p2c", 57),
            decl("input", _rng(wl), "dp_lsiq_create0_p2c", 57),
            decl("input", _rng(wl), "dp_lsiq_create1_p2c", 57),
        ], markers, "lsiq.inputs"),
    ))

    sites.append(Site(
        name="lsiq.outputs",
        role="iq",
        anchor=["output  [162:0]  lsiq_dp_pipe4_issue_read_data;"],
        action="after",
        new_lines=wrap_p2c([
            decl("output", _rng(wl), port.dp_read_p2c, 57) for port in ports
        ], markers, "lsiq.outputs"),
    ))

    decl_body: list[str] = []
    for i in range(n):
        decl_body.append(decl("reg", _rng(wl), f"lsiq_entry{i}_create_p2c", 57))
    for i in range(n):
        decl_body.append(decl("wire", _rng(wl), f"lsiq_entry{i}_read_p2c", 57))
    for i in range(n):
        decl_body.append(decl("wire", "", f"lsiq_entry{i}_lsu_frz_clr", 57))
    decl_body.append(decl("wire", "[11 :0]", "lsiq_entry_lsu_frz_clr", 57))
    for i in range(n):
        for tail in ("entry_cnt", "entry_err", "freeze_cnt", "freeze_err",
                     "stable_cnt", "stable_err"):
            decl_body.append(decl("wire", "[31 :0]",
                                  f"lsiq_entry{i}_uisa_{tail}", 57))
    for port in ports:
        decl_body.append(decl("reg", _rng(wl), port.entry_read_p2c, 57))
        decl_body.append(decl("reg", _rng(wl), _lsiq_scoped(port, "issue_exp"), 57))
        decl_body.append(decl("wire", "", _lsiq_scoped(port, "pair_issue_bad"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_issue_err"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_issue_count"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_issue_via_bypass"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_issue_via_entry"), 57))
        decl_body.append(decl("wire", "", _lsiq_scoped(port, "bypass_en"), 57))
        decl_body.append(decl("wire", "", _lsiq_scoped(port, "pair_bypass_bad"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_bypass_err"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_bypass_count"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_replay_count"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_replay_err"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_replay_lsu_count"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_replay_bar_count"), 57))
        decl_body.append(decl("reg", "[31 :0]", _lsiq_scoped(port, "pair_replay_wakeup_count"), 57))
    decl_body += [
        decl("wire", "", "uisa_p2c_lsiq_pair_clr", 57),
        decl("wire", "", "uisa_p2c_lsiq_bypass_mutex_bad", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_bypass_mutex_count", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_bypass_mutex_err", 57),
        decl("wire", "", "uisa_p2c_lsiq_create_bad", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_create_count", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_create_err", 57),
        decl("wire", "[11 :0]", "uisa_p2c_lsiq_replay_ev", 57),
        decl("reg", "[11 :0]", "uisa_p2c_lsiq_replay_seen", 57),
        decl("reg", "[11 :0]", "uisa_p2c_lsiq_replay_seen_lsu", 57),
        decl("reg", "[11 :0]", "uisa_p2c_lsiq_replay_seen_wakeup", 57),
        decl("wire", "[31 :0]", "uisa_p2c_lsiq_entry_cnt_sum", 57),
        decl("wire", "[31 :0]", "uisa_p2c_lsiq_entry_err_sum", 57),
        decl("wire", "[31 :0]", "uisa_p2c_lsiq_freeze_cnt_sum", 57),
        decl("wire", "[31 :0]", "uisa_p2c_lsiq_freeze_err_sum", 57),
        decl("wire", "[31 :0]", "uisa_p2c_lsiq_stable_cnt_sum", 57),
        decl("wire", "[31 :0]", "uisa_p2c_lsiq_stable_err_sum", 57),
    ]
    sites.append(Site(
        name="lsiq.decls",
        role="iq",
        anchor=["reg     [162:0]  lsiq_pipe4_entry_read_data;"],
        action="after",
        new_lines=wrap_p2c(decl_body, markers, "lsiq.decls"),
    ))

    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: {n} entry create payload selectors mirroring the",
        "//  legacy create_data mux (same lsiq_entry_create_sel per entry;",
        "//  create0 low-address / create1 high-address polarity segmented)",
        "//----------------------------------------------------------",
    ]
    for i in range(n):
        body += [
            f"always @( lsiq_entry_create_sel[{i}]",
            f"       or dp_lsiq_create1_p2c[{wl}:0]",
            f"       or dp_lsiq_create0_p2c[{wl}:0])",
            "begin",
            f"  if(!lsiq_entry_create_sel[{i}])",
            f"    lsiq_entry{i}_create_p2c[{wl}:0] = dp_lsiq_create0_p2c[{wl}:0];",
            "  else",
            f"    lsiq_entry{i}_create_p2c[{wl}:0] = dp_lsiq_create1_p2c[{wl}:0];",
            "end",
        ]
    sites.append(Site(
        name="lsiq.create_sels",
        role="iq",
        anchor=[
            "//==========================================================",
            "//             LSU Issue Queue Issue Control",
            "//==========================================================",
        ],
        action="before",
        new_lines=wrap_p2c(body, markers, "lsiq.create_sels") + [""],
    ))

    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: dual {n}:1 issue read mux siblings for LSIQ",
        "//  (pipe3 load / pipe4 store+bar; independent one-hot selectors",
        "//  lsiq_pipe3/4_entry_issue_en, not lsiq_entry_issue_en).",
        "//----------------------------------------------------------",
    ]
    for port in ports:
        sens = [f"       or lsiq_entry{i}_read_p2c[{wl}:0]" for i in range(n)]
        case_sel = f"       or {port.entry_issue_en}[11:0])"
        for target in (port.entry_read_p2c, _lsiq_scoped(port, "issue_exp")):
            body.append(f"always @( lsiq_entry0_read_p2c[{wl}:0]")
            body += sens[1:] + [
                case_sel,
                "begin",
                f"  case ({port.entry_issue_en}[11:0])",
            ]
            for i in range(n):
                body.append(
                    f"    12'h{1 << i:03x}: {target}[{wl}:0] = "
                    f"lsiq_entry{i}_read_p2c[{wl}:0];"
                )
            body += [
                f"    default: {target}[{wl}:0] = {{{w}{{1'bx}}}};",
                "  endcase",
                "end",
            ]
        body += [
            f"assign {port.dp_read_p2c}[{wl}:0] =",
            "         (lsiq_create_bypass_empty)",
            f"         ? {port.bypass_data_p2c}[{wl}:0]",
            f"         : {port.entry_read_p2c}[{wl}:0];",
            "",
        ]
    dispatch_expr = {
        "pipe3": "lsiq_bypass_en && dp_lsiq_create0_load",
        "pipe4": "lsiq_bypass_en && dp_lsiq_create0_store",
    }
    for port in ports:
        body.append(
            f"assign {_lsiq_scoped(port, 'bypass_en')} = {dispatch_expr[port.key]};"
        )
    body.append("")
    flush_terms = ["rtu_idu_flush_fe", "rtu_idu_flush_is"] + list(sp.flush_extra)
    body.append(
        "assign uisa_p2c_lsiq_pair_clr = "
        + " || ".join(flush_terms) + ";"
    )
    lsu_concat = ", ".join(
        f"lsiq_entry{i}_lsu_frz_clr" for i in range(n - 1, -1, -1)
    )
    body.append(
        f"assign lsiq_entry_lsu_frz_clr[11:0] = {{{lsu_concat}}};"
    )
    body.append("")
    body.append("assign uisa_p2c_lsiq_replay_ev[11:0] = {")
    for i in range(n - 1, -1, -1):
        suffix = "," if i != 0 else ""
        body.append(
            f"  (lsiq_entry{i}_frz_clr || (lsiq_entry{i}_vld && "
            f"!lsiq_entry{i}_vld_with_frz) || lsiq_entry{i}_lsu_frz_clr){suffix}"
        )
    body += ["};", ""]

    create_bad_terms = []
    for i in range(n):
        create_bad_terms.append(
            f"    (lsiq_entry_create_dp_en[{i}] && (lsiq_entry{i}_create_p2c[{wl}:0] !== "
            f"(lsiq_entry_create_sel[{i}] ? dp_lsiq_create1_p2c[{wl}:0] : "
            f"dp_lsiq_create0_p2c[{wl}:0])))"
        )
    body.append("assign uisa_p2c_lsiq_create_bad = !uisa_p2c_lsiq_pair_clr && (")
    for idx, term in enumerate(create_bad_terms):
        sep = " ||" if idx != len(create_bad_terms) - 1 else ");"
        body.append(term + sep)
    body += [""]

    for port in ports:
        exp = _lsiq_scoped(port, "issue_exp")
        bad = _lsiq_scoped(port, "pair_issue_bad")
        err = _lsiq_scoped(port, "pair_issue_err")
        cnt = _lsiq_scoped(port, "pair_issue_count")
        via_b = _lsiq_scoped(port, "pair_issue_via_bypass")
        via_e = _lsiq_scoped(port, "pair_issue_via_entry")
        body += [
            "//----------------------------------------------------------",
            f"//  U2 pairing assertion: queue=lsiq pipe={port.key} site=issue",
            f"//  issue payload == entry selected by {port.entry_issue_en}",
            "//  (or shared bypass payload when lsiq_create_bypass_empty)",
            "//----------------------------------------------------------",
            f"assign {bad} = !uisa_p2c_lsiq_pair_clr",
            f"        && {port.xx_issue_en}",
            f"        && ({port.dp_read_p2c}[{wl}:0] !==",
            f"            (lsiq_create_bypass_empty ? {port.bypass_data_p2c}[{wl}:0]",
            f"                                     : {exp}[{wl}:0]));",
            "",
            "always @(posedge forever_cpuclk or negedge cpurst_b)",
            "begin",
            "  if(!cpurst_b) begin",
            f"    {err}[31:0]   <= 32'b0;",
            f"    {cnt}[31:0] <= 32'b0;",
            f"    {via_b}[31:0] <= 32'b0;",
            f"    {via_e}[31:0] <= 32'b0;",
            "  end",
            "  else begin",
            f"    if({bad}) begin",
            f"      {err}[31:0] <= {err}[31:0] + 32'b1;",
            f"      if({err}[31:0] < 32'd64)",
            f'        $display("UISA_P2CPAIR VIOLATION queue=lsiq pipe={port.key} '
            'site=issue errors=%0d sel=%h",',
            f"                 {err}[31:0], {port.entry_issue_en}[11:0]);",
            "    end",
            "    else",
            f"      {err}[31:0] <= {err}[31:0];",
            f"    if(!uisa_p2c_lsiq_pair_clr && {port.xx_issue_en}) begin",
            f"      {cnt}[31:0] <= {cnt}[31:0] + 32'b1;",
            f"      if(lsiq_create_bypass_empty)",
            f"        {via_b}[31:0] <= {via_b}[31:0] + 32'b1;",
            "      else",
            f"        {via_e}[31:0] <= {via_e}[31:0] + 32'b1;",
            "    end",
            "    else begin",
            f"      {cnt}[31:0] <= {cnt}[31:0];",
            f"      {via_b}[31:0] <= {via_b}[31:0];",
            f"      {via_e}[31:0] <= {via_e}[31:0];",
            "    end",
            "  end",
            "end",
            "",
            "//----------------------------------------------------------",
            f"//  U2 pairing assertion: queue=lsiq pipe={port.key} site=bypass",
            f"//  bypass_empty && pipe{port.key[-1]}_bypass_en -> issue == bypass;",
            "//  per-port dispatch equals legacy lsiq_<pipe>_bypass_en",
            "//----------------------------------------------------------",
            f"assign {_lsiq_scoped(port, 'pair_bypass_bad')} = !uisa_p2c_lsiq_pair_clr",
            f"        && lsiq_create_bypass_empty && {_lsiq_scoped(port, 'bypass_en')}",
            f"        && (({port.dp_read_p2c}[{wl}:0] !== {port.bypass_data_p2c}[{wl}:0])",
            f"            || ({_lsiq_scoped(port, 'bypass_en')} !== lsiq_{port.key}_bypass_en));",
            "",
            "always @(posedge forever_cpuclk or negedge cpurst_b)",
            "begin",
            "  if(!cpurst_b) begin",
            f"    {_lsiq_scoped(port, 'pair_bypass_err')}[31:0]   <= 32'b0;",
            f"    {_lsiq_scoped(port, 'pair_bypass_count')}[31:0] <= 32'b0;",
            "  end",
            "  else begin",
            f"    if({_lsiq_scoped(port, 'pair_bypass_bad')}) begin",
            f"      {_lsiq_scoped(port, 'pair_bypass_err')}[31:0] <= "
            f"{_lsiq_scoped(port, 'pair_bypass_err')}[31:0] + 32'b1;",
            f"      if({_lsiq_scoped(port, 'pair_bypass_err')}[31:0] < 32'd64)",
            f'        $display("UISA_P2CPAIR VIOLATION queue=lsiq pipe={port.key} '
            'site=bypass errors=%0d bypass=%h",',
            f"                 {_lsiq_scoped(port, 'pair_bypass_err')}[31:0], "
            f"{port.dp_read_p2c}[{wl}:0]);",
            "    end",
            "    else",
            f"      {_lsiq_scoped(port, 'pair_bypass_err')}[31:0] <= "
            f"{_lsiq_scoped(port, 'pair_bypass_err')}[31:0];",
            f"    if(!uisa_p2c_lsiq_pair_clr && lsiq_create_bypass_empty "
            f"&& {_lsiq_scoped(port, 'bypass_en')})",
            f"      {_lsiq_scoped(port, 'pair_bypass_count')}[31:0] <= "
            f"{_lsiq_scoped(port, 'pair_bypass_count')}[31:0] + 32'b1;",
            "    else",
            f"      {_lsiq_scoped(port, 'pair_bypass_count')}[31:0] <= "
            f"{_lsiq_scoped(port, 'pair_bypass_count')}[31:0];",
            "  end",
            "end",
            "",
        ]

    body += [
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: queue=lsiq site=bypass_mutex",
        "//  pipe3_bypass_en && pipe4_bypass_en == 0 (load/store exclusive)",
        "//----------------------------------------------------------",
        "assign uisa_p2c_lsiq_bypass_mutex_bad = !uisa_p2c_lsiq_pair_clr",
        f"        && {_lsiq_scoped(ports[0], 'bypass_en')}",
        f"        && {_lsiq_scoped(ports[1], 'bypass_en')};",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_bypass_mutex_err[31:0]   <= 32'b0;",
        "    uisa_p2c_lsiq_bypass_mutex_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2c_lsiq_bypass_mutex_bad) begin",
        "      uisa_p2c_lsiq_bypass_mutex_err[31:0] <= "
        "uisa_p2c_lsiq_bypass_mutex_err[31:0] + 32'b1;",
        "      if(uisa_p2c_lsiq_bypass_mutex_err[31:0] < 32'd64)",
        '        $display("UISA_P2CPAIR VIOLATION queue=lsiq site=bypass_mutex '
        'errors=%0d",',
        "                 uisa_p2c_lsiq_bypass_mutex_err[31:0]);",
        "    end",
        "    else",
        "      uisa_p2c_lsiq_bypass_mutex_err[31:0] <= "
        "uisa_p2c_lsiq_bypass_mutex_err[31:0];",
        f"    if(!uisa_p2c_lsiq_pair_clr && "
        f"({_lsiq_scoped(ports[0], 'bypass_en')} || "
        f"{_lsiq_scoped(ports[1], 'bypass_en')}))",
        "      uisa_p2c_lsiq_bypass_mutex_count[31:0] <= "
        "uisa_p2c_lsiq_bypass_mutex_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_bypass_mutex_count[31:0] <= "
        "uisa_p2c_lsiq_bypass_mutex_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: queue=lsiq site=create",
        "//  x_create_dp_en -> create payload == create_sel ? create1 : create0",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_create_err[31:0]   <= 32'b0;",
        "    uisa_p2c_lsiq_create_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2c_lsiq_create_bad) begin",
        "      uisa_p2c_lsiq_create_err[31:0] <= "
        "uisa_p2c_lsiq_create_err[31:0] + 32'b1;",
        "      if(uisa_p2c_lsiq_create_err[31:0] < 32'd64)",
        '        $display("UISA_P2CPAIR VIOLATION queue=lsiq site=create '
        'errors=%0d",',
        "                 uisa_p2c_lsiq_create_err[31:0]);",
        "    end",
        "    else",
        "      uisa_p2c_lsiq_create_err[31:0] <= "
        "uisa_p2c_lsiq_create_err[31:0];",
        "    if(!uisa_p2c_lsiq_pair_clr && (|lsiq_entry_create_dp_en[11:0]))",
        "      uisa_p2c_lsiq_create_count[31:0] <= "
        "uisa_p2c_lsiq_create_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_create_count[31:0] <= "
        "uisa_p2c_lsiq_create_count[31:0];",
        "  end",
        "end",
        "",
    ]

    body += [
        "//----------------------------------------------------------",
        "//  U2 replay evidence: queue=lsiq site=replay",
        "//  Proxy: per-entry sticky bit set on freeze observation,",
        "//  launch-fail/clear or entry lsu_frz_clr; cleared on",
        "//  create/flush/counted issue.  Per-pipe counters include",
        "//  lsu-wakeup and bar entry paths.",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_replay_seen[11:0]        <= 12'b0;",
        "    uisa_p2c_lsiq_replay_seen_lsu[11:0]    <= 12'b0;",
        "    uisa_p2c_lsiq_replay_seen_wakeup[11:0] <= 12'b0;",
        "  end",
        "  else if(uisa_p2c_lsiq_pair_clr) begin",
        "    uisa_p2c_lsiq_replay_seen[11:0]        <= 12'b0;",
        "    uisa_p2c_lsiq_replay_seen_lsu[11:0]    <= 12'b0;",
        "    uisa_p2c_lsiq_replay_seen_wakeup[11:0] <= 12'b0;",
        "  end",
        "  else begin",
        "    uisa_p2c_lsiq_replay_seen[11:0] <=",
        "      ( (uisa_p2c_lsiq_replay_seen[11:0]",
        "         & ~lsiq_entry_create_en[11:0]",
        "         & ~(lsiq_pipe3_entry_issue_en[11:0] & uisa_p2c_lsiq_replay_seen[11:0])",
        "         & ~(lsiq_pipe4_entry_issue_en[11:0] & uisa_p2c_lsiq_replay_seen[11:0]))",
        "      | (uisa_p2c_lsiq_replay_ev[11:0]",
        "         & ~lsiq_entry_create_en[11:0]",
        "         & ~lsiq_pipe3_entry_issue_en[11:0]",
        "         & ~lsiq_pipe4_entry_issue_en[11:0]) );",
        "    uisa_p2c_lsiq_replay_seen_lsu[11:0] <=",
        "      ( (uisa_p2c_lsiq_replay_seen_lsu[11:0]",
        "         & ~lsiq_entry_create_en[11:0]",
        "         & ~(lsiq_pipe3_entry_issue_en[11:0] & uisa_p2c_lsiq_replay_seen_lsu[11:0])",
        "         & ~(lsiq_pipe4_entry_issue_en[11:0] & uisa_p2c_lsiq_replay_seen_lsu[11:0]))",
        "      | (lsiq_entry_lsu_frz_clr[11:0]",
        "         & ~lsiq_entry_create_en[11:0]",
        "         & ~lsiq_pipe3_entry_issue_en[11:0]",
        "         & ~lsiq_pipe4_entry_issue_en[11:0]) );",
        "    uisa_p2c_lsiq_replay_seen_wakeup[11:0] <=",
        "      ( (uisa_p2c_lsiq_replay_seen_wakeup[11:0]",
        "         & ~lsiq_entry_create_en[11:0]",
        "         & ~(lsiq_pipe3_entry_issue_en[11:0] & uisa_p2c_lsiq_replay_seen_wakeup[11:0])",
        "         & ~(lsiq_pipe4_entry_issue_en[11:0] & uisa_p2c_lsiq_replay_seen_wakeup[11:0]))",
        "      | (lsu_idu_wakeup[11:0]",
        "         & ~lsiq_entry_create_en[11:0]",
        "         & ~lsiq_pipe3_entry_issue_en[11:0]",
        "         & ~lsiq_pipe4_entry_issue_en[11:0]) );",
        "  end",
        "end",
        "",
    ]
    for port in ports:
        cnt = _lsiq_scoped(port, "pair_replay_count")
        err = _lsiq_scoped(port, "pair_replay_err")
        lsu = _lsiq_scoped(port, "pair_replay_lsu_count")
        bar = _lsiq_scoped(port, "pair_replay_bar_count")
        wk = _lsiq_scoped(port, "pair_replay_wakeup_count")
        body += [
            "always @(posedge forever_cpuclk or negedge cpurst_b)",
            "begin",
            "  if(!cpurst_b) begin",
            f"    {cnt}[31:0] <= 32'b0;",
            f"    {err}[31:0] <= 32'b0;",
            f"    {lsu}[31:0] <= 32'b0;",
            f"    {bar}[31:0] <= 32'b0;",
            f"    {wk}[31:0] <= 32'b0;",
            "  end",
            "  else begin",
            f"    if(!uisa_p2c_lsiq_pair_clr && {port.xx_issue_en}",
            f"       && (|({port.entry_issue_en}[11:0] & uisa_p2c_lsiq_replay_seen[11:0])))",
            f"      {cnt}[31:0] <= {cnt}[31:0] + 32'b1;",
            "    else",
            f"      {cnt}[31:0] <= {cnt}[31:0];",
            f"    if(!uisa_p2c_lsiq_pair_clr && {port.xx_issue_en}",
            f"       && (|({port.entry_issue_en}[11:0] & uisa_p2c_lsiq_replay_seen_lsu[11:0])))",
            f"      {lsu}[31:0] <= {lsu}[31:0] + 32'b1;",
            "    else",
            f"      {lsu}[31:0] <= {lsu}[31:0];",
            f"    if(!uisa_p2c_lsiq_pair_clr && {port.xx_issue_en}",
            f"       && (|({port.entry_issue_en}[11:0] & lsiq_entry_bar[11:0])))",
            f"      {bar}[31:0] <= {bar}[31:0] + 32'b1;",
            "    else",
            f"      {bar}[31:0] <= {bar}[31:0];",
            f"    if(!uisa_p2c_lsiq_pair_clr && {port.xx_issue_en}",
            f"       && (|({port.entry_issue_en}[11:0] & uisa_p2c_lsiq_replay_seen_wakeup[11:0])))",
            f"      {wk}[31:0] <= {wk}[31:0] + 32'b1;",
            "    else",
            f"      {wk}[31:0] <= {wk}[31:0];",
            f"    {err}[31:0] <= {err}[31:0];",
            "  end",
            "end",
            "",
        ]

    for metric, suffix in (("entry_cnt", "entry_cnt"), ("entry_err", "entry_err"),
                           ("freeze_cnt", "freeze_cnt"), ("freeze_err", "freeze_err"),
                           ("stable_cnt", "stable_cnt"), ("stable_err", "stable_err")):
        body.append(
            f"assign uisa_p2c_lsiq_{suffix}_sum[31:0] ="
        )
        for i in range(n):
            prefix = "    " if i == 0 else "  + "
            suffix_ch = ";" if i == n - 1 else ""
            body.append(
                f"{prefix}lsiq_entry{i}_uisa_{metric}[31:0]{suffix_ch}"
            )
    body += [
        "",
        "final begin",
        f'  $display("UISA_P2CPAIR FINAL site=issue pipe=pipe3 count=%0d errors=%0d '
        'via_bypass=%0d via_entry=%0d",',
        f"           {_lsiq_scoped(ports[0], 'pair_issue_count')}[31:0], "
        f"{_lsiq_scoped(ports[0], 'pair_issue_err')}[31:0],",
        f"           {_lsiq_scoped(ports[0], 'pair_issue_via_bypass')}[31:0], "
        f"{_lsiq_scoped(ports[0], 'pair_issue_via_entry')}[31:0]);",
        f'  $display("UISA_P2CPAIR FINAL site=issue pipe=pipe4 count=%0d errors=%0d '
        'via_bypass=%0d via_entry=%0d",',
        f"           {_lsiq_scoped(ports[1], 'pair_issue_count')}[31:0], "
        f"{_lsiq_scoped(ports[1], 'pair_issue_err')}[31:0],",
        f"           {_lsiq_scoped(ports[1], 'pair_issue_via_bypass')}[31:0], "
        f"{_lsiq_scoped(ports[1], 'pair_issue_via_entry')}[31:0]);",
        f'  $display("UISA_P2CPAIR FINAL site=bypass pipe=pipe3 count=%0d errors=%0d",',
        f"           {_lsiq_scoped(ports[0], 'pair_bypass_count')}[31:0], "
        f"{_lsiq_scoped(ports[0], 'pair_bypass_err')}[31:0]);",
        f'  $display("UISA_P2CPAIR FINAL site=bypass pipe=pipe4 count=%0d errors=%0d",',
        f"           {_lsiq_scoped(ports[1], 'pair_bypass_count')}[31:0], "
        f"{_lsiq_scoped(ports[1], 'pair_bypass_err')}[31:0]);",
        '  $display("UISA_P2CPAIR FINAL site=bypass_mutex count=%0d errors=%0d",',
        "           uisa_p2c_lsiq_bypass_mutex_count[31:0], "
        "uisa_p2c_lsiq_bypass_mutex_err[31:0]);",
        '  $display("UISA_P2CPAIR FINAL site=create count=%0d errors=%0d",',
        "           uisa_p2c_lsiq_create_count[31:0], "
        "uisa_p2c_lsiq_create_err[31:0]);",
        '  $display("UISA_P2CPAIR FINAL site=entry count=%0d errors=%0d",',
        "           uisa_p2c_lsiq_entry_cnt_sum[31:0], "
        "uisa_p2c_lsiq_entry_err_sum[31:0]);",
        '  $display("UISA_P2CPAIR FINAL site=freeze count=%0d errors=%0d",',
        "           uisa_p2c_lsiq_freeze_cnt_sum[31:0], "
        "uisa_p2c_lsiq_freeze_err_sum[31:0]);",
        '  $display("UISA_P2CPAIR FINAL site=stable count=%0d errors=%0d",',
        "           uisa_p2c_lsiq_stable_cnt_sum[31:0], "
        "uisa_p2c_lsiq_stable_err_sum[31:0]);",
        f'  $display("UISA_P2CPAIR FINAL site=replay pipe=pipe3 count=%0d errors=%0d '
        'lsu=%0d bar=%0d wakeup=%0d",',
        f"           {_lsiq_scoped(ports[0], 'pair_replay_count')}[31:0], "
        f"{_lsiq_scoped(ports[0], 'pair_replay_err')}[31:0],",
        f"           {_lsiq_scoped(ports[0], 'pair_replay_lsu_count')}[31:0], "
        f"{_lsiq_scoped(ports[0], 'pair_replay_bar_count')}[31:0],",
        f"           {_lsiq_scoped(ports[0], 'pair_replay_wakeup_count')}[31:0]);",
        f'  $display("UISA_P2CPAIR FINAL site=replay pipe=pipe4 count=%0d errors=%0d '
        'lsu=%0d bar=%0d wakeup=%0d",',
        f"           {_lsiq_scoped(ports[1], 'pair_replay_count')}[31:0], "
        f"{_lsiq_scoped(ports[1], 'pair_replay_err')}[31:0],",
        f"           {_lsiq_scoped(ports[1], 'pair_replay_lsu_count')}[31:0], "
        f"{_lsiq_scoped(ports[1], 'pair_replay_bar_count')}[31:0],",
        f"           {_lsiq_scoped(ports[1], 'pair_replay_wakeup_count')}[31:0]);",
        "end",
    ]
    sites.append(Site(
        name="lsiq.issue_read_and_assert",
        role="iq",
        anchor=["//-----------------issue data path selection----------------"],
        action="before",
        new_lines=wrap_p2c(body, markers, "lsiq.issue_read_and_assert") + [""],
    ))

    for i in range(n):
        inst = f"lsiq_entry{i}"
        sites.append(Site(
            name=f"lsiq.entry{i}.create_conn",
            role="iq",
            anchor=[conn("x_create_data", f"{inst}_create_data")],
            action="after",
            new_lines=wrap_p2c([
                conn("x_create_p2c", f"{inst}_create_p2c"),
            ], markers, f"lsiq.entry{i}.create_conn"),
        ))
        read_conns = [
            conn("x_read_p2c", f"{inst}_read_p2c"),
            conn("x_lsu_frz_clr", f"{inst}_lsu_frz_clr"),
            conn("uisa_p2c_lsiq_entry_cnt_o", f"{inst}_uisa_entry_cnt"),
            conn("uisa_p2c_lsiq_entry_err_o", f"{inst}_uisa_entry_err"),
            conn("uisa_p2c_lsiq_freeze_cnt_o", f"{inst}_uisa_freeze_cnt"),
            conn("uisa_p2c_lsiq_freeze_err_o", f"{inst}_uisa_freeze_err"),
            conn("uisa_p2c_lsiq_stable_cnt_o", f"{inst}_uisa_stable_cnt"),
            conn("uisa_p2c_lsiq_stable_err_o", f"{inst}_uisa_stable_err"),
        ]
        sites.append(Site(
            name=f"lsiq.entry{i}.read_conn",
            role="iq",
            anchor=[conn("x_rdy", f"{inst}_rdy")],
            action="after",
            new_lines=wrap_p2c(read_conns, markers, f"lsiq.entry{i}.read_conn"),
        ))
    return sites


def _lsiq_dp_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_is_dp.v: dual create 4->2 muxes with per-port sel_map
    (create1 sel0 invalid x), gated projections, ungated create0 bypass and
    source-equality assertion."""
    assert sp.key == "lsiq"
    w = sp.width
    wl = sp.width_last
    cports = sp.create_ports
    assert len(cports) == 2
    bypass_src = sp.bypass_source or "is_lsiq_create0_p2c"
    sites: list[Site] = []

    sites.append(Site(
        name="lsiq.dp.port_list",
        role="dp",
        anchor=["  viq1_viq_create0_entry,"],
        action="before",
        new_lines=wrap_p2c([
            "  dp_lsiq_bypass_p2c,",
            "  dp_lsiq_create0_p2c,",
            "  dp_lsiq_create1_p2c,",
        ], markers, "lsiq.dp.port_list"),
    ))

    sites.append(Site(
        name="lsiq.dp.outputs",
        role="dp",
        anchor=["output  [162:0]  dp_lsiq_create1_data;"],
        action="after",
        new_lines=wrap_p2c([
            decl("output", _rng(wl), "dp_lsiq_bypass_p2c", 57),
            decl("output", _rng(wl), "dp_lsiq_create0_p2c", 57),
            decl("output", _rng(wl), "dp_lsiq_create1_p2c", 57),
        ], markers, "lsiq.dp.outputs"),
    ))

    decl_body = [
        decl("reg", _rng(wl), f"is_lsiq_{c.key}_p2c", 57) for c in cports
    ] + [
        decl("wire", _rng(wl), "uisa_p2c_lsiq_ismux_exp0", 57),
        decl("wire", _rng(wl), "uisa_p2c_lsiq_ismux_exp1", 57),
        decl("wire", "", "uisa_p2c_lsiq_ismux_clr", 57),
        decl("wire", "", "uisa_p2c_lsiq_ismux_bad", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_pair_ismux_err", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_pair_ismux_count", 57),
        decl("wire", "", "uisa_p2c_lsiq_bypass_src_bad", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_pair_bypass_src_err", 57),
        decl("reg", "[31 :0]", "uisa_p2c_lsiq_pair_bypass_src_count", 57),
    ]
    sites.append(Site(
        name="lsiq.dp.decls",
        role="dp",
        anchor=["reg     [270:0]  is_lsiq_create1_data;"],
        action="after",
        new_lines=wrap_p2c(decl_body, markers, "lsiq.dp.decls"),
    ))

    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: sibling {w}-bit payload through the 4->2 LSIQ",
        "//  create selection muxes (same ctrl_dp_is_dis_lsiq_create0/1_sel;",
        "//  create1 sel==0 is invalid default x, matching legacy).",
        "//  Create data outputs are gateclk gated; the shared bypass payload",
        "//  is the UNGATED create0 sibling projection.",
        "//----------------------------------------------------------",
    ]
    for cp in cports:
        target = f"is_lsiq_{cp.key}_p2c"
        body += [
            "always @( is_inst0_read_p2b[83:0]",
            "       or is_inst1_read_p2b[83:0]",
            "       or is_inst2_read_p2b[83:0]",
            "       or is_inst3_read_p2b[83:0]",
            f"       or {cp.sel_signal}[1:0])",
            "begin",
            f"  case({cp.sel_signal}[1:0])",
        ]
        for sel_val, inst_idx in cp.sel_map:
            if inst_idx is None:
                continue
            body.append(
                f"    2'd{sel_val}: {target}[83:0] = is_inst{inst_idx}_read_p2b[83:0];"
            )
        body += [
            f"    default: {target}[83:0] = {{{w}{{1'bx}}}};",
            "  endcase",
            "end",
        ]
    body += [
        "",
        f"assign dp_lsiq_create0_p2c[83:0] = {{84{{ctrl_lsiq_create0_gateclk_en}}}}",
        "                                   & is_lsiq_create0_p2c[83:0];",
        f"assign dp_lsiq_create1_p2c[83:0] = {{84{{ctrl_lsiq_create1_gateclk_en}}}}",
        "                                   & is_lsiq_create1_p2c[83:0];",
        f"assign dp_lsiq_bypass_p2c[83:0] = {bypass_src}[83:0];",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue=lsiq site=is_mux",
        "//  payload source slot == legacy create0/1 selection slot",
        "//----------------------------------------------------------",
    ]
    exp0_lines = [
        "assign uisa_p2c_lsiq_ismux_exp0[83:0] =",
        "        (ctrl_dp_is_dis_lsiq_create0_sel[1:0] == 2'd0) ? is_inst0_read_p2b[83:0] :",
        "        (ctrl_dp_is_dis_lsiq_create0_sel[1:0] == 2'd1) ? is_inst1_read_p2b[83:0] :",
        "        (ctrl_dp_is_dis_lsiq_create0_sel[1:0] == 2'd2) ? is_inst2_read_p2b[83:0] :",
        "                                                        is_inst3_read_p2b[83:0];",
    ]
    exp1_lines = ["assign uisa_p2c_lsiq_ismux_exp1[83:0] ="]
    for sel_val, inst_idx in cports[1].sel_map:
        if inst_idx is None:
            rhs = f"{{{w}{{1'bx}}}}"
        else:
            rhs = f"is_inst{inst_idx}_read_p2b[83:0]"
        exp1_lines.append(
            f"        (ctrl_dp_is_dis_lsiq_create1_sel[1:0] == 2'd{sel_val}) ? {rhs} :"
        )
    exp1_lines.append(f"        {{{w}{{1'bx}}}};")
    body += exp0_lines + exp1_lines + [
        "assign uisa_p2c_lsiq_ismux_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "assign uisa_p2c_lsiq_ismux_bad = !uisa_p2c_lsiq_ismux_clr && (",
        "        (ctrl_lsiq_create0_dp_en && (is_lsiq_create0_p2c[83:0] !== uisa_p2c_lsiq_ismux_exp0[83:0]))",
        "     || (ctrl_lsiq_create1_dp_en && (is_lsiq_create1_p2c[83:0] !== uisa_p2c_lsiq_ismux_exp1[83:0])));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_pair_ismux_err[31:0]   <= 32'b0;",
        "    uisa_p2c_lsiq_pair_ismux_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2c_lsiq_ismux_bad) begin",
        "      uisa_p2c_lsiq_pair_ismux_err[31:0] <= "
        "uisa_p2c_lsiq_pair_ismux_err[31:0] + 32'b1;",
        "      if(uisa_p2c_lsiq_pair_ismux_err[31:0] < 32'd64)",
        '        $display("UISA_P2CPAIR VIOLATION queue=lsiq site=is_mux '
        'errors=%0d sel0=%0d sel1=%0d",',
        "               uisa_p2c_lsiq_pair_ismux_err[31:0],",
        "               ctrl_dp_is_dis_lsiq_create0_sel[1:0],",
        "               ctrl_dp_is_dis_lsiq_create1_sel[1:0]);",
        "    end",
        "    else",
        "      uisa_p2c_lsiq_pair_ismux_err[31:0] <= "
        "uisa_p2c_lsiq_pair_ismux_err[31:0];",
        "    if(!uisa_p2c_lsiq_ismux_clr && (ctrl_lsiq_create0_dp_en || "
        "ctrl_lsiq_create1_dp_en))",
        "      uisa_p2c_lsiq_pair_ismux_count[31:0] <= "
        "uisa_p2c_lsiq_pair_ismux_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_pair_ismux_count[31:0] <= "
        "uisa_p2c_lsiq_pair_ismux_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        "//  U2 pairing assertion: queue=lsiq site=bypass_src",
        "//  bypass payload == UNGATED create0 sibling projection (same cycle)",
        "//----------------------------------------------------------",
        "assign uisa_p2c_lsiq_bypass_src_bad = !uisa_p2c_lsiq_ismux_clr",
        "        && (dp_lsiq_bypass_p2c[83:0] !== is_lsiq_create0_p2c[83:0]);",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        "    uisa_p2c_lsiq_pair_bypass_src_err[31:0]   <= 32'b0;",
        "    uisa_p2c_lsiq_pair_bypass_src_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        "    if(uisa_p2c_lsiq_bypass_src_bad)",
        "      uisa_p2c_lsiq_pair_bypass_src_err[31:0] <= "
        "uisa_p2c_lsiq_pair_bypass_src_err[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_pair_bypass_src_err[31:0] <= "
        "uisa_p2c_lsiq_pair_bypass_src_err[31:0];",
        "    if(!uisa_p2c_lsiq_ismux_clr && (ctrl_lsiq_create0_dp_en || "
        "ctrl_lsiq_create1_dp_en))",
        "      uisa_p2c_lsiq_pair_bypass_src_count[31:0] <= "
        "uisa_p2c_lsiq_pair_bypass_src_count[31:0] + 32'b1;",
        "    else",
        "      uisa_p2c_lsiq_pair_bypass_src_count[31:0] <= "
        "uisa_p2c_lsiq_pair_bypass_src_count[31:0];",
        "  end",
        "end",
        "",
        "final begin",
        '  $display("UISA_P2CPAIR FINAL site=is_mux count=%0d errors=%0d",',
        "           uisa_p2c_lsiq_pair_ismux_count[31:0], "
        "uisa_p2c_lsiq_pair_ismux_err[31:0]);",
        '  $display("UISA_P2CPAIR FINAL site=bypass_src count=%0d errors=%0d",',
        "           uisa_p2c_lsiq_pair_bypass_src_count[31:0], "
        "uisa_p2c_lsiq_pair_bypass_src_err[31:0]);",
        "end",
    ]
    sites.append(Site(
        name="lsiq.dp.create_mux",
        role="dp",
        anchor=[
            "//----------------------------------------------------------",
            "//                  Create Data for LSIQ",
        ],
        action="before",
        new_lines=wrap_p2c(body, markers, "lsiq.dp.create_mux") + [""],
    ))
    return sites


_LSIQ_RF_OUTPUT_LINES = {
    3: {
        "atomic": "assign idu_lsu_rf_pipe3_atomic            = pipe3_decd_atomic;",
        "sign_extend": "assign idu_lsu_rf_pipe3_sign_extend       = pipe3_decd_sign_extend;",
        "inst_type": "assign idu_lsu_rf_pipe3_inst_type[1:0]    = pipe3_decd_inst_type[1:0];",
        "inst_size": "assign idu_lsu_rf_pipe3_inst_size[1:0]    = pipe3_decd_inst_size[1:0];",
        "inst_fls": "assign idu_lsu_rf_pipe3_inst_fls          = pipe3_decd_inst_fls;",
        "lsfifo": "assign idu_lsu_rf_pipe3_lsfifo            = pipe3_decd_lsfifo;",
        "off_0_extend": "assign idu_lsu_rf_pipe3_off_0_extend      = pipe3_decd_off_0_extend;",
        "inst_ldr": "assign idu_lsu_rf_pipe3_inst_ldr          = pipe3_decd_inst_ldr;",
        "offset": "assign idu_lsu_rf_pipe3_offset[11:0]      = pipe3_decd_offset[11:0];",
        "offset_plus": "assign idu_lsu_rf_pipe3_offset_plus[12:0] = pipe3_decd_offset_plus[12:0];",
        "shift": "assign idu_lsu_rf_pipe3_shift[3:0]        = pipe3_decd_shift[3:0];",
    },
    4: {
        "atomic": "assign idu_lsu_rf_pipe4_atomic               = pipe4_decd_atomic;",
        "st": "assign idu_lsu_rf_pipe4_st                   = pipe4_decd_st;",
        "inst_type": "assign idu_lsu_rf_pipe4_inst_type[1:0]       = pipe4_decd_inst_type[1:0];",
        "inst_size": "assign idu_lsu_rf_pipe4_inst_size[1:0]       = pipe4_decd_inst_size[1:0];",
        "fence_mode": "assign idu_lsu_rf_pipe4_fence_mode[3:0]      = pipe4_decd_fence_mode[3:0];",
        "icc": "assign idu_lsu_rf_pipe4_icc                  = pipe4_decd_icc;",
        "inst_flush": "assign idu_lsu_rf_pipe4_inst_flush           = pipe4_decd_inst_flush;",
        "inst_mode": "assign idu_lsu_rf_pipe4_inst_mode[1:0]       = pipe4_decd_inst_mode[1:0];",
        "inst_share": "assign idu_lsu_rf_pipe4_inst_share           = pipe4_decd_inst_share;",
        "mmu_req": "assign idu_lsu_rf_pipe4_mmu_req              = pipe4_decd_mmu_req;",
        "inst_fls": "assign idu_lsu_rf_pipe4_inst_fls             = pipe4_decd_inst_fls;",
        "inst_str": "assign idu_lsu_rf_pipe4_inst_str             = pipe4_decd_inst_str;",
        "lsfifo": "assign idu_lsu_rf_pipe4_lsfifo               = pipe4_decd_lsfifo;",
        "off_0_extend": "assign idu_lsu_rf_pipe4_off_0_extend         = pipe4_decd_off_0_extend;",
        "offset": "assign idu_lsu_rf_pipe4_offset[11:0]         = pipe4_decd_offset[11:0];",
        "offset_plus": "assign idu_lsu_rf_pipe4_offset_plus[12:0]    = pipe4_decd_offset_plus[12:0];",
        "shift": "assign idu_lsu_rf_pipe4_shift[3:0]           = pipe4_decd_shift[3:0];",
        "sync_fence": "assign idu_lsu_rf_pipe4_sync_fence           = pipe4_decd_sync_fence;",
    },
}


def _lsiq_rf_pconn(port: str, sig: str) -> str:
    return f"  .{port:<16}({sig:<39}),"


def _lsiq_rf_dp_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_rf_dp.v: dual RF staging siblings, p3map/p4map + p3det/p4det,
    field-table switch mux with 29 output wraps, §8b SC predicate override,
    p4map cp0 inputs and ctrl_rf_pipe3/4_inst_vld ports."""
    assert sp.key == "lsiq"
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []
    pipes = sp.staging_pipes
    assert len(pipes) == 2

    plist = []
    for pipe in pipes:
        plist.append(f"  {pipe.read_src},")
    for pipe in pipes:
        plist.append(f"  {pipe.inst_vld_strobe},")
    sites.append(Site(
        name="lsiq.rf_dp.port_list",
        role="rf_dp",
        anchor=["  viq1_xx_issue_en", ");"],
        action="replace",
        new_lines=[],
        replace_with=wrap_p2c(plist, markers, "lsiq.rf_dp.port_list")
        + ["  viq1_xx_issue_en", ");"],
    ))

    in_body = []
    for pipe in pipes:
        in_body.append(decl("input", _rng(wl), pipe.read_src, 57))
    for pipe in pipes:
        in_body.append(decl("input", "", pipe.inst_vld_strobe, 57))
    sites.append(Site(
        name="lsiq.rf_dp.inputs",
        role="rf_dp",
        anchor=["input   [162:0]  lsiq_dp_pipe4_issue_read_data;"],
        action="after",
        new_lines=wrap_p2c(in_body, markers, "lsiq.rf_dp.inputs"),
    ))

    decl_body = [
        decl("reg", _rng(wl), pipe.payload_reg, 56) for pipe in pipes
    ]
    for pipe in pipes:
        idx = pipe.pipe_idx
        decl_body.append(decl("wire", "", f"uisa_p2c_lsiq_pipe{idx}_flush", 56))
        for fspec in sp.decoded_fields[idx]:
            width = fspec.width
            decl_body.append(decl("wire", "" if width == 1 else f"[{width-1:<3}:0]",
                                  f"uisa_p2c_p{idx}_uop_{fspec.field}", 56))
        decl_body.append(decl("wire", "", f"uisa_p2c_p{idx}_type_viol", 56))
        for fspec in sp.decoded_fields[idx]:
            width = fspec.width
            decl_body.append(decl("wire", "" if width == 1 else f"[{width-1:<3}:0]",
                                  f"uisa_p2c_p{idx}_final_{fspec.field}", 56))
        decl_body += [
            decl("wire", "[31 :0]", f"uisa_p2c_p{idx}_det_compare_count", 56),
            decl("wire", "[31 :0]", f"uisa_p2c_p{idx}_det_error_count", 56),
            decl("wire", "[31 :0]", f"uisa_p2c_p{idx}_det_type_viol_count", 56),
            decl("wire", "[31 :0]", f"uisa_p2c_p{idx}_det_masked_count", 56),
        ]
    sites.append(Site(
        name="lsiq.rf_dp.decls",
        role="rf_dp",
        anchor=["reg     [162:0]  rf_pipe4_data;"],
        action="after",
        new_lines=wrap_p2c(decl_body, markers, "lsiq.rf_dp.decls"),
    ))

    for pipe in pipes:
        idx = pipe.pipe_idx
        staging = [
            f"// {sp.pass_label}: sibling {w}-bit payload register with identical",
            f"// {pipe.clk} / {pipe.data_enable} qualification as rf_pipe{idx}_data;",
            "// shared gateclk issue enable drives the legacy clock; flush clears",
            "// valid only.",
            f"always @(posedge {pipe.clk} or negedge cpurst_b)",
            "begin",
            "  if(!cpurst_b)",
            f"    {pipe.payload_reg}[{wl}:0]            <= {w}'b0;",
            f"  else if({pipe.data_enable})",
            f"    {pipe.payload_reg}[{wl}:0]            <= {pipe.read_src}[{wl}:0];",
            "  else",
            f"    {pipe.payload_reg}[{wl}:0]            <= {pipe.payload_reg}[{wl}:0];",
            "end",
        ]
        anchor = [
            f"    rf_pipe{idx}_data[LSIQ_WIDTH-1:0]  <= rf_pipe{idx}_data[LSIQ_WIDTH-1:0];",
            "  end",
            "end",
            "",
            "//----------------------------------------------------------",
            "//                Source Pipeline Registers",
        ]
        sites.append(Site(
            name=f"lsiq.rf_dp.pipe{idx}.staging",
            role="rf_dp",
            anchor=anchor,
            action="replace",
            new_lines=[],
            replace_with=anchor[:3] + [""]
            + wrap_p2c(staging, markers, f"lsiq.rf_dp.pipe{idx}.staging")
            + ["", anchor[4], anchor[5]],
        ))

    for pipe in pipes:
        idx = pipe.pipe_idx
        fields = sp.decoded_fields[idx]
        map_mod = f"ct_idu_uop_p{idx}map"
        det_mod = f"ct_idu_uop_p{idx}det"
        up = f"uisa_p2c_p{idx}_uop_"
        fp = f"uisa_p2c_p{idx}_final_"
        body = [
            "//==========================================================",
            f"//  {sp.pass_label}: pipe{idx} P2CX mapper / switch mux / detector",
            "//==========================================================",
            f"assign uisa_p2c_lsiq_pipe{idx}_flush = "
            "rtu_idu_flush_fe || rtu_idu_flush_is;",
            "",
            f"{map_mod}  x_ct_idu_uop_p{idx}map (",
            _lsiq_rf_pconn("p2cx", f"{pipe.payload_reg}[{wl}:0]"),
        ]
        if idx == 4:
            body += [
                _lsiq_rf_pconn("cp0_lsu_fencerw_broad_dis",
                               "cp0_lsu_fencerw_broad_dis"),
                _lsiq_rf_pconn("cp0_lsu_fencei_broad_dis",
                               "cp0_lsu_fencei_broad_dis"),
                _lsiq_rf_pconn("cp0_lsu_tlb_broad_dis",
                               "cp0_lsu_tlb_broad_dis"),
            ]
        for fspec in fields:
            width = fspec.width
            body.append(_lsiq_rf_pconn(
                fspec.field,
                _with_range(f"{up}{fspec.field}", width),
            ))
        body.append(_lsiq_rf_pconn("type_viol", f"uisa_p2c_p{idx}_type_viol"))
        body[-1] = body[-1].rstrip(",")
        body += [
            ");",
            "",
            "`ifdef UISA_P2C_SWITCH",
        ]
        for fspec in fields:
            width = fspec.width
            final_sig = _with_range(f"{fp}{fspec.field}", width)
            uop_sig = _with_range(f"{up}{fspec.field}", width)
            legacy_sig = _with_range(fspec.legacy_expr, width)
            if fspec.override is not None:
                body.append(
                    f"assign {final_sig} = ({fspec.override.predicate}) ? "
                    f"{legacy_sig} : {uop_sig};"
                )
            else:
                body.append(f"assign {final_sig} = {uop_sig};")
        body += ["`else"]
        for fspec in fields:
            width = fspec.width
            final_sig = _with_range(f"{fp}{fspec.field}", width)
            legacy_sig = _with_range(fspec.legacy_expr, width)
            body.append(f"assign {final_sig} = {legacy_sig};")
        body += [
            "`endif",
            "",
            f"{det_mod}  x_ct_idu_uop_p{idx}det (",
            _lsiq_rf_pconn("clk", "forever_cpuclk"),
            _lsiq_rf_pconn("cpurst_b", "cpurst_b"),
            _lsiq_rf_pconn("flush", f"uisa_p2c_lsiq_pipe{idx}_flush"),
            _lsiq_rf_pconn("issue_vld", pipe.inst_vld_strobe),
        ]
        if idx == 4:
            body += [
                _lsiq_rf_pconn("legacy_atomic_pred", "pipe4_decd_atomic"),
                _lsiq_rf_pconn("legacy_inst_type_pred",
                               "pipe4_decd_inst_type[1:0]"),
            ]
        for fspec in fields:
            width = fspec.width
            body += [
                _lsiq_rf_pconn(f"legacy_{fspec.field}",
                               _with_range(fspec.legacy_expr, width)),
                _lsiq_rf_pconn(f"uop_{fspec.field}",
                               _with_range(f"{up}{fspec.field}", width)),
                _lsiq_rf_pconn(f"final_{fspec.field}",
                               _with_range(f"{fp}{fspec.field}", width)),
            ]
        body += [
            _lsiq_rf_pconn("type_viol", f"uisa_p2c_p{idx}_type_viol"),
            _lsiq_rf_pconn("compare_count",
                           f"uisa_p2c_p{idx}_det_compare_count[31:0]"),
            _lsiq_rf_pconn("error_count",
                           f"uisa_p2c_p{idx}_det_error_count[31:0]"),
            _lsiq_rf_pconn("type_viol_count",
                           f"uisa_p2c_p{idx}_det_type_viol_count[31:0]"),
            _lsiq_rf_pconn("masked_count",
                           f"uisa_p2c_p{idx}_det_masked_count[31:0]"),
            ");",
        ]
        body[-2] = body[-2].rstrip(",")
        body += [
            "",
            f"wire _uisa_p2c_rf_p{idx}_unused_ok = &{{1'b0, "
            f"uisa_p2c_p{idx}_det_error_count,",
            f"                                  uisa_p2c_p{idx}_det_compare_count,",
            f"                                  uisa_p2c_p{idx}_det_type_viol_count,",
            f"                                  uisa_p2c_p{idx}_det_masked_count}};",
        ]
        if idx == 3:
            anchor = ["assign pipe3_decd_opcode[31:0]  = rf_pipe3_data[LSIQ_OPCODE:LSIQ_OPCODE-31];"]
        else:
            anchor = ["assign pipe4_decd_dst_preg[6:0]         = rf_pipe4_data[LSIQ_DST_PREG:LSIQ_DST_PREG-6];"]
        sites.append(Site(
            name=f"lsiq.rf_dp.pipe{idx}.mapper_mux_det",
            role="rf_dp",
            anchor=anchor,
            action="after",
            new_lines=wrap_p2c(body, markers,
                               f"lsiq.rf_dp.pipe{idx}.mapper_mux_det"),
        ))

    for pipe in pipes:
        idx = pipe.pipe_idx
        for fspec in sp.decoded_fields[idx]:
            legacy_line = _LSIQ_RF_OUTPUT_LINES[idx][fspec.field]
            new_line = legacy_line.replace(
                f"pipe{idx}_decd_{fspec.field}",
                f"uisa_p2c_p{idx}_final_{fspec.field}",
            )
            assert new_line != legacy_line, fspec.field
            sites.append(Site(
                name=f"lsiq.rf_dp.pipe{idx}.wrap_{fspec.field}",
                role="rf_dp",
                anchor=[legacy_line],
                action="replace",
                new_lines=[],
                replace_with=_ifdef_else_block_p2c(
                    [new_line], [legacy_line], markers,
                    f"lsiq.rf_dp.pipe{idx}.wrap_{fspec.field}",
                ),
            ))
    return sites


def _lsiq_top_sites(markers: bool) -> list[Site]:
    """ct_idu_top.v: LSIQ payload/bypass wiring, rf_dp frame connections and
    ctrl_rf_pipe3/4_inst_vld sources from idu_lsu_rf_pipe3/4_gateclk_sel."""
    sites: list[Site] = []
    wl = 83

    sites.append(Site(
        name="top.p2c.include",
        role="top",
        anchor=["// &ModuleBeg; @24"],
        action="before",
        new_lines=wrap_p2c(['`include "uisa_defs.v"'],
                           markers, "top.p2c.include") + [""],
    ))

    wire_body = [
        decl("wire", _rng(wl), "uisa_p2c_lsiq_bypass", 57),
        decl("wire", _rng(wl), "uisa_p2c_lsiq_create0", 57),
        decl("wire", _rng(wl), "uisa_p2c_lsiq_create1", 57),
        decl("wire", _rng(wl), "uisa_p2c_lsiq_issue_read_pipe3", 57),
        decl("wire", _rng(wl), "uisa_p2c_lsiq_issue_read_pipe4", 57),
    ]
    sites.append(Site(
        name="top.p2c.wires",
        role="top",
        anchor=["wire             dp_biq_create_src0_rdy_for_bypass;"],
        action="before",
        new_lines=wrap_p2c(wire_body, markers, "top.p2c.wires"),
    ))

    sites.append(Site(
        name="top.p2c.is_dp_conns",
        role="top",
        anchor=[
            conn("dp_aiq_sdiq_create1_src_sel", "dp_aiq_sdiq_create1_src_sel"),
            conn("dp_biq_bypass_data", "dp_biq_bypass_data"),
            conn("dp_biq_create0_data", "dp_biq_create0_data"),
            conn("dp_biq_create1_data", "dp_biq_create1_data"),
        ],
        action="after",
        new_lines=wrap_p2c([
            conn("dp_lsiq_bypass_p2c", "uisa_p2c_lsiq_bypass"),
            conn("dp_lsiq_create0_p2c", "uisa_p2c_lsiq_create0"),
            conn("dp_lsiq_create1_p2c", "uisa_p2c_lsiq_create1"),
        ], markers, "top.p2c.is_dp_conns"),
    ))

    lsiq_anchor = [
        conn("lsiq_dp_pipe3_issue_entry", "lsiq_dp_pipe3_issue_entry"),
        conn("lsiq_dp_pipe3_issue_read_data", "lsiq_dp_pipe3_issue_read_data"),
        conn("lsiq_dp_pipe4_issue_entry", "lsiq_dp_pipe4_issue_entry"),
        conn("lsiq_dp_pipe4_issue_read_data", "lsiq_dp_pipe4_issue_read_data"),
    ]
    sites.append(Site(
        name="top.p2c.is_lsiq_conns",
        role="top",
        anchor=lsiq_anchor,
        action="after",
        new_lines=wrap_p2c([
            conn("dp_lsiq_bypass_p2c", "uisa_p2c_lsiq_bypass"),
            conn("dp_lsiq_create0_p2c", "uisa_p2c_lsiq_create0"),
            conn("dp_lsiq_create1_p2c", "uisa_p2c_lsiq_create1"),
            conn("lsiq_dp_pipe3_issue_read_p2c",
                 "uisa_p2c_lsiq_issue_read_pipe3"),
            conn("lsiq_dp_pipe4_issue_read_p2c",
                 "uisa_p2c_lsiq_issue_read_pipe4"),
        ], markers, "top.p2c.is_lsiq_conns"),
    ))

    rf_anchor = [
        conn("lsiq_dp_pipe3_issue_entry", "lsiq_dp_pipe3_issue_entry",
             port_w=39, sig_w=38),
        conn("lsiq_dp_pipe3_issue_read_data", "lsiq_dp_pipe3_issue_read_data",
             port_w=39, sig_w=38),
        conn("lsiq_dp_pipe4_issue_entry", "lsiq_dp_pipe4_issue_entry",
             port_w=39, sig_w=38),
        conn("lsiq_dp_pipe4_issue_read_data", "lsiq_dp_pipe4_issue_read_data",
             port_w=39, sig_w=38),
    ]
    sites.append(Site(
        name="top.p2c.rf_dp_conns",
        role="top",
        anchor=rf_anchor,
        action="after",
        new_lines=wrap_p2c([
            conn("lsiq_dp_pipe3_issue_read_p2c",
                 "uisa_p2c_lsiq_issue_read_pipe3", port_w=39, sig_w=38),
            conn("lsiq_dp_pipe4_issue_read_p2c",
                 "uisa_p2c_lsiq_issue_read_pipe4", port_w=39, sig_w=38),
            conn("ctrl_rf_pipe3_inst_vld", "idu_lsu_rf_pipe3_gateclk_sel",
                 port_w=39, sig_w=38),
            conn("ctrl_rf_pipe4_inst_vld", "idu_lsu_rf_pipe4_gateclk_sel",
                 port_w=39, sig_w=38),
        ], markers, "top.p2c.rf_dp_conns"),
    ))

    proj_body = [
        "// Pass 2c LSIQ reuses the shared Pass 2b 84-bit P2BX projection",
        "// (uisa_p2b_ir0..3); P2C only adds LSIQ transport wiring above.",
        "wire _uisa_p2c_lsiq_unused_ok = &{1'b0, uisa_p2c_lsiq_bypass,",
        "                                  uisa_p2c_lsiq_create0,",
        "                                  uisa_p2c_lsiq_create1,",
        "                                  uisa_p2c_lsiq_issue_read_pipe3,",
        "                                  uisa_p2c_lsiq_issue_read_pipe4};",
    ]
    sites.append(Site(
        name="top.p2c.projection",
        role="top",
        anchor=["// &ModuleEnd; @269"],
        action="before",
        new_lines=wrap_p2c(proj_body, markers, "top.p2c.projection") + [""],
    ))
    return sites

# ---------------------------------------------------------------------------
# Pass 2d VIQ0/VIQ1 transport generation (P2DX over frozen 84-bit P2BX)
# ---------------------------------------------------------------------------

def wrap_p2d(body: Sequence[str], markers: bool, site_name: str) -> list[str]:
    return wrap_ifdef(body, markers, site_name, guard="UISA_P2D")


def _ifdef_else_block_p2d(new_body: Sequence[str], legacy_lines: Sequence[str],
                          markers: bool, site_name: str) -> list[str]:
    out = ["`ifdef UISA_P2D"]
    if markers:
        out.append(
            "// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
            f"site={site_name}"
        )
    out.extend(new_body)
    if markers:
        out.append(f"// END-DO-NOT-EDIT site={site_name}")
    out.append("`else")
    out.extend(legacy_lines)
    out.append("`endif")
    return out


def _xfill(w: int) -> str:
    return "{" + str(w) + "{1'bx}}"


def _repl(w: int, expr: str) -> str:
    return "{" + str(w) + "{" + expr + "}}"


def _viq_stem(sp: QueueSpec) -> str:
    """VIQ0/VIQ1 macro stem (legacy_width_macro without _WIDTH)."""
    return sp.legacy_width_macro.replace("_WIDTH", "")


def _viq_dp_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_is_dp.v: VIQX 4->2 create p2d mux (all 4 sel legal), gated
    create p2d outputs, ungated create0 bypass p2d, is_mux/bypass_src
    pairing assertions."""
    p = sp.prefix
    idx = sp.queue_index
    pipe = sp.pipe_idx
    w = sp.width
    wl = sp.width_last
    sites: list[Site] = []

    # 1. module port list (append before existing tail anchor)
    sites.append(Site(
        name=f"{p}.dp.port_list",
        role="dp",
        anchor=["  viq1_viq_create0_entry,"],
        action="before",
        new_lines=wrap_p2d([
            f"  dp_{p}_bypass_p2d,",
            f"  dp_{p}_create0_p2d,",
            f"  dp_{p}_create1_p2d,",
        ], markers, f"{p}.dp.port_list"),
    ))

    # 2. output declarations
    sites.append(Site(
        name=f"{p}.dp.outputs",
        role="dp",
        anchor=[f"output  {sp.legacy_range}  dp_{p}_create1_data;"],
        action="after",
        new_lines=wrap_p2d([
            decl("output", _rng(wl), f"dp_{p}_bypass_p2d", 57),
            decl("output", _rng(wl), f"dp_{p}_create0_p2d", 57),
            decl("output", _rng(wl), f"dp_{p}_create1_p2d", 57),
        ], markers, f"{p}.dp.outputs"),
    ))

    # 3. internal declarations
    decl_body = [
        decl("reg", _rng(wl), f"is_{p}_create0_p2d", 57),
        decl("reg", _rng(wl), f"is_{p}_create1_p2d", 57),
        decl("wire", _rng(wl), f"uisa_p2d_{p}_ismux_exp0", 57),
        decl("wire", _rng(wl), f"uisa_p2d_{p}_ismux_exp1", 57),
        decl("wire", "", f"uisa_p2d_{p}_ismux_clr", 57),
        decl("wire", "", f"uisa_p2d_{p}_ismux_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_ismux_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_ismux_count", 57),
        decl("wire", "", f"uisa_p2d_{p}_bypass_src_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_bypass_src_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_bypass_src_count", 57),
    ]
    sites.append(Site(
        name=f"{p}.dp.decls",
        role="dp",
        anchor=[f"reg     [270:0]  is_{p}_create0_data;"],
        action="after",
        new_lines=wrap_p2d(decl_body, markers, f"{p}.dp.decls"),
    ))

    # 4. create mux / gated output / bypass / assertions
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: sibling {w}-bit P2DX payload through the 4->2 {p.upper()}",
        "//  create selection muxes (same ctrl_dp_is_dis_viq*_create0/1_sel;",
        "//  all 4 selector values legal, matching legacy).",
        "//  Create data outputs are gateclk gated; the bypass payload is the",
        "//  UNGATED create0 sibling projection (contract §3.2).",
        "//----------------------------------------------------------",
    ]
    for cp in ("create0", "create1"):
        target = f"is_{p}_{cp}_p2d"
        body += [
            "always @( is_inst0_read_p2b[83:0]",
            "       or is_inst1_read_p2b[83:0]",
            "       or is_inst2_read_p2b[83:0]",
            "       or is_inst3_read_p2b[83:0]",
            f"       or ctrl_dp_is_dis_{p}_{cp}_sel[1:0])",
            "begin",
            f"  case(ctrl_dp_is_dis_{p}_{cp}_sel[1:0])",
        ]
        for i in range(4):
            body.append(
                f"    2'd{i}: {target}[{wl}:0] = is_inst{i}_read_p2b[{wl}:0];"
            )
        body += [
            f"    default: {target}[{wl}:0] = {_xfill(w)};",
            "  endcase",
            "end",
        ]
    body += [
        "",
        f"assign dp_{p}_create0_p2d[{wl}:0] = "
        f"{_repl(w, f'ctrl_{p}_create0_gateclk_en')}",
        f"                                   & is_{p}_create0_p2d[{wl}:0];",
        f"assign dp_{p}_create1_p2d[{wl}:0] = "
        f"{_repl(w, f'ctrl_{p}_create1_gateclk_en')}",
        f"                                   & is_{p}_create1_p2d[{wl}:0];",
        f"assign dp_{p}_bypass_p2d[{wl}:0] = is_{p}_create0_p2d[{wl}:0];",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=is_mux",
        "//  payload source slot == legacy create0/1 selection slot",
        "//----------------------------------------------------------",
    ]
    for sel, exp in (("create0", "exp0"), ("create1", "exp1")):
        body.append(f"assign uisa_p2d_{p}_ismux_{exp}[{wl}:0] =")
        for i in range(4):
            body.append(
                f"        (ctrl_dp_is_dis_{p}_{sel}_sel[1:0] == 2'd{i}) ? "
                f"is_inst{i}_read_p2b[{wl}:0] :"
            )
        body.append(f"        is_inst3_read_p2b[{wl}:0];")
    body += [
        f"assign uisa_p2d_{p}_ismux_clr = rtu_idu_flush_fe || rtu_idu_flush_is;",
        f"assign uisa_p2d_{p}_ismux_bad = !uisa_p2d_{p}_ismux_clr && (",
        f"        (ctrl_{p}_create0_dp_en && (is_{p}_create0_p2d[{wl}:0] !== "
        f"uisa_p2d_{p}_ismux_exp0[{wl}:0]))",
        f"     || (ctrl_{p}_create1_dp_en && (is_{p}_create1_p2d[{wl}:0] !== "
        f"uisa_p2d_{p}_ismux_exp1[{wl}:0])));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_pair_ismux_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_pair_ismux_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_ismux_bad) begin",
        f"      uisa_p2d_{p}_pair_ismux_err[31:0] <= "
        f"uisa_p2d_{p}_pair_ismux_err[31:0] + 32'b1;",
        f"      if(uisa_p2d_{p}_pair_ismux_err[31:0] < 32'd64)",
        f'        $display("UISA_P2DPAIR VIOLATION queue={p} pipe={pipe} '
        'site=is_mux errors=%0d sel0=%0d sel1=%0d",',
        f"               uisa_p2d_{p}_pair_ismux_err[31:0],",
        f"               ctrl_dp_is_dis_{p}_create0_sel[1:0],",
        f"               ctrl_dp_is_dis_{p}_create1_sel[1:0]);",
        "    end",
        "    else",
        f"      uisa_p2d_{p}_pair_ismux_err[31:0] <= "
        f"uisa_p2d_{p}_pair_ismux_err[31:0];",
        f"    if(!uisa_p2d_{p}_ismux_clr && "
        f"(ctrl_{p}_create0_dp_en || ctrl_{p}_create1_dp_en))",
        f"      uisa_p2d_{p}_pair_ismux_count[31:0] <= "
        f"uisa_p2d_{p}_pair_ismux_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_pair_ismux_count[31:0] <= "
        f"uisa_p2d_{p}_pair_ismux_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=bypass_src",
        "//  bypass payload == UNGATED create0 sibling projection (same cycle)",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_bypass_src_bad = !uisa_p2d_{p}_ismux_clr",
        f"        && (dp_{p}_bypass_p2d[{wl}:0] !== is_{p}_create0_p2d[{wl}:0]);",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_pair_bypass_src_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_pair_bypass_src_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_bypass_src_bad)",
        f"      uisa_p2d_{p}_pair_bypass_src_err[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_src_err[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_pair_bypass_src_err[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_src_err[31:0];",
        f"    if(!uisa_p2d_{p}_ismux_clr && "
        f"(ctrl_{p}_create0_dp_en || ctrl_{p}_create1_dp_en))",
        f"      uisa_p2d_{p}_pair_bypass_src_count[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_src_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_pair_bypass_src_count[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_src_count[31:0];",
        "  end",
        "end",
        "",
        "final begin",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=is_mux '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_pair_ismux_count[31:0], "
        f"uisa_p2d_{p}_pair_ismux_err[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=bypass_src '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_pair_bypass_src_count[31:0], "
        f"uisa_p2d_{p}_pair_bypass_src_err[31:0]);",
        "end",
    ]
    sites.append(Site(
        name=f"{p}.dp.create_mux",
        role="dp",
        anchor=[
            "//----------------------------------------------------------",
            f"//                  Create Data for VIQ{idx}",
        ],
        action="before",
        new_lines=wrap_p2d(body, markers, f"{p}.dp.create_mux") + [""],
    ))
    return sites


def _viq_entry_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_is_viqX_entry.v: P2DX sibling capture (create_clk/x_create_dp_en),
    read assign, entry/freeze/stable pairing assertions and counter ports."""
    p = sp.prefix
    pipe = sp.pipe_idx
    w = sp.width
    wl = sp.width_last
    stem = _viq_stem(sp)
    cnt_ports = (
        f"uisa_p2d_{p}_entry_cnt_o",
        f"uisa_p2d_{p}_entry_err_o",
        f"uisa_p2d_{p}_freeze_cnt_o",
        f"uisa_p2d_{p}_freeze_err_o",
        f"uisa_p2d_{p}_stable_cnt_o",
        f"uisa_p2d_{p}_stable_err_o",
    )
    sites: list[Site] = []

    ports = ["  x_create_p2d,", "  x_read_p2d,"] + [
        f"  {n}," for n in cnt_ports
    ]
    sites.append(Site(
        name=f"{p}.entry.port_list",
        role="entry",
        anchor=["  x_rdy,", "  x_read_data,"],
        action="replace",
        new_lines=[],
        replace_with=["  x_rdy,", "  x_read_data,"]
        + wrap_p2d(ports, markers, f"{p}.entry.port_list"),
    ))

    sites.append(Site(
        name=f"{p}.entry.inputs",
        role="entry",
        anchor=[f"input   {sp.legacy_range}  x_create_data;"],
        action="after",
        new_lines=wrap_p2d([
            decl("input", _rng(wl), "x_create_p2d", 57),
        ], markers, f"{p}.entry.inputs"),
    ))

    out_body = [decl("output", _rng(wl), "x_read_p2d", 57)]
    out_body += [decl("output", "[31 :0]", n, 57) for n in cnt_ports]
    sites.append(Site(
        name=f"{p}.entry.outputs",
        role="entry",
        anchor=[f"output  {sp.legacy_range}  x_read_data;"],
        action="after",
        new_lines=wrap_p2d(out_body, markers, f"{p}.entry.outputs"),
    ))

    reg_body = [
        decl("reg", _rng(wl), "p2d", 57),
        decl("reg", _rng(wl), f"uisa_p2d_{p}_entry_prev_p2d", 57),
        decl("reg", "", f"uisa_p2d_{p}_entry_prev_en", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_entry_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_entry_count", 57),
        decl("reg", _rng(wl), f"uisa_p2d_{p}_stable_prev_p2d", 57),
        decl("reg", "", f"uisa_p2d_{p}_stable_prev_hold", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_stable_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_stable_count", 57),
        decl("reg", _rng(wl), f"uisa_p2d_{p}_freeze_prev_p2d", 57),
        decl("reg", "", f"uisa_p2d_{p}_freeze_prev_hold", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_freeze_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_freeze_count", 57),
    ]
    sites.append(Site(
        name=f"{p}.entry.regs",
        role="entry",
        anchor=["reg     [31 :0]  opcode;"],
        action="after",
        new_lines=wrap_p2d(reg_body, markers, f"{p}.entry.regs"),
    ))

    staging_body = [
        f"// {sp.pass_label}: sibling {w}-bit P2DX payload register with identical",
        "// create_clk / x_create_dp_en qualification as opcode; flush clears",
        "// valid only (data holds).",
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    p2d[{wl}:0]       <= {w}'b0;",
        "  else if(x_create_dp_en)",
        f"    p2d[{wl}:0]       <= x_create_p2d[{wl}:0];",
        "  else",
        f"    p2d[{wl}:0]       <= p2d[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name=f"{p}.entry.staging",
        role="entry",
        anchor=["//rename for read output"],
        action="before",
        new_lines=wrap_p2d(staging_body, markers, f"{p}.entry.staging") + [""],
    ))

    body = [
        f"assign x_read_p2d[{wl}:0] = p2d[{wl}:0];",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=entry",
        "//  payload captured on exactly the opcode x_create_dp_en enable",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_entry_prev_en     <= 1'b0;",
        f"    uisa_p2d_{p}_entry_prev_p2d    <= {w}'b0;",
        f"    uisa_p2d_{p}_entry_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_entry_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_entry_prev_en",
        f"       && (p2d[{wl}:0] !== uisa_p2d_{p}_entry_prev_p2d[{wl}:0])) begin",
        f"      uisa_p2d_{p}_entry_err[31:0] <= "
        f"uisa_p2d_{p}_entry_err[31:0] + 32'b1;",
        f"      if(uisa_p2d_{p}_entry_err[31:0] < 32'd64)",
        f'        $display("UISA_P2DPAIR VIOLATION queue={p} pipe={pipe} '
        'site=entry errors=%0d got=%h exp=%h",',
        f"                 uisa_p2d_{p}_entry_err[31:0], p2d[{wl}:0],",
        f"                 uisa_p2d_{p}_entry_prev_p2d[{wl}:0]);",
        "    end",
        "    else",
        f"      uisa_p2d_{p}_entry_err[31:0] <= uisa_p2d_{p}_entry_err[31:0];",
        f"    uisa_p2d_{p}_entry_prev_en  <= x_create_dp_en;",
        f"    uisa_p2d_{p}_entry_prev_p2d <= x_create_p2d[{wl}:0];",
        "    if(x_create_dp_en)",
        f"      uisa_p2d_{p}_entry_count[31:0] <= "
        f"uisa_p2d_{p}_entry_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_entry_count[31:0] <= uisa_p2d_{p}_entry_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=stable",
        "//  payload stable while vld && !x_create_dp_en",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_stable_prev_hold <= 1'b0;",
        f"    uisa_p2d_{p}_stable_prev_p2d  <= {w}'b0;",
        f"    uisa_p2d_{p}_stable_err[31:0] <= 32'b0;",
        f"    uisa_p2d_{p}_stable_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_stable_prev_hold",
        f"       && (p2d[{wl}:0] !== uisa_p2d_{p}_stable_prev_p2d[{wl}:0])) begin",
        f"      uisa_p2d_{p}_stable_err[31:0] <= "
        f"uisa_p2d_{p}_stable_err[31:0] + 32'b1;",
        f"      if(uisa_p2d_{p}_stable_err[31:0] < 32'd64)",
        f'        $display("UISA_P2DPAIR VIOLATION queue={p} pipe={pipe} '
        'site=stable errors=%0d got=%h exp=%h",',
        f"                 uisa_p2d_{p}_stable_err[31:0], p2d[{wl}:0],",
        f"                 uisa_p2d_{p}_stable_prev_p2d[{wl}:0]);",
        "    end",
        "    else",
        f"      uisa_p2d_{p}_stable_err[31:0] <= uisa_p2d_{p}_stable_err[31:0];",
        f"    uisa_p2d_{p}_stable_prev_hold <= vld && !x_create_dp_en;",
        f"    uisa_p2d_{p}_stable_prev_p2d  <= p2d[{wl}:0];",
        "    if(vld && !x_create_dp_en)",
        f"      uisa_p2d_{p}_stable_count[31:0] <= "
        f"uisa_p2d_{p}_stable_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_stable_count[31:0] <= "
        f"uisa_p2d_{p}_stable_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=freeze",
        "//  read payload stable while frozen (no create / frz_clr)",
        "//----------------------------------------------------------",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_freeze_prev_hold <= 1'b0;",
        f"    uisa_p2d_{p}_freeze_prev_p2d  <= {w}'b0;",
        f"    uisa_p2d_{p}_freeze_err[31:0] <= 32'b0;",
        f"    uisa_p2d_{p}_freeze_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_freeze_prev_hold",
        f"       && (p2d[{wl}:0] !== uisa_p2d_{p}_freeze_prev_p2d[{wl}:0])) begin",
        f"      uisa_p2d_{p}_freeze_err[31:0] <= "
        f"uisa_p2d_{p}_freeze_err[31:0] + 32'b1;",
        f"      if(uisa_p2d_{p}_freeze_err[31:0] < 32'd64)",
        f'        $display("UISA_P2DPAIR VIOLATION queue={p} pipe={pipe} '
        'site=freeze errors=%0d got=%h exp=%h",',
        f"                 uisa_p2d_{p}_freeze_err[31:0], p2d[{wl}:0],",
        f"                 uisa_p2d_{p}_freeze_prev_p2d[{wl}:0]);",
        "    end",
        "    else",
        f"      uisa_p2d_{p}_freeze_err[31:0] <= uisa_p2d_{p}_freeze_err[31:0];",
        f"    uisa_p2d_{p}_freeze_prev_hold <= frz && !x_create_en && "
        f"!x_create_dp_en && !x_frz_clr;",
        f"    uisa_p2d_{p}_freeze_prev_p2d  <= p2d[{wl}:0];",
        "    if(frz && !x_create_en && !x_create_dp_en)",
        f"      uisa_p2d_{p}_freeze_count[31:0] <= "
        f"uisa_p2d_{p}_freeze_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_freeze_count[31:0] <= "
        f"uisa_p2d_{p}_freeze_count[31:0];",
        "  end",
        "end",
        "",
        f"assign {cnt_ports[0]}[31:0] = uisa_p2d_{p}_entry_count[31:0];",
        f"assign {cnt_ports[1]}[31:0] = uisa_p2d_{p}_entry_err[31:0];",
        f"assign {cnt_ports[2]}[31:0] = uisa_p2d_{p}_freeze_count[31:0];",
        f"assign {cnt_ports[3]}[31:0] = uisa_p2d_{p}_freeze_err[31:0];",
        f"assign {cnt_ports[4]}[31:0] = uisa_p2d_{p}_stable_count[31:0];",
        f"assign {cnt_ports[5]}[31:0] = uisa_p2d_{p}_stable_err[31:0];",
    ]
    sites.append(Site(
        name=f"{p}.entry.read_and_pair",
        role="entry",
        anchor=[f"assign x_read_data[{stem}_VL:{stem}_VL-7]"
                f"               = vl[7:0];"],
        action="after",
        new_lines=wrap_p2d(body, markers, f"{p}.entry.read_and_pair"),
    ))
    return sites


def _viq_iq_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_is_viqX.v: single 8:1 issue mux, 8 entry create selectors,
    per-entry connections, pairing assertions (issue/bypass/create/entry/
    freeze/stable/replay/lch_rdy_hold/dlb_cnt/stall_hold/vdiv_gate/flush_cnt)
    and Q8/Q9 pure-observation counters."""
    p = sp.prefix
    idx = sp.queue_index
    pipe = sp.pipe_idx
    w = sp.width
    wl = sp.width_last
    n = sp.entries
    stem = _viq_stem(sp)
    # LCH_RDY_VIQ0/VIQ1 live in the legacy payload bits [134:119] in both
    # VIQ0 (151-bit) and VIQ1 (150-bit); these bounds are module-local
    # parameters in the entry module, so use the fixed slice here.
    lch_slice = f"{p}_dp_issue_read_data[134:119]"
    lch_exp = (f"({p}_create_bypass_empty ? "
               f"dp_{p}_bypass_data[134:119]"
               f" : {p}_entry_read_data[134:119])")
    sites: list[Site] = []

    # 1. module port list
    sites.append(Site(
        name=f"{p}.port_list",
        role="iq",
        anchor=[f"  {p}_dp_issue_read_data,"],
        action="after",
        new_lines=wrap_p2d([
            f"  dp_{p}_bypass_p2d,",
            f"  dp_{p}_create0_p2d,",
            f"  dp_{p}_create1_p2d,",
            f"  {p}_dp_issue_read_p2d,",
        ], markers, f"{p}.port_list"),
    ))

    # 2. input declarations
    sites.append(Site(
        name=f"{p}.inputs",
        role="iq",
        anchor=[f"input   {sp.legacy_range}  dp_{p}_bypass_data;"],
        action="after",
        new_lines=wrap_p2d([
            decl("input", _rng(wl), f"dp_{p}_bypass_p2d", 57),
            decl("input", _rng(wl), f"dp_{p}_create0_p2d", 57),
            decl("input", _rng(wl), f"dp_{p}_create1_p2d", 57),
        ], markers, f"{p}.inputs"),
    ))

    # 3. output declaration
    sites.append(Site(
        name=f"{p}.outputs",
        role="iq",
        anchor=[f"output  {sp.legacy_range}  {p}_dp_issue_read_data;"],
        action="after",
        new_lines=wrap_p2d([
            decl("output", _rng(wl), f"{p}_dp_issue_read_p2d", 57),
        ], markers, f"{p}.outputs"),
    ))

    # 4. reg/wire declarations
    decl_body: list[str] = []
    for i in range(n):
        decl_body.append(decl("reg", _rng(wl), f"{p}_entry{i}_create_p2d", 57))
    decl_body.append(decl("reg", _rng(wl), f"{p}_entry_read_p2d", 57))
    for i in range(n):
        decl_body.append(decl("wire", _rng(wl), f"{p}_entry{i}_read_p2d", 57))
    for i in range(n):
        for tail in ("entry_cnt", "entry_err", "freeze_cnt", "freeze_err",
                     "stable_cnt", "stable_err"):
            decl_body.append(decl("wire", "[31 :0]",
                                  f"{p}_entry{i}_uisa_{tail}", 57))
    decl_body += [
        decl("reg", _rng(wl), f"uisa_p2d_{p}_issue_exp", 57),
        decl("wire", "", f"uisa_p2d_{p}_pair_clr", 57),
        decl("wire", "", f"uisa_p2d_{p}_pair_issue_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_issue_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_issue_count", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_issue_via_bypass", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_issue_via_entry", 57),
        decl("wire", "", f"uisa_p2d_{p}_pair_bypass_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_bypass_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_bypass_count", 57),
        decl("wire", "", f"uisa_p2d_{p}_create_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_create_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_create_count", 57),
        decl("wire", "[7  :0]", f"uisa_p2d_{p}_replay_ev", 57),
        decl("reg", "[7  :0]", f"uisa_p2d_{p}_replay_seen", 57),
        decl("wire", "", f"uisa_p2d_{p}_pair_replay_hit", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_replay_count", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_pair_replay_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_q9_trig_cnt", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_q9_conflict_cnt", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_q9_cnt9_cnt", 57),
        decl("wire", "", f"uisa_p2d_{p}_lch_rdy_hold_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_lch_rdy_hold_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_lch_rdy_hold_count", 57),
        decl("wire", "", f"uisa_p2d_{p}_dlb_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_dlb_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_dlb_count", 57),
        decl("wire", "", f"uisa_p2d_{p}_stall_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_stall_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_stall_count", 57),
        decl("reg", "", f"uisa_p2d_{p}_flush_prev", 57),
        decl("wire", "", f"uisa_p2d_{p}_flush_bad", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_flush_err", 57),
        decl("reg", "[31 :0]", f"uisa_p2d_{p}_flush_count", 57),
    ]
    if pipe == 6:
        decl_body += [
            decl("wire", "", f"uisa_p2d_{p}_vdiv_bad", 57),
            decl("reg", "[31 :0]", f"uisa_p2d_{p}_vdiv_err", 57),
            decl("reg", "[31 :0]", f"uisa_p2d_{p}_vdiv_count", 57),
        ]
    sites.append(Site(
        name=f"{p}.decls",
        role="iq",
        anchor=[f"reg     {sp.legacy_range}  {p}_entry0_create_data;"],
        action="after",
        new_lines=wrap_p2d(decl_body, markers, f"{p}.decls"),
    ))

    # 5. per-entry create payload selectors
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: {n} entry create payload selectors mirroring the",
        "//  legacy create_data mux (same entry_create_sel per entry;",
        "//  create0 low-address / create1 high-address polarity segmented).",
        "//----------------------------------------------------------",
    ]
    for i in range(n):
        body += [
            f"always @( {p}_entry_create_sel[{i}]",
            f"       or dp_{p}_create1_p2d[{wl}:0]",
            f"       or dp_{p}_create0_p2d[{wl}:0])",
            "begin",
            f"  if(!{p}_entry_create_sel[{i}])",
            f"    {p}_entry{i}_create_p2d[{wl}:0] = dp_{p}_create0_p2d[{wl}:0];",
            "  else",
            f"    {p}_entry{i}_create_p2d[{wl}:0] = dp_{p}_create1_p2d[{wl}:0];",
            "end",
        ]
    sites.append(Site(
        name=f"{p}.create_sels",
        role="iq",
        anchor=["//----------------entry0 flop create signals----------------"],
        action="before",
        new_lines=wrap_p2d(body, markers, f"{p}.create_sels") + [""],
    ))

    # 6. issue mux + pairing assertions + Q8/Q9 counters + FINAL lines
    body = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: sibling {w}-bit single 8:1 issue read mux +",
        "//  empty-queue create->issue bypass payload (same entry_issue_en /",
        "//  create_bypass_empty select as legacy).",
        "//----------------------------------------------------------",
    ]
    sens = [f"       or {p}_entry{i}_read_p2d[{wl}:0]" for i in range(n)]
    sel = f"       or {p}_entry_issue_en[7:0])"
    body.append(f"always @( {p}_entry0_read_p2d[{wl}:0]")
    body += sens[1:] + [sel, "begin",
                        f"  case ({p}_entry_issue_en[7:0])"]
    for i in range(n):
        body.append(
            f"    8'h{1 << i:02x}: {p}_entry_read_p2d[{wl}:0] = "
            f"{p}_entry{i}_read_p2d[{wl}:0];"
        )
    body += [
        f"    default: {p}_entry_read_p2d[{wl}:0] = {_xfill(w)};",
        "  endcase",
        "end",
        "",
        f"assign {p}_dp_issue_read_p2d[{wl}:0] =",
        f"         ({p}_create_bypass_empty)",
        f"         ? dp_{p}_bypass_p2d[{wl}:0]",
        f"         : {p}_entry_read_p2d[{wl}:0];",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=issue",
        f"//  issue payload == entry selected by {p}_entry_issue_en",
        "//  (or bypass payload when create_bypass_empty)",
        "//----------------------------------------------------------",
        f"always @( {p}_entry0_read_p2d[{wl}:0]",
    ]
    body += sens[1:] + [
        sel,
        "begin",
        f"  case ({p}_entry_issue_en[7:0])",
    ]
    for i in range(n):
        body.append(
            f"    8'h{1 << i:02x}: uisa_p2d_{p}_issue_exp[{wl}:0] = "
            f"{p}_entry{i}_read_p2d[{wl}:0];"
        )
    body += [
        f"    default: uisa_p2d_{p}_issue_exp[{wl}:0] = {_xfill(w)};",
        "  endcase",
        "end",
        "",
        f"assign uisa_p2d_{p}_pair_clr = rtu_idu_flush_fe || "
        "rtu_idu_flush_is || rtu_yy_xx_flush;",
        f"assign uisa_p2d_{p}_pair_issue_bad = !uisa_p2d_{p}_pair_clr "
        f"&& {p}_xx_issue_en",
        f"        && ({p}_dp_issue_read_p2d[{wl}:0] !==",
        f"            ({p}_create_bypass_empty ? dp_{p}_bypass_p2d[{wl}:0]",
        f"                                     : uisa_p2d_{p}_issue_exp[{wl}:0]));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_pair_issue_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_pair_issue_count[31:0] <= 32'b0;",
        f"    uisa_p2d_{p}_pair_issue_via_bypass[31:0] <= 32'b0;",
        f"    uisa_p2d_{p}_pair_issue_via_entry[31:0]  <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_pair_issue_bad) begin",
        f"      uisa_p2d_{p}_pair_issue_err[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_err[31:0] + 32'b1;",
        f"      if(uisa_p2d_{p}_pair_issue_err[31:0] < 32'd64)",
        f'        $display("UISA_P2DPAIR VIOLATION queue={p} pipe={pipe} '
        'site=issue errors=%0d sel=%h",',
        f"                 uisa_p2d_{p}_pair_issue_err[31:0], "
        f"{p}_entry_issue_en[7:0]);",
        "    end",
        "    else",
        f"      uisa_p2d_{p}_pair_issue_err[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_err[31:0];",
        f"    if(!uisa_p2d_{p}_pair_clr && {p}_xx_issue_en) begin",
        f"      uisa_p2d_{p}_pair_issue_count[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_count[31:0] + 32'b1;",
        f"      if({p}_create_bypass_empty)",
        f"        uisa_p2d_{p}_pair_issue_via_bypass[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_via_bypass[31:0] + 32'b1;",
        "      else",
        f"        uisa_p2d_{p}_pair_issue_via_entry[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_via_entry[31:0] + 32'b1;",
        "    end",
        "    else begin",
        f"      uisa_p2d_{p}_pair_issue_count[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_count[31:0];",
        f"      uisa_p2d_{p}_pair_issue_via_bypass[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_via_bypass[31:0];",
        f"      uisa_p2d_{p}_pair_issue_via_entry[31:0] <= "
        f"uisa_p2d_{p}_pair_issue_via_entry[31:0];",
        "    end",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=bypass",
        "//  bypass_empty && bypass_en -> issue payload == bypass payload",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_pair_bypass_bad = !uisa_p2d_{p}_pair_clr",
        f"        && {p}_create_bypass_empty && {p}_bypass_en",
        f"        && ({p}_dp_issue_read_p2d[{wl}:0] !== "
        f"dp_{p}_bypass_p2d[{wl}:0]);",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_pair_bypass_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_pair_bypass_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_pair_bypass_bad) begin",
        f"      uisa_p2d_{p}_pair_bypass_err[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_err[31:0] + 32'b1;",
        f"      if(uisa_p2d_{p}_pair_bypass_err[31:0] < 32'd64)",
        f'        $display("UISA_P2DPAIR VIOLATION queue={p} pipe={pipe} '
        'site=bypass errors=%0d bypass=%h",',
        f"                 uisa_p2d_{p}_pair_bypass_err[31:0], "
        f"{p}_dp_issue_read_p2d[{wl}:0]);",
        "    end",
        "    else",
        f"      uisa_p2d_{p}_pair_bypass_err[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_err[31:0];",
        f"    if(!uisa_p2d_{p}_pair_clr && {p}_create_bypass_empty "
        f"&& {p}_bypass_en)",
        f"      uisa_p2d_{p}_pair_bypass_count[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_pair_bypass_count[31:0] <= "
        f"uisa_p2d_{p}_pair_bypass_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=create",
        "//  entry_create_dp_en -> create payload == create_sel ? create1 : create0",
        "//  (Q8: create0_in/create1_in are NOT assumed mutually exclusive)",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_create_bad = !uisa_p2d_{p}_pair_clr && (",
    ]
    for i in range(n):
        body.append(
            f"    ({p}_entry_create_dp_en[{i}] && "
            f"({p}_entry{i}_create_p2d[{wl}:0] !== "
            f"({p}_entry_create_sel[{i}] ? dp_{p}_create1_p2d[{wl}:0] : "
            f"dp_{p}_create0_p2d[{wl}:0])))"
            + (" ||" if i != n - 1 else ");")
        )
    body += [
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_create_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_create_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_create_bad) begin",
        f"      uisa_p2d_{p}_create_err[31:0] <= "
        f"uisa_p2d_{p}_create_err[31:0] + 32'b1;",
        f"      if(uisa_p2d_{p}_create_err[31:0] < 32'd64)",
        f'        $display("UISA_P2DPAIR VIOLATION queue={p} pipe={pipe} '
        'site=create errors=%0d",',
        f"                 uisa_p2d_{p}_create_err[31:0]);",
        "    end",
        "    else",
        f"      uisa_p2d_{p}_create_err[31:0] <= uisa_p2d_{p}_create_err[31:0];",
        f"    if(!uisa_p2d_{p}_pair_clr && (|{p}_entry_create_dp_en[7:0]))",
        f"      uisa_p2d_{p}_create_count[31:0] <= "
        f"uisa_p2d_{p}_create_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_create_count[31:0] <= "
        f"uisa_p2d_{p}_create_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 replay evidence: queue={p} pipe={pipe} site=replay",
        "//  Proxy: per-entry sticky bit set on frozen observation,",
        "//  launch-fail clear or create-freeze; cleared on create/flush/issue.",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_replay_ev[7:0] = {{",
    ]
    for i in range(n - 1, -1, -1):
        suffix = "," if i != 0 else ""
        body.append(
            f"  ({p}_entry{i}_frz_clr || ({p}_entry{i}_vld && "
            f"!{p}_entry{i}_vld_with_frz)){suffix}"
        )
    body += [
        "};",
        f"assign uisa_p2d_{p}_pair_replay_hit = !uisa_p2d_{p}_pair_clr "
        f"&& {p}_xx_issue_en",
        f"        && (|({p}_entry_issue_en[7:0] & "
        f"uisa_p2d_{p}_replay_seen[7:0]));",
        "",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_replay_seen[7:0]       <= 8'b0;",
        f"    uisa_p2d_{p}_pair_replay_count[31:0] <= 32'b0;",
        f"    uisa_p2d_{p}_pair_replay_err[31:0]   <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_pair_clr)",
        f"      uisa_p2d_{p}_replay_seen[7:0] <= 8'b0;",
        "    else",
        f"      uisa_p2d_{p}_replay_seen[7:0] <=",
        f"        ( (uisa_p2d_{p}_replay_seen[7:0]",
        f"           & ~{p}_entry_create_en[7:0]",
        f"           & ~({p}_entry_issue_en[7:0] & "
        f"uisa_p2d_{p}_replay_seen[7:0]))",
        f"        | (uisa_p2d_{p}_replay_ev[7:0]",
        f"           & ~{p}_entry_create_en[7:0]",
        f"           & ~{p}_entry_issue_en[7:0]) );",
        f"    if(uisa_p2d_{p}_pair_replay_hit)",
        f"      uisa_p2d_{p}_pair_replay_count[31:0] <= "
        f"uisa_p2d_{p}_pair_replay_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_pair_replay_count[31:0] <= "
        f"uisa_p2d_{p}_pair_replay_count[31:0];",
        f"    uisa_p2d_{p}_pair_replay_err[31:0] <= "
        f"uisa_p2d_{p}_pair_replay_err[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  Q8/Q9 observation counters: queue={p} pipe={pipe} site=q9_corner_obs",
        "//  Pure observation (ifdef gated, NO behavioral change): cnt==7 with",
        "//  both create0_en & create1_en; conflict = same-entry dual create;",
        "//  cnt9 = prediction full-lost state.  Never a hard failure.",
        "//----------------------------------------------------------",
        f"wire uisa_p2d_{p}_q9_clr = uisa_p2d_{p}_pair_clr;",
        f"wire uisa_p2d_{p}_q9_trig = !uisa_p2d_{p}_q9_clr",
        f"        && ({p}_entry_cnt[3:0] == 4'd7)",
        f"        && ctrl_{p}_create0_en && ctrl_{p}_create1_en;",
        f"wire uisa_p2d_{p}_q9_conflict = uisa_p2d_{p}_q9_trig",
        f"        && (|({p}_entry_create0_in[7:0] & "
        f"{p}_entry_create1_in[7:0]));",
        f"wire uisa_p2d_{p}_q9_cnt9 = !uisa_p2d_{p}_q9_clr",
        f"        && ({p}_entry_cnt[3:0] == 4'd9);",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_q9_trig_cnt[31:0]     <= 32'b0;",
        f"    uisa_p2d_{p}_q9_conflict_cnt[31:0] <= 32'b0;",
        f"    uisa_p2d_{p}_q9_cnt9_cnt[31:0]     <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_q9_trig)",
        f"      uisa_p2d_{p}_q9_trig_cnt[31:0] <= uisa_p2d_{p}_q9_trig_cnt[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_q9_trig_cnt[31:0] <= uisa_p2d_{p}_q9_trig_cnt[31:0];",
        f"    if(uisa_p2d_{p}_q9_conflict)",
        f"      uisa_p2d_{p}_q9_conflict_cnt[31:0] <= "
        f"uisa_p2d_{p}_q9_conflict_cnt[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_q9_conflict_cnt[31:0] <= "
        f"uisa_p2d_{p}_q9_conflict_cnt[31:0];",
        f"    if(uisa_p2d_{p}_q9_cnt9)",
        f"      uisa_p2d_{p}_q9_cnt9_cnt[31:0] <= uisa_p2d_{p}_q9_cnt9_cnt[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_q9_cnt9_cnt[31:0] <= uisa_p2d_{p}_q9_cnt9_cnt[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=lch_rdy_hold",
        "//  legacy lch_rdy[15:0] sideband preserved in issue read payload",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_lch_rdy_hold_bad = !uisa_p2d_{p}_pair_clr",
        f"        && {p}_xx_issue_en && ({lch_slice} !== {lch_exp});",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_lch_rdy_hold_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_lch_rdy_hold_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_lch_rdy_hold_bad)",
        f"      uisa_p2d_{p}_lch_rdy_hold_err[31:0] <= "
        f"uisa_p2d_{p}_lch_rdy_hold_err[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_lch_rdy_hold_err[31:0] <= "
        f"uisa_p2d_{p}_lch_rdy_hold_err[31:0];",
        f"    if(!uisa_p2d_{p}_pair_clr && {p}_xx_issue_en)",
        f"      uisa_p2d_{p}_lch_rdy_hold_count[31:0] <= "
        f"uisa_p2d_{p}_lch_rdy_hold_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_lch_rdy_hold_count[31:0] <= "
        f"uisa_p2d_{p}_lch_rdy_hold_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=dlb_cnt",
        "//  DLB count update nets match legacy create/pop-dlb formula",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_dlb_bad = !uisa_p2d_{p}_pair_clr && (",
        f"    ({p}_ctrl_entry_cnt_updt_vld !== "
        f"(ctrl_{p}_create0_en || ctrl_{p}_rf_pop_dlb_vld))",
        f"    || ({p}_ctrl_entry_cnt_updt_vld && "
        f"({p}_ctrl_entry_cnt_updt_val[3:0] !== "
        f"({p}_entry_cnt[3:0] + {p}_entry_cnt_create[3:0] - "
        f"{{3'b0,ctrl_{p}_rf_pop_dlb_vld}}))));",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_dlb_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_dlb_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_dlb_bad)",
        f"      uisa_p2d_{p}_dlb_err[31:0] <= uisa_p2d_{p}_dlb_err[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_dlb_err[31:0] <= uisa_p2d_{p}_dlb_err[31:0];",
        f"    if(!uisa_p2d_{p}_pair_clr && {p}_ctrl_entry_cnt_updt_vld)",
        f"      uisa_p2d_{p}_dlb_count[31:0] <= "
        f"uisa_p2d_{p}_dlb_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_dlb_count[31:0] <= uisa_p2d_{p}_dlb_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=stall_hold",
        "//  ctrl_viq* X_stall (MTVR) suppresses entry ready",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_stall_bad = !uisa_p2d_{p}_pair_clr",
        f"        && ctrl_{p}_stall && (|{p}_entry_ready[7:0]);",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_stall_err[31:0]   <= 32'b0;",
        f"    uisa_p2d_{p}_stall_count[31:0] <= 32'b0;",
        "  end",
        "  else begin",
        f"    if(uisa_p2d_{p}_stall_bad)",
        f"      uisa_p2d_{p}_stall_err[31:0] <= "
        f"uisa_p2d_{p}_stall_err[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_stall_err[31:0] <= uisa_p2d_{p}_stall_err[31:0];",
        f"    if(!uisa_p2d_{p}_pair_clr && ctrl_{p}_stall)",
        f"      uisa_p2d_{p}_stall_count[31:0] <= "
        f"uisa_p2d_{p}_stall_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_stall_count[31:0] <= "
        f"uisa_p2d_{p}_stall_count[31:0];",
        "  end",
        "end",
        "",
        "//----------------------------------------------------------",
        f"//  U2 pairing assertion: queue={p} pipe={pipe} site=flush_cnt",
        "//  double flush clears entry_cnt (incl rtu_yy_xx_flush branch)",
        "//----------------------------------------------------------",
        f"assign uisa_p2d_{p}_flush_bad = uisa_p2d_{p}_flush_prev",
        f"        && ({p}_entry_cnt[3:0] != 4'd0);",
        "always @(posedge forever_cpuclk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b) begin",
        f"    uisa_p2d_{p}_flush_prev       <= 1'b0;",
        f"    uisa_p2d_{p}_flush_err[31:0]  <= 32'b0;",
        f"    uisa_p2d_{p}_flush_count[31:0]<= 32'b0;",
        "  end",
        "  else begin",
        f"    uisa_p2d_{p}_flush_prev <= rtu_idu_flush_fe || rtu_idu_flush_is "
        f"|| rtu_yy_xx_flush;",
        f"    if(uisa_p2d_{p}_flush_bad)",
        f"      uisa_p2d_{p}_flush_err[31:0] <= uisa_p2d_{p}_flush_err[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_flush_err[31:0] <= uisa_p2d_{p}_flush_err[31:0];",
        f"    if(rtu_idu_flush_fe || rtu_idu_flush_is || rtu_yy_xx_flush)",
        f"      uisa_p2d_{p}_flush_count[31:0] <= "
        f"uisa_p2d_{p}_flush_count[31:0] + 32'b1;",
        "    else",
        f"      uisa_p2d_{p}_flush_count[31:0] <= "
        f"uisa_p2d_{p}_flush_count[31:0];",
        "  end",
        "end",
        "",
    ]
    if pipe == 6:
        body += [
            "//----------------------------------------------------------",
            f"//  U2 pairing assertion: queue={p} pipe={pipe} site=vdiv_gate",
            "//  VDIV && vfpu_idu_vdiv_busy blocks create0 bypass (viq0-only VDIV)",
            "//----------------------------------------------------------",
            f"assign uisa_p2d_{p}_vdiv_bad = !uisa_p2d_{p}_pair_clr",
            f"        && {p}_bypass_en && dp_{p}_create_vdiv "
            f"&& vfpu_idu_vdiv_busy;",
            "always @(posedge forever_cpuclk or negedge cpurst_b)",
            "begin",
            "  if(!cpurst_b) begin",
            f"    uisa_p2d_{p}_vdiv_err[31:0]   <= 32'b0;",
            f"    uisa_p2d_{p}_vdiv_count[31:0] <= 32'b0;",
            "  end",
            "  else begin",
            f"    if(uisa_p2d_{p}_vdiv_bad)",
            f"      uisa_p2d_{p}_vdiv_err[31:0] <= "
            f"uisa_p2d_{p}_vdiv_err[31:0] + 32'b1;",
            "    else",
            f"      uisa_p2d_{p}_vdiv_err[31:0] <= uisa_p2d_{p}_vdiv_err[31:0];",
            f"    if(!uisa_p2d_{p}_pair_clr && dp_{p}_create_vdiv "
            f"&& vfpu_idu_vdiv_busy)",
            f"      uisa_p2d_{p}_vdiv_count[31:0] <= "
            f"uisa_p2d_{p}_vdiv_count[31:0] + 32'b1;",
            "    else",
            f"      uisa_p2d_{p}_vdiv_count[31:0] <= "
            f"uisa_p2d_{p}_vdiv_count[31:0];",
            "  end",
            "end",
            "",
        ]
    for metric in ("entry_cnt", "entry_err", "freeze_cnt", "freeze_err",
                   "stable_cnt", "stable_err"):
        body.append(f"wire [31:0] uisa_p2d_{p}_pair_{metric}_sum =")
        for i in range(n):
            prefix = "    " if i == 0 else "  + "
            suffix_ch = ";" if i == n - 1 else ""
            body.append(
                f"{prefix}{p}_entry{i}_uisa_{metric}[31:0]{suffix_ch}"
            )
    body += [
        "",
        "final begin",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=issue '
        'count=%0d errors=%0d via_bypass=%0d via_entry=%0d",',
        f"           uisa_p2d_{p}_pair_issue_count[31:0], "
        f"uisa_p2d_{p}_pair_issue_err[31:0],",
        f"           uisa_p2d_{p}_pair_issue_via_bypass[31:0], "
        f"uisa_p2d_{p}_pair_issue_via_entry[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=bypass '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_pair_bypass_count[31:0], "
        f"uisa_p2d_{p}_pair_bypass_err[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=create '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_create_count[31:0], "
        f"uisa_p2d_{p}_create_err[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=entry '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_pair_entry_cnt_sum, "
        f"uisa_p2d_{p}_pair_entry_err_sum);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=freeze '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_pair_freeze_cnt_sum, "
        f"uisa_p2d_{p}_pair_freeze_err_sum);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=stable '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_pair_stable_cnt_sum, "
        f"uisa_p2d_{p}_pair_stable_err_sum);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=replay '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_pair_replay_count[31:0], "
        f"uisa_p2d_{p}_pair_replay_err[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=q9_corner_obs '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_q9_trig_cnt[31:0], 32'd0);",
        f'  $display("UISA_P2D_Q9 queue={p} pipe={pipe} trig=%0d conflict=%0d '
        'cnt9=%0d",',
        f"           uisa_p2d_{p}_q9_trig_cnt[31:0], "
        f"uisa_p2d_{p}_q9_conflict_cnt[31:0],",
        f"           uisa_p2d_{p}_q9_cnt9_cnt[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=lch_rdy_hold '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_lch_rdy_hold_count[31:0], "
        f"uisa_p2d_{p}_lch_rdy_hold_err[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=dlb_cnt '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_dlb_count[31:0], uisa_p2d_{p}_dlb_err[31:0]);",
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=stall_hold '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_stall_count[31:0], "
        f"uisa_p2d_{p}_stall_err[31:0]);",
    ]
    if pipe == 6:
        body += [
            f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=vdiv_gate '
            'count=%0d errors=%0d",',
            f"           uisa_p2d_{p}_vdiv_count[31:0], "
            f"uisa_p2d_{p}_vdiv_err[31:0]);",
        ]
    body += [
        f'  $display("UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=flush_cnt '
        'count=%0d errors=%0d",',
        f"           uisa_p2d_{p}_flush_count[31:0], "
        f"uisa_p2d_{p}_flush_err[31:0]);",
        "end",
    ]
    sites.append(Site(
        name=f"{p}.issue_read_and_assert",
        role="iq",
        anchor=["//-----------------issue data path selection----------------"],
        action="before",
        new_lines=wrap_p2d(body, markers, f"{p}.issue_read_and_assert") + [""],
    ))

    # 7. entry instance connections (8 entries)
    for i in range(n):
        inst = f"{p}_entry{i}"
        sites.append(Site(
            name=f"{p}.entry{i}.create_conn",
            role="iq",
            anchor=[conn("x_create_data", f"{inst}_create_data",
                         port_w=38, sig_w=37)],
            action="after",
            new_lines=wrap_p2d([
                conn("x_create_p2d", f"{inst}_create_p2d",
                     port_w=38, sig_w=37),
            ], markers, f"{p}.entry{i}.create_conn"),
        ))
        read_conns = [
            conn("x_read_p2d", f"{inst}_read_p2d", port_w=38, sig_w=37),
            conn(f"uisa_p2d_{p}_entry_cnt_o", f"{inst}_uisa_entry_cnt",
                 port_w=38, sig_w=37),
            conn(f"uisa_p2d_{p}_entry_err_o", f"{inst}_uisa_entry_err",
                 port_w=38, sig_w=37),
            conn(f"uisa_p2d_{p}_freeze_cnt_o", f"{inst}_uisa_freeze_cnt",
                 port_w=38, sig_w=37),
            conn(f"uisa_p2d_{p}_freeze_err_o", f"{inst}_uisa_freeze_err",
                 port_w=38, sig_w=37),
            conn(f"uisa_p2d_{p}_stable_cnt_o", f"{inst}_uisa_stable_cnt",
                 port_w=38, sig_w=37),
            conn(f"uisa_p2d_{p}_stable_err_o", f"{inst}_uisa_stable_err",
                 port_w=38, sig_w=37),
        ]
        sites.append(Site(
            name=f"{p}.entry{i}.read_conn",
            role="iq",
            anchor=[conn("x_rdy", f"{inst}_rdy", port_w=38, sig_w=37)],
            action="after",
            new_lines=wrap_p2d(read_conns, markers,
                               f"{p}.entry{i}.read_conn"),
        ))
    return sites


_VIQ_RF_OUTPUT_LINES = {
    6: {
        "eu_sel": "assign idu_vfpu_rf_pipe6_eu_sel[11:0]        = pipe6_decd_eu_sel[11:0];",
        "func": "assign idu_vfpu_rf_pipe6_func[19:0]          = pipe6_decd_func[19:0];",
        "imm0": "assign idu_vfpu_rf_pipe6_imm0[2:0]           = pipe6_decd_imm0[2:0];",
        "inst_type": "assign idu_vfpu_rf_pipe6_inst_type[5:0]      = pipe6_decd_inst_type[5:0];",
        "oper_size": "assign idu_vfpu_rf_pipe6_oper_size[2:0]      = pipe6_decd_oper_size[2:0];",
        "ready_stage": "assign idu_vfpu_rf_pipe6_ready_stage[2:0]    = pipe6_decd_ready_stage[2:0];",
        "vimm": "assign idu_vfpu_rf_pipe6_vimm[4:0]           = pipe6_decd_vimm[4:0];",
        "vm_bit": "assign idu_vfpu_rf_pipe6_vm_bit              = rf_pipe6_data[VIQ0_OPCODE-6];",
    },
    7: {
        "eu_sel": "assign idu_vfpu_rf_pipe7_eu_sel[11:0]        = pipe7_decd_eu_sel[11:0];",
        "func": "assign idu_vfpu_rf_pipe7_func[19:0]          = pipe7_decd_func[19:0];",
        "imm0": "assign idu_vfpu_rf_pipe7_imm0[2:0]           = pipe7_decd_imm0[2:0];",
        "inst_type": "assign idu_vfpu_rf_pipe7_inst_type[5:0]      = pipe7_decd_inst_type[5:0];",
        "oper_size": "assign idu_vfpu_rf_pipe7_oper_size[2:0]      = pipe7_decd_oper_size[2:0];",
        "ready_stage": "assign idu_vfpu_rf_pipe7_ready_stage[2:0]    = pipe7_decd_ready_stage[2:0];",
        "vimm": "assign idu_vfpu_rf_pipe7_vimm[4:0]           = pipe7_decd_vimm[4:0];",
        "vm_bit": "assign idu_vfpu_rf_pipe7_vm_bit              = rf_pipe7_data[VIQ1_OPCODE-6];",
    },
}


def _viq_rf_dp_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """ct_idu_rf_dp.v: pipe6/pipe7 P2DX sibling staging (rf_pipe6/7_p2b),
    p6map/p7map + vsew input, UISA_P2D_SWITCH field mux, p6det/p7det,
    7+1 output wraps, and new ctrl_rf_pipe6/7_inst_vld ports."""
    p = sp.prefix
    pipe = sp.pipe_idx
    w = sp.width
    wl = sp.width_last
    macro = _viq_stem(sp)
    fields = sp.decoded_fields[pipe]
    reg_name = f"rf_pipe{pipe}_p2b"   # contract §3.2 literal name
    flush_name = f"uisa_p2d_{p}_flush"
    map_mod = f"ct_idu_uop_p{pipe}map"
    det_mod = f"ct_idu_uop_p{pipe}det"
    map_inst = f"x_ct_idu_uop_p{pipe}map"
    det_inst = f"x_ct_idu_uop_p{pipe}det"
    up = f"uisa_p2d_p{pipe}_uop_"
    fp = f"uisa_p2d_p{pipe}_final_"
    sites: list[Site] = []

    # 1. module port list
    sites.append(Site(
        name=f"rf_dp.{p}.port_list",
        role="rf_dp",
        anchor=["  viq1_xx_issue_en", ");"],
        action="replace",
        new_lines=[],
        replace_with=wrap_p2d([
            f"  {p}_dp_issue_read_p2d,",
            f"  ctrl_rf_pipe{pipe}_inst_vld,",
        ], markers, f"rf_dp.{p}.port_list")
        + ["  viq1_xx_issue_en", ");"],
    ))

    # 2. input declarations
    sites.append(Site(
        name=f"rf_dp.{p}.inputs",
        role="rf_dp",
        anchor=[f"input   {sp.legacy_range}  {p}_dp_issue_read_data;"],
        action="after",
        new_lines=wrap_p2d([
            decl("input", _rng(wl), f"{p}_dp_issue_read_p2d", 56),
            decl("input", "", f"ctrl_rf_pipe{pipe}_inst_vld", 56),
        ], markers, f"rf_dp.{p}.inputs"),
    ))

    # 3. reg/wire declarations
    decl_body = [
        decl("reg", _rng(wl), reg_name, 56),
        decl("wire", "", flush_name, 56),
    ]
    for fspec in fields:
        width = fspec.width
        decl_body.append(decl("wire", "" if width == 1 else f"[{width-1:<3}:0]",
                              f"{up}{fspec.field}", 56))
    decl_body.append(decl("wire", "", f"uisa_p2d_p{pipe}_type_viol", 56))
    for fspec in fields:
        width = fspec.width
        decl_body.append(decl("wire", "" if width == 1 else f"[{width-1:<3}:0]",
                              f"{fp}{fspec.field}", 56))
    decl_body += [
        decl("wire", "[31 :0]", f"uisa_p2d_p{pipe}_det_compare_count", 56),
        decl("wire", "[31 :0]", f"uisa_p2d_p{pipe}_det_error_count", 56),
        decl("wire", "[31 :0]", f"uisa_p2d_p{pipe}_det_type_viol_count", 56),
    ]
    sites.append(Site(
        name=f"rf_dp.{p}.decls",
        role="rf_dp",
        anchor=[f"reg     {sp.legacy_range}  rf_pipe{pipe}_data;"],
        action="after",
        new_lines=wrap_p2d(decl_body, markers, f"rf_dp.{p}.decls"),
    ))

    # 4. staging register always block
    staging = [
        f"// {sp.pass_label}: sibling {w}-bit P2DX payload register with identical",
        f"// rf_pipe{pipe}_clk / {p}_xx_issue_en qualification as rf_pipe{pipe}_data;",
        "// flush clears valid only.",
        f"always @(posedge rf_pipe{pipe}_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        f"    {reg_name}[{wl}:0]            <= {w}'b0;",
        f"  else if({p}_xx_issue_en)",
        f"    {reg_name}[{wl}:0]            <= {p}_dp_issue_read_p2d[{wl}:0];",
        "  else",
        f"    {reg_name}[{wl}:0]            <= {reg_name}[{wl}:0];",
        "end",
    ]
    sites.append(Site(
        name=f"rf_dp.{p}.staging",
        role="rf_dp",
        anchor=[
            f"    rf_pipe{pipe}_dst_vreg_dup3[6:0]   <= "
            f"rf_pipe{pipe}_dst_vreg_dup3[6:0];",
            "  end",
            "end",
        ],
        action="after",
        new_lines=[""] + wrap_p2d(staging, markers, f"rf_dp.{p}.staging"),
    ))

    # 5. mapper / switch mux / detector
    body = [
        "//==========================================================",
        f"//  {sp.pass_label}: pipe{pipe} P2DX mapper / switch mux / detector",
        "//==========================================================",
        f"assign {flush_name} = rtu_idu_flush_fe || rtu_idu_flush_is;",
        "",
        f"{map_mod}  {map_inst} (",
        f"  .p2bx            ({reg_name}[{wl}:0]           ),",
        f"  .vsew            (rf_pipe{pipe}_data[{macro}_VSEW-1:"
        f"{macro}_VSEW-2]   ),",
    ]
    for fspec in fields:
        width = fspec.width
        body.append(
            f"  .{fspec.field:<16}({_with_range(f'{up}{fspec.field}', width)}"
            f"         ),"
        )
    body.append(f"  .type_viol       (uisa_p2d_p{pipe}_type_viol              )")
    body.append(");")
    body += [
        "",
        "`ifdef UISA_P2D_SWITCH",
    ]
    for fspec in fields:
        width = fspec.width
        final_sig = _with_range(f"{fp}{fspec.field}", width)
        uop_sig = _with_range(f"{up}{fspec.field}", width)
        body.append(f"assign {final_sig} = {uop_sig};")
    body += ["`else"]
    for fspec in fields:
        width = fspec.width
        final_sig = _with_range(f"{fp}{fspec.field}", width)
        legacy_sig = _with_range(fspec.legacy_expr, width)
        body.append(f"assign {final_sig} = {legacy_sig};")
    body += [
        "`endif",
        "",
        f"{det_mod}  {det_inst} (",
        "  .clk            (forever_cpuclk                       ),",
        "  .cpurst_b       (cpurst_b                             ),",
        f"  .flush          ({flush_name}                   ),",
        f"  .issue_vld      (ctrl_rf_pipe{pipe}_inst_vld           ),",
    ]
    for fspec in fields:
        width = fspec.width
        legacy_sig = _with_range(fspec.legacy_expr, width)
        uop_sig = _with_range(f"{up}{fspec.field}", width)
        final_sig = _with_range(f"{fp}{fspec.field}", width)
        body += [
            f"  .legacy_{fspec.field:<12}({legacy_sig}         ),",
            f"  .uop_{fspec.field:<15}({uop_sig}         ),",
            f"  .final_{fspec.field:<13}({final_sig}         ),",
        ]
    body += [
        f"  .type_viol      (uisa_p2d_p{pipe}_type_viol               ),",
        f"  .compare_count  (uisa_p2d_p{pipe}_det_compare_count[31:0] ),",
        f"  .error_count    (uisa_p2d_p{pipe}_det_error_count[31:0]   ),",
        f"  .type_viol_count(uisa_p2d_p{pipe}_det_type_viol_count[31:0])",
        ");",
        "",
        f"wire _uisa_p2d_rf_p{pipe}_unused_ok = &{{1'b0, "
        f"uisa_p2d_p{pipe}_det_error_count,",
        f"                                  uisa_p2d_p{pipe}_det_compare_count,",
        f"                                  uisa_p2d_p{pipe}_det_type_viol_count}};",
    ]
    sites.append(Site(
        name=f"rf_dp.{p}.mapper_mux_det",
        role="rf_dp",
        anchor=[
            f"assign pipe{pipe}_decd_opcode[31:0]         = "
            f"rf_pipe{pipe}_data[{macro}_OPCODE:{macro}_OPCODE-31];",
        ],
        action="after",
        new_lines=wrap_p2d(body, markers, f"rf_dp.{p}.mapper_mux_det"),
    ))

    # 6. wrap downstream 8 output assigns
    lines = _VIQ_RF_OUTPUT_LINES[pipe]
    for fspec in fields:
        legacy_line = lines[fspec.field]
        old_expr = _with_range(fspec.legacy_expr, fspec.width)
        new_expr = _with_range(f"{fp}{fspec.field}", fspec.width)
        new_line = legacy_line.replace(old_expr, new_expr)
        assert new_line != legacy_line, fspec.field
        sites.append(Site(
            name=f"rf_dp.{p}.wrap_{fspec.field}",
            role="rf_dp",
            anchor=[legacy_line],
            action="replace",
            new_lines=[],
            replace_with=_ifdef_else_block_p2d(
                [new_line], [legacy_line], markers,
                f"rf_dp.{p}.wrap_{fspec.field}",
            ),
        ))
    return sites


def _viq_top_sites(specs: Sequence[QueueSpec], markers: bool) -> list[Site]:
    """ct_idu_top.v: P2D wires, is_dp/is_viqX/rf_dp connections,
    uisa_defs include, and unused-ok projection barrier."""
    sites: list[Site] = []
    wl = 83

    sites.append(Site(
        name="top.p2d.include",
        role="top",
        anchor=["// &ModuleBeg; @24"],
        action="before",
        new_lines=wrap_p2d(['`include "uisa_defs.v"'],
                           markers, "top.p2d.include") + [""],
    ))

    wire_body: list[str] = []
    for sp in specs:
        p = sp.prefix
        wire_body += [
            decl("wire", _rng(wl), f"uisa_p2d_{p}_bypass", 57),
            decl("wire", _rng(wl), f"uisa_p2d_{p}_create0", 57),
            decl("wire", _rng(wl), f"uisa_p2d_{p}_create1", 57),
            decl("wire", _rng(wl), f"uisa_p2d_{p}_issue_read", 57),
        ]
    sites.append(Site(
        name="top.p2d.wires",
        role="top",
        anchor=["wire             dp_biq_create_src0_rdy_for_bypass;"],
        action="before",
        new_lines=wrap_p2d(wire_body, markers, "top.p2d.wires"),
    ))

    is_dp_conns: list[str] = []
    for sp in specs:
        p = sp.prefix
        is_dp_conns += [
            conn(f"dp_{p}_bypass_p2d", f"uisa_p2d_{p}_bypass"),
            conn(f"dp_{p}_create0_p2d", f"uisa_p2d_{p}_create0"),
            conn(f"dp_{p}_create1_p2d", f"uisa_p2d_{p}_create1"),
        ]
    sites.append(Site(
        name="top.p2d.is_dp_conns",
        role="top",
        anchor=[
            conn("dp_aiq_sdiq_create1_src_sel", "dp_aiq_sdiq_create1_src_sel"),
            conn("dp_biq_bypass_data", "dp_biq_bypass_data"),
            conn("dp_biq_create0_data", "dp_biq_create0_data"),
            conn("dp_biq_create1_data", "dp_biq_create1_data"),
        ],
        action="after",
        new_lines=wrap_p2d(is_dp_conns, markers, "top.p2d.is_dp_conns"),
    ))

    for sp in specs:
        p = sp.prefix
        conns = [
            conn(f"dp_{p}_bypass_p2d", f"uisa_p2d_{p}_bypass",
                 port_w=38, sig_w=37),
            conn(f"dp_{p}_create0_p2d", f"uisa_p2d_{p}_create0",
                 port_w=38, sig_w=37),
            conn(f"dp_{p}_create1_p2d", f"uisa_p2d_{p}_create1",
                 port_w=38, sig_w=37),
            conn(f"{p}_dp_issue_read_p2d", f"uisa_p2d_{p}_issue_read",
                 port_w=38, sig_w=37),
        ]
        sites.append(Site(
            name=f"top.p2d.{p}_conns",
            role="top",
            anchor=[conn(f"{p}_dp_issue_read_data",
                         f"{p}_dp_issue_read_data",
                         port_w=38, sig_w=37)],
            action="after",
            new_lines=wrap_p2d(conns, markers, f"top.p2d.{p}_conns"),
        ))

    for sp in specs:
        p = sp.prefix
        pipe = sp.pipe_idx
        anchor = [
            conn(f"{p}_dp_issue_entry", f"{p}_dp_issue_entry",
                 port_w=39, sig_w=38),
            conn(f"{p}_dp_issue_read_data", f"{p}_dp_issue_read_data",
                 port_w=39, sig_w=38),
            conn(f"{p}_xx_gateclk_issue_en", f"{p}_xx_gateclk_issue_en",
                 port_w=39, sig_w=38),
        ]
        new_conns = [
            conn(f"{p}_dp_issue_read_p2d", f"uisa_p2d_{p}_issue_read",
                 port_w=39, sig_w=38),
            conn(f"ctrl_rf_pipe{pipe}_inst_vld",
                 f"idu_vfpu_rf_pipe{pipe}_gateclk_sel",
                 port_w=39, sig_w=38),
        ]
        sites.append(Site(
            name=f"top.p2d.rf_dp_{p}_conns",
            role="top",
            anchor=anchor,
            action="after",
            new_lines=wrap_p2d(new_conns, markers,
                               f"top.p2d.rf_dp_{p}_conns"),
        ))

    proj_body = [
        "// Pass 2d VIQ0/VIQ1 P2DX reuses the shared Pass 2b 84-bit P2BX",
        "// projection (uisa_p2b_ir0..3); P2D only adds VIQ transport wiring.",
    ]
    names = []
    for sp in specs:
        p = sp.prefix
        names += [f"uisa_p2d_{p}_bypass", f"uisa_p2d_{p}_create0",
                  f"uisa_p2d_{p}_create1", f"uisa_p2d_{p}_issue_read"]
    proj_body.append("wire _uisa_p2d_unused_ok = &{1'b0, " + names[0] + ",")
    for n in names[1:-1]:
        proj_body.append("                                  " + n + ",")
    proj_body.append("                                  " + names[-1] + "};")
    sites.append(Site(
        name="top.p2d.projection",
        role="top",
        anchor=["// &ModuleEnd; @269"],
        action="before",
        new_lines=wrap_p2d(proj_body, markers, "top.p2d.projection") + [""],
    ))
    return sites


# ---------------------------------------------------------------------------
# top-level (ct_idu_top.v) legacy + Pass 2b wiring sites
# ---------------------------------------------------------------------------

def _top_sites(markers: bool = True) -> list[Site]:
    sites: list[Site] = []

    # ---- existing Pass 2a + shadow integration state (reproduced) ----
    sites.append(Site(
        name="top.p2.include",
        role="top",
        anchor=["// &ModuleBeg; @24"],
        action="before",
        new_lines=[
            "`ifdef UISA_P2",
            '`include "uisa_defs.v"',
            "`endif",
            "",
        ],
    ))
    sites.append(Site(
        name="top.p2.wires",
        role="top",
        anchor=["wire             dp_biq_create_src0_rdy_for_bypass;"],
        action="before",
        new_lines=[
            "`ifdef UISA_P2",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_ir0;",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_ir1;",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_ir2;",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_ir3;",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_biq_bypass;",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_biq_create0;",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_biq_create1;",
            "wire    [`UISA_P2X_WIDTH-1:0] uisa_p2_biq_issue_read;",
            "`endif",
        ],
    ))
    # is_dp P2 port connections: unique context ending at dp_biq_create1_data
    sites.append(Site(
        name="top.p2.is_dp_conns",
        role="top",
        anchor=[conn("dp_aiq_sdiq_create1_src_sel", "dp_aiq_sdiq_create1_src_sel"),
                conn("dp_biq_bypass_data", "dp_biq_bypass_data"),
                conn("dp_biq_create0_data", "dp_biq_create0_data"),
                conn("dp_biq_create1_data", "dp_biq_create1_data")],
        action="after",
        new_lines=[
            "`ifdef UISA_P2",
            "  .dp_ir_inst0_p2x                         (uisa_p2_ir0                            ),",
            "  .dp_ir_inst1_p2x                         (uisa_p2_ir1                            ),",
            "  .dp_ir_inst2_p2x                         (uisa_p2_ir2                            ),",
            "  .dp_ir_inst3_p2x                         (uisa_p2_ir3                            ),",
            "  .dp_biq_bypass_p2x                       (uisa_p2_biq_bypass                     ),",
            "  .dp_biq_create0_p2x                      (uisa_p2_biq_create0                    ),",
            "  .dp_biq_create1_p2x                      (uisa_p2_biq_create1                    ),",
            "`endif",
        ],
    ))
    # is_biq read p2x port
    sites.append(Site(
        name="top.p2.is_biq_read_conn",
        role="top",
        anchor=[conn("biq_dp_issue_read_data", "biq_dp_issue_read_data")],
        action="after",
        new_lines=[
            "`ifdef UISA_P2",
            "  .biq_dp_issue_read_p2x                   (uisa_p2_biq_issue_read                 ),",
            "`endif",
        ],
    ))
    # is_biq payload input connections (unique context with dup4 lines)
    sites.append(Site(
        name="top.p2.is_biq_payload_conns",
        role="top",
        anchor=[
            conn("ctrl_xx_rf_pipe1_preg_lch_vld_dupx", "ctrl_xx_rf_pipe1_preg_lch_vld_dup4"),
            conn("dp_biq_bypass_data", "dp_biq_bypass_data"),
            conn("dp_biq_create0_data", "dp_biq_create0_data"),
            conn("dp_biq_create1_data", "dp_biq_create1_data"),
        ],
        action="after",
        new_lines=[
            "`ifdef UISA_P2",
            "  .dp_biq_bypass_p2x                       (uisa_p2_biq_bypass                     ),",
            "  .dp_biq_create0_p2x                      (uisa_p2_biq_create0                    ),",
            "  .dp_biq_create1_p2x                      (uisa_p2_biq_create1                    ),",
            "`endif",
        ],
    ))
    # rf_dp instance 2a connections (rf_dp connection style 39/38)
    sites.append(Site(
        name="top.p2.rf_dp_conns",
        role="top",
        anchor=[conn("biq_dp_issue_read_data", "biq_dp_issue_read_data",
                     port_w=39, sig_w=38)],
        action="after",
        new_lines=[
            "`ifdef UISA_P2",
            "  .biq_dp_issue_read_p2x                  (uisa_p2_biq_issue_read                ),",
            "  .ctrl_rf_pipe2_inst_vld                 (idu_iu_rf_bju_gateclk_sel             ),",
            "`endif",
        ],
    ))
    # shadow block + 2a projection block before module end
    sites.append(Site(
        name="top.shadow_block",
        role="top",
        anchor=["// &ModuleEnd; @269"],
        action="before",
        new_lines=list(TOP_SHADOW_BLOCK) + [""],
    ))
    sites.append(Site(
        name="top.p2.projection",
        role="top",
        anchor=["// &ModuleEnd; @269"],
        action="before",
        new_lines=list(TOP_P2_PROJ_BLOCK) + [""],
    ))

    # ---- Pass 2b additions ----
    sites.append(Site(
        name="top.p2b.include",
        role="top",
        anchor=["// &ModuleBeg; @24"],
        action="before",
        new_lines=wrap_p2b([
            '`include "uisa_defs.v"',
        ], markers, "top.p2b.include") + [""],
    ))
    p2b_wires = [
        decl("wire", _rng(83), f"uisa_p2b_ir{i}", 57) for i in range(4)
    ]
    for p in ("aiq0", "aiq1"):
        p2b_wires += [
            decl("wire", _rng(83), f"uisa_p2b_{p}_bypass", 57),
            decl("wire", _rng(83), f"uisa_p2b_{p}_create0", 57),
            decl("wire", _rng(83), f"uisa_p2b_{p}_create1", 57),
            decl("wire", _rng(83), f"uisa_p2b_{p}_issue_read", 57),
        ]
    sites.append(Site(
        name="top.p2b.wires",
        role="top",
        anchor=["wire             dp_biq_create_src0_rdy_for_bypass;"],
        action="before",
        new_lines=wrap_p2b(p2b_wires, markers, "top.p2b.wires"),
    ))
    # is_dp p2b connections anchored on unique dp_aiq1_create1_data conn line
    is_dp_p2b = [
        conn("dp_ir_inst0_p2b", "uisa_p2b_ir0"),
        conn("dp_ir_inst1_p2b", "uisa_p2b_ir1"),
        conn("dp_ir_inst2_p2b", "uisa_p2b_ir2"),
        conn("dp_ir_inst3_p2b", "uisa_p2b_ir3"),
    ]
    for p in ("aiq0", "aiq1"):
        is_dp_p2b += [
            conn(f"dp_{p}_bypass_p2b", f"uisa_p2b_{p}_bypass"),
            conn(f"dp_{p}_create0_p2b", f"uisa_p2b_{p}_create0"),
            conn(f"dp_{p}_create1_p2b", f"uisa_p2b_{p}_create1"),
        ]
    sites.append(Site(
        name="top.p2b.is_dp_conns",
        role="top",
        anchor=[conn("dp_aiq_sdiq_create1_src_sel", "dp_aiq_sdiq_create1_src_sel"),
                conn("dp_biq_bypass_data", "dp_biq_bypass_data"),
                conn("dp_biq_create0_data", "dp_biq_create0_data"),
                conn("dp_biq_create1_data", "dp_biq_create1_data")],
        action="after",
        new_lines=wrap_p2b(is_dp_p2b, markers, "top.p2b.is_dp_conns"),
    ))
    # is_aiq0 / is_aiq1 connections
    for p in ("aiq0", "aiq1"):
        conns = [
            conn(f"{p}_dp_issue_read_p2b", f"uisa_p2b_{p}_issue_read"),
            conn(f"dp_{p}_bypass_p2b", f"uisa_p2b_{p}_bypass"),
            conn(f"dp_{p}_create0_p2b", f"uisa_p2b_{p}_create0"),
            conn(f"dp_{p}_create1_p2b", f"uisa_p2b_{p}_create1"),
        ]
        sites.append(Site(
            name=f"top.p2b.{p}_conns",
            role="top",
            anchor=[conn(f"{p}_dp_issue_read_data", f"{p}_dp_issue_read_data")],
            action="after",
            new_lines=wrap_p2b(conns, markers, f"top.p2b.{p}_conns"),
        ))
    # rf_dp connections (rf style 39/38)
    rf_p2b = [
        conn("aiq0_dp_issue_read_p2b", "uisa_p2b_aiq0_issue_read", port_w=39, sig_w=38),
        conn("aiq1_dp_issue_read_p2b", "uisa_p2b_aiq1_issue_read", port_w=39, sig_w=38),
        conn("ctrl_rf_pipe0_inst_vld", "idu_iu_rf_pipe0_cbus_gateclk_sel",
             port_w=39, sig_w=38),
        conn("ctrl_rf_pipe1_inst_vld", "idu_iu_rf_pipe1_cbus_gateclk_sel",
             port_w=39, sig_w=38),
    ]
    sites.append(Site(
        name="top.p2b.rf_dp_conns",
        role="top",
        anchor=[conn("aiq0_dp_issue_read_data", "aiq0_dp_issue_read_data",
                     port_w=39, sig_w=38)],
        action="after",
        new_lines=wrap_p2b(rf_p2b, markers, "top.p2b.rf_dp_conns"),
    ))
    # projection block from shadow_luop -> 84-bit P2BX view
    proj_body: list[str] = [
        "//==========================================================",
        "//  Pass 2b B1 AIQ0/AIQ1 P2BX payload projection (ID->IR source)",
        "//  84-bit shared canonical superset: see INTEGRATION3-CONTRACT §2.",
        "//  Field-name concat from the same registered shadow_luop buses",
        "//  (UISA_LUOP_* macros from generated uisa_defs.v).",
        "//==========================================================",
    ]
    fields = [
        "UISA_LUOP_ATTRIBUTES",
        "UISA_LUOP_PC_SRC",
        "UISA_LUOP_IMM_KIND",
        "UISA_LUOP_IMM",
        "UISA_LUOP_RESULT_MODE",
        "UISA_LUOP_OPERAND_SIZE",
        "UISA_LUOP_EXT_FUNC",
        "UISA_LUOP_FUNCTION_ID",
        "UISA_LUOP_OP_CLASS",
    ]
    for i in range(4):
        proj_body.append(f"assign uisa_p2b_ir{i} = {{uisa_shadow_luop{i}[`{fields[0]}],")
        for f in fields[1:-1]:
            proj_body.append(f"                        uisa_shadow_luop{i}[`{f}],")
        proj_body.append(f"                        uisa_shadow_luop{i}[`{fields[-1]}]}};")
    sites.append(Site(
        name="top.p2b.projection",
        role="top",
        anchor=["// &ModuleEnd; @269"],
        action="before",
        new_lines=wrap_p2b(proj_body, markers, "top.p2b.projection") + [""],
    ))
    return sites


# ---------------------------------------------------------------------------
# Combined final-state builders (BIQ reproduction + applied Pass 2b state)
# ---------------------------------------------------------------------------

def build_legacy_sites(markers: bool = True) -> dict[str, list[Site]]:
    """Return the Pass 2a/2b legacy site table per vendor filename."""
    p2b_markers = markers
    return {
        "ct_idu_is_dp.v":
            _dp_sites(BIQ_SPEC, False)
            + _dp_p2b_common_sites(p2b_markers)
            + _dp_aiq_sites(AIQ_SPECS[0], p2b_markers)
            + _dp_aiq_sites(AIQ_SPECS[1], p2b_markers),
        "ct_idu_is_pipe_entry.v":
            _pipe_entry_sites(BIQ_SPEC, False)
            + _pipe_entry_p2b_sites(p2b_markers),
        "ct_idu_is_aiq0.v": _aiq_iq_sites(AIQ_SPECS[0], p2b_markers),
        "ct_idu_is_aiq0_entry.v": _aiq_entry_sites(AIQ_SPECS[0], p2b_markers),
        "ct_idu_is_aiq1.v": _aiq_iq_sites(AIQ_SPECS[1], p2b_markers),
        "ct_idu_is_aiq1_entry.v": _aiq_entry_sites(AIQ_SPECS[1], p2b_markers),
        "ct_idu_rf_dp.v":
            _rf_dp_sites(BIQ_SPEC, False)
            + _rf_dp_aiq_sites(AIQ_SPECS[0], p2b_markers)
            + _rf_dp_aiq_sites(AIQ_SPECS[1], p2b_markers),
        "ct_idu_top.v": _top_sites(p2b_markers),
    }


TOP_SHADOW_BLOCK = [
    '`ifdef UISA_SHADOW',
    '//==========================================================',
    '//  Pass 1 Lane B shadow uop chain (ID -> IR boundary)',
    '//  Additive, ifdef-gated: instantiated at ct_idu_top only; taps the',
    '//  existing dp_id_pipedown_inst0..3_data / ctrl_id_pipedown_inst*_vld',
    '//  and observes legacy IR signals already wired at this level.',
    '//  See core/rtl/INTEGRATION-MAP.md.',
    '//==========================================================',
    'wire         uisa_shadow_flush;',
    'wire [3:0]   uisa_shadow_vld;',
    'wire [161:0] uisa_shadow_luop0;',
    'wire [161:0] uisa_shadow_luop1;',
    'wire [161:0] uisa_shadow_luop2;',
    'wire [161:0] uisa_shadow_luop3;',
    'wire [46:0]  uisa_shadow_macro0;',
    'wire [46:0]  uisa_shadow_macro1;',
    'wire [46:0]  uisa_shadow_macro2;',
    'wire [46:0]  uisa_shadow_macro3;',
    'wire [31:0]  uisa_mon_error_count;',
    'wire [31:0]  uisa_mon_total_valid;',
    'wire [31:0]  uisa_mon_divergence;',
    '',
    'assign uisa_shadow_flush = rtu_idu_flush_fe || iu_yy_xx_cancel;',
    '',
    'ct_idu_uop_pack  x_ct_idu_uop_pack (',
    '  .forever_cpuclk       (forever_cpuclk                      ),',
    '  .cpurst_b             (cpurst_b                            ),',
    '  .ctrl_ir_stall        (ctrl_ir_stall                       ),',
    '  .rtu_idu_flush_fe     (rtu_idu_flush_fe                    ),',
    '  .iu_yy_xx_cancel      (iu_yy_xx_cancel                     ),',
    '  .id_pipedown_vld      ({ctrl_id_pipedown_inst3_vld,',
    '                          ctrl_id_pipedown_inst2_vld,',
    '                          ctrl_id_pipedown_inst1_vld,',
    '                          ctrl_id_pipedown_inst0_vld}         ),',
    '  .id_inst0_data        (dp_id_pipedown_inst0_data           ),',
    '  .id_inst1_data        (dp_id_pipedown_inst1_data           ),',
    '  .id_inst2_data        (dp_id_pipedown_inst2_data           ),',
    '  .id_inst3_data        (dp_id_pipedown_inst3_data           ),',
    '  .cp0_idu_fs           (cp0_idu_fs                          ),',
    '  .cp0_idu_frm          (cp0_idu_frm                         ),',
    '  .cp0_idu_vill         (cp0_idu_vill                        ),',
    '  .cp0_idu_cskyee       (cp0_idu_cskyee                      ),',
    '  .shadow_vld           (uisa_shadow_vld                     ),',
    '  .shadow_luop0         (uisa_shadow_luop0                   ),',
    '  .shadow_luop1         (uisa_shadow_luop1                   ),',
    '  .shadow_luop2         (uisa_shadow_luop2                   ),',
    '  .shadow_luop3         (uisa_shadow_luop3                   ),',
    '  .shadow_macro0        (uisa_shadow_macro0                  ),',
    '  .shadow_macro1        (uisa_shadow_macro1                  ),',
    '  .shadow_macro2        (uisa_shadow_macro2                  ),',
    '  .shadow_macro3        (uisa_shadow_macro3                  )',
    ');',
    '',
    'ct_idu_uop_mon  x_ct_idu_uop_mon (',
    '  .forever_cpuclk       (forever_cpuclk                      ),',
    '  .cpurst_b             (cpurst_b                            ),',
    '  .ctrl_ir_stall        (ctrl_ir_stall                       ),',
    '  .flush                (uisa_shadow_flush                   ),',
    '  .shadow_vld           (uisa_shadow_vld                     ),',
    '  .shadow_luop0         (uisa_shadow_luop0                   ),',
    '  .shadow_luop1         (uisa_shadow_luop1                   ),',
    '  .shadow_luop2         (uisa_shadow_luop2                   ),',
    '  .shadow_luop3         (uisa_shadow_luop3                   ),',
    '  .shadow_macro0        (uisa_shadow_macro0                  ),',
    '  .shadow_macro1        (uisa_shadow_macro1                  ),',
    '  .shadow_macro2        (uisa_shadow_macro2                  ),',
    '  .shadow_macro3        (uisa_shadow_macro3                  ),',
    '  .legacy_vld           ({ctrl_top_ir_inst3_vld,',
    '                          ctrl_top_ir_inst2_vld,',
    '                          ctrl_top_ir_inst1_vld,',
    '                          ctrl_top_ir_inst0_vld}              ),',
    '  .legacy_is0           (dp_ir_inst0_data                    ),',
    '  .legacy_is1           (dp_ir_inst1_data                    ),',
    '  .legacy_is2           (dp_ir_inst2_data                    ),',
    '  .legacy_is3           (dp_ir_inst3_data                    ),',
    '  .legacy_ctrl_info0    (dp_ctrl_ir_inst0_ctrl_info          ),',
    '  .legacy_ctrl_info1    (dp_ctrl_ir_inst1_ctrl_info          ),',
    '  .legacy_ctrl_info2    (dp_ctrl_ir_inst2_ctrl_info          ),',
    '  .legacy_ctrl_info3    (dp_ctrl_ir_inst3_ctrl_info          ),',
    '  .legacy_dst_vld       ({dp_ctrl_ir_inst3_dst_vld,',
    '                          dp_ctrl_ir_inst2_dst_vld,',
    '                          dp_ctrl_ir_inst1_dst_vld,',
    '                          dp_ctrl_ir_inst0_dst_vld}           ),',
    '  .legacy_dst_x0        ({dp_ctrl_ir_inst3_dst_x0,',
    '                          dp_ctrl_ir_inst2_dst_x0,',
    '                          dp_ctrl_ir_inst1_dst_x0,',
    '                          dp_ctrl_ir_inst0_dst_x0}            ),',
    '  .legacy_src0_reg0     (dp_rt_inst0_src0_reg                ),',
    '  .legacy_src0_reg1     (dp_rt_inst1_src0_reg                ),',
    '  .legacy_src0_reg2     (dp_rt_inst2_src0_reg                ),',
    '  .legacy_src0_reg3     (dp_rt_inst3_src0_reg                ),',
    '  .legacy_src1_reg0     (dp_rt_inst0_src1_reg                ),',
    '  .legacy_src1_reg1     (dp_rt_inst1_src1_reg                ),',
    '  .legacy_src1_reg2     (dp_rt_inst2_src1_reg                ),',
    '  .legacy_src1_reg3     (dp_rt_inst3_src1_reg                ),',
    '  .legacy_dst_reg0      (dp_rt_inst0_dst_reg                 ),',
    '  .legacy_dst_reg1      (dp_rt_inst1_dst_reg                 ),',
    '  .legacy_dst_reg2      (dp_rt_inst2_dst_reg                 ),',
    '  .legacy_dst_reg3      (dp_rt_inst3_dst_reg                 ),',
    '  .error_count          (uisa_mon_error_count                ),',
    '  .total_valid_count    (uisa_mon_total_valid                ),',
    '  .divergence_count     (uisa_mon_divergence                 )',
    ');',
    '',
    "wire _uisa_shadow_unused_ok = &{1'b0, uisa_mon_error_count, uisa_mon_total_valid,",
    '                                uisa_mon_divergence,',
    '                                uisa_shadow_vld, uisa_shadow_luop0, uisa_shadow_luop1,',
    '                                uisa_shadow_luop2, uisa_shadow_luop3,',
    '                                uisa_shadow_macro0, uisa_shadow_macro1,',
    '                                uisa_shadow_macro2, uisa_shadow_macro3};',
    '`endif',
]

TOP_P2_PROJ_BLOCK = [
    '`ifdef UISA_P2',
    '//==========================================================',
    '//  Pass 2a B1 pipe2 exec payload projection (ID->IR source)',
    "//  UISA_P2 implies UISA_SHADOW; slice the Pass-1 packer's",
    '//  registered logical_uop buses to the 57-bit UISA_P2X view.',
    '//  Pure field-name reorder-concat: P2X = {imm,attr,func,oc}.',
    '//  See core/rtl/INTEGRATION2-CONTRACT.md §1/§3.',
    '//==========================================================',
    'assign uisa_p2_ir0 = {uisa_shadow_luop0[`UISA_LUOP_IMM],',
    '                      uisa_shadow_luop0[`UISA_LUOP_ATTRIBUTES],',
    '                      uisa_shadow_luop0[`UISA_LUOP_FUNCTION_ID],',
    '                      uisa_shadow_luop0[`UISA_LUOP_OP_CLASS]};',
    'assign uisa_p2_ir1 = {uisa_shadow_luop1[`UISA_LUOP_IMM],',
    '                      uisa_shadow_luop1[`UISA_LUOP_ATTRIBUTES],',
    '                      uisa_shadow_luop1[`UISA_LUOP_FUNCTION_ID],',
    '                      uisa_shadow_luop1[`UISA_LUOP_OP_CLASS]};',
    'assign uisa_p2_ir2 = {uisa_shadow_luop2[`UISA_LUOP_IMM],',
    '                      uisa_shadow_luop2[`UISA_LUOP_ATTRIBUTES],',
    '                      uisa_shadow_luop2[`UISA_LUOP_FUNCTION_ID],',
    '                      uisa_shadow_luop2[`UISA_LUOP_OP_CLASS]};',
    'assign uisa_p2_ir3 = {uisa_shadow_luop3[`UISA_LUOP_IMM],',
    '                      uisa_shadow_luop3[`UISA_LUOP_ATTRIBUTES],',
    '                      uisa_shadow_luop3[`UISA_LUOP_FUNCTION_ID],',
    '                      uisa_shadow_luop3[`UISA_LUOP_OP_CLASS]};',
    '`endif',
]

def build_sites(sp: QueueSpec, markers: bool) -> dict[str, list[Site]]:
    if not sp.implemented:
        raise NotImplementedError(
            f"queue spec '{sp.key}' is a reserved AIQ parameterization; "
            "payload width/layout and anchor table are not frozen yet"
        )
    by_role: dict[str, list[Site]] = {
        "dp": _dp_sites(sp, markers),
        "pipe_entry": _pipe_entry_sites(sp, markers),
        "iq": _iq_sites(sp, markers),
        "entry": _biq_entry_sites(sp, markers),
        "rf_dp": _rf_dp_sites(sp, markers),
    }
    return by_role



# ---------------------------------------------------------------------------
# Pass 3 P3-C NWISA additive site family (contract 10.2 / 12.1)
# ---------------------------------------------------------------------------
# Every block is wrapped in `ifdef NWISA_FRONTEND (markers ON), is appended
# AFTER the legacy P2A/P2B/P2C/P2D sites so anchors are matched against the
# pristine vendor lines (or lines reproduced verbatim from pristine text by
# the legacy replacement blocks, never against generated UISA_P2* lines).
# Default build (no NWISA_FRONTEND) expands token-identically to baseline.

NWISA_GUARD = "NWISA_FRONTEND"


def wrap_nwisa(body: Sequence[str], markers: bool, site_name: str) -> list[str]:
    return wrap_ifdef(body, markers, site_name, guard=NWISA_GUARD)


def _nw_conn(port: str, sig: str, comma: bool = True, pw: int = 40,
             sw: int = 39) -> str:
    return f"  .{port:<{pw}}({sig:<{sw}})" + ("," if comma else "")


# ---- ct_idu_id_dp.v -------------------------------------------------------

def _nwisa_id_dp_sites(markers: bool = True) -> list[Site]:
    s: list[Site] = []
    s.append(Site(
        "nwisa.id_dp.port_list", "id_dp",
        ["  split_long_ctrl_inst_vld", ");"], "replace", [],
        replace_with=["  split_long_ctrl_inst_vld"]
        + wrap_nwisa(["  , nwisa_sb_id_in", "  , nwisa_sb_id_out"],
                     markers, "nwisa.id_dp.port_list") + [");"]))
    s.append(Site(
        "nwisa.id_dp.inputs", "id_dp",
        ["input   [72 :0]  ifu_idu_ib_inst2_data;"], "after",
        wrap_nwisa(["input   [103:0]  nwisa_sb_id_in;"],
                   markers, "nwisa.id_dp.inputs")))
    s.append(Site(
        "nwisa.id_dp.outputs", "id_dp",
        ["output  [177:0]  dp_id_pipedown_inst3_data;"], "after",
        wrap_nwisa(["output  [103:0]  nwisa_sb_id_out;"],
                   markers, "nwisa.id_dp.outputs")))
    s.append(Site(
        "nwisa.id_dp.regs", "id_dp",
        ["reg     [177:0]  id_split_short2_inst1_data;"], "after",
        wrap_nwisa(["reg     [103:0]  nwisa_sb_id_r;"],
                   markers, "nwisa.id_dp.regs")))
    body = [
        "always @(posedge id_inst_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        "    nwisa_sb_id_r[103:0] <= 104'd0;",
        "  else if(rtu_idu_flush_fe)",
        "    nwisa_sb_id_r[103:0] <= 104'd0;",
        "  else if(!ctrl_dp_id_stall)",
        "    nwisa_sb_id_r[103:0] <= nwisa_sb_id_in[103:0];",
        "  else",
        "    nwisa_sb_id_r[103:0] <= nwisa_sb_id_r[103:0];",
        "end",
        "assign nwisa_sb_id_out[103:0] = nwisa_sb_id_r[103:0];",
    ]
    s.append(Site(
        "nwisa.id_dp.sb_reg", "id_dp",
        ["//----------------------------------------------------------",
         "//                ID/IR pipeline registers",
         "//----------------------------------------------------------"],
        "before", wrap_nwisa(body, markers, "nwisa.id_dp.sb_reg") + [""]))
    return s


# ---- ct_idu_ir_dp.v -------------------------------------------------------

def _nwisa_ir_dp_sites(markers: bool = True) -> list[Site]:
    s: list[Site] = []
    s.append(Site(
        "nwisa.ir_dp.port_list", "ir_dp",
        ["  vrt_dp_inst3_srcvm_data", ");"], "replace", [],
        replace_with=["  vrt_dp_inst3_srcvm_data"]
        + wrap_nwisa(["  , nwisa_sb_id_in", "  , nwisa_sb_ir_out"],
                     markers, "nwisa.ir_dp.port_list") + [");"]))
    s.append(Site(
        "nwisa.ir_dp.inputs", "ir_dp",
        ["input   [177:0]  dp_id_pipedown_inst3_data;"], "after",
        wrap_nwisa(["input   [103:0]  nwisa_sb_id_in;"],
                   markers, "nwisa.ir_dp.inputs")))
    s.append(Site(
        "nwisa.ir_dp.outputs", "ir_dp",
        ["output  [270:0]  dp_ir_inst3_data;"], "after",
        wrap_nwisa(["output  [103:0]  nwisa_sb_ir_out;"],
                   markers, "nwisa.ir_dp.outputs")))
    s.append(Site(
        "nwisa.ir_dp.regs", "ir_dp",
        ["reg     [177:0]  ir_inst3_data;"], "after",
        wrap_nwisa(["reg     [103:0]  nwisa_sb_ir_r;"],
                   markers, "nwisa.ir_dp.regs")))
    body = [
        "always @(posedge ir_inst_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        "    nwisa_sb_ir_r[103:0] <= 104'd0;",
        "  else if(!ctrl_ir_stall)",
        "    nwisa_sb_ir_r[103:0] <= nwisa_sb_id_in[103:0];",
        "  else",
        "    nwisa_sb_ir_r[103:0] <= nwisa_sb_ir_r[103:0];",
        "end",
        "assign nwisa_sb_ir_out[103:0] = nwisa_sb_ir_r[103:0];",
    ]
    s.append(Site(
        "nwisa.ir_dp.sb_reg", "ir_dp",
        ["//==========================================================",
         "//                IR/IS pipeline registers",
         "//=========================================================="],
        "before", wrap_nwisa(body, markers, "nwisa.ir_dp.sb_reg") + [""]))
    return s


# ---- ct_idu_is_pipe_entry.v ----------------------------------------------

def _nwisa_pipe_entry_sites(markers: bool = True) -> list[Site]:
    s: list[Site] = []
    s.append(Site(
        "nwisa.pipe_entry.port_list", "pipe_entry",
        ["  x_read_data", ");"], "replace", [],
        replace_with=wrap_nwisa(
            ["  x_create_nwisa,", "  x_read_nwisa,"],
            markers, "nwisa.pipe_entry.port_list")
        + ["  x_read_data", ");"]))
    s.append(Site(
        "nwisa.pipe_entry.inputs", "pipe_entry",
        ["input   [270:0]  x_create_data;"], "after",
        wrap_nwisa(["input   [25 :0]  x_create_nwisa;"],
                   markers, "nwisa.pipe_entry.inputs")))
    s.append(Site(
        "nwisa.pipe_entry.outputs", "pipe_entry",
        ["output  [270:0]  x_read_data;"], "after",
        wrap_nwisa(["output  [25 :0]  x_read_nwisa;"],
                   markers, "nwisa.pipe_entry.outputs")))
    s.append(Site(
        "nwisa.pipe_entry.regs", "pipe_entry",
        ["reg     [31 :0]  entry_opcode;"], "after",
        wrap_nwisa(["reg     [25 :0]  entry_nwisa_sb;"],
                   markers, "nwisa.pipe_entry.regs")))
    body = [
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        "    entry_nwisa_sb[25:0] <= 26'd0;",
        "  else if(x_create_dp_en)",
        "    entry_nwisa_sb[25:0] <= x_create_nwisa[25:0];",
        "  else",
        "    entry_nwisa_sb[25:0] <= entry_nwisa_sb[25:0];",
        "end",
    ]
    s.append(Site(
        "nwisa.pipe_entry.staging", "pipe_entry",
        ["//rename for read output"], "before",
        wrap_nwisa(body, markers, "nwisa.pipe_entry.staging") + [""]))
    s.append(Site(
        "nwisa.pipe_entry.read_assign", "pipe_entry",
        ["assign x_read_data[IS_OPCODE:IS_OPCODE-31]            = entry_opcode[31:0];"],
        "after",
        wrap_nwisa(["assign x_read_nwisa[25:0]                = entry_nwisa_sb[25:0];"],
                   markers, "nwisa.pipe_entry.read_assign")))
    return s


# ---- ct_idu_is_dp.v -------------------------------------------------------

NWISA_IS_DP_PORTS = [
    "  nwisa_sb_ir_in,",
    "  nwisa_biq_in0,",
    "  nwisa_biq_in1,",
    "  nwisa_biq_in2,",
    "  nwisa_biq_in3,",
    "  nwisa_sb_is_out,",
    "  nwisa_biq_create0,",
    "  nwisa_biq_create1,",
    "  nwisa_biq_bypass,",
    "  idu_rtu_rob_create0_nwisa_sb,",
    "  idu_rtu_rob_create1_nwisa_sb,",
    "  idu_rtu_rob_create2_nwisa_sb,",
    "  idu_rtu_rob_create3_nwisa_sb",
]


def _nwisa_is_dp_sites(markers: bool = True) -> list[Site]:
    s: list[Site] = []
    s.append(Site(
        "nwisa.is_dp.port_list", "is_dp",
        ["  viq1_viq_create1_entry", ");"], "replace", [],
        replace_with=["  viq1_viq_create1_entry"]
        + wrap_nwisa([("  , " + p.lstrip()) for p in NWISA_IS_DP_PORTS],
                     markers, "nwisa.is_dp.port_list")
        + [");"]))
    ins = [
        "input   [103:0]  nwisa_sb_ir_in;",
        "input   [80 :0]  nwisa_biq_in0;",
        "input   [80 :0]  nwisa_biq_in1;",
        "input   [80 :0]  nwisa_biq_in2;",
        "input   [80 :0]  nwisa_biq_in3;",
    ]
    s.append(Site("nwisa.is_dp.inputs", "is_dp",
                  ["input   [270:0]  dp_ir_inst3_data;"], "after",
                  wrap_nwisa(ins, markers, "nwisa.is_dp.inputs")))
    outs = [
        "output  [103:0]  nwisa_sb_is_out;",
        "output  [80 :0]  nwisa_biq_create0;",
        "output  [80 :0]  nwisa_biq_create1;",
        "output  [80 :0]  nwisa_biq_bypass;",
        "output  [25 :0]  idu_rtu_rob_create0_nwisa_sb;",
        "output  [25 :0]  idu_rtu_rob_create1_nwisa_sb;",
        "output  [25 :0]  idu_rtu_rob_create2_nwisa_sb;",
        "output  [25 :0]  idu_rtu_rob_create3_nwisa_sb;",
    ]
    s.append(Site("nwisa.is_dp.outputs", "is_dp",
                  ["output  [39 :0]  idu_rtu_rob_create3_data;"], "after",
                  wrap_nwisa(outs, markers, "nwisa.is_dp.outputs")))
    regs = []
    # Output ports driven from always @(*) blocks below must be re-declared
    # as reg (Verilog-2001 port re-declaration, same pattern as the legacy
    # idu_rtu_rob_create*_data outputs); otherwise tools reject the
    # procedural assignment to an implicit net.
    for i in range(3):
        regs.append(f"reg     [25 :0]  idu_rtu_rob_create{i}_nwisa_sb;")
    for i in range(4):
        regs.append(f"reg     [25 :0]  is_inst{i}_create_nwisa_sb;")
    regs += [
        "reg     [80 :0]  is_biq_create0_nwisa;",
        "reg     [80 :0]  is_biq_create1_nwisa;",
    ]
    s.append(Site("nwisa.is_dp.regs", "is_dp",
                  ["reg     [270:0]  is_inst0_create_data;"], "after",
                  wrap_nwisa(regs, markers, "nwisa.is_dp.regs")))
    wires = [f"wire    [25 :0]  is_inst{i}_read_nwisa_sb;" for i in range(4)]
    s.append(Site("nwisa.is_dp.wires", "is_dp",
                  ["wire    [270:0]  is_inst0_read_data;"], "after",
                  wrap_nwisa(wires, markers, "nwisa.is_dp.wires")))

    # pipe_entry instance connections: .x_create_nwisa / .x_read_nwisa
    for i in range(4):
        anchor = (f"  .x_create_data                           "
                  f"(is_inst{i}_create_data                   ),")
        s.append(Site(
            f"nwisa.is_dp.pipe{i}.conns", "is_dp",
            [anchor], "after",
            wrap_nwisa([
                _nw_conn("x_create_nwisa", f"is_inst{i}_create_nwisa_sb"),
                _nw_conn("x_read_nwisa", f"is_inst{i}_read_nwisa_sb"),
            ], markers, f"nwisa.is_dp.pipe{i}.conns")))

    # main NWISA logic block before endmodule
    body: list[str] = [
        "// Pass 3 P3-C NWISA sideband shift muxes (same ctrl_xx_is_inst_*_sel",
        "// as legacy IS data), BIQ 81-bit view create muxes, ROB create",
        "// sideband outputs.",
        "wire [25:0] dp_ir_inst0_nwisa_sb = nwisa_sb_ir_in[0*26 +: 26];",
        "wire [25:0] dp_ir_inst1_nwisa_sb = nwisa_sb_ir_in[1*26 +: 26];",
        "wire [25:0] dp_ir_inst2_nwisa_sb = nwisa_sb_ir_in[2*26 +: 26];",
        "wire [25:0] dp_ir_inst3_nwisa_sb = nwisa_sb_ir_in[3*26 +: 26];",
        "always @( dp_ir_inst0_nwisa_sb[25:0]",
        "       or is_inst2_read_nwisa_sb[25:0]",
        "       or ctrl_xx_is_inst0_sel[1:0])",
        "begin",
        "  case(ctrl_xx_is_inst0_sel[1:0])",
        "    2'b01  : is_inst0_create_nwisa_sb[25:0] = is_inst2_read_nwisa_sb[25:0];",
        "    2'b10  : is_inst0_create_nwisa_sb[25:0] = dp_ir_inst0_nwisa_sb[25:0];",
        "    default: is_inst0_create_nwisa_sb[25:0] = {26{1'bx}};",
        "  endcase",
        "end",
        "always @( dp_ir_inst0_nwisa_sb[25:0]",
        "       or ctrl_xx_is_inst_sel[2:0]",
        "       or dp_ir_inst1_nwisa_sb[25:0]",
        "       or is_inst3_read_nwisa_sb[25:0])",
        "begin",
        "  case(ctrl_xx_is_inst_sel[2:0])",
        "    3'b001 : is_inst1_create_nwisa_sb[25:0] = is_inst3_read_nwisa_sb[25:0];",
        "    3'b010 : is_inst1_create_nwisa_sb[25:0] = dp_ir_inst0_nwisa_sb[25:0];",
        "    3'b100 : is_inst1_create_nwisa_sb[25:0] = dp_ir_inst1_nwisa_sb[25:0];",
        "    default: is_inst1_create_nwisa_sb[25:0] = {26{1'bx}};",
        "  endcase",
        "end",
        "always @( dp_ir_inst0_nwisa_sb[25:0]",
        "       or ctrl_xx_is_inst_sel[2:0]",
        "       or dp_ir_inst1_nwisa_sb[25:0]",
        "       or dp_ir_inst2_nwisa_sb[25:0])",
        "begin",
        "  case(ctrl_xx_is_inst_sel[2:0])",
        "    3'b001 : is_inst2_create_nwisa_sb[25:0] = dp_ir_inst0_nwisa_sb[25:0];",
        "    3'b010 : is_inst2_create_nwisa_sb[25:0] = dp_ir_inst1_nwisa_sb[25:0];",
        "    3'b100 : is_inst2_create_nwisa_sb[25:0] = dp_ir_inst2_nwisa_sb[25:0];",
        "    default: is_inst2_create_nwisa_sb[25:0] = {26{1'bx}};",
        "  endcase",
        "end",
        "always @( ctrl_xx_is_inst_sel[2:0]",
        "       or dp_ir_inst1_nwisa_sb[25:0]",
        "       or dp_ir_inst2_nwisa_sb[25:0]",
        "       or dp_ir_inst3_nwisa_sb[25:0])",
        "begin",
        "  case(ctrl_xx_is_inst_sel[2:0])",
        "    3'b001 : is_inst3_create_nwisa_sb[25:0] = dp_ir_inst1_nwisa_sb[25:0];",
        "    3'b010 : is_inst3_create_nwisa_sb[25:0] = dp_ir_inst2_nwisa_sb[25:0];",
        "    3'b100 : is_inst3_create_nwisa_sb[25:0] = dp_ir_inst3_nwisa_sb[25:0];",
        "    default: is_inst3_create_nwisa_sb[25:0] = {26{1'bx}};",
        "  endcase",
        "end",
        "assign nwisa_sb_is_out[103:0] = {is_inst3_read_nwisa_sb[25:0],",
        "                                 is_inst2_read_nwisa_sb[25:0],",
        "                                 is_inst1_read_nwisa_sb[25:0],",
        "                                 is_inst0_read_nwisa_sb[25:0]};",
        "",
        "// NWISA BIQ 81-bit view create muxes (same create sel as legacy)",
    ]
    for sel, tgt in (("create0", "is_biq_create0_nwisa"),
                     ("create1", "is_biq_create1_nwisa")):
        body += [
            "always @( nwisa_biq_in0[80:0]",
            "       or nwisa_biq_in1[80:0]",
            "       or nwisa_biq_in2[80:0]",
            "       or nwisa_biq_in3[80:0]",
            f"       or ctrl_dp_is_dis_biq_{sel}_sel[1:0])",
            "begin",
            f"  case(ctrl_dp_is_dis_biq_{sel}_sel[1:0])",
        ]
        for i in range(4):
            body.append(
                f"    2'd{i}: {tgt}[80:0] = nwisa_biq_in{i}[80:0];")
        body += [
            f"    default: {tgt}[80:0] = {{81{{1'bx}}}};",
            "  endcase",
            "end",
        ]
    body += [
        "assign nwisa_biq_create0[80:0] = {81{ctrl_biq_create0_gateclk_en}}",
        "                                   & is_biq_create0_nwisa[80:0];",
        "assign nwisa_biq_create1[80:0] = {81{ctrl_biq_create1_gateclk_en}}",
        "                                   & is_biq_create1_nwisa[80:0];",
        "assign nwisa_biq_bypass[80:0]  = is_biq_create0_nwisa[80:0];",
        "",
        "// NWISA per-create ROB sideband (same ctrl_dp_is_dis_rob_create*_sel",
        "// as legacy ROB create payload; slot mapping = first inst of group).",
        "always @( is_inst0_read_nwisa_sb[25:0]",
        "       or ctrl_dp_is_dis_rob_create0_sel[1:0])",
        "begin",
        "  case(ctrl_dp_is_dis_rob_create0_sel[1:0])",
        "    2'd0: idu_rtu_rob_create0_nwisa_sb[25:0] = is_inst0_read_nwisa_sb[25:0];",
        "    2'd1: idu_rtu_rob_create0_nwisa_sb[25:0] = is_inst0_read_nwisa_sb[25:0];",
        "    2'd2: idu_rtu_rob_create0_nwisa_sb[25:0] = is_inst0_read_nwisa_sb[25:0];",
        "    default: idu_rtu_rob_create0_nwisa_sb[25:0] = {26{1'bx}};",
        "  endcase",
        "end",
        "always @( is_inst1_read_nwisa_sb[25:0]",
        "       or is_inst2_read_nwisa_sb[25:0]",
        "       or is_inst3_read_nwisa_sb[25:0]",
        "       or ctrl_dp_is_dis_rob_create1_sel[2:0])",
        "begin",
        "  case(ctrl_dp_is_dis_rob_create1_sel[2:0])",
        "    3'd0: idu_rtu_rob_create1_nwisa_sb[25:0] = is_inst1_read_nwisa_sb[25:0];",
        "    3'd1: idu_rtu_rob_create1_nwisa_sb[25:0] = is_inst1_read_nwisa_sb[25:0];",
        "    3'd2: idu_rtu_rob_create1_nwisa_sb[25:0] = is_inst2_read_nwisa_sb[25:0];",
        "    3'd3: idu_rtu_rob_create1_nwisa_sb[25:0] = is_inst3_read_nwisa_sb[25:0];",
        "    3'd4: idu_rtu_rob_create1_nwisa_sb[25:0] = is_inst1_read_nwisa_sb[25:0];",
        "    default: idu_rtu_rob_create1_nwisa_sb[25:0] = {26{1'bx}};",
        "  endcase",
        "end",
        "always @( is_inst2_read_nwisa_sb[25:0]",
        "       or is_inst3_read_nwisa_sb[25:0]",
        "       or ctrl_dp_is_dis_rob_create2_sel[1:0])",
        "begin",
        "  case(ctrl_dp_is_dis_rob_create2_sel[1:0])",
        "    2'd0: idu_rtu_rob_create2_nwisa_sb[25:0] = is_inst2_read_nwisa_sb[25:0];",
        "    2'd2: idu_rtu_rob_create2_nwisa_sb[25:0] = is_inst2_read_nwisa_sb[25:0];",
        "    2'd3: idu_rtu_rob_create2_nwisa_sb[25:0] = is_inst3_read_nwisa_sb[25:0];",
        "    default: idu_rtu_rob_create2_nwisa_sb[25:0] = {26{1'bx}};",
        "  endcase",
        "end",
        "assign idu_rtu_rob_create3_nwisa_sb[25:0] = is_inst3_read_nwisa_sb[25:0];",
    ]
    s.append(Site("nwisa.is_dp.logic", "is_dp",
                  ["endmodule"], "before",
                  wrap_nwisa(body, markers, "nwisa.is_dp.logic") + [""]))
    return s


# ---- ct_idu_is_biq_entry.v ------------------------------------------------

def _nwisa_biq_entry_sites(markers: bool = True) -> list[Site]:
    s: list[Site] = []
    s.append(Site(
        "nwisa.biq_entry.port_list", "entry",
        ["  x_vld,", "  x_vld_with_frz", ");"], "before",
        wrap_nwisa(["  x_create_nwisa,", "  x_read_nwisa,"],
                   markers, "nwisa.biq_entry.port_list")))
    s.append(Site(
        "nwisa.biq_entry.inputs", "entry",
        ["input   [81:0]  x_create_data;"], "after",
        wrap_nwisa(["input   [80 :0]  x_create_nwisa;"],
                   markers, "nwisa.biq_entry.inputs")))
    s.append(Site(
        "nwisa.biq_entry.outputs", "entry",
        ["output  [81:0]  x_read_data;"], "after",
        wrap_nwisa(["output  [80 :0]  x_read_nwisa;"],
                   markers, "nwisa.biq_entry.outputs")))
    s.append(Site(
        "nwisa.biq_entry.regs", "entry",
        ["reg     [31:0]  opcode;"], "after",
        wrap_nwisa(["reg     [80 :0]  nwisa_biq_r;"],
                   markers, "nwisa.biq_entry.regs")))
    body = [
        "always @(posedge create_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        "    nwisa_biq_r[80:0] <= 81'd0;",
        "  else if(x_create_dp_en)",
        "    nwisa_biq_r[80:0] <= x_create_nwisa[80:0];",
        "  else",
        "    nwisa_biq_r[80:0] <= nwisa_biq_r[80:0];",
        "end",
    ]
    s.append(Site(
        "nwisa.biq_entry.staging", "entry",
        ["//==========================================================",
         "//                 Instruction Information",
         "//=========================================================="],
        "before", wrap_nwisa(body, markers, "nwisa.biq_entry.staging") + [""]))
    s.append(Site(
        "nwisa.biq_entry.read_assign", "entry",
        ["assign x_read_data[BIQ_OPCODE:BIQ_OPCODE-31] = opcode[31:0];"],
        "after",
        wrap_nwisa(["assign x_read_nwisa[80:0]                    = nwisa_biq_r[80:0];"],
                   markers, "nwisa.biq_entry.read_assign")))
    return s


# ---- ct_idu_is_biq.v ------------------------------------------------------

def _nwisa_biq_iq_sites(markers: bool = True) -> list[Site]:
    n = 12
    w = 81
    s: list[Site] = []
    s.append(Site(
        "nwisa.biq.port_list", "iq",
        ["  vfpu_idu_ex1_pipe7_preg_dupx", ");"], "replace", [],
        replace_with=["  vfpu_idu_ex1_pipe7_preg_dupx"]
        + wrap_nwisa([
            "  , dp_biq_bypass_nwisa",
            "  , dp_biq_create0_nwisa",
            "  , dp_biq_create1_nwisa",
            "  , biq_dp_issue_read_nwisa",
        ], markers, "nwisa.biq.port_list") + [");"]))
    s.append(Site(
        "nwisa.biq.inputs", "iq",
        ["input   [81:0]  dp_biq_create1_data;"], "after",
        wrap_nwisa([
            "input   [80 :0]  dp_biq_bypass_nwisa;",
            "input   [80 :0]  dp_biq_create0_nwisa;",
            "input   [80 :0]  dp_biq_create1_nwisa;",
        ], markers, "nwisa.biq.inputs")))
    s.append(Site(
        "nwisa.biq.outputs", "iq",
        ["output  [81:0]  biq_dp_issue_read_data;"], "after",
        wrap_nwisa(["output  [80 :0]  biq_dp_issue_read_nwisa;"],
                   markers, "nwisa.biq.outputs")))
    decls: list[str] = []
    for i in range(n):
        decls.append(f"reg     [{w-1} :0]  biq_entry{i}_create_nwisa;")
    for i in range(n):
        decls.append(f"wire    [{w-1} :0]  biq_entry{i}_read_nwisa;")
    decls.append(f"reg     [{w-1} :0]  biq_entry_read_nwisa;")
    s.append(Site(
        "nwisa.biq.decls", "iq",
        ["reg     [81:0]  biq_entry0_create_data;"], "after",
        wrap_nwisa(decls, markers, "nwisa.biq.decls")))
    # create selectors
    body: list[str] = [
        "// Pass 3 P3-C NWISA 81-bit BIQ view create selectors mirroring the",
        "// legacy create data mux (same biq_entry_create_sel per entry).",
    ]
    for i in range(n):
        body += [
            f"always @( biq_entry_create_sel[{i}]",
            "       or dp_biq_create1_nwisa[80:0]",
            "       or dp_biq_create0_nwisa[80:0])",
            "begin",
            f"  if(!biq_entry_create_sel[{i}])",
            f"    biq_entry{i}_create_nwisa[80:0] = dp_biq_create0_nwisa[80:0];",
            "  else",
            f"    biq_entry{i}_create_nwisa[80:0] = dp_biq_create1_nwisa[80:0];",
            "end",
        ]
    s.append(Site(
        "nwisa.biq.create_sels", "iq",
        ['// &Instance("ct_idu_is_biq_entry", "x_ct_idu_is_biq_entry0"); @755'],
        "before", wrap_nwisa(body, markers, "nwisa.biq.create_sels") + [""]))
    # per-entry connections
    for i in range(n):
        anchor = _nw_conn("x_read_data", f"biq_entry{i}_read_data", comma=True)
        s.append(Site(
            f"nwisa.biq.entry{i}.conns", "iq",
            [anchor], "after",
            wrap_nwisa([
                _nw_conn("x_create_nwisa", f"biq_entry{i}_create_nwisa"),
                _nw_conn("x_read_nwisa", f"biq_entry{i}_read_nwisa"),
            ], markers, f"nwisa.biq.entry{i}.conns")))
    # issue read mux + bypass
    body = [
        "// Pass 3 P3-C NWISA 81-bit BIQ view issue read mux + bypass.",
        "always @( biq_entry0_read_nwisa[80:0]",
    ]
    for i in range(1, n):
        body.append(f"       or biq_entry{i}_read_nwisa[80:0]")
    body += [
        "       or biq_entry_issue_en[11:0])",
        "begin",
        "  case (biq_entry_issue_en[11:0])",
    ]
    for i in range(n):
        body.append(
            f"    12'h{1 << i:03x}: biq_entry_read_nwisa[80:0] = "
            f"biq_entry{i}_read_nwisa[80:0];")
    body += [
        "    default: biq_entry_read_nwisa[80:0] = {81{1'bx}};",
        "  endcase",
        "end",
        "assign biq_dp_issue_read_nwisa[80:0] =",
        "         (biq_create_bypass_empty)",
        "         ? dp_biq_bypass_nwisa[80:0]",
        "         : biq_entry_read_nwisa[80:0];",
    ]
    s.append(Site(
        "nwisa.biq.issue", "iq",
        ["//if no entry valid, select bypass path"], "before",
        wrap_nwisa(body, markers, "nwisa.biq.issue") + [""]))
    return s


# ---- ct_idu_rf_dp.v -------------------------------------------------------

def _nwisa_rf_dp_sites(markers: bool = True) -> list[Site]:
    s: list[Site] = []
    s.append(Site(
        "nwisa.rf_dp.port_list", "rf_dp",
        ["  viq1_xx_issue_en", ");"], "replace", [],
        replace_with=["  viq1_xx_issue_en"]
        + wrap_nwisa([
            "  , biq_dp_issue_read_nwisa",
            "  , idu_iu_rf_pipe2_nwisa_biq",
        ], markers, "nwisa.rf_dp.port_list") + [");"]))
    s.append(Site(
        "nwisa.rf_dp.inputs", "rf_dp",
        ["input   [81 :0]  biq_dp_issue_read_data;"], "after",
        wrap_nwisa(["input   [80 :0]  biq_dp_issue_read_nwisa;"],
                   markers, "nwisa.rf_dp.inputs")))
    s.append(Site(
        "nwisa.rf_dp.outputs", "rf_dp",
        ["output  [6  :0]  idu_iu_rf_pipe2_iid;"], "after",
        wrap_nwisa(["output  [80 :0]  idu_iu_rf_pipe2_nwisa_biq;"],
                   markers, "nwisa.rf_dp.outputs")))
    s.append(Site(
        "nwisa.rf_dp.regs", "rf_dp",
        ["reg     [81 :0]  rf_pipe2_data;"], "after",
        wrap_nwisa(["reg     [80 :0]  rf_pipe2_nwisa_biq;"],
                   markers, "nwisa.rf_dp.regs")))
    body = [
        "always @(posedge rf_pipe2_clk or negedge cpurst_b)",
        "begin",
        "  if(!cpurst_b)",
        "    rf_pipe2_nwisa_biq[80:0] <= 81'd0;",
        "  else if(biq_xx_issue_en)",
        "    rf_pipe2_nwisa_biq[80:0] <= biq_dp_issue_read_nwisa[80:0];",
        "  else",
        "    rf_pipe2_nwisa_biq[80:0] <= rf_pipe2_nwisa_biq[80:0];",
        "end",
    ]
    s.append(Site(
        "nwisa.rf_dp.staging", "rf_dp",
        ["always @(posedge rf_pipe2_clk or negedge cpurst_b)",
         "begin",
         "  if(!cpurst_b) begin",
         "    rf_pipe2_iq_entry[11:0]       <= 12'b0;",
         "    rf_pipe2_data[BIQ_WIDTH-1:0]  <= {BIQ_WIDTH{1'b0}};"],
        "before", wrap_nwisa(body, markers, "nwisa.rf_dp.staging") + [""]))
    s.append(Site(
        "nwisa.rf_dp.output_assign", "rf_dp",
        ["assign idu_iu_rf_pipe2_iid[6:0]     = rf_pipe2_data[BIQ_IID:BIQ_IID-6];"],
        "after",
        wrap_nwisa(["assign idu_iu_rf_pipe2_nwisa_biq[80:0] = rf_pipe2_nwisa_biq[80:0];"],
                   markers, "nwisa.rf_dp.output_assign")))
    return s



# ---- ct_idu_top.v ---------------------------------------------------------

NWISA_IDU_TOP_PORTS = [
    "  nwisa_sb_id_in,",
    "  nwisa_biq_slot0,",
    "  nwisa_biq_slot1,",
    "  nwisa_biq_slot2,",
    "  nwisa_biq_slot3,",
    "  nwisa_sb_is_out,",
    "  idu_rtu_rob_create0_nwisa_sb,",
    "  idu_rtu_rob_create1_nwisa_sb,",
    "  idu_rtu_rob_create2_nwisa_sb,",
    "  idu_rtu_rob_create3_nwisa_sb,",
    "  idu_iu_rf_pipe2_nwisa_biq",
]


def _nwisa_idu_top_sites(markers: bool = True) -> list[Site]:
    s: list[Site] = []
    s.append(Site(
        "nwisa.top.port_list", "top",
        ["  vfpu_idu_vdiv_wb_stall", ");"], "replace", [],
        replace_with=["  vfpu_idu_vdiv_wb_stall"]
        + wrap_nwisa([("  , " + p.lstrip()) for p in NWISA_IDU_TOP_PORTS],
                     markers, "nwisa.top.port_list")
        + [");"]))
    ins = [
        "input   [103:0]  nwisa_sb_id_in;",
        "input   [80 :0]  nwisa_biq_slot0;",
        "input   [80 :0]  nwisa_biq_slot1;",
        "input   [80 :0]  nwisa_biq_slot2;",
        "input   [80 :0]  nwisa_biq_slot3;",
    ]
    s.append(Site("nwisa.top.inputs", "top",
                  ["input   [72 :0]  ifu_idu_ib_inst0_data;"], "after",
                  wrap_nwisa(ins, markers, "nwisa.top.inputs")))
    outs = [
        "output  [103:0]  nwisa_sb_is_out;",
        "output  [25 :0]  idu_rtu_rob_create0_nwisa_sb;",
        "output  [25 :0]  idu_rtu_rob_create1_nwisa_sb;",
        "output  [25 :0]  idu_rtu_rob_create2_nwisa_sb;",
        "output  [25 :0]  idu_rtu_rob_create3_nwisa_sb;",
        "output  [80 :0]  idu_iu_rf_pipe2_nwisa_biq;",
    ]
    s.append(Site("nwisa.top.outputs", "top",
                  ["output  [39 :0]  idu_rtu_rob_create0_data;"], "after",
                  wrap_nwisa(outs, markers, "nwisa.top.outputs")))
    wires = [
        "wire    [103:0]  nwisa_sb_id_w;",
        "wire    [103:0]  nwisa_sb_ir_w;",
        "wire    [80 :0]  nwisa_biq_create0_w;",
        "wire    [80 :0]  nwisa_biq_create1_w;",
        "wire    [80 :0]  nwisa_biq_bypass_w;",
        "wire    [80 :0]  nwisa_biq_issue_read_w;",
    ]
    s.append(Site("nwisa.top.wires", "top",
                  ["wire    [81 :0]  biq_dp_issue_read_data;"], "after",
                  wrap_nwisa(wires, markers, "nwisa.top.wires")))

    # 1) id_dp instance connections
    a = "  .ifu_idu_ib_inst0_data           (ifu_idu_ib_inst0_data          ),"
    s.append(Site("nwisa.top.id_dp.conns", "top", [a], "after",
                  wrap_nwisa([
                      "  .nwisa_sb_id_in                 (nwisa_sb_id_in                ),",
                      "  .nwisa_sb_id_out                (nwisa_sb_id_w                 ),",
                  ], markers, "nwisa.top.id_dp.conns")))
    # 2) ir_dp instance connections
    a = "  .ctrl_dp_ir_inst0_vld       (ctrl_dp_ir_inst0_vld      ),"
    s.append(Site("nwisa.top.ir_dp.conns", "top", [a], "after",
                  wrap_nwisa([
                      "  .nwisa_sb_id_in             (nwisa_sb_id_w              ),",
                      "  .nwisa_sb_ir_out            (nwisa_sb_ir_w             ),",
                  ], markers, "nwisa.top.ir_dp.conns")))
    # 3) is_dp instance connections
    a = "  .idu_rtu_rob_create0_data                (idu_rtu_rob_create0_data               ),"
    isdp_conns = [
        "  .nwisa_sb_ir_in                         (nwisa_sb_ir_w                         ),",
        "  .nwisa_biq_in0                          (nwisa_biq_slot0                       ),",
        "  .nwisa_biq_in1                          (nwisa_biq_slot1                       ),",
        "  .nwisa_biq_in2                          (nwisa_biq_slot2                       ),",
        "  .nwisa_biq_in3                          (nwisa_biq_slot3                       ),",
        "  .nwisa_sb_is_out                        (nwisa_sb_is_out                       ),",
        "  .nwisa_biq_create0                      (nwisa_biq_create0_w                   ),",
        "  .nwisa_biq_create1                      (nwisa_biq_create1_w                   ),",
        "  .nwisa_biq_bypass                       (nwisa_biq_bypass_w                    ),",
        "  .idu_rtu_rob_create0_nwisa_sb           (idu_rtu_rob_create0_nwisa_sb          ),",
        "  .idu_rtu_rob_create1_nwisa_sb           (idu_rtu_rob_create1_nwisa_sb          ),",
        "  .idu_rtu_rob_create2_nwisa_sb           (idu_rtu_rob_create2_nwisa_sb          ),",
        "  .idu_rtu_rob_create3_nwisa_sb           (idu_rtu_rob_create3_nwisa_sb          ),",
    ]
    s.append(Site("nwisa.top.is_dp.conns", "top", [a], "after",
                  wrap_nwisa(isdp_conns, markers, "nwisa.top.is_dp.conns")))
    # 4) is_biq instance connections
    a = "  .biq_top_biq_entry_cnt                   (biq_top_biq_entry_cnt                  ),"
    s.append(Site("nwisa.top.is_biq.conns", "top", [a], "after",
                  wrap_nwisa([
                      "  .dp_biq_bypass_nwisa                     (nwisa_biq_bypass_w                    ),",
                      "  .dp_biq_create0_nwisa                    (nwisa_biq_create0_w                   ),",
                      "  .dp_biq_create1_nwisa                    (nwisa_biq_create1_w                   ),",
                      "  .biq_dp_issue_read_nwisa                 (nwisa_biq_issue_read_w                ),",
                  ], markers, "nwisa.top.is_biq.conns")))
    # 5) rf_dp instance connections
    a = "  .idu_iu_rf_pipe2_iid                    (idu_iu_rf_pipe2_iid                   ),"
    s.append(Site("nwisa.top.rf_dp.conns", "top", [a], "after",
                  wrap_nwisa([
                      "  .biq_dp_issue_read_nwisa                 (nwisa_biq_issue_read_w                ),",
                      "  .idu_iu_rf_pipe2_nwisa_biq               (idu_iu_rf_pipe2_nwisa_biq             ),",
                  ], markers, "nwisa.top.rf_dp.conns")))
    return s


# ---------------------------------------------------------------------------
# Generation / validation driver
# ---------------------------------------------------------------------------

def load_baseline(relpath: str, baseline_ref: str,
                  baseline_dir: Path | None) -> str:
    if baseline_dir is not None:
        candidate = baseline_dir / relpath
        if not candidate.exists():
            # allow a flat directory of vendor files for lightweight fixtures
            candidate = baseline_dir / Path(relpath).name
        return candidate.read_text()
    cmd = ["git", "show", f"{baseline_ref}:{relpath}"]
    res = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"failed to read baseline {baseline_ref}:{relpath}: {res.stderr.strip()}"
        )
    return res.stdout


def generate_file(sp: QueueSpec, role: str, baseline_text: str,
                  markers: bool) -> tuple[str, list[Site]]:
    sites = build_sites(sp, markers)[role]
    lines = baseline_text.split("\n")
    trailing_newline = False
    if lines and lines[-1] == "":
        trailing_newline = True
        lines = lines[:-1]
    filename = sp.files[role]
    # Apply sites in table order.  Fail hard on missing/ambiguous anchors and
    # include the file name + line in the error.
    for site in sites:
        lines = apply_site(lines, site, filename)
    out = "\n".join(lines)
    if trailing_newline:
        out += "\n"
    return out, sites


def dedup_files(role_sites: dict[str, list[Site]], sp: QueueSpec
                ) -> dict[str, str]:
    """Map each unique filename to its role (BIQ has no shared filenames)."""
    out: dict[str, str] = {}
    for role, fname in sp.files.items():
        if fname in out:
            raise RuntimeError(f"duplicate filename {fname} in spec")
        out[fname] = role
    return out


def _generate_from_sites(filename: str, baseline_text: str,
                        sites: list[Site]) -> str:
    lines = baseline_text.split("\n")
    trailing_newline = False
    if lines and lines[-1] == "":
        trailing_newline = True
        lines = lines[:-1]
    for site in sites:
        lines = apply_site(lines, site, filename)
    out = "\n".join(lines)
    if trailing_newline:
        out += "\n"
    return out


def _target_has_p2d(target_dir: Path) -> bool:
    for fname in VIQ_GEN_FILES:
        path = target_dir / fname
        if path.exists() and "`ifdef UISA_P2D" in path.read_text():
            return True
    return False


def run_check_all(baseline_ref: str, baseline_dir: Path | None,
                  target_dir: Path, markers: bool) -> int:
    drift = False
    site_map = (build_viq_final_sites(markers)
                if _target_has_p2d(target_dir)
                else build_lsiq_final_sites(markers))
    for fname in ALL_GENERATED_FILES:
        rel = str(VENDOR_REL_DIR / fname)
        base_text = load_baseline(rel, baseline_ref, baseline_dir)
        try:
            gen_text = _generate_from_sites(fname, base_text, site_map[fname])
        except AnchorError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        target_path = target_dir / fname
        if not target_path.exists():
            print(f"MISSING {target_path}", file=sys.stderr)
            return 2
        actual_text = target_path.read_text()
        if actual_text == gen_text:
            print(f"OK   {fname}: {len(site_map[fname])} sites, byte-identical")
        else:
            drift = True
            a = gen_text.splitlines()
            b = actual_text.splitlines()
            diff = list(difflib.unified_diff(
                a, b, fromfile=f"generated/{fname}", tofile=f"tree/{fname}",
                lineterm=""))
            adds = sum(1 for x in diff if x.startswith("+") and not x.startswith("+++"))
            dels = sum(1 for x in diff if x.startswith("-") and not x.startswith("---"))
            print(f"DRIFT {fname}: {len(site_map[fname])} sites, +{adds}/-{dels} lines")
            for line in diff[:200]:
                print(line)
            if len(diff) > 200:
                print(f"... ({len(diff) - 200} more diff lines)")
    return 1 if drift else 0


def run_emit_all(baseline_ref: str, baseline_dir: Path | None,
                 out_dir: Path | None, markers: bool) -> int:
    site_map = build_viq_final_sites(markers)
    for fname in ALL_GENERATED_FILES:
        rel = str(VENDOR_REL_DIR / fname)
        base_text = load_baseline(rel, baseline_ref, baseline_dir)
        try:
            gen_text = _generate_from_sites(fname, base_text, site_map[fname])
        except AnchorError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        if out_dir is not None:
            dest = out_dir / fname
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(gen_text)
            print(f"WROTE {dest} ({len(site_map[fname])} sites)")
        else:
            diff = difflib.unified_diff(
                base_text.splitlines(), gen_text.splitlines(),
                fromfile=f"baseline/{fname}", tofile=f"generated/{fname}",
                lineterm="")
            for line in diff:
                print(line)
    return 0


LSIQ_GEN_FILES = [
    "ct_idu_is_dp.v",
    "ct_idu_is_pipe_entry.v",
    "ct_idu_is_lsiq.v",
    "ct_idu_is_lsiq_entry.v",
    "ct_idu_rf_dp.v",
    "ct_idu_top.v",
]


def _append_nwisa_sites(site_map: dict[str, list[Site]],
                       markers: bool = True) -> dict[str, list[Site]]:
    """Append the Pass 3 P3-C NWISA additive site family after legacy sites."""
    nw = {
        "ct_idu_id_dp.v": _nwisa_id_dp_sites(markers),
        "ct_idu_ir_dp.v": _nwisa_ir_dp_sites(markers),
        "ct_idu_is_pipe_entry.v": _nwisa_pipe_entry_sites(markers),
        "ct_idu_is_dp.v": _nwisa_is_dp_sites(markers),
        "ct_idu_is_biq.v": _nwisa_biq_iq_sites(markers),
        "ct_idu_is_biq_entry.v": _nwisa_biq_entry_sites(markers),
        "ct_idu_rf_dp.v": _nwisa_rf_dp_sites(markers),
        "ct_idu_top.v": _nwisa_idu_top_sites(markers),
    }
    for fname, sites in nw.items():
        site_map[fname] = site_map.get(fname, []) + sites
    return site_map


def _build_lsiq_legacy_sites(markers: bool = True) -> dict[str, list[Site]]:
    base = build_legacy_sites(markers)
    lsiq = QUEUE_SPECS["lsiq"]
    return {
        "ct_idu_id_dp.v": [],
        "ct_idu_ir_dp.v": [],
        "ct_idu_is_dp.v": base["ct_idu_is_dp.v"] + _lsiq_dp_sites(lsiq, markers),
        "ct_idu_is_pipe_entry.v": base["ct_idu_is_pipe_entry.v"],
        "ct_idu_is_biq.v": _iq_sites(BIQ_SPEC, False),
        "ct_idu_is_biq_entry.v": _biq_entry_sites(BIQ_SPEC, False),
        "ct_idu_is_lsiq.v": _lsiq_iq_sites(lsiq, markers),
        "ct_idu_is_lsiq_entry.v": _lsiq_entry_sites(lsiq, markers),
        "ct_idu_rf_dp.v": base["ct_idu_rf_dp.v"] + _lsiq_rf_dp_sites(lsiq, markers),
        "ct_idu_top.v": base["ct_idu_top.v"] + _lsiq_top_sites(markers),
        # Legacy-only queue files (AIQ0/AIQ1) must stay free of P2C blocks.
        "ct_idu_is_aiq0.v": base["ct_idu_is_aiq0.v"],
        "ct_idu_is_aiq0_entry.v": base["ct_idu_is_aiq0_entry.v"],
        "ct_idu_is_aiq1.v": base["ct_idu_is_aiq1.v"],
        "ct_idu_is_aiq1_entry.v": base["ct_idu_is_aiq1_entry.v"],
        # VIQ files carry no P2C blocks; byte-identical to vendor baseline.
        "ct_idu_is_viq0.v": [],
        "ct_idu_is_viq0_entry.v": [],
        "ct_idu_is_viq1.v": [],
        "ct_idu_is_viq1_entry.v": [],
    }


def build_lsiq_final_sites(markers: bool = True) -> dict[str, list[Site]]:
    """Final post-P2C site table: legacy P2A/P2B + P2C LSIQ + NWISA stage."""
    return _append_nwisa_sites(_build_lsiq_legacy_sites(markers), markers)


VIQ_GEN_FILES = [
    "ct_idu_is_dp.v",
    "ct_idu_is_pipe_entry.v",
    "ct_idu_is_viq0.v",
    "ct_idu_is_viq0_entry.v",
    "ct_idu_is_viq1.v",
    "ct_idu_is_viq1_entry.v",
    "ct_idu_rf_dp.v",
    "ct_idu_top.v",
]


def build_viq_final_sites(markers: bool = True) -> dict[str, list[Site]]:
    """Final post-P2D site table: legacy P2A/P2B + P2C LSIQ + P2D VIQ + NWISA."""
    base = _build_lsiq_legacy_sites(markers)
    viq0, viq1 = VIQ_SPECS
    legacy = {
        "ct_idu_id_dp.v": base["ct_idu_id_dp.v"],
        "ct_idu_ir_dp.v": base["ct_idu_ir_dp.v"],
        "ct_idu_is_dp.v": (
            base["ct_idu_is_dp.v"]
            + _viq_dp_sites(viq0, markers)
            + _viq_dp_sites(viq1, markers)
        ),
        "ct_idu_is_pipe_entry.v": base["ct_idu_is_pipe_entry.v"],
        "ct_idu_is_biq.v": base["ct_idu_is_biq.v"],
        "ct_idu_is_biq_entry.v": base["ct_idu_is_biq_entry.v"],
        "ct_idu_is_viq0.v": _viq_iq_sites(viq0, markers),
        "ct_idu_is_viq0_entry.v": _viq_entry_sites(viq0, markers),
        "ct_idu_is_viq1.v": _viq_iq_sites(viq1, markers),
        "ct_idu_is_viq1_entry.v": _viq_entry_sites(viq1, markers),
        "ct_idu_rf_dp.v": (
            base["ct_idu_rf_dp.v"]
            + _viq_rf_dp_sites(viq0, markers)
            + _viq_rf_dp_sites(viq1, markers)
        ),
        "ct_idu_top.v": base["ct_idu_top.v"] + _viq_top_sites(VIQ_SPECS, markers),
        "ct_idu_is_aiq0.v": base["ct_idu_is_aiq0.v"],
        "ct_idu_is_aiq0_entry.v": base["ct_idu_is_aiq0_entry.v"],
        "ct_idu_is_aiq1.v": base["ct_idu_is_aiq1.v"],
        "ct_idu_is_aiq1_entry.v": base["ct_idu_is_aiq1_entry.v"],
        "ct_idu_is_lsiq.v": base["ct_idu_is_lsiq.v"],
        "ct_idu_is_lsiq_entry.v": base["ct_idu_is_lsiq_entry.v"],
    }
    return _append_nwisa_sites(legacy, markers)


def generate_viq_all(baseline_ref: str, baseline_dir: Path | None,
                     markers: bool) -> dict[str, tuple[str, list[Site]]]:
    site_map = build_viq_final_sites(markers)
    out: dict[str, tuple[str, list[Site]]] = {}
    for fname in VIQ_GEN_FILES:
        rel = str(VENDOR_REL_DIR / fname)
        base_text = load_baseline(rel, baseline_ref, baseline_dir)
        gen_text = _generate_from_sites(fname, base_text, site_map[fname])
        out[fname] = (gen_text, site_map[fname])
    return out


def validate_viq_generated(gen: dict[str, tuple[str, list[Site]]]) -> list[str]:
    """Structural capability coverage checks on generated VIQ P2D output."""
    errors: list[str] = []
    for sp in VIQ_SPECS:
        p = sp.prefix
        pipe = sp.pipe_idx
        iq = gen[sp.files["iq"]][0]
        iq_lo = iq.find(f"site={p}.issue_read_and_assert")
        iq_hi = iq.find(f"// END-DO-NOT-EDIT site={p}.issue_read_and_assert")
        iq_blk = iq[iq_lo:iq_hi] if iq_lo >= 0 and iq_hi > iq_lo else iq
        # single 8:1 issue mux with one-hot arms + duplicate expectation mux
        sel = f"case ({p}_entry_issue_en[7:0])"
        if iq_blk.count(sel) != 2:
            errors.append(f"{p}: expected 2 {sel!r} in issue block, "
                          f"got {iq_blk.count(sel)}")
        for i in range(sp.entries):
            arm = f"8'h{1 << i:02x}:"
            if arm not in iq_blk:
                errors.append(f"{p}: missing one-hot arm {arm}")
        for site in ("create", "entry", "freeze", "stable", "issue", "bypass",
                     "replay", "q9_corner_obs", "lch_rdy_hold", "dlb_cnt",
                     "stall_hold", "flush_cnt"):
            if f'UISA_P2DPAIR FINAL queue={p} pipe={pipe} site={site} ' not in iq_blk:
                errors.append(f"{p}: missing FINAL line for site={site}")
        if pipe == 6 and (
                f'UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=vdiv_gate '
                not in iq_blk):
            errors.append(f"{p}: missing FINAL line for site=vdiv_gate")
        for needle in (
                f'UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=q9_corner_obs ',
                f'UISA_P2D_Q9 queue={p} pipe={pipe}',
                f"{p}_entry0_create_p2d",
                f"assign {p}_dp_issue_read_p2d[83:0]",
                f"ctrl_{p}_create0_en && ctrl_{p}_create1_en",
                f"{p}_entry_create0_in[7:0] & {p}_entry_create1_in[7:0]",
                f"{p}_entry_cnt[3:0] == 4'd7",
                f"{p}_entry_cnt[3:0] == 4'd9",
        ):
            if needle not in iq_blk:
                errors.append(f"{p}: missing {needle!r}")
        if f"if(!{p}_entry_create_sel[0])" not in iq:
            errors.append(f"{p}: missing entry create_sel mux")
        if iq_blk.count(f"{{{sp.width}{{1'bx}}}}") < 2:
            errors.append(f"{p}: missing 84-bit default x mux arms")
        if "`ifdef UISA_P2D" not in iq:
            errors.append(f"{p}: missing UISA_P2D guard")
        for i in range(sp.entries):
            if f".x_create_p2d" not in iq or f".x_read_p2d" not in iq:
                errors.append(f"{p}: entry{i} missing x_create_p2d/read conn")
                break
            if f"{p}_entry{i}_read_p2d" not in iq or \
               f"{p}_entry{i}_create_p2d" not in iq:
                errors.append(f"{p}: entry{i} missing p2d nets")
                break

        ent = gen[sp.files["entry"]][0]
        for needle in ("x_create_p2d", "x_read_p2d", "p2d[83:0]",
                       "always @(posedge create_clk or negedge cpurst_b)",
                       "x_create_dp_en",
                       f"uisa_p2d_{p}_entry_cnt_o",
                       f"uisa_p2d_{p}_stable_err_o",
                       f"uisa_p2d_{p}_freeze_cnt_o"):
            if needle not in ent:
                errors.append(f"{p}.entry: missing {needle!r}")
        if "`ifdef UISA_P2D" not in ent:
            errors.append(f"{p}.entry: missing UISA_P2D guard")

        # dp shared file checks
        dp = gen["ct_idu_is_dp.v"][0]
        for needle in (
                f"assign dp_{p}_bypass_p2d[83:0] = is_{p}_create0_p2d[83:0];",
                f"UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=is_mux ",
                f"UISA_P2DPAIR FINAL queue={p} pipe={pipe} site=bypass_src ",
                f"dp_{p}_bypass_p2d[83:0] !== is_{p}_create0_p2d[83:0]",
                f"ctrl_{p}_create0_gateclk_en",
                f"ctrl_{p}_create1_gateclk_en",
        ):
            if needle not in dp:
                errors.append(f"{p}.dp: missing {needle!r}")
        for cp in ("create0", "create1"):
            csel = f"case(ctrl_dp_is_dis_{p}_{cp}_sel[1:0])"
            pos = dp.find(f"site={p}.dp.create_mux")
            pos = dp.find(csel, pos) if pos >= 0 else -1
            if pos < 0:
                errors.append(f"{p}.dp: missing {cp} selection case")
            else:
                block = dp[pos:dp.find("endcase", pos)]
                for arm in ("2'd0:", "2'd1:", "2'd2:", "2'd3:"):
                    if arm not in block:
                        errors.append(f"{p}.dp: {cp} missing {arm}")

        # rf_dp shared file checks
        rf = gen["ct_idu_rf_dp.v"][0]
        for needle in (f"ct_idu_uop_p{pipe}map  x_ct_idu_uop_p{pipe}map (",
                       f"ct_idu_uop_p{pipe}det  x_ct_idu_uop_p{pipe}det (",
                       f"rf_pipe{pipe}_p2b",
                       f"ctrl_rf_pipe{pipe}_inst_vld",
                       f"rf_pipe{pipe}_data[{_viq_stem(sp)}_VSEW-1:"
                       f"{_viq_stem(sp)}_VSEW-2]",
                       "`ifdef UISA_P2D_SWITCH"):
            if needle not in rf:
                errors.append(f"rf_dp: missing {needle!r} (pipe{pipe})")
        for fspec in sp.decoded_fields[pipe]:
            fld = fspec.field
            if f"uisa_p2d_p{pipe}_uop_{fld}" not in rf:
                errors.append(f"rf_dp: missing p{pipe} mapper field {fld}")
            if f"uisa_p2d_p{pipe}_final_{fld}" not in rf:
                errors.append(f"rf_dp: missing p{pipe} final field {fld}")
            if not any(f"idu_vfpu_rf_pipe{pipe}_{fld}" in ln
                       and f"uisa_p2d_p{pipe}_final_{fld}" in ln
                       for ln in rf.splitlines()):
                errors.append(f"rf_dp: output wrap pipe{pipe}.{fld} not switched")

    top = gen["ct_idu_top.v"][0]
    for needle in (
            "uisa_p2d_viq0_bypass", "uisa_p2d_viq1_bypass",
            "dp_viq0_bypass_p2d", "dp_viq1_create1_p2d",
            "viq0_dp_issue_read_p2d", "viq1_dp_issue_read_p2d",
            "ctrl_rf_pipe6_inst_vld", "ctrl_rf_pipe7_inst_vld",
            "idu_vfpu_rf_pipe6_gateclk_sel",
            "idu_vfpu_rf_pipe7_gateclk_sel",
            "uisa_p2d_viq0_issue_read", "uisa_p2d_viq1_issue_read"):
        if needle not in top:
            errors.append(f"top: missing {needle!r}")
    return errors


def run_emit_viq(baseline_ref: str, baseline_dir: Path | None,
                 out_dir: Path | None, markers: bool) -> int:
    try:
        gen = generate_viq_all(baseline_ref, baseline_dir, markers)
    except AnchorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    for fname in VIQ_GEN_FILES:
        gen_text, sites = gen[fname]
        if out_dir is not None:
            dest = out_dir / fname
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(gen_text)
            print(f"WROTE {dest} ({len(sites)} sites)")
        else:
            rel = str(VENDOR_REL_DIR / fname)
            base_text = load_baseline(rel, baseline_ref, baseline_dir)
            diff = difflib.unified_diff(
                base_text.splitlines(), gen_text.splitlines(),
                fromfile=f"baseline/{fname}", tofile=f"generated/{fname}",
                lineterm="")
            for line in diff:
                print(line)
    return 0


def run_check_viq(sp: QueueSpec, baseline_ref: str,
                  baseline_dir: Path | None, target_dir: Path | None,
                  markers: bool) -> int:
    try:
        gen = generate_viq_all(baseline_ref, baseline_dir, markers)
    except AnchorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    errors = validate_viq_generated(gen)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 2
    drift = False
    for fname in VIQ_GEN_FILES:
        gen_text, sites = gen[fname]
        target_path = (target_dir / fname) if target_dir is not None else None
        if target_path is None or not target_path.exists():
            print(f"OK   {fname}: {len(sites)} sites, structural invariants "
                  "verified (VIQ P2D)")
            continue
        actual_text = target_path.read_text()
        if actual_text == gen_text:
            print(f"OK   {fname}: {len(sites)} sites, byte-identical")
        elif "`ifdef UISA_P2D" in actual_text:
            drift = True
            print(f"DRIFT {fname}: {len(sites)} sites")
            diff = list(difflib.unified_diff(
                gen_text.splitlines(), actual_text.splitlines(),
                fromfile=f"generated/{fname}", tofile=f"tree/{fname}",
                lineterm=""))
            for line in diff[:200]:
                print(line)
        else:
            print(f"OK   {fname}: {len(sites)} sites, structural invariants "
                  "verified (VIQ P2D not applied to target)")
    return 1 if drift else 0


def build_all_sites(markers: bool = True) -> dict[str, list[Site]]:
    """Union of ALL generated block families ever emitted (P2A + P2B + P2C)."""
    return build_lsiq_final_sites(markers)


def generate_lsiq_all(sp: QueueSpec, baseline_ref: str,
                      baseline_dir: Path | None,
                      markers: bool) -> dict[str, tuple[str, list[Site]]]:
    site_map = build_lsiq_final_sites(markers)
    out: dict[str, tuple[str, list[Site]]] = {}
    for fname in LSIQ_GEN_FILES:
        rel = str(VENDOR_REL_DIR / fname)
        base_text = load_baseline(rel, baseline_ref, baseline_dir)
        gen_text = _generate_from_sites(fname, base_text, site_map[fname])
        out[fname] = (gen_text, site_map[fname])
    return out


def validate_lsiq_generated(gen: dict[str, tuple[str, list[Site]]]) -> list[str]:
    """Structural capability coverage checks on generated LSIQ output."""
    errors: list[str] = []
    sp = QUEUE_SPECS["lsiq"]

    iq = gen["ct_idu_is_lsiq.v"][0]
    iq_lo = iq.find("site=lsiq.issue_read_and_assert")
    iq_hi = iq.find("// END-DO-NOT-EDIT site=lsiq.issue_read_and_assert")
    iq_blk = iq[iq_lo:iq_hi] if iq_lo >= 0 and iq_hi > iq_lo else iq
    for port in sp.issue_ports:
        sel = f"case ({port.entry_issue_en}[11:0])"
        if iq_blk.count(sel) != 2:
            errors.append(f"lsiq: expected 2 {sel!r} in generated issue block, got {iq_blk.count(sel)}")
        for i in range(sp.entries):
            arm = f"12'h{1 << i:03x}:"
            if arm not in iq:
                errors.append(f"lsiq/{port.key}: missing one-hot arm {arm}")
        if f"UISA_P2CPAIR FINAL site=issue pipe={port.key}" not in iq:
            errors.append(f"lsiq/{port.key}: missing issue FINAL line")
        if f"UISA_P2CPAIR FINAL site=bypass pipe={port.key}" not in iq:
            errors.append(f"lsiq/{port.key}: missing bypass FINAL line")
        if f"UISA_P2CPAIR FINAL site=replay pipe={port.key}" not in iq:
            errors.append(f"lsiq/{port.key}: missing replay FINAL line")
        if f"assign {port.dp_read_p2c}[83:0]" not in iq:
            errors.append(f"lsiq/{port.key}: missing sibling issue read assign")
        if sp.issue_ports[0].key == port.key:
            if "dp_lsiq_create0_load" not in iq:
                errors.append("lsiq: missing pipe3 bypass dispatch load term")
        else:
            if "dp_lsiq_create0_store" not in iq:
                errors.append("lsiq: missing pipe4 bypass dispatch store term")
    if "case (lsiq_entry_issue_en[11:0])" in iq:
        errors.append("lsiq: must not select mux on lsiq_entry_issue_en")
    for needle in ("rtu_yy_xx_flush", "site=bypass_mutex", "site=create",
                   "site=replay", "lsiq_entry_lsu_frz_clr",
                   "assign uisa_p2c_lsiq_pair_clr = rtu_idu_flush_fe || "
                   "rtu_idu_flush_is || rtu_yy_xx_flush;"):
        if needle not in iq:
            errors.append(f"lsiq: missing {needle!r}")
    for i in range(sp.entries):
        if f".x_lsu_frz_clr                          (lsiq_entry{i}_lsu_frz_clr" not in iq:
            # spacing-independent fallback
            if f"(lsiq_entry{i}_lsu_frz_clr" not in iq:
                errors.append(f"lsiq: entry{i} missing x_lsu_frz_clr connection")
        if f"UISA_P2CPAIR FINAL site=stable" not in iq:
            errors.append("lsiq: missing stable FINAL line")
            break
    if iq.count(f"{{{sp.width}{{1'bx}}}}") < 4:
        errors.append("lsiq: missing 84-bit default x mux arms")

    ent = gen["ct_idu_is_lsiq_entry.v"][0]
    for needle in ("x_lsu_frz_clr", "assign x_lsu_frz_clr = lsu_frz_clr;",
                   "x_create_p2c", "p2c[83:0]",
                   "uisa_p2c_lsiq_stable_prev_hold <= vld && !x_create_dp_en;",
                   "uisa_p2c_lsiq_freeze_prev_hold <= frz && !x_create_en && "
                   "!x_create_dp_en", "!lsu_frz_clr",
                   "uisa_p2c_lsiq_entry_cnt_o", "uisa_p2c_lsiq_stable_err_o"):
        if needle not in ent:
            errors.append(f"entry: missing {needle!r}")
    if "always @(posedge create_clk or negedge cpurst_b)" not in ent:
        errors.append("entry: missing create_clk staging block")
    if "x_create_dp_en" not in ent:
        errors.append("entry: missing x_create_dp_en qualification")

    dp = gen["ct_idu_is_dp.v"][0]
    for needle in ("assign dp_lsiq_bypass_p2c[83:0] = is_lsiq_create0_p2c[83:0];",
                   "UISA_P2CPAIR FINAL site=is_mux",
                   "UISA_P2CPAIR FINAL site=bypass_src",
                   "dp_lsiq_bypass_p2c[83:0] !== is_lsiq_create0_p2c[83:0]",
                   "ctrl_lsiq_create0_gateclk_en", "ctrl_lsiq_create1_gateclk_en"):
        if needle not in dp:
            errors.append(f"dp: missing {needle!r}")
    # create1 sel==0 must be invalid x (no 2'd0 arm in create1 case block)
    dp_gen_pos = dp.find("site=lsiq.dp.create_mux")
    dp_gen = dp[dp_gen_pos:] if dp_gen_pos >= 0 else dp
    c1_sel = "case(ctrl_dp_is_dis_lsiq_create1_sel[1:0])"
    pos = dp_gen.find(c1_sel)
    if pos < 0:
        errors.append("dp: missing create1 selection case")
    else:
        block = dp_gen[pos: dp_gen.find("endcase", pos)]
        if "2'd0:" in block:
            errors.append("dp: create1 sel==0 must be invalid (no 2'd0 arm)")
        if "default:" not in block or "{84{1'bx}}" not in block:
            errors.append("dp: create1 default must be 84-bit x")
    c0_sel = "case(ctrl_dp_is_dis_lsiq_create0_sel[1:0])"
    c0pos = dp_gen.find(c0_sel)
    if c0pos < 0:
        errors.append("dp: missing create0 selection case")
    else:
        c0block = dp_gen[c0pos: dp_gen.find("endcase", c0pos)]
        for arm in ("2'd0:", "2'd1:", "2'd2:", "2'd3:"):
            if arm not in c0block:
                errors.append(f"dp: create0 missing {arm}")

    rf = gen["ct_idu_rf_dp.v"][0]
    for idx, fields in sp.decoded_fields.items():
        if f"ct_idu_uop_p{idx}map  x_ct_idu_uop_p{idx}map (" not in rf:
            errors.append(f"rf_dp: missing p{idx}map instance")
        if f"ct_idu_uop_p{idx}det  x_ct_idu_uop_p{idx}det (" not in rf:
            errors.append(f"rf_dp: missing p{idx}det instance")
        if f"uisa_p2c_p{idx}_type_viol" not in rf:
            errors.append(f"rf_dp: missing p{idx} type_viol net")
        for fspec in fields:
            fld = fspec.field
            if f"uisa_p2c_p{idx}_uop_{fld}" not in rf:
                errors.append(f"rf_dp: missing p{idx} mapper field {fld}")
            if f"uisa_p2c_p{idx}_final_{fld}" not in rf:
                errors.append(f"rf_dp: missing p{idx} final field {fld}")
            wrapped = (f"assign idu_lsu_rf_pipe{idx}_{fld}"
                       in rf)
            if not wrapped:
                errors.append(f"rf_dp: missing p{idx} output wrap {fld}")
            # new wrapped line must mention final field
            if not any(f"idu_lsu_rf_pipe{idx}_{fld}" in ln
                       and f"uisa_p2c_p{idx}_final_{fld}" in ln
                       for ln in rf.splitlines()):
                errors.append(f"rf_dp: output wrap {idx}.{fld} not switched to final")
    for idx, pipe in ((3, sp.staging_pipes[0]), (4, sp.staging_pipes[1])):
        for needle in (f"{pipe.payload_reg};",
                       f"always @(posedge {pipe.clk} or negedge cpurst_b)",
                       f"else if({pipe.data_enable})",
                       f"<= {pipe.read_src}[83:0];"):
            if needle not in rf:
                errors.append(f"rf_dp: staging pipe{idx} missing {needle!r}")
    if "`ifdef UISA_P2C_SWITCH" not in rf:
        errors.append("rf_dp: missing UISA_P2C_SWITCH switch mux")
    for needle in ("cp0_lsu_fencerw_broad_dis", "cp0_lsu_fencei_broad_dis",
                   "cp0_lsu_tlb_broad_dis", "ctrl_rf_pipe3_inst_vld",
                   "ctrl_rf_pipe4_inst_vld", "legacy_atomic_pred",
                   "legacy_inst_type_pred"):
        if needle not in rf:
            errors.append(f"rf_dp: missing {needle!r}")
    pred = "(pipe4_decd_atomic && (pipe4_decd_inst_type == 2'b01))"
    if rf.count(pred) < 3:
        errors.append("rf_dp: SC override predicate must guard 3 pipe4 fields")

    top = gen["ct_idu_top.v"][0]
    for needle in ("uisa_p2c_lsiq_bypass", "uisa_p2c_lsiq_create0",
                   "uisa_p2c_lsiq_create1", "uisa_p2c_lsiq_issue_read_pipe3",
                   "uisa_p2c_lsiq_issue_read_pipe4",
                   "dp_lsiq_bypass_p2c", "dp_lsiq_create0_p2c",
                   "dp_lsiq_create1_p2c",
                   "lsiq_dp_pipe3_issue_read_p2c",
                   "lsiq_dp_pipe4_issue_read_p2c",
                   "ctrl_rf_pipe3_inst_vld", "ctrl_rf_pipe4_inst_vld",
                   "idu_lsu_rf_pipe3_gateclk_sel",
                   "idu_lsu_rf_pipe4_gateclk_sel"):
        if needle not in top:
            errors.append(f"top: missing {needle!r}")
    return errors


def run_emit_lsiq(sp: QueueSpec, baseline_ref: str,
                  baseline_dir: Path | None, out_dir: Path | None,
                  markers: bool) -> int:
    try:
        gen = generate_lsiq_all(sp, baseline_ref, baseline_dir, markers)
    except AnchorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    for fname in LSIQ_GEN_FILES:
        gen_text, sites = gen[fname]
        if out_dir is not None:
            dest = out_dir / fname
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(gen_text)
            print(f"WROTE {dest} ({len(sites)} sites)")
        else:
            rel = str(VENDOR_REL_DIR / fname)
            base_text = load_baseline(rel, baseline_ref, baseline_dir)
            diff = difflib.unified_diff(
                base_text.splitlines(), gen_text.splitlines(),
                fromfile=f"baseline/{fname}", tofile=f"generated/{fname}",
                lineterm="")
            for line in diff:
                print(line)
    return 0


def run_check_lsiq(sp: QueueSpec, baseline_ref: str,
                   baseline_dir: Path | None, target_dir: Path | None,
                   markers: bool) -> int:
    try:
        gen = generate_lsiq_all(sp, baseline_ref, baseline_dir, markers)
    except AnchorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    errors = validate_lsiq_generated(gen)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 2
    drift = False
    for fname in LSIQ_GEN_FILES:
        gen_text, sites = gen[fname]
        target_path = (target_dir / fname) if target_dir is not None else None
        if target_path is None or not target_path.exists():
            print(f"OK   {fname}: {len(sites)} sites, structural invariants "
                  "verified (LSIQ P2C)")
            continue
        actual_text = target_path.read_text()
        if actual_text == gen_text:
            print(f"OK   {fname}: {len(sites)} sites, byte-identical")
        elif "`ifdef UISA_P2C" in actual_text:
            drift = True
            print(f"DRIFT {fname}: {len(sites)} sites")
            a = gen_text.splitlines()
            b = actual_text.splitlines()
            diff = list(difflib.unified_diff(
                a, b, fromfile=f"generated/{fname}", tofile=f"tree/{fname}",
                lineterm=""))
            for line in diff[:200]:
                print(line)
        else:
            print(f"OK   {fname}: {len(sites)} sites, structural invariants "
                  "verified (LSIQ P2C not applied to target)")
    return 1 if drift else 0


def run_check(sp: QueueSpec, baseline_ref: str, baseline_dir: Path | None,
              target_dir: Path, markers: bool) -> int:
    drift = False
    for role in ("dp", "pipe_entry", "iq", "entry", "rf_dp"):
        fname = sp.files[role]
        rel = str(VENDOR_REL_DIR / fname)
        base_text = load_baseline(rel, baseline_ref, baseline_dir)
        try:
            gen_text, sites = generate_file(sp, role, base_text, markers)
        except AnchorError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        target_path = target_dir / fname
        actual_text = target_path.read_text()
        if actual_text == gen_text:
            print(f"OK   {fname}: {len(sites)} sites, byte-identical")
        else:
            drift = True
            a = gen_text.splitlines()
            b = actual_text.splitlines()
            diff = list(difflib.unified_diff(
                a, b, fromfile=f"generated/{fname}", tofile=f"tree/{fname}",
                lineterm=""))
            adds = sum(1 for x in diff if x.startswith("+") and not x.startswith("+++"))
            dels = sum(1 for x in diff if x.startswith("-") and not x.startswith("---"))
            print(f"DRIFT {fname}: {len(sites)} sites, +{adds}/-{dels} lines")
            for line in diff[:200]:
                print(line)
            if len(diff) > 200:
                print(f"... ({len(diff) - 200} more diff lines)")
    return 1 if drift else 0


def run_emit(sp: QueueSpec, baseline_ref: str, baseline_dir: Path | None,
             out_dir: Path | None, markers: bool) -> int:
    for role in ("dp", "pipe_entry", "iq", "entry", "rf_dp"):
        fname = sp.files[role]
        rel = str(VENDOR_REL_DIR / fname)
        base_text = load_baseline(rel, baseline_ref, baseline_dir)
        try:
            gen_text, sites = generate_file(sp, role, base_text, markers)
        except AnchorError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        if out_dir is not None:
            dest = out_dir / fname
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(gen_text)
            print(f"WROTE {dest} ({len(sites)} sites)")
        else:
            diff = difflib.unified_diff(
                base_text.splitlines(), gen_text.splitlines(),
                fromfile=f"baseline/{fname}", tofile=f"generated/{fname}",
                lineterm="")
            for line in diff:
                print(line)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true",
                      help="regenerate from baseline and compare byte-exact")
    mode.add_argument("--emit", action="store_true",
                      help="emit patched files or unified diff")
    ap.add_argument("--queue", default="all",
                    choices=["all"] + sorted(QUEUE_SPECS),
                    help="queue family spec (default: all committed state)")
    ap.add_argument("--baseline-ref", default=DEFAULT_BASELINE_REF,
                    help="git ref for pristine vendor files")
    ap.add_argument("--baseline-dir", type=Path, default=None,
                    help="directory containing pristine vendor files")
    ap.add_argument("--target-dir", type=Path,
                    default=REPO_ROOT / VENDOR_REL_DIR,
                    help="tree directory to check (default: vendor tree)")
    ap.add_argument("--out", type=Path, default=None,
                    help="--emit: write patched files into this directory")
    ap.add_argument("--markers", choices=("auto", "on", "off"), default="auto",
                    help="DO-NOT-EDIT marker policy (default: per queue spec)")
    args = ap.parse_args(argv)

    try:
        if args.queue in ("viq0", "viq1"):
            sp = QUEUE_SPECS[args.queue]
            markers = (sp.markers if args.markers == "auto"
                       else (args.markers == "on"))
            if args.check:
                return run_check_viq(sp, args.baseline_ref,
                                     args.baseline_dir, args.target_dir,
                                     markers)
            return run_emit_viq(args.baseline_ref, args.baseline_dir,
                                args.out, markers)
        if args.queue == "lsiq":
            sp = QUEUE_SPECS["lsiq"]
            markers = (sp.markers if args.markers == "auto"
                       else (args.markers == "on"))
            if args.check:
                return run_check_lsiq(sp, args.baseline_ref,
                                      args.baseline_dir, args.target_dir,
                                      markers)
            return run_emit_lsiq(sp, args.baseline_ref, args.baseline_dir,
                                 args.out, markers)
        if args.queue in ("all", "aiq0", "aiq1"):
            # AIQ0/AIQ1 share dp/rf_dp/pipe_entry/top with each other and with
            # the legacy BIQ reproduction; validate the combined final state.
            p2b_markers = True if args.markers == "auto" else (args.markers == "on")
            if args.check:
                return run_check_all(args.baseline_ref, args.baseline_dir,
                                     args.target_dir, p2b_markers)
            return run_emit_all(args.baseline_ref, args.baseline_dir, args.out,
                                p2b_markers)
        sp = QUEUE_SPECS[args.queue]
        markers = sp.markers if args.markers == "auto" else (args.markers == "on")
        if args.check:
            return run_check(sp, args.baseline_ref, args.baseline_dir,
                             args.target_dir, markers)
        return run_emit(sp, args.baseline_ref, args.baseline_dir, args.out,
                        markers)
    except NotImplementedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
