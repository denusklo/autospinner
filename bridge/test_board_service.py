"""Work order 161 (issue #144): the board pane through the HTTP interface of the bridge: `reading`, `cells`, the square of the pane, the records of a played set, and the memory. PROTOCOL.md, "The board
pane"; the parts without a service are in test_board_pane.py. No recordings, no saved answer of the user, no device, no adb: the frames are those of test_bridge.py, the answer store is a made-up one in a
temporary folder, and the planner, the reader, the cell check and the gate are the real ones."""
import ast
import contextlib
from hashlib import sha256
import json
import os
from pathlib import Path
import queue
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (the service, the app and the frames of the bridge tests)
import test_editor_table as te  # noqa: E402  (the made-up boards and the made-up answer store)
import board_pane  # noqa: E402
import core  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import editor_table  # noqa: E402
import enhanced  # noqa: E402
import first_live  # noqa: E402
import judge_store  # noqa: E402
import numpy as np  # noqa: E402
import owner_cells  # noqa: E402
import phone_texts  # noqa: E402
import plan_replay  # noqa: E402
import review_queue  # noqa: E402
import special_cells  # noqa: E402
import spin_one  # noqa: E402
import state_kinds  # noqa: E402
import turn  # noqa: E402

LETTERS = [''.join(turn.PLAIN[6 * y:6 * y + 6]) for y in range(5)]   # of the gallery board tb.PLAIN


RECORDED = {entry['name']: n for n, entry in enumerate(json.loads((tb.FIX / 'wo160' / 'cells.json').read_text(encoding='utf-8')))}   # the recorded cells of work order 160, one row of 90x90 pictures


def with_cell(name, *cells, board=tb.PLAIN):
    """BOARD with the recorded cell NAME at each place of CELLS: a cell of fixtures/wo160, or a crop of a rune state (phone/tools/fixtures/state-kinds)."""
    out = board.copy()
    if name in RECORDED:
        n = RECORDED[name]
        picture = cv2.imread(str(tb.FIX / 'wo160' / 'cells.png'))[:90, 90 * n:90 * n + 90]
    else:
        picture = cv2.resize(cv2.imread(str(state_kinds.FIXTURES / f'{name}.png')), (90, 90), interpolation=cv2.INTER_AREA)
    for cell in cells:
        te.cell_of(out, *cell)[:] = picture
    return out


SPOT, SPOTS = te.spotted((2, 2)), te.spotted((2, 2), (4, 3))   # a mark that no reader names on a plain rune: the check of the cells refuses it after the search
WEATHERED = with_cell('weathered-wood', (3, 0))                # the reader of the board says `Wood+`: a mark without a name, and no colour of the PC
GLOW = te.holding('run8-c2-board.png', (3, 0), 3, 0)           # a glowing rune: the reader of the board says `Water^`, whatever its colour is
FROZEN = with_cell('frozen-full1', (1, 3))
HEARTS = tb.PLAIN.copy()                                       # three frozen Hearts in a row (review 161): the reader of the board says `Dark+`, and no reader names the pink crystal
for _x in (1, 2, 3):
    te.cell_of(HEARTS, _x, 2)[:] = cv2.imread(str(tb.FIX / 'wo160' / 'frozen.png'))[:, :90]
SKULL = with_cell('skull-water', (4, 1))
SIGNED = with_cell('noentry-light', (2, 3))                    # a Light rune under the orange no-entry sign
DIMMED = tb.PLAIN.copy()                                       # a Wood rune that is a little darker than the limit for a clean LIGHT rune: the tools ask that of a Light rune alone
te.cell_of(DIMMED, 4, 2)[:] = (te.cell_of(DIMMED, 4, 2) * 0.9).astype(np.uint8)


