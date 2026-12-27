"""Work orders 120 and 122: node processes that are ready before they are needed, for the `node phone/autospin.js ...` calls of the tools.

`Pool.run` answers such a call of subprocess.run: the same arguments, stdin bytes and output; autospin.js runs unchanged (warm_node.js).
  search   (`--spin-frame`) a process that has already loaded the solver files does this ONE job and ends; the next one is started at once.
  reading  (`--inspect-cells`) one process does all readings (the picture code stays hot). If it fails in any way, or is not there, the job
           runs in a new process, as the tools do it.
A reading of the SAME bytes with the SAME arguments comes from the last few results: the reader is a function of its input (no clock, no
device, no state), and the tools read one frame up to three times for one plan. A search never comes from memory.
"""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import contextlib
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
from threading import Lock, Thread, Timer
import time

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / 'phone' / 'autospin.js'
WARM = HERE / 'warm_node.js'
REAL_POPEN = subprocess.Popen    # the service replaces subprocess.run; this module keeps the real start
MEMORY = 6                       # readings kept
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def is_autospin(cmd):
    return isinstance(cmd, (list, tuple)) and len(cmd) > 1 and str(cmd[0]) == 'node' and Path(str(cmd[1])).resolve() == SCRIPT


def _job(cmd, args, data):
    head = json.dumps(dict(script=str(cmd[1]), args=args)).encode()
    return struct.pack('>II', len(head), len(data)) + head + bytes(data)


class Pool:
    def __init__(self, warm=True):
        self.warm, self.closed, self.lock = warm, False, Lock()
        self.reader = self.solver = None
        self.memory = OrderedDict()
        self.calls = []          # (kind, start, end, how) of the calls since take_calls(): the time table
        self.beside = None       # a function that runs in the thread of the caller while a search runs in its process (seam.py: the readings of the gate check)
        self.last_search = None  # the arguments of the last search: the rules that the solver really got
        self.searches = []       # (arguments, output) of the searches since take_calls(): a wave under the green grid climbs (spin_one.first_batch_search), and the plan is not always of the last one
        if warm:
            self._ready()

    @staticmethod
    def _start(*mode):
        return REAL_POPEN(['node', str(WARM), *mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL if mode else subprocess.STDOUT, creationflags=NO_WINDOW)

    def _ready(self):
        with self.lock:
            if self.closed:
                return
            if self.reader is None or self.reader.poll() is not None:
                if self.reader is not None:
                    self.reader.stdout.close()
                    with contextlib.suppress(OSError):
                        self.reader.stdin.close()
                self.reader = self._start('reader')
            if self.solver is None:
                self.solver = self._start()

    def run(self, cmd, input=b'', stdout=None, timeout=None, check=False, **_):
        """subprocess.run of an autospin.js command (stderr goes into stdout, as every caller in the tools asks)."""
        args, started, ended = [str(a) for a in cmd[2:]], time.perf_counter(), None
        reading = '--inspect-cells' in args
        key = (tuple(args), sha256(input).digest()) if reading else None
        found, how = self.memory.get(key) if reading else None, 'memory'
        if found is None:
            if not reading:
                self.last_search = args
            data = _job(cmd, args, input)
            found = self._read(data, timeout) if reading and self.warm else None
            how = 'warm' if found or self.warm else 'cold'
            try:
                if found is None and not reading and self.beside is not None:
                    found, ended = self._with_beside(cmd, data, timeout)
                found = found or self._once(cmd, data, timeout, take=not reading)
            except subprocess.TimeoutExpired:   # its time counts too (work order 166: the last search of a climb is ended by the time)
                self.calls.append(('read' if reading else 'solve', started, time.perf_counter(), how))
                raise
            if reading:
                self.memory[key] = found
                while len(self.memory) > MEMORY:
                    self.memory.popitem(last=False)
        self.calls.append(('read' if reading else 'solve', started, ended or time.perf_counter(), how))   # the end of the search itself, also when `beside` took longer
        code, out = found
        if not reading:
            self.searches.append((args, bytes(out)))
        if check and code:
            raise subprocess.CalledProcessError(code, cmd, out)
        if stdout not in (None, subprocess.PIPE):
            stdout.write(out)
            stdout.flush()
            out = None
        return subprocess.CompletedProcess(cmd, code, out)

    def _with_beside(self, cmd, data, timeout):
        """(result, end) of a search in a thread that only waits for its process; `beside` runs in this thread, so the tools never run in two threads."""
        def search():
            return self._once(cmd, data, timeout, take=True), time.perf_counter()
        with ThreadPoolExecutor(max_workers=1) as waiting:
            found = waiting.submit(search)
            self.beside()
            return found.result()

    def _read(self, data, timeout):
        """(0, output) of the hot reader, or None: the caller then starts a new process for the job."""
        proc = self.reader
        if proc is None or proc.poll() is not None:
            Thread(target=self._ready, daemon=True).start()
            return None
        guard = Timer(timeout or 30, proc.kill)   # only this process, which this pool started; its pipe then ends and the read below returns
        guard.start()
        try:
            proc.stdin.write(data)
            proc.stdin.flush()
            head = proc.stdout.read(4)
            size = struct.unpack('>I', head)[0] if len(head) == 4 else -1
            out = proc.stdout.read(size) if size >= 0 else b''
            if len(out) == size:
                return 0, out
        except (OSError, ValueError):
            pass
        finally:
            guard.cancel()
        Thread(target=self._ready, daemon=True).start()
        return None

    def _once(self, cmd, data, timeout, take):
        proc = None
        if take and self.warm:
            with self.lock:
                proc, self.solver = self.solver, None
        if proc is None or proc.poll() is not None:
            proc = self._start()
        try:
            out, _ = proc.communicate(data, timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()          # only this process, which this pool started
            proc.communicate()
            raise subprocess.TimeoutExpired(cmd, timeout) from None
        finally:
            if take and self.warm:
                Thread(target=self._ready, daemon=True).start()   # after the search: the start does not take a core from it
        return proc.returncode, out

    def take_calls(self):
        calls, self.calls, self.searches = self.calls, [], []
        return calls

    def played(self, log):
        """The arguments of the search with whose output LOG ends, the bytes of the log of a plan (work order 166, review 164 L4); the last search when none is. (Issue #152, REL2-L2: the log of a plan with runes that
        the owner set has a line in front of it, OWNER_CELLS.)"""
        return next((args for args, out in reversed(self.searches) if out and log.endswith(out)), self.last_search)

    def close(self):
        """The waiting processes get the end of their input and leave by themselves."""
        with self.lock:
            self.closed, waiting = True, [p for p in (self.reader, self.solver) if p]
            self.reader = self.solver = None
        for proc in waiting:
            try:
                proc.communicate(b'', timeout=10)
            except (subprocess.TimeoutExpired, OSError, ValueError):
                proc.kill()
                proc.wait()
