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

    def test_tv_in_use_is_tried_again_until_the_end(self):
        game = schedule.parse(dict(events=[event('1', self.started, ['KFAA-TV'])]))[0]
        schedule.write('schedule.json', [game])
        begin, end = schedule.window(game)
        busy = f'"{sys.executable}" -c "raise SystemExit(4)"'.replace('\\', '/')
        with mock.patch.dict(os.environ, ANTENNA_RECORD_CMD=busy), mock.patch.object(schedule, 'now') as now:
            for minutes in (1, 2.1, 30, 200):
                now.return_value = begin + dt.timedelta(minutes=minutes)
                self.assertTrue(schedule.step())
                self.assertFalse(schedule.step())       # not twice within a minute
                self.assertFalse(schedule.read('jobs.json', {})['1']['complete'])
            now.return_value = end
            self.assertFalse(schedule.step())
        now = schedule.now()
        jobs = schedule.read('jobs.json', {})
        jobs['1']['retry_after'] = now.isoformat()
        schedule.write('jobs.json', jobs)
        with self.command('Timer ended'):
            self.assertTrue(schedule.step())            # the TV came free
        self.assertTrue(schedule.read('jobs.json', {})['1']['complete'])
        job = json.loads((self.library / 'jobs' / f'{schedule.job_id(game)}.json').read_text())
        self.assertEqual((job['channel'], job['station']), ('29.1', 'KFAA'))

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

    def test_reair_only_after_a_bad_live_recording(self):
        tip = schedule.now() - dt.timedelta(hours=4)
        game = schedule.parse(dict(events=[event('1', tip, ['KFAA-TV'])]))[0]
        schedule.write('schedule.json', [game])
        schedule.write('jobs.json', {'1': dict(parts=[], filed=[])})     # never recorded
        later = schedule.now() + dt.timedelta(minutes=1)
        with mock.patch.object(schedule.reair, 'choose', return_value=(later, later + dt.timedelta(hours=3), 'listing')):
            schedule.plan_reairs()
            schedule.plan_reairs()
        [backup] = schedule.reairs()
        self.assertEqual(backup['title'], 'Game Trail Blazers at Mavericks re-air')
        with self.command('Timer ended'):
            self.assertTrue(schedule.step())
        self.assertIn('re-air', schedule.read('jobs.json', {})[backup['id']]['parts'][0])
        import overtime, sports
        self.assertIsNone(overtime.matchup(backup['title']))
        folder = Path('2027-01-01 22-30-00 ' + backup['title'])
        self.assertTrue(sports.game_key(folder).endswith('Mavericks-re-air'))

    def test_good_live_recording_needs_no_reair(self):
        tip = schedule.now() - dt.timedelta(hours=4)
        schedule.write('schedule.json', schedule.parse(dict(events=[event('1', tip, ['KFAA-TV'])])))
        folder = self.library / ((tip - dt.timedelta(minutes=30)).astimezone().strftime('%Y-%m-%d %H-%M-%S') + ' x')
        folder.mkdir(parents=True)
        status = dict(state='Timer ended', elapsed=3 * 3600, gaps=0)
        (folder / 'status.json').write_text(json.dumps(status))
        schedule.write('jobs.json', {'1': dict(parts=[folder.name], filed=[], complete=True)})
        with mock.patch.object(schedule.reair, 'choose') as choose:
            schedule.plan_reairs()
        choose.assert_not_called()
        (folder / 'status.json').write_text(json.dumps(dict(status, gaps=1)))
        with mock.patch.object(schedule.reair, 'choose', return_value=None) as choose:
            schedule.plan_reairs()
        choose.assert_called_once()

    def test_listing_and_choice(self):
        row = '<tr><td><h5 class="x ott-channel-time">{}</h5>{}</td><h5 class="show__title"><a href="#">{}</a></h5><h6 class="show__meta">{}</h6></tr>'
        live = 'Dallas Mavericks at Houston Rockets'
        page = 'id="channel-schedule"<tr><th></th></tr>' + ''.join((
            row.format('7:30 pm', '', 'NBA Basketball', live), row.format('10:00 pm', '', 'Mavericks Postgame', ''),
            row.format('10:30 pm', '', 'NBA Basketball', live), row.format('01:00 am', '<i class="date-note">2027-01-02</i>', 'Other', ''))) + '</table>'
        day = dt.date(2027, 1, 1)
        rows = schedule.reair.parse_listing(page, day)
        tip = dt.datetime(2027, 1, 1, 19, 30, tzinfo=schedule.CENTRAL)
        with mock.patch.object(schedule.reair, 'fetch', side_effect=lambda d: rows if d == day else []):
            [(start, end)] = schedule.reair.listed('Game Mavericks at Rockets', tip)
        self.assertEqual((start.hour, start.minute, end - start), (22, 30, dt.timedelta(minutes=180)))
        nothing = lambda title, tip: []
        now = tip + dt.timedelta(hours=3)
        self.assertEqual(schedule.reair.choose('t', tip, now, tip, now, nothing)[0], now)
        self.assertIsNone(schedule.reair.choose('t', tip, tip, tip, now, nothing))

    def test_nothing_outside_the_window(self):
        later = schedule.now() + dt.timedelta(hours=2)
        schedule.write('schedule.json', schedule.parse(dict(events=[event('1', later, ['KFAA-TV'])])))
        self.assertFalse(schedule.step())


if __name__ == '__main__':
    unittest.main()
