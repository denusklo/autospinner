"""Work order 107 (issue #8): the yellow position brackets of 地獄級 W1 pass the gate without a commander exception, and only with the right colour.

The rule (special_cells.PreTouch._bracket_colour, a BADGE board): the colour of the rune inside a bracket is read on EVERY capture of the gate (the reference and the capture right before
the touch) by the eye badge (when its vote is sure) or by the SYMBOL in the middle of the rune (symbol_runes.read_checked); the brackets pulse and take the badge vote with them (m150,
m170: `Badge?Water/Dark`, vote 0.58 to 0.64 of 0.7), the symbol follows the pulse less (0.86 to 1.00 on the 26 captures of the seven sends (19 raw, 7 png), 0.84 on one frame). A capture that no source reads is refused, two sources that differ are
refused, the colours of all captures must be the same and the plan letter must be that colour.

Two kinds of tests:
  CORE (no recording): 90x90 crops of the real bracket cells (phone/tools/fixtures/position-107, cut by make_position_fixtures.py: no HUD, no name, no number) are pasted into a black frame;
    the gate method runs on them with an injected badge reader. They run everywhere.
  REPLAY (the recordings of the main folder, gods-night/b, read only): the real sends m90 to m210 through the REAL `drag.send_once` up to the touch-down (replay107.py). Skipped when the
    recordings or the review store are not on the machine (3 tests of the class `Recorded` and 1 of `Sweep` here, 2 in test_wo107_replay.py; the report says how many ran).
NOT proven here: a live move on the phone.
"""
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'phone/tools'))
import marks
import replay93
import special_cells
import symbol_runes

FIX = ROOT / 'phone/tools/fixtures/position-107'
WATER, DARK = {'bright': 'w1-water-bright', 'dim': 'w1-water-dim', 'png': 'w1-water-png'}, {'bright': 'w1-dark-bright', 'dim': 'w1-dark-dim', 'png': 'w1-dark-png'}
LETTERS = ('w', 'f', 'g', 'l', 'd', 'h')
NAME_LETTER = {'Water': 'w', 'Fire': 'f', 'Wood': 'g', 'Light': 'l', 'Dark': 'd', 'Heart': 'h'}


def crop(name):
    image = cv2.imread(str(FIX / f'{name}.png'))
    assert image is not None and image.shape == (90, 90, 3), name
    return image


def frame_with(cells):
    """A black 540x1170 frame with the crops {(x, y): image} pasted on the board."""
    frame = np.zeros((1170, 540, 3), np.uint8)
    for (x, y), image in cells.items():
        frame[620 + 90 * y:620 + 90 * y + 90, 90 * x:90 * x + 90] = image
    return frame


class Found:
    position = {(0, 4): None, (5, 4): None}
    skulls = set()
    go = end = None
    noentry = locked = {}


class Seen:
    cells = {}


class GateBase(unittest.TestCase):
    """PreTouch._position on a badge board with an injected badge reader: one call per capture, the same PreTouch (the preflight, then the veto)."""

    def gate(self, captures, letters, flagged=(), badge_board=True):
        """CAPTURES: [(frame, {cell: badge letter the reader read with confidence})]. Returns ([result of each capture: 'ok' or the refusal], the PreTouch)."""
        pre = special_cells.PreTouch(None, review=Path('.'), plan_text='')
        pre.letters = dict(letters)
        pre._user_kind_handling = lambda state: (special_cells.ORDINARY_HANDLING, '')
        pre._flagged = list(flagged)
        results = []
        for number, (frame, badges) in enumerate(captures):
            pre.badge_now = dict(badges)
            pre.badge_cells = ({**{(1, 4): 'w'}, **({c: v for c, v in captures[0][1].items()})}, set()) if badge_board else None
            if not badge_board:
                pre.badge_now = {}
            try:
                pre._position(frame, Found, {(0, 4), (5, 4)}, Seen)
                results.append('ok')
            except special_cells.Refused as refusal:
                results.append(str(refusal))
        return results, pre

    def both(self, phase):
        return frame_with({(0, 4): crop(WATER[phase]), (5, 4): crop(DARK[phase])})

    PLAN = {(0, 4): 'w', (5, 4): 'd'}


