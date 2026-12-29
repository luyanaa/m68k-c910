# Pass 2 / 2b verification infrastructure (`ci/p2a/`)

Scope: B3 harness/CI pieces for Pass 2a and Pass 2b matrix verification. See
`core/rtl/INTEGRATION2-CONTRACT.md`, `core/rtl/INTEGRATION3-CONTRACT.md` and
`doc/arch/pass2-plan.md` §6 (S1/S2/S4/S6). The directory name `p2a` is kept for
continuity; it hosts the general pass-2 matrix driver.

## Files

- `run_p2a.sh` — driver:
  - build matrix as separate Verilator obj_dirs under `smart_run/work/`:
    - `default`    -> reuses `obj_dir/Vtop` (baseline reference build)
    - `p2parallel` -> `obj_dir_p2parallel` (`+define+UISA_SHADOW +define+UISA_P2`)
    - `p2switch`   -> `obj_dir_p2switch` (`+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2_SWITCH`)
    - `p2bparallel` -> `obj_dir_p2bparallel` (`+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2B`)
    - `p2bswitch`   -> `obj_dir_p2bswitch` (`+define+UISA_SHADOW +define+UISA_P2 +define+UISA_P2_SWITCH
      +define+UISA_P2B +define+UISA_P2B_SWITCH`)
    - orthogonal pure-2b compile capability (not default matrix): `p2bonlyparallel`
      (`SHADOW+P2B`), `p2bonlyswitch` (`SHADOW+P2B+P2B_SWITCH`)
  - default build list: `default p2parallel p2switch p2bparallel p2bswitch`.
  - current p2b builds are on top of the 2a defines (`UISA_P2` stays active);
    p2 extra files list includes `ct_idu_uop_p0map.v/p1map/p0det/p1det` in addition
    to p2map/p2det.
  - when `core/rtl/ct_idu_uop_p2map.v` is missing and a P2 Verilator build fails,
    the build is reported `SKIP-NOT-IMPLEMENTED` (exit 0 if no FAIL); when the
    p2b builds fail and `ct_idu_uop_p0map.v`/`p1map.v` are missing they likewise
    report `SKIP-NOT-IMPLEMENTED`. If mapper anchors exist and the build fails,
    it is a hard `FAIL` (exit != 0).
  - runs cases through the established stage -> preprocess -> make -> simulate
    -> `run_case.report == "TEST PASS"` flow, with per-build/per-case dirs under
    `smart_run/work/p2a_runs/` and logs under `ci/p2a/logs/`.
  - parses the Pass 2a `UISA_P2DET FINAL compares=<n> errors=<n> type_viol=<n>
    form_cov=<hex> path_cov=<hex>` line (multi-instance SUM for counters, OR for
    coverages) and hard-fails when `errors>0`, `type_viol>0`, `compares==0`,
    `UISA_P2DET VIOLATION` lines exist, or required `form_cov`/`path_cov` bits
    are 0. `form_cov` bit order matches B2's detector:
    `bit0 beq, bit1 bne, bit2 blt, bit3 bge, bit4 bltu, bit5 bgeu, bit6 jal,
     bit7 jalr, bit8 c.j, bit9 c.beqz, bit10 c.bnez, bit11 c.jr, bit12 c.jalr,
     bit13 link-piece`.
  - parses the Pass 2b detector line (INTEGRATION3 §11):
    `UISA_P2BDET FINAL pipe=<0|1> compares=<n> errors=<n> type_viol=<n> masked=<n>`
    (optional future `form_cov=<hex>` / `p0_form_cov=`/`p1_form_cov=` tokens are
    parsed and ORed per pipe; counters SUM across multi-instance lines per pipe).
    Hard gates per pipe: both pipe=0 and pipe=1 must report; `errors==0`,
    `type_viol==0`, `compares>0`, `masked=` present, `UISA_P2BDET VIOLATION`
    absent. `masked` is reported informational (not gated). Per-pipe form
    coverage masks live in the single-point-of-edit constant block at the top of
    `run_p2a.sh` (placeholder 0x0 until B2 freezes its bitmap; per-case masks +
    aggregate OR gate are wired).
  - pairing evidence is queue-aware: `UISA_P2PAIR FINAL [queue=<biq|aiq0|aiq1>]
    site=<name> [count=<n>] errors=<n>`; legacy biq lines without `queue=`
    default to `biq`. Pass 2a path fallback requires biq bypass/entry/issue/
    freeze + replay>0. Pass 2b stress cases require both `aiq0` and `aiq1`
    queues to report FINAL lines with `errors==0` and a positive count
    (optional site-name list configured in the same single-point block).
  - Contract §5 amendment (see INTEGRATION2-CONTRACT §4.4 / B2-NOTES §5):
    `p2det` cannot observe bypass/entry/replay so its `path_cov` may be 0 by
    design. For required path bits, the driver accepts either nonzero p2det
    `path_cov` bits or B1 evidence: `UISA_P2PAIR FINAL site=bypass/entry/issue/freeze`
    lines with `errors=0` plus a positive replay coverage count line.
  - optional env: `BUILDS="default p2parallel p2switch p2bparallel p2bswitch"`,
    `p2bonlyparallel p2bonlyswitch`, `REBUILD_SIM=1`, `REQ_FORM_MASK`,
    `REQ_PATH_MASK`, `P2B_FORM_COV_TOKEN`, `REQ_P2B_PIPE0_FORM_MASK`,
    `REQ_P2B_PIPE1_FORM_MASK`, `P2B_REQ_PAIR_QUEUES`, `P2B_REQ_PAIR_SITES`,
    `SIM_TIMEOUT`, `THREADS`.
