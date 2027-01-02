"""Record the TV's timeshift files in small retried pieces. Runs on Windows and Linux.

Settings (environment): ANTENNA_TV, ANTENNA_SERIAL, ANTENNA_USB as in recorder.py, and
ANTENNA_LIBRARY (output folder), ANTENNA_HOLDERS (5), ANTENNA_READ_TIMEOUT (12 s),
ANTENNA_IDLE_LIMIT (90 s without new data), ANTENNA_ROLL_MIB (512, when to prepare the next file),
ANTENNA_SETTLE (10 s the first file must survive before the key is sent).

The TV removes each file's name 12 to 25 ms after creating it, too short to catch reliably.
So the empty file is created here first and held open; the TV then writes into that same file.

The buffer uses 80% of the drive's free space, then loops over the same files. From then on the
TV's log gives the write position, and reading stays ANTENNA_MARGIN bytes (32 MiB) behind it, because the
log runs about 2 MB ahead of the data. The distance doubles if old footage is ever seen. Each loop needs one more holder per file.
"""
import argparse, datetime as dt, json, os, re, shutil, subprocess as sp, sys, threading, time
from pathlib import Path
import recorder
from recorder import FLAGS, RESERVE, cmd, remote
from replay import remux
from holder import Head, Holder, Stalled

LIBRARY = Path(os.getenv('ANTENNA_LIBRARY') or recorder.LIB)
HOLDERS = int(os.getenv('ANTENNA_HOLDERS', '5'))
READ_TIMEOUT = float(os.getenv('ANTENNA_READ_TIMEOUT', '12'))
IDLE_LIMIT = float(os.getenv('ANTENNA_IDLE_LIMIT', '90'))
ROLL = int(os.getenv('ANTENNA_ROLL_MIB', '512')) * 1024 ** 2
SETTLE = float(os.getenv('ANTENNA_SETTLE', '10'))
PIECE = 32 * 65536
SUB = int(os.getenv('ANTENNA_SUB', str(1024 ** 3)))
MARGIN = int(os.getenv('ANTENNA_MARGIN', str(32 * 1024 ** 2)))
LOG_TAG = os.getenv('ANTENNA_LOG_TAG', 'AM_DEBUG')
LOST = (Stalled, ConnectionError, OSError)
DIAGNOSE = r"""date +%T; grep -i ':15B3 ' /proc/net/tcp /proc/net/tcp6; grep wlan0 /proc/net/wireless; grep MemAvail /proc/meminfo
for p in /proc/[0-9]*; do n=$(cat $p/cmdline 2>/dev/null | tr '\0' ' '); case "$n" in toybox*|cat*|dd*|*'while read op'*) echo "${p#/proc/} ${n:0:30} $(cat $p/wchan 2>/dev/null) $(grep State $p/status)";; esac; done"""

# Is the held first file the one the TV writes to? If its size stays 0 while the drive fills, the TV made another one.
HELD = r"""df -k {usb} | tail -1 | tr -s ' '; ls -li {dir} | tr -s ' '
for p in /proc/[0-9]*; do case "$(cat $p/cmdline 2>/dev/null | tr '\0' ' ')" in *'while read op'*) stat -L -c 'held inode %i size %s' $p/fd/3; ls -l $p/fd/3 | grep -o '(deleted)';; esac; done 2>/dev/null; true"""


