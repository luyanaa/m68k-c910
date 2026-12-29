# openC910 IDU RF Pipe Decoder Semantics

Ground-truth extraction from the C910 IDU RTL for the unified RISC-V decode adapter.

Source root for `idu` files below: `C910_RTL_FACTORY/gen_rtl/idu/rtl/`.
IU/LSU/CP0 consumer references are included only where they define an encoding whose meaning is not stated in the decoder itself.

## 0. Conventions, common assumptions, and illegal handling

### 0.1 Pattern notation

- Pipe 0/1/2 32-bit decoders match the 15-bit compressed view
  `{op[31:25], op[14:12], op[6:2]}` (`ct_idu_rf_pipe0_decd.v:329`, `ct_idu_rf_pipe1_decd.v:329`, `ct_idu_rf_pipe2_decd.v:147`).
  The low two opcode bits are checked separately: `op[1:0] == 2'b11` selects the 32-bit table, otherwise the 16-bit table (`ct_idu_rf_pipe0_decd.v:190-206`, `ct_idu_rf_pipe1_decd.v:203-214`, `ct_idu_rf_pipe2_decd.v:107-109`).
- Pipe 0/1/2 16-bit decoders match the 10-bit view
  `{op[15:10], op[6:5], op[1:0]}` (pipe 0/1) or `{op[15:10], op[6:5], op[1:0]}` (pipe 2) (`ct_idu_rf_pipe0_decd.v:221`, `ct_idu_rf_pipe1_decd.v:223`, `ct_idu_rf_pipe2_decd.v:120`).
- Pipe 3/4 decoders match the full `op[31:0]` directly in a 32-bit `casez(decd_op[31:0])`; compressed entries are separate casez patterns with the compressed bit positions hard-coded (`ct_idu_rf_pipe3_decd.v:100`, `ct_idu_rf_pipe4_decd.v:181`).
- `?` in patterns is the Verilog `casez` wildcard. Patterns below are copied verbatim from the RTL, including separators only where the source has them.

### 0.2 Upstream assumptions and illegal handling

- RF decoders do **not** determine register validity/readiness. Only the ID-stage decoders produce destination/source valid flags and split/fence rewriting; the RF decoders consume the raw rewritten 32-bit `opcode` after queue issue (`ct_idu_rf_dp.v:2212,2508,2733,2965,3203,3820,4226`; ID legality generation `ct_idu_id_decd.v:741-750`).
- Illegal detection is entirely in ID: `x_illegal` combines `decd_16_illegal`/`decd_32_illegal` defaults plus FP/FS/rounding/compressed/csky/vector checks (`ct_idu_id_decd.v:741-750,1157,1669`; FP/FS example `:680-737`).
- Illegal or exception words are packed as `IR_INST_TYPE=SPECIAL` with `IR_ILLEGAL` / `IR_EXPT` (`ct_idu_id_dp.v:1240-1252`); IR decode suppresses all functional class bits when `x_illegal` is set (`ct_idu_ir_decd.v:185-212`). Thus illegally decoded instructions do not get routed as load/store/branch/vector/etc; they go through the SPECIAL pipe-0 path.
- Pipe 0 is the only RF decoder with an exception input: `pipe0_decd_expt_vld` (`ct_idu_rf_pipe0_decd.v:19,28,65`) comes from AIQ0 `AIQ0_EXPT_VLD` (`ct_idu_rf_dp.v:1769,2213`; IS create wiring `ct_idu_is_dp.v:4857`). When asserted, pipe 0 overrides `eu_sel=SPECIAL`, `func=SPECIAL_NOP`, `sel=NON_ALU` (`ct_idu_rf_pipe0_decd.v:194-198`). It does **not** override `pipe0_decd_imm` or `pipe0_decd_src1_imm`, which remain purely opcode-derived.
- Pipe 1 has no `expt_vld`; pipe 2 has no `expt_vld`; pipe 3/4 have no exception input. Their defaults are therefore not exception handlers: pipe 1/2 defaults return zero control, pipe 3/4 defaults drive `x` on every output (`ct_idu_rf_pipe1_decd.v:311-315,661-665`; `ct_idu_rf_pipe2_decd.v:132-134,165-167`; `ct_idu_rf_pipe3_decd.v:706-719`; `ct_idu_rf_pipe4_decd.v:1459-1482`).
- Split pieces arrive pre-rewritten with preassigned `IR_INST_TYPE` and rewritten/synthetic opcodes; the RF decoders only see the final piece opcode. Examples: JAL/JALR/C.JALR type-0 short split creates a piece-0 pseudo-AUIPC opcode `7'b0011111` (`ct_idu_id_split_short.v:296-330`) plus a BJU piece-1 that may retain compressed `c.jalr` bits (`ct_idu_id_split_short.v:341-350`); AMO long split creates synthetic RISC-V-style ALU/FENCE words and reuses AMO opcode/load-store words (`ct_idu_id_split_long.v:1220-1425`); fence expansion creates fixed `32'h0ff0000f` / `32'h01b0000b` words (`ct_idu_id_fence.v:358-418`).
- Pipe 4 has a 7-bit input `pipe4_decd_dst_preg` that is actually the allocated destination physical register tag from LSIQ metadata (`ct_idu_rf_dp.v:3203-3204`). For SC only, that physical tag is interpreted as `icc/mode/fence_mode` metadata bits (see §5/§8); no producer in ID/IR assigns special metadata there.

## 1. Pipe 0 — `ct_idu_rf_pipe0_decd.v` (AIQ0 / IU pipe 0)

### 1.1 Ports and top-level output selection

| Port | Dir/width | Meaning |
|---|---|---|
| `pipe0_decd_opcode` | in [31:0] | Raw/synthetic opcode stored in AIQ0 payload; bit `[1:0]==2'b11` selects 32-bit decode else compressed (`ct_idu_rf_pipe0_decd.v:29-30,190-206`). |
| `pipe0_decd_expt_vld` | in 1 | Exception override: forces SPECIAL/NOP/NON_ALU (`:29,65,194-198`). |
| `pipe0_decd_eu_sel` | out [3:0] | Execution unit one-hot select: `ALU=4'b0001`, `DIV=4'b0010`, `SPECIAL=4'b0100`, `CP0=4'b1000` (`:134-139`). |
| `pipe0_decd_func` | out [4:0] | Sub-function / auxiliary flags for the selected EU. Encoding is **group-specific**, not global; see §1.2. |
| `pipe0_decd_imm` | out [5:0] | Auxiliary ALU immediate: shift amount for `addsl`, bitfield width-1 for `ext/extu`; see §1.3. **Not** the normal immediate-shift amount. |
| `pipe0_decd_sel` | out [20:0] | ALU result selection `ALU_SEL=21` one-hot vector, plus alternate long-ALU exact-value encoding; see §1.2. |
| `pipe0_decd_src1_imm` | out [63:0] | Pre-built source-1 immediate/operand when upstream `src1_vld=0`; construction per form in §1.3. |

Output mux: exception > `op[1:0]==2'b11` 32-bit decode > 16-bit decode (`ct_idu_rf_pipe0_decd.v:184-208`).

### 1.2 `eu_sel`, `func[4:0]`, and `sel[20:0]` semantics

#### EU select encodings

| EU | `eu_sel[3:0]` | Where represented in this file |
|---|---|---|
| ALU | `4'b0001` | All base ALU/logic/shift/custom/misc/FP-move cases. |
| DIV | `4'b0010` | DIV/REM/DIVW/DIVUW/REMW/REMUW (`:527-565`). |
| SPECIAL | `4'b0100` | AUIPC, pseudo-AUIPC, ECALL/EBREAK, VSETVLI/VSETVL, and expt override (`:337-346,567-571,712-720,194-198`). |
| CP0 | `4'b1000` | SRET/WFI/MRET, CSR* (`:573-620`). |

Constants at `ct_idu_rf_pipe0_decd.v:134-139`.

#### `func[4:0]` per EU/group

`func` is consumed differently by each execution unit; bits not listed as consumed are unused/cosmetic encodings.

| Group (`eu_sel`/`sel`) | `func[4:0]` values emitted | Actual meaning consumed downstream |
|---|---|---|
| `ADD` / `ADDW` / `SUB` / `SUBW` | `00000` add, `00001` addw, `00010` sub, `00011` subw | Result is chosen by one-hot `sel`, not `func`; adder consumer really only reads `func[3]` as unsigned-compare flag (`ct_iu_alu.v:430`). |
| `ADDER_SLT` / `SLTU` | `00110` signed SLT(I), `01110` unsigned SLTU | `func[3]`: `0` signed compare, `1` unsigned compare (`ct_iu_alu.v:430`); result selected by `sel` bit4. |
| `ADDER_MIN/MAX*` pseudo min/max | `10100` min, `10000` max, `10101` minw, `10001` maxw, `11100` minu, `11000` maxu, `11101` minuw, `11001` maxuw | Adder reads `func[3]` as unsigned flag. Encoded pattern also has `func[4]=1`, `func[2]=min-vs-max`, `func[0]=word` but ALU result mux uses `sel=ADDER_MAX/MIN...` instead. |
| `ADDER_ADDSL` | `00111` | `addsl`; ALU uses `sel=ADDER_ADDSL`; it shifts source-1 left by `imm[1:0]` before add (`ct_iu_alu.v:449-465`). |
| `SHIFTER_SL` | `00000` (64-bit), `00100` (word) | `func[2]` marks word/shift-class; result width/op chosen by `sel=SHIFTER_SL/SLW`. |
| `SHIFTER_SR` | `00001` logical right, `00011` arithmetic right, `10001` rotate-right-immediate (`srri`) | In ALU right-shift: `func[1]` selects sign fill; `func[4]` selects rotate fill from source-0; `func[2]` is word marker (`ct_iu_alu.v:503-507`). |
| `SHIFTER_SLW/SRW` | `00100`/`00101`/`00111`/`10101` | Same fill semantics as SR using `func[1]` sign and `func[4]` rotate; `func[2]` word marker; `shifter_rw_*` uses source bit31/source word. |
| `SHIFTER_EXT` | `01110` (`ext`), `01010` (`extu`) | ALU reads `func[2]`: `1` sign-extend, `0` zero-extend; width mask index is `imm[5:0]` (`ct_iu_alu.v:672-685`). |
| `LOGIC_AND/OR/XOR/LUI/CLI` | `00001` and, `00010` or, `00100` xor, `01000` lui, `10000` cli | Operation chosen by one-hot `sel`; `func` not used by logic result mux. `LOGIC_LUI` = `{{32{src1[19]}},src1[19:0],12'b0}`; `LOGIC_CLI` = sign-extend `src1[5:0]` (`ct_iu_alu.v:697-707`). |
| `MISC_MV` | `00010` mveqz, `00011` mvnez, `01000` vmv.vx, `00100` vmv.s.x, `00000` c.mv | `misc_mv_sel` only examines `func[1:0]`: `00` never selects src2 (so returns src0); `10` selects src2 when `src1 != 0`; `11` selects src2 when `src1 == 0` (`ct_iu_alu.v:715-718`). See §8 naming anomaly. |
| `MISC_FF1` | `00111` ff0, `00110` ff1 | `func[0]` selects ff0 (invert source, find first zero) when `1`, else ff1 (find first one); result is bit index 0..64 (`ct_iu_alu.v:818-890`). |
| `MISC_TSTNBZ` | `00100` | Byte-wise zero-byte detector; result bytes are `ff` for zero input bytes, else `0` (`ct_iu_alu.v:725-732`). `func` not consumed. |
| `MISC_TST` | `00101` | Tests bit `src0[src1[5:0]]`; result zero-extended bit (`ct_iu_alu.v:780-816`). |
| `MISC_REV` / `MISC_REVW` | `01000` / `01001` | Byte reverse 64/32-bit (`ct_iu_alu.v:900-914`). |
| `DIV` | `00101` div, `00100` divu, `01001` rem, `01000` remu, `00111` divw, `00110` divuw, `01011` remw, `01010` remuw | DIV consumer reads: `func[0]=sign enable` (signed=1), `func[1]=word width` (32b=1), `func[2]=divide` (1=div, 0=rem), `func[3]=rem` (1=rem, 0=div) (`ct_iu_div.v:421-424`). |
| `SPECIAL` | `00000` NOP, `00010` ECALL, `00011` EBREAK, `00100` AUIPC, `00101` pseudo-AUIPC, `00110` VSETVLI, `00111` VSETVL | Exact equality decode in `ct_iu_special.v:226-232,343-349`; AUIPC uses `special_imm[19:0]` from separate ALU imm port. |
| `CP0` | `01000` SRET, `01001` WFI, `01010` MRET, `10000` CSRRW, `10001` CSRRS, `10010` CSRRC, `10011` CSRRWI, `10100` CSRRSI, `10101` CSRRCI | CP0 consumer decodes: `func[4]`=CSR class; with `func[4]` set, `func[2:0]` = CSR op 0..5; otherwise `func[3]` plus `func[1:0]` gives WFI=`func[3]&&func[0]`, SRET=`func[3]&&!func[1]&&!func[0]`, MRET=`func[3]&&func[1]` (`ct_cp0_iui.v:725-733`). |
| ALU `fmv.h.x / fmv.w.x / fmv.d.x` | `10000` / `00001` / `00010` | ALU class with `sel=NON_ALU`; ALU forwards `func[4:0]` as `misc_inst_mtvr_inst[4:0]` to VFPU when `dstv_vld` (`ct_iu_alu.v:1048-1066`); values distinguish half/word/double move-to-vector forms. |

