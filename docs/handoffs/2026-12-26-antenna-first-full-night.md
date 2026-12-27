# Antenna recorder: state after the first full test night (2026-12-26)

Evidence states are kept apart: **tested on the real TV**, **rehearsed** (real server, made-up input), **not tested**.

## Where things are
- Code: `tools/antenna-replay` on PR 31's branch. PRs 38 to 42, 44 and 47 to 50 are merged into it. PR 51 is held by its author. PR 31 is not merged into main.
- The server runs a copy of the code as user services: `watch-alerts` (on), `game-night` (installed, off until the rehearsal passes) and `game-night-rehearsal` (temporary, one job: Sunday 10:55 AM to 1:40 PM on 29.1, into a test folder).
- Settings are in local files on the server, never here.
- Recordings and the Sports library are on one disk, so games are shown through hard links.

## Tested on the real TV
- Scheduled start, tuning from the Guide, recording, planned stop through a control file, stop by signal.
- Channel changes, channel up, Home and back: a new part each time, no gaps or stalls.
- ABC records on 8.8. 8.1 had almost no signal. Both have the same logo, so Guide tiles are compared strip by strip.
- After Home, moving through the Guide tunes each row, so it leaves several parts of a few seconds.
- The TV connection is opened by each recording and released at its end. A permanent connection locks out other remotes.

## Rehearsed
- Killing the runner and a helper during a recording: same recorder process, nothing started twice, helper retried twice and then dropped.
- Archive move with a throwaway video: checksum, swap to a relative link, same Jellyfin entry, streams from the drive. **Watch position not tested yet.**
- Raw-copy rule: listing only. It lists the one game it should.
- Automatic labels on one full game: tip-off and final buzzer within 2 s of hand-measured times. Labels follow the live game's clock, so they cannot work on a re-air.

## Facts worth keeping
- About 3.2 GB an hour for the raw copy and the same again for the playable one.
- Jellyfin titles come from a small `.nfo` beside each video. File names must stay, since watch positions belong to them.
- The archive drive is exFAT: no hard links or symlinks on it. It stays read-only except while a backup or a copy runs.

## Next
1. Check the rehearsal: length, gaps, alerts, helpers. If it passes, turn `game-night` on and remove `game-night-rehearsal`.
2. Install the new `live_publish.py` (titles) on the server after the rehearsal.
3. Test the watch position across the archive move, then let old games move by themselves.
4. Alert when the archive drive is missing.
5. Nothing on the cleanup list is deleted without the owner's word.