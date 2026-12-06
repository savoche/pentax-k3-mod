#!/usr/bin/env python3
"""k3usb: read memory from a Pentax K-3 over USB (read only).

The camera must be in USB mode "MSC" (Setup menu → USB connection → MSC) with an SD card inserted,
connected to a Windows PC. Run from an administrator command prompt if Windows says "access denied".

It uses the camera's vendor SCSI commands, the same ones pkTriggerCord uses for its "download":

    0xF0 0x4F  write arguments  (address, length; 32-bit little-endian words on the K-3)
    0xF0 0x24  execute group 6 command 0  (camera stores address and length)
    0xF0 0x26  read status
    0xF0 0x24  execute group 6 command 2 with a data-in phase (camera sends the bytes)

Firmware 1.43 handles this at 0x029415C8. The same handler also has a raw memory WRITE
(group 6 command 3). This tool never sends it: there is no code path that can.

Commands:
    python k3usb.py list
    python k3usb.py selftest
    python k3usb.py read 0x02941BF0 0x40              (hex dump)
    python k3usb.py read 0x02000000 0x100000 -o rom.bin
    python k3usb.py compare --fw build\\fwdc220b.bin [--range ADDR LEN ...]
    python k3usb.py log [--csv log.csv] [--all]          (test build 19+: metering log)

`compare` decrypts the firmware file you flashed (needs this repository's pfwcrypt) and
checks that the camera's memory holds the same bytes (no extra Python packages needed). With no --range it checks the
patch sites this build contains (from the browser builder's manifest) plus a sample of ROM.
"""
import argparse
import ctypes
import os
import struct
import sys
import time

BASE = 0x02000000
FW_SPAN = 0x0100F000

# Address ranges we allow by default. The camera does not check the address: reading
# unmapped space could hang it (pull the battery to recover). --any-address lifts this.
SAFE_RANGES = [
    (0x02000000, 0x02000000 + FW_SPAN),   # firmware image as mapped at run time
    (0x40000000, 0x48000000),              # main RAM (our state lives at 0x404xxxxx)
]

# Reads of 0x200 bytes (one USB high-speed packet) or more come back as all zeros on the K-3 1.43
# (body test 2026-12-01: 0x1FC fine, 0x200/0x204/0x400/0x1000 zeros at every address tried; probably the
# camera's DMA path for multi-packet transfers). So we read in blocks just under one packet.
BLOCK = 0x1F0

# Parts of the flash the firmware itself rewrites (through its flash driver), so they differ from the file on a
# healthy camera. (0x02000000.. is XIP NOR flash, not RAM.)
RUNTIME_DATA = [
    (0x02200000, 0x10000),   # settings block: 0x0258BE28 copies it to RAM 0x40150000 (body read a55a5aa5 …)
]


def is_runtime_data(a, n):
    return any(lo < a + n and a < lo + ln for lo, ln in RUNTIME_DATA)

GROUP_DOWNLOAD = 0x06
CMD_SET = 0x00           # store address/length
CMD_READ = 0x02          # data-in: send [address, address+length)
# CMD 0x03 (data-out = write memory) is deliberately not defined anywhere in this file.


class CameraError(Exception):
    pass


# --------------------------------------------------------------------------- transport (Windows)

