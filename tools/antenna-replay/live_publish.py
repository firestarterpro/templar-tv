"""Show a recording in Jellyfin while it is still being made.

    python3 live_publish.py "<recording folder>" [--watch]

Hard-links Replay.ts (and Replay-2.ts, ... after channel changes) into ANTENNA_ARCHIVE/Games or /Shows.
It is the same file under a second name, so it keeps growing there, nothing is copied, and the name and
watch position stay when the recording ends. Do not also run server_save.py for a linked recording.

A small .nfo file beside each link gives Jellyfin a readable title, such as "Suns at Mavericks, Dec 26,
KFAA 29.1". File names stay as they are, because watch positions hang on them.

It only reads the recording (and lets others read the file). It never copies: if a link is not possible,
because the two folders are on different filesystems, it stops and says so.
"""
import argparse, datetime as dt, json, os, re, stat, sys, time
from xml.sax.saxutils import escape
from pathlib import Path
from sports import game_key

# Jellyfin measures a file when it first sees it, so wait until there is something to measure.
MIN_BYTES = 20 * 1024 ** 2
# The recorder replaces status.json every second or so. Silence this long means it is gone.
STALE = 600
PART = re.compile(r'Replay(?:-([2-9]|[1-9][0-9]+))?\.ts')


def destination(folder, part, archive):
    title = folder.name[20:]
    if title.lower().startswith('game '):
        group, name = 'Games', game_key(folder)
    else:
        group, name = 'Shows', re.sub('[^A-Za-z0-9._-]+', '-', folder.name)
    if part > 1:
        name += f'-part-{part}'
    return archive / group / (name + '.ts')


STATIONS = {'29.1': 'KFAA', '5.1': 'NBC', '8.1': 'ABC', '8.8': 'ABC'}


def readable(folder, part=1):
    """The title Jellyfin shows."""
    day = dt.date.fromisoformat(folder.name[:10])
    try:
        channel = json.loads((folder / 'status.json').read_text(encoding='utf-8-sig')).get('planned_channel')
    except (OSError, ValueError):
        channel = None
    title = re.sub('^Game ', '', folder.name[20:], flags=re.I)
    where = f"{STATIONS.get(channel, 'Channel')} {channel}" if channel and part == 1 else None
    return ', '.join(filter(None, [title, f'{day:%b} {day.day}', where, f'part {part}' if part > 1 else None]))


def write_title(dest, title):
    """Never replaces one that is there, and never gets in the way of the recording."""
    try:
        with open(dest.with_suffix('.nfo'), 'x', encoding='utf8') as f:
            f.write(f'<?xml version="1.0" encoding="utf-8"?>\n<movie>\n  <title>{escape(title)}</title>\n</movie>\n')
        dest.with_suffix('.nfo').chmod(0o644)
    except OSError:
        pass


def link(source, dest):
    """Give source the second name dest. True when it is new, False when it was there already."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() or dest.is_symlink():
        if dest.exists() and os.path.samefile(source, dest):
            return False
        raise RuntimeError(f'{dest.name} already holds a different file. Nothing was changed.')
    if source.stat().st_dev != dest.parent.stat().st_dev:
        raise RuntimeError('The recording and the Sports library are on different filesystems, so they cannot '
                           'share one file. Set ANTENNA_LIBRARY to a folder on the same disk as ANTENNA_ARCHIVE.')
    mode = source.stat().st_mode
    if not mode & stat.S_IROTH:
        source.chmod(mode | stat.S_IRGRP | stat.S_IROTH)
    os.link(source, dest)
    return True


def publish(folder, archive, minimum=MIN_BYTES, first_part=False):
    """Link every replay part that is big enough. Returns the names newly linked."""
    new = []
    for source in sorted(folder.glob('Replay*.ts')):
        match = PART.fullmatch(source.name)
        if not match or first_part and match[1] or source.stat().st_size < minimum:
            continue
        dest = destination(folder, int(match[1] or 1), archive)
        if not dest.exists():
            try:
                title = readable(folder, int(match[1] or 1))
            except ValueError:
                title = dest.stem
            dest.parent.mkdir(parents=True, exist_ok=True)
            write_title(dest, title)
        if link(source, dest):
            new.append(dest)
    return new


def finished(folder):
    path = folder / 'status.json'
    try:
        state = json.loads(path.read_text(encoding='utf-8-sig'))['state'].split(' | ')[0]
        age = time.time() - path.stat().st_mtime
    except (OSError, ValueError, KeyError):
        # Not written yet, or caught mid-replace. A folder that never gets one is given up on.
        return time.time() - folder.stat().st_mtime > STALE
    return not state.startswith(('Starting', 'Recording', 'Waiting', 'Paused')) or age > STALE


def run(folder, archive, watch=False, pause=5, first_part=False):
    while True:
        done = finished(folder)
        # A finished short recording is published however small it is.
        for dest in publish(folder, archive, 188 * 1000 if done else MIN_BYTES, first_part):
            print('In the library:', dest, flush=True)
        if done or not watch:
            return
        time.sleep(pause)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--watch', action='store_true', help='keep going until the recording ends')
    p.add_argument('--first-part', action='store_true', help='leave out the parts made by channel changes')
    a = p.parse_args()
    root = os.getenv('ANTENNA_ARCHIVE', '')
    if not Path(root).is_absolute() or not Path(root).is_dir():
        sys.exit('Set ANTENNA_ARCHIVE to the Jellyfin Sports folder')
    try:
        run(a.folder.resolve(), Path(root), a.watch, first_part=a.first_part)
    except (RuntimeError, ValueError, OSError) as e:
        sys.exit(str(e))
