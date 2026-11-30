# 2026-11-29 Task 6: B8 layout backup and restore

For: Cline (no prior knowledge of this project assumed). Status: not started. It depends on nothing, so it can be done earlier.

## Goal

The owner can export their Templar TV setup to a local file and restore it, without ever including secrets.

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
& { $cli='C:\Templar Archives\Storage Index\storage-index\local\repo_intelligence.py'; $o = & { python $cli status; python $cli scan --project proj-templar-tv; python $cli analyze --project proj-templar-tv; python $cli search --project proj-templar-tv --query 'layout backup export preferences database' } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

**Task 0, part 2: branch.** The local folder may be on another branch and holds an untracked `music-declutter/` folder. Leave that folder alone (no `git clean`, never commit it):

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; git fetch origin; git checkout -b cline/b8-layout-backup origin/main; git status --short }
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
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $pkg='com.firestarterpro.templartv'; $root='C:\Templar Archives\Robotics Facility'; $apk="$root\Templar TV\app\build\outputs\apk\release\app-release.apk"; $back="$root\Templar-TV-combine\rollback\templar-before-b8-layout-backup.apk"; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; $remote = "$(& $adb -s $dev shell pm path $pkg | Select-Object -First 1)" -replace '^package:',''; & $adb -s $dev pull $remote.Trim() $back; if (-not (Test-Path -LiteralPath $back)) { 'ABORT: no rollback copy, nothing installed'; return }; (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash; & $adb -s $dev install -r $apk; "ROLLBACK: adb -s <device> install -r `"$back`"" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Always pass `-s <device>`: another Android device may be connected.
- **Never uninstall** to fix an install error. Uninstalling erases the local database and the saved Jellyfin address and key. The APK is signed with this PC's debug key, so build on this PC.
- If you changed the Room schema, the old APK cannot open the new database. Say so in the result note.
- After installing, ask the owner to confirm the Google Home icon works and long-press Home still opens Google's panel.

**C. Deliver.** Push, open a PR to `main`, and merge it yourself once the checks pass (the owner's rule), **unless it changes how secrets or keys are handled, or deletes data**: then ask first. Add `docs/handoffs/<date>-b8-layout-backup-result.md` with: what changed, test and lint results, APK SHA-256, rollback, and what was not verified on the TV. Never report a check or device test you did not see.

**Owner decisions.** Recorded answers are in `docs/handoffs/README-cline.md`. An item marked **OWNER DECISION** with no recorded answer uses the ⭐ default; say so in the result note. An item marked **BLOCKING** needs a real answer before the task that uses it.

## What goes in the file

| Store | Holds | Include |
| --- | --- | --- |
| Room `profiles`, `profile_settings` | Profiles; home view, column count, shelf length, quick-menu layout | Yes |
| Room `shelf_entries`, `favourite_shows`, `row_layout`, `shortcut_bindings` | Including removed rows | Yes |
| Room `watch_history`, `watch_evidence`, `match_candidates` | Private viewing history | No (BACKUP-2) |
| Prefs `templar_feature_flags` | Flag overrides | Yes |
| Prefs `templar_app_layout` (`order`, `hidden`), `templar_profiles` (`active_profile_id`) | Apps row; active profile | Yes |
| DataStore `favourites` (key `packages`), `settings` (key `theme_mode`) | Pinned apps; theme | Yes |
| DataStore `launch_history`, prefs `templar_provider_launches`, `templar_migrations` | Rebuilt or internal | No |
| Prefs `templar_jellyfin`, `templar_tmdb`, `templar_companion` | Server address, keys, pairing hashes | **Never** |

The file is built from this allow-list. Anything not listed is left out.

## Tasks

### 1. Flag
`LAYOUT_BACKUP("layout_backup", true, "Backup and restore", "Save your layout, shelves, favourites and shortcuts to a file on the TV."),`

### 2. Model and codec
`KT/backup/BackupModel.kt` and `BackupCodec.kt` (use `org.json`). Top level: `formatVersion = 1`, `appVersion`, `createdAt`, then one section per store. Write every column of each Room entity (read the entity classes under `KT/data/`). Do not use `KT/data/sync/SyncStore.kt` as the format: it drops fields such as playback progress. Decoding: unknown fields ignored; `formatVersion > 1` rejected with a message; any malformed required field fails the whole file.

### 3. Reading
`KT/backup/BackupStore.kt`:
- Profiles: add a read-only `@Query("SELECT * FROM profiles") suspend fun all(): List<ProfileEntity>` to `ProfileDao` (the existing query hides archived ones).
- Per profile: `profileSettingDao().all(id)`, `shelfDao().changedSince(id, 0)`, `favouriteShowDao().changedSince(id, 0)`, `rowLayoutDao().changedSince(id, 0)`, `shortcutDao().changedSince(id, 0)`.
- Flags: only flags with a stored override. Apps row: `AppLayoutStore`. Favourite apps and theme: `VISTA/data/favourites/FavouritesRepository.kt` and `VISTA/data/system/SettingsRepository.kt`.

### 4. Restore (merge, never delete)
- Decode and validate the whole file first. Nothing is written if it fails.
- Then export the current state automatically (task 5 naming, suffix `-before-restore`).
- One `db.withTransaction`: profiles first (other tables reference them). Match shelf rows by `syncId`, else by `(profileId, provider, dedupeKey)`; favourites by `syncId`, else `(profileId, dedupeKey)`; rows by `(profileId, rowId)`; shortcuts by `syncId`, else `(profileId, chord, scope)`. Update the matched row **keeping its local `id`**; otherwise insert with `id = 0`.
- Set `watchHistoryId = null` on restored shelf entries (history is not in the file, and the column is a foreign key).
- Rows that exist only on the TV stay.
- After the transaction: preferences and DataStore values. Add the small setters you need (for example `AppLayoutStore.setHidden`, `FavouritesRepository.setAll`).

### 5. Files
Folder `context.getExternalFilesDir("backups")`. Name `templar-backup-yyyyMMdd-HHmmss.json`. Never overwrite. No new permission. This folder is erased if the app is uninstalled, so copying to the PC matters.

### 6. Screen
New `BackupActivity` (manifest, `exported="false"`): "Export now", a list of backup files, "Restore" with a confirm step, a one-line result. Entry next to the Features entry in `VISTA/ui/quicksettings/QuickSettingsPanel.kt` and `KT/ui/quickmenu/QuickMenuPanel.kt`, hidden when the flag is off.

### 7. Tests
`TEST/backup/BackupTest.kt`, set up like `TEST/data/TemplarDataTest.kt` (Robolectric, in-memory Room): round trip; removed rows stay removed; restore onto a changed layout; damaged file changes nothing; newer `formatVersion` rejected; after putting a fake token into each excluded preference file, the output does not contain it.

Then do the **Finishing** section.

### 8. Copy a real backup to the PC
After the owner presses "Export now" (the adb access to this folder is **unverified**; report if it is refused):

```powershell
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $dest='C:\Templar Archives\Robotics Facility\Templar-TV-backups'; New-Item -ItemType Directory -Force -Path $dest | Out-Null; $o = & $adb -s $dev pull /sdcard/Android/data/com.firestarterpro.templartv/files/backups $dest 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

To put one back: `adb -s <device> push <file> /sdcard/Android/data/com.firestarterpro.templartv/files/backups/`. Never commit a backup.

Optional, ask the owner first: Android's own backup currently includes `templar_companion.xml` (only the Jellyfin file is excluded). Excluding it changes secret handling.

## Definition of done

- Export, change the layout, restore: layout, shelves, favourites, shortcuts, view and flags come back.
- The file contains no key, address or pairing hash. One copy is on the PC.
- Flag off hides the entries.

## Owner decisions

- **BACKUP-1 OWNER DECISION:** location. ⭐ a: app folder plus copy to the PC. b: also a download and upload page on the home network.
- **BACKUP-2 OWNER DECISION:** include watch history. ⭐ a: no. b: opt-in switch.
- **BACKUP-3 OWNER DECISION:** automatic backups. ⭐ a: manual plus one before each restore. b: also weekly.
