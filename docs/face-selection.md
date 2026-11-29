# Face detection in MF and choosing a face

## Face detection in MF

With the `loupe` patches, Face Detection works in MF as well: face frames appear with AF and manual
lenses, stay when switching AF → MF, and OK / half-press open the magnifier on the face (patch C).
No extra patch was needed for that. Note that photos of faces are unreliable test subjects for the
K-3's detector.

## Design

In Face Detection mode, each press of the 4-way toggle button (the one that switches the 4-way keys to moving the AF point) (logical key 0x13, which the
firmware ignores in face mode) moves the main face to the next face to the right, wrapping to the
leftmost. The main (double) frame, the magnifier and AF follow, because they all use slot 0 of the
face list. If the chosen face is gone for longer than the hold time, or fewer than two faces are
detected, the camera's own choice is used again. The 4-way keys keep their shortcut functions.

## How it works

- **Key**: the key-0x13 handler at 0x02323BB4 checks the AF area mode (0x026E5178): 4 and 6 open the
  frame editors, anything else goes to the "ignore" exit 0x02322EA8. The hook at 0x02323BE4 sends
  that last branch to the key cave, which, in Face Detection mode (area mode 2), finds the lvs object
  (guard, manager and vtable checks) and increments a request counter. It always exits the way the
  original did.
- **Main face**: the detector result holds count (+0x3C) and main index (+0x3E). The face-list
  conversion function 0x0265150C fetches the main index with `bl 0x027C8430` at 0x02651578; r7 = lvs.
  Face records: lvs+0x9D34 + i×0x3C, X/Y/W/H as u32.
- **SEL** (hooked in place of that getter): reads count n (capped at 16) and the camera's index m.
  - New request → the face whose centre-x is the next larger one than the current main face's, or
    the leftmost (wrap).
  - Active → follow the nearest face (L1 distance of centres) within max(w, h, 16).
  - Not found (or n == 0) → count a missed frame, return m for this frame, keep the selection.
    Found again → counter reset. More than `HOLD` (20) missed frames → deactivate.
  - n < 2 → a pending request is consumed so it doesn't fire later; an active selection keeps
    tracking a single face.
  - Not selecting → returns m unchanged.
- **State block** lvs+0x8354 (24 B, spare bytes of face-list entry 0; nothing in the K-3 code writes
  there, and the n == 0 path only clears the valid bytes): +0 check = (ctl ^ target ^ size) ^
  0x5E1EC7ED, +4 ctl (bit 0 active, bits 8–15 last request seen, bits 16–23 missed frames), +8
  cx | cy<<16, +0xC w | h<<16, +0x10 request counter. A bad check word means a fresh state.

## Testing

`tests/test_facesel.py` runs the key cave and SEL in unicorn on the real image: 12 069 checks
against a Python model, including hand-made hold cases (1 frame missing, exactly HOLD, HOLD+1,
no-face frame, single chosen face, press with one face) and a random suite.

On the camera: a dropout of about a second doesn't break the lock. One odd case: with two faces the
detector briefly reported a third face, and the selection can then follow the wrong detection. Good
enough for normal use, the K-3's face tracking being what it is.

## Possible refinements

- Also require a similar face size when following (rejects ghost detections).
- Two-step select mode (toggle, then left/right) if one button feels clumsy.
