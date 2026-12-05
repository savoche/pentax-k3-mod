# Features in detail

All addresses are K-3 firmware 1.43 (image base 0x02000000). The matching K-3 II 1.12 address is
given where the feature is a port. Code caves are areas that are 0xFF (unused) in the official image;
the builder checks this before writing.

## Version marker (always applied)

Header text `Version 1.43` → `Version 1.43 Mod` in both header copies (0x159, 0x20059). The marker is
only in the file: the updater screen shows `1.43 -> 1.43` and the camera's own Firmware Info still says 1.43.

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

## focusloop: automatic focus-bracketing series

User notes and to-dos: [focusloop.md](focusloop.md) (work in progress).

Use: Live View, AF lens, tripod. RAW/Fx assigned to a function the LV screen ignores (RAW/JPEG cycling,
exposure bracketing, optical or digital preview are ignored there; SR on/off and LCD panel lighting are not).
Press RAW/Fx → `SER #0` after the focal length. Focus on the nearest point and take the first shot. From then on
the camera alternates a focus step toward infinity and a shot by itself. It stops at the far end of the focus
range (the frame there is still taken, the text shows `END`) or when RAW/Fx is pressed again. A normal shutter
press continues the series if it ever gets stuck.

- Step size: one depth of focus, N = F × 0.03 × K lens pulses (F = the aperture shown in LV ×10 via
  0x026E7B0C, K = pulses per mm of image-side focus travel, caf+0x24EE; clamped 5…2000). Direction toward far
  (`DIR = 1`). The end is detected from the end-stop flag (caf+0x4563) or a step that moved less than half of N.
- **Step**: hook 0x02788890 (`bl 0x027882C4`, the CAF state-machine wrapper) → step cave 0x02AA1900. When the
  loop has requested this AF run and the state machine starts (state 1, start type 0 or 2, not movie), it
  issues one move of N pulses (0x02785C94) instead of the scan and later reports a successful finish.
- **Loop logic** (0x02AA1C00, run by lvfocal's text code through `fl_tick` 0x02AE0E00 on every refresh):
  - after each shot (the shutter count `**(0x024F7B94()+0x40)` changes) it starts one LV AF like the LV screen
    does: `CamAfStart(screen+8, {0, AF area mode (face → 6)}, 0)` 0x026CE6B4;
  - when the step has finished: `CamAfStop` 0x026CDD8C and "shot wanted";
  - if the AF run hasn't reached the step cave after `TMO = 12` refreshes: `CamAfStop` and start again (the
    camera sometimes drops an AF start sent right after a shot).
- **Shot**: hook 0x02554D74 in the release-control task (`bl 0x026FA6D4`, its wait for events, normally
  forever) → wrapper 0x02AE0C00. With the loop off it is the original wait. With the loop on it waits
  `POLL = 10` ticks and, when a shot is wanted, raises the task's own event 0x200 — the "release without
  half-press" event the IR remote uses — so the camera runs its normal release sequence. AF runs during that
  release are reported as finished without moving, so focus stays where the step put it.
