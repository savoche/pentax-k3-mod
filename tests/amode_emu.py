"""Shared unicorn setup for tests/test_amode*.py (needs K3_FW): the real K-3 image with the amode blob, the lens table
from tests/data/lenses_test.txt and the third-party bitset; every firmware function the blob calls is stubbed."""
import os, struct, _fw
from unicorn import *
from unicorn.arm_const import *
from k3mod import amode as A
from k3mod.amode_blob import BLOB, SYMS
PR = HK = A
B=0x02000000; IMG=_fw.image()
NS=dict(SYMS)
ENT,WARN=A.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'data','lenses_test.txt'),encoding='utf-8').read()); N=len(ENT)
assert not WARN, WARN
GUARD,MGR,MGR_VT,AE_VT=0x4040B924,0x40477F78,0x02A52490,0x02A47034
AE=0x40600000; CAM=0x40700000; STORE=0x40740000; OBJ=0x40710000
SL=lambda i: AE+0x4C+4*i
FOC=PR.FOCAL
uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
uc.mem_map(B,0x01100000); uc.mem_write(B,IMG)
uc.mem_write(HK.CAVE,BLOB); uc.mem_write(HK.PROF,PR.table(ENT)); uc.mem_write(HK.THIRD,PR.third_party_bits())
uc.mem_map(0x40000000,0x00800000); uc.mem_map(0x40F00000,0x10000)
RET=0x02FFFFF0; uc.mem_write(RET,bytes.fromhex('feffffea'))
st=dict(lens=0,mode=0xA,ael=0,set={},puts=[],foc=[],t=100000,otmerr=0,citem=0xA,capab=0,emode=0xA,orig=[],mn=[],mnfl=[],push=[],alloc=0x40780000,ascii_buf=True)
def w32(a,v): uc.mem_write(a,struct.pack('<I',v&0xffffffff))
def r32(a): return struct.unpack('<I',uc.mem_read(a,4))[0]
def w8(a,v): uc.mem_write(a,bytes([v&0xff]))
def w16(a,v): uc.mem_write(a,struct.pack('<H',v&0xffff))
def stub(addr,fn):
    def h(u,a,s,_):
        u.reg_write(UC_ARM_REG_R0,fn(u)&0xffffffff); u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,h,begin=addr,end=addr)
R=lambda u,i: u.reg_read([UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3][i])
stub(0x026DFB6C,lambda u:CAM)
stub(0x026E340C,lambda u:st['lens'])
stub(0x026E0960,lambda u:st['mode'])
def setcur(u):
    assert R(u,0)==CAM; return st['set'].get(R(u,1),0)
stub(0x026DFEB4,setcur)
def setput(u):
    assert R(u,0)==STORE and R(u,3)==0 and R(u,1) in (0x27E,0x27F), (hex(R(u,0)),hex(R(u,1)))
    st['puts'].append((R(u,1),R(u,2))); st['set'][R(u,1)]=R(u,2); return 0
stub(0x026EF25C,setput)
def focset(u):
    assert R(u,0)==STORE; st['foc'].append(R(u,1)); st['set'][0x94]=R(u,1); return 0
stub(0x026EF2E0,focset)
def sw(u):
    assert R(u,0)==OBJ+0x58 and R(u,1)==0x13; return st['ael']
stub(0x026DA3E0,sw)
def otm(u,a,s_,_):
    p=R(u,0); u.mem_write(p,struct.pack('<II',0x55,st['t']&0xffffffff)); u.reg_write(UC_ARM_REG_R0,st['otmerr']&0xffffffff); u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
uc.hook_add(UC_HOOK_CODE,otm,begin=0x024C406C,end=0x024C406C)
CAM_STATE=0x40475860; CFG=0x407C0000; CAPO=0x407D0000
def fitem(u):
    assert R(u,0)==CAM_STATE and R(u,1)==0; return st['citem']
stub(0x026DA9B4,fitem)
stub(0x026F2788,lambda u:CFG)
def capab(u):
    assert R(u,0)==CFG and R(u,1)==0x79; return st['capab']
stub(0x026F4E08,capab)
stub(0x028198D4,lambda u:st['emode'])
FVT=0x02BF0000; w32(FVT+8,0x02BF0100); stub(0x02BF0100,lambda u:st['emode'])
def exorig(u,a,s_,_):
    st['orig'].append((R(u,0),R(u,1))); sp=u.reg_read(UC_ARM_REG_SP); r4,r5,r6,lr=struct.unpack('<4I',u.mem_read(sp,16))
    u.reg_write(UC_ARM_REG_R4,r4); u.reg_write(UC_ARM_REG_R5,r5); u.reg_write(UC_ARM_REG_R6,r6)
    u.reg_write(UC_ARM_REG_SP,sp+16); u.reg_write(UC_ARM_REG_R0,0x77); u.reg_write(UC_ARM_REG_PC,lr)
uc.hook_add(UC_HOOK_CODE,exorig,begin=0x0281A540,end=0x0281A540)
stub(0x025BE410,lambda u:(st['mn'].append((R(u,0),R(u,1))),0)[1])
stub(0x025BDA00,lambda u:(st['mnfl'].append((R(u,0),R(u,1))),0x66)[1])
stub(0x02698C80,lambda u:(st['push'].append((R(u,0),R(u,1))),0)[1])
def alloc(u):
    assert R(u,0)==0x18; return st['alloc']
stub(0x026ADCB8,alloc)
def tascii(u):
    o=R(u,0); assert (R(u,1),R(u,2),R(u,3))==(0xA434,2,0x21)
    uc.mem_write(o,struct.pack('<IHHIIII',0x02A5F5B8,0xA434,2,0x21,0,0x407A8000 if st['ascii_buf'] else 0,1)); return 0
stub(0x02778AF0,tascii)
st['deleted']=[]
st['lid']=44
stub(0x026D9E98,lambda u:0); stub(0x026E3404,lambda u:0); stub(0x026DA128,lambda u:0)
def lditem(u):
    assert R(u,1)==0xD; return st['lid']
stub(0x026DA13C,lditem)
stub(0x02778B10,lambda u:(st['deleted'].append(R(u,0)),0)[1])
SP=0x40F0F000
KEEP=[UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11]
def call(fn,*args):
    for i,a in enumerate(args): uc.reg_write([UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3][i],a&0xffffffff)
    for i,r in enumerate(KEEP): uc.reg_write(r,0x1000+i)
    uc.reg_write(UC_ARM_REG_SP,SP); uc.reg_write(UC_ARM_REG_LR,RET)
    uc.emu_start(NS[fn] if isinstance(fn,str) else fn,RET,count=400000)
    assert uc.reg_read(UC_ARM_REG_SP)==SP, fn
    for i,r in enumerate(KEEP): assert uc.reg_read(r)==0x1000+i, fn
    return uc.reg_read(UC_ARM_REG_R0)
def setup_ae(guard=1,mvt=MGR_VT,avt=AE_VT):
    w32(GUARD,guard); w32(MGR,mvt); w32(MGR+0xC,AE); w32(AE,avt); w32(CAM+0xC,STORE)
    w32(0x40419E30,1); w32(0x404801B8+0x18,CAPO)
setup_ae()
