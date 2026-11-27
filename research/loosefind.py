import os, numpy as np, capstone, sys
B=0x02000000
A=np.frombuffer(open(os.environ['K32_DEC'],'rb').read(),'<u4'); K=np.frombuffer(open(os.environ['K3_DEC'],'rb').read(),'<u4')
def mask(w):
    w=w.astype(np.uint32).copy(); br=((w>>25)&7)==5; w[br]&=0xff000000
    lit=((w&0x0f7f0000)==0x051f0000); w[lit]&=0xfffff000
    movw=((w&0x0ff00000)==0x03000000); w[movw]&=0xfff0f000          # movw: drop imm16
    ldst=((w&0x0e000000)==0x04000000); w[ldst]&=0xfffff000            # ldr/str imm12 offsets
    ldsth=((w&0x0e400090)==0x00400090); w[ldsth]&=0xfffff0f0           # ldrh/strh/ldrsb imm8
    w[((w>=B)&(w<0x0300f000))|((w>=0x40000000)&(w<0x40800000))]=0xdeadbeef; return w
Am,Km=mask(A),mask(K)
def find(a,n=24):
    i=(a-B)//4; pat=Am[i:i+n]
    return [B+j*4 for j in np.flatnonzero(Km==pat[0]) if np.array_equal(Km[j:j+n],pat)]
if __name__=='__main__':
    for s in sys.argv[1:]:
        a=int(s,16); print(hex(a),'->',[hex(x) for x in find(a)])
