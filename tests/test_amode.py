"""Emulator test for k3mod/amode.py (needs K3_FW): the C functions of the blob against Python models."""
import random, struct, math
from amode_emu import *
from unicorn.arm_const import *
n=0
FT=[struct.unpack_from('<H',IMG,0x02A35F88-B+2*i)[0] for i in range(0xD8)]
THR=[103,107,112,117,122,127,133,139,145,151,158,165,172,180,188,196,205,214,223,233,244,254,266,277,290,302,316,330,344,359,375,392,409,427,446,466,487,508,531,554,579,604,631,659,688,718,750,783,818,854,892,931,973,1016,1061,1108,1157,1208,1261,1317,1375,1436,1500,1566,1636,1708,1784,1862,1945,2031,2121,2215,2313,2415,2522,2634,2750,2872,2999,3132]
def avf10(a):
    m=a&7
    if a<0x44 or a>0x94: return 0
    if m in (0,4): return FT[a-0x43]
    if m in (1,7): return FT[0x6c+a-0x43]
    return 0
def f10av(f):
    x=f*10;k=0
    while k<80 and x>=THR[k]: k+=1
    return 0x44+k
def eff(s,pf):
    op=f10av(pf) if pf else 0; f=avf10(s)
    if f and s>op: return f,s
    return (pf if op else 0),op
NOA=(0xA,0xB,0xC,0x11)
fits=lambda kind,noa: (kind!=2) if noa else (kind==2)
def prof_ok(k,noa,idx):
    if not(1<=k<=N) or not fits(ENT[k-1][4],noa): return 0
    return k if PR.nearest(ENT[k-1][1])==idx else 0
# table + parser
assert r32(HK.PROF)==N and N==20
for i,(nm,mm,hi,f,kd) in enumerate(ENT):
    a=HK.PROF+4+40*i; assert bytes(uc.mem_read(a,32)).rstrip(b'\0').decode()==nm and struct.unpack('<HHBB',uc.mem_read(a+32,6))==(mm,hi,f,kd); n+=1
# nearest() == python
for mm in range(1,2100,7): assert call('nearest',mm)==PR.nearest(mm); n+=1
for k in range(0,N+2):
    for noa in (0,1):
        for idx in range(0,38,3): assert call('prof_ok',k,noa,idx)==prof_ok(k,noa,idx); n+=1
# front dial: AE-L + front steps through fitting kinds, sets 0x27E, resets 0x27F and SR focal for S/M
for mode in (0xA,0x3,0xB,0x0):
    noa=mode in NOA; st.update(mode=mode,lens=0,ael=1); st['set']={0x27E:0,0x27F:0x74,0x94:5}
    fit=[i+1 for i,e in enumerate(ENT) if fits(e[4],noa)]
    seq=[0]+fit
    k=0
    for step in range(len(seq)*2+1):
        st['puts']=[]; st['foc']=[]
        assert call('am_front',OBJ,1)==1
        k=seq[(seq.index(k)+1)%len(seq)]
        assert st['set'][0x27E]==k, (mode,step,k,st['set'])
        if k: assert st['foc']==[PR.nearest(ENT[k-1][1])]       # SR focal for S, M and A (no lens data)
        else: assert st['foc']==[]
        if k and ENT[k-1][4]!=2: assert st['set'][0x27F]==0
        n+=1
    for step in range(len(seq)+1):
        assert call('am_front',OBJ,-1)==1; k=seq[(seq.index(k)-1)%len(seq)]; assert st['set'][0x27E]==k; n+=1
# front dial not consumed: no AE-L, lens with data, n=0; a non-fitting stored profile restarts from "none"
st['ael']=0; assert call('am_front',OBJ,1)==0; st['ael']=1; n+=1
st['lens']=3; st['lid']=44; assert call('am_front',OBJ,1)==1; st['lens']=0; n+=1   # third-party lens: A list
assert call('am_front',OBJ,0)==0; n+=1
st['mode']=0xA; a_idx=[i+1 for i,e in enumerate(ENT) if e[4]==2][0]; st['set'][0x27E]=a_idx; call('am_front',OBJ,1)
assert st['set'][0x27E]==[i+1 for i,e in enumerate(ENT) if e[4]!=2][0]; n+=1
st['set'][0x27E]=200; call('am_front',OBJ,1); assert st['set'][0x27E]==[i+1 for i,e in enumerate(ENT) if e[4]!=2][0]; n+=1   # out of range -> treated as 0
# rear dial and display with profiles (S/M, matching SR focal)
st.update(mode=0xA,lens=0)
random.seed(30)
for trial in range(500):
    k=random.randint(0,N); idx=PR.nearest(ENT[k-1][1]) if k and random.random()<0.85 else random.randint(0,37)
    st['set']={0x27E:k,0x27F:random.choice([0,0x5c,0x74,0x94,random.randint(0,255)]),0x94:idx,0x141:random.choice([0,1])}
    kp=prof_ok(k,1,idx); pf=ENT[kp-1][3] if kp else 0
    for j in range(random.randint(1,6)):
        d=random.choice([-2,-1,1,1,2])
        call('am_rear',d); s=st['set'][0x27F]
        if s: assert avf10(s) and s>(f10av(pf) if pf else 0) and s<=0x94
        f,_=eff(s,pf); assert call('am_val',CAM)==(f if f else 0xffffffff); n+=2
