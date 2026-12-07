"""The browser builder (docs/builder) must reproduce build.py byte for byte. Needs K3_FW and node.

Runs builder.js + pfwcrypt.js in node on the official file (as .bin and as a deflate zip) for several feature
selections and compares the sha256 with the Python builder. Also compares the amode lens-list parser and table of
builder.js with k3mod/amode.py on random lists.
"""
import json, os, random, subprocess, sys, tempfile, zipfile, hashlib, _fw
ROOT = _fw.ROOT
import build as B
from k3mod import amode
from k3mod.firmware import Image, decrypt, read_official, sha256

fw = os.environ['K3_FW']
enc = read_official(fw)
page = open(os.path.join(ROOT, 'docs', 'builder', 'index.html'), encoding='utf-8').read()
man = page[page.index('/*MANIFEST*/') + 12:page.index('/*END*/')]
assert man != 'null', 'run tools/export_web.py first'

def py_build(feats, zoom, lenses=''):
    img = Image(decrypt(enc)); B.p_marker(img)
    for f in B.FEATURES:
        if f in feats:
            if f == 'lvfocal': B.p_lvfocal(img, zoom, 'focusloop' in feats, 'amode' in feats)
            elif f == 'amode': B.p_amode(img, lenses)
            else: getattr(B, 'p_' + f)(img)
    return sha256(img.finish())

LIST = open(os.path.join(ROOT, 'tests', 'data', 'lenses_test.txt'), encoding='utf-8').read()
ALL = list(B.FEATURES)
cases = [(ALL, True, LIST), (ALL, False, LIST), ([f for f in ALL if f != 'focusloop'], True, LIST), (ALL, True, ''),
         ([f for f in ALL if f != 'amode'], True, ''), ([f for f in ALL if f not in ('amode', 'focusloop')], False, ''),
         ([], True, ''), (['iso50', 'shotcount'], True, ''), (['lvfocal'], False, ''), (['loupe', 'facesel', 'lvfocal', 'focusloop'], True, ''),
         (['ettr', 'menuframe'], True, ''), (['peakblink'], True, ''), (['lvfocal', 'amode'], False, LIST),
         (['lvfocal', 'amode'], True, 'Takumar 55mm, 1.8, M\r\nTamron 70-300mm f/4-5.6, 4, A\n#x\nVivitar 75-205mm, 3,8, S')]

# random lens lists for the parser comparison
rnd = random.Random(7)
def rline():
    name = rnd.choice(['SMC Takumar', 'Sigma', 'Porst', 'Tokina AT-X', 'Æsop ünïcode', 'x\tname', '', '#c', ';c', 'Vivitar Series 1'])
    if rnd.random() < 0.8:
        lo = rnd.choice([8, 9, 11, 14, 17, 22, 24, 28, 35, 50, 55, 70, 85, 100, 135, 200, 300, 400, 500, 800, 2000, 2100, 0])
        hi = lo if rnd.random() < 0.5 else lo + rnd.choice([1, 5, 12, 40, 100, 300, 1500])
        fmt = rnd.choice(['{} {}mm', '{} {}-{}mm', '{} {} - {} MM', '{} {} f/', '{} {}-{} F/', '{} {}mm\u00a0', '{} {}m m'])
        name = fmt.format(name, lo, hi) if fmt.count('{}') == 3 else fmt.format(name, lo)
    fn = rnd.choice(['1.4', '2', '1,7', '1.25', '1.249', '0.6', '0.7', '25', '25.5', '2.8x', '', '16', ' 3.5 '])
    kind = rnd.choice(['S', 'M', 'A', 's', 'a', 'X', '', ' m '])
    sep = rnd.choice([', ', ',', ' , '])
    return rnd.choice([name + sep + fn + sep + kind, name, name + sep + kind, '\ufeff' + name + sep + fn + sep + kind, '  '])
def vline():
    lo = rnd.randint(1, 900); hi = lo if rnd.random() < 0.4 else min(2000, lo + rnd.randint(1, 3 * lo))
    nm = rnd.choice(['Takumar', 'Sigma DL', 'Ünïcode lens with a very long name indeed', 'Tamron SP'])
    nm += f' {lo}mm' if lo == hi else rnd.choice([f' {lo}-{hi}mm', f' {lo} - {hi} f/3.5'])
    return f'{nm}, {rnd.choice(["1.2", "1.4", "2", "2,8", "3.5", "4.5", "5.65", "22"])}, {rnd.choice("SMAsma")}'