class Gate(GateBase):
    def test_the_real_crops_are_brackets_and_the_symbol_reads_them_in_every_phase(self):
        for phase in ('bright', 'dim', 'png'):
            frame = self.both(phase)
            with self.subTest(phase):
                self.assertEqual(marks.position_cells(frame), {(0, 4), (5, 4)})
                self.assertEqual(symbol_runes.read_checked(frame, 0, 4)[0], 'Water')
                self.assertEqual(symbol_runes.read_checked(frame, 5, 4)[0], 'Dark')

    def test_the_right_plan_passes_on_every_phase_without_any_badge_reading(self):
        """The dim phases of m150 and m170: the badge vote fails (`Badge?Water/Dark`), the symbol decides."""
        for first in ('bright', 'dim', 'png'):
            for second in ('bright', 'dim', 'png'):
                with self.subTest(first=first, second=second):
                    results, pre = self.gate([(self.both(first), {}), (self.both(second), {})], self.PLAN, flagged=[(0, 4, 'Badge?Water/Dark')])
                    self.assertEqual(results, ['ok', 'ok'])
                    self.assertTrue(any('read with confidence on this capture' in n for n in pre.notes))

    def test_a_wrong_letter_at_a_bracket_cell_is_refused_on_each_capture(self):
        for cell, right in (((0, 4), 'w'), ((5, 4), 'd')):
            for wrong in (c for c in LETTERS if c != right):
                for phase in ('bright', 'dim', 'png'):
                    with self.subTest(cell=cell, wrong=wrong, phase=phase):
                        results, _ = self.gate([(self.both(phase), {})], {**self.PLAN, cell: wrong})
                        self.assertIn(f'The plan has {wrong} at {cell}', results[0])

    def test_the_wrong_rune_in_a_bracket_is_refused_for_the_right_plan(self):
        """A board that changed between the captures, or another rune in the bracket: the first capture shows Water at 0,4, the second a Dark rune (the plan says Water)."""
        other = frame_with({(0, 4): crop(DARK['dim']), (5, 4): crop(DARK['dim'])})
        results, _ = self.gate([(self.both('bright'), {}), (other, {})], self.PLAN)
        self.assertEqual(results[0], 'ok')
        self.assertIn('read as Dark and Water with confidence on different captures', results[1])
        results, _ = self.gate([(other, {})], self.PLAN)   # the same capture alone: the plan letter refuses it
        self.assertIn('The plan has w at (0, 4)', results[0])
        # no typed letter: the colours of the captures must still agree with each other
        results, _ = self.gate([(self.both('bright'), {}), (other, {})], {})
        self.assertEqual(results[0], 'ok')
        self.assertIn('with confidence on different captures', results[1])

    def test_a_capture_that_no_source_reads_is_refused_whatever_an_earlier_capture_read(self):
        """Both captures of the gate must read (work order 107; order 93 let an earlier capture speak for a later one): the dim capture is blank at the cell."""
        blank = frame_with({(0, 4): np.zeros((90, 90, 3), np.uint8), (5, 4): crop(DARK['dim'])})
        results, _ = self.gate([(self.both('bright'), {(0, 4): 'w'}), (blank, {})], self.PLAN)
        self.assertEqual(results[0], 'ok')
        self.assertIn('no confident colour on this capture', results[1])
        results, _ = self.gate([(blank, {}), (self.both('bright'), {(0, 4): 'w'})], self.PLAN)
        self.assertIn('no confident colour on this capture', results[0])   # the preflight does not leave it pending any more

    def test_a_bracket_that_was_on_an_earlier_capture_and_is_gone_is_refused(self):
        """Review 107, Low: the gate alone used to leave such a cell to nobody (the board comparison of send_once refused it). Now the gate refuses it too."""
        class Gone(Found):
            position = {(5, 4): None}
        pre = special_cells.PreTouch(None, review=Path('.'), plan_text='')
        pre.letters = dict(self.PLAN)
        pre._user_kind_handling = lambda state: (special_cells.ORDINARY_HANDLING, '')
        pre.badge_now, pre.badge_cells = {}, ({(1, 4): 'w'}, set())
        pre._position(self.both('dim'), Found, {(0, 4), (5, 4)}, Seen)
        with self.assertRaises(special_cells.Refused) as caught:
            pre._position(frame_with({(5, 4): crop(DARK['dim'])}), Gone, {(5, 4)}, Seen)
        self.assertIn('The position bracket at 0,4 was on an earlier capture of this gate and is not on this capture', str(caught.exception))
        class Nothing(Found):
            position = {}
        with self.assertRaises(special_cells.Refused):
            pre._position(frame_with({}), Nothing, set(), Seen)

    def test_a_blurred_rune_is_no_reading(self):
        """The symbol is read with similarity 0.70 and margin 0.40: a washed-out rune says nothing and the cell is refused."""
        washed = cv2.GaussianBlur(crop(WATER['dim']), (0, 0), 14)
        results, _ = self.gate([(frame_with({(0, 4): washed, (5, 4): crop(DARK['dim'])}), {})], self.PLAN)
        self.assertIn('no confident colour on this capture', results[0])
        self.assertIn('0,4', results[0])

    def test_a_sure_badge_alone_is_a_source_and_two_sources_that_differ_are_refused(self):
        blank = frame_with({(0, 4): np.zeros((90, 90, 3), np.uint8), (5, 4): crop(DARK['dim'])})
        results, _ = self.gate([(blank, {(0, 4): 'w'})], self.PLAN)
        self.assertEqual(results, ['ok'])
        results, _ = self.gate([(self.both('dim'), {(0, 4): 'd'})], {(0, 4): 'd', (5, 4): 'd'})   # badge says Dark, the symbol says Water: no touch even for a plan that agrees with the badge
        self.assertIn('the eye badge says Dark and the symbol in the middle of the rune says Water', results[0])

    def test_a_plus_flag_inside_a_bracket_needs_a_plain_rim(self):
        """`Dark+` (m190, m210 at 5,4) is the glow of the bracket: accepted while the glass-shield picture test sees a plain rim; a rim that looks like glass refuses it."""
        import state_kinds
        flagged = [(5, 4, 'Dark+')]
        results, _ = self.gate([(self.both('bright'), {})], self.PLAN, flagged=flagged)
        self.assertEqual(results, ['ok'])
        with patch.object(state_kinds, 'blessed_score', return_value=0.6):
            results, _ = self.gate([(self.both('bright'), {})], self.PLAN, flagged=flagged)
        self.assertIn('carries another mark', results[0])
        self.assertIn('Dark+', results[0])

    def test_other_flags_still_refuse(self):
        for label in ('Dark^', 'Dark*', 'Dark$', 'Dark#', 'Dark&'):
            with self.subTest(label):
                results, _ = self.gate([(self.both('bright'), {})], self.PLAN, flagged=[(5, 4, label)])
                self.assertIn('carries another mark', results[0])

    def test_without_a_badge_board_the_hue_judges_as_before_and_a_contrary_symbol_refuses(self):
        results, _ = self.gate([(self.both('bright'), {})], self.PLAN, badge_board=False)
        self.assertEqual(results, ['ok'])
        results, _ = self.gate([(self.both('bright'), {})], {**self.PLAN, (0, 4): 'd'}, badge_board=False)
        self.assertIn('The plan has d', results[0])   # the hue or the symbol: either says Water
        with patch.object(special_cells.PreTouch, '_colour_agrees'):   # a hue that agrees with the wrong letter: the symbol alone refuses it (review 107: without the call of _symbol_vetoes no test failed)
            results, _ = self.gate([(self.both('bright'), {})], {**self.PLAN, (0, 4): 'd'}, badge_board=False)
        self.assertIn('the symbol of the rune inside the position brackets is Water', results[0])

    def test_the_plain_symbol_reading_is_no_source(self):
        """Review 107: with symbol_runes.read_symbol (similarity 0.6, margin 0.25) in place of the checked reading (0.70, 0.40) no test failed."""
        with patch.object(symbol_runes, 'classify_patch', return_value=('w', 0.65, 0.30, 'd')):
            self.assertEqual(symbol_runes.read_symbol(self.both('dim'), 0, 4)[0], 'Water')
            results, _ = self.gate([(self.both('dim'), {})], self.PLAN)
        self.assertIn('at 0,4 has no confident colour on this capture', results[0])

    def test_a_refusal_names_the_capture_the_reference_or_the_one_before_the_touch(self):
        """Review 107 round 2: the operator must know if a new reference is necessary or only another send. The real preflight and veto; only the bracket rule judges the picture."""
        blank = frame_with({(0, 4): np.zeros((90, 90, 3), np.uint8), (5, 4): crop(DARK['dim'])})
        pre = special_cells.PreTouch(None, review=Path('.'), plan_text='', inspector=lambda f: [])
        pre.letters, pre._user_kind_handling = dict(self.PLAN), lambda state: (special_cells.ORDINARY_HANDLING, '')
        pre.badge_now, pre.badge_cells, pre._flagged = {}, ({(1, 4): 'w'}, set()), []
        judge = lambda frame, cells: pre._position(frame, Found, {(0, 4), (5, 4)}, Seen) and []   # noqa: E731
        with patch.object(pre, 'known_marks', judge), patch.object(pre, '_read_reference', lambda: blank), self.assertRaises(special_cells.Refused) as caught:
            pre.preflight()
        self.assertIn('no confident colour on the reference capture (take a NEW reference, then send again)', str(caught.exception))
        with patch.object(pre, 'known_marks', judge), patch.object(pre, '_read_reference', lambda: self.both('dim')):
            pre.preflight()
            pre.veto(self.both('dim'))   # the same picture: the same reading, and still a line for each capture
            named = [n.partition(' by the ')[0] for n in pre.notes if n.startswith('position bracket cell')]
            self.assertEqual(named, [f'position bracket cell {cell} read with confidence on {capture}' for capture in ('the reference capture', 'the capture before the touch') for cell in ('0,4: Water', '5,4: Dark')])
            with self.assertRaises(special_cells.Refused) as caught:
                pre.veto(blank)
        self.assertIn('no confident colour on the capture before the touch (send again)', str(caught.exception))

    def test_no_bracket_no_change(self):
        """A board without brackets: the method returns at once, no note, no state."""
        class Nothing(Found):
            position = {}
        pre = special_cells.PreTouch(None, review=Path('.'), plan_text='')
        self.assertEqual(pre._position(self.both('bright'), Nothing, set(), Seen), set())
        self.assertEqual((pre.notes, pre.position_colours), ([], {}))