def with_square(picture, left_out=()):
    """The raw bytes of PICTURE with the square of the pane on it, without the points LEFT_OUT."""
    out = drag.raw_frame(picture).copy()
    x, y = board_pane.SQUARE[0] // 2, board_pane.SQUARE[1] // 2
    out[y:y + board_pane.SIZE // 2, x:x + board_pane.SIZE // 2] = (255, 0, 255)
    for n in left_out:
        out[board_pane.POINTS[n]] = (45, 45, 45)
    return tb.raw(out)


def under_grid(board=tb.PLAIN, phase=0.1):
    """The raw bytes of a capture of BOARD under the green grid 結界地型 at PHASE of its pulse (work order 164: the measured picture of the grid)."""
    return tb.raw(spin_one.grid_board.lay(drag.raw_frame(tb.frame(board)), phase))


def cell(at, base, touch=True):
    return dict(cell=at, base=base, touch=touch)


class Pool(tb.nodepool.Pool):
    """The node processes of the service. The same search for the same picture is asked once: a fixed number of states gives the same path each time, and these tests plan a few boards again and again."""
    SEARCHES = {}

    def _once(self, cmd, data, timeout, take):
        key = sha256(data).digest()
        if not take:
            return super()._once(cmd, data, timeout, take)
        if key not in self.SEARCHES:
            self.SEARCHES[key] = super()._once(cmd, data, timeout, take)
        return self.SEARCHES[key]


class Pane(tb.Http):
    """A service that writes its records into a made-up store. The enhanced rune of GLOW stays a glow that the tools cannot name."""
    @classmethod
    def setUpClass(cls):
        cls.stack = contextlib.ExitStack()
        cls.addClassCleanup(cls.stack.close)
        super().setUpClass()
        cls.service.bridge.speeds['full'] = (('--search-ms=0', '--search-states=5000'), None)   # what a path is worth is no matter here
        cls.service.bridge.speeds['shapes'] = (('--search-states=100000',), None)   # a rule for L shapes takes no --search-ms
        cls.service.bridge.seam.pool.close()
        cls.service.bridge.seam.pool = Pool()
        cls.stack.enter_context(patch.object(tb.nodepool, 'MEMORY', 40))
        cls.review = te.store(Path(cls.tmp.name).resolve() / 'answers')
        cls.stack.enter_context(editor_table.answers_from(cls.review.parent))
        cls.stack.enter_context(patch.object(enhanced, 'resolve', lambda *a, **kw: {}))
        cls.service.bridge.records = cls.review

    def log(self):
        return (self.session.folder / 'actions.log').read_text(encoding='utf-8')

    def refused(self, answer, code):
        self.assertIn('refused', answer, answer)
        self.assertEqual(answer['refused']['code'], code, answer)
        return answer['refused']

    def asked(self, board=SPOT):
        """A preview session whose plan stopped on a rune of BOARD that the PC does not know. Returns the refusal."""
        self.app.start()
        return self.refused_plan(board)

    def refused_plan(self, board):
        answer = self.app.plan(tb.frame(board))
        self.refused(answer, 'unknown_rune')
        return answer

    def set(self, answer, *cells, **fields):
        """The plan again on the frame of the reading of ANSWER, with the runes that the owner set."""
        return self.app.plan(frame=answer['reading']['frame'], cells=list(cells), **fields)

    def records(self):
        return {record['cell']: record for record in judge_store.load(self.review).values()}


class Reading(Pane):
    def test_health_names_the_feature(self):
        self.assertEqual(self.app.get('health'), dict(service='bridge', protocol=1, features=['options', 'board', 'twos_stay', 'turned_runes', 'nobody_looks', 'long_list', 'use_count']))

    def test_a_plan_has_what_the_pc_reads(self):
        self.app.start()
        plan = self.app.plan(tb.frame())
        self.assertEqual(plan['reading'], dict(frame='f1', rows=LETTERS, marks={}, cells=[], known=[]))
        self.assertEqual((plan['board'], 'first_live_kind' in plan), (LETTERS, False))
        again = self.app.plan(frame='f1')   # by its ID, as the re-plan of the app
        self.assertEqual(again['reading'], plan['reading'])

    def test_a_refusal_after_the_reading_has_it(self):
        for name, board, cell_, letter, word in (('the check of the cells, after the search', SPOT, (2, 2), 'w', '?'), ('the reader of the board', WEATHERED, (3, 0), '?', '?'), ('a glow', GLOW, (3, 0), '?', 'glow'),
                                                 ('a state without an answer of the owner', FROZEN, (1, 3), '?', 'frozen')):
            with self.subTest(name):
                self.app.start()
                answer = self.app.plan(tb.frame(board))
                self.assertIn('refused', answer)
                reading = answer['reading']
                self.assertEqual((reading['frame'], reading['cells'], reading['known']), ('f1', [], []))
                self.assertEqual(reading['marks'], {board_pane.text_of(cell_): word})
                x, y = cell_
                rows = [list(row) for row in LETTERS]
                rows[y][x] = letter
                self.assertEqual(reading['rows'], [''.join(row) for row in rows])

    def test_no_reading_when_the_pc_did_not_read_the_board(self):
        self.app.start()
        answer = self.app.plan(tb.taken(tb.frame(), 1)) if hasattr(tb, 'taken') else self.app.plan(tb.frame(), device=dict(awake=False, game_foreground=True, display='1080x2340'))
        self.assertNotIn('reading', answer)   # refused before the frame was looked at
        self.assertIn('refused', answer)
        go_end = cv2.imread(str(tb.FIX / 'wo127' / 'glass-cd399-board.png'))
        with patch.object(tb.seam.Seam, 'plan', side_effect=tb.seam.FramesNeeded):   # GO and END marks: the tools ask for more captures
            need = self.app.plan(tb.frame(go_end))
        self.assertIn('need', need)
        self.assertNotIn('reading', need)
        dark = (tb.PLAIN * 0.2).astype(np.uint8)
        answer = self.app.plan(tb.frame(dark))
        self.assertIn('refused', answer)
        self.assertNotIn('reading', answer)   # the reader names no rune on a darkened board

    def test_a_refusal_before_the_search_keeps_the_reading_of_the_same_frame(self):
        self.app.start()
        plan = self.app.plan(tb.frame())
        self.app.post('session/wave', dict(step='same', flags={'--end': '0,0'}))
        answer = self.app.plan(frame='f1', exclude=[plan['plan']])   # the rules fix the end cell: refused before the search, on a frame that the PC has read
        self.refused(answer, 'no_alternative')
        self.assertEqual(answer['reading'], plan['reading'])
        self.assertNotIn('reading', self.app.plan(tb.frame(), device=dict(awake=False, game_foreground=True, display='1080x2340')))   # a new picture that nobody read

    def test_a_fault_of_the_reading_changes_no_plan(self):
        self.app.start()
        with patch.object(board_pane, 'look', side_effect=RuntimeError('made up')):
            plan = self.app.plan(tb.frame())
        self.assertIn('plan', plan)
        self.assertNotIn('reading', plan)
        self.assertIn('no reading for the board pane: RuntimeError: made up', self.log())
        self.assertEqual(len(self.pane_faults), 1)   # every other test of a service fails on such a line (test_bridge.Http)
        del self.pane_faults[:]


class Cells(Pane):
    def test_a_set_rune_gives_the_plan_and_the_go(self):
        first = self.asked()
        self.assertEqual(first['refused']['cells'], ['2,2'])
        plan = self.set(first, cell('2,2', 'w'))
        self.assertIn('plan', plan, plan)
        self.assertEqual(plan['reading'], dict(first['reading'], cells=[cell('2,2', 'w')]))
        self.assertEqual((plan['first_live_kind'], plan['auto']), ('owner_cells', None))
        self.assertEqual(plan['warnings'][:2], ['first live use (owner_cells): this board has runes that you set. No live wave has proven how the PC plays that: look at the path before Go', 'Your runes: 2,2 Water.'])
        answer = self.app.confirm(plan['plan'], lambda: tb.frame(SPOT))
        self.assertTrue(answer['go'], answer)
        self.assertEqual(answer['path'], plan['path'])

    def test_the_set_replaces_what_the_pc_reads_and_is_the_plan_of_the_tool(self):
        """Any cell can be set. The board of the plan has the colour of the owner, `rows` keeps the one of the PC, and the path is the one of spin_one.run with the same `owner_cells`."""
        self.app.start()
        self.app.plan(tb.frame())
        given = [cell('4,3', 'h'), cell('0,0', 'd', False)]
        plan = self.app.plan(frame='f1', cells=given)
        self.assertEqual(plan['reading'], dict(frame='f1', rows=LETTERS, marks={}, cells=[given[1], given[0]], known=[]))   # the echo in the order of the board
        self.assertEqual((plan['board'][3][4], plan['board'][0][0], plan['reading']['rows'][3][4]), ('h', 'd', LETTERS[3][4]))
        self.assertIn('Your runes: 0,0 Dark (not touched); 4,3 Heart.', plan['warnings'])
        self.assertNotIn('0,0', plan['path'])
        folder, seen = Path(self.tmp.name) / 'tool', []
        folder.mkdir()
        shot = tb.frame()
        self.bridge.seam.plan(folder, 't001', ['--combo-policy=auto', *tb.FEW], [shot], lambda call: seen.append(call) or 1, {(0, 0): ('d', False), (4, 3): ('h', True)})
        self.assertEqual([f'{x},{y}' for x, y in seen[0]['path']], plan['path'])

    def test_the_whole_set_each_time(self):
        first = self.asked()
        self.assertIn('plan', self.set(first, cell('2,2', 'w')))
        for fields in ({}, dict(cells=[])):
            answer = self.app.plan(frame=first['reading']['frame'], **fields)   # nothing is kept from the request before
            self.refused(answer, 'unknown_rune')
            self.assertEqual(answer['reading'], first['reading'])

    def test_another_unknown_rune_keeps_the_set(self):
        first = self.asked(SPOTS)
        answer = self.set(first, cell('2,2', 'w'))
        self.assertEqual(self.refused(answer, 'unknown_rune')['cells'], ['4,3'])
        self.assertEqual(answer['reading']['cells'], [cell('2,2', 'w')])
        self.assertEqual(answer['reading']['marks'], {'2,2': '?', '4,3': '?'})
        self.assertIn('plan', self.set(answer, cell('2,2', 'w'), cell('4,3', LETTERS[3][4])))

    def test_not_valid_is_status_400(self):
        first = self.asked()
        good = cell('2,2', 'w')
        for bad in ('2,2:w', dict(good), [good, good], [good] * 31, [dict(good, cell='6,0')], [dict(good, cell='2,5')], [dict(good, cell='2, 2')], [dict(good, cell=[2, 2])], [dict(good, base='x')], [dict(good, base='W')],
                    [dict(good, base='wf')], [dict(good, base='')], [dict(good, touch=1)], [dict(good, touch='true')], [dict(good, touch=None)], [dict(good, more=1)], [dict(cell='2,2', base='w')], ['2,2'], [None]):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, '^400 .*cells'):
                self.app.plan(frame=first['reading']['frame'], cells=bad)
        with self.assertRaisesRegex(ValueError, '^400 .*cells: only with `frame`'):   # a new picture: nobody has seen what the PC reads on it
            self.app.plan(tb.frame(SPOT), cells=[good])
        with self.assertRaisesRegex(ValueError, '^400 .*unknown field'):   # a part of a plan request only
            self.app.post('session/wave', dict(step='same', cells=[good]))
        with self.assertRaisesRegex(ValueError, '^400 .*unknown field'):
            self.app.plan(frame=first['reading']['frame'], wave_step=dict(step='same', cells=[good]))
        self.assertIn('plan', self.set(first, good))   # the session and its frame are as before

    def test_a_frame_that_is_gone(self):
        first = self.asked()
        self.clock.forward(drag.ATTEMPT_SECONDS + 1)
        refused = self.refused(self.set(first, cell('2,2', 'w')), 'frame_gone')
        self.assertEqual((refused['again'], refused['phone']), ('new_plan', core.PHONE['frame_gone']))
        self.refused(self.app.plan(frame='f99', cells=[cell('2,2', 'w')]), 'frame_gone')

    def test_preview_only(self):
        """Auto-wave takes no set cell, holds nothing back in silence, and never gives a GO for a plan with one: the plan is refused, a wave step makes an open plan void, and a plan that stands there all the
        same gets no GO at the last check."""
        icon = self.app.start() or self.app.plan(tb.frame())['enemy_icon']
        first = self.asked()
        self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read=icon))
        refused = self.refused(self.set(first, cell('2,2', 'w')), 'preview_only')
        self.assertEqual((refused['again'], refused['phone'], refused['cells']), ('look', core.PHONE['preview_only'], []))
        plan = self.set(first, cell('2,2', 'w'), wave_step=dict(step='same', mode='preview'))   # the step of the app before Use
        self.assertIn('plan', plan, plan)
        self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read=icon))
        self.refused(self.app.confirm(plan['plan'], lambda: tb.frame(SPOT)), 'plan_gone')
        plan = self.set(first, cell('2,2', 'w'), wave_step=dict(step='same', mode='preview'))
        self.session.mode = 'auto-wave'   # no way leads here
        self.refused(self.app.confirm(plan['plan'], lambda: tb.frame(SPOT)), 'preview_only')
        self.assertNotIn('GO given', self.log())

    def test_a_named_mark(self):
        """The word of the reading is the name with which the tool refuses the set cell. With "Don't touch" a skull is taken and the route keeps out; a frozen rune and a glow are not, so the text does not send
        the owner to that box, before he has ticked it and after it (review 161B, N1)."""
        for board, at, letter, word, taken in ((FROZEN, '1,3', 'f', 'frozen', False), (GLOW, '3,0', 'l', 'glow', False), (SKULL, '4,1', 'w', 'skull', True)):
            with self.subTest(word):
                self.app.start()
                first = self.app.plan(tb.frame(board))
                self.assertEqual(first['reading']['marks'], {at: word})
                answer = self.set(first, cell(at, letter))
                refused = self.refused(answer, 'owner_cell_mark')
                self.assertEqual((refused['cells'], refused['again'], refused['phone']), ([at], 'look', phone_texts.LATER['owner_cell_mark' if taken else 'owner_cell_closed']))
                self.assertIn(f'owner_cell_mark:{at} {word}: ', refused['text'])
                self.assertEqual((answer['reading']['marks'], answer['reading']['cells']), ({at: word}, [cell(at, letter)]))
                answer = self.set(first, cell(at, letter, False))
                if taken:
                    self.assertIn('plan', answer, answer)
                    self.assertNotIn(at, answer['path'])
                else:
                    self.assertEqual(self.refused(answer, 'owner_cell_mark')['phone'], phone_texts.LATER['owner_cell_closed'])

    def test_the_first_refusal_says_that_no_word_helps(self):
        """Issue #153, L5: at a rune that the owner cannot set, the app said `Tap Board to set it.` behind the first refusal, and he made 6 taps for nothing. The words `Play this turn by hand.` take that hint
        away (Runes.hint of the app). A rune that he can set keeps the text of before."""
        closed, of_before = phone_texts.LATER['unknown_closed'], core.PHONE['unknown_rune']
        by_hand = re.search(r'BY_HAND = "(.+)"', (HERE.parent / 'android/app/src/main/kotlin/dev/autospinner/client/ui/Runes.kt').read_text(encoding='utf-8'))[1]
        self.assertIn(by_hand, closed)
        self.assertNotIn(by_hand, of_before)
        fog = tb.PLAIN.copy()
        te.cell_of(fog, 5, 0)[:] = cv2.resize(cv2.imread(str(HERE.parent / 'phone' / 'tools' / 'fixtures' / 'review-states' / 'fogged.png')), (90, 90), interpolation=cv2.INTER_AREA)
        for name, board, marks, phone in (('frozen', FROZEN, {'1,3': 'frozen'}, closed), ('a glow', GLOW, {'3,0': 'glow'}, closed), ('frozen Hearts that no reader names', HEARTS, dict.fromkeys(('1,2', '2,2', '3,2'), 'unclear'), closed),
                                          ('fog', fog, {'5,0': 'fog'}, closed),
                                          ('a mark that nobody names', SPOT, {'2,2': '?'}, of_before), ('a look without a name', WEATHERED, {'3,0': '?'}, of_before)):
            with self.subTest(name):
                answer = self.asked(board)
                self.assertEqual((answer['refused']['phone'], answer['reading']['marks']), (phone, marks), answer['refused'])
        self.app.start()   # the orange sign: the reader names it (issue #177), and the PC waits for the answer of the user about this colour
        answer = self.app.plan(tb.frame(SIGNED))
        self.assertEqual((self.refused(answer, 'answer_missing')['phone'], answer['reading']['marks']), (core.PHONE['answer_missing'], {'2,3': 'no-entry'}))
        icon = self.app.start() or self.app.plan(tb.frame())['enemy_icon']
        self.app.post('session/wave', dict(step='same', mode='auto-wave', icon_read=icon))
        answer = self.refused_plan(FROZEN)
        self.assertEqual((answer['refused']['phone'], answer['auto']['code'], answer['auto']['phone']), (closed, 'unknown_rune', closed), answer)   # the stop of auto-wave has the same words

    def test_a_mark_that_the_tools_see_with_the_colour_of_the_owner(self):
        """The orange no-entry sign on a Light rune (issue #177: the reader names it), and a rune that is only darker (work order 160: `dimmed`). Where the PC sees the mark itself, the pane has the word from
        the start. Where only the owner says Light, the answer with the stop has it; what the PC reads by itself does not change, and the next answer says that again."""
        for board, at, word, before in ((SIGNED, '2,3', 'no-entry', {'2,3': 'no-entry'}), (DIMMED, '4,2', 'dimmed', None)):
            self.app.start()
            first = self.app.plan(tb.frame(board))
            self.assertEqual(first['reading']['rows'][int(at[2])][int(at[0])], 'l' if before else 'g')
            self.assertEqual(first['reading']['marks'].get(at), (before or {}).get(at))
            for touch in (True, False):
                with self.subTest(at, touch=touch):
                    answer = self.set(first, cell(at, 'l', touch))
                    refused = self.refused(answer, 'owner_cell_mark')
                    self.assertEqual((refused['cells'], refused['phone']), ([at], phone_texts.LATER['owner_cell_closed']))
                    self.assertIn(f'owner_cell_mark:{at} {word}: ', refused['text'])
                    self.assertEqual(answer['reading'], dict(first['reading'], marks={**first['reading']['marks'], at: word}, cells=[cell(at, 'l', touch)]))
            other = self.set(first, cell(at, 'f'))   # directly after the stop, with another colour
            if before:   # the sign is on the rune: refused with its name for each colour
                self.assertIn(f'owner_cell_mark:{at} {word}: ', self.refused(other, 'owner_cell_mark')['text'])
                self.assertEqual(other['reading'], dict(first['reading'], marks={at: word}, cells=[cell(at, 'f')]))
            else:        # the tools take it, and the name of the stop before is gone (it would also keep the record of a played set away)
                self.assertIn('plan', other, other)
                self.assertEqual(other['reading'], dict(first['reading'], cells=[cell(at, 'f')]))
            self.assertEqual(self.app.plan(frame='f1')['reading'], first['reading'])

    def test_a_frozen_heart_that_no_reader_names(self):
        """Review 161, High: the word Heart on a frozen Heart gave a plan that counts on a combo that cannot come. Its picture is no look that is known as harmless (`unclear`, owner_cells.look_of): the
        pane says so before the owner sets a rune, and his word is refused with the text of the mark, with and without "Don't touch" (owner_cells.MARKS). What the PC reads does not change."""
        self.app.start()
        first, at = self.app.plan(tb.frame(HEARTS)), ['1,2', '2,2', '3,2']
        self.refused(first, 'unknown_rune')
        self.assertEqual((first['reading']['marks'], first['reading']['rows'][2]), (dict.fromkeys(at, 'unclear'), LETTERS[2][0] + '???' + LETTERS[2][4:]))
        self.assertIs(owner_cells.MARKS['unclear'][0], False)
        for touch in (True, False):
            for cells in (at, at[1:2]):
                with self.subTest(cells, touch=touch):
                    given = [cell(one, 'h', touch) for one in cells]
                    answer = self.set(first, *given)
                    refused = self.refused(answer, 'owner_cell_mark')
                    self.assertEqual((refused['cells'], refused['phone'], refused['again']), (cells, phone_texts.LATER['owner_cell_closed'], 'look'))
                    self.assertTrue(refused['text'].startswith('owner_cell_mark:' + '; '.join(f'{one} unclear' for one in cells) + ': '), refused['text'])
                    self.assertIn(f'unclear: not taken ({owner_cells.MARKS["unclear"][1]})', refused['text'])
                    self.assertEqual(answer['reading'], dict(first['reading'], cells=given))
        self.assertEqual(self.app.plan(frame='f1')['reading'], first['reading'])

    def test_every_other_stop_is_as_before(self):
        """A set cell opens no stop of the wave and no stop about the board: a shield without the decision of the wave, and fog (the reader names it, and no colour from outside goes behind it)."""
        te.told_by_user(self.review, te.picture(Path(self.tmp.name) / 'old', 'shield', with_cell('blessed-w4b-14', (1, 1), board=tb.other_board(3))), '1,1', 'light', 'blessed')
        fog = tb.PLAIN.copy()
        te.cell_of(fog, 5, 0)[:] = cv2.resize(cv2.imread(str(HERE.parent / 'phone' / 'tools' / 'fixtures' / 'review-states' / 'fogged.png')), (90, 90), interpolation=cv2.INTER_AREA)
        for board, code, word, given in ((with_cell('blessed-w4b-12', (5, 0)), 'shield_decision', 'shield', cell('0,0', 'd')), (fog, 'unknown_rune', 'fog', cell('5,0', 'd', False))):
            with self.subTest(code):
                self.app.start()
                before = self.app.plan(tb.frame(board))
                self.refused(before, code)
                self.assertEqual(before['reading']['marks'], {'5,0': word})
                answer = self.set(before, given)
                self.assertEqual((answer['refused'], answer['reading']), (before['refused'], dict(before['reading'], cells=[given])))

    def test_another_plan_works_with_the_set(self):
        first = self.asked()
        plan = self.set(first, cell('2,2', 'w'))
        other = self.set(first, cell('2,2', 'w'), exclude=[plan['plan']])
        self.assertIn('plan', other, other)
        self.assertNotEqual(other['path'][-1], plan['path'][-1])
        self.assertEqual((other['reading'], other['first_live_kind']), (plan['reading'], 'owner_cells'))
        self.refused(self.app.plan(frame=first['reading']['frame'], exclude=[plan['plan'], other['plan']]), 'unknown_rune')   # the set comes with each request

    def test_another_plan_beside_a_rune_that_must_not_be_touched(self):
        """Issue #159, N4: the closed rune and the end cells of the earlier plans go to the solver in ONE option (--no-end-cell). Without the older ones the same path would come again."""
        first, cells, plans = self.asked(), (cell('2,2', 'w'), cell('0,0', LETTERS[0][0], False)), []
        for _ in range(3):
            plan = self.set(first, *cells, **(dict(exclude=[p['plan'] for p in plans]) if plans else {}))
            self.assertIn('plan', plan, plan)
            plans.append(plan)
        self.assertEqual(len({tuple(p['path'][-1]) for p in plans}), 3)
        self.assertFalse([p['path'] for p in plans if '0,0' in p['path']])

    def test_the_second_search_has_the_set_too(self):
        """Issue #159, N4: when the short search of a fast session finds no plan, the same picture is searched once more, with the runes that the owner set."""
        real, calls, short = self.bridge.seam.plan, [], ('--search-ms=0', '--search-states=5000')

        def plan(*args, **kw):
            calls.append(kw['owner_cells'])
            if len(calls) == 1:
                raise turn.Stop('no_plan: made up')
            return real(*args, **kw)
        with patch.dict(self.bridge.speeds, fast=(short, short)):
            self.app.start(speed='fast')
            answer = self.refused_plan(SPOT)
            with patch.object(self.bridge.seam, 'plan', plan):
                self.assertIn('plan', self.set(answer, cell('2,2', 'w')))
        self.assertEqual(calls, [{(2, 2): ('w', True)}] * 2)

    def test_the_live_frame_is_judged_with_the_set(self):
        """The check of the live frame knows the set cells, also when an answer file changed since the plan and the planning frame is judged again (a new PreTouch); another board gets no GO."""
        special, store = special_cells, self.bridge.seam.answers
        seen, real, files = [], special.PreTouch.known_marks, store.files
        first = self.asked()
        for new_file in (False, True):
            plan = self.set(first, cell('2,2', 'w'), cell('3,0', 'l', False))
            self.assertIsNone(special.OWNER_CELLS)   # spin_one.run has ended
            self.assertEqual(self.session.plan['call']['owner_cells'], {(2, 2): ('w', True), (3, 0): ('l', False)})
            made = self.session.plan['call']['kept']['pre']
            changed = lambda review: dict(files(review), **{'a new answer file': (1, 1)})   # noqa: E731
            del seen[:]
            with patch.object(special.PreTouch, 'known_marks', lambda pre, frame, cells: seen.append((pre, dict(special.OWNER_CELLS or {}))) or real(pre, frame, cells)), \
                    patch.object(store, 'files', changed if new_file else files):
                answer = self.app.confirm(plan['plan'], lambda: tb.frame(SPOT))
            self.assertTrue(answer['go'], answer)
            self.assertEqual((answer['same_pixels'], len(seen)), (not new_file, 2 if new_file else 0))
            for pre, cells in seen:
                self.assertIsNot(pre, made)
                self.assertEqual((pre.owner, cells), ({(2, 2): ('w', True), (3, 0): ('l', False)},) * 2)
            self.assertIsNone(special.OWNER_CELLS)
            self.app.result(plan['plan'], None, touch='not_sent')
            first = self.asked()
        plan = self.set(first, cell('2,2', 'w'))
        self.refused(self.app.confirm(plan['plan'], lambda: tb.frame(tb.PLAIN)), 'board_changed')
        plan = self.app.plan(tb.frame())   # a plan without a set is judged without one, whatever stood there
        with patch.object(special, 'OWNER_CELLS', {(0, 0): ('w', True)}):
            del seen[:]
            with patch.object(store, 'files', changed), patch.object(special.PreTouch, 'known_marks', lambda pre, frame, cells: seen.append(dict(pre.owner)) or real(pre, frame, cells)):
                self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame())['go'])
        self.assertEqual(seen, [{}, {}])

    def test_a_wave_with_a_rule_for_l_shapes(self):
        """Work order 158: the solver for L shapes takes a set rune as any other one. It takes no cell that the route must keep out of, and the phone says so."""
        self.app.start(flags={'--l-groups': '1'}, speed='shapes')
        first = self.app.plan(tb.frame(SPOT))
        self.refused(first, 'unknown_rune')
        plan = self.set(first, cell('2,2', 'w'))
        self.assertIn('plan', plan, plan)
        self.assertEqual(plan['first_live_kind'], 'owner_cells')   # (work order 174: the L shapes have their live proof)
        self.assertRegex(plan['results']['L_GROUPS_RESULT'], r'^[1-9]/1 ok$')
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame(SPOT))['go'])
        self.app.start(flags={'--l-groups': '1'}, speed='shapes')
        self.app.plan(tb.frame(SPOT))
        refused = self.refused(self.app.plan(frame='f1', cells=[cell('2,2', 'w', False)]), 'no_plan')
        self.assertEqual(refused['phone'], 'The PC cannot make L shapes on a board with these marks. Play this turn by hand.')

    def test_the_kind_is_held_until_a_live_proof(self):
        self.assertEqual(first_live.HELD['owner_cells'][1], 'runes that you set')
        self.assertEqual(first_live.kinds(dict(owner_cells={(1, 1): ('w', False)}), [], ''), ['owner_cells'])
        self.assertEqual(first_live.kinds(dict(owner_cells={(1, 1): ('w', False)}, animated=((2, 2),)), [], ''), ['sticky', 'owner_cells'])   # beside another kind
        self.assertEqual(first_live.kinds(dict(owner_cells=None), [], ''), [])


