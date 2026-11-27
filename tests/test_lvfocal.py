import sys, struct, os, _fw
from k3mod import lvfocal as F
from unicorn import *; from unicorn.arm_const import *
code,hook,orig=F.build()
IMG=_fw.image()
TAB=struct.unpack('<38H', IMG[F.FOCAL_TAB-0x02000000:F.FOCAL_TAB-0x02000000+76])
PAGE,W,CAM,STORE,FONT,FTAB,VT,GLY=0x40010000,0x40020000,0x40030000,0x40040000,0x40050000,0x40060000,0x40070000,0x40080000
FONTFN=0x02FF0000
def run(f0=1,f1=0,lens=0,idx=12,low=0,p137=0,widget=W,cam=CAM,store=STORE,preset=None):
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    uc.mem_map(0x02000000,0x01100000); uc.mem_write(0x02000000,IMG)
    uc.mem_map(0x40000000,0x00100000); uc.mem_map(0x40F00000,0x10000)
    uc.mem_write(F.STUB,code)
    for a in (F.LENS_TYPE,F.LV_LOW,F.SET_GET,F.SET_TEXT,FONTFN): uc.mem_write(a,bytes.fromhex('1eff2fe1'))
    uc.mem_write(F.TAIL,bytes.fromhex('feffffea'))
    page=bytearray(0x200); page[0xf0]=f0; page[0xf1]=f1; page[0x137]=p137; struct.pack_into('<I',page,0xb4,cam)
    uc.mem_write(PAGE,bytes(page)); uc.mem_write(CAM+0xc,struct.pack('<I',store))
    uc.mem_write(VT+0xcc,struct.pack('<I',FONTFN)); uc.mem_write(W,struct.pack('<I',VT))
    uc.mem_write(FONT+4,struct.pack('<I',FTAB))
    uc.mem_write(FTAB,b''.join(struct.pack('<I',0x7000+c) for c in range(96)))   # glyph id per char
    g=[0x7000+ord(c)-0x20 for c in (preset or '')]
    uc.mem_write(GLY,b''.join(struct.pack('<I',x) for x in g))
    uc.mem_write(W+0x24,struct.pack('<II',GLY,GLY+4*len(g)))
    out={'text':None,'calls':[]}
    def oc(u,a,s,_):
        r0,r1,r2=(u.reg_read(x) for x in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2))
        if a==F.LENS_TYPE: assert r0==cam; u.reg_write(UC_ARM_REG_R0,lens); out['calls'].append('lens')
        elif a==F.LV_LOW: assert r0==cam; u.reg_write(UC_ARM_REG_R0,low); out['calls'].append('low')
        elif a==F.SET_GET: assert (r0,r1,r2)==(store,0x94,0xff); u.reg_write(UC_ARM_REG_R0,idx|0xab00); out['calls'].append('get')
        elif a==F.SET_TEXT: assert r0==widget; out['text']=bytes(u.mem_read(r1,16)).split(b'\0')[0]
        elif a==FONTFN: assert r0==widget; u.reg_write(UC_ARM_REG_R0,FONT)
    for a in (F.LENS_TYPE,F.LV_LOW,F.SET_GET,F.SET_TEXT,FONTFN): uc.hook_add(UC_HOOK_CODE,oc,begin=a,end=a)
    SP=0x40F0F000; uc.mem_write(SP+0x28,struct.pack('<I',0))
    keep={UC_ARM_REG_R5:0x5555,UC_ARM_REG_R9:0x9999,UC_ARM_REG_R10:0xAAAA,UC_ARM_REG_R11:0xBBBB,UC_ARM_REG_R6:PAGE,UC_ARM_REG_R8:widget}
    for r,v in keep.items(): uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_R4,0); uc.reg_write(UC_ARM_REG_R7,0); uc.reg_write(UC_ARM_REG_SP,SP)
    uc.emu_start(F.STUB,F.TAIL,count=200000)
    assert uc.reg_read(UC_ARM_REG_PC)==F.TAIL and uc.reg_read(UC_ARM_REG_SP)==SP
    for r,v in keep.items(): assert uc.reg_read(r)==v,'reg clobbered'
    out['flag']=struct.unpack('<I',uc.mem_read(SP+0x28,4))[0]; out['r7']=uc.reg_read(UC_ARM_REG_R7); out['r4']=uc.reg_read(UC_ARM_REG_R4)
    return out
n=0
for i,mm in enumerate(TAB):                                      # every table entry
    o=run(idx=i); assert o['text']==f'{mm}mm'.encode() and o['flag']==1 and o['r7']==0 and o['r4']==0,(i,o); n+=1
for lens in (0,1,2):
    o=run(lens=lens); assert o['text']==b'50mm' and o['flag']==1; n+=1
for lens in (3,4,7,0xff):                                        # lens reports its own focal length -> nothing
    o=run(lens=lens); assert o['text'] is None and o['flag']==0 and o['r7']==0; n+=1
for kw in (dict(f0=0),dict(f0=4),dict(f0=2),dict(f1=1),dict(widget=0),dict(cam=0),dict(store=0),dict(idx=38),dict(idx=200)):
    o=run(**kw); assert o['text'] is None and o['flag']==0 and o['r7']==0 and o['r4']==0,(kw,o); n+=1
o=run(f0=5); assert o['text']==b'50mm' and o['flag']==1; n+=1
for kw in (dict(low=1),dict(p137=1)):                             # raised by 96 px like firmware's "Debug Mode"
    o=run(**kw); assert o['text']==b'50mm' and o['flag']==1 and o['r7']==1 and o['r4']==0xFFFFFFA0,(kw,o); n+=1
o=run(preset='50mm'); assert o['text'] is None and o['flag']==1, o; n+=1        # unchanged text: no redraw
for p in ('50m','50mmX','55mm',''):
    o=run(preset=p); assert o['text']==b'50mm', (p,o); n+=1
print('emulator tests passed:', n)