#### `sel[20:0]` one-hot list (standard short-ALU interpretation)

| Operation constant | Hex value | Bit position | Meaning (LAU consumer) |
|---|---:|---:|---|
| `ADDER_ADD` | `21'h000001` | 0 | 64-bit add |
| `ADDER_ADDW` | `21'h000002` | 1 | 32-bit add, sign-extend result |
| `ADDER_SUB` | `21'h000004` | 2 | 64-bit subtract |
| `ADDER_SUBW` | `21'h000008` | 3 | 32-bit subtract, sign-extend result |
| `ADDER_SLT` | `21'h000010` | 4 | signed/unsigned compare via `func[3]` |
| `SHIFTER_SL` | `21'h000020` | 5 | left shift 64 |
| `SHIFTER_SR` | `21'h000040` | 6 | right shift 64, fill per `func[4]/func[1]` |
| `SHIFTER_SLW` | `21'h000080` | 7 | left shift word (32-bit, sign-extend result) |
| `SHIFTER_SRW` | `21'h000100` | 8 | right shift word, fill per `func` |
| `SHIFTER_EXT` | `21'h000200` | 9 | bitfield extract (`ext`/`extu`) |
| `LOGIC_AND` | `21'h000400` | 10 | bitwise AND |
| `LOGIC_OR` | `21'h000800` | 11 | bitwise OR |
| `LOGIC_XOR` | `21'h001000` | 12 | bitwise XOR |
| `LOGIC_LUI` | `21'h002000` | 13 | `src1[19:0] << 12` with sign extension |
| `LOGIC_CLI` | `21'h004000` | 14 | sign-extend `src1[5:0]` |
| `MISC_MV` | `21'h008000` | 15 | conditional/plain move per `func[1:0]` |
| `MISC_TSTNBZ` | `21'h010000` | 16 | byte-wise zero test |
| `MISC_TST` | `21'h020000` | 17 | test selected bit |
| `MISC_FF1` | `21'h040000` | 18 | find first one/zero |
| `MISC_REV` | `21'h080000` | 19 | byte reverse 64 |
| `MISC_REVW` | `21'h100000` | 20 | byte reverse 32 |

Constants at `ct_idu_rf_pipe0_decd.v:141-165`; ALU selection groups are `sel[4:0]` -> adder, `sel[9:5]` -> shifter, `sel[20:10]` -> other (`ct_iu_alu.v:930-1022`). The funnel `alu_ex1_eu_sel[2:0]` is generated from these bit ranges (`ct_iu_alu.v:350-352`).

#### Alternate long-ALU interpretation of `sel[20:0]`

When `alu_short=0`, the whole 21-bit `rslt_sel` is compared against exact low-valued constants; these alias existing one-hot codes:

| `sel` value | Long-ALU operation | Source |
|---:|---|---|
| `21'h01` | `ADDER_MAX` (signed 64 max) | `ct_idu_rf_pipe0_decd.v:167`; `ct_iu_alu.v:930-936` |
| `21'h02` | `ADDER_MAXW` (signed 32 max, sign-extend) | `:168` |
| `21'h04` | `ADDER_MIN` (signed 64 min) | `:169` |
| `21'h08` | `ADDER_MINW` (signed 32 min, sign-extend) | `:170` |
| `21'h20` | `ADDER_ADDSL` (`src0 + (src1 << imm[1:0])`) | `:171`; `ct_iu_alu.v:449-465` |

The `ADDER_MAX/MIN*` decode encodings additionally encode unsigned and word variants in `func[3]`/`func[0]` (`ct_idu_rf_pipe0_decd.v:457-500`), and ADDSL uses `imm[1:0]`; the one-hot `sel` value does not distinguish max from add etc. Long-vs-short path is chosen upstream by `IS_ALU_SHORT` from IR `decd_alu_short` (`ct_idu_ir_decd.v:214-229`; `ct_iu_alu.v:350,1042`).

### 1.3 Immediate inputs: `pipe0_decd_src1_imm` and `pipe0_decd_imm`

`decd_imm_sel[4:0]` is one-hot per source form (`ct_idu_rf_pipe0_decd.v:73-89`):

| Form / selector | Condition | `pipe0_decd_src1_imm[63:0]` |
|---|---|---|
| `decd_imm_sel[0]` | `op[6:0]==0110111` (LUI) or `0010111` (AUIPC) | `{44'b0, op[31:12]}` — zero-extended 20-bit upper immediate (`:74-76,108`) |
| `decd_imm_sel[1]` | `op[1:0]==11` and not sel0 | `{{52{op[31]}}, op[31:20]}` — sign-extended 12-bit I/S/B/J-style field (only valid routed opcodes reach here) (`:77-78,109`) |
| `decd_imm_sel[2]` | compressed (`op[1:0]!=11`) and not sel3/sel4 | `{{58{op[12]}}, op[12], op[6:2]}` — sign-extended 6-bit compressed immediate (`:80-82,110-111`) |
| `decd_imm_sel[3]` | `{op[15:13],op[11:7],op[1:0]}==10'b011_00010_01` (`c.addi16sp`) | `{{54{caddisp[9]}}, caddisp[9:0]}`, with `caddisp = {op[12],op[4:3],op[5],op[2],op[6],4'b0}` (`:84-85,93-95,112-113`) |
| `decd_imm_sel[4]` | `{op[15:13],op[1:0]}==5'b000_00` (`c.addi4spn`) | `{54'b0, caddi4spn[9:0]}`, with `caddi4spn = {op[10:7],op[12:11],op[5],op[6],2'b0}` (`:87-88,97-98,114`) |
| default | no selector | `64'bx` (`:115`) |

`pipe0_decd_imm[5:0]` is **not** the normal immediate-shift amount. It is:
[`ct_idu_rf_pipe0_decd.v:123-125`]

```text
decd_ext_offset[5:0] = op[31:26] - op[25:20]
pipe0_decd_imm[5:0]  = op[13] ? decd_ext_offset[5:0] : {4'b0, op[26:25]}
```

Exact consumers in `ct_iu_alu.v`:

- Normal `slli/srli/srai/sll*` shift amounts come from **source operand 1** (`src1[5:0]` / `[4:0]`), whose immediate is built through `src1_imm`; `pipe0_decd_imm` is not used there.
- `addsl` has `op[13]=0`, so `imm[1:0] = op[26:25]`; ALU shifts `src1` left by 0/1/2/3 before adding to `src0` (`ct_iu_alu.v:449-465`).
- `ext/extu` have `op[13]=1`, so `imm = op[31:26] - op[25:20]`; ALU uses this as index into `shifter_extu_mask[63:0]`, where value `N` means a mask of `N+1` low ones. The extraction shifts `src0 >> src1[5:0]` (where `src1` is the sign-extended imm12 `{op[31:20]}`), picks sign from `src0[src1[11:6]]`, and sign/zero-extends according to `func[2]` (`ct_iu_alu.v:503-518,672-685`). Thus effectively `m=op[31:26]`, `l=op[25:20]`, width-1=`m-l`, sign bit = `src0[m]`.
- `indexed loads` (`lrb/lrh/lrw/lrd`, etc.) are **not** decoded here; they are pipe 3/4 cases, with offset shift encoded by `ldr_shift/str_shift` (see §4/§5).

### 1.4 Pipe 0 instruction coverage — 16-bit table

Source: `ct_idu_rf_pipe0_decd.v:221-315`. Pattern is the 10-bit `{op[15:10],op[6:5],op[1:0]}` view.

| Instruction / comment | Casez pattern | eu_sel | sel | func | Immediate / note |
|---|---|---|---|---|---|
| `c.addi4spn` | `10'b000???_??00` | ALU | `ADDER_ADD` | `5'b00000` | sel4 (`C4SPN`); `src1_imm` zero-ext 10-bit scaled-by-4 (`ubfx` bits from pattern) |
| `c.addi / c.nop` | `10'b000???_??01` | ALU | `ADDER_ADD` | `5'b00000` | sel2 (`I6` sign-ext 6) |
| `c.addiw` | `10'b001???_??01` | ALU | `ADDER_ADDW` | `5'b00001` | sel2 |
| `c.li` | `10'b010???_??01` | ALU | `LOGIC_CLI` | `5'b10000` | sel2; `LOGIC_CLI` sign-extends low 6 bits |
| `c.addi16sp, c.lui` | `10'b011???_??01` | ALU | `rd==2 ? ADDER_ADD : LOGIC_LUI` | `rd==2 ? 5'b00000 : 5'b01000` | `rd==2` uses sel3 (`CSP` 10-bit signed scaled 16); otherwise sel2 (`I6`) for LUI |
| `c.srli` | `10'b100?00_??01` | ALU | `SHIFTER_SR` | `5'b00001` | sel2 for shift amount; shifter uses `src1[5:0]` |
| `c.srai` | `10'b100?01_??01` | ALU | `SHIFTER_SR` | `5'b00011` | sel2; arithmetic fill via `func[1]` |
| `c.andi` | `10'b100?10_??01` | ALU | `LOGIC_AND` | `5'b00001` | sel2 |
| `c.sub` | `10'b100011_0001` | ALU | `ADDER_SUB` | `5'b00010` | register-register; no immediate |
| `c.xor` | `10'b100011_0101` | ALU | `LOGIC_XOR` | `5'b00100` | R-type |
| `c.or` | `10'b100011_1001` | ALU | `LOGIC_OR` | `5'b00010` | R-type |
| `c.and` | `10'b100011_1101` | ALU | `LOGIC_AND` | `5'b00001` | R-type |
| `c.subw` | `10'b100111_0001` | ALU | `ADDER_SUBW` | `5'b00011` | R-type |
| `c.addw` | `10'b100111_0101` | ALU | `ADDER_ADDW` | `5'b00001` | R-type |
| `c.slli` | `10'b000???_??10` | ALU | `SHIFTER_SL` | `5'b00000` | sel2 for shift amount |
| `c.mv` | `10'b1000??_??10` | ALU | `MISC_MV` | `5'b00000` | instruction is register move via `MISC_MV`; decoder still computes sel2 imm |
| `c.add / c.ebreak` | `10'b1001??_??10` | `op[6:2]==0 ? SPECIAL : ALU` | `op[6:2]==0 ? NON_ALU : ADDER_ADD` | `op[6:2]==0 ? SPECIAL_EBREAK : 5'b00000` | `c.ebreak` is SPECIAL/EBREAK; non-zero `op[6:2]` is c.add |
| default | — | `4'b0000` | `NON_ALU` | `5'b00000` | invalid compressed decode |

### 1.5 Pipe 0 instruction coverage — 32-bit table

Source: `ct_idu_rf_pipe0_decd.v:332-725`. Pattern is the 15-bit `{op[31:25],op[14:12],op[6:2]}` view; `op[1:0]=11` is implicit.

