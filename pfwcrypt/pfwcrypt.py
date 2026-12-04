# SPDX-License-Identifier: GPL-2.0-only
#
# Pentax firmware (de)obfuscation: little-endian XOR keystream, the same transform in both directions.
# Python reimplementation of the algorithm in pfwtool (https://github.com/twang2218/pentax-firmware-tool,
# Tao Wang, building on work by MooseV2, svenpeter42 and bootcoder). Because it follows pfwtool's
# algorithm, this file is licensed under the GNU General Public License version 2, not under the
# license of the rest of this repository. See NOTICE.md and COPYING in this folder.
#
# This is a separate, stand-alone program. The rest of the repository does not import it; the builder only runs
# it as a subprocess on files.
#
# Usage:  python pfwcrypt.py <in.bin> <out.bin>      (the transform is its own inverse)
import struct
import sys

try:
    import numpy as np
except ImportError:          # pure-Python fallback below (a few seconds slower)
    np = None

M = 0xFFFFFFFF


def _key_of(iv):
    t0 = (iv[0] + (~iv[2] & M)) & M
    t1 = (iv[1] + (~iv[3] & M)) & M
    tmp = (t0, t1, ~t0 & M, ~t1 & M)
    k = [0] * 32
    for i in range(4):
        for j in range(4):
            k[i + 8 * j] = (tmp[i] + iv[j] - 1) & M
            k[i + 8 * j + 4] = (tmp[i] - iv[j] - 1) & M
    return k


def _xor_region(buf, base, iv_off, start, length):
    assert start % 0x80 == 0 and length % 0x80 == 0
    key = _key_of(struct.unpack_from('<4I', buf, base + iv_off))
    nblk = length // 0x80
    if np is None:
        pack = struct.Struct('<32I').pack
        ks = b''.join(pack(*[(k - off) & M for k in key]) for off in range(start, start + length, 0x80))
        a = int.from_bytes(bytes(buf[base + start:base + start + length]), 'little')
        buf[base + start:base + start + length] = (a ^ int.from_bytes(ks, 'little')).to_bytes(length, 'little')
        return
    key = np.array(key, dtype=np.uint64)
    offs = (np.arange(nblk, dtype=np.uint64) * 0x80 + start)[:, None]
    ks = ((key[None, :] - offs) & M).astype('<u4')
    a = np.frombuffer(bytes(buf[base + start:base + start + length]), '<u4').reshape(nblk, 32)
    buf[base + start:base + start + length] = (a ^ ks).tobytes()


def transform(data):
    """Obfuscate or deobfuscate a firmware image (the operation is its own inverse)."""
    buf = bytearray(data)
    if buf[0x124:0x12d] != b'Copyright':
        raise ValueError('not a Pentax firmware image (no "Copyright" at 0x124)')
    n = len(buf)
    part = 0x2000000 if n > 0x2000014 and buf[0x200000a:0x2000013] == b'Copyright' else 0x1000000
    _xor_region(buf, 0, 0x100, 0, 0x100)
    _xor_region(buf, 0, 0x100, 0x200, part - 0x200)
    _xor_region(buf, part, 0, 0x80, (n - part - 0x80) // 0x80 * 0x80)
    return buf


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: python pfwcrypt.py <in.bin> <out.bin>')
    out = transform(open(sys.argv[1], 'rb').read())
    open(sys.argv[2], 'wb').write(out)
    print('ok', hex(len(out)))
