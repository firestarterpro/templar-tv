import json, os, tempfile, unittest
from pathlib import Path
import live_publish as lp


class LivePublish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.archive = root / 'Sports'
        self.archive.mkdir()
        self.folder = root / '2026-01-31 19-05-00 Game Away at Home'
        self.folder.mkdir()
        self.replay = self.folder / 'Replay.ts'
        self.replay.write_bytes(b'G' * 1000)
        self.dest = self.archive / 'Games' / '2026-01-31-19-05-00-Game-Away-at-Home.ts'

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, text):
        (self.folder / 'status.json').write_text(json.dumps({'state': text}))

    def test_the_library_file_grows_with_the_recording(self):
        self.assertEqual(lp.publish(self.folder, self.archive, 100), [self.dest])
        with self.replay.open('ab') as f:
            f.write(b'G' * 500)
        self.assertEqual(self.dest.stat().st_size, 1500)
        self.assertEqual(lp.publish(self.folder, self.archive, 100), [])

    def test_waits_until_there_is_enough(self):
        self.assertEqual(lp.publish(self.folder, self.archive, 2000), [])
        self.assertFalse(self.dest.exists())

    def test_later_parts_get_their_own_name(self):
        (self.folder / 'Replay-2.ts').write_bytes(b'G' * 1000)
        names = [p.name for p in lp.publish(self.folder, self.archive, 100)]
        self.assertIn('2026-01-31-19-05-00-Game-Away-at-Home-part-2.ts', names)
        self.assertEqual(len(names), 2)

    def test_never_replaces_another_file(self):
        self.dest.parent.mkdir()
        self.dest.write_bytes(b'other')
        with self.assertRaises(RuntimeError):
            lp.publish(self.folder, self.archive, 100)
        self.assertEqual(self.dest.read_bytes(), b'other')

    def test_knows_when_the_recording_ended(self):
        self.state('Recording | Possible gap in replay')
        self.assertFalse(lp.finished(self.folder))
        self.state('Timer ended')
        self.assertTrue(lp.finished(self.folder))
        self.state('Recording')
        os.utime(self.folder / 'status.json', (0, 0))
        self.assertTrue(lp.finished(self.folder))


if __name__ == '__main__':
    unittest.main()
