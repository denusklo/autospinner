"""Work order 62: animated rune states are recognised by KIND (sticky glow, blessed shield, shot beam, enhanced Dark).

Fixtures (fixtures/kinds-62): the board of every frame that the drag guard refused on 2026-12-10 (relic run 多重分裂, waves
2, 3, 4 and 5, 6) and the plan that the commander sent by hand, as logs. The Node reader is real, no device is touched.
The user answers are written into a private review folder by the same functions that the answer pages use.

Frames from the main folder (TOS_SHOTS=<main>/phone/screenshots) are used for the false-positive counts and are skipped
when they are absent. The counts are by frame, not by time.
"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT/'phone/tools'))
import drag
import enhanced
import known_states
import special_cells
import state_kinds
from feedback import record
from review_queue import human_label, register
from rune_data import cells, digest, frame as rune_frame

FIX = HERE/'fixtures/kinds-62'
KINDS = ROOT/'phone/tools/fixtures/state-kinds'
SHOTS = Path(os.environ.get('TOS_SHOTS') or ROOT/'phone/screenshots')
DO_NOT_TOUCH, ORDINARY = 'do not touch', 'normal (no special rule)'
DATA = Path(os.environ.get('TOS_CELLS_DATA') or enhanced.DATA)
model = unittest.skipUnless((DATA/'models/ACTIVE').is_file() or (DATA/'model.npz').is_file(), 'no cell model (set TOS_CELLS_DATA)')


def frame_of(name):
    """The 1170x540 frame with the saved board in place (the rest is black, like turn.embed_board)."""
    board = cv2.imread(str(FIX/f'{name}-board.png'))
    assert board.shape == (450, 540, 3)
    frame = np.zeros((1170, 540, 3), np.uint8)
    frame[620:1070] = board
    return frame


def plan_of(name):
    return (FIX/f'{name}-plan.log').read_text(encoding='utf-8-sig')


def route_of(text):
    return drag.route(text)


def compose(name, path=None, extra=''):
    """The recorded plan with another PATH and/or more lines, ended by the DRY_RUN marker that drag.route needs."""
    lines = [l for l in plan_of(name).splitlines() if 'DRY_RUN=' not in l]
    if path is not None:
        lines = [('[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in path)) if 'PATH=' in l else l for l in lines]
    return '\n'.join(lines) + '\n' + extra + '[TOS] DRY_RUN=1\n'


class Kinds(unittest.TestCase):
    """The recogniser alone (state_kinds.py)."""

    def test_sticky_cells_of_wave_2(self):
        seen = state_kinds.recognise(frame_of('w2')).cells
        self.assertEqual({c: [s.state for s in v] for c, v in seen.items()}, {(2, 3): ['sticky'], (1, 4): ['sticky']})
        self.assertTrue(all(s.confident for v in seen.values() for s in v))

    def test_a_user_answer_teaches_the_kind_without_the_saved_examples(self):
        """One answered crop teaches its own colour (and phases): the water crop covers the water cell, the heart cell needs
        a heart crop. A look that no example resembles stays unknown."""
        water = cv2.imread(str(KINDS/'sticky-water-139.png')); heart = cv2.imread(str(KINDS/'sticky-heart-140.png'))
        seen = state_kinds.recognise(frame_of('w2'), state_kinds.Exemplars({'sticky': [water]}, fixtures=False)).cells
        self.assertEqual({c: v[0].confident for c, v in seen.items()}, {(2, 3): True, (1, 4): False})
        seen = state_kinds.recognise(frame_of('w2'), state_kinds.Exemplars({'sticky': [water, heart]}, fixtures=False)).cells
        self.assertEqual({c: v[0].confident for c, v in seen.items()}, {(2, 3): True, (1, 4): True})
        seen = state_kinds.recognise(frame_of('w2'), state_kinds.Exemplars(fixtures=False)).cells   # no example at all
        self.assertEqual(sorted(seen), [(1, 4), (2, 3)])
        self.assertFalse(any(s.confident for v in seen.values() for s in v))

    def test_blessed_shields_of_wave_4_and_5(self):
        w7 = state_kinds.recognise(frame_of('w7')).cells
        self.assertEqual(sorted(c for c, v in w7.items() if any(s.state == 'blessed' for s in v)),
                         [(1, 2), (1, 4), (2, 0), (2, 1), (3, 0), (3, 1), (4, 1), (5, 0)])   # (5,0) is under a thorn: score 0.77
        w6 = state_kinds.recognise(frame_of('w6')).cells
        self.assertTrue({(2, 0), (3, 0), (5, 0), (2, 1), (3, 1), (4, 1), (1, 2), (1, 4)} <= set(w6))
        self.assertFalse(any(s.state == 'sticky' and s.confident for v in list(w6.values()) + list(w7.values()) for s in v))

    def test_beam_rows_of_wave_6(self):
        board = cv2.imread(str(FIX/'w11-board.png'))
        self.assertEqual(state_kinds.shot_rows(board), {0: 1.0, 4: 1.0})
        seen = state_kinds.recognise(frame_of('w11')).cells
        self.assertEqual(sorted(c for c, v in seen.items() if any(s.state == 'shot' for s in v)),
                         sorted((x, y) for y in (0, 4) for x in range(6)))

    def test_plain_boards_show_no_kind(self):
        for name in ('turn-plain.png', 'turn-native.png', 'run7-b3-board.png', 'run8-c2-board.png', 'penance-w2-board.png'):
            image = cv2.imread(str(HERE/'fixtures'/name))
            boards = [image[i:i + 450] for i in range(0, image.shape[0] - 449, 450)] if image.shape[1] == 540 else []
            for board in boards:
                if board.shape == (450, 540, 3):
                    self.assertEqual(state_kinds.recognise(board).cells, {}, name)

    def test_no_other_saved_state_is_taken_for_a_kind(self):
        """A labelled crop is recognised as exactly the kind that its label names, or as no kind. The kinds are the states that the
        recogniser reports (state_kinds.RECOGNISED_STATES: sticky, blessed, shot, frozen, iced): a crop labelled with one of them
        (work order 77: iced; work order 84: the user labelled a glass shield `blessed`) is that kind and no other. Every other
        labelled state (shocked, locked, weathered, go, end, no_solvable, a free-text answer, ...) is no kind, in any cell of a plain
        board. The real shock is hazy like a sticky glow but looks nothing like a sticky example (distance 1.3 to 1.5, limit 0.70).
        `enhanced` and `normal` are not kinds of this module (enhanced.py reads enhanced), so they are left out here; free-text
        answers that start with `sticky` are left out too (the saved sticky look is read as sticky, see below)."""
        import labelled
        root = ROOT/'phone/datasets/labelled'
        rows = [r for r in labelled.catalogue(root).values()
                if r['type'] != 'portrait' and r['state'] not in ('normal', 'enhanced')
                and (r['state'] == 'sticky' or not r['state'].startswith(('sticky', 'same as sticky')))]
        self.assertGreater(len(rows), 8)
        plain = cv2.imread(str(HERE/'fixtures/turn-plain.png'))
        exemplars = state_kinds.Exemplars()
        shocked = 0
        of_kind = {}
        for row in rows:
            crop = cv2.imdecode(np.frombuffer(labelled.image(root, row), np.uint8), cv2.IMREAD_COLOR)
            board = plain.copy()
            board[180:270, 180:270] = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)
            seen = state_kinds.recognise(board, exemplars).cells
            with self.subTest(row['type'], state=row['state']):
                confident = {s.state for v in seen.values() for s in v if s.confident}
                self.assertEqual(confident, {row['state']} if row['state'] in state_kinds.RECOGNISED_STATES else set(), seen)
            if row['state'] in state_kinds.RECOGNISED_STATES:
                of_kind[row['state']] = of_kind.get(row['state'], 0) + 1
            shocked += row['state'] == 'shocked' and state_kinds.hazy(cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA))
        self.assertEqual(shocked, 2)   # both real shocks are hazy, so the look distance is what keeps them out
        for kind in ('iced', 'blessed', 'sticky'):   # the kind branch is really exercised: these labelled crops exist
            self.assertGreater(of_kind.get(kind, 0), 0, kind)

    def test_a_beam_needs_the_full_width_and_the_glow(self):
        board = cv2.imread(str(FIX/'w9-board.png'))   # no beam on this board
        self.assertEqual(state_kinds.shot_rows(board), {})
        narrow = cv2.imread(str(FIX/'w11-board.png')); narrow[:, 120:] = board[:, 120:]   # beam cut to a fifth of the width
        self.assertNotIn(4, state_kinds.shot_rows(narrow))
        bare = cv2.imread(str(FIX/'w11-board.png'))   # a white band without the green glow is not a beam
        for lo, hi in ((20, 38), (52, 70), (380, 397), (413, 432)):
            bare[lo:hi] = board[lo:hi]
        self.assertEqual(state_kinds.shot_rows(bare), {})

    @unittest.skipUnless((SHOTS/'arena-1209').is_dir(), 'saved frames not found (set TOS_SHOTS)')
    def test_no_false_positive_on_the_plain_boards_of_arena_1209_and_t1(self):
        """Measured: every third saved raw frame of arena-1209 and arena-t1 (waves with enhanced runes, GO tags, shocks,
        skulls, thorn, puzzles, frozen and weathered runes; no sticky, blessed or beam wave): no kind at all."""
        exemplars = state_kinds.Exemplars()
        seen, counted = [], 0
        for folder in ('arena-1209', 'arena-t1'):
            for path in sorted((SHOTS/folder).glob('*.ref.raw'))[::3]:
                frame = drag.raw_frame(path.read_bytes())
                counted += 1
                for cell, kinds in state_kinds.recognise(frame, exemplars).cells.items():
                    seen += [(path.name, cell, k.state, k.confident) for k in kinds if k.confident]
        self.assertGreater(counted, 20)
        self.assertEqual(seen, [])


class Answers(unittest.TestCase):
    """Private answer store, written the way the answer pages write it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        # pane_answer.prepare keeps example crops in <temp folder>/ask-user-states-<hash of the review path> (live behaviour, unchanged): one folder per test
        # in the real temp folder. Here the temp folder is the test folder (work order 106, issue #74).
        gettemp = patch.object(tempfile, 'gettempdir', return_value=str(self.data))
        gettemp.start()
        self.addCleanup(gettemp.stop)
        # The live gate gives the Node reader 10 s. On a full PC its start took longer, and the refusal was "TimeoutExpired" and not the one that the test reads (issue #136).
        patient = patch.object(special_cells._REAL_INSPECT, '__defaults__', (120, *special_cells._REAL_INSPECT.__defaults__[1:]))
        patient.start()
        self.addCleanup(patient.stop)
        self.review = self.data/'review'
        self.tag = 0

    def answer(self, state, base, handling, crop='sticky-water-139.png', col=0, row=0, claimed=None):
        """A page answer: the crop sits in one cell of a saved source frame, as if it came from a live board.
        CLAIMED: the item records this crop instead (a question whose crop is not what its frame shows in that cell)."""
        self.tag += 1
        board = np.zeros((2340, 1080, 3), np.uint8)
        board[0, 0] = self.tag   # another frame hash for every answer
        tiles = list(cells(board))
        tiles[6*row + col][:] = cv2.imread(str(KINDS/crop))
        pre = self.data/f'pre{self.tag}.png'
        self.assertTrue(cv2.imwrite(str(pre), board))
        tile = list(cells(rune_frame(pre, True)))[6*row + col]
        if claimed:
            tile = cv2.imread(str(KINDS/claimed))
        meta = dict(kind='cells', col=col, row=row, run='test', frame=digest(pre), files={'pre': str(pre)}, flags=[])
        key = record(self.review, tile, meta)
        register(self.review, [key])
        human_label(self.review, key, dict(base=base, state=state, handling=handling))
        return key

    def pretouch(self, name, plan=None, answers=(), **kwargs):
        text = plan if plan is not None else plan_of(name)
        for args in answers:
            self.answer(*args)
        path = self.data/f'{name}-ref.png'
        cv2.imwrite(str(path), frame_of(name))
        return special_cells.PreTouch(path, review=self.review, route=route_of(text), plan_text=text, **kwargs)

    def accepted(self, name, plan=None, answers=(), **kwargs):
        pre = self.pretouch(name, plan, answers, **kwargs)
        pre.preflight()
        return pre

    def refused(self, name, plan=None, answers=(), **kwargs):
        with self.assertRaises(special_cells.Refused) as caught:
            self.pretouch(name, plan, answers, **kwargs).preflight()
        return str(caught.exception)


