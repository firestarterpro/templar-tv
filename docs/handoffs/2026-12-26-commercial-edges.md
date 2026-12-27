# Commercial mark edges (2026-12-26)

Asked by the owner: fix the marks, and aim a skip at where game action starts again rather than at the end of the ads, since some breaks end with in-game promos.

## Changed
- **Start:** the first commercial, not when the score graphic goes away.
- **End during a game:** 3 s before the picture cut where the score graphic returns.
- **End elsewhere:** the last commercial, or 3 s before the program graphic when that follows within 75 s.
- **Stats card:** after some timeouts the score is back while a sponsored card still fills the screen. `segments.py` knows from the game clock when play went on, so it moves that mark's end. Free throws right after a timeout are left alone.
- **Studio talk:** recurring pictures and very fast cutting rule out a stretch as commercials.
- **Timeout and review labels** end when the game clock ran again, not a fixed time before the next play.

Nothing is tied to one game's times. It relies on 15 and 30 second spots, a pause between them, and a graphic that stays on screen during play.

## Checked
Suns at Mavericks (KFAA), by eye from pictures at every edge:

| | Before | After |
| --- | --- | --- |
| Ad breaks with a mark | 17 of 21 | 21 of 21 |
| Marks with no ads | 2 | 0 |
| Commercial marks within 10 s at both ends | 0 of 19 | 17 of 20 |
| Skips during play that land 2 to 5 s before the live picture | not counted | 12 of 12 |
| Other labels right | 44 of 50 | 50 of 50 |

Two halftime breaks with a team spot between them are one mark, so 20 marks cover 21 breaks.

Live marking (`--follow`) was simulated from key pictures on the same game. It found 20 of 21 breaks, and skips during play landed within 5 s before the live picture. The full pass after the recording fixes the rest.

Ad seconds marked, and other seconds marked with them ("extra"), on the two recordings the previous version (PR 49) was tuned on and on this game:

| | PR 49 | Now |
| --- | --- | --- |
| KFAA test, 1475 s of ads | 1395, extra 159 | 1421, extra 164 |
| ABC Christmas game part 1, 1235 s | 1045, extra 61 | 1108, extra 35 |
| Suns at Mavericks, 2882 s | 2036, extra 837 | 2834, extra 549 |

- Both versions were scored the same way here. The PR 49 figures are lower than the ones first reported for it (1441 with 257 extra, 1187 with 94 extra), and the reason is not known.
- The KFAA video was deleted on 2026-12-26. Its scores come from leftover data: one key picture a second and sound levels. The same stand-in for the Christmas game finds far less than the real scan, so treat the KFAA row as a comparison only.
- Most of the extra on Suns at Mavericks is meant: it is the promos and bench shots before play.
- The first version of this change lost breaks in both: commercials that air several times looked like studio talk, and an ordinary show was treated like a game.

## Still wrong
- Three marks outside play: one lands about 15 s early in the last ad, one starts 32 s late, one runs 30 s over highlights.
- `MOMENTS` (5) has little room: at 4 two KFAA breaks are lost, at 6 a studio segment at halftime is marked. Check it on the next games.
- One break of the joined Christmas game file (1:26:30) is still only listed as unsure. That file has broken timestamps, and no pauses are heard after 1:18.
- In shows, a minute-long commercial without a pause can hide where a break ends, so a mark can run up to about 45 s into the show.
- A recording with no steady on-screen graphic still gets no trusted marks.
