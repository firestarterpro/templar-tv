"""Read the closed captions out of an antenna recording.

    python captions.py "<video.ts>" [out.txt]      one "h:mm:ss text" line per caption line

Needs only Python, and never decodes the picture: captions travel in the header of each picture, so this
is a plain read of the file. The main English captions (CC1) are kept. Times are seconds of the video.

Captions are the broadcaster's text: keep the output private, never in this repository.
"""
import sys
from pathlib import Path

PACKET, CHUNK = 188, 188 * 50000
WRAP = 1 << 33
JUMP = 10 * 90000           # a bigger step back in time is a break in the stream
REACH = 5                   # packets of a picture searched for its captions
CHARS = {0x2a: 'á', 0x5c: 'é', 0x5e: 'í', 0x5f: 'ó', 0x60: 'ú', 0x7b: 'ç', 0x7c: '÷', 0x7d: 'Ñ', 0x7e: 'ñ', 0x7f: ' '}
SPECIAL = '®°½¿™¢£♪à èâêîôû'
EXTENDED = {0x26: "'", 0x29: "'", 0x2a: '-', 0x2e: '"', 0x2f: '"'}


def payload(packet):
    kind = packet[3] >> 4 & 3
    if not kind & 1:
        return b''
    return packet[5 + packet[4]:] if kind & 2 else packet[4:]


def video_pid(data):
    """The packet id of the first video stream, or None."""
    for at in range(0, len(data) - PACKET + 1, PACKET):
        if data[at] == 0x47 and data[at + 1] & 0x40:
            body = payload(data[at:at + PACKET])
            if body[:3] == b'\0\0\1' and len(body) > 3 and 0xe0 <= body[3] <= 0xef:
                return (data[at + 1] & 0x1f) << 8 | data[at + 2]
    return None


def time_of(body):
    """The show time in a picture's packet header, in 90 kHz ticks."""
    if len(body) < 14 or not body[7] & 0x80:
        return None
    b = body[9:14]
    return (b[0] >> 1 & 7) << 30 | b[1] << 22 | b[2] >> 1 << 15 | b[3] << 7 | b[4] >> 1


def pairs_in(data):
    """The caption byte pairs of field 1 in one picture's header."""
    out, at = [], data.find(b'GA94\3')
    while at >= 0:
        flags = data[at + 5] if at + 5 < len(data) else 0
        if flags & 0x40:
            for k in range(at + 7, at + 7 + 3 * (flags & 31), 3):
                if k + 2 < len(data) and data[k] & 7 == 4:      # valid, field 1
                    pair = data[k + 1] & 0x7f, data[k + 2] & 0x7f
                    if pair != (0, 0):
                        out.append(pair)
        at = data.find(b'GA94\3', at + 5)
    return out


def pictures(path):
    """(time, pairs) of each picture that carries captions, in stored order."""
    with open(path, 'rb') as f:
        head = f.read(CHUNK)
        shift = next((k for k in range(PACKET) if head[k::PACKET][:20] == b'\x47' * 20), None)
        if shift is None:
            raise ValueError('not a transport stream')
        pid = video_pid(head[shift:])
        if pid is None:
            raise ValueError('no video stream')
        f.seek(shift)
        first, low, rest = 0x40 | pid >> 8, pid & 255, b''
        while True:
            more = f.read(CHUNK)
            data = rest + more
            n = len(data) // PACKET
            ones, twos = data[1::PACKET], data[2::PACKET]
            stop, k = n if not more else n - 200, 0     # the last pictures wait for the next chunk
            while 0 <= (k := ones.find(first, k)) < stop:
                if twos[k] == low and data[k * PACKET] == 0x47:
                    body = payload(data[k * PACKET:(k + 1) * PACKET])
                    when, found = time_of(body), 1
                    for j in range(k + 1, min(n, k + 200)):
                        if found == REACH or (twos[j] == low and ones[j] == first):
                            break
                        if twos[j] == low and ones[j] & 0x5f == pid >> 8:
                            body += payload(data[j * PACKET:(j + 1) * PACKET])
                            found += 1
                    if when is not None:
                        yield when, pairs_in(body)
                k += 1
            if not more:
                return
            rest = data[max(0, stop) * PACKET:]


def in_order(found):
    """(seconds, pair) in the order shown. Pictures are stored in another order than they are shown."""
    base = last = None
    run, done = [], 0
    for when, pairs in found:
        if last is None:
            base = when
        elif last - when > WRAP // 2:
            base -= WRAP
        elif last - when > JUMP:        # the clock was set back: go on from where the video was
            yield from sorted(run, key=lambda x: x[0])
            done = max((t for t, _ in run), default=done)
            run, base = [], when - int(done * 90000)
        last = when
        run += [((when - base) / 90000, p) for p in pairs]
        if len(run) > 4000:
            run.sort(key=lambda x: x[0])
            yield from run[:-500]
            run = run[-500:]
    yield from sorted(run, key=lambda x: x[0])


def text_lines(shown):
    """[(seconds, text)]: the caption lines of CC1, each at the time its first letter arrived."""
    out, line, began = [], '', None
    mine, before, popped = True, None, []
    pop = False

    def finish():
        nonlocal line, began
        text = ' '.join(line.split())
        if text:
            (popped if pop else out).append((began, text))
        line, began = '', None

    for at, (a, b) in shown:
        if a == 0:
            continue
        if 0x10 <= a <= 0x1f:                   # a control code, sent twice
            if (a, b) == before:
                before = None
                continue
            before = (a, b)
            mine = a < 0x18
            if not mine:
                continue
            if a == 0x11 and 0x30 <= b <= 0x3f:
                line, began = line + SPECIAL[b - 0x30], at if began is None else began
            elif a in (0x12, 0x13) and 0x20 <= b <= 0x3f:       # replaces the letter before it
                line = line[:-1] + (EXTENDED.get(b, line[-1:]) if a == 0x12 else line[-1:])
            elif a == 0x14 and 0x20 <= b <= 0x2f:
                if b == 0x21:
                    line = line[:-1]
                elif b in (0x20, 0x25, 0x26, 0x27, 0x29):
                    finish()
                    pop = b == 0x20
                elif b == 0x2d:
                    finish()
                elif b == 0x2f:                 # a prepared caption appears now
                    finish()
                    out += [(at, t) for _, t in popped]
                    popped = []
                elif b == 0x2e:
                    line, began, popped = '', None, []
            elif b >= 0x40:                     # a new row
                finish()
            elif line and a == 0x11:            # a style change takes the place of a space
                line += ' '
            continue
        before = None
        if not mine or a < 0x20:
            continue
        for c in (a, b):
            if c >= 0x20:
                line += CHARS.get(c, chr(c))
                began = at if began is None else began
    finish()
    return out


def read(video):
    return text_lines(in_order(pictures(video)))


def clock(seconds):
    s = int(seconds)
    return f'{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}'


def as_text(lines):
    return ''.join(f'{clock(t)} {text}\n' for t, text in lines)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    result = as_text(read(sys.argv[1]))
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(result, encoding='utf8')
    else:
        print(result, end='')