STICKY = [('sticky', 'water', DO_NOT_TOUCH)]
BLESSED = [('blessed', 'dark', ORDINARY, 'blessed-w4b-20.png')]
OLD_SHIELD = [('shield', 'dark', ORDINARY, 'blessed-w4b-31.png')]   # work order 74: the old state name; it is the same state as blessed
RULES = ('clear_all', 'keep_one', 'clear_none')


def rule_plan(name, rule):
    """The plan log of the solver for the board of wave NAME (w6, w7: eight shielded Dark) with the decision RULE (fixtures/kinds-62/NAME-RULE-plan.log:
    `node phone/autospin.js --board FILE --dry --shield-rule=RULE`, the board is relic-run/w6.board or w7.board with `d+` on the eight shielded cells)."""
    return (FIX/f'{name}-{rule}-plan.log').read_text(encoding='utf-8-sig')
THORN = [('thorn', 'heart', DO_NOT_TOUCH, 'sticky-heart-139.png')]
SHOT = [('shot', 'heart', DO_NOT_TOUCH, 'blessed-w6b-53.png')]


class Sticky(Answers):
    """Case a (wave 2, 139.png and 140.png): the glow animates, so no answer for these pixels exists."""

    def test_without_an_answer_it_refuses_and_asks_for_the_state(self):
        text = self.refused('w2')
        self.assertIn('sticky', text); self.assertIn('no user answer for the state sticky', text); self.assertIn('ask_user.py', text)

    def test_one_answer_for_any_cell_covers_both_cells_with_one_log_line_each(self):
        pre = self.accepted('w2', answers=STICKY)
        lines = [n for n in pre.notes if 'sticky' in n]
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith('cell 2,3: sticky') and lines[1].startswith('cell 1,4: sticky'))
        self.assertTrue(all('the plan route avoids it' in n for n in lines))

    def test_drag_logs_one_line_per_accepted_cell_and_sends_the_turn_once(self):
        """The whole drag.execute_plan path with a fake sender: refused before touch without the answer, then one line per cell."""
        run = self.data/'run'; run.mkdir()
        ref = run/'ref.png'; cv2.imwrite(str(ref), frame_of('w2'))
        plan = run/'plan.log'; plan.write_text(plan_of('w2'), encoding='utf-8')
        reference = drag.read_board(ref)
        with patch.object(known_states, 'REVIEW', self.review), patch.object(drag, 'send_once') as send:
            self.assertEqual(drag.execute_plan(['adb'], run, ref, plan, route_of(plan_of('w2')), reference), 1)
            send.assert_not_called()
            self.assertIn('no user answer for the state sticky', (run/'actions.log').read_text(encoding='utf-8'))
            self.answer(*STICKY[0])
            drag.execute_plan(['adb'], run, ref, plan, route_of(plan_of('w2')), reference)
            send.assert_called_once()
            log = (run/'actions.log').read_text(encoding='utf-8')
            self.assertEqual(log.count(': sticky (glow haze'), 2)
            self.assertIn('cell 2,3: sticky', log); self.assertIn('cell 1,4: sticky', log)

    def test_the_answer_may_come_from_a_different_colour_and_phase(self):
        self.accepted('w2', answers=[('sticky', 'heart', DO_NOT_TOUCH, 'sticky-heart-140.png')])

    def test_a_sticky_answer_with_the_handling_normal_is_read_as_do_not_touch(self):
        """Work order 127 (owner decision 5 of 2026-12-22): the handling of sticky is always "do not touch". Before, such an answer refused the board ('only knows "do not touch"'); now the cells are stop
        cells as with a "do not touch" answer: the recorded plan (its route avoids them) passes with a note, a route that enters one is refused. Every other handling still refuses."""
        log = '\n'.join(self.accepted('w2', answers=[('sticky', 'water', ORDINARY)]).notes)
        self.assertIn('the tools read every sticky answer as "do not touch"', log)
        text = self.refused('w2', plan=compose('w2', path=[(2, 2), (2, 3), (3, 3)]), answers=[('sticky', 'water', ORDINARY)])
        self.assertIn('passes through the sticky cell 2,3', text)
        self.assertIn('different handling', self.refused('w2', answers=[('sticky', 'heart', 'must clear', 'sticky-heart-140.png')]))   # a third handling next to it: no rule, as before

    def test_the_handling_unknown_gives_no_rule(self):
        self.assertIn('no handling rule', self.refused('w2', answers=[('sticky', 'water', 'unknown')]))

    def test_conflicting_answers_refuse(self):
        text = self.refused('w2', answers=[('sticky', 'water', DO_NOT_TOUCH), ('sticky', 'heart', 'must not clear', 'sticky-heart-140.png')])
        self.assertIn('different handling', text)

    def test_an_answer_for_another_state_does_not_cover(self):
        self.assertIn('no user answer for the state sticky', self.refused('w2', answers=[('shocked', 'water', DO_NOT_TOUCH)]))

    def test_the_route_must_avoid_the_cells(self):
        path = route_of(plan_of('w2'))
        self.assertNotIn((2, 3), path); self.assertNotIn((1, 4), path)
        text = self.refused('w2', compose('w2', [(0, 3), (1, 3), (2, 3), (3, 3)]), STICKY)
        self.assertIn('passes through the sticky cell 2,3', text)

    def test_a_route_may_not_start_on_the_cell(self):
        self.assertIn('starts on the sticky cell 1,4', self.refused('w2', compose('w2', [(1, 4), (1, 3), (1, 2)]), STICKY))

    def test_a_route_may_end_on_the_cell_only_when_the_plan_says_so(self):
        ends = [(1, 3), (1, 4)]
        text = self.refused('w2', compose('w2', ends), STICKY)
        self.assertIn('ends on the sticky cell 1,4', text); self.assertIn('STOP_END_OK', text)
        self.accepted('w2', compose('w2', ends, '[TOS] STOP_END_OK=1,4\n'), STICKY)
        marked = ''.join('[TOS] BOARD_ROW%d=%s\n' % (y, ','.join(('Heart^' if (x, y) == (1, 4) else 'Wood') for x in range(6))) for y in range(5))
        self.accepted('w2', compose('w2', ends, marked), STICKY)

    def test_the_marker_never_allows_passing_through(self):
        text = self.refused('w2', compose('w2', [(0, 4), (1, 4), (2, 4)], '[TOS] STOP_END_OK=1,4\n'), STICKY)
        self.assertIn('passes through', text)

    def test_an_unknown_look_still_refuses_and_asks(self):
        """The glow is there but nothing like an answered or saved example: the cell stays unknown (the reader flags it)."""
        none = state_kinds.Exemplars(fixtures=False)
        with patch.object(state_kinds, 'Exemplars', lambda *a, **k: none):
            text = self.refused('w2', answers=STICKY)
        self.assertIn('no unique user answer for these pixels', text); self.assertIn('ask_user.py', text)

    def test_a_missing_route_refuses(self):
        pre = self.pretouch('w2', answers=STICKY); pre.route = None
        with self.assertRaises(special_cells.Refused) as caught:
            pre.preflight()
        self.assertIn('no plan route was given', str(caught.exception))

    def test_the_live_frame_is_checked_too(self):
        pre = self.accepted('w2', answers=STICKY)
        pre.veto(frame_of('w2'))
        # the same route against a live frame whose sticky cell sits on the route is refused
        live = frame_of('w2'); pre.route = [(0, 3), (1, 3), (2, 3)]
        with self.assertRaises(special_cells.Refused):
            pre.veto(live)


