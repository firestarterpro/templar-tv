import json, sys, tempfile, threading, time, unittest
from pathlib import Path
import watch_live as w


def here(script, *args):
    """Run the server half on this machine instead of over ssh."""
    return [sys.executable, '-c', script, *map(str, args)]


class WatchLive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def recording(self, name, state, data=b'abc'):
        folder = self.root / name
        folder.mkdir()
        (folder / 'status.json').write_text(json.dumps({'state': state}))
        (folder / 'Replay.ts').write_bytes(data)
        return folder

    def test_picks_the_one_recording_now_over_a_newer_name(self):
        self.recording('2026-01-01 10-00-00 Game A at B', 'Recording')
        self.recording('2026-01-02 10-00-00 Game C at D', 'Timer ended')
        found = w.find(here, self.root)
        self.assertEqual((found['folder'], found['live']), ('2026-01-01 10-00-00 Game A at B', True))
        self.assertEqual(w.find(here, self.root, 'c at d')['live'], False)
        self.assertIsNone(w.find(here, self.root, part=2))

    def test_keeps_up_until_the_recording_ends_and_resumes(self):
        folder = self.recording('2026-01-01 10-00-00 Game A at B', 'Recording', b'a' * 1000)
        target = self.root / 'copy.ts'
        target.write_bytes(b'a' * 400)
        opened = []

        def record():
            time.sleep(1.5)
            with (folder / 'Replay.ts').open('ab') as f:
                f.write(b'b' * 500)
            (folder / 'status.json').write_text(json.dumps({'state': 'Timer ended'}))

        t = threading.Thread(target=record)
        t.start()
        w.copy(here, folder / 'Replay.ts', target, 1e9, lambda: opened.append(1), start_bytes=900, pause=0)
        t.join()
        self.assertEqual(target.read_bytes(), b'a' * 1000 + b'b' * 500)
        self.assertEqual(opened, [1])


if __name__ == '__main__':
    unittest.main()