class Grid(Pane):
    """A board under the green grid (work order 164) with runes that the owner sets: the stricter way. His word is about the pixels of one picture, and the grid pulses."""
    def test_the_reading_is_the_one_without_the_grid(self):
        self.app.start()
        plan = self.app.plan(under_grid())
        self.assertIn('plan', plan, plan)
        self.assertEqual((plan['warnings'][0], plan['board'], plan['reading']), (spin_one.FIRST_BATCH_LINE, LETTERS, dict(frame='f1', rows=LETTERS, marks={}, cells=[], known=[])))
        refused = self.asked_under_grid(SPOT)
        self.assertEqual((refused['refused']['cells'], refused['reading']), (['2,2'], dict(frame='f1', rows=LETTERS, marks={'2,2': '?'}, cells=[], known=[])))
        self.assertEqual(refused['refused']['phone'], phone_texts.LATER['unknown_closed'])   # issue #153: the pane cannot help here either (the next test)

    def asked_under_grid(self, board, phase=0.1):
        self.app.start()
        answer = self.app.plan(under_grid(board, phase))
        self.refused(answer, 'unknown_rune')
        return answer

    def test_no_set_cell_is_taken(self):
        first = self.asked_under_grid(SPOT)
        for touch in (True, False):
            with self.subTest(touch=touch):
                given = [cell('2,2', 'w', touch), cell('4,3', 'h')]
                answer = self.set(first, *given)
                refused = self.refused(answer, 'grid_with_mark')
                self.assertEqual((refused['phone'], refused['cells'], refused['again']), (phone_texts.LATER['owner_cell_grid'], ['2,2', '4,3'], 'look'))
                self.assertIn('under the green grid (結界地型) there is also: runes that the owner set at 2,2 4,3. No board with both was recorded', refused['text'])
                self.assertEqual(answer['reading'], dict(first['reading'], cells=given))
        self.assertNotIn('GO given', self.log())
        self.refused(self.app.plan(frame='f1'), 'unknown_rune')   # without a set cell the board is judged as before

    def test_it_stops_before_a_rune_that_the_pc_cannot_read(self):
        """`grid_cell_unread` comes before every reader, so this board has no reading; the stop of the set comes before it, so the owner hears why his word does not help."""
        self.app.start()
        grey = tb.PLAIN.copy()
        te.cell_of(grey, 3, 3)[:] = 128
        before = self.app.plan(under_grid(grey))
        self.refused(before, 'grid_cell_unread')
        self.assertNotIn('reading', before)
        self.refused(self.app.plan(frame='f1', cells=[cell('3,3', 'h')]), 'grid_with_mark')

    def test_the_check_before_the_touch_refuses_such_a_plan_too(self):
        """No way leads there: the tools make no plan with both."""
        path = Path(self.tmp.name) / 'grid.raw'
        path.write_bytes(under_grid())
        with patch.object(special_cells, 'OWNER_CELLS', {(2, 2): ('w', True)}):
            gate = special_cells.PreTouch(path, route=[(0, 0), (1, 0)], overlay=spin_one.grid_board.PLANNED)
            with self.assertRaisesRegex(special_cells.Refused, r'The owner set 2,2 on a board under the green grid: no board with both was recorded'):
                gate.preflight()

    def test_the_rule_of_the_wave_without_the_grid_on_the_picture(self):
        """The user says that the enemy text names the grid, and the picture shows an ordinary board: the set counts as on any board, and only the first batch does."""
        self.app.start(flags={'--overlay': 'grid'})
        self.assertEqual(self.app.plan(tb.frame(SPOT))['need']['code'], 'grid_hidden')   # work order 166: first the service asks for two more pictures
        first = self.app.plan(tb.again(tb.frame(SPOT), 2), tb.again(tb.frame(SPOT), 3))
        self.refused(first, 'unknown_rune')
        plan = self.set(first, cell('2,2', 'w'))
        self.assertIn('plan', plan, plan)
        self.assertEqual(plan['first_live_kind'], 'owner_cells')
        self.assertEqual(plan['warnings'][2:5], [spin_one.FIRST_BATCH_LINE, spin_one.GRID_UNSEEN_LINE, 'Your runes: 2,2 Water.'])   # behind the rules that are to check (a refusal came) and the first live kind
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame(SPOT))['go'])


