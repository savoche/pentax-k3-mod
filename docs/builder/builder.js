// Browser firmware builder for the Pentax K-3 1.43 mod. Reproduces build.py byte for byte from the manifest that
// tools/export_web.py writes into index.html. Runs entirely locally; nothing is uploaded anywhere.
// Needs pfwTransform() from pfwcrypt.js (a separate, GPL-2.0 file).
(function (root) {
  'use strict';
  var BASE = 0x02000000, FW_SIZE = 0x100f000, CKSUM_WORD = 0x1f0, FW_NAME = 'fwdc220b.bin';

  // ---- sha256 (small, dependency-free; fast enough for 16 MB) ----
  var K = new Uint32Array([0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,
    0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,
    0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,
    0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,
    0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);
  function sha256(bytes) {
    var len = bytes.length, nblk = ((len + 9 + 63) >> 6), buf = new Uint8Array(nblk * 64);
    buf.set(bytes); buf[len] = 0x80;
    var dv = new DataView(buf.buffer), bits = len * 8;
    dv.setUint32(buf.length - 8, Math.floor(bits / 0x100000000)); dv.setUint32(buf.length - 4, bits >>> 0);
    var h = new Uint32Array([0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19]);
    var w = new Uint32Array(64);
    for (var b = 0; b < nblk; b++) {
      for (var i = 0; i < 16; i++) w[i] = dv.getUint32(b * 64 + i * 4);
      for (i = 16; i < 64; i++) {
        var x = w[i - 15], y = w[i - 2];
        var s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3);
        var s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      var a = h[0], c1 = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
      for (i = 0; i < 64; i++) {
        var S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
        var t1 = (hh + S1 + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
        var S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
        var t2 = (S0 + ((a & c1) ^ (a & c) ^ (c1 & c))) | 0;
        hh = g; g = f; f = e; e = (d + t1) | 0; d = c; c = c1; c1 = a; a = (t1 + t2) | 0;
      }
      h[0] += a; h[1] += c1; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }
    var out = '';
    for (i = 0; i < 8; i++) out += ('00000000' + h[i].toString(16)).slice(-8);
    return out;
  }

  // ---- zip: find fwdc220b.bin (stored or deflate) ----
  function u16(b, o) { return b[o] | (b[o + 1] << 8); }
  function u32(b, o) { return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0; }
  async function inflateRaw(data) {
    var ds = new DecompressionStream('deflate-raw');
    var stream = new Blob([data]).stream().pipeThrough(ds);
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function extract(file) {
    var b = new Uint8Array(file);
    if (u32(b, 0) !== 0x04034b50) return b;                       // not a zip: the .bin itself
    var e = b.length - 22;
    while (e >= 0 && u32(b, e) !== 0x06054b50) e--;
    if (e < 0) throw new Error('This zip file looks damaged.');
    var n = u16(b, e + 10), p = u32(b, e + 16);
    for (var i = 0; i < n; i++) {
      var method = u16(b, p + 10), csize = u32(b, p + 20), nl = u16(b, p + 28), el = u16(b, p + 30), cl = u16(b, p + 32);
      var lho = u32(b, p + 42), name = new TextDecoder().decode(b.subarray(p + 46, p + 46 + nl));
      if (name.toLowerCase().endsWith(FW_NAME)) {
        var d = lho + 30 + u16(b, lho + 26) + u16(b, lho + 28), raw = b.subarray(d, d + csize);
        if (method === 0) return raw.slice();
        if (method === 8) return inflateRaw(raw);
        throw new Error('Unsupported compression in the zip file.');
      }
      p += 46 + nl + el + cl;
    }
    throw new Error('No ' + FW_NAME + ' inside this zip file.');
  }

  function wsum(img) {
    var w = new Uint32Array(img.buffer, img.byteOffset, 0x1000000 / 4), s = 0;
    for (var i = 0; i < w.length; i++) s = (s + w[i]) >>> 0;
    return s;
  }
  function hex2bytes(h) {
    var out = new Uint8Array(h.length / 2);
    for (var i = 0; i < out.length; i++) out[i] = parseInt(h.substr(i * 2, 2), 16);
    return out;
  }
  // ---- amode lens list: same parser and table format as k3mod/amode.py (tests/test_web_builder.py compares them) ----
  var FOCAL = [8, 10, 12, 15, 18, 20, 24, 28, 30, 35, 40, 45, 50, 55, 65, 70, 75, 85, 100, 120, 135, 150, 180, 200, 250,
    300, 350, 400, 450, 500, 550, 600, 700, 800, 1000, 1200, 1600, 2000];
  var KIND = { S: 0, M: 1, A: 2 }, NAME_N = 32, ENTRY = 40, MAXN = 102, WS = ' \t\x0b\x0c\xa0﻿';
  function strip(s) {
    var i = 0, j = s.length;
    while (i < j && WS.indexOf(s[i]) >= 0) i++;
    while (j > i && WS.indexOf(s[j - 1]) >= 0) j--;
    return s.slice(i, j);
  }
  function nearest(mm) {
    var best = 0;
    for (var i = 1; i < FOCAL.length; i++) if (Math.abs(FOCAL[i] - mm) < Math.abs(FOCAL[best] - mm)) best = i;
    return best;
  }
  function focalOf(name) {
    var m = /([0-9]+)(?:[ \t]*-[ \t]*([0-9]+))?[ \t]*mm/i.exec(name) || /([0-9]+)(?:[ \t]*-[ \t]*([0-9]+))?[ \t]+f\//i.exec(name);
    if (!m) return null;
    var lo = parseInt(m[1], 10), hi = m[2] ? parseInt(m[2], 10) : lo;
    return (1 <= lo && lo <= hi && hi <= 2000) ? [lo, hi] : null;
  }
  function tenths(s) {
    var m = /^([0-9]+)(?:[.,]([0-9]+))?$/.exec(s);
    if (!m) return null;
    var f = m[2] || '';
    return parseInt(m[1], 10) * 10 + (f ? +f[0] : 0) + (f.length > 1 && f[1] >= '5' ? 1 : 0);
  }
  function zoomSteps(lo, hi) {
    var r = hi / lo, n = r <= 2 ? 3 : r <= 3 ? 4 : r <= 6 ? 5 : 6, out = [];
    for (var i = 0; i < n; i++) {
      var v = FOCAL[nearest(lo * Math.pow(r, i / (n - 1)))];
      if (out.indexOf(v) < 0) out.push(v);
    }
    return out;
  }
  function rsplit3(line) {                              // Python line.rsplit(',', 2)
    var b = line.lastIndexOf(',');
    if (b < 0) return [line];
    var a = b > 0 ? line.lastIndexOf(',', b - 1) : -1;
    if (a < 0) return [line.slice(0, b), line.slice(b + 1)];
    return [line.slice(0, a), line.slice(a + 1, b), line.slice(b + 1)];
  }
  // text -> {entries: [[name, mm, mmHi, f10, kind]], warnings: [...]}
  function parseLenses(text) {
    var entries = [], warn = [], lines = (text || '').split(/\r\n|\r|\n/);
    for (var ln = 1; ln <= lines.length; ln++) {
      var line = strip(lines[ln - 1]);
      if (!line || line[0] === '#' || line[0] === ';') continue;
      var parts = rsplit3(line).map(strip);
      if (parts.length !== 3 || !KIND.hasOwnProperty(parts[2].toUpperCase())) {
        warn.push('line ' + ln + ': expected "name, max aperture, A|S|M": ' + line); continue;
      }
      var name = parts[0], kind = KIND[parts[2].toUpperCase()], f10 = tenths(parts[1]);
      if (f10 === null || !(7 <= f10 && f10 <= 255)) {
        warn.push('line ' + ln + ': max aperture "' + parts[1] + '" is not a number between 0.7 and 25'); continue;
      }
      var fr = focalOf(name);
      if (!fr) { warn.push('line ' + ln + ': no focal length in the name (write e.g. "50mm" or "50 f/1.7"): ' + name); continue; }
      var nm = Array.from(name).map(function (c) { var o = c.codePointAt(0); return o >= 0x20 && o <= 0x7e ? c : '_'; })
        .slice(0, NAME_N - 1).join('');
      if (kind !== 2 && fr[1] > fr[0]) zoomSteps(fr[0], fr[1]).forEach(function (v) { entries.push([nm, v, v, f10, kind]); });
      else entries.push([nm, fr[0], fr[1], f10, kind]);
    }
    if (entries.length > MAXN) {
      warn.push(entries.length + ' entries: only the first ' + MAXN + ' fit');
      entries = entries.slice(0, MAXN);
    }
    return { entries: entries, warnings: warn };
  }
  function lensTable(entries) {
    var b = new Uint8Array(4 + ENTRY * entries.length), dv = new DataView(b.buffer);
    dv.setUint32(0, entries.length, true);
    entries.forEach(function (e, i) {
      var o = 4 + ENTRY * i;
      for (var k = 0; k < e[0].length; k++) b[o + k] = e[0].charCodeAt(k);
      dv.setUint16(o + 32, e[1], true); dv.setUint16(o + 34, e[2], true); b[o + 36] = e[3]; b[o + 37] = e[4];
    });
    return b;
  }
  function bytes2hex(b) { var s = ''; for (var i = 0; i < b.length; i++) s += ('0' + b[i].toString(16)).slice(-2); return s; }
  function applyOps(img, ops, label) {
    ops.forEach(function (op) {
      var o = op.a >= BASE ? op.a - BASE : op.a, nw = hex2bytes(op.new);
      if (op.free !== undefined) {
        for (var i = 0; i < op.free; i++) if (img[o + i] !== 0xff) throw new Error(label + ': area 0x' + op.a.toString(16) + ' is not free');
      } else if (op.old !== undefined) {
        var old = hex2bytes(op.old);
        for (i = 0; i < old.length; i++) if (img[o + i] !== old[i]) throw new Error(label + ': unexpected bytes at 0x' + op.a.toString(16));
      } else if (sha256(img.subarray(o, o + op.len)) !== op.sha) {
        throw new Error(label + ': unexpected code at 0x' + op.a.toString(16));
      }
      img.set(nw, o);
    });
  }

  // selection: {features: ['iso50', ...], zoom: true, lenses: 'text'}. progress(msg) optional.
  async function buildImage(fileBytes, manifest, selection, progress) {
    progress = progress || function () {};
    progress('Reading the file');
    var enc = await extract(fileBytes);
    if (sha256(enc) !== manifest.fw_sha256)
      throw new Error('This is not Ricoh\'s official K-3 firmware 1.43 (' + FW_NAME + '). Please use the original k3_v143.zip from Ricoh, unchanged.');
    progress('Unpacking the firmware');
    var img = pfwTransform(enc);
    if (wsum(img) !== 0) throw new Error('The unpacked firmware fails its checksum.');
    var sel = selection.features.slice();
    Object.keys(manifest.needs || {}).forEach(function (f) {
      if (sel.indexOf(f) >= 0) manifest.needs[f].forEach(function (n) {
        if (sel.indexOf(n) < 0) throw new Error(f + ' needs ' + n);
      });
    });
    progress('Applying the selected features');
    applyOps(img, manifest.marker, 'marker');
    manifest.order.forEach(function (id) {
      if (sel.indexOf(id) < 0) return;
      var f = manifest.features.filter(function (x) { return x.id === id; })[0];
      var ops = f.ops;
      if (f.variants) ops = f.variants[(selection.zoom === false ? 'm' : 'z') + (sel.indexOf('focusloop') >= 0 ? 'l' : '') +
                                       (sel.indexOf('amode') >= 0 ? 'a' : '')];
      if (f.table) {                                     // amode: the lens table in place of the empty one
        var p = parseLenses(selection.lenses || '');
        if (p.warnings.length) throw new Error('Lens list: ' + p.warnings.join('; '));
        var t = lensTable(p.entries);
        if (t.length > f.table.max) throw new Error('lens table too large');
        ops = ops.slice();
        ops[f.table.op] = { a: ops[f.table.op].a, free: t.length, new: bytes2hex(t) };
      }
      applyOps(img, ops, id);
    });
    var dv = new DataView(img.buffer, img.byteOffset, img.byteLength);
    var old = dv.getUint32(CKSUM_WORD, true);
    dv.setUint32(CKSUM_WORD, (old - wsum(img)) >>> 0, true);
    if (wsum(img) !== 0) throw new Error('checksum fix failed');
    progress('Packing the update file');
    var out = pfwTransform(img);
    if (out.length !== FW_SIZE) throw new Error('unexpected output size');
    var back = pfwTransform(out);
    for (var i = 0; i < back.length; i += 1) if (back[i] !== img[i]) throw new Error('round trip failed');
    return { bytes: out, sha256: sha256(out) };
  }
  root.K3Builder = { buildImage: buildImage, sha256: sha256, parseLenses: parseLenses, lensTable: lensTable };
  if (typeof module !== 'undefined') module.exports = root.K3Builder;
})(typeof window !== 'undefined' ? window : globalThis);
