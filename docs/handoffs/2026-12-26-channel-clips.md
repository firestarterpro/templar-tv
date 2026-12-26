# Channel-change clips (2026-12-26)

`tools/antenna-replay/snippets.py` cuts the other-channel parts of a finished recording into
labeled clips. Tested with synthetic video only. It has not seen a real TV recording.

## Wiring it in
After a recording ends: `snippets.split(folder, publish=ANTENNA_ARCHIVE)`, or
`python snippets.py <folder> --publish <archive>` on the machine that holds the archive.
It needs `channels.jsonl` from the recorder (see `tools/antenna-replay/INTERFACES.md`, rehearsed by
the recorder, not tried on the TV) and reads `planned_channel` from `status.json`. Without `channels.jsonl` the command
line does nothing. The list of clips is `clips/clips.json` in the recording folder.

## Decisions
- Clips show under Recorded Shows, in a "Channel clips" folder. No app change: Recorded Shows
  already exists, and its filename rule gives a title and time and drops the picture, so no
  frame with a score shows in Templar TV. Jellyfin's own apps may still show a frame.
- Titles carry the channel, station, program if known, and length. No scores.
- Cuts use the part files and byte offsets, not timestamps, so a channel's new streams are kept.
- Clips are copies. The recording is never changed. Flips under 5 seconds are logged, not saved.
- A channel number with subchannels (8.2) may give the first program's picture (8.1), because the
  cut takes the first video stream, as `Replay.ts` does.
- The recorder numbers only the starting channel. Other clips are named "Unknown channel", and going
  back to the game channel looks the same, so an unknown stretch over 20 minutes is not copied. A
  shorter return to the game will show up as a clip.
- Program names need a `guide.json`. Nothing writes one yet, so clips are named by channel.
