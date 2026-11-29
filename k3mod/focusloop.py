"""focusloop: automatic focus-bracketing series in Live View (K-3 1.43).

RAW/Fx in Live View (with an assignment the LV screen ignores) toggles the loop on/off. Take the first shot
yourself; then the camera steps focus toward infinity by one depth-of-focus step (N = F x 0.03 x K lens pulses)
and fires the next shot by itself, until the lens reaches the far end (the frame at the end is still taken) or
RAW/Fx is pressed again. Status is appended to the lvfocal Live View text: "SER #<steps>" and "END".

How (details in docs/features.md):
- After each shot (shutter count changes) the LV text hook starts one LV AF (CamAfStart, as the LV screen does);
  the CAF state-machine hook turns that run into one step. If the run doesn't start within TMO refreshes the AF
  is stopped and requested again (the camera sometimes drops a start right after a shot).
- One refresh after the step: CamAfStop and "shot wanted". The release-control task's wait goes through a wrapper:
  while the loop is on it waits POLL ticks instead of forever and raises the task's own release event 0x200
  ("S2 without S1", what the IR remote raises) when a shot is wanted. AF runs during our release are reported
  as finished without moving, so focus stays where the step left it.
- State lives in inert spare bytes of the LV service object (lvs+0x8368..0x836D).
"""
import keystone
GUARD, MGR, LVS_VT = 0x40419E30, 0x404801B8, 0x02A3FB54
CAF_OFF, CAF_VT, DRV_VT = 0x96AC, 0x02A429C4, 0x02A3AEAC
KEY_HOOK, DROP = 0x023239B8, 0x02322EA8
STEP_HOOK, SM_WRAP = 0x02788890, 0x027882C4
MOVE = 0x02785C94
FXGET = 0x026E8CA0
ST = 0x8368
PHASE = 0x5354            # private SM state while our move runs (SM states are 1,2,8,0x10,0x20,0x40,0x80)
N, SPEED = 100, 15000     # pulses per step; speed as the camera's own final approach (0x3A98)
DIR = 1                   # 1 = toward far (body test 11b: 0 steps toward near)
CAVE = 0x02AA1800         # inside the free 4 KB at 0x02AA1000 (face selection uses 0x02AA1000..0x02AA139B)
STEPN = 0x02AA1F00        # helper: r0 = caf, r1 = lvs -> r0 = step in pulses (clobbers r0-r3)
APGET = 0x026E7B0C        # (cam) -> F-number x 10, as shown in the LV info line
FCACHE = 0x836C           # u16 in lvs: bits 0..9 F x 10, bits 10..15 last shutter count (low 6 bits)
CAM_MGR = 0x024F7B94      # camera manager; shutter count = **(mgr+0x40)
CAMSTART, CAMSTOP = 0x026CE6B4, 0x026CDD8C   # (camctl, req, flag) / (camctl)
FIELDMODE = 0x026E5178    # (cam, 0) -> AF area mode
SERIESF = 0x02AA1C00      # series logic (called by the LV text hook)
MODE_SER, MODE_REQ, MODE_FLY = 0x5B, 0x5C, 0x5D
NMIN, NMAX, NDEF = 5, 2000, 100
F10MIN, F10MAX = 7, 990
KEYCAVE, STEP = CAVE, CAVE + 0x100
TMO = 12                  # refreshes without a started step before a retry
FLTICK = 0x02AE0E00      # fl_tick(page): loop logic, called by lvfocal's text code
FLTEXT = 0x02AE0E80      # fl_text(out) -> end: appends the status text
REL = 0x02AE0C00          # release-task wait wrapper (in the free LV-text area 0x02AE0200..0x02AE0FFF, after the text code)
REL_HOOK = 0x02554D74     # release task body: bl 0x026FA6D4 (wait obj+0x88, mask 0x60B, out sp+0x48, timeout [0x02A357EC] = -1)
WAITF, SETEV = 0x026FA6D4, 0x026FA698
EV_REL = 0x200            # 'S2 without S1' release event (what the IR remote raises via 0x025542B0)
POLL = 10                 # wait timeout in ticks (~ms) while the loop is armed

