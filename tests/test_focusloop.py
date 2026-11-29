"""Emulator tests for k3mod.focusloop (key cave, step cave, series logic, release-task wrapper, status text).

The series logic is driven through fl_tick (as lvfocal calls it). run_text() returns, besides the real fl_text
status, a diagnostic line built in Python from the loop state (label #steps [END] r s c L t f N; c = the series
logic's exit code), so the checks can follow the state machine closely. Needs K3_FW (see _fw.py).
"""
import sys, struct, random, _fw
from k3mod import focusloop as S
from unicorn import *; from unicorn.arm_const import *
POLLV=True
b=S.build()
IMG=_fw.image()
LVS,CAF,DRV,PAGE,W,CAMCTL,CAM=0x40100000,0x40200000,0x40300000,0x40010000,0x40020000,0x40040000,0x40030000
MGR_OBJ,CNT_OBJ=0x40050000,0x40060000
RET=0x02FFFFF0
uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
uc.mem_map(0x02000000,0x01100000); uc.mem_write(0x02000000,IMG)
uc.mem_map(0x40000000,0x00800000); uc.mem_map(0x40F00000,0x10000)
for a,k in ((S.KEYCAVE,'key'),(S.STEP,'step'),(S.FLTICK,'tick'),(S.FLTEXT,'text'),(S.STEPN,'stepn'),(S.SERIESF,'ser'),(S.REL,'rel')): uc.mem_write(a,b[k])
STUBS=(S.WAITF,S.SETEV,S.MOVE,S.SM_WRAP,S.APGET,S.CAMSTART,S.CAMSTOP,S.FIELDMODE,S.CAM_MGR)
for a in STUBS: uc.mem_write(a,bytes.fromhex('1eff2fe1'))
for a in (S.DROP,RET): uc.mem_write(a,bytes.fromhex('feffffea'))
st={'wbits':0,'ap':56,'cs_ret':1,'fm':0,'mgr':MGR_OBJ}
ev=[]
def oc(u,a,s,_):
    r=[u.reg_read(x) for x in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_SP)]
    if a==S.WAITF:
        ev.append(('wait',r[0],r[1],r[2],r[3],rd(r[2],'<I'),r[4]%8)); u.mem_write(r[2],struct.pack('<I',st['wbits'])); u.reg_write(UC_ARM_REG_R0,1)
    elif a==S.SETEV: ev.append(('setev',r[0],r[1],r[4]%8)); u.reg_write(UC_ARM_REG_R0,1)
    elif a==S.MOVE:
        sp=r[4]; ev.append(('move',r[0],r[1],r[2],r[3],struct.unpack('<II',u.mem_read(sp,8)),sp%8)); u.mem_write(CAF+0x4554,b'\0')
    elif a==S.SM_WRAP: ev.append(('orig',r[0],r[4]))
    elif a==S.APGET: ev.append(('ap',r[0])); u.reg_write(UC_ARM_REG_R0,st['ap'])
    elif a==S.CAMSTART:
        ev.append(('start',r[0],bytes(u.mem_read(r[1],2)),r[2],r[4]%8)); u.reg_write(UC_ARM_REG_R0,st['cs_ret'])
        for x in (UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R12): u.reg_write(x,0xDEAD0000)   # callee may clobber
    elif a==S.CAMSTOP: ev.append(('stop',r[0])); u.reg_write(UC_ARM_REG_R0,0x1234)
    elif a==S.FIELDMODE: ev.append(('fm',r[0],r[1])); u.reg_write(UC_ARM_REG_R0,st['fm'])
    elif a==S.CAM_MGR: u.reg_write(UC_ARM_REG_R0,st['mgr'])
