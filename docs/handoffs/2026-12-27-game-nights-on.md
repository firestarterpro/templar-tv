# Game nights are switched on (2026-12-27)

**Later that day** the owner decided that a recording takes the TV over no matter what is on it, and asked to drop rules that only add code. Everything about the TV being in use is gone: the refusal, idle times, its alert and its exit code. What is said about it below is history.

`game-night.service` is enabled on the recording server and records the confirmed antenna games by itself. The rehearsal service is disabled. `watch-alerts` is disabled too, because the runner starts its own alerts. The first automatic game is Tue Dec 29, tip-off 7:00 PM Central on 5.1, recording from 6:25 PM.

## What the shortened rehearsal found
- The 10:55 AM start was refused because the TV was on HDMI, and the rehearsal's own setting made it give up. That setting is gone: every job now tries again each minute.
- The TV refuses to have Live TV started over ADB. Any start from Home, an app or HDMI would have failed. The Guide button opens it from HDMI and from Home.
- An HDMI input shows as `com.amazon.tv.inputpreference.service` and always counts as in use, however long nobody pressed a button.
- One button press over ADB takes about 1.9 s. Several presses in one command cost about the same.
- The Guide has 104 rows. Favourites are in it twice, on top and in their usual place.

## Measured on the TV
| Change | Time |
| --- | --- |
| HDMI to 29.1 highlighted, old search | 2 min 45 s |
| Home to 5.1 highlighted, old search | 3 min 15 s, plus one empty try |
| 5.1 to 29.1 highlighted, with the Guide map | 46 s |
| 29.1 to 5.1 highlighted, with the Guide map | 158 s, jumped to the wrong copy |

The jump now takes the nearest copy. That fix passed with the imitation Guide only.

## Open
- HDMI 1 to 5.1 with a saved recording is unproven. The one test found 5.1 in 3 minutes, got no video on the first try, and the retry failed while the TV was being switched back to HDMI by hand.
- The first try after a channel change sometimes saves nothing. The retry has worked each time. Cause unknown.
  - From the logs of 11 first tries on channels with a signal: 7 had video within 2 seconds of Select, 4 never did. In those 4 the TV was full screen and its drive had filled by 27 to 57 MB within 19 seconds, so it was saving, but not into the file the recorder held. Waiting longer or pressing Select again would not help. Likely the TV removed the prepared file after Select and made its own. `start.log` in each recording now shows this 4 and 18 seconds after Select: a held size of 0 while the drive fills proves it.
  - If it does, the fix to try is starting `Door` (used for channel changes) before Select, since it makes the file again whenever its name disappears.
- The Guide map goes stale after a channel scan. The slow search still works then. Run `record_channel.py --map` again (about 10 minutes, TV on the antenna).
- NBC has not been tried with the replay labels.
- Later: moving older games to the USB drive, removing raw copies, the watch-position test.