@model
class Enhanced(Answers):
    """Case b (wave 3, w4ref.png row 4): enhanced Dark read as Water^."""

    def test_the_enhanced_dark_row_is_accepted_as_dark_without_an_answer(self):
        # work order 85: this board (the relic run, butterfly team) carries the race badge on every rune. The three enhanced Dark runes of row 4 are badge cells now: the badge
        # reader gives their colour (kind race_badge), rule c of the old signature reader is not needed for them. No answer is needed in either case.
        pre = self.accepted('w4')
        badge = [n for n in pre.notes if n.startswith('eye badge (race_badge)')]
        self.assertEqual(len(badge), 1)
        for cell in ('0,4', '1,4', '2,4'):
            self.assertIn(cell, badge[0])

    def test_the_plan_must_play_it_as_dark(self):
        wrong = compose('w4', extra=''.join(f'[TOS] BOARD_ROW{y}=' + ','.join('Water' for _ in range(6)) + '\n' for y in range(5)))
        self.assertIn('plan has w', self.refused('w4', wrong))

    def test_the_enhanced_dark_row_needs_no_signature_when_it_has_the_badge(self):
        # work order 85: the cells of this frame are race-badge runes, read by the badge reader, not by the signatures: with the signature reader switched off the board is still
        # accepted and the three cells keep their colour (the old refusal for "a cell between signatures" applies to a rune WITHOUT a badge, see test_enhanced_runes.py)
        with patch.object(enhanced, 'colour_base', return_value=None):
            pre = self.accepted('w4')
        self.assertTrue(any(n.startswith('eye badge (race_badge)') and '0,4' in n for n in pre.notes))

    def test_the_answered_kind_covers_enhanced_water_and_wood_that_the_classifier_calls_normal(self):
        """arena-1209 t4 (Water) and v3 (Wood): the classifier knows no enhanced Water or Wood. Answered crops teach it."""
        full = special_cells.upscale(frame_of('w4'))
        probe = frame_of('w4')
        cell = (0, 4)
        with patch.object(enhanced, 'classifier_cell', return_value=('dark', 'normal', 0.56)):
            self.assertEqual(enhanced.resolve(full, [cell]), {})
            crop = full[1240 + 720:1240 + 900, 0:180]
            taught = enhanced.resolve(full, [cell], exemplars=[('dark', crop)])
            self.assertEqual(taught[cell]['name'], 'Dark'); self.assertEqual(taught[cell]['by'], 'answer')
            self.assertEqual(enhanced.resolve(full, [cell], exemplars=[('water', crop)]), {})   # another colour teaches nothing
        del probe


