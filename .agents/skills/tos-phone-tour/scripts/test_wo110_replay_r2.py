"""Work order 110 round 2 (review 110: Medium 1 and Medium 2), RECORDED references: skipped without the recordings of the main folder (all 3 tests of this file).

  1. GoColourOnTheRealCaptures (Medium 1): the real captures of the pale Heart under GO (b_goend28, 9 captures) read Heart from the ring; the recorded GO cells that the median reads (b_goend Wood,
     b_goend29 Fire) keep their colour with the ring support that go_colour now asks.
  2. GlassRuneIsOpen (Medium 2): GO or END ON A GLASS RUNE was NOT closed by order 110 (7 of the 88 references). Work order 127 (issue #79) closed it in replay: the test below now pins the new result.
Slow tier (about 60 s): the first file of this order is test_wo110_replay.py. The core tests of the order run everywhere: test_wo110_planning.py and test_wo110_gate.py.
"""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay110
from test_wo110_replay import HAVE, run


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class GlassRuneIsOpen(unittest.TestCase):
    def test_go_or_end_on_a_glass_rune_is_not_closed_after_the_shield_decision(self):
        """Review 110, Medium 2: 7 of the 88 references are GO/END on a glass rune. Order 110: with the decision of the wave the tool stopped at a neighbour (cd399: the Fire rune above END,
        `unknown_or_special_cell:5,2`) or the gate refused before the touch (no SHIELD_CELLS entry for the mark cell: w3w, w3x). Work order 127 (issue #79) closed both causes (the shield mark of a mark
        cell stays in the plan; a red END spark on a red rune is a sliver) and changed this test and the six texts: the three references are planned and pass the gate. Replay only, not the phone."""
        result = run('gods-night/b/cd399', ['--shield-rule=clear_all'])
        self.assertEqual((result.kind, result.wrong), ('planned', []), result.text)
        for name in ('yz-1217/w3w', 'yz-1217/w3x'):
            result = run(name, ['--shield-rule=keep_one'])
            self.assertEqual((result.kind, result.wrong), ('planned', []), (name, result.text))


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class GoColourOnTheRealCaptures(unittest.TestCase):
    """Review 110, Medium 1: the real free-stage captures of the pale Heart under GO (b_goend28: s1 to s8 and t3, 9 captures) read Heart through marks.go_colour, and the recorded GO cells that the
    median reads (b_goend Wood, b_goend29 Fire) keep that colour, now with the ring that supports it."""
    def frames(self, folder, names):
        import cv2
        import marks
        out = []
        for name in names:
            f = replay110.replay93.frame_of(replay110.SHOTS / 'free-1218' / folder / f'{name}.png')
            if f.shape[:2] == (2340, 1080):
                f = cv2.resize(f, (540, 1170), interpolation=cv2.INTER_AREA)
            out.append((name, f, marks.find_go(f)))
        return out

    def test_the_nine_captures_of_the_pale_heart_read_heart_from_the_ring(self):
        import marks
        import turn
        frames = self.frames('b_goend28', [f's{i}' for i in range(1, 9)] + ['t3'])
        for name, f, go in frames:
            self.assertEqual(go, (0, 0), name)
            self.assertEqual(marks.go_colour(f, go), ('Heart', 'ring'), name)
        others = [f for _, f, _ in frames]
        for name, f, go in frames:
            got = turn.mark_info(f, [], more=lambda others=others: others[:2])
            self.assertEqual(got['exempt'][(0, 0)], 'Heart', name)

    def test_the_recorded_cells_that_the_median_reads_keep_their_colour(self):
        import marks
        for folder, want in (('b_goend', 'Wood'), ('b_goend29', 'Fire')):
            for name, f, go in self.frames(folder, [f's{i}' for i in range(1, 9)]):
                self.assertEqual(marks.go_colour(f, go), (want, 'median'), (folder, name))


if __name__ == '__main__':
    unittest.main()
