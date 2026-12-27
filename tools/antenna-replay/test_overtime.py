"""python -m unittest test_overtime (run from this folder)."""
import json, tempfile, unittest
import datetime as dt
from pathlib import Path
import overtime as o

START = dt.datetime.fromisoformat('2027-01-04T19:00:00-06:00')
P = o.PLANNED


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
        """Play a recorder that obeys the control file. Returns when it stops."""
        games, now = {}, 0
        while now < end:
            o.tick(self.lib, START.timestamp() + now, games, lambda teams, start: lambda: states(now))
            c = self.control() or {}
            if c.get('stop'):
                return now
            end = offset(c['end']) if 'end' in c else end
            now += o.TICK
        return end

    def ends_after(self, final, states=None):
        end = self.run_job(states or (lambda t: 'over' if t >= final else 'live'))
        stop = o.postgame_end(START.timestamp() + final) - START.timestamp()
        self.assertTrue(stop <= end <= stop + o.TICK, (end, stop))

    def test_short_game_stops_early_after_the_postgame_show(self):
        self.ends_after(7500)
        self.assertLess(7500 + o.POSTGAME + o.QUARTER + o.SPILL, P)

    def test_stops_just_after_a_quarter_hour(self):
        at = lambda clock: dt.datetime.fromisoformat(f'2026-12-26T{clock}-06:00').timestamp()
        self.assertEqual(o.postgame_end(at('21:35:38')), at('22:17:00'))  # the measured night
        self.assertEqual(o.postgame_end(at('21:44:00')), at('22:32:00'))

    def test_long_game_keeps_its_whole_postgame_show(self):
        self.ends_after(P + 1800)

    def test_game_ending_just_before_the_planned_end(self):
        self.ends_after(P - 60)

    def test_delayed_start_counts_as_still_on(self):
        self.ends_after(P + 1800, lambda t: 'pre' if t < P + 1800 else 'over')

    def test_scoreboard_never_readable_runs_long_and_is_never_stopped(self):
        self.assertEqual(self.run_job(lambda t: None), P + o.FALLBACK)
        self.assertFalse(self.control()['stop'])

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
            (self.lib / 'r' / 'status.json').write_text(json.dumps(dict(job='a', state=state, planned_end=iso(P))))
            o.tick(self.lib, START.timestamp() + P - 60, {}, lambda *a: lambda: 'live')
            self.assertIn('end', self.control(), state)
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
