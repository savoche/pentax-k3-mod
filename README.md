# pentax-k3-mod

Firmware modifications for the original **Pentax K-3** (not the K-3 II / K-3 III), firmware **1.43**.
A port of selected features from evilpunisher78's
[K-3 II mod](https://github.com/evilpunisher78/pentax-k3ii-mod).

> **Use at your own risk.** Flashing modified firmware can brick the camera. Every feature below has
> been tested on one K-3 body, nothing more. This repository contains no Ricoh firmware: you build
> the image yourself from Ricoh's official update file.

## Features

| Feature | What it does | Status |
|---|---|---|
| `iso50` | ISO settings below 100: 50, 64 and 80 with 1/3-EV steps, 50 and 70 with 1/2-EV steps. See the ISO notes below: the real floor is about ISO 70. | works |
| `shotcount` | MENU › Firmware Info shows the shutter count: `Ver:1.43 12345`. Read-only. | works |
| `loupe` | MF magnifier opens at the AF point (or face) and can be moved; in MF a half-press opens the magnifier, release closes it. AF frame and AF area selection also usable in MF. | works |
| `lvfocal` | Live View shows the focal length: the SR "Input Focal Length" for manual lenses, the lens's own value for lenses with contacts (updates while zooming). `--no-zoom` for manual lenses only. | works |
| `facesel` | In Face Detection mode (MF too), each press of the 4-way toggle button (the button that switches the 4-way keys to moving the AF point) moves to the next face to the right, wrapping around. Not the 4-way keys themselves. The choice survives short detector dropouts (~1 s). | works |
| `ettr` | **ETTR in Live View** with centre-weighted metering: the camera exposes as bright as possible without clipping. The brightest 2 % of the picture lands about 0.4 EV under RAW clipping (green channel), within −4 … +3 EV; exposure compensation shifts it like in the other modes (+1 = 1 EV brighter, highlights then clip). Multi-segment and spot are stock. **Use ISO 80 or higher** (Auto ISO lower limit 80+): ISO 50 and 64 have about 0.5 EV less highlight headroom and clip slightly. Live View recovers from heavy overexposure a little slower than stock. See [docs/features.md](docs/features.md#ettr-expose-to-the-right-in-live-view). | works |
| `menuframe` | Dark menu background with orange bars at the left and right edges, so you can see that modified firmware is running. Our own picture replaces Ricoh's menu background. | works |
| `peakblink` | Focus peaking in Live View blinks (250 ms on / 250 ms off) instead of staying on. The K-3's peaking sharpens edges in the luminance, it has no colour; blinking makes it easy to tell apart from scene detail. Idea from the K-3 II mod. | works |
| `amode` | **Lens list for manual lenses.** You give the builder your lenses (`name, max aperture, S\|M\|A`); on the camera, hold AE-L and turn the front dial to pick one (name in Live View for 3 s; the SR focal length is set). S lenses (auto aperture, no contacts: K, M ...) get the aperture on the rear dial, the F-number on screen and in EXIF, and correct Av exposure; M lenses (stop-down, M42 ...) get the F-number on screen and in EXIF; A lenses (Pentax-A, or a third-party lens the camera only knows as "Sigma or Tamron") get their name in EXIF LensModel. The choice survives power-off. Needs `lvfocal`. Example list: [docs/lenses-example.txt](docs/lenses-example.txt); details: [docs/features.md](docs/features.md#amode-lens-list-for-manual-lenses-a-mode). | works |
| `focusloop` | Automatic focus-bracketing series in Live View. Assign RAW/Fx to something the LV screen ignores (e.g. RAW/JPEG cycling), press it in LV to arm, take the first shot yourself: the camera then steps focus toward infinity by one depth-of-focus step and fires the next shot by itself, until the lens reaches the far end (that frame is still taken) or you press RAW/Fx again. Status after the focal length: `50mm SER #12`, `END`. Needs `lvfocal`. Work in progress, see [docs/focusloop.md](docs/focusloop.md). | testing |

### ISO notes

- Set **EV steps and ISO steps to 1/3** to see 50, 64 and 80 properly. With 1/2 steps you get ISO 50 and 70, but
  both show as **80** in the viewfinder and on the back screen.
- The sensor's real lower limit seems to be about **ISO 70**. In first tests, ISO 50 and 64 were just ISO 70
  slightly overexposed (the rest is applied in processing). So below 70 the only "gain" is a risk of clipping your
  highlights. ISO 80 and 70 are real lower gain.

Details and addresses: [docs/features.md](docs/features.md). How the port was done:
[docs/porting.md](docs/porting.md). Face selection design: [docs/face-selection.md](docs/face-selection.md).

The camera keeps reporting version 1.43. The updater screen shows `1.43 -> 1.43` when you flash
a modded image (the "Mod" marker is only in the file header), and Ricoh's official 1.43 can be flashed back at any time (the same version is
accepted).

## Build in your browser (easiest)

Open the **[firmware builder page](https://savoche.github.io/pentax-k3-mod/builder/)**, choose Ricoh's
`k3_v143.zip`, tick the features you want and download your `fwdc220b.bin`. No installation and no command
line. Everything runs locally in the browser: the firmware file is not uploaded anywhere. The page produces
exactly the same file as the Python builder below (`tests/test_web_builder.py` checks this). You can also open
`docs/builder/index.html` from a downloaded copy of this repository.

## Build with Python

Needs Python 3.9+.

```sh
pip install -r requirements.txt
# download k3_v143.zip from Ricoh Imaging's K-3 firmware page, then:
python build.py --fw k3_v143.zip                      # all features -> build/fwdc220b.bin
python build.py --list                                # feature names
python build.py --fw k3_v143.zip --only iso50,shotcount
python build.py --fw k3_v143.zip --skip facesel --no-zoom
python build.py --fw k3_v143.zip --lenses my-lenses.txt # amode with your lens list
```

Without `--lenses`, `amode` is built with an empty list (nothing to pick, no change in behaviour).

The builder checks the sha256 of the official file, refuses to patch any byte that isn't exactly
what it expects, writes the new code only into unused (0xFF) areas, fixes the firmware checksum and
round-trips the result. Builds of the official 1.43:

```
all features (empty lens list)      sha256 41555193518b3d508d999f579571335f62c9d6bdc0f7933dc75b2abda3240372
all features except focusloop       sha256 66936ff290698ff4098b02aaed3ba41a09bd28775d9ab5505d755edd6f745291
all features except amode           sha256 c28d486bdc4d71b64e294ecee9bbd344726a93f28ec9f1700d027b93706f9c77
```

## Flash

Same as an official update: copy `build/fwdc220b.bin` to the root of a freshly formatted SD card,
fully charged battery, hold MENU while switching on, follow the prompts. That's all: after the update the mod is
installed and running.

**Going back to stock (only if you want to remove the mod):** flash Ricoh's original `fwdc220b.bin` from
`k3_v143.zip` the same way. This is not part of installing the mod.

To check what is really in the camera afterwards, connect it in USB mode MSC and run
`python tools\k3usb.py compare --fw build\fwdc220b.bin` (Windows, read only; see [docs/usb.md](docs/usb.md)).

## Tests

The new ARM code is tested in the [unicorn](https://www.unicorn-engine.org/) emulator against Python
reference models, using the real firmware image for everything around it:

```sh
export K3_FW=path/to/k3_v143.zip
python tests/test_shotcount.py
python tests/test_lvfocal.py
python tests/test_lvfocal_zoom.py
python tests/test_facesel.py
python tests/test_focusloop.py
python tests/test_lvfocal_loop.py
python tests/test_ettr.py
python tests/test_peakblink.py
python tests/test_amode.py
python tests/test_amode_hooks.py
python tests/test_web_builder.py      # also needs node
python -m pytest tests/test_k3usb.py  # USB tool vs a model of the camera; no camera needed
```

## Repository layout

```
build.py        command-line builder
k3mod/          firmware handling and one module per feature (ARM assembly + hook addresses)
pfwcrypt/       firmware (de)obfuscation, separate GPL-2.0 tool
tests/          emulator tests
research/       porting tools: K-3 II -> K-3 address matching, side-by-side disassembly
docs/           feature details, porting notes
docs/builder/   browser builder (GitHub Pages); patch data from tools/export_web.py
tools/          export_web.py: refreshes the browser builder's patch data
                amode/: C source of the amode code, build_blob.py rebuilds k3mod/amode_blob.py (clang)
                k3usb.py: read camera memory over USB (docs/usb.md)
```

## Problems and questions

Please open an issue using the template and include your camera body, the firmware version shown in
MENU › Firmware Info, the exact build command and the sha256 the builder printed. The builder only accepts the
official K-3 1.43 file, so "it won't build" is almost always a different firmware file.

## License

PolyForm Noncommercial 1.0.0 (see [LICENSE](LICENSE)), like the K-3 II mod this is based on.
The firmware decryptor in [`pfwcrypt/`](pfwcrypt/) is a separate GPL-2.0 program (derived from pfwtool) that the
builder only runs as a subprocess. See [NOTICE.md](NOTICE.md).

Ricoh, Pentax and K-3 are trademarks of Ricoh Imaging Company, Ltd. Not affiliated with Ricoh.
