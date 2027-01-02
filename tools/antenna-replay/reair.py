"""Backup recordings from KFAA's re-airs, for a live game recording that failed or has real gaps.

The re-air times come from OnTVTonight's public KFAA 29 listing (unofficial, about a week ahead, Central
time). If it cannot be read or lists no re-air, the backup starts right after the live recording ends.
schedule.py decides when to call this and records the result like any other job.
"""
import datetime as dt, html, re, time, urllib.request, zlib
from zoneinfo import ZoneInfo

LISTING = 'https://www.ontvtonight.com/guide/listings/channel/69034009/kfaa-tv-hdtv.html?dt={}'
CENTRAL = ZoneInfo('America/Chicago')
SPARE = dt.timedelta(minutes=30)          # a late postgame show pushes the re-air back
SHORTEST, LONGEST = dt.timedelta(minutes=150), dt.timedelta(minutes=240)
UNLISTED = dt.timedelta(minutes=180)      # length of a backup that starts right after the live job
BIGGEST, PATIENCE = 5_000_000, 60         # bytes and seconds one listing page may take
ENOUGH = dt.timedelta(minutes=130)        # game time a recording must hold, counted from tip-off


def parse_listing(page, day):
    """(start, matchup or None) for every row of one day's listing page."""
    body = page.split('id="channel-schedule"')[1].split('</table>')[0]
    rows = []
    for row in body.split('<tr>')[1:]:
        shown = re.search(r'ott-channel-time">\s*([^<]+?)\s*<', row)
        title = re.search(r'show__title">\s*<a [^>]*>\s*([^<]+?)\s*<', row)
        if not shown or not title:
            continue
        other = re.search(r'date-note">\s*([0-9-]+)', row)      # only on rows of another date
        date = dt.date.fromisoformat(other[1]) if other else day
        clock = dt.datetime.strptime(shown[1].upper(), '%I:%M %p').time()
        meta = re.search(r'show__meta">\s*([^<]+?)\s*<', row)
        game = html.unescape(meta[1]) if meta and title[1] == 'NBA Basketball' else None
        rows.append((dt.datetime.combine(date, clock, CENTRAL), game))
    return rows


def fetch(day):
    request = urllib.request.Request(LISTING.format(day), headers={'User-Agent': 'antenna-scheduler'})
    with urllib.request.urlopen(request, timeout=30) as response:
        data, since = b'', time.monotonic()
        while block := response.read1(65536):
            data += block
            if len(data) > BIGGEST or time.monotonic() - since > PATIENCE:
                raise ValueError('listing too big or too slow')
    if data[:2] == b'\x1f\x8b':       # this site compresses even when not asked to
        data = zlib.decompressobj(31).decompress(data, BIGGEST)
    return parse_listing(data.decode('utf-8', 'replace'), day)


def same_game(listed, title):
    """Whether 'Phoenix Suns at Dallas Mavericks' is the game 'Game Suns at Mavericks'."""
    ours = re.fullmatch(r'Game (.+) at (.+)', title)
    theirs = listed.split(' at ')
    return bool(ours) and len(theirs) == 2 and all(t.strip().endswith(o) for t, o in zip(theirs, ours.groups()))


def listed(title, tip):
    """(start, end) of each listed re-air on the day of the game and the day after, earliest first."""
    rows = {}
    for days in (0, 1):
        try:
            for start, game in fetch(tip.astimezone(CENTRAL).date() + dt.timedelta(days=days)):
                rows[start] = game or rows.get(start)
        except Exception:
            continue
    times = sorted(rows)
    found = []
    for i, start in enumerate(times):
        if rows[start] and start >= tip + dt.timedelta(hours=2) and same_game(rows[start], title):
            slot = times[i + 1] - start if i + 1 < len(times) else SHORTEST
            found.append((start, start + min(max(slot, SHORTEST), LONGEST) + SPARE))
    return found


def choose(title, tip, live_end, after, now, airings=listed):
    """The (start, end, source) of the next backup to try, or None.

    after: ignore airings that start at or before this (the one already tried).
    """
    for start, end in airings(title, tip):
        if start > after and start + SPARE > now:
            return start, end, 'listing'
    # Nothing usable listed: only worth starting while the live job has just ended.
    if after <= tip and now - live_end < dt.timedelta(minutes=45):
        return now, now + UNLISTED, 'after the live recording'
    return None


def good(folders, tip, status_of):
    """Whether one recording holds the game: a single unbroken part that spans it."""
    if len(folders) != 1:
        return False
    folder = folders[0]
    status = status_of(folder)
    try:
        lines = (folder / 'channels.jsonl').read_text(encoding='utf-8').splitlines()
    except OSError:
        lines = []
    try:
        start = dt.datetime.strptime(folder.name[:19], '%Y-%m-%d %H-%M-%S').astimezone()
    except ValueError:
        return False
    length = dt.timedelta(seconds=status.get('playable_seconds') or status.get('elapsed') or 0)
    return (not status.get('gaps') and len(lines) <= 1
            and start <= tip + dt.timedelta(minutes=5) and start + length >= tip + ENOUGH)
