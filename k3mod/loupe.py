# K-3 1.43 port of the K-3 II mod's MF magnifier patches (A,B,Bp,C,FE,FS,FM) and half-press zoom
# (HS2C+CAVE1, HS3C+CAVE2, HS4C+CAVE8B). Addresses verified side by side against K-3 II 1.12.
import keystone
ks=keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
asm=lambda s,a: bytes(ks.asm(s,a)[0])
NOP=bytes.fromhex('0000a0e1')
# K-3 addresses (K-3 II in comments)
MFGET=0x026E52F0      # 026F6F1C  "MF?" getter
LOUPE_ON=0x023237AC   # 02323DE0  loupe open (op3 -> patched to op4 by C)
ORIG_S1=0x02322F44    # 02323578  original S1 handler target in normal state
DROP=0x02322EA8       # 023234DC  key handler "ignore" exit
LOUPE_OP=0x02316610   # 02316A4C  loupe operation (this, op, 0)
AFBUSY=0x026CD84C     # 026DE328  "AF running"
UP_F1=0x02323E30      # 023244AC
UP_E4=0x02323E5C      # 023244E4
UP_F0=0x02323E68      # 023244F0
CAVE1=0x02AA0000; CAVE2=0x02AA0020; CAVE8B=0x02AA0700
def patches():
    P={}   # name: (addr, old_bytes(expected, from K-3 image), new_bytes, description)
    simple={  # nop the "if MF: skip" branches
      'A':(0x02310458,'AF frame drawn in LV also in MF'),
      'B':(0x02323BC4,'frame editor entry (event 0x13) in MF'),
      'Bp':(0x02323258,'frame editor entry (event 0x1d) in MF'),
      'FE':(0x02323AFC,'AF field-mode selection (event 0x12) in LV also in MF'),
      'FS':(0x023229C8,'field-mode switch: MF abort removed')}
    for n,(a,d) in simple.items(): P[n]=(a,None,NOP,d)
    P['C']=(0x023237AC,asm('mov r6,#3',0x023237AC),asm('mov r6,#4',0x023237AC),'loupe in MF opens at AF frame (op4) instead of centre (op3)')
    P['FM']=(0x026E539C,asm('cmp r0,#0',0x026E539C),asm('cmp r0,#0x100',0x026E539C),'"field mode forced" in MF never triggers')
    P['HS2C']=(0x023235C0,asm(f'b {ORIG_S1:#x}',0x023235C0),asm(f'b {CAVE1:#x}',0x023235C0),'key table normal state, key 0 (S1 press) -> CAVE1')
    P['HS4C']=(0x023233C8,asm(f'bne {DROP:#x}',0x023233C8),asm(f'bne {CAVE8B:#x}',0x023233C8),'normal branch f0 not 1/5 -> CAVE8B (half-press fix)')
    P['CAVE1']=(CAVE1,b'\xff'*20,asm(f'''ldr r0,[r4,#0xb4]
        bl {MFGET:#x}
        cmp r0,#0
        beq {LOUPE_ON:#x}
        b {ORIG_S1:#x}''',CAVE1),'S1 press in LV normal state: MF -> open loupe, AF -> original')
    P['CAVE2']=(CAVE2,b'\xff'*36,asm(f'''ldr r0,[r4,#0xb4]
        bl {MFGET:#x}
        cmp r0,#0
        popne {{r4,r5,r6,pc}}
        mov r0,r4
        mov r1,#3
        mov r2,#0
        pop {{r4,r5,r6,lr}}
        b {LOUPE_OP:#x}''',CAVE2),'S1 release with loupe open: MF -> close loupe, AF -> return')
    P['CAVE8B']=(CAVE8B,b'\xff'*52,asm(f'''cmp r0,#0
        cmpeq sb,#0
        bne {DROP:#x}
        ldrb r0,[r4,#0x10f]
        cmp r0,#3
        ldrbeq r0,[r4,#0x113]
        cmpeq r0,#0
        bne {DROP:#x}
        ldr r0,[r4,#0xb4]
        bl {MFGET:#x}
        cmp r0,#0
        beq {LOUPE_ON:#x}
        b {DROP:#x}''',CAVE8B),'half-press fix v2: f0==0 && key 0 && last op close && MF -> open loupe, else drop')
    a=0x02323DD4
    P['HS3C']=(a,None,asm(f'''ldrb r3,[r4,#0xf0]
        cmp r3,#4
        cmpeq r5,#0
        beq hs3_cave
        ldr r0,[r4,#8]
        bl {AFBUSY:#x}
        cmp r0,#0
        popne {{r4,r5,r6,pc}}
        cmp r3,#1
        beq {UP_F1:#x}
        cmp r3,#5
        popne {{r4,r5,r6,pc}}
        cmp r5,#0x31
        cmpne r5,#3
        cmpne r5,#0x12
        beq {UP_F0:#x}
        b {UP_E4:#x}
    hs3_cave:
        b {CAVE2:#x}
        mov r1,#3
        mov r2,#0
        pop {{r4,r5,r6,lr}}
        b {LOUPE_OP:#x}
        mov r0,r0''',a),'release handler rebuilt: f0==4 && key 0 (S1 up) -> CAVE2, rest identical')
    return P