| Instruction / comment | Casez pattern | eu_sel | sel | func[4:0] | Immediate / note |
|---|---|---|---|---|---|
| `lui` | `15'b??????????01101` | ALU | `LOGIC_LUI` | `01000` | sel0 `U20`; LUI result shifts `src1[19:0]<<12` |
| `auipc` | `15'b??????????00101` | SPECIAL | `NON_ALU` | `SPECIAL_AUIPC` (`00100`) | sel0 `U20`; SPECIAL uses `special_imm[19:0]` from `src1_imm[19:0]` plus PC (`ct_iu_special.v:356-360`) |
| `pseudo auipc` | `15'b??????????00111` | SPECIAL | `NON_ALU` | `SPECIAL_PSEUDO_AUIPC` (`00101`) | sel1 `I12`; used for JAL/JALR/C.JALR link piece-0 rewritten opcode `7'b0011111` |
| `addi` | `15'b???????00000100` | ALU | `ADDER_ADD` | `00000` | sel1 `I12` |
| `slti` | `15'b???????01000100` | ALU | `ADDER_SLT` | `00110` | sel1 `I12` signed compare |
| `sltiu` | `15'b???????01100100` | ALU | `ADDER_SLT` | `01110` | sel1 `I12`; unsigned flag `func[3]=1` |
| `xori` | `15'b???????10000100` | ALU | `LOGIC_XOR` | `00100` | sel1 `I12` |
| `ori` | `15'b???????11000100` | ALU | `LOGIC_OR` | `00010` | sel1 `I12` |
| `andi` | `15'b???????11100100` | ALU | `LOGIC_AND` | `00001` | sel1 `I12` |
| `slli` | `15'b000000?00100100` | ALU | `SHIFTER_SL` | `00000` | sel1; shift amount `src1[5:0]` |
| `srli` | `15'b000000?10100100` | ALU | `SHIFTER_SR` | `00001` | sel1; shift amount `src1[5:0]`, logical |
| `srai` | `15'b010000?10100100` | ALU | `SHIFTER_SR` | `00011` | sel1; arithmetic fill `func[1]=1` |
| `addiw` | `15'b???????00000110` | ALU | `ADDER_ADDW` | `00001` | sel1 `I12` |
| `slliw` | `15'b000000000100110` | ALU | `SHIFTER_SLW` | `00100` | sel1; word shift (src1[4:0]) |
| `srliw` | `15'b000000010100110` | ALU | `SHIFTER_SRW` | `00101` | sel1; word logical right |
| `sraiw` | `15'b010000010100110` | ALU | `SHIFTER_SRW` | `00111` | sel1; word arithmetic right |
| `addw` | `15'b000000000001110` | ALU | `ADDER_ADDW` | `00001` | R-type |
| `subw` | `15'b010000000001110` | ALU | `ADDER_SUBW` | `00011` | R-type |
| `sllw` | `15'b000000000101110` | ALU | `SHIFTER_SLW` | `00100` | R-type word |
| `srlw` | `15'b000000010101110` | ALU | `SHIFTER_SRW` | `00101` | R-type word |
| `sraw` | `15'b010000010101110` | ALU | `SHIFTER_SRW` | `00111` | R-type word |
| `add` | `15'b000000000001100` | ALU | `ADDER_ADD` | `00000` | R-type |
| `sub` | `15'b010000000001100` | ALU | `ADDER_SUB` | `00010` | R-type |
| `sll` | `15'b000000000101100` | ALU | `SHIFTER_SL` | `00000` | R-type |
| `slt` | `15'b000000001001100` | ALU | `ADDER_SLT` | `00110` | signed compare |
| `pseudo_min` | `15'b010000001001100` | ALU | `ADDER_MIN` | `10100` | long ALU; sel=`21'h04`; signed min |
| `pseudo_max` | `15'b011000001001100` | ALU | `ADDER_MAX` | `10000` | long ALU; sel=`21'h01`; signed max |
| `pseudo_minw` | `15'b010000001001110` | ALU | `ADDER_MINW` | `10101` | long ALU; sel=`21'h08`; signed word min |
| `pseudo_maxw` | `15'b011000001001110` | ALU | `ADDER_MAXW` | `10001` | long ALU; sel=`21'h02`; signed word max |
| `sltu` | `15'b000000001101100` | ALU | `ADDER_SLT` | `01110` | unsigned (`func[3]=1`) |
| `pseudo_minu` | `15'b010000001101100` | ALU | `ADDER_MIN` | `11100` | long ALU; unsigned min |
| `pseudo_maxu` | `15'b011000001101100` | ALU | `ADDER_MAX` | `11000` | long ALU; unsigned max |
| `pseudo_minuw` | `15'b010000001101110` | ALU | `ADDER_MINW` | `11101` | long ALU; unsigned word min |
| `pseudo_maxuw` | `15'b011000001101110` | ALU | `ADDER_MAXW` | `11001` | long ALU; unsigned word max |
| `xor` | `15'b000000010001100` | ALU | `LOGIC_XOR` | `00100` | R-type |
| `srl` | `15'b000000010101100` | ALU | `SHIFTER_SR` | `00001` | logical right |
| `sra` | `15'b010000010101100` | ALU | `SHIFTER_SR` | `00011` | arithmetic right |
| `or` | `15'b000000011001100` | ALU | `LOGIC_OR` | `00010` | R-type |
| `and` | `15'b000000011101100` | ALU | `LOGIC_AND` | `00001` | R-type |
| `div` | `15'b000000110001100` | DIV | `NON_ALU` | `00101` | signed 64 div (`func: sign=1,word=0,div=1,rem=0`) |
| `divu` | `15'b000000110101100` | DIV | `NON_ALU` | `00100` | unsigned 64 div (sign=0,word=0,div=1,rem=0) |
| `rem` | `15'b000000111001100` | DIV | `NON_ALU` | `01001` | signed 64 rem (sign=1,word=0,div=0,rem=1) |
| `remu` | `15'b000000111101100` | DIV | `NON_ALU` | `01000` | unsigned 64 rem |
| `divw` | `15'b000000110001110` | DIV | `NON_ALU` | `00111` | signed 32 word div (word=1) |
| `divuw` | `15'b000000110101110` | DIV | `NON_ALU` | `00110` | unsigned 32 word div |
| `remw` | `15'b000000111001110` | DIV | `NON_ALU` | `01011` | signed 32 word rem |
| `remuw` | `15'b000000111101110` | DIV | `NON_ALU` | `01010` | unsigned 32 word rem |
| `ecall / ebreak` | `15'b000000000011100` | SPECIAL | `NON_ALU` | `op[20] ? SPECIAL_EBREAK : SPECIAL_ECALL` (`00011` / `00010`) | `op[20]` distinguishes ebreak/ecall in this SYSTEM pattern |
| `sret / wfi` | `15'b000100000011100` | CP0 | `NON_ALU` | `op[20] ? 5'b01001 : 5'b01000` (WFI=01001, SRET=01000) | comment `//deal in fence`; also identified in ID fence predecode |
| `mret` | `15'b001100000011100` | CP0 | `NON_ALU` | `01010` | comment `//deal in fence` |
| `csrrw` | `15'b???????00111100` | CP0 | `NON_ALU` | `10000` | CSR op 0; comment `//deal in fence` |
| `csrrs` | `15'b???????01011100` | CP0 | `NON_ALU` | `10001` | CSR op 1 |
| `csrrc` | `15'b???????01111100` | CP0 | `NON_ALU` | `10010` | CSR op 2 |
| `csrwi` | `15'b???????10111100` | CP0 | `NON_ALU` | `10011` | CSR immediate op 3 |
| `csrsi` | `15'b???????11011100` | CP0 | `NON_ALU` | `10100` | CSR immediate op 4 |
| `csrci` | `15'b???????11111100` | CP0 | `NON_ALU` | `10101` | CSR immediate op 5 |
| `fmv.h.x` | `15'b111101000010100` | ALU | `NON_ALU` | `10000` | ALU class, MTVR selector; result forwarded to VFPU |
| `fmv.w.x` | `15'b111100000010100` | ALU | `NON_ALU` | `00001` | ALU class, MTVR selector |
| `fmv.d.x` | `15'b111100100010100` | ALU | `NON_ALU` | `00010` | ALU class, MTVR selector |
| `addsl` | `15'b00000??00100010` | ALU | `ADDER_ADDSL` | `00111` | sel1 imm12 (unused by addsl); ALU `imm[1:0]=op[26:25]` selects left shift 0..3 |
| `srri` | `15'b000100?00100010` | ALU | `SHIFTER_SR` | `10001` | rotate-right immediate; `func[4]=1` selects rotate fill; `imm` formula gives op[26:25] but shift amount comes from source/immediate path |
| `srriw` | `15'b000101?00100010` | ALU | `SHIFTER_SRW` | `10101` | rotate-right word immediate; `func[4]=1`, word marker `func[2]=1` |
| `tstnbz` | `15'b100000000100010` | ALU | `MISC_TSTNBZ` | `00100` | byte-wise zero-byte test |
| `rev` | `15'b100000100100010` | ALU | `MISC_REV` | `01000` | byte-reverse 64 |
| `ff0` | `15'b100001000100010` | ALU | `MISC_FF1` | `00111` | find first zero (`func[0]=1`) |
| `ff1` | `15'b100001100100010` | ALU | `MISC_FF1` | `00110` | find first one (`func[0]=0`) |
| `tst` | `15'b100010?00100010` | ALU | `MISC_TST` | `00101` | test bit `src0[src1[5:0]]` |
| `revw` | `15'b100100000100010` | ALU | `MISC_REVW` | `01001` | byte-reverse 32 |
| `mveqz` | `15'b010000000100010` | ALU | `MISC_MV` | `00010` | conditional move; see `misc_mv_sel` condition in §8 |
| `mvnez` | `15'b010000100100010` | ALU | `MISC_MV` | `00011` | conditional move; see `misc_mv_sel` condition in §8 |
| `ext` | `15'b???????01000010` | ALU | `SHIFTER_EXT` | `01110` | `func[2]=1` signed extract; `imm[5:0]=op[31:26]-op[25:20]` width-1 |
| `extu` | `15'b???????01100010` | ALU | `SHIFTER_EXT` | `01010` | `func[2]=0` unsigned extract; same imm formula |
| `vmv.vx` | `15'b010111110010101` | ALU | `MISC_MV` | `01000` | vector move decode value (MISC_MV) |
| `vmv.s.x` | `15'b001101111010101` | ALU | `MISC_MV` | `00100` | vector move decode value (MISC_MV) |
| `vsetvli` | `15'b0??????11110101` | SPECIAL | `NON_ALU` | `SPECIAL_VSETVLI` (`00110`) | `op[31]=0`, funct3=111, opcode `1010111`; vector config |
| `vsetvl` | `15'b100000011110101` | SPECIAL | `NON_ALU` | `SPECIAL_VSETVL` (`00111`) | `op[31:25]=1000000`, vector config |
| default | — | SPECIAL | `NON_ALU` | `SPECIAL_NOP` (`00000`) | 32-bit invalid/default also same as expt override |

## 2. Pipe 1 — `ct_idu_rf_pipe1_decd.v` (AIQ1 / IU pipe 1)

### 2.1 Ports and top-level outputs

| Port | Width | Meaning |
|---|---:|---|
| `pipe1_decd_opcode` | 32 | Raw/synthetic opcode; `op[1:0]==11` selects 32-bit table else compressed table (`ct_idu_rf_pipe1_decd.v:29,203-214`). |
| `pipe1_decd_eu_sel` | 2 | `ALU=2'b01`, `MULT=2'b10` (`:163-166`). |
| `pipe1_decd_func` | 5 | Same ALU/function sub-encodings as pipe 0 for shared cases; `5'b00000` for all MULT cases. |
| `pipe1_decd_imm` | 6 | Same formula as pipe 0 (`op[13] ? ext_offset : op[26:25]`); `srri`/`addsl`/`ext` use same ALU consumer semantics (`:122-124`). |
| `pipe1_decd_mult_func` | 8 | Multiply-accumulate/result encoding; see §2.3. |
| `pipe1_decd_sel` | 21 | Same `ALU_SEL` list and long-ALU aliases as pipe 0 (`:168-198`). |
| `pipe1_decd_src1_imm` | 64 | Same 5-selector immediate construction as pipe 0 (`:70-114`). |

There is no exception override port. Native 16-bit/32-bit tables differ from pipe 0 as detailed in §2.4.

### 2.2 Shared `sel`/`func` semantics

Pipe 1 reuses exactly the `ALU` `sel[20:0]` table and constants from §1.2; its ALU consumer is the same `ct_iu_alu` module (`ct_iu_top.v:887`), and its `src1_imm`/`imm` formulas are identical (`ct_idu_rf_pipe1_decd.v:70-124`). The `func[4:0]` group semantics for LUI/ALU/shifter/extension/misc/mtv/FMV are the same as pipe 0; MULT always emits `func=5'b00000` and `sel=NON_ALU` (`ct_idu_rf_pipe1_decd.v:516-540,611-640`).

### 2.3 `mult_func[7:0]` encoding

Definitions (`ct_idu_rf_pipe1_decd.v:139-155`):

```text
decd_mult_mula_muls = ({op[27:26], op[4]} == 3'b000)
mf[0] = (op[13:12] != 2'b00) && op[4]                  // rslt_sel[0]
mf[1] = op[3] && !mula_muls                            // rslt_sel[1]
mf[2] = (op[3] && !mula_muls) || (op[13:12] == 2'b11)  // unsigned src0 top bit / high-word marker
mf[3] = (op[3] && !mula_muls) || op[13]                // unsigned src1 top bit
mf[4] = op[27]                                         // halfword sign-extension marker
mf[5] = !op[4]                                         // addend low-32 enable
mf[6] = decd_mult_mula_muls                            // mula/muls class + addend high-33 enable
mf[7] = op[25] && !op[4]                               // addend subtract
```

Consumer semantics in `ct_iu_mult.v`:

- `mult_func[1:0]` is `rslt_sel`: `00` = low 64 bits `result[63:0]`; `01` = high 64 bits `result[127:64]`; `10` = sign-extended low word `{{32{result[31]}},result[31:0]}`; `11` unused/default x (`ct_iu_mult.v:649-658`).
- `bit2` gates `src0[64]` (65th sign bit) to `0` when 1; `bit3` gates `src1[64]` to `0` when 1. The 65-bit inputs make `0` unsigned and `1` signed (`ct_iu_mult.v:293-307`).
- `bit4` replaces the low 32 bits of both multiplicands with sign-extension from bit 15 (`{{16{src[15]}},src[15:0]}`) for the halfword forms (`ct_iu_mult.v:297-306`).
- `bit5` enables `src2[31:0]`; `bit6` sets `mult_ex2_src2_h`/high addend path (`{src2[63],src2[63:32]}`); `bit7` drives multiplier `sub_vld` (subtract addend) (`ct_iu_mult.v:311-315,379-388,514-519,628`).

Resulting values for every multiply instruction (`casez` patterns are in `ct_idu_rf_pipe1_decd.v:516-540,611-640`):

