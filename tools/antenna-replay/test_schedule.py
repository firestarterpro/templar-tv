"""Scheduler checks with a fake recorder and made-up games. No TV, no network."""
import datetime as dt, json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
import schedule

FAKE = """import json,sys,datetime as d
from pathlib import Path
library,channel,title,state=sys.argv[1:5]
f=Path(library)/(d.datetime.now().strftime('%Y-%m-%d %H-%M-%S')+' '+title)
f.mkdir(parents=True)
(f/'status.json').write_text(json.dumps(dict(title=title,state=state,bytes=100)))
sys.exit(0 if state=='Timer ended' else 1)
"""


def event(key, when, stations, state='STATUS_SCHEDULED'):
    return dict(id=key, date=when.strftime('%Y-%m-%dT%H:%MZ'), timeValid=True, competitions=[dict(
        status=dict(type=dict(name=state)),
        competitors=[dict(homeAway='home', score='1', team=dict(shortDisplayName='Mavericks')),
                     dict(homeAway='away', score='2', team=dict(shortDisplayName='Trail Blazers'))],
        broadcasts=[dict(media=dict(shortName=s)) for s in stations])])


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / 'fake.py').write_text(FAKE)
        self.fake, self.library = root / 'fake.py', root / 'rec'
        for name, value in (('STATE', root / 'state'), ('LIBRARY', self.library)):
            patch = mock.patch.object(schedule, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.started = schedule.now() - dt.timedelta(minutes=10)

    def command(self, state):
        args = [sys.executable, str(self.fake), str(self.library), '{channel}', '{title}', state]
        return mock.patch.dict(os.environ, ANTENNA_RECORD_CMD=' '.join(f'"{a}"' for a in args).replace('\\', '/'))

    def test_channels_and_no_scores(self):
        feed = dict(events=[event('1', self.started, ['NBC', 'KFAA-TV']), event('2', self.started, ['KFAA-TV']),
                            event('3', self.started, ['ESPN']), event('4', self.started, ['ABC'], 'STATUS_FINAL')])
        games = schedule.parse(feed)
        self.assertEqual([g['channel'] for g in games], ['5.1', '29.1', None])
        self.assertEqual(games[0]['title'], 'Game Trail Blazers at Mavericks')
        self.assertNotIn('score', json.dumps(games))
        schedule.write('schedule.json', games)
        schedule.write('overrides.json', dict(skip=['1'], channel={'3': '29.1'}))
        self.assertEqual([g['id'] for g in schedule.games()], ['2', '3'])

    def test_shared_national_game_is_unconfirmed(self):
        games = schedule.parse(dict(events=[event('1', self.started, ['ESPN', 'KFAA-TV']),
                                            event('2', self.started, ['NBA TV', 'KFAA-TV'])]))
        self.assertEqual([(g['channel'], g['unconfirmed']) for g in games], [(None, True), ('29.1', False)])

    def test_warns_about_channels_that_are_not_ready(self):
        tiles = self.fake.parent / 'tiles'
        tiles.mkdir()
        for channel in ('29.1', '8.8'):
            (tiles / f'{channel}.gray').write_bytes(b'x')
        games = schedule.parse(dict(events=[event('1', self.started, ['KFAA-TV']), event('2', self.started, ['NBC']),
                                            event('3', self.started, ['ABC'])]))
        with mock.patch.object(schedule, 'TILES', tiles):
            text = ' '.join(schedule.warnings(games))
        self.assertIn('5.1 has no Guide picture', text)
        self.assertIn('8.8 has not been tried', text)
        self.assertNotIn('29.1', text)

    def test_records_once_then_files(self):
        schedule.write('schedule.json', schedule.parse(dict(events=[event('1', self.started, ['KFAA-TV'])])))
        with self.command('Timer ended'):
            self.assertTrue(schedule.step())
            self.assertFalse(schedule.step())
        with mock.patch.object(schedule, 'publish') as publish:
            schedule.file_games()
            schedule.file_games()
        self.assertEqual(publish.call_count, 1)

    def test_cut_off_recording_continues_as_part_two(self):
        schedule.write('schedule.json', schedule.parse(dict(events=[event('1', self.started, ['KFAA-TV'])])))
        with self.command('Interrupted'):
            schedule.step()
            self.assertFalse(schedule.step())       # waits before trying again
            jobs = schedule.read('jobs.json', {})
            jobs['1']['retry_after'] = schedule.now().isoformat()
            schedule.write('jobs.json', jobs)
            time.sleep(1.1)                         # folder names are to the second
            schedule.step()
        parts = schedule.read('jobs.json', {})['1']['parts']
        self.assertEqual(len(parts), 2)
        self.assertTrue(parts[1].endswith('part 2'))

    def test_deliberate_stop_is_not_restarted(self):
        schedule.write('schedule.json', schedule.parse(dict(events=[event('1', self.started, ['KFAA-TV'])])))
        with self.command('Stopped by user'):
            self.assertTrue(schedule.step())
            self.assertFalse(schedule.step())

    def test_control_file_extension_and_stop(self):
        game = schedule.parse(dict(events=[event('1', schedule.now() - dt.timedelta(hours=4), ['KFAA-TV'])]))[0]
        schedule.write('schedule.json', [game])
        with self.command('Timer ended'):
            self.assertFalse(schedule.step())       # past the planned end
            control = self.library / 'jobs' / f'{schedule.job_id(game)}.control.json'
            control.parent.mkdir(parents=True)
            later = (schedule.now() + dt.timedelta(hours=1)).isoformat()
            control.write_text(json.dumps(dict(end=later, stop=True, by='overtime')))
            self.assertFalse(schedule.step())       # stopped
            control.write_text(json.dumps(dict(end=later, stop=False, by='overtime')))
            schedule.write('jobs.json', {})
            self.assertTrue(schedule.step())

    def test_every_part_is_filed(self):
        folder = self.library / 'x'
        folder.mkdir(parents=True)
        for name in ('Replay.ts', 'Replay-2.ts'):
            (folder / name).write_bytes(b'x')
        schedule.write('jobs.json', {'1': dict(complete=True, parts=['x'], filed=[])})
        with mock.patch.object(schedule, 'publish') as publish:
            schedule.file_games()
        self.assertEqual([c.args for c in publish.call_args_list], [('x', 'Replay.ts'), ('x', 'Replay-2.ts')])

    def test_linked_game_is_not_copied_again(self):
        folder, games = self.library / 'x', self.fake.parent / 'archive' / 'Games'
        folder.mkdir(parents=True)
        games.mkdir(parents=True)
        (folder / 'Replay.ts').write_bytes(b'x')
        os.link(folder / 'Replay.ts', games / 'linked.ts')
        schedule.write('jobs.json', {'1': dict(complete=True, parts=['x'], filed=[])})
        with mock.patch.dict(os.environ, ANTENNA_ARCHIVE=str(games.parent)), mock.patch.object(schedule, 'publish') as publish:
            schedule.file_games()
        publish.assert_not_called()

    def test_nothing_outside_the_window(self):
        later = schedule.now() + dt.timedelta(hours=2)
        schedule.write('schedule.json', schedule.parse(dict(events=[event('1', later, ['KFAA-TV'])])))
        self.assertFalse(schedule.step())


if __name__ == '__main__':
    unittest.main()
