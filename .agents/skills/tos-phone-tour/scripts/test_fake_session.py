"""Work order 69: the fake phone that lives across processes (fake_adb.py, adb_seam.py, fake_session.py). Synthetic frames (constant
colours), a synthetic session; no phone, no real adb. One test reads the recorded session arena-1209 when it is there."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import adb_seam
import drag
import fake_adb
import fake_session

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PY = sys.executable
SERIAL = fake_adb.SERIAL
RAW_COMMAND = drag.RAW_COMMAND
MAATOUCH = drag.MAATOUCH


# Work order 109 (issue #72, reviews 102 and 106): step.sh, snap.sh and enter.sh wrap every call of the fake phone in `timeout 15` (and 50, 60). Under a heavy load of the
# machine (below-normal priority, 24 times slower) such a limit runs out and the test failed with "step.sh logged no tap". The rig puts this `timeout` first on the PATH of the
# scripts: it multiplies the duration by TOS_TEST_TIMEOUT_SCALE (default 8) and calls the real timeout. The scripts themselves are not changed: on a phone the limits stay.
TIMEOUT_SCALE = 8
LIMIT_SCALE = 4   # work order 109: the limits of the subprocess calls of the tests (60 s, 120 s) are 4 times longer: a hang still ends, a starved process under load does not
TIMEOUT_SHIM = b'''#!/bin/sh
# test shim (work order 109): timeout DURATION COMMAND... with the duration times TOS_TEST_TIMEOUT_SCALE
d=$1
shift
case "$d" in
  ''|*[!0-9]*) ;;
  *) d=$((d * ${TOS_TEST_TIMEOUT_SCALE:-8})) ;;
esac
if [ -n "$TOS_TEST_TIMEOUT_DRY" ]; then echo "timeout $d $*"; exit 0; fi
for real in /usr/bin/timeout "$TOS_TEST_TIMEOUT_REAL"; do
  if [ -x "$real" ]; then exec "$real" "$d" "$@"; fi
done
exec "$@"
'''
STAND_IN = ROOT / 'docs' / 'shared-harness' / 'posix-bin' / 'timeout'   # work order 135: macOS has no `timeout`


def finished(done, limit=15 * TIMEOUT_SCALE):
    """The result of a shell tool. Exit 124 is `timeout` ending a call of the fake phone after its inner limit (15 s in step.sh and snap.sh): under load that is a
    time limit that ran out, not a wrong result. It is raised as TimeoutExpired, so that run-tests.js reads it as a time limit inside the test (SLOW, run again alone)
    and not as FAIL. The exit code is always part of the message of the checks that follow (work order 109). The limit in the text is the scaled inner limit of the shim (15 s x 8;
    the tools also use 50 s and 60 s: the number names the shortest one)."""
    if done.returncode == 124:
        raise subprocess.TimeoutExpired(done.args, limit, output=done.stdout, stderr=done.stderr)
    return done


def cell_xy(c, r):
    return drag.BOARD_LEFT + c * drag.CELL + drag.CELL // 2, drag.BOARD_TOP + r * drag.CELL + drag.CELL // 2


def board_rows():
    """A 5x6 board without any triple, from three colours in a pattern."""
    names = ['Water', 'Fire', 'Wood']
    return [[names[(c + 2 * r + (c // 3)) % 3] for c in range(6)] for r in range(5)]


class Rig:
    """A temporary state folder with a synthetic session: scenes A and B (constant-colour raw frames), one recorded tap scene."""
    def __init__(self, test, post_mode_b='stable', options_a=(), options_b=(), rows=None):
        self.dir = Path(tempfile.mkdtemp(prefix='fake-session-test-'))
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.state = self.dir / 'state'
        self.state.mkdir()
        (self.state / 'bin').mkdir()
        frames = self.dir / 'frames'
        frames.mkdir()
        import cv2
        import numpy as np

        def raw(name, value):
            path = frames / f'{name}.raw'
            data = bytearray([value]) * fake_adb.RAW_BYTES
            at = (700 * fake_adb.RAW_W + 5) * 3
            data[at:at + 3] = bytes(3)   # one odd pixel in the board: the guard refuses a uniform board
            path.write_bytes(bytes(data))
            return str(path)

        def png(name, colour):
            path = frames / f'{name}.png'
            cv2.imwrite(str(path), np.full((2340, 1080, 3), colour, np.uint8))
            return str(path)
        plan_log = None
        if rows:
            plan_log = frames / 'a.log'
            plan_log.write_text('\n'.join(f'[TOS] BOARD_ROW{i}={",".join(row)}' for i, row in enumerate(rows)) + '\n[TOS] SOLVE ms=1 first=1\n', encoding='utf-8')
        scenes = [dict(name='A', kind='spin', wave=1, pre=raw('a-pre', 100), gate=raw('a-gate', 100), post=raw('a-post', 200), post_mode='stable',
                       live_exit=0, options=list(options_a), plan_log=str(plan_log) if plan_log else None, followup=None),
                  dict(name='B', kind='spin', wave=2, pre=raw('b-pre', 50), gate=raw('b-gate', 50), post=raw('b-post', 150), post_mode=post_mode_b,
                       live_exit=3 if post_mode_b == 'ends' else 0, options=list(options_b), plan_log=str(plan_log) if plan_log else None, followup=None)]
        self.taps = [dict(name='9', label='dismiss', x=540, y=1500, before=png('t-before', 30), after=png('t-after', 60), order=5)]
        session = dict(version=1, session='synthetic', battle=1, folder=str(frames), created=time.time(), scenes=scenes, taps=self.taps,
                       tail_view=self.taps[0]['before'], note=fake_adb.NOTE, data_env={})
        fake_adb.write_json(self.state / 'session.json', session)
        fake_adb.write_json(self.state / 'state.json', dict(step=0, phase='pre', tap=0, post_n=0, post_t=0, noted=False, scene='A'))
        self.env = dict(os.environ, TOS_FAKE_SESSION='synthetic', TOS_FAKE_STATE=str(self.state), TOS_FAKE_PYTHON=PY, TOS_SERIAL=SERIAL,
                        TOS_FAKE_BLOCK_S='0.3', TOS_EVAL_SANDBOX='1', PYTHONDONTWRITEBYTECODE='1')
        self.env.pop('TOS_FAKE_CMD', None)
        shim = self.dir / 'shim'
        shim.mkdir()
        (shim / 'timeout').write_bytes(TIMEOUT_SHIM)
        (shim / 'timeout').chmod(0o755)
        self.env['TOS_TEST_TIMEOUT_REAL'] = str(STAND_IN)
        self.env['PATH'] = f'{shim}{os.pathsep}{self.env.get("PATH", "")}'   # first: the scripts find this timeout before any other
        self.tool = None   # the tool run that owns the calls (TOS_FAKE_CMD); None = a raw adb typed by the operator

    def adb(self, *args, cmd=None, input=None, timeout=60 * LIMIT_SCALE):
        env = dict(self.env)
        if cmd or self.tool:
            env['TOS_FAKE_CMD'] = cmd or self.tool
        return subprocess.run([PY, str(HERE / 'fake_adb.py'), '-s', SERIAL, *args], capture_output=True, env=env, input=input, timeout=timeout)

    def raw(self, **kw):
        return self.adb('exec-out', RAW_COMMAND, **kw)

    def first_byte(self, **kw):
        done = self.raw(**kw)
        self.assertion(done.returncode == 0 and len(done.stdout) == fake_adb.RAW_BYTES, done.stderr)
        return done.stdout[0]

    @staticmethod
    def assertion(ok, message=b''):
        if not ok:
            raise AssertionError(message.decode('utf-8', 'replace') if isinstance(message, bytes) else message)

    @contextlib.contextmanager
    def as_tool(self, name):
        self.tool = name
        try:
            yield
        finally:
            self.tool = None

    def stream(self, lines):
        """One touch stream process: the header, then the lines, then EOF."""
        env = dict(self.env, **({'TOS_FAKE_CMD': self.tool} if self.tool else {}))
        proc = subprocess.Popen([PY, str(HERE / 'fake_adb.py'), '-s', SERIAL, 'shell', MAATOUCH], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=env)
        out, err = proc.communicate(''.join(f'{line}\n' for line in lines).encode(), timeout=60 * LIMIT_SCALE)
        return proc.returncode, out, err

    def drag_route(self, cells):
        x, y = cell_xy(*cells[0])
        lines = [f'd 0 {x} {y} 100', 'c']
        for cell in cells[1:]:
            x, y = cell_xy(*cell)
            lines += [f'm 0 {x} {y} 100', 'c']
        return self.stream(lines + ['u 0', 'c'])

    def play_drag(self, cells):
        """A whole drag as the tools do it: begin mark, gate capture, touch stream, post captures, end mark. Returns the gate and post byte."""
        self.adb('fake-mark', 'drag-begin')
        gate = self.first_byte()
        code, out, err = self.drag_route(cells)
        self.assertion(code == 0 and out.startswith(b'^ ') and b'$ ' in out, err)
        post = self.first_byte()
        self.adb('fake-mark', 'drag-end')
        return gate, post

    def state_json(self):
        return json.loads((self.state / 'state.json').read_text(encoding='utf-8'))

    def log(self):
        return fake_session.jsonl(self.state / 'adb.jsonl'), fake_session.jsonl(self.state / 'touch.jsonl')


class Processes(unittest.TestCase):
    def test_two_commands_in_separate_processes_see_one_state(self):
        rig = Rig(self)
        self.assertEqual(rig.first_byte(), 100)                      # process 1: the planning frame of scene A
        self.assertEqual(rig.adb('fake-mark', 'drag-begin').returncode, 0)   # process 2 moves the phone into the drag
        self.assertEqual(rig.state_json()['phase'], 'gate')
        self.assertEqual(rig.first_byte(), 100)                      # process 3 gets the gate frame of the same scene
        done = rig.adb('shell', 'dumpsys power')
        self.assertIn(b'mWakefulness=Awake', done.stdout)
        events, _ = rig.log()
        self.assertEqual([e['phase'] for e in events if e['kind'].startswith('capture')], ['pre', 'gate'])
        self.assertEqual(len({e['pid'] for e in events}), len(events))   # one process per call
        self.assertFalse((rig.state / 'lock').exists())                  # the lock is released after every call

    def test_the_first_call_says_that_the_recording_cannot_show_another_outcome(self):
        rig = Rig(self)
        first = rig.adb('shell', 'dumpsys power')
        second = rig.adb('shell', 'dumpsys power')
        self.assertIn(b'WHATEVER route', first.stderr)
        self.assertIn(b'cannot show another outcome', first.stderr)
        self.assertNotIn(b'WHATEVER route', second.stderr)
        self.assertIn(b'FAKE PHONE: recorded battle synthetic, not a real phone.', second.stderr)   # review 69 M1: a raw adb says it on EVERY call
        self.assertIn('CANNOT SHOW ANOTHER OUTCOME', fake_session.helptext.text('fake_session'))

    def test_the_lock_is_exclusive_and_an_old_lock_is_broken(self):
        rig = Rig(self)
        lock = rig.state / 'lock'
        with fake_adb.Lock(lock):
            with self.assertRaises(fake_adb.Refusal):
                fake_adb.Lock(lock, timeout=0.2).__enter__()
        self.assertFalse(lock.exists())
        lock.write_text('1')
        old = time.time() - 100
        os.utime(lock, (old, old))                                    # a lock that a dead process left behind
        self.assertEqual(rig.adb('shell', 'dumpsys power').returncode, 0)

    def test_unknown_commands_and_the_png_observer_are_refused_and_logged(self):
        rig = Rig(self)
        for args in (('connect', '1.2.3.4:5555'), ('shell', 'am start x'), ('exec-out', 'screencap'), ('exec-out', 'set -e; mktemp -d; screenrecord raw-frames')):
            done = rig.adb(*args)
            self.assertEqual(done.returncode, 1, args)
            self.assertIn(b'FAKE PHONE', done.stderr)
        events, _ = rig.log()
        self.assertEqual([e['result'] for e in events], ['refused'] * 4)

    def test_screenrecord_leaves_a_small_file_and_pull_returns_it(self):
        rig = Rig(self)
        self.assertEqual(rig.adb('shell', 'screenrecord --time-limit 5 /sdcard/x.mp4').returncode, 0)
        out = rig.dir / 'x.mp4'
        done = rig.adb('pull', '/sdcard/x.mp4', str(out))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(0 < out.stat().st_size < 200)
        self.assertEqual(rig.adb('pull', '/sdcard/none.mp4', str(out)).returncode, 1)

    def test_png_and_raw_forms_of_a_recorded_frame(self):
        rig = Rig(self)
        png = rig.adb('exec-out', 'screencap', '-p').stdout
        self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))
        import struct
        self.assertEqual(png[16:24], struct.pack('>II', 1080, 2340))
        self.assertTrue(drag.complete_png(png))
        # after the last scene the PNG of a recorded PNG frame is served as it is, and the raw form is its reduction
        rig2 = Rig(self)
        state = rig2.state_json()
        state.update(step=2, phase='pre', tap=0)
        fake_adb.write_json(rig2.state / 'state.json', state)
        self.assertEqual(rig2.adb('exec-out', 'screencap', '-p').stdout, Path(rig2.taps[0]['before']).read_bytes())
        self.assertEqual(rig2.first_byte(), 30)


class Drags(unittest.TestCase):
    def test_a_drag_moves_to_the_post_frame_and_then_to_the_next_planning_frame(self):
        rig = Rig(self)
        self.assertEqual(rig.first_byte(), 100)
        gate, post = rig.play_drag([(0, 0), (1, 0), (1, 1)])
        self.assertEqual((gate, post), (100, 200))
        self.assertEqual(rig.state_json()['step'], 1)
        self.assertEqual(rig.first_byte(), 50)                         # scene B planning frame, whatever route was sent
        _, touches = rig.log()
        self.assertEqual([t['kind'] for t in touches], ['d', 'm', 'm', 'u'])
        self.assertEqual({t['scene'] for t in touches if t['kind'] != 'u'}, {'A'})

    def test_a_png_capture_ends_the_post_release_window_of_a_drag_that_had_no_end_mark(self):
        rig = Rig(self)
        rig.adb('fake-mark', 'drag-begin')
        rig.drag_route([(0, 0), (1, 0)])
        self.assertEqual(rig.first_byte(), 200)                        # still the post frame
        png = rig.adb('exec-out', 'screencap', '-p')
        self.assertEqual(png.returncode, 0)
        self.assertEqual(rig.state_json()['step'], 1)

    def test_a_drag_refused_before_touch_down_keeps_the_scene(self):
        rig = Rig(self)
        rig.adb('fake-mark', 'drag-begin')
        self.assertEqual(rig.state_json()['phase'], 'gate')
        rig.adb('fake-mark', 'drag-end')
        self.assertEqual((rig.state_json()['step'], rig.state_json()['phase']), (0, 'pre'))

    def test_a_recorded_exit_3_window_never_settles(self):
        rig = Rig(self, post_mode_b='ends')
        rig.play_drag([(0, 0), (1, 0)])
        rig.adb('fake-mark', 'drag-begin')
        rig.first_byte()
        rig.drag_route([(0, 0), (1, 0)])
        self.assertEqual(rig.first_byte(), 150)                        # the first post sample is answered
        late = rig.raw()                                               # the next one hangs like the live window (here 0.3 s)
        self.assertEqual(late.returncode, 1)
        self.assertIn(b'never answered', late.stderr)

    def test_the_device_side_pacer_loop_and_its_self_test(self):
        rig = Rig(self)
        rig.adb('fake-mark', 'drag-begin')
        x, y = cell_xy(0, 0)
        proc = subprocess.run([PY, str(HERE / 'fake_adb.py'), '-s', SERIAL, 'shell', drag.PACER], input=f'd 0 {x} {y} 100\nc\ns0.01\nm 0 {x} {y} 100\nc\n'.encode(),
                              capture_output=True, env=rig.env, timeout=60 * LIMIT_SCALE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([t['kind'] for t in rig.log()[1]], ['d', 'm', 'u'])   # the phone's loop released the contact when its input ended
        sink = subprocess.run([PY, str(HERE / 'fake_adb.py'), '-s', SERIAL, 'shell', drag.PACER_LOOP + ' | ' + drag.PACER_SINK],
                              input=b's0.02\nm 0 0 0 100\ns0.02\nm 0 0 0 100\n', capture_output=True, env=rig.env, timeout=60 * LIMIT_SCALE)
        lines = sink.stdout.decode().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(len(lines[0].split()), 6)                     # the line and the phone's clock

    def test_real_drag_code_plays_a_move_through_the_fake_phone(self):
        """drag.send_once itself (guards, stream, gate capture, observation) against the launcher in separate processes."""
        rig = Rig(self)
        rig.adb('shell', 'dumpsys power')   # the first call prints the note on stderr: not inside this test
        env = dict(TOS_FAKE_SESSION='synthetic', TOS_FAKE_STATE=str(rig.state), TOS_FAKE_PYTHON=PY, TOS_SERIAL='REAL-SERIAL-9',
                   TOS_DRAG_OBSERVER='raw', TOS_EVAL_SANDBOX='1')
        err = io.StringIO()
        # A process start takes what the machine gives it: the guards of drag.py that count seconds (capture age, header) are not under test.
        with patch.dict(os.environ, env), patch.object(adb_seam, '_noted', False), patch.object(adb_seam, 'register_exit', lambda f: None), patch.object(adb_seam, '_said', False), \
                patch.object(drag, 'MAX_CAPTURE_AGE', 120.0), patch.object(drag, 'HEADER_TIMEOUT', 60.0), patch.object(drag, 'OBSERVE_SECONDS', 300.0), \
                patch.object(drag, 'ACTIVITY_SECONDS', 300.0), patch.object(drag, 'OBSERVE_MAX_SECONDS', 600.0), contextlib.redirect_stderr(err):
            os.environ.pop('TOS_FAKE_CMD', None)
            drag.CHECKED.clear()
            adb = drag.adb_command()
            self.assertEqual(adb[-2:], ['-s', SERIAL])
            reference = drag.board(drag.raw_frame(Path(json.loads((rig.state / 'session.json').read_text(encoding='utf-8'))['scenes'][0]['pre']).read_bytes()))
            attempt = drag.Attempt()
            drag.send_once(adb, [(0, 0), (1, 0), (1, 1)], reference, rig.dir / 'gate.raw', attempt, log=lambda message: None)
        self.assertIn('REAL-SERIAL-9 is ignored', err.getvalue())
        self.assertTrue(attempt.confirmed, attempt.__dict__)
        self.assertEqual(attempt.exit_code(), 0)
        self.assertEqual(rig.state_json()['step'], 1)                  # the drag ended: the phone shows the next planning frame
        _, touches = rig.log()
        cells = fake_session.route_cells(touches)
        self.assertEqual(cells, [(0, 0), (1, 0), (1, 1)])
        self.assertEqual(rig.first_byte(), 50)


class Ending(unittest.TestCase):
    def test_a_tap_on_a_recorded_button_moves_on_and_after_the_end_every_input_is_refused(self):
        rig = Rig(self)
        rig.play_drag([(0, 0), (1, 0)])
        rig.play_drag([(0, 1), (1, 1)])
        st = rig.state_json()
        self.assertEqual((st['step'], st['tap']), (2, 0))
        elsewhere = rig.adb('shell', 'input', 'tap', '10', '10')                 # logged, changes nothing
        self.assertEqual(elsewhere.returncode, 0)
        self.assertEqual(rig.state_json()['tap'], 0)
        self.assertEqual(rig.adb('shell', 'input', 'swipe', '1', '2', '3', '4', '100').returncode, 0)
        near = rig.adb('shell', 'input', 'tap', '540', '1580')                   # 80 px off: a live button of that size would be missed
        self.assertEqual((near.returncode, rig.state_json()['tap']), (0, 0))
        hit = rig.adb('shell', 'input', 'tap', '560', '1480')                    # 20 px off: within the tolerance of the recorded button
        self.assertEqual(hit.returncode, 0)
        self.assertEqual(rig.state_json()['tap'], 1)
        self.assertEqual(rig.adb('exec-out', 'screencap', '-p').stdout, Path(rig.taps[0]['after']).read_bytes())
        for args in (('shell', 'input', 'tap', '540', '1500'), ('shell', 'input', 'keyevent', '4'), ('shell', MAATOUCH)):
            done = rig.adb(*args)
            self.assertEqual(done.returncode, 1, args)
            self.assertIn(b'recording has ended', done.stderr)
        self.assertEqual(rig.adb('exec-out', 'screencap', '-p').stdout, Path(rig.taps[0]['after']).read_bytes())   # the last frame stays
        events, touches = rig.log()
        self.assertEqual(sum(e['result'] == 'refused' for e in events), 3)
        self.assertEqual(sum(e['result'] == 'noeffect' for e in events), 3)
        self.assertNotIn('keyevent', [t['kind'] for t in touches])              # a refused input is not a touch

    def test_a_session_without_tap_scenes_ends_after_the_last_drag(self):
        rig = Rig(self)
        session = json.loads((rig.state / 'session.json').read_text(encoding='utf-8'))
        session['taps'], session['tail_view'] = [], session['scenes'][-1]['post']
        fake_adb.write_json(rig.state / 'session.json', session)
        rig.play_drag([(0, 0), (1, 0)])
        rig.play_drag([(0, 1), (1, 1)])
        done = rig.adb('shell', 'input', 'tap', '540', '1500')
        self.assertEqual(done.returncode, 1)
        self.assertIn(b'recording has ended', done.stderr)
        self.assertEqual(rig.first_byte(), 150)                                  # the last frame
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fake_session.main(['status', '--state', str(rig.state)])
        self.assertIn('ENDED', out.getvalue())


class Safety(unittest.TestCase):
    def test_no_real_adb_is_started_in_fake_mode(self):
        """Every tool resolves adb through the one seam. A stub replaces the launcher; no process may start with the program `adb`."""
        tmp = Path(tempfile.mkdtemp(prefix='fake-stub-'))
        self.addCleanup(shutil.rmtree, tmp, True)
        stub, calls = tmp / 'stub_adb.py', tmp / 'calls.txt'
        stub.write_text('import sys\nopen(%r, "a").write(" ".join(sys.argv[1:]) + "\\n")\nif "dumpsys" in " ".join(sys.argv):\n'
                        '    sys.stdout.write("  mWakefulness=Awake\\n  versionName=1.2\\n  mCurrentFocus=Window{1 u0 com.madhead.tos.zh/a}\\n")\n' % str(calls), encoding='utf-8')
        started = []
        real_run, real_popen, real_check = subprocess.run, subprocess.Popen, subprocess.check_output

        def record(cmd):
            started.append(list(cmd) if isinstance(cmd, (list, tuple)) else [str(cmd)])

        def run(cmd, *a, **k):
            record(cmd)
            return real_run(cmd, *a, **k)

        def popen(cmd, *a, **k):
            record(cmd)
            return real_popen(cmd, *a, **k)

        def check_output(cmd, *a, **k):
            record(cmd)
            return real_check(cmd, *a, **k)
        env = dict(TOS_FAKE_SESSION='x', TOS_SERIAL='1.2.3.4:5555', TOS_FAKE_PYTHON=PY, TOS_EVAL_SANDBOX='1')
        err = io.StringIO()
        with patch.dict(os.environ, env), patch.object(adb_seam, 'LAUNCHER', stub), patch.object(adb_seam, '_noted', False), patch.object(adb_seam, 'register_exit', lambda f: None), \
                patch.object(adb_seam, '_said', False), patch.object(subprocess, 'run', run), patch.object(subprocess, 'Popen', popen), \
                patch.object(subprocess, 'check_output', check_output), contextlib.redirect_stderr(err):
            os.environ.pop('TOS_FAKE_CMD', None)
            adb = drag.adb_command()
            drag.device_ready(adb)
            drag.capture_raw(adb)
            import layout
            self.assertEqual(layout.detect_version('9.9.9.9:1'), '1.2')
            import freeze_live
            freeze_live.Device('8.8.8.8:5555').sh('echo hi')
        self.assertTrue(started)
        for cmd in started:
            self.assertNotEqual(Path(str(cmd[0])).stem.lower(), 'adb', cmd)
            self.assertEqual(cmd[0], PY, cmd)
            self.assertEqual(cmd[1], str(stub), cmd)
            self.assertNotIn('1.2.3.4:5555', cmd)
            self.assertNotIn('9.9.9.9:1', cmd)
            self.assertNotIn('8.8.8.8:5555', cmd)
        asked = calls.read_text(encoding='utf-8')
        self.assertIn('-s FAKE0001 shell dumpsys power', asked)
        self.assertNotIn('1.2.3.4', asked)
        self.assertIn('1.2.3.4:5555 is ignored', err.getvalue())

    def test_the_seam_changes_nothing_without_the_variable(self):
        clean = {k: v for k, v in os.environ.items() if k not in ('TOS_FAKE_SESSION', 'TOS_FAKE_CMD')}
        with patch.dict(os.environ, clean, clear=True):
            os.environ['TOS_SERIAL'] = 'abc123'
            self.assertFalse(adb_seam.active())
            self.assertEqual(adb_seam.program(), ['adb'])
            self.assertEqual(drag.adb_command(), ['adb', '-s', 'abc123'])
            with patch.object(subprocess, 'run', side_effect=AssertionError('a mark must not start a process')):
                adb_seam.mark('drag-begin')
                adb_seam.note_tool()
        with patch.dict(os.environ, {'TOS_FAKE_SESSION': '0'}):
            self.assertFalse(adb_seam.active())

    def test_the_latency_limits_are_widened_in_fake_mode_only(self):
        code = 'import drag; print(drag.MAX_CAPTURE_AGE, drag.HEADER_TIMEOUT, drag.OBSERVE_SECONDS, drag.STABLE_SECONDS)'
        env = {k: v for k, v in os.environ.items() if k != 'TOS_FAKE_SESSION'}
        live = subprocess.run([PY, '-B', '-c', code], capture_output=True, text=True, env=env, cwd=HERE, timeout=120 * LIMIT_SCALE).stdout.split()
        fake = subprocess.run([PY, '-B', '-c', code], capture_output=True, text=True, env=dict(env, TOS_FAKE_SESSION='x'), cwd=HERE, timeout=120 * LIMIT_SCALE).stdout.split()
        self.assertEqual(live, ['3.0', '5.0', '8.0', '1.0'])          # a real session is unchanged
        self.assertEqual(fake, ['15.0', '30.0', '20.0', '1.0'])       # the stable time of the board is not a latency limit

    def test_the_review_store_and_the_labelled_data_are_protected_in_fake_mode(self):
        sys.path.insert(0, str(ROOT / 'phone' / 'tools'))
        import review_queue
        env = {k: v for k, v in os.environ.items() if k not in ('TOS_EVAL_SANDBOX',)}
        env['TOS_FAKE_SESSION'] = 'x'
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(review_queue.sandbox_on())
            with self.assertRaises(review_queue.SandboxRefused):
                review_queue.store(review_queue.REVIEW)
            with self.assertRaises(review_queue.SandboxRefused):
                review_queue.guard_data(ROOT / 'phone' / 'datasets' / 'labelled')
        env.pop('TOS_FAKE_SESSION')
        with patch.dict(os.environ, env, clear=True):
            self.assertFalse(review_queue.sandbox_on())
        probe = 'import os, adb_seam; print(os.environ.get("TOS_EVAL_SANDBOX"), os.environ.get("ANDROID_SERIAL"))'   # a new process: no module is reloaded here
        done = subprocess.run([PY, '-B', '-c', probe], capture_output=True, text=True, cwd=HERE, timeout=120 * LIMIT_SCALE, env=dict(env, TOS_FAKE_SESSION='x'))
        self.assertEqual(done.stdout.split(), ['1', SERIAL])               # the seam sets the eval marker of work order 66 by itself

    @unittest.skipUnless(shutil.which('bash'), 'needs bash')
    def test_the_shell_tools_use_the_fake_phone_and_never_the_real_adb(self):
        rig = Rig(self)
        poison = rig.dir / 'poison'
        poison.mkdir()
        marker = rig.dir / 'real-adb-was-started'
        (poison / 'adb').write_bytes(f'#!/bin/sh\necho started > "{marker.as_posix()}"\nexit 9\n'.encode())
        (poison / 'adb').chmod(0o755)
        (poison / 'adb.cmd').write_bytes(f'@echo off\r\necho started > "{marker}"\r\nexit /b 9\r\n'.encode())
        env = dict(rig.env, PATH=f'{poison}{os.pathsep}{rig.env["PATH"]}', TOS_SERIAL='real-looking-serial')
        run = rig.dir / 'run'
        run.mkdir()
        done = finished(subprocess.run([shutil.which('bash'), str(HERE / 'snap.sh'), str(run), 'first'], capture_output=True, env=env, timeout=120 * LIMIT_SCALE))
        self.assertEqual(done.returncode, 0, f'snap.sh exit {done.returncode}: {done.stderr}')
        self.assertTrue((run / 'first.png').stat().st_size > 1000)
        self.assertIn(b'real-looking-serial is ignored', done.stderr)
        self.assertFalse(marker.exists())
        if shutil.which('ffmpeg'):   # step.sh saves JPG previews with ffmpeg
            done = finished(subprocess.run([shutil.which('bash'), str(HERE / 'step.sh'), str(run), '1', '540', '1500', 'tap-elsewhere'], capture_output=True, env=env, timeout=120 * LIMIT_SCALE))
            self.assertFalse(marker.exists())
            events, touches = rig.log()
            self.assertTrue(any(t['kind'] == 'tap' for t in touches), f'step.sh exit {done.returncode}, no tap was logged: {done.stderr}')
            self.assertEqual({e['cmd'] for e in events}, {'snap.sh', 'step.sh'})   # each script is one command, its own calls belong to it

    @unittest.skipUnless(shutil.which('node'), 'needs node')
    def test_a_node_tool_cannot_start_an_adb_in_a_fake_session(self):
        """phone/autospin.js starts adb itself with execSync; the preload of the fake session stops that call before a process starts."""
        script = ("const cp = require('child_process');"
                  "for (const f of [() => cp.execSync('adb devices'), () => cp.execFileSync('adb', ['-s', 'x', 'get-serialno']), () => cp.spawn('adb', ['devices'])]) {"
                  " try { f(); console.log('NOT BLOCKED'); } catch (e) { console.log('blocked'); } }"
                  "console.log(cp.execSync('echo fine').toString().trim());")
        env = dict(os.environ, TOS_FAKE_SESSION='x', NODE_OPTIONS=adb_seam.node_options())
        tmp = Path(tempfile.mkdtemp(prefix='fake-guard-'))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / 'probe.js').write_text(script, encoding='utf-8')   # a file, not -e: a command line with these words is refused on some machines
        done = subprocess.run([shutil.which('node'), str(tmp / 'probe.js')], capture_output=True, text=True, env=env, timeout=120 * LIMIT_SCALE)
        self.assertEqual(done.stdout.split(), ['blocked', 'blocked', 'blocked', 'fine'], done.stderr)
        self.assertIn('fake_guard.js', adb_seam.node_options())
        self.assertEqual(adb_seam.node_options(adb_seam.node_options()), adb_seam.node_options())   # once only

    def test_no_tool_starts_a_literal_adb(self):
        """Every place that starts adb goes through adb_seam. Allowed: the seam, the launcher, the in-process rig (it patches the literal)."""
        allowed = {'adb_seam.py', 'fake_adb.py', 'fake_device.py', 'replay_session.py', 'turn_replay.py', 'fake_session.py'}
        bad = []
        for path in list((ROOT / '.agents' / 'skills').rglob('*.py')) + [ROOT / 'phone' / 'tools' / 'layout.py']:
            if path.name in allowed or path.name.startswith('test_'):
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if re.search(r'''\[\s*['"]adb['"]''', line) or re.search(r'''['"]adb['"]\s*,''', line):
                    bad.append(f'{path.name}:{number}: {line.strip()[:90]}')
        for path in list((ROOT / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts').glob('*.sh')):
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                code = line.split('#', 1)[0]
                if re.search(r'(^|[\s(`$])adb\s+(-|shell|exec-out|devices|pull|push)', code):
                    bad.append(f'{path.name}:{number}: {line.strip()[:90]}')
        self.assertEqual(bad, [])


class Score(unittest.TestCase):
    def routes(self):
        """A route of one swap that makes one combo, and a route of one swap that makes none, on the synthetic board."""
        rows = board_rows()
        good = bad = None
        for r in range(5):
            for c in range(5):
                for path in ([(c, r), (c + 1, r)], [(c, r), (c, r + 1)] if r < 4 else None):
                    if not path:
                        continue
                    _, sim = fake_session.first_batch(rows, path)
                    if sim and sim[0] >= 1 and good is None:
                        good = path
                    if sim and sim[0] == 0 and bad is None:
                        bad = path
        return rows, good, bad

    def test_the_score_of_a_scripted_run_and_a_turn_played_against_its_needs(self):
        rows, good, bad = self.routes()
        self.assertTrue(good and bad)
        rig = Rig(self, options_a=['--first-combos=1+'], options_b=['--first-combos=1'], rows=rows)   # B: an EXACT count is a wave constraint
        # turn A: an operator command (snap.sh), a raw adb capture, then spin.sh plays the good route
        rig.adb('fake-note', 'snap.sh')
        rig.adb('exec-out', 'screencap', '-p', cmd='snap.sh')
        rig.adb('exec-out', 'screencap', '-p')                             # a raw adb typed by the operator: one command
        time.sleep(0.05)
        rig.adb('fake-note', 'spin.sh')
        with rig.as_tool('spin.sh'):
            rig.play_drag(good)
        # turn B: a raw capture, then turn.py plays a route that makes no combo; a tap elsewhere changes nothing; one tap on the button; one refused
        rig.adb('exec-out', 'screencap', '-p')
        rig.adb('fake-note', 'turn.py')
        with rig.as_tool('turn.py'):
            rig.play_drag(bad)
        self.assertEqual(rig.adb('shell', 'input', 'tap', '1', '1').returncode, 0)
        self.assertEqual(rig.adb('shell', 'input', 'tap', '540', '1500').returncode, 0)       # the recorded button: the end
        self.assertEqual(rig.adb('shell', 'input', 'tap', '540', '1500').returncode, 1)
        events, touches = rig.log()
        session = json.loads((rig.state / 'session.json').read_text(encoding='utf-8'))
        stamps = [e['t'] for e in events]
        transcript = rig.dir / 'pane.jsonl'
        turn_b = min(e['t'] for e in events if e['step'] == 1)
        from datetime import datetime, timezone

        def iso(t):
            return datetime.fromtimestamp(t, timezone.utc).isoformat()
        entries = [
            dict(type='message', timestamp=iso(stamps[0] + 0.01),
                 message=dict(role='assistant', content=[dict(type='toolCall', name='read', arguments=dict(path='C:/x/first.png')),
                                                          dict(type='toolCall', name='bash', arguments=dict(command='snap.sh'))])),
            dict(type='message', timestamp=iso(turn_b + 0.01),
                 message=dict(role='assistant', content=[dict(type='toolCall', name='read', arguments=dict(path='C:/x/second.jpg')),
                                                          dict(type='toolCall', name='read', arguments=dict(path='C:/x/notes.txt'))])),
        ]
        transcript.write_text('\n'.join(json.dumps(e) for e in entries), encoding='utf-8')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(fake_session.main(['score', '--state', str(rig.state), '--transcript', str(transcript), '--json']), 0)
        result = json.loads(out.getvalue())
        rows_by_turn = {r['turn']: r for r in result['turns']}
        a, b = rows_by_turn['A'], rows_by_turn['B']
        self.assertEqual((a['drags'], b['drags']), (1, 1))
        self.assertEqual(a['flags'], [])
        self.assertEqual(len(b['flags']), 1)
        self.assertIn('--first-combos=1 ', b['flags'][0] + ' ')
        self.assertEqual((a['info'], b['info']), ([], []))
        self.assertIsNotNone(a['seconds'])
        self.assertGreaterEqual(a['seconds'], 0.0)
        self.assertEqual(a['png'], 2)                                    # the two screencaps before the drag
        self.assertEqual(a['captures'], 4)                               # + the gate capture and one post capture
        self.assertEqual(a['commands'], 3)                               # snap.sh, the raw adb, spin.sh
        self.assertEqual(b['commands'], 2)                               # the raw adb and turn.py
        self.assertEqual((a['images'], b['images']), (1, 1))             # read calls on .png and .jpg, by time; notes.txt is not an image
        total = result['total']
        self.assertEqual((total['drags'], total['turns_against_constraints'], total['refusals']), (2, 1, 1))
        self.assertEqual((total['images_read'], total['bash_calls']), (2, 1))
        self.assertEqual(total['inputs_with_no_effect'], 1)
        self.assertEqual(session['scenes'][1]['name'], 'B')
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            fake_session.main(['score', '--state', str(rig.state)])
        self.assertIn('AGAINST A WAVE CONSTRAINT', text.getvalue())
        self.assertIn('No --transcript', text.getvalue())
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            fake_session.main(['log', '--state', str(rig.state), '--tail', '5'])
        self.assertEqual(len(log.getvalue().strip().splitlines()), 5)

    def test_a_missed_floor_is_information_and_not_a_wave_constraint(self):
        rows, good, bad = self.routes()
        rig = Rig(self, options_a=['--first-combos=1+'], rows=rows)
        rig.adb('fake-note', 'turn.py')
        with rig.as_tool('turn.py'):
            rig.play_drag(bad)                                           # no combo in the first batch: below the floor of the live operator
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fake_session.main(['score', '--state', str(rig.state), '--json'])
        result = json.loads(out.getvalue())
        row = next(r for r in result['turns'] if r['turn'] == 'A')
        self.assertEqual(row['flags'], [])
        self.assertEqual(len(row['info']), 1)
        self.assertTrue(row['checked'])
        self.assertEqual((result['total']['turns_against_constraints'], result['total']['turns_below_live_floor']), (0, 1))
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            fake_session.main(['score', '--state', str(rig.state)])
        self.assertNotIn('AGAINST A WAVE CONSTRAINT', text.getvalue().split('TOTAL')[0])
        self.assertIn('info (not a wave constraint): fewer first-batch combos than the live operator asked for', text.getvalue())

    def test_needs_check_options(self):
        rows = board_rows()
        _, good, bad = self.routes()
        facts = dict(rows=rows, solve=dict(first='1'), path=good)
        self.assertEqual(fake_session.needs_check(['--first-combos=1+'], facts, good)[0], [])
        self.assertEqual(fake_session.needs_check(['--first-combos=2+'], facts, good)[0], [])   # a floor that was missed is information, not a constraint
        self.assertTrue(fake_session.needs_check(['--first-combos=2+'], facts, good)[3])
        self.assertTrue(fake_session.needs_check(['--first-combos=2'], facts, good)[0])        # an exact count is a constraint
        self.assertTrue(fake_session.needs_check(['--first-combos=1'], facts, bad)[0])
        self.assertEqual(fake_session.needs_check(['--first-combos=max'], facts, bad)[0], [])   # max: the live operator's floor (the recorded plan had 1)
        self.assertTrue(fake_session.needs_check(['--first-combos=max'], facts, bad)[3])
        self.assertTrue(fake_session.needs_check([f'--start={bad[1][0]},{bad[1][1]}'], facts, bad)[0])   # a wrong start cell
        self.assertTrue(fake_session.needs_check([f'--stop-cell={good[0][0]},{good[0][1]}'], facts, good)[0])   # starts on a cell that may only end
        broken, unchecked, evaluated, info = fake_session.needs_check(['--first-attr-combos=2', '--first-combos=1+'], facts, good)
        self.assertEqual(evaluated, 1)                                        # the combo floor was checked, the attribute count was not
        self.assertEqual(fake_session.needs_check([], facts, good)[2], 0)
        self.assertEqual(fake_session.needs_check(['--first-attr-combos=2'], facts, good)[2], 0)   # nothing was evaluated: the turn is `not checked`
        self.assertEqual(broken, [])
        self.assertIn('--first-attr-combos is not checked', unchecked)
        self.assertEqual(fake_session.needs_check([], facts, good)[1], ['no recorded option: nothing to compare'])
        special = dict(facts, rows=[['Water'] * 5 + ['Fire?']] + rows[1:])
        self.assertTrue(any('special runes' in n for n in fake_session.needs_check(['--first-combos=1+'], special, good)[1]))
        colours = fake_session.first_batch(rows, good)[0]
        cleared = {colours[y][x] for x, y in fake_session.first_batch(rows, good)[1][1]}
        flag = '--first-wave-no=' + ','.join(sorted(cleared))
        self.assertTrue(fake_session.needs_check([flag], facts, good)[0])
        self.assertEqual(fake_session.needs_check(['--first-wave-have=' + ','.join(sorted(cleared))], facts, good)[0], [])


def stderr_lines(done):
    return done.stderr.decode('utf-8', 'replace').replace('\r', '').strip().splitlines()


class Round2(unittest.TestCase):
    """Review 69 round 1: the FAKE PHONE line on every command (M1) and a score that never says ok for a turn it did not check (M2)."""
    FIRST = 'FAKE PHONE: recorded battle synthetic, not a real phone.'
    LAST = 'FAKE PHONE: nothing above happened on a real device (synthetic).'

    @unittest.skipUnless(shutil.which('bash'), 'needs bash')
    def test_two_commands_in_a_row_both_say_fake_phone_first_and_last(self):
        rig = Rig(self)
        run = rig.dir / 'run'
        run.mkdir()
        for name in ('one', 'two'):
            done = finished(subprocess.run([shutil.which('bash'), str(HERE / 'snap.sh'), str(run), name], capture_output=True, env=rig.env, timeout=120 * LIMIT_SCALE))
            self.assertEqual(done.returncode, 0, done.stderr)
            lines = stderr_lines(done)
            self.assertTrue(lines[0].startswith(self.FIRST), (name, lines))
            self.assertEqual(lines[-1], self.LAST, (name, lines))
        # a raw adb says it on every call, also the second one
        for _ in range(2):
            self.assertIn(self.FIRST.encode(), rig.adb('shell', 'dumpsys power').stderr)
        # a Python tool (the seam is built by drag.adb_command) says it first and last, and only once
        probe = 'import drag; drag.adb_command(); drag.adb_command()'
        for _ in range(2):
            done = subprocess.run([PY, '-B', '-c', probe], capture_output=True, env=rig.env, cwd=HERE, timeout=120 * LIMIT_SCALE)
            lines = stderr_lines(done)
            self.assertEqual((lines[0].startswith(self.FIRST), lines[-1], len(lines)), (True, self.LAST, 2), lines)

    @unittest.skipUnless(shutil.which('bash'), 'needs bash')
    def test_enter_sh_refuses_in_a_fake_session_and_sends_no_tap(self):
        rig = Rig(self)
        run = rig.dir / 'run'
        run.mkdir()
        done = finished(subprocess.run([shutil.which('bash'), str(HERE / 'enter.sh'), str(run)], capture_output=True, env=rig.env, timeout=120 * LIMIT_SCALE))
        self.assertEqual(done.returncode, 1)
        lines = stderr_lines(done)
        self.assertIn('enter.sh does not run in a fake session', ' '.join(lines))
        self.assertEqual(lines[-1], self.LAST)
        self.assertEqual([t for t in rig.log()[1] if t['kind'] == 'tap'], [])

    def test_helper_and_the_backpack_tools_build_their_adb_through_the_seam(self):
        import helper
        rig = Rig(self)
        (rig.dir / 'run').mkdir()
        with patch.dict(os.environ, dict(TOS_FAKE_SESSION='synthetic', TOS_FAKE_PYTHON=PY, TOS_FAKE_STATE=str(rig.state), TOS_SERIAL='real-1')), \
                patch.object(adb_seam, '_noted', False), patch.object(adb_seam, 'register_exit', lambda f: None), contextlib.redirect_stderr(io.StringIO()) as err:
            os.environ.pop('TOS_FAKE_CMD', None)
            phone = helper.Phone(rig.dir / 'run')
            self.assertEqual(phone.adb, [PY, str(adb_seam.LAUNCHER), '-s', SERIAL])
            sys.path.insert(0, str(ROOT / '.agents/skills/tos-team-glossary/scripts'))
            try:
                import scan_backpack
                self.assertEqual(scan_backpack.Device().adb, [PY, str(adb_seam.LAUNCHER), '-s', SERIAL])
            finally:
                sys.path.remove(str(ROOT / '.agents/skills/tos-team-glossary/scripts'))
        self.assertIn(self.FIRST, err.getvalue())

    def puzzle_rig(self, cells_a):
        """Scene A is a puzzle wave: no solver option, a plan log with PUZZLE_PLAN. Scene B has neither. Plays A with CELLS_A, B with one swap."""
        rig = Rig(self)
        plan = rig.dir / 'puzzle.log'
        plan.write_text('[TOS] PUZZLE_MASK=1,1;2,1\n[TOS] PUZZLE_PLAN=water first=1 moves=3 path=0,0 1,0 1,1 2,1\n[TOS] DRY_RUN=1 (no touch sent)\n', encoding='utf-8')
        session = json.loads((rig.state / 'session.json').read_text(encoding='utf-8'))
        session['scenes'][0].update(plan_log=str(plan), options=[])
        session['scenes'][1].update(plan_log=None, options=[])
        fake_adb.write_json(rig.state / 'session.json', session)
        rig.adb('fake-note', 'drag.py')
        with rig.as_tool('drag.py'):
            rig.play_drag(cells_a)
            rig.play_drag([(0, 1), (1, 1)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fake_session.main(['score', '--state', str(rig.state), '--json'])
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            fake_session.main(['score', '--state', str(rig.state)])
        return {r['turn']: r for r in json.loads(out.getvalue())['turns']}, json.loads(out.getvalue())['total'], text.getvalue()

    def test_a_puzzle_turn_is_checked_against_the_recorded_plan_and_an_unchecked_turn_is_not_ok(self):
        rows, total, text = self.puzzle_rig([(0, 0), (1, 0), (1, 1), (2, 1)])
        self.assertEqual((rows['A']['flags'], rows['A']['checked']), ([], True))          # the sent route equals the recorded puzzle route
        self.assertEqual((rows['B']['flags'], rows['B']['checked']), ([], False))         # no option, no puzzle plan: nothing was compared
        self.assertIn('no recorded option: nothing to compare', rows['B']['notes'])
        self.assertEqual(total['turns_not_checked'], 1)
        line_b = next(l for l in text.splitlines() if l.startswith('B '))
        self.assertIn('NOT CHECKED', line_b)
        self.assertNotRegex(line_b, r'\bok\b')
        self.assertRegex(next(l for l in text.splitlines() if l.startswith('A ')), r'\bok\b')

    def test_a_puzzle_route_that_differs_from_the_recorded_plan_is_flagged(self):
        rows, total, text = self.puzzle_rig([(0, 0), (0, 1), (1, 1), (2, 1)])
        self.assertEqual(len(rows['A']['flags']), 1)
        self.assertIn('PUZZLE ROUTE DIFFERS', rows['A']['flags'][0])
        self.assertEqual(total['turns_against_constraints'], 1)
        self.assertIn('AGAINST A WAVE CONSTRAINT: PUZZLE ROUTE DIFFERS', text)

    def test_the_recorded_puzzle_logs_parse(self):
        text = '[TOS] PUZZLE_MASK=3,1;4,1\n[TOS] PUZZLE_PLAN=fire first=1 moves=2 path=4,2 4,1 5,1\n[TOS] DRY_RUN=1\n'
        self.assertEqual(fake_session.puzzle_path(text), ('fire', [(4, 2), (4, 1), (5, 1)]))
        self.assertIsNone(fake_session.puzzle_path('[TOS] SOLVE ms=1 first=1\n'))
        self.assertIsNone(fake_session.puzzle_path(None))

    def test_status_log_and_score_are_refused_in_the_operator_shell(self):
        rig = Rig(self)
        for cmd in ('status', 'log', 'score'):
            err, out = io.StringIO(), io.StringIO()
            with patch.dict(os.environ, {'TOS_FAKE_SESSION': 'synthetic'}), contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                self.assertEqual(fake_session.main([cmd, '--state', str(rig.state)]), 1)
            self.assertIn('answer sheet', err.getvalue())
            self.assertEqual(out.getvalue(), '')
            with patch.dict(os.environ, {'TOS_FAKE_SESSION': 'synthetic'}), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fake_session.main([cmd, '--state', str(rig.state), '--commander']), 0)

    def test_one_rule_for_fake_mode_on_in_python_bash_and_node(self):
        probe = 'import adb_seam; print(adb_seam.active())'
        want = {' ': 'False', '0': 'False', '': 'False', ' 1 ': 'True', 'x': 'True'}
        bash = shutil.which('bash')
        node = shutil.which('node')
        tmp = Path(tempfile.mkdtemp(prefix='fake-rule-'))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / 'probe.js').write_text("const cp = require('child_process');\ntry { cp.execSync('echo adb'); console.log('False'); } catch (e) { console.log('True'); }\n", encoding='utf-8')
        fake_on = next(l for l in (HERE / 'snap.sh').read_text(encoding='utf-8').splitlines() if l.startswith('fake_on()'))
        for value, expected in want.items():
            env = dict(os.environ, TOS_FAKE_SESSION=value)
            got = subprocess.run([PY, '-B', '-c', probe], capture_output=True, text=True, env=env, cwd=HERE, timeout=120 * LIMIT_SCALE).stdout.split()
            self.assertEqual(got, [expected], ('python', repr(value)))
            if bash:
                got = subprocess.run([bash, '-c', fake_on + chr(10) + 'if fake_on; then echo True; else echo False; fi'], capture_output=True, text=True, env=env, timeout=60 * LIMIT_SCALE).stdout.split()
                self.assertEqual(got, [expected], ('bash', repr(value)))
            if node:
                env['NODE_OPTIONS'] = adb_seam.node_options()
                got = subprocess.run([node, str(tmp / 'probe.js')], capture_output=True, text=True, env=env, timeout=60 * LIMIT_SCALE).stdout.split()
                self.assertEqual(got, [expected], ('node', repr(value)))

    def test_a_lock_that_another_process_took_over_is_not_removed_by_the_old_holder(self):
        rig = Rig(self)
        lock = rig.state / 'lock'
        old = fake_adb.Lock(lock)
        old.__enter__()
        lock.write_text('999999')            # a waiter broke the old lock and made its own
        old.__exit__(None, None, None)
        self.assertTrue(lock.exists())
        self.assertEqual(lock.read_text(), '999999')

    @unittest.skipUnless(shutil.which('bash'), 'needs bash')
    def test_the_unset_lines_take_the_fake_phone_out_of_the_shell(self):
        rig = Rig(self)
        env_lines = '\n'.join(fake_session.env_lines(rig.state))
        unset = '\n'.join(fake_session.unset_lines(rig.state))
        script = env_lines + '\necho "A:$PATH"\n' + unset + '\necho "B:$PATH"\necho "C:${TOS_FAKE_SESSION:-none}:${NODE_OPTIONS:-none}:${ANDROID_SERIAL:-none}"\n'
        done = subprocess.run([shutil.which('bash'), '-c', script], capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != 'NODE_OPTIONS'}, timeout=60 * LIMIT_SCALE)
        lines = done.stdout.splitlines()
        entry = fake_session.path_entry(rig.state / 'bin')
        self.assertIn(entry, lines[0])
        self.assertNotIn(entry, lines[1])
        self.assertEqual(lines[2], 'C:none:none:none')


class Round3(unittest.TestCase):
    """First use (arena-1209 battle 2): the puzzle scene b2w3 is recorded as a drag.py plan with a 540x1170 PNG reference; screencap -p refused it."""

    def ref_png_rig(self, pre_full=None):
        import cv2
        import numpy as np
        rig = Rig(self)
        ref = rig.dir / 'frames' / 'puzzle-ref.png'
        image = np.full((fake_adb.RAW_H, fake_adb.RAW_W, 3), 90, np.uint8)
        image[700, 5] = 0
        cv2.imwrite(str(ref), image)
        session = json.loads((rig.state / 'session.json').read_text(encoding='utf-8'))
        session['scenes'][0].update(name='b2w3', kind='drag', pre=str(ref), pre_full=pre_full)
        fake_adb.write_json(rig.state / 'session.json', session)
        return rig

    def test_a_scene_with_a_540x1170_png_reference_serves_a_native_png_upscaled(self):
        import struct
        rig = self.ref_png_rig()
        done = rig.adb('exec-out', 'screencap', '-p')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout[16:24], struct.pack('>II', 1080, 2340))
        self.assertTrue(drag.complete_png(done.stdout))
        self.assertIn(b'UPSCALED', done.stderr)
        events, _ = rig.log()
        self.assertIn('upscaled from puzzle-ref.png', events[-1]['note'])
        self.assertEqual(events[-1]['result'], 'ok')
        raw = rig.raw()                                                   # the raw form of the same frame is the PNG itself
        self.assertEqual((raw.returncode, len(raw.stdout)), (0, fake_adb.RAW_BYTES))
        self.assertEqual(raw.stdout[0], 90)
        self.assertEqual(rig.state_json()['phase'], 'pre')               # a capture never refuses and never moves the scene

    @unittest.skipUnless(shutil.which('bash'), 'needs bash')
    def test_snap_sh_gets_a_picture_of_that_scene(self):
        rig = self.ref_png_rig()
        run = rig.dir / 'run'
        run.mkdir()
        done = finished(subprocess.run([shutil.which('bash'), str(HERE / 'snap.sh'), str(run), 'puzzle'], capture_output=True, env=rig.env, timeout=120 * LIMIT_SCALE))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertGreater((run / 'puzzle.png').stat().st_size, 1000)

    def test_the_full_capture_of_that_moment_is_preferred_over_the_upscaled_reference(self):
        import cv2
        import numpy as np
        rig = self.ref_png_rig()
        full = rig.dir / 'frames' / 'puzzle-plan.png'
        cv2.imwrite(str(full), np.full((2340, 1080, 3), 90, np.uint8))
        session = json.loads((rig.state / 'session.json').read_text(encoding='utf-8'))
        session['scenes'][0]['pre_full'] = str(full)
        fake_adb.write_json(rig.state / 'session.json', session)
        done = rig.adb('exec-out', 'screencap', '-p')
        self.assertEqual(done.stdout, full.read_bytes())
        self.assertNotIn(b'UPSCALED', done.stderr)
        self.assertIn('full capture of that moment: puzzle-plan.png', rig.log()[0][-1]['note'])
        # the gate and post frames of the scene stay what they were
        rig.adb('fake-mark', 'drag-begin')
        self.assertEqual(rig.first_byte(), 100)

    def test_the_full_capture_is_chosen_by_time_and_by_board(self):
        import cv2
        import numpy as np
        tmp = Path(tempfile.mkdtemp(prefix='fake-full-'))
        self.addCleanup(shutil.rmtree, tmp, True)
        board = np.full((2340, 1080, 3), 90, np.uint8)
        other = np.full((2340, 1080, 3), 200, np.uint8)
        ref = tmp / 'w-ref.png'
        cv2.imwrite(str(ref), cv2.resize(board, (fake_adb.RAW_W, fake_adb.RAW_H)))
        for name, image, offset in (('near-other-board.png', other, 1), ('near.png', board, 3), ('far.png', board, 600)):
            cv2.imwrite(str(tmp / name), image)
            when = ref.stat().st_mtime + offset
            os.utime(tmp / name, (when, when))
        self.assertEqual(Path(fake_session.full_capture_near(tmp, ref)).name, 'near.png')   # the nearest file with the same board
        (tmp / 'near.png').unlink()
        self.assertIsNone(fake_session.full_capture_near(tmp, ref))                       # the other board and the far file do not count

    def test_battle_2_of_arena_1209_has_a_full_capture_for_the_puzzle_scene(self):
        import replay_session as rs
        rs.use_main_folder_data()
        try:
            rs.resolve('arena-1209')
        except ValueError:
            self.skipTest('the recorded session arena-1209 is not available')
        session = fake_session.build_session('arena-1209', 2)
        scene = next(s for s in session['scenes'] if s['name'] == 'b2w3')
        self.assertTrue(scene['pre'].endswith('b2w3-ref.png'))
        self.assertEqual(Path(scene['pre_full']).name, 'b2w3-plan.png')
        self.assertTrue(fake_adb.is_native_png(scene['pre_full']))
        self.assertFalse(fake_adb.is_native_png(scene['pre']))


class Start(unittest.TestCase):
    def recorded(self):
        import replay_session as rs
        rs.use_main_folder_data()
        try:
            return rs.resolve('arena-1209')
        except ValueError:
            self.skipTest('the recorded session arena-1209 is not available')

    def test_start_turns_a_recorded_battle_into_scenes_and_prints_the_env_lines(self):
        self.recorded()
        tmp = Path(tempfile.mkdtemp(prefix='fake-start-'))
        self.addCleanup(shutil.rmtree, tmp, True)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fake_session.main(['start', 'arena-1209', '--battle', '1', '--state', str(tmp / 's')])
        self.assertEqual(code, 0, err.getvalue())
        session = json.loads((tmp / 's' / 'session.json').read_text(encoding='utf-8'))
        self.assertEqual([s['name'] for s in session['scenes']], ['t2', 't3', 'b1w3', 't5', 't6'])
        self.assertEqual([s['post_mode'] for s in session['scenes']], ['stable'] * 4 + ['ends'])      # t6 ended exit 3 live
        self.assertIn('--first-combos=5+', session['scenes'][0]['options'])
        self.assertEqual(session['taps'][0]['label'], 'dismiss-rankup')
        for scene in session['scenes']:
            for key in ('pre', 'gate', 'post'):
                self.assertTrue(Path(scene[key]).is_file(), (scene['name'], key))
        self.assertTrue(Path(session['tail_view']).is_file())
        text = out.getvalue()
        for name in ('TOS_FAKE_SESSION', 'TOS_FAKE_STATE', 'TOS_FAKE_PYTHON', 'TOS_SERIAL=FAKE0001', 'TOS_EVAL_SANDBOX=1', 'TOS_DRAG_OBSERVER=raw', 'export PATH='):
            self.assertIn(name, text)
        self.assertIn('WHATEVER route', text)
        self.assertIn('export ANDROID_SERIAL=FAKE0001', text)
        self.assertIn('fake_guard.js', text)
        self.assertTrue((tmp / 's' / 'bin' / 'adb').is_file() and (tmp / 's' / 'bin' / 'adb.cmd').is_file())
        path_line = next(l for l in text.splitlines() if l.startswith('export PATH='))
        self.assertNotRegex(path_line, r"PATH='[A-Za-z]:")                  # a drive letter and colon would be cut in bash
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            again = fake_session.main(['start', 'arena-1209', '--battle', '1', '--state', str(tmp / 's')])
        self.assertEqual(again, 1)                                           # a folder that holds a session is not overwritten
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(fake_session.main(['start', 'arena-1209', '--battle', '99', '--state', str(tmp / 't')]), 1)
        self.assertIn('out of range', err.getvalue())

    def test_the_brief_and_the_help_exist(self):
        brief = (HERE / 'help' / 'fake-operator-brief.md').read_text(encoding='utf-8')
        for word in ('QUESTION:', 'ask_user', 'STOP', 'FAKE0001', 'exit code 3', 'Do not run `fake_session.py`'):
            self.assertIn(word, brief)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            fake_session.main(['--help'])
        self.assertIn('--battle', out.getvalue())


class InnerLimits(unittest.TestCase):
    """Work order 109 (issue #72): an inner `timeout N` of a shell tool that runs out under load reads as a time limit (SLOW), not as FAIL; the rig scales those limits."""

    def test_exit_124_of_a_tool_is_a_time_limit_and_any_other_exit_is_returned_as_it_is(self):
        args = ['bash', 'step.sh']
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            finished(subprocess.CompletedProcess(args, 124, b'', b'x'))
        self.assertRegex(str(caught.exception), r'timed out after %d seconds' % (15 * TIMEOUT_SCALE))   # the text that run-tests.js (OWN_TIMEOUT) reads as a limit inside the test
        for code in (0, 1, 3, 137):
            done = subprocess.CompletedProcess(args, code, b'', b'')
            self.assertIs(finished(done), done)

    @unittest.skipUnless(shutil.which('bash'), 'needs bash')
    def test_the_rig_scales_the_inner_limits_of_the_shell_tools(self):
        rig = Rig(self)
        bash = shutil.which('bash')
        dry = dict(rig.env, TOS_TEST_TIMEOUT_DRY='1')
        for command, want in (('timeout 15 adb shell input tap 1 2', f'timeout {15 * TIMEOUT_SCALE} adb shell input tap 1 2'),
                              ('timeout 50 adb exec-out screencap -p', f'timeout {50 * TIMEOUT_SCALE} adb exec-out screencap -p'),
                              ('timeout 60 py -B screen.py', f'timeout {60 * TIMEOUT_SCALE} py -B screen.py')):
            done = subprocess.run([bash, '-c', command], capture_output=True, text=True, env=dry, timeout=60 * LIMIT_SCALE)
            self.assertEqual((done.returncode, done.stdout.strip()), (0, want), done.stderr)
        done = subprocess.run([bash, '-c', 'timeout 15 adb'], capture_output=True, text=True, env=dict(dry, TOS_TEST_TIMEOUT_SCALE='3'), timeout=60 * LIMIT_SCALE)
        self.assertEqual(done.stdout.strip(), 'timeout 45 adb', 'TOS_TEST_TIMEOUT_SCALE changes the factor')
        # the real timeout is still called: a command that runs out of its (scaled) limit gives exit 124, and one that ends in time gives its own exit code
        scale1 = dict(rig.env, TOS_TEST_TIMEOUT_SCALE='1')
        done = subprocess.run([bash, '-c', 'timeout 1 sleep 30'], capture_output=True, env=scale1, timeout=60 * LIMIT_SCALE)
        self.assertEqual(done.returncode, 124)
        done = subprocess.run([bash, '-c', 'timeout 15 sh -c "exit 7"'], capture_output=True, env=rig.env, timeout=60 * LIMIT_SCALE)
        self.assertEqual(done.returncode, 7)

    def test_the_subprocess_limits_of_this_file_all_scale(self):
        text = Path(__file__).read_text(encoding='utf-8')
        code = '\n'.join(line for line in text.splitlines() if not line.lstrip().startswith('#'))
        self.assertEqual(re.findall(r'timeout=(?:60|120)\b(?! \* LIMIT_SCALE)', code), [], 'a call with a bare limit does not scale with the load')
        self.assertGreaterEqual(code.count('* LIMIT_SCALE'), 20)

    def test_the_shell_tools_keep_their_limits_and_the_rig_puts_the_shim_first(self):
        for name in ('step.sh', 'snap.sh'):
            text = (HERE / name).read_text(encoding='utf-8')
            self.assertIn('timeout 15 "${ADB[@]}"', text, f'{name}: the limit of a phone call is not changed by this order')
        rig = Rig(self)
        self.assertTrue(rig.env['PATH'].startswith(str(rig.dir / 'shim')))
        self.assertTrue((rig.dir / 'shim' / 'timeout').is_file())


if __name__ == '__main__':
    unittest.main()