| Mnemonic | Casez pattern `{op31:25,op14:12,op6:2}` | `mult_func[7:0]` binary | hex | `rslt_sel` | Note |
|---|---|---:|---:|---|---|
| `mul` | `0000001_000_01100` | `00000000` | `0x00` | `00` low64 | signed×signed, no addend |
| `mulh` | `0000001_001_01100` | `00000001` | `0x01` | `01` high64 | signed×signed |
| `mulhsu` | `0000001_010_01100` | `00001001` | `0x09` | `01` high64 | src0 signed, src1 unsigned (`bit3=1`) |
| `mulhu` | `0000001_011_01100` | `00001101` | `0x0D` | `01` high64 | both unsigned (`bit2=1,bit3=1`) |
| `mulw` | `0000001_000_01110` | `00001110` | `0x0E` | `10` word | 32-bit product sign-extend (`bit1=1,bit2=1,bit3=1`) |
| `mula` | `0010000_001_00010` | `01100000` | `0x60` | `00` low64 | addend low+high (`bit5=1,bit6=1`) |
| `muls` | `0010001_001_00010` | `11100000` | `0xE0` | `00` low64 | subtract addend (`bit7=1`) |
| `mulaw` | `0010010_001_00010` | `00101110` | `0x2E` | `10` word | unsigned word addend (`bit1..3,bit5`) |
| `mulsw` | `0010011_001_00010` | `10101110` | `0xAE` | `10` word | unsigned word subtract addend (`bit7`) |
| `mulah` | `0010100_001_00010` | `00111110` | `0x3E` | `10` word | halfword sign-ext marker (`bit4=1`) + unsigned |
| `mulsh` | `0010101_001_00010` | `10111110` | `0xBE` | `10` word | halfword marker + subtract addend |

`mula/muls/mulaw/mulsw/mulah/mulsh` patterns are T-HEAD custom multiply-add/sub forms; their `eu_sel=MULT`, `sel=NON_ALU`, `func=00000` (`ct_idu_rf_pipe1_decd.v:611-640`).

### 2.4 Pipe 1 instruction coverage — 16-bit table

Source: `ct_idu_rf_pipe1_decd.v:218-315`. Pattern view same 10-bit compressed view as §1.4.

| Instruction | Casez pattern | eu_sel | sel | func | Immediate / note |
|---|---|---|---|---|---|
| `c.addi4spn` | `10'b000???_??00` | ALU | `ADDER_ADD` | `00000` | sel4 |
| `c.addi / c.nop` | `10'b000???_??01` | ALU | `ADDER_ADD` | `00000` | sel2 |
| `c.addiw` | `10'b001???_??01` | ALU | `ADDER_ADDW` | `00001` | sel2 |
| `c.li` | `10'b010???_??01` | ALU | `LOGIC_CLI` | `10000` | sel2 |
| `c.addi16sp, c.lui` | `10'b011???_??01` | ALU | `rd==2 ? ADDER_ADD : LOGIC_LUI` | `rd==2 ? 00000 : 01000` | sel3 vs sel2 as pipe 0 |
| `c.srli` | `10'b100?00_??01` | ALU | `SHIFTER_SR` | `00001` | sel2 |
| `c.srai` | `10'b100?01_??01` | ALU | `SHIFTER_SR` | `00011` | sel2 |
| `c.andi` | `10'b100?10_??01` | ALU | `LOGIC_AND` | `00001` | sel2 |
| `c.sub` | `10'b100011_0001` | ALU | `ADDER_SUB` | `00010` | R-type |
| `c.xor` | `10'b100011_0101` | ALU | `LOGIC_XOR` | `00100` | R-type |
| `c.or` | `10'b100011_1001` | ALU | `LOGIC_OR` | `00010` | R-type |
| `c.and` | `10'b100011_1101` | ALU | `LOGIC_AND` | `00001` | R-type |
| `c.subw` | `10'b100111_0001` | ALU | `ADDER_SUBW` | `00011` | R-type |
| `c.addw` | `10'b100111_0101` | ALU | `ADDER_ADDW` | `00001` | R-type |
| `c.slli` | `10'b000???_??10` | ALU | `SHIFTER_SL` | `00000` | sel2 |
| `c.mv` | `10'b1000??_??10` | ALU | `MISC_MV` | `00000` | R-type move |
| `c.add` | `10'b1001??_??10` | ALU | `ADDER_ADD` | `00000` | **No `c.ebreak` special-case in pipe 1**; same pattern always ALU add |
| default | — | `2'b00` | `NON_ALU` | `00000` | invalid |

### 2.5 Pipe 1 instruction coverage — 32-bit table

Source: `ct_idu_rf_pipe1_decd.v:325-665`. All base ALU, custom, fp-move, vector-move and min/max rows are identical in eu_sel/sel/func/imm classification to pipe 0 §1.5 unless marked below. The complete set of pipe-1-specific rows and rows absent from pipe 1 is:

**Present in pipe 1 and identical to pipe 0 rows** (`ct_idu_rf_pipe1_decd.v:331-516,556-640,641-660`):
`lui`, `addi`, `slti`, `sltiu`, `xori`, `ori`, `andi`, `slli`, `srli`, `srai`, `addiw`, `slliw`, `srliw`, `sraiw`, `addw`, `subw`, `sllw`, `srlw`, `sraw`, `add`, `sub`, `sll`, `slt`, `pseudo_min`, `pseudo_max`, `pseudo_minw`, `pseudo_maxw`, `sltu`, `pseudo_minu`, `pseudo_maxu`, `pseudo_minuw`, `pseudo_maxuw`, `xor`, `srl`, `sra`, `or`, `and`, `fmv.h.x`, `fmv.w.x`, `fmv.d.x`, `addsl`, `srri`, `srriw`, `tstnbz`, `rev`, `ff0`, `ff1`, `tst`, `revw`, `mveqz`, `mvnez`, `ext`, `extu`, `vmv.vx`, `vmv.s.x` (patterns exactly the same as §1.5).

**Pipe 1-only 32-bit rows:**

| Instruction | Casez pattern | eu_sel | sel | func[4:0] | `mult_func` | Immediate / note |
|---|---|---|---|---|---|---|
| `mul` | `15'b000000100001100` | MULT | `NON_ALU` | `00000` | `0x00` | register multiply |
| `mulh` | `15'b000000100101100` | MULT | `NON_ALU` | `00000` | `0x01` | high signed |
| `mulhsu` | `15'b000000101001100` | MULT | `NON_ALU` | `00000` | `0x09` | high signed×unsigned |
| `mulhu` | `15'b000000101101100` | MULT | `NON_ALU` | `00000` | `0x0D` | high unsigned |
| `mulw` | `15'b000000100001110` | MULT | `NON_ALU` | `00000` | `0x0E` | word product signext |
| `mula` | `15'b001000000100010` | MULT | `NON_ALU` | `00000` | `0x60` | custom addend multiply |
| `muls` | `15'b001000100100010` | MULT | `NON_ALU` | `00000` | `0xE0` | custom subtract addend |
| `mulaw` | `15'b001001000100010` | MULT | `NON_ALU` | `00000` | `0x2E` | custom word addend |
| `mulsw` | `15'b001001100100010` | MULT | `NON_ALU` | `00000` | `0xAE` | custom word subtract addend |
| `mulah` | `15'b001010000100010` | MULT | `NON_ALU` | `00000` | `0x3E` | custom halfword addend |
| `mulsh` | `15'b001010100100010` | MULT | `NON_ALU` | `00000` | `0xBE` | custom halfword subtract addend |
| default (all unmatched 16-bit/32-bit) | — | `00` (2-bit zero) | `NON_ALU` | `00000` | — | no expt override; zero control |

**Absent from pipe 1 (pipe 0-only rows):** `auipc`, `pseudo auipc`, all eight `div/rem/divu/remu/divw/divuw/remw/remuw`, `ecall/ebreak`, `sret/wfi`, `mret`, all six `csrrw/rs/rc/wi/si/ci`, `vsetvli`, `vsetvl`. Pipe 1 therefore cannot serve AUIPC/CSR/system/DIV/VSET; those must be in AIQ0. `mul` and all custom `mula*`/`mul*` forms cannot be served by pipe 0.

## 3. Pipe 2 — `ct_idu_rf_pipe2_decd.v` (BIQ / BJU)

### 3.1 Outputs and `func[7:0]`

| Port | Width | Meaning |
|---|---:|---|
| `pipe2_decd_opcode` | 32 | raw/synthetic branch/jump opcode (`ct_idu_rf_pipe2_decd.v:25,47`). |
| `pipe2_decd_func` | 8 | branch/jump condition and kind bitmap; see below (`:26,107-109`). |
| `pipe2_decd_offset` | 21 | signed branch/jump immediate offset (bit0 always 0) built per format (`:27,61-96`). |
| `pipe2_decd_src1_imm` | 64 | constant `64'b0`; BJU uses `offset` plus PC/src0, never an ALU immediate (`:55`). |

`func[7:0]` is not one-hot for the whole byte; it is a bitmap of two jump types plus six branch-condition bits (`ct_iu_bju.v:618-666`):

| `func` bit | Encoding | Meaning | BJU use |
|---:|---|---|---|
| 7 | `1` in `8'b10_000000` or `8'b10000000` | indirect jump / JALR / C.JR / C.JALR target = `src0 + offset` | `bju_inst_jmp = func[7]`; target mux selects jump path (`ct_iu_bju.v:620,695-718`) |
| 6 | `1` in `8'b01_000000` or `8'b01000000` | direct unconditional branch / JAL target = PC-relative | `bju_inst_br = func[6]`; `bju_inst_uncondbr=bju_inst_br` (`:618,654-671`) |
| 5 | `1` for BEQ/C.BEQZ | branch if equal | `condbr_taken` uses `func[5] && branch_beq_taken` |
| 4 | `1` for BNE/C.BNEZ | branch if not equal | `func[4] && branch_bne_taken` |
| 3 | `1` for BLT | signed less-than | `func[3] && branch_blt_taken` |
| 2 | `1` for BLTU | unsigned less-than | `func[2] && branch_bltu_taken` |
| 1 | `1` for BGE | signed greater/equal | `func[1] && branch_bge_taken` |
| 0 | `1` for BGEU | unsigned greater/equal | `func[0] && branch_bgeu_taken` |

BJU conditions and comparisons are at `ct_iu_bju.v:640-666`; `bju_inst_condbr = |func[5:0]` (`:654`). All other bit combinations are zero/unused.

### 3.2 Offset format construction

`decd_imm_sel[5:0]` classification (`ct_idu_rf_pipe2_decd.v:61-71`):

| Sel | Condition | Format / instruction | `pipe2_decd_offset[20:0]` (verbatim RTL) |
|---:|---|---|---|
| 0 | `op[3:0] == 4'b1111` | JAL (`opcode 1101111`) | `{op[31], op[19:12], op[20], op[30:21], 1'b0}` (`:81-82`) |
| 1 | `op[3:0] == 4'b0111` | JALR (`opcode 1100111`) | `{{9{op[31]}}, op[31:20]}` (signed 12; **bit0 = op[20], NOT always 0** — JALR target adds `offset[11:0]` unshifted, `ct_iu_bju.v:698-699`; erratum fixed 2026-12-29 per oracle Pass-2 review) (`:83`) |
| 2 | `op[3:0] == 4'b0011` | B-type branches (`opcode 1100011`) | `{{8{op[31]}}, op[31], op[7], op[30:25], op[11:8], 1'b0}` (`:84-86`) |
| 3 | `{op[15:14],op[1:0]} == 4'b10_01` | C.J (`op[15:14]=10`, quadrant 01) | `{{9{op[12]}}, op[12], op[8], op[10:9], op[6], op[7], op[2], op[11], op[5:3], 1'b0}` (CJ 12-bit) (`:87-91`) |
| 4 | `{op[15:14],op[1:0]} == 4'b11_01` | C.BEQZ/C.BNEZ (`op[15:14]=11`, quadrant 01) | `{{12{op[12]}}, op[12], op[6:5], op[2], op[11:10], op[4:3], 1'b0}` (CB 9-bit) (`:92-94`) |
| 5 | `op[1:0] == 2'b10` | C.JR/C.JALR | `21'b0` (`:95`) |
| default | none match | invalid/malformed | `21'bx` (`:96`) |

### 3.3 Pipe 2 instruction coverage

16-bit (`ct_idu_rf_pipe2_decd.v:120-134`), pattern 10-bit `{op[15:10],op[6:5],op[1:0]}`:

| Instruction | Casez pattern | `func[7:0]` | Offset selector / note |
|---|---|---|---|
| `c.j` | `10'b101???_??01` | `8'b01_000000` (bit6=JAL-style direct uncond) | selector3 CJ offset |
| `c.beqz` | `10'b110???_??01` | `8'b00_100000` (bit5=BEQ) | selector4 CB offset |
| `c.bnez` | `10'b111???_??01` | `8'b00_010000` (bit4=BNE) | selector4 CB offset |
| `c.jr` | `10'b1000??_??10` | `8'b10_000000` (bit7=indirect jump) | selector5 zero offset |
| `c.jalr` | `10'b1001??_??10` | `8'b10_000000` (bit7=indirect jump) | selector5 zero offset; link side is split into pseudo-AUIPC piece in ID (`ct_idu_id_split_short.v:296-330`) |
| default | — | `8'b0` | offset may be x unless a generic selector matches; invalid isn't expected |

