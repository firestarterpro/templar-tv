"""python -m unittest test_overtime (run from this folder)."""
import unittest
import overtime as o

P = o.FLOOR


def run(states, planned=P, **kw):
    """Seconds at which the recording ends. states(elapsed) is what the scoreboard says."""
    now = [0]
    e = o.Ending(planned, (lambda: states(now[0])) if states else None, background=False, **kw)
    while not e.due(now[0]):
        now[0] += 5
    return now[0]


class Endings(unittest.TestCase):
    def test_finished_game_keeps_the_floor_length(self):
        self.assertEqual(run(lambda t: 'over' if t > 9000 else 'live'), P)

    def test_long_game_runs_on_then_keeps_a_tail(self):
        end = run(lambda t: 'over' if t > P + 1200 else 'live')
        self.assertTrue(P + 1200 + o.TAIL <= end <= P + 1200 + o.TAIL + o.POLL + 5)

    def test_game_ending_just_before_the_floor_gets_its_tail(self):
        self.assertGreater(run(lambda t: 'over' if t > P - 120 else 'live'), P)

    def test_delayed_start_counts_as_still_on(self):
        self.assertGreater(run(lambda t: 'pre' if t < P + 600 else 'over'), P + 600)

    def test_scoreboard_never_readable(self):
        self.assertEqual(run(lambda t: None), P + o.FALLBACK)

    def test_scoreboard_lost_while_live(self):
        end = run(lambda t: 'live' if t < P + 1800 else None)
        self.assertTrue(P + 1800 + o.FALLBACK - o.POLL <= end <= P + 1800 + o.FALLBACK)

    def test_hard_cap(self):
        self.assertEqual(run(lambda t: 'live'), P + o.EXTRA)

    def test_next_recording_wins(self):
        now = [0]
        e = o.Ending(P, lambda: 'live', stop_by=600, clock=lambda: now[0], background=False)
        self.assertFalse(e.due(0))
        now[0] = 600
        self.assertTrue(e.due(600))

    def test_no_game_keeps_its_length(self):
        self.assertEqual(run(None, planned=300), 300)


class Titles(unittest.TestCase):
    def test_only_real_games_are_extended(self):
        self.assertIsNone(o.ending_for('Game Jazz at Pacers', 1200).check)
        self.assertIsNone(o.ending_for('Evening News', 3 * 3600).check)
        self.assertIsNone(o.ending_for('Game Jazz at Pacers', 9000, extend=False).check)
        e = o.ending_for('Game Jazz at Pacers', 9000)
        self.assertEqual(e.planned, o.FLOOR)
        self.assertIsNotNone(e.check)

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