class WinScsi:
    """SCSI pass-through to one Windows device path (\\\\.\\E: or \\\\.\\PhysicalDrive2)."""

    IOCTL_SCSI_PASS_THROUGH_DIRECT = 0x4D014
    IOCTL_STORAGE_QUERY_PROPERTY = 0x2D1400
    DATA_OUT, DATA_IN, DATA_NONE = 0, 1, 2

    def __init__(self, path):
        if os.name != 'nt':
            raise CameraError('the USB transport only works on Windows')
        from ctypes import wintypes
        self.k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k = self.k32
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.DeviceIoControl.restype = wintypes.BOOL
        k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                      ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                      ctypes.c_void_p]
        k.VirtualAlloc.restype = ctypes.c_void_p
        k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.path = path
        GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
        h = k.CreateFileW(path, GENERIC_READ | GENERIC_WRITE, 3, None, 3, 0, None)   # share r/w, OPEN_EXISTING
        if h in (None, ctypes.c_void_p(-1).value):
            err = ctypes.get_last_error()
            hint = ' (run the command prompt as administrator)' if err == 5 else ''
            raise CameraError(f'cannot open {path}: Windows error {err}{hint}')
        self.h = h
        # page-aligned transfer buffer (satisfies any adapter alignment mask)
        self.buf = k.VirtualAlloc(None, 0x10000, 0x3000, 0x04)
        if not self.buf:
            raise CameraError('VirtualAlloc failed')

        class SPTD(ctypes.Structure):
            _fields_ = [('Length', ctypes.c_ushort), ('ScsiStatus', ctypes.c_ubyte), ('PathId', ctypes.c_ubyte),
                        ('TargetId', ctypes.c_ubyte), ('Lun', ctypes.c_ubyte), ('CdbLength', ctypes.c_ubyte),
                        ('SenseInfoLength', ctypes.c_ubyte), ('DataIn', ctypes.c_ubyte),
                        ('DataTransferLength', ctypes.c_ulong), ('TimeOutValue', ctypes.c_ulong),
                        ('DataBuffer', ctypes.c_void_p), ('SenseInfoOffset', ctypes.c_ulong),
                        ('Cdb', ctypes.c_ubyte * 16)]

        class SPTDWB(ctypes.Structure):
            _fields_ = [('sptd', SPTD), ('Filler', ctypes.c_ulong), ('Sense', ctypes.c_ubyte * 32)]
        self.SPTDWB = SPTDWB

    def close(self):
        self.k32.CloseHandle(self.h)

    def query_ids(self):
        """(vendor, product) from IOCTL_STORAGE_QUERY_PROPERTY, as pkTriggerCord checks them."""
        from ctypes import wintypes
        q = (ctypes.c_ubyte * 12)()                 # PropertyId=0, QueryType=0
        out = (ctypes.c_ubyte * 512)()
        n = wintypes.DWORD()
        if not self.k32.DeviceIoControl(self.h, self.IOCTL_STORAGE_QUERY_PROPERTY, q, 12, out, 512,
                                        ctypes.byref(n), None):
            return '', ''
        raw = bytes(out)

        def s(off):
            if not off or off >= len(raw):
                return ''
            return raw[off:raw.index(b'\0', off)].decode('ascii', 'replace').strip()
        vo, po = struct.unpack_from('<II', raw, 12)
        return s(vo), s(po)

    def xfer(self, cdb, direction, data=b'', length=0):
        w = self.SPTDWB()
        w.sptd.Length = ctypes.sizeof(w.sptd)
        w.sptd.CdbLength = len(cdb)
        w.sptd.SenseInfoLength = 32
        w.sptd.SenseInfoOffset = self.SPTDWB.Sense.offset
        w.sptd.TimeOutValue = 10
        # no-data commands go out as DATA_OUT with length 0, as pkTriggerCord sends them
        w.sptd.DataIn = self.DATA_OUT if direction == self.DATA_NONE else direction
        if direction == self.DATA_OUT:
            ctypes.memmove(self.buf, data, len(data))
            length = len(data)
        w.sptd.DataTransferLength = length
        w.sptd.DataBuffer = self.buf if length else None
        for i, b in enumerate(cdb):
            w.sptd.Cdb[i] = b
        from ctypes import wintypes
        n = wintypes.DWORD()
        ok = self.k32.DeviceIoControl(self.h, self.IOCTL_SCSI_PASS_THROUGH_DIRECT, ctypes.byref(w),
                                      ctypes.sizeof(w), ctypes.byref(w), ctypes.sizeof(w), ctypes.byref(n), None)
        if not ok:
            raise CameraError(f'DeviceIoControl failed: Windows error {ctypes.get_last_error()}')
        if w.sptd.ScsiStatus:
            raise CameraError(f'SCSI status {w.sptd.ScsiStatus:#x}, sense {bytes(w.Sense)[:18].hex()}')
        if direction == self.DATA_IN:
            got = w.sptd.DataTransferLength
            return ctypes.string_at(self.buf, got)
        return b''


