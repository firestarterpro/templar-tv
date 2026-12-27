"""Run a whole game night: schedule, overtime, alerts, and the work around each recording.

    python3 game_night.py run            what game-night.service runs
    python3 game_night.py status         what is running and what each recording still needs
    python3 game_night.py raw            list the raw copies the cleanup rule would remove

The recorder and every helper run as their own systemd user units. So a crashing helper cannot touch the
recorder, and restarting this program neither stops a recording nor starts a helper twice.

While a scheduled recording runs: live_publish.py (games only) and commercials.py --follow.
When it has ended: snippets.py once. For a game, once the commercials are marked: replays.py, stat_claims.py and
segments.py, one at a time. replays.py keeps many cores busy, so it waits while something records or is about to.
If that takes too long the labels are made without the replays, and made again when those are there.
A helper that fails is started again at most twice. Results are in <recording>/helpers/<name>.json.

Settings (environment), besides those of the programs it starts:
  ANTENNA_PUBLISH   1 to show games in the Sports library (ANTENNA_ARCHIVE). Anything else turns it off,
                    except all, which also publishes and labels what is not a game (for rehearsals).
  ANTENNA_DROP_RAW  list (default): only log what would go. on: remove. off: do not look.
"""
import json, os, re, signal, subprocess as sp, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIBRARY = Path(os.getenv('ANTENNA_LIBRARY') or ROOT / 'Recordings')
ACTIVE = ('Starting', 'Recording', 'Waiting', 'Paused')
STALE = 600             # a recorder that has written nothing for this long is gone
RECENT = 24 * 3600      # older recordings are left as they are
TRIES = 3
SOON = 30 * 60          # replays.py does not start this shortly before a recording
PATIENCE = 2 * 3600     # the labels wait this long for the replays
AFTER = ('replays', 'claims', 'segments', 'relabel')     # one of these at a time
LENGTH_MATCH = 5        # seconds the raw and the playable copy may differ
LOW = ('Nice=19', 'IOSchedulingClass=idle', 'CPUWeight=20', 'IOWeight=10')
SERVICES = dict(schedule=['schedule.py', 'run'], overtime=['overtime.py', str(LIBRARY)], watch=['watch.py'])


def log(*a):
    print(time.strftime('%m-%d %H:%M:%S'), *a, flush=True)


def read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def write(path, data):
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2), encoding='utf8')
    tmp.replace(path)


# --- systemd ---------------------------------------------------------------------------------

def systemd_run(unit, command, options=(), wait=False):
    keep = [k for k in os.environ if k.startswith(('ANTENNA_', 'NTFY_')) or k in ('PATH', 'TZ', 'TMPDIR', 'PYTHONDONTWRITEBYTECODE')]
    return sp.run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', f'--working-directory={ROOT}',
                   *(['--wait'] if wait else []), *(f'--setenv={k}' for k in keep), *(f'--property={o}' for o in options),
                   '--', *command]).returncode


def alive(unit):
    state = sp.run(['systemctl', '--user', 'show', '-p', 'ActiveState', '--value', unit], stdout=sp.PIPE, text=True).stdout.strip()
    return state in ('active', 'activating', 'deactivating', 'reloading')


def record(channel, minutes, title, job):
    """The scheduler's record command: the recorder in its own unit. Returns the recorder's exit code."""
    return systemd_run(f'antenna-rec-{job}', [sys.executable, str(ROOT / 'record_channel.py'), '--channel', channel,
                       '--minutes', minutes, '--title', title, '--job', job], ('KillSignal=SIGINT', 'TimeoutStopSec=120'), wait=True)


# --- helpers ---------------------------------------------------------------------------------

def command(name, folder):
    """The command line of a helper such as 'publish', 'marks' or 'marks-2' (for Replay-2.ts)."""
    kind, _, part = name.partition('-')
    video = str(folder / (f'Replay-{part}.ts' if part else 'Replay.ts'))
    return [sys.executable] + dict(
        publish=['live_publish.py', str(folder), '--watch', '--first-part'],
        marks=['commercials.py', video, '--follow', '--library', str(LIBRARY)],
        snippets=['snippets.py', str(folder)],
        replays=['replays.py', video],
        claims=['stat_claims.py', video, '--library', str(LIBRARY)],
        segments=['segments.py', video],
        relabel=['segments.py', video])[kind]


