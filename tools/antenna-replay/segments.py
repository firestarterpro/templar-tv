"""Label the parts of a recorded NBA game: pregame, quarters, overtimes, breaks, halftime, timeouts,
free throws, reviews, commercials, replays and postgame, with the score at each stoppage.

    python segments.py "<video>"             one pass (run commercials.py on the video first,
                                             and replays.py for the replays)
    python segments.py "<video>" --follow    while it is still recording, beside commercials.py --follow

Needs only Python. The video is never read or changed. Times of each stoppage come from ESPN's
public play-by-play, which carries a clock time per play. They are lined up with the video by
matching timeouts to the commercial breaks commercials.py found, because the broadcast runs
behind real life by an unknown amount. Until enough of them match, every label is a guess
(low confidence) and is left out of the subtitle file.

Scores are shown on purpose (the owner watches games already knowing results), so these files
spoil the game for anyone else.

Writes marks/segments-N.json (all labels) and <name>.segments.srt (the sure ones), then lets
commercials.py move a skip that would land on a stats card to where play goes on.
"""
import argparse, collections, datetime as dt, json, os, re, statistics, time, urllib.request
from pathlib import Path

import commercials

API = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/'
RESTART = 12   # estimate, without a game clock: the next play is logged about this long after the ball is live
VERSION = 'segments 5'
GUESS_DELAY = 10          # estimate: seconds from a play to the same moment in the video
DELAYS = range(-30, 181)  # searched when lining up
LAG = 8                   # estimate: seconds from a timeout call until the score graphic goes
EARLY, LATE = 6, 25       # how far a break may start from the expected moment and still match
NEEDED, SHARE, LEAD_OVER = 3, 0.5, 2
NEARBY = 5                # matched breaks used for the delay around one moment
Play = collections.namedtuple('Play', 'at period kind score detail left', defaults=('', '', None))


def ordinal(n):
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n, 'th')}"


def period_name(n):
    if n <= 4:
        return f'{ordinal(n)} quarter'
    return 'Overtime' if n == 5 else f'{ordinal(n - 4)} overtime'


# ---- the play-by-play ----

def kind_of(text):
    t = (text or '').lower()
    if t == 'substitution':
        return None             # logged during stoppages, so it must not end one
    if 'free throw' in t:
        return 'freethrow'
    if 'timeout' in t:
        return 'timeout'
    if 'challenge' in t or 'review' in t:
        return 'review'
    if t == 'end period':
        return 'end'
    return 'play'


def epoch(text):
    return dt.datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp()


def detail_of(kind, type_text, text):
    """Who or what a stoppage is about, in a few words. '' when the wording is not recognised."""
    if kind == 'freethrow':
        m = re.match(r'(.+?) (?:makes|misses) ', text)
        return m[1] if m else ''
    if kind == 'timeout':
        if 'official' in type_text.lower():
            return 'Official timeout'
        m = re.match(r'(.+?) (?:full|short|20[ -]second)[ -]?(?:sec\.? )?timeout', text, re.I)
        return f'Timeout, {m[1]}' if m else ''
    if kind == 'review':
        team = re.search(r'\[(.+?)\]', text) or re.match(r"(.+?) Coach's Challenge", text)
        name = 'Official review' if 'ref' in type_text.lower() or 'challenge' not in type_text.lower() \
            else "Coach's challenge" + (f', {team[1]}' if team else '')
        ruled = type_text.lower()
        return name + (' (overturned)' if 'overturned' in ruled else ' (call stands)' if 'supported' in ruled else '')
    return ''


def seconds_left(text):
    """'7:46' or '38.8' to seconds, None when unreadable."""
    m = re.fullmatch(r'(?:(\d+):)?(\d+(?:\.\d+)?)', text or '')
    return int(m[1] or 0) * 60 + float(m[2]) if m else None


def strip_plays(summary):
    """[Play] in time order, keeping only what the labels need."""
    teams = {}
    for c in ((summary.get('header', {}).get('competitions') or [{}])[0]).get('competitors', []):
        teams[c.get('homeAway')] = c.get('team', {}).get('abbreviation')
    out = []
    for p in summary.get('plays', []):
        try:
            type_text, text = p['type']['text'], p.get('text') or ''
            kind = kind_of(type_text)
            if not kind:
                continue
            score = ''
            if teams.get('away') and teams.get('home') and 'awayScore' in p and 'homeScore' in p:
                score = f"{teams['away']} {p['awayScore']}, {teams['home']} {p['homeScore']}"
            out.append(Play(epoch(p['wallclock']), int(p['period']['number']), kind, score,
                            detail_of(kind, type_text, text),
                            seconds_left((p.get('clock') or {}).get('displayValue'))))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda x: x.at)