def candidate_paths():
    paths = [f'\\\\.\\{c}:' for c in 'DEFGHIJKLMNOPQRSTUVWXYZ']
    paths += [f'\\\\.\\PhysicalDrive{i}' for i in range(16)]
    return paths


def find_cameras():
    found = []
    for p in candidate_paths():
        try:
            t = WinScsi(p)
        except CameraError:
            continue
        try:
            v, pr = t.query_ids()
        finally:
            t.close()
        if v.upper() in ('PENTAX', 'RICOHIMG') or 'DIGITAL_CAMERA' in pr.upper():
            found.append((p, v, pr))
    return found


# --------------------------------------------------------------------------- protocol

class K3:
    def __init__(self, t):
        self.t = t

    def write_args(self, *words):
        data = b''.join(struct.pack('<I', w & 0xffffffff) for w in words)
        cdb = bytes([0xF0, 0x4F, 0, 0, len(data) & 0xff, len(data) >> 8, 0, 0])
        self.t.xfer(cdb, WinScsi.DATA_OUT, data)

    def command(self, group, cmd, argbytes):
        if group == GROUP_DOWNLOAD and cmd not in (CMD_SET, CMD_READ):
            raise CameraError('refusing group 6 command other than 0/2 (3 would write memory)')
        self.t.xfer(bytes([0xF0, 0x24, group, cmd, argbytes, 0, 0, 0]), WinScsi.DATA_NONE)

    def status(self):
        s = self.t.xfer(bytes([0xF0, 0x26, 0, 0, 0, 0, 0, 0]), WinScsi.DATA_IN, length=8)
        return s.ljust(8, b'\0')

    def wait(self, timeout=3.0):
        t0 = time.time()
        while True:
            s = self.status()
            if s[7] != 0x01:
                return s
            if time.time() - t0 > timeout:
                raise CameraError('camera stays busy')
            time.sleep(0.02)

    def read_block(self, addr, n):
        self.write_args(addr, n)
        self.command(GROUP_DOWNLOAD, CMD_SET, 8)
        s = self.wait()
        if s[7]:
            raise CameraError(f'set address: camera error {s[7]:#x} (status {s.hex()})')
        data = self.t.xfer(bytes([0xF0, 0x24, GROUP_DOWNLOAD, CMD_READ, 0, 0, 0, 0]), WinScsi.DATA_IN, length=n)
        s = self.wait()
        if s[7]:
            raise CameraError(f'read: camera error {s[7]:#x} (status {s.hex()})')
        return data

    def read(self, addr, n, progress=False, any_address=False):
        check_range(addr, n, any_address)
        out = bytearray()
        while len(out) < n:
            a = addr + len(out)
            blk = min(BLOCK, n - len(out))
            for attempt in range(3):
                try:
                    d = self.read_block(a, blk)
                    break
                except CameraError:
                    if attempt == 2:
                        raise
                    time.sleep(0.2)
            if not d:
                raise CameraError(f'{a:#x}: camera returned no data')
            out += d
            if progress and n > BLOCK:
                print(f'\r  {len(out) * 100 // n:3d}%  {a:#010x}', end='', file=sys.stderr, flush=True)
        if progress and n > BLOCK:
            print(file=sys.stderr)
        return bytes(out[:n])


def check_range(addr, n, any_address):
    if n <= 0:
        raise CameraError('length must be > 0')
    if any_address:
        return
    for lo, hi in SAFE_RANGES:
        if lo <= addr and addr + n <= hi:
            return
    raise CameraError(f'{addr:#x}+{n:#x} is outside the known-safe ranges '
                      + ', '.join(f'{lo:#x}-{hi:#x}' for lo, hi in SAFE_RANGES)
                      + ' (use --any-address only if you know the area is mapped)')


def hexdump(data, addr):
    for i in range(0, len(data), 16):
        row = data[i:i + 16]
        h = ' '.join(f'{b:02x}' for b in row)
        a = ''.join(chr(b) if 32 <= b < 127 else '.' for b in row)
        print(f'{addr + i:08x}  {h:<47}  {a}')


# --------------------------------------------------------------------------- firmware for compare

