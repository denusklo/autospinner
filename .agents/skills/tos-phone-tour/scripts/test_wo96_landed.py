"""Work order 96, item 5 (issue #66): exit 3 although the move had landed. Replay-proven on the 25 uncertain drags of the 異空轉生 and 潛能解放 stages of 2026-12-17 (yz-1217: 24, pot-1217: 1).
The commander looked at the phone after every one of them and the turn had been played. NOT phone-proven: the first live drags after this change are the check (see REPORT, WO96).

The classification of the 25 cases (the audit lines of actions.log: samples N changed=True stable_s=0.000000 and the end of the exit-3 line):
  A. the board changed and went on changing until the window ended, the capture that was running was cut by the end of the window: 19 ("The observation window ended during a capture");
  B. the same, no stable board before the window ended ("No stable changed board within the observation window"): 5;
  C. the same, the window ended in the screen check ("Screen observation window expired"): 1.
  In all 25 the last frame (`.post.raw`) is a battle screen and differs from the frame before the move in 15 to 29 of the 30 cells; the board held still for 0 s.
Not in these logs: a result screen or a wave banner (work order 63 handles them: test_wo63.py) and a true unknown (no change, a dialog, a handful of cells).
The recordings are read from the main folder; the tests are skipped when they are not there.
"""
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch
import io

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import drag
import screen
import special_cells


def shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'yz-1217').is_dir()), None)


SHOTS = shots()
SKIP = unittest.skipIf(SHOTS is None, 'the recordings of 2026-12-17 (yz-1217) are not on this machine')
_reader = None


def reader():
    global _reader
    _reader = _reader or screen.engine()
    return _reader


def cases():
    """[(folder, gate name, samples, reason text)] of every uncertain drag of 2026-12-17 in yz-1217 and pot-1217 whose gate and post frames exist."""
    out = []
    for folder in ('yz-1217', 'pot-1217'):
        log = SHOTS / folder / 'actions.log'
        if not log.is_file():
            continue
        lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
        for i, line in enumerate(lines):
            if 'exit=3' not in line or 'drag-gate' not in line or 'ObservationExpired' not in line:
                continue
            gate = line.split('|')[1].strip()
            audit = [x for x in lines[max(0, i - 6):i] if gate in x and 'samples=' in x]
            m = re.search(r'samples=(\d+) changed=(\w+) stable_s=([\d.]+)', audit[-1]) if audit else None
            if m and m[2] == 'True' and (SHOTS / folder / gate).is_file() and (SHOTS / folder / gate.replace('.raw', '.post.raw')).is_file():
                out.append((folder, gate, int(m[1]), line.split('ObservationExpired:')[1].split('.')[0].strip()))
    return out


def attempt(samples=14, saw_change=True, stable_s=0.0):
    return drag.Attempt(down=True, samples=samples, saw_change=saw_change, stable_s=stable_s)


def frames(folder, gate):
    return (SHOTS / folder / gate).read_bytes(), (SHOTS / folder / gate.replace('.raw', '.post.raw')).read_bytes()


@SKIP
class Recorded(unittest.TestCase):
    def test_every_uncertain_drag_of_the_two_stages_is_recognised_as_played(self):
        """All 25: the last frame differs from the gate frame in at least DISSOLVE_MIN_CELLS cells (the cheap part of the rule). The whole rule, with the screen read, runs on one drag of
        each kind of exit-3 text and on the pot-1217 drag (reading a screen takes seconds: no test may take minutes)."""
        found = cases()
        self.assertGreaterEqual(len(found), 24, len(found))
        kinds = {}
        for folder, gate, samples, why in found:
            before, after = frames(folder, gate)
            n = len(drag.changed_cells(drag.board(drag.raw_frame(before)), drag.board(drag.raw_frame(after))))
            with self.subTest(gate=gate):
                self.assertGreaterEqual(n, drag.DISSOLVE_MIN_CELLS, n)
            kinds.setdefault(why, []).append((folder, gate, samples))
        self.assertEqual(set(kinds), {'The observation window ended during a capture', 'No stable changed board within the observation window', 'Screen observation window expired'}, set(kinds))
        chosen = [v[0] for v in kinds.values()] + [next(c for c in kinds['The observation window ended during a capture'] if c[0] == 'pot-1217')]
        for folder, gate, samples in chosen:
            before, after = frames(folder, gate)
            with self.subTest(gate=gate, whole_rule=True):
                reason = drag.dissolve_reason(before, after, attempt(samples), reader=reader())
                self.assertIsNotNone(reason)
                self.assertRegex(reason, r'differs from the frame before the move in \d+ of 30 cells')

    def test_the_reason_names_the_cells_and_the_samples(self):
        folder, gate, samples, _ = cases()[0]
        reason = drag.dissolve_reason(*frames(folder, gate), attempt(samples), reader=reader())
        self.assertIn(f'{samples} samples', reason)
        self.assertIn('no stable board', reason)


