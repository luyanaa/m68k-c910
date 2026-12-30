# `ct_idu_uop_rv64` Adapter Ports & Role Encoding (Stage 1)

> Lane A1 deliverable, 2026-12-29. Contract: `doc/arch/pass1-contract.md` §2.
> Ground truth: `doc/arch/recon/rf-pipe-decoder-semantics.md`,
> `C910_RTL_FACTORY/gen_rtl/idu/rtl/{ct_idu_id_decd.v,ct_idu_id_decd_special.v,
> ct_idu_id_split_long.v,ct_idu_id_split_short.v,ct_idu_id_dp.v,ct_idu_ir_dp.v}`.

## 1. Module port table

```
module ct_idu_uop_rv64 (
  input  [31:0] slot_opcode,
  input         slot_length,      // IR_LENGTH: 1 = 4-byte, 0 = 2-byte compressed
  input  [9:0]  slot_inst_type,   // IR_INST_TYPE one-hot, TYPE_WIDTH=10
  input         slot_split,       // IR_SPLIT (more pieces follow)
  input  [3:0]  slot_role,        // split/AMO role disambiguation (see §3)
  input  [1:0]  cp0_idu_fs,
  input  [2:0]  cp0_idu_frm,
  input         cp0_idu_vill,
  input         cp0_idu_cskyee,
  output [161:0] luop,            // uisa_defs.v layout, pure combinational
  output [3:0]  cf_kind,
  output [5:0]  exc_class,
  output        exc_vld,
  output        privileged,
  output        serial_before,
  output        serial_after,
  output [4:0]  inst_len
);
```

All ports are per-pass-through combinational. No clock, no state, no latches.

## 2. Evidence for each input signal in the legacy ID stage

The "post-split slot view" is the 4-slot IR word `ir_inst0..3_data[177:0]`
produced after the split/fence/exception mux and registered at the ID→IR
boundary.

| Adapter port | Width | Legacy source / definition | Evidence (file:line) |
|---|---:|---|---|
| `slot_opcode` | 32 | IR word bits `[IR_OPCODE : IR_OPCODE-31]`, `IR_OPCODE = 31` | `ct_idu_ir_dp.v:1139` (param), `:1330-1333` (registered slot word), `ct_idu_id_dp.v:955-998` (IR packing), `:1584-1763` (post-split per-slot mux) |
| `slot_length` | 1 | IR word bit `IR_LENGTH = 118` (`1` = 32-bit/4B, `0` = 16-bit/2B) | `ct_idu_ir_dp.v:1111`, `ct_idu_id_dp.v:973`, split writers `ct_idu_id_split_long.v:1230,1272,1299,1326,1350,1422`, `ct_idu_id_split_short.v:324,350` |
| `slot_inst_type` | 10 | IR word bits `[IR_INST_TYPE : IR_INST_TYPE-9]`, `IR_INST_TYPE = 115`; one-hot encodings `TYPE_WIDTH=10`: `ALU=10'b0000000001`, `BJU=10'b0000000010`, `MULT=10'b0000000100`, `DIV=10'b0000001000`, `LSU=10'b0000010000`, `LSU_P5=10'b0000110000`, `PIPE67=10'b0001000000`, `PIPE6=10'b0010000000`, `PIPE7=10'b0100000000`, `SPECIAL=10'b1000000000` | `ct_idu_ir_dp.v:1114`, `ct_idu_id_decd.v:759-770` (parameters), `ct_idu_id_dp.v:974`, split writers `ct_idu_id_split_long.v:1228,1247,1266,1291,1317,1344,1413` |
| `slot_split` | 1 | IR word bit `IR_SPLIT = 116` (`1` = there is a following piece) | `ct_idu_ir_dp.v:1113`, `ct_idu_id_dp.v:1398-1401`, set in `ct_idu_id_split_short.v:323,406,532,562,687,1010`, `ct_idu_id_split_long.v:1229,1271,1298,1325,1349,1421` |
| `slot_role` | 4 | **Not an existing legacy field.** Synthesized from the post-split slot's `(slot_opcode, slot_inst_type, slot_length)` per the encoding in §3. No new vendor tap is required; see open issue O1. | derivation table §3; split semantics `ct_idu_id_split_long.v:1121-1161,1217-1425,1497-1587`; `ct_idu_id_split_short.v:296-353`; `ct_idu_id_decd_special.v:78-84,152-164` |
| `cp0_idu_fs` | 2 | IDU CP0 FS field input | `ct_idu_id_dp.v:86` (port), `:753` (to `id_decd`), `ct_idu_id_decd.v:72,702,731` |
| `cp0_idu_frm` | 3 | IDU CP0 FRM field input | `ct_idu_id_dp.v:85`, `:752`, `ct_idu_id_decd.v:71,728-730` |
| `cp0_idu_vill` | 1 | IDU CP0 VILL field input | `ct_idu_id_dp.v:88`, `:754`, `ct_idu_id_decd.v:73,3101` |
| `cp0_idu_cskyee` | 1 | IDU CP0 CSKY extension-enable input | `ct_idu_id_dp.v:84`, `:751`, `ct_idu_id_decd.v:70,786-791` |

