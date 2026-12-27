"""Synthetic game only: no real recording, teams or results."""
import json, random, tempfile, unittest
from pathlib import Path
import segments as s

T0 = 1_800_000_000.0


def game(seed=1, periods=4, timeouts=4):
    """(plays, timeout and quarter-end times) for an invented game starting 20 minutes in."""
    rng, plays, at = random.Random(seed), [], T0 + 1200
    for q in range(1, periods + 1):
        stops = sorted(rng.sample(range(5, 40), timeouts))
        for i in range(45):
            at += rng.randint(8, 25)
            if i in stops:
                plays.append((at, q, 'timeout'))
                at += rng.randint(100, 200)
            elif i % 15 == 7:
                plays += [(at, q, 'freethrow'), (at + 15, q, 'freethrow')]
                at += 15
            else:
                plays.append((at, q, 'play'))
        at += 5
        plays.append((at, q, 'end'))
        at += 900 if q == 2 else 160
    return plays


def breaks_for(plays, delay, rng=random.Random(2)):
    return [dict(start=t - T0 + delay + s.LAG + rng.uniform(-3, 3), end=t - T0 + delay + 110, confidence=0.9)
            for t in s.anchors(plays)]


class Labels(unittest.TestCase):
    def test_only_kind_period_and_time_survive(self):
        raw = {'plays': [{'wallclock': '2027-01-01T02:00:00Z', 'period': {'number': 1},
                          'type': {'text': "Coach's Challenge (Overturned)"}, 'text': 'SECRET', 'homeScore': 77}]}
        self.assertEqual([x[1:] for x in s.strip_plays(raw)], [(1, 'review')])
        sub = {'wallclock': '2027-01-01T02:00:05Z', 'period': {'number': 1}, 'type': {'text': 'Substitution'}}
        self.assertEqual(len(s.strip_plays({'plays': raw['plays'] + [sub]})), 1)

    def test_every_kind_and_overtime_is_not_named(self):
        items = s.labels(game(periods=5) + [(T0 + 99999, 5, 'review')])
        self.assertLessEqual({'pregame', 'quarter', 'halftime', 'timeout', 'freethrows', 'review'},
                             {i['kind'] for i in items})
        self.assertEqual(sorted({i['label'] for i in items if i['kind'] == 'quarter'}), sorted(s.NAMES.values()))
        self.assertEqual(sum(i['kind'] == 'halftime' for i in items), 1)

    def test_finds_the_broadcast_delay(self):
        for seed, delay in ((1, 37), (3, -5), (4, 140)):
            plays = game(seed)
            marks, trusted = s.place(s.labels(plays), plays, T0, breaks_for(plays, delay))
            self.assertTrue(trusted)
            first = next(m for m in marks if m['kind'] == 'quarter')
            self.assertAlmostEqual(first['start'], plays[0][0] - T0 + delay, delta=4)

    def test_no_breaks_or_random_breaks_stay_guesses(self):
        plays, rng = game(), random.Random(5)
        noise = [dict(start=rng.uniform(1200, 9000), confidence=0.9) for _ in range(15)]
        for breaks in ([], noise):
            marks, trusted = s.place(s.labels(plays), plays, T0, breaks)
            self.assertFalse(trusted)
            self.assertTrue(all(m['confidence'] < 0.5 for m in marks))
            self.assertNotIn('quarter', s.subtitles(marks))

    def test_follows_a_small_gap(self):
        plays = game()
        later = plays[len(plays) // 2][0]
        breaks = breaks_for(plays, 30)
        for b in breaks:
            if b['start'] > later - T0 + 30:
                b['start'] -= 12
        marks, trusted = s.place(s.labels(plays), plays, T0, breaks)
        self.assertTrue(trusted)
        last = [m for m in marks if m['kind'] == 'timeout'][-1]
        want = [p for p in plays if p[2] == 'timeout'][-1][0] - T0 + 18
        self.assertAlmostEqual(last['start'], want, delta=4)

    def test_files_and_shortest_caption_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / '2027-01-15 08-00-00 Game Alpha at Beta'
            (folder / 'marks').mkdir(parents=True)
            video = folder / 'Replay.ts'
            video.write_bytes(b'x')
            (folder / 'status.json').write_text(json.dumps({'title': 'Game Alpha at Beta', 'state': 'Timer ended'}))
            plays = game()
            (folder / 'marks' / 'commercials-1.json').write_text(json.dumps({'marks': breaks_for(plays, 20)}))
            info = dict(s.about(video), began=T0)
            self.assertTrue(info['complete'])
            self.assertTrue(s.run(video, plays, info))
            srt = (folder / 'Replay.segments.srt').read_text()
            for word in ('Pregame', '1st quarter', 'Timeout', 'Free throws', 'Halftime'):
                self.assertIn(word, srt)


if __name__ == '__main__':
    unittest.main()
