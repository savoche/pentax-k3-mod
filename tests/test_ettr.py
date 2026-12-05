"""Emulator test for k3mod/ettr.py (needs K3_FW): random states vs a Python model, register/flag preservation,
and AE-loop simulations with the RAW-headroom model (6 scenes x 3 comps x 2 LV ceilings)."""
import sys, struct, random, _fw
from k3mod import ettr as H
from unicorn import *; from unicorn.arm_const import *
b=H.build()
IMG=_fw.image()
AE,CFG,OBJ,MC=0x40100000,0x40200000,0x40210000,0x40220000
RET=0x02FFFFF0; SP=0x40F0F000; OUT=0x40F08000
uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
uc.mem_map(0x02000000,0x01100000); uc.mem_write(0x02000000,IMG)
uc.mem_write(H.HM_A,b['code']); uc.mem_write(RET,bytes.fromhex('feffffea'))
uc.mem_map(0x40000000,0x00800000); uc.mem_map(0x40F00000,0x10000)
def wr(a,v): uc.mem_write(a,struct.pack('<I',v&0xffffffff))
def rd(a): return struct.unpack('<I',uc.mem_read(a,4))[0]
def s32(v): return v-(1<<32) if v&0x80000000 else v
def setup(aevt=H.AE_VT,cfg=CFG,obj=OBJ,w=32,h=32,mc=MC,mode=1,tgt=2271,grid=(),slot=0,guard=1):
    uc.mem_write(0x40000000,b'\0'*0x400000)
    wr(H.GUARD,guard); wr(H.MGR,H.MGR_VT); wr(H.MGR+0xc,AE)
    wr(AE,aevt); wr(AE+8,cfg); wr(AE+0xc,mc); wr(AE+H.TGT,tgt)
    for i,v in enumerate(grid): wr(AE+H.GRID+4*i,v)
    if len(grid)<1440: wr(AE+H.SLOT,slot)
    if 0x40000000<=cfg<0x40400000: wr(cfg+4,obj)
    if 0x40000000<=obj<0x40400000: uc.mem_write(obj,struct.pack('<HH',w,h))
    if 0x40000000<=mc<0x40400000: wr(mc+4,mode)
KEEP={r:0x1000+i for i,r in enumerate((UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,
      UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12))}
def call(addr,m,flags):
    for r,x in KEEP.items(): uc.reg_write(r,x)
    uc.reg_write(UC_ARM_REG_R4,AE); uc.reg_write(UC_ARM_REG_R0,m&0xffffffff); uc.reg_write(UC_ARM_REG_R1,0xBAD)
    uc.reg_write(UC_ARM_REG_SP,SP); uc.reg_write(UC_ARM_REG_LR,RET)
    cpsr=(uc.reg_read(UC_ARM_REG_CPSR)&0x07FFFFFF)|(flags<<27); uc.reg_write(UC_ARM_REG_CPSR,cpsr)
    uc.emu_start(addr,RET,count=2000000)
    assert uc.reg_read(UC_ARM_REG_PC)==RET and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,x in KEEP.items(): assert uc.reg_read(r)==x,'reg'
    assert uc.reg_read(UC_ARM_REG_R4)==AE
    assert (uc.reg_read(UC_ARM_REG_CPSR)>>27)==flags,'flags'
    return s32(uc.reg_read(UC_ARM_REG_R0)),uc.reg_read(UC_ARM_REG_R1)
def p98(g):
    n=len(g); k=n*1311>>16; lo,hi=-32768,32767
    while hi-lo>1:
        mid=(lo+hi)>>1
        if sum(1 for v in g if v>mid)<=k: hi=mid
        else: lo=mid
    return hi
def model(path,m,state,mode,n,grid,tgt=2271):
    """returns (lc applied, new slot or None) - test 20 rule"""
    if mode!=1 or n>1439: return 0,None
    lc=(state & 0xffff) if (state>>16)==H.MAGIC16 else 0
    if lc&0x8000: lc-=0x10000
    if lc<H.LCMIN or lc>H.LCMAX: lc=0
    if path==1: return lc,None
    if not (-4096<m<8192): return lc,None
    p=p98(grid[:n])
    if tgt>H.Z0 and p>=H.PLIM-H.DEAD: return lc,None       # positive comp at the LV limit: hold
    t1=H.KT-(p-m); t2=lc+H.PLIM-p
    lvb=t2<t1; t=min(t1,t2); t=max(H.LCMIN,min(H.LCMAX,t))
    dl=t-lc
    if lvb and dl<0:
        e=(m-lc)-tgt
        if not (-H.SETTLE<e<H.SETTLE): return lc,None
    if -H.DEAD<dl<H.DEAD: return lc,None
    dl>>=1; dl=max(-H.STEP,min(H.STEP,dl)); lc=max(H.LCMIN,min(H.LCMAX,lc+dl))
    return lc,(H.MAGIC16<<16)|(lc&0xffff)