def _pfwcrypt(data):
    """Run the repo's pfwcrypt (separate GPL-2.0 program) on bytes; the transform is its own inverse."""
    import subprocess
    import tempfile
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tool = os.path.join(here, 'pfwcrypt', 'pfwcrypt.py')
    if not os.path.exists(tool):
        raise CameraError(f'{tool} not found (compare needs the repository\'s pfwcrypt)')
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, 'in.bin'), os.path.join(d, 'out.bin')
        with open(src, 'wb') as f:
            f.write(data)
        r = subprocess.run([sys.executable, '-I', tool, src, dst], capture_output=True, text=True)
        if r.returncode != 0:
            raise CameraError('pfwcrypt failed: ' + (r.stderr.strip() or r.stdout.strip()))
        with open(dst, 'rb') as f:
            return f.read()


def _wsum(img):
    import array
    w = array.array('I', img[:0x1000000])
    if sys.byteorder != 'little':
        w.byteswap()
    return sum(w) & 0xffffffff


def load_flashed_image(path):
    """Decrypt a fwdc220b.bin (official or built, or Ricoh's zip); returns the plain image."""
    if path.lower().endswith('.zip'):
        import zipfile
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith('fwdc220b.bin')]
            if not names:
                raise CameraError(f'{path}: no fwdc220b.bin inside')
            data = z.read(names[0])
    else:
        data = open(path, 'rb').read()
    img = _pfwcrypt(data)
    if _wsum(img) != 0:
        raise CameraError(f'{path}: does not decrypt to a valid K-3 image (checksum)')
    return img


def patched_ranges(img):
    """Patch sites present in this image: every op of the browser builder's manifest whose new
    bytes are in the file (so only the features this build contains)."""
    import json
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    page = os.path.join(here, 'docs', 'builder', 'index.html')
    if not os.path.exists(page):
        return []
    t = open(page, encoding='utf-8').read()
    s, e = '/*MANIFEST*/', '/*END*/'
    try:
        m = json.loads(t[t.index(s) + len(s):t.index(e)])
    except ValueError:
        return []
    ops = list(m.get('marker', []))
    for f in m.get('features', []):
        ops += f.get('ops', [])
        for v in f.get('variants', {}).values():
            ops += v
    out = set()
    for op in ops:
        a, new = op['a'], bytes.fromhex(op['new'])
        o = a - BASE if a >= BASE else a
        if a >= BASE and img[o:o + len(new)] == new:
            out.add((a, len(new)))
    return sorted(out)


def merge(ranges, gap=0x100):
    out = []
    for a, n in sorted(ranges):
        if out and a <= out[-1][0] + out[-1][1] + gap:
            pa, pn = out[-1]
            out[-1] = (pa, max(pn, a + n - pa))
        else:
            out.append((a, n))
    return out


# --------------------------------------------------------------------------- RAM log (test build 19b and later)
#
# Test 19 put the ring at 0x02B20000, but 0x02000000.. is the XIP NOR flash: the stores were ignored. From 19b
# the camera allocates the ring on the heap once and keeps its address in AE grid slot 1437:
#   [0x40477F84] = AE object (vtable 0x02A47034), [AE + 0x16C0] = ring (0 = not yet, 1 = allocation failed).

AE_PTR, AE_VTABLE, AE_SLOT_RING = 0x40477F84, 0x02A47034, 0x16C0
LOG_HDR = 0x100
LOG_MAGIC = 0x474C334B                       # 'K3LG'
Z0 = 2271                                    # AE target at 0 EV compensation (body test 16)
LOG_FIELDS = ['seq', 'tick', 'shots', 'mode', 'hm', 'm', 'lc', 'z', 'p', 'max', 'e', 'B']
MODES = {0: 'multi', 1: 'CW', 2: 'spot', 0xff: '?'}


def _s16(v):
    v &= 0xffff
    return v - 0x10000 if v & 0x8000 else v


