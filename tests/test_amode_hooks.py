"""Emulator test for k3mod/amode.py (needs K3_FW): every hook site in the real image, run through the cave."""
import struct, random
from amode_emu import *
from unicorn.arm_const import *
for a,o,nw in HK.hooks():
    assert bytes(uc.mem_read(a,4))==o, hex(a); uc.mem_write(a,nw)
n=0
ALL=KEEP
def run(start,stop,regs={},stack={}):
    for i,r in enumerate(ALL): uc.reg_write(r,0x2000+i)
    for r,v in regs.items(): uc.reg_write(r,v&0xffffffff)
    uc.reg_write(UC_ARM_REG_SP,SP)
    for off,v in stack.items(): uc.mem_write(SP+off,struct.pack('<i',v))
    hit={}
    def h(u,a,s,_): hit['pc']=a; u.emu_stop()
    hs=[uc.hook_add(UC_HOOK_CODE,h,begin=x,end=x) for x in stop]
    uc.emu_start(start,0xFFFFFFFF,count=400000)
    for x in hs: uc.hook_del(x)
    return hit.get('pc')
def kept(regs_in,skip=()):
    for i,r in enumerate(ALL):
        if r in skip: continue
        assert uc.reg_read(r)==regs_in.get(r,0x2000+i)&0xffffffff, (r,hex(uc.reg_read(r)))
k24=4; i24=PR.nearest(24)
st['set']={0x27E:k24,0x27F:0,0x94:i24}
# rear dial Av / M
for r6,steps,changes in ((5,1,False),(1,1,True),(0,-1,False)):
    st['set'][0x27F]=0; ri={UC_ARM_REG_R6:r6}
    assert run(0x0252BB78,[0x0252B930,0x0252B990],ri,{4:steps})==0x0252B930; kept(ri); assert (st['set'][0x27F]!=0)==changes; n+=1
st['set'][0x27F]=0; ri={UC_ARM_REG_R0:1}; assert run(0x0252BB90,[0x0252B930,0x0252B990],ri,{4:1})==0x0252B990 and st['set'][0x27F]==0; kept(ri); n+=1
ri={UC_ARM_REG_R0:0}; assert run(0x0252BB90,[0x0252B930,0x0252B990],ri,{4:1})==0x0252B930 and st['set'][0x27F]!=0; kept(ri); n+=1
# front dial (all modes) at 0x0252BD70
for mode in (0xA,0x3):
    st['mode']=mode; st['ael']=1; st['set'][0x27E]=0; w32(SP+0x28,0x1234)
    ri={UC_ARM_REG_R4:OBJ}; assert run(0x0252BCB4,[0x0252C15C,0x0252BCB8],ri,{8:1,0x10:-3})==0x0252C15C and st['set'][0x27E]!=0; kept(ri); n+=1
    st['ael']=0; assert run(0x0252BCB4,[0x0252C15C,0x0252BCB8],ri,{8:1,0x10:-3})==0x0252BCB8 and uc.reg_read(UC_ARM_REG_R0)==0xfffffffd; kept(ri); n+=1
st['lens']=3; st['ael']=1; st['set'][0x27E]=0; ri={UC_ARM_REG_R4:OBJ}
assert run(0x0252BCB4,[0x0252C15C,0x0252BCB8],ri,{8:-1,0x10:1})==0x0252C15C and ENT[st['set'][0x27E]-1][4]==2 and st['set'][0x27F]==44; kept(ri); st['lens']=0; n+=1
st['mode']=0xA; st['set']={0x27E:k24,0x27F:0x74,0x94:i24}
# display getter
ri={UC_ARM_REG_R0:CAM,UC_ARM_REG_LR:RET}
assert run(0x026E7B0C,[RET,0x026E7B10],ri)==RET and uc.reg_read(UC_ARM_REG_R0)==80; kept(ri); n+=1
st['lens']=3; assert run(0x026E7B0C,[RET,0x026E7B10],ri)==0x026E7B10 and uc.reg_read(UC_ARM_REG_SP)==SP-16; st['lens']=0; n+=1
# LV F-- and status
SCR=0x40720000; w32(SCR+0xB4,CAM)
for r6,av,expZ in ((1,0x74,0),(0,0x74,0),(0,0,0),(0,0x74,0)):
    st['set'][0x27F]=av; ri={UC_ARM_REG_R6:r6,UC_ARM_REG_R4:SCR,UC_ARM_REG_R0:0x11,UC_ARM_REG_R1:0x22,UC_ARM_REG_R2:0x33,UC_ARM_REG_R3:0x44,UC_ARM_REG_R12:0x55}
    assert run(0x0231354C,[0x02313550],ri)==0x02313550 and ((uc.reg_read(UC_ARM_REG_CPSR)>>30)&1)==expZ
    for r,v in ((UC_ARM_REG_R0,0x11),(UC_ARM_REG_R1,0x22),(UC_ARM_REG_R2,0x33),(UC_ARM_REG_R3,0x44),(UC_ARM_REG_R12,0x55)): assert uc.reg_read(r)==v
    kept(ri); n+=1
