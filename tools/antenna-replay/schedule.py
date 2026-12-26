"""Record every Mavericks game the antenna carries, with nobody starting it.

    python3 schedule.py list    show the games that will be recorded
    python3 schedule.py run     wait for each game, record it, file it (the service runs this)

The game list comes from ESPN's public team schedule, so moved games are picked up. That feed
also carries scores: only the fields read in parse() are ever kept, printed or saved.

Settings (environment):
  ANTENNA_RECORD_CMD  another command in place of record_channel.py, with {channel} {minutes} {title}.
  ANTENNA_TILES       the recorder's learned Guide pictures (same as record_channel.py).
  ANTENNA_TESTED      channels confirmed on the real TV (29.1). Others are warned about.
  ANTENNA_ARCHIVE     required by run. The Sports library folder; games go to Games/ inside it.
  ANTENNA_LIBRARY     where the recorder writes its folders (same as capture.py).
  ANTENNA_STATE       folder for schedule.json, jobs.json and the optional overrides.json.
  ANTENNA_EARLY_MIN   minutes to start before tip-off (5).
  ANTENNA_LENGTH_MIN  minutes to keep recording after tip-off (165).

A game marked unconfirmed is not recorded unless overrides.json gives it a channel.

overrides.json: {"skip": ["<game id>"], "channel": {"<game id>": "29.1"}}
"""
import datetime as dt, json, os, shlex, subprocess, sys, time, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
FEED = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/dal/schedule'
# Dallas over-the-air channels. A national broadcaster wins over the local one.
CHANNELS = (('NBC', '5.1'), ('ABC', '8.1'), ('KFAA-TV', '29.1'))
# A KFAA game also listed on one of these is often exclusive to it, so KFAA is not confirmed.
EXCLUSIVE = {'ESPN', 'Prime Video', 'NBCSN', 'Peacock'}
STATE = Path(os.getenv('ANTENNA_STATE') or ROOT / 'schedule-state')
LIBRARY = Path(os.getenv('ANTENNA_LIBRARY') or ROOT / 'Recordings')
EARLY = dt.timedelta(minutes=int(os.getenv('ANTENNA_EARLY_MIN', '5')))
LENGTH = dt.timedelta(minutes=int(os.getenv('ANTENNA_LENGTH_MIN', '165')))
CENTRAL = ZoneInfo('America/Chicago')
REFRESH = dt.timedelta(hours=3)
TILES = Path(os.getenv('ANTENNA_TILES') or ROOT / 'tiles')
TESTED = set(os.getenv('ANTENNA_TESTED', '29.1').split(','))
# Exit codes of record_channel.py (see INTERFACES.md).
EXITS = {0: 'finished as planned', 1: 'unexpected error', 2: 'wrong arguments', 3: 'could not reach the TV',
         4: 'TV in use, left alone', 5: 'could not tune', 6: 'already recording', 7: 'stopped early',
         8: 'tuned, but nothing was saved'}
# A failed tune presses buttons on the TV, so it is not repeated as quickly.
SLOW_RETRY = {1, 2, 5, 8}


def now():
    return dt.datetime.now(dt.timezone.utc)


def log(text):
    print(dt.datetime.now(CENTRAL).strftime('%m-%d %H:%M:%S'), text, flush=True)


