# 2026-12-26 MX Dialpad for replay

Last updated: 2026-12-26 04:45 CST

The owner wanted their Logitech MX Dialpad as the replay controller, and chose to pair it straight to the TV
(not through the PC), on its third slot. The other two slots belong to the PC.

## What it does in Templar TV's own player

| Control | Does |
|---|---|
| Big dial | Steps through the video, one step a click |
| Roller | Step size: 1 frame, 1 s, 5 s, 15 s. Stops at both ends |
| Top left or bottom right, tap | Instant replay |
| Top left or bottom right, hold | A-B repeat: set A, set B, off |
| Top right or bottom left, tap | Play or pause |
| Top right or bottom left, hold | Slow motion on or off |

## Why the buttons work in pairs

Measured on the Streamer (Android 14) with `tools/dialpad-test`: the four buttons send BTN_SIDE, BTN_EXTRA, BTN_FORWARD and
BTN_BACK, but Android turns those into only two keys, BACK and FORWARD, in diagonal pairs, with nothing else to tell them apart.
Four separate buttons are only possible through the PC (Logi Cool J), which was not chosen.

## Other facts

- The TV sees a mouse, 046d:bc00. Dial = sideways scroll (right is +), roller = up and down scroll, 1.0 for a slow click.
- Android multiplies fast turns up to 4 times (36 seen in one report), so one report counts for at most 3 clicks. Clicks are
  added up while a jump is still loading, so a fast turn keeps showing pictures.
- The TV's "pair accessory" screen hides the Dialpad: it announces itself as a generic input device. `tools/dialpad-test`
  pairs it. If it is ever unpaired, run that app again.
- On the TV since 2026-12-26 04:35 CST. All controls passed with a simulated Dialpad, and the owner confirmed the real one works.
- Not known: what the Dialpad does outside the player (its Back buttons
  probably go back).

Rollback: install the build from before, or just switch the Dialpad to another slot. The new code does nothing without it.