- **Key**: hook 0x023239B8 (`bne 0x02322EA8`, RAW/Fx ignored in LV) → 0x02AA1800 toggles the loop.
- State: lvs+0x8368…0x836D (spare bytes of the LV service object, after facesel's): flags, mode
  (0x5B wait/step, 0x5C shot wanted, 0x5D release running), step count, END/diagnostic bits, F×10 and the last
  shutter count (6 bits).
- `fl_text` 0x02AE0E80 appends ` SER #n` / ` END` to the lvfocal text (or shows it alone when there is no
  focal length).
- Limits: Live View only (the camera's interval timer turns LV off, so it can't drive the series); toward
  infinity only; no frame limit other than the far end.


## ettr: expose to the right in Live View

Active in Live View with **centre-weighted** metering; other modes are stock. Code: `k3mod/ettr.py`
(0x02B10000, 896 bytes), tests: `tests/test_ettr.py`.

- **Hooks** (the K-3 II mod's sites, ported): HETA 0x024BEDE0 `mov r1, r0` after the full LV metering
  0x024D3FBC → `bl hm_a` (recalculates, returns m − lc); HETB 0x024BF3E4 `movw r1, #0x6c64` after the follow-up
  metering → `bl hm_b` (applies lc). State lc in the unused last slot of the AE grid array (ae+0x16C8 =
  slot 1439, magic 0x48A1 in the top half).
- **Inputs:** the 32×32 LV metering grid (ae+0x4C, log luminance, 256 per EV), its 98th percentile p, the
  metered value m and the AE target z (exposure compensation moves z by 256 per EV).
- **Model** (body tests with RAW analysis, green channel = the first to clip): RAW headroom of the P98 cell
  H = K − (p − m + lc)/256 − comp, with **K = 3.1…3.3 EV at ISO 80…400**, independent of scene and light.
  ISO 50 / 64 lose about 0.55 / 0.45 EV (the sensor's analog floor is about ISO 70; below it the extra
  exposure stays in the RAW).
- **Rule:** t1 = 256·(3.25 − 0.4) − (p − m) = 730 − (p − m) puts the P98 cell 0.4 EV under clipping. The LV
  frame itself clips about 0.5 EV before the RAW, so t2 = lc + 3001 − p keeps the LV P98 at or below 3001
  (= the same target in LV units). t = min(t1, t2), clamped to −1024 … +768 (−4 … +3 EV); lc moves half way
  per metering (dead band 1/32 EV, at most 1 EV per step). A downward move caused by t2 waits until the AE loop
  has settled (|m − lc − z| < 1/8 EV), so a pinned, clipped LV frame steps down instead of pumping.
- **Positive exposure compensation** (test 29, 2026-12-05) adds on top of the ETTR placement, like in the other
  modes: +1 = 1 EV brighter than plain ETTR. The LV meter can't see highlights above its own limit, so while
  comp > 0 and p ≥ 3001 − 8 (PLIM − dead band) lc is held and the AE applies the rest of the comp. Negative comp
  adds headroom (t1 already contains it via z). lc is remembered from comp 0: entering centre-weighted with
  positive comp already set right after power-on starts from lc = 0. Body test 29: each comp step ≈ 1 EV;
  +1 set in multi-segment and then switching to centre-weighted stays 1 EV over.
- **Body results** (test 20c, K 3.15): 0.53–0.65 EV headroom at ISO 80–400, nothing clipped; ISO 64 clipped
  2.4 %. The release uses K 3.25 (aim 0.4 EV).
- A scene with a bright area of about 2 % right at the percentile boundary can clip that area slightly: the
  rule allows the brightest 2 % to clip by design.

## menuframe: orange side bars on the menu

The camera keeps three 720×480 background JPEGs in the image; the table at 0x02DDDEAC holds
{ptr, size, width, height} for each. The menu uses picture 1 (0x02DCB75B, 31016 bytes; found with test 23,
which gave each picture its own frame colour). `k3mod/menuframe.py` writes our own picture
(`k3mod/assets/menu_bg.jpg`: dark gradient with an 8-pixel orange bar at the left and right edges, 6729 bytes,
baseline, 4:2:0) in its place and updates the size. 0x027C67F0 copies size + 10 bytes into a 60324-byte
buffer, so anything up to the original size is safe. Pictures 0 and 2 are not changed.

## peakblink: blinking focus peaking

The K-3's focus peaking is not an overlay. Switching it on makes the image processor use a second, stronger
edge-enhancement set, so edges are sharpened in the luminance; there is no colour parameter. The K-3 II mod
(PKBLK) makes it blink, which is easier to see; `k3mod/peakblink.py` is our own implementation for 1.43.

- Getter 0x024DFB0C `ldrb r0,[r0,#0xd4]; bx lr` (Live View parameter block, peaking setting). Its three callers
  are in the image-tuning service: row select 0x024BA32C, change detection 0x024BA90C, edge unit 0x024D6770.
- Hook: first word -> `b 0x02B14000`. The cave returns the original value unless peaking is on and Live View is
  live (+0x92); then, using the system time from 0x024C406C (tk_get_otm wrapper, SYSTIM {hi, lo} in ms, `lo`
  used), it returns 0 during every other 250 ms. The firmware's own change detection then reloads the edge set,
  exactly as when peaking is toggled. No RAM is used.
- Division by 250 is a reciprocal multiply ((t * 0x10624DD3) >> 36), exact for every 32-bit t.
- Body test (test 22): blinks as intended; the spacing is not always perfectly even (it switches when the firmware re-applies the LV parameters), which is fine.
- Tests: `tests/test_peakblink.py` (needs K3_FW) runs the hooked getter on the real image in unicorn.