32-bit (`ct_idu_rf_pipe2_decd.v:147-167`), pattern `{op31:25,op14:12,op6:2}`:

| Instruction | Casez pattern | `func[7:0]` | Offset selector / note |
|---|---|---|---|
| `jal` | `15'b??????????11011` | `8'b01000000` (bit6 direct) | selector0 J offset |
| `jalr` | `15'b???????00011001` | `8'b10000000` (bit7 indirect) | selector1 signed imm12; target `src0 + offset` |
| `beq` | `15'b???????00011000` | `8'b00100000` (bit5) | selector2 B offset |
| `bne` | `15'b???????00111000` | `8'b00_010000` (bit4) | selector2 |
| `blt` | `15'b???????10011000` | `8'b00001000` (bit3) | selector2 |
| `bge` | `15'b???????10111000` | `8'b00000010` (bit1) | selector2 |
| `bltu` | `15'b???????11011000` | `8'b00000100` (bit2) | selector2 |
| `bgeu` | `15'b???????11111000` | `8'b00000001` (bit0) | selector2 |
| default | — | `8'b0` | invalid |

### 3.4 Pcall/RTS/PCFIFO hints (not in `func`)

`pcall`, `rts`, and `pcfifo` are **not** produced by pipe 2. They are separate IR-decoder flags carried through IS/BIQ and passed alongside `func`:
- `decd_return` / `decd_rts`: C.JR x1/x5, C.JALR x5 (rd? pattern), JALR x1/x5 with rs1 != rd (`ct_idu_ir_decd.v:445-453`);
- `decd_sub_call` / `decd_pcall`: C.JALR non-x0, JAL rd=x1/x5, JALR rd=x1/x5 (`:455-465`);
- `x_rts`/`x_pcall` gated by `!x_illegal` (`:189-190`).
These become `IS_RTS`/`IS_PCALL`/`IS_PCFIFO` (`ct_idu_is_dp.v:1577-1579,5332-5335`) and reach BJU as `idu_iu_rf_pipe2_rts`/`pcall` from BIQ payload (`ct_idu_rf_dp.v:2791-2792`). Pipe 2 does not re-derive them.

## 4. Pipe 3 — `ct_idu_rf_pipe3_decd.v` (LSIQ pipe 3 / LSU load-address path)

### 4.1 Output field semantics

| Port | Width | Meaning / encoding |
|---|---:|---|
| `pipe3_decd_opcode` | 32 | raw/synthetic load/atomic/integer/vector load opcode (`ct_idu_rf_pipe3_decd.v:29,74`). |
| `pipe3_decd_atomic` | 1 | `1` for LR.W/LR.D and all AMO .W/.D load-side cases; `0` for ordinary/float/compressed/indexed loads (`:209-270,100-408,422-689`). |
| `pipe3_decd_sign_extend` | 1 | `1` for signed loads (`lb/lh/lw`, `lrb/lrh/lrw/lurb/lurh/lurw`, `flrw/flurw`, AMO `*w`/`lr.w`); `0` for unsigned or 64-bit/double/float cases (`:103-407,422-689`). In LSU `ld_ag_sign_extend` selects sign extension of load result (`ct_lsu_ld_ag.v:671`). |
| `pipe3_decd_inst_type` | 2 | `2'b00` = ordinary load or atomic AMO load-half; `2'b01` = LR (`lr.w/lr.d`). LSU decodes: `ld_inst=!atomic&&type==00`, `lr_inst=atomic&&type==01`, `ldamo_inst=atomic&&type==00` (`ct_lsu_ld_ag.v:816-822`). |
| `pipe3_decd_inst_size` | 2 | `BYTE=00`, `HALF=01`, `WORD=10`, `DWORD=11` (`:69-72`); drives access size/byte-valid logic (`ct_lsu_ld_ag.v:845-870`). |
| `pipe3_decd_inst_fls` | 1 | `1` for scalar FP loads (`flh/flw/fld`, `c.fld/c.fldsp`) and indexed float loads (`flrw/flrd/flurw/flurd`); `0` otherwise (`:286-407,632-689`). LSU `ld_ag_inst_vfls=inst_fls` (`ct_lsu_ld_ag.v:834`). |
| `pipe3_decd_lsfifo` | 1 | `1` for ordinary/float/compressed non-stack loads and indexed loads; `0` for atomics and stack-pointer compressed loads (`c.fldsp/c.lwsp/c.ldsp`) (`:100-689`). Enables LSU load prefetch/fifo path (`ct_lsu_ld_ag.v:827-830`). |
| `pipe3_decd_off_0_extend` | 1 | `1` only for `lurb/lurh/lurw/lurd/lurbu/lurhu/lurwu/flurw/flurd` (the `lur*`/`flur*` indexed forms); forces upper offset bits to zero in LSU dynamic-offset handling (`:527-689`; `ct_lsu_ld_ag.v:740-753`). |
| `pipe3_decd_offset` | 12 | Immediate offset: `op[31:20]` for ordinary loads; explicit compressed formulas below; `0` for atomics and indexed load forms (`:100-689`). |
| `pipe3_decd_offset_plus` | 13 | `{offset[11],offset[11:0]} + 13'h10` (sign-extend offset to 13 bits, add 16); used as second-half split offset (`:725-726`). |
| `pipe3_decd_shift` | 4 | One-hot offset left-shift selector: `4'b0001/0010/0100/1000` shifts offset by `0/1/2/3` bits; LSU computes `offset_aftershift` from these bits (`ct_lsu_ld_ag.v:789-792`). Ordinary loads/atomics `4'b1`; indexed `lr*/lur*/flr*/flur*` use `ldr_shift[3:0]` selected by `op[26:25]` (`ct_idu_rf_pipe3_decd.v:77-89`). |
| `pipe3_decd_inst_ldr` | 1 | `1` only for indexed load forms `lrb..lurwu`, `flrw/flrd/flurw/flurd`; LSU uses `src1` dynamic offset instead of sign-extended `offset[11:0]` (`ct_idu_rf_pipe3_decd.v:422-689`; `ct_lsu_ld_ag.v:739-753,816`). |
| internal `pipe3_decd_inst_vls` | — | Assigned `0` in every case; not an output port (`:44,100-689`). |

### 4.2 Pipe 3 instruction coverage (all casez entries)

Source: `ct_idu_rf_pipe3_decd.v:100-720`; all patterns are full 32-bit `decd_op[31:0]` casez labels. Abbreviations: atom=`atomic`, sx=`sign_extend`, typ=`inst_type`, sz=`inst_size` (`00`B/`01`H/`10`W/`11`D), fls=`inst_fls`, ldr=`inst_ldr`, o0=`off_0_extend`, lsf=`lsfifo`, sh=`shift`, off=`offset[11:0]`.

| Mnemonic | 32-bit casez pattern | atom | sx | typ | sz | fls | ldr | o0 | lsf | sh | off |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|
| `lb` | `32'b?????????????????000?????0000011` | 0 | 1 | 00 | 00 | 0 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `lh` | `32'b?????????????????001?????0000011` | 0 | 1 | 00 | 01 | 0 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `lw` | `32'b?????????????????010?????0000011` | 0 | 1 | 00 | 10 | 0 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `lbu` | `32'b?????????????????100?????0000011` | 0 | 0 | 00 | 00 | 0 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `lhu` | `32'b?????????????????101?????0000011` | 0 | 0 | 00 | 01 | 0 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `lwu` | `32'b?????????????????110?????0000011` | 0 | 0 | 00 | 10 | 0 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `ld` | `32'b?????????????????011?????0000011` | 0 | 0 | 00 | 11 | 0 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `lr.w` | `32'b00010??00000?????010?????0101111` | 1 | 1 | 01 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoswap.w` | `32'b00001????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoadd.w` | `32'b00000????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoxor.w` | `32'b00100????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoand.w` | `32'b01100????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoor.w` | `32'b01000????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amomin.w` | `32'b10000????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amomax.w` | `32'b10100????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amominu.w` | `32'b11000????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amomaxu.w` | `32'b11100????????????010?????0101111` | 1 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `lr.d` | `32'b00010??00000?????011?????0101111` | 1 | 0 | 01 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoswap.d` | `32'b00001????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoadd.d` | `32'b00000????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoxor.d` | `32'b00100????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoand.d` | `32'b01100????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amoor.d` | `32'b01000????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amomin.d` | `32'b10000????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amomax.d` | `32'b10100????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amominu.d` | `32'b11000????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `amomaxu.d` | `32'b11100????????????011?????0101111` | 1 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `0` |
| `flh` | `32'b?????????????????001?????0000111` | 0 | 0 | 00 | 01 | 1 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `flw` | `32'b?????????????????010?????0000111` | 0 | 0 | 00 | 10 | 1 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `fld` | `32'b?????????????????011?????0000111` | 0 | 0 | 00 | 11 | 1 | 0 | 0 | 1 | `4'b1` | `op[31:20]` |
| `c.fld` | `32'b????????????????001???????????00` | 0 | 0 | 00 | 11 | 1 | 0 | 0 | 1 | `4'b1` | `{4'b0,op[6:5],op[12:10],3'b0}` |
| `c.lw` | `32'b????????????????010???????????00` | 0 | 1 | 00 | 10 | 0 | 0 | 0 | 1 | `4'b1` | `{5'b0,op[5],op[12:10],op[6],2'b0}` |
| `c.ld` | `32'b????????????????011???????????00` | 0 | 0 | 00 | 11 | 0 | 0 | 0 | 1 | `4'b1` | `{4'b0,op[6:5],op[12:10],3'b0}` |
| `c.fldsp` | `32'b????????????????001???????????10` | 0 | 0 | 00 | 11 | 1 | 0 | 0 | 0 | `4'b1` | `{3'b0,op[4:2],op[12],op[6:5],3'b0}` |
| `c.lwsp` | `32'b????????????????010???????????10` | 0 | 1 | 00 | 10 | 0 | 0 | 0 | 0 | `4'b1` | `{4'b0,op[3:2],op[12],op[6:4],2'b0}` |
| `c.ldsp` | `32'b????????????????011???????????10` | 0 | 0 | 00 | 11 | 0 | 0 | 0 | 0 | `4'b1` | `{3'b0,op[4:2],op[12],op[6:5],3'b0}` |
| `lrb` | `32'b00000????????????100?????0001011` | 0 | 1 | 00 | 00 | 0 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `lrh` | `32'b00100????????????100?????0001011` | 0 | 1 | 00 | 01 | 0 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `lrw` | `32'b01000????????????100?????0001011` | 0 | 1 | 00 | 10 | 0 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `lrd` | `32'b01100????????????100?????0001011` | 0 | 0 | 00 | 11 | 0 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `lrbu` | `32'b10000????????????100?????0001011` | 0 | 0 | 00 | 00 | 0 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `lrhu` | `32'b10100????????????100?????0001011` | 0 | 0 | 00 | 01 | 0 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `lrwu` | `32'b11000????????????100?????0001011` | 0 | 0 | 00 | 10 | 0 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `lurb` | `32'b00010????????????100?????0001011` | 0 | 1 | 00 | 00 | 0 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `lurh` | `32'b00110????????????100?????0001011` | 0 | 1 | 00 | 01 | 0 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `lurw` | `32'b01010????????????100?????0001011` | 0 | 1 | 00 | 10 | 0 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `lurd` | `32'b01110????????????100?????0001011` | 0 | 0 | 00 | 11 | 0 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `lurbu` | `32'b10010????????????100?????0001011` | 0 | 0 | 00 | 00 | 0 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `lurhu` | `32'b10110????????????100?????0001011` | 0 | 0 | 00 | 01 | 0 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `lurwu` | `32'b11010????????????100?????0001011` | 0 | 0 | 00 | 10 | 0 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `flrw` | `32'b01000????????????110?????0001011` | 0 | 1 | 00 | 10 | 1 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `flrd` | `32'b01100????????????110?????0001011` | 0 | 0 | 00 | 11 | 1 | 1 | 0 | 1 | `ldr_shift` | `0` |
| `flurw` | `32'b01010????????????110?????0001011` | 0 | 1 | 00 | 10 | 1 | 1 | 1 | 1 | `ldr_shift` | `0` |
| `flurd` | `32'b01110????????????110?????0001011` | 0 | 0 | 00 | 11 | 1 | 1 | 1 | 1 | `ldr_shift` | `0` |
| default | — | `x` | `x` | `xx` | `xx` | `x` | `x` | `x` | `x` | `4'bx` | `12'bx` |

Note: `amoor.w` has `sign_extend=1` in RTL (all other .w 1, all .d 0); table records exact RTL, including this asymmetry.

## 5. Pipe 4 — `ct_idu_rf_pipe4_decd.v` (LSIQ pipe 4 / LSU store/atomic/cache/fence path)

### 5.1 Output field semantics

