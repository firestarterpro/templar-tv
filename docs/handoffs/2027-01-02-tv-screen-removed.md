# 2027-01-02 TV as a PC screen: removed from the PC

Owner report: the Toshiba Fire TV is broken; remove and uninstall what it affects. The screenshot sent with it showed the virtual screen still active in Windows.

Replaces the installed state in [2026-12-25-tv-as-pc-screen-installed.md](2026-12-25-tv-as-pc-screen-installed.md) and [2026-12-27-tv-screen-button.md](2026-12-27-tv-screen-button.md). Both stay as the instructions for setting it up again.

## Removed from the PC
| Part | Version | How |
|---|---|---|
| Sunshine and its service | 2026.914.233613 | Uninstalled |
| Firewall rules `Sunshine home TCP` and `UDP` | | Deleted |
| Virtual Display Driver (`oem86.inf`) | 26.12.3.103 | Device and driver package removed |
| `C:\VirtualDisplayDriver`, `C:\ProgramData\TvScreenDriver` | | Recycle Bin |
| `C:\Templar Archives\Robotics Facility\TV Screen` | | Recycle Bin |
| TV button by the dock's clock | | `tvScreen` cleared in `dock.json`; copy from before: `dock.before-tv-removal-20270102.json` in the same folder |

Checked afterwards: the service, rules, driver and virtual screen are gone, and the laptop and USB screens kept their positions. The dock kept running; whether the button has left the screen was not looked at.

## Left alone
- `C:\Program Files\Sunshine\config`: settings, logs and pairing files the uninstaller leaves behind. Nothing uses them.
- Moonlight on the Google TV Streamer. It has no PC to connect to now.
- Source in `tools/tv-screen/` and the Monitor Dock code for the button.
- The Toshiba itself: it answers neither ping nor adb, so nothing on it could be listed or uninstalled.

## Open, owner decides
- **Game recording** (`game-night.service` on the home server) tunes and records through the Toshiba. It is still on and cannot work without that TV: both tries on the night of Jan 1 ended with "could not reach the TV", and its own search on Jan 2 at 9:00 AM Central did not find it.
- **Tablet and watch remotes** (templar-tablet) still offer the Fire TV.
