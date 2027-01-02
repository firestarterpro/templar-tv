"""Single-step local TV evidence capture. Never pushes files or presses Select."""
import argparse,datetime,hashlib,json,os,subprocess,time
from pathlib import Path
from recorder import ADB,SERIAL,TV,remote

keys={'observe':None,'home':3,'up':19,'down':20,'left':21,'right':22,'back':4}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('step',choices=keys)
    p.add_argument('--allow-navigation',action='store_true')
    a=p.parse_args()
    if not TV or not SERIAL or remote('getprop ro.serialno')!=SERIAL:
        p.error('Verify the paired Toshiba first')
    if a.step!='observe' and not a.allow_navigation:
        p.error('Navigation can end rewind. Confirm no active capture before using --allow-navigation.')
    dest=Path.home()/'Antenna-Replay-Evidence'
    dest.mkdir(exist_ok=True)
    now=datetime.datetime.now().astimezone()
    file=dest/(now.strftime('%Y%m%d-%H%M%S-%f')+'-'+a.step+'.png')
    if keys[a.step]:
        remote('input keyevent '+str(keys[a.step]))
        time.sleep(2)
    data=subprocess.check_output(ADB+['exec-out','screencap','-p'],timeout=30)
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Invalid screenshot')
    file.write_bytes(data)
    entry=dict(time=now.isoformat(),step=a.step,key=keys[a.step],file=file.name,sha256=hashlib.sha256(data).hexdigest())
    with (dest/'steps.jsonl').open('a',encoding='utf8') as f:print(json.dumps(entry),file=f)
    print(file)
if __name__=='__main__':main()