| Port | Width | Meaning / encoding |
|---|---:|---|
| `pipe4_decd_opcode` | 32 | raw/synthetic store/AMO/cache/fence opcode (`ct_idu_rf_pipe4_decd.v:29,111`). |
| `pipe4_decd_dst_preg` | 7 in | Physical destination tag metadata from LSIQ; used only in SC cases to populate `icc/inst_mode/fence_mode` (`:31,134-155,280-315`; input wiring `ct_idu_rf_dp.v:3204`). |
| `pipe4_decd_atomic` | 1 | `1` for SC.W/SC.D and all AMO .W/.D store-half cases; `0` otherwise (`:273-377`). |
| `pipe4_decd_st` | 1 | `1` for all normal stores, float stores, compressed stores, indexed stores, SC, and AMO store-half; `0` for fence/cache/sync (`:184-1457`). LSU `lsu_mmu_st_inst1=st` and `st_ag_statomic_inst=inst_vld&&atomic` use this (`ct_lsu_st_ag.v:852-857,1056`). |
| `pipe4_decd_inst_type` | 2 | `00` = normal store / AMO store-half; `01` = SC (atomic) or fence/fence.i/icache-class (icc non-atomic); `10` = dcache-class; `11` = l2cache-class. Derived LSU classes: `st_inst=!icc&&!atomic&&!sync&&type==00`, `stamo=atomic&&type==00`, `tlbi=icc_inst&&type==00`, `dcache=icc_inst&&type==10`, `icache=icc&&!atomic&&type==01`, `l2cache=icc&&!atomic&&type==11` (`ct_lsu_st_ag.v:817-855`). |
| `pipe4_decd_inst_size` | 2 | `BYTE=00`, `HALF=01`, `WORD=10`, `DWORD=11` (`:101-104`). For ordinary/AMO/SC stores it is access size; for cache/icache/l2cache ops it is a **sub-operation selector** (see table). |
| `pipe4_decd_fence_mode` | 4 | For FENCE: `4'b1111` if any of `op[27],op[25],op[23],op[21]` is 1, else `4'b1100` (`fence_mode_sel` at `:132-138`); for custom `sync*` = `4'b1111`; for SC = `pipe4_decd_dst_preg[3:0]`; all other cases `4'b0000` (`:273-315,842-1457`). In LSU it is stored in store-queue `fence_mode` (`ct_lsu_st_ag.v:677`; `ct_lsu_sq_entry.v`). |
| `pipe4_decd_icc` | 1 | `1` for fence.i, sfence.vma, all dcache/icache/l2cache custom ops; `0` for fence, normal stores, AMO, sync; for SC = `pipe4_decd_dst_preg[6]`. LSU uses `!atomic&&!sync_fence&&icc` to identify cache/TLB maintenance `icc_inst` (`ct_lsu_st_ag.v:819-849`). |
| `pipe4_decd_inst_flush` | 1 | `1` only for `sync.i` and `sync.is`; `0` for all other cases (`:1416-1457`). |
| `pipe4_decd_inst_mode` | 2 | For `sfence.vma`, mapping from rs1/rs2 zero-ness (`:141-155`): `00` both zero, `01` rs1 zero only, `10` rs2 zero only, `11` both nonzero. For dcache/icache/l2cache custom ops it is operation mode/subclass per rows below; otherwise `00`. |
| `pipe4_decd_inst_share` | 1 | Share/broadcast attribute: for FENCE `!cp0_lsu_fencerw_broad_dis`; fence.i `!cp0_lsu_fencei_broad_dis`; sfence.vma `!cp0_lsu_tlb_broad_dis`; set for `dcache.ipa/cpa/cipa`, `icache.ialls/ipa`, `sync.s`, `sync.is`; 0 otherwise (table below; `:842-1457`). LSU combines into `st_ag_dc_page_share` (`ct_lsu_st_ag.v:1380-1382`). |
| `pipe4_decd_mmu_req` | 1 | Request store-side MMU translation: `1` for ordinary/float/compressed/indexed stores, SC, and VA-addressed dcache/icache ops; `0` for AMO store-half (load side translated in pipe 3), FENCE/fence.i/sfence, PA/uncache/line-invalidate cache ops, L2 ops, sync (`:184-1457`; LSU `lsu_mmu_va1_vld=st_ag_mmu_req&&inst_vld` at `ct_lsu_st_ag.v:1054-1056`). |
| `pipe4_decd_inst_fls` | 1 | `1` for floating/vector store forms `fsh/fsw/fsd/c.fsd/c.fsdsp/fsrw/fsrd/fsurw/fsurd`; `0` otherwise (`:378-445,753-841`). LSU forwards `st_ag_inst_fls` (`ct_lsu_st_ag.v:693`). |
| `pipe4_decd_inst_str` | 1 | `1` for indexed store forms `srb..surd` and `fsrw/fsrd/fsurw/fsurd`; `0` otherwise (`:577-841`). LSU uses `src1` dynamic offset instead of sign-extended immediate (`ct_lsu_st_ag.v:738-747`). |
| `pipe4_decd_lsfifo` | 1 | `1` for ordinary/float/compressed non-stack stores and indexed stores; `0` for AMO/SC, compressed stack (`c.fsdsp/c.swsp/c.sdsp`), fence/cache/sync ops (`:184-1457`). |
| `pipe4_decd_off_0_extend` | 1 | `1` only for indexed `sur*`/`fsur*` forms; in LSU dynamic-offset handling zeros upper offset bits instead of taking `src1[63:32]` (`:665-754,797-841`; `ct_lsu_st_ag.v:738-747`). |
| `pipe4_decd_offset` | 12 | Store immediate: `{op[31:25],op[11:7]}` for ordinary/float stores; explicit compressed formulas for c.sw/c.sd/c.fsd/c.*sp; `0` for atomics, indexed stores, cache/fence/sync (`:184-1457`). |
| `pipe4_decd_offset_plus` | 13 | `{offset[11],offset[11:0]} + 13'h10` (`:1485-1486`); same sign-extended-plus-16 second-half offset convention as pipe 3. |
| `pipe4_decd_shift` | 4 | One-hot offset left-shift selector: ordinary stores/cache/fence `4'b0001`; indexed `sr*/sur*/fsr*/fsur*` uses `str_shift[3:0]` selected by `op[26:25]` (`:108-125,577-841`); LSU shifts offset per one-hot bit (`ct_lsu_st_ag.v:794-797,725`). |
| `pipe4_decd_sync_fence` | 1 | `1` for standard FENCE (`0001111` funct3=000) and all custom `sync*` opcodes; `0` for fence.i/sfence.vma, caches, AMO/SC, ordinary stores (`:842-1457`). LSU routes sync/fence separately from `st_inst`, masks address for all/PA operations (`ct_lsu_st_ag.v:819-855,1108-1121`). |
| internal `pipe4_decd_inst_vls` | — | assigned `0` in every case; not an output port (`:70,180-1457`). |

### 5.2 Pipe 4 base coverage — 32-bit stores / atomics / float / compressed / indexed

All rows below have `atomic`/`st` as listed, `inst_flush=0`, `inst_share=0`, and `sync_fence=0`; `icc`, `inst_mode`, and `fence_mode` are `0`/`00`/`4'b0000` for every row **except `sc.w`/`sc.d`**, whose `icc/mode/fence` come from `pipe4_decd_dst_preg` as noted below. `inst_str` and `off_0_extend` are shown per row. Source: `ct_idu_rf_pipe4_decd.v:181-841`. Patterns are full 32-bit `decd_op[31:0]`.

| Mnemonic | 32-bit casez pattern | atom | st | fls | str | typ | sz | mmu | o0 | lsf | offset | shift |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---|---|
| `sb` | `32'b?????????????????000?????0100011` | 0 | 1 | 0 | 0 | 00 | 00 | 1 | 0 | 1 | `{op[31:25],op[11:7]}` | `4'b1` |
| `sh` | `32'b?????????????????001?????0100011` | 0 | 1 | 0 | 0 | 00 | 01 | 1 | 0 | 1 | `{op[31:25],op[11:7]}` | `4'b1` |
| `sw` | `32'b?????????????????010?????0100011` | 0 | 1 | 0 | 0 | 00 | 10 | 1 | 0 | 1 | `{op[31:25],op[11:7]}` | `4'b1` |
| `sd` | `32'b?????????????????011?????0100011` | 0 | 1 | 0 | 0 | 00 | 11 | 1 | 0 | 1 | `{op[31:25],op[11:7]}` | `4'b1` |
| `sc.w` | `32'b00011????????????010?????0101111` | 1 | 1 | 0 | 0 | 01 | 10 | 1 | 0 | 0 | `0` | `4'b1` |
| `amoswap.w` | `32'b00001????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoadd.w` | `32'b00000????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoxor.w` | `32'b00100????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoand.w` | `32'b01100????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoor.w` | `32'b01000????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amomin.w` | `32'b10000????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amomax.w` | `32'b10100????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amominu.w` | `32'b11000????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `amomaxu.w` | `32'b11100????????????010?????0101111` | 1 | 1 | 0 | 0 | 00 | 10 | 0 | 0 | 0 | `0` | `4'b1` |
| `sc.d` | `32'b00011????????????011?????0101111` | 1 | 1 | 0 | 0 | 01 | 11 | 1 | 0 | 0 | `0` | `4'b1` |
| `amoswap.d` | `32'b00001????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoadd.d` | `32'b00000????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoxor.d` | `32'b00100????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoand.d` | `32'b01100????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amoor.d` | `32'b01000????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amomin.d` | `32'b10000????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amomax.d` | `32'b10100????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amominu.d` | `32'b11000????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `amomaxu.d` | `32'b11100????????????011?????0101111` | 1 | 1 | 0 | 0 | 00 | 11 | 0 | 0 | 0 | `0` | `4'b1` |
| `fsh` | `32'b?????????????????001?????0100111` | 0 | 1 | 1 | 0 | 00 | 01 | 1 | 0 | 1 | `{op[31:25],op[11:7]}` | `4'b1` |
| `fsw` | `32'b?????????????????010?????0100111` | 0 | 1 | 1 | 0 | 00 | 10 | 1 | 0 | 1 | `{op[31:25],op[11:7]}` | `4'b1` |
| `fsd` | `32'b?????????????????011?????0100111` | 0 | 1 | 1 | 0 | 00 | 11 | 1 | 0 | 1 | `{op[31:25],op[11:7]}` | `4'b1` |
| `c.fsd` | `32'b????????????????101???????????00` | 0 | 1 | 1 | 0 | 00 | 11 | 1 | 0 | 1 | `{4'b0,op[6:5],op[12:10],3'b0}` | `4'b1` |
| `c.sw` | `32'b????????????????110???????????00` | 0 | 1 | 0 | 0 | 00 | 10 | 1 | 0 | 1 | `{5'b0,op[5],op[12:10],op[6],2'b0}` | `4'b1` |
| `c.sd` | `32'b????????????????111???????????00` | 0 | 1 | 0 | 0 | 00 | 11 | 1 | 0 | 1 | `{4'b0,op[6:5],op[12:10],3'b0}` | `4'b1` |
| `c.fsdsp` | `32'b????????????????101???????????10` | 0 | 1 | 1 | 0 | 00 | 11 | 1 | 0 | 0 | `{3'b0,op[9:7],op[12:10],3'b0}` | `4'b1` |
| `c.swsp` | `32'b????????????????110???????????10` | 0 | 1 | 0 | 0 | 00 | 10 | 1 | 0 | 0 | `{4'b0,op[8:7],op[12:9],2'b0}` | `4'b1` |
| `c.sdsp` | `32'b????????????????111???????????10` | 0 | 1 | 0 | 0 | 00 | 11 | 1 | 0 | 0 | `{3'b0,op[9:7],op[12:10],3'b0}` | `4'b1` |
| `srb` | `32'b00000????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 00 | 1 | 0 | 1 | `0` | `str_shift` |
| `srh` | `32'b00100????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 01 | 1 | 0 | 1 | `0` | `str_shift` |
| `srw` | `32'b01000????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 10 | 1 | 0 | 1 | `0` | `str_shift` |
| `srd` | `32'b01100????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 11 | 1 | 0 | 1 | `0` | `str_shift` |
| `surb` | `32'b00010????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 00 | 1 | 1 | 1 | `0` | `str_shift` |
| `surh` | `32'b00110????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 01 | 1 | 1 | 1 | `0` | `str_shift` |
| `surw` | `32'b01010????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 10 | 1 | 1 | 1 | `0` | `str_shift` |
| `surd` | `32'b01110????????????101?????0001011` | 0 | 1 | 0 | 1 | 00 | 11 | 1 | 1 | 1 | `0` | `str_shift` |
| `fsrw` | `32'b01000????????????111?????0001011` | 0 | 1 | 1 | 1 | 00 | 10 | 1 | 0 | 1 | `0` | `str_shift` |
| `fsrd` | `32'b01100????????????111?????0001011` | 0 | 1 | 1 | 1 | 00 | 11 | 1 | 0 | 1 | `0` | `str_shift` |
| `fsurw` | `32'b01010????????????111?????0001011` | 0 | 1 | 1 | 1 | 00 | 10 | 1 | 1 | 1 | `0` | `str_shift` |
| `fsurd` | `32'b01110????????????111?????0001011` | 0 | 1 | 1 | 1 | 00 | 11 | 1 | 1 | 1 | `0` | `str_shift` |

