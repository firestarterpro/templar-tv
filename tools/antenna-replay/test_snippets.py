"""python -m unittest test_snippets  (needs ffmpeg and ffprobe; synthetic video only)"""
import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import snippets

START = datetime.fromisoformat('2026-12-26T19:00:00-06:00')


def video(path, seconds):
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-f', 'lavfi', '-i', f'testsrc=size=160x90:rate=30:duration={seconds}',
                    '-f', 'lavfi', '-i', f'sine=duration={seconds}', '-c:v', 'mpeg2video', '-c:a', 'ac3',
                    '-f', 'mpegts', str(path)], check=True)


def line(offset, part, channel, station=None, size=0, **extra):
    return dict(at=(START + timedelta(seconds=offset)).isoformat(), part=part, bytes=size,
                channel=channel, station=station, **extra)


class SnippetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.TemporaryDirectory()
        cls.long, cls.short = Path(cls.media.name, 'long.ts'), Path(cls.media.name, 'short.ts')
        video(cls.long, 8)
        video(cls.short, 2)

    @classmethod
    def tearDownClass(cls):
        cls.media.cleanup()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / 'library' / '2026-12-26 19-00-00 Game A at B'
        self.folder.mkdir(parents=True)
        self.status(state='Timer ended', planned_channel='29.1')

    def status(self, **fields):
        (self.folder / 'status.json').write_text(json.dumps(fields), encoding='utf8')

    def part(self, name, source):
        (self.folder / name).write_bytes(source.read_bytes())

    def channels(self, *lines):
        (self.folder / 'channels.jsonl').write_text(''.join(json.dumps(x) + '\n' for x in lines), encoding='utf8')

    def standard(self):
        for name, source in (('Recording.ts', self.long), ('Recording-2.ts', self.long), ('Recording-3.ts', self.long)):
            self.part(name, source)
        self.channels(line(0, 'Recording.ts', '29.1', 'KFAA'), line(600, 'Recording-2.ts', '5.1', 'KXAS'), line(700, 'Recording-3.ts', '29.1', 'KFAA'))

    def test_only_other_channels_become_clips(self):
        self.standard()
        clips = snippets.split(self.folder)
        self.assertEqual([c['channel'] for c in clips], ['5.1'])
        clip = clips[0]
        self.assertEqual(clip['file'], '2026-12-26-19-10-00-5.1-KXAS-8s.ts')
        self.assertAlmostEqual(clip['seconds'], 8, delta=1)
        self.assertEqual(clip['start'], '2026-12-26T19:10:00-06:00')
        self.assertTrue((self.folder / 'clips' / clip['file']).stat().st_size > 1000)

    def test_game_channel_comes_from_status_not_first_line(self):
        self.status(state='Timer ended', planned_channel='5.1')
        self.standard()
        self.assertEqual([c['channel'] for c in snippets.split(self.folder)], ['29.1', '29.1'])

    def test_first_line_is_the_game_when_no_planned_channel(self):
        self.status(state='Timer ended')
        self.standard()
        self.assertEqual([c['channel'] for c in snippets.split(self.folder)], ['5.1'])

    def test_offsets_inside_one_file(self):
        self.part('Recording.ts', self.long)
        size = self.long.stat().st_size
        self.channels(line(0, 'Recording.ts', '29.1'), line(4, 'Recording.ts', '5.1', size=size // 2))
        clip, = snippets.split(self.folder)
        self.assertLess(clip['seconds'], 6)
        self.assertGreater(clip['seconds'], 2)

    def test_leaving_the_antenna_cuts_nothing(self):
        self.part('Recording.ts', self.long)
        self.part('Recording-2.ts', self.long)
        self.channels(line(0, 'Recording.ts', '29.1'), line(10, 'Recording-2.ts', '5.1'), line(20, None, None, source='not_antenna'))
        self.assertEqual([c['channel'] for c in snippets.split(self.folder)], ['5.1'])

    def test_a_pause_and_return_makes_one_clip_not_two(self):
        self.part('Recording.ts', self.long)
        self.part('Recording-2.ts', self.long)
        self.channels(line(0, 'Recording.ts', '29.1'), line(10, 'Recording-2.ts', None),
                      line(20, None, None, source='no_signal'),
                      line(30, 'Recording-2.ts', None, size=self.long.stat().st_size // 2))
        clip, = snippets.split(self.folder)
        self.assertEqual(clip['file'], '2026-12-26-19-00-10-Unknown-channel-8s.ts')

    def test_a_long_unknown_stretch_is_left_in_the_recording(self):
        self.part('Recording.ts', self.long)
        self.part('Recording-2.ts', self.long)
        self.channels(line(0, 'Recording.ts', '29.1'), line(10, 'Recording-2.ts', None))
        with mock.patch.object(snippets, 'LONGEST_UNKNOWN', 6):
            clip, = snippets.split(self.folder)
        self.assertIsNone(clip['file'])
        self.assertIn('may be the game', clip['note'])
        self.assertEqual(list((self.folder / 'clips').glob('*.ts')), [])

    def test_quick_flips_are_logged_without_a_file(self):
        self.part('Recording.ts', self.long)
        self.part('Recording-2.ts', self.short)
        self.channels(line(0, 'Recording.ts', '29.1'), line(10, 'Recording-2.ts', '8.1'))
        clip, = snippets.split(self.folder)
        self.assertIsNone(clip['file'])
        self.assertEqual(clip['note'], 'Too short to keep')

    def test_missing_part_is_logged_not_fatal(self):
        self.part('Recording.ts', self.long)
        self.channels(line(0, 'Recording.ts', '29.1'), line(10, 'gone.ts', '8.1'))
        clip, = snippets.split(self.folder)
        self.assertEqual(clip['note'], 'No video was saved')

    def test_guide_title_is_used(self):
        self.standard()
        (self.folder / 'guide.json').write_text(json.dumps([
            dict(channel='5.1', start=START.isoformat(), end=(START + timedelta(hours=1)).isoformat(), title='Evening News: Late')]),
            encoding='utf8')
        clip, = snippets.split(self.folder)
        self.assertEqual(clip['airing'], 'Evening News: Late')
        self.assertEqual(clip['file'], '2026-12-26-19-10-00-5.1-KXAS-Evening-News-Late-8s.ts')

    def test_rerun_and_publish_neither_duplicate_nor_overwrite(self):
        self.standard()
        archive = self.root / 'archive'
        snippets.split(self.folder, publish=archive, reserve=0)
        clips = snippets.split(self.folder, publish=archive, reserve=0)
        published = list((archive / 'Shows' / 'Channel clips').iterdir())
        self.assertEqual([p.name for p in published], [clips[0]['file']])
        self.assertEqual(json.loads((self.folder / 'clips' / 'clips.json').read_text(encoding='utf8')), clips)
        published[0].write_bytes(b'someone else')
        with self.assertRaises(RuntimeError):
            snippets.split(self.folder, publish=archive, reserve=0)
        self.assertEqual(published[0].read_bytes(), b'someone else')

    def test_refuses_a_running_recording(self):
        self.standard()
        self.status(state='Paused, not antenna', planned_channel='29.1')
        with self.assertRaises(ValueError):
            snippets.split(self.folder)

    def test_part_names_cannot_leave_the_folder(self):
        self.channels(line(0, 'Recording.ts', '29.1'), line(10, '../x.ts', '5.1'))
        with self.assertRaises(ValueError):
            snippets.split(self.folder)


if __name__ == '__main__':
    unittest.main()
