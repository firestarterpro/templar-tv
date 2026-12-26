"""python -m unittest test_overtime (run from this folder)."""
import json, tempfile, unittest
import datetime as dt
from pathlib import Path
import overtime as o

START = dt.datetime.fromisoformat('2027-01-04T19:00:00-06:00')
P = o.FLOOR


def iso(seconds):
    return (START + dt.timedelta(seconds=seconds)).isoformat()


def offset(text):
    return dt.datetime.fromisoformat(text).timestamp() - START.timestamp()


class Jobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Path(tmp.name)
        (self.lib / 'jobs').mkdir()
        self.job('a', 0, 3 * 3600)

    def job(self, name, start, end, title='Game Jazz at Pacers'):
        (self.lib / 'jobs' / f'{name}.json').write_text(json.dumps(
            dict(id=name, title=title, start=iso(start), end=iso(end))))

    def control(self):
        p = self.lib / 'jobs' / 'a.control.json'
        return json.loads(p.read_text()) if p.exists() else None

    def run_job(self, states, end=3 * 3600):
        """Play a recorder that obeys the control file. Returns when it would stop."""
        endings, now = {}, 0
        while now < end:
            o.tick(self.lib, START.timestamp() + now, endings, lambda teams, start: lambda: states(now))
            c = self.control()
            end = offset(c['end']) if c else end
            now += o.TICK
        return end

    def test_finished_game_keeps_the_floor_length(self):
        self.assertEqual(self.run_job(lambda t: 'over' if t > 9000 else 'live'), P)

    def test_long_game_runs_on_then_stops(self):
        end = self.run_job(lambda t: 'over' if t > P + 1200 else 'live')
        self.assertTrue(P + 1200 + o.TAIL - o.STEP <= end <= P + 1200 + o.TAIL + o.STEP, end)
        self.assertGreater(end, P + 1200)

    def test_game_ending_just_before_the_floor_gets_more(self):
        self.assertGreater(self.run_job(lambda t: 'over' if t > P - 150 else 'live'), P)

    def test_delayed_start_counts_as_still_on(self):
        self.assertGreater(self.run_job(lambda t: 'pre' if t < P + 1800 else 'over'), P + 1800)

    def test_scoreboard_never_readable(self):
        end = self.run_job(lambda t: None)
        self.assertTrue(P + o.FALLBACK <= end <= P + o.FALLBACK + o.STEP, end)

    def test_hard_cap(self):
        self.assertEqual(self.run_job(lambda t: 'live'), P + o.EXTRA)

    def test_next_job_wins(self):
        self.job('b', P + 900, P + 9000, 'Evening News')
        self.assertEqual(self.run_job(lambda t: 'live'), P + 900 - o.GAP)

    def test_owner_and_tests_are_left_alone(self):
        (self.lib / 'jobs' / 'a.control.json').write_text(json.dumps(dict(end=iso(600), stop=True, by='owner')))
        o.tick(self.lib, START.timestamp() + 60, {}, lambda *a: lambda: 'live')
        self.assertEqual(self.control()['by'], 'owner')
        (self.lib / 'jobs' / 'a.control.json').unlink()
        for title, end in (('Evening News', 3 * 3600), ('Game Jazz at Pacers', 1200)):
            self.job('a', 0, end, title)
            o.tick(self.lib, START.timestamp() + 60, {}, lambda *a: lambda: 'live')
            self.assertIsNone(self.control())

    def test_a_paused_recording_is_still_extended(self):
        (self.lib / 'r').mkdir()
        for state in ('Paused, no signal', 'Paused, not antenna | Possible gap in replay'):
            (self.lib / 'r' / 'status.json').write_text(json.dumps(dict(job='a', state=state)))
            o.tick(self.lib, START.timestamp() + 60, {}, lambda *a: lambda: 'live')
            self.assertEqual(offset(self.control()['end']), P, state)
            (self.lib / 'jobs' / 'a.control.json').unlink()

    def test_finished_recording_is_not_touched(self):
        (self.lib / 'r').mkdir()
        (self.lib / 'r' / 'status.json').write_text(json.dumps(dict(job='a', state='Stopped by user')))
        o.tick(self.lib, START.timestamp() + 60, {}, lambda *a: lambda: 'live')
        self.assertIsNone(self.control())


class Scoreboard(unittest.TestCase):
    def test_state_is_read_for_the_right_game(self):
        def event(a, b, state):
            return {'competitions': [{'competitors': [{'team': {'shortDisplayName': a}}, {'team': {'shortDisplayName': b}}]}],
                    'status': {'type': {'state': state}}}
        data = {'events': [event('Jazz', 'Pacers', 'post'), event('Hawks', 'Hornets', 'in')]}
        self.assertEqual(o.read_state(data, ('Hawks', 'Hornets')), 'live')
        self.assertIsNone(o.read_state(data, ('Hawks', 'Jazz')))

    def test_evening_game_belongs_to_the_us_date(self):
        self.assertEqual(o.game_day(1798333200), '20261226')  # 2026-12-27 01:00 UTC


if __name__ == '__main__':
    unittest.main()