lists = [LIST] + ['\n'.join(rline() for _ in range(rnd.randint(0, 40))) for _ in range(300)] + \
        ['\n'.join(vline() for _ in range(rnd.randint(1, 30))) for _ in range(200)] + \
        ['\n'.join(f'Lens {i} 28-300mm, 3.5, S' for i in range(30))] + \
        ['\n'.join(f'Z {lo}-{hi}mm, 4, S' for hi in range(lo + 1, 2001, 23)) for lo in range(1, 600, 2)]
d = tempfile.mkdtemp()
binp = os.path.join(d, 'fwdc220b.bin'); open(binp, 'wb').write(enc)
zipp = os.path.join(d, 'k3_v143.zip')
with zipfile.ZipFile(zipp, 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('k3_v143/fwdc220b.bin', enc)
js = f"""
const fs=require('fs'); require({json.dumps(os.path.join(ROOT,'docs','builder','pfwcrypt.js'))});
const B=require({json.dumps(os.path.join(ROOT,'docs','builder','builder.js'))});
const man={man};
const cases={json.dumps(cases)};
const lists={json.dumps(lists)};
const hex=b=>Array.from(b,x=>('0'+x.toString(16)).slice(-2)).join('');
(async()=>{{
  const parsed=lists.map(t=>{{const p=B.parseLenses(t); return [hex(B.lensTable(p.entries)), p.warnings];}});
  const out=[];
  for (const [i,[f,z,l]] of cases.entries()) {{
    const file = fs.readFileSync(i%2 ? {json.dumps(zipp)} : {json.dumps(binp)});
    const r = await B.buildImage(file.buffer.slice(file.byteOffset, file.byteOffset+file.length), man, {{features:f, zoom:z, lenses:l}});
    out.push(r.sha256);
  }}
  // a wrong file must be refused
  let refused=false; try {{ await B.buildImage(new Uint8Array(1000).buffer, man, {{features:[],zoom:true}}); }} catch(e) {{ refused=true; }}
  // focusloop without lvfocal must be refused
  let dep=false; try {{ const f=fs.readFileSync({json.dumps(binp)}); await B.buildImage(f.buffer.slice(f.byteOffset,f.byteOffset+f.length), man, {{features:['focusloop'],zoom:true}}); }} catch(e) {{ dep=/needs/.test(e.message); }}
  // a bad lens list must be refused
  let badl=false; try {{ const f=fs.readFileSync({json.dumps(binp)}); await B.buildImage(f.buffer.slice(f.byteOffset,f.byteOffset+f.length), man, {{features:['lvfocal','amode'],zoom:true,lenses:'no focal, 2, S'}}); }} catch(e) {{ badl=/Lens list/.test(e.message); }}
  let dep2=false; try {{ const f=fs.readFileSync({json.dumps(binp)}); await B.buildImage(f.buffer.slice(f.byteOffset,f.byteOffset+f.length), man, {{features:['amode'],zoom:true}}); }} catch(e) {{ dep2=/needs/.test(e.message); }}
  console.log(JSON.stringify({{out, refused, dep, badl, dep2, parsed}}));
}})().catch(e=>{{console.error(e); process.exit(1);}});
"""
jsf = os.path.join(d, 't.js'); open(jsf, 'w').write(js)
r = subprocess.run(['node', jsf], capture_output=True, text=True, timeout=600)
assert r.returncode == 0, r.stderr
res = json.loads(r.stdout.strip().splitlines()[-1])
nw = 0
for t, (tab, warn) in zip(lists, res['parsed']):
    e, w = amode.parse(t)
    assert tab == amode.table(e).hex() and warn == w, (t, w, warn)
    nw += bool(w)
print(f'lens parser: {len(lists)} lists identical in builder.js and amode.py ({nw} with warnings)')
for (f, z, l), s in zip(cases, res['out']):
    exp = py_build(f, z, l)
    assert s == exp, (f, z, s, exp)
    print('ok', s[:16], 'zoom' if z else 'no-zoom', ','.join(f) or '(none)', '+ lenses' if l else '')
assert res['refused'] and res['dep'] and res['badl'] and res['dep2']
print('web builder matches build.py for', len(cases), 'selections; bad file, bad lens list and missing dependencies refused')