class Merged(Pane):
    """The places where the runes that the owner sets (orders 160 and 161) and the green grid (orders 164 and 166) meet in one line. Each test fails when a merge takes the wrong side there."""
    RULE = {'--overlay': 'grid'}

    def test_the_time_limit_and_the_set_runes_do_not_change_places(self):
        """Each of the two orders had made its own value the SIXTH parameter of Seam.plan: the runes of the owner, and the time at which the last search of a climb must have ended. One in the place of the other
        was no error: a path without the word of the owner, or a climb without its limit."""
        seam_, calls, inside = self.bridge.seam, [], []
        real_plan, real_run = seam_.plan, spin_one.run

        def plan(*args, **kw):
            calls.append((len(args), kw))
            return real_plan(*args, **kw)

        def run(*args, **kw):
            inside.append((spin_one.SEARCH_UNTIL, kw.get('owner_cells')))
            return real_run(*args, **kw)
        with patch.object(seam_, 'plan', plan), patch.object(spin_one, 'run', run):
            answer = self.set(self.asked(), cell('2,2', 'w'))
        self.assertIn('plan', answer, answer)
        self.assertEqual([(n, sorted(kw)) for n, kw in calls], [(5, ['owner_cells', 'until'])] * 2)   # by name
        self.assertEqual([kw['owner_cells'] for _, kw in calls], [{}, {(2, 2): ('w', True)}])
        self.assertEqual(inside, [(calls[0][1]['until'], None), (calls[1][1]['until'], {(2, 2): ('w', True)})])   # and each reaches its place in the tools
        self.assertTrue(all(isinstance(until, float) for until, _ in inside), inside)
        self.assertIsNone(spin_one.SEARCH_UNTIL)
        for wrong in (dict(owner_cells=12.5), dict(until={(2, 2): ('w', True)})):
            with self.assertRaisesRegex(TypeError, '^Seam.plan: owner_cells is a dict of cells and until a time'):
                real_plan(Path(self.tmp.name), 't001', [], [tb.frame()], lambda call: 1, **wrong)

    def test_a_set_rune_of_a_kept_and_of_a_wished_type(self):
        """Work order 170: for `Never clear` and for `most` of `Clear a colour` the rune that the owner set has the colour that he gave it, as every other rune: no batch clears it, and the numbers of the wish have it."""
        there = sum(row.count('w') for row in LETTERS) + (LETTERS[2][2] != 'w')
        for flags, field in (({'--keep': 'w'}, 'kept'), ({'--clear-all': 'w,most'}, 'preferred')):
            with self.subTest(flags):
                self.app.start(flags=flags)
                first = self.app.plan(tb.frame(SPOT))
                self.refused(first, 'unknown_rune')
                plan = self.set(first, cell('2,2', 'w'))
                self.assertIn('plan', plan, plan)
                board = {(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}
                self.assertEqual((board[2, 2], list(board.values()).count('w')), ('w', there))
                after = plan_replay.moved(board, [tuple(map(int, at.split(','))) for at in plan['path']])
                cleared, left = [], after
                for batch in plan_replay.batches(after):
                    cleared.append(sum(left[at] == 'w' for at in batch.cells))
                    left = plan_replay.fallen(left, batch.cells)
                if field == 'kept':
                    self.assertEqual((sum(cleared), plan['results']['KEEP_RESULT'], plan['kept']['types']), (0, 'kept w ok', 'w'))
                else:
                    self.assertEqual(plan['preferred'], dict(types='w', cleared=sum(cleared), of=there, first_batch=cleared[0]))
                self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame(SPOT))['go'])

    def test_a_set_rune_asks_for_no_other_picture(self):
        """The rule `Green grid` and a picture that does not show it: without a set rune the service asks for two more pictures. The word of the owner is about the picture that he looked at."""
        first = self.asked()
        answer = self.set(first, cell('2,2', 'w'), flags=self.RULE)
        self.assertNotIn('need', answer)
        self.assertIn('plan', answer, answer)
        self.assertEqual((answer['board'][2][2], answer['reading']['frame'], spin_one.GRID_UNSEEN_LINE in answer['warnings']), ('w', 'f1', True), answer)
        self.asked()
        self.assertEqual(self.app.plan(frame='f1', flags=self.RULE)['need']['code'], 'grid_hidden')   # the same picture without a set rune

    def test_a_set_rune_keeps_its_picture_in_front(self):
        """Two pictures of one request, the second one with the grid: with the rule and without a set rune that one goes in front. The owner has seen the reading of the first one."""
        def two():
            self.app.start()
            answer = self.app.plan(tb.frame(SPOT), under_grid(SPOT))
            self.refused(answer, 'unknown_rune')
            return answer
        answer = self.set(two(), cell('2,2', 'w'), flags=self.RULE)
        self.assertIn('plan', answer, answer)   # planned on his picture. On the other one the tools take no set rune (`grid_with_mark`)
        self.assertIn(spin_one.GRID_UNSEEN_LINE, answer['warnings'])
        in_front = lambda: spin_one.grid_board.seen(self.bridge.session.kept['f1'][0][0].frame)   # noqa: E731
        self.assertFalse(in_front())
        self.set(two(), flags=self.RULE)   # no set rune: the picture with the grid goes in front
        self.assertTrue(in_front())

    def test_a_set_rune_on_a_glowing_rune_with_a_skull(self):
        """An enhanced Heart with a Pandora skull: the reader of the board says `Heart+`, and the tools give it to the solver as a Heart (turn.skull_marks). When the owner sets that rune, only his colour goes there."""
        board = tb.PLAIN.copy()
        te.cell_of(board, 0, 0)[:] = cv2.imread(str(tb.FIX / 'wo166' / 'skull-runes.png'))[:, :90]
        self.app.start()
        plan = self.app.plan(tb.frame(board))
        self.assertIn('plan', plan, plan)
        self.assertEqual((plan['board'][0][0], plan['reading']['rows'][0][0], plan['reading']['marks']), ('h', 'h', {'0,0': 'skull'}))   # the pane says what the tools play
        marks_ = lambda: [mark for option in self.bridge.solved if option.startswith('--mark-cells=') for mark in option.partition('=')[2].split('+') if mark.startswith('0,0:')]   # noqa: E731
        self.assertEqual(marks_(), ['0,0:h'])
        plan = self.app.plan(frame='f1', cells=[cell('0,0', 'w', False)])
        self.assertIn('plan', plan, plan)
        self.assertEqual((plan['board'][0][0], marks_()), ('w', ['0,0:w']))
        self.assertEqual((plan['reading']['rows'][0][0], plan['reading']['marks']), ('h', {'0,0': 'skull'}))   # the word of before stays

    def test_a_doubt_under_the_grid_and_then_a_set_rune(self):
        """Work order 166 asks for another picture when the reader flags a plain rune under the grid. Then the pane opens on a refusal, and the owner sets that rune: the tools refuse it at once and say why."""
        tinted = tb.PLAIN.copy()
        self.assertEqual(LETTERS[1][4], 'l')
        light = te.cell_of(tinted, 4, 1)
        light[..., 1] = (light[..., 1] * 0.95).astype(np.uint8)
        self.app.start()
        self.assertEqual(self.app.plan(under_grid(tinted, 0.4))['need']['code'], 'grid_doubt')
        answer = self.app.plan(tb.again(under_grid(tinted, 0.4), 2), under_grid(tinted, 0.9))   # neither is better
        self.assertEqual(self.refused(answer, 'unknown_rune')['cells'], ['4,1'])
        said = self.set(answer, cell('4,1', 'l'))
        self.assertNotIn('need', said)
        self.assertEqual(self.refused(said, 'grid_with_mark')['phone'], phone_texts.LATER['owner_cell_grid'])


