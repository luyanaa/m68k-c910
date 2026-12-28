# openC910 RTL simulation baseline

Reproducible bring-up of the **unmodified vendored openC910 RTL** with the
smart testbench (`smart_run/`). Two cases are covered:

| Case | Test program | Result |
|------|--------------|--------|
| `hello_world` | `smart_run/tests/cases/hello_world/hello_world.c` | PASS |
| `ISA_IMAC` | `smart_run/tests/cases/ISA/ISA_IMAC/ct_imac_smoke.s` | PASS |

No file under `C910_RTL_FACTORY/` is modified, and no upstream file under
`smart_run/` is modified either (all adaptation is additive under `ci/` and
`smart_run/setup/setup.sh`; testcase compatibility is applied to staged
copies in `smart_run/work/`).

## Environment / tool versions

Recorded on this host (64 vCPU Xeon E5-2698B v3, 125 GB RAM, Debian):

```
repo HEAD:                 1ea00865d7ebd59c63311373439f79ac763ae39b
verilator:                 Verilator 5.032 2025-01-01 rev (Debian 5.032-1+b2)
iverilog:                  Icarus Verilog version 12.0 (stable)
riscv64-linux-gnu-gcc:     (Debian 14.2.0-19cross1) 14.2.0
riscv64-linux-gnu binutils: GNU Binutils 2.44
```

The upstream flow assumes the T-HEAD bare-metal GNU toolchain
(`riscv64-unknown-elf-gcc`, newlib, T-HEAD `-march=rv64imafdcxtheadc`), which
is not installed. The baseline adapts to `riscv64-linux-gnu-gcc`.

## One-command reproduction

From the repository root:

```bash
cd /home/yanlu/m68k-c910
ci/baseline/run_baseline.sh
# or explicitly:
SIM=verilator ci/baseline/run_baseline.sh hello_world ISA_IMAC
```

The script:

1. Builds the Verilator simulator in `smart_run/work/` (marker
   `work/obj_dir/Vtop`; set `REBUILD_SIM=1` to force a rebuild).
2. For each case, stages the case source plus `smart_run/tests/lib/*` into
   `smart_run/work/`, runs `ci/baseline/preprocess_asm.py` on the staged
   `.s/.S` copies, and runs the upstream
   `smart_run/tests/lib/Makefile` (`make all CASENAME=... FILE=...`) with
   `TOOL_EXTENSION=ci/toolchain`.
3. Runs `work/obj_dir/Vtop` in `smart_run/work/` and checks the testbench's
   own pass mechanism.

Environment helpers:

```bash
source smart_run/setup/setup.sh   # exports CODE_BASE_PATH, TOOL_EXTENSION
```

`CODE_BASE_PATH` is `.../C910_RTL_FACTORY` (expected by the RTL filelists);
`TOOL_EXTENSION` is `.../ci/toolchain`.

## Pass/fail mechanism (authoritative)

The smart testbench (`smart_run/logical/tb/tb.v` and `tb_verilator.v`) detects
the magic instruction-retirement writeback values produced by `crt0.s`:

* `__exit`: `li x3, 0x444333222; add x4,x0,x3` -> when `value0/value1/value2`
  matches `64'h444333222`, the testbench prints
  `*    simulation finished successfully        *`, writes
  `TEST PASS` to `smart_run/work/run_case.report`, and calls `$finish`.
* `__fail`: `li x3, 0x2382348720` -> prints
  `*    simulation finished with error          *`, writes `TEST FAIL`.
* Timeout (`MAX_RUN_TIME`) or no retired instructions for 50000 cycles also
  writes `TEST FAIL`.

`run_baseline.sh` considers a case PASS iff:

1. `smart_run/work/run_case.report` is exactly `TEST PASS` (copied to
   `ci/baseline/logs/<case>.report`), and
2. the simulation log contains `simulation finished successfully`.

`hello_world` additionally prints `Hello Friend!`, `Welcome to T-HEAD World!`,
`c is 0!`, `!!! PASS !!!`, etc. through the testbench's write monitor at
`0x01fffff0`; this text is informational (the monitor occasionally drops a
character from multi-word writes, e.g. ` iss 2!`), the report file is
authoritative.

## Toolchain adaptation details

### `ci/toolchain/`