def is_final(summary):
    games = summary.get('header', {}).get('competitions') or [{}]
    return bool(games[0].get('status', {}).get('type', {}).get('completed'))


def get(url):
    with urllib.request.urlopen(url, timeout=15) as r:
        return json.load(r)


def find_event(title, start, fetch=get):
    m = re.fullmatch(r'Game (.+?) at (.+?)(?: part \d+)?', (title or '').strip())
    if not m:
        return None
    wanted = [m[1].casefold(), m[2].casefold()]
    day = (dt.datetime.fromtimestamp(start, dt.timezone.utc) - dt.timedelta(hours=10)).strftime('%Y%m%d')
    for event in fetch(f'{API}scoreboard?dates={day}').get('events', []):
        names = [{str(c.get('team', {}).get(k, '')).casefold() for k in
                  ('displayName', 'shortDisplayName', 'name', 'location', 'abbreviation')}
                 for c in event['competitions'][0]['competitors']]
        if all(any(w in n for n in names) for w in wanted):
            return event['id']
    return None


# ---- labels, in clock time ----

def restart(stop, after, least):
    """When the ball was live again. The game clock tells how long it ran before the next logged play."""
    if not after:
        return stop.at + 60
    ran = stop.left - after.left if None not in (stop.left, after.left) and stop.period == after.period else RESTART
    return max(after.at - (ran if 0 <= ran <= 60 else RESTART), min(after.at, stop.at + least))


def period_start(first):
    """The first logged play is often a shot well into the period; the game clock says how far."""
    length = 720 if first.period <= 4 else 300
    return first.at - (length - first.left) if first.left is not None and 0 <= length - first.left <= 60 else first.at


def labels(plays, final=False):
    """[{kind, label, start, end, sure}] in real time.

    `start` None means the start of the video, `end` None its end. `final` says the game is over.
    """
    if not plays:
        return []
    out = [dict(kind='pregame', label='Pregame', start=None, end=period_start(plays[0]), sure=0.9)]

    def add(kind, label, start, end, sure, score=''):
        if end is None or end > start:
            out.append(dict(kind=kind, label=f'{label} · {score}' if score else label,
                            start=start, end=end, sure=sure))

    periods = {}
    for p in plays:
        first, last = periods.get(p.period, (p, p))
        periods[p.period] = (min(first, p, key=lambda x: x.at), max(last, p, key=lambda x: x.at))
    begins = {n: period_start(first) for n, (first, _) in periods.items()}
    for n, (first, last) in sorted(periods.items()):
        add('quarter' if n <= 4 else 'overtime', period_name(n), begins[n], last.at, 0.9)
        if n + 1 in periods:
            kind, label = ('halftime', 'Halftime') if n == 2 else ('break', f'End of {period_name(n)}')
            add(kind, label, last.at, begins[n + 1], 0.9, last.score)
    if final:
        add('postgame', 'Postgame', plays[-1].at, None, 0.9, f'Final {plays[-1].score}' if plays[-1].score else '')

    i = 0
    while i < len(plays):
        play = plays[i]
        previous = plays[i - 1] if i else play
        j = i
        while play.kind in ('freethrow', 'review') and j + 1 < len(plays) and plays[j + 1].kind == play.kind:
            j += 1
        group = plays[i:j + 1]
        if play.kind == 'freethrow':           # the score is the one before the first shot
            who = ' and '.join(dict.fromkeys(p.detail for p in group if p.detail))
            start, end = max(previous.at, play.at - 20), group[-1].at + 5
            trip = out[-1]                     # a rebound is logged between the shots after a miss
            if who and trip['kind'] == 'freethrows' and f'Free throws, {who}' == trip['label'].split(' · ')[0] \
                    and start <= trip['end']:
                trip['end'] = max(trip['end'], end)
            else:
                add('freethrows', f'Free throws, {who}' if who else 'Free throws', start, end, 0.8, previous.score)
        elif play.kind == 'timeout':
            # a challenge, or a play logged in the same second, does not end it
            after = next((p for p in plays[i + 1:] if p.at > play.at and p.kind != 'review'), None)
            add('timeout', play.detail or 'Timeout', play.at, min(restart(play, after, 30), play.at + 300), 0.8, play.score)
        elif play.kind == 'review':            # logged near its start, never its end: runs to the next play
            after = plays[j + 1] if j + 1 < len(plays) else None
            add('review', group[-1].detail or 'Official review', max(previous.at, play.at - 150),
                min(restart(group[-1], after, 10), group[-1].at + 300), 0.6, group[-1].score)
        i = j + 1
    return out


