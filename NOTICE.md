# Notices

## Firmware

This repository contains no Ricoh/Pentax firmware, original or modified. The patches refer to
addresses in the official K-3 firmware 1.43 and are applied at build time to the user's own copy of
the update file, which the builder identifies by its sha256. Built images (`build/`, any
`fwdc220b.bin` you produce) contain Ricoh's firmware and must not be redistributed.

Ricoh, Pentax and K-3 are trademarks of Ricoh Imaging Company, Ltd. This project is not affiliated
with or endorsed by Ricoh Imaging.

## Origin

The features are ports of ideas and patches from the K-3 II mod by evilpunisher78 and contributors
(<https://github.com/evilpunisher78/pentax-k3ii-mod>, PolyForm Noncommercial 1.0.0). Each K-3 II
firmware address was located again in the K-3 1.43 firmware and checked by hand. The ARM code in
`k3mod/` was written for the K-3 and tested in an emulator against reference models. This repository
is distributed under the same PolyForm Noncommercial license, keeping the upstream required notice.

## GPL-2.0 component

`pfwcrypt/` (firmware obfuscation/deobfuscation) reimplements the algorithm of
[pfwtool](https://github.com/twang2218/pentax-firmware-tool) by Tao Wang, which builds on work by
MooseV2, svenpeter42 and bootcoder. It is licensed under the GNU General Public License version 2
(full text in `pfwcrypt/COPYING`), not under the license of this repository. The same applies to its
JavaScript port `docs/builder/pfwcrypt.js` used by the browser builder.

It is kept as a separate, stand-alone program: no other code in this repository imports or links it.
The builder (`k3mod/firmware.py`) only runs `pfwcrypt/pfwcrypt.py` as a subprocess on files, the same way
it would run any other external tool. The browser builder loads `pfwcrypt.js` as a separate script file and
only calls its one function.

## Disclaimer

Use at your own risk. Flashing modified firmware may permanently damage your camera and void any
remaining warranty. The authors accept no liability, as far as the law allows.