BADGES = ROOT / 'phone/tools/fixtures/badge-runes'


def disc(base, source, radius):
    """BASE with the centre disc of SOURCE (RADIUS px) pasted in: a rune of another colour inside the real rune (the synthetic cells of review 107)."""
    out = base.copy()
    yy, xx = np.mgrid[:90, :90]
    mask = np.hypot(yy - 45, xx - 45) <= radius
    out[mask] = source[mask]
    return out


class SymbolDoesNotDecideAlone(GateBase):
    """Work order 107 round 2 (review 107, Medium). The reviewer's two synthetic cells, the same change in the reference and in the live capture: (a) a Fire rune disc (radius 24) inside the real Water
    rune at 0,4 (symbol Fire 0.88 / 0.52, the reader says `Badge?Water/Dark`); (b) a Heart rune disc (radius 28) inside the real Dark rune at 5,4 (symbol Heart 0.81 / 0.61, the reader says `Heart+`).
    Each rule has its own test: the other two cues are switched off there (the hue reading returns nothing), so the test fails when ITS rule is taken out."""

    def fire_in_water(self):
        return frame_with({(0, 4): disc(crop(WATER['dim']), cv2.imread(str(BADGES / 'badge-eye-fire-01.png')), 24), (5, 4): crop(DARK['dim'])})

    def heart_in_dark(self):
        return frame_with({(0, 4): crop(WATER['dim']), (5, 4): disc(crop(DARK['dim']), cv2.imread(str(BADGES / 'badge-eye-heart-01.png')), 28)})

    def test_the_synthetic_cells_are_read_by_the_symbol_alone(self):
        self.assertEqual(symbol_runes.read_checked(self.fire_in_water(), 0, 4)[0], 'Fire')
        self.assertEqual(symbol_runes.read_checked(self.heart_in_dark(), 5, 4)[0], 'Heart')

    def test_both_synthetic_cells_are_refused_with_every_cue_on(self):
        for frame, plan, label in ((self.fire_in_water(), {**GateBase.PLAN, (0, 4): 'f'}, (0, 4, 'Badge?Water/Dark')), (self.heart_in_dark(), {**GateBase.PLAN, (5, 4): 'h'}, (5, 4, 'Heart+'))):
            with self.subTest(label):
                results, _ = self.gate([(frame, {}), (frame, {})], plan, flagged=[label])
                self.assertNotEqual(results[0], 'ok')
                self.assertNotEqual(results[1], 'ok')

    def test_rule_1_a_badge_with_two_candidates_needs_a_symbol_among_them(self):
        with patch.object(marks, 'read_cell', return_value=(None, 0.0)):
            results, _ = self.gate([(self.fire_in_water(), {})], {**self.PLAN, (0, 4): 'f'}, flagged=[(0, 4, 'Badge?Water/Dark')])
            self.assertIn('the reader says the eye badge is Dark or Water but the symbol in the middle of the rune says Fire', results[0])
            # the same cell with no label of the reader: no candidates, rule 1 has nothing to say (the other rules are off here)
            results, _ = self.gate([(self.fire_in_water(), {})], {**self.PLAN, (0, 4): 'f'})
            self.assertEqual(results, ['ok'])
            # a symbol among the candidates passes
            results, _ = self.gate([(self.both('dim'), {})], self.PLAN, flagged=[(0, 4, 'Badge?Water/Dark')])
            self.assertEqual(results, ['ok'])

    def test_rule_2_a_symbol_only_dark_or_heart_needs_the_rim_cue(self):
        with patch.object(marks, 'read_cell', return_value=(None, 0.0)):
            results, _ = self.gate([(self.heart_in_dark(), {})], {**self.PLAN, (5, 4): 'h'})
            self.assertIn('the symbol says Heart but the rim of the rune does not agree', results[0])
            # the real Dark rune passes the cue (all 19 W1 captures do), and a sure badge colour is not a symbol-only reading
            results, _ = self.gate([(self.both('dim'), {})], self.PLAN)
            self.assertEqual(results, ['ok'])
            results, _ = self.gate([(self.heart_in_dark(), {(5, 4): 'h'})], {**self.PLAN, (5, 4): 'h'})
            self.assertEqual(results, ['ok'])

    def test_rule_2_holds_for_a_dark_and_for_a_rim_with_too_few_pixels(self):
        """Review 107 round 2: only the Heart half had a test. A Dark disc (radius 24) inside the real Water rune: the symbol says Dark, the rim is the one of the Water."""
        dark_in_water = frame_with({(0, 4): disc(crop(WATER['dim']), cv2.imread(str(BADGES / 'badge-eye-dark-01.png')), 24), (5, 4): crop(DARK['dim'])})
        self.assertEqual(symbol_runes.read_checked(dark_in_water, 0, 4)[0], 'Dark')
        with patch.object(marks, 'read_cell', return_value=(None, 0.0)):
            results, _ = self.gate([(dark_in_water, {})], {**self.PLAN, (0, 4): 'd'})
            self.assertIn('the symbol says Dark but the rim of the rune does not agree', results[0])
            for pixels, passes in ((symbol_runes.RIM_PIXELS, True), (symbol_runes.RIM_PIXELS - 1, False)):   # the real Dark rune at 5,4: its rim is Dark, only the number of pixels changes
                with self.subTest(pixels=pixels), patch.object(symbol_runes, 'rim_shares', return_value=(pixels, {'Dark': 1.0})):
                    results, _ = self.gate([(self.both('dim'), {})], self.PLAN)
                    self.assertEqual(results[0] == 'ok', passes, results[0])

    def test_rule_3_holds_for_a_symbol_too(self):
        """Review 107 round 2: the test below has a badge colour and no symbol. Here the symbol is the only source (Fire, a disc inside the Water rune), and the hue of the rune says Water."""
        with patch.object(marks, 'read_cell', return_value=('Water', 0.90)):
            results, _ = self.gate([(self.fire_in_water(), {})], {**self.PLAN, (0, 4): 'f'})
        self.assertIn('the colour is read as Fire (symbol) but the hue of the rune says Water', results[0])

    def test_rule_3_a_hue_that_names_another_colour_refuses(self):
        """A flat Water-blue disc over the real Water rune: no symbol, a hue of 1.00 Water. The reader's badge colour says Dark with confidence (a made-up reading): the hue says no."""
        base = crop(WATER['dim'])
        yy, xx = np.mgrid[:90, :90]
        hsv = cv2.cvtColor(base, cv2.COLOR_BGR2HSV)
        inside = np.hypot(yy - 45, xx - 45) <= 30
        flat = base.copy()
        flat[inside] = np.median(base[inside & (hsv[..., 1] >= 100) & (hsv[..., 2] >= 100)], axis=0).astype(np.uint8)
        frame = frame_with({(0, 4): flat, (5, 4): crop(DARK['dim'])})
        self.assertEqual(marks.read_cell(frame, 0, 4)[0], 'Water')
        self.assertIsNone(symbol_runes.read_checked(frame, 0, 4)[0])
        results, _ = self.gate([(frame, {(0, 4): 'd'})], {**self.PLAN, (0, 4): 'd'})
        self.assertIn('the hue of the rune says Water', results[0])
        results, _ = self.gate([(frame, {(0, 4): 'w'})], self.PLAN)   # a badge that agrees with the hue passes
        self.assertEqual(results, ['ok'])


