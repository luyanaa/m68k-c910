#!/usr/bin/env python3
"""Toolchain compatibility preprocessing for staged smart_run/work .s/.S files.

Applied to work copies only; upstream sources stay pristine.
- T-HEAD CSR names -> numeric CSR addresses (assembler lacks T-HEAD CSR names)
- T-HEAD `sync` instruction -> standard `fence` (crt0 exit barrier)
- XTheadMemIdx bare/th.* store mnemonics srb/srh/srw/srd/surb/surh/surw/surd
  -> .word with their architectural encoding (the T-HEAD GNU toolchain
  accepts bare mnemonics; Debian binutils/clang do not). Encoding matches
  C910 RTL decode (feruct3=101, opcode=0001011, bits31:27 variant):
    srb=0 srh=4 srw=8 srd=12 surb=2 surh=6 surw=10 surd=14
  bits26:25=imm, bits24:20=rs2, bits19:15=rs1, bits11:7=rd
- Disable GNU as automatic RVC compression of ordinary instructions while
  still allowing explicit c.* instructions (upstream T-HEAD assembler only
  emits compressed encodings for explicit c.* here; the ISA_IMAC AUIPC test
  depends on the 14-byte layout of auipc/li/c.add).
- `.option nopic` so `la` expands to auipc+addi rather than a GOT load
  (smart linker script/hex extraction does not load .got).
- Floor-suite extensions (ci/floor):
  * Additional T-HEAD CSR numerics from ct_cp0_iui.v:
      fxcr=0x800, mcins=0x7d2, mcindex=0x7d3, mcdata0=0x7d4, mcdata1=0x7d5
  * `.option arch, +zfh` enabled so binutils 2.44 assembles the half-precision
    FP instructions used by ISA_FP (T-HEAD toolchain enabled zfh implicitly).
  * T-HEAD icache.*/dcache.* cache-maintenance mnemonics encoded as `.word`
    from the C910 RTL patterns (pipe4 decode, funct3=011, opcode=0001011,
    operand rs1 in bits 19:15 for the register variants).
  * T-HEAD custom ALU, indexed load/store, immediate-offset indexed
    load/store, multi-register load/store, and FP indexed load/store
    mnemonics used by ISA_THEAD encoded as `.word`.

T-HEAD ISA_THEAD `.word` encoding table sources (C910 RTL ground truth):
  All custom instructions below have opcode bits[6:0] = 0001011 (0x0B).

  [1] Custom ALU family, patterns are the 15-bit view
      {op[31:25], op[14:12], op[6:2]} from ct_idu_rf_pipe0_decd.v:
        tstnbz 15'b100000000100010  :652
        rev    15'b100000100100010  :657
        ff0    15'b100001000100010  :662
        ff1    15'b100001100100010  :667
        tst    15'b100010?00100010  :672  (bit index imm6 in op[25:20])
        revw   15'b100100000100010  :677
        mveqz  15'b010000000100010  :682
        mvnez  15'b010000100100010  :687
        ext    15'b???????01000010  :692  (funct3=010; op[31:26]=msb m,
        extu   15'b???????01100010  :697   op[25:20]=lsb l, 6-bit fields;
                                           see pipe0_decd.v:123-125/143-144)
      Encoding: rd=bits[11:7], rs1=[19:15], rs2=[24:20] (mveqz/mvnez),
      funct3=[14:12] (001 unary/tst/mv, 010 ext, 011 extu).

  [2] Integer indexed loads (funct3=100), pipe3:
      ct_idu_rf_pipe3_decd.v:422-617 (lrb..lurwu), pattern
      32'b<sel5:31:27>??[26:25]<rs2:24:20><rs1:19:15>100<rd:11:7>0001011
      sel5: lrb=00 lrh=04 lrw=08 lrd=0C lrbu=10 lrhu=14 lrwu=18
            lurb=02 lurh=06 lurw=0A lurd=0E lurbu=12 lurhu=16 lurwu=1A
      shift mode (op[26:25]) selects ldr_shift at pipe3_decd.v:77-89.
  [3] Integer indexed stores (funct3=101), pipe4:
      ct_idu_rf_pipe4_decd.v:577-731 (srb..surd). Same field layout, first
      register operand occupies bits[11:7] (store data); sel5:
      srb=00 srh=04 srw=08 srd=0C surb=02 surh=06 surw=0A surd=0E.
      str_shift from op[26:25] at pipe4_decd.v:111-125.
  [4] FP indexed loads (funct3=110), pipe3:
      ct_idu_rf_pipe3_decd.v:632-677: flrw=08 flrd=0C flurw=0A flurd=0E.
      fd=bits[11:7], rs1=[19:15], rs2=[24:20], shift=[26:25].
  [5] FP indexed stores (funct3=111), pipe4:
      ct_idu_rf_pipe4_decd.v:753-819: fsrw=08 fsrd=0C fsurw=0A fsurd=0E.
      FP data register=bits[11:7], rs1=[19:15], rs2=[24:20], shift=[26:25].

  [6] Immediate-offset indexed (cskyee split type 2) loads/stores:
      Recognition patterns ct_idu_id_decd_special.v:100-123 and ID legality
      ct_idu_id_decd.v:2649-2688 (loads, funct3=100), :2748-2775 (stores,
      funct3=101). Field layout decoded in ct_idu_id_split_short.v:361-465:
        bits[31:27] = variant (ib=0x1, ia=0x3 | size bits; lb/lh/lw/ld/
          lbu/lhu/lwu prefixes at 0,4,8,C,10,14,18 -> odd sel5 values)
        bits[26:25] = shift (lsi_inst[26:25])
        bits[24:20] = 5-bit signed immediate lsi_inst[24:20]
        bits[19:15] = rs1 (base); bits[11:7] = rd (load) / store data;
        lsi_offset = sign_extend(lsi_imm) at split_short.v:369-379
        (ib: post=0 offset=imm<<shift; ia: post=1 offset=0 and ALU piece
        writes rs1).
        Variants (loads): lbib=01 lbia=03 lhib=05 lhia=07 lwib=09 lwia=0B
        ldib=0D ldia=0F lbuib=11 lbuia=13 lhuib=15 lhuia=17 lwuib=19
        lwuia=1B; stores: sbib=01 sbia=03 shib=05 shia=07 swib=09 swia=0B
        sdib=0D sdia=0F.

  [7] Multi-register loads/stores (cskyee split type 3):
      Recognition ct_idu_id_decd_special.v:128-134, ID legality
      ct_idu_id_decd.v:2691-2697 (loads), :2772-2775 (stores); layout in
      ct_idu_id_split_short.v:487-503:
        bits[31:27] = variant lwd/swd=11100, lwud=11110, ldd/sdd=11111;
        bits[26:25] = shift; bits[24:20] = second register; bits[19:15]=rs1;
        bits[11:7] = first register; funct3=100 load / 101 store.
        lsd_func3 is derived from op[28:27] (split_short.v:489-495):
        lwd/swd->lw/sw, lwud->lwu, ldd/sdd->ld/sd. The trailing mnemonic
        operand (3 for word, 4 for dword) is syntactic only, not encoded;
        lsd_inst0/1 offsets at split_short.v:500-503.

  Cross-check: GNU objdump 2.44 does not decode T-Head custom opcodes
  (prints `.word`), so emitted words are verified against the RTL casez
  patterns above and against core/generator/golden_rv64.py for shared
  custom-ALU/indexed/FP encodings.
"""
import re
import sys

