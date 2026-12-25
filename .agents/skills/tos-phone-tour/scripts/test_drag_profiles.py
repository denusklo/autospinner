"""Offline packet, session, calibration and single-spin dispatch tests. No ADB."""
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
from shutil import which
import subprocess
import sys
import tempfile
import time
import types
import unittest
from threading import Thread
from unittest.mock import Mock, patch

import cv2
import numpy as np

import drag
import special_cells
import spin_one
import touch_profile as tp
import turn

ADB = ['adb', '-s', 'mock-usb']
PATH = [(0, 0), (1, 0), (1, 1)]


class Profiles(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack(); self.addCleanup(self.stack.close)
        self.run = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.env = self.stack.enter_context(patch.dict(os.environ, TOS_DRAG_PROFILE='conservative', TOS_SERIAL=ADB[-1]))
        self.frame = np.zeros((1170,540,3), np.uint8)
        drag.board(self.frame)[:] = cv2.imread(str(turn.HERE/'fixtures/turn-plain.png'))
        self.raw = cv2.cvtColor(self.frame, cv2.COLOR_BGR2RGB).tobytes()
        self.rows = '\n'.join('[TOS] BOARD_ROW%d=' % i + ','.join(turn.NAMES[c] for c in turn.PLAIN[6*i:6*i+6]) for i in range(5))
        self.text = self.rows + '\n[TOS] PATH=0,0 1,0 1,1\n[TOS] DRY_RUN=1\n'
        # These tests patch subprocess and use a synthetic frame; the special-cell check has its own tests.
        real = special_cells.PreTouch
        self.stack.enter_context(patch.object(special_cells, 'PreTouch',
                                              lambda path, **kw: real(path, **kw, inspector=lambda frame, timeout=10: None)))
        # Work order 135: outside Windows Popen.wait(timeout) sleeps between two looks at the child. The tests replace time.sleep by a fake clock; the wait for a real solver keeps the real one.
        self.mock(subprocess, 'time', new=types.SimpleNamespace(sleep=time.sleep))
        # Work order 52: the X^ enhanced-rune step runs the cell reader; its own tests are in test_turn.py.
        self.stack.enter_context(patch.object(turn, 'enhanced_marks', lambda frame, **kw: ({}, [])))

    def mock(self, obj, name, **kw):
        return self.stack.enter_context(patch.object(obj, name, **kw))

    def stream(self, header=b'^ 10 1080 2340 255\n$ 255\n'):
        source = io.BytesIO(header)
        self.proc = Mock(returncode=None); self.proc.poll.side_effect = lambda: self.proc.returncode
        self.proc.stdout.readline.side_effect = source.readline
        def wait(**kw): self.proc.returncode = 0; return 0
        self.proc.wait.side_effect = wait; self.proc.stdin.write.side_effect = len
        self.start = self.mock(drag.sp, 'Popen', return_value=self.proc)
        self.mock(drag.sp, 'check_output', side_effect=AssertionError('Unexpected device call'))
        self.mock(drag, 'nonblocking_input'); self.mock(drag, 'require_quiet_pipe')  # Tested with real local pipes below.
        self.mock(drag, 'device_ready'); self.gate = self.mock(drag, 'capture_ready')
        self.mock(drag, 'capture_raw', return_value=self.raw)
        self.mock(drag, 'observe_board', side_effect=lambda a,b,c,attempt,*_,**kw: setattr(attempt,'confirmed',True))
        self.sleep = self.mock(drag.time, 'sleep')

    def send(self, session, name, attempt):
        drag.send_once(ADB, PATH, drag.board(self.frame), self.run/(name+'.raw'), attempt, session=session, log=lambda *_: None)

    def test_packet_counts_timing_header_once_and_cleanup(self):
        self.stream(); stream = drag.TurnStream(ADB)
        try:
            for name, per_cell, pause, dwell in [('conservative',10,15,4), ('fast',4,8,1), ('custom:7:10:2',7,10,2)]:
                with self.subTest(name=name):
                    os.environ['TOS_DRAG_PROFILE'] = name
                    self.proc.stdin.write.reset_mock(); self.sleep.reset_mock(); a = drag.Attempt()
                    self.send(stream, name.replace(':','-'), a)
                    self.assertEqual(a.exit_code(), 0)
                    packets = [c.args[0] for c in self.proc.stdin.write.call_args_list]
                    self.assertEqual(packets[0], b'd 0 90 1330 100\nc\n'); self.assertEqual(packets[-1], b'u 0\nc\n')
                    moves = packets[1:-1]; self.assertEqual(len(moves), 2*per_cell+dwell)
                    self.assertEqual(moves.count(b'm 0 270 1330 100\nc\n'), 1+dwell)
                    self.assertEqual(moves[-1], b'm 0 270 1510 100\nc\n')
                    self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [pause/1000]*len(moves)+[.3])
            self.assertEqual(self.gate.call_count,3)
        finally: stream.close()
        self.start.assert_called_once(); self.assertEqual(self.proc.stdout.readline.call_count,2)
        self.proc.stdin.close.assert_called_once(); self.proc.wait.assert_called_once(); self.proc.stdout.close.assert_called_once()

    def test_slow_status_check_before_down_uses_gate_age_budget(self):
        self.stream(); stream = drag.TurnStream(ADB); now = [0.0]; a = drag.Attempt()
        self.mock(drag.time, 'monotonic', side_effect=lambda: now[0])
        self.proc.poll.side_effect = lambda: now.__setitem__(0, now[0]+4)
        with self.assertRaisesRegex(drag.GuardRefusal,'Capture age'):
            self.send(stream,'stale',a)
        self.assertFalse(a.down); self.proc.stdin.write.assert_not_called(); self.assertTrue(stream.closed)

    # ---- work order 80, point 6: a gate capture that is too old is replaced by a fresh one, never trusted ----------------------------------------------------
    def slow_captures(self, ages):
        """capture_raw advances a fake clock by AGES[i] seconds on the i-th gate capture (the last age repeats)."""
        now = [0.0]; calls = []
        self.mock(drag.time, 'monotonic', side_effect=lambda: now[0])

        def capture(adb, limit=None):
            age = ages[min(len(calls), len(ages) - 1)]
            calls.append(age); now[0] += age
            return self.raw
        self.mock(drag, 'capture_raw', side_effect=capture)
        return calls

    def test_a_gate_capture_that_was_too_old_is_replaced_by_a_fresh_one(self):
        self.stream(); stream = drag.TurnStream(ADB)
        calls = self.slow_captures([4.4, 0.7])
        messages = []
        a = drag.Attempt()
        try:
            drag.send_once(ADB, PATH, drag.board(self.frame), self.run/'slow.raw', a, session=stream, log=lambda *m: messages.append(' '.join(map(str, m))))
        finally:
            stream.close()
        self.assertEqual(calls, [4.4, 0.7])                 # the old capture was dropped, the second was taken
        self.assertTrue(a.down and a.confirmed)
        self.assertTrue(any('gate capture 1 was 4.4' in m and 'nothing was touched' in m for m in messages), messages)
        packets = [c.args[0] for c in self.proc.stdin.write.call_args_list]
        self.assertEqual(sum(p.startswith(b'd ') for p in packets), 1)   # exactly one touch

    def test_three_captures_that_are_too_old_refuse_and_nothing_is_touched(self):
        self.stream(); stream = drag.TurnStream(ADB)
        calls = self.slow_captures([4.4])
        a = drag.Attempt()
        try:
            with self.assertRaisesRegex(drag.GuardRefusal, r'Capture age 4\.4.*3 gate captures, every one too old.*capture and transfer'):
                self.send(stream, 'stale3', a)
        finally:
            stream.close()
        self.assertEqual(len(calls), drag.CAPTURE_TRIES)
        self.assertFalse(a.down)
        self.proc.stdin.write.assert_not_called()

    def test_a_fresh_capture_must_pass_every_check_the_veto_is_not_weakened(self):
        """The first capture is too old, the second is fresh but the board changed (the caller's veto): refused, no touch."""
        self.stream(); stream = drag.TurnStream(ADB)
        self.slow_captures([4.4, 0.5])
        seen = []

        def veto(frame):
            seen.append(1)
            if len(seen) == 2:
                raise drag.GuardRefusal('The ordinary board changed after planning. No touch.')
        a = drag.Attempt()
        try:
            with self.assertRaisesRegex(drag.GuardRefusal, 'board changed after planning'):
                drag.send_once(ADB, PATH, drag.board(self.frame), self.run/'veto.raw', a, session=stream, frame_veto=veto, log=lambda *_: None)
        finally:
            stream.close()
        self.assertEqual(len(seen), 2)
        self.assertFalse(a.down)

    def test_a_fresh_capture_of_another_board_is_refused_by_the_comparison(self):
        self.stream(); stream = drag.TurnStream(ADB)
        other = self.frame.copy()
        drag.board(other)[0:90, 0:90] = 255
        raws = [self.raw, cv2.cvtColor(other, cv2.COLOR_BGR2RGB).tobytes()]
        now = [0.0]; calls = []
        self.mock(drag.time, 'monotonic', side_effect=lambda: now[0])

        def capture(adb, limit=None):
            now[0] += 4.4 if not calls else 0.5
            calls.append(1)
            return raws[min(len(calls) - 1, 1)]
        self.mock(drag, 'capture_raw', side_effect=capture)
        a = drag.Attempt()
        try:
            with self.assertRaisesRegex(drag.GuardRefusal, 'Board comparison refused'):
                self.send(stream, 'other', a)
        finally:
            stream.close()
        self.assertEqual(len(calls), 2)
        self.assertFalse(a.down)

    def test_status_fault_after_observation_does_not_confirm_the_send(self):
        self.stream(); stream = drag.TurnStream(ADB); a = drag.Attempt()
        def observe(*args, **kwargs):
            a.confirmed = True
            self.proc.poll.side_effect = OSError('lost status')
        drag.observe_board.side_effect = observe
        try:
            with self.assertRaisesRegex(OSError,'lost status'): self.send(stream,'unsure',a)
            self.assertEqual(a.exit_code(),3)
            with self.assertRaises(drag.GuardRefusal): self.send(stream,'retry',drag.Attempt())
            self.start.assert_called_once()
        finally: stream.close()

    def test_warning_after_release_blocks_the_next_down(self):
        self.stream(); stream = drag.TurnStream(ADB)
        try:
            self.send(stream,'first',drag.Attempt())
            drag.require_quiet_pipe.side_effect = drag.GuardRefusal('MaaTouch warning')
            second = drag.Attempt()
            with self.assertRaises(drag.GuardRefusal): self.send(stream,'second',second)
            self.assertFalse(second.down); self.start.assert_called_once()
        finally: stream.close()
        self.assertEqual([c.args[0] for c in self.proc.stdin.write.call_args_list].count(b'u 0\nc\n'),1)

    def test_broken_move_releases_once_and_retires_stream(self):
        self.stream(); stream = drag.TurnStream(ADB); a = drag.Attempt()
        def write(packet):
            if packet.startswith(b'm '): raise BrokenPipeError('lost stream')
            return len(packet)
        self.proc.stdin.write.side_effect = write
        try:
            with self.assertRaises(BrokenPipeError): self.send(stream,'broken',a)
            self.assertEqual(a.exit_code(),3); self.assertTrue(stream.closed)
            with self.assertRaises(drag.GuardRefusal): self.send(stream,'retry',drag.Attempt())
        finally: stream.close()
        self.start.assert_called_once(); self.proc.stdin.close.assert_called_once()
        self.assertEqual([c.args[0][:1] for c in self.proc.stdin.write.call_args_list],[b'd', b'm', b'u'])

    def test_shutdown_timeout_kills_only_owned_process_and_does_not_release_twice(self):
        self.stream(); stream = drag.TurnStream(ADB); a = drag.Attempt()
        self.send(stream,'one',a)
        def wait(timeout):
            if timeout == 3: raise subprocess.TimeoutExpired('owned mock client',timeout)
            self.proc.returncode = 137
        self.proc.wait.side_effect = wait
        self.assertIn('timed out',stream.finish()); self.proc.kill.assert_called_once(); self.start.assert_called_once()
        self.assertEqual([c.args[0] for c in self.proc.stdin.write.call_args_list].count(b'u 0\nc\n'),1)

    def test_status_fault_during_shutdown_still_closes_owned_stream(self):
        self.stream(); stream = drag.TurnStream(ADB); self.send(stream,'one',drag.Attempt())
        self.proc.poll.side_effect = OSError('poll unavailable')
        self.assertIn('poll unavailable',stream.finish()); self.proc.stdin.close.assert_called_once()
        self.proc.wait.assert_called_once(); self.proc.stdout.close.assert_called_once()

    def test_invalid_header_and_profile_send_nothing(self):
        self.stream(b'^ 10 540 1170 255\n$ 255\n')
        for invalid in ('', 'FAST', 'custom:2:8:1', 'custom:4:0:1', 'custom:4:8:9'):
            with patch.dict(os.environ, TOS_DRAG_PROFILE=invalid), self.assertRaises(ValueError):
                self.send(None,'bad',drag.Attempt())
        self.start.assert_not_called()
        with self.assertRaises(drag.GuardRefusal): self.send(None,'header',drag.Attempt())
        self.proc.stdin.write.assert_not_called(); self.proc.stdin.close.assert_called_once()

    def test_warning_or_duplicate_in_header_refuses_before_down(self):
        caps = b'^ 10 1080 2340 255\r\n'; pid = b'$ 255\r\n'
        warning = b'[server] WARN: Ignore touch event, it was generated for a different device size\r\n'
        for extra in (warning+caps, caps, warning, b'\r\n'):
            with self.subTest(extra=extra):
                self.stream(caps+extra+pid); session = drag.TurnStream(ADB); a = drag.Attempt()
                try:
                    with self.assertRaises(drag.GuardRefusal): self.send(session,'bad-header',a)
                    with self.assertRaises(drag.GuardRefusal): self.send(session,'second',drag.Attempt())
                finally: session.close()
                self.assertFalse(a.down); self.proc.stdin.write.assert_not_called(); self.start.assert_called_once()

    def test_real_pipe_rejects_bytes_after_pid_before_first_down(self):
        self.mock(drag,'device_ready'); self.mock(drag,'capture_ready'); self.mock(drag,'capture_raw',return_value=self.raw)
        self.mock(drag,'observe_board',side_effect=lambda a,b,c,attempt,*_,**kw: setattr(attempt,'confirmed',True))
        header = b'^ 10 1080 2340 255\r\n$ 255\r\n'
        for pooled, tail in ((False,b''),(False,b'[server] WARN'),(True,b'^ 10 1080 2340 255\n')):
            with self.subTest(pooled=pooled,tail=tail):
                key = 'real-'+str(pooled)+str(len(tail)); sink = self.run/(key+'.bytes'); a = drag.Attempt()
                script = ('import sys,pathlib;sys.stdout.buffer.write('+repr(header+tail)+');sys.stdout.buffer.flush();'
                          'pathlib.Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())')
                # Only the local Python child can receive packets. The sender cannot open ADB.
                with subprocess.Popen([sys.executable,'-B','-c',script,str(sink)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                      bufsize=0) as child, patch.object(drag.sp,'Popen',return_value=child) as opened:
                    session = drag.TurnStream(ADB) if pooled else None
                    try:
                        if tail:
                            with self.assertRaisesRegex(drag.GuardRefusal,'after the PID'): self.send(session,key,a)
                        else: self.send(session,key,a)
                    finally:
                        if session: session.close()
                    opened.assert_called_once()
                if tail:
                    self.assertEqual(sink.read_bytes(),b''); self.assertFalse(a.down)
                else:
                    self.assertEqual(a.exit_code(),0); self.assertTrue(sink.read_bytes().endswith(b'u 0\nc\n'))

    def test_standalone_protocol_warning_vetoes_a_stable_board(self):
        # The child sends the recorded warning after DOWN, at UP, or in response to stdin EOF.
        # Its first-byte marker lets the parent test the next MOVE without a scheduling race.
        script = '''import pathlib,sys
phase, folder = sys.argv[1], pathlib.Path(sys.argv[2])
out = sys.stdout.buffer
out.write(b'^ 10 1080 2340 255\\n$ 255\\n'); out.flush()
def warn():
    out.write(b'[server] WARN: Ignore touch event, it was generated for a different device size\\r\\n'); out.flush()
    (folder/'warned').touch()
with (folder/'packets').open('wb') as log:
    for line in sys.stdin.buffer:
        log.write(line)
        if line.startswith(phase.encode()+b' '): warn()
if phase == 'cleanup': warn()
'''
        self.mock(drag,'capture_ready'); self.mock(drag,'device_ready')
        after = self.frame.copy(); drag.board(after)[:90,:90] ^= 255
        changed = cv2.cvtColor(after,cv2.COLOR_BGR2RGB).tobytes()
        real_sleep = time.sleep
        for phase in ('d','u','cleanup','clean'):
            with self.subTest(phase=phase):
                folder = self.run/phase; folder.mkdir(); plan = folder/'plan'; plan.write_text(self.text)
                ref = folder/'ref.raw'; ref.write_bytes(self.raw); frames = []
                def capture(*args):
                    frames.append(1); return self.raw if len(frames)==1 else changed
                def pause(seconds):
                    if phase=='d' and seconds==.015 and not (folder/'warned').exists():
                        until = time.monotonic()+60   # a wait for the child's signal, not a speed check (work order 60: was 3 s, too short under load)
                        while not (folder/'warned').exists() and time.monotonic()<until: real_sleep(.005)
                        self.assertTrue((folder/'warned').exists())
                    real_sleep(seconds)
                with subprocess.Popen([sys.executable,'-B','-c',script,phase,str(folder)],stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE,bufsize=0) as child, \
                     patch.object(drag.sp,'Popen',return_value=child) as opened, patch.object(drag,'capture_raw',capture), \
                     patch.object(drag.time,'sleep',pause):
                    code = drag.main([folder,ref,plan]); opened.assert_called_once()
                packets = (folder/'packets').read_bytes().splitlines(); moves = sum(p.startswith(b'm ') for p in packets)
                self.assertEqual((code,moves),(0,24) if phase=='clean' else (3,0 if phase=='d' else 24))
                self.assertEqual(sum(p.startswith(b'd ') for p in packets),1); self.assertEqual(packets.count(b'u 0'),1)
                self.assertEqual(len(frames)>1, phase=='clean')

    def test_single_spin_waits_from_reference_return_to_final_capture_start(self):
        real_run, real_popen = subprocess.run, subprocess.Popen
        self.stream(); now = [10.0]; self.mock(drag.time,'monotonic',side_effect=lambda:now[0])
        self.sleep.side_effect = lambda delay: now.__setitem__(0, now[0]+delay)
        # Allow only the actual dry frame solver. All other process calls use the mock touch stream.
        self.start.side_effect = lambda cmd,*a,**kw: real_popen(cmd,*a,**kw) if cmd[0]=='node' and '--spin-frame' in cmd and '--dry' in cmd else self.proc
        for name, duration, changing in [('fast',.203,True),('steady',.203,False),('slow',1.125,False)]:
            with self.subTest(name=name):
                mark = {}; self.proc.stdin.write.reset_mock(); self.proc.returncode = None
                self.proc.stdout.readline.side_effect = io.BytesIO(b'^ 10 1080 2340 255\n$ 255\n').readline
                def reference(adb,ref,expires):
                    now[0] += .45; ref.write_bytes(self.raw); mark['returned'] = now[0]
                def solve(*args,**kw):
                    reply = real_run(*args,**kw); now[0] += duration; return reply
                def gate(adb,deadline):
                    mark['start'] = now[0]; now[0] += .300
                    if changing and mark['start'] >= mark['returned']+.800:
                        frame = self.frame.copy(); drag.board(frame)[:90,:90] ^= 255
                        return cv2.cvtColor(frame,cv2.COLOR_BGR2RGB).tobytes()
                    return self.raw
                with patch.object(drag,'capture_reference',reference), patch.object(spin_one.subprocess,'run',solve), \
                     patch.object(drag,'capture_raw',gate):
                    code = spin_one.run(self.run,name,['--beam=10','--max-path=3'])
                self.assertEqual(code,1 if changing else 0)
                self.assertAlmostEqual(mark['start']-mark['returned'],max(.8,duration))
                if changing: self.proc.stdin.write.assert_not_called()
                else: self.assertEqual(sum(c.args[0].startswith(b'd ') for c in self.proc.stdin.write.call_args_list),1)

    def test_single_spin_changed_start_is_refused_inside_final_gate(self):
        live = self.frame.copy(); tiles = turn.tiles(drag.board(live)); center = np.s_[24:66,24:66]
        tiles[0][center] = tiles[2][center]  # Light to Water, below the tolerant pixel threshold.
        self.assertEqual(drag.changed_cells(drag.board(self.frame),drag.board(live)),[])
        result = subprocess.run([which('node'),str(turn.PHONE/'autospin.js'),'--turn-frame','--dry','--inspect-cells'],
                                input=turn.frame_input(live),capture_output=True,timeout=120,check=True)
        self.assertIn(b'ORDINARY_CELLS=Water,',result.stdout)
        self.stream(); now = [0.0]; self.mock(drag.time,'monotonic',side_effect=lambda:now[0])
        self.sleep.side_effect = lambda t: now.__setitem__(0,now[0]+t)
        drag.capture_raw.return_value = cv2.cvtColor(live,cv2.COLOR_BGR2RGB).tobytes()
        self.mock(drag,'capture_reference',side_effect=lambda adb,ref,*args: ref.write_bytes(self.raw))
        def solve(*args,stdout,**kw): stdout.write(self.text.encode()); return Mock(returncode=0)
        self.mock(spin_one.subprocess,'run',side_effect=solve)
        self.assertEqual(spin_one.run(self.run,'changed',[]),1); self.proc.stdin.write.assert_not_called()
        self.assertIn('down_attempted=False',(self.run/'actions.log').read_text())

    def test_stalled_first_move_releases_once_and_never_resumes(self):
        self.stream(); now = [0.0]; self.mock(drag.time,'monotonic',side_effect=lambda:now[0])
        def write(data):
            if data.startswith(b'm '): now[0] += 181
            return len(data)
        self.proc.stdin.write.side_effect = write
        ref = self.run/'ref.raw'; ref.write_bytes(self.raw); plan = self.run/'plan.log'; plan.write_text(self.text)
        self.assertEqual(drag.main([self.run,ref,plan]),3)
        self.assertEqual([c.args[0][:1] for c in self.proc.stdin.write.call_args_list],[b'd',b'm',b'u'])
        self.start.assert_called_once(); self.proc.stdin.close.assert_called_once(); drag.observe_board.assert_not_called()

    def test_planning_and_movement_share_one_deadline(self):
        self.stream(); now = [0.0]; self.mock(drag.time,'monotonic',side_effect=lambda:now[0])
        self.mock(drag,'capture_reference',side_effect=lambda adb,ref,expires: ref.write_bytes(self.raw))
        def solve(*args,stdout,timeout,**kw):
            self.assertEqual(timeout,180); now[0] = 170.0
            stdout.write(self.text.encode()); return Mock(returncode=0)
        self.mock(spin_one.subprocess,'run',side_effect=solve)
        # Each mock write finishes within one second, but the whole route cannot finish before 180.
        def write(data): now[0] += .6; return len(data)
        self.proc.stdin.write.side_effect = write
        self.assertEqual(spin_one.run(self.run,'shared-limit',[]),3)
        packets = [c.args[0][:1] for c in self.proc.stdin.write.call_args_list]
        self.assertEqual((packets[0],packets[-1]),(b'd',b'u')); self.assertLess(packets.count(b'm'),24)
        drag.observe_board.assert_not_called(); self.start.assert_called_once()

    def test_late_release_cannot_confirm_even_after_last_move(self):
        self.stream(); now = [0.0]; self.mock(drag.time,'monotonic',side_effect=lambda:now[0])
        def write(data):
            if data.startswith(b'u '): now[0] += 2.0
            return len(data)
        self.proc.stdin.write.side_effect = write; attempt = drag.Attempt()
        with self.assertRaises(TimeoutError): self.send(None,'late-up',attempt)
        self.assertEqual(attempt.exit_code(),3); self.start.assert_called_once(); drag.observe_board.assert_not_called()
        self.assertEqual([c.args[0][:1] for c in self.proc.stdin.write.call_args_list].count(b'u'),1)

    def test_cannot_set_nonblocking_mode_refuses_before_down(self):
        self.stream(); drag.nonblocking_input.side_effect = OSError('unsupported pipe')
        attempt = drag.Attempt()
        with self.assertRaisesRegex(OSError,'unsupported pipe'): self.send(None,'unsupported',attempt)
        self.assertEqual(attempt.exit_code(),1); self.proc.stdin.write.assert_not_called(); self.proc.stdin.close.assert_called_once()

    def test_full_local_pipe_does_not_wait_for_reader(self):
        # Real unbuffered OS pipe. The local Python child never reads stdin. No ADB.
        # Work order 60: no stopwatch. The child sleeps far longer than any run and never reads. A write that waited for the reader would
        # block for ever (the runner's file timeout would stop it); a non-blocking write fills the pipe and raises OSError at once.
        # Review 60 round 1: the write loop runs in a thread that must finish within 60 s. A blocking write never finishes; killing the child
        # afterwards would turn it into an OSError that assertRaises accepts, so the test looks at the thread BEFORE it kills the child.
        outcome = []
        with subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(600)'],stdin=subprocess.PIPE,bufsize=0) as p:
            try:
                drag.nonblocking_input(p.stdin)
                def fill():
                    try:
                        for _ in range(8192): drag.write_packet(p.stdin,b'x'*512)
                        outcome.append('wrote everything')
                    except OSError as error:
                        outcome.append(error)
                writer = Thread(target=fill, daemon=True); writer.start(); writer.join(60)
                finished = not writer.is_alive()
                self.assertIsNone(p.poll())   # the child is still alive and still not reading
            finally: p.kill()
        writer.join(10)
        self.assertTrue(finished, 'the write waited for the reader')
        self.assertEqual(len(outcome), 1)
        self.assertIsInstance(outcome[0], OSError)   # the full pipe was refused, not written

    def test_fast_hold_schedule_rests_on_the_final_cell_only(self):
        fast, hold, cons = tp.FAST, tp.FAST_HOLD, tp.CONSERVATIVE
        self.assertEqual((hold.steps, hold.pause_ms, hold.dwell, hold.end_hold), (4, 8, 1, 6))
        self.assertEqual(cons.end_hold, 0); self.assertEqual(tp.selected().name, 'conservative')
        for path in (PATH, [(2, 0), (1, 0)]):
            a, b = list(tp.points(path, fast)), list(tp.points(path, hold))
            self.assertEqual(b[:len(a)], a)  # same route up to the normal last point
            self.assertEqual(len(b), len(a) + 6); self.assertEqual(set(b[len(a)-1:]), {a[-1]})
        # fast and conservative are unchanged: 9 and 24 move packets for PATH (plus the DOWN point)
        self.assertEqual((len(list(tp.points(PATH, fast))), len(list(tp.points(PATH, cons)))), (10, 25))
        with patch.dict(os.environ, TOS_DRAG_PROFILE='fast-hold'): self.assertEqual(tp.selected(), hold)
        with self.assertRaises(ValueError): tp.Profile('x', 4, 8, 1, 13)
        self.assertEqual(tp.Profile('custom:7:10:2', 7, 10, 2).end_hold, 0)

    def test_timing_and_release_board_are_offline(self):
        plan = self.run/'route.log'; plan.write_text(self.text); rows = self.run/'observed.txt'
        self.mock(drag,'adb_command',side_effect=AssertionError('Offline report'))
        out = io.StringIO()
        with redirect_stdout(out): self.assertEqual(drag.main(['--route-timing',plan]),0)
        a,b,c,d = map(json.loads,out.getvalue().splitlines())
        self.assertEqual([(i['move_packets'],i['total_packets'],i['scheduled_ms']) for i in (a,b,c,d)],
                         [(24,26,360),(9,11,72),(15,17,120),(14,16,368)])  # wifi-hold: 14 x 12 ms and a 200 ms rest
        self.assertEqual([i['profile'] for i in (a,b,c,d)],['conservative','fast','fast-hold','wifi-hold'])
        self.assertEqual([i['selected'] for i in (a,b,c,d)],[True,False,False,False])  # TOS_DRAG_PROFILE=conservative
        self.assertIn('explicit',a['why'])
        grid = list(turn.PLAIN); grid[0],grid[1],grid[7] = grid[1],grid[7],grid[0]
        predicted = [''.join(grid[i:i+6]) for i in range(0,30,6)]; self.assertEqual(a['predicted_release_rows'],predicted)
        with redirect_stdout(io.StringIO()):
            for observed, code in [(predicted,0), (['w'*6]*5,2)]:
                rows.write_text('\n'.join(observed)); self.assertEqual(drag.main(['--route-timing',plan,'--observed-board',rows]),code)

    def test_spin_dry_plan_and_gate_share_one_capture(self):
        self.mock(drag, 'capture_reference', side_effect=lambda adb,ref,deadline: ref.write_bytes(self.raw))
        dispatch = self.mock(drag,'execute_plan',return_value=3)
        # Fake clock: real solver time under machine load must not change the interval checks.
        now = [100.0]; self.mock(drag.time,'monotonic',side_effect=lambda:now[0])
        self.mock(drag.time,'sleep',side_effect=lambda t: now.__setitem__(0,now[0]+t))
        # Use the real offline Node solver for both calls, including start and end constraints.
        flags=['--beam=100','--max-path=12','--start=0,0','--end=1,1','--no-final']
        self.assertEqual(spin_one.run(self.run,'preview',flags+['--dry']),0); dispatch.assert_not_called()
        self.assertEqual(spin_one.run(self.run,'live',flags),3); dispatch.assert_called_once()
        adb,folder,ref,log,path,before = dispatch.call_args.args
        self.assertEqual(adb,ADB); self.assertEqual((path[0],path[-1]),((0,0),(1,1)))
        self.assertEqual(ref.read_bytes(),self.raw); self.assertTrue(np.array_equal(before,drag.board(self.frame)))
        self.assertTrue(log.read_text().strip().endswith('[TOS] DRY_RUN=1 (no touch sent)'))

    def test_spin_with_shielded_runes_needs_the_decision_of_the_wave_before_the_solver_runs(self):
        """Work order 74: glass shields on the board and no --shield-rule: spin_one stops with plan_handoff:shield_decision, the solver is never called.
        With the flag the solver gets the rule and the shield marks (`d@`)."""
        marks = {(2, 2): 'd@', (4, 0): 'd@'}
        self.mock(turn, 'shield_marks', return_value=(marks, ['cell 2,2: glass shield (test)', 'cell 4,0: glass shield (test)']))
        self.mock(drag, 'capture_reference', side_effect=lambda adb,ref,deadline: ref.write_bytes(self.raw))
        solve = self.mock(spin_one.subprocess, 'run')
        with self.assertRaises(turn.Stop) as caught:
            spin_one.run(self.run, 'silent', ['--beam=10'])
        self.assertTrue(str(caught.exception).startswith('plan_handoff:shield_decision: shielded runes at 4,0 2,2.'), str(caught.exception))
        self.assertIn('enemy skill', str(caught.exception))
        solve.assert_not_called()
        commands = []
        def reply(cmd, *_, stdout, **kw): commands.append(cmd); stdout.write(self.text.encode()); return Mock(returncode=0)
        solve.side_effect = reply
        self.assertEqual(spin_one.run(self.run, 'decided', ['--beam=10', '--max-path=3', '--shield-rule=keep:2', '--dry']), 0)
        self.assertEqual(len(commands), 1)
        self.assertIn('--shield-rule=keep:2', commands[0])
        self.assertIn('--mark-cells=2,2:d@+4,0:d@', commands[0])
        self.assertIn('glass shield', (self.run / 'actions.log').read_text(encoding='utf-8'))

    def test_refused_solver_cannot_dispatch(self):
        self.mock(drag, 'capture_reference', side_effect=lambda adb,ref,deadline: ref.write_bytes(self.raw))
        dispatch = self.mock(drag,'execute_plan'); solve = self.mock(spin_one.subprocess,'run')
        for i,(rc,text) in enumerate([(0,self.text.replace('DRY_RUN=1','SPIN=done')), (0,'MISS\n'+self.text), (7,self.text)]):
            def reply(*_, stdout, **kw): stdout.write(text.encode()); return Mock(returncode=rc)
            solve.side_effect=reply
            if rc: self.assertEqual(spin_one.run(self.run,f't{i}',[]),1)
            else:
                with self.assertRaises(turn.Stop): spin_one.run(self.run,f't{i}',[])
        dispatch.assert_not_called()

    def test_legacy_capture_and_touch_require_one_verified_serial(self):
        trace = self.run/'calls'; hook = self.run/'stub.cjs'
        hook.write_text('''const cp=require('child_process'),fs=require('fs');
function calls(cmd,args,kind) {
  fs.appendFileSync(process.env.MOCK_TRACE, JSON.stringify([cmd,args,process.env.ANDROID_SERIAL,kind])+'\\n');
  if ([cmd,...args].join(' ').includes('get-serialno')) return process.env.MOCK_ID+'\\n';
  throw Error('mock stop');
}
cp.execSync=(cmd)=>calls(cmd,[],'sync'); cp.execFileSync=(cmd,args)=>calls(cmd,args,'sync');
cp.spawn=(cmd,args)=>calls(cmd,args,'spawn');''')
        board = turn.HERE/'fixtures/freeze-archive/703-board.txt'
        def run(serial,android,reported,opts):
            trace.unlink(missing_ok=True)
            r = subprocess.run([which('node'),'--require',str(hook),str(turn.PHONE/'autospin.js'),'--legacy-live',*opts],
                               cwd=self.run,env={**os.environ,'PATH':str(self.run),'TOS_SERIAL':serial,'ANDROID_SERIAL':android,
                                                 'MOCK_ID':reported,'MOCK_TRACE':str(trace)},capture_output=True,timeout=120)
            self.assertNotEqual(r.returncode,0)
            return [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []
        for s,a in [('', ''),('-s other',''),('mock-usb','wrong-device')]:
            self.assertEqual(run(s,a,'mock-usb',[]),[])
        calls = run('mock-usb','','other',[]); self.assertEqual(len(calls),1); self.assertIn('get-serialno',str(calls))
        for args,marker in [([], 'screencap'), (['--board',str(board),'--after-spin-kill'], 'MaaTouch.App')]:
            calls = run('mock-usb','','mock-usb',args); self.assertIn(marker,str(calls)); self.assertIn('get-serialno',str(calls[0]))
            self.assertTrue(all(env=='mock-usb' for _,_,env,_ in calls),calls)
            if marker == 'MaaTouch.App':
                self.assertEqual(calls[-1][3],'spawn'); self.assertEqual(calls[-1][1][:2],['-s','mock-usb'])

    def test_node_live_requires_explicit_manual_opt_in(self):
        for options in [[], ['--check','--after-spin-kill']]:
            result=subprocess.run([which('node'),str(turn.PHONE/'autospin.js'),*options],capture_output=True,
                                  env={**os.environ, 'PATH':str(self.run)}, cwd=self.run, timeout=120)
            self.assertNotEqual(result.returncode,0); self.assertIn(b'Manual use requires --legacy-live',result.stderr)


if __name__ == '__main__': unittest.main()
