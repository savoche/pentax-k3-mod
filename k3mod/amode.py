# K-3 1.43: "A mode" for manual lenses and lens names (feature `amode`). Own code; the mechanisms and hook sites
# follow the K-3 II mod (evilpunisher78: mod_mlens.c, mod_mlav.c, mod_lens.c), mapped to K-3 1.43 and verified side by
# side. The ARM code is C (tools/amode/amode.c), precompiled into k3mod/amode_blob.py; tests/test_amode.py runs it in
# the emulator. Details: docs/features.md#amode.
#
# Lens list (text, one lens per line):  name, max aperture, type   with type
#   S = auto aperture without contacts (K, M, Tokina ...): rear-dial aperture, F-number on screen/EXIF, Av correction
#   M = manual stop-down (M42, preset ...): rear-dial aperture, F-number on screen/EXIF
#   A = lens with contacts (Pentax-A without lens data, or a third-party lens the camera only knows generically):
#       the name goes into EXIF LensModel, nothing else changes
# The focal length comes from the name ("50mm", "10-20mm", or the number before " f/"). S/M zooms become 3..6 entries.
import re
import struct
import keystone
from .amode_blob import BLOB

CAVE, TEXT, PROF, THIRD = 0x02B18000, 0x02B1802C, 0x02B1A000, 0x02B1B000
CAVE_SIZE = 0x3200
FOCAL = [8, 10, 12, 15, 18, 20, 24, 28, 30, 35, 40, 45, 50, 55, 65, 70, 75, 85, 100, 120, 135, 150, 180, 200, 250,
         300, 350, 400, 450, 500, 550, 600, 700, 800, 1000, 1200, 1600, 2000]     # camera's SR focal list (0x02A37366)
KIND = {'S': 0, 'M': 1, 'A': 2}
NAME_N, ENTRY, MAXN = 32, 40, 102
# Lens IDs (LensType series, ID) that ExifTool's Pentax table names without "Pentax" (generic third-party IDs such as
# "Sigma or Tamron Lens (3 44)"): only these lenses with lens data may get an A name.
THIRD_PARTY = ((3, 0), (3, 36), (3, 42), (3, 44), (3, 46), (3, 51), (3, 255), (4, 7), (4, 8), (4, 9), (4, 10), (4, 16), (4, 19), (4, 21), (4, 22), (4, 25), (4, 27), (4, 29), (4, 36), (4, 37), (4, 41), (4, 45), (4, 49), (4, 55), (4, 56), (4, 75), (4, 230), (4, 237), (4, 239), (4, 245), (4, 246), (4, 249), (7, 75), (7, 220), (7, 223), (7, 225), (7, 228), (7, 230), (7, 238), (8, 0), (8, 3), (8, 4), (8, 6), (8, 7), (8, 8), (8, 11), (8, 12), (8, 13), (8, 14), (8, 15), (8, 16), (8, 17), (8, 18), (8, 20), (8, 21), (8, 22), (8, 23), (8, 24), (8, 25), (8, 27), (8, 28), (8, 29), (8, 30), (8, 31), (8, 32), (8, 33), (8, 34), (8, 255), (9, 0), (10, 0))

# (site, original instruction, entry offset in the blob, branch kind)
HOOKS = [
    (0x0252BB78, 'b 0x0252B930', 0x00, 'b'),          # rear dial, Av without A
    (0x0252BB90, 'b 0x0252BB28', 0x04, 'b'),          # rear dial, M without A
    (0x0252BCB4, 'ldr r0, [sp, #0x10]', 0x08, 'b'),   # front dial (all modes): AE-L held -> lens list
    (0x026E7B0C, 'push {r4, r5, r6, lr}', 0x10, 'b'), # F*10 display getter
    (0x0231354C, 'cmp r6, #0', 0x14, 'bl'),           # Live View "F--"
    (0x0236B364, 'mov r1, #0', 0x18, 'b'),            # status screen "F--"
    (0x0250D3D8, 'mov r11, #1', 0x1C, 'b'),           # run-time metering: keep multi-segment
    (0x026E6D10, 'push {r4, r5, r6, r7, r8, lr}', 0x20, 'b'),   # GUI metering predicate 1
    (0x026E6BC4, 'push {r4, r5, r6, r7, r8, lr}', 0x24, 'b'),   # GUI metering predicate 2
    (0x026E6E1C, 'mov r0, #1', 0x28, 'b'),            # forced centre-weighted
    (0x0281A53C, 'push {r4, r5, r6, lr}', 0x30, 'b'), # EXIF dispatcher (FNumber, FocalLength, LensModel)
    (0x025BF3D8, 'bl 0x025BE410', 0x34, 'bl'),        # MakerNote FNumber
    (0x024FC7F0, 'cmp r6, #1', 0x38, 'bl'),           # Av_ref (exposure shift for S lenses)
    (0x024E5C7C, 'bne 0x024E5C68', 0x3C, 'b'),        # aperture lever
    (0x02624EA0, 'bl 0x024E828C', 0x40, 'bl'),        # stop-down metering lever
    (0x02626BCC, 'bl 0x025837E8', 0x44, 'bl'),        # lever for the shot (Kmd 1)
    (0x027B7D9C, 'bl 0x02698C80', 0x48, 'bl'),        # JPEG tag list: add LensModel
    (0x027D7C28, 'bl 0x02698C80', 0x48, 'bl'),        # DNG tag list
    (0x027DC4E0, 'bl 0x02698C80', 0x48, 'bl'),        # PEF tag list
    (0x025BF438, 'bl 0x025BDA00', 0x4C, 'bl'),        # MakerNote FocalLength
]


