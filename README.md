# Templar TV

## Choose your device

- [Google TV Streamer](docs/devices/google-tv-streamer.md) — Android launcher and playback
- [Toshiba Fire TV Edition](tools/antenna-replay/README.md) — experimental PC companion for antenna recording

## Launcher

A home-screen launcher for Android TV and Google TV, written in Kotlin with Jetpack Compose for TV.

Templar TV is a fork of [Vista](https://github.com/kierandrewett/vista) (MIT). The code and some class names still say Vista.

It replaces the stock launcher with a faster, ad-free home screen that adapts its theme to the
room and surfaces content from the apps already installed on the device. It was written for a
projector that is unreadable under the stock dark-only interface in daylight.

![Home](docs/screenshots/home.png)

## Overview

Templar TV is built around three goals:

- **Readability.** The theme follows the system day/night state — light during the day for projector
  use, dark at night.
- **Relevant content.** Continue Watching, per-app content rows, and a Movies/Shows library are read
  directly from the device's TV provider, with no recommendation feed and no advertising.
- **No accounts, no tracking.** Templar TV needs no account and sends no analytics. It talks to the
  network only to load poster art, to reach your own Jellyfin server on your home network, and, when
  you turn them on, to serve the LAN-only companion and Jellyfin key-setup pages.

Targets API 34 and runs on a 1 GB-RAM Google TV stick.

## Highlights

For the state of each feature, see [Features and status](#features-and-status).

- Tabbed navigation — Templar TV, My Movies, My Shows, My Music, My Sports — with a segmented selector and
  integrated search. The last four list the personal Jellyfin library and play it inside the app
  (the Jellyfin key is stored only on the TV).
- An immersive hero that follows focus, showing artwork, synopsis, season/episode, and remaining
  runtime.
- Continue Watching and per-provider content rows sourced from `TvContractCompat`, each launched
  through the publishing app's own deep link.
- A fixed focus indicator: the selection stays at a fixed position while the row scrolls beneath it,
  and follows the card once the row reaches its end.
- Recently launched apps, pinned favourites, and a full application grid that includes sideloaded
  apps the stock launcher omits.
- A quick-settings panel on the MENU button: theme control, system shortcuts, a MediaRouter
  audio-output selector, and live notifications.
- Notification overlays presented over foreground apps.

## Screenshots

| Home | Movies | Quick settings |
| --- | --- | --- |
| ![Home](docs/screenshots/home.png) | ![Movies](docs/screenshots/movies.png) | ![Quick settings](docs/screenshots/quick-settings.png) |

## Implementation notes

- **Content rows.** Reading another application's published channels and programs requires
  `android.permission.READ_TV_LISTINGS`. The permission is `dangerous` rather than signature-level,
  so it can be granted with `pm grant`. Templar TV queries `WatchNextPrograms` and `PreviewPrograms` and
  renders posters using each entry's `COLUMN_INTENT_URI`. The system-aggregated watch-next table
  requires `ACCESS_ALL_EPG_DATA` (signature/privileged) and is not used.
- **Recently used.** Google TV does not return `UsageStatsManager` data to third-party launchers, so
  "Jump back in" is derived from Templar TV's own launch history, persisted with DataStore.
- **Icons.** Application icons are loaded at `DENSITY_XXXHIGH` to stay sharp at large and circular
  sizes.

## Building

Requires JDK 17, the Android SDK (platform 34, build-tools 34.0.0) and `adb`.

```bash
git clone https://github.com/firestarterpro/templar-tv.git
cd templar-tv
echo "sdk.dir=$HOME/Android/Sdk" > local.properties   # or set ANDROID_HOME
./gradlew :app:assembleRelease
```

The release variant is non-debuggable and noticeably smoother than debug on low-memory hardware. It
is signed with the debug key so it installs without additional configuration. The APK is produced at
`app/build/outputs/apk/release/app-release.apk`. The **Build APK** GitHub Actions workflow is manual only.

## Installation

Enable Wireless debugging on the device, then:

```bash
adb connect <device-ip>:<port>
adb install -r app/build/outputs/apk/release/app-release.apk
```

Several capabilities depend on permissions a launcher cannot request at runtime. Grant them once
over adb:

```bash
PKG=com.firestarterpro.templartv
adb shell pm grant $PKG android.permission.READ_TV_LISTINGS                  # content rows
adb shell appops set $PKG SYSTEM_ALERT_WINDOW allow                          # notification overlays
adb shell cmd notification allow_listener $PKG/$PKG.service.VistaNotificationListenerService
adb shell cmd role add-role-holder android.app.role.HOME $PKG               # set as home screen
```

Pressing Home then opens Templar TV. To restore the previous launcher, reassign the `HOME` role.

## Architecture

A single Gradle module. The package is `com.firestarterpro.templartv`; some sources still sit in the old `app/src/main/java/dev/drewett/vista/` folder. Layout by package:

- `data/` — repositories over PackageManager/LauncherApps, the TV provider, usage and launch
  history, favourites, settings, and MediaRouter.
- `domain/` — immutable UI models.
- `ui/` — Compose for TV: the tab shell and immersive home, content grids, search, the
  quick-settings panel, and shared components.
- `service/` — the notification listener and over-app overlay.

## Limitations

- The aggregated system "Watch Next" row is privileged; Templar TV reconstructs it from per-app channels,
  so coverage depends on which apps publish them.
- Account avatars are not exposed to third-party applications, so none is shown.
- Audio-output switching relies on MediaRouter; only routes the system exposes are selectable.
- adb-granted permissions are per-device. Without them, the corresponding tiles fall back to opening
  system Settings.

## License

[MIT](LICENSE).

## Features and status

Checked against the source on 2026-12-23. Nothing was built or run that day. "Working" means the code is
complete and wired in; dated build or device evidence is in `docs/handoffs/`. Most features have a switch
under Settings → Features (`FeatureFlags.kt`).

| Feature | Status | Note |
|---|---|---|
| Big-box home with five views, shelves, row manager, favourite shows, move and hide apps | working | merged; reported installed 2026-11-29 |
| Classic home with TV-provider content rows, recently used, full app grid | working | wired |
| My Movies, My Shows, My Music from Jellyfin with in-app playback | working | merged; reported installed 2026-11-29 |
| Jellyfin tile opens your library tab, not the app (Settings > Features; hold OK > Open for the app) | new | tried on the TV 2026-12-26 |
| My Sports: recorded games from a Jellyfin library named Sports, newest first, no pictures so a frame can't show a score | new | written 2026-12-25; no device check yet |
| Recorded Shows tile in My Shows, from a Jellyfin library named Recorded Shows | new | written 2026-12-25; no device check yet |
| Jellyfin key entry from a phone or PC | working | wired; on by default |
| New player controls: adjustable skip and hold, gear menu, slow motion, A-B repeat, bookmarks | new | written 2026-12-25; no device check yet, see `docs/handoffs/2026-12-25-player-controls.md` |
| Instant replay: steps of 1, 5 and 15 s or 1 frame, replay in slow motion | new | tried on the TV 2026-12-26, see `docs/handoffs/2026-12-26-instant-replay.md` |
| Jellyfin resume and watched sync | working | asks Resume or Start over; built, unit tested and checked on the Streamer by the owner 2026-12-25, see `docs/handoffs/2026-12-25-jellyfin-resume-question.md` |
| Watch history, playback observation, recently played shelves | working | wired; see `docs/handoffs/2026-11-25-b3-recently-played.md` |
| Unified search, type to search, TMDB catalog search (needs a saved token) | working | wired; no device check recorded |
| Keyboard shortcuts; shortcuts over other apps (off by default) | working | wired; no device check recorded |
| Layout backup and merge-only restore | working | wired; no device check recorded |
| Quick-settings panel, notification overlays | working | wired |
| Quick menu, Home returns to Templar, Settings-key capture | working | experimental, off by default |
| Companion API for a paired tablet | working | off by default; see `docs/companion-api.md` |
| Google Home shortcut | working | wired |
| Provider modules (Peacock, Prime Video, YouTube, Paramount+) | partial | registered in `ProviderModules.kt`; no measured links yet and nothing calls them |
| Screen reading (OCR), focused-tile observation, low-confidence review queue | planned | switches exist, no implementation |
