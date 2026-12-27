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

A break is a stretch where the channel or score graphic that normally sits on screen is
gone. On real recordings black-and-silent moments were too rare to rely on. The end of a mark
is pulled in a few seconds, because skipping program is worse than showing a bit of an ad.
Single commercials inside a break are told apart by silent picture cuts spaced 15, 30 s
and so on. A stretch without at least two of them is listed but not offered for skipping.
"""
import argparse, bisect, collections, datetime as dt, json, os, re, sqlite3, subprocess as sp, sys, tempfile, time
from pathlib import Path

FLAGS = getattr(sp, 'CREATE_NO_WINDOW', 0)
W, H, FPS = 160, 90, 4
SPOTS = (10, 15, 20, 30, 45, 60, 90)
TOLERANCE = 0.7             # seconds a spot may differ from a standard length
GW, GH = 320, 180           # picture size for finding the on-screen graphic
STEEP = 6                   # brightness change that counts as an edge
STEADY = 0.4                # an edge there this often belongs to the graphic
WINDOW, STEP = 900, 60      # seconds: the graphic is relearned as programs change
MIN_PIXELS = 25
GONE = 0.4                  # share of the graphic showing, below which it is gone
SHORTEST_BREAK, JOIN = 30, 10
TRIM_END = 3
SILENCE = 'silencedetect=noise=-30dB:d=0.04'
MOST_EARLY, MOST_LATE = 30, 75   # how far a mark's edges may be pulled in to its first and last spot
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
    out, n = [None] * len(edges), len(edges)
    for at in range(0, n, STEP):
        low = max(0, min(at + STEP // 2 - WINDOW // 2, n - WINDOW))
        sample = edges[low:low + WINDOW:3]
        need = max(1, -int(-STEADY * len(sample) // 1))
        masks = [drop_lines(often((e[k] for e in sample), need), k % 2 == 0) for k in range(4)]
        size = sum(bin(m).count('1') for m in masks)
        if size < MIN_PIXELS:
            continue
        for i in range(at, min(at + STEP, n)):
            out[i] = sum(bin(e & m).count('1') for e, m in zip(edges[i], masks)) / size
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
    """Times where a black (or cut) stretch and a silent one meet."""
    out, first = [], 0
    for a, b in sorted(black):
        while first < len(silence) and silence[first][1] + slack < a:
            first += 1
        if first < len(silence):
            c, d = silence[first]
            lo, hi = max(a, c - slack), min(b, d + slack)
            if lo <= hi:
                mid = (lo + hi) / 2
                if not out or mid - out[-1] > 1:
                    out.append(mid)
    return out


def cuts(hashes):
    """Moments the whole picture changes, as tiny stretches."""
    return [(i / FPS, i / FPS) for i in range(1, len(hashes))
            if (x := hashes[i - 1]) is None or (y := hashes[i]) is None or bin(x ^ y).count('1') > 18]


def is_spot(length):
    return any(abs(length - s) <= TOLERANCE for s in SPOTS)


def spot_chains(marks):
    """Runs of back-to-back spots. A stray black moment inside a commercial is stepped over."""
    longest = max(SPOTS) + TOLERANCE
    best = [(0.0, [])] * len(marks)        # seconds covered and the boundaries used, from i on
    for i in range(len(marks) - 1, -1, -1):
        best[i] = (0.0, [marks[i]])
        for j in range(i + 1, len(marks)):
            gap = marks[j] - marks[i]
            if gap > longest:
                break
            if is_spot(gap):
                total, path = best[j]
                # prefer more time covered, then more (shorter) spots
                if (total + gap, len(path) + 1) > (best[i][0], len(best[i][1])):
                    best[i] = (total + gap, [marks[i]] + path)
    chains, i = [], 0
    while i < len(marks):
        path = best[i][1]
        if len(path) > 1:
            chains.append(list(zip(path, path[1:])))
            i = marks.index(path[-1])
            if len(best[i][1]) < 2:
                i += 1
        else:
            i += 1
    return chains


def find_breaks(shown, marks):
    """[{start, end, confidence, spots}] from the graphic, lined up with sound and picture cuts."""
    breaks = []
    if all(v is None for v in shown):
        # no graphic to go by: only long runs of standard spots, and never trusted
        for chain in spot_chains(marks):
            if len(chain) >= 3 and chain[-1][1] - chain[0][0] >= 59:
                breaks.append(dict(start=round(chain[0][0], 2), end=round(chain[-1][1], 2),
                                   confidence=0.4, spots=chain))
        return breaks
    for a, b in gone_spans(shown):
        near = [m for m in marks if a - 4 <= m <= b + 1]
        spots = [s for chain in spot_chains(near) for s in chain]
        if len(spots) >= 2:
            # A real break holds commercials of standard length. Its edges are where they start
            # and stop: the graphic goes early (bench, highlights) and comes back late.
            start = min(max(spots[0][0], a), a + MOST_EARLY)
            end = max(min(spots[-1][1], b - TRIM_END), b - MOST_LATE)
            confidence = 0.9
        else:
            # replays, huddles and studio talk lose the graphic too: listed, but not offered
            start, end, confidence = a + 1, b - TRIM_END, 0.4
        breaks.append(dict(start=round(start, 2), end=round(end, 2), confidence=confidence,
                           spots=[(round(x, 2), round(y, 2)) for x, y in spots]))
    return breaks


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

VERSION = 'commercials 2'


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
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text, encoding='utf8')
    tmp.replace(path)


def write_marks(video, info, breaks, complete, sidecar=None):
    sure = [br for br in breaks if br['confidence'] >= 0.5]
    marks = [dict(start=br['start'], end=br['end'], confidence=br['confidence'], id=None,
                  ads=br.get('ids', [])) for br in breaks]
    body = dict(version=1, source=video.name, tool=VERSION, complete=complete, marks=marks)
    if info['recorder']:
        out = video.parent / 'marks' / f"commercials-{info['part']}.json"
    else:
        out = video.with_suffix('.commercials.json')
    out.parent.mkdir(exist_ok=True)
    replace_text(out, json.dumps(body, indent=2))
    edl = ''.join(f"{br['start']:.2f}\t{br['end']:.2f}\t3\n" for br in sure)
    # Jellyfin serves a subtitle file beside a video, so the TV can ask for the marks that way.
    # The last line is never reached: it keeps the file from being empty before the first break.
    spans = [(br['start'], br['end']) for br in sure] + [(359998, 359999)]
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
            marked = [(a + b) / 2 for a, b in silence
                      if (i := bisect.bisect_left(turns, a - 0.7)) < len(turns) and turns[i] <= b + 0.7]
            marked = [m for i, m in enumerate(marked) if not i or m - marked[i - 1] > 1]
            write_marks(video, info, find_breaks(graphic_shown(edges), marked), False, sidecar)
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
        breaks = find_breaks(graphic_shown(edges), marked)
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
