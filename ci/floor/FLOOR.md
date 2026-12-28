# openC910 Verilator simulation floor suite

This extends the baseline in `ci/baseline/` (see `ci/baseline/BASELINE.md`) to
the next tier of `smart_run` test cases. All work is additive under `ci/floor/`;
no file under `ci/baseline/`, `ci/toolchain/`, `smart_run/setup/`,
`smart_run/tests/`, or `C910_RTL_FACTORY/` is modified. Testcase copies are
staged under `smart_run/work/floor_runs/<case>/` (gitignored scratch space).

Simulator used: the existing Verilator model
`smart_run/work/obj_dir/Vtop` (168,984,456 bytes, mtime 2026-12-28 23:20:50)
built by the baseline flow; it was reused without a rebuild.

## Summary (end-to-end run)

Command from repository root:

```bash
ci/floor/run_floor.sh
# exit status: 0
# total wall time: 928 s (~15.5 min; cases run concurrently)
```

| Case | Result | Evidence / blocker |
|------|--------|--------------------|
| `csr` | **PASS** | `logs/csr.report` = `TEST PASS`, success banner in log |
| `MMU` | **PASS** | `logs/MMU.report` = `TEST PASS`, success banner in log |
| `ISA_FP` | **PASS** | `logs/ISA_FP.report` = `TEST PASS`; zfh half-precision assembled via `.option arch, +zfh` |
| `ISA_AMO` | **PASS** | `logs/ISA_AMO.report` = `TEST PASS` (AMO aq/rl split paths exercised) |
| `ISA_BARRIER` | **PASS** | `logs/ISA_BARRIER.report` = `TEST PASS` |
| `ISA_THEAD` | **SKIP** | Debian binutils 2.44 cannot assemble T-HEAD custom ALU / indexed-load / immediate-address load-store / FP indexed load-store opcodes; no unsupported CSRs. Full list below. |
| `cache_op` | **PASS** | `logs/cache_op.report` = `TEST PASS`; cache-maintenance mnemonics encoded via `.word` from RTL |

Summary table printed by the driver:

```
CASE         RESULT NOTE
----         ------ ----
csr          PASS   run_case.report=TEST PASS
MMU          PASS   run_case.report=TEST PASS
ISA_FP       PASS   run_case.report=TEST PASS
ISA_AMO      PASS   run_case.report=TEST PASS
ISA_BARRIER  PASS   run_case.report=TEST PASS
ISA_THEAD    SKIP   toolchain assemble error (234 lines): unrecognized opcode `extu x14,x12,1,1';...
cache_op     PASS   run_case.report=TEST PASS
```

The driver returns 0 when every requested case is PASS or SKIP; it returns 1
if any case reaches simulation and FAILs, and 2 on invalid arguments.

## Driver and staging

`ci/floor/run_floor.sh`:

* Reuses `work/obj_dir/Vtop` when present/executable/non-empty (`REBUILD_SIM=1`
  forces the baseline Verilator rebuild).
* Stages each case plus the same `tests/lib/{Makefile,crt0.s,core_init.h,
  core_lsu.s,linker.lcf}` files as the baseline into a per-case scratch
  directory `smart_run/work/floor_runs/<case>/`. A `floor_runs/tests` symlink
  to `smart_run/tests` preserves the upstream Makefile's relative
  `../tests/bin/Srec2vmem` path. This lets cases run concurrently without
  sharing `inst.pat`/`data.pat`/`run_case.report`; the Vtop model binary is
  read-only and shared.
* Preprocesses staged `.s/.S` files with `ci/floor/preprocess_asm.py`, then
  runs the same upstream build command as the baseline:
  `make -s all CPU_ARCH_FLAG_0=c910 ENDIAN_MODE=little-endian
  CASENAME=<case> FILE=<file>`.
* Runs each case with `timeout ${SIM_TIMEOUT:-1800}` and copies
  `run_case.report` plus sim/build logs into `ci/floor/logs/`.
* Pass criterion is identical to the baseline: report file exactly `TEST PASS`
  and log contains `simulation finished successfully`.

## Extended preprocessing (`ci/floor/preprocess_asm.py`)

This is a copy of the baseline preprocessor with these additions:

1. **T-HEAD CSR numeric addresses** from `ct_cp0_iui.v`:
   `fxcr=0x800`, `mcins=0x7d2`, `mcindex=0x7d3`, `mcdata0=0x7d4`,
   `mcdata1=0x7d5` (in addition to the existing `mxstatus`/`mhcr`/`mcor`/
   `mccr2`/`mcer2`/`mhint*`/`msmpr` map).
2. **`.option arch, +zfh`** emitted at the top of staged `.s` files. The
   T-HEAD toolchain accepted half-precision FP (`fadd.h`, `fcvt.h.*`, etc.);
   Debian binutils 2.44 requires the `zfh` extension to be enabled explicitly.
   Verified `fadd.h`/`fcvt.d.h` assemble to their architectural encodings.
3. **`icache.*` / `dcache.*` cache-maintenance mnemonics** emitted as `.word`
   encodings taken from the C910 RTL (`ct_idu_rf_pipe4_decd.v`, 32-bit patterns
   with funct3=011, opcode=0001011, register operand in bits 19:15):
   `dcache.iall/call/ciall/isw/csw/cisw/iva/cva/civa/cval1/ipa/cpa/cpal1/cipa`
   and `icache.iall/ialls/iva/ipa`.

The baseline XTheadMemIdx store rewrite, T-HEAD CSR rewrite, `sync` -> `fence`,
`norvc` handling, and `.option nopic` are retained.

## Per-case details

### PASS cases

For every PASS case, `ci/floor/logs/<case>.report` contains exactly:

```
TEST PASS
```

and the corresponding `ci/floor/logs/<case>.sim.log` (343 bytes) ends with:

```
	********* Init Program *********
	********* Wipe memory to 0 *********
	********* Read program *********
	********* Load program to memory *********
