# K-3 1.43: blinking focus peaking in Live View (feature `peakblink`; idea and mechanism from the K-3 II mod's
# PKBLK, own implementation). K-3 peaking is not an overlay: it switches the ISP's edge enhancement to a
# stronger parameter set (edges added to the luminance), so it has no colour. Blinking makes it easier to see.
# The peaking getter 0x024DFB0C (`ldrb r0,[r0,#0xd4]; bx lr`, LV parameter block) has exactly three callers in
# the image-tuning service: row select 0x024BA32C, change detection 0x024BA90C, edge unit 0x024D6770.
# Hook: its first word -> `b pkb`. pkb returns the original value, except while live (+0x92) with peaking on,
# where every other HALF ms half-period it returns 0. The firmware's own change detection reloads the edge set,
# exactly as when the user toggles peaking. Time: tk_get_otm wrapper 0x024C406C (K-3 II 0x024C4768).
# Recording / RAW development run with +0x92 == 0 and always get the original value. No RAM state.
import keystone
GETTER = 0x024DFB0C
GETTER_ORIG = bytes.fromhex('d400d0e5')          # ldrb r0, [r0, #0xd4]
GET_OTM = 0x024C406C
CAVE = 0x02B14000                                # free (0xFF) in 1.43
HALF = 250                                       # ms on / ms off
MAGIC, SHIFT = 0x10624DD3, 36                    # t // 250 = (t * MAGIC) >> 36 for every 32-bit t

SRC = f"""
pkb:                           @ r0 = LV parameter block -> r0 = peaking value (AAPCS, like the original getter)
    ldrb  r1, [r0, #0xd4]
    cmp   r1, #0
    beq   p_ret1
    ldrb  r2, [r0, #0x92]
    cmp   r2, #0
    beq   p_ret1
    push  {{r4, lr}}
    sub   sp, sp, #8
    mov   r4, r1
    mov   r0, sp
    bl    {GET_OTM:#x}         @ SYSTIM {{hi, lo}} in ms
    cmp   r0, #0
    movne r0, r4
    bne   p_out
    ldr   r0, [sp, #4]
    ldr   r1, ={MAGIC:#x}
    umull r2, r3, r0, r1
    lsr   r3, r3, #{SHIFT - 32}
    tst   r3, #1
    movne r0, #0
    moveq r0, r4
p_out:
    add   sp, sp, #8
    pop   {{r4, pc}}
p_ret1:
    mov   r0, r1
    bx    lr
"""


def build():
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    code = bytes(ks.asm(SRC, CAVE)[0])
    hook = bytes(ks.asm(f'b {CAVE:#x}', GETTER)[0])
    return dict(code=code, hooks=[(GETTER, GETTER_ORIG, hook)])
