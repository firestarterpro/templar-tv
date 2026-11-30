# 2026-11-29 Task 2: Jellyfin resume and watched sync

For: Cline (no prior knowledge of this project assumed). Status: not started.

## Goal

Playing a movie or episode from Jellyfin inside Templar TV resumes where it was left, sends progress back to the server and marks it watched, so the TV and every other Jellyfin client agree.

## How to work through this file

1. Do the numbered tasks **in order, one at a time**. Finish a task before opening the next.
2. Read each file named in a task **before** editing it. If a file does not match what this handoff says, stop and tell the owner.
3. Do only what the task says. No refactors, renames, upgrades or extra features.
4. Anything marked **unverified** must be checked first (the task says how). Never invent an API field, command or package name.
5. Commit locally after each task (`git commit -am "..."`, plus `git add` for new files). **Push once**, at the end.
6. Do not build or test between tasks. The owner's rule is one check run when the work is complete.
7. If you are blocked, or a step needs the owner, ask one short question and wait.

## Ground rules

**Project.** Templar TV is a custom Android TV / Google TV launcher (a fork of "Vista") used daily on a Google TV Streamer. It sits beside Google's launcher and never replaces or disables it.

- Repo: `firestarterpro/templar-tv` (**public**). Local folder: `C:\Templar Archives\Robotics Facility\Templar TV`. Base branch: `origin/main`.
- Read first: `TEMPLAR_TV_RULES.md` (repo), then `C:\Templar Archives\Cybernetics Core\stacks-attacks\AGENTS.md`. They win over this file.
- Product intent: `docs/plans/2026-11-25-templar-tv-canonical-plan.md` ("Latest decisions" at the top win). In-app voice and star-button capture are **dropped**. Do not rebuild them.

**Task 0, part 1: repo index** (required before reading project files; registry id `proj-templar-tv`):

```powershell
& { $cli='C:\Templar Archives\Storage Index\storage-index\local\repo_intelligence.py'; $o = & { python $cli status; python $cli scan --project proj-templar-tv; python $cli analyze --project proj-templar-tv; python $cli search --project proj-templar-tv --query 'Jellyfin player resume watched sync' } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

**Task 0, part 2: branch.** The local folder may be on another branch and holds an untracked `music-declutter/` folder. Leave that folder alone (no `git clean`, never commit it):

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; git fetch origin; git checkout -b cline/jellyfin-resume-sync origin/main; git status --short }
```

**Stack.** Kotlin 2.0.21, Jetpack Compose for TV (`tv-material` 1.0.0), Room 2.6.1 with KSP, media3 1.4.1, AGP 8.2.0, Gradle 8.7, JDK 17, `minSdk` 28, `compileSdk`/`targetSdk` 34. App id `com.firestarterpro.templartv`. Versions live in `gradle/libs.versions.toml`.

**Paths in this file.** `KT/` means `app/src/main/java/com/firestarterpro/templartv/`. `VISTA/` means `app/src/main/java/dev/drewett/vista/`. `TEST/` means `app/src/test/java/com/firestarterpro/templartv/`.

**Layout trap.** Files under `VISTA/` declare packages `com.firestarterpro.templartv.*`. Copy the `package` line of a neighbouring file. `README.md` still describes parts of upstream Vista, so trust the code.

**Rules for every change.**
- **One feature flag per feature**, added to `enum class Flag` in `KT/FeatureFlags.kt` (it appears in the Features screen automatically). Flag off must bring back today's behaviour and delete nothing. Shape: `NAME("key", true, "Label", "One sentence."),`
- **Database** (`KT/data/TemplarDatabase.kt`, version 2): any schema change needs a version bump, a migration, a migration test and the exported JSON in `app/schemas/`. No destructive migration. The app never hard-deletes user content ("remove" sets `removed_at`).
- **No secrets in git**: no keys, passwords, tokens, server or LAN addresses, private watch history, screenshots, databases or signing keys. Tests use invented titles.
- **No DRM bypass, no protected-video capture, no credential or token extraction, no automated logins.**
- **Google stays reachable**: never disable or uninstall Google's launcher or services; never consume Home, long-press Home or the Assistant key. The Google Home icon in the top bar and the quick-menu footer stay.
- **GitHub workflows stay manual only** (`workflow_dispatch`). Do not add push or PR triggers and do not dispatch a run.
- Delete files only to the Recycle Bin.

## Finishing (after the last task)

