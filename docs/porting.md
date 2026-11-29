# Porting notes: K-3 II 1.12 → K-3 1.43

## Firmware file

- `fwdc220b.bin` (K-3 1.43, 0x100f000 bytes) uses the same XOR obfuscation as the K-3 II
  (pfwtool algorithm, `pfwcrypt/pfwcrypt.py`). Decrypted image base 0x02000000; the code runs in place
  from flash.
- Integrity: the sum of little-endian 32-bit words over [0, 0x1000000) must be 0. The correction
  word sits at 0x1f0. That is the only check found; the updater also accepts the same version again.
- Header: binary version at 0x11c / 0x2001c, text `Version 1.43` at 0x159 / 0x20059.
- `pfwcrypt.py` reproduces Ricoh's official files byte for byte when re-encrypting an unmodified image.

## Finding addresses

The two firmwares are close siblings (same PRIME III generation; the K-3 II code still has K-3
leftovers), but almost everything moved: only ~23% of words are identical at the same offset, and the
shift varies by region (about −0x8a64 typical, −0x634 in the LV key handler, −0x11b64 around
0x026e0000).

1. `research/match.py`: for each 0x02xxxxxx address in the K-3 II mod's sources, take a window of
   ARM words around it in K-3 II 1.12, mask branch offsets and absolute pointers, and search K-3 1.43
   for a unique match. Result: 604 unique, 36 ambiguous, 188 not found, 114 inside the mod's own
   caves, 10 header (≈72% of real firmware addresses found automatically). Output:
   `research/k3ii112_to_k3_143_addr_map.json`.
2. `research/loosefind.py`: a looser search that also masks `movw` immediates and load/store
   offsets. Finds functions whose structure offsets changed.
3. `research/side.py`: K-3 II and K-3 disassembly side by side. Every patched site was checked
   this way before use.
4. `research/findimm.py`: lists instructions using a given immediate in an address range (useful for
   tracking structure fields).

The tools read decrypted images from environment variables:

```sh
python pfwcrypt/pfwcrypt.py fwdc220b.bin k3_dec.bin      # K-3 1.43
python pfwcrypt/pfwcrypt.py fwdc230b.bin k32_dec.bin     # K-3 II 1.12
export K3_DEC=k3_dec.bin K32_DEC=k32_dec.bin
python research/side.py ISO:0x026F3128:0x026E15C4
python research/loosefind.py 0x026F3128
UPSTREAM=path/to/pentax-k3ii-mod python research/match.py
```

## Differences to watch for

- **Live View service object** (lvs): singleton guard 0x40419E30 (bit 0), manager 0x404801B8,
  lvs = [manager + 0x14], vtable 0x02A3FB54 (K-3 II 0x02A5EAE4). Field offsets are the K-3 II ones
  minus 0xA0, 0xA4, 0xA8 or 0xD0 depending on the region of the structure; verify every offset.
  - −0xA0: 0x9DCE→0x9D2E, 0xACAE→0xAC0E, 0x9D7C→0x9CDC, 0x9DC4→0x9D24, 0x9DD4→0x9D34
  - −0xA4: 0x8352→0x82AE (face list)
  - −0xA8: 0x9740→0x9698, 0x9554→0x94AC, 0x9724→0x967C
  - −0xD0: 0xD378→0xD2A8, 0xD37A→0xD2AA
- **Lens-data item numbers**: K-3 = K-3 II − 2 for items above 1 (focal code 0x1D vs 0x1F). Call
  the K-3's own functions instead of reading items by number.
- **Code caves**: 113 of the K-3 II mod's 114 cave addresses are also free in K-3 1.43. Used here:
  0x02AA0000 (loupe), 0x02AA1000 (face selection), 0x02AE0000 (shutter count), 0x02AE0200 (LV text).
- The update screen shows only the version number ("1.43 -> 1.43" for a modded file too), so the
  header marker isn't visible there; Firmware Info uses its own template.

## Way of working

New code is hand-written ARM assembly (assembled with keystone at build time), kept small and
read-only where possible, with range checks on every pointer it follows. Each blob is run in unicorn
on top of the real firmware image against a Python model of the intended behaviour before it goes
near a camera, and each build is checked with a byte diff against the official image.

## Not done (ideas)

- Polling half-press (K-3 II `hp_poll`) to fix presses right after a shot.
- C5 EXTRAS menu page (base for toggles and lens profiles).
- Movie lever → 2 s self-timer: studied, parked.
- K-1: different file format (LZ-compressed sections) and an unknown section checksum that is
  probably checked by the boot loader, so on hold.