@SKIP
class NotEvidence(unittest.TestCase):
    """The true unknown stays exit 3."""
    def setUp(self):
        self.folder, self.gate, self.samples, _ = cases()[0]
        self.before, self.after = frames(self.folder, self.gate)

    def test_a_board_that_did_not_change_is_no_evidence(self):
        self.assertIsNone(drag.dissolve_reason(self.before, self.before, attempt(), reader=reader()))

    def test_a_handful_of_changed_cells_is_no_evidence(self):
        """A shimmer or a sparkle: three cells differ."""
        frame = drag.raw_frame(self.before).copy()
        for x in range(3):
            frame[620:700, 90 * x:90 * x + 80] = 255 - frame[620:700, 90 * x:90 * x + 80]
        import cv2
        raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()
        self.assertLess(len(drag.changed_cells(drag.board(drag.raw_frame(self.before)), drag.board(drag.raw_frame(raw)))), drag.DISSOLVE_MIN_CELLS)
        self.assertIsNone(drag.dissolve_reason(self.before, raw, attempt(), reader=reader()))

    def test_an_observation_that_saw_no_change_or_too_few_samples_or_a_stable_board_is_no_evidence(self):
        for bad in (attempt(saw_change=False), attempt(samples=drag.DISSOLVE_MIN_SAMPLES - 1), attempt(stable_s=drag.STABLE_SECONDS)):
            with self.subTest(bad=bad):
                self.assertIsNone(drag.dissolve_reason(self.before, self.after, bad, reader=reader()))

    def test_the_named_animated_cells_are_left_out_of_the_count(self):
        everything = tuple((x, y) for x in range(6) for y in range(5))
        self.assertIsNone(drag.dissolve_reason(self.before, self.after, attempt(), animated=everything, reader=reader()))

    def test_a_black_screen_is_no_evidence(self):
        import cv2
        black = cv2.cvtColor(np.zeros((1170, 540, 3), np.uint8), cv2.COLOR_BGR2RGB).tobytes()
        self.assertIsNone(drag.dissolve_reason(self.before, black, attempt(), reader=reader()))

    def pair(self, before, after):
        """(gate bytes, post bytes) of two recorded frames as raw captures, with enough changed cells for the rule."""
        import cv2
        import status
        if not ((SHOTS / before).is_file() and (SHOTS / after).is_file()):
            self.skipTest(f'recorded frame missing: {before} or {after}')
        raws = [cv2.cvtColor(status.small_frame(status.load(SHOTS / name)), cv2.COLOR_BGR2RGB).tobytes() for name in (before, after)]
        self.assertGreaterEqual(len(drag.changed_cells(*(drag.board(drag.raw_frame(raw)) for raw in raws))), drag.DISSOLVE_MIN_CELLS, after)
        return raws

    def test_recorded_dialogs_and_other_screens_with_many_changed_cells_are_no_evidence(self):
        """The board changed but the screen is no battle screen, so the rule says nothing: a skill dialog of the free stage, 背包上限已滿, and the frame after a killing move of the free stage with the
        banner of the next wave (its key 離開預覽 is dim). The evidence of work order 63 covers the result screens."""
        gate = 'gods-night/b/drag-gate-1797314300883314500'
        for after in ('phone-heart/s0.png', 'stone-run/r2b/p0.png', gate + '.post.raw'):
            with self.subTest(after):
                self.assertIsNone(drag.dissolve_reason(*self.pair(gate + '.raw', after), attempt(), reader=reader()))

    def test_a_board_of_the_free_stage_after_a_played_move_is_a_battle_screen(self):
        """Work order 133. This frame (and two more of gods-night/b) stood in the list above as `a dialog with 確定 or 取消`. It shows no dialog: a new board of the free stage with the bright key 離開預覽,
        whose label read as a dialog. Live the move had landed (exit 0, a stable changed board), so the evidence is right."""
        gate = 'gods-night/b/drag-gate-1797311490902582100'
        self.assertIn('22 of 30 cells', drag.dissolve_reason(*self.pair(gate + '.raw', gate + '.post.raw'), attempt(), reader=reader()) or '')


