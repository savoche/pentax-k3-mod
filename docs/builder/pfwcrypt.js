// SPDX-License-Identifier: GPL-2.0-only
//
// Pentax firmware (de)obfuscation: little-endian XOR keystream, the same transform in both directions.
// JavaScript port of pfwcrypt/pfwcrypt.py, which reimplements the algorithm of pfwtool
// (https://github.com/twang2218/pentax-firmware-tool, Tao Wang, building on work by MooseV2, svenpeter42 and
// bootcoder). Because it follows pfwtool's algorithm, this file is licensed under the GNU General Public License
// version 2, not under the license of the rest of this repository. See NOTICE.md and pfwcrypt/COPYING.
//
// Stand-alone: it only defines pfwTransform(Uint8Array) -> Uint8Array (a new array; its own inverse).
(function (root) {
  'use strict';
  function keyOf(dv, off) {
    var iv = [dv.getUint32(off, true), dv.getUint32(off + 4, true), dv.getUint32(off + 8, true), dv.getUint32(off + 12, true)];
    var t0 = (iv[0] + (~iv[2] >>> 0)) >>> 0, t1 = (iv[1] + (~iv[3] >>> 0)) >>> 0;
    var tmp = [t0, t1, ~t0 >>> 0, ~t1 >>> 0], k = new Array(32);
    for (var i = 0; i < 4; i++) for (var j = 0; j < 4; j++) {
      k[i + 8 * j] = (tmp[i] + iv[j] - 1) >>> 0;
      k[i + 8 * j + 4] = (tmp[i] - iv[j] - 1) >>> 0;
    }
    return k;
  }
  function xorRegion(buf, base, ivOff, start, length) {
    if (start % 0x80 || length % 0x80) throw new Error('unaligned region');
    var dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
    var key = keyOf(dv, base + ivOff), p = base + start, nblk = length / 0x80;
    for (var b = 0; b < nblk; b++) {
      var off = b * 0x80 + start;
      for (var w = 0; w < 32; w++, p += 4) dv.setUint32(p, (dv.getUint32(p, true) ^ ((key[w] - off) >>> 0)) >>> 0, true);
    }
  }
  function isCopyright(buf, o) {
    var s = 'Copyright';
    for (var i = 0; i < 9; i++) if (buf[o + i] !== s.charCodeAt(i)) return false;
    return true;
  }
  function pfwTransform(data) {
    var buf = new Uint8Array(data);                    // copy
    if (!isCopyright(buf, 0x124)) throw new Error('not a Pentax firmware image (no "Copyright" at 0x124)');
    var n = buf.length;
    var part = (n > 0x2000014 && isCopyright(buf, 0x200000a)) ? 0x2000000 : 0x1000000;
    xorRegion(buf, 0, 0x100, 0, 0x100);
    xorRegion(buf, 0, 0x100, 0x200, part - 0x200);
    xorRegion(buf, part, 0, 0x80, Math.floor((n - part - 0x80) / 0x80) * 0x80);
    return buf;
  }
  root.pfwTransform = pfwTransform;
  if (typeof module !== 'undefined') module.exports = pfwTransform;
})(typeof window !== 'undefined' ? window : globalThis);
