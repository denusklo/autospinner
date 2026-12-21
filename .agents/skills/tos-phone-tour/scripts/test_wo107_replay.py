"""Work order 107 (issue #8): replay of every recorded real send of 地獄級 W1 through the REAL send path (replay107.py), and of the boards that changed between the captures.

Skipped when the recordings of the main folder (gods-night/b) or the review store are not on the machine (2 tests). The wrong letters, the symbol readings and the core rule are in
test_wo107_position.py. NOT proven here: a live move on the phone, and the capture age: the injected clock of the replay counts 0.3 s per capture and nothing for the veto (the real clock, measured by review 107: 0.98 to 1.03 s of 3.0 s).
"""
import os
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay93
import special_cells

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
HAVE = B is not None and (B / 'cd90.ref.raw').is_file() and replay93.REVIEW is not None and (replay93.REVIEW / 'labels.csv').is_file()
OK = ('accepted', 'preflight only: accepted')


def paste(frame, source, target):
    out = frame.copy()
    (sx, sy), (tx, ty) = source, target
    out[620 + 90 * ty:620 + 90 * ty + 90, 90 * tx:90 * tx + 90] = frame[620 + 90 * sy:620 + 90 * sy + 90, 90 * sx:90 * sx + 90]
    return out


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-15 and 2026-12-16 or the review store are not on this machine')
class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import known_states
        import replay107
        cls.replay107 = replay107
        cls.old_data, cls.old_inspect, cls.old_review = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect, known_states.REVIEW
        replay107.use_main_store()
        cls.attempts = replay107.attempts()

    @classmethod
    def tearDownClass(cls):
        import known_states
        known_states.REVIEW = cls.old_review
        special_cells.inspect = cls.old_inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def test_every_recorded_attempt_of_the_seven_sends_is_accepted_by_the_real_send_path(self):
        """Master: the sends m90, m110, m130, m190, m210 pass, m150 and m170 are refused on every kept live capture (no badge colour in any capture). Now: every attempt passes.
        15 attempts of the seven sends; 11 have a kept live capture (reference + live through send_once up to the touch-down), 4 are judged on the reference alone (preflight)."""
        self.assertEqual({a.move for a in self.attempts}, {'m90', 'm110', 'm130', 'm150', 'm170', 'm190', 'm210'})
        self.assertEqual((len(self.attempts), sum(1 for a in self.attempts if a.live)), (15, 11))
        for a in self.attempts:
            with self.subTest(a.time, move=a.move):
                text, stage = self.replay107.run(a)
                self.assertIn(text, OK, text)

    def test_a_board_that_changed_between_the_captures_fails(self):
        """The reference shows the right board and the live capture shows another rune in a bracket cell (the cell of the other bracket pasted over it) or a changed rune elsewhere; or the
        reference itself shows it. Twice: with the board comparison of send_once, and with the gate alone (compare=False: the veto and the preflight refuse by themselves for the bracket cells;
        a rune elsewhere is the comparison's business, the gate refuses it only when it is an eye-badge cell)."""
        for move in ('m150',):   # the send that master refused (the pair of m170 gives the same: checked by hand, see REPORT.md)
            a = [x for x in self.attempts if x.move == move and x.live][-1]
            live, ref = replay93.frame_of(B / a.live), replay93.frame_of(B / a.ref)
            for label, kw, gate_alone in (('live 0,4 Dark', dict(live_frame=paste(live, (5, 4), (0, 4))), True), ('live 5,4 Water', dict(live_frame=paste(live, (0, 4), (5, 4))), True),
                                          ('reference 0,4 Dark', dict(ref_frame=paste(ref, (5, 4), (0, 4))), True), ('live 3,2 Dark', dict(live_frame=paste(live, (5, 0), (3, 2))), False)):
                for compare in (True, False) if gate_alone else (True,):
                    with self.subTest(move=move, change=label, compare=compare):
                        text, stage = self.replay107.run(a, compare=compare, **kw)
                        self.assertNotIn(text, OK)
                        self.assertIn(stage, ('gate', 'live'))
                        if stage == 'live' and compare:
                            self.assertIn('Board comparison refused', text)


if __name__ == '__main__':
    unittest.main()