Output sideband (`cf_kind`, `exc_class`, `exc_vld`, `privileged`,
`serial_before`, `serial_after`, `inst_len`) is consumed by the packer
(`ct_idu_uop_pack.v`) to populate `macro_t` per
`doc/arch/pass1-integration-design.md` §3. `luop[161:0]` uses the bitfield
macros in `core/generated/uisa_defs.v`.

## 3. `slot_role[3:0]` encoding (AMO/split role disambiguation)

### 3.1 Why a role is needed and what already disambiguates pieces

Analysis of `ct_idu_id_split_long.v` and `ct_idu_id_split_short.v`:

* **AMO long-split pieces (type 0)** (`ct_idu_id_split_long.v:1116-1161`,
  `:1217-1425`, piece mux `:1497-1587`):
  * fence pieces: synthesized opcode `32'h0ff0000f`, `IR_INST_TYPE=LSU`
    (`:1217-1251`);
  * LR piece: original LR opcode (`funct5=00010`), `IR_INST_TYPE=LSU`
    (`:1258-1275`);
  * SC piece: original SC opcode (`funct5=00011`), `IR_INST_TYPE=LSU_P5`
    (`:1282-1302`);
  * AMO load half (`amoload`): original AMO opcode (`funct5` in the 9 AMO
    operations), `IR_INST_TYPE=LSU` (`:1308-1329`);
  * AMO ALU piece (`amoalu`): **synthesized ALU opcode** via
    `amo_amoalu_inst_op[31:0]` (addi/add/xor/and/or/min/minu/max/maxu with
    word bit in op[3]), `IR_INST_TYPE=ALU` (`:1359-1425`);
  * AMO store half (`amostore`): original AMO opcode, `IR_INST_TYPE=LSU_P5`
    (`:1337-1351`).
  * Therefore `(slot_opcode, slot_inst_type)` alone uniquely separates
    fence/LR/SC/AMO-load/AMO-store. The only piece that cannot be separated
    from a genuine ALU instruction by opcode+type is `amoalu` (its synthetic
    opcode is a normal encoded ALU op, e.g. `amo_swap` → `addi x0,x0,0` with
    `src/dst` registers zeroed, `:1359-1420`).
* **JAL/JALR/C.JALR short-split (type 0)**
  (`ct_idu_id_split_short.v:296-353`; trigger
  `ct_idu_id_decd_special.v:78-84`):
  * piece-0: synthesized opcode `7'b0011111` (pseudo-AUIPC), `IR_INST_TYPE=SPECIAL`
    (`:313-326`); distinguishable by opcode alone;
  * piece-1: original 32-bit JAL/JALR or compressed C.JALR low bits, `IR_INST_TYPE=BJU`
    (`:341-350`), with `IR_DST_VLD` left `0` because the link write is carried
    by piece-0. The opcode alone is identical to an unsplit JALR/JAL (except
    that split JAL/JALR always have `rd != 0`, and all C.JALR are split), so
    a role is needed to suppress the duplicate link destination on piece-1.
* **Indexed load/store short-split (types 2/3)**
  (`ct_idu_id_split_short.v:355-618`,
  `ct_idu_id_decd_special.v:100-135`): rewritten into plain ALU
  (`0010011` addi) + ordinary load/store (`0000011`/`0100011`) pieces; no
  special role needed — the rewritten opcodes decode normally.
