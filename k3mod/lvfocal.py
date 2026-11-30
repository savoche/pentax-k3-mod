# K-3 1.43: show the SR focal length (and, if ZOOM=True, the lens-reported focal length for lenses with contacts) ("50mm") in Live View when the lens doesn't report one (lens type 0..2).
# Own port of the K-3 II mod's HLVF + lvf_stub/lvf_text (c5_menu3.c). Uses the Live View text field that the firmware
# only fills in debug mode (function 0x0230CAA8; K-3 II 0x0230CD88).
import keystone
HOOK      = 0x0230CAFC   # beq 0x0230CC14 (debug flag == 0)  -> beq STUB        (K-3 II 0x0230CDDC)
TAIL      = 0x0230CC14   # original non-debug continuation                       (K-3 II 0x0230CEF4)
LENS_TYPE = 0x026E340C   # lens type (item 1 of lens data)                       (K-3 II 0x026F5038)
LV_LOW    = 0x026E55E8   # setting 0x8d == 1                                     (K-3 II 0x026F7214)
SET_GET   = 0x026F0200   # settings getter (store, id, slot)                     (K-3 II 0x02701EF4)
SET_TEXT  = 0x026F9788   #                                                       (K-3 II 0x0270B4BC)
FOCAL_TAB = 0x02A37366   # u16[38] 8..2000 mm                                    (K-3 II 0x02A56196)
LD_CTOR   = 0x026D9E98   # lens-data block constructor (block on stack, 0x88 B)  (K-3 II 0x026EB764)
LD_FILL   = 0x026E3404   # fill block from camera: ldr r0,[r0,#0x38]; b ...      (K-3 II 0x026F5030)
LD_ITEM   = 0x026DA13C   # item(block, n)                                        (K-3 II 0x026EBA08)
LD_DTOR   = 0x026DA128   #                                                       (K-3 II 0x026EB9F4)
LENS_MM100= 0x026DAF90   # focal length from lens data, mm*100, 0 if none        (K-3 II 0x026EC798)
STUB      = 0x02AE0200   # same 4 KB slot as the shutter count (0x02AE0000..0x02AE012B used)
ZOOM_ASM = f"""
lens_rep:                       @ lens reports its own focal length: read it (mm*100) from a lens-data block
    sub   sp, sp, #0x88
    mov   r0, sp
    bl    {LD_CTOR:#x}
    mov   r0, r6
    mov   r1, sp
    bl    {LD_FILL:#x}
    mov   r0, #0
    mov   r1, sp
    bl    {LENS_MM100:#x}
    mov   r7, r0
    mov   r0, sp
    bl    {LD_DTOR:#x}
    add   sp, sp, #0x88
    mov   r0, r7
    cmp   r0, #0
    beq   NOMM                  @ 0 = lens gives no focal length
    ldr   r1, =999900           @ sanity: below 9999 mm
    cmp   r0, r1
    bhi   NOMM
    add   r0, r0, #50           @ round to whole mm: (v + 50) / 100 by subtraction
    mov   r1, #0
div100:
    cmp   r0, #100
    blo   div_done
    sub   r0, r0, #100
    add   r1, r1, #1
    b     div100
div_done:
    mov   r0, r1
    cmp   r0, #0
    beq   NOMM
    b     have_mm
"""
def src(zoom, loop=None, texts=(), focal=True):
  """loop: the focusloop module (or None). With it, the loop logic runs on every refresh and its status
  ("SER #n", "END") is appended to the focal length (or shown alone when there is no focal length).
  texts: more appenders, each the address of a function r0 = out -> r0 = new end (AAPCS), called after the loop's."""
  ZOOMSRC = ZOOM_ASM if zoom else ""
  apps = ([loop.FLTEXT] if loop else []) + list(texts)
  assert focal or apps, 'focal=False (test builds) needs status text'
  SKIP = "" if focal else "    b     nomm                  @ test build: status text only, no focal length\n"
  BUF = 64 if texts else 32 if loop else 16
  TICK = f"""    mov   r0, r4
    bl    {loop.FLTICK:#x}        @ focusloop logic (needs no focal length)
""" if loop else ""
  APPEND = "".join(f"""    mov   r0, r7
    bl    {a:#x}        @ append status text
    mov   r7, r0
""" for a in apps)
  NOMMSRC = (f"""
nomm:                           @ no focal length: show the status text alone, if any
    mov   r0, sp
""" + "".join(f"""    bl    {a:#x}
""" for a in apps) + f"""    cmp   r0, sp
    beq   ret0
    sub   r7, r0, #1            @ drop the leading space
    mov   r1, sp
nm_mv:
    cmp   r1, r7
    ldrblo r2, [r1, #1]
    strblo r2, [r1], #1
    blo   nm_mv
    b     term
""") if apps else ""
  return (f"""
stub:
    mov   r0, r6
    mov   r1, r8
    bl    lvf_text
    cmp   r0, #0
    movne r1, #1
    strne r1, [sp, #0x28]
    cmp   r0, #2
    moveq r7, #1
    mvneq r4, #95
    b     {TAIL:#x}

lvf_text:                      @ r0 = LV screen, r1 = text widget -> 0 none, 1 show, 2 show + 96 px higher
    push  {{r4-r10, lr}}
    sub   sp, sp, #{BUF}
    mov   r4, r0
    mov   r5, r1
    ldrb  r0, [r4, #0xf0]
    cmp   r0, #1
    cmpne r0, #5
    bne   ret0
{TICK}    ldrb  r0, [r4, #0xf1]
    cmp   r0, #0
    bne   ret0
    cmp   r5, #0
    beq   ret0
    ldr   r6, [r4, #0xb4]       @ camera object
    cmp   r6, #0
    beq   ret0
{SKIP}    mov   r0, r6
    bl    {LENS_TYPE:#x}
    cmp   r0, #2
    bhi   {'lens_rep' if zoom else 'NOMM'}
    ldr   r0, [r6, #0xc]        @ settings store
    cmp   r0, #0
    beq   NOMM
    mov   r1, #0x94
    mov   r2, #0xff
    bl    {SET_GET:#x}
    and   r0, r0, #0xff
    cmp   r0, #38
    bhs   NOMM
    ldr   r1, =FOCAL_TAB_ADDR
    add   r1, r1, r0, lsl #1
    ldrh  r0, [r1]              @ mm
have_mm:
    mov   r7, sp                @ text buffer
    mov   r8, #0                @ leading digit seen
    mov   r9, #1000
    bl    digit
    mov   r9, #100
    bl    digit
    mov   r9, #10
    bl    digit
    add   r0, r0, #0x30
    strb  r0, [r7], #1
    mov   r0, #0x6d
    strb  r0, [r7], #1
    strb  r0, [r7], #1
{APPEND}term:
    mov   r0, #0
    strb  r0, [r7]
    @ same text already in widget? glyph vector [w+0x24, w+0x28), glyph = font_tab[c-0x20], font = vt[0xcc](w)
    ldr   r0, [r5]
    ldr   r3, [r0, #0xcc]
    mov   r0, r5
    blx   r3
    ldr   r3, [r0, #4]          @ font_tab
    ldr   r1, [r5, #0x24]       @ b
    ldr   r2, [r5, #0x28]       @ e
    mov   r7, sp
cmp_loop:
    ldrb  r0, [r7], #1
    cmp   r0, #0
    beq   cmp_end
    cmp   r1, r2
    beq   differ
    sub   r0, r0, #0x20
    ldr   r0, [r3, r0, lsl #2]
    ldr   r10, [r1], #4
    cmp   r0, r10
    bne   differ
    b     cmp_loop
cmp_end:
    cmp   r1, r2
    beq   same
differ:
    mov   r0, r5
    mov   r1, sp
    bl    {SET_TEXT:#x}
same:
    mov   r0, r6
    bl    {LV_LOW:#x}
    cmp   r0, #0
    bne   ret2
    ldrb  r0, [r4, #0x137]
    cmp   r0, #1
    beq   ret2
    mov   r0, #1
    b     out
ret2:
    mov   r0, #2
    b     out
ret0:
    mov   r0, #0
out:
    add   sp, sp, #{BUF}
    pop   {{r4-r10, pc}}

{ZOOMSRC}
digit:                          @ r0 = value, r9 = power of ten, r7 = out, r8 = lead flag
    mov   r2, #0x30
d_loop:
    cmp   r0, r9
    blo   d_done
    sub   r0, r0, r9
    add   r2, r2, #1
    b     d_loop
d_done:
    cmp   r2, #0x30
    movne r8, #1
    cmp   r8, #0
    strbne r2, [r7], #1
    bx    lr
{NOMMSRC}""").replace('FOCAL_TAB_ADDR', f'{FOCAL_TAB:#x}').replace('NOMM', 'nomm' if apps else 'ret0')

def build(zoom=False, loop=None, texts=(), focal=True):
    ks=keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    code=bytes(ks.asm(src(zoom, loop, texts, focal), STUB)[0])
    hook=bytes(ks.asm(f"beq {STUB:#x}", HOOK)[0])
    orig=bytes(ks.asm(f"beq {TAIL:#x}", HOOK)[0])
    return code, hook, orig
if __name__=='__main__':
    for z in (False,True):
        c,h,o=build(z); print('zoom' if z else 'manual-only',len(c),'bytes; hook',o.hex(),'->',h.hex())
