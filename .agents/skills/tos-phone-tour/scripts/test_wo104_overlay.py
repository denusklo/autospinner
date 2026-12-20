"""Work order 104 (issue #57): the real overlay sends of 2026-12-16 through today's `drag.py --overlay NAME` path, the readers that were added, and the dangerous direction.

Replay-proven on the recorded frames of the main folder (phone/screenshots/gods-night/b, read only; skipped when they are not there):
  frost  精靈之力的共鳴 W2: m373, m375, m376       burn  千變萬化的贋造魔女 W1: m390, m391       grid  二人一體的暴風之舞 BOSS bar 2: m368
NOT proven on the phone: no send of the tool path with `--overlay` exists (the five sends landed under the commander's wrapper; issue #57 stays open for one live wave of each overlay).
No device, no adb, no wall-clock assertion.
"""
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import marks
import overlay_read
import replay93
import replay104
import special_cells

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
HAVE = B is not None and (B / 'cd375.ref.raw').is_file() and (B / 'cd390.ref.raw').is_file() and (B / 'cd368.ref.raw').is_file()
CLASSIFIER = HAVE and replay93.REVIEW is not None and (replay93.REVIEW / 'labels.csv').is_file()
PLAIN_FRAME = 'm399.ref.png'   # an ordinary board without an overlay


def plan_of(move):
    return (B / f'{move}.plan').read_text(encoding='utf-8', errors='replace')


def frame(name):
    return replay93.frame_of(B / name)


def swap_in(src_frame, source, target):
    """A copy of the 540x1170 frame in which the tile of cell SOURCE is pasted over cell TARGET (a rune of another colour appears there)."""
    out = src_frame.copy()
    marks.board(out)[90 * target[1]:90 * target[1] + 90, 90 * target[0]:90 * target[0] + 90] = marks.board(src_frame)[90 * source[1]:90 * source[1] + 90, 90 * source[0]:90 * source[0] + 90]
    return out


