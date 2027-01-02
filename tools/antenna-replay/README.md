# Toshiba Fire TV Edition • Antenna Replay

Experimental Windows CLI for a paired Toshiba 32LF221U19 using its native USB rewind buffer. Keep the TV on stock Fire OS. No launcher changes are needed. Use only your own accessible broadcasts.

Use Python 3.11+, ADB, FFmpeg and ffprobe on PATH. Set these environment variables privately in the current terminal.

- ANTENNA_TV is the authorized ADB target including port.
- ANTENNA_SERIAL is the expected TV serial.
- Optional ANTENNA_USB is the mounted volume path under /storage. If unset, the drive holding Live TV rewind files is found automatically.
- Optional ANTENNA_SSH is an existing trusted SSH alias. ANTENNA_ARCHIVE is an absolute Linux media directory. The server needs Python 3, ffprobe and space for the replay plus 20 GiB.

From this directory, highlight Antenna in Inputs or a different live channel in Guide. The command sends Select to the highlighted item. Check the selection first. Reopening Antenna resets existing rewind.

    python recorder.py --antenna-highlighted --minutes 20 --title "Antenna test"

Leave the PC awake and TV tuned. Monitor status.json and open Replay.ts in VLC. A missed startup requires a fresh tune. Normal completion ends the reader and leaves the TV playing. Switching inputs or a new USB segment can interrupt capture. The reader attempts to open the next numbered file as the current file approaches 1 GiB. Timing is device-specific. Complete games are unverified.

### Piecewise recorder (capture.py)

Use this one for long recordings. It uses the same settings and output files, and runs on Windows and Linux. [INTERFACES.md](INTERFACES.md) describes its files for other tools.

    python capture.py --antenna-highlighted --minutes 20 --title "Antenna test"

- It copies small pieces with a time limit. If a piece hangs, a spare reader continues from the last saved byte.
- The TV removes each file's name 12 to 25 ms after creating it, so waiting for the name sometimes misses it. This recorder creates the next empty file early and holds it open, and the TV then writes into that file.
- Only one reader is active at a time. Two at once produced blank data.
- stall.log and tv.log record what the TV was doing. The settings are listed at the top of capture.py.
- 2026-12-26, real TV: a first version that waited for names stopped at 46 of 80 minutes. The current method recorded 80 of 80 minutes across two file changes with no hang. Hang recovery is only rehearsed with injected hangs. When the TV drive fills (80% of its free space, 102 minutes in one test) the TV loops over the same files. Following that loop is rehearsed with imitation files over almost three loops, byte for byte, on Windows and Linux (rehearsal/rehearse.py). On real TV it first followed the loop on 2026-12-26 for 28 minutes, until the PC went down. About two minutes of old footage were mixed in at the start because it read 1 MiB behind the TV; at 32 MiB behind none was seen after that. A full game length is not yet verified.

#### Ending a game recording

`overtime.py` runs beside the recorder and uses the job files in [INTERFACES.md](INTERFACES.md):

    python overtime.py <library folder>

- It applies to jobs titled like "Game Jazz at Pacers" that are 2 hours or longer.
- While the game is on or has not started, the end keeps moving forward, at most 3 hours past the first planned end.
- Once ESPN's public scoreboard says the game is final, the job records at least 38 more minutes for the postgame show, runs on to the next quarter hour plus 2 minutes, and is then stopped, even if that is earlier than planned.
- It never runs into the next job, and a job changed by anyone else is left alone. The feed is unofficial; if it cannot be read, nothing is stopped early and the recording gets up to 45 extra minutes.
- Pregame: the scheduler starts 35 minutes before tip-off. All three lengths are in `game_length.py`. They are estimates, not the station's listings; the 38 comes from one game.

Checks: `python -m unittest test_overtime`. Not yet run beside a real recording.

To copy a finished replay, pass its actual path to the following command.

    python server_save.py "Recordings/<folder>/Replay.ts"

Titles starting with Game followed by a space use Games. Others use Shows. The upload checks the end, may trim two seconds from a temporary copy, and verifies SHA-256 before publication. Review warnings for gaps. Keep recordings, device details and receipts private. The personal Windows UI and sports calendar stay local.

See the [recording and HDMI display plan](../../docs/devices/recording-plan.md) for validation gates.

[TV menu steps and approved screenshots](../../docs/devices/toshiba-menu-log.md)


### Watch on the PC while the server records

Needs Python, VLC and ssh on the PC. Nothing is installed or changed on the server.

    python watch_live.py --host <ssh alias> --library <recordings folder on the server>

It copies the growing recording into `Recordings/Watching` and opens it in VLC. Later, double-click `Watch live game.cmd`. Skip commercials by hand with VLC's jump keys (Alt+Right is 10 s, Ctrl+Right is 1 min). `--part 2` shows what came after a channel change. The copies stay on the PC until you move them to the Recycle Bin.

### Watch while it records

On the machine that records, with the Jellyfin Sports folder on the same disk as the recordings:

    python3 live_publish.py "<recording folder>" --watch

It hard-links the growing `Replay.ts` into `Games` or `Shows` under its usual name, so Jellyfin and Templar TV can play it while it grows. Skip `server_save.py` for that recording. To move a finished game to another drive later, leave a symbolic link at the old library path so Jellyfin keeps the watch position. Not yet tried on the server.

### Optional block transfer

Once Replay.ts exists, use a second terminal with the same private environment to follow an active recording. Choose the destination explicitly.

    python segment_save.py "Recordings/<folder>" Games

