"""Work order 108 (issues #10, #9, #40): the gate (special_cells.PreTouch.known_marks) on the real GO/END captures of phone/tools/fixtures/goend-108.

  1. The cell NEXT TO the END cell that the badge reader splits (`Badge?Heart/Fire`, reason END mark: the red sparks spill into it). Arena 2026-12-14: c2w3 4,0 and c5w2 4,4, an enhanced Heart each.
     The gate refused the reference (c2w3, c5w2b) or, because the sparks come and go, found the badge cells changed between the two captures (c5w2). Now the cell is decided by the symbol with a second cue (glow_cell: `both`, the symbol and the hue vote agree; or `symbol`, the checked symbol with the symmetry and rim cues;
     the hue alone never): it must be one of the two candidates and the plan letter must be it.
  2. The colour under a GO tag or END sparks that nothing reads (a pale enhanced Heart: the free stage, team 1-28). The plan letter used to stand for ANY letter (5 of 5 wrong letters at GO,
     Fire at END); now the ring of the gem must support it (marks.ring_supports), and the END cell is read by the vote and the symbol before the badge candidates are looked at.
CORE: boards cut from real captures, pasted into a black frame, injected badge reader. NOT proven here: a live move.
"""
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'phone/tools'))
import badge_kind
import marks
import special_cells

FIX = ROOT / 'phone/tools/fixtures/goend-108'
NAMES = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}
C5W2 = ('Light Wood Wood Light Water Water', 'Dark Heart Water Dark Fire Water', 'Water Dark Light Heart Water Wood', 'Fire Water Light Fire Fire Water', 'Heart Wood Wood Light Heart Fire')
B28 = ('hlglwf', 'dwlfgf', 'ffdhlh', 'ggfllg', 'hhdfgh')   # the free stage, GO 0,0 and END 5,4 are Hearts
SPIKES = '8 bright-red spikes around the cell (clean cells at most 5): END mark'


def frame(name):
    image = cv2.imread(str(FIX / f'{name}.png'))
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = image
    return out


def cell(x, y):
    return (slice(620 + 90 * y, 620 + 90 * y + 90), slice(90 * x, 90 * x + 90))


def plan(rows, **changes):
    grid = [row.split() if ' ' in row else [NAMES[c] for c in row] for row in rows]
    for (x, y), letter in changes.get('letters', {}).items():
        grid[y][x] = NAMES[letter]
    return ''.join(f'[TOS] BOARD_ROW{y}=' + ','.join(grid[y]) + '\n' for y in range(5))


def gate(rows, route, refused, flagged, letters=None, accepted_skip=()):
    """A PreTouch on the board ROWS with an injected badge reader: every cell is an accepted eye badge except the ones in ACCEPTED_SKIP and the REFUSED ones {cell: (candidates, why)}."""
    grid = [row.split() if ' ' in row else [NAMES[c] for c in row] for row in rows]
    badge_letters = {v: k for k, v in NAMES.items()}
    accepted = {(x, y): badge_letters[grid[y][x]] for y in range(5) for x in range(6) if (x, y) not in set(accepted_skip) | set(refused)}
    badges = badge_kind.Badges(accepted, dict(refused), {}, {})
    return special_cells.PreTouch(None, review=None, inspector=lambda f: [], badger=lambda f: badges, route=route, plan_text=plan(rows, letters=letters or {}))


