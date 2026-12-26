"""Keep unlinked TV timeshift files open and hand them over in small checked pieces.

The TV deletes each numbered file's name soon after creating it, so a file can only
be read by a process that opened it in time (the name lasts about 12 to 25 ms). A Holder is one such process on the TV.
It talks to the local ADB server directly, so every piece has a length and a timeout.
"""
import os, re, socket, struct, time

ADB_SERVER = ('127.0.0.1', int(os.getenv('ANDROID_ADB_SERVER_PORT', '5037')))
WORKER = r"""while read op a b; do
case $op in
O) f=1; n=0; end=$((SECONDS+b)); while [ $SECONDS -le $end ]; do { exec 3<&5; f=0; break; } 5<"$a"; n=$((n+1)); [ $((n%8)) = 0 ] && sleep 0.002; done 2>/dev/null; echo "OPEN $f" >&2;;
S) toybox dd bs=65536 skip=$a count=0 <&3 >/dev/null 2>&1; toybox dd bs=1 skip=$b count=0 <&3 >/dev/null 2>&1; echo "SKIP" >&2;;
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

    def _wait(self, mark, timeout):
        out, err, end = bytearray(), '', time.monotonic() + timeout
        try:
            while True:
                self.s.settimeout(max(.01, end - time.monotonic()))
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