# ---- lining up with the video ----

def real_breaks(found):
    """Breaks worth trusting from a commercials file. The score graphic also goes away for replays,
    huddles and studio talk, so a weak break needs two commercials in it."""
    return [b for b in found.get('marks', []) if b.get('confidence', 0) >= 0.9 or len(b.get('ads', [])) >= 2]


def anchors(plays):
    """Real times after which a commercial break normally starts."""
    return [p.at for p in plays if p.kind in ('timeout', 'end')]


def matches(times, starts, delay):
    """{time: exact delay} for every anchor with a break starting where `delay` expects it."""
    out = {}
    for t in times:
        want = t + delay + LAG
        near = [s for s in starts if -EARLY <= s - want <= LATE]
        if near:
            out[t] = min(near, key=lambda s: abs(s - want)) - t - LAG
    return out


def align(plays, began, breaks):
    """(delay_of(time), trusted). `began` is the real time of the video's first second."""
    times = [t - began for t in anchors(plays)]
    starts = sorted(b.get('gone', b['start']) for b in breaks if b.get('confidence', 0) >= 0.5)
    scores = {d: len(matches(times, starts, d)) for d in DELAYS}
    top = max(scores.values(), default=0)
    if top < NEEDED or top < SHARE * len([t for t in times if starts and t <= starts[-1]]):
        return (lambda t: GUESS_DELAY), False
    winners = [d for d in DELAYS if scores[d] == top]
    best = winners[len(winners) // 2]
    rival = max((n for d, n in scores.items() if abs(d - best) > EARLY + LATE), default=0)
    if top - rival < LEAD_OVER:
        return (lambda t: GUESS_DELAY), False
    found = matches(times, starts, best)
    middle = statistics.median(found.values())

    def delay_of(t):
        """The delay at the nearest matched moments, so a small gap in the recording is followed."""
        near = sorted(found, key=lambda a: abs(a - (t - began)))[:NEARBY]
        return statistics.median(found[a] for a in near) if near else middle
    return delay_of, True


def place(items, plays, began, breaks, length=None, gaps=0, replays=()):
    """Labels in seconds of the video, each with a confidence."""
    delay_of, trusted = align(plays, began, breaks)
    out = []
    for item in items:
        start = 0.0 if item['start'] is None else item['start'] - began + delay_of(item['start'])
        if item['end'] is None:
            end = length or start + 1800
        else:
            end = item['end'] - began + delay_of(item['end'])
        start, end = max(0.0, start), min(end, length) if length else end
        if end - start < 1:
            continue
        sure = item['sure'] if trusted else 0.3
        if gaps:
            sure = min(sure, 0.6)
        out.append(dict(kind=item['kind'], label=item['label'], start=round(start, 1),
                        end=round(end, 1), confidence=sure))
    for b in breaks:       # seen in the picture itself, so they don't depend on lining up
        end = min(b.get('end', 0), length) if length else b.get('end', 0)
        if b.get('confidence', 0) >= 0.5 and end - b['start'] >= 1:
            out.append(dict(kind='commercials', label='Commercials', start=round(b['start'], 1),
                            end=round(end, 1), confidence=b['confidence']))
    periods = [x for x in out if x['kind'] in ('quarter', 'overtime')]
    for x in replays:      # halftime and studio shows have highlights too: those are no replays of this game's play
        middle = (x['start'] + x['end']) / 2
        if not trusted or any(q['start'] - 5 <= middle <= q['end'] + 60 for q in periods):
            out.append(dict(kind='replay', label='Replay', start=x['start'], end=x['end'], confidence=x.get('confidence', 0)))
    return sorted(out, key=lambda x: (x['start'], x['end'])), trusted


# ---- the recording's files ----

def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def about(video):
    """Title, real start time, part and length of one replay file (see INTERFACES.md)."""
    m = re.fullmatch(r'Replay(?:-(\d+))?\.ts', video.name)
    folder, part = video.parent, int(m[1] or 1) if m else 1
    status = read_json(folder / 'status.json')
    name = re.fullmatch(r'(\d{4}-\d\d-\d\d) (\d\d)-(\d\d)-(\d\d) (.+)', folder.name)
    title = status.get('title') or (name[5] if name else None)
    began = None
    try:
        if part == 1:
            for line in (folder / 'checkpoint.txt').read_text(encoding='utf8').splitlines():
                if line[20:].startswith('First data'):
                    began = dt.datetime.fromisoformat(line[:19]).timestamp()   # this machine's local time
                    break
        else:
            for line in (folder / 'channels.jsonl').read_text(encoding='utf8').splitlines():
                row = json.loads(line)
                if row.get('part') == f'Recording-{part}.ts':
                    began = epoch(row['at'])
        if began is None and part == 1:
            text = status.get('start') or f'{name[1]}T{name[2]}:{name[3]}:{name[4]}'
            began = dt.datetime.fromisoformat(text).timestamp()
    except (OSError, ValueError, KeyError, TypeError):
        pass
    state = str(status.get('state', ''))
    return dict(title=title, began=began, part=part, length=status.get('playable_seconds'),
                gaps=status.get('gaps') or 0, complete=not state.startswith(('Starting', 'Waiting', 'Recording', 'Paused')),
                age=time.time() - (folder / 'status.json').stat().st_mtime if status else None)


def clock(seconds):
    ms = round(seconds * 1000)
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


def subtitles(marks):
    """One caption at a time: commercials first, then replays, else the shortest label in force (not the whole quarter)."""
    sure = [m for m in marks if m['confidence'] >= 0.5]
    cuts = sorted({t for m in sure for t in (m['start'], m['end'])})
    spans = []
    for a, b in zip(cuts, cuts[1:]):
        on = [m for m in sure if m['start'] <= a and m['end'] >= b]
        if not on:
            continue
        label = min(on, key=lambda m: (m['kind'] != 'commercials', m['kind'] != 'replay', m['end'] - m['start']))['label']
        if spans and spans[-1][2] == label and spans[-1][1] == a:
            spans[-1][1] = b
        else:
            spans.append([a, b, label])
    spans = spans or [[359998, 359999, ' ']]    # an empty file would not be offered by Jellyfin
    return ''.join(f'{i}\n{clock(a)} --> {clock(b)}\n{t}\n\n' for i, (a, b, t) in enumerate(spans, 1))


def replace_text(path, text):
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text, encoding='utf8')
    tmp.replace(path)


