#!/usr/bin/env python3
"""Export the patch set for the browser builder (docs/builder/).

    python tools/export_web.py --fw k3_v143.zip

Runs every feature of build.py on the official firmware and records each write as
(address, check, new bytes). The check is the original bytes for short sites (ARM instructions, as the
Python builder already contains), "free" for unused 0xFF areas, or a sha256 for longer original regions,
so no Ricoh code ends up in the manifest. The result is written into docs/builder/index.html between the
MANIFEST markers. The page reproduces build.py byte for byte (checked by tests/test_web_builder.py).
"""
import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import build as B                                                       # noqa: E402
from k3mod import amode                                                 # noqa: E402
from k3mod.firmware import BASE, Image, K3_143_SHA256, decrypt, read_official   # noqa: E402

PAGE = os.path.join(ROOT, 'docs', 'builder', 'index.html')
SHORT = 8


class Recorder(Image):
    def __init__(self, dec):
        super().__init__(dec)
        self.ops = []

    def put(self, a, old, new):
        super().put(a, old, new)
        o = self.off(a)
        if old == b'\xff' * len(old):
            chk = {'free': len(old)}
        elif len(old) <= SHORT:
            chk = {'old': old.hex()}
        else:
            chk = {'sha': hashlib.sha256(old).hexdigest(), 'len': len(old)}
        self.ops.append(dict(a=BASE + o if a >= BASE else o, new=new.hex(), **chk))


def record(dec, fn):
    r = Recorder(dec)
    fn(r)
    return r.ops


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fw', required=True, help='official k3_v143.zip or fwdc220b.bin')
    ap.add_argument('--out', default=PAGE)
    a = ap.parse_args()
    dec = bytes(decrypt(read_official(a.fw)))
    feats = []
    for k, desc in B.FEATURES.items():
        f = {'id': k, 'desc': desc}
        if k == 'lvfocal':
            f['variants'] = {f'{"z" if z else "m"}{"l" if l else ""}{"a" if am else ""}':
                             record(dec, lambda img, z=z, l=l, am=am: B.p_lvfocal(img, z, l, am))
                             for z in (True, False) for l in (False, True) for am in (False, True)}
        elif k == 'amode':
            # recorded with an empty lens list; the page writes its own table (builder.js, same format) in place of
            # the op at PROF, after checking that the area is free
            f['ops'] = record(dec, B.p_amode)
            t = [i for i, op in enumerate(f['ops']) if op['a'] == amode.PROF]
            assert len(t) == 1 and f['ops'][t[0]]['new'] == '00000000'
            f['table'] = {'op': t[0], 'max': amode.PROF + 4 + amode.ENTRY * amode.MAXN - amode.PROF}
        else:
            f['ops'] = record(dec, getattr(B, 'p_' + k))
        feats.append(f)
    man = {'fw_sha256': K3_143_SHA256, 'marker': record(dec, B.p_marker), 'features': feats,
           'order': list(B.FEATURES), 'needs': {'focusloop': ['lvfocal'], 'amode': ['lvfocal']}}
    js = json.dumps(man, separators=(',', ':'))
    page = open(a.out, encoding='utf-8').read()
    s, e = '/*MANIFEST*/', '/*END*/'
    i, j = page.index(s) + len(s), page.index(e)
    open(a.out, 'w', encoding='utf-8', newline='\n').write(page[:i] + js + page[j:])
    print(f'{a.out}: manifest {len(js)} bytes, {sum(len(f.get("ops", [])) for f in feats)} ops + lvfocal variants')


if __name__ == '__main__':
    main()
