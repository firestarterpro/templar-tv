"""Tune the TV to an antenna channel and record it. Runs in the foreground until the recording ends.

python record_channel.py --channel 29.1 --minutes 180 --title "Game Away at Home"
python record_channel.py --learn 5.1     save the picture of the channel now highlighted in the Guide
python record_channel.py --map           save the order of the whole Guide, so that channels are found fast

--channel defaults to ANTENNA_PLANNED_CHANNEL. The other settings are those of capture.py, plus
ANTENNA_TILES (folder with the learned pictures, default: tiles beside this file).
As soon as the recording folder exists, its path is printed on a line starting with "folder: ".

Exit codes: 0 finished as planned, 1 unexpected error, 2 wrong arguments, 3 could not reach the TV,
4 TV in use, left alone, 5 could not tune, 6 already recording, 7 stopped early, 8 tuned but nothing was saved.
"""
import argparse, datetime as dt, json, os, re, signal, subprocess as sp, sys, threading, time
from pathlib import Path
import capture, recorder

OK, ERROR, USAGE, NO_TV, IN_USE, NO_TUNE, BUSY, EARLY, EMPTY = range(9)
TILES = Path(os.getenv('ANTENNA_TILES') or Path(__file__).resolve().parent / 'tiles')
QUIET = 20 * 60          # seconds without a button press before the TV counts as free
BOX = (104, 252, 552, 700)   # the highlighted channel's tile on the TV's 1920x1080 Guide
GUIDE, SELECT, UP, DOWN, WAKE, HOME = 172, 23, 19, 20, 224, 3
LIVE = 'com.amazon.tv.livetv'
HOMES = ('com.amazon.tv.launcher', 'com.amazon.firehomestarter')     # besides the one the TV names itself


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def say(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def lock():
    """Hold the library's lock until this process ends."""
    capture.LIBRARY.mkdir(parents=True, exist_ok=True)
    f = open(capture.LIBRARY / 'recorder.lock', 'a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Stop(BUSY, 'another recording holds the lock')
    # Recorders started another way do not take the lock.
    for s in capture.LIBRARY.glob('*/status.json'):
        try:
            if time.time() - s.stat().st_mtime < 60 and json.loads(s.read_text(encoding='utf8'))['state'].startswith(('Starting', 'Recording', 'Paused', 'Waiting')):
                raise Stop(BUSY, 'another recording is running')
        except (OSError, ValueError, KeyError):
            pass
    return f


def write_job(job, title, channel, end):
    """Describe this recording in jobs/<id>.json, unless whoever started it already did."""
    path = capture.LIBRARY / 'jobs' / f'{job}.json'
    if path.exists():
        return
    path.parent.mkdir(exist_ok=True)
    iso = lambda t: dt.datetime.fromtimestamp(t).astimezone().isoformat(timespec='seconds')
    new = path.with_suffix('.tmp')
    new.write_text(json.dumps(dict(id=job, title=title, channel=channel, start=iso(time.time()), end=iso(end),
                                   requested_by='record_channel'), indent=2), encoding='utf8')
    new.replace(path)


def waiting(job, channel, why=None):
    """Note in jobs/<id>.waiting that the TV is in use, for watch.py. Without a reason, remove the note."""
    path = capture.LIBRARY / 'jobs' / f'{job}.waiting'
    if why is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(exist_ok=True)
    new = path.with_suffix('.tmp')
    new.write_text(json.dumps(dict(at=dt.datetime.now().astimezone().isoformat(timespec='seconds'), channel=channel, reason=why)), encoding='utf8')
    new.replace(path)


def reach():
    for _ in range(4):
        try:
            serial = recorder.remote('getprop ro.serialno')
            break
        except Exception:
            # The TV takes one connection at a time and can be slow to free the last one.
            for args in (['adb', 'disconnect', recorder.TV], ['adb', 'connect', recorder.TV]):
                try:
                    recorder.cmd(args, 16)
                except Exception:
                    pass
            time.sleep(3)
    else:
        raise Stop(NO_TV, 'the TV does not answer')
    if serial != recorder.SERIAL:
        raise Stop(NO_TV, 'the TV serial did not match')
    try:
        recorder.find_usb()
    except RuntimeError as e:
        raise Stop(NO_TV, str(e))


def ours(set_now=False):
    """When a recorder last pressed a button, so that it is not mistaken for a person."""
    p = capture.LIBRARY / 'last-key'
    try:
        if set_now:
            p.write_text(str(time.time()))
        return float(p.read_text())
    except (OSError, ValueError):
        return 0.0


def app_in(text):
    """The package in front, from dumpsys window."""
    m = re.search(r'mCurrentFocus=.*?([\w.]+)/', text)
    return m[1] if m else ''


def playing():
    """Apps other than live TV that are playing something."""
    found, app = set(), ''
    for line in recorder.remote('dumpsys media_session').splitlines():
        if m := re.search(r'package=([\w.]+)', line):
            app = m[1]
        if re.search(r'state=PlaybackState \{state=(3|PLAYING)\b', line) and app != LIVE:
            found.add(app or 'an app')
    return found


def in_use(game=False):
    """A reason to leave the TV alone, or None. An HDMI input has a package of its own, so it is never taken. A TV left alone on a screensaver is free, and for a game so is one left on Home."""
    t = recorder.remote("dumpsys power | grep -E 'mWakefulness=|mLastUserActivityTime='; dumpsys window | grep mCurrentFocus")
    saver = 'mWakefulness=Dreaming' in t
    if 'mWakefulness=Awake' not in t and not saver:
        return None
    m = re.search(r'mLastUserActivityTime=\d+ \((\d+) ms', t)
    quiet = int(m[1]) / 1000 if m else 0
    app = app_in(t)
    if saver or app != LIVE:
        front = 'a screensaver' if saver else app or 'an unknown screen'
        away = f'the TV is on and not showing the antenna, in front: {front}'
        if not saver:
            if not game:
                return away
            home = recorder.remote('cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME')
            if app not in HOMES and not (app and f'{app}/' in home):
                return away
        if on := playing():
            return f'{away}, playing: {", ".join(sorted(on))}'
        if quiet < QUIET:
            return f'{away}, last button {quiet / 60:.0f} minutes ago'
        return None
    if quiet < QUIET and time.time() - quiet > ours() + 20:
        return f'someone pressed a button {quiet / 60:.0f} minutes ago'


def key(n, wait, times=1):
    """Press a button. Each command takes the TV about 2 seconds, so presses of one button go in one command."""
    ours(True)
    recorder.remote('input keyevent' + f' {n}' * times)
    ours(True)
    time.sleep(wait)


def focus():
    return recorder.remote('dumpsys window | grep mCurrentFocus')


def tile():
    png = sp.run(recorder.ADB + ['exec-out', 'screencap -p'], stdin=sp.DEVNULL, stdout=sp.PIPE, timeout=20, creationflags=recorder.FLAGS).stdout
    raw = sp.run(['ffmpeg', '-v', 'error', '-i', '-', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], input=png, stdout=sp.PIPE,
                 timeout=20, creationflags=recorder.FLAGS).stdout
    if len(raw) != 1920 * 1080:
        return b''
    x0, x1, y0, y1 = BOX
    return b''.join(raw[y * 1920 + x0:y * 1920 + x1] for y in range(y0, y1))


def same(a, b, strip=12):
    """Whether two tiles show the same channel. Compared in strips, because two channels of one
    network share the logo and differ only in the small number below it (8.1 and 8.8)."""
    size = (BOX[1] - BOX[0]) * strip
    return len(a) == len(b) > 0 and all(
        sum(abs(x - y) for x, y in zip(a[i:i + size], b[i:i + size])) / len(a[i:i + size]) < 1.5
        for i in range(0, len(a), size))


def order():
    """The pictures of all Guide rows from top to bottom, as saved by --map."""
    return [p.read_bytes() for p in sorted((TILES / 'guide').glob('*.gray'))]


def jump(picture):
    """Go straight to the channel with the saved order. True when it is highlighted."""
    rows = order()
    there = [i for i, r in enumerate(rows) if same(r, picture)]
    for _ in range(6):       # the Guide can drop presses, so look where it is and correct
        now = tile()
        if same(now, picture):
            return True
        here = [i for i, r in enumerate(rows) if same(r, now)]
        if not here or not there:
            return False
        # Favourites are listed twice, on top and in their usual place. Try the nearest pair, around the end too.
        n = min((t - h + around for h in here for t in there for around in (-len(rows), 0, len(rows))), key=abs)
        key(DOWN if n > 0 else UP, 2, min(abs(n), 20))
    return False


def map_guide(most=150):
    """Save every row's picture, starting at the highlighted one, until the first two come round again."""
    seen = [tile()]
    while len(seen) < most:
        key(DOWN, 1.5)
        seen.append(tile())
        if len(seen) > 4 and same(seen[-2], seen[0]) and same(seen[-1], seen[1]):
            break
    else:
        raise Stop(NO_TUNE, 'the Guide did not come round')
    folder = TILES / 'guide'
    folder.mkdir(parents=True, exist_ok=True)
    for i, picture in enumerate(seen[:-2]):
        (folder / f'{i:03}.gray').write_bytes(picture)
    for old in sorted(folder.glob('*.gray'))[len(seen) - 2:]:
        old.unlink()
    return len(seen) - 2


def open_live():
    """Bring Live TV to the front with the remote's buttons. The TV refuses to have it started any other way."""
    if 'mWakefulness=Awake' not in recorder.remote('dumpsys power | grep mWakefulness='):
        key(WAKE, 8)
    for buttons in ((), (GUIDE,), (GUIDE,), (HOME, GUIDE)):
        for b in buttons:
            key(b, 5)
        if LIVE in focus():
            return
    raise Stop(NO_TUNE, 'the Guide button did not open Live TV')


def highlight(picture, rows=80, fast=True):
    """Open the Guide and move to the channel. Truthy only when its picture is recognised,
    'tuned' when the Guide opened on it.

    The Guide opens on the channel that is tuned, and the list wraps around at both ends.
    Favourites sit together, so look close by first."""
    key(GUIDE, 3)       # also when it is open already: this goes back to the tuned channel
    for _ in range(15):
        if 'GuideActivity' in focus():
            break
        time.sleep(2)
    for _ in range(3):      # a busy TV can take several seconds to draw the Guide
        now = tile()
        if same(now, picture):
            return 'tuned'
        time.sleep(1)
    if fast:
        try:
            if jump(picture):
                return True
        except Exception as e:      # a shortcut must never cost the recording
            say('jump failed:', type(e).__name__)
        key(GUIDE, 3)       # back to the tuned channel, then search row by row
    now = tile()
    for step, most in ((UP, 12), (DOWN, rows), (UP, rows)):
        repeats = 0
        for _ in range(most):
            key(step, 1.5)
            last, now = now, tile()
            if same(now, picture):
                return True
            repeats = repeats + 1 if same(now, last) else 0
            if repeats == 3:        # the end of the list. Neighbours can look alike, so one is not enough.
                break
    return False


def tune(channel, fast=True):
    """Leave the channel highlighted in the Guide. The recorder presses Select once it is ready."""
    try:
        picture = (TILES / f'{channel}.gray').read_bytes()
    except OSError:
        raise Stop(NO_TUNE, f'no picture of channel {channel} yet, use --learn')
    open_live()
    if found := highlight(picture, fast=fast):
        if found != 'tuned':
            return
        # Leave the channel first, so that choosing it starts a fresh buffer.
        key(DOWN, 2)
        if same(tile(), picture):       # last in the list
            key(UP, 2)
        key(SELECT, 10)
        if highlight(picture, fast=fast):
            return
    raise Stop(NO_TUNE, f'channel {channel} not found in the Guide')


def run(channel, minutes, title, stop, job=None):
    held = lock()
    reach()
    why = in_use(title.startswith('Game '))
    if job:
        waiting(job, channel, why)
    if why:
        raise Stop(IN_USE, why)
    end, shown = time.time() + minutes * 60, [None, 0, '']
    if job:
        write_job(job, title, channel, end)

    def report(state, path, d):
        if shown[0] != path.parent:
            shown[0] = path.parent
            print(f'folder: {path.parent}', flush=True)
        if state == 'Recording' and shown[2] in ('', 'Starting'):
            ours(True)      # the recorder pressed Select itself
        if state != shown[2] or time.time() - shown[1] > 300:
            shown[1:] = [time.time(), state]
            say(state, d['elapsed'], 's', d['bytes'], 'bytes, stalls', d['stalls'], 'gaps', d['gaps'])

    for turn in range(3):       # only a start that saved nothing is tried again
        try:
            tune(channel, fast=turn == 0)       # the saved Guide order gets one chance
        except Exception as e:
            if turn:
                raise
            say('first try:', type(e).__name__, e)
            continue
        say(f'{channel} highlighted')
        folder = capture.record(title, max(60, int(end - time.time())), stop=stop, report=report, join=0, key=SELECT, planned_channel=channel, job=job)
        s = json.loads((folder / 'status.json').read_text(encoding='utf8'))
        if s['bytes'] or stop.is_set():
            break
    held.close()
    if s['state'].startswith('Timer ended'):
        return OK
    raise Stop(EARLY if s['bytes'] else EMPTY, s['state'])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--channel', default=os.getenv('ANTENNA_PLANNED_CHANNEL'))
    p.add_argument('--minutes', type=int)
    p.add_argument('--title')
    p.add_argument('--job', help='id of the job whose control file may move the end or stop it')
    p.add_argument('--learn', metavar='CHANNEL')
    p.add_argument('--map', action='store_true')
    a = p.parse_args()
    number = a.learn or a.channel or ''
    if not a.map and not re.fullmatch(r'\d{1,2}\.\d{1,2}', number):
        p.error('Give a channel such as 29.1')
    if a.job and not re.fullmatch(r'[\w.-]+', a.job):
        p.error('Give a plain job id')
    if not a.learn and not a.map and (not a.title or not a.minutes or not 1 <= a.minutes <= 480):
        p.error('Give a title and 1 to 480 minutes')
    stop = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: stop.set())
    try:
        if a.map:
            reach()
            if why := in_use():
                raise Stop(IN_USE, why)
            open_live()
            key(GUIDE, 5)
            say('rows saved:', map_guide())
            return OK
        if a.learn:
            reach()
            if 'GuideActivity' not in focus() or not (now := tile()):
                raise Stop(NO_TUNE, 'highlight the channel in the Guide first')
            TILES.mkdir(exist_ok=True)
            (TILES / f'{number}.gray').write_bytes(now)
            say('saved', number)
            return OK
        return run(number, a.minutes, a.title, stop, a.job)
    except Stop as e:
        say('ended:', e)
        return e.code
    except Exception as e:
        say('error:', type(e).__name__, e)
        return ERROR


if __name__ == '__main__':
    sys.exit(main())
