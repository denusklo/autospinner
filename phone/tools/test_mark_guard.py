"""Work order 148 (issue #125): the mark guard. A provisional answer `normal` (or `enhanced`) never opens a rune with a mark that no reader explains.

Three parts:
  Pictures   the rule itself on recorded cells (fixtures/mark-guard: weathered runes, a no-entry sign on Light, glows, a grid overlay, a dim board, badges, sparks; plain runes).
  Explained  the marks that are taken out (GO and END sparks, position brackets) on the recorded boards of fixtures/judge-boards.
  Gate       the real gate path in a private store: rule b (board_answers.recent / match, turn.ordinary), the store-wide cover (KnownStates.covered, PreTouch._require), on a
             phone, an emulator and the fake phone. Each refusal has a twin test `WithoutTheGuard` that takes the guard out in memory: the same record then opens the cell, so
             the refusal is the guard's and nothing else's.
No phone, no model call, no recordings: every test runs from the tracked fixtures.
"""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import judge_store
import known_states as ks
import mark_guard
import review_queue as q
from rune_data import cells, frame
from test_judge import Store, env, silent, EMULATOR, FAKE, PHONE, ORDINARY

SCRIPTS = Path(__file__).resolve().parents[2] / '.agents/skills/tos-phone-tour/scripts'
sys.path.insert(0, str(SCRIPTS))
import board_answers  # noqa: E402
import marks  # noqa: E402
import special_cells  # noqa: E402
import turn  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / 'fixtures'
META = json.loads((FIXTURES / 'mark-guard' / 'cells.json').read_text(encoding='utf-8'))['cells']
STRIP = cv2.imread(str(FIXTURES / 'mark-guard' / 'cells.png'))
CELL = {m['name']: STRIP[:, 90 * i:90 * i + 90].copy() for i, m in enumerate(META)}
INFO = {m['name']: m for m in META}
CLEAN = [(m['colour'], CELL[m['name']]) for m in META if m['what'] == 'clean']
WEATHERED = [m['name'] for m in META if m['what'] == 'weathered']
OPEN = (True, '')


def judged(name, colour=None, state='normal', clean=CLEAN, mask=None):
    return mark_guard.judge(CELL[name], colour or INFO[name]['colour'], state, clean, bottom=INFO[name]['bottom'], mask=mask)