**A. Checks, once.** Unit tests, lint and a release build (compiling is the type check). The PC's default `JAVA_HOME` is JDK 25, which makes Gradle fail with the bare error `25.0.5`, so JDK 17 is set here:

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; $env:JAVA_HOME='C:\Program Files\Microsoft\jdk-17.0.21.102-hotspot'; .\gradlew.bat --stop; $o = .\gradlew.bat :app:testDebugUnitTest :app:lintDebug :app:assembleRelease --continue --console=plain 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

The last recorded baseline is 161 passing unit tests (more if an earlier handoff has merged). No lint result is recorded for this repo, so lint may report old issues: fix the ones your change introduced and list the rest in your result note. Re-run only what failed.

**B. One build, one install.** Only after the checks pass. This saves the installed APK for rollback first, then installs over it:

```powershell
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $pkg='com.firestarterpro.templartv'; $root='C:\Templar Archives\Robotics Facility'; $apk="$root\Templar TV\app\build\outputs\apk\release\app-release.apk"; $back="$root\Templar-TV-combine\rollback\templar-before-jellyfin-resume-sync.apk"; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; $remote = "$(& $adb -s $dev shell pm path $pkg | Select-Object -First 1)" -replace '^package:',''; & $adb -s $dev pull $remote.Trim() $back; if (-not (Test-Path -LiteralPath $back)) { 'ABORT: no rollback copy, nothing installed'; return }; (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash; & $adb -s $dev install -r $apk; "ROLLBACK: adb -s <device> install -r `"$back`"" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Always pass `-s <device>`: another Android device may be connected.
- **Never uninstall** to fix an install error. Uninstalling erases the local database and the saved Jellyfin address and key. The APK is signed with this PC's debug key, so build on this PC.
- If you changed the Room schema, the old APK cannot open the new database. Say so in the result note.
- After installing, ask the owner to confirm the Google Home icon works and long-press Home still opens Google's panel.