**Special note for `sc.w/sc.d`:** in source lines `273-323`, `icc = pipe4_decd_dst_preg[6]`, `inst_mode[1:0] = pipe4_decd_dst_preg[5:4]`, `fence_mode[3:0] = pipe4_decd_dst_preg[3:0]`. This is not a constant; see §8 ambiguity.

### 5.3 Pipe 4 special coverage — fence, sfence, cache ops, sync

Source: `ct_idu_rf_pipe4_decd.v:842-1457`. Unless noted, these rows have `atomic=0`, `st=0`, `inst_fls=0`, `inst_str=0`, `off_0_extend=0`, `lsfifo=0`, `offset=0`, `shift=4'b0001`, `mmu_req=0`; columns show actual varying fields. `fence` uses `fence_mode_sel` from §5.1; `sfence.vma` uses `sfence_inst_mode` from rs1/rs2 zero-ness; all other rows `fence_mode=0`, `inst_mode as listed`.

| Mnemonic | 32-bit casez pattern | typ | sz | mode | fence | icc | share | flush | mmu | sync |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `fence` | `32'b?????????????????000?????0001111` | 01 | 00 | 00 | `fence_mode_sel` | 0 | `!cp0_lsu_fencerw_broad_dis` | 0 | 0 | 1 |
| `fence.i` | `32'b?????????????????001?????0001111` | 01 | 00 | 00 | 0 | 1 | `!cp0_lsu_fencei_broad_dis` | 0 | 0 | 0 |
| `sfence.vma` | `32'b0001001??????????000000001110011` | 00 | 00 | `sfence_inst_mode` | 0 | 1 | `!cp0_lsu_tlb_broad_dis` | 0 | 0 | 0 |
| `dcache.iall` | `32'b00000000001000000000000000001011` | 10 | 10 | 00 | 0 | 1 | 0 | 0 | 0 | 0 |
| `dcache.call` | `32'b00000000000100000000000000001011` | 10 | 01 | 00 | 0 | 1 | 0 | 0 | 0 | 0 |
| `dcache.ciall` | `32'b00000000001100000000000000001011` | 10 | 11 | 00 | 0 | 1 | 0 | 0 | 0 | 0 |
| `dcache.isw` | `32'b000000100010?????000000000001011` | 10 | 10 | 10 | 0 | 1 | 0 | 0 | 0 | 0 |
| `dcache.csw` | `32'b000000100001?????000000000001011` | 10 | 01 | 10 | 0 | 1 | 0 | 0 | 0 | 0 |
| `dcache.cisw` | `32'b000000100011?????000000000001011` | 10 | 11 | 10 | 0 | 1 | 0 | 0 | 0 | 0 |
| `dcache.iva` | `32'b000000100110?????000000000001011` | 10 | 10 | 01 | 0 | 1 | 0 | 0 | 1 | 0 |
| `dcache.cva` | `32'b000000100101?????000000000001011` | 10 | 01 | 01 | 0 | 1 | 0 | 0 | 1 | 0 |
| `dcache.civa` | `32'b000000100111?????000000000001011` | 10 | 11 | 01 | 0 | 1 | 0 | 0 | 1 | 0 |
| `dcache.cval1` | `32'b000000100100?????000000000001011` | 10 | 00 | 01 | 0 | 1 | 0 | 0 | 1 | 0 |
| `dcache.ipa` | `32'b000000101010?????000000000001011` | 10 | 10 | 11 | 0 | 1 | 1 | 0 | 0 | 0 |
| `dcache.cpa` | `32'b000000101001?????000000000001011` | 10 | 01 | 11 | 0 | 1 | 1 | 0 | 0 | 0 |
| `dcache.cpal1` | `32'b000000101000?????000000000001011` | 10 | 00 | 11 | 0 | 1 | 0 | 0 | 0 | 0 |
| `dcache.cipa` | `32'b000000101011?????000000000001011` | 10 | 11 | 11 | 0 | 1 | 1 | 0 | 0 | 0 |
| `icache.iall` | `32'b00000001000000000000000000001011` | 01 | 00 | 00 | 0 | 1 | 0 | 0 | 0 | 0 |
| `icache.ialls` | `32'b00000001000100000000000000001011` | 01 | 00 | 00 | 0 | 1 | 1 | 0 | 0 | 0 |
| `icache.iva` | `32'b000000110000?????000000000001011` | 01 | 00 | 01 | 0 | 1 | 0 | 0 | 1 | 0 |
| `icache.ipa` | `32'b000000111000?????000000000001011` | 01 | 00 | 11 | 0 | 1 | 1 | 0 | 0 | 0 |
| `l2cache.iall` | `32'b00000001011000000000000000001011` | 11 | 10 | 00 | 0 | 1 | 0 | 0 | 0 | 0 |
| `l2cache.call` | `32'b00000001010100000000000000001011` | 11 | 01 | 00 | 0 | 1 | 0 | 0 | 0 | 0 |
| `l2cache.ciall` | `32'b00000001011100000000000000001011` | 11 | 11 | 00 | 0 | 1 | 0 | 0 | 0 | 0 |
| `sync` | `32'b00000001100000000000000000001011` | 00 | 00 | 00 | `4'b1111` | 0 | 0 | 0 | 0 | 1 |
| `sync.s` | `32'b00000001100100000000000000001011` | 00 | 00 | 00 | `4'b1111` | 0 | 1 | 0 | 0 | 1 |
| `sync.i` | `32'b00000001101000000000000000001011` | 00 | 00 | 00 | `4'b1111` | 0 | 0 | 1 | 0 | 1 |
| `sync.is` | `32'b00000001101100000000000000001011` | 00 | 00 | 00 | `4'b1111` | 0 | 1 | 1 | 0 | 1 |
| default | — | `xx` | `xx` | `xx` | `4'bx` | `x` | `x` | `x` | `x` | `x` |

Default also returns `x` for `atomic`, `sync_fence`, `st`, `inst_type`, `inst_size`, `inst_mode`, `fence_mode`, `inst_fls`, `inst_lsfifo`, `offset`, `shift`, `inst_str`, `off_0_extend` (`ct_idu_rf_pipe4_decd.v:1459-1482`).

## 6. Pipe 6 / 7 — brief out-of-scope summary

`ct_idu_rf_pipe6_decd.v` and `ct_idu_rf_pipe7_decd.v` are near-duplicate VFPU decoders (pipe 6 = VIQ0/VFPU0, pipe 7 = VIQ1/VFPU1). They take:
- `pipe6/7_decd_opcode[31:0]`
- `pipe6/7_decd_vsew[1:0]` (the ID predecode VSEW metadata, not recomputed from opcode in the decoder)

They emit (`ct_idu_rf_pipe6_decd.v:17-39`; `ct_idu_rf_pipe7_decd.v:17-39`):
- `eu_sel[11:0]` — VFPU execution-unit/engine select (FPU vs vector sub-unit variants; decoded from opcode funct classes);
- `func[19:0]` — FP/vector sub-function/opcode-class;
- `imm0[2:0]` = `opcode[14:12]` (funct3); `vimm[4:0]` = `opcode[19:15]` (rs1/funct field);
- `inst_type[5:0]`, `oper_size[2:0]`, `ready_stage[2:0]` — instruction class, operand width/SEW class, pipeline ready delay.

Core decode is on full 32-bit opcode plus `vsew`: scalar FP opcode class uses `decd_fpu_func/eu_sel/ready_stage` (`ct_idu_rf_pipe6_decd.v:470-495`), RVV/vector classes use `decd_vec_inst`, `decd_vec_opi/opm`, `decd_vec_eu_sel*`, `decd_vec_func*`, `decd_vec_ready_stage*` and `decd_sew` (`:495-1971`; pipe 7 same at `:477-2036`). Vector moves `vmv.vx`/`vmv.s.x` are not decoded in pipe 6/7; they are in pipe 0/1 as ALU `MISC_MV` cases. Pipe 6/7 have no exception input and are driven only after IR/IS routing.

## 7. Cross-pipe facts

### 7.1 Instructions that appear in multiple pipes

1. **Base ALU / compressed ALU / custom ALU ops are duplicated in pipe 0 and pipe 1.** Both decoders independently implement the 16-bit `c.addi4spn/c.addi/c.addiw/c.li/c.addi16sp/c.lui/c.srli/c.srai/c.andi/c.sub/c.xor/c.or/c.and/c.subw/c.addw/c.slli/c.mv/c.add` tables and the 32-bit ALU/logic/shift/custom table (`ct_idu_rf_pipe0_decd.v:221-725`, `ct_idu_rf_pipe1_decd.v:223-665`). The same opcode (e.g. `add`, `slli`, `ext`, `addsl`, `ff1`, `mveqz`, `c.lui`) can be routed to either AIQ0 or AIQ1 and decoded in either pipe; dispatch decides which queue receives it, not the decoder.
2. **Pipe 0-only vs pipe 1-only classes:** pipe 0 handles AUIPC/pseudo-AUIPC, DIV/REM, SPECIAL (ECALL/EBREAK/VSETVLI/VSETVL), CP0 (SRET/WFI/MRET/CSR*) and `expt_vld`; pipe 1 handles all MULT/custom multiply ops and has no SPECIAL/CP0/DIV/vset rows (`ct_idu_rf_pipe1_decd.v:516-540,611-640` vs `ct_idu_rf_pipe0_decd.v:337-346,527-620,712-720`). Thus `mul*` cannot be serviced by pipe 0; `div/rem` cannot be serviced by pipe 1.
3. **JAL/JALR/C.JALR link+jump split spans pipe 0 and pipe 2.** ID `ct_idu_id_split_short` type 0 emits piece-0 pseudo-opcode `7'b0011111` with `IR_INST_TYPE=SPECIAL` (`ct_idu_id_split_short.v:313-326`) → pipe 0 SPECIAL pseudo-AUIPC; piece-1 is `IR_INST_TYPE=BJU` with original JAL/JALR or compressed C.JALR low bits (`:341-350`) → pipe 2. `c.jr` (rd=x0) is not split and goes directly to pipe 2's 16-bit c.jr case (`ct_idu_rf_pipe2_decd.v:128-131`). C.JALR piece-1 remains a compressed-form opcode (low2=10) and is decoded by pipe 2's c.jalr row, not by a 32-bit table (`:130-131`).
4. **AMO / LR / SC split spans pipe 3 and pipe 4 (plus ALU pipe 0/1 for AMO read-modify-write).** ID long splitter type 0 emits `amo_lr`/`amo_amoload` as `IR_INST_TYPE=LSU` (`ct_idu_id_split_long.v:1260-1329`) → pipe 3 (LR or AMO load-half); emits `amo_amostore` as `LSU_P5` (`:1337-1351`) and `amo_sc` as `LSU_P5` (`:1280-1300`) → pipe 4 (AMO store-half/SC); emits `amo_amoalu` as `ALU` (`:1404-1425`) → pipe 0/1. `lr.w/d` is pipe 3-only (`inst_type=01, atomic=1`), `sc.w/d` is pipe 4-only (`inst_type=01, atomic=1`), while AMO `inst_type=00, atomic=1` appears on both halves (load side pipe 3, store side pipe 4). Synthetic FENCE pieces from ID fence expander are LSU/LSU_P5 and are decoded by pipe 4's fence/sfence/sync rows.
5. **C910 indexed loads vs stores:** all `lrb/lrh/lrw/lrd/.../flurd` live in pipe 3, all `srb/srh/srw/srd/surb/.../fsurd` in pipe 4; no single indexed instruction is decoded in both. ID `ct_idu_id_split_short` types 2/3 may also rewrite these into ALU + ordinary load/store when `cp0_idu_cskyee` is active (`ct_idu_id_decd_special.v:100-135`; `ct_idu_id_split_short.v:355-618`), in which case the rewritten pieces land on pipe 0/1 (address ALU) and pipe 3/4 (normal load/store).
6. **Compressed memory/float ops are split by side:** `c.lw/c.ld/c.fld/c.*sp` pipe 3 only; `c.sw/c.sd/c.fsd/c.*sp` pipe 4 only (`ct_idu_rf_pipe3_decd.v:332-420`; `ct_idu_rf_pipe4_decd.v:445-575`). `c.ebreak` is a pipe 0 SPECIAL case but pipe 1 treats the same bits as `c.add` (`ct_idu_rf_pipe0_decd.v:304-310`; `ct_idu_rf_pipe1_decd.v:306-310`).
7. **CSR/SRET/MRET/WFI are decoded twice at different stages.** ID `ct_idu_id_fence` classifies them as `fence_type[1]` and rewrites them into a single SPECIAL FENCE-path word (`ct_idu_id_decd_special.v:201-220`; `ct_idu_id_fence.v:375-405`); pipe 0 also contains native CP0 decode rows for the same raw opcodes (`ct_idu_rf_pipe0_decd.v:573-620`). Same final opcode bits, so if routed to pipe 0, pipe 0 decodes them as CP0; fence module only adds the ID preemption/ordering handling.

