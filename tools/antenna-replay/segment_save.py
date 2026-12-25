"""Send a growing or finished replay in ordered blocks. No server daemon required."""
from pathlib import Path
import hashlib,json,os,re,shlex,subprocess as sp,sys,time
from sports import game_key
from recorder import FLAGS,LIB
BLOCK=256*1024**2
REMOTE="""
import hashlib,sys,os,shutil
from pathlib import Path
base,name,group,offset,size,expected=sys.argv[1:]
offset,size=int(offset),int(size)
root=Path(base)/group
root.mkdir(parents=True,exist_ok=True)
if root.resolve()!=root or Path(name).name!=name:raise SystemExit('Unexpected archive path')
dest=root/(name+'.ts')
stage=root/('.'+name+'.part')
if stage.is_symlink() or dest.is_symlink():raise SystemExit('Invalid destination')
if size:
    if dest.exists():raise SystemExit('Already published')
    if shutil.disk_usage(root).free<size+20*1024**3:raise SystemExit('Server reserve reached')
    with stage.open('a+b') as out:
        import fcntl
        fcntl.flock(out,fcntl.LOCK_EX)
        end=out.seek(0,2)
        if end<offset:raise SystemExit('Unexpected offset')
        if end>=offset+size:
            out.seek(offset)
            if hashlib.sha256(out.read(size)).hexdigest()!=expected:raise SystemExit('Prior block mismatch')
            print('OK')
            sys.exit()
        if end!=offset:raise SystemExit('Incomplete previous transfer')
        try:
            left=size
            while left:
                buf=sys.stdin.buffer.read(min(left,1048576))
                if not buf:raise EOFError()
                out.write(buf)
                left-=len(buf)
            out.flush()
            os.fsync(out.fileno())
            out.seek(offset)
            if hashlib.sha256(out.read(size)).hexdigest()!=expected:raise ValueError('Block mismatch')
        except BaseException:
            out.truncate(offset)
            raise
    print('OK')
else:
    h=hashlib.sha256()
    with stage.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
        if f.tell()!=offset or h.hexdigest()!=expected:raise SystemExit('Final verification failed')
    os.link(stage,dest)
    stage.unlink()
    print(dest)
"""
def transfer(folder,group='Shows'):
    folder=Path(folder).resolve()
    if folder.parent!=LIB.resolve() or group not in ('Games','Shows'):raise ValueError('Use a recording folder and Games or Shows')
    host=os.environ['ANTENNA_SSH']
    root=os.environ['ANTENNA_ARCHIVE']
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._-]*',host) or not root.startswith('/'):raise ValueError('Check archive settings')
    key=game_key(folder) if group=='Games' else re.sub('[^A-Za-z0-9._-]+','-',folder.name)
    offset=0
    total=hashlib.sha256()
    log=folder/'transfer.jsonl'
    def send(block,digest):
        remote=shlex.join(['python3','-c',REMOTE,root,key,group,str(offset),str(len(block)),digest])
        proc=sp.run(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',host,remote],input=block,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=FLAGS,timeout=600)
        if proc.returncode:raise RuntimeError(proc.stderr.decode(errors='replace')[-360:])
        result=proc.stdout.decode().strip()
        with log.open('a',encoding='utf8') as f:print(json.dumps(dict(offset=offset,size=len(block),sha256=digest,result=result)),file=f)
        print(offset,len(block),result,flush=True)
        return result
    path=folder/'Replay.ts'
    with path.open('rb') as src:
        while True:
            status=json.loads((folder/'status.json').read_text(encoding='utf-8-sig'))
            live=status['state'].startswith(('Starting','Recording'))
            if live and path.stat().st_size-offset<BLOCK:
                if time.time()-(folder/'status.json').stat().st_mtime>120:raise RuntimeError('Recorder status is stale')
                time.sleep(4)
                continue
            data=src.read(BLOCK)
            if not data:break
            total.update(data)
            send(data,hashlib.sha256(data).hexdigest())
            offset+=len(data)
    if not offset:raise RuntimeError('Empty replay')
    return send(b'',total.hexdigest())
if __name__=='__main__':transfer(*sys.argv[1:])
