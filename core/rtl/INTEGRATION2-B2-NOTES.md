# Pass 2a — B2 (decode-plane) decision & finding notes

Scope: `core/rtl/ct_idu_uop_p2map.v` (proved, not edited),
`core/rtl/ct_idu_uop_p2det.v` (extended), `core/tb/tb_p2*`, `run_p2*`.
No vendor RTL, packer, or contract-file edits. 2026-12-29.

## 1. U1 exhaustive equivalence — verdict PASS (mapper proven, zero bugs found)

Harness: `core/tb/run_p2map_exhaustive.sh` (generator `run_p2map_gen.py` imports
`golden_rv64.decode()` for every canonical payload; tb `tb_p2map_exhaustive.v`
instantiates the legacy `ct_idu_rf_pipe2_decd` and the mapper).
1,581,516 vectors, zero mismatches:

- `B_full_imm` 24,576 (6 legal funct3 × all 4096 B-format 12-bit variable
  immediate values; covers ±max/±1/sign/alternation)
- `B_garbage_rs` 196,608 (same B space × 8 rs1/rs2 garbage patterns)
- `JAL_full_imm_rd0` 1,048,576 (complete 2^20 JAL immediate space, rd=0/JMP)
- `JAL_rd_variance` 131,488 (16 boundary + 4096 strided imms × all 32 rd values)
- `JAL_LINK_JMP` 4,109 (ROLE_LINK_JMP; golden role-2 P2X == role-0 P2X asserted)
- `JALR_full_imm` 49,152 (all 4096 imm[11:0] values incl. imm[0]=1 × 12
  rd/rs1 classes covering RET/JMPR/CALLR)
- `JALR_LINK_JMP` 12,288 (3 classes × all 4096 imms, role=LINK_JMP)
- `COMPRESSED_ALL16` 49,152 (every legal 16-bit word with op[1:0]!=11;
  full c.j/c.beqz/c.bnez/c.jr/c.jalr field enumeration + reserved encodings)
- `CJALR_LINK_JMP` 31 (c.jalr legal rd=1..31, role=LINK_JMP)
- `ILLEGAL_B_F3` 8,192 (B funct3=2,3 × all 4096 imm)
- `ILLEGAL_JALR_F3` 28,672 (JALR funct3=1..7 × all 4096 imm)
- `NONBRANCH_32` 4,096, `SHORT_32` 16,384 (32-bit words with op[1:0]==11 and
  upper bits zero), `RANDOM_32` 4,096, `RANDOM_16` 4,096

Result line: `branch=1474830`, `nonbranch=106686`, `func_mismatch=0`,
`offset_mismatch=0`, `type_viol_mismatch=0`, `offset_identity_mismatch=0`,
`nonbranch_map_func_fail=0`. `offset_identity_ok=1581516/1581516`.

## 2. Offset identity (U1 offset spotproof)

- Structural: `mapper.offset === payload.imm[20:0]` checked on every one of the
  1,581,516 vectors (`offset_identity_mismatch=0`). It is a pure wire slice.
- Legacy equality on all 1,474,830 canonical BRANCH vectors:
  `legacy pipe2_decd_offset === mapper.offset === canonical imm[20:0]`.
- JALR imm[0]=1 explicitly: 61,534 32-bit JALR vectors in the corpus, of which
  30,735 have imm[0]=1; `jalr32_bit0_offset_mismatch=0`. The legacy JALR
  selector `{{9{op[31]}},op[31:20]}` preserves `op[20]` as offset bit0, matching
  golden `_imm_i` sign-extended imm[20:0] (corrected JALR bit0 erratum holds).

## 3. Non-branch / illegal space findings (contract assumptions corrected)

1. **Legacy 16-bit casez overmatch:** the legacy compressed patterns match a
   10-bit view `{op[15:10],op[6:5],op[1:0]}` and omit `op[4:2]` (plus
   `op[9:7]` in some patterns). Consequently the legacy decoder reports BJU
   func bits for some non-BRANCH/reserved compressed encodings:
   - `1000??_??10` (c.jr pattern) aliases every c.mv + reserved c.jr rd=0
     (`op=0x8002` -> legend `legacy_func=0x80`, golden/mapper `func=0`).
   - `1001??_??10` (c.jalr pattern) aliases every c.add + c.ebreak
     (`op=0x9002` -> legacy `0x80`, mapper `0`).
   Corpus: 2,114 non-BRANCH vectors show `legacy_func!=0` (structural count in
   the full 16-bit space is 1,986; corpus includes duplicated random-16 samples).
   These encodings are never routed to pipe2 by ID/IR (c.mv/c.add go to ALU,
   c.ebreak to SYSTEM, c.jr x0 is reserved/illegal), so they do not break legal
   branch equivalence; the mapper correctly emits `func=0` for all of them.
2. `type_viol` rises for exactly every non-BRANCH canonical payload
   (`type_viol_mismatch=0` across all 106,686 non-BRANCH vectors), and mapper
   `func=0` for every non-BRANCH payload (`nonbranch_map_func_fail=0`).
