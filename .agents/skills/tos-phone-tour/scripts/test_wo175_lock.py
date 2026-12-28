"""Work order 175, part 1 (issue #168): a board with locked runes (弱化符石) from the planning capture to the touch-down. The glow of a locked rune moves, so two captures of one still board are never equal.
Fixtures of recorded boards (make_wo175_fixtures.py), a fake phone; no recording of the main folder is needed.

  Accepted  the recorded pairs of one still board
  Refused   each change of the board between the two captures that the work order names
  Only      a board with a lock and another mark keeps the exact comparison
  Planning  the marks of the solver, the board on which nothing may clear, the plan that clears nothing
  Gate      special_cells.PreTouch on a board with locked runes
  Send      spin_one.py and turn.py up to the touch-down
"""
import contextlib
import io
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scratch
import fake_device
import glow_board
import marks
import special_cells
import spin_one
import test_wo175_light as light
import turn
from turn import Stop

setUpModule, tearDownModule = scratch.module_fixtures()
frame, put, tile, plain, recorded = light.frame, light.put, light.tile, light.plain, light.recorded
WOOD6, SEVEN = light.WOOD6, light.SEVEN
WOOD6_BOARD = 'lfhwfw hdggdg fhfhwh lfdghl fldggw'.replace(' ', '')
SEVEN_BOARD = 'lgwwgf hhfdgw hghfhd gwfllw hfhddg'.replace(' ', '')
SEARCH = ['--search-ms=0', '--search-states=20000']


def names(letters):
    return [turn.NAMES[c] for c in letters]


def swapped(picture, one, other):
    out = picture.copy()
    put(out, one, tile(picture, other))
    return put(out, other, tile(picture, one))


def check(planning, live, letters=WOOD6_BOARD):
    """The answer of glow_board.check for two frames, with the locked runes of the first one."""
    return glow_board.check(planning, live, marks.find_locked(planning), names(letters))


class Accepted(unittest.TestCase):
    def test_the_recorded_pairs_of_one_still_board(self):
        for one, other, letters in (('wood6', 'wood6-live', WOOD6_BOARD), ('wood6-phone', 'wood6-phone-live', WOOD6_BOARD), ('seven', 'seven-live', SEVEN_BOARD)):
            for planning, live in ((one, other), (other, one), (one, one)):
                self.assertIsNone(check(frame(planning), frame(live), letters), (planning, live))
            self.assertFalse(np.array_equal(marks.board(frame(one)), marks.board(frame(other))))   # what the exact comparison asked