@SKIP
class Exit(unittest.TestCase):
    """execute_plan: the exit code and the message when the observation expires."""
    def run_drag(self, before, after, a_fields):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            plan = run / 'plan.txt'
            plan.write_text('[TOS] SOLVE first=2\n[TOS] PATH=0,0 1,0 1,1\n[TOS] DRY_RUN=1\n', encoding='utf-8')

            def expired(adb, path, reference, gate, attempt, *a, **kw):
                gate.write_bytes(before)
                attempt.down = True
                attempt.last_raw = after
                for key, value in a_fields.items():
                    setattr(attempt, key, value)
                raise drag.ObservationExpired('The observation window ended during a capture.')
            out, err = io.StringIO(), io.StringIO()
            with patch.object(drag, 'send_once', side_effect=expired), patch.object(special_cells, 'PreTouch', return_value=Mock(notes=[])), \
                    redirect_stdout(out), patch('sys.stderr', err):
                code = drag.execute_plan(Mock(), run, run / 'ref.png', plan, [(0, 0), (1, 0), (1, 1)], np.zeros((450, 540, 3), np.uint8))
            return code, out.getvalue() + err.getvalue(), (run / 'actions.log').read_text(encoding='utf-8')

    def test_a_recorded_dissolve_exits_0_with_the_reason_and_says_never_resend(self):
        folder, gate, samples, _ = cases()[0]
        before, after = frames(folder, gate)
        code, text, log = self.run_drag(before, after, dict(samples=samples, saw_change=True, stable_s=0.0))
        self.assertEqual(code, 0, text)
        self.assertIn('The move was played: the board differs from the frame before the move', text)
        self.assertIn('Never resend', text)
        self.assertIn('exit=0', log)

    def test_the_same_observation_with_an_unchanged_board_stays_exit_3(self):
        folder, gate, samples, _ = cases()[0]
        before, _ = frames(folder, gate)
        code, text, log = self.run_drag(before, before, dict(samples=samples, saw_change=True, stable_s=0.0))
        self.assertEqual(code, 3, text)
        self.assertIn('drag outcome uncertain', text)
        self.assertIn('Never resend', text)

    def test_a_cut_observation_without_a_change_stays_exit_3(self):
        folder, gate, samples, _ = cases()[0]
        before, after = frames(folder, gate)
        code, text, log = self.run_drag(before, after, dict(samples=samples, saw_change=False, stable_s=0.0))
        self.assertEqual(code, 3, text)


class NoResend(unittest.TestCase):
    def test_no_path_of_the_evidence_sends_anything(self):
        """dissolve_reason only reads: the function takes bytes and an attempt and calls no adb and no touch."""
        source = Path(drag.__file__).read_text(encoding='utf-8')
        start = source.index('def dissolve_reason')
        body = source[start:source.index('def png_board_digest')]
        for word in ('adb', 'MaaTouch', 'send_once', 'subprocess', 'sp.run'):
            self.assertNotIn(word, body, word)



@SKIP
class Frost(unittest.TestCase):
    def test_a_frost_board_changes_cells_without_a_move_so_it_is_no_evidence(self):
        """Review 96 round 1 (L): the frost overlay changes up to 26 of 30 cells between captures of one board with no move; dissolve_reason returns None when the gate frame shows an overlay."""
        base = SHOTS / 'gods-night/b'
        gate, other = base / 'cd373.ref.raw', base / 'drag-gate-1797418212873587300.raw'
        if not (gate.is_file() and other.is_file()):
            self.skipTest('no frost frames')
        before, after = gate.read_bytes(), other.read_bytes()
        import marks
        self.assertIn('frost', marks.find_overlays(drag.raw_frame(before)))
        self.assertIsNone(drag.dissolve_reason(before, after, attempt(), reader=reader()))

if __name__ == '__main__':
    unittest.main()
