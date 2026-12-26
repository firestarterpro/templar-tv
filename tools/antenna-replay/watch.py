"""Send phone alerts through ntfy when a recording needs attention.

Read-only towards the recorder: it only reads each recording folder's status.json, so it
cannot slow or break a capture. Run it on the same computer as the recorder. See ALERTS.md.

Alerts are fixed sentences plus the recording title. Log text and error messages are never
sent, so nothing from the broadcast (scores, results) can reach the phone.
"""
import argparse, datetime as dt, json, os, re, subprocess as sp, sys, time, urllib.request
from pathlib import Path

POLL = 10
STALL = 60       # seconds with no new data
SILENT = 150     # status.json not rewritten. A normal finish can take about 2 minutes.
GRACE = 600      # an expected recording must have data this long after its start
EARLY = 3600     # a recording started this much before the expected time counts
RECENT = 600     # older finished recordings found at startup are not announced
KEEP = 12 * 3600 # give up on an unsent alert after this long
TV_FAILS = 3

# kind: (heading, sentence, ntfy priority, tag)
ALERTS = {
    'started':     ('Recording started', 'Recording is running.', 'low', 'red_circle'),
    'finished':    ('Recording finished', 'It ran to the end.', 'low', 'white_check_mark'),
    'finished_gap':('Recording finished with a gap', 'It ran to the end, but part may be missing.', 'default', 'warning'),
    'never':       ('Recording did NOT start', 'Nothing is being recorded. Check the TV and the recorder.', 'urgent', 'rotating_light'),
    'stopped':     ('Recording stopped', 'It ended before it should have.', 'urgent', 'rotating_light'),
    'disk':        ('Recording stopped: drive full', 'Free space on the recording drive ran out.', 'urgent', 'rotating_light'),
    'stalled':     ('Recording stalled', 'No new video is arriving.', 'high', 'warning'),
    'gap':         ('Part of the recording was lost', 'It is still running, but there is a gap.', 'default', 'warning'),
    'resumed':     ('Recording again', 'New video is arriving.', 'default', 'white_check_mark'),
    'tv_lost':     ('TV not answering', 'The recorder cannot reach the Toshiba.', 'high', 'warning'),
    'tv_back':     ('TV is back', 'The Toshiba is answering again.', 'low', 'white_check_mark'),
}


def clean(title):
    """Titles are written before a game. Still drop anything shaped like a score."""
    return re.sub(r'\b\d{1,3}\s*[-\u2013:]\s*\d{1,3}\b', '', str(title or '')).strip()[:60] or 'Antenna'


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return default


def parse_time(text):
    """Times without an offset are this computer's local time, as the recorder writes them."""
    return dt.datetime.fromisoformat(text).astimezone().timestamp()


def ping(host):
    flags = ['-n', '1', '-w', '2000'] if os.name == 'nt' else ['-c', '1', '-W', '2']
    try:
        return sp.run(['ping', *flags, host], stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=6,
                      creationflags=getattr(sp, 'CREATE_NO_WINDOW', 0)).returncode == 0
    except (OSError, sp.TimeoutExpired):
        return False


def post(url, kind, title):
    heading, sentence, priority, tag = ALERTS[kind]
    request = urllib.request.Request(url, f'{title}: {sentence}'.encode(), method='POST',
                                     headers={'Title': heading, 'Priority': priority, 'Tags': tag})
    urllib.request.urlopen(request, timeout=10).read()


