import os, capstone, sys
B=0x02000000
A=open(os.environ['K32_DEC'],'rb').read(); K=open(os.environ['K3_DEC'],'rb').read()
md=capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
def dis(img,a,n): return list(md.disasm(img[a-B:a-B+4*n],a))
def side(name,a2,a3,pre=4,post=4):
    x=dis(A,a2-4*pre,pre+post+1); y=dis(K,a3-4*pre,pre+post+1)
    print(f'== {name}: K-3II {a2:#x}  |  K-3 {a3:#x}')
    for i,j in zip(x,y):
        mark='>>' if i.address==a2 else '  '
        print(f' {mark} {i.mnemonic:7s} {i.op_str:28s} | {j.mnemonic:7s} {j.op_str}')
if __name__=='__main__':
    for arg in sys.argv[1:]:
        n,a2,a3=arg.split(':'); side(n,int(a2,16),int(a3,16))
