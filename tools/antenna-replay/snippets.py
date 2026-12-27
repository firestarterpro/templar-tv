"""Cut the other-channel parts of a finished recording into labeled clips and log them.

    python snippets.py "Recordings/<folder>" [--publish <archive directory>]

Reads the folder's channels.jsonl, one line each time the channel changes:
    {"at": ISO time with offset, "part": file name, "bytes": size of that part then,
     "channel": "29.1" or null, "station": "KFAA" or null}
A line with no part (an app, HDMI or no signal) cuts nothing; a later line may name the same part again.
The game's channel is planned_channel in status.json, or the first line's if that is missing.
An optional guide.json ([{"channel", "start", "end", "title"}]) names what was airing.

Writes the clips and their list, clips.json, to <folder>/clips/ and, with --publish, copies the
clips to <archive>/Shows/Channel clips. See INTERFACES.md. Source files are only read.
"""
import argparse, json, os, re, shutil, subprocess as sp
from datetime import datetime, timedelta
from pathlib import Path

FLAGS = getattr(sp, 'CREATE_NO_WINDOW', 0)
PACKET = 188
SHORTEST = 5  # seconds; anything shorter is a channel flip, logged without a file
# The recording names only the starting channel, so going back to the game looks like any other unknown channel.
LONGEST_UNKNOWN = 20 * 60  # seconds
RESERVE = 20 * 1024 ** 3


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return default


def read_lines(path):
    return [json.loads(x) for x in path.read_text(encoding='utf-8-sig').splitlines() if x.strip()]


def part_path(folder, name):
    if Path(name).name != name or '\\' in name:
        raise ValueError('A part must be a file name inside the recording folder')
    return folder / name


def spans(folder, line, after):
    """(path, first byte, end byte or None for end of file) holding this channel."""
    start = line.get('bytes') or 0
    path = part_path(folder, line['part'])
    nxt = after if after and after.get('part') else None
    if nxt and nxt['part'] == line['part']:
        return [(path, start, nxt.get('bytes') or 0)]
    found = [(path, start, None)]
    if nxt and nxt.get('bytes'):
        found.append((part_path(folder, nxt['part']), 0, nxt['bytes']))
    return found


def parts(lines):
    """Lines that start something new: no pauses, and no repeat of a part after a pause."""
    found = []
    for line in lines:
        if not line.get('part'):
            continue
        if found and (found[-1]['part'], found[-1].get('channel')) == (line['part'], line.get('channel')):
            continue
        found.append(line)
    return found


def cut(pieces, target):
    """Stream-copy the byte ranges into one clip. Returns its seconds, or 0 if nothing playable."""
    pending = target.with_suffix('.part')
    proc = sp.Popen(['ffmpeg', '-v', 'quiet', '-nostdin', '-y', '-fflags', '+discardcorrupt', '-f', 'mpegts',
                     '-i', 'pipe:0', '-map', '0:v:0?', '-map', '0:a?', '-c', 'copy', '-f', 'mpegts', str(pending)],
                    stdin=sp.PIPE, creationflags=FLAGS)
    try:
        for path, start, end in pieces:
            if not path.is_file():
                continue
            start -= start % PACKET
            end = path.stat().st_size if end is None else end - end % PACKET
            with path.open('rb') as src:
                src.seek(start)
                left = end - start
                while left > 0 and (data := src.read(min(left, 1 << 20))):
                    proc.stdin.write(data)
                    left -= len(data)
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        proc.wait(timeout=600)
    seconds = duration(pending) if proc.returncode == 0 else 0
    if seconds >= SHORTEST:
        pending.replace(target)
    else:
        pending.unlink(missing_ok=True)
    return seconds


def duration(path):
    try:
        out = sp.check_output(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                              creationflags=FLAGS, timeout=120)
        return round(float(out), 1)
    except (sp.CalledProcessError, ValueError):
        return 0


