"""Find commercial breaks in a recording, write skip markers and log each distinct commercial.

    python commercials.py "<video>" [--library RECORDINGS_DIR] [--channel 29.1]
    python commercials.py "<video>" --follow        while it is still recording

Needs only Python and ffmpeg. The video is read, never changed or cut.

Writes (see INTERFACES.md):
  marks/commercials-N.json   every break found in part N, unsure ones with low confidence
                             (<name>.commercials.json for a video outside a recording folder)
  <name>.edl                 one "start end 3" line per sure break (3 = commercial)
  <name>.commercials.srt     the same breaks as subtitle lines, which Jellyfin can hand to the TV
In <library>/commercials:
  commercials.db             each distinct commercial and every time it aired
  clips/ad-000001.mp4        one small copy per distinct commercial

How a break is found: commercials meet in a moment of silence with a picture change, 15 or 30
seconds apart, again and again. Runs of those are looked for wherever the graphic that normally
sits on screen (the score, in a game) is gone. Studio talk and highlights are told apart by their
pictures. The mark starts at the first commercial. During a game it ends about 3 seconds before
the live picture is back with the score, past any sponsor reels, promos and bench shots, because
that is where a viewer wants to land. Elsewhere, and in recordings not titled "Game ...", it ends with
the last commercial, as other shows go on long before their logo is back. A stretch
without such a run is listed with low confidence and not offered for skipping.
"""
import argparse, bisect, collections, datetime as dt, json, os, re, sqlite3, subprocess as sp, sys, tempfile, time
from pathlib import Path

FLAGS = getattr(sp, 'CREATE_NO_WINDOW', 0)
W, H, FPS = 160, 90, 4
SPOTS = (15, 30)            # seconds. Others are rare, and 10 and 20 match too much by chance
SEVERAL = (45, 60, 75)      # commercials whose joint was missed
TOLERANCE = 0.7             # seconds a spot may differ from a standard length
GW, GH = 320, 180           # picture size for finding the on-screen graphic
STEEP = 6                   # brightness change that counts as an edge
STEADY = 0.4                # an edge there this often belongs to the graphic
WINDOW, STEP = 900, 60      # seconds: the graphic is relearned as programs change
MIN_PIXELS = 25
GONE = 0.4                  # share of the graphic showing, below which it is gone
SHORTEST_BREAK, JOIN = 30, 10
PAUSE = 0.12                # seconds of silence that can part two commercials
LEAD_IN = 3                 # a skip lands this long before the live picture
LABEL_ERROR = 3             # seconds a timeout label may end late
SILENCE = 'silencedetect=noise=-30dB:d=0.04'
SHORTEST_CHAIN = 44         # seconds of back-to-back commercials that make a break during a game
SHORTEST_ALONE = 55         # and outside one, where nothing else confirms it
IN_GAME = 60                # the graphic showing this shortly before a break means the game was on
LONGEST_BREAK = 420         # with the graphic away longer than this, it is halftime, not one break
MOMENTS = 5                 # a picture seen at more moments than this belongs to the program
BUSY = 2.9                  # picture changes a second; commercials stayed under 2.6
BUMPER = 10                 # seconds of station or network name between commercials
STUDIO_TAIL = 45            # outside play a skip runs on to the program's graphic only when it is this near
LATE_START = 75             # seconds of commercials that may come before the first one recognised
SHORT_TAIL = 75             # the most a labeled timeout may move a skip
MATCH_BITS = 10             # average differing bits (of 64) for two frames to be the same picture


# ---- reading the video ----

POSITIVE = bytes(49 if v >= 128 + STEEP else 48 for v in range(256))     # to the text "1" or "0"
NEGATIVE = bytes(49 if v <= 128 - STEEP else 48 for v in range(256))
BITS = GW * GH