n=0; random.seed(17)
for it in range(400):
    w,h=random.choice([(32,32)]*6+[(16,16),(40,36),(36,40),(1,1)])
    nn=w*h; g=[random.randint(-300,3249) for _ in range(nn)]
    if it%9==0: g=[3249]*nn
    if it%4==1: c=random.choice([3058,3249,2950,2800]); g=[min(c,v+random.randint(0,800)) for v in g]
    mode=random.choice([1,1,1,0,2])
    st=random.choice([0,(H.MAGIC16<<16)|(random.randint(-1024,768)&0xffff),(H.MAGIC16<<16)|0x7fff,0x12340010])
    m=random.choice([random.randint(1500,3000),random.randint(-6000,9000),2271+random.randint(-40,40)-(0 if (st>>16)!=H.MAGIC16 else 0)])
    path=random.choice([0,1]); fl=random.randint(0,31)
    tg=random.choice([2271,2271,2271-256,2271+128,2271+512,2272])
    setup(w=w,h=h,mode=mode,grid=g,slot=st,tgt=tg); st=rd(AE+H.SLOT)     # a 1440-cell grid overwrites the slot
    out,r1=call(H.HM_B if path else H.HM_A,m,fl)
    lc,ns=model(path,m,st,mode,nn,g,tgt=tg)
    assert out==m-lc,(it,out,m,lc,path,mode,nn)
    assert r1==(0x6c64 if path else (out&0xffffffff)),r1
    assert rd(AE+H.SLOT)==(ns if ns is not None else st),(it,hex(rd(AE+H.SLOT)),ns,hex(st))
    n+=1
# convergence with the K-model: AE drives out -> z (m settles at z + lc); the LV grid = scene + E, capped at the
# LV ceiling C; RAW headroom of the true P98 = K - (d + lc)/256 - comp, d = true (uncapped) P98 - mean.
K=3.25
def run(scene,z,C,steps=300,pre=None):
    setup(grid=[0]*1024,tgt=z); E=z-sum(scene)//1024
    if pre is not None:                 # continue from a converged comp-0 state (the user dials comp afterwards)
        E,slot=pre; wr(AE+H.SLOT,slot)
    for k in range(steps):
        gr=[min(C,v+E) for v in scene]
        for i,v in enumerate(gr): wr(AE+H.GRID+4*i,v)
        m=sum(gr)//1024
        out,_=call(H.HM_A,m,0)
        E+=(z-out)//2
    v=rd(AE+H.SLOT)&0xffff; lc=v-0x10000 if v&0x8000 else v
    true=[v+E for v in scene]; d=p98(true)-sum(true)//1024
    gr=[min(C,v+E) for v in scene]
    H_raw=K-(d+lc)/256-(z-H.Z0)/256
    run.state=(E,rd(AE+H.SLOT))
    return lc,H_raw,p98(gr),max(gr)
random.seed(5)
scenes=[]
for spread,bright,frac in ((300,900,30),(500,1500,80),(200,400,20),(150,200,10),(600,2600,40),(400,700,300)):
    sc=[random.randint(-spread,spread) for _ in range(1024)]
    for i in range(frac): sc[i]=bright+random.randint(0,40)
    scenes.append(sc)
res={}
for si,sc in enumerate(scenes):
    for comp in (-512,0,256,512):
        for C in (3058,3148):
            if comp>0: run(sc,H.Z0,C); lc,Hr,p,mx=run(sc,H.Z0+comp,C,pre=run.state)
            else: lc,Hr,p,mx=run(sc,H.Z0+comp,C)
            print(f'scene {si} comp {comp:+d} ceil {C}: lc {lc:+d} ({lc/256:+.2f} EV)  RAW headroom {Hr:+.2f} EV  LV p98 {p} max {mx}')
            res[(si,comp,C)]=(lc,Hr)
            if comp<=0 and H.LCMIN+16 < lc < H.LCMAX-16:      # target reachable within -4 .. +3 EV
                assert p<=H.PLIM+2*H.DEAD and Hr-(-comp/256)>=0.39-0.05, (si,comp,C,lc,Hr,p)   # never closer than the margin
            if comp>0:                                        # positive comp: full comp on top of the comp-0 placement
                lc0,H0=res[(si,0,C)]
                if H.LCMIN+16 < lc0 < H.LCMAX-16 and H.Z0+comp+lc0 < C-100:   # else the simulated AE can't reach its target (mean above the LV ceiling)
                    assert abs((H0-Hr)-comp/256)<=0.15, (si,comp,C,lc0,lc,H0,Hr)
            n+=1
# bad pointers / modes: inactive, slot untouched
for kw in (dict(aevt=1),dict(mc=0),dict(mode=2),dict(w=40,h=36)):
    setup(grid=[2000]*1024,slot=0x55,**kw); out,_=call(H.HM_A,2300,3); assert out==2300 and rd(AE+H.SLOT)==0x55,kw; n+=1
print('ettr emulator tests passed:',n)
