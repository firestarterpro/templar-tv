"""Check record_channel.py against an imitation Guide, without a TV or ADB."""
import json, os, subprocess as sp, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
if len(sys.argv) > 1:
    # Child: play the TV, then run the real command line.
    case, lib = sys.argv[1], Path(os.environ['ANTENNA_LIBRARY'])
    sys.path.insert(0, str(HERE))
    import capture, record_channel as rc, recorder
    rc.time.sleep = lambda s: None
    rows = ['2.1', '4.1', '5.1', '8.1', '29.1']
    tv = dict(at=0, guide=False, tuned='4.1', log=[])
    look = lambda c: bytes([10 + 40 * rows.index(c)]) * 21904

    def remote(cmd):
        if case == 'no_tv':
            raise RuntimeError('offline')
        if 'ro.serialno' in cmd:
            return 'SIM'
        if cmd.startswith('input keyevent'):
            k = int(cmd.split()[-1])
            tv['log'].append(k)
            if k == rc.GUIDE:
                tv.update(guide=True, at=rows.index(tv['tuned']))
            elif k == rc.UP:
                tv['at'] = max(0, tv['at'] - 1)
            elif k == rc.DOWN:
                tv['at'] = min(len(rows) - 1, tv['at'] + 1)
            elif k == rc.SELECT:
                tv.update(tuned=rows[tv['at']], guide=False)
            return ''
        out = 'mWakefulness=Awake\nmLastUserActivityTime=5 (%d ms ago)\n' % (60_000 if case == 'in_use' else 9_000_000)
        app = 'com.netflix' if case == 'netflix' else 'com.amazon.tv.livetv'
        return out + 'mCurrentFocus=' + app + ('/GuideActivity' if tv['guide'] else '/Player')

    def record(title, seconds, stop, report, join, key, planned_channel, job):
        assert tv['guide'] and rows[tv['at']] == planned_channel, 'wrong row highlighted'
        assert tv['tuned'] != planned_channel, 'did not leave the channel first'
        remote(f'input keyevent {key}')
        folder = lib / f'2027-01-01 00-00-0{len(list(lib.glob("2027*")))} {title}'
        folder.mkdir()
        tries = len(list(lib.glob('2027*')))
        state, size = {'early': ('Interrupted, source ended', 5), 'empty': ('Missed startup, no data', 0)}.get(case, ('Timer ended', 9))
        if case == 'second_try' and tries == 1:
            state, size = 'Missed startup, no data', 0
        s = dict(state=state, bytes=size, elapsed=1, stalls=0, gaps=0, planned_channel=planned_channel)
        for x in ('Starting', 'Recording', state):
            report(x, folder / 'Recording.ts', s)
        (folder / 'status.json').write_text(json.dumps(s))
        return folder

    recorder.remote, recorder.SERIAL, recorder.TV = remote, 'SIM', 'sim'
    recorder.find_usb, recorder.cmd, capture.record = (lambda: 'x'), (lambda *a: ''), record
    rc.tile = lambda: look(rows[tv['at']]) if tv['guide'] else b''
    for c in rows[:4 if case == 'no_picture' else 5]:
        (rc.TILES / f'{c}.gray').write_bytes(look(c))
    if case == 'running':
        (lib / 'other').mkdir()
        (lib / 'other/status.json').write_text('{"state": "Recording"}')
    if case == 'locked':
        held = rc.lock()
    sys.argv[1:] = ['--minutes', '5', '--title', 'Test'] + ([] if case == 'from_env' else ['--channel', '5.1' if case == 'up_or_down' else '29.1'])
    if case == 'job':
        sys.argv += ['--job', 'j-1']
    if case == 'bad_args':
        sys.argv[1:] = ['--channel', 'KFAA', '--minutes', '5', '--title', 'x']
    code = rc.main()
    if case == 'job':
        j = json.loads((lib / 'jobs/j-1.json').read_text())
        length = rc.dt.datetime.fromisoformat(j['end']) - rc.dt.datetime.fromisoformat(j['start'])
        assert (j['id'], j['title'], j['channel'], length.seconds) == ('j-1', 'Test', '29.1', 300), j
    sys.exit(code)

WANT = dict(ok=0, job=0, from_env=0, up_or_down=0, second_try=0, bad_args=2, no_tv=3, in_use=4, netflix=4, no_picture=5, locked=6, running=6, early=7, empty=8)
failed = 0
for case, code in WANT.items():
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / 'tiles').mkdir()
        env = dict(os.environ, ANTENNA_LIBRARY=d, ANTENNA_TILES=d + '/tiles', ANTENNA_PLANNED_CHANNEL='29.1', PYTHONDONTWRITEBYTECODE='1')
        p = sp.run([sys.executable, __file__, case], env=env, stdout=sp.PIPE, stderr=sp.STDOUT, text=True, timeout=60)
        folder = 'folder: ' in p.stdout
        good = p.returncode == code and folder == (code in (0, 7, 8))
        failed += not good
        print('ok  ' if good else 'FAIL', case, p.returncode, '' if good else p.stdout[-600:])
sys.exit(bool(failed))