@model
class Blessed(Answers):
    """Case c (wave 4 bar 2, w6ref.png and w7ref.png): 加護 shields after the Pandora active, thorn columns. Work order 74: ONE state, a glass
    shield; the wave decides what the plan does with it (clear_all, keep_one, clear_none), and the plan log must say which."""

    def test_w6_needs_the_blessed_answer_then_passes(self):
        plan = rule_plan('w6', 'clear_all')
        self.assertIn('no user answer for the state blessed', self.refused('w6', plan))
        pre = self.accepted('w6', plan, answers=BLESSED)
        self.assertEqual(len([n for n in pre.notes if 'blessed' in n and 'plays as Dark' in n]), 8)

    def test_each_of_the_three_decisions_is_accepted_with_its_own_line(self):
        for n, rule in enumerate(RULES):
            with self.subTest(rule=rule):
                self.review = self.data/f'review-rule-{n}'
                pre = self.accepted('w6', rule_plan('w6', rule), answers=BLESSED)
                lines = [x for x in pre.notes if x.startswith('glass shield')]
                self.assertEqual(len(lines), 1)
                self.assertIn(f'rule {rule}', lines[0]); self.assertIn('SHIELD_RESULT cleared', lines[0])

    def test_a_plan_without_a_decision_is_refused_with_the_three_choices(self):
        """The recorded hand plan of wave 4 bar 2 has no SHIELD_RESULT: the shields are on the board and the plan names no decision."""
        text = self.refused('w6', answers=BLESSED)
        self.assertIn('no SHIELD_RESULT line', text)
        for choice in ('clear_all', 'keep_one', 'clear_none', 'enemy skill'):
            self.assertIn(choice, text)

    def test_the_old_floor_is_no_decision(self):
        plan = rule_plan('w6', 'clear_all').replace('rule clear_all ok', 'rule floor ok')
        self.assertIn('"floor", which is no decision', self.refused('w6', plan, BLESSED))

    def test_a_plan_that_does_not_meet_its_rule_is_refused(self):
        lie = rule_plan('w6', 'clear_all').replace('rule clear_all ok', 'rule keep_one ok')          # eight of eight dissolve: keep_one is broken
        self.assertIn('rule keep_one is not met (8 of 8 dissolve', self.refused('w6', lie, BLESSED))
        lie = rule_plan('w6', 'keep_one').replace('rule keep_one ok', 'rule clear_all ok')           # first batch 0 of 8: clear_all is broken
        self.assertIn('rule clear_all is not met', self.refused('w6', lie, BLESSED))
        lie = rule_plan('w6', 'keep_one').replace('rule keep_one ok', 'rule clear_none ok')          # six dissolve: clear_none is broken
        self.assertIn('rule clear_none is not met', self.refused('w6', lie, BLESSED))
        miss = rule_plan('w6', 'clear_all').replace('rule clear_all ok', 'rule clear_all MISS')
        with self.assertRaises(ValueError) as caught:   # drag.route refuses any log with a MISS first (a plan with a route that was cut)
            route_of(miss)
        self.assertIn('MISS', str(caught.exception))
        self.answer(*BLESSED[0])
        ref = self.data/'w6-ref.png'
        cv2.imwrite(str(ref), frame_of('w6'))
        pre = special_cells.PreTouch(ref, review=self.review, route=route_of(rule_plan('w6', 'clear_all')), plan_text=miss)   # the pre-touch check on its own
        with self.assertRaises(special_cells.Refused) as caught:
            pre.preflight()
        self.assertIn('ends in MISS', str(caught.exception))

    def test_the_counts_must_agree_with_the_board_after_the_drag_and_the_first_batch(self):
        plan = rule_plan('w6', 'clear_all')
        self.assertIn('SHIELD_RESULT says 7 in the first batch', self.refused('w6', plan.replace('(first batch 8)', '(first batch 7)'), BLESSED))
        self.assertIn('shielded cells after the drag but SHIELD_RESULT says 7', self.refused('w6', plan.replace('cleared 8 of 8', 'cleared 7 of 7').replace('(first batch 8)', '(first batch 8)'), BLESSED))
        # a cell the solver did not know as shielded: the rule could be broken for it
        shortened = '\n'.join(('[TOS] SHIELD_CELLS=2,0 3,0 5,0 2,1 3,1 4,1 1,2 (a glass shield)' if l.startswith('[TOS] SHIELD_CELLS=') else l) for l in plan.splitlines()) + '\n'
        self.assertIn('does not treat 1,4 as shielded', self.refused('w6', shortened, BLESSED))
        self.assertIn('does not treat', self.refused('w6', '\n'.join(l for l in plan.splitlines() if not l.startswith('[TOS] SHIELD_CELLS=')) + '\n', BLESSED))

    def test_the_decision_is_checked_for_a_shield_the_reader_does_not_flag(self):
        """The reader may call a shielded rune plain; the recogniser sees every cell, so the plan still has to name the decision."""
        pre = self.pretouch('w6', plan_of('w6'), BLESSED, inspector=lambda frame: [])
        with self.assertRaises(special_cells.Refused) as caught:
            pre.preflight()
        self.assertIn('no SHIELD_RESULT line', str(caught.exception))
        self.review = self.data/'review-unflagged'
        pre = self.pretouch('w6', rule_plan('w6', 'clear_none'), BLESSED, inspector=lambda frame: [])
        pre.preflight()
        self.assertTrue(any(x.startswith('glass shield') and 'rule clear_none' in x for x in pre.notes))

    def test_w7_needs_blessed_and_thorn_then_passes_with_a_line_for_each_cell(self):
        plan = rule_plan('w7', 'clear_none')
        self.assertIn('blessed', self.refused('w7', plan))
        self.assertIn('state thorn', self.refused('w7', plan, BLESSED))
        pre = self.accepted('w7', plan, answers=BLESSED + THORN)   # work order 74: one state, no second answer for the old name
        text = '\n'.join(pre.notes)
        self.assertEqual(len([n for n in pre.notes if ': blessed' in n]), 8)
        self.assertIn('thorn', text); self.assertIn('seals column 0', text); self.assertIn('seals column 5', text)
        self.assertIn('colour under the mark at (0, 0) is not readable', text)
        self.assertIn('rule clear_none', text)

    def test_the_old_name_shield_is_the_same_state(self):
        """Work order 74: an answer for the old state name `shield` is an answer for the state blessed (and the other way round)."""
        for n, (answers, label) in enumerate(((OLD_SHIELD, 'shield'), (BLESSED, 'blessed'), (OLD_SHIELD + BLESSED, 'both'))):
            with self.subTest(answered=label):
                self.review = self.data/f'review-name-{n}'
                pre = self.accepted('w6', rule_plan('w6', 'clear_all'), answers=answers)
                self.assertEqual(len([x for x in pre.notes if ': blessed' in x]), 8)
        rules = known_states.KnownStates(self.review)
        self.assertEqual(rules.kind_handling('blessed'), (ORDINARY, ''))
        self.assertEqual(rules.lookup('dark', 'shield').reason, rules.lookup('dark', 'blessed').reason)
        self.assertEqual(len(rules.exemplars('blessed')), 2)   # both crops teach the one kind

    def test_old_and_new_answers_with_different_handling_conflict(self):
        """One state, one handling: `shield` must clear and `blessed` normal contradict each other and open nothing."""
        for n, handling in enumerate(('do not touch', 'must clear', 'must not clear', 'clear only if useful')):
            with self.subTest(handling=handling):
                self.review = self.data/f'review-conflict-{n}'
                text = self.refused('w6', rule_plan('w6', 'clear_all'), BLESSED + [('shield', 'dark', handling, 'blessed-w4b-31.png')])
                self.assertIn('different handling', text); self.assertIn('No touch', text)

    def test_a_blessed_rune_plays_as_its_base_colour_the_plan_must_agree(self):
        import badge_kind
        read = special_cells.badges_of(frame_of('w6')).accepted   # work order 85: the board of the plan is the board the badge reader sees (only the cell under test differs)
        plan = rule_plan('w6', 'clear_all') + ''.join(f'[TOS] BOARD_ROW{y}=' + ','.join('Light' if (x, y) == (2, 0) else badge_kind.WORD.get(read.get((x, y)), 'Dark') for x in range(6)) + chr(10) for y in range(5))
        plan = plan.replace('[TOS] DRY_RUN=1 (no touch sent)\n', '') + '[TOS] DRY_RUN=1\n'
        self.assertIn('plan has l at (2, 0) but the rune under the shield is Dark', self.refused('w6', plan, BLESSED))

    def test_only_the_ordinary_handling_is_known(self):
        self.assertIn('only knows "normal (no special rule)"', self.refused('w6', rule_plan('w6', 'clear_all'), answers=[('blessed', 'dark', DO_NOT_TOUCH, 'blessed-w4b-20.png')]))

    def test_a_thorn_column_the_plan_does_not_seal_stays_unknown(self):
        plan = rule_plan('w7', 'clear_all').replace('SEALED_COLS=[0,5]', 'SEALED_COLS=[0]')
        self.assertIn('no unique user answer for these pixels', self.refused('w7', plan, BLESSED + THORN))