* **Fence expansion** (`ct_idu_id_fence.v:350-418`): emits `32'h0ff0000f`
  (fence) and trailing `32'h01b0000b` (sync pseudo); both `IR_INST_TYPE=LSU`,
  distinguishable by opcode. Note `32'h01b0000b` is emitted for every fence
  expansion, including when `cp0_idu_cskyee=0` (standard `fence`), so it is
  mapped unconditionally as the legacy pseudo-opcode of uop-spec §7.

### 3.2 Encoding

| `slot_role` | Name | Applies to | How Lane B derives it from existing ID signals |
|---:|---|---|---|
| `4'd0` | `NORMAL` | All ordinary instructions and any piece not listed below | default |
| `4'd1` | `PSEUDO_AUIPC` | JAL/JALR/C.JALR link piece-0 (`ct_idu_id_split_short.v:313-326`) | `slot_inst_type` has `SPECIAL` bit and `slot_opcode[6:0]==7'b0011111` (the adapter also recognizes this opcode even when `slot_role==0`) |
| `4'd2` | `LINK_JMP` | JAL/JALR/C.JALR piece-1 (link already written by piece-0) | `slot_inst_type` has `BJU` bit and one of: (`slot_opcode[6:0]==7'b1101111` JAL or `7'b1100111` JALR) with `slot_opcode[11:7]!=0`; or compressed C.JALR (`slot_length==0`, `slot_opcode[15:12]==4'b1001`, `slot_opcode[6:2]==5'b0`, `slot_opcode[1:0]==2'b10`, `slot_opcode[11:7]!=0`) |
| `4'd3` | `AMO_LR` | LR piece (`split_long.v:1258-1275`) | `slot_inst_type == LSU` (`10'b0000010000`, bit4 only) and `slot_opcode[6:0]==7'b0101111`, `slot_opcode[14:12]==2'b010/2'b011`, `slot_opcode[31:27]==5'b00010` |
| `4'd4` | `AMO_SC` | SC piece (`split_long.v:1282-1302`) | `slot_inst_type` has `LSU_P5` (bits 5:4) and `slot_opcode[6:0]==7'b0101111`, `slot_opcode[14:12]==2'b010/2'b011`, `slot_opcode[31:27]==5'b00011` |
| `4'd5` | `AMO_LOAD` | AMO load half (`split_long.v:1308-1329`) | `slot_inst_type == LSU` and `slot_opcode[6:0]==7'b0101111`, `funct5` in the 9 AMO encodings |
| `4'd6` | `AMO_ALU` | AMO ALU piece (`split_long.v:1359-1425`) | `slot_inst_type == ALU` and the piece is emitted as the 3rd piece of an AMO long-split macro (split FSM context); adapter decodes the synthetic ALU opcode normally and uses the role to mark the split role. Required only because the synthetic opcode aliases a real ALU op. |
| `4'd7` | `AMO_STORE` | AMO store half (`split_long.v:1337-1351`) | `slot_inst_type` has `LSU_P5` and `slot_opcode[6:0]==7'b0101111`, `funct5` in the 9 AMO encodings |
| `4'd8` | `FENCE_PIECE` | synthesized `32'h0ff0000f` / `32'h01b0000b` fence-expansion pieces | opcode match (adapter also recognizes these opcodes with `slot_role==0`) |
| `4'd9..15` | reserved | — | treated as `NORMAL` by the adapter |

**Fallback behavior**: when `slot_role == 4'd0`, the adapter still decodes
from `(slot_opcode, slot_inst_type)`: AMO load/store/LR/SC pieces are
identified by opcode+inst_type as described above. Only two cases need the
explicit role: (a) `AMO_ALU` (cannot be distinguished from a genuine ALU
opcode), (b) `LINK_JMP` (otherwise the piece's original `rd` field would
produce a second link destination write).

## 4. `luop` field conventions

Field encodings are **governed by `doc/arch/pass1-adjudication.md` §A/§B/§C**
(this section only records the adapter's implementation of that authoritative
document; golden and adapter must converge on the same table).

* `op_class` / `function_id`: per `uisa_spec.py`; compressed instructions are
  normalized to 32-bit-equivalent semantics (`c.li` / `c.mv` / `c.beqz` etc).