def _s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def decode_entry(raw):
    seq, mf, shots, m, lz, pm, e, bv = struct.unpack('<8I', raw)
    inv = 0x80000000
    return dict(seq=seq, tick=mf >> 16, shots=None if shots == 0xffffffff else shots, mode=mf & 0xff,
                hm=(mf >> 8) & 1, m=_s32(m), lc=_s16(lz), z=_s16(lz >> 16), p=_s16(pm), max=_s16(pm >> 16),
                e=None if e == inv else _s32(e), B=None if bv == inv else _s32(bv))


def find_log(cam):
    """Address of the ring header, via the AE object."""
    rd = lambda a: struct.unpack('<I', cam.read(a, 4))[0]
    ae = rd(AE_PTR)
    if not 0x40000000 <= ae < 0x48000000 or ae & 3 or rd(ae) != AE_VTABLE:
        raise CameraError(f'AE object not found ([{AE_PTR:#x}] = {ae:#x}); wrong firmware?')
    ring = rd(ae + AE_SLOT_RING)
    if ring == 0:
        raise CameraError('no log yet: it starts when Live View first shows its info line after power on '
                          '(needs test build 19b or later; switching off clears it)')
    if ring == 1:
        raise CameraError('the camera could not allocate the log buffer (heap full?)')
    if not 0x40000000 <= ring < 0x48000000 or ring & 3:
        raise CameraError(f'unexpected log address {ring:#x} in the AE object')
    return ring


def read_log(cam, last=None):
    """Returns (header dict, list of entries oldest first)."""
    LOG_ADDR = find_log(cam)
    magic, ver, esz, nent, seq, cntp, tick, shots = struct.unpack('<8I', cam.read(LOG_ADDR, 32))
    if magic != LOG_MAGIC:
        raise CameraError(f'no log header at {LOG_ADDR:#x}')
    if esz != 32 or nent == 0 or nent & (nent - 1) or nent > 0x10000:
        raise CameraError(f'unexpected log header (entry size {esz}, {nent} entries)')
    hdr = dict(version=ver, entries=nent, seq=seq, tick=tick, shots=shots, addr=LOG_ADDR)
    count = min(seq, nent)
    if last:
        count = min(count, last)
    first = seq - count
    ent = LOG_ADDR + LOG_HDR
    raw = b''
    i = first
    while i < seq:                      # at most two pieces (ring wrap)
        idx = i & (nent - 1)
        k = min(seq - i, nent - idx)
        raw += cam.read(ent + idx * 32, k * 32, progress=True)
        i += k
    rows = [decode_entry(raw[j:j + 32]) for j in range(0, len(raw), 32)]
    # entries are written by the camera while we read: keep the consecutive run
    out = [r for r in rows if first <= r['seq'] < seq]
    return hdr, out


def releases(rows):
    """For every change of the shutter count: the last metering before it (the exposure the shot started from)."""
    out = []
    for a, b in zip(rows, rows[1:]):
        if a['shots'] is not None and b['shots'] is not None and b['shots'] != a['shots']:
            out.append((b['shots'], a))
    return out


def fmt_row(r):
    ev = lambda v: f'{v / 256:+.2f}'
    e = '' if r['e'] is None else r['e']
    bv = '' if r['B'] is None else r['B']
    return (f"{r['seq']:7d} {r['tick']:6d} {'' if r['shots'] is None else r['shots']:>7} {MODES.get(r['mode'], r['mode']):>5} "
            f"{r['m']:6d} {ev(r['lc']):>6} {ev(r['z'] - Z0):>6} {r['p']:6d} {r['max']:6d} {r['p'] - r['m']:6d} "
            f"{e:>7} {bv:>7}")


LOG_HEAD = (f"{'seq':>7} {'tick':>6} {'shots':>7} {'mode':>5} {'m':>6} {'lc EV':>6} {'comp':>6} {'p':>6} {'max':>6} "
            f"{'p-m':>6} {'e':>7} {'B':>7}")