def airing(guide, channel, start, end):
    """Title of the guide entry on this channel that overlaps the clip the most."""
    best, title = timedelta(0), None
    for entry in guide:
        if channel and entry.get('channel') == channel:
            overlap = min(end, datetime.fromisoformat(entry['end'])) - max(start, datetime.fromisoformat(entry['start']))
            if overlap > best:
                best, title = overlap, entry.get('title')
    return title


def clip_name(start, channel, station, title, seconds):
    """Templar TV reads "yyyy-mm-dd-hh-mm-ss-Words.ts" as a title and a start time."""
    minutes, rest = divmod(round(seconds), 60)
    length = f'{minutes}m{rest:02d}s' if minutes else f'{rest}s'
    words = ' '.join(x for x in (channel or 'Unknown channel', station, (title or '')[:60]) if x)
    words = re.sub(r'[^A-Za-z0-9.]+', '-', words).strip('-.')
    return f'{start:%Y-%m-%d-%H-%M-%S}-{words}-{length}.ts'


def publish_clip(clip, archive, reserve):
    """Copy into the Recorded Shows folder without ever overwriting."""
    base = Path(archive) / 'Shows' / 'Channel clips'
    base.mkdir(parents=True, exist_ok=True)
    dest = base / clip.name
    if dest.exists():
        if dest.stat().st_size != clip.stat().st_size:
            raise RuntimeError(f'A different file is already published as {dest.name}')
        return
    if shutil.disk_usage(base).free < clip.stat().st_size + reserve:
        raise RuntimeError('Publishing would cross the server free space reserve')
    stage = base / f'.{clip.name}.part'
    try:
        shutil.copyfile(clip, stage)
        os.link(stage, dest)
    finally:
        stage.unlink(missing_ok=True)


def split(folder, publish=None, reserve=RESERVE):
    folder = Path(folder).resolve()
    status = read_json(folder / 'status.json', {})
    if status.get('state', 'Recording').startswith(('Starting', 'Recording', 'Waiting', 'Paused')):
        raise ValueError('Wait for the recording to finish')
    lines = read_lines(folder / 'channels.jsonl')
    guide = read_json(folder / 'guide.json', [])
    planned = status.get('planned_channel')
    game = planned or (lines[0].get('channel') if lines else None)
    out = folder / 'clips'
    out.mkdir(exist_ok=True)
    clips = []
    lines = parts(lines)
    for index, line in enumerate(lines):
        channel = line.get('channel')
        is_game = channel is not None and channel == game or not planned and index == 0
        if is_game:
            continue
        after = lines[index + 1] if index + 1 < len(lines) else None
        pieces = spans(folder, line, after)
        start = datetime.fromisoformat(line['at'])
        work = out / f'clip-{index}.ts'
        seconds = cut(pieces, work)
        end = start + timedelta(seconds=seconds)
        title = airing(guide, channel, start, end)
        name, note = None, None
        if channel is None and seconds > LONGEST_UNKNOWN:
            work.unlink()
            note = 'Long stretch with no channel number, may be the game. Left in the recording'
        elif seconds >= SHORTEST:
            name = clip_name(start, channel, line.get('station'), title, seconds)
            work.replace(out / name)
            if publish:
                publish_clip(out / name, publish, reserve)
        else:
            note = 'Too short to keep' if seconds else 'No video was saved'
        clips.append(dict(channel=channel, station=line.get('station'),
                          start=start.isoformat(), end=end.isoformat(), seconds=seconds,
                          airing=title, file=name, note=note))
    (out / 'clips.json').write_text(json.dumps(clips, indent=2), encoding='utf8')
    return clips


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('folder')
    cli.add_argument('--publish', help='archive directory that holds the Shows folder (ANTENNA_ARCHIVE)')
    a = cli.parse_args()
    if not (Path(a.folder) / 'channels.jsonl').exists():
        print('No channel changes were logged for this recording')
    else:
        for c in split(a.folder, publish=a.publish):
            print(c['start'], c['channel'] or 'unknown', f"{c['seconds']}s", c['file'] or c['note'])
