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

Older recordings, compared with the previous version: the ABC Christmas game keeps its breaks, with later landings during play. Five short test recordings: one break that was missed is now found, marks that ran over a show's opening and closing are shorter, one break starts about 40 s later than before, and one cut off by the end of its recording is now only listed as unsure.

## Still wrong
- Three marks outside play: one lands about 15 s early in the last ad, one starts 32 s late, one runs 30 s over highlights.
- One break of the ABC game (1:26:30) is still only listed as unsure. That file was joined from parts with broken timestamps, and no pauses are heard after 1:18.
- The earlier KFAA tuning recording was not found on the PC, so its score (1441 of 1475 ad seconds) could not be repeated.
- A recording with no steady on-screen graphic still gets no trusted marks.
