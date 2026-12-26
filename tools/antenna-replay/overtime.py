"""Decide when a game recording may end, without ever learning or showing a score.

A game is recorded for at least FLOOR, so ordinary overtime does not change the file length
(a longer file would itself hint at a close game). After that it keeps going only while the
game is still being played or has not started. Only the game's state is read from the public
scoreboard; scores are discarded unread, and nothing about the answer is logged.
"""
import datetime as dt
import json, re, threading, time, urllib.request

FLOOR = 210 * 60      # shortest length of a real game recording
REAL_GAME = 120 * 60  # shorter requests are tests and are left alone
TAIL = 10 * 60        # kept after the game is first seen to be over
FALLBACK = 45 * 60    # extra time when the scoreboard cannot be read
EXTRA = 3 * 3600      # never run longer than this past the planned end
LEAD = 15 * 60        # start asking this long before the planned end
POLL = 60
STALE = 5 * 60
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
    """Call due(seconds recorded) often. It never blocks; the scoreboard is read on the side."""

    def __init__(self, planned, check=None, stop_by=None, clock=time.time, background=True):
        self.planned, self.check, self.stop_by, self.clock = planned, check, stop_by, clock
        self.background = background
        self.state, self.seen, self.over_at, self.asked, self.busy = None, 0, None, None, False

    def due(self, elapsed):
        # stop_by (epoch seconds) is the next recording's claim on the tuner, and wins.
        if self.stop_by is not None and self.clock() >= self.stop_by:
            return True
        if self.check and elapsed >= self.planned - LEAD:
            self._ask(elapsed)
        if elapsed < self.planned:
            return False
        if not self.check or elapsed >= self.planned + EXTRA:
            return True
        if self.state == 'over':
            return elapsed >= self.over_at + TAIL
        if self.state and elapsed - self.seen <= STALE:
            return False
        return elapsed >= max(self.planned, self.seen) + FALLBACK

    def _ask(self, elapsed):
        if self.busy or self.asked is not None and elapsed - self.asked < POLL:
            return
        self.busy, self.asked = True, elapsed

        def run():
            try:
                state = self.check()
                if state:
                    if state != 'over':
                        self.over_at = None
                    elif self.over_at is None:
                        self.over_at = elapsed
                    self.state, self.seen = state, elapsed
            finally:
                self.busy = False
        if self.background:
            threading.Thread(target=run, daemon=True).start()
        else:
            run()


def ending_for(title, seconds, stop_by=None, extend=True, start=None):
    """The ending rule for one recording. Anything that is not a real game keeps its set length."""
    teams = matchup(title) if extend else None
    if not teams or seconds < REAL_GAME:
        return Ending(seconds, stop_by=stop_by)
    return Ending(max(seconds, FLOOR), scoreboard(teams, start or time.time()), stop_by)
