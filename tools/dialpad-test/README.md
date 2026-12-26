# Dialpad Test

The TV's "pair accessory" screen does not list the Logitech MX Dialpad (seen 2026-12-26; it announces itself as a generic
input device). This small app pairs with it directly and shows what its dial, roller and buttons send. Only the Dialpad's
own input is logged (`adb logcat -s DIALPADTEST`). It is separate from Templar TV.

- Build: `build.ps1` (JDK 17 and the Android SDK, no Gradle)
- Remove: `adb uninstall tv.templar.dialpadtest`