**C. Deliver.** Push, open a PR to `main`, and merge it yourself once the checks pass (the owner's rule), **unless it changes how secrets or keys are handled, or deletes data**: then ask first. Add `docs/handoffs/<date>-jellyfin-resume-sync-result.md` with: what changed, test and lint results, APK SHA-256, rollback, and what was not verified on the TV. Never report a check or device test you did not see.

**Owner decisions.** Recorded answers are in `docs/handoffs/README-cline.md`. An item marked **OWNER DECISION** with no recorded answer uses the ⭐ default; say so in the result note. An item marked **BLOCKING** needs a real answer before the task that uses it.

## Current state (`main`, checked 2026-11-29)

| File | What it does today |
| --- | --- |
| `KT/jellyfin/JellyfinClient.kt` | Read-only. `JellyfinConfig` keeps `url`, `key` (API key) and `userId` in preferences `templar_jellyfin`. `pickUser` takes the saved user, else the first administrator, else the first enabled user. `data class JellyfinItem(id, title, subtitle, imageUrl, type, isFolder)`. Only a private `get(url, key)`; no POST. |
| `KT/jellyfin/JellyfinPlayerActivity.kt` | ExoPlayer, direct stream. Intent extras are URL and title arrays plus start index. **No item ids.** Releases the player in `onStop`. |
| `KT/jellyfin/PlayerResume.kt` | Same position, paused, after the TV sleeps. **Keep this behaviour.** |
| `VISTA/ui/content/JellyfinScreen.kt` | Poster grid. `PosterTile` has no progress or watched mark. OK on a non-folder calls `JellyfinPlayerActivity.play(context, config, items, item)`. |
| `KT/data/watchhistory/WatchHistoryRepository.kt` | `record(PlaybackObservation)`; `EvidenceSource.JELLYFIN_EVENT`. Never called for Jellyfin. |
| `TEST/jellyfin/JellyfinLogicTest.kt` | 10 tests. |

## Tasks

### 1. Probe the server API (do this before writing code)

The endpoints below are **unverified**. Templar signs in with an API key, which belongs to no user, so the session calls may be accepted and save nothing. This script finds out. The owner runs it and types the key at the prompt. It changes one test movie's progress and then restores it.

```powershell
& { $base=(Read-Host 'Jellyfin address (http://server:8096)').TrimEnd('/'); $sec=Read-Host 'API key' -AsSecureString; $key=[Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)); $h=@{ Authorization="MediaBrowser Client=`"Templar probe`", Device=`"PC`", DeviceId=`"templar-probe`", Version=`"0.1`", Token=`"$key`"" }; $log=New-Object System.Collections.Generic.List[string]; function Add-Note($t){ $log.Add($t); Write-Host $t }; function Invoke-Jf($m,$path,$body){ try { $p=@{Uri="$base$path";Method=$m;Headers=$h;ContentType='application/json'}; if($body){$p.Body=($body|ConvertTo-Json -Depth 6)}; $r=Invoke-RestMethod @p; Add-Note "OK   $m $($path -replace '\?.*','')"; $r } catch { Add-Note "FAIL $m $($path -replace '\?.*','') : $($_.Exception.Message)" } }; $info=Invoke-Jf GET '/System/Info/Public'; Add-Note "server version $($info.Version)"; $users=@(Invoke-Jf GET '/Users'); $users=@($users | ForEach-Object { $_ }); for($i=0;$i -lt $users.Count;$i++){ Write-Host "$i  $($users[$i].Name)" }; $u=$users[[int](Read-Host 'User number')].Id; $term=Read-Host 'Name of a movie that is fine to test with'; $item=(Invoke-Jf GET "/Users/$u/Items?Recursive=true&IncludeItemTypes=Movie&SearchTerm=$([uri]::EscapeDataString($term))").Items | Select-Object -First 1; if(-not $item){ Add-Note 'No movie found'; return }; function Get-State($label){ $d=(Invoke-Jf GET "/Users/$u/Items/$($item.Id)").UserData; Add-Note "$label : ticks=$($d.PlaybackPositionTicks) played=$($d.Played)"; $d }; $before=Get-State 'before'; $s=@{ItemId=$item.Id;PositionTicks=[long]6000000000;PlaySessionId=[guid]::NewGuid().ToString('N');PlayMethod='DirectPlay';CanSeek=$true;IsPaused=$false}; Invoke-Jf POST '/Sessions/Playing' $s | Out-Null; Invoke-Jf POST '/Sessions/Playing/Progress' $s | Out-Null; Invoke-Jf POST '/Sessions/Playing/Stopped' $s | Out-Null; Get-State 'after session calls' | Out-Null; Invoke-Jf POST "/UserItems/$($item.Id)/UserData?userId=$u" @{PlaybackPositionTicks=[long]3000000000} | Out-Null; Get-State 'after direct write' | Out-Null; Invoke-Jf POST "/UserItems/$($item.Id)/UserData?userId=$u" @{PlaybackPositionTicks=[long]$before.PlaybackPositionTicks;Played=[bool]$before.Played} | Out-Null; Get-State 'restored' | Out-Null; $log -join "`r`n" | Set-Clipboard }
```

Read the output and also open `<server address>/api-docs/swagger/index.html`. Decide:
- **Method S** if "after session calls" shows ticks = 6000000000 for that user.
- **Method D** (direct write) otherwise, if "after direct write" shows ticks = 3000000000.
- If neither works, stop and report.

Write the chosen method and exact paths into the result note. If "restored" differs from "before", tell the owner to fix that movie in the Jellyfin web page.

### 2. Add the flag

`KT/FeatureFlags.kt`, after `APP_MOVE_HIDE`:

```kotlin
JELLYFIN_SYNC("jellyfin_sync", true, "Jellyfin resume and watched sync", "Resume Jellyfin videos where you left off and send progress back to your server."),
```

### 3. Read user data

`KT/jellyfin/JellyfinClient.kt`:
- Add to `JellyfinItem`, with defaults so existing callers compile: `val positionMs: Long = 0, val runtimeMs: Long = 0, val played: Boolean = false`.
- In `toItem`: `runtimeMs = optLong("RunTimeTicks", 0) / 10_000`; from `optJSONObject("UserData")`: `positionMs = PlaybackPositionTicks / 10_000`, `played = Played`.
- Check the probe confirms the list query (`/Users/{uid}/Items`) returns `UserData`.

### 4. Pure rules

New file `KT/jellyfin/JellyfinSyncRules.kt`:

```kotlin
object JellyfinSyncRules {
    const val TICKS_PER_MS = 10_000L
    const val PROGRESS_EVERY_MS = 10_000L
    const val WATCHED_AT = 0.90

