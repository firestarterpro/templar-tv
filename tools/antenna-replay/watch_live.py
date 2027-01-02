"""Watch a recording on this PC while the server is still making it.

    python watch_live.py --host <ssh alias> --library <recordings folder on the server>

Copies the growing Replay.ts over ssh into Recordings/Watching and opens it in VLC. It only reads on the
server. The host and folder are remembered in watch_live.json (never commit it), so later runs need neither.
Leave the window open while watching: closing it stops the copy.
"""
import argparse, json, os, shlex, shutil, subprocess as sp, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SETTINGS = ROOT / 'watch_live.json'
CACHE = ROOT / 'Recordings' / 'Watching'
# Enough for VLC to find the picture and sound.
START_BYTES = 15 * 1024 ** 2
RESERVE = 15 * 1024 ** 3
RETRIES = 20

# Runs on the server. Picks the recording being made now, else the newest one.
FIND = r"""
import json,sys
from pathlib import Path
root,match,part=Path(sys.argv[1]).expanduser(),sys.argv[2].lower(),int(sys.argv[3])
name='Replay.ts' if part==1 else 'Replay-%d.ts'%part
found=[]
for folder in root.iterdir() if root.is_dir() else []:
    try:state=json.loads((folder/'status.json').read_text(encoding='utf-8-sig'))['state']
    except Exception:continue
    if match in folder.name.lower() and (folder/name).is_file():
        found.append((state.startswith('Recording'),folder.name,str(folder/name),state))
if found:
    live,folder,path,state=max(found)
    print(json.dumps(dict(folder=folder,path=path,live=live,state=state)))
"""

# Runs on the server. Sends the file from an offset and keeps up with it until the recording ends.
FOLLOW = r"""
import json,sys,time
from pathlib import Path
path,offset,rate=Path(sys.argv[1]),int(sys.argv[2]),float(sys.argv[3])
status=path.parent/'status.json'
def live():
    try:
        state=json.loads(status.read_text(encoding='utf-8-sig'))['state']
        return state.startswith(('Starting','Recording','Waiting','Paused')) and time.time()-status.stat().st_mtime<600
    except ValueError:return True
    except (OSError,KeyError):return False
with path.open('rb') as f:
    f.seek(offset)
    out=sys.stdout.buffer
    while True:
        going=live()
        block=f.read(1048576)
        if block:
            out.write(block)
            out.flush()
            # A steady pace, so the recorder's disk is never hammered.
            time.sleep(len(block)/rate)
        elif not going:break
        else:time.sleep(1)
"""


def over_ssh(host, script, *args):
    return ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=15',
            host, shlex.join(['python3', '-c', script, *map(str, args)])]


def find(command, library, match='', part=1):
    r = sp.run(command(FIND, library, match, part), stdout=sp.PIPE, stderr=sp.PIPE, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors='replace').strip()[-300:] or 'Could not reach the server')
    return json.loads(r.stdout) if r.stdout.strip() else None


def copy(command, remote_path, target, rate, ready=lambda: None, start_bytes=START_BYTES, pause=3):
    """Follow remote_path into target, picking up where a dropped connection left off."""
    opened = False
    failures = 0
    while True:
        size = target.stat().st_size if target.exists() else 0
        proc = sp.Popen(command(FOLLOW, remote_path, size, rate), stdout=sp.PIPE)
        try:
            with target.open('ab') as out:
                while block := proc.stdout.read1(1 << 20):
                    out.write(block)
                    out.flush()
                    failures = 0
                    if not opened and out.tell() >= start_bytes:
                        opened = True
                        ready()
                    if shutil.disk_usage(target.parent).free < RESERVE:
                        raise RuntimeError('This PC is down to 15 GB free, so the copy stopped.')
            code = proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.stdout.close()
        if code == 0:
            break
        failures += 1
        if failures > RETRIES:
            raise RuntimeError('The connection to the server keeps dropping.')
        print('Connection lost. Trying again...', flush=True)
        time.sleep(pause)
    if not opened and target.stat().st_size:
        ready()


def vlc_path():
    usual = Path(r'C:\Program Files\VideoLAN\VLC\vlc.exe')
    return os.getenv('ANTENNA_VLC') or (str(usual) if usual.exists() else shutil.which('vlc'))


def settings(args):
    try:
        saved = json.loads(SETTINGS.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        saved = {}
    host = args.host or os.getenv('ANTENNA_SSH') or saved.get('host')
    library = args.library or saved.get('library')
    if not host or not library or host.startswith('-'):
        raise RuntimeError('The first time, give --host <ssh alias> and --library <recordings folder on the server>.')
    SETTINGS.write_text(json.dumps(dict(host=host, library=library)), encoding='utf-8')
    return host, library


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--host')
    p.add_argument('--library')
    p.add_argument('--match', default='', help='part of the recording name, to pick an older one')
    p.add_argument('--part', type=int, default=1, help='2 or higher for what came after a channel change')
    p.add_argument('--speed', type=float, default=8, help='most MB copied per second')
    a = p.parse_args()
    player = vlc_path()
    if not player:
        raise RuntimeError('VLC is not installed on this PC.')
    host, library = settings(a)
    command = lambda script, *args: over_ssh(host, script, *args)
    found = find(command, library, a.match, a.part)
    if not found:
        raise RuntimeError('No recording found on the server.')
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / f"{found['folder']} part {a.part}.ts"
    print(('Recording now: ' if found['live'] else 'Nothing is recording. Latest: ') + found['folder'])
    print('VLC opens in a moment. Keep this window open. If VLC reaches the end, wait a bit and press play.')

    def ready():
        # play-and-pause: at the end of what has arrived, stay there instead of closing or restarting.
        sp.Popen([player, '--play-and-pause', str(target)])

    copy(command, found['path'], target, max(1, a.speed) * 1024 ** 2, ready)
    print('The whole recording is on this PC:', target)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, sp.TimeoutExpired) as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit('Stopped.')
