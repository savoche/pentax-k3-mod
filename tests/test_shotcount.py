import sys, struct, os, _fw
from k3mod import shotcount as S; import capstone
from unicorn import *
from unicorn.arm_const import *
code, hook = S.build()
md=capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
lits=[i for i in md.disasm(code,S.CAVE) if 'ldr' in i.mnemonic and 'pc' in i.op_str]
print('pc-relative loads:', [(hex(i.address), i.op_str) for i in lits])
def run(mgr_ret, mem, txt=b"Ver:1.43"):
    uc=Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x02000000,0x01000000); uc.mem_map(0x40000000,0x00100000); uc.mem_map(0x40F00000,0x10000)
    uc.mem_write(S.CAVE, code)
    for a in (S.CAM_MGR, S.SET_TEXT): uc.mem_write(a, bytes.fromhex('1eff2fe1'))
    RET=0x02FFFFF0; uc.mem_write(RET, bytes.fromhex('feffffea'))
    for a,v in mem.items(): uc.mem_write(a, struct.pack('<I',v))
    TXT,WID,SP=0x40F08000,0x1234ABCD,0x40F0F000
    uc.mem_write(TXT, txt+b'\0')
    out={'text':None,'mgr':0,'reads':[]}
    def oc(u,a,s,_):
        if a==S.CAM_MGR: out['mgr']+=1; u.reg_write(UC_ARM_REG_R0, mgr_ret)
        elif a==S.SET_TEXT:
            assert u.reg_read(UC_ARM_REG_R0)==WID
            out['text']=bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1),40)).split(b'\0')[0]
    uc.hook_add(UC_HOOK_CODE, oc, begin=S.CAM_MGR, end=S.CAM_MGR)
    uc.hook_add(UC_HOOK_CODE, oc, begin=S.SET_TEXT, end=S.SET_TEXT)
    uc.hook_add(UC_HOOK_MEM_READ, lambda u,acc,a,n,v,d: out['reads'].append(a) if 0x40000000<=a<0x40100000 else None)
    regs_in={r:0x11110000+r for r in (UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8)}
    for r,v in regs_in.items(): uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_R0,WID); uc.reg_write(UC_ARM_REG_R1,TXT); uc.reg_write(UC_ARM_REG_SP,SP); uc.reg_write(UC_ARM_REG_LR,RET)
    uc.emu_start(S.CAVE, RET, count=100000)
    assert uc.reg_read(UC_ARM_REG_PC)==RET and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,v in regs_in.items(): assert uc.reg_read(r)==v, 'callee-saved reg clobbered'
    return out
M,P=0x40001000,0x40002000; n=0
for v in (0,1,9,10,99,100,1000,12345,99999,100000,123456,999999,1000000,4294967295):
    o=run(M,{M+0x40:P,P:v}); assert o['text']==b'Ver:1.43 '+str(v).encode(),(v,o['text']); assert o['mgr']==1; n+=1
for m in (0,0x40001002,0x02000000,0xC0000000,0xFFFFFFFC,0x80000000):
    o=run(m,{}); assert o['text']==b'Ver:1.43 ?' and not o['reads'],(hex(m),o); n+=1
for p in (0,0x40002001,0x01000000,0xC0000004):
    o=run(M,{M+0x40:p}); assert o['text']==b'Ver:1.43 ?' and o['reads'].count(M+0x40)==1,(hex(p),o); n+=1
o=run(M,{M+0x40:P,P:42},txt=b'ABCDEFGHIJKLMNOP'); assert o['text']==b'ABCDEFGHIJKL 42'; n+=1
print('emulator tests passed:', n)
