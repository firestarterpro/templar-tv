"""Read the Toshiba USB timeshift stream into an independent local archive."""
from replay import remux
import datetime as dt
import json, os, re, shutil, subprocess as sp, sys, threading, time, uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parent
LIB=ROOT/'Recordings'
TV=os.getenv('ANTENNA_TV','')
USB=os.getenv('ANTENNA_USB','')
DIR=USB+'/Android/data/com.amazon.tv.livetv/files/tsBufferDir'
ADB=['adb','-s',TV]
VLC=Path(r'C:\Program Files\VideoLAN\VLC\vlc.exe')
FLAGS=getattr(sp,'CREATE_NO_WINDOW',0)
SERIAL=os.getenv('ANTENNA_SERIAL','')
RESERVE=int(os.getenv('ANTENNA_RESERVE_GIB','15'))*1024**3

def cmd(args,timeout=12):
    p=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout,creationflags=FLAGS)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace').strip() or 'Command failed')
    return p.stdout.decode(errors='replace').strip()

def remote(s):return cmd(ADB+['shell',s])

def find_usb():
    """Use ANTENNA_USB, or find the one TV volume that Live TV keeps its rewind files on."""
    global USB,DIR
    if USB:return USB
    found=remote('for v in /storage/*-*; do [ -d "$v/Android/data/com.amazon.tv.livetv" ] && echo "$v"; done; true').split()
    if len(found)!=1:raise RuntimeError(f'Found {len(found)} USB drives with Live TV rewind files, need exactly one')
    USB=found[0];DIR=USB+'/Android/data/com.amazon.tv.livetv/files/tsBufferDir'
    return USB

def check():
    find_usb()
    if not TV or not SERIAL or not re.fullmatch(r'/storage/[A-Za-z0-9-]+',USB):
        raise ValueError('Configure ANTENNA_TV and ANTENNA_SERIAL')
    if not shutil.which('adb'): raise RuntimeError('ADB missing from PATH')
    try: serial=remote('getprop ro.serialno')
    except Exception:
        cmd(['adb','connect',TV],16)
        serial=remote('getprop ro.serialno')
    if serial!=SERIAL:raise RuntimeError('Toshiba serial did not match')
    info=remote('df -k '+USB).splitlines()[-1].split()
    if USB!=info[-1] or int(info[3])<1048576:raise RuntimeError('Check the USB drive and leave 1 GiB free')
    focus=remote('dumpsys window | grep mCurrentFocus')
    if not any(k in focus for k in ['GuideActivity','com.amazon.tv.launcher']):
        raise RuntimeError('Highlight Inputs > Antenna on Home first. Do not open it yet.')
    if shutil.disk_usage(ROOT).free<RESERVE:raise RuntimeError('Leave at least 15 GiB free on the PC')

def stream_cmd(marker,duration):
    # The directory can report deletion without creation. Watch the next
    # filename only near the measured 1 GiB boundary. Keep the old FD draining.
    return f"""cd {DIR} || exit 2
exec 2>/dev/null
exec 4>&1
take_file() {{
    deadline=$((SECONDS+$2))
    while [ $SECONDS -lt $deadline ]; do
        {{ exec 3<&5; return 0; }} 5<"TimeShifting.ts.$1"
    done
    return 1
}}
drain() {{
    empty=0
    patience=70
    [ "$1" = tail ] && patience=5
    while [ $SECONDS -lt $end ] && [ $empty -lt $patience ]; do
        sleep 1
        stats=$(cat <&3 | dd bs=4096 2>&1 >&4) || return 1
        set -- "$1" $stats
        case "$8" in ''|*[!0-9]*) empty=$((empty+1)); continue;; esac
        if [ "$8" -eq 0 ]; then empty=$((empty+1)); else empty=0; fi
        count=$((count+$8))
        printf '{marker}' >&4 || return 1
        if [ "$1" = first ] && [ $count -ge 1048576000 ]; then return 0; fi
    done
    return 1
}}
end=$((SECONDS+{duration+15}))
input keyevent 23 >/dev/null 2>&1 &
sleep 1
take_file 0 12 || exit
index=0
while [ $SECONDS -lt $end ]; do
    count=0
    drain first || exit
    drain tail &
    old=$!
    index=$((index+1))
    take_file "$index" 65 || exit
    wait "$old"
done
"""

