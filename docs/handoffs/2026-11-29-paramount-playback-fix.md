# 2026-11-29 Task 1: find and fix why Paramount+ is not playing videos

For: Cline (no prior knowledge of this project assumed). Status: not started. **Diagnosis first. Change code only if the evidence shows Templar TV is the cause.**

## Goal

Paramount+ on the Google TV Streamer stopped playing videos (owner report, 2026-11-29; start date and error unknown). Find the cause with evidence and fix it.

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
& { $cli='C:\Templar Archives\Storage Index\storage-index\local\repo_intelligence.py'; $o = & { python $cli status; python $cli scan --project proj-templar-tv; python $cli analyze --project proj-templar-tv; python $cli search --project proj-templar-tv --query 'media session observer overlay provider launch Paramount' } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

**Task 0, part 2: branch.** The local folder may be on another branch and holds an untracked `music-declutter/` folder. Leave that folder alone (no `git clean`, never commit it):

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; git fetch origin; git checkout -b cline/paramount-playback-fix origin/main; git status --short }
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
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $pkg='com.firestarterpro.templartv'; $root='C:\Templar Archives\Robotics Facility'; $apk="$root\Templar TV\app\build\outputs\apk\release\app-release.apk"; $back="$root\Templar-TV-combine\rollback\templar-before-paramount-playback-fix.apk"; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; $remote = "$(& $adb -s $dev shell pm path $pkg | Select-Object -First 1)" -replace '^package:',''; & $adb -s $dev pull $remote.Trim() $back; if (-not (Test-Path -LiteralPath $back)) { 'ABORT: no rollback copy, nothing installed'; return }; (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash; & $adb -s $dev install -r $apk; "ROLLBACK: adb -s <device> install -r `"$back`"" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Always pass `-s <device>`: another Android device may be connected.
- **Never uninstall** to fix an install error. Uninstalling erases the local database and the saved Jellyfin address and key. The APK is signed with this PC's debug key, so build on this PC.
- If you changed the Room schema, the old APK cannot open the new database. Say so in the result note.
- After installing, ask the owner to confirm the Google Home icon works and long-press Home still opens Google's panel.

**C. Deliver.** Push, open a PR to `main`, and merge it yourself once the checks pass (the owner's rule), **unless it changes how secrets or keys are handled, or deletes data**: then ask first. Add `docs/handoffs/<date>-paramount-playback-fix-result.md` with: what changed, test and lint results, APK SHA-256, rollback, and what was not verified on the TV. Never report a check or device test you did not see.

**Owner decisions.** Recorded answers are in `docs/handoffs/README-cline.md`. An item marked **OWNER DECISION** with no recorded answer uses the ⭐ default; say so in the result note. An item marked **BLOCKING** needs a real answer before the task that uses it.

**For this task:** run Task 0 part 1 (repo index) before reading any project file. Task 0 part 2 (branch) and the Finishing section apply **only if** task 5 ends in a code change. Otherwise skip the branch, build and install, and just write the result note.

## What is known

- Package on the Streamer: `com.cbs.ott` (seen 2026-11-25).
- Templar TV only *reads* Paramount+ playback (`KT/observation/MediaSessionObserver.kt`), launches it (`VISTA/data/apps/AppRepository.kt`, `KT/observation/ShelfLauncher.kt`), and can draw notification pop-ups over other apps (`VISTA/service/NotificationOverlay.kt`). Whether any of these is involved is **unverified**.
- The home network has a network-wide ad blocker (see the private runbooks in `C:\Templar Archives\Nydus Canal\runbooks\`). Ad blockers are a common cause of streaming playback failing. Whether the TV uses it is **unverified**. Treat it as one hypothesis, not the answer.

## Rules for this task

- Change **one thing at a time**, test, write down the result, then **put it back** before the next test.
- No modified APKs, no DRM or protection workarounds, no reading Paramount+ app data, no tokens.
- Logs can contain what the owner watches and signed web addresses. Keep captures in `%TEMP%`, never commit or paste them whole. Remove everything after `?` in any URL you quote.

## Tasks

### 1. Ask the owner (PARA-1, BLOCKING)

Ask in one message: What happens when you press play (error text or code, black screen, endless spinner, sound only, app closes)? Since about when? Every title or some, live TV or on demand? Does it fail when Paramount+ is opened from Google TV Home too? Does the same account play on a phone?

### 2. Collect device facts (read-only)

```powershell
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; '== app'; & $adb -s $dev shell "dumpsys package com.cbs.ott | grep -E 'versionName|versionCode|firstInstallTime|lastUpdateTime'"; '== system'; & $adb -s $dev shell "getprop ro.build.fingerprint; date; df -h /data"; '== dns'; & $adb -s $dev shell "settings get global private_dns_mode; settings get global private_dns_specifier; dumpsys connectivity | grep -i DnsAddresses"; '== templar'; & $adb -s $dev shell "cmd role get-role-holders android.app.role.HOME; settings get secure enabled_accessibility_services; settings get secure enabled_notification_listeners; appops get com.firestarterpro.templartv SYSTEM_ALERT_WINDOW" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

Save the output. The values under `== templar` are what you restore to.

### 3. Capture the failure

Run this, ask the owner to start a video when prompted, and wait for it to fail.

```powershell
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $f = Join-Path $env:TEMP 'paramount-logcat.txt'; & $adb -s $dev logcat -c; [void](Read-Host 'Play a Paramount+ video until it fails, then press Enter'); & $adb -s $dev logcat -d -v time | Set-Content -LiteralPath $f -Encoding UTF8; $o = Select-String -LiteralPath $f -Pattern 'com\.cbs\.ott|paramount|MediaDrm|WVCdm|HDCP|ExoPlayerImpl|UnknownHost|ERR_NAME|ECONNREFUSED|HTTP 4\d\d|HTTP 5\d\d' | Select-Object -Last 120 | ForEach-Object { $_.Line -replace '\?[^\s"]+','?<removed>' }; "Full log: $f"; $o; $o | Set-Clipboard }
```

Look for: host names that fail to resolve or connect (network or ad blocker), HTTP 401 or 403 (account or location), DRM or HDCP errors (device or HDMI), a crash stack (app bug).

### 4. Isolation tests, in this order

Stop as soon as one test makes video play. Replay the same title each time.

| # | Test | How | Restore |
| --- | --- | --- | --- |
| 4.1 | Open from Google TV Home instead of Templar | Owner uses the remote | none |
| 4.2 | Restart the Streamer | Owner, or `adb -s <device> reboot` after asking | none |
| 4.3 | Updates | Owner updates Paramount+ in Play Store and checks system updates | none |
| 4.4 | Network ad blocker | In the blocker's query log (owner, private runbook) look for blocked requests from the TV at the time of failure. If the TV uses it, owner turns filtering off for the TV for one test | Turn filtering back on |
| 4.5 | Templar pop-ups | `adb -s <device> shell appops set com.firestarterpro.templartv SYSTEM_ALERT_WINDOW ignore` | same command with `allow` (only if it was `allow` in task 2) |
| 4.6 | Templar playback observer | `adb -s <device> shell cmd notification disallow_listener com.firestarterpro.templartv/com.firestarterpro.templartv.service.VistaNotificationListenerService` | same command with `allow_listener` (only if it was listed in task 2) |
| 4.7 | Templar accessibility service (only if listed in task 2) | `adb -s <device> shell settings put secure accessibility_enabled 0` | same with the old value |
| 4.8 | Clear the app **cache** | Owner: Settings → Apps → Paramount+ → Clear cache | none |
| 4.9 | Clear app **data** or reinstall | **PARA-2 first** (signs the owner out) | Owner signs in |

### 5. Act on the evidence

| Evidence | Action |
| --- | --- |
| 4.4 fixes it | Find the blocked host in the query log. With the owner's yes, add an allow rule for that host only (owner does it in the blocker's admin page). Record it in `nydus-canal`. |
| 4.5, 4.6 or 4.7 fixes it | Templar is the cause. Repeat the test twice to be sure. Make the smallest fix behind a new flag (for example: no pop-ups, or no observation, while `com.cbs.ott` is in front). Add a unit test, then do the Finishing section. |
| 4.8 or 4.9 fixes it | App cache or login state. No code change. |
| Fails everywhere, on a current app and system | App or service fault. Give the owner the error code, app version and time, for Paramount+ support. No workaround. |

## Definition of done

- A Paramount+ video plays for at least five minutes, opened from Templar TV and from Google TV Home, **or** the cause is shown to be outside this setup and the owner has the details for support.
- The result note states the cause, the evidence and the change.
- Every test setting is restored except the fix itself.

## Owner decisions

- **PARA-1 OWNER ACTION (BLOCKING):** answer the questions in task 1 and play videos when asked.
- **PARA-2 OWNER DECISION (BLOCKING for 4.9):** clear data or reinstall Paramount+. ⭐ a: only after every other test failed, with your sign-in ready. b: never.
