"""tools/k3usb.py against a model of the K-3 1.43 vendor SCSI handler (0x029415C8 / 0x02942474).

No camera or Windows needed: the transport is replaced by a model of what the firmware does with
each CDB, so the test checks the byte layout (CDBs, little-endian args, status bytes) and that the
tool never sends the group-6 write command.
"""
import os
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import k3usb  # noqa: E402


class FakeCamera:
    """Model of the firmware side: args buffer, group 6 address/length, status block."""

    def __init__(self, mem):
        self.mem = mem              # dict base -> bytearray
        self.args = []
        self.addr = self.length = 0
        self.pending = None         # 'in' after group 6 cmd 2 is armed
        self.status_block = bytes(8)
        self.log = []

    def read_mem(self, a, n):
        for base, b in self.mem.items():
            if base <= a and a + n <= base + len(b):
                return bytes(b[a - base:a - base + n])
        raise AssertionError(f'camera would read unmapped {a:#x}')

    def xfer(self, cdb, direction, data=b'', length=0):
        self.log.append(bytes(cdb))
        assert len(cdb) == 8 and cdb[0] == 0xF0
        op = cdb[1]
        if op == 0x4F:                                   # 0x02942334: length = CDB[4] | CDB[5] << 8
            assert direction == k3usb.WinScsi.DATA_OUT
            n = cdb[4] | cdb[5] << 8
            assert n == len(data) and n % 4 == 0
            self.args = list(struct.unpack(f'<{n // 4}I', data))   # raw word copy = little-endian
            return b''
        if op == 0x24:                                   # 0x02942474: group CDB[2], cmd CDB[3]
            g, c = cdb[2], cdb[3]
            assert g == 6, 'tool should only use group 6'
            assert c != 3, 'tool sent the group-6 WRITE command'
            if c in (0, 1):
                assert direction == k3usb.WinScsi.DATA_NONE
                self.addr, self.length = self.args[0], self.args[1]
                self.status_block = bytes(8)
                return b''
            if c == 2:
                assert direction == k3usb.WinScsi.DATA_IN
                assert length == self.length, 'host transfer length must match the stored length'
                self.status_block = bytes(8)
                return self.read_mem(self.addr, self.length)
            raise AssertionError(f'unexpected cmd {c}')
        if op == 0x26:
            assert direction == k3usb.WinScsi.DATA_IN and length == 8
            return self.status_block
        raise AssertionError(f'unexpected op {op:#x}')


def make_mem():
    rom = bytearray(os.urandom(0x30000))
    rom[0x2941BF4 - 0x2940000:0x2941BF8 - 0x2940000] = b'USBC'
    ram = bytearray(os.urandom(0x1000))
    return {0x02940000: rom, 0x40477000: ram}


def test_read_small_and_layout():
    mem = make_mem()
    cam = FakeCamera(mem)
    k = k3usb.K3(cam)
    d = k.read(0x02941BF0, 0x20)
    assert d[4:8] == b'USBC'
    # first CDB is the arg write with 8 bytes, args little-endian
    assert cam.log[0] == bytes([0xF0, 0x4F, 0, 0, 8, 0, 0, 0])
    assert cam.log[1] == bytes([0xF0, 0x24, 6, 0, 8, 0, 0, 0])
    assert bytes([0xF0, 0x24, 6, 2, 0, 0, 0, 0]) in cam.log