class Square(Pane):
    PHONE = phone_texts.LATER['overlay_on_frame']

    def seen(self, answer):
        refused = self.refused(answer, 'overlay_on_frame')
        self.assertEqual((refused['phone'], refused['again'], refused['cells']), (self.PHONE, 'fresh_frame', []))

    def test_plan_and_confirm(self):
        self.app.start()
        answer = self.app.plan(with_square(tb.frame()))
        self.seen(answer)
        self.assertNotIn('reading', answer)
        self.refused(self.app.plan(frame='f1'), 'frame_gone')   # the picture is no frame that a plan can name
        plan = self.app.plan(tb.frame())
        self.seen(self.app.confirm(plan['plan'], lambda: with_square(tb.frame())))
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame())['go'])   # the plan is still open for a picture without it

    def test_result(self):
        self.app.start()
        plan = self.go(tb.raw(tb.filled(80)), tb.raw(tb.filled(80)))
        self.seen(self.app.result(plan, with_square(tb.raw(tb.filled(60), tb.other_board()))))
        self.assertEqual(self.judged(plan, tb.raw(tb.filled(60), tb.other_board()))['board_changed'], True)   # the move is still open, and the next picture judges it

    def test_the_read_step(self):
        self.app.start(arena=True)
        self.seen(self.app.read(with_square(tb.frame(arena=True))))
        self.assertIn('read', self.app.read(tb.frame(arena=True)))

    def test_auto_wave_stops(self):
        self.auto()
        self.seen(self.app.plan(with_square(tb.raw(tb.filled(80)))))
        self.refused(self.app.plan(tb.raw(tb.filled(80))), 'auto_stopped')

    def test_each_picture_of_a_request(self):
        """Issue #159, N4: not only the first one."""
        self.app.start()
        self.seen(self.app.plan(tb.frame(), with_square(tb.frame())))
        self.seen(self.app.plan(tb.raw(tb.filled(80)), tb.raw(tb.filled(79)), with_square(tb.raw(tb.filled(80)))))

    def test_a_picture_of_the_phone_size(self):
        """Issue #159, N4: 1080x2340 pixels, as a PNG and as `screencap` gives them."""
        native = cv2.resize(drag.raw_frame(with_square(tb.frame())), (1080, 2340), interpolation=cv2.INTER_NEAREST)
        shot = tb.seam.SCREENCAP + cv2.cvtColor(native, cv2.COLOR_BGR2RGBA).tobytes()
        for data in (cv2.imencode('.png', native)[1].tobytes(), shot):
            self.app.start()
            self.seen(self.app.plan(data))

    def test_all_four_points(self):
        self.app.start()
        for n in range(4):
            self.assertIn('plan', self.app.plan(with_square(tb.frame(), left_out=[n])))


