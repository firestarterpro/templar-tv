"""Collect the stat claims a broadcast crew makes, from the closed captions of a recording.

    python stat_claims.py "<recording folder>/Replay.ts" [--library RECORDINGS_DIR]
    python stat_claims.py --import list.csv [--library RECORDINGS_DIR]      add a list made by hand

What counts (the owner, 2026-12-26): any unusual stat-style claim, such as "30 points, 10 assists and 3 steals
in a month". Not checked against anything, no sources, and no background facts such as college or draft place.

captions.py reads the captions. Word rules then pick the passages that put a number or a rank beside a stat and a
stretch of time. In the breaks commercials.py marked, only those that name a player or team of the game count.
The claim is kept in the crew's own words as captioned, typos included. Rules are used because the small language
model tried on the server dropped real claims and changed others. They lean towards keeping too much: on the two
games they were made with they found 104 of the 110 claims on a list made by hand, and over half of all rows were
not on that list, some of them claims it had missed and many plain play.

Who it is about is the player or team named in the claim, or with a "?" the last one named before it. Names come
from ESPN's box score. Without it that column stays empty.

Run it after commercials.py. Running it again replaces the rows of that recording, never those made by hand.

Writes <recording>/claims/claims-N.json and captions-N.txt, and for all games <library>/claims/claims.db and
claims.csv. All of it is the broadcaster's text: private, never in this repository.
"""
import argparse, csv, json, os, re, sqlite3, sys, time
from pathlib import Path

import captions, segments

VERSION = 'stat claims 1'
COLUMNS = ('game', 'recording_time', 'subject', 'timeframe', 'claim', 'caption_words', 'how')

WORDS = ('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen '
         'seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred').split()
RANKS = 'first second third fourth fifth sixth seventh eighth ninth tenth'.split()
NUMBER = re.compile(r'\d|\b(' + '|'.join(WORDS + RANKS + ['last in', 'number one', 'most', 'fewest', 'best', 'never', 'nobody', 'no one', 'every']) + r')\b', re.I)
STAT = re.compile(r"""\b(points?|scor(?:ed|ing|er|ers|es)|assists?|dimes|rebound\w*|boards|blocks?|blocked|steals?|threes?|from\ (?:three|deep|distance|the\ (?:field|line|floor))
    |free\ throws?|field\ goal|shoot(?:ing|s|er)|percent\w*|double[- ]doubles?|triple[- ]doubles?|turnovers?|rating|pace|charges?|challenge[sd]?|minutes|starts?
    |lineups?|wins?|won|loss(?:es)?|lost|losing|records?|unbeaten|undefeated|clutch|all[- ]stars?|games?|halves|half|quarters?|attempts?|ball|night|stat\w*)\b|%|\b\d+\ and\ \d+\b|\b\d+-\d+\b""", re.I | re.X)
SPAN = re.compile(r"""\b(seasons?|this\ (?:year|month|week)|last\ (?:year|month|week|night|game|time|\w+\ (?:games?|starts|seasons|years|halves|attempts|quarters|trips))|years?|since|career|ever|history|all[- ]time
    |straight|in\ a\ row|consecutive|streak|months?|january|february|march|april|november|december|october|christmas|decade
    |in\ the\ (?:league|nba|association|west|east|conference)|(?:the|an?)\ (?:league|nba)|nba|league|averag\w+|(?:a|per)\ (?:game|night|contest)|franchise|record|rank\w*
    |leads?|leading|leader|most|fewest|best|highest|lowest|youngest|teenager|rookie|previous|only\ (?:player|team|one)|first\ (?:time|team|player)|calendar|against\ (?:them|this)|on\ the\ road|at\ home|when\ (?:he|they|leading|trailing)|high|combined|already|now|for\ his\ last)\b""", re.I | re.X)
AROUND, LONGEST = 1, 700      # sentences of context, letters in one passage