def helper(name, folder):
    """Runs inside the helper's own unit: do the work and note how it ended."""
    note = folder / 'helpers' / f'{name}.json'
    code = sp.call(command(name, folder), cwd=ROOT)
    write(note, dict(read(note), code=code, ended=time.strftime('%Y-%m-%dT%H:%M:%S')))
    return code


def unit_of(name, folder):
    return 'tv-' + re.sub('[^A-Za-z0-9]+', '-', f'{name}-{folder.name}')[:180]


def wanted(folder, status, running):
    """Helpers this recording needs now, in order. Later ones wait for earlier ones by settled()."""
    parts = sorted((p.stem[len('Replay-'):] for p in folder.glob('Replay*.ts') if re.fullmatch(r'Replay(-\d+)?\.ts', p.name)),
                   key=lambda n: int(n or 1))
    each = lambda kind: [kind + (f'-{n}' if n else '') for n in parts]
    publish = os.getenv('ANTENNA_PUBLISH')
    game = status.get('title', '').startswith('Game ') or publish == 'all'
    names = (['publish'] if game and parts and publish in ('1', 'all') else []) + each('marks')
    if not running:
        if (folder / 'channels.jsonl').exists():
            names.append('snippets')
        if game:
            for marks, replays, claims, segments, relabel in zip(*map(each, ('marks', *AFTER))):
                if not settled(folder, marks):
                    continue
                names += [replays, claims]
                if settled(folder, replays) or time.time() - (folder / 'status.json').stat().st_mtime > PATIENCE:
                    names.append(segments)
                found, made = (read(folder / 'helpers' / f'{n}.json') for n in (replays, segments))
                if found.get('code') == 0 and made.get('code') == 0 and made['started'] < found['ended']:
                    names.append(relabel)
    return names


def recording_near():
    """Something records now, or is due soon."""
    import schedule
    now = schedule.now()
    return schedule.busy() or any(
        schedule.window(g)[0] - schedule.dt.timedelta(seconds=SOON) <= now < schedule.end_of(g) for g in schedule.games() + schedule.reairs())


def settled(folder, name):
    """Done, or given up on."""
    note = read(folder / 'helpers' / f'{name}.json')
    return note.get('code') == 0 or note.get('tries', 0) >= TRIES and not alive(unit_of(name, folder))


def is_running(folder, status):
    try:
        age = time.time() - (folder / 'status.json').stat().st_mtime
    except OSError:
        return False
    return status.get('state', '').startswith(ACTIVE) and age < STALE


def recordings():
    """(folder, status, still running) of scheduled recordings from the last day."""
    for path in sorted(LIBRARY.glob('*/status.json')):
        status = read(path)
        if status.get('job') and status.get('bytes') and time.time() - path.stat().st_mtime < RECENT:
            yield path.parent, status, is_running(path.parent, status)


def tick():
    kind = lambda name: name.partition('-')[0]
    found = list(recordings())
    taken = any(kind(name) in AFTER and alive(unit_of(name, folder))
                for folder, status, running in found for name in wanted(folder, status, running))
    for folder, status, running in found:
        for name in wanted(folder, status, running):
            path = folder / 'helpers' / f'{name}.json'
            note, unit = read(path), unit_of(name, folder)
            if note.get('code') == 0 or note.get('gave_up') or alive(unit):
                continue
            if kind(name) in AFTER and (taken or kind(name) == 'replays' and note.get('tries', 0) < TRIES and recording_near()):
                continue
            tries = note.get('tries', 0)
            if tries:
                log(f"{name} failed (code {note.get('code', 'none, it was cut off')}), try {tries} of {TRIES}: {folder.name}")
            if tries >= TRIES:
                write(path, dict(note, gave_up=True))
                log(f'{name} given up on: {folder.name}')
                continue
            write(path, dict(tries=tries + 1, started=time.strftime('%Y-%m-%dT%H:%M:%S')))
            code = systemd_run(unit, [sys.executable, str(ROOT / 'game_night.py'), 'helper', name, str(folder)], LOW)
            taken = taken or kind(name) in AFTER
            log(f'{name} started: {folder.name}' if code == 0 else f'{name} could not be started (code {code}): {folder.name}')