def test_read_multiblock():
    # also checks block boundaries: 0x1F0 blocks are not aligned to the 0x10 start
    mem = make_mem()
    cam = FakeCamera(mem)
    k = k3usb.K3(cam)
    d = k.read(0x02940010, 0x2_8000)
    assert d == bytes(mem[0x02940000][0x10:0x10 + 0x28000])
    reads = [c for c in cam.log if c[1] == 0x24 and c[3] == 2]
    assert len(reads) == -(-0x28000 // k3usb.BLOCK)
    assert k3usb.BLOCK < 0x200                  # bigger reads return zeros on the body


def test_ram_read():
    mem = make_mem()
    k = k3usb.K3(FakeCamera(mem))
    assert k.read(0x40477F78, 4) == bytes(mem[0x40477000][0xF78:0xF7C])


def test_unsafe_ranges_refused():
    k = k3usb.K3(FakeCamera(make_mem()))
    with pytest.raises(k3usb.CameraError):
        k.read(0x10000000, 4)
    with pytest.raises(k3usb.CameraError):
        k.read(0x0300E000, 0x2000)              # runs past the firmware span


def test_write_command_refused():
    k = k3usb.K3(FakeCamera(make_mem()))
    with pytest.raises(k3usb.CameraError):
        k.command(6, 3, 0)


def test_no_write_path_in_source():
    src = open(os.path.join(ROOT, 'tools', 'k3usb.py')).read()
    assert 'CMD_WRITE' not in src
    # the only group-6 command bytes the tool builds are 0 and 2
    assert 'GROUP_DOWNLOAD, CMD_READ' in src and 'GROUP_DOWNLOAD, CMD_SET' in src


def test_busy_then_error_status():
    cam = FakeCamera(make_mem())
    seq = [bytes(7) + b'\x01', bytes(7) + b'\x01', bytes(8)]
    orig = cam.xfer

    def xfer(cdb, direction, data=b'', length=0):
        if cdb[1] == 0x26 and seq:
            cam.log.append(bytes(cdb))
            return seq.pop(0)
        return orig(cdb, direction, data, length)
    cam.xfer = xfer
    k = k3usb.K3(cam)
    assert k.wait()[7] == 0
    cam.xfer = orig
    cam.fail = True

    def failing(cdb, direction, data=b'', length=0):
        r = orig(cdb, direction, data, length)
        if cdb[1] == 0x24:
            cam.status_block = bytes(7) + b'\x05'      # camera reports an error code
        return r
    cam.xfer = failing
    with pytest.raises(k3usb.CameraError):
        k.read_block(0x02941BF0, 4)


def test_patched_ranges_from_manifest():
    built = os.environ.get('K3_BUILT', os.path.join(ROOT, 'build', 'fwdc220b.bin'))
    if not os.path.exists(built) or not os.path.exists(os.path.join(ROOT, 'docs', 'builder', 'index.html')):
        pytest.skip('needs a built image (python build.py --fw ...)')
    img = k3usb.load_flashed_image(built)
    r = k3usb.patched_ranges(img)
    assert len(r) > 20                          # all default features' sites are found
    assert all(img[a - k3usb.BASE:a - k3usb.BASE + n] for a, n in r)
    merged = k3usb.merge(r)
    assert len(merged) < len(r)


def make_log(seq, nent=64, shot_at=()):
    """Synthetic log in the test-19 layout; entry k has m = 2000 + k and shots = 500 + shots taken before k."""
    area = bytearray(b'\xff' * (k3usb.LOG_HDR + nent * 32))
    struct.pack_into('<8I', area, 0, k3usb.LOG_MAGIC, 1, 32, nent, seq, 0x40240000, 77, 500 + len(shot_at))
    for k in range(max(0, seq - nent), seq):
        shots = 500 + sum(1 for s in shot_at if s <= k)
        mf = 1 | (1 << 8) | ((k // 3) << 16)
        struct.pack_into('<8I', area, k3usb.LOG_HDR + (k % nent) * 32, k, mf, shots, 2000 + k,
                         ((2271 + 256) << 16) | ((-200) & 0xffff), (2900 << 16) | 2700, 0x80000000, 0x80000000)
    return area


RING, AE = 0x41234000, 0x40B93AA0


def log_mem(area, ring=RING, vt=k3usb.AE_VTABLE):
    """Camera memory with the 19b chain: [AE_PTR] -> AE object -> slot 1437 -> ring."""
    ae = bytearray(k3usb.AE_SLOT_RING + 4)
    struct.pack_into('<I', ae, 0, vt)
    struct.pack_into('<I', ae, k3usb.AE_SLOT_RING, ring)
    mem = {k3usb.AE_PTR: struct.pack('<I', AE), AE: ae}
    if area is not None:
        mem[RING] = area
    return mem


def test_log_ring_and_releases():
    cam = FakeCamera(log_mem(make_log(100, shot_at=(50, 80))))
    hdr, rows = k3usb.read_log(k3usb.K3(cam))
    assert hdr['seq'] == 100 and len(rows) == 64 and hdr['addr'] == RING
    assert [r['seq'] for r in rows] == list(range(36, 100))         # oldest first across the wrap
    r = rows[0]
    assert r['m'] == 2036 and r['lc'] == -200 and r['z'] == 2527 and r['p'] == 2700 and r['max'] == 2900
    assert r['mode'] == 1 and r['hm'] == 1 and r['e'] is None and r['B'] is None and r['tick'] == 12
    rel = k3usb.releases(rows)
    assert [(s, r['seq']) for s, r in rel] == [(501, 49), (502, 79)]
    hdr, rows = k3usb.read_log(k3usb.K3(cam), last=5)
    assert [r['seq'] for r in rows] == [95, 96, 97, 98, 99]


def test_log_short_and_missing():
    cam = FakeCamera(log_mem(make_log(10)))
    hdr, rows = k3usb.read_log(k3usb.K3(cam))
    assert [r['seq'] for r in rows] == list(range(10))
    for mem, msg in ((log_mem(bytearray(b'\xff' * 0x2100)), 'no log header'),   # junk at the address
                     (log_mem(None, ring=0), 'no log yet'),                     # not allocated yet
                     (log_mem(None, ring=1), 'could not allocate'),             # allocation failed
                     (log_mem(None, ring=0x02B20000), 'unexpected log address'),
                     (log_mem(None, vt=0x1234), 'AE object not found')):
        with pytest.raises(k3usb.CameraError, match=msg):
            k3usb.read_log(k3usb.K3(cam := FakeCamera(mem)))