class Watcher:
    def __init__(self, library, state_file, send, expected=None, tv=None, reach=ping):
        self.library, self.state_file, self.send = Path(library), Path(state_file), send
        self.expected, self.tv, self.reach = expected, tv, reach
        self.state = read_json(self.state_file, {})
        for key, empty in (('runs', {}), ('missed', []), ('outbox', []), ('tv', {})):
            self.state.setdefault(key, empty)

    def alert(self, kind, title, now):
        self.state['outbox'].append([kind, clean(title), now])

    def check(self, now):
        runs = self._recordings(now)
        due = self._expected(runs, now)
        active = any(not r.get('done') for r in self.state['runs'].values())
        if self.tv and (active or due):
            self._tv(now)
        self._flush(now)
        self._save()

    def _recordings(self, now):
        found = []
        for path in sorted(self.library.glob('*/status.json')):
            status = read_json(path, None)
            try:
                age = now - path.stat().st_mtime
                start = parse_time(status['start'])
                state, size = status['state'], int(status.get('bytes', 0))
            except (OSError, KeyError, TypeError, ValueError):
                continue  # half-written or not a recording; read again next time
            title = status.get('title')
            found.append((start, size))
            name = path.parent.name
            run = self.state['runs'].get(name)
            if run is None:
                run = self.state['runs'][name] = {'bytes': 0, 'since': now, 'gaps': 0}
                if age > RECENT:
                    run['done'] = True
            running = state.startswith(('Starting', 'Recording'))
            if run.get('done'):
                # Only a recording reported dead for going silent can come back.
                if not (run.get('silent') and running and age <= SILENT):
                    continue
                run.update(done=False, silent=False, since=now, bytes=size)
                self.alert('resumed', title, now)
            if not running:
                run['done'] = True
                if state.startswith(('Timer ended', 'Stopped by user')):
                    gap = 'gap' in state.lower()
                    self.alert('finished_gap' if gap else 'finished', title, now)
                elif state.startswith('Missed') or not size:
                    self.alert('never', title, now)
                else:
                    self.alert('disk' if 'disk reserve' in state else 'stopped', title, now)
                continue
            if age > SILENT:
                run.update(done=True, silent=True)
                self.alert('stopped' if size else 'never', title, now)
                continue
            if size and not run.get('started'):
                run['started'] = True
                self.alert('started', title, now)
            gaps = int(status.get('gaps', 0))
            if gaps > run['gaps']:
                run['gaps'] = gaps
                self.alert('gap', title, now)
            if size > run['bytes']:
                run.update(bytes=size, since=now)
                if run.pop('stalled', False):
                    self.alert('resumed', title, now)
            elif size and not run.get('stalled') and now - run['since'] >= STALL:
                run['stalled'] = True
                self.alert('stalled', title, now)
        return found

    def _expected(self, runs, now):
        """Alert for planned recordings with no data. Returns True if one is near."""
        near = False
        for item in (read_json(self.expected, []) if self.expected else []):
            try:
                start = parse_time(item['start'])
                end = start + float(item['minutes']) * 60
            except (KeyError, TypeError, ValueError):
                continue
            near = near or start - 900 <= now <= end
            key = f"{item['start']} {item.get('title')}"
            if key in self.state['missed'] or not start + GRACE <= now < end:
                continue
            if not any(size and start - EARLY <= began <= now for began, size in runs):
                self.state['missed'].append(key)
                self.alert('never', item.get('title'), now)
        return near

    def _tv(self, now):
        tv = self.state['tv']
        if self.reach(self.tv):
            if tv.get('lost'):
                self.alert('tv_back', 'Toshiba', now)
            tv.update(answered=True, fails=0, lost=False)
            return
        tv['fails'] = tv.get('fails', 0) + 1
        # A TV that has never answered a ping may simply ignore pings.
        if tv.get('answered') and tv['fails'] >= TV_FAILS and not tv.get('lost'):
            tv['lost'] = True
            self.alert('tv_lost', 'Toshiba', now)

    def _flush(self, now):
        box = self.state['outbox']
        while box:
            kind, title, made = box[0]
            if now - made <= KEEP:
                try:
                    self.send(kind, title)
                except OSError as e:
                    print('Alert not sent, will retry:', type(e).__name__, file=sys.stderr, flush=True)
                    return
            box.pop(0)

    def _save(self):
        temporary = self.state_file.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.state), encoding='utf8')
        temporary.replace(self.state_file)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--library', default=os.getenv('ANTENNA_LIBRARY'), help="the recorder's output folder")
    p.add_argument('--expected', help='JSON list of planned recordings')
    p.add_argument('--tv', default=os.getenv('ANTENNA_TV', '').rsplit(':', 1)[0], help='TV host to ping')
    p.add_argument('--state', help='where to remember what was already sent')
    p.add_argument('--test', action='store_true', help='send one test alert and exit')
    a = p.parse_args()
    url = os.getenv('NTFY_URL', '')
    if not url.startswith(('http://', 'https://')):
        p.error('Set NTFY_URL to the ntfy topic address')
    if a.test:
        post(url, 'finished', 'Test alert')
        return
    if not a.library or not Path(a.library).is_dir():
        p.error('--library must be an existing folder')
    watcher = Watcher(a.library, a.state or Path(a.library) / '.alerts.json',
                      lambda kind, title: post(url, kind, title), a.expected, a.tv or None)
    while True:
        try:
            watcher.check(time.time())
        except Exception as e:  # one bad file or full disk must not end the alerts
            print('Check failed:', type(e).__name__, e, file=sys.stderr, flush=True)
        time.sleep(POLL)


if __name__ == '__main__':
    main()