st['set']={0x27E:0,0x27F:0,0x94:i24}; ri={UC_ARM_REG_R6:0,UC_ARM_REG_R4:SCR}; run(0x0231354C,[0x02313550],ri); assert (uc.reg_read(UC_ARM_REG_CPSR)>>30)&1==1; n+=1
st['set']={0x27E:k24,0x27F:0x74,0x94:i24}
ri={UC_ARM_REG_R4:SCR}; assert run(0x0236B364,[0x0236B358],ri)==0x0236B358 and uc.reg_read(UC_ARM_REG_R1)==80; kept(ri); n+=1
# metering
for rt,pr,fp in ((0,9,0),(0,8,1),(3,9,1)):
    ri={UC_ARM_REG_R10:rt,UC_ARM_REG_R6:pr,UC_ARM_REG_R11:0}
    assert run(0x0250D3D8,[0x0250D3DC],ri)==0x0250D3DC and uc.reg_read(UC_ARM_REG_R11)==fp; kept(ri,[UC_ARM_REG_R11]); n+=1
for site,cont in ((0x026E6D10,0x026E6D14),(0x026E6BC4,0x026E6BC8)):
    ri={UC_ARM_REG_R0:CAM,UC_ARM_REG_LR:RET}; assert run(site,[RET,cont],ri)==RET and uc.reg_read(UC_ARM_REG_R0)==0; kept(ri); n+=1
    st['lens']=3; assert run(site,[RET,cont],ri)==cont and uc.reg_read(UC_ARM_REG_SP)==SP-24; st['lens']=0; n+=1
ri={UC_ARM_REG_R7:CAM}; assert run(0x026E6E1C,[0x026E6E2C,0x026E6E20],ri)==0x026E6E2C; kept(ri); n+=1
st['lens']=3; assert run(0x026E6E1C,[0x026E6E2C,0x026E6E20],ri)==0x026E6E20 and uc.reg_read(UC_ARM_REG_R0)==1; st['lens']=0; n+=1
# EXIF dispatcher + MakerNote sites + push sites + MakerNote focal site
PROV=0x40780000; TAG=0x40790000; w16(TAG+4,0x1234)
ri={UC_ARM_REG_R0:PROV,UC_ARM_REG_R1:TAG,UC_ARM_REG_LR:RET}; st['orig']=[]
assert run(0x0281A53C,[RET],ri)==RET and uc.reg_read(UC_ARM_REG_R0)==0x77 and st['orig']==[(PROV,TAG)]; kept(ri); n+=1
st['mn']=[]; ri={UC_ARM_REG_R0:PROV,UC_ARM_REG_R1:TAG}; assert run(0x025BF3D8,[0x025BF3DC],ri)==0x025BF3DC and st['mn']==[(PROV,TAG)]; kept(ri); n+=1
st['mnfl']=[]; assert run(0x025BF438,[0x025BF43C],ri)==0x025BF43C and st['mnfl']==[(PROV,TAG)] and uc.reg_read(UC_ARM_REG_R0)==0x66; kept(ri); n+=1
for site in (0x027B7D9C,0x027D7C28,0x027DC4E0):
    st['push']=[]; ri={UC_ARM_REG_R0:0x40500000,UC_ARM_REG_R1:0x40501000}
    assert run(site,[site+4],ri)==site+4 and st['push']==[(0x40500000,0x40501000),(0x40500000,0x40780000)]; kept(ri); n+=1