* `attributes[11:0]` (adjudication §A, `uisa_spec.py` comment):
  `[3:0]` BRCC cond code; `[4]` AQ (AMO/LR/SC) or CACHE_SHARE (BARRIER);
  `[5]` RL (AMO/LR/SC) or CACHE_FLUSH (BARRIER);
  `[6]` indexed-load/store `ur` OFF_ZEXT (opcode bit 28);
  `[7]` UNSUPPORTED (FP/VECTOR execution); `[8]` CACHE_MMU (BARRIER/CACHEOP);
  `[9]` CSR_IMM (imm-form CSR); `[10]` INDEXED (custom-0 indexed load/store,
  P2CX); `[11]` COMP_SP (compressed stack-pointer lsfifo=0, P2CX).
* `ext_func[15:0]`: adjudicated spellings — mul-acc family `ext_func[3:0] = 1..6`
  (B7); CACHEOP/SYNC `ext_func[10:0] = slot_opcode[25:15]` (B8); P2CX:
  LOAD/STORE_ADDR `ext_func[1:0]` = shift exponent (`4'b0001 << exp`), and
  BARRIER/SFENCE `ext_func[1:0]` = inst_mode from rs1/rs2 zero-ness. All other
  instructions emit 0.
* CSR (B1): `imm[11:0]` = csr address; immediate forms also place
  `imm[16:12]` = zero-extended `zimm` and set `attributes[9]=1`; register
  forms have `attributes[9]=0`. `src0` outputs the rs1-field register with
  `valid=1` for both forms (execution ignores it for imm form).
* FENCE (B2): `imm = (fm<<8)|(pred<<4)|succ` (`slot_opcode[31:20]`),
  `imm_kind=INLINE`, `ext_func=0`.
* SFENCE.VMA (B3 / P2CX): `src0=rs1`, `src1=rs2`, both `valid=1` (including
  x0), `ext_func[1:0] = inst_mode` (00 both zero, 01 rs1 zero, 10 rs2 zero,
  11 both nonzero).
* EXT/EXTU (B4): `imm[5:0]=op[25:20]` (lsb), `imm[11:6]=width-1`
  (`op[31:26]-op[25:20]`, zero-extended), `imm_kind=INLINE`.
* `mveqz/mvnez` (B5): `src0=rs1` (data), `src1=rs2` (condition),
  `src2=rd` (old value), `dst=rd`.
* `srri/srriw` (B6): `INT_SHIFT/ROTR` (`result_mode=W32` for `srriw`);
  `ff0` uses `INT_ALU/FF0`; no `ext_func` variant bits.
* AMO/LR/SC (B9 and §C):
  * raw stream (`slot_role=0`): AMO funct5 → `ATOMIC` with canonical ALU
    function (`amoswap→SWAP`, `amoadd→ADD`, `amoxor→XOR`, `amoand→AND`,
    `amoor→OR`, `amomin→MIN`, `amomax→MAX`, `amominu→MINU`,
    `amomaxu→MAXU`), `attributes[4]=aq`, `attributes[5]=rl`;
    raw LR → `LOAD/LD_EXCL`; raw SC → `STORE_ADDR/ST_EXCL` with store data
    in `src2` and success writeback in `dst`.
  * split-role pieces (`slot_role` 3/4/5/7): AMO_LR→`LOAD/LD_EXCL`,
    AMO_SC→`STORE_ADDR/ST_EXCL`, AMO_LOAD→`LOAD/LD_AMO` (P2CX atomic-half
    marker), AMO_STORE→`STORE_ADDR/ST_AMO` (store data in `src2`).
  * P2CX FP memory forms: flh/flw/fld, fsh/fsw/fsd, c.fld/c.fsd/c.fldsp/
    c.fsdsp and custom-0 indexed fl/fr*/ur* → `LOAD/LD_FP` or
    `STORE_ADDR/ST_FP`, width in `operand_size`, offset in `imm[11:0]`, shift
    in `ext_func[1:0]`, `attributes[10]=INDEXED`, `attributes[6]=OFF_ZEXT` (ur),
    `attributes[11]=COMP_SP` (c.*sp), `flrw/flurw` `result_mode=SEXT`, base
    rs1 in `src0`.
* Pseudo-AUIPC (B11): `INT_ALU/ADD`, `pc_src=1`, `imm=4` for 4-byte slots
  (and `imm=2` when `slot_length==0`, i.e. compressed-origin C.JALR piece),
  `imm_kind=INLINE`, `dst` = link register from opcode `rd`.
* `srriw` legality (B13): ID table pattern `10'b0001010001` (bit25 must be 0);
  encodings with bit25=1 are illegal.
