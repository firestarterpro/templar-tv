# 2026-11-29 Music: split the 4 lumped compilation albums, one reviewed album at a time

For: Cline (no prior knowledge of this project assumed). Status: not started.

## Goal

Four "albums" in the Jellyfin music library are piles of unrelated tracks. Regroup them into sensible albums without losing or damaging a song.

**Owner decision (2026-11-29): no automatic split.** Review **each** of the four albums with the owner before applying it, and have a rollback script ready before every apply.

## How to work through this file

1. Do the numbered tasks **in order, one at a time**.
2. If something on the server does not match what this handoff says, stop and tell the owner.
3. Do only what the task says. Never invent a path, command or id.
4. Every step that changes server data needs the owner's yes at that moment.
5. If you are blocked, ask one short question and wait.

## Ground rules

- This task is about the owner's **home server and music library**, not the Android app. No app code, build or TV install.
- Read first: `C:\Templar Archives\Cybernetics Core\stacks-attacks\AGENTS.md`.
- Server facts (SSH alias, addresses, folders, backups) live in the **private** repo `firestarterpro/nydus-canal`, local folder `C:\Templar Archives\Nydus Canal` (`runbooks/` and `handoffs/`). The `templar-tv` repo is **public**: never put addresses, user names, passwords or library listings in it. Write result notes into `nydus-canal`.
- On this PC use Windows OpenSSH (`C:\Windows\System32\OpenSSH\ssh.exe`); the Git Bash `ssh` is refused.
- PowerShell is Windows PowerShell 5.1. Give the owner one `& { ... }` block per action that copies output and errors to the clipboard.
- **Never delete permanently.** Move removed files to the server's holding folder. Back up any database before a change.
- `sudo` and web-admin steps are the owner's to run.
- Report only what you observed.

## Current state (after the 2026-11-28 declutter)

The library is managed by **beets** on the server and served by Jellyfin: 10,276 tracks, 729 albums, 460 album artists, 24 genres. The declutter deliberately skipped these:

| beets album id | Album | Tracks | Distinct album names on its tracks |
| --- | --- | --- | --- |
| 714 | What It Is (Versions) | 50 | 50 |
| 715 | I'm Good (Blue) | 100 | 100 |
| 711 | 3 Songs At A Time Sampler | 100 | 90 |
| 717 | WE DON'T TRUST YOU | 100 | 72 (17 tracks are that real album) |

Read first:
- `C:\Templar Archives\Nydus Canal\handoffs\2026-11-28-music-declutter.md` (private: server paths, backup locations, rollback command).
- `C:\Templar Archives\Robotics Facility\Templar TV\music-declutter\declutter-2026-11-28\` (local, untracked, **never commit**): `apply_declutter.py` shows the beets calls and the `plan`/`backup`/`apply` pattern; `rollback-declutter-2026-11-28.sh` shows the rollback pattern.

The server's beets Python is `~/.local/share/beets-venv/bin/python`.

## Tasks

### 1. Preflight (read-only)
Confirm no import or upkeep job is running, record free space, and confirm the four album ids, names and track counts still match. Ask the owner to run Jellyfin → Dashboard → **Scan All Libraries** if not done since 2026-11-28 (MUSIC-3).

### 2. Report script (read-only)
Save as `split_report.py`, copy to the server's `/tmp`, run with the beets Python. It works on a **copy** of the database.

```python
import csv, shutil, sys
from beets import config, library

config.read(user=True, defaults=True)
src = config["library"].as_filename()
copy = "/tmp/split-report-library.db"
shutil.copy2(src, copy)
lib = library.Library(copy, config["directory"].as_filename())
with open(sys.argv[1], "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["album_id", "item_id", "artist", "albumartist", "title", "track_album", "year", "track", "mb_albumid", "path"])
    for aid in (714, 715, 711, 717):
        album = lib.get_album(aid)
        if album is None:
            print("missing album", aid)
            continue
        for i in album.items():
            path = i.path.decode("utf-8", "replace") if isinstance(i.path, bytes) else str(i.path)
            w.writerow([aid, i.id, i.artist, i.albumartist, i.title, i.album, i.year, i.track, i.mb_albumid, path])
print("done")
```

Copy the TSV back to the local `music-declutter\split-<date>\` folder.

### 3. Review one album with the owner
Order: 714, 715, 711, 717. For the **current album only**, show:
- how many tracks fall in groups of two or more (same cleaned track album and artist),
- how many are single tracks,
- which look doubtful (empty or odd album names, duplicates of songs already in the library),
- a proposed destination for every track, as a TSV the owner can open,
- the album and album-artist counts **before and projected after** (splitting can raise the album-artist count),
- the choice for single tracks: ⭐ a: the existing "Templar Collections" albums; b: each to its real album under its real artist; c: a "Singles" album per artist.

For 717 keep the 17 real tracks as that album. Wait for the owner's yes, changes, or skip. **No yes, no apply.** If MusicBrainz is consulted, stay under one request per second with a generic client name.

### 4. Back up and write the rollback script (this album)
Before touching anything:
- copy the beets database to the backups folder as `library-pre-split-<album id>-<date>.db`,
- export the old values of every affected track's changed tags to a TSV,
- copy the files that will move into the holding folder `.../pre-split-<album id>-<date>/`,
- write `rollback-split-<album id>-<date>.sh` modelled on the declutter script: park moved files (no deleting), restore the copied files, restore the database copy, rewrite tags. Check it with `bash -n`.

Rolling back restores the whole database copy, so rollbacks must run **newest first**. Write that at the top of each script.

### 5. Apply (this album)
A script with `plan` and `apply` modes that reads the approved TSV only. Tag changed items `split:<date>-<album id>`, update tags, create albums with `lib.add_album(...)`, remove emptied album records with `delete=False`, then `beet move` and `beet write` for that tag. If this PC's safety layer blocks remote writes, give the owner one PowerShell command instead.

### 6. Verify (this album)
Track count and audio-file count unchanged; no changed track points to a missing file; ffmpeg decode of changed files has no failures; counts match the projection. Report to the owner. If wrong, run that album's rollback.

### 7. Repeat tasks 3–6 for the next album.

### 8. Close
Rescan the storage index for the music source (see AGENTS.md; `~/bin/si-media-scan.sh`), ask the owner to Scan All Libraries, and write a dated handoff in `nydus-canal` with per-album results, rollback commands and unresolved tracks.

## Definition of done

- Each of the four albums was reviewed with the owner and applied or deliberately skipped.
- Same number of songs; zero missing files; a rollback script per applied album.

## Owner actions

- **MUSIC-2 (BLOCKING, per album):** approve, change or skip each album after its review.
- **MUSIC-3 OWNER ACTION:** run Scan All Libraries in Jellyfin.