**********************************************
*    simulation finished successfully        *
**********************************************
- ../logical/tb/tb_verilator.v:315: Verilog $finish
```

Build logs `case_build_<case>.log` are empty (successful quiet build) for all
PASS cases.

* **`csr`** — `smart_run/tests/cases/csr/ct_csr_operate.s`; exercises
  `csrrw/csrrs/csrrc/csrr/csrw/csrs/csrc` and immediate forms on `mstatus`.
  Report: `logs/csr.report` = `TEST PASS`.
* **`MMU`** — `smart_run/tests/cases/MMU/ct_mmu_basic.s`; builds Sv39 page
  tables and exercises `satp`/TLB/PTW paths with `fence`. Report:
  `logs/MMU.report` = `TEST PASS`.
* **`ISA_FP`** — `smart_run/tests/cases/ISA/ISA_FP/ct_fpu_smoke.s`; 180
  half-precision/full FP instructions including `fxcr` accesses. Assembled
  after adding `fxcr` numeric CSR and `.option arch, +zfh`. Report:
  `logs/ISA_FP.report` = `TEST PASS`.
* **`ISA_AMO`** — `smart_run/tests/cases/ISA/ISA_AMO/ct_lsu_amo_basic_smart.s`;
  AMO word/doubleword operations with `.aq`/`.rl`/`.aqrl` variants exercising
  the C910 atomic split paths. Report: `logs/ISA_AMO.report` = `TEST PASS`.
* **`ISA_BARRIER`** — `smart_run/tests/cases/ISA/ISA_BARRIER/ct_lsu_barrier_smart.s`;
  `fence` variants and load/store ordering. Report:
  `logs/ISA_BARRIER.report` = `TEST PASS`.
* **`cache_op`** — `smart_run/tests/cases/cache/idcache_oper/ct_idcache_oper.s`;
  exercises index read/write via `mcindex`/`mcins`/`mcdata0/1` plus all
  `icache.*`/`dcache.*` maintenance instructions and `mhcr`/`mcor` control.
  Report: `logs/cache_op.report` = `TEST PASS`.

### SKIP case: `ISA_THEAD`

`smart_run/tests/cases/ISA/ISA_THEAD/isa_thead_smoke.s` did not assemble with
Debian binutils 2.44 (`ci/floor/logs/case_build_ISA_THEAD.log`, 234 `Error:`
lines). There were **no unsupported CSR errors** (all CSRs used are standard or
in the existing T-HEAD map). Every failure was `unrecognized opcode`, covering
these T-HEAD custom instruction groups:

1. **Custom ALU register/immediate operations**
   (`ct_idu_id_decd.v` performance-extension decode):
   `rev`, `ff0`, `ff1`, `ext`, `extu`, `mveqz`, `mvnez`.
2. **Indexed loads** (`ct_idu_rf_pipe3_decd.v` / `ct_idu_id_decd.v`, bits
   31:27 select data type, bits 26:25 select address-update mode, rs1/rs2/rd):
   `lrb`, `lrbu`, `lrh`, `lrhu`, `lrw`, `lrwu`, `lrd`,
   `lurb`, `lurbu`, `lurh`, `lurhu`, `lurw`, `lurwu`, `lurd`.
3. **Immediate-offset loads with writeback/index update**:
   `lbib`, `lbia`, `lbuib`, `lbuia`,
   `lhib`, `lhia`, `lhuib`, `lhuia`,
   `lwib`, `lwia`, `lwuib`, `lwuia`,
   `ldib`, `ldia`, and multi-register `lwd`, `lwud`, `ldd`.
4. **Immediate-offset stores with writeback/index update**:
   `sbib`, `sbia`, `shib`, `shia`,
   `swib`, `swia`, `sdib`, `sdia`, and multi-register `swd`, `sdd`.
5. **FP indexed loads/stores** (`pipe4_decd`, funct3=111):
   `flrw`, `flrd`, `flurw`, `flurd`, `fsrw`, `fsrd`, `fsurw`, `fsurd`.

The existing baseline preprocessor handles only XTheadMemIdx *store* mnemonics
`srb/srh/srw/srd/surb/surh/surw/surd` (not used in this smoke file). Extending
`ISA_THEAD` would require `.word` encoders for all five groups above, including
their pre/post-increment, index, and multi-register operand bit layouts from the
C910 split/decode RTL. That was left blocked/documented rather than guessing
encodings; the test should be run with the upstream T-HEAD toolchain or after a
verified encoder is added.

## Validation

```
$ ci/floor/run_floor.sh
...
exit=0 wall=928s
```

* Driver exit status: **0** (6 PASS, 1 SKIP, 0 FAIL).
* Logs/reports: `ci/floor/logs/` (per-case `.sim.log`, `.report`,
  `case_build_<case>.log`; `ISA_THEAD` has the full assemble-error build log).
* RTL / baseline integrity: `git diff --stat C910_RTL_FACTORY ci/baseline
  ci/toolchain smart_run/setup smart_run/tests` produced no output.