3. **Legacy offset defined/X per-case:** for non-BRANCH payloads the legacy
   offset selector is independent of func and may be defined or X:
   - defined (73,379 vectors in corpus): whenever `op[3:0]==1111/0111/0011`
     (JAL/JALR/B formula), `{op[15:14],op[1:0]}==10_01/11_01` (CJ/CB), or
     `op[1:0]==10` (c.jr/c.jalr zero). E.g. illegal B funct3 uses the B offset
     formula; JALR funct3!=0 uses the JALR formula; addi opcode 0x13
     (`op[3:0]=0011`) uses the B formula.
   - X (33,307 vectors): none of the six selectors matches (e.g. 16-bit
     quadrant-0 words `op[1:0]=00`); legacy `pipe2_decd_offset = 21'bx`.
   Illegal/non-BRANCH offset equality is not asserted: contract §4.2 only binds
   `mapper.offset = canonical imm[20:0]`, and that identity holds everywhere.
4. **LINK_JMP payload identity:** the 57-bit P2X view carries no `dst_vld`;
   golden `role=LINK_JMP(2)` leaves every P2X field unchanged for JAL/JALR/
   c.jalr (asserted zero diffs over 4,109 + 12,288 + 31 link vectors). The
   mapper table's "function still CALL/CALLR" clause is therefore satisfied
   without any mapper change.

## 4. Detector completion decisions (`ct_idu_uop_p2det.v`)

- Flush: cleaned the duplicated skeleton branch. `cmp_en = issue_vld & ~flush`
  is the single gate; compare increments once per `cmp_en` cycle. Flush masks
  comparison combinationally and does not clear cumulative counters. (Contract
  §5 wording "flush 清 detector 状态" is looser than the B2 task instruction
  "flush only masks cmp_en combinationally"; implemented the task instruction
  and kept `flush` masking proven by `MUTATION FLUSH_GATE PASS`.)
- Violation kinds: frozen set only (`func/offset/mux/type`; `pairing` belongs
  to B1). Skeleton's non-contract `kind=map` was replaced: `kind=mux` when
  final differs from legacy; otherwise `kind=func` and/or `kind=offset` when
  mapper raw output differs from legacy.
- `form_cov` bits `[0..13]`: beq, bne, blt, bge, bltu, bgeu, jal, jalr, c.j,
  c.beqz, c.bnez, c.jr, c.jalr, link-piece. Classification uses
  `legacy_opcode` shape (`[1:0]`, `[15:13]`, `[6:0]`, `[12]`, `[11:7]`,
  `[6:2]`) + mapper `uop_func` condition/direct/indirect bits.
  link-piece is identified as jal/jalr/c.jalr shape with uop direct/indirect
  bit set and `legacy_opcode[11:7]!=0`. Because the frozen p2det port list
  exposes no `p2x.function_id`, `rd!=0` is used as the equivalent CALL/CALLR
  discriminator for legal JAL/JALR/c.jalr encodings (golden maps JAL rd!=0 ->
  CALL, JALR rd!=0 -> CALLR, c.jalr legal rd!=0 -> CALLR). Noted for the
  contract reader; no port change.
- FINAL line emits the live `form_cov` / `path_cov` registers in the frozen
  format (skeleton's explicit `32'h0` constants removed).

## 5. path_cov decision (contract §5 gap)

Bypass / queue-entry / replay are IS/BIQ path facts and are not observable at
the RF pipe2 boundary; the frozen §4.4 port list has no such inputs. Therefore
`p2det` cannot honestly classify them and emits `path_cov=0`. Proposed
practical alternative (no contract-file edit made):

1. B1's inline pairing sites already emit
   `UISA_P2PAIR FINAL site=<is_mux|entry|bypass|issue|freeze> errors=<n>`.
   `bypass` and `entry` coverage can be read directly from those per-site
   counters; B3 can parse them as path coverage evidence.
2. Replay coverage needs a BIQ-visible counter (replay decision lives in BIQ);
   B1/B3 should emit a `UISA_P2PAIR`/BIQ replay count line or accept replay
   coverage from the B3 regression matrix.

If the hard gate strictly requires `p2det.path_cov` bits > 0, an amendment to
§4.4 must add a 3-bit path-tag input to `p2det` (or accept B1/B3 evidence);
this lane did not alter the frozen port list.

## 6. S3 unit mutation suite (`core/tb/run_p2mutation.sh`)

106 cases (17 clean baselines + 89 payload faults), 106 pass, 0 fail.
Baselines cover all 14 form bits (`form_cov=00003fff`); detector FINAL:
`compares=106 errors=89 type_viol=8 form_cov=00003fff path_cov=00000000`.
Flush gate: `MUTATION FLUSH_GATE PASS`.

Fault classes and detection (every injected fault produced `error_count`
delta exactly 1; op_class faults also `type_viol` delta 1):
- cond bit flips on 6 B forms (24) + beq cond cross-confusion (8): 32/32
- direct/indirect confusion JAL/JALR/c.j/c.jr (11): 11/11
- offset high/low/sign bits B/JAL/JALR/CJ/CB (27): 27/27
- JALR imm[0] explicit both directions + c.jalr bit0 (4): 4/4
- corrupt op_class branch->non-BRANCH INT_ALU/LOAD/ILLEGAL/BARRIER (8): 8/8
- function_id corruption (4) + full imm corruption (3): 7/7

## 7. Lint

`verilator --lint-only -Wall` and `iverilog -g2012 -Wall` both clean on
`ct_idu_uop_p2det.v` (and mapper unchanged).
