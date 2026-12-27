import datetime as dt, json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
import watch

NOW = 1_800_000_000.0


class WatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sent, self.online, self.tv_up = [], True, True
        self.watcher = self.make()

    def make(self, **extra):
        def send(kind, title):
            if not self.online:
                raise OSError('offline')
            self.sent.append((kind, title))
        return watch.Watcher(self.root, self.root / 'state.json', send,
                             reach=lambda host: self.tv_up, **extra)

    def status(self, at, state='Recording', size=100, name='a', start=NOW, **more):
        folder = self.root / name
        folder.mkdir(exist_ok=True)
        path = folder / 'status.json'
        path.write_text(json.dumps(dict(title='Game A at B', state=state, bytes=size,
                                        start=dt.datetime.fromtimestamp(start).isoformat(), **more)))
        os.utime(path, (at, at))

    def step(self, at, **status):
        if status:
            self.status(at, **status)
        self.watcher.check(at)
        kinds = [k for k, _ in self.sent]
        self.sent.clear()
        return kinds

    def test_normal_recording_is_two_quiet_messages(self):
        self.assertEqual(self.step(NOW, state='Starting', size=0), [])
        self.assertEqual(self.step(NOW + 10, size=5), ['started'])
        self.assertEqual(self.step(NOW + 20, size=9), [])
        self.assertEqual(self.step(NOW + 30, state='Timer ended', size=9), ['finished'])
        self.assertEqual(self.step(NOW + 40), [])

    def test_stall_and_recovery(self):
        self.step(NOW, size=5)
        self.assertEqual(self.step(NOW + 80, size=5), [])
        self.assertEqual(self.step(NOW + 95, size=5), ['stalled'])
        self.assertEqual(self.step(NOW + 100, size=5), [])
        self.assertEqual(self.step(NOW + 110, size=6, gaps=1), ['gap', 'resumed'])

    def test_bad_endings(self):
        for n, (state, size, kind) in enumerate([
                ('Interrupted, source ended', 9, 'stopped'),
                ('Stopped, disk reserve reached', 9, 'disk'),
                ('Missed startup, no data', 0, 'never'),
                ('Timer ended | Possible gap in replay', 9, 'finished_gap')]):
            self.assertEqual(self.step(NOW, name=str(n), state=state, size=size), [kind])

    def test_recorder_that_dies_silently(self):
        self.step(NOW, size=5)
        self.assertEqual(self.step(NOW + 200), ['stopped'])
        self.assertEqual(self.step(NOW + 210, size=8), ['resumed'])

    def test_old_recordings_stay_quiet(self):
        self.status(NOW - 9000, state='Interrupted')
        self.status(NOW - 9000, name='b')
        self.assertEqual(self.step(NOW), [])

    def job(self, name='j', minutes=180, **control):
        (self.root / 'jobs').mkdir(exist_ok=True)
        when = lambda t: dt.datetime.fromtimestamp(t).astimezone().isoformat()
        (self.root / 'jobs' / f'{name}.json').write_text(json.dumps(
            dict(title='Game Heat at Mavericks', station='NBC', start=when(NOW), end=when(NOW + 60 * minutes))))
        if control:
            (self.root / 'jobs' / f'{name}.control.json').write_text(json.dumps(control))

    def test_tv_in_use_is_told_at_once_and_only_once(self):
        self.job()
        note = self.root / 'jobs' / 'j.waiting'
        note.write_text(json.dumps(dict(channel='5.1', reason='in front: com.netflix')))
        self.assertEqual(self.step(NOW + 5), ['in_use:5.1 (NBC)'])
        self.assertEqual(self.step(NOW + 65), [])
        note.unlink()
        self.assertEqual(self.step(NOW + 80, size=5, job='j'), ['started'])
        sent = []
        with mock.patch.object(watch.urllib.request, 'urlopen', lambda r, timeout: sent.append(r) or mock.MagicMock()):
            watch.post('http://x', 'in_use:5.1 (NBC)', 'Game Heat at Mavericks')
            watch.post('http://x', 'started', 'Game Heat at Mavericks')
        self.assertEqual([r.data for r in sent], [b'Put the Toshiba on 5.1 (NBC) to record Heat at Mavericks.', b'Game Heat at Mavericks: Recording is running.'])

    def test_planned_job_that_never_starts(self):
        self.job()
        self.job('cancelled', stop=True)
        self.assertEqual(self.step(NOW + 300), [])
        self.assertEqual(self.step(NOW + 700), ['never'])
        self.assertEqual(self.step(NOW + 710), [])

    def test_planned_job_that_started_early(self):
        self.job()
        self.assertEqual(self.step(NOW + 700, start=NOW - 900, size=5), ['started'])

    def test_long_pause_and_refused(self):
        self.step(NOW, size=5)
        for n, (state, kind) in enumerate([('Paused, not antenna', 'off_antenna'), ('Paused, no signal', 'no_signal')]):
            at = NOW + 1000 * n
            self.assertEqual(self.step(at + 10, state=state, size=5 + n), [])
            self.assertEqual(self.step(at + 180, state=state, size=5 + n), [])
            self.assertEqual(self.step(at + 200, state=state, size=5 + n), [kind])
            self.assertEqual(self.step(at + 900, state=state, size=5 + n), [])
            self.assertEqual(self.step(at + 910, size=6 + n), ['resumed'])
        self.assertEqual(self.step(NOW + 2000, name='r', state='Refused', size=0)[-1], 'refused')

    def test_short_pause_is_quiet(self):
        self.step(NOW, size=5)
        self.assertEqual(self.step(NOW + 10, state='Paused, not antenna', size=5), [])
        self.assertEqual(self.step(NOW + 100, size=6), [])
        self.assertEqual(self.step(NOW + 110, state='Paused, not antenna', size=6), [])

    def test_lost_contact_warning_is_kept_alive_then_cancelled(self):
        calls = []
        self.watcher = self.make(arm=calls.append)
        self.step(NOW, size=5)
        self.step(NOW + 10, size=6)
        self.step(NOW + 70, size=7)
        self.step(NOW + 80, state='Timer ended', size=7)
        self.step(NOW + 90)
        self.assertEqual(calls, [True, True, False])

    def test_tv_unreachable_then_back(self):
        self.watcher = self.make(tv='tv')
        self.step(NOW, size=1)
        self.tv_up = False
        seen = [self.step(NOW + 10 * i, size=1 + i) for i in range(1, 5)]
        self.assertEqual(seen, [[], [], ['tv_lost'], []])
        self.tv_up = True
        self.assertEqual(self.step(NOW + 50, size=20), ['tv_back'])

    def test_unsent_alert_is_retried_and_survives_restart(self):
        self.online = False
        self.assertEqual(self.step(NOW, size=5), [])
        self.online = True
        self.watcher = self.make()
        self.assertEqual(self.step(NOW + 10), ['started'])

    def test_no_score_shapes_in_titles(self):
        self.assertEqual(watch.clean('Game A at B 101-99'), 'Game A at B')


if __name__ == '__main__':
    unittest.main()