@model
class Skull(Answers):
    """Case d: the colour under a skull on a thorn cannot be read; that matters only if the cell is played."""

    def test_a_cell_off_the_route_and_out_of_the_first_batch_is_accepted_with_a_line(self):
        pre = self.accepted('w7', rule_plan('w7', 'clear_all'), answers=BLESSED + THORN)
        self.assertEqual(len([n for n in pre.notes if 'not readable' in n]), 1)

    def test_a_cell_on_the_route_is_refused(self):
        text = self.refused('w8', answers=BLESSED + THORN)   # the recorded plan of w8 runs over 0,0
        self.assertIn('not readable', text); self.assertIn('FIRST_WAVE_CLEARED', text)
        self.assertIn((0, 0), route_of(plan_of('w8')))

    def test_a_cell_in_the_first_batch_is_refused(self):
        plan = compose('w7')
        batch = [l for l in plan.splitlines() if 'FIRST_WAVE_CLEARED=' in l][0]
        self.assertIn('not readable', self.refused('w7', plan.replace(batch, batch + ' 0,0'), BLESSED + THORN))

    def test_a_plan_that_does_not_say_what_it_clears_is_refused(self):
        plan = compose('w7')
        batch = [l for l in plan.splitlines() if 'FIRST_WAVE_CLEARED=' in l][0]
        self.assertIn('not readable', self.refused('w7', plan.replace(batch, ''), BLESSED + THORN))

    def test_a_go_tag_is_always_on_the_route(self):
        pre = special_cells.PreTouch(None, route=[(0, 0), (1, 0)], plan_text='[TOS] FIRST_WAVE_CLEARED=2,2 3,3\n')
        with patch('marks.base_colour', return_value=None):
            with self.assertRaises(special_cells.Refused):
                pre._colour_agrees(frame_of('w7'), (0, 0), tag=True)


