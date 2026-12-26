import subprocess as sp, threading, time
from pathlib import Path

def remux(path,done,name='Replay.ts'):
    # Read independently. A failed player or muxer must never stop the raw archive.
    dest=path.with_name(name)
    with (path.parent/'remux.log').open('wb') as log, path.open('rb') as src:
        with sp.Popen(['ffmpeg','-v','fatal','-nostdin','-fflags','+discardcorrupt','-f','mpegts','-i','pipe:0','-map','0:v:0','-map','0:a?','-c','copy','-f','mpegts','-flush_packets','1','-n',str(dest)],stdin=sp.PIPE,stderr=log,creationflags=getattr(sp,'CREATE_NO_WINDOW',0)) as proc:
            try:
                while True:
                    data=src.read(512*1024)
                    if data:proc.stdin.write(data)
                    elif done.is_set():break
                    else:time.sleep(.3)
            finally:
                proc.stdin.close()
                proc.wait(timeout=15)

if __name__=='__main__':
    import sys
    path=Path(sys.argv[1])
    done=threading.Event()
    def monitor():
        while time.time()-path.stat().st_mtime<28:time.sleep(2)
        done.set()
    threading.Thread(target=monitor,daemon=True).start()
    remux(path,done)
