# Toshiba Fire TV Edition • Antenna Replay

Experimental Windows CLI for a paired Toshiba 32LF221U19 using its native USB rewind buffer. Keep the TV on stock Fire OS. No launcher changes are needed. Use only your own accessible broadcasts.

Use Python 3.11+, ADB, FFmpeg and ffprobe on PATH. Set these environment variables privately in the current terminal.

- ANTENNA_TV is the authorized ADB target including port.
- ANTENNA_SERIAL is the expected TV serial.
- ANTENNA_USB is the mounted volume path under /storage.
- Optional ANTENNA_SSH is an existing trusted SSH alias. ANTENNA_ARCHIVE is an absolute Linux media directory. The server needs Python 3, ffprobe and space for the replay plus 20 GiB.

From this directory, highlight Antenna in Inputs or a different live channel in Guide. The command sends Select to the highlighted item. Check the selection first. Reopening Antenna resets existing rewind.

    python recorder.py --antenna-highlighted --minutes 20 --title "Game test"

Leave the PC awake and TV tuned. Monitor status.json and open Replay.ts in VLC. A missed startup requires a fresh tune. Normal completion ends the reader and leaves the TV playing. Switching inputs or a new USB segment can interrupt capture. The reader only follows the first segment. Complete games are unverified.

To copy a finished replay, pass its actual path to the following command.

    python server_save.py "Recordings/<folder>/Replay.ts"

Titles starting with Game followed by a space use Games. Others use Shows. The upload checks the end, may trim two seconds from a temporary copy, and verifies SHA-256 before publication. Review warnings for gaps. Keep recordings, device details and receipts private. The personal Windows UI and sports calendar stay local.

See the [recording and HDMI display plan](../../docs/devices/recording-plan.md) for validation gates.

[TV menu steps and approved screenshots](../../docs/devices/toshiba-menu-log.md)
