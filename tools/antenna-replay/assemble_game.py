"""Join verified, non-overlapping completed game replays in guide order."""
from pathlib import Path
import argparse
import json
import subprocess
from recorder import LIB
from sports import game_key


def probe(path):
    info = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'quiet', '-show_entries',
        'stream=codec_type,codec_name,channels,sample_rate,width,height,time_base:format=duration',
        '-of', 'json', str(path)
    ]))
    streams = info['streams']
    if not all(any(s['codec_type'] == k for s in streams) for k in ('video', 'audio')):
        raise ValueError('Missing audio or video')
    return streams, float(info['format']['duration'])


def assemble(folders, away, home):
    parts = [Path(d).resolve() for d in folders]
    if len(parts) < 2 or len(parts) != len(set(parts)):
        raise ValueError('Supply distinct completed folders in chronological order')
    if any(p.parent != LIB.resolve() for p in parts):
        raise ValueError('Use only local recording folders')
    stamps = [p.name[:19] for p in parts]
    if stamps != sorted(stamps):
        raise ValueError('Check part order')
    title = f'Game {away} at {home}'
    if Path(title).name != title:
        raise ValueError('Invalid team name')
    dest = LIB / (stamps[0] + ' ' + title)
    game_key(dest)
    entries = []
    durations = []
    profile = None
    for part in parts:
        state = json.loads((part/'status.json').read_text(encoding='utf-8-sig'))['state']
        if state.startswith(('Starting','Recording','Missed')):
            raise ValueError('Source is not a completed recording')
        path = (part/'Replay.ts').resolve()
        if path.parent != part or any(c in path.as_posix() for c in ("'",'\n','\r')):
            raise ValueError('Check recording path')
        streams, seconds = probe(path)
        if profile is not None and streams != profile:
            raise ValueError('Track mismatch. Review the stream order or use numbered parts.')
        profile = streams
        durations.append(seconds)
        entries.append("file '" + path.as_posix() + "'")
    dest.mkdir()
    manifest = dest/'order.ffconcat'
    manifest.write_text('ffconcat version 1.0\n' + '\n'.join(entries) + '\n',encoding='utf8')
    pending = dest/'review.ts'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-f','concat','-safe','0',
                    '-i',str(manifest),'-map','0:v','-map','0:a','-c','copy',str(pending)],check=True)
    streams, seconds = probe(pending)
    if streams != profile or abs(seconds-sum(durations)) > 2:
        raise ValueError('Joined track profile or runtime mismatch. Retain sources.')
    for index in range(1, len(parts)):
        subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-ss',
                        str(max(0,sum(durations[:index])-5)),'-i',str(pending),
                        '-t','10','-map','0:v','-map','0:a','-f','null','-'],check=True)
    pending.rename(dest/'Replay.ts')
    (dest/'status.json').write_text(json.dumps(dict(title=title,state='Joined',
                                  playable_seconds=seconds,parts=len(parts))),encoding='utf8')
    return dest


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--away',required=True)
    cli.add_argument('--home',required=True)
    cli.add_argument('folders',nargs='+')
    args = cli.parse_args()
    print(assemble(args.folders,args.away,args.home))