class Records(Pane):
    def play(self, *cells, board=SPOT, go=True):
        self.app.start()
        plan = self.set(self.app.plan(tb.frame(board)), *cells)
        self.assertIn('plan', plan, plan)
        if go:
            self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame(board))['go'])
            self.app.result(plan['plan'], None, touch='not_sent')   # the next request: the store is written by then
        return plan

    def test_only_after_a_go_and_only_what_is_new(self):
        before = set(judge_store.load(self.review))
        self.play(cell('2,2', 'w'), go=False)
        self.app.start()
        self.assertEqual(set(judge_store.load(self.review)), before)   # a set that was never played leaves no record
        self.play(cell('2,2', 'w'), cell('0,0', LETTERS[0][0]), cell('5,4', 'h' if LETTERS[4][5] != 'h' else 'w', False))
        new = {record['cell']: record for key, record in judge_store.load(self.review).items() if key not in before}
        self.assertEqual({at: record['base'] for at, record in new.items()}, {'2,2': 'water', '5,4': 'heart' if LETTERS[4][5] != 'h' else 'water'})   # the mark, and another colour; not the rune that the PC reads so itself
        record = new['2,2']
        self.assertEqual((record['who'], record['states'], record['handling'], record['status'], record['session']), ('app', ['normal'], review_queue.ORDINARY, 'provisional', self.session.folder.name))
        self.assertRegex(record['session_frame'], r'^f\d+$')
        item = review_queue.item(self.review, record['key'])
        path = Path(item['files']['pre'])
        self.assertEqual(path.parent, self.review / board_pane.PICTURES)   # in the review data, not in the run folder
        self.assertTrue(np.array_equal(cv2.imread(str(path))[620:1070], SPOT))
        self.assertIn('| app record | 2,2 w | stored', self.log())

    def test_a_refused_confirm_leaves_no_record(self):
        """Issue #159 (review 161, L2)."""
        before = set(judge_store.load(self.review))
        plan = self.play(cell('2,2', 'w'), go=False)
        self.refused(self.app.confirm(plan['plan'], lambda: tb.frame(tb.other_board())), 'board_changed')
        self.assertEqual(self.bridge.later, [])
        self.app.result(plan['plan'], None, touch='not_sent')
        self.assertNotIn('| app record |', self.log())
        self.assertEqual(set(judge_store.load(self.review)), before)

    def test_a_record_waits_while_the_pc_saves(self):
        """Issue #159 (review 161, L4): `labels.lock` is there while a tool of the PC writes the answers. The record was lost then."""
        lock = self.review / board_pane.LOCK
        for tries, stored in ((core.STORE_TRIES, True), (0, False)):   # and a lock that stays (a tool that was ended): one line, no more
            before = judge_store.load(self.review)
            lock.touch()
            try:
                with patch.object(core, 'STORE_TRIES', tries):
                    plan = self.play(cell('2,2', 'w'))
                self.assertEqual(judge_store.load(self.review), before)
                self.assertNotIn('| app record | 2,2', self.log())
            finally:
                lock.unlink()
            self.app.result(plan['plan'], None, touch='not_sent')   # any request after it
            self.assertEqual(('| app record | 2,2 w | stored' in self.log(), '| after the answer: FileExistsError: labels.lock' in self.log()), (stored, not stored))
            self.assertEqual((judge_store.load(self.review) != before, self.bridge.later), (stored, []))

    def test_the_answer_does_not_wait_for_the_store(self):
        first = self.asked()
        plan = self.set(first, cell('2,2', 'w'))
        waiting = queue.Queue()
        with patch.object(self.bridge, 'afterwards', lambda: waiting.put(len(self.bridge.later))):   # server.py calls it when the answer has left, so the test waits for it (issue #163)
            answer = self.app.confirm(plan['plan'], lambda: tb.frame(SPOT))
            calls = [waiting.get(timeout=60)]
            while not calls[-1]:
                calls.append(waiting.get(timeout=60))
        self.assertTrue(answer['go'])
        self.assertIn(calls, ([0, 1], [0, 0, 1]))   # after the ticket nothing waits; after the GO one record does (the call for the plan can come late: it is the first 0 of three)
        self.assertEqual(len(self.bridge.later), 1)
        self.app.result(plan['plan'], None, touch='not_sent')   # the next request does it first
        self.assertEqual(self.bridge.later, [])
        self.assertIn('| app record | 2,2 w |', self.log())

    def test_a_store_that_refuses_is_a_line_and_no_stop(self):
        fresh = SPOT.copy()   # a picture that no other test plays: its item is new
        fresh[449, 539] = 1
        rows = review_queue.sheet(self.review)
        with patch.object(judge_store, 'put', side_effect=judge_store.StoreError('made up')):
            self.play(cell('2,2', 'w'), board=fresh)
        self.assertIn('| app record | 2,2 w | the store did not take it: StoreError: made up', self.log())
        self.assertEqual(review_queue.sheet(self.review), rows)   # issue #159 (review 161, L5): no empty row, which is an open question for the owner
        with patch.object(board_pane, 'write', side_effect=OSError('no disk')):
            self.play(cell('2,2', 'w'))
        self.assertIn('| after the answer: OSError: no disk', self.log())
        self.assertIn('plan', self.app.plan(tb.frame()))   # the service goes on

    def test_a_service_without_a_store_writes_nothing(self):
        before = te.content(self.review)
        with patch.object(self.bridge, 'records', None):
            self.play(cell('2,2', 'w'))
        self.assertEqual(te.content(self.review), before)
        self.assertIn('| app record | none: this service writes no records', self.log())

    def test_a_record_opens_nothing_and_comes_back_as_a_proposal(self):
        """The same board after a played set: the PC stops on the same rune (the entry `app` of the policy is closed) and proposes the colour that the owner named, for a cell without a colour of its own."""
        self.assertEqual(self.asked(WEATHERED)['reading']['known'], [])
        self.play(cell('3,0', 'g'), board=WEATHERED)
        answer = self.asked(WEATHERED)
        self.assertEqual(answer['refused']['cells'], ['3,0'])
        self.assertEqual((answer['reading']['rows'][0][3], answer['reading']['known']), ('?', [dict(cell='3,0', base='g')]))
        self.assertEqual(answer['reading']['cells'], [])   # a proposal is no set cell
        plan = self.set(answer, cell('3,0', 'g'))
        self.assertEqual(plan['reading']['known'], [dict(cell='3,0', base='g')])
        key, = (key for key, record in judge_store.load(self.review).items() if record['cell'] == '3,0')
        judge_store.mark_wrong(self.review, key)   # the verdict of the owner on the PC
        self.assertEqual(self.asked(WEATHERED)['reading']['known'], [])

    def test_two_plays_on_a_still_screen_leave_one_record(self):
        """Work order 176: the second Go is for a new capture with equal pixels (the first one was not played). The picture is stored one time, and the last word of the owner about the rune is the record."""
        before, pictures = set(judge_store.load(self.review)), lambda: set((self.review / board_pane.PICTURES).glob('*'))
        still, there = tb.frame(SPOT), pictures()
        self.app.start()
        for letter in 'wf':
            plan = self.set(self.app.plan(still), cell('2,2', letter))
            self.assertTrue(self.app.confirm(plan['plan'], lambda: still)['go'])
            self.app.result(plan['plan'], None, touch='not_sent')
        new = [record for key, record in judge_store.load(self.review).items() if key not in before]
        self.assertEqual([(record['cell'], record['base'], record['session_frame']) for record in new], [('2,2', 'fire', 'f3')])
        self.assertEqual(len(pictures() - there), 1)

    def test_a_skull_leaves_no_record(self):
        """A record says `normal`. For a rune with a mark that the tools name that is not true, so a set skull (it can be set with "Don't touch") is not stored."""
        before = set(judge_store.load(self.review))
        self.play(cell('4,1', 'w', False), board=SKULL)
        self.assertEqual(set(judge_store.load(self.review)), before)
        self.assertIn('| app record | none: every rune that the owner set is what the PC reads itself, or has a mark that the tools name', self.log())


