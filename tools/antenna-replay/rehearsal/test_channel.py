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
    if case == 'twice':     # favourites on top and again in their place
        rows = ['29.1', '5.1'] + [f'6.{n}' for n in range(1, 9)] + ['4.1', '5.1', '29.1']
    tv = dict(at=0, guide=False, tuned='4.1', log=[])
    look = lambda c: bytes([10 + (18 if case == 'twice' else 40) * rows.index(c)]) * 21904

    def remote(cmd):
        if case == 'no_tv':
            raise RuntimeError('offline')
        if 'ro.serialno' in cmd:
            return 'SIM'
        if cmd.startswith('input keyevent'):
            k, *more = map(int, cmd.split()[2:])
            for again in more:
                assert again == k
                remote(f'input keyevent {k}')
            tv['log'].append(k)
            if k == rc.GUIDE:
                tv.update(guide=True, live=True, at=rows.index(tv['tuned']))
            elif k == rc.UP:
                tv['at'] = (tv['at'] - 1) % len(rows)      # the real Guide wraps too
            elif k == rc.DOWN:
                tv['at'] = (tv['at'] + 1) % len(rows)
            elif k == rc.SELECT:
                tv.update(tuned=rows[tv['at']], guide=False)
            return ''
        if cmd.startswith('dumpsys media_session'):
            return ('  Session x\n    package=com.netflix\n    state=PlaybackState {state=3, position=5}\n' if 'plays' in case else
                    '  Session x\n    package=com.netflix\n    state=PlaybackState {state=2, position=5}\n')
        if cmd.startswith('cmd package'):
            return 'priority=0\ncom.other.home/.Main'
        assert not cmd.startswith('am start'), 'the TV refuses this'
        out = 'mWakefulness=%s\nmLastUserActivityTime=5 (%d ms ago)\n' % (
            'Dreaming' if 'saver' in case else 'Awake', 60_000 if case == 'in_use' or 'fresh' in case else 9_000_000)
        app = ('com.amazon.tv.livetv' if tv.get('live') else 'com.netflix' if 'netflix' in case else
               'com.other.home' if 'home' in case else 'com.amazon.tv.inputpreference.service' if 'hdmi' in case else 'com.amazon.tv.livetv')
        return out + 'mCurrentFocus=Window{1 u0 ' + app + ('/GuideActivity' if tv['guide'] else '/Player')

    def record(title, seconds, stop, report, join, key, planned_channel, job):
        assert tv['guide'] and rows[tv['at']] == planned_channel, 'wrong row highlighted'
        assert tv['tuned'] != planned_channel, 'did not leave the channel first'
        remote(f'input keyevent {key}')
        folder = lib / f'2027-01-01 00-00-0{len(list(lib.glob("2027*")))} {title}'
        folder.mkdir()
        tries = len(list(lib.glob('2027*')))
        state, size = {'early': ('Interrupted, source ended', 5), 'empty': ('Missed startup, no data', 0)}.get(case, ('Timer ended', 9))
        if case in ('second_try', 'jump_error', 'jump_lost') and tries == 1:
            state, size = 'Missed startup, no data', 0
        s = dict(state=state, bytes=size, elapsed=1, stalls=0, gaps=0, planned_channel=planned_channel)
        for x in ('Starting', 'Recording', state):
            report(x, folder / 'Recording.ts', s)
        (folder / 'status.json').write_text(json.dumps(s))
        return folder

    recorder.remote, recorder.SERIAL, recorder.TV = remote, 'SIM', 'sim'
    recorder.find_usb, recorder.cmd, capture.record = (lambda: 'x'), (lambda *a: ''), record
    rc.tile = lambda: look(rows[tv['at']]) if tv['guide'] else b''
    for c in rows[:4 if case == 'no_picture' else 99]:
        (rc.TILES / f'{c}.gray').write_bytes(look(c))
    if case in ('map', 'stale_map', 'twice'):
        (rc.TILES / 'guide').mkdir()
        for n, c in enumerate(rows[::-1] if case == 'stale_map' else rows):
            (rc.TILES / f'guide/{n:03}.gray').write_bytes(look(c))
    if case in ('jump_error', 'jump_lost'):      # the shortcut fails, and the first try saves nothing
        jumps = []

        def jump(picture):
            jumps.append(1)
            rc.key(rc.DOWN, 0, 2)
            if case == 'jump_error':
                raise RuntimeError('no answer')
        rc.jump = jump
    if case == 'on_channel':
        tv['tuned'] = '29.1'
    if case == 'running':
        (lib / 'other').mkdir()
        (lib / 'other/status.json').write_text('{"state": "Recording"}')
    if case == 'locked':
        held = rc.lock()
    sys.argv[1:] = ['--minutes', '5', '--title', 'Game A at B' if case.startswith('game') else 'Test'] + ([] if case == 'from_env' else ['--channel', '5.1' if case == 'up_or_down' else '29.1'])
    if case in ('job', 'netflix', 'game_home'):
        if case == 'game_home':
            rc.waiting('j-1', '29.1', 'left from the last try')
        sys.argv += ['--job', 'j-1']
    if case == 'bad_args':
        sys.argv[1:] = ['--channel', 'KFAA', '--minutes', '5', '--title', 'x']
    code = rc.main()
    if case == 'netflix':
        assert 'com.netflix' in json.loads((lib / 'jobs/j-1.waiting').read_text())['reason']
    if case == 'game_home':
        assert not (lib / 'jobs/j-1.waiting').exists()
    if case.startswith('jump'):
        assert len(jumps) == 1 and len(list(lib.glob('2027*'))) == 2, jumps
    if case == 'twice':
        assert tv['log'] == [172, 20, 20, 23], tv['log']      # to the nearest of the two
    if case == 'map':
        assert tv['log'] == [172, 19, 19, 23], tv['log']      # around the end in one go
    if case == 'job':
        j = json.loads((lib / 'jobs/j-1.json').read_text())
        length = rc.dt.datetime.fromisoformat(j['end']) - rc.dt.datetime.fromisoformat(j['start'])
        assert (j['id'], j['title'], j['channel'], length.seconds) == ('j-1', 'Test', '29.1', 300), j
    sys.exit(code)

WANT = dict(ok=0, map=0, jump_error=0, jump_lost=0, twice=0, stale_map=0, on_channel=0, job=0, from_env=0, up_or_down=0, second_try=0, bad_args=2, no_tv=3, in_use=4, netflix=4, home=4, hdmi=4, game_hdmi=4, saver=0, game_home=0, game_home_fresh=4, game_home_plays=4,
            game_netflix=4, game_netflix_plays=4, game_saver_netflix=0, game_saver_fresh=4, game_saver_plays=4, no_picture=5, locked=6, running=6, early=7, empty=8)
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
