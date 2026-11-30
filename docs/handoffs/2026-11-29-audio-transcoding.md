# 2026-11-29 Task 3: Jellyfin server transcoding so DTS and TrueHD are not silent

For: Cline (no prior knowledge of this project assumed). Status: not started. Do it **after** task 2 (`2026-11-29-jellyfin-resume-sync.md`) has merged: both edit the same files.

## Goal

A movie or episode whose only audio is DTS or TrueHD plays with sound inside Templar TV.

**Owner decision (2026-11-29): use Jellyfin server-side transcoding for DTS and TrueHD.** Do not bundle a software audio decoder. Only the audio is converted; video is stream-copied. Files that already have playable audio keep direct playing.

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
& { $cli='C:\Templar Archives\Storage Index\storage-index\local\repo_intelligence.py'; $o = & { python $cli status; python $cli scan --project proj-templar-tv; python $cli analyze --project proj-templar-tv; python $cli search --project proj-templar-tv --query 'Jellyfin player audio transcoding DTS TrueHD' } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

**Task 0, part 2: branch.** The local folder may be on another branch and holds an untracked `music-declutter/` folder. Leave that folder alone (no `git clean`, never commit it):

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; git fetch origin; git checkout -b cline/audio-transcoding origin/main; git status --short }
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
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $pkg='com.firestarterpro.templartv'; $root='C:\Templar Archives\Robotics Facility'; $apk="$root\Templar TV\app\build\outputs\apk\release\app-release.apk"; $back="$root\Templar-TV-combine\rollback\templar-before-audio-transcoding.apk"; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; $remote = "$(& $adb -s $dev shell pm path $pkg | Select-Object -First 1)" -replace '^package:',''; & $adb -s $dev pull $remote.Trim() $back; if (-not (Test-Path -LiteralPath $back)) { 'ABORT: no rollback copy, nothing installed'; return }; (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash; & $adb -s $dev install -r $apk; "ROLLBACK: adb -s <device> install -r `"$back`"" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Always pass `-s <device>`: another Android device may be connected.
- **Never uninstall** to fix an install error. Uninstalling erases the local database and the saved Jellyfin address and key. The APK is signed with this PC's debug key, so build on this PC.
- If you changed the Room schema, the old APK cannot open the new database. Say so in the result note.
- After installing, ask the owner to confirm the Google Home icon works and long-press Home still opens Google's panel.

**C. Deliver.** Push, open a PR to `main`, and merge it yourself once the checks pass (the owner's rule), **unless it changes how secrets or keys are handled, or deletes data**: then ask first. Add `docs/handoffs/<date>-audio-transcoding-result.md` with: what changed, test and lint results, APK SHA-256, rollback, and what was not verified on the TV. Never report a check or device test you did not see.

**Owner decisions.** Recorded answers are in `docs/handoffs/README-cline.md`. An item marked **OWNER DECISION** with no recorded answer uses the ⭐ default; say so in the result note. An item marked **BLOCKING** needs a real answer before the task that uses it.

## Current state (`main`, checked 2026-11-29)

- `KT/jellyfin/JellyfinClient.kt`: `streamUrl()` returns `/Videos/{id}/stream?static=true` (audio: `/Audio/{id}/stream?static=true`). `authHeader(key)` carries the API key; **the key must never be in a URL**. Device id in the header is `templar-tv`.
- `KT/jellyfin/JellyfinPlayerActivity.kt`: ExoPlayer, `DefaultMediaSourceFactory`, `DefaultHttpDataSource` with the header on every request. Builds the whole queue before starting.
- Dependencies: `media3-exoplayer`, `media3-ui` 1.4.1. No HLS module.
- Silent playback is **expected, not confirmed** (`docs/handoffs/2026-11-26-app-move-hide.md`).

## Tasks

### 1. Probe the server (before writing code)

The owner runs this and types the key. It lists nothing to git. It finds a test file, checks the user's transcoding permission and shows what `PlaybackInfo` returns. The request body is **unverified**; compare it with `<server address>/api-docs/swagger/index.html`.

```powershell
& { $base=(Read-Host 'Jellyfin address (http://server:8096)').TrimEnd('/'); $sec=Read-Host 'API key' -AsSecureString; $key=[Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)); $h=@{ Authorization="MediaBrowser Client=`"Templar probe`", Device=`"PC`", DeviceId=`"templar-probe`", Version=`"0.1`", Token=`"$key`"" }; $users=@(Invoke-RestMethod "$base/Users" -Headers $h | ForEach-Object { $_ }); for($i=0;$i -lt $users.Count;$i++){ Write-Host "$i  $($users[$i].Name)" }; $user=$users[[int](Read-Host 'User number')]; $u=$user.Id; $hits=@(); $start=0; do { $page=Invoke-RestMethod "$base/Users/$u/Items?Recursive=true&IncludeItemTypes=Movie,Episode&Fields=MediaStreams&StartIndex=$start&Limit=500" -Headers $h; foreach($it in $page.Items){ $a=@($it.MediaStreams | Where-Object Type -eq 'Audio'); if($a.Count -gt 0 -and @($a | Where-Object { $_.Codec -notin 'dts','truehd' }).Count -eq 0){ $hits+=$it } }; $start+=$page.Items.Count } while($page.Items.Count -eq 500); $o=@("transcode allowed: $($user.Policy.EnableAudioPlaybackTranscoding)", "items with only DTS/TrueHD audio: $($hits.Count)"); $hits | Select-Object -First 5 | ForEach-Object { Write-Host "test candidate: $($_.Name)" }; if($hits.Count){ $t=$hits[0]; $body=@{ UserId=$u; EnableDirectPlay=$false; EnableDirectStream=$false; EnableTranscoding=$true; AllowVideoStreamCopy=$true; AllowAudioStreamCopy=$false; MaxStreamingBitrate=200000000; DeviceProfile=@{ DirectPlayProfiles=@(); TranscodingProfiles=@(@{ Type='Video'; Container='ts'; Protocol='hls'; VideoCodec='h264,hevc'; AudioCodec='aac,ac3,eac3'; Context='Streaming'; MaxAudioChannels='6' }) } } | ConvertTo-Json -Depth 8; $r=Invoke-RestMethod "$base/Items/$($t.Id)/PlaybackInfo?userId=$u" -Method Post -Headers $h -ContentType 'application/json' -Body $body; $s=$r.MediaSources[0]; $o+="video codec: $(($s.MediaStreams | Where-Object Type -eq 'Video').Codec)"; $o+="TranscodingUrl: $($s.TranscodingUrl -replace '(?i)(api_?key)=[^&]+','$1=<removed>')"; $o+="PlaySessionId present: $([bool]$r.PlaySessionId)" }; $o; $o | Set-Clipboard }
```

Stop and tell the owner if: no matching items (nothing to fix), transcoding is not allowed for that user (owner changes it in the Jellyfin dashboard), or no `TranscodingUrl` comes back.

### 2. Add the flag

`KT/FeatureFlags.kt`:

```kotlin
JELLYFIN_TRANSCODE("jellyfin_transcode", true, "Convert DTS and TrueHD audio", "Ask your Jellyfin server to convert audio the TV cannot play."),
```

### 3. Add the HLS module

`gradle/libs.versions.toml`, under `[libraries]`:
`media3-exoplayer-hls = { group = "androidx.media3", name = "media3-exoplayer-hls", version.ref = "media3" }`
`app/build.gradle.kts`, beside the other media3 lines: `implementation(libs.media3.exoplayer.hls)`

### 4. Pure rules

New file `KT/jellyfin/AudioPlan.kt`:

```kotlin
object AudioPlan {
    private val HARD = setOf("dts", "truehd")
    /** True only when every audio track is DTS/TrueHD and the TV cannot pass any of them through. */
    fun needsTranscode(audioCodecs: List<String>, passthrough: Set<String>): Boolean =
        audioCodecs.isNotEmpty() && audioCodecs.map { it.lowercase() }.all { it in HARD && it !in passthrough }

    /** Removes api_key / ApiKey query parameters; the key travels in the header. */
    fun stripKey(url: String): String
}
```

`stripKey` must handle the parameter first, middle, last and alone, in any letter case.

### 5. TV capability

New function in the player package returning the passthrough set (`"dts"`, `"truehd"`) from media3 `AudioCapabilities` (encodings `C.ENCODING_DTS` and `C.ENCODING_DOLBY_TRUEHD`). Check the exact method names in the 1.4.1 library. If the query throws, return an empty set.

### 6. Ask the server

`KT/jellyfin/JellyfinClient.kt`:
- `suspend fun audioCodecs(config, itemId): Result<List<String>>` from `GET /Users/{uid}/Items/{itemId}` → `MediaStreams` with `Type == "Audio"`.
- `suspend fun transcodeUrl(config, itemId): Result<TranscodeTarget>` where `TranscodeTarget(url, playSessionId)`: POST the `PlaybackInfo` body proven in task 1, take `MediaSources[0].TranscodingUrl`, prefix the server address, apply `stripKey`.
- If the video codec is not `h264` or `hevc`, return a failure with the message "This file would need video conversion" (video transcoding is out of scope).

### 7. Player

`KT/jellyfin/JellyfinPlayerActivity.kt`, flag on, video items only: before `setMediaItems`, in a coroutine, work out for each queued item whether it needs transcoding and swap in its URL with `.setMimeType(MimeTypes.APPLICATION_M3U8)`. Show "Preparing audio…" while waiting. Any failure keeps the direct URL and shows a short toast with the reason. In the Jellyfin dashboard, confirm that queued items do not start their own conversion jobs; if they do, resolve each item only when it is about to play.

### 8. Header check and cleanup

- Confirm on the TV that playlist and segment requests succeed with the header only. If the server demands the key in the URL, **stop and ask the owner**. Never log full stream URLs.
- When playback stops or moves on from a transcoded item, call (candidate, check in Swagger) `DELETE /Videos/ActiveEncodings?deviceId=templar-tv&playSessionId=<id>`.
- Send that `PlaySessionId` and `PlayMethod=Transcode` with the progress reports from task 2.
- Resume position and the wake-from-sleep behaviour must still work.

### 9. Tests

New `TEST/jellyfin/AudioPlanTest.kt`: `needsTranscode` for DTS only, TrueHD only, DTS plus AC3 (false), empty (false), passthrough present (false), upper-case codec names; `stripKey` for each position.

Then do the **Finishing** section. **This change handles the API key on a new request path, so ask the owner before merging.**

## Definition of done

- The DTS or TrueHD test file plays with sound; seeking works; the Jellyfin dashboard shows video copied, audio converted.
- A normal file still direct plays.
- No conversion job remains after Back.
- The key appears in no URL and no log.
- Flag off restores today's behaviour.