# inactive contexts
st['set']={0x27E:4,0x27F:0x74,0x94:PR.nearest(24)}
for m in range(0x20):
    st['mode']=m; r=call('am_val',CAM); assert (r!=0xffffffff)==(m in NOA); n+=1
st['mode']=0xA; st['lens']=3; assert call('am_val',CAM)==0xffffffff; st['lens']=0; n+=1
# LV name only for 3 s after a step, and only for the fitting kind
OUT=0x40730000; TS=SL(1437)
LVS=SL(1430)
for mode,k,mark,now,show in ((0xA,4,4001,5000,True),(0xA,4,1999,5000,False),(0xA,4,0,5000,False),(0x3,4,4001,5000,False),(0x3,a_idx,4001,5000,True),(0xA,a_idx,4001,5000,False)):
    st['mode']=mode; st['set'][0x27E]=k; st['set'][0x94]=PR.nearest(ENT[k-1][1]); w32(TS,mark); w32(LVS,(now-100)|1); st['t']=now; uc.mem_write(OUT,b'\0'*40)
    e=call('am_text',OUT); t=bytes(uc.mem_read(OUT,e-OUT))
    assert (t==(' '+ENT[k-1][0][:24]).encode()) if show else e==OUT, (mode,k,mark,t); n+=1
# LV (re)start: a gap > 1.5 s since the last LV text call marks the name; frequent calls don't
st['mode']=0xA; st['set'].update({0x27E:4,0x94:PR.nearest(24)})
w32(TS,0); w32(LVS,0); st['t']=50000; e=call('am_text',OUT); assert e!=OUT and r32(TS)==50001; n+=1
st['t']=52000; w32(TS,0); call('am_text',OUT); assert r32(TS)==52001; n+=1          # 2 s gap -> new mark
st['t']=52500; call('am_text',OUT); assert r32(TS)==52001 and r32(LVS)==52501; n+=1  # frequent -> keep
for tt in range(53000,55200,500): st['t']=tt; call('am_text',OUT)
st['t']=55200; e=call('am_text',OUT); assert e==OUT; n+=1                           # 3 s passed, LV kept running
st['set'][0x94]=PR.nearest(30); w32(TS,0); w32(LVS,0); st['t']=60000; assert call('am_text',OUT)==OUT; n+=1   # focal changed -> no name
# Sigma/Tamron (lens type 4): A list in any mode, the lens ID is stored in 0x27F, name only while the ID matches
st.update(lens=3,mode=0xA,ael=1,lid=44); st['set']={0x27E:0,0x27F:0x74,0x94:3}; st['foc']=[]
assert call('am_front',OBJ,1)==1 and st['set'][0x27E]==a_idx and st['set'][0x27F]==44 and st['foc']==[]; n+=1
w32(TS,0); w32(LVS,0); st['t']=70000; e=call('am_text',OUT); assert bytes(uc.mem_read(OUT,e-OUT))==(' '+ENT[a_idx-1][0][:24]).encode(); n+=1
st['lid']=45; w32(TS,0); w32(LVS,0); st['t']=80000; assert call('am_text',OUT)==OUT; st['lid']=44; n+=1
assert call('am_val',CAM)==0xffffffff; n+=1                                         # no aperture display for lenses with data
st['lens']=7; assert call('am_front',OBJ,1)==0; n+=1                                # 7 44 = a Pentax ID: stock dial
st['lens']=3; st['lid']=28; assert call('am_front',OBJ,1)==0; n+=1                  # 3 28 = smc PENTAX-F 35-70: stock dial
st['lid']=44
for k in range(0,N+2):
    for sid in (44,45):
        assert call('prof_ok_sig',k,sid,44,3)==(k if 1<=k<=N and ENT[k-1][4]==2 and sid==44 else 0); n+=1
        assert call('prof_ok_sig',k,sid,28,3)==0 and call('prof_ok_sig',k,44,44,7)==0; n+=1
