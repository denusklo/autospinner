"""Offline Wi-Fi observation with archived screens. No ADB or touch process is started."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
from shutil import which
import struct
import subprocess
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import drag
import ocr_cache
import turn
from test_guards import Clock

ocr_cache.install()  # OCR model output replayed from fixtures/ocr-cache.json

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE / 'screenshots')  # a worktree has no screenshots: set TOS_SHOTS
ARENA = SHOTS / 'relics-20261204-1121/arena'
WIFI = ['adb', '-s', '192.0.2.1:5555']
HP = (311521, 315000)


def rgb(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()


def png(frame):
    ok, buf = cv2.imencode('.png', frame)
    assert ok
    return buf.tobytes()


class WifiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name)

    def shell(self, script, check=True, extra_setup=''):
        # Exercise the production byte offsets, length checks, hash replies and cleanup in Bash.
        # Only the capture commands, Android path and capture timeout are fixtures.
        setup = '''mktemp() { case "$*" in
        '-d /data/local/tmp/tos-observe-XXXXXXXX') command mktemp -d ./scratch-XXXXXXXX;; *) return 1;; esac; }
        screencap() { command cat native; }
        screenrecord() { command cat recorder; }
        timeout() { [ "$1" = 4 ] && shift && "$@"; }
        '''
        return subprocess.run([which('bash'), '--noprofile', '--norc', '-c', setup + extra_setup + '\n' + script],
                              cwd=self.run, capture_output=True, check=check, timeout=120,   # a hang guard only: the verdict never depends on the speed (work order 60)
                              env={**os.environ, 'BASH_ENV': ''})

    def native_reply(self, native, header):
        rgba = cv2.cvtColor(native, cv2.COLOR_BGR2RGBA)
        (self.run/'native').write_bytes(header + rgba.tobytes())
        reply = self.shell(drag.BOARD_PROBE).stdout
        self.assertEqual(list(self.run.glob('scratch-*')), [])
        return reply

    def slow_episode4(self, change_at, *, flicker=False):
        scene = SHOTS/'enota4-20261203-001504'
        original = cv2.imread(str(scene/'pz.png')); gate_digest = drag.png_board_digest(original)
        before = drag.board(drag.fast_png(original))
        native = cv2.imread(str(scene/'after-pz.png'))
        other_hud = native.copy(); other_hud[:200] ^= 255
        header = struct.pack('<IIII', 1080, 2340, 1, 1)
        proof = self.native_reply(other_hud, header)
        self.assertEqual(proof, self.native_reply(native, header))
        clock = Clock(); clock.sleep(0.50)  # Stream close and cleanup used part of the eight seconds.
        downloads = []; probes = []; full = (scene/'after-pz.png').read_bytes()
        def read(cmd, timeout):
            self.assertLessEqual(timeout, 8 - clock.now)
            if cmd == WIFI + ['exec-out', drag.BOARD_PROBE]:
                start = clock.now; probes.append(start); clock.sleep(min(.05, timeout))
                if start < change_at or flicker and 6.55 <= start < 7.15:
                    return header + gate_digest
                return proof
            self.assertEqual(cmd, WIFI + ['exec-out', 'screencap', '-p'])
            downloads.append(clock.now)
            if timeout <= 5.9:
                clock.sleep(timeout); raise subprocess.TimeoutExpired(cmd, timeout)
            clock.sleep(5.9); return full
        a = drag.Attempt(down=True)
        with patch.object(drag, 'time', clock), patch.object(drag, 'capture_ready', side_effect=lambda *_: clock.sleep(.09)), \
             patch.object(drag, 'ThreadPoolExecutor', clock.png_worker), patch.object(drag.sp, 'check_output', read):
            if flicker:
                with self.assertRaises((drag.ObservationExpired, subprocess.TimeoutExpired)):
                    drag.observe_board(WIFI, before, (), a, 8, png_before=before, native_before=gate_digest)
                self.assertEqual(a.exit_code(), 3)
                self.assertEqual(len(downloads), 1)
                self.assertTrue(any(downloads[0] < 6.55 <= p < 7.15 < downloads[0] + 5.9 for p in probes))
                self.assertLess(a.stable_s, 1); return
            drag.observe_board(WIFI, before, (), a, 8, png_before=before, native_before=gate_digest)
        self.assertEqual((a.exit_code(), len(downloads)), (0, 1))
        candidate = next(p for p in probes if p >= change_at)
        self.assertAlmostEqual(downloads[0] - candidate, .05 + .09)
        in_flight = [p for p in probes if downloads[0] < p < downloads[0] + 5.9]
        self.assertGreaterEqual(in_flight[-1] - (in_flight[0] + .05), 1)
        self.assertGreaterEqual(a.stable_s, 1)
        self.assertLess(clock.now, 8); self.assertEqual(a.last_raw, rgb(drag.fast_png(native)))

    def test_slow_episode4_png_is_bound_to_fresh_native_board(self): self.slow_episode4(0)
    def test_delayed_change_with_slow_transfer(self): self.slow_episode4(1.50)
    def test_late_flicker_during_transfer_restarts_stability(self): self.slow_episode4(1.50, flicker=True)

    def test_mismatched_png_cannot_lend_its_interval_to_the_next_download(self):
        scene = SHOTS/'enota4-20261203-001504'
        gate = cv2.imread(str(scene/'pz.png')); before = drag.board(drag.fast_png(gate))
        changed = cv2.imread(str(scene/'after-pz.png')); digest = drag.png_board_digest(changed)
        clock = Clock(); clock.sleep(6); a = drag.Attempt(down=True); replies = iter([gate, changed])
        def capture(*_):
            frame = next(replies)
            if frame is gate: clock.sleep(1.2)
            return frame
        with patch.object(drag, 'time', clock), patch.object(drag, 'ThreadPoolExecutor', clock.png_worker), \
             patch.object(drag, 'capture_ready'), patch.object(drag, 'native_board_digest', return_value=digest), \
             patch.object(drag, 'capture_png', side_effect=capture), self.assertRaises(drag.ObservationExpired):
            drag.observe_board(WIFI, before, (), a, 8, png_before=before, native_before=drag.png_board_digest(gate))
        self.assertEqual(a.exit_code(), 3); self.assertEqual(clock.now, 8)

    def test_png_worker_does_not_block_native_probe(self):
        scene = SHOTS/'enota4-20261203-001504'
        native = cv2.imread(str(scene/'after-pz.png')); digest = drag.png_board_digest(native)
        gate = cv2.imread(str(scene/'pz.png')); before = drag.board(drag.fast_png(gate))
        downloading, polled = Event(), Event()
        def transfer(*_):
            downloading.set()
            self.assertTrue(polled.wait(4), 'No fresh probe while the PNG request was open')
            return native
        def probe(*_):
            if downloading.is_set(): polled.set()
            return digest
        a = drag.Attempt(down=True)
        with patch.object(drag, 'capture_png', side_effect=transfer) as captured, patch.object(drag, 'capture_ready'), \
             patch.object(drag, 'native_board_digest', side_effect=probe):
            drag.observe_board(WIFI, before, (), a, drag.time.monotonic() + 8,
                               png_before=before, native_before=drag.png_board_digest(gate))
        captured.assert_called_once(); self.assertTrue(polled.is_set()); self.assertEqual(a.exit_code(), 0)
        self.assertGreaterEqual(a.stable_s, 1)

    def intermediate_board_case(self, transfer_seconds):
        """Work order 37: a transfer of an intermediate board must not hold up the final board."""
        scene = SHOTS/'enota4-20261203-001504'
        gate = cv2.imread(str(scene/'pz.png')); final = cv2.imread(str(scene/'after-pz.png'))
        before = drag.board(drag.fast_png(gate))
        middle = gate.copy(); middle[1240:1420, 0:180] = final[1240:1420, 0:180]  # first cell only
        digests = [drag.png_board_digest(x) for x in (gate, middle, final)]
        self.assertEqual(len(set(digests)), 3)
        header = struct.pack('<IIII', 1080, 2340, 1, 1)
        clock = Clock(); clock.sleep(0.50)
        MIDDLE_FROM, FINAL_FROM = 0.70, 1.20
        downloads = []
        def board_at(t): return gate if t < MIDDLE_FROM else middle if t < FINAL_FROM else final
        def read(cmd, timeout):
            self.assertLessEqual(timeout, 8 - clock.now)
            if cmd == WIFI + ['exec-out', drag.BOARD_PROBE]:
                start = clock.now; clock.sleep(min(.05, timeout))
                return header + drag.png_board_digest(board_at(start))
            self.assertEqual(cmd, WIFI + ['exec-out', 'screencap', '-p'])
            downloads.append(clock.now)
            frame = board_at(clock.now)  # the capture happens when the request starts
            if timeout < transfer_seconds:
                clock.sleep(timeout); raise subprocess.TimeoutExpired(cmd, timeout)
            clock.sleep(transfer_seconds); return png(frame)
        a = drag.Attempt(down=True)
        with patch.object(drag, 'time', clock), patch.object(drag, 'capture_ready', side_effect=lambda *_: clock.sleep(.09)),              patch.object(drag, 'ThreadPoolExecutor', clock.png_worker), patch.object(drag.sp, 'check_output', read):
            drag.observe_board(WIFI, before, (), a, 8, png_before=before, native_before=digests[0])
        self.assertEqual(a.exit_code(), 0)
        self.assertLess(clock.now, 8)
        self.assertEqual(len(downloads), 2)               # one per board, both started early
        self.assertGreaterEqual(a.stable_s, 1)
        self.assertEqual(a.last_raw, rgb(drag.fast_png(final)))

    def test_intermediate_board_transfer_does_not_block_the_final_board(self): self.intermediate_board_case(5.9)
    def test_intermediate_board_with_a_faster_link(self): self.intermediate_board_case(5.0)

    def test_at_most_two_transfers_run_at_once(self):
        scene = SHOTS/'enota4-20261203-001504'
        gate = cv2.imread(str(scene/'pz.png')); final = cv2.imread(str(scene/'after-pz.png'))
        before = drag.board(drag.fast_png(gate)); clock = Clock(); clock.sleep(6)
        boards = [gate.copy() for _ in range(4)]
        for n, frame in enumerate(boards): frame[1240:1240+30*(n+1), 0:180] = final[1240:1240+30*(n+1), 0:180]
        steps = iter(drag.png_board_digest(x) for x in boards * 3)
        a = drag.Attempt(down=True)
        with patch.object(drag, 'time', clock), patch.object(drag, 'ThreadPoolExecutor', clock.png_worker),              patch.object(drag, 'capture_ready'), patch.object(drag, 'native_board_digest', side_effect=lambda *_: next(steps)),              patch.object(drag, 'capture_png', side_effect=lambda *_: (clock.sleep(5), gate)[1]) as captured,              self.assertRaises(drag.ObservationExpired):
            drag.observe_board(WIFI, before, (), a, 8, png_before=before, native_before=drag.png_board_digest(gate))
        self.assertLessEqual(captured.call_count, 2)

    def test_invalid_native_proof_refuses(self):
        path = self.run/'native'; path.write_bytes(bytes(drag.NATIVE_BYTES + 11))
        reply = self.shell(drag.BOARD_PROBE, check=False)
        self.assertNotEqual(reply.returncode, 0); self.assertFalse(reply.stdout)
        self.assertEqual(list(self.run.glob('scratch-*')), [])
        for header in ((2340,1080,1,1), (1080,2340,2,1), (1080,2340,1,2), (1080,2340,1,1)):
            data = struct.pack('<IIII', *header) + b'0' * (63 if header == (1080,2340,1,1) else 64)
            with patch.object(drag.sp, 'check_output', return_value=data), self.assertRaises(ValueError):
                drag.native_board_digest(WIFI, None)

    def test_incomplete_native_board_never_supplies_a_digest(self):
        path = self.run/'native'
        data = struct.pack('<IIII',1080,2340,1,1) + bytes(drag.NATIVE_BYTES)
        for name, capture, setup in [('truncated by one pixel', data[:-4], ''),
                                     ('empty board slice', data, 'tail() { :; }'),
                                     ('short board slice', data, "tail() { printf x; }")]:
            with self.subTest(name=name):
                path.write_bytes(capture)
                reply = self.shell(drag.BOARD_PROBE, check=False, extra_setup=setup)
                self.assertNotEqual(reply.returncode,0)
                self.assertEqual(list(self.run.glob('scratch-*')), [])
                with patch.object(drag.sp, 'check_output', return_value=reply.stdout), self.assertRaises(ValueError):
                    drag.native_board_digest(WIFI,None)

    def test_unsupported_layout_refused_before_touch(self):
        frame = cv2.imread(str(ARENA/'a1light.png'))
        a = drag.Attempt(); stream = Mock(); stream.stdin.write.side_effect = AssertionError('touch')
        @contextmanager
        def touch(*args): yield stream
        def read(cmd, timeout):
            self.assertEqual(cmd, WIFI + ['exec-out',drag.BOARD_PROBE])
            return struct.pack('<III',1080,2340,1) + b'0'*64
        with patch.dict(os.environ,TOS_DRAG_OBSERVER='auto'), patch.object(drag,'device_ready'), \
             patch.object(drag,'capture_ready'), patch.object(drag,'capture_png',return_value=frame), \
             patch.object(drag,'maatouch_stream',touch), patch.object(drag.sp,'check_output',read), \
             self.assertRaisesRegex(ValueError,'native board digest'):
            drag.send_once(WIFI,[(0,0),(1,0)],drag.board(drag.fast_png(frame)),self.run/'gate.raw',a)
        self.assertEqual(a.exit_code(),1); stream.stdin.write.assert_not_called()

    def test_png_must_end_at_the_first_iend(self):
        scene = SHOTS/'enota4-20261203-001504'
        changed = (scene/'after-pz.png').read_bytes(); original = (scene/'pz.png').read_bytes()
        for bad in (changed + original, changed + changed[-12:]):
            with patch.object(drag.sp, 'check_output', return_value=bad), self.assertRaises(ValueError):
                drag.capture_png(WIFI,None)

    def test_recorder_protocol_checks_entire_fresh_frame(self):
        previous = (ARENA/'drag-gate-1796359398999076900.raw').read_bytes()
        path = self.run/'recorder'; replies = []
        def execute(cmd, timeout):
            self.assertEqual(cmd[:4], WIFI + ['exec-out'])
            reply = self.shell(cmd[-1], check=False).stdout; replies.append(reply); return reply
        with patch.object(drag.sp, 'check_output', execute):
            path.write_bytes(previous)
            self.assertEqual(drag.recorder_sample(WIFI, None, previous), previous)
            self.assertEqual(replies[-1], b'=' + sha256(previous).hexdigest().encode())
            transient = bytearray(previous); transient[0] ^= 1; path.write_bytes(transient)
            self.assertEqual(drag.recorder_sample(WIFI, None, previous), transient)
            self.assertEqual(replies[-1], b'F' + transient)
            path.write_bytes(previous[:-1])
            with self.assertRaises(ValueError): drag.recorder_sample(WIFI, None, previous)
        self.assertEqual(list(self.run.glob('scratch-*')), [])

    def callback_case(self, transient):
        native = cv2.imread(str(ARENA/'a1light.png')); ref = cv2.imread(str(ARENA/'light2-ref.png'))
        recorder = (ARENA/'drag-gate-1796359398999076900.raw').read_bytes()
        before = ref.copy(); drag.board(before)[:90,:90] ^= 255
        png_before = cv2.resize(before, (1080,2340), interpolation=cv2.INTER_NEAREST)
        wrong = drag.fast_png(native)
        self.assertTrue(np.any(ref[1070:] != wrong[1070:]))
        self.assertTrue(np.array_equal(ref[1070:], drag.raw_frame(recorder)[1070:]))
        changed_hud = bytearray(recorder); changed_hud[(600*540+20)*3] ^= 1
        frames = [recorder, bytes(changed_hud), recorder] if transient else [recorder]
        a = drag.Attempt(); clock = Clock(); post = turn.PostSamples(); delivered = []
        header = struct.pack('<IIII',1080,2340,1,1)
        probe = header + drag.png_board_digest(native)
        stream = Mock(returncode=0); stream.stdin.write.side_effect = len
        @contextmanager
        def touch(*args): yield stream
        def read(cmd, timeout):
            self.assertEqual(cmd[:4], WIFI + ['exec-out'])
            if cmd[4:] == ['screencap', '-p']:
                return png(native if a.down else png_before)
            if cmd[-1] == drag.BOARD_PROBE:
                clock.sleep(.05); return probe if a.down else header + drag.png_board_digest(png_before)
            if not a.down:
                self.assertEqual(cmd[-1], drag.FRAME_COMMAND); return rgb(before)
            i = len(delivered); raw = frames[min(i,len(frames)-1)]; delivered.append(raw)
            if i == 0:
                self.assertEqual(cmd[-1], drag.FRAME_COMMAND); clock.sleep(.8 if transient else 5.9); return raw
            self.assertIn(drag.RAW_COMMAND, cmd[-1]); h = sha256(raw).hexdigest()
            clock.sleep(.05)
            return b'=' + h.encode() if h in cmd[-1] else b'F' + raw
        with patch.dict(os.environ, TOS_DRAG_OBSERVER='auto', TOS_DRAG_SCHEDULE='host'), patch.object(drag, 'time', clock), \
             patch.object(drag, 'device_ready'), patch.object(drag, 'capture_ready'), \
             patch.object(drag, 'maatouch_stream', touch), patch.object(drag.sp, 'check_output', read), patch.object(drag, 'take_frame', read):
            drag.send_once(WIFI, [(0,0),(1,0)], drag.board(before), self.run/'gate.raw', a,
                           log=lambda *_: None, post_sample=post.add)
        self.assertEqual(a.exit_code(), 0); self.assertEqual(post.count, len(delivered))
        self.assertEqual(list(post.frames), list(dict.fromkeys(delivered)))
        self.assertEqual(a.last_raw, recorder)
        packets = [c.args[0] for c in stream.stdin.write.call_args_list]
        self.assertEqual((sum(p.startswith(b'd ') for p in packets), packets.count(b'u 0\nc\n')), (1,1))
        args = turn.options([str(self.run),'--wave-ref',str(ARENA/'light2-ref.png')])
        reader = turn.screen.engine(); gallery = turn.atlas(); record = {}; event = self.run/'event.png'
        if transient:
            with self.assertRaisesRegex(turn.Stop, 'post_release:hp_hud_changed'):
                post.inspect(reader,args,ref,record,event,gallery,ref_hp=HP)
            self.assertEqual(record['post_event']['sample'],2)
            self.assertTrue(np.array_equal(cv2.imread(str(event)),drag.raw_frame(bytes(changed_hud))))
        else:
            bad = turn.PostSamples(); bad.add(rgb(wrong))
            with self.assertRaisesRegex(turn.Stop, 'post_release:hp_hud_changed'):
                bad.inspect(reader,args,ref,{},event,gallery,ref_hp=HP)
            self.assertEqual(post.inspect(reader,args,ref,record,event,gallery,ref_hp=HP), 'battle')
            self.assertEqual(len(record['post_layout']),30)

    def test_native_flicker_can_veto_stable_recorder(self):
        raw = (ARENA/'drag-gate-1796359398999076900.raw').read_bytes()
        before = drag.board(drag.raw_frame(raw)).copy(); before[:90,:90] ^= 255
        clock = Clock(); a = drag.Attempt(down=True); post = turn.PostSamples()
        def probe(*_): return b'0'*64 if post.count % 2 else b'1'*64
        with patch.object(drag, 'time', clock), patch.object(drag, 'capture_ready'), \
             patch.object(drag, 'native_board_digest', side_effect=probe), \
             patch.object(drag, 'recorder_sample', return_value=raw) as captured, self.assertRaises(drag.ObservationExpired):
            drag.observe_board(WIFI, before, (), a, 8, post.add, png_before=before, native_before=b'2'*64)
        self.assertEqual((a.exit_code(), post.count), (3, captured.call_count))
        self.assertEqual(clock.now, 8)

    def test_archived_arena_callback_uses_recorder_pixels(self): self.callback_case(False)
    def test_transient_recorder_hud_change_still_stops(self): self.callback_case(True)


if __name__ == '__main__':
    unittest.main()
