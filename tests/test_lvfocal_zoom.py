import sys, struct, os, _fw
from k3mod import lvfocal as F
from unicorn import *; from unicorn.arm_const import *
code,hook,orig=F.build(True)
# monkeypatch harness to add lens-data stubs
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'test_lvfocal.py')).read()
src=src.split("n=0\n")[0]
src=src.replace("for a in (F.LENS_TYPE,F.LV_LOW,F.SET_GET,F.SET_TEXT,FONTFN): uc.mem_write(a,bytes.fromhex('1eff2fe1'))",
 "for a in (F.LENS_TYPE,F.LV_LOW,F.SET_GET,F.SET_TEXT,FONTFN,F.LD_CTOR,F.LD_FILL,F.LD_DTOR,F.LENS_MM100): uc.mem_write(a,bytes.fromhex('1eff2fe1'))")
src=src.replace("def run(f0=1,","def run(mm100=2400,f0=1,")
src=src.replace("        elif a==FONTFN:","""        elif a==F.LD_CTOR: out['blk']=r0; out['calls'].append('ctor')
        elif a==F.LD_FILL: assert r0==cam and r1==out['blk']; out['calls'].append('fill')
        elif a==F.LENS_MM100: assert r1==out['blk']; u.reg_write(UC_ARM_REG_R0,mm100); out['calls'].append('mm')
        elif a==F.LD_DTOR: assert r0==out['blk']; out['calls'].append('dtor')
        elif a==FONTFN:""")
src=src.replace("    for a in (F.LENS_TYPE,F.LV_LOW,F.SET_GET,F.SET_TEXT,FONTFN): uc.hook_add","    for a in (F.LENS_TYPE,F.LV_LOW,F.SET_GET,F.SET_TEXT,FONTFN,F.LD_CTOR,F.LD_FILL,F.LD_DTOR,F.LENS_MM100): uc.hook_add")
src=src.replace("code,hook,orig=F.build()","code,hook,orig=F.build(True)")
ns={}; exec(compile(src,'zoomharness','exec'),ns); run=ns['run']; TAB=ns['TAB']
n=0
for i,mm in enumerate(TAB):
    o=run(idx=i,lens=1); assert o['text']==f'{mm}mm'.encode() and 'ctor' not in o['calls'],(i,o); n+=1
for lens in (3,4,5,6,7,8,0xff):
    for v,exp in ((2400,b'24mm'),(1849,b'18mm'),(1850,b'19mm'),(5500,b'55mm'),(30000,b'300mm'),(100,b'1mm'),(999900,b'9999mm')):
        o=run(lens=lens,mm100=v)
        assert o['text']==exp and o['flag']==1 and o['calls'][-4:-1]!=[] and o['calls'].count('ctor')==o['calls'].count('dtor')==1,(lens,v,o); n+=1
    for v in (0,49,999901,0xFFFFFFFF):
        o=run(lens=lens,mm100=v); assert o['text'] is None and o['flag']==0 and o['calls'].count('dtor')==1,(lens,v,o); n+=1
o=run(lens=5,mm100=2400,preset='24mm'); assert o['text'] is None and o['flag']==1; n+=1
o=run(lens=5,mm100=2400,f0=4); assert o['text'] is None and o['flag']==0 and 'ctor' not in o['calls']; n+=1
o=run(lens=5,mm100=2400,low=1); assert o['text']==b'24mm' and o['r7']==1 and o['r4']==0xFFFFFFA0; n+=1
print('zoom-build emulator tests passed:', n)
