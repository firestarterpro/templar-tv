"""python test_game_night.py    The runner's rules, with helpers and systemd imitated."""
import json, os, tempfile, time, unittest
from pathlib import Path
import game_night as g


class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        g.LIBRARY = Path(self.tmp.name)
        os.environ['ANTENNA_PUBLISH'] = '1'
        self.active, self.started, self.logs = set(), [], []
        g.alive = lambda unit: unit in self.active
        self.near = False
        g.recording_near = lambda: self.near
        g.log = lambda *a: self.logs.append(' '.join(map(str, a)))

        def start(unit, command, options=(), wait=False):
            self.assertIn('Nice=19', options)
            self.active.add(unit)
            self.started.append(command[-2])
            return 0
        g.systemd_run = start

    def tearDown(self):
        self.tmp.cleanup()

    def recording(self, title='Game Away at Home', state='Recording', job='j1', parts=1):
        f = g.LIBRARY / f'2027-01-02 18-00-00 {title}'
        f.mkdir(exist_ok=True)
        (f / 'status.json').write_text(json.dumps(dict(title=title, state=state, job=job, bytes=5)))
        for n in range(1, parts + 1):
            (f / ('Replay.ts' if n == 1 else f'Replay-{n}.ts')).write_bytes(b'x')
        (f / 'channels.jsonl').write_text('{}')
        return f

    def end(self, folder, name, code):
        self.active.discard(g.unit_of(name, folder))
        path = folder / 'helpers' / f'{name}.json'
        self.clock = getattr(self, 'clock', 0) + 1
        g.write(path, dict(g.read(path), code=code, started=f'2999-01-01T00:00:{self.clock:02}', ended=f'2999-01-01T00:00:{self.clock:02}'))

    def take(self):
        self.started.clear()
        g.tick()
        return list(self.started)

    def test_order_and_no_duplicates(self):
        f = self.recording()
        self.assertEqual(self.take(), ['publish', 'marks'])
        self.assertEqual(self.take(), [])
        self.recording(state='Timer ended')
        self.assertEqual(self.take(), ['snippets'])
        self.end(f, 'publish', 0)
        self.end(f, 'snippets', 0)
        self.assertEqual(self.take(), [])
        self.end(f, 'marks', 0)
        for name in ('replays', 'claims', 'segments'):      # one at a time
            self.assertEqual(self.take(), [name])
            self.assertEqual(self.take(), [])
            self.end(f, name, 0)
        self.assertEqual(self.take(), [])

    def test_labels_do_not_wait_for_ever_for_the_replays(self):
        f = self.recording(state='Timer ended')
        for name in ('publish', 'snippets', 'marks'):
            g.write(f / 'helpers' / f'{name}.json', dict(code=0, tries=1))
        self.near = True                    # another recording is on or due
        self.assertEqual(self.take(), ['claims'])
        self.end(f, 'claims', 0)
        self.assertEqual(self.take(), [])
        os.utime(f / 'status.json', (time.time() - g.PATIENCE - 60,) * 2)
        self.assertEqual(self.take(), ['segments'])
        self.end(f, 'segments', 0)
        self.assertEqual(self.take(), [])
        self.near = False
        self.assertEqual(self.take(), ['replays'])
        self.end(f, 'replays', 0)
        self.assertEqual(self.take(), ['relabel'])
        self.end(f, 'relabel', 0)
        self.assertEqual(self.take(), [])

    def test_failing_helper_is_retried_twice_and_the_rest_goes_on(self):
        f = self.recording(state='Timer ended')
        g.tick()
        count = 1
        for _ in range(5):
            self.end(f, 'marks', 1)
            count += self.take().count('marks')
        for _ in range(4):
            self.end(f, 'replays', 1)
            self.take()
        self.end(f, 'claims', 0)
        self.take()
        self.assertEqual(count, 3)
        self.assertTrue(g.read(f / 'helpers/segments.json')['tries'])
        self.assertEqual(sum('marks given up' in x for x in self.logs), 1)

    def test_what_is_left_alone(self):
        self.recording(job=None)
        self.assertEqual(self.take(), [])
        f = self.recording(title='Test 5.1')
        self.assertEqual(self.take(), ['marks'])        # never published
        os.utime(f / 'status.json', (time.time() - 2 * 86400,) * 2)
        self.active.clear()
        self.assertEqual(self.take(), [])

    def test_publishing_can_be_turned_off(self):
        os.environ['ANTENNA_PUBLISH'] = '0'
        self.recording()
        self.assertEqual(self.take(), ['marks'])

    def test_every_part_is_marked(self):
        self.recording(parts=2)
        self.assertEqual(self.take(), ['publish', 'marks', 'marks-2'])
        self.assertTrue(g.command('marks-2', Path('x'))[2].endswith('Replay-2.ts'))

    def test_raw_copy_goes_only_when_the_playable_one_matches(self):
        f = self.recording(state='Timer ended', job=None)
        raw = f / 'Recording.ts'
        raw.write_bytes(b'raw')
        length = {'Recording.ts': 100.0, 'Replay.ts': 90.0}
        g.seconds = lambda v: length[v.name]
        g.drop_raw('on', set())
        self.assertTrue(raw.exists())
        length['Replay.ts'] = None
        g.drop_raw('on', set())
        self.assertTrue(raw.exists())
        length['Replay.ts'] = 99.0
        g.drop_raw('list', set())
        self.assertTrue(raw.exists())
        self.recording(state='Recording', job=None)
        g.drop_raw('on', set())
        self.assertTrue(raw.exists())
        self.recording(state='Timer ended', job='j1')
        g.drop_raw('on', set())
        self.assertTrue(raw.exists())       # helpers still have to read it
        self.recording(state='Timer ended', job=None)
        g.drop_raw('on', set())
        self.assertFalse(raw.exists())
        self.assertTrue((f / 'Replay.ts').exists())
        self.assertIn('Recording.ts', (g.LIBRARY / 'removed.jsonl').read_text())


if __name__ == '__main__':
    unittest.main()