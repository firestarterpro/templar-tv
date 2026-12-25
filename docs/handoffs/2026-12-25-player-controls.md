# 2026-12-25 New player controls

Last updated: 2026-12-25 15:41 CST

Status: written on `feat/player-controls`, which also holds the Resume question and the Sports tab. **No device check yet.**
Switch: Settings > Features > "New player controls", on by default. Off brings back the old player.

## Remote

| Button | Does |
|---|---|
| OK | Play or pause |
| Left / Right, tap | Skip by your setting |
| Left / Right, hold | Move through the video; it plays from there when you let go |
| Up | Buttons and the gear menu |
| Down | Queue |
| Back | Closes the page, then the buttons, then the player |

Skip (back and forward) and hold speed are set in the gear menu, separately for movies and shows, recordings, and music.
The gear menu also has speed, subtitles, sound track, A-B repeat, jump to a time, chapters, bookmarks, picture, repeat,
shuffle, play next, sleep timer, night mode, remember for this show, and stats. Rows with nothing to offer are hidden.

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
