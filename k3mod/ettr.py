# K-3 1.43: ETTR ("expose to the right") in Live View with centre-weighted metering (feature `ettr`).
#  Places the brightest 2 % of the 32x32 LV metering grid (P98, p) so that the RAW green channel sits about
#  0.4 EV under clipping. Model from body tests 19c-20c (green-channel headroom of the P98 cell):
#     H = K - (p - m + lc)/256 - comp,  K = 3.25 EV at ISO 80-400  (ISO 50/64 lose ~0.5 EV: use ISO >= 80).
#  t1 = KT - (p - m), KT = 256 * (K - 0.4);  t2 = lc + PLIM - p (keeps the LV P98 out of the LV frame's own
#  clipping, PLIM = Z0 + KT);  t = min(t1, t2) within -4 .. +3 EV; half steps; downward moves caused by t2 wait
#  until the AE has settled. Other metering modes are stock.
#  Positive exposure compensation (Tore, 2026-12-05): moves the target like in the other modes. While comp > 0 and
#  the LV P98 is at/above the LV limit (PLIM - DEAD), lc is held, so the AE applies the full comp on top of the ETTR
#  placement (the LV meter is blind above that limit). Negative comp adds headroom as before.
#  Hooks HETA/HETB in the AE task (K-3 II mod's sites, ported); state in AE grid slot 1439.
#  Development history: research notes, test builds 16-21 (tools in the project folder).
import keystone
GUARD, MGR, MGR_VT, AE_VT = 0x4040B924, 0x40477F78, 0x02A52490, 0x02A47034
GRID, TGT, NMAX = 0x4C, 0x6C68, 1440
SLOT = GRID + 4 * (NMAX - 1)                    # 0x16C8
MAGIC16 = 0x48A1
CLIP, RES = 3249, 256                           # grid saturation (K-3 II value), margin 1 EV
WHITE = CLIP - RES
Z0 = 2271                                       # AE target at 0 EV compensation (body test 16)
LCMIN, LCMAX, DEAD, STEP = -1024, 768, 8, 256   # -4 EV .. +3 EV, 1/32 EV dead band, max 1 EV per update
K_EV, MARGIN = 3.25, 0.4                         # test 21: K 3.25 (20c measured 0.53-0.65 EV with 3.15; ISO 80-400 support 3.25). ISO < 80 loses headroom
KT = round(256 * (K_EV - MARGIN))                # 806
PLIM = 3001                                     # test 21: = Z0 + KT, so the LV limit coincides with the target (20c: p 2973 still linear)
CEILMIN, PLAT, SETTLE, DOWN = 2900, 2, 32, 85   # plateau only near the top; 1/8 EV settled; 1/3 EV darker per step
HETA, HETA_ORIG = 0x024BEDE0, 'mov r1, r0'
HETB, HETB_ORIG = 0x024BF3E4, 'movw r1, #0x6c64'
CAVE = 0x02B10000                               # inside the K-3's largest free run 0x02A767C0..0x02BA0000
HM_A, HM_B, HM_TEXT = CAVE, CAVE + 0x34, CAVE + 0x400   # hm_a is 13 instructions (checked in build)

