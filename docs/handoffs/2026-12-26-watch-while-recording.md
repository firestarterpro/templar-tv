# Watch a game while it records (2026-12-26)

## What changed in the app
- A "Video" (My Sports, Recorded Shows) is followed by size while it plays. When playback nears the end the player knows and the file has grown, the same file is opened again at the same spot.
- Caught up with live, it waits for about three minutes of new video, then plays them. The owner prefers a few minutes of buffer to being right at live (2026-12-26): they usually start in the 2nd quarter, skip commercials and catch up by the end of the 4th.
- While the file is growing it is never marked watched. A video's length as measured by Jellyfin is not trusted for resume.
- Opening My Sports asks Jellyfin to rescan the Sports library.

## Why
- ExoPlayer learns a .ts file's length only when it opens it. Reopening is far smaller than a segmenting server, and needs no new service, address or Jellyfin restart.
- The server side is a hard link of the recorder's Replay.ts into the Sports library (tools/antenna-replay/live_publish.py, PR into the recorder branch), so the file keeps one name and the watch position stays.

## Checked
- 299 unit tests and the release build pass (cloud container).

## Not checked
- Not installed. Nothing has played a growing file through the real Jellyfin on the Streamer.

## Open
- Moving a finished game to the USB drive: leave a symlink at the old Sports path so Jellyfin keeps the same item and watch position. Jellyfin needs access to the drive (restart, needs the owner's yes).

## Rollback
- Revert the PR, or reinstall the previous APK.