class Pictures(unittest.TestCase):
    def test_the_fixture_is_what_the_tests_say(self):
        self.assertEqual(STRIP.shape, (90, 90 * len(META), 3))
        self.assertEqual(sorted({m['colour'] for m in META if m['what'] == 'clean'}), ['dark', 'fire', 'heart', 'light', 'water', 'wood'])
        self.assertEqual(len(WEATHERED), 5)

    def test_each_weathered_rune_is_refused_with_a_named_reason_for_its_true_colour(self):
        for name in WEATHERED:
            ok, why = judged(name)
            self.assertFalse(ok, name)
            self.assertTrue(why.startswith('mark guard: the picture is not a clean normal ' + INFO[name]['colour']), why)
            self.assertIn('a mark that no reader explains', why)

    def test_the_no_entry_sign_and_the_glows_are_refused_for_the_true_colour_and_for_the_colour_of_the_reader(self):
        # order 136: the reader says Fire for the Light under the sign, Water for the glowing Light, Light for the burning Fire
        for name, reader in (('noentry-light', 'fire'), ('noentry-light-2', 'fire'), ('glow-light', 'water'), ('glow-fire', 'light')):
            for colour in (INFO[name]['colour'], reader):
                for state in mark_guard.STATES:
                    ok, why = judged(name, colour, state, clean=CLEAN)   # the clean normal runes also as the stand-in for clean enhanced ones: still refused
                    self.assertFalse(ok, (name, colour, state))
                    self.assertIn('mark guard', why)

    def test_a_plain_rune_of_another_capture_passes(self):
        for name in (m['name'] for m in META if m['what'] == 'plain'):
            self.assertEqual(judged(name), OPEN, name)

    def test_a_plain_rune_does_not_pass_as_another_colour(self):
        for name in (m['name'] for m in META if m['what'] in ('plain', 'clean')):
            for colour in ('water', 'fire', 'wood', 'light', 'dark', 'heart'):
                if colour != INFO[name]['colour']:
                    self.assertFalse(judged(name, colour)[0], (name, colour))

    def test_the_marks_that_the_guard_does_not_take_out_are_refused(self):
        for name in ('grid-heart', 'dim-wood', 'badge-heart', 'badge-brackets-water', 'skull-dark', 'shield-heart', 'sparks-fire', 'sparks-dark'):
            ok, why = judged(name)
            self.assertFalse(ok, name)
            self.assertIn('mark guard: the picture is not a clean', why)

    def test_the_next_unknown_mark_is_refused_too(self):
        """No reader knows these marks, and no test of the guard names them: a small solid patch, a thin cross, a wide faint tint."""
        base = CELL['clean-water']
        patch_ = base.copy()
        patch_[40:48, 40:48] = (255, 255, 255)                       # 64 pixels: over the patch limit of 40
        cross = base.copy()
        cross[44:46, 20:70] = (255, 255, 255)                        # a line of 50: over the line limit of 14
        tint = np.clip(base.astype(int) + 50, 0, 255).astype(np.uint8)
        tint[:, :45] = base[:, :45]                                  # half of the cell brighter by 50: no strong pixel where the rune is not near white
        for name, cell in (('patch', patch_), ('cross', cross), ('tint', tint)):
            ok, why = mark_guard.judge(cell, 'water', 'normal', CLEAN)
            self.assertFalse(ok, name)
        self.assertEqual(mark_guard.judge(base, 'water', 'normal', CLEAN), OPEN)

    def test_the_faint_limit_alone_refuses_a_wide_faint_mark(self):
        base = CELL['clean-heart']
        tint = base.copy()
        tint[20:50, 20:50] = np.clip(base[20:50, 20:50].astype(int) - 60, 0, 255).astype(np.uint8)   # 900 pixels darker by 60: under the strong threshold of 80
        strong, faint, inside = mark_guard.numbers(tint, base)
        self.assertEqual(strong, (0, 0, 0))
        self.assertGreater(faint, mark_guard.MAX_FAINT)
        self.assertFalse(inside)
        self.assertFalse(mark_guard.judge(tint, 'heart', 'normal', CLEAN)[0])
        with patch.object(mark_guard, 'MAX_FAINT', 8100):
            self.assertEqual(mark_guard.judge(tint, 'heart', 'normal', CLEAN), OPEN)   # only the faint limit held it

    def test_the_grid_overlay_is_held_by_the_faint_limit_and_by_the_line_limit(self):
        (count, patch_size, line), faint, inside = mark_guard.numbers(CELL['grid-heart'], CELL['clean-heart'])
        self.assertGreater(faint, 4 * mark_guard.MAX_FAINT)
        self.assertFalse(inside)

    def test_no_answer_of_the_guard_is_a_refusal(self):
        cell = CELL['plain-water']
        for clean in ([], None, [('fire', CELL['clean-fire'])], [('water', None)], [('water', np.zeros((50, 50, 3), np.uint8))]):
            ok, why = mark_guard.judge(cell, 'water', 'normal', clean)
            self.assertFalse(ok)
            self.assertIn('the user has confirmed no clean normal water rune', why)
        for bad in (None, np.zeros((90, 90), np.uint8), np.zeros((180, 180, 3), np.uint8), CELL['plain-water'].astype(np.float32)):
            ok, why = mark_guard.judge(bad, 'water', 'normal', CLEAN)
            self.assertFalse(ok)
            self.assertIn('cannot be read', why)

    def test_a_saved_crop_of_180_pixels_is_a_clean_example_too(self):
        big = [(colour, cv2.resize(cell, (180, 180), interpolation=cv2.INTER_CUBIC)) for colour, cell in CLEAN]
        self.assertEqual(mark_guard.judge(CELL['plain-water'], 'water', 'normal', big), OPEN)
        self.assertFalse(mark_guard.judge(CELL['weathered-water'], 'water', 'normal', big)[0])

    def test_the_bottom_row_needs_a_clean_rune_of_the_bottom_row(self):
        self.assertEqual(judged('plain-dark-bottom'), OPEN)
        rest = [(colour, cell) for colour, cell in CLEAN if cell is not CELL['clean-dark-bottom']]
        self.assertFalse(judged('plain-dark-bottom', clean=rest)[0])      # the band under the board differs: refused (the stricter side)

    def test_only_normal_and_enhanced_are_judged(self):
        for states, expected in ((['normal'], 'normal'), (['enhanced'], 'enhanced'), ([], 'normal'), (['position'], None), (['enhanced', 'race_mark'], None), (['weathered'], None),
                                 (['iced'], None), (None, 'normal')):
            self.assertEqual(mark_guard.state_of(dict(states=states)), expected, states)
        self.assertIsNone(mark_guard.state_of(dict(states=7)))


