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
    ),
}


BIQ_SPEC = QUEUE_SPECS["biq"]
AIQ_SPECS = (QUEUE_SPECS["aiq0"], QUEUE_SPECS["aiq1"])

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
# Pass 2c LSIQ generator feasibility proof-of-concept
# ---------------------------------------------------------------------------

def _lsiq_issue_mux_poc_sites(sp: QueueSpec, markers: bool) -> list[Site]:
    """Proof-of-concept slice for the most novel Pass 2c capability:
    a single 12-entry queue with TWO independent 12:1 issue read muxes
    (pipe3 load / pipe4 store+bar), parameterized generically over
    ``QueueSpec.issue_ports``.

    Only the ct_idu_is_lsiq.v read-mux/bypass/assertion slice is emitted.  It is
    a structurally self-contained demonstration that anchor matching, selector
    parameterization and per-port assertion generation work on the vendored
    LSIQ file without touching any committed Pass 2a/2b site table.
    """
    assert sp.key == "lsiq", "LSIQ PoC sites are only defined for the lsiq spec"
    w = sp.width
    wl = sp.width_last
    n = sp.entries
    sites: list[Site] = []
    ports = sp.issue_ports
    assert len(ports) == 2, "LSIQ PoC expects dual issue ports (pipe3/pipe4)"

    def _scoped(port: IssuePortSpec, suffix: str) -> str:
        return f"uisa_p2c_lsiq_{suffix}_{port.key}"

    # 1. module port list additions (payload sibling ports + dual issue reads)
    ports_block = [
        "  dp_lsiq_bypass_p2c,",
        "  dp_lsiq_create0_p2c,",
        "  dp_lsiq_create1_p2c,",
    ]
    for port in ports:
        ports_block.append(f"  {port.dp_read_p2c},")
    sites.append(Site(
        name="lsiq.poc.port_list",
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
        ] + wrap_p2c(ports_block, markers, "lsiq.poc.port_list"),
    ))

    # 2. input declarations
    sites.append(Site(
        name="lsiq.poc.inputs",
        role="iq",
        anchor=["input   [162:0]  dp_lsiq_create1_data;"],
        action="after",
        new_lines=wrap_p2c([
            decl("input", _rng(wl), "dp_lsiq_bypass_p2c", 57),
            decl("input", _rng(wl), "dp_lsiq_create0_p2c", 57),
            decl("input", _rng(wl), "dp_lsiq_create1_p2c", 57),
        ], markers, "lsiq.poc.inputs"),
    ))

    # 3. output declarations (one sibling issue-read bus per issue port)
    sites.append(Site(
        name="lsiq.poc.outputs",
        role="iq",
        anchor=["output  [162:0]  lsiq_dp_pipe4_issue_read_data;"],
        action="after",
        new_lines=wrap_p2c([
            decl("output", _rng(wl), port.dp_read_p2c, 57) for port in ports
        ], markers, "lsiq.poc.outputs"),
    ))

    # 4. internal declarations: 12 entry read siblings + per-port mux/assert
    decl_body: list[str] = [
        decl("wire", _rng(wl), f"lsiq_entry{i}_read_p2c", 57)
        for i in range(n)
    ]
    for port in ports:
        decl_body.append(decl("reg", _rng(wl), port.entry_read_p2c, 57))
    for port in ports:
        decl_body.append(decl("reg", _rng(wl), _scoped(port, "issue_exp"), 57))
    decl_body.append(decl("wire", "", "uisa_p2c_lsiq_pair_issue_clr", 57))
    for port in ports:
        decl_body.append(decl("wire", "", _scoped(port, "pair_issue_bad"), 57))
        decl_body.append(decl("reg", "[31 :0]", _scoped(port, "pair_issue_err"), 57))
        decl_body.append(decl("reg", "[31 :0]", _scoped(port, "pair_issue_count"), 57))
    sites.append(Site(
        name="lsiq.poc.decls",
        role="iq",
        anchor=["reg     [162:0]  lsiq_pipe4_entry_read_data;"],
        action="after",
        new_lines=wrap_p2c(decl_body, markers, "lsiq.poc.decls"),
    ))

    # 5. dual 12:1 read muxes + bypass + per-port pairing assertions
    body: list[str] = [
        "//----------------------------------------------------------",
        f"//  {sp.pass_label}: dual {n}:1 issue read mux siblings for LSIQ",
        "//  (pipe3 load / pipe4 store+bar; independent one-hot selectors",
        "//  lsiq_pipe3/4_entry_issue_en, not the type-agnostic",
        "//  lsiq_entry_issue_en).  Shared bypass bus dispatched by legacy",
        "//  lsiq_create_bypass_empty per port.",
        "//----------------------------------------------------------",
    ]
    for port in ports:
        sens = [f"       or lsiq_entry{i}_read_p2c[{wl}:0]" for i in range(n)]
        case_sel = f"       or {port.entry_issue_en}[11:0])"
        for target in (port.entry_read_p2c, _scoped(port, "issue_exp")):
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
                "",
            ]
        body += [
            f"assign {port.dp_read_p2c}[{wl}:0] =",
            "         (lsiq_create_bypass_empty)",
            f"         ? {port.bypass_data_p2c}[{wl}:0]",
            f"         : {port.entry_read_p2c}[{wl}:0];",
            "",
        ]

    flush_terms = ["rtu_idu_flush_fe", "rtu_idu_flush_is"] + list(sp.flush_extra)
    body.append(
        "assign uisa_p2c_lsiq_pair_issue_clr = "
        + " || ".join(flush_terms) + ";"
    )
    body.append("")
    for port in ports:
        exp = _scoped(port, "issue_exp")
        bad = _scoped(port, "pair_issue_bad")
        err = _scoped(port, "pair_issue_err")
        cnt = _scoped(port, "pair_issue_count")
        body += [
            "//----------------------------------------------------------",
            f"//  U2 pairing assertion: queue=lsiq pipe={port.key} site=issue",
            f"//  issue payload == entry selected by {port.entry_issue_en}",
            "//  (or shared bypass payload when lsiq_create_bypass_empty)",
            "//----------------------------------------------------------",
            f"assign {bad} = !uisa_p2c_lsiq_pair_issue_clr",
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
            f"    if(!uisa_p2c_lsiq_pair_issue_clr && {port.xx_issue_en})",
            f"      {cnt}[31:0] <= {cnt}[31:0] + 32'b1;",
            "    else",
            f"      {cnt}[31:0] <= {cnt}[31:0];",
            "  end",
            "end",
            "",
        ]
    body += ["final begin"]
    for port in ports:
        err = _scoped(port, "pair_issue_err")
        cnt = _scoped(port, "pair_issue_count")
        body += [
            f'  $display("UISA_P2CPAIR FINAL site=issue pipe={port.key} count=%0d errors=%0d",',
            f"           {cnt}[31:0], {err}[31:0]);",
        ]
    body += ["end"]
    sites.append(Site(
        name="lsiq.poc.issue_read_mux",
        role="iq",
        anchor=["//-----------------issue data path selection----------------"],
        action="before",
        new_lines=wrap_p2c(body, markers, "lsiq.poc.issue_read_mux") + [""],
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

def build_all_sites(markers: bool = True) -> dict[str, list[Site]]:
    """Return the final committed-state site table per vendor filename."""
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


def run_check_all(baseline_ref: str, baseline_dir: Path | None,
                  target_dir: Path, markers: bool) -> int:
    drift = False
    site_map = build_all_sites(markers)
    for fname in ALL_VENDOR_FILES:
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
    site_map = build_all_sites(markers)
    for fname in ALL_VENDOR_FILES:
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


def generate_lsiq_poc(sp: QueueSpec, baseline_ref: str,
                      baseline_dir: Path | None,
                      markers: bool) -> tuple[str, list[Site]]:
    """Generate the ct_idu_is_lsiq.v PoC slice from the pristine baseline."""
    rel = str(VENDOR_REL_DIR / sp.files["iq"])
    base_text = load_baseline(rel, baseline_ref, baseline_dir)
    sites = _lsiq_issue_mux_poc_sites(sp, markers)
    gen_text = _generate_from_sites(sp.files["iq"], base_text, sites)
    return gen_text, sites


def run_emit_lsiq_poc(sp: QueueSpec, baseline_ref: str,
                      baseline_dir: Path | None, out_dir: Path | None,
                      markers: bool) -> int:
    try:
        gen_text, sites = generate_lsiq_poc(sp, baseline_ref, baseline_dir,
                                            markers)
    except AnchorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    fname = sp.files["iq"]
    if out_dir is not None:
        dest = out_dir / fname
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(gen_text)
        print(f"WROTE {dest} ({len(sites)} PoC sites)")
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


def run_check_lsiq_poc(sp: QueueSpec, baseline_ref: str,
                       baseline_dir: Path | None, target_dir: Path | None,
                       markers: bool) -> int:
    """Validate the LSIQ PoC slice structurally (uses anchors exactly once).

    If a generated tree is supplied via --target-dir and contains a UISA_P2C
    block for ct_idu_is_lsiq.v, also require byte-exact equality.
    """
    try:
        gen_text, sites = generate_lsiq_poc(sp, baseline_ref, baseline_dir,
                                            markers)
    except AnchorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    errors: list[str] = []
    marker_start = ("// DO-NOT-EDIT: generated by core/generator/vendor_surgery.py "
                    "site=lsiq.poc.issue_read_mux")
    marker_end = "// END-DO-NOT-EDIT site=lsiq.poc.issue_read_mux"
    lo = gen_text.find(marker_start)
    hi = gen_text.find(marker_end, lo + 1)
    if lo < 0 or hi < 0:
        print("ERROR: generated LSIQ read-mux block markers missing",
              file=sys.stderr)
        return 2
    block = gen_text[lo:hi]
    for port in sp.issue_ports:
        sel = f"case ({port.entry_issue_en}[11:0])"
        if block.count(sel) != 2:
            errors.append(f"{port.key}: expected 2 {sel!r} blocks, "
                          f"got {block.count(sel)}")
        for i in range(sp.entries):
            arm = f"12'h{1 << i:03x}:"
            if arm not in block:
                errors.append(f"{port.key}: missing one-hot arm {arm}")
        if f"UISA_P2CPAIR FINAL site=issue pipe={port.key}" not in block:
            errors.append(f"{port.key}: missing FINAL line")
        if f"&& {port.xx_issue_en}" not in block:
            errors.append(f"{port.key}: missing issue enable {port.xx_issue_en}")
    if "case (lsiq_entry_issue_en[11:0])" in block:
        errors.append("generated slice must not select on lsiq_entry_issue_en")
    if block.count(f"{{{sp.width}{{1'bx}}}}") < 4:
        errors.append("missing 84-bit default x mux arms")
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 2
    fname = sp.files["iq"]
    target_path = (target_dir / fname) if target_dir is not None else None
    if target_path is not None and target_path.exists():
        actual_text = target_path.read_text()
        if "`ifdef UISA_P2C" in actual_text:
            if actual_text == gen_text:
                print(f"OK   {fname}: {len(sites)} PoC sites, byte-identical")
            else:
                print(f"DRIFT {fname}: PoC output differs from target")
                return 1
        else:
            print(f"OK   {fname}: {len(sites)} PoC sites, structural invariants "
                  "verified (dual 12:1 read mux)")
    else:
        print(f"OK   {fname}: {len(sites)} PoC sites, structural invariants "
              "verified (dual 12:1 read mux)")
    return 0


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
        if args.queue == "lsiq":
            sp = QUEUE_SPECS["lsiq"]
            markers = (sp.markers if args.markers == "auto"
                       else (args.markers == "on"))
            if args.check:
                return run_check_lsiq_poc(sp, args.baseline_ref,
                                          args.baseline_dir, args.target_dir,
                                          markers)
            return run_emit_lsiq_poc(sp, args.baseline_ref, args.baseline_dir,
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
