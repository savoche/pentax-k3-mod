import os, re, glob, numpy as np, collections, sys, json
B=0x02000000
A=np.frombuffer(open(os.environ['K32_DEC'],'rb').read(),'<u4').astype(np.uint32)   # K-3 II
K=np.frombuffer(open(os.environ['K3_DEC'],'rb').read(),'<u4').astype(np.uint32)     # K-3
END=B+len(A)*4
def mask(w):
    w=w.astype(np.uint32)
    br=((w>>25)&7)==5                        # ARM B/BL/BLX imm
    ptr=(w>=B)&(w<END)                       # literal pointers into ROM
    ram=(w>=0x40000000)&(w<0x40800000)       # RAM pointers (layout may shift)
    out=w.copy()
    out[br]=w[br]&0xff000000
    out[ptr|ram]=0xdeadbeef
    return out
same=np.mean(A[:min(len(A),len(K))]==K[:min(len(A),len(K))]); print(f'identical words at same offset: {same:.1%}')
Am=mask(A); Km=mask(K)
# index K masked words for fast lookup
order=np.argsort(Km,kind='stable'); Ks=Km[order]
def cands(v):
    l=np.searchsorted(Ks,v,'left'); r=np.searchsorted(Ks,v,'right'); return order[l:r]
cnt=collections.Counter(Km.tolist())
def find(addr, pre=6, post=10):
    i=(addr-B)//4; lo=max(i-pre,0); pat=Am[lo:i+post]
    # pick rarest informative word as anchor
    best=None
    for j,v in enumerate(pat):
        if v==0xdeadbeef: continue
        c=cnt.get(int(v),0)
        if best is None or c<best[1]: best=(j,c)
    if best is None or best[1]==0: return []
    j,_=best; hits=[]
    for p in cands(pat[j]):
        s=p-j
        if s<0 or s+len(pat)>len(Km): continue
        if np.array_equal(Km[s:s+len(pat)],pat): hits.append(B+(s+(i-lo))*4)
        if len(hits)>3: break
    return hits
# collect addresses from repo
src=[f for f in glob.glob(os.path.join(os.environ['UPSTREAM'],'tools','**','*'),recursive=True) if re.search(r'\.(py|c|h|ld)$',f)]
addrs=collections.defaultdict(set); patch_addrs=set()
for f in src:
    t=open(f,errors='ignore').read()
    for m in re.finditer(r'0x(0[23][0-9a-fA-F]{6})\b',t):
        a=int(m.group(1),16)
        if B<=a<END: addrs[a&~3].add(f.split('tools/')[1])
        if f.endswith('apply_patch.py') and B<=a<END: patch_addrs.add(a&~3)
# drop addresses inside the mod's own code caves: detect = region where K-3II image is 0x00/0xff (free space)
def is_free(a): i=(a-B)//4; return np.all((A[i:i+4]==0)|(A[i:i+4]==0xffffffff))
res={}
for a in sorted(addrs):
    if is_free(a): res[a]='cave'; continue
    if a<B+0x200: res[a]='header'; continue
    h=find(a)
    if len(h)==0: h=find(a,3,5)   # retry smaller window
    res[a]= 'none' if not h else ('unique' if len(h)==1 else 'ambig')
    if len(h)==1: res[a]=('unique',h[0])
def summary(sel,name):
    c=collections.Counter((v if isinstance(v,str) else v[0]) for a,v in res.items() if a in sel)
    print(name, dict(c), 'total', sum(c.values()))
summary(set(res),'ALL repo addresses:'); summary(patch_addrs,'apply_patch.py only:')
uni=[(a,v[1]) for a,v in res.items() if not isinstance(v,str)]
d=np.array([k-a for a,k in uni]); print('offset K3-K3II for unique matches: median %+#x' % int(np.median(d)), ' identical-address share %.1f%%' % (100*np.mean(d==0)))
json.dump({hex(a):(v if isinstance(v,str) else hex(v[1])) for a,v in res.items()}, open('addr_map.json','w'), indent=0)
