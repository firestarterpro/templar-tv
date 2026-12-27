"""Record every Mavericks game the antenna carries, with nobody starting it.

    python3 schedule.py list    show the games that will be recorded
    python3 schedule.py run     wait for each game and record it (the service runs this)

The game list comes from ESPN's public team schedule, so moved games are picked up. That feed
also carries scores: only the fields read in parse() are ever kept, printed or saved.

Settings (environment):
  ANTENNA_RECORD_CMD  another command in place of record_channel.py, with {channel} {minutes} {title} {job}.
  ANTENNA_TILES       the recorder's learned Guide pictures (same as record_channel.py).
  ANTENNA_TESTED      channels confirmed on the real TV (29.1). Others are warned about.
  ANTENNA_FILE_GAMES  1 to copy finished games into the library. Off unless set.
  ANTENNA_ARCHIVE     the Sports library folder; games go to Games/ inside it. Needed for filing.
  ANTENNA_LIBRARY     where the recorder writes its folders (same as capture.py).
  ANTENNA_STATE       folder for schedule.json, jobs.json and the optional overrides.json.
  ANTENNA_EARLY_MIN   minutes to start before tip-off (35, the pregame show).
  ANTENNA_FEED        another schedule address, such as a file:// made up for a rehearsal.
  ANTENNA_SKIP_IN_USE 1 to give up when the TV is in use, instead of trying again until it is free.
  ANTENNA_GAME_MIN    length of a game recording, counted from the early start (225).

A KFAA game whose recording failed, never started or has real gaps gets a backup from a re-air
(see reair.py). It is titled "... re-air", and a live game always comes first.

A game marked unconfirmed is not recorded unless overrides.json gives it a channel.

overrides.json: {"skip": ["<game id>"], "channel": {"<game id>": "29.1"}}
"""
import datetime as dt, json, os, shlex, subprocess, sys, time, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
from game_length import GAME_MINUTES, PREGAME_MINUTES
import reair

ROOT = Path(__file__).resolve().parent
FEED = os.getenv('ANTENNA_FEED') or 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/dal/schedule'
# Dallas over-the-air channels. A national broadcaster wins over the local one.
CHANNELS = (('NBC', '5.1'), ('ABC', '8.8'), ('KFAA-TV', '29.1'))
# A KFAA game also listed on one of these is often exclusive to it, so KFAA is not confirmed.
EXCLUSIVE = {'ESPN', 'Prime Video', 'NBCSN', 'Peacock'}
STATE = Path(os.getenv('ANTENNA_STATE') or ROOT / 'schedule-state')
LIBRARY = Path(os.getenv('ANTENNA_LIBRARY') or ROOT / 'Recordings')
EARLY = dt.timedelta(minutes=int(os.getenv('ANTENNA_EARLY_MIN') or PREGAME_MINUTES))
LENGTH = dt.timedelta(minutes=GAME_MINUTES)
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


def finals(feed, saved):
    """Saved games of the last two days that are now final: kept, so a missed one can get a backup."""
    done = {str(e['id']) for e in feed['events'] if e['competitions'][0]['status']['type']['name'] == 'STATUS_FINAL'}
    return [g for g in saved if g['id'] in done and now() - dt.datetime.fromisoformat(g['start']) < dt.timedelta(hours=48)]


def refresh():
    """Fetch the schedule. On any failure the last good copy is kept."""
    try:
        request = urllib.request.Request(FEED, headers={'User-Agent': 'antenna-scheduler'})
        with urllib.request.urlopen(request, timeout=30) as response:
            feed = json.load(response)
        games = parse(feed)
        games += finals(feed, read('schedule.json', []))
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
    if game.get('reair'):
        return start - dt.timedelta(minutes=2), dt.datetime.fromisoformat(game['end'])
    return start - EARLY, start - EARLY + LENGTH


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


def job_id(game):
    start = dt.datetime.fromisoformat(game['start']).astimezone(CENTRAL)
    return f"{start:%Y%m%d-%H%M}-{game['id']}"