class EndNeighbour(unittest.TestCase):
    ROUTE = [(2, 2), (3, 2), (4, 2), (4, 3)]
    REFUSED = {(4, 4): ('Heart/Fire', SPIKES)}
    FLAGGED = [(4, 4, 'Badge?Heart/Fire')]

    def pre(self, **kw):
        return gate(C5W2, self.ROUTE, self.REFUSED, self.FLAGGED, accepted_skip=[(2, 2), (4, 3)], **kw)

    def test_the_enhanced_heart_next_to_end_is_decided_by_its_symbol_on_both_captures(self):
        pre = self.pre()
        for name in ('arena-c5w2-a', 'arena-c5w2-b'):
            with self.subTest(name):
                self.assertEqual(pre.known_marks(frame(name), self.FLAGGED), [])
        self.assertTrue(any('next to the END mark' in n and 'symbol of the rune is Heart (glow_cell: both' in n for n in pre.notes), pre.notes)

    def test_the_symbol_of_the_cell_is_the_only_thing_that_decides_so_a_wrong_plan_letter_is_refused(self):
        pre = self.pre(letters={(4, 4): 'f'})
        with self.assertRaisesRegex(special_cells.Refused, r'The plan has f at \(4, 4\) but the rune under the eye badge is Heart'):
            pre.known_marks(frame('arena-c5w2-a'), self.FLAGGED)

    def test_another_rune_under_the_sparks_is_what_the_symbol_says_not_what_the_label_hopes(self):
        """A Fire rune in the cell (copied from 3,3): the symbol says Fire, the plan says Heart: refused. A Wood rune (a colour that is no candidate): the cell stays refused."""
        for source, expect in (((3, 3), r'The plan has h at \(4, 4\) but the rune under the eye badge is Fire'), ((1, 4), r'Eye badge \(race_badge\) without a confident base colour')):
            with self.subTest(source=source):
                f = frame('arena-c5w2-a')
                f[cell(4, 4)] = f[cell(*source)]
                with self.assertRaisesRegex(special_cells.Refused, expect):
                    self.pre().known_marks(f, self.FLAGGED)

    def test_a_cell_that_does_not_touch_end_keeps_the_ordinary_refusal(self):
        refused = {(0, 0): ('Heart/Fire', SPIKES)}
        pre = gate(C5W2, self.ROUTE, refused, [(0, 0, 'Badge?Heart/Fire')], accepted_skip=[(2, 2), (4, 3)])
        f = frame('arena-c5w2-a')
        f[cell(0, 0)] = f[cell(4, 4)]   # an enhanced Heart far from END
        with self.assertRaisesRegex(special_cells.Refused, r'Eye badge \(race_badge\) without a confident base colour.*0,0: Heart/Fire'):
            pre.known_marks(f, [(0, 0, 'Badge?Heart/Fire')])

    def test_without_a_go_tag_the_new_rule_does_not_apply(self):
        """No GO tag on the board: the cell next to END is not an END-spill neighbour of a GO/END board (the older rule of work order 96 for a board without GO is a separate rule)."""
        f = frame('arena-c5w2-a')
        f[cell(2, 2)] = f[cell(0, 0)]   # the GO cell is an ordinary rune
        found = marks.analyse(f)
        self.assertIsNone(found.go)
        self.assertFalse(special_cells.PreTouch(None, review=None, inspector=lambda x: [])._end_spill_neighbour(f, found, (4, 4), SPIKES))

    def test_a_reading_by_the_hue_alone_or_the_silhouette_never_decides_the_cell(self):
        """glow_cell can name a colour by the hue vote alone (`hue`) or by a pale silhouette: that is no second cue for a cell under the sparks, so the cell stays refused."""
        from unittest import mock
        import symbol_runes
        for how in ('hue', 'silhouette'):
            with self.subTest(how):
                with mock.patch.object(symbol_runes, 'glow_cell', return_value=('Heart', how)):
                    with self.assertRaisesRegex(special_cells.Refused, 'without a confident base colour'):
                        self.pre().known_marks(frame('arena-c5w2-a'), self.FLAGGED)
        with mock.patch.object(symbol_runes, 'glow_cell', return_value=('Heart', 'both')):
            self.assertEqual(self.pre().known_marks(frame('arena-c5w2-a'), self.FLAGGED), [])   # control: the same patch with a second cue passes

    def test_a_rune_that_the_symbol_cannot_read_stays_refused(self):
        f = frame('arena-c5w2-a')
        f[cell(4, 4)][25:65, 25:65] = 90   # the middle of the rune painted grey
        with self.assertRaisesRegex(special_cells.Refused, 'without a confident base colour'):
            self.pre().known_marks(f, self.FLAGGED)

    def test_the_reference_of_c2w3_with_the_heart_at_4_0_next_to_end_3_0(self):
        """The other recorded refusal (arena 14:08): GO 0,4, END 3,0, an enhanced Heart at 4,0. The cell is decided by the checked symbol; a cell that does not touch END, or another reason, is not."""
        import symbol_runes
        f = frame('arena-c2w3-a')
        found = marks.analyse(f)
        self.assertEqual((found.go, found.end), ((0, 4), (3, 0)))
        pre = special_cells.PreTouch(None, review=None, inspector=lambda x: [])
        self.assertEqual(symbol_runes.glow_cell(f, 4, 0), ('Heart', 'both'))
        self.assertTrue(pre._end_spill_neighbour(f, found, (4, 0), SPIKES))
        self.assertFalse(pre._end_spill_neighbour(f, found, (5, 3), SPIKES))   # not next to END
        self.assertFalse(pre._end_spill_neighbour(f, found, (4, 0), 'best colour Heart 0.6'))   # another reason
        self.assertFalse(pre._end_spill_neighbour(f, found, (3, 0), SPIKES))   # the END cell itself has its own rule