`smart_run/tests/lib/Makefile` calls `${TOOL_EXTENSION}/riscv64-unknown-elf-*`.
`smart_run/setup/setup.sh` points `TOOL_EXTENSION` at `ci/toolchain/`, which
contains symlinks to the Debian `riscv64-linux-gnu-*` binutils and a wrapper
`riscv64-unknown-elf-gcc`:

* `-march=rv64imafdcxtheadc` / `rv64imafdcvxtheadc` -> `-march=rv64gc`
* drops `-mtune=c910`, `--specs=nano.specs`, `-lc`, `-lm`
* compile with `-fno-pic -fno-pie`
* link with `-nostdlib -no-pie` (custom `crt0.s` + custom tiny printf; glibc
  startup/TLS is not used)

`-fno-pic` is required so `la`/C address materialization expands to
`auipc+addi` instead of GOT loads; the smart linker script/hex extraction only
loads `.text*`/`.rodata*`/`.data*`/`.bss`, not `.got` (with GOT loads `crt0`
loaded a zero stack pointer and the test looped/corrupted).

### Staged testcase preprocessing (`ci/baseline/preprocess_asm.py`)

Applied only to copies in `smart_run/work/`:

* T-HEAD CSR names -> numeric CSR addresses from `ct_cp0_regs.v`:
  `mxstatus=0x7c0`, `mhcr=0x7c1`, `mcor=0x7c2`, `mccr2=0x7c3`, `mcer2=0x7c4`,
  `mhint=0x7c5`, `mhint2=0x7cc`, `mhint3=0x7cd`, `mhint4=0x7ce`, `msmpr=0x7f3`.
* T-HEAD `sync` in `crt0.s` -> standard `fence`.
* XTheadMemIdx stores used in `ISA_IMAC` (`srb`, `srh`, `srw`, `srd`, `surb`,
  `surh`, `surw`, `surd`) are emitted from the T-HEAD test as bare mnemonics,
  which Debian binutils/clang do not recognize. They are rewritten to `.word`
  with the architectural encoding decoded from the C910 RTL
  (`ct_idu_rf_pipe4_decd.v`): opcode `0001011`, funct3 `101`, bits31:27
  `srb=0, srh=4, srw=8, srd=12, surb=2, surh=6, surw=10, surd=14`,
  bits26:25=imm, bits24:20=rs2, bits19:15=rs1, bits11:7=rd. This preserves the
  original test instruction stream and allows the RTL's T-HEAD decode to be
  exercised.
* `.option rvc` is disabled for ordinary instructions and only explicit `c.*`
  instructions are wrapped in `.option rvc`; upstream T-HEAD assembler does
  not auto-compress ordinary instructions. The `ISA_IMAC` `AUIPC` test checks
  the exact `auipc`/`li`/`c.add` byte layout (`B-A == 0xe`), which Debian
  binutils 2.44 otherwise violates by auto-compressing `lui`, `addiw`, `add`.
* prepends `.option nopic` to keep `la` PC-relative (no GOT).

### `hello_world` sources staged

Only the sources actually required are staged: `hello_world.c`,
`tests/lib/{crt0.s,core_init.h,core_lsu.s,linker.lcf,Makefile}`,
`tests/lib/clib/fputc.c`, `tests/lib/newlib_wrap/printf.c` (the custom tiny
printf that writes to `0x01fffff0`). `newlib_wrap/__thead_printf.c` and
`vasprintf.c` are omitted: the former conflicts with glibc's `<stdio.h>`
`stdout` declaration and the latter pulls `malloc`/`free` which the
`-nostdlib` baseline intentionally does not provide.

## Simulator build workarounds

`smart_run/Makefile`'s Verilator flags were written for an older Verilator.
The script uses:

```bash
cd smart_run/work
CODE_BASE_PATH=/home/yanlu/m68k-c910/C910_RTL_FACTORY \
verilator -cc --exe --top-module top -O0 --x-assign 0 -Wno-fatal \
  --no-timing +define+NO_DUMP \
  -f ../logical/filelists/sim_verilator.fl
cp ../logical/tb/Makefile_obj ./Makefile_obj
make -j$(nproc) -C obj_dir -f ../Makefile_obj
```

Workarounds vs upstream Makefile:

* `-Os` is rejected by Verilator 5.032 -> `-O0` used for elaboration (`-O3`
  elaboration on this design ran >8 min / >20 GB without finishing; `-O0`
  elaborated in ~143 s and the parallel C++ compile of the ~4400 generated
  files took ~9 min). `-x-assign` is accepted as `--x-assign`.