def cmd_log(args):
    cam = open_camera(args)
    hdr, rows = read_log(cam, args.last)
    print(f"log at {hdr['addr']:#x}: {hdr['seq']} meterings since power on, {len(rows)} read; "
          f"shutter count {hdr['shots']}",
          file=sys.stderr)
    if args.csv:
        import csv
        with open(args.csv, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(LOG_FIELDS + ['comp_ev', 'lc_ev', 'p_minus_m'])
            for r in rows:
                w.writerow([r[k] if r[k] is not None else '' for k in LOG_FIELDS]
                           + [f"{(r['z'] - Z0) / 256:.3f}", f"{r['lc'] / 256:.3f}", r['p'] - r['m']])
        print(f'wrote {len(rows)} rows to {args.csv}', file=sys.stderr)
    rel = releases(rows)
    print(f'{len(rel)} shots in the log (last metering before each shutter count change):')
    print(f"{'shot':>7}  " + LOG_HEAD)
    for shot, r in rel:
        print(f'{shot:7d}  ' + fmt_row(r))
    if args.all:
        print()
        print(LOG_HEAD)
        for r in rows:
            print(fmt_row(r))


# --------------------------------------------------------------------------- commands

def open_camera(args):
    if args.device:
        p = args.device
        if len(p) == 1 or (len(p) == 2 and p[1] == ':'):
            p = f'\\\\.\\{p[0].upper()}:'
        return K3(WinScsi(p))
    cams = find_cameras()
    if not cams:
        raise CameraError('no Pentax camera found. Check: USB mode MSC, SD card inserted, cable in, '
                          'camera on; run as administrator; or pass --device E:')
    if len(cams) > 1:
        pass   # the K-3 shows up several times (both SD slots, volume and disk); any of them works
    print(f'camera: {cams[0][0]}  {cams[0][1]} {cams[0][2]}', file=sys.stderr)
    return K3(WinScsi(cams[0][0]))


def num(s):
    return int(s, 0)


def cmd_list(args):
    cams = find_cameras()
    if not cams:
        print('no Pentax camera found')
    for p, v, pr in cams:
        print(f'{p}  {v} {pr}')


def cmd_selftest(args):
    cam = open_camera(args)
    s = cam.wait()
    print('status:', s.hex())
    # 1.43: the MSC transport's "USBC" CBW signature sits at 0x02941BF4.
    d = cam.read(0x02941BF0, 0x20)
    hexdump(d, 0x02941BF0)
    if b'USBC' in d:
        print('OK: memory read works (found the "USBC" signature where firmware 1.43 has it)')
    else:
        print('Read returned data, but not the expected bytes. Send me the dump above.')
        return 1
    # RAM is readable too (the LV AE object pointer lives at 0x40477F78)
    d2 = cam.read(0x40477F70, 0x10)
    hexdump(d2, 0x40477F70)
    print('OK: RAM read works')
    return 0


def cmd_read(args):
    cam = open_camera(args)
    d = cam.read(args.addr, args.length, progress=True, any_address=args.any_address)
    if args.out:
        with open(args.out, 'wb') as f:
            f.write(d)
        print(f'wrote {len(d)} bytes to {args.out}')
    else:
        hexdump(d, args.addr)


AE_SIZE, MO_SIZE = 0x6CC4, 0x1C00


def cmd_aedump(args):
    """Save the Live View AE object and its metering object (for finding fields by comparing dumps)."""
    cam = open_camera(args)
    rd = lambda a: struct.unpack('<I', cam.read(a, 4))[0]
    ae = rd(AE_PTR)
    if not 0x40000000 <= ae < 0x48000000 or ae & 3 or rd(ae) != AE_VTABLE:
        raise CameraError(f'AE object not found ([{AE_PTR:#x}] = {ae:#x})')
    mo = rd(ae + 0x18)
    blobs = [('ae', ae, cam.read(ae, AE_SIZE, progress=True))]
    if 0x40000000 <= mo < 0x48000000 and not mo & 3:
        blobs.append(('mo', mo, cam.read(mo, MO_SIZE, progress=True)))
    with open(args.out, 'wb') as f:
        for name, a, d in blobs:
            f.write(struct.pack('<4sII', name.encode().ljust(4, b'\0'), a, len(d)) + d)
    print(f"wrote {args.out}: " + ', '.join(f'{n} at {a:#x} ({len(d):#x} bytes)' for n, a, d in blobs))


# Camera singleton (static object, getter 0x026DFB6C); settings store = [cam + 0xC]. Store layout (K-3 1.43):
# block at store+0x14 (magic 0xA55A5AA5), global IDs 0x180..0x27F at store+0x14+0x1A8+(id-0x180) (0x100 bytes),
# banked IDs at store+0x14+0x540+bank*0x418+id, current bank byte at store+0x2380.
CAM_OBJ, STORE_SIZE = 0x4047FA2C, 0x2400
CAM_MGR_OBJ = CAM_OBJ
# global IDs never named as an immediate setting ID in the 1.43 code (first scan, claude notes 2026-12-05)
FREE_CANDIDATES = (0x18D, 0x193, 0x194, 0x19F, 0x1A1, 0x1A6, 0x1A7, 0x1B1, 0x1B5, 0x1B6, 0x1B7, 0x1C7, 0x1CF, 0x1EB,
                   0x1EF, 0x239, 0x242, 0x244, 0x245, 0x246, 0x247, 0x25D, 0x261, 0x26A, 0x26B, 0x26D, 0x26E, 0x26F,
                   0x27E, 0x27F)


def cmd_globals(args):
    """Show the global settings 0x180..0x27F (read only); * marks IDs the firmware code never names directly."""
    cam = open_camera(args)
    rd = lambda a: struct.unpack('<I', cam.read(a, 4))[0]
    st = rd(CAM_OBJ + 0xC)
    if not 0x40000000 <= st < 0x48000000 or st & 3:
        raise CameraError(f'settings store pointer {st:#x} looks wrong')
    blk = st + 0x14
    magic = rd(blk)
    g = cam.read(blk + 0x1A8, 0x100)
    print(f'settings store {st:#x}, block {blk:#x}, magic {magic:#010x} ({"OK" if magic == 0xA55A5AA5 else "unexpected"}), '
          f'current bank {cam.read(st + 0x2380, 1)[0]}')
    for row in range(0, 0x100, 16):
        cells = []
        for k in range(16):
            i = 0x180 + row + k
            cells.append(f"{g[row + k]:02x}{'*' if i in FREE_CANDIDATES else ' '}")
        print(f'{0x180 + row:#05x}: ' + ' '.join(cells))
    nz = [f'{i:#x}={g[i - 0x180]}' for i in FREE_CANDIDATES if g[i - 0x180]]
    print('candidates (*) that are not 0:', ', '.join(nz) if nz else 'none')


def cmd_setdump(args):
    """Save the camera settings store (setting values: store + 0x554 + bank * 0x418 + id)."""
    cam = open_camera(args)
    rd = lambda a: struct.unpack('<I', cam.read(a, 4))[0]
    st = rd(CAM_MGR_OBJ + 0xC)
    if not 0x40000000 <= st < 0x48000000 or st & 3:
        raise CameraError(f'settings store pointer {st:#x} looks wrong')
    d = cam.read(st, STORE_SIZE, progress=True)
    with open(args.out, 'wb') as f:
        f.write(struct.pack('<4sII', b'set', st, len(d)) + d)
    print(f'wrote {args.out}: settings store at {st:#x}, current bank {d[0x2380]}')


def cmd_compare(args):
    img = load_flashed_image(args.fw)
    if args.range:
        ranges = [(num(a), num(n)) for a, n in args.range]
    else:
        ranges = merge(patched_ranges(img))
        if not ranges:
            print('note: no patch sites found (docs/builder/index.html missing?), checking ROM samples only', file=sys.stderr)
        # samples spread over the image: catches a wrong or partial flash
        # (the first 0x1000 bytes are skipped: at run time they read as zeros, not the file's vectors)
        ranges += [(BASE + o, 0x1000) for o in range(0x100000, 0x1000000, 0x100000)]
    cam = open_camera(args)
    bad = 0
    total = 0
    for a, n in ranges:
        want = img[a - BASE:a - BASE + n]
        got = cam.read(a, n, any_address=args.any_address)
        total += n
        if got == want:
            continue
        diffs = [i for i in range(n) if got[i] != want[i]]
        if is_runtime_data(a, n):
            print(f'settings {a:#010x}+{n:#x}: {len(diffs)} bytes differ (camera settings block in flash, expected)')
            continue
        bad += 1
        print(f'MISMATCH {a:#010x}+{n:#x}: {len(diffs)} bytes differ, first at {a + diffs[0]:#010x} '
              f'(camera {got[diffs[0]:diffs[0] + 8].hex()} file {want[diffs[0]:diffs[0] + 8].hex()})')
    print(f'checked {len(ranges)} areas, {total:#x} bytes: '
          + ('all match the file' if not bad else f'{bad} areas differ'))
    if bad:
        print('(code and patch sites should match; another area the firmware writes at run time can also differ)')
    return 1 if bad else 0


def cmd_probe(args):
    """Read the same places with different sizes to see which reads come back as zeros."""
    img = load_flashed_image(args.fw) if args.fw else None
    cam = open_camera(args)
    tests = [(0x02941BF0, n) for n in (0x20, 0x100, 0x1FC, 0x200, 0x204, 0x400, 0x1000)]
    tests += [(0x02AA1000, n) for n in (0x4, 0x20, 0x200, 0x398)]
    tests += [(0x02AE0000, n) for n in (0x20, 0x468)]
    tests += [(0x02300000, n) for n in (0x4, 0x20, 0x1FC, 0x200, 0x1000)]
    tests += [(0x02300004, 0x20), (0x02300010, 0x20), (0x02B10000, 0x20), (0x02000000, 0x20), (0x02000200, 0x20)]
    tests += [(0x02941BF0, 0x20)]                       # the first read again, at the end
    print(f'{"address":>10} {"length":>7}  {"zeros":>6}  {"vs file":>8}  first bytes')
    for a, n in tests:
        d = cam.read(a, n)
        z = d.count(0)
        cmp = ''
        if img is not None:
            want = img[a - BASE:a - BASE + n]
            cmp = 'same' if d == want else f'{sum(x != y for x, y in zip(d, want))} diff'
        print(f'{a:#010x} {n:#7x}  {z:6d}  {cmp:>8}  {d[:12].hex()}')


def main(argv=None):
    ap = argparse.ArgumentParser(description='Read Pentax K-3 memory over USB (MSC mode, read only).')
    ap.add_argument('--device', help='drive letter (E:) or \\\\.\\PhysicalDriveN; default: search')
    ap.add_argument('--any-address', action='store_true', help='allow addresses outside the known-safe ranges')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='list connected Pentax cameras')
    sub.add_parser('selftest', help='read a known firmware signature')
    r = sub.add_parser('read', help='read memory (hex dump, or -o file)')
    r.add_argument('addr', type=num)
    r.add_argument('length', type=num)
    r.add_argument('-o', '--out')
    c = sub.add_parser('compare', help='compare camera memory with a firmware file')
    c.add_argument('--fw', required=True, help='the fwdc220b.bin you flashed (or Ricoh\'s zip)')
    c.add_argument('--range', nargs=2, action='append', metavar=('ADDR', 'LEN'))
    lg = sub.add_parser('log', help='fetch the metering log (test build 19b and later)')
    lg.add_argument('--csv', help='write every entry to this CSV file')
    lg.add_argument('--last', type=num, help='only the newest N entries')
    lg.add_argument('--all', action='store_true', help='also print every entry')
    ad = sub.add_parser('aedump', help='save the Live View AE object + metering object to a file')
    ad.add_argument('out')
    sub.add_parser('globals', help='show the global camera settings 0x180..0x27F (read only)')
    sd = sub.add_parser('setdump', help='save the camera settings store to a file')
    sd.add_argument('out')
    pr = sub.add_parser('probe', help='diagnose reads that come back as zeros')
    pr.add_argument('--fw', help='the flashed fwdc220b.bin, to compare')
    args = ap.parse_args(argv)
    try:
        return {'list': cmd_list, 'selftest': cmd_selftest, 'read': cmd_read,
                'compare': cmd_compare, 'probe': cmd_probe, 'log': cmd_log, 'aedump': cmd_aedump, 'setdump': cmd_setdump,
            'globals': cmd_globals}[args.cmd](args) or 0
    except CameraError as e:
        print('error:', e, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