class Team:
    """Several holders of the same numbered file. One reads, the rest are spares."""
    def __init__(self, index, note):
        self.index, self.note = index, note
        self.ready, self.stop, self.made = [], threading.Event(), threading.Event()
        self.path = f'{recorder.DIR}/TimeShifting.ts.{index}'
        self.threads = [threading.Thread(target=self._make, daemon=True)]
        self.threads += [threading.Thread(target=self._hold, daemon=True) for _ in range(HOLDERS)]
        for t in self.threads:
            t.start()

    def _make(self):
        # Once only: making it again after the TV removed the name would give a different file.
        while not self.stop.is_set():
            try:
                remote(f'[ -e {self.path} ] || : > {self.path}; [ -e {self.path} ] && echo made')
                break
            except Exception as e:
                self.note(f'File {self.index} not prepared: {type(e).__name__}')
                self.stop.wait(2)
        self.made.set()

    def _hold(self):
        h = None
        self.made.wait()
        while not self.stop.is_set():
            try:
                h = h or Holder(recorder.TV)
                if h.open(self.path, 20):
                    if self.stop.is_set():
                        break
                    self.ready.append(h)
                    self.note(f'File {self.index} held ({len(self.ready)})')
                    return
            except LOST as e:
                self.note(f'File {self.index} holder retry: {e}')
                if h:
                    h.close()
                h = None
                try:
                    cmd(['adb', 'connect', recorder.TV], 10)
                except Exception:
                    pass
                self.stop.wait(2)
        if h:
            h.close()

    @classmethod
    def of(cls, holders, note):
        t = cls.__new__(cls)
        t.index, t.note, t.ready = 0, note, list(holders)
        t.stop, t.path, t.threads = threading.Event(), f'{recorder.DIR}/TimeShifting.ts.0', []
        t.tidy = lambda: None       # file 0 belongs to the Door
        return t

    def take(self):
        return self.ready.pop(0) if self.ready else None

    def close(self):
        self.stop.set()
        while self.ready:
            self.ready.pop().close()

    def tidy(self):
        """Remove the prepared file if the TV never used it."""
        try:
            remote(f'[ -e {self.path} ] && [ ! -s {self.path} ] && rm {self.path}; true')
        except Exception:
            pass


class Door:
    """Keep an empty first file ready while recording, so that a new channel's stream lands in it.

    On a channel change the TV clears its folder and starts again with file 0. Two workers on the TV
    make the file again the moment its name disappears, and hold every version until one gets data.
    """
    def __init__(self, note):
        self.path, self.note = f'{recorder.DIR}/TimeShifting.ts.0', note
        self.held, self.lock, self.stop = [], threading.Lock(), threading.Event()     # (time, holder)
        for _ in range(2):
            threading.Thread(target=self._keep, daemon=True).start()

    def _keep(self):
        fresh = True
        while not self.stop.is_set():
            h = None
            try:
                # A name that is still there with data belongs to the channel being recorded: wait for it to go.
                if fresh and remote(f'[ -e {self.path} ] || : > {self.path}; [ -s {self.path} ] && echo used; true') == 'used':
                    fresh = False
                h = Holder(recorder.TV)
                if h.open(self.path, 5) if fresh else h.renew(self.path, 3600):
                    fresh = False
                    with self.lock:
                        if not self.stop.is_set():
                            self.held.append((time.monotonic(), h))
                            continue
                elif fresh:
                    self.stop.wait(1)
            except Exception as e:
                self.note(f'First file not ready: {type(e).__name__}')
                fresh = True
                self.stop.wait(3)
            if h:
                h.close()

    def renewed(self):
        """Seconds since the file last had to be made again."""
        with self.lock:
            return time.monotonic() - max((t for t, _ in self.held), default=0)

    def data(self):
        """(first bytes, their holder, spares) once a held file has data, else None."""
        with self.lock:
            held = sorted(self.held, key=lambda x: x[0])
        newest = held[-1][0] if held else 0
        last = -9.0
        for t, h in held:
            if t - last < 1:
                continue        # same version as the one before
            last = t
            try:
                d = h.read(timeout=READ_TIMEOUT)
            except LOST:
                self._drop(h)
                continue
            if d:
                spares = [x for u, x in held if x is not h and abs(u - t) < 1]
                with self.lock:
                    self.held = [x for x in self.held if x[1] is not h and x[1] not in spares]
                return d, h, spares
            if newest - t > 1 and time.monotonic() - newest > 60:
                self._drop(h)
        return None

    def _drop(self, h):
        with self.lock:
            self.held = [x for x in self.held if x[1] is not h]
        h.close()

    def close(self):
        self.stop.set()
        with self.lock:
            for _, h in self.held:
                h.close()
            self.held = []
        try:
            remote(f'[ -e {self.path} ] && [ ! -s {self.path} ] && rm {self.path}; true')
        except Exception:
            pass


