# Recording alerts (2026-12-26)

Built `tools/antenna-replay/watch.py`; setup in `ALERTS.md`. Status: tested with synthetic files only, not installed. The server runs ntfy 2.38.4 (recorder thread), which supports the lost-contact warning.

Decisions and why:
- ntfy, because it already runs on the server: no new paid service or account.
- A separate read-only program, so an alert bug cannot stop a recording.
- Fixed message text plus the title, so no score can reach the phone.
- A delayed "lost contact" message on the ntfy server, because a dead recording machine cannot report itself.
- A backup ntfy server (`NTFY_SWITCH_URL`) is left unset: an outside service is the owner's choice.

Next: after the Dec 26 game, run it on the recording machine, subscribe the phone, and send `--test`.
