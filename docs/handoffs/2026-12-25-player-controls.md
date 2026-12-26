# 2026-12-25 New player controls

Last updated: 2026-12-26 00:50 CST

Status: written on `feat/player-controls`, which also holds the Resume question, the Sports tab and the .ts seek fix.
All 272 unit tests pass and the release build succeeds. The review is fixed. Installed on the Streamer 2026-12-25 17:20; it opens without a crash and the owner reports all buttons work (2026-12-26). **Resume, sleep and wake, and Dolby slow motion are not confirmed yet.**
Switch: Settings > Features > "New player controls", on by default. Off brings back the old player.

## Remote

| Button | Does |
|---|---|
| OK | Play or pause |
| Left / Right, tap | Skip by your setting |
| Left / Right, hold | Move through the video; it plays from there when you let go |
| Up | Buttons and the gear menu |
| Down | Was the queue; since 2026-12-26 the step size, see 2026-12-26-instant-replay.md |
| Back | Closes the page, then the buttons, then the player |

Skip (back and forward) and hold speed are set in the gear menu, separately for movies and shows, recordings, and music.
The gear menu also has speed, subtitles, sound track, A-B repeat, jump to a time, chapters, bookmarks, picture, repeat,
shuffle, play next, sleep timer, night mode, remember speed and subtitles for each show, and stats. Rows with nothing to offer are hidden.

## How it is built

Everything is in `player/`. The rules are plain classes with unit tests (`SkipSettings`, `HoldScrub`, `RemoteKeys`,
`PlaybackExtras`, `PlayerMenu`, `Markers`). `PlayerOverlay` only draws, `PlayerControls` connects them to the player, and
`JellyfinPlayerActivity` keeps the Resume question and saving. Settings and bookmarks stay on the device.

## Check on the TV first

1. Slow motion and night mode with Dolby sound. The player reopens at the same spot to decode the sound itself.
2. Focus in the buttons and the side panel, and Back from each.
3. Holding Left or Right to the very start and end.
4. Sleep and wake, and the next episode.

## Known limits

- Subtitles inside the file only; separate subtitle files on the server are not loaded yet.
- "Recordings" are everything in a home video library, so family videos share those skip settings.
- No preview pictures while moving, and no subtitle or sound delay.

## Review list: fixed (2026-12-25, cloud session)

All 19 review findings are fixed on this branch. Small decisions are in `player/PlayerRules.kt` with tests;
the parts that need a real player (queue row, retry, wake from sleep, night mode, shuffle) were not run on a device.

- Saved spot: the playing queue row is not moved (1); the spot is kept in the queue after sleep (2); a jump that is
  still loading is not saved, so it can't mark a video watched (3).
- 4 to 15, 17: as the review described. After an error, Play, OK, the queue, Next and Previous open the video again.
  If decoding leaves a video silent, it goes back to untouched sound and is not tried again for that video.
- 16: home videos and recorded games ("Video") show no progress bar on Home.
- 18, 19: a cancelled button release does not seek; subtitle size now applies to styled subtitles.

## Next steps, in order

1. Finer skip steps (1, 5 and 15 seconds, near frame by frame) for the remote and the tablet, asked for by the owner 2026-12-26.
2. Confirm Resume and the rest of the list above in normal use.

**Still to decide:** a video marked watched stays watched when it is rewound or watched again, so its new spot is saved but
never offered. This is the same on `main`.

## Keep

- The ~1 MB .ts search, a recorded game playing alone, and no length, picture or score of a recorded game outside the player.
- Never write a score or result anywhere: recorded games are watched later.