CSR_MAP = {
    "mxstatus": "0x7c0",
    "mhcr": "0x7c1",
    "mcor": "0x7c2",
    "mccr2": "0x7c3",
    "mcer2": "0x7c4",
    "mhint": "0x7c5",
    "mhint2": "0x7cc",
    "mhint3": "0x7cd",
    "mhint4": "0x7ce",
    "msmpr": "0x7f3",
    "fxcr": "0x800",
    "mcins": "0x7d2",
    "mcindex": "0x7d3",
    "mcdata0": "0x7d4",
    "mcdata1": "0x7d5",
}
# Legacy XTheadMemIdx store variants (direct x-thead srb..surd form).
VARIANT = {
    "srb": 0,
    "srh": 4,
    "srw": 8,
    "srd": 12,
    "surb": 2,
    "surh": 6,
    "surw": 10,
    "surd": 14,
}
CACHE_PATTERNS = {
    "dcache.iall": "00000000001000000000000000001011",
    "dcache.call": "00000000000100000000000000001011",
    "dcache.ciall": "00000000001100000000000000001011",
    "dcache.isw": "000000100010?????000000000001011",
    "dcache.csw": "000000100001?????000000000001011",
    "dcache.cisw": "000000100011?????000000000001011",
    "dcache.iva": "000000100110?????000000000001011",
    "dcache.cva": "000000100101?????000000000001011",
    "dcache.civa": "000000100111?????000000000001011",
    "dcache.cval1": "000000100100?????000000000001011",
    "dcache.ipa": "000000101010?????000000000001011",
    "dcache.cpa": "000000101001?????000000000001011",
    "dcache.cpal1": "000000101000?????000000000001011",
    "dcache.cipa": "000000101011?????000000000001011",
    "icache.iall": "00000001000000000000000000001011",
    "icache.ialls": "00000001000100000000000000001011",
    "icache.iva": "000000110000?????000000000001011",
    "icache.ipa": "000000111000?????000000000001011",
}
CACHE_INS = re.compile(
    r"^\s*((?:dcache|icache)\.[a-z0-9]+)(?:\s+([a-z0-9]+))?\s*(?:#.*)?$"
)
TH_INS = re.compile(
    r"^\s*(?:th\.)?(srb|srh|srw|srd|surb|surh|surw|surd)\s+"
    r"(x\d+)\s*,\s*(x\d+)\s*,\s*(x\d+)\s*,\s*(\d+)\s*(?:#.*)?$"
)

