#!/usr/bin/env python3
"""Build a modified Pentax K-3 (original, not K-3 II) firmware 1.43 from the official update file.

    python build.py --fw k3_v143.zip                 # all features -> build/fwdc220b.bin
    python build.py --fw fwdc220b.bin --only iso50,shotcount
    python build.py --fw k3_v143.zip --skip facesel --no-zoom
    python build.py --fw k3_v143.zip --lenses "Lens profiles.txt"   # amode with your lens list

The output must not be redistributed: it contains Ricoh's firmware.
"""
import argparse
import os

import capstone

from k3mod import amode, ettr, facesel, focusloop, loupe, lvfocal, menuframe, peakblink, shotcount
from k3mod.firmware import FW_NAME, Image, decrypt, read_official, sha256

FEATURES = {
    'iso50':     'ISO 50/64/80 (extends the ISO range below 100)',
    'shotcount': 'shutter count after the version in MENU > Firmware Info',
    'loupe':     'MF magnifier at the AF point, movable; half-press opens it in MF',
    'lvfocal':   'focal length in Live View (SR setting for manual lenses, lens value for lenses with contacts)',
    'facesel':   'pick the face with the AF-frame toggle button (Face Detection, also in MF)',
    'focusloop': 'automatic focus-bracketing series in Live View, toggled with RAW/Fx (needs lvfocal)',
    'ettr':      'ETTR in Live View with centre-weighted metering: brightest 2 % about 0.4 EV under RAW clipping (use ISO 80 or higher)',
    'menuframe': 'orange side bars on the menu background, so you can see modified firmware is running',
    'peakblink': 'focus peaking blinks in Live View (250 ms on / 250 ms off) instead of staying on',
    'amode':     'manual lenses: rear-dial aperture, Av exposure for K/M lenses, lens list (AE-L + front dial), lens names in EXIF (needs lvfocal)',
}


def p_marker(img):
    # Header text "Version 1.43" -> "Version 1.43 Mod" (both header copies). The updater screen
    # still shows "1.43 -> 1.43" and the camera keeps reporting 1.43; the marker is only in the file.
    for o in (0x159, 0x20059):
        img.put(o + 12, b'      ', b' Mod  ')


def p_iso50(img):
    # ISO floor getter "mov r0,#5; bx lr" (index 5 = ISO 100) -> index 1 (ISO 50).
    img.put(0x026E15C8, bytes.fromhex('1eff2fe1'), bytes.fromhex('1eff2fe1'))
    img.put(0x026E15C4, bytes.fromhex('0500a0e3'), bytes.fromhex('0100a0e3'))


def p_shotcount(img):
    img.assert_free(shotcount.CAVE, 0x200)
    code, hook = shotcount.build()
    img.put_free(shotcount.CAVE, code)
    orig = (0xEB000000 | (((shotcount.SET_TEXT - (shotcount.HOOK + 8)) >> 2) & 0xFFFFFF)).to_bytes(4, 'little')
    img.put(shotcount.HOOK, orig, hook)


def p_loupe(img):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    for n, (a, old, new, _desc) in loupe.patches().items():
        if old is None:                 # sites whose original is checked by shape, not by fixed bytes
            cur = img.orig(a, len(new))
            ins = list(md.disasm(cur, a))
            if n == 'HS3C':
                assert ins[0].mnemonic == 'ldrb' and ins[0].op_str == 'r0, [r4, #0xf0]' and len(ins) == 23, n
            else:
                assert ins[0].mnemonic == 'beq', (n, ins[0].mnemonic)
            old = cur
        img.put(a, old, new)


def p_lvfocal(img, zoom=True, loop=False, am=False):
    img.assert_free(lvfocal.STUB, 0xe00)
    code, hook, orig = lvfocal.build(zoom, focusloop if loop else None, texts=[amode.TEXT] if am else ())
    img.put_free(lvfocal.STUB, code)
    img.put(lvfocal.HOOK, orig, hook)


def p_facesel(img):
    img.assert_free(facesel.CAVE, 0x1000)
    b = facesel.build()
    img.put_free(facesel.KEYCAVE, b['key'])
    img.put_free(facesel.SEL, b['sel'])
    for a, old, new in b['hooks']:
        img.put(a, old, new)


