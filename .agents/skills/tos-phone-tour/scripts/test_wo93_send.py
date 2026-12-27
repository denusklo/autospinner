"""Work order 93 round 2 (review 93 round 1, Medium): tests of the paths that no earlier test reached.

  - send_once with start_portrait: the stream is the lead of the finger (down on the portrait, straight down into the board), then the path; one contact at a time.
  - send_once with ignore: a change on an ignored cell passes the pre-touch comparison, the same change without it refuses.
  - execute_plan with --overlay: the veto refuses a live frame that no longer shows the overlay; a plan whose route or first batch uses a cell that the overlay hides is refused before any
    touch (recorded plans of the main folder, skipped when they are not there).
  - the refusal of review 89 round 2 (M1): a capture on which the cell reader stopped (puzzle_outline_uncertain) on a badge board is refused with 'Capture again'.
No device, a fake clock and a recording stream (the rig of test_after_release_taps_88.py).
"""
from contextlib import ExitStack, contextmanager
import io
from pathlib import Path
import sys
import tempfile
import unittest
from collections import namedtuple
from unittest.mock import Mock, patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import marks
import replay93
import special_cells
from test_drag_transport import OK_STATS, USB, no_profile_env
from test_guards import Clock

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
PATH_TOP = [(3, 0), (3, 1), (2, 1)]