def read(name, default):
    try:
        return json.loads((STATE / name).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return default


def write(name, data):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / (name + '.tmp')
    tmp.write_text(json.dumps(data, indent=2), encoding='utf-8')
    tmp.replace(STATE / name)


def parse(feed):
    """Upcoming games: id, tip-off, score-free title and antenna channel (None if not on antenna)."""
    games = []
    for event in feed['events']:
        match = event['competitions'][0]
        if match['status']['type']['name'] in ('STATUS_FINAL', 'STATUS_POSTPONED', 'STATUS_CANCELED'):
            continue
        if not event.get('timeValid', True):
            continue
        team = {c['homeAway']: c['team']['shortDisplayName'] for c in match['competitors']}
        stations = {b['media']['shortName'] for b in match.get('broadcasts', [])}
        station, channel = next((c for c in CHANNELS if c[0] in stations), (None, None))
        start = dt.datetime.fromisoformat(event['date'].replace('Z', '+00:00')).astimezone(CENTRAL)
        unconfirmed = station == 'KFAA-TV' and bool(stations & EXCLUSIVE)
        if unconfirmed:
            channel = None
        games.append(dict(unconfirmed=unconfirmed, id=str(event['id']), start=start.isoformat(),
                          title=f"Game {team['away']} at {team['home']}", station=station, channel=channel))
    return games


def refresh():
    """Fetch the schedule. On any failure the last good copy is kept."""
    try:
        request = urllib.request.Request(FEED, headers={'User-Agent': 'antenna-scheduler'})
        with urllib.request.urlopen(request, timeout=30) as response:
            games = parse(json.load(response))
        if not games and read('schedule.json', []):
            log('Feed listed no upcoming games. Keeping the saved schedule.')
        else:
            write('schedule.json', games)
    except Exception as e:
        log(f'Schedule not refreshed ({type(e).__name__}). Using the saved copy.')


def games():
    over = read('overrides.json', {})
    result = []
    for game in read('schedule.json', []):
        game['channel'] = over.get('channel', {}).get(game['id'], game['channel'])
        if game['channel'] and game['id'] not in over.get('skip', []):
            result.append(game)
    return sorted(result, key=lambda g: g['start'])


def window(game):
    start = dt.datetime.fromisoformat(game['start'])
    return start - EARLY, start + LENGTH


def warnings(upcoming):
    """Channels that upcoming games need and that are not known to work, with the first such game."""
    result = {}
    for game in upcoming:
        channel = game['channel']
        if channel in result:
            continue
        when = f"{dt.datetime.fromisoformat(game['start']).astimezone(CENTRAL):%a %b %d}"
        if not (TILES / f'{channel}.gray').is_file():
            result[channel] = f'WARNING: channel {channel} has no Guide picture, so it cannot be tuned. Needed {when}.'
        elif channel not in TESTED:
            result[channel] = f'WARNING: channel {channel} has not been tried on the real TV. Needed {when}.'
    return list(result.values())


def status_of(folder):
    try:
        return json.loads((folder / 'status.json').read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def folders():
    return set(LIBRARY.glob('*/')) if LIBRARY.is_dir() else set()


def busy():
    """Another recording (started by hand, say) is writing right now."""
    for folder in folders():
        path = folder / 'status.json'
        if status_of(folder).get('state', '').startswith(('Starting', 'Recording')) and time.time() - path.stat().st_mtime < 120:
            return True
    return False


def attempt(game, job, end):
    """Run the recorder once for whatever is left of the game. The one place that calls it."""
    minutes = max(1, int((end - now()).total_seconds() // 60))
    title = game['title'] + (f" part {len(job['parts']) + 1}" if job['parts'] else '')
    custom = os.getenv('ANTENNA_RECORD_CMD')
    template = shlex.split(custom) if custom else [sys.executable, str(ROOT / 'record_channel.py'), '--channel', '{channel}',
                                                   '--minutes', '{minutes}', '--title', '{title}']
    # An argument list, never a shell string.
    command = [a.format(channel=game['channel'], minutes=min(minutes, 480), title=title) for a in template]
    before = folders()
    job['running'] = dict(title=title, before=sorted(f.name for f in before))
    save_job(game, job)
    log(f"Recording {title} on {game['channel']} for {minutes} minutes")
    # No time limit: an overtime extension may keep the recorder going past the planned end.
    code = subprocess.call(command, cwd=ROOT, env=dict(os.environ, ANTENNA_PLANNED_CHANNEL=game['channel']))
    collect(job)
    last = status_of(LIBRARY / job['parts'][-1]).get('state', '') if job['parts'] else ''
    # Stopped by user counts as done, so a deliberate stop is never restarted.
    job['complete'] = bool(job['parts']) and (code == 0 or last.startswith('Stopped by user'))
    job['last_exit'] = code
    if not job['complete']:
        job['retry_after'] = (now() + dt.timedelta(seconds=300 if code in SLOW_RETRY else 60)).isoformat()
    save_job(game, job)
    log(f"Recorder ended: {EXITS.get(code, 'unknown')} (code {code})")


def collect(job):
    """Note the folder the last attempt made, also after a reboot cut it off."""
    running = job.pop('running', None)
    if not running:
        return
    for folder in sorted(folders()):
        if folder.name in running['before'] or not folder.name.endswith(running['title']):
            continue
        status = status_of(folder)
        if not status.get('bytes'):
            continue
        if status.get('state', '').startswith(('Starting', 'Recording')):
            status['state'] = 'Interrupted | Possible gap in replay'
            (folder / 'status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
        job['parts'].append(folder.name)


def save_job(game, job):
    jobs = read('jobs.json', {})
    jobs[game['id']] = job
    write('jobs.json', jobs)


def publish(folder):
    import server_save
    server_save.save(LIBRARY / folder / 'Replay.ts')


def file_games():
    """Copy finished parts into the library once their game window has closed."""
    for key, job in read('jobs.json', {}).items():
        if not job.get('complete') and now() < dt.datetime.fromisoformat(job['end']):
            continue
        collect(job)
        for folder in [p for p in job['parts'] if p not in job['filed']]:
            try:
                publish(folder)
                job['filed'].append(folder)
                log(f'Filed {folder}')
            except Exception as e:
                log(f'Not filed yet, will retry: {folder} ({type(e).__name__}: {str(e)[:200]})')
        jobs = read('jobs.json', {})
        jobs[key] = job
        write('jobs.json', jobs)


def step():
    """Record the game that is on now, if any. Returns True if the recorder ran."""
    for game in games():
        start, end = window(game)
        if not start <= now() < end - dt.timedelta(minutes=5):
            continue
        job = read('jobs.json', {}).get(game['id']) or dict(title=game['title'], parts=[], filed=[])
        job['end'] = end.isoformat()
        collect(job)
        if job.get('complete') or busy():
            save_job(game, job)
            return False
        if job.get('retry_after') and now() < dt.datetime.fromisoformat(job['retry_after']):
            return False
        attempt(game, job, end)
        return True
    return False


def run():
    required = ['ANTENNA_ARCHIVE'] + ([] if os.getenv('ANTENNA_RECORD_CMD') else ['ANTENNA_TV', 'ANTENNA_SERIAL'])
    for name in required:
        if not os.getenv(name):
            sys.exit(f'Set {name} first')
    fetched = None
    while True:
        if not fetched or now() - fetched >= REFRESH:
            refresh()
            fetched = now()
            soon = now() + dt.timedelta(days=4)
            for warning in warnings([g for g in games() if now() < window(g)[1] and window(g)[0] < soon]):
                log(warning)
        try:
            step()
            file_games()
        except Exception as e:
            log(f'Error, carrying on: {type(e).__name__}: {e}')
        # Also the pause between retries when the TV cannot be reached.
        time.sleep(30)


def show():
    refresh()
    upcoming = [g for g in games() if window(g)[1] > now()]
    for game in upcoming:
        when = dt.datetime.fromisoformat(game['start']).astimezone(CENTRAL)
        print(f"{when:%a %b %d %I:%M %p}  {game['channel']:>4}  {game['title']}  [{game['id']}]")
    print(f'{len(upcoming)} games on antenna (times are Central)')
    print(*warnings(upcoming), sep='\n')
    for game in read('schedule.json', []):
        if game.get('unconfirmed') and window(game)[1] > now() and game['id'] not in [g['id'] for g in upcoming]:
            when = dt.datetime.fromisoformat(game['start']).astimezone(CENTRAL)
            print(f"Unconfirmed, not recorded: {when:%a %b %d %I:%M %p}  {game['title']}  [{game['id']}]")


if __name__ == '__main__':
    if sys.argv[1:] == ['list']:
        show()
    elif sys.argv[1:] == ['run']:
        run()
    else:
        sys.exit(__doc__)