class Refused(unittest.TestCase):
    """Each on a live capture that is right but for the one change."""
    def setUp(self):
        self.planning, self.live = frame('wood6'), frame('wood6-live')

    def refused(self, live, words, planning=None, letters=WOOD6_BOARD):
        answer = check(self.planning if planning is None else planning, live, letters)
        self.assertIsNotNone(answer)
        self.assertRegex(answer, words)

    def test_a_locked_rune_that_changed_its_colour(self):
        for colour in ('Light', 'Heart', 'Water', 'Fire', 'Dark'):
            other = next(picture for name, picture, y, _ in recorded('lock') if name == colour and y < 4)
            self.refused(put(self.live.copy(), (3, 1), other), f'the locked rune 3,1 is {colour} on the live capture, Wood on the planning capture')

    def test_the_colour_of_the_plan_counts(self):
        letters = WOOD6_BOARD[:9] + 'h' + WOOD6_BOARD[10:]
        self.refused(self.live, 'the locked rune 3,1 is Wood on the live capture, Wood on the planning capture, and the plan has Heart', letters=letters)

    def test_a_locked_rune_that_lost_its_glow(self):
        self.refused(put(self.live.copy(), (3, 3), plain('Wood')), '3,3 without the lock glow')

    def test_a_plain_rune_that_got_it(self):
        glowing = next(picture for name, picture, y, _ in recorded('lock') if name == 'Light' and y < 4)
        self.refused(put(self.live.copy(), (0, 0), glowing), '0,0 with a lock glow that is new')

    def test_one_more_and_one_less(self):
        """The board of the plan has five, the live one six; and the other way round."""
        five = put(self.planning.copy(), (3, 3), plain('Wood'))
        self.refused(self.live, '3,3 with a lock glow that is new', planning=five)
        self.refused(put(self.live.copy(), (3, 3), plain('Wood')), '3,3 without the lock glow')

    def test_two_cells_that_changed_places(self):
        self.refused(swapped(self.live, (2, 1), (0, 0)), r'2,1 without the lock glow; 0,0 with a lock glow that is new')   # a locked one and a plain one
        self.refused(swapped(self.live, (1, 1), (3, 2)), r'not the same rune on both captures: 1,1 \(plain Dark, now plain Heart\); 3,2')   # two beside locked ones
        self.refused(swapped(self.live, (0, 3), (1, 3)), 'not the same rune on both captures: 0,3 .* 1,3')   # two that no glow reaches
        self.refused(swapped(self.live, (0, 1), (4, 2)), r'\d+ pixels changed that no light of a locked rune reaches, in the cells 0,1 4,2')   # two enhanced ones: this reader names neither
        seven, other = frame('seven'), frame('seven-live')
        self.refused(swapped(other, (2, 3), (0, 4)), 'the locked rune 2,3 is Heart on the live capture, Fire', planning=seven, letters=SEVEN_BOARD)   # two locked ones of different colours

    def test_another_board_with_the_same_glowing_cells(self):
        other = self.live.copy()
        rest = [(x, y) for y in range(5) for x in range(6) if (x, y) not in WOOD6]
        for one, two in zip(rest, rest[1:] + rest[:1]):
            put(other, one, tile(self.live, two))
        self.assertEqual(set(marks.find_locked(other)), WOOD6)
        self.refused(other, 'not the same rune on both captures')

    def test_a_picture_inside_an_effect_of_the_game(self):
        """The same board a second earlier, while the enemy locks the runes: its stars fly over the board. The six runes glow already."""
        self.refused(frame('wood6-stars'), '3,1 without the lock glow', planning=frame('wood6-phone'))
        stars = put(frame('wood6-stars'), (3, 1), tile(frame('wood6-phone-live'), (3, 1)))   # and without the star on 3,1
        self.assertEqual(marks.find_locked(stars), dict.fromkeys(WOOD6, 'Wood'))
        self.refused(stars, 'not the same rune on both captures: 5,0 .* 4,3', planning=frame('wood6-phone'))
        dim = self.live.copy()
        dim[620:1070] = dim[620:1070] // 2
        self.refused(dim, 'without the lock glow')
        flash = self.live.copy()
        flash[620:1070] = cv2.add(flash[620:1070], np.full((450, 540, 3), 12, np.uint8))
        self.refused(flash, 'not the same rune on both captures')
        faint = self.live.copy()
        faint[620:1070] = cv2.add(faint[620:1070], np.full((450, 540, 3), 2, np.uint8))
        self.refused(faint, 'pixels changed that no light of a locked rune reaches')

    def test_a_mark_that_came_on_a_locked_rune_or_beside_it(self):
        dirty = self.live.copy()
        dirty[620 + 90 + 30:620 + 90 + 38, 270 + 40:270 + 48] = 0   # 3,1
        self.refused(dirty, '3,1 without the lock glow')
        dirty = self.live.copy()
        dirty[620 + 90 + 42:620 + 90 + 48, 360 + 42:360 + 48] = 0   # the middle of 4,1, between two locked ones: 36 pixels, too few to call it another rune
        self.refused(dirty, '36 pixels changed that no light of a locked rune reaches, in the cells 4,1')

    def test_the_limits_beside_a_locked_rune_are_the_recorded_ones(self):
        """From 48 px on nothing may change, from 27 px on 4 levels; nearer 147 pixels of a cell by more than 60 levels and 352 by more than 16."""
        self.assertEqual((glow_board.QUIET, glow_board.STILL, glow_board.FAINT, glow_board.SPARKLES), (48, 27, 4, {16: 352, 60: 147}))
        base = self.planning
        board = marks.board(base)

        def with_light(rows, columns, levels):
            out = base.copy()
            part = marks.board(out)[rows, columns]
            part[:] = np.where(board[rows, columns] < 128, board[rows, columns] + np.uint8(levels), board[rows, columns] - np.uint8(levels))
            return out
        # 0,2 has its nearest locked cell two columns away (2,1): 90 px; 1,2 lies beside 2,1 (its corner) and the columns 180 - 48 = 132 on
        self.assertRegex(check(base, with_light(slice(200, 201), slice(40, 41), 1)), '1 pixels changed that no light of a locked rune reaches, in the cells 0,2')
        self.assertRegex(check(base, with_light(slice(140, 141), slice(180 - 48, 180 - 47), 1)), 'in the cells 1,1')
        self.assertIsNone(check(base, with_light(slice(140, 141), slice(180 - 47, 180 - 46), 1)))
        self.assertIsNone(check(base, with_light(slice(140, 141), slice(180 - 27, 180 - 26), 4)))
        self.assertRegex(check(base, with_light(slice(140, 141), slice(180 - 27, 180 - 26), 5)), 'in the cells 1,1')
        self.assertIsNone(check(base, with_light(slice(140, 141), slice(180 - 26, 180 - 25), 5)))
        # a patch of light beside the locked 2,1: rows 100 on, the last columns of 1,1
        self.assertIsNone(check(base, with_light(slice(110, 131), slice(180 - 7, 180), 70)))   # 147 pixels
        self.assertRegex(check(base, with_light(slice(110, 132), slice(180 - 7, 180), 70)), 'the cell 1,1 beside a locked rune changed too much: 154 pixels by more than 60 levels')
        self.assertIsNone(check(base, with_light(slice(110, 154), slice(180 - 8, 180), 20)))   # 352 pixels
        self.assertRegex(check(base, with_light(slice(110, 155), slice(180 - 8, 180), 20)), 'the cell 1,1 beside a locked rune changed too much: 360 pixels by more than 16 levels')

    def test_the_distance_counts_from_the_edge_of_the_nearest_locked_cell(self):
        far = glow_board.distance({(2, 1), (5, 4)})
        self.assertEqual((far[90, 180], far[179, 269], far[89, 180], far[90, 179], far[80, 170], far[90, 270], far[400, 449], far[0, 0]), (0, 0, 1, 1, 10, 1, 1, 180))