class Explained(unittest.TestCase):
    """The recorded boards of fixtures/judge-boards (work order 79): GO at 5,2 and END at 1,3 with sparks in the neighbours; position brackets at 0,4 and 5,4."""

    @staticmethod
    def board(name):
        frame = cv2.imread(str(FIXTURES / 'judge-boards' / name))
        return marks.analyse(frame), turn.tiles(turn.drag.board(frame))

    def test_the_sparks_of_go_and_end_are_taken_out_on_the_neighbours(self):
        found, tiles = self.board('goend-096.png')
        self.assertEqual((found.go, found.end), ((5, 2), (1, 3)))
        for (x, y), colour in (((5, 1), 'dark'), ((1, 2), 'light'), ((4, 2), 'dark'), ((0, 3), 'light'), ((2, 3), 'wood')):
            mask, why = mark_guard.explained(found, x, y)
            self.assertEqual(why, '')
            self.assertFalse(mark_guard.judge(tiles[6 * y + x], colour, 'normal', CLEAN)[0], (x, y))             # the sparks alone refuse it
            self.assertEqual(mark_guard.judge(tiles[6 * y + x], colour, 'normal', CLEAN, mask=mask), OPEN, (x, y))

    def test_a_cell_under_a_mark_with_its_own_check_is_refused_by_name(self):
        found, _ = self.board('goend-096.png')
        for cell, words in (((5, 2), 'a GO tag'), ((1, 3), 'an END mark'), ((0, 4), 'a Pandora skull')):
            mask, why = mark_guard.explained(found, *cell)
            self.assertIsNone(mask)
            self.assertIn(f'the cell is under {words}', why)
        for name, cells_ in (('noentry', {(2, 2)}), ('locked', {(3, 3)})):
            fake = marks.Marks(None, None, set(), set(), set(), {})
            setattr(fake, name, cells_)
            self.assertIn('the cell is under a', mark_guard.explained(fake, *next(iter(cells_)))[1])

    def test_position_brackets_are_taken_out_on_the_cell_and_on_its_neighbours(self):
        found, tiles = self.board('brackets-w1.png')
        self.assertEqual(set(found.position), {(0, 4), (5, 4)})
        for (x, y), colour in (((0, 4), 'wood'), ((5, 4), 'light'), ((1, 4), 'water'), ((0, 3), 'dark')):
            mask, why = mark_guard.explained(found, x, y)
            self.assertEqual(why, '')
            self.assertFalse(mark_guard.judge(tiles[6 * y + x], colour, 'normal', CLEAN, bottom=y == 4)[0], (x, y))
            self.assertEqual(mark_guard.judge(tiles[6 * y + x], colour, 'normal', CLEAN, bottom=y == 4, mask=mask), OPEN, (x, y))

    def test_a_mask_does_not_hide_a_mark_on_the_rune(self):
        found, tiles = self.board('brackets-w1.png')
        mask, _ = mark_guard.explained(found, 5, 4)
        marked = tiles[29].copy()
        marked[30:60, 30:60] = CELL['weathered-light'][30:60, 30:60]     # the white burst in the middle of the bracket rune
        self.assertFalse(mark_guard.judge(marked, 'light', 'normal', CLEAN, bottom=True, mask=mask)[0])
        found, tiles = self.board('goend-096.png')
        mask, _ = mark_guard.explained(found, 4, 2)
        marked = tiles[16].copy()
        marked[30:60, 30:60] = CELL['weathered-dark'][30:60, 30:60]
        self.assertFalse(mark_guard.judge(marked, 'dark', 'normal', CLEAN, mask=mask)[0])

    def test_a_cell_far_from_every_mark_has_no_mask(self):
        found, _ = self.board('goend-096.png')
        self.assertEqual(mark_guard.explained(found, 3, 0), (None, ''))

    def test_go_without_end_takes_nothing_out(self):
        found, tiles = self.board('goend-096.png')
        alone = marks.Marks(found.go, None, set(), set(), set(), {})
        mask, why = mark_guard.explained(alone, 5, 1)
        self.assertEqual((mask, why), (None, ''))