SRC = f"""
hm_a:                          @ r0 = m, r4 = ae. -> r0 = r1 = m - lc
    push  {{r2-r12, lr}}
    mrs   r12, apsr
    sub   sp, sp, #8
    str   r12, [sp]
    mov   r5, r0
    mov   r6, #0
    bl    compute
    sub   r0, r5, r0
    ldr   r12, [sp]
    add   sp, sp, #8
    msr   apsr_nzcvq, r12
    mov   r1, r0
    pop   {{r2-r12, pc}}
hm_b:                          @ r0 = m, r4 = ae. -> r0 = m - lc, r1 = 0x6C64
    push  {{r2-r12, lr}}
    mrs   r12, apsr
    sub   sp, sp, #8
    str   r12, [sp]
    mov   r5, r0
    mov   r6, #1
    bl    compute
    sub   r0, r5, r0
    ldr   r12, [sp]
    add   sp, sp, #8
    msr   apsr_nzcvq, r12
    movw  r1, #0x6c64
    pop   {{r2-r12, pc}}

compute:                       @ r4 = ae, r5 = m, r6 = path (0 full, 1 apply) -> r0 = lc (0 when inactive)
    push  {{r4-r11, lr}}
    sub   sp, sp, #4
    mov   r0, r4
    bl    ptrok
    bne   c_zero
    ldr   r0, [r4]
    ldr   r1, ={AE_VT:#x}
    cmp   r0, r1
    bne   c_zero
    ldr   r0, [r4, #0xc]
    bl    ptrok
    bne   c_zero
    ldr   r0, [r0, #4]
    cmp   r0, #1              @ centre-weighted
    bne   c_zero
    bl    cells               @ r0 = n
    ldr   r1, ={NMAX - 1}
    cmp   r0, r1
    bhi   c_zero
    mov   r7, r0              @ n
    ldr   r1, ={SLOT:#x}
    ldr   r0, [r4, r1]
    lsr   r2, r0, #16
    ldr   r3, ={MAGIC16:#x}
    cmp   r2, r3
    sxth  r8, r0              @ lc
    movne r8, #0
    ldr   r1, ={LCMIN}
    cmp   r8, r1
    movlt r8, #0
    cmp   r8, #{LCMAX}
    movgt r8, #0
    cmp   r6, #0
    bne   c_ret               @ follow-up path: apply only
    bl    p98                 @ r0 = p, r1 = max (r4 = ae, r7 = n)
    ldr   r2, =-4096
    cmp   r5, r2
    ble   c_ret
    ldr   r2, =8192
    cmp   r5, r2
    bge   c_ret
    ldr   r3, ={TGT:#x}           @ positive compensation (z above Z0): comp moves the target like in the other
    ldr   r3, [r4, r3]            @ modes. Once the LV P98 reaches the LV limit it can't see the highlights any
    ldr   r2, ={Z0}               @ more, so lc is held and the AE adds the rest of the comp on top.
    cmp   r3, r2
    ble   c_rule
    ldr   r2, ={PLIM - DEAD}
    cmp   r0, r2
    bge   c_ret
c_rule:
    sub   r2, r0, r5          @ d = p - m
    ldr   r3, ={KT}
    sub   r3, r3, r2          @ t1 = KT - d
    ldr   r2, ={PLIM}
    sub   r2, r2, r0
    add   r2, r2, r8          @ t2 = lc + PLIM - p
    mov   r9, #0
    cmp   r2, r3
    movlt r3, r2
    movlt r9, #1              @ the LV limit binds
    mov   r0, r3
    ldr   r1, ={LCMIN}
    cmp   r0, r1
    movlt r0, r1
    ldr   r1, ={LCMAX}
    cmp   r0, r1
    movgt r0, r1
    sub   r0, r0, r8          @ dl
    cmp   r9, #1
    bne   c_dl
    cmp   r0, #0
    bge   c_dl
    sub   r2, r5, r8          @ down because of the LV limit: only when settled (|m - lc - z| < SETTLE)
    ldr   r3, ={TGT:#x}
    ldr   r3, [r4, r3]
    sub   r2, r2, r3
    cmp   r2, #{SETTLE}
    bge   c_ret
    cmn   r2, #{SETTLE}
    ble   c_ret
c_dl:
    cmp   r0, #{DEAD}
    blt   c_small
c_move:
    asr   r0, r0, #1
    cmp   r0, #{STEP}
    movgt r0, #{STEP}
    ldr   r1, =-{STEP}
    cmp   r0, r1
    movlt r0, r1
    add   r8, r8, r0
    ldr   r1, ={LCMIN}
    cmp   r8, r1
    movlt r8, r1
    cmp   r8, #{LCMAX}
    movgt r8, #{LCMAX}
    b     c_store
c_small:
    ldr   r1, =-{DEAD}
    cmp   r0, r1
    bgt   c_ret               @ inside the dead band: keep lc
    b     c_move
c_store:
    ldr   r0, ={MAGIC16 << 16:#x}
    lsl   r1, r8, #16
    orr   r0, r0, r1, lsr #16
    ldr   r1, ={SLOT:#x}
    str   r0, [r4, r1]
c_ret:
    mov   r0, r8
    b     c_out
c_zero:
    mov   r0, #0
c_out:
    add   sp, sp, #4
    pop   {{r4-r11, pc}}

cells:                         @ r4 = ae -> r0 = n (W x H from [[ae+8]+4], else 1024; > NMAX -> NMAX)
    push  {{r4, lr}}
    ldr   r0, [r4, #8]
    bl    ptrok
    bne   n_def
    ldr   r0, [r0, #4]
    tst   r0, #1
    bne   n_def
    cmp   r0, #0x40000000
    blo   n_def
    ldr   r1, =0x7FF00000
    cmp   r0, r1
    bhs   n_def
    ldrh  r1, [r0]
    ldrh  r2, [r0, #2]
    cmp   r1, #0
    cmpne r2, #0
    beq   n_def
    ldr   r3, ={NMAX}
    cmp   r1, r3
    cmpls r2, r3
    bhi   n_def
    mul   r0, r1, r2
    cmp   r0, r3
    movhi r0, r3
    pop   {{r4, pc}}
n_def:
    mov   r0, #1024
    pop   {{r4, pc}}

p98:                           @ r4 = ae, r7 = n -> r0 = smallest t with count(v > t) <= n/50, r1 = max. Clobbers r0-r3, r9-r12.
    add   r11, r4, #{GRID:#x}
    mov   r0, #0x80000000
    mov   r1, #0
pm_loop:
    ldr   r12, [r11, r1, lsl #2]
    cmp   r12, r0
    movgt r0, r12
    add   r1, r1, #1
    cmp   r1, r7
    blo   pm_loop
    str   r0, [sp, #-4]!      @ keep max (sp stays 8-aligned again before return)
    sub   sp, sp, #4
    ldr   r0, =1311
    mul   r9, r7, r0
    lsr   r9, r9, #16
    ldr   r10, =-32768
    ldr   r3, =32767
pb_loop:
    sub   r0, r3, r10
    cmp   r0, #1
    bls   pb_done
    add   r2, r3, r10
    asr   r2, r2, #1
    mov   r0, #0
    mov   r1, #0
pb_cnt:
    ldr   r12, [r11, r1, lsl #2]
    cmp   r12, r2
    addgt r0, r0, #1
    add   r1, r1, #1
    cmp   r1, r7
    blo   pb_cnt
    cmp   r0, r9
    movls r3, r2
    movhi r10, r2
    b     pb_loop
pb_done:
    mov   r0, r3
    add   sp, sp, #4
    ldr   r1, [sp], #4
    bx    lr

ptrok:                         @ Z=1 if r0 is 4-aligned and 0x40000000 <= r0 < 0x7FF00000 (r1 clobbered)
    tst   r0, #3
    bxne  lr
    cmp   r0, #0x40000000
    blo   p_bad
    ldr   r1, =0x7FF00000
    cmp   r0, r1
    bhs   p_bad
    cmp   r0, r0
    bx    lr
p_bad:
    cmp   r0, #1
    bx    lr
"""

def build():
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    code = bytes(ks.asm(SRC, HM_A)[0]); assert HM_A + len(code) <= HM_TEXT, hex(len(code))
    assert code[HM_B - HM_A:HM_B - HM_A + 4] == code[0:4], 'hm_b offset'     # both start with the same push
    asm = lambda s, a: bytes(ks.asm(s, a)[0])
    hooks = [(HETA, asm(HETA_ORIG, HETA), asm(f"bl {HM_A:#x}", HETA)),
             (HETB, asm(HETB_ORIG, HETB), asm(f"bl {HM_B:#x}", HETB))]
    return dict(code=code, hooks=hooks)

if __name__ == '__main__':
    b = build(); print(len(b['code']), [(hex(a), o.hex(), n.hex()) for a, o, n in b['hooks']])