class OtherMarks(unittest.TestCase):
    """What is no position bracket (marks.position_cells): the rune alone, thin gold lines along the border (a puzzle outline), one or two corner blocks."""

    def test_the_rune_without_its_corner_blocks_is_no_bracket(self):
        cell = crop(WATER['bright']).copy()
        for oy in (2, 76):
            for ox in (2, 76):
                cell[oy:oy + 12, ox:ox + 12] = (40, 40, 40)
        self.assertEqual(marks.position_cells(frame_with({(0, 4): cell})), set())

    def test_thin_gold_lines_and_partial_corners_are_no_bracket(self):
        gold = (13, 168, 175)   # BGR of the olive-yellow block (RGB 175,168,13)
        lines = crop(WATER['bright']).copy()
        for oy in (2, 76):   # the corner blocks of the recorded bracket first go
            for ox in (2, 76):
                lines[oy:oy + 12, ox:ox + 12] = (40, 40, 40)
        for oy in (2, 3, 86, 87):
            lines[oy, 2:88] = gold
        for ox in (2, 3, 86, 87):
            lines[2:88, ox] = gold
        self.assertEqual(marks.position_cells(frame_with({(0, 4): lines})), set())
        for corners in (((2, 2),), ((2, 2), (2, 76)), ((2, 2), (76, 76))):
            cell = crop(WATER['bright']).copy()
            for oy in (2, 76):
                for ox in (2, 76):
                    cell[oy:oy + 12, ox:ox + 12] = gold if (oy, ox) in corners else (40, 40, 40)
            with self.subTest(corners=corners):
                self.assertEqual(marks.position_cells(frame_with({(0, 4): cell})), set())


