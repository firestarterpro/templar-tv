"""Rehearse channel changes on Linux without a TV.

python3 rehearse_changes.py CASE PORT    CASE: change, twice, looped, away, job, stop, interrupt
An imitation tuner clears the folder on every change, opens file 0 (using the prepared one if it is there),
removes its name 15 ms later and keeps writing. Prints MATCHES for each part whose bytes are right.
"""
import glob, json, os, random, shutil, sys, tempfile, threading, time
from pathlib import Path

H = Path(__file__).resolve().parent
case, port = sys.argv[1], int(sys.argv[2])
W = Path(tempfile.mkdtemp(prefix='antenna-changes-'))
(W / 'bin').mkdir(), (W / 'd').mkdir()
log, front = W / 'log', W / 'front'
log.touch()
front.write_text('com.amazon.tv.livetv/Player')
for name, body in dict(adb='[ "$3" = shell ] && exec bash -c "$4"\nexit 0', toybox='exec "$@"', getprop='echo SIM', input='exit 0',
                       dumpsys=f'echo mWakefulness=Awake; echo "mCurrentFocus=$(cat {front})"').items():
    (W / 'bin' / name).write_text('#!/bin/bash\n' + body + '\n')
    (W / 'bin' / name).chmod(0o755)
SUB, UNIT = 2 * 2 ** 20, 188 * 256
os.environ.update(PATH=f"{W}/bin:{os.environ['PATH']}", FAKE_LOG=str(log), ANDROID_ADB_SERVER_PORT=str(port), ANTENNA_TV='sim',
                  ANTENNA_SERIAL='SIM', ANTENNA_USB=str(W), ANTENNA_LIBRARY=str(W / 'out'), ANTENNA_ROLL_MIB='0', ANTENNA_SUB=str(SUB),
                  ANTENNA_MARGIN='262144', ANTENNA_LOG_TAG='RECSIM', ANTENNA_IDLE_LIMIT='90', ANTENNA_SETTLE='2')
sys.path[:0] = [str(H), str(H.parent)]
import fakeadb
fakeadb.start(port)
import capture, recorder
recorder.DIR = str(W / 'd')


def stream(seed):
    b = bytearray(random.Random(seed).randbytes(UNIT * 1500))
    b[::188] = b'G' * len(b[::188])
    return bytes(b)


def play(data, seconds, loop=None):
    """One channel: about 160 KB a second (13 s a file, as moving on takes 5) into files of SUB bytes, looping after `loop` bytes."""
    if sent:        # the recorder waits out the first tune's clearing before it presses the key
        for p in glob.glob(str(W / 'd/*')):
            os.unlink(p)
        time.sleep(.4)      # the real TV needs a moment after clearing
    files, at, lap, end = {}, 0, 0, time.time() + seconds
    while time.time() < end and at < len(data):
        pos = at % loop if loop else at
        n = pos // SUB
        if n not in files:
            path = W / f'd/TimeShifting.ts.{n}'
            files[n] = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
            threading.Timer(.015, lambda p=path: p.unlink(missing_ok=True)).start()
        k = min(UNIT, SUB - pos % SUB, (loop or 1 << 40) - pos)
        os.pwrite(files[n], data[at:at + k], pos % SUB)
        at += k
        if loop and at > loop:
            with log.open('a') as f:
                print(f'I/RECSIM: [tfile] new fragment 0x1[time:1 start:{pos} end:{pos + k}]', file=f)
        time.sleep(.3)
    for f in files.values():
        os.close(f)
    return data[:at]


def tv():
    time.sleep(4)
    if case == 'away':
        sent.append(play(stream(1), 25))
        front.write_text('com.netflix/Main')
        time.sleep(45)
        front.write_text('com.amazon.tv.livetv/Player')
        sent.append(play(stream(2), 60))
        return
    for i, s in enumerate(dict(change=(25, 60), twice=(24, 22, 60), looped=(45, 60), job=(60,), stop=(60,), interrupt=(60,))[case]):
        sent.append(play(stream(i), s, 9 * UNIT * 10 if case == 'looped' and i == 0 else None))


sent, seconds = [], dict(change=50, twice=70, looped=75, away=105, job=20, stop=55, interrupt=55)[case]
threading.Thread(target=tv, daemon=True).start()
if case == 'job':
    import datetime as dt
    (W / 'out/jobs').mkdir(parents=True)
    later = dt.datetime.fromtimestamp(time.time() + 48).astimezone().isoformat()
    (W / 'out/jobs/j1.control.json').write_text(json.dumps(dict(end=later, by='overtime')))
halt = threading.Event()
if case == 'stop':          # overtime.py ends the job well before its planned end
    def ask():
        time.sleep(30)
        (W / 'out/jobs').mkdir(parents=True, exist_ok=True)
        (W / 'out/jobs/j1.control.json').write_text(json.dumps(dict(stop=True, by='overtime', reason='postgame show recorded')))
    threading.Thread(target=ask, daemon=True).start()
if case == 'interrupt':     # the same moment, but by hand
    threading.Timer(30, halt.set).start()
t = time.time()
folder = capture.record('changes', seconds, report=lambda *a: None, join=0, start_timeout=20, planned_channel='29.1', stop=halt, job='j1' if case in ('job', 'stop', 'interrupt') else None)
print(f'{case}: took {time.time() - t:.0f}s')
channels = [stream(i) for i in ((1, 2) if case == 'away' else range(3))]
parts = [folder / 'Recording.ts'] + sorted(folder.glob('Recording-*.ts'))
for i, p in enumerate(parts):
    got = p.read_bytes()
    ok = len(got) > UNIT * 20 and channels[i].startswith(got)
    print('MATCHES' if ok else 'DIFFERS', p.name, len(got), 'sent', len(sent[i]) if i < len(sent) else 'still playing',
          'missing at the end', len(sent[i]) - len(got) if i < len(sent) else '-')
print((folder / 'channels.jsonl').read_text().strip())
print('\n'.join(l for l in (folder / 'checkpoint.txt').read_text().split('\n') if 'held' not in l))
s = json.loads((folder / 'status.json').read_text())
print({k: s.get(k) for k in ('state', 'bytes', 'stalls', 'gaps', 'files', 'loops', 'stale_pages', 'sync_events', 'blank_bytes', 'planned_end', 'reason', 'stopped')})
if case in ('stop', 'interrupt'):
    want = ('Timer ended', 'overtime') if case == 'stop' else ('Stopped by user', None)
    print('PLANNED FINISH RIGHT' if (s['state'].split(' | ')[0], (s['stopped'] or {}).get('by')) == want and time.time() - t < 50 else 'WRONG FINISH')
print('left in the folder:', os.listdir(W / 'd'))
shutil.rmtree(W)
