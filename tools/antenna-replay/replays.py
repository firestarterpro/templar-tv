"""Find the replays a broadcast shows during a game, from the wipe around them or the logo on them.

    python replays.py "<video>"        after the recording has ended (it decodes the whole picture, once or twice)

Needs only Python and ffmpeg. The video is read, never changed.

Nothing about a channel is built in. Two things are learned from each recording:
1. The wipe. Most broadcasts cover the cut into and out of a replay with a short animation, always the same ones.
   So pictures that flash by and come back again and again are its wipes. Which lead in and which lead out
   follows from their order, and a replay is what lies between one of each.
2. The replay logo, tried when no wipes come out (ABC's is see-through). Some broadcasts take the score away
   during a replay and show a small logo instead. What is often on screen in just those moments is that logo,
   and a replay is where it shows.
A broadcast that does neither gets no replay marks. Checked by eye on 2026-12-27: all 53 marks in a KFAA game (by wipe) and
all 19 in the second half of an ABC game (by logo) were replays. Other stations are untested.
A replay that runs into a commercial break can be missed.

Writes marks/replays-N.json, in the shape of the other marks (see INTERFACES.md). segments.py adds them to the
labels.
"""
import argparse, collections, itertools, json, os, re, subprocess as sp, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import commercials as c, segments

VERSION = 'replays 1'
FLAGS = getattr(sp, 'CREATE_NO_WINDOW', 0)
W, H, FPS = 32, 18, 10
SIZE = W * H
FAST = 14               # average brightness change between two pictures (of 255) while a wipe passes
ALIKE = 0.06            # share of a picture's points that may differ between two showings of a wipe
OFTEN = 5               # a wipe is seen at least this many times
ONE = 2.0               # seconds within which pictures belong to the same wipe
SHORTEST, LONGEST = 2.5, 45     # seconds of a replay
THREADS = 6             # for decoding
WORKERS = 4             # processes that work out the edges
ENOUGH = 5              # replays, below which the other way is tried
BOX_W, BOX_H = 48, 36   # a replay logo fits in this, on a picture of 320 x 180
LOGO_SIZE = 60          # edge points it has at least
LOGO_ON = 0.55          # share of them showing. Seen: 0.63 and up on replays, 0.48 at most elsewhere


def decode(video, graph, size):
    """The pictures a filter makes of the whole video, one by one. Always from the start: in a recording with a
    jump in its clock, a seek lands on another moment than commercials.py counts."""
    with sp.Popen(['ffmpeg', '-nostdin', '-v', 'quiet', '-threads', str(THREADS), '-i', str(video), '-an', '-sn',
                   '-filter_complex', f'[0:v:0]{graph}[out]', '-map', '[out]', '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1'],
                  stdout=sp.PIPE, creationflags=FLAGS) as proc:
        while len(picture := proc.stdout.read(size)) == size:
            yield picture


def frames(video):
    """Small gray pictures of the whole video, FPS a second, as one block of bytes."""
    return b''.join(decode(video, f'fps={FPS},scale={W}:{H}:flags=area,format=gray', SIZE))


def passing(data, skip=()):
    """[(seconds, bits)] of the pictures that differ much from both neighbours, outside `skip` spans."""
    n, out, last = len(data) // SIZE, [], 0
    view = [data[k * SIZE:(k + 1) * SIZE] for k in range(n)]
    for k in range(1, n):
        change = sum(map(abs, map(int.__sub__, view[k], view[k - 1]))) / SIZE
        if k > 1 and last > FAST and change > FAST:
            at = (k - 1) / FPS
            if not any(a <= at <= b for a, b in skip):
                out.append((at, bits(view[k - 1])))
        last = change
    return [x for x in out if x[1] is not None]


