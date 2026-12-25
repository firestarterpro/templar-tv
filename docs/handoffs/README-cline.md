# Pending work: handoffs for Cline (2026-11-29)

Facts were checked against `origin/main` and the project's records on 2026-11-29. No app code changed when these were written. Written for a mid-size model: numbered tasks, exact paths and commands.

## How to run them

- First bring these files into the local folder:

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; $o = & { git fetch origin; git checkout main; git merge --ff-only origin/main } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Give Cline **one file per session** (provider modules: one stage per session).
- Cline works the tasks in order and stops at anything marked BLOCKING.
- App tasks run one at a time: one branch, one build, one install each.

## Where things stand

- **TV app:** tabs, in-app Jellyfin playback, app Move/Hide and feature flags are merged (PRs #15, #17, #18, #22, #23) and were reported installed on the Streamer, with the Google Home menu reachable. Last recorded: 161 unit tests passing. PRs #24 and #25 changed only the workflow trigger and the rules header.
- **Paramount+:** reported not playing videos (2026-11-29).
- **Music:** declutter applied and verified 2026-11-28. Four lumped albums remain.

## Order

| Order | Handoff | Depends on | Needs the owner |
| --- | --- | --- | --- |
| 1 | [Paramount+ playback: diagnose and fix](2026-11-29-paramount-playback-fix.md) | nothing | Yes |
| 2 | [Jellyfin resume and watched sync](2026-11-29-jellyfin-resume-sync.md) | nothing | RESUME-1 |
| 3 | [DTS/TrueHD server transcoding](2026-11-29-audio-transcoding.md) | 2 merged | Merge approval |
| 4 | [B6 typed search](2026-11-29-b6-typed-search.md) | nothing | TMDB token, merge approval |
| 5 | [B7 keyboard shortcuts](2026-11-29-b7-keyboard-shortcuts.md) | 4 helps type-to-search | Keyboard in hand |
| 6 | [B8 layout backup](2026-11-29-b8-layout-backup.md) | nothing (can move earlier) | No |
| 7 | [Provider modules](2026-11-29-provider-modules.md): Peacock, Prime Video, YouTube, then Paramount+ | 1 for Paramount+ | Plays shows |
| Parallel | [Music: split 4 albums, reviewed one by one](2026-11-29-music-compilation-split.md) | library scan | Reviews each album |

## Decided by the owner (2026-11-29)

| Topic | Decision |
| --- | --- |
| Family access | **Done.** No handoff. |
| Services | Paramount+, Prime Video, Peacock, YouTube. Max, Netflix and Hulu are out of the near-term order. |
| Paramount+ | Diagnose and fix first, then the Peacock, Prime Video and YouTube modules. |
| DTS/TrueHD | Jellyfin server-side transcoding. Writer's scope reading: audio only, video copied. |
| Compilation albums | No automatic split. Review each of the 4 albums with the owner before applying, with a rollback script. |
| Cline model | Mid-size, capable (DeepSeek class). |
| Deeper Album Hunt | **Closed.** The owner will do it. No handoff. |

## Still open

⭐ default applies when nothing is recorded. **B** = blocking: needs a real answer or action. Record answers in the last column.

| ID | Question | ⭐ Default | B | Answer |
| --- | --- | --- | --- | --- |
| PARA-1 | What exactly fails in Paramount+, and since when? | (answer) | B | |
| PARA-2 | May Paramount+ data be cleared or the app reinstalled? | Only after other tests fail | B for that step | |
| RESUME-1 | Which Jellyfin user does the TV sync as? | The owner's own account | B | The owner's own account (2026-12-25) |
| RESUME-2 | Partly watched video: ask or auto-resume? | Ask | | Ask (built and accepted 2026-12-25) |
| RESUME-3 | Server Continue watching row now? | No | | |
| RESUME-4 | Sync music play state? | No | | |
| SEARCH-1 | Create and enter the TMDB token | (action) | B | |
| SEARCH-3 | Availability region | US | | |
| SEARCH-4 | Rent or buy results | Last, labelled | | |
| KEYS-1 | Find and pair the keyboard | (action) | B | |
| KEYS-2 | Shortcuts over other apps | Build, leave off | | |
| KEYS-3 | Default keys | F1–F4, Ctrl+Alt+G, Ctrl+arrows | | |
| BACKUP-1 | Backup location | TV app folder, copied to PC | | |
| BACKUP-2 | Include watch history | No | | |
| BACKUP-3 | Automatic backups | Manual, plus one before restore | | |
| PROV-1 | Play shows in each app when asked | (action) | B | |
| PROV-4 | YouTube or YouTube TV shelf | YouTube | | |
| MUSIC-2 | Approve each album after its review | none | B | |
| MUSIC-3 | Run Scan All Libraries | (action) | | |

Merge approval: tasks 3 and 4 change how a key is handled, so the owner approves those merges.
