# focusloop: automatic focus-bracketing series (work in progress)

Status: **works on the body** (tests 14e and 15, 2026-11-29), but the controls are still a prototype.
Technical details: [features.md](features.md#focusloop-automatic-focus-bracketing-series).

## How to use it now

- **Back-button focus:** set the AF button to **AF2** (AF on the AF button only, no AF on a half-press of
  the shutter button). Otherwise the shutter press refocuses before the first shot.
- **Live View only.**
- **RAW/Fx turns the mode on and off.** Assign RAW/Fx to a function the Live View screen ignores, for
  example RAW/JPEG cycling.
- **The shutter button starts the series.** Focus on the nearest point, then take the first shot yourself.
- **After each shot the focus is stepped toward infinity**, then the camera fires the next shot by itself.
- **The loop keeps firing until the far end of the lens's focus range** (that frame is still taken and the
  text shows `END`) **or until you press RAW/Fx again.**
- **Status** is shown after the focal length in Live View: `50mm SER #12` (steps so far), `END`.
- **2-second self-timer works:** with drive mode set to the 2 s timer, every shot is delayed by 2 s. It slows
  the series down, but it gives the important delay before the first shot (no shake from pressing the button).

## Step size

One step = one depth of focus: N = F × 0.03 × K lens pulses, where F is the aperture shown in Live View
and K is the lens's pulses per mm of focus travel at the current zoom setting, so the focal length enters
through K. With a wider aperture or a longer focal length the steps get smaller. **Still to check:** whether
these steps give enough overlap in practice, or whether we need another way to set the step size (for example
a factor of 0.5×, 1× or 2×).

## Known limits and to-dos

- **Stopping with RAW/Fx only works while the Live View screen is active.** Between shots the key isn't
  seen, so it can take a few tries to time the press.
- **No frame count yet:** the series runs until the far end of the focus range. A way to set the number of
  frames is planned.
- Toward infinity only (start at the near point).
- The camera's own interval timer can't drive it (Live View is off between interval frames).