# the board of the gate tests: (name of the fixture cell, what the test does with it); the other cells are filled with clean runes
LAYOUT = {(0, 0): 'clean-water', (1, 0): 'weathered-water', (2, 0): 'plain-water', (3, 0): 'clean-fire', (4, 0): 'weathered-fire', (5, 0): 'plain-fire',
          (0, 1): 'clean-light', (1, 1): 'weathered-light', (2, 1): 'plain-light', (3, 1): 'noentry-light', (4, 1): 'glow-light', (5, 1): 'glow-fire',
          (0, 2): 'clean-dark', (1, 2): 'weathered-dark', (2, 2): 'plain-dark', (3, 2): 'clean-heart', (4, 2): 'grid-heart', (5, 2): 'clean-wood'}
FILL = ('clean-wood', 'clean-heart', 'clean-dark', 'clean-light', 'clean-fire', 'clean-water')
USER = [(0, 0, 'water'), (3, 0, 'fire'), (0, 1, 'light'), (0, 2, 'dark'), (3, 2, 'heart'), (5, 2, 'wood')]   # the cells that the user confirms as normal: the clean runes
MARKED = [(1, 0, 'water'), (4, 0, 'fire'), (1, 1, 'light'), (1, 2, 'dark')]                                  # the weathered runes, each with its true colour
PLAIN = [(2, 0, 'water'), (5, 0, 'fire'), (2, 1, 'light'), (2, 2, 'dark')]