def published(video, folder):
    """Other names of this same file under folder (the recording is hard-linked into the library)."""
    if not folder:
        return []
    me = video.stat()
    return [p for p in Path(folder).rglob('*.ts')
            if p.resolve() != video and (p.stat().st_dev, p.stat().st_ino) == (me.st_dev, me.st_ino)]


def run(video, plays, info, sidecar=None, final=False):
    breaks = real_breaks(read_json(video.parent / 'marks' / f"commercials-{info['part']}.json"))
    replays = read_json(video.parent / 'marks' / f"replays-{info['part']}.json").get('marks', [])
    marks, trusted = place(labels(plays, final), plays, info['began'], breaks, info['length'], info['gaps'], replays)
    out = video.parent / 'marks' / f"segments-{info['part']}.json"
    out.parent.mkdir(exist_ok=True)
    body = dict(version=1, source=video.name, tool=VERSION, complete=info['complete'], lined_up=trusted, marks=marks)
    replace_text(out, json.dumps(body, indent=2))
    commercials.refresh(video, sidecar)     # a labeled timeout can move where a skip lands
    text = subtitles(marks)
    for name in [video] + published(video, sidecar):
        replace_text(name.with_name(name.stem + '.segments.srt'), text)
    return trusted


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video')
    p.add_argument('--event', help='ESPN game id, if the folder title does not find it')
    p.add_argument('--follow', action='store_true', help='keep labeling while the game records')
    p.add_argument('--published', default=os.getenv('ANTENNA_ARCHIVE'),
                   help='folder holding a linked copy of the recording, which gets the labels too')
    a = p.parse_args(argv)
    if hasattr(os, 'nice'):
        os.nice(10)
    video = Path(a.video).resolve()
    while a.follow and not video.exists():
        time.sleep(5)
    event, trusted, failures = a.event, False, 0
    while True:
        info = about(video)
        done = info['complete'] or (info['age'] or 0) > 600
        try:
            if info['began'] is None:
                raise LookupError
            event = event or find_event(info['title'], info['began'])
            if not event:
                raise LookupError
            answer = get(f'{API}summary?event={event}')
            trusted = run(video, strip_plays(answer), info, a.published, is_final(answer))
            failures = 0
        except Exception:        # try again next minute
            failures += 1
        if not a.follow or (done and (not failures or failures > 5)):
            break
        time.sleep(60)
    if failures:
        print('Could not label: no start time, game not found, or play-by-play unreachable.')
        return 1
    print('Labels written, lined up with the video.' if trusted else
          'Labels written as guesses only: not enough commercial breaks matched.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
