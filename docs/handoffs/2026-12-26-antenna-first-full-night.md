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

## Audio language (added after midnight)
- The TV's file has no track table, so audio tracks arrive unlabeled and in the order they first appear. On the first full game that put Spanish first, and players start with the first track.
- `replay.py` now puts English first: by label when there is one, else the lowest track number, which was the English 5.1 track on 29.1, 5.1 and 8.8. All tracks are kept. This format has no "default" mark; first place is what counts.
- Tested on a piece of the game and on one short live recording per channel. Speech was recognized as English on the first track each time. The raw copy is saved as before.

## Open: slow tuning from another channel
- With the TV already on the channel, recording starts within about 65 s (2 of 2).
- From another channel the Guide search took 3.5 to 10 minutes, and 2 of 3 first tries got no data and had to be repeated. First data came after 5, 5 and 14 minutes. The cause of the empty first try is not known.
- Must be fixed and tested, or the start moved earlier, before the first game that is not on the channel the TV was left on.