def control(game):
    """The job's control file (an overtime extension or a stop), or an empty dict."""
    try:
        return json.loads((LIBRARY / 'jobs' / f'{job_id(game)}.control.json').read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def end_of(game):
    """When to stop: the planned end, moved by the control file. Only the owner can shorten it."""
    end = window(game)[1]
    change = control(game)
    try:
        moved = dt.datetime.fromisoformat(change['end'])
        return moved if change.get('by') == 'owner' else max(end, moved)
    except (KeyError, TypeError, ValueError):
        return end


ACTIVE = ('Starting', 'Recording', 'Paused')


def busy():
    """Another recording (started by hand, say) is writing right now."""
    for folder in folders():
        path = folder / 'status.json'
        if status_of(folder).get('state', '').startswith(ACTIVE) and time.time() - path.stat().st_mtime < 120:
            return True
    return False


def publish_job(game, title, end):
    """Write jobs/<id>.json before touching the TV, so watch.py can tell when nothing gets recorded."""
    path = LIBRARY / 'jobs' / f'{job_id(game)}.json'
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(id=job_id(game), title=title, channel=game['channel'], start=window(game)[0].isoformat(),
                                   end=end.isoformat(), requested_by='schedule'), indent=2), encoding='utf-8')
    tmp.replace(path)


