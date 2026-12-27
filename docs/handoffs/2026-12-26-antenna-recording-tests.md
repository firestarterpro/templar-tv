# Antenna recording tests, 2026-12-26

Results of the day's test recordings. The video was cleared at the owner's request; the logs were kept privately.
Times are Central. "Playable" is the length of the replay file. Sync breaks are short breaks in the packet stream.

| Start | Recorder | Planned | Ran | Playable | Stalls | Gaps | Sync breaks | How it ended |
|---|---|---|---|---|---|---|---|---|
| 5:25 AM | old, PC | 60 min | 3,601 s | 3,536 s | not counted | not counted | 39 | On time |
| 6:26 AM | new, PC | 80 min | 2,860 s | 2,769 s | 0 | 0 | 0 | Early. No new data after the second 1 GiB file filled |
| 7:19 AM | new, PC | 80 min | 4,801 s | 4,800 s | 0 | 0 | 8 | On time |
| 8:39 AM | new, PC | 210 min | 30 s | none | 0 | 0 | 0 | Did not start: no TV file was held |
| 8:43 AM | new, PC | 210 min | 6,227 s | 6,135 s | 0 | 0 | 5 | Early. No new data once the TV's space was full (4.10 GB) |
| 11:38 AM | new, PC | 210 min | 64 s | 64 s | 0 | 0 | 0 | Short start, replaced by the next run |
| 11:41 AM | new, PC | 210 min | 7,056 s | 6,956 s | 0 | 0 | 103 | The PC lost power. 9,267 stale pages counted |
| 2:48 PM | new, server | about 180 min | 7,601 s | 7,443 s | 0 | 0 | 26 | The TV was switched to another input. 0 stale pages |
| 6:20 PM | new, server | 295 min | 157 s | 157 s | 0 | 0 | 0 | Stopped on request |

"Ran" includes the wait after data stopped, so it is longer than "Playable" on runs that ended early.

## What the tests showed

- **Old recorder:** lost about 65 seconds in an hour. This was the baseline to beat.
- **New recorder:** the 7:19 AM run kept 4,799.5 of 4,801 seconds across three TV files.
- **Overwriting:** the TV's space fills at about 4.1 GB, then it overwrites from the first file. The 8:43 AM run stopped there. After the fix, the 11:41 AM and 2:48 PM runs carried on past it.
- **Server:** the 2:48 PM run recorded for about two hours on its own, through one overwrite, with no stalls, gaps or stale footage.
- **Power loss:** the recording was still playable up to the cut.

## Still open

- Recording for longer than about two hours on the server.
- Channel changes during a recording: rehearsed on a computer, not run on the TV.
- The version tested here stops when someone changes the input or channel. The newer version on this branch keeps going in parts.