# --- T-HEAD custom ALU family (pipe 0/1, funct3=001/010/011) ---
ACC_UNARY = {
    "tstnbz": 0x40,  # pipe0_decd.v:652
    "rev": 0x41,     # :657
    "ff0": 0x42,     # :662
    "ff1": 0x43,     # :667
    "revw": 0x48,    # :677
}
UNARY_INS = re.compile(
    r"^\s*(?:th\.)?(tstnbz|revw|rev|ff0|ff1)\s+"
    r"(x\d+)\s*,\s*(x\d+)\s*(?:#.*)?$"
)
TST_INS = re.compile(
    r"^\s*(?:th\.)?tst\s+(x\d+)\s*,\s*(x\d+)\s*,\s*"
    r"([-+]?(?:0x[0-9a-fA-F]+|\d+))\s*(?:#.*)?$"
)
EXT_INS = re.compile(
    r"^\s*(?:th\.)?(ext|extu)\s+(x\d+)\s*,\s*(x\d+)\s*,\s*"
    r"([-+]?(?:0x[0-9a-fA-F]+|\d+))\s*,\s*"
    r"([-+]?(?:0x[0-9a-fA-F]+|\d+))\s*(?:#.*)?$"
)
MV_INS = re.compile(
    r"^\s*(?:th\.)?(mveqz|mvnez)\s+(x\d+)\s*,\s*(x\d+)\s*,\s*"
    r"(x\d+)\s*(?:#.*)?$"
)

# --- Indexed loads/stores (funct3 4/5/6/7, opcode 0x0B) ---
# sel5 is op[31:27] variant; shift is op[26:25]; rs2=op[24:20];
# rs1=op[19:15]; data/rd=op[11:7].
IDX_LOAD = {
    "lrb": 0x00, "lrh": 0x04, "lrw": 0x08, "lrd": 0x0C,
    "lrbu": 0x10, "lrhu": 0x14, "lrwu": 0x18,
    "lurb": 0x02, "lurh": 0x06, "lurw": 0x0A, "lurd": 0x0E,
    "lurbu": 0x12, "lurhu": 0x16, "lurwu": 0x1A,
}
IDX_STORE = {
    "srb": 0x00, "srh": 0x04, "srw": 0x08, "srd": 0x0C,
    "surb": 0x02, "surh": 0x06, "surw": 0x0A, "surd": 0x0E,
}
FP_IDX_LOAD = {
    "flrw": 0x08, "flrd": 0x0C, "flurw": 0x0A, "flurd": 0x0E,
}
FP_IDX_STORE = {
    "fsrw": 0x08, "fsrd": 0x0C, "fsurw": 0x0A, "fsurd": 0x0E,
}
IDX_X_INS = re.compile(
    r"^\s*(?:th\.)?(" +
    "|".join(sorted(set(IDX_LOAD) | set(IDX_STORE), key=len, reverse=True)) +
    r")\s+(x\d+)\s*,\s*(x\d+)\s*,\s*(x\d+)\s*,\s*(\d+)\s*(?:#.*)?$"
)
IDX_FP_INS = re.compile(
    r"^\s*(?:th\.)?(" +
    "|".join(sorted(set(FP_IDX_LOAD) | set(FP_IDX_STORE), key=len,
                    reverse=True)) +
    r")\s+(f\d+)\s*,\s*(x\d+)\s*,\s*(x\d+)\s*,\s*(\d+)\s*(?:#.*)?$"
)