COUNT = r'(?:\d+|' + '|'.join(WORDS) + ')'
STRONG = re.compile(rf'\d%|\b{COUNT} (?:for|of|out of|and) (?:the |his |her |their |its |last )*{COUNT}\b(?! seconds)|\bpoints in \d|\bstreak\b'
                    r'|\bun(?:beaten|defeated)\b|\bnever (?:seen|had|been|done)\b|\b(?:games?|time) where\b', re.I)


# Figures of the game being played, or none at all. They are taken out before looking for a number.
NOISE = re.compile(rf"""\b(?:two|three|four|2|3|4)[- ]point(?:er|ers)?\b(?!\ (?:percentage|shooting|shooter))|\b{COUNT}[- ]point[- ](?:lead|game|deficit|shot|play|advantage)
    |\b(?:first|second|third|fourth|last|both|two|1st|2nd|3rd|4th)\ (?:of\ the\ )?(?:quarters?|half|foul|one|shot|unit|free\ throw|chance|effort|point\ guard|miss)\b
    |\b(?:first|second)\ (?:team|personal)\ foul|\bteam\ fouls?|\b{COUNT}\ (?:team\ )?fouls?\b|\b(?:a|the|for|big|another|hits|from|his|open|corner|long|deep)\ threes?\b(?!\ point)
    |\b(?:two|2)\ for\ (?:one|1)\b|\bone\ of\ (?:the|his|those|them|our)\b|\b(?:this|that|the|no|any|which|every|good|big|only|just)\ one\b
    |\b[\d.:]+\ (?:seconds?|minutes?)?\ ?(?:left|to\ go|to\ play|remaining|on\ the)\b|\b{COUNT}\ (?:and\ a\ half\ )?(?:seconds?|minutes?|timeouts?|guys|months?|days?|hours?|teams|coaches)\b
    |\$[\d.,]+|\b(?:19|20)\d\ds?\b|\b(?:at|by)\ \d+:\d\d|\b5G\b|\bat\ (?:his|her|its|their)\ best|\bbest\ (?:in\ (?:the\ )?business|friend|buy)|\bmost\ of\ the|\bmost\ (?:likely|important)""", re.I | re.X)


def sentences(lines):
    """[(seconds, sentence)] from caption lines. '>>' marks a new speaker, '♪' music."""
    text, marks = '', []
    for at, line in lines:
        line = re.sub(r'\[[^\]]*\]|\([^)]*\)|♪', ' ', line).replace('>>', ' \n ')
        marks.append((len(text), at))
        text += line + ' '
    out, k = [], 0
    for m in re.finditer(r'[^\n]+?(?:(?<!\b[A-Z])[.?!]+(?=\s)|\n|$)', text):
        words = ' '.join(m[0].split())
        while k + 1 < len(marks) and marks[k + 1][0] <= m.start() + len(m[0]) - len(m[0].lstrip()):
            k += 1
        if words:
            out.append((marks[k][1], words))
    return out


def telling(sents, i):
    """A number or rank in this sentence, with a stat and a stretch of time in it or right beside it,
    or a shape that hardly ever means anything else, such as 4 for 25."""
    said = NOISE.sub(' ', sents[i][1])
    if STRONG.search(re.sub(r'\b(?:two|2) for (?:one|1)\b', ' ', sents[i][1], flags=re.I)):
        return True
    around = ' '.join(s for _, s in sents[max(0, i - AROUND):i + AROUND + 1])
    return NUMBER.search(said) and STAT.search(around) and SPAN.search(around)


def shortlist(sents):
    """[{at, heard, claim}]: passages that may hold a claim, joined where they touch. `heard` has the words around it."""
    hits = [i for i in range(len(sents)) if telling(sents, i)]
    out, i = [], 0
    while i < len(hits):
        j = i
        while j + 1 < len(hits) and hits[j + 1] - hits[j] <= 2 and sum(len(s) for _, s in sents[hits[i]:hits[j + 1] + 1]) < LONGEST - 200:
            j += 1
        part = sents[max(0, hits[i] - AROUND):hits[j] + AROUND + 1]
        out.append(dict(at=sents[hits[i]][0], heard=' '.join(s for _, s in part),
                        claim=' '.join(sents[h][1] for h in hits[i:j + 1])))
        i = j + 1
    return out


