"""Status: COMPLETE
Purpose: runs ONE command of a builder on the second machine (macrun.sh run, issue #147). It waits for its turn and for a free slot, runs the command in a process group of its own at the
lowest priority, and looks at it 10 times a second. It ends that group, and only that one, by its ID.
Usage (macrun.sh does it): python sup.py JOB-FOLDER MINUTES COMMAND
The guard: more TCP connections on the machine than the bound of this job (1,200 to 1,600, another one for each job, so that not all of them stop at one moment): the command stands still
(SIGSTOP) until there are fewer than 800, because closed connections go away by themselves after 30 s. It ends the command when there are more than 2,000 after 60 s of standing still, when the
number cannot be read, after MINUTES (the time of standing still does not count), and when the file `stop` is in the job folder.
While the sign "the owner plays" is there (remote-android.js --owner-plays on: he wants the machine alone), no command starts and each one stands still.
Files of the machine, in the folder of all orders: `.queue` (one file for each waiting job: who comes first starts first), `.slots` (one file for each running job, with the ID of its sup.py),
`.first` (macrun.sh first: the orders in front). In the job folder: `log`, and `exit` with the exit code of the command (137: the guard ended it, 143: stopped before its start).
MACRUN_TEST (test_macrun.py only): JSON with other numbers and another program for the connections."""
import json
import os
import signal
import subprocess
import sys
import time

job, limit, command = sys.argv[1], float(sys.argv[2]) * 60, sys.argv[3]
base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
order = os.path.basename(os.path.dirname(os.path.abspath(job)))
usual = {'slots': 8, 'most': 2000, 'soft': 1200 + os.getpid() % 5 * 100, 'low': 800, 'still': 60, 'rest': 5, 'connections': '/usr/sbin/sysctl'}
N = {**usual, **json.loads(os.environ.get('MACRUN_TEST') or '{}')}
slots, line, stop = os.path.join(base, '.slots'), os.path.join(base, '.queue'), os.path.join(job, 'stop')
SIGN = os.path.expanduser('~/.autospinner-android/owner-plays')


def say(text):
    print(f'[macrun {time.strftime("%H:%M:%S")}] {text}', flush=True)


def alive(pid):
    try:
        os.kill(pid, 0)   # signal 0 only asks
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def remove(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def end(code):
    with open(os.path.join(job, 'exit'), 'w') as f:
        f.write(str(code))


def connections():
    """All TCP connections of the machine, with the closed ones that still hold a port; -1: no answer."""
    try:
        return int(subprocess.run([N['connections'], '-n', 'net.inet.tcp.pcbcount'], capture_output=True, text=True).stdout)
    except (OSError, ValueError):
        return -1


def rank():
    """'!' in front of all, with 3 more slots; 0 in front of the others; 1 the usual place (macrun.sh first)."""
    try:
        with open(os.path.join(base, '.first')) as f:
            names = f.read().split()
    except FileNotFoundError:
        names = []
    if any(name[1:] in order for name in names if name.startswith('!') and name[1:]):
        return '!'
    return 0 if any(name in order for name in names if not name.startswith('!')) else 1


def my_turn(mine):
    """Is this job the first of the living ones in the queue? The file of a job whose sup.py has ended goes."""
    for name in sorted(os.listdir(line)):
        try:
            waits = alive(int(name.rsplit('-', 1)[1]))
        except (ValueError, IndexError):
            waits = False
        if waits:
            return name == mine
        remove(os.path.join(line, name))
    return False   # `hold.py` has our file


def free_slot(count):
    for n in range(count):
        path = os.path.join(slots, str(n))
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return path
        except FileExistsError:
            try:
                with open(path) as f:
                    owner = int(f.read() or 0)
                if owner and not alive(owner):
                    os.unlink(path)   # taken at the next look
            except (ValueError, FileNotFoundError):
                pass
    return None


def wait_for_slot():
    place = rank()
    mine = f'{place}-{time.time():.3f}-{os.getpid()}'
    count = N['slots'] + (3 if place == '!' else 0)
    with open(os.path.join(line, mine), 'w'):
        pass
    told = False
    try:
        while not os.path.exists(stop):
            slot = free_slot(count) if my_turn(mine) and not os.path.exists(SIGN) else None
            if slot:
                return slot
            if not told:
                say(f'waits for its turn: {count} commands run at a time')
                told = True
            time.sleep(1)
        return None
    finally:
        remove(os.path.join(line, mine))


def run():
    """The exit code of the command, or 137 when the guard ended it."""
    say('starts')
    began = time.time()
    child = subprocess.Popen(['/bin/bash', '-c', command], start_new_session=True, stdin=subprocess.DEVNULL, preexec_fn=lambda: os.nice(20))
    paused = None
    while child.poll() is None:
        now, count, alone = time.time(), connections(), os.path.exists(SIGN)
        if paused is None and (alone or count > N['soft']):
            os.killpg(child.pid, signal.SIGSTOP)
            paused = now
            say('PAUSED: the owner wants this machine alone' if alone else f'PAUSED: {count} TCP connections, the bound of this job is {N["soft"]}')
        elif paused is not None and not alone and 0 <= count < N['low'] and now - paused > N['rest']:
            os.killpg(child.pid, signal.SIGCONT)
            began += now - paused
            say(f'goes on after {now - paused:.0f} s: {count} connections')
            paused = None
            time.sleep(2)
        why = ('the number of TCP connections cannot be read' if count < 0
               else f'{count} TCP connections, the bound is {N["most"]}' if count > N['most'] and paused is not None and now - paused > N['still']
               else 'its time limit' if paused is None and now - began > limit
               else 'the stop file' if os.path.exists(stop) else None)
        if why:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            say(f'ENDED BY THE GUARD: {why}')
            return 137
        time.sleep(0.1)
    say(f'exit {child.returncode} after {time.time() - began:.0f} s')
    return child.returncode


def main():
    for folder in (slots, line):
        os.makedirs(folder, exist_ok=True)
    slot = wait_for_slot()
    if slot is None:
        say('stopped before the start')
        end(143)
        return
    code = 1
    try:
        code = run()
    finally:
        remove(slot)
        end(code)


if __name__ == '__main__':
    main()