for a in STUBS: uc.hook_add(UC_HOOK_CODE,oc,begin=a,end=a)
def wr(a,f,v): uc.mem_write(a,struct.pack(f,v))
def rd(a,f): return struct.unpack(f,uc.mem_read(a,struct.calcsize(f)))[0]
ok=lambda p: p%4==0 and 0x40000000<=p<0x40700000
def setup(guard=1,lvs=LVS,flags=0,mode=0,cnt=0,endf=0,cache=0,smstate=1,stype=0,done=0,fpos=100,k=464,lm=0,f0=1,
          cam=CAM,camctl=CAMCTL,shots=0,caf_vt=S.CAF_VT,drv_vt=S.DRV_VT,es=0):
    uc.mem_write(0x40000000,b'\0'*0x800000)
    wr(S.GUARD,'<I',guard); wr(S.MGR+0x14,'<I',lvs)
    if ok(lvs):
        wr(lvs,'<I',S.LVS_VT); wr(lvs+S.CAF_OFF,'<I',CAF)
        uc.mem_write(lvs+S.ST,bytes([flags,mode,cnt,endf])); wr(lvs+S.FCACHE,'<H',cache)
    wr(CAF,'<I',caf_vt); wr(CAF+0x48,'<I',DRV); wr(CAF+0x4546,'<H',smstate); uc.mem_write(CAF+0x4548,bytes([stype]))
    uc.mem_write(CAF+0x4554,bytes([done])); uc.mem_write(CAF+0x4563,bytes([es]))
    wr(CAF+0x4542,'<H',fpos); wr(CAF+0x24ee,'<H',k)
    wr(DRV,'<I',drv_vt); uc.mem_write(DRV+0x54,bytes([lm]))
    page=bytearray(0x200); page[0xf0]=f0; struct.pack_into('<I',page,0xb4,cam); struct.pack_into('<I',page,8,camctl); uc.mem_write(PAGE,bytes(page))
    wr(MGR_OBJ+0x40,'<I',CNT_OBJ); wr(CNT_OBJ,'<I',shots); st['mgr']=MGR_OBJ
    ev.clear()
def state(): return bytes(uc.mem_read(LVS+S.ST,4)), rd(LVS+S.FCACHE,'<H')
KEEP={UC_ARM_REG_R4:0x4444,UC_ARM_REG_R5:0x5555,UC_ARM_REG_R6:0x6666,UC_ARM_REG_R7:0x7777,UC_ARM_REG_R8:0x8888,
      UC_ARM_REG_R9:0x9999,UC_ARM_REG_R10:0xAAAA,UC_ARM_REG_R11:0xBBBB}
