"""lvfocal with focusloop: the loop logic runs on every refresh and its status is appended to the focal length
(or shown alone when there is none). Needs K3_FW (see _fw.py)."""
import sys, struct, os, _fw
from k3mod import lvfocal as F, focusloop as L
from unicorn import *; from unicorn.arm_const import *
IMG=_fw.image()
fl=L.build()
PAGE,W,CAM,STORE,FONT,FTAB,VT,GLY=0x40010000,0x40020000,0x40030000,0x40040000,0x40050000,0x40060000,0x40070000,0x40080000
LVS,CAF,CAMCTL,MGR_OBJ,CNT_OBJ=0x40100000,0x40200000,0x40090000,0x400A0000,0x400B0000
FONTFN=0x02FF0000
LD=(F.LD_CTOR,F.LD_FILL,F.LD_DTOR,F.LENS_MM100)
CALLS=(F.LENS_TYPE,F.LV_LOW,F.SET_GET,F.SET_TEXT,FONTFN,L.APGET,L.CAM_MGR,L.FIELDMODE,L.CAMSTART,L.CAMSTOP)+LD
def run(zoom=True,lens=0,idx=12,mm100=2400,f0=1,f1=0,guard=1,flags=0,mode=0,cnt=0,endf=0,cache=56|(5<<10),shots=5,preset=None):
    code,_,_=F.build(zoom,L)
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    uc.mem_map(0x02000000,0x01100000); uc.mem_write(0x02000000,IMG)
    uc.mem_map(0x40000000,0x00800000); uc.mem_map(0x40F00000,0x10000)
    uc.mem_write(F.STUB,code)
    for k,a in (('key',L.KEYCAVE),('step',L.STEP),('ser',L.SERIESF),('stepn',L.STEPN),('rel',L.REL),('tick',L.FLTICK),('text',L.FLTEXT)): uc.mem_write(a,fl[k])
    for a in CALLS: uc.mem_write(a,bytes.fromhex('1eff2fe1'))
    uc.mem_write(F.TAIL,bytes.fromhex('feffffea'))
    page=bytearray(0x200); page[0xf0]=f0; page[0xf1]=f1; struct.pack_into('<I',page,0xb4,CAM); struct.pack_into('<I',page,8,CAMCTL)
    uc.mem_write(PAGE,bytes(page)); uc.mem_write(CAM+0xc,struct.pack('<I',STORE))
    uc.mem_write(VT+0xcc,struct.pack('<I',FONTFN)); uc.mem_write(W,struct.pack('<I',VT)); uc.mem_write(FONT+4,struct.pack('<I',FTAB))
    uc.mem_write(FTAB,b''.join(struct.pack('<I',0x7000+c) for c in range(96)))
    g=[0x7000+ord(c)-0x20 for c in (preset or '')]
    uc.mem_write(GLY,b''.join(struct.pack('<I',x) for x in g)); uc.mem_write(W+0x24,struct.pack('<II',GLY,GLY+4*len(g)))
    uc.mem_write(L.GUARD,struct.pack('<I',guard)); uc.mem_write(L.MGR+0x14,struct.pack('<I',LVS))
    uc.mem_write(LVS,struct.pack('<I',L.LVS_VT)); uc.mem_write(LVS+L.CAF_OFF,struct.pack('<I',CAF))
    uc.mem_write(LVS+L.ST,bytes([flags,mode,cnt,endf])); uc.mem_write(LVS+L.FCACHE,struct.pack('<H',cache))
    uc.mem_write(MGR_OBJ+0x40,struct.pack('<I',CNT_OBJ)); uc.mem_write(CNT_OBJ,struct.pack('<I',shots))
    out={'text':None,'calls':[]}
    def oc(u,a,s,_):
        r0,r1,r2,sp=(u.reg_read(x) for x in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_SP))
        if a==F.LENS_TYPE: u.reg_write(UC_ARM_REG_R0,lens)
        elif a==F.LV_LOW: u.reg_write(UC_ARM_REG_R0,0)
        elif a==F.SET_GET: u.reg_write(UC_ARM_REG_R0,idx)
        elif a==F.SET_TEXT: assert r0==W; out['text']=bytes(u.mem_read(r1,40)).split(b'\0')[0]
        elif a==FONTFN: u.reg_write(UC_ARM_REG_R0,FONT)
        elif a==F.LENS_MM100: u.reg_write(UC_ARM_REG_R0,mm100)
        elif a==L.APGET: u.reg_write(UC_ARM_REG_R0,56)
        elif a==L.CAM_MGR: u.reg_write(UC_ARM_REG_R0,MGR_OBJ)
        elif a==L.FIELDMODE: u.reg_write(UC_ARM_REG_R0,0)
        elif a==L.CAMSTART: assert r0==CAMCTL and sp%8==0; out['calls'].append('start'); u.reg_write(UC_ARM_REG_R0,1)
        elif a==L.CAMSTOP: out['calls'].append('stop')
    for a in CALLS: uc.hook_add(UC_HOOK_CODE,oc,begin=a,end=a)
    SP=0x40F0F000; uc.mem_write(SP+0x28,struct.pack('<I',0))
    keep={UC_ARM_REG_R5:0x5555,UC_ARM_REG_R9:0x9999,UC_ARM_REG_R10:0xAAAA,UC_ARM_REG_R11:0xBBBB,UC_ARM_REG_R6:PAGE,UC_ARM_REG_R8:W}
    for r,v in keep.items(): uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_R4,0); uc.reg_write(UC_ARM_REG_R7,0); uc.reg_write(UC_ARM_REG_SP,SP)
    uc.emu_start(F.STUB,F.TAIL,count=400000)
    assert uc.reg_read(UC_ARM_REG_PC)==F.TAIL and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,v in keep.items(): assert uc.reg_read(r)==v,'reg clobbered'
    out['flag']=struct.unpack('<I',uc.mem_read(SP+0x28,4))[0]
    out['state']=bytes(uc.mem_read(LVS+L.ST,4))
    return out