def archive(title,seconds,stop,report,source=None,extension=None):
    def limit():return min(8*3600,seconds+(extension() if extension else 0))
    if not source:check()
    if not shutil.which('ffmpeg'):raise RuntimeError('FFmpeg missing from PATH')
    name=re.sub(r'[^\w .()-]+','-',title.strip())[:60].strip(' .') or 'Antenna'
    folder=LIB/(dt.datetime.now().strftime('%Y-%m-%d %H-%M-%S')+' '+name)
    folder.mkdir(parents=True)
    target=folder/'Recording.ts'
    started=time.monotonic()
    marker='TOSHIBA-'+uuid.uuid4().hex
    sep=marker.encode()
    status={'title':name,'start':dt.datetime.now().isoformat(timespec='seconds'),'requested_seconds':seconds}
    log=folder/'checkpoint.txt'
    def note(s):
        try:
            with log.open('a',encoding='utf8') as f: print(dt.datetime.now().isoformat(timespec='seconds'),s,file=f)
        except OSError:pass
    def update(state):
        if status.get('sync_loss'):state+=' | Possible gap in replay'
        status.update(state=state,requested_seconds=limit(),bytes=target.stat().st_size if target.exists() else 0,elapsed=int(time.monotonic()-started))
        tmp=folder/'status.tmp'
        try:
            tmp.write_text(json.dumps(status,indent=2),encoding='utf8')
            tmp.replace(folder/'status.json')
        except OSError:pass
        try:report(state,target,status.copy())
        except Exception as e:note('Status display failed '+str(e))
    note('Local test' if source else 'Selecting highlighted guide channel or Antenna tile')
    update('Starting')
    args=source or ADB+['exec-out',stream_cmd(marker,8*3600 if extension else seconds)]
    proc=sp.Popen(args,stdout=sp.PIPE,stderr=sp.DEVNULL,creationflags=FLAGS)
    last=[started]
    reason=[]
    done=threading.Event()
    def guard():
        while not done.wait(.45):
            now=time.monotonic()
            if stop.is_set(): msg='Stopped by user'
            elif now-started>=limit():msg='Timer ended'
            elif now-last[0]>(90 if last[0]!=started else 24):msg='Interrupted — source stalled'
            elif shutil.disk_usage(ROOT).free<RESERVE:msg='Stopped — disk reserve reached'
            else:continue
            reason.append(msg)
            if proc.poll() is None:proc.kill()
            return
    watchdog=threading.Thread(target=guard,daemon=True)
    def make_replay():
        try:remux(target,done)
        except Exception as e:note('Replay failed. Raw capture preserved. '+str(e))
    mux=threading.Thread(target=make_replay,daemon=True)
    watchdog.start()
    pending=b''
    sync=0
    aligned=True
    last_ui=last_note=started
    try:
        with target.open('wb',buffering=0) as out:
            mux.start()
            while True:
                part=proc.stdout.read1(131072)
                if not part:break
                data=(pending+part).replace(sep,b'')
                n=next((i for i in range(min(len(data),len(sep)-1),0,-1) if data.endswith(sep[:i])),0)
                pending=data[-n:] if n else b''
                payload=data[:-n] if n else data
                if not payload:continue
                # Check sync across arbitrary ADB read boundaries. Retain original bytes.
                sync_bytes=payload[sync::188]
                if aligned and sync_bytes.count(71)!=len(sync_bytes):
                    status['sync_loss']=True
                    status['sync_events']=status.get('sync_events',0)+1
                    note('Packet alignment lost near byte '+str(out.tell()))
                    aligned=False
                if not aligned and len(payload)>=188*6:
                    for offset in range(188):
                        if payload[offset:offset+188*6:188]==b'G'*6:
                            sync=offset
                            aligned=True
                            break
                sync=(sync-len(payload))%188
                out.write(payload)
                now=time.monotonic()
                last[0]=now
                if now-last_ui>=1:
                    update('Recording')
                    last_ui=now
                if now-last_note>=30:
                    note(str(out.tell())+' bytes saved')
                    last_note=now
            if pending:out.write(pending)
    finally:
        done.set()
        if proc.poll() is None:proc.kill()
        proc.wait()
        watchdog.join()
        proc.stdout.close()
        if mux.ident:mux.join(17)
    if (folder/'Replay.ts').exists():
        try:
            status['playable_seconds']=round(float(cmd(['ffprobe','-v','quiet','-show_entries','format=duration','-of','csv=p=0',str(folder/'Replay.ts')])),1)
        except Exception:pass
    state=reason[0] if reason else 'Source ended'
    if target.stat().st_size<188*1000:state='Missed startup — highlight Antenna and retry'
    elif state=='Source ended' and not source:state='Interrupted — source ended'
    note(state+' / '+str(status.get('playable_seconds','unknown'))+' seconds of replay')
    update(state)
    return target

def replay(path,behind=None):
    if not VLC.exists():raise RuntimeError('VLC not found')
    args=[str(VLC),'--no-one-instance','--no-video-title-show']
    if behind is not None:
        duration=float(cmd(['ffprobe','-v','quiet','-show_entries','format=duration','-of','csv=p=0',str(path)]))
        args+=['--start-time='+str(max(0,int(duration-behind)))]
    sp.Popen(args+[str(path)],creationflags=FLAGS)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--antenna-highlighted',action='store_true',required=True)
    parser.add_argument('--minutes',type=int,default=20)
    parser.add_argument('--title',default='Antenna')
    args=parser.parse_args()
    if not 1<=args.minutes<=480:parser.error('Choose 1 to 480 minutes')
    def progress(state,path,data):
        print(state,data['elapsed'],data['bytes'],flush=True)
    path=archive(args.title,args.minutes*60,threading.Event(),progress)
    result=json.loads((path.parent/'status.json').read_text())
    if result['state']!='Timer ended' or not result.get('playable_seconds'):sys.exit(1)