* T-Head pseudo `min/minu/max/maxu` (+ word forms) (B14): raw stream is
  **illegal**; legal only when `slot_role==4'd6` (`AMO_ALU`).
* T-Head type2/type3 raw memidx (B16): raw encodings (`lbib/lbia/.../sdia`,
  `lwd/lwud/ldd/swd/sdd`) are illegal; only the post-split ordinary pieces are
  decoded. Legal indexed loads/stores accept only the `lr*/lur*` and `sr*/sur*`
  sets; P2CX: shift `op[26:25]` is carried in `ext_func[1:0]`, `imm[11:0]=0`
  (decoder offset), `attributes[10]=INDEXED`, `attributes[6]` carries the `ur`
  flag. Compressed c.*sp forms carry `attributes[11]=COMP_SP` and their
  decoder offset in `imm[11:0]`.
* T-Head `tst`: `imm = op[25:20]` (6-bit bit index), `src0=rs1`, `result_mode=ZEXT`
  (converged with golden `GOLDEN.md` §4 / adjudication §F.4; `rs2` field is
  not a register source).
* Compressed jumps `c.jr` / `c.jalr`: `imm=0`, `imm_kind=INLINE` (32-bit
  equivalent `jalr x0/x1, 0(rs1)` has an immediate field of value 0; §F.2).
* `vsetvli` / `vsetivli` / `vsetvl` (OP-V funct3=111 config encodings): remain
  legal `VECTOR/UNSUPPORTED` when `vill==1`; all other vector instructions
  are illegal under `vill==1` (§F.5).
* `operand_size` / `result_mode`: per `uisa_spec.py` and adjudication §B10
  (`W32` for RV64 word ops and `.w` AMO/LR/SC; `SEXT`/`ZEXT` for signed/unsigned
  loads and EXT/EXTU; `NONE` default; `B32`/`B64`/`B8`/`B16` by access width).
* `imm` / `imm_kind`: canonical per contract §2.2 and adjudication; `INLINE`
  whenever an immediate field exists, `NONE` with `imm=0` otherwise.
* `pc_src=1` for AUIPC, pseudo-AUIPC, and all direct/indirect branch/jump
  instructions (including compressed and split jump pieces).
* `first=1`, `last=~slot_split` are default grouping hints; the packer owns
  cross-cycle `first/group_seq/macro_ref` (`pass1-integration-design.md` §3).
* x0 rule (B10): source fields with `idx==0` keep `valid=1`; destination
  `rd==0` yields `dst.valid=0`; compressed `c.beqz/c.bnez` explicit `src1=x0`.

## 5. Legality / decode-context gating (mirrors ID)

| Region | Gating | Evidence |
|---|---|---|
| Base RV64I/M/A/C | encoding tables from RF semantics §1-§5 and ID tables | `ct_idu_id_decd.v:664-748,990-1669` |
| T-Head custom integer (opcode `0001011`, funct3≠0) | `cp0_idu_cskyee==1` (`decd_sel[4]`) + perf patterns | `ct_idu_id_decd.v:791-794,2449-2750` |
| T-Head cache/sync (`0001011`, funct3=000) | `cp0_idu_cskyee==1` (`decd_sel[3]`) + cache patterns | `ct_idu_id_decd.v:786-789,2331-2435` |
| FP (OP-FP, FMA, FP load/store, compressed FP, custom indexed FP) | `cp0_idu_fs != 0`, static/dynamic rounding rules, pattern match | `ct_idu_id_decd.v:684-737,1687-2314`; `ct_idu_id_decd_special.v:88-95,201-212` |
| Vector (OP-V, vector loads/stores) | `cp0_idu_vill == 0` | `ct_idu_id_decd.v:3101-3140` (vector table disabled in this config: `:2839,794`; contract §2.1 mandates VECTOR/UNSUPPORTED classification) |
| SYSTEM (ecall/ebreak/mret/sret/wfi/sfence/csr) | exact encodings, `rd==0` for sfence; `hfence` illegal (no `cp0_yy_hyper` input) | `ct_idu_id_decd.v:635-663` |
| compressed legality (c.addi4spn imm0, c.addiw rd0, c.lui/c.addi16sp imm0, c.lwsp/c.ldsp rd0, c.jr rs1=0) | unconditional | `ct_idu_id_decd.v:664-674` |
| `lr.w/lr.d` rs2!=0, `tstnbz/rev/ff0/ff1` rs2!=0, `revw` rs2!=0 | unconditional | `ct_idu_id_decd.v:648-659` |

