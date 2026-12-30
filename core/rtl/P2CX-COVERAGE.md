# P2CX 覆盖率矩阵：pipe3/pipe4 recon 操作行 → canonical 编码

由 `core/tb/p2cx_coverage.py` 生成：解析
`doc/arch/recon/rf-pipe-decoder-semantics.md` §4.2/§5.2/§5.3 的
全部操作行，逐行合成合法 opcode 经 golden + legacy RTL（adapter + pipe3/4 decoder）运行，再从 canonical 载荷按
`core/rtl/P2CX-ENCODING.md` 规则重放 pipe3/pipe4 输出并逐字段比对。

规范摘要：`oc`=op_class，`fn`=function_id，`ext`=ext_func，`sz`=operand_size，`rm`=result_mode，`attr`=attributes 十六进制。

## 汇总结论

- recon §4.2 pipe3 操作行：**54** 行
- recon §5.2/§5.3 pipe4 操作行：**73** 行
- 每行合成向量 + SFENCE/FENCE 模式矩阵：**134** 条
- canonical 重放 vs legacy pipe3/pipe4 逐字段 mismatch 总数：**0**
- 判定：**P2CX CANONICAL COVERAGE PASS**（全部行可重建；SC 的 icc/inst_mode/fence_mode 按 §8 E15 掩蔽）

## pipe3 — recon §4.2 指令行

| mnemonic | 合成 opcode | length | oc/fn | ext | sz | rm | attr | 重建字段 | 比对 |
|---|---|---:|---|---:|---:|---:|---:|---|---|
| `lb` | `0xffff8f83` | 4 | 8/0x90 | 0x0000 | 0 | 1 | 0x000 | 11 fields | PASS |
| `lh` | `0xffff9f83` | 4 | 8/0x90 | 0x0000 | 1 | 1 | 0x000 | 11 fields | PASS |
| `lw` | `0xffffaf83` | 4 | 8/0x90 | 0x0000 | 2 | 1 | 0x000 | 11 fields | PASS |
| `lbu` | `0xffffcf83` | 4 | 8/0x90 | 0x0000 | 0 | 2 | 0x000 | 11 fields | PASS |
| `lhu` | `0xffffdf83` | 4 | 8/0x90 | 0x0000 | 1 | 2 | 0x000 | 11 fields | PASS |
| `lwu` | `0xffffef83` | 4 | 8/0x90 | 0x0000 | 2 | 2 | 0x000 | 11 fields | PASS |
| `ld` | `0xffffbf83` | 4 | 8/0x90 | 0x0000 | 3 | 0 | 0x000 | 11 fields | PASS |
| `lr.w` | `0x160fafaf` | 4 | 8/0x91 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amoswap.w` | `0x0fffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amoadd.w` | `0x07ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amoxor.w` | `0x27ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amoand.w` | `0x67ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amoor.w` | `0x47ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amomin.w` | `0x87ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amomax.w` | `0xa7ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amominu.w` | `0xc7ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `amomaxu.w` | `0xe7ffafaf` | 4 | 8/0x93 | 0x0000 | 2 | 1 | 0x030 | 11 fields | PASS |
| `lr.d` | `0x160fbfaf` | 4 | 8/0x91 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amoswap.d` | `0x0fffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amoadd.d` | `0x07ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amoxor.d` | `0x27ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amoand.d` | `0x67ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amoor.d` | `0x47ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amomin.d` | `0x87ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amomax.d` | `0xa7ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amominu.d` | `0xc7ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `amomaxu.d` | `0xe7ffbfaf` | 4 | 8/0x93 | 0x0000 | 3 | 0 | 0x030 | 11 fields | PASS |
| `flh` | `0xffff9f87` | 4 | 8/0x92 | 0x0000 | 1 | 0 | 0x000 | 11 fields | PASS |
| `flw` | `0xffffaf87` | 4 | 8/0x92 | 0x0000 | 2 | 0 | 0x000 | 11 fields | PASS |
| `fld` | `0xffffbf87` | 4 | 8/0x92 | 0x0000 | 3 | 0 | 0x000 | 11 fields | PASS |
| `c.fld` | `0xffff3ffc` | 2 | 8/0x92 | 0x0000 | 3 | 0 | 0x000 | 11 fields | PASS |
| `c.lw` | `0xffff5ffc` | 2 | 8/0x90 | 0x0000 | 2 | 1 | 0x000 | 11 fields | PASS |
| `c.ld` | `0xffff7ffc` | 2 | 8/0x90 | 0x0000 | 3 | 0 | 0x000 | 11 fields | PASS |
| `c.fldsp` | `0xffff3ffe` | 2 | 8/0x92 | 0x0000 | 3 | 0 | 0x800 | 11 fields | PASS |
| `c.lwsp` | `0xffff5ffe` | 2 | 8/0x90 | 0x0000 | 2 | 1 | 0x800 | 11 fields | PASS |
| `c.ldsp` | `0xffff7ffe` | 2 | 8/0x90 | 0x0000 | 3 | 0 | 0x800 | 11 fields | PASS |
| `lrb` | `0x07ffcf8b` | 4 | 8/0x90 | 0x0003 | 0 | 1 | 0x400 | 11 fields | PASS |
| `lrh` | `0x27ffcf8b` | 4 | 8/0x90 | 0x0003 | 1 | 1 | 0x400 | 11 fields | PASS |
| `lrw` | `0x47ffcf8b` | 4 | 8/0x90 | 0x0003 | 2 | 1 | 0x400 | 11 fields | PASS |
| `lrd` | `0x67ffcf8b` | 4 | 8/0x90 | 0x0003 | 3 | 0 | 0x400 | 11 fields | PASS |
| `lrbu` | `0x87ffcf8b` | 4 | 8/0x90 | 0x0003 | 0 | 2 | 0x400 | 11 fields | PASS |
| `lrhu` | `0xa7ffcf8b` | 4 | 8/0x90 | 0x0003 | 1 | 2 | 0x400 | 11 fields | PASS |
| `lrwu` | `0xc7ffcf8b` | 4 | 8/0x90 | 0x0003 | 2 | 2 | 0x400 | 11 fields | PASS |
| `lurb` | `0x17ffcf8b` | 4 | 8/0x90 | 0x0003 | 0 | 1 | 0x440 | 11 fields | PASS |
| `lurh` | `0x37ffcf8b` | 4 | 8/0x90 | 0x0003 | 1 | 1 | 0x440 | 11 fields | PASS |
| `lurw` | `0x57ffcf8b` | 4 | 8/0x90 | 0x0003 | 2 | 1 | 0x440 | 11 fields | PASS |
| `lurd` | `0x77ffcf8b` | 4 | 8/0x90 | 0x0003 | 3 | 0 | 0x440 | 11 fields | PASS |
| `lurbu` | `0x97ffcf8b` | 4 | 8/0x90 | 0x0003 | 0 | 2 | 0x440 | 11 fields | PASS |
| `lurhu` | `0xb7ffcf8b` | 4 | 8/0x90 | 0x0003 | 1 | 2 | 0x440 | 11 fields | PASS |
| `lurwu` | `0xd7ffcf8b` | 4 | 8/0x90 | 0x0003 | 2 | 2 | 0x440 | 11 fields | PASS |
| `flrw` | `0x47ffef8b` | 4 | 8/0x92 | 0x0003 | 2 | 1 | 0x400 | 11 fields | PASS |
| `flrd` | `0x67ffef8b` | 4 | 8/0x92 | 0x0003 | 3 | 0 | 0x400 | 11 fields | PASS |
| `flurw` | `0x57ffef8b` | 4 | 8/0x92 | 0x0003 | 2 | 1 | 0x440 | 11 fields | PASS |
| `flurd` | `0x77ffef8b` | 4 | 8/0x92 | 0x0003 | 3 | 0 | 0x440 | 11 fields | PASS |

