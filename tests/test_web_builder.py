"""The browser builder (docs/builder) must reproduce build.py byte for byte. Needs K3_FW and node.

Runs builder.js + pfwcrypt.js in node on the official file (as .bin and as a deflate zip) for several feature
selections and compares the sha256 with the Python builder.
"""
import json, os, subprocess, sys, tempfile, zipfile, hashlib, _fw
ROOT = _fw.ROOT
import build as B
from k3mod.firmware import Image, decrypt, read_official, sha256

fw = os.environ['K3_FW']
enc = read_official(fw)
page = open(os.path.join(ROOT, 'docs', 'builder', 'index.html'), encoding='utf-8').read()
man = page[page.index('/*MANIFEST*/') + 12:page.index('/*END*/')]
assert man != 'null', 'run tools/export_web.py first'

def py_build(feats, zoom):
    img = Image(decrypt(enc)); B.p_marker(img)
    for f in B.FEATURES:
        if f in feats:
            if f == 'lvfocal': B.p_lvfocal(img, zoom, 'focusloop' in feats)
            else: getattr(B, 'p_' + f)(img)
    return sha256(img.finish())

cases = [(list(B.FEATURES), True), (list(B.FEATURES), False), ([f for f in B.FEATURES if f != 'focusloop'], True),
         ([], True), (['iso50', 'shotcount'], True), (['lvfocal'], False), (['loupe', 'facesel', 'lvfocal', 'focusloop'], True), (['ettr', 'menuframe'], True), (['peakblink'], True)]
d = tempfile.mkdtemp()
binp = os.path.join(d, 'fwdc220b.bin'); open(binp, 'wb').write(enc)
zipp = os.path.join(d, 'k3_v143.zip')
with zipfile.ZipFile(zipp, 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('k3_v143/fwdc220b.bin', enc)
js = f"""
const fs=require('fs'); require({json.dumps(os.path.join(ROOT,'docs','builder','pfwcrypt.js'))});
const B=require({json.dumps(os.path.join(ROOT,'docs','builder','builder.js'))});
const man={man};
const cases={json.dumps(cases)};
(async()=>{{
  const out=[];
  for (const [i,[f,z]] of cases.entries()) {{
    const file = fs.readFileSync(i%2 ? {json.dumps(zipp)} : {json.dumps(binp)});
    const r = await B.buildImage(file.buffer.slice(file.byteOffset, file.byteOffset+file.length), man, {{features:f, zoom:z}});
    out.push(r.sha256);
  }}
  // a wrong file must be refused
  let refused=false; try {{ await B.buildImage(new Uint8Array(1000).buffer, man, {{features:[],zoom:true}}); }} catch(e) {{ refused=true; }}
  // focusloop without lvfocal must be refused
  let dep=false; try {{ const f=fs.readFileSync({json.dumps(binp)}); await B.buildImage(f.buffer.slice(f.byteOffset,f.byteOffset+f.length), man, {{features:['focusloop'],zoom:true}}); }} catch(e) {{ dep=/needs/.test(e.message); }}
  console.log(JSON.stringify({{out, refused, dep}}));
}})().catch(e=>{{console.error(e); process.exit(1);}});
"""
jsf = os.path.join(d, 't.js'); open(jsf, 'w').write(js)
r = subprocess.run(['node', jsf], capture_output=True, text=True, timeout=600)
assert r.returncode == 0, r.stderr
res = json.loads(r.stdout.strip().splitlines()[-1])
for (f, z), s in zip(cases, res['out']):
    exp = py_build(f, z)
    assert s == exp, (f, z, s, exp)
    print('ok', s[:16], 'zoom' if z else 'no-zoom', ','.join(f) or '(none)')
assert res['refused'] and res['dep']
print('web builder matches build.py for', len(cases), 'selections; bad file and missing dependency refused')
