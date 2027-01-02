"""Move an older game to the archive drive, leaving a link in its place so it still plays.

    python3 archive.py "<file in the Sports library>"
    python3 archive.py --low-space [GB]     the oldest game, when less than this is free (40)
    python3 archive.py --restore "<file>"   put the kept original back in place of the link

Steps: copy to the drive, compare SHA-256 with the original, then swap the file for a relative link in one
step. The original stays beside it as .<name>.original until someone removes it, so space is only freed
then. Nothing on the drive is ever replaced.

Settings (environment):
  ANTENNA_ARCHIVE     the Sports library folder.
  ANTENNA_DRIVE       the games folder on the drive, as the server writes to it.
  ANTENNA_DRIVE_VIEW  the same folder as seen beside the library (<library>/../.archive). The link points
                      there, so that it works on the server and inside the Jellyfin container.
  ANTENNA_DRIVE_MODE  command that makes the drive writable and read-only again, given rw or ro.
"""
import argparse, hashlib, os, shlex, shutil, subprocess as sp, sys, time
from pathlib import Path

RESERVE = 50 * 1024 ** 3        # left free on the drive for the backups that share it
SETTLED = 24 * 3600             # a file changed more recently may still be recording


def checksum(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def original(path):
    return path.with_name(f'.{path.name}.original')


def mode(value):
    command = os.getenv('ANTENNA_DRIVE_MODE')
    if command:
        sp.run([*shlex.split(command), value], check=True)


def backup_running():
    if os.name == 'nt':
        return False
    state = sp.run(['systemctl', 'is-active', 'kopia-usb.service'], stdout=sp.PIPE, text=True).stdout.strip()
    return state in ('active', 'activating', 'deactivating')


def archive(path, drive, view, settled=SETTLED):
    path = Path(path).absolute()
    copy = drive / path.name
    if path.is_symlink() or not path.is_file():
        raise RuntimeError('not a plain file, or archived already')
    if time.time() - path.stat().st_mtime < settled:
        raise RuntimeError('changed in the last day, so it may still be recording')
    if original(path).exists() or copy.exists():
        raise RuntimeError('a copy or a kept original exists already, look at it first')
    if not view.is_dir() or not drive.is_dir():
        raise RuntimeError('the archive drive is not there')
    if backup_running():
        raise RuntimeError('the backup is using the drive, try later')
    size = path.stat().st_size
    if shutil.disk_usage(drive).free < size + RESERVE:
        raise RuntimeError('the drive is nearly full')
    part = drive / f'.{path.name}.part'
    mode('rw')
    try:
        with open(path, 'rb') as a, open(part, 'wb') as b:
            shutil.copyfileobj(a, b, 1 << 22)
            b.flush()
            os.fsync(b.fileno())
        if checksum(part) != checksum(path):
            part.unlink()
            raise RuntimeError('the copy did not match and was removed, the original is untouched')
        part.rename(copy)
    finally:
        mode('ro')
    seen = view / path.name
    if not seen.is_file() or seen.stat().st_size != size:
        raise RuntimeError('the copy cannot be seen beside the library, the original is untouched')
    link = path.with_name(f'.{path.name}.link')
    link.symlink_to(os.path.relpath(seen, path.parent))
    os.link(path, original(path))
    os.replace(link, path)      # one step: there is always a playable file under this name
    return copy


def restore(path):
    path = Path(path).absolute()
    if not path.is_symlink() or not original(path).is_file():
        raise RuntimeError('there is no kept original to put back')
    os.replace(original(path), path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('file', nargs='?')
    p.add_argument('--restore', action='store_true')
    p.add_argument('--low-space', type=float, nargs='?', const=40, metavar='GB')
    p.add_argument('--now', action='store_true', help='also a file changed in the last day (for tests)')
    a = p.parse_args()
    library = Path(os.environ['ANTENNA_ARCHIVE'])
    drive = Path(os.environ['ANTENNA_DRIVE'])
    view = Path(os.getenv('ANTENNA_DRIVE_VIEW') or library.parent / '.archive')
    if a.file and a.restore:
        restore(a.file)
        print('Original back in place:', a.file)
    elif a.file:
        print('Archived:', archive(a.file, drive, view, 0 if a.now else SETTLED))
    elif a.low_space:
        # Kept originals still take their space, so one game a run until they are being removed.
        if shutil.disk_usage(library).free / 1e9 >= a.low_space:
            print('Enough space, nothing to do')
            return
        old = [f for f in sorted((library / 'Games').glob('*.ts')) if not f.is_symlink()]
        if not old:
            raise RuntimeError('space is low and there is no game left to archive')
        print('Archived:', archive(old[0], drive, view))
    else:
        p.error('Give a file or --low-space')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, KeyError, sp.CalledProcessError) as e:
        sys.exit(f'{type(e).__name__}: {e}')