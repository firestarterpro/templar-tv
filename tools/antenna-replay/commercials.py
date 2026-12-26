"""Find commercial breaks in a recording, write skip markers and log each distinct commercial.

    python commercials.py "<video>" [--library RECORDINGS_DIR] [--channel 29.1]

Needs only Python and ffmpeg. The video is read, never changed or cut.

Writes (see INTERFACES.md):
  marks/commercials-N.json   every break found in part N, unsure ones with low confidence
                             (<name>.commercials.json for a video outside a recording folder)
  <name>.edl                 one "start end 3" line per sure break (3 = commercial)
In <library>/commercials:
  commercials.db             each distinct commercial and every time it aired
  clips/ad-000001.mp4        one small copy per distinct commercial

A break is a run of spots of standard length (15, 30 s and so on), each separated by a
black and silent moment. A spot only counts while the on-screen channel or score graphic
is gone, so live play is not marked.
"""
import argparse, datetime as dt, json, os, re, sqlite3, subprocess as sp, sys, tempfile
from pathlib import Path

FLAGS = getattr(sp, 'CREATE_NO_WINDOW', 0)
W, H, FPS = 160, 90, 4
SPOTS = (5, 10, 15, 20, 30, 45, 60, 90)
TOLERANCE = 0.7             # seconds a spot may differ from a standard length
LONGEST_BREAK = 480
EDGE = 80                   # gradient strength counted as an edge
BUG_SHARE = 0.5             # a pixel with an edge this often belongs to the on-screen graphic
BUG_MIN_PIXELS = 25
MATCH_BITS = 10             # average differing bits (of 64) for two frames to be the same picture


# ---- reading the video ----