## pipe4 — recon §5.2 基础 store/atomic/FP/compressed/indexed 行

| mnemonic | 合成 opcode | length | oc/fn | ext | sz | rm | attr | 重建字段 | 比对 |
|---|---|---:|---|---:|---:|---:|---:|---|---|
| `sb` | `0xffff8fa3` | 4 | 9/0xa0 | 0x0000 | 0 | 0 | 0x000 | 18 fields | PASS |
| `sh` | `0xffff9fa3` | 4 | 9/0xa0 | 0x0000 | 1 | 0 | 0x000 | 18 fields | PASS |
| `sw` | `0xffffafa3` | 4 | 9/0xa0 | 0x0000 | 2 | 0 | 0x000 | 18 fields | PASS |
| `sd` | `0xffffbfa3` | 4 | 9/0xa0 | 0x0000 | 3 | 0 | 0x000 | 18 fields | PASS |
| `sc.w` | `0x1fffafaf` | 4 | 9/0xa1 | 0x0000 | 2 | 0 | 0x030 | 15 fields（SC 掩蔽 icc/mode/fence） | PASS |
| `amoswap.w` | `0x0fffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amoadd.w` | `0x07ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amoxor.w` | `0x27ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amoand.w` | `0x67ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amoor.w` | `0x47ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amomin.w` | `0x87ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amomax.w` | `0xa7ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amominu.w` | `0xc7ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `amomaxu.w` | `0xe7ffafaf` | 4 | 9/0xa3 | 0x0000 | 2 | 0 | 0x030 | 18 fields | PASS |
| `sc.d` | `0x1fffbfaf` | 4 | 9/0xa1 | 0x0000 | 3 | 0 | 0x030 | 15 fields（SC 掩蔽 icc/mode/fence） | PASS |
| `amoswap.d` | `0x0fffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amoadd.d` | `0x07ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amoxor.d` | `0x27ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amoand.d` | `0x67ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amoor.d` | `0x47ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amomin.d` | `0x87ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amomax.d` | `0xa7ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amominu.d` | `0xc7ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `amomaxu.d` | `0xe7ffbfaf` | 4 | 9/0xa3 | 0x0000 | 3 | 0 | 0x030 | 18 fields | PASS |
| `fsh` | `0xffff9fa7` | 4 | 9/0xa2 | 0x0000 | 1 | 0 | 0x000 | 18 fields | PASS |
| `fsw` | `0xffffafa7` | 4 | 9/0xa2 | 0x0000 | 2 | 0 | 0x000 | 18 fields | PASS |
| `fsd` | `0xffffbfa7` | 4 | 9/0xa2 | 0x0000 | 3 | 0 | 0x000 | 18 fields | PASS |
| `c.fsd` | `0xffffbffc` | 2 | 9/0xa2 | 0x0000 | 3 | 0 | 0x000 | 18 fields | PASS |
| `c.sw` | `0xffffdffc` | 2 | 9/0xa0 | 0x0000 | 2 | 0 | 0x000 | 18 fields | PASS |
| `c.sd` | `0xfffffffc` | 2 | 9/0xa0 | 0x0000 | 3 | 0 | 0x000 | 18 fields | PASS |
| `c.fsdsp` | `0xffffbffe` | 2 | 9/0xa2 | 0x0000 | 3 | 0 | 0x800 | 18 fields | PASS |
| `c.swsp` | `0xffffdffe` | 2 | 9/0xa0 | 0x0000 | 2 | 0 | 0x800 | 18 fields | PASS |
| `c.sdsp` | `0xfffffffe` | 2 | 9/0xa0 | 0x0000 | 3 | 0 | 0x800 | 18 fields | PASS |
| `srb` | `0x07ffdf8b` | 4 | 9/0xa0 | 0x0003 | 0 | 0 | 0x400 | 18 fields | PASS |
| `srh` | `0x27ffdf8b` | 4 | 9/0xa0 | 0x0003 | 1 | 0 | 0x400 | 18 fields | PASS |
| `srw` | `0x47ffdf8b` | 4 | 9/0xa0 | 0x0003 | 2 | 0 | 0x400 | 18 fields | PASS |
| `srd` | `0x67ffdf8b` | 4 | 9/0xa0 | 0x0003 | 3 | 0 | 0x400 | 18 fields | PASS |
| `surb` | `0x17ffdf8b` | 4 | 9/0xa0 | 0x0003 | 0 | 0 | 0x440 | 18 fields | PASS |
| `surh` | `0x37ffdf8b` | 4 | 9/0xa0 | 0x0003 | 1 | 0 | 0x440 | 18 fields | PASS |
| `surw` | `0x57ffdf8b` | 4 | 9/0xa0 | 0x0003 | 2 | 0 | 0x440 | 18 fields | PASS |
| `surd` | `0x77ffdf8b` | 4 | 9/0xa0 | 0x0003 | 3 | 0 | 0x440 | 18 fields | PASS |
| `fsrw` | `0x47ffff8b` | 4 | 9/0xa2 | 0x0003 | 2 | 0 | 0x400 | 18 fields | PASS |
| `fsrd` | `0x67ffff8b` | 4 | 9/0xa2 | 0x0003 | 3 | 0 | 0x400 | 18 fields | PASS |
| `fsurw` | `0x57ffff8b` | 4 | 9/0xa2 | 0x0003 | 2 | 0 | 0x440 | 18 fields | PASS |
| `fsurd` | `0x77ffff8b` | 4 | 9/0xa2 | 0x0003 | 3 | 0 | 0x440 | 18 fields | PASS |

