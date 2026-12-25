# 2026-12-25 New player controls

Last updated: 2026-12-25 16:00 CST

Status: written on `feat/player-controls`, which also holds the Resume question, the Sports tab and the .ts seek fix.
All 262 unit tests passed on 7ab76d9. **Not installed on a TV, and the review below is not fixed yet. Do not merge to `main` first.**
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

## Next steps, in order

1. Fix the review list below, with a failing test first where a plain class can hold the rule.
2. Run all unit tests and one release build. One Gradle run at a time on the PC, and check for a DVR capture first.
3. The session that has ADB installs it over the old version (save the installed APK first, never uninstall).
4. Check on the TV, then merge to `main`.

## Review list

Four reviewers read the code and a second reader tried to refute each finding. All were confirmed by reading the code
and the media3 1.4.1 class files, except 18 (depends on the device) and 19 (not challenged). Nothing is fixed yet.
`PC` is `player/PlayerControls.kt`, `JPA` is `jellyfin/JellyfinPlayerActivity.kt`; line numbers are for 7ab76d9.

**Loses the saved spot**

1. PC:338. OK on the row that is playing in the queue restarts it at 0:00. Seek only for another row, then start (see 4 and 5).
2. JPA:252. After sleep and wake, Next then Previous uses the spot from before the sleep. In `onStop`:
   `if (reportSync(idx, pos, "stopped")) spots.leftAt(idx, pos)`.
3. JPA:187. A seek past 90% marks the video watched at once, because buffering counts as "not playing". With the new
   controls, skip the report while `playWhenReady` is true and the state is BUFFERING. With the switch off, keep it as on `main`.

**Does the wrong thing**

4. PC:204. OK after the end goes to 0:00 and pauses. Decide before seeking: ended means seek to 0 and play.
5. PC:203. After a playback error nothing starts again until the video is closed. Add `Owner.retry()`: open the gate again at
   `gate.pickUpAt(...)`, then `prepare()`. Use it for Play, OK, the queue row, Next and Previous when the state is IDLE.
   media3's own `Util.handlePlayButtonAction` is shorter but skips the gate, so a file that can't seek would lose its spot.
6. JPA:217. With Repeat on "This one", a finished video is never marked watched. Handle old == next with
   `DISCONTINUITY_REASON_AUTO_TRANSITION` like STATE_ENDED.
7. PC:443. With "play next" off, Repeat stops at the end. Add `loop == LoopMode.OFF` to that condition and call
   `updateStopAtEnd()` from the "loop" row. The sleep timer still wins.
8. PC:133. An open Chapters or Bookmarks page, or the time box, acts on the next video. Call `overlay.refreshPage()` in
   `itemChanged` before the early return for music; the time box remembers its item id.
9. PC:96. Night mode says On but is never applied to a new player: that callback does not fire. Apply it in `onTracksChanged`
   before `checkSound()`, only when the sound is decoded here, and turn the setting off with a message if it fails.
10. PC:468. Slow motion or night mode on DTS or TrueHD without a decoder is silent for good. Ask
    `MediaCodecUtil.getDecoderInfosSoftMatch` first, and go back to untouched sound when no audio track is selected.
11. PC:316, 533. "Remember for this show" saves the old subtitle choice. Save the language of the row that was picked, and
    don't save a track without a language as Off. Refresh the open page in `onTracksChanged` so the tick is right.
    The row is one switch for all shows, so call it "Remember speed and subtitles for each show".
12. PC:249. With "play next" off, OK on the offered Next opens the next video paused. Remember that it stopped at the end, then play.
13. PC:315. Changing the slow speed while slow motion is on loses the way back to normal speed. Change the speed with it.
14. PC:294, 277. Skip intro restarts a file that can't seek. `inIntro` needs `owner.canSeekNow()`.
15. PC:323. Shuffle ends early, because songs placed before the current one never play. Keep an own order that starts with
    the current song, and set it after `setMediaItems` (in `attach` it would crash). Keep it across a reopen.
16. `HomeModelBuilder` `ShelfEntry.toTile()`: a half-watched recorded game shows a progress bar and "N% watched" on Home,
    which gives away its length. Add `contentType != "Video"` to `showProgress`. Do not set the runtime to 0.
17. PC:232. Holding Right to the end starts the next episode a second after letting go. Pause before the seek and show the buttons.

**Smaller**

18. PC:173. A cancelled key release (`event.isCanceled`) still seeks. Drop the hold instead; leave keys that were passed on alone.
19. Subtitle size does nothing for ASS subtitles with their own size: `setApplyEmbeddedFontSizes(size == NORMAL)`.

**Still to decide:** a video marked watched stays watched when it is rewound or watched again, so its new spot is saved but
never offered. This is the same on `main`.

## Keep

- The ~1 MB .ts search, a recorded game playing alone, and no length, picture or score of a recorded game outside the player.
- Never write a score or result anywhere: recorded games are watched later.