class Only(unittest.TestCase):
    def test_only_a_board_with_locked_runes_and_nothing_else_special(self):
        marked = turn.mark_info(frame('seven'))
        self.assertEqual(glow_board.only(marked), SEVEN)
        self.assertIsNone(glow_board.only(None))
        self.assertIsNone(glow_board.only(dict(marked, locked=[])))
        for key, value in (('route', ((0, 0), (5, 4))), ('blocked', ['Water']), ('plain', {(0, 0): 'Light'}), ('soft', {(0, 0): 'iced'}), ('exempt', {**marked['exempt'], (0, 0): 'Light'})):
            self.assertIsNone(glow_board.only(dict(marked, **{key: value})), key)
        for others in ([(0, 0)], {(0, 0): 'w#'}, {(1, 1): 'd@'}):   # sticky or shocked, frozen, shielded cells
            self.assertIsNone(glow_board.only(marked, others))


class Planning(unittest.TestCase):
    def test_the_solver_gets_every_locked_colour(self):
        marked = turn.mark_info(frame('seven'))
        self.assertEqual(marked['locked'], sorted(SEVEN))
        self.assertEqual(marked['exempt'], SEVEN)
        self.assertEqual([f for f in marked['flags'] if not f.startswith('--mark')], ['--avoid-clear=d,f,g,h', '--avoid-clear-penalty=99'])

    def test_the_light_on_the_wood_is_no_shape_for_the_cell_reader(self):
        """Issue #184: the reader of the cells did not get the locked ones, so turn.py stopped before it planned. Beside runes without a lock the same light stays the border of a shape: a stop."""
        gallery = turn.atlas()
        self.assertEqual(turn.inspect_cells(frame(light.made.lit_left('twenty')), gallery, 60), turn.inspect_cells(frame('twenty'), gallery, 60))
        with self.assertRaisesRegex(Stop, 'ABORT=puzzle_outline_uncertain'):
            turn.inspect_cells(frame(light.made.lit_left('wood6')), gallery, 60)

    def test_a_board_on_which_every_colour_is_locked_stops_before_the_search(self):
        """The first board of 弱化符石: all 30 runes are locked. The solver gave a path that clears nothing, or it took the glow for the outline of a shape (10 of 21 recorded pictures)."""
        board = frame('thirty')
        with self.assertRaisesRegex(Stop, 'plan_handoff:locked_runes_cleared: each rune type that has runes enough for a group on this board has a locked rune'):
            spin_one.start_end_marks(board, [], None)
        marked = turn.mark_info(frame('seven'))
        self.assertIsNone(turn.free_of_locks(frame('seven'), marked, []))   # Light and Water are free
        self.assertIsNone(turn.free_of_locks(board, None, []))

    def test_a_colour_with_too_few_runes_is_no_free_one(self):
        board = frame('thirty')
        for cell in ((0, 0), (5, 0)):   # two plain Dark runes; the four other Dark ones become locked Fire runes
            put(board, cell, plain('Dark'))
        fire = next(picture for name, picture, y, _ in recorded('lock') if name == 'Fire')
        for i, letter in enumerate(light.THIRTY):
            if letter == 'd' and (i % 6, i // 6) not in ((0, 0), (5, 0)):
                put(board, (i % 6, i // 6), fire)
        marked = turn.mark_info(board)
        self.assertNotIn('Dark', marked['exempt'].values())
        with self.assertRaisesRegex(Stop, 'locked_runes_cleared'):
            turn.free_of_locks(board, marked, [])
        self.assertIsNone(turn.free_of_locks(board, marked, ['--2-match=d']))   # two are enough for a team that clears Dark in twos
        self.assertIsNone(turn.free_of_locks(board, marked, ['--convert=start:3']))   # and so are two when the first runes that the finger touches turn into the type of the start rune
        put(board, (1, 0), np.zeros((90, 90, 3), np.uint8))   # a rune that nobody reads can be a Dark one: the solver decides
        self.assertIsNone(turn.free_of_locks(board, turn.mark_info(board), []))

    def test_a_plan_that_clears_nothing_is_no_plan(self):
        """20 locked runes of five colours: the best path that keeps them all is a path that clears nothing, a lost turn."""
        board = frame('twenty')
        marked, log = turn.mark_info(board), Path(tempfile.mkdtemp()) / 'plan.log'
        path, labels = turn.dry(board, ['--max-moves=30', *SEARCH, *marked['flags']], 60, log)
        text = log.read_text(encoding='utf-8-sig')
        self.assertRegex(text, r'AVOID_CLEAR_RESULT=\S+ locked_cleared=0 ')
        with self.assertRaisesRegex(Stop, 'plan_handoff:locked_runes_cleared: the best path that keeps every locked rune clears nothing'):
            turn.check_marked_plan(marked, path, labels, text, {})

    def test_a_locked_rune_is_never_an_enhanced_one(self):
        note = dict(letter='d', name='Dark', rgb=(0, 0, 0), classifier=('dark', 'enhanced', 0.1), by='classifier')
        board = put(frame('seven'), (0, 1), next(picture for name, picture in turn.enhanced_atlas() if name == 'Dark'))
        import enhanced
        with patch.object(enhanced, 'resolve', lambda full, cells, *a, **kw: {tuple(c): note for c in cells}):
            self.assertEqual(set(turn.enhanced_letters(board, [(3, 4), (0, 1), (2, 3)])), {(0, 1)})
            pre = special_cells.PreTouch(None, sticky={})
            self.assertEqual(set(pre._enhanced_notes(board, [(3, 4), (0, 1), (2, 3)])), {(0, 1)})

    def test_a_locked_rune_with_the_haze_is_not_called_sticky(self):
        """21 of 30 recorded pictures of these boards stopped with sticky_look_unnamed: a locked Water or Heart rune has the haze too."""
        import state_kinds
        board = frame('thirty')
        hazy = {cell for cell in marks.sticky_look(board)}
        self.assertTrue(hazy)
        self.assertTrue(all(state_kinds.hazy(tile(board, cell)) for cell in hazy))
        with patch.object(special_cells, 'inspect', lambda f, *a, **kw: [(x, y, 'Water^') for x, y in hazy]):
            self.assertEqual(turn.sticky_marks(board, False), ({}, []))


class Gate(unittest.TestCase):
    PLAN = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(names(SEVEN_BOARD[6 * y:6 * y + 6])) for y in range(5)) + '\n[TOS] AVOID_CLEAR_RESULT=Fire:0 locked_cleared=0 attack_loss_percent=0 predicted_all_waves ok\n'

    def judged(self, text, flagged=()):
        """The cells that PreTouch._rune_states explains on the board of seven locked runes; FLAGGED: what the node reader says."""
        pre = special_cells.PreTouch(None, route=[(0, 0), (1, 0)], plan_text=text, sticky={})
        return pre._rune_states(frame('seven'), marks.analyse(frame('seven')), set(flagged))

    def test_a_plan_on_a_board_with_locked_runes_counts_them_flagged_or_not(self):
        """The node reader calls a locked Fire rune a plain one: before, a typed plan on such a board was not asked for the count."""
        self.assertEqual(self.judged(self.PLAN, [(2, 3), (3, 4), (0, 0)]), {(2, 3), (3, 4)})
        self.assertEqual(self.judged(self.PLAN), set())
        for text, words in ((self.PLAN.replace('AVOID', 'NO'), 'the plan must avoid clearing them'), (self.PLAN.replace('locked_cleared=0', 'locked_cleared=1'), 'The plan clears 1 locked rune')):
            with self.assertRaisesRegex(special_cells.Refused, words):
                self.judged(text)

    def test_the_plan_must_have_the_colour_of_each_locked_rune(self):
        """The median hue called 79 of 114 locked Heart runes Dark: the gate now reads the saved rune below the glow."""
        row = self.PLAN.splitlines()[4]
        wrong = self.PLAN.replace(row, row.replace('Heart,Fire,Heart', 'Heart,Fire,Dark'))
        self.assertNotEqual(wrong, self.PLAN)
        with self.assertRaisesRegex(special_cells.Refused, r'The plan has d at \(2, 4\) but the locked rune there is Heart'):
            self.judged(wrong)

    def test_a_locked_rune_with_the_haze_is_no_stop_cell(self):
        """state_kinds names a hazy rune sticky when it is close to an answered example. The route may move a locked rune (the owner's way, live on 2026-12-27)."""
        import state_kinds
        board = frame('seven')
        seen = state_kinds.Recognised({(2, 4): [state_kinds.Seen('sticky', 0.5, True, 'glow haze')]}, {})
        found = marks.analyse(board)
        pre = special_cells.PreTouch(None, route=[(2, 4), (2, 3)], plan_text=self.PLAN, sticky={})
        with patch.object(special_cells.PreTouch, '_stop_answer', lambda self, state, cells: 'do not touch'):
            self.assertEqual(pre._kinds(board, found, set(), set(), seen), set())
            found.locked = {}
            with self.assertRaisesRegex(special_cells.Refused, 'The plan route starts on the sticky cell 2,4'):
                pre._kinds(board, found, set(), set(), seen)


class Send(unittest.TestCase):
    """The real tools on the fake phone, up to the touch-down packet."""
    def send(self, tool, planning, live):
        raw = lambda image: cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()   # noqa: E731
        phone, text = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw(planning)], gate=raw(live), post=None)], advance_on_drag=False), io.StringIO()
        with phone.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            with contextlib.suppress(fake_device.RecordingEnded):
                tool()
        return [event for d in phone.drags for event in d.events], text.getvalue()

    def enhanced(self, f, *a):
        return {(0, 1): 'h', (1, 2): 'h', (4, 2): 'w'}, []   # the three enhanced runes of the board: the cell classifier is no part of the repository

    def spin(self, live, planning=None, more=()):
        run = Path(tempfile.mkdtemp())
        notes = {(0, 1): 'Heart', (1, 2): 'Heart', (4, 2): 'Water'}
        with patch.object(turn, 'enhanced_marks', self.enhanced), patch.object(turn, 'enhanced_letters', lambda framed, cells: {c: dict(name=notes[c]) for c in cells if c in notes}), \
                patch.object(turn, 'enhanced_describe', lambda cell, note: 'a test'), patch.object(special_cells.PreTouch, '_enhanced', lambda self, f, flagged: set(notes) & flagged):
            def tool():
                try:
                    spin_one.run(run, 'x', [*SEARCH, *more])
                except Stop as stop:
                    print(stop)
            touches, said = self.send(tool, frame('wood6') if planning is None else planning, live)
        return touches, said, (run / 'x.log').read_text(encoding='utf-8-sig')

    def test_spin_sh_plays_the_recorded_pair_and_refuses_a_changed_rune(self):
        """The pair of the move that the exact comparison refused on 2026-12-27."""
        touches, said, log = self.spin(frame('wood6-live'))
        self.assertTrue(touches, said)
        self.assertRegex(log, r'AVOID_CLEAR_RESULT=Wood:0 locked_cleared=0 ')
        self.assertRegex(log, r'(?m)^\[TOS\] FIRST_WAVE_CLEARED=\d')
        marked, moved = frame('wood6-live'), frame('wood6-live')
        marked[620 + 270 + 30:620 + 270 + 38, 270 + 40:270 + 48] = 0   # a mark on the locked rune 3,3, and one pixel of the rune 0,2: the comparison of the send (2,025 pixels for each cell) lets both pass
        moved[620 + 200, 40] ^= 1
        for live, words in ((marked, 'The locked board changed after planning: the locked runes are not the ones of the plan: 3,3 without the lock glow'),
                            (moved, 'The locked board changed after planning: 1 pixels changed that no light of a locked rune reaches, in the cells 0,2')):
            touches, said, _ = self.spin(live)
            self.assertEqual(touches, [], said)
            self.assertIn(words, re.sub(r'\s+', ' ', said))

    def test_a_locked_rune_that_is_sticky_too(self):
        """Review 175, M1: no route enters such a rune. On the planning capture it stops the plan; when the slime comes after the plan, the touch is refused."""
        cells = {(2, 1): 0, (3, 1): 0, (5, 1): 0, (3, 3): 0, (3, 4): 0, (4, 4): 0}
        sums = [(cell, light.both('Wood', tile(frame('wood6'), cell), 'Water', sticky)) for cell in cells for of, sticky, _, _ in recorded('splash') if of == 'Water']
        with patch.object(light.rune_light, 'ROUGH', dict.fromkeys(light.COLOURS, (999, 999, 999))):
            cell, picture = next((cell, picture) for cell, picture in sums if light.look(picture, cell[1]).kind == 'lock')   # one that read as a lock alone before
        planning, live = put(frame('wood6'), cell, picture), put(frame('wood6-live'), cell, picture)
        self.assertEqual(set(marks.find_locked(planning)), WOOD6 - {cell})
        self.assertIn(f'{cell[0]},{cell[1]} without the lock glow', check(frame('wood6'), live))
        touches, said, log = self.spin(live, planning)
        self.assertEqual((touches, re.findall(r'(?m)^\[TOS\] PATH=', log)), ([], []), said)
        self.assertRegex(said, f'{cell[0]},{cell[1]}')

    def test_the_fast_loop_does_the_same(self):
        board, route = names(WOOD6_BOARD), [(0, 0), (1, 0)]
        hud = dict(hp=[120, 200], enemy_cd=[2], cd_complete=True, warnings=[], buttons=[], dialog=[], transition=False, result=False)
        rows = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(board[6 * y:6 * y + 6]) for y in range(5))
        plan = rows + '\n[TOS] AVOID_CLEAR_RESULT=Wood:0 locked_cleared=0 ok\n[TOS] FIRST_WAVE_CLEARED=0,0 1,0 2,0\n[TOS] DRY_RUN=1 (no touch sent)\n'

        def dry(picture, flags, timeout, log, *more):
            self.assertIn('--avoid-clear=g', flags)
            log.write_text(plan, encoding='utf-8')
            return route, board

        def loop():
            run = Path(tempfile.mkdtemp())
            cv2.imwrite(str(run / 'ref.png'), frame('wood6'))
            with patch.object(turn, 'dry', dry), patch.object(turn, 'scan', lambda f, reader: dict(hud)), patch.object(turn.screen, 'engine', lambda: None), patch.object(turn, 'shadow', lambda image: None), \
                    patch.object(turn, 'ordinary', lambda *a, **kw: []), patch.object(turn, 'enhanced_marks', self.enhanced):
                turn.main([str(run), '--wave-ref', str(run / 'ref.png')])
        touches, said = self.send(loop, frame('wood6'), frame('wood6-live'))
        self.assertTrue(touches, said)
        moved = frame('wood6-live')
        moved[620 + 200, 40] ^= 1
        touches, said = self.send(loop, frame('wood6'), moved)
        self.assertEqual(touches, [], said)
        self.assertIn('board_did_not_settle:locked:1 pixels changed that no light of a locked rune reaches, in the cells 0,2', said)


if __name__ == '__main__':
    unittest.main()
