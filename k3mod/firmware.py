"""Load the official K-3 1.43 firmware, patch it safely, and write a flashable image.

Nothing from the Ricoh firmware is stored in this repository: every patch is applied to the
user's own copy and checked byte for byte against what the original is expected to contain.
"""
import hashlib
import io
import struct
import zipfile

import numpy as np

from . import fwcrypt

BASE = 0x02000000
FW_NAME = 'fwdc220b.bin'
FW_SIZE = 0x100f000
# sha256 of the official K-3 firmware 1.43 update file (fwdc220b.bin from Ricoh's k3_v143.zip)
K3_143_SHA256 = 'ad932cd7d577b1fba0bfb1e9ce4c5fe9d682dfb9c3ac5847cfd5350c48318b66'
CKSUM_WORD = 0x1f0          # correction word: 32-bit LE word sum of [0, 0x1000000) must be 0


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def read_official(path):
    """Return the obfuscated official update file from a .bin or the Ricoh .zip."""
    if str(path).lower().endswith('.zip'):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(FW_NAME)]
            if not names:
                raise SystemExit(f'{path}: no {FW_NAME} inside')
            data = z.read(names[0])
    else:
        data = open(path, 'rb').read()
    if sha256(data) != K3_143_SHA256:
        raise SystemExit(f'{path}: this is not the official K-3 firmware 1.43 ({FW_NAME}). '
                         'Download k3_v143.zip from Ricoh Imaging and pass it (or the .bin inside).')
    return data


def wsum(img):
    return int(np.frombuffer(bytes(img[:0x1000000]), '<u4').astype(np.uint64).sum()) & 0xffffffff


def decrypt(enc):
    img = fwcrypt.transform(enc)
    assert wsum(img) == 0, 'decrypted image fails its checksum'
    return img


class Image:
    """A decrypted firmware image with checked patching."""

    def __init__(self, dec):
        self.ref = bytes(dec)
        self.m = bytearray(dec)

    @staticmethod
    def off(a):
        return a - BASE if a >= BASE else a

    def orig(self, a, n):
        o = self.off(a)
        return self.ref[o:o + n]

    def put(self, a, old, new):
        """Replace bytes at address a; refuses unless the current bytes are exactly `old`."""
        o = self.off(a)
        cur = bytes(self.m[o:o + len(old)])
        if cur != old:
            raise AssertionError(f'{a:#x}: expected {old.hex()[:48]} found {cur.hex()[:48]}')
        self.m[o:o + len(new)] = new

    def put_free(self, a, code):
        """Write code into an area that must be unused (0xFF) in the original."""
        self.put(a, b'\xff' * len(code), code)

    def assert_free(self, a, n):
        assert self.orig(a, n) == b'\xff' * n, f'{a:#x}+{n:#x} is not free in this firmware'

    def finish(self):
        """Fix the block-0 checksum and return the obfuscated, flashable update file."""
        old = struct.unpack_from('<I', self.m, CKSUM_WORD)[0]
        struct.pack_into('<I', self.m, CKSUM_WORD, (old - wsum(self.m)) & 0xffffffff)
        assert wsum(self.m) == 0
        enc = fwcrypt.transform(self.m)
        assert len(enc) == FW_SIZE
        assert fwcrypt.transform(enc) == self.m, 'round trip failed'
        return bytes(enc)

    def changed_regions(self):
        d = np.flatnonzero(np.frombuffer(self.ref, np.uint8) != np.frombuffer(bytes(self.m), np.uint8))
        rg = []
        for x in d:
            if rg and x <= rg[-1][1] + 4:
                rg[-1][1] = x
            else:
                rg.append([x, x])
        return len(d), [(BASE + a, BASE + b) for a, b in rg]
