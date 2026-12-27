# Game segment labels (2026-12-26)

Asked: label the parts of a recorded game, starting with pregame, plus replays, free throws, timeouts and official reviews.

## Built
`tools/antenna-replay/segments.py` (tests: `test_segments.py`). Reads ESPN's public play-by-play and `marks/commercials-N.json`; writes `marks/segments-N.json` and `<video>.segments.srt`.

## Why this way
- Play-by-play gives a clock time per play, so no screen reading, new software or video decode is needed.
- The broadcast delay is unknown, so timeouts and quarter ends are matched to commercial breaks. No clear match means confidence 0.3 and nothing in the subtitle file.
- Spoilers: only play kind, period and time are kept. Overtime is folded into the 4th quarter; there is no postgame label. Labels near the end can still hint at length if read ahead.

## Checked
- Synthetic tests, and 11 past games' play-by-play with simulated breaks (tip-off placed within about 6 s).

## Not checked
- No real recording. The delay search, `LAG` (8 s) and the label edges are estimates.
- Broadcast slow-motion replays are not labeled: the play-by-play doesn't list them.
- The player doesn't use the labels yet beyond Jellyfin's subtitle list (unverified on the server).

## Next
- After the Dec 26 recording ends: run on it and check a few label times by eye.
- Player buttons ("Skip to tip-off", next part) belong with PR 43.
- The recorder thread starts it beside `commercials.py --follow`.