### 7.2 What never reaches RF decoders / what is assumed upstream

- Decoders never see an instruction before ID/IR legality and class selection; pipe 1-4 have no illegal-detection or exception handling ports. Pipe 3/4 default to `x`, pipe 1/2 default to zero control; malformed input is not a supported path.
- Pipe 3/4 assume instructions have already been routed to load vs store side by IS queue selection (`IS_LOAD` vs `IS_STORE` created in IR/IS). Pipe 3 never decodes a store opcode case and pipe 4 never decodes a load opcode case; an AMO macro must therefore be split upstream into load/store pieces before reaching RF.
- Pipe 4 assumes `pipe4_decd_dst_preg` is a valid allocated physical destination tag; only SC uses its bits as metadata; ordinary store cases ignore it.
- Pipe 2 assumes branch/jump pieces have correct offset-format selecting low residual bits; `src1_imm` is intentionally zero because BJU reads `offset` and `src0`. Pcall/rts/pcfifo come from IR flags (`ct_idu_ir_decd.v:445-466`), not from pipe 2.
- Split/pseudo opcodes can be non-standard: pseudo-AUIPC `7'b0011111`, synthetic AMO FENCE `0ff0000f`, `addsl`/`ext` T-HEAD custom low opcode `0001011`, compressed `c.jalr` BJU piece retaining compressed low bits. All RF decoders rely on the splitter/special module having placed the matching bit pattern and valid/class flags upstream.

## 8. Consolidated operations, non-one-hot homes, and ambiguities

### 8.1 (a) Distinct ALU-ish operations across pipes 0/1 and their `sel` values

Both pipes use the same 21-bit constants (`ct_idu_rf_pipe0_decd.v:141-171`; `ct_idu_rf_pipe1_decd.v:168-198`). Consolidated table:

| Operation | `sel` hex | Pipe 0 | Pipe 1 | Encoding class |
|---|---:|---|---|---|
| `ADDER_ADD` | `21'h000001` | yes | yes | one-hot bit0 |
| `ADDER_ADDW` | `21'h000002` | yes | yes | one-hot bit1 |
| `ADDER_SUB` | `21'h000004` | yes | yes | one-hot bit2 |
| `ADDER_SUBW` | `21'h000008` | yes | yes | one-hot bit3 |
| `ADDER_SLT` | `21'h000010` | yes | yes | one-hot bit4 |
| `SHIFTER_SL` | `21'h000020` | yes | yes | one-hot bit5 |
| `SHIFTER_SR` | `21'h000040` | yes | yes | one-hot bit6 |
| `SHIFTER_SLW` | `21'h000080` | yes | yes | one-hot bit7 |
| `SHIFTER_SRW` | `21'h000100` | yes | yes | one-hot bit8 |
| `SHIFTER_EXT` | `21'h000200` | yes | yes | one-hot bit9 |
| `LOGIC_AND` | `21'h000400` | yes | yes | one-hot bit10 |
| `LOGIC_OR` | `21'h000800` | yes | yes | one-hot bit11 |
| `LOGIC_XOR` | `21'h001000` | yes | yes | one-hot bit12 |
| `LOGIC_LUI` | `21'h002000` | yes | yes | one-hot bit13 |
| `LOGIC_CLI` | `21'h004000` | yes | yes | one-hot bit14 |
| `MISC_MV` | `21'h008000` | yes | yes | one-hot bit15 |
| `MISC_TSTNBZ` | `21'h010000` | yes | yes | one-hot bit16 |
| `MISC_TST` | `21'h020000` | yes | yes | one-hot bit17 |
| `MISC_FF1` | `21'h040000` | yes | yes | one-hot bit18 |
| `MISC_REV` | `21'h080000` | yes | yes | one-hot bit19 |
| `MISC_REVW` | `21'h100000` | yes | yes | one-hot bit20 |
| `ADDER_MAX` | `21'h000001` (same code as ADD; long-ALU mode) | yes | yes | long-ALU exact-value mode |
| `ADDER_MAXW` | `21'h000002` (same code as ADDW; long mode) | yes | yes | long-ALU exact-value mode |
| `ADDER_MIN` | `21'h000004` (same code as SUB; long mode) | yes | yes | long-ALU exact-value mode |
| `ADDER_MINW` | `21'h000008` (same code as SUBW; long mode) | yes | yes | long-ALU exact-value mode |
| `ADDER_ADDSL` | `21'h000020` (same code as SHIFTER_SL; long mode) | yes | yes | long-ALU exact-value mode |
| `MULT` cases (11) | `eu_sel=2'b10`, `sel=NON_ALU` | no | yes | `mult_func[7:0]` table §2.3 |
| DIV/REM cases (8) | `eu_sel=4'b0010`, `sel=NON_ALU` | yes | no | `func[4:0]` table §1.2 |
| SPECIAL (7) | `eu_sel=4'b0100`, `sel=NON_ALU` | yes | no | `SPECIAL_*` func table |
| CP0 (9) | `eu_sel=4'b1000`, `sel=NON_ALU` | yes | no | CP0 func table |

Distinct `sel[20:0]` code values: **21** (all standard one-hot values); these cover **26** operation meanings because five values double as long-ALU `MAX/MAXW/MIN/MINW/ADDSL`. Plus 11 MULT, 8 DIV, 7 SPECIAL, 9 CP0 semantic functions carried in `func`/`mult_func`.

### 8.2 (b) Operations with no clean one-hot home

- **Long-ALU `ADDER_MAX/MAXW/MIN/MINW/ADDSL`** all reuse bit values already used by `ADDER_ADD/ADDW/SUB/SUBW/SHIFTER_SL`; distinction is only `alu_short=0` + whole-21-bit exact compare in ALU. No unique one-hot `sel` bit.
- **`fmv.h.x/fmv.w.x/fmv.d.x`** have `eu_sel=ALU`, `sel=NON_ALU`; they are encoded only by `func` values `10000/00001/00010` and forwarded through ALU MTVR path (`ct_iu_alu.v:1048-1066`), not by `sel`.
- **`vsetvli/vsetvl`** have `eu_sel=SPECIAL`, `sel=NON_ALU`, and only `func=00110/00111`.
- **`vset/SPECIAL` modes** likewise exist only in `func`; `ADDR`/`DIV` `func` encodings are compact multi-field codes, not one-hot.
- **`DIV/REM` variants** use `sel=NON_ALU`; all 8 operations are encoded in `func[3:0]` (`sign`, `word`, `div`, `rem`).
- **`MULT` variants** use `sel=NON_ALU`; all operation plus signedness/addend behavior lives in 8-bit `mult_func`.
- **`ff0` vs `ff1`** both use `sel=MISC_FF1`; distinguish only via `func[0]`.
- **`mveqz` vs `mvnez`** both use `sel=MISC_MV`; distinguish only via `func[1:0]` (and effectively by ALU condition polarity).
- **`ext` vs `extu`** both use `sel=SHIFTER_EXT`; `func[2]` selects signed/unsigned.
- **`srl` vs `sra` vs `srri`/`sraw`** share `SHIFTER_SR/SRW`; `func[4]` rotate, `func[1]` arithmetic, `func[2]` word marker.
- **`c.ebreak`** is not a unique ALU operation in pipe 1 (same as c.add); only pipe 0 has a SPECIAL home.
- **Pipe 2 branch conditions** are a bitmap in `func[5:0]`, not one-hot `sel`; branch/jump kind is bits6/7.
- **Pipe 4 cache/fence sub-operations** are encoded jointly by `icc + inst_type + inst_size + inst_mode + inst_share + fence_mode + sync_fence`, not a single one-hot op selector.

### 8.3 (c) Ambiguities not resolvable from RTL alone

1. **SC metadata from physical `dst_preg`:** `sc.w/sc.d` set `icc=pipe4_decd_dst_preg[6]`, `inst_mode[1:0] = pipe4_decd_dst_preg[5:4]`, and `fence_mode=pipe4_decd_dst_preg[3:0]` (`ct_idu_rf_pipe4_decd.v:280-285,331-337`). `pipe4_decd_dst_preg` is wired from `LSIQ_DST_PREG[6:0]` (`ct_idu_rf_dp.v:3204`), which is the physical destination allocation tag for SC's rd in the active pipeline; no ID/IR splitter assigns metadata values there. This looks either like overloaded/incorrect metadata or stale generated RTL; exact intended semantics cannot be determined from these files.
2. **`mveqz` / `mvnez` condition polarity:** names suggest `mveqz` selects src2 when src1==0 and `mvnez` when src1!=0; RTL `misc_mv_sel` has `(func==2'b10)&&!src1_eq_0` for mveqz and `(func==2'b11)&&src1_eq_0` for mvnez (`ct_iu_alu.v:715-718`), i.e. appears inverted relative to names (or src0/src2 naming is swapped). This is a functional naming ambiguity worth validating against ISA tests.
3. **`addsl`/`ext` ISA definitions:** decoder bitfield formulas are clear (`decd_op[31:26] - op[25:20]` for ext width; `op[26:25]` for addsl shift), but no instruction manual is in RTL; “width-1”/“left-shift-by-imm” is inferred from `ct_iu_alu.v` mask/shift logic (`:449-465,518-563,672-685`). Confirm T-HEAD mnemonic semantics externally if needed.
4. **`flrw` / `flurw` `sign_extend=1`:** pipe 3 sets `sign_extend=1` for `flrw`/`flurw` but `0` for `flrd`/`flurd` and all ordinary `flh/flw/fld` (`ct_idu_rf_pipe3_decd.v:286-316,632-689`). Likely because LSIQ uses the bit for word-width load result extension even for FP? Cannot be resolved without LSU/FPU manual; recorded exactly as RTL.
5. **`amoor.w` sign_extend:** `amoor.w` in pipe 3 has `sign_extend=1` while all `.w` AMOs have 1 and `.d` AMOs 0; likely intentional uniform word setting but row generation asymmetry is unresolved; recorded as-is.
6. **`pipe0_decd_imm` for `srri/srriw`:** formula resolves via `op[13]=0` to `op[26:25]`, but ALU shifter uses `src1[5:0]` for shift amount and does not consume `pipe0_decd_imm` in `SHIFTER_SR/SRW`; whether `srri` immediate uses `src1` field or should use this aux `imm` cannot be determined solely from decoder (decoder output `imm` is wired to ALU port and ASL only uses it for ADDSL/EXT).
7. **Fence/cache mode meanings:** `fence_mode_sel` (`4'b1111` vs `4'b1100`), `inst_mode` encodings for dcache/icache/sfence (`00/01/10/11`), and `inst_share` polarity (`!cp0_lsu_*_broad_dis`) are named only in comments; LSU consumer classification (`ct_lsu_st_ag.v:817-855`) defines which operation groups they select but not the architectural mnemonic semantics (ASID/VA/PA/cache-maintenance levels). Treat the table bit values as ground truth; semantic labels beyond grouping are inferred.
8. **`pipe4_decd_dst_preg` port name:** the port is named `dst_preg` but for SC its bits appear to carry command attributes; if a future unified decoder supplies only a true preg tag, SC's `icc/mode/fence` fields become arbitrary. This is the same unresolved issue as #1.
9. **`vsetvli/vsetvl`, `vmv.vx/vmv.s.x`, `fmv.*.x`:** all have `sel=NON_ALU` or `MISC_MV` and encode operations in `func`/separate `IS_VSET*`/`IS_MTVR` paths; exact split between ALU result bus and VFPU sideband cannot be reconstructed from RF decoder alone (`ct_iu_alu.v:1048-1066`, `ct_iu_special.v:226-232`).
10. **Invalid/default behavior is asymmetric:** pipe 0 32-bit default yields SPECIAL_NOP/NON_ALU, pipe 0 16-bit default yields zero `eu_sel`/func/NON_ALU; pipe 1/2 defaults zero; pipe 3/4 defaults all `x`. No decoder defines an architectural illegal instruction except the upstream ID stage; exact expected handling for a malformed RF input is unspecified by RTL and relies on upstream legality/routing.

### 8.4 (a/b/c quick recap key

- **Total distinct ALU-ish `sel` codes:** 21 one-hot codes (hex `0x000001` through `0x100000`, skipping no positions) + 5 aliased long-ALU interpretations (`0x1,0x2,0x4,0x8,0x20`) = 26 operation meanings over 21 values; separate `mult_func` (11 multiply ops), `func` DIV (8), SPECIAL (7), CP0 (9).
- **No clean one-hot home:** min/max/maxw/minw/addsl long-mode aliases; fmv/mtv; vsetvli/vsetvl; div/rem (in func); all mult operations (in mult_func); ff0/ff1 (same sel); mveqz/mvnez (same sel); ext/extu (same sel); shift variants (func bits); pipe2 branch conditions (bitmap); pipe4 cache/fence subops (field combination).
- **Main unresolved items:** SC dst_preg metadata use, mveqz/mvnez polarity, flrw/flurw sign_extend, addsl/ext external ISA names, fence/cache mode names, asymmetric invalid defaults, exact fallback for `pipe0_decd_imm` on srri.
