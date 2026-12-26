# Antenna recorder interfaces

For tools built around the recorder: commercial marks, channel-change clips, scheduling, alerts, overtime and watching while recording.

Each section is marked **works now** (in `capture.py` today) or **planned** (agreed shape, not built yet). Build against planned parts, but handle their absence. All files are UTF-8. Ignore fields you don't know: new ones may be added, existing ones keep their meaning.

## Rules for every tool

- Read only. Only the recorder writes the files listed here, except your own side files.
- Never connect to the TV. It takes one ADB connection at a time, and a second client can stop a recording.
- Never lock, move, rename or delete a recording that isn't finished.
- Keep the load low while a recording runs: low priority, one job at a time, and no full decode on the recording machine.
- Never put scores or results in names, alerts or logs.

## Where recordings live (works now)

`ANTENNA_LIBRARY` is the library folder. Without it, the folder is `Recordings` beside the scripts.

Each recording is one folder: `YYYY-MM-DD HH-MM-SS Title`, in the recording machine's local time. Titles keep letters, digits, spaces and `_ . ( ) -`, and are cut at 60 characters. Games are `Game <Away> at <Home>`; tests start with `Test`.

| File | Contents |
| --- | --- |
| `Recording.ts` | Raw transport stream exactly as saved. Append-only. It holds every program of the channel, so choose streams by type, not by index. |
| `Replay.ts` | First video and all audio of the first program, copied without re-encoding and written about a second behind. Use this one for playback and analysis. |
| `status.json` | Current state, replaced about once a second. |
| `checkpoint.txt` | Event log, one line per event: `YYYY-MM-DDTHH:MM:SS text`, local time. Append-only. |
| `tv.log` | Every 30 s: free space on the TV's drive and the app in front. |
| `stall.log` | Diagnosis after a freeze. Only there if one happened. |
| `remux.log` | FFmpeg errors from making `Replay.ts`. |

`status.json` is written to `status.tmp` and renamed. If a read fails or the JSON is incomplete, try again.

After the TV's drive fills, the recorder stays 32 MiB behind the broadcast on purpose, about 45 seconds. Until then it is a few seconds behind.

## `status.json` (works now)

| Field | Type | Meaning |
| --- | --- | --- |
| `title` | text | Cleaned title |
| `start` | text | Local start time, no zone |
| `requested_seconds` | number | Planned length |
| `state` | text | See below |
| `bytes` | number | Size of `Recording.ts` |
| `elapsed` | number | Seconds since the first data |
| `stalls` | number | Freezes the recorder recovered from |
| `gaps` | number | Places where data was lost |
| `files` | number | TV rewind files read so far |
| `loops` | number | Times the TV started overwriting its rewind files |
| `stale_pages` | number | 4 KiB pages of old footage saved by mistake. Should be 0. |
| `sync_events` | number | Breaks in the stream's packet rhythm, usually weak signal |
| `sync_loss` | true/false | `sync_events` is above 0 |
| `blank_bytes` | number | Empty data saved |
| `playable_seconds` | number | Length of `Replay.ts`. Only added at the end, and missing if it couldn't be measured. |

### Telling the state (works now)

Take the text of `state` before ` | `. The suffix ` | Possible gap in replay` can follow any final state and is not a failure.

| `state` | Treat as |
| --- | --- |
| `Starting` | Starting |
| `Recording`, and `bytes` grew in the last 60 s | Recording |
| `Recording`, and `bytes` has not grown for 60 to 90 s | Stalled. The recorder retries on its own. |
| `Recording`, and `status.json` is more than 3 minutes old | Failed: the recorder or its machine went down |
| `Timer ended` | Finished |
| `Stopped by user` | Stopped, file is usable |
| `Interrupted...`, `Stopped, disk reserve reached` | Failed early, what was saved is usable |
| `Missed startup...` | Failed, nothing saved |

Growth can pause for several seconds at a file change. Don't alert before 90 seconds.

Useful `checkpoint.txt` texts: `First data`, `File N finished at ...`, `The TV now loops over ...`, `STALL`, `GAP`, `OLD FOOTAGE`, `No new data for`.

## Starting a recording (works now)

    python capture.py --antenna-highlighted --minutes 180 --title "Game Away at Home"

This presses Select on whatever is highlighted on the TV. From Python:

    folder = capture.record(title, seconds, stop=None, report=print, join=None, start_timeout=30, key=None)

`stop` is a `threading.Event`. `report(state, path, status)` is called about once a second and must return quickly. The exit code is 0 for `Timer ended` and 1 otherwise.

Settings, all from the environment: `ANTENNA_TV`, `ANTENNA_SERIAL`, `ANTENNA_USB` (optional), `ANTENNA_LIBRARY`, `ANTENNA_RESERVE_GIB` (15). Never commit their values.