# exposure hooks (S profile 24/2.8 at F5.6)
CTX=0x407E1000; PROG=0x407E0000
def aeset(c3=1,b5=0,b6=1,b7=0,code=9,mv=0,fl=0,tv=0x40):
    w32(AE+0x14,PROG); w32(AE+0x1C,CTX); w32(PROG+4,AE); w32(PROG+0xC,CTX)
    w8(AE+0xC3,c3); w8(AE+0xB5,b5); w8(AE+0xB6,b6); w8(AE+0xB7,b7); w8(AE+0x85,mv); w8(AE+0xA3,fl); w16(CTX+0x68,code); w16(CTX+0x22,tv)
def clr():
    for i in range(1431,1437): w32(SL(i),0)
    w32(CAPO+0x378,0); w8(CFG+0x20,0)
aeset(); clr(); st['citem']=0xA
D=0x74-0x5c
assert call('am_delta',AE)==D; n+=1
for r6 in (0,1,2):
    ri={UC_ARM_REG_R4:PROG,UC_ARM_REG_R5:0x50,UC_ARM_REG_R6:r6,UC_ARM_REG_R0:0x11,UC_ARM_REG_R1:0x22,UC_ARM_REG_R2:0x33,UC_ARM_REG_R3:0x44,UC_ARM_REG_R12:0x55}
    assert run(0x024FC7F0,[0x024FC7F4],ri)==0x024FC7F4 and uc.reg_read(UC_ARM_REG_R5)==0x50+D and ((uc.reg_read(UC_ARM_REG_CPSR)>>30)&1)==(r6==1); kept(ri,[UC_ARM_REG_R5]); n+=1
for ret,pend,exp in ((0x024E5CC0,AE|1,0x024E5C5C),(0x024E5CC0,0,0x024E5C68)):
    w32(SL(1436),pend); uc.mem_write(SP+0x14,struct.pack('<I',ret)); ri={UC_ARM_REG_R0:9,UC_ARM_REG_R4:AE}
    assert run(0x024E5C7C,[0x024E5C5C,0x024E5C68],ri)==exp; kept(ri); n+=1
ri={UC_ARM_REG_R0:AE}; assert run(0x02624EA0,[0x02624EA4],ri)==0x02624EA4; kept(ri); n+=1
COBJ=0x407F0000; w32(COBJ+0x54,AE)
for stv,exp in ((0xA3,0x48),(0xA4,0)):
    w32(SL(1433),AE|1); w32(SL(1432),0); w32(SL(1431),stv)
    for i in range(8): uc.mem_write(SP+4*i,struct.pack('<I',0xA0+i))
    ri={UC_ARM_REG_R4:COBJ,UC_ARM_REG_R0:0x1110,UC_ARM_REG_R1:1,UC_ARM_REG_R2:0x2220,UC_ARM_REG_R3:0}
    assert run(0x02626BCC,[0x025837E8],ri)==0x025837E8 and uc.reg_read(UC_ARM_REG_R3)==exp and uc.reg_read(UC_ARM_REG_LR)==0x02626BD0
    for i in range(8): assert struct.unpack('<I',uc.mem_read(SP+4*i,4))[0]==0xA0+i
    kept(ri); n+=1
# shot model: random profiles/apertures
RN=0x024E5CC0
for i in range(400):
    k=random.randint(0,N); sv=random.choice([0,0x5c,0x64,0x74,0x84,0x94]); idx=PR.nearest(ENT[k-1][1]) if k else 3
    st['set']={0x27E:k,0x27F:sv,0x94:idx}; clr(); tv=random.randint(0,255); aeset(tv=tv)
    call('am_avt',PROG,0x50,0); call('am_lever',AE,9,RN)
    e=ENT[k-1] if k else None
    exp=0
    if e and e[4]==0 and e[3]>=10:
        o=__import__('test_amode2') if False else None
    exp_d=call('am_prof_delta')
    assert call('am_shot',COBJ,1,0,tv)==(0x48 if exp_d else 0), (k,sv); n+=1
    if e and e[4]!=0: assert exp_d==0
print('amode hook checks passed:',n)