- `run_trace_cmp.sh` — legacy-vs-switch (Pass 2a + 2b) retire-stream comparison:
  ref build = `UISA_SHADOW+UISA_TRACE`; switch build =
  `UISA_SHADOW+UISA_TRACE+UISA_P2+UISA_P2_SWITCH+UISA_P2B+UISA_P2B_SWITCH`.
  Default case list = hello_world, ISA_IMAC, 4 p2a cases, 5 p2b cases. Per-case
  result rows written to `logs/tracecmp_result_<case>`.
- `run_signoff.sh` — THE pass-2 signoff entry point: matrix over all builds × all
  cases (baseline 2 + floor 7 + p2a 4 + p2b 5), then trace comparison, then one
  verdict table and final `SIGNOFF: PASS/FAIL` (exit 0 iff every row PASS; SKIP
  rows count as non-PASS for signoff).
- `preprocess_asm.py` — private copy of the toolchain compatibility preprocessor
  used for staged case copies (T-HEAD CSR/sync/cache encoding, per-line `.option
  rvc` wrapping for explicit compressed instructions).
- `gen_p2a_cases.py` — authoring generator for the four S4 branch tests (static
  generated `.s` files live under `smart_run/tests/cases/p2a_*`).
- `trace_diff.py` — compare two `UISA_TRACE` files (RET stream exact match on
  (slot, PC); optional `--wb` for writeback events; reports first divergence
  with context; exit 0/1/2).
- `run_trace_hello.sh` — builds `obj_dir_trace` with `+define+UISA_TRACE`, runs
  `hello_world` twice with `+TRACE_FILE=...`, and verifies `trace_diff.py`.

## P2a test cases

All four are pure RV64 self-checking programs that write result words to
`result_buf` in `.data`, compare against embedded `expected_buf`, and use the
established `TEST_EXIT`/`TEST_FAIL` -> `__exit`/`__fail` markers. They must pass
on the default build as well as P2 builds:

- `p2a_branch_matrix` — all 6 conditions x 16 boundary operand pairs (0, 1,
  -1, signed/unsigned 64-bit extremes, +/-1 near boundaries), both taken and
  untaken paths, 96 result markers.
