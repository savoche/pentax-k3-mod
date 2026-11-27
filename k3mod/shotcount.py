# K-3 1.43: shutter count in MENU > Firmware Info line ("Ver:1.43 12345").
# Own minimal port of the K-3 II mod's HMENS + hpf_shot_text idea. Hook replaces `bl set_text` in the Firmware-Info
# screen function; the blob builds "<firmware text, max 12 chars> <count>" and calls set_text itself.
import struct, keystone
B=0x02000000
HOOK      = 0x0245F3F8   # K-3: bl 0x026F9788 (set_text) with r0=widget, r1=sp+0xc "Ver:1.43"   (K-3 II 0x0245F710)
SET_TEXT  = 0x026F9788   # K-3 II 0x0270B4BC
CAM_MGR   = 0x024F7B94   # K-3 II 0x024FBFE0 ; counter = **(mgr+0x40)  (as K-3 FUN_026EB2B0 / K-3 II FUN_026FD234)
CAVE      = 0x02AE0000   # free (0xFF) in K-3 1.43, same slot the K-3 II mod uses
SRC = f"""
shot:
    push  {{r4-r8, lr}}
    sub   sp, sp, #40
    mov   r4, r0              @ widget
    mov   r5, r1              @ firmware text
    mov   r6, sp              @ out ptr
    mov   r2, #0
copy:
    cmp   r5, #0
    beq   copied
    cmp   r2, #12
    bge   copied
    ldrb  r3, [r5, r2]
    cmp   r3, #0
    beq   copied
    strb  r3, [r6], #1
    add   r2, r2, #1
    b     copy
copied:
    mov   r3, #0x20
    strb  r3, [r6], #1
    bl    {CAM_MGR:#x}
    bl    ptrok_r0
    bne   bad
    ldr   r0, [r0, #0x40]
    bl    ptrok_r0
    bne   bad
    ldr   r0, [r0]            @ r0 = count
    adr   r7, pow10
    mov   r8, #0              @ started flag
digit:
    ldr   r1, [r7], #4
    cmp   r1, #1
    beq   last
    mov   r2, #0x30
sub10:
    cmp   r0, r1
    blo   sub_done
    sub   r0, r0, r1
    add   r2, r2, #1
    b     sub10
sub_done:
    cmp   r2, #0x30
    movne r8, #1
    cmp   r8, #0
    strbne r2, [r6], #1
    b     digit
last:
    add   r2, r0, #0x30
    strb  r2, [r6], #1
    b     finish
bad:
    mov   r3, #0x3f
    strb  r3, [r6], #1
finish:
    mov   r3, #0
    strb  r3, [r6]
    mov   r0, r4
    mov   r1, sp
    bl    {SET_TEXT:#x}
    add   sp, sp, #40
    pop   {{r4-r8, pc}}
ptrok_r0:                      @ Z=1 if r0 is 4-aligned and 0x40000000 <= r0 < 0x7FFFFF00
    tst   r0, #3
    bxne  lr
    cmp   r0, #0x40000000
    blo   ptr_bad
    ldr   r1, =0x7FFFFF00
    cmp   r0, r1
    bhs   ptr_bad
    cmp   r0, r0
    bx    lr
ptr_bad:
    cmp   r0, #1              @ r0>=0x... or 0: force Z=0 (r0 != 1 here since unaligned/low/high checked)
    bx    lr
pow10:
    .word 1000000000, 100000000, 10000000, 1000000, 100000, 10000, 1000, 100, 10, 1
"""
def build():
    ks=keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    enc,_=ks.asm(SRC, CAVE)
    code=bytes(enc)
    hook=bytes(ks.asm(f"bl {CAVE:#x}", HOOK)[0])
    return code, hook
if __name__=='__main__':
    c,h=build(); print(len(c),'bytes, hook',h.hex())