class Sync:
    """Count breaks in the 188-byte transport packet rhythm and blank pages."""
    def __init__(self):
        self.phase, self.breaks, self.blank = 0, 0, 0

    def feed(self, d):
        self.blank += sum(4096 for i in range(0, len(d), 4096) if not d.count(b'\0', i, i + 4096) < 4096)
        at = self.phase
        while at is not None and at < len(d):
            s = d[at::188]
            if s.count(71) == len(s):
                break
            bad = at + 188 * next(i for i, b in enumerate(s) if b != 71)
            self.breaks += 1
            at = next((j for j in range(bad + 1, max(bad + 1, len(d) - 188 * 5)) if d[j:j + 188 * 5:188] == b'G' * 5), None)
        self.phase = 0 if at is None else (at - len(d)) % 188


def keep_awake(on):
    if os.name == 'nt':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


def record(title, seconds, stop=None, report=print, join=None, start_timeout=30, key=None, planned_channel=None, job=None, follow=True):
    """Press Select (or key) once the first file is held. join=N waits for file N and sends no key by itself.

    follow: when the TV's channel changes, go on with the new channel in a new part. The TV is never tuned back.
    job: id of a job whose control file may move the end or stop the recording.
    """
    stop = stop or threading.Event()
    recorder.find_usb()
    if join is None:
        recorder.check()
        key = key or 23
    elif remote('getprop ro.serialno') != recorder.SERIAL:
        raise RuntimeError('TV serial did not match')
    name = re.sub(r'[^\w .()-]+', '-', title.strip())[:60].strip(' .') or 'Antenna'
    folder = LIBRARY / (dt.datetime.now().strftime('%Y-%m-%d %H-%M-%S') + ' ' + name)
    folder.mkdir(parents=True)
    target, lock = folder / 'Recording.ts', threading.Lock()
    clock = lambda t=None: dt.datetime.fromtimestamp(t or time.time()).astimezone().isoformat(timespec='seconds')
    status = dict(title=name, start=dt.datetime.now().isoformat(timespec='seconds'), requested_seconds=seconds,
                  stalls=0, gaps=0, files=0, loops=0, stale_pages=0, planned_channel=planned_channel,
                  job=job, planned_end=clock(time.time() + seconds), reason=None, stopped=None)

    def note(text, log='checkpoint.txt'):
        with lock:
            try:
                with (folder / log).open('a', encoding='utf8') as f:
                    print(dt.datetime.now().isoformat(timespec='seconds'), text, file=f)
            except OSError:
                pass

    def update(state):
        status.update(state=state, bytes=before + total, elapsed=int(time.monotonic() - started),
                      sync_events=sync.breaks, sync_loss=sync.breaks > 0, blank_bytes=sync.blank)
        try:
            (folder / 'status.tmp').write_text(json.dumps(status, indent=2), encoding='utf8')
            (folder / 'status.tmp').replace(folder / 'status.json')
        except OSError:
            pass
        report(state, target, status.copy())

    def channel_line(at, part, size, channel=None, **more):
        with lock, (folder / 'channels.jsonl').open('a', encoding='utf8') as f:
            print(json.dumps(dict(at=clock(at), part=part, bytes=size, channel=channel, station=None, **more)), file=f)

    def off_antenna():
        try:
            t = remote("dumpsys power | grep mWakefulness=; dumpsys window | grep mCurrentFocus")
            return 'mWakefulness=Awake' not in t or 'com.amazon.tv.livetv' not in t
        except Exception:
            return False

    def control():
        """Read the job's control file: a new end (time.time() style), or a stop."""
        nonlocal ends
        try:
            c = json.loads((LIBRARY / 'jobs' / f'{job}.control.json').read_text(encoding='utf8'))
            if c.get('stop') and not stop.is_set():
                status['reason'] = c.get('reason')
                status['stopped'] = dict(by=c.get('by'), reason=c.get('reason'), at=clock())
                note(f'Stopped by the control file ({c.get("by")}): {c.get("reason")}')
                stop.set()
            if c.get('end'):
                new = dt.datetime.fromisoformat(c['end'])
                new = min(new.timestamp(), born + 12 * 3600) if new.tzinfo else 0
                old = ends or born + seconds
                if new > old + 1 or 0 < new < old - 1 and c.get('by') == 'owner':
                    ends, status['planned_end'] = new, clock(new)
                    note(f'Planned end is now {clock(new)} ({c.get("by")})')
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError) as e:
            if str(e) not in seen:
                seen.add(str(e))
                note(f'Control file ignored: {e}')

    def watch():
        while not done.wait(30):
            try:
                note(remote(f"df -k {recorder.USB} | tail -1; dumpsys window | grep mCurrentFocus").replace('\n', ' | '), 'tv.log')
            except Exception as e:
                note(f'TV check failed: {type(e).__name__}', 'tv.log')

    def diagnose():
        try:
            note(remote(DIAGNOSE), 'stall.log')
        except Exception as e:
            note(f'No diagnosis: {type(e).__name__}', 'stall.log')

    def look(when):
        try:
            note(when + '\n' + remote(HELD.format(usb=recorder.USB, dir=recorder.DIR)), 'start.log')
        except Exception as e:
            note(f'{when}: {type(e).__name__}', 'start.log')

    def look_later():
        for wait in (4, 14):
            if not done.wait(wait):
                look(f'after Select, bytes saved {total}')

    def make_replay(target, done):
        try:
            remux(target, done, target.name.replace('Recording', 'Replay'))
        except Exception as e:
            note(f'Replay failed, raw capture kept: {e}')

    total, sync, done, started = 0, Sync(), threading.Event(), time.monotonic()
    before, part, born, ends, seen, door, ended = 0, 1, time.time(), None, set(), None, threading.Event()
    keep_awake(True)
    index = join or 0
    team, following, holder = Team(index, note), None, None
    teams, head = {index: team}, Head(recorder.TV, LOG_TAG)
    out = target.open('wb', buffering=0)
    muxes = [threading.Thread(target=make_replay, args=(target, ended), daemon=True)]
    muxes[0].start()
    threading.Thread(target=watch, daemon=True).start()
    state, coming = 'Interrupted', None
    try:
        update('Starting')
        # A channel change still settling can delete the prepared file, so it must
        # survive SETTLE seconds before the key is sent.
        made = time.monotonic()
        while not stop.wait(.2):
            if team.ready and not key:
                break
            if time.monotonic() - made < SETTLE:
                continue
            if team.ready and remote(f'[ -e {team.path} ] && echo yes; true') == 'yes':
                break
            if time.monotonic() - started > 6 * SETTLE:
                state = 'Missed startup, no file held'
                return folder
            note('The prepared file was removed. Preparing it again')
            team.close()
            team, made = Team(index, note), time.monotonic()
            teams[index] = team
        if key:
            remote(f'input keyevent {key}')
            threading.Thread(target=look_later, daemon=True).start()
        started = last = shown = tried = time.monotonic()
        position, lost, status['files'] = 0, None, 1
        paused, looked, checked, part_start = None, 0.0, 0.0, started
        lap, size, base = 1, 0, 0      # loop number, loop length, where this file starts in the loop
        begins, tails, old, margin = {index: 0}, {}, None, MARGIN

        def write(d):
            nonlocal total, position
            out.write(d)
            sync.feed(d)
            total += len(d)
            position += len(d)

        def drain(h, put=None):
            for block in (4096, 64, 1):
                while (d := h.read(block, 128, READ_TIMEOUT)):
                    (put or write)(d)

        def exactly(h, n):
            for block in (65536, 4096, 64, 1):
                while n >= block:
                    d = h.read(block, min(32, n // block), READ_TIMEOUT)
                    if not d:
                        raise Stalled(f'{n} bytes missing at the end of the loop')
                    write(d)
                    n -= len(d)

        def check_stale(d):
            # Pages identical to the previous loop would be old footage.
            nonlocal margin
            with target.open('rb') as f:
                f.seek(old + position)
                was = f.read(len(d))
            stale = sum(d[i:i + 4096] == was[i:i + 4096] and d.count(b'\0', i, i + 4096) < 4096
                        for i in range(0, len(was) - 4095, 4096))
            if stale:
                status['stale_pages'] += stale
                margin = min(margin * 2, MARGIN * 4)
                note(f'OLD FOOTAGE: {stale} pages of file {index} at {position}. Staying {margin} bytes behind')

        def enter(n):
            # Move to file n of a later loop, using a holder that has not read it yet.
            nonlocal index, position, last, old, team
            old, index, position, last = begins.get(n), n, 0, time.monotonic()
            begins[n], team = total, teams[n]
            status['files'] += 1

        while True:
            now = time.monotonic()
            # In the loop the copy runs behind the broadcast, so the last part needs extra time.
            behind = margin * (now - part_start) / total if lap > 1 and not paused else 0
            if job and now - checked > 5:
                checked = now
                control()
            if stop.is_set() or (time.time() - ends if ends else now - started - seconds) >= behind:
                # A stop from the control file is a planned finish, status['stopped'] tells who and why.
                early = stop.is_set() and not (status['stopped'] and before + total)
                state = 'Stopped by user' if early else 'Timer ended' if before + total else 'Missed startup, no data'
                break
            if shutil.disk_usage(folder).free < RESERVE:
                state = 'Stopped, disk reserve reached'
                break
            if now - shown >= 1:
                update(paused or 'Recording')
                shown = now
            data = b''
            if follow and total and not door and now - part_start > 15:
                door = Door(note)
            # A new channel shows as data in a newly made file 0. Look when the old one stops or the file was replaced.
            if door and not coming and now - looked > 1 and (now - last > 3 or lost or door.renewed() < 60):
                looked = now
                coming = door.data()
                if coming:
                    came = time.time()
                    note('The channel changed. Saving the rest of the old one')
                    margin = min(margin, MARGIN // 8)       # the TV no longer writes to the old files
            if not holder and not lost:
                holder = team.take()
                if holder and position:
                    try:
                        holder.skip(position)
                        note(f'Spare continues file {index} at {position}')
                    except LOST as e:
                        note(f'Spare failed: {e}')
                        holder.close()
                        holder = None
                        continue
                elif not holder:
                    lost = now
                    status['gaps'] += 1
                    note(f'GAP: no holder left for file {index} at {position}. Waiting for the next file')
            pieces = 32
            if lap > 1:
                # Bytes that are certainly new: up to the end of this file and behind the TV's writing.
                written = (head.laps * size + (head.end or 0)) - (lap - 1) * size - base
                last_file = size - base < SUB
                goal = size - base if last_file else SUB
                pieces = max(0, min(PIECE, goal - position, written - margin - position)) // 65536
                if holder and goal - position < 65536 and written >= goal + margin:
                    try:
                        if last_file:
                            exactly(holder, goal - position)
                        else:
                            rest = bytearray()
                            drain(holder, rest.extend)
                            was, keep = tails.get(index, b''), len(rest)
                            if len(rest) == len(was):
                                keep = next((i + 1 for i in range(len(rest) - 1, -1, -1) if rest[i] != was[i]), 0)
                                keep = min(len(rest), -(-keep // 256) * 256)
                            tails[index] = bytes(rest)
                            write(rest[:keep])
                    except LOST as e:
                        status['stalls'] += 1
                        note(f'STALL {status["stalls"]} at the end of file {index}, loop {lap}: {e}')
                        holder.close()
                        holder = None
                        continue
                    note(f'File {index} finished at {position}, loop {lap}')
                    holder.close()
                    holder = None
                    if last_file:
                        lap, base, n = lap + 1, 0, 0
                        status['loops'] = lap - 1
                    else:
                        base, n = base + position, index + 1
                    enter(n)
                    continue
            if holder and pieces:
                try:
                    data = holder.read(count=pieces, timeout=READ_TIMEOUT)
                except LOST as e:
                    status['stalls'] += 1
                    note(f'STALL {status["stalls"]} file {index} at {position}: {e}')
                    threading.Thread(target=diagnose, daemon=True).start()
                    holder.close()
                    holder = None
                    continue
            if data:
                if paused:
                    paused = None
                    note('Data is back on the same channel')
                    channel_line(None, target.name, total, planned_channel if part == 1 else None)
                if not total:
                    started = part_start = now
                    if not ends:
                        status['planned_end'] = clock(time.time() + seconds)
                    channel_line(None, target.name, 0, planned_channel)
                    head.reset()
                    note('First data')
                if old is not None:
                    check_stale(data)
                write(data)
                last = now
            elif not total:
                if now - started > start_timeout:
                    state = 'Missed startup, no data'
                    break
                stop.wait(.5)
                continue
            if lap == 1 and (position >= ROLL or lost) and not following:
                following = teams[index + 1] = Team(index + 1, note)
            if lap > 1 and not pieces and time.monotonic() - head.seen < 30:
                last = now     # waiting on purpose, the TV is still writing
            idle = now - last
            fresh = None
            if following and following.ready and (lost or not data and idle >= 5):
                fresh = following.take()
                try:
                    opening = fresh.read(timeout=READ_TIMEOUT)
                except LOST as e:
                    note(f'File {index + 1} holder failed: {e}')
                    fresh.close()
                    continue
                if not opening:
                    following.ready.append(fresh)
                    fresh = None
            # The TV may finish a short last file and loop while this one is still being closed,
            # so an unread next file always comes first.
            # The TV only logs its position once it loops, so a first position far behind ours means loop 2.
            if lap == 1 and not head.laps and head.end is not None and head.end < total - min(SUB // 16, total // 4):
                head.laps = 1
            if coming and not fresh and not data and (lap > 1 or lost or idle >= 2):
                if holder and lap == 1:
                    try:
                        drain(holder)
                    except LOST as e:
                        note(f'End of the old channel cut short: {e}')
                note(f'Part {part} finished at {total}')
                for t in {id(t): t for t in (*teams.values(), team, following) if t}.values():
                    t.close()
                    t.tidy()
                if holder:
                    holder.close()
                ended.set()
                out.close()
                (opening, holder, spares), coming = coming, None
                before, total, part, ended = before + total, 0, part + 1, threading.Event()
                target = folder / f'Recording-{part}.ts'
                out = target.open('wb', buffering=0)
                muxes.append(threading.Thread(target=make_replay, args=(target, ended), daemon=True))
                muxes[-1].start()
                breaks, blank = sync.breaks, sync.blank
                sync = Sync()
                sync.breaks, sync.blank = breaks, blank
                head.reset()
                team, following, lost, paused = Team.of(spares, note), None, None, None
                teams, index, position, last, part_start = {0: team}, 0, 0, time.monotonic(), time.monotonic()
                lap, size, base, begins, tails, old, margin = 1, 0, 0, {0: 0}, {}, None, MARGIN
                status['files'] += 1
                channel_line(came, target.name, 0)
                note(f'Part {part} started')
                write(opening)
                continue
            if not fresh and lap == 1 and holder and not data and idle >= 5 and head.laps and 0 in begins:
                try:
                    drain(holder)
                except LOST as e:
                    status['stalls'] += 1
                    note(f'STALL {status["stalls"]} before the loop at {position}: {e}')
                    holder.close()
                    holder = None
                    continue
                note(f'File {index} finished at {position}. The TV now loops over {total} bytes')
                holder.close()
                holder, size, lap, base, status['loops'] = None, total, 2, 0, 1
                if following:
                    following.close()
                    following.tidy()
                    teams.pop(index + 1)
                    following = None
                enter(0)
                continue
            if fresh:
                if holder:
                    try:
                        drain(holder)
                    except LOST as e:
                        status['stalls'] += 1
                        note(f'STALL {status["stalls"]} at the end of file {index}, {position}: {e}')
                        holder.close()
                        holder = team.take()
                        try:
                            if holder:
                                holder.skip(position)
                                drain(holder)
                        except LOST as e:
                            status['gaps'] += 1
                            note(f'GAP at the end of file {index}: {e}')
                    if holder:
                        holder.close()
                note(f'File {index} finished at {position}')
                with target.open('rb') as f:
                    f.seek(begins[index] + SUB)
                    tails[index] = f.read(max(0, position - SUB))
                begins[index + 1] = total
                team, following, holder, lost = following, None, fresh, None
                index, position, last = index + 1, 0, time.monotonic()
                write(opening)
                status['files'] += 1
                continue
            if follow and door and not paused and not coming and (idle > 30 or lost and now - lost > 30):
                away = off_antenna()
                if away or idle > IDLE_LIMIT or lost:
                    paused = 'Paused, not antenna' if away else 'Paused, no signal'
                    note(paused)
                    channel_line(None, None, 0, source='not_antenna' if away else 'no_signal')
            if paused:
                stop.wait(1)
                continue
            if lost and now - lost > 45 * 60 or not lost and idle > IDLE_LIMIT:
                state = 'Interrupted, source ended'
                break
            if not lost and pieces and idle > 20 and now - tried > 20 and team.ready:
                tried = now
                note(f'No new data for {idle:.0f}s at {position}. Trying a spare')
                threading.Thread(target=diagnose, daemon=True).start()
                holder.close()
                holder = None
                continue
            if lap > 1 and lost:
                state = 'Interrupted, no holder left in the loop'
                break
            if len(data) < PIECE:
                stop.wait(1)
        return folder
    finally:
        done.set()
        ended.set()
        if door:
            door.close()
        if coming:
            for h in (coming[1], *coming[2]):
                h.close()
        out.close()
        if holder:
            holder.close()
        head.stopped = True
        for t in {id(t): t for t in (*teams.values(), team, following) if t}.values():
            t.close()
            t.tidy()
        for mux in muxes:
            mux.join(60)
        try:
            status['playable_seconds'] = round(sum(float(cmd(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(p)], 60))
                                                   for p in folder.glob('Replay*.ts')), 1)
        except Exception:
            pass
        if status['gaps'] or status['stale_pages'] or sync.blank or sync.breaks:
            state += ' | Possible gap in replay'
        note(state)
        update(state)
        keep_awake(False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument('--antenna-highlighted', action='store_true', help='press Select on the highlighted tile')
    how.add_argument('--join', type=int, metavar='N', help='wait for file N, send no key')
    p.add_argument('--minutes', type=int, default=20)
    p.add_argument('--title', default='Antenna')
    a = p.parse_args()
    if not 1 <= a.minutes <= 480:
        p.error('Choose 1 to 480 minutes')
    seen = [0, '']

    def progress(state, path, d):
        if state != seen[1] or time.monotonic() - seen[0] > 300:
            seen[:] = [time.monotonic(), state]
            print(dt.datetime.now().strftime('%H:%M:%S'), state, d['elapsed'], 's', d['bytes'], 'bytes, stalls', d['stalls'], 'gaps', d['gaps'], flush=True)
    folder = record(a.title, a.minutes * 60, report=progress, join=a.join, start_timeout=30 if a.join is None else 2700)
    result = json.loads((folder / 'status.json').read_text(encoding='utf8'))
    print(json.dumps(result), flush=True)
    sys.exit(0 if result['state'].startswith('Timer ended') else 1)