class Rig(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.run = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(no_profile_env())
        drag.CHECKED.clear()
        self.addCleanup(drag.CHECKED.clear)
        self.stack.enter_context(patch.object(drag, 'pacer_test', return_value=OK_STATS))
        self.stack.enter_context(patch.object(drag, 'read_touching_pointers', return_value=('ok', [])))
        self.frame = np.zeros((1170, 540, 3), np.uint8)
        from test_after_release_taps_88 import portrait_row
        import turn
        drag.board(self.frame)[:] = cv2.imread(str(turn.HERE / 'fixtures/turn-plain.png'))
        portrait_row(self.frame)

    def send(self, path, live=None, **kw):
        frame = self.frame if live is None else live
        raws = [cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()]
        clock, writes = Clock(), []
        stream = Mock(returncode=0)
        stream.stdin.write.side_effect = lambda data: (writes.append(bytes(data)), len(data))[1]

        @contextmanager
        def touch(*args):
            yield stream
        attempt = drag.Attempt()
        with ExitStack() as st:
            m = lambda obj, name, *new, **k: st.enter_context(patch.object(obj, name, *new, **k))   # noqa: E731
            m(drag, 'time', clock)
            m(drag, 'device_ready')
            m(drag, 'capture_ready')
            m(drag, 'capture_raw', side_effect=lambda *_: raws[0])
            m(drag, 'maatouch_stream', touch)
            m(drag, 'observe_board', side_effect=lambda a_, b, c, attempt_, *_, **k: setattr(attempt_, 'confirmed', True))
            m(drag, 'capture_png', side_effect=lambda *_: (clock.sleep(1.0), cv2.resize(frame, (1080, 2340)))[1])
            m(drag, 'native_board_digest', return_value=b'0' * 64)
            try:
                with patch('sys.stderr', io.StringIO()):
                    drag.send_once(USB, path, drag.board(self.frame), self.run / 'gate.raw', attempt, log=lambda *_: None, **kw)
                error = None
            except Exception as caught:   # noqa: BLE001
                error = caught
        return attempt, b''.join(writes).decode(), error

    def test_a_portrait_start_sends_the_lead_of_the_finger_then_the_path_one_contact_at_a_time(self):
        attempt, text, error = self.send(PATH_TOP, start_portrait=4)
        self.assertIsNone(error)
        lines = [line for line in text.splitlines() if line and line != 'c']
        self.assertEqual(lines[0], 'd 0 630 1090 100')   # down on the portrait of slot 4
        self.assertEqual(lines[1:5], [f'm 0 630 {y} 100' for y in (1125, 1160, 1195, 1230)])   # straight down into the board
        self.assertTrue(lines[5].startswith('m 0 630 13'))   # the centre of cell 3,0
        self.assertEqual(sum(line.startswith('d ') for line in lines), 1)   # one contact only
        self.assertEqual(lines[-1], 'u 0')
        self.assertEqual(attempt.exit_code(), 0)

    def test_without_the_option_the_stream_starts_on_the_board(self):
        _, text, error = self.send(PATH_TOP)
        self.assertIsNone(error)
        self.assertTrue(text.startswith('d 0 630 13'))

    def test_an_ignored_cell_may_change_before_the_touch_a_compared_cell_may_not(self):
        live = self.frame.copy()
        board = drag.board(live)
        board[90 * 4:90 * 5, 90 * 4:90 * 5] = 255 - board[90 * 4:90 * 5, 90 * 4:90 * 5]   # cell 4,4 inverted (far from the route)
        attempt, _, error = self.send(PATH_TOP, live=live)
        self.assertIsInstance(error, drag.GuardRefusal)
        self.assertIn('Board comparison refused', str(error))
        self.assertFalse(attempt.down)
        attempt, _, error = self.send(PATH_TOP, live=live, ignore=((4, 4),))
        self.assertIsNone(error)
        board = drag.board(live)
        board[90 * 1:90 * 2, 90 * 3:90 * 4] = 255 - board[90 * 1:90 * 2, 90 * 3:90 * 4]   # cell 3,1 is ON the route
        attempt, _, error = self.send(PATH_TOP, live=live, ignore=((4, 4),))
        self.assertIsInstance(error, drag.GuardRefusal)
        self.assertFalse(attempt.down)


@unittest.skipUnless(B is not None and (B / 'cd390.ref.raw').is_file() and (B / 'm372.ref.png').is_file(), 'the recordings of 2026-12-16 are not on this machine')
class ExecutePlan(unittest.TestCase):
    def run_plan(self, move, overlay, live_frames=()):
        """execute_plan with a stub PreTouch and send_once; returns (exit code, the log text, the frame_veto handed to send_once or None, its ignore)."""
        ref = B / f'cd{move[1:]}.ref.raw'
        plan = B / f'{move}.plan'
        text = plan.read_text(encoding='utf-8', errors='replace')
        path = drag.route(text)
        frame = replay93.frame_of(ref)
        seen = {}

        class Stub:
            def __init__(self, *a, **kw):
                self.reference, self.notes = frame, []

            def preflight(self):
                return None

            def veto(self, live):
                return None
        with tempfile.TemporaryDirectory() as tmp, patch.object(special_cells, 'PreTouch', Stub), patch.object(drag, 'touch_route_fits_move_time'), \
                patch.object(drag, 'send_once', side_effect=lambda *a, **k: seen.update(k)):
            code = drag.execute_plan(USB, Path(tmp), ref, plan, path, drag.board(frame), overlay=overlay)
            log = (Path(tmp) / 'actions.log').read_text(encoding='utf-8')
        return code, log, seen

    def test_the_veto_refuses_a_live_frame_that_no_longer_shows_the_overlay(self):
        code, log, seen = self.run_plan('m390', 'burn')   # burn: every cell of the route and of the first batch reads
        self.assertIn('frame_veto', seen, log)   # send_once was reached (the stub never touches, so the exit code is 1)
        self.assertTrue(seen['ignore'])
        self.assertIn('overlay burn recognised on the gate frame', log)
        veto = seen['frame_veto']
        veto(replay93.frame_of(B / 'drag-gate-1797422859211123800.raw'))   # the live capture of m390: fine
        with self.assertRaises(drag.GuardRefusal) as caught:
            veto(replay93.frame_of(B / 'm372.ref.png'))   # an ordinary board
        self.assertIn('no longer recognised', str(caught.exception))

    def test_a_route_cell_that_the_overlay_hides_refuses_before_any_touch(self):
        """Review 93 round 1 (H): a cell on the route that nothing can read would stand unchecked. Work order 104: m375's 5,2 and 3,3 read by the symbol now; m391's 0,2 0,3 5,3 lie under
        the flames of the burn columns (neither the hue nor the symbol names them)."""
        code, log, seen = self.run_plan('m391', 'burn')
        self.assertEqual(code, 1)
        self.assertNotIn('frame_veto', seen)   # send_once was never reached
        self.assertIn('hidden by the overlay', log)


Badges = namedtuple('Badges', 'accepted refused unsure')


class ReaderStopped(unittest.TestCase):
    def test_a_capture_on_which_the_reader_stopped_is_refused_on_a_badge_board(self):
        """Review 89 round 2 (M1), kept by work order 93: puzzle_outline_uncertain, no cell read, bracket cells known: 'Capture again'. Round 3 (L1): the same for a sure outline."""
        frame = np.full((1170, 540, 3), 90, np.uint8)
        found = marks.Marks(None, None, set())

        def badges(stop):
            pre = special_cells.PreTouch(None, review=Path('.'), plan_text='', badger=lambda f: Badges({}, {}, {}))
            pre.position_cells = {(0, 4)}
            with patch.dict(special_cells._ABORTS, {special_cells._frame_key(frame): stop}):
                return pre._badges(frame, found, set(), None)
        for stop in ('puzzle_outline_uncertain', 'puzzle_outline'):
            with self.subTest(stop):
                with self.assertRaises(special_cells.Refused) as caught:
                    badges(stop)
                self.assertIn(f'ABORT={stop}:', str(caught.exception))
                self.assertIn('Capture again', str(caught.exception))
        self.assertEqual(badges(None), set())   # the reader did not stop


if __name__ == '__main__':
    unittest.main()