class Board(Store):
    """A private review folder with a 540x1170 capture whose 30 cells are recorded rune pictures (the fixture cells). The review crops are cut from the doubled frame, as on the phone."""

    GUARD = True   # the real guard (the synthetic stores of the older tests take it out)

    @classmethod
    def setUpClass(cls):
        half = np.zeros((1170, 540, 3), np.uint8)                       # a capture of the phone as the recorder makes it; only the board rows are filled
        cls.NAMES = [LAYOUT.get((n % 6, n // 6)) or FILL[(n + n // 6) % 6] for n in range(30)]
        cls.SMALL = [CELL[name] for name in cls.NAMES]                  # the live board of rule b: the 90 pixel cells of the capture
        half[620:1070] = np.vstack([np.hstack(cls.SMALL[6 * r:6 * r + 6]) for r in range(5)])
        cls.PNG = cv2.imencode('.png', half)[1].tobytes()
        # One frame file for all tests of the class, and the answers of the user made once and copied (each test still has its own review folder): the readers keep what they
        # read of a frame per file, so the 2340x1080 picture is decoded once and not for every item of every test.
        cls.SHARED = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.SHARED.cleanup)
        cls.RUN = Path(cls.SHARED.name) / 'run'
        cls.RUN.mkdir()
        (cls.RUN / 'ref.png').write_bytes(cls.PNG)
        cls.FULL = frame(cls.RUN / 'ref.png', True)                     # the doubled frame that the review crops are cut from (rune_data.frame)
        cls.TILES = [t.copy() for t in cells(cls.FULL)]
        cls.TEMPLATE = None

    def setUp(self):
        super().setUp()
        cls = type(self)
        self.run, self.frame = cls.RUN, cls.RUN / 'ref.png'
        if cls.TEMPLATE is None:
            for col, row, colour in USER:
                self.user(col, row, colour, 'normal')
            cls.TEMPLATE = Path(cls.SHARED.name) / 'review', dict(self.keys)
            shutil.copytree(self.review, cls.TEMPLATE[0])
        else:
            shutil.copytree(cls.TEMPLATE[0], self.review)
            self.keys = dict(cls.TEMPLATE[1])

    def recent(self, **environment):
        with env(**(environment or PHONE)):
            return silent(board_answers.recent, self.review, board=self.SMALL, similar=turn.answer_pixels)

    def rules(self, **environment):
        with env(**(environment or PHONE)):
            return silent(ks.KnownStates, self.review, context=dict(run='RUN-148', turn='turn-1'))

    def png(self, col, row):
        return cv2.imencode('.png', self.TILES[6 * row + col])[1].tobytes()

    def ordinary(self, flagged=(), **environment):
        """turn.ordinary on the board of the frame, with the saved answers of this store. The readers that start node or the classifier are stand-ins: the reader flags FLAGGED,
        no cell has a badge, no cell is enhanced. The gallery holds every cell but the weathered and the plain ones: a weathered rune goes to rule b, a plain one when the reader flags it."""
        labels = [INFO[name]['colour'].capitalize() for name in self.NAMES]
        asked = {(c, r) for c, r, _ in MARKED + PLAIN}
        gallery = [(labels[i], self.SMALL[i]) for i in range(30) if (i % 6, i // 6) not in asked]
        board = np.vstack([np.hstack(self.SMALL[6 * r:6 * r + 6]) for r in range(5)])
        import badge_kind
        with env(**(environment or PHONE)), patch.object(turn, 'reader_flags', lambda *a, **k: set(flagged)), patch.object(special_cells, 'badges_of', lambda frame: badge_kind.NONE), \
                patch.object(turn, 'enhanced_letters', lambda framed, cells_: {}):
            return silent(turn.ordinary, board, labels, gallery, review=self.review)


class Gate(Board):
    def test_the_colour_policy_alone_lets_every_weathered_answer_count(self):
        """The hole: the policy of the phone tests the colour only. Each weathered record passes it; only the guard is left."""
        import judge_policy
        for col, row, colour in MARKED:
            key = self.judged(col, row, colour, ['normal'], confidence=0.95)
            self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[key], judge_policy.load(), 'phone'), OPEN, (col, row))
        with env(**PHONE):
            self.assertEqual(len(judge_store.current(self.review)[0]), len(MARKED))

    def test_rule_b_does_not_get_a_weathered_answer_that_is_true_in_colour(self):
        for col, row, colour in MARKED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        for environment in (PHONE, EMULATOR, FAKE):
            found, err = self.recent(**environment)
            self.assertEqual([a for a in found if a['provisional']], [], environment)
            self.assertEqual(sorted(found.guard), sorted((c, r) for c, r, _ in MARKED))
            for why in found.guard.values():
                self.assertTrue(why.startswith('mark guard: the picture is not a clean normal'), why)
            self.assertEqual(err.count('REFUSED: mark guard'), len(MARKED), err)
            for col, row, colour in MARKED:
                self.assertIsNone(board_answers.match(found, self.SMALL[6 * row + col], col, row, colour.capitalize(), turn.answer_pixels))
        self.assertEqual(judge_store.uses(self.review), [])                    # nothing was used, nothing was logged

    def test_rule_b_still_gets_a_plain_answer(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        found, err = self.recent()
        self.assertEqual(sorted((a['col'], a['row'], a['colour']) for a in found if a['provisional']), sorted((c, r, colour.capitalize()) for c, r, colour in PLAIN))
        self.assertEqual(found.guard, {})
        said, _ = silent(board_answers.match, found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels)
        self.assertIn('PROVISIONAL judge answer', said[0])

    def test_the_cover_does_not_take_a_weathered_answer(self):
        for col, row, colour in MARKED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        for environment in (PHONE, EMULATOR, FAKE):
            rules, err = self.rules(**environment)
            self.assertEqual(len(rules.guard_refused), len(MARKED))
            self.assertEqual(rules._prov_crops, {})
            self.assertEqual(sum('REFUSED: mark guard' in line for line in rules.provisional_notes), len(MARKED))
            for col, row, colour in MARKED:
                ok, why = rules.covered(self.png(col, row))
                self.assertFalse(ok)
                self.assertIn('a provisional answer for these pixels was refused: mark guard', why)
        self.assertEqual(judge_store.uses(self.review), [])

    def test_the_cover_still_takes_a_plain_answer(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        rules, err = self.rules()
        self.assertEqual(rules.guard_refused, {})
        for col, row, colour in PLAIN:
            self.assertEqual(silent(rules.covered, self.png(col, row))[0], OPEN)

    def test_the_check_before_the_touch_names_the_guard(self):
        self.judged(1, 0, 'water', ['normal'], confidence=0.95)
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        with env(**PHONE):
            pre = special_cells.PreTouch(None, review=self.review)
            _, err = silent(pre._require, self.FULL, [(2, 0, 'Water+')])           # the plain rune: covered
            with self.assertRaises(special_cells.Refused) as refused:
                silent(pre._require, self.FULL, [(1, 0, 'Water+')])
        self.assertIn('1,0:Water+ (a provisional answer for these pixels was refused: mark guard', str(refused.exception))
        self.assertTrue(any('REFUSED: mark guard' in note for note in pre.notes))

    def test_the_cell_check_stops_on_the_weathered_rune_and_names_the_guard(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        self.judged(1, 0, 'water', ['normal'], confidence=0.95)
        with self.assertRaises(turn.Stop) as stop:
            self.ordinary()
        text = str(stop.exception)
        self.assertTrue(text.startswith('unknown_or_special_cell:1,0: a provisional answer was refused: mark guard: the picture is not a clean normal water rune'), text)

    def test_the_cell_check_takes_the_plain_runes_by_rule_b(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        for col, row, colour in MARKED:                                           # the user himself answers the weathered runes as normal: his word
            self.user(col, row, colour, 'normal')
        notes, err = self.ordinary(flagged=[(c, r) for c, r, _ in PLAIN])         # the reader flags the plain runes: only an answer opens them
        text = '\n'.join(notes)
        for col, row, colour in PLAIN:
            self.assertIn(f'cell {col},{row} {colour.capitalize()}: accepted by rule b (PROVISIONAL judge answer', text)
        for col, row, colour in MARKED:
            self.assertIn(f'cell {col},{row} {colour.capitalize()}: accepted by rule b (user answered', text)

    def test_a_user_answer_is_never_judged(self):
        for col, row, colour in MARKED:
            self.user(col, row, colour, 'normal')
        with patch.object(mark_guard, 'verdict', side_effect=AssertionError('the guard was asked about a user answer')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertEqual(found.guard, {})
        self.assertEqual(sorted((a['col'], a['row']) for a in found), sorted((c, r) for c, r, _ in USER + MARKED))
        for col, row, colour in MARKED:
            self.assertEqual(rules.covered(self.png(col, row)), OPEN)

    def test_without_a_provisional_record_the_guard_is_not_asked(self):
        with patch.object(mark_guard, 'verdict', side_effect=AssertionError('asked')), patch.object(mark_guard, 'Clean', side_effect=AssertionError('read')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertEqual(len(found), len(USER))
        self.assertEqual(rules.guard_refused, {})

    def test_the_no_entry_sign_and_the_glows_refuse_for_the_true_colour_and_for_the_colour_of_the_reader(self):
        cells_ = ((3, 1), (4, 1), (5, 1))                                      # the Light under the sign, the glowing Light, the burning Fire
        for what, colours in (('true', ('light', 'light', 'fire')), ('reader', ('fire', 'water', 'light'))):
            for state in ('normal', 'enhanced'):
                with self.subTest(colour=what, state=state):
                    for (col, row), colour in zip(cells_, colours):
                        self.judged(col, row, colour, [state], confidence=0.95)   # the newest record replaces the one before
                    found, _ = self.recent(**EMULATOR)                             # the emulator lets every colour and state count: only the guard is left
                    rules, _ = self.rules(**EMULATOR)
                    self.assertEqual([a for a in found if a['provisional']], [])
                    self.assertEqual(sorted(found.guard), sorted(cells_))
                    for col, row in cells_:
                        self.assertFalse(rules.covered(self.png(col, row))[0])
                        self.assertIn(ks.crop_hash(self.png(col, row)), rules.guard_refused)

    def test_an_enhanced_answer_needs_a_clean_enhanced_rune_of_the_user(self):
        self.judged(2, 0, 'water', ['enhanced'], confidence=0.95)                  # a plain picture, called enhanced; the user confirmed no enhanced Water
        found, _ = self.recent(**EMULATOR)
        rules, _ = self.rules(**EMULATOR)
        self.assertIn('the user has confirmed no clean enhanced water rune', found.guard[(2, 0)])
        self.assertIn('no clean enhanced water rune', next(iter(rules.guard_refused.values())))

    def test_a_clean_example_needs_the_normal_handling_and_the_state_alone(self):
        rules, _ = self.rules()
        self.assertEqual(sorted(base for base, _ in rules.clean_exemplars('normal')), sorted(colour for _, _, colour in USER))
        self.user(4, 2, 'heart', 'normal', handling='unknown')                    # the grid overlay, called normal with no handling rule: no clean example
        self.user(5, 1, 'fire', ['enhanced', 'race_mark'])                         # a state set that is not `enhanced` alone: no clean enhanced example
        rules, _ = self.rules()
        self.assertEqual(sorted(base for base, _ in rules.clean_exemplars('normal')), sorted(colour for _, _, colour in USER))
        self.assertEqual(rules.clean_exemplars('enhanced'), [])
        self.judged(1, 0, 'water', ['normal'], confidence=0.95)                    # refused by the guard
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)                    # a plain rune: it counts
        rules, _ = self.rules()
        self.assertEqual(len(rules._prov_crops), 1)
        self.assertEqual(len(rules.clean_exemplars('normal')), len(USER))         # a provisional answer is never an example, also when it counts

    def test_without_a_clean_rune_of_the_colour_nothing_opens(self):
        self.judged(5, 0, 'fire', ['normal'], confidence=0.95)
        self.assertEqual(self.recent()[0].guard, {})
        q.human_label(self.review, self.keys[(3, 0)], dict(base='fire', state=['enhanced'], handling=ORDINARY))   # the user changes his only clean Fire answer
        found, _ = self.recent()
        self.assertIn('the user has confirmed no clean normal fire rune', found.guard[(5, 0)])
        rules, _ = self.rules()
        self.assertIn('no clean normal fire rune', next(iter(rules.guard_refused.values())))

    def test_a_guard_that_cannot_run_refuses(self):
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        for broken in (patch.object(mark_guard, 'frame_marks', side_effect=ValueError('no frame')), patch.object(mark_guard, 'judge', side_effect=RuntimeError('boom')),
                       patch.object(ks.KnownStates, 'clean_exemplars', side_effect=OSError('gone'))):
            with broken:
                found, _ = self.recent()
                rules, _ = self.rules()
            self.assertIn('mark guard: the picture cannot be compared', found.guard[(2, 0)])
            self.assertEqual(len(rules.guard_refused), 1)
        with patch.object(mark_guard, 'verdict', side_effect=RuntimeError('boom')):
            found, _ = self.recent()
            rules, _ = self.rules()
        self.assertIn('mark guard: it cannot run', found.guard[(2, 0)])
        self.assertEqual([a for a in found if a['provisional']], [])
        self.assertIn('mark guard: it cannot run', next(iter(rules.guard_refused.values())))
        self.assertFalse(rules.covered(self.png(2, 0))[0])

    def test_the_guard_does_not_ask_who_wrote_the_record(self):
        key = self.judged(1, 0, 'water', ['normal'], confidence=0.95)
        record = judge_store.load(self.review)[key]
        clean = mark_guard.Clean(self.review)
        for who in ('judge:anthropic/claude-opus-5-5', 'app', 'user', '', None):
            ok, why = mark_guard.verdict(self.review, dict(record, who=who, model='x', confidence=1.0), clean)
            self.assertFalse(ok, who)
        other = self.judged(2, 0, 'water', ['normal'])
        plain = judge_store.load(self.review)[other]
        for who in ('judge:anthropic/claude-opus-5-5', 'app'):
            self.assertEqual(mark_guard.verdict(self.review, dict(plain, who=who), clean), OPEN)

    def test_a_record_whose_states_cannot_be_read_is_refused(self):
        key = self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        record = judge_store.load(self.review)[key]
        clean = mark_guard.Clean(self.review)
        self.assertEqual(mark_guard.verdict(self.review, record, clean), OPEN)
        for states in (None, 7, 'normal', [7], [None], {'normal': 1}):
            ok, why = mark_guard.verdict(self.review, dict(record, states=states), clean)
            self.assertFalse(ok, states)
            self.assertIn('no readable state', why)
        self.assertFalse(mark_guard.verdict(self.review, None, clean)[0])
        self.assertEqual(mark_guard.verdict(self.review, dict(record, states=[]), clean), OPEN)       # no state named = a plain rune: judged as normal
        self.assertFalse(mark_guard.verdict(self.review, dict(record, states=[], key='0' * 64), clean)[0])   # an item that does not exist

    def test_another_state_is_not_judged_and_counts_as_before(self):
        self.judged(1, 0, 'water', ['position'], confidence=0.95)
        with patch.object(mark_guard, 'judge', side_effect=AssertionError('judged')):
            rules, _ = self.rules(**EMULATOR)
        self.assertEqual(rules.guard_refused, {})
        self.assertEqual(silent(rules.kind_handling, 'position')[0], (ORDINARY, ''))


class SyntheticStore(Store):
    """The frame of the older judge tests (test_judge.Store): flat colours and no clean rune of the user. The real guard refuses every plain answer there, on every device
    class; that is why those tests take the guard out (Store.GUARD)."""

    GUARD = True

    def test_a_flat_colour_with_no_clean_rune_of_the_user_opens_nothing(self):
        self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        self.judged(1, 0, 'water', ['enhanced'], confidence=0.95)
        board = [cv2.resize(t, (90, 90), interpolation=cv2.INTER_AREA) for t in self.tiles]
        for environment in (EMULATOR, FAKE):
            with env(**environment):
                found, _ = silent(board_answers.recent, self.review, board=board, similar=lambda live, saved, bottom=False: True)
                rules, _ = silent(ks.KnownStates, self.review)
            self.assertEqual(list(found), [])
            self.assertEqual(sorted(found.guard), [(0, 0), (1, 0)])
            self.assertIn('the user has confirmed no clean normal fire rune', found.guard[(0, 0)])
            self.assertEqual(len(rules.guard_refused), 2)
            self.assertEqual(rules.lookup('fire', 'normal').token, None)

    def test_a_user_answer_for_a_flat_colour_makes_it_a_clean_example(self):
        self.user(1, 0, 'fire', 'normal')                                   # the next cell: nearly the same flat colour
        self.judged(0, 0, 'fire', ['normal'], confidence=0.95)
        with env(**EMULATOR):
            rules, _ = silent(ks.KnownStates, self.review)
        self.assertEqual(rules.guard_refused, {})
        self.assertEqual(silent(rules.covered, cv2.imencode('.png', self.tiles[0])[1].tobytes())[0], OPEN)


class WithoutTheGuard(Board):
    """The negative tests of Gate once more with the guard taken out in memory: the same records then open the same cells. So each refusal above is the guard's."""

    def setUp(self):
        super().setUp()
        out = patch.object(mark_guard, 'verdict', lambda review, record, clean_of: OPEN)
        out.start()
        self.addCleanup(out.stop)
        for col, row, colour in MARKED:
            self.judged(col, row, colour, ['normal'], confidence=0.95)

    def test_rule_b_gets_every_weathered_answer(self):
        for environment in (PHONE, EMULATOR, FAKE):
            found, _ = self.recent(**environment)
            self.assertEqual(sorted((a['col'], a['row']) for a in found if a['provisional']), sorted((c, r) for c, r, _ in MARKED))
            for col, row, colour in MARKED:
                said, _ = silent(board_answers.match, found, self.SMALL[6 * row + col], col, row, colour.capitalize(), turn.answer_pixels)
                self.assertIn('PROVISIONAL judge answer', said[0])

    def test_the_cover_takes_every_weathered_answer(self):
        rules, _ = self.rules()
        for col, row, colour in MARKED:
            self.assertEqual(silent(rules.covered, self.png(col, row))[0], OPEN)

    def test_the_check_before_the_touch_lets_the_weathered_rune_pass(self):
        with env(**PHONE):
            pre = special_cells.PreTouch(None, review=self.review)
            silent(pre._require, self.FULL, [(1, 0, 'Water+')])

    def test_the_cell_check_takes_the_weathered_runes_by_rule_b(self):
        for col, row, colour in PLAIN:
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        notes, _ = self.ordinary()
        text = '\n'.join(notes)
        for col, row, colour in MARKED:
            self.assertIn(f'cell {col},{row} {colour.capitalize()}: accepted by rule b (PROVISIONAL judge answer', text)

    def test_the_marks_of_order_136_open_with_the_colour_that_the_policy_takes(self):
        for (col, row), colour in (((3, 1), 'fire'), ((4, 1), 'water'), ((5, 1), 'light')):
            self.judged(col, row, colour, ['normal'], confidence=0.95)
        found, _ = self.recent(**EMULATOR)
        self.assertEqual(len([a for a in found if a['provisional']]), len(MARKED) + 3)


if __name__ == '__main__':
    unittest.main()
