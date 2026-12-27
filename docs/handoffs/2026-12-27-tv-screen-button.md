# 2026-12-27 One dock button for the TV screen

Last updated: 2026-12-27 12:49 PM Central

Owner request: Sunshine should not run all the time, and one Monitor Dock button should start both Sunshine and Moonlight. Setup it builds on: [2026-12-25-tv-as-pc-screen-installed.md](2026-12-25-tv-as-pc-screen-installed.md).

## What it does
- The small **TV button** by the dock's clock: the first click turns the TV screen on, the next click turns it off. Small messages in the corner say what is happening.
- On: finds the Streamer over wireless adb, starts Sunshine, wakes the Streamer and opens Moonlight's Desktop stream through its own shortcut entry (`ShortcutTrampoline`).
- Off: closes Moonlight, stops Sunshine and puts the screens back if any moved.
- If the TV leaves by itself (Back on the remote, TV off), Sunshine stops about a minute later. The same happens when a start fails.
- It also puts the Toshiba on HDMI 1, waking it if needed, with the remote's own HDMI 1 button, and checks that it worked. If the Toshiba can't be reached the stream still starts and a message says to switch by hand. The connection to it is closed right after, because it takes one at a time.
- While the antenna recorder runs on the home server, a press shows "TV busy" and starts nothing. If the server doesn't answer, that counts as not recording.
- Status for the dock's icon is in `status.json` next to the program: off, starting, connected, stopping or error with the reason. It follows Sunshine's own connects and disconnects, so a TV that leaves by itself shows as off within seconds.
- The Streamer's port is looked up on every click. If it can't be reached, a message says so and Sunshine is not started.

## Parts
| Part | Where |
|---|---|
| Source | `tools/tv-screen/` |
| Installed app, its log | `C:\Templar Archives\Robotics Facility\TV Screen\` (`tv-screen.log`). `tv.txt` there holds the Toshiba's address, which is not in this repository |
| Dock button | `tvScreen` in `dock.json`. Copy from before: `dock.before-tv-button.json` in the same folder. Drawing: monitor-dock `handoffs/2026-12-27-tv-screen-light.md` |
| Sunshine service | Start type changed from automatic to on demand. The owner's account may start and stop this one service, so there is no admin prompt per click |

Build and install (close a running TV Screen first):

    dotnet publish tools/tv-screen/TvScreen.csproj -c Release -o "C:\Templar Archives\Robotics Facility\TV Screen"

## Worth knowing
- With only the laptop's own screen, Windows can keep the virtual screen on as a copy of the laptop's. The button switches that copy off before it starts, otherwise the TV would show the copy instead of an extra screen.
- Whether the TV is connected is read from Sunshine's log, because of that copy.

## Checked
- 12:25 PM, laptop on its own screen: the first press had the TV on as a separate 1080p screen in 22 seconds. The second press closed Moonlight, stopped Sunshine and left only the laptop screen, in 15 seconds. No admin prompt. The copy of the laptop's screen was there before the test and was cleared.
- 12:39 PM, the owner's first press: connected, then the Streamer went to its Home screen 20 seconds later while a recorder test was switching the Toshiba. Sunshine stopped by itself a minute after, as designed.
- 12:47 PM: with the Toshiba on its own Home screen, one press had it on HDMI 1 in 5 seconds and connected in 29.
- Not checked: "TV busy" during a real recording, a Toshiba that is asleep or can't be reached, the same with the desk monitors attached, and the message when the Streamer can't be reached.

## Undo
1. Clear `tvScreen` in `dock.json`, or put `dock.before-tv-button.json` back.
2. In an administrator Windows PowerShell:

        sc.exe config SunshineService start= auto
        sc.exe sdset SunshineService 'D:(A;;CCLCSWRPWPDTLOCRRC;;;SY)(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;BA)(A;;CCLCSWLOCRRC;;;IU)(A;;CCLCSWLOCRRC;;;SU)'
        Start-Service SunshineService

3. Recycle the installed folder.
