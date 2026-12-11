"""The ONE place that decides which `adb` the phone tools start (work order 69).

Normal session: `['adb']`, nothing else changes. With the environment variable TOS_FAKE_SESSION set (not empty, not 0) every tool starts
the stand-in launcher `fake_adb.py` instead (an interactive fake phone that replays a recorded battle, see `fake_session.py --help`).
The real adb is never started in that mode: a real serial in TOS_SERIAL is ignored (one line says so) and the fake serial is used.
The review store and the labelled data are protected by the eval marker of work order 66 (TOS_EVAL_SANDBOX), set here.

Tools use `command()` (the pinned `adb -s SERIAL` prefix; `drag.adb_command()` calls it) or `program()` (the bare program, for `devices`
and `-d`). No tool may write the literal `adb` itself: `test_fake_session.test_no_tool_starts_a_literal_adb` scans for it.
"""
import atexit
import os
from pathlib import Path
import subprocess
import sys

FAKE_ENV = 'TOS_FAKE_SESSION'
STATE_ENV = 'TOS_FAKE_STATE'
CMD_ENV = 'TOS_FAKE_CMD'            # the tool run that owns a call (set by the tools themselves; a raw `adb` typed by the operator has none)
FAKE_SERIAL = 'FAKE0001'
LAUNCHER = Path(__file__).resolve().parent / 'fake_adb.py'
SANDBOX_ENV = 'TOS_EVAL_SANDBOX'

_said = False
_noted = False
register_exit = atexit.register   # tests replace it: no `nothing above happened` line at the end of the test process


def active():
    """True when the fake phone is on."""
    return os.environ.get(FAKE_ENV, '').strip() not in ('', '0')


def python():
    """The interpreter that runs the launcher: the one that the session was started with (it has OpenCV), else this one."""
    return os.environ.get('TOS_FAKE_PYTHON') or sys.executable


def program():
    """The adb program as an argv prefix. Fake mode: the launcher; never the real adb."""
    if active():
        os.environ.setdefault(SANDBOX_ENV, '1')   # the eval marker of work order 66: the review store and the labelled data stay untouched
        return [python(), str(LAUNCHER)]
    return ['adb']


def serial_in_use(env_serial):
    """The serial that a tool should read for decisions (the touch profile): the fake one in fake mode, else the given one."""
    return FAKE_SERIAL if active() else env_serial


def say_ignored(serial):
    """Fake mode only: one line when a real serial was given."""
    global _said
    if serial and serial != FAKE_SERIAL and not _said:
        _said = True
        print(f'FAKE SESSION: TOS_SERIAL={serial} is ignored; the fake phone {FAKE_SERIAL} is used. No real device can be reached.', file=sys.stderr)


def command(serial=None):
    """`adb -s SERIAL` as an argv prefix (the serial is last: tools read `adb[-1]`). Fake mode: the launcher and the fake serial."""
    if active():
        say_ignored(serial if serial is not None else os.environ.get('TOS_SERIAL'))
        note_tool()   # every tool that builds its adb prefix says FAKE PHONE (first and last line) and is counted as one command
        return program() + ['-s', FAKE_SERIAL]
    return ['adb', '-s', serial]


def note_tool(name=None):
    """Fake mode only: tell the fake phone that a tool run starts (the score counts commands). A child of a tool does not count again."""
    global _noted
    if not active() or _noted or os.environ.get(CMD_ENV):
        return
    _noted = True
    name = name or Path(sys.argv[0]).name or 'python'
    os.environ[CMD_ENV] = name   # children (the launcher, helper tools) inherit it
    session = os.environ.get(FAKE_ENV, '').strip()
    # Review 69 M1: every command says it in its first and its last line (stderr), so that a recorded picture is never read as live.
    print(f'FAKE PHONE: recorded battle {session}, not a real phone. A drag shows the recorded result whatever route is sent.', file=sys.stderr, flush=True)
    register_exit(lambda: print(f'FAKE PHONE: nothing above happened on a real device ({session}).', file=sys.stderr, flush=True))
    try:
        subprocess.run(program() + ['fake-note', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def mark(name):
    """Fake mode only: `drag-begin` before the capture inside a drag, `drag-end` when the drag (and its observation) is over. The fake
    phone has no other way to tell a gate capture and the capture of the observation from a planning capture. A no-op in a real session."""
    if not active():
        return
    try:
        subprocess.run(program() + ['-s', FAKE_SERIAL, 'fake-mark', name], stdout=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


GUARD = Path(__file__).resolve().parent / 'fake_guard.js'


def node_options(current=''):
    """NODE_OPTIONS with the preload that stops a node tool (phone/autospin.js) from starting an adb in a fake session."""
    if 'fake_guard.js' in (current or ''):
        return current
    return f'--require "{GUARD.as_posix()}" {current or ""}'.strip()


if active():   # importing the seam in fake mode is enough to switch the protection of the review store and the labelled data on
    os.environ.setdefault(SANDBOX_ENV, '1')
    os.environ['NODE_OPTIONS'] = node_options(os.environ.get('NODE_OPTIONS', ''))
    os.environ['ANDROID_SERIAL'] = FAKE_SERIAL   # a real adb that is started by mistake finds no such device
