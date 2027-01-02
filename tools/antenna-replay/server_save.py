"""Archive only finished replays through the existing SSH alias."""
from pathlib import Path
import os, tempfile, shutil, hashlib, json, re, shlex, subprocess, sys
from sports import game_key
from recorder import FLAGS
import recorder

# Same folder capture.py writes to.
LIB=Path(os.getenv('ANTENNA_LIBRARY') or recorder.LIB)

REMOTE=r"""
from pathlib import Path
import sys,shutil,subprocess,json,hashlib,os,tempfile
root=Path(sys.argv.pop())
name,size,digest,group=sys.argv[1:]
size=int(size)
if group not in ('Games','Shows') or Path(name).name!=name:raise SystemExit('Invalid destination')
base=root/group
base.mkdir(parents=True,exist_ok=True)
if base.resolve()!=base:raise SystemExit('Unexpected destination')
dest=base/name
if shutil.disk_usage(base).free < size+20*1024**3:raise SystemExit('Server reserve of 20 GiB would be exceeded')
stage=base/('.'+name+'.'+os.urandom(8).hex()+'.part')
def checksum(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
try:
    with stage.open('xb') as out:
        shutil.copyfileobj(sys.stdin.buffer,out,1<<20)
        out.flush()
        os.fsync(out.fileno())
    if stage.stat().st_size!=size or checksum(stage)!=digest:raise SystemExit('Transfer checksum mismatch')
    info=json.loads(subprocess.check_output(['ffprobe','-v','quiet','-show_entries','stream=codec_type,codec_name,height:format=duration','-of','json',str(stage)]))
    kinds={s['codec_type'] for s in info['streams']}
    length=float(info['format']['duration'])
    if not {'video','audio'}<=kinds or length<5:raise SystemExit('Incomplete stream')
    try:os.link(stage,dest)
    except FileExistsError:
        if dest.is_symlink() or checksum(dest)!=digest:raise SystemExit('Destination already holds a different file')
    print(json.dumps(dict(server_path=str(dest),bytes=size,sha256=digest,seconds=length,streams=info['streams'])))
finally:
    stage.unlink(missing_ok=True)
"""

def save(path,manual=True):
    p=Path(path).resolve()
    if not re.fullmatch(r'Replay(-[0-9]+)?\.ts',p.name) or p.parent.parent!=LIB.resolve():raise ValueError('Choose Replay.ts in a local recording folder')
    status=json.loads((p.parent/'status.json').read_text(encoding='utf-8-sig'))
    state=status['state']
    if state.startswith(('Starting','Recording','Missed')):raise ValueError('Pick a finished replay')
    if not manual and not state.startswith(('Timer ended','Stopped by user')):raise ValueError('Partial recording kept locally. Review it before uploading.')
    group='Games' if status['title'].lower().startswith('game ') else 'Shows'
    with tempfile.TemporaryDirectory(dir=p.parent,prefix='prepare-') as tmp:
        prepared=p
        cut=0
        def tail_ok(source):
            return subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-sseof','-12','-i',str(source),'-map','0:v:0','-map','0:a','-f','null','-'],stderr=subprocess.PIPE,creationflags=FLAGS,timeout=90).returncode==0
        if not tail_ok(p):
            duration=float(subprocess.check_output(['ffprobe','-v','quiet','-show_entries','format=duration','-of','csv=p=0',str(p)],creationflags=FLAGS,timeout=60))
            if duration<10:raise ValueError('Short replay with decode errors. Review the local file.')
            if shutil.disk_usage(p.parent).free<p.stat().st_size+5*1024**3:raise ValueError('Need space for a temporary replay copy')
            cut=2
            prepared=Path(tmp)/'ready.ts'
            subprocess.run(['ffmpeg','-v','error','-nostdin','-i',str(p),'-map','0:v:0','-map','0:a','-t',str(duration-cut),'-c','copy','-f','mpegts',str(prepared)],check=True,creationflags=FLAGS,timeout=3600)
            if not tail_ok(prepared):raise ValueError('End of replay still damaged. Review local file.')
        return send(prepared,p.parent,group,state,cut,p.stem[len('Replay'):])

def send(p,folder,group,state,cut,part=''):
    # Without ANTENNA_SSH this machine is the server.
    host=os.getenv('ANTENNA_SSH')
    root=os.environ['ANTENNA_ARCHIVE']
    if (host and not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._-]*',host)) or not Path(root).is_absolute() and not root.startswith('/'):
        raise ValueError('Use an SSH alias and absolute server directory')
    digest=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):digest.update(b)
        size=f.tell()
        if size<100000:raise ValueError('No playable replay')
        key=digest.hexdigest()
        receipt=folder/f'server-copy{part}.json'
        name=(game_key(folder) if group=='Games' else re.sub('[^A-Za-z0-9._-]+','-',folder.name)+'-'+key[:12])+(f'-continued{part}' if part else '')+'.ts'
        args=['-c',REMOTE,name,str(size),key,group,root]
        command=[sys.executable,*args]
        if host:command=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3',host,shlex.join(['python3',*args])]
        f.seek(0)
        r=subprocess.run(command,stdin=f,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=14400,creationflags=FLAGS)
    if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace')[-350:] or 'SSH transfer failed')
    result=json.loads(r.stdout)
    if result['sha256']!=key or result['bytes']!=size:raise RuntimeError('Server verification did not match')
    result['capture_status']=state
    result['trim_seconds_requested']=cut
    receipt.write_text(json.dumps(result,indent=2),encoding='utf8')
    return result

if __name__=='__main__':print(save(sys.argv[1]))
