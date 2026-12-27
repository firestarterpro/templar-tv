# 2026-12-27 MX Dialpad: the dial follows how fast it is spun

Last updated: 2026-12-27 02:55 CST

Asked by the owner 2026-12-27: no more switching between 1 frame, 2 s and 7 s. How fast the dial is spun decides how far a
click goes. This replaces the dial and "Button 1, hold" rows in `2026-12-26-mx-dialpad-remap.md`; the rest there still holds.

| Turn | A click moves |
|---|---|
| Slow (up to 15 clicks a second) | 1 frame, picture held |
| A bit quicker (15 to 60) | From 1 frame up to 1 second, picture held |
| Fast (60 to 600) | From 1 second up to 1/100 of the video |
| Hardest | 1/100 of the video: 18 s for 30 min, 72 s for 2 h, 108 s for 3 h |

- One hard spin goes through about the whole video, whatever its length. Checked in the unit tests against a real hard spin
  recorded on the Streamer 2026-12-26: 80 to 130 percent for 30 min to 3 h.
- A fast spin keeps playing if the video was playing. The slow end of a spin counts as part of it for 1 second. At the end
  of the video it waits, so it never starts the next one by accident.
- The dial rocking back after a hard spin is ignored for 0.15 s.
- Music: at least 1 second a click.
- Button 1, hold: slow motion; while slow, the next speed: 0.25x, 0.5x, 0.75x. It no longer changes the dial (AI assumption,
  not an owner decision). Button 1 tap, button 2 and the roller are unchanged.

To tune: the constants at the bottom of `DialSpin` in `player/Dialpad.kt`. `TOP_PART` is the size of the biggest step.

State: merged (PR 53) and installed on the Streamer 2026-12-27 02:52 CST. It opens without a crash; the dial was not yet tried by hand.
Installed: `Templar-TV-combine\rollback\templar-dial-speed-2026-12-27.apk` (SHA-256 starts A12D831B).
Rollback: `Templar-TV-combine\rollback\templar-installed-before-dial-speed-2026-12-27.apk`, with `adb install -r`.
Build with JDK 17 at `C:\Program Files\Microsoft\jdk-17.0.21.103-hotspot`.