# --- Immediate-offset indexed forms (cskyee split type 2) ---
# name -> (sel5 variant in op[31:27], funct3)
LSI_INS_TABLE = {
    "lbib": (0x01, 4), "lbia": (0x03, 4),
    "lhib": (0x05, 4), "lhia": (0x07, 4),
    "lwib": (0x09, 4), "lwia": (0x0B, 4),
    "ldib": (0x0D, 4), "ldia": (0x0F, 4),
    "lbuib": (0x11, 4), "lbuia": (0x13, 4),
    "lhuib": (0x15, 4), "lhuia": (0x17, 4),
    "lwuib": (0x19, 4), "lwuia": (0x1B, 4),
    "sbib": (0x01, 5), "sbia": (0x03, 5),
    "shib": (0x05, 5), "shia": (0x07, 5),
    "swib": (0x09, 5), "swia": (0x0B, 5),
    "sdib": (0x0D, 5), "sdia": (0x0F, 5),
}
LSI_INS = re.compile(
    r"^\s*(?:th\.)?(" +
    "|".join(sorted(LSI_INS_TABLE, key=len, reverse=True)) +
    r")\s+(x\d+)\s*,\s*\((x\d+)\)\s*,\s*"
    r"([-+]?(?:0x[0-9a-fA-F]+|\d+))\s*,\s*(\d+)\s*(?:#.*)?$"
)

# --- Multi-register forms (cskyee split type 3) ---
# name -> (sel5 variant, funct3, expected trailing width code)
LSD_INS_TABLE = {
    "lwd": (0x1C, 4, 3), "lwud": (0x1E, 4, 3), "ldd": (0x1F, 4, 4),
    "swd": (0x1C, 5, 3), "sdd": (0x1F, 5, 4),
}
LSD_INS = re.compile(
    r"^\s*(?:th\.)?(" +
    "|".join(sorted(LSD_INS_TABLE, key=len, reverse=True)) +
    r")\s+(x\d+)\s*,\s*(x\d+)\s*,\s*\((x\d+)\)\s*,\s*(\d+)\s*,\s*(\d+)"
    r"\s*(?:#.*)?$"
)


def xreg(tok):
    assert tok[0] == "x", tok
    n = int(tok[1:])
    assert 0 <= n <= 31, tok
    return n


def freg(tok):
    assert tok[0] == "f", tok
    n = int(tok[1:])
    assert 0 <= n <= 31, tok
    return n


def immval(tok):
    return int(tok, 0)


def idx_word(sel5, funct3, rd, rs1, rs2, shift):
    assert 0 <= shift <= 3, shift
    return (
        ((sel5 & 0x1F) << 27)
        | (shift << 25)
        | (rs2 << 20)
        | (rs1 << 15)
        | (funct3 << 12)
        | (rd << 7)
        | 0x0B
    )


