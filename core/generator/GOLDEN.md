# RV64 Golden Decode Model (lane A2)

File: `core/generator/golden_rv64.py`.  Pure stdlib Python 3, independent of RTL
implementation.  Enum values are imported from `uisa_spec.py`; no enum numbers
are hard-coded.

## 1. Interface

```python
decode(opcode32: int, length4: bool, ctx: dict = None, role: int = 0,
       overlay: dict = None) -> dict
```

- `length4=True` -> 4-byte instruction; `opcode32` is the 32-bit word.
- `length4=False` -> 2-byte compressed instruction; only `opcode32 & 0xffff`
  is used (high 16 bits are don't-care), result carries `inst_len=2`.
- `ctx` keys: `fs` (0..3), `frm` (0..7), `vill` (bool), `cskyee` (bool).
- `role`: `slot_role[3:0]` encoding, authoritative per
  `doc/arch/pass1-adjudication.md` §C and `core/rtl/ADAPTER-PORTS.md` §3.2:
  `0=NORMAL, 1=PSEUDO_AUIPC, 2=LINK_JMP, 3=AMO_LR, 4=AMO_SC, 5=AMO_LOAD,
  6=AMO_ALU, 7=AMO_STORE, 8=FENCE_PIECE`.  Default 0.
- `overlay`: optional Pass 1 legacy-IR operand overlay dict (keys like
  `src2_idx`, `dst_vld`); raw 6-bit register indices are normalized per G.2
  (idx==32 -> TEMP_INT, idx=0).  Default `None`; used by packer-overlay
  simulation/selftest without changing opcode decoding.
- Output keys are exactly `uisa_spec.LUOP_LAYOUT` field names plus macro
  sidebands `cf_kind`, `exc_class`, `exc_vld`, `privileged`, `serial_before`,
  `serial_after`, `inst_len`.
- Structural `group_seq/macro_ref/first/last` are neutral `0/0/1/1`.
- No split expansion: the model decodes one post-split slot.  RVC is
  normalized to its 32-bit equivalent semantics with `inst_len=2`.

CLI:

```
python3 core/generator/golden_rv64.py [--selftest] [--fs N] [--frm N] [--vill] [--cskyee] [--role N] [FILE]
```

Each input line: `[c_]<hex> [key=value ...]` (whitespace/comma separated;
`#`/`//` comments allowed), stdin if `FILE` omitted.  Supported overrides:
`fs=`, `frm=`, `vill=`, `cskyee=`, `len=2`/`len=4`, `role=`.  One JSON object
per input line with all decoded fields.  `--selftest` runs 205 embedded
directed cases.

## 2. Coverage checklist

Legend: Y = implemented and exercised by selftest; N = intentionally not
implemented (see note).

### RV64I base

| Family | Status | Notes |
|---|---|---|
| LUI, AUIPC | Y | AUIPC = INT_ALU/ADD + pc_src=1; imm already shifted by 12 |
| JAL, JALR | Y | JAL: JMP/CALL; JALR: RET (rd=0, rs1=x1/x5), JMPR, CALLR; all pc_src=1 |
| BEQ/BNE/BLT/BGE/BLTU/BGEU | Y | funct3 slots 010/011 illegal |
| LB/LH/LW/LD/LBU/LHU/LWU | Y | funct3=111 illegal |
| SB/SH/SW/SD | Y | funct3 100..111 illegal |
| ADDI/SLTI/SLTIU/XORI/ORI/ANDI | Y | |
| SLLI/SRLI/SRAI | Y | RV64 6-bit shamt, zero-extended; funct6 checked |
| ADDIW/SLLIW/SRLIW/SRAIW | Y | funct7/shamt[5] rules enforced; B32/W32 |
| ADD/SUB/SLL/SLT/SLTU/XOR/SRL/SRA/OR/AND | Y | |
| ADDW/SUBW/SLLW/SRLW/SRAW | Y | B32/W32 |
| FENCE, FENCE.I | Y | FENCE ordering in imm per adjudication B2 |
| ECALL, EBREAK, SRET, MRET, WFI | Y | reserved rs1/rd nonzero -> illegal |
| SFENCE.VMA | Y | src0=rs1, src1=rs2 as-decoded; no ext_func (B3) |
| CSRRW/RS/RC + WI/SI/CI | Y | imm[11:0]=csr, imm[16:12]=zimm; attributes[9]=CSR_IMM (B1); all forms privileged=1, serial_before=after=1 (F.1) |

### RV64M

| Family | Status | Notes |
|---|---|---|
| MUL/MULH/MULHSU/MULHU/MULW | Y | INT_MUL |
| DIV/DIVU/REM/REMU/DIVW/DIVUW/REMW/REMUW | Y | INT_DIV |

### RV64A

| Family | Status | Notes |
|---|---|---|
| LR.W/LR.D | Y | LOAD/LD_EXCL; lr requires rs2=0 else illegal; word result SEXT |
| SC.W/SC.D | Y | STORE_ADDR/ST_EXCL; success writeback in dst, store data in src2 |
| AMOSWAP/ADD/XOR/AND/OR/MIN/MAX/MINU/MAXU .W/.D | Y | raw role=0: ATOMIC, function SWAP/ADD/... (B9) |
| split roles AMO_LR/SC/LOAD/STORE/ALU | Y | per adjudication §C (role 3/4/5/6/7) |
| aq/rl variants | Y | attributes[4]=aq, attributes[5]=rl |

### RV64C (16-bit; normalized to 32-bit equivalents, `inst_len=2`)

| Forms | Status | Notes |
|---|---|---|
| C.ADDI4SPN, C.FLD, C.LW, C.LD, C.FSD, C.SW, C.SD | Y | q0; funct3=100 illegal |
| C.NOP/C.ADDI, C.ADDIW (RV64), C.LI, C.ADDI16SP/C.LUI | Y | q1; see HINT/reserved table §3 |
| C.SRLI/C.SRAI/C.ANDI, C.SUB/XOR/OR/AND, C.SUBW/ADDW | Y | q1 funct3=100; Zcb slots illegal |
| C.J, C.BEQZ, C.BNEZ | Y | offset decode per RVC; pc_src=1 |
| C.SLLI | Y | RV64 6-bit shamt; rd=x0/shamt=0 HINT |
| C.FLDSP, C.LWSP, C.LDSP, C.JR/C.MV/C.JALR/C.ADD/C.EBREAK | Y | rd=0 reservations enforced |
| C.FSDSP, C.SWSP, C.SDSP | Y | |
| C.JAL | N (on RV64) | RV32-only. On RV64 the q1 funct3=001 slot is C.ADDIW; rd=0 is reserved/illegal. Never decoded as a jump. |

### T-Head custom (opcode `0x0B`, gated by `ctx.cskyee`)

All of these are illegal when `cskyee=False` (matches ID `decd_sel[3]/[4]`
gating; legacy RF decoders decode them unconditionally).  Exception: the
synthetic fence-expander trailer `32'h01b0000b` is a legacy pseudo-opcode and
is recognized unconditionally (ADAPTER-PORTS §3.1, adjudication §C).

| Family | Status | Notes |
|---|---|---|
| ADDSL | Y | INT_ALU/ADDSL; imm=op[26:25] zero-ext |
| SRRI, SRRIW | Y | INT_SHIFT/ROTR (B6); srriw result_mode=W32 |
| TSTNBZ, REV, REVW, FF0, FF1, TST | Y | FF0 uses FN.FF0 (B6); TST result_mode=ZEXT |
| EXT, EXTU | Y | BITFIELD/EXT/EXTU; imm[5:0]=lsb, imm[11:6]=width-1 (B4) |
| MVEQZ, MVNEZ | Y | src0=rs1, src1=rs2(cond), src2=rd(old), dst=rd (B5 adopted) |
| MULA/MULS/MULAW/MULSW/MULAH/MULSH | Y | INT_MUL/MUL or MULW + ext_func 1..6 (B7) |
| Indexed loads LRB..LRWU, LURB..LURWU | Y | LOAD/LD; imm=2-bit shift; attributes[6]=ur low-32 index |
| Indexed stores SRB..SRD, SURB..SURD | Y | STORE_ADDR/ST; src0=base rs1, src1=offset rs2, src2=data(rd field) |
| Indexed FP loads/stores FLRW/FLRD/FLURW/FLURD/FSRW/FSRD/FSURW/FSURD | Y | classified FP (fs gate) |
| DCACHE/ICACHE/L2CACHE ops | Y | BARRIER/CACHEOP; ext_func[10:0]=opcode[25:15] raw (B8); attr share/flush/mmu |
| SYNC/SYNC.S/SYNC.I/SYNC.IS | Y | BARRIER/DRAIN; ext_func[10:0]=opcode[25:15] raw |
| type2 memidx (LBIB/LBIA/.../SDIA) | N | adjudication B16: raw illegal; always split upstream |
| type3 dual-reg (LWD/LWUD/LDD/SWD/SDD) | N | adjudication B16: raw illegal; split_short rewrites |

### System/barrier extras

| Family | Status | Notes |
|---|---|---|
| Pseudo-AUIPC `7'b0011111` | Y | recognized by opcode at role=0 too; INT_ALU/ADD, pc_src=1, imm=4 (4-byte) or 2 (compressed C.JALR piece), dst=rd (B11) |
| Synthetic FENCE `0x0ff0000f` | Y | naturally decodes as FENCE (fm=0,pred=F,succ=F) |
| Synthetic sync `0x01b0000b` | Y | DRAIN, recognized regardless of cskyee/role (PSEUDO/FENCE_PIECE) |
| AMO split roles | Y | role 3/4/5/6/7 per adjudication §C; raw role=0 uses B9 representation |
| HFENCE.VVMA / HFENCE.GVMA | N | ctx lacks hypervisor flag; treated illegal |

### FP / vector (legality only; execution semantics UNSUPPORTED)

| Family | Status | Notes |
|---|---|---|
| Scalar FP arithmetic (OP-FP 0x53, FMA 0x43/47/4B/4F) | Y | legal iff `fs!=0`, encoding valid, rm legal (rm 5/6 illegal; rm 7 illegal if frm in 5..7). Legal -> op_class FP, function_id=0, ext_func=0, attributes[7]=1, other fields zero; **fmv.h.x / fmv.w.x / fmv.d.x additionally carry operand_size B16/B32/B64** (canonical width distinction, Pass 2b). |
| Scalar FP memory (FP loads/stores 0x07/0x27 funct3=1..3, C.FLD/C.FSD/C.FLDSP/C.FSDSP, custom-0 indexed fl/fr*/ur* f3=6/7) | Y | legal iff `fs!=0`, encoding valid. **Pass 2c P2CX**: legal -> op_class LOAD / STORE_ADDR with function_id LD_FP / ST_FP (0x92/0xA2), operand_size B16/B32/B64, imm[11:0]=decoder offset, ext_func[1:0]=shift exponent, attrs[10]=INDEXED, attrs[6]=OFF_ZEXT, attrs[11]=COMP_SP for c.*sp; `flrw/flurw` carry `result_mode=SEXT` (legacy sign_extend quirk); base rs1 emitted as src0. |
| Vector OP-V (0x57), vector loads/stores (0x07/0x27 funct3=0,5,6,7) | Y | legal iff `vill=0` (vset* config encodings exempt). Legal -> op_class VECTOR, ext_func=0, attributes[7]=1; vsetvli/vsetivli/vsetvl emit function_id VSETVLI/VSETIVLI/VSETVL (`0xE0/0xE1/0xE2`), vmv.v.x/vmv.s.x emit VMV_V_X/VMV_S_X (`0xE3/0xE4`), all other vector ops keep function_id=0 (Pass 2b canonical extension). |
| Vector vendor-ID snapshot | note | Contract-deviation per adjudication B15: vendor `ct_idu_id_decd.v` hardwires `x_vec_inst=0`; golden keeps vill gating per contract. |

## 3. HINT vs reserved/illegal decisions (RVC, per RISC-V spec)

Authoritative per adjudication B12 (golden table retained as the reference).

HINTs are **legal** and decoded via their 32-bit expansion (so `dst_vld=0`
when the expansion discards into x0, and `src*_vld=1, idx=0` for explicit x0
sources per the x0 rule):

| HINT | Condition |
|---|---|
| C.NOP | rd=0, imm!=0 (C.ADDI x0, x0, nzimm) |
| C.ADDI | rd=0 any imm, or rd!=0 imm=0 |
| C.ADDIW | imm=0 with rd!=0 |
| C.LI | rd=0 |
| C.LUI | rd=0, imm!=0 |
| C.MV | rd=0, rs2!=0 |
| C.ADD | rd=0, rs2!=0 (NTL encodings rs2=x2..x5 are treated as plain HINTs; NTL not modeled) |
| C.SLLI | rd=0 or shamt=0 ("designated for custom use" treated as nop-like HINT) |
| C.SRLI, C.SRAI | shamt=0 |

Reserved -> ILLEGAL (`exc_class=ILLEGAL`, `exc_vld=1`):

| Encoding | Condition |
|---|---|
| C.ADDI4SPN | imm=0 |
| C.LUI / C.ADDI16SP | imm=0 (for either rd; rd=2 selects C.ADDI16SP) |
| C.ADDIW | rd=0 (also the RV32 C.JAL slot; never C.JAL on RV64) |
| C.LWSP, C.LDSP | rd=0 |
| C.JR | rs1=0 |
| q0 funct3=100 | reserved |
| q1 funct3=100, bit12=1, bits6:5=10/11 | reserved (Zcb `c.mul`/extended encodings not in RV64C scope) |
| low2=11 with length=2 | malformed compressed slot (except recognized pseudo opcode 7'b0011111) |

Notes:
- C.FLD/C.FSD/C.FLDSP/C.FSDSP are *not* reserved by register index: f0 is a
  valid FP register.  Legality is `fs!=0`.
- C.JAL is RV32-only.  On RV64 the 16-bit pattern `funct3=001, q=01` decodes
  as C.ADDIW for rd!=0; rd=0 is illegal/reserved.
- C.MV canonicalizes to `INT_ALU/MOV` with operands `src0=x0, src1=rs2`
  (operand normalization is the same as the former `add rd,x0,rs2` expansion;
  only function_id distinguishes it from real ADD); C.ADD expands to
  `add rd, rd, rs2`; C.JR to
  `jalr x0,0(rs1)`; C.JALR to `jalr x1,0(rs1)`; C.BEQZ/BNEZ to `beq/bne
  rs1', x0, offset`; C.LI canonicalizes to `INT_ALU/LI` with
  `src0=x0, imm` (distinct from `addi rd,x0,imm`, which stays ADD).
- Explicit x0 sources stay valid (`idx=0, valid=1`), e.g. C.NOP/C.LI/C.BEQZ
  canonical expansions; legacy ID vld bits differ on these (see §5).

## 4. Adopted encoding conventions

Field/encoding conventions are now governed by
`doc/arch/pass1-adjudication.md` (and the updated `uisa_spec.py` comments).
GOLDEN.md does not maintain a second, independent copy where adjudication
already rules.  Summary of the adopted items:

- **Attributes (`attributes[11:0]`)**: `[3:0]` BRCC cond code; `[4]`
  aq/cache_share; `[5]` rl/cache_flush; `[6]` indexed `ur` low-32 zext;
  `[7]` UNSUPPORTED (FP/VECTOR execution); `[8]` cache_mmu; `[9]` CSR_IMM;
  `[10]` INDEXED (P2CX indexed load/store); `[11]` COMP_SP (P2CX compressed
  stack-pointer lsfifo=0).  (Adjudication A, B1, B12; P2CX 2c-A; matches
  uisa_spec.py ATTR_BITS.)
- **CSR**: `imm[11:0]=csr`, `imm[16:12]=zimm` zero-extended, upper bits 0;
  immediate form marks `attributes[9]=1` and emits `src0_vld=0` (adjudication
  G.1: rs1 field is zimm, not a register read; the field value is still
  emitted in `src0_idx` as non-valid metadata, class INT); register form
  `attributes[9]=0`, `src0_vld=1`, `imm[16:12]=0`.  (B1 + G.1)
- **FENCE**: `imm=(fm<<8)|(pred<<4)|succ`, `imm_kind=INLINE`, `ext_func=0`.
  (B2)
- **SFENCE.VMA**: `src0=rs1`, `src1=rs2` as-decoded valid=1 (x0 included);
  P2CX: `ext_func[1:0]` = inst_mode from rs1/rs2 zero-ness
  (00 both zero, 01 rs1 zero, 10 rs2 zero, 11 both nonzero).  (B3 / P2CX)
- **EXT/EXTU**: `imm[5:0]=lsb(op[25:20])`, `imm[11:6]=width-1`
  (`(op[31:26]-op[25:20]) & 0x3f`), `imm_kind=INLINE`.  (B4)
- **MVEQZ/MVNEZ**: `src0=rs1(data)`, `src1=rs2(condition)`, `src2=rd(old)`,
  `dst=rd`.  (B5)
- **SRRI/SRRIW**: `INT_SHIFT/ROTR`; srriw `result_mode=W32`.  FF0 uses
  `INT_ALU/FF0`.  (B6)
- **T-Head mul-acc**: `INT_MUL/MUL` (mula/muls) or `INT_MUL/MULW`
  (mulaw/mulsw/mulah/mulsh) + `ext_func[3:0]=1..6`; `src2=rd(old)`.  (B7)
- **CACHEOP/DRAIN**: `ext_func[10:0]=opcode[25:15]` raw; attributes carry
  share/flush/mmu per `CACHE_TABLE`; no stateful mode repacking.  (B8)
- **Raw AMO (role=0)**: `op_class=ATOMIC`, `function_id` =
  SWAP/ADD/XOR/AND/OR/MIN/MAX/MINU/MAXU, `attributes[4/5]=aq/rl`; raw LR ->
  `LOAD/LD_EXCL`, raw SC -> `STORE_ADDR/ST_EXCL` with store data in `src2`
  and success flag writeback in `dst`.  (B9)
- **pc_src**: 1 for AUIPC, pseudo-AUIPC, all direct/indirect branch/jump
  instructions (including compressed and split pieces).  (B10)
- **Pseudo-AUIPC**: INT_ALU/ADD, pc_src=1, imm=4 (4-byte) or 2 (2-byte
  compressed C.JALR piece), imm_kind=INLINE, dst=opcode rd field; recognized
  by opcode even at role=0.  (B11)  AUIPC vs pseudo-AUIPC remains
  derivable: both are INT_ALU/ADD + pc_src=1, but AUIPC's already-shifted
  U-type immediate always has `imm[11:0]==0`, while pseudo-AUIPC has
  `imm==2` or `imm==4`.
- **Canonical form distinctness (Pass 2b canonical extension)**: semantically
  distinct single-uop forms must not collapse into a 32-bit ISA equivalent.
  Allocations in `uisa_spec.py`:
  - `c.mv` -> INT_ALU/`MOV` (`0x07`), operands unchanged (`src0=x0`,
    `src1=rs2`); `add rd,x0,rs2` remains `ADD`.
  - `c.li` -> INT_ALU/`LI` (`0x16`), sign-extended immediate; `addi rd,x0,imm`
    remains `ADD`.
  - `fmv.h.x` / `fmv.w.x` / `fmv.d.x` -> FP `operand_size=B16/B32/B64`
    respectively (function_id/ext_func/attributes unchanged; other FP/VECTOR
    forms keep the B8 zero-default).
  - VECTOR `function_id` sub-namespace `0xE0-0xE4`: `VSETVLI` (`0xE0`),
    `VSETIVLI` (`0xE1`), `VSETVL` (`0xE2`), `VMV_V_X` (`0xE3`),
    `VMV_S_X` (`0xE4`); generic vector ops remain function_id=0.
  - `c.ebreak` vs `c.add` verified distinct: SYSTEM/`EBREAK` (exc_class=EBREAK)
    vs INT_ALU/`ADD`.
- **srriw legality**: bit25 must be 0 (ID-table behavior); bit25=1 illegal
  unless matching another legal encoding.  (B13)
- **T-Head pseudo min/max** (MIN/MINU/MAX/MAXU incl. word forms): illegal in
  the raw stream (`role != AMO_ALU`); legal only for role `AMO_ALU` (synthetic
  amoalu opcode); decoded as-is from opcode fields.  (B14)
- **AMO_ALU synthetic opcode**: decoded normally as an ALU instruction;
  registers are decoded as-is (synthetic opcode zeroes them; recorded Pass 1
  lossy limitation O2 / B18).
- **Slot roles** (adjudication §C): 0=NORMAL, 1=PSEUDO_AUIPC, 2=LINK_JMP
  (normal decode but `dst_vld=0`), 3=AMO_LR -> LOAD/LD_EXCL, 4=AMO_SC ->
  STORE_ADDR/ST_EXCL (dst=success flag, store data src2), 5=AMO_LOAD ->
  LOAD/LD, 6=AMO_ALU (marker only; decode opcode as-is), 7=AMO_STORE ->
  STORE_ADDR/ST (store data src2), 8=FENCE_PIECE (opcode-recognized).
- **Canonical immediates** (contract §2.2 + adjudication): I/S/B/J sign-ext to
  64 then low 32; U-type shifted by 12 at decode; shift shamt zero-extended;
  CSR and EXT packed as above; FENCE ordering in imm; no-immediate ->
  `imm=0, imm_kind=NONE`.
- **x0 rule**: explicit x0 source keeps `valid=1, idx=0`; destination
  `valid = write_intent AND rd != 0`; compressed expansions canonicalize
  legacy vld quirks (e.g. C.BEQZ src1=x0 valid=1).
- **TEMP_INT rule (adjudication G.2)**: any operand register field with raw
  6-bit index **idx==32** (RV has no x32) normalizes uniformly to
  `reg_class=REG_CLASS["TEMP_INT"], idx=0` across `src0/src1/src2/dst/
  pred_src/pred_dst`, preserving the valid bit.  Raw idx 0..31 remain
  `REG_CLASS["INT"]`; idx 33..63 remain reserved (kept as INT/raw idx).
  A raw dst idx=32 keeps write-intent validity (`dst_vld=1` if intent, since
  it is a real temp register, not x0).  Golden applies this in `_src`/`_dst`
  and in the public `normalize_operand_fields()` helper; `decode()` also
  accepts an optional `overlay=` dict (legacy-IR operand overlay fields, e.g.
  `{"src2_idx": 32, "src2_vld": 1}`) and normalizes overlaid indices the same
  way.  FP/vector temp indices (freg32/vreg32) are outside Pass 1 FP semantics
  and remain a registered known gap.
- **Result/operand widths** (ADAPTER-PORTS §4, kept consistent): `W32` for
  RV64 word ALU/MUL/DIV/shift and `revw`; `SEXT` for signed byte/half/word
  loads, `ext`, and AMO/LR word; `ZEXT` for unsigned loads, `extu`, `tst`;
  `NONE` otherwise; `B8/B16/B32/B64` by access/operand width.
- **Macro sidebands**: cf_kind COND_BR for branches; JMP/CALL for JAL/C.J;
  RET/INDIRECT_BR/INDIRECT_CALL for JALR/C.JR/C.JALR; TRAP for ECALL/EBREAK;
  ERET for MRET/SRET; privilege=1 for MRET/SRET/WFI/SFENCE.VMA and **all CSR
  forms**; serial-before/after=1 for FENCE/FENCE.I/SFENCE/cache/sync/ECALL/
  EBREAK/MRET/SRET/WFI and **all CSR forms** (adjudication F.1: CSR writes
  change machine state; C910 serializes them in reality; uniform serialization
  is the conservative first-order model; read-only optimization deferred to
  Pass 2+).
  Note: ECALL/EBREAK currently emit `privileged=0` with `serial_before=after=1`
  (matching the adapter; see §6 residual observations).
- **Illegal result**: `op_class=ILLEGAL`, `function_id=ILLEGAL_OP`,
  `exc_class=ILLEGAL`, `exc_vld=1`, valid bits 0, imm=0/NONE.  ECALL/EBREAK
  are SYSTEM ops with `exc_class=ECALL/EBREAK`, `exc_vld=1`, cf_kind=TRAP.

## 5. Known intentional differences from legacy RTL behavior

1. **Canonical immediates**: LUI/AUIPC shifted; compressed immediates
   resolved; shift amounts zero-extended; CSR packed; EXT packs lsb+width;
   FENCE ordering in imm; indexed-mem shift in imm.
2. **x0 canonicalization**: compressed expansions make implicit x0 sources
   explicit valid (`C.NOP/C.LI/C.BEQZ` etc.) and force `dst_vld=0` for rd=x0
   (legacy C.SLLI/ID vld quirks differ).
3. **Compressed operand normalization**: 32-bit-equivalent view, e.g. C.MV
   keeps the canonical `x0+rs2` operand view but emits `INT_ALU/MOV` rather
   than `ADD`; C.LI emits `INT_ALU/LI` rather than `ADD`; legacy ID
   operand-index/vld quirks are not copied.
4. **T-Head cskyee gating**: opcode 0x0B customs illegal when cskyee=0; the
   legacy synthetic `0x01b0000b` sync trailer is recognized unconditionally
   (matches ADAPTER-PORTS §3.1 / adjudication pseudo-opcode rules).
5. **mveqz/mvnez operands**: canonical order per adjudication B5 (manual
   semantic resolution); legacy RTL/interim mapping differed.
6. **AMO/A split pieces**: golden implements role-aware decode (role 3..7)
   plus raw whole-AMO ATOMIC for role=0; legacy post-split RTL is role-based.
7. **Vector decode**: golden gates vector by `vill` per contract/adjudication
   B15; vendor ID snapshot hardwires `x_vec_inst=0` (contract-deviation).
8. **FP legality**: architectural F/D/Zfh encoding validity + fs + reserved-rm
   checks; scalar FP arithmetic keeps op_class FP + UNSUPPORTED attribute;
   FP memory forms are canonical LOAD/STORE_ADDR with LD_FP/ST_FP (P2CX).
9. **c.ebreak vs c.jalr**: distinguished by rd bits11:7; legacy pipe0's
   simplified row keys on rs2=0 only.
10. **C.SLLI hint markers**: rd=0/imm=0 treated as legal HINT per spec
    (normalized as 32-bit SLLI with canonical vld rules).
11. **T-Head mul-acc word/half**: function_id MULW with B32/W32 (adjudication
    B7; legacy RTL adapter used B32/W32 too).
12. **Raw pseudo min/max**: raw stream illegal per adjudication B14 (vendor
    ID table omission), legal only via AMO_ALU role.
13. **Canonical form distinctness (Pass 2b extension)**: c.mv uses
    `INT_ALU/MOV` and c.li uses `INT_ALU/LI` (legacy pipe0 control is
    MISC_MV/LOGIC_CLI); fmv.h.x/fmv.w.x/fmv.d.x carry FP width in
    `operand_size` B16/B32/B64 (legacy MTVR func 10000/00001/00010);
    vsetvli/vsetivli/vsetvl and vmv.v.x/vmv.s.x carry distinct VECTOR
    function_ids (legacy pipe0 SPECIAL func 00110/00111 and ALU MISC_MV
    func 01000/00100).  These are canonical end-state distinctions rather
    than legacy copies.

## 6. Adjudication resolution status

Resolved per `doc/arch/pass1-adjudication.md` (no longer open):
- **Gap 1 (AMO split role)** — resolved: `decode(..., role=0)` added,
  role table and semantics per §C / B9.
- **Gap 2 (FN namespace gaps)** — resolved: FN.ROTR/FF0/SWAP added; T-Head
  mul-acc uses FN.MUL/MULW + ext_func[3:0]=1..6 per B7.
- **Gap 3 (attributes bits)** — resolved: 12-bit layout per adjudication A /
  B12 / uisa_spec.py comments.
- **Gap 4 (EXT/EXTU imm loses lsb)** — resolved: `imm[5:0]=lsb`,
  `imm[11:6]=width-1` per B4.
- **Gap 5 (CSR imm packing)** — resolved: imm[11:0]=csr, imm[16:12]=zimm;
  immediate form flagged by attributes[9] per B1; src0_vld=0 fix per G.1.
- **Gap 6 (macro sideband mapping)** — resolved for adjudicated items
  (`pc_src` B10, attributes B12, CSR privileged/serial per F.1); remaining
  cf_kind/serial/privileged policy per §4 is retained and consistent.
- **Gap 7 (STORE_ADDR vs STORE_DATA / ATOMIC)** — resolved: raw AMO uses
  ATOMIC per B9; split AMO_STORE/SC use STORE_ADDR (ST/ST_EXCL) per B9/§C.
- **Gap 8 (FENCE encoding)** — resolved: imm=(fm<<8)|(pred<<4)|succ, ext_func=0
  per B2.
- **Gap 9 (cache/sync ext_func & SFENCE mode)** — resolved: raw
  `ext_func[10:0]=opcode[25:15]` per B8; SFENCE has no ext_func packing per
  B3; attributes[8]=cache_mmu per A.

Still noted / remaining:
- **T-Head memidx type2/type3 raw** — adjudication B16 confirms both sides
  keep raw-illegal behavior; they are always rewritten upstream into ordinary
  ALU+load/store pieces, so no raw golden path is needed.
- **FP/vector vs vendor snapshot** — adjudication B15 confirms intentional
  contract deviation: golden gates vector by `vill`; vendor snapshot
  `x_vec_inst=0` makes all vector illegal; Lane B monitor whitelists vector
  op_class/INST_TYPE checks.  Zfh `.h` scalar FP forms remain accepted as FP.
- **CLI/harness role plumbing** — resolved: lane A3 harness will import
  `decode()` directly and pass `role`; the CLI additionally accepts `role=`
  / `--role`, but the full `vectors.hex` role encoding stays harness-internal
  (not a golden contract).
- **Residual observations for adjudication review** (implemented per the
  authoritative text; flagging only):
  1. B10 (`pc_src=1` for all jumps incl. JALR/JR rd=0) was not listed in the
     repair checklist; golden now follows B10.
  2. B1's note that CSR immediate form still emits `src0` from the rs1 field
     (zimm carrier) is **superseded by G.1**: golden now emits `src0_vld=0`
     for csrrwi/csrrsi/csrrci (field idx still emitted as non-valid metadata);
     register CSR forms unchanged (`src0_vld=1`).
  3. AMO split-role pieces carry `attributes[4/5]=aq/rl` decoded from the raw
     opcode bits; adjudication B9 explicitly names aq/rl attributes for the
     raw ATOMIC representation and §C does not mention them for role pieces.
  4. Word/half T-Head mul-acc operand_size is B32 (per ADAPTER-PORTS §4 /
     result width), including MULAH/MULSH; adjudication B7 names MULW +
     ext_func but not the half-form operand_size explicitly.
  5. F.1 sideband pattern check: golden (and adapter, by agreement on the
     non-mismatching vectors) emits ECALL/EBREAK with `privileged=0`,
     `serial_before=after=1`, while MRET/SRET/WFI/SFENCE.VMA/CSR emit
     `privileged=1`.  Kept as-is per instruction not to change non-CSR SYSTEM
     ops; flagged as slightly inconsistent with the F.1 pattern wording
     ("privileged=1 + serial for eret/ecall/ebreak/wfi").

## 7. Validation performed

- `python3 core/generator/golden_rv64.py --selftest` -> exit 0
  (205 embedded directed assertions; covers base/M/A/C, role-specific AMO
  pieces, LINK_JMP dst suppression, pseudo min/max raw-illegal / AMO_ALU-legal,
  srriw bit25 legal/illegal, pseudo-AUIPC imm=4/2, CSR imm attribute + all six
  CSR sideband cases, G.1 CSR imm src0_vld=0 for all three imm ops + reg-form
  unchanged, G.2 TEMP_INT idx32 normalization on AMO-piece and synthetic-split
  addi vectors + pred field helper + reserved idx33, EXT lsb packing, FENCE
  imm packing, attributes[7]/[8]/[9], HINT/reserved, T-Head customs/memidx/
  cache/sync, FP/vector gating, plus Pass 2b distinctness assertions for
  c.mv/add, c.li/addi, fmv.h.x/w.x/d.x widths, vsetvli/vsetivli/vsetvl,
  vmv.v.x/vmv.s.x, c.ebreak/c.add and AUIPC/pseudo-AUIPC).
- 100k random 32-bit + 100k random 16-bit decodes complete without exception;
  output key set equals `LUOP_LAYOUT + sidebands` exactly.