def hooks():
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    asm = lambda s, a: bytes(ks.asm(s, a)[0])
    return [(a, asm(o, a), asm(f'{k} {CAVE + e:#x}', a)) for a, o, e, k in HOOKS]


def nearest(mm):
    return min(range(len(FOCAL)), key=lambda i: (abs(FOCAL[i] - mm), i))


WS = ' \t\x0b\x0c\xa0\ufeff'                  # what counts as blank around fields (same set in builder.js)


def focal_of(name):
    m = (re.search(r'([0-9]+)(?:[ \t]*-[ \t]*([0-9]+))?[ \t]*mm', name, re.I | re.A)
         or re.search(r'([0-9]+)(?:[ \t]*-[ \t]*([0-9]+))?[ \t]+f/', name, re.I | re.A))
    if not m:
        return None
    lo = int(m.group(1)); hi = int(m.group(2)) if m.group(2) else lo
    return (lo, hi) if 1 <= lo <= hi <= 2000 else None


def tenths(s):
    """'1.7' -> 17, '2' -> 20, '1.25' -> 13 (decimal rounding, same as the browser builder); None if not a number"""
    m = re.fullmatch(r'([0-9]+)(?:[.,]([0-9]+))?', s)
    if not m:
        return None
    f = m.group(2) or ''
    return int(m.group(1)) * 10 + (int(f[0]) if f else 0) + (1 if len(f) > 1 and f[1] >= '5' else 0)


def zoom_steps(lo, hi):
    r = hi / lo
    n = 3 if r <= 2 else 4 if r <= 3 else 5 if r <= 6 else 6
    out = []
    for i in range(n):
        v = FOCAL[nearest(lo * r ** (i / (n - 1)))]
        if v not in out:
            out.append(v)
    return out


def parse(text):
    """lens list text -> (entries [(name, mm, mm_hi, f10, kind)], warnings)"""
    entries, warn = [], []
    for ln, line in enumerate(re.split(r'\r\n|\r|\n', text or ''), 1):
        line = line.strip(WS)
        if not line or line[0] in '#;':
            continue
        parts = [p.strip(WS) for p in line.rsplit(',', 2)]
        if len(parts) != 3 or parts[2].upper() not in KIND:
            warn.append(f'line {ln}: expected "name, max aperture, A|S|M": {line}')
            continue
        name, kind, f10 = parts[0], KIND[parts[2].upper()], tenths(parts[1])
        if f10 is None or not 7 <= f10 <= 255:
            warn.append(f'line {ln}: max aperture "{parts[1]}" is not a number between 0.7 and 25')
            continue
        fr = focal_of(name)
        if not fr:
            warn.append(f'line {ln}: no focal length in the name (write e.g. "50mm" or "50 f/1.7"): {name}')
            continue
        lo, hi = fr
        nm = ''.join(c if 0x20 <= ord(c) <= 0x7E else '_' for c in name)[:NAME_N - 1]
        if kind != 2 and hi > lo:
            entries += [(nm, v, v, f10, kind) for v in zoom_steps(lo, hi)]
        else:
            entries.append((nm, lo, hi, f10, kind))
    if len(entries) > MAXN:
        warn.append(f'{len(entries)} entries: only the first {MAXN} fit')
        entries = entries[:MAXN]
    return entries, warn


def table(entries):
    b = struct.pack('<I', len(entries))
    for nm, mm, hi, f10, kind in entries:
        b += nm.encode('ascii').ljust(NAME_N, b'\0') + struct.pack('<HHBBxx', mm, hi, f10, kind)
    return b


def third_party_bits():
    b = bytearray(512)
    for s, i in THIRD_PARTY:
        b[s * 32 + (i >> 3)] |= 1 << (i & 7)
    return bytes(b)


def apply(img, lens_text=''):
    """blob + lens table + third-party list + hooks. Raises ValueError on a bad lens list."""
    entries, warn = parse(lens_text)
    if warn:
        raise ValueError('lens list: ' + '; '.join(warn))
    img.assert_free(CAVE, CAVE_SIZE)
    assert len(BLOB) <= PROF - CAVE
    img.put_free(CAVE, BLOB)
    img.put_free(PROF, table(entries))
    img.put_free(THIRD, third_party_bits())
    for a, old, new in hooks():
        img.put(a, old, new)
    return entries
