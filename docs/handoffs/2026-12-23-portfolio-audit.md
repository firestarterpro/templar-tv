# Portfolio audit - 2026-12-23

**Changed**
- README ends with "Features and status", checked against the source. The older feature list is kept as "Highlights".
- The unused `gradle/gradle.properties` moved to `archive/`. No app code changed.

**Not run:** no build or unit tests (no Android SDK in the audit environment).

**Open**
- Provider modules are registered but nothing calls them. Wire them in or remove them.
- The switches for screen reading, focused-tile observation and the review queue have no implementation behind them.