class Shot(Answers):
    """Case e (wave 6 bar 2, cmd-w6b.png): a beam over rows 0 and 4; a touch on such a row stops the move."""

    def test_without_an_answer_it_refuses(self):
        self.assertIn('no user answer for the state shot', self.refused('w11'))

    def test_the_recorded_plan_passes_when_it_says_it_ends_on_the_shot_cell(self):
        plan = compose('w11', extra='[TOS] STOP_END_OK=1,0\n')
        # work order 74: this board has a glass shield too (5,3, Dark). The recorded hand plan names no decision for it, so it is refused;
        # this test is about the shot row, so the shield check is switched off for the second part (it is tested in class Blessed).
        self.assertIn('no SHIELD_RESULT line', self.refused('w11', plan, SHOT + BLESSED))
        self.review = self.data/'review-shot-shield'
        pre = self.pretouch('w11', plan, SHOT)
        pre._shield_rule = lambda seen: set()
        pre.preflight()
        self.assertEqual(len([n for n in pre.notes if 'shot' in n]), 12)
        self.assertEqual(route_of(plan)[-1], (1, 0))

    def test_the_recorded_plan_without_that_line_is_refused(self):
        text = self.refused('w11', answers=SHOT)
        self.assertIn('ends on the shot cell 1,0', text); self.assertIn('STOP_END_OK=1,0', text)

    def test_a_route_through_a_beam_row_is_refused(self):
        through = compose('w11', [(2, 1), (2, 0), (3, 0)], '[TOS] STOP_END_OK=3,0\n')
        self.assertIn('passes through the shot cell 2,0', self.refused('w11', through, SHOT))
        self.assertIn('starts on the shot cell 2,4', self.refused('w11', compose('w11', [(2, 4), (2, 3)]), SHOT))

    def test_a_beam_with_only_the_sticky_answer_is_not_covered(self):
        self.assertIn('no user answer for the state shot', self.refused('w11', answers=STICKY))

    def test_a_board_without_a_beam_needs_nothing(self):
        pre = self.accepted('w9')   # the puzzle plan of wave 6 bar 1 (accepted before this work order too)
        # work order 74: the board carries glass shields (7 cells); a puzzle plan has its own planner and no --shield-rule, so it names no decision and is not asked for one
        self.assertTrue(any('puzzle plan (PUZZLE_MASK)' in n for n in pre.notes))


