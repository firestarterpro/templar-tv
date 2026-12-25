# 2026-12-25 Jellyfin: ask "Resume" or "Start over"

Last updated: 2026-12-25 15:29 CST

Status: built and unit tested together with the Sports tab branch, installed on the Streamer, and **accepted by the
owner in real use (2026-12-25)**: the question appears from the library and from search, opening and pressing Back
at once keeps the position, and the user name shown is the owner's. Sleep and wake are not checked yet.

- Unit tests: 204 run, 0 failed. 22 are new here (`ResumeQuestionTest`, `SaveGateTest`, `SearchResumeTest`).
- Release build: succeeded. APK SHA-256 `9cb64fb597e04b1c122d68ee968328c23f96292dc364b6275897afd0e19b26cf`.
- Lint: fails with 79 errors, all in four files neither branch changed (74 in `ChannelsRepository.kt`, the rest
  in `SystemRepository.kt`, `MediaSessionObserver.kt` and the manifest). This change adds one warning: the
  "Checking where you left off" text is written in the code, like the app's other text.

## The fault

The player took an optional start position that defaulted to 0, and neither caller (library grid, search) passed
one. A half-watched video started at zero, and leaving the player saved that near-zero position over the server's.
Found by reading the code; not yet seen on a device.

## What changed

- **The player asks.** `JellyfinPlayerActivity` looks up the saved position on the server when a video is opened,
  then asks "Resume" (focused) or "Start over". Back closes it. `play()` no longer takes a start position, so a
  caller can't leave it out. The library grid isn't reloaded after playback, so its own positions can be
  outdated; asking the server each time covers that too.
- **Search** hands over no runtime or position. The same lookup (`JellyfinClient.savedStates`) fills in both, so
  "watched" works for videos opened from search.
- **No answer from the server** is its own case (`StartStep.Unknown`): "Try again" or "Start from the beginning".
- **Open and straight back saves nothing** (`SaveGate`): a position is saved only after it moved 10 seconds from
  where the video opened, or the video was finished. This also covers waking from sleep and the next episode in
  a queue. The local watch history follows the same rule.
- **Files that can't seek** (added after the first install, **not built or tested yet**): "Resume" plays them from
  0:00, so the old spot is kept until playback has passed it, also across sleep, and the TV says so. Seen on the
  Streamer with a recorded game, where the player had no length and could not skip. The cause of that one is fixed
  separately on the build branch: the player now looks further into a `.ts` file for its first time mark.
- **Going back to an earlier episode** in the queue uses where it was left, not the older position.
- **Who is syncing** is shown under the My Movies and My Shows titles, in the question, and in Server settings.

Music is unchanged. With the "Jellyfin resume and watched sync" switch off there is no lookup and no question. No
database change.

## Open

- **RESUME-1 is answered:** the owner's own account, which is the one the TV picked.
- Not checked: sleep and wake, the next episode in a queue, and a recorded game.

## Remaining steps

1. The owner's yes to push and merge.
2. Check sleep and wake, the next episode, and a recorded game on the TV.

**Rollback:** reinstall the saved APK over the new one (`install -r`). Never uninstall: that erases the local
database and the Jellyfin address and key.
