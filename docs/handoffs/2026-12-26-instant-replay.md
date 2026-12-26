# 2026-12-26 Instant replay and small steps

Last updated: 2026-12-26 01:40 CST

Approved by the owner 2026-12-26 01:32 CST, together with the tablet layout. Saving clips and zoom were dropped by the owner.

Asked by the owner: steps of 1, 5 and 15 seconds instead of 30, close to frame by frame, used the way replay booths work,
from the Google remote and the tablet.

## Remote (Templar TV's own player, videos only)

| Button | Does |
|---|---|
| Left / Right, tap | One step |
| Left / Right, hold | Moves through the video as before; with 1-frame steps it runs frame by frame |
| Down, tap | Next step size: 1 s, 5 s, 15 s, 1 frame, 1 s |
| Down, hold | Instant replay: back 8 s, slow, normal speed again where it was pressed. Again restarts it |
| OK | Play or pause. Paused, the picture stays clear and the arrows keep stepping |
| Up | Buttons, now with Replay. The queue is there too (Down no longer opens it, except for music) |

Recordings start with 1 s both ways; the saved 10 and 30 for recordings are dropped once. Movies and music keep theirs.
How far replay goes back (5 to 30 s) and the slow speed are in the gear menu.

## Keys for the tablet and the watch

Android key codes, each acting on press, on any layer of the player:

| Key | Code | Does |
|---|---|---|
| MEDIA_STEP_BACKWARD / FORWARD | 275 / 274 | One frame, pauses first |
| MEDIA_SKIP_BACKWARD / FORWARD | 273 / 272 | One step of the current size |
| F1 to F6 | 131 to 136 | Fixed jumps: -15, -5, -1, +1, +5, +15 s |
| F7 to F11 | 137 to 141 | Speed 0.1x, 0.25x, 0.5x, 1x, 2x |
| PROG_RED | 183 | Next step size |
| PROG_GREEN | 184 | Slow motion on or off |
| PROG_YELLOW | 185 | Instant replay |
| PROG_BLUE | 186 | A-B repeat: set A, set B, off |

## What the booths do, and what was taken from it

- EVS: a jog dial for exact frames (about 35 frames a turn), a lever for 0 to 100% speed, IN and OUT marks.
- Blackmagic: jump to a chosen time before the point of interest, run it slow, and jog around the spot when stopped.
- Taken: pre-roll plus slow play in one button, stepping from pause with a clear picture, frame jog on hold.
  A-B repeat is the IN and OUT. Several camera angles are not possible with one recording.

Sources: manualmachine.com/evs/multicamlsm/1392540-user-manual-version-10, blackmagicdesign.com/products/davinciresolvereplay,
mediacollege.com/video/production/vt/slow-motion-replay.html

## Why it is built this way

- `FrameStepper` measures the length of a frame from the pictures shown, because recordings often don't state it, and aims
  half a frame early: the player only takes whole milliseconds and shows the first frame at or after them.
- Dolby and DTS can't be slowed without opening the video again, so an instant replay mutes that sound. The Slow button
  opens it again and keeps the sound at 0.5x and 0.75x; at 0.25x and 0.1x that sound is muted too.
- The player keeps the last 5 s in memory for steps back. It counts towards the same limit as before.

## Not known until used on the TV

Speed of single steps (long gaps between key frames make steps back slower), and whether the Streamer passes all the keys above on.
Rollback: turn off Settings > Features > "New player controls", or install the saved APK from before.
