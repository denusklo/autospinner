"""Work order 89, item 6: GO and END marks on a badge board (the tag hides the colour, the END sparks spill on the neighbours and flicker).

Replay-proven on the recorded frames (main folder phone/screenshots, read only; skipped when they are not there):
  gods-night/b/c37.ref.raw and its gate capture (諸神 W4 m37: GO 4,3, END 4,0, all Water; the commander sent it with the exception rule),
  arena-1214/cmd b2w5, b3w1, b4w2, b5w2 (arena 12-14, the commander's rows NAME.board are the expected colours).
The 地獄級 W5 move (m97, GO 0,0, END 0,1) passed the gate without a hand-off already (the board had no hidden colour); its frame is not in the replay set.
The review store of these tests has no answer (issue #38): the rule for GO and END needs none. The tests of this gate that need no recording are in test_wo108_gate.py and test_wo108_marked_board.py.
NOT proven here: a move through the tool path on the phone (m37 landed with the exception rule; see the report of work order 89).
"""
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import marks
import special_cells
from test_wo89_position import empty_store


def main_shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'gods-night' / 'b').is_dir() and (c / 'arena-1214' / 'cmd').is_dir()), None)


SHOTS = main_shots()
NAMES = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
# (GO, END) read from the pictures by the commander (test_badge_real_frames.GO_END) and by marks.py on the gods frame
CASES = {'arena-1214/cmd/b2w5': ((1, 0), (4, 4)), 'arena-1214/cmd/b3w1': ((3, 3), (1, 4)), 'arena-1214/cmd/b4w2': ((3, 4), (5, 1)), 'arena-1214/cmd/b5w2': ((3, 0), (2, 1))}