- `p2a_branch_compress` — all compressed branches `c.beqz/c.bnez/c.j/c.jr/c.jalr`,
  max positive/negative CB (+254/-256, hand-encoded `.half` to avoid assembler
  relaxation) and CJ (+2046/-2048) offsets, 16/32-bit interleaving, link check
  for c.jalr.
- `p2a_branch_linksplit` — JAL/JALR rd {x0,x1,x5} x rs1 {x0,x1,x2,x5} combos,
  LINK_JMP split path (rd!=0 pieces), JALR odd immediates (`imm[0]=1`), JALR
  +/-2KiB imm boundary, forward/backward JAL up to ~4KiB. rs1=x0 forms jump to
  `__start`/`__exit` via a .data pass counter to exercise restart without
  touching the fixed linker script.
- `p2a_biq_fill` — 16 unrolled load-dependent branches x 8 outer passes, mixed
  16/32-bit branch types in adjacent fetch groups, alternating taken/untaken
  mispredict storm with a branch at the mispredict target, and a 64-iteration
  small-body backward loop.

## Trace extraction (`ifdef UISA_TRACE`)

Additive block at the end of `smart_run/logical/tb/tb_verilator.v`, only
compiled with `+define+UISA_TRACE`:

```
RET <cycle> <slot 0/1/2> <pc 40-bit hex>
WB  <cycle> <p0|p1|p3> <preg 7-bit hex> <data 64-bit hex>
```

- `RET` is anchored on `core0_pad_retire0/1/2` and `core0_pad_retire*_pc[39:0]`
  (full retire stream; PC bit0 is tied 0 by the RTL pad).
- `WB` is best-effort hierarchical visibility of writeback events:
  - pipe0/pipe1: `x_ct_iu_rbus.iu_idu_ex2_pipe{0,1}_wb_preg_vld/_preg/_preg_data`
  - LSU load: `x_ct_lsu_ld_wb.lsu_idu_wb_pipe3_wb_preg_vld/_preg/_preg_data`
- Extraction limits: the writeback register is a **physical preg** (7-bit), not
  an architectural register name; no arch rename-table lookup is performed.
  WB occurs before retire and is not aligned to retire slots. FP/vector pipe6/7
  writes and store data-side events are not included. Therefore `RET` PC/slot
  stream is the authoritative retire-stream comparison; `WB` events are extra
  evidence and are checked only with `--wb`.
- Trace file path comes from plusarg `+TRACE_FILE=<path>` (default
  `uisa_trace.log`), opened at time 0 and flushed per logged cycle.
- Trace capture starts at simulation time 0 using the existing TB clock/reset
  sequence, so it includes the deterministic pre-reset boot sample(s) before
  the first post-reset retire (e.g. one early `RET`/`WB` line at cycle 1 in
  the default `hello_world` run). This is identical across builds/runs.

## Pass 2b matrix / evidence notes

- Define names follow `INTEGRATION3-CONTRACT.md` §7: `UISA_P2B` (parallel) and
  `UISA_P2B_SWITCH` (switch), orthogonal to `UISA_P2` / `UISA_P2_SWITCH`.
  Signoff matrix uses combined builds (`p2bparallel`, `p2bswitch`); pure-2b
  builds are available via `BUILDS=p2bonlyparallel|p2bonlyswitch`.
- P2b detector FINAL format and hard gates are documented above. The per-pipe
  form coverage bitmap is not frozen by B2 yet; the parser is ready for optional
  `form_cov=` tokens and the mask constants/functions live in one clearly
  marked "PASS 2B DETECTOR COVERAGE / PAIRING MASK BLOCK" at the top of
  `run_p2a.sh` for a single-point freeze-in edit.
- P2b AIQ pairing evidence is required only on P2B-enabled builds; running a
  p2b case on a pure P2a build (`p2parallel`) exercises the legacy/default-path
  simulation with only the 2a detector gate, which is expected to PASS before
  pipe0/1 cutover lands.