    fun msToTicks(ms: Long): Long = ms.coerceAtLeast(0) * TICKS_PER_MS
    fun isWatched(positionMs: Long, runtimeMs: Long): Boolean =
        runtimeMs > 0 && positionMs >= runtimeMs * WATCHED_AT
    /** Where to offer resuming from; 0 means start from the beginning. */
    fun resumeFrom(item: JellyfinItem): Long =
        if (item.played || item.positionMs <= 0 || isWatched(item.positionMs, item.runtimeMs)) 0 else item.positionMs
}
```

Only items with `type` `Movie`, `Episode` or `Video` are synced. Songs are not (unless RESUME-4 says otherwise).

### 5. Writing to the server

`KT/jellyfin/JellyfinClient.kt`: add a private `post(url, key, body: JSONObject)` next to `get`, with the same timeouts and headers plus `Content-Type: application/json` and `doOutput = true`. Add public `suspend fun` calls for the method chosen in task 1, each returning `Result<Unit>` on `Dispatchers.IO` and **never throwing**. Method S needs start, progress and stopped. Method D needs "save position" and "mark played" (check the played endpoint, candidate `POST /UserPlayedItems/{itemId}?userId=`).

### 6. Player

`KT/jellyfin/JellyfinPlayerActivity.kt`:
- New extras: item ids, types, runtimes and saved positions (arrays, same order as URLs), and the start position chosen in task 7.
- First start (`resumeAt == null`) seeks to the chosen start position. The existing wake-from-sleep path is unchanged.
- When the queue moves to another item, seek to that item's `resumeFrom` value once.
- When the flag is on, report: on playing start; every 10 s while playing; on pause; when the item changes (use `Player.Listener.onPositionDiscontinuity`, whose `oldPosition` gives the previous index and position); at `STATE_ENDED` (mark watched); and in `onStop` **before** `release()`.
- Run reports in a `CoroutineScope(SupervisorJob() + Dispatchers.IO)` held in the companion object, so the last report survives the activity closing. A failed report is ignored.

### 7. Resume question

`VISTA/ui/content/JellyfinScreen.kt`: when OK is pressed on a video whose `resumeFrom > 0` and the flag is on, show a two-button dialog, "Resume from m:ss" (focused) and "Start over" (RESUME-2). Back closes it. Otherwise play as today.

### 8. Grid marks and menu

Same file, flag on: a thin progress bar at the bottom of a poster when `resumeFrom > 0`; a check mark when `played`. Reload the current level when the screen resumes after the player. Add a hold-OK menu (the tv-material `Surface` has `onLongClick`) with "Play from start" and "Mark watched" / "Mark unwatched". Copy the key-release guard from `VISTA/ui/components/AppContextMenu.kt` so releasing OK does not click an item. **Do not change** the focus-holding code (`holder`, `holding`, `pending`).

### 9. Local watch history

At pause and stop for videos, call:

```kotlin
TemplarData.get(context).history.record(
    PlaybackObservation(
        profileId = TemplarData.get(context).profiles.activeProfileId.value,
        provider = ProviderIds.JELLYFIN, title = title, source = EvidenceSource.JELLYFIN_EVENT,
        observedAt = System.currentTimeMillis(), jellyfinItemRef = itemId, contentType = type,
        positionMs = positionMs, runtimeMs = runtimeMs,
        playbackState = state, // "paused" or "stopped"
    ),
)
```

It is already gated by the `watch_history` flag. On the TV, check whether Continue Watching shows the item and note what you see. Do not add new home rows (RESUME-3).

### 10. Tests

Add to `TEST/jellyfin/JellyfinLogicTest.kt`: tick conversion; `resumeFrom` for played, zero, 89% and 90%; `toItem` reading `UserData` and `RunTimeTicks`; `toItem` without `UserData`.

Then do the **Finishing** section.

## Definition of done

- Stop a movie partway on the TV: the Jellyfin web player offers the same position (within about 10 s).
- Stop it on the web, open it on the TV: it offers to resume there.
- Finish an episode on the TV: watched on both.
- Server unreachable: playback behaves as today; nothing crashes.
- `jellyfin_sync` off: no writes reach the server and no dialog appears.

## Owner decisions

- **RESUME-1 OWNER DECISION (BLOCKING for task 6):** which Jellyfin user the TV reads and writes. ⭐ a: the owner's own account (today's automatic pick is the first administrator; show that user's name in "Server settings"). b: add a user picker on the TV. c: a shared login (progress mixes).
- **RESUME-2 OWNER DECISION:** a partly watched video. ⭐ a: ask. b: resume without asking.
- **RESUME-3 OWNER DECISION:** a server "Continue watching / Next up" home row. ⭐ a: not now. b: add it.
- **RESUME-4 OWNER DECISION:** music play state. ⭐ a: no. b: yes.