# ---- who and when ----

def names_in(summary):
    """{word to look for: full name} of both teams, from ESPN's game summary."""
    people = [a['athlete'].get('displayName', '') for team in summary.get('boxscore', {}).get('players', [])
              for a in (team.get('statistics') or [{}])[0].get('athletes', []) if a.get('athlete')]
    people += [i['athlete'].get('displayName', '') for team in summary.get('injuries', [])
               for i in team.get('injuries', []) if i.get('athlete')]
    out, unsure = {}, set()

    def add(word, name):
        if out.setdefault(word, name) != name:
            unsure.add(word)            # two players share it
    for name in filter(None, dict.fromkeys(people)):
        words = re.sub(r'\s+(?:Jr\.?|Sr\.?|I{2,3}|IV)$', '', name).split()
        add(words[-1].lower(), name)
        if len(words) > 1:
            add(words[0], name)         # first names only as written, "Max" but not "max"
    for team in summary.get('boxscore', {}).get('teams', []):
        t = team.get('team', {})
        for word in (t.get('name'), t.get('location'), t.get('abbreviation')):
            if word and len(word) > 2:
                add(word.lower(), t['name'])
        if t.get('name') == 'Mavericks':
            add('mavs', 'Mavericks')
    return {w: n for w, n in out.items() if w not in unsure}


def mentions(text, names):
    """Names in the order they are said, each once."""
    found = []
    for word, name in names.items():
        flags = 0 if word[0].isupper() else re.I
        found += [(m.start(), name) for m in re.finditer(rf'\b{re.escape(word)}\b', text, flags)]
    return list(dict.fromkeys(name for _, name in sorted(found)))


def subject(claim, before, names):
    said = mentions(claim, names)
    if said:
        return ' and '.join(said[:2])
    earlier = [m for m in re.split(r'(?<=[.?!])\s', before) if mentions(m, names)]
    return mentions(earlier[-1], names)[-1] + '?' if earlier else ''


MONTHS = 'January|February|March|April|October|November|December'
TIMES = [(re.compile(rx, re.I), name) for rx, name in (
    (rf'\b(?:last|past|previous|first) (?:{COUNT})(?: (?:games?|starts?|seasons?|years?|months?|weeks?|halves|attempts|quarters|trips|outings|contests))?\b', None),
    (rf'\b(?:{COUNT}) (?:straight|consecutive|in a row)(?: games?| wins?| losses)?\b|\b(?:{COUNT})[- ]game \w+ streak\b', None),
    (r'\bcareer\b', 'career'), (r'\b(?:in|of) (?:NBA |league |franchise )?history\b|\ball[- ]time\b', 'history'),
    (r'\bChristmas\b', 'Christmas'), (rf'\b(?:{MONTHS})\b(?! \d)', None),
    (r'\b(?:this|last|calendar) (?:year|month|week)\b', None), (r'\bseason\b|\bin the (?:league|NBA|association)\b|\bthe league\b|\ba game\b|\bper game\b|\baverag', 'season'),
    (r'\blast (?:game|night|time)\b', None), (r'\bstreak\b', 'streak'),
    (r'\btonight\b|\bthis game\b|\balready\b|\bso far\b|\b(?:this|first|second|third|fourth) (?:half|quarter)\b', 'this game'))]


def timeframe(claim, heard):
    """The stretch of time the claim is about: the crew's words for it, or a plain name. '' when none is said."""
    for text in (claim, heard):
        for rx, name in TIMES:
            if m := rx.search(text):
                return name or m[0].lower()
    return ''


# ---- one recording ----

