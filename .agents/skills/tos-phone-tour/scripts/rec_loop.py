"""Bounded recorder for the phone (work order 94, item 3, issue #55): chained screenrecord pieces with a small default size, a pull-and-delete after EVERY piece, a free-space check before
each piece and never more than N pieces on the phone.

WHY. On 2026-12-16 the phone filled up (469 MB free, a system dialog over the game) because the operator's loop (`recloop.sh`: 720x1560, 8 Mbit, 178 s per piece) left its pieces on the
phone until the battle was over. A piece at 8 Mbit and 178 s is 178 MB at most (the size of the 344 pieces of gods-night/video: 178,088,100 bytes = 8 Mbit x 178 s / 8; the median is 67 MB, the
smallest 1.5 MB). At the default here (540x1170, 3 Mbit) a piece is at most 66.8 MB and, with a screen that mostly stands still, 2 to 11 MB (the commander's measure). The WORST CASE of a piece is
bit rate x seconds / 8 and the free-space check uses it.

  python rec_loop.py --serial SERIAL --out DIR [--first 1] [--prefix g] [--size 540x1170] [--bit-rate 3000000] [--piece-s 178] [--overlap-s 12]
                     [--max-pieces 3] [--min-free-mb 1500] [--remote-dir /sdcard] [--stop-file DIR/STOP] [--dry]
  Stop it:  touch DIR/STOP   (the running piece ends, is pulled and deleted, then the loop ends with exit 0)

Per piece: (1) the stop file? (2) free space on the phone: stop the recording, say so, exit 3 when the free space minus the worst case of one more piece is under --min-free-mb; (3) pieces on the
phone: when --max-pieces or more are there, pull-and-delete the finished ones first, and stop (exit 3) when that does not help; (4) start piece N; the next one starts --overlap-s seconds before
this one ends (no gap in the recording); (5) the piece before is pulled as soon as it has ended and deleted from the phone ONLY when the pulled file has the size of the file on the phone (a failed
pull stays on the phone, counts as a piece there, and is retried before the next piece). The pieces are named PREFIX + number (g01.mp4): `--first` continues a series.
Log: DIR/rec.log, one line per event (REC start, REC pulled, REC STOPPED: reason). Exit: 0 stopped by the stop file, 3 stopped for storage (the reason is the last line of the log and of the
output), 1 the phone does not answer.
Tests: test_wo94_recorder.py (a fake adb that keeps files with sizes; the sleeps are counted, not slept). NOT run against a phone yet: the first live use is a short run (two pieces of 30 s).
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import adb_seam

DEFAULT_SIZE = '540x1170'
DEFAULT_BIT_RATE = 3_000_000
DEFAULT_PIECE_S = 178            # screenrecord stops by itself at 180 s
DEFAULT_OVERLAP_S = 12
DEFAULT_MAX_PIECES = 3
DEFAULT_MIN_FREE_MB = 1500
PULL_WAIT_S = 3                  # after a piece has ended: let the phone close the file
EXIT_STORAGE = 3
EXIT_REFUSED = 2             # a start that would lose a recording: an old stop file, a local file with the name of a piece
EXIT_PHONE = 1


class PhoneError(RuntimeError):
    """The phone does not answer (adb failed three times)."""


def next_number(out_dir, prefix):
    """The first piece number of a new run in OUT_DIR: the highest PREFIX+number.mp4 there plus 1 (1 in an empty or new folder). A second run never starts at g01 over the videos of the first."""
    found = [int(m[1]) for p in Path(out_dir).glob(prefix + '*.mp4') for m in [re.fullmatch(re.escape(prefix) + r'([0-9]+)\.mp4', p.name)] if m]
    return max(found, default=0) + 1


def worst_case_bytes(bit_rate, seconds):
    """The most that a piece can take: bit rate x seconds / 8 (screenrecord never writes more on average; the measure of 344 pieces equals it)."""
    return int(bit_rate * seconds / 8)


def parse_free_kb(df_text):
    """The free kilobytes from the text of `df -k PATH` on the phone (toybox: `Filesystem 1K-blocks Used Available Use% Mounted on`): the number in front of the `NN%` column of the last line.
    None when it cannot be read (the caller then stops: an unknown free space is not a safe one)."""
    for line in reversed([l for l in (df_text or '').splitlines() if l.strip()]):
        parts = line.split()
        for i, token in enumerate(parts):
            if re.fullmatch(r'[0-9]{1,3}%', token) and i >= 1 and parts[i - 1].isdigit():
                return int(parts[i - 1])
    return None


class Phone:
    """The few adb calls of the recorder through one runner (a test gives a fake). RUN(args) -> (exit code, stdout)."""

    def __init__(self, serial, run=None, sleep=time.sleep):
        self.prefix = adb_seam.command(serial)
        self.run = run or self._run
        self.sleep = sleep

    def _run(self, args, timeout=120):
        try:
            done = subprocess.run([*self.prefix, *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        except (OSError, subprocess.SubprocessError):
            return 1, ''
        return done.returncode, done.stdout

    def shell(self, command, retries=3):
        for _ in range(retries):
            code, out = self.run(['shell', command])
            if code == 0:
                return out
            self.sleep(1)
        raise PhoneError(f'adb shell {command!r} failed {retries} times')

    def free_kb(self, remote_dir):
        return parse_free_kb(self.shell(f'df -k {remote_dir}'))

    def pieces(self, remote_dir, prefix):
        """Names of the pieces on the phone (PREFIX + digits + .mp4), sorted."""
        out = self.shell(f'ls {remote_dir}')
        return sorted(n for n in (l.strip() for l in out.splitlines()) if re.fullmatch(re.escape(prefix) + r'[0-9]+\.mp4', n))

    def size(self, path):
        out = self.shell(f'stat -c %s {path}').strip()
        return int(out) if out.isdigit() else None

    def recording(self):
        """True while a screenrecord process runs on the phone."""
        return bool(self.shell('pidof screenrecord || true').strip())

    def start(self, size, bit_rate, seconds, path):
        self.shell(f'nohup screenrecord --size {size} --bit-rate {bit_rate} --time-limit {seconds} {path} >/dev/null 2>&1 &')

    def pull(self, remote, local):
        code, _ = self.run(['pull', remote, str(local)])
        return code == 0

    def remove(self, path):
        self.shell(f'rm {path}')


class Recorder:
    def __init__(self, phone, out_dir, *, first=1, prefix='g', size=DEFAULT_SIZE, bit_rate=DEFAULT_BIT_RATE, piece_s=DEFAULT_PIECE_S, overlap_s=DEFAULT_OVERLAP_S,
                 max_pieces=DEFAULT_MAX_PIECES, min_free_mb=DEFAULT_MIN_FREE_MB, remote_dir='/sdcard', stop_file=None, sleep=time.sleep, clock=time.time, say=print):
        if not re.fullmatch(r'[0-9]{3,4}x[0-9]{3,4}', size):
            raise ValueError('--size is WIDTHxHEIGHT, for example 540x1170')
        if not 100_000 <= bit_rate <= 20_000_000 or not 10 <= piece_s <= 178 or not 0 <= overlap_s < piece_s // 2 or not 2 <= max_pieces <= 20 or min_free_mb < 0:
            raise ValueError('bit rate 100000 to 20000000, piece seconds 10 to 178, overlap under half a piece, 2 to 20 pieces (the next piece starts while the last one still runs), a free-space limit of 0 or more')
        self.phone, self.out = phone, Path(out_dir)
        self.n, self.prefix, self.size, self.bit_rate, self.piece_s, self.overlap_s = first, prefix, size, bit_rate, piece_s, overlap_s
        self.max_pieces, self.min_free_mb, self.remote_dir = max_pieces, min_free_mb, remote_dir.rstrip('/')
        self.stop_file = Path(stop_file) if stop_file else self.out / 'STOP'
        self.sleep, self.clock, self.say = sleep, clock, say
        self.pulled = []
        self.started = []           # (name, start time) of the pieces not yet pulled

    # ---- helpers ----------------------------------------------------------------------------------------------------------
    def name(self, n):
        return f'{self.prefix}{n:02d}.mp4'

    def log(self, text):
        line = f"{time.strftime('%H:%M:%S', time.localtime(self.clock()))} {text}"
        with (self.out / 'rec.log').open('a', encoding='utf-8') as f:
            f.write(line + '\n')
        self.say(line)

    def stopping(self):
        return self.stop_file.exists()

    def wait(self, seconds):
        """Sleep in steps of one second; True when the stop file appeared."""
        for _ in range(int(seconds)):
            if self.stopping():
                return True
            self.sleep(1)
        return self.stopping()

    # ---- the storage rules ------------------------------------------------------------------------------------------------
    def free_ok(self):
        """(ok, reason). The free space minus the worst case of one more piece must stay above the limit; an unreadable free space is not ok."""
        free = self.phone.free_kb(self.remote_dir)
        if free is None:
            return False, 'the free space of the phone cannot be read (df gave nothing usable)'
        need_kb = worst_case_bytes(self.bit_rate, self.piece_s) // 1024 + self.min_free_mb * 1024
        if free < need_kb:
            return False, f'free space {free // 1024} MB is under the limit: {self.min_free_mb} MB plus {worst_case_bytes(self.bit_rate, self.piece_s) // 1048576} MB for one more piece'
        return True, ''

    def pull_and_delete(self, name):
        """Pull one piece; delete it on the phone only when the local file has the size of the remote file. True when it is gone from the phone.
        Review 94: (1) a local file with this name is never overwritten (the videos are cited by number); (2) the pull goes to NAME.part and is renamed after the size check;
        (3) the size on the phone must be the same twice, one second apart (a file that still grows is open)."""
        remote = f'{self.remote_dir}/{name}'
        local, part = self.out / name, self.out / (name + '.part')
        want = self.phone.size(remote)
        if want is None:
            self.log(f'REC {name} is not on the phone any more')
            return True
        if local.exists():
            self.log(f'REC {name} exists in {self.out}: not pulled, not deleted on the phone (use another --first or another --out)')
            return False
        self.phone.sleep(1)
        if self.phone.size(remote) != want:
            self.log(f'REC {name} still grows on the phone: not pulled yet')
            return False
        if not self.phone.pull(remote, part):
            self.log(f'REC pull of {name} failed: it stays on the phone')
            return False
        got = part.stat().st_size if part.exists() else None
        if got != want:
            self.log(f'REC pull of {name}: {got} bytes here, {want} on the phone: it stays on the phone')
            return False
        part.replace(local)
        self.phone.remove(remote)
        self.pulled.append((name, got))
        self.log(f'REC pulled {name} ({got} bytes), deleted on the phone')
        return True

    def running(self):
        """The pieces that this loop started and that may still be recording (started less than a piece length plus the close time ago). They are never pulled and never deleted."""
        return {n for n, t in self.started if self.clock() - t < self.piece_s + PULL_WAIT_S}

    def drain(self, wait_for_end=False):
        """Pull-and-delete every piece that is on the phone and finished (a piece that may still record is left alone: deleting an open file loses the recording). With WAIT_FOR_END the
        loop waits for the recording to end first (the last piece)."""
        skip = set() if wait_for_end else self.running()
        if wait_for_end:
            for _ in range(self.piece_s + 10):
                if not self.phone.recording():
                    break
                self.sleep(1)
            self.sleep(PULL_WAIT_S)
        for name in self.phone.pieces(self.remote_dir, self.prefix):
            if name not in skip:
                self.pull_and_delete(name)
        self.started = [(n, t) for n, t in self.started if n in self.phone.pieces(self.remote_dir, self.prefix)]

    def storage_stop(self, reason, code=EXIT_STORAGE):
        self.log(f'REC STOPPED: {reason}')
        self.drain(wait_for_end=True)
        return code

    # ---- the loop ------------------------------------------------------------------------------------------------------------
    def run(self):
        try:
            return self._run()
        except PhoneError as error:
            self.log(f'REC STOPPED: the phone does not answer ({error})')
            return EXIT_PHONE

    def _run(self):
        self.out.mkdir(parents=True, exist_ok=True)
        if self.stopping():
            self.log(f'REC STOPPED: the stop file {self.stop_file} is present: nothing was started (remove it to record)')
            return EXIT_REFUSED
        while not self.stopping():
            ok, reason = self.free_ok()
            if not ok:
                return self.storage_stop(reason)
            on_phone = self.phone.pieces(self.remote_dir, self.prefix)
            if len(on_phone) >= self.max_pieces:
                self.drain()                                         # the finished ones go first (a recording piece fails the size check: it stays)
                on_phone = self.phone.pieces(self.remote_dir, self.prefix)
                if len(on_phone) >= self.max_pieces:
                    return self.storage_stop(f'{len(on_phone)} pieces are on the phone (limit {self.max_pieces}) and pulling did not remove them')
            name = self.name(self.n)
            if f'{name}' in on_phone:   # review 94 round 3: pull a leftover first (a failed pull of an earlier run): the second start must not be needed
                self.drain()
                on_phone = self.phone.pieces(self.remote_dir, self.prefix)
                while name not in on_phone and (self.out / name).exists():   # the leftover is a local file now: the new piece takes the next free number
                    self.n += 1
                    name = self.name(self.n)
            if f'{name}' in on_phone:
                return self.storage_stop(f'{name} is already on the phone (an earlier run left it): screenrecord would write over it (use another --first)', EXIT_REFUSED)
            if (self.out / name).exists():
                return self.storage_stop(f'{name} already exists in {self.out}: it would be overwritten (use another --first or another --out)', EXIT_REFUSED)
            self.phone.start(self.size, self.bit_rate, self.piece_s, f'{self.remote_dir}/{name}')
            self.log(f'REC start {name} ({self.size}, {self.bit_rate // 1000} kbit/s, {self.piece_s} s, at most {worst_case_bytes(self.bit_rate, self.piece_s) // 1048576} MB)')
            self.started.append((name, self.clock()))
            self.n += 1
            # the piece before ended `overlap_s` seconds after this one started: pull it then (every piece is pulled after it ended, not after the battle)
            if len(self.started) > 1:
                if self.wait(self.overlap_s + PULL_WAIT_S):
                    break
                previous = self.started[-2][0]
                if self.pull_and_delete(previous):
                    self.started = [s for s in self.started if s[0] != previous]
                rest = self.piece_s - self.overlap_s - self.overlap_s - PULL_WAIT_S
            else:
                rest = self.piece_s - self.overlap_s
            if rest > 0 and self.wait(rest):
                break
        self.log('REC stop requested: the last piece ends and is pulled')
        self.drain(wait_for_end=True)
        try:
            self.stop_file.unlink()   # review 94 round 2 M: the stop file is obeyed once; the next start in this folder must not be refused by it
        except OSError:
            pass
        return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--serial', default=os.environ.get('TOS_SERIAL'), help='the phone (default $TOS_SERIAL)')
    p.add_argument('--out', type=Path, required=True, help='folder for the pulled pieces and rec.log')
    p.add_argument('--first', type=int, default=None, help='number of the first piece (default: the highest number in --out plus 1, else 1)')
    p.add_argument('--prefix', default='g')
    p.add_argument('--size', default=DEFAULT_SIZE)
    p.add_argument('--bit-rate', type=int, default=DEFAULT_BIT_RATE)
    p.add_argument('--piece-s', type=int, default=DEFAULT_PIECE_S)
    p.add_argument('--overlap-s', type=int, default=DEFAULT_OVERLAP_S)
    p.add_argument('--max-pieces', type=int, default=DEFAULT_MAX_PIECES)
    p.add_argument('--min-free-mb', type=int, default=DEFAULT_MIN_FREE_MB)
    p.add_argument('--remote-dir', default='/sdcard')
    p.add_argument('--stop-file', type=Path)
    p.add_argument('--dry', action='store_true', help='print the settings and the worst case of a piece, touch nothing')
    a = p.parse_args(argv)
    if not a.serial:
        p.error('--serial or $TOS_SERIAL: pin the phone')
    if not re.fullmatch(r'g|[a-z][a-z0-9_-]{0,11}', a.prefix):
        p.error('--prefix: letters, digits, dash, underscore')
    try:
        rec = Recorder(Phone(a.serial), a.out, first=a.first if a.first is not None else next_number(a.out, a.prefix), prefix=a.prefix, size=a.size, bit_rate=a.bit_rate, piece_s=a.piece_s, overlap_s=a.overlap_s,
                       max_pieces=a.max_pieces, min_free_mb=a.min_free_mb, remote_dir=a.remote_dir, stop_file=a.stop_file)
    except ValueError as error:
        p.error(str(error))
    if a.dry:
        print(f'size {a.size}, {a.bit_rate // 1000} kbit/s, pieces of {a.piece_s} s (at most {worst_case_bytes(a.bit_rate, a.piece_s) // 1048576} MB each), '
              f'at most {a.max_pieces} on the phone, stop under {a.min_free_mb} MB free (plus the worst case of one piece); pieces: {rec.name(rec.n)} ...; stop file {rec.stop_file}')
        return 0
    return rec.run()


if __name__ == '__main__':
    sys.exit(main())
