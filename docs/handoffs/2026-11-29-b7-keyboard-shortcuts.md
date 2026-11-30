# 2026-11-29 Task 5: B7 keyboard shortcuts

For: Cline (no prior knowledge of this project assumed). Status: not started. Storage exists; there is no screen and no key handling.

## Goal

A handheld keyboard with touchpad (or any Bluetooth or USB keyboard) drives Templar TV: editable shortcuts, a shortcut list, type-to-search, and optionally shortcuts over other apps.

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
& { $cli='C:\Templar Archives\Storage Index\storage-index\local\repo_intelligence.py'; $o = & { python $cli status; python $cli scan --project proj-templar-tv; python $cli analyze --project proj-templar-tv; python $cli search --project proj-templar-tv --query 'shortcut bindings keyboard accessibility key' } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

**Task 0, part 2: branch.** The local folder may be on another branch and holds an untracked `music-declutter/` folder. Leave that folder alone (no `git clean`, never commit it):

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; git fetch origin; git checkout -b cline/b7-keyboard-shortcuts origin/main; git status --short }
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
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $pkg='com.firestarterpro.templartv'; $root='C:\Templar Archives\Robotics Facility'; $apk="$root\Templar TV\app\build\outputs\apk\release\app-release.apk"; $back="$root\Templar-TV-combine\rollback\templar-before-b7-keyboard-shortcuts.apk"; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; $remote = "$(& $adb -s $dev shell pm path $pkg | Select-Object -First 1)" -replace '^package:',''; & $adb -s $dev pull $remote.Trim() $back; if (-not (Test-Path -LiteralPath $back)) { 'ABORT: no rollback copy, nothing installed'; return }; (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash; & $adb -s $dev install -r $apk; "ROLLBACK: adb -s <device> install -r `"$back`"" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Always pass `-s <device>`: another Android device may be connected.
- **Never uninstall** to fix an install error. Uninstalling erases the local database and the saved Jellyfin address and key. The APK is signed with this PC's debug key, so build on this PC.
- If you changed the Room schema, the old APK cannot open the new database. Say so in the result note.
- After installing, ask the owner to confirm the Google Home icon works and long-press Home still opens Google's panel.

**C. Deliver.** Push, open a PR to `main`, and merge it yourself once the checks pass (the owner's rule), **unless it changes how secrets or keys are handled, or deletes data**: then ask first. Add `docs/handoffs/<date>-b7-keyboard-shortcuts-result.md` with: what changed, test and lint results, APK SHA-256, rollback, and what was not verified on the TV. Never report a check or device test you did not see.

**Owner decisions.** Recorded answers are in `docs/handoffs/README-cline.md`. An item marked **OWNER DECISION** with no recorded answer uses the ⭐ default; say so in the result note. An item marked **BLOCKING** needs a real answer before the task that uses it.

## Current state (`main`, checked 2026-11-29)

- `KT/data/shortcuts/ShortcutBinding.kt`: table `shortcut_bindings`; `ShortcutScope { IN_APP, GLOBAL }`; `ShortcutAction { OPEN_APP, OPEN_SHELF, OPEN_FAVOURITES, VOICE_SEARCH, QUICK_MENU, GOOGLE_HOME_PANEL, GOOGLE_TV_HOME, PLAY_PAUSE, BACK_TO_TEMPLAR, TOGGLE_FEATURE }`; `object Chords` (`canonical`, `isAllowed`, `RESERVED`).
- `KT/data/shortcuts/ShortcutRepository.kt`: `observe`, `bind`, `setEnabled`, `unbind`. Nothing in the UI calls it.
- Flags `keyboard_shortcuts` (on), `global_shortcuts` (off).
- `VISTA/ui/VistaRoot.kt` `onPreviewKeyEvent`: Menu, Settings, and F2 when `quick_menu` is on. `VISTA/QuickSettingsActivity.kt` closes on F2.
- `VISTA/service/VistaAccessibilityService.kt`: asks for key events only while `settings_key_capture` is on; never logs keys.
- Design: `docs/plans/2026-11-25-big-box-design-review.md` section 5.

## Part A: inside Templar (ship this even if Part B is skipped)

### 1. Reserve Esc
Add `"ESCAPE"` to `Chords.RESERVED`. Add a test in `TEST/data/PureLogicTest.kt`.

### 2. Key to chord
New `KT/shortcuts/KeyChord.kt`: `fun chordFor(keyCode: Int, ctrl: Boolean, alt: Boolean, shift: Boolean, meta: Boolean): String?`. Key name = `KeyEvent.keyCodeToString(keyCode).removePrefix("KEYCODE_")`; return null when the key is itself a modifier; build with `Chords.canonical`. Test with Robolectric (`F4`, `CTRL+ALT+G`, modifier alone).

### 3. New actions
Append `SHORTCUT_SHEET, MOVE_TILE_BACK, MOVE_TILE_FORWARD` to `ShortcutAction`. Room stores enum names as text, so no migration, but an **older APK cannot read the new names**: say so under rollback in the result note.

### 4. Defaults
`ShortcutRepository.seedDefaults(profileId)`: for each default, insert only if `dao.find(profile, chord, IN_APP)` returns null (a removed binding keeps its row, so it is never revived). Defaults: F1 shortcut sheet, F2 quick menu, F3 voice search, F4 open favourites, CTRL+ALT+G Google Home panel, CTRL+DPAD_LEFT move tile back, CTRL+DPAD_RIGHT move tile forward. Call it where `profiles.ensureDefault()` is called in `BigBoxViewModel`. Tests in `TEST/data/TemplarDataTest.kt`.

### 5. Resolve rule
`KT/shortcuts/ShortcutResolver.kt`, pure: `fun resolve(chord: String, scope: ShortcutScope, bindings: List<ShortcutBinding>, textFieldFocused: Boolean): ShortcutBinding?`. Only enabled bindings of that scope. If a text field has focus, ignore chords without CTRL, ALT or META that are not F1–F12. Test each case.

### 6. Actions
`KT/shortcuts/ShortcutExecutor.kt`:

| Action | Do |
| --- | --- |
| OPEN_APP | `packageManager.getLeanbackLaunchIntentForPackage(arg)` |
| OPEN_SHELF, OPEN_FAVOURITES | add a "focus row" request to `KT/home/HomeActions.kt` and handle it in `BigBoxHome` |
| QUICK_MENU | `QuickMenuController.openOrLegacy(context)` |
| GOOGLE_HOME_PANEL | `GoogleHomeHandoff.openGoogleHome(context)`, else toast "Hold the Home button on your remote to open the Google Home panel." |
| GOOGLE_TV_HOME | move the existing function near line 400–425 of `KT/ui/quickmenu/QuickMenuPanel.kt` (uses `HomeGuard.allowGoogleLauncherFor`) into a shared file and call it from both places |
| PLAY_PAUSE | `AudioManager.dispatchMediaKeyEvent` with `KEYCODE_MEDIA_PLAY_PAUSE` down then up |
| BACK_TO_TEMPLAR | start `MainActivity` with `FLAG_ACTIVITY_NEW_TASK` |
| TOGGLE_FEATURE | flip the `Flag` whose `key` equals `arg`; refuse `google_home_handoff` |
| VOICE_SEARCH | try to open Google's own voice search with a system intent; test on the TV. If nothing resolves, toast "Use the Assistant button". Never record audio. |
| MOVE_TILE_BACK / FORWARD | one step of the existing move mode (`BigBoxViewModel.startMove`, `stepMove`, then drop) |
| SHORTCUT_SHEET | open the list from task 9 |

### 7. Hook
In `VistaRoot.kt`, at the start of `onPreviewKeyEvent` (after the sound effects), when `keyboard_shortcuts` is on: resolve the chord and, if bound, execute and return `true`. Otherwise fall through to today's code. A bound F2 therefore wins; with the flag off today's F2 handling is unchanged. Never consume Home.

### 8. Editor screen
New `ShortcutsActivity` (declare in the manifest, `exported="false"`): list bindings; "Add" records the next key press; pick an action; if the chord is taken show "Already used for X. Replace?"; reserved keys show why they cannot be used; remove uses `unbind`; "Restore defaults". Add an entry next to the Features entry in `VISTA/ui/quicksettings/QuickSettingsPanel.kt` and `KT/ui/quickmenu/QuickMenuPanel.kt`.

### 9. Shortcut sheet
A read-only overlay listing enabled bindings; Back closes it.

### 10. Type to search
Flag `TYPE_TO_SEARCH("type_to_search", true, "Type to search", "Typing a letter on a Templar screen opens search.")`. In `HomeScreen.kt`, a printable letter or `/` with no text field focused opens search with that text (add an `initialQuery` parameter to the search screen or screens).

## Part B: over other apps (flag stays off by default, KEYS-2)

### 11. Service
`VistaAccessibilityService.applyKeyFilter()`: wanted = `settings_key_capture` **or** `global_shortcuts`. In `onKeyEvent`, after the existing cases and only when `global_shortcuts` is on: resolve with scope `GLOBAL` (keep bindings in memory from `observe`); on ACTION_DOWN of a bound chord execute and consume both down and up; return `false` for everything else. **Log nothing about keys.**

### 12. Tests and notes
Test the resolver for the global scope. Do the **Finishing** section.

### 13. Turning the service on (only if the owner wants Part B tested)
Appends to the existing list instead of replacing it, and prints the old value for undo:

```powershell
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $svc='com.firestarterpro.templartv/com.firestarterpro.templartv.service.VistaAccessibilityService'; $cur="$(& $adb -s $dev shell settings get secure enabled_accessibility_services)".Trim(); if ($cur -notlike "*$svc*") { $new = if (-not $cur -or $cur -eq 'null') { $svc } else { "${cur}:$svc" }; & $adb -s $dev shell settings put secure enabled_accessibility_services $new; & $adb -s $dev shell settings put secure accessibility_enabled 1 }; $o="Previous value (restore with settings put secure enabled_accessibility_services): $cur"; $o; $o | Set-Clipboard }
```

Then the owner holds volume up for three seconds with the physical remote (one community report says a key-filtering service can stop volume repeating; adb-sent keys cannot test it). If it stops repeating, turn `global_shortcuts` off and report.

## Definition of done

- With a keyboard: defaults work, edits survive a restart, typing in text fields and other apps is unaffected, Home and long-press Home behave as before.
- `keyboard_shortcuts` off: today's behaviour. `global_shortcuts` off: no extra key events requested.

## Owner decisions

- **KEYS-1 OWNER ACTION (BLOCKING for TV testing):** find and pair the keyboard (Bluetooth recommended).
- **KEYS-2 OWNER DECISION:** over-other-apps shortcuts. ⭐ a: build, leave off until the volume test passes. b: skip Part B.
- **KEYS-3 OWNER DECISION:** default keys. ⭐ a: task 4's list. b: the owner's own.
