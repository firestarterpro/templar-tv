# Stat claims and replay labels for each new game (2026-12-27)

Asked for by the owner: collect the crew's stat claims from each new game, and label replays shown during play. Built and tested on copies of two real recordings. **Not switched on**: nothing on the server runs these yet.

## What there is

- `captions.py` reads the closed captions out of `Replay.ts` with Python alone.
- `stat_claims.py` picks out the stat claims and writes one list for all games, `<library>/claims/claims.csv` and `claims.db`.
- `replays.py` writes `marks/replays-N.json`. `segments.py` adds them as labels of kind `replay`, "Replay", inside quarters and overtimes.

## To switch it on in `game_night.py`

Both run once, after the recording has ended, on games only.

1. In `command()`: `replays=['replays.py', video]` and `claims=['stat_claims.py', video, '--library', str(LIBRARY)]`.
2. In `wanted()`, for a game that is not running: `replays` and `claims` once `marks` is settled, and `segments` once `replays` is settled. A failed `replays` must not hold `segments` back; `settled()` covers that, as it counts "given up on".
3. Run them one after the other. `replays.py` uses about 6 to 10 cores for 4 minutes at the lowest priority. Do not run it while something records.

To put the owner's hand-made list in the same file: `python3 stat_claims.py --import list.csv`.

## What was checked

| | KFAA game, 200 min | ABC game, second half |
| --- | --- | --- |
| Replays marked | 53, all real, seen by eye | 19, all real, seen by eye |
| Found by | the wipe | the replay logo |
| Hand-listed claims found | 71 of 76 | 33 of 34 |
| Rows collected | 189 | 86 to 87 |
| Claim run time | 20 s | 11 s |

- The claim rules were made on these same two games, so another crew may do worse. Over half of the rows are not on the hand list: some are claims it missed, many are plain play.
- About 8 in 10 of the claims found have the right player or team. A `?` marks a name taken from an earlier sentence.
- Missed replays were only looked for in two 8-minute stretches of the KFAA game: one of seven was missed, next to a commercial break that was skipped on purpose.
- NBC, which has the next automatic game, is untested. If neither a wipe nor a logo is learned there are no replay marks, and `found_by` is `null`.

## Decided

- No language model. The small one on the server took 15 minutes a game, dropped 8 of 76 real claims, kept 50 of 119 others and changed wording.
- The claim is kept in the crew's own words.
- Replays use the same clock as `commercials.py`. In the ABC file, which was joined from two recordings, a seek lands up to 68 seconds away from it after the joint.
- Only sure commercial breaks are skipped. Long replays during a challenge look like unsure ones.
- Caption text and claims are private and stay out of this public repository.