class UnderTheMark(unittest.TestCase):
    """The free stage, team 1-28: GO and END on enhanced Hearts (butterfly badges). Nothing reads the colour under GO (no hue vote, the plate hides the symbol)."""
    ROUTE = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (5, 1), (5, 2), (5, 3), (5, 4)]
    REFUSED = {(5, 4): ('Heart/Fire', SPIKES)}
    FLAGGED = [(0, 0, 'Water^'), (5, 4, 'Badge?Heart/Fire')]

    def pre(self, letters=None):
        return gate(B28, self.ROUTE, self.REFUSED, self.FLAGGED, letters=letters, accepted_skip=[(0, 0)])

    def run_gate(self, letters=None):
        pre = self.pre(letters)
        for name in ('free-b28-a', 'free-b28-b'):
            pre.known_marks(frame(name), self.FLAGGED)
        return pre

    def test_nothing_reads_the_colour_under_go_but_the_ring_supports_heart(self):
        f = frame('free-b28-a')
        self.assertEqual((marks.find_go(f), marks.find_end(f)), ((0, 0), (5, 4)))
        self.assertIsNone(marks.base_colour(f, 0, 0, tag=True))
        self.assertEqual(marks.read_cell(f, 0, 0)[0], None)
        ok, why = marks.ring_supports(f, 0, 0, 'Heart')
        self.assertTrue(ok, why)
        for wrong in ('Water', 'Fire', 'Wood', 'Light', 'Dark'):
            with self.subTest(wrong):
                self.assertFalse(marks.ring_supports(f, 0, 0, wrong)[0])

    def test_the_right_plan_passes_both_captures_and_says_how(self):
        pre = self.run_gate()
        self.assertTrue(any('GO tag is not readable by hue or symbol' in n and 'ring support' in n for n in pre.notes), pre.notes)

    def test_every_wrong_letter_under_go_is_refused(self):
        """Master accepted all five (the plan colour stood on any letter)."""
        for wrong in 'wfgld':
            with self.subTest(wrong):
                with self.assertRaisesRegex(special_cells.Refused, rf'plan letter {wrong} is not supported by the ring|The plan has {wrong}'):
                    self.run_gate({(0, 0): wrong})

    def test_a_wrong_letter_under_end_is_refused_by_the_vote_and_the_symbol(self):
        """Master accepted Fire at 5,4: the badge candidates (Heart/Fire) agreed, and that check ran before the vote and the symbol."""
        for wrong in 'wfgld':
            with self.subTest(wrong):
                with self.assertRaisesRegex(special_cells.Refused, rf'The plan has {wrong} at \(5, 4\) but the rune under the mark is Heart'):
                    self.run_gate({(5, 4): wrong})

    def test_an_end_that_nothing_reads_keeps_the_badge_candidates_and_the_ring(self):
        """No vote and no symbol read the END cell (patched): the old rule of work order 89 applies (the badge candidates Heart/Fire include the plan letter), and the ring of the gem has to support the
        plan colour as well. Heart passes; Fire is in the candidates but the Heart-pink rim is not a Fire rim."""
        from unittest import mock
        nothing = (None, 'no colour can be read under the sparks (no hue vote, no symbol, no median hue)')
        with mock.patch.object(marks, 'end_colour', return_value=nothing):
            pre = self.pre()
            for name in ('free-b28-a', 'free-b28-b'):
                pre.known_marks(frame(name), self.FLAGGED)
            with self.assertRaisesRegex(special_cells.Refused, r'plan letter f is not supported by the ring of the rune \(the ring of the rune has Heart pink'):
                self.pre({(5, 4): 'f'}).known_marks(frame('free-b28-a'), self.FLAGGED)

    def test_a_ring_that_has_too_few_pixels_supports_nothing(self):
        f = frame('free-b28-a')
        f[cell(0, 0)] = 128
        ok, why = marks.ring_supports(f, 0, 0, 'Heart')
        self.assertFalse(ok)
        self.assertIn('too few', why)

    def test_the_limit_of_the_ring_and_the_largest_band_are_pinned(self):
        """Review 108 round 1 (Low): the limit 0.25 and the rule `the colour is the largest band` are pinned on controlled shares (the mutation 0.25 -> 0.10 and "no largest band" fail here)."""
        from unittest import mock

        def shares(**kw):
            base = dict(Light=0.0, Wood=0.0, Water=0.0, Dark=0.0, Heart=0.0, Fire=0.0, n=500)
            base.update(kw)
            return base
        cases = (('Heart', shares(Heart=0.24, Fire=0.5), False), ('Heart', shares(Heart=0.26, Fire=0.5), True),          # a Heart rim reaches into the Fire band: only the four other bands count against it
                 ('Wood', shares(Wood=0.30, Light=0.55), False), ('Wood', shares(Wood=0.55, Light=0.30), True),         # the review's case: a Light rune with Wood 0.25 to 0.35
                 ('Fire', shares(Fire=0.39, Light=0.54), False), ('Fire', shares(Fire=0.60, Light=0.2), True),
                 ('Fire', shares(Fire=0.60, Heart=0.10), False), ('Light', shares(Light=0.249, Fire=0.1), False), ('Light', shares(Light=0.25), True))
        for name, given, want in cases:
            with self.subTest(name=name, shares=given):
                with mock.patch.object(marks, 'ring_shares', return_value=given):
                    self.assertEqual(marks.ring_supports(frame('arena-c5w2-a'), 2, 2, name)[0], want)

    def test_the_ring_agrees_with_the_hue_where_the_hue_reads(self):
        """On the GO and END cells of the arena pair: the colour that the hue names is supported by the ring."""
        f = frame('arena-c5w2-a')
        self.assertTrue(marks.ring_supports(f, 2, 2, 'Light')[0])
        self.assertTrue(marks.ring_supports(f, 4, 3, 'Fire')[0])
        self.assertFalse(marks.ring_supports(f, 4, 3, 'Heart')[0])
        self.assertFalse(marks.ring_supports(f, 2, 2, 'Water')[0])


if __name__ == '__main__':
    unittest.main()