GOLDEN = HERE / 'golden' / 'board-answers.json'   # real answers of this service for the tests of the app. `python bridge/test_board_service.py --record` writes it again


class Golden(Pane):
    """One case for each answer that the pane can meet. The frames are made up, so no picture and no word of an account is in the file."""
    MOVES = 'plan', 'session', 'ms', 'line', 'search', 'folder', 'age_ms', 'touch_within_ms', 'ticket', 'down_to_up_ms'   # the entries that are other ones each time
    SOLVED = 'path', 'touch', 'first_batch', 'combos', 'moves', 'results', 'rules', 'clears'   # what the search finds: the same number of states gives another path on a machine with another number of processors

    def cases(self):
        out = []

        def case(name, call, body, *frames):
            entries, status = [self.app._entry(frame) for frame in frames], 200
            try:
                answer = self.app.send(call, dict(body, session=self.app.session, **(dict(frames=[entry for entry, _ in entries]) if frames else {})), [data for _, data in entries], frames)
            except ValueError as error:
                status, answer = int(str(error)[:3]), ast.literal_eval(str(error)[4:])
            out.append(dict(case=name, call=call, request=body, pictures=len(frames), status=status, answer=answer))
            return answer
        device, picture = tb.replay_client.DEVICE, tb.frame
        out.append(dict(case='health', call='health', request={}, pictures=0, status=200, answer=self.app.get('health')))
        self.app.start()
        case('a plan on a plain board', 'plan', dict(device=device), picture())
        self.app.start()
        case('a rune with a mark that nobody names (the check of the cells)', 'plan', dict(device=device), picture(SPOTS))
        case('set cells, and another unknown rune', 'plan', dict(device=device, frame='f1', cells=[cell('2,2', 'w')]))
        plan = case('a plan with set cells', 'plan', dict(device=device, frame='f1', cells=[cell('2,2', 'w'), cell('4,3', LETTERS[3][4]), cell('0,0', 'h', False)]))
        ticket = self.app.post('ticket', dict(plan=plan['plan']))['ticket']
        case('the square of the pane on the live frame', 'confirm', dict(plan=plan['plan'], ticket=ticket, device=device, captured_ms_ago=0), with_square(picture(SPOTS)))
        ticket = self.app.post('ticket', dict(plan=plan['plan']))['ticket']
        case('the GO of a plan with set cells', 'confirm', dict(plan=plan['plan'], ticket=ticket, device=device, captured_ms_ago=0), picture(SPOTS))
        case('the square of the pane on a frame after the move', 'result', dict(plan=plan['plan'], touch='sent', down_to_up_ms=plan['touch']['ms'] + 40), with_square(picture(tb.other_board())))
        self.app.start()
        case('a rune without a colour of the PC (the reader of the board)', 'plan', dict(device=device), picture(WEATHERED))
        plan = self.app.plan(frame='f1', cells=[cell('3,0', 'g')])
        self.assertTrue(self.app.confirm(plan['plan'], lambda: picture(WEATHERED))['go'])
        self.app.start()
        case('the same rune again after a played set: a proposal', 'plan', dict(device=device), picture(WEATHERED))
        self.app.start()
        case('a skull on a rune that the PC reads: it plays by itself', 'plan', dict(device=device), picture(SKULL))
        case('a set cell on a rune with a named mark', 'plan', dict(device=device, frame='f1', cells=[cell('4,1', 'w')]))
        case('the same cell with "Do not touch"', 'plan', dict(device=device, frame='f1', cells=[cell('4,1', 'w', False)]))
        self.app.start()
        case('a frozen rune', 'plan', dict(device=device), picture(FROZEN))
        case('a frozen rune is not taken with "Do not touch" either', 'plan', dict(device=device, frame='f1', cells=[cell('1,3', 'f', False)]))
        self.app.start()
        case('a Light rune under the orange no-entry sign', 'plan', dict(device=device), picture(SIGNED))
        self.app.start()
        self.app.plan(picture(DIMMED))
        case('a mark that the PC sees only with the colour of the owner', 'plan', dict(device=device, frame='f1', cells=[cell('4,2', 'l')]))
        case('the square of the pane on the planning frame', 'plan', dict(device=device), with_square(picture()))
        self.app.plan(picture())
        case('set cells on a frame that is gone', 'plan', dict(device=device, frame='f1', cells=[cell('1,3', 'f')]))
        case('set cells with a new picture', 'plan', dict(device=device, cells=[cell('1,3', 'f')]), picture())
        self.app.start(mode='preview')
        self.app.plan(picture(SPOT))
        self.app.post('session/wave', dict(step='same', mode='auto-wave'))
        case('set cells in auto-wave', 'plan', dict(device=device, frame='f1', cells=[cell('2,2', 'w')]))
        self.app.start()
        case('a rune with a mark that nobody names under the green grid', 'plan', dict(device=device), under_grid(SPOT))
        case('set cells under the green grid', 'plan', dict(device=device, frame='f1', cells=[cell('2,2', 'w')]))
        return out

    def same(self, entry):
        """ENTRY without what is another one each time."""
        def clean(value):
            if isinstance(value, dict):
                return {k: type(v).__name__ if k in self.SOLVED else clean(v) for k, v in value.items() if k not in self.MOVES}
            return [clean(v) for v in value] if isinstance(value, list) else value
        return clean(entry)

    def test_the_file_has_the_answers_of_this_service(self):
        kept, now = json.loads(GOLDEN.read_text(encoding='utf-8')), json.loads(json.dumps(self.cases()))
        self.assertEqual([entry['case'] for entry in kept], [entry['case'] for entry in now])
        for old, new in zip(kept, now):
            with self.subTest(old['case']):
                self.assertEqual(self.same(old), self.same(new))


def record():
    Golden.setUpClass()
    try:
        one = Golden('test_the_file_has_the_answers_of_this_service')
        one.setUp()
        cases = one.cases()
        one.doCleanups()
    finally:
        Golden.tearDownClass()
        Golden.doClassCleanups()
    text = '[\n' + ',\n'.join(json.dumps(entry, ensure_ascii=False) for entry in cases) + '\n]\n'
    GOLDEN.write_text(text, encoding='utf-8', newline='\n')
    print(len(cases), 'cases in', GOLDEN.name)


# Issue #196: keep each class in one shard so Pane.setUpClass runs once per class.
SHARD_GROUPS = [
    ['Cells'],
    ['Records', 'Square'],
    ['Merged', 'Reading', 'Grid', 'Golden'],
]


if __name__ == '__main__':
    if sys.argv[1:] == ['--record']:
        sys.exit(record())
    unittest.main()
