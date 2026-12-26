"""Status: COMPLETE
Purpose: on the second machine (macrun.sh hold, issue #147): the WAITING jobs of some orders start before the waiting jobs of the others.
Usage (macrun.sh does it): python hold.py NAME[,NAME...] MINUTES
The queue files (sup.py) of the other waiting jobs go to the folder `.held`, and they come back by themselves: when no job of these orders waits any more, after MINUTES, at SIGTERM, and when the
file `.held/release` exists (macrun.sh release). It ends no job and starts none: a job without its queue file only waits. A job in front of all (`!`, macrun.sh first) is never held.
Tests: test_macrun.py."""
import os
import re
import shutil
import signal
import subprocess
import sys
import time

base = os.path.dirname(os.path.abspath(__file__))
line, held = os.path.join(base, '.queue'), os.path.join(base, '.held')
EVERY = float(os.environ.get('MACRUN_HOLD_EVERY') or 10)   # seconds between two looks (the tests are faster)


def say(*words):
    print(time.strftime('%H:%M:%S'), *words, flush=True)


def order_of(name):
    """The order of a queue file, from the command line of the sup.py that waits; '' when there is none."""
    if not re.search(r'-\d+$', name):
        return ''
    text = subprocess.run(['ps', '-o', 'command=', '-p', name.rsplit('-', 1)[1]], capture_output=True, text=True).stdout
    found = re.search(r'([^/\s]+)\.data/job-', text)
    return found[1] if found else ''


def give_back():
    names = [name for name in os.listdir(held) if name != 'release']
    for name in names:
        shutil.move(os.path.join(held, name), os.path.join(line, name))
    if os.path.exists(os.path.join(held, 'release')):
        os.unlink(os.path.join(held, 'release'))
    say('gave back', len(names))


def main(first, minutes):
    for folder in (line, held):
        os.makedirs(folder, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())   # through `finally`
    signal.signal(signal.SIGHUP, signal.SIG_IGN)

    def wanted(order):
        return any(name in order for name in first)

    kept = {}
    try:
        for name in sorted(os.listdir(line)):
            order = order_of(name)
            if order and not wanted(order) and not name.startswith('!'):
                shutil.move(os.path.join(line, name), os.path.join(held, name))
                kept[order] = kept.get(order, 0) + 1
        say('held', kept)
        began = time.time()
        while time.time() - began < minutes * 60 and not os.path.exists(os.path.join(held, 'release')):
            time.sleep(EVERY)
            if not any(wanted(order_of(name)) for name in os.listdir(line)):
                break
    finally:
        give_back()


if __name__ == '__main__':
    main([name for name in sys.argv[1].split(',') if name], float(sys.argv[2]))