n=0
for z in (False,True):
    o=run(z); assert o['text']==b'50mm' and o['flag']==1,o; n+=1                                   # loop off: as lvfocal
    o=run(z,flags=1,mode=0x5B,cnt=3); assert o['text']==b'50mm SER #3' and o['flag']==1,o; n+=1
    for m in (0x5C,0x5D): o=run(z,flags=1,mode=m,cnt=12); assert o['text']==b'50mm SER #12',o; n+=1
    o=run(z,flags=1,mode=0x5B,cnt=0,endf=1); assert o['text']==b'50mm SER #0 END',o; n+=1
    o=run(z,flags=1,mode=0x5B,cnt=255,endf=0xf3,idx=37); assert o['text']==b'2000mm SER #255 END' or o['text'].endswith(b'mm SER #255 END'),o; n+=1
    o=run(z,flags=1,mode=0x77,cnt=3); assert o['text']==b'50mm',o; n+=1                         # bad mode
    o=run(z,flags=0,mode=0x5B,cnt=3); assert o['text']==b'50mm',o; n+=1
    o=run(z,flags=1,mode=0x5B,cnt=3,guard=0); assert o['text']==b'50mm',o; n+=1                 # no LV service
    o=run(z,flags=1,mode=0x5B,cnt=3,idx=200); assert o['text']==b'SER #3' and o['flag']==1,o; n+=1   # no focal length
    o=run(z,flags=0,idx=200); assert o['text'] is None and o['flag']==0,o; n+=1
    o=run(z,flags=1,mode=0x5B,cnt=3,preset='50mm SER #3'); assert o['text'] is None and o['flag']==1,o; n+=1   # unchanged
    o=run(z,flags=1,mode=0x5B,cnt=4,preset='50mm SER #3'); assert o['text']==b'50mm SER #4',o; n+=1
    # loop logic runs: baseline, new shot -> AF start; also behind an overlay (f1), not outside LV states
    o=run(z,flags=9,mode=0x5B,shots=7); assert o['state'][0]==1 and o['calls']==[],o; n+=1
    o=run(z,flags=1,mode=0x5B,shots=6); assert o['calls']==['start'] and o['state'][0]==3,o; n+=1
    o=run(z,flags=1,mode=0x5B,shots=6,f1=1); assert o['calls']==['start'] and o['text'] is None and o['flag']==0,o; n+=1
    o=run(z,flags=1,mode=0x5B,shots=6,f0=4); assert o['calls']==[] and o['text'] is None,o; n+=1
# zoom lenses (lens type > 2): lens value, or the status alone when the lens gives none
o=run(True,lens=5,mm100=2400,flags=1,mode=0x5B,cnt=2); assert o['text']==b'24mm SER #2',o; n+=1
for v in (0,999901): o=run(True,lens=5,mm100=v,flags=1,mode=0x5B,cnt=2); assert o['text']==b'SER #2' and o['flag']==1,o; n+=1
o=run(True,lens=5,mm100=0); assert o['text'] is None and o['flag']==0; n+=1
o=run(False,lens=5,flags=1,mode=0x5B,cnt=2); assert o['text']==b'SER #2',o; n+=1                # manual-only build, AF lens
o=run(False,lens=5); assert o['text'] is None; n+=1
print('lvfocal+focusloop emulator tests passed:', n)
