"""python test_archive.py    The move to the archive drive, with plain folders. Needs symlinks (not Windows)."""
import os, tempfile, unittest
from pathlib import Path
import archive as a


@unittest.skipIf(os.name == 'nt', 'needs symlinks')
class Archive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.games, self.drive = root / 'Library/Games', root / '.archive'
        self.games.mkdir(parents=True)
        self.drive.mkdir()
        self.file = self.games / 'x.ts'
        self.file.write_bytes(b'game')
        a.RESERVE, a.backup_running = 0, lambda: False

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, settled=0):
        return a.archive(self.file, self.drive, self.drive, settled)

    def test_swap_and_restore(self):
        self.go()
        self.assertEqual(os.readlink(self.file), '../../.archive/x.ts')
        self.assertEqual(self.file.read_bytes(), b'game')
        self.assertEqual(a.original(self.file).read_bytes(), b'game')
        a.restore(self.file)
        self.assertFalse(self.file.is_symlink())
        with self.assertRaises(RuntimeError):       # the copy on the drive is never replaced
            self.go()

    def test_refusals_leave_the_file_alone(self):
        with self.assertRaises(RuntimeError):
            self.go(settled=3600)
        a.backup_running = lambda: True
        with self.assertRaises(RuntimeError):
            self.go()
        a.backup_running = lambda: False
        real, a.checksum = a.checksum, lambda p: str(p)
        try:
            with self.assertRaises(RuntimeError):
                self.go()
        finally:
            a.checksum = real
        self.assertFalse(self.file.is_symlink())
        self.assertEqual(list(self.drive.iterdir()), [])


if __name__ == '__main__':
    unittest.main()