# Toshiba menu log

Use the paired Toshiba target only. See [configuration and recorder](../../tools/antenna-replay/README.md). The key numbers below describe one observed layout. Inspect focus at every step. Input order changes when a cable is attached.

| Step | Remote action and Android key | Expected result |
|---|---|---|
| 1 | Observe before using Home | Note the active input. The test began on HDMI 1. Home can end existing rewind. |
| 2 | Home (3), wait for launcher | Find Home in the navigation bar. |
| 3 | Left (21) one press at a time | Inputs gains focus. Three presses from Home in this session. |
| 4 | Down (20), then Right (22) as needed | Inspect the outlined tile. After adding a cable, one Right highlighted HDMI 2. A second Right highlighted Antenna. |
| 5 | Stop on Antenna | Compare with the image below. Do not press Select manually. |
| 6 | Start the recorder | It sends Select (23) once. Confirm increasing bytes in status.json. No navigation while saving. |
| 7 | When recording has ended, repeat steps 2–4 and choose the original input | Confirm the label before pressing Select. Check the active session again. |

![Antenna tile outlined in the Inputs row](menus/01-antenna.png)

For a specific channel from Live TV use Guide (172), wait for rows and move with Up (19) or Down (20). Highlight the current program on a different station. Let the recorder press Select. Reopening an already tuned channel may miss the startup window. Leaving the channel clears rewind.

## Evidence procedure

From tools/antenna-replay run python menu_log.py observe. For an approved single navigation step use python menu_log.py left --allow-navigation. Other supported actions are home, up, down, right and back. The script checks the device serial, then writes a timestamped PNG and a JSONL record with SHA-256 under the local home directory in Antenna-Replay-Evidence. It cannot approve dialogs or press Select. It does not detect active recordings. Never navigate during one.

Full captures stay private. This session has explicit approval for the reviewed menu crops only. Exclude promotions, watch history, accounts, addresses, device identifiers, personal dashboards and broadcast frames. The first screenshot was retained from the actual preflight. Earlier intermediate screens were overwritten and are described from observation. The Android capture can show black behind overlays even during normal playback. Verify media using the recording itself.

## Live TV settings check

From Home, move right to the gear. On this layout, Down twice and Right twice highlighted Live TV. Verify the outline before pressing Select.

![Live TV selected under settings](menus/02-settings.png)

Wait for the menu. The first item is Channel Scan. Do **not** select it. Scroll down to Sync Sources, the last entry. No buffer size, path or duration setting was visible. The channel counts are redacted here. No settings were changed.

![Live TV options](menus/03-live.png)

Return Home and highlight Inputs. Down selected HDMI 1 on this set. Two Right presses then selected Antenna for the new test. Connector numbering on the server does not identify the input number on the TV.

![Observed HDMI and Antenna order](menus/04-inputs.png)
