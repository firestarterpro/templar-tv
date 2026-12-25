# 2026-12-25 Using a TV as a screen for the PC

Last updated: 2026-12-25 4:40 PM Central

## Owner ask
Use a TV as a screen for the PC, over home WiFi.

## Recommendation (research only; nothing installed or changed)
Sunshine on the PC, Moonlight on the Google TV Streamer, plus Virtual Display Driver so the TV can be an extra screen and not only a mirror.

This is an agent recommendation, not yet an owner decision.

## Why
| Route | Extra screen | Cost | Notes |
|---|---|---|---|
| Sunshine + Moonlight + virtual display | Yes | Free | Built for low delay. Three installs. Picked. |
| Apollo + Moonlight | Yes, built in | Free | Fewer parts, but the original project looks inactive, and Sunshine has had serious security fixes lately. |
| Fire TV display mirroring (Win+K) | Yes | Free | No PC install. Works only on some Fire TV models and tends to lag. |
| Chrome "Cast desktop" | No, mirror only | Free | Simplest. Delay is noticeable. |
| HDMI cable | Yes | Cable | Most reliable if the TV is within reach. |

The delay and lag notes are general expectations, not measured here.

## Checked
- Sunshine latest stable seen: v2026.914.233613 (2026-09-15): https://github.com/LizardByte/Sunshine/releases
- Moonlight is on Google Play with TV listed: https://play.google.com/store/apps/details?id=com.limelight
- Virtual Display Driver is signed and supports Windows 10/11. It can conflict with graphics driver updates: uninstall it before them. https://github.com/VirtualDrivers/Virtual-Display-Driver
- Fire TV sticks running Vega OS do not support sideloading: https://www.aftvnews.com/these-are-the-fire-tvs-that-dont-support-sideloading-or-downloader-due-to-vega-os-replacing-fire-os/

## Not checked
- PC specs come from earlier project notes, not a fresh reading of the PC.
- Fire TV model.
- Real delay and picture quality on this network.

## Next steps (need the owner's yes)
1. Install the latest stable Sunshine on the PC, reachable from the home network only.
2. Install Virtual Display Driver.
3. Install Moonlight on the Streamer and pair it (a PIN shown on the TV is typed into Sunshine).
4. Judge it in normal use.

Rollback: uninstall all three. Nothing on the Streamer's home screen or HOME role changes.