def other_colour_cell(readings, letters, target):
    """A cell that the picture reads and that has another colour than TARGET (to paste over it)."""
    return next(c for c in sorted(letters) if readings[c].letter is not None and readings[c].letter != letters[target])


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class SymbolReading(unittest.TestCase):
    def test_the_symbol_reads_the_frost_cells_that_the_hue_vote_cannot(self):
        """m375: the route cells 5,2 and 3,3 are pale hearts under the frost haze: the hue vote names nothing (630 and 531 saturated pixels, share 0.63 and 0.95), the symbol reads Heart."""
        letters = special_cells.plan_letters(plan_of('m375'))
        for name in ('cd375.ref.raw', 'drag-gate-1797419580178694300.raw'):
            f = frame(name)
            for cell in ((5, 2), (3, 3)):
                with self.subTest(name=name, cell=cell):
                    self.assertIsNone(marks.read_cell(f, *cell)[0])
                    reading = overlay_read.read_cell(f, *cell)
                    self.assertEqual((reading.letter, reading.how), (letters[cell], 'symbol'))

    def test_no_reading_of_the_recorded_overlay_boards_is_wrong(self):
        """The reference and the first three live captures of each of six overlay boards (840 cells, 329 of them read): a cell is read right or not at all, never as another colour than
        the typed board (the commander checked the typed boards cell by cell). The hue vote and the symbol are both used."""
        reads = wrong = 0
        for move in ('m368', 'm373', 'm375', 'm376', 'm390', 'm391'):
            ref = f'cd{move[1:]}.ref.raw'
            letters = special_cells.plan_letters(plan_of(move))
            for name in [ref] + replay104.lives_of(ref, f'{move}.plan')[:3]:
                for cell, reading in overlay_read.read_board(frame(name)).items():
                    if reading.letter is not None:
                        reads += 1
                        if reading.letter != letters[cell]:
                            wrong += 1
                            print('WRONG', move, name, cell, reading, letters[cell])
        self.assertGreater(reads, 300)
        self.assertEqual(wrong, 0)

    def test_two_readings_that_differ_are_a_conflict_and_name_nothing(self):
        f = frame('cd368.ref.raw')
        cell = (1, 1)   # Heart
        self.assertEqual(overlay_read.read_cell(f, *cell).letter, 'h')
        import symbol_runes
        with patch.object(symbol_runes, 'read_symbol', return_value=('Dark', 0.95, 0.60)):
            reading = overlay_read.read_cell(f, *cell)
        self.assertEqual((reading.letter, reading.how), (None, 'conflict'))
        self.assertIn('hue h', reading.note)
        self.assertIn('symbol d', reading.note)

    def test_a_conflict_on_a_kept_cell_refuses_with_both_readings_named(self):
        text = plan_of('m368')
        keep = drag.overlay_compare_cells(text, drag.route(text))
        import symbol_runes
        with patch.object(symbol_runes, 'read_symbol', return_value=('Dark', 0.95, 0.60)):
            with self.assertRaises(drag.GuardRefusal) as caught:
                drag.overlay_board_check(frame('cd368.ref.raw'), text, keep)
        self.assertIn('hidden by the overlay', str(caught.exception))
        self.assertIn('two readings differ', str(caught.exception))

    def test_the_flames_still_hide_their_cells_from_both_readers(self):
        f = frame('cd391.ref.raw')
        for cell in ((0, 2), (0, 3), (5, 3)):
            self.assertEqual(overlay_read.read_cell(f, *cell).letter, None, cell)

    def test_the_frost_haze_leaves_cells_hidden_on_every_capture_of_m373(self):
        """The commander's 16 refused sends (m373): no one of the 18 captures reads every cell of the route and the first batch (1,0 0,3 0,4 3,4 stay pale on all of them): the cell
        does not show between the pulses, the haze is steady. The refusal is right for this board."""
        text = plan_of('m373')
        keep = drag.overlay_compare_cells(text, drag.route(text))
        letters = special_cells.plan_letters(text)
        names = ['cd373.ref.raw'] + replay104.lives_of('cd373.ref.raw', 'm373.plan')
        self.assertEqual(len(names), 18)
        for name in names:
            readings = overlay_read.read_board(frame(name))
            self.assertTrue([c for c in keep if readings[c].letter != letters[c]], name)


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class FlagTests(unittest.TestCase):
    def test_a_plain_cell_under_the_grid_is_no_shield(self):
        f = frame('cd368.ref.raw')
        for cell, label in (((3, 0), 'Heart+'), ((5, 3), 'Heart+'), ((5, 1), 'Wood+'), ((2, 4), 'Dark+')):
            with self.subTest(cell=cell):
                ok, why = overlay_read.explain_flag(f, cell, label, {'grid'})
                self.assertTrue(ok, why)
                self.assertIn('glass-shield rim score', why)

    def test_a_real_glass_shield_is_never_taken_for_the_overlay(self):
        """m390 (2,0 and 1,1) and m391 (1,2 and 1,3) carry real shields under the flames (rim score 0.90): the `+` flag stays."""
        for name, cells in (('cd390.ref.raw', ((2, 0), (1, 1))), ('cd391.ref.raw', ((1, 2), (1, 3)))):
            f = frame(name)
            for cell in cells:
                ok, why = overlay_read.explain_flag(f, cell, 'Fire+', {'burn'})
                self.assertFalse(ok, why)
                self.assertIn('0.9', why)

    def test_a_real_no_entry_sign_is_not_excluded(self):
        for name, cell in (('p2a.ref.raw', (5, 2)), ('p2b.ref.raw', (5, 3))):
            path = SHOTS / 'preset-run' / 's4' / name
            if not path.is_file():
                self.skipTest('preset-run/s4 is not on this machine')
            ok, why = overlay_read.explain_flag(replay93.frame_of(path), cell, 'Water%', set())
            self.assertFalse(ok, why)
        ok, why = overlay_read.explain_flag(frame('cd391.ref.raw'), (0, 3), 'Wood%', {'burn'})
        self.assertTrue(ok, why)   # under the flames the sign score is 0.14: plain

    def test_a_real_shocked_cell_is_not_excluded_and_under_frost_the_lightning_test_is_not_used(self):
        shocked = frame('m32.ref.png')
        for cell in ((1, 0), (4, 0), (3, 1), (1, 4)):
            ok, why = overlay_read.explain_flag(shocked, cell, 'Water^', set())
            self.assertFalse(ok, why)
        ok, why = overlay_read.explain_flag(frame('cd375.ref.raw'), (3, 3), 'Water^', {'frost'})
        self.assertFalse(ok)
        self.assertIn('not valid under frost', why)
        ok, why = overlay_read.explain_flag(frame('cd368.ref.raw'), (1, 1), 'Water^', {'grid'})
        self.assertTrue(ok, why)

    def test_a_flag_without_a_picture_test_refuses_with_the_reason(self):
        f = frame('cd368.ref.raw')
        for label, word in (('Dark+&', 'curse badge'), ('Wood%$', 'flame test'), ('Fire#', 'frozen'), ('Fire~', 'iced'), ('Heart!', 'briar'), ('Light', 'no state letter'), ('Badge?Water/Dark', 'not a plain colour')):
            ok, why = overlay_read.explain_flag(f, (5, 0), label, {'grid'})
            self.assertFalse(ok, label)
            self.assertIn(word, why, label)

    def test_the_curse_flag_of_the_grid_cells_keeps_the_refusal_named(self):
        """m368 (grid): 5,0 and 5,4 are Dark runes flagged `Dark+&`; the curse badge signature distance is 45 to 54 there (the reader's limit is 55). No real badge is recorded, so no test: refused, named."""
        if not CLASSIFIER:
            self.skipTest('the review store is not on this machine')
        replay104.use_main_classifier()
        result = replay104.replay('m368', 'grid')
        self.assertEqual(result.stage, 'gate')
        self.assertIn('5,0 flag Dark+&', result.reason)
        self.assertIn('5,4 flag Dark+&', result.reason)
        self.assertNotIn('3,0 flag', result.reason)


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class OffTheRoute(unittest.TestCase):
    """Off the route and the first batch a reader flag is taken for the overlay (order 93), except a shield or a no-entry sign that the picture does not show to be absent."""
    def gate(self, label, score=None):
        text = plan_of('m390')
        keep = drag.overlay_compare_cells(text, drag.route(text))
        f = frame('cd390.ref.raw')
        pre = special_cells.PreTouch(None, review=Path('.'), route=drag.route(text), plan_text=text, overlay='burn', overlay_keep=keep)
        pre._flagged = [(0, 1, label)]
        seen = type('Seen', (), {'cells': {}})()
        import state_kinds
        with patch.object(state_kinds, 'blessed_score', return_value=score if score is not None else 0.2):
            return pre._overlay_cells(f, {(0, 1)}, marks.Marks(None, None, set()), seen)

    def test_a_flag_on_a_cell_off_the_route_is_taken_for_the_overlay(self):
        self.assertEqual(self.gate('Light$'), {(0, 1)})
        self.assertEqual(self.gate('Light+', score=0.30), {(0, 1)})

    def test_an_unclear_shield_off_the_route_refuses(self):
        for score in (0.62, 0.70, 0.90):
            with self.assertRaises(special_cells.Refused) as caught:
                self.gate('Light+', score=score)
            self.assertIn('flags a cell off the route', str(caught.exception))
            self.assertIn('glass-shield rim score', str(caught.exception))


