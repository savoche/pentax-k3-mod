# Features in detail

All addresses are K-3 firmware 1.43 (image base 0x02000000). The matching K-3 II 1.12 address is
given where the feature is a port. Code caves are areas that are 0xFF (unused) in the official image;
the builder checks this before writing.

## Version marker (always applied)

Header text `Version 1.43` → `Version 1.43 Mod` in both header copies (0x159, 0x20059). The updater
displays it as `1.43Mod -> 1.43`; the camera's own Firmware Info still says 1.43.

## iso50: ISO 50 / 64 / 80

- 0x026E15C4 `mov r0,#5` → `mov r0,#1` (K-3 II patch ISOLOW at 0x026F3128). The function returns
  the index of the lowest ISO in the ISO step table: 5 = ISO 100, 1 = ISO 50.
- With 1/3-EV steps the dial gives 50/64/80, with 1/2-EV steps 50/70. With 1/2 steps both show as "80" in
  the viewfinder and on the back screen; set EV and ISO steps to 1/3 to see the values properly.
- RAW measurements (bracket at 1/3-EV steps): ISO 80 and 70 are real lower analog gain. The analog
  gain bottoms out at about 0.7× (≈ ISO 70); ISO 64 and 50 get the rest only in processing. In the
  RAW file they behave like ISO ~70 with 0.2 / 0.5–0.6 EV more exposure ("expose to the right"):
  less noise, less highlight headroom. Camera JPEGs are metered correctly.
- Stock firmware turns a saved ISO 50 back into 100.

## shotcount: shutter count in Firmware Info

- Hook 0x0245F3F8: `bl set_text` (0x026F9788) in the Firmware Info screen function 0x0245F314 →
  `bl 0x02AE0000` (K-3 II hook HMENS at 0x0245F710).
- Code at 0x02AE0000 (~300 B): copies the firmware text (max 12 chars), appends a space and the
  count in decimal, then calls the original set_text. Count = `**(camera_manager() + 0x40)`,
  camera manager 0x024F7B94. Both pointers are range-checked; on a bad pointer it shows `?`.
  Read-only: it never calls the service that sets the counter.

## loupe: movable MF magnifier + half-press zoom

Ports of the K-3 II patches of the same names; every site was compared instruction by instruction.

| Patch | K-3 address | Change |
|---|---|---|
| A | 0x02310458 | NOP: AF frame drawn in Live View also in MF |
| B | 0x02323BC4 | NOP: AF frame editor (key 0x13) also in MF |
| Bp | 0x02323258 | NOP: AF frame editor (event 0x1d) also in MF |
| FE | 0x02323AFC | NOP: AF area selection in LV also in MF |
| FS | 0x023229C8 | NOP: area-mode switch doesn't abort in MF |
| C | 0x023237AC | `mov r6,#3` → `#4`: magnifier opens at the AF frame / face instead of the centre |
| FM | 0x026E539C | `cmp r0,#0` → `#0x100`: "area mode forced" in MF never triggers |
| HS2C | 0x023235C0 | key table, S1 press in LV normal state → CAVE1 |
| HS4C | 0x023233C8 | half-press right after the magnifier closed → CAVE8B |
| HS3C | 0x02323DD4 | release handler rebuilt: S1 release with magnifier open → CAVE2 |

Caves: CAVE1 0x02AA0000 (MF → open magnifier, AF → original), CAVE2 0x02AA0020 (MF → close
magnifier on release), CAVE8B 0x02AA0700.

Known limitation (same as the edge-triggered K-3 II version): a half-press within about 0.5–2 s after
a shot can be missed. The K-3 II mod later replaced this with a polling version (not ported yet).

## lvfocal: focal length in Live View

- Hook 0x0230CAFC in the Live View debug-text function 0x0230CAA8: `beq 0x0230CC14` (debug flag off)
  → `beq 0x02AE0200` (K-3 II hook HLVF at 0x0230CDDC). The text field it uses is normally only
  filled in debug mode.
- Code at 0x02AE0200 (552 B with zoom, 428 B with `--no-zoom`). Shown only on the normal LV pages,
  not in the magnifier.
  - Lens type 0–2 (no focal length from the lens): index of the SR "Input Focal Length" setting
    (0x94) → mm from the camera's own table at 0x02A37366 (8…2000 mm).
  - Lens with contacts: builds a lens-data block the way the firmware does (ctor 0x026D9E98, fill
    0x026E3404, dtor 0x026DA128) and calls the firmware's focal-length function 0x026DAF90
    (mm×100, includes teleconverter correction). Zooms update live in the lens's own steps (5 mm on
    an FA 35-70).
  - Text moves up when the lower LV info line is active, like the K-3 II version. Redrawn only when
    the text changes.
- The camera writes the Input Focal Length value to EXIF by itself, no change needed for that.

## facesel: choose the face with the 4-way toggle button

The 4-way toggle button is the one that normally switches the 4-way keys to moving the AF point; the 4-way
keys themselves keep their usual functions. In AF area modes other than Face Detection the button works as stock.

See [face-selection.md](face-selection.md) for the design and the reverse engineering behind it.

- Key hook 0x02323BE4: `bne 0x02322EA8` (key 0x13 ignored in face mode) → `bne 0x02AA1000`. The
  key cave counts a request when the AF area mode is Face Detection and always leaves through the
  original "ignore" path.
- Main-face hook 0x02651578: `bl 0x027C8430` (main-face index getter) → `bl 0x02AA1080`. Runs once
  per detector frame in the LV task and returns the face index the camera should treat as main.
  The double frame, magnifier and AF all follow it.
- State: 24 bytes at lvs+0x8354, spare bytes of face-list entry 0, with a checksum
  (`MAGIC = 0x5E1EC7ED`) so stale data is ignored.
- `HOLD = 20` frames (~1 s): how long the chosen face may be missing before the camera's own choice
  takes over again.