def transform(text):
    # CSR names, word-boundary
    for name, val in CSR_MAP.items():
        text = re.sub(r"\b%s\b" % name, val, text)
    # T-HEAD sync -> fence (standalone instruction line)
    text = re.sub(r"^\s*sync\s*$", "  fence", text, flags=re.M)

    out = []
    for line in text.splitlines():
        m = TH_INS.match(line)
        if m:
            op, rd, rs1, rs2, imm = m.groups()
            word = (
                (VARIANT[op] << 27)
                | ((int(imm) & 3) << 25)
                | (xreg(rs2) << 20)
                | (xreg(rs1) << 15)
                | (5 << 12)
                | (xreg(rd) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue
        cm = CACHE_INS.match(line)
        if cm:
            mnem, op = cm.groups()
            pat = CACHE_PATTERNS.get(mnem)
            if pat is not None:
                n = xreg(op) if op is not None else 0
                if op is None:
                    assert "?" not in pat, (mnem, line)
                word = 0
                pos = 0
                for i, ch in enumerate(pat):
                    bit = 31 - i
                    if ch == "?":
                        if (n >> (4 - pos)) & 1:
                            word |= (1 << bit)
                        pos += 1
                    elif ch == "1":
                        word |= (1 << bit)
                out.append("  .word 0x%08x" % word)
                continue

        # --- T-HEAD custom ALU instructions ---
        um = UNARY_INS.match(line)
        if um:
            op, rd, rs1 = um.groups()
            word = (
                (ACC_UNARY[op] << 25)
                | (1 << 12)          # funct3=001
                | (xreg(rs1) << 15)
                | (xreg(rd) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue
        tm = TST_INS.match(line)
        if tm:
            rd, rs1, imm6 = tm.groups()
            v = immval(imm6)
            assert 0 <= v <= 63, v
            word = (
                (0x22 << 26)         # op[31:26]=100010
                | (v << 20)          # op[25:20] bit index
                | (1 << 12)          # funct3=001
                | (xreg(rs1) << 15)
                | (xreg(rd) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue
        em = EXT_INS.match(line)
        if em:
            op, rd, rs1, msb, lsb = em.groups()
            m = immval(msb)
            l = immval(lsb)
            assert 0 <= m <= 63 and 0 <= l <= 63, (m, l)
            funct3 = 2 if op == "ext" else 3
            word = (
                (m << 26)
                | (l << 20)
                | (xreg(rs1) << 15)
                | (funct3 << 12)
                | (xreg(rd) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue
        mm = MV_INS.match(line)
        if mm:
            op, rd, rs1, rs2 = mm.groups()
            f7 = 0x20 if op == "mveqz" else 0x21
            word = (
                (f7 << 25)
                | (1 << 12)          # funct3=001
                | (xreg(rs2) << 20)
                | (xreg(rs1) << 15)
                | (xreg(rd) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue

        # --- Indexed loads/stores ---
        im = IDX_X_INS.match(line)
        if im:
            op, r1, r2, r3, sh = im.groups()
            if op in IDX_LOAD:
                sel5, funct3 = IDX_LOAD[op], 4
            else:
                sel5, funct3 = IDX_STORE[op], 5
            word = idx_word(sel5, funct3, xreg(r1), xreg(r2), xreg(r3),
                            immval(sh))
            out.append("  .word 0x%08x" % word)
            continue
        fm = IDX_FP_INS.match(line)
        if fm:
            op, fr, x1, x2, sh = fm.groups()
            if op in FP_IDX_LOAD:
                sel5, funct3 = FP_IDX_LOAD[op], 6
            else:
                sel5, funct3 = FP_IDX_STORE[op], 7
            word = idx_word(sel5, funct3, freg(fr), xreg(x1), xreg(x2),
                            immval(sh))
            out.append("  .word 0x%08x" % word)
            continue

        # --- Immediate-offset indexed loads/stores (l*ib/l*ia/s*ib/s*ia) ---
        lm = LSI_INS.match(line)
        if lm:
            op, r1, base, imm, sh = lm.groups()
            sel5, funct3 = LSI_INS_TABLE[op]
            v = immval(imm)
            assert -16 <= v <= 15, (op, imm)
            shift = immval(sh)
            assert 0 <= shift <= 3, shift
            word = (
                (sel5 << 27)
                | (shift << 25)
                | ((v & 0x1F) << 20)
                | (xreg(base) << 15)
                | (funct3 << 12)
                | (xreg(r1) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue

        # --- Multi-register loads/stores (lwd/lwud/ldd/swd/sdd) ---
        dm = LSD_INS.match(line)
        if dm:
            op, r1, r2, base, sh, width = dm.groups()
            sel5, funct3, want_width = LSD_INS_TABLE[op]
            shift = immval(sh)
            assert 0 <= shift <= 3, shift
            assert immval(width) == want_width, (op, width)
            word = (
                (sel5 << 27)
                | (shift << 25)
                | (xreg(r2) << 20)
                | (xreg(base) << 15)
                | (funct3 << 12)
                | (xreg(r1) << 7)
                | 0x0B
            )
            out.append("  .word 0x%08x" % word)
            continue

        converted = line.replace(".option rvc", ".option norvc")
        if re.match(r"^\s*c\.[a-z0-9.]+\b", converted):
            out.append("  .option rvc")
            out.append(converted)
            out.append("  .option norvc")
        else:
            out.append(converted)
    return ".option nopic\n.option norvc\n.option arch, +zfh\n" + "\n".join(out) + "\n"


def main():
    import os, sys
    for a in sys.argv[1:]:
        ap = os.path.realpath(a)
        if "/smart_run/tests/" in ap:
            sys.stderr.write(
                "FATAL: refusing to rewrite test SOURCE in place: %s\n"
                "preprocess_asm.py is destructive in-place; only run it on "
                "copies inside run/build directories. (incident 2026-12-29: "
                "ISA_IMAC source corruption broke width-sensitive tests)\n" % ap)
            sys.exit(2)
    for path in sys.argv[1:]:
        with open(path, "r") as f:
            text = f.read()
        with open(path, "w") as f:
            f.write(transform(text))


if __name__ == "__main__":
    main()