def attempt(game, job, end):
    """Run the recorder once for whatever is left of the game. The one place that calls it."""
    minutes = max(1, int((end - now()).total_seconds() // 60))
    title = game['title'] + (f" part {len(job['parts']) + 1}" if job['parts'] else '')
    custom = os.getenv('ANTENNA_RECORD_CMD')
    template = shlex.split(custom) if custom else [sys.executable, str(ROOT / 'record_channel.py'), '--channel', '{channel}',
                                                   '--minutes', '{minutes}', '--title', '{title}',
                                                   '--job', '{job}']
    # An argument list, never a shell string.
    command = [a.format(channel=game['channel'], minutes=min(minutes, 480), title=title, job=job_id(game))
               for a in template]
    publish_job(game, title, end)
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
    if code == 4 and os.getenv('ANTENNA_SKIP_IN_USE') == '1':
        job['complete'] = True      # watch.py reports that nothing is being recorded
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
        if status.get('state', '').startswith(ACTIVE) and time.time() - (folder / 'status.json').stat().st_mtime < 120:
            job['running'] = running    # this program restarted, the recorder did not
            return
        if not status.get('bytes'):
            continue
        if status.get('state', '').startswith(ACTIVE):
            status['state'] = 'Interrupted | Possible gap in replay'
            (folder / 'status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
        job['parts'].append(folder.name)


def save_job(game, job):
    jobs = read('jobs.json', {})
    jobs[game['id']] = job
    write('jobs.json', jobs)


def replays(folder):
    """Replay.ts, then Replay-2.ts and so on: a channel change starts a new part."""
    found = [p.name for p in (LIBRARY / folder).glob('Replay*.ts')]
    return sorted(found, key=lambda n: (len(n), n)) or ['Replay.ts']


def in_library(source):
    """Already there as the same file (live_publish.py links it while it records)."""
    games = Path(os.getenv('ANTENNA_ARCHIVE', '')) / 'Games'
    return source.is_file() and any(os.path.samefile(source, f) for f in games.glob('*.ts'))


def publish(folder, name):
    import server_save
    server_save.save(LIBRARY / folder / name)


def file_games():
    """Copy finished recordings into the library once their game is over."""
    for key, job in read('jobs.json', {}).items():
        if not job.get('complete') and now() < dt.datetime.fromisoformat(job['end']):
            continue
        collect(job)
        tries = job.setdefault('tries', {})
        if job.get('running'):
            save_job(dict(id=key), job)
            continue
        # Every part is filed: the recorder cannot yet tell which channel a later part is.
        for item in [f'{folder}/{name}' for folder in job['parts'] for name in replays(folder)]:
            count, after = tries.get(item, (0, None))
            if item in job['filed'] or count >= 6 or after and now() < dt.datetime.fromisoformat(after):
                continue
            if in_library(LIBRARY / item):
                job['filed'].append(item)
                continue
            try:
                publish(*item.split('/'))
                job['filed'].append(item)
                log(f'Filed {item}')
            except Exception as e:
                tries[item] = (count + 1, (now() + dt.timedelta(minutes=10)).isoformat())
                again = 'will retry' if count < 5 else 'giving up, the local copy is kept'
                log(f'Not filed, {again}: {item} ({type(e).__name__}: {str(e)[:200]})')
        jobs = read('jobs.json', {})
        jobs[key] = job
        write('jobs.json', jobs)


def reairs():
    """Backup jobs waiting or running."""
    return read('reairs.json', [])


def plan_reairs():
    """After a KFAA game's job (or its last backup) ends without a good recording, add the next re-air."""
    jobs = read('jobs.json', {})
    for game in games():
        if game.get('station') != 'KFAA-TV' or game['channel'] != '29.1':
            continue
        tip = dt.datetime.fromisoformat(game['start'])
        if now() - tip > dt.timedelta(hours=48):
            continue
        backups = [r for r in reairs() if r['of'] == game['id']]
        entry = backups[-1] if backups else game
        job = jobs.get(entry['id']) or dict(parts=[], filed=[])
        end = end_of(entry)
        if job.get('running') or not job.get('complete') and now() < end - dt.timedelta(minutes=5):
            continue
        change = control(entry)
        found = [LIBRARY / p for p in job['parts']]
        stopped = found and status_of(found[-1]).get('state', '').startswith('Stopped by user')
        # A recording the owner stopped on purpose is left at that.
        if change.get('by') == 'owner' and change.get('stop') or stopped and change.get('by') != 'overtime':
            continue
        # A re-air is measured from its own start, a live game from tip-off.
        measured = dt.datetime.fromisoformat(entry['start'])
        if reair.good(found, measured, status_of):
            continue
        after = measured if backups else tip
        # Look the listing up again at most every two hours.
        looked = read('looked.json', {})
        if game['id'] in looked and now() - dt.datetime.fromisoformat(looked[game['id']]) < dt.timedelta(hours=2):
            continue
        looked[game['id']] = now().isoformat()
        write('looked.json', looked)
        live_end = min(end, now()) if not backups else dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        chosen = reair.choose(game['title'], tip, live_end, after, now())
        if not chosen:
            continue
        start, end, source = chosen
        # A backup never runs into a live game.
        later = [window(g)[0] - dt.timedelta(minutes=3) for g in games() if window(g)[0] > start]
        end = min([end] + later)
        if end - max(start, now()) < dt.timedelta(minutes=30):
            continue
        number = len(backups) + 1
        write('reairs.json', reairs() + [dict(
            reair=True, of=game['id'], id=f"{game['id']}-reair{number}", channel=game['channel'],
            title=f"{game['title']} re-air", start=start.astimezone(CENTRAL).isoformat(),
            end=end.astimezone(CENTRAL).isoformat())])
        log(f"Backup added for {game['title']}: re-air at {start.astimezone(CENTRAL):%a %I:%M %p} (from {source})")


def step():
    """Record the game that is on now, if any, else a due re-air. Returns True if the recorder ran."""
    live_waiting = False
    for game in games() + reairs():
        if game.get('reair') and live_waiting:
            break
        start, end = window(game)[0], end_of(game)
        if not start <= now() < end - dt.timedelta(minutes=5):
            continue
        job = read('jobs.json', {}).get(game['id']) or dict(title=game['title'], parts=[], filed=[])
        job['end'] = end.isoformat()
        collect(job)
        if control(game).get('stop'):
            job['complete'] = True
        if job.get('complete') or busy():
            save_job(game, job)
            live_waiting = live_waiting or not job.get('complete')
            continue
        if job.get('retry_after') and now() < dt.datetime.fromisoformat(job['retry_after']):
            save_job(game, job)
            live_waiting = True
            continue
        attempt(game, job, end)
        return True
    return False


def run():
    filing = os.getenv('ANTENNA_FILE_GAMES') == '1'
    required = (['ANTENNA_ARCHIVE'] if filing else []) + ([] if os.getenv('ANTENNA_RECORD_CMD') else ['ANTENNA_TV', 'ANTENNA_SERIAL'])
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
            plan_reairs()
            if filing:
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