## pipe4 — recon §5.3 fence/sfence/cache/sync 行

| mnemonic | 合成 opcode | length | oc/fn | ext | sz | rm | attr | 重建字段 | 比对 |
|---|---|---:|---|---:|---:|---:|---:|---|---|
| `fence` | `0xffff8f8f` | 4 | 13/0xc0 | 0x0000 | 0 | 0 | 0x000 | 18 fields | PASS |
| `fence.i` | `0xffff9f8f` | 4 | 13/0xc1 | 0x0000 | 0 | 0 | 0x000 | 18 fields | PASS |
| `sfence.vma` | `0x13ff8073` | 4 | 13/0xc2 | 0x0003 | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.iall` | `0x0020000b` | 4 | 13/0xc4 | 0x0040 | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.call` | `0x0010000b` | 4 | 13/0xc4 | 0x0020 | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.ciall` | `0x0030000b` | 4 | 13/0xc4 | 0x0060 | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.isw` | `0x022f800b` | 4 | 13/0xc4 | 0x045f | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.csw` | `0x021f800b` | 4 | 13/0xc4 | 0x043f | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.cisw` | `0x023f800b` | 4 | 13/0xc4 | 0x047f | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.iva` | `0x026f800b` | 4 | 13/0xc4 | 0x04df | 0 | 0 | 0x100 | 18 fields | PASS |
| `dcache.cva` | `0x025f800b` | 4 | 13/0xc4 | 0x04bf | 0 | 0 | 0x100 | 18 fields | PASS |
| `dcache.civa` | `0x027f800b` | 4 | 13/0xc4 | 0x04ff | 0 | 0 | 0x100 | 18 fields | PASS |
| `dcache.cval1` | `0x024f800b` | 4 | 13/0xc4 | 0x049f | 0 | 0 | 0x100 | 18 fields | PASS |
| `dcache.ipa` | `0x02af800b` | 4 | 13/0xc4 | 0x055f | 0 | 0 | 0x010 | 18 fields | PASS |
| `dcache.cpa` | `0x029f800b` | 4 | 13/0xc4 | 0x053f | 0 | 0 | 0x010 | 18 fields | PASS |
| `dcache.cpal1` | `0x028f800b` | 4 | 13/0xc4 | 0x051f | 0 | 0 | 0x000 | 18 fields | PASS |
| `dcache.cipa` | `0x02bf800b` | 4 | 13/0xc4 | 0x057f | 0 | 0 | 0x010 | 18 fields | PASS |
| `icache.iall` | `0x0100000b` | 4 | 13/0xc4 | 0x0200 | 0 | 0 | 0x000 | 18 fields | PASS |
| `icache.ialls` | `0x0110000b` | 4 | 13/0xc4 | 0x0220 | 0 | 0 | 0x010 | 18 fields | PASS |
| `icache.iva` | `0x030f800b` | 4 | 13/0xc4 | 0x061f | 0 | 0 | 0x100 | 18 fields | PASS |
| `icache.ipa` | `0x038f800b` | 4 | 13/0xc4 | 0x071f | 0 | 0 | 0x010 | 18 fields | PASS |
| `l2cache.iall` | `0x0160000b` | 4 | 13/0xc4 | 0x02c0 | 0 | 0 | 0x000 | 18 fields | PASS |
| `l2cache.call` | `0x0150000b` | 4 | 13/0xc4 | 0x02a0 | 0 | 0 | 0x000 | 18 fields | PASS |
| `l2cache.ciall` | `0x0170000b` | 4 | 13/0xc4 | 0x02e0 | 0 | 0 | 0x000 | 18 fields | PASS |
| `sync` | `0x0180000b` | 4 | 13/0xc3 | 0x0300 | 0 | 0 | 0x000 | 18 fields | PASS |
| `sync.s` | `0x0190000b` | 4 | 13/0xc3 | 0x0320 | 0 | 0 | 0x010 | 18 fields | PASS |
| `sync.i` | `0x01a0000b` | 4 | 13/0xc3 | 0x0340 | 0 | 0 | 0x020 | 18 fields | PASS |
| `sync.is` | `0x01b0000b` | 4 | 13/0xc3 | 0x0360 | 0 | 0 | 0x030 | 18 fields | PASS |
| `sfence.vma_r0r0` | `0x12000073` | 4 | 13/0xc2 | 0x0000 | 0 | 0 | 0x000 | 18 fields | PASS |
| `sfence.vma_r1r0` | `0x12008073` | 4 | 13/0xc2 | 0x0002 | 0 | 0 | 0x000 | 18 fields | PASS |
| `sfence.vma_r0r2` | `0x12200073` | 4 | 13/0xc2 | 0x0001 | 0 | 0 | 0x000 | 18 fields | PASS |
| `sfence.vma_r3r4` | `0x12418073` | 4 | 13/0xc2 | 0x0003 | 0 | 0 | 0x000 | 18 fields | PASS |
| `fence_mff` | `0x0ff0000f` | 4 | 13/0xc0 | 0x0000 | 0 | 0 | 0x000 | 18 fields | PASS |
| `fence_m133` | `0x1330000f` | 4 | 13/0xc0 | 0x0000 | 0 | 0 | 0x000 | 18 fields | PASS |
| `fence_mf00` | `0xf000000f` | 4 | 13/0xc0 | 0x0000 | 0 | 0 | 0x000 | 18 fields | PASS |

