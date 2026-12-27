# Phone alerts for recordings

`watch.py` sends a push notification through a self-hosted [ntfy](https://docs.ntfy.sh/) server. It needs Python 3 only, and only reads the files described in [INTERFACES.md](INTERFACES.md): `status.json` and `jobs/`.

| Alert | When | Loudness |
|---|---|---|
| Started, finished | Data first arrives; the timer ends or you stop it | Quiet |
| Did NOT start | Missed startup, or a job has no data 10 minutes after its start | Urgent |
| Stopped | Ends early, the drive fills, or `status.json` goes silent for 3 minutes | Urgent |
| Stalled, recording again | No new data for 90 s, then data returns | High |
| Missing the recording | Paused for 3 minutes: the TV left the antenna, or no signal | High |
| The TV is in use | A job can't start because of what the TV is showing. Sent once, at the first try. It keeps trying every minute | Urgent |
| Refused | A job can't run | High |
| Lost contact | The watcher itself stops checking in for 5 minutes during a recording | Urgent |
| Gap | The recorder reports lost video | Normal |
| TV not answering, TV is back | 3 failed pings while recording or about to | High |

Messages hold a fixed sentence and the recording title, and the channel when the TV is in use. No log text, errors or anything from the broadcast is sent.

## Run

    export NTFY_URL=http://<server-tailscale-ip>:8090/tv-recording
    python3 watch.py --library <recorder output folder> --tv <tv address>

`--test` sends one test alert. Run one watcher per library. It remembers what it sent in `.alerts.json` inside the library.

`watch-alerts.service` is a systemd user unit for the server. Put the settings in `~/.config/templar-tv/alerts.env` (`NTFY_URL`, `ANTENNA_LIBRARY`, `ANTENNA_TV`), copy the unit to `~/.config/systemd/user/`, then `systemctl --user enable --now watch-alerts`. It stays up after logout only if lingering is on (`loginctl enable-linger`).

## Phone

Install the ntfy app, add a subscription with "Use another server", enter the server address and the topic `tv-recording`, and keep Tailscale on. Allow the app to run in the background so alerts arrive at once.

## If the recording machine dies

While a recording is running or a job is about to start, the watcher leaves a delayed warning on the ntfy server and keeps pushing it back. If the machine or the watcher dies, the server delivers it after 5 minutes. This needs ntfy 2.16 or newer, which added replacing and cancelling delayed messages.

That works when the ntfy server is a different machine, such as a PC recording with ntfy on the server. When the recorder and ntfy share a machine, a dead machine sends nothing. Setting `NTFY_SWITCH_URL` to a topic on another ntfy server covers it. The free public ntfy.sh would do, with a long random topic name, but it is an outside service, so it stays unset until the owner chooses it.

## Limits

- A job that is more than 15 minutes away is not covered if the machine dies before then.
- The watcher sees only the library on its own machine. Run one wherever recording happens.
- The ntfy topic has no password. Anyone on the LAN or tailnet who can reach the server could read or post to it.
- Not yet tried against the server's ntfy, a phone or a real recording.
