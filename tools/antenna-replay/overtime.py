"""End a game's recording job when its postgame show is done, however long the game runs.

Runs beside the recorder and uses only the job files in INTERFACES.md:

    python overtime.py <library>

While the game is on or has not started, the job's end keeps moving forward. Once the public
scoreboard says it is final, the recording gets at least POSTGAME_MINUTES more, runs on to the
next quarter hour, where the next program starts, and is then stopped, earlier or later than
first planned. It never runs into the next job, and a job someone else
has changed is left alone. If the scoreboard cannot be read, nothing is stopped early.
"""
import datetime as dt
import json, math, re, sys, time, urllib.request
from pathlib import Path
from game_length import GAME_MINUTES, POSTGAME_MINUTES

PLANNED = GAME_MINUTES * 60  # first planned end, see game_length.py
POSTGAME = POSTGAME_MINUTES * 60
QUARTER = 15 * 60
SPILL = 2 * 60        # the next program starts about this long after the quarter hour
REAL_GAME = 120 * 60  # shorter jobs are tests and are left alone
FALLBACK = 45 * 60    # extra time when the scoreboard cannot be read
EXTRA = 3 * 3600      # never run longer than this past the first planned end
ASK_AFTER = 60 * 60   # no game is over sooner than this
STALE = 5 * 60
STEP = 10 * 60        # how far the end moves at a time
NOTICE = 2 * 60       # move it this long before the recorder would stop
GAP = 3 * 60          # left free before the next job
TICK = 30
RUNNING = ('Starting', 'Waiting', 'Recording', 'Paused, not antenna', 'Paused, no signal')
LEAGUES = ('basketball/nba', 'football/nfl', 'baseball/mlb', 'hockey/nhl')
URL = 'https://site.api.espn.com/apis/site/v2/sports/{}/scoreboard?dates={}'


def matchup(title):
    """The two teams of a live game. None for anything else, a re-air included: the scoreboard
    already calls that game final, so it must keep its own planned end."""
    if 're-air' in title:
        return None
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
            except Exception:
                continue
            if state:
                found[:] = [league]
                return state
        return None
    return check


class Game:
    """What is known about one game. Times are seconds since its job started, at `start`."""

    def __init__(self, start, planned, check):
        self.start, self.planned, self.check = start, planned, check
        self.state, self.seen, self.over_at = None, 0, None

    def ask(self, elapsed):
        if elapsed < ASK_AFTER:
            return
        state = self.check()
        if not state:
            return
        if state != 'over':
            self.over_at = None
        elif self.over_at is None:
            self.over_at = elapsed
        self.state, self.seen = state, elapsed

    def move(self, elapsed, end):
        """(new end, stop now) for a recording currently planned to end at `end`."""
        cap = self.planned + EXTRA
        if self.over_at is not None:
            finish = min(postgame_end(self.start + self.over_at) - self.start, cap)
            return max(end, finish), elapsed >= finish
        if elapsed < end - NOTICE:
            return end, False
        if self.state and elapsed - self.seen <= STALE:
            return min(end + STEP, cap), False
        return max(end, min(max(self.planned, self.seen) + FALLBACK, cap)), False


def postgame_end(final):
    """When to stop a game that went final at `final` (epoch seconds)."""
    return math.ceil((final + POSTGAME) / QUARTER) * QUARTER + SPILL


def _read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def _epoch(text):
    return dt.datetime.fromisoformat(text).timestamp()


def tick(library, now, games, checker=scoreboard):
    """Look at every job once, then extend or stop the games that need it."""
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
            if job['id'] not in games:
                games[job['id']] = Game(start, max(end - start, PLANNED), checker(teams, start))
            game = games[job['id']]
            game.ask(now - start)
            new, stop = game.move(now - start, current - start)
            new += start
            later = [_epoch(j['start']) for j in jobs if _epoch(j['start']) > start]
            if later:
                new = min(new, min(later) - GAP)
            if new <= current and not stop:
                continue
            zone = dt.datetime.fromisoformat(job['end']).tzinfo
            change = dict(stop=stop, by='overtime',
                          reason='postgame show recorded' if stop else 'game or postgame show still on')
            if not stop:
                change['end'] = dt.datetime.fromtimestamp(new, zone).isoformat(timespec='seconds')
            tmp = control_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(change), encoding='utf8')
            tmp.replace(control_path)
        except (OSError, ValueError, TypeError):
            continue  # one bad job file must not stop the others


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Use: python overtime.py <library folder>')
    games = {}
    while True:
        tick(sys.argv[1], time.time(), games)
        time.sleep(TICK)
