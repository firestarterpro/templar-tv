"""Keep a game's recording job going while the game runs long, without ever learning or showing a score.

Runs beside the recorder and uses only the job files in INTERFACES.md:

    python overtime.py <library>

A game is recorded for at least FLOOR, so ordinary overtime does not change the file length
(a longer file would itself hint at a close game). After that the job's end moves forward only
while the game is still being played or has not started, and never into the next job. Only the
game's state is read from the public scoreboard; scores are discarded unread and nothing about
the answer is logged. The exception is a job someone else has changed, which is left alone.
"""
import datetime as dt
import json, re, sys, time, urllib.request
from pathlib import Path
from game_length import GAME_MINUTES

FLOOR = GAME_MINUTES * 60  # shortest length of a real game recording, see game_length.py
REAL_GAME = 120 * 60  # shorter jobs are tests and are left alone
TAIL = 10 * 60        # kept after the game is first seen to be over
FALLBACK = 45 * 60    # extra time when the scoreboard cannot be read
EXTRA = 3 * 3600      # never run longer than this past the floor or the job's own end
LEAD = 15 * 60        # start asking this long before the planned end
STALE = 5 * 60
STEP = 10 * 60        # how far the end moves at a time
NOTICE = 2 * 60       # move it this long before the recorder would stop
GAP = 3 * 60          # left free before the next job
TICK = 30
RUNNING = ('Starting', 'Waiting', 'Recording', 'Paused, not antenna', 'Paused, no signal')
LEAGUES = ('basketball/nba', 'football/nfl', 'baseball/mlb', 'hockey/nhl')
URL = 'https://site.api.espn.com/apis/site/v2/sports/{}/scoreboard?dates={}'


def matchup(title):
    m = re.fullmatch(r'Game (.+?) at (.+?)(?: part \d+)?', title.strip())
    return (m[1], m[2]) if m else None


def game_day(start):
    """US schedule date of a game from its start (epoch seconds). Needs no time zone data."""
    return (dt.datetime.fromtimestamp(start, dt.timezone.utc) - dt.timedelta(hours=10)).strftime('%Y%m%d')


def read_state(data, teams):
    """'pre', 'live', 'over' or None (not listed), from a scoreboard answer."""
    wanted = [t.casefold() for t in teams]
    for event in data.get('events', []):
        names = []
        for c in event['competitions'][0]['competitors']:
            team = c.get('team', {})
            names.append({str(team.get(k, '')).casefold() for k in
                          ('displayName', 'shortDisplayName', 'name', 'location', 'abbreviation')})
        if len(names) == 2 and all(any(w in n for n in names) for w in wanted):
            return {'pre': 'pre', 'in': 'live', 'post': 'over'}.get(event['status']['type']['state'])
    return None


def scoreboard(teams, start):
    """A function that returns the game's state, or None when it cannot tell."""
    day, found = game_day(start), []

    def check():
        for league in found or LEAGUES:
            try:
                with urllib.request.urlopen(URL.format(league, day), timeout=10) as r:
                    state = read_state(json.load(r), teams)
            except Exception:  # never report details, they could quote the answer
                continue
            if state:
                found[:] = [league]
                return state
        return None
    return check


class Ending:
    """Whether a game recording may stop. Times are seconds since the recording's start."""

    def __init__(self, planned, check):
        self.planned, self.check = planned, check
        self.state, self.seen, self.over_at = None, 0, None

    def ask(self, elapsed):
        if elapsed < self.planned - LEAD:
            return
        state = self.check()
        if not state:
            return
        if state != 'over':
            self.over_at = None
        elif self.over_at is None:
            self.over_at = elapsed
        self.state, self.seen = state, elapsed

    def done(self, at):
        if at < self.planned:
            return False
        if at >= self.planned + EXTRA:
            return True
        if self.state == 'over':
            return at >= self.over_at + TAIL
        if self.state and at - self.seen <= STALE:
            return False
        return at >= max(self.planned, self.seen) + FALLBACK


def _read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def _epoch(text):
    return dt.datetime.fromisoformat(text).timestamp()


def tick(library, now, endings, checker=scoreboard):
    """Look at every job once and move an end forward where a game needs it."""
    library = Path(library)
    jobs = [j for p in sorted((library / 'jobs').glob('*.json')) if not p.name.endswith('.control.json')
            for j in [_read(p)] if {'id', 'title', 'start', 'end'} <= j.keys()]
    statuses = {s['job']: s for p in sorted(library.glob('*/status.json')) for s in [_read(p)] if s.get('job')}
    for job in jobs:
        try:
            teams, start, end = matchup(job['title']), _epoch(job['start']), _epoch(job['end'])
            status = statuses.get(job['id'], {})
            control_path = library / 'jobs' / (job['id'] + '.control.json')
            control = _read(control_path)
            if not teams or end - start < REAL_GAME or now < start:
                continue
            if control and (control.get('by') != 'overtime' or control.get('stop')):
                continue  # the owner or another tool is in charge of this job
            if status and status.get('state', '').split(' | ')[0] not in RUNNING:
                continue
            current = _epoch(status.get('planned_end') or control.get('end') or job['end'])
            if now > current:
                continue
            planned = max(end - start, FLOOR)
            if job['id'] not in endings:
                endings[job['id']] = Ending(planned, checker(teams, start))
            ending = endings[job['id']]
            ending.ask(now - start)
            new = start + planned
            if current >= new:
                if now < current - NOTICE or ending.done(current - start):
                    continue
                new = min(current + STEP, start + planned + EXTRA)
            later = [_epoch(j['start']) for j in jobs if _epoch(j['start']) > start]
            if later:
                new = min(new, min(later) - GAP)
            if new <= current:
                continue
            zone = dt.datetime.fromisoformat(job['end']).tzinfo
            tmp = control_path.with_suffix('.tmp')
            tmp.write_text(json.dumps({'end': dt.datetime.fromtimestamp(new, zone).isoformat(timespec='seconds'),
                                       'stop': False, 'by': 'overtime', 'reason': 'game recording'}), encoding='utf8')
            tmp.replace(control_path)
        except (OSError, ValueError, TypeError):
            continue  # one bad job file must not stop the others


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Use: python overtime.py <library folder>')
    endings = {}
    while True:
        tick(sys.argv[1], time.time(), endings)
        time.sleep(TICK)