def collect(sents, names, ads=()):
    """[{at, subject, timeframe, claim, heard}] of one recording. A break's mark also covers the talk before play
    goes on, so a passage inside one is kept if it names a player or team of this game."""
    rows = []
    for p in shortlist(sents):
        if any(a <= p['at'] < b for a, b in ads) and not mentions(p['heard'], names):
            continue
        before = ' '.join(s for at, s in sents if p['at'] - 30 <= at < p['at'])
        rows.append(dict(at=p['at'], subject=subject(p['claim'], before, names),
                         timeframe=timeframe(p['claim'], p['heard']), claim=p['claim'], heard=p['heard']))
    return rows


def open_db(folder):
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / 'claims.db', timeout=60)
    db.execute(f"CREATE TABLE IF NOT EXISTS claims(recording TEXT, {', '.join(c + ' TEXT' for c in COLUMNS)})")
    return db


def save(folder, recording, rows, how='rules'):
    """Put a recording's rows in the shared list in place of its earlier ones of the same kind."""
    db = open_db(folder)
    with db:
        db.execute('DELETE FROM claims WHERE recording=? AND how=?', (recording, how))
        db.executemany(f"INSERT INTO claims VALUES({','.join('?' * (len(COLUMNS) + 1))})",
                       [(recording, *(r.get(c, '') for c in COLUMNS[:-1]), how) for r in rows])
    everything = db.execute(f"SELECT {', '.join(COLUMNS)} FROM claims ORDER BY game, recording_time, how").fetchall()
    db.close()
    tmp = folder / f'claims.csv.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8-sig', newline='') as f:        # the mark makes Excel read it as UTF-8
        csv.writer(f).writerows([COLUMNS, *everything])
    tmp.replace(folder / 'claims.csv')


def add_list(path, folder):
    """A list made by hand, with the same columns. Rows of a game listed before are replaced."""
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    for game in dict.fromkeys(r['game'] for r in rows):
        save(folder, game, [r for r in rows if r['game'] == game], 'by hand')
    return len(rows)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video', nargs='?')
    p.add_argument('--import', dest='by_hand', metavar='CSV')
    p.add_argument('--library', default=os.getenv('ANTENNA_LIBRARY') or Path(__file__).resolve().parent / 'Recordings')
    p.add_argument('--event', help='ESPN game id, if the folder title does not find it')
    a = p.parse_args(argv)
    shared = Path(a.library) / 'claims'
    if a.by_hand:
        print(add_list(a.by_hand, shared), 'rows added')
        return 0
    if not a.video:
        p.error('give a video, or --import')
    if hasattr(os, 'nice'):
        os.nice(19)
    video = Path(a.video).absolute()
    info, began = segments.about(video), time.time()
    if not info['complete']:
        sys.exit('Still recording, run this when it has ended')
    names = {}
    try:
        event = a.event or info['began'] and segments.find_event(info['title'], info['began'])
        if event:
            names = names_in(segments.get(f'{segments.API}summary?event={event}'))
    except Exception as e:              # the claims matter more than the names
        print('No names from ESPN:', type(e).__name__)
    lines = captions.read(video)
    ads = segments.real_breaks(segments.read_json(video.parent / 'marks' / f"commercials-{info['part']}.json"))
    rows = collect(sentences(lines), names, [(b['start'], b['end']) for b in ads])
    out = video.parent / 'claims'
    out.mkdir(exist_ok=True)
    segments.replace_text(out / f"captions-{info['part']}.txt", captions.as_text(lines))
    segments.replace_text(out / f"claims-{info['part']}.json", json.dumps(
        dict(version=1, source=video.name, tool=VERSION, captions=bool(lines), claims=rows), indent=2, ensure_ascii=False))
    part = f" part {info['part']}" if info['part'] > 1 else ''
    game = f"{video.parent.name[:10]} {re.sub('^Game ', '', info['title'] or '')}{part}"
    save(shared, video.parent.name + part, [dict(game=game, recording_time=captions.clock(r['at']), subject=r['subject'],
         timeframe=r['timeframe'], claim=r['claim'], caption_words=r['heard']) for r in rows])
    print(f'{len(rows)} claims from {len(lines)} caption lines in {time.time() - began:.0f} s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