## 6. Open issues

* **O1 (slot_role has no legacy field).** `slot_role[3:0]` is a synthetic
  role; no single legacy signal carries it. Proposal (adopted here): Lane B
  synthesizes it combinationally from `(slot_opcode, slot_inst_type,
  slot_length)` per §3.2, or alternatively taps the split type/FSM piece
  index. No vendor signal addition is strictly required.
* **O2 (per-slot register operands are not adapter inputs).** Contract §2.1
  gives the adapter only `opcode/length/inst_type/split/role/ctx`, but
  `AMO_ALU`'s rewritten opcode zeroes all register fields
  (`ct_idu_id_split_long.v:1359-1420`) while the legacy IR carries the real
  `src0/src1` registers (`:1414-1420`, `ct_idu_ir_dp.v:992-997`,
  `ct_idu_id_dp.v:982-997`). Minimal proposal: either add
  `slot_src0_reg/src1_reg/dst_reg` (+valid) ports sourced from the IR word,
  or have the packer overlay the legacy IR operand fields onto the adapter's
  `luop`. Current adapter derives operands from the opcode bitfields; for
  `AMO_ALU` this yields zeroed fields. Documented, not invented.
* **O3 (`AMO_ALU` aliases real ALU opcode).** `amoalu` (e.g. `amo_swap` →
  `addi x0,x0,0`) is indistinguishable from a genuine ALU instruction by
  opcode/type; requires `slot_role=4'd6` (derived from split FSM context).
  With `slot_role=0` it decodes as the equivalent plain ALU operation.
* **O4 (link-split destination duplication).** The legacy piece-1
  jump has `IR_DST_VLD=0` because piece-0 pseudo-AUIPC writes the link
  (`ct_idu_id_split_short.v:310-350`). Because the adapter has no
  `dst_vld` input, suppressing the duplicate destination requires
  `slot_role=4'd2` (`LINK_JMP`). With `slot_role=0` the adapter decodes the
  original opcode normally (including `rd`).
* **O5 (RESOLVED per adjudication B13) — `srriw` ID/RF discrepancy.** ID table
  pattern `ct_idu_id_decd.v:2464` is `10'b0001010001` (bit25 fixed 0, vendor
  trap-effective); RF decoder `ct_idu_rf_pipe0_decd.v:647` wildcarded bit25.
  Adjudication B13 chose the ID-table behavior; adapter now requires bit25=0
  and marks bit25=1 encodings illegal. RF wildcard difference is recorded as
  a legacy quirk (whitelist class c).
* **O6 (RESOLVED per adjudication B14) — T-Head pseudo min/max.** ID 32-bit
  table (`ct_idu_id_decd.v:1170-1669`) has no entries for the T-Head pseudo
  `min/minu/max/maxu/minw/minuw/maxw/maxuw` encodings (evidence of absence:
  the 32-bit casez table ends at `ct_idu_id_decd.v:1669` with no min/max
  rows), matching vendor trap behavior. Adjudication B14 makes raw stream
  encodings illegal; adapter accepts them only with `slot_role=4'd6`
  (`AMO_ALU` synthetic-context piece).
* **O7 (pseudo sync `32'h01b0000b` vs `cskyee`).** This opcode is both a
  raw cskyee-gated `sync.is` and the synthetic trailer emitted for *all*
  fence expansions (`ct_idu_id_fence.v:350-373`) even when `cskyee=0`.
  Adapter maps it unconditionally to `BARRIER/DRAIN` per uop-spec §7; other
  custom cache/sync opcodes remain cskyee-gated.
* **O8 (vector legality granularity).** In this C910 RTL `x_vec_inst=0` and
  `decd_sel[5]=0` (`ct_idu_id_decd.v:2839,794`), so the vector decoder is
  not reachable from ID legality. Per contract §2.1 the adapter classifies
  legal vector opcode classes (`1010111`, and vector load/store opcodes
  `0000111`/`0100111` with funct3 `000/101/110/111`) as
  `VECTOR + UNSUPPORTED` whenever `cp0_idu_vill==0`, and illegal when
  `vill==1`; sub-encoding validation is intentionally not performed (Pass 1
  does not verify FP/vector semantics).