st.update(lens=0,lid=44)
st['t']=100000; st['mode']=0xA
# exposure delta: S profile with matching SR focal and a smaller aperture
for k in range(1,N+1):
    for sv in (0,0x5c,0x74,0x94):
        st['set']={0x27E:k,0x27F:sv,0x94:PR.nearest(ENT[k-1][1])}
        e=ENT[k-1]; exp=0
        if e[4]==0 and e[3]>=10 and avf10(sv): o=f10av(e[3]); exp=sv-o if sv>o else 0
        assert call('am_prof_delta')==exp, (k,sv); n+=1
st['set']={0x27E:4,0x27F:0x74,0x94:PR.nearest(30)}; assert call('am_prof_delta')==0; n+=1     # SR focal changed -> profile off
# EXIF: snapshot-based
PROV=0x40780000; TAG=0x40790000; TB=0x407A0000; CTR=0x40610420; INFO=0x40620000; SHOT=0x40630000; SNAP=SHOT+0x1160
B14=0x407B0000; B18=0x407B1000
def exif_env(k,av,idx,lt=0,src=0,si=True,lid=44):
    w32(PROV+4,CTR); w32(CTR-0x420,0x02A4C6E0 if si else 0x02A4C6E4); w32(CTR+4,INFO); w8(INFO+0x137,src)
    w32(PROV+8,SHOT); w32(PROV+0xC,SNAP); w32(PROV+0x60,SHOT); w8(SHOT+0x61,lt); w8(SHOT+0x65,lid); w8(SNAP+0xEC+0x27E,k); w8(SNAP+0xEC+0x27F,av); w8(SNAP+0xEC+0x94,idx)
    w32(PROV+0x14,B14); w32(PROV+0x18,B18); w32(B14,FVT); w32(B18,FVT)
def tag(tid,buf=TB):
    uc.mem_write(TAG,b'\0'*0x20); w32(TAG,0x02A5F5B8); w16(TAG+4,tid); w32(TAG+0x10,buf); uc.mem_write(TB,b'\0'*0x40)
    if tid==0xA434: w16(TAG+6,2); w32(TAG+8,0x21)
s_idx=lambda k: PR.nearest(ENT[k-1][1])
kS=4; kM=[i+1 for i,e in enumerate(ENT) if e[4]==1][5]; kA=a_idx
for (k,av,idx,lt,src,si,em,exp) in ((kS,0x74,s_idx(kS),0,0,True,0xA,'F'),(kM,0,s_idx(kM),0,0,True,0xB,'F'),(kS,0x74,s_idx(kS),3,0,True,0xA,0),(kS,0x74,s_idx(kS),7,0,True,0xA,0),
                                    (kS,0x74,s_idx(kS),0,2,True,0xA,0),(kS,0x74,s_idx(kS),0,3,True,0xA,0),(kS,0x74,s_idx(kS),0,0,False,0xA,0),(kS,0x74,s_idx(kS),0,0,True,0x3,0)):
    exif_env(k,av,idx,lt,src,si); st['emode']=em; tag(0x829D); st['orig']=[]
    assert call('am_exif',PROV,TAG)==0x77 and st['orig']==[(PROV,TAG)]
    w=struct.unpack('<II',uc.mem_read(TB,8)); f,_=eff(av,ENT[k-1][3])
    assert w==((f,10) if exp else (0,0)), (k,em,lt,src,w); n+=1
# no profile, aperture set: FNumber from the aperture alone
exif_env(0,0x74,3); st['emode']=0xA; tag(0x829D); call('am_exif',PROV,TAG); assert struct.unpack('<II',uc.mem_read(TB,8))==(avf10(0x74),10); n+=1
# LensModel: name for S/M in no-A mode, for A in normal mode; empty otherwise; always returns 1
for k,em,show in ((kS,0xA,True),(kM,0xA,True),(kA,0x3,True),(kA,0xA,False),(kS,0x3,False),(0,0xA,False)):
    exif_env(k,0,s_idx(k) if k else 0); st['emode']=em; tag(0xA434)
    assert call('am_exif',PROV,TAG)==1
    t=bytes(uc.mem_read(TB,0x21)).rstrip(b'\0')
    assert t==(ENT[k-1][0].encode() if show else b''), (k,em,t); n+=1
