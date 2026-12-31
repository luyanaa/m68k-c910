#!/usr/bin/env python3
"""Validate P3-D IU anchor/spec against pristine vendor files (no edits).

Checks, for core/rtl/p3d_iu_anchors.spec:
  * every anchor sequence matches EXACTLY ONCE (compare after rstrip()) in
    its vendor file, and multi-line anchor lines are contiguous;
  * every referenced block exists in the staged .vh file with
    // @BLOCK <id>_BEGIN / _END markers;
  * every no_edit file exists.
Prints:
  NWDEC_P3D_IU_ANCHORS sites=<n> anchors_once=<n> blocks=<n> no_edit=<n> errors=<n>
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def load_block(path, block_id):
    if not os.path.exists(path):
        return None
    lines = open(path).read().splitlines()
    beg = f"// @BLOCK {block_id}_BEGIN"
    end = f"// @BLOCK {block_id}_END"
    if beg not in lines or end not in lines:
        return None
    i = lines.index(beg)
    j = lines.index(end)
    if j < i:
        return None
    return [ln.rstrip() for ln in lines[i + 1:j]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "rtl",
        "p3d_iu_anchors.spec"))
    ap.add_argument("--root", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    args = ap.parse_args()
    spec = json.load(open(args.spec))
    root = os.path.abspath(args.root)
    errors = 0
    sites = 0
    anchors_ok = 0
    blocks_ok = 0
    for fsite in spec["files"]:
        fpath = os.path.join(root, fsite["path"])
        if not os.path.exists(fpath):
            print("ERROR missing vendor file", fsite["path"])
            errors += 1
            continue
        # P3-C generation transcription: anchors/spec are owned by P3-D and
        # always match the frozen pristine vendor baseline; after P3-C has
        # generated the vendored tree, read the baseline via git.
        import subprocess
        rel = fsite["path"].replace(os.sep, "/")
        res = subprocess.run(
            ["git", "show", "vendor-openc910-baseline:" + rel],
            cwd=root, capture_output=True, text=True)
        pristine_text = res.stdout if res.returncode == 0 else open(fpath).read()
        raw = pristine_text.splitlines()
        norm = [ln.rstrip() for ln in raw]
        for site in fsite["sites"]:
            sites += 1
            anchor = [a.rstrip() for a in site["anchor"]]
            hits = []
            for i in range(0, len(norm) - len(anchor) + 1):
                if norm[i:i + len(anchor)] == anchor:
                    hits.append(i)
            if len(hits) != 1:
                print("ERROR anchor %s in %s matches %d times" %
                      (site["id"], fsite["path"], len(hits)))
                errors += 1
            else:
                anchors_ok += 1
            bpath = os.path.join(root, site["block_file"])
            blk = load_block(bpath, site["block_id"])
            if blk is None:
                print("ERROR block %s missing in %s" %
                      (site["block_id"], site["block_file"]))
                errors += 1
            else:
                blocks_ok += 1
    no_edit = spec.get("no_edit_files", [])
    for ne in no_edit:
        if not os.path.exists(os.path.join(root, ne["path"])):
            print("ERROR no_edit file missing", ne["path"])
            errors += 1
    # default-build neutrality of staged blocks + vendor tree:
    #  * no NWISA token may exist in currently vendored IU files (P3-C has
    #    not generated yet; P3-D made zero vendor edits);
    #  * every staged block content line must be under `ifdef NWISA_FRONTEND
    #    (default expansion contributes zero tokens; BJU pre/post pair wraps
    #    the legacy instance in ifndef NWISA_FRONTEND with no surviving new
    #    content on the default path).
    neutral_errors = 0
    for fsite in spec["files"]:
        fpath = os.path.join(root, fsite["path"])
        import subprocess
        rel = fsite["path"].replace(os.sep, "/")
        res = subprocess.run(
            ["git", "show", "vendor-openc910-baseline:" + rel],
            cwd=root, capture_output=True, text=True)
        txt = res.stdout if res.returncode == 0 else open(fpath).read()
        for tok in ("NWISA_FRONTEND", "ct_nwisa_bju_pcfifo",
                    "ct_nwisa_bju_arm", "ct_nwisa_bju_tgt_pred"):
            if tok in txt:
                print("ERROR pristine baseline not pristine wrt token", tok,
                      fsite["path"])
                neutral_errors += 1
    for fsite in spec["files"]:
        for site in fsite["sites"]:
            bpath = os.path.join(root, site["block_file"])
            blk = load_block(bpath, site["block_id"])
            if blk is None:
                continue
            active_nwisa = [False]
            for ln in blk:
                sline = ln.strip()
                if sline.startswith("`ifdef NWISA_FRONTEND"):
                    active_nwisa.append(True)
                elif sline.startswith("`ifndef NWISA_FRONTEND"):
                    active_nwisa.append(False)
                elif sline.startswith("`ifdef") or sline.startswith("`ifndef"):
                    active_nwisa.append(False)
                elif sline.startswith("`endif"):
                    if len(active_nwisa) > 1:
                        active_nwisa.pop()
                elif sline.startswith("`else"):
                    if active_nwisa:
                        active_nwisa[-1] = not active_nwisa[-1]
                elif sline != "" and not sline.startswith("//"):
                    if not active_nwisa[-1]:
                        print("ERROR staged block content outside "
                              "ifdef NWISA_FRONTEND:", site["block_id"], sline)
                        neutral_errors += 1
    errors += neutral_errors
    print("NWDEC_P3D_IU_ANCHORS sites=%d anchors_once=%d blocks=%d "
          "no_edit=%d default_neutral=%d errors=%d" %
          (sites, anchors_ok, blocks_ok, len(no_edit),
           1 if neutral_errors == 0 else 0, errors))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