def scan(video):
    """One decode pass: black and silent stretches, and two tiny pictures per sample."""
    graph = (f'[0:v:0]scale=320:180,blackdetect=d=0.05:pix_th=0.10,fps={FPS},scale={W}:{H},format=gray,split[g][e];'
             f"[e]sobel,lut=y='if(gt(val,{EDGE}),1,0)'[b];[g][b]vstack[v]")
    cmd = ['ffmpeg', '-nostdin', '-nostats', '-hide_banner', '-v', 'info', '-i', str(video),
           '-filter_complex', graph, '-map', '[v]', '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1',
           '-map', '0:a:0', '-af', 'silencedetect=noise=-50dB:d=0.1', '-f', 'null', os.devnull]
    hashes, edges = [], []
    size = W * H
    with tempfile.TemporaryFile() as log:
        with sp.Popen(cmd, stdout=sp.PIPE, stderr=log, creationflags=FLAGS) as proc:
            while len(frame := proc.stdout.read(size * 2)) == size * 2:
                hashes.append(dhash(frame[:size]))
                edges.append(clear_border(frame[size:]))
        log.seek(0)
        text = log.read().decode(errors='replace')
    if proc.returncode or not hashes:
        raise RuntimeError('ffmpeg could not read the video: ' + text[-400:])
    black = [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', text)]
    starts = [float(x) for x in re.findall(r'silence_start: (-?[\d.]+)', text)]
    ends = [float(x) for x in re.findall(r'silence_end: (-?[\d.]+)', text)]
    ends += [len(hashes) / FPS] * (len(starts) - len(ends))
    return black, list(zip(starts, ends)), hashes, edges


def clear_border(plane, margin=3):
    """Drop picture edges (letterbox lines), which are there during commercials too."""
    out = bytearray(plane)
    blank = bytes(margin)
    out[:W * margin] = bytes(W * margin)
    out[-W * margin:] = bytes(W * margin)
    for row in range(margin, H - margin):
        out[row * W:row * W + margin] = blank
        out[(row + 1) * W - margin:(row + 1) * W] = blank
    return bytes(out)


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

def boundaries(black, silence, slack=0.3):
    """Times where the picture is black and the sound silent at once."""
    out = []
    for a, b in black:
        for c, d in silence:
            lo, hi = max(a, c - slack), min(b, d + slack)
            if lo <= hi:
                mid = (lo + hi) / 2
                if not out or mid - out[-1] > 1:
                    out.append(mid)
                break
    return out


def bug_presence(edges):
    """For each sample, whether the persistent on-screen graphic shows. None if there is none."""
    sample = edges[::max(1, len(edges) // 1500)]
    need = BUG_SHARE * len(sample)
    mask = bytes(1 if column.count(1) >= need else 0 for column in zip(*sample))
    pixels = mask.count(1)
    if pixels < BUG_MIN_PIXELS:
        return None
    wanted = int.from_bytes(mask, 'big')
    return [bin(int.from_bytes(e, 'big') & wanted).count('1') >= 0.6 * pixels for e in edges]


def share(presence, a, b):
    part = presence[int((a + 0.5) * FPS):max(int((b - 0.5) * FPS), int((a + 0.5) * FPS) + 1)]
    return sum(part) / len(part) if part else 0.0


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


def find_breaks(marks, presence, known=lambda a, b: False):
    """[{start, end, sure, spots}]. presence is None when the recording has no steady graphic."""
    breaks = []
    for chain in spot_chains(marks):
        runs = [[]]
        for a, b in chain:
            if presence is None or known(a, b) or share(presence, a, b) < 0.3:
                runs[-1].append((a, b))
            else:
                runs.append([])
        for run in runs:
            if not run:
                continue
            start, end = run[0][0], run[-1][1]
            seen = sum(known(a, b) for a, b in run)
            if end - start < 29 or end - start > LONGEST_BREAK:
                continue
            sure = (presence is not None and len(run) >= 2 and end - start >= 44) or seen * 2 >= len(run)
            if not sure and presence is None and not (len(run) >= 3 and end - start >= 59):
                continue
            breaks.append(dict(start=round(start, 2), end=round(end, 2), sure=bool(sure),
                               spots=[(round(a, 2), round(b, 2)) for a, b in run]))
    return breaks


# ---- recognising repeats ----

def fingerprint(hashes, a, b):
    return hashes[int((a + 0.25) * FPS):int((b - 0.25) * FPS)]


def same_ad(x, y):
    """Compare two hash lists, allowing them to start up to a second apart."""
    if abs(len(x) - len(y)) > FPS * 1.5:
        return False
    for shift in range(-FPS, FPS + 1):
        pairs = [(a, b) for a, b in zip(x[max(0, shift):], y[max(0, -shift):]) if a is not None and b is not None]
        if len(pairs) >= 0.6 * min(len(x), len(y)):
            # most frames must agree, so one shared end card is not enough
            close = sum(bin(a ^ b).count('1') <= MATCH_BITS for a, b in pairs)
            if close >= 0.75 * len(pairs):
                return True
    return False


class Catalog:
    def __init__(self, folder):
        self.folder = Path(folder)
        (self.folder / 'clips').mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folder / 'commercials.db', timeout=60)
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS ads(id INTEGER PRIMARY KEY, seconds REAL, hashes TEXT, clip TEXT, first_seen TEXT);
            CREATE TABLE IF NOT EXISTS airings(ad_id INTEGER, recording TEXT, offset REAL, aired_at TEXT,
                channel TEXT, UNIQUE(recording, offset));''')
        self.ads = [(i, s, json.loads(h)) for i, s, h in self.db.execute('SELECT id, seconds, hashes FROM ads')]
        self.earlier = []

    def forget(self, recording):
        """Running a recording again replaces its airings instead of doubling them."""
        self.earlier = [r[0] for r in self.db.execute('SELECT ad_id FROM airings WHERE recording=?', (recording,))]
        self.db.execute('DELETE FROM airings WHERE recording=?', (recording,))

    def heard_elsewhere(self, print_, seconds):
        """Seen airing in another recording: evidence that a spot really is a commercial."""
        found = self.match(print_, seconds)
        return found is not None and bool(
            self.db.execute('SELECT 1 FROM airings WHERE ad_id=? LIMIT 1', (found,)).fetchone())

    def match(self, print_, seconds):
        for ad, length, other in self.ads:
            if abs(length - seconds) <= 1.5 and same_ad(print_, other):
                return ad
        return None

    def add(self, print_, seconds, first_seen, video, start):
        ad = self.match(print_, seconds)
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
        self.ads.append((ad, seconds, print_))
        return ad, True

    def log(self, ad, recording, offset, aired_at, channel):
        self.db.execute('INSERT OR REPLACE INTO airings VALUES(?,?,?,?,?)',
                        (ad, recording, round(offset, 1), aired_at, channel))


# ---- one recording ----

VERSION = 'commercials 1'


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


def process(video, library, channel=None):
    video = Path(video).resolve()
    info = about(video)
    recording, start = info['recording'], info['start']
    channel = channel or info['channel']
    black, silence, hashes, edges = scan(video)
    catalog = Catalog(library)
    new, logged = 0, 0
    with catalog.db:
        catalog.forget(recording)
        breaks = find_breaks(boundaries(black, silence), bug_presence(edges),
                             lambda a, b: catalog.heard_elsewhere(fingerprint(hashes, a, b), b - a))
        for br in breaks:
            br['ids'] = []
            if not br['sure']:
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
    marks = [dict(start=br['start'], end=br['end'], confidence=0.9 if br['sure'] else 0.4, id=None,
                  ads=br['ids']) for br in breaks]
    body = dict(version=1, source=video.name, tool=VERSION, complete=info['complete'], marks=marks)
    if info['recorder']:
        out = video.parent / 'marks' / f"commercials-{info['part']}.json"
    else:
        out = video.with_suffix('.commercials.json')
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(body, indent=2), encoding='utf8')
    video.with_suffix('.edl').write_text(
        ''.join(f"{br['start']:.2f}\t{br['end']:.2f}\t3\n" for br in breaks if br['sure']), encoding='utf8')
    return dict(recording=recording, channel=channel, breaks=breaks, airings=logged, new_commercials=new, marks=out)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video')
    p.add_argument('--library', default=os.getenv('ANTENNA_LIBRARY') or Path(__file__).resolve().parent / 'Recordings',
                   help='recording library; the commercial log goes in its commercials folder')
    p.add_argument('--channel')
    a = p.parse_args()
    if hasattr(os, 'nice'):
        os.nice(10)
    r = process(a.video, Path(a.library) / 'commercials', a.channel)
    sure = [b for b in r['breaks'] if b['sure']]
    print(f"{len(sure)} breaks marked ({sum(b['end'] - b['start'] for b in sure) / 60:.1f} min), "
          f"{len(r['breaks']) - len(sure)} unsure, {r['airings']} airings, {r['new_commercials']} new commercials")