# --- raw copies ------------------------------------------------------------------------------

def seconds(video):
    try:
        out = sp.run(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(video)],
                     stdout=sp.PIPE, text=True, timeout=120).stdout
        return float(out)
    except (OSError, ValueError, sp.TimeoutExpired):
        return None


def raw_copies():
    """(raw file, reason it must stay or None) for every finished game."""
    for path in sorted(LIBRARY.glob('*/status.json')):
        folder, status = path.parent, read(path)
        raw, play = folder / 'Recording.ts', folder / 'Replay.ts'
        if not status.get('title', '').startswith('Game ') or not raw.exists():
            continue
        if status.get('state', '').startswith(ACTIVE):
            yield raw, 'not finished'
            continue
        if status.get('job') and time.time() - path.stat().st_mtime < RECENT and any(
                not settled(folder, n) for n in wanted(folder, status, False)):
            yield raw, 'its helpers are not done'
            continue
        a, b = seconds(raw), seconds(play)
        if not a or not b:
            yield raw, 'a copy has no readable length'
        elif abs(a - b) > LENGTH_MATCH:
            yield raw, f'lengths differ: raw {a:.0f} s, playable {b:.0f} s'
        else:
            yield raw, None


def drop_raw(mode, said):
    for raw, reason in raw_copies():
        size = raw.stat().st_size
        text = f'{raw.parent.name}/{raw.name}, {size / 1e9:.1f} GB'
        if mode == 'on' and reason is None:
            raw.unlink()
            with open(LIBRARY / 'removed.jsonl', 'a', encoding='utf8') as f:
                f.write(json.dumps(dict(at=time.strftime('%Y-%m-%dT%H:%M:%S'), file=f'{raw.parent.name}/{raw.name}', bytes=size)) + '\n')
            log('Raw copy removed:', text)
        elif (text, reason) not in said:
            said.add((text, reason))
            log(f'Raw copy kept, {reason}: {text}' if reason else f'Raw copy would be removed: {text}')


# --- main loop -------------------------------------------------------------------------------

def run():
    os.environ['ANTENNA_RECORD_CMD'] = ' '.join([sys.executable, str(ROOT / 'game_night.py'), 'record', '{channel}', '{minutes}', '{title}', '{job}'])
    LIBRARY.mkdir(parents=True, exist_ok=True)
    going, waits, stop, said, looked = {}, {}, [], set(), 0
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.append(1))
    while not stop:
        for name, args in SERVICES.items():
            proc = going.get(name)
            if proc and proc.poll() is None or time.time() < waits.get(name, 0):
                continue
            if proc:
                log(f'{name} ended (code {proc.returncode}), starting it again')
            waits[name] = time.time() + 30
            going[name] = sp.Popen([sys.executable, *args], cwd=ROOT)
        try:
            tick()
            mode = os.getenv('ANTENNA_DROP_RAW', 'list')
            if mode in ('list', 'on') and time.time() - looked > 1800:
                looked = time.time()
                drop_raw(mode, said)
        except Exception as e:
            log(f'Error, carrying on: {type(e).__name__}: {e}')
        for _ in range(10):
            if not stop:
                time.sleep(1)
    for proc in going.values():
        proc.terminate()
    return 0


def main(a):
    if a == ['run']:
        return run()
    if a == ['raw']:
        for raw, reason in raw_copies():
            print('keep  ' if reason else 'remove', f'{raw.stat().st_size / 1e9:5.1f} GB', raw.parent.name, f'({reason})' if reason else '')
        return 0
    if a == ['status']:
        for folder, status, running in recordings():
            print(folder.name, '|', status['state'])
            for name in wanted(folder, status, running):
                note = read(folder / 'helpers' / f'{name}.json')
                print('   ', name, 'running' if alive(unit_of(name, folder)) else note or 'not started')
        return 0
    if len(a) == 5 and a[0] == 'record':
        return record(*a[1:])
    if len(a) == 3 and a[0] == 'helper':
        return helper(a[1], Path(a[2]))
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))