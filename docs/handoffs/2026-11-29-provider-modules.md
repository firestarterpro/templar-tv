# 2026-11-29 Task 7: provider modules (Peacock, Prime Video, YouTube, then Paramount+)

For: Cline (no prior knowledge of this project assumed). Status: not started.

## Goal

Each service gets a module stating, from **measurements on the owner's TV**, what it can really do: launch, report what is playing, open a title, open its own search. Home, shelves and search use only what was measured.

**Owner decision (2026-11-29):** the services are Paramount+, Prime Video, Peacock and YouTube. Paramount+ is fixed first (`2026-11-29-paramount-playback-fix.md`). Max, Netflix and Hulu are **not** part of this work: keep their existing code and rows untouched.

**Four separate stages, one PR, one build and one install each:** Stage 1 Peacock (includes the shared framework), Stage 2 Prime Video, Stage 3 YouTube, Stage 4 Paramount+ (only after its playback fix). Use the branch slug with the stage added, for example `cline/provider-modules-peacock`.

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
& { $cli='C:\Templar Archives\Storage Index\storage-index\local\repo_intelligence.py'; $o = & { python $cli status; python $cli scan --project proj-templar-tv; python $cli analyze --project proj-templar-tv; python $cli search --project proj-templar-tv --query 'provider contract media session deep link' } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

**Task 0, part 2: branch.** The local folder may be on another branch and holds an untracked `music-declutter/` folder. Leave that folder alone (no `git clean`, never commit it):

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; git fetch origin; git checkout -b cline/provider-modules origin/main; git status --short }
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
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $pkg='com.firestarterpro.templartv'; $root='C:\Templar Archives\Robotics Facility'; $apk="$root\Templar TV\app\build\outputs\apk\release\app-release.apk"; $back="$root\Templar-TV-combine\rollback\templar-before-provider-modules.apk"; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; $remote = "$(& $adb -s $dev shell pm path $pkg | Select-Object -First 1)" -replace '^package:',''; & $adb -s $dev pull $remote.Trim() $back; if (-not (Test-Path -LiteralPath $back)) { 'ABORT: no rollback copy, nothing installed'; return }; (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash; & $adb -s $dev install -r $apk; "ROLLBACK: adb -s <device> install -r `"$back`"" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Always pass `-s <device>`: another Android device may be connected.
- **Never uninstall** to fix an install error. Uninstalling erases the local database and the saved Jellyfin address and key. The APK is signed with this PC's debug key, so build on this PC.
- If you changed the Room schema, the old APK cannot open the new database. Say so in the result note.
- After installing, ask the owner to confirm the Google Home icon works and long-press Home still opens Google's panel.

**C. Deliver.** Push, open a PR to `main`, and merge it yourself once the checks pass (the owner's rule), **unless it changes how secrets or keys are handled, or deletes data**: then ask first. Add `docs/handoffs/<date>-provider-modules-result.md` with: what changed, test and lint results, APK SHA-256, rollback, and what was not verified on the TV. Never report a check or device test you did not see.

**Owner decisions.** Recorded answers are in `docs/handoffs/README-cline.md`. An item marked **OWNER DECISION** with no recorded answer uses the ⭐ default; say so in the result note. An item marked **BLOCKING** needs a real answer before the task that uses it.

## Current state (`main`, checked 2026-11-29)

- `KT/provider/ProviderContract.kt`: has `data class Capabilities(...)`. The interface is implemented nowhere.
- Two package lists: `KT/observation/ProviderCatalog.kt` (`entries`, `providerFor`, `packagesFor`, `displayName`; used by the observer) and `KT/home/ProviderCatalog.kt` (`label`, `packages`, `providerFor` with app-label fallback).
- `KT/observation/MediaMetadataParser.kt` (generic parser; unsure readings go to review), `PlaybackTracker.kt`, `MediaSessionObserver.kt`, `ShelfLauncher.kt`.
- `KT/data/Ids.kt`: provider ids, no YouTube. `KT/data/layout/RowLayout.kt` `DefaultRows.forProfile` seeds one shelf row per provider.

| Provider | Package | Seen on the Streamer 2026-11-25 |
| --- | --- | --- |
| Peacock | `com.peacocktv.peacockandroid` | Yes. Idle session with empty metadata and a stale position. |
| Prime Video | `com.amazon.avod.thirdpartyclient` | Yes. No session while idle. |
| YouTube | `com.google.android.youtube.tv` (**expected, unverified**) | YouTube TV was noted; plain YouTube was not recorded. |
| Paramount+ | `com.cbs.ott` | Yes. No session while idle. |

Title, season and episode fields **during playback were never measured** (`docs/handoffs/2026-11-25-b3-recently-played.md`).

## Limits

Only public Android surfaces: media sessions, published TV rows, declared intents, public web links. No DRM bypass, screen capture, app data, tokens, automated logins or private provider APIs.

## Stage 1 only: the framework

### F1. Module type
New `KT/provider/ProviderModules.kt`:

```kotlin
data class ProviderModule(
    val id: String,
    val label: String,
    val packages: List<String>,
    val flag: Flag,
    val capabilities: ProviderContract.Capabilities,
    val titleLink: (providerContentId: String) -> String? = { null },
    val searchIntent: (query: String) -> android.content.Intent? = { null },
)
object ProviderModules { val all: List<ProviderModule>; fun forPackage(pkg: String): ProviderModule? }
```

### F2. One source for packages
Both `ProviderCatalog` objects keep their public functions but take the packages of providers that have a module from `ProviderModules`. Existing tests must still pass unchanged.

### F3. Flag per module
`PROVIDER_MODULE_PEACOCK("provider_module_peacock", true, "Peacock module", "Use measured Peacock links and title reading."),` and the same pattern in later stages. Off means: no module links or parser rules, generic behaviour as today.

## Every stage

### S1. Preflight on the TV (read-only)
Set `$pkg` to the provider's package.

```powershell
& { $pkg=Read-Host 'Package name'; $adb='C:\Android\Sdk\platform-tools\adb.exe'; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; & $adb -s $dev shell "pm list packages | grep -iE 'peacock|amazon|youtube|cbs'"; & $adb -s $dev shell "dumpsys package $pkg | grep -E 'versionName'"; & $adb -s $dev shell "dumpsys package $pkg | grep -A25 'Activity Resolver Table' | head -60"; & $adb -s $dev shell settings get secure enabled_notification_listeners } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

If Templar's listener is not in the last line, ask the owner, then run `adb -s <device> shell cmd notification allow_listener com.firestarterpro.templartv/com.firestarterpro.templartv.service.VistaNotificationListenerService`. Never overwrite the listener list.

### S2. Measure playback (PROV-1, owner plays)
Owner turns on Features → "Log playing metadata (debug)". Then:

```powershell
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $f=Join-Path $env:TEMP 'templar-observer.txt'; & $adb -s $dev logcat -c; [void](Read-Host 'Play an episode for 2 minutes, pause, play, stop, then press Enter'); & $adb -s $dev logcat -d -s TemplarObserver | Set-Content -LiteralPath $f -Encoding UTF8; "Saved to $f"; Get-Content -LiteralPath $f }
```

Repeat with a movie. **Owner turns the debug flag off again.** The file shows what the owner watches: keep it in `%TEMP%`, out of git and out of the PR.

### S3. Check links
Take a public share link for any title. Test `adb -s <device> shell am start -a android.intent.action.VIEW -d "<url>" <package>`. If the intent filters from S1 declare a search action, test it too. Record for each: opens the title, opens only the app, or fails.

### S4. Check published rows
Note whether the provider's own rows appear on Templar's home with "Provider rows" on. An `adb shell content query` sees more than the app, so it does not count.

### S5. Implement
Add the module with only what S2–S4 proved; leave every other capability `false`. Adjust parsing only if the captured field layout needs it, with provider-specific rules in `MediaMetadataParser.kt` and tests in `TEST/observation/MediaMetadataParserTest.kt` using **invented** titles in the captured layout. Wire `titleLink` into `ShelfLauncher` for entries that have a `providerContentId` and no deep link.

### S6. Finish and confirm
Do the **Finishing** section. On the TV: play, stop, the tile appears on that shelf with the right title, and opening it does what the UI says. Put a capability table in the result note.

## Stage 3 extras (YouTube)

- Verify the package with S1. If both YouTube and YouTube TV are installed, use plain YouTube (PROV-4).
- `KT/data/Ids.kt`: `const val YOUTUBE = "youtube"` (may already exist from the search task) and append it to `PRIORITY`.
- Add it to both catalogs with the label "YouTube".
- `DefaultRows.forProfile`: add `row(shelfRowId(ProviderIds.YOUTUBE), RowKind.PROVIDER_SHELF, ProviderIds.YOUTUBE)` at the **end** of the list. Add a test in `TemplarDataTest` that an existing profile gains the row and keeps its own order. If the new row collides with an existing position, give it the next free position.
- Search the code for `ProviderIds.HULU` and add YouTube wherever every provider is listed.
- Do not touch the remote's YouTube button, voice, or ads. Videos have no season or episode: confirm the parser still produces a sensible tile, and that short items (under 90 s) are still ignored.

## Stage 4 extras (Paramount+)

Start only when the playback fix is closed. Read its result note first and do not undo that fix.

## Definition of done (each stage)

- Capability table from the TV, untested items marked untested.
- Playback shows correctly on the shelf, or the limitation is stated.
- Module flag off restores prior behaviour.

## Owner decisions

- **PROV-1 OWNER ACTION (BLOCKING per stage):** play a show and a movie in that app when asked.
- **PROV-4 OWNER DECISION:** which YouTube app gets the shelf. ⭐ a: YouTube. b: YouTube TV. c: both.
