# 2026-12-26 Search screen takes the remote's focus

**Seen on the Streamer:** Search drew over the home screen but the highlight stayed behind it, and Back did not close it.

**Cause:** `UnifiedSearchScreen` never requested focus, did not keep it, and had no `BackHandler`. The older `SearchScreen` requested focus and handled Back.

**Fix:** focus starts in the search field and stays inside Search, Up and Down leave the field, Back closes Search, and closing hands focus to the top bar.

**Checked:** unit tests and release build pass. Lint reports errors, none in the two changed files. Installed on the Streamer 2026-12-26 5:27 PM Central and tried with remote key events: focus starts in the field, Up and Right reach the buttons, Back closes Search and focus returns to the top bar.
