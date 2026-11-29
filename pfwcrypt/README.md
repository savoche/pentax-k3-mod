# pfwcrypt (GPL-2.0)

Stand-alone tool that obfuscates / deobfuscates Pentax firmware update files (the same XOR transform in both
directions). It is a Python reimplementation of the algorithm in
[pfwtool](https://github.com/twang2218/pentax-firmware-tool) by Tao Wang, building on work by MooseV2,
svenpeter42 and bootcoder.

**License: GNU General Public License version 2** (see [COPYING](COPYING)). This folder is a separate program.
The rest of the repository (PolyForm Noncommercial 1.0.0) does not import or link it; the builder only runs it as
a subprocess on files.

```sh
python pfwcrypt.py fwdc220b.bin k3_dec.bin     # decrypt
python pfwcrypt.py k3_dec.bin fwdc220b.bin     # encrypt again
```