class Round2(Answers):
    """Review 62, round 1: held answers, sticky only for a glow flag, taught enhanced handling (work order 74 removed the separation of blessed and shield)."""

    def hold(self, key):
        import learn
        row = known_states.sheet(self.review)[key]
        return patch.object(learn, 'load_hold', return_value={key: {'answer_time': row['time'], 'reason': 'test'}})

    def test_a_held_sticky_answer_opens_no_kind(self):
        key = self.answer(*STICKY[0])
        self.accepted('w2')   # the answer is in use ...
        with self.hold(key):   # ... until it is held
            self.assertIn('no user answer for the state sticky', self.refused('w2'))
            rules = known_states.KnownStates(self.review)
            self.assertEqual(rules.exemplars('sticky'), [])
            self.assertEqual(rules.kind_handling('sticky')[0], None)

    def test_a_held_answer_blocks_the_older_answer_of_the_same_cell(self):
        old = self.answer('sticky', 'water', DO_NOT_TOUCH)
        row = known_states.sheet(self.review)[old]
        newer = dict(row, handling=ORDINARY, time='2099-01-01T00:00:00+00:00')
        from review_queue import change
        change(self.review, lambda rows: rows.update({old: newer}))
        with self.hold(old) as _, patch.object(__import__('learn'), 'load_hold', return_value={old: {'answer_time': newer['time'], 'reason': 't'}}):
            self.assertEqual(known_states.KnownStates(self.review).kind_handling('sticky')[0], None)

    def test_a_held_enhanced_answer_teaches_nothing(self):
        key = self.answer('enhanced', 'dark', ORDINARY, 'blessed-w4b-20.png')
        self.assertEqual(len(known_states.KnownStates(self.review).exemplars_with_base('enhanced')), 1)
        with self.hold(key):
            self.assertEqual(known_states.KnownStates(self.review).exemplars_with_base('enhanced'), [])

    def test_the_saved_frame_w7ref_itself_with_a_contradicting_old_shield_answer(self):
        """Work order 74: the old name `shield` with another handling contradicts the answer for `blessed`; the saved frame is refused."""
        if not (SHOTS/'relic-run/w7ref.png').is_file():
            self.skipTest('saved frame relic-run/w7ref.png not found (set TOS_SHOTS)')
        ref = cv2.imread(str(SHOTS/'relic-run/w7ref.png'))
        self.assertTrue((ref[620:1070] == cv2.imread(str(FIX/'w7-board.png'))).all())   # the fixture board is this frame's board
        for answer in BLESSED + THORN + [('shield', 'dark', 'must clear', 'blessed-w4b-31.png')]:
            self.answer(*answer)
        path = self.data/'w7ref.png'
        self.assertTrue(cv2.imwrite(str(path), ref))
        text = rule_plan('w7', 'clear_all')
        with self.assertRaises(special_cells.Refused) as caught:
            special_cells.PreTouch(path, review=self.review, route=route_of(text), plan_text=text).preflight()
        self.assertIn('different handling', str(caught.exception))

    def test_a_missing_plan_letter_is_logged_for_a_blessed_cell(self):
        plan = '\n'.join(l for l in rule_plan('w6', 'clear_all').splitlines() if not l.startswith('[TOS] BOARD_ROW')) + '\n'
        pre = self.accepted('w6', plan, answers=BLESSED)
        self.assertTrue(any('plan letter not checked' in n for n in pre.notes))

    def test_a_hazy_cell_with_another_flag_is_not_explained_as_sticky(self):
        """A cell that the reader calls frozen, locked ... (not a `^` glow) stays unknown even if it looks hazy and sticky."""
        self.answer(*STICKY[0])
        pre = self.pretouch('w2')
        seen = state_kinds.recognise(frame_of('w2'), state_kinds.Exemplars())
        with patch.object(state_kinds, 'recognise', return_value=seen):
            left = pre.known_marks(frame_of('w2'), [(2, 3, 'Water#'), (1, 4, 'Water^')])
        self.assertEqual(left, [(2, 3, 'Water#')])

    @model
    def test_the_taught_enhanced_path_uses_only_answers_with_a_handling(self):
        """The old `fire / enhanced / unknown` answer (2026-12-04) must not teach."""
        self.answer('enhanced', 'dark', 'unknown', 'blessed-w4b-20.png')
        self.assertEqual(known_states.KnownStates(self.review).exemplars_with_base('enhanced'), [])
        self.answer('enhanced', 'water', ORDINARY, 'sticky-water-139.png')
        self.assertEqual([b for b, _ in known_states.KnownStates(self.review).exemplars_with_base('enhanced')], ['water'])