LVS_FIND = f"""
    ldr   r1, ={GUARD:#x}
    ldr   r1, [r1]
    tst   r1, #1
    beq   {{fail}}
    ldr   r1, ={MGR:#x}
    ldr   r5, [r1, #0x14]
    tst   r5, #3
    bne   {{fail}}
    cmp   r5, #0x40000000
    blo   {{fail}}
    ldr   r1, =0x7FF00000
    cmp   r5, r1
    bhs   {{fail}}
    ldr   r1, [r5]
    ldr   r2, ={LVS_VT:#x}
    cmp   r1, r2
    bne   {{fail}}
"""
KEY_SRC = f"""
keycave:
    push  {{r5}}
{LVS_FIND.format(fail='k_out')}
    add   r5, r5, #0x8300
    ldrb  r1, [r5, #0x68]
    tst   r1, #1
    beq   k_on                @ off -> SERIES
    tst   r1, #2              @ on -> off; stop our AF if one is pending
    beq   k_off
    ldr   r0, [r4, #8]        @ camctl
    cmp   r0, #0
    blne  {CAMSTOP:#x}
k_off:
    mov   r1, #0
    strb  r1, [r5, #0x68]
    strb  r1, [r5, #0x69]     @ also cancels a pending release request
    b     k_out
k_on:
    mov   r2, #{MODE_SER}
    strb  r2, [r5, #0x69]
    mov   r1, #9              @ armed + baseline
    strb  r1, [r5, #0x68]
    mov   r1, #0
    strb  r1, [r5, #0x6a]     @ count
    strb  r1, [r5, #0x6b]     @ END + held
k_out:
    pop   {{r5}}
    b     {DROP:#x}
"""
STEP_SRC = f"""
step:
    push  {{r4-r8, lr}}
    mov   r4, r0              @ caf
{LVS_FIND.format(fail='orig')}
    ldr   r1, ={CAF_OFF:#x}
    ldr   r1, [r5, r1]
    cmp   r1, r4
    bne   orig
    add   r6, r5, #0x8300     @ state at r6+0x68
    add   r7, r4, #0x4500
    ldrh  r0, [r7, #0x46]     @ SM state
    ldr   r1, ={PHASE:#x}
    cmp   r0, r1
    beq   waiting
    ldrb  r1, [r6, #0x68]
    ldrb  r2, [r6, #0x69]
    tst   r1, #1
    beq   orig
    cmp   r2, #{MODE_REQ}
    cmpne r2, #{MODE_FLY}
    bne   not_held
    cmp   r0, #1
    beq   hold                @ our release in progress: keep focus where the step left it
    b     orig
not_held:
    cmp   r2, #{MODE_SER}
    bne   orig
    tst   r1, #2              @ only the AF runs we requested
    beq   orig
    cmp   r0, #1
    beq   st1
    ldrb  r3, [r6, #0x6b]     @ our run, but not at SM state 1: note t = 6 if nothing seen yet
    tst   r3, #0xf0
    orreq r3, r3, #0x60
    strbeq r3, [r6, #0x6b]
    b     orig
st1:
    ldr   r1, =0x4548
    ldrb  r1, [r4, r1]
    cmp   r1, #4
    movhi r2, #5
    addls r2, r1, #1          @ t = start type + 1 (max 5)
    ldrb  r3, [r6, #0x6b]
    and   r3, r3, #0x0f
    orr   r3, r3, r2, lsl #4
    strb  r3, [r6, #0x6b]
    cmp   r1, #2
    beq   go                  @ start type 2 -> normal scan
    cmp   r1, #0
    bne   orig                @ type 1 (run to stop first) etc.: camera
    ldr   r2, =0x454C         @ type 0: normal scan unless movie (0x454C && 0x24E4), as the wrapper 0x027882C4
    ldrb  r2, [r4, r2]
    cmp   r2, #0
    beq   go
    ldr   r2, =0x24E4
    ldrb  r2, [r4, r2]
    cmp   r2, #0
    bne   orig
go:
    sub   sp, sp, #8
    mov   r1, #0
    str   r1, [sp]            @ ramp 0
    mov   r1, #1
    str   r1, [sp, #4]        @ logReset 1
    mov   r0, r4
    mov   r1, r5
    bl    {STEPN:#x}
    mov   r2, r0              @ pulses from depth of focus
    mov   r0, r4
    mov   r1, #{DIR}           @ 1 = toward far
    ldr   r3, ={SPEED:#x}
    bl    {MOVE:#x}
    add   sp, sp, #8
    ldr   r1, ={PHASE:#x}
    strh  r1, [r7, #0x46]
    ldrb  r1, [r6, #0x6b]
    orr   r1, r1, #0x80       @ t + 8: stepped
    strb  r1, [r6, #0x6b]
    b     done
hold:
    mov   r0, #1
    mov   r1, #0
    strh  r0, [r7, #0x46]     @ SM state 1 (idle), as after the camera's finish
    ldr   r2, =0x455A
    strb  r0, [r4, r2]        @ success
    ldr   r2, =0x4553
    strb  r1, [r4, r2]
    ldr   r2, =0x454D
    strb  r1, [r4, r2]        @ run no longer active
    ldr   r2, =0x454F
    strb  r1, [r4, r2]        @ no return-move branch in the post-AF step
    ldr   r2, =0x4558
    strb  r1, [r4, r2]
    ldr   r2, =0x4552
    strb  r0, [r4, r2]        @ report now (loop calls 0x02785BF0 right after us)
    b     done
waiting:
    ldr   r1, =0x4554
    ldrb  r1, [r4, r1]
    cmp   r1, #0
    beq   done
    mov   r0, #1
    mov   r1, #0
    strh  r0, [r7, #0x46]     @ SM state 1 (idle), as after the camera's finish
    ldr   r2, =0x455A
    strb  r0, [r4, r2]        @ success
    ldr   r2, =0x4553
    strb  r1, [r4, r2]
    ldr   r2, =0x454D
    strb  r1, [r4, r2]        @ run no longer active
    ldr   r2, =0x454F
    strb  r1, [r4, r2]        @ no return-move branch in the post-AF step
    ldr   r2, =0x4558
    strb  r1, [r4, r2]
    ldr   r2, =0x4552
    strb  r0, [r4, r2]        @ report now (loop calls 0x02785BF0 right after us)
    ldr   r2, =0x4563
    ldrb  r1, [r4, r2]        @ end stop reported (msg 0x01150003)?
    cmp   r1, #0
    bne   at_end
    add   r2, r4, #0x4500
    ldrh  r1, [r2, #0x42]     @ pulses moved (last frame sample)
    tst   r1, #0x8000
    rsbne r1, r1, #0x10000
    mov   r8, r1
    mov   r0, r4
    mov   r1, r5
    bl    {STEPN:#x}
    cmp   r8, r0, lsr #1      @ moved < half the step -> END
    blo   at_end
    ldrb  r1, [r6, #0x6b]
    bic   r1, r1, #1
    orr   r1, r1, #2
    strb  r1, [r6, #0x6b]     @ clear END, step finished
    ldrb  r1, [r6, #0x6a]
    cmp   r1, #0xff
    addlo r1, r1, #1
    strb  r1, [r6, #0x6a]
    b     done
at_end:
    ldrb  r1, [r6, #0x6b]
    orr   r1, r1, #3
    strb  r1, [r6, #0x6b]     @ END (not counted), step finished
done:
    mov   r0, #1
    pop   {{r4-r8, pc}}
orig:
    mov   r0, r4
    pop   {{r4-r8, lr}}
    b     {SM_WRAP:#x}
"""
STEPN_SRC = f"""
stepn:
    add   r1, r1, #0x8300
    ldrh  r3, [r1, #0x6c]     @ F x 10 (cached by the LV text, bits 0..9)
    lsl   r3, r3, #22
    lsr   r3, r3, #22
    add   r1, r0, #0x2400
    ldrh  r1, [r1, #0xee]     @ K
    cmp   r3, #0
    cmpne r1, #0
    moveq r0, #{NDEF}
    bxeq  lr
    mul   r2, r3, r1
    add   r2, r2, r2, lsl #1  @ x3
    ldr   r1, =0x10624DD3     @ /1000 (exact for 32-bit unsigned)
    umull r3, r0, r2, r1
    lsr   r0, r0, #6
    cmp   r0, #{NMIN}
    movlo r0, #{NMIN}
    ldr   r1, ={NMAX}
    cmp   r0, r1
    movhi r0, r1
    bx    lr
"""
SERIES_SRC = f"""
series:                        @ r0 = page (LV screen), r1 = lvs (validated). Clobbers r0-r3, ip.
    push  {{r4-r8, lr}}
    sub   sp, sp, #8
    mov   r4, r0
    mov   r2, #1
    strb  r2, [sp, #2]        @ exit code (1 = not armed)
    add   r5, r1, #0x8300     @ state at r5+0x68
    ldrh  r6, [r5, #0x6c]     @ cache u16
    ldr   r0, [r4, #0xb4]     @ cam
    cmp   r0, #0
    beq   s_fkeep
    bl    {APGET:#x}          @ F-number x 10 as displayed
    cmp   r0, #{F10MIN}
    movlo r0, #0
    ldr   r1, ={F10MAX}
    cmp   r0, r1
    movhi r0, #0
    lsr   r6, r6, #10
    lsl   r6, r6, #10
    orr   r6, r6, r0
s_fkeep:
    ldrb  r7, [r5, #0x68]     @ flags
    ldrb  r1, [r5, #0x69]
    tst   r7, #1
    beq   s_cache
    sub   r1, r1, #{MODE_SER}
    cmp   r1, #2              @ SER / REQ / FLY
    bhi   s_cache
    mov   r0, #2
    strb  r0, [sp, #2]
    ldr   r8, [r4, #8]        @ camctl
    tst   r8, #3
    bne   s_cache
    cmp   r8, #0x40000000
    blo   s_cache
    ldr   r1, =0x7FF00000
    cmp   r8, r1
    bhs   s_cache
    mov   r0, #3
    strb  r0, [sp, #2]
    bl    {CAM_MGR:#x}        @ shutter count = **(mgr+0x40)
    bl    s_ptrok
    bne   s_cache
    ldr   r0, [r0, #0x40]
    bl    s_ptrok
    bne   s_cache
    ldr   r0, [r0]
    and   r0, r0, #0x3f       @ low 6 bits
    str   r0, [sp, #4]        @ sc
    tst   r7, #8              @ baseline after switching on
    beq   s_nobase
    bic   r7, r7, #8
    mov   r0, #4
    strb  r0, [sp, #2]
    b     s_setsc
s_nobase:
    tst   r7, #2              @ our AF requested?
    beq   s_idle
    mov   r0, #5
    strb  r0, [sp, #2]
    ldrb  r1, [r5, #0x6b]
    tst   r1, #2              @ step finished (or END)?
    bne   p_done
    tst   r1, #0x80           @ step started at state 1 -> just wait
    bne   s_flags
    and   r0, r7, #0xf0
    cmp   r0, #0xf0
    addne r7, r7, #0x10
    and   r0, r7, #0xf0
    cmp   r0, #{TMO}<<4
    blo   s_flags
    mov   r0, #13             @ timeout: stop and ask again
    strb  r0, [sp, #2]
    mov   r0, r8
    bl    {CAMSTOP:#x}
    bic   r7, r7, #0xf6
    lsr   r0, r6, #10
    sub   r0, r0, #1
    and   r0, r0, #0x3f
    lsl   r6, r6, #22
    lsr   r6, r6, #22
    orr   r6, r6, r0, lsl #10 @ rewind the recorded shot -> the idle path starts a new AF next refresh
    b     s_flags
p_done:
    mov   r0, #6
    strb  r0, [sp, #2]
    tst   r7, #4
    orreq r7, r7, #4          @ first refresh after done: just note it
    beq   s_flags
    mov   r0, #7
    strb  r0, [sp, #2]
    mov   r0, r8
    bl    {CAMSTOP:#x}        @ second refresh: stop our AF
    bic   r7, r7, #0xf6       @ clear requested/done and the nibble
    mov   r0, #{MODE_REQ}
    strb  r0, [r5, #0x69]     @ ask the release task for the next shot (also at END: the frame at the far stop)
    b     s_flags
s_idle:
    mov   r0, #8
    strb  r0, [sp, #2]
    ldr   r0, [sp, #4]
    cmp   r0, r6, lsr #10
    beq   s_flags             @ no new shot
    mov   r1, #{MODE_SER}
    strb  r1, [r5, #0x69]     @ shot taken: REQ/FLY -> SER
    ldrb  r1, [r5, #0x6b]
    mov   r0, #9
    strb  r0, [sp, #2]
    tst   r1, #1
    bne   s_setsc             @ END: record the shot, no more steps
    mov   r0, #10
    strb  r0, [sp, #2]
    ldr   r0, [r4, #0xb4]
    cmp   r0, #0
    beq   s_flags
    mov   r1, #0
    bl    {FIELDMODE:#x}      @ AF area mode
    and   r0, r0, #0xff
    cmp   r0, #2
    moveq r0, #6              @ face mode -> 6, as the LV screen does without faces
    mov   r1, #0
    strb  r1, [sp]            @ req[0] = 0
    strb  r0, [sp, #1]        @ req[1] = area mode
    mov   r0, #0
    strb  r0, [r5, #0x6b]     @ fresh t / finished for this request (END is 0 here)
    mov   r0, r8
    mov   r1, sp
    mov   r2, #0
    bl    {CAMSTART:#x}       @ 1 = accepted (waits for the command acknowledge)
    cmp   r0, #0
    mov   r0, #11
    strb  r0, [sp, #2]
    beq   s_rej               @ rejected: retry on the next refresh
    mov   r0, #12
    strb  r0, [sp, #2]
    and   r7, r7, #0x09       @ keep armed + baseline bits, counter 0
    orr   r7, r7, #2          @ requested
    b     s_setsc
s_rej:
    and   r0, r7, #0xf0
    cmp   r0, #0xf0
    addne r7, r7, #0x10       @ count rejections in the nibble (b1 is clear here)
    b     s_flags
s_setsc:
    ldr   r0, [sp, #4]
    lsl   r6, r6, #22
    lsr   r6, r6, #22
    orr   r6, r6, r0, lsl #10
s_flags:
    strb  r7, [r5, #0x68]
s_cache:
    strh  r6, [r5, #0x6c]
    ldrb  r0, [sp, #2]        @ return the exit code
    add   sp, sp, #8
    pop   {{r4-r8, pc}}
s_ptrok:                       @ Z=1 if r0 is 4-aligned and 0x40000000 <= r0 < 0x7FF00000 (r1 clobbered)
    tst   r0, #3
    bxne  lr
    cmp   r0, #0x40000000
    blo   s_bad
    ldr   r1, =0x7FF00000
    cmp   r0, r1
    bhs   s_bad
    cmp   r0, r0
    bx    lr
s_bad:
    cmp   r0, #1
    bx    lr
"""
REL_SRC = f"""
rel:                           @ replaces bl WAITF in the release task: r0 = obj+0x88, r1 = mask, r2 = &bits, r3 = timeout
    push  {{r4-r8, lr}}
    mov   r4, r0
    mov   r6, r1
    mov   r7, r2
    mov   r8, r3              @ original timeout (-1 = forever)
{LVS_FIND.format(fail='r_wait')}
    add   r5, r5, #0x8300
    ldrb  r0, [r5, #0x68]
    tst   r0, #1
    beq   r_wait              @ loop off: exactly the original wait
    ldrb  r0, [r5, #0x69]
    sub   r1, r0, #{MODE_SER}
    cmp   r1, #2
    bhi   r_wait
    mov   r8, #{POLL}          @ armed: poll so a request is seen within POLL ticks
    cmp   r0, #{MODE_REQ}
    bne   r_wait
    mov   r0, #{MODE_FLY}
    strb  r0, [r5, #0x69]
    mov   r0, r4
    mov   r1, #{EV_REL}
    bl    {SETEV:#x}          @ raise the release event on our own flag -> the wait below returns at once
r_wait:
    mov   r0, #0
    str   r0, [r7]            @ a timeout must not leave the last event bits behind
    mov   r0, r4
    mov   r1, r6
    mov   r2, r7
    mov   r3, r8
    bl    {WAITF:#x}
    pop   {{r4-r8, pc}}
"""
FLTICK_SRC = f"""
fl_tick:                       @ r0 = LV screen. Runs the loop logic if the LV service object is valid. AAPCS.
    push  {{r4, r5, r6, lr}}
    mov   r4, r0
{LVS_FIND.format(fail='t_out')}
    mov   r0, r4
    mov   r1, r5
    bl    {SERIESF:#x}
t_out:
    pop   {{r4, r5, r6, pc}}
"""
FLTEXT_SRC = f"""
fl_text:                       @ r0 = text out pointer -> r0 = new end. Appends " SER #n" [" END"] while the loop is on.
    push  {{r4, r5, r6, lr}}
    mov   r4, r0
{LVS_FIND.format(fail='x_out')}
    add   r5, r5, #0x8300
    ldrb  r0, [r5, #0x68]
    tst   r0, #1
    beq   x_out
    ldrb  r0, [r5, #0x69]
    sub   r0, r0, #{MODE_SER}
    cmp   r0, #2
    bhi   x_out
    adr   r1, x_ser
x_cpy:
    ldrb  r0, [r1], #1
    cmp   r0, #0
    strbne r0, [r4], #1
    bne   x_cpy
    ldrb  r0, [r5, #0x6a]     @ steps
    mov   r6, #0x30
    mov   r2, #0              @ lead flag
    mov   r3, #100
x_dig:
    mov   r1, #0x30
x_sub:
    cmp   r0, r3
    subhs r0, r0, r3
    addhs r1, r1, #1
    bhs   x_sub
    cmp   r1, #0x30
    movne r2, #1
    cmp   r3, #1
    moveq r2, #1
    cmp   r2, #0
    strbne r1, [r4], #1
    cmp   r3, #100
    moveq r3, #10
    beq   x_dig
    cmp   r3, #10
    moveq r3, #1
    beq   x_dig
    ldrb  r0, [r5, #0x6b]
    tst   r0, #1
    beq   x_out
    adr   r1, x_end
x_cpy2:
    ldrb  r0, [r1], #1
    cmp   r0, #0
    strbne r0, [r4], #1
    bne   x_cpy2
x_out:
    mov   r0, r4
    pop   {{r4, r5, r6, pc}}
x_ser:
    .word 0x52455320, 0x00002320     @ " SER #"  (no .ascii: it shifts keystone's absolute bl targets)
x_end:
    .word 0x444E4520, 0x00000000     @ " END"
"""
def build():
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    asm = lambda src, at: bytes(ks.asm(src, at)[0])
    key = asm(KEY_SRC, KEYCAVE); assert len(key) <= 0x100, len(key)
    step = asm(STEP_SRC, STEP); assert STEP + len(step) <= SERIESF, hex(STEP + len(step))
    ser = asm(SERIES_SRC, SERIESF); assert SERIESF + len(ser) <= STEPN, hex(SERIESF + len(ser))
    stepn = asm(STEPN_SRC, STEPN); assert STEPN + len(stepn) <= CAVE + 0x800, hex(STEPN + len(stepn))
    rel = asm(REL_SRC, REL); assert REL + len(rel) <= FLTICK, hex(REL + len(rel))
    tick = asm(FLTICK_SRC, FLTICK); assert FLTICK + len(tick) <= FLTEXT, hex(FLTICK + len(tick))
    text = asm(FLTEXT_SRC, FLTEXT); assert FLTEXT + len(text) <= 0x02AE1000, hex(FLTEXT + len(text))
    hooks = [(KEY_HOOK, asm(f"bne {DROP:#x}", KEY_HOOK), asm(f"bne {KEYCAVE:#x}", KEY_HOOK)),
             (STEP_HOOK, asm(f"bl {SM_WRAP:#x}", STEP_HOOK), asm(f"bl {STEP:#x}", STEP_HOOK)),
             (REL_HOOK, asm(f"bl {WAITF:#x}", REL_HOOK), asm(f"bl {REL:#x}", REL_HOOK))]
    return dict(key=key, step=step, ser=ser, stepn=stepn, rel=rel, tick=tick, text=text, hooks=hooks)


if __name__ == '__main__':
    b = build()
    print({k: len(v) for k, v in b.items() if k != 'hooks'})
