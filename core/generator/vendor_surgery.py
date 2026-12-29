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
    # AIQ0/AIQ1 are reserved parameterizations.  Payload widths/layouts are
    # deliberately unfrozen in Pass 2b planning; the generator refuses to
    # emit them until the spec (width, fields, anchors) is filled in.
    "aiq0": QueueSpec(
        key="aiq0",
        prefix="aiq0",
        entries=8,
        width=0,
        width_last=0,
        files={
            "dp": "ct_idu_is_dp.v",
            "iq": "ct_idu_is_aiq0.v",
            "entry": "ct_idu_is_aiq0_entry.v",
            "rf_dp": "ct_idu_rf_dp.v",
        },
        markers=True,
        implemented=False,
    ),
    "aiq1": QueueSpec(
        key="aiq1",
        prefix="aiq1",
        entries=8,
        width=0,
        width_last=0,
        files={
            "dp": "ct_idu_is_dp.v",
            "iq": "ct_idu_is_aiq1.v",
            "entry": "ct_idu_is_aiq1_entry.v",
            "rf_dp": "ct_idu_rf_dp.v",
        },
        markers=True,
        implemented=False,
    ),
}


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


def wrap_ifdef(body: Sequence[str], markers: bool, site_name: str) -> list[str]:
    """Wrap a body in `ifdef UISA_P2 with optional DO-NOT-EDIT markers."""
    out = ["`ifdef UISA_P2"]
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
    ap.add_argument("--queue", default="biq", choices=sorted(QUEUE_SPECS),
                    help="queue family spec (default: biq)")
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

    sp = QUEUE_SPECS[args.queue]
    markers = sp.markers if args.markers == "auto" else (args.markers == "on")
    try:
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
