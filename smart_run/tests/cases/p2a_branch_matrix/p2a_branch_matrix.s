# Auto-generated Pass 2a branch stress test (pure RV64, default-build PASS).
.text
.align 6
.global main
main:
  csrr x10, mhartid
  bnez x10, TEST_WFI

  la x28, result_buf
  li x5, 0x0
  li x6, 0x0
  li x7, 0
  beq x5, x6, bm_taken_0
  addi x7, x0, 1
  j bm_join_0
bm_taken_0:
  addi x7, x0, 2
bm_join_0:
  sw x7, 0(x28)
  li x5, 0x0
  li x6, 0x1
  li x7, 0
  beq x5, x6, bm_taken_1
  addi x7, x0, 1
  j bm_join_1
bm_taken_1:
  addi x7, x0, 2
bm_join_1:
  sw x7, 4(x28)
  li x5, 0x1
  li x6, 0x0
  li x7, 0
  beq x5, x6, bm_taken_2
  addi x7, x0, 1
  j bm_join_2
bm_taken_2:
  addi x7, x0, 2
bm_join_2:
  sw x7, 8(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x0
  li x7, 0
  beq x5, x6, bm_taken_3
  addi x7, x0, 1
  j bm_join_3
bm_taken_3:
  addi x7, x0, 2
bm_join_3:
  sw x7, 12(x28)
  li x5, 0x0
  li x6, 0xffffffffffffffff
  li x7, 0
  beq x5, x6, bm_taken_4
  addi x7, x0, 1
  j bm_join_4
bm_taken_4:
  addi x7, x0, 2
bm_join_4:
  sw x7, 16(x28)
  li x5, 0x1
  li x6, 0xffffffffffffffff
  li x7, 0
  beq x5, x6, bm_taken_5
  addi x7, x0, 1
  j bm_join_5
bm_taken_5:
  addi x7, x0, 2
bm_join_5:
  sw x7, 20(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x1
  li x7, 0
  beq x5, x6, bm_taken_6
  addi x7, x0, 1
  j bm_join_6
bm_taken_6:
  addi x7, x0, 2
bm_join_6:
  sw x7, 24(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x0
  li x7, 0
  beq x5, x6, bm_taken_7
  addi x7, x0, 1
  j bm_join_7
bm_taken_7:
  addi x7, x0, 2
bm_join_7:
  sw x7, 28(x28)
  li x5, 0x8000000000000000
  li x6, 0x0
  li x7, 0
  beq x5, x6, bm_taken_8
  addi x7, x0, 1
  j bm_join_8
bm_taken_8:
  addi x7, x0, 2
bm_join_8:
  sw x7, 32(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  beq x5, x6, bm_taken_9
  addi x7, x0, 1
  j bm_join_9
bm_taken_9:
  addi x7, x0, 2
bm_join_9:
  sw x7, 36(x28)
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  li x7, 0
  beq x5, x6, bm_taken_10
  addi x7, x0, 1
  j bm_join_10
bm_taken_10:
  addi x7, x0, 2
bm_join_10:
  sw x7, 40(x28)
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0
  beq x5, x6, bm_taken_11
  addi x7, x0, 1
  j bm_join_11
bm_taken_11:
  addi x7, x0, 2
bm_join_11:
  sw x7, 44(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x7, 0
  beq x5, x6, bm_taken_12
  addi x7, x0, 1
  j bm_join_12
bm_taken_12:
  addi x7, x0, 2
bm_join_12:
  sw x7, 48(x28)
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  beq x5, x6, bm_taken_13
  addi x7, x0, 1
  j bm_join_13
bm_taken_13:
  addi x7, x0, 2
bm_join_13:
  sw x7, 52(x28)
  li x5, 0x7ffffffffffffffe
  li x6, 0x7fffffffffffffff
  li x7, 0
  beq x5, x6, bm_taken_14
  addi x7, x0, 1
  j bm_join_14
bm_taken_14:
  addi x7, x0, 2
bm_join_14:
  sw x7, 56(x28)
  li x5, 0x8000000000000001
  li x6, 0x8000000000000000
  li x7, 0
  beq x5, x6, bm_taken_15
  addi x7, x0, 1
  j bm_join_15
bm_taken_15:
  addi x7, x0, 2
bm_join_15:
  sw x7, 60(x28)
  li x5, 0x0
  li x6, 0x0
  li x7, 0
  bne x5, x6, bm_taken_16
  addi x7, x0, 1
  j bm_join_16
bm_taken_16:
  addi x7, x0, 2
bm_join_16:
  sw x7, 64(x28)
  li x5, 0x0
  li x6, 0x1
  li x7, 0
  bne x5, x6, bm_taken_17
  addi x7, x0, 1
  j bm_join_17
bm_taken_17:
  addi x7, x0, 2
bm_join_17:
  sw x7, 68(x28)
  li x5, 0x1
  li x6, 0x0
  li x7, 0
  bne x5, x6, bm_taken_18
  addi x7, x0, 1
  j bm_join_18
bm_taken_18:
  addi x7, x0, 2
bm_join_18:
  sw x7, 72(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x0
  li x7, 0
  bne x5, x6, bm_taken_19
  addi x7, x0, 1
  j bm_join_19
bm_taken_19:
  addi x7, x0, 2
bm_join_19:
  sw x7, 76(x28)
  li x5, 0x0
  li x6, 0xffffffffffffffff
  li x7, 0
  bne x5, x6, bm_taken_20
  addi x7, x0, 1
  j bm_join_20
bm_taken_20:
  addi x7, x0, 2
bm_join_20:
  sw x7, 80(x28)
  li x5, 0x1
  li x6, 0xffffffffffffffff
  li x7, 0
  bne x5, x6, bm_taken_21
  addi x7, x0, 1
  j bm_join_21
bm_taken_21:
  addi x7, x0, 2
bm_join_21:
  sw x7, 84(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x1
  li x7, 0
  bne x5, x6, bm_taken_22
  addi x7, x0, 1
  j bm_join_22
bm_taken_22:
  addi x7, x0, 2
bm_join_22:
  sw x7, 88(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x0
  li x7, 0
  bne x5, x6, bm_taken_23
  addi x7, x0, 1
  j bm_join_23
bm_taken_23:
  addi x7, x0, 2
bm_join_23:
  sw x7, 92(x28)
  li x5, 0x8000000000000000
  li x6, 0x0
  li x7, 0
  bne x5, x6, bm_taken_24
  addi x7, x0, 1
  j bm_join_24
bm_taken_24:
  addi x7, x0, 2
bm_join_24:
  sw x7, 96(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bne x5, x6, bm_taken_25
  addi x7, x0, 1
  j bm_join_25
bm_taken_25:
  addi x7, x0, 2
bm_join_25:
  sw x7, 100(x28)
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  li x7, 0
  bne x5, x6, bm_taken_26
  addi x7, x0, 1
  j bm_join_26
bm_taken_26:
  addi x7, x0, 2
bm_join_26:
  sw x7, 104(x28)
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0
  bne x5, x6, bm_taken_27
  addi x7, x0, 1
  j bm_join_27
bm_taken_27:
  addi x7, x0, 2
bm_join_27:
  sw x7, 108(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x7, 0
  bne x5, x6, bm_taken_28
  addi x7, x0, 1
  j bm_join_28
bm_taken_28:
  addi x7, x0, 2
bm_join_28:
  sw x7, 112(x28)
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bne x5, x6, bm_taken_29
  addi x7, x0, 1
  j bm_join_29
bm_taken_29:
  addi x7, x0, 2
bm_join_29:
  sw x7, 116(x28)
  li x5, 0x7ffffffffffffffe
  li x6, 0x7fffffffffffffff
  li x7, 0
  bne x5, x6, bm_taken_30
  addi x7, x0, 1
  j bm_join_30
bm_taken_30:
  addi x7, x0, 2
bm_join_30:
  sw x7, 120(x28)
  li x5, 0x8000000000000001
  li x6, 0x8000000000000000
  li x7, 0
  bne x5, x6, bm_taken_31
  addi x7, x0, 1
  j bm_join_31
bm_taken_31:
  addi x7, x0, 2
bm_join_31:
  sw x7, 124(x28)
  li x5, 0x0
  li x6, 0x0
  li x7, 0
  blt x5, x6, bm_taken_32
  addi x7, x0, 1
  j bm_join_32
bm_taken_32:
  addi x7, x0, 2
bm_join_32:
  sw x7, 128(x28)
  li x5, 0x0
  li x6, 0x1
  li x7, 0
  blt x5, x6, bm_taken_33
  addi x7, x0, 1
  j bm_join_33
bm_taken_33:
  addi x7, x0, 2
bm_join_33:
  sw x7, 132(x28)
  li x5, 0x1
  li x6, 0x0
  li x7, 0
  blt x5, x6, bm_taken_34
  addi x7, x0, 1
  j bm_join_34
bm_taken_34:
  addi x7, x0, 2
bm_join_34:
  sw x7, 136(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x0
  li x7, 0
  blt x5, x6, bm_taken_35
  addi x7, x0, 1
  j bm_join_35
bm_taken_35:
  addi x7, x0, 2
bm_join_35:
  sw x7, 140(x28)
  li x5, 0x0
  li x6, 0xffffffffffffffff
  li x7, 0
  blt x5, x6, bm_taken_36
  addi x7, x0, 1
  j bm_join_36
bm_taken_36:
  addi x7, x0, 2
bm_join_36:
  sw x7, 144(x28)
  li x5, 0x1
  li x6, 0xffffffffffffffff
  li x7, 0
  blt x5, x6, bm_taken_37
  addi x7, x0, 1
  j bm_join_37
bm_taken_37:
  addi x7, x0, 2
bm_join_37:
  sw x7, 148(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x1
  li x7, 0
  blt x5, x6, bm_taken_38
  addi x7, x0, 1
  j bm_join_38
bm_taken_38:
  addi x7, x0, 2
bm_join_38:
  sw x7, 152(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x0
  li x7, 0
  blt x5, x6, bm_taken_39
  addi x7, x0, 1
  j bm_join_39
bm_taken_39:
  addi x7, x0, 2
bm_join_39:
  sw x7, 156(x28)
  li x5, 0x8000000000000000
  li x6, 0x0
  li x7, 0
  blt x5, x6, bm_taken_40
  addi x7, x0, 1
  j bm_join_40
bm_taken_40:
  addi x7, x0, 2
bm_join_40:
  sw x7, 160(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  blt x5, x6, bm_taken_41
  addi x7, x0, 1
  j bm_join_41
bm_taken_41:
  addi x7, x0, 2
bm_join_41:
  sw x7, 164(x28)
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  li x7, 0
  blt x5, x6, bm_taken_42
  addi x7, x0, 1
  j bm_join_42
bm_taken_42:
  addi x7, x0, 2
bm_join_42:
  sw x7, 168(x28)
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0
  blt x5, x6, bm_taken_43
  addi x7, x0, 1
  j bm_join_43
bm_taken_43:
  addi x7, x0, 2
bm_join_43:
  sw x7, 172(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x7, 0
  blt x5, x6, bm_taken_44
  addi x7, x0, 1
  j bm_join_44
bm_taken_44:
  addi x7, x0, 2
bm_join_44:
  sw x7, 176(x28)
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  blt x5, x6, bm_taken_45
  addi x7, x0, 1
  j bm_join_45
bm_taken_45:
  addi x7, x0, 2
bm_join_45:
  sw x7, 180(x28)
  li x5, 0x7ffffffffffffffe
  li x6, 0x7fffffffffffffff
  li x7, 0
  blt x5, x6, bm_taken_46
  addi x7, x0, 1
  j bm_join_46
bm_taken_46:
  addi x7, x0, 2
bm_join_46:
  sw x7, 184(x28)
  li x5, 0x8000000000000001
  li x6, 0x8000000000000000
  li x7, 0
  blt x5, x6, bm_taken_47
  addi x7, x0, 1
  j bm_join_47
bm_taken_47:
  addi x7, x0, 2
bm_join_47:
  sw x7, 188(x28)
  li x5, 0x0
  li x6, 0x0
  li x7, 0
  bge x5, x6, bm_taken_48
  addi x7, x0, 1
  j bm_join_48
bm_taken_48:
  addi x7, x0, 2
bm_join_48:
  sw x7, 192(x28)
  li x5, 0x0
  li x6, 0x1
  li x7, 0
  bge x5, x6, bm_taken_49
  addi x7, x0, 1
  j bm_join_49
bm_taken_49:
  addi x7, x0, 2
bm_join_49:
  sw x7, 196(x28)
  li x5, 0x1
  li x6, 0x0
  li x7, 0
  bge x5, x6, bm_taken_50
  addi x7, x0, 1
  j bm_join_50
bm_taken_50:
  addi x7, x0, 2
bm_join_50:
  sw x7, 200(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x0
  li x7, 0
  bge x5, x6, bm_taken_51
  addi x7, x0, 1
  j bm_join_51
bm_taken_51:
  addi x7, x0, 2
bm_join_51:
  sw x7, 204(x28)
  li x5, 0x0
  li x6, 0xffffffffffffffff
  li x7, 0
  bge x5, x6, bm_taken_52
  addi x7, x0, 1
  j bm_join_52
bm_taken_52:
  addi x7, x0, 2
bm_join_52:
  sw x7, 208(x28)
  li x5, 0x1
  li x6, 0xffffffffffffffff
  li x7, 0
  bge x5, x6, bm_taken_53
  addi x7, x0, 1
  j bm_join_53
bm_taken_53:
  addi x7, x0, 2
bm_join_53:
  sw x7, 212(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x1
  li x7, 0
  bge x5, x6, bm_taken_54
  addi x7, x0, 1
  j bm_join_54
bm_taken_54:
  addi x7, x0, 2
bm_join_54:
  sw x7, 216(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x0
  li x7, 0
  bge x5, x6, bm_taken_55
  addi x7, x0, 1
  j bm_join_55
bm_taken_55:
  addi x7, x0, 2
bm_join_55:
  sw x7, 220(x28)
  li x5, 0x8000000000000000
  li x6, 0x0
  li x7, 0
  bge x5, x6, bm_taken_56
  addi x7, x0, 1
  j bm_join_56
bm_taken_56:
  addi x7, x0, 2
bm_join_56:
  sw x7, 224(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bge x5, x6, bm_taken_57
  addi x7, x0, 1
  j bm_join_57
bm_taken_57:
  addi x7, x0, 2
bm_join_57:
  sw x7, 228(x28)
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  li x7, 0
  bge x5, x6, bm_taken_58
  addi x7, x0, 1
  j bm_join_58
bm_taken_58:
  addi x7, x0, 2
bm_join_58:
  sw x7, 232(x28)
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0
  bge x5, x6, bm_taken_59
  addi x7, x0, 1
  j bm_join_59
bm_taken_59:
  addi x7, x0, 2
bm_join_59:
  sw x7, 236(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x7, 0
  bge x5, x6, bm_taken_60
  addi x7, x0, 1
  j bm_join_60
bm_taken_60:
  addi x7, x0, 2
bm_join_60:
  sw x7, 240(x28)
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bge x5, x6, bm_taken_61
  addi x7, x0, 1
  j bm_join_61
bm_taken_61:
  addi x7, x0, 2
bm_join_61:
  sw x7, 244(x28)
  li x5, 0x7ffffffffffffffe
  li x6, 0x7fffffffffffffff
  li x7, 0
  bge x5, x6, bm_taken_62
  addi x7, x0, 1
  j bm_join_62
bm_taken_62:
  addi x7, x0, 2
bm_join_62:
  sw x7, 248(x28)
  li x5, 0x8000000000000001
  li x6, 0x8000000000000000
  li x7, 0
  bge x5, x6, bm_taken_63
  addi x7, x0, 1
  j bm_join_63
bm_taken_63:
  addi x7, x0, 2
bm_join_63:
  sw x7, 252(x28)
  li x5, 0x0
  li x6, 0x0
  li x7, 0
  bltu x5, x6, bm_taken_64
  addi x7, x0, 1
  j bm_join_64
bm_taken_64:
  addi x7, x0, 2
bm_join_64:
  sw x7, 256(x28)
  li x5, 0x0
  li x6, 0x1
  li x7, 0
  bltu x5, x6, bm_taken_65
  addi x7, x0, 1
  j bm_join_65
bm_taken_65:
  addi x7, x0, 2
bm_join_65:
  sw x7, 260(x28)
  li x5, 0x1
  li x6, 0x0
  li x7, 0
  bltu x5, x6, bm_taken_66
  addi x7, x0, 1
  j bm_join_66
bm_taken_66:
  addi x7, x0, 2
bm_join_66:
  sw x7, 264(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x0
  li x7, 0
  bltu x5, x6, bm_taken_67
  addi x7, x0, 1
  j bm_join_67
bm_taken_67:
  addi x7, x0, 2
bm_join_67:
  sw x7, 268(x28)
  li x5, 0x0
  li x6, 0xffffffffffffffff
  li x7, 0
  bltu x5, x6, bm_taken_68
  addi x7, x0, 1
  j bm_join_68
bm_taken_68:
  addi x7, x0, 2
bm_join_68:
  sw x7, 272(x28)
  li x5, 0x1
  li x6, 0xffffffffffffffff
  li x7, 0
  bltu x5, x6, bm_taken_69
  addi x7, x0, 1
  j bm_join_69
bm_taken_69:
  addi x7, x0, 2
bm_join_69:
  sw x7, 276(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x1
  li x7, 0
  bltu x5, x6, bm_taken_70
  addi x7, x0, 1
  j bm_join_70
bm_taken_70:
  addi x7, x0, 2
bm_join_70:
  sw x7, 280(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x0
  li x7, 0
  bltu x5, x6, bm_taken_71
  addi x7, x0, 1
  j bm_join_71
bm_taken_71:
  addi x7, x0, 2
bm_join_71:
  sw x7, 284(x28)
  li x5, 0x8000000000000000
  li x6, 0x0
  li x7, 0
  bltu x5, x6, bm_taken_72
  addi x7, x0, 1
  j bm_join_72
bm_taken_72:
  addi x7, x0, 2
bm_join_72:
  sw x7, 288(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bltu x5, x6, bm_taken_73
  addi x7, x0, 1
  j bm_join_73
bm_taken_73:
  addi x7, x0, 2
bm_join_73:
  sw x7, 292(x28)
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  li x7, 0
  bltu x5, x6, bm_taken_74
  addi x7, x0, 1
  j bm_join_74
bm_taken_74:
  addi x7, x0, 2
bm_join_74:
  sw x7, 296(x28)
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0
  bltu x5, x6, bm_taken_75
  addi x7, x0, 1
  j bm_join_75
bm_taken_75:
  addi x7, x0, 2
bm_join_75:
  sw x7, 300(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x7, 0
  bltu x5, x6, bm_taken_76
  addi x7, x0, 1
  j bm_join_76
bm_taken_76:
  addi x7, x0, 2
bm_join_76:
  sw x7, 304(x28)
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bltu x5, x6, bm_taken_77
  addi x7, x0, 1
  j bm_join_77
bm_taken_77:
  addi x7, x0, 2
bm_join_77:
  sw x7, 308(x28)
  li x5, 0x7ffffffffffffffe
  li x6, 0x7fffffffffffffff
  li x7, 0
  bltu x5, x6, bm_taken_78
  addi x7, x0, 1
  j bm_join_78
bm_taken_78:
  addi x7, x0, 2
bm_join_78:
  sw x7, 312(x28)
  li x5, 0x8000000000000001
  li x6, 0x8000000000000000
  li x7, 0
  bltu x5, x6, bm_taken_79
  addi x7, x0, 1
  j bm_join_79
bm_taken_79:
  addi x7, x0, 2
bm_join_79:
  sw x7, 316(x28)
  li x5, 0x0
  li x6, 0x0
  li x7, 0
  bgeu x5, x6, bm_taken_80
  addi x7, x0, 1
  j bm_join_80
bm_taken_80:
  addi x7, x0, 2
bm_join_80:
  sw x7, 320(x28)
  li x5, 0x0
  li x6, 0x1
  li x7, 0
  bgeu x5, x6, bm_taken_81
  addi x7, x0, 1
  j bm_join_81
bm_taken_81:
  addi x7, x0, 2
bm_join_81:
  sw x7, 324(x28)
  li x5, 0x1
  li x6, 0x0
  li x7, 0
  bgeu x5, x6, bm_taken_82
  addi x7, x0, 1
  j bm_join_82
bm_taken_82:
  addi x7, x0, 2
bm_join_82:
  sw x7, 328(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x0
  li x7, 0
  bgeu x5, x6, bm_taken_83
  addi x7, x0, 1
  j bm_join_83
bm_taken_83:
  addi x7, x0, 2
bm_join_83:
  sw x7, 332(x28)
  li x5, 0x0
  li x6, 0xffffffffffffffff
  li x7, 0
  bgeu x5, x6, bm_taken_84
  addi x7, x0, 1
  j bm_join_84
bm_taken_84:
  addi x7, x0, 2
bm_join_84:
  sw x7, 336(x28)
  li x5, 0x1
  li x6, 0xffffffffffffffff
  li x7, 0
  bgeu x5, x6, bm_taken_85
  addi x7, x0, 1
  j bm_join_85
bm_taken_85:
  addi x7, x0, 2
bm_join_85:
  sw x7, 340(x28)
  li x5, 0xffffffffffffffff
  li x6, 0x1
  li x7, 0
  bgeu x5, x6, bm_taken_86
  addi x7, x0, 1
  j bm_join_86
bm_taken_86:
  addi x7, x0, 2
bm_join_86:
  sw x7, 344(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x0
  li x7, 0
  bgeu x5, x6, bm_taken_87
  addi x7, x0, 1
  j bm_join_87
bm_taken_87:
  addi x7, x0, 2
bm_join_87:
  sw x7, 348(x28)
  li x5, 0x8000000000000000
  li x6, 0x0
  li x7, 0
  bgeu x5, x6, bm_taken_88
  addi x7, x0, 1
  j bm_join_88
bm_taken_88:
  addi x7, x0, 2
bm_join_88:
  sw x7, 352(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bgeu x5, x6, bm_taken_89
  addi x7, x0, 1
  j bm_join_89
bm_taken_89:
  addi x7, x0, 2
bm_join_89:
  sw x7, 356(x28)
  li x5, 0x8000000000000000
  li x6, 0x7fffffffffffffff
  li x7, 0
  bgeu x5, x6, bm_taken_90
  addi x7, x0, 1
  j bm_join_90
bm_taken_90:
  addi x7, x0, 2
bm_join_90:
  sw x7, 360(x28)
  li x5, 0x8000000000000000
  li x6, 0xffffffffffffffff
  li x7, 0
  bgeu x5, x6, bm_taken_91
  addi x7, x0, 1
  j bm_join_91
bm_taken_91:
  addi x7, x0, 2
bm_join_91:
  sw x7, 364(x28)
  li x5, 0x7fffffffffffffff
  li x6, 0x8000000000000000
  li x7, 0
  bgeu x5, x6, bm_taken_92
  addi x7, x0, 1
  j bm_join_92
bm_taken_92:
  addi x7, x0, 2
bm_join_92:
  sw x7, 368(x28)
  li x5, 0xffffffffffffffff
  li x6, 0xffffffffffffffff
  li x7, 0
  bgeu x5, x6, bm_taken_93
  addi x7, x0, 1
  j bm_join_93
bm_taken_93:
  addi x7, x0, 2
bm_join_93:
  sw x7, 372(x28)
  li x5, 0x7ffffffffffffffe
  li x6, 0x7fffffffffffffff
  li x7, 0
  bgeu x5, x6, bm_taken_94
  addi x7, x0, 1
  j bm_join_94
bm_taken_94:
  addi x7, x0, 2
bm_join_94:
  sw x7, 376(x28)
  li x5, 0x8000000000000001
  li x6, 0x8000000000000000
  li x7, 0
  bgeu x5, x6, bm_taken_95
  addi x7, x0, 1
  j bm_join_95
bm_taken_95:
  addi x7, x0, 2
bm_join_95:
  sw x7, 380(x28)
  # ---- compare result_buf vs embedded expected_buf ----
  la x28, result_buf
  la x29, expected_buf
  li x30, 96
cmp_loop:
  lw x5, 0(x28)
  lw x6, 0(x29)
  bne x5, x6, TEST_FAIL
  addi x28, x28, 4
  addi x29, x29, 4
  addi x30, x30, -1
  bne x30, x0, cmp_loop
  j TEST_EXIT
.global TEST_EXIT
TEST_EXIT:
  la x1, __exit
  jr x1
.global TEST_FAIL
TEST_FAIL:
  la x1, __fail
  jr x1
.global TEST_WFI
TEST_WFI:
  wfi

.data
.align 3
result_buf:
  .fill 96, 4, 0
expected_buf:
  .word 0x00000002, 0x00000001, 0x00000001, 0x00000001, 0x00000001, 0x00000001, 0x00000001, 0x00000001
  .word 0x00000001, 0x00000001, 0x00000001, 0x00000001, 0x00000001, 0x00000002, 0x00000001, 0x00000001
  .word 0x00000001, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002
  .word 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000002, 0x00000001, 0x00000002, 0x00000002
  .word 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000001, 0x00000002, 0x00000001
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000002, 0x00000001, 0x00000001, 0x00000002, 0x00000001
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000002, 0x00000001, 0x00000002
  .word 0x00000001, 0x00000002, 0x00000001, 0x00000001, 0x00000002, 0x00000002, 0x00000001, 0x00000002
  .word 0x00000001, 0x00000002, 0x00000001, 0x00000001, 0x00000002, 0x00000002, 0x00000001, 0x00000001
  .word 0x00000001, 0x00000002, 0x00000001, 0x00000002, 0x00000002, 0x00000001, 0x00000002, 0x00000001
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000002, 0x00000001, 0x00000001, 0x00000002, 0x00000002
  .word 0x00000002, 0x00000001, 0x00000002, 0x00000001, 0x00000001, 0x00000002, 0x00000001, 0x00000002
