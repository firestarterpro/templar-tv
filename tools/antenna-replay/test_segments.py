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
                plays.append(s.Play(at, q, 'timeout', 'A 1, B 2'))
                at += rng.randint(100, 200)
            elif i % 15 == 7:
                plays += [s.Play(at, q, 'freethrow', 'A 1, B 2', 'Sam Doe'), s.Play(at + 15, q, 'freethrow', 'A 2, B 2', 'Sam Doe')]
                at += 15
            else:
                plays.append(s.Play(at, q, 'play', 'A 1, B 2'))
        at += 5
        plays.append(s.Play(at, q, 'end', 'A 1, B 2'))
        at += 900 if q == 2 else 160
    return plays


def breaks_for(plays, delay, rng=random.Random(2)):
    return [dict(start=t - T0 + delay + s.LAG + rng.uniform(-3, 3), end=t - T0 + delay + 110, confidence=0.9)
            for t in s.anchors(plays)]


class Labels(unittest.TestCase):
    def test_reads_scores_and_who(self):
        def play(second, kind, text):
            return {'wallclock': f'2027-01-01T02:00:{second:02d}Z', 'period': {'number': 1},
                    'type': {'text': kind}, 'text': text, 'awayScore': 8, 'homeScore': 3}
        teams = [{'homeAway': side, 'team': {'abbreviation': a}} for side, a in (('home', 'HOM'), ('away', 'AWY'))]
        got = s.strip_plays({'header': {'competitions': [{'competitors': teams}]}, 'plays': [
            play(1, 'Full Timeout', 'Owls Full timeout'),
            play(2, 'Substitution', 'x enters the game for y'),
            play(3, "Coach's Challenge (Overturned)", "(05:35) [Owls] COACH'S CHALLENGE (CALL OVERTURNED)"),
            play(4, 'Free Throw - 1 of 2', 'Sam Doe makes free throw 1 of 2'),
            play(5, 'Ref-Initiated Review (Supported)', '(00:00) [Owls] REF-INITIATED REVIEW')]})
        self.assertEqual([p.detail for p in got], ['Timeout, Owls', "Coach's challenge, Owls (overturned)",
                                                   'Sam Doe', 'Official review (call stands)'])
        self.assertEqual(got[0].score, 'AWY 8, HOM 3')

    def test_every_kind_including_overtime_and_postgame(self):
        plays = game(periods=6) + [s.Play(T0 + 99999, 6, 'review', 'A 9, B 8')]
        items = s.labels(plays, final=True)
        self.assertEqual({i['kind'] for i in items},
                         {'pregame', 'quarter', 'overtime', 'break', 'halftime', 'timeout', 'freethrows',
                          'review', 'postgame'})
        names = [i['label'] for i in items]
        for want in ('4th quarter', 'Overtime', '2nd overtime', 'Halftime · A 1, B 2', 'Postgame · Final A 9, B 8'):
            self.assertIn(want, names)
        self.assertNotIn('postgame', {i['kind'] for i in s.labels(plays)})

    def test_commercials_win_the_caption(self):
        plays = game()
        breaks = breaks_for(plays, 20)
        marks, _ = s.place(s.labels(plays, final=True), plays, T0, breaks, length=20000)
        self.assertEqual(sum(m['kind'] == 'commercials' for m in marks), len(breaks))
        self.assertIn('Commercials', s.subtitles(marks))
        self.assertEqual(marks and max(m['end'] for m in marks), 20000)

    def test_replays_are_labeled_during_play_only(self):
        plays = game()
        breaks, began = breaks_for(plays, 20), plays[0].at - T0 + 20
        replays = [dict(start=began + 400, end=began + 410, confidence=0.9), dict(start=100, end=110, confidence=0.9)]
        marks, trusted = s.place(s.labels(plays), plays, T0, breaks, replays=replays)
        self.assertTrue(trusted)
        self.assertEqual([m['start'] for m in marks if m['kind'] == 'replay'], [began + 400])
        self.assertIn('Replay', s.subtitles(marks))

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

    def test_quarter_starts_from_the_game_clock(self):
        plays = [s.Play(T0, 1, 'play', 'A 0, B 0', '', 720), s.Play(T0 + 1700, 1, 'end', 'A 1, B 2', '', 0),
                 s.Play(T0 + 1880, 2, 'play', 'A 1, B 2', '', 699), s.Play(T0 + 1900, 2, 'play', 'A 1, B 2', '', 690)]
        items = {i['kind'] + i['label'][:3]: i for i in s.labels(plays)}
        self.assertEqual(items['quarter2nd']['start'], T0 + 1859)
        self.assertEqual(items['breakEnd']['end'], T0 + 1859)
        self.assertEqual([s.seconds_left(x) for x in ('7:46', '38.8', '', None)], [466, 38.8, None, None])

    def test_one_trip_and_challenge_timeouts(self):
        plays = [s.Play(T0, 1, 'play', 'A 0, B 0'), s.Play(T0 + 100, 1, 'freethrow', '', 'Sam Doe'),
                 s.Play(T0 + 101, 1, 'play'), s.Play(T0 + 118, 1, 'freethrow', '', 'Sam Doe'),
                 s.Play(T0 + 300, 1, 'timeout', '', 'Timeout, Owls'), s.Play(T0 + 300, 1, 'play'),
                 s.Play(T0 + 325, 1, 'review'), s.Play(T0 + 500, 1, 'play')]
        items = s.labels(plays)
        trips = [i for i in items if i['kind'] == 'freethrows']
        self.assertEqual([(i['start'], i['end']) for i in trips], [(T0 + 80, T0 + 123)])
        stop = next(i for i in items if i['kind'] == 'timeout')
        self.assertEqual((stop['start'], stop['end']), (T0 + 300, T0 + 500 - s.RESTART))

    def test_replays_are_not_commercials(self):
        marks = [dict(start=1, confidence=0.7, ads=[]), dict(start=2, confidence=0.7, ads=[4, 5]),
                 dict(start=3, confidence=0.9, ads=[])]
        self.assertEqual([b['start'] for b in s.real_breaks(dict(complete=True, marks=marks))], [2, 3])
        self.assertEqual([b['start'] for b in s.real_breaks(dict(complete=False, marks=marks))], [2, 3])

    def test_timeout_ends_when_the_clock_ran_again(self):
        # the next play is logged 20 seconds after the restart, with 20 seconds gone from the clock
        plays = [s.Play(T0, 1, 'play', 'A 0, B 0', '', 500), s.Play(T0 + 10, 1, 'timeout', '', 'Timeout, Owls', 490),
                 s.Play(T0 + 210, 1, 'play', 'A 2, B 0', '', 470)]
        [stop] = [i for i in s.labels(plays) if i['kind'] == 'timeout']
        self.assertEqual(stop['end'], T0 + 190)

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
            for word in ('Pregame', '1st quarter', 'Timeout', 'Free throws, Sam Doe', 'Halftime', 'Commercials'):
                self.assertIn(word, srt)


if __name__ == '__main__':
    unittest.main()
