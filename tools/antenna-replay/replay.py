import json, subprocess as sp, threading, time
from pathlib import Path

FLAGS=getattr(sp,'CREATE_NO_WINDOW',0)
HEAD=6*1024**2      # a little more than ffmpeg itself looks at, so both see the same tracks

def main_audio_first(head):
    """ffmpeg options that keep every audio track, with the English or else the main one first.

    Players start with the first track. The TV saves no track table, so tracks come unlabeled and in the
    order they happen to appear. Stations number the main audio lowest and the second language after it.
    """
    try:
        out=sp.run(['ffprobe','-v','quiet','-f','mpegts','-show_entries','stream=id,codec_type:stream_tags=language','-of','json','pipe:0'],
                   input=head,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=20,creationflags=FLAGS).stdout
        tracks=[(s.get('tags',{}).get('language',''),int(s['id'],16)) for s in json.loads(out)['streams'] if s['codec_type']=='audio']
    except (OSError,ValueError,KeyError,sp.TimeoutExpired):
        tracks=[]
    if not tracks:return ['-map','0:a?']
    tracks.sort(key=lambda t:(t[0]!='eng',t[1]))
    options=[x for _,pid in tracks for x in ('-map',f'0:i:{pid}?')]
    if len(tracks)>1 and not any(lang for lang,_ in tracks):options+=['-metadata:s:a:0','language=eng']
    return options

def remux(path,done,name='Replay.ts'):
    # Read independently. A failed player or muxer must never stop the raw archive.
    dest=path.with_name(name)
    with (path.parent/'remux.log').open('wb') as log, path.open('rb') as src:
        head,since=b'',time.monotonic()
        while len(head)<HEAD:
            data=src.read(HEAD-len(head))
            head+=data
            if not data:
                if done.is_set() or len(head)>1024**2 and time.monotonic()-since>20:break
                time.sleep(.3)
        with sp.Popen(['ffmpeg','-v','fatal','-nostdin','-fflags','+discardcorrupt','-f','mpegts','-i','pipe:0','-map','0:v:0',*main_audio_first(head),'-c','copy','-f','mpegts','-flush_packets','1','-n',str(dest)],stdin=sp.PIPE,stderr=log,creationflags=FLAGS) as proc:
            try:
                proc.stdin.write(head)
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