There is no way yet to choose a channel by number, or to extend a running recording from another process.

## Jobs (planned)

A job is one planned recording. It keeps going through channel changes. To request one, write `jobs/<id>.json` in the library folder: write a temporary file first, then rename it.

```json
{
  "id": "20270104-1900-example",
  "title": "Game Away at Home",
  "channel": "29.1",
  "start": "2027-01-04T18:50:00-06:00",
  "end": "2027-01-04T22:30:00-06:00",
  "requested_by": "scheduler"
}
```

- Times always carry a UTC offset. The recording machine may run on UTC.
- `id` uses letters, digits and `-`, and must be unique.
- `channel` is the number shown in the TV's Guide. The job tunes once, at the start, and never again.
- If someone is using the TV at the start, the job doesn't take it over. It is refused, with a `reason`.
- Two jobs must not overlap. The later one is refused.

To change a running job, write `jobs/<id>.control.json` the same way. The recorder checks it every few seconds, and the last write wins:

```json
{"end": "2027-01-04T23:15:00-06:00", "stop": false, "by": "overtime", "reason": "still on air"}
```

`stop: true` ends the job cleanly and keeps its files. An earlier `end` is accepted only if `by` is `owner`.

A job writes one ordinary recording folder, with everything described above. `status.json` gains these fields:

| Field | Meaning |
| --- | --- |
| `planned_channel` | The channel the job asked for, such as `"29.1"`, or `null`. Use this one; the first line of `channels.jsonl` may differ. |
| `job` | The job's `id`, or `null` |
| `planned_end` | Current planned end, with offset. Changes when the job is extended. |
| `reason` | Why a job was refused or ended early, or `null` |

`state` also gains `Waiting` (before the start), `Paused, not antenna` and `Refused` (someone was using the TV, or it overlapped another job).

## Channel changes (planned)

When the TV's channel changes, the recorder keeps recording whatever the TV shows, until the planned end. It never tunes back. Each change starts a new part file in the same folder:

- `Recording.ts` and `Replay.ts` are the first part.
- `Recording-2.ts` and `Replay-2.ts` are the second, and so on.
- `bytes` in `status.json` then counts all parts together, and `playable_seconds` adds them up.

`channels.jsonl` holds one JSON line per channel, append-only. The first line is the starting channel:

```json
{"at": "2027-01-04T18:50:21-06:00", "part": "Recording.ts", "bytes": 0, "channel": "29.1", "station": "KFAA"}
{"at": "2027-01-04T19:42:10-06:00", "part": "Recording-2.ts", "bytes": 0, "channel": "8.1", "station": null}
{"at": "2027-01-04T20:05:00-06:00", "part": null, "bytes": 0, "channel": null, "station": null, "source": "not_antenna"}
```

| Field | Meaning |
| --- | --- |
| `at` | ISO time with offset |
| `part` | Name of the raw part file that starts here, or `null` while paused |
| `bytes` | That part's size at this moment, 0 for a new part |
| `channel` | Channel number as text, or `null` when unknown. Never guessed. |
| `station` | Station name, or `null` when unknown. Never guessed. |
| `source` | `"not_antenna"` while the TV shows an app or HDMI. Otherwise missing. |

- For a raw part `Recording-N.ts`, the playable file is `Replay-N.ts`.
- A part ends where the next line begins. A few seconds between parts are always lost.
- The start of a new part can be lost for longer if the TV's first rewind file is missed. `at` is the time of the part's first saved data, not of the button press.
- No `channels.jsonl` means an older recording: one part, channel unknown.

## Side files (planned)

Write only inside these folders, which you create in the recording's folder:

- `marks/commercials-1.json`: commercial marks for part 1, `-2` for part 2 and so on. Never cut the recording itself.
- `clips/`: clips and their list, `clips/clips.json`.
- A log that spans recordings, such as unique commercials, belongs in `<library>/commercials/`.

So a folder in the library without `status.json` is not a recording.

```json
{"version": 1, "source": "Replay.ts", "tool": "name and version", "complete": false,
 "marks": [{"start": 1700.0, "end": 1940.0, "confidence": 0.9, "id": null}]}
```

Times are seconds from the start of that part's replay file, not its raw timestamps, which don't begin at zero.

## Reading while it records

`Replay.ts` can be opened and read at any time. Its length isn't final until `state` is final, so read forward from the start or from a known offset. Expect short bursts of damaged video where the signal was weak.

## Rehearsing without a TV

`rehearsal/rehearse.py` runs the real recorder on Linux against a stand-in for the TV, including the overwrite of the rewind files.