def p_focusloop(img):
    # Runs from lvfocal's text code (p_lvfocal(loop=True)); its two small helpers and the release-task
    # wrapper sit in the free part of lvfocal's slot (0x02AE0C00..0x02AE0FFF).
    img.assert_free(focusloop.CAVE, 0x800)
    b = focusloop.build()
    for k, a in (('key', focusloop.KEYCAVE), ('step', focusloop.STEP), ('ser', focusloop.SERIESF),
                 ('stepn', focusloop.STEPN), ('rel', focusloop.REL), ('tick', focusloop.FLTICK),
                 ('text', focusloop.FLTEXT)):
        img.put_free(a, b[k])
    for a, old, new in b['hooks']:
        img.put(a, old, new)


def p_ettr(img):
    img.assert_free(ettr.CAVE, 0x400)
    b = ettr.build()
    img.put_free(ettr.HM_A, b['code'])
    for a, old, new in b['hooks']:
        img.put(a, old, new)


def p_menuframe(img):
    menuframe.apply(img)


def p_peakblink(img):
    img.assert_free(peakblink.CAVE, 0x100)
    b = peakblink.build()
    assert len(b['code']) <= 0x100
    img.put_free(peakblink.CAVE, b['code'])
    for a, old, new in b['hooks']:
        img.put(a, old, new)


def p_amode(img, lenses=''):
    amode.apply(img, lenses)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fw', help='official k3_v143.zip or the fwdc220b.bin inside it')
    ap.add_argument('--out', default=os.path.join('build', FW_NAME), help='output file (default build/fwdc220b.bin)')
    ap.add_argument('--only', help='comma-separated feature list (default: all)')
    ap.add_argument('--skip', help='comma-separated features to leave out')
    ap.add_argument('--no-zoom', action='store_true', help='lvfocal: manual lenses only, no zoom-lens display')
    ap.add_argument('--lenses', help='amode: lens list file ("name, max aperture, A|S|M" per line)')
    ap.add_argument('--list', action='store_true', help='list features and exit')
    a = ap.parse_args()
    if a.list:
        for k, v in FEATURES.items():
            print(f'{k:10} {v}')
        return
    if not a.fw:
        ap.error('--fw is required (official k3_v143.zip or fwdc220b.bin)')
    feats = list(FEATURES) if not a.only else [f.strip() for f in a.only.split(',') if f.strip()]
    if a.skip:
        feats = [f for f in feats if f not in {s.strip() for s in a.skip.split(',')}]
    bad = [f for f in feats if f not in FEATURES]
    if bad:
        ap.error(f'unknown feature(s): {", ".join(bad)} (see --list)')
    if 'focusloop' in feats and 'lvfocal' not in feats:
        ap.error('focusloop needs lvfocal (it runs from, and shows its status in, the Live View text)')
    if 'amode' in feats and 'lvfocal' not in feats:
        ap.error('amode needs lvfocal (the lens name is shown in the Live View text)')

    lenses = ''
    if a.lenses:
        lenses = open(a.lenses, encoding='utf-8-sig', errors='replace').read()
        entries, warn = amode.parse(lenses)
        if warn:
            ap.error('lens list: ' + '; '.join(warn))
        print(f'lens list: {len(entries)} entries')

    img = Image(decrypt(read_official(a.fw)))
    p_marker(img)
    for f in FEATURES:                  # fixed order, independent of the command line
        if f not in feats:
            continue
        if f == 'lvfocal':
            p_lvfocal(img, zoom=not a.no_zoom, loop='focusloop' in feats, am='amode' in feats)
        elif f == 'amode':
            p_amode(img, lenses)
        else:
            globals()['p_' + f](img)
        print('  +', f)
    out = img.finish()
    n, regions = img.changed_regions()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, 'wb').write(out)
    print(f'{a.out}: {len(out):#x} bytes, {n} bytes changed in {len(regions)} regions')
    print('sha256', sha256(out))
    print('Do not share this file: it contains Ricoh firmware.')


if __name__ == '__main__':
    main()
