"""Keep unlinked TV timeshift files open and hand them over in small checked pieces.

The TV deletes each numbered file's name soon after creating it, so a file can only
be read by a process that opened it in time (the name lasts about 12 to 25 ms). A Holder is one such process on the TV.
It talks to the local ADB server directly, so every piece has a length and a timeout.
"""
import os, re, socket, struct, threading, time

ADB_SERVER = ('127.0.0.1', int(os.getenv('ANDROID_ADB_SERVER_PORT', '5037')))
WORKER = r"""while read op a b; do
case $op in
O) f=1; n=0; end=$((SECONDS+b)); while [ $SECONDS -le $end ]; do { exec 3<&5; f=0; break; } 5<"$a"; n=$((n+1)); [ $((n%8)) = 0 ] && sleep 0.002; done 2>/dev/null; echo "OPEN $f" >&2;;
S) toybox dd bs=65536 skip=$a count=0 <&3 >/dev/null 2>&1; toybox dd bs=1 skip=$b count=0 <&3 >/dev/null 2>&1; echo "SKIP" >&2;;
N) end=$((SECONDS+b)); n=0; while [ $SECONDS -le $end ]; do
  if [ ! -e "$a" ]; then (set -C; : > "$a") 2>/dev/null; { exec 3<&5; echo "OPEN 0" >&2; continue 2; } 5<"$a"; fi
  sleep 0.3; n=$((n+1)); [ $((n%30)) = 0 ] && echo "WAIT" >&2; done 2>&2; echo "OPEN 1" >&2;;
R) toybox dd bs=$a count=$b <&3; echo "END" >&2;;
esac
done"""


class Stalled(Exception):
    pass


def _recv(s, n):
    b = bytearray()
    while len(b) < n:
        x = s.recv(n - len(b))
        if not x:
            raise ConnectionError('ADB closed the stream')
        b += x
    return bytes(b)


def _ask(s, text):
    s.sendall(b'%04x' % len(text) + text.encode())
    if _recv(s, 4) != b'OKAY':
        raise ConnectionError(_recv(s, int(_recv(s, 4), 16)).decode(errors='replace'))


class Holder:
    def __init__(self, tv, timeout=10):
        self.s = socket.create_connection(ADB_SERVER, timeout=timeout)
        try:
            _ask(self.s, 'host:transport:' + tv)
            _ask(self.s, 'shell,v2,raw:' + WORKER)
        except BaseException:
            self.s.close()
            raise

    def _send(self, line):
        d = (line + '\n').encode()
        self.s.sendall(struct.pack('<BI', 0, len(d)) + d)

    def _wait(self, mark, timeout, alive=None):
        out, err, end = bytearray(), '', time.monotonic() + timeout
        try:
            while True:
                self.s.settimeout(max(.01, min(alive or timeout, end - time.monotonic())))
                kind, n = struct.unpack('<BI', _recv(self.s, 5))
                d = _recv(self.s, n)
                if kind == 1:
                    out += d
                elif kind == 2:
                    err += d.decode(errors='replace')
                    if mark in err and err.endswith('\n'):
                        return bytes(out), err
                elif kind == 3:
                    raise ConnectionError('Holder exited')
        except socket.timeout:
            raise Stalled(f'no reply in {timeout}s after {len(out)} bytes')

    def open(self, path, seconds):
        self._send(f'O {path} {seconds}')
        return 'OPEN 0' in self._wait('OPEN', seconds + 15)[1]

    def renew(self, path, seconds):
        """Wait until the TV removes the name, make the file again at once and hold it. Blocks."""
        self._send(f'N {path} {seconds}')
        return 'OPEN 0' in self._wait('OPEN', seconds + 15, alive=40)[1]

    def skip(self, position):
        """Only valid once, before the first read."""
        self._send(f'S {position // 65536} {position % 65536}')
        self._wait('SKIP', 20)

    def read(self, block=65536, count=32, timeout=12):
        self._send(f'R {block} {count}')
        data, err = self._wait('END', timeout)
        m = re.search(r'(\d+) bytes', err)
        if m and int(m[1]) != len(data):
            raise Stalled(f'TV sent {m[1]} bytes, {len(data)} arrived')
        return data

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class Head:
    """Follow the TV's own log for the exact position it is writing at in its looping buffer."""
    LINE = re.compile(r'new fragment \S*\[time:\d+ start:(\d+) end:(\d+)\]')

    def __init__(self, tv, tag='AM_DEBUG'):
        self.tv, self.tag = tv, tag
        self.stopped = False
        self.reset()
        threading.Thread(target=self._run, daemon=True).start()

    def reset(self):
        self.end, self.laps, self.seen = None, 0, 0.0

    def _run(self):
        while not self.stopped:
            s = None
            try:
                s = socket.create_connection(ADB_SERVER, timeout=10)
                _ask(s, 'host:transport:' + self.tv)
                _ask(s, f'shell,v2,raw:logcat -v brief -T 1 {self.tag}:I *:S')
                s.settimeout(15)
                text = ''
                while not self.stopped:
                    kind, n = struct.unpack('<BI', _recv(s, 5))
                    d = _recv(s, n)
                    if kind == 3:
                        break
                    text += d.decode(errors='replace')
                    *lines, text = text.split('\n')
                    for m in filter(None, map(self.LINE.search, lines)):
                        end = int(m[2])
                        if self.end is not None and end < self.end - 65536:
                            self.laps += 1
                        self.end, self.seen = end, time.monotonic()
            except (OSError, ConnectionError, ValueError):
                pass
            finally:
                if s:
                    s.close()
            time.sleep(1)