def bits(picture):
    """One bit per point: brighter than the picture's middle or not. None for a flat picture."""
    if max(picture) - min(picture) < 40:
        return None
    middle = sorted(picture)[SIZE // 2]
    return int(bytes(49 if v > middle else 48 for v in picture), 2)


def moments(times, apart=ONE):
    """Times with those closer together than `apart` taken as one."""
    out = []
    for t in sorted(times):
        if not out or t - out[-1][-1] > apart:
            out.append([t])
        else:
            out[-1].append(t)
    return [sum(m) / len(m) for m in out]


def wipes(found):
    """[[seconds, ...]]: for each kind of wipe, when it was shown. A long wipe can come out as two kinds."""
    limit = int(ALIKE * SIZE)
    near = [[j for j, (_, other) in enumerate(found) if (mine ^ other).bit_count() <= limit] for _, mine in found]
    kinds, used = [], set()
    counts = [len(moments(found[j][0] for j in group)) for group in near]
    for i in sorted(range(len(found)), key=lambda i: -counts[i]):
        if counts[i] < OFTEN:
            break
        if i not in used:
            fresh = [j for j in near[i] if j not in used]
            used.update(near[i])
            times = moments(found[j][0] for j in fresh)
            if len(times) >= OFTEN:
                kinds.append(times)
    return kinds


def roles(shown):
    """{kind: 1 leads in, -1 leads out} from [(seconds, kind)], by whether its partner comes after or before."""
    lean = collections.Counter()
    for k, (t, kind) in enumerate(shown):
        after = shown[k + 1][0] - t if k + 1 < len(shown) else 1e9
        before = t - shown[k - 1][0] if k else 1e9
        if min(after, before) <= LONGEST:
            lean[kind] += 1 if after < before else -1
    role = {kind: 1 if lean[kind] > 0 else -1 for _, kind in shown}
    for _ in range(5):          # then by the roles of the neighbours, until nothing changes
        lean = collections.Counter()
        for k, (t, kind) in enumerate(shown):
            if k + 1 < len(shown) and shown[k + 1][0] - t <= LONGEST:
                lean[kind] -= role[shown[k + 1][1]]
            if k and t - shown[k - 1][0] <= LONGEST:
                lean[kind] -= role[shown[k - 1][1]]
        new = {kind: 1 if lean[kind] > 0 else -1 if lean[kind] < 0 else role[kind] for kind in role}
        if new == role:
            break
        role = new
    return role


def pair(kinds):
    """[(start, end)] of replays."""
    shown = []
    for t, kind in sorted((t, kind) for kind, times in enumerate(kinds) for t in times):
        if shown and t - shown[-1][0] <= ONE:
            shown[-1][1].append(kind)
        else:
            shown.append([t, [kind]])
    # Two kinds that keep showing up together are parts of one wipe.
    parent = list(range(len(kinds)))

    def top(k):
        while parent[k] != k:
            k = parent[k]
        return k
    together = collections.Counter((a, b) for _, ks in shown for a in ks for b in ks if a < b)
    for (a, b), n in together.items():
        if n >= min(len(kinds[a]), len(kinds[b])) / 2:
            parent[top(b)] = top(a)
    shown = [(t, top(ks[0])) for t, ks in shown]
    role = roles(shown)
    return [(a, b) for (a, x), (b, y) in zip(shown, shown[1:])
            if role[x] == 1 and role[y] == -1 and SHORTEST <= b - a <= LONGEST]


# ---- the replay logo ----

def edges_of(video):
    """The edges in the picture, one set a second (see commercials.py)."""
    pictures = decode(video, f'scale={c.GW}:{c.GH}[s];' + c.graphic_graph('[s]').replace('[g]', ''), c.BITS * 2)
    out = []
    with ProcessPoolExecutor(WORKERS) as pool:
        while batch := list(itertools.islice(pictures, 64 * WORKERS)):      # a few at a time, they are large
            out += pool.map(c.edge_bits, batch, chunksize=16)
    return out


def runs(on, least, most=1e9):
    """[(first, end)] of the stretches where `on` is true."""
    out, i = [], 0
    while i < len(on):
        j = i
        while j < len(on) and on[j] == on[i]:
            j += 1
        if on[i] and least <= j - i <= most:
            out.append((i, j))
        i = j
    return out


def compact(masks):
    """Only the points in the BOX_W x BOX_H part of the picture that holds the most of them."""
    best = (0, masks)
    for top in range(0, c.GH - BOX_H + 1, BOX_H // 6):
        for left in range(0, c.GW - BOX_W + 1, BOX_W // 6):
            row = ((1 << BOX_W) - 1) << (c.GW - left - BOX_W)
            box = sum(row << (c.GW * (c.GH - 1 - r)) for r in range(top, top + BOX_H))
            part = [m & box for m in masks]
            best = max(best, (sum(m.bit_count() for m in part), part), key=lambda x: x[0])
    return best


def by_logo(edges, shown, skip=()):
    """[(start, end)] of replays. `shown` is the share of the score graphic showing, for each second."""
    n = min(len(edges), len(shown))
    out_of_play = [any(a <= t <= b for a, b in skip) for t in range(n)]
    shown = [1 if v is None else v for v in shown]
    gone = runs([shown[t] < c.GONE and not out_of_play[t] for t in range(n)], 3, LONGEST)
    normal = [t for t in range(n) if shown[t] > 0.6 and not out_of_play[t]][::8]
    if len(gone) < OFTEN or not normal:
        return []
    steady = [[c.often((e[k] for e in edges[a:b]), -(-6 * (b - a) // 10)) for k in range(4)] for a, b in gone]
    logo = [c.often((s[k] for s in steady), max(OFTEN, -(-len(gone) // 4)))
            & ~c.often((edges[t][k] for t in normal), max(1, int(0.4 * len(normal)))) for k in range(4)]
    size, logo = compact(logo)
    if size < LOGO_SIZE:
        return []
    on = [sum((x & m).bit_count() for x, m in zip(e, logo)) > LOGO_ON * size for e in edges[:n]]
    return runs([x and not o for x, o in zip(on, out_of_play)], SHORTEST, 2 * LONGEST)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}


def marks_file(video):
    m = re.fullmatch(r'Replay(?:-(\d+))?\.ts', video.name)
    return video.parent / 'marks' / f"replays-{m[1] or 1 if m else 1}.json"


def find(video):
    """([(start, end)], how they were found)"""
    ads = read_json(marks_file(video).with_name(marks_file(video).name.replace('replays', 'commercials')))
    skip = [(b['start'] - 1, b['end'] + 1) for b in segments.real_breaks(ads)]      # not the unsure ones: long replays look like that
    found = pair(wipes(passing(frames(video), skip)))
    if len(found) >= ENOUGH:
        return found, 'wipe'
    edges = edges_of(video)
    logo = by_logo(edges, c.graphic_shown(edges), skip)
    return (logo, 'logo') if len(logo) >= ENOUGH else ([], None)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video')
    a = p.parse_args(argv)
    video = Path(a.video).absolute()
    if hasattr(os, 'nice'):
        os.nice(19)
    out = marks_file(video)
    if str(read_json(video.parent / 'status.json').get('state', '')).startswith(('Starting', 'Waiting', 'Recording', 'Paused')):
        sys.exit('Still recording, run this when it has ended')
    began = time.time()
    found, how = find(video)
    out.parent.mkdir(exist_ok=True)
    tmp = out.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(version=1, source=video.name, tool=VERSION, complete=True, found_by=how, marks=[
        dict(start=round(s, 1), end=round(e, 1), confidence=0.9, id=None) for s, e in found]), indent=2), encoding='utf8')
    tmp.replace(out)
    print(f'{len(found)} replays (by {how}) in {time.time() - began:.0f} s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