SP=0x40F0F000
def run_key():
    ev.clear()
    for r,x in KEEP.items(): uc.reg_write(r,x)
    uc.reg_write(UC_ARM_REG_R4,PAGE)
    uc.reg_write(UC_ARM_REG_SP,SP); uc.emu_start(S.KEYCAVE,S.DROP,count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==S.DROP and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,x in KEEP.items():
        if r!=UC_ARM_REG_R4: assert uc.reg_read(r)==x
    assert uc.reg_read(UC_ARM_REG_R4)==PAGE
    return state()[0]
def run_step():
    ev.clear()
    for r,x in KEEP.items(): uc.reg_write(r,x)
    uc.reg_write(UC_ARM_REG_SP,SP); uc.reg_write(UC_ARM_REG_R0,CAF); uc.reg_write(UC_ARM_REG_LR,RET)
    uc.emu_start(S.STEP,RET,count=20000)
    assert uc.reg_read(UC_ARM_REG_PC)==RET and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,x in KEEP.items(): assert uc.reg_read(r)==x,'reg'
    return list(ev)
def call(addr, r0, count=300000):
    for r,x in KEEP.items(): uc.reg_write(r,x)
    uc.reg_write(UC_ARM_REG_SP,SP); uc.reg_write(UC_ARM_REG_LR,RET); uc.reg_write(UC_ARM_REG_R0,r0)
    uc.emu_start(addr,RET,count=count)
    assert uc.reg_read(UC_ARM_REG_PC)==RET and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,x in KEEP.items(): assert uc.reg_read(r)==x,'reg'
    return uc.reg_read(UC_ARM_REG_R0)
TXT=0x40F08000
def status():                      # the real fl_text output
    uc.mem_write(TXT,b'\xcc'*64); end=call(S.FLTEXT,TXT+1); assert end>=TXT+1
    return bytes(uc.mem_read(TXT+1,end-TXT-1))
def live():
    m=st['mgr']
    if not ok(m): return None
    p=rd(m+0x40,'<I')
    if not ok(p): return None
    return rd(p,'<I')&63
def run_text():
    ev.clear()
    code=call(S.FLTICK,PAGE) if uc.mem_read(PAGE+0xf0,1)[0] in (1,5) else None
    fl,cache=state() if ok(rd(S.MGR+0x14,'<I')) else (bytes(4),0)
    valid=(fl[1]-0x5B)&0xff<=2
    lab=[b'SER',b'REQ',b'FLY'][fl[1]-0x5B] if (fl[0]&1 and valid) else b'off'
    cnt=fl[2] if valid else 0; endb=fl[3] if valid else 0
    L=live(); fpos=rd(CAF+0x4542,'<H'); fs=(b'-%d'%(0x10000-fpos)) if fpos&0x8000 else b'%d'%fpos
    t=b'%s #%d%s r%d s%d c%d L%s t%d f%s N%d'%(lab,cnt,b' END' if endb&1 else b'',fl[0]>>4,cache>>10,code if code is not None else 0,
        b'?' if L is None else b'%d'%L,endb>>4,fs,nmodel(cache&0x3ff,rd(CAF+0x24ee,'<H')))
    sx=status(); exp=b''
    if fl[0]&1 and valid: exp=b' SER #%d'%fl[2]+(b' END' if fl[3]&1 else b'')
    assert sx==exp,(sx,exp,fl)
    return t, list(ev)
def nmodel(f10,k):
    if k==0 or f10==0: return S.NDEF
    return min(max(f10*k*3//1000,S.NMIN),S.NMAX)

OBJ=0x40070000; EVP=SP-0x100+0x48
def run_rel(timeout=0xFFFFFFFF, stale=0x208):
    ev.clear(); wr(EVP,'<I',stale)
    for r,x in KEEP.items(): uc.reg_write(r,x)
    uc.reg_write(UC_ARM_REG_SP,SP); uc.reg_write(UC_ARM_REG_LR,RET)
    uc.reg_write(UC_ARM_REG_R0,OBJ+0x88); uc.reg_write(UC_ARM_REG_R1,0x60B); uc.reg_write(UC_ARM_REG_R2,EVP); uc.reg_write(UC_ARM_REG_R3,timeout)
    uc.emu_start(S.REL,RET,count=20000)
    assert uc.reg_read(UC_ARM_REG_PC)==RET and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,x in KEEP.items(): assert uc.reg_read(r)==x,'reg'
    assert uc.reg_read(UC_ARM_REG_R0)==1     # wait's result passed back
    return list(ev)
n=0
PV=S.POLL if POLLV else 0xFFFFFFFF
# ---------------- key: off <-> SERIES
setup(); assert run_key()==bytes([9,0x5B,0,0]); n+=1
assert run_key()==bytes([0,0,0,0]) and not [e for e in ev if e[0]=='stop']; n+=1
setup(flags=0x0B,mode=0x5B,cnt=7,endf=5); s=run_key(); assert s==bytes([0,0,7,5]) and [e for e in ev if e[0]=='stop']==[('stop',CAMCTL)],ev; n+=1
setup(flags=0x03,mode=0x5B,camctl=0); run_key(); assert not [e for e in ev if e[0]=='stop']; n+=1
for m in (0x5C,0x5D,0x77): setup(flags=1,mode=m); assert run_key()==bytes([0,0,0,0]); n+=1     # on (any mode) -> off, request cancelled
setup(flags=0,mode=0x5C,cnt=4,endf=9); assert run_key()==bytes([9,0x5B,0,0]); n+=1
for kw in (dict(guard=0),dict(lvs=0),dict(lvs=LVS+2)):
    setup(flags=1,mode=0x5C,**kw); before=bytes(uc.mem_read(LVS+S.ST,4)) if ok(kw.get('lvs',LVS)) else None
    run_key()
    if before is not None: assert state()[0]==before
    n+=1
# ---------------- step cave
def fields(): return {o:uc.mem_read(CAF+o,1)[0] for o in (0x455A,0x4553,0x454D,0x454F,0x4558,0x4552)}
FIN={0x455A:1,0x4553:0,0x454D:0,0x454F:0,0x4558:0,0x4552:1}
def prefields():
    for o in FIN: uc.mem_write(CAF+o,b'\x07')
setup(flags=1,mode=0x5B,cache=56); e=run_step(); assert e==[('orig',CAF,SP)],e; n+=1           # user's own AF
setup(flags=3,mode=0x5B,cache=56); e=run_step(); assert e[0][0]=='move' and e[0][2]==1 and e[0][3]==nmodel(56,464) and e[0][5]==(0,1) and e[0][6]==0; n+=1
setup(flags=3,mode=0x5B,cache=56,stype=1); e=run_step(); assert e==[('orig',CAF,SP)]; n+=1
setup(flags=2,mode=0x5B,cache=56); e=run_step(); assert e==[('orig',CAF,SP)]; n+=1              # not armed
setup(flags=3,mode=0x5A,cache=56); e=run_step(); assert e==[('orig',CAF,SP)]; n+=1              # old STEP mode: nothing
# hold in REQ / FLY: any start type, success without moving, held count +1 (END bit kept), saturates
for m in (0x5C,0x5D):
    for stype in (0,1,2):
        for endf,exp in ((0,0),(1,1),(6,6),(0x93,0x93)):
            setup(flags=1,mode=m,cache=56,stype=stype,endf=endf); prefields(); e=run_step()
            assert e==[] and fields()==FIN and rd(CAF+0x4546,'<H')==1 and state()[0][3]==exp,(m,stype,endf,e,state()); n+=1
setup(flags=0,mode=0x5D,cache=56); e=run_step(); assert e==[('orig',CAF,SP)]; n+=1              # not armed: no hold
setup(flags=1,mode=0x5D,smstate=2); e=run_step(); assert e==[('orig',CAF,SP)]; n+=1           # not a start
# finish: counted (held bits kept), END sets bit0 only
setup(flags=3,mode=0x5B,cnt=2,endf=6|1,smstate=S.PHASE,done=1,fpos=77,cache=56); run_step(); assert state()[0][2:4]==bytes([3,6]) and fields()==FIN; n+=1
setup(flags=3,mode=0x5B,cnt=2,endf=6,smstate=S.PHASE,done=1,fpos=10,cache=56); run_step(); assert state()[0][2:4]==bytes([2,7]); n+=1
setup(flags=3,mode=0x5B,cnt=2,endf=4,smstate=S.PHASE,done=1,fpos=77,es=1,cache=56); run_step(); assert state()[0][2:4]==bytes([2,7]); n+=1
setup(flags=3,mode=0x5B,cnt=2,smstate=S.PHASE,done=0,cache=56); e=run_step(); assert e==[] and rd(CAF+0x4546,'<H')==S.PHASE; n+=1
# t recording: start type +1, +8 when stepped; held/END bits kept
for stype,endf,exp,moved in ((0,0,0x90,1),(2,0,0xB0,1),(1,0,0x20,0),(3,0x03,0x43,0),(9,0x0f,0x5f,0),(0,0xf1,0x91,1)):
    setup(flags=3,mode=0x5B,cache=56,stype=stype,endf=endf); e=run_step()
    assert state()[0][3]==exp and bool([x for x in e if x[0]=='move'])==bool(moved),(stype,hex(state()[0][3]),e); n+=1
setup(flags=3,mode=0x5B,cache=56,stype=0); wr(CNT_OBJ,'<I',37); run_step(); t,e=run_text(); assert b' t9 ' in t and b' L37 ' in t and b' r0 ' in t and b' c5 ' in t,t; n+=1
st['mgr']=0; t,e=run_text(); assert b' L? ' in t,t; n+=1
# our run seen first in another SM state -> t=6 (once), camera handles it
setup(flags=3,mode=0x5B,cache=56,smstate=2); e=run_step(); assert e==[('orig',CAF,SP)] and state()[0][3]==0x60; n+=1
setup(flags=3,mode=0x5B,cache=56,smstate=2,endf=0x90); e=run_step(); assert state()[0][3]==0x90; n+=1
setup(flags=1,mode=0x5B,cache=56,smstate=2); e=run_step(); assert state()[0][3]==0; n+=1           # not ours
# timeout / retry: pending, step not started -> TMO refreshes -> stop, rewind, next refresh starts again
for endf in (0x00,0x60,0x20):
    setup(flags=3,mode=0x5B,cache=56|(20<<10),shots=20,endf=endf)
    for i in range(1,S.TMO):
        t,e=run_text(); assert not [x for x in e if x[0] in ('start','stop')] and state()[0][0]==3|(i<<4) and b' c5 ' in t,(i,t)
    t,e=run_text(); assert [x for x in e if x[0]=='stop']==[('stop',CAMCTL)] and state()[0][0]==1 and (state()[1]>>10)==19 and b' c13 ' in t,(t,state())
    t,e=run_text(); assert [x for x in e if x[0]=='start'] and state()[0][0]==3 and (state()[1]>>10)==20 and state()[0][3]==0 and b' c12 ' in t,t; n+=1
# rewind wraps 0 -> 63
setup(flags=3|((S.TMO-1)<<4),mode=0x5B,cache=56|(0<<10),shots=0); t,e=run_text(); assert (state()[1]>>10)==63 and state()[1]&0x3ff==56; n+=1
# step started (t has +8): never times out; finished -> stop after 2 refreshes -> REQ
setup(flags=3,mode=0x5B,cache=56|(20<<10),shots=20,endf=0x90)
for i in range(40): t,e=run_text(); assert not [x for x in e if x[0] in ('start','stop')]
uc.mem_write(LVS+S.ST+3,b'\x92'); run_text(); t,e=run_text(); assert [x for x in e if x[0]=='stop'] and state()[0][:2]==bytes([1,0x5C]); n+=1
# END from the step cave (b0|b1) also finishes; then no more requests after the shot
setup(flags=3,mode=0x5B,cache=56|(20<<10),shots=20,endf=0x93); run_text(); run_text(); assert state()[0][1]==0x5C; wr(CNT_OBJ,'<I',21); t,e=run_text(); assert not [x for x in e if x[0]=='start'] and b' END' in t; n+=1
# ---------------- release wait wrapper
def waits(e): return [x for x in e if x[0]=='wait']
for kw in (dict(),dict(flags=0,mode=0x5C),dict(guard=0,flags=1,mode=0x5C),dict(lvs=0),dict(lvs=LVS+2),dict(flags=1,mode=0x77),dict(flags=1,mode=0x5A)):
    setup(**kw); e=run_rel()
    assert e==[('wait',OBJ+0x88,0x60B,EVP,0xFFFFFFFF,0,0)],(kw,e); n+=1                       # original wait, stale bits cleared
for m in (0x5B,0x5D):
    setup(flags=1,mode=m); e=run_rel(); assert e==[('wait',OBJ+0x88,0x60B,EVP,PV,0,0)] and state()[0][1]==m and state()[0][3]==0; n+=1
setup(flags=3,mode=0x5C); e=run_rel()
assert e==[('setev',OBJ+0x88,0x200,0),('wait',OBJ+0x88,0x60B,EVP,PV,0,0)] and state()[0][1]==0x5D,e; n+=1
st['wbits']=0x200; e=run_rel(); assert rd(EVP,'<I')==0x200 and not [x for x in e if x[0]=='setev']; st['wbits']=0; n+=1
# ---------------- text + series logic
setup(flags=0,mode=0,cache=56); t,e=run_text(); print(t); assert t.startswith(b'off #0 r0 s0 c1 L0 t0 f100 N'),t; n+=1
setup(flags=9,mode=0x5B,cache=19|(5<<10),shots=1234); st['ap']=56; t,e=run_text(); print(t)
assert t==b'SER #0 r0 s%d c4 L%d t0 f100 N%d'%(1234&63,1234&63,nmodel(56,464)) and state()==(bytes([1,0x5B,0,0]),56|((1234&63)<<10)) and not [x for x in e if x[0]=='start'],t; n+=1
t,e=run_text(); assert not [x for x in e if x[0] in ('start','stop')]; n+=1
# shot 1 (user) -> our AF request
wr(CNT_OBJ,'<I',1235); t,e=run_text(); assert [x for x in e if x[0]=='start']==[('start',CAMCTL,b'\x00\x00',0,0)] and state()[0][:2]==bytes([3,0x5B]); n+=1
t,e=run_text(); assert not [x for x in e if x[0] in ('start','stop')]; n+=1
uc.mem_write(LVS+S.ST+2,b'\x01'); uc.mem_write(LVS+S.ST+3,b'\x92'); t,e=run_text(); assert state()[0][0]==0x17 and not [x for x in e if x[0]=='stop']; n+=1
t,e=run_text(); print(t); assert [x for x in e if x[0]=='stop']==[('stop',CAMCTL)] and state()[0][:2]==bytes([1,0x5C]) and t.startswith(b'REQ #1 r0 s19 c7 L19 t9 '),(t,state()); n+=1
# waiting for the release: nothing happens; release task -> FLY; held AF; shot -> SER and next request
t,e=run_text(); assert not [x for x in e if x[0] in ('start','stop')] and state()[0][1]==0x5C; n+=1
run_rel(); assert state()[0][1]==0x5D; n+=1
run_step(); assert state()[0][3]==0x92; n+=1
t,e=run_text(); print(t); assert t.startswith(b'FLY #1 r0 s19 c8 L19 t9 ') and not [x for x in e if x[0]=='start']; n+=1
wr(CNT_OBJ,'<I',1236); t,e=run_text(); assert [x[0] for x in e if x[0]=='start']==['start'] and state()[0][:2]==bytes([0x03,0x5B]) and state()[0][3]==0; n+=1
# step hits END -> still request the frame at END; after that shot: no more steps, loop stays SER
uc.mem_write(LVS+S.ST+3,b'\x93'); run_text(); t,e=run_text(); assert [x for x in e if x[0]=='stop'] and state()[0][:2]==bytes([1,0x5C]); n+=1
run_rel(); wr(CNT_OBJ,'<I',1237); t,e=run_text(); print(t); assert not [x for x in e if x[0]=='start'] and state()[0][1]==0x5B and b' END' in t and (state()[1]>>10)==(1237&63); n+=1
e=run_rel(); assert not [x for x in e if x[0]=='setev']; n+=1
wr(CNT_OBJ,'<I',1238); t,e=run_text(); assert not [x for x in e if x[0]=='start']; n+=1
# user shot while REQ/FLY (release did not happen) continues the loop
for m in (0x5C,0x5D):
    setup(flags=1,mode=m,cache=56|(10<<10),shots=11); t,e=run_text(); assert [x[0] for x in e if x[0]=='start']==['start'] and state()[0][:2]==bytes([3,0x5B]); n+=1
# rejected start -> retry, shot not recorded (mode already SER)
setup(flags=1,mode=0x5D,cache=56|(10<<10),shots=11); st['cs_ret']=0; t,e=run_text(); assert state()==(bytes([0x11,0x5B,0,0]),56|(10<<10)); st['cs_ret']=1
assert b' r1 ' in t,t
t,e=run_text(); assert state()[0][0]==3 and (state()[1]>>10)==11 and b' r0 ' in t,t; n+=1
setup(flags=1|0xe0,mode=0x5B,cache=56|(10<<10),shots=11); st['cs_ret']=0; run_text(); assert state()[0][0]==0xf1; run_text(); assert state()[0][0]==0xf1; st['cs_ret']=1; n+=1
for fm,exp in ((2,6),(0,0),(4,4),(0x102,6)):
    setup(flags=1,mode=0x5B,cache=56,shots=5); st['fm']=fm; t,e=run_text(); assert [x for x in e if x[0]=='start'][0][2]==bytes([0,exp]); n+=1
st['fm']=0
for kw,mg in ((dict(camctl=0),None),(dict(camctl=CAMCTL+2),None),(dict(),0),(dict(),0x02000000)):
    setup(flags=1,mode=0x5B,cache=19|(3<<10),shots=9,**kw)
    if mg is not None: st['mgr']=mg
    st['ap']=80; t,e=run_text(); assert not [x for x in e if x[0]=='start'] and state()[1]==80|(3<<10); n+=1
st['ap']=56
setup(flags=1,mode=0x5B,cache=35|(3<<10),shots=9,cam=0); t,e=run_text(); assert not [x for x in e if x[0] in ('ap','start')]; n+=1
setup(flags=1,mode=0x5A,cache=56,shots=99); t,e=run_text(); assert not [x for x in e if x[0] in ('start','stop')] and t.startswith(b'off'); n+=1
setup(flags=1,mode=0x5D,cnt=123,endf=255,cache=990,shots=1); wr(CAF+0x4542,'<H',0x10000-12345); t,e=run_text(); print(t,len(t)); assert len(t)<=40; n+=1
# ---------------- random loop: model of the whole cycle
random.seed(14)
setup(flags=9,mode=0x5B,cache=56,shots=500); run_text()
shots=500; fired=0; tmo=0
for it in range(600):
    a=random.random(); fl=state()[0]
    if a<0.15: shots+=1; wr(CNT_OBJ,'<I',shots)                        # user shot
    elif a<0.35 and fl[0]&2:                                             # our step finishes
        if random.random()<0.5: uc.mem_write(LVS+S.ST+3,bytes([fl[3]|0x80]))   # step started
        elif random.random()<0.08: uc.mem_write(LVS+S.ST+3,bytes([fl[3]|0x83]))
        else: uc.mem_write(LVS+S.ST+2,bytes([(fl[2]+1)&0xff])); uc.mem_write(LVS+S.ST+3,bytes([fl[3]|0x82]))
    elif a<0.55:
        m0=state()[0][1]; e=run_rel(); sv=[x for x in e if x[0]=='setev']
        assert (len(sv)==1)==(m0==0x5C) and waits(e)[0][4]==PV
        if sv: fired+=1
        if sv and random.random()<0.8: shots+=1; wr(CNT_OBJ,'<I',shots) # the release took a picture
    elif a<0.65: m0=state()[0][1]; e=run_step()
    elif a<0.68 and fl[3]&1: run_key(); run_key()                       # user restarts after END
    st['cs_ret']=1 if random.random()<0.9 else 0
    t,e=run_text(); fl=state()[0]
    assert fl[0]&1 and fl[1] in (0x5B,0x5C,0x5D) and len(t)<=40
    if fl[1]!=0x5B: assert not fl[0]&2                                   # never REQ/FLY with our AF pending
    if b' c13 ' in t: tmo+=1
    s=[x for x in e if x[0]=='start']; p=[x for x in e if x[0]=='stop']
    assert len(s)<=1 and len(p)<=1 and not (s and p)
    n+=1
assert fired>10, fired
print('timeouts seen', tmo)
print('focusloop emulator tests passed:',n,'releases',fired)
# exit codes
m=0
for kw,cs,exp in ((dict(),1,b' c12 '),(dict(),0,b' c11 '),(dict(cam=0),1,b' c10 '),(dict(camctl=0),1,b' c2 '),(dict(flags=0),1,b' c1 ')):
    a=dict(flags=1,mode=0x5B,cache=56|(10<<10),shots=11); a.update(kw); setup(**a); st['cs_ret']=cs; t,e=run_text(); assert exp in t,(kw,t); m+=1
st['cs_ret']=1
setup(flags=1,mode=0x5B,cache=56|(11<<10),shots=11); t,e=run_text(); assert b' c8 ' in t; m+=1
setup(flags=3,mode=0x5B,cache=56|(11<<10),shots=11); t,e=run_text(); assert b' c5 ' in t; m+=1
print('exit-code checks',m)
