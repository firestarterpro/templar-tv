"""Rehearse the recorder on Linux without a TV, including the looping rewind buffer.

python3 rehearse.py PORT [READ ...]   PORT is any free local port; each READ number is made to fail once.
A stand-in ADB server runs the TV-side commands in local bash. Prints MATCHES when every byte is right.
"""
import json,os,random,shutil,subprocess as sp,sys,tempfile
from pathlib import Path
H=Path(__file__).resolve().parent;port=int(sys.argv[1]);FAIL=set(map(int,sys.argv[2:]))
W=Path(tempfile.mkdtemp(prefix='antenna-rehearsal-'));(W/'bin').mkdir();(W/'d').mkdir();log=W/'log';log.touch()
(W/'bin/adb').write_text('#!/bin/bash\n[ "$3" = shell ] && exec bash -c "$4"\nexit 0\n');(W/'bin/toybox').write_text('#!/bin/bash\nexec "$@"\n');(W/'bin/getprop').write_text('#!/bin/bash\necho SIM\n')
for f in(W/'bin').iterdir():f.chmod(0o755)
os.environ.update(PATH=f"{W}/bin:{os.environ['PATH']}",FAKE_LOG=str(log),ANDROID_ADB_SERVER_PORT=str(port),ANTENNA_TV='sim',ANTENNA_SERIAL='SIM',ANTENNA_USB=str(W),ANTENNA_LIBRARY=str(W/'out'),ANTENNA_ROLL_MIB='0',ANTENNA_SUB=str(2*2**20),ANTENNA_MARGIN='131072',ANTENNA_LOG_TAG='RECSIM')
sys.path[:0]=[str(H),str(H.parent)]
import fakeadb;fakeadb.start(port)
import recorder,capture
from holder import Holder,Stalled
recorder.DIR=str(W/'d');data=random.Random(5).randbytes(256*56000);(W/'src').write_bytes(data)
sh=f'''cd {W}/d; sleep 4; s=0; w=0; f=0; p=0; k=0; l=0
while [ $s -lt 56000 ]; do n=$((k%3==0?97:(k%3==1?61:84))); k=$((k+1)); [ $((s+n)) -gt 56000 ] && n=$((56000-s))
 [ $((w+n)) -gt 19000 ] && n=$((19000-w))
 if [ $((p*256)) -ge {2*2**20} ]; then f=$((f+1)); p=0; fi
 dd if={W}/src of=TimeShifting.ts.$f bs=256 skip=$s seek=$p count=$n conv=notrunc 2>/dev/null
 s=$((s+n)); p=$((p+n)); a=$w; w=$((w+n)); [ $w -ge 19000 ] && {{ w=0; f=0; p=0; l=1; }}
 [ $l = 1 ] && echo "I/RECSIM: [tfile] new fragment 0x1[time:1 start:$((a*256)) end:$((w*256))]" >> {log}
 sleep 0.05
done'''
real=Holder.read;n=[0]
def read(self,*a,**k):
    d=real(self,*a,**k);n[0]+=1
    if n[0] in FAIL and d:raise Stalled('injected, dropped %d bytes'%len(d))
    return d
Holder.read=read
g=sp.Popen(['bash','-c',sh]);folder=capture.record('loop',52,report=lambda *a:None,join=0,start_timeout=20);g.kill()
got=(folder/'Recording.ts').read_bytes()
i=next((i for i in range(0,min(len(got),len(data)),4096) if got[i:i+4096]!=data[i:i+4096]),None)
print('MATCHES' if data.startswith(got) else f'DIFFERS near {i}',len(got),'of',len(data))
print('\n'.join(l for l in(folder/'checkpoint.txt').read_text().split('\n') if 'held' not in l))
s=json.loads((folder/'status.json').read_text());print({k:s[k] for k in('state','stalls','gaps','files','loops','stale_pages')})
shutil.rmtree(W)