class Store(Answers):
    """Case f: the whole answer store failed on two old answers. One bad answer is skipped alone."""

    def test_a_changed_source_frame_skips_only_that_answer_and_the_drag_goes_on(self):
        good = self.answer(*STICKY[0])
        bad = self.answer('sticky', 'heart', DO_NOT_TOUCH, 'sticky-heart-140.png')
        item = known_states.item(self.review, bad)
        Path(item['files']['pre']).write_bytes(b'overwritten by another capture')
        pre = self.accepted('w2')
        self.assertTrue(any(n.startswith('warning: saved answer ' + bad[:12] + ' skipped alone') for n in pre.notes))
        self.assertEqual(sum('sticky' in n and n.startswith('cell') for n in pre.notes), 2)
        del good


class BoardAnswersFrame(Answers):
    """Review 60 M1: board_answers.recent keeps an answer only while the frame saved with its question still shows the answered
    crop. A replaced frame (found live: arena-t1/f2.png) must drop that answer alone, also through the per-file hash cache."""

    def test_an_answer_whose_crop_is_not_what_its_frame_shows_is_dropped_alone(self):
        # The source frame is intact (its sha matches), but cell (2,2) of it does not show the crop that the question recorded: the
        # answer may not open a rule. Without the check in board_answers.recent this answer would be returned.
        import board_answers
        self.answer('normal', 'water', ORDINARY, 'sticky-water-139.png', col=1, row=1)
        self.answer('normal', 'heart', ORDINARY, 'sticky-heart-140.png', col=2, row=2, claimed='sticky-water-139.png')
        self.assertEqual(sorted((a['col'], a['row']) for a in board_answers.recent(self.review)), [(1, 1)])

    def test_a_replaced_question_frame_drops_its_answer_and_only_that_one(self):
        import board_answers
        keep = self.answer('normal', 'water', ORDINARY, 'sticky-water-139.png', col=1, row=1)
        drop = self.answer('normal', 'heart', ORDINARY, 'sticky-heart-140.png', col=2, row=2)
        got = lambda: sorted((a['col'], a['row']) for a in board_answers.recent(self.review))   # noqa: E731
        self.assertEqual(got(), [(1, 1), (2, 2)])
        pre = Path(known_states.item(self.review, drop)['files']['pre'])
        original = pre.read_bytes()
        other = np.zeros((2340, 1080, 3), np.uint8)
        other[0, 0] = 200                                    # another capture: the answered cell shows something else
        self.assertTrue(cv2.imwrite(str(pre), other))
        os.utime(pre, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
        self.assertEqual(got(), [(1, 1)])                    # dropped alone; the other answer stays
        pre.write_bytes(original)                            # the original frame is back (a new modification time)
        os.utime(pre, ns=(1_800_000_000_000_000_000, 1_800_000_000_000_000_000))
        self.assertEqual(got(), [(1, 1), (2, 2)])
        del keep


class Sweep(unittest.TestCase):
    """Frozen, locked, electric, fogged and unknown still stop: nothing of the kinds explains them."""

    def test_a_shock_a_frozen_cell_and_an_unknown_flag_are_not_explained_by_a_kind(self):
        pre = special_cells.PreTouch(None, route=[(0, 0), (1, 0)], plan_text='')
        frame = frame_of('w2')
        cells_ = [(3, 3, 'Water#'), (2, 1, 'Shock?'), (3, 2, 'Fire%'), (4, 4, 'Wood@'), (5, 0, 'Dark~'), (1, 1, 'Hurricane')]
        with patch.object(state_kinds, 'recognise', return_value=state_kinds.Recognised({}, {})):
            self.assertEqual(pre.known_marks(frame, cells_), cells_)

    def test_a_flag_next_to_a_kind_stays_unknown_when_the_kind_does_not_explain_it(self):
        """A blessed shield with a frozen mark (`#`) is not just a shield."""
        pre = special_cells.PreTouch(None, route=[(0, 0), (1, 0)], plan_text='')
        pre._shield_rule = lambda seen: set()   # work order 74: the decision of the wave for shields is tested in class Blessed; this test is about the flag
        seen = state_kinds.Recognised({(2, 0): [state_kinds.Seen('blessed', 1.0, True, 'test')]}, {})
        with patch.object(state_kinds, 'recognise', return_value=seen):
            self.assertEqual(pre.known_marks(frame_of('w7'), [(2, 0, 'Dark+#')]), [(2, 0, 'Dark+#')])


if __name__ == '__main__':
    unittest.main()