def scan(video):
    """One decode pass: black and silent stretches, 4 hashes and 1 set of edges per second."""
    graph = (f'[0:v:0]scale={GW}:{GH},blackdetect=d=0.05:pix_th=0.10,split[a][b];'
             f'[a]fps={FPS},scale={W}:{H},format=gray[h];' + graphic_graph('[b]'))
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as log:
        planes = Path(tmp) / 'edges'
        cmd = ['ffmpeg', '-nostdin', '-nostats', '-hide_banner', '-v', 'info', '-i', str(video),
               '-filter_complex', graph, '-map', '[h]', '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1',
               '-map', '[g]', '-f', 'rawvideo', '-pix_fmt', 'gray', str(planes),
               '-map', '0:a:0', '-af', SILENCE, '-f', 'null', os.devnull]
        hashes, edges = [], []
        with sp.Popen(cmd, stdout=sp.PIPE, stderr=log, creationflags=FLAGS) as proc:
            while len(frame := proc.stdout.read(W * H)) == W * H:
                hashes.append(dhash(frame))
        log.seek(0)
        text = log.read().decode(errors='replace')
        if proc.returncode or not hashes:
            raise RuntimeError('ffmpeg could not read the video: ' + text[-400:])
        with planes.open('rb') as f:
            while len(both := f.read(BITS * 2)) == BITS * 2:
                edges.append(edge_bits(both))
    black = [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', text)]
    return black, silences(text, len(hashes) / FPS), hashes, edges


def graphic_graph(source):
    """ffmpeg filters that turn pictures into the two edge planes, one per second."""
    across, down = '0 0 0 -1 0 1 0 0 0', '0 -1 0 0 0 0 0 1 0'
    return (f"{source}fps=1,format=gray,split[x][y];[x]convolution=0m='{across}':0bias=128[gx];"
            f"[y]convolution=0m='{down}':0bias=128[gy];[gx][gy]vstack[g]")


def quick_scan(video, at):
    """(hashes, edges, silence) from second `at` to the end. Decodes key pictures and sound only,
    which is light enough to do while recording."""
    graph = (f'[0:v:0]scale={GW}:{GH},split[a][b];[a]fps={FPS},scale={W}:{H},format=gray[h];'
             + graphic_graph('[b]'))
    hashes, edges = [], []
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as log:
        planes = Path(tmp) / 'edges'
        cmd = ['ffmpeg', '-nostdin', '-nostats', '-hide_banner', '-v', 'info', '-skip_frame', 'nokey',
               '-ss', str(at), '-i', str(video), '-filter_complex', graph,
               '-map', '[h]', '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1',
               '-map', '[g]', '-f', 'rawvideo', '-pix_fmt', 'gray', str(planes),
               '-map', '0:a:0', '-af', SILENCE, '-f', 'null', os.devnull]
        with sp.Popen(cmd, stdout=sp.PIPE, stderr=log, creationflags=FLAGS) as proc:
            while len(frame := proc.stdout.read(W * H)) == W * H:
                hashes.append(dhash(frame))
        log.seek(0)
        text = log.read().decode(errors='replace')
        if planes.exists():
            with planes.open('rb') as f:
                while len(both := f.read(BITS * 2)) == BITS * 2:
                    edges.append(edge_bits(both))
    return hashes, edges, [(at + a, at + b) for a, b in silences(text, len(edges))]


def silences(log, length):
    starts = [float(x) for x in re.findall(r'silence_start: (-?[\d.]+)', log)]
    ends = [float(x) for x in re.findall(r'silence_end: (-?[\d.]+)', log)]
    return list(zip(starts, ends + [length] * (len(starts) - len(ends))))


def edge_bits(both, margin=4):
    """(rising across, rising down, falling across, falling down), one bit per pixel."""
    out = []
    for table in (POSITIVE, NEGATIVE):
        for plane in (both[:BITS], both[BITS:]):
            text = bytearray(plane.translate(table))
            text[:GW * margin] = text[-GW * margin:] = b'0' * (GW * margin)
            for row in range(margin, GH - margin):
                text[row * GW:row * GW + margin] = text[(row + 1) * GW - margin:(row + 1) * GW] = b'0' * margin
            out.append(int(bytes(text), 2))
    return tuple(out)


def dhash(gray):
    """64-bit difference hash of a W x H gray picture, or None for a flat (black) one."""
    cells = []
    for r in range(8):
        rows = range(r * H // 8, (r + 1) * H // 8)
        for c in range(9):
            a, b = c * W // 9, (c + 1) * W // 9
            cells.append(sum(sum(gray[y * W + a:y * W + b]) for y in rows) / (len(rows) * (b - a)))
    if max(cells) - min(cells) < 8:
        return None
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = bits << 1 | (cells[r * 9 + c] > cells[r * 9 + c + 1])
    return bits


# ---- finding breaks ----

def often(maps, need):
    """Bits set in at least `need` of the bitmaps. Counts are kept as binary digit planes."""
    digits = []
    for carry in maps:
        for i, plane in enumerate(digits):
            digits[i], carry = plane ^ carry, plane & carry
            if not carry:
                break
        if carry:
            digits.append(carry)
    if need >= 1 << len(digits):
        return 0
    more, equal = 0, (1 << BITS) - 1
    for i in range(len(digits) - 1, -1, -1):
        if need >> i & 1:
            equal &= digits[i]
        else:
            more |= equal & digits[i]
            equal &= ~digits[i]
    return more | equal


COLUMN = int(('1' + '0' * (GW - 1)) * GH, 2)
ROW = (1 << GW) - 1


def drop_lines(mask, vertical):
    """Letterbox and banner lines are long and straight; a logo is not."""
    for i in range(GW if vertical else GH):
        line = COLUMN >> i if vertical else ROW << (GW * i)
        if bin(mask & line).count('1') > 0.12 * (GH if vertical else GW):
            mask &= ~line
    return mask


def graphic_shown(edges):
    """For each second, the share of the on-screen graphic showing. None where there is none."""
    n, learned = len(edges), []
    for at in range(0, n, STEP):
        low = max(0, min(at + STEP // 2 - WINDOW // 2, n - WINDOW))
        sample = edges[low:low + WINDOW:3]
        need = max(1, -int(-STEADY * len(sample) // 1))
        masks = [drop_lines(often((e[k] for e in sample), need), k % 2 == 0) for k in range(4)]
        learned.append((sum(bin(m).count('1') for m in masks), masks))
    sizes = sorted(size for size, _ in learned if size >= MIN_PIXELS)
    if not sizes:
        return [None] * n
    # One graphic is followed: the one seen in most of the recording, which in a game is the score.
    # Where it is mostly away (halftime, studio shows) only scraps or another graphic are learned.
    # There the nearest good copy is used, so its absence still shows.
    big = [k for k, (size, _) in enumerate(learned) if size >= max(MIN_PIXELS, sizes[len(sizes) // 2] / 2)]

    def alike(a, b):
        (m, x), (n, y) = learned[a], learned[b]
        return sum(bin(p & q).count('1') for p, q in zip(x, y)) >= min(m, n) / 2

    families = {k: [f for f in big if alike(k, f)] for k in big}
    full = max(families.values(), key=len)
    out = []
    for k in range(len(learned)):
        size, masks = learned[min(full, key=lambda f: abs(f - k))]
        for e in edges[k * STEP:(k + 1) * STEP]:
            out.append(sum(bin(x & m).count('1') for x, m in zip(e, masks)) / size)
    return out


def gone_spans(shown, reach=4):
    """[start, end] seconds where the graphic is gone, smoothed over 9 seconds."""
    values = [1.0 if v is None else v for v in shown]
    spans, i, n = [], 0, len(values)
    low = [sorted(values[max(0, k - reach):k + reach + 1])[len(values[max(0, k - reach):k + reach + 1]) // 2] < GONE
           for k in range(n)]
    while i < n:
        j = i
        while j < n and low[j] == low[i]:
            j += 1
        if low[i]:
            if spans and i - spans[-1][1] <= JOIN:
                spans[-1][1] = j
            else:
                spans.append([i, j])
        i = j
    return [s for s in spans if s[1] - s[0] >= SHORTEST_BREAK]


def boundaries(black, silence, slack=0.3):
    """[(time, doubt)] where a black (or cut) stretch and a silent one meet, as between two commercials.

    Scenes in a program are cut in mid-sound: only a real pause or a black picture counts."""
    out, first = [], 0
    for a, b in sorted(black):
        while first < len(silence) and silence[first][1] + slack < a:
            first += 1
        near = first
        while near < len(silence) and silence[near][0] - slack <= b:
            near += 1
        if near > first:
            c, d = max(silence[first:near], key=lambda x: x[1] - x[0])
            lo, hi = max(a, c - slack), min(b, d + slack)
            if lo <= hi and (b > a or d - c >= PAUSE):
                mid = (lo + hi) / 2
                out.append((mid, doubt(max(hi - lo, d - c))))
    return one_a_second(out)


def one_a_second(marks):
    """Several pauses at one joint count once: the longest."""
    out = []
    for m in marks:
        if not out or m[0] - out[-1][0] > 1:
            out.append(m)
        elif m[1] > out[-1][1]:
            out[-1] = m
    return out


def doubt(width):
    """The change can be anywhere in a long pause, so its time is less sure."""
    return min(width, 1.2) / 2


def cuts(hashes):
    """Moments the whole picture changes, as tiny stretches."""
    return [(i / FPS, i / FPS) for i in range(1, len(hashes))
            if (x := hashes[i - 1]) is None or (y := hashes[i]) is None or bin(x ^ y).count('1') > 18]


def worth(a, b, lengths=SPOTS + SEVERAL):
    """How well the time between two boundaries fits one commercial, or a few run together. None when not."""
    gap, sure = b[0] - a[0], TOLERANCE + a[1] + b[1]
    for length in lengths:
        off = abs(gap - length)
        if off <= sure:
            return (length if length in SPOTS else 10) - 10 * off
    return None


def program_check(hashes):
    """is_program(a, b): whether the pictures between two times are the program, not commercials.
    A studio desk or a stats card keeps coming back, and live play changes far more than any commercial."""
    pictures = hashes[1::FPS]                       # one per second
    where, seen, turns = {}, {}, [t for t, _ in cuts(hashes)]
    for i, value in enumerate(pictures):
        for key in quarters(value) if value is not None else ():
            where.setdefault(key, []).append(i)

    def familiar(i):
        if i not in seen:
            value = pictures[i]
            near = {j for key in quarters(value) for j in where[key] if abs(j - i) > 20} if value is not None else ()
            # counted by moment, as a commercial can air a few times too
            seen[i] = len({j // 15 for j in near if bin(pictures[j] ^ value).count('1') <= 8}) > MOMENTS
        return seen[i]

    def is_program(a, b):
        span = range(int(a), min(int(b), len(pictures)))
        if b - a < 20 or not span:
            return False                            # a short spot can be one still picture
        again = sum(map(familiar, span)) / len(span)
        changes = bisect.bisect(turns, b) - bisect.bisect(turns, a)
        return again > (0.6 if b - a < 40 else 0.35) or changes / (b - a) > BUSY
    return is_program


def spot_chains(marks, is_program=lambda a, b: False, lengths=SPOTS + SEVERAL):
    """Runs of back-to-back spots, the best run first where they compete, returned in time order.
    A stray pause inside a commercial is stepped over."""
    if len(marks) < 2:
        return []
    best = [(0, None)] * len(marks)        # what the run from i on is worth, and its next boundary
    for i in range(len(marks) - 1, -1, -1):
        for j in range(i + 1, len(marks)):
            if marks[j][0] - marks[i][0] > max(SEVERAL) + 3:
                break
            value = worth(marks[i], marks[j], lengths)
            if value is not None and not is_program(marks[i][0], marks[j][0]):
                best[i] = max(best[i], (value + best[j][0], j), key=lambda x: x[0])
    first = i = max(range(len(marks)), key=lambda k: best[k][0])
    if best[i][1] is None:
        return []
    path = [i]
    while best[i][1] is not None:
        i = best[i][1]
        path.append(i)
    chain = [(marks[a][0], marks[b][0]) for a, b in zip(path, path[1:])]
    return spot_chains(marks[:first], is_program, lengths) + [chain] + spot_chains(marks[i + 1:], is_program, lengths)


def mostly_single(chain):
    return sum(b - a for a, b in chain if b - a < 40) >= 0.5 * sum(b - a for a, b in chain)


def tighter(marks, chain, is_program):
    """The runs inside a loose one when at most one joint in a row may be missing."""
    inside = [m for m in marks if chain[0][0] <= m[0] <= chain[-1][1]]
    return bridged(spot_chains(inside, is_program, SPOTS + SEVERAL[:1]))


def bridged(chains):
    """Runs with only a short bumper between them are one break."""
    out = []
    for run in (c for c in chains if len(c) > 1):
        if out and run[0][0] - out[-1][-1][1] <= BUMPER:
            out[-1] = out[-1] + run
        else:
            out.append(run)
    return out


def find_breaks(shown, marks, hashes=(), play=True):
    """[{start, end, confidence, spots, gone}], from runs of commercial-length spots and the graphic.

    A break starts at its first commercial. During a game it ends where the live picture comes back,
    not at the last commercial: sponsor reels, promos and bench shots often fill the time between.
    Other shows (play=False) go on long before their logo is back, so there it ends with the last
    commercial, and starts at the first joint after the logo went.
    `gone` is when the graphic went, or the start when there was none."""
    if all(v is None for v in shown):
        # no graphic to go by: only long runs of standard spots, and never trusted
        return [dict(start=round(chain[0][0], 2), end=round(chain[-1][1], 2), confidence=0.4, spots=chain)
                for chain in spot_chains(marks) if len(chain) >= 3 and chain[-1][1] - chain[0][0] >= 59]
    turns, is_program = [t for t, _ in cuts(hashes)], program_check(hashes)
    spans = gone_spans(shown)
    showing = [v is not None for v in shown]
    for a, b in spans:
        showing[a:b] = [False] * (b - a)

    def on(t):
        return 0 <= int(t) < len(showing) and showing[int(t)]

    def left(t):
        """When the graphic was last seen before a commercial starting at t, if that was recent.
        A recording can also begin during a break."""
        return next((x for x in range(int(t) + 4, max(-1, int(t) - IN_GAME), -1) if on(x)), 0 if t < IN_GAME else None)

    # the graphic may go a little after the first commercial starts, or be back before the last ends
    stretches = [[]]                        # boundaries, split where the program was on in between
    for m in marks:
        if on(m[0] - 4) and on(m[0]) and on(m[0] + 4):
            continue
        if stretches[-1] and sum(on(t) for t in range(int(stretches[-1][-1][0]) + 1, int(m[0]))) > 8:
            stretches.append([])
        stretches[-1].append(m)
    breaks = []
    for stretch in stretches:
        runs = spot_chains(stretch, is_program)
        chains = [c for c in runs if len(c) > 1]
        if not chains:
            continue
        last = int(chains[-1][-1][1])
        before = left(chains[0][0][0])
        if before is None and mostly_single(runs[0]) and left(runs[0][0][0]) is not None:
            chains, before = runs, left(runs[0][0][0])      # it began with a lone spot
        back = next((t for t in range(last - 4, len(shown)) if on(t)), None)
        if before is not None and back is not None and back - before <= LONGEST_BREAK:
            # the game stopped and went on again: one break, however it was filled
            # (a show has minute-long commercials without a pause, so lone spots count there too)
            if not play:
                if len(runs[-1]) == 1 and runs[-1][0][1] - runs[-1][0][0] < 20:
                    runs.pop()                  # a lone 15 seconds at the end is as likely chance
            chains = [[spot for c in (chains if play else runs) for spot in c]]
        else:
            chains = bridged(runs)
            # nothing to confirm a run made mostly of loose links: look for tighter ones there
            chains = [c for k, chain in enumerate(chains) for c in (
                [chain] if mostly_single(chain) or k == 0 and before is not None else tighter(stretch, chain, is_program))]
        for k, chain in enumerate(chains):
            game = before is not None and k == 0
            while not game and chain and chain[-1][1] - chain[-1][0] > 50:
                chain = chain[:-1]              # a loose end, with nothing to confirm it
            while not game and chain and chain[0][1] - chain[0][0] > 50:
                chain = chain[1:]
            if not chain:
                continue
            start, end = chain[0][0], chain[-1][1]
            length = sum(b - a for a, b in chain)
            if length < (SHORTEST_CHAIN if game and play else SHORTEST_ALONE) or not game and not mostly_single(chain):
                continue
            if game and not play:               # the logo goes as the commercials start
                start = next(m[0] for m in stretch if m[0] >= max(before - 4, start - LATE_START))
            elif play and back is not None and k == len(chains) - 1 and (
                    back - before <= LONGEST_BREAK if game else back - end <= STUDIO_TAIL):
                # the graphic fades in just after the cut to the live picture
                live = [t for t in turns if back - 5 <= t <= back]
                end = max(end - 5, (live[-1] if live else back - 1) - LEAD_IN)
            breaks.append(dict(start=round(start, 2), end=round(end, 2), confidence=0.9,
                               spots=[(round(x, 2), round(y, 2)) for x, y in chain],
                               gone=before + 1 if game else round(start, 2)))
    for a, b in spans:
        # replays, huddles and studio talk lose the graphic too: listed, but not offered
        if not any(br['start'] < b and br['end'] > a for br in breaks):
            breaks.append(dict(start=a + 1, end=b - LEAD_IN, confidence=0.4, spots=[], gone=a))
    return sorted(breaks, key=lambda br: br['start'])


# ---- recognising repeats ----

def fingerprint(hashes, a, b):
    return hashes[int((a + 0.25) * FPS):int((b - 0.25) * FPS)]


def quarters(value):
    """A hash in four labelled pieces: two near-identical hashes almost always share one."""
    return [(k, value >> (16 * k) & 0xFFFF) for k in range(4)]


class Index:
    """Finds the stored commercial that shares most of a spot's picture, however either was split."""
    def __init__(self):
        self.ads, self.where = {}, {}

    def add(self, ad, print_):
        self.ads[ad] = print_
        for at, value in enumerate(print_):
            if value is not None:
                for key in quarters(value):
                    self.where.setdefault(key, []).append((ad, at))

    def find(self, print_):
        votes = collections.Counter()
        for i, value in enumerate(print_):
            if value is not None:
                votes.update({(ad, at - i) for key in quarters(value) for ad, at in self.where.get(key, ())})
        usable = sum(v is not None for v in print_)
        need = max(FPS * 8, usable / 2)
        best = None
        for (ad, shift), _ in votes.most_common(20):
            other = self.ads[ad]
            close = sum(1 for i, v in enumerate(print_)
                        if v is not None and 0 <= i + shift < len(other) and other[i + shift] is not None
                        and bin(v ^ other[i + shift]).count('1') <= MATCH_BITS)
            if close >= need and (best is None or close > best[0]):
                best = (close, ad)
        return best and best[1]


class Catalog:
    def __init__(self, folder):
        self.folder = Path(folder)
        (self.folder / 'clips').mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folder / 'commercials.db', timeout=60)
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS ads(id INTEGER PRIMARY KEY, seconds REAL, hashes TEXT, clip TEXT, first_seen TEXT);
            CREATE TABLE IF NOT EXISTS airings(ad_id INTEGER, recording TEXT, offset REAL, aired_at TEXT,
                channel TEXT, UNIQUE(recording, offset));''')
        self.index = Index()
        for ad, hashes in self.db.execute('SELECT id, hashes FROM ads'):
            self.index.add(ad, json.loads(hashes))

    def forget(self, recording):
        """Running a recording again replaces its airings instead of doubling them."""
        self.db.execute('DELETE FROM airings WHERE recording=?', (recording,))

    def add(self, print_, seconds, first_seen, video, start):
        ad = self.index.find(print_)
        if ad is not None:
            return ad, False
        ad = self.db.execute('INSERT INTO ads(seconds, hashes, first_seen) VALUES(?,?,?)',
                             (seconds, json.dumps(print_), first_seen)).lastrowid
        clip = f'clips/ad-{ad:06d}.mp4'
        sp.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', f'{start:.2f}', '-i', str(video),
                '-t', f'{seconds:.2f}', '-map', '0:v:0', '-map', '0:a:0', '-vf', 'scale=-2:480',
                '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '26', '-pix_fmt', 'yuv420p',
                '-c:a', 'aac', '-b:a', '96k', str(self.folder / clip)], check=True, creationflags=FLAGS, timeout=600)
        self.db.execute('UPDATE ads SET clip=? WHERE id=?', (clip, ad))
        self.index.add(ad, print_)
        return ad, True

    def log(self, ad, recording, offset, aired_at, channel):
        self.db.execute('INSERT OR REPLACE INTO airings VALUES(?,?,?,?,?)',
                        (ad, recording, round(offset, 1), aired_at, channel))


# ---- one recording ----

VERSION = 'commercials 3'


def local(stamp):
    """ISO text to a naive local time, so it compares with status.json's start."""
    try:
        return dt.datetime.fromisoformat(stamp).replace(tzinfo=None)
    except (TypeError, ValueError):
        return None


def about(video):
    """What is known about one video: see INTERFACES.md. Unknown values stay None."""
    video = Path(video).resolve()
    folder = video.parent
    m = re.fullmatch(r'(?:Replay|Recording)(?:-(\d+))?\.ts', video.name)
    status = None
    if m:
        try:
            status = json.loads((folder / 'status.json').read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            pass
    name = folder.name if status is not None else video.stem
    part = int(m[1] or 1) if status is not None else 1
    status = status or {}
    start = local(status.get('start'))
    if not start and (d := re.match(r'(\d{4}-\d\d-\d\d)[- ](\d\d)-(\d\d)-(\d\d)', name)):
        start = local(f'{d[1]}T{d[2]}:{d[3]}:{d[4]}')
    channel = None
    raw = 'Recording.ts' if part == 1 else f'Recording-{part}.ts'
    try:
        lines = (folder / 'channels.jsonl').read_text(encoding='utf8').splitlines() if status else []
    except OSError:
        lines = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('part') == raw:
            channel = row.get('channel')
            start = local(row.get('at')) or start
    if part > 1 and channel is None and not any(raw in line for line in lines):
        start = None                        # a later part with no known start time
    # the same recording keeps one id locally ("date time title") and once published
    recording = re.sub(r'[^A-Za-z0-9]+', '-', name).strip('-') + (f'-{part}' if part > 1 else '')
    return dict(recording=recording, start=start, channel=channel, part=part, recorder=m is not None and bool(status),
                game=bool(re.search(r'\bGame\b', recording)),        # recordings of games are titled so
                complete=not str(status.get('state', '')).startswith(('Starting', 'Recording')))


def published(video, folder):
    """Other names of this same file under folder (live_publish.py links the recording there)."""
    if not folder:
        return []
    me = video.stat()
    return [p for p in Path(folder).rglob('*.ts')
            if p.resolve() != video and (p.stat().st_dev, p.stat().st_ino) == (me.st_dev, me.st_ino)]


def clock(seconds):
    ms = round(seconds * 1000)
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


def replace_text(path, text):
    """A reader never sees half a file."""
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')      # commercials.py and segments.py can both be writing
    tmp.write_text(text, encoding='utf8')
    tmp.replace(path)


def part_file(video, info, kind):
    if info['recorder']:
        return video.parent / 'marks' / f"{kind}-{info['part']}.json"
    return video.with_suffix(f'.{kind}.json')


def read_marks(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def wait_for_play(marks, labels):
    """After some timeouts the score comes back while a sponsored stats card still fills the screen.
    Where segments.py has labeled the timeout, its end tells when the ball was live again."""
    for mark in marks:
        for stop in labels:
            live = stop['end'] - LEAD_IN - LABEL_ERROR
            if (stop['kind'] == 'timeout' and min(mark['confidence'], stop['confidence']) >= 0.5
                    and stop['start'] <= mark['start'] < stop['end'] and 10 < live - mark['end'] < SHORT_TAIL
                    and not any(x['kind'] == 'freethrows' and x['start'] < stop['end'] + 5 and x['end'] > mark['end']
                                for x in labels)):
                mark['end'] = round(live, 2)


def write_marks(video, info, breaks, complete, sidecar=None):
    marks = [dict(start=br['start'], end=br['end'], confidence=br['confidence'], id=None,
                  ads=br.get('ids', []), gone=br.get('gone', br['start'])) for br in breaks]
    return publish(video, info, dict(version=1, source=video.name, tool=VERSION, complete=complete, marks=marks), sidecar)


def refresh(video, sidecar=None):
    """segments.py calls this when it has new labels."""
    video = Path(video).resolve()
    info = about(video)
    body = read_marks(part_file(video, info, 'commercials'))
    before = json.dumps(body)
    wait_for_play(body.get('marks', []), read_marks(part_file(video, info, 'segments')).get('marks', []))
    if json.dumps(body) != before:
        publish(video, info, body, sidecar)


def publish(video, info, body, sidecar):
    wait_for_play(body['marks'], read_marks(part_file(video, info, 'segments')).get('marks', []))
    out = part_file(video, info, 'commercials')
    out.parent.mkdir(exist_ok=True)
    replace_text(out, json.dumps(body, indent=2))
    sure = [m for m in body['marks'] if m['confidence'] >= 0.5]
    edl = ''.join(f"{m['start']:.2f}\t{m['end']:.2f}\t3\n" for m in sure)
    # Jellyfin serves a subtitle file beside a video, so the TV can ask for the marks that way.
    # The last line is never reached: it keeps the file from being empty before the first break.
    spans = [(m['start'], m['end']) for m in sure] + [(359998, 359999)]
    srt = ''.join(f'{i}\n{clock(a)} --> {clock(b)}\nCommercial break\n\n' for i, (a, b) in enumerate(spans, 1))
    for name in [video] + published(video, sidecar):
        replace_text(name.with_suffix('.edl'), edl)
        replace_text(name.with_name(name.stem + '.commercials.srt'), srt)
    return out


def follow(video, sidecar=None, every=60, patience=600):
    """Mark breaks while the recording grows. Stops when it ends, or stops growing for `patience` seconds."""
    video = Path(video).resolve()
    hashes, edges, silence, size, grown = [], [], [], -1, time.monotonic()
    while True:
        info = about(video)
        now = video.stat().st_size if video.exists() else 0
        if now != size:
            size, grown = now, time.monotonic()
        done = now > 0 and info['complete'] or time.monotonic() - grown > patience
        if now:
            at = len(edges)
            new_hashes, new_edges, new_silence = quick_scan(video, at)
            # the newest seconds are still being written: read them again next time
            keep = len(new_edges) if done else max(0, len(new_edges) - 2)
            edges += new_edges[:keep]
            hashes += new_hashes[:keep * FPS]
            hashes += [None] * (len(edges) * FPS - len(hashes))
            silence += [(a, b) for a, b in new_silence if a < at + keep]
            # key pictures place a cut only roughly, so the time comes from the silence
            turns = [t for t, _ in cuts(hashes)]
            marked = [((a + b) / 2, doubt(b - a)) for a, b in silence if b - a >= PAUSE
                      and (i := bisect.bisect_left(turns, a - 0.7)) < len(turns) and turns[i] <= b + 0.7]
            write_marks(video, info, find_breaks(graphic_shown(edges), one_a_second(marked), hashes, info['game']), False, sidecar)
        if done:
            return
        time.sleep(every)


def process(video, library, channel=None, sidecar=None):
    video = Path(video).resolve()
    info = about(video)
    recording, start = info['recording'], info['start']
    channel = channel or info['channel']
    black, silence, hashes, edges = scan(video)
    catalog = Catalog(library)
    new, logged = 0, 0
    with catalog.db:
        catalog.forget(recording)
        marked = boundaries(black + cuts(hashes), silence)
        breaks = find_breaks(graphic_shown(edges), marked, hashes, info['game'])
        for br in breaks:
            br['ids'] = []
            if br['confidence'] < 0.5:
                continue
            for a, b in br['spots']:
                aired = (start + dt.timedelta(seconds=a)).isoformat(timespec='seconds') if start else None
                print_ = fingerprint(hashes, a, b)
                if sum(h is not None for h in print_) < FPS * 2:
                    continue
                ad, fresh = catalog.add(print_, round(b - a, 2), aired, video, a)
                catalog.log(ad, recording, a, aired, channel)
                br['ids'].append(ad)
                new += fresh
                logged += 1
    catalog.db.close()
    out = write_marks(video, info, breaks, info['complete'], sidecar)
    return dict(recording=recording, channel=channel, breaks=breaks, airings=logged, new_commercials=new, marks=out)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video')
    p.add_argument('--library', default=os.getenv('ANTENNA_LIBRARY') or Path(__file__).resolve().parent / 'Recordings',
                   help='recording library; the commercial log goes in its commercials folder')
    p.add_argument('--channel')
    p.add_argument('--follow', action='store_true',
                   help='mark breaks while the recording grows, then do the full pass when it ends')
    p.add_argument('--published', default=os.getenv('ANTENNA_ARCHIVE'),
                   help='folder holding a linked copy of the recording, which gets the marks too')
    a = p.parse_args()
    if hasattr(os, 'nice'):
        os.nice(10)
    if a.follow:
        while not Path(a.video).exists():
            time.sleep(5)
        follow(a.video, a.published)
    r = process(a.video, Path(a.library) / 'commercials', a.channel, a.published)
    sure = [b for b in r['breaks'] if b['confidence'] >= 0.5]
    print(f"{len(sure)} breaks marked ({sum(b['end'] - b['start'] for b in sure) / 60:.1f} min), "
          f"{len(r['breaks']) - len(sure)} unsure, {r['airings']} airings, {r['new_commercials']} new commercials")
