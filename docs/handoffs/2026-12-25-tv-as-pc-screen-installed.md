# 2026-12-25 TV as an extra PC screen: working

Last updated: 2026-12-25 5:00 PM Central

Follows the plan in [2026-12-25-tv-as-pc-screen.md](2026-12-25-tv-as-pc-screen.md). The owner chose the TV as an extra wireless screen.

## State
| Part | Version | Source | State |
|---|---|---|---|
| Sunshine (PC) | 2026.914.233613 | LizardByte GitHub release, hash and signature checked | Installed, service runs and starts with Windows |
| Virtual Display Driver (PC) | 26.12.3.103 | VirtualDrivers GitHub release, hash checked, signed by SignPath Foundation | Installed, screen switched off until the TV connects |
| Moonlight (Google TV Streamer) | 12.2 | Google Play | Paired, set to 1080p |

winget only had the driver's 25.7.23 build. A black-screen fault reported with Sunshine (driver issue 531) was fixed after that build, so the GitHub release was used.

## Settings
- Sunshine: `output_name` = the virtual screen, `dd_configuration_option = ensure_active`, `dd_config_revert_on_disconnect = enabled`, HDR changes off, UPnP off, gamepads off, web page answers on the PC only.
- Firewall: the installer's open rule was replaced by two rules, `Sunshine home TCP` and `Sunshine home UDP`: only from the Streamer's address, on Wi-Fi, on any network type (owner decision: the Wi-Fi stays Public). The web page port is not in them. If the router gives the Streamer a new address, both rules need it: `Set-NetFirewallRule -DisplayName 'Sunshine home TCP' -RemoteAddress <address>`, and the same for UDP.
- HOME app and other TV settings: unchanged.

## Checked
- The three real screens stayed on during the install. Sunshine found the Intel encoder (H.264, HEVC, AV1) and its web page answers on the PC. From the Streamer, Sunshine answers and the web page port is blocked.
- Monitor Dock kept its screen numbers. It gained one unused entry for a position that existed for a few seconds.

## Went wrong
- Adding the driver reset the layout: the upright screen on the USB adapter turned sideways and moved to the right. It was back a few minutes later, probably set by hand. Correct layout: main landscape, then the USB screen upright (90 degrees), then the other upright screen (270 degrees). The TV connecting could cause this again, so compare the layout before and after the first connection.
- Sunshine crashed once while the install script was stopping its service. It has run since.
- No restore point: System Restore is off on this PC.

## First connection
- Moonlight asked for 720p by default. The virtual screen starts at 1080p, so Sunshine could not set the mode, undid the change and sent a copy of the main screen. Moonlight is now set to 1080p. Keep it at 1080p, 1440p or 4K.
- With the TV on, Windows shuffled the USB-adapter screen again. The right four-screen layout (TV on the far right) was set once while connected, and Windows kept it through one disconnect and reconnect.
- On disconnect the three real screens went back to their normal layout.

## Monitor Dock faults found (dock code not changed)
1. When the screen layout is changed, the dock's bars can end up minimized. The dock moves its bars but never restores them. Seen after the first connection and again after the layout was set, not on the disconnect and reconnect that followed. What minimizes them is not proven. They were restored by hand.
2. The TV's bar is plain grey after a reconnect: it shrinks to 2 pixels wide while the TV is gone and its contents do not grow back.

## Still open
1. Windows reported that the driver wants a restart. Not done yet, and the layout is not checked after one.
2. Moonlight did not find the PC by itself, so it was added by address. If the PC's address changes, add it again. Reserving both addresses in the router would avoid this.
3. The two dock faults need a code change in monitor-dock, on the owner's OK.
4. Delay and sound are for the owner to judge.
## Undo
In an administrator Windows PowerShell:

    winget uninstall --id LizardByte.Sunshine
    Get-NetFirewallRule -DisplayName 'Sunshine home*' | Remove-NetFirewallRule
    pnputil /remove-device "ROOT\DISPLAY\0000"
    pnputil /delete-driver oem86.inf /uninstall

First check that both names still belong to Virtual Display Driver: `pnputil /enum-devices /class Display /drivers`. Then recycle `C:\VirtualDisplayDriver` and `C:\ProgramData\TvScreenDriver`, and uninstall Moonlight on the Streamer.

- **Before a graphics driver update:** run the two `pnputil` lines, update, then install the virtual driver again.
- **If the screens stay black:** start Windows in Safe Mode, open Device Manager > Display adapters, uninstall Virtual Display Driver, restart.