Use Shows for other recordings. The PC reads 256 MiB blocks. The existing SSH host appends them in order to one hidden staging file and checks each block. On completion the server checks the whole replay hash and publishes the file without overwriting an existing recording. The final block may be smaller. Inspect transfer.jsonl and status.json together. An interrupted session can produce a verified partial replay. The hash checks transfer integrity only. Unlike server_save.py this path preserves the exact replay bytes including any damaged tail.

The server must support Python 3, file locking and hard links. No new daemon is required. Do not start multiple transfers for the same title. If interrupted, retry the same command with the original folder. A partial block or differing content requires manual review. Keep local originals.

### Game segment labels

    python commercials.py "Recordings/<folder>/Replay.ts" --follow
    python segments.py "Recordings/<folder>/Replay.ts" --follow

Labels pregame, the quarters and overtimes, breaks and halftime, timeouts, free throws, reviews, commercials and postgame, with scores, into `marks/segments-1.json` and `Replay.segments.srt`. It reads the commercial marks and ESPN's play-by-play, so the files show the result. When a labeled timeout shows that a skip would land on a stats card, it moves the end of that commercial mark to just before play goes on. See the top of `segments.py`.

### Replays (replays.py)

    python replays.py "Recordings/<folder>/Replay.ts"

Run it after `commercials.py` and before `segments.py`, once the recording has ended. It finds the replays shown during play, from the animation around them or, where there is none, from the small logo on them, and writes `marks/replays-1.json`. `segments.py` then labels them "Replay". Nothing about a channel is built in. On the server a full game takes about 4 minutes, using several processor cores at the lowest priority.

### Stat claims (stat_claims.py)

    python stat_claims.py "Recordings/<folder>/Replay.ts"
    python stat_claims.py --import list.csv

Reads the closed captions out of the recording (`captions.py`, no other tool needed) and collects what the crew says about stats, such as streaks, averages and rankings, with the time, the player or team, and their words. All games go into one list, `Recordings/claims/claims.csv`, and each recording keeps its own in `claims/`. Nothing is checked for truth. The rules prefer keeping too much, so some rows are plain play. `--import` adds a list made by hand. The files hold broadcast text: keep them private and out of this repository.

### One file per game

Read the guide in away-at-home order. Use a title like "Game Away at Home" with the actual team names. The recording start time becomes the filename prefix. Only publish the final game in Games. Never include scores, results or technical suffixes. Use Shows for rehearsals.

For multiple non-overlapping, finished replays, keep them local until assembly. Check that the guide and timestamps describe the same event. Do not concatenate a redundant backup or overlapping captures.

    python assemble_game.py --away "Away" --home "Home" "Recordings/<first>" "Recordings/<second>"

The helper checks track order, stream-copies, checks duration and decodes each join. It preserves sources. Inspect Replay.ts in the new folder before sending that single folder with segment_save.py. If joining is unsafe, retain distinct titles ending in part 1, part 2 and so on, and disclose the split. Check the full game separately for missing footage. A checksum alone cannot detect reception gaps.

### Automatic recording

`schedule.py` records every Mavericks game on antenna (NBC 5.1, ABC 8.8, KFAA 29.1) from 35 minutes before tip-off (the pregame show) for 225 minutes (`ANTENNA_GAME_MIN`). With `ANTENNA_FILE_GAMES=1` it also files finished games under Games, skipping any already linked there. The schedule comes from ESPN's public feed, refreshed every 3 hours, and only times, teams and channels are kept. A KFAA game that is also on ESPN, Prime, NBCSN or Peacock is listed as unconfirmed and skipped until `overrides.json` gives it a channel. `python3 schedule.py list` shows what will be recorded. `run` records through `record_channel.py` and needs its settings. It warns about channels that have no Guide picture or have not been tried on the real TV. Other settings are at the top of the file. A recording cut off by a reboot or a fault continues as the next part. Each game is published as a job in `jobs/` and recorded with `--job`, so an overtime extension applies. Parts made by a channel change are filed too, marked `continued`, since their channel is unknown.

When a KFAA game's recording fails, never starts or has real gaps, `reair.py` adds a backup from a re-air listed by OnTVTonight (or right after the live recording if none is listed), titled `... re-air`.

On the server use `antenna-scheduler.service`. It is not installed yet, and a full run on the real TV is unverified.
### Commercials (commercials.py)

Run after a recording finishes. It never cuts the recording.

    python commercials.py "Recordings/<folder>/Replay.ts"

To mark breaks while a game is still recording, start it beside the recorder. It reads key pictures only, updates the marks every minute, and does the full pass when the recording ends.

    python commercials.py "Recordings/<folder>/Replay.ts" --follow

It writes `marks/commercials-1.json`, `Replay.edl` and `Replay.commercials.srt` (also beside the linked copy under `ANTENNA_ARCHIVE`, which is how the TV gets them), and keeps one small copy of each distinct commercial with an air log in `Recordings/commercials/`. It needs only Python and FFmpeg. During a game a mark ends about 3 seconds before the live picture is back, not at the last commercial, so a skip also passes promos and bench shots. That applies to recordings whose title has the word Game. In other shows a mark ends with the last commercial, as the logo comes back up to a minute after the show does. Checked by eye on one full game on 2026-12-26: all 21 breaks were marked, all 12 skips during play landed 2 to 5 seconds before the live picture, and 3 of 8 marks before, between or after play were 15 to 32 seconds off at an end. See the notes at the top of the file and `docs/handoffs/2026-12-26-commercial-edges.md`.