# A board without any line of three, so that a few cells can be made "unverified" and the windows counted by hand.
PATTERN = [[(x + 2 * y) % 6 for x in range(6)] for y in range(5)]
NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart']


def synthetic_plan(path, extra='', shields=(), first=None):
    rows = [f'[TOS] BOARD_ROW{y}=' + ','.join(NAMES[v] for v in PATTERN[y]) for y in range(5)]
    text = '\n'.join(rows) + '\n[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in path) + '\n'
    got = overlay_read.first_dissolve(text, path)
    cleared = got[2] if first is None else first
    text += '[TOS] FIRST_WAVE_CLEARED=' + ' '.join(f'{x},{y}' for x, y in sorted(cleared)) + '\n'
    if shields:
        text += '[TOS] SHIELD_CELLS=' + ' '.join(f'{x},{y}' for x, y in shields) + ' (test)\n[TOS] SHIELD_RESULT=cleared 0 of %d (first batch 0); rule clear_none ok\n' % len(shields)
    return text + extra


class Exposure(unittest.TestCase):
    PATH = [(0, 0), (1, 0)]

    def test_the_synthetic_board_has_no_line_and_the_swap_makes_none(self):
        text = synthetic_plan(self.PATH)
        self.assertEqual(overlay_read.first_dissolve(text, self.PATH)[2], set())

    def test_nothing_unverified_costs_nothing(self):
        risk = overlay_read.exposure(synthetic_plan(self.PATH), self.PATH, set())
        self.assertEqual((risk.judged, risk.refused, risk.windows), (True, False, []))

    def test_unverified_cells_that_cannot_complete_a_line_cost_nothing(self):
        """Two unverified cells that are far from each other and whose neighbours differ: no window of three can form."""
        text = synthetic_plan(self.PATH)
        risk = overlay_read.exposure(text, self.PATH, {(5, 4)})
        # (5,4) has the windows (3,4)-(4,4)-(5,4) and (5,2)-(5,3)-(5,4); the verified cells of each hold two different colours, so none can form
        self.assertEqual((risk.judged, risk.refused, risk.windows), (True, False, []))
        self.assertIn('cannot complete any line', risk.why)

    def test_a_window_that_can_form_without_a_rule_line_is_damage_only(self):
        text = synthetic_plan(self.PATH)
        risk = overlay_read.exposure(text, self.PATH, {(3, 3), (4, 3)})   # with (5,3) verified, (3,3)-(4,3)-(5,3) can form
        self.assertTrue(risk.windows)
        self.assertFalse(risk.refused)
        self.assertIn('damage only', risk.why)

    def test_a_window_through_a_glass_shield_refuses_when_the_plan_has_a_shield_rule(self):
        board = overlay_read.first_dissolve(synthetic_plan(self.PATH), self.PATH)[0]
        shield = (2, 3)
        unverified = {(3, 3), (4, 3)}
        text = synthetic_plan(self.PATH, shields=[shield])
        risk = overlay_read.exposure(text, self.PATH, unverified)
        self.assertTrue(risk.refused, risk.why)
        self.assertTrue(risk.shield_windows)
        self.assertIn('glass-shielded rune', risk.why)
        far = synthetic_plan(self.PATH, shields=[(0, 4)])   # a shield that no possible window reaches
        self.assertFalse(overlay_read.exposure(far, self.PATH, unverified).refused)
        self.assertEqual(board[shield], board[shield])

    def test_a_window_with_another_first_batch_rule_line_refuses(self):
        for line in ('[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n', '[TOS] WANT_GROUP_RESULT=2 groups ok\n', '[TOS] START_PORTRAIT_RESULT=ok\n'):
            with self.subTest(line=line):
                text = synthetic_plan(self.PATH, extra=line)
                risk = overlay_read.exposure(text, self.PATH, {(3, 3), (4, 3)})
                self.assertTrue(risk.refused, risk.why)
                self.assertIn('rule line', risk.why)

    def test_the_touch_lines_are_no_rule_lines(self):
        text = synthetic_plan(self.PATH, extra='[TOS] TOUCH_RESULT=2 column(s) ok\n[TOS] TOUCH_TARGET=5\n')
        self.assertEqual(overlay_read.rule_lines(text), [])

    def test_a_route_that_does_not_reproduce_the_plan_cannot_be_judged(self):
        wrong = synthetic_plan(self.PATH, extra='[TOS] FIRST_WAVE_NO_RESULT=no Dark ok\n', first={(0, 0), (1, 0), (2, 0)})
        risk = overlay_read.exposure(wrong, self.PATH, {(3, 3)})
        self.assertEqual((risk.judged, risk.refused), (False, True))
        self.assertIn('cannot be judged', risk.why)
        quiet = synthetic_plan(self.PATH, first={(0, 0), (1, 0), (2, 0)})
        risk = overlay_read.exposure(quiet, self.PATH, {(3, 3)})
        self.assertEqual((risk.judged, risk.refused), (False, False))

    @unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
    def test_the_replay_of_the_route_reproduces_the_first_batch_of_every_recorded_plan_of_the_run(self):
        count = 0
        for plan in sorted(B.glob('m*.plan')):
            text = plan.read_text(encoding='utf-8', errors='replace')
            batch = special_cells.first_batch(text)
            if batch is None or not special_cells.plan_letters(text) or not re.search(r'^\[TOS\] PATH=', text, re.M):
                continue
            with self.subTest(plan=plan.name):
                self.assertEqual(overlay_read.first_dissolve(text)[2], batch)
            count += 1
        self.assertGreater(count, 60)

    @unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
    def test_the_burn_board_m390_costs_damage_only_and_no_window_reaches_its_shields(self):
        text = plan_of('m390')
        path = drag.route(text)
        keep = drag.overlay_compare_cells(text, path)
        line = drag.overlay_board_check(frame('cd390.ref.raw'), text, keep)
        self.assertIn('damage only', line)
        self.assertIn('no possible line reaches a glass-shielded rune', line)
        self.assertIn('cannot read: 0,0 5,0 0,1 5,1 0,2 5,2 0,3 5,3 0,4 5,4', line)


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class DangerousDirection(unittest.TestCase):
    """A board that CHANGED (a cascade, an enemy skill that converts runes, a new wave) sent as "only the overlay moved": recorded frames of each overlay, a rune of another colour
    pasted into a route cell, a first-batch cell, an ignored cell; a board of another wave under the same overlay; a frame without the overlay."""
    CASES = {'frost': ('m375', 'cd375.ref.raw'), 'burn': ('m390', 'cd390.ref.raw'), 'grid': ('m368', 'cd368.ref.raw')}

    def setUp(self):
        self.base = {}
        for overlay, (move, ref) in self.CASES.items():
            text = plan_of(move)
            path = drag.route(text)
            batch = special_cells.first_batch(text)
            f = frame(ref)
            readings = overlay_read.read_board(f)
            letters = special_cells.plan_letters(text)
            keep = set(path) | batch
            self.base[overlay] = dict(move=move, text=text, path=path, batch=batch, frame=f, readings=readings, letters=letters, keep=keep,
                                      reference=drag.read_board(B / ref))

    def changed(self, overlay, target):
        b = self.base[overlay]
        return swap_in(b['frame'], other_colour_cell(b['readings'], b['letters'], target), target)

    def test_a_changed_route_cell_refuses_under_each_overlay_at_both_layers(self):
        for overlay, b in self.base.items():
            target = b['path'][len(b['path']) // 2]
            with self.subTest(overlay=overlay, cell=target):
                live = self.changed(overlay, target)
                ignored = {(x, y) for y in range(5) for x in range(6)} - b['keep']
                bad, _ = drag.compare_boards(b['reference'], drag.board(live), tuple(ignored))
                self.assertIn(target, bad)   # the pixel comparison names the route cell
                with self.assertRaises(drag.GuardRefusal) as caught:
                    drag.overlay_board_check(live, b['text'], b['keep'])
                self.assertIn(f'{target[0]},{target[1]} plan', str(caught.exception))   # the reading names it too

    def test_a_changed_first_batch_cell_refuses_under_each_overlay(self):
        for overlay in ('frost', 'grid'):   # m390: the whole first batch lies on the route (the test above)
            b = self.base[overlay]
            only = sorted(b['batch'] - set(b['path']))
            self.assertTrue(only, overlay)
            target = only[0]
            with self.subTest(overlay=overlay, cell=target):
                live = self.changed(overlay, target)
                ignored = {(x, y) for y in range(5) for x in range(6)} - b['keep']
                bad, _ = drag.compare_boards(b['reference'], drag.board(live), tuple(ignored))
                self.assertIn(target, bad)
                with self.assertRaises(drag.GuardRefusal) as caught:
                    drag.overlay_board_check(live, b['text'], b['keep'])
                self.assertIn(f'{target[0]},{target[1]} plan', str(caught.exception))

    def test_a_changed_ignored_cell_that_the_picture_reads_refuses_too(self):
        """The pixel comparison does not look at an ignored cell, but the typed board is checked against EVERY cell that reads: a cascade that converts runes outside the route is seen as
        far as the picture reads (frost: 13 of the 18 ignored cells read, burn 5 of 15, grid 3 of 3)."""
        for overlay, b in self.base.items():
            ignored_read = [c for c in sorted(b['letters']) if c not in b['keep'] and b['readings'][c].letter == b['letters'][c]]
            self.assertTrue(ignored_read, overlay)
            target = ignored_read[0]
            with self.subTest(overlay=overlay, cell=target):
                live = self.changed(overlay, target)
                with self.assertRaises(drag.GuardRefusal) as caught:
                    drag.overlay_board_check(live, b['text'], b['keep'])
                self.assertIn(f'{target[0]},{target[1]} plan', str(caught.exception))

    def test_the_board_of_another_wave_under_the_same_overlay_refuses(self):
        """Real recorded changes: frost m375 (reference) against the live capture of m376, burn m390 against the captures of m391, grid m368 against the board after its own release (the cascade: no other grid board is recorded, m365's post, m366 and m367 are the same board as m368, so for the grid the
        'same overlay' cannot be shown and the frame has none)."""
        pairs = (('frost', ['drag-gate-1797419788990190400.raw']), ('burn', ['drag-gate-1797423128246158300.raw', 'cd391.ref.raw']), ('grid', ['drag-gate-1797414733094314500.post.raw']))
        for overlay, names in pairs:
            b = self.base[overlay]
            ignored = {(x, y) for y in range(5) for x in range(6)} - b['keep']
            for name in names:
                with self.subTest(overlay=overlay, live=name):
                    live = frame(name)
                    if overlay != 'grid':
                        self.assertIn(overlay, marks.find_overlays(live))   # it IS the same overlay: only the board changed
                    bad, _ = drag.compare_boards(b['reference'], drag.board(live), tuple(ignored))
                    self.assertTrue(bad, 'the pixel comparison of the kept cells must refuse')
                    self.assertTrue(set(bad) <= b['keep'])
                    with self.assertRaises(drag.GuardRefusal):
                        drag.overlay_board_check(live, b['text'], b['keep'])

    def test_a_live_frame_without_the_overlay_does_not_pass_the_limited_comparison(self):
        for overlay, b in self.base.items():
            with self.subTest(overlay=overlay):
                self.assertEqual(marks.find_overlays(frame(PLAIN_FRAME)), set())
                ignored, line = drag.overlay_ignored(frame(PLAIN_FRAME), overlay, b['text'], b['path'])
                self.assertEqual(ignored, set())
                self.assertIn('not recognised on the gate frame', line)

    def test_the_wrong_overlay_name_on_a_frame_with_another_overlay_limits_nothing(self):
        for overlay, wrong in (('frost', 'burn'), ('burn', 'grid'), ('grid', 'frost')):
            b = self.base[overlay]
            ignored, line = drag.overlay_ignored(b['frame'], wrong, b['text'], b['path'])
            self.assertEqual(ignored, set(), overlay)
            self.assertIn('not recognised', line)

    def test_an_unknown_overlay_name_is_refused_before_anything_else(self):
        for name in ('snow', 'FROST', 'blood', 'thorn', ''):
            with self.assertRaises(ValueError):
                drag.take_overlay_option(['--overlay', name])


@unittest.skipUnless(CLASSIFIER, 'the recordings of 2026-12-16 or the review store are not on this machine')
class TableOfTheRealSends(unittest.TestCase):
    """The table of work order 104 (point 1): the five sends of 2026-12-16 that went through the commander's wrapper, replayed through `drag.execute_plan(... overlay=NAME)` with its own
    PreTouch (the classifier of the main folder) and its own live-frame veto; `send_once` is a stub that applies compare_boards and the veto to the RECORDED live capture."""
    @classmethod
    def setUpClass(cls):
        import os
        cls.old_data, cls.old_inspect = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect
        replay104.use_main_classifier()

    @classmethod
    def tearDownClass(cls):
        import os
        special_cells.inspect = cls.old_inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def test_the_table(self):
        got = {move: (verdict, why) for move, _, verdict, why in replay104.table()}
        self.assertEqual(got['m390'][0], 'accepted')
        for move, words in (('m368', ('flag &', '5,0', '5,4')), ('m375', ('flag &', '4,1')), ('m376', ('0,3', 'hides')), ('m391', ('0,2', '0,3', '5,3', 'hides'))):
            with self.subTest(move=move):
                self.assertEqual(got[move][0], 'REFUSED at the gate frame')
                for word in words:
                    self.assertIn(word, got[move][1])

    def test_the_accepted_send_m390_refuses_each_dangerous_change_on_its_live_frame(self):
        live = frame('drag-gate-1797422859211123800.raw')
        text = plan_of('m390')
        path = drag.route(text)
        letters = special_cells.plan_letters(text)
        readings = overlay_read.read_board(live)
        batch = special_cells.first_batch(text)
        route_cell = path[len(path) // 2]
        keep = set(path) | batch
        readable_ignored = next(c for c in sorted(letters) if c not in keep and readings[c].letter == letters[c])
        cases = {'route cell': swap_in(live, other_colour_cell(readings, letters, route_cell), route_cell),
                 'ignored readable cell': swap_in(live, other_colour_cell(readings, letters, readable_ignored), readable_ignored),
                 'no overlay on the live frame': frame(PLAIN_FRAME)}
        ok = replay104.replay('m390', 'burn', frames=[('the recorded gate capture', live)])
        self.assertEqual(ok.verdicts, [('the recorded gate capture', 'ok')])
        for label, changed in cases.items():
            with self.subTest(label):
                result = replay104.replay('m390', 'burn', frames=[(label, changed)])
                self.assertEqual(result.stage, 'live', result.reason)
                self.assertNotEqual(result.verdicts[0][1], 'ok')
        route = replay104.replay('m390', 'burn', frames=[('r', cases['route cell'])]).verdicts[0][1]
        self.assertIn(f'{route_cell[0]}, {route_cell[1]}', route)   # compare_boards names the cell as a tuple
        # the pixel comparison refuses a plain board first; with the comparison switched off the veto alone says why
        self.assertIn('Board comparison refused', replay104.replay('m390', 'burn', frames=[('p', cases['no overlay on the live frame'])]).verdicts[0][1])
        self.assertIn('no longer recognised', replay104.replay('m390', 'burn', frames=[('p', cases['no overlay on the live frame'])], compare=False).verdicts[0][1])

    def test_frost_and_grid_through_the_same_stub_once_the_flag_question_is_settled(self):
        """The flags `&` and `$` of the reader have no picture test (m368, m375 stay refused at the gate). To exercise everything ELSE of the gate on those two overlays the flag question is
        answered by a stub (as the commander's HAND look would): the reading, the limited comparison, the typed-board check and the exposure must then pass on the recorded capture and
        refuse the same three changes."""
        with patch.object(overlay_read, 'explain_flag', return_value=(True, 'settled by hand in this test')):
            for move, overlay, gate in (('m368', 'grid', 'drag-gate-1797414733094314500.raw'), ('m375', 'frost', 'drag-gate-1797419580178694300.raw')):
                live = frame(gate)
                text = plan_of(move)
                path = drag.route(text)
                letters = special_cells.plan_letters(text)
                readings = overlay_read.read_board(live)
                keep = set(path) | special_cells.first_batch(text)
                route_cell = path[len(path) // 2]
                with self.subTest(move=move):
                    ok = replay104.replay(move, overlay, frames=[('gate', live)])
                    self.assertEqual((ok.stage, ok.verdicts), ('live', [('gate', 'ok')]), ok.reason)
                    for label, changed in (('route cell', swap_in(live, other_colour_cell(readings, letters, route_cell), route_cell)), ('no overlay', frame(PLAIN_FRAME))):
                        result = replay104.replay(move, overlay, frames=[(label, changed)])
                        self.assertEqual(result.stage, 'live', result.reason)
                        self.assertNotEqual(result.verdicts[0][1], 'ok', label)


if __name__ == '__main__':
    unittest.main()
