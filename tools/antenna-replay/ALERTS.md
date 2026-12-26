# Phone alerts for recordings

`watch.py` sends a push notification through a self-hosted [ntfy](https://docs.ntfy.sh/) server. It needs Python 3 only, and reads the recorder's `status.json` files without touching the recorder.

| Alert | When | Loudness |
|---|---|---|
| Started, finished | Data first arrives; the timer ends or you stop it | Quiet |
| Did NOT start | Missed startup, or a planned recording has no data 10 minutes after its time | Urgent |
| Stopped | Ends early, the drive fills, or the recorder goes silent for 150 s | Urgent |
| Stalled, recording again | No new data for 60 s, then data returns | High |
| Gap | The recorder reports lost video | Normal |
| TV not answering, TV is back | 3 failed pings while recording or about to | High |

Messages hold a fixed sentence and the recording title. No log text, errors or anything from the broadcast is sent.

## Run

    export NTFY_URL=http://<server-tailscale-ip>:8090/tv-recording
    python3 watch.py --library <recorder output folder> --expected expected.json --tv <tv address>

`--test` sends one test alert. Run one watcher per library. It remembers what it sent in `.alerts.json` inside the library.

`watch-alerts.service` is a systemd user unit for the server. Put the settings in `~/.config/templar-tv/alerts.env` (`NTFY_URL`, `ANTENNA_LIBRARY`, `ANTENNA_TV`, `EXPECTED`), copy the unit to `~/.config/systemd/user/`, then `systemctl --user enable --now watch-alerts`. It stays up after logout only if lingering is on (`loginctl enable-linger`).

## Phone

Install the ntfy app, add a subscription with "Use another server", enter the server address and the topic `tv-recording`, and keep Tailscale on. Allow the app to run in the background so alerts arrive at once.

## What the recorder must provide

One folder per recording in the library, with `status.json` holding `title`, `start` (local ISO time), `state` and `bytes`, rewritten about every second while running. `state` begins with `Starting` or `Recording` while running; `Timer ended` and `Stopped by user` are good endings, anything else is not. `gaps` is optional. `capture.py` and `recorder.py` already do this.

For "did not start", whatever schedules a recording also writes `expected.json`:

    [{"title": "Game Away at Home", "start": "2026-12-26T18:45:00-06:00", "minutes": 210}]

## Limits

- If the server itself or its network is down, nothing can be sent.
- A recording made on the PC is not seen by the server's watcher.
- The ntfy topic has no password. Anyone on the LAN or tailnet who can reach the server could read or post to it.
- Not yet tried against the server's ntfy or a phone.
