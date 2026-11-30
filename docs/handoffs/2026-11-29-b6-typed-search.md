# 2026-11-29 Task 4: B6 typed unified search

For: Cline (no prior knowledge of this project assumed). Status: not started. This is the largest task: if the owner prefers two builds, ship tasks 1–6 (local and Jellyfin) first, then 7–12 (TMDB).

## Goal

One typed search (on-screen or hardware keyboard) across installed apps, provider rows, recently played shelves, favourite shows, watch history, Jellyfin and the TMDB catalog. What the owner subscribes to ranks first. Each result says what OK will do. **No voice**: Google keeps the Assistant button.

**Owner decision (2026-11-29): the services are Paramount+, Prime Video, Peacock and YouTube.** Max, Netflix and Hulu are not subscriptions for ranking.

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
& { $cli='C:\Templar Archives\Storage Index\storage-index\local\repo_intelligence.py'; $o = & { python $cli status; python $cli scan --project proj-templar-tv; python $cli analyze --project proj-templar-tv; python $cli search --project proj-templar-tv --query 'search screen shelves favourites TMDB' } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

**Task 0, part 2: branch.** The local folder may be on another branch and holds an untracked `music-declutter/` folder. Leave that folder alone (no `git clean`, never commit it):

```powershell
& { Set-Location -LiteralPath 'C:\Templar Archives\Robotics Facility\Templar TV'; git fetch origin; git checkout -b cline/b6-typed-search origin/main; git status --short }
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
& { $adb='C:\Android\Sdk\platform-tools\adb.exe'; $pkg='com.firestarterpro.templartv'; $root='C:\Templar Archives\Robotics Facility'; $apk="$root\Templar TV\app\build\outputs\apk\release\app-release.apk"; $back="$root\Templar-TV-combine\rollback\templar-before-b6-typed-search.apk"; $dev = if ($env:TEMPLAR_STREAMER) { $env:TEMPLAR_STREAMER } else { Read-Host 'Streamer adb address (ip:port)' }; $o = & { & $adb connect $dev; $remote = "$(& $adb -s $dev shell pm path $pkg | Select-Object -First 1)" -replace '^package:',''; & $adb -s $dev pull $remote.Trim() $back; if (-not (Test-Path -LiteralPath $back)) { 'ABORT: no rollback copy, nothing installed'; return }; (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash; & $adb -s $dev install -r $apk; "ROLLBACK: adb -s <device> install -r `"$back`"" } 2>&1 | ForEach-Object { "$_" }; $o; $o | Set-Clipboard }
```

- Always pass `-s <device>`: another Android device may be connected.
- **Never uninstall** to fix an install error. Uninstalling erases the local database and the saved Jellyfin address and key. The APK is signed with this PC's debug key, so build on this PC.
- If you changed the Room schema, the old APK cannot open the new database. Say so in the result note.
- After installing, ask the owner to confirm the Google Home icon works and long-press Home still opens Google's panel.

**C. Deliver.** Push, open a PR to `main`, and merge it yourself once the checks pass (the owner's rule), **unless it changes how secrets or keys are handled, or deletes data**: then ask first. Add `docs/handoffs/<date>-b6-typed-search-result.md` with: what changed, test and lint results, APK SHA-256, rollback, and what was not verified on the TV. Never report a check or device test you did not see.

**Owner decisions.** Recorded answers are in `docs/handoffs/README-cline.md`. An item marked **OWNER DECISION** with no recorded answer uses the ⭐ default; say so in the result note. An item marked **BLOCKING** needs a real answer before the task that uses it.

## Current state (`main`, checked 2026-11-29)

- `VISTA/ui/content/SearchScreen.kt`: matches app names and loaded content cards only.
- `VISTA/ui/home/HomeScreen.kt`: `searchOpen` state; shows `SearchScreen(apps, content, onLaunchApp, onLaunchContent, onDismiss)`.
- "Add a show": dialog in `KT/home/HomeOverlays.kt`; `BigBoxViewModel.addShow(row, title)` stores only a title.
- Data: `TemplarData.get(context)` has `shelves`, `favourites`, `history`, `profiles.activeProfileId`. `FavouriteShowRepository.add(profileId, title, tmdbId, imdbId, tvdbId, preferredProvider, artworkRef, syncId)`. `ShelfRepository.addManual(profileId, provider, ShelfDraft(...))`.
- `KT/observation/ShelfLauncher.kt` opens shelf tiles. `KT/data/Ordering.kt` has `DedupeKey.normalize`.
- `KT/jellyfin/JellyfinSetupServer.kt`: LAN web page with a 6-digit code, port 8781.
- No TMDB code exists.

## Tasks

### 1. Flags

```kotlin
UNIFIED_SEARCH("unified_search", true, "Unified search", "Search apps, shelves, favourites, history and your server together."),
TMDB_CATALOG("tmdb_catalog", true, "TMDB catalog search", "Search The Movie Database once a key is saved. Search words are sent to TMDB."),
```

### 2. Model

New `KT/search/SearchModel.kt`:

```kotlin
enum class SearchSourceId { APP, PROVIDER_ROW, SHELF, FAVOURITE, HISTORY, JELLYFIN, TMDB }
enum class LinkKind { OPEN_TITLE, OPEN_APP, PLAY_IN_TEMPLAR, INFO_ONLY }
data class SearchResult(
    val title: String, val source: SearchSourceId, val link: LinkKind,
    val type: String = "", val year: Int = 0, val providerId: String = "", val artwork: String = "",
    val tmdbId: Long = 0, val rentOrBuy: Boolean = false, val ref: String = "",
)
interface SearchSource { suspend fun search(query: String): List<SearchResult> }
```

### 3. Ranking

New `KT/search/SearchRanker.kt`, pure: `fun rank(query: String, results: List<SearchResult>, subscribed: Set<String>): List<SearchResult>`.
Sort by, in order: `rentOrBuy` (false first); title match (exact, starts with, contains, other) using `DedupeKey.normalize`; tier (provider in `subscribed`, then Jellyfin, then everything else); title A–Z. After sorting, drop duplicates: same non-zero `tmdbId`, else same normalised title and type; keep the first.

### 4. Subscriptions

Add `ProviderIds.YOUTUBE = "youtube"` to `KT/data/Ids.kt` if it is not there yet. `subscribed` = per-profile setting key `subscriptions` (comma-separated ids) with default `paramount_plus,prime_video,peacock,youtube`; add key and default to `SettingKeys` in `KT/data/settings/ProfileSetting.kt`. No editor screen in this task.

### 5. Local sources

New `KT/search/LocalSources.kt`: apps, content cards (passed in from the home screen), `shelves.observeShelf(pid, provider, 100).first()` for each `ProviderIds`, `favourites.observe(pid).first()`, `history.observeRecent(pid, 200).first()`. Must work offline.

### 6. Jellyfin source

`KT/jellyfin/JellyfinClient.kt`: `suspend fun search(config, query): Result<List<JellyfinItem>>` using `GET /Users/{uid}/Items?SearchTerm=<encoded>&Recursive=true&IncludeItemTypes=Movie,Series,MusicAlbum&Limit=30` (**unverified**: check it on the server's Swagger page). Skip when not configured.

### 7. TMDB key storage

`KT/search/TmdbConfig.kt`: preferences file `templar_tmdb`, key `token` (the TMDB "API Read Access Token", sent as `Authorization: Bearer <token>` so it is never in a URL). Add to **both** XML files, beside the Jellyfin line:
`<exclude domain="sharedpref" path="templar_tmdb.xml" />` in `app/src/main/res/xml/backup_rules.xml` (once) and `data_extraction_rules.xml` (in `cloud-backup` and in `device-transfer`).

### 8. TMDB key entry

`KT/search/TmdbSetupServer.kt`: copy `JellyfinSetupServer` with a single "token" field and port 8782, same code, lockout and LAN-only checks. Start it only while the setup panel is on screen. Add a test like the existing server logic if one is practical.

### 9. TMDB client

`KT/search/TmdbClient.kt` (check paths and terms on developer.themoviedb.org first):
- `GET https://api.themoviedb.org/3/search/multi?query=<encoded>&include_adult=false`, keep `movie` and `tv`.
- For the first 10 results: `GET /3/{movie|tv}/{id}/watch/providers`, read `results.US` (`flatrate` = included, `rent`/`buy` = rent or buy).
- Pure mapper from TMDB provider name to Templar id: look up real names with `GET /3/watch/providers/tv?watch_region=US`. Channel add-ons such as "... Amazon Channel" do **not** count as the service. YouTube (rent or buy) counts as rent or buy.
- Posters: `https://image.tmdb.org/t/p/w342<poster_path>`.
- 300 ms typing delay, cancel stale requests, errors give an empty list plus a one-line note.
- Show the TMDB attribution and the JustWatch attribution their terms require.

### 10. Screen and opening

New `KT/search/UnifiedSearchScreen.kt` (start from `SearchScreen.kt`): one text field, then sections per source. D-pad Down must leave the field. Each result shows "Opens the title", "Opens <app>", "Plays here" or "Info only". Actions: app → `onLaunchApp`; provider row → `onLaunchContent`; shelf → `ShelfLauncher.launch`; Jellyfin movie → `JellyfinPlayerActivity.play(context, config, listOf(item), item)`; Jellyfin series or album → "Info only" with the hint "Open it from My Shows or My Music"; favourite, history, TMDB → open the preferred or included provider app if installed, else "Info only". Never label something "Opens the title" without a verified deep link (task 7's provider modules add those later).
In `HomeScreen.kt` show the new screen when `unified_search` is on, else the old one.

### 11. Add a show

In `HomeOverlays.kt`'s add dialog, show up to 5 TMDB matches under the text field (only with a key). Picking one stores title, `tmdbId` and artwork through `favourites.add(...)` or `shelves.addManual(...)`. Typing a free title and pressing OK still works.

### 12. Tests

`TEST/search/`: ranking order and de-duplication; subscription parsing; TMDB JSON parsing with invented titles; provider-name mapping including an add-on channel; flag gating.

Then do the **Finishing** section. **This adds a stored key, so ask the owner before merging.**

## Definition of done

- A typed title shows local, Jellyfin and (with a key) TMDB results, subscribed services first.
- Works with no key, no network, and each flag off.
- The key is in no log, URL, backup or commit.

## Owner decisions

- **SEARCH-1 OWNER ACTION (BLOCKING for testing TMDB):** create a free TMDB account, enter the Read Access Token on the TV only, save it in Spawning Pool. TMDB was approved 2026-11-25.
- **SEARCH-3 OWNER DECISION:** availability region. ⭐ a: US. b: other.
- **SEARCH-4 OWNER DECISION:** rent or buy results. ⭐ a: last, clearly labelled. b: hidden.