exif_env(kS,0,s_idx(kS)); tag(0xA434,0); assert call('am_exif',PROV,TAG)==1 and r32(TAG+0xC)==0; n+=1     # no buffer -> nothing copied
# exact focal for S/M only
kH=[i+1 for i,e in enumerate(ENT) if e[1]==58][0]
for k,em,fl in ((kH,0xA,58),(kA,0x3,None)):
    exif_env(k,0,s_idx(k)); st['emode']=em
    tag(0x920A); call('am_exif',PROV,TAG); w=struct.unpack('<II',uc.mem_read(TB,8)); assert w==((fl,1) if fl else (0,0)), w
    tag(0xA405); call('am_exif',PROV,TAG); h=struct.unpack('<H',uc.mem_read(TB,2))[0]; assert h==((fl*3)>>1 if fl else 0); n+=2
# MakerNote FNumber / focal
exif_env(kS,0x74,s_idx(kS)); st['emode']=0xA; tag(0x13); st['mn']=[]; call('am_mn',PROV,TAG)
assert st['mn']==[(PROV,TAG)] and struct.unpack('<H',uc.mem_read(TB,2))[0]==avf10(0x74); n+=1
exif_env(kH,0,s_idx(kH)); tag(0x1d); st['mnfl']=[]; assert call('am_mnfl',PROV,TAG)==0x66 and st['mnfl']==[(PROV,TAG)] and r32(TB)==5800; n+=1
exif_env(kA,0,s_idx(kA)); st['emode']=0x3; tag(0x1d); call('am_mnfl',PROV,TAG); assert r32(TB)==0; n+=1
# third-party bitset == ExifTool list
TP=set(A.THIRD_PARTY)
for lt in range(16):
    for i in range(256):
        assert call('third',lt,i)==(1 if (lt,i) in TP else 0); n+=1
# Pentax lens ID in EXIF (F 35-70, 3 28): no name even if one was stored
exif_env(a_idx,28,3,lt=3,lid=28); st['emode']=0x3; tag(0xA434); call('am_exif',PROV,TAG); assert bytes(uc.mem_read(TB,0x21)).rstrip(b'\0')==b''; n+=1
# Sigma in EXIF: name only while the shot's lens ID equals the stored one; no FNumber/focal changes
for lid,show in ((44,True),(45,False)):
    exif_env(a_idx,44,3,lt=3,lid=lid); st['emode']=0x3; tag(0xA434); call('am_exif',PROV,TAG)
    assert bytes(uc.mem_read(TB,0x21)).rstrip(b'\0')==(ENT[a_idx-1][0].encode() if show else b''); n+=1
exif_env(a_idx,44,3,lt=3); tag(0x829D); call('am_exif',PROV,TAG); assert struct.unpack('<II',uc.mem_read(TB,8))==(0,0); n+=1
tag(0x920A); call('am_exif',PROV,TAG); assert struct.unpack('<II',uc.mem_read(TB,8))==(0,0); n+=1
# MakerNote provider uses shot at +0x60 (no +8/+0xC snapshot words)
exif_env(kS,0x74,s_idx(kS)); w32(PROV+8,0); w32(PROV+0xC,0); st['emode']=0xB; tag(0x13); call('am_mn',PROV,TAG)
assert struct.unpack('<H',uc.mem_read(TB,2))[0]==avf10(0x74); n+=1
exif_env(kH,0,s_idx(kH)); w32(PROV+8,0); w32(PROV+0xC,0); st['emode']=0xA; tag(0x1d); call('am_mnfl',PROV,TAG); assert r32(TB)==5800; n+=1
# push: original + an extra 0xA434 ASCII tag; no buffer -> deleted, not pushed
st['push']=[]; st['deleted']=[]; call('am_push',0x40500000,0x40501000)
assert st['push']==[(0x40500000,0x40501000),(0x40500000,0x40780000)] and st['deleted']==[]; n+=1
st['push']=[]; st['ascii_buf']=False; call('am_push',0x40500000,0x40501000); assert st['push']==[(0x40500000,0x40501000)] and st['deleted']==[0x40780000]; st['ascii_buf']=True; n+=1
st['push']=[]; st['alloc']=0; call('am_push',0x40500000,0x40501000); assert st['push']==[(0x40500000,0x40501000)]; st['alloc']=0x40780000; n+=1
print('amode function checks passed:',n)