def raw_frame(path):
    return cv2.cvtColor(np.frombuffer(Path(path).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)


def path_between(a, b):
    """Columns first, then rows: a legal drag from A to B."""
    cells, (x, y) = [a], a
    while x != b[0]:
        x += 1 if b[0] > x else -1
        cells.append((x, y))
    while y != b[1]:
        y += 1 if b[1] > y else -1
        cells.append((x, y))
    return cells


def plan_text_of(rows):
    return '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(NAMES[c] for c in row) for y, row in enumerate(rows))


@unittest.skipIf(SHOTS is None, 'the recordings of 2026-12-14 and 2026-12-15 are not on this machine')
class GoEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.review = empty_store(tmp.name)
        cls.old_data = os.environ.get('TOS_CELLS_DATA')
        os.environ['TOS_CELLS_DATA'] = str(SHOTS.parent / 'datasets' / 'cells')   # the classifier of the main folder (a builder worktree has none)
        cls.inspect = special_cells.inspect
        real = special_cells._REAL_INSPECT
        special_cells.inspect = lambda frame, timeout=120, detail=False: real(frame, timeout=max(timeout, 120), detail=detail)

    @classmethod
    def tearDownClass(cls):
        special_cells.inspect = cls.inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def gate(self, frame, rows, route, lives=()):
        """(preflight result, [veto results], PreTouch); a result is 'ok' or the refusal text."""
        def run(call):
            try:
                call()
                return 'ok'
            except special_cells.Refused as refused:
                return str(refused)
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / 'ref.raw'
            ref.write_bytes(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(ref, review=self.review, inspector=special_cells.inspect, badger=special_cells.badges_of, route=route, plan_text=plan_text_of(rows))
            first = run(pre.preflight)
            return first, [run(lambda live=live: pre.veto(live)) for live in lives], pre

    def test_gods_w4_m37_passes_with_the_plan_route_go_to_end(self):
        """Before: 'The colour under the mark at (4, 3) is not readable' (GO), then the END reading ('the plan has w at (4, 0) but the rune under the mark is Light')."""
        text = (SHOTS / 'gods-night/b/m37.plan').read_text(encoding='utf-8')
        route = [tuple(map(int, p.split(','))) for p in text.split('PATH=')[1].splitlines()[0].split()]
        self.assertEqual((route[0], route[-1]), ((4, 3), (4, 0)))
        rows = [['w'] * 6 for _ in range(5)]
        live = raw_frame(SHOTS / 'gods-night/b/drag-gate-1797280849853002200.raw')
        first, lives, pre = self.gate(raw_frame(SHOTS / 'gods-night/b/c37.ref.raw'), rows, route, [live])
        self.assertEqual((first, lives), ('ok', ['ok']))
        notes = ' '.join(pre.notes)
        # work order 96: the GO colour under the tag is now read by the hue vote of the rune around it (Water, 0.9+), so the plan colour is no longer taken on trust for it
        self.assertNotIn('the colour under the GO tag is not readable on this badge board', notes)
        self.assertIn('GO/END on a badge board: 4,0', notes)

    def test_the_arena_boards_pass_with_the_commanders_rows(self):
        for name, (go, end) in CASES.items():
            with self.subTest(name):
                rows = [line.split() for line in (SHOTS / f'{name}.board').read_text().splitlines() if line.strip()]
                first, _, pre = self.gate(raw_frame(SHOTS / f'{name}.ref.raw'), rows, path_between(go, end))
                self.assertEqual(first, 'ok')
                self.assertIn('GO/END on a badge board', ' '.join(pre.notes))

    def test_a_plan_colour_that_is_not_a_candidate_of_the_end_cell_is_refused(self):
        name, (go, end) = 'arena-1214/cmd/b2w5', CASES['arena-1214/cmd/b2w5']   # the END cell reads Heart/Fire
        rows = [line.split() for line in (SHOTS / f'{name}.board').read_text().splitlines() if line.strip()]
        self.assertEqual(rows[end[1]][end[0]], 'h')
        rows[end[1]][end[0]] = 'w'
        first, _, _ = self.gate(raw_frame(SHOTS / f'{name}.ref.raw'), rows, path_between(go, end))
        self.assertTrue('is not one of the candidates' in first or 'The plan has w at (4, 4)' in first, first)   # the hue reading or the candidate list refuses: never accepted

    def test_a_route_that_does_not_run_from_go_to_end_is_still_refused(self):
        name, (go, end) = 'arena-1214/cmd/b3w1', CASES['arena-1214/cmd/b3w1']
        rows = [line.split() for line in (SHOTS / f'{name}.board').read_text().splitlines() if line.strip()]
        first, _, _ = self.gate(raw_frame(SHOTS / f'{name}.ref.raw'), rows, path_between((0, 0), end))
        self.assertIn('The plan runs', first)
        first, _, _ = self.gate(raw_frame(SHOTS / f'{name}.ref.raw'), rows, path_between(go, (0, 4)))
        self.assertIn('The plan runs', first)

    def gods_pre(self, tweak):
        """The m37 reference with a badge reading changed by TWEAK(badges) (a synthetic reading on the real frame); returns the refusal text or 'ok'."""
        text = (SHOTS / 'gods-night/b/m37.plan').read_text(encoding='utf-8')
        route = [tuple(map(int, p.split(','))) for p in text.split('PATH=')[1].splitlines()[0].split()]
        def badger(frame):
            return tweak(special_cells.badges_of(frame))
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / 'ref.raw'
            ref.write_bytes(cv2.cvtColor(raw_frame(SHOTS / 'gods-night/b/c37.ref.raw'), cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(ref, review=self.review, inspector=special_cells.inspect, badger=badger, route=route, plan_text=plan_text_of([['w'] * 6 for _ in range(5)]))
            try:
                pre.preflight()
                return 'ok'
            except special_cells.Refused as refused:
                return str(refused)

    def test_another_mark_next_to_end_is_refused_not_passed_on_a_one_of_two_check(self):
        """Review 89 round 2 (M4): a neighbour of END (3,1) refused by the badge reader for another reason (a glow) passed before, with 'GO/END on a badge board' in the note."""
        def tweak(badges):
            accepted = {c: v for c, v in badges.accepted.items() if c != (3, 1)}
            return badges._replace(accepted=accepted, refused={**badges.refused, (3, 1): ('Water/Dark', 'glow: an unknown overlay')})
        self.assertIn('3,1', self.gods_pre(tweak))
        self.assertNotEqual(self.gods_pre(tweak), 'ok')

    def test_the_end_cell_with_another_reason_is_refused(self):
        def tweak(badges):
            return badges._replace(refused={c: (n, 'glow: an unknown overlay' if c == (4, 0) else w) for c, (n, w) in badges.refused.items()})
        self.assertNotEqual(self.gods_pre(tweak), 'ok')

    def test_the_end_cell_with_the_end_mark_reason_still_passes(self):
        self.assertEqual(self.gods_pre(lambda badges: badges), 'ok')

    def test_a_board_with_few_accepted_badges_no_longer_depends_on_the_median_hue(self):
        """Work order 96 (item 2): this board (10 accepted badge cells) was refused because the END sparks pulled the MEDIAN hue of the Water rune to Light. END is read by the hue VOTE
        with the sparks painted out now (Water, confident) and equals the plan's letter: the colour check passes. A plan letter that differs from the vote is still refused."""
        def tweak(badges):
            keep = dict(list(badges.accepted.items())[:10])
            return badges._replace(accepted=keep)
        self.assertEqual(self.gods_pre(tweak), 'ok')
        text = (SHOTS / 'gods-night/b/m37.plan').read_text(encoding='utf-8')
        route = [tuple(map(int, p.split(','))) for p in text.split('PATH=')[1].splitlines()[0].split()]
        rows = [['w'] * 6 for _ in range(5)]
        rows[0][4] = 'f'   # the END cell (4,0) typed Fire although the picture votes Water
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / 'ref.raw'
            ref.write_bytes(cv2.cvtColor(raw_frame(SHOTS / 'gods-night/b/c37.ref.raw'), cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(ref, review=self.review, inspector=special_cells.inspect, badger=lambda f: tweak(special_cells.badges_of(f)), route=route, plan_text=plan_text_of(rows))
            with self.assertRaisesRegex(special_cells.Refused, r'plan has f at \(4, 0\) but the rune under the mark is Water'):
                pre.preflight()

    def test_a_plan_without_the_board_gets_no_trust(self):
        """The plan's colour is what stands in for the hidden colour: without the plan's rows there is nothing to trust and the unreadable GO colour still refuses."""
        name, (go, end) = 'arena-1214/cmd/b4w2', CASES['arena-1214/cmd/b4w2']
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / 'ref.raw'
            ref.write_bytes(cv2.cvtColor(raw_frame(SHOTS / f'{name}.ref.raw'), cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(ref, review=self.review, inspector=special_cells.inspect, badger=special_cells.badges_of, route=path_between(go, end), plan_text='')
            with self.assertRaises(special_cells.Refused) as caught:
                pre.preflight()
            self.assertTrue('not readable' in str(caught.exception) or 'badge' in str(caught.exception).lower(), str(caught.exception))

    def test_marks_find_go_and_end_on_every_frame(self):
        found = {'gods-night/b/c37': ((4, 3), (4, 0))} | CASES
        for name, (go, end) in found.items():
            with self.subTest(name):
                m = marks.analyse(raw_frame(SHOTS / f'{name}.ref.raw'))
                self.assertEqual((m.go, m.end), (go, end))


if __name__ == '__main__':
    unittest.main()
