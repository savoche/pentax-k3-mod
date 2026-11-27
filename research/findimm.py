import capstone, sys, struct
B=0x02000000
img=open(sys.argv[1],'rb').read(); imm=sys.argv[2]; lo=int(sys.argv[3],0); hi=int(sys.argv[4],0)
md=capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
def one(a):
    r=list(md.disasm(img[a-B:a-B+4],a)); return r[0] if r else None
for a in range(lo,hi,4):
    i=one(a)
    if i and i.mnemonic in ('movw','add','mov') and i.op_str.endswith(imm):
        ctx=[one(a+4*k) for k in range(1,5)]
        s=' | '.join(f'{c.mnemonic} {c.op_str}' for c in ctx if c)
        print(hex(a), 'STORE' if 'strb' in s else 'read ', s)
