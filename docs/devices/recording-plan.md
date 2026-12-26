# Antenna recording and HDMI display plan

## Device roles

- Google TV Streamer handles streaming, Cast and the existing launcher. Keep the stock launcher fallback.
- Toshiba Fire TV Edition owns antenna tuning, USB rewind and input switching. The recorder uses authorized local ADB and watches for the next numbered USB file near each measured 1 GiB boundary. Changing inputs can interrupt it.
- Windows companion captures locally, builds a seekable replay, and optionally sends verified 256 MiB blocks to a Linux server. Preserve the local original on failure.
- Server HDMI is an output for saved games and dashboards. It cannot supply the TV tuner stream to the recorder. Keep admin consoles, login screens and private browser sessions off the shared display.

## Verification gates

1. Compare the earlier 20-minute test with a 120-minute trial using 4 KiB reads instead of 64 KiB. This is an experiment. Track elapsed versus playable duration, transport packet gaps, source termination and USB file rotations. Inspect packet continuity independently of the remux.
2. Before relying on full games, prove an uninterrupted recording longer than a game including overtime. If a segment closes, preserve it and flag partial coverage. Never retune an occupied TV automatically. Check usable USB capacity and PC disk reserve first.
3. Verify completed uploads by comparing SHA-256, decoding audio and video on the server and confirming read access from the media container. Keep trial footage separate from the sports library. Do not assume a mounted directory is a published library.
4. Validate HDMI video and audio with a short local replay outside a recording. If no graphical session is running, defer desktop setup until the display stack and access model are approved. Keep a rollback to the prior input and avoid disturbing media services.
5. For dashboards use a dedicated read-only display session with a large 720p-safe layout. Start with storage, service health and the next game. Hide scores and private data by default. Keep existing private endpoints private. Cast a single browser tab for immediate use.
6. Validate a separate recordings library and a player entry on the Streamer before offering playback there. Test resume, subtitles, alternative audio, interrupted transfers and low storage.

## Device findings

Live TV settings and the exposed Android settings examined had no adjustable rewind size. The observed tuner created numbered files at about 1 GiB. File creation notifications were inconsistent. Proactive opening of the next numbered file crossed a boundary once. One minute of playback around that transition decoded on both hosts. Seven verified blocks produced a single server copy of about 30 minutes. Other runs stalled sooner. A longer idle threshold did not resolve this. Treat all captures as partial until checked. A two-hour continuous test has not passed.
