# K-3 1.43: choose the main face with the AF-frame toggle button (Face Detection AF mode).
#  KEY hook  0x02323BE4  'bne 0x02322EA8' (key 0x13, field mode not 4/6 -> drop)  ->  'bne KEYCAVE'
#            KEYCAVE: field mode == 2 -> increment request counter in the state block; always exits via the drop path.
#  MAIN hook 0x02651578  'bl 0x027C8430' (main-face index getter, ldrh [r0,#0x3e])  ->  'bl SEL'
#            SEL (LV task, r7 = lvs): handles a pending request (next face to the right of the current main face,
#            wrapping to the leftmost), then follows the chosen face frame by frame (nearest centre within one face
#            size). Lost / fewer than 2 faces -> camera's own choice again.
#  State block lvs+0x8354 (24 B, spare bytes of face-list entry 0; K-3 II author used the same spot, lvs+0x83F8):
#     +0 chk = (+4 ^ +8 ^ +0xC) ^ MAGIC, +4 ctl (bit0 active, bits 8-15 last seen request, bits 16-23 missed
#     frames), +8 cx | cy<<16,
#     +0xC w | h<<16 (chosen face), +0x10 request counter (written by the key cave, not covered by chk).
import keystone
from . import lvs as D
KEY_HOOK, DROP = 0x02323BE4, 0x02322EA8
MAIN_HOOK, MAIN_GET = 0x02651578, 0x027C8430
REC, REC_STRIDE = 0x9D34, 0x3C
BLK, MAGIC = 0x8354, 0x5E1EC7ED
HOLD = 20                  # frames the chosen face may be missing before falling back
CAVE = 0x02AA1000          # free 4 KB-aligned area in K-3 1.43 (checked by the builder)
KEYCAVE = CAVE
SEL = CAVE + 0x80
KEY_SRC = f"""
keycave:
    cmp   r0, #2
    bne   {DROP:#x}
    ldr   r1, ={D.GUARD:#x}
    ldr   r1, [r1]
    tst   r1, #1
    beq   {DROP:#x}
    ldr   r1, ={D.MGR:#x}
    ldr   r1, [r1, #0x14]
    tst   r1, #3
    bne   {DROP:#x}
    cmp   r1, #0x40000000
    blo   {DROP:#x}
    ldr   r2, =0x7FF00000
    cmp   r1, r2
    bhs   {DROP:#x}
    ldr   r2, [r1]
    ldr   r3, ={D.LVS_VT:#x}
    cmp   r2, r3
    bne   {DROP:#x}
    ldr   r2, ={BLK+0x10:#x}
    ldr   r3, [r1, r2]
    add   r3, r3, #1
    str   r3, [r1, r2]
    b     {DROP:#x}
"""
SEL_SRC = f"""
sel:                            @ r0 = detector result object, r7 = lvs. Returns main-face index in r0.
    push  {{r4-r11, lr}}
    sub   sp, sp, #16           @ [sp]=n [sp+4]=m
    ldrh  r5, [r0, #0x3e]       @ m (camera's choice)
    ldrh  r6, [r0, #0x3c]       @ n
    str   r5, [sp, #4]
    tst   r7, #3
    bne   ret_m
    cmp   r7, #0x40000000
    blo   ret_m
    ldr   r1, =0x7FF00000
    cmp   r7, r1
    bhs   ret_m
    cmp   r6, #16
    movhi r6, #16
    str   r6, [sp]
    ldr   r1, ={BLK:#x}
    add   r8, r7, r1            @ r8 = state block
    ldr   r9, [r8, #4]          @ ctl
    ldr   r10, [r8, #8]         @ target centre
    ldr   r11, [r8, #0xc]       @ target size
    eor   r3, r9, r10
    eor   r3, r3, r11
    ldr   r2, ={MAGIC:#x}
    eor   r3, r3, r2
    ldr   r2, [r8]
    cmp   r3, r2
    beq   st_ok
    ldr   r9, [r8, #0x10]       @ fresh state: inactive, seen = current request
    and   r9, r9, #0xff
    lsl   r9, r9, #8
    mov   r10, #0
    mov   r11, #0
st_ok:
    cmp   r6, #2
    blo   few                   @ fewer than two faces: no selecting, but keep following (hold)
    cmp   r5, r6
    movhs r5, #0                @ defensive: m out of range (only used as 'current'; untouched m is returned otherwise)
    ldr   r3, [r8, #0x10]
    and   r3, r3, #0xff
    ubfx  r2, r9, #8, #8
    cmp   r3, r2
    beq   no_req
    bic   r9, r9, #0xff00
    orr   r9, r9, r3, lsl #8    @ seen = request
    mov   r4, r5                @ current = camera's choice ...
    tst   r9, #1
    beq   have_cur
    bl    nearest               @ ... or the followed face (r0 = idx or 0xff)
    cmp   r0, r6
    movlo r4, r0
have_cur:
    mov   r0, r4
    bl    centre                @ r1 = cx, r2 = cy
    mov   r12, r1               @ current cx
    mvn   r2, #0                @ best cx (right of current)
    mvn   r3, #0                @ best idx
    mvn   lr, #0                @ min cx (wrap)
    str   lr, [sp, #8]          @ min idx
    mov   r0, #0
nx_loop:
    cmp   r0, r6
    bhs   nx_done
    cmp   r0, r4
    beq   nx_next
    push  {{r0, r2, r3, r12, lr}}
    bl    centre
    mov   r1, r1
    str   r1, [sp, #20+12]      @ scratch slot [orig sp+12] = this cx
    pop   {{r0, r2, r3, r12, lr}}
    ldr   r1, [sp, #12]
    cmp   r1, r12
    bls   nx_min
    cmp   r1, r2
    movlo r2, r1
    movlo r3, r0
nx_min:
    cmp   r1, lr
    movlo lr, r1
    strlo r0, [sp, #8]
nx_next:
    add   r0, r0, #1
    b     nx_loop
nx_done:
    cmn   r3, #1
    ldreq r3, [sp, #8]
    cmp   r3, r6
    bhs   deact
    mov   r0, r3
    bl    set_target            @ r10/r11 = centre/size of r0
    orr   r9, r9, #1
    bic   r9, r9, #0xff0000     @ missed = 0
    mov   r5, r3
    b     store
few:                            @ n < 2: consume a pending request, keep following if active
    ldr   r3, [r8, #0x10]
    and   r3, r3, #0xff
    bic   r9, r9, #0xff00
    orr   r9, r9, r3, lsl #8
    tst   r9, #1
    beq   store_m
    cmp   r6, #0
    beq   miss
    b     track
no_req:
    tst   r9, #1
    beq   store_m
track:
    bl    nearest               @ r0 = idx (0xff = none), r1 = distance
    cmp   r0, r6
    bhs   miss
    lsr   r2, r11, #16          @ limit = max(w, h, 16) of the followed face
    uxth  r3, r11
    cmp   r3, r2
    movhi r2, r3
    cmp   r2, #16
    movlo r2, #16
    cmp   r1, r2
    bhi   miss
    bic   r9, r9, #0xff0000     @ found: missed = 0
    mov   r5, r0
    bl    set_target
    b     store
miss:                           @ chosen face not in this frame: hold up to HOLD frames, camera's choice meanwhile
    add   r9, r9, #0x10000
    ubfx  r2, r9, #16, #8
    cmp   r2, #{HOLD}
    bls   store_m
deact:
    bic   r9, r9, #1
    bic   r9, r9, #0xff0000
store_m:
    ldr   r5, [sp, #4]
store:
    str   r9, [r8, #4]
    str   r10, [r8, #8]
    str   r11, [r8, #0xc]
    eor   r3, r9, r10
    eor   r3, r3, r11
    ldr   r2, ={MAGIC:#x}
    eor   r3, r3, r2
    str   r3, [r8]
    mov   r0, r5
    b     out
ret_m:
    ldr   r0, [sp, #4]
out:
    add   sp, sp, #16
    pop   {{r4-r11, pc}}

centre:                         @ r0 = idx -> r1 = cx, r2 = cy (clamped to 0xffff); keeps r0
    ldr   r1, ={REC:#x}
    add   r1, r7, r1
    mov   r2, #{REC_STRIDE:#x}
    mla   r1, r0, r2, r1
    ldr   r2, [r1, #8]          @ W
    ldr   r3, [r1]              @ X
    add   r3, r3, r2, lsr #1
    ldr   r2, [r1, #0xc]        @ H
    ldr   r1, [r1, #4]          @ Y
    add   r2, r1, r2, lsr #1
    mov   r1, r3
    ldr   r3, =0xffff
    cmp   r1, r3
    movhi r1, r3
    cmp   r2, r3
    movhi r2, r3
    bx    lr

set_target:                     @ r0 = idx -> r10 = cx|cy<<16, r11 = w|h<<16 (clamped); keeps r0, r3
    push  {{r0, r3, lr}}
    bl    centre
    orr   r10, r1, r2, lsl #16
    ldr   r1, ={REC:#x}
    add   r1, r7, r1
    mov   r2, #{REC_STRIDE:#x}
    mla   r1, r0, r2, r1
    ldr   r2, [r1, #8]
    ldr   r1, [r1, #0xc]
    ldr   r3, =0xffff
    cmp   r2, r3
    movhi r2, r3
    cmp   r1, r3
    movhi r1, r3
    orr   r11, r2, r1, lsl #16
    pop   {{r0, r3, pc}}

nearest:                        @ -> r0 = index of face nearest to target r10 (L1 distance), r1 = distance; 0xff if n=0
    push  {{r4, r5, r6, lr}}
    mov   r4, #0xff             @ best idx
    mvn   r5, #0                @ best dist
    mov   r6, #0                @ i
nr_loop:
    ldr   r0, [sp, #16]         @ n (caller frame [sp])
    cmp   r6, r0
    bhs   nr_done
    mov   r0, r6
    bl    centre
    uxth  r3, r10
    subs  r1, r1, r3
    rsbmi r1, r1, #0
    lsr   r3, r10, #16
    subs  r2, r2, r3
    rsbmi r2, r2, #0
    add   r1, r1, r2
    cmp   r1, r5
    movlo r5, r1
    movlo r4, r6
    add   r6, r6, #1
    b     nr_loop
nr_done:
    mov   r0, r4
    mov   r1, r5
    pop   {{r4, r5, r6, pc}}
"""
def build():
    ks=keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    key=bytes(ks.asm(KEY_SRC, KEYCAVE)[0]); assert len(key)<=0x80, len(key)
    sel=bytes(ks.asm(SEL_SRC, SEL)[0])
    hk_key=bytes(ks.asm(f"bne {KEYCAVE:#x}", KEY_HOOK)[0]); hk_key_o=bytes(ks.asm(f"bne {DROP:#x}", KEY_HOOK)[0])
    hk_main=bytes(ks.asm(f"bl {SEL:#x}", MAIN_HOOK)[0]); hk_main_o=bytes(ks.asm(f"bl {MAIN_GET:#x}", MAIN_HOOK)[0])
    return dict(key=key, sel=sel, hooks=[(KEY_HOOK,hk_key_o,hk_key),(MAIN_HOOK,hk_main_o,hk_main)])
if __name__=='__main__':
    b=build(); print('keycave',len(b['key']),'sel',len(b['sel']), [(hex(a),o.hex(),n.hex()) for a,o,n in b['hooks']])