# ---------------------------------------------------------------------------------------------------------------------------------------------------------- the recordings
SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
HAVE = B is not None and (B / 'cd90.ref.raw').is_file() and replay93.REVIEW is not None and (replay93.REVIEW / 'labels.csv').is_file()


def set_row(plan, x, y, name):
    row = re.search(r'^\[TOS\] BOARD_ROW%d=(.*)$' % y, plan, re.M)
    cells = row[1].split(',')
    cells[x] = name
    return plan.replace(row[0], '[TOS] BOARD_ROW%d=' % y + ','.join(cells))


def paste(frame, source, target):
    out = frame.copy()
    (sx, sy), (tx, ty) = source, target
    out[620 + 90 * ty:620 + 90 * ty + 90, 90 * tx:90 * tx + 90] = frame[620 + 90 * sy:620 + 90 * sy + 90, 90 * sx:90 * sx + 90]
    return out


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-15 and 2026-12-16 or the review store are not on this machine')
class Recorded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import replay107
        cls.replay107 = replay107
        cls.old_data, cls.old_inspect = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect
        import known_states
        cls.old_review = known_states.REVIEW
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

    def attempt(self, move, last=True):
        found = [a for a in self.attempts if a.move == move and a.live]
        return found[-1] if last else found[0]

    def test_a_wrong_letter_in_a_bracket_cell_fails_on_the_real_sends(self):
        """The same plan with one wrong letter in a bracket cell, through the real send path (the right plans pass: test_wo107_replay.py)."""
        for move, cell, wrong in (('m150', (0, 4), ('Fire', 'Heart')), ('m150', (5, 4), ('Water', 'Light')), ('m170', (0, 4), ('Wood',)), ('m170', (5, 4), ('Heart',)), ('m90', (0, 4), ('Fire',)), ('m210', (5, 4), ('Water',))):
            a = self.attempt(move)
            plan = (B / f'{move}.plan').read_text(encoding='utf-8', errors='replace')
            x, y = cell
            for name in wrong:
                with self.subTest(move=move, cell=cell, wrong=name):
                    text, stage = self.replay107.run(a, plan_text=set_row(plan, x, y, name))
                    self.assertEqual(stage, 'gate')
                    self.assertIn(f'The plan has {NAME_LETTER[name]} at ({x}, {y})', text)

    def test_a_refusal_names_the_capture_that_could_not_read(self):
        """Review 107, Low: the operator must know whether to take a new reference or to send again. The centre of 0,4 painted grey on the reference only: no source reads it."""
        a = self.attempt('m150')
        ref = replay93.frame_of(B / a.ref)
        yy, xx = np.mgrid[:90, :90]
        cell = ref[620 + 360:620 + 450, 0:90]
        cell[np.hypot(yy - 45, xx - 45) <= 30] = (128, 128, 128)
        text, stage = self.replay107.run(a, ref_frame=ref)
        self.assertEqual(stage, 'gate')
        self.assertIn('no confident colour on the reference capture (take a NEW reference, then send again)', text)

    def test_a_wrong_letter_elsewhere_fails_as_before(self):
        """An eye-badge cell outside the brackets (1,1 is Water): the badge rule, unchanged by this order."""
        for move in ('m150', 'm90'):
            a = self.attempt(move)
            plan = (B / f'{move}.plan').read_text(encoding='utf-8', errors='replace')
            text, stage = self.replay107.run(a, plan_text=set_row(plan, 1, 1, 'Dark'))
            self.assertEqual(stage, 'gate')
            self.assertIn('The plan has d at (1, 1) but the rune under the eye badge is Water', text)

    def test_the_symbol_reads_every_recorded_bracket_capture_with_room_to_spare(self):
        """19 raw captures and 7 png references of the seven sends: both bracket cells read by the CHECKED symbol reading, the lowest similarity and margin are far from the limits (0.70, 0.40)."""
        names = sorted({a.ref for a in self.attempts} | {a.live for a in self.attempts if a.live}) + [f'm{n}.ref.png' for n in (90, 110, 130, 150, 170, 190, 210)]
        low_sim, low_margin = 9, 9
        for name in names:
            frame = replay93.frame_of(B / name)
            for cell, own in (((0, 4), 'Water'), ((5, 4), 'Dark')):
                with self.subTest(name, cell=cell):
                    read, sim, margin, why = symbol_runes.read_checked(frame, *cell)
                    self.assertEqual(read, own, (name, cell, sim, margin, why))
                    low_sim, low_margin = min(low_sim, sim), min(low_margin, margin)
        self.assertGreaterEqual(low_sim, 0.80)
        self.assertGreaterEqual(low_margin, 0.50)


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class Sweep(unittest.TestCase):
    def test_only_the_known_bracket_frames_of_a_bounded_set_have_brackets(self):
        """The whole main folder (review 107: 2,835 raw captures and 21,108 pngs) has brackets on 168 frames: 地獄級 W1, 諸神 W9 (5,0 5,3), the emulator tours with p01-like boards, the
        story stage of 12-17 (0,4 5,4), 27 frames of 2026-07, `diva/h3` to `h9` and `relic9/S7`. Four of them are menu pictures (a false hit at 4,0). Here: the other raw references of gods-night/b
        have none."""
        known = re.compile(r'^(cd(90|90b|110|130|150|170|190|210)|c44|st14|st15)\.ref\.raw$|^drag-gate-')
        checked = 0
        for path in sorted(B.glob('*.ref.raw')):
            if known.match(path.name):
                continue
            checked += 1
            with self.subTest(path.name):
                self.assertEqual(marks.position_cells(replay93.frame_of(path)), set())
        self.assertGreaterEqual(checked, 40)


if __name__ == '__main__':
    unittest.main()