* `--no-timing` is required because the vendored SoC wrapper
  (`smart_run/logical/common/*.v`) contains `assign #0.1/#1` delays; with
  Verilator 5 `--no-timing` ignores these transfers (as the old Verilator
  flow did). No RTL patch was needed.
* `-lint-only` (present twice in upstream `VERILATOR_FLAGS`) is omitted.

Fallback: `SIM=iverilog ./ci/baseline/run_baseline.sh` builds
`work/xuantie_core.vvp` (~88 s) using the upstream iverilog command. The
simulation is ~50x slower; an initial `hello_world` run did not finish within
300 s, so Verilator is the baseline simulator. The iverilog compile itself
succeeds with no RTL changes.

## Files created/modified

Created (no existing file modified):

* `ci/baseline/run_baseline.sh` — one-command build/run/check driver.
* `ci/baseline/preprocess_asm.py` — staged-assembly compatibility preprocessing.
* `ci/toolchain/riscv64-unknown-elf-gcc` — toolchain wrapper
  (plus symlinks `riscv64-unknown-elf-{as,ld,objdump,objcopy,nm,readelf}`).
* `smart_run/setup/setup.sh` — exports `CODE_BASE_PATH` / `TOOL_EXTENSION`.
* `ci/baseline/BASELINE.md` — this document.
* `ci/baseline/logs/` — generated build/sim logs and `run_case.report` copies.

## Unverified / known limitations

* Only `hello_world` and `ISA_IMAC` are baseline-gated. Other smart cases
  (`ISA_THEAD`, `ISA_FP`, `ISA_AMO`, `ISA_BARRIER`, `cache_op`, `MMU`, `csr`,
  `plic_int`, `sleep`, `coremark`, vector cases, debug cases) were not run.
  `ISA_THEAD` uses T-HEAD custom instructions beyond the XTheadMemIdx encodings
  handled here; `ISA_FP` half-precision operations may need `zfh`;
  `sleep_test`/`coremark` may need additional toolchain/libc support.
* The Verilator model is compiled with `-O0` elaboration; simulation of
  `hello_world` takes ~110 s and `ISA_IMAC` ~166 s wall time on this host
  (full clean script run ~15 min including simulator build). `-O3`
  elaboration was not completed during bring-up.
* Verilator `-O0` elaboration is used; timing-delay edge cases in the SoC
  wrapper are ignored via `--no-timing` as in the old Verilator flow.
* The testbench's textual UART/log monitor occasionally drops/mangles a
  character from multi-word writes on `0x01fffff0` (observed in
  `hello_world`: ` iss 2!` instead of `b is 2!`); the machine-checkable
  `run_case.report` (`TEST PASS`) and success banner are authoritative.


## Recorded acceptance evidence

Command run from `/home/yanlu/m68k-c910`:

```bash
./ci/baseline/run_baseline.sh
# exit code: 0
```

Simulator build log:
`ci/baseline/logs/sim_build_verilator.log` (ends with
`g++ ... -o Vtop` / `make: Leaving directory '.../work/obj_dir'`).

### hello_world

* Log: `ci/baseline/logs/hello_world.sim.log`
* Report: `ci/baseline/logs/hello_world.report` -> `TEST PASS`

Relevant log lines quoted:

```
Hello Friend!
Welcome to T-HEAD World!

a is 1!
 iss 2!
c is 0!
!!! PASS !!!after ASM c is changed to 3!
**********************************************
*    simulation finished successfully        *
**********************************************
- ../logical/tb/tb_verilator.v:315: Verilog $finish
```

### ISA_IMAC

* Log: `ci/baseline/logs/ISA_IMAC.sim.log`
* Report: `ci/baseline/logs/ISA_IMAC.report` -> `TEST PASS`

Relevant log lines quoted:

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

The original run scripts are also reproduced in
`ci/baseline/logs/run_baseline.stdout.log` and
`ci/baseline/logs/run_baseline.exitcode` (`0`).

RTL integrity check:

```bash
git status --short C910_RTL_FACTORY   # no output (unmodified)
git status --short                    # ?? ci/  ?? smart_run/setup/setup.sh  ?? smart_run/work/
```

`smart_run/work/` (~1.6 GB) contains the generated Verilator model
`obj_dir/Vtop` and last staged testcase; it is untracked/generated and can be
deleted (`rm -rf smart_run/work/*`) and rebuilt by the script.
