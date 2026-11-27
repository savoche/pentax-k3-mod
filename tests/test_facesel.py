import sys, struct, random, os, _fw
from k3mod import facesel as S, lvs as D
from unicorn import *; from unicorn.arm_const import *
b=S.build(); IMG=_fw.image()
LVS,RES,SP=0x40500000,0x40600000,0x40F0F000
M32=0xffffffff
def mk():
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM); uc.mem_map(0x02000000,0x01100000); uc.mem_write(0x02000000,IMG)
    uc.mem_write(S.KEYCAVE,b['key']); uc.mem_write(S.SEL,b['sel'])
    uc.mem_map(0x40000000,0x00800000); uc.mem_map(0x40F00000,0x10000)
    uc.mem_write(0x02FFFFF0,bytes.fromhex('feffffea'))
    uc.mem_write(D.GUARD,struct.pack('<I',1)); uc.mem_write(D.MGR+0x14,struct.pack('<I',LVS)); uc.mem_write(LVS,struct.pack('<I',D.LVS_VT))
    return uc
def sel(uc,n,m,faces,lvs=LVS):
    uc.mem_write(RES+0x3c,struct.pack('<HH',n,m))
    for i,(x,y,w,h) in enumerate(faces): uc.mem_write(lvs+S.REC+i*S.REC_STRIDE,struct.pack('<IIII',x,y,w,h))
    keep={r:0x1000+r for r in (UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11)}
    for r,v in keep.items(): uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_R7,lvs); uc.reg_write(UC_ARM_REG_R0,RES); uc.reg_write(UC_ARM_REG_SP,SP); uc.reg_write(UC_ARM_REG_LR,0x02FFFFF0)
    uc.emu_start(S.SEL,0x02FFFFF0,count=500000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x02FFFFF0 and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,v in keep.items(): assert uc.reg_read(r)==v,'reg clobbered'
    assert uc.reg_read(UC_ARM_REG_R7)==lvs
    return uc.reg_read(UC_ARM_REG_R0)
def press(uc, fm=2):
    uc.reg_write(UC_ARM_REG_R0,fm); uc.reg_write(UC_ARM_REG_SP,SP)
    for r in (UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11): uc.reg_write(r,0x77)
    uc.mem_write(S.DROP,bytes.fromhex('feffffea'))
    uc.emu_start(S.KEYCAVE,S.DROP,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==S.DROP and uc.reg_read(UC_ARM_REG_SP)==SP
    for r in (UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11): assert uc.reg_read(r)==0x77
# ---------------- reference model ----------------
class Model:
    def __init__(s): s.chk_ok=False; s.ctl=0; s.t=0; s.sz=0; s.req=0
    def centre(s,f): x,y,w,h=f; return min(x+w//2,0xffff), min(y+h//2,0xffff)
    def nearest(s,faces,n):
        tx,ty=s.t&0xffff, s.t>>16; best,bd=0xff,M32
        for i in range(n):
            cx,cy=s.centre(faces[i]); d=abs(cx-tx)+abs(cy-ty)
            if d<bd: bd,best=d,i
        return best,bd
    def settarget(s,f):
        cx,cy=s.centre(f); s.t=cx|cy<<16; s.sz=min(f[2],0xffff)|min(f[3],0xffff)<<16
    def step(s,n,m,faces):
        if not s.chk_ok: s.ctl=(s.req&0xff)<<8; s.t=0; s.sz=0; s.chk_ok=True
        orig_m=m
        n=min(n,16)
        def miss():
            mc=((s.ctl>>16)&0xff)+1
            s.ctl=(s.ctl&~0xff0000)|((mc&0xff)<<16)
            if mc>S.HOLD: s.ctl&=~1; s.ctl&=~0xff0000
            return orig_m
        def track():
            i,d=s.nearest(faces,n)
            lim=max(s.sz&0xffff, s.sz>>16, 16)
            if i>=n or d>lim: return miss()
            s.ctl&=~0xff0000; s.settarget(faces[i]); return i
        if n<2:
            s.ctl=(s.ctl&~0xff00)|((s.req&0xff)<<8)
            if not (s.ctl&1): return orig_m
            if n==0: return miss()
            return track()
        if m>=n: m=0
        seen=(s.ctl>>8)&0xff
        if (s.req&0xff)!=seen:
            s.ctl=(s.ctl&~0xff00)|((s.req&0xff)<<8)
            cur=m
            if s.ctl&1:
                i,_=s.nearest(faces,n)
                if i<n: cur=i
            ccx=s.centre(faces[cur])[0]; best,bcx=None,M32; mn,mcx=None,M32
            for i in range(n):
                if i==cur: continue
                c=s.centre(faces[i])[0]
                if c>ccx and c<bcx: bcx,best=c,i
                if c<mcx: mcx,mn=c,i
            nxt=best if best is not None else mn
            s.settarget(faces[nxt]); s.ctl|=1; s.ctl&=~0xff0000; return nxt
        if s.ctl&1: return track()
        return orig_m
# ---------------- tests ----------------
n_ok=0
uc=mk()
# keycave: only field mode 2 counts; invalid lvs ignored
for fm,inc in ((2,1),(0,0),(4,0),(5,0),(3,0),(2,1)):
    before=struct.unpack('<I',uc.mem_read(LVS+S.BLK+0x10,4))[0]; press(uc,fm)
    after=struct.unpack('<I',uc.mem_read(LVS+S.BLK+0x10,4))[0]; assert after==before+inc,(fm,before,after); n_ok+=1
uc.mem_write(D.GUARD,struct.pack('<I',0)); before=uc.mem_read(LVS+S.BLK+0x10,4); press(uc,2); assert uc.mem_read(LVS+S.BLK+0x10,4)==before; n_ok+=1
uc.mem_write(D.GUARD,struct.pack('<I',1)); uc.mem_write(LVS,struct.pack('<I',0x1234)); press(uc,2); assert uc.mem_read(LVS+S.BLK+0x10,4)==before; n_ok+=1
uc.mem_write(LVS,struct.pack('<I',D.LVS_VT))
# handcrafted: 3 faces left/mid/right, camera picks middle
uc=mk(); mdl=Model()
F3=[(600,100,100,100),(100,100,100,100),(1100,100,100,100)]   # centres 650,150,1150
def go(n,m,faces):
    global n_ok
    mdl.req=struct.unpack('<I',uc.mem_read(LVS+S.BLK+0x10,4))[0]
    r=sel(uc,n,m,faces); e=mdl.step(n,m,faces); assert r==e,(r,e,n,m,faces); n_ok+=1; return r
assert go(3,0,F3)==0                 # no request: camera's choice
press(uc); assert go(3,0,F3)==2      # next right of 650 -> 1150 (idx 2)
assert go(3,0,F3)==2                 # follows idx 2
F3b=[F3[0],F3[2],F3[1]]              # detector reorders list: chosen face now idx 1
assert go(3,0,F3b)==1
press(uc); assert go(3,0,F3b)==2     # wrap -> leftmost (150, now idx 2)
press(uc); assert go(3,0,F3b)==0     # -> 650
F_moved=[(630,110,100,100),F3[1],F3[2]]
assert go(3,1,F_moved)==0            # small movement: still followed
F_lost=[(100,100,100,100),(1100,100,100,100)]
assert go(2,1,F_lost)==1             # chosen face missing this frame -> camera's choice for that frame (held)
assert go(3,1,F_moved)==0            # ... back: still selected
for k in range(S.HOLD): assert go(2,1,F_lost)==1   # missing HOLD frames: still held
assert go(3,1,F_moved)==0            # back within HOLD: selected again
for k in range(S.HOLD+1): go(2,1,F_lost)          # missing HOLD+1 frames: dropped
assert go(3,1,F_moved)==1            # back after the hold: camera's choice
assert go(1,0,[F3[0]])==0            # single face
press(uc); assert go(1,0,[F3[0]])==0 # press with one face: consumed, no change
assert go(3,1,F3)==1                 # ... and not fired later
press(uc); assert go(3,1,F3)==0      # camera had 150 (idx1); next right = 650 (idx0)
press(uc); assert go(3,1,F3)==2      # -> 1150
assert go(0,0,[])==0                 # no faces for a frame: held (camera's m returned)
assert go(1,0,[F3[2]])==0            # only the chosen face visible: followed (index 0)
assert go(3,1,F3)==2                 # still selected
# state corruption -> clean restart
uc.mem_write(LVS+S.BLK,b'\0'*16); mdl.chk_ok=False
assert go(3,1,F3)==1
# random sequences vs model
rnd=random.Random(7)
for seq in range(300):
    uc=mk(); mdl=Model()
    if rnd.random()<0.3: uc.mem_write(LVS+S.BLK,bytes(rnd.getrandbits(8) for _ in range(20)))   # garbage at boot
    nf=rnd.randint(0,6); faces=[[rnd.randint(0,1800),rnd.randint(0,1200),rnd.randint(20,300),rnd.randint(20,300)] for _ in range(16)]
    for fr in range(40):
        if rnd.random()<0.15: press(uc)
        for f in faces:
            f[0]=max(0,f[0]+rnd.randint(-15,15)); f[1]=max(0,f[1]+rnd.randint(-15,15))
        if rnd.random()<0.1: nf=rnd.randint(0,6)
        if rnd.random()<0.2: rnd.shuffle(faces)
        n=nf if rnd.random()>0.02 else rnd.choice([17,40,0xffff]); m=rnd.randint(0,max(0,min(n,16)-1)) if rnd.random()>0.05 else rnd.randint(0,40)
        if rnd.random()<0.02: faces[0]=[0xfffff,0xfffff,0x20000,0x20000]
        chk_before=uc.mem_read(LVS+S.BLK,16)
        # model must know whether stored chk is valid (garbage at boot): emulate the same check
        c,ctl,t,sz=struct.unpack('<IIII',bytes(chk_before))
        mdl.chk_ok = (c==(ctl^t^sz^S.MAGIC)) and mdl.chk_ok if fr>0 else (c==(ctl^t^sz^S.MAGIC))
        if mdl.chk_ok: mdl.ctl,mdl.t,mdl.sz=ctl,t,sz
        go(n,m,[tuple(f) for f in faces])
print('face-select emulator tests passed:', n_ok)
